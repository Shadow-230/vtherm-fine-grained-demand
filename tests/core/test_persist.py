"""The holds behind a repair: raised only after its condition has held, cleared only after it has
been false, an unknown condition pausing a spell.

Written from plan-0.1 item E3 (§6.7, §8.6, E3-36), not from the code. Pure. A condition that is
neither True nor False (VT not readable, say) changes nothing: it neither raises nor clears, and
the time it lasts counts toward neither. Wrong holds and wrong times change nothing at all.
"""

from __future__ import annotations

import dataclasses
import math
import random
from typing import Any

import pytest

from custom_components.vtherm_fine_grained_demand.core.persist import (
    Hold,
    HoldState,
    hold_errors,
    step_hold,
)

T0 = 1_000_000.0
HOLD = Hold(raise_s=600.0, clear_s=300.0)
UNKNOWNS = [None, 1, 0, "true", "false", "", 1.0, [], object()]


def unknown_id(value: object) -> str:
    return "object" if type(value) is object else repr(value)


def finite_number(value: object) -> bool:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return False
    try:
        return math.isfinite(float(value))
    except OverflowError:
        return False


def run(
    steps: list[tuple[float, object]], hold: Hold = HOLD, state: HoldState | None = None
) -> list[HoldState]:
    """Step through (time offset from T0, condition) pairs; the state after each."""
    current = state if state is not None else HoldState()
    states: list[HoldState] = []
    for offset, condition in steps:
        current = step_hold(current, condition, T0 + offset, hold)
        states.append(current)
    return states


# --- the shapes -----------------------------------------------------------------------------------


def test_a_new_hold_state_is_not_raised_and_has_seen_nothing() -> None:
    state = HoldState()
    assert state.raised is False
    assert state.pending_s == 0.0
    assert state.last is None


def test_the_hold_and_its_state_are_frozen() -> None:
    with pytest.raises(dataclasses.FrozenInstanceError):
        HOLD.raise_s = 1.0  # type: ignore[misc]
    with pytest.raises(dataclasses.FrozenInstanceError):
        HoldState().raised = True  # type: ignore[misc]


def test_the_hold_names_its_two_times() -> None:
    hold = Hold(raise_s=5.0, clear_s=7.0)
    assert (hold.raise_s, hold.clear_s) == (5.0, 7.0)


# --- raising --------------------------------------------------------------------------------------


def test_a_condition_raises_after_exactly_the_raise_time_not_one_second_earlier() -> None:
    first, almost, exactly = run([(0, True), (599, True), (600, True)])
    assert first.raised is False
    assert almost.raised is False
    assert exactly.raised is True


def test_the_first_known_observation_adds_nothing_and_starts_the_spell() -> None:
    state = step_hold(HoldState(), True, T0, HOLD)
    assert state.raised is False
    assert state.pending_s == 0.0
    assert state.last == T0


def test_the_pending_time_grows_by_the_interval_between_known_observations() -> None:
    first, second, third = run([(0, True), (100, True), (250, True)])
    assert (first.pending_s, second.pending_s, third.pending_s) == (0.0, 100.0, 250.0)
    assert third.last == T0 + 250.0
    assert third.raised is False


def test_a_raise_resets_the_spell() -> None:
    raised = run([(0, True), (600, True)])[-1]
    assert raised == HoldState(raised=True, pending_s=0.0, last=None)


def test_a_false_within_the_raise_spell_restarts_it() -> None:
    states = run([(0, True), (500, True), (510, False), (520, True), (1100, True), (1120, True)])
    assert states[2] == HoldState(raised=False, pending_s=0.0, last=None)
    assert states[3].pending_s == 0.0  # a new spell
    assert states[4].pending_s == 580.0
    assert states[4].raised is False  # 500 s of the first spell do not count
    assert states[5].raised is True  # 600 s since the new spell's first observation


def test_a_true_observation_while_raised_changes_nothing() -> None:
    state = HoldState(raised=True, pending_s=42.0, last=T0 - 5.0)
    after = step_hold(state, True, T0, HOLD)
    assert after == HoldState(raised=True, pending_s=0.0, last=None)


