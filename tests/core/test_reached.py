"""One end for every vote, and the demand rule's switch (plan J: parts J.4 and M.4).

Written from plan-0.1-j.md (E, J.1, J.4, M), not from the code. A vote, once given, is taken away
only when the zone has reached its setpoint or is near it: ``reached_k``, one field for the bounded
wait, the very cold zone, the moderate shortfall, the regulator's request and the weak heating,
0 allowed. Reached means the shortfall is under ``reached_k`` (at the limit it is not), or the zone
is at its setpoint or above it. The wait, the very cold zone and the moderate shortfall are taken
away once reached held ``persist_s``; the regulator's request at once; the weak heating at its
window's end. Every case passes its own parameters: only ``test_params.py`` pins the defaults.

The cases run at the shared end 0, 0.05 and 0.1 K, each for each vote: just above the limit, at it,
just under it, and exactly at the setpoint. A zone is "short" by the temperature under its setpoint
of 21.0; a time is in seconds.
"""

from __future__ import annotations

import math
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
    call_of,
    decide,
)
from custom_components.vtherm_fine_grained_demand.core.params import (
    HouseParams,
    ZoneParams,
    zone_errors,
)
from custom_components.vtherm_fine_grained_demand.core.zone import (
    Block,
    Reason,
    ZoneInput,
    ZoneResult,
    ZoneState,
    step_zone,
)

BASE = ZoneParams(
    weight=1.0,
    demand_rule=True,
    request_on=0.95,
    request_off=0.10,
    wait_on_k=0.3,
    wait_s=300.0,
    reached_k=0.05,
    lasting=False,
    lasting_on=0.30,
    lasting_off=0.20,
    partial_shortfall=False,
    partial_on_k=0.25,
    power_short_on_k=0.1,
    power_short_off_k=0.0,
    persist_s=120.0,
    opening_s=0.0,
    level2_shortfall_k=2.0,
    level3_shortfall_k=3.0,
    level_s=120.0,
    level_release_k=0.3,
)
"""Every value written out: only the rule under test is switched on in each case."""
TOLERANCES = (0.0, 0.05, 0.1)
PLACES = ("above", "at", "under", "setpoint")


def short_at(reached_k: float, place: str) -> float:
    """A shortfall just above the limit, at it, just under it, or none at all."""
    return {
        "above": reached_k + 0.02,
        "at": reached_k,
        "under": reached_k - 0.02,
        "setpoint": 0.0,
    }[place]


def is_reached(reached_k: float, place: str) -> bool:
    """The plan's rule: under the limit (at the limit not), or at the setpoint or above."""
    if place == "setpoint":
        return True
    if place == "at":
        return reached_k == 0.0
    return place == "under"


def reading(short: float | None, demand: object = 0.0, **changes: Any) -> ZoneInput:
    """A zone that may heat, fresh, ``short`` kelvin under its 21.0 setpoint (None: unknown)."""
    base = ZoneInput(
        heating_allowed=True,
        window_open=False,
        fresh=True,
        demand=demand,
        current=None if short is None else 21.0 - short,
        target=21.0,
        opening=True,
        cycle_s=600.0,
    )
    return replace(base, **changes)


def run(
    steps: Sequence[tuple[float, ZoneInput]], params: ZoneParams = BASE, seen: bool = True
) -> list[ZoneResult]:
    state = ZoneState(seen=seen)
    results = []
    for now, given in steps:
        result = step_zone(state, given, params, now)
        results.append(result)
        state = result.state
    return results


def by_time(
    steps: Sequence[tuple[float, ZoneInput]], params: ZoneParams = BASE
) -> dict[float, ZoneResult]:
    return dict(zip((t for t, _ in steps), run(steps, params), strict=True))


def ask(result: ZoneResult) -> tuple[float, Reason]:
    return result.request, result.reason


# -- the regulator's request: ends at once, only when the zone has reached its setpoint ----------


