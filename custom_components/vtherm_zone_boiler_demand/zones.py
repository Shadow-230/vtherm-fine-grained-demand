"""The zones: the VT thermostats VT's central boiler counts, and how each is read.

The only module that reads the zones. A zone is one VT thermostat whose entry ticks "used by the
central boiler", enabled, with its climate entity enabled; every other VT thermostat is listed as
"other". The plugin reaches each thermostat through VT's plugin interface: one feature-manager
factory is registered with VT's API once VT has stored it — the plugin never creates that API,
since VT would then reuse a bare one — and VT asks it for a manager (a "link") per thermostat.
The links live in a registry that outlives the plugin's reloads: VT keeps the managers it holds,
so a reloaded plugin reads them again at once.

A link observes only: it adds nothing to VT's thermostat, tells VT "no change", and never
evaluates inside VT's calls — it schedules the plugin's evaluation for the next turn of the event
loop. Every method catches every exception: nothing of the plugin's reaches VT.

Reading a zone gathers raw values (``ZoneRaw``) for the pure rules in ``core.reading``, all from
the thermostat's runtime view and never from an entity's state: VT's mode, requested mode and off
reason, the demand, the temperatures in °C, the temperature's age by VT's own clock
(``last_temperature_measure``), VT's emitter verdict and whether an underlying is unknown, VT's
action, the thermostat's kind and VT's safety delay, with whether VT's configuration could be read
at all (``config_read``: a delay missing from a configuration that was read is a repair, one from a
configuration that was not read is unknown). The temperature's clock is needed: a VT that does not
offer ``last_temperature_measure``, or raises at it, cannot be read (``read_error``). Only
``underlying_diagnostics`` and ``hvac_action`` are optional: absent or raising, they are skipped.

What a thermostat's config entry says by itself (``VtZone``: its power, whether VT works out a
percentage for it, a relay's cycle) is read with the list of the zones, so it is known without a
link too.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum
from itertools import count
from types import MappingProxyType
from typing import TYPE_CHECKING, Final

from homeassistant.const import UnitOfTemperature
from homeassistant.helpers import entity_registry as er
from homeassistant.util.hass_dict import HassKey
from homeassistant.util.unit_conversion import TemperatureConverter
from vtherm_api.const import DOMAIN as VT_API_DOMAIN
from vtherm_api.const import VTHERM_API_NAME

from .const import DOMAIN
from .core.reading import SWITCH_TYPE, ZoneRaw, power_of, safety_delay_s

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)

VT_DOMAIN: Final[str] = VT_API_DOMAIN
API_NAME: Final[str] = VTHERM_API_NAME
"""The key under which VT stores its API in its ``hass.data``."""
MANAGER_NAME: Final = DOMAIN
"""The feature manager's name in VT."""
LINKS_KEY: HassKey[dict[str, ZoneLink]] = HassKey(f"{DOMAIN}_links")
"""The links by thermostat unique id; survives the plugin's reloads."""
NOTIFY_KEY: HassKey[Callable[[], None]] = HassKey(f"{DOMAIN}_notify")
"""The runtime's request for an evaluation, set while it runs."""
COUNTED_KEY: Final = "used_by_controls_central_boiler"
TYPE_KEY: Final = "thermostat_type"
CENTRAL_TYPE: Final = "thermostat_central_config"
VALVE_TYPE: Final = "thermostat_over_valve"
CLIMATE_TYPE: Final = "thermostat_over_climate"
REGULATION_KEY: Final = "auto_regulation_mode"
VALVE_REGULATION: Final = "auto_regulation_valve"
"""The regulation with which VT itself opens the valves of a thermostat over climates."""
SAFETY_DELAY_KEY: Final = "safety_delay_min"
POWER_KEY: Final = "device_power"
UNIT_KEY: Final = "power_unit"
CYCLE_KEY: Final = "cycle_min"
SHORTEST_CYCLE_S: Final = 60.0
"""VT takes a shorter cycle as one minute."""