# --- clearing -------------------------------------------------------------------------------------


def test_a_raised_condition_clears_after_exactly_the_clear_time() -> None:
    start = HoldState(raised=True)
    first, almost, exactly = run([(0, False), (299, False), (300, False)], state=start)
    assert first.raised is True
    assert almost.raised is True
    assert exactly == HoldState(raised=False, pending_s=0.0, last=None)


def test_a_true_within_the_clear_spell_restarts_it() -> None:
    start = HoldState(raised=True)
    states = run([(0, False), (250, False), (260, True), (270, False), (570, False)], state=start)
    assert states[2] == HoldState(raised=True, pending_s=0.0, last=None)
    assert states[3].pending_s == 0.0
    assert states[4].raised is False  # 300 s since the new spell, not since the first


def test_the_raise_and_the_clear_times_are_each_its_own() -> None:
    hold = Hold(raise_s=100.0, clear_s=1000.0)
    raised = run([(0, True), (100, True)], hold)[-1]
    assert raised.raised is True
    still = run([(200, False), (1100, False)], hold, state=raised)
    assert still[0].raised is True
    assert still[1].raised is True  # 900 s of false: not yet 1000 s
    assert step_hold(still[1], False, T0 + 1200.0, hold).raised is False


def test_a_false_while_not_raised_changes_nothing() -> None:
    state = step_hold(HoldState(), False, T0, HOLD)
    assert state == HoldState(raised=False, pending_s=0.0, last=None)


# --- zero times -----------------------------------------------------------------------------------


def test_a_zero_raise_time_raises_on_the_first_observation() -> None:
    assert step_hold(HoldState(), True, T0, Hold(0.0, 100.0)).raised is True


def test_a_zero_clear_time_clears_on_the_first_observation() -> None:
    assert step_hold(HoldState(raised=True), False, T0, Hold(100.0, 0.0)).raised is False


def test_zero_times_both_ways_follow_the_condition_at_once() -> None:
    hold = Hold(0.0, 0.0)
    states = run([(0, True), (1, False), (2, True), (3, False)], hold)
    assert [state.raised for state in states] == [True, False, True, False]


# --- an unknown condition pauses ------------------------------------------------------------------


@pytest.mark.parametrize("unknown", UNKNOWNS, ids=unknown_id)
def test_an_unknown_keeps_the_raised_flag_and_the_pending_time_and_forgets_the_last(
    unknown: Any,
) -> None:
    pending = HoldState(raised=False, pending_s=120.0, last=T0 - 10.0)
    assert step_hold(pending, unknown, T0, HOLD) == HoldState(False, 120.0, None)
    raised = HoldState(raised=True, pending_s=30.0, last=T0 - 10.0)
    assert step_hold(raised, unknown, T0, HOLD) == HoldState(True, 30.0, None)


@pytest.mark.parametrize("unknown", UNKNOWNS, ids=unknown_id)
def test_a_pending_spell_is_paused_by_the_unknown_time_neither_counted_nor_reset(
    unknown: Any,
) -> None:
    """True for 10 minutes, unknown for half an hour, true again: raised only after 10 more
    minutes of known true (the raise time here is 20 minutes)."""
    hold = Hold(raise_s=1200.0, clear_s=300.0)
    states = run(
        [
            (0, True),
            (600, True),  # 10 minutes known
            (700, unknown),
            (2500, unknown),  # half an hour (and more) unknown
            (2500 + 1, True),  # the first known again: adds nothing
            (2500 + 1 + 599, True),  # 599 s more: 1199 s known in all
            (2500 + 1 + 600, True),  # 600 s more: 1200 s
        ],
        hold,
    )
    assert states[1].pending_s == 600.0
    assert states[2].pending_s == 600.0  # kept
    assert states[3].pending_s == 600.0  # still kept, not growing
    assert states[4].pending_s == 600.0  # nothing for the unknown stretch
    assert states[5].raised is False
    assert states[5].pending_s == 1199.0
    assert states[6].raised is True


