"""The house's decision: the zones' weighted requests (full and partial), the real opening, VT's
power criterion kept, and the hard limits — and "VT decides" when the plugin cannot judge. No
boiler timer: the boiler's run times are Smart Boiler's or the boiler's own.

Written from plan-0.1 item B (§5, §6.3, §8.3) and item C (§5, §6.3, §8.3: the start-up gate, the
resume delay, the explanation), not from the code. Every limit is a draft until the simulator (P3):
the cases run at pinned values (call on 1, off 0; power pair 1000 / 600 W; persistence 300 s, the
draft before D-35; no start delay). Times are in seconds. B's cases start from a house whose gate
is open (``HouseState(started=True)``) unless a case is about the gate.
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
    Role,
    ZoneCall,
    ZoneShare,
    call_of,
    decide,
)
from custom_components.vtherm_fine_grained_demand.core.never import NeverState, never_reasons
from custom_components.vtherm_fine_grained_demand.core.params import (
    CheckParams,
    HouseParams,
    ZoneParams,
    check_errors,
)
from custom_components.vtherm_fine_grained_demand.core.rogue import RogueState, is_rogue
from custom_components.vtherm_fine_grained_demand.core.zone import (
    Block,
    Reason,
    ZoneInput,
    ZoneResult,
    ZoneState,
    step_zone,
)

P = HouseParams(persist_s=300.0)
"""The house values the plan's draft started from (before D-35: the persistence 300 s, the
defaults' is 180 s), pinned: the cases judge the persistence's mechanics in minutes of their own."""
POWER = replace(P, power_on_w=1000.0, power_off_w=600.0)
STARTED = HouseState(started=True)
DIRTY = HouseState(
    heating=True,
    power=True,
    power_since=10.0,
    deferred_since=5.0,
    started=True,
    armed_since=7.0,
    resume_since=8.0,
)


def zone(
    request: object = 0.0,
    weight: object = 1.0,
    open: object = True,
    opening_known: object = True,
    power_demand: object = 0.0,
    power_w: object = None,
    readable: object = True,
    reason: object = Reason.NONE,
    settled: object = True,
) -> ZoneCall:
    """One zone as the house sees it: open, known and settled by default."""
    return ZoneCall(
        request=request,
        weight=weight,
        readable=readable,
        open=open,
        opening_known=opening_known,
        power_demand=power_demand,
        power_w=power_w,
        reason=reason,
        settled=settled,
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
    """Each (time, input) in turn, the state carried over; the gate starts open unless a state
    is given."""
    state = state if state is not None else STARTED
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


def roles(decision: Decision) -> list[Role]:
    return [share.role for share in decision.zones]


# -- the contract's names ----------------------------------------------------------------------


def test_the_reasons_are_exactly_the_thirteen_of_the_contract() -> None:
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
        "starting",
        "resuming",
    ]
    assert [outcome.value for outcome in Outcome] == ["heat", "idle", "defer"]


def test_the_roles_are_exactly_the_six_of_the_contract() -> None:
    assert [role.value for role in Role] == [
        "counted",
        "power_only",
        "closed",
        "opening_unknown",
        "quiet",
        "unreadable",
    ]


def test_the_call_the_input_the_state_and_the_decision_have_the_contracts_fields() -> None:
    assert [f.name for f in dataclasses.fields(ZoneCall)] == [
        "request",
        "weight",
        "readable",
        "open",
        "opening_known",
        "power_demand",
        "power_w",
        "reason",
        "settled",
    ]
    assert [f.name for f in dataclasses.fields(HouseInput)] == ["zones", "heating_allowed"]
    assert [f.name for f in dataclasses.fields(HouseState)] == [
        "heating",
        "power",
        "power_since",
        "deferred_since",
        "started",
        "armed_since",
        "resume_since",
    ]
    assert [f.name for f in dataclasses.fields(Decision)] == [
        "outcome",
        "reason",
        "weighted",
        "power_w",
        "state",
        "zones",
        "power_on",
    ]
    assert [f.name for f in dataclasses.fields(ZoneShare)] == [
        "role",
        "reason",
        "asked",
        "weighted",
        "power_w",
        "settled",
    ]
    assert HouseState() == HouseState(
        heating=False,
        power=False,
        power_since=None,
        deferred_since=None,
        started=False,
        armed_since=None,
        resume_since=None,
    )


def test_a_share_is_frozen() -> None:
    share = ZoneShare(Role.QUIET, None, 0.0, 0.0, 0.0, True)
    with pytest.raises(dataclasses.FrozenInstanceError):
        share.asked = 1.0  # type: ignore[misc]


def test_the_house_has_no_boiler_timer() -> None:
    """Negative: the house's state holds the call, the power criterion, a defer, the gate and the
    resume delay — no hold, no rest, no delay before stopping, no starts budget."""
    for old in ("min_burn_s", "min_off_s", "off_debounce_s", "starts"):
        assert old not in HouseState.__dataclass_fields__
        assert old not in HouseParams.__dataclass_fields__
        with pytest.raises(TypeError):
            replace(P, **{old: 60.0})
    assert not any("burn" in reason.value or "rest" in reason.value for reason in HouseReason)
    assert not any("delay" in field or "off" in field for field in HouseState.__dataclass_fields__)


# -- the weighted sum of full and partial requests -----------------------------------------------


def test_one_full_request_starts_the_boiler() -> None:
    decision = run([(0.0, house(zone(1.0), zone(0.0)))])[0]
    assert decision.outcome is Outcome.HEAT
    assert decision.reason is HouseReason.REQUESTS
    assert decision.weighted == 1.0
    assert decision.state == HouseState(heating=True, started=True)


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
    assert decision.state == STARTED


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
    assert decision.state == HouseState(started=True, deferred_since=0.0)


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
    assert roles(decision) == [Role.OPENING_UNKNOWN]


@pytest.mark.parametrize("known", [None, "yes", 1, False])
def test_a_zone_open_is_counted_whatever_it_says_of_knowing(known: object) -> None:
    """Contradictory: open and not known — ``open`` decides what is counted."""
    decision = run([(0.0, house(zone(1.0, open=True, opening_known=known)))])[0]
    assert decision.outcome is Outcome.HEAT
    assert decision.reason is HouseReason.REQUESTS


def test_the_power_criterion_held_by_a_zone_whose_opening_turns_unknown_hands_over() -> None:
    state = HouseState(heating=True, power=True, started=True)
    unknown = zone(0.0, open=False, opening_known=False, power_demand=0.5, power_w=2000.0)
    decision = run([(0.0, house(unknown))], POWER, state)[0]
    assert decision.outcome is Outcome.DEFER
    assert decision.reason is HouseReason.OPENING_UNKNOWN
    assert decision.state == replace(state, deferred_since=0.0)


@pytest.mark.parametrize("state", [STARTED, HouseState(heating=True, started=True)])
def test_without_the_power_criterion_the_same_zone_asks_nothing(state: HouseState) -> None:
    unknown = zone(0.0, open=False, opening_known=False, power_demand=0.5, power_w=2000.0)
    decision = run([(0.0, house(unknown))], P, state)[0]
    assert decision.outcome is Outcome.IDLE
    assert decision.reason is HouseReason.NO_REQUESTS
    assert decision.weighted == 0.0


def test_an_unknown_opening_for_a_step_during_a_held_call_hands_over_then_resumes() -> None:
    """The step after the defer judges again (a held call stays held) but answers RESUMING for
    ``persist_s``, then the plugin's own answer."""
    steps = [
        (0.0, house(zone(1.0))),
        (60.0, house(zone(0.5))),
        (120.0, house(zone(0.5, open=False, opening_known=False))),
        (180.0, house(zone(0.5))),
        (479.0, house(zone(0.5))),
        (480.0, house(zone(0.5))),
    ]
    decisions = run(steps)
    assert outcomes(decisions) == ["heat", "heat", "defer", "defer", "defer", "heat"]
    assert decisions[2].reason is HouseReason.OPENING_UNKNOWN
    assert decisions[2].state == HouseState(heating=True, started=True, deferred_since=120.0)
    assert decisions[3].reason is HouseReason.RESUMING
    assert decisions[3].state == HouseState(heating=True, started=True, resume_since=180.0)
    assert decisions[4].reason is HouseReason.RESUMING
    assert decisions[5].reason is HouseReason.HELD
    assert decisions[5].state == HouseState(heating=True, started=True)


