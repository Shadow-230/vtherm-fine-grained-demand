"""The comparison with VT: would VT's own rule decide what the plugin answers?

Whenever VT asks the plugin, it says what its thresholds would decide. Each evaluation sets the
plugin's answer beside that. Four kinds: **agree** (both would heat, or neither), **needless
call** (VT's rule would heat, the plugin would not), **zone waiting** (the plugin would heat, VT's
rule would not) and **not compared** (the plugin has no answer of its own — it defers, or something
else holds the heating off — or VT does not ask, so its rule's result is unknown).

Each interval between two observations is counted as the kind found at its start, as the checks
do (``core/rogue.py``: the sampled integration of G36's request-hours). An interval longer than
``GAP_S``, or a clock gone back, is not counted; the totals stay. A **spell** is a run of one kind
of difference: it begins when the kind becomes a needless call (or a zone waiting) and the last
kind that was judged — not "not compared" — was another; so needless, not compared, needless is
one spell, and needless, agree, needless two. The last judged kind is not kept across a restart:
a spell across a restart counts twice.

VT's zones act at their cycles' ends, so a few minutes at each change are timing, not a wrong
decision: the minutes are counted raw, and the spells tell a lag from a lasting difference. VT's
side is its thresholds' result, not the state of the boiler: VT's activation delay is not in it.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import StrEnum

from .house import Outcome
from .rogue import GAP_S


class Agreement(StrEnum):
    """The plugin's answer beside VT's own rule."""

    AGREE = "agree"
    NEEDLESS_CALL = "needless_call"
    """VT's rule would heat, the plugin would not."""
    ZONE_WAITING = "zone_waiting"
    """The plugin would heat, VT's rule would not."""
    NOT_COMPARED = "not_compared"
    """The plugin defers, something else holds the heating off, or VT's rule is unknown."""


@dataclass(frozen=True, slots=True)
class CompareState:
    """The comparison's totals and its current kind."""

    last: float | None = None
    """The last observation."""
    kind: Agreement = Agreement.NOT_COMPARED
    since: float | None = None
    """The current kind's start."""
    judged: Agreement | None = None
    """The last kind that was not "not compared" (the spells)."""
    counted_since: float | None = None
    """The first observation ever (kept across restarts)."""
    agree_s: float = 0.0
    needless_s: float = 0.0
    waiting_s: float = 0.0
    unjudged_s: float = 0.0
    needless_spells: int = 0
    waiting_spells: int = 0


def _clock(value: object) -> float | None:
    """The value as a finite number; None for anything else (an int too large for a float too)."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    try:
        number = float(value)
    except OverflowError:
        return None
    return number if math.isfinite(number) else None


def _outcome(answer: object) -> Outcome | None:
    """The answer as an ``Outcome``, given as one or as its value; None for anything else."""
    if isinstance(answer, Outcome):
        return answer
    if isinstance(answer, str):
        try:
            return Outcome(answer)
        except ValueError:
            return None
    return None


def agreement(answer: object, boiler_on: object) -> Agreement:
    """The kind at one moment: ``answer`` an ``Outcome`` or its value; ``boiler_on``, whether VT's
    rule would have the boiler on, counts only when it is True or False."""
    outcome = _outcome(answer)
    if outcome is None or outcome is Outcome.DEFER:
        return Agreement.NOT_COMPARED
    if boiler_on is not True and boiler_on is not False:
        return Agreement.NOT_COMPARED
    if outcome is Outcome.HEAT:
        return Agreement.AGREE if boiler_on else Agreement.ZONE_WAITING
    return Agreement.NEEDLESS_CALL if boiler_on else Agreement.AGREE


def _sane(total: float) -> float:
    """A total as a finite number ≥ 0, else 0."""
    return total if math.isfinite(total) and total >= 0.0 else 0.0


def _add(total: float, interval: float) -> float:
    """A total with an interval added; never negative, never NaN."""
    return _sane(_sane(total) + interval)


def observe_compare(
    state: CompareState, answer: object, boiler_on: object, now: object
) -> CompareState:
    """Add an observation at ``now``: the interval since the last one counted as the kind found
    then, then the kind found now. ``now`` not a finite number: ``state`` unchanged."""
    clock = _clock(now)
    if clock is None:
        return state
    agree_s, needless_s = state.agree_s, state.needless_s
    waiting_s, unjudged_s = state.waiting_s, state.unjudged_s
    if state.last is not None and 0.0 < clock - state.last <= GAP_S:
        interval = clock - state.last
        if state.kind is Agreement.AGREE:
            agree_s = _add(agree_s, interval)
        elif state.kind is Agreement.NEEDLESS_CALL:
            needless_s = _add(needless_s, interval)
        elif state.kind is Agreement.ZONE_WAITING:
            waiting_s = _add(waiting_s, interval)
        else:
            unjudged_s = _add(unjudged_s, interval)
    kind = agreement(answer, boiler_on)
    since = state.since
    if kind is not state.kind or since is None or since > clock:
        since = clock
    needless_spells, waiting_spells = state.needless_spells, state.waiting_spells
    if kind is not state.judged:
        if kind is Agreement.NEEDLESS_CALL:
            needless_spells += 1
        elif kind is Agreement.ZONE_WAITING:
            waiting_spells += 1
    judged = state.judged if kind is Agreement.NOT_COMPARED else kind
    counted_since = state.counted_since if state.counted_since is not None else clock
    return CompareState(
        last=clock,
        kind=kind,
        since=since,
        judged=judged,
        counted_since=counted_since,
        agree_s=agree_s,
        needless_s=needless_s,
        waiting_s=waiting_s,
        unjudged_s=unjudged_s,
        needless_spells=needless_spells,
        waiting_spells=waiting_spells,
    )
