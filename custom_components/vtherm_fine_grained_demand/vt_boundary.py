"""VT's central state, as the plugin observes it: VT's boiler, its thresholds, its central mode.

The only module that reads VT's central boiler. It reads Home Assistant's entity registry and
states only — never VT's objects — and writes nothing: no service, no state, no event. VT's own
boiler sensor is found by its fixed unique id, and counts only when it is really there: enabled,
with a state that is not Home Assistant's "restored" placeholder (E3-20). When it is missing, the
entity the user picked in a repair (E3) is read instead, its state only.

The house's gate (``heating_allowed``) follows VT's central mode: VT not loaded, or the mode not
readable, leaves the decision to VT; "Stopped" means no heat only when every counted zone obeys
the central mode (a zone that ignores it is still heated by VT); "Cool only" leaves the decision
to VT, since VT's boiler counts a cooling zone's active device too; the heating modes, or no
central configuration at all, let the zones' own state decide.

Nothing here raises: whatever cannot be read is unknown, logged at DEBUG.
"""

from __future__ import annotations

import logging
import math
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, Final

from homeassistant.const import (
    ATTR_RESTORED,
    STATE_OFF,
    STATE_ON,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
)
from homeassistant.helpers import entity_registry as er

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant, State

_LOGGER = logging.getLogger(__name__)


def _vt_domain() -> str:
    """VT's domain from ``vtherm_api``; its known value when the library cannot be imported."""
    try:
        from vtherm_api.const import DOMAIN
    except ImportError:
        return "versatile_thermostat"
    return str(DOMAIN)


VT_DOMAIN: Final[str] = _vt_domain()
BOILER_UNIQUE_ID: Final = "central_boiler_state"
"""VT's boiler sensor (platform ``binary_sensor``, VT's domain)."""
COUNT_THRESHOLD_UNIQUE_ID: Final = "boiler_activation_threshold"
"""VT's threshold of active devices (platform ``number``, VT's domain)."""
POWER_THRESHOLD_UNIQUE_ID: Final = "boiler_power_activation_threshold"
"""VT's threshold of active power (platform ``number``, VT's domain)."""
CENTRAL_MODE_UNIQUE_ID: Final = "central_mode"
"""VT's central mode (platform ``select``, VT's domain)."""
MODES_HEATING: Final = frozenset({"Auto", "Heat only", "Frost protection"})
"""Central modes in which VT lets the zones heat by their own state."""
MODES_STOPPING: Final = frozenset({"Stopped"})
"""Central modes in which VT turns every obeying zone off."""

_READY_ATTR: Final = "is_central_boiler_ready"
_CONFIGURED_ATTR: Final = "is_central_boiler_configured"
_MANAGER_ATTR: Final = "central_boiler_manager"
_MANAGER_IS_ON: Final = "is_on"


class BoilerSource(StrEnum):
    """Where VT's boiler state is read from."""

    FOUND = "found"
    """VT's own sensor, by its unique id."""
    PICKED = "picked"
    """The entity the user picked in a repair."""
    MISSING = "missing"
    """Neither."""


class BoilerState(StrEnum):
    """VT's boiler, as read."""

    ON = "on"
    OFF = "off"
    UNKNOWN = "unknown"
    NOT_READY = "not_ready"
    UNAVAILABLE = "unavailable"
    MISSING = "missing"


@dataclass(frozen=True, slots=True)
class VtCentral:
    """VT's central state at one moment."""

    vt_loaded: bool
    boiler_entity_id: str | None
    boiler_source: BoilerSource
    boiler: BoilerState
    boiler_on: bool | None
    """True only for ``BoilerState.ON``, False only for ``BoilerState.OFF``."""
    configured: bool | None
    """VT's sensor's ``is_central_boiler_configured`` when a bool, else None."""
    count_threshold: float | None
    power_threshold: float | None
    central_mode: str | None
    """The central-mode select's state as read; None when it has no state, is not found, or
    cannot be read."""
    central_mode_found: bool
    """The select exists, enabled, in the entity registry; True also when the registry cannot be
    read (then ``central_mode`` is None: unknown, not absent)."""
    boiler_restored: bool = False
    """The picked entity's state is Home Assistant's "restored" placeholder: registered, but no
    integration provides it (not really there). False for VT's own sensor and without a pick."""


def _registry(hass: HomeAssistant) -> er.EntityRegistry | None:
    try:
        return er.async_get(hass)
    except Exception:  # anything unreadable is unknown, never raised into a caller
        _LOGGER.debug("Could not read the entity registry", exc_info=True)
        return None


