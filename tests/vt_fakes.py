"""Test doubles for what VT hands a plugin, and helpers to dress Home Assistant as VT would.

Nothing here is VT's code: a plain runtime whose properties are the ones the plugin's interface
lists (``vtherm_api``'s ``InterfaceThermostatRuntime``), a plain API that records the registrations,
and small helpers for the registry, the config entries and the states VT's own entities would have.

The decider side of VT is modelled from the released ``vtherm_api`` 0.15.0 contract
(``central_boiler.py``) and from the facts the plan lists (§3): ``DeciderApi`` is the real
``VThermAPI`` with only the core's hook (``_get_central_boiler_runtime``) overridden, and
``FakeBoiler`` is the core's central boiler as that hook returns it. Both are our own code, written
from the contract: the boiler asks the registered decider at every decision, applies the answer
through two commands, and fails only as VT itself would see a failure (a command that fails at the
call leaves ``is_on`` as it was; one that fails while executing has already set it).
"""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntryDisabler, ConfigEntryState
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import MockConfigEntry
from vtherm_api.central_boiler import CentralBoilerDecisionRequest
from vtherm_api.vtherm_api import VThermAPI

VT_DOMAIN = "versatile_thermostat"
"""VT's domain (an interface fact)."""
API_KEY = "vtherm_api"
"""The key under which VT stores its API in ``hass.data[VT_DOMAIN]`` (an interface fact)."""
COUNT_THRESHOLD_UNIQUE_ID = "boiler_activation_threshold"
"""The unique id of VT's number of active devices (VT 13.0.2, plan F11)."""
POWER_THRESHOLD_UNIQUE_ID = "boiler_power_activation_threshold"
"""The unique id of VT's power threshold."""
ACTIVATE_KEY = "central_boiler_activation_service"
"""The key of the activation command in a thermostat's ``entry_infos`` (VT 13.0.2, plan F8)."""
DEACTIVATE_KEY = "central_boiler_deactivation_service"
DELAY_KEY = "central_boiler_activation_delay_sec"


class _Absent:
    """The marker's type: a stable repr, so a parametrization's ids are the same in every worker."""

    def __repr__(self) -> str:
        return "ABSENT"


ABSENT: Any = _Absent()
"""An optional property the double does not have at all."""


class _Settable:
    """A property of the runtime: the value set, or raised when it is an exception instance. A
    value of ``ABSENT`` makes the attribute missing (``AttributeError``), as for an optional
    capability a VT version does not offer."""

    def __init__(self, default: Any = None) -> None:
        self._default = default

    def __set_name__(self, owner: type, name: str) -> None:
        self._name = name
        self._slot = "_value_" + name

    def __get__(self, instance: Any, owner: type | None = None) -> Any:
        if instance is None:
            return self
        value = instance.__dict__.get(self._slot, self._default)
        if value is ABSENT:
            raise AttributeError(self._name)
        if isinstance(value, BaseException):
            raise value
        return value

    def __set__(self, instance: Any, value: Any) -> None:
        instance.__dict__[self._slot] = value


class FakeRuntime:
    """A plain stand-in for a thermostat's runtime view.

    Every property is a settable attribute; set an ``Exception`` instance and reading it raises
    it. ``last_temperature_measure`` starts present and fresh (an aware time, the clock's now at
    the construction): the plugin needs it, and a thermostat without it is a read error; a test sets
    ``ABSENT`` to show that. ``underlying_diagnostics`` is an optional capability and starts absent
    (the attribute does not exist) until set; ``hvac_action`` is what VT's climate reports (None
    until set: VT has no action to report).
    """

    unique_id = _Settable("z1")
    entity_id = _Settable("climate.test_zone_1")
    name = _Settable("Test zone 1")
    entry_infos = _Settable()
    has_prop = _Settable(True)
    on_percent = _Settable(0.4)
    current_temperature = _Settable(19.5)
    target_temperature = _Settable(21.0)
    vtherm_hvac_mode = _Settable("heat")
    requested_hvac_mode = _Settable("heat")
    hvac_off_reason = _Settable(None)
    cycle_min = _Settable(10)
    is_device_active = _Settable(False)
    valve_diagnostics = _Settable(())
    last_temperature_measure = _Settable()
    underlying_diagnostics = _Settable(ABSENT)
    hvac_action = _Settable(None)

    def __init__(self, hass: HomeAssistant, **values: Any) -> None:
        self.hass = hass
        self.entry_infos = {}
        self.last_temperature_measure = dt_util.utcnow()
        for key, value in values.items():
            if not hasattr(type(self), key):
                raise AttributeError(f"FakeRuntime has no property {key!r}")
            setattr(self, key, value)


