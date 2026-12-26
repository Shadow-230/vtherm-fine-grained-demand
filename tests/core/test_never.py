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

from custom_components.vtherm_fine_grained_demand.core.house import (
    HouseInput,
    HouseReason,
    HouseState,
    Outcome,
    call_of,
    decide,
)
from custom_components.vtherm_fine_grained_demand.core.never import (
    WARM_K,
    NeverCall,
    NeverState,
    never_reasons,
    observe_never,
)
from custom_components.vtherm_fine_grained_demand.core.params import (
    CheckParams,
    HouseParams,
    ZoneParams,
)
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
    wait_s=1200.0,
    reached_k=0.1,
    lasting=True,
    lasting_off=0.10,
    partial_on_k=0.3,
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
        state=ZoneState(),
    )


def run(
    inputs: Iterable[ZoneInput], params: ZoneParams = P, step: float = MINUTE
) -> list[NeverState]:
    """The never-state after each step: the zone stepped, then observed, one every ``step``."""
    zone, state = ZoneState(seen=True), NeverState()  # its first reading is past: an opening waits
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
        "opened_since",
        "warm_since",
    ]
    assert NeverState() == NeverState(
        last=None,
        no_rule=False,
        unopened=False,
        no_rule_s=0.0,
        unopened_s=0.0,
        opened_since=None,
        warm_since=None,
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


def test_a_full_demand_with_the_demand_rule_off_and_no_shortfall_cannot_ask() -> None:
    """J: demand counts as "can ask" only with ``demand_rule`` on. Demand 1.0, the shortfall
    unknown (no temperature) and the rule off: nothing can ask, so the zone is flagged."""
    off = replace(NO_LASTING, demand_rule=False)
    states = run([reading(demand=1.0)] * 125, off)
    assert states[119].no_rule_s == 7140.0
    assert first(states, NeverCall.NO_RULE) == 120
    assert never_reasons(states[-1], 1.0, HP) == (NeverCall.NO_RULE,)


def test_the_same_zone_with_the_demand_rule_on_is_not_flagged() -> None:
    states = run([reading(demand=1.0)] * 125, replace(NO_LASTING, demand_rule=True))
    assert all(NeverCall.NO_RULE not in found for found in reasons(states))
    assert states[-1].no_rule is False


@pytest.mark.parametrize("demand", [0.95, 0.97, 1.0])
def test_the_demand_rule_off_cannot_ask_by_any_demand_over_request_on(demand: float) -> None:
    off = replace(NO_LASTING, demand_rule=False)
    assert first(run([reading(demand=demand)] * 125, off), NeverCall.NO_RULE) == 120


def test_the_demand_rule_off_leaves_the_other_rules_able_to_ask() -> None:
    """The shortfall's wait and the lasting demand are not the demand rule: with a known shortfall,
    or a lasting demand, the zone is not flagged for having no rule."""
    off = replace(P, demand_rule=False)
    known = run([reading(demand=1.0, current=20.0)] * 200, off)
    assert all(NeverCall.NO_RULE not in found for found in reasons(known))
    lasting = run([reading(demand=0.5)] * 200, off)
    assert all(NeverCall.NO_RULE not in found for found in reasons(lasting))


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


@pytest.mark.parametrize("shortfall", [None, 0.3])
def test_a_zone_that_stops_asking_pauses_the_count(shortfall: float | None) -> None:
    """90 minutes asking closed, 100 minutes not asking (a request of 0, still closed, its
    shortfall unknown or 0.3 K: not warm), then asking again: the count is kept while it does not
    ask and resumes where it was."""
    quiet = [
        (60.0 * i, hand(0.0, open=False, demand=0.0, shortfall=shortfall)) for i in range(90, 190)
    ]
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


def test_a_zone_that_stops_asking_at_its_setpoint_resets_the_count_instead() -> None:
    """The twin of the pause: the same quiet spell with a shortfall of 0.0 K (warm) resets the
    count once held for ``persist_s`` (300 s here), and the zone asking again starts from zero."""
    asked = [(60.0 * i, hand()) for i in range(90)]
    quiet = [(60.0 * i, hand(0.0, open=False, demand=0.0, shortfall=0.0)) for i in range(90, 190)]
    assert feed(asked).unopened_s == 5340.0
    assert feed([*asked, *quiet[:5]]).unopened_s == 5400.0  # 240 s warm
    assert feed([*asked, *quiet[:6]]).unopened_s == 0.0  # 300 s warm
    reset = feed([*asked, *quiet])
    assert (reset.unopened, reset.unopened_s) == (False, 0.0)
    again = [(60.0 * i, hand()) for i in range(190, 221)]
    resumed = feed([*asked, *quiet, *again])
    assert resumed.unopened_s == 1800.0
    assert never_reasons(resumed, 1.0, HP) == ()


def test_a_zone_driven_to_its_setpoint_resets_the_count() -> None:
    """G0: a zone at its setpoint (its shortfall known and under the warm limit) needs no
    repair, so the count is reset once it has held ``persist_s`` (300 s here), even while its
    request is still held; it starts again from zero when the zone asks again: the flag comes
    7200 s after that."""
    quiet = reading(demand=0.0, current=21.0, opening=False)
    states = run([asking()] * 90 + [quiet] * 100 + [asking()] * 130, P)
    assert states[89].unopened_s == 5340.0
    assert states[94].unopened_s >= 5400.0  # 240 s warm: not yet
    assert states[95].unopened_s == 0.0  # 300 s warm
    assert {s.unopened_s for s in states[95:190]} == {0.0}
    assert states[189].unopened is False
    flag = first(states, NeverCall.NEVER_OPEN)
    assert flag == 190 + round(NEVER_S / 60.0)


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
    """A 420-s ON phase: open from 180 s and for 180 s more (G0: the count is reset by a spell
    counted open for the whole delay, not by one step), so the zone is not flagged."""

    def relay(minute: int) -> ZoneInput:
        return asking(opening=(minute * 60) % 600 < 420)

    states = run([relay(m) for m in range(400)], SLOW)
    assert reasons(states) == [()] * 400
    assert states[5].unopened_s == 180.0  # open from 180 s: nothing reset yet
    assert states[6].unopened_s == 0.0  # open for 180 s at 360 s: reset


def test_a_relay_on_240_s_of_600_is_open_too_briefly_and_is_flagged() -> None:
    """The negative twin: a 240-s ON phase is counted open for one step, not for the 180 s the
    count needs to be reset. The zone's cycle is long (10000 s: an OFF phase to expect of 300 s,
    over the delay), so its valve is not held through the relay's break (plan L)."""

    def relay(minute: int) -> ZoneInput:
        return asking(opening=(minute * 60) % 600 < 240, cycle_s=10000.0)

    states = run([relay(m) for m in range(400)], SLOW)
    assert first(states, NeverCall.NEVER_OPEN) is not None
    assert states[-1].unopened_s >= NEVER_S


def test_the_same_relay_on_a_short_cycle_is_held_open_long_enough_and_is_not_flagged() -> None:
    """Plan L: at a demand of 0.97 on a 600-s cycle (an OFF phase to expect of 18 s) the zone
    counted open for 180 s and 240 s is held 180 s after its relay goes off: open from 180 s to
    419 s, a spell of 240 s, which resets the count in every cycle."""

    def relay(minute: int) -> ZoneInput:
        return asking(opening=(minute * 60) % 600 < 240)

    states = run([relay(m) for m in range(400)], SLOW)
    assert reasons(states) == [()] * 400
    assert max(state.unopened_s for state in states) < NEVER_S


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
        replace(P, level_s=-1.0),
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
    opening: Callable[[float], bool],
    hours: float,
    step: float = 30.0,
    cycle_s: float | None = None,
) -> list[NeverState]:
    """A zone asking fully (demand 0.97) all the time, its relay as given, at the defaults. Its
    cycle is ``asking``'s (600 s: an OFF phase to expect of 18 s, so a zone counted open is held
    through a break under the 180-s delay, plan L) unless ``cycle_s`` says otherwise."""
    count = round(hours * 3600.0 / step) + 1
    changes = {} if cycle_s is None else {"cycle_s": cycle_s}
    inputs = [asking(opening=opening(step * index), **changes) for index in range(count)]
    return run(inputs, DEFAULT_ZONE, step)