class Registration(StrEnum):
    """The factory's registration with VT's API."""

    WAITING = "waiting"
    """VT not loaded, or no API stored yet."""
    REGISTERED = "registered"
    UNSUPPORTED = "unsupported"
    """VT's API has no feature managers, or refused the factory."""


@dataclass(frozen=True, slots=True)
class VtZone:
    """A VT thermostat, as its config entry says."""

    unique_id: str
    title: str
    counted: bool
    """VT's central boiler counts it: entry and climate enabled, the flag ticked."""
    power_w: float | None = None
    """Its emitter's power in watts; None where nobody has given one."""
    has_percent: bool | None = None
    """Whether VT works out a percentage for it; None when its kind is not known."""
    relay_cycle_s: float | None = None
    """A relay's cycle, seconds; None for any other kind, or without a usable cycle."""


def _notify(hass: HomeAssistant) -> None:
    """Schedule the runtime's evaluation for the next turn of the event loop, never inline."""
    notify = hass.data.get(NOTIFY_KEY)
    if callable(notify):
        hass.loop.call_soon(notify)


def _readable_id(thermostat: object) -> str | None:
    try:
        unique_id = getattr(thermostat, "unique_id", None)
    except Exception:
        _LOGGER.debug("Could not read a thermostat's unique id", exc_info=True)
        return None
    return unique_id if isinstance(unique_id, str) and unique_id else None


def _links(hass: HomeAssistant) -> dict[str, ZoneLink]:
    """The links' registry, created once and kept across the plugin's reloads; anything else in its
    place is replaced, or no zone could be linked again."""
    registry = hass.data.get(LINKS_KEY)
    if not isinstance(registry, dict):
        registry = {}
        hass.data[LINKS_KEY] = registry
    return registry


_SERIALS: Final = count(1)
"""The links' serial numbers: none is given twice, unlike ``id()``, which Python may reuse."""


class ZoneLink:
    """VT's feature manager for one thermostat: it holds the thermostat's runtime for the plugin
    and does nothing in VT."""

    def __init__(self, hass: HomeAssistant, thermostat: object) -> None:
        self._hass = hass
        self._thermostat = thermostat
        self._unique_id = _readable_id(thermostat)
        self._serial = next(_SERIALS)

    @property
    def serial(self) -> int:
        """This link's own number: no other link, before or after it, has it."""
        return self._serial

    @property
    def runtime(self) -> object:
        """VT's runtime view of the thermostat."""
        return self._thermostat

    @property
    def unique_id(self) -> str | None:
        """The thermostat's unique id (its VT entry's id); None when unreadable."""
        return self._unique_id

    @property
    def entity_id(self) -> str | None:
        """The climate's entity id; None while Home Assistant has given it none, or when it is
        unreadable."""
        try:
            entity_id = getattr(self._thermostat, "entity_id", None)
        except Exception:
            _LOGGER.debug("Could not read a thermostat's entity id", exc_info=True)
            return None
        return entity_id if isinstance(entity_id, str) and entity_id else None

    def post_init(self, entry_infos: object) -> None:
        return None

    async def start_listening(self, force: bool = False) -> None:
        return None

    def stop_listening(self) -> None:
        """The thermostat is removed: the link leaves the registry if it is the one there."""
        try:
            registry = _links(self._hass)
            if self._unique_id is not None and registry.get(self._unique_id) is self:
                del registry[self._unique_id]
            _notify(self._hass)
        except Exception:
            _LOGGER.debug("Could not remove a zone's link", exc_info=True)

    async def refresh_state(self) -> bool:
        """VT's control cycle ended: the plugin evaluates again; nothing changed in VT."""
        try:
            _notify(self._hass)
        except Exception:
            _LOGGER.debug("Could not request an evaluation", exc_info=True)
        return False

    def restore_state(self, old_state: object) -> None:
        return None

    def add_listener(self, func: object) -> None:
        return None

    @property
    def is_configured(self) -> bool:
        return False

    @property
    def is_detected(self) -> bool:
        return False

    @property
    def name(self) -> str:
        return MANAGER_NAME

    @property
    def hass(self) -> HomeAssistant:
        return self._hass