def test_the_time_between_an_unknown_and_the_next_known_observation_is_not_counted() -> None:
    states = run([(0, True), (100, True), (101, None), (5000, True), (5001, True)], HOLD)
    assert states[3].pending_s == 100.0
    assert states[4].pending_s == 101.0


@pytest.mark.parametrize("unknown", UNKNOWNS, ids=unknown_id)
def test_a_raised_issue_is_kept_through_any_unknown_for_ever(unknown: Any) -> None:
    states = run([(offset, unknown) for offset in range(0, 100_000, 5_000)], state=HoldState(True))
    assert all(state.raised is True for state in states)
    assert all(state.pending_s == 0.0 for state in states)


def test_an_unknown_in_the_clear_spell_pauses_it_too() -> None:
    hold = Hold(600.0, 300.0)
    states = run(
        [(0, False), (200, False), (300, None), (9000, None), (9001, False), (9100, False)],
        hold,
        state=HoldState(raised=True),
    )
    assert states[1].pending_s == 200.0
    assert states[3].pending_s == 200.0
    assert states[3].raised is True
    assert states[4].pending_s == 200.0
    assert states[5].pending_s == 299.0
    assert states[5].raised is True  # 299 s of known false; one more second clears
    assert step_hold(states[5], False, T0 + 9101.0, hold).raised is False


def test_unknown_on_a_fresh_state_leaves_it_fresh() -> None:
    assert step_hold(HoldState(), None, T0, HOLD) == HoldState()


# --- a clock going back ---------------------------------------------------------------------------


def test_a_clock_gone_back_adds_nothing_to_the_pending_time() -> None:
    states = run([(0, True), (100, True), (50, True), (60, True)])
    assert states[1].pending_s == 100.0
    assert states[2].pending_s == 100.0  # nothing added for the jump back
    assert states[2].last == T0 + 50.0  # the new reference
    assert states[3].pending_s == 110.0


def test_a_clock_gone_back_does_not_raise_early_or_late() -> None:
    """After a jump back of an hour, the spell needs only what it has not yet had."""
    states = run([(0, True), (500, True), (-3100, True), (-3000, True), (-2900, True)])
    assert states[2].raised is False
    assert states[2].pending_s == 500.0  # nothing added, nothing lost
    assert states[3].raised is True  # 500 + 100 after the jump back reach the raise time


def test_an_equal_time_adds_nothing() -> None:
    _, second = run([(0, True), (0, True)])
    assert second.pending_s == 0.0
    assert second.raised is False


# --- wrong times ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "now",
    [math.nan, math.inf, -math.inf, True, False, "1000000", None, [], 10**400, -(10**400)],
    ids=repr,
)
@pytest.mark.parametrize("condition", [True, False, None])
def test_a_time_that_is_not_a_finite_number_returns_the_state_unchanged(
    now: Any, condition: Any
) -> None:
    for state in (
        HoldState(),
        HoldState(raised=True, pending_s=5.0, last=T0 - 1.0),
        HoldState(raised=False, pending_s=250.0, last=T0 - 1.0),
    ):
        assert step_hold(state, condition, now, HOLD) is state


def test_an_integer_time_is_a_time() -> None:
    state = step_hold(HoldState(), True, 1_000_000, HOLD)
    assert state.last == 1_000_000.0


def test_a_wrong_time_never_raises_or_ends_a_spell() -> None:
    spell = run([(0, True), (300, True)])[-1]
    after = step_hold(spell, True, math.nan, HOLD)
    assert after is spell
    resumed = step_hold(after, True, T0 + 600.0, HOLD)
    assert resumed.raised is True


# --- wrong holds ----------------------------------------------------------------------------------


def test_a_valid_hold_has_no_errors() -> None:
    assert hold_errors(Hold(0.0, 0.0)) == []
    assert hold_errors(Hold(900.0, 300.0)) == []
    assert hold_errors(Hold(1, 2)) == []  # whole numbers are numbers


