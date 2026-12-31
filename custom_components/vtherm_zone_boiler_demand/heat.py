"""What the sensor "Heat unavailable" shows: whether the radiators get no heat from the boiler.

The rule is ``core/heat.py``'s. ``HeatWatch`` feeds it: with each question of Versatile Thermostat
(VT) and its answer, the state of the entity the user chose as the boiler's pump, and the clock. It
only reads: it asks VT nothing, and nothing of the plugin's answer depends on it.

It is woken by a question of VT, a change of the pump's entity, its one timer at the moment the
clock alone may change the verdict, and every evaluation of the runtime, which also brings new
settings. So the sensor follows VT's start in the event loop's next turn, without an evaluation.

While VT does not ask the plugin, or VT's configuration lacks one of the boiler's two commands, the
sensor is unknown. Nothing is stored: after a restart or a reload the count starts anew. A failure
makes the sensor unknown and is logged; nothing is raised into VT, the runtime or the event loop.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime
from typing import TYPE_CHECKING, Final

from homeassistant.const import STATE_OFF, STATE_ON
from homeassistant.core import CALLBACK_TYPE, Event, EventStateChangedData, HassJob, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_call_later, async_track_state_change_event
from homeassistant.util.hass_dict import HassKey

from .const import DOMAIN
from .core.heat import HeatReason, HeatState, Pump, asked, forget, new_pump, step
from .runtime import ControlState

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .runtime import ZbdRuntime
    from .vt_boundary import VtAsk

_LOGGER = logging.getLogger(__name__)

HEAT_KEY: HassKey[HeatWatch] = HassKey(f"{DOMAIN}_heat")
"""The running watch: for the sensor and the diagnostics."""

type _Shown = tuple[bool | None, HeatReason, Pump]

_AT_FIRST: Final[_Shown] = (None, HeatReason.NOT_KNOWN, Pump.NOT_SET)


def pump_reading(hass: HomeAssistant, entity_id: str | None) -> Pump:
    """What the pump's entity says now: "on" or "off", anything else cannot be read. Never
    raises."""
    if entity_id is None:
        return Pump.NOT_SET
    try:
        state = hass.states.get(entity_id)
        value = state.state if state is not None else None
    except Exception:
        _LOGGER.debug("The state of the boiler's pump could not be read", exc_info=True)
        return Pump.UNREADABLE
    if value == STATE_ON:
        return Pump.RUNNING
    if value == STATE_OFF:
        return Pump.STOPPED
    return Pump.UNREADABLE


def own_entities(hass: HomeAssistant) -> frozenset[str]:
    """The ids of the plugin's own entities, disabled ones too: none of them may be chosen in the
    settings. Empty when the registry cannot be read."""
    try:
        return frozenset(
            entry.entity_id
            for entry in er.async_get(hass).entities.values()
            if entry.platform == DOMAIN
        )
    except Exception:
        _LOGGER.debug("The plugin's own entities could not be listed", exc_info=True)
        return frozenset()


class HeatWatch:
    """Keeps the verdict of ``core/heat.py`` for one entry, from its start until its stop."""

    def __init__(self, hass: HomeAssistant, runtime: ZbdRuntime) -> None:
        self._hass = hass
        self._runtime = runtime
        self._state = HeatState()
        self._shown: _Shown = _AT_FIRST
        self._pump_id: str | None = None
        """The entity followed as the pump."""
        self._unsub_pump: CALLBACK_TYPE | None = None
        self._unsub_timer: CALLBACK_TYPE | None = None
        self._unsubs: list[Callable[[], None]] = []
        self._listeners: list[Callable[[], None]] = []
        self._failure_logged = False
        self._listener_failure_logged = False
        self._stopped = False

    @property
    def unavailable(self) -> bool | None:
        """True: no heat from the boiler; False: heat available; None: unknown."""
        return self._shown[0]

    @property
    def reason(self) -> HeatReason:
        """Why."""
        return self._shown[1]

    @property
    def pump(self) -> Pump:
        """The pump's last reading."""
        return self._shown[2]

    @property
    def boiler(self) -> bool | None:
        """VT's last boiler command, as worked out from its questions."""
        return self._state.boiler

    @property
    def off_for_s(self) -> float | None:
        """How long the boiler has been switched off, seconds; None while it is not, or that is
        unknown."""
        since, now = self._state.off_since, self._runtime.now()
        if self._state.boiler is not False or since is None or now is None:
            return None
        return now - since

    @callback
    def async_start(self) -> None:
        """Follow the runtime's evaluations, VT's questions and the pump, and judge once."""
        if self._stopped or self._unsubs:
            return
        self._unsubs.append(self._runtime.async_add_listener(self.update))
        self._unsubs.append(self._runtime.async_add_ask_listener(self._on_ask))
        self.update()

    @callback
    def async_stop(self) -> None:
        """Stop for good: nothing is followed any more, no timer is left. Idempotent."""
        self._stopped = True
        self._cancel_timer()
        unsubs, self._unsubs = self._unsubs, []
        if self._unsub_pump is not None:
            unsubs.append(self._unsub_pump)
            self._unsub_pump = None
        for unsub in unsubs:
            try:
                unsub()
            except Exception:
                _LOGGER.debug("Could not cancel a listener", exc_info=True)
        self._listeners.clear()
        self._state, self._shown = HeatState(), _AT_FIRST
        if self._hass.data.get(HEAT_KEY) is self:
            del self._hass.data[HEAT_KEY]

    @callback
    def async_add_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        """Call ``listener`` whenever the verdict, its reason or the pump's reading changed;
        returns its removal."""
        self._listeners.append(listener)

        @callback
        def remove() -> None:
            if listener in self._listeners:
                self._listeners.remove(listener)

        return remove

    @callback
    def update(self) -> None:
        """Judge again, with the settings, the pump and the clock as they are now. Never raises."""
        self._run(None)

    @callback
    def _on_ask(self, ask: VtAsk) -> None:
        """VT has asked. The runtime calls this in the loop's turn after the question."""
        self._run(ask)

    @callback
    def _on_pump(self, _event: Event[EventStateChangedData]) -> None:
        """Home Assistant calls this inside the write of the pump's state: judged in the loop's
        next turn, so after a question of VT that came before it, and never within a write of the
        plugin's own sensor."""
        self._hass.loop.call_soon(self.update)

    @callback
    def _on_due(self, _now: datetime) -> None:
        self._unsub_timer = None
        self.update()

    def _run(self, ask: VtAsk | None) -> None:
        """Judge, and tell the listeners when what is shown changed. A failure shows "unknown";
        one warning per run of failures, the rest at DEBUG."""
        if self._stopped:
            return
        before = self._shown
        try:
            self._shown = self._judge(ask)
        except Exception:
            self._cancel_timer()
            self._shown = (None, HeatReason.NOT_KNOWN, before[2])
            log = _LOGGER.debug if self._failure_logged else _LOGGER.warning
            self._failure_logged = True
            log("Whether the boiler gives heat could not be worked out", exc_info=True)
        else:
            self._failure_logged = False
        if self._shown != before:
            self._call_listeners()

    def _judge(self, ask: VtAsk | None) -> _Shown:
        """Take the question, if there is one, then the pump and the clock."""
        runtime = self._runtime
        if ask is not None:
            self._take(ask)
        settings = runtime.settings.heat
        self._follow_pump(settings.pump_entity_id)
        if runtime.control.state is not ControlState.ACTIVE:
            self._state = forget(self._state)
        pump = pump_reading(self._hass, settings.pump_entity_id)
        now = runtime.now()
        self._state, verdict = step(self._state, pump, now, settings.overrun_s)
        self._set_timer(verdict.due, now)
        if self._command_missing():  # VT cannot switch the boiler both ways: its word is no guide
            return None, HeatReason.NOT_KNOWN, pump
        return verdict.unavailable, verdict.reason, pump

    def _take(self, ask: VtAsk) -> None:
        """One question of VT. One that cannot be taken leaves the boiler unknown until the next:
        what followed from the earlier ones may be wrong by now."""
        try:
            self._state = asked(
                self._state,
                ask.answer,
                ask.thresholds,
                ask.boiler_on,
                self._runtime.vt_delay_s,
                ask.at,
            )
        except Exception:
            self._state = forget(self._state)
            raise

    def _command_missing(self) -> bool:
        """Whether VT's configuration is known to lack one of the boiler's two commands."""
        snapshot = self._runtime.snapshot
        if snapshot is None:
            return False
        boiler = snapshot.central.boiler
        return boiler.activate is False or boiler.deactivate is False

    def _follow_pump(self, entity_id: str | None) -> None:
        """Follow the changes of the pump's entity; another one starts with its own reading."""
        if entity_id == self._pump_id:
            return
        unsub, self._unsub_pump = self._unsub_pump, None
        self._pump_id = None
        self._state = new_pump(self._state)
        if unsub is not None:
            unsub()
        if entity_id is not None:
            self._unsub_pump = async_track_state_change_event(self._hass, entity_id, self._on_pump)
        self._pump_id = entity_id  # only now: a failed subscription is tried again

    def _set_timer(self, due: float | None, now: float | None) -> None:
        """One timer, at the moment the clock alone may change the verdict."""
        self._cancel_timer()
        if due is None or now is None:
            return
        self._unsub_timer = async_call_later(
            self._hass,
            max(0.0, due - now),
            HassJob(self._on_due, f"{DOMAIN} heat", cancel_on_shutdown=True),
        )

    def _cancel_timer(self) -> None:
        unsub, self._unsub_timer = self._unsub_timer, None
        if unsub is not None:
            unsub()

    def _call_listeners(self) -> None:
        for listener in list(self._listeners):
            try:
                listener()
            except Exception:
                log = _LOGGER.debug if self._listener_failure_logged else _LOGGER.warning
                self._listener_failure_logged = True
                log("A listener of the heat from the boiler failed", exc_info=True)
