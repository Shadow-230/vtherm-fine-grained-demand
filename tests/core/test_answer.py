"""The answer's law (plan G §4.3 to §4.5, §5, §7.1): ``core/answer.py``, pure, nothing raises.

Three functions and one state. ``judged`` records an evaluation that could judge, ``answer_at``
says what the plugin may answer VT now (heat, no heat, or None: "the thresholds decide"), and
``ask_again`` says whether the plugin should ask VT once more because VT has not followed its
command. The tests are written from the plan's contract, not from the code.
"""

from __future__ import annotations

import math
from dataclasses import FrozenInstanceError, fields

import pytest

from custom_components.vtherm_fine_grained_demand.core.answer import (
    ANSWER_MAX_AGE_S,
    DELAY_MAX_S,
    FOLLOW_MARGIN_S,
    RECOVER_S,
    AnswerState,
    answer_at,
    ask_again,
    judged,
)

T0 = 10_000.0

# What is not a usable clock reading or interval: wrong type, NaN and infinity. (A bool is left out:
# the plan does not say how it is read.)
UNUSABLE: list[object] = [None, "x", "100", [], {}, math.nan, math.inf, -math.inf, 10**400]


def first(heat: bool = True, now: float = T0) -> AnswerState:
    """The state after the first judged evaluation ever."""
    return judged(AnswerState(), heat, now)


RUN = T0 + ANSWER_MAX_AGE_S  # where the run restarts after a gap from the first evaluation


def untrusted(heat: bool = True) -> AnswerState:
    """A state after a gap: judged at ``RUN``, run restarted there, not trusted."""
    state = judged(first(heat, T0), heat, RUN)
    assert state.trusted is False
    assert state.at == RUN
    assert state.run_since == RUN
    return state


# --- the constants and the state ---------------------------------------------------------------


def test_the_constants_are_the_plans_drafts() -> None:
    assert ANSWER_MAX_AGE_S == 120
    assert RECOVER_S == 180
    assert FOLLOW_MARGIN_S == 90
    assert DELAY_MAX_S == 600


def test_the_state_fields_and_defaults() -> None:
    assert [field.name for field in fields(AnswerState)] == ["heat", "at", "run_since", "trusted"]
    state = AnswerState()
    assert state.heat is None
    assert state.at is None
    assert state.run_since is None
    assert state.trusted is False


def test_the_state_is_frozen_and_has_slots() -> None:
    state = AnswerState()
    with pytest.raises(FrozenInstanceError):
        state.heat = True  # type: ignore[misc]
    assert not hasattr(state, "__dict__")


def test_a_new_state_answers_nothing() -> None:
    for now in (0.0, T0, 1e9):
        assert answer_at(AnswerState(), now) is None


# --- judged: the first evaluation --------------------------------------------------------------


@pytest.mark.parametrize("heat", [True, False])
def test_the_first_judged_evaluation_answers_at_once(heat: bool) -> None:
    state = judged(AnswerState(), heat, T0)
    assert state.trusted is True
    assert state.heat is heat
    assert state.at == T0
    assert answer_at(state, T0) is heat


@pytest.mark.parametrize("now", [0.0, 1.0, 1234.5, 1e9, 2.0**40 + 0.5])
def test_the_first_judged_evaluation_answers_at_any_clock_value(now: float) -> None:
    state = judged(AnswerState(), True, now)
    assert answer_at(state, now) is True
    assert answer_at(state, now + 30.0) is True


def test_judged_does_not_change_the_state_it_was_given() -> None:
    before = AnswerState()
    judged(before, True, T0)
    assert before == AnswerState()


# --- answer_at: the age of the answer ----------------------------------------------------------


@pytest.mark.parametrize("heat", [True, False])
def test_the_answer_stands_while_younger_than_the_limit(heat: bool) -> None:
    state = first(heat)
    for age in (0.0, 1.0, 30.0, 60.0, 119.0, 119.9, ANSWER_MAX_AGE_S - 1e-6):
        assert answer_at(state, T0 + age) is heat, age


