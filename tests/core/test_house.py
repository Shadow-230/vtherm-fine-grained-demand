"""The house's decision: the zones' weighted requests (full and partial), the real opening, VT's
power criterion kept, and the hard limits — and "VT decides" when the plugin cannot judge. No
boiler timer: the boiler's run times are Smart Boiler's or the boiler's own.

Written from plan-0.1 item B (§5, §6.3, §8.3), not from the code. Every limit is a draft until the
simulator (P3): the cases run at the plan's default values (call on 1, off 0; power pair 1000 /
600 W; persistence 300 s). Times are in seconds.
"""

from __future__ import annotations

import dataclasses
import itertools
import math
import random
from collections.abc import Sequence
from dataclasses import replace
from typing import Any

import pytest

from custom_components.vtherm_fine_grained_demand.core.house import (
    UNREADABLE,
    Decision,
    HouseInput,
    HouseReason,
    HouseState,
    Outcome,
    ZoneCall,
    call_of,
    decide,
)
from custom_components.vtherm_fine_grained_demand.core.params import HouseParams, ZoneParams
from custom_components.vtherm_fine_grained_demand.core.zone import (
    Block,
    Reason,
    ZoneInput,
    ZoneResult,
    ZoneState,
    step_zone,
)

P = HouseParams()
POWER = replace(P, power_on_w=1000.0, power_off_w=600.0)
DIRTY = HouseState(heating=True, power=True, power_since=10.0, deferred_since=5.0)


def zone(
    request: object = 0.0,
    weight: object = 1.0,
    open: object = True,
    opening_known: object = True,
    power_demand: object = 0.0,
    power_w: object = None,
    readable: object = True,
) -> ZoneCall:
    """One zone as the house sees it: open and known by default."""
    return ZoneCall(
        request=request,
        weight=weight,
        readable=readable,
        open=open,
        opening_known=opening_known,
        power_demand=power_demand,
        power_w=power_w,
    )


def house(*zones: ZoneCall, allowed: object = True) -> HouseInput:
    return HouseInput(zones=tuple(zones), heating_allowed=allowed)


def pz(demand: float, allowed: object = True, **changes: Any) -> HouseInput:
    """One zone of 2000 W asking nothing itself, its power demand as given."""
    return house(zone(0.0, power_demand=demand, power_w=2000.0, **changes), allowed=allowed)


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


def reasons(decisions: list[Decision]) -> list[HouseReason]:
    return [d.reason for d in decisions]


# -- the contract's names ----------------------------------------------------------------------


def test_the_reasons_are_exactly_the_eleven_of_the_contract() -> None:
    assert [reason.value for reason in HouseReason] == [
        "requests",
        "held",
        "power",
        "no_requests",
        "no_opening",
        "vt_stopped",
        "vt_unknown",
        "no_zone_data",
        "no_clock",
        "bad_params",
        "opening_unknown",
    ]
    assert [outcome.value for outcome in Outcome] == ["heat", "idle", "defer"]


def test_the_call_the_input_the_state_and_the_decision_have_the_contracts_fields() -> None:
    assert [f.name for f in dataclasses.fields(ZoneCall)] == [
        "request",
        "weight",
        "readable",
        "open",
        "opening_known",
        "power_demand",
        "power_w",
    ]
    assert [f.name for f in dataclasses.fields(HouseInput)] == ["zones", "heating_allowed"]
    assert [f.name for f in dataclasses.fields(HouseState)] == [
        "heating",
        "power",
        "power_since",
        "deferred_since",
    ]
    assert [f.name for f in dataclasses.fields(Decision)] == [
        "outcome",
        "reason",
        "weighted",
        "power_w",
        "state",
    ]
    assert HouseState() == HouseState(
        heating=False, power=False, power_since=None, deferred_since=None
    )


def test_the_house_has_no_boiler_timer() -> None:
    """Negative: the house's state holds the call, the power criterion and a defer — no hold, no
    rest, no delay before stopping, no starts budget."""
    for old in ("min_burn_s", "min_off_s", "off_debounce_s", "starts"):
        assert old not in HouseState.__dataclass_fields__
        assert old not in HouseParams.__dataclass_fields__
        with pytest.raises(TypeError):
            replace(P, **{old: 60.0})
    assert not any("burn" in reason.value or "rest" in reason.value for reason in HouseReason)


# -- the weighted sum of full and partial requests -----------------------------------------------


def test_one_full_request_starts_the_boiler() -> None:
    decision = run([(0.0, house(zone(1.0), zone(0.0)))])[0]
    assert decision.outcome is Outcome.HEAT
    assert decision.reason is HouseReason.REQUESTS
    assert decision.weighted == 1.0
    assert decision.state == HouseState(heating=True)


@pytest.mark.parametrize(
    ("zones", "expected", "reason", "weighted"),
    [
        ((zone(1.0),), "heat", HouseReason.REQUESTS, 1.0),
        ((zone(0.5),), "idle", HouseReason.NO_REQUESTS, 0.5),  # one partial request is not a call
        ((zone(0.5), zone(0.5)), "heat", HouseReason.REQUESTS, 1.0),
        ((zone(0.5, weight=2.0),), "heat", HouseReason.REQUESTS, 1.0),  # may start it alone
        ((zone(0.5, weight=3.0),), "heat", HouseReason.REQUESTS, 1.5),
        ((zone(1.0, weight=0.0),), "idle", HouseReason.NO_REQUESTS, 0.0),  # weight 0: never
        ((zone(1.0, weight=0.5),), "idle", HouseReason.NO_REQUESTS, 0.5),
        ((zone(0.5, weight=0.5), zone(0.5)), "idle", HouseReason.NO_REQUESTS, 0.75),
        ((zone(1.0), zone(0.5), zone(0.0)), "heat", HouseReason.REQUESTS, 1.5),
        ((), "defer", HouseReason.NO_ZONE_DATA, 0.0),
    ],
)
def test_the_house_sums_weight_times_request(
    zones: tuple[ZoneCall, ...], expected: str, reason: HouseReason, weighted: float
) -> None:
    decision = run([(0.0, house(*zones))])[0]
    assert decision.outcome.value == expected
    assert decision.reason is reason
    assert decision.weighted == weighted


def test_the_house_calls_at_a_sum_of_one_exactly() -> None:
    just_under = run([(0.0, house(zone(0.5), zone(0.4999)))])[0]
    assert just_under.outcome is Outcome.IDLE


def test_a_call_with_a_wider_on_limit_needs_the_sum() -> None:
    wide = replace(P, call_on=2.0, call_off=1.0)
    steps = [
        (0.0, house(zone(1.0))),  # 1: under call_on
        (60.0, house(zone(1.0), zone(1.0))),  # 2: calls
        (120.0, house(zone(1.0), zone(0.5))),  # 1.5: held, above call_off
        (180.0, house(zone(1.0))),  # 1.0: not above call_off: off
        (240.0, house(zone(1.0), zone(0.5))),  # 1.5: under call_on, no restart
    ]
    decisions = run(steps, wide)
    assert outcomes(decisions) == ["idle", "heat", "heat", "idle", "idle"]
    assert reasons(decisions) == [
        HouseReason.NO_REQUESTS,
        HouseReason.REQUESTS,
        HouseReason.HELD,
        HouseReason.NO_REQUESTS,
        HouseReason.NO_REQUESTS,
    ]


