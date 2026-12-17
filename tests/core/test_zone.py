"""One zone's request: demand with hysteresis, the bounded wait, the shortfall levels, and the
zone's hard limits. A zone is one VT thermostat."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import replace
from typing import Any

import pytest

from custom_components.vtherm_fine_grained_demand.core.params import ZoneParams
from custom_components.vtherm_fine_grained_demand.core.zone import (
    Block,
    Reason,
    ZoneInput,
    ZoneResult,
    ZoneState,
    step_zone,
)

P = ZoneParams()


def reading(**changes: Any) -> ZoneInput:
    """A zone that may heat, fresh, at its setpoint, its valve shut."""
    base = ZoneInput(
        heating_allowed=True, window_open=False, fresh=True, demand=0.0, current=21.0, target=21.0
    )
    return replace(base, **changes)


def run(steps: Sequence[tuple[float, ZoneInput]], params: ZoneParams = P) -> list[ZoneResult]:
    """Each (time, input) in turn, the state carried over."""
    state = ZoneState()
    results = []
    for now, given in steps:
        result = step_zone(state, given, params, now)
        results.append(result)
        state = result.state
    return results


# -- the contract's names --------------------------------------------------------------------


def test_the_blocks_are_exactly_the_six_of_the_contract() -> None:
    assert [block.value for block in Block] == [
        "bad_params",
        "no_clock",
        "zone_off",
        "window_open",
        "stale",
        "no_data",
    ]


# -- demand with hysteresis ------------------------------------------------------------------


def test_demand_starts_a_request_at_95_percent_and_holds_it_down_to_10() -> None:
    demands = [0.5, 0.94, 0.95, 0.5, 0.10, 0.09, 0.5]
    results = run([(float(i), reading(demand=d)) for i, d in enumerate(demands)])
    assert [r.level for r in results] == [0, 0, 1, 1, 1, 0, 0]
    assert results[2].reason is Reason.DEMAND
    assert results[5].reason is Reason.NONE


def test_a_zone_at_weight_zero_still_reports_its_request() -> None:
    """The weight acts in the house's sum, not here: the zone's own state stays visible."""
    result = run([(0.0, reading(demand=1.0))], replace(P, weight=0.0))[0]
    assert result.level == 1


# -- the bounded wait ------------------------------------------------------------------------


def test_a_zone_short_by_half_a_kelvin_for_20_minutes_asks_whatever_its_valve() -> None:
    """#2345's lesson: a cold zone held at a low valve opening must still be served."""
    cold = reading(demand=0.19, current=20.5)
    results = run([(0.0, cold), (1199.0, cold), (1200.0, cold)])
    assert [r.level for r in results] == [0, 0, 1]
    assert results[2].reason is Reason.WAITED
    assert results[1].waiting_s == 1199.0
    assert results[2].shortfall == pytest.approx(0.5)


def test_the_wait_starts_again_once_the_zone_is_warm_enough() -> None:
    cold, warm = reading(current=20.4), reading(current=20.8)
    results = run([(0.0, cold), (1000.0, warm), (1100.0, cold), (2299.0, cold), (2300.0, cold)])
    assert [r.level for r in results] == [0, 0, 0, 0, 1]
    assert results[1].waiting_s == 0.0


# -- the shortfall levels --------------------------------------------------------------------


def test_a_large_shortfall_held_5_minutes_asks_twice_then_three_times() -> None:
    results = run(
        [
            (0.0, reading(current=19.9)),
            (300.0, reading(current=19.9)),
            (310.0, reading(current=18.9)),
            (610.0, reading(current=18.9)),
        ]
    )
    assert [r.level for r in results] == [0, 2, 2, 3]
    assert results[1].reason is Reason.SHORTFALL


def test_a_level_is_released_only_below_its_threshold_less_the_release() -> None:
    results = run(
        [
            (0.0, reading(current=19.9)),
            (300.0, reading(current=19.9)),
            (400.0, reading(current=20.25)),  # 0.75 K: within the release of 0.3 K, still 2
            (500.0, reading(current=20.35)),  # 0.65 K: released; short of 0.5 K for 500 s only
        ]
    )
    assert [r.level for r in results] == [0, 2, 2, 0]