@dataclass(frozen=True)
class FakeValve:
    """What a valve diagnostic carries (``ValveDiagnosticState``'s public fields)."""

    entity_id: str = "number.test_valve"
    should_be_active: bool | None = True
    is_active: bool | None = True


@dataclass(frozen=True)
class FakeUnderlying:
    """What an underlying diagnostic carries, of the fields the plugin may read.
    ``observed_hvac_mode`` is the mode VT last saw of an underlying climate (None: not a climate,
    or nothing seen yet)."""

    entity_id: str = "climate.test_underlying"
    is_initialized: bool = True
    is_available: bool = True
    observed_hvac_mode: object = None


class FakeApi:
    """A plain stand-in for VT's API: it records the feature-manager registrations. It has no
    decider methods at all: an API as VT 13.0.2's older ``vtherm_api`` would have it."""

    def __init__(
        self,
        fail_register: Exception | None = None,
        fail_unregister: Exception | None = None,
    ) -> None:
        self.registered: list[Any] = []
        self.unregistered: list[str] = []
        self.fail_register = fail_register
        self.fail_unregister = fail_unregister

    def register_feature_manager(self, factory: Any) -> None:
        self.registered.append(factory)
        if self.fail_register is not None:
            raise self.fail_register

    def unregister_feature_manager(self, name: str) -> None:
        self.unregistered.append(name)
        if self.fail_unregister is not None:
            raise self.fail_unregister


class BareApi:
    """An API without ``register_feature_manager``: an older VT."""


class Counter:
    """A callable that counts its calls: a stand-in for the runtime's evaluation request."""

    def __init__(self) -> None:
        self.calls = 0

    def __call__(self) -> None:
        self.calls += 1


class FakeClock:
    """A settable clock: the runtime's time source (``hass.loop.time`` in the plugin)."""

    def __init__(self, now: float = 1000.0) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> float:
        self.now += seconds
        return self.now


class Command:
    """A callable that answers what is set: the plugin's command, as the decider reads it. Set an
    exception instance as ``value`` and calling it raises it."""

    def __init__(self, value: Any = None) -> None:
        self.value = value
        self.calls = 0

    def __call__(self) -> Any:
        self.calls += 1
        if isinstance(self.value, BaseException):
            raise self.value
        return self.value


# --- VT's central boiler, as a decider sees it (vtherm_api 0.15.0) ------------------


@dataclass(frozen=True)
class BoilerDecision:
    """One decision of the fake central boiler: what the decider was passed and answered, and what
    VT did with it."""

    threshold_decision: bool
    is_on: bool | None
    asked: bool
    """The decider was asked (a decider is registered, VT started, its configuration loaded)."""
    answer: Any
    """What the decider returned (an exception instance when it raised); None when not asked."""
    wanted: bool
    """What VT decided: the answer when it is a bool, else the thresholds."""