@pytest.mark.parametrize(("back", "outcome"), [(419.0, "heat"), (420.0, "idle")])
def test_an_unknown_opening_for_the_persistence_starts_the_call_afresh(
    back: float, outcome: str
) -> None:
    """Unknown from 120: back by 119 + 300 s the call is still held, from 300 s it starts afresh —
    and a partial request does not start a call. Either way the first step back answers RESUMING,
    carrying the judged state: the difference shows once the delay is over."""
    unknown = house(zone(0.5, open=False, opening_known=False))
    steps = [
        (0.0, house(zone(1.0))),
        (60.0, house(zone(0.5))),
        (120.0, unknown),
        (240.0, unknown),
        (back, house(zone(0.5))),
        (back + 300.0, house(zone(0.5))),
    ]
    decisions = run(steps)
    assert outcomes(decisions)[:4] == ["heat", "heat", "defer", "defer"]
    assert decisions[3].state.deferred_since == 120.0  # kept through the whole spell
    assert (decisions[4].outcome, decisions[4].reason) == (Outcome.DEFER, HouseReason.RESUMING)
    assert decisions[4].state.heating is (outcome == "heat")
    assert decisions[5].outcome.value == outcome
    if outcome == "idle":
        assert decisions[5].reason is HouseReason.NO_REQUESTS
        assert decisions[5].state == STARTED
    else:
        assert decisions[5].reason is HouseReason.HELD


# -- contradictory calls, built by the zone ------------------------------------------------------


def zone_result(**changes: Any) -> ZoneResult:
    """What ``step_zone`` says of a zone at 0.9 demand and 1 K short, its emitter reading open
    (at its first step: 0.9 is under the demand limit, so it asks for nothing itself). The opening
    is pinned at 0 s, the draft's: the zone counts at once, whatever the plugin's default delay."""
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
    return step_zone(ZoneState(), replace(given, **changes), ZoneParams(opening_s=0.0), 0.0)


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
        assert decision.state.started is True, label
    # Liveness: VT allows it, the parameters and the clock are valid, and one readable open zone
    # asks enough alone — the plugin calls (the grid's states hold no defer, so no resume delay).
    if any(c.weight * c.request >= params.call_on for c in open_calls):  # type: ignore[operator]
        assert decision.outcome is Outcome.HEAT, label
    if decision.reason is HouseReason.OPENING_UNKNOWN:
        assert decision.outcome is Outcome.DEFER, label
        assert any(_adds(c, params) for c in unknown_calls), label
        assert Role.OPENING_UNKNOWN in roles(decision), label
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
        assert (
            Role.CLOSED in roles(decision)
            or Role.OPENING_UNKNOWN in roles(decision)
            or (decision.power_on)
        ), label
    assert decision.weighted >= 0.0, label
    assert decision.power_w >= 0.0, label
    _check_explanation(decision, calls, params, label)


def _check_explanation(
    decision: Decision, calls: Sequence[ZoneCall], params: HouseParams, label: object
) -> None:
    """Item C: the shares are one per call in the order given, consistent with their call, and
    their sums are the decision's."""
    if decision.reason in (HouseReason.BAD_PARAMS, HouseReason.NO_CLOCK):
        assert decision.zones == (), label
        assert decision.power_on is False, label
        assert decision.state == HouseState(), label
        return
    assert isinstance(decision.zones, tuple), label
    assert len(decision.zones) == len(calls), label
    assert isinstance(decision.power_on, bool), label
    for call, share in zip(calls, decision.zones, strict=True):
        assert isinstance(share.role, Role), label
        assert share.settled is (call.settled is True), label
        assert share.reason is (call.reason if isinstance(call.reason, Reason) else None), label
        assert share.asked >= share.weighted >= 0.0, label
        assert share.power_w >= 0.0, label
        if call.readable is not True:
            assert share.role is Role.UNREADABLE, label
            assert (share.asked, share.weighted, share.power_w) == (0.0, 0.0, 0.0), label
        else:
            assert share.role is not Role.UNREADABLE, label
        if call.open is not True:
            assert (share.weighted, share.power_w) == (0.0, 0.0), label
        if share.role is Role.COUNTED:
            assert (call.readable, call.open) == (True, True), label
            assert share.weighted > 0.0, label
        if share.weighted > 0.0:
            assert share.role is Role.COUNTED, label
        if share.role is Role.CLOSED:
            assert call.opening_known is True, label
            assert share.weighted == 0.0, label
        if share.role is Role.OPENING_UNKNOWN:
            assert call.opening_known is not True, label
            assert share.weighted == 0.0, label
        if share.role is Role.POWER_ONLY:
            assert params.power_on_w is not None, label
            assert share.power_w > 0.0, label
    assert sum(s.weighted for s in decision.zones) == pytest.approx(decision.weighted, abs=1e-9)
    assert sum(s.power_w for s in decision.zones) == pytest.approx(decision.power_w, abs=1e-6)


def _grid_params() -> list[HouseParams]:
    return [replace(base, persist_s=persist) for base in (P, POWER) for persist in (0.0, 300.0)]


def _grid_states(persist: float) -> list[HouseState]:
    return [
        HouseState(heating=heating, power=power, power_since=since, started=started)
        for heating in BOOLS
        for power in BOOLS
        for since in (None, NOW - persist + 1.0)
        for started in BOOLS
    ]


def _every_state_and_params() -> list[tuple[HouseState, HouseParams]]:
    return [
        (state, params) for params in _grid_params() for state in _grid_states(params.persist_s)
    ]


def test_with_one_zone_every_heat_has_an_open_zone_that_adds() -> None:
    """The full product: 144 calls × 16 states × 4 parameter sets."""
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
    assert decisions[2].power_on is True
    assert decisions[0].power_on is False
    assert decisions[2].state == HouseState(heating=True, power=True, started=True)


def test_the_power_criterion_holds_between_its_limits() -> None:
    steps = [(0.0, pz(0.5)), (300.0, pz(0.5))] + [(300.0 + 60.0 * i, pz(0.3)) for i in range(1, 41)]
    decisions = run(steps, POWER)
    assert all(d.outcome is Outcome.HEAT and d.reason is HouseReason.POWER for d in decisions[1:])
    assert all(d.power_on for d in decisions[1:])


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
    assert decisions[4].state == STARTED
    assert decisions[4].power_on is False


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
    assert decision.power_on is False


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
    state = HouseState(heating=True, power=True, started=True)
    given = house(zone(1.0, power_demand=0.3, power_w=2000.0))
    decision = run([(0.0, given)], POWER, state)[0]
    assert decision.outcome is Outcome.HEAT
    assert decision.reason is HouseReason.REQUESTS


def test_a_call_held_by_power_and_a_request_hands_over_to_the_request() -> None:
    """The request ends and the power criterion (state on) still holds the call."""
    state = HouseState(heating=True, power=True, started=True)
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
    assert all(share.power_w == 0.0 for d in decisions for share in d.zones)
    assert all(d.power_on is False for d in decisions)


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


def test_no_opening_held_by_the_power_criterion_names_the_closed_zone_and_the_power() -> None:
    """B's step 10(a): the power criterion still on within its persistence while no open zone adds.
    The only zone closes at 360 with its power demand unchanged: no call, ``NO_OPENING``, the
    criterion on, the zone a ``CLOSED`` one (it asks through the power term); open again at 420
    the call resumes."""
    steps = [
        (0.0, pz(0.6)),
        (300.0, pz(0.6)),
        (360.0, pz(0.6, open=False)),
        (420.0, pz(0.6)),
    ]
    decisions = run(steps, POWER)
    assert outcomes(decisions) == ["idle", "heat", "idle", "heat"]
    assert (decisions[1].reason, decisions[1].power_on) == (HouseReason.POWER, True)
    closed = decisions[2]
    assert closed.reason is HouseReason.NO_OPENING
    assert closed.power_on is True
    assert roles(closed) == [Role.CLOSED]
    assert closed.zones[0].asked == 0.0
    assert closed.zones[0].weighted == 0.0
    assert closed.zones[0].power_w == 0.0
    assert (decisions[3].reason, decisions[3].power_on) == (HouseReason.POWER, True)
    assert roles(decisions[3]) == [Role.POWER_ONLY]


def test_no_opening_held_by_power_with_a_zone_that_asks_nothing_is_still_no_opening() -> None:
    """The invariant's own case: at 360 the zone is closed and its power demand is 0.0, so no
    share is ``CLOSED`` or ``OPENING_UNKNOWN`` — the criterion's persistence alone holds the
    "no opening"."""
    steps = [
        (0.0, pz(0.6)),
        (300.0, pz(0.6)),
        (360.0, pz(0.0, open=False)),
    ]
    decisions = run(steps, POWER)
    assert outcomes(decisions) == ["idle", "heat", "idle"]
    last = decisions[2]
    assert last.reason is HouseReason.NO_OPENING
    assert last.power_on is True
    assert roles(last) == [Role.QUIET]


# -- the hard limits -------------------------------------------------------------------------------