# -- the pair: on at one full request, off only when no zone asks ----------------------------------


def test_a_call_goes_on_while_any_request_remains_and_off_when_none_does() -> None:
    steps = [
        (0.0, house(zone(1.0))),
        (60.0, house(zone(0.5))),
        (120.0, house(zone(0.0))),
        (180.0, house(zone(0.5))),
    ]
    decisions = run(steps)
    assert outcomes(decisions) == ["heat", "heat", "idle", "idle"]
    assert reasons(decisions) == [
        HouseReason.REQUESTS,
        HouseReason.HELD,
        HouseReason.NO_REQUESTS,
        HouseReason.NO_REQUESTS,  # a partial request does not restart the call
    ]
    assert [d.state.heating for d in decisions] == [True, True, False, False]
    assert [d.state.deferred_since for d in decisions] == [None] * 4


def test_with_the_off_limit_raised_a_call_ends_at_that_sum() -> None:
    raised = replace(P, call_off=0.5)
    decisions = run([(0.0, house(zone(1.0))), (60.0, house(zone(0.5)))], raised)
    assert outcomes(decisions) == ["heat", "idle"]
    assert decisions[1].reason is HouseReason.NO_REQUESTS


def test_the_call_follows_the_requests_with_no_timer() -> None:
    """No hold after the last request, no rest before the next: the boiler side's, not ours."""
    steps = [
        (0.0, house(zone(1.0))),
        (5.0, house(zone(1.0))),
        (10.0, house(zone(0.0))),
        (11.0, house(zone(1.0))),
        (12.0, house(zone(0.0))),
    ]
    assert outcomes(run(steps)) == ["heat", "heat", "idle", "heat", "idle"]


# -- the real opening ------------------------------------------------------------------------------


def test_a_full_request_with_a_closed_emitter_does_not_call() -> None:
    decision = run([(0.0, house(zone(1.0, open=False, opening_known=True)))])[0]
    assert decision.outcome is Outcome.IDLE
    assert decision.reason is HouseReason.NO_OPENING
    assert decision.weighted == 0.0
    assert decision.state == HouseState()


def test_a_partial_request_with_a_closed_emitter_is_no_request_at_all() -> None:
    decision = run([(0.0, house(zone(0.5, open=False)))])[0]
    assert decision.outcome is Outcome.IDLE
    assert decision.reason is HouseReason.NO_REQUESTS


def test_an_open_partial_zone_that_may_start_alone_calls_beside_a_closed_full_one() -> None:
    decision = run([(0.0, house(zone(0.5, weight=2.0), zone(1.0, open=False)))])[0]
    assert decision.outcome is Outcome.HEAT
    assert decision.reason is HouseReason.REQUESTS
    assert decision.weighted == 1.0  # the closed zone counts nothing


def test_a_switch_zone_counts_in_its_relays_on_phase_only() -> None:
    """Weight 2 asking half, the relay on and off by turns over six steps."""
    steps = [
        (60.0 * i, house(zone(0.5, weight=2.0, open=i % 2 == 0, opening_known=True)))
        for i in range(6)
    ]
    decisions = run(steps)
    assert outcomes(decisions) == ["heat", "idle", "heat", "idle", "heat", "idle"]
    assert reasons(decisions)[:2] == [HouseReason.REQUESTS, HouseReason.NO_OPENING]


def test_a_call_held_by_a_half_ends_when_that_zone_closes_and_none_other_is_open() -> None:
    steps = [
        (0.0, house(zone(1.0))),
        (60.0, house(zone(0.5))),
        (120.0, house(zone(0.5, open=False))),
        (180.0, house(zone(0.5))),
    ]
    decisions = run(steps)
    assert outcomes(decisions) == ["heat", "heat", "idle", "idle"]
    assert decisions[1].reason is HouseReason.HELD
    assert decisions[2].reason is HouseReason.NO_OPENING
    assert decisions[3].reason is HouseReason.NO_REQUESTS


def test_a_call_held_by_a_half_goes_on_while_another_zone_is_open() -> None:
    steps = [
        (0.0, house(zone(1.0), zone(0.5))),
        (60.0, house(zone(0.5, open=False), zone(0.5))),
    ]
    decisions = run(steps)
    assert outcomes(decisions) == ["heat", "heat"]
    assert decisions[1].reason is HouseReason.HELD
    assert decisions[1].weighted == 0.5


def test_the_call_ends_at_the_first_step_no_open_zone_asks() -> None:
    steps = [(60.0 * i, house(zone(1.0, open=i < 3), zone(0.0))) for i in range(6)]
    assert outcomes(run(steps)) == ["heat", "heat", "heat", "idle", "idle", "idle"]


def test_an_open_emitter_with_no_request_adds_nothing() -> None:
    """Contradictory: a zone open with nothing asked and no power demand."""
    decision = run([(0.0, house(zone(0.0, open=True, power_demand=0.0)))], POWER)[0]
    assert decision.outcome is Outcome.IDLE
    assert decision.reason is HouseReason.NO_REQUESTS
    assert (decision.weighted, decision.power_w) == (0.0, 0.0)


# -- an unknown opening: "VT decides" ------------------------------------------------------------

UNKNOWN_FULL = zone(1.0, open=False, opening_known=False)


def test_a_full_request_with_an_unknown_opening_and_no_other_zone_open_hands_over_to_vt() -> None:
    decision = run([(0.0, house(UNKNOWN_FULL))])[0]
    assert decision.outcome is Outcome.DEFER
    assert decision.reason is HouseReason.OPENING_UNKNOWN
    assert decision.weighted == 0.0
    assert decision.state == HouseState(deferred_since=0.0)


def test_the_same_zone_beside_an_open_one_asking_fully_is_a_call() -> None:
    decision = run([(0.0, house(UNKNOWN_FULL, zone(1.0)))])[0]
    assert decision.outcome is Outcome.HEAT
    assert decision.reason is HouseReason.REQUESTS
    assert decision.weighted == 1.0


def test_an_unknown_zone_beside_a_known_closed_full_one_still_hands_over() -> None:
    decision = run([(0.0, house(UNKNOWN_FULL, zone(1.0, open=False)))])[0]
    assert decision.outcome is Outcome.DEFER
    assert decision.reason is HouseReason.OPENING_UNKNOWN


def test_the_zone_that_would_tip_the_call_if_open_hands_it_over() -> None:
    """A known open half (weight 1) does not call; with the unknown zone it would: VT decides."""
    decision = run([(0.0, house(UNKNOWN_FULL, zone(0.5)))])[0]
    assert decision.outcome is Outcome.DEFER
    assert decision.reason is HouseReason.OPENING_UNKNOWN


def test_an_unknown_half_alone_would_not_call_even_if_open() -> None:
    decision = run([(0.0, house(zone(0.5, open=False, opening_known=False)))])[0]
    assert decision.outcome is Outcome.IDLE
    assert decision.reason is HouseReason.NO_REQUESTS


