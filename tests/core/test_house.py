"""The house's decision: the weighted requests, VT's power criterion kept, the off debounce, the
minimum burn and rest, and the hard limits — and "VT decides" when the plugin cannot judge."""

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
    ZoneCall,
    call_of,
    decide,
)
from custom_components.vtherm_fine_grained_demand.core.params import HouseParams
from custom_components.vtherm_fine_grained_demand.core.zone import (
    Block,
    Reason,
    ZoneResult,
    ZoneState,
)

P = HouseParams()


def zone(
    level: int = 0,
    weight: object = 1.0,
    demand: object = None,
    power_w: object = None,
    readable: object = True,
) -> ZoneCall:
    return ZoneCall(level=level, weight=weight, readable=readable, demand=demand, power_w=power_w)


def house(*zones: ZoneCall, allowed: object = True) -> HouseInput:
    return HouseInput(zones=tuple(zones), heating_allowed=allowed)


def run(
    steps: Sequence[tuple[float, HouseInput]],
    params: HouseParams = P,
    state: HouseState | None = None,
) -> list[Decision]:
    state = state if state is not None else HouseState()
    out = []
    for now, given in steps:
        decision = decide(state, given, params, now)
        out.append(decision)
        state = decision.state
    return out


def outcomes(decisions: list[Decision]) -> list[str]:
    return [d.outcome.value for d in decisions]


# -- the weighted requests -------------------------------------------------------------------


def test_one_request_starts_the_boiler_with_no_ignores() -> None:
    decision = run([(0.0, house(zone(1), zone(0)))])[0]
    assert decision.outcome is Outcome.HEAT
    assert decision.reason is HouseReason.REQUESTS
    assert decision.weighted == 1.0


def test_a_zone_of_weight_zero_never_starts_the_boiler() -> None:
    decision = run([(0.0, house(zone(3, weight=0.0)))])[0]
    assert decision.outcome is Outcome.IDLE
    assert decision.reason is HouseReason.NO_REQUESTS


@pytest.mark.parametrize(
    ("zones", "expected"),
    [
        ((zone(1),), "idle"),
        ((zone(1, weight=2.0),), "heat"),  # an important zone starts it alone
        ((zone(1), zone(1)), "heat"),  # two normal zones together
        ((zone(2),), "heat"),  # a zone short by 1 K asks twice
        ((zone(1, weight=0.5), zone(1, weight=0.5)), "idle"),  # small zones need company
    ],
)
def test_ignores_discards_that_many_requests(zones: tuple[ZoneCall, ...], expected: str) -> None:
    params = replace(P, ignores=1.0)
    assert run([(0.0, house(*zones))], params)[0].outcome.value == expected


# -- the off debounce and the minimum times --------------------------------------------------


def test_the_boiler_stops_3_minutes_after_the_last_request() -> None:
    calling, quiet = house(zone(1)), house(zone(0))
    decisions = run([(0.0, calling), (600.0, quiet), (779.0, quiet), (780.0, quiet)])
    assert outcomes(decisions) == ["heat", "heat", "heat", "idle"]
    assert decisions[1].reason is HouseReason.DEBOUNCE


def test_a_request_during_the_debounce_keeps_it_burning_and_starts_the_debounce_again() -> None:
    calling, quiet = house(zone(1)), house(zone(0))
    decisions = run(
        [
            (0.0, calling),
            (600.0, quiet),
            (700.0, calling),
            (750.0, quiet),
            (929.0, quiet),
            (930.0, quiet),
        ]
    )
    assert outcomes(decisions) == ["heat", "heat", "heat", "heat", "heat", "idle"]


def test_the_minimum_burn_holds_a_short_call() -> None:
    params = replace(P, off_debounce_s=0.0)
    calling, quiet = house(zone(1)), house(zone(0))
    decisions = run([(0.0, calling), (10.0, quiet), (119.0, quiet), (120.0, quiet)], params)
    assert outcomes(decisions) == ["heat", "heat", "heat", "idle"]
    assert decisions[1].reason is HouseReason.MIN_BURN


def test_the_minimum_rest_delays_a_new_start() -> None:
    params = replace(P, off_debounce_s=0.0, min_burn_s=0.0)
    calling, quiet = house(zone(1)), house(zone(0))
    decisions = run(
        [(0.0, calling), (10.0, quiet), (100.0, calling), (189.0, calling), (190.0, calling)],
        params,
    )
    assert outcomes(decisions) == ["heat", "idle", "idle", "idle", "heat"]
    assert decisions[2].reason is HouseReason.MIN_OFF


def test_a_fresh_start_knows_no_minimum_time() -> None:
    """The first decision has no history: neither a rest nor a burn is owed."""
    assert run([(0.0, house(zone(1)))])[0].outcome is Outcome.HEAT
    heating = HouseState(heating=True)
    assert run([(0.0, house(zone(0)))], replace(P, off_debounce_s=0.0), heating)[0].outcome is (
        Outcome.IDLE
    )


# -- VT's power criterion, kept --------------------------------------------------------------


def test_the_power_criterion_starts_at_p_on_and_holds_down_to_p_off() -> None:
    params = replace(P, power_on_w=1000.0, power_off_w=600.0, off_debounce_s=0.0, min_burn_s=0.0)

    def at(demand: float) -> HouseInput:
        return house(zone(0, demand=demand, power_w=2000.0))

    decisions = run([(0.0, at(0.49)), (1.0, at(0.5)), (2.0, at(0.3)), (3.0, at(0.29))], params)
    assert outcomes(decisions) == ["idle", "heat", "heat", "idle"]
    assert decisions[1].reason is HouseReason.POWER
    assert decisions[1].power_w == pytest.approx(1000.0)


