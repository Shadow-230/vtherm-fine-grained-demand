"""An issue's persistence: raised once its condition has held for a while, cleared once it has
been false for a while.

The on- and off-delay of alarm management (ISA-18.2, against chattering): a condition must hold
for ``raise_s`` before the issue is raised and be false for ``clear_s`` before it is cleared. A
condition that turns back before its time ends the pending spell. An **unknown** condition (VT
not readable, the plugin's check failed) pauses a pending spell: its time neither advances nor
resets it, and the raised state stays as it is. The time between an unknown and the next known
observation is not counted. An interval longer than ``GAP_S`` (a clock jumped forward, a long
stall), or a clock gone back, is not counted either: the pending time stays, and counting goes on
from the new observation. A zero time acts on the first observation. Every value is a draft until
the owner's test session (P6).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .rogue import GAP_S


@dataclass(frozen=True, slots=True)
class Hold:
    """How long a condition must hold before an issue is raised, and be false before it clears."""

    raise_s: float
    clear_s: float


@dataclass(frozen=True, slots=True)
class HoldState:
    """One issue's state between observations."""

    raised: bool = False
    pending_s: float = 0.0
    """The known time the condition has held against ``raised``."""
    last: float | None = None
    """The last known observation of that pending spell."""


def _clock(value: object) -> float | None:
    """The value as a finite number; None for anything else (an int too large for a float too)."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    try:
        number = float(value)
    except OverflowError:
        return None
    return number if math.isfinite(number) else None


def hold_errors(hold: Hold) -> list[str]:
    """The names of the hold's times that are not a finite number ≥ 0 (a bool refused)."""
    errors: list[str] = []
    for name in ("raise_s", "clear_s"):
        value = _clock(getattr(hold, name, None))
        if value is None or value < 0.0:
            errors.append(name)
    return errors


def step_hold(state: HoldState, condition: object, now: object, hold: Hold) -> HoldState:
    """The issue's state after observing ``condition`` at ``now``: True raises, False clears,
    each after its hold; anything but True or False pauses. A wrong ``hold`` or ``now`` not a
    finite number: ``state`` unchanged."""
    clock = _clock(now)
    if hold_errors(hold) or clock is None:
        return state
    pending_s = _clock(state.pending_s)
    pending_s = pending_s if pending_s is not None and pending_s >= 0.0 else 0.0
    if condition is not True and condition is not False:
        return HoldState(state.raised, pending_s, None)
    if condition is state.raised:
        return HoldState(state.raised, 0.0, None)
    last = _clock(state.last)
    if last is not None and 0.0 <= clock - last <= GAP_S:
        pending_s += clock - last
    needed = float(hold.raise_s) if condition else float(hold.clear_s)
    if pending_s >= needed:
        return HoldState(condition, 0.0, None)
    return HoldState(state.raised, pending_s, clock)
