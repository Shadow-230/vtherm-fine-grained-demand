"""A rogue zone, in the form of ASHRAE Guideline 36's: one that keeps asking for heat more than 70 %
of its run time since the last reset, for an hour, once it has run over 40 hours, is flagged for
the installer. The run time resets by itself above 400 hours.

The asking is G36's **reset request** on the zone's demand (D-29, plan D §6.10): on at a demand of
0.95 or more, held until the demand is under 0.85. FGD's own request (the plant request, held to
10 %, which a healthy zone holds all day on a cold day) is not read. The zone asks while it runs
and the request is on; a blocked zone does not run, does not ask, and keeps its latch.

Written from plan-0.1 items C and D (§5, §6.4, §8.5; D §6.10), not from the code. One observation a
minute unless a case says otherwise; every time and total is a whole number of seconds, so the sums
are exact in floats. At the boundaries the check's own numbers are used where the default's are
not exact in binary (0.875 and 0.75).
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


def result(demand: Any = 0.0, blocked: Block | None = None, request: Any = 0.0) -> ZoneResult:
    """What a zone said at one step: running unless blocked, the demand VT reads as given. The
    plugin's own request is 0 unless a case sets it (it is not what the check reads)."""
    return ZoneResult(
        request=request,
        reason=Reason.NONE,
        open=True,
        opening_known=True,
        grade=0,
        blocked=blocked,
        demand=demand,
        shortfall=None,
        power_demand=0.0,
        waiting_s=0.0,
        settled=True,
        state=ZoneState(),
    )