def test_vt_stopped_ends_the_call_at_once_and_clears_the_call() -> None:
    decisions = run([(0.0, house(zone(1.0))), (5.0, house(zone(1.0), allowed=False))])
    assert outcomes(decisions) == ["heat", "idle"]
    assert decisions[1].reason is HouseReason.VT_STOPPED
    assert decisions[1].state == STARTED  # the call is gone; the gate stays as it was
    assert decisions[1].weighted == 1.0  # the sums are still reported
    assert decisions[1].power_on is False


def test_vt_stopped_clears_the_call_but_leaves_the_gate_as_it_was() -> None:
    decision = decide(DIRTY, house(zone(1.0), allowed=False), POWER, 100.0)
    assert (decision.outcome, decision.reason) == (Outcome.IDLE, HouseReason.VT_STOPPED)
    assert decision.state == HouseState(started=True, armed_since=7.0)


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
    assert decision.state == HouseState(started=True, deferred_since=0.0)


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
    assert decision.state == HouseState(started=True, deferred_since=0.0)
    assert roles(decision) == [Role.UNREADABLE] * len(zones)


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
    assert decision.zones == ()
    assert decision.power_on is False


@pytest.mark.parametrize(
    "params",
    [
        replace(P, call_on=0.5),
        replace(P, call_on=math.nan),
        replace(P, call_on=1.0, call_off=1.0),
        replace(P, persist_s=math.nan),
        replace(P, persist_s=-1.0),
        replace(P, power_on_w=1000.0),
        replace(P, power_off_w=600.0),
        replace(P, power_on_w=0.0, power_off_w=0.0),
        replace(P, power_on_w=1000.0, power_off_w=0.0),  # B-19: the "off" limit is at least 1 W
        replace(P, power_on_w=1000.0, power_off_w=0.999),
        replace(P, power_on_w=600.0, power_off_w=1000.0),
        replace(P, power_on_w=True, power_off_w=0.0),
        # item C's fields: each wrong on its own
        replace(P, start_delay_s=-1.0),
        replace(P, start_delay_s=math.nan),
        replace(P, start_delay_s=3600.1),
        replace(P, start_delay_s=True),
        replace(P, start_delay_s="600"),
        replace(P, start_delay_s=10**400),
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
    assert decision.zones == ()
    assert decision.power_on is False


def test_a_wrong_setting_of_the_flags_does_not_stop_the_decision() -> None:
    """C-19: the flags' settings are not the house's parameters. A wrong one silences the flags
    (``is_rogue`` False, ``never_reasons`` ()) and leaves every decision as it was: the heat is
    still asked, VT is not told to decide, and the answer is not BAD_PARAMS."""
    wrong = CheckParams(rogue_share=math.nan, rogue_min_run_s=10**400, never_s=0.0)
    assert check_errors(wrong) != []
    for field in ("rogue_share", "rogue_min_run_s", "never_s"):
        assert not hasattr(P, field)
    decision = decide(STARTED, house(zone(1.0)), P, 100.0)
    assert decision.outcome is Outcome.HEAT
    assert decision.reason is not HouseReason.BAD_PARAMS
    asked = RogueState(run_s=200000.0, asked_s=200000.0, last=0.0, over_since=0.0)
    assert is_rogue(asked, 3600.0, CheckParams(), 1.0) is True  # control
    assert is_rogue(asked, 3600.0, wrong, 1.0) is False
    spent = NeverState(last=0.0, no_rule=True, no_rule_s=1e6, unopened=True, unopened_s=1e6)
    assert never_reasons(spent, 0, CheckParams()) != ()  # control
    assert never_reasons(spent, 0, wrong) == ()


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
    """The step back judges again — the call is still held — but answers RESUMING until
    ``persist_s`` has passed; then the plugin's own answer, the call kept."""
    steps = [
        *held_by_a_half(),
        (60.0, house(zone(0.5), allowed=None)),
        (120.0, house(zone(0.5))),
        (419.0, house(zone(0.5))),
        (420.0, house(zone(0.5))),
    ]
    decisions = run(steps)
    assert outcomes(decisions) == ["heat", "heat", "defer", "defer", "defer", "heat"]
    assert decisions[1].reason is HouseReason.HELD
    assert decisions[2].reason is HouseReason.VT_UNKNOWN
    assert decisions[2].state == HouseState(heating=True, started=True, deferred_since=60.0)
    assert decisions[3].reason is HouseReason.RESUMING
    assert decisions[3].state == HouseState(heating=True, started=True, resume_since=120.0)
    assert decisions[4].reason is HouseReason.RESUMING
    assert decisions[5].reason is HouseReason.HELD
    assert decisions[5].state == HouseState(heating=True, started=True)


@pytest.mark.parametrize(("back", "outcome"), [(359.0, "heat"), (360.0, "idle")])
def test_a_defer_of_the_persistence_starts_the_call_afresh(back: float, outcome: str) -> None:
    """Unknown from 60: back by 299 s the call is held, from 300 s a half does not start a call;
    the step back answers RESUMING either way and the judged state shows the difference."""
    unknown = house(zone(0.5), allowed=None)
    steps = [
        *held_by_a_half(),
        (60.0, unknown),
        (200.0, unknown),
        (back, house(zone(0.5))),
        (back + 300.0, house(zone(0.5))),
    ]
    decisions = run(steps)
    assert outcomes(decisions)[2:4] == ["defer", "defer"]
    assert decisions[3].state.deferred_since == 60.0
    assert (decisions[4].outcome, decisions[4].reason) == (Outcome.DEFER, HouseReason.RESUMING)
    assert decisions[4].state.heating is (outcome == "heat")
    assert decisions[5].outcome.value == outcome
    if outcome == "idle":
        assert decisions[5].reason is HouseReason.NO_REQUESTS
        assert decisions[5].state == STARTED


def test_with_no_persistence_any_defer_starts_afresh() -> None:
    """``persist_s`` 0: no grace for the state and no resume delay — B's behaviour."""
    instant = replace(P, persist_s=0.0)
    steps = [*held_by_a_half(), (60.0, house(zone(0.5), allowed=None)), (61.0, house(zone(0.5)))]
    decisions = run(steps, instant)
    assert outcomes(decisions) == ["heat", "heat", "defer", "idle"]
    assert decisions[3].reason is HouseReason.NO_REQUESTS


def test_a_power_criterion_held_between_its_limits_survives_a_short_defer_not_a_long_one() -> None:
    def power_steps(back: float) -> list[tuple[float, HouseInput]]:
        return [
            (0.0, pz(0.5)),
            (300.0, pz(0.5)),
            (360.0, pz(0.3)),
            (420.0, pz(0.3, allowed=None)),
            (back, pz(0.3)),
            (back + 300.0, pz(0.3)),
        ]

    short = run(power_steps(719.0), POWER)
    assert outcomes(short) == ["idle", "heat", "heat", "defer", "defer", "heat"]
    assert (short[4].reason, short[4].power_on) == (HouseReason.RESUMING, True)
    assert short[5].reason is HouseReason.POWER
    long = run(power_steps(720.0), POWER)
    assert outcomes(long) == [
        "idle",
        "heat",
        "heat",
        "defer",
        "defer",
        "idle",
    ]  # 600 W: not at P_on
    assert (long[4].reason, long[4].power_on) == (HouseReason.RESUMING, False)
    assert long[5].reason is HouseReason.NO_REQUESTS


def test_a_clock_gone_back_past_the_defer_starts_afresh() -> None:
    steps = [
        *held_by_a_half(),
        (1000.0, house(zone(0.5), allowed=None)),
        (500.0, house(zone(0.5))),
        (800.0, house(zone(0.5))),
    ]
    decisions = run(steps)
    assert outcomes(decisions) == ["heat", "heat", "defer", "defer", "idle"]
    assert decisions[3].reason is HouseReason.RESUMING
    assert decisions[3].state == HouseState(started=True, resume_since=500.0)
    assert decisions[4].reason is HouseReason.NO_REQUESTS
    assert decisions[4].state == STARTED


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
    state = HouseState(power_since=5000.0, started=True)
    decision = run([(100.0, pz(0.5))], POWER, state)[0]
    assert decision.outcome is Outcome.IDLE


def test_a_clock_gone_back_never_stops_the_power_criterion_at_once() -> None:
    state = HouseState(heating=True, power=True, power_since=5000.0, started=True)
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
        assert all(share.weighted == 0.0 and share.power_w == 0.0 for share in decision.zones)


# -- call_of ---------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "block",
    [None, *Block],
)
@pytest.mark.parametrize("settled", [True, False])
def test_call_of_copies_the_result_and_reads_whether_the_zone_is_known(
    block: Block | None, settled: bool
) -> None:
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
        settled=settled,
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
        reason=Reason.PARTIAL_SHORTFALL,
        settled=settled,
    )
    assert call.readable is (block in (None, Block.ZONE_OFF, Block.WINDOW_OPEN))


