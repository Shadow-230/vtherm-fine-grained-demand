"""The comparison of the plugin's answer with VT's boiler: the agreement and the minutes counted
for each difference.

Written from plan-0.1 item E3 (§6.1, §8.1, E3-24, E3-30), not from the code. Pure.
What is counted: every interval between two observations, as the kind found at its start (a
gap over ``GAP_S`` and a clock gone back are not counted); a spell is a run of one kind of
difference in which a "not compared" moment does not split it. Wrong, missing or mixed-up input
is "not compared" and never a difference: nothing is counted on what is not known. Every time is
a whole number of seconds, so the sums are exact in floats.
"""

from __future__ import annotations

import dataclasses
import math
import random
from collections.abc import Iterable
from dataclasses import replace
from typing import Any

import pytest

from custom_components.vtherm_fine_grained_demand.core import compare
from custom_components.vtherm_fine_grained_demand.core.compare import (
    Agreement,
    CompareState,
    agreement,
    observe_compare,
)
from custom_components.vtherm_fine_grained_demand.core.house import Outcome
from custom_components.vtherm_fine_grained_demand.core.rogue import GAP_S

T0 = 1_000_000.0
STEP = 30.0
HEAT, IDLE, DEFER = Outcome.HEAT, Outcome.IDLE, Outcome.DEFER
AGREE = Agreement.AGREE
NEEDLESS = Agreement.NEEDLESS_CALL
WAITING = Agreement.ZONE_WAITING
UNKNOWN = Agreement.NOT_COMPARED


def feed(
    pairs: Iterable[tuple[Any, Any]],
    state: CompareState | None = None,
    start: float = T0,
    step: float = STEP,
) -> list[CompareState]:
    """Observe each (answer, boiler) pair ``step`` seconds after the one before; the first at
    ``start``. Returns the state after each."""
    states: list[CompareState] = []
    current = state if state is not None else CompareState()
    for index, (answer, boiler) in enumerate(pairs):
        current = observe_compare(current, answer, boiler, start + index * step)
        states.append(current)
    return states


# --- the names are the plan's ---------------------------------------------------------------------


def test_the_agreement_values_are_the_plans() -> None:
    assert {member.value for member in Agreement} == {
        "agree",
        "needless_call",
        "zone_waiting",
        "not_compared",
    }
    assert isinstance(Agreement.AGREE, str)


def test_a_new_compare_state_has_seen_nothing() -> None:
    state = CompareState()
    assert state.last is None
    assert state.kind is UNKNOWN
    assert state.since is None
    assert state.judged is None
    assert state.counted_since is None
    for total in (state.agree_s, state.needless_s, state.waiting_s, state.unjudged_s):
        assert total == 0.0
    assert state.needless_spells == 0
    assert state.waiting_spells == 0


def test_the_compare_state_is_frozen() -> None:
    state = CompareState()
    with pytest.raises(dataclasses.FrozenInstanceError):
        state.needless_s = 5.0  # type: ignore[misc]


def test_the_module_has_a_docstring_that_says_the_values_are_drafts() -> None:
    doc = (compare.__doc__ or "").lower()
    assert "draft" in doc


# --- agreement ---


@pytest.mark.parametrize(
    ("answer", "boiler", "expected"),
    [
        (HEAT, True, AGREE),
        (IDLE, False, AGREE),
        (IDLE, True, NEEDLESS),
        (HEAT, False, WAITING),
    ],
    ids=["heat-on", "idle-off", "idle-on", "heat-off"],
)
def test_the_four_combinations(answer: Outcome, boiler: bool, expected: Agreement) -> None:
    assert agreement(answer, boiler) is expected
    assert agreement(answer.value, boiler) is expected  # the string form as well


@pytest.mark.parametrize(
    "boiler",
    [True, False, None],
    ids=lambda value: "object" if type(value) is object else repr(value),
)
@pytest.mark.parametrize(
    "answer", [DEFER, "defer"], ids=lambda value: "object" if type(value) is object else repr(value)
)
def test_a_deferred_answer_is_never_compared(answer: Any, boiler: Any) -> None:
    assert agreement(answer, boiler) is UNKNOWN


