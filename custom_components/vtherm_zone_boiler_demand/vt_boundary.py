"""VT's central boiler: the plugin's answers to VT, and what the plugin knows of VT's boiler.

The only module that talks to VT's central boiler, and only through ``vtherm_api``:

- **The decider** (``BoilerDecider``): the object VT asks "heat or not?". It answers from memory
  with the command it is given — ``True`` heat, ``False`` no heat, ``None`` VT's thresholds decide
  — and remembers what VT passed. Whatever fails, or is not one of the three, is ``None``.
- **Its registration** (``DeciderRegistration``) with the API VT stored for itself. The library
  has the decider's methods whatever VT runs (but for an older one still in memory until Home
  Assistant restarts): only its typed error says that the running VT cannot ask. VT keeps one
  decider at a time; another one there is neither replaced nor taken over later.
- **What VT's central configuration says of the boiler** (``read_central``): whether its two
  commands are there and the activation delay, from a thermostat's merged configuration; and VT's
  two thresholds, the only values read from entities' states: the power's in watts too, by the unit
  its number shows.
- **The plugin's only write** (``set_count_threshold``): when the user confirmed it in a repair,
  and only while both thresholds are off, VT's number of active devices is set to 1.

VT sends the boiler's commands, never this module. Nothing here raises: whatever cannot be read is
unknown.
"""

from __future__ import annotations

import asyncio
import inspect
import logging
import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, Final

from homeassistant.components.number import ATTR_VALUE, SERVICE_SET_VALUE
from homeassistant.components.number import DOMAIN as NUMBER_DOMAIN
from homeassistant.const import ATTR_ENTITY_ID, ATTR_UNIT_OF_MEASUREMENT, UnitOfPower
from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.loader import async_get_loaded_integration
from vtherm_api.central_boiler import (
    CentralBoilerDeciderAlreadyRegisteredError,
    CentralBoilerDeciderNotConfiguredError,
    CentralBoilerDeciderNotSupportedError,
)

from .const import VT_REQUIRED
from .core.params import LEAST_POWER_W
from .core.reading import power_of
from .zones import VT_DOMAIN, entry_infos, links, stored_api

if TYPE_CHECKING:
    from homeassistant.core import Event, EventStateChangedData, HomeAssistant

_LOGGER = logging.getLogger(__name__)


COUNT_THRESHOLD_UNIQUE_ID: Final = "boiler_activation_threshold"
"""VT's threshold of active devices (platform ``number``, VT's domain)."""
POWER_THRESHOLD_UNIQUE_ID: Final = "boiler_power_activation_threshold"
"""VT's threshold of active power (platform ``number``, VT's domain)."""
ACTIVATE_KEY: Final = "central_boiler_activation_service"
DEACTIVATE_KEY: Final = "central_boiler_deactivation_service"
DELAY_KEY: Final = "central_boiler_activation_delay_sec"
"""VT's own names in its central configuration, not the API's: any may be absent."""
COUNT_THRESHOLD_SET: Final = 1.0
"""What the repair sets VT's threshold of active devices to."""
THRESHOLD_WAIT_S: Final = 5.0
"""How long the number may take to show the value it was set to."""

_DELAY_RANGE_S: Final = (0.0, 600.0)
"""The activation delays VT's form accepts, seconds."""


# --- the decider ---------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class VtAsk:
    """What VT passed, and got, the last time it asked."""

    thresholds: bool | None
    """What VT's thresholds would decide; None when VT passed no bool."""
    boiler_on: bool | None
    """The last command VT had sent before this question — not a reading of the boiler."""
    answer: bool | None
    at: float
    """When, on the runtime's clock."""


def _bool_of(source: object, name: str) -> bool | None:
    """The attribute when it is a bool; None for anything else, also when reading it raises."""
    try:
        value = getattr(source, name, None)
    except Exception:
        _LOGGER.debug("Could not read %s of VT's question", name, exc_info=True)
        return None
    return value if isinstance(value, bool) else None