@pytest.mark.parametrize("reason", list(Reason))
def test_call_of_copies_every_reason(reason: Reason) -> None:
    result = ZoneResult(1.0, reason, True, True, 0, None, 1.0, 0.0, 0.0, 0.0, True, ZoneState())
    assert call_of(result, 1.0).reason is reason


def test_a_zone_off_is_known_a_zone_without_data_is_not() -> None:
    assert UNREADABLE == {Block.BAD_PARAMS, Block.NO_CLOCK, Block.STALE, Block.NO_DATA}


def test_call_of_copies_an_unknown_opening_and_the_power_default() -> None:
    result = ZoneResult(
        1.0, Reason.DEMAND, False, False, 0, None, 1.0, 0.0, 0.0, 0.0, False, ZoneState()
    )
    call = call_of(result, 1.0)
    assert call.open is False
    assert call.opening_known is False
    assert call.power_w is None
    assert call.request == 1.0
    assert call.reason is Reason.DEMAND
    assert call.settled is False


def test_a_zone_built_by_step_zone_carries_its_reason_and_its_settling_into_the_house() -> None:
    result = zone_result(demand=1.0)
    assert result.reason is Reason.DEMAND
    assert result.settled is False  # its first step: known for 0 s of its 600
    call = call_of(result, 1.0)
    assert (call.reason, call.settled) == (Reason.DEMAND, False)
    settled = step_zone(result.state, a_demanding_zone(), ZoneParams(), 600.0)
    assert settled.settled is True
    assert call_of(settled, 1.0).settled is True


def a_demanding_zone() -> ZoneInput:
    return ZoneInput(
        heating_allowed=True,
        window_open=False,
        fresh=True,
        demand=1.0,
        current=20.0,
        target=21.0,
        opening=True,
        cycle_s=600.0,
    )


# -- never crashes, never decides wrong ------------------------------------------------------------

ODD = {
    "request": [0.0, 0.5, 1.0, 2, -0.5, math.nan, "1", True, None, math.inf, 10**400],
    "weight": [0.0, 1.0, 2.0, math.nan, -1, math.inf, "2", None, 10**400],
    "readable": [True, True, True, False, "yes", None],
    "open": [True, True, False, "yes", 1, None],
    "opening_known": [True, True, False, None, "yes", 1],
    "power_demand": [0.0, 0.5, 1.5, math.nan, True, None],
    "power_w": [None, 0.0, 2000.0, -2000.0, "2000", math.nan, math.inf],
    "reason": [*Reason, "demand", 1, None],
    "settled": [True, True, True, False, None, "yes", 1],
}
ODD_PARAMS = [P, POWER, replace(P, start_delay_s=600.0), replace(POWER, persist_s=0.0)]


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
            started=rng.choice(BOOLS),
            armed_since=rng.choice([None, 0.0, 300.0, 900.0, 5000.0]),
            resume_since=rng.choice([None, 900.0, 5000.0]),
        )
        params = rng.choice(ODD_PARAMS)
        allowed = rng.choice([True, True, True, False, None, 1])
        decision = decide(state, house(*calls, allowed=allowed), params, NOW)
        label = (calls, state, params, allowed)
        assert isinstance(decision.outcome, Outcome)
        assert isinstance(decision.reason, HouseReason)
        assert math.isfinite(decision.weighted)
        assert math.isfinite(decision.power_w)
        assert decision.weighted >= 0.0
        assert decision.power_w >= 0.0
        if decision.outcome is Outcome.HEAT:
            assert allowed is True
            valid = [c for c in calls if c.readable is True and c.open is True]
            assert valid, label
            assert decision.state.started is True, label
            assert decision.state.armed_since is None, label
            if params.persist_s > 0.0:
                assert state.deferred_since is None, label  # never right after a defer
        if decision.reason is HouseReason.OPENING_UNKNOWN:
            assert any(c.readable is True and c.opening_known is not True for c in calls)
            assert Role.OPENING_UNKNOWN in roles(decision), label
        if decision.reason is HouseReason.STARTING:
            every_call_known = all(c.readable is True and c.settled is True for c in calls)
            assert not every_call_known or params.start_delay_s > 0.0, label  # the delay runs
            # tied to the input state: the gate was not open, or a defer (a long one re-arms it)
            assert state.started is not True or state.deferred_since is not None, label
            assert decision.state.started is False, label
        if decision.reason is HouseReason.RESUMING:
            assert decision.outcome is Outcome.DEFER
            assert decision.state.started is True, label
            # tied to the input state: a defer to resume from, or a resume still running
            assert state.deferred_since is not None or state.resume_since is not None, label
        if decision.reason is HouseReason.NO_OPENING:
            assert (
                Role.CLOSED in roles(decision)
                or Role.OPENING_UNKNOWN in roles(decision)
                or decision.power_on
            ), label
        if decision.outcome is not Outcome.DEFER:
            assert decision.state.deferred_since is None
        _check_explanation(decision, calls, params, label)


@pytest.mark.parametrize("request_", [0.0, 0.5, 1.0])
@pytest.mark.parametrize("weight", [-0.0, 0.0])
def test_a_weight_of_zero_gives_a_share_of_plus_zero(request_: float, weight: float) -> None:
    """C-20: a share is never ``-0.0`` (a weight of ``-0.0`` times a request is not shown as a
    negative zero); the sums are plus zero too."""
    decision = decide(STARTED, house(zone(request_, weight=weight), zone(0.0)), P, 100.0)
    share = decision.zones[0]
    for value in (share.asked, share.weighted, share.power_w, decision.weighted, decision.power_w):
        assert value == 0.0
        assert math.copysign(1.0, value) == 1.0
    assert all(math.copysign(1.0, s.asked) == 1.0 for s in decision.zones)
    assert all(math.copysign(1.0, s.weighted) == 1.0 for s in decision.zones)


def test_a_positive_weight_still_shows_its_asked_and_weighted_share() -> None:
    decision = decide(STARTED, house(zone(0.5, weight=2.0)), P, 100.0)
    assert (decision.zones[0].asked, decision.zones[0].weighted) == (1.0, 1.0)


# -- the power criterion's role: it holds a call only once it has been started -------------------


def test_a_request_call_is_not_held_by_a_power_sum_that_never_reached_the_on_limit() -> None:
    """900 W (2000 W × 0.45) is between P_off (600) and P_on (1000): a call started by a full
    request is not held by it once the request ends — the criterion was never on."""
    asking = house(zone(1.0, power_demand=0.45, power_w=2000.0))
    quiet = house(zone(0.0, power_demand=0.45, power_w=2000.0))
    first = decide(STARTED, asking, POWER, 0.0)
    assert (first.outcome, first.reason) == (Outcome.HEAT, HouseReason.REQUESTS)
    assert first.state == HouseState(heating=True, started=True)
    assert first.power_w == pytest.approx(900.0)
    assert first.power_on is False
    second = decide(first.state, quiet, POWER, 60.0)
    assert (second.outcome, second.reason) == (Outcome.IDLE, HouseReason.NO_REQUESTS)
    assert second.state.power is False
    assert second.state.heating is False


def test_the_twin_with_the_criterion_already_on_holds_the_call() -> None:
    quiet = house(zone(0.0, power_demand=0.45, power_w=2000.0))
    state = HouseState(heating=True, power=True, started=True)
    decision = decide(state, quiet, POWER, 60.0)
    assert (decision.outcome, decision.reason) == (Outcome.HEAT, HouseReason.POWER)
    assert decision.state.power is True
    assert decision.power_on is True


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
    assert roles(decision) == [Role.UNREADABLE] * 3


def test_one_zone_off_for_certain_is_a_known_zone_that_asks_nothing() -> None:
    results = [zone_result(heating_allowed=False), zone_result(window_open=True)]
    decision = run([(0.0, house(*(call_of(r, 1.0) for r in results)))])[0]
    assert (decision.outcome, decision.reason) == (Outcome.IDLE, HouseReason.NO_REQUESTS)
    assert roles(decision) == [Role.QUIET, Role.QUIET]


# -- B-21: an unknown opening hands over only where it could decide the call ----------------------

CLOSED_FULL = zone(1.0, open=False)


