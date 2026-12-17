"""A rogue zone, in the form of ASHRAE Guideline 36's: one that asks for heat (a full request, the
plant's request) more than 70 % of its run time since the last reset, for an hour, once it has run
over 40 hours, is flagged for the installer. The run time resets by itself above 400 hours.

Written from plan-0.1 item C (§5, §6.4, §8.5), not from the code. Every limit is a draft until the
simulator (P3). One observation a minute unless a case says otherwise; every time and total is a
whole number of seconds, so the sums are exact in floats.
"""

from __future__ import annotations

import dataclasses
import math
from collections.abc import Iterable
from dataclasses import replace
from typing import Any

import pytest

from custom_components.vtherm_fine_grained_demand.core import rogue
from custom_components.vtherm_fine_grained_demand.core.params import CheckParams
from custom_components.vtherm_fine_grained_demand.core.rogue import (
    GAP_S,
    RogueState,
    cumulative,
    is_rogue,
    observe,
)
from custom_components.vtherm_fine_grained_demand.core.zone import (
    Block,
    Reason,
    ZoneResult,
    ZoneState,
)

P = CheckParams()
MINUTE = 60.0
HOURS_40 = 144000.0


def result(request: Any = 0.0, blocked: Block | None = None) -> ZoneResult:
    """What a zone said at one step: running unless blocked, its request as given."""
    return ZoneResult(
        request=request,
        reason=Reason.NONE,
        open=True,
        opening_known=True,
        grade=0,
        blocked=blocked,
        demand=None,
        shortfall=None,
        power_demand=0.0,
        waiting_s=0.0,
        settled=True,
        state=ZoneState(),
    )


def trace(
    requests: Iterable[Any],
    step: float = MINUTE,
    params: CheckParams = P,
    blocked: Block | None = None,
) -> list[RogueState]:
    """The state after each observation, one every ``step`` seconds from 0."""
    current = RogueState()
    states = []
    for index, request in enumerate(requests):
        current = observe(current, result(request, blocked), step * index, params)
        states.append(current)
    return states


def at(index: int, step: float = MINUTE) -> float:
    return step * index


def judged(states: list[RogueState], weight: object = 1.0) -> list[bool]:
    return [is_rogue(state, at(i), P, weight) for i, state in enumerate(states)]


# -- the contract's names ----------------------------------------------------------------------


def test_the_gap_is_fifteen_minutes() -> None:
    assert GAP_S == 900.0


def test_the_state_has_the_contracts_fields_and_starts_empty() -> None:
    assert [f.name for f in dataclasses.fields(RogueState)] == [
        "run_s",
        "asked_s",
        "last",
        "running",
        "asking",
        "over_since",
    ]
    assert RogueState() == RogueState(
        run_s=0.0, asked_s=0.0, last=None, running=False, asking=False, over_since=None
    )
    with pytest.raises(dataclasses.FrozenInstanceError):
        RogueState().run_s = 1.0  # type: ignore[misc]


def test_the_old_window_form_is_gone() -> None:
    assert not hasattr(rogue, "share")
    assert not hasattr(RogueState(), "spans")


def test_the_cumulative_share_is_none_before_any_run_time() -> None:
    assert cumulative(RogueState()) is None
    assert cumulative(RogueState(run_s=0.0, asked_s=0.0, last=5.0)) is None
    assert cumulative(RogueState(run_s=600.0, asked_s=150.0)) == pytest.approx(0.25)
    assert cumulative(RogueState(run_s=600.0, asked_s=600.0)) == 1.0


# -- a zone asking all the time ------------------------------------------------------------------


def test_a_zone_asking_fully_all_the_time_is_rogue_only_after_forty_hours_of_run_time() -> None:
    states = trace([1.0] * 2402)
    assert states[2400].run_s == HOURS_40
    assert states[2401].run_s == HOURS_40 + 60.0
    flags = judged(states)
    assert not any(flags[:2401])  # 40 h exactly is not over 40 h
    assert flags[2401] is True
    assert states[2401].over_since == 60.0
    assert at(2401) - 60.0 >= 3600.0  # held more than the hour


def test_a_zone_of_weight_zero_is_never_flagged() -> None:
    states = trace([1.0] * 2500)
    assert not any(judged(states, weight=0))
    assert not any(judged(states, weight=0.0))


