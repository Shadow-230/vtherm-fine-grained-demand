"""How a zone, as read from VT, becomes what the core knows of it (``ZoneInput``).

A zone is one VT thermostat. What the plugin's Home Assistant side read of it — its mode, its off
reason, its temperature and that temperature's age, its demand, its action, its emitter — arrives
here as raw values (``ZoneRaw``), each ``None`` when it could not be read, and leaves as a
``ZoneInput`` with the first problem found, if any.

- **Mode.** ``heat``, ``heat_cool`` and ``auto`` let the zone heat; a device that cools in one of
  them is told by VT's action (``cooling``). A zone that VT's window detection turned off while its
  requested mode is one of these has its window open. Any other known mode — off by the user, by
  VT's central mode, by an inhibition, ``sleep``, ``cool`` — does not let it heat. An unknown mode
  is unknown.
- **VT's safety.** A zone VT's safety turned off is off, and the problem names it. Safety while the
  zone still heats (VT holds a small opening) is not looked for: the zone asks in its own way
  while its own temperature is fresh, whatever the age of the outdoor one.
- **Fresh.** Never before VT has a temperature of the zone. A zone known not to heat (off, or its
  window open) is fresh from then on: the temperature's age does not matter. Otherwise the age
  must be within the limit: VT's own safety delay for the zone, exactly as long as it is, however
  short or long; without a usable one, ``NO_SAFETY_DELAY_S``. A timestamp in the future (clocks out
  of step) is trusted as far ahead as the limit, but never further than ``NO_SAFETY_DELAY_S``, so a
  long delay does not also trust a wrong clock. No timestamp, not fresh.
- **VT's safety delay missing.** VT's configuration was read and holds no usable delay for the zone:
  none, no number, not finite, or not above 0 (taken literally, 0 would make every temperature too
  old). Said whatever the zone's mode; unknown when the configuration was not read.
- **Demand** only from a proportional algorithm. **The wish** follows it: a relay wants heat from
  any demand above 0, a valve from 1 %, and a thermostat of a kind not known is taken as a valve.
  A thermostat without a proportional algorithm has no demand: it wants heat while VT reports it
  heating.
- **Opening** unknown when VT says "not active" while an underlying is unknown (VT folds that into
  "not active"), and for a zone off, not by a window, without a temperature: VT has not started it
  yet and shows its emitter as "not active".
- **Power** by VT's own unit rule: ``kw`` and ``kW`` are kilowatts, anything else watts.

Pure logic: no Home Assistant, nothing raises. The default and its basis are in ``params``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from .params import NO_SAFETY_DELAY_S
from .zone import ZoneInput, demand_of

WINDOW_OFF_REASON: Final = "hvac_off_window_detection"
"""VT's off reason when its window detection turned the zone off."""
SAFETY_OFF_REASON: Final = "hvac_off_safety_detection"
"""VT's off reason when its safety turned the zone off."""
SWITCH_TYPE: Final = "thermostat_over_switch"
"""VT's kind of a thermostat that drives relays."""
KILOWATT_UNITS: Final = frozenset({"kw", "kW"})
"""The power units VT reads as kilowatts; every other is watts."""
HEATING_MODES: Final = frozenset({"heat", "heat_cool", "auto"})
"""The modes in which a zone may heat."""
HEATING_ACTIONS: Final = frozenset({"heating", "preheating"})
"""VT's actions of a zone that heats."""
UNKNOWN_MODES: Final = frozenset({"", "unknown", "unavailable", "none"})
"""A mode read as one of these is unknown."""

_SECONDS_PER_MINUTE: Final = 60.0
_WATTS_PER_KILOWATT: Final = 1000.0


class Problem(StrEnum):
    """Why a zone is not known as it should be; the first that holds is named."""

    UNLINKED = "unlinked"
    """No link to VT's thermostat: unreadable."""
    READ_ERROR = "read_error"
    """Reading the thermostat raised."""
    NOT_READY = "not_ready"
    """VT has no temperature of the zone yet."""
    MODE_UNKNOWN = "mode_unknown"
    """The thermostat's mode is unknown."""
    SAFETY = "safety"
    """VT's safety turned the zone off: it distrusts the zone's data."""
    NO_TIMESTAMP = "no_timestamp"
    """The temperature's age is unknown."""
    STALE = "stale"
    """The temperature is too old, or too far in the future."""


@dataclass(frozen=True, slots=True)
class ZoneRaw:
    """What the Home Assistant side read of a zone; every field ``None`` when it was not read."""

    linked: bool = False
    """A link to VT's thermostat exists."""
    read_error: bool = False
    """Reading a property needed for the decision raised."""
    mode: object = None
    """VT's mode as text, or None."""
    requested_mode: object = None
    """VT's requested mode (before its features override it) as text, or None."""
    off_reason: object = None
    """VT's reason for the mode off."""
    has_prop: object = None
    """True when the zone has a proportional algorithm."""
    on_percent: object = None
    """VT's demand, a fraction 0–1."""
    current_c: object = None
    """The zone's temperature, °C; None while VT has none."""
    target_c: object = None
    """Its setpoint, °C."""
    temperature_age_s: object = None
    """Now minus VT's own time of the zone's last temperature, seconds."""
    cycle_min: object = None
    """The zone's cycle, minutes."""
    device_active: object = None
    """VT's verdict on the zone's emitter."""
    underlyings_unknown: object = None
    """True when one of the zone's underlyings is unknown."""
    climates_off: object = None
    """True when the zone is heated through climates and each is switched off or unavailable."""
    safety_delay_min: object = None
    """VT's safety delay for the zone, minutes."""
    config_read: object = None
    """True when VT's configuration of the zone, which holds the safety delay, was read."""
    thermostat_type: object = None
    """VT's kind of the thermostat, as text."""
    hvac_action: object = None
    """What VT says the zone is doing, as text, or None."""