def test_a_known_closed_full_zone_beside_an_unknown_half_is_no_opening_not_a_defer() -> None:
    """The unknown half (weight 1) cannot make the sum reach 1: the plugin's "no opening" stands."""
    decision = run([(0.0, house(CLOSED_FULL, zone(0.5, open=False, opening_known=False)))])[0]
    assert (decision.outcome, decision.reason) == (Outcome.IDLE, HouseReason.NO_OPENING)
    assert decision.state == STARTED
    assert roles(decision) == [Role.CLOSED, Role.OPENING_UNKNOWN]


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


HELD = HouseState(heating=True, started=True)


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
    given, state = house(zone(1.0), zone(0.5)), HouseState(heating=True, started=True)
    first = decide(state, given, P, 0.0)
    second = decide(state, given, P, 0.0)
    assert given == house(zone(1.0), zone(0.5))
    assert state == HouseState(heating=True, started=True)
    assert first == second


def test_the_input_and_state_are_never_changed_at_a_gate_a_defer_or_a_resume() -> None:
    gate_input = house(zone(1.0, settled=False))
    for state, given, now in [
        (HouseState(), gate_input, 0.0),
        (replace(STARTED, deferred_since=0.0), house(zone(1.0)), 60.0),
        (replace(STARTED, resume_since=0.0), house(zone(1.0)), 60.0),
        (DIRTY, house(zone(1.0), allowed=None), 60.0),
    ]:
        before = (state, given)
        first = decide(state, given, P, now)
        second = decide(state, given, P, now)
        assert (state, given) == before
        assert first == second
        assert isinstance(first.zones, tuple)


# -- item C: the start-up gate ---------------------------------------------------------------------
#
# The house starts closed: until every counted zone is readable and settled, and ``start_delay_s``
# has passed since the gate was armed, it answers DEFER / STARTING (VT decides). Once open it stays
# open; it is armed again only by a fresh state — a restart, wrong parameters, no clock, or a defer
# of ``persist_s`` or more. VT stopped leaves the gate as it was.

GATE = HouseState()
DELAYED = replace(P, start_delay_s=600.0)


def test_a_house_with_every_zone_settled_judges_at_once() -> None:
    decision = run([(0.0, house(zone(1.0), zone(0.0)))], state=GATE)[0]
    assert (decision.outcome, decision.reason) == (Outcome.HEAT, HouseReason.REQUESTS)
    assert decision.state == HouseState(heating=True, started=True)


def test_a_house_with_a_zone_not_settled_lets_vt_decide_and_arms_the_gate() -> None:
    decision = run([(0.0, house(zone(1.0), zone(0.0, settled=False)))], state=GATE)[0]
    assert (decision.outcome, decision.reason) == (Outcome.DEFER, HouseReason.STARTING)
    assert decision.state == HouseState(armed_since=0.0)
    assert decision.power_on is False
    assert [share.settled for share in decision.zones] == [True, False]
    assert len(decision.zones) == 2


@pytest.mark.parametrize("settled", [False, None, "yes", 1, 1.0, 0, "", [True], math.nan])
def test_only_a_settled_of_true_opens_the_gate(settled: object) -> None:
    """Negative: anything but ``True`` — a number, text, nothing — is not settled."""
    decision = run([(0.0, house(zone(1.0, settled=settled), zone(0.0)))], state=GATE)[0]
    assert (decision.outcome, decision.reason) == (Outcome.DEFER, HouseReason.STARTING)
    assert decision.state.started is False
    assert decision.state.heating is False
    assert [share.settled for share in decision.zones] == [False, True]


@pytest.mark.parametrize("readable", [False, None, "yes", 1])
def test_an_unreadable_zone_keeps_the_gate_closed_though_it_says_settled(readable: object) -> None:
    """The gate needs ``readable is True`` of every call as well as ``settled``."""
    given = house(zone(1.0), zone(0.0, readable=readable, settled=True))
    decision = run([(0.0, given)], state=GATE)[0]
    assert (decision.outcome, decision.reason) == (Outcome.DEFER, HouseReason.STARTING)
    assert roles(decision) == [Role.COUNTED, Role.UNREADABLE]


def test_the_gate_waits_for_the_last_zone_and_judges_the_step_it_opens() -> None:
    unsettled = house(zone(1.0), zone(0.0, settled=False))
    settled = house(zone(1.0), zone(0.0))
    decisions = run([(0.0, unsettled), (60.0, unsettled), (120.0, settled)], state=GATE)
    assert outcomes(decisions) == ["defer", "defer", "heat"]
    assert reasons(decisions) == [HouseReason.STARTING, HouseReason.STARTING, HouseReason.REQUESTS]
    assert decisions[1].state == HouseState(armed_since=0.0)  # the first step, kept
    assert decisions[2].state == HouseState(heating=True, started=True)


def test_a_house_whose_first_step_is_settled_has_no_resume_delay() -> None:
    decisions = run([(0.0, house(zone(1.0))), (60.0, house(zone(1.0)))], state=GATE)
    assert reasons(decisions) == [HouseReason.REQUESTS, HouseReason.REQUESTS]


def test_the_start_delay_runs_from_the_arming_and_counts_after_every_zone_is_settled() -> None:
    settled = house(zone(1.0))
    steps = [(0.0, settled), (300.0, settled), (599.0, settled), (600.0, settled)]
    decisions = run(steps, DELAYED, GATE)
    assert outcomes(decisions) == ["defer", "defer", "defer", "heat"]
    assert reasons(decisions)[:3] == [HouseReason.STARTING] * 3
    assert all(d.state == HouseState(armed_since=0.0) for d in decisions[:3])
    assert decisions[3].state == HouseState(heating=True, started=True)


def test_the_start_delay_is_measured_from_the_first_step_not_from_the_last_zone_settling() -> None:
    unsettled = house(zone(1.0, settled=False))
    settled = house(zone(1.0))
    decisions = run(
        [(0.0, unsettled), (400.0, settled), (599.0, settled), (600.0, settled)], DELAYED, GATE
    )
    assert reasons(decisions) == [
        HouseReason.STARTING,
        HouseReason.STARTING,
        HouseReason.STARTING,
        HouseReason.REQUESTS,
    ]


def test_with_a_delay_an_unsettled_zone_at_the_end_still_holds_the_gate() -> None:
    unsettled = house(zone(1.0, settled=False))
    decisions = run([(0.0, house(zone(1.0))), (700.0, unsettled)], DELAYED, GATE)
    assert reasons(decisions) == [HouseReason.STARTING, HouseReason.STARTING]


def test_a_gate_armed_in_the_future_is_armed_again_at_now() -> None:
    """A clock gone back past the arming: the delay is not measured from a start in the future."""
    state = HouseState(armed_since=5000.0)
    decisions = run([(100.0, house(zone(1.0))), (700.0, house(zone(1.0)))], DELAYED, state)
    assert decisions[0].reason is HouseReason.STARTING
    assert decisions[0].state == HouseState(armed_since=100.0)
    assert decisions[1].reason is HouseReason.REQUESTS


def test_an_open_gate_stays_open_when_a_zone_is_later_not_settled() -> None:
    decisions = run(
        [(0.0, house(zone(1.0))), (60.0, house(zone(1.0), zone(0.0, settled=False)))], state=GATE
    )
    assert reasons(decisions) == [HouseReason.REQUESTS, HouseReason.REQUESTS]
    assert decisions[1].state.started is True
    assert [share.settled for share in decisions[1].zones] == [True, False]


def test_an_open_gate_stays_open_when_a_zone_becomes_unreadable_among_others() -> None:
    decisions = run(
        [(0.0, house(zone(1.0))), (60.0, house(zone(1.0), zone(0.0, readable=False)))], state=GATE
    )
    assert reasons(decisions) == [HouseReason.REQUESTS, HouseReason.REQUESTS]


def test_vt_stopped_during_the_gate_answers_idle_and_leaves_the_gate_as_it_was() -> None:
    state = HouseState(armed_since=100.0)
    decision = run([(200.0, house(zone(1.0), allowed=False))], state=state)[0]
    assert (decision.outcome, decision.reason) == (Outcome.IDLE, HouseReason.VT_STOPPED)
    assert decision.state == HouseState(armed_since=100.0)
    assert decision.state.started is False
    never = run([(0.0, house(zone(1.0), allowed=False))], state=GATE)[0]
    assert never.state == HouseState()
    open_gate = run([(0.0, house(zone(1.0), allowed=False))], state=HouseState(started=True))[0]
    assert open_gate.state == STARTED


def test_the_gate_is_judged_again_after_vt_is_running_again() -> None:
    steps = [
        (0.0, house(zone(1.0, settled=False))),
        (60.0, house(zone(1.0), allowed=False)),
        (120.0, house(zone(1.0), zone(0.0, settled=False))),
        (180.0, house(zone(1.0))),
    ]
    decisions = run(steps, state=GATE)
    assert reasons(decisions) == [
        HouseReason.STARTING,
        HouseReason.VT_STOPPED,
        HouseReason.STARTING,
        HouseReason.REQUESTS,
    ]
    assert decisions[2].state == HouseState(armed_since=0.0)  # armed at the first step still


