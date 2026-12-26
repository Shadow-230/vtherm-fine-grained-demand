"""A zone held back (its switch off) joins a call and never makes one (plan 0.1 item I, part 2).

Written from plan-0.1-i.md §4, §5.2, §6 and §12.4, and the owner's decision of 2026-12-25 (no
exception: a zone switched off never starts or keeps the boiler alone, however cold it is), not from
the code. ``may_call`` False holds a zone back; anything else lets it call by itself. A held zone's
request counts only while an open free zone asks too, its power only while a free zone adds power.
Every case runs at pinned values (call on 1, off 0, persistence 300 s; the power pair 1000 / 600 W)
and asserts what ``decide`` gives: the outcome, the reason, the sums, the roles. Times are seconds.
"""

from __future__ import annotations

import math
import random
from collections.abc import Sequence
from dataclasses import replace
from typing import Any

import pytest

from custom_components.vtherm_fine_grained_demand.core.house import (
    Decision,
    HouseInput,
    HouseReason,
    HouseState,
    Outcome,
    Role,
    ZoneCall,
    call_of,
    decide,
    power_of,
    requests_of,
)
from custom_components.vtherm_fine_grained_demand.core.params import HouseParams, ZoneParams
from custom_components.vtherm_fine_grained_demand.core.zone import (
    Reason,
    ZoneInput,
    ZoneResult,
    ZoneState,
    step_zone,
)

P = HouseParams(persist_s=300.0)
POWER = replace(P, power_on_w=1000.0, power_off_w=600.0)
FRESH = HouseState()


def call(
    request: object = 0.0,
    weight: object = 1.0,
    *,
    may_call: object = True,
    open: object = True,
    opening_known: object = True,
    readable: object = True,
    power_demand: object = 0.0,
    power_w: object = None,
    reason: object = Reason.NONE,
) -> ZoneCall:
    """One zone as the house sees it, free to call unless ``may_call`` says otherwise."""
    return ZoneCall(
        request=request,
        weight=weight,
        readable=readable,
        open=open,
        opening_known=opening_known,
        power_demand=power_demand,
        power_w=power_w,
        reason=reason,
        opening=False,
        may_call=may_call,
    )


def held(request: object = 0.0, weight: object = 1.0, **changes: Any) -> ZoneCall:
    """A zone whose switch is off."""
    return call(request, weight, may_call=False, **changes)


def powering(**changes: Any) -> ZoneCall:
    """A free zone of 2000 W at a demand of 0.9 that asks nothing itself."""
    return call(0.0, power_demand=0.9, power_w=2000.0, **changes)


def house(*zones: ZoneCall) -> HouseInput:
    return HouseInput(zones=tuple(zones))


def decision(*zones: ZoneCall, params: HouseParams = P, state: HouseState = FRESH) -> Decision:
    return decide(state, house(*zones), params, 1000.0)


def steps(
    inputs: Sequence[tuple[float, Sequence[ZoneCall]]], params: HouseParams = P
) -> list[Decision]:
    state, out = FRESH, []
    for now, zones in inputs:
        result = decide(state, house(*zones), params, now)
        out.append(result)
        state = result.state
    return out


def roles(result: Decision) -> list[Role]:
    return [share.role for share in result.zones]


# -- alone, or with others held back: no heat ----------------------------------------------------


@pytest.mark.parametrize(
    ("zones", "asked"),
    [
        ([held(1.0)], [1.0]),
        ([held(1.0), held(1.0)], [1.0, 1.0]),
        ([held(1.0, 2.0)], [2.0]),  # off wins over the tick (weight 2)
        ([held(0.5), held(1.0, 2.0)], [0.5, 2.0]),
    ],
    ids=["one", "two", "ticked", "half-and-ticked"],
)
def test_zones_switched_off_never_start_the_boiler_alone(
    zones: list[ZoneCall], asked: list[float]
) -> None:
    result = decision(*zones)
    assert result.outcome is Outcome.IDLE
    assert result.reason is HouseReason.ONLY_JOINING
    assert result.weighted == 0.0
    assert result.state.heating is False
    assert roles(result) == [Role.JOINS] * len(zones)
    assert [share.asked for share in result.zones] == asked
    assert [share.weighted for share in result.zones] == [0.0] * len(zones)