class ZoneLinkFactory:
    """The factory VT asks for a link per thermostat."""

    def __init__(self, hass: HomeAssistant) -> None:
        self._hass = hass

    @property
    def name(self) -> str:
        return MANAGER_NAME

    def supports(self, thermostat: object) -> bool:
        return True

    def create(self, thermostat: object) -> ZoneLink:
        """A link for ``thermostat``, registered under its unique id (replacing an older one);
        unregistered when the id cannot be read. Never raises."""
        link = ZoneLink(self._hass, thermostat)
        try:
            if link.unique_id is not None:
                _links(self._hass)[link.unique_id] = link
            _notify(self._hass)
        except Exception:
            _LOGGER.debug("Could not register a zone's link", exc_info=True)
        return link


def stored_api(hass: HomeAssistant) -> object | None:
    """The API VT stored for itself; never created here (VT would reuse a bare one)."""
    try:
        data = hass.data.get(VT_DOMAIN)
        if not isinstance(data, Mapping):
            return None
        api: object | None = data.get(API_NAME)
    except Exception:
        _LOGGER.debug("Could not look up Versatile Thermostat's API", exc_info=True)
        return None
    return api


def _vt_loaded(hass: HomeAssistant) -> bool:
    try:
        return VT_DOMAIN in hass.config.components
    except Exception:
        _LOGGER.debug("Could not read the loaded components", exc_info=True)
        return False


class FactoryRegistration:
    """Registers the factory with the API VT stored, and again with each new one VT stores."""

    def __init__(self, hass: HomeAssistant) -> None:
        self._hass = hass
        self._factory = ZoneLinkFactory(hass)
        self._api: object | None = None
        """The API the factory was last registered with."""
        self._refused: object | None = None
        """The API that refused the factory: not asked again."""
        self._refusal_logged = False
        self.state = Registration.WAITING

    def check(self) -> bool:
        """Whether the factory is registered with the API VT stored now; never raises."""
        try:
            self.state = self._check()
        except Exception:
            _LOGGER.debug("Could not check the registration with VT's API", exc_info=True)
            self.state = Registration.WAITING
        return self.state is Registration.REGISTERED

    def _check(self) -> Registration:
        if not _vt_loaded(self._hass):
            return Registration.WAITING
        api = stored_api(self._hass)
        if api is None:
            return Registration.WAITING
        if api is self._api:
            return Registration.REGISTERED
        if api is self._refused:
            return Registration.UNSUPPORTED
        try:
            register = getattr(api, "register_feature_manager", None)
        except Exception:
            _LOGGER.debug("VT's API could not be asked for feature managers", exc_info=True)
            register = None
        if not callable(register):
            return Registration.UNSUPPORTED
        try:
            register(self._factory)
        except Exception:
            log = _LOGGER.debug if self._refusal_logged else _LOGGER.warning
            log(
                "Could not register with Versatile Thermostat's API; the zones cannot be read",
                exc_info=True,
            )
            self._refusal_logged = True
            self._refused = api
            return Registration.UNSUPPORTED
        self._api = api
        return Registration.REGISTERED

    def stop(self) -> None:
        """Unregister the factory from the API it was registered with; never raises."""
        api, self._api = self._api, None
        self.state = Registration.WAITING
        if api is None:
            return
        try:
            unregister = getattr(api, "unregister_feature_manager", None)
            if callable(unregister):
                unregister(MANAGER_NAME)
        except Exception:
            _LOGGER.debug("Could not unregister from VT's API", exc_info=True)


def _registry(hass: HomeAssistant) -> er.EntityRegistry | None:
    try:
        return er.async_get(hass)
    except Exception:
        _LOGGER.debug("Could not read the entity registry", exc_info=True)
        return None


