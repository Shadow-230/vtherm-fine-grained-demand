"""The plugin's answer to VT over time: heat, no heat, or nothing.

VT may ask at any moment, and an answer it got never expires on VT's side. So the plugin keeps
its last **judged** answer — from an evaluation that could judge the zones — with its time, and
measures its age whenever it is read. Nothing is answered (None: VT's own thresholds decide) when
the answer is too old or not trusted yet.

**No flipping.** An evaluation that could not judge leaves the last answer as it was, until it is
``ANSWER_MAX_AGE_S`` old. After that the plugin answers again only once judged evaluations have
gone on for ``RECOVER_S`` with no gap of ``ANSWER_MAX_AGE_S`` between them. The very first judged
evaluation answers at once.

**Asking VT again.** VT decides only when something changes on its side. ``ask_again`` says whether
its last known command still differs from the plugin's answer after the time VT may take.

Pure logic: no Home Assistant, nothing raises. The boiler's run times are not here: they are Smart
Boiler's or the boiler's own. Every value is a draft until the owner's test session.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Final

ANSWER_MAX_AGE_S: Final = 120.0
"""How old the last judged answer may be. (Own: four missed ticks; within the maker's rule that a
sender repeats at most every half of the receiver's monitoring time, Theben EU 1 KNX.) Draft."""
RECOVER_S: Final = 180.0
"""How long judged evaluations must go on before the plugin answers again. (Own: with the age
limit, at most one switch each way in five minutes.) Draft."""
FOLLOW_MARGIN_S: Final = 90.0
"""How long VT's command may differ from the answer before VT is asked again. (ASHRAE G36 Addendum
y §5.21.10.6: a status differing from the command for 90 seconds, an analogue.) Draft."""
DELAY_MAX_S: Final = 600.0
"""The longest activation delay VT's form accepts; used when the delay cannot be read. Draft."""


@dataclass(frozen=True, slots=True)
class AnswerState:
    """The last judged answer and whether it may be given."""

    heat: bool | None = None
    """The last judged answer."""
    at: float | None = None
    """Its time."""
    run_since: float | None = None
    """The start of the judged evaluations without a gap."""
    trusted: bool = False
    """The answer may be given while it is not too old."""


def _finite(value: object) -> float | None:
    """The value as a finite number; None for anything else (an int too large for a float too)."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    try:
        number = float(value)
    except OverflowError:
        return None
    return number if math.isfinite(number) else None


def _current(at: float | None, now: float) -> bool:
    """Whether a judged answer given at ``at`` is not too old, nor later than now."""
    return at is not None and 0.0 <= now - at < ANSWER_MAX_AGE_S


def judged(state: AnswerState, heat: bool, now: object) -> AnswerState:
    """The state after an evaluation that judged ``heat`` at ``now`` (seconds, any monotonic
    origin). ``now`` not a finite number, or ``heat`` neither True nor False: ``state``
    unchanged."""
    clock = _finite(now)
    if clock is None or (heat is not True and heat is not False):
        return state
    if state.at is None:
        return AnswerState(heat, clock, clock, True)
    if state.run_since is None or not _current(state.at, clock):
        return AnswerState(heat, clock, clock, False)
    trusted = state.trusted or clock - state.run_since >= RECOVER_S
    return AnswerState(heat, clock, state.run_since, trusted)


def answer_at(state: AnswerState, now: object) -> bool | None:
    """The answer to give at ``now``: heat or no heat; None when there is none to trust."""
    clock = _finite(now)
    if clock is None or not state.trusted or not _current(state.at, clock):
        return None
    return state.heat


def ask_again(
    command: object, boiler_on: object, since: object, delay_s: object, now: object
) -> bool:
    """Whether to ask VT for a decision again: ``command`` is an answer (exactly True or False),
    VT's last known command state ``boiler_on`` is not that answer (unknown counts as different),
    and since ``since`` VT has had the margin, for a start also its activation delay."""
    if command is not True and command is not False:
        return False
    if boiler_on is command:
        return False
    start, clock = _finite(since), _finite(now)
    if start is None or clock is None:
        return False
    allowed = FOLLOW_MARGIN_S
    if command is True:
        delay = _finite(delay_s)
        usable = delay is not None and 0.0 <= delay <= DELAY_MAX_S
        allowed += delay if delay is not None and usable else DELAY_MAX_S
    return clock - start >= allowed