class FakeBoiler:
    """VT's central boiler as ``vtherm_api`` 0.15.0's ``InterfaceCentralBoilerRuntime`` shows it.

    Modelled from the plan's facts, not from VT's code: the decider is asked at every decision with
    ``threshold_decision`` and ``is_on`` as they were **before** the decision (F5); ``True`` and
    ``False`` are followed, ``None``, an exception or a non-bool leave the thresholds (M3, M4);
    ``False`` cancels a pending start and switches off at once (M2); a repeated decision with the
    same result sends nothing, a start waiting for the delay is "already scheduled" (M13); while
    VT's central configuration is unloaded and a decider is registered the boiler stays as it is,
    and a decision drops a waiting start (M5); a requested decision runs after the caller returns,
    and a request from inside an answer raises ``RuntimeError`` (M6, F4); a command that fails at
    the call leaves ``is_on`` as it was and is repeated at the next decision, one that fails while
    executing has set it (M7), and with one command missing VT sends nothing and still sets it (M7).

    ``commands`` is every command VT sent (``True`` activation, ``False`` deactivation, also one
    that failed at the call, not one that no command existed for); ``trace`` the ones that took
    effect: the boiler's own history.
    """

    def __init__(self, api: DeciderApi) -> None:
        self.api = api
        self.threshold_decision = False
        self.is_on: bool | None = None
        self.activation_delay_s = 0.0
        self.has_activate = True
        self.has_deactivate = True
        self.loaded = True
        """VT's central configuration is loaded (it is not during its reload)."""
        self.starting = False
        """VT is not ready, or its thermostats are starting: it does not ask, accepts requests."""
        self.fail_command: str | None = None
        """``"call"``: the command fails at the call (``is_on`` unchanged); ``"executing"``: the
        switch fails while executing (``is_on`` set, no effect); ``"entity"``: the command's entity
        is not there: no command, ``is_on`` unchanged, and the delay that ran is not begun anew."""
        self.decisions: list[BoilerDecision] = []
        self.requests = 0
        """Requests accepted."""
        self.commands: list[bool] = []
        self.trace: list[bool] = []
        self.pending_start = False
        self.start_due: datetime | None = None
        """When the delay of the pending start ends, by Home Assistant's clock."""
        self._delay_served = False
        self._in_answer = False
        self._queued = False

    @property
    def is_configured(self) -> bool:
        """At least one command, and the central configuration loaded."""
        return self.loaded and (self.has_activate or self.has_deactivate)

    @property
    def asks(self) -> list[BoilerDecision]:
        """The decisions in which the decider was asked."""
        return [d for d in self.decisions if d.asked]

    @property
    def burning(self) -> bool:
        """The boiler as the last effective command left it."""
        return bool(self.trace) and self.trace[-1]

    def request_decision(self) -> None:
        if self._in_answer:
            raise RuntimeError("a decision was requested from inside the decider's answer")
        self.requests += 1
        if not self._queued:
            self._queued = True
            self.api.hass.loop.call_soon(self._run_queued)

    def _run_queued(self) -> None:
        self._queued = False
        self.decide()

    def decide(self, *, delay_elapsed: bool = False) -> None:
        """One decision, now: what VT does for a change on its side (M1)."""
        if self.starting:
            return
        decider = self.api.get_central_boiler_decider()
        if not self.loaded and decider is not None:
            if self.is_on is not True:
                self._drop_start()
            return
        answer: Any = None
        asked = False
        if decider is not None:
            asked = True
            request = CentralBoilerDecisionRequest(self.threshold_decision, self.is_on)
            self._in_answer = True
            try:
                answer = decider.decide_central_boiler(request)
            except Exception as err:  # VT logs it and lets the thresholds decide (M3)
                answer = err
            finally:
                self._in_answer = False
        wanted = answer if isinstance(answer, bool) else self.threshold_decision
        self.decisions.append(
            BoilerDecision(
                self.threshold_decision,
                self.is_on,
                asked,
                answer if asked else None,
                wanted,
            )
        )
        self._apply(wanted, delay_elapsed)

    def _drop_start(self) -> None:
        self.pending_start = self._delay_served = False
        self.start_due = None

    def _apply(self, wanted: bool, delay_elapsed: bool) -> None:
        if not wanted:
            self._drop_start()
            if self.is_on is not False:
                self._send(False)
            return
        if self.pending_start and not delay_elapsed:
            return  # "already scheduled" (M13)
        if self.is_on is True:
            return
        if self.activation_delay_s > 0 and not (delay_elapsed or self._delay_served):
            self.pending_start = True
            self.start_due = dt_util.utcnow() + timedelta(seconds=self.activation_delay_s)
            return
        self._drop_start()
        self._send(True)

    def _send(self, on: bool) -> None:
        missing = not (self.has_activate if on else self.has_deactivate)
        if missing:
            self.is_on = on  # nothing to call, and still set (M7)
            return
        if self.fail_command == "entity":
            self._delay_served = on
            return
        self.commands.append(on)
        if self.fail_command == "call":
            return  # a missing service or bad data: is_on as it was
        self.is_on = on
        if self.fail_command == "executing":
            return  # the call went out and failed while executing: is_on set, no effect
        self.trace.append(on)

    def set_thresholds(self, heat: bool) -> None:
        """The thresholds now say ``heat``: VT decides (M1)."""
        self.threshold_decision = heat
        self.decide()

    def finish_delay(self) -> None:
        """The activation delay ended: VT decides again (M1) and, when the answer is still heat,
        sends the start."""
        self.decide(delay_elapsed=True)

    def finish_starting(self) -> None:
        """All thermostats started: VT decides, also for a request made meanwhile (M1, M4)."""
        self.starting = False
        self.decide()

    def reload_central(self) -> None:
        """VT's central configuration is unloaded (its reload): the boiler stays as it is while a
        decider is registered (M5); ``central_loaded`` brings it back, ``is_on`` kept unless the
        commands changed."""
        self.loaded = False

    def central_loaded(self, *, commands_changed: bool = False) -> None:
        """VT's central configuration is loaded again and VT decides. ``is_on`` is kept over a
        reload (VT 88cda8f); only when the commands themselves changed (``commands_changed``) is
        it unknown again, since VT cannot know what the new commands left."""
        self.loaded = True
        if commands_changed:
            self.is_on = None
        self.decide()