def test_an_unknown_zone_asking_nothing_is_no_reason_to_hand_over() -> None:
    quiet = zone(0.0, open=False, opening_known=False, power_demand=0.0, power_w=2000.0)
    decision = run([(0.0, house(quiet))], POWER)[0]
    assert decision.outcome is Outcome.IDLE
    assert decision.reason is HouseReason.NO_REQUESTS


def test_an_unknown_zone_of_weight_zero_asks_nothing() -> None:
    decision = run([(0.0, house(zone(1.0, weight=0.0, open=False, opening_known=False)))])[0]
    assert decision.outcome is Outcome.IDLE
    assert decision.reason is HouseReason.NO_REQUESTS


@pytest.mark.parametrize("known", [None, "yes", 1, 1.0, 0, "", [True]])
def test_a_wrong_opening_known_is_an_unknown_opening(known: object) -> None:
    """Negative: anything but ``True`` is read the cautious way — the opening is not known."""
    decision = run([(0.0, house(zone(1.0, open=False, opening_known=known)))])[0]
    assert decision.outcome is Outcome.DEFER
    assert decision.reason is HouseReason.OPENING_UNKNOWN


@pytest.mark.parametrize("known", [None, "yes", 1, False])
def test_a_zone_open_is_counted_whatever_it_says_of_knowing(known: object) -> None:
    """Contradictory: open and not known — ``open`` decides what is counted."""
    decision = run([(0.0, house(zone(1.0, open=True, opening_known=known)))])[0]
    assert decision.outcome is Outcome.HEAT
    assert decision.reason is HouseReason.REQUESTS


def test_the_power_criterion_held_by_a_zone_whose_opening_turns_unknown_hands_over() -> None:
    state = HouseState(heating=True, power=True)
    unknown = zone(0.0, open=False, opening_known=False, power_demand=0.5, power_w=2000.0)
    decision = run([(0.0, house(unknown))], POWER, state)[0]
    assert decision.outcome is Outcome.DEFER
    assert decision.reason is HouseReason.OPENING_UNKNOWN
    assert decision.state == replace(state, deferred_since=0.0)


@pytest.mark.parametrize("state", [HouseState(), HouseState(heating=True)])
def test_without_the_power_criterion_the_same_zone_asks_nothing(state: HouseState) -> None:
    unknown = zone(0.0, open=False, opening_known=False, power_demand=0.5, power_w=2000.0)
    decision = run([(0.0, house(unknown))], P, state)[0]
    assert decision.outcome is Outcome.IDLE
    assert decision.reason is HouseReason.NO_REQUESTS
    assert decision.weighted == 0.0


def test_an_unknown_opening_for_a_step_during_a_held_call_hands_over_then_resumes() -> None:
    steps = [
        (0.0, house(zone(1.0))),
        (60.0, house(zone(0.5))),
        (120.0, house(zone(0.5, open=False, opening_known=False))),
        (180.0, house(zone(0.5))),
    ]
    decisions = run(steps)
    assert outcomes(decisions) == ["heat", "heat", "defer", "heat"]
    assert decisions[2].reason is HouseReason.OPENING_UNKNOWN
    assert decisions[2].state == HouseState(heating=True, deferred_since=120.0)
    assert decisions[3].reason is HouseReason.HELD
    assert decisions[3].state == HouseState(heating=True)


@pytest.mark.parametrize(("back", "outcome"), [(419.0, "heat"), (420.0, "idle")])
def test_an_unknown_opening_for_the_persistence_starts_the_call_afresh(
    back: float, outcome: str
) -> None:
    """Unknown from 120: back by 119 + 300 s the call is still held, from 300 s it starts afresh
    — and a partial request does not start a call."""
    unknown = house(zone(0.5, open=False, opening_known=False))
    steps = [
        (0.0, house(zone(1.0))),
        (60.0, house(zone(0.5))),
        (120.0, unknown),
        (240.0, unknown),
        (back, house(zone(0.5))),
    ]
    decisions = run(steps)
    assert outcomes(decisions)[:4] == ["heat", "heat", "defer", "defer"]
    assert decisions[3].state.deferred_since == 120.0  # kept through the whole spell
    assert decisions[4].outcome.value == outcome
    if outcome == "idle":
        assert decisions[4].reason is HouseReason.NO_REQUESTS
        assert decisions[4].state == HouseState()


# -- contradictory calls, built by the zone ------------------------------------------------------


def zone_result(**changes: Any) -> ZoneResult:
    """What ``step_zone`` says of a zone at 0.9 demand and 1 K short, its emitter reading open
    (at its first step: 0.9 is under the demand limit, so it asks for nothing itself)."""
    given = ZoneInput(
        heating_allowed=True,
        window_open=False,
        fresh=True,
        demand=0.9,
        current=20.0,
        target=21.0,
        opening=True,
        cycle_s=600.0,
    )
    return step_zone(ZoneState(), replace(given, **changes), ZoneParams(), 0.0)


@pytest.mark.parametrize(
    ("changes", "block"),
    [
        ({"heating_allowed": False}, Block.ZONE_OFF),
        ({"window_open": True}, Block.WINDOW_OPEN),
    ],
)
@pytest.mark.parametrize("persist_s", [0.0, 300.0])
def test_a_zone_off_or_with_its_window_open_counts_nothing_whatever_its_emitter_says(
    changes: dict[str, Any], block: Block, persist_s: float
) -> None:
    """Negative: 50 000 W at 0.9 demand with the emitter open — and the zone off or its window
    open. No request, no power: the house idles, whatever the power criterion."""
    result = zone_result(**changes)
    assert result.blocked is block
    call = call_of(result, 1.0, 50000.0)
    params = replace(POWER, persist_s=persist_s)
    decisions = run([(t, house(call)) for t in (0.0, 300.0, 600.0)], params)
    assert outcomes(decisions) == ["idle", "idle", "idle"]
    assert all(d.reason is HouseReason.NO_REQUESTS for d in decisions)
    assert all(d.weighted == 0.0 and d.power_w == 0.0 for d in decisions)


def test_an_open_zone_above_its_setpoint_asks_nothing_and_adds_nothing() -> None:
    result = zone_result(demand=0.0, current=21.2, opening=True)
    assert result.open is True
    decision = run([(0.0, house(call_of(result, 1.0, 2000.0)))], POWER)[0]
    assert decision.outcome is Outcome.IDLE
    assert decision.reason is HouseReason.NO_REQUESTS
    assert (decision.weighted, decision.power_w) == (0.0, 0.0)


def test_a_zone_result_with_a_demand_feeds_the_house_and_a_closed_one_does_not() -> None:
    """End to end through ``call_of``: demand 0.9 asks fully; its emitter decides if it counts."""
    open_call = call_of(zone_result(demand=1.0, opening=True), 1.0)
    closed_call = call_of(zone_result(demand=1.0, opening=False), 1.0)
    unknown_call = call_of(zone_result(demand=1.0, opening=None), 1.0)
    assert open_call.request == 1.0
    assert run([(0.0, house(open_call))])[0].outcome is Outcome.HEAT
    closed = run([(0.0, house(closed_call))])[0]
    assert (closed.outcome, closed.reason) == (Outcome.IDLE, HouseReason.NO_OPENING)
    unknown = run([(0.0, house(unknown_call))])[0]
    assert (unknown.outcome, unknown.reason) == (Outcome.DEFER, HouseReason.OPENING_UNKNOWN)