class BoilerDecider:
    """What VT asks about its central boiler. It answers from memory: no input, no output.
    ``on_asked`` is told each question once it is answered; it cannot change the answer."""

    def __init__(
        self,
        command: Callable[[], bool | None],
        clock: Callable[[], float],
        on_asked: Callable[[VtAsk], None] | None = None,
    ) -> None:
        self._command = command
        self._clock = clock
        self._on_asked = on_asked
        self._asked: VtAsk | None = None
        self._failure_logged = False
        self._telling_failed = False
        """``on_asked`` failed the last time: its own flag, so neither failure hides the other."""

    @property
    def asked(self) -> VtAsk | None:
        """The last question and its answer; None while VT has not asked."""
        return self._asked

    def forget(self) -> None:
        """Drop the last question: it was another VT's."""
        self._asked = None

    def decide_central_boiler(self, request: object) -> bool | None:
        """True to heat, False not to, None to let VT's thresholds decide; never raises."""
        answer, good = self._answer()
        try:
            at = float(self._clock())
        except Exception:
            self._warn(
                "The clock of the plugin failed; Versatile Thermostat's thresholds decide",
                exc_info=True,
            )
            self._asked = None  # a question without its time is worth none: VT got None
            return None
        asked = VtAsk(
            thresholds=_bool_of(request, "threshold_decision"),
            boiler_on=_bool_of(request, "is_on"),
            answer=answer,
            at=at,
        )
        self._asked = asked
        if good:
            self._failure_logged = False  # the run of failures is over: the next one warns again
        self._tell(asked)
        return answer

    def _tell(self, asked: VtAsk) -> None:
        """Pass the question on; a failure is logged, once per run as a warning, and goes no
        further."""
        if self._on_asked is None:
            return
        try:
            self._on_asked(asked)
        except Exception:
            log = _LOGGER.debug if self._telling_failed else _LOGGER.warning
            self._telling_failed = True
            log("Versatile Thermostat's question could not be passed on", exc_info=True)
        else:
            self._telling_failed = False

    def _answer(self) -> tuple[bool | None, bool]:
        """The command, and True, when it is an answer (None included); None, and False, for
        anything else, also when it raises."""
        try:
            answer: object = self._command()
            if answer is None or isinstance(answer, bool):
                return answer, True
            if inspect.iscoroutine(answer):
                answer.close()  # never awaited: closed, so Python does not complain about it
        except Exception:
            self._warn(
                "The answer to Versatile Thermostat failed; its thresholds decide", exc_info=True
            )
            return None, False
        self._warn(
            "The answer to Versatile Thermostat is a %s, not a bool; its thresholds decide",
            type(answer).__name__,
        )
        return None, False

    def _warn(self, message: str, *args: object, exc_info: bool = False) -> None:
        """One warning per run of failures, the rest at DEBUG: VT may ask at any time."""
        log = _LOGGER.debug if self._failure_logged else _LOGGER.warning
        self._failure_logged = True
        log(message, *args, exc_info=exc_info)


# --- its registration ----------------------------------------------------------------------------


class DeciderStatus(StrEnum):
    """The decider's registration with VT."""

    OFF = "off"
    """Not started, or stopped."""
    WAITING = "waiting"
    """VT not loaded, or no API stored yet."""
    UNSUPPORTED = "unsupported"
    """This VT, or its library, cannot ask a plugin."""
    TAKEN = "taken"
    """Another decider is registered."""
    REFUSED = "refused"
    """The registration failed for another reason; tried again at the next check."""
    REGISTERED = "registered"


class Request(StrEnum):
    """What came of asking VT to decide again."""

    ACCEPTED = "accepted"
    """VT decides once the caller has returned, or as soon as it can."""
    NOT_CONFIGURED = "not_configured"
    """VT's central boiler has no command, or its central configuration is not loaded."""
    FAILED = "failed"
    """Not registered, or VT refused for another reason."""


def _method(api: object, name: str) -> Callable[..., object] | None:
    try:
        method = getattr(api, name, None)
    except Exception:
        _LOGGER.debug("VT's API could not be asked for %s", name, exc_info=True)
        return None
    return method if callable(method) else None