class DeciderApi(VThermAPI):
    """VT's API as a VT with the decider's side would have it: the real ``VThermAPI`` with only the
    core's hook overridden (the plan's §9). With ``supported`` False it is the hook of a core that
    does not consult a decider (a registration raises ``NotSupported``)."""

    def __init__(self) -> None:
        super().__init__()
        self.boiler = FakeBoiler(self)
        self.supported = True

    def _get_central_boiler_runtime(self) -> Any:
        return self.boiler if self.supported else None


class RecordingApi(DeciderApi):
    """A ``DeciderApi`` that records which decider method was called, and can be made to fail."""

    def __init__(self) -> None:
        super().__init__()
        self.calls: list[str] = []
        self.fail_register: Exception | None = None
        self.fail_request: Exception | None = None
        self.hand_back: Any = ABSENT
        """What ``register_central_boiler_decider`` returns instead of the remover, when set."""
        self.remover: Any = None
        """The real remover the last registration returned: the test calls it to remove the
        registration as another party would."""

    def register_central_boiler_decider(self, decider: Any) -> Any:
        self.calls.append("register")
        if self.fail_register is not None:
            raise self.fail_register
        remover = super().register_central_boiler_decider(decider)
        self.remover = remover
        return remover if self.hand_back is ABSENT else self.hand_back

    def get_central_boiler_decider(self) -> Any:
        self.calls.append("get")
        return super().get_central_boiler_decider()

    def request_central_boiler_decision(self) -> None:
        self.calls.append("request")
        if self.fail_request is not None:
            raise self.fail_request
        super().request_central_boiler_decision()