def test_a_zone_short_of_its_setpoint_feeds_the_power_criterion_when_open() -> None:
    """1 K short, demand 0.9, 2000 W: 1800 W held 300 s — through the zone's own result."""
    short = zone_result(demand=0.6, current=20.5, opening=True)  # asks nothing itself yet
    assert short.power_demand == 0.6
    call = call_of(short, 1.0, 2000.0)
    decisions = run([(0.0, house(call)), (300.0, house(call))], POWER)
    assert outcomes(decisions) == ["idle", "heat"]
    assert decisions[1].reason is HouseReason.POWER
    assert decisions[1].power_w == pytest.approx(1200.0)


# -- No call without a real opening: the invariants over a grid ----------------------------------

NOW = 1000.0
REQUESTS = (0.0, 0.5, 1.0)
WEIGHTS = (0.0, 1.0, 2.0)
BOOLS = (True, False)
POWER_DEMANDS = (0.0, 0.5)
POWER_WS = (None, 3000.0)
CALLS = [
    zone(request, weight, is_open, known, power_demand, power_w)
    for request, weight, is_open, known, power_demand, power_w in itertools.product(
        REQUESTS, WEIGHTS, BOOLS, BOOLS, POWER_DEMANDS, POWER_WS
    )
]


def _adds(call: ZoneCall, params: HouseParams) -> bool:
    """The call adds to the weighted sum, or to the power sum a set power pair can act on."""
    weighted = call.weight * call.request > 0.0  # type: ignore[operator]
    power = (
        params.power_on_w is not None
        and call.power_w is not None
        and call.power_w * call.power_demand > 0.0  # type: ignore[operator]
    )
    return bool(weighted or power)


def _check_invariants(
    decision: Decision,
    calls: Sequence[ZoneCall],
    params: HouseParams,
    state: HouseState,
    label: object,
) -> None:
    open_calls = [c for c in calls if c.readable is True and c.open is True]
    unknown_calls = [c for c in calls if c.readable is True and c.opening_known is not True]
    if decision.outcome is Outcome.HEAT:
        assert any(_adds(c, params) for c in open_calls), label
    # Liveness: VT allows it, the parameters and the clock are valid, and one readable open zone
    # asks enough alone — the plugin calls.
    if any(c.weight * c.request >= params.call_on for c in open_calls):  # type: ignore[operator]
        assert decision.outcome is Outcome.HEAT, label
    if decision.reason is HouseReason.OPENING_UNKNOWN:
        assert decision.outcome is Outcome.DEFER, label
        assert any(_adds(c, params) for c in unknown_calls), label
        consistent = all(c.open is not True for c in unknown_calls)  # open and unknown: a clash
        if params.power_on_w is None and consistent:
            # no power criterion: the openings that are unknown could have decided the call
            # (B-21), through the weighted requests alone
            could = decision.weighted + sum(
                c.weight * c.request  # type: ignore[operator]
                for c in unknown_calls
            )
            assert could > params.call_off if state.heating else could >= params.call_on, label
    if decision.reason is HouseReason.NO_OPENING:
        assert decision.outcome is Outcome.IDLE, label
    assert decision.weighted >= 0.0, label
    assert decision.power_w >= 0.0, label


def _grid_params() -> list[HouseParams]:
    return [replace(base, persist_s=persist) for base in (P, POWER) for persist in (0.0, 300.0)]


def _grid_states(persist: float) -> list[HouseState]:
    return [
        HouseState(heating=heating, power=power, power_since=since)
        for heating in BOOLS
        for power in BOOLS
        for since in (None, NOW - persist + 1.0)
    ]


def _every_state_and_params() -> list[tuple[HouseState, HouseParams]]:
    return [
        (state, params) for params in _grid_params() for state in _grid_states(params.persist_s)
    ]


def test_with_one_zone_every_heat_has_an_open_zone_that_adds() -> None:
    """The full product: 144 calls × 8 states × 4 parameter sets."""
    for call in CALLS:
        for state, params in _every_state_and_params():
            decision = decide(state, house(call), params, NOW)
            _check_invariants(decision, [call], params, state, (call, state, params))


def test_with_two_zones_every_heat_has_an_open_zone_that_adds() -> None:
    """Every pair of calls, each against four (state, parameters) pairs drawn with a fixed seed
    (the whole product would run for many seconds)."""
    rng = random.Random(20261217)
    combos = _every_state_and_params()
    for first, second in itertools.product(CALLS, repeat=2):
        for state, params in rng.sample(combos, 4):
            decision = decide(state, house(first, second), params, NOW)
            _check_invariants(
                decision, [first, second], params, state, (first, second, state, params)
            )


def test_with_three_zones_every_heat_has_an_open_zone_that_adds() -> None:
    """A fixed seeded sample of 5 000 triples."""
    rng = random.Random(20261218)
    combos = _every_state_and_params()
    for _ in range(5000):
        calls = [rng.choice(CALLS) for _ in range(3)]
        state, params = rng.choice(combos)
        decision = decide(state, house(*calls), params, NOW)
        _check_invariants(decision, calls, params, state, (calls, state, params))


# -- VT's power criterion: a pair and a persistence ----------------------------------------------


def test_the_power_criterion_starts_after_the_persistence_and_holds_down_to_p_off() -> None:
    """One zone of 2000 W: 0.5 is P_on, held 300 s; 0.3 is P_off, still held; 0.29 is under it."""
    decisions = run([(0.0, pz(0.5)), (299.0, pz(0.5)), (300.0, pz(0.5))], POWER)
    assert outcomes(decisions) == ["idle", "idle", "heat"]
    assert reasons(decisions)[:2] == [HouseReason.NO_REQUESTS, HouseReason.NO_REQUESTS]
    assert decisions[2].reason is HouseReason.POWER
    assert decisions[2].power_w == pytest.approx(1000.0)
    assert decisions[2].state == HouseState(heating=True, power=True)


def test_the_power_criterion_holds_between_its_limits() -> None:
    steps = [(0.0, pz(0.5)), (300.0, pz(0.5))] + [(300.0 + 60.0 * i, pz(0.3)) for i in range(1, 41)]
    decisions = run(steps, POWER)
    assert all(d.outcome is Outcome.HEAT and d.reason is HouseReason.POWER for d in decisions[1:])


def test_the_power_criterion_stops_after_the_persistence_under_p_off() -> None:
    steps = [
        (0.0, pz(0.5)),
        (300.0, pz(0.5)),
        (360.0, pz(0.29)),  # 580 W: under P_off, pending from here
        (659.0, pz(0.29)),
        (660.0, pz(0.29)),
    ]
    decisions = run(steps, POWER)
    assert outcomes(decisions) == ["idle", "heat", "heat", "heat", "idle"]
    assert decisions[4].reason is HouseReason.NO_REQUESTS
    assert decisions[4].state == HouseState()


def test_a_dip_under_p_on_before_the_persistence_restarts_the_wait() -> None:
    steps = [
        (0.0, pz(0.5)),
        (100.0, pz(0.4)),  # 800 W: under P_on
        (200.0, pz(0.5)),
        (300.0, pz(0.5)),
        (499.0, pz(0.5)),
        (500.0, pz(0.5)),
    ]
    assert outcomes(run(steps, POWER)) == ["idle", "idle", "idle", "idle", "idle", "heat"]