def test_a_held_zone_that_asks_nothing_is_quiet_and_the_reason_is_no_requests() -> None:
    result = decision(held(0.0))
    assert (result.outcome, result.reason) == (Outcome.IDLE, HouseReason.NO_REQUESTS)
    assert roles(result) == [Role.QUIET]


@pytest.mark.parametrize("wrong", [math.nan, -1.0, 1.5, "1", None, True])
def test_a_held_zone_with_a_wrong_request_asks_nothing(wrong: object) -> None:
    result = decision(held(wrong))
    assert (result.outcome, result.reason) == (Outcome.IDLE, HouseReason.NO_REQUESTS)
    assert roles(result) == [Role.QUIET]


def test_a_held_zone_that_is_closed_or_unknown_is_still_joining_not_closed() -> None:
    """Role ``JOINS`` whether the zone is open or not: the reason it does not count is its
    switch."""
    result = decision(held(1.0, open=False), held(1.0, open=False, opening_known=False))
    assert roles(result) == [Role.JOINS, Role.JOINS]
    assert result.reason is HouseReason.ONLY_JOINING


def test_a_held_zone_that_is_unreadable_is_unreadable() -> None:
    result = decision(held(1.0, readable=False))
    assert roles(result) == [Role.UNREADABLE]
    assert result.zones[0].asked == 0.0
    assert result.reason is HouseReason.NO_ZONE_DATA


# -- beside a free zone: counted ------------------------------------------------------------------


def test_a_half_that_may_call_and_a_full_one_that_may_not_heat_together() -> None:
    result = decision(call(0.5), held(1.0))
    assert (result.outcome, result.reason) == (Outcome.HEAT, HouseReason.REQUESTS)
    assert result.weighted == pytest.approx(1.5)
    assert roles(result) == [Role.COUNTED, Role.COUNTED]
    assert [share.weighted for share in result.zones] == [0.5, 1.0]
    assert [share.asked for share in result.zones] == [0.5, 1.0]


def test_two_halves_one_of_them_held_heat_and_the_free_half_alone_does_not() -> None:
    both = decision(call(0.5), held(0.5))
    assert (both.outcome, both.weighted) == (Outcome.HEAT, 1.0)
    alone = decision(call(0.5))
    assert (alone.outcome, alone.reason) == (Outcome.IDLE, HouseReason.TOO_WEAK)


def test_a_ticked_zone_held_back_has_its_weight_beside_a_free_one() -> None:
    result = decision(call(0.5), held(1.0, 2.0))
    assert result.outcome is Outcome.HEAT
    assert result.weighted == pytest.approx(2.5)
    assert result.zones[1].weighted == 2.0


def test_call_on_two_with_a_free_one_and_a_held_one() -> None:
    two = replace(P, call_on=2.0)
    assert decision(call(1.0), held(1.0), params=two).outcome is Outcome.HEAT
    weak = decision(call(1.0), held(0.5), params=two)
    assert (weak.outcome, weak.reason) == (Outcome.IDLE, HouseReason.TOO_WEAK)
    assert decision(held(1.0), held(1.0), params=two).reason is HouseReason.ONLY_JOINING


def test_the_free_zone_ending_leaves_the_held_one_asking_alone_no_heat_at_that_step() -> None:
    first, second, third = steps(
        [(0.0, [call(0.5), held(1.0)]), (60.0, [call(0.0), held(1.0)]), (120.0, [call(0.0)])]
    )
    assert first.outcome is Outcome.HEAT
    assert (second.outcome, second.reason) == (Outcome.IDLE, HouseReason.ONLY_JOINING)
    assert second.state.heating is False
    assert roles(second) == [Role.QUIET, Role.JOINS]
    assert third.reason is HouseReason.NO_REQUESTS


