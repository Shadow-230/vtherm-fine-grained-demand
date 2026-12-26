"""The house's decision: the zones' weighted requests (full and partial), the real opening, VT's
power criterion kept, and the hard limits. No boiler timer: the boiler's run times are Smart
Boiler's or the boiler's own.

Written from plan-0.1 item B (§5, §6.3, §8.3), item C (the explanation) and item G (§4.6, §7.1:
the plugin always answers heat or no heat; the start-up gate, the resume delay, VT's stopped and
unknown states are gone; DEFER only for wrong parameters and no usable clock), not from the code.
Every limit is a draft until the simulator (P3): the cases run at pinned values (call on 1, off 0;
power pair 1000 / 600 W; persistence 300 s, the draft before D-35). Times are in seconds.
"""

from __future__ import annotations

import dataclasses
import itertools
import math
import random
from collections.abc import Callable, Sequence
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
FRESH = HouseState()
DIRTY = HouseState(heating=True, power=True, power_since=10.0)


def zone(
    request: object = 0.0,
    weight: object = 1.0,
    open: object = True,
    opening_known: object = True,
    power_demand: object = 0.0,
    power_w: object = None,
    readable: object = True,
    reason: object = Reason.NONE,
    opening: object = False,
    may_call: object = True,
) -> ZoneCall:
    """One zone as the house sees it: open and known by default, its valve not just opened, free
    to call by itself."""
    return ZoneCall(
        request=request,
        weight=weight,
        readable=readable,
        open=open,
        opening_known=opening_known,
        power_demand=power_demand,
        power_w=power_w,
        reason=reason,
        opening=opening,
        may_call=may_call,
    )


def house(*zones: ZoneCall) -> HouseInput:
    return HouseInput(zones=tuple(zones))


def pz(demand: float, **changes: Any) -> HouseInput:
    """One zone of 2000 W asking nothing itself, its power demand as given."""
    return house(zone(0.0, power_demand=demand, power_w=2000.0, **changes))


def run(
    steps: Sequence[tuple[float, HouseInput]],
    params: HouseParams = P,
    state: HouseState | None = None,
) -> list[Decision]:
    """Each (time, input) in turn, the state carried over, from a fresh house unless a state is
    given."""
    state = state if state is not None else FRESH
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


def test_the_reasons_are_exactly_the_eleven_of_the_contract() -> None:
    """G: ``STARTING``, ``RESUMING``, ``VT_STOPPED`` and ``VT_UNKNOWN`` are gone; §17.3 adds
    ``TOO_WEAK``; plan I §5.2 adds ``ONLY_JOINING``. The order the contract leaves open:
    compared as a set."""
    assert {reason.value for reason in HouseReason} == {
        "requests",
        "held",
        "power",
        "no_requests",
        "too_weak",
        "only_joining",
        "no_opening",
        "no_zone_data",
        "no_clock",
        "bad_params",
        "opening_unknown",
    }
    assert len(HouseReason) == 11
    assert HouseReason.TOO_WEAK == "too_weak"
    assert HouseReason.ONLY_JOINING == "only_joining"
    assert [outcome.value for outcome in Outcome] == ["heat", "idle", "defer"]
    for gone in ("STARTING", "RESUMING", "VT_STOPPED", "VT_UNKNOWN"):
        assert not hasattr(HouseReason, gone)


def test_the_roles_are_exactly_the_eight_of_the_contract() -> None:
    """§17.4 adds ``OPENING``; plan I §5.2 adds ``JOINS``; the order is left open: compared as a
    set."""
    assert {role.value for role in Role} == {
        "counted",
        "power_only",
        "closed",
        "opening",
        "opening_unknown",
        "quiet",
        "joins",
        "unreadable",
    }
    assert len(Role) == 8
    assert Role.OPENING == "opening"
    assert Role.JOINS == "joins"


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
        "opening",
        "may_call",  # plan I §5.2: the new last field
    ]
    assert ZoneCall(1.0, 1.0, True, True, True, 0.0, None, Reason.NONE).opening is False
    assert ZoneCall(1.0, 1.0, True, True, True, 0.0, None, Reason.NONE).may_call is True
    assert [f.name for f in dataclasses.fields(HouseInput)] == ["zones"]
    assert [f.name for f in dataclasses.fields(HouseState)] == [
        "heating",
        "power",
        "power_since",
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
    ]
    assert HouseState() == HouseState(heating=False, power=False, power_since=None)


def test_the_gate_and_the_resume_delay_are_gone() -> None:
    """Negative (G §7.1): no start-up gate, no resume delay, no defer clock in the state; no input
    from VT's central mode; no zone settling."""
    for gone in ("deferred_since", "started", "armed_since", "resume_since"):
        assert gone not in HouseState.__dataclass_fields__
        with pytest.raises(TypeError):
            HouseState(**{gone: True})
    assert "heating_allowed" not in HouseInput.__dataclass_fields__
    assert "settled" not in ZoneCall.__dataclass_fields__
    assert "settled" not in ZoneShare.__dataclass_fields__
    with pytest.raises(TypeError):
        HouseInput(zones=(), heating_allowed=True)  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        ZoneCall(1.0, 1.0, True, True, True, 0.0, None, Reason.NONE, False, True, True)  # type: ignore[call-arg]


def test_a_share_is_frozen() -> None:
    share = ZoneShare(Role.QUIET, None, 0.0, 0.0, 0.0)
    with pytest.raises(dataclasses.FrozenInstanceError):
        share.asked = 1.0  # type: ignore[misc]


def test_the_house_has_no_boiler_timer() -> None:
    """Negative: the house's state holds the call and the power criterion — no hold, no rest, no
    delay before stopping, no starts budget."""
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
    assert decision.state == HouseState(heating=True)


