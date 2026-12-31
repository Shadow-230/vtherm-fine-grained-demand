"""Whether something else holds the heating off, as one entity the user picks says it.

Only "on" holds, and "off" ends it at once. An entity that cannot be read holds nothing, but for one
case: where it was "on" at the last reading the hold stands until the entity has been unreadable for
``UNREADABLE_S``, so a short loss of it does not start the boiler. No age of a state is judged: one
that stays the same is not old.

What a hold does to the answer is ``house.decide``'s: it only turns "heat" into "no heat".

Pure logic: no Home Assistant, nothing raises. Times are seconds on one monotonic clock. Without a
usable one an unreadable entity holds nothing: the heating is as without it.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from enum import StrEnum
from typing import Final

UNREADABLE_S: Final = 120.0
"""How long a hold outlives the last reading of its entity. (Own; as ``heat.PUMP_UNREADABLE_S``.)"""


class Signal(StrEnum):
    """One reading of the entity."""

    NOT_SET = "not_set"
    """No entity is picked."""
    ON = "on"
    OFF = "off"
    UNREADABLE = "unreadable"
    """Missing, unavailable, or any other state."""


@dataclass(frozen=True, slots=True)
class HeldOff:
    """The hold between two readings."""

    on: bool = False
    """The heating is held off."""
    since: float | None = None
    """Since when, without a break; None while it is not, or without a clock."""
    lost_at: float | None = None
    """While it stands on the last reading: since when the entity cannot be read."""


def _clock(value: object) -> float | None:
    """The value as a finite number; None for anything else (an int too large for a float too)."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    try:
        number = float(value)
    except OverflowError:
        return None
    return number if math.isfinite(number) else None


def follow(state: HeldOff, signal: Signal, now: object) -> HeldOff:
    """The hold after the reading ``signal`` at ``now``."""
    clock = _clock(now)
    if signal is Signal.ON:
        since = state.since if state.on else None
        if clock is not None and (since is None or since > clock):
            since = clock
        return HeldOff(on=True, since=since)
    if signal is not Signal.UNREADABLE or not state.on or clock is None:
        return HeldOff()
    lost_at = state.lost_at if state.lost_at is not None else clock
    if not 0.0 <= clock - lost_at < UNREADABLE_S:  # over, or the clock went back
        return HeldOff()
    return replace(state, lost_at=lost_at)


def held_for(state: HeldOff, now: object) -> float | None:
    """How long the heating has been held off, seconds; None while it is not, or without a
    clock."""
    clock = _clock(now)
    if not state.on or state.since is None or clock is None:
        return None
    return max(clock - state.since, 0.0)
