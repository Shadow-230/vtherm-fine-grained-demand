"""A zone that can never call: weight 0, no rule able to ask, asking without ever being open. It is
flagged for the installer; the flag changes no decision.

Written from plan-0.1 item C (§5, §6.5, §8.6), not from the code. Every limit is a draft until the
simulator (P3): the cases run at pinned zone values (the draft before D-35) and the default
``never_s`` of 7200 s. One step a minute
from 0 unless a case says otherwise, so every total is a whole number of seconds.
"""

from __future__ import annotations

import dataclasses
import math
import random
from collections.abc import Callable, Iterable, Sequence
from dataclasses import replace
from typing import Any

import pytest

from custom_components.vtherm_fine_grained_demand.core.never import (
    NeverCall,
    NeverState,
    never_reasons,
    observe_never,
)
from custom_components.vtherm_fine_grained_demand.core.params import CheckParams, ZoneParams
from custom_components.vtherm_fine_grained_demand.core.rogue import GAP_S
from custom_components.vtherm_fine_grained_demand.core.zone import (
    Block,
    Reason,
    ZoneInput,
    ZoneResult,
    ZoneState,
    step_zone,
)

P = ZoneParams(
    wait_on_k=0.5,
    wait_off_k=0.3,
    wait_s=1200.0,
    lasting=True,
    lasting_off=0.10,
    partial_on_k=0.3,
    partial_off_k=0.1,
    persist_s=300.0,
    opening_s=0.0,
    level2_shortfall_k=1.0,
    level3_shortfall_k=2.0,
    level_s=300.0,
)
"""The zone values the plan's draft started from (before D-35), pinned: the cases below judge
which rules are able to ask and when a zone is flagged, in minutes of their own."""
NO_LASTING = replace(P, lasting=False)
SLOW = replace(P, opening_s=180.0)
HP = CheckParams()
NEVER_S = 7200.0
MINUTE = 60.0


def reading(**changes: Any) -> ZoneInput:
    """A zone that may heat, fresh, with a demand of 0.2 and no temperature; emitter open."""
    base = ZoneInput(
        heating_allowed=True,
        window_open=False,
        fresh=True,
        demand=0.2,
        current=None,
        target=21.0,
        opening=True,
        cycle_s=600.0,
    )
    return replace(base, **changes)


def asking(**changes: Any) -> ZoneInput:
    """A zone asking for full heat (demand over ``request_on``) with its emitter closed."""
    return reading(**{"demand": 0.97, "opening": False, **changes})


def hand(
    request: Any = 1.0,
    *,
    open: Any = False,
    demand: float | None = 0.97,
    shortfall: float | None = None,
    blocked: Block | None = None,
) -> ZoneResult:
    """A zone's result as the house would read it, built by hand to isolate the observation."""
    return ZoneResult(
        request=request,
        reason=Reason.NONE,
        open=open,
        opening_known=True,
        grade=0,
        blocked=blocked,
        demand=demand,
        shortfall=shortfall,
        power_demand=0.0,
        waiting_s=0.0,
        settled=True,
        state=ZoneState(),
    )


def run(
    inputs: Iterable[ZoneInput], params: ZoneParams = P, step: float = MINUTE
) -> list[NeverState]:
    """The never-state after each step: the zone stepped, then observed, one every ``step``."""
    zone, state = ZoneState(), NeverState()
    states = []
    for index, given in enumerate(inputs):
        now = step * index
        result = step_zone(zone, given, params, now)
        state = observe_never(state, given, result, params, now)
        zone = result.state
        states.append(state)
    return states


def reasons(
    states: Sequence[NeverState], weight: object = 1.0, params: CheckParams = HP
) -> list[tuple[NeverCall, ...]]:
    return [never_reasons(state, weight, params) for state in states]


def first(states: Sequence[NeverState], call: NeverCall) -> int | None:
    for index, found in enumerate(reasons(states)):
        if call in found:
            return index
    return None


def feed(results: Sequence[tuple[float, ZoneResult]], given: ZoneInput | None = None) -> NeverState:
    """Observe hand-built results at the given times."""
    state = NeverState()
    for now, result in results:
        state = observe_never(state, given or reading(), result, P, now)
    return state


# -- the contract's names ----------------------------------------------------------------------


def test_the_calls_are_exactly_the_three_of_the_contract() -> None:
    assert [call.value for call in NeverCall] == ["weight_zero", "no_rule", "never_open"]


