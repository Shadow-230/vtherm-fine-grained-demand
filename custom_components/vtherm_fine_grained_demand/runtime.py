"""The house's loop: read every zone and VT's central state, step the core, keep the answer.

Observing only (plan-0.1, O2): nothing is sent to VT or the boiler. Every 30 seconds, and —
debounced 5 seconds — at a state change of a zone's climate, of VT's boiler sensor or of its
central-mode select, at a link created or removed and at the end of a VT control cycle, the
runtime reads each counted zone, steps it, observes the two checks (the zone that keeps asking,
the zone that can never call) for every zone, decides, and keeps the result as a snapshot. The
answer is read from memory, never with I/O. A link never evaluates inside VT's calls: it only
schedules an evaluation for the next turn of the event loop.

An evaluation that raises leaves the snapshot and every state as they were, and the answer
"defer" (VT decides) until one succeeds again. The two checks' totals are kept across restarts;
everything else starts afresh — the core's start-up gate waits until every zone has settled.
"""

from __future__ import annotations

import logging
import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Final

from homeassistant.const import EVENT_COMPONENT_LOADED
from homeassistant.core import CALLBACK_TYPE, Event, EventStateChangedData, callback
from homeassistant.helpers.debounce import Debouncer
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .core.house import Decision, HouseInput, HouseState, Outcome, ZoneCall, call_of, decide
from .core.never import NeverCall, NeverState, never_reasons, observe_never
from .core.params import CheckParams, HouseParams, ReadingParams, ZoneParams
from .core.reading import Problem, ZoneReading, read
from .core.rogue import RogueState, is_rogue, observe
from .core.zone import ZoneResult, ZoneState, step_zone
from .vt_boundary import VT_DOMAIN, VtCentral, central_mode_entity_id, heating_allowed, read_central
from .zones import (
    NOTIFY_KEY,
    FactoryRegistration,
    Registration,
    VtZone,
    climate_entity_id,
    links,
    read_zone,
    set_notify,
    vt_zones,
)

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant
    from homeassistant.setup import EventComponentLoaded

_LOGGER = logging.getLogger(__name__)

TICK: Final = timedelta(seconds=30)
"""The loop's period."""
DEBOUNCE_S: Final = 5.0
"""Events re-evaluate at once when idle, then at most once per this many seconds."""
STORE_VERSION: Final = 1
STORE_KEY: Final = f"{DOMAIN}.checks"
SAVE_DELAY_S: Final = 600
"""The totals are written at most this often while running, and at stop."""

_TOTALS: Final = ("run_s", "asked_s", "no_rule_s", "unopened_s")


@dataclass(frozen=True, slots=True)
class Settings:
    """What the runtime judges with; E2 fills it from the options."""

    zone: ZoneParams = field(default_factory=ZoneParams)
    house: HouseParams = field(default_factory=HouseParams)
    checks: CheckParams = field(default_factory=CheckParams)
    reading: ReadingParams = field(default_factory=ReadingParams)
    alone: frozenset[str] = frozenset()
    """Zone unique ids that may start the boiler alone (weight 2)."""
    boiler_entity_id: str | None = None
    """The entity picked in a repair when VT's boiler sensor is missing."""


@dataclass(frozen=True, slots=True)
class ZoneView:
    """One counted zone at one evaluation."""

    unique_id: str
    title: str
    entity_id: str | None
    linked: bool
    problem: Problem | None
    reading: ZoneReading
    result: ZoneResult
    weight: float
    rogue: bool
    never: tuple[NeverCall, ...]


@dataclass(frozen=True, slots=True)
class Snapshot:
    """The last successful evaluation."""

    at: float
    """The core's clock, UTC seconds."""
    decision: Decision
    """``decision.zones`` aligned with ``zones``."""
    zones: tuple[ZoneView, ...]
    others: tuple[str, ...]
    """VT thermostats not counted (unique ids)."""
    central: VtCentral
    registration: Registration