LONG_CYCLE_S = 10000.0
"""A cycle whose OFF phase to expect, at a demand of 0.97, is 300 s: over the 180-s delay, so
nothing is held through the relay's break and the call follows the relay as before plan L."""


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
    """A relay on for 150 s of each 300 s, and for 450 s at the start of every hour (0-450 s):
    the long phase is counted open from 180 s to 450 s, a spell of more than the 180-s delay, so
    ``unopened_s`` goes back to zero at 360 s (G0: no longer one step at 180 s, and no longer a
    known limit), and the zone is never flagged — over six hours, with an hour between two
    openings."""
    states = relay_run(relay(150.0, long_on=300.0), 6)
    assert states[6].unopened_s == 180.0  # open at 180 s of the first long phase: not yet reset
    assert states[12].unopened_s == 0.0  # open for 180 s at 360 s
    assert states[120 + 12].unopened_s == 0.0  # and at 360 s of the next hour's
    assert max(state.unopened_s for state in states) < 3600.0
    assert all(NeverCall.NEVER_OPEN not in found for found in reasons(states))


def test_at_the_defaults_one_opening_only_restarts_the_count_and_the_flag_comes_later() -> None:
    """Contrast: one long phase at the start only (open at 180 s), then 150-s phases for good:
    the count restarts at that opening, so the flag comes 7200 s after it, not after the start.
    On a long cycle: the valve is not held through the relay's break (plan L)."""

    def opening(now: float) -> bool:
        return now < 300.0 or now % 300.0 < 150.0

    states = relay_run(opening, 3, cycle_s=LONG_CYCLE_S)
    flag = first(states, NeverCall.NEVER_OPEN)
    assert flag is not None
    assert states[flag].unopened_s >= NEVER_S
    assert flag * 30.0 > NEVER_S + 150.0  # counted from the last open step, 180 s in


def test_at_the_defaults_one_long_phase_then_150_s_phases_on_a_short_cycle_is_never_flagged() -> (
    None
):
    """Plan L: the same relay on a 600-s cycle at a demand of 0.97: the zone counted open from 180 s
    is held through each 150-s break (under the delay) and each phase of 150 s returns within the
    hold: it is open all along, so the count is reset and the zone never flagged."""

    def opening(now: float) -> bool:
        return now < 300.0 or now % 300.0 < 150.0

    states = relay_run(opening, 6)
    assert all(NeverCall.NEVER_OPEN not in found for found in reasons(states))
    assert max(state.unopened_s for state in states) <= 180.0