def test_the_state_has_the_contracts_fields_and_starts_empty() -> None:
    assert [f.name for f in dataclasses.fields(NeverState)] == [
        "last",
        "no_rule",
        "unopened",
        "no_rule_s",
        "unopened_s",
    ]
    assert NeverState() == NeverState(
        last=None, no_rule=False, unopened=False, no_rule_s=0.0, unopened_s=0.0
    )
    with pytest.raises(dataclasses.FrozenInstanceError):
        NeverState().no_rule = True  # type: ignore[misc]


def test_nothing_is_flagged_before_anything_is_observed() -> None:
    assert never_reasons(NeverState(), 1.0, HP) == ()


# -- weight 0 ----------------------------------------------------------------------------------


@pytest.mark.parametrize("weight", [0, 0.0, -0.0])
def test_a_weight_of_zero_is_flagged(weight: Any) -> None:
    assert never_reasons(NeverState(), weight, HP) == (NeverCall.WEIGHT_ZERO,)


@pytest.mark.parametrize(
    "weight",
    [
        *[1, 1.0, 0.5, 3.0, 1e-300, -1, math.nan, math.inf, -math.inf],
        *["0", False, True, None, 10**400, -(10**400), [], [0], {}, (0,)],
    ],
)
def test_no_other_weight_is_flagged_as_zero(weight: Any) -> None:
    """Negative: a bool, text, NaN, infinity, nothing, an int too large for a float: not a zero."""
    assert NeverCall.WEIGHT_ZERO not in never_reasons(NeverState(), weight, HP)


# -- no rule able to ask ---------------------------------------------------------------------------


def test_no_rule_is_flagged_at_7200_seconds_not_at_7140() -> None:
    states = run([reading()] * 125, NO_LASTING)
    assert states[119].no_rule_s == 7140.0
    assert states[120].no_rule_s == 7200.0
    assert reasons(states)[119] == ()
    assert reasons(states)[120] == (NeverCall.NO_RULE,)
    assert first(states, NeverCall.NO_RULE) == 120
    assert all(NeverCall.NO_RULE in found for found in reasons(states)[120:])
    assert all(NeverCall.NEVER_OPEN not in found for found in reasons(states))


@pytest.mark.parametrize(
    ("given", "params"),
    [
        pytest.param(reading(current=20.0), NO_LASTING, id="shortfall known"),
        pytest.param(reading(current=21.0), NO_LASTING, id="shortfall known, zero"),
        pytest.param(reading(demand=0.95), NO_LASTING, id="demand at request_on"),
        pytest.param(reading(demand=0.97), NO_LASTING, id="demand over request_on"),
        pytest.param(reading(demand=1.0), NO_LASTING, id="demand one"),
        pytest.param(reading(demand=0.3), P, id="lasting demand at lasting_on"),
        pytest.param(reading(demand=0.5), P, id="lasting demand over lasting_on"),
    ],
)
def test_a_zone_with_a_rule_able_to_ask_is_never_flagged_for_no_rule(
    given: ZoneInput, params: ZoneParams
) -> None:
    states = run([given] * 200, params)
    assert all(NeverCall.NO_RULE not in found for found in reasons(states))
    assert states[-1].no_rule is False
    assert states[-1].no_rule_s == 0.0


@pytest.mark.parametrize("cycle", [None, "600", math.nan, math.inf, 0, -600, True, 10**400, 6e7])
def test_a_lasting_demand_needs_a_readable_cycle(cycle: Any) -> None:
    """With the cycle unreadable the lasting demand cannot ask: flagged, not trusted."""
    states = run([reading(demand=0.3, cycle_s=cycle)] * 125, P)
    assert first(states, NeverCall.NO_RULE) == 120
    assert never_reasons(states[-1], 1.0, HP) == (NeverCall.NO_RULE,)


def test_a_lasting_demand_under_its_threshold_cannot_ask() -> None:
    states = run([reading(demand=0.29)] * 125, P)
    assert first(states, NeverCall.NO_RULE) == 120


def test_a_lasting_demand_with_lasting_off_cannot_ask() -> None:
    states = run([reading(demand=0.5)] * 125, NO_LASTING)
    assert first(states, NeverCall.NO_RULE) == 120