def test_the_power_criterion_is_off_by_default() -> None:
    assert run([(0.0, house(zone(0, demand=1.0, power_w=50000.0)))])[0].outcome is Outcome.IDLE


@pytest.mark.parametrize(
    ("demand", "power_w"),
    [
        (math.nan, 2000.0),
        (0.9, math.nan),
        (0.9, -2000.0),
        (45.0, 2000.0),
        (0.9, "2000"),
        (None, 2000.0),
        (0.9, None),
        (True, 2000.0),
    ],
)
def test_wrong_power_data_add_nothing(demand: object, power_w: object) -> None:
    params = replace(P, power_on_w=1000.0, power_off_w=600.0)
    decision = run([(0.0, house(zone(0, demand=demand, power_w=power_w)))], params)[0]
    assert decision.power_w == 0.0
    assert decision.outcome is Outcome.IDLE


# -- the hard limits -------------------------------------------------------------------------


def test_vt_stopped_ends_the_burn_at_once() -> None:
    """The minimum burn and the debounce give way to VT's own stop."""
    decisions = run([(0.0, house(zone(3))), (5.0, house(zone(3), allowed=False))])
    assert outcomes(decisions) == ["heat", "idle"]
    assert decisions[1].reason is HouseReason.VT_STOPPED
    assert decisions[1].state.since == 5.0


@pytest.mark.parametrize("allowed", [None, "on", 1])
def test_vt_state_unknown_lets_vt_decide(allowed: object) -> None:
    """Negative: VT's own state unknown or wrongly typed — the plugin does not judge."""
    decision = run([(0.0, house(zone(3), allowed=allowed))])[0]
    assert decision.outcome is Outcome.DEFER
    assert decision.reason is HouseReason.VT_UNKNOWN


def test_no_readable_zone_lets_vt_decide() -> None:
    """Negative: when the plugin cannot see a single zone, VT's thresholds decide."""
    for zones in ((), (zone(3, readable=False), zone(1, readable=False))):
        decision = run([(0.0, house(*zones))])[0]
        assert decision.outcome is Outcome.DEFER
        assert decision.reason is HouseReason.NO_ZONE_DATA


def test_an_unreadable_zone_asks_for_nothing() -> None:
    decision = run([(0.0, house(zone(3, readable=False), zone(0)))])[0]
    assert decision.outcome is Outcome.IDLE
    assert decision.weighted == 0.0


@pytest.mark.parametrize(
    "call",
    [
        zone(1, weight=math.nan),
        zone(1, weight=-1.0),
        zone(1, weight=math.inf),
        zone(1, weight="2"),
        zone(1, weight=None),
        zone(True),
        zone(4),
        zone(-1),
        zone(1, readable="yes"),
    ],
)
def test_a_wrong_zone_call_adds_nothing(call: ZoneCall) -> None:
    """Negative: a wrong weight, level or flag never starts the boiler."""
    decision = run([(0.0, house(call, zone(0)))])[0]
    assert decision.weighted == 0.0
    assert decision.outcome is Outcome.IDLE


@pytest.mark.parametrize("now", [math.nan, math.inf, "0", None])
def test_no_usable_clock_lets_vt_decide(now: Any) -> None:
    decision = decide(HouseState(), house(zone(3)), P, now)
    assert decision.outcome is Outcome.DEFER
    assert decision.reason is HouseReason.NO_CLOCK


def test_wrong_parameters_let_vt_decide() -> None:
    decision = run([(0.0, house(zone(3)))], replace(P, min_burn_s=-1.0))[0]
    assert decision.outcome is Outcome.DEFER
    assert decision.reason is HouseReason.BAD_PARAMS


def test_deferring_keeps_the_burn_history_and_drops_the_debounce() -> None:
    decisions = run([(0.0, house(zone(1))), (600.0, house(zone(0))), (700.0, house())])
    assert decisions[2].outcome is Outcome.DEFER
    assert decisions[2].state == HouseState(heating=True, since=0.0, quiet_since=None)


def test_a_clock_that_goes_back_restarts_the_timers() -> None:
    """Negative: never a negative burn; the minimum burn counts again from the jump."""
    params = replace(P, off_debounce_s=0.0)
    decisions = run(
        [
            (5000.0, house(zone(1))),
            (10.0, house(zone(0))),
            (129.0, house(zone(0))),
            (130.0, house(zone(0))),
        ],
        params,
    )
    assert outcomes(decisions) == ["heat", "heat", "heat", "idle"]


def test_the_input_and_state_are_never_changed() -> None:
    given, state = house(zone(1)), HouseState()
    decide(state, given, P, 0.0)
    assert given == house(zone(1))
    assert state == HouseState()


@pytest.mark.parametrize(
    ("block", "readable"),
    [
        (None, True),
        (Block.ZONE_OFF, True),
        (Block.WINDOW_OPEN, True),
        (Block.STALE, False),
        (Block.NO_DATA, False),
        (Block.NO_CLOCK, False),
        (Block.BAD_PARAMS, False),
    ],
)
def test_a_zone_off_is_known_a_zone_without_data_is_not(
    block: Block | None, readable: bool
) -> None:
    result = ZoneResult(1, Reason.DEMAND, block, 0.9, 0.2, 0.0, ZoneState())
    call = call_of(result, 2.0, 1500.0)
    assert call == ZoneCall(level=1, weight=2.0, readable=readable, demand=0.9, power_w=1500.0)
