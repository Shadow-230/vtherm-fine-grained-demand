"""How a zone, as read from VT, becomes what the core knows of it (``ZoneInput``).

A zone is one VT thermostat. What the plugin's Home Assistant side read of it — its mode, its off
reason, VT's safety, its readiness, its temperature's age, its demand, its emitter — arrives here
as raw values (``ZoneRaw``), each ``None`` when it could not be read, and leaves as a
``ZoneInput`` with the first problem found, if any.

- **Mode.** ``heat`` lets the zone heat. A zone that VT's window detection turned off while its
  requested mode is ``heat`` has its window open. Any other known mode — off by the user, by VT's
  central mode, by an inhibition, ``sleep``, ``cool`` — does not let it heat. An unknown mode is
  unknown.
- **VT's safety.** VT distrusts the zone's data: its off reason is the safety detection, or —
  only while the mode stays ``heat`` — its safety state is ``on`` or its preset is ``safety``. The
  zone is unknown then (unknown is never a request). An off zone with a leftover safety state
  stays known and off.
- **Fresh.** Never before VT says the zone is ready. A zone known not to heat (off, or its window
  open) is fresh once ready: its temperature does not matter then. Otherwise its temperature's
  age must be within the limit — VT's own safety delay, else ``stale_cycles`` of its cycles but at
  least ``stale_default_s``, at most ``stale_max_s`` — in either direction, so a timestamp far in
  the future is stale too; a sensor unknown or unavailable is stale; no timestamp, not fresh.
- **Demand** only from a proportional algorithm. **Opening** unknown when VT says "not active"
  while an underlying is unknown (VT folds that into "not active"). **Power** by VT's own unit
  rule: ``kw`` and ``kW`` are kilowatts, anything else watts.

Pure logic: no Home Assistant, nothing raises. Every value is a draft until the owner's test
session (P6).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from .params import ReadingParams, reading_errors
from .zone import ZoneInput

WINDOW_OFF_REASON: Final = "hvac_off_window_detection"
"""VT's off reason when its window detection turned the zone off."""
SAFETY_OFF_REASON: Final = "hvac_off_safety_detection"
"""VT's off reason when its safety turned the zone off."""
SAFETY_ON: Final = "on"
"""VT's safety state while the zone is in safety."""
SAFETY_PRESET: Final = "safety"
"""VT's preset while the zone is in safety."""
KILOWATT_UNITS: Final = frozenset({"kw", "kW"})
"""The power units VT reads as kilowatts; every other is watts."""
HEAT: Final = "heat"
"""The mode in which a zone heats."""
UNKNOWN_MODES: Final = frozenset({"", "unknown", "unavailable", "none"})
"""A mode read as one of these is unknown."""

_SECONDS_PER_MINUTE: Final = 60.0
_WATTS_PER_KILOWATT: Final = 1000.0
_SAFETY_DELAY_RANGE_MIN: Final = (1.0, 1440.0)
"""VT's safety delay, minutes, taken as the limit only within this range."""
_CYCLE_RANGE_MIN: Final = (1.0, 1000.0)
"""A zone's cycle, minutes, taken for the limit only within this range."""


class Problem(StrEnum):
    """Why a zone is not known as it should be; the first that holds is named."""

    UNLINKED = "unlinked"
    """No link to VT's thermostat: unreadable."""
    READ_ERROR = "read_error"
    """Reading the thermostat raised."""
    BAD_PARAMS = "bad_params"
    """The reading's parameters are wrong."""
    NOT_READY = "not_ready"
    """VT has not said the thermostat is ready."""
    MODE_UNKNOWN = "mode_unknown"
    """The thermostat's mode is unknown."""
    SAFETY = "safety"
    """VT's safety distrusts the zone's data."""
    NO_TIMESTAMP = "no_timestamp"
    """The temperature's age is unknown."""
    STALE = "stale"
    """The temperature is too old, too far in the future, or its sensor unavailable."""


@dataclass(frozen=True, slots=True)
class ZoneRaw:
    """What the Home Assistant side read of a zone; every field ``None`` when it was not read."""

    linked: bool = False
    """A link to VT's thermostat exists."""
    read_error: bool = False
    """Reading a property needed for the decision raised."""
    ready: object = None
    """The climate's ``is_ready`` attribute."""
    mode: object = None
    """VT's mode as text, or None."""
    requested_mode: object = None
    """VT's requested mode (before its features override it) as text, or None."""
    off_reason: object = None
    """VT's reason for the mode off."""
    safety_state: object = None
    """The climate's ``safety_manager`` attribute's ``safety_state``."""
    preset: object = None
    """The climate's ``preset_mode`` attribute."""
    has_prop: object = None
    """True when the zone has a proportional algorithm."""
    on_percent: object = None
    """VT's demand, a fraction 0–1."""
    current_c: object = None
    """The zone's temperature, °C."""
    target_c: object = None
    """Its setpoint, °C."""
    temperature_age_s: object = None
    """Now minus the temperature sensor's last report (else VT's timestamp), seconds."""
    sensor_unavailable: object = None
    """True when the temperature sensor's state is unknown or unavailable."""
    cycle_min: object = None
    """The zone's cycle, minutes."""
    device_active: object = None
    """VT's verdict on the zone's emitter."""
    underlyings_unknown: object = None
    """True when one of the zone's underlyings is unknown."""
    device_power: object = None
    """The zone's emitter power, in ``power_unit``."""
    power_unit: object = None
    """VT's power unit."""
    safety_delay_min: object = None
    """VT's safety delay for the zone, minutes."""