def test_one_step_with_the_shortfall_known_restarts_the_count() -> None:
    inputs = [reading()] * 100 + [reading(current=20.0)] + [reading()] * 130
    states = run(inputs, NO_LASTING)
    assert states[99].no_rule_s == 5940.0
    assert states[100].no_rule_s == 0.0
    assert states[100].no_rule is False
    assert states[101].no_rule_s == 0.0  # the interval after the known step was not without a rule
    assert reasons(states)[100:221] == [()] * 121
    assert reasons(states)[221] == (NeverCall.NO_RULE,)  # 7200 s after the count began at 101


BLOCKS: dict[str, dict[str, Any]] = {
    "zone off": {"heating_allowed": False},
    "window open": {"window_open": True},
    "stale": {"fresh": False},
    "no data": {"demand": None, "current": None},
}


@pytest.mark.parametrize("block", list(BLOCKS))
def test_a_zone_that_is_not_running_pauses_the_count_of_no_rule(block: str) -> None:
    """90 minutes without a rule, 100 minutes not running, then running again: the 90 minutes are
    kept, not added to and not cleared; the flag comes 30 minutes after the zone runs again."""
    inputs = [reading()] * 90 + [reading(**BLOCKS[block])] * 100 + [reading()] * 40
    states = run(inputs, NO_LASTING)
    assert states[89].no_rule_s == 5340.0
    assert [s.no_rule_s for s in states[90:190]] == [5400.0] * 100
    assert [s.no_rule for s in states[90:190]] == [False] * 100
    assert reasons(states)[:220] == [()] * 220
    assert reasons(states)[220] == (NeverCall.NO_RULE,)


def test_a_zone_never_running_is_not_flagged_for_having_no_rule() -> None:
    for block in BLOCKS.values():
        states = run([reading(**block)] * 200, NO_LASTING)
        assert reasons(states) == [()] * 200


@pytest.mark.parametrize("demand", [math.nan, math.inf, "0.97", True, None, 10**400, -0.5, 1.5, 45])
def test_a_wrong_demand_with_no_temperature_is_no_data_not_a_rule(demand: Any) -> None:
    """The demand unreadable and the shortfall unknown: the zone has no data (it does not run), so
    it is neither asking nor flagged."""
    states = run([reading(demand=demand)] * 200, NO_LASTING)
    assert reasons(states) == [()] * 200
    assert all(state.no_rule is False and state.unopened is False for state in states)


@pytest.mark.parametrize("demand", [math.nan, "0.97", True, None, 10**400, -0.5, 1.5, 45])
def test_a_wrong_demand_does_not_make_a_rule_able_to_ask(demand: Any) -> None:
    """A wrong demand with a known shortfall: the wait can ask, so no rule is missing; the wrong
    demand is not read as one over request_on either (no zone asks)."""
    states = run([reading(demand=demand, current=21.0)] * 200, NO_LASTING)
    assert all(NeverCall.NO_RULE not in found for found in reasons(states))


# -- asking without ever being open --------------------------------------------------------------


def test_never_open_is_flagged_after_7200_seconds_of_asking_not_before() -> None:
    states = run([asking()] * 125, P)
    assert states[119].unopened_s == 7140.0
    assert states[120].unopened_s == 7200.0
    assert reasons(states)[119] == ()
    assert reasons(states)[120] == (NeverCall.NEVER_OPEN,)
    assert all(NeverCall.NO_RULE not in found for found in reasons(states))


@pytest.mark.parametrize("opening", [None, "open", 1, 0, math.nan, [True]])
def test_an_opening_that_is_not_known_is_not_open(opening: Any) -> None:
    """The emitter's verdict missing or wrong: asking without being open (nothing says open)."""
    states = run([asking(opening=opening)] * 125, P)
    assert first(states, NeverCall.NEVER_OPEN) == 120


def test_one_open_step_restarts_the_count() -> None:
    inputs = [asking()] * 100 + [reading(demand=0.97, opening=True)] + [asking()] * 130
    states = run(inputs, P)
    assert states[99].unopened_s == 5940.0
    assert states[100].unopened_s == 0.0
    assert states[100].unopened is False
    assert reasons(states)[100:221] == [()] * 121
    assert reasons(states)[221] == (NeverCall.NEVER_OPEN,)