# --- G0: the count is reset by a spell counted open for the whole delay, or by a warm zone -------
#
# Written from plan-0.1 item G0 (§4, §7.1, §10.2), not from the code. At the defaults
# (``DEFAULT_ZONE``: ``opening_s`` 180 s; the warm limit 0.12 K, its own constant since plan J's
# part M) and the default ``never_s``.


def observe_all(
    results: Iterable[tuple[float, ZoneResult]],
    params: ZoneParams = DEFAULT_ZONE,
    state: NeverState | None = None,
) -> NeverState:
    """Observe hand-built results at the given times, from ``state``, at ``params``."""
    state = NeverState() if state is None else state
    for now, result in results:
        state = observe_never(state, reading(), result, params, now)
    return state


def asked_for(count: int, shortfall: float | None = 0.7, step: float = 30.0) -> list[Any]:
    """``count`` observations of a zone asking fully, closed, 0.7 K short, one every ``step``."""
    return [(step * i, hand(1.0, shortfall=shortfall)) for i in range(count)]


def warm_steps(
    shortfall: Any,
    request_: float,
    count: int,
    start: float = 150.0,
    step: float = 30.0,
    blocked: Block | None = None,
) -> list[Any]:
    """``count`` observations with the given shortfall, one every ``step`` from ``start``."""
    return [
        (start + step * i, hand(request_, shortfall=shortfall, demand=0.2, blocked=blocked))
        for i in range(count)
    ]


def test_a_relay_on_240_s_of_each_300_s_is_flagged_after_7200_s_of_asking_not_open() -> None:
    """The relay is counted open for 30 s of each cycle (from 180 s to its end), never for 180 s
    at a stretch: 240 s of each 300 s count as asking not open, so 7200 s are reached at 9000 s on
    the clock. Before G0 the one open step reset the count every cycle: never flagged."""
    states = relay_run(relay(240.0), 3, cycle_s=LONG_CYCLE_S)
    assert states[299].unopened_s == 7170.0
    assert states[300].unopened_s == 7200.0
    assert first(states, NeverCall.NEVER_OPEN) == 300
    assert reasons(states)[299] == ()


def test_a_relay_on_240_s_of_each_300_s_on_a_short_cycle_is_held_open_and_never_flagged() -> None:
    """Plan L: the same relay at a demand of 0.97 on a 600-s cycle: counted open from 180 s, held
    through each 60-s break (under the delay), back on within the hold: open all along, so the
    count is reset at 360 s and the zone never flagged — 80 % on 300 s, the owner's case."""
    states = relay_run(relay(240.0), 3)
    assert states[6].unopened_s == 180.0  # open from 180 s: nothing reset yet
    assert states[12].unopened_s == 0.0  # open for 180 s at 360 s
    assert max(state.unopened_s for state in states) <= 180.0
    assert reasons(states) == [()] * len(states)


def test_after_the_flag_a_relay_held_through_its_short_breaks_clears_it() -> None:
    """Flagged at 7200 s with the relay never on; the relay then runs 240 s of each 300 s from
    8040 s: counted open from 8220 s and held through its breaks, so the count is reset at 8400 s
    and stays reset."""

    def opening(now: float) -> bool:
        return now >= 8040.0 and (now - 8040.0) % 300.0 < 240.0

    states = relay_run(opening, 2.6)
    assert first(states, NeverCall.NEVER_OPEN) == 240
    assert NeverCall.NEVER_OPEN in reasons(states)[279]  # 8370 s
    assert all(found == () for found in reasons(states)[280:])


@pytest.mark.parametrize(
    "opening",
    [
        pytest.param(relay(20.0, 40.0), id="20 s on of 40"),
        pytest.param(relay(100.0, 150.0), id="100 s on of 150"),
        pytest.param(relay(150.0, 300.0), id="50 % on 300 s"),
        pytest.param(relay(170.0, 300.0), id="170 s on of 300"),
    ],
)
def test_a_relay_that_never_serves_the_delay_is_flagged_however_short_its_breaks(
    opening: Callable[[float], bool],
) -> None:
    """Plan L: nothing is held for an opening that never counted, so a chattering relay's zone is
    flagged as before, at its demand of 0.97 on the 600-s cycle where a break is far under the
    delay."""
    states = relay_run(opening, 2.5)
    assert first(states, NeverCall.NEVER_OPEN) == 240
    assert states[240].unopened_s == pytest.approx(NEVER_S)


@pytest.mark.parametrize(("length", "reset"), [(180.0, True), (179.0, False)])
def test_a_spell_counted_open_for_exactly_the_delay_resets_the_count_a_shorter_one_does_not(
    length: float, reset: bool
) -> None:
    results = [*asked_for(11), (330.0, hand(open=True)), (420.0, hand(open=True))]
    results.append((330.0 + length, hand(open=True)))
    state = observe_all(results)
    assert state.opened_since == 330.0
    if reset:
        assert state.unopened_s == 0.0
    else:
        assert state.unopened_s == 330.0  # 300 s asking, and the interval into the first open step


