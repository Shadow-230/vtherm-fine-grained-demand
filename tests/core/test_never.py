"""A zone that can never call: nothing of it can be read, or it asks without ever being open. It is
flagged for the installer; the flag changes no decision.

Written from the rule, not from the code. ``P`` has no valve time, so a zone reported open is open;
the cases judge the default ``never_s`` of 7200 s. One step a minute from 0 unless a case says
otherwise, so every total is a whole number of seconds.
"""

from __future__ import annotations

import dataclasses
import math
import random
from collections.abc import Callable, Iterable, Sequence
from dataclasses import replace
from typing import Any

import pytest

from custom_components.vtherm_zone_boiler_demand.core.house import (
    HouseInput,
    HouseReason,
    HouseState,
    Outcome,
    ZoneCall,
    decide,
)
from custom_components.vtherm_zone_boiler_demand.core.never import (
    NeverCall,
    NeverState,
    never_reasons,
    observe_never,
)
from custom_components.vtherm_zone_boiler_demand.core.params import (
    CheckParams,
    HouseParams,
    Way,
    ZoneParams,
    ZoneSettings,
)
from custom_components.vtherm_zone_boiler_demand.core.reading import wanted_of
from custom_components.vtherm_zone_boiler_demand.core.rogue import GAP_S
from custom_components.vtherm_zone_boiler_demand.core.zone import (
    Block,
    ZoneInput,
    ZoneResult,
    ZoneState,
    step_zone,
)

P = ZoneParams(opening_s=0.0)
SLOW = ZoneParams(opening_s=180.0)
HP = CheckParams()
NEVER_S = 7200.0
MINUTE = 60.0


def reading(**changes: Any) -> ZoneInput:
    """A zone on a relay that may heat, heard, 1 K short, asking for 20 %; its emitter open."""
    values: dict[str, Any] = {
        "heating_allowed": True,
        "window_open": False,
        "fresh": True,
        "demand": 0.2,
        "current": 20.0,
        "target": 21.0,
        "opening": True,
        "cycle_s": 600.0,
        "cooling": False,
        "relay": True,
        **changes,
    }
    values.setdefault("wanted", wanted_of(values["demand"], True, None))
    return ZoneInput(**values)


def asking(**changes: Any) -> ZoneInput:
    """A zone asking for nearly all of its heat with its emitter closed."""
    return reading(**{"demand": 0.97, "opening": False, **changes})


def nothing(**changes: Any) -> ZoneInput:
    """A zone whose thermostat gives no request where there should be one."""
    return reading(**{"demand": None, **changes})