def _finite(value: object) -> float | None:
    """The value as a finite number; None for anything else (an int too large for a float too)."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    try:
        number = float(value)
    except OverflowError:
        return None
    return number if math.isfinite(number) else None


def _total(value: object) -> float:
    """A stored total: a finite number ≥ 0, else 0."""
    number = _finite(value)
    return number if number is not None and number >= 0.0 else 0.0


def _restore_totals(
    data: object,
) -> tuple[dict[str, RogueState], dict[str, NeverState]] | None:
    """The checks' totals from stored data; None when the data cannot be read at all. A zone
    entry that is not a mapping is skipped; the asking time never exceeds the run time."""
    if not isinstance(data, Mapping):
        return None
    zones = data.get("zones")
    if not isinstance(zones, Mapping):
        return None
    rogue: dict[str, RogueState] = {}
    never: dict[str, NeverState] = {}
    for unique_id, totals in zones.items():
        if not isinstance(unique_id, str) or not isinstance(totals, Mapping):
            continue
        run_s = _total(totals.get("run_s"))
        asked_s = min(_total(totals.get("asked_s")), run_s)
        rogue[unique_id] = RogueState(run_s=run_s, asked_s=asked_s)
        never[unique_id] = NeverState(
            no_rule_s=_total(totals.get("no_rule_s")),
            unopened_s=_total(totals.get("unopened_s")),
        )
    return rogue, never


def _totals_data(
    rogue: Mapping[str, RogueState], never: Mapping[str, NeverState]
) -> dict[str, object]:
    zones: dict[str, dict[str, float]] = {}
    for unique_id in sorted(rogue.keys() | never.keys()):
        checked = rogue.get(unique_id, RogueState())
        unopened = never.get(unique_id, NeverState())
        zones[unique_id] = dict(
            zip(
                _TOTALS,
                (checked.run_s, checked.asked_s, unopened.no_rule_s, unopened.unopened_s),
                strict=True,
            )
        )
    return {"zones": zones}


def _zone_line(view: ZoneView) -> tuple[object, ...]:
    """What the zone's log line shows, without its title."""
    result = view.result
    return (
        view.problem if view.problem is not None else "none",
        result.blocked if result.blocked is not None else "none",
        result.request,
        result.reason,
        view.reading.given.opening,
    )