def test_a_zone_that_stops_asking_pauses_the_count() -> None:
    """90 minutes asking closed, 100 minutes not asking (a request of 0, still closed), then
    asking again: the count is kept while it does not ask and resumes where it was."""
    quiet = [(60.0 * i, hand(0.0, open=False, demand=0.0, shortfall=0.0)) for i in range(90, 190)]
    asked = [(60.0 * i, hand()) for i in range(90)]
    state = feed(asked)
    assert state.unopened_s == 5340.0
    paused = feed([*asked, *quiet])
    assert (paused.unopened, paused.unopened_s) == (False, 5400.0)
    again = [(60.0 * i, hand()) for i in range(190, 221)]
    assert feed([*asked, *quiet, *again[:30]]).unopened_s == 7140.0
    resumed = feed([*asked, *quiet, *again])
    assert resumed.unopened_s == 7200.0
    assert never_reasons(resumed, 1.0, HP) == (NeverCall.NEVER_OPEN,)


def test_a_zone_driven_to_its_setpoint_pauses_the_count_once_its_request_has_ended() -> None:
    """The zone may hold its request for a while after the demand ends: asking time keeps counting
    until the request falls, then stops; it resumes where it was."""
    quiet = reading(demand=0.0, current=21.0, opening=False)
    states = run([asking()] * 90 + [quiet] * 100 + [asking()] * 60, P)
    plateau = states[189].unopened_s
    assert 5400.0 <= plateau <= 5400.0 + GAP_S
    assert {s.unopened_s for s in states[150:190]} == {plateau}
    assert states[189].unopened is False
    flag = first(states, NeverCall.NEVER_OPEN)
    assert flag == 190 + round((NEVER_S - plateau) / 60.0)


@pytest.mark.parametrize("block", list(BLOCKS))
def test_a_zone_that_is_not_running_pauses_the_count_of_asking_without_opening(block: str) -> None:
    inputs = [asking()] * 90 + [asking(**BLOCKS[block])] * 100 + [asking()] * 40
    states = run(inputs, P)
    assert states[89].unopened_s == 5340.0
    assert [s.unopened_s for s in states[90:190]] == [5400.0] * 100
    assert reasons(states)[:220] == [()] * 220
    assert reasons(states)[220] == (NeverCall.NEVER_OPEN,)


def test_a_half_request_counts_as_asking() -> None:
    """Any request over 0 asks (the floor zone's half request included)."""
    state = feed([(60.0 * i, hand(0.5, open=False, demand=0.2)) for i in range(122)])
    assert state.unopened_s == 7260.0
    assert never_reasons(state, 1.0, HP) == (NeverCall.NEVER_OPEN,)


def test_a_zero_request_is_not_asking() -> None:
    state = feed([(60.0 * i, hand(0.0, open=False, demand=0.0, shortfall=0.0)) for i in range(150)])
    assert (state.unopened, state.unopened_s) == (False, 0.0)
    assert never_reasons(state, 1.0, HP) == ()


@pytest.mark.parametrize(
    "request_", [math.nan, math.inf, -math.inf, True, "1", None, 10**400, -1.0]
)
def test_a_wrong_request_is_not_asking(request_: Any) -> None:
    """NaN, infinity, a bool, text, nothing, an int too large for a float, a negative: not asking,
    so nothing is counted as asking without opening."""
    state = feed(
        [(60.0 * i, hand(request_, open=False, demand=0.2, shortfall=0.5)) for i in range(150)]
    )
    assert (state.unopened, state.unopened_s) == (False, 0.0)
    assert NeverCall.NEVER_OPEN not in never_reasons(state, 1.0, HP)


@pytest.mark.parametrize("opened", [True, 1, "yes"])
def test_only_a_true_open_counts_as_open(opened: Any) -> None:
    """A result's ``open`` is a bool by contract; anything that is not True does not restart the
    count (nothing wrong is read as open)."""
    results = [(60.0 * i, hand(1.0, open=False)) for i in range(100)]
    results.append((6000.0, hand(1.0, open=opened)))
    state = feed(results)
    if opened is True:
        assert state.unopened_s == 0.0
    else:
        assert state.unopened_s == 6000.0


def test_the_slow_zone_with_a_150_second_on_phase_is_never_open() -> None:
    """A relay on for 150 s of every 600 s, a 180-s opening delay: the zone is never counted open
    (the 5-minute zone of B), so asking all day it is flagged."""

    def relay(minute: int) -> ZoneInput:
        return asking(opening=(minute * 60) % 600 < 150)

    states = run([relay(m) for m in range(130)], SLOW)
    assert first(states, NeverCall.NEVER_OPEN) == 120
    assert all(NeverCall.NO_RULE not in found for found in reasons(states))