@pytest.mark.parametrize("bad", [-1.0, -0.001, math.nan, math.inf, -math.inf, True, False, "5"])
def test_a_wrong_raise_time_is_named(bad: Any) -> None:
    errors = hold_errors(Hold(bad, 300.0))
    assert errors
    assert any("raise_s" in error for error in errors)
    assert not any("clear_s" in error for error in errors)


@pytest.mark.parametrize("bad", [-1.0, -0.001, math.nan, math.inf, -math.inf, True, False, "5"])
def test_a_wrong_clear_time_is_named(bad: Any) -> None:
    errors = hold_errors(Hold(600.0, bad))
    assert errors
    assert any("clear_s" in error for error in errors)
    assert not any("raise_s" in error for error in errors)


def test_an_integer_too_large_for_a_float_is_named() -> None:
    errors = hold_errors(Hold(10**400, 10**400))
    assert any("raise_s" in error for error in errors)
    assert any("clear_s" in error for error in errors)


def test_both_wrong_are_both_named() -> None:
    errors = hold_errors(Hold(-1.0, math.nan))
    assert any("raise_s" in error for error in errors)
    assert any("clear_s" in error for error in errors)


@pytest.mark.parametrize(
    "hold",
    [
        Hold(-1.0, 300.0),
        Hold(600.0, -1.0),
        Hold(math.nan, 300.0),
        Hold(600.0, math.inf),
        Hold(True, 300.0),  # type: ignore[arg-type]
        Hold(600.0, False),  # type: ignore[arg-type]
        Hold("1", 2.0),  # type: ignore[arg-type]
    ],
    ids=["neg-raise", "neg-clear", "nan-raise", "inf-clear", "bool-raise", "bool-clear", "text"],
)
@pytest.mark.parametrize("condition", [True, False, None])
def test_a_wrong_hold_returns_the_state_unchanged_and_decides_nothing(
    hold: Hold, condition: Any
) -> None:
    for state in (HoldState(), HoldState(True, 3.0, T0 - 1.0), HoldState(False, 80.0, T0 - 1.0)):
        assert step_hold(state, condition, T0, hold) is state


def test_a_wrong_hold_never_raises_an_issue_even_with_a_zero_other_side() -> None:
    state = HoldState()
    assert step_hold(state, True, T0, Hold(0.0, math.nan)) is state
    assert step_hold(state, True, T0, Hold(math.nan, 0.0)) is state


# --- properties -----------------------------------------------------------------------------------


@pytest.mark.parametrize("seed", range(40))
def test_over_random_sequences_the_flag_never_flaps_faster_than_the_holds(seed: int) -> None:
    """Property: with known and unknown conditions at increasing times, two changes of the
    raised flag are never less than ``min(raise_s, clear_s)`` apart, and the state stays valid."""
    rng = random.Random(seed)
    hold = Hold(
        raise_s=rng.choice([30.0, 60.0, 90.0, 600.0]), clear_s=rng.choice([30.0, 45.0, 300.0])
    )
    window = min(hold.raise_s, hold.clear_s)
    state = HoldState()
    now = T0
    last_change: float | None = None
    for _ in range(600):
        now += rng.choice([1.0, 5.0, 10.0, 30.0, 30.0, 60.0])
        roll = rng.random()
        condition: Any = True if roll < 0.45 else False if roll < 0.9 else rng.choice(UNKNOWNS)
        after = step_hold(state, condition, now, hold)
        assert isinstance(after.raised, bool)
        assert math.isfinite(after.pending_s)
        assert after.pending_s >= 0.0
        assert after.last is None or after.last == now
        if after.raised != state.raised:
            assert condition is after.raised  # only a known condition changes it, to itself
            if last_change is not None:
                assert now - last_change >= window
            last_change = now
        state = after