@pytest.mark.parametrize(
    ("zones", "expected", "reason", "weighted"),
    [
        ((zone(1.0),), "heat", HouseReason.REQUESTS, 1.0),
        ((zone(0.5),), "idle", HouseReason.TOO_WEAK, 0.5),  # one partial request is not a call
        ((zone(0.5), zone(0.5)), "heat", HouseReason.REQUESTS, 1.0),
        ((zone(0.5, weight=2.0),), "heat", HouseReason.REQUESTS, 1.0),  # may start it alone
        ((zone(0.5, weight=3.0),), "heat", HouseReason.REQUESTS, 1.5),
        ((zone(1.0, weight=0.0),), "idle", HouseReason.NO_REQUESTS, 0.0),  # weight 0: never
        ((zone(1.0, weight=0.5),), "idle", HouseReason.TOO_WEAK, 0.5),
        ((zone(0.5, weight=0.5), zone(0.5)), "idle", HouseReason.TOO_WEAK, 0.75),
        ((zone(1.0), zone(0.5), zone(0.0)), "heat", HouseReason.REQUESTS, 1.5),
        ((), "idle", HouseReason.NO_ZONE_DATA, 0.0),  # G: no zone to read is "no heat"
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
        HouseReason.TOO_WEAK,  # a sum of 1 under call_on 2
        HouseReason.REQUESTS,
        HouseReason.HELD,
        HouseReason.TOO_WEAK,
        HouseReason.TOO_WEAK,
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
        HouseReason.NO_REQUESTS,  # nothing asked at all
        HouseReason.TOO_WEAK,  # a partial request does not restart the call
    ]
    assert [d.state.heating for d in decisions] == [True, True, False, False]


def test_with_the_off_limit_raised_a_call_ends_at_that_sum() -> None:
    raised = replace(P, call_off=0.5)
    decisions = run([(0.0, house(zone(1.0))), (60.0, house(zone(0.5)))], raised)
    assert outcomes(decisions) == ["heat", "idle"]
    assert decisions[1].reason is HouseReason.TOO_WEAK  # a half is asked, and not enough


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
    assert decision.state == FRESH


def test_a_partial_request_with_a_closed_emitter_is_no_request_at_all() -> None:
    decision = run([(0.0, house(zone(0.5, open=False)))])[0]
    assert decision.outcome is Outcome.IDLE
    assert decision.reason is HouseReason.TOO_WEAK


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
    assert decisions[3].reason is HouseReason.TOO_WEAK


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


# -- an unknown opening: "no heat" (G §4.6: an asking zone's unknown opening is not open) ----------

UNKNOWN_FULL = zone(1.0, open=False, opening_known=False)


def test_a_full_request_with_an_unknown_opening_and_no_other_zone_open_is_no_heat() -> None:
    """G: where the house used to defer to VT it says "no heat" and names the reason."""
    decision = run([(0.0, house(UNKNOWN_FULL))])[0]
    assert decision.outcome is Outcome.IDLE
    assert decision.reason is HouseReason.OPENING_UNKNOWN
    assert decision.weighted == 0.0
    assert decision.state.heating is False


def test_the_same_zone_beside_an_open_one_asking_fully_is_a_call() -> None:
    decision = run([(0.0, house(UNKNOWN_FULL, zone(1.0)))])[0]
    assert decision.outcome is Outcome.HEAT
    assert decision.reason is HouseReason.REQUESTS
    assert decision.weighted == 1.0


def test_an_unknown_zone_beside_a_known_closed_full_one_is_still_no_heat() -> None:
    decision = run([(0.0, house(UNKNOWN_FULL, zone(1.0, open=False)))])[0]
    assert decision.outcome is Outcome.IDLE
    assert decision.reason is HouseReason.OPENING_UNKNOWN
    assert decision.state.heating is False


def test_the_zone_that_would_tip_the_call_if_open_is_named_but_does_not_call() -> None:
    """A known open half (weight 1) does not call; with the unknown zone it would: still no heat
    (the unknown opening counts as not open), and the reason says why."""
    decision = run([(0.0, house(UNKNOWN_FULL, zone(0.5)))])[0]
    assert decision.outcome is Outcome.IDLE
    assert decision.reason is HouseReason.OPENING_UNKNOWN
    assert decision.weighted == 0.5


def test_an_unknown_half_alone_would_not_call_even_if_open() -> None:
    decision = run([(0.0, house(zone(0.5, open=False, opening_known=False)))])[0]
    assert decision.outcome is Outcome.IDLE
    assert decision.reason is HouseReason.TOO_WEAK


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
    """Negative: anything but ``True`` is read the cautious way — the opening is not known, so no
    heat."""
    decision = run([(0.0, house(zone(1.0, open=False, opening_known=known)))])[0]
    assert decision.outcome is Outcome.IDLE
    assert decision.reason is HouseReason.OPENING_UNKNOWN
    assert roles(decision) == [Role.OPENING_UNKNOWN]


@pytest.mark.parametrize("known", [None, "yes", 1, False])
def test_a_zone_open_is_counted_whatever_it_says_of_knowing(known: object) -> None:
    """Contradictory: open and not known — ``open`` decides what is counted."""
    decision = run([(0.0, house(zone(1.0, open=True, opening_known=known)))])[0]
    assert decision.outcome is Outcome.HEAT
    assert decision.reason is HouseReason.REQUESTS


def test_the_power_criterion_held_by_a_zone_whose_opening_turns_unknown_is_no_heat() -> None:
    state = HouseState(heating=True, power=True)
    unknown = zone(0.0, open=False, opening_known=False, power_demand=0.5, power_w=2000.0)
    decision = run([(0.0, house(unknown))], POWER, state)[0]
    assert decision.outcome is Outcome.IDLE
    assert decision.reason is HouseReason.OPENING_UNKNOWN
    assert decision.state.heating is False


@pytest.mark.parametrize("state", [FRESH, HouseState(heating=True)])
def test_without_the_power_criterion_the_same_zone_asks_nothing(state: HouseState) -> None:
    unknown = zone(0.0, open=False, opening_known=False, power_demand=0.5, power_w=2000.0)
    decision = run([(0.0, house(unknown))], P, state)[0]
    assert decision.outcome is Outcome.IDLE
    assert decision.reason is HouseReason.NO_REQUESTS
    assert decision.weighted == 0.0


def test_an_unknown_opening_during_a_held_call_ends_it_and_a_partial_does_not_restart_it() -> None:
    """G: no defer, no resume delay. The held call (a half asking) stops at once when its opening
    turns unknown, and a half alone does not start a call again; the plugin answers heat or no
    heat at every step, never "VT decides"."""
    steps = [
        (0.0, house(zone(1.0))),
        (60.0, house(zone(0.5))),
        (120.0, house(zone(0.5, open=False, opening_known=False))),
        (180.0, house(zone(0.5))),
        (480.0, house(zone(0.5))),
    ]
    decisions = run(steps)
    assert outcomes(decisions) == ["heat", "heat", "idle", "idle", "idle"]
    assert decisions[2].reason is HouseReason.OPENING_UNKNOWN
    assert decisions[2].state.heating is False
    assert decisions[3].reason is HouseReason.TOO_WEAK
    assert decisions[4].reason is HouseReason.TOO_WEAK


def test_the_step_after_an_unknown_opening_answers_at_once_with_no_delay() -> None:
    """A full request comes back known and open: heat at the very next step (no "resuming")."""
    steps = [
        (0.0, house(zone(1.0))),
        (60.0, house(UNKNOWN_FULL)),
        (61.0, house(zone(1.0))),
    ]
    decisions = run(steps)
    assert outcomes(decisions) == ["heat", "idle", "heat"]
    assert decisions[2].reason is HouseReason.REQUESTS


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
    assert (unknown.outcome, unknown.reason) == (Outcome.IDLE, HouseReason.OPENING_UNKNOWN)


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
    # G: with valid parameters and a usable clock the house never defers.
    assert decision.outcome is not Outcome.DEFER, label
    if decision.outcome is Outcome.HEAT:
        assert any(_adds(c, params) for c in open_calls), label
    # Liveness: the parameters and the clock are valid, and one readable open zone asks enough
    # alone — the plugin calls.
    if any(c.weight * c.request >= params.call_on for c in open_calls):  # type: ignore[operator]
        assert decision.outcome is Outcome.HEAT, label
    if decision.reason is HouseReason.OPENING_UNKNOWN:
        assert decision.outcome is Outcome.IDLE, label
        assert decision.state.heating is False, label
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
            or Role.OPENING in roles(decision)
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
        if share.role is Role.OPENING:  # §17.4: only the exact True counts
            assert call.opening is True, label
            assert call.readable is True, label
            assert call.open is not True, label
            assert share.weighted == 0.0, label
            assert share.asked > 0.0 or params.power_on_w is not None, label
    asked = sum(share.asked for share in decision.zones)
    if decision.reason is HouseReason.TOO_WEAK:  # §17.3: idle, something asked, not enough
        assert decision.outcome is Outcome.IDLE, label
        assert decision.state.heating is False, label
        assert asked > 0.0, label
    if decision.reason is HouseReason.NO_REQUESTS:  # only when nothing is asked
        assert asked == 0.0, label
    assert sum(s.weighted for s in decision.zones) == pytest.approx(decision.weighted, abs=1e-9)
    assert sum(s.power_w for s in decision.zones) == pytest.approx(decision.power_w, abs=1e-6)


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
    assert decisions[2].power_on is True
    assert decisions[0].power_on is False
    assert decisions[2].state == HouseState(heating=True, power=True)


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
    assert decisions[4].state == FRESH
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


def test_the_power_criterion_held_by_a_zone_of_unknown_opening_is_no_heat_after_it_closes() -> None:
    """The criterion on, the only zone's opening unknown: no heat (G: not "VT decides")."""
    steps = [
        (0.0, pz(0.5)),
        (300.0, pz(0.5)),
        (360.0, pz(0.5, open=False, opening_known=False)),
    ]
    decisions = run(steps, POWER)
    assert outcomes(decisions) == ["idle", "heat", "idle"]
    assert decisions[2].reason is HouseReason.OPENING_UNKNOWN
    assert decisions[2].state.heating is False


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


def test_the_house_has_no_input_from_vts_state_any_more() -> None:
    """G §7.1: VT stopped, VT unknown and the central mode are not the house's input at all: a
    house is given its zones and nothing else, and decides on them."""
    assert HouseInput(zones=(zone(1.0),)).zones[0].request == 1.0
    assert run([(0.0, house(zone(1.0)))])[0].outcome is Outcome.HEAT


@pytest.mark.parametrize(
    "zones",
    [
        (),
        (zone(1.0, readable=False), zone(0.5, readable=False)),
        (zone(1.0, readable="yes"), zone(1.0, readable=None), zone(1.0, readable=1)),
    ],
)
def test_no_readable_zone_is_no_heat(zones: tuple[ZoneCall, ...]) -> None:
    """Negative: when the plugin cannot see a single zone it says "no heat" (G, D-1: all zones
    unknown = no heat), never "heat" and no longer "VT decides"."""
    decision = run([(0.0, house(*zones))])[0]
    assert decision.outcome is Outcome.IDLE
    assert decision.reason is HouseReason.NO_ZONE_DATA
    assert decision.weighted == 0.0
    assert decision.state.heating is False
    assert roles(decision) == [Role.UNREADABLE] * len(zones)


def test_every_zone_going_unreadable_ends_a_held_call() -> None:
    """A call held by a half stops at the step no zone can be read, and a zone coming back with a
    half does not restart it."""
    steps = [
        (0.0, house(zone(1.0))),
        (60.0, house(zone(0.5))),
        (120.0, house(zone(0.5, readable=False))),
        (180.0, house(zone(0.5))),
    ]
    decisions = run(steps)
    assert outcomes(decisions) == ["heat", "heat", "idle", "idle"]
    assert decisions[2].reason is HouseReason.NO_ZONE_DATA
    assert decisions[2].state.heating is False


def test_every_zone_going_unreadable_ends_a_power_held_call() -> None:
    """The power criterion's own hold does not keep a call with no zone to read."""
    state = HouseState(heating=True, power=True)
    decision = run(
        [(0.0, house(zone(0.0, readable=False, power_demand=0.5, power_w=2000.0)))], POWER, state
    )[0]
    assert decision.outcome is Outcome.IDLE
    assert decision.reason is HouseReason.NO_ZONE_DATA
    assert decision.state.heating is False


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
        replace(P, persist_s=1800.1),
        replace(P, persist_s="300"),
        replace(P, persist_s=10**400),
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
    decision = decide(FRESH, house(zone(1.0)), P, 100.0)
    assert decision.outcome is Outcome.HEAT
    assert decision.reason is not HouseReason.BAD_PARAMS
    asked = RogueState(run_s=200000.0, asked_s=200000.0, last=0.0, over_since=0.0)
    assert is_rogue(asked, 3600.0, CheckParams(), 1.0) is True  # control
    assert is_rogue(asked, 3600.0, wrong, 1.0) is False
    spent = NeverState(last=0.0, no_rule=True, no_rule_s=1e6, unopened=True, unopened_s=1e6)
    assert never_reasons(spent, 0, CheckParams()) != ()  # control
    assert never_reasons(spent, 0, wrong) == ()


def test_the_checks_come_in_the_contracts_order() -> None:
    """Mixed-up: everything wrong at once — parameters first, then the clock, then the zones."""
    bad = replace(P, call_on=0.5)
    nothing = house(zone(1.0, readable=False))
    assert decide(DIRTY, nothing, bad, math.nan).reason is HouseReason.BAD_PARAMS
    assert decide(DIRTY, nothing, P, math.nan).reason is HouseReason.NO_CLOCK
    assert decide(DIRTY, nothing, P, 100.0).reason is HouseReason.NO_ZONE_DATA


@pytest.mark.parametrize("params", [replace(P, call_on=0.5), replace(POWER, power_off_w=0.0)])
def test_defer_is_only_for_wrong_parameters_and_no_clock(params: HouseParams) -> None:
    """G §7.1: ``DEFER`` is left for ``BAD_PARAMS`` and ``NO_CLOCK`` and nothing else — however
    the zones look, a house with right parameters and a clock says heat or no heat."""
    assert decide(DIRTY, house(zone(1.0)), params, 100.0).outcome is Outcome.DEFER
    assert decide(DIRTY, house(zone(1.0)), P, math.nan).outcome is Outcome.DEFER
    for given in (
        house(),
        house(zone(1.0, readable=False)),
        house(UNKNOWN_FULL),
        house(zone(1.0, open=None, opening_known=None)),
        house(zone("x", weight=math.nan)),
        house(zone(1.0), UNKNOWN_FULL, zone(1.0, readable=None)),
    ):
        for state in (FRESH, DIRTY, HouseState(heating=True)):
            decision = decide(state, given, P, 100.0)
            assert decision.outcome in (Outcome.HEAT, Outcome.IDLE)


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
        assert all(share.weighted == 0.0 and share.power_w == 0.0 for share in decision.zones)


# -- call_of ---------------------------------------------------------------------------------------


def _result(
    request: float = 0.5,
    reason: Reason = Reason.PARTIAL_SHORTFALL,
    open: bool = True,
    opening_known: bool = True,
    blocked: Block | None = None,
    power_demand: float = 0.4,
    state: ZoneState | None = None,
) -> ZoneResult:
    """A zone's result built by hand, by keyword: only the fields the house reads matter."""
    return ZoneResult(
        request=request,
        reason=reason,
        open=open,
        opening_known=opening_known,
        grade=2,
        blocked=blocked,
        demand=0.9,
        shortfall=0.2,
        power_demand=power_demand,
        waiting_s=0.0,
        state=state if state is not None else ZoneState(),
    )


@pytest.mark.parametrize(
    "block",
    [None, *Block],
)
def test_call_of_copies_the_result_and_reads_whether_the_zone_is_known(
    block: Block | None,
) -> None:
    call = call_of(_result(blocked=block), 2.0, 1500.0)
    assert call == ZoneCall(
        request=0.5,
        weight=2.0,
        readable=block not in UNREADABLE,
        open=True,
        opening_known=True,
        power_demand=0.4,
        power_w=1500.0,
        reason=Reason.PARTIAL_SHORTFALL,
    )
    assert call.readable is (block in (None, Block.ZONE_OFF, Block.WINDOW_OPEN))


@pytest.mark.parametrize("reason", list(Reason))
def test_call_of_copies_every_reason(reason: Reason) -> None:
    assert call_of(_result(1.0, reason), 1.0).reason is reason


def test_a_zone_off_is_known_a_zone_without_data_is_not() -> None:
    assert UNREADABLE == {Block.BAD_PARAMS, Block.NO_CLOCK, Block.STALE, Block.NO_DATA}


def test_call_of_copies_an_unknown_opening_and_the_power_default() -> None:
    call = call_of(_result(1.0, Reason.DEMAND, open=False, opening_known=False), 1.0)
    assert call.open is False
    assert call.opening_known is False
    assert call.power_w is None
    assert call.request == 1.0
    assert call.reason is Reason.DEMAND


def test_a_zone_built_by_step_zone_carries_its_reason_into_the_house() -> None:
    result = zone_result(demand=1.0)
    assert result.reason is Reason.DEMAND
    call = call_of(result, 1.0)
    assert call.reason is Reason.DEMAND
    assert not hasattr(call, "settled")
    assert not hasattr(result, "settled")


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
    "opening": [False, False, True, None, 1, "yes"],
}
ODD_PARAMS = [P, POWER, replace(POWER, persist_s=0.0)]