def test_the_same_relay_without_the_delay_is_open_in_each_cycle() -> None:
    def relay(minute: int) -> ZoneInput:
        return asking(opening=(minute * 60) % 600 < 150)

    states = run([relay(m) for m in range(400)], P)
    assert reasons(states) == [()] * 400
    assert max(state.unopened_s for state in states) < 600.0


def test_a_relay_on_long_enough_for_the_delay_is_counted_open() -> None:
    """A 240-s ON phase reaches the 180-s delay: open each cycle."""

    def relay(minute: int) -> ZoneInput:
        return asking(opening=(minute * 60) % 600 < 240)

    states = run([relay(m) for m in range(400)], SLOW)
    assert reasons(states) == [()] * 400


# -- more than one reason ------------------------------------------------------------------------


def test_the_reasons_come_in_the_enums_order() -> None:
    both = NeverState(last=0.0, no_rule_s=NEVER_S, unopened_s=NEVER_S)
    assert never_reasons(both, 0, HP) == (
        NeverCall.WEIGHT_ZERO,
        NeverCall.NO_RULE,
        NeverCall.NEVER_OPEN,
    )
    assert never_reasons(both, 1.0, HP) == (NeverCall.NO_RULE, NeverCall.NEVER_OPEN)
    assert never_reasons(NeverState(no_rule_s=NEVER_S), 0.0, HP) == (
        NeverCall.WEIGHT_ZERO,
        NeverCall.NO_RULE,
    )


@pytest.mark.parametrize(
    ("never_s", "spent", "flagged"),
    [(7200.0, 7199.0, False), (7200.0, 7200.0, True), (600.0, 599.0, False), (600.0, 600.0, True)],
)
def test_the_threshold_follows_its_parameter(never_s: float, spent: float, flagged: bool) -> None:
    house = replace(HP, never_s=never_s)
    both = NeverState(no_rule_s=spent, unopened_s=spent)
    assert (never_reasons(both, 1.0, house) != ()) is flagged


def test_a_zone_asking_cannot_be_without_a_rule() -> None:
    """The two spells never overlap: asking is a rule able to ask."""
    states = run([asking()] * 200, P)
    assert all(not (state.no_rule and state.unopened) for state in states)
    assert all(state.no_rule_s == 0.0 for state in states)


# -- the intervals: a gap is not counted -----------------------------------------------------------


def test_an_interval_of_900_seconds_is_counted_and_one_of_901_is_not() -> None:
    state = feed(
        [
            (0.0, hand(demand=0.2, shortfall=None, request=0.0)),
            (900.0, hand(demand=0.2, shortfall=None, request=0.0)),
        ]
    )
    assert state.no_rule_s == 900.0
    after_gap = observe_never(state, reading(), hand(demand=0.2, request=0.0), P, 1801.0)
    assert after_gap.no_rule_s == 900.0  # 901 s: a gap
    assert after_gap.last == 1801.0
    again = observe_never(after_gap, reading(), hand(demand=0.2, request=0.0), P, 2701.0)
    assert again.no_rule_s == 1800.0  # 900 s: counted


def test_the_interval_of_asking_follows_the_same_gap() -> None:
    state = feed([(0.0, hand()), (900.0, hand()), (1801.0, hand()), (2701.0, hand())])
    assert state.unopened_s == 1800.0


def test_two_observations_at_the_same_time_count_nothing() -> None:
    state = feed([(100.0, hand()), (100.0, hand())])
    assert (state.unopened_s, state.last) == (0.0, 100.0)


def test_a_clock_that_goes_back_counts_nothing_and_keeps_the_totals() -> None:
    state = feed([(60.0 * i, hand()) for i in range(5)])
    assert state.unopened_s == 240.0
    back = observe_never(state, reading(), hand(), P, 30.0)
    assert (back.unopened_s, back.last) == (240.0, 30.0)
    after = observe_never(back, reading(), hand(), P, 90.0)
    assert after.unopened_s == 300.0


def test_the_gap_is_the_rogue_ones() -> None:
    assert GAP_S == 900.0


# -- wrong input: nothing wrong is flagged, nothing raises -------------------------------------