@pytest.mark.parametrize("reached_k", TOLERANCES)
@pytest.mark.parametrize("place", PLACES)
def test_the_regulators_request_ends_at_once_only_when_the_zone_has_reached_its_setpoint(
    reached_k: float, place: str
) -> None:
    """The valve was asking (0.97); it falls to 0 %: the request is kept while the zone is short
    of its setpoint and ends in the same step once it has reached it."""
    params = replace(BASE, reached_k=reached_k)
    results = run(
        [(0.0, reading(0.2, 0.97)), (60.0, reading(short_at(reached_k, place), 0.0))], params
    )
    assert ask(results[0]) == (1.0, Reason.DEMAND)
    if is_reached(reached_k, place):
        assert ask(results[1]) == (0.0, Reason.NONE)
        assert results[1].state.requesting is False
    else:
        assert ask(results[1]) == (1.0, Reason.DEMAND)


def test_a_request_at_zero_percent_with_the_zone_0_1_k_short_is_kept_to_the_setpoint() -> None:
    params = replace(BASE, reached_k=0.05)
    steps = [(0.0, reading(0.1, 0.97))] + [(60.0 * i, reading(0.1, 0.0)) for i in range(1, 60)]
    assert all(ask(r) == (1.0, Reason.DEMAND) for r in run(steps, params))
    at_setpoint = [*steps, (3600.0, reading(0.0, 0.0))]
    assert ask(run(at_setpoint, params)[-1]) == (0.0, Reason.NONE)


def test_a_regulators_request_at_the_setpoint_with_50_percent_is_kept() -> None:
    """The demand's own end is under ``request_off``: at the setpoint with the valve half open the
    request stays (and goes on staying)."""
    steps = [(0.0, reading(0.1, 0.97))] + [(60.0 * i, reading(0.0, 0.5)) for i in range(1, 60)]
    assert all(ask(r) == (1.0, Reason.DEMAND) for r in run(steps))


@pytest.mark.parametrize("above", [0.11, 0.5, 1.0])
def test_a_regulators_request_ends_only_under_request_off_even_at_the_setpoint(
    above: float,
) -> None:
    results = run(
        [(0.0, reading(0.0, 0.97)), (60.0, reading(0.0, 0.10)), (120.0, reading(0.0, above))]
    )
    assert [r.request for r in results] == [1.0, 1.0, 1.0]
    just_under = run([(0.0, reading(0.0, 0.97)), (60.0, reading(0.0, 0.09))])
    assert just_under[1].request == 0.0


# -- the bounded wait and the very cold zone: released once reached has held persist_s ----------


def wait_series(
    cold: float, asked_at: float, short: float, stop: float
) -> list[tuple[float, ZoneInput]]:
    """Cold until ``asked_at`` (a reading every 30 s), then ``short`` K short until ``stop``."""
    first = [(t, reading(cold)) for t in range(0, int(asked_at) + 1, 30)]
    then = [(float(t), reading(short)) for t in range(int(asked_at) + 30, int(stop) + 1, 30)]
    return [(float(t), given) for t, given in first] + then


@pytest.mark.parametrize("reached_k", TOLERANCES)
@pytest.mark.parametrize("place", PLACES)
def test_the_waited_request_is_released_once_reached_has_held_persist_seconds(
    reached_k: float, place: str
) -> None:
    params = replace(BASE, reached_k=reached_k)
    results = by_time(wait_series(0.5, 300.0, short_at(reached_k, place), 3600.0), params)
    assert ask(results[300.0]) == (1.0, Reason.WAITED)
    assert results[330.0].request == 1.0
    assert results[420.0].request == 1.0  # reached for 90 s: not yet
    if is_reached(reached_k, place):
        assert ask(results[450.0]) == (0.0, Reason.NONE)  # 120 s
        assert ask(results[3600.0]) == (0.0, Reason.NONE)
        assert results[450.0].state.waited is False
    else:
        assert all(results[float(t)].request == 1.0 for t in range(330, 3601, 30))


@pytest.mark.parametrize("reached_k", TOLERANCES)
@pytest.mark.parametrize("place", PLACES)
def test_the_very_cold_request_is_released_once_reached_has_held_persist_seconds(
    reached_k: float, place: str
) -> None:
    params = replace(BASE, reached_k=reached_k)
    results = by_time(wait_series(2.5, 120.0, short_at(reached_k, place), 3600.0), params)
    assert ask(results[120.0]) == (1.0, Reason.VERY_COLD)
    assert results[240.0].request == 1.0  # 90 s
    if is_reached(reached_k, place):
        assert ask(results[270.0]) == (0.0, Reason.NONE)
        assert results[270.0].state.very_cold is False
        assert ask(results[3600.0]) == (0.0, Reason.NONE)
    else:
        assert all(results[float(t)].request == 1.0 for t in range(150, 3601, 30))


