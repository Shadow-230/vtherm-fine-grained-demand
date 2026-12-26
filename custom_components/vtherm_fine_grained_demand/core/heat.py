"""Whether the radiators get no heat from the boiler: "Heat unavailable".

VT's last boiler command is worked out from its questions, each with its answer (``asked``): a
question carries the command VT had sent *before* it, so the command follows from what was decided
then, and the later questions confirm or refute it. ``step`` moves the clock, takes the pump's
reading and gives the verdict.

**Once the boiler is switched off**, the water still heats for the set minutes; where the pump was
seen running at or after that moment, the pump decides instead: the heat has ended once it has
stood still for ``PUMP_STOP_MIN_S``, or at the latest ``PUMP_RUN_MAX_S`` after the switching off. A
pump that cannot be read for ``PUMP_UNREADABLE_S`` leaves it to the minutes. An end is latched: it
stays until the boiler starts.

**A start is only assumed** until VT says that it was sent. The old count and its end are kept
meanwhile, so a start that never went out changes nothing for good, and after one refuted no other
is assumed until VT says "on".

It changes nothing of the plugin's decision. When in doubt the heat counts as available, or the
state is unknown.

Pure logic: no Home Assistant, nothing raises. Times are seconds on one monotonic clock.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from enum import StrEnum
from typing import Final

PUMP_RUN_MAX_S: Final = 3600.0
"""A pump that never stops counts for this long after the switching off. (Own: the owner's rule.)
Draft."""
PUMP_STOP_MIN_S: Final = 60.0
"""A shorter stop of the pump does not count. (Own: the owner's rule.) Draft."""
PUMP_UNREADABLE_S: Final = 120.0
"""A pump that cannot be read for this long leaves it to the minutes. (Own: the owner's rule.)
Draft."""
START_PROOF_S: Final = 60.0
"""How long after an assumed start "still off" refutes it. (Own.) Draft."""
SAME_DECISION_S: Final = 1.0
"""A repeated question sooner than this belongs to the same decision of VT. (Own.) Draft."""

_DELAY_MAX_S: Final = 600.0
"""The longest activation delay VT's form accepts; used when the delay is unknown."""
_OVERRUN_MAX_S: Final = 3600.0
"""The longest overrun; used when the one given is unusable."""


class Pump(StrEnum):
    """One reading of the boiler's pump."""

    NOT_SET = "not_set"
    RUNNING = "running"
    STOPPED = "stopped"
    UNREADABLE = "unreadable"


class HeatReason(StrEnum):
    """Why the verdict is what it is."""

    BOILER_ON = "boiler_on"
    OVERRUN = "overrun"
    PUMP_RUNNING = "pump_running"
    MINUTES_OVER = "minutes_over"
    PUMP_STOPPED = "pump_stopped"
    PUMP_TOO_LONG = "pump_too_long"
    NOT_KNOWN = "not_known"


@dataclass(frozen=True, slots=True)
class HeatState:
    """What is remembered between the questions and the steps."""

    boiler: bool | None = None
    """VT's last command, as worked out."""
    decided: bool | None = None
    """What VT decided at its last question."""
    off_since: float | None = None
    """The count's start; kept while a start is only assumed."""
    start_at: float | None = None
    """A start decided, going out then (VT's activation delay)."""
    proof_at: float | None = None
    """Set while a start is pending or assumed: from here on "still off" refutes it."""
    start_lost: bool = False
    """A start was refuted: none is assumed until VT says "on"."""
    gone: HeatReason | None = None
    """Latched: why the heat ended; kept while a start is only assumed."""
    pump: bool | None = None
    """The last good reading."""
    pump_ran: bool = False
    """Seen running at or after the switching off: the pump decides."""
    pump_stopped_at: float | None = None
    pump_lost_at: float | None = None
    """Unreadable since."""


@dataclass(frozen=True, slots=True)
class HeatVerdict:
    """What the sensor shows."""

    unavailable: bool | None
    """True: no heat; False: heat available; None: unknown."""
    reason: HeatReason
    due: float | None
    """When the clock alone may change it; None: never."""


def _finite(value: object) -> float | None:
    """The value as a finite number; None for anything else (an int too large for a float too)."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    try:
        number = float(value)
    except OverflowError:
        return None
    return number if math.isfinite(number) else None


def _bool(value: object) -> bool | None:
    """The value when it is exactly True or False."""
    return value if isinstance(value, bool) else None


# --- VT's questions ------------------------------------------------------------------------------


def _new_count(state: HeatState, at: float) -> HeatState:
    """VT switched the boiler off at ``at``: the water still heats from here."""
    return replace(
        state,
        boiler=False,
        off_since=at,
        start_at=None,
        proof_at=None,
        gone=None,
        pump_ran=state.pump is True,
    )


def _confirmed_on(state: HeatState, start_lost: bool) -> HeatState:
    """VT says that the boiler is on."""
    return replace(
        state,
        boiler=True,
        off_since=None,
        start_at=None,
        proof_at=None,
        start_lost=start_lost,
        gone=None,
        pump_ran=False,
    )


def _start(state: HeatState, delay_s: float | None, at: float) -> HeatState:
    """VT decided to start: the command goes out after its delay. An unknown delay counts as none
    for the start (the heat counts as available sooner) and as the longest for its proof."""
    delay = _finite(delay_s)
    if delay is not None and not 0.0 <= delay <= _DELAY_MAX_S:
        delay = None
    return replace(
        state,
        start_at=at + (delay if delay is not None else 0.0),
        proof_at=at + (delay if delay is not None else _DELAY_MAX_S) + START_PROOF_S,
    )


def _old_count(state: HeatState, at: float, start_lost: bool) -> HeatState:
    """The assumed start did not happen: the boiler is off as before, the old count goes on."""
    return replace(
        state,
        boiler=False,
        off_since=state.off_since if state.off_since is not None else at,
        start_at=None,
        proof_at=None,
        start_lost=start_lost,
    )


def _decided_off(state: HeatState, on: bool | None, at: float) -> HeatState:
    """VT decided to stop, or to stay off; ``on``: its command before that question. A stop goes
    out in the same decision."""
    if on is True:
        if state.decided is not False:
            return replace(_new_count(state, at), start_lost=False)
        since = state.off_since
        if state.boiler is False and since is not None and at < since + SAME_DECISION_S:
            return state
        # The stop was not taken: the boiler is on, and no count runs until VT says otherwise.
        return _confirmed_on(state, state.start_lost)
    if on is False and state.boiler is True and state.proof_at is not None:
        return _old_count(state, at, state.start_lost or at >= state.proof_at)
    if state.boiler is False:
        return replace(state, start_at=None, proof_at=None)
    return _new_count(state, at)


def _decided_on(state: HeatState, on: bool | None, delay_s: float | None, at: float) -> HeatState:
    """VT decided to start, or to stay on; ``on``: its command before that question."""
    if on is True:
        return _confirmed_on(state, False)
    if on is False and state.proof_at is not None and at >= state.proof_at:
        return _old_count(state, at, True)
    if state.proof_at is not None or state.start_lost:
        return state
    if on is None:
        return state if state.boiler is True else _start(state, delay_s, at)
    if state.boiler is not False:
        state = _new_count(state, at)
    return _start(state, delay_s, at)


def asked(
    state: HeatState,
    answer: object,
    thresholds: object,
    boiler_on: object,
    delay_s: float | None,
    at: float,
) -> HeatState:
    """The state after one question of VT at ``at``: the ``answer`` it got, what its ``thresholds``
    say (they decide when the answer is no bool), the command it had sent before (``boiler_on``)
    and its activation delay. Nothing decided, or no usable time: all but the pump is forgotten."""
    given = _bool(answer)
    decided = given if given is not None else _bool(thresholds)
    clock = _finite(at)
    if decided is None or clock is None:
        return forget(state)
    on = _bool(boiler_on)
    after = _decided_on(state, on, delay_s, clock) if decided else _decided_off(state, on, clock)
    return replace(after, decided=decided)


def forget(state: HeatState) -> HeatState:
    """VT does not ask: a new state that keeps only the pump's readings."""
    return HeatState(
        pump=state.pump,
        pump_stopped_at=state.pump_stopped_at,
        pump_lost_at=state.pump_lost_at,
    )


def new_pump(state: HeatState) -> HeatState:
    """Another pump, or none: its readings are forgotten, the rest stays."""
    return replace(state, pump=None, pump_stopped_at=None, pump_lost_at=None)


# --- the clock and the pump ----------------------------------------------------------------------


def _read_pump(state: HeatState, pump: Pump, now: float, overrun: float) -> HeatState:
    """The state after one reading of the pump."""
    if pump is Pump.NOT_SET:
        return new_pump(state)
    since = state.off_since
    if pump is Pump.RUNNING:
        gone = state.gone
        if (
            gone is HeatReason.MINUTES_OVER
            and state.pump_ran
            and state.pump is True
            and state.pump_lost_at is not None
            and since is not None
            and now < since + PUMP_RUN_MAX_S
        ):
            gone = None  # the minutes counted only because a running pump could not be read
        ran = since is not None and gone is None and now < since + overrun
        return replace(
            state,
            gone=gone,
            pump=True,
            pump_ran=state.pump_ran or ran,
            pump_stopped_at=None,
            pump_lost_at=None,
        )
    if pump is Pump.STOPPED:
        stopped_at = state.pump_stopped_at if state.pump_stopped_at is not None else now
        return replace(state, pump=False, pump_stopped_at=stopped_at, pump_lost_at=None)
    if state.pump_lost_at is None:
        return replace(state, pump_lost_at=now)
    return state


def _after_the_stop(
    state: HeatState, pump: Pump, now: float, since: float, overrun: float
) -> tuple[bool, HeatReason, float | None]:
    """The boiler is off and the heat has not ended yet: whether it ends now, why, and when the
    clock alone may change that (but for a start)."""
    lost = state.pump_lost_at
    if (
        pump is Pump.NOT_SET
        or not state.pump_ran
        or (lost is not None and now >= lost + PUMP_UNREADABLE_S)
    ):
        limit = since + overrun
        if now >= limit:
            return True, HeatReason.MINUTES_OVER, None
        return False, HeatReason.OVERRUN, limit
    last = since + PUMP_RUN_MAX_S
    if now >= last:
        return True, HeatReason.PUMP_TOO_LONG, None
    if lost is not None:
        return False, HeatReason.OVERRUN, min(lost + PUMP_UNREADABLE_S, last)
    if state.pump_stopped_at is not None:
        still = state.pump_stopped_at + PUMP_STOP_MIN_S
        if now >= still:
            return True, HeatReason.PUMP_STOPPED, None
        return False, HeatReason.OVERRUN, min(still, last)
    return False, HeatReason.PUMP_RUNNING, last


def _earliest(first: float | None, second: float | None) -> float | None:
    if first is None or second is None:
        return first if second is None else second
    return min(first, second)


def step(
    state: HeatState, pump: Pump, now: float | None, overrun_s: float
) -> tuple[HeatState, HeatVerdict]:
    """The state and the verdict at ``now``, with the pump's reading and the set overrun. Without a
    usable clock the state is unchanged and the verdict unknown; an unusable overrun counts as the
    longest."""
    clock = _finite(now)
    if clock is None:
        return state, HeatVerdict(None, HeatReason.NOT_KNOWN, None)
    overrun = _finite(overrun_s)
    if overrun is None or not 0.0 <= overrun <= _OVERRUN_MAX_S:
        overrun = _OVERRUN_MAX_S
    if state.start_at is not None and state.start_at <= clock:
        state = replace(state, boiler=True, start_at=None)  # only assumed: the count is kept
    state = _read_pump(state, pump, clock, overrun)
    if state.boiler is True:
        return state, HeatVerdict(False, HeatReason.BOILER_ON, None)
    since = state.off_since
    if state.boiler is None or since is None:
        return state, HeatVerdict(None, HeatReason.NOT_KNOWN, state.start_at)
    if state.gone is not None:
        return state, HeatVerdict(True, state.gone, state.start_at)
    ended, reason, due = _after_the_stop(state, pump, clock, since, overrun)
    if ended:
        state = replace(state, gone=reason)
    return state, HeatVerdict(ended, reason, _earliest(due, state.start_at))
