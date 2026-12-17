"""A zone that can never call. It is flagged for the installer; the flag changes no decision.

- **Weight 0:** its requests never count. The fix is to untick the zone in VT's central boiler.
- **No rule:** running for ``never_s`` with no rule able to ask — its demand under
  ``request_on``, its shortfall unknown (so neither the bounded wait nor the moderate shortfall
  can run), and no lasting demand possible (``lasting`` off, the cycle unreadable, or the demand
  under ``lasting_on``). The core's bounded wait cannot be switched off and runs on any known
  shortfall, so in practice this is "the temperature or setpoint unknown for ``never_s``, with a
  low demand".
- **Never open:** asking for ``never_s`` of asking time without once being counted open — a valve
  held under its threshold, an opening delay longer than a relay's ON phase.

Times are integrated between observations as in ``rogue`` (an interval over ``GAP_S`` or a clock
gone back is not counted). ``never_s`` is ``CheckParams``': a wrong value there stops the flag,
never a decision. Every value is a draft until the simulator (P3).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import StrEnum

from .params import CheckParams, ZoneParams, check_errors, zone_errors
from .rogue import GAP_S
from .zone import ZoneInput, ZoneResult, cycle_of, demand_of


class NeverCall(StrEnum):
    """Why a zone can never call."""

    WEIGHT_ZERO = "weight_zero"
    NO_RULE = "no_rule"
    NEVER_OPEN = "never_open"


@dataclass(frozen=True, slots=True)
class NeverState:
    """One zone's spells without a rule and asking without opening."""

    last: float | None = None
    """The last observation."""
    no_rule: bool = False
    """Whether the zone ran with no rule able to ask at the last observation."""
    unopened: bool = False
    """Whether it asked without being open at the last observation."""
    no_rule_s: float = 0.0
    """Running time with no rule able to ask, since a rule last could."""
    unopened_s: float = 0.0
    """Asking time without being open, since the zone was last open."""


def _finite(value: object) -> float | None:
    """The value as a finite number; None for anything else (an int too large for a float too)."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    try:
        number = float(value)
    except OverflowError:
        return None
    return number if math.isfinite(number) else None


def observe_never(
    state: NeverState, given: ZoneInput, result: ZoneResult, params: ZoneParams, now: object
) -> NeverState:
    """Add an observation of the zone at ``now``: the interval since the last one counted as the
    last one found it, then the zone as ``given`` and ``result`` find it now."""
    clock = _finite(now)
    if zone_errors(params) or clock is None:
        return state
    no_rule_s, unopened_s = state.no_rule_s, state.unopened_s
    if state.last is not None and 0.0 < clock - state.last <= GAP_S:
        interval = clock - state.last
        if state.no_rule:
            no_rule_s += interval
        if state.unopened:
            unopened_s += interval
    running = result.blocked is None
    request = _finite(result.request)
    asking = running and request is not None and request > 0.0
    demand = demand_of(result.demand)
    lasting_possible = (
        params.lasting is True
        and cycle_of(given.cycle_s) is not None
        and demand is not None
        and demand >= params.lasting_on
    )
    can_ask = (
        (demand is not None and demand >= params.request_on)
        or _finite(result.shortfall) is not None
        or lasting_possible
        or asking
    )
    no_rule = running and not can_ask
    if running and can_ask:
        no_rule_s = 0.0
    if result.open is True:
        unopened_s = 0.0
    unopened = asking and result.open is not True
    return NeverState(clock, no_rule, unopened, no_rule_s, unopened_s)


def never_reasons(state: NeverState, weight: object, params: CheckParams) -> tuple[NeverCall, ...]:
    """Why the zone can never call, in the enum's order; empty when it can, or on wrong
    parameters."""
    if check_errors(params):
        return ()
    reasons: list[NeverCall] = []
    if _finite(weight) == 0.0:
        reasons.append(NeverCall.WEIGHT_ZERO)
    if state.no_rule_s >= params.never_s:
        reasons.append(NeverCall.NO_RULE)
    if state.unopened_s >= params.never_s:
        reasons.append(NeverCall.NEVER_OPEN)
    return tuple(reasons)