def _lookup(
    registry: er.EntityRegistry | None, domain: str, unique_id: str
) -> tuple[str | None, bool]:
    """The entity id VT registered under ``unique_id`` in ``domain`` (None when not found), and
    whether the registry could be read at all."""
    if registry is None:
        return None, False
    try:
        entity_id = registry.async_get_entity_id(domain, VT_DOMAIN, unique_id)
    except Exception:
        _LOGGER.debug("Could not look up %s.%s", domain, unique_id, exc_info=True)
        return None, False
    return (entity_id if isinstance(entity_id, str) and entity_id else None), True


def _entity_id(registry: er.EntityRegistry | None, domain: str, unique_id: str) -> str | None:
    """The entity id VT registered under ``unique_id`` in ``domain``; None when not found or the
    registry cannot be read."""
    return _lookup(registry, domain, unique_id)[0]


def _enabled(registry: er.EntityRegistry, entity_id: str) -> bool | None:
    """Whether the registry entry exists and is enabled; None when it cannot be read."""
    try:
        entry = registry.async_get(entity_id)
    except Exception:
        _LOGGER.debug("Could not read the registry entry of %s", entity_id, exc_info=True)
        return None
    return entry is not None and entry.disabled_by is None


def _state(hass: HomeAssistant, entity_id: str | None) -> State | None:
    if entity_id is None:
        return None
    try:
        return hass.states.get(entity_id)
    except Exception:
        _LOGGER.debug("Could not read the state of %s", entity_id, exc_info=True)
        return None


def _vt_loaded(hass: HomeAssistant) -> bool:
    try:
        return VT_DOMAIN in hass.config.components
    except Exception:
        _LOGGER.debug("Could not read the loaded components", exc_info=True)
        return False


def _really_there(state: State | None) -> bool:
    """Whether VT's boiler sensor is really provided: it has a state, and not Home Assistant's
    placeholder (``restored: True``) for a registered entity no integration provides — as after
    VT's central boiler was turned off (E3-20). Attributes that cannot be read leave the sensor
    there, its state unknown (``_boiler_state`` reads them again), as before E3-20."""
    if state is None:
        return False
    try:
        return state.attributes.get(ATTR_RESTORED) is not True
    except Exception:
        _LOGGER.debug("Could not read the attributes of VT's boiler sensor", exc_info=True)
        return True


def _boiler_state(state: State | None, found: bool) -> BoilerState:
    """The boiler as its entity shows it; VT's own attributes only for VT's own sensor."""
    if state is None:
        return BoilerState.MISSING
    value = state.state
    if value == STATE_UNAVAILABLE:
        return BoilerState.UNAVAILABLE
    if value == STATE_UNKNOWN:
        return BoilerState.UNKNOWN
    if found:
        attributes = state.attributes
        if attributes.get(_READY_ATTR) is False:
            return BoilerState.NOT_READY
        manager = attributes.get(_MANAGER_ATTR)
        if isinstance(manager, Mapping) and manager.get(_MANAGER_IS_ON) is None:
            return BoilerState.UNKNOWN
    if value == STATE_ON:
        return BoilerState.ON
    if value == STATE_OFF:
        return BoilerState.OFF
    return BoilerState.UNKNOWN


def _threshold(
    hass: HomeAssistant, registry: er.EntityRegistry | None, unique_id: str
) -> float | None:
    """A threshold number's state as a finite number; None for anything else."""
    state = _state(hass, _entity_id(registry, "number", unique_id))
    if state is None:
        return None
    try:
        number = float(state.state)
    except TypeError, ValueError:
        return None
    return number if math.isfinite(number) else None