def _registered_name(api: object) -> str | None:
    """The module and class of the decider VT has; None when it cannot be told."""
    getter = _method(api, "get_central_boiler_decider")
    if getter is None:
        return None
    try:
        decider = getter()
    except Exception:
        _LOGGER.debug("Could not read the registered decider", exc_info=True)
        return None
    if decider is None:
        return None
    return f"{type(decider).__module__}.{type(decider).__qualname__}"


def _vt_loaded(hass: HomeAssistant) -> bool:
    try:
        return VT_DOMAIN in hass.config.components
    except Exception:
        _LOGGER.debug("Could not read the loaded components", exc_info=True)
        return False


def vt_version(hass: HomeAssistant) -> str | None:
    """VT's version as Home Assistant's loader knows it; None when the loader has not read VT, or
    VT has none."""
    try:
        version = async_get_loaded_integration(hass, VT_DOMAIN).version
    except Exception:
        _LOGGER.debug("Could not read VT's version", exc_info=True)
        return None
    return str(version) if version is not None else None


class DeciderRegistration:
    """Registers the decider with the API VT stored, and again with a new one VT stores."""

    def __init__(self, hass: HomeAssistant, decider: BoilerDecider) -> None:
        self._hass = hass
        self._decider = decider
        self._started = False
        self._api: object | None = None
        """The API last asked for a registration: what is remembered below is its answer."""
        self._remove: Callable[..., object] | None = None
        """Removes our registration from ``_api``; None while not registered, or when the API gave
        no function for it."""
        self._unsupported = False
        self._old_api: object | None = None
        """The API the log has already called too old."""
        self._taken = False
        """Another decider was there: kept until ``stop``, also when it goes."""
        self._taken_by: str | None = None
        self._warned = False
        self._status = DeciderStatus.OFF

    @property
    def status(self) -> DeciderStatus:
        """What the last check found."""
        return self._status

    @property
    def other(self) -> str | None:
        """The other decider's module and class, while ``TAKEN`` and when VT names it."""
        return self._taken_by if self._status is DeciderStatus.TAKEN else None

    def start(self) -> None:
        """Let ``check`` register from now on. Nothing is asked of VT here."""
        self._started = True

    def check(self) -> DeciderStatus:
        """Register with the API VT stored now, unless done; OFF, and nothing done, before
        ``start`` and after ``stop``. Never raises."""
        if not self._started:
            self._status = DeciderStatus.OFF
            return self._status
        try:
            self._status = self._check()
        except Exception:
            self._warn("The decider's registration with Versatile Thermostat failed")
            self._status = DeciderStatus.REFUSED
        return self._status

    def _too_old(self, api: object) -> DeciderStatus:
        """This VT cannot ask a plugin: said in the log once for each API object."""
        if api is not self._old_api:
            self._old_api = api
            _LOGGER.warning(
                "Versatile Thermostat %s cannot ask a plugin about the boiler: its own thresholds "
                "decide. The plugin needs Versatile Thermostat %s or newer",
                vt_version(self._hass) or "(version unknown)",
                VT_REQUIRED,
            )
        return DeciderStatus.UNSUPPORTED

    def _check(self) -> DeciderStatus:
        api = stored_api(self._hass) if _vt_loaded(self._hass) else None
        if api is None:
            return DeciderStatus.WAITING
        register = _method(api, "register_central_boiler_decider")
        if register is None:
            # an older VT set up first keeps the older library in memory until the next restart
            return self._too_old(api)
        if api is not self._api:
            # recheck: VT 88cda8f, M8 (VT's API object survives VT's own reload)
            self._unregister()
            self._api = api
            self._unsupported = False
            self._decider.forget()
        if self._taken:
            return DeciderStatus.TAKEN
        if self._unsupported:
            return DeciderStatus.UNSUPPORTED
        if self._ours(api):
            return DeciderStatus.REGISTERED
        self._remove = None  # if there was a registration of ours, it is gone
        try:
            remove = register(self._decider)
        except CentralBoilerDeciderNotSupportedError:
            self._unsupported = True
            return self._too_old(api)
        except CentralBoilerDeciderAlreadyRegisteredError:
            self._taken, self._taken_by = True, _registered_name(api)
            _LOGGER.debug("Versatile Thermostat has another decider: %s", self._taken_by)
            return DeciderStatus.TAKEN
        if callable(remove):
            self._remove = remove
        elif self._ours(api):
            _LOGGER.warning(
                "Versatile Thermostat registered the plugin but gave no function to remove it with"
            )
        else:
            raise TypeError("Versatile Thermostat's API returned no function to unregister with")
        _LOGGER.info("Registered as the decider of Versatile Thermostat's central boiler")
        return DeciderStatus.REGISTERED

    def _ours(self, api: object) -> bool:
        """Whether VT has our decider: as its API says, else as we remember it."""
        getter = _method(api, "get_central_boiler_decider")
        if getter is not None:
            try:
                return getter() is self._decider
            except Exception:
                _LOGGER.debug("Could not read the registered decider", exc_info=True)
        return self._remove is not None

    def request(self) -> Request:
        """Ask VT to decide again; VT does so after the caller returned. Never raises, never to be
        called from inside the decider's answer (VT refuses it)."""
        if self._status is not DeciderStatus.REGISTERED or self._api is None:
            return Request.FAILED
        request = _method(self._api, "request_central_boiler_decision")
        if request is None:
            return Request.FAILED
        try:
            request()
        except CentralBoilerDeciderNotConfiguredError:
            _LOGGER.debug("Versatile Thermostat's central boiler is not configured")
            return Request.NOT_CONFIGURED
        except Exception:
            self._warn("Versatile Thermostat refused to decide about its central boiler again")
            return Request.FAILED
        # recheck: VT 88cda8f, M4 (accepted also while VT is not asking yet)
        return Request.ACCEPTED

    def stop(self) -> None:
        """Remove the registration, so VT's thresholds decide at once, and forget what VT
        answered: ``start`` begins anew. Never raises; a second call does nothing."""
        self._started = False
        self._status = DeciderStatus.OFF
        self._unregister()
        self._api = None
        self._unsupported = False
        self._taken, self._taken_by = False, None

    def _unregister(self) -> None:
        remove, self._remove = self._remove, None
        if remove is None:
            return
        try:
            remove()
        except Exception:
            self._warn("The decider could not be removed from Versatile Thermostat")
            return
        _LOGGER.info("No longer the decider of Versatile Thermostat's central boiler")

    def _warn(self, message: str) -> None:
        """Log the exception being handled: the first as a warning, the rest at DEBUG."""
        log = _LOGGER.debug if self._warned else _LOGGER.warning
        self._warned = True
        log(message, exc_info=True)


