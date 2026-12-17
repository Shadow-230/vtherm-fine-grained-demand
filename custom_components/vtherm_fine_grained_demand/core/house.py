"""The house's decision: does the boiler heat?

The zones' requests are weighted and summed (G36's importance multiplier); the boiler is called
while the sum exceeds ``ignores`` (G36), or once Σ(power × demand) reaches ``power_on_w`` and until
it falls below ``power_off_w`` (VT's power criterion, kept). The call starts at the first decision
with a request and ends at the first without one: no minimum burn, no minimum rest, no delay
before stopping — the boiler's run times are Smart Boiler's or the boiler's own, not this plugin's.

Hard limits: VT stopped ends the call at once. When the plugin cannot judge — VT's own state
unknown, no zone it can read, no usable clock, wrong parameters — it answers "defer": VT's own
thresholds decide, the safety net the installer sets.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from .params import HouseParams, house_errors
from .zone import Block, ZoneResult, demand_of

UNREADABLE = frozenset({Block.BAD_PARAMS, Block.NO_CLOCK, Block.STALE, Block.NO_DATA})
"""A zone blocked for these is unknown; a zone that is off or has its window open is known not
to need heat."""


class Outcome(StrEnum):
    """The plugin's answer to VT."""

    HEAT = "heat"
    IDLE = "idle"
    DEFER = "defer"
    """VT decides on its own thresholds."""


class HouseReason(StrEnum):
    """Why the answer is what it is."""

    REQUESTS = "requests"
    POWER = "power"
    NO_REQUESTS = "no_requests"
    VT_STOPPED = "vt_stopped"
    VT_UNKNOWN = "vt_unknown"
    NO_ZONE_DATA = "no_zone_data"
    NO_CLOCK = "no_clock"
    BAD_PARAMS = "bad_params"


@dataclass(frozen=True, slots=True)
class ZoneCall:
    """One zone as the house sees it."""

    level: object
    """0–3, from the zone's request."""
    weight: object
    """The zone's weight, 0–3."""
    readable: object
    """True when the plugin knows the zone's state."""
    demand: object
    """The zone's demand 0–1, for the power criterion."""
    power_w: object
    """The zone's emitter power in watts, for the power criterion."""


@dataclass(frozen=True, slots=True)
class HouseInput:
    zones: Sequence[ZoneCall]
    heating_allowed: object
    """True when VT lets the house heat (not stopped, central mode not off); False when it does
    not; anything else is unknown."""


@dataclass(frozen=True, slots=True)
class HouseState:
    heating: bool = False
    """Whether the last heat-or-idle answer was "heat": it holds VT's power criterion between
    ``power_off_w`` and ``power_on_w``. A defer keeps it; VT stopped clears it."""


@dataclass(frozen=True, slots=True)
class Decision:
    outcome: Outcome
    reason: HouseReason
    weighted: float
    power_w: float
    state: HouseState


def call_of(result: ZoneResult, weight: float, power_w: object = None) -> ZoneCall:
    """The house's view of a zone's request."""
    return ZoneCall(
        level=result.level,
        weight=weight,
        readable=result.blocked not in UNREADABLE,
        demand=result.demand,
        power_w=power_w,
    )


def _finite(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def _weighted(call: ZoneCall) -> float:
    level, weight = call.level, _finite(call.weight)
    if isinstance(level, bool) or not isinstance(level, int) or not 0 <= level <= 3:
        return 0.0
    if weight is None or not 0.0 <= weight <= 3.0:
        return 0.0
    return weight * level


def _power(call: ZoneCall) -> float:
    demand, power = demand_of(call.demand), _finite(call.power_w)
    if demand is None or power is None or power < 0.0:
        return 0.0
    return power * demand


def decide(state: HouseState, given: HouseInput, params: HouseParams, now: object) -> Decision:
    """The plugin's answer at ``now`` (seconds, any monotonic origin), from its previous state.

    No timer is kept here, so a clock that goes back changes nothing; an unusable clock still
    defers, the cautious answer.
    """
    if house_errors(params):
        return Decision(Outcome.DEFER, HouseReason.BAD_PARAMS, 0.0, 0.0, state)
    if _finite(now) is None:
        return Decision(Outcome.DEFER, HouseReason.NO_CLOCK, 0.0, 0.0, state)

    readable = [call for call in given.zones if call.readable is True]
    weighted = sum(_weighted(call) for call in readable)
    power = sum(_power(call) for call in readable)

    if given.heating_allowed is False:
        stopped = HouseState(heating=False)
        return Decision(Outcome.IDLE, HouseReason.VT_STOPPED, weighted, power, stopped)
    if given.heating_allowed is not True:
        return Decision(Outcome.DEFER, HouseReason.VT_UNKNOWN, weighted, power, state)
    if not readable:
        return Decision(Outcome.DEFER, HouseReason.NO_ZONE_DATA, weighted, power, state)

    asked = weighted > params.ignores
    on_power = params.power_on_w is not None and power >= params.power_on_w
    keep_power = params.power_off_w is not None and power >= params.power_off_w

    heat = (asked or keep_power) if state.heating else (asked or on_power)
    if not heat:
        idle = HouseState(heating=False)
        return Decision(Outcome.IDLE, HouseReason.NO_REQUESTS, weighted, power, idle)
    why = HouseReason.REQUESTS if asked else HouseReason.POWER
    return Decision(Outcome.HEAT, why, weighted, power, HouseState(heating=True))