def hand(
    demand: Any = 0.97,
    *,
    open: Any = False,
    shortage: Any = None,
    blocked: Block | None = None,
    unsure: bool = False,
) -> ZoneResult:
    """A zone's result built by hand to isolate the observation."""
    return ZoneResult(
        blocked=blocked,
        demand=demand,
        shortage_k=shortage,
        open=open,
        open_now=open,
        open_since=None,
        opening_known=True,
        opening=False,
        held_open=False,
        counts=open,
        resting=False,
        gone=False,
        unsure=unsure,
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
        state = observe_never(state, result, params, now)
        zone = result.state
        states.append(state)
    return states


def reasons(states: Sequence[NeverState], params: CheckParams = HP) -> list[tuple[NeverCall, ...]]:
    return [never_reasons(state, params) for state in states]


def first(states: Sequence[NeverState], call: NeverCall) -> int | None:
    for index, found in enumerate(reasons(states)):
        if call in found:
            return index
    return None


def feed(results: Sequence[tuple[float, ZoneResult]]) -> NeverState:
    """Observe hand-built results at the given times."""
    state = NeverState()
    for now, result in results:
        state = observe_never(state, result, P, now)
    return state


# -- the contract's names ----------------------------------------------------------------------


def test_the_calls_are_exactly_the_two_of_the_contract() -> None:
    assert [call.value for call in NeverCall] == ["no_rule", "never_open"]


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
    assert never_reasons(NeverState(), HP) == ()


# -- nothing to read -------------------------------------------------------------------------------


def test_a_zone_without_a_request_is_flagged_at_7200_seconds_not_at_7140() -> None:
    states = run([nothing()] * 125)
    assert states[119].no_rule_s == 7140.0
    assert states[120].no_rule_s == 7200.0
    assert reasons(states)[119] == ()
    assert reasons(states)[120:] == [(NeverCall.NO_RULE,)] * 5


@pytest.mark.parametrize("demand", [math.nan, math.inf, "0.97", True, None, 10**400, -0.5, 1.5, 45])
def test_a_wrong_request_is_none_and_never_an_asking_one(demand: Any) -> None:
    states = run([reading(demand=demand, opening=False)] * 125)
    assert first(states, NeverCall.NO_RULE) == 120
    assert not any(state.unopened for state in states)


@pytest.mark.parametrize(
    "given",
    [
        reading(demand=0.0),
        reading(demand=0.05),
        reading(demand=1.0),
        reading(demand=1.0, current=21.0),
        nothing(wanted=True),
        nothing(wanted=False),
    ],
    ids=["asks for nothing", "5 %", "100 %", "at its setpoint", "on, no percentage", "off, none"],
)
def test_a_zone_that_can_be_read_is_never_flagged_for_it(given: ZoneInput) -> None:
    states = run([given] * 200)
    assert all(NeverCall.NO_RULE not in found for found in reasons(states))
    assert (states[-1].no_rule, states[-1].no_rule_s) == (False, 0.0)


@pytest.mark.parametrize("demand", [0.0, 0.2, 1.0])
def test_any_request_restarts_the_count(demand: float) -> None:
    """The request then lost again stands for 2 min; the count goes on from there."""
    states = run([nothing()] * 100 + [reading(demand=demand)] + [nothing()] * 130)
    assert states[99].no_rule_s == 5940.0
    assert (states[100].no_rule, states[100].no_rule_s) == (False, 0.0)
    assert states[103].no_rule is True  # 2 min after the request was lost
    assert first(states, NeverCall.NO_RULE) == 103 + 120


BLOCKS: dict[str, dict[str, Any]] = {
    "zone off": {"heating_allowed": False},
    "window open": {"window_open": True},
    "cooling": {"cooling": True},
}


@pytest.mark.parametrize("block", list(BLOCKS))
def test_a_zone_that_is_not_running_pauses_the_count_of_nothing_to_read(block: str) -> None:
    """90 minutes without a request, 100 minutes not running, then running again: the 90 minutes
    are kept, not added to and not cleared; the flag comes 30 minutes after the zone runs again."""
    states = run([nothing()] * 90 + [nothing(**BLOCKS[block])] * 100 + [nothing()] * 40)
    assert states[89].no_rule_s == 5340.0
    assert [s.no_rule_s for s in states[90:190]] == [5400.0] * 100
    assert [s.no_rule for s in states[90:190]] == [False] * 100
    assert first(states, NeverCall.NO_RULE) == 220


def test_a_zone_never_running_is_not_flagged() -> None:
    for block in (*BLOCKS.values(), {"fresh": False}):
        for given in (nothing(**block), asking(**block)):
            states = run([given] * 200)
            assert reasons(states) == [()] * 200


@pytest.mark.parametrize(
    ("given", "call"),
    [(nothing, NeverCall.NO_RULE), (asking, NeverCall.NEVER_OPEN)],
    ids=["nothing to read", "never open"],
)
def test_a_silent_thermometer_pauses_both_counts(
    given: Callable[..., ZoneInput], call: NeverCall
) -> None:
    """90 minutes counted, 100 minutes silent, heard again: the flag comes 30 minutes later."""
    states = run([given()] * 90 + [given(fresh=False)] * 100 + [given()] * 40)
    counts = [state.no_rule_s + state.unopened_s for state in states]
    assert counts[89] == 5340.0
    assert counts[90:190] == [5400.0] * 100
    assert first(states, call) == 220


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


@pytest.mark.parametrize("shortage", [None, 0.3])
def test_a_zone_that_stops_asking_pauses_the_count(shortage: float | None) -> None:
    """90 minutes asking closed, 100 minutes not asking (a request of 0, still closed, its
    shortage unknown or 0.3 K: not warm), then asking again: the count is kept while it does not
    ask and resumes where it was."""
    quiet = [(60.0 * i, hand(0.0, shortage=shortage)) for i in range(90, 190)]
    asked = [(60.0 * i, hand()) for i in range(90)]
    state = feed(asked)
    assert state.unopened_s == 5340.0
    paused = feed([*asked, *quiet])
    assert (paused.unopened, paused.unopened_s) == (False, 5400.0)
    again = [(60.0 * i, hand()) for i in range(190, 221)]
    assert feed([*asked, *quiet, *again[:30]]).unopened_s == 7140.0
    resumed = feed([*asked, *quiet, *again])
    assert resumed.unopened_s == 7200.0
    assert never_reasons(resumed, HP) == (NeverCall.NEVER_OPEN,)


def test_a_zone_that_stops_asking_at_its_setpoint_resets_the_count_instead() -> None:
    """The twin of the pause: the same quiet spell with a shortage of 0.0 K (warm) resets the
    count once held for 2 min, and the zone asking again starts from zero."""
    asked = [(60.0 * i, hand()) for i in range(90)]
    quiet = [(60.0 * i, hand(0.0, shortage=0.0)) for i in range(90, 190)]
    assert feed(asked).unopened_s == 5340.0
    assert feed([*asked, *quiet[:2]]).unopened_s == 5400.0  # 60 s warm
    assert feed([*asked, *quiet[:3]]).unopened_s == 0.0  # 120 s warm
    reset = feed([*asked, *quiet])
    assert (reset.unopened, reset.unopened_s) == (False, 0.0)
    again = [(60.0 * i, hand()) for i in range(190, 221)]
    resumed = feed([*asked, *quiet, *again])
    assert resumed.unopened_s == 1800.0
    assert never_reasons(resumed, HP) == ()


def test_a_zone_driven_to_its_setpoint_resets_the_count() -> None:
    """A zone at its setpoint needs no repair, so the count is reset once it has been there for
    2 min; it starts again from zero when the zone asks again: the flag comes 7200 s after."""
    quiet = reading(demand=0.0, current=21.0, opening=False)
    states = run([asking()] * 90 + [quiet] * 100 + [asking()] * 130, P)
    assert states[89].unopened_s == 5340.0
    assert states[91].unopened_s >= 5400.0  # 60 s warm: not yet
    assert {s.unopened_s for s in states[92:190]} == {0.0}  # 120 s warm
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


@pytest.mark.parametrize(
    ("demand", "asks"),
    [(0.0, False), (0.01, False), (0.0999, False), (0.1, True), (0.2, True), (1.0, True)],
)
def test_a_request_under_ten_percent_is_not_asking(demand: float, asks: bool) -> None:
    states = run([reading(demand=demand, opening=False)] * 125)
    assert {state.unopened for state in states} == {asks}
    assert first(states, NeverCall.NEVER_OPEN) == (120 if asks else None)
    assert states[-1].unopened_s == (7440.0 if asks else 0.0)


@pytest.mark.parametrize("demand", [math.nan, math.inf, -math.inf, True, "1", None, 10**400, -1.0])
def test_a_wrong_request_in_a_result_is_not_asking(demand: Any) -> None:
    state = feed([(60.0 * i, hand(demand, shortage=0.5)) for i in range(150)])
    assert (state.unopened, state.unopened_s) == (False, 0.0)
    assert never_reasons(state, HP) == ()


@pytest.mark.parametrize("opened", [True, 1, "yes"])
def test_only_a_true_open_counts_as_open(opened: Any) -> None:
    """A result's ``open`` is a bool by contract; anything that is not True does not restart the
    count (nothing wrong is read as open)."""
    results = [(60.0 * i, hand(open=False)) for i in range(100)]
    results.append((6000.0, hand(open=opened)))
    state = feed(results)
    if opened is True:
        assert state.unopened_s == 0.0
    else:
        assert state.unopened_s == 6000.0


def test_the_slow_zone_with_a_150_second_on_phase_is_never_open() -> None:
    """A relay on for 150 s of every 600 s, a 180-s opening delay: the zone is never open
    long enough, so asking all day it is flagged."""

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
    """A 420-s ON phase: open from 180 s and for 2 min more, so the zone is not flagged."""

    def relay(minute: int) -> ZoneInput:
        return asking(opening=(minute * 60) % 600 < 420)

    states = run([relay(m) for m in range(400)], SLOW)
    assert reasons(states) == [()] * 400
    assert states[4].unopened_s == 180.0  # open from 180 s: nothing reset yet
    assert states[5].unopened_s == 0.0  # open for 120 s at 300 s: reset


def test_a_relay_on_240_s_of_600_is_open_too_briefly_and_is_flagged() -> None:
    """The negative twin: a 240-s ON phase is open for a minute, not for the 2 min the count needs
    to be reset. The cycle is long (10000 s: an OFF phase to expect of 300 s, over the valve
    time), so the actuator does not outlast the relay's break."""

    def relay(minute: int) -> ZoneInput:
        return asking(opening=(minute * 60) % 600 < 240, cycle_s=10000.0)

    states = run([relay(m) for m in range(400)], SLOW)
    assert first(states, NeverCall.NEVER_OPEN) is not None
    assert states[-1].unopened_s >= NEVER_S


def test_the_same_relay_on_a_short_cycle_stays_open_long_enough_and_is_not_flagged() -> None:
    """At 97 % on a 600-s cycle (an OFF phase to expect of 18 s) the actuator outlasts the break
    for 180 s: open from 180 s to 419 s, which resets the count in every cycle."""

    def relay(minute: int) -> ZoneInput:
        return asking(opening=(minute * 60) % 600 < 240)

    states = run([relay(m) for m in range(400)], SLOW)
    assert reasons(states) == [()] * 400
    assert max(state.unopened_s for state in states) < NEVER_S


@pytest.mark.parametrize(
    ("demand", "flagged"), [(0.2, False), (0.17, False), (0.12, True), (0.105, True)]
)
def test_a_floor_on_a_30_minute_cycle_is_flagged_only_where_it_opens_for_seconds(
    demand: float, flagged: bool
) -> None:
    """Its valve time is 180 s: at 20 % it is on for 360 s, the last 180 of them open; at 12 % it
    is on for 216 s and open for the last 36."""
    states = run(
        [
            reading(demand=demand, opening=10.0 * i % 1800.0 < 1800.0 * demand, cycle_s=1800.0)
            for i in range(1080)
        ],
        SLOW,
        10.0,
    )
    assert (first(states, NeverCall.NEVER_OPEN) is not None) is flagged


# -- more than one reason ------------------------------------------------------------------------


def test_the_reasons_come_in_the_enums_order() -> None:
    both = NeverState(last=0.0, no_rule_s=NEVER_S, unopened_s=NEVER_S)
    assert never_reasons(both, HP) == (NeverCall.NO_RULE, NeverCall.NEVER_OPEN)
    assert never_reasons(NeverState(no_rule_s=NEVER_S), HP) == (NeverCall.NO_RULE,)


@pytest.mark.parametrize(
    ("never_s", "spent", "flagged"),
    [(7200.0, 7199.0, False), (7200.0, 7200.0, True), (600.0, 599.0, False), (600.0, 600.0, True)],
)
def test_the_threshold_follows_its_parameter(never_s: float, spent: float, flagged: bool) -> None:
    house = replace(HP, never_s=never_s)
    both = NeverState(no_rule_s=spent, unopened_s=spent)
    assert (never_reasons(both, house) != ()) is flagged


def test_a_zone_asking_has_something_to_read() -> None:
    """The two counts never overlap."""
    states = run([asking()] * 200, P)
    assert all(not (state.no_rule and state.unopened) for state in states)
    assert all(state.no_rule_s == 0.0 for state in states)


# -- the intervals: a gap is not counted -----------------------------------------------------------


UNREAD = hand(None, blocked=Block.NO_DATA)


def test_an_interval_of_900_seconds_is_counted_and_one_of_901_is_not() -> None:
    state = feed(
        [
            (0.0, UNREAD),
            (900.0, UNREAD),
        ]
    )
    assert state.no_rule_s == 900.0
    after_gap = observe_never(state, UNREAD, P, 1801.0)
    assert after_gap.no_rule_s == 900.0  # 901 s: a gap
    assert after_gap.last == 1801.0
    again = observe_never(after_gap, UNREAD, P, 2701.0)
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
    back = observe_never(state, hand(), P, 30.0)
    assert (back.unopened_s, back.last) == (240.0, 30.0)
    after = observe_never(back, hand(), P, 90.0)
    assert after.unopened_s == 300.0


def test_the_gap_is_the_rogue_ones() -> None:
    assert GAP_S == 900.0


# -- wrong input: nothing wrong is flagged, nothing raises -------------------------------------


@pytest.mark.parametrize("now", [math.nan, math.inf, -math.inf, "0", None, True, False, 10**400])
def test_no_usable_clock_leaves_the_state_unchanged(now: Any) -> None:
    state = run([asking()] * 5, P)[-1]
    assert observe_never(state, hand(), P, now) == state
    assert observe_never(NeverState(), hand(), P, now) == NeverState()


WRONG_ZONE = [
    replace(SLOW, opening_s=value)  # type: ignore[arg-type]
    for value in (-1.0, 600.1, math.nan, math.inf, True, "180", None, 10**400)
]


@pytest.mark.parametrize("params", WRONG_ZONE, ids=str)
def test_wrong_zone_parameters_leave_the_state_unchanged(params: ZoneParams) -> None:
    state = run([asking()] * 5, P)[-1]
    assert observe_never(state, hand(), params, 600.0) == state
    assert observe_never(NeverState(), hand(), params, 600.0) == NeverState()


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
    assert never_reasons(flagged, HP) == (NeverCall.NO_RULE, NeverCall.NEVER_OPEN)  # control
    assert never_reasons(flagged, house) == ()
    assert never_reasons(NeverState(), house) == ()


def test_a_huge_time_is_not_a_clock_and_a_huge_total_does_not_raise() -> None:
    state = run([asking()] * 3, P)[-1]
    assert observe_never(state, hand(), P, 10**400) == state
    assert never_reasons(NeverState(no_rule_s=1e308, unopened_s=1e308), HP) == (
        NeverCall.NO_RULE,
        NeverCall.NEVER_OPEN,
    )


def test_the_input_state_is_never_changed() -> None:
    state = run([asking()] * 5, P)[-1]
    before = replace(state)
    observe_never(state, hand(), P, 600.0)
    never_reasons(state, HP)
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
            wanted=_pick(rng, [True, True, False, None]),
            cooling=_pick(rng, [False, False, False, True]),
            relay=_pick(rng, [True, False]),
        )
        now = 60.0 * step if rng.random() > 0.01 else rng.choice([*GARBLE, 30.0, 5.0])
        result = step_zone(zone, given, P, now)
        zone = result.state
        after = observe_never(state, result, P, now)
        assert after.no_rule_s >= state.no_rule_s - 1e-9 or after.no_rule_s == 0.0
        assert after.unopened_s >= state.unopened_s - 1e-9 or after.unopened_s == 0.0
        assert after.no_rule_s >= 0.0
        assert after.unopened_s >= 0.0
        assert not (after.no_rule and after.unopened)
        assert never_reasons(after, HP) is not None
        state = after