def test_vt_stopped_after_a_long_defer_arms_the_gate_again() -> None:
    """C-18: VT unknown for an hour (one call not settled), stopped, then running again: a long
    loss of VT's state is a fresh start, whichever step follows it, so the gate is closed again."""
    unsettled = house(zone(1.0), zone(0.0, settled=False))
    steps = [
        (60.0 * i, house(zone(1.0), zone(0.0, settled=False), allowed=None)) for i in range(61)
    ]
    steps += [(3660.0, house(zone(1.0), zone(0.0, settled=False), allowed=False))]
    steps += [(3720.0, unsettled)]
    decisions = run(steps)
    assert set(reasons(decisions)[:61]) == {HouseReason.VT_UNKNOWN}
    stop, back = decisions[61], decisions[62]
    assert (stop.outcome, stop.reason) == (Outcome.IDLE, HouseReason.VT_STOPPED)
    assert stop.state == HouseState()  # the gate is open no more, and nothing is armed yet
    assert (back.outcome, back.reason) == (Outcome.DEFER, HouseReason.STARTING)
    assert back.state == HouseState(armed_since=3720.0)
    assert Role.COUNTED in roles(back)
    assert [share.settled for share in back.zones] == [True, False]


def test_vt_stopped_after_a_long_defer_then_every_zone_settled_judges_at_once() -> None:
    """The twin: with every call settled the re-armed gate opens at the first running step, and
    there is no resume delay after VT stopped."""
    ok = house(zone(1.0))
    steps = [(60.0 * i, house(zone(1.0), allowed=None)) for i in range(61)]
    steps += [(3660.0, house(zone(1.0), allowed=False)), (3720.0, ok)]
    decisions = run(steps)
    assert (decisions[61].outcome, decisions[61].reason) == (Outcome.IDLE, HouseReason.VT_STOPPED)
    assert decisions[61].state == HouseState()
    assert (decisions[62].outcome, decisions[62].reason) == (Outcome.HEAT, HouseReason.REQUESTS)
    assert decisions[62].state == HouseState(heating=True, started=True)


def test_vt_stopped_after_a_long_defer_with_a_start_delay_waits_the_delay_again() -> None:
    ok = house(zone(1.0))
    steps = [(0.0, house(zone(1.0), allowed=None)), (400.0, house(zone(1.0), allowed=False))]
    steps += [(460.0, ok), (1000.0, ok), (1060.0, ok)]
    decisions = run(steps, DELAYED)
    assert decisions[1].state == HouseState()
    assert reasons(decisions)[2:] == [
        HouseReason.STARTING,  # armed at 460
        HouseReason.STARTING,  # 540 s
        HouseReason.REQUESTS,  # 600 s
    ]
    assert decisions[2].state == HouseState(armed_since=460.0)


def test_vt_stopped_after_a_short_defer_leaves_the_gate_open() -> None:
    """C-18's twin: a defer shorter than ``persist_s`` before the stop does not lose VT's state:
    the gate stays open, and the step after is judged, not STARTING."""
    steps = [
        (0.0, house(zone(1.0))),
        (60.0, house(zone(1.0), allowed=None)),
        (120.0, house(zone(1.0), allowed=None)),
        (180.0, house(zone(1.0), zone(0.0, settled=False), allowed=False)),
        (240.0, house(zone(1.0), zone(0.0, settled=False))),
    ]
    decisions = run(steps)
    stop, back = decisions[3], decisions[4]
    assert (stop.outcome, stop.reason) == (Outcome.IDLE, HouseReason.VT_STOPPED)
    assert stop.state == HouseState(started=True)
    assert back.reason is not HouseReason.STARTING
    assert (back.outcome, back.reason) == (Outcome.HEAT, HouseReason.REQUESTS)
    assert back.state.started is True


@pytest.mark.parametrize(
    ("stop_at", "armed_again"),
    [(359.0, False), (360.0, True), (361.0, True), (120.0, False)],
)
def test_the_stop_rearms_the_gate_from_a_defer_of_persist_s(
    stop_at: float, armed_again: bool
) -> None:
    """The edge: a defer from 60 s lasting 299 s keeps the gate, one of 300 s re-arms it (the
    defer's own length is measured to the stop)."""
    steps = [
        (0.0, house(zone(1.0))),
        (60.0, house(zone(1.0), allowed=None)),
        (stop_at, house(zone(1.0), allowed=False)),
    ]
    stop = run(steps)[2]
    assert (stop.outcome, stop.reason) == (Outcome.IDLE, HouseReason.VT_STOPPED)
    if armed_again:
        assert stop.state == HouseState()
    else:
        assert stop.state == HouseState(started=True)


def test_the_stop_after_a_defer_of_a_persistence_of_zero_rearms_the_gate() -> None:
    """No persistence: any defer is a long one."""
    params = replace(P, persist_s=0.0)
    steps = [
        (0.0, house(zone(1.0))),
        (60.0, house(zone(1.0), allowed=None)),
        (120.0, house(zone(1.0), allowed=False)),
    ]
    assert run(steps, params)[2].state == HouseState()


def test_the_stop_with_a_defer_started_in_the_future_rearms_the_gate() -> None:
    """A clock gone back: a defer that began after now is not a short one."""
    state = HouseState(started=True, armed_since=7.0, deferred_since=5000.0)
    stop = run([(100.0, house(zone(1.0), allowed=False))], state=state)[0]
    assert stop.reason is HouseReason.VT_STOPPED
    assert stop.state == HouseState()


def test_the_stop_with_no_defer_leaves_the_gate_as_it_was() -> None:
    state = HouseState(started=True, armed_since=7.0)
    stop = run([(100.0, house(zone(1.0), allowed=False))], state=state)[0]
    assert stop.state == state
    armed = HouseState(armed_since=7.0)
    assert run([(100.0, house(zone(1.0), allowed=False))], state=armed)[0].state == armed


def test_the_stop_after_a_long_defer_in_the_gate_clears_the_arming() -> None:
    """The arming is lost with the rest: the gate is armed again at the next judged step."""
    state = HouseState(armed_since=7.0, deferred_since=10.0)
    stop = run([(1000.0, house(zone(1.0), allowed=False))], state=state)[0]
    assert stop.state == HouseState()
    nxt = run([(1060.0, house(zone(1.0), zone(0.0, settled=False)))], state=stop.state)[0]
    assert nxt.state == HouseState(armed_since=1060.0)


@pytest.mark.parametrize(("back", "kept"), [(359.0, True), (360.0, False)])
def test_a_short_defer_during_the_gate_keeps_the_arming_and_a_long_one_clears_it(
    back: float, kept: bool
) -> None:
    """With a 600-s delay: unknown VT for 299 s keeps the arming (the delay runs on from 0), for
    300 s starts the delay afresh from the step back."""
    settled = house(zone(1.0))
    steps = [
        (0.0, settled),
        (60.0, house(zone(1.0), allowed=None)),
        (back, settled),
        (600.0, settled),
        (960.0, settled),
    ]
    decisions = run(steps, DELAYED, GATE)
    assert decisions[1].reason is HouseReason.VT_UNKNOWN
    assert decisions[1].state == HouseState(armed_since=0.0, deferred_since=60.0)
    assert decisions[2].reason is HouseReason.STARTING
    assert decisions[2].state == HouseState(armed_since=0.0 if kept else back)
    if kept:
        assert decisions[3].reason is HouseReason.REQUESTS  # 600 s since 0
    else:
        assert decisions[3].reason is HouseReason.STARTING
        assert decisions[4].reason is HouseReason.REQUESTS  # 600 s since 360


def test_after_a_defer_of_the_persistence_the_gate_is_armed_again_with_a_zone_not_settled() -> None:
    steps = [
        (0.0, house(zone(1.0))),
        (60.0, house(zone(1.0), allowed=None)),
        (360.0, house(zone(1.0), zone(0.0, settled=False))),
    ]
    decisions = run(steps)
    assert reasons(decisions) == [
        HouseReason.REQUESTS,
        HouseReason.VT_UNKNOWN,
        HouseReason.STARTING,
    ]
    assert decisions[2].state == HouseState(armed_since=360.0)