@pytest.mark.parametrize("heat", [True, False])
def test_the_answer_is_none_from_the_limit_on(heat: bool) -> None:
    state = first(heat)
    for age in (120.0, 120.1, 121.0, 600.0, 3600.0, 1e7):
        assert answer_at(state, T0 + age) is None, age


def test_a_stale_answer_does_not_come_back_with_time() -> None:
    state = first(True)
    assert answer_at(state, T0 + 119.0) is True
    assert answer_at(state, T0 + 120.0) is None
    assert answer_at(state, T0 + 119.0) is True  # a clock reading is a function, not a latch


def test_an_answer_from_the_future_is_none() -> None:
    """A clock that went back: the answer was given "later" than now, so it is not to be trusted."""
    state = first(True)
    for now in (T0 - 0.001, T0 - 1.0, T0 - 3600.0, 0.0, -5.0):
        assert answer_at(state, now) is None, now


@pytest.mark.parametrize("now", UNUSABLE)
def test_an_unusable_now_never_gives_an_answer(now: object) -> None:
    assert answer_at(first(True), now) is None
    assert answer_at(first(False), now) is None
    assert answer_at(AnswerState(), now) is None


def test_a_not_trusted_state_answers_none_whatever_it_holds() -> None:
    state = untrusted(heat=True)
    assert state.heat is True
    for now in (RUN, RUN + 1.0, RUN + 100.0, RUN + 179.0):
        assert answer_at(state, now) is None


# --- judged: a run without a gap keeps the trust -----------------------------------------------


def test_a_gap_of_119_seconds_keeps_the_trust() -> None:
    state = judged(first(True), False, T0 + 119.0)
    assert state.trusted is True
    assert state.heat is False
    assert state.at == T0 + 119.0
    assert answer_at(state, T0 + 119.0) is False


def test_a_gap_just_below_the_limit_keeps_the_trust() -> None:
    state = judged(first(True), True, T0 + ANSWER_MAX_AGE_S - 1e-6)
    assert state.trusted is True


def test_a_gap_of_120_seconds_takes_the_trust_away() -> None:
    state = judged(first(True), True, T0 + 120.0)
    assert state.trusted is False
    assert state.run_since == T0 + 120.0
    assert state.at == T0 + 120.0
    assert answer_at(state, T0 + 120.0) is None


@pytest.mark.parametrize("gap", [120.0, 121.0, 300.0, 3600.0, 86400.0])
def test_any_longer_gap_takes_the_trust_away_even_for_a_state_that_had_it(gap: float) -> None:
    state = judged(first(False), False, T0 + gap)
    assert state.trusted is False
    assert state.run_since == T0 + gap
    assert answer_at(state, T0 + gap) is None


def test_the_clock_going_back_takes_the_trust_away() -> None:
    state = judged(first(True), True, T0 - 1.0)
    assert state.trusted is False
    assert state.run_since == T0 - 1.0
    assert answer_at(state, T0 - 1.0) is None


def test_a_judged_evaluation_replaces_the_answer_and_its_time() -> None:
    state = first(True)
    state = judged(state, False, T0 + 30.0)
    assert (state.heat, state.at, state.trusted) == (False, T0 + 30.0, True)
    state = judged(state, True, T0 + 60.0)
    assert (state.heat, state.at, state.trusted) == (True, T0 + 60.0, True)
    assert answer_at(state, T0 + 60.0) is True


def test_a_judged_evaluation_every_second_tick_for_an_hour_never_gives_none() -> None:
    """Ticks every 30 s, one in two judged: the age of the answer stays under 60 s."""
    state = AnswerState()
    for tick in range(0, 121):
        now = T0 + 30.0 * tick
        if tick % 2 == 0:
            state = judged(state, tick % 4 == 0, now)
        assert answer_at(state, now) is not None, tick
    assert state.trusted is True