def test_the_free_zone_ending_while_two_held_ones_ask_is_idle_at_that_step() -> None:
    first, second = steps(
        [(0.0, [call(1.0), held(1.0), held(0.5)]), (60.0, [call(0.0), held(1.0), held(0.5)])]
    )
    assert first.outcome is Outcome.HEAT
    assert first.weighted == pytest.approx(2.5)
    assert (second.outcome, second.reason) == (Outcome.IDLE, HouseReason.ONLY_JOINING)
    assert roles(second) == [Role.QUIET, Role.JOINS, Role.JOINS]


def test_an_open_held_zone_does_not_take_a_closed_free_one_along() -> None:
    """The free zone asks but its valve is closed; the held one is open: only an open zone that
    may call takes it along, so no heat."""
    result = decision(call(1.0, open=False), held(1.0))
    assert (result.outcome, result.reason) == (Outcome.IDLE, HouseReason.NO_OPENING)
    assert result.weighted == 0.0
    assert roles(result) == [Role.CLOSED, Role.JOINS]


def test_a_held_zone_closed_beside_an_open_free_one_is_closed_and_not_in_the_sum() -> None:
    result = decision(call(1.0), held(1.0, open=False))
    assert result.outcome is Outcome.HEAT
    assert result.weighted == 1.0
    assert roles(result) == [Role.COUNTED, Role.CLOSED]
    assert result.zones[1].weighted == 0.0
    assert result.zones[1].asked == 1.0


def test_the_free_zones_opening_unknown_is_no_heat_and_opening_unknown() -> None:
    result = decision(call(1.0, open=False, opening_known=False), held(1.0))
    assert (result.outcome, result.reason) == (Outcome.IDLE, HouseReason.OPENING_UNKNOWN)
    assert roles(result) == [Role.OPENING_UNKNOWN, Role.JOINS]


def test_the_free_zone_unreadable_is_no_heat_and_only_joining() -> None:
    result = decision(call(1.0, readable=False), held(1.0))
    assert (result.outcome, result.reason) == (Outcome.IDLE, HouseReason.ONLY_JOINING)
    assert roles(result) == [Role.UNREADABLE, Role.JOINS]


def test_a_held_zone_beside_a_free_one_that_asks_nothing_is_joining() -> None:
    result = decision(call(0.0), held(1.0))
    assert (result.outcome, result.reason) == (Outcome.IDLE, HouseReason.ONLY_JOINING)


def test_a_held_zone_does_not_take_anything_from_the_free_ones() -> None:
    free_only = decision(call(1.0), call(0.5))
    with_held = decision(call(1.0), call(0.5), held(1.0))
    assert free_only.weighted == 1.5
    assert with_held.weighted == 2.5
    assert [s.weighted for s in with_held.zones[:2]] == [s.weighted for s in free_only.zones]


# -- the pair call_on / call_off ------------------------------------------------------------------


def test_with_call_off_a_free_and_a_held_half_keep_the_call_and_the_free_half_alone_ends_it() -> (
    None
):
    params = replace(P, call_on=2.0, call_off=0.5)
    start, kept, alone, again = steps(
        [
            (0.0, [call(1.0), held(1.0)]),
            (60.0, [call(0.5), held(0.5)]),
            (120.0, [call(0.5)]),
            (180.0, [call(0.5)]),
        ],
        params,
    )
    assert (start.outcome, start.reason) == (Outcome.HEAT, HouseReason.REQUESTS)
    assert (kept.outcome, kept.reason) == (
        Outcome.HEAT,
        HouseReason.HELD,
    )  # 1.0 > 0.5: a held zone holds
    assert kept.weighted == 1.0
    assert (alone.outcome, alone.reason) == (Outcome.IDLE, HouseReason.TOO_WEAK)  # 0.5 > 0.5 no
    assert (again.outcome, again.reason) == (Outcome.IDLE, HouseReason.TOO_WEAK)


def test_a_held_zone_alone_does_not_keep_a_call_and_a_free_one_ending_ends_it() -> None:
    params = replace(P, call_off=0.0)
    first, second = steps([(0.0, [call(1.0), held(1.0)]), (60.0, [call(0.0), held(1.0)])], params)
    assert first.state.heating is True
    assert second.state.heating is False
    assert second.outcome is Outcome.IDLE


