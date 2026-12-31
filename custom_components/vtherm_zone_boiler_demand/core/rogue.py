"""A rogue zone (ASHRAE Guideline 36's term): one that keeps asking for heat — a wrong setpoint, a
sensor out of place, an emitter too small for the room. It is flagged for the installer; the flag
changes no decision.

Guideline 36's form (§5.1.14.1): per zone, since the last reset, the **run time** — the zone known
and allowed to heat, its thermometer reporting (G36: any mode but Unoccupied) — and the **asking
time** — run time with G36's **reset request** on the zone's demand (valve over 95 %, held until
under 85 %, Addendum h §5.6.8.3 c; ``rogue_on``, ``rogue_off``): a zone's request that calls the
boiler is far smaller, and a healthy zone may hold it for hours on a cold day. The reset request
follows the demand only while the zone runs: a blocked zone's demand neither sets nor releases it,
and a blocked zone neither runs nor asks; a running zone whose demand is unknown keeps the request
but does not ask (unknown data is no request). While something else holds the heating off
(``counts`` False) a zone is taken as a blocked one: that it lacks heat then says nothing of it.
Cumulative = asking / run. A zone is flagged when its run time exceeds ``rogue_min_run_s`` (40 h)
and Cumulative has exceeded ``rogue_share`` (70 %) continuously for ``rogue_hold_s`` (1 h). A run
time above ``rogue_reset_run_s`` (400 h) starts both again (the reset request, the zone's present
state, stays); a manual reset (``runtime.reset_rogue``) clears the totals and keeps the latch. So a
cold morning flags no zone.

Each interval between two observations is integrated (G36 samples every 5 min; the same in the
limit). An interval longer than ``GAP_S``, or a clock gone back, is not counted; the totals stay.
The values are ``CheckParams``': a wrong one stops the flag (nothing observed, nothing flagged),
never a decision. The defaults and their basis are in ``params``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .params import CheckParams, check_errors
from .zone import ZoneResult

GAP_S = 900.0
"""An interval between two observations longer than this is a gap, not counted."""


@dataclass(frozen=True, slots=True)
class RogueState:
    """One zone's totals since the last reset."""

    run_s: float = 0.0
    """The run time: the zone not blocked and not unsure."""
    asked_s: float = 0.0
    """The asking time: run time with the reset request held."""
    last: float | None = None
    """The last observation."""
    running: bool = False
    """Whether the zone ran, and its time counted, at the last observation."""
    asking: bool = False
    """Whether it ran, with a known demand and the reset request held, at the last observation."""
    latched: bool = False
    """The reset request held: set at a demand of ``rogue_on`` or more, released under
    ``rogue_off``, both only while the zone runs; kept through a block, an unknown demand and the
    reset of the totals."""
    over_since: float | None = None
    """Since when Cumulative has been over ``rogue_share``."""


def _clock(value: object) -> float | None:
    """The value as a finite number; None for anything else (an int too large for a float too)."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    try:
        number = float(value)
    except OverflowError:
        return None
    return number if math.isfinite(number) else None


def observe(
    state: RogueState,
    result: ZoneResult,
    now: object,
    params: CheckParams,
    *,
    counts: bool = True,
) -> RogueState:
    """Add an observation of the zone at ``now``: the interval since the last one counted as the
    last one found it, then the zone as ``result`` finds it now. ``counts`` False: from now on the
    zone neither runs nor asks, whatever ``result`` says."""
    clock = _clock(now)
    if check_errors(params) or clock is None:
        return state
    run_s, asked_s = state.run_s, state.asked_s
    if state.last is not None and 0.0 < clock - state.last <= GAP_S:
        interval = clock - state.last
        if state.running:
            run_s += interval
        if state.asking:
            asked_s += interval
    running = counts and result.blocked is None and not result.unsure
    demand = _clock(result.demand)
    latched = state.latched
    if running and demand is not None:
        if demand >= params.rogue_on:
            latched = True
        elif demand < params.rogue_off:
            latched = False
    asking = running and latched and demand is not None
    over_since = state.over_since
    if run_s > params.rogue_reset_run_s:
        run_s, asked_s, over_since = 0.0, 0.0, None
    over = run_s > 0.0 and asked_s / run_s > params.rogue_share
    if over:
        over_since = over_since if over_since is not None and over_since <= clock else clock
    else:
        over_since = None
    return RogueState(
        run_s=run_s,
        asked_s=asked_s,
        last=clock,
        running=running,
        asking=asking,
        latched=latched,
        over_since=over_since,
    )


def cumulative(state: RogueState) -> float | None:
    """The asking time's share of the run time; None before any run time."""
    if state.run_s == 0.0:
        return None
    return state.asked_s / state.run_s


def is_rogue(state: RogueState, now: object, params: CheckParams) -> bool:
    """Whether the zone is flagged at ``now``: run time over ``rogue_min_run_s`` and Cumulative over
    ``rogue_share`` for ``rogue_hold_s``."""
    clock = _clock(now)
    if check_errors(params) or clock is None:
        return False
    since = state.over_since
    return (
        state.run_s > params.rogue_min_run_s
        and since is not None
        and since <= clock
        and clock - since >= params.rogue_hold_s
    )