# -- a relay against the default valve time of 180 s ----------------------------------------------

DEFAULT_ZONE = ZoneParams()
"""The plugin's defaults, for the cases that judge them."""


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
    """A zone asking for 97 % all the time, its relay as given, at the defaults. Its cycle is
    ``asking``'s (600 s: an OFF phase to expect of 18 s, so once open long enough it stays so
    through a break under 180 s) unless ``cycle_s`` says otherwise."""
    count = round(hours * 3600.0 / step) + 1
    changes = {} if cycle_s is None else {"cycle_s": cycle_s}
    inputs = [asking(opening=opening(step * index), **changes) for index in range(count)]
    return run(inputs, DEFAULT_ZONE, step)


LONG_CYCLE_S = 10000.0
"""A cycle whose OFF phase to expect at 97 % is 300 s: the zone shuts with its relay."""


def test_at_the_defaults_a_relay_zone_whose_on_phases_never_pass_180_s_is_flagged_never_open() -> (
    None
):
    """A relay on for 150 s of each 300 s is never open long enough: the zone asks all the time and
    is never open — flagged once its asking time reaches ``never_s``."""
    states = relay_run(relay(150.0), 2.5)
    assert first(states, NeverCall.NEVER_OPEN) == 240  # 7200 s at a step of 30 s
    assert reasons(states)[239] == ()
    assert reasons(states)[240] == (NeverCall.NEVER_OPEN,)
    assert states[240].unopened_s == pytest.approx(NEVER_S)