# --- VT's central configuration and thresholds ---------------------------------------------------


@dataclass(frozen=True, slots=True)
class VtBoiler:
    """VT's central boiler as VT's configuration says; None: absent or unusable."""

    activate: bool | None = None
    """The command that switches the boiler on is there."""
    deactivate: bool | None = None
    """The command that switches the boiler off is there."""
    delay_s: float | None = None
    """VT's activation delay, seconds."""


@dataclass(frozen=True, slots=True)
class VtCentral:
    """VT's central state at one moment."""

    vt_loaded: bool
    boiler: VtBoiler
    count_threshold: float | None
    power_threshold: float | None
    """As VT's number shows it, in that number's unit."""
    power_threshold_w: float | None = None
    """The same in watts: 0 is off; None: not readable, its unit neither W nor kW included."""
    power_threshold_unit: str | None = None
    """The unit it was worked out by; None with ``power_threshold_w``."""
    version: str | None = None
    """The loaded VT's version, for the texts; None while it cannot be read."""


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


def _command_there(infos: Mapping[str, object], key: str) -> bool | None:
    """Whether a command is configured: a text or a mapping that is not empty. Absent, None or
    empty is VT's "no command"; anything else cannot be judged (None)."""
    value = infos.get(key)
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    return bool(value) if isinstance(value, Mapping) else None