@pytest.mark.parametrize("seconds", [0.0, 60.0, 119.0])
def test_the_wait_is_not_released_before_reached_has_held_the_whole_persistence(
    seconds: float,
) -> None:
    """A spell at the setpoint shorter than ``persist_s`` is a dip, not an end: the shortfall is
    back over the limit and the request is kept, the spell counted afresh next time."""
    steps = [(float(t), reading(0.5)) for t in range(0, 301, 30)]
    steps += [
        (330.0, reading(0.0)),
        (330.0 + seconds, reading(0.0)),
        (450.0 + seconds, reading(0.4)),
    ]
    results = run(steps)
    assert results[-1].request == 1.0
    again = [*steps, (480.0 + seconds, reading(0.0)), (480.0 + seconds + 119.0, reading(0.0))]
    assert run(again)[-1].request == 1.0  # the earlier spell does not add to this one


# -- the moderate shortfall ----------------------------------------------------------------------


@pytest.mark.parametrize("reached_k", TOLERANCES)
@pytest.mark.parametrize("place", PLACES)
def test_the_half_of_the_moderate_shortfall_is_released_once_reached_has_held_persist_seconds(
    reached_k: float, place: str
) -> None:
    params = replace(BASE, reached_k=reached_k, partial_shortfall=True, wait_s=3600.0)
    first = [(float(t), reading(0.27)) for t in range(0, 121, 30)]
    then = [(float(t), reading(short_at(reached_k, place))) for t in range(150, 3601, 30)]
    results = by_time(first + then, params)
    assert ask(results[120.0]) == (0.5, Reason.PARTIAL_SHORTFALL)
    assert results[240.0].request == 0.5  # 90 s
    if is_reached(reached_k, place):
        assert ask(results[270.0]) == (0.0, Reason.NONE)
        assert ask(results[3600.0]) == (0.0, Reason.NONE)
    else:
        assert all(results[float(t)].request == 0.5 for t in range(150, 3601, 30))


# -- the weak heating (the lasting demand): off at a window's end, mean low and zone reached -----


def lasting_series(
    short: float | None, low: float, stop: float = 1800.0
) -> list[tuple[float, ZoneInput]]:
    """Demand 0.5 for the first window (600 s, the cycle), ``low`` after; one reading a minute."""
    return [
        (float(t), reading(short, 0.5 if t < 600 else low)) for t in range(0, int(stop) + 1, 60)
    ]


@pytest.mark.parametrize("reached_k", TOLERANCES)
@pytest.mark.parametrize("place", PLACES)
def test_the_weak_heating_is_taken_away_at_a_windows_end_only_when_the_zone_has_reached(
    reached_k: float, place: str
) -> None:
    params = replace(BASE, reached_k=reached_k, lasting=True)
    results = by_time(lasting_series(short_at(reached_k, place), 0.1), params)
    assert ask(results[540.0]) == (0.0, Reason.NONE)
    assert ask(results[600.0]) == (0.5, Reason.LASTING_DEMAND)  # the first window's mean, 0.5
    assert results[1140.0].request == 0.5
    if is_reached(reached_k, place):
        assert ask(results[1200.0]) == (0.0, Reason.NONE)  # mean 0.1, and reached
        assert ask(results[1800.0]) == (0.0, Reason.NONE)
    else:
        assert ask(results[1200.0]) == (0.5, Reason.LASTING_DEMAND)
        assert ask(results[1800.0]) == (0.5, Reason.LASTING_DEMAND)


def test_the_weak_heating_at_15_percent_is_kept_while_the_zone_is_short() -> None:
    """The floor zone's mean under ``lasting_off`` (0.2) while 0.1 K short of its setpoint (the
    shared end is 0.05 K): kept, window after window; at the setpoint it ends."""
    params = replace(BASE, reached_k=0.05, lasting=True)
    results = by_time(lasting_series(0.1, 0.15, 3000.0), params)
    assert all(results[float(t)].request == 0.5 for t in range(600, 3001, 60))
    at_setpoint = by_time(lasting_series(0.0, 0.15, 3000.0), params)
    assert at_setpoint[1200.0].request == 0.0


