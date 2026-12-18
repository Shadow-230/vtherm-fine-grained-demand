"""Test doubles for what VT hands a plugin, and helpers to dress Home Assistant as VT would.

Nothing here is VT's code: a plain runtime whose properties are the ones the plugin's interface
lists (``vtherm_api``'s ``InterfaceThermostatRuntime``), a plain API that records the registrations,
and small helpers for the registry, the config entries and the states VT's own entities would have.
"""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

from homeassistant.config_entries import ConfigEntryDisabler, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant.common import MockConfigEntry

VT_DOMAIN = "versatile_thermostat"
"""VT's domain (an interface fact)."""
API_KEY = "vtherm_api"
"""The key under which VT stores its API in ``hass.data[VT_DOMAIN]`` (an interface fact)."""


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
    it. ``last_temperature_measure`` and ``underlying_diagnostics`` are optional capabilities and
    start absent (the attribute does not exist) until set.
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
    last_temperature_measure = _Settable(ABSENT)
    underlying_diagnostics = _Settable(ABSENT)

    def __init__(self, hass: HomeAssistant, **values: Any) -> None:
        self.hass = hass
        self.entry_infos = {}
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
    """What an underlying diagnostic carries, of the fields the plugin may read."""

    entity_id: str = "climate.test_underlying"
    is_initialized: bool = True
    is_available: bool = True


class FakeApi:
    """A plain stand-in for VT's API: it records the feature-manager registrations."""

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
    from vtherm_api.vtherm_api import VThermAPI

    pending = [VThermAPI]
    while pending:
        cls = pending.pop()
        if "_hass" in cls.__dict__:
            cls._hass = None  # type: ignore[assignment]
        pending.extend(cls.__subclasses__())


def vtherm_api_hass() -> Any:
    """The Home Assistant VT's API class remembers: None while nobody called ``get_vtherm_api``
    (which would also have created an API) in this test."""
    from vtherm_api.vtherm_api import VThermAPI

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


CENTRAL_BOILER_ENTITY = "binary_sensor.test_central_boiler"
"""Where ``add_central_boiler`` puts VT's boiler sensor."""
THRESHOLD_ENTITIES = {
    "count": "number.test_boiler_count_threshold",
    "power": "number.test_boiler_power_threshold",
}
"""Where ``add_threshold`` puts VT's two thresholds."""


def add_central_boiler(hass: HomeAssistant, *, state: str = "off", configured: Any = True) -> str:
    """VT's central boiler sensor, found by the unique id VT gives it, with its state and its
    ``is_central_boiler_configured`` attribute (``...`` leaves the attribute out)."""
    from custom_components.vtherm_fine_grained_demand.vt_boundary import BOILER_UNIQUE_ID

    er.async_get(hass).async_get_or_create(
        "binary_sensor", VT_DOMAIN, BOILER_UNIQUE_ID, suggested_object_id="test_central_boiler"
    )
    attributes = {} if configured is ... else {"is_central_boiler_configured": configured}
    hass.states.async_set(CENTRAL_BOILER_ENTITY, state, attributes)
    return CENTRAL_BOILER_ENTITY


def add_threshold(hass: HomeAssistant, kind: str, state: str | None) -> str:
    """One of VT's thresholds (``"count"`` or ``"power"``) as a number entity with its state as
    text (``None``: registered, but no state yet)."""
    from custom_components.vtherm_fine_grained_demand import vt_boundary

    unique_id = {
        "count": vt_boundary.COUNT_THRESHOLD_UNIQUE_ID,
        "power": vt_boundary.POWER_THRESHOLD_UNIQUE_ID,
    }[kind]
    entity_id = THRESHOLD_ENTITIES[kind]
    er.async_get(hass).async_get_or_create(
        "number", VT_DOMAIN, unique_id, suggested_object_id=entity_id.split(".")[1]
    )
    if state is not None:
        hass.states.async_set(entity_id, state)
    return entity_id


def set_state(hass: HomeAssistant, entity_id: str, state: str, **attributes: Any) -> None:
    hass.states.async_set(entity_id, state, attributes)