def test_at_the_defaults_a_relay_zone_whose_on_phase_sometimes_passes_180_s_is_not_flagged() -> (
    None
):
    """A relay on for 150 s of each 300 s, and for 450 s at the start of every hour (0-450 s):
    the long phase is open from 180 s to 450 s, so the count goes back to zero at 300 s and the
    zone is never flagged — over six hours, with an hour between two openings."""
    states = relay_run(relay(150.0, long_on=300.0), 6)
    assert states[6].unopened_s == 180.0  # open at 180 s of the first long phase: not yet reset
    assert states[10].unopened_s == 0.0  # open for 120 s at 300 s
    assert states[120 + 10].unopened_s == 0.0  # and at 300 s of the next hour's
    assert max(state.unopened_s for state in states) < 3600.0
    assert all(NeverCall.NEVER_OPEN not in found for found in reasons(states))


def test_at_the_defaults_one_opening_only_restarts_the_count_and_the_flag_comes_later() -> None:
    """Contrast: one long phase at the start only (open at 180 s), then 150-s phases for good:
    the count restarts at that opening, so the flag comes 7200 s after it, not after the start."""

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
    """The same relay on a 600-s cycle at 97 %: open from 180 s, its actuator outlasts each 150-s
    break: it is open all along, so the count is reset and the zone never flagged."""

    def opening(now: float) -> bool:
        return now < 300.0 or now % 300.0 < 150.0

    states = relay_run(opening, 6)
    assert all(NeverCall.NEVER_OPEN not in found for found in reasons(states))
    assert max(state.unopened_s for state in states) <= 180.0