def test_the_weak_heating_with_a_mean_over_lasting_off_is_kept_even_at_the_setpoint() -> None:
    params = replace(BASE, reached_k=0.05, lasting=True)
    results = by_time(lasting_series(0.0, 0.25, 3000.0), params)
    assert all(results[float(t)].request == 0.5 for t in range(600, 3001, 60))


# -- an unknown shortfall: kept for less than persist_s, then the demand alone ends it -----------


def test_the_request_is_kept_while_the_shortfall_is_unknown_for_less_than_persist_s() -> None:
    steps = [
        (0.0, reading(0.2, 0.97)),
        (30.0, reading(None, 0.0)),
        (60.0, reading(None, 0.0)),
        (120.0, reading(None, 0.0)),
        (149.0, reading(None, 0.0)),
        (150.0, reading(None, 0.0)),
    ]
    assert [ask(r) for r in run(steps)] == [
        (1.0, Reason.DEMAND),
        (1.0, Reason.DEMAND),
        (1.0, Reason.DEMAND),
        (1.0, Reason.DEMAND),
        (1.0, Reason.DEMAND),
        (0.0, Reason.NONE),  # 120 s after the gap began at 30 s: a low demand alone ends it
    ]


def test_a_demand_over_request_off_is_kept_however_long_the_shortfall_is_unknown() -> None:
    steps = [(0.0, reading(0.2, 0.97))] + [(30.0 * i, reading(None, 0.5)) for i in range(1, 200)]
    assert all(r.request == 1.0 for r in run(steps))


def test_the_shortfall_gap_counts_from_the_start_of_a_whole_zone_gap() -> None:
    """The coder's choice: the zone's data were stale from 30 s to 90 s (less than ``persist_s``,
    so the state is kept); at 120 s they are fresh with the demand known and the shortfall still
    not. The shortfall's gap began at 30 s, so a low demand ends the request at 150 s, not later."""
    steps = [
        (0.0, reading(0.2, 0.97)),
        (30.0, reading(0.2, 0.97, fresh=False)),
        (60.0, reading(0.2, 0.97, fresh=False)),
        (90.0, reading(0.2, 0.97, fresh=False)),
        (120.0, reading(None, 0.0)),
        (149.0, reading(None, 0.0)),
        (150.0, reading(None, 0.0)),
    ]
    results = run(steps)
    assert [r.request for r in results[:4]] == [1.0, 0.0, 0.0, 0.0]  # stale: asks nothing
    assert results[4].request == 1.0  # fresh again, 90 s after the gap began
    assert results[5].request == 1.0
    assert results[6].request == 0.0


def test_the_weak_heating_with_an_unknown_shortfall_is_kept_until_its_gap_is_persist_s_old() -> (
    None
):
    params = replace(BASE, lasting=True)

    def steps(unknown_from: float) -> list[tuple[float, ZoneInput]]:
        return [
            (float(t), reading(None if t >= unknown_from else 0.0, 0.5 if t < 600 else 0.1))
            for t in range(0, 1801, 60)
        ]

    # unknown for 60 s at the window's end (1200 s): kept; for 200 s: ended by the mean alone
    shorter = by_time(steps(1140.0), params)
    assert shorter[1140.0].request == 0.5
    assert shorter[1200.0].request == 0.5
    longer = by_time(steps(1000.0), params)
    assert longer[1200.0].request == 0.0


# -- the opening: a closed valve stops counting at once ----------------------------------------


def house_step(
    results: Sequence[ZoneResult], weights: Sequence[float] = (1.0,), call_on: float = 1.0
) -> Decision:
    calls = tuple(call_of(r, w) for r, w in zip(results, weights, strict=True))
    return decide(HouseState(), HouseInput(calls), HouseParams(call_on=call_on, call_off=0.0), 0.0)