@pytest.mark.parametrize("boiler", [None, 1, 0, "on", "off", 1.0, 0.0, "True", [], "unknown"])
@pytest.mark.parametrize(
    "answer",
    [HEAT, IDLE, "heat", "idle"],
    ids=lambda value: "object" if type(value) is object else repr(value),
)
def test_a_boiler_that_is_not_exactly_true_or_false_is_not_compared(
    answer: Any, boiler: Any
) -> None:
    """Negative: only the booleans count; a number or a text is not a boiler state."""
    assert agreement(answer, boiler) is UNKNOWN


@pytest.mark.parametrize(
    "answer",
    ["HEAT", "Heat", " heat", "", None, 3, 1.0, True, [], {}, "on", "off", "idle ", object()],
    ids=lambda value: "object" if type(value) is object else repr(value),
)
@pytest.mark.parametrize("boiler", [True, False])
def test_an_answer_that_is_not_the_plugins_is_not_compared(answer: Any, boiler: bool) -> None:
    """Negative: wrong type or spelling, nothing is judged on it."""
    assert agreement(answer, boiler) is UNKNOWN


def test_both_unknown_is_not_compared() -> None:
    assert agreement(None, None) is UNKNOWN


# --- observe_compare: the intervals ---


def test_the_first_observation_adds_nothing_and_starts_the_count() -> None:
    state = observe_compare(CompareState(), HEAT, False, T0)
    assert state.agree_s == state.needless_s == state.waiting_s == state.unjudged_s == 0.0
    assert state.last == T0
    assert state.counted_since == T0
    assert state.kind is WAITING
    assert state.since == T0


def test_the_first_observation_of_a_difference_is_one_spell_and_no_minutes() -> None:
    state = observe_compare(CompareState(), IDLE, True, T0)
    assert state.needless_spells == 1
    assert state.needless_s == 0.0
    state = observe_compare(CompareState(), HEAT, False, T0)
    assert state.waiting_spells == 1
    assert state.waiting_s == 0.0


def test_an_interval_is_counted_as_the_kind_found_at_its_start() -> None:
    """Heat while VT is off, then both agree: the half minute between them is waiting, not
    agreement — the kind at the start of the interval."""
    states = feed([(HEAT, False), (HEAT, True)])
    assert states[1].waiting_s == STEP
    assert states[1].agree_s == 0.0
    states = feed([(HEAT, False), (HEAT, True), (HEAT, True)])
    assert states[2].waiting_s == STEP
    assert states[2].agree_s == STEP


def test_each_kind_sums_in_its_own_total_exactly() -> None:
    sequence = (
        [(HEAT, False)] * 4
        + [(IDLE, True)] * 5
        + [(HEAT, True)] * 3
        + [(DEFER, True)] * 2
        + [(IDLE, False)] * 2
    )
    states = feed(sequence)
    final = states[-1]
    # the kind at the start of each interval: the one the previous observation found
    kinds = [agreement(a, b) for a, b in sequence]
    expected = dict.fromkeys(Agreement, 0.0)
    for previous in kinds[:-1]:
        expected[previous] += STEP
    assert final.waiting_s == expected[WAITING]
    assert final.needless_s == expected[NEEDLESS]
    assert final.agree_s == expected[AGREE]
    assert final.unjudged_s == expected[UNKNOWN]
    assert final.waiting_s + final.needless_s + final.agree_s + final.unjudged_s == STEP * (
        len(sequence) - 1
    )


def test_ten_minutes_of_idle_with_vt_on_is_six_hundred_seconds_of_needless_call() -> None:
    states = feed([(IDLE, True)] * 21)  # 20 intervals of 30 s
    assert states[-1].needless_s == 600.0
    assert states[-1].needless_spells == 1
    assert states[-1].kind is NEEDLESS


def test_ten_minutes_of_heat_with_vt_off_is_six_hundred_seconds_of_a_zone_waiting() -> None:
    states = feed([(HEAT, False)] * 21)
    assert states[-1].waiting_s == 600.0
    assert states[-1].waiting_spells == 1


def test_agreement_accumulates_in_agree_and_no_spell() -> None:
    states = feed([(HEAT, True)] * 11 + [(IDLE, False)] * 10)
    final = states[-1]
    assert final.agree_s == 20 * STEP
    assert final.needless_s == final.waiting_s == final.unjudged_s == 0.0
    assert final.needless_spells == final.waiting_spells == 0