def test_whatever_it_is_given_the_house_decides_nothing_wrong() -> None:
    """A seeded sample of odd calls, states and parameters: no crash, a heat always rests on a
    zone that is readable, open and asks with a valid weight and request (or power), and with right
    parameters and a clock the house never defers (G)."""
    rng = random.Random(20261219)
    for _ in range(4000):
        calls = []
        for _ in range(rng.randint(0, 4)):
            fields = {name: rng.choice(values) for name, values in ODD.items()}
            if fields["opening_known"] is not True:
                fields["opening"] = False  # ``opening`` is only ever set for a known emitter
            calls.append(ZoneCall(**fields))
        state = HouseState(
            heating=rng.choice(BOOLS),
            power=rng.choice(BOOLS),
            power_since=rng.choice([None, 900.0, 5000.0]),
        )
        params = rng.choice(ODD_PARAMS)
        decision = decide(state, house(*calls), params, NOW)
        label = (calls, state, params)
        assert isinstance(decision.outcome, Outcome)
        assert decision.outcome in (Outcome.HEAT, Outcome.IDLE), label
        assert isinstance(decision.reason, HouseReason)
        assert math.isfinite(decision.weighted)
        assert math.isfinite(decision.power_w)
        assert decision.weighted >= 0.0
        assert decision.power_w >= 0.0
        if decision.outcome is Outcome.HEAT:
            valid = [c for c in calls if c.readable is True and c.open is True]
            assert valid, label
        if decision.reason is HouseReason.OPENING_UNKNOWN:
            assert decision.outcome is Outcome.IDLE, label
            assert decision.state.heating is False, label
            assert any(c.readable is True and c.opening_known is not True for c in calls)
            assert Role.OPENING_UNKNOWN in roles(decision), label
        if decision.reason is HouseReason.NO_ZONE_DATA:
            assert decision.outcome is Outcome.IDLE, label
            assert not any(c.readable is True for c in calls), label
        if decision.reason is HouseReason.NO_OPENING:
            assert (
                Role.CLOSED in roles(decision)
                or Role.OPENING in roles(decision)
                or Role.OPENING_UNKNOWN in roles(decision)
                or decision.power_on
            ), label
        _check_explanation(decision, calls, params, label)