@pytest.mark.parametrize(
    "opening",
    [
        pytest.param(relay(420.0, 600.0), id="420 s of 600"),
        pytest.param(relay(1200.0, 2400.0), id="40-minute cycle at 50 %"),
        pytest.param(relay(1350.0, 2700.0), id="45-minute cycle at 50 %"),
    ],
)
def test_a_relay_zone_on_long_enough_each_cycle_is_never_flagged_over_24_hours(
    opening: Callable[[float], bool],
) -> None:
    states = relay_run(opening, 24)
    assert reasons(states) == [()] * len(states)
    assert any(state.unopened_s == 0.0 for state in states[30:])  # reset again and again
    assert max(state.unopened_s for state in states) < NEVER_S


def test_after_the_flag_one_long_on_phase_clears_it() -> None:
    """Flagged at 7200 s of asking with the relay never on; the relay then stays on from 8040 s:
    counted open from 8220 s and for 180 s more at 8400 s, when the count is reset."""

    def opening(now: float) -> bool:
        return 8040.0 <= now < 8640.0

    states = relay_run(opening, 2.6)
    assert first(states, NeverCall.NEVER_OPEN) == 240
    assert NeverCall.NEVER_OPEN in reasons(states)[279]  # 8370 s
    assert reasons(states)[280] == ()  # 8400 s
    assert all(found == () for found in reasons(states)[280:])


def test_with_no_delay_one_open_step_resets_the_count_as_before() -> None:
    state = observe_all(
        [*asked_for(3), (90.0, hand(open=True))], replace(DEFAULT_ZONE, opening_s=0.0)
    )
    assert state.unopened_s == 0.0
    assert state.opened_since == 90.0


@pytest.mark.parametrize("partial_shortfall", [True, False])
@pytest.mark.parametrize("request_", [1.0, 0.0])
@pytest.mark.parametrize(
    ("shortfall", "warm"),
    [
        (0.1, True),
        (0.1199, True),
        (0.0, True),
        (-0.5, True),
        (0.12, False),
        (0.15, False),
        (0.2, False),
        (1.0, False),
    ],
)
def test_a_zone_under_the_warm_limit_short_for_persist_s_resets_the_count_asking_or_not(
    shortfall: float, warm: bool, request_: float, partial_shortfall: bool
) -> None:
    """0.1 K held for the zone's ``persist_s`` (120 s) resets, 0.12 K does not; whatever
    ``partial_shortfall`` says, asking or not. 90 s of it resets nothing yet."""
    params = replace(DEFAULT_ZONE, partial_shortfall=partial_shortfall)
    steps = warm_steps(shortfall, request_, 5)
    asked = 240.0 if request_ == 1.0 else 150.0  # asked_for(5), then the interval of each step
    before = observe_all([*asked_for(5), *steps[:4]], params)
    assert before.unopened_s == asked
    after = observe_all([*asked_for(5), *steps], params)
    if warm:
        assert after.unopened_s == 0.0
    else:
        assert after.unopened_s == (270.0 if request_ == 1.0 else 150.0)


@pytest.mark.parametrize("reached_k", [0.0, 0.05, 0.19, 0.3, 0.5])
@pytest.mark.parametrize(("shortfall", "warm"), [(0.11, True), (0.12, False)])
def test_the_warm_limit_is_its_own_constant_and_does_not_follow_reached_k(
    shortfall: float, warm: bool, reached_k: float
) -> None:
    """M.1: the warm limit of this repair is a constant of 0.12 K (it was ``partial_off_k``): the
    one shared end ``reached_k`` is anywhere in its range and the repair behaves as before."""
    params = replace(DEFAULT_ZONE, reached_k=reached_k, wait_on_k=0.6, partial_on_k=0.6)
    state = observe_all([*asked_for(5), *warm_steps(shortfall, 1.0, 5)], params)
    assert state.unopened_s == (0.0 if warm else 270.0)


def test_a_zone_short_enough_to_begin_a_request_is_never_warm() -> None:
    """The limit is under both default starts by temperature, and over one 0.1 K step of a sensor:
    a zone that asks by its shortfall and never opens is flagged, whatever its sensor's step."""
    assert 0.1 < WARM_K < min(DEFAULT_ZONE.partial_on_k, DEFAULT_ZONE.wait_on_k)


@pytest.mark.parametrize("current", [20.85, 20.8])
def test_a_zone_asking_from_the_default_starts_that_never_opens_is_flagged(current: float) -> None:
    """0.15 K short (a half) and 0.2 K short (the wait) at a low demand, the emitter never open:
    flagged 7200 s after it began to ask, through ``step_zone``. At the former limit of 0.2 K the
    first was taken for warm and never flagged."""
    states = run([reading(demand=0.3, current=current, opening=False)] * 260, DEFAULT_ZONE, 30.0)
    assert first(states, NeverCall.NEVER_OPEN) == 244  # asking from 120 s


@pytest.mark.parametrize(("persist_s", "resets"), [(120.0, True), (150.0, False), (0.0, True)])
def test_the_warm_hold_is_the_zones_persist_s(persist_s: float, resets: bool) -> None:
    """The five warm steps span 120 s: a ``persist_s`` of 150 s is not reached; 0 resets at the
    first warm step."""
    params = replace(DEFAULT_ZONE, persist_s=persist_s)
    state = observe_all([*asked_for(5), *warm_steps(0.0, 1.0, 5)], params)
    assert state.unopened_s == (0.0 if resets else 270.0)
    if persist_s == 0.0:
        assert observe_all([*asked_for(5), *warm_steps(0.0, 1.0, 1)], params).unopened_s == 0.0