def test_after_a_defer_of_the_persistence_the_gate_with_every_zone_settled_opens_at_once() -> None:
    """…and that step answers RESUMING: the judged state is the fresh one (the call dropped)."""
    steps = [
        (0.0, house(zone(1.0))),
        (60.0, house(zone(1.0), allowed=None)),
        (360.0, house(zone(1.0))),
        (660.0, house(zone(1.0))),
    ]
    decisions = run(steps)
    assert reasons(decisions) == [
        HouseReason.REQUESTS,
        HouseReason.VT_UNKNOWN,
        HouseReason.RESUMING,
        HouseReason.REQUESTS,
    ]
    assert decisions[2].state == HouseState(heating=True, started=True, resume_since=360.0)


def test_after_a_short_defer_a_zone_not_settled_does_not_close_the_gate() -> None:
    steps = [
        (0.0, house(zone(1.0))),
        (60.0, house(zone(1.0), allowed=None)),
        (359.0, house(zone(1.0), zone(0.0, settled=False))),
    ]
    decisions = run(steps)
    assert reasons(decisions)[2] is HouseReason.RESUMING
    assert decisions[2].state.started is True


@pytest.mark.parametrize("which", ["params", "clock"])
def test_wrong_parameters_or_no_clock_clear_the_gate_and_the_next_step_arms_it_afresh(
    which: str,
) -> None:
    started = HouseState(heating=True, started=True)
    if which == "params":
        bad = decide(started, house(zone(1.0)), replace(P, start_delay_s=-1.0), 100.0)
        assert bad.reason is HouseReason.BAD_PARAMS
    else:
        bad = decide(started, house(zone(1.0)), P, math.nan)
        assert bad.reason is HouseReason.NO_CLOCK
    assert bad.state == HouseState()
    assert bad.zones == ()
    after = decide(bad.state, house(zone(1.0, settled=False)), P, 160.0)
    assert (after.outcome, after.reason) == (Outcome.DEFER, HouseReason.STARTING)
    assert after.state == HouseState(armed_since=160.0)


def test_during_starting_the_shares_still_say_what_each_zone_would_ask() -> None:
    given = house(
        zone(1.0, weight=2.0, settled=False, reason=Reason.WAITED),
        zone(0.5, open=False, reason=Reason.PARTIAL_SHORTFALL),
        zone(0.0),
    )
    decision = run([(0.0, given)], state=GATE)[0]
    assert decision.reason is HouseReason.STARTING
    assert roles(decision) == [Role.COUNTED, Role.CLOSED, Role.QUIET]
    assert [share.settled for share in decision.zones] == [False, True, True]
    assert [share.reason for share in decision.zones] == [
        Reason.WAITED,
        Reason.PARTIAL_SHORTFALL,
        Reason.NONE,
    ]
    assert decision.weighted == 2.0


# -- item C: the resume delay ---------------------------------------------------------------------

DEFERS = {
    "vt_unknown": (house(zone(1.0), allowed=None), HouseReason.VT_UNKNOWN),
    "no_zone_data": (house(zone(1.0, readable=False)), HouseReason.NO_ZONE_DATA),
    "opening_unknown": (house(UNKNOWN_FULL), HouseReason.OPENING_UNKNOWN),
}


@pytest.mark.parametrize("name", list(DEFERS))
def test_after_a_defer_for_want_of_data_the_plugin_judges_but_answers_resuming_for_persist_s(
    name: str,
) -> None:
    """A single defer step at 60, the next at 120: ``RESUMING`` at 120 and at 419 (the delay counts
    from the first judged step), the plugin's own answer at 420."""
    given, why = DEFERS[name]
    ok = house(zone(1.0))
    steps = [(0.0, ok), (60.0, given), *[(t, ok) for t in (120.0, 180.0, 300.0, 419.0, 420.0)]]
    decisions = run(steps)
    assert decisions[1].reason is why
    assert outcomes(decisions) == ["heat", "defer", "defer", "defer", "defer", "defer", "heat"]
    assert reasons(decisions)[2:6] == [HouseReason.RESUMING] * 4
    assert decisions[2].state == HouseState(heating=True, started=True, resume_since=120.0)
    assert decisions[5].state == HouseState(heating=True, started=True, resume_since=120.0)
    assert decisions[6].reason is HouseReason.REQUESTS
    assert decisions[6].state == HouseState(heating=True, started=True)


@pytest.mark.parametrize("name", list(DEFERS))
def test_a_resuming_house_has_judged_so_its_shares_and_sums_are_the_judged_ones(name: str) -> None:
    given, _ = DEFERS[name]
    ok = house(zone(1.0), zone(0.0))
    decisions = run([(0.0, ok), (60.0, given), (120.0, ok)])
    assert decisions[2].reason is HouseReason.RESUMING
    assert decisions[2].weighted == 1.0
    assert roles(decisions[2]) == [Role.COUNTED, Role.QUIET]


def test_a_new_defer_inside_the_resume_delay_restarts_it_from_the_next_judged_step() -> None:
    ok = house(zone(1.0))
    steps = [
        (0.0, ok),
        (60.0, house(zone(1.0), allowed=None)),
        (120.0, ok),  # RESUMING from 120
        (200.0, house(zone(1.0), allowed=None)),  # a new defer
        (260.0, ok),  # RESUMING from 260
        (559.0, ok),
        (560.0, ok),
    ]
    decisions = run(steps)
    assert reasons(decisions) == [
        HouseReason.REQUESTS,
        HouseReason.VT_UNKNOWN,
        HouseReason.RESUMING,
        HouseReason.VT_UNKNOWN,
        HouseReason.RESUMING,
        HouseReason.RESUMING,
        HouseReason.REQUESTS,
    ]
    assert decisions[3].state.resume_since is None
    assert decisions[4].state.resume_since == 260.0


def test_without_a_persistence_there_is_no_resume_delay() -> None:
    instant = replace(P, persist_s=0.0)
    ok = house(zone(1.0))
    decisions = run([(0.0, ok), (60.0, house(zone(1.0), allowed=None)), (61.0, ok)], instant)
    assert reasons(decisions) == [
        HouseReason.REQUESTS,
        HouseReason.VT_UNKNOWN,
        HouseReason.REQUESTS,
    ]


def test_a_resuming_house_carries_the_power_criterion_it_has_judged() -> None:
    steps = [
        (0.0, pz(0.5)),
        (300.0, pz(0.5)),
        (360.0, pz(0.5, allowed=None)),
        (420.0, pz(0.5)),
        (719.0, pz(0.5)),
        (720.0, pz(0.5)),
    ]
    decisions = run(steps, POWER)
    assert reasons(decisions) == [
        HouseReason.NO_REQUESTS,
        HouseReason.POWER,
        HouseReason.VT_UNKNOWN,
        HouseReason.RESUMING,
        HouseReason.RESUMING,
        HouseReason.POWER,
    ]
    assert decisions[3].power_on is True
    assert decisions[3].state.power is True
    assert decisions[3].power_w == pytest.approx(1000.0)
    assert roles(decisions[3]) == [Role.POWER_ONLY]


def test_there_is_no_resume_delay_after_the_gate() -> None:
    unsettled = house(zone(1.0, settled=False))
    decisions = run([(0.0, unsettled), (60.0, unsettled), (120.0, house(zone(1.0)))], state=GATE)
    assert reasons(decisions) == [
        HouseReason.STARTING,
        HouseReason.STARTING,
        HouseReason.REQUESTS,
    ]


def test_there_is_no_resume_delay_after_vt_was_stopped() -> None:
    ok = house(zone(1.0))
    decisions = run([(0.0, ok), (60.0, house(zone(1.0), allowed=False)), (120.0, ok)])
    assert reasons(decisions) == [
        HouseReason.REQUESTS,
        HouseReason.VT_STOPPED,
        HouseReason.REQUESTS,
    ]


def test_a_resume_start_in_the_future_restarts_the_delay_at_now() -> None:
    """A clock gone back: the delay is not measured from a start that has not happened yet."""
    state = HouseState(heating=True, started=True, resume_since=5000.0)
    ok = house(zone(1.0))
    decisions = run([(100.0, ok), (399.0, ok), (400.0, ok)], state=state)
    assert reasons(decisions) == [HouseReason.RESUMING, HouseReason.RESUMING, HouseReason.REQUESTS]
    assert decisions[0].state.resume_since == 100.0


def test_a_resume_start_in_the_past_is_kept() -> None:
    state = HouseState(heating=True, started=True, resume_since=100.0)
    ok = house(zone(1.0))
    decisions = run([(399.0, ok), (400.0, ok)], state=state)
    assert reasons(decisions) == [HouseReason.RESUMING, HouseReason.REQUESTS]
    assert decisions[0].state.resume_since == 100.0
    assert decisions[1].state == HouseState(heating=True, started=True)