class OtherDecider:
    """Another plugin's decider: a plain function, answering what is set."""

    def __init__(self, answer: bool | None = None) -> None:
        self.answer = answer
        self.asked = 0

    def decide_central_boiler(self, request: object) -> bool | None:
        self.asked += 1
        return self.answer


def decider_api(hass: HomeAssistant, cls: type[DeciderApi] = DeciderApi) -> Any:
    """VT is loaded and has stored a fresh ``cls`` API, as ``async_setup`` does."""
    vt_loaded(hass)
    api = cls.get_vtherm_api(hass)
    assert isinstance(api, cls)
    return api


def replace_api(hass: HomeAssistant, cls: type[DeciderApi] = DeciderApi) -> Any:
    """VT stores a new API object (as after a full restart of its integration)."""
    hass.data[VT_DOMAIN].pop(API_KEY, None)
    return decider_api(hass, cls)


# --- Home Assistant dressed as VT ----------------------------------------------------------------


def vt_loaded(hass: HomeAssistant) -> None:
    """VT is loaded: its domain is among the components (it stores no API here)."""
    hass.config.components.add(VT_DOMAIN)


def store_api(hass: HomeAssistant, api: object) -> None:
    """VT has stored its API, as ``async_setup`` does, and is loaded."""
    vt_loaded(hass)
    hass.data.setdefault(VT_DOMAIN, {})[API_KEY] = api


def reset_vtherm_api_class() -> None:
    """Reset the class-level ``_hass`` of VT's API (and of every subclass that holds its own), so
    no test sees another's Home Assistant. ``get_vtherm_api(hass)`` sets it on the class it is
    called on."""
    pending = [VThermAPI]
    while pending:
        cls = pending.pop()
        if "_hass" in cls.__dict__:
            cls._hass = None  # type: ignore[assignment]
        pending.extend(cls.__subclasses__())


def vtherm_api_hass() -> Any:
    """The Home Assistant VT's API class remembers: None while nobody called ``get_vtherm_api``
    (which would also have created an API) in this test."""
    return VThermAPI._hass


@contextmanager
def loop_errors(hass: HomeAssistant) -> Iterator[list[dict[str, Any]]]:
    """Collect what the event loop reports about a failing callback instead of letting the test
    harness fail the test: for tests that check a plugin call never raises into its caller."""
    loop = asyncio.get_running_loop()
    previous = loop.get_exception_handler()
    caught: list[dict[str, Any]] = []
    loop.set_exception_handler(lambda _loop, context: caught.append(context))
    try:
        yield caught
    finally:
        loop.set_exception_handler(previous)


def add_vt_entry(
    hass: HomeAssistant,
    entry_id: str,
    *,
    counted: object = True,
    title: str | None = None,
    data: dict[str, Any] | None = None,
    central: bool = False,
    disabled: bool = False,
    state: ConfigEntryState | None = None,
    climate: str | None = "enabled",
) -> MockConfigEntry:
    """A VT config entry as the user's would be: ``counted`` the central-boiler flag in its data
    (``...`` leaves it out), a title, the central configuration if ``central``; and, unless
    ``climate`` is None, its climate entity in the registry (``"enabled"`` or ``"disabled"``)."""
    entry_data: dict[str, Any] = {}
    if counted is not ...:
        entry_data["used_by_controls_central_boiler"] = counted
    if central:
        entry_data["thermostat_type"] = "thermostat_central_config"
    entry_data.update(data or {})
    entry = MockConfigEntry(
        domain=VT_DOMAIN,
        entry_id=entry_id,
        title=title or f"Zone {entry_id}",
        data=entry_data,
        disabled_by=ConfigEntryDisabler.USER if disabled else None,
    )
    entry.add_to_hass(hass)
    if state is not None:
        entry.mock_state(hass, state)
    if climate is not None:
        er.async_get(hass).async_get_or_create(
            "climate",
            VT_DOMAIN,
            entry_id,
            suggested_object_id=f"test_{entry_id}",
            disabled_by=er.RegistryEntryDisabler.USER if climate == "disabled" else None,
        )
    return entry