def test_the_warm_spell_follows_the_observations() -> None:
    state = NeverState()
    seen = []
    for now, shortfall in [(0.0, 0.1), (30.0, 0.0), (60.0, 0.5), (90.0, 0.1), (120.0, None)]:
        state = observe_never(state, reading(), hand(0.0, shortfall=shortfall), DEFAULT_ZONE, now)
        seen.append(state.warm_since)
    assert seen == [0.0, 0.0, None, 90.0, None]


def test_one_blip_under_the_warm_limit_resets_nothing() -> None:
    """A single reading under the limit (sensor noise) among readings above it: the count goes
    on."""
    results = [(30.0 * i, hand(1.0, shortfall=0.1 if i == 10 else 0.7)) for i in range(40)]
    state = observe_all(results)
    assert state.unopened_s == 30.0 * 39
    assert state.warm_since is None


def test_noise_around_the_warm_limit_never_resets_the_count() -> None:
    """Readings alternating 0.1 K and 0.2 K for over two hours never hold 120 s under 0.12 K:
    the zone is flagged at 7200 s of asking, not open."""
    states = []
    state = NeverState()
    for index in range(260):
        shortfall = 0.1 if index % 2 else 0.2
        state = observe_never(
            state, reading(), hand(1.0, shortfall=shortfall), DEFAULT_ZONE, 30.0 * index
        )
        states.append(state)
    assert first(states, NeverCall.NEVER_OPEN) == 240
    assert states[240].unopened_s == 7200.0


def test_sensor_readings_through_the_zone_around_the_warm_limit_reset_nothing() -> None:
    """Real readings through ``step_zone``: a setpoint of 21.0 and a sensor stepping between 20.9
    (0.1 K short, warm) and 20.8, every 30 s, for over two hours."""

    def inputs() -> list[ZoneInput]:
        return [
            asking(current=20.9 if index % 2 else 20.8, target=21.0, cycle_s=300.0)
            for index in range(260)
        ]

    states = run(inputs(), DEFAULT_ZONE, 30.0)
    assert first(states, NeverCall.NEVER_OPEN) == 240


def test_readings_held_under_the_warm_limit_through_the_zone_reset_after_persist_s() -> None:
    """The same sensor held at 21.0 (at its setpoint) from 3 minutes on: reset once held 120 s."""
    inputs = [asking(current=20.0, cycle_s=300.0)] * 6 + [asking(current=21.0, cycle_s=300.0)] * 20
    states = run(inputs, DEFAULT_ZONE, 30.0)
    assert states[5].unopened_s == 150.0
    assert states[6].unopened_s == 180.0  # 180 s: warm from here, nothing reset yet
    assert states[9].unopened_s == 270.0  # 90 s warm
    assert states[10].unopened_s == 0.0  # 120 s warm: reset


# negative


HELD_LOW = replace(DEFAULT_ZONE, request_off=0.10)
"""The defaults with the demand's request held down to 0.10, so that a floor at its setpoint at a
demand of 0.18 goes on asking."""


def floor_inputs(on_s: float, short_k: float, hours: float = 12.0) -> list[ZoneInput]:
    """A floor zone on a 30-minute cycle: 1 K short at a demand of 0.97 for its first minute,
    then ``short_k`` short at a demand of 0.18 (its full request held), its relay on for the first
    ``on_s`` of each cycle."""
    inputs = []
    for index in range(round(hours * 3600.0 / 30.0)):
        now = 30.0 * index
        first_minute = now < 90.0
        inputs.append(
            reading(
                demand=0.97 if first_minute else 0.18,
                current=20.0 if first_minute else 21.0 - short_k,
                opening=now % 1800.0 < on_s,
                cycle_s=1800.0,
            )
        )
    return inputs


@pytest.mark.parametrize("on_s", [324.0, 300.0])
def test_the_healthy_floor_at_its_setpoint_on_a_long_cycle_is_never_flagged(on_s: float) -> None:
    """Its ON phases (18 % duty) never last the 180 s of counting plus 180 s of staying open, yet
    it asks (with the full request held down to a demand of 0.10) and sits at its setpoint: a warm
    zone needs no repair."""
    states = run(floor_inputs(on_s, 0.0), HELD_LOW, 30.0)
    assert reasons(states) == [()] * len(states)
    assert sum(state.unopened for state in states) > len(states) // 2  # it did ask, not open


@pytest.mark.parametrize("on_s", [324.0, 300.0])
def test_the_same_floor_left_half_a_kelvin_short_is_flagged(on_s: float) -> None:
    states = run(floor_inputs(on_s, 0.5), DEFAULT_ZONE, 30.0)
    flag = first(states, NeverCall.NEVER_OPEN)
    assert flag is not None
    assert NEVER_S <= flag * 30.0 <= NEVER_S + 1800.0  # 7200 s of asking, not open
    assert all(NeverCall.NEVER_OPEN in found for found in reasons(states)[flag:])