@dataclass(frozen=True, slots=True)
class ZoneReading:
    """A zone as the core receives it, with the first problem found."""

    given: ZoneInput
    problem: Problem | None
    stale_limit_s: float | None
    """The temperature's age limit applied; None when the age was not judged."""
    delay_missing: bool | None
    """Whether VT has no usable safety delay for the zone, whatever its mode; None when VT's
    configuration was not read."""
    temperature_recent: bool = False
    """Whether the temperature itself is within the age limit, whatever the zone's mode: for showing
    it. The decision uses ``given.fresh``, which a zone known not to heat has at any age."""
    heads_off: bool = False
    """Whether the zone's radiator heads, or its other climates, are all switched off: for saying
    why it is shut. The decision uses ``given.opening``."""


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


def mode_of(value: object) -> str | None:
    """The mode as lower-case text; None for anything but text, or an unknown mode."""
    if not isinstance(value, str):
        return None
    mode = value.strip().lower()
    return None if mode in UNKNOWN_MODES else mode


def safety_delay_s(value: object) -> float | None:
    """VT's safety delay, given in minutes, in seconds; None unless it is a number above 0, finite
    in seconds too."""
    minutes = _finite(value)
    if minutes is None or minutes <= 0.0:
        return None
    return _finite(minutes * _SECONDS_PER_MINUTE)


def power_of(device_power: object, power_unit: object) -> float | None:
    """The emitter power in watts by VT's rule (``kw``/``kW`` kilowatts, anything else watts);
    None unless the power is a number ≥ 0, finite in watts too."""
    power = _finite(device_power)
    if power is None or power < 0.0:
        return None
    if isinstance(power_unit, str) and power_unit in KILOWATT_UNITS:
        return _finite(power * _WATTS_PER_KILOWATT)
    return power


def wanted_of(demand: object, relay: bool | None, heating: bool | None) -> bool | None:
    """Whether the zone wants heat; ``heating`` is given only for a thermostat without a
    percentage. None without a usable demand where there should be one."""
    if heating is not None:
        return heating
    share = demand_of(demand)
    if share is None:
        return None
    return share > 0.0 if relay is True else round(share * 100) >= 1


def read(raw: ZoneRaw) -> ZoneReading:
    """What the core knows of a zone, read from ``raw``, with the first problem found."""
    delay_s = safety_delay_s(raw.safety_delay_min)
    delay_missing = delay_s is None if raw.config_read is True else None
    if raw.linked is not True:
        return ZoneReading(
            given=_UNKNOWN,
            problem=Problem.UNLINKED,
            stale_limit_s=None,
            delay_missing=delay_missing,
        )
    if raw.read_error is True:
        return ZoneReading(
            given=_UNKNOWN,
            problem=Problem.READ_ERROR,
            stale_limit_s=None,
            delay_missing=delay_missing,
        )

    mode = mode_of(raw.mode)
    requested = mode_of(raw.requested_mode)
    reason = raw.off_reason if isinstance(raw.off_reason, str) else None
    heating_allowed: bool | None
    window_open: bool | None
    if mode is None:
        heating_allowed, window_open = None, None
    elif mode in HEATING_MODES:
        heating_allowed, window_open = True, False
    elif reason == WINDOW_OFF_REASON and requested in HEATING_MODES:
        heating_allowed, window_open = True, True
    else:
        heating_allowed, window_open = False, False
    blocked_known = heating_allowed is False or window_open is True

    age_limit = delay_s if delay_s is not None else NO_SAFETY_DELAY_S
    age = _finite(raw.temperature_age_s)
    in_time = age is not None and -min(age_limit, NO_SAFETY_DELAY_S) <= age <= age_limit

    fresh: bool | None
    problem: Problem | None = None
    limit: float | None = None
    if raw.current_c is None:
        fresh, problem = False, Problem.NOT_READY
    elif mode is None:
        fresh, problem = None, Problem.MODE_UNKNOWN
    elif blocked_known:
        fresh = True
        if heating_allowed is False and reason == SAFETY_OFF_REASON:
            problem = Problem.SAFETY
    else:
        limit = age_limit
        if age is None:
            fresh, problem = False, Problem.NO_TIMESTAMP
        elif in_time:
            fresh = True
        else:
            fresh, problem = False, Problem.STALE

    demand = raw.on_percent if raw.has_prop is True else None
    action, kind = mode_of(raw.hvac_action), mode_of(raw.thermostat_type)
    relay = None if kind is None else kind == SWITCH_TYPE
    heating: bool | None = None
    if raw.has_prop is False and action is not None and mode is not None:
        heating = action in HEATING_ACTIONS and mode in HEATING_MODES
    not_started = heating_allowed is False and raw.current_c is None
    if raw.device_active is True:
        opening: bool | None = True
    elif not_started:
        opening = None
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
        wanted=wanted_of(demand, relay, heating),
        cooling=action == "cooling",
        relay=relay,
    )
    return ZoneReading(
        given=given,
        problem=problem,
        stale_limit_s=limit,
        delay_missing=delay_missing,
        temperature_recent=raw.current_c is not None and in_time,
        heads_off=raw.climates_off is True and opening is False,
    )