def test_a_deferred_answer_is_counted_as_not_compared_time() -> None:
    states = feed([(DEFER, True)] * 5)
    assert states[-1].unjudged_s == 4 * STEP
    assert states[-1].needless_s == 0.0
    assert states[-1].kind is UNKNOWN


def test_a_boiler_that_is_unknown_is_counted_as_not_compared_time() -> None:
    states = feed([(HEAT, None)] * 5)
    assert states[-1].unjudged_s == 4 * STEP
    assert states[-1].waiting_s == 0.0


# --- the gap and the clock ---


def test_an_interval_of_exactly_the_gap_is_counted() -> None:
    first = observe_compare(CompareState(), IDLE, True, T0)
    second = observe_compare(first, IDLE, True, T0 + GAP_S)
    assert second.needless_s == GAP_S


def test_an_interval_one_second_over_the_gap_is_not_counted_but_the_state_moves_on() -> None:
    first = observe_compare(CompareState(), IDLE, True, T0)
    second = observe_compare(first, IDLE, True, T0 + GAP_S + 1.0)
    assert second.needless_s == 0.0
    assert second.last == T0 + GAP_S + 1.0
    # the next ordinary interval counts again
    third = observe_compare(second, IDLE, True, T0 + GAP_S + 1.0 + STEP)
    assert third.needless_s == STEP


def test_a_gap_does_not_make_a_new_spell_of_the_same_kind() -> None:
    first = observe_compare(CompareState(), IDLE, True, T0)
    second = observe_compare(first, IDLE, True, T0 + 5 * GAP_S)
    assert second.needless_spells == 1


def test_a_clock_going_back_adds_nothing_and_sets_last() -> None:
    first = observe_compare(CompareState(), IDLE, True, T0)
    second = observe_compare(first, IDLE, True, T0 + 120.0)
    back = observe_compare(second, IDLE, True, T0 + 60.0)
    assert back.needless_s == second.needless_s == 120.0
    assert back.last == T0 + 60.0
    assert back.since is not None
    assert back.since <= T0 + 60.0  # `since` is never after `now`
    ahead = observe_compare(back, IDLE, True, T0 + 90.0)
    assert ahead.needless_s == 120.0 + 30.0


def test_the_same_time_twice_adds_nothing() -> None:
    first = observe_compare(CompareState(), IDLE, True, T0)
    second = observe_compare(first, IDLE, True, T0)
    assert second.needless_s == 0.0
    assert second.needless_spells == 1


@pytest.mark.parametrize(
    "now",
    [math.nan, math.inf, -math.inf, True, False, "1", None, [], 10**400, -(10**400), 1j],
    ids=lambda value: "object" if type(value) is object else repr(value),
)
def test_a_clock_that_is_not_a_finite_number_returns_the_state_unchanged(now: Any) -> None:
    """Negative: NaN, infinity, a bool, a text, nothing, a huge int: nothing is counted."""
    state = feed([(IDLE, True)] * 3)[-1]
    assert observe_compare(state, HEAT, False, now) is state
    assert observe_compare(CompareState(), HEAT, False, now) == CompareState()


@pytest.mark.parametrize(
    "now",
    [math.nan, math.inf, True, "1", 10**400],
    ids=lambda value: "object" if type(value) is object else repr(value),
)
def test_a_wrong_clock_does_not_set_counted_since(now: Any) -> None:
    state = observe_compare(CompareState(), HEAT, True, now)
    assert state.counted_since is None
    assert state.last is None


def test_an_integer_clock_is_fine() -> None:
    first = observe_compare(CompareState(), IDLE, True, 1_000_000)
    second = observe_compare(first, IDLE, True, 1_000_030)
    assert second.needless_s == 30.0


# --- wrong answers and boilers in the sequence ----------------------------------------------------


@pytest.mark.parametrize(
    "answer",
    ["HEAT", None, 3, True, "", object()],
    ids=lambda value: "object" if type(value) is object else repr(value),
)
def test_a_wrong_answer_in_a_sequence_counts_as_not_compared_never_as_a_difference(
    answer: Any,
) -> None:
    states = feed([(IDLE, True), (answer, True), (answer, True)])
    final = states[-1]
    assert final.needless_s == STEP  # the interval that began at the good observation
    assert final.unjudged_s == STEP
    assert final.kind is UNKNOWN
    assert final.needless_spells == 1  # the wrong ones start no spell