# -- the share, the hold, the minimum run -----------------------------------------------------


def test_asking_71_minutes_of_every_100_is_rogue_once_over_forty_hours() -> None:
    """The share is never down to 70 % (71 % at each block's end), so it is over from the start;
    only the run time keeps the flag down until 40 hours."""
    states = trace([1.0 if m % 100 < 71 else 0.0 for m in range(2701)])
    assert cumulative(states[2400]) == pytest.approx(0.71)
    assert judged(states) == [i > 2400 for i in range(2701)]


def test_asking_exactly_70_percent_is_never_over_70_percent_for_an_hour() -> None:
    """7 asking minutes of every 10: at each block's end the share is exactly 70 %, not over it,
    so it is never over 70 % for an hour and the flag never rises."""
    states = trace([1.0 if m % 10 < 7 else 0.0 for m in range(3001)])
    assert states[-1].run_s > HOURS_40
    assert not any(judged(states))
    held = [at(i) - s.over_since for i, s in enumerate(states) if s.over_since is not None]
    assert held, "the share is over 70 % inside each block"
    assert max(held) < 3600.0
    assert cumulative(states[3000]) == 0.7


def test_a_cold_morning_is_not_a_rogue_zone() -> None:
    """3 h asking, then 40 h warm: the old last-hour rule would have flagged the morning; the
    cumulative share is under 7 % once the zone has run over 40 hours."""
    states = trace([1.0] * 180 + [0.0] * 2401)
    assert states[-1].run_s > HOURS_40
    assert cumulative(states[-1]) == pytest.approx(180 / 2580)
    assert not any(judged(states))


def test_the_flag_needs_the_hour_held_over_the_share() -> None:
    quick = replace(P, rogue_min_run_s=0.0)
    states = trace([1.0] * 70, params=quick)
    flags = [is_rogue(s, at(i), quick, 1.0) for i, s in enumerate(states)]
    assert flags[:61] == [False] * 61  # over since minute 1: held 3600 s only at minute 61
    assert all(flags[61:])


def test_without_a_hold_the_flag_rises_at_the_first_observation_over() -> None:
    quick = replace(P, rogue_min_run_s=0.0, rogue_hold_s=0.0)
    states = trace([1.0] * 5, params=quick)
    assert [is_rogue(s, at(i), quick, 1.0) for i, s in enumerate(states)] == [False] + [True] * 4


def test_a_share_limit_of_one_flags_nothing() -> None:
    """Over 100 % of the run time is impossible."""
    strict = replace(P, rogue_share=1.0, rogue_min_run_s=0.0, rogue_hold_s=0.0)
    states = trace([1.0] * 100, params=strict)
    assert not any(is_rogue(s, at(i), strict, 1.0) for i, s in enumerate(states))


def test_the_minimum_run_follows_its_parameter() -> None:
    short = replace(P, rogue_min_run_s=7200.0)
    states = trace([1.0] * 130, params=short)
    flags = [is_rogue(s, at(i), short, 1.0) for i, s in enumerate(states)]
    assert flags == [False] * 121 + [True] * 9  # run time over 7200 s from minute 121


# -- the continuity: a flag that rises and falls with the cumulative share -------------------------


def _continuity() -> list[RogueState]:
    asking = [1.0 if m % 100 < 71 else 0.0 for m in range(2500)]
    return trace([*asking, *[0.0] * 36, *[1.0] * 65])  # observations 0..2600


def test_a_flag_holds_while_the_share_stays_over_and_drops_the_minute_it_does_not() -> None:
    """Block end at 2500 min: 1775 min asked in 150 000 s of run time, rogue. Quiet from there:
    1775/2535 is still over 70 %, 1775/2536 is not (exact: whole minutes)."""
    states = _continuity()
    assert states[2500].run_s == 150000.0
    assert states[2500].asked_s == 1775 * 60.0
    assert is_rogue(states[2500], at(2500), P, 1.0) is True
    assert cumulative(states[2535]) == pytest.approx(1775 / 2535)
    assert cumulative(states[2535]) > 0.7
    assert is_rogue(states[2535], at(2535), P, 1.0) is True
    assert cumulative(states[2536]) == pytest.approx(1775 / 2536)
    assert cumulative(states[2536]) < 0.7
    assert states[2536].over_since is None
    assert is_rogue(states[2536], at(2536), P, 1.0) is False