# -- the power criterion --------------------------------------------------------------------------


def test_a_held_zones_power_alone_never_starts_the_criterion() -> None:
    zones = [held(0.0, power_demand=0.9, power_w=2000.0)]
    results = steps([(t, zones) for t in (0.0, 300.0, 600.0, 3000.0)], POWER)
    for result in results:
        assert result.outcome is Outcome.IDLE
        assert result.power_w == 0.0
        assert result.power_on is False
        assert result.reason is HouseReason.ONLY_JOINING
        assert roles(result) == [Role.JOINS]
        assert result.zones[0].power_w == 0.0


def test_a_held_zones_power_counts_beside_a_free_zones_power() -> None:
    zones = [powering(), held(0.0, power_demand=0.9, power_w=2000.0)]
    first, started = steps([(0.0, zones), (300.0, zones)], POWER)
    assert first.outcome is Outcome.IDLE
    assert first.power_w == pytest.approx(3600.0)
    assert (started.outcome, started.reason) == (Outcome.HEAT, HouseReason.POWER)
    assert started.power_on is True
    assert roles(started) == [Role.POWER_ONLY, Role.POWER_ONLY]
    assert [share.power_w for share in started.zones] == [pytest.approx(1800.0)] * 2


def test_the_free_zones_power_gone_ends_the_call_at_that_step() -> None:
    zones = [powering(), held(0.0, power_demand=0.9, power_w=2000.0)]
    gone = [call(0.0, power_demand=0.0, power_w=2000.0), zones[1]]
    started, after = steps([(0.0, zones), (300.0, zones), (360.0, gone)], POWER)[1:]
    assert started.outcome is Outcome.HEAT
    assert after.outcome is Outcome.IDLE  # the criterion's own state goes on, the call does not
    assert after.power_w == 0.0
    assert after.reason is HouseReason.ONLY_JOINING
    assert roles(after) == [Role.QUIET, Role.JOINS]


def test_a_free_zone_adding_only_power_does_not_let_a_held_full_request_start_the_boiler() -> None:
    """Requests lead requests, power leads power: no free zone asks, so the held zone's full
    request is not counted, whatever the free zone's power does."""
    zones = [powering(), held(1.0)]
    results = steps([(t, zones) for t in (0.0, 120.0, 240.0)], POWER)
    for result in results:
        assert result.outcome is Outcome.IDLE
        assert result.weighted == 0.0
        assert result.reason is HouseReason.ONLY_JOINING
        assert roles(result) == [Role.POWER_ONLY, Role.JOINS]


def test_only_joining_when_the_held_zones_request_and_power_make_it_power_only() -> None:
    """§12.4: a held zone asks (request above 0) and its role is ``POWER_ONLY`` because a free
    zone adds power; nothing is called, no free zone asks: the reason is ``ONLY_JOINING``, not
    ``NO_REQUESTS``."""
    zones = [powering(), held(1.0, power_demand=0.9, power_w=2000.0)]
    result = decision(*zones, params=POWER)
    assert result.outcome is Outcome.IDLE
    assert result.weighted == 0.0
    assert roles(result) == [Role.POWER_ONLY, Role.POWER_ONLY]
    assert result.reason is HouseReason.ONLY_JOINING


def test_only_joining_is_not_said_once_the_power_criterion_calls() -> None:
    zones = [powering(), held(1.0, power_demand=0.9, power_w=2000.0)]
    first, started = steps([(0.0, zones), (300.0, zones)], POWER)
    assert first.reason is HouseReason.ONLY_JOINING
    assert (started.outcome, started.reason) == (Outcome.HEAT, HouseReason.POWER)


def test_only_joining_is_not_said_when_call_on_was_met_by_free_requests() -> None:
    zones = [
        call(1.0, power_demand=0.9, power_w=2000.0),
        held(1.0, power_demand=0.9, power_w=2000.0),
    ]
    result = decision(*zones, params=POWER)
    assert (result.outcome, result.reason) == (Outcome.HEAT, HouseReason.REQUESTS)