class FgdRuntime:
    """The plugin's loop for one entry: observing only."""

    def __init__(
        self, hass: HomeAssistant, entry: ConfigEntry, settings: Settings | None = None
    ) -> None:
        self._hass = hass
        self._entry = entry
        self._settings = settings if settings is not None else Settings()
        self._debouncer: Debouncer[None] = Debouncer(
            hass, _LOGGER, cooldown=DEBOUNCE_S, immediate=True, function=self.async_evaluate
        )
        self._notify: Callable[[], None] = self.async_request_evaluation
        self._registration = FactoryRegistration(hass)
        self._store: Store[dict[str, object]] = Store(hass, STORE_VERSION, STORE_KEY)
        self._zones: dict[str, ZoneState] = {}
        self._rogue: dict[str, RogueState] = {}
        self._never: dict[str, NeverState] = {}
        self._house = HouseState()
        self._totals: dict[str, object] = {"zones": {}}
        """The totals as of the last evaluation: what a save writes."""
        self._save_pending = False
        """A delayed write is scheduled and has not taken its data yet."""
        self._snapshot: Snapshot | None = None
        self._failed = False
        self._failure_logged = False
        self._started = False
        self._stopped = False
        self._listeners: list[Callable[[], None]] = []
        self._unsubs: list[CALLBACK_TYPE] = []
        self._unsub_states: CALLBACK_TYPE | None = None
        self._tracked: frozenset[str] = frozenset()
        self._house_line: tuple[object, ...] | None = None
        self._zone_lines: dict[str, tuple[object, ...]] = {}

    @property
    def snapshot(self) -> Snapshot | None:
        """The last successful evaluation."""
        return self._snapshot

    @property
    def failed(self) -> bool:
        """Whether the last evaluation raised."""
        return self._failed

    @property
    def stopped(self) -> bool:
        """Whether ``async_stop`` has been called."""
        return self._stopped

    @property
    def answer(self) -> Outcome:
        """The plugin's answer: "defer" without a snapshot, after a failed evaluation or once
        stopped."""
        if self._stopped or self._failed or self._snapshot is None:
            return Outcome.DEFER
        return self._snapshot.decision.outcome

    async def async_start(self) -> None:
        """Restore the totals, register with VT, follow the events and the timer, evaluate."""
        if self._started or self._stopped:
            return
        self._started = True
        await self._async_load_totals()
        if self.stopped:  # stopped while the totals were loading
            return
        set_notify(self._hass, self._notify)
        self._registration.check()
        self._unsubs.append(
            self._hass.bus.async_listen(EVENT_COMPONENT_LOADED, self._on_component_loaded)
        )
        self._unsubs.append(
            async_track_time_interval(
                self._hass, self._on_tick, TICK, name=f"{DOMAIN} loop", cancel_on_shutdown=True
            )
        )
        self.async_evaluate()

    async def async_stop(self) -> None:
        """Stop for good: no evaluation from now on, the answer "defer", the totals saved."""
        if self._stopped:
            return
        self._stopped = True
        for unsub in self._unsubs:
            try:
                unsub()
            except Exception:
                _LOGGER.debug("Could not cancel a listener", exc_info=True)
        self._unsubs.clear()
        self._untrack()
        self._debouncer.async_shutdown()
        if self._hass.data.get(NOTIFY_KEY) is self._notify:
            set_notify(self._hass, None)
        self._registration.stop()
        try:
            await self._store.async_save(self._totals)
        except Exception:
            _LOGGER.warning("The zones' check totals could not be saved", exc_info=True)

    @callback
    def async_request_evaluation(self) -> None:
        """Evaluate soon: at once when idle, else at the end of the debounce."""
        if self._stopped:
            return
        self._debouncer.async_schedule_call()

    @callback
    def async_add_listener(self, update: Callable[[], None]) -> Callable[[], None]:
        """Call ``update`` after each evaluation; returns its removal."""
        self._listeners.append(update)

        @callback
        def remove() -> None:
            if update in self._listeners:
                self._listeners.remove(update)

        return remove

    @callback
    def async_evaluate(self) -> None:
        """One pass of the loop; never raises, never does I/O."""
        if self._stopped:
            return
        try:
            self._evaluate()
        except Exception:
            self._failed = True
            if self._failure_logged:
                _LOGGER.debug("The evaluation failed again", exc_info=True)
            else:
                _LOGGER.error("The evaluation failed; Versatile Thermostat decides", exc_info=True)
                self._failure_logged = True
            self._call_listeners()
            return
        self._failed = False
        self._failure_logged = False
        self._schedule_save()
        self._call_listeners()

    def _evaluate(self) -> None:
        """Compute everything first; commit only once nothing can fail."""
        hass, settings = self._hass, self._settings
        now = dt_util.utcnow()
        t = now.timestamp()
        self._registration.check()
        central = read_central(hass, settings.boiler_entity_id)
        every = vt_zones(hass)
        zones = [zone for zone in every if zone.counted]
        others = tuple(zone.unique_id for zone in every if not zone.counted)
        link_of = links(hass)

        states: dict[str, ZoneState] = {}
        rogue: dict[str, RogueState] = {}
        never: dict[str, NeverState] = {}
        calls: list[ZoneCall] = []
        views: list[ZoneView] = []
        for zone in zones:
            uid = zone.unique_id
            link = link_of.get(uid)
            reading = read(read_zone(hass, link, now), settings.reading)
            weight = 2.0 if uid in settings.alone else settings.zone.weight
            params = replace(settings.zone, weight=weight)
            result = step_zone(self._zones.get(uid, ZoneState()), reading.given, params, t)
            calls.append(call_of(result, weight, reading.power_w))
            rogue[uid] = observe(self._rogue.get(uid, RogueState()), result, t, settings.checks)
            never[uid] = observe_never(
                self._never.get(uid, NeverState()), reading.given, result, params, t
            )
            states[uid] = result.state
            views.append(
                ZoneView(
                    unique_id=uid,
                    title=zone.title,
                    entity_id=climate_entity_id(hass, uid),
                    linked=link is not None,
                    problem=reading.problem,
                    reading=reading,
                    result=result,
                    weight=weight,
                    rogue=is_rogue(rogue[uid], t, settings.checks, weight),
                    never=never_reasons(never[uid], weight, settings.checks),
                )
            )
        all_obey = all(zone.obeys_central_mode for zone in zones)
        decision = decide(
            self._house,
            HouseInput(tuple(calls), heating_allowed(central, all_obey)),
            settings.house,
            t,
        )
        snapshot = Snapshot(
            at=t,
            decision=decision,
            zones=tuple(views),
            others=others,
            central=central,
            registration=self._registration.state,
        )
        tracked = frozenset(
            entity_id
            for entity_id in (
                *(view.entity_id for view in views),
                central.boiler_entity_id,
                central_mode_entity_id(hass),
            )
            if entity_id is not None
        )
        totals = _totals_data(rogue, never)
        house_line, zone_lines, log = self._log_lines(snapshot, zones, len(every))
        self._track(tracked)

        # The commit: nothing below can fail.
        self._zones, self._rogue, self._never = states, rogue, never
        self._house = decision.state
        self._snapshot = snapshot
        self._totals = totals
        self._house_line, self._zone_lines = house_line, zone_lines
        for message, args in log:
            _LOGGER.debug(message, *args)

    def _log_lines(
        self, snapshot: Snapshot, zones: list[VtZone], total: int
    ) -> tuple[
        tuple[object, ...], dict[str, tuple[object, ...]], list[tuple[str, tuple[object, ...]]]
    ]:
        """The house's line and each zone's, with the messages for those that changed."""
        decision, central = snapshot.decision, snapshot.central
        problems = tuple(
            (view.unique_id, view.problem) for view in snapshot.zones if view.problem is not None
        )
        house_line: tuple[object, ...] = (
            decision.outcome,
            decision.reason,
            central.boiler,
            central.central_mode,
            problems,
        )
        log: list[tuple[str, tuple[object, ...]]] = []
        if house_line != self._house_line:
            unreadable = ", ".join(
                view.title for view in snapshot.zones if view.problem is not None
            )
            log.append(
                (
                    "Observing: %s (%s); Versatile Thermostat's boiler: %s; central mode: %s; "
                    "zones counted %d of %d; not readable: %s",
                    (
                        decision.outcome,
                        decision.reason,
                        central.boiler,
                        central.central_mode,
                        len(zones),
                        total,
                        unreadable or "none",
                    ),
                )
            )
        zone_lines: dict[str, tuple[object, ...]] = {}
        for view in snapshot.zones:
            line = _zone_line(view)
            zone_lines[view.unique_id] = line
            if self._zone_lines.get(view.unique_id) != line:
                log.append(
                    (
                        "Zone %s: problem %s, blocked %s, request %s, reason %s, opening %s",
                        (view.title, *line),
                    )
                )
        return house_line, zone_lines, log

    def _track(self, tracked: frozenset[str]) -> None:
        """Follow the state changes of ``tracked``, subscribing again only when it changed."""
        if tracked == self._tracked and (self._unsub_states is not None or not tracked):
            return
        unsub = (
            async_track_state_change_event(self._hass, sorted(tracked), self._on_state_change)
            if tracked
            else None
        )
        self._untrack()
        self._unsub_states = unsub
        self._tracked = tracked

    def _untrack(self) -> None:
        unsub, self._unsub_states = self._unsub_states, None
        self._tracked = frozenset()
        if unsub is not None:
            try:
                unsub()
            except Exception:
                _LOGGER.debug("Could not stop following the zones' states", exc_info=True)

    def _call_listeners(self) -> None:
        for update in list(self._listeners):
            try:
                update()
            except Exception:
                _LOGGER.warning("A listener of the evaluation failed", exc_info=True)

    def _schedule_save(self) -> None:
        """Write the totals ``SAVE_DELAY_S`` after the first evaluation since the last write.

        Home Assistant's ``Store.async_delay_save`` pushes a pending write back on every call, so
        calling it after each evaluation would never write while running: it is called only when
        no write is pending, and the write takes the totals of the evaluation just before it."""
        if self._stopped or self._save_pending:
            return
        self._save_pending = True
        try:
            self._store.async_delay_save(self._saved, SAVE_DELAY_S)
        except Exception:
            self._save_pending = False
            _LOGGER.warning("The zones' check totals could not be saved", exc_info=True)

    def _saved(self) -> dict[str, object]:
        """The data a delayed write takes (called by the store when it writes, in the event
        loop): the copy made at the last evaluation, never the live states. Never raises."""
        self._save_pending = False
        return self._totals

    async def _async_load_totals(self) -> None:
        try:
            data = await self._store.async_load()
        except Exception:
            _LOGGER.warning(
                "The zones' check totals could not be restored; they start again", exc_info=True
            )
            return
        if data is None:
            return
        restored = _restore_totals(data)
        if restored is None:
            _LOGGER.warning("The zones' check totals could not be restored; they start again")
            return
        self._rogue, self._never = restored
        self._totals = _totals_data(*restored)

    @callback
    def _on_component_loaded(self, event: Event[EventComponentLoaded]) -> None:
        if self._stopped or event.data.get("component") != VT_DOMAIN:
            return
        self._registration.check()
        self.async_evaluate()

    @callback
    def _on_tick(self, _now: datetime) -> None:
        self.async_evaluate()

    @callback
    def _on_state_change(self, _event: Event[EventStateChangedData]) -> None:
        """Home Assistant calls this inside the state write (VT's, for a zone's climate): the
        evaluation is only requested for the next turn of the event loop, never run inline. A
        call that comes after stop does nothing (``async_request_evaluation``)."""
        self._hass.loop.call_soon(self.async_request_evaluation)