# -- the count is reset by a spell of being open, or by a warm zone --------------------------------
#
# Open on end for the valve time or 2 min, whichever is shorter; or under 0.12 K short for 2 min.


def observe_all(
    results: Iterable[tuple[float, ZoneResult]],
    params: ZoneParams = DEFAULT_ZONE,
    state: NeverState | None = None,
) -> NeverState:
    """Observe hand-built results at the given times, from ``state``, at ``params``."""
    state = NeverState() if state is None else state
    for now, result in results:
        state = observe_never(state, result, params, now)
    return state


def asked_for(count: int, shortage: float | None = 0.7, step: float = 30.0) -> list[Any]:
    """``count`` observations of a zone asking fully, closed, 0.7 K short, one every ``step``."""
    return [(step * i, hand(shortage=shortage)) for i in range(count)]


def warm_steps(
    shortage: Any,
    demand: float,
    count: int,
    start: float = 150.0,
    step: float = 30.0,
    blocked: Block | None = None,
) -> list[Any]:
    """``count`` observations with the given shortage, one every ``step`` from ``start``."""
    return [
        (start + step * i, hand(demand, shortage=shortage, blocked=blocked)) for i in range(count)
    ]


def test_a_relay_on_240_s_of_each_300_s_is_flagged_after_7200_s_of_asking_not_open() -> None:
    """The relay is open for the last minute of each ON phase, never for 2 min on end: 240 s of
    each 300 s count as asking not open, so 7200 s are reached at 9000 s on the clock."""
    states = relay_run(relay(240.0), 3, cycle_s=LONG_CYCLE_S)
    assert states[299].unopened_s == 7170.0
    assert states[300].unopened_s == 7200.0
    assert first(states, NeverCall.NEVER_OPEN) == 300
    assert reasons(states)[299] == ()


def test_a_relay_on_240_s_of_each_300_s_on_a_short_cycle_stays_open_and_is_never_flagged() -> None:
    """The same relay on a 600-s cycle: open from 180 s, its actuator outlasts each 60-s break:
    open all along, so the count is reset at 300 s and the zone never flagged."""
    states = relay_run(relay(240.0), 3)
    assert states[6].unopened_s == 180.0  # open from 180 s: nothing reset yet
    assert states[10].unopened_s == 0.0  # open for 120 s at 300 s
    assert max(state.unopened_s for state in states) <= 180.0
    assert reasons(states) == [()] * len(states)


def test_after_the_flag_a_relay_that_stays_open_through_its_breaks_clears_it() -> None:
    """Flagged at 7200 s with the relay never on; the relay then runs 240 s of each 300 s from
    8040 s: open from 8220 s and through its breaks, so the count is reset at 8340 s and stays
    reset."""

    def opening(now: float) -> bool:
        return now >= 8040.0 and (now - 8040.0) % 300.0 < 240.0

    states = relay_run(opening, 2.6)
    assert first(states, NeverCall.NEVER_OPEN) == 240
    assert NeverCall.NEVER_OPEN in reasons(states)[277]  # 8310 s
    assert all(found == () for found in reasons(states)[278:])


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
    """An actuator that was never open long enough outlasts nothing, so a chattering relay's zone is
    flagged, though each break is far under the valve time."""
    states = relay_run(opening, 2.5)
    assert first(states, NeverCall.NEVER_OPEN) == 240
    assert states[240].unopened_s == pytest.approx(NEVER_S)