def _climate_id(registry: er.EntityRegistry | None, unique_id: str) -> str | None:
    if registry is None:
        return None
    try:
        entity_id = registry.async_get_entity_id("climate", VT_DOMAIN, unique_id)
    except Exception:
        _LOGGER.debug("Could not look up the climate of %s", unique_id, exc_info=True)
        return None
    return entity_id if isinstance(entity_id, str) and entity_id else None


def _climate_disabled(registry: er.EntityRegistry | None, unique_id: str) -> bool:
    """Whether the thermostat's climate is disabled in the entity registry; not in the registry
    (yet) or unreadable: not disabled."""
    entity_id = _climate_id(registry, unique_id)
    if registry is None or entity_id is None:
        return False
    try:
        entry = registry.async_get(entity_id)
    except Exception:
        _LOGGER.debug("Could not read the registry entry of %s", entity_id, exc_info=True)
        return False
    return entry is not None and entry.disabled_by is not None


def _power_w(data: Mapping[str, object]) -> float | None:
    """The power given for a thermostat, in watts. Exactly 1 is none, whatever its unit: VT's form
    fills in 1 W by itself, and VT's update of older entries made 1 kW of it."""
    power = data.get(POWER_KEY)
    return None if power == 1 else power_of(power, data.get(UNIT_KEY))


def _has_percent(data: Mapping[str, object]) -> bool | None:
    """Whether VT works out a percentage for a thermostat: VT builds it from these two fields, so
    this holds whether it is running or not. None for a kind not known."""
    kind = data.get(TYPE_KEY)
    if kind in (SWITCH_TYPE, VALVE_TYPE):
        return True
    if kind == CLIMATE_TYPE:
        return data.get(REGULATION_KEY) == VALVE_REGULATION
    return None


def _relay_cycle_s(data: Mapping[str, object]) -> float | None:
    """The cycle of a thermostat over relays, in seconds, as VT takes it."""
    if data.get(TYPE_KEY) != SWITCH_TYPE:
        return None
    cycle_s = safety_delay_s(data.get(CYCLE_KEY))  # minutes too, and usable by the same test
    return None if cycle_s is None else max(cycle_s, SHORTEST_CYCLE_S)


class ZonesUnreadable(Exception):
    """VT's config entries could not be read: the zones are unknown, not absent."""


def vt_zones(hass: HomeAssistant) -> tuple[VtZone, ...]:
    """Every VT thermostat but the central configuration, sorted by unique id.

    Raises ``ZonesUnreadable`` when VT's entries cannot be listed or read — never an empty
    answer then, which would read as "no zones" and drop their states. A registry lookup that
    fails for one entry leaves its climate counted as enabled (cautious: it stays a zone)."""
    try:
        entries = hass.config_entries.async_entries(VT_DOMAIN)
        registry = _registry(hass)
        found: list[VtZone] = []
        for entry in entries:
            data = entry.data
            if data.get(TYPE_KEY) == CENTRAL_TYPE:
                continue
            counted = (
                entry.disabled_by is None
                and data.get(COUNTED_KEY) is True
                and not _climate_disabled(registry, entry.entry_id)
            )
            found.append(
                VtZone(
                    unique_id=entry.entry_id,
                    title=str(entry.title),
                    counted=counted,
                    power_w=_power_w(data),
                    has_percent=_has_percent(data),
                    relay_cycle_s=_relay_cycle_s(data),
                )
            )
    except Exception as err:
        raise ZonesUnreadable("Could not read Versatile Thermostat's entries") from err
    return tuple(sorted(found, key=lambda zone: zone.unique_id))


def links(hass: HomeAssistant) -> Mapping[str, ZoneLink]:
    """The links by thermostat unique id, read-only; none when the registry is not one."""
    registry = hass.data.get(LINKS_KEY)
    return MappingProxyType(registry if isinstance(registry, dict) else {})


def links_token(hass: HomeAssistant) -> frozenset[int]:
    """Which links there are, by serial number: VT creates new ones when it reloads a thermostat,
    so another token means VT was reloaded, at least in part."""
    return frozenset(link.serial for link in links(hass).values())


