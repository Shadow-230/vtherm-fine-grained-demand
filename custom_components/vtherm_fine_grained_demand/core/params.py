"""The parameters of a zone, of the house, of the flags and of the sensor "Heat unavailable", with
their cautious defaults and their checks, and the zones' reading's one default
(``NO_SAFETY_DELAY_S``).

Every default stands here only; whatever else needs one reads it from here. Each names its basis:
ASHRAE Guideline 36 or actuator makers where they speak, the simulator (P3) or the plugin's own
value where the literature is silent.

Times are in seconds, temperatures in kelvin of difference, demand as a fraction 0–1, power in
watts. Every limit is a pair — an "on" value and an "off" value — with a persistence where the
plan gives one. A check names every field that is wrong; it never raises, whatever it is given.

The boiler's run times — a minimum burn, a minimum rest, a delay before stopping, a starts
budget — are not this plugin's: they belong to the boiler or to what controls it.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, fields
from typing import Final


@dataclass(frozen=True, slots=True)
class ZoneParams:
    """How one zone asks for heat. Each default names its basis."""

    weight: float = 1.0
    """0: never counts; 1: a normal zone; 2: may start the boiler alone. (ASHRAE G36 Addendum t:
    the importance multiplier, default 1.)"""
    demand_rule: bool = True
    """Whether the zone's demand by itself asks fully; off, the other rules alone ask. (On: ASHRAE
    G36 Addendum h §5.6.8.4, a request on the valve.)"""
    request_on: float = 0.95
    """A zone asks fully once its demand reaches this. (ASHRAE G36 Addendum h §5.6.8.4: a valve
    over 95 %.)"""
    request_off: float = 0.30
    """…and stops once its demand is below this and the zone has reached its setpoint. (The
    simulator, with VT's own regulators: at 10 % a warm zone rarely stops asking, at 50 % a slow
    floor on a relay is cooler in frost. ASHRAE G36 Addendum h §5.6.8.4 holds until under 10 %,
    without the setpoint, which is the plugin's own condition.)"""
    wait_on_k: float = 0.2
    """The bounded wait runs while the zone is this far below its setpoint. (The simulator, P3;
    the literature is silent.)"""
    wait_s: float = 300.0
    """The bounded wait's length: then the zone asks fully whatever its demand. (The plugin's own
    value; the literature is silent.)"""
    reached_k: float = 0.05
    """A zone has reached its setpoint once it is short of it by less than this; 0: once it is
    exactly at it, or above. The one end of every request; only the power criterion has its own.
    (The plugin's own value, a draft until the simulator has run; the literature is silent.)"""
    lasting: bool = False
    """Whether a lasting demand asks partly (½). (Off: the simulator, P3 — on, it adds needless
    calls and burner starts.)"""
    lasting_on: float = 0.30
    """A partial request once the demand's mean over a window reaches this. (The simulator, P3.)"""
    lasting_off: float = 0.20
    """…released once the window's mean is below this and the zone has reached its setpoint. (The
    simulator, P3: lower, warm zones with a valve ajar keep half requests.)"""
    partial_shortfall: bool = True
    """Whether a moderate shortfall asks partly (½). (VT #2367's two-zone rule.)"""
    partial_on_k: float = 0.15
    """A partial request once the zone is this far below its setpoint, held; released once it has
    reached its setpoint, held. (The simulator, P3; VT #2367's two-zone rule as the structure.)"""
    power_short_on_k: float = 0.1
    """The power criterion counts the zone once it is this far below setpoint. (VT #2345's
    0.1 °C.)"""
    power_short_off_k: float = 0.0
    """…and stops counting it once its shortfall falls below this. (Own: the literature is
    silent.)"""
    persist_s: float = 120.0
    """How long a change must hold before a rule follows it; a gap's grace. (ASHRAE G36 Addendum h
    §5.11.8.3: a zone's shortfall "for 2 minutes", an analogue.)"""
    opening_s: float = 180.0
    """How long VT must report the emitter active before the zone counts as open; 0 follows the
    relay's ON phase. A zone that counts stays counted through a relay's OFF phase shorter than
    this: the valve closes about as slowly. (Thermal actuator makers: full stroke about 3 minutes;
    a zoning controller's maker delays the boiler 180 s.)"""
    level2_shortfall_k: float = 2.0
    """Grade 2 once this far below setpoint for ``level_s``: the zone then asks fully without the
    bounded wait. (ASHRAE G36 Addendum h §5.11.8.3 b: 2 °C, there for the supply air's reset, an
    analogue.)"""
    level3_shortfall_k: float = 3.0
    """Grade 3 once this far below setpoint for ``level_s``; information only. (ASHRAE G36
    Addendum h §5.11.8.3: 3 °C.)"""
    level_s: float = 120.0
    """How long a shortfall must hold before its grade is reported, and before a very cold zone
    asks. (ASHRAE G36 Addendum h §5.11.8.3: "for 2 minutes".)"""
    level_release_k: float = 0.3
    """A grade is released once the shortfall is this far below its threshold. (Own: G36 has no
    release margin; this one keeps the grade from flickering.)"""


@dataclass(frozen=True, slots=True)
class HouseParams:
    """How the zones' requests become the boiler's call. Each default names its basis."""

    call_on: float = 1.0
    """Not calling, the boiler is called once Σ weight × request reaches this. (ASHRAE G36
    Addendum y §5.21.2.2: requests over the ignores, 0 by default.)"""
    call_off: float = 0.0
    """Calling, the call goes on while Σ weight × request is above this. (ASHRAE G36 Addendum y
    §5.21.2.3: requests at or under the ignores.)"""
    power_on_w: float | None = None
    """VT's power criterion, kept: on once Σ power × demand reaches this, held. (Off by default,
    as VT ships it.)"""
    power_off_w: float | None = None
    """…off once it falls below this (at least 1 W), held. Both None: off. (Off by default, as VT
    ships it.)"""
    persist_s: float = 180.0
    """How long the power criterion's change must hold. (ASHRAE G36 Addendum y §5.21.2.3 a:
    requests at or under the ignores "for 3 minutes", an analogue.)"""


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
    """A zone with no rule able to ask, or asking but not open long enough, is flagged after
    this long. (Own: the literature is silent.)"""


@dataclass(frozen=True, slots=True)
class HeatParams:
    """The sensor "Heat unavailable". It changes no decision."""

    overrun_s: float = 300.0
    """How long the water still heats after the boiler is switched off. (Own: the owner's rule; the
    literature gives the overrun as a function, not a figure.) Draft."""
    pump_entity_id: str | None = None
    """The entity that is on while the boiler's pump runs; None: the overrun alone counts."""


PUMP_DOMAINS: Final = ("binary_sensor", "input_boolean", "switch")
"""The kinds of entity the pump may be: those that are on or off."""

NO_SAFETY_DELAY_S: Final = 3600.0
"""How old a zone's temperature may be where VT has no usable safety delay for it, and how far in
the future its timestamp may lie at most. Not a setting. (VT's own default of that delay.)"""


_ZONE_RANGES: dict[str, tuple[float, float]] = {
    "weight": (0.0, 3.0),
    "request_on": (0.5, 1.0),
    "request_off": (0.0, 0.5),
    "wait_on_k": (0.2, 2.0),
    "wait_s": (300.0, 3600.0),
    "reached_k": (0.0, 0.5),
    "lasting_on": (0.05, 0.9),
    "lasting_off": (0.0, 0.5),
    "partial_on_k": (0.1, 2.0),
    "power_short_on_k": (0.0, 2.0),
    "power_short_off_k": (-0.5, 2.0),
    "persist_s": (0.0, 1800.0),
    "opening_s": (0.0, 600.0),
    "level2_shortfall_k": (0.2, 5.0),
    "level3_shortfall_k": (0.2, 5.0),
    "level_s": (0.0, 3600.0),
    "level_release_k": (0.0, 2.0),
}
_ZONE_FLAGS = ("demand_rule", "lasting", "partial_shortfall")

_ZONE_PAIRS = (
    ("request_on", "request_off"),
    ("wait_on_k", "reached_k"),
    ("lasting_on", "lasting_off"),
    ("partial_on_k", "reached_k"),
    ("power_short_on_k", "power_short_off_k"),
)
"""Each (on, off) pair: the "off" field is wrong when it is not below the "on" one. ``reached_k``
ends every rule on the shortfall, so it stands under each of their starts."""

_HOUSE_RANGES: dict[str, tuple[float, float]] = {
    "call_on": (1.0, 6.0),
    "call_off": (0.0, 5.5),
    "persist_s": (0.0, 1800.0),
}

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

POWER_RANGE_W: Final = (1.0, 1e6)
"""The power criterion's valid values, start and stop, in watts."""

_POWER_FIELDS: Final = ("power_on_w", "power_off_w")


type _Owner = type[ZoneParams] | type[HouseParams] | type[CheckParams] | type[HeatParams]


def field_range(owner: _Owner, name: str) -> tuple[float, float] | None:
    """The closed range the check applies to a numeric field; ``POWER_RANGE_W`` for the power
    pair; None for a flag, the pump's entity or an unknown name."""
    if owner is HouseParams and name in _POWER_FIELDS:
        return POWER_RANGE_W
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


def _flag(value: object) -> bool:
    """True when the value is exactly ``True`` or ``False`` (not 1, 0, text or None)."""
    return value is True or value is False


def zone_errors(params: ZoneParams) -> list[str]:
    """The fields of ``params`` that are wrong, in their order; empty when all are right."""
    good = {name: _within(getattr(params, name), *limits) for name, limits in _ZONE_RANGES.items()}
    errors = [name for name, value in good.items() if value is None]
    errors += [name for name in _ZONE_FLAGS if not _flag(getattr(params, name))]
    for on_name, off_name in _ZONE_PAIRS:
        on, off = good[on_name], good[off_name]
        if on is not None and off is not None and off >= on:
            errors.append(off_name)
    level2, level3 = good["level2_shortfall_k"], good["level3_shortfall_k"]
    if level2 is not None and level3 is not None and level3 <= level2:
        errors.append("level3_shortfall_k")
    release = good["level_release_k"]
    if level2 is not None and release is not None and release >= level2:
        errors.append("level_release_k")
    wait = good["wait_on_k"]
    if wait is not None and level2 is not None and wait > level2:
        errors.append("wait_on_k")
    return _ordered(errors, ZoneParams)


def house_errors(params: HouseParams) -> list[str]:
    """The fields of ``params`` that are wrong, in their order; empty when all are right."""
    good = {name: _within(getattr(params, name), *limits) for name, limits in _HOUSE_RANGES.items()}
    errors = [name for name, value in good.items() if value is None]
    call_on, call_off = good["call_on"], good["call_off"]
    if call_on is not None and call_off is not None and call_off >= call_on:
        errors.append("call_off")
    on, off = params.power_on_w, params.power_off_w
    if on is not None or off is not None:
        on_w = _within(on, *POWER_RANGE_W) if on is not None else None
        off_w = _within(off, *POWER_RANGE_W) if off is not None else None
        if on_w is None:
            errors.append("power_on_w")
        if off_w is None or (on_w is not None and off_w >= on_w):
            errors.append("power_off_w")
    return _ordered(errors, HouseParams)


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
    """Each field once, in the order ``owner`` lists them (``persist_s`` is in both classes)."""
    order = [field.name for field in fields(owner)]
    return sorted(set(errors), key=order.index)
