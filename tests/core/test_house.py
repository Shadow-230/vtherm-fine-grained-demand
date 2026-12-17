"""The house's decision: the zones' weighted requests, VT's power criterion kept, and the hard
limits — and "VT decides" when the plugin cannot judge. No boiler timer: the boiler's run times
are Smart Boiler's or the boiler's own."""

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
POWER = replace(P, power_on_w=1000.0, power_off_w=600.0)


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


# -- the call follows the requests: no timer -------------------------------------------------


def test_the_call_follows_the_requests() -> None:
    """No hold after the last request, no rest before the next: the boiler side's, not ours."""
    steps = [
        (0.0, house(zone(1))),
        (5.0, house(zone(1))),
        (10.0, house(zone(0))),
        (11.0, house(zone(1))),
        (12.0, house(zone(0))),
    ]
    decisions = run(steps)
    assert outcomes(decisions) == ["heat", "heat", "idle", "heat", "idle"]
    assert [d.reason for d in decisions] == [
        HouseReason.REQUESTS,
        HouseReason.REQUESTS,
        HouseReason.NO_REQUESTS,
        HouseReason.REQUESTS,
        HouseReason.NO_REQUESTS,
    ]
    assert [d.state.heating for d in decisions] == [True, True, False, True, False]


def test_the_house_has_no_boiler_timer() -> None:
    """Negative: the house's state is one flag, and its reasons name no hold or rest."""
    assert tuple(HouseState.__dataclass_fields__) == ("heating",)
    assert {reason.value for reason in HouseReason} == {
        "requests",
        "power",
        "no_requests",
        "vt_stopped",
        "vt_unknown",
        "no_zone_data",
        "no_clock",
        "bad_params",
    }


# -- VT's power criterion, kept --------------------------------------------------------------


def test_the_power_criterion_starts_at_p_on_and_holds_down_to_p_off() -> None:
    def at(demand: float) -> HouseInput:
        return house(zone(0, demand=demand, power_w=2000.0))

    decisions = run([(0.0, at(0.49)), (1.0, at(0.5)), (2.0, at(0.3)), (3.0, at(0.29))], POWER)
    assert outcomes(decisions) == ["idle", "heat", "heat", "idle"]
    assert decisions[1].reason is HouseReason.POWER
    assert decisions[1].power_w == pytest.approx(1000.0)


def test_the_power_criterion_is_off_by_default() -> None:
    assert run([(0.0, house(zone(0, demand=1.0, power_w=50000.0)))])[0].outcome is Outcome.IDLE


def test_a_request_hands_over_to_the_power_criterion_and_back() -> None:
    """Two steps with the criterion on (1000/600 W, one zone of 2000 W): the call is held by power
    after the request ends, and a request still starts a call the power alone would not."""
    asking = house(zone(1, demand=0.3, power_w=2000.0))
    quiet = house(zone(0, demand=0.3, power_w=2000.0))  # 600 W: P_off, below P_on
    decisions = run([(0.0, asking), (1.0, quiet)], POWER)
    assert outcomes(decisions) == ["heat", "heat"]
    assert decisions[0].reason is HouseReason.REQUESTS
    assert decisions[1].reason is HouseReason.POWER


def test_a_request_while_the_power_holds_the_call_is_a_request() -> None:
    decision = run(
        [(0.0, house(zone(1, demand=0.3, power_w=2000.0)))], POWER, HouseState(heating=True)
    )[0]
    assert decision.outcome is Outcome.HEAT
    assert decision.reason is HouseReason.REQUESTS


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
    decision = run([(0.0, house(zone(0, demand=demand, power_w=power_w)))], POWER)[0]
    assert decision.power_w == 0.0
    assert decision.outcome is Outcome.IDLE


# -- the hard limits -------------------------------------------------------------------------