@pytest.mark.parametrize(
    ("opening_s", "length", "reset"),
    [
        (180.0, 120.0, True),
        (180.0, 119.0, False),
        (600.0, 120.0, True),
        (600.0, 119.0, False),
        (60.0, 60.0, True),
        (60.0, 59.0, False),
    ],
)
def test_the_spell_that_resets_the_count_is_the_valve_time_or_two_minutes(
    opening_s: float, length: float, reset: bool
) -> None:
    results = [*asked_for(11), (330.0, hand(open=True)), (350.0, hand(open=True))]
    results.append((330.0 + length, hand(open=True)))
    state = observe_all(results, replace(DEFAULT_ZONE, opening_s=opening_s))
    assert state.opened_since == 330.0
    assert state.unopened_s == (0.0 if reset else 330.0)  # 330 s asking before it opened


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
    open from 8220 s and for 120 s at 8340 s, when the count is reset."""

    def opening(now: float) -> bool:
        return 8040.0 <= now < 8640.0

    states = relay_run(opening, 2.6)
    assert first(states, NeverCall.NEVER_OPEN) == 240
    assert NeverCall.NEVER_OPEN in reasons(states)[277]  # 8310 s
    assert all(found == () for found in reasons(states)[278:])  # 8340 s


def test_with_no_valve_time_one_open_step_resets_the_count() -> None:
    state = observe_all(
        [*asked_for(3), (90.0, hand(open=True))], replace(DEFAULT_ZONE, opening_s=0.0)
    )
    assert state.unopened_s == 0.0
    assert state.opened_since == 90.0


@pytest.mark.parametrize("demand", [1.0, 0.0])
@pytest.mark.parametrize(
    ("shortage", "warm"),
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
def test_a_zone_under_the_warm_limit_for_two_minutes_resets_the_count_asking_or_not(
    shortage: float, warm: bool, demand: float
) -> None:
    """0.1 K held for 120 s resets, 0.12 K does not, asking or not. 90 s of it resets nothing
    yet."""
    steps = warm_steps(shortage, demand, 5)
    asked = 240.0 if demand == 1.0 else 150.0  # asked_for(5), then the interval of each step
    before = observe_all([*asked_for(5), *steps[:4]])
    assert before.unopened_s == asked
    after = observe_all([*asked_for(5), *steps])
    if warm:
        assert after.unopened_s == 0.0
    else:
        assert after.unopened_s == (270.0 if demand == 1.0 else 150.0)


@pytest.mark.parametrize("current", [20.85, 20.8])
def test_a_zone_a_little_short_that_never_opens_is_flagged(current: float) -> None:
    states = run([reading(demand=0.3, current=current, opening=False)] * 260, DEFAULT_ZONE, 30.0)
    assert first(states, NeverCall.NEVER_OPEN) == 240


@pytest.mark.parametrize(("persist_s", "resets"), [(120.0, True), (150.0, False), (0.0, True)])
def test_the_warm_spell_is_the_zones_persist_s(persist_s: float, resets: bool) -> None:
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
    for now, shortage in [(0.0, 0.1), (30.0, 0.0), (60.0, 0.5), (90.0, 0.1), (120.0, None)]:
        state = observe_never(state, hand(0.0, shortage=shortage), DEFAULT_ZONE, now)
        seen.append(state.warm_since)
    assert seen == [0.0, 0.0, None, 90.0, None]


def test_one_blip_under_the_warm_limit_resets_nothing() -> None:
    """A single reading under the limit (sensor noise) among readings above it: the count goes
    on."""
    results = [(30.0 * i, hand(shortage=0.1 if i == 10 else 0.7)) for i in range(40)]
    state = observe_all(results)
    assert state.unopened_s == 30.0 * 39
    assert state.warm_since is None


def test_noise_around_the_warm_limit_never_resets_the_count() -> None:
    """Readings alternating 0.1 K and 0.2 K for over two hours never hold 120 s under 0.12 K:
    the zone is flagged at 7200 s of asking, not open."""
    states = []
    state = NeverState()
    for index in range(260):
        shortage = 0.1 if index % 2 else 0.2
        state = observe_never(state, hand(shortage=shortage), DEFAULT_ZONE, 30.0 * index)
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


def floor_inputs(on_s: float, short_k: float, hours: float = 12.0) -> list[ZoneInput]:
    """A floor on a 30-minute cycle: 1 K short at 97 % for its first minute, then ``short_k`` short
    at 18 %, its relay on for the first ``on_s`` of each cycle."""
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


@pytest.mark.parametrize("on_s", [270.0, 300.0])
def test_the_healthy_floor_at_its_setpoint_on_a_long_cycle_is_never_flagged(on_s: float) -> None:
    """Its ON phases never last the valve time and 2 min more, yet it asks and sits at its setpoint:
    a warm zone needs no repair."""
    states = run(floor_inputs(on_s, 0.0), DEFAULT_ZONE, 30.0)
    assert reasons(states) == [()] * len(states)
    assert sum(state.unopened for state in states) > len(states) // 2  # it did ask, not open


@pytest.mark.parametrize("on_s", [270.0, 300.0])
def test_the_same_floor_left_half_a_kelvin_short_is_flagged(on_s: float) -> None:
    states = run(floor_inputs(on_s, 0.5), DEFAULT_ZONE, 30.0)
    flag = first(states, NeverCall.NEVER_OPEN)
    assert flag is not None
    assert NEVER_S <= flag * 30.0 <= NEVER_S + 1800.0  # 7200 s of asking, not open
    assert all(NeverCall.NEVER_OPEN in found for found in reasons(states)[flag:])


@pytest.mark.parametrize("demand", [1.0, 0.0])
@pytest.mark.parametrize(
    "shortage", [None, math.nan, math.inf, -math.inf, "0.1", False, True, 10**400, [], -(10**400)]
)
def test_an_unknown_nan_or_infinite_shortage_resets_nothing(shortage: Any, demand: float) -> None:
    state = observe_all([*asked_for(5), *warm_steps(shortage, demand, 20)])
    assert state.unopened_s == (120.0 + 30.0 * 20 if demand == 1.0 else 150.0)
    assert state.warm_since is None


@pytest.mark.parametrize("demand", [1.0, 0.0])
@pytest.mark.parametrize("block", [block for block in Block if block is not Block.BAD_PARAMS])
def test_a_blocked_zone_however_warm_resets_nothing(block: Block, demand: float) -> None:
    """Its shortage, though 0.0, says nothing of the zone's being warm now."""
    state = observe_all([*asked_for(5), *warm_steps(0.0, demand, 20, blocked=block)])
    assert state.unopened_s == 150.0  # the interval into the first blocked step, no more
    assert state.warm_since is None