def climate_entity_id(hass: HomeAssistant, unique_id: str) -> str | None:
    """The climate entity of a VT thermostat, by its link, else by the entity registry: to follow
    its changes, never to read it. None when neither knows it."""
    link = links(hass).get(unique_id)
    entity_id = link.entity_id if link is not None else None
    return entity_id if entity_id is not None else _climate_id(_registry(hass), unique_id)


def set_notify(hass: HomeAssistant, notify: Callable[[], None] | None) -> None:
    """Set, or clear with None, what a link calls (on the next loop turn) to ask for an
    evaluation."""
    if notify is None:
        hass.data.pop(NOTIFY_KEY, None)
    else:
        hass.data[NOTIFY_KEY] = notify


class _ReadError(Exception):
    """A property needed for the decision could not be read."""


def _attr(runtime: object, name: str) -> object:
    """A runtime property VT's API defines; raises as the runtime does."""
    return getattr(runtime, name)


def _mode_text(value: object) -> str | None:
    return None if value is None else str(value)


def _to_celsius(value: object, unit: str) -> object:
    """A number (not bool) converted to °C from ``unit``; anything else as given."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return value
    return TemperatureConverter.convert(float(value), unit, UnitOfTemperature.CELSIUS)


def _age_s(now: datetime, then: object) -> float | None:
    """Seconds from ``then`` (an aware datetime) to ``now``; None for anything else."""
    if not isinstance(then, datetime) or then.utcoffset() is None:
        return None
    return (now - then).total_seconds()


def _optional(runtime: object, name: str) -> object:
    """An optional runtime property: None when absent or raising."""
    try:
        return getattr(runtime, name, None)
    except Exception:
        _LOGGER.debug("Could not read the optional property %s", name, exc_info=True)
        return None


def entry_infos(runtime: object) -> Mapping[str, object] | None:
    """A thermostat's configuration, merged by VT with its central one; None when it cannot be
    read or is no mapping. The keys are VT's: any may be absent. Never raises."""
    try:
        infos = _attr(runtime, "entry_infos")
    except Exception:
        _LOGGER.debug("Could not read a thermostat's configuration", exc_info=True)
        return None
    return infos if isinstance(infos, Mapping) else None


def _underlyings_unknown(runtime: object) -> bool:
    """Whether VT says one of the zone's valves or underlying climates is unknown — VT folds that
    into "not active". A relay VT cannot read is not told apart from one that is off."""
    for valve in getattr(runtime, "valve_diagnostics", ()) or ():
        if getattr(valve, "is_active", None) is None:
            return True
    diagnostics = _optional(runtime, "underlying_diagnostics")
    if isinstance(diagnostics, tuple):
        for diagnostic in diagnostics:
            if not (
                getattr(diagnostic, "is_initialized", None) is True
                and getattr(diagnostic, "is_available", None) is True
            ):
                return True
    return False


def _regulated_valve_open(runtime: object) -> bool:
    """Whether VT itself says a thermostat over climates heats, with a climate that is not off.

    Where VT drives the opening of the climates' valves, its ``is_device_active`` also asks the
    climates to report heating, and some report idle while VT holds their valve open (VT's issue
    2322, open at 13.0.2). Its ``hvac_action`` follows the valve there, and on any other
    thermostat over climates it says what ``is_device_active`` says. A thermostat with relays or
    valves of its own is left to ``is_device_active``, and so is one whose properties raise."""
    if _optional(runtime, "valve_diagnostics"):
        return False
    diagnostics = _optional(runtime, "underlying_diagnostics")
    if not isinstance(diagnostics, tuple):
        return False
    running = any(
        _mode_text(getattr(diagnostic, "observed_hvac_mode", None)) not in (None, "off")
        for diagnostic in diagnostics
    )
    return running and _mode_text(_optional(runtime, "hvac_action")) == "heating"