def test_only_joining_is_not_said_when_a_free_zone_asks_but_is_too_weak() -> None:
    result = decision(call(0.5), held(0.0))
    assert result.reason is HouseReason.TOO_WEAK


# -- the owner's decision: however cold, a zone switched off does not start the boiler alone ------


def very_cold_result(shortfall: float) -> ZoneResult:
    """A zone ``shortfall`` K below its setpoint for 10 minutes at the defaults, valve open."""
    state, result = ZoneState(), None
    for now in range(0, 601, 30):
        given = ZoneInput(True, False, True, 0.0, 21.0 - shortfall, 21.0, True, 600.0)
        result = step_zone(state, given, ZoneParams(), float(now))
        state = result.state
    assert result is not None
    return result


@pytest.mark.parametrize("shortfall", [2.0, 3.0, 5.0, 8.0])
def test_a_very_cold_zone_switched_off_alone_gets_no_heat_however_cold(shortfall: float) -> None:
    result = very_cold_result(shortfall)
    assert (result.request, result.reason) == (1.0, Reason.VERY_COLD)  # the grade is still given
    decided = decision(call_of(result, 1.0, None, False))
    assert (decided.outcome, decided.reason) == (Outcome.IDLE, HouseReason.ONLY_JOINING)
    assert roles(decided) == [Role.JOINS]
    assert decided.zones[0].reason is Reason.VERY_COLD
    assert decided.zones[0].asked == 1.0
    heavy = decision(call_of(result, 2.0, None, False))
    assert (heavy.outcome, heavy.reason) == (Outcome.IDLE, HouseReason.ONLY_JOINING)


def test_a_very_cold_zone_switched_off_keeps_its_grade_reason_and_weight_beside_a_free_one() -> (
    None
):
    result = very_cold_result(2.5)
    assert result.grade >= 2
    decided = decision(call(0.5), call_of(result, 1.0, None, False))
    assert decided.outcome is Outcome.HEAT
    assert decided.weighted == pytest.approx(1.5)
    assert roles(decided) == [Role.COUNTED, Role.COUNTED]
    assert decided.zones[1].reason is Reason.VERY_COLD
    assert decided.zones[1].weighted == 1.0
    assert call_of(result, 1.0, None, False).may_call is False


def test_two_very_cold_zones_switched_off_do_not_start_the_boiler_together() -> None:
    result = very_cold_result(4.0)
    decided = decision(call_of(result, 1.0, None, False), call_of(result, 1.0, None, False))
    assert (decided.outcome, decided.reason) == (Outcome.IDLE, HouseReason.ONLY_JOINING)


# -- call_of ------------------------------------------------------------------------------------


def test_call_of_carries_may_call_and_defaults_to_free() -> None:
    result = very_cold_result(2.5)
    assert call_of(result, 1.0).may_call is True
    assert call_of(result, 1.0, 1500.0).may_call is True
    assert call_of(result, 1.0, 1500.0, False).may_call is False
    assert call_of(result, 1.0, may_call=True).may_call is True
    assert call_of(result, 1.0, 1500.0, False).power_w == 1500.0


# -- negative: only the exact False holds a zone back ---------------------------------------------


@pytest.mark.parametrize("wrong", [None, 0, 0.0, "off", "False", "", math.nan, [], ()], ids=repr)
def test_anything_but_the_exact_false_lets_the_zone_call_by_itself(wrong: object) -> None:
    result = decision(call(1.0, may_call=wrong))
    assert (result.outcome, result.reason) == (Outcome.HEAT, HouseReason.REQUESTS)
    assert roles(result) == [Role.COUNTED]
    assert result.weighted == 1.0


def test_a_missing_switch_is_a_zone_that_counts_by_itself() -> None:
    """A call built without ``may_call`` (an older caller) is a free zone."""
    bare = ZoneCall(1.0, 1.0, True, True, True, 0.0, None, Reason.NONE)
    assert bare.may_call is True
    assert decision(bare).outcome is Outcome.HEAT