def test_a_rise_over_p_off_before_the_persistence_keeps_the_call() -> None:
    steps = [
        (0.0, pz(0.5)),
        (300.0, pz(0.5)),
        (360.0, pz(0.29)),
        (500.0, pz(0.3)),  # back at P_off: the pending stop is dropped
        (700.0, pz(0.29)),  # pending again
        (999.0, pz(0.29)),
        (1000.0, pz(0.29)),
    ]
    assert outcomes(run(steps, POWER)) == ["idle", "heat", "heat", "heat", "heat", "heat", "idle"]


def test_without_a_persistence_the_power_criterion_acts_at_once() -> None:
    """The four outcomes of the earlier test: 0.49 idle, 0.5 heat, 0.3 heat, 0.29 idle."""
    instant = replace(POWER, persist_s=0.0)
    steps = [(0.0, pz(0.49)), (1.0, pz(0.5)), (2.0, pz(0.3)), (3.0, pz(0.29))]
    decisions = run(steps, instant)
    assert outcomes(decisions) == ["idle", "heat", "heat", "idle"]
    assert decisions[1].reason is HouseReason.POWER
    assert decisions[1].power_w == pytest.approx(1000.0)


def test_the_power_criterion_is_off_by_default() -> None:
    decision = run([(0.0, house(zone(0.0, power_demand=1.0, power_w=50000.0)))])[0]
    assert decision.outcome is Outcome.IDLE
    assert decision.reason is HouseReason.NO_REQUESTS


def test_the_power_of_several_zones_adds_up() -> None:
    both = house(
        zone(0.0, power_demand=0.5, power_w=1000.0),
        zone(0.0, power_demand=0.5, power_w=1000.0),
    )
    decisions = run([(0.0, both), (300.0, both)], POWER)
    assert outcomes(decisions) == ["idle", "heat"]
    assert decisions[1].power_w == pytest.approx(1000.0)


def test_a_closed_zone_or_a_zero_power_demand_adds_nothing() -> None:
    closed = house(zone(0.0, open=False, power_demand=0.5, power_w=2000.0))
    quiet = house(zone(0.0, power_demand=0.0, power_w=2000.0))
    for given in (closed, quiet):
        decisions = run([(0.0, given), (300.0, given), (600.0, given)], POWER)
        assert outcomes(decisions) == ["idle", "idle", "idle"]
        assert all(d.power_w == 0.0 for d in decisions)
        assert all(d.reason is HouseReason.NO_REQUESTS for d in decisions)


def test_a_request_while_the_power_criterion_holds_the_call_is_a_request() -> None:
    state = HouseState(heating=True, power=True)
    given = house(zone(1.0, power_demand=0.3, power_w=2000.0))
    decision = run([(0.0, given)], POWER, state)[0]
    assert decision.outcome is Outcome.HEAT
    assert decision.reason is HouseReason.REQUESTS


def test_a_call_held_by_power_and_a_request_hands_over_to_the_request() -> None:
    """The request ends and the power criterion (state on) still holds the call."""
    state = HouseState(heating=True, power=True)
    steps = [
        (0.0, house(zone(1.0, power_demand=0.3, power_w=2000.0))),
        (60.0, house(zone(0.0, power_demand=0.3, power_w=2000.0))),
    ]
    decisions = run(steps, POWER, state)
    assert outcomes(decisions) == ["heat", "heat"]
    assert [d.reason for d in decisions] == [HouseReason.REQUESTS, HouseReason.POWER]


@pytest.mark.parametrize(
    ("demand", "power_w"),
    [
        (math.nan, 2000.0),
        (0.9, math.nan),
        (0.9, -2000.0),
        (45.0, 2000.0),
        (1.5, 2000.0),
        (0.9, "2000"),
        (None, 2000.0),
        (0.9, None),
        (True, 2000.0),
        (0.9, True),
        (10**400, 2000.0),
        (0.9, 10**400),
        (0.9, math.inf),
    ],
)
def test_wrong_power_data_add_nothing(demand: object, power_w: object) -> None:
    """Negative: NaN, a percentage given as 45, a negative or textual power, a bool, infinity."""
    quiet = house(zone(0.0, power_demand=demand, power_w=power_w))
    decisions = run([(0.0, quiet), (300.0, quiet)], POWER)
    assert outcomes(decisions) == ["idle", "idle"]
    assert all(d.power_w == 0.0 for d in decisions)


# -- the power criterion held while every zone closes ---------------------------------------------


def test_the_call_is_dropped_at_once_when_the_only_zone_closes_though_power_still_holds() -> None:
    """Power on, then the only zone shuts at 360: no call from that step (not 300 s later); the
    criterion's own state survives, so it resumes at once when the zone opens again."""
    steps = [
        (0.0, pz(0.5)),
        (300.0, pz(0.5)),
        (360.0, pz(0.5, open=False)),
        (420.0, pz(0.3)),
    ]
    decisions = run(steps, POWER)
    assert outcomes(decisions) == ["idle", "heat", "idle", "heat"]
    assert decisions[2].reason is HouseReason.NO_OPENING
    assert decisions[2].power_w == 0.0
    assert decisions[2].state.power is True  # the criterion's state is kept
    assert decisions[3].reason is HouseReason.POWER


def test_a_zone_reopening_just_within_the_persistence_resumes_the_call() -> None:
    steps = [
        (0.0, pz(0.5)),
        (300.0, pz(0.5)),
        (360.0, pz(0.5, open=False)),
        (659.0, pz(0.3)),
    ]
    decisions = run(steps, POWER)
    assert outcomes(decisions) == ["idle", "heat", "idle", "heat"]
    assert decisions[3].reason is HouseReason.POWER


def test_a_zone_closed_beyond_the_persistence_ends_the_criterion() -> None:
    steps = [
        (0.0, pz(0.5)),
        (300.0, pz(0.5)),
        (360.0, pz(0.5, open=False)),
        (660.0, pz(0.5, open=False)),
        (720.0, pz(0.3)),  # 600 W: not at P_on, and the criterion is off
    ]
    decisions = run(steps, POWER)
    assert outcomes(decisions) == ["idle", "heat", "idle", "idle", "idle"]
    assert decisions[2].reason is HouseReason.NO_OPENING
    assert decisions[3].state.power is False
    assert decisions[4].reason is HouseReason.NO_REQUESTS


def test_the_power_criterion_held_by_a_zone_of_unknown_opening_hands_over_after_it_closes() -> None:
    """The criterion on, the only zone's opening unknown: VT decides (not "no heat")."""
    steps = [
        (0.0, pz(0.5)),
        (300.0, pz(0.5)),
        (360.0, pz(0.5, open=False, opening_known=False)),
    ]
    decisions = run(steps, POWER)
    assert outcomes(decisions) == ["idle", "heat", "defer"]
    assert decisions[2].reason is HouseReason.OPENING_UNKNOWN


# -- the hard limits -------------------------------------------------------------------------------