@pytest.mark.parametrize("request_", [1.0, 0.0])
@pytest.mark.parametrize(
    "shortfall", [None, math.nan, math.inf, -math.inf, "0.1", False, True, 10**400, [], -(10**400)]
)
def test_an_unknown_nan_or_infinite_shortfall_resets_nothing(
    shortfall: Any, request_: float
) -> None:
    state = observe_all([*asked_for(5), *warm_steps(shortfall, request_, 20)])
    assert state.unopened_s == (120.0 + 30.0 * 20 if request_ == 1.0 else 150.0)
    assert state.warm_since is None


@pytest.mark.parametrize("request_", [1.0, 0.0])
@pytest.mark.parametrize(
    "block", [Block.STALE, Block.ZONE_OFF, Block.WINDOW_OPEN, Block.NO_DATA, Block.NO_CLOCK]
)
def test_a_blocked_zone_however_warm_resets_nothing(block: Block, request_: float) -> None:
    """Stale, off, window open, no data: its shortfall, though 0.0, says nothing of the zone's
    being warm now."""
    state = observe_all([*asked_for(5), *warm_steps(0.0, request_, 20, blocked=block)])
    assert state.unopened_s == 150.0  # the interval into the first blocked step, no more
    assert state.warm_since is None


@pytest.mark.parametrize("stored", [None, 0.0, 900.0])
def test_a_spell_cannot_go_on_with_no_observation_before_it(stored: float | None) -> None:
    """``last`` None with ``open`` True, whatever ``opened_since`` is stored: the spell starts at
    the clock (and so resets nothing)."""
    state = NeverState(last=None, unopened_s=500.0, opened_since=stored)
    after = observe_never(state, reading(), hand(open=True), DEFAULT_ZONE, 1000.0)
    assert after.opened_since == 1000.0
    assert after.unopened_s == 500.0
    assert after.last == 1000.0


def test_two_120_s_open_spells_with_a_closed_step_between_do_not_add_up() -> None:
    results = [
        *asked_for(3),  # 0, 30, 60: 60 s asking
        *[(90.0 + 30.0 * i, hand(open=True)) for i in range(5)],  # open 90 … 210
        (240.0, hand(1.0, open=False)),
        *[(270.0 + 30.0 * i, hand(open=True)) for i in range(5)],  # open 270 … 390
    ]
    state = observe_all(results)
    assert state.opened_since == 270.0
    assert state.unopened_s == 120.0  # 30 + 30 asking, then into 90, then into 270 (after 240)


@pytest.mark.parametrize(
    ("last", "clock", "continues"),
    [
        pytest.param(0.0, 900.0, True, id="an interval of exactly the gap"),
        pytest.param(0.0, 901.0, False, id="an interval over the gap"),
        pytest.param(900.0, 900.0, True, id="two observations at the same time"),
        pytest.param(1000.0, 500.0, False, id="a clock gone back"),
    ],
)
def test_a_gap_or_a_clock_gone_back_inside_a_spell_starts_it_again(
    last: float, clock: float, continues: bool
) -> None:
    """A spell stored from 0.0 that, continued, would be long enough to reset the count."""
    state = NeverState(last=last, unopened_s=500.0, opened_since=0.0)
    after = observe_never(state, reading(), hand(open=True), DEFAULT_ZONE, clock)
    if continues:
        assert (after.opened_since, after.unopened_s) == (0.0, 0.0)
    else:
        assert (after.opened_since, after.unopened_s) == (clock, 500.0)


@pytest.mark.parametrize(
    "unknown",
    [
        pytest.param(replace(hand(0.0), opening_known=False), id="opening unknown"),
        *[
            pytest.param(hand(0.0, blocked=block), id=block.value)
            for block in (Block.STALE, Block.ZONE_OFF, Block.WINDOW_OPEN, Block.NO_DATA)
        ],
    ],
)
def test_one_unknown_or_blocked_step_inside_a_spell_starts_it_again(unknown: ZoneResult) -> None:
    results = [
        (0.0, hand(open=True)),
        (30.0, hand(open=True)),
        (60.0, unknown),
        *[(90.0 + 30.0 * i, hand(open=True)) for i in range(6)],  # 90 … 240: 150 s
    ]
    state = observe_all(results, state=NeverState(unopened_s=500.0))
    assert state.opened_since == 90.0
    assert state.unopened_s == 500.0  # a spell continued from 0 would have reset it at 180 s


@pytest.mark.parametrize("opened", [1, "yes", None, 1.0, [True]])
def test_an_open_that_is_not_true_is_not_open_and_ends_the_spell(opened: Any) -> None:
    state = NeverState(last=0.0, unopened_s=500.0, opened_since=0.0)
    after = observe_never(state, reading(), hand(1.0, open=opened), DEFAULT_ZONE, 300.0)
    assert after.opened_since is None
    assert after.unopened_s == 500.0  # read as open it would have been reset: 300 s of a spell


@pytest.mark.parametrize(
    "stored", [math.nan, math.inf, -math.inf, "0", None, True, False, 10**400, 5000.0, [0.0]]
)
def test_a_stored_spell_start_that_is_not_a_time_not_later_than_now_starts_the_spell_now(
    stored: Any,
) -> None:
    state = NeverState(last=900.0, unopened_s=500.0, opened_since=stored)
    after = observe_never(state, reading(), hand(open=True), DEFAULT_ZONE, 1000.0)
    assert after.opened_since == 1000.0
    assert after.unopened_s == 500.0