@pytest.mark.parametrize("seed", range(20))
def test_over_random_sequences_with_wrong_times_and_a_clock_going_back_the_state_stays_valid(
    seed: int,
) -> None:
    rng = random.Random(500 + seed)
    state = HoldState()
    now = T0
    for _ in range(400):
        roll = rng.random()
        if roll < 0.1:
            moment: Any = rng.choice([math.nan, math.inf, True, "x", None, 10**400])
        elif roll < 0.3:
            now -= rng.choice([1.0, 30.0, 3600.0])
            moment = now
        else:
            now += rng.choice([1.0, 30.0, 600.0])
            moment = now
        condition: Any = rng.choice([True, False, None, 1, "x"])
        after = step_hold(state, condition, moment, HOLD)
        assert isinstance(after, HoldState)
        assert math.isfinite(after.pending_s)
        assert after.pending_s >= 0.0
        assert after.last is None or math.isfinite(after.last)
        if not finite_number(moment):
            assert after is state
        state = after


def test_a_known_condition_equal_to_the_flag_always_ends_the_spell() -> None:
    for raised in (True, False):
        state = HoldState(raised=raised, pending_s=77.0, last=T0 - 1.0)
        assert step_hold(state, raised, T0, HOLD) == HoldState(raised, 0.0, None)


def test_the_module_docstring_names_what_it_decides() -> None:
    from custom_components.vtherm_fine_grained_demand.core import persist

    assert (persist.__doc__ or "").strip()


# --- a gap in the observations (E3b: the machine slept, the clock jumped) -------------------------
#
# Two observations further apart than ``GAP_S`` (900 s) say nothing about the time between them
# (the machine was suspended, the clock was set, the plugin did not run): the gap neither advances
# a pending spell nor resets it, and the time base moves on to the later observation. At or under
# ``GAP_S`` the time counts as before. The gap is the same for a raise and for a clear spell.

GAP = 900.0


def test_the_gap_is_900_seconds() -> None:
    from custom_components.vtherm_fine_grained_demand.core import persist

    assert persist.GAP_S == GAP


def test_a_gap_over_the_limit_neither_advances_nor_resets_a_pending_raise() -> None:
    hold = Hold(raise_s=1000.0, clear_s=300.0)
    states = run([(0, True), (500, True), (500 + GAP + 1, True)], hold)
    after = states[2]
    assert after.pending_s == 500.0  # not advanced, not reset
    assert after.raised is False
    assert after.last == T0 + 500.0 + GAP + 1  # the time base moved on


def test_a_gap_of_hours_never_raises_a_pending_condition() -> None:
    """The old reading would add four hours to a 500 s spell and raise it."""
    hold = Hold(raise_s=1000.0, clear_s=300.0)
    states = run([(0, True), (500, True), (500 + 4 * 3600, True)], hold)
    assert states[2].raised is False
    assert states[2].pending_s == 500.0


def test_a_spell_goes_on_after_a_gap_with_the_time_it_had() -> None:
    hold = Hold(raise_s=1000.0, clear_s=300.0)
    jump = 500 + 3 * 3600
    states = run(
        [(0, True), (500, True), (jump, True), (jump + 499, True), (jump + 500, True)], hold
    )
    assert states[3].pending_s == 999.0
    assert states[3].raised is False
    assert states[4].raised is True  # 500 s before the gap, 500 s after it


def test_a_gap_over_the_limit_neither_advances_nor_resets_a_pending_clear() -> None:
    hold = Hold(raise_s=600.0, clear_s=1000.0)
    states = run(
        [(0, False), (400, False), (400 + 5 * 3600, False), (400 + 5 * 3600 + 599, False)],
        hold,
        state=HoldState(raised=True),
    )
    assert states[1].pending_s == 400.0
    assert states[2].pending_s == 400.0
    assert states[2].raised is True
    assert states[2].last == T0 + 400.0 + 5 * 3600
    assert states[3].pending_s == 999.0
    assert states[3].raised is True
    cleared = step_hold(states[3], False, T0 + 400.0 + 5 * 3600 + 600.0, hold)
    assert cleared.raised is False


