"""A zone that can never call. It is flagged for the installer; the flag changes no decision.

- **No rule:** for ``never_s`` VT has given no request of a zone it lets heat (``Block.NO_DATA``).
  Any request starts the count again.
- **Never open:** asking for ``LEAST_ASK`` or more, for ``never_s`` of asking time, without being
  open long enough — a valve held under its threshold, a relay's ON phase too short for the opening
  delay (an OFF phase the zone stays open through is no break: ``zone``). Two things start the count
  again: the zone open for ``persist_s``, or for ``opening_s`` where that is less, without a break (a
  shorter spell neither adds nor resets: a relay open for seconds only heats nothing), or the zone
  running with a known shortage under ``WARM_K`` for ``persist_s`` without a break — a warm zone
  needs no repair, but one warm reading does not make it warm.

A zone runs while its request is known and its thermometer reports; a silent one stops both counts
where they are.

Times are integrated between observations as in ``rogue`` (an interval over ``GAP_S`` or a clock
gone back is not counted, and breaks a spell of being open or warm). ``never_s`` is
``CheckParams``': a wrong value there stops the flag, never a decision. The defaults and their
basis are in ``params``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from .params import CheckParams, ZoneParams, check_errors, zone_errors
from .rogue import GAP_S
from .zone import Block, ZoneResult, _reaches, demand_of

WARM_K: Final = 0.12
"""A zone short of its setpoint by less than this is warm for this check. (Own: the literature is
silent; over 0.1 K, one step of a common sensor.) No call begins or ends by it."""
LEAST_ASK: Final = 0.10
"""The least request that asks for this check. (Own: under it a valve may rightly stay shut.)"""


class NeverCall(StrEnum):
    """Why a zone can never call."""

    NO_RULE = "no_rule"
    NEVER_OPEN = "never_open"


@dataclass(frozen=True, slots=True)
class NeverState:
    """One zone's spells without a request and asking without opening."""

    last: float | None = None
    """The last observation."""
    no_rule: bool = False
    """Whether VT gave no request of it at the last observation."""
    unopened: bool = False
    """Whether it asked without being open at the last observation."""
    no_rule_s: float = 0.0
    """The time without a request, since the last one."""
    unopened_s: float = 0.0
    """Asking time without being open, since the zone was last open or warm long enough."""
    opened_since: float | None = None
    """The first observation of the current unbroken spell of being counted open; None when the last
    observation did not find the zone open."""
    warm_since: float | None = None
    """The first observation of the current unbroken spell of running with a known shortage under
    ``WARM_K``; None when the last observation did not find the zone so."""


def _finite(value: object) -> float | None:
    """The value as a finite number; None for anything else (an int too large for a float too)."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    try:
        number = float(value)
    except OverflowError:
        return None
    return number if math.isfinite(number) else None


def _spell(previous: object, last: float | None, holds: bool, clock: float) -> float | None:
    """The start of an unbroken spell while its condition holds, else None: the previous start if
    usable and the last observation is no more than ``GAP_S`` old, else now."""
    if not holds:
        return None
    since = _finite(previous)
    unbroken = last is not None and 0.0 <= clock - last <= GAP_S
    return since if unbroken and since is not None and since <= clock else clock


def observe_never(
    state: NeverState, result: ZoneResult, params: ZoneParams, now: object
) -> NeverState:
    """Add an observation of the zone at ``now``: the interval since the last one counted as the
    last one found it, then the zone as ``result`` finds it now."""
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
    running = result.blocked is None and not result.unsure
    demand = demand_of(result.demand)
    asking = running and demand is not None and _reaches(demand, LEAST_ASK)
    no_rule = result.blocked is Block.NO_DATA
    if running:
        no_rule_s = 0.0
    opened_since = _spell(state.opened_since, state.last, result.open is True, clock)
    enough_s = min(params.opening_s, params.persist_s)
    open_enough = opened_since is not None and clock - opened_since >= enough_s
    shortage = _finite(result.shortage_k)
    warm = running and shortage is not None and shortage < WARM_K
    warm_since = _spell(state.warm_since, state.last, warm, clock)
    warm_enough = warm_since is not None and clock - warm_since >= params.persist_s
    if open_enough or warm_enough:
        unopened_s = 0.0
    unopened = asking and result.open is not True
    return NeverState(clock, no_rule, unopened, no_rule_s, unopened_s, opened_since, warm_since)


def never_reasons(state: NeverState, params: CheckParams) -> tuple[NeverCall, ...]:
    """Why the zone can never call, in the enum's order; empty when it can, or on wrong
    parameters."""
    if check_errors(params):
        return ()
    reasons: list[NeverCall] = []
    if state.no_rule_s >= params.never_s:
        reasons.append(NeverCall.NO_RULE)
    if state.unopened_s >= params.never_s:
        reasons.append(NeverCall.NEVER_OPEN)
    return tuple(reasons)