@pytest.mark.parametrize("request_", [0.0, 0.5, 1.0])
@pytest.mark.parametrize("weight", [-0.0, 0.0])
def test_a_weight_of_zero_gives_a_share_of_plus_zero(request_: float, weight: float) -> None:
    """C-20: a share is never ``-0.0`` (a weight of ``-0.0`` times a request is not shown as a
    negative zero); the sums are plus zero too."""
    decision = decide(FRESH, house(zone(request_, weight=weight), zone(0.0)), P, 100.0)
    share = decision.zones[0]
    for value in (share.asked, share.weighted, share.power_w, decision.weighted, decision.power_w):
        assert value == 0.0
        assert math.copysign(1.0, value) == 1.0
    assert all(math.copysign(1.0, s.asked) == 1.0 for s in decision.zones)
    assert all(math.copysign(1.0, s.weighted) == 1.0 for s in decision.zones)


def test_a_positive_weight_still_shows_its_asked_and_weighted_share() -> None:
    decision = decide(FRESH, house(zone(0.5, weight=2.0)), P, 100.0)
    assert (decision.zones[0].asked, decision.zones[0].weighted) == (1.0, 1.0)


# -- the power criterion's role: it holds a call only once it has been started -------------------


def test_a_request_call_is_not_held_by_a_power_sum_that_never_reached_the_on_limit() -> None:
    """900 W (2000 W × 0.45) is between P_off (600) and P_on (1000): a call started by a full
    request is not held by it once the request ends — the criterion was never on."""
    asking = house(zone(1.0, power_demand=0.45, power_w=2000.0))
    quiet = house(zone(0.0, power_demand=0.45, power_w=2000.0))
    first = decide(FRESH, asking, POWER, 0.0)
    assert (first.outcome, first.reason) == (Outcome.HEAT, HouseReason.REQUESTS)
    assert first.state == HouseState(heating=True)
    assert first.power_w == pytest.approx(900.0)
    assert first.power_on is False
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
    assert decision.power_on is True


# -- B-20: a zone whose mode or window is unknown is unreadable ----------------------------------


@pytest.mark.parametrize("changes", [{"heating_allowed": None}, {"window_open": None}])
def test_every_zone_with_an_unknown_mode_or_window_is_no_heat(
    changes: dict[str, Any],
) -> None:
    """Negative: with every zone's mode (or window) unknown the house says "no heat" (G, D-1), never
    "heat" and no longer "VT decides"."""
    results = [zone_result(demand=0.5, **changes) for _ in range(3)]
    assert all(r.blocked is Block.STALE for r in results)
    calls = [call_of(r, 1.0, 1000.0) for r in results]
    assert all(c.readable is False for c in calls)
    decision = run([(0.0, house(*calls))], POWER)[0]
    assert decision.outcome is Outcome.IDLE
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
    assert decision.state == FRESH
    assert roles(decision) == [Role.CLOSED, Role.OPENING_UNKNOWN]


def test_a_known_closed_full_zone_beside_an_unknown_full_one_is_named_unknown() -> None:
    """G: where the house used to hand over to VT it says "no heat" with the reason unknown."""
    decision = run([(0.0, house(CLOSED_FULL, UNKNOWN_FULL))])[0]
    assert (decision.outcome, decision.reason) == (Outcome.IDLE, HouseReason.OPENING_UNKNOWN)


def test_an_unknown_half_that_adds_up_with_an_open_half_is_named_unknown() -> None:
    decision = run([(0.0, house(zone(0.5), zone(0.5, open=False, opening_known=False)))])[0]
    assert (decision.outcome, decision.reason) == (Outcome.IDLE, HouseReason.OPENING_UNKNOWN)