def test_asking_again_after_the_drop_needs_the_hour_over_the_share_again() -> None:
    """Asking again from 2536: over 70 % from 2537 (1776/2537), not flagged at 2596 (59 min),
    flagged at 2597 (an hour)."""
    states = _continuity()
    assert cumulative(states[2537]) == pytest.approx(1776 / 2537)
    assert cumulative(states[2537]) > 0.7
    assert states[2537].over_since == at(2537)
    assert is_rogue(states[2596], at(2596), P, 1.0) is False
    assert is_rogue(states[2597], at(2597), P, 1.0) is True


# -- the reset ----------------------------------------------------------------------------------


def test_run_time_over_400_hours_resets_both_totals_and_the_flag_for_the_next_40_hours() -> None:
    """A zone asking all the time, one observation every 15 minutes (the longest interval counted):
    at 1 440 000 s of run time the flag is up; one step more and both totals are 0 and the flag is
    gone; none for another 40 hours of run time, then up again."""
    step = GAP_S
    states = trace([1.0] * 1763, step=step)
    assert states[1600].run_s == 1_440_000.0
    assert is_rogue(states[1600], at(1600, step), P, 1.0) is True
    reset = states[1601]
    assert (reset.run_s, reset.asked_s, reset.over_since) == (0.0, 0.0, None)
    assert is_rogue(reset, at(1601, step), P, 1.0) is False
    for index in range(1601, 1762):  # run time up to 144 000 s again: not over 40 h
        assert is_rogue(states[index], at(index, step), P, 1.0) is False
    assert states[1761].run_s == HOURS_40
    assert is_rogue(states[1762], at(1762, step), P, 1.0) is True


def test_a_reset_forgets_a_share_that_was_over() -> None:
    low = replace(P, rogue_min_run_s=0.0, rogue_reset_run_s=3600.0, rogue_hold_s=0.0)
    states = trace([1.0] * 70, params=low)
    assert states[60].run_s == 3600.0
    assert is_rogue(states[60], at(60), low, 1.0) is True
    reset = states[61]
    assert (reset.run_s, reset.asked_s, reset.over_since) == (0.0, 0.0, None)
    assert is_rogue(reset, at(61), low, 1.0) is False
    assert all(s.asked_s <= s.run_s for s in states)


# -- only full requests ----------------------------------------------------------------------------


def test_a_zone_at_half_a_request_all_the_time_is_never_rogue() -> None:
    """The floor zone on a lasting demand: its half requests are not the plant's request."""
    states = trace([0.5] * 3001)
    assert states[-1].run_s == 180000.0
    assert states[-1].asked_s == 0.0
    assert cumulative(states[-1]) == 0.0
    assert not any(judged(states))


@pytest.mark.parametrize("request_", [0.0, 0.5, 0.9999, 0.99999999])
def test_a_request_under_one_is_not_asking(request_: float) -> None:
    states = trace([request_] * 3)
    assert states[-1].asked_s == 0.0
    assert states[-1].run_s == 120.0
    assert states[-1].asking is False


@pytest.mark.parametrize("request_", [1.0, 1])
def test_a_full_request_is_asking_as_a_float_or_an_int(request_: float) -> None:
    states = trace([request_] * 3)
    assert states[-1].asked_s == 120.0
    assert states[-1].asking is True


# -- not running ---------------------------------------------------------------------------------


@pytest.mark.parametrize("block", list(Block))
def test_a_zone_that_is_not_running_adds_to_neither_total(block: Block) -> None:
    """The zone off, its window open, stale, without data (or its parameters or clock wrong): the
    interval up to the first such step counts (the zone ran before it); no later one does."""
    first = observe(RogueState(), result(1.0), 0.0, P)
    blocked = [observe(first, result(1.0, block), 60.0, P)]
    for index in range(2, 5):
        blocked.append(observe(blocked[-1], result(1.0, block), at(index), P))
    assert [(s.run_s, s.asked_s) for s in blocked] == [(60.0, 60.0)] * 4
    assert all(s.running is False and s.asking is False for s in blocked)
    back = observe(blocked[-1], result(1.0), at(5), P)  # the interval before it was not running
    assert (back.run_s, back.asked_s) == (60.0, 60.0)
    later = observe(back, result(1.0), at(6), P)
    assert (later.run_s, later.asked_s) == (120.0, 120.0)