@pytest.mark.parametrize("stored", [None, 0.0, 900.0])
def test_a_spell_cannot_go_on_with_no_observation_before_it(stored: float | None) -> None:
    """``last`` None with ``open`` True, whatever ``opened_since`` is stored: the spell starts at
    the clock (and so resets nothing)."""
    state = NeverState(last=None, unopened_s=500.0, opened_since=stored)
    after = observe_never(state, hand(open=True), DEFAULT_ZONE, 1000.0)
    assert after.opened_since == 1000.0
    assert after.unopened_s == 500.0
    assert after.last == 1000.0


def test_two_open_spells_with_a_closed_step_between_do_not_add_up() -> None:
    results = [
        *asked_for(3),  # 0, 30, 60: 60 s asking
        *[(90.0 + 30.0 * i, hand(open=True)) for i in range(4)],  # open 90 … 180
        (210.0, hand(open=False)),
        *[(240.0 + 30.0 * i, hand(open=True)) for i in range(4)],  # open 240 … 330
    ]
    state = observe_all(results)
    assert state.opened_since == 240.0
    assert state.unopened_s == 120.0  # 30 + 30 asking, then into 90, then into 240 (after 210)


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
    after = observe_never(state, hand(open=True), DEFAULT_ZONE, clock)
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
            for block in (Block.STALE, Block.ZONE_OFF, Block.COOLING, Block.NO_DATA)
        ],
    ],
)
def test_one_unknown_or_blocked_step_inside_a_spell_starts_it_again(unknown: ZoneResult) -> None:
    results = [
        (0.0, hand(open=True)),
        (30.0, hand(open=True)),
        (60.0, unknown),
        *[(90.0 + 30.0 * i, hand(open=True)) for i in range(4)],  # 90 … 180: 90 s
    ]
    state = observe_all(results, state=NeverState(unopened_s=500.0))
    assert state.opened_since == 90.0
    assert state.unopened_s == 500.0  # a spell continued from 0 would have reset it at 120 s


@pytest.mark.parametrize("opened", [1, "yes", None, 1.0, [True]])
def test_an_open_that_is_not_true_is_not_open_and_ends_the_spell(opened: Any) -> None:
    state = NeverState(last=0.0, unopened_s=500.0, opened_since=0.0)
    after = observe_never(state, hand(open=opened), DEFAULT_ZONE, 300.0)
    assert after.opened_since is None
    assert after.unopened_s == 500.0  # read as open it would have been reset: 300 s of a spell


@pytest.mark.parametrize(
    "stored", [math.nan, math.inf, -math.inf, "0", None, True, False, 10**400, 5000.0, [0.0]]
)
def test_a_stored_spell_start_that_is_not_a_time_not_later_than_now_starts_the_spell_now(
    stored: Any,
) -> None:
    state = NeverState(last=900.0, unopened_s=500.0, opened_since=stored)
    after = observe_never(state, hand(open=True), DEFAULT_ZONE, 1000.0)
    assert after.opened_since == 1000.0
    assert after.unopened_s == 500.0