def test_a_judged_evaluation_every_third_tick_for_an_hour_never_gives_none() -> None:
    """One in three: 90 s between them, still under the limit."""
    state = AnswerState()
    for tick in range(0, 121):
        now = T0 + 30.0 * tick
        if tick % 3 == 0:
            state = judged(state, True, now)
        assert answer_at(state, now) is True, tick


def test_a_judged_evaluation_every_fourth_tick_is_a_gap_every_time() -> None:
    """One in four: 120 s between them is the limit itself: never trusted again after the first."""
    state = AnswerState()
    answers: list[bool | None] = []
    for tick in range(0, 121):
        now = T0 + 30.0 * tick
        if tick % 4 == 0:
            state = judged(state, True, now)
        answers.append(answer_at(state, now))
    assert answers[0:4] == [True, True, True, True]
    assert all(answer is None for answer in answers[4:])


# --- judged: the recovery ----------------------------------------------------------------------


def run_until(
    state: AnswerState, until: float, step: float = 30.0, heat: bool = True
) -> AnswerState:
    """Judge every ``step`` seconds from the state's last evaluation, the last one at ``until``
    (a clock reading). No gap of the limit anywhere."""
    assert state.at is not None
    now = state.at
    while now + step < until:
        now += step
        state = judged(state, heat, now)
    return judged(state, heat, until)


def test_after_a_gap_the_plugin_answers_again_at_180_seconds_not_before() -> None:
    """Judged every second: trusted exactly when 180 s of the run have passed."""
    state = untrusted()
    for second in range(1, 241):
        state = judged(state, True, RUN + float(second))
        assert state.trusted is (second >= RECOVER_S), second
        expected = True if second >= RECOVER_S else None
        assert answer_at(state, RUN + float(second)) is expected, second


def test_after_a_gap_179_seconds_are_not_enough() -> None:
    state = run_until(untrusted(), RUN + 179.0)
    assert state.trusted is False
    assert state.run_since == RUN
    assert answer_at(state, RUN + 179.0) is None


def test_after_a_gap_180_seconds_are_enough() -> None:
    state = run_until(untrusted(), RUN + 180.0)
    assert state.trusted is True
    assert answer_at(state, RUN + 180.0) is True


def test_the_recovery_is_measured_from_the_start_of_the_run_not_from_the_last_evaluation() -> None:
    state = run_until(untrusted(), RUN + 100.0)
    assert state.run_since == RUN
    assert state.trusted is False
    state = judged(state, True, RUN + 179.0)  # 79 s after the last, 179 into the run
    assert state.trusted is False
    state = judged(state, True, RUN + 180.0)
    assert state.trusted is True


def test_a_gap_during_the_recovery_restarts_it() -> None:
    state = run_until(untrusted(), RUN + 100.0)
    again = RUN + 100.0 + ANSWER_MAX_AGE_S
    state = judged(state, True, again)  # a gap
    assert state.trusted is False
    assert state.run_since == again
    # 180 s since the first run's start would have been enough; it is not, the run restarted
    state = run_until(state, RUN + 300.0)
    assert state.trusted is False
    assert state.run_since == again
    state = run_until(state, again + RECOVER_S)
    assert state.trusted is True


def test_a_clock_going_back_during_the_recovery_restarts_it() -> None:
    state = run_until(untrusted(), RUN + 100.0)
    back = RUN + 50.0
    state = judged(state, True, back)  # before the last one
    assert state.trusted is False
    assert state.run_since == back
    state = run_until(state, back + 179.0)
    assert state.trusted is False
    state = judged(state, True, back + 180.0)
    assert state.trusted is True


def test_a_trusted_state_stays_trusted_through_a_long_run() -> None:
    state = first(True)
    for step in range(1, 241):
        state = judged(state, step % 2 == 0, T0 + 30.0 * step)
        assert state.trusted is True
        assert answer_at(state, T0 + 30.0 * step) is (step % 2 == 0)