def test_vt_stopped_ends_the_call_at_once_and_clears_the_state() -> None:
    decisions = run([(0.0, house(zone(1.0))), (5.0, house(zone(1.0), allowed=False))])
    assert outcomes(decisions) == ["heat", "idle"]
    assert decisions[1].reason is HouseReason.VT_STOPPED
    assert decisions[1].state == HouseState()
    assert decisions[1].weighted == 1.0  # the sums are still reported


def test_vt_stopped_clears_every_part_of_the_state() -> None:
    decision = decide(DIRTY, house(zone(1.0), allowed=False), POWER, 100.0)
    assert (decision.outcome, decision.reason) == (Outcome.IDLE, HouseReason.VT_STOPPED)
    assert decision.state == HouseState()


def test_vt_stopped_drops_the_held_power_criterion() -> None:
    """After VT's own stop, the power criterion starts again from P_on, not from P_off."""
    steps = [
        (0.0, pz(0.5)),
        (300.0, pz(0.5)),
        (360.0, pz(0.5, allowed=False)),
        (420.0, pz(0.3)),
    ]
    assert outcomes(run(steps, POWER)) == ["idle", "heat", "idle", "idle"]


@pytest.mark.parametrize("allowed", [None, "on", 1, 0, "off", 1.0])
def test_vt_state_unknown_lets_vt_decide(allowed: object) -> None:
    """Negative: VT's own state unknown or wrongly typed — the plugin does not judge."""
    decision = run([(0.0, house(zone(1.0), allowed=allowed))])[0]
    assert decision.outcome is Outcome.DEFER
    assert decision.reason is HouseReason.VT_UNKNOWN
    assert decision.weighted == 1.0
    assert decision.state == HouseState(deferred_since=0.0)


@pytest.mark.parametrize(
    "zones",
    [
        (),
        (zone(1.0, readable=False), zone(0.5, readable=False)),
        (zone(1.0, readable="yes"), zone(1.0, readable=None), zone(1.0, readable=1)),
    ],
)
def test_no_readable_zone_lets_vt_decide(zones: tuple[ZoneCall, ...]) -> None:
    """Negative: when the plugin cannot see a single zone, VT's thresholds decide."""
    decision = run([(0.0, house(*zones))])[0]
    assert decision.outcome is Outcome.DEFER
    assert decision.reason is HouseReason.NO_ZONE_DATA
    assert decision.weighted == 0.0
    assert decision.state == HouseState(deferred_since=0.0)


def test_an_unreadable_zone_asks_for_nothing() -> None:
    decision = run([(0.0, house(zone(1.0, readable=False), zone(0.0)))])[0]
    assert decision.outcome is Outcome.IDLE
    assert decision.weighted == 0.0


@pytest.mark.parametrize("now", [math.nan, math.inf, -math.inf, "0", None, True, False, 10**400])
def test_no_usable_clock_lets_vt_decide_and_clears_the_state(now: Any) -> None:
    decision = decide(DIRTY, house(zone(1.0)), POWER, now)
    assert decision.outcome is Outcome.DEFER
    assert decision.reason is HouseReason.NO_CLOCK
    assert (decision.weighted, decision.power_w) == (0.0, 0.0)
    assert decision.state == HouseState()


@pytest.mark.parametrize(
    "params",
    [
        replace(P, call_on=0.5),
        replace(P, call_on=math.nan),
        replace(P, call_on=1.0, call_off=1.0),
        replace(P, persist_s=math.nan),
        replace(P, persist_s=-1.0),
        replace(P, rogue_share=0.0),
        replace(P, power_on_w=1000.0),
        replace(P, power_off_w=600.0),
        replace(P, power_on_w=0.0, power_off_w=0.0),
        replace(P, power_on_w=1000.0, power_off_w=0.0),  # B-19: the "off" limit is at least 1 W
        replace(P, power_on_w=1000.0, power_off_w=0.999),
        replace(P, power_on_w=600.0, power_off_w=1000.0),
        replace(P, power_on_w=True, power_off_w=0.0),
    ],
)
def test_wrong_parameters_let_vt_decide_and_clear_the_state(params: HouseParams) -> None:
    """Negative: a wrong range, NaN, a swapped or half a power pair, a power on limit of 0 W —
    never a heat on parameters that are not valid."""
    decision = decide(DIRTY, house(zone(1.0)), params, 100.0)
    assert decision.outcome is Outcome.DEFER
    assert decision.reason is HouseReason.BAD_PARAMS
    assert (decision.weighted, decision.power_w) == (0.0, 0.0)
    assert decision.state == HouseState()


def test_the_checks_come_in_the_contracts_order() -> None:
    """Mixed-up: everything wrong at once — parameters first, then the clock, then VT, then the
    zones."""
    bad = replace(P, call_on=0.5)
    nothing = house(zone(1.0, readable=False), allowed=None)
    assert decide(DIRTY, nothing, bad, math.nan).reason is HouseReason.BAD_PARAMS
    assert decide(DIRTY, nothing, P, math.nan).reason is HouseReason.NO_CLOCK
    assert decide(DIRTY, nothing, P, 100.0).reason is HouseReason.VT_UNKNOWN
    stopped = house(zone(1.0, readable=False), allowed=False)
    assert decide(DIRTY, stopped, P, 100.0).reason is HouseReason.VT_STOPPED
    quiet = house(zone(1.0, readable=False))
    assert decide(DIRTY, quiet, P, 100.0).reason is HouseReason.NO_ZONE_DATA


# -- the defer rule: a short defer keeps the state, a long one starts afresh --------------------


def held_by_a_half() -> list[tuple[float, HouseInput]]:
    return [(0.0, house(zone(1.0))), (30.0, house(zone(0.5)))]


def test_a_defer_keeps_the_call_held_by_a_half_when_short() -> None:
    steps = [*held_by_a_half(), (60.0, house(zone(0.5), allowed=None)), (120.0, house(zone(0.5)))]
    decisions = run(steps)
    assert outcomes(decisions) == ["heat", "heat", "defer", "heat"]
    assert decisions[1].reason is HouseReason.HELD
    assert decisions[2].reason is HouseReason.VT_UNKNOWN
    assert decisions[2].state == HouseState(heating=True, deferred_since=60.0)
    assert decisions[3].reason is HouseReason.HELD
    assert decisions[3].state == HouseState(heating=True)


@pytest.mark.parametrize(("back", "outcome"), [(359.0, "heat"), (360.0, "idle")])
def test_a_defer_of_the_persistence_starts_the_call_afresh(back: float, outcome: str) -> None:
    """Unknown from 60: back by 299 s the call is held, from 300 s a half does not start a call."""
    unknown = house(zone(0.5), allowed=None)
    steps = [*held_by_a_half(), (60.0, unknown), (200.0, unknown), (back, house(zone(0.5)))]
    decisions = run(steps)
    assert outcomes(decisions)[2:4] == ["defer", "defer"]
    assert decisions[3].state.deferred_since == 60.0
    assert decisions[4].outcome.value == outcome
    if outcome == "idle":
        assert decisions[4].reason is HouseReason.NO_REQUESTS
        assert decisions[4].state == HouseState()