def test_an_unknown_half_of_weight_two_could_decide_alone() -> None:
    unknown = zone(0.5, weight=2.0, open=False, opening_known=False)
    decision = run([(0.0, house(CLOSED_FULL, unknown))])[0]
    assert (decision.outcome, decision.reason) == (Outcome.IDLE, HouseReason.OPENING_UNKNOWN)


HELD = HouseState(heating=True)


def test_a_held_call_with_the_off_limit_at_zero_ends_for_any_unknown_request() -> None:
    """The call was held; the sum only has to stay above ``call_off`` (0): an unknown asking zone
    could keep it, so the reason names it — and the call ends, the plugin never guesses."""
    closed_half = zone(0.5, open=False)
    unknown_half = zone(0.5, open=False, opening_known=False)
    decision = run([(0.0, house(closed_half, unknown_half))], P, HELD)[0]
    assert (decision.outcome, decision.reason) == (Outcome.IDLE, HouseReason.OPENING_UNKNOWN)
    assert decision.state.heating is False


def test_a_held_call_with_an_unknown_zone_that_asks_nothing_is_no_opening() -> None:
    closed_half = zone(0.5, open=False)
    unknown_quiet = zone(0.0, open=False, opening_known=False)
    decision = run([(0.0, house(closed_half, unknown_quiet))], P, HELD)[0]
    assert (decision.outcome, decision.reason) == (Outcome.IDLE, HouseReason.NO_OPENING)


@pytest.mark.parametrize(
    ("call_off", "reason"),
    [(0.4, HouseReason.OPENING_UNKNOWN), (0.5, HouseReason.NO_OPENING)],
)
def test_a_held_call_names_the_unknown_half_only_above_the_off_limit(
    call_off: float, reason: HouseReason
) -> None:
    """Either way the answer is "no heat" (the closed full zone adds nothing); the reason says
    whether the unknown half could have kept the call."""
    params = replace(P, call_off=call_off)
    unknown_half = zone(0.5, open=False, opening_known=False)
    decision = run([(0.0, house(CLOSED_FULL, unknown_half))], params, HELD)[0]
    assert decision.outcome is Outcome.IDLE
    assert decision.reason is reason


# -- purity ----------------------------------------------------------------------------------------


def test_the_input_and_state_are_never_changed() -> None:
    given, state = house(zone(1.0), zone(0.5)), HouseState(heating=True)
    first = decide(state, given, P, 0.0)
    second = decide(state, given, P, 0.0)
    assert given == house(zone(1.0), zone(0.5))
    assert state == HouseState(heating=True)
    assert first == second


def test_the_input_and_state_are_never_changed_at_an_unknown_opening_or_no_zone() -> None:
    for state, given, now in [
        (FRESH, house(UNKNOWN_FULL), 0.0),
        (DIRTY, house(zone(1.0, readable=False)), 60.0),
        (DIRTY, house(), 60.0),
    ]:
        before = (state, given)
        first = decide(state, given, P, now)
        second = decide(state, given, P, now)
        assert (state, given) == before
        assert first == second
        assert isinstance(first.zones, tuple)


@pytest.mark.parametrize("which", ["params", "clock"])
def test_wrong_parameters_or_no_clock_clear_the_state_and_the_next_step_answers_at_once(
    which: str,
) -> None:
    """There is no gate to arm afresh and no delay to run: after the one place that still defers,
    the very next judged step answers heat or no heat."""
    held = HouseState(heating=True)
    if which == "params":
        bad = decide(held, house(zone(1.0)), replace(P, call_on=0.5), 100.0)
        assert bad.reason is HouseReason.BAD_PARAMS
    else:
        bad = decide(held, house(zone(1.0)), P, math.nan)
        assert bad.reason is HouseReason.NO_CLOCK
    assert bad.outcome is Outcome.DEFER
    assert bad.state == HouseState()
    assert bad.zones == ()
    after = decide(bad.state, house(zone(1.0)), P, 160.0)
    assert (after.outcome, after.reason) == (Outcome.HEAT, HouseReason.REQUESTS)


def test_with_an_unknown_opening_the_shares_still_say_what_each_zone_asks() -> None:
    """ "No heat" for an unknown opening still explains itself: the roles, the reasons, the sums."""
    given = house(
        zone(1.0, weight=2.0, open=False, opening_known=False, reason=Reason.WAITED),
        zone(0.5, open=False, reason=Reason.PARTIAL_SHORTFALL),
        zone(0.0),
    )
    decision = run([(0.0, given)])[0]
    assert (decision.outcome, decision.reason) == (Outcome.IDLE, HouseReason.OPENING_UNKNOWN)
    assert roles(decision) == [Role.OPENING_UNKNOWN, Role.CLOSED, Role.QUIET]
    assert [share.reason for share in decision.zones] == [
        Reason.WAITED,
        Reason.PARTIAL_SHORTFALL,
        Reason.NONE,
    ]
    assert [share.asked for share in decision.zones] == [2.0, 0.5, 0.0]
    assert decision.weighted == 0.0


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
    "opening": (
        zone(1.0, weight=2.0, open=False, opening_known=True, opening=True),
        P,
        Role.OPENING,
        2.0,
        0.0,
        0.0,
    ),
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


@pytest.mark.parametrize("calls", [(), (zone(1.0),)], ids=["no_zone", "one_zone"])
def test_there_are_no_shares_when_parameters_or_the_clock_are_wrong(
    calls: tuple[ZoneCall, ...],
) -> None:
    bad = decide(FRESH, house(*calls), replace(P, call_on=0.5), 0.0)
    no_clock = decide(FRESH, house(*calls), P, math.nan)
    for decision in (bad, no_clock):
        assert decision.outcome is Outcome.DEFER
        assert decision.zones == ()
        assert decision.power_on is False


def test_the_shares_are_present_whenever_the_plugin_has_read_the_zones() -> None:
    quiet = zone(0.0)
    cases = {
        HouseReason.NO_ZONE_DATA: house(zone(0.0, readable=False)),
        HouseReason.OPENING_UNKNOWN: house(UNKNOWN_FULL),
        HouseReason.NO_OPENING: house(CLOSED_FULL),
        HouseReason.NO_REQUESTS: house(quiet),
        HouseReason.REQUESTS: house(zone(1.0)),
    }
    for why, given in cases.items():
        decision = decide(FRESH, given, P, 60.0)
        assert decision.reason is why
        assert len(decision.zones) == len(given.zones), why


def test_the_shares_of_a_house_with_an_unknown_opening_still_sum_to_its_sums() -> None:
    given = house(
        zone(1.0, weight=2.0, open=False, opening_known=False),
        zone(0.5, power_demand=0.5, power_w=2000.0),
    )
    decision = run([(0.0, given)], POWER)[0]
    assert decision.reason is HouseReason.OPENING_UNKNOWN
    assert sum(share.weighted for share in decision.zones) == pytest.approx(decision.weighted)
    assert sum(share.power_w for share in decision.zones) == pytest.approx(decision.power_w)
    assert decision.weighted == pytest.approx(0.5)
    assert decision.power_w == pytest.approx(1000.0)


# -- "too weak": something is asked and it is not enough (plan §17.3) ------------------------------


