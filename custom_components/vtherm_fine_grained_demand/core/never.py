"""A zone that can never call. It is flagged for the installer; the flag changes no decision.

- **Weight 0:** its requests never count. The fix is to untick the zone in VT's central boiler.
- **No rule:** running for ``never_s`` with no rule able to ask — its demand under
  ``request_on``, or ``demand_rule`` off whatever the demand, its shortfall unknown (so neither the
  bounded wait nor the moderate shortfall can run), and no lasting demand possible (``lasting``
  off, the cycle unreadable, or the demand under ``lasting_on``). The core's bounded wait cannot be
  switched off and runs on any known shortfall, so in practice this is "the temperature or setpoint
  unknown for ``never_s``, with a low demand or without the demand's rule".
- **Never open:** asking for ``never_s`` of asking time without being open long enough — a valve
  held under its threshold, a relay's ON phase too short for the opening delay (an OFF phase the
  zone stays open through is no break: ``zone``). Two things start
  the count again: the zone counted open for ``opening_s`` without a break (so about twice the
  opening delay after its emitter turned on; a shorter spell neither adds nor resets), or the zone
  running with a known shortfall under ``WARM_K`` for ``persist_s`` without a break — a warm zone
  needs no repair, even one that still asks until it reaches its setpoint, but one warm reading
  does not make it warm.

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
from .zone import ZoneInput, ZoneResult, cycle_of, demand_of

WARM_K: Final = 0.12
"""A zone short of its setpoint by less than this is warm for this check. (Own: the literature is
silent.) Under every default start of a request, so a zone short enough to begin one is never warm
here; over 0.1 K, one step of a common sensor. No request begins or ends by it."""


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
    """Asking time without being open, since the zone was last open or warm long enough."""
    opened_since: float | None = None
    """The first observation of the current unbroken spell of being counted open; None when the last
    observation did not find the zone open."""
    warm_since: float | None = None
    """The first observation of the current unbroken spell of running with a known shortfall under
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
        (params.demand_rule and demand is not None and demand >= params.request_on)
        or _finite(result.shortfall) is not None
        or lasting_possible
        or asking
    )
    no_rule = running and not can_ask
    if running and can_ask:
        no_rule_s = 0.0
    opened_since = _spell(state.opened_since, state.last, result.open is True, clock)
    open_enough = opened_since is not None and clock - opened_since >= params.opening_s
    shortfall = _finite(result.shortfall)
    warm = running and shortfall is not None and shortfall < WARM_K
    warm_since = _spell(state.warm_since, state.last, warm, clock)
    warm_enough = warm_since is not None and clock - warm_since >= params.persist_s
    if open_enough or warm_enough:
        unopened_s = 0.0
    unopened = asking and result.open is not True
    return NeverState(clock, no_rule, unopened, no_rule_s, unopened_s, opened_since, warm_since)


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
