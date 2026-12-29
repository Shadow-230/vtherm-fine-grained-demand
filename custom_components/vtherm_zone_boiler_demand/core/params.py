"""The parameters of a zone, of the house, of the flags and of the sensor "Heat unavailable", with
their cautious defaults and their checks, what a zone's weight and its own limit are, from how much
a zone by power calls alone, and the zones' reading's one default (``NO_SAFETY_DELAY_S``).

Every default stands here only; whatever else needs one reads it from here. Each names its basis:
ASHRAE Guideline 36 or actuator makers where they speak, the simulator or the plugin's own value
where the literature is silent.

Times are in seconds, temperatures in kelvin of difference, requests as a fraction 0–1, power in
watts. A check names every field that is wrong; it never raises, whatever it is given. A number that
is no setting has no range and is not checked.

The boiler's run times — a minimum burn, a minimum rest, a delay before stopping, a starts
budget — are not this plugin's: they belong to the boiler or to what controls it.
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping
from dataclasses import dataclass, fields
from enum import StrEnum
from statistics import median
from typing import Final

LEAST_POWER_W: Final = 20.0
"""A zone's power under this is taken as not given. (Own: no emitter is that small.)"""
_MOST_POWER_W: Final = 1e7
"""…and so is one over this. (Own: no emitter is that large.)"""
SUGGESTED_SHARE: Final = 0.30
"""The watts the form shows first for a zone that is to call alone from some, as a share of its
power. (Own: an example, no rule.)"""
_MET: Final = 1e-6
"""A limit is met from this share below it: only rounding tells."""


class Way(StrEnum):
    """How a zone calls the boiler."""

    TEMPERATURE = "temperature"
    """By its shortage: how far it is below its setpoint."""
    PERCENT = "percent"
    """By the power it asks for: its power times its regulator's request."""


class Keep(StrEnum):
    """Whether a zone that may not call alone is heated on once the others are done."""

    WHILE_COLD = "while_cold"
    NEVER = "never"


@dataclass(frozen=True, slots=True)
class ZoneSettings:
    """What the user has set for one zone."""

    way: Way | None = None
    """None: nobody has chosen yet, and the zone has no say."""
    may_call: bool = True
    """Whether the zone may call the boiler alone."""
    own: float | None = None
    """Written in, as ``way`` says: its own limit in kelvin, or the watts from which it calls alone;
    None: nothing written in."""
    keep: Keep = Keep.WHILE_COLD
    """Asked only where the zone may not call alone."""


@dataclass(frozen=True, slots=True)
class ZoneParams:
    """How one zone is read. Neither is a setting of the plugin's."""

    opening_s: float = 180.0
    """How long a valve takes to open: VT's activation delay of its central boiler; this default
    only while VT was never read. (Thermal actuator makers: full stroke about 3 minutes.)"""
    persist_s: float = 120.0
    """How long a lost reading stands, and how long a wish must be gone to be over. (ASHRAE G36
    Addendum h §5.11.8.3: a zone's shortfall "for 2 minutes", an analogue.)"""


@dataclass(frozen=True, slots=True)
class HouseParams:
    """How the zones' values become the boiler's call. Each default names its basis."""

    limit_k: float = 0.1
    """By temperature: the shortage at which a zone of middle power calls the boiler alone. (The
    simulator; one step of a common sensor.)"""
    end_k: float = 0.1
    """…and a zone is done this far above its setpoint. (The simulator.)"""
    end_pct: float = 0.05
    """By power: a zone is done once its request is below this. Not a setting. (The simulator.)"""
    lasts_s: float = 0.0
    """By temperature: how long a start must hold before the boiler is called. (Own: 0, no
    wait.)"""
    least_k: float = 0.05
    """The least shortage that counts. (Own: half a step of a common sensor.)"""
    apart_k: float = 0.1
    """…and the least distance between a zone's start and its end by temperature. (Own.)"""
    least_over_end: float = 0.02
    """The least request that counts lies this far above the end. (Own.)"""
    weight_min: float = 0.5
    weight_max: float = 2.0
    """What a zone's weight is held in. (Own: from half to twice a zone of middle power.)"""
    break_s: float = 120.0
    """A break in a start shorter than this does not begin ``lasts_s`` anew. (As ``persist_s``.)"""