def test_a_brief_dip_does_not_raise_the_level() -> None:
    results = run(
        [
            (0.0, reading(current=19.5)),
            (299.0, reading(current=19.5)),
            (300.0, reading(current=21.0)),
        ]
    )
    assert [r.level for r in results] == [0, 0, 0]


# -- the zone's hard limits ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("changes", "block"),
    [
        ({"heating_allowed": False}, Block.ZONE_OFF),
        ({"window_open": True}, Block.WINDOW_OPEN),
        ({"fresh": False}, Block.STALE),
        ({"heating_allowed": None}, Block.ZONE_OFF),
        ({"window_open": None}, Block.WINDOW_OPEN),
        ({"window_open": "off"}, Block.WINDOW_OPEN),
        ({"fresh": 1}, Block.STALE),
        ({"demand": None, "current": None}, Block.NO_DATA),
        ({"demand": None, "target": None}, Block.NO_DATA),
    ],
)
def test_a_hard_limit_ends_the_request_at_once_and_clears_the_timers(
    changes: dict[str, Any], block: Block
) -> None:
    """Negative: off, window open, stale, an unknown or wrongly typed flag, no data at all —
    never a request, and no wait carried over when the limit lifts."""
    short = reading(demand=1.0, current=18.0)
    results = run(
        [
            (0.0, short),
            (400.0, short),
            (500.0, replace(short, **changes)),
            (600.0, reading(demand=0.5, current=20.4)),
        ]
    )
    assert results[1].level == 3
    assert results[2].level == 0
    assert results[2].blocked is block
    assert results[2].state == ZoneState()
    assert results[3].level == 0
    assert results[3].waiting_s == 0.0


# -- wrong input -----------------------------------------------------------------------------


@pytest.mark.parametrize("demand", [math.nan, math.inf, -0.01, 1.01, 45.0, "0.9", True])
def test_a_wrong_demand_is_unknown_never_a_full_valve(demand: object) -> None:
    """Negative: a percentage passed as 45 (not 0.45) must not read as a wide-open valve."""
    result = run([(0.0, reading(demand=demand))])[0]
    assert result.demand is None
    assert result.level == 0
    assert result.blocked is None  # the temperatures still serve the bounded wait


@pytest.mark.parametrize("value", [math.nan, -math.inf, -60.0, 75.0, "20", None, False])
def test_a_wrong_temperature_gives_no_shortfall(value: object) -> None:
    for field in ("current", "target"):
        result = run([(0.0, reading(**{field: value}, demand=1.0))])[0]
        assert result.shortfall is None
        assert result.level == 1  # the valve still asks


def test_swapped_temperatures_are_no_shortfall() -> None:
    """Negative: the setpoint below the zone's temperature is a warm zone, not a cold one."""
    result = run([(0.0, reading(current=23.0, target=19.0))] * 1)[0]
    assert result.shortfall == pytest.approx(-4.0)
    assert result.level == 0


@pytest.mark.parametrize("now", [math.nan, math.inf, "0", None])
def test_a_wrong_clock_ends_the_request(now: Any) -> None:
    """Negative: without a usable time no timer can be trusted."""
    state = run([(0.0, reading(demand=1.0))])[0].state
    result = step_zone(state, reading(demand=1.0), P, now)
    assert result.level == 0
    assert result.blocked is Block.NO_CLOCK
    assert result.state == ZoneState()


def test_a_clock_that_goes_back_restarts_the_timers() -> None:
    """Negative: a time earlier than a timer's start restarts that timer, never a negative wait
    and never an instant level."""
    short = reading(current=20.4)
    results = run([(5000.0, short), (100.0, short), (1299.0, short), (1300.0, short)])
    assert [r.level for r in results] == [0, 0, 0, 1]
    assert results[1].waiting_s == 0.0


def test_wrong_parameters_end_the_request() -> None:
    """Negative: a zone whose parameters are wrong asks for nothing and says so."""
    result = run([(0.0, reading(demand=1.0, current=15.0))], replace(P, request_off=0.99))[0]
    assert result.level == 0
    assert result.blocked is Block.BAD_PARAMS


def test_the_input_is_never_changed() -> None:
    given = reading(demand=1.0)
    state = ZoneState()
    step_zone(state, given, P, 0.0)
    assert given == reading(demand=1.0)
    assert state == ZoneState()