def test_a_zone_running_without_a_request_adds_run_time_only() -> None:
    states = trace([0.0] * 11)
    assert (states[-1].run_s, states[-1].asked_s) == (600.0, 0.0)
    assert cumulative(states[-1]) == 0.0
    assert (states[-1].running, states[-1].asking) == (True, False)


# -- the intervals: a gap is not counted --------------------------------------------------------


def test_an_interval_of_900_seconds_is_counted_and_one_of_901_is_not() -> None:
    first = observe(RogueState(), result(1.0), 0.0, P)
    at_900 = observe(first, result(1.0), 900.0, P)
    assert (at_900.run_s, at_900.asked_s) == (900.0, 900.0)
    at_1801 = observe(at_900, result(1.0), 1801.0, P)  # 901 s: a gap
    assert (at_1801.run_s, at_1801.asked_s) == (900.0, 900.0)
    assert at_1801.last == 1801.0
    at_2701 = observe(at_1801, result(1.0), 2701.0, P)  # 900 s again
    assert (at_2701.run_s, at_2701.asked_s) == (1800.0, 1800.0)
    assert at_2701.last == 2701.0


def test_the_interval_of_exactly_900_after_a_gap_is_counted_again() -> None:
    state = observe(RogueState(), result(1.0), 0.0, P)
    state = observe(state, result(1.0), 5000.0, P)  # a gap
    assert (state.run_s, state.asked_s) == (0.0, 0.0)
    state = observe(state, result(1.0), 5900.0, P)
    assert (state.run_s, state.asked_s) == (900.0, 900.0)


def test_two_observations_at_the_same_time_count_nothing() -> None:
    state = observe(RogueState(), result(1.0), 100.0, P)
    again = observe(state, result(1.0), 100.0, P)
    assert (again.run_s, again.asked_s) == (0.0, 0.0)
    assert again.last == 100.0


def test_a_clock_that_goes_back_counts_nothing_and_keeps_the_totals() -> None:
    state = trace([1.0] * 5)[-1]
    back = observe(state, result(1.0), 30.0, P)
    assert (back.run_s, back.asked_s) == (state.run_s, state.asked_s) == (240.0, 240.0)
    assert back.last == 30.0
    after = observe(back, result(1.0), 90.0, P)
    assert (after.run_s, after.asked_s) == (300.0, 300.0)  # counted again from the new origin


def test_the_first_observation_counts_nothing_and_sets_the_state_of_the_next_interval() -> None:
    state = observe(RogueState(), result(1.0), 12345.0, P)
    assert (state.run_s, state.asked_s, state.last) == (0.0, 0.0, 12345.0)
    assert (state.running, state.asking) == (True, True)
    assert state.over_since is None


# -- wrong input: nothing wrong is flagged, nothing raises -----------------------------------------


@pytest.mark.parametrize("now", [math.nan, math.inf, -math.inf, "0", None, True, False, 10**400])
def test_no_usable_clock_leaves_the_state_unchanged(now: Any) -> None:
    state = trace([1.0] * 5)[-1]
    assert observe(state, result(1.0), now, P) == state
    assert observe(RogueState(), result(1.0), now, P) == RogueState()


@pytest.mark.parametrize("now", [math.nan, math.inf, -math.inf, "0", None, True, False, 10**400])
def test_no_usable_clock_flags_nothing(now: Any) -> None:
    states = trace([1.0] * 2500)
    assert is_rogue(states[-1], at(2499), P, 1.0) is True  # control
    assert is_rogue(states[-1], now, P, 1.0) is False


@pytest.mark.parametrize("request_", [math.nan, math.inf, -math.inf, True, "1", None, 10**400, [1]])
def test_a_wrong_request_is_not_asking(request_: Any) -> None:
    """NaN, infinity, a bool, text, nothing, an int too large for a float: never a full request."""
    states = trace([request_] * 5)
    assert states[-1].asking is False
    assert states[-1].running is True
    assert (states[-1].run_s, states[-1].asked_s) == (240.0, 0.0)
    assert cumulative(states[-1]) == 0.0