@pytest.mark.parametrize("now", [math.nan, math.inf, -math.inf, "0", None, True, False, 10**400])
def test_no_usable_clock_leaves_the_state_unchanged(now: Any) -> None:
    state = run([asking()] * 5, P)[-1]
    assert observe_never(state, asking(), hand(), P, now) == state
    assert observe_never(NeverState(), asking(), hand(), P, now) == NeverState()


@pytest.mark.parametrize(
    "params",
    [
        replace(P, request_on=math.nan),
        replace(P, request_on=0.05, request_off=0.10),
        replace(P, weight=-1.0),
        replace(P, weight=True),  # type: ignore[arg-type]
        replace(P, lasting_on=None),  # type: ignore[arg-type]
        replace(P, settle_max_s=-1.0),
        replace(P, persist_s=10**400),
    ],
)
def test_wrong_zone_parameters_leave_the_state_unchanged(params: ZoneParams) -> None:
    state = run([asking()] * 5, P)[-1]
    assert observe_never(state, asking(), hand(), params, 600.0) == state
    assert observe_never(NeverState(), asking(), hand(), params, 600.0) == NeverState()


@pytest.mark.parametrize(
    "house",
    [
        replace(HP, never_s=1.0),
        replace(HP, never_s=599.0),
        replace(HP, never_s=86401.0),
        replace(HP, never_s=math.nan),
        replace(HP, never_s=True),  # type: ignore[arg-type]
        replace(HP, never_s=None),  # type: ignore[arg-type]
        replace(HP, never_s=10**400),
        replace(HP, rogue_share=0.0),
        replace(HP, rogue_hold_s=-1.0),
        replace(HP, rogue_min_run_s=1440000.0),  # not below the reset run
        replace(HP, rogue_reset_run_s=None),  # type: ignore[arg-type]
    ],
)
def test_wrong_check_parameters_flag_nothing(house: CheckParams) -> None:
    """Any wrong setting of the flags, a field of the rogue check included, silences them all."""
    flagged = NeverState(last=0.0, no_rule=True, unopened=True, no_rule_s=1e9, unopened_s=1e9)
    assert never_reasons(flagged, 1.0, HP) == (NeverCall.NO_RULE, NeverCall.NEVER_OPEN)  # control
    assert never_reasons(flagged, 0, house) == ()
    assert never_reasons(NeverState(), 0, house) == ()


def test_a_huge_time_is_not_a_clock_and_a_huge_total_does_not_raise() -> None:
    state = run([asking()] * 3, P)[-1]
    assert observe_never(state, asking(), hand(), P, 10**400) == state
    assert never_reasons(NeverState(no_rule_s=1e308, unopened_s=1e308), 1.0, HP) == (
        NeverCall.NO_RULE,
        NeverCall.NEVER_OPEN,
    )


def test_a_cycle_unreadable_in_the_input_is_only_a_missing_lasting_rule() -> None:
    """The cycle comes from the input, not the result; a wrong one is no lasting rule, no raise."""
    result = hand(0.0, open=True, demand=0.5)
    for cycle in (None, "600", math.nan, 10**400, True):
        state = feed([(0.0, result), (60.0, result)], reading(cycle_s=cycle))
        assert state.no_rule is True
        assert state.no_rule_s == 60.0
    state = feed([(0.0, result), (60.0, result)], reading(cycle_s=600.0))
    assert state.no_rule is False


def test_the_input_state_is_never_changed() -> None:
    state = run([asking()] * 5, P)[-1]
    before = replace(state)
    observe_never(state, asking(), hand(), P, 600.0)
    never_reasons(state, 1.0, HP)
    assert state == before


# -- a long, garbled run ------------------------------------------------------------------------

GARBLE: list[Any] = [None, math.nan, math.inf, -math.inf, "0.5", True, False, 10**400, -1, 45, []]


def _pick(rng: random.Random, clean: list[Any]) -> Any:
    """Mostly a sensible value, sometimes a wrong one."""
    return rng.choice(GARBLE) if rng.random() < 0.15 else rng.choice(clean)


