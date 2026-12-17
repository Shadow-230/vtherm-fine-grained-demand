"""A rogue zone (ASHRAE Guideline 36's term): one that keeps asking for heat — a wrong setpoint, a
sensor out of place, an emitter too small for the room. It is flagged for the installer; the flag
changes no decision.

Guideline 36's form (§5.1.14.1): per zone, since the last reset, the **run time** — the zone known
and allowed to heat (not blocked; G36: any mode but Unoccupied) — and the **asking time** — run
time with a **full** request (G36's request is the plant request, a valve over 95 %; a partial
request, as a floor zone's lasting demand, is not counted). Cumulative = asking / run. A zone is
flagged when its weight is above 0, its run time exceeds ``rogue_min_run_s`` (40 h) and Cumulative
has exceeded ``rogue_share`` (70 %) continuously for ``rogue_hold_s`` (1 h). A run time above
``rogue_reset_run_s`` (400 h) starts both again; a manual reset is ``RogueState()``. So a cold
morning no longer flags a zone.

Each interval between two observations is integrated (G36 samples every 5 min; the same in the
limit). An interval longer than ``GAP_S``, or a clock gone back, is not counted; the totals stay.
The values are ``CheckParams``': a wrong one stops the flag (nothing observed, nothing flagged),
never a decision. Every value is a draft until the simulator (P3).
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
    """The run time: the zone not blocked."""
    asked_s: float = 0.0
    """The asking time: run time with a full request."""
    last: float | None = None
    """The last observation."""
    running: bool = False
    """Whether the zone ran at the last observation."""
    asking: bool = False
    """Whether it asked fully at the last observation."""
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


def observe(state: RogueState, result: ZoneResult, now: object, params: CheckParams) -> RogueState:
    """Add an observation of the zone at ``now``: the interval since the last one counted as the
    last one found it, then the zone as ``result`` finds it now."""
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
    running = result.blocked is None
    request = _clock(result.request)
    asking = running and request is not None and request >= 1.0
    over_since = state.over_since
    if run_s > params.rogue_reset_run_s:
        run_s, asked_s, over_since = 0.0, 0.0, None
    over = run_s > 0.0 and asked_s / run_s > params.rogue_share
    if over:
        over_since = over_since if over_since is not None and over_since <= clock else clock
    else:
        over_since = None
    return RogueState(run_s, asked_s, clock, running, asking, over_since)


def cumulative(state: RogueState) -> float | None:
    """The asking time's share of the run time; None before any run time."""
    if state.run_s == 0.0:
        return None
    return state.asked_s / state.run_s


def is_rogue(state: RogueState, now: object, params: CheckParams, weight: object) -> bool:
    """Whether the zone is flagged at ``now``: a weight above 0, run time over ``rogue_min_run_s``
    and Cumulative over ``rogue_share`` for ``rogue_hold_s``."""
    clock = _clock(now)
    if check_errors(params) or clock is None:
        return False
    zone_weight = _clock(weight)
    if zone_weight is None or not 0.0 < zone_weight <= 3.0:
        return False
    since = state.over_since
    return (
        state.run_s > params.rogue_min_run_s
        and since is not None
        and since <= clock
        and clock - since >= params.rogue_hold_s
    )