def climate_entity(entry_id: str) -> str:
    """The entity id ``add_vt_entry`` gives an entry's climate."""
    return f"climate.test_{entry_id}"


def central_infos(
    activate: object = "script.test_boiler_on",
    deactivate: object = "script.test_boiler_off",
    delay: object = ABSENT,
    **extra: Any,
) -> dict[str, Any]:
    """A thermostat's merged settings as VT 13.0.2 gives them with a central boiler (plan F8): the
    two commands (``ABSENT`` leaves a key out), the activation delay, anything else in ``extra``."""
    infos: dict[str, Any] = {}
    for key, value in (
        (ACTIVATE_KEY, activate),
        (DEACTIVATE_KEY, deactivate),
        (DELAY_KEY, delay),
    ):
        if value is not ABSENT:
            infos[key] = value
    infos.update(extra)
    return infos


def add_link(hass: HomeAssistant, unique_id: str, **values: Any) -> FakeRuntime:
    """A link the plugin holds for a VT thermostat, as VT makes it by asking the plugin's factory:
    the thermostat's fake runtime (``values`` its properties) is returned."""
    from custom_components.vtherm_zone_boiler_demand.zones import ZoneLinkFactory

    runtime = FakeRuntime(hass, unique_id=unique_id, **values)
    link = ZoneLinkFactory(hass).create(runtime)
    assert link.unique_id == unique_id
    return runtime


THRESHOLD_ENTITIES = {
    "count": "number.test_boiler_count_threshold",
    "power": "number.test_boiler_power_threshold",
}
"""Where ``add_threshold`` puts VT's two thresholds."""


def add_threshold(hass: HomeAssistant, kind: str, state: str | None, unit: object = "W") -> str:
    """One of VT's thresholds (``"count"`` or ``"power"``) as a number entity with its state as
    text (``None``: registered, but no state yet). The power threshold has its ``unit``, as VT
    gives it one always (``ABSENT``: none)."""
    unique_id = {
        "count": COUNT_THRESHOLD_UNIQUE_ID,
        "power": POWER_THRESHOLD_UNIQUE_ID,
    }[kind]
    entity_id = THRESHOLD_ENTITIES[kind]
    er.async_get(hass).async_get_or_create(
        "number", VT_DOMAIN, unique_id, suggested_object_id=entity_id.split(".")[1]
    )
    attributes = {} if kind == "count" or unit is ABSENT else {"unit_of_measurement": unit}
    if state is not None:
        hass.states.async_set(entity_id, state, attributes)
    return entity_id


@dataclass
class NumberService:
    """The ``number.set_value`` service as a test host has it: it records every call and answers as
    ``mode`` says — ``"take"`` (the entity shows the value after ``delay_s``), ``"ignore"`` (accepts
    the call, the entity does not change) or ``"refuse"`` (raises)."""

    hass: HomeAssistant
    mode: str = "take"
    delay_s: float = 0.0
    shown: str = "1"
    """How the entity shows the value it took."""
    calls: list[dict[str, Any]] = field(default_factory=list)

    def register(self) -> NumberService:
        async def handle(call: ServiceCall) -> None:
            self.calls.append(dict(call.data))
            if self.mode == "refuse":
                raise HomeAssistantError("the number refuses the value")
            if self.mode == "take":
                if self.delay_s > 0:
                    await asyncio.sleep(self.delay_s)
                for entity_id in _entity_ids(call.data.get("entity_id")):
                    self.hass.states.async_set(entity_id, self.shown)

        self.hass.services.async_register("number", "set_value", handle)
        return self


def _entity_ids(value: object) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, list | tuple):
        return [item for item in value if isinstance(item, str)]
    return []


def set_state(hass: HomeAssistant, entity_id: str, state: str, **attributes: Any) -> None:
    hass.states.async_set(entity_id, state, attributes)