@pytest.mark.parametrize(
    "weight",
    [
        *[math.nan, math.inf, -math.inf, "1", True, False, None],
        *[-1, -0.5, 0, 0.0, -0.0, 3.0001, 3.5, 4],
        *[10**400, -(10**400), [], {}],
    ],
)
def test_a_wrong_weight_is_never_rogue(weight: Any) -> None:
    states = trace([1.0] * 2500)
    assert is_rogue(states[-1], at(2499), P, 1.0) is True  # control
    assert is_rogue(states[-1], at(2499), P, weight) is False


@pytest.mark.parametrize("weight", [1, 1.0, 2.0, 3, 3.0, 0.5, 1e-9])
def test_a_weight_in_zero_to_three_flags_a_zone_that_is_over(weight: Any) -> None:
    """The weight is the importance: 0 is excluded, 3 included."""
    states = trace([1.0] * 2500)
    assert is_rogue(states[-1], at(2499), P, weight) is True


@pytest.mark.parametrize(
    "params",
    [
        replace(P, rogue_share=0.0),
        replace(P, rogue_share=1.01),
        replace(P, rogue_share=math.nan),
        replace(P, rogue_hold_s=-1.0),
        replace(P, rogue_min_run_s=-1.0),
        replace(P, rogue_min_run_s=1440000.0),  # not below the reset run
        replace(P, rogue_reset_run_s=3599.0),
        replace(P, rogue_reset_run_s=None),  # type: ignore[arg-type]
        replace(P, never_s=0.0),
        replace(P, rogue_hold_s=math.inf),
        replace(P, rogue_min_run_s=True),  # type: ignore[arg-type]
        replace(P, rogue_share="0.7"),  # type: ignore[arg-type]
        replace(P, rogue_hold_s=10**400),
    ],
)
def test_wrong_check_parameters_change_nothing_and_flag_nothing(params: CheckParams) -> None:
    states = trace([1.0] * 2500)
    state = states[-1]
    assert observe(state, result(1.0), at(2500), params) == state
    assert is_rogue(state, at(2499), params, 1.0) is False
    assert observe(RogueState(), result(1.0), 0.0, params) == RogueState()


def test_a_start_of_the_flag_in_the_future_flags_nothing() -> None:
    """A clock that went back: the hour is not measured from a start that has not happened."""
    state = RogueState(run_s=200000.0, asked_s=200000.0, last=100.0, over_since=5000.0)
    assert is_rogue(state, 100.0, P, 1.0) is False
    assert is_rogue(state, 5000.0 + 3599.0, P, 1.0) is False
    assert is_rogue(state, 5000.0 + 3600.0, P, 1.0) is True


def test_a_flag_with_no_start_is_not_a_flag() -> None:
    state = RogueState(run_s=200000.0, asked_s=200000.0, last=100.0, over_since=None)
    assert is_rogue(state, 1e9, P, 1.0) is False


def test_a_start_of_the_flag_in_the_future_is_set_again_at_now_when_still_over() -> None:
    state = RogueState(
        run_s=60.0, asked_s=60.0, last=0.0, running=True, asking=True, over_since=5000.0
    )
    after = observe(state, result(1.0), 60.0, P)
    assert after.over_since == 60.0


def test_the_start_of_the_flag_is_kept_while_the_share_stays_over() -> None:
    states = trace([1.0] * 10)
    assert [s.over_since for s in states] == [None] + [60.0] * 9


def test_the_cumulative_is_never_over_one() -> None:
    states = trace([1.0 if m % 3 else 0.5 for m in range(300)])
    assert all(s.asked_s <= s.run_s for s in states)
    assert all((cumulative(s) or 0.0) <= 1.0 for s in states)


def test_the_input_state_is_never_changed() -> None:
    state = trace([1.0] * 5)[-1]
    before = replace(state)
    observe(state, result(1.0), at(5), P)
    is_rogue(state, at(5), P, 1.0)
    cumulative(state)
    assert state == before