def _read_boiler(hass: HomeAssistant) -> VtBoiler:
    """VT's boiler from the first link, by unique id, whose configuration names a command: VT
    merges its central configuration into every thermostat's."""
    for _unique_id, link in sorted(links(hass).items(), key=lambda item: item[0]):
        infos = entry_infos(link.runtime)
        if infos is None or (ACTIVATE_KEY not in infos and DEACTIVATE_KEY not in infos):
            continue
        delay = _finite(infos.get(DELAY_KEY))
        return VtBoiler(
            activate=_command_there(infos, ACTIVATE_KEY),
            deactivate=_command_there(infos, DEACTIVATE_KEY),
            delay_s=(
                delay
                if delay is not None and _DELAY_RANGE_S[0] <= delay <= _DELAY_RANGE_S[1]
                else None
            ),
        )
    return VtBoiler()


def _number_id(hass: HomeAssistant, unique_id: str) -> str | None:
    """The entity id of VT's number registered under ``unique_id``; None when it is not there, is
    disabled, or the registry cannot be read."""
    try:
        registry = er.async_get(hass)
        entity_id = registry.async_get_entity_id(NUMBER_DOMAIN, VT_DOMAIN, unique_id)
        entry = registry.async_get(entity_id) if entity_id is not None else None
    except Exception:
        _LOGGER.debug("Could not look up VT's number %s", unique_id, exc_info=True)
        return None
    return entry.entity_id if entry is not None and entry.disabled_by is None else None


def _number(hass: HomeAssistant, entity_id: str | None) -> float | None:
    """A number entity's state as a finite number; None for anything else."""
    if entity_id is None:
        return None
    try:
        state = hass.states.get(entity_id)
        number = float(state.state) if state is not None else None
    except TypeError, ValueError:
        return None
    except Exception:
        _LOGGER.debug("Could not read the state of %s", entity_id, exc_info=True)
        return None
    return _finite(number)


def _watts(hass: HomeAssistant, entity_id: str | None) -> tuple[float | None, str | None]:
    """A number entity's power in watts, by the unit it shows, and that unit; None for both below 0,
    for a value that is no finite number, and for any unit but W and kW."""
    number = _number(hass, entity_id)
    state = hass.states.get(entity_id) if entity_id is not None and number is not None else None
    unit = state.attributes.get(ATTR_UNIT_OF_MEASUREMENT) if state is not None else None
    if unit not in (UnitOfPower.WATT, UnitOfPower.KILO_WATT):
        return None, None
    power = power_of(number, unit)
    return (None, None) if power is None else (power, str(unit))


_ROUNDING: Final = 1e-6
"""kW become watts with an error this small at most."""


@dataclass(frozen=True, slots=True)
class ToldThreshold:
    """VT's power threshold as it was last told."""

    number: float
    """As VT's number showed it, in ``unit``."""
    unit: str
    watts: float


def told_threshold(
    central: VtCentral, last: ToldThreshold | None, total_w: float
) -> ToldThreshold | None:
    """The power threshold that holds now: what VT shows, or ``last`` while it cannot be read.
    ``total_w``: the power of all zones VT counts, 0 where none is known.

    VT gives its number the unit of the home's power sensor and falls back to W while that sensor
    is not there, without converting the number: 1.5 kW is then shown as 1.5 W, or 500 W as 500 kW.
    So the same number in the other unit is no new threshold: of the two readings, a thousand times
    apart, the one a home can have holds until the number itself changes. That is the larger where
    the zones can reach it, or where the smaller is less than any zone's power; the smaller where
    only that one can be reached; else ``last``. (Whoever changes the unit on purpose restarts VT,
    which converts the number.)"""
    number, watts = central.power_threshold, central.power_threshold_w
    unit = central.power_threshold_unit
    if number is None or watts is None or unit is None:
        return last
    now = ToldThreshold(number, unit, watts)
    if last is None or number != last.number or unit == last.unit:
        return now
    smaller, larger = (last, now) if now.watts > last.watts else (now, last)
    reach = total_w * (1.0 + _ROUNDING)
    if larger.watts <= reach or smaller.watts < LEAST_POWER_W:
        return larger
    return smaller if smaller.watts <= reach else last