@pytest.mark.parametrize(
    ("zones", "reason"),
    [
        ((zone(0.5),), HouseReason.TOO_WEAK),
        ((zone(0.5), zone(0.0)), HouseReason.TOO_WEAK),
        ((zone(1.0, weight=0.25),), HouseReason.TOO_WEAK),
        ((zone(0.5, open=False),), HouseReason.TOO_WEAK),  # asked, though shut
        ((zone(0.5, readable=True), zone(1.0, readable=False)), HouseReason.TOO_WEAK),
        ((zone(0.0),), HouseReason.NO_REQUESTS),
        ((zone(0.0), zone(0.0)), HouseReason.NO_REQUESTS),
        ((zone(1.0, weight=0.0),), HouseReason.NO_REQUESTS),  # weight 0: nothing asked
        ((zone(1.0, readable=False), zone(0.0)), HouseReason.NO_REQUESTS),  # not readable: unasked
        ((zone(0.0, power_demand=0.6, power_w=2000.0),), HouseReason.NO_REQUESTS),
        ((zone(1.0, readable=False),), HouseReason.NO_ZONE_DATA),
        ((), HouseReason.NO_ZONE_DATA),
    ],
    ids=[
        "one_half",
        "half_and_quiet",
        "small_weight",
        "half_but_shut",
        "half_beside_unreadable_full",
        "nothing_asked",
        "two_quiet",
        "weight_zero",
        "unreadable_beside_quiet",
        "power_demand_only",
        "only_unreadable",
        "no_zone",
    ],
)
def test_idle_is_too_weak_when_a_readable_zone_asks_and_no_requests_when_nothing_is(
    zones: tuple[ZoneCall, ...], reason: HouseReason
) -> None:
    decision = run([(0.0, house(*zones))])[0]
    assert decision.outcome is Outcome.IDLE
    assert decision.reason is reason
    assert decision.state.heating is False


def test_too_weak_changes_no_outcome_and_no_number() -> None:
    """The reason is only the name: the same houses decide and sum as before."""
    half = run([(0.0, house(zone(0.5)))])[0]
    assert (half.outcome, half.weighted, half.power_w) == (Outcome.IDLE, 0.5, 0.0)
    two = run([(0.0, house(zone(0.5), zone(0.5)))])[0]
    assert (two.outcome, two.reason) == (Outcome.HEAT, HouseReason.REQUESTS)


def test_a_call_ending_on_a_half_that_is_not_enough_is_too_weak() -> None:
    raised = replace(P, call_off=0.5)
    decisions = run([(0.0, house(zone(1.0))), (60.0, house(zone(0.5, weight=0.5)))], raised)
    assert outcomes(decisions) == ["heat", "idle"]
    assert decisions[1].reason is HouseReason.TOO_WEAK


def test_too_weak_does_not_hide_a_closed_or_unknown_opening() -> None:
    """Opening reasons come first where they apply: a full request that cannot count is not
    "too weak"."""
    assert run([(0.0, house(zone(1.0, open=False)))])[0].reason is HouseReason.NO_OPENING
    unknown = run([(0.0, house(UNKNOWN_FULL))])[0]
    assert unknown.reason is HouseReason.OPENING_UNKNOWN


@pytest.mark.parametrize(
    "request_", [math.nan, math.inf, -0.5, 2, "1", True, None, 10**400], ids=repr
)
def test_a_wrong_request_is_never_asked_so_never_too_weak(request_: object) -> None:
    """Negative: a request that is not 0, 0.5 or 1 in range asks nothing: ``no_requests``."""
    decision = run([(0.0, house(zone(request_), zone(0.0)))])[0]
    assert decision.outcome is Outcome.IDLE
    assert decision.reason is HouseReason.NO_REQUESTS


@pytest.mark.parametrize(
    "weight", [math.nan, -1, math.inf, "2", None, True, 4.0, 10**400], ids=repr
)
def test_a_wrong_weight_is_never_asked_so_never_too_weak(weight: object) -> None:
    decision = run([(0.0, house(zone(0.5, weight=weight)))])[0]
    assert decision.outcome is Outcome.IDLE
    assert decision.reason is HouseReason.NO_REQUESTS


# -- the zone's valve has just opened: the role ``opening`` (plan §17.4) ---------------------------


def opening_call(**changes: Any) -> ZoneCall:
    """A zone that asks fully, is not yet counted, and whose emitter VT reports active."""
    values: dict[str, Any] = {"open": False, "opening_known": True, "opening": True}
    values.update(changes)
    return zone(1.0, **values)


def test_a_zone_asking_with_its_valve_just_opened_has_the_role_opening() -> None:
    decision = run([(0.0, house(opening_call(weight=2.0)))])[0]
    assert roles(decision) == [Role.OPENING]
    share = decision.zones[0]
    assert (share.asked, share.weighted, share.power_w) == (2.0, 0.0, 0.0)


def test_the_role_opening_changes_neither_the_outcome_nor_the_reason() -> None:
    """Beside the same zone with a closed emitter: the same decision, the same numbers."""
    for others in ((), (zone(0.5),), (zone(1.0),), (zone(0.0),), (UNKNOWN_FULL,)):
        waiting = run([(0.0, house(opening_call(), *others))])[0]
        closed = run([(0.0, house(opening_call(opening=False), *others))])[0]
        assert (waiting.outcome, waiting.reason) == (closed.outcome, closed.reason)
        assert (waiting.weighted, waiting.power_w) == (closed.weighted, closed.power_w)
        assert waiting.state == closed.state
    alone = run([(0.0, house(opening_call()))])[0]
    assert (alone.outcome, alone.reason) == (Outcome.IDLE, HouseReason.NO_OPENING)


def test_a_zone_that_is_open_is_counted_not_opening() -> None:
    decision = run([(0.0, house(opening_call(open=True)))])[0]
    assert roles(decision) == [Role.COUNTED]
    assert decision.outcome is Outcome.HEAT


def test_an_opening_zone_beside_an_open_one_keeps_its_own_role() -> None:
    decision = run([(0.0, house(zone(1.0), opening_call()))])[0]
    assert roles(decision) == [Role.COUNTED, Role.OPENING]
    assert (decision.outcome, decision.reason) == (Outcome.HEAT, HouseReason.REQUESTS)
    assert decision.weighted == 1.0


def test_a_zone_that_asks_nothing_is_quiet_whatever_its_valve_does() -> None:
    quiet = zone(0.0, open=False, opening_known=True, opening=True)
    assert roles(run([(0.0, house(quiet))])[0]) == [Role.QUIET]
    zero = zone(1.0, weight=0.0, open=False, opening_known=True, opening=True)
    assert roles(run([(0.0, house(zero))])[0]) == [Role.QUIET]


def test_an_unreadable_zone_is_never_opening() -> None:
    decision = run([(0.0, house(opening_call(readable=False)))])[0]
    assert roles(decision) == [Role.UNREADABLE]
    assert decision.reason is HouseReason.NO_ZONE_DATA


def test_the_role_opening_with_the_power_criterion_set() -> None:
    """A zone short of its setpoint on a house with the power criterion: still its valve just
    opened; the power it would add is not counted until it is open."""
    call = opening_call(power_demand=0.6, power_w=2000.0)
    decision = run([(0.0, house(call))], POWER)[0]
    assert roles(decision) == [Role.OPENING]
    assert decision.power_w == 0.0