def test_after_a_gap_the_recovered_state_answers_with_the_latest_judged_heat() -> None:
    state = run_until(untrusted(heat=False), RUN + RECOVER_S, heat=False)
    assert state.trusted is True
    state = judged(state, True, RUN + RECOVER_S + 30.0)
    assert answer_at(state, RUN + RECOVER_S + 30.0) is True


def test_a_gap_after_the_recovery_takes_the_trust_away_again() -> None:
    state = run_until(untrusted(), RUN + RECOVER_S)
    assert state.trusted is True
    again = RUN + RECOVER_S + ANSWER_MAX_AGE_S
    state = judged(state, True, again)
    assert state.trusted is False
    assert state.run_since == again
    assert answer_at(state, again) is None


# --- judged: an unusable clock -----------------------------------------------------------------


@pytest.mark.parametrize("now", UNUSABLE)
def test_an_unusable_now_leaves_the_state_unchanged(now: object) -> None:
    for state in (AnswerState(), first(True), untrusted()):
        assert judged(state, True, now) == state
        assert judged(state, False, now) == state


@pytest.mark.parametrize("now", UNUSABLE)
def test_an_unusable_now_does_not_make_the_first_evaluation_trusted(now: object) -> None:
    state = judged(AnswerState(), True, now)
    assert state.trusted is False
    assert answer_at(state, T0) is None


def test_an_unusable_clock_in_the_middle_of_a_run_does_not_break_it() -> None:
    state = first(True)
    state = judged(state, True, math.nan)
    state = judged(state, False, T0 + 60.0)
    assert state.trusted is True
    assert answer_at(state, T0 + 60.0) is False


def test_nothing_raises_for_any_input() -> None:
    for now in [*UNUSABLE, 0, 1, -1, 1.5, 0.0]:
        for state in (AnswerState(), first(True), untrusted()):
            judged(state, True, now)
            answer_at(state, now)


# --- ask_again: VT has not followed ------------------------------------------------------------

SINCE = 5_000.0


def asks(command: object, boiler_on: object, waited: float, delay: object = 0.0) -> bool:
    return ask_again(command, boiler_on, SINCE, delay, SINCE + waited)


def test_off_asks_again_after_the_margin_while_the_boiler_is_on() -> None:
    assert asks(False, True, FOLLOW_MARGIN_S - 1.0) is False
    assert asks(False, True, FOLLOW_MARGIN_S - 1e-6) is False
    assert asks(False, True, FOLLOW_MARGIN_S) is True
    assert asks(False, True, FOLLOW_MARGIN_S + 1.0) is True
    assert asks(False, True, 3600.0) is True


def test_off_ignores_the_delay() -> None:
    """The delay is VT's wait before switching ON; an "off" is not held by it."""
    for delay in (0.0, 60.0, 600.0, None, math.nan, "60", -1.0, 601.0):
        assert asks(False, True, FOLLOW_MARGIN_S, delay) is True, delay
        assert asks(False, True, FOLLOW_MARGIN_S - 1.0, delay) is False, delay


def test_heat_waits_for_the_margin_plus_the_delay() -> None:
    for delay in (0.0, 30.0, 60.0, 300.0, 600.0):
        limit = FOLLOW_MARGIN_S + delay
        assert asks(True, False, limit - 1.0, delay) is False, delay
        assert asks(True, False, limit - 1e-6, delay) is False, delay
        assert asks(True, False, limit, delay) is True, delay
        assert asks(True, False, limit + 1.0, delay) is True, delay


def test_heat_without_a_delay_waits_for_the_margin_alone() -> None:
    assert asks(True, False, FOLLOW_MARGIN_S - 1.0, 0) is False
    assert asks(True, False, FOLLOW_MARGIN_S, 0) is True


def test_heat_takes_a_whole_number_delay_too() -> None:
    assert asks(True, False, FOLLOW_MARGIN_S + 60 - 1, 60) is False
    assert asks(True, False, FOLLOW_MARGIN_S + 60, 60) is True