def test_a_longer_persistence_lengthens_the_resume_delay() -> None:
    slow = replace(P, persist_s=900.0)
    ok = house(zone(1.0))
    decisions = run(
        [
            (0.0, ok),
            (60.0, house(zone(1.0), allowed=None)),
            (120.0, ok),
            (1019.0, ok),
            (1020.0, ok),
        ],
        slow,
    )
    assert reasons(decisions)[2:] == [
        HouseReason.RESUMING,
        HouseReason.RESUMING,
        HouseReason.REQUESTS,
    ]


def test_a_defer_that_keeps_idle_answers_resuming_too() -> None:
    """The delay hides the plugin's idle as well as its heat: VT decides for ``persist_s``."""
    quiet = house(zone(0.0))
    decisions = run([(0.0, quiet), (60.0, house(zone(0.0), allowed=None)), (120.0, quiet)])
    assert (decisions[2].outcome, decisions[2].reason) == (Outcome.DEFER, HouseReason.RESUMING)
    assert decisions[2].state == HouseState(started=True, resume_since=120.0)


# -- item C: the explanation (the shares) ----------------------------------------------------------

CASES = {
    "counted": (zone(1.0, weight=2.0), P, Role.COUNTED, 2.0, 2.0, 0.0),
    "power_only": (
        zone(0.0, power_demand=0.6, power_w=2000.0),
        POWER,
        Role.POWER_ONLY,
        0.0,
        0.0,
        1200.0,
    ),
    "power_not_set": (
        zone(0.0, power_demand=0.6, power_w=2000.0),
        P,
        Role.QUIET,
        0.0,
        0.0,
        1200.0,
    ),
    "closed": (zone(1.0, open=False, opening_known=True), P, Role.CLOSED, 1.0, 0.0, 0.0),
    "opening_unknown": (
        zone(1.0, open=False, opening_known=None),
        P,
        Role.OPENING_UNKNOWN,
        1.0,
        0.0,
        0.0,
    ),
    "quiet_no_request": (zone(0.0), P, Role.QUIET, 0.0, 0.0, 0.0),
    "quiet_weight_zero": (zone(1.0, weight=0.0), P, Role.QUIET, 0.0, 0.0, 0.0),
    "quiet_wrong_request": (zone("1"), P, Role.QUIET, 0.0, 0.0, 0.0),
    "unreadable": (zone(1.0, readable=False), P, Role.UNREADABLE, 0.0, 0.0, 0.0),
    "unreadable_text": (zone(1.0, readable="yes"), P, Role.UNREADABLE, 0.0, 0.0, 0.0),
    "unreadable_and_open": (zone(1.0, open=True, readable=None), P, Role.UNREADABLE, 0.0, 0.0, 0.0),
    "counted_beside_power": (
        zone(1.0, power_demand=0.6, power_w=2000.0),
        POWER,
        Role.COUNTED,
        1.0,
        1.0,
        1200.0,
    ),
    "closed_on_power_alone": (
        zone(0.0, open=False, power_demand=0.6, power_w=2000.0),
        POWER,
        Role.CLOSED,
        0.0,
        0.0,
        0.0,
    ),
    "unknown_on_power_alone": (
        zone(0.0, open=False, opening_known=False, power_demand=0.6, power_w=2000.0),
        POWER,
        Role.OPENING_UNKNOWN,
        0.0,
        0.0,
        0.0,
    ),
}


@pytest.mark.parametrize("name", list(CASES))
def test_each_zone_has_a_share_with_its_role_and_its_numbers(name: str) -> None:
    call, params, role, asked, weighted, power_w = CASES[name]
    decision = run([(0.0, house(call))], params)[0]
    assert len(decision.zones) == 1
    share = decision.zones[0]
    assert share.role is role
    assert share.asked == pytest.approx(asked)
    assert share.weighted == pytest.approx(weighted)
    assert share.power_w == pytest.approx(power_w)
    assert share.settled is True
    assert share.reason is Reason.NONE


def test_all_six_roles_together_keep_the_order_of_the_zones_and_sum_up() -> None:
    names = [
        "quiet_weight_zero",
        "counted",
        "unreadable",
        "closed",
        "power_only",
        "opening_unknown",
    ]
    calls = [CASES[name][0] for name in names]
    decision = run([(0.0, house(*calls))], POWER)[0]
    assert roles(decision) == [
        Role.QUIET,
        Role.COUNTED,
        Role.UNREADABLE,
        Role.CLOSED,
        Role.POWER_ONLY,
        Role.OPENING_UNKNOWN,
    ]
    assert [share.asked for share in decision.zones] == [0.0, 2.0, 0.0, 1.0, 0.0, 1.0]
    assert [share.weighted for share in decision.zones] == [0.0, 2.0, 0.0, 0.0, 0.0, 0.0]
    assert decision.weighted == 2.0
    assert decision.power_w == pytest.approx(1200.0)
    assert (decision.outcome, decision.reason) == (Outcome.HEAT, HouseReason.REQUESTS)


def test_the_shares_follow_the_order_given_and_a_duplicated_zone_has_two() -> None:
    first, second = zone(1.0, weight=2.0), zone(0.5, open=False)
    one = run([(0.0, house(first, second, first))])[0]
    assert roles(one) == [Role.COUNTED, Role.CLOSED, Role.COUNTED]
    assert one.weighted == 4.0
    swapped = run([(0.0, house(second, first))])[0]
    assert roles(swapped) == [Role.CLOSED, Role.COUNTED]


@pytest.mark.parametrize("reason", list(Reason))
def test_a_share_copies_the_zones_reason(reason: Reason) -> None:
    decision = run([(0.0, house(zone(1.0, reason=reason)))])[0]
    assert decision.zones[0].reason is reason


@pytest.mark.parametrize("reason", ["demand", "waited", 1, None, 0.5, ["demand"], True])
def test_a_share_has_no_reason_where_the_zone_gives_none_of_the_enum(reason: object) -> None:
    """Negative: a text, a number or nothing in place of a ``Reason`` — no reason, no crash (the
    string ``"demand"`` equals ``Reason.DEMAND`` as text, but it is not one)."""
    decision = run([(0.0, house(zone(1.0, reason=reason)))])[0]
    assert decision.zones[0].reason is None
    assert decision.outcome is Outcome.HEAT


@pytest.mark.parametrize("settled", [True, False, None, "yes", 1])
def test_a_share_is_settled_only_for_true(settled: object) -> None:
    decision = run([(0.0, house(zone(1.0, settled=settled)))])[0]
    assert decision.zones[0].settled is (settled is True)
    assert decision.outcome is Outcome.HEAT  # B's open gate: settling is not a request


@pytest.mark.parametrize("calls", [(), (zone(1.0),)], ids=["no_zone", "one_zone"])
def test_there_are_no_shares_when_parameters_or_the_clock_are_wrong(
    calls: tuple[ZoneCall, ...],
) -> None:
    bad = decide(STARTED, house(*calls), replace(P, call_on=0.5), 0.0)
    no_clock = decide(STARTED, house(*calls), P, math.nan)
    for decision in (bad, no_clock):
        assert decision.zones == ()
        assert decision.power_on is False


def test_the_shares_are_present_whenever_the_plugin_has_read_the_zones() -> None:
    quiet = zone(0.0)
    cases = {
        HouseReason.VT_STOPPED: (house(quiet, allowed=False), STARTED),
        HouseReason.VT_UNKNOWN: (house(quiet, allowed=None), STARTED),
        HouseReason.NO_ZONE_DATA: (house(zone(0.0, readable=False)), STARTED),
        HouseReason.STARTING: (house(zone(0.0, settled=False)), GATE),
        HouseReason.RESUMING: (house(quiet), replace(STARTED, deferred_since=0.0)),
        HouseReason.OPENING_UNKNOWN: (house(UNKNOWN_FULL), STARTED),
        HouseReason.NO_OPENING: (house(CLOSED_FULL), STARTED),
        HouseReason.NO_REQUESTS: (house(quiet), STARTED),
        HouseReason.REQUESTS: (house(zone(1.0)), STARTED),
    }
    for why, (given, state) in cases.items():
        decision = decide(state, given, P, 60.0)
        assert decision.reason is why
        assert len(decision.zones) == len(given.zones), why


def test_the_shares_of_a_decision_the_house_could_not_make_still_sum_to_its_sums() -> None:
    given = house(zone(1.0, weight=2.0), zone(0.5, power_demand=0.5, power_w=2000.0), allowed=None)
    decision = run([(0.0, given)], POWER)[0]
    assert decision.reason is HouseReason.VT_UNKNOWN
    assert sum(share.weighted for share in decision.zones) == pytest.approx(decision.weighted)
    assert sum(share.power_w for share in decision.zones) == pytest.approx(decision.power_w)
    assert decision.weighted == pytest.approx(2.5)
    assert decision.power_w == pytest.approx(1000.0)