def trace(
    demands: Iterable[Any],
    step: float = MINUTE,
    params: CheckParams = P,
    blocked: Block | None = None,
) -> list[RogueState]:
    """The state after each observation, one every ``step`` seconds from 0."""
    current = RogueState()
    states = []
    for index, demand in enumerate(demands):
        current = observe(current, result(demand, blocked), step * index, params)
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
        "latched",
        "over_since",
    ]
    assert RogueState() == RogueState(
        run_s=0.0,
        asked_s=0.0,
        last=None,
        running=False,
        asking=False,
        latched=False,
        over_since=None,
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


# -- the reset request on the zone's demand (D-29) -----------------------------------------------

ON, OFF = 0.875, 0.75
EXACT = replace(P, rogue_on=ON, rogue_off=OFF)
"""A band whose ends are exact in binary: the boundaries are then to the last bit."""


def test_the_zones_own_request_is_not_what_the_check_reads() -> None:
    """The plugin's full request (G36's plant request) says nothing: only the demand does."""
    full_request = observe(RogueState(), result(demand=0.0, request=1.0), 0.0, P)
    assert (full_request.latched, full_request.asking) == (False, False)
    no_request = observe(RogueState(), result(demand=1.0, request=0.0), 0.0, P)
    assert (no_request.latched, no_request.asking) == (True, True)
    none = observe(RogueState(), result(demand=1.0, request=None), 0.0, P)
    assert none.asking is True  # not even looked at


def test_a_zone_at_half_a_request_all_the_time_is_never_rogue() -> None:
    """A floor zone on a lasting demand sends halves; it holds its demand under the band."""
    states = trace([0.5] * 3001)
    assert states[-1].run_s == 180000.0
    assert states[-1].asked_s == 0.0
    assert cumulative(states[-1]) == 0.0
    assert not any(judged(states))


def test_the_default_band_is_g36s_95_and_85() -> None:
    assert (P.rogue_on, P.rogue_off) == (0.95, 0.85)


@pytest.mark.parametrize(
    ("demand", "asking"),
    [
        (0.0, False),
        (0.5, False),
        (math.nextafter(0.95, 0.0), False),  # the float just under the start: not set
        (0.94, False),
        (0.95, True),  # the start itself: set
        (math.nextafter(0.95, 1.0), True),
        (1.0, True),
        (1, True),
    ],
)
def test_the_request_is_set_at_the_start_of_the_band_and_not_under_it(
    demand: float, asking: bool
) -> None:
    states = trace([demand] * 3)
    assert states[-1].latched is asking
    assert states[-1].asking is asking
    assert states[-1].asked_s == (120.0 if asking else 0.0)
    assert states[-1].run_s == 120.0


@pytest.mark.parametrize(
    ("demand", "latched"),
    [
        (math.nextafter(ON, 0.0), False),
        (ON, True),
        (math.nextafter(ON, 1.0), True),
    ],
)
def test_the_start_is_to_the_last_bit_on_a_band_exact_in_binary(
    demand: float, latched: bool
) -> None:
    states = trace([demand] * 3, params=EXACT)
    assert states[-1].latched is latched
    assert states[-1].asking is latched


@pytest.mark.parametrize(
    ("demand", "released"),
    [
        (1.0, False),
        (0.9, False),
        (0.85, False),  # exactly the end: still held (it is released under it)
        (math.nextafter(0.85, 0.0), True),  # the float just under the end: released
        (0.5, True),
        (0.0, True),
    ],
)
def test_the_request_is_held_to_the_end_of_the_band_and_released_under_it(
    demand: float, released: bool
) -> None:
    states = trace([1.0, demand, demand])
    assert states[-1].latched is not released
    assert states[-1].asking is not released
    assert states[-1].asked_s == (60.0 if released else 120.0)


@pytest.mark.parametrize(
    ("demand", "released"),
    [(math.nextafter(OFF, 1.0), False), (OFF, False), (math.nextafter(OFF, 0.0), True)],
)
def test_the_end_is_to_the_last_bit_on_a_band_exact_in_binary(
    demand: float, released: bool
) -> None:
    states = trace([1.0, demand], params=EXACT)
    assert states[-1].latched is not released


def test_a_demand_in_the_band_neither_sets_nor_releases() -> None:
    """From cold, 0.9 sets nothing; after a peak it holds."""
    assert trace([0.9] * 5)[-1].latched is False
    assert trace([1.0, 0.9, 0.86, 0.9, 0.86])[-1].latched is True


def test_the_request_can_be_set_again_after_a_release() -> None:
    states = trace([1.0, 0.0, 0.9, 1.0, 0.9])
    assert [s.latched for s in states] == [True, False, False, True, True]
    assert [s.asking for s in states] == [True, False, False, True, True]


def test_the_cold_day_floor_one_peak_then_the_demand_under_the_band_is_not_flagged() -> None:
    """A floor zone's valve reached 0.95 once; all day it is at 0.10–0.84. FGD's plant request
    would hold all that time (to 0.10); the reset request is released at the first 0.84."""
    day = [0.95] + [0.10 + 0.74 * (m % 10) / 9 for m in range(3000)]  # 0.10 … 0.84
    assert max(day[1:]) < 0.85
    states = trace(day)
    assert states[-1].run_s > HOURS_40
    assert states[-1].asked_s == 60.0  # the one interval after the peak
    assert cumulative(states[-1]) == pytest.approx(60.0 / states[-1].run_s)
    assert not any(judged(states))


def test_a_zone_that_holds_its_valve_wide_open_all_the_time_is_flagged() -> None:
    """A stuck-open valve, a sensor out of place, an emitter too small: demand 0.95 and over."""
    states = trace([0.95 + 0.05 * (m % 2) for m in range(2402)])
    assert states[2401].run_s == HOURS_40 + 60.0
    assert judged(states)[2401] is True
    assert not any(judged(states)[:2401])


def test_a_zone_that_keeps_between_the_ends_after_one_peak_stays_flagged() -> None:
    """The hold is the point of the band: 0.86–0.94 after a 0.95 is still asking (G36's 85 %)."""
    demands = [0.95] + [0.86 + 0.08 * (m % 2) for m in range(2401)]
    states = trace(demands)
    assert states[-1].latched is True
    assert judged(states)[-1] is True


def test_a_zone_that_drops_to_zero_between_peaks_is_asking_only_while_the_peak_is_held() -> None:
    """A valve cycling 1.0, 0.9, 0.5: asking for the first two of each three observations."""
    states = trace([1.0, 0.9, 0.5] * 100)
    assert states[-1].asked_s == 200 * 60.0  # 299 intervals, asked after 200 of the observations
    assert states[-1].run_s == 299 * 60.0
    assert 0.6 < cumulative(states[-1]) < 0.7


@pytest.mark.parametrize(
    "bad", [math.nan, math.inf, -math.inf, True, False, "1", None, 10**400, [1]]
)
def test_a_wrong_demand_keeps_the_latch_as_it_was(bad: Any) -> None:
    """NaN, infinity, a bool, text, nothing, a number too large, a list: neither sets nor releases
    the latch, whichever way it was. Unknown data is no request, though (D-30 1): the zone is not
    asking while its demand is unknown."""
    latched = trace([1.0, bad, bad])
    assert latched[-1].latched is True  # held through it
    assert latched[-1].asking is False  # but unknown data is not a request
    cold = trace([0.0, bad, bad])
    assert (cold[-1].latched, cold[-1].asking) == (False, False)
    assert cold[-1].asked_s == 0.0
    from_start = trace([bad] * 3)
    assert from_start[-1].latched is False
    assert from_start[-1].running is True
    assert (from_start[-1].run_s, from_start[-1].asked_s) == (120.0, 0.0)


@pytest.mark.parametrize(
    "bad", [math.nan, math.inf, -math.inf, True, False, "1", None, 10**400, [1]]
)
def test_an_unknown_demand_while_latched_counts_run_time_but_not_asking_time(bad: Any) -> None:
    """One interval in each state: after the 1.0 the zone asked (60 s), after the unknown demand it
    did not, although the latch held."""
    states = trace([1.0, bad, bad, bad])
    assert states[1].latched is True
    assert (states[1].run_s, states[1].asked_s) == (60.0, 60.0)  # the interval of the 1.0
    assert (states[-1].run_s, states[-1].asked_s) == (180.0, 60.0)  # three, only one of them asked
    assert cumulative(states[-1]) == pytest.approx(1.0 / 3.0)


def test_a_zone_without_a_demand_never_flags() -> None:
    assert not any(judged(trace([None] * 2500)))


def test_an_unknown_demand_does_not_keep_a_zone_flagged() -> None:
    """A zone asking all the time, then its demand lost for a long while: the share falls."""
    states = trace([1.0] * 2402 + [None] * 3000)
    assert judged(states)[2401] is True
    assert judged(states)[-1] is False  # asked 144000 s of 324000 s: under 70 %


def test_the_latch_is_held_through_an_unknown_demand_and_asks_again_at_a_known_one() -> None:
    states = trace([1.0, None, None, 0.9])
    assert [s.asking for s in states] == [True, False, False, True]
    assert [s.latched for s in states] == [True, True, True, True]
    assert (states[-1].run_s, states[-1].asked_s) == (180.0, 60.0)
    released = trace([1.0, None, 0.5])
    assert (released[-1].latched, released[-1].asking) == (False, False)


def test_a_blocked_zone_neither_runs_nor_asks_but_keeps_its_latch() -> None:
    first = observe(RogueState(), result(1.0), 0.0, P)
    assert first.latched is True
    blocked = observe(first, result(None, Block.WINDOW_OPEN), 60.0, P)  # no demand while blocked
    assert (blocked.running, blocked.asking, blocked.latched) == (False, False, True)
    assert (blocked.run_s, blocked.asked_s) == (60.0, 60.0)
    later = observe(blocked, result(None, Block.WINDOW_OPEN), 120.0, P)
    assert (later.run_s, later.asked_s) == (60.0, 60.0)  # nothing counted while blocked
    back = observe(later, result(0.9), 180.0, P)  # running again, a known demand in the band
    assert (back.running, back.asking, back.latched) == (True, True, True)
    unknown = observe(later, result(None), 180.0, P)  # running again, no reading: held, not asking
    assert (unknown.running, unknown.asking, unknown.latched) == (True, False, True)


def test_a_blocked_zones_released_latch_stays_released() -> None:
    first = observe(RogueState(), result(0.0), 0.0, P)
    blocked = observe(first, result(None, Block.WINDOW_OPEN), 60.0, P)
    assert blocked.latched is False
    back = observe(blocked, result(None), 120.0, P)
    assert back.asking is False


@pytest.mark.parametrize("block", list(Block))
@pytest.mark.parametrize("known", [0.95, 1.0, 0.9, 0.5, 0.0])
def test_a_blocked_zones_known_demand_never_sets_or_releases_the_latch(
    block: Block, known: float
) -> None:
    """Stale data, a bad parameter, no clock, a zone off, a window open, no data: the demand a
    blocked zone carries is not read. The latch stays as it was, set or released."""
    for before in (0.0, 1.0):  # released, set
        first = observe(RogueState(), result(before), 0.0, P)
        blocked = observe(first, result(known, block), 60.0, P)
        assert blocked.running is False
        assert blocked.asking is False
        assert blocked.latched is first.latched
        later = observe(blocked, result(known, block), 120.0, P)
        assert later.latched is first.latched
    # and the zone running again reads its demand from then on
    first = observe(RogueState(), result(0.0), 0.0, P)
    blocked = observe(first, result(known, block), 60.0, P)
    set_now = observe(blocked, result(1.0), 120.0, P)
    assert (set_now.latched, set_now.asking) == (True, True)


def test_a_stale_zones_demand_neither_latches_nor_releases() -> None:
    released = observe(
        observe(RogueState(), result(0.0), 0.0, P), result(1.0, Block.STALE), 60.0, P
    )
    assert released.latched is False
    held = observe(observe(RogueState(), result(1.0), 0.0, P), result(0.0, Block.STALE), 60.0, P)
    assert held.latched is True


def test_a_reset_of_the_totals_keeps_the_latch() -> None:
    """The reset starts the totals again; the latch is the zone's present state, not a total."""
    low = replace(P, rogue_min_run_s=0.0, rogue_reset_run_s=3600.0, rogue_hold_s=0.0)
    states = trace([1.0] * 61 + [0.9] * 9, params=low)  # a demand in the band at the reset
    reset = states[61]
    assert (reset.run_s, reset.asked_s, reset.over_since) == (0.0, 0.0, None)
    assert reset.latched is True
    assert reset.asking is True


def test_the_manual_reset_is_an_empty_state() -> None:
    assert RogueState().latched is False
    assert RogueState().asking is False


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


def test_an_observation_after_a_gap_still_updates_the_latch_and_only_the_interval_is_lost() -> None:
    held = observe(RogueState(), result(1.0), 0.0, P)
    released = observe(held, result(0.0), 5000.0, P)  # a gap
    assert (released.run_s, released.asked_s) == (0.0, 0.0)  # the interval is not counted ...
    assert (released.latched, released.asking) == (False, False)  # ... the demand is read
    cold = observe(RogueState(), result(0.0), 0.0, P)
    set_now = observe(cold, result(1.0), 5000.0, P)
    assert (set_now.run_s, set_now.asked_s) == (0.0, 0.0)
    assert (set_now.latched, set_now.asking) == (True, True)
    after = observe(set_now, result(0.9), 5060.0, P)  # the next interval counts as it was found
    assert (after.run_s, after.asked_s) == (60.0, 60.0)


def test_an_observation_after_a_clock_gone_back_still_updates_the_latch() -> None:
    held = observe(RogueState(), result(1.0), 100.0, P)
    held = observe(held, result(1.0), 160.0, P)
    assert (held.run_s, held.asked_s) == (60.0, 60.0)
    released = observe(held, result(0.0), 30.0, P)  # the clock went back
    assert (released.run_s, released.asked_s) == (60.0, 60.0)  # nothing added
    assert (released.latched, released.asking, released.last) == (False, False, 30.0)
    set_again = observe(released, result(1.0), 20.0, P)  # and back again
    assert (set_again.run_s, set_again.asked_s) == (60.0, 60.0)
    assert (set_again.latched, set_again.asking) == (True, True)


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
    assert (state.running, state.asking, state.latched) == (True, True, True)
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
        replace(P, rogue_on=0.4999),  # under the band's range
        replace(P, rogue_on=1.0001),
        replace(P, rogue_on=math.nan),
        replace(P, rogue_on="0.95"),  # type: ignore[arg-type]
        replace(P, rogue_on=True),  # type: ignore[arg-type]
        replace(P, rogue_off=-0.0001),
        replace(P, rogue_off=0.4999),  # D-30: the end ranges 0.5 – 1.0 too
        replace(P, rogue_off=1.0001),
        replace(P, rogue_off=math.nan),
        replace(P, rogue_off=None),  # type: ignore[arg-type]
        replace(P, rogue_on=0.875, rogue_off=0.875),  # the end not under the start
        replace(P, rogue_on=0.75, rogue_off=0.875),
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