def build(spec: Sequence[tuple[Any, ...]], flag: object) -> list[ZoneCall]:
    """The calls of a random house, each with ``may_call`` as ``flag``."""
    return [
        call(
            r,
            w,
            open=o,
            opening_known=k,
            readable=d,
            power_demand=pd,
            power_w=pw,
            may_call=flag,
        )
        for r, w, o, k, d, pd, pw in spec
    ]


def test_with_no_zone_held_every_decision_is_what_it_was() -> None:
    """The switch is not a change for a house that has none held: a call with ``may_call`` True,
    None or absent decides the same, in every shape of house, through a run of steps."""
    rng = random.Random(20261225)
    requests = (0.0, 0.5, 1.0)
    for _ in range(300):
        spec = [
            (
                rng.choice(requests),
                rng.choice((0.0, 1.0, 2.0)),
                rng.random() < 0.8,  # open
                rng.random() < 0.9,  # opening known
                rng.random() < 0.9,  # readable
                rng.choice((0.0, 0.5, 0.9)),
                rng.choice((None, 800.0, 2000.0)),
            )
            for _ in range(rng.randint(0, 5))
        ]

        params = rng.choice((P, POWER, replace(P, call_on=2.0, call_off=0.5)))
        a = steps([(0.0, build(spec, True)), (400.0, build(spec, True))], params)
        b = steps([(0.0, build(spec, None)), (400.0, build(spec, None))], params)
        assert a == b
        bare = [ZoneCall(r, w, d, o, k, pd, pw, Reason.NONE) for r, w, o, k, d, pd, pw in spec]
        assert steps([(0.0, bare), (400.0, bare)], params) == a


def test_the_input_is_never_changed() -> None:
    zones = (call(0.5), held(1.0))
    snapshot = tuple(zones)
    state = HouseState(heating=True)
    decide(state, HouseInput(zones), P, 5.0)
    assert zones == snapshot
    assert state == HouseState(heating=True)


# -- the sums -----------------------------------------------------------------------------------


def test_requests_of_counts_the_held_ones_only_beside_a_free_one_that_asks() -> None:
    assert requests_of([call(0.5), held(1.0)]) == pytest.approx(1.5)
    assert requests_of([held(1.0), held(1.0)]) == 0.0
    assert requests_of([call(0.0), held(1.0)]) == 0.0
    assert requests_of([call(1.0, 2.0), held(0.5, 2.0)]) == pytest.approx(3.0)
    assert requests_of([]) == 0.0
    assert requests_of([call(1.0)]) == 1.0


def test_power_of_counts_the_held_ones_only_beside_a_free_one_that_adds_power() -> None:
    free = call(0.0, power_demand=0.5, power_w=1000.0)
    other = held(0.0, power_demand=1.0, power_w=2000.0)
    assert power_of([free, other]) == pytest.approx(2500.0)
    assert power_of([other, other]) == 0.0
    assert power_of([call(1.0), other]) == 0.0  # a free request is not a free zone's power
    assert power_of([]) == 0.0


def test_the_two_sums_are_led_apart() -> None:
    """A free zone that asks but adds no power does not lead the held zone's power; one that adds
    power but asks nothing does not lead its request."""
    asking = call(1.0)
    powering_ = call(0.0, power_demand=0.9, power_w=2000.0)
    held_both = held(1.0, power_demand=0.9, power_w=2000.0)
    assert requests_of([asking, held_both]) == 2.0
    assert power_of([asking, held_both]) == 0.0
    assert requests_of([powering_, held_both]) == 0.0
    assert power_of([powering_, held_both]) == pytest.approx(3600.0)


def test_a_held_zones_wrong_values_add_nothing_to_the_sums() -> None:
    free = call(1.0)
    for wrong in (math.nan, math.inf, -1.0, 2.0, "1", None, True):
        assert requests_of([free, held(wrong)]) == 1.0
    for wrong in (math.nan, math.inf, -1.0, 3.5, "1", None, True):
        assert requests_of([free, held(1.0, wrong)]) == 1.0
    for wrong in (math.nan, math.inf, -1.0, "800", None, True):
        free_power = call(0.0, power_demand=0.5, power_w=1000.0)
        assert power_of([free_power, held(0.0, power_demand=1.0, power_w=wrong)]) == 500.0