def test_a_valve_that_closes_ends_the_count_at_once_though_the_request_goes_on() -> None:
    """The request is the zone's own and ends at the setpoint; the house counts it only while the
    emitter is reported open, so the call ends in the very step the valve is seen closed."""
    house = HouseState()
    zone = ZoneState(seen=True)
    params = replace(BASE, opening_s=0.0)
    seen_open = {}
    for now, opening in ((0.0, True), (60.0, True), (120.0, False), (180.0, True)):
        result = step_zone(zone, reading(0.5, 0.97, opening=opening), params, now)
        zone = result.state
        decision = decide(house, HouseInput((call_of(result, 1.0),)), HouseParams(), now)
        house = decision.state
        seen_open[now] = (result.request, decision.outcome, decision.reason)
    assert seen_open[60.0] == (1.0, Outcome.HEAT, HouseReason.REQUESTS)
    assert seen_open[120.0] == (1.0, Outcome.IDLE, HouseReason.NO_OPENING)
    assert seen_open[180.0] == (1.0, Outcome.HEAT, HouseReason.REQUESTS)  # no delay: back at once


@pytest.mark.parametrize("opening", [False, None, "open", 1], ids=repr)
def test_a_valve_not_known_open_is_not_a_vote_at_the_house(opening: object) -> None:
    result = step_zone(ZoneState(seen=True), reading(0.5, 0.97, opening=opening), BASE, 0.0)
    assert result.request == 1.0
    assert result.open is False
    assert house_step([result]).outcome is Outcome.IDLE


@pytest.mark.parametrize(
    "gone", [{"heating_allowed": False}, {"window_open": True}], ids=["switched off", "window"]
)
def test_a_zone_that_is_switched_off_or_has_its_window_open_loses_its_request_at_once(
    gone: dict[str, object],
) -> None:
    held = step_zone(ZoneState(seen=True), reading(0.5, 0.97), BASE, 0.0)
    assert held.request == 1.0
    after = step_zone(held.state, reading(0.5, 0.97, **gone), BASE, 30.0)
    assert after.request == 0.0
    assert after.state.requesting is False
    assert house_step([after]).outcome is Outcome.IDLE


# -- demand_rule off ---------------------------------------------------------------------------

RULE_OFF = replace(BASE, demand_rule=False)


def test_a_full_demand_with_the_zone_0_1_k_short_does_not_ask_with_the_rule_off() -> None:
    results = run([(60.0 * i, reading(0.1, 1.0)) for i in range(120)], RULE_OFF)
    assert all(ask(r) == (0.0, Reason.NONE) for r in results)
    assert house_step(results[-1:]).outcome is Outcome.IDLE


def test_the_same_zone_with_the_rule_on_asks_fully() -> None:
    result = run([(0.0, reading(0.1, 1.0))], BASE)[0]
    assert ask(result) == (1.0, Reason.DEMAND)
    assert house_step([result]).outcome is Outcome.HEAT


@pytest.mark.parametrize("demand", [0.95, 0.97, 1.0])
def test_no_demand_over_request_on_asks_with_the_rule_off(demand: float) -> None:
    results = run([(60.0 * i, reading(0.0, demand)) for i in range(30)], RULE_OFF)
    assert all(r.request == 0.0 for r in results)


def test_the_rule_switched_off_during_a_held_request_releases_it_and_ends_the_call() -> None:
    """Live switch: the rule goes off while the demand's request is held; at the next evaluation
    the request is gone and the boiler's call ends in that step (no reload, nothing else held)."""
    house = HouseState()
    zone = ZoneState(seen=True)
    log = []
    for now, params in ((0.0, BASE), (60.0, BASE), (120.0, RULE_OFF), (180.0, RULE_OFF)):
        result = step_zone(zone, reading(0.1, 1.0), params, now)
        zone = result.state
        decision = decide(house, HouseInput((call_of(result, 1.0),)), HouseParams(), now)
        house = decision.state
        log.append((result.request, decision.outcome))
    assert log == [
        (1.0, Outcome.HEAT),
        (1.0, Outcome.HEAT),
        (0.0, Outcome.IDLE),
        (0.0, Outcome.IDLE),
    ]
    assert zone.requesting is False