@dataclass(frozen=True, slots=True)
class CheckParams:
    """When a zone is flagged — the zone that keeps asking, the zone that can never call. The flags
    change no decision, and neither does a wrong value here: it only stops the flags. Each default
    names its basis."""

    rogue_share: float = 0.7
    """A zone whose asking time exceeds this share of its run time is over. (ASHRAE G36 Addendum
    t: 70 %.)"""
    rogue_hold_s: float = 3600.0
    """…and is flagged once over continuously for this long. (ASHRAE G36 Addendum t: 1 hour.)"""
    rogue_min_run_s: float = 144000.0
    """…and only once its run time exceeds this. (ASHRAE G36 Addendum t: 40 hours.)"""
    rogue_reset_run_s: float = 1440000.0
    """A zone's run and asking times start again once its run time exceeds this. (ASHRAE G36
    Addendum t: 400 hours.)"""
    rogue_on: float = 0.95
    """A zone's demand at or above which it starts asking for the check. (ASHRAE G36 Addendum h's
    reset request: a valve over 95 %.)"""
    rogue_off: float = 0.85
    """…and under which it stops. (ASHRAE G36 Addendum h's reset request: until under 85 %.)"""
    never_s: float = 7200.0
    """A zone VT gives no request for, or one asking but not open long enough, is flagged after
    this long. (Own: the literature is silent.)"""


@dataclass(frozen=True, slots=True)
class HeatParams:
    """The sensor "Heat unavailable". It changes no decision."""

    overrun_s: float = 300.0
    """How long the water still heats after the boiler is switched off. (Own: the literature gives
    the overrun as a function, not a figure.)"""
    pump_entity_id: str | None = None
    """The entity that is on while the boiler's pump runs; None: the overrun alone counts."""


PUMP_DOMAINS: Final = ("binary_sensor", "input_boolean", "switch")
"""The kinds of entity the pump may be: those that are on or off."""

NO_SAFETY_DELAY_S: Final = 3600.0
"""How old a zone's temperature may be where VT has no usable safety delay for it, and how far in
the future its timestamp may lie at most. Not a setting. (VT's own default of that delay.)"""


_ZONE_RANGES: dict[str, tuple[float, float]] = {"opening_s": (0.0, 600.0)}

_HOUSE_RANGES: dict[str, tuple[float, float]] = {
    "limit_k": (0.0, 2.0),
    "end_k": (0.0, 0.5),
    "lasts_s": (0.0, 3600.0),
}

OWN_RANGE: Final[dict[Way, tuple[float, float]]] = {
    Way.TEMPERATURE: (0.0, 2.0),
    Way.PERCENT: (1.0, _MOST_POWER_W),
}
"""What can be written in for a zone, by its way: kelvin, watts."""

_CHECK_RANGES: dict[str, tuple[float, float]] = {
    "rogue_share": (0.01, 1.0),
    "rogue_hold_s": (0.0, 86400.0),
    "rogue_min_run_s": (0.0, 3600000.0),
    "rogue_reset_run_s": (3600.0, 3600000.0),
    "rogue_on": (0.5, 1.0),
    "rogue_off": (0.5, 1.0),
    "never_s": (600.0, 86400.0),
}

_HEAT_RANGES: dict[str, tuple[float, float]] = {"overrun_s": (0.0, 3600.0)}

_PUMP_ENTITY: Final = re.compile(rf"(?:{'|'.join(PUMP_DOMAINS)})\.[a-z0-9]+(?:_[a-z0-9]+)*")
"""An entity id of ``PUMP_DOMAINS``: no leading, trailing or double underscore in its name."""

type _Owner = type[ZoneParams] | type[HouseParams] | type[CheckParams] | type[HeatParams]


def field_range(owner: _Owner, name: str) -> tuple[float, float] | None:
    """The closed range the check applies to a numeric field; None for a number that is no setting,
    the pump's entity or an unknown name."""
    ranges: dict[type[object], dict[str, tuple[float, float]]] = {
        ZoneParams: _ZONE_RANGES,
        HouseParams: _HOUSE_RANGES,
        CheckParams: _CHECK_RANGES,
        HeatParams: _HEAT_RANGES,
    }
    return ranges.get(owner, {}).get(name)