def test_with_no_persistence_any_defer_starts_afresh() -> None:
    instant = replace(P, persist_s=0.0)
    steps = [*held_by_a_half(), (60.0, house(zone(0.5), allowed=None)), (61.0, house(zone(0.5)))]
    assert outcomes(run(steps, instant)) == ["heat", "heat", "defer", "idle"]


def test_a_power_criterion_held_between_its_limits_survives_a_short_defer_not_a_long_one() -> None:
    def power_steps(back: float) -> list[tuple[float, HouseInput]]:
        return [
            (0.0, pz(0.5)),
            (300.0, pz(0.5)),
            (360.0, pz(0.3)),
            (420.0, pz(0.3, allowed=None)),
            (back, pz(0.3)),
        ]

    short = run(power_steps(719.0), POWER)
    assert outcomes(short) == ["idle", "heat", "heat", "defer", "heat"]
    assert short[4].reason is HouseReason.POWER
    long = run(power_steps(720.0), POWER)
    assert outcomes(long) == ["idle", "heat", "heat", "defer", "idle"]  # 600 W: not at P_on
    assert long[4].reason is HouseReason.NO_REQUESTS


def test_a_clock_gone_back_past_the_defer_starts_afresh() -> None:
    steps = [
        *held_by_a_half(),
        (1000.0, house(zone(0.5), allowed=None)),
        (500.0, house(zone(0.5))),
    ]
    decisions = run(steps)
    assert outcomes(decisions) == ["heat", "heat", "defer", "idle"]
    assert decisions[3].state == HouseState()


def test_a_defer_after_a_clock_gone_back_restarts_the_spell_at_the_earlier_time() -> None:
    unknown = house(zone(0.5), allowed=None)
    decisions = run([*held_by_a_half(), (1000.0, unknown), (500.0, unknown)])
    assert decisions[2].state.deferred_since == 1000.0
    assert decisions[3].state.deferred_since == 500.0


def test_a_decision_that_is_not_a_defer_clears_the_spell() -> None:
    steps = [*held_by_a_half(), (60.0, house(zone(0.5), allowed=None)), (90.0, house(zone(0.5)))]
    assert run(steps)[3].state.deferred_since is None


def test_a_clock_gone_back_never_calls_at_once_on_power() -> None:
    """The persistence is not measured from a start in the future: no instant call."""
    state = HouseState(power_since=5000.0)
    decision = run([(100.0, pz(0.5))], POWER, state)[0]
    assert decision.outcome is Outcome.IDLE


def test_a_clock_gone_back_never_stops_the_power_criterion_at_once() -> None:
    state = HouseState(heating=True, power=True, power_since=5000.0)
    decision = run([(100.0, pz(0.29))], POWER, state)[0]
    assert decision.outcome is Outcome.HEAT
    assert decision.reason is HouseReason.POWER


# -- wrong calls add nothing -----------------------------------------------------------------------

WRONG_CALLS = [
    zone(2.0),
    zone(-0.5),
    zone(math.nan),
    zone(math.inf),
    zone("1"),
    zone(True),
    zone(None),
    zone(10**400),
    zone(1.0, weight=math.nan),
    zone(1.0, weight=-1.0),
    zone(1.0, weight=math.inf),
    zone(1.0, weight="2"),
    zone(1.0, weight=None),
    zone(1.0, weight=True),
    zone(1.0, weight=4.0),
    zone(1.0, weight=10**400),
    zone(1.0, open="yes"),
    zone(1.0, open=1),
    zone(1.0, open=None),
    zone(1.0, readable="yes"),
    zone(1.0, readable=1),
    zone(1.0, readable=None),
    zone(0.0, power_demand=1.5, power_w=50000.0),
    zone(0.0, power_demand=math.nan, power_w=50000.0),
    zone(0.0, power_demand=True, power_w=50000.0),
    zone(0.0, power_demand=0.9, power_w=-2000.0),
    zone(0.0, power_demand=0.9, power_w="2000"),
    zone(0.0, power_demand=0.9, power_w=math.nan),
]


@pytest.mark.parametrize("call", WRONG_CALLS, ids=repr)
def test_a_wrong_call_adds_nothing(call: ZoneCall) -> None:
    """Negative: each beside a valid quiet zone — the house never heats on a wrong value, and its
    sums stay at zero."""
    quiet = zone(0.0)
    for params in (P, POWER):
        decision = run([(0.0, house(call, quiet)), (300.0, house(call, quiet))], params)[1]
        assert decision.outcome is Outcome.IDLE
        assert decision.weighted == 0.0
        assert decision.power_w == 0.0


# -- call_of ---------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "block",
    [None, *Block],
)
def test_call_of_copies_the_result_and_reads_whether_the_zone_is_known(block: Block | None) -> None:
    result = ZoneResult(
        request=0.5,
        reason=Reason.PARTIAL_SHORTFALL,
        open=True,
        opening_known=True,
        grade=2,
        blocked=block,
        demand=0.9,
        shortfall=0.2,
        power_demand=0.4,
        waiting_s=0.0,
        state=ZoneState(),
    )
    call = call_of(result, 2.0, 1500.0)
    assert call == ZoneCall(
        request=0.5,
        weight=2.0,
        readable=block not in UNREADABLE,
        open=True,
        opening_known=True,
        power_demand=0.4,
        power_w=1500.0,
    )
    assert call.readable is (block in (None, Block.ZONE_OFF, Block.WINDOW_OPEN))


def test_a_zone_off_is_known_a_zone_without_data_is_not() -> None:
    assert UNREADABLE == {Block.BAD_PARAMS, Block.NO_CLOCK, Block.STALE, Block.NO_DATA}


def test_call_of_copies_an_unknown_opening_and_the_power_default() -> None:
    result = ZoneResult(1.0, Reason.DEMAND, False, False, 0, None, 1.0, 0.0, 0.0, 0.0, ZoneState())
    call = call_of(result, 1.0)
    assert call.open is False
    assert call.opening_known is False
    assert call.power_w is None
    assert call.request == 1.0


# -- never crashes, never decides wrong ------------------------------------------------------------

ODD = {
    "request": [0.0, 0.5, 1.0, 2, -0.5, math.nan, "1", True, None, math.inf, 10**400],
    "weight": [0.0, 1.0, 2.0, math.nan, -1, math.inf, "2", None, 10**400],
    "readable": [True, True, True, False, "yes", None],
    "open": [True, True, False, "yes", 1, None],
    "opening_known": [True, True, False, None, "yes", 1],
    "power_demand": [0.0, 0.5, 1.5, math.nan, True, None],
    "power_w": [None, 0.0, 2000.0, -2000.0, "2000", math.nan, math.inf],
}