def _no_climate_on(runtime: object) -> bool:
    """Whether every climate of a thermostat over climates is known to be off, or unavailable.

    With VT 13.1.0 such a thermostat is never active. In VT 14's first beta, where VT drives the
    opening of the climates' valves, ``is_device_active`` is the valves' reported opening alone,
    and a valve may still report open while its head is off or gone. All off, the zone is closed;
    with an unavailable one among them it is unknown (``_underlyings_unknown``). A climate that is
    there with a mode VT does not know proves nothing: VT's word stands, as it does for a
    thermostat with relays or valves of its own and for one whose properties raise."""
    if _optional(runtime, "valve_diagnostics"):
        return False
    diagnostics = _optional(runtime, "underlying_diagnostics")
    if not isinstance(diagnostics, tuple) or not diagnostics:
        return False
    return all(
        getattr(diagnostic, "is_available", None) is False
        or _mode_text(getattr(diagnostic, "observed_hvac_mode", None)) == "off"
        for diagnostic in diagnostics
    )


def _climates_off(runtime: object) -> bool:
    """``_no_climate_on`` for saying why a zone is shut: it never changes what is read of it."""
    try:
        return _no_climate_on(runtime)
    except Exception:
        _LOGGER.debug("Could not read whether a zone's climates are off", exc_info=True)
        return False


def read_zone(hass: HomeAssistant, link: ZoneLink | None, now: datetime) -> ZoneRaw:
    """What can be read of a zone at ``now`` (an aware UTC datetime); never raises. Without a
    link, nothing (``linked`` False)."""
    if link is None:
        return ZoneRaw()
    runtime = link.runtime
    errors: list[str] = []

    def needed(name: str, read: Callable[[], object]) -> object:
        """A value the decision needs; its failure marks the zone as a read error."""
        try:
            return read()
        except Exception:
            _LOGGER.debug("Could not read %s of a zone", name, exc_info=True)
            errors.append(name)
            return None

    unit = needed("Home Assistant's unit", lambda: str(hass.config.units.temperature_unit))
    infos = entry_infos(runtime)

    def temperature(name: str) -> object:
        value = _attr(runtime, name)
        if not isinstance(unit, str):
            raise _ReadError(name)
        return _to_celsius(value, unit)

    try:
        device_active: object = _attr(runtime, "is_device_active")
        if device_active is False:
            device_active = _regulated_valve_open(runtime)
        elif device_active is True and _no_climate_on(runtime):
            device_active = False
    except Exception:
        _LOGGER.debug("Could not read whether a zone's emitter is active", exc_info=True)
        device_active = None
    try:
        underlyings_unknown: bool | None = _underlyings_unknown(runtime)
    except Exception:
        _LOGGER.debug("Could not read a zone's underlyings", exc_info=True)
        underlyings_unknown = None

    raw = ZoneRaw(
        linked=True,
        mode=needed("its mode", lambda: _mode_text(_attr(runtime, "vtherm_hvac_mode"))),
        requested_mode=needed(
            "its requested mode", lambda: _mode_text(_attr(runtime, "requested_hvac_mode"))
        ),
        off_reason=needed("its off reason", lambda: _attr(runtime, "hvac_off_reason")),
        has_prop=needed("its algorithm", lambda: _attr(runtime, "has_prop")),
        on_percent=needed("its demand", lambda: _attr(runtime, "on_percent")),
        current_c=needed("its temperature", lambda: temperature("current_temperature")),
        target_c=needed("its setpoint", lambda: temperature("target_temperature")),
        temperature_age_s=needed(
            "its temperature's age",
            lambda: _age_s(now, _attr(runtime, "last_temperature_measure")),
        ),
        cycle_min=needed("its cycle", lambda: _attr(runtime, "cycle_min")),
        device_active=device_active,
        underlyings_unknown=underlyings_unknown,
        climates_off=_climates_off(runtime),
        safety_delay_min=infos.get(SAFETY_DELAY_KEY) if infos is not None else None,
        config_read=infos is not None,
        thermostat_type=infos.get(TYPE_KEY) if infos is not None else None,
        hvac_action=_mode_text(_optional(runtime, "hvac_action")),
    )
    return replace(raw, read_error=True) if errors else raw