def test_the_spell_follows_the_observations() -> None:
    state = NeverState()
    seen = []
    for now, opened in [(0.0, True), (30.0, True), (60.0, False), (90.0, True)]:
        state = observe_never(state, reading(), hand(0.0, open=opened), DEFAULT_ZONE, now)
        seen.append(state.opened_since)
    assert seen == [0.0, 0.0, None, 90.0]


@pytest.mark.parametrize(
    "params",
    [
        replace(DEFAULT_ZONE, opening_s=-1.0),
        replace(DEFAULT_ZONE, opening_s=math.nan),
        replace(DEFAULT_ZONE, opening_s=10**400),
        replace(DEFAULT_ZONE, reached_k=math.nan),
        replace(DEFAULT_ZONE, reached_k=0.5),  # not under partial_on_k nor wait_on_k
        replace(DEFAULT_ZONE, reached_k=0.51),  # out of range
        replace(DEFAULT_ZONE, reached_k=True),  # type: ignore[arg-type]
        replace(DEFAULT_ZONE, demand_rule=1),  # type: ignore[arg-type]
    ],
)
def test_wrong_zone_parameters_leave_a_state_with_a_spell_unchanged(params: ZoneParams) -> None:
    state = NeverState(last=0.0, unopened=True, unopened_s=500.0, opened_since=0.0)
    assert observe_never(state, reading(), hand(open=True), params, 300.0) == state
    assert observe_never(state, reading(), hand(shortfall=0.0), params, 300.0) == state


@pytest.mark.parametrize("now", [math.nan, math.inf, -math.inf, "300", None, True, 10**400])
def test_no_usable_clock_leaves_a_state_with_a_spell_unchanged(now: Any) -> None:
    state = NeverState(last=0.0, unopened=True, unopened_s=500.0, opened_since=0.0)
    assert observe_never(state, reading(), hand(open=True), DEFAULT_ZONE, now) == state
    assert observe_never(state, reading(), hand(shortfall=0.0), DEFAULT_ZONE, now) == state


def decisions_whatever(never: NeverState) -> list[tuple[Outcome, HouseReason, HouseState]]:
    """A zone on a 5-minute relay cycle through the house at the defaults, its never-state
    observed all along from ``never`` and read by nothing: the house's decisions. Its cycle is long
    (10000 s), so the zone is not held through the relay's break and the house calls and stops
    by turns (plan L)."""
    zone, house, out = ZoneState(), HouseState(), []
    on = relay(240.0)
    for index in range(120):
        now = 30.0 * index
        given = asking(opening=on(now), cycle_s=LONG_CYCLE_S)
        result = step_zone(zone, given, DEFAULT_ZONE, now)
        zone = result.state
        never = observe_never(never, given, result, DEFAULT_ZONE, now)
        decision = decide(house, HouseInput((call_of(result, 1.0),)), HouseParams(), now)
        house = decision.state
        out.append((decision.outcome, decision.reason, decision.state))
    return out


@pytest.mark.parametrize(
    "fields",
    [
        pytest.param({"last": 0.0, "unopened": True, "unopened_s": 1e9}, id="long flagged"),
        pytest.param({"last": 0.0, "no_rule": True, "no_rule_s": 1e9}, id="no rule flagged"),
        pytest.param({"last": 0.0, "opened_since": math.nan}, id="nan spell"),
        pytest.param({"last": math.nan, "opened_since": 5e9, "unopened_s": -1.0}, id="garbled"),
    ],
)
def test_at_control_the_same_inputs_give_the_same_decisions_whatever_the_never_state(
    fields: dict[str, Any],
) -> None:
    """The flag is for the installer: nothing the house decides depends on it."""
    baseline = decisions_whatever(NeverState())
    assert {outcome for outcome, _, _ in baseline} >= {Outcome.HEAT, Outcome.IDLE}
    assert decisions_whatever(NeverState(**fields)) == baseline


# --- G0: the warm spell is unbroken, like the open one -------------------------------------------


@pytest.mark.parametrize(
    ("last", "clock", "continues"),
    [
        pytest.param(0.0, 900.0, True, id="an interval of exactly the gap"),
        pytest.param(0.0, 901.0, False, id="an interval over the gap"),
        pytest.param(900.0, 900.0, True, id="two observations at the same time"),
        pytest.param(1000.0, 500.0, False, id="a clock gone back"),
    ],
)
def test_a_gap_or_a_clock_gone_back_inside_a_warm_spell_starts_it_again(
    last: float, clock: float, continues: bool
) -> None:
    """A warm spell stored from 0.0 that, continued, would be long enough to reset the count."""
    state = NeverState(last=last, unopened_s=500.0, warm_since=0.0)
    after = observe_never(state, reading(), hand(0.0, shortfall=0.0), DEFAULT_ZONE, clock)
    if continues:
        assert (after.warm_since, after.unopened_s) == (0.0, 0.0)
    else:
        assert (after.warm_since, after.unopened_s) == (clock, 500.0)