def test_the_spell_follows_the_observations() -> None:
    state = NeverState()
    seen = []
    for now, opened in [(0.0, True), (30.0, True), (60.0, False), (90.0, True)]:
        state = observe_never(state, hand(0.0, open=opened), DEFAULT_ZONE, now)
        seen.append(state.opened_since)
    assert seen == [0.0, 0.0, None, 90.0]


@pytest.mark.parametrize("params", WRONG_ZONE, ids=str)
def test_wrong_zone_parameters_leave_a_state_with_a_spell_unchanged(params: ZoneParams) -> None:
    state = NeverState(last=0.0, unopened=True, unopened_s=500.0, opened_since=0.0, warm_since=0.0)
    assert observe_never(state, hand(open=True), params, 300.0) == state
    assert observe_never(state, hand(shortage=0.0), params, 300.0) == state


@pytest.mark.parametrize("now", [math.nan, math.inf, -math.inf, "300", None, True, 10**400])
def test_no_usable_clock_leaves_a_state_with_a_spell_unchanged(now: Any) -> None:
    state = NeverState(last=0.0, unopened=True, unopened_s=500.0, opened_since=0.0)
    assert observe_never(state, hand(open=True), DEFAULT_ZONE, now) == state
    assert observe_never(state, hand(shortage=0.0), DEFAULT_ZONE, now) == state


def decisions_whatever(never: NeverState) -> list[tuple[Outcome, HouseReason, HouseState]]:
    """A zone on a 5-minute relay cycle through the house at the defaults, its never-state
    observed all along from ``never`` and read by nothing: the house's decisions. Its cycle is said
    to be long (10000 s), so it shuts with its relay and the house heats and stops by turns."""
    zone, house, out = ZoneState(), HouseState(), []
    on = relay(240.0)
    for index in range(120):
        now = 30.0 * index
        result = step_zone(zone, asking(opening=on(now), cycle_s=LONG_CYCLE_S), DEFAULT_ZONE, now)
        zone = result.state
        never = observe_never(never, result, DEFAULT_ZONE, now)
        call = ZoneCall(result, ZoneSettings(way=Way.PERCENT), power_w=1000.0)
        given = HouseInput({"hall": call}, house.heating, not house.heating, threshold_w=150.0)
        decision = decide(house, given, HouseParams(), now)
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


# -- the warm spell is unbroken, like the open one ------------------------------------------------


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
    after = observe_never(state, hand(0.0, shortage=0.0), DEFAULT_ZONE, clock)
    if continues:
        assert (after.warm_since, after.unopened_s) == (0.0, 0.0)
    else:
        assert (after.warm_since, after.unopened_s) == (clock, 500.0)


@pytest.mark.parametrize(
    "unknown",
    [
        pytest.param(hand(0.0, shortage=None), id="shortage unknown"),
        pytest.param(hand(0.0, shortage=math.nan), id="shortage nan"),
        *[
            pytest.param(hand(0.0, shortage=0.0, blocked=block), id=block.value)
            for block in (Block.STALE, Block.ZONE_OFF, Block.COOLING, Block.NO_DATA)
        ],
        pytest.param(hand(0.0, shortage=0.5), id="not warm"),
    ],
)
def test_one_unknown_blocked_or_not_warm_step_inside_a_warm_spell_starts_it_again(
    unknown: ZoneResult,
) -> None:
    warm = hand(0.0, shortage=0.0)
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
    after = observe_never(state, hand(0.0, shortage=0.0), DEFAULT_ZONE, 1000.0)
    assert after.warm_since == 1000.0
    assert after.unopened_s == 500.0


@pytest.mark.parametrize(
    "stored", [math.nan, math.inf, -math.inf, "0", None, True, False, 10**400, 5000.0, [0.0]]
)
def test_a_stored_warm_start_that_is_not_a_time_not_later_than_now_starts_the_spell_now(
    stored: Any,
) -> None:
    state = NeverState(last=900.0, unopened_s=500.0, warm_since=stored)
    after = observe_never(state, hand(0.0, shortage=0.0), DEFAULT_ZONE, 1000.0)
    assert after.warm_since == 1000.0
    assert after.unopened_s == 500.0


@pytest.mark.parametrize("noise", [(0.0,), (0.0, 0.1, -0.1), (0.1, -0.1)])
def test_the_healthy_floor_with_a_noisy_sensor_is_never_flagged(noise: tuple[float, ...]) -> None:
    """At its setpoint, its reading 0.1 K either side: always under the warm limit."""
    inputs = [
        replace(given, current=21.0 + noise[index % len(noise)])
        for index, given in enumerate(floor_inputs(300.0, 0.0))
    ]
    states = run(inputs, DEFAULT_ZONE, 30.0)
    assert reasons(states) == [()] * len(states)
    assert sum(state.unopened for state in states) > len(states) // 2  # it did ask, not open


def test_the_healthy_floor_is_reset_after_two_minutes_at_its_setpoint() -> None:
    states = run(floor_inputs(324.0, 0.0), DEFAULT_ZONE, 30.0)
    assert states[3].unopened_s == 90.0  # 1 K short for the first minute, warm from 90 s on
    assert states[6].unopened_s == 180.0  # 90 s warm: not yet reset
    assert states[7].unopened_s == 0.0  # 120 s warm, at 210 s: reset