@pytest.mark.parametrize(
    "wrong", [False, None, 1, 1.0, "yes", "True", [True], math.nan, 0], ids=repr
)
def test_only_the_exact_true_makes_the_role_opening(wrong: object) -> None:
    """Negative: anything but ``True`` is read the cautious way, the zone stays ``closed``."""
    decision = run([(0.0, house(opening_call(opening=wrong)))])[0]
    assert roles(decision) == [Role.CLOSED]
    assert (decision.outcome, decision.reason) == (Outcome.IDLE, HouseReason.NO_OPENING)


@pytest.mark.parametrize("wrong", [False, None, 1, "yes"], ids=repr)
def test_a_wrong_opening_on_a_zone_with_an_unknown_opening_stays_unknown(wrong: object) -> None:
    decision = run([(0.0, house(zone(1.0, open=False, opening_known=None, opening=wrong)))])[0]
    assert roles(decision) == [Role.OPENING_UNKNOWN]
    assert decision.reason is HouseReason.OPENING_UNKNOWN


# -- call_of: ``opening`` from the zone's result ---------------------------------------------------


@pytest.mark.parametrize(
    ("changes", "opening"),
    [
        ({"open": False, "opening_known": True, "state": ZoneState(open_since=5.0)}, True),
        ({"open": True, "opening_known": True, "state": ZoneState(open_since=5.0)}, False),
        ({"open": False, "opening_known": True, "state": ZoneState()}, False),
        ({"open": False, "opening_known": False, "state": ZoneState(open_since=5.0)}, False),
        ({"open": True, "opening_known": True, "state": ZoneState()}, False),
    ],
    ids=["waiting_for_the_delay", "open", "closed", "kept_through_a_gap", "open_from_the_start"],
)
def test_call_of_sets_opening_only_for_a_known_active_emitter_not_yet_open(
    changes: dict[str, Any], opening: bool
) -> None:
    call = call_of(_result(request=1.0, reason=Reason.DEMAND, **changes), 1.0)
    assert call.opening is opening


def test_a_zone_built_by_step_zone_is_opening_for_its_delay_and_then_counted() -> None:
    """End to end through the zone: the emitter reports active from 60 s; with a 180-s delay the
    zone is ``opening`` until 240 s, then ``counted`` and the house heats."""
    params = ZoneParams(opening_s=180.0)
    given = ZoneInput(True, False, True, 1.0, 20.0, 21.0, True, 600.0)
    closed = replace(given, opening=False)
    state = ZoneState(seen=True)
    seen: dict[float, tuple[Role, Outcome]] = {}
    for now in (0.0, 60.0, 120.0, 239.0, 240.0, 300.0):
        result = step_zone(state, closed if now == 0.0 else given, params, now)
        state = result.state
        decision = decide(FRESH, house(call_of(result, 1.0)), P, now)
        seen[now] = (decision.zones[0].role, decision.outcome)
    assert seen[0.0] == (Role.CLOSED, Outcome.IDLE)
    for now in (60.0, 120.0, 239.0):
        assert seen[now] == (Role.OPENING, Outcome.IDLE)
    assert seen[240.0] == (Role.COUNTED, Outcome.HEAT)
    assert seen[300.0] == (Role.COUNTED, Outcome.HEAT)


def test_a_zone_in_a_gap_of_the_opening_is_unknown_not_opening() -> None:
    """The kept start is not shown as an opening: with no verdict the role says so."""
    params = ZoneParams(opening_s=180.0)
    state = ZoneState(seen=True)
    for now, opening in ((0.0, True), (60.0, None)):
        result = step_zone(
            state, ZoneInput(True, False, True, 1.0, 20.0, 21.0, opening, 600.0), params, now
        )
        state = result.state
    decision = decide(FRESH, house(call_of(result, 1.0)), P, 60.0)
    assert roles(decision) == [Role.OPENING_UNKNOWN]
    assert decision.reason is HouseReason.OPENING_UNKNOWN


def test_a_zone_off_or_stale_is_never_opening_through_call_of() -> None:
    params = ZoneParams(opening_s=180.0)
    base = ZoneInput(True, False, True, 1.0, 20.0, 21.0, True, 600.0)
    for changes in ({"heating_allowed": False}, {"window_open": True}, {"fresh": False}):
        result = step_zone(ZoneState(seen=True), replace(base, **changes), params, 0.0)
        assert call_of(result, 1.0).opening is False, changes


# -- a relay's short OFF phase, through the house (plan L) ----------------------------------------
#
# Written from plan L, not from the code. A zone on a relay stays counted through an OFF phase
# shorter than the opening delay (its emitter closed for less than ``opening_s`` and the OFF phase
# to expect, ``(1 - demand) * max(cycle_s, 300)``, shorter than it too): the house then calls
# without a break.
# The zones below are 2.5 K short with ``level_s`` 0, so they ask fully at their first reading
# whatever their demand: what differs between the cases is the opening alone. The relay is stepped
# every 10 s and every 30 s. Every zone has been seen before, so the first-reading exception is
# used up and each opening waits ``opening_s`` (180 s).

RELAY_ZONE = ZoneParams(opening_s=180.0, level_s=0.0)


@dataclasses.dataclass(frozen=True)
class RelayZone:
    """A zone on a relay: what VT reports of its emitter, its demand and its cycle, over time."""

    on: Callable[[float], object]
    demand: Callable[[float], object]
    cycle_s: object
    power_w: object = None


def relay_on(on_s: float, cycle_s: float, start_s: float = 0.0) -> Callable[[float], bool]:
    """On for the first ``on_s`` of each ``cycle_s`` from ``start_s``, off before it."""
    return lambda now: now >= start_s and (now - start_s) % cycle_s < on_s


def steady(demand: float) -> Callable[[float], object]:
    return lambda now: demand


Trace = list[tuple[float, Decision, list[ZoneResult]]]


def relay_house(
    zones: Sequence[RelayZone],
    stop: float,
    step_s: float,
    house_params: HouseParams = P,
) -> Trace:
    """The zones stepped and the house decided at each step from 0 to ``stop``."""
    states = [ZoneState(seen=True) for _ in zones]
    house_state = FRESH
    out: Trace = []
    for index in range(round(stop / step_s) + 1):
        now = step_s * index
        results = []
        for number, relay in enumerate(zones):
            given = ZoneInput(
                heating_allowed=True,
                window_open=False,
                fresh=True,
                demand=relay.demand(now),
                current=18.5,
                target=21.0,
                opening=relay.on(now),
                cycle_s=relay.cycle_s,
            )
            result = step_zone(states[number], given, RELAY_ZONE, now)
            states[number] = result.state
            results.append(result)
        calls = [
            call_of(result, 1.0, relay.power_w)
            for result, relay in zip(results, zones, strict=True)
        ]
        decision = decide(house_state, house(*calls), house_params, now)
        house_state = decision.state
        out.append((now, decision, results))
    return out


def heat_at(trace: Trace) -> list[float]:
    return [now for now, decision, _ in trace if decision.outcome is Outcome.HEAT]


def grid(stop: float, step_s: float, start: float = 0.0) -> list[float]:
    return [start + step_s * i for i in range(round((stop - start) / step_s) + 1)]