@pytest.mark.parametrize(
    "unknown",
    [
        pytest.param(hand(0.0, shortfall=None), id="shortfall unknown"),
        pytest.param(hand(0.0, shortfall=math.nan), id="shortfall nan"),
        *[
            pytest.param(hand(0.0, shortfall=0.0, blocked=block), id=block.value)
            for block in (Block.STALE, Block.ZONE_OFF, Block.WINDOW_OPEN, Block.NO_DATA)
        ],
        pytest.param(hand(0.0, shortfall=0.5), id="not warm"),
    ],
)
def test_one_unknown_blocked_or_not_warm_step_inside_a_warm_spell_starts_it_again(
    unknown: ZoneResult,
) -> None:
    warm = hand(0.0, shortfall=0.0)
    results = [
        (0.0, warm),
        (30.0, warm),
        (60.0, warm),
        (90.0, unknown),
        *[(120.0 + 30.0 * i, warm) for i in range(4)],  # 120 … 210: 90 s, not 120 s
    ]
    state = observe_all(results, state=NeverState(unopened_s=500.0))
    assert state.warm_since == 120.0
    assert state.unopened_s == 500.0  # a spell continued from 0 would have reset it at 120 s
    after = observe_all([(240.0, warm)], state=state)
    assert (after.warm_since, after.unopened_s) == (120.0, 0.0)


@pytest.mark.parametrize("stored", [None, 0.0, 900.0])
def test_a_warm_spell_cannot_go_on_with_no_observation_before_it(stored: float | None) -> None:
    state = NeverState(last=None, unopened_s=500.0, warm_since=stored)
    after = observe_never(state, reading(), hand(0.0, shortfall=0.0), DEFAULT_ZONE, 1000.0)
    assert after.warm_since == 1000.0
    assert after.unopened_s == 500.0


@pytest.mark.parametrize(
    "stored", [math.nan, math.inf, -math.inf, "0", None, True, False, 10**400, 5000.0, [0.0]]
)
def test_a_stored_warm_start_that_is_not_a_time_not_later_than_now_starts_the_spell_now(
    stored: Any,
) -> None:
    state = NeverState(last=900.0, unopened_s=500.0, warm_since=stored)
    after = observe_never(state, reading(), hand(0.0, shortfall=0.0), DEFAULT_ZONE, 1000.0)
    assert after.warm_since == 1000.0
    assert after.unopened_s == 500.0


@pytest.mark.parametrize(
    "params",
    [
        replace(DEFAULT_ZONE, persist_s=-1.0),
        replace(DEFAULT_ZONE, persist_s=math.nan),
        replace(DEFAULT_ZONE, persist_s=10**400),
    ],
)
def test_a_wrong_persist_s_leaves_a_state_with_a_warm_spell_unchanged(params: ZoneParams) -> None:
    state = NeverState(last=0.0, unopened=True, unopened_s=500.0, warm_since=0.0)
    assert observe_never(state, reading(), hand(0.0, shortfall=0.0), params, 300.0) == state


@pytest.mark.parametrize("noise", [(0.0,), (0.0, 0.1, -0.1), (0.1, -0.1)])
def test_the_healthy_floor_with_a_noisy_sensor_is_never_flagged(noise: tuple[float, ...]) -> None:
    """At its setpoint, its reading 0.1 K either side: always under the warm limit."""
    inputs = [
        replace(given, current=21.0 + noise[index % len(noise)])
        for index, given in enumerate(floor_inputs(300.0, 0.0))
    ]
    states = run(inputs, HELD_LOW, 30.0)
    assert reasons(states) == [()] * len(states)
    assert sum(state.unopened for state in states) > len(states) // 2  # it did ask, not open


def test_the_healthy_floor_is_reset_once_it_has_held_persist_s_at_its_setpoint() -> None:
    states = run(floor_inputs(324.0, 0.0), HELD_LOW, 30.0)
    assert states[3].unopened_s == 90.0  # 1 K short for the first minute, warm from 90 s on
    assert states[6].unopened_s == 180.0  # 90 s warm: not yet reset
    assert states[7].unopened_s == 0.0  # 120 s warm, at 210 s: reset


def test_a_valve_open_at_the_first_reading_only_restarts_the_count_once() -> None:
    """The first reading counts an open valve open at once (item G): a relay on 240 s of each 300 s
    is open for 240 s then, once; it is flagged all the same, one cycle later than otherwise. On a
    long cycle: the valve is not held through the relay's break (plan L)."""
    flagged_at = flagged_when(LONG_CYCLE_S)
    assert flagged_at is not None
    assert 9000.0 < flagged_at <= 9300.0


def flagged_when(cycle_s: float) -> float | None:
    """When a zone asking fully on a relay on 240 s of each 300 s, its first reading in the ON
    phase, is first flagged "never open"; None if it is not within 400 steps of 30 s."""
    zone, state = ZoneState(), NeverState()
    on = relay(240.0)
    for index in range(400):
        now = 30.0 * index
        given = asking(opening=on(now), cycle_s=cycle_s)
        result = step_zone(zone, given, DEFAULT_ZONE, now)
        zone = result.state
        state = observe_never(state, given, result, DEFAULT_ZONE, now)
        if NeverCall.NEVER_OPEN in never_reasons(state, 1.0, HP):
            return now
    return None


def test_a_valve_open_at_the_first_reading_is_held_through_its_short_breaks_and_not_flagged() -> (
    None
):
    """Plan L: the zone counted at its first reading, on a 600-s cycle at a demand of 0.97 (an OFF
    phase to expect of 18 s), is held through each 60-s break and is open all along: never
    flagged. (The plan's rule 1 counts the first reading's opening; see the report.)"""
    assert flagged_when(600.0) is None