def test_whatever_it_is_given_the_house_decides_nothing_wrong() -> None:
    """A seeded sample of odd calls, states and parameters: no crash, and a heat always rests on a
    zone that is readable, open and asks with a valid weight and request (or power)."""
    rng = random.Random(20261219)
    for _ in range(4000):
        calls = [
            ZoneCall(**{name: rng.choice(values) for name, values in ODD.items()})
            for _ in range(rng.randint(0, 4))
        ]
        state = HouseState(
            heating=rng.choice(BOOLS),
            power=rng.choice(BOOLS),
            power_since=rng.choice([None, 900.0, 5000.0]),
            deferred_since=rng.choice([None, 900.0, 5000.0]),
        )
        params = rng.choice([P, POWER])
        allowed = rng.choice([True, True, True, False, None, 1])
        decision = decide(state, house(*calls, allowed=allowed), params, NOW)
        assert isinstance(decision.outcome, Outcome)
        assert isinstance(decision.reason, HouseReason)
        assert math.isfinite(decision.weighted)
        assert math.isfinite(decision.power_w)
        assert decision.weighted >= 0.0
        assert decision.power_w >= 0.0
        if decision.outcome is Outcome.HEAT:
            assert allowed is True
            valid = [c for c in calls if c.readable is True and c.open is True]
            assert valid, (calls, state, params)
        if decision.reason is HouseReason.OPENING_UNKNOWN:
            assert any(c.readable is True and c.opening_known is not True for c in calls)
        if decision.outcome is not Outcome.DEFER:
            assert decision.state.deferred_since is None


# -- the power criterion's role: it holds a call only once it has been started -------------------


def test_a_request_call_is_not_held_by_a_power_sum_that_never_reached_the_on_limit() -> None:
    """900 W (2000 W × 0.45) is between P_off (600) and P_on (1000): a call started by a full
    request is not held by it once the request ends — the criterion was never on."""
    asking = house(zone(1.0, power_demand=0.45, power_w=2000.0))
    quiet = house(zone(0.0, power_demand=0.45, power_w=2000.0))
    first = decide(HouseState(), asking, POWER, 0.0)
    assert (first.outcome, first.reason) == (Outcome.HEAT, HouseReason.REQUESTS)
    assert first.state == HouseState(heating=True)
    assert first.power_w == pytest.approx(900.0)
    second = decide(first.state, quiet, POWER, 60.0)
    assert (second.outcome, second.reason) == (Outcome.IDLE, HouseReason.NO_REQUESTS)
    assert second.state.power is False
    assert second.state.heating is False


def test_the_twin_with_the_criterion_already_on_holds_the_call() -> None:
    quiet = house(zone(0.0, power_demand=0.45, power_w=2000.0))
    state = HouseState(heating=True, power=True)
    decision = decide(state, quiet, POWER, 60.0)
    assert (decision.outcome, decision.reason) == (Outcome.HEAT, HouseReason.POWER)
    assert decision.state.power is True


# -- B-20: a zone whose mode or window is unknown is unreadable ----------------------------------


@pytest.mark.parametrize("changes", [{"heating_allowed": None}, {"window_open": None}])
def test_every_zone_with_an_unknown_mode_or_window_hands_the_decision_to_vt(
    changes: dict[str, Any],
) -> None:
    """Negative: with every zone's mode (or window) unknown the house cannot judge: "VT decides",
    not "no heat"."""
    results = [zone_result(demand=0.5, **changes) for _ in range(3)]
    assert all(r.blocked is Block.STALE for r in results)
    calls = [call_of(r, 1.0, 1000.0) for r in results]
    assert all(c.readable is False for c in calls)
    decision = run([(0.0, house(*calls))], POWER)[0]
    assert decision.outcome is Outcome.DEFER
    assert decision.reason is HouseReason.NO_ZONE_DATA


def test_one_zone_off_for_certain_is_a_known_zone_that_asks_nothing() -> None:
    results = [zone_result(heating_allowed=False), zone_result(window_open=True)]
    decision = run([(0.0, house(*(call_of(r, 1.0) for r in results)))])[0]
    assert (decision.outcome, decision.reason) == (Outcome.IDLE, HouseReason.NO_REQUESTS)


# -- B-21: an unknown opening hands over only where it could decide the call ----------------------

CLOSED_FULL = zone(1.0, open=False)


def test_a_known_closed_full_zone_beside_an_unknown_half_is_no_opening_not_a_defer() -> None:
    """The unknown half (weight 1) cannot make the sum reach 1: the plugin's "no opening" stands."""
    decision = run([(0.0, house(CLOSED_FULL, zone(0.5, open=False, opening_known=False)))])[0]
    assert (decision.outcome, decision.reason) == (Outcome.IDLE, HouseReason.NO_OPENING)
    assert decision.state == HouseState()


def test_a_known_closed_full_zone_beside_an_unknown_full_one_hands_over() -> None:
    decision = run([(0.0, house(CLOSED_FULL, UNKNOWN_FULL))])[0]
    assert (decision.outcome, decision.reason) == (Outcome.DEFER, HouseReason.OPENING_UNKNOWN)


def test_an_unknown_half_that_adds_up_with_an_open_half_hands_over() -> None:
    decision = run([(0.0, house(zone(0.5), zone(0.5, open=False, opening_known=False)))])[0]
    assert (decision.outcome, decision.reason) == (Outcome.DEFER, HouseReason.OPENING_UNKNOWN)


def test_an_unknown_half_of_weight_two_could_decide_alone() -> None:
    unknown = zone(0.5, weight=2.0, open=False, opening_known=False)
    decision = run([(0.0, house(CLOSED_FULL, unknown))])[0]
    assert (decision.outcome, decision.reason) == (Outcome.DEFER, HouseReason.OPENING_UNKNOWN)


HELD = HouseState(heating=True)


def test_a_held_call_with_the_off_limit_at_zero_hands_over_for_any_unknown_request() -> None:
    """``base.heating`` True: the sum only has to stay above ``call_off`` (0)."""
    closed_half = zone(0.5, open=False)
    unknown_half = zone(0.5, open=False, opening_known=False)
    decision = run([(0.0, house(closed_half, unknown_half))], P, HELD)[0]
    assert (decision.outcome, decision.reason) == (Outcome.DEFER, HouseReason.OPENING_UNKNOWN)
    assert decision.state == replace(HELD, deferred_since=0.0)


def test_a_held_call_with_an_unknown_zone_that_asks_nothing_is_no_opening() -> None:
    closed_half = zone(0.5, open=False)
    unknown_quiet = zone(0.0, open=False, opening_known=False)
    decision = run([(0.0, house(closed_half, unknown_quiet))], P, HELD)[0]
    assert (decision.outcome, decision.reason) == (Outcome.IDLE, HouseReason.NO_OPENING)


@pytest.mark.parametrize(("call_off", "outcome"), [(0.4, Outcome.DEFER), (0.5, Outcome.IDLE)])
def test_a_held_call_hands_over_when_the_unknown_half_is_above_the_off_limit(
    call_off: float, outcome: Outcome
) -> None:
    params = replace(P, call_off=call_off)
    unknown_half = zone(0.5, open=False, opening_known=False)
    decision = run([(0.0, house(CLOSED_FULL, unknown_half))], params, HELD)[0]
    assert decision.outcome is outcome
    expected = HouseReason.OPENING_UNKNOWN if outcome is Outcome.DEFER else HouseReason.NO_OPENING
    assert decision.reason is expected


# -- purity ----------------------------------------------------------------------------------------


def test_the_input_and_state_are_never_changed() -> None:
    given, state = house(zone(1.0), zone(0.5)), HouseState(heating=True)
    first = decide(state, given, P, 0.0)
    second = decide(state, given, P, 0.0)
    assert given == house(zone(1.0), zone(0.5))
    assert state == HouseState(heating=True)
    assert first == second