@pytest.mark.parametrize(
    "boiler",
    [None, 1, "on", 0.0, "unavailable"],
    ids=lambda value: "object" if type(value) is object else repr(value),
)
def test_a_wrong_boiler_in_a_sequence_never_counts_a_difference(boiler: Any) -> None:
    states = feed([(HEAT, boiler)] * 6 + [(IDLE, boiler)] * 6)
    final = states[-1]
    assert final.needless_s == final.waiting_s == final.agree_s == 0.0
    assert final.needless_spells == final.waiting_spells == 0
    assert final.unjudged_s == 11 * STEP


# --- since ---


def test_since_moves_only_when_the_kind_changes() -> None:
    states = feed([(IDLE, True)] * 4 + [(HEAT, True)] * 3)
    assert [s.since for s in states[:4]] == [T0] * 4
    assert states[4].since == T0 + 4 * STEP
    assert states[5].since == T0 + 4 * STEP
    assert states[6].since == T0 + 4 * STEP


def test_since_is_set_even_for_a_first_observation_that_is_not_compared() -> None:
    state = observe_compare(CompareState(), DEFER, None, T0)
    assert state.kind is UNKNOWN
    assert state.since == T0


def test_a_since_after_now_is_replaced_by_now() -> None:
    state = replace(
        observe_compare(CompareState(), IDLE, True, T0), since=T0 + 10_000.0, last=T0 - 10.0
    )
    again = observe_compare(state, IDLE, True, T0 + 10.0)
    assert again.since == T0 + 10.0


def test_the_kind_is_the_kind_of_the_latest_observation() -> None:
    states = feed([(IDLE, True), (HEAT, True), (HEAT, False), (DEFER, None)])
    assert [s.kind for s in states] == [NEEDLESS, AGREE, WAITING, UNKNOWN]


# --- spells (E3-30) ---


def test_a_spell_counts_once_per_entry_into_a_kind_not_once_per_observation() -> None:
    states = feed([(IDLE, True)] * 10 + [(HEAT, False)] * 10)
    assert states[-1].needless_spells == 1
    assert states[-1].waiting_spells == 1


def test_needless_not_compared_needless_is_one_spell() -> None:
    states = feed([(IDLE, True), (DEFER, None), (IDLE, True)])
    assert states[-1].needless_spells == 1
    assert states[-1].judged is NEEDLESS


def test_needless_agree_needless_is_two_spells() -> None:
    states = feed([(IDLE, True), (HEAT, True), (IDLE, True)])
    assert states[-1].needless_spells == 2


def test_needless_not_compared_waiting_is_one_of_each() -> None:
    states = feed([(IDLE, True), (DEFER, None), (HEAT, False)])
    assert states[-1].needless_spells == 1
    assert states[-1].waiting_spells == 1


def test_waiting_not_compared_waiting_is_one_spell_and_with_agree_between_two() -> None:
    assert feed([(HEAT, False), (HEAT, None), (HEAT, False)])[-1].waiting_spells == 1
    assert feed([(HEAT, False), (HEAT, True), (HEAT, False)])[-1].waiting_spells == 2


def test_a_long_not_compared_stretch_inside_a_spell_does_not_split_it() -> None:
    states = feed([(IDLE, True)] + [(DEFER, True)] * 50 + [(IDLE, True)])
    assert states[-1].needless_spells == 1
    assert states[-1].unjudged_s == 50 * STEP


def test_judged_keeps_the_last_kind_that_was_compared() -> None:
    states = feed([(HEAT, True), (DEFER, None), (DEFER, None)])
    assert [s.judged for s in states] == [AGREE, AGREE, AGREE]
    states = feed([(IDLE, True), (DEFER, None), (HEAT, True)])
    assert [s.judged for s in states] == [NEEDLESS, NEEDLESS, AGREE]


def test_judged_is_none_until_something_was_compared() -> None:
    assert feed([(DEFER, None)] * 3)[-1].judged is None


def test_a_restored_state_with_no_judged_starts_a_new_spell() -> None:
    """After a restart `judged` is not restored: a spell across it counts twice (documented)."""
    before = feed([(IDLE, True)] * 3)[-1]
    restored = CompareState(
        counted_since=before.counted_since,
        needless_s=before.needless_s,
        needless_spells=before.needless_spells,
    )
    after = observe_compare(restored, IDLE, True, T0 + 10 * STEP)
    assert after.needless_spells == before.needless_spells + 1
    assert after.needless_s == before.needless_s  # restored has no `last`: nothing added