def _number(value: object) -> float | None:
    """The value as a finite number; None for anything else (bool, text, NaN, infinity, an int
    too large for a float)."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    try:
        number = float(value)
    except OverflowError:
        return None
    return number if math.isfinite(number) else None


def _within(value: object, low: float, high: float) -> float | None:
    number = _number(value)
    return number if number is not None and low <= number <= high else None


def zone_errors(params: ZoneParams) -> list[str]:
    """The fields of ``params`` that are wrong, in their order; empty when all are right."""
    return [
        name
        for name, limits in _ZONE_RANGES.items()
        if _within(getattr(params, name), *limits) is None
    ]


def house_errors(params: HouseParams) -> list[str]:
    """The fields of ``params`` that are wrong, in their order; empty when all are right."""
    return [
        name
        for name, limits in _HOUSE_RANGES.items()
        if _within(getattr(params, name), *limits) is None
    ]


def check_errors(params: CheckParams) -> list[str]:
    """The fields of ``params`` that are wrong, in their order; empty when all are right."""
    good = {name: _within(getattr(params, name), *limits) for name, limits in _CHECK_RANGES.items()}
    errors = [name for name, value in good.items() if value is None]
    min_run, reset_run = good["rogue_min_run_s"], good["rogue_reset_run_s"]
    if min_run is not None and reset_run is not None and min_run >= reset_run:
        errors.append("rogue_min_run_s")
    rogue_on, rogue_off = good["rogue_on"], good["rogue_off"]
    if rogue_on is not None and rogue_off is not None and rogue_off >= rogue_on:
        errors.append("rogue_off")
    return _ordered(errors, CheckParams)


def pump_entity_ok(value: object) -> bool:
    """Whether ``value`` is the id of an entity the pump may be (by its form: whether it is there
    is not checked)."""
    return isinstance(value, str) and _PUMP_ENTITY.fullmatch(value) is not None


def heat_errors(params: HeatParams) -> list[str]:
    """The fields of ``params`` that are wrong, in their order; empty when all are right."""
    errors = [
        name
        for name, limits in _HEAT_RANGES.items()
        if _within(getattr(params, name), *limits) is None
    ]
    if params.pump_entity_id is not None and not pump_entity_ok(params.pump_entity_id):
        errors.append("pump_entity_id")
    return _ordered(errors, HeatParams)


def _ordered(errors: list[str], owner: _Owner) -> list[str]:
    """Each field once, in the order ``owner`` lists them."""
    order = [field.name for field in fields(owner)]
    return sorted(set(errors), key=order.index)


def usable_power(power: object) -> float | None:
    """A zone's power in watts; None where it counts as not given."""
    return _within(power, LEAST_POWER_W, _MOST_POWER_W)


def usable_threshold(value: object) -> float | None:
    """VT's power threshold in watts; None where there is none: 0 is off."""
    number = _number(value)
    return number if number is not None and number > 0.0 else None


def weights(powers: Mapping[str, object]) -> dict[str, float]:
    """The weight of each zone VT counts, from its power in watts: its part of the median power,
    held in ``weight_min`` to ``weight_max``; 1 for a zone without a power, which is no part of the
    median."""
    house = HouseParams()
    known = {
        zone: watts for zone, power in powers.items() if (watts := usable_power(power)) is not None
    }
    middle = median(known.values()) if known else 1.0
    return {
        zone: min(max(known.get(zone, middle) / middle, house.weight_min), house.weight_max)
        for zone in powers
    }


def written(zone: ZoneSettings) -> float | None:
    """What is written in for the zone, in kelvin or in watts by its way; None where there is
    nothing its way can have. By power only a zone that may call alone has it."""
    if zone.way is None or (zone.way is Way.PERCENT and zone.may_call is False):
        return None
    return _within(zone.own, *OWN_RANGE[zone.way])


def least_value(house: HouseParams, way: Way) -> float:
    """The least value of a zone that counts: it keeps the zone's start and its end apart."""
    if way is Way.PERCENT:
        return house.end_pct + house.least_over_end
    return max(house.least_k, house.apart_k - house.end_k)


def own_limit(house: HouseParams, zone: ZoneSettings, weight: float) -> float:
    """By temperature: the shortage at which the zone acts, its full measure: the one written in,
    else the home's by its weight, held between the least value that counts and the most that can
    be written in. Not asked of a zone that calls by power."""
    own = written(zone)
    if own is None:
        own = house.limit_k / weight
    return max(min(own, OWN_RANGE[Way.TEMPERATURE][1]), least_value(house, Way.TEMPERATURE))


def calls_alone_from(
    house: HouseParams, zone: ZoneSettings, power_w: object, threshold_w: object
) -> float | None:
    """By power: the request from which the zone calls alone, never under the least value that
    counts: the smaller of the one at which it asks for the watts written in, a full one at the
    most, and the one at which it reaches VT's power threshold. Over 1: never by itself; None:
    without its power, or with neither. For a zone that may not call alone: the request from which
    it is still cold, 1 at the most."""
    own, power, threshold = written(zone), usable_power(power_w), usable_threshold(threshold_w)
    alone_from = None if power is None or threshold is None else threshold / power
    if own is not None and power is not None:
        request = min(own / power, 1.0)
        alone_from = request if alone_from is None else min(request, alone_from)
    if zone.may_call is False:
        alone_from = 1.0 if alone_from is None else min(alone_from, 1.0)
    return None if alone_from is None else max(alone_from, least_value(house, Way.PERCENT))


def own_limit_w(
    house: HouseParams, zone: ZoneSettings, power_w: object, threshold_w: object
) -> float | None:
    """By power: the watts from which the zone starts the boiler by itself (``calls_alone_from`` in
    watts). None where it never does: it may not call alone, its power is not known, or nothing is
    written in and VT's power threshold is off, not known or over its power."""
    own, power, threshold = written(zone), usable_power(power_w), usable_threshold(threshold_w)
    if power is None or zone.may_call is False:
        return None
    limits: list[float] = []
    if own is not None:
        limits.append(min(own, power))
    if threshold is not None and threshold <= power * (1.0 + _MET):
        limits.append(threshold)
    return max(min(limits), least_value(house, Way.PERCENT) * power) if limits else None