def test_a_garbled_run_never_raises_and_keeps_the_invariants() -> None:
    rng = random.Random(7)
    zone, state = ZoneState(), NeverState()
    for step in range(3000):
        given = ZoneInput(
            heating_allowed=_pick(rng, [True, True, True, False]),
            window_open=_pick(rng, [False, False, False, True]),
            fresh=_pick(rng, [True, True, True, False]),
            demand=_pick(rng, [0.0, 0.2, 0.3, 0.5, 0.95, 1.0]),
            current=_pick(rng, [None, 20.0, 20.69, 21.0]),
            target=_pick(rng, [21.0, 21.0, None]),
            opening=_pick(rng, [True, False, None]),
            cycle_s=_pick(rng, [600.0, 600.0, None, 60.0]),
        )
        now = 60.0 * step if rng.random() > 0.01 else rng.choice([*GARBLE, 30.0, 5.0])
        result = step_zone(zone, given, P, now)
        zone = result.state
        after = observe_never(state, given, result, P, now)
        assert after.no_rule_s >= state.no_rule_s - 1e-9 or after.no_rule_s == 0.0
        assert after.unopened_s >= state.unopened_s - 1e-9 or after.unopened_s == 0.0
        assert after.no_rule_s >= 0.0
        assert after.unopened_s >= 0.0
        assert not (after.no_rule and after.unopened)
        assert never_reasons(after, 1.0, HP) is not None
        state = after


# --- a relay zone against the default opening (D-35: 180 s) --------------------------------------

DEFAULT_ZONE = ZoneParams()
"""The plugin's defaults, for the cases that judge them (the rest of the file is pinned)."""


def relay(
    on_s: float, cycle_s: float = 300.0, long_on: float | None = None
) -> Callable[[float], bool]:
    """The relay as a function of the time: on for the first ``on_s`` of each ``cycle_s`` — and,
    when ``long_on`` is given, for the first ``long_on`` seconds of every hour."""

    def state(now: float) -> bool:
        return now % cycle_s < on_s or (long_on is not None and now % 3600.0 < long_on)

    return state


def relay_run(
    opening: Callable[[float], bool], hours: float, step: float = 30.0
) -> list[NeverState]:
    """A zone asking fully (demand 0.97) all the time, its relay as given, at the defaults."""
    count = round(hours * 3600.0 / step) + 1
    inputs = [asking(opening=opening(step * index)) for index in range(count)]
    return run(inputs, DEFAULT_ZONE, step)


def test_at_the_defaults_a_relay_zone_whose_on_phases_never_pass_180_s_is_flagged_never_open() -> (
    None
):
    """A relay on for 150 s of each 300 s never reaches the 180-s opening delay: the zone asks
    all the time and is never open — flagged once its asking time reaches ``never_s``."""
    states = relay_run(relay(150.0), 2.5)
    assert first(states, NeverCall.NEVER_OPEN) == 240  # 7200 s at a step of 30 s
    assert reasons(states)[239] == ()
    assert reasons(states)[240] == (NeverCall.NEVER_OPEN,)
    assert states[240].unopened_s == pytest.approx(NEVER_S)


def test_at_the_defaults_a_relay_zone_whose_on_phase_sometimes_passes_180_s_is_not_flagged() -> (
    None
):
    """Today's behaviour, and a KNOWN LIMIT recorded for a later item: a brief opening resets the
    count. A relay on for 150 s of each 300 s, and for 300 s at the start of every hour: the long
    phase opens the zone for the steps after 180 s, ``unopened_s`` goes back to zero, and the
    zone, which never opens in between, is never flagged — over six hours, with an hour between
    two openings."""
    states = relay_run(relay(150.0, long_on=300.0), 6)
    assert states[6].unopened_s == 0.0  # open at 180 s of the first long phase
    assert states[120 + 6].unopened_s == 0.0  # and at 180 s of the next hour's
    assert max(state.unopened_s for state in states) < 3600.0
    assert all(NeverCall.NEVER_OPEN not in found for found in reasons(states))


def test_at_the_defaults_one_opening_only_restarts_the_count_and_the_flag_comes_later() -> None:
    """Contrast: one long phase at the start only (open at 180 s), then 150-s phases for good:
    the count restarts at that opening, so the flag comes 7200 s after it, not after the start."""

    def opening(now: float) -> bool:
        return now < 300.0 or now % 300.0 < 150.0

    states = relay_run(opening, 3)
    flag = first(states, NeverCall.NEVER_OPEN)
    assert flag is not None
    assert states[flag].unopened_s >= NEVER_S
    assert flag * 30.0 > NEVER_S + 150.0  # counted from the last open step, 180 s in