def test_the_rule_switched_off_again_on_does_not_bring_the_held_request_back() -> None:
    zone = ZoneState(seen=True)
    first = step_zone(zone, reading(0.1, 0.97), BASE, 0.0)
    off = step_zone(first.state, reading(0.1, 0.5), RULE_OFF, 30.0)
    back = step_zone(off.state, reading(0.1, 0.5), BASE, 60.0)  # 0.5 is over request_off
    assert (first.request, off.request, back.request) == (1.0, 0.0, 0.0)


def test_the_rule_off_clears_a_held_request_also_while_the_zone_is_stale() -> None:
    """The coder's choice: the zone is stale (data too old) when the rule goes off; the held request
    is dropped then, not only at the next fresh reading, so it cannot come back when the data do."""
    first = step_zone(ZoneState(seen=True), reading(0.1, 0.97), BASE, 0.0)
    assert first.request == 1.0
    assert first.state.requesting is True
    stale_on = step_zone(first.state, reading(0.1, 0.97, fresh=False), BASE, 30.0)
    assert stale_on.state.requesting is True  # kept through a short gap, as always
    stale_off = step_zone(first.state, reading(0.1, 0.97, fresh=False), RULE_OFF, 30.0)
    assert stale_off.blocked is Block.STALE
    assert stale_off.state.requesting is False
    back = step_zone(stale_off.state, reading(0.1, 0.5), BASE, 60.0)
    assert back.request == 0.0  # the valve's 50 % would have held the old request


@pytest.mark.parametrize(
    ("short", "demand", "reason", "asked_for"),
    [
        (0.5, 0.0, Reason.WAITED, 1.0),  # the bounded wait: 300 s
        (2.5, 0.0, Reason.VERY_COLD, 1.0),  # a very cold zone: 120 s
        (0.27, 0.0, Reason.PARTIAL_SHORTFALL, 0.5),  # the moderate shortfall: 120 s
        (0.0, 0.5, Reason.LASTING_DEMAND, 0.5),  # the weak heating: one window
    ],
    ids=["wait", "very cold", "moderate", "weak heating"],
)
def test_each_other_rule_still_asks_with_the_demand_rule_off(
    short: float, demand: float, reason: Reason, asked_for: float
) -> None:
    params = replace(RULE_OFF, partial_shortfall=True, lasting=True)
    results = run([(float(t), reading(short, demand)) for t in range(0, 1201, 30)], params)
    assert (results[-1].request, results[-1].reason) == (asked_for, reason)
    assert results[-1].state.requesting is False


def test_a_cold_zone_with_the_rule_off_is_still_served_by_the_wait_and_called() -> None:
    house = HouseState()
    zone = ZoneState(seen=True)
    outcomes = {}
    for now in range(0, 601, 30):
        result = step_zone(zone, reading(0.5, 1.0), RULE_OFF, float(now))
        zone = result.state
        decision = decide(house, HouseInput((call_of(result, 1.0),)), HouseParams(), float(now))
        house = decision.state
        outcomes[now] = decision.outcome
    assert outcomes[270] is Outcome.IDLE
    assert outcomes[300] is Outcome.HEAT


@pytest.mark.parametrize("rule", [True, False])
def test_the_zones_switch_off_with_a_full_demand_and_a_cold_room_is_no_call(rule: bool) -> None:
    params = replace(BASE, demand_rule=rule)
    results = run(
        [(60.0 * i, reading(2.5, 1.0, heating_allowed=False)) for i in range(120)], params
    )
    assert all(r.request == 0.0 and r.blocked is Block.ZONE_OFF for r in results)
    assert house_step(results[-1:]).outcome is Outcome.IDLE