@pytest.mark.parametrize("step_s", [10.0, 30.0])
def test_a_zone_at_80_percent_on_300_s_calls_without_a_break_after_its_first_180_s(
    step_s: float,
) -> None:
    """Its relay is on 240 s and off 60 s of each 300 s: the OFF phase is under the delay."""
    zone = RelayZone(relay_on(240.0, 300.0), steady(0.8), 300.0)
    trace = relay_house([zone], 3000.0, step_s)
    assert heat_at(trace) == grid(3000.0, step_s, 180.0)
    for now, decision, _ in trace:
        if now < 180.0:
            assert decision.outcome is Outcome.IDLE
            assert decision.zones[0].role is Role.OPENING
        else:
            assert decision.zones[0].role is Role.COUNTED
            assert decision.reason in (HouseReason.REQUESTS, HouseReason.HELD)


@pytest.mark.parametrize("step_s", [10.0, 30.0])
def test_a_zone_at_30_percent_on_1800_s_calls_only_while_its_relay_is_on_past_the_delay(
    step_s: float,
) -> None:
    """On 540 s, off 1260 s: the OFF phase is over the delay, so the call ends with the relay, and
    each new opening waits its 180 s again."""
    zone = RelayZone(relay_on(540.0, 1800.0), steady(0.3), 1800.0)
    trace = relay_house([zone], 5400.0, step_s)
    expected = [now for now in grid(5400.0, step_s) if 180.0 <= now % 1800.0 < 540.0]
    assert heat_at(trace) == expected
    assert trace[round(540.0 / step_s)][1].outcome is Outcome.IDLE  # the relay is off: no call


@pytest.mark.parametrize("step_s", [10.0, 30.0])
def test_a_zone_at_50_percent_on_300_s_is_never_counted_and_the_house_never_calls(
    step_s: float,
) -> None:
    """Its ON phase of 150 s never serves the 180 s: nothing is held, whatever the demand."""
    zone = RelayZone(relay_on(150.0, 300.0), steady(0.5), 300.0)
    trace = relay_house([zone], 3000.0, step_s)
    assert heat_at(trace) == []
    assert not any(result.open for _, _, results in trace for result in results)
    assert {decision.reason for _, decision, _ in trace} == {HouseReason.NO_OPENING}


def test_the_demand_falling_to_0_during_a_hold_ends_the_call_at_once() -> None:
    """The relay goes off at 240 s; the demand is 0 from 270 s: the call ends at that step, and
    the relay's next opening (from 300 s) waits its 180 s whole."""
    zone = RelayZone(relay_on(240.0, 300.0), lambda now: 0.8 if now < 270.0 else 0.0, 300.0)
    trace = relay_house([zone], 700.0, 10.0)
    assert heat_at(trace) == [*grid(260.0, 10.0, 180.0), *grid(530.0, 10.0, 480.0)]
    assert trace[26][1].outcome is Outcome.HEAT  # 260 s: in the hold, the demand still 0.8
    assert trace[27][1].outcome is Outcome.IDLE  # 270 s: the demand is 0
    assert trace[27][1].zones[0].role is not Role.COUNTED


@pytest.mark.parametrize("bad", [None, math.nan, "0.8", 45, -0.1, math.inf], ids=repr)
def test_a_demand_that_is_unreadable_during_a_hold_ends_the_call_at_once(bad: object) -> None:
    """Nothing is held on a demand the plugin cannot judge; the demand coming back does not bring
    the call back."""
    zone = RelayZone(relay_on(240.0, 300.0), lambda now: bad if now == 260.0 else 0.8, 300.0)
    trace = relay_house([zone], 450.0, 10.0)
    assert heat_at(trace) == grid(250.0, 10.0, 180.0)


def test_two_zones_the_held_one_keeps_the_call_whatever_the_other_does() -> None:
    held = RelayZone(relay_on(240.0, 300.0), steady(0.8), 300.0)
    long_cycle = RelayZone(relay_on(540.0, 1800.0), steady(0.3), 1800.0)
    trace = relay_house([held, long_cycle], 3600.0, 10.0)
    assert heat_at(trace) == grid(3600.0, 10.0, 180.0)


def test_two_zones_a_shut_one_adds_nothing_and_the_held_one_alone_calls() -> None:
    held = RelayZone(relay_on(240.0, 300.0), steady(0.8), 300.0)
    shut = RelayZone(relay_on(150.0, 300.0), steady(0.5), 300.0)
    trace = relay_house([held, shut], 1500.0, 10.0)
    assert heat_at(trace) == grid(1500.0, 10.0, 180.0)
    for now, decision, _ in trace[18:]:
        assert decision.zones[1].role is not Role.COUNTED, now
        assert decision.weighted == 1.0, now  # only the held zone counts


def test_two_zones_with_relays_out_of_step_are_both_held_and_both_count() -> None:
    first = RelayZone(relay_on(240.0, 300.0), steady(0.8), 300.0)
    second = RelayZone(relay_on(240.0, 300.0, 150.0), steady(0.8), 300.0)
    trace = relay_house([first, second], 2100.0, 30.0)
    assert heat_at(trace) == grid(2100.0, 30.0, 180.0)
    decision = trace[-1][1]
    assert [share.role for share in decision.zones] == [Role.COUNTED, Role.COUNTED]
    assert decision.weighted == 2.0


def test_the_power_criterion_counts_the_held_zone_while_it_is_held() -> None:
    """A zone 2.5 K short at a demand of 0.8 on 2000 W: 1600 W in its hold, as when its relay is
    on; at 30 % on 1800 s, 600 W while its relay is on and nothing once it is off."""
    held = relay_house(
        [RelayZone(relay_on(240.0, 300.0), steady(0.8), 300.0, 2000.0)], 600.0, 10.0, POWER
    )
    assert held[27][1].power_w == pytest.approx(1600.0)  # 270 s: off since 240 s, held
    assert held[27][1].zones[0].power_w == pytest.approx(1600.0)
    long = relay_house(
        [RelayZone(relay_on(540.0, 1800.0), steady(0.3), 1800.0, 2000.0)], 900.0, 10.0, POWER
    )
    assert long[30][1].power_w == pytest.approx(600.0)  # 300 s: on, counted
    assert long[60][1].power_w == 0.0  # 600 s: off, closed with the relay


@pytest.mark.parametrize("unknown", [None, "off", 1, 0], ids=repr)
def test_an_unknown_opening_in_a_hold_makes_no_call_and_says_so(unknown: object) -> None:
    zone = RelayZone(lambda now: unknown if now == 260.0 else now < 240.0, steady(0.8), 300.0)
    trace = relay_house([zone], 300.0, 10.0)
    decision = trace[26][1]
    assert decision.outcome is Outcome.IDLE
    assert decision.reason is HouseReason.OPENING_UNKNOWN
    assert decision.zones[0].role is Role.OPENING_UNKNOWN


@pytest.mark.parametrize("cycle", [None, 0.0, math.nan, "300", 59.0, 60001.0], ids=repr)
def test_a_cycle_that_is_unusable_gives_the_call_that_follows_the_relay(cycle: object) -> None:
    """No cycle to judge the OFF phase by: no hold, as before plan L; every opening waits."""
    zone = RelayZone(relay_on(240.0, 300.0), steady(0.8), cycle)
    trace = relay_house([zone], 900.0, 10.0)
    assert heat_at(trace) == [now for now in grid(900.0, 10.0) if 180.0 <= now % 300.0 < 240.0]