# --- counted_since ---


def test_counted_since_is_the_first_observation_and_kept() -> None:
    states = feed([(IDLE, True)] * 5)
    assert {s.counted_since for s in states} == {T0}


def test_a_restored_counted_since_is_kept() -> None:
    state = CompareState(counted_since=T0 - 5000.0)
    assert observe_compare(state, HEAT, True, T0).counted_since == T0 - 5000.0


def test_counted_since_is_set_even_when_the_first_observation_is_not_compared() -> None:
    assert observe_compare(CompareState(), DEFER, None, T0).counted_since == T0


# --- no state is changed in place, no total goes wrong --------------------------------------------


def test_an_observation_returns_a_new_state_and_leaves_the_old_one_alone() -> None:
    first = observe_compare(CompareState(), IDLE, True, T0)
    snapshot = dataclasses.asdict(first)
    observe_compare(first, IDLE, True, T0 + STEP)
    assert dataclasses.asdict(first) == snapshot


def test_a_restored_state_with_totals_continues_them() -> None:
    restored = CompareState(needless_s=600.0, waiting_s=120.0, needless_spells=2, waiting_spells=1)
    states = feed([(IDLE, True)] * 3, state=restored)
    assert states[-1].needless_s == 600.0 + 2 * STEP
    assert states[-1].waiting_s == 120.0
    assert states[-1].needless_spells == 3  # `judged` is not restored: the first starts a spell


@pytest.mark.parametrize("seed", range(40))
def test_no_total_is_ever_negative_or_nan_and_the_kinds_add_up(seed: int) -> None:
    """Property: over random sequences — good and wrong answers and boilers, steps of any size,
    gaps, a clock going back, a wrong clock — every total stays a finite number ≥ 0, every spell
    count an int ≥ 0, `since` never after `last`, and the totals never exceed the time passed."""
    rng = random.Random(seed)
    answers: list[Any] = [HEAT, IDLE, DEFER, "heat", "idle", "defer", None, 3, "HEAT", True]
    boilers: list[Any] = [True, False, None, 1, "on", 0.0]
    clocks: list[Any] = [math.nan, math.inf, True, "x", 10**400]
    state = CompareState()
    now = T0
    for _ in range(300):
        roll = rng.random()
        if roll < 0.05:
            now_value: Any = rng.choice(clocks)
        else:
            now += rng.choice([-500.0, -30.0, 0.0, 30.0, 30.0, 30.0, 300.0, 900.0, 901.0, 5000.0])
            now_value = now
        state = observe_compare(state, rng.choice(answers), rng.choice(boilers), now_value)
        for total in (state.agree_s, state.needless_s, state.waiting_s, state.unjudged_s):
            assert math.isfinite(total)
            assert total >= 0.0
        assert isinstance(state.needless_spells, int)
        assert isinstance(state.waiting_spells, int)
        assert state.needless_spells >= 0
        assert state.waiting_spells >= 0
        if state.since is not None and state.last is not None:
            assert state.since <= state.last
        if state.counted_since is not None:
            assert math.isfinite(state.counted_since)
    total = state.agree_s + state.needless_s + state.waiting_s + state.unjudged_s
    assert total <= 300 * 900.0  # no interval is counted above the gap


@pytest.mark.parametrize("seed", range(20))
def test_the_spells_never_exceed_the_changes_of_kind(seed: int) -> None:
    """Property: a spell starts only at an entry into a kind, so the spell counts never exceed the
    number of observations that found that kind different from the last judged one."""
    rng = random.Random(1000 + seed)
    pairs = [(rng.choice([HEAT, IDLE, DEFER]), rng.choice([True, False, None])) for _ in range(200)]
    states = feed(pairs)
    judged: Agreement | None = None
    needless = waiting = 0
    for answer, boiler in pairs:
        kind = agreement(answer, boiler)
        if kind is NEEDLESS and kind is not judged:
            needless += 1
        if kind is WAITING and kind is not judged:
            waiting += 1
        if kind is not UNKNOWN:
            judged = kind
    assert states[-1].needless_spells == needless
    assert states[-1].waiting_spells == waiting