def read_central(hass: HomeAssistant) -> VtCentral:
    """VT's central state; never raises."""
    try:
        boiler = _read_boiler(hass)
    except Exception:
        _LOGGER.debug("Could not read VT's central configuration", exc_info=True)
        boiler = VtBoiler()
    power_id = _number_id(hass, POWER_THRESHOLD_UNIQUE_ID)
    threshold_w, threshold_unit = _watts(hass, power_id)
    return VtCentral(
        vt_loaded=_vt_loaded(hass),
        boiler=boiler,
        count_threshold=_number(hass, _number_id(hass, COUNT_THRESHOLD_UNIQUE_ID)),
        power_threshold=_number(hass, power_id),
        power_threshold_w=threshold_w,
        power_threshold_unit=threshold_unit,
        version=vt_version(hass),
    )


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


# --- the plugin's only write ---------------------------------------------------------------------


class ThresholdResult(StrEnum):
    """What came of setting VT's threshold of active devices."""

    DONE = "done"
    """The number shows the new value."""
    NOT_ZERO = "not_zero"
    """A threshold is known and not off: nothing was touched."""
    NOT_KNOWN = "not_known"
    """No threshold is known to be on, and at least one is not known: nothing was touched."""
    NOT_FOUND = "not_found"
    """VT's number is not there, or disabled: nothing was touched."""
    NOT_TAKEN = "not_taken"
    """The number refused the value, or does not show it."""


def _threshold_on(value: float | None, off: bool | None) -> bool:
    """Whether a threshold is known and not off, given its verdict ``off``; a value below 0 is
    outside VT's range, so not known."""
    return off is False and value is not None and value > 0.0


async def set_count_threshold(hass: HomeAssistant) -> ThresholdResult:
    """Set VT's threshold of active devices to 1, only while both thresholds are off, and check
    that VT took it. For the user's confirmation in the repair, never by itself. Never raises."""
    entity_id = _number_id(hass, COUNT_THRESHOLD_UNIQUE_ID)
    if entity_id is None:
        return ThresholdResult.NOT_FOUND
    count = _number(hass, entity_id)
    power = _number(hass, _number_id(hass, POWER_THRESHOLD_UNIQUE_ID))
    count_off, power_off = count_threshold_off(count), power_threshold_off(power)
    if _threshold_on(count, count_off) or _threshold_on(power, power_off):
        return ThresholdResult.NOT_ZERO
    if count_off is not True or power_off is not True:
        return ThresholdResult.NOT_KNOWN
    try:
        await hass.services.async_call(
            NUMBER_DOMAIN,
            SERVICE_SET_VALUE,
            {ATTR_ENTITY_ID: entity_id, ATTR_VALUE: COUNT_THRESHOLD_SET},
            blocking=True,
        )
        taken = await _shows(hass, entity_id, COUNT_THRESHOLD_SET)
    except Exception:
        _LOGGER.warning(
            "Versatile Thermostat's number of active devices could not be set", exc_info=True
        )
        return ThresholdResult.NOT_TAKEN
    return ThresholdResult.DONE if taken else ThresholdResult.NOT_TAKEN


async def _shows(hass: HomeAssistant, entity_id: str, value: float) -> bool:
    """Whether the number shows ``value`` now or within ``THRESHOLD_WAIT_S``."""
    shown = asyncio.Event()

    @callback
    def look(_event: Event[EventStateChangedData] | None = None) -> None:
        if _number(hass, entity_id) == value:
            shown.set()

    unsubscribe = async_track_state_change_event(hass, entity_id, look)
    try:
        look()
        async with asyncio.timeout(THRESHOLD_WAIT_S):
            await shown.wait()
    except TimeoutError:
        return False
    finally:
        unsubscribe()
    return True