def test_vt_stopped_ends_the_call_at_once() -> None:
    """Nothing holds a call once VT itself has stopped."""
    decisions = run([(0.0, house(zone(3))), (5.0, house(zone(3), allowed=False))])
    assert outcomes(decisions) == ["heat", "idle"]
    assert decisions[1].reason is HouseReason.VT_STOPPED
    assert decisions[1].state == HouseState(heating=False)


def test_vt_stopped_drops_the_held_power_criterion() -> None:
    """After VT's own stop, the power criterion starts again from P_on, not from P_off."""
    held = house(zone(0, demand=0.3, power_w=2000.0))  # 600 W: between P_off and P_on
    decisions = run(
        [
            (0.0, house(zone(0, demand=0.5, power_w=2000.0))),
            (1.0, house(zone(0, demand=0.5, power_w=2000.0), allowed=False)),
            (2.0, held),
        ],
        POWER,
    )
    assert outcomes(decisions) == ["heat", "idle", "idle"]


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


@pytest.mark.parametrize("now", [math.nan, math.inf, "0", None, True])
def test_no_usable_clock_lets_vt_decide(now: Any) -> None:
    decision = decide(HouseState(), house(zone(3)), P, now)
    assert decision.outcome is Outcome.DEFER
    assert decision.reason is HouseReason.NO_CLOCK
    assert decision.weighted == 0.0
    assert decision.power_w == 0.0


@pytest.mark.parametrize(
    "params",
    [
        replace(P, ignores=-1.0),
        replace(P, ignores=math.nan),
        replace(P, rogue_share=0.0),
        replace(P, power_on_w=1000.0),
    ],
)
def test_wrong_parameters_let_vt_decide(params: HouseParams) -> None:
    """Negative: a wrong range, NaN, or half a power pair — never a heat on parameters that are
    not valid."""
    decision = run([(0.0, house(zone(3)))], params)[0]
    assert decision.outcome is Outcome.DEFER
    assert decision.reason is HouseReason.BAD_PARAMS


@pytest.mark.parametrize("heating", [True, False])
def test_every_defer_leaves_the_state_as_given(heating: bool) -> None:
    """Negative: bad parameters, no clock, VT unknown, no readable zone — the plugin does not judge
    and forgets nothing."""
    state = HouseState(heating=heating)
    cases = [
        (house(zone(3)), replace(P, ignores=-1.0), 0.0),
        (house(zone(3)), P, math.nan),
        (house(zone(3), allowed=None), P, 0.0),
        (house(), P, 0.0),
    ]
    for given, params, now in cases:
        decision = decide(state, given, params, now)
        assert decision.outcome is Outcome.DEFER
        assert decision.state == state


def test_deferring_keeps_the_state() -> None:
    """VT decides while the plugin cannot judge; the plugin's own flag stays as it was."""
    decisions = run([(0.0, house(zone(1))), (700.0, house())])
    assert outcomes(decisions) == ["heat", "defer"]
    assert decisions[1].reason is HouseReason.NO_ZONE_DATA
    assert decisions[1].state == HouseState(heating=True)


def test_deferring_keeps_the_power_criterion_held() -> None:
    """The state kept over a defer is what holds VT's power criterion between P_off and P_on."""

    def at(demand: float, allowed: object = True) -> HouseInput:
        return house(zone(0, demand=demand, power_w=2000.0), allowed=allowed)

    decisions = run([(0.0, at(0.5)), (1.0, at(0.5, allowed=None)), (2.0, at(0.3))], POWER)
    assert outcomes(decisions) == ["heat", "defer", "heat"]
    assert decisions[1].reason is HouseReason.VT_UNKNOWN
    assert decisions[2].reason is HouseReason.POWER


def test_a_clock_that_goes_back_changes_nothing() -> None:
    """Negative: with no timer, a time that jumps back restarts nothing and holds nothing."""
    calling, quiet = house(zone(1)), house(zone(0))
    decisions = run([(5000.0, calling), (10.0, quiet), (11.0, calling)])
    assert outcomes(decisions) == ["heat", "idle", "heat"]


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
