"""A rogue zone (Guideline 36's term): one that asks for heat more than ``rogue_share`` of
``rogue_window_s`` (ASHRAE Guideline 36: 70 % of an hour) is flagged for the installer — a wrong
setpoint, a sensor in the sun's shade, a valve that never closes. The flag changes no decision.

The history is the zone's asking spans within the last window, so it stays small. Less than one
window of history judges nothing; a clock that is unusable or goes back starts it again.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .params import HouseParams, house_errors


@dataclass(frozen=True, slots=True)
class RogueState:
    started: float | None = None
    """When the history began."""
    last: float | None = None
    """The last observation."""
    requesting: bool = False
    """Whether the zone asked at the last observation."""
    spans: tuple[tuple[float, float], ...] = ()
    """The closed spans of asking within the last window."""


def _clock(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def observe(state: RogueState, requesting: object, now: object, window_s: float) -> RogueState:
    """Add an observation: whether the zone asks at ``now``."""
    clock = _clock(now)
    if clock is None:
        return RogueState()
    asks = requesting is True
    if state.last is None or state.started is None or clock < state.last:
        return RogueState(started=clock, last=clock, requesting=asks)
    spans = list(state.spans)
    if state.requesting and clock > state.last:
        if spans and spans[-1][1] == state.last:
            spans[-1] = (spans[-1][0], clock)
        else:
            spans.append((state.last, clock))
    horizon = clock - window_s
    kept = tuple((max(start, horizon), end) for start, end in spans if end > horizon)
    return RogueState(started=state.started, last=clock, requesting=asks, spans=kept)


def share(state: RogueState, now: object, window_s: float) -> float | None:
    """The share of the last window the zone asked, the open span up to ``now`` included; None
    before a whole window of history."""
    clock = _clock(now)
    if clock is None or state.started is None or clock - state.started < window_s:
        return None
    spans = list(state.spans)
    if state.requesting and state.last is not None and clock > state.last:
        spans.append((state.last, clock))
    horizon = clock - window_s
    asked = sum(max(0.0, min(end, clock) - max(start, horizon)) for start, end in spans)
    return asked / window_s


def is_rogue(state: RogueState, now: object, params: HouseParams) -> bool:
    """Whether the zone asked more than ``rogue_share`` of the last ``rogue_window_s``."""
    if house_errors(params):
        return False
    value = share(state, now, params.rogue_window_s)
    return value is not None and value > params.rogue_share