@dataclass(frozen=True, slots=True)
class ZoneReading:
    """A zone as the core receives it, with its power and the first problem found."""

    given: ZoneInput
    power_w: float | None
    """The zone's emitter power in watts; None when unknown."""
    problem: Problem | None
    stale_limit_s: float | None
    """The temperature's age limit applied; None when the age was not judged."""


_UNKNOWN = ZoneInput(None, None, None, None, None, None, None, None)


def _finite(value: object) -> float | None:
    """The value as a finite number; None for anything else (bool, text, NaN, infinity, an int
    too large for a float)."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    try:
        number = float(value)
    except OverflowError:
        return None
    return number if math.isfinite(number) else None


def _within(value: object, limits: tuple[float, float]) -> float | None:
    number = _finite(value)
    return number if number is not None and limits[0] <= number <= limits[1] else None


def _lowered(value: object) -> str | None:
    """The text stripped and lower-cased; None for anything but text."""
    return value.strip().lower() if isinstance(value, str) else None


def mode_of(value: object) -> str | None:
    """The mode as lower-case text; None for anything but text, or an unknown mode."""
    mode = _lowered(value)
    return None if mode is None or mode in UNKNOWN_MODES else mode


def _limit(cycle_min: object, safety_delay_min: object, params: ReadingParams) -> float:
    """The age limit with right ``params``: VT's safety delay, else the cycles' rule, else the
    default; at most ``stale_max_s``."""
    safety_delay = _within(safety_delay_min, _SAFETY_DELAY_RANGE_MIN)
    cycle = _within(cycle_min, _CYCLE_RANGE_MIN)
    if safety_delay is not None:
        base = safety_delay * _SECONDS_PER_MINUTE
    elif cycle is not None:
        base = max(params.stale_cycles * cycle * _SECONDS_PER_MINUTE, params.stale_default_s)
    else:
        base = params.stale_default_s
    return min(base, params.stale_max_s)


def stale_limit(cycle_min: object, safety_delay_min: object, params: ReadingParams) -> float | None:
    """How old a zone's temperature may be, in seconds; None on wrong ``params``."""
    if reading_errors(params):
        return None
    return _limit(cycle_min, safety_delay_min, params)


def power_of(device_power: object, power_unit: object) -> float | None:
    """The emitter power in watts by VT's rule (``kw``/``kW`` kilowatts, anything else watts);
    None unless the power is a finite number ≥ 0."""
    power = _finite(device_power)
    if power is None or power < 0.0:
        return None
    if isinstance(power_unit, str) and power_unit in KILOWATT_UNITS:
        return power * _WATTS_PER_KILOWATT
    return power


def _is_safety(mode: str | None, reason: str | None, raw: ZoneRaw) -> bool:
    """VT distrusts the zone's data: its safety off reason, or — only while the mode is ``heat``
    — its safety state ``on`` or its ``safety`` preset."""
    if reason == SAFETY_OFF_REASON:
        return True
    if mode != HEAT:
        return False
    return _lowered(raw.safety_state) == SAFETY_ON or _lowered(raw.preset) == SAFETY_PRESET


def read(raw: ZoneRaw, params: ReadingParams) -> ZoneReading:
    """What the core knows of a zone, read from ``raw``, with the first problem found."""
    if raw.linked is not True:
        return ZoneReading(_UNKNOWN, None, Problem.UNLINKED, None)
    if raw.read_error is True:
        return ZoneReading(_UNKNOWN, None, Problem.READ_ERROR, None)
    if reading_errors(params):
        return ZoneReading(_UNKNOWN, None, Problem.BAD_PARAMS, None)

    mode = mode_of(raw.mode)
    requested = mode_of(raw.requested_mode)
    reason = raw.off_reason if isinstance(raw.off_reason, str) else None
    safety = _is_safety(mode, reason, raw)
    heating_allowed: bool | None
    window_open: bool | None
    if mode is None or safety:
        heating_allowed, window_open = None, None
    elif mode == HEAT:
        heating_allowed, window_open = True, False
    elif reason == WINDOW_OFF_REASON and requested == HEAT:
        heating_allowed, window_open = True, True
    else:
        heating_allowed, window_open = False, False
    blocked_known = heating_allowed is False or window_open is True

    fresh: bool | None
    problem: Problem | None = None
    limit: float | None = None
    if raw.ready is not True:
        fresh, problem = False, Problem.NOT_READY
    elif mode is None:
        fresh, problem = None, Problem.MODE_UNKNOWN
    elif safety:
        fresh, problem = False, Problem.SAFETY
    elif blocked_known:
        fresh = True
    else:
        limit = _limit(raw.cycle_min, raw.safety_delay_min, params)
        age = _finite(raw.temperature_age_s)
        if raw.sensor_unavailable is True:
            fresh, problem = False, Problem.STALE
        elif age is None:
            fresh, problem = False, Problem.NO_TIMESTAMP
        elif -limit <= age <= limit:
            fresh = True
        else:
            fresh, problem = False, Problem.STALE

    demand = raw.on_percent if raw.has_prop is True else None
    if raw.device_active is True:
        opening: bool | None = True
    elif raw.device_active is False and raw.underlyings_unknown is False:
        opening = False
    else:
        opening = None
    cycle = _finite(raw.cycle_min)
    cycle_s = cycle * _SECONDS_PER_MINUTE if cycle is not None else None

    given = ZoneInput(
        heating_allowed=heating_allowed,
        window_open=window_open,
        fresh=fresh,
        demand=demand,
        current=raw.current_c,
        target=raw.target_c,
        opening=opening,
        cycle_s=cycle_s,
    )
    return ZoneReading(given, power_of(raw.device_power, raw.power_unit), problem, limit)