@pytest.mark.parametrize("rule", [True, False])
@pytest.mark.parametrize(("on_s", "calls"), [(600.0, True), (120.0, False)])
def test_a_30_minute_relay_cycle_calls_only_when_its_on_phase_outlasts_the_opening_delay(
    rule: bool, on_s: float, calls: bool
) -> None:
    """A cold zone (2.5 K, asking whatever its demand) on a relay with a 30-minute cycle: on for
    ``on_s`` of each cycle, the zone counted open after 180 s of it. 10 minutes on: calls in each
    phase; 2 minutes on: never counted, no call."""
    params = replace(BASE, demand_rule=rule, opening_s=180.0)
    zone = ZoneState(seen=True)
    house = HouseState()
    called = set()
    for now in range(0, 3 * 1800 + 1, 30):
        result = step_zone(zone, reading(2.5, 1.0, opening=(now % 1800) < on_s), params, float(now))
        zone = result.state
        decision = decide(house, HouseInput((call_of(result, 1.0),)), HouseParams(), float(now))
        house = decision.state
        if decision.outcome is Outcome.HEAT:
            called.add(now)
    assert bool(called) is calls
    if calls:
        assert all((now % 1800) >= 180 for now in called)  # never before the delay is served
        assert {now // 1800 for now in called} >= {1, 2}  # in every phase after the first


# -- wrong settings --------------------------------------------------------------------------


@pytest.mark.parametrize("value", [1, 0, "yes", "true", None, math.nan, [True]], ids=repr)
def test_a_demand_rule_that_is_not_a_bool_is_refused_and_nothing_is_decided(value: object) -> None:
    """Wrong type: the settings are refused (named by the check), the zone asks nothing — never
    "rule off" or "rule on" guessed — and the house has no zone it can read."""
    params = replace(BASE, demand_rule=value)  # type: ignore[arg-type]
    assert zone_errors(params) == ["demand_rule"]
    result = step_zone(ZoneState(seen=True), reading(0.5, 1.0), params, 0.0)
    assert result.blocked is Block.BAD_PARAMS
    assert result.request == 0.0
    decision = house_step([result])
    assert decision.outcome is Outcome.IDLE
    assert decision.reason is HouseReason.NO_ZONE_DATA


@pytest.mark.parametrize(
    "reached_k", [math.nan, math.inf, -0.01, 0.51, "0.05", True, None, 10**400]
)
def test_a_wrong_reached_k_is_refused_and_the_zone_asks_nothing(reached_k: object) -> None:
    params = replace(BASE, reached_k=reached_k)  # type: ignore[arg-type]
    assert zone_errors(params) == ["reached_k"]
    result = step_zone(ZoneState(seen=True), reading(2.5, 1.0), params, 0.0)
    assert result.blocked is Block.BAD_PARAMS
    assert result.request == 0.0


# -- the house: call_on 1.5 and 2.5 ----------------------------------------------------------


def asked(short: float, weight: float = 1.0, **more: Any) -> tuple[float, ZoneResult]:
    """A zone's result after it has asked: very cold (2.5 K) or short enough for the half."""
    params = replace(BASE, partial_shortfall=True, **more)
    result = run([(0.0, reading(short)), (120.0, reading(short))], params)[-1]
    return weight, result


@pytest.mark.parametrize("call_on", [1.5, 2.5])
def test_one_cold_zone_does_not_call_at_a_call_on_over_one(call_on: float) -> None:
    very_cold = asked(2.5)
    assert very_cold[1].request == 1.0
    two_kelvin = asked(2.0)
    assert two_kelvin[1].request == 1.0
    for weight, result in (very_cold, two_kelvin):
        decision = house_step([result], (weight,), call_on)
        assert decision.outcome is Outcome.IDLE
        assert decision.reason is HouseReason.TOO_WEAK


@pytest.mark.parametrize(("call_on", "calls"), [(1.5, True), (2.5, False)])
def test_a_ticked_cold_zone_calls_at_1_5_and_not_at_2_5(call_on: float, calls: bool) -> None:
    """A zone ticked in the settings may start the boiler alone (weight 2): 2 × a full request
    is 2, over 1.5 and under 2.5."""
    weight, result = asked(2.5, weight=2.0)
    decision = house_step([result], (weight,), call_on)
    assert (decision.outcome is Outcome.HEAT) is calls
    if not calls:
        assert decision.reason is HouseReason.TOO_WEAK


def test_a_cold_zone_beside_a_slightly_cold_one_calls_at_1_5() -> None:
    cold = asked(2.5)
    slightly = asked(0.27)
    assert slightly[1].request == 0.5
    assert house_step([cold[1], slightly[1]], (1.0, 1.0), 1.5).outcome is Outcome.HEAT
    assert house_step([cold[1], slightly[1]], (1.0, 1.0), 2.5).outcome is Outcome.IDLE