def read_central(hass: HomeAssistant, picked: str | None = None) -> VtCentral:
    """VT's central state from Home Assistant's registry and states; never raises."""
    vt_loaded = _vt_loaded(hass)
    registry = _registry(hass)

    boiler_id = _entity_id(registry, "binary_sensor", BOILER_UNIQUE_ID)
    boiler_state: State | None = None
    restored = False
    if boiler_id is not None and registry is not None and _enabled(registry, boiler_id) is True:
        boiler_state = _state(hass, boiler_id)
    if boiler_id is not None and _really_there(boiler_state):
        source = BoilerSource.FOUND
    elif isinstance(picked, str) and picked:
        source, boiler_id = BoilerSource.PICKED, picked
        boiler_state = _state(hass, boiler_id)
        restored = boiler_state is not None and not _really_there(boiler_state)
    else:
        source, boiler_id, boiler_state = BoilerSource.MISSING, None, None
    try:
        # Home Assistant's placeholder is no reading, whatever state it says: missing.
        boiler = (
            BoilerState.MISSING
            if restored
            else _boiler_state(boiler_state, source is BoilerSource.FOUND)
        )
    except Exception:
        _LOGGER.debug("Could not read VT's boiler state", exc_info=True)
        boiler = BoilerState.UNKNOWN
    configured: bool | None = None
    if source is BoilerSource.FOUND and boiler_state is not None:
        try:
            value = boiler_state.attributes.get(_CONFIGURED_ATTR)
        except Exception:
            _LOGGER.debug("Could not read VT's boiler configuration", exc_info=True)
            value = None
        configured = value if isinstance(value, bool) else None

    # A registry that cannot be read does not prove the select absent: it counts as found with
    # its mode unknown, so the house's gate leaves the decision to VT.
    mode_id, mode_readable = _lookup(registry, "select", CENTRAL_MODE_UNIQUE_ID)
    enabled = _enabled(registry, mode_id) if registry is not None and mode_id else None
    mode_found = not mode_readable or (mode_id is not None and enabled is not False)
    central_mode: str | None = None
    if mode_id is not None and enabled is True:
        mode_state = _state(hass, mode_id)
        if mode_state is not None and isinstance(mode_state.state, str):
            central_mode = mode_state.state

    boiler_on: bool | None = None
    if boiler is BoilerState.ON:
        boiler_on = True
    elif boiler is BoilerState.OFF:
        boiler_on = False

    return VtCentral(
        vt_loaded=vt_loaded,
        boiler_entity_id=boiler_id,
        boiler_source=source,
        boiler=boiler,
        boiler_on=boiler_on,
        configured=configured,
        count_threshold=_threshold(hass, registry, COUNT_THRESHOLD_UNIQUE_ID),
        power_threshold=_threshold(hass, registry, POWER_THRESHOLD_UNIQUE_ID),
        central_mode=central_mode,
        central_mode_found=mode_found,
        boiler_restored=restored,
    )


def _finite(value: object) -> float | None:
    """``value`` as a finite number; None for anything else (None, a bool, text, NaN, infinity,
    an int too large for a float)."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    try:
        number = float(value)
    except OverflowError:
        return None
    return number if math.isfinite(number) else None


def count_threshold_off(value: object) -> bool | None:
    """Whether VT's threshold of active devices is off as VT reads it: VT truncates it to an
    integer and treats 0 as "this criterion off", so ``0 ≤ value < 1`` is off (the same in VT
    12.1.1 and 13.0.2). None — no verdict — when the value is not a finite number; a value below
    0 is outside VT's range and is not called off. Never raises."""
    number = _finite(value)
    return None if number is None else 0.0 <= number < 1.0


def power_threshold_off(value: object) -> bool | None:
    """Whether VT's power threshold is off as VT 13.0.2 reads it: VT keeps the decimals and only
    0 is "this criterion off", so half a kilowatt is a working threshold. VT 12.1.1 still
    truncated it to an integer, so there a value between 0 and 1 is off too, and this function
    does not say so. None — no verdict — when the value is not a finite number; a value below 0
    is outside VT's range and is not called off. Never raises."""
    number = _finite(value)
    return None if number is None else number == 0.0


def is_vt_boiler(hass: HomeAssistant, entity_id: object) -> bool:
    """Whether ``entity_id`` is VT's own boiler sensor (the entity id VT's fixed unique id
    resolves to), there or left behind. False for anything but a non-empty string, without VT's
    sensor in the registry, or when the registry cannot be read. Never raises."""
    if not isinstance(entity_id, str) or not entity_id:
        return False
    found = _entity_id(_registry(hass), "binary_sensor", BOILER_UNIQUE_ID)
    return found is not None and found == entity_id


def really_there(hass: HomeAssistant, entity_id: str) -> bool:
    """Whether ``entity_id`` is really provided: a state, and not Home Assistant's "restored"
    placeholder for a registered entity no integration provides. Never raises."""
    return _really_there(_state(hass, entity_id))


def central_mode_entity_id(hass: HomeAssistant) -> str | None:
    """The central-mode select's entity id, so its changes can be followed; None when not found
    or the registry cannot be read. Never raises."""
    return _entity_id(_registry(hass), "select", CENTRAL_MODE_UNIQUE_ID)


def heating_allowed(central: VtCentral, all_obey: bool) -> bool | None:
    """The house's gate from VT's central mode: True lets the zones decide, False is "no heat",
    None leaves the decision to VT. ``all_obey``: every counted zone obeys the central mode."""
    if not central.vt_loaded:
        return None
    if not central.central_mode_found:
        return True
    mode = central.central_mode
    if mode is None or mode in (STATE_UNKNOWN, STATE_UNAVAILABLE):
        return None
    if mode in MODES_HEATING:
        return True
    if mode in MODES_STOPPING:
        return False if all_obey is True else None
    return None