@pytest.mark.parametrize(
    "delay", [None, math.nan, "60", -1.0, -0.001, 601.0, 600.001, math.inf, -math.inf, [], 10**400]
)
def test_heat_with_a_delay_that_cannot_be_read_waits_for_the_longest(delay: object) -> None:
    limit = FOLLOW_MARGIN_S + DELAY_MAX_S
    assert asks(True, False, limit - 1.0, delay) is False
    assert asks(True, False, limit, delay) is True
    assert asks(True, False, limit + 100.0, delay) is True


def test_a_delay_at_the_ends_of_its_range_is_read_as_it_is() -> None:
    assert asks(True, False, FOLLOW_MARGIN_S, 0.0) is True
    assert asks(True, False, FOLLOW_MARGIN_S + DELAY_MAX_S, 600.0) is True
    assert asks(True, False, FOLLOW_MARGIN_S + DELAY_MAX_S - 1.0, 600.0) is False


def test_a_command_that_is_followed_never_asks_again() -> None:
    for waited in (0.0, FOLLOW_MARGIN_S, 1e5):
        assert asks(True, True, waited) is False
        assert asks(False, False, waited) is False


@pytest.mark.parametrize("boiler_on", [None, "on", "off", 1, 0, "unknown", math.nan, []])
def test_a_boiler_state_that_is_not_the_command_object_counts_as_different(
    boiler_on: object,
) -> None:
    """None is the plan's own case (VT's state not known): different, so ask again. The others are
    mixed-up input; "is not that object" is the plan's rule."""
    assert asks(False, boiler_on, FOLLOW_MARGIN_S) is True
    assert asks(True, boiler_on, FOLLOW_MARGIN_S + DELAY_MAX_S) is True
    assert asks(False, boiler_on, FOLLOW_MARGIN_S - 1.0) is False


@pytest.mark.parametrize(
    "command", [None, 1, 0, 1.0, 0.0, "on", "off", "heat", "True", [], math.nan]
)
def test_a_command_that_is_not_true_or_false_never_asks(command: object) -> None:
    for boiler_on in (None, True, False, 1, 0):
        for waited in (0.0, FOLLOW_MARGIN_S, 1e5):
            assert asks(command, boiler_on, waited) is False, (command, boiler_on, waited)


def test_one_instead_of_true_does_not_ask() -> None:
    assert asks(1, False, 1e5) is False
    assert asks(0, True, 1e5) is False


@pytest.mark.parametrize("since", UNUSABLE)
def test_an_unusable_since_never_asks(since: object) -> None:
    assert ask_again(False, True, since, 0.0, SINCE) is False
    assert ask_again(True, False, since, 0.0, SINCE + 1e6) is False


@pytest.mark.parametrize("now", UNUSABLE)
def test_an_unusable_now_never_asks(now: object) -> None:
    assert ask_again(False, True, SINCE, 0.0, now) is False
    assert ask_again(True, False, SINCE, 0.0, now) is False


def test_a_clock_going_back_never_asks() -> None:
    assert ask_again(False, True, SINCE, 0.0, SINCE - 1.0) is False
    assert ask_again(True, False, SINCE, 0.0, SINCE - 1e6) is False
    assert ask_again(False, True, SINCE, 0.0, SINCE) is False


def test_ask_again_returns_a_real_bool() -> None:
    results = [
        ask_again(False, True, SINCE, 0.0, SINCE + 1e5),
        ask_again(True, False, SINCE, "x", SINCE),
        ask_again(None, None, None, None, None),
        ask_again(True, True, SINCE, 0.0, SINCE + 1e5),
    ]
    assert results == [True, False, False, False]
    assert all(type(result) is bool for result in results)


def test_ask_again_nothing_raises_for_any_input() -> None:
    values: list[object] = [None, True, False, 0, 1, "x", math.nan, math.inf, -1.0, 100.0, [], {}]
    for command in values:
        for boiler_on in values:
            for since in values:
                for delay in values:
                    for now in values:
                        assert type(ask_again(command, boiler_on, since, delay, now)) is bool