@pytest.mark.parametrize("interval", [GAP - 1.0, GAP - 0.001, GAP], ids=repr)
def test_an_interval_just_under_or_at_the_limit_counts_as_before(interval: float) -> None:
    hold = Hold(raise_s=2000.0, clear_s=300.0)
    first, second = run([(0, True), (interval, True)], hold)
    assert first.pending_s == 0.0
    assert second.pending_s == pytest.approx(interval)
    assert second.raised is False


@pytest.mark.parametrize("interval", [GAP + 0.001, GAP + 1.0, 2 * GAP, 86400.0], ids=repr)
def test_an_interval_over_the_limit_adds_nothing(interval: float) -> None:
    hold = Hold(raise_s=2000.0, clear_s=300.0)
    first, second = run([(0, True), (interval, True)], hold)
    assert second.pending_s == first.pending_s == 0.0
    assert second.last == T0 + interval
    assert second.raised is False


def test_an_interval_at_the_limit_can_still_raise() -> None:
    hold = Hold(raise_s=GAP, clear_s=300.0)
    assert run([(0, True), (GAP, True)], hold)[1].raised is True


def test_a_gap_cannot_raise_what_only_the_gap_would_have_raised() -> None:
    hold = Hold(raise_s=GAP, clear_s=300.0)
    assert run([(0, True), (GAP + 1, True)], hold)[1].raised is False


def test_a_known_opposite_after_a_gap_still_ends_the_spell() -> None:
    hold = Hold(raise_s=1000.0, clear_s=300.0)
    pending = run([(0, True), (500, True)], hold)[-1]
    ended = step_hold(pending, False, T0 + 500.0 + 3 * 3600, hold)
    assert ended == HoldState(raised=False, pending_s=0.0, last=None)


def test_zero_times_act_at_once_whatever_the_gap() -> None:
    hold = Hold(0.0, 0.0)
    states = run([(0, True), (10 * 3600, False), (20 * 3600, True)], hold)
    assert [state.raised for state in states] == [True, False, True]


def test_the_first_observation_after_an_unknown_is_not_a_gap_but_a_start() -> None:
    hold = Hold(raise_s=1000.0, clear_s=300.0)
    states = run([(0, True), (500, True), (600, None), (600 + 3 * 3600, True)], hold)
    assert states[3].pending_s == 500.0
    assert states[3].last == T0 + 600.0 + 3 * 3600


def test_a_clock_gone_back_is_still_nothing_added_with_the_gap_rule() -> None:
    states = run([(0, True), (500, True), (500 - 3 * 3600, True), (500 - 3 * 3600 + 100, True)])
    assert states[2].pending_s == 500.0
    assert states[2].last == T0 + 500.0 - 3 * 3600
    assert states[3].raised is True  # 500 s before the jump back + 100 s after it reach HOLD's 600


@pytest.mark.parametrize("seed", range(20))
def test_over_random_sequences_with_gaps_a_gap_never_adds_time_and_never_resets(
    seed: int,
) -> None:
    """Property: whatever the intervals, one step adds at most the interval when it is within
    the gap, nothing when it is over; a known condition equal to the flag is the only thing that
    resets; the flag changes only after the hold's own time of counted observations."""
    rng = random.Random(900 + seed)
    hold = Hold(raise_s=rng.choice([300.0, 1200.0]), clear_s=rng.choice([300.0, 1200.0]))
    state = HoldState()
    now = T0
    for _ in range(300):
        now += rng.choice([10.0, 300.0, GAP, GAP + 1.0, 4 * 3600.0])
        condition = rng.choice([True, False, None])
        after = step_hold(state, condition, now, hold)
        if condition is not None and condition is not state.raised and after.raised is state.raised:
            interval = now - state.last if state.last is not None else 0.0
            added = after.pending_s - state.pending_s
            assert added == (interval if 0.0 < interval <= GAP else 0.0)
            assert after.pending_s >= state.pending_s  # never reset by a gap
        if after.raised != state.raised:
            assert condition is after.raised
        state = after
