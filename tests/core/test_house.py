"""The house's decision: the zones' parts of their own way's sum, the call from its start to its
end, and the heat, which is given only while the water has an open way.

Written from the rule, not from the code. There are two sums, never added: by temperature the
shortages as shares of the zones' limits (the home's is 0.2 K here), by power the watts the zones
ask for against VT's power threshold (150 W here, so a zone of 1000 W reaches it at 15 %). The
ends are 0.1 K above the setpoint, for each zone, and 50 W under the threshold, for the sum. Each
limit is met and just missed, in both ways; the parts "by power, in watts" and "the end by power"
have a threshold of their own, 350 W. A zone is given as its step reports it
(``valve`` names what its emitter does); the last part steps relays through ``step_zone``. Times
are in seconds.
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
    UNREADABLE,
    Decision,
    HouseInput,
    HouseReason,
    HouseState,
    Outcome,
    Role,
    ZoneCall,
    decide,
)
from custom_components.vtherm_zone_boiler_demand.core.never import NeverState, never_reasons
from custom_components.vtherm_zone_boiler_demand.core.params import (
    CheckParams,
    HouseParams,
    Keep,
    Way,
    ZoneParams,
    ZoneSettings,
    check_errors,
    least_shortage,
    own_limit,
)
from custom_components.vtherm_zone_boiler_demand.core.reading import wanted_of
from custom_components.vtherm_zone_boiler_demand.core.rogue import RogueState, is_rogue
from custom_components.vtherm_zone_boiler_demand.core.zone import (
    Block,
    ZoneInput,
    ZoneResult,
    ZoneState,
    step_zone,
)

A, B = Way.TEMPERATURE, Way.PERCENT
P = HouseParams(limit_k=0.2, end_k=0.1, hysteresis_w=50.0)
THRESHOLD_W = 150.0
MIDDLE_W = 1000.0
LIMIT = {A: 0.2, B: THRESHOLD_W / MIDDLE_W}
"""What a middle zone needs to call alone, by its way."""
HALF = {A: 0.1, B: 0.075}
EDGE = {A: 0.1, B: 0.1}
"""Under the start of a middle zone, and not at its end: 100 W is the threshold less the
hysteresis."""
LONG_AGO = -100000.0

both_ways = pytest.mark.parametrize("way", [A, B], ids=["temperature", "percent"])

VALVES: dict[str, dict[str, bool]] = {
    "open": {"open": True, "open_now": True, "counts": True, "opening_known": True},
    "opening": {"opening": True, "open_now": True, "counts": True, "opening_known": True},
    "pause": {"open": True, "counts": True, "resting": True, "opening_known": True},
    "gap": {"open": True, "counts": True},
    "rest": {"resting": True, "opening_known": True},
    "shut": {"opening_known": True},
    "held": {"held_open": True, "opening_known": True},
    "unknown": {},
}
"""What a zone's step says of its emitter: open long enough; opening; a relay's pause that its
actuator outlasts; a short gap in its reports; a longer pause; shut; open without a wish; not
known."""


def result(valve: str = "open", since: float | None = None, **changes: Any) -> ZoneResult:
    """A zone's step: heard, its shortage and its request read, its emitter as ``valve`` says, its
    run from ``since``."""
    names = ("open", "open_now", "opening", "held_open", "counts", "resting", "gone")
    values: dict[str, Any] = {
        **dict.fromkeys(names, False),
        "opening_known": False,
        "blocked": None,
        "demand": 0.0,
        "shortage_k": 0.0,
        "unsure": False,
        "state": ZoneState(),
        **VALVES[valve],
    }
    values["open_since"] = None
    if values["counts"]:
        values["open_since"] = LONG_AGO if since is None else since
    return ZoneResult(**{**values, **changes})


def zone(
    way: object,
    value: object,
    valve: str = "open",
    since: float | None = None,
    weight: Any = 1.0,
    has_percent: object = True,
    settings: dict[str, Any] | None = None,
    **changes: Any,
) -> ZoneCall:
    """One zone as the house sees it: ``value`` in the unit of its way (K short, or a part of the
    request). What its way does not read says the opposite of what it needs: a zone by temperature
    asks for 1 %, one by per cent is 3 K too warm. ``weight``: its size, once a middle zone's; by
    per cent only its watts say it."""
    read: dict[str, Any] = {"demand": value, "shortage_k": -3.0}
    if way is A:
        read = {"demand": 0.01, "shortage_k": value}
    given = ZoneSettings(way=way, **(settings or {}))  # type: ignore[arg-type]
    size = {"weight": weight} if way is A else {"power_w": MIDDLE_W * weight}
    step = result(valve, since, **{**read, **changes})
    return ZoneCall(step, given, has_percent=has_percent, **size)  # type: ignore[arg-type]


def temp(value: object, valve: str = "open", **changes: Any) -> ZoneCall:
    return zone(A, value, valve, **changes)


def pct(value: object, valve: str = "open", **changes: Any) -> ZoneCall:
    return zone(B, value, valve, **changes)


def watts(request: object, power_w: object, valve: str = "open", **changes: Any) -> ZoneCall:
    """A zone by per cent of ``power_w``."""
    return replace(pct(request, valve, **changes), power_w=power_w)  # type: ignore[arg-type]


def done(way: Way) -> ZoneCall:
    """A zone its regulator has shut 2 min ago."""
    return zone(way, 1.0, "shut", gone=True)


def not_alone(keep: Keep = Keep.WHILE_COLD) -> dict[str, Any]:
    return {"may_call": False, "keep": keep}


class Home:
    """The house over time: its state carried from one evaluation to the next."""

    def __init__(
        self,
        params: HouseParams = P,
        state: HouseState | None = None,
        threshold_w: object = THRESHOLD_W,
    ) -> None:
        self.params = params
        self.state = state if state is not None else HouseState()
        self.threshold_w = threshold_w

    def at(
        self, now: float, boiler_on: object = False, off_taken: object = True, **zones: ZoneCall
    ) -> Decision:
        given = HouseInput(zones, boiler_on, off_taken, self.threshold_w)  # type: ignore[arg-type]
        decision = decide(self.state, given, self.params, now)
        self.state = decision.state
        return decision


def once(params: HouseParams = P, **zones: ZoneCall) -> Decision:
    """The first evaluation of a home: the boiler off, VT's last word "no heat"."""
    return Home(params).at(0.0, **zones)


def against(threshold_w: object, **zones: ZoneCall) -> Decision:
    """The same against another power threshold of VT's."""
    return Home(threshold_w=threshold_w).at(0.0, **zones)


def burning(params: HouseParams = P, threshold_w: object = THRESHOLD_W, **zones: ZoneCall) -> Home:
    """A home whose call has begun at 0 s with these zones and whose boiler runs from 180 s."""
    home = Home(params, threshold_w=threshold_w)
    assert home.at(0.0, **zones).outcome is Outcome.HEAT
    assert home.at(180.0, True, False, **zones).outcome is Outcome.HEAT
    return home


def filled(decision: Decision) -> float:
    """What the zones' parts add up to: in a home of one way, that way's sum."""
    return math.fsum(share.part for share in decision.zones.values())


def heats(decision: Decision) -> bool:
    assert decision.outcome in (Outcome.HEAT, Outcome.IDLE)
    return decision.outcome is Outcome.HEAT


def over(decision: Decision) -> bool:
    """No call and no heat, and nothing of either is kept."""
    state = decision.state
    if state.on or heats(decision):
        return False
    assert (state.heating, state.heat_since) == (False, None)
    assert (state.ran, dict(state.members)) == (False, {})
    assert (state.sum_on, state.own_on, decision.end_w) == (False, frozenset(), None)
    assert all(share.end_w is None for share in decision.zones.values())
    assert not any(share.member or share.holds for share in decision.zones.values())
    return True


def grid(stop: float, step_s: float, start: float = 0.0) -> list[float]:
    return [start + step_s * i for i in range(round((stop - start) / step_s) + 1)]


# -- the contract's names --------------------------------------------------------------------------


def test_the_reasons_and_the_roles_are_exactly_the_contracts() -> None:
    assert {reason.value for reason in HouseReason} == {
        "alone",
        "together",
        "lasting",
        "resting",
        "nothing",
        "below_limit",
        "not_alone",
        "too_short",
        "not_open",
        "opening_unknown",
        "no_zone_data",
        "all_silent",
        "no_clock",
        "bad_params",
        "held_off",
    }
    assert {role.value for role in Role} == {
        "no_way",
        "calls",
        "adds",
        "held_open",
        "closed",
        "head_off",
        "opening_unknown",
        "warm",
        "quiet",
        "unsure",
        "no_percent",
        "no_power",
        "unreadable",
    }


def test_what_is_not_given_has_its_careful_value() -> None:
    call = ZoneCall(result(), ZoneSettings())
    assert (call.weight, call.has_percent, call.power_w) == (1.0, True, None)
    assert call.heads_off is False
    given = HouseInput({"hall": call})
    assert (given.boiler_on, given.off_taken, given.threshold_w) == (None, True, None)
    assert given.held_off is False
    state = HouseState()
    assert (state.heating, state.on, state.ran, dict(state.members)) == (False, False, False, {})
    assert (state.heat_since, state.start_since) == (None, None)
    assert (state.sum_on, state.own_on) == (False, frozenset())


def test_a_share_is_frozen() -> None:
    share = once(hall=temp(0.2)).zones["hall"]
    with pytest.raises(dataclasses.FrozenInstanceError):
        share.part = 1.0  # type: ignore[misc]


# -- the start -------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("weight", "own", "limit"),
    [
        (2.0, None, 0.1),
        (1.0, None, 0.2),
        (0.5, None, 0.4),
        (1.0, 0.5, 0.5),
        (2.0, 0.06, 0.06),
    ],
)
def test_one_zone_by_temperature_alone_starts_the_boiler_at_its_own_limit(
    weight: float, own: float | None, limit: float
) -> None:
    given: dict[str, Any] = {"weight": weight, "settings": {"own": own}}
    at = once(hall=temp(limit, **given))
    share = at.zones["hall"]
    assert (at.outcome, at.reason) == (Outcome.HEAT, HouseReason.ALONE)
    assert at.shortage_fill == pytest.approx(1.0)
    assert at.asked_w is None
    assert (share.role, share.member, share.holds) == (Role.CALLS, "caller", True)
    assert (share.value, share.own_limit) == (pytest.approx(limit), pytest.approx(limit))
    assert (share.part, share.weight) == (pytest.approx(1.0), weight)
    rounded = once(hall=temp(limit - 1e-7, **given))  # rounding is no shortfall
    assert heats(rounded)
    assert rounded.zones["hall"].part >= 1.0
    under = once(hall=temp(limit - 0.001, **given))
    assert (under.outcome, under.reason) == (Outcome.IDLE, HouseReason.BELOW_LIMIT)
    assert under.shortage_fill == pytest.approx((limit - 0.001) / limit)
    share = under.zones["hall"]
    assert (share.role, share.member, share.holds) == (Role.ADDS, None, False)
    assert over(under)


@pytest.mark.parametrize(("end_k", "least"), [(0.1, 0.05), (0.5, 0.05), (0.05, 0.05), (0.0, 0.1)])
def test_a_home_limit_of_0_starts_at_the_least_shortage_that_counts(
    end_k: float, least: float
) -> None:
    params = replace(P, limit_k=0.0, end_k=end_k)
    assert heats(once(params, hall=temp(least)))
    under = once(params, hall=temp(least - 0.001))
    assert (under.outcome, under.reason) == (Outcome.IDLE, HouseReason.NOTHING)
    assert not heats(once(params, hall=temp(0.0)))


@pytest.mark.parametrize(
    ("zones", "fill"),
    [
        ({"hall": temp(0.1), "bath": temp(0.1)}, 1.0),
        ({"hall": temp(0.1), "bath": temp(0.099)}, 0.995),
        ({"hall": pct(0.075), "bath": pct(0.075)}, 1.0),
        ({"hall": pct(0.075), "bath": pct(0.0749)}, 0.5 + 0.0749 / 0.15),
        ({"hall": temp(0.05, weight=2.0), "bath": temp(0.1)}, 1.0),
        ({"hall": temp(0.1, weight=0.5), "bath": temp(0.1, weight=0.5)}, 0.5),
        ({"hall": pct(0.15, weight=0.5), "bath": pct(0.075)}, 1.0),
        ({name: temp(0.05) for name in ("hall", "bath", "den", "attic")}, 1.0),
        ({name: temp(0.05) for name in ("hall", "bath", "den")}, 0.75),
    ],
    ids=[
        "two halves by temperature",
        "just under",
        "two halves by power",
        "just under by power",
        "a big and a middle one",
        "two small ones",
        "a small one by power and a middle one",
        "four quarters",
        "three quarters",
    ],
)
def test_zones_short_of_their_limits_start_the_boiler_together(
    zones: dict[str, ZoneCall], fill: float
) -> None:
    decision = once(**zones)
    assert filled(decision) == pytest.approx(fill)
    if fill >= 1.0:
        assert (decision.outcome, decision.reason) == (Outcome.HEAT, HouseReason.TOGETHER)
        assert {share.member for share in decision.zones.values()} == {"joined"}
        assert all(share.holds for share in decision.zones.values())
    else:
        assert (decision.outcome, decision.reason) == (Outcome.IDLE, HouseReason.BELOW_LIMIT)


@both_ways
@pytest.mark.parametrize("valve", ["shut", "held", "unknown", "rest"])
def test_only_the_valves_in_their_run_fill_the_measure(way: Way, valve: str) -> None:
    half = HALF[way]
    decision = once(hall=zone(way, half), bath=zone(way, half, valve))
    assert not heats(decision)
    assert filled(decision) == pytest.approx(0.5)
    assert decision.zones["bath"].part == 0.0
    assert decision.zones["bath"].value == pytest.approx(half)
    assert heats(once(hall=zone(way, half), bath=zone(way, half, "opening", since=0.0)))


def test_by_temperature_a_written_limit_is_the_zones_own_measure() -> None:
    assert once(hall=temp(0.2, settings={"own": 0.5})).shortage_fill == pytest.approx(0.4)


ANOTHER = [
    make(value, valve, weight=weight, settings=settings)
    for make, value, own in (
        (temp, -2.0, 1.0),
        (temp, 0.06, 1.0),
        (temp, 3.0, 1.0),
        (pct, 0.0, 200.0),
        (pct, 0.1, 200.0),
        (pct, 1.0, 200.0),
    )
    for valve in ("open", "opening", "pause", "rest", "shut", "held", "unknown")
    for weight in (0.5, 2.0)
    for settings in ({}, not_alone(), {"own": own})
] + [watts(1.0, None), watts(1.0, 1e6), watts(1.0, 1e6, settings=not_alone())]


def sums(decision: Decision) -> tuple[float, float]:
    return decision.shortage_fill or 0.0, decision.asked_w or 0.0


@pytest.mark.parametrize(
    "zones",
    [
        {"hall": temp(0.2)},
        {"hall": temp(0.1), "bath": pct(0.1)},
        {"hall": temp(5.0, settings=not_alone()), "bath": temp(0.08)},
        {"hall": pct(1.0, settings=not_alone()), "bath": pct(1.0, settings=not_alone())},
        {"hall": temp(5.0, settings=not_alone())},
        {"hall": pct(0.1, settings={"own": 120.0}), "bath": pct(0.06)},
    ],
    ids=[
        "one",
        "one of each way",
        "one that may not alone",
        "two that may not alone",
        "it by itself",
        "one under its own watts",
    ],
)
def test_another_zone_never_lowers_a_sum_nor_takes_a_start_away(
    zones: dict[str, ZoneCall],
) -> None:
    before = once(**zones)
    for another in ANOTHER:
        after = once(**zones, another=another)
        for old, new in zip(sums(before), sums(after), strict=True):
            assert new >= old - 1e-9, another
        assert heats(after) or not heats(before), another


@pytest.mark.parametrize("request_", [1e-5, 0.004, 0.01, 0.05, 0.069, 0.149])
def test_by_power_every_request_above_0_counts(request_: float) -> None:
    """There is no least request: 0.4 % of a relay and 1 % of a valve add their watts."""
    decision = once(hall=pct(request_))
    share = decision.zones["hall"]
    assert (share.value, share.part) == (request_, pytest.approx(request_ / 0.15))
    assert share.role is Role.ADDS
    assert decision.asked_w == pytest.approx(1000.0 * request_)
    assert (over(decision), decision.reason) == (True, HouseReason.BELOW_LIMIT)
    rest = pct(0.15 - request_)
    assert heats(once(hall=pct(request_), bath=rest))  # its watts make up the threshold
    assert not heats(once(hall=pct(0.0), bath=rest))


def test_by_power_a_request_of_0_is_none() -> None:
    decision = once(hall=pct(0.0))
    share = decision.zones["hall"]
    assert (share.value, share.part, share.role) == (None, 0.0, Role.QUIET)
    assert (decision.reason, decision.asked_w) == (HouseReason.NOTHING, 0.0)


ALONE_BESIDE = [
    pytest.param(temp, {}, 0.0, id="alone"),
    pytest.param(temp, {"bath": temp(-1.0)}, 0.0, id="a warm one"),
    pytest.param(temp, {"bath": temp(5.0, "shut")}, 0.0, id="a shut one"),
    pytest.param(temp, {"bath": temp(0.08)}, 0.8, id="40 %"),
    pytest.param(temp, {"bath": temp(0.099)}, 0.99, id="49.5 %"),
    pytest.param(temp, {"bath": temp(0.1)}, 1.0, id="50 %"),
    pytest.param(temp, {"bath": temp(0.05), "den": temp(0.05)}, 1.0, id="two quarters"),
    pytest.param(pct, {}, 0.0, id="by power, alone"),
    pytest.param(pct, {"bath": pct(0.0)}, 0.0, id="by power, an idle one"),
    pytest.param(pct, {"bath": pct(1.0, "shut")}, 0.0, id="by power, a shut one"),
    pytest.param(pct, {"bath": pct(0.12, weight=0.5)}, 0.8, id="60 W of 150"),
    pytest.param(pct, {"bath": pct(0.074)}, 2 * 74.0 / 150.0, id="74 W of 150"),
    pytest.param(pct, {"bath": pct(0.075)}, 1.0, id="75 W of 150"),
    # the other way's zones are none of its "others"
    pytest.param(temp, {"bath": pct(0.1)}, 0.0, id="the others are by power"),
    pytest.param(pct, {"bath": temp(0.08)}, 0.0, id="the others are by temperature"),
]


@pytest.mark.parametrize(("cold", "beside", "fill"), ALONE_BESIDE)
def test_a_zone_that_may_not_call_alone_adds_no_more_than_the_others_of_its_way(
    cold: Callable[..., ZoneCall], beside: dict[str, ZoneCall], fill: float
) -> None:
    """Its part is held to the sum of the others', however cold it is."""
    far = cold(5.0 if cold is temp else 1.0, settings=not_alone())
    decision = once(cellar=far, **beside)
    share = decision.zones["cellar"]
    assert share.part == pytest.approx(fill / 2)
    assert share.role is Role.ADDS
    if fill:
        assert filled(decision) == pytest.approx(fill)
    starts = fill >= 1.0
    if beside.get("bath") and beside["bath"].settings.way is not far.settings.way:
        starts = False  # the other way is under its own start here
    assert heats(decision) is starts
    free = replace(far, settings=replace(far.settings, may_call=True))
    assert heats(once(cellar=free, **beside))


def test_two_zones_that_may_not_call_alone_of_one_way_start_the_boiler_together() -> None:
    far = temp(5.0, settings=not_alone())
    decision = once(cellar=far, attic=temp(1.0, settings=not_alone()))
    assert (decision.outcome, decision.reason) == (Outcome.HEAT, HouseReason.TOGETHER)
    assert decision.shortage_fill == pytest.approx(10.0)  # the larger held to the smaller
    assert [share.member for share in decision.zones.values()] == ["joined", "joined"]
    by_power = pct(1.0, settings=not_alone())
    decision = once(cellar=by_power, attic=by_power)
    assert (heats(decision), filled(decision)) == (True, pytest.approx(2 * 1.0 / 0.15))
    decision = once(cellar=far, attic=by_power)
    assert (heats(decision), decision.reason) == (False, HouseReason.NOT_ALONE)
    assert not heats(once(cellar=far, attic=temp(0.08, settings=not_alone())))


def test_the_cap_is_for_a_zone_that_may_not_call_alone_only() -> None:
    assert heats(once(hall=temp(0.5, settings={"own": 0.5})))
    decision = once(cellar=temp(0.05, settings=not_alone()), hall=temp(0.15))
    assert decision.shortage_fill == pytest.approx(1.0)  # the largest is another's: none is held
    assert heats(decision)


SILENT: dict[str, Any] = {"unsure": True, "shortage_k": None, "demand": 1.0}


# -- by power, in watts ----------------------------------------------------------------------------

T = 350.0
"""VT's power threshold in this part."""


@pytest.mark.parametrize(
    ("zones", "asked_w"),
    [
        ({"hall": watts(0.35, 1000.0)}, 350.0),
        ({"hall": watts(0.349, 1000.0)}, 349.0),
        ({"hall": watts(0.2, 1000.0)}, 200.0),
        ({"hall": watts(0.2, 1000.0), "bath": watts(0.2, 1000.0)}, 400.0),
        ({"hall": watts(0.2, 1000.0), "bath": watts(0.14, 1000.0)}, 340.0),
        ({"hall": watts(0.1, 2500.0), "bath": watts(1.0, 100.0)}, 350.0),
        ({"hall": watts(1.0, 300.0)}, 300.0),
        ({"hall": watts(1.0, 300.0), "bath": watts(0.5, 100.0)}, 350.0),
        ({"hall": watts(0.035, 10000.0)}, 350.0),
        ({"hall": watts(0.034, 10000.0)}, 340.0),
        ({"hall": watts(0.346, 1000.0), "bath": watts(0.004, 1000.0)}, 350.0),
        ({"hall": watts(1.0, 5000.0)}, 5000.0),
        ({"hall": watts(0.2, 1000.0), "bath": watts(0.2, 1000.0, "shut")}, 200.0),
        ({"hall": watts(0.2, 1000.0), "bath": watts(0.2, 1000.0, "held")}, 200.0),
        ({"hall": watts(0.2, 1000.0), "bath": watts(0.2, 1000.0, "unknown")}, 200.0),
        ({"hall": watts(0.2, 1000.0), "bath": watts(1.0, 1000.0, **SILENT)}, 200.0),
        ({"hall": watts(1.0, 5000.0, "shut")}, 0.0),
    ],
    ids=[
        "35 % of 1000 W",
        "34.9 % of 1000 W",
        "20 % of 1000 W",
        "20 % of 1000 W, twice",
        "20 % and 14 % of 1000 W",
        "a large and a small one",
        "a small one asks for everything",
        "a small one and a little more",
        "3.5 % of 10 kW",
        "3.4 % of 10 kW",
        "0.4 % makes it up",
        "5 kW: nothing is held",
        "the other is shut",
        "the other is held open",
        "the other is not known",
        "the other is silent",
        "alone and shut",
    ],
)
def test_the_watts_the_open_zones_ask_for_are_measured_by_vts_power_threshold(
    zones: dict[str, ZoneCall], asked_w: float
) -> None:
    """The sum of VT's own power threshold, but only of the zones that count."""
    decision = against(T, **zones)
    assert filled(decision) == pytest.approx(asked_w / T)
    assert decision.shortage_fill is None
    assert decision.asked_w == pytest.approx(asked_w)
    assert heats(decision) is (asked_w >= T)
    assert over(decision) is (asked_w < T)


def test_another_zones_power_changes_no_zones_part() -> None:
    """There is no middle power: a palace beside it takes nothing from the hall."""
    hall = watts(0.2, 1000.0)
    alone = against(T, hall=hall).zones["hall"]
    for power in (20.0, 1000.0, 1e6, None):
        beside = against(T, hall=hall, other=watts(0.0, power)).zones["hall"]
        assert (beside.part, beside.own_limit) == (alone.part, alone.own_limit)


@pytest.mark.parametrize(
    ("power_w", "threshold_w", "limit"),
    [(1000.0, 350.0, 0.35), (2000.0, 350.0, 0.175), (350.0, 350.0, 1.0), (1000, 80, 0.08)],
)
def test_one_zone_by_per_cent_alone_starts_the_boiler_at_vts_threshold(
    power_w: float, threshold_w: float, limit: float
) -> None:
    at = against(threshold_w, hall=watts(limit, power_w))
    share = at.zones["hall"]
    assert (at.outcome, at.reason) == (Outcome.HEAT, HouseReason.ALONE)
    assert (filled(at), at.asked_w) == (pytest.approx(1.0), pytest.approx(limit * power_w))
    assert (share.role, share.member, share.holds) == (Role.CALLS, "caller", True)
    assert (share.value, share.own_limit) == (pytest.approx(limit), pytest.approx(threshold_w))
    assert share.asked_w == pytest.approx(limit * power_w)
    assert heats(against(threshold_w, hall=watts(limit - 1e-8, power_w)))  # rounding
    under = against(threshold_w, hall=watts(limit - 0.001, power_w))
    assert (under.outcome, under.reason) == (Outcome.IDLE, HouseReason.BELOW_LIMIT)
    share = under.zones["hall"]
    assert (share.role, share.member, share.holds) == (Role.ADDS, None, False)
    assert over(under)


def test_a_zone_too_small_for_vts_threshold_never_calls_by_itself_but_helps() -> None:
    small = watts(1.0, 300.0)
    alone = against(T, bath=small)
    assert over(alone)
    share = alone.zones["bath"]
    assert (share.role, share.part) == (Role.ADDS, pytest.approx(300.0 / 350.0))
    assert (share.own_limit, share.asked_w) == (None, pytest.approx(300.0))  # never by itself
    helped = against(T, bath=small, hall=watts(0.07, 1000.0))
    assert (heats(helped), helped.reason) == (True, HouseReason.TOGETHER)
    assert helped.zones["bath"].member == "joined"


OWN = [
    pytest.param(200.0, 1000.0, T, id="under the threshold"),
    pytest.param(100.0, 300.0, T, id="a zone too small for the threshold"),
    pytest.param(300.0, 300.0, T, id="all of a small zone's power"),
    pytest.param(200.0, 1000.0, None, id="no threshold"),
    pytest.param(200.0, 1000.0, 0.0, id="the threshold is off"),
    pytest.param(1000.0, 1000.0, None, id="all of its power"),
    pytest.param(1.0, 1000.0, T, id="1 W"),
    pytest.param(10.0, 10000.0, None, id="10 W of 10 kW"),
]
"""The watts written in for a zone, its power and VT's threshold: under the threshold, so that
they are what starts it."""


@pytest.mark.parametrize(("own", "power_w", "threshold_w"), OWN)
def test_the_watts_written_in_are_where_the_zone_starts_to_call_alone(
    own: float, power_w: float, threshold_w: float | None
) -> None:
    """At them the zone starts the boiler; just under them, never by itself."""
    given: dict[str, Any] = {"settings": {"own": own}}
    for asks in (own, own - 1e-4, min(own + 0.05 * power_w, power_w)):
        at = against(threshold_w, hall=watts(asks / power_w, power_w, **given))
        share = at.zones["hall"]
        assert (at.outcome, at.reason) == (Outcome.HEAT, HouseReason.ALONE), asks
        assert (share.role, share.member) == (Role.CALLS, "caller"), asks
        assert share.own_limit == pytest.approx(own), asks
        assert share.asked_w == pytest.approx(asks), asks
    under = against(threshold_w, hall=watts((own - 1.0) / power_w, power_w, **given))
    assert over(under)
    assert under.reason is (HouseReason.BELOW_LIMIT if own > 1.0 else HouseReason.NOTHING)
    assert under.asked_w == pytest.approx(own - 1.0)


@pytest.mark.parametrize(
    ("asks", "beside", "starts"),
    [
        (200.0, 150.0, True),  # nothing held back: 200 W and 150 W make the 350 W
        (200.0, 160.0, True),
        (200.0, 149.0, False),
        (249.0, 100.0, False),
        (240.0, 110.0, True),
        (100.0, 250.0, True),
        (249.0, 101.0, True),
        (4.0, 346.0, True),  # 0.4 %
        (4.0, 345.0, False),
        (249.0, 0.0, False),
        (250.0, 0.0, True),  # its own watts
    ],
)
def test_under_its_own_watts_a_zone_adds_all_its_watts(
    asks: float, beside: float, starts: bool
) -> None:
    """1000 W that call alone from 250 W, beside a zone that asks for ``beside`` watts."""
    hall = watts(asks / 1000.0, 1000.0, settings={"own": 250.0})
    decision = against(T, hall=hall, room=watts(beside / 1000.0, 1000.0))
    assert decision.asked_w == pytest.approx(asks + beside)
    assert heats(decision) is starts


@pytest.mark.parametrize("own", [1.0, 5.0, 50.0, 69.0])
def test_few_watts_written_in_act_as_they_are(own: float) -> None:
    """No least request raises them."""
    given: dict[str, Any] = {"settings": {"own": own}}
    under = against(None, hall=watts((own - 0.5) / 1000.0, 1000.0, **given))
    assert (over(under), under.reason) == (True, HouseReason.BELOW_LIMIT)
    at = against(None, hall=watts(own / 1000.0, 1000.0, **given))
    assert (heats(at), at.zones["hall"].own_limit) == (True, pytest.approx(own))


@pytest.mark.parametrize("own", [301.0, 1000.0, 1e5])
def test_watts_written_over_the_power_act_from_all_of_it(own: float) -> None:
    """A power lowered later in VT leaves no zone unable to call."""
    given: dict[str, Any] = {"settings": {"own": own}}
    assert over(against(None, hall=watts(0.99, 300.0, **given)))
    at = against(None, hall=watts(1.0, 300.0, **given))
    assert (heats(at), at.reason) == (True, HouseReason.ALONE)
    assert at.zones["hall"].own_limit == pytest.approx(300.0)


@pytest.mark.parametrize("threshold_w", [T, None, 0.0])
def test_watts_written_in_for_a_zone_without_a_power_start_nothing(
    threshold_w: float | None,
) -> None:
    """It asks for 0 W."""
    hall = watts(1.0, None, settings={"own": 100.0})
    decision = against(threshold_w, hall=hall)
    assert over(decision)
    share = decision.zones["hall"]
    assert (share.role, share.own_limit, share.asked_w) == (Role.NO_POWER, None, None)
    assert (decision.asked_w, share.part) == (0.0, 0.0)


def test_watts_stored_for_a_zone_that_may_not_call_alone_are_ignored() -> None:
    barred = watts(1.0, 1000.0, settings={**not_alone(), "own": 200.0})
    alone = against(T, cellar=barred)
    assert over(alone)
    assert (alone.reason, alone.asked_w) == (HouseReason.NOT_ALONE, pytest.approx(1000.0))
    assert alone.zones["cellar"].own_limit is None
    assert over(against(None, cellar=barred))


def test_a_small_zone_that_may_not_call_alone_asks_for_everything_and_adds_its_watts() -> None:
    """At its 100 % its part stays 300 of 350 W."""
    cellar = watts(1.0, 300.0, settings=not_alone())
    decision = against(T, cellar=cellar, hall=watts(0.32, 1000.0))
    assert decision.zones["cellar"].part == pytest.approx(300.0 / 350.0)


NO_THRESHOLD = [
    *[0, 0.0, None, math.nan, math.inf, -math.inf, -350.0, 10**400],
    *["350", "", True, False, [350.0], {}],
]
NO_POWER = [
    *[None, 0, 1, 1.0, 19.9, -1000.0, 10000001.0, 1e308, math.nan, math.inf, 10**400],
    *["1000", True, False, [1000.0]],
]


@pytest.mark.parametrize(
    ("power_w", "threshold_w"),
    [
        *[
            pytest.param(1000.0, wrong, id=f"threshold {str(wrong)[:12]!r}")
            for wrong in NO_THRESHOLD
        ],
        *[pytest.param(wrong, T, id=f"power {str(wrong)[:12]!r}") for wrong in NO_POWER],
    ],
)
def test_without_a_threshold_or_a_power_a_zone_by_per_cent_never_starts_the_boiler(
    power_w: object, threshold_w: object
) -> None:
    """Negative: it asks for all of its heat, its valve open, alone, beside its like and beside a
    room just short of its limit: nothing starts. Where that room calls, it is heated too, and no
    longer than that room holds the call; it says why it does not call."""
    asking = watts(1.0, power_w)
    for zones in ({"hall": asking}, {"hall": asking, "bath": asking, "den": asking}):
        decision = against(threshold_w, **zones)
        assert over(decision)
        assert (decision.reason, filled(decision)) == (HouseReason.BELOW_LIMIT, 0.0)
        asked = 1000.0 * len(zones) if power_w == 1000.0 else 0.0  # watts need a power only
        assert decision.asked_w == pytest.approx(asked)
        share = decision.zones["hall"]
        assert (share.role, share.value, share.part) == (Role.NO_POWER, 1.0, 0.0)
        assert share.own_limit is None
    beside = against(threshold_w, hall=asking, room=temp(0.199))
    assert (over(beside), beside.shortage_fill) == (True, pytest.approx(0.995))

    home = Home(threshold_w=threshold_w)
    begun = home.at(0.0, hall=asking, room=temp(0.2))
    assert (begun.outcome, begun.reason) == (Outcome.HEAT, HouseReason.ALONE)
    assert (begun.zones["hall"].member, begun.zones["hall"].role) == ("joined", Role.ADDS)
    along = home.at(180.0, True, False, hall=asking, room=temp(0.0))
    assert (heats(along), along.zones["hall"].holds, along.end_w) == (True, False, None)
    assert over(home.at(240.0, True, False, hall=asking, room=done(A)))


@pytest.mark.parametrize(
    ("role", "call"),
    [
        (Role.HELD_OPEN, watts(1.0, None, "held")),
        (Role.NO_POWER, watts(1.0, None)),
        (Role.NO_POWER, watts(1.0, None, "opening", since=0.0)),
        (Role.NO_POWER, watts(1.0, None, "shut")),
        (Role.NO_POWER, watts(1.0, None, "unknown")),
        (Role.NO_POWER, watts(0.004, None)),
        (Role.NO_POWER, watts(1.0, None, settings=not_alone())),
        (Role.NO_POWER, watts(0.5, None, settings={"own": 600.0})),
        (Role.QUIET, watts(0.0, None)),
        (Role.QUIET, watts(1.0, None, "shut", blocked=Block.ZONE_OFF)),
        (Role.UNSURE, watts(1.0, None, **SILENT)),
        (Role.UNREADABLE, watts(None, None, blocked=Block.NO_DATA)),
        (Role.NO_PERCENT, watts(None, None, has_percent=False)),
        (Role.WARM, replace(temp(0.0), power_w=None)),
        (Role.CALLS, replace(temp(0.2), power_w=None)),
    ],
)
def test_which_zones_are_told_that_a_power_is_missing(role: Role, call: ZoneCall) -> None:
    """Only one by per cent that wants heat and could not be counted; the same without VT's
    threshold."""
    assert once(hall=call).zones["hall"].role is role
    without = against(None, hall=replace(call, power_w=1000.0))
    assert without.zones["hall"].role is role


def test_the_open_valve_of_a_zone_without_a_power_starts_nothing() -> None:
    """One of the zones that make a start has to be reported open: a zone with no part makes none.
    The room is at its limit, its own valve in a relay's pause."""
    room = temp(0.4, "pause")
    assert not heats(against(T, room=room, hall=watts(1.0, None)))
    assert not heats(against(T, room=room, hall=watts(0.07, 1000.0)))  # the sums are not added
    assert heats(against(T, room=room, hall=watts(0.35, 1000.0)))


@both_ways
def test_an_unsure_zone_has_no_say(way: Way) -> None:
    """A silent thermometer: no part in the start in either way, whatever it asked last."""
    silent = zone(way, 1.0, **SILENT)
    decision = once(hall=silent, bath=zone(way, HALF[way]))
    share = decision.zones["hall"]
    assert not heats(decision)
    assert filled(decision) == pytest.approx(0.5)
    assert (share.role, share.value, share.part) == (Role.UNSURE, None, 0.0)
    alone = once(hall=silent, bath=silent)
    assert (alone.outcome, alone.reason) == (Outcome.IDLE, HouseReason.ALL_SILENT)


@both_ways
def test_a_call_ends_when_all_its_zones_fall_silent(way: Way) -> None:
    home = burning(hall=zone(way, 1.0), bath=zone(way, 1.0))
    silent = zone(way, 1.0, **SILENT)
    one = home.at(240.0, True, False, hall=silent, bath=zone(way, 1.0))
    assert heats(one)
    assert (one.zones["hall"].member, one.zones["bath"].member) == (None, "caller")
    both = home.at(300.0, True, False, hall=silent, bath=silent)
    assert over(both)
    assert both.reason is HouseReason.ALL_SILENT


@both_ways
@pytest.mark.parametrize("valve", ["gap", "pause"])
def test_a_start_needs_a_zone_reported_open_among_those_that_make_it(way: Way, valve: str) -> None:
    """The maker is in its run but not reported open now; a warm room's open valve does not help,
    one that adds the least part does."""
    cold = zone(way, 2 * LIMIT[way], valve)
    decision = once(hall=cold, bath=temp(-1.0), den=pct(0.0))
    assert not heats(decision)
    assert filled(decision) == pytest.approx(2.0)
    unknown = valve == "gap"
    assert decision.reason is (HouseReason.OPENING_UNKNOWN if unknown else HouseReason.NOT_OPEN)
    assert over(decision)
    assert heats(once(hall=cold, bath=zone(way, HALF[way])))


@both_ways
def test_a_floor_in_its_pause_starts_nothing(way: Way) -> None:
    small = zone(way, 1.0, settings=not_alone())
    decision = once(floor=zone(way, 1.0, "rest"), bath=small)
    assert over(decision)
    assert filled(decision) == 0.0
    assert heats(once(floor=zone(way, 1.0), bath=small))  # in its ON phase


# -- two sums, never added -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("zones", "shortage_fill", "asked_w", "starts"),
    [
        ({"hall": temp(0.12), "bath": pct(0.09)}, 0.6, 90.0, False),
        ({"hall": temp(0.199), "bath": pct(0.149)}, 0.995, 149.0, False),
        ({"hall": temp(0.2), "bath": pct(0.09)}, 1.0, 90.0, True),
        ({"hall": temp(0.12), "bath": pct(0.15)}, 0.6, 150.0, True),
        ({"hall": temp(0.1), "den": temp(0.1), "bath": pct(0.09)}, 1.0, 90.0, True),
        ({"hall": temp(0.12), "bath": pct(0.08), "den": pct(0.07)}, 0.6, 150.0, True),
        ({"hall": temp(-1.0), "bath": pct(0.0)}, 0.0, 0.0, False),
    ],
    ids=[
        "0.6 and 0.6",
        "both just under",
        "temperature alone",
        "power alone",
        "two by temperature",
        "two by power",
        "nothing",
    ],
)
def test_the_boiler_starts_when_one_of_the_two_sums_reaches_its_own_start(
    zones: dict[str, ZoneCall], shortage_fill: float, asked_w: float, starts: bool
) -> None:
    decision = once(**zones)
    assert decision.shortage_fill == pytest.approx(shortage_fill)
    assert decision.asked_w == pytest.approx(asked_w)
    assert heats(decision) is starts
    assert over(decision) is not starts


def test_a_way_nobody_uses_has_no_sum() -> None:
    by_temperature = once(hall=temp(0.1), bath=temp(-1.0))
    assert by_temperature.asked_w is None
    assert all(share.asked_w is None for share in by_temperature.zones.values())
    by_power = once(hall=pct(0.1), bath=pct(0.0))
    assert by_power.shortage_fill is None
    assert by_power.asked_w == pytest.approx(100.0)
    assert [share.asked_w for share in by_power.zones.values()] == [pytest.approx(100.0), 0.0]
    none = once(hall=zone(None, 1.0))
    assert (none.shortage_fill, none.asked_w) == (None, None)


def test_the_watts_asked_for_are_the_plain_sum_before_anything_is_held_back() -> None:
    cellar = watts(1.0, 1000.0, settings=not_alone())
    decision = against(1500.0, cellar=cellar, hall=watts(0.1, 1000.0))
    assert decision.asked_w == pytest.approx(1100.0)
    assert decision.zones["cellar"].part == pytest.approx(100.0 / 1500.0)
    assert decision.zones["cellar"].asked_w == pytest.approx(1000.0)


@pytest.mark.parametrize(
    ("threshold_w", "asked", "starts"),
    [
        (350.0, 350.0, True),
        (350.0, 349.0, False),
        (2500.0, 2500.0, True),
        (2500.0, 2499.0, False),
        (None, 2000.0, False),
        (0.0, 2000.0, False),
        (math.nan, 2000.0, False),
        (-1.0, 2000.0, False),
        (True, 2000.0, False),
        ("350", 2000.0, False),
    ],
)
def test_the_start_by_power_at_and_just_under_vts_threshold(
    threshold_w: object, asked: float, starts: bool
) -> None:
    decision = against(threshold_w, hall=watts(asked / 2500.0, 2500.0))
    assert decision.asked_w == pytest.approx(asked)
    assert heats(decision) is starts


@pytest.mark.parametrize("threshold_w", [None, 0.0])
def test_without_a_threshold_the_sum_by_power_starts_nothing_and_temperature_goes_on(
    threshold_w: float | None,
) -> None:
    zones = {"hall": pct(1.0), "bath": pct(1.0)}
    assert over(against(threshold_w, **zones))
    decision = against(threshold_w, room=temp(0.2), **zones)
    assert (heats(decision), decision.asked_w) == (True, pytest.approx(2000.0))


def test_a_zone_that_only_helps_by_power_beside_zones_by_temperature_never_starts() -> None:
    cellar = pct(1.0, settings=not_alone())
    for beside in ({}, {"hall": temp(0.199)}, {"hall": temp(0.1), "den": temp(0.099)}):
        home = Home()
        for now in grid(3600.0, 300.0):
            decision = home.at(now, cellar=cellar, **beside)
            assert over(decision), beside


def test_a_call_begun_by_one_way_takes_in_the_other_ways_zones() -> None:
    for starter, joiner in ((temp(0.2), pct(0.08)), (pct(0.15), temp(0.1))):
        home = burning(hall=starter, bath=joiner)
        assert home.state.members["bath"] is False  # joined
        later = home.at(240.0, True, False, hall=starter, bath=joiner, den=temp(0.06))
        assert later.zones["den"].member == "joined"


@pytest.mark.parametrize(
    ("starter", "holder", "left", "done_way"),
    [(temp(0.2), pct(0.15), pct(0.1), A), (pct(0.15), temp(0.1), temp(0.1), B)],
    ids=["temperature starts", "power starts"],
)
def test_the_call_is_held_by_the_other_ways_zone(
    starter: ZoneCall, holder: ZoneCall, left: ZoneCall, done_way: Way
) -> None:
    """By power only once its sum has reached the threshold in this call."""
    home = burning(hall=starter, bath=holder)
    decision = home.at(240.0, True, False, hall=done(done_way), bath=left)
    assert (heats(decision), decision.reason) == (True, HouseReason.LASTING)
    assert (decision.zones["hall"].member, decision.zones["bath"].holds) == (None, True)


def test_the_wait_is_for_the_shortage_alone() -> None:
    home = Home(replace(P, lasts_s=300.0))
    assert not heats(home.at(0.0, hall=temp(0.2)))
    decision = home.at(10.0, hall=temp(0.2), bath=pct(0.09))
    assert (heats(decision), decision.reason) == (False, HouseReason.TOO_SHORT)
    assert heats(Home(replace(P, lasts_s=300.0)).at(0.0, bath=pct(0.15)))


def test_a_start_by_power_does_not_shorten_the_shortages_wait() -> None:
    """The call by power is taken back before the boiler has run: the room by temperature has
    still to be short for its whole time."""
    home = Home(replace(P, lasts_s=300.0))
    assert heats(home.at(0.0, False, True, bath=pct(0.15)))
    assert heats(home.at(100.0, False, False, bath=pct(0.15), hall=temp(0.2)))
    assert over(home.at(110.0, False, False, bath=pct(0.0, "shut"), hall=temp(0.2, "shut")))
    for now in (200.0, 390.0):
        assert not heats(home.at(now, False, True, hall=temp(0.2))), now


def test_a_call_by_power_taken_back_leaves_a_shortage_with_an_open_valve_waiting() -> None:
    """The power stops asking before the boiler has run; the room's valve stays open all along."""
    home = Home(replace(P, lasts_s=300.0))
    for now in (0.0, 30.0):
        assert heats(home.at(now, False, now == 0.0, hall=temp(0.2), bath=pct(0.15)))
    for now in (60.0, 299.0):
        decision = home.at(now, False, True, hall=temp(0.2), bath=pct(0.0, "shut"))
        assert (over(decision), decision.reason) == (True, HouseReason.TOO_SHORT), now
    assert heats(home.at(300.0, False, True, hall=temp(0.2), bath=pct(0.0, "shut")))


def test_a_shortage_that_has_lasted_keeps_the_call_power_began() -> None:
    home = Home(replace(P, lasts_s=300.0))
    assert heats(home.at(0.0, False, True, hall=temp(0.2), bath=pct(0.15)))
    assert heats(home.at(300.0, False, False, hall=temp(0.2), bath=pct(0.15)))
    home.params = replace(P, lasts_s=3600.0)  # a longer time set now does not take it back
    assert heats(home.at(310.0, False, False, hall=temp(0.2), bath=pct(0.0, "shut")))


@pytest.mark.parametrize("break_s", [60.0, 119.0, 120.0, 600.0])
def test_a_shortage_that_broke_has_to_last_anew(break_s: float) -> None:
    """It has lasted, breaks, and holds again while a call by power waits for the boiler: under
    two minutes it goes on, from there it is a new one."""
    home = Home(replace(P, lasts_s=300.0))
    power, quiet = pct(0.15), pct(0.0, "shut")
    assert heats(home.at(0.0, False, True, hall=temp(0.2), bath=power))
    assert heats(home.at(300.0, False, False, hall=temp(0.2), bath=power))
    assert heats(home.at(310.0, False, False, hall=temp(0.0), bath=power))
    assert heats(home.at(310.0 + break_s, False, False, hall=temp(0.2), bath=power))
    decision = home.at(320.0 + break_s, False, False, hall=temp(0.2), bath=quiet)
    assert heats(decision) is (break_s < 120.0)


def test_alone_is_said_only_of_a_zone_whose_way_makes_the_start() -> None:
    """The room is at its own limit, but by temperature no valve is reported open now: the two
    zones by power start the boiler together."""
    room = temp(0.2, "pause")
    decision = once(hall=room, bath=pct(HALF[B]), den=pct(HALF[B]))
    assert (heats(decision), decision.reason) == (True, HouseReason.TOGETHER)
    assert once(hall=temp(0.2), bath=pct(HALF[B]), den=pct(HALF[B])).reason is HouseReason.ALONE


def test_an_opening_not_known_is_said_only_of_the_way_that_would_start() -> None:
    """By power there is enough behind a shut valve; the room whose opening is not known is short
    of less than its limit."""
    short, enough = temp(HALF[A], "unknown"), pct(0.15, "shut")
    assert once(hall=short, bath=enough).reason is HouseReason.NOT_OPEN
    assert once(hall=temp(0.2, "unknown"), bath=enough).reason is HouseReason.OPENING_UNKNOWN


@pytest.mark.parametrize(
    "odd", [{"unsure": True}, {"shortage_k": None}, {"blocked": Block.ZONE_OFF}]
)
def test_no_shortage_is_told_where_no_zone_by_temperature_has_a_say(odd: dict[str, Any]) -> None:
    silent = replace(temp(0.2), result=replace(temp(0.2).result, **odd))
    assert once(hall=silent, bath=pct(0.05)).shortage_fill is None
    assert once(hall=silent, den=temp(0.0), bath=pct(0.05)).shortage_fill == 0.0


def test_a_start_by_temperature_waits_though_a_zone_by_power_asks_for_less() -> None:
    home = Home(replace(P, lasts_s=300.0))
    for now in (0.0, 290.0):
        assert not heats(home.at(now, hall=temp(0.2), bath=pct(0.14)))
    assert heats(home.at(300.0, hall=temp(0.2), bath=pct(0.14)))


# -- how long it must last -------------------------------------------------------------------------

TEN = replace(P, lasts_s=600.0)
""""How long a shortage must last" belongs to the zones by temperature."""
waiting = pytest.mark.parametrize("way", [A], ids=["temperature"])


@waiting
def test_a_start_must_last_as_long_as_the_home_says(way: Way) -> None:
    cold = zone(way, LIMIT[way])
    assert heats(once(hall=cold))
    home = Home(TEN)
    for now in (0.0, 300.0, 599.0):
        decision = home.at(now, hall=cold)
        assert over(decision)
        assert decision.reason is HouseReason.TOO_SHORT
    assert heats(home.at(600.0, hall=cold))


@waiting
@pytest.mark.parametrize("break_s", [1.0, 119.0, 120.0, 300.0])
@pytest.mark.parametrize("by", ["value", "valve"])
def test_a_break_under_two_minutes_does_not_begin_the_time_anew(
    way: Way, break_s: float, by: str
) -> None:
    cold = zone(way, LIMIT[way])
    broken = zone(way, LIMIT[way] - 0.01) if by == "value" else zone(way, LIMIT[way], "shut")
    home = Home(TEN)
    home.at(0.0, hall=cold)
    assert home.at(200.0, hall=broken).reason is not HouseReason.TOO_SHORT
    back = 200.0 + break_s
    assert not heats(home.at(back, hall=cold))
    due = 600.0 if break_s < 120.0 else back + 600.0
    assert not heats(home.at(due - 1.0, hall=cold))
    assert heats(home.at(due, hall=cold))


@waiting
def test_a_break_in_which_the_time_comes_due_starts_nothing_while_it_lasts(way: Way) -> None:
    home = Home(TEN)
    home.at(0.0, hall=zone(way, LIMIT[way]))
    home.at(550.0, hall=zone(way, LIMIT[way], "shut"))
    assert not heats(home.at(620.0, hall=zone(way, LIMIT[way], "shut")))
    assert heats(home.at(660.0, hall=zone(way, LIMIT[way])))


@waiting
def test_the_rest_of_a_zone_that_made_the_start_bridges_the_break(way: Way) -> None:
    on, rest, shut = (zone(way, LIMIT[way], valve) for valve in ("open", "rest", "shut"))
    home = Home(TEN)
    home.at(0.0, floor=on)
    for now in (150.0, 400.0, 900.0):
        assert not heats(home.at(now, floor=rest))
    assert heats(home.at(1200.0, floor=on))  # due since 600 s: in its next ON phase
    for pause_s, kept in ((119.0, True), (120.0, False)):
        home = Home(TEN)
        home.at(0.0, floor=on)
        home.at(150.0, floor=rest)
        home.at(900.0, floor=shut)  # the 2 min run from the rest's end
        assert heats(home.at(900.0 + pause_s, floor=on)) is kept


@waiting
@pytest.mark.parametrize("rests", ["floor", "hall"])
def test_the_last_makers_of_a_start_bridge_its_break_and_no_earlier_one(
    way: Way, rests: str
) -> None:
    """The hall makes the start, then the floor in its place. It breaks at 200 s, and one of the two
    rests until 600 s: the floor's rest bridges the break, the hall's does not."""
    cold, rest, shut = (zone(way, LIMIT[way], valve) for valve in ("open", "rest", "shut"))
    broken = {"hall": shut, "floor": shut, rests: rest}
    home = Home(TEN)
    assert not heats(home.at(0.0, hall=cold, floor=shut))
    assert not heats(home.at(100.0, hall=shut, floor=cold))
    for now in (200.0, 500.0):
        assert not heats(home.at(now, **broken))
    assert heats(home.at(600.0, hall=shut, floor=cold)) is (rests == "floor")


@waiting
@pytest.mark.parametrize("part", [0.0, 0.08])
def test_a_zone_that_added_nothing_to_the_start_bridges_no_break(way: Way, part: float) -> None:
    """The hall alone is at its limit and shuts for 400 s, while the relay of a floor rests: only a
    floor that was short too, by a little, is one of the start's makers."""
    cold, shut = zone(way, LIMIT[way]), zone(way, LIMIT[way], "shut")
    on, rest = zone(way, part), zone(way, part, "rest")
    home = Home(TEN)
    assert not heats(home.at(0.0, hall=cold, floor=on))
    for now in (200.0, 590.0):
        assert not heats(home.at(now, hall=shut, floor=rest))
    assert heats(home.at(600.0, hall=cold, floor=rest)) is (part > 0.0)


@waiting
@pytest.mark.parametrize(("break_s", "kept"), [(119.0, True), (120.0, False)])
def test_a_call_taken_back_does_not_begin_the_time_anew(
    way: Way, break_s: float, kept: bool
) -> None:
    """Heat after 10 min, taken back at 650 s as its valve shuts before the boiler has run. The
    need had lasted: back within two minutes it heats at once."""
    cold, shut = zone(way, LIMIT[way]), zone(way, LIMIT[way], "shut")
    home = Home(TEN)
    assert not heats(home.at(0.0, hall=cold))
    assert heats(home.at(600.0, hall=cold))
    assert over(home.at(650.0, False, False, hall=shut))
    assert heats(home.at(650.0 + break_s, hall=cold)) is kept


def first_heat(
    way: Way, shares: Callable[[float], dict[str, tuple[float, str]]], stop: float
) -> float | None:
    """When a home that must be short for 10 min first heats, one evaluation every 10 s; ``shares``:
    for each zone its value as a share of the home's limit, and its valve."""
    home = Home(TEN)
    for now in grid(stop, 10.0):
        given = shares(now)
        zones = {name: zone(way, part * LIMIT[way], valve) for name, (part, valve) in given.items()}
        if heats(home.at(now, **zones)):
            return now
    return None


@waiting
def test_only_the_rest_a_break_began_with_bridges_it(way: Way) -> None:
    """A valve and a relay make the start together. The valve shuts from 200 to 400 s; the relay
    rests from 250 to 600 s, or, in the twin, from 190 s on, so that the break began with it."""

    def shares(rests_from: float) -> Callable[[float], dict[str, tuple[float, str]]]:
        def at(now: float) -> dict[str, tuple[float, str]]:
            relay = "rest" if rests_from <= now % 600.0 else "open"
            return {
                "hall": (0.5, "shut" if 200.0 <= now < 400.0 else "open"),
                "floor": (0.5, relay),
            }

        return at

    assert first_heat(way, shares(190.0), 1300.0) == 600.0
    assert first_heat(way, shares(250.0), 1300.0) == 1200.0


@waiting
def test_a_need_gone_in_the_on_phase_is_not_bridged_by_the_pause_after_it(way: Way) -> None:
    def at(now: float) -> dict[str, tuple[float, str]]:
        relay = "open" if now % 600.0 < 250.0 else "rest"
        return {"floor": (0.9 if 200.0 <= now < 400.0 else 1.0, relay)}

    assert first_heat(way, at, 1300.0) == 1200.0


@waiting
@pytest.mark.parametrize(("back", "begun"), [(510.0, 600.0), (520.0, 1120.0)])
def test_of_two_relays_only_the_rest_the_break_began_with_bridges_it(
    way: Way, back: float, begun: float
) -> None:
    """The first rests from 150 s and is on again at 400 s, the second rests from 300 s: no start
    then, and the 2 min run from 400 s."""

    def at(now: float) -> dict[str, tuple[float, str]]:
        first = "rest" if 150.0 <= now < 400.0 else "open"
        return {"one": (0.5, first), "two": (0.5, "rest" if 300.0 <= now < back else "open")}

    assert first_heat(way, at, 1300.0) == begun


@waiting
def test_a_relay_that_goes_on_cycling_after_a_call_begins_the_time_anew(way: Way) -> None:
    """At 20 % of a 5-min cycle. Its call, begun at 600 s, is over at 1500 s, as the room is warm;
    the relay goes on, and at 9000 s the room is at its limit again: heat 10 min after that."""
    home, last, heat = Home(TEN), False, []
    for now in grid(9900.0, 10.0):
        value = LIMIT[way] if now < 1500.0 or now >= 9000.0 else (-1.0 if way is A else 0.02)
        floor = zone(way, value, "open" if now % 300.0 < 60.0 else "rest")
        last = heats(home.at(now, last, not last, floor=floor))
        heat += [now] if last else []
    assert min(heat) == 600.0
    assert max(now for now in heat if now < 9000.0) == 1250.0
    assert min(now for now in heat if now >= 1500.0) == 9600.0


@waiting
def test_another_zones_rest_bridges_nothing(way: Way) -> None:
    home = Home(TEN)
    other = zone(way, LIMIT[way], "rest")
    home.at(0.0, hall=zone(way, LIMIT[way]), floor=other)
    home.at(200.0, hall=zone(way, LIMIT[way], "shut"), floor=other)
    assert not heats(home.at(600.0, hall=zone(way, LIMIT[way]), floor=other))
    assert not heats(home.at(1199.0, hall=zone(way, LIMIT[way]), floor=other))
    assert heats(home.at(1200.0, hall=zone(way, LIMIT[way]), floor=other))


@waiting
@pytest.mark.parametrize("on_s", [150.0, 190.0])
def test_a_relay_on_a_10_minute_cycle_is_due_after_10_minutes(way: Way, on_s: float) -> None:
    home = Home(TEN)
    heat = [
        now
        for now in grid(720.0, 10.0)
        if heats(home.at(now, floor=zone(way, 1.0, "open" if now % 600.0 < on_s else "rest")))
    ]
    assert heat == grid(720.0, 10.0, 600.0)


@waiting
def test_two_relays_out_of_step_make_one_time(way: Way) -> None:
    """The one on for 0-200 s, the other for 200-400 s of each 10 min, 5 min to last: the time
    goes on from the first, and the boiler starts in the other's phase."""
    home = Home(replace(P, lasts_s=300.0))
    for now in grid(290.0, 10.0):
        one, other = ("open", "rest") if now < 200.0 else ("rest", "open")
        assert not heats(home.at(now, one=zone(way, 1.0, one), other=zone(way, 1.0, other)))
    assert heats(home.at(300.0, one=zone(way, 1.0, "rest"), other=zone(way, 1.0)))


@waiting
def test_a_longer_time_set_before_the_boiler_has_run_takes_no_call_back(way: Way) -> None:
    cold = zone(way, LIMIT[way])
    home = Home()
    assert heats(home.at(0.0, hall=cold))
    home.params = TEN
    assert heats(home.at(60.0, False, False, hall=cold))


# -- who is in the call ----------------------------------------------------------------------------


@both_ways
def test_a_call_takes_in_every_zone_with_a_part_and_a_joined_one_calls_at_its_limit(
    way: Way,
) -> None:
    hall, half = zone(way, LIMIT[way]), HALF[way]
    home = burning(
        hall=hall,
        bath=zone(way, half),
        den=zone(way, half, "shut"),
        attic=zone(way, 0.0),
    )
    decision = home.at(240.0, True, False, hall=hall, bath=zone(way, half), attic=zone(way, 0.0))
    assert {name: share.member for name, share in decision.zones.items()} == {
        "hall": "caller",
        "bath": "joined",
        "attic": None,
    }
    assert decision.zones["bath"].role is Role.ADDS
    decision = home.at(300.0, True, False, hall=hall, bath=zone(way, LIMIT[way]))
    assert (decision.zones["bath"].member, decision.zones["bath"].role) == ("caller", Role.CALLS)
    decision = home.at(360.0, True, False, hall=hall, bath=zone(way, half))
    assert decision.zones["bath"].member == "caller"  # once a caller, a caller until it is done


@both_ways
def test_a_zone_is_done_at_its_end_and_not_before(way: Way) -> None:
    """The sum under its start ends nothing: a zone by temperature is heated to 0.1 K above its
    setpoint, one by power until it asks for less than the threshold less 50 W."""
    values, at = ((HALF[A], 0.06, -0.099), -0.1) if way is A else ((0.149, 0.11, 0.1), 0.099)
    home = burning(hall=zone(way, LIMIT[way]))
    for now, value in zip((240.0, 300.0, 360.0), values, strict=True):
        decision = home.at(now, True, False, hall=zone(way, value))
        assert (decision.outcome, decision.reason) == (Outcome.HEAT, HouseReason.LASTING), value
        assert decision.zones["hall"].member == "caller"
        assert decision.zones["hall"].role is Role.CALLS
    ended = home.at(420.0, True, False, hall=zone(way, at))
    assert over(ended)
    assert ended.reason is (HouseReason.NOTHING if way is A else HouseReason.BELOW_LIMIT)


DONE: dict[str, dict[str, Any]] = {
    "unsure": SILENT,
    "off": {"valve": "shut", "blocked": Block.ZONE_OFF},
    "its window open": {"valve": "shut", "blocked": Block.WINDOW_OPEN},
    "cooling": {"valve": "shut", "blocked": Block.COOLING},
    "gone": {"valve": "shut", "gone": True},
    "gone with its valve held": {"valve": "held", "gone": True},
    "nothing to read": {"demand": None, "shortage_k": None, "blocked": Block.NO_DATA},
}


@both_ways
@pytest.mark.parametrize("why", list(DONE))
def test_each_zone_is_done_by_itself(way: Way, why: str) -> None:
    cold = zone(way, 1.0)
    out = zone(way, 1.0, **DONE[why])
    decision = burning(hall=cold, bath=cold).at(240.0, True, False, hall=out, bath=cold)
    assert heats(decision)
    assert (decision.zones["hall"].member, decision.zones["bath"].member) == (None, "caller")
    assert over(burning(hall=cold).at(240.0, True, False, hall=out))


@both_ways
def test_a_later_zone_joins_only_beside_an_open_caller_or_a_start(way: Way) -> None:
    hall, late = zone(way, 1.0), zone(way, HALF[way])

    def later(**zones: ZoneCall) -> str | None:
        return burning(hall=hall).at(240.0, True, False, **zones).zones["bath"].member

    assert later(hall=hall, bath=late) == "joined"
    assert later(hall=zone(way, 1.0, "pause"), bath=late) == "joined"
    resting = zone(way, 1.0, "rest")
    assert later(hall=resting, bath=late) is None
    assert later(hall=resting, bath=zone(way, LIMIT[way])) == "caller"  # a start by itself
    for valve in ("shut", "rest", "held", "unknown"):
        assert later(hall=hall, bath=zone(way, HALF[way], valve)) is None, valve
    none, least = (0.049, 0.07) if way is A else (0.0, 0.004)  # by power every request counts
    assert later(hall=hall, bath=zone(way, none)) is None
    assert later(hall=hall, bath=zone(way, least)) == "joined"


@both_ways
@pytest.mark.parametrize(
    ("valve", "joins"),
    [("open", True), ("pause", True), ("gap", True), ("rest", False), ("shut", False)],
)
def test_a_caller_in_its_run_lets_a_later_zone_in_though_no_start_holds(
    way: Way, valve: str, joins: bool
) -> None:
    """The hall called and is nearly warm: the two do not fill the measure. By temperature it keeps
    its place in any case; by power the watts of a shut valve hold nothing, in a relay's pause
    too."""
    home = burning(hall=zone(way, 1.0))
    decision = home.at(240.0, True, False, hall=zone(way, 0.06, valve), den=zone(way, 0.07))
    assert filled(decision) < 1.0
    if way is B and valve in ("rest", "shut"):  # 70 W are left
        assert over(decision)
        return
    assert decision.zones["hall"].member == "caller"
    assert decision.zones["den"].member == ("joined" if joins else None)


@both_ways
@pytest.mark.parametrize("valve", ["shut", "open"])
def test_a_caller_done_in_this_evaluation_lets_nobody_in(way: Way, valve: str) -> None:
    """The caller is done, its valve shut or still open, and a joined zone holds the call on: zones
    a little short do not hand one call on for ever. By power the joined one may not call alone:
    its 100 W hold the call "while still cold", but for a start they are no more than the den's."""
    given: dict[str, Any] = {} if way is A else {"settings": not_alone(Keep.WHILE_COLD)}
    joined, late = zone(way, EDGE[way], **given), zone(way, 0.07 if way is A else 0.04)
    ended = done(way) if valve == "shut" else zone(way, -0.1 if way is A else 0.0)
    home = burning(hall=zone(way, 1.0), bath=joined)
    for now in (240.0, 300.0):
        decision = home.at(now, True, False, hall=ended, bath=joined, den=late)
        assert heats(decision)
        assert filled(decision) < 1.0
        assert decision.zones["hall"].member is None
        assert (decision.zones["bath"].member, decision.zones["den"].member) == ("joined", None)


# -- who holds the call ----------------------------------------------------------------------------


def with_the_other_done(way: Way, keep: Keep, value: float, valve: str, weight: float) -> Decision:
    """A call of a room and a cellar that may not call alone; the room is done, the cellar is as
    given."""
    cellar = zone(way, 1.0, settings=not_alone(keep), weight=weight)
    home = burning(hall=zone(way, 1.0), cellar=cellar)
    left = zone(way, value, valve, settings=not_alone(keep), weight=weight)
    return home.at(240.0, True, False, hall=done(way), cellar=left)


@both_ways
@pytest.mark.parametrize("weight", [0.5, 1.0, 2.0])
@pytest.mark.parametrize("valve", ["open", "rest"])
def test_the_last_zone_of_a_call_that_may_not_call_alone(
    way: Way, weight: float, valve: str
) -> None:
    """ "Never" does not hold the call, at any weight; "while still cold" holds it at its own limit
    (by power at the threshold less the hysteresis), and not under it: by temperature in its own
    pause too, by power with its valve open only."""
    limit = (LIMIT[A] if way is A else EDGE[B]) / weight
    assert over(with_the_other_done(way, Keep.NEVER, 1.0, valve, weight))
    assert over(with_the_other_done(way, Keep.WHILE_COLD, limit - 0.002, valve, weight))
    cold = with_the_other_done(way, Keep.WHILE_COLD, limit, valve, weight)
    if way is B and valve == "rest":
        assert over(cold)
        return
    share = cold.zones["cellar"]
    assert (cold.state.on, share.member, share.holds) == (True, "joined", True)
    assert heats(cold) is (valve == "open")


@both_ways
@pytest.mark.parametrize("keep", list(Keep))
@pytest.mark.parametrize(
    ("valve", "holds"),
    [("open", True), ("opening", True), ("pause", True), ("gap", True), ("rest", False)],
)
def test_beside_another_open_valve_of_the_call_it_holds_it_too(
    way: Way, keep: Keep, valve: str, holds: bool
) -> None:
    """Under its own limit it holds the call exactly while the other's valve is in its run. By
    power the call is over in the hall's pause: the cellar's 75 W are under its end."""
    cellar = zone(way, HALF[way], settings=not_alone(keep))
    home = burning(hall=zone(way, 1.0), cellar=cellar)
    decision = home.at(240.0, True, False, hall=zone(way, 1.0, valve), cellar=cellar)
    if way is B and not holds:
        assert over(decision)
        return
    assert decision.state.on is True
    assert decision.zones["cellar"].member == "joined"
    assert decision.zones["cellar"].holds is holds


@both_ways
def test_a_warm_rooms_valve_outside_the_call_does_not_help_it_to_hold(way: Way) -> None:
    cellar = zone(way, 1.0, settings=not_alone(Keep.NEVER))
    home = burning(hall=zone(way, 1.0), cellar=cellar)
    assert over(home.at(240.0, True, False, hall=done(way), cellar=cellar, bath=temp(-1.0)))


@both_ways
def test_a_small_zone_that_may_call_alone_holds_the_call_to_its_end(way: Way) -> None:
    """500 W: by power it holds the call by the sum, at 20 % down to the 100 W of its end."""
    values, at = ((HALF[A], 0.06, -0.099), -0.1) if way is A else ((0.29, 0.25, 0.2), 0.199)
    home = burning(hall=zone(way, 1.0), bath=zone(way, HALF[way], weight=0.5))
    for now, value in zip((240.0, 300.0, 360.0), values, strict=True):
        bath = zone(way, value, weight=0.5)
        decision = home.at(now, True, False, hall=done(way), bath=bath)
        assert (decision.outcome, decision.reason) == (Outcome.HEAT, HouseReason.LASTING), value
        assert decision.zones["bath"].role is Role.ADDS
    warm = zone(way, at, weight=0.5)
    assert over(home.at(420.0, True, False, hall=done(way), bath=warm))


@pytest.mark.parametrize(
    ("way", "limit_k", "values"),
    [(A, 0.2, (0.1, 0.099)), (B, 0.2, (0.075, 0.074)), (A, 0.1, (0.05, 0.049))],
    ids=["temperature", "percent", "the least shortage that counts"],
)
def test_two_zones_that_may_not_call_alone_at_the_edge_make_one_call(
    way: Way, limit_k: float, values: tuple[float, float]
) -> None:
    params = replace(P, limit_k=limit_k)

    def pair(value: float, valve: str = "open") -> dict[str, ZoneCall]:
        given = not_alone(Keep.NEVER)
        return {
            "cellar": zone(way, value, valve, settings=given),
            "attic": zone(way, value, settings=given),
        }

    home = burning(params, **pair(values[0]))
    for index in range(60):
        decision = home.at(240.0 + 60.0 * index, True, False, **pair(values[index % 2]))
        assert heats(decision), index
        assert {share.member for share in decision.zones.values()} == {"joined"}
    shut = home.at(4000.0, True, False, **pair(values[0], "shut"))
    assert not heats(shut)  # the one zone that holds the call is shut
    assert shut.state.on is (way is A)  # by power it adds nothing, and neither does the attic
    assert over(home.at(4060.0, False, True, cellar=done(way), attic=pair(values[1])["attic"]))


# -- taken back ------------------------------------------------------------------------------------


@both_ways
@pytest.mark.parametrize("times_off", [0, 1, 2])
def test_a_call_is_taken_back_at_once_while_the_boiler_has_not_run(
    way: Way, times_off: int
) -> None:
    home = Home()
    for index in range(times_off + 1):
        assert heats(home.at(60.0 * index, False, index == 0, hall=zone(way, LIMIT[way])))
    under = LIMIT[A] - 0.01 if way is A else EDGE[B] - 0.001  # by power less the hysteresis
    decision = home.at(200.0, False, False, hall=zone(way, under))
    assert over(decision)
    assert decision.reason is HouseReason.BELOW_LIMIT


@both_ways
@pytest.mark.parametrize("seen", [True, None, "on", 1], ids=repr)
@pytest.mark.parametrize("when", ["at the start", "after it"])
def test_once_the_boiler_has_run_or_may_have_the_call_goes_on(
    way: Way, seen: object, when: str
) -> None:
    """VT's state not known in one evaluation, or the boiler on in one, is enough."""
    home = Home()
    cold = zone(way, LIMIT[way])
    assert heats(home.at(0.0, seen if when == "at the start" else False, hall=cold))
    if when == "after it":
        assert heats(home.at(60.0, seen, False, hall=cold))
    decision = home.at(120.0, False, False, hall=zone(way, LIMIT[way] - 0.01))
    assert (decision.outcome, decision.reason) == (Outcome.HEAT, HouseReason.LASTING)


@both_ways
def test_a_call_is_taken_back_when_no_valve_of_it_is_reported_open(way: Way) -> None:
    home = Home()
    home.at(0.0, hall=zone(way, 1.0))
    decision = home.at(60.0, False, False, hall=zone(way, 1.0, "shut"))
    assert over(decision)
    assert decision.reason is HouseReason.NOT_OPEN


# -- the end by power ------------------------------------------------------------------------------
#
# VT's threshold is 350 W here and the hysteresis 50 W, unless a test says otherwise.


def asks(watts_: float, valve: str = "open", **changes: Any) -> ZoneCall:
    """A zone of 2500 W that asks for these watts."""
    return watts(watts_ / 2500.0, 2500.0, valve, **changes)


def with_hysteresis(hysteresis_w: float) -> HouseParams:
    return replace(P, hysteresis_w=hysteresis_w)


def shared(total_w: float, count: int) -> dict[str, ZoneCall]:
    """``count`` zones that ask for these watts together, each for as much as the others."""
    names = ("hall", "bath", "den")[:count]
    return {name: asks(total_w / count) for name in names}


ENDS = [
    (350.0, 50.0, 300.0, 299.9),
    (350.0, 0.0, 350.0, 349.9),
    (350.0, 0.5, 349.5, 349.4),
    (350.0, 349.0, 1.0, 0.9),
    (350.0, 350.0, 0.01, 0.0),
    (350.0, 5000.0, 0.01, 0.0),
    (150.0, 50.0, 100.0, 99.9),
    (40.0, 50.0, 0.01, 0.0),
    (2500.0, 50.0, 2450.0, 2449.9),
]
"""VT's threshold, the hysteresis, the last watts that hold the call, and the first that do not."""


@pytest.mark.parametrize("count", [1, 2, 3])
@pytest.mark.parametrize(("threshold_w", "hysteresis_w", "last", "under"), ENDS)
def test_a_call_by_power_ends_under_the_threshold_less_the_hysteresis(
    count: int, threshold_w: float, hysteresis_w: float, last: float, under: float
) -> None:
    """The zones hold it together, one or many. A hysteresis of 0 ends it where it starts, as VT
    does; one as large as the threshold once they ask for nothing. Rounding is no shortfall."""
    end_w = max(threshold_w - hysteresis_w, 0.0)
    home = burning(with_hysteresis(hysteresis_w), threshold_w, **shared(threshold_w, count))
    for now, asked in ((240.0, (threshold_w + last) / 2.0), (300.0, last), (360.0, last - 1e-6)):
        decision = home.at(now, True, False, **shared(asked, count))
        assert heats(decision), asked
        assert (decision.asked_w, decision.end_w) == (pytest.approx(asked), pytest.approx(end_w))
        assert all(share.holds and share.end_w is None for share in decision.zones.values())
        if asked < threshold_w - 1e-3:
            assert decision.reason is HouseReason.LASTING
    ended = home.at(420.0, True, False, **shared(under, count))
    assert over(ended)
    assert ended.reason is (HouseReason.BELOW_LIMIT if under else HouseReason.NOTHING)
    assert ended.asked_w == pytest.approx(under)


@pytest.mark.parametrize("ran", [True, False], ids=["burning", "not yet"])
def test_a_sum_on_the_edge_of_the_threshold_does_not_switch_the_boiler(ran: bool) -> None:
    """It wobbles between 300 and 350 W, the boiler running or not yet: one call. Once it is over,
    the start is at 350 W again."""
    home = Home(threshold_w=T)
    assert heats(home.at(0.0, False, True, **shared(350.0, 2)))
    for index, asked in enumerate((349.9, 350.0, 300.0, 340.0, 301.0, 350.0, 300.0)):
        decision = home.at(10.0 + 10.0 * index, ran, False, **shared(asked, 2))
        reason = HouseReason.TOGETHER if asked == 350.0 else HouseReason.LASTING
        assert (heats(decision), decision.reason) == (True, reason), asked
        assert decision.end_w == pytest.approx(300.0)
        assert decision.state.ran is ran
    assert over(home.at(100.0, ran, False, **shared(299.9, 2)))
    for now, asked in ((110.0, 300.0), (120.0, 349.9)):
        assert over(home.at(now, False, True, **shared(asked, 2))), asked
    assert heats(home.at(130.0, False, True, **shared(350.0, 2)))


@pytest.mark.parametrize("ran", [True, False], ids=["burning", "not yet"])
def test_without_a_hysteresis_every_wobble_ends_the_call(ran: bool) -> None:
    home = Home(with_hysteresis(0.0), threshold_w=T)
    for now in (0.0, 200.0, 400.0):
        assert heats(home.at(now, False, True, **shared(350.0, 2)))
        assert over(home.at(now + 100.0, ran, False, **shared(349.9, 2)))


@pytest.mark.parametrize("hysteresis_w", [0.0, 50.0, 350.0, 5000.0])
def test_the_hysteresis_starts_nothing(hysteresis_w: float) -> None:
    for zones in (shared(349.9, 1), shared(349.9, 3), {"hall": asks(99.9, settings={"own": 100})}):
        assert over(Home(with_hysteresis(hysteresis_w), threshold_w=T).at(0.0, **zones))


# …a call the sum did not make


@pytest.mark.parametrize("hysteresis_w", [0.0, 50.0, 350.0, 5000.0])
def test_a_sum_that_has_not_reached_the_threshold_in_this_call_holds_nothing(
    hysteresis_w: float,
) -> None:
    """A room by temperature began it: the zones by power are heated along, and as it is done the
    call is over, though they are over their end."""
    along = {"bath": asks(200.0), "den": asks(149.0)}
    home = burning(with_hysteresis(hysteresis_w), T, room=temp(0.2), **along)
    for now, short in ((240.0, 0.2), (300.0, 0.0), (360.0, -0.09)):
        decision = home.at(now, True, False, room=temp(short), **along)
        assert heats(decision)
        assert [decision.zones[name].member for name in along] == ["joined", "joined"]
        assert not any(decision.zones[name].holds for name in along)
        assert (decision.end_w, decision.asked_w) == (None, pytest.approx(349.0))
        assert all(decision.zones[name].end_w is None for name in along)
    ended = home.at(420.0, True, False, room=temp(-0.1), **along)
    assert (over(ended), ended.reason) == (True, HouseReason.BELOW_LIMIT)


def test_a_sum_that_reaches_the_threshold_later_in_a_call_holds_it_from_then_on() -> None:
    home = burning(P, T, room=temp(0.2), bath=asks(200.0), den=asks(149.0))
    at = home.at(240.0, True, False, room=temp(0.2), bath=asks(200.0), den=asks(150.0))
    assert (at.end_w, at.zones["bath"].holds) == (pytest.approx(300.0), True)
    left = home.at(300.0, True, False, room=done(A), bath=asks(200.0), den=asks(100.0))
    assert (heats(left), left.reason, left.end_w) == (True, HouseReason.LASTING, 300.0)
    assert over(home.at(360.0, True, False, room=done(A), bath=asks(200.0), den=asks(99.9)))


def test_a_sum_under_its_end_in_a_call_of_a_room_by_temperature_holds_nothing_any_more() -> None:
    """The room keeps the call; the zones by power stay in it, heated along. Their sum is over with
    its hold until it reaches the threshold again: not at 349 W."""
    home = burning(P, T, room=temp(0.2), bath=asks(350.0))
    for now, asked, holds in (
        (240.0, 300.0, True),
        (300.0, 299.9, False),
        (360.0, 349.0, False),
        (420.0, 350.0, True),
        (480.0, 300.0, True),
        (540.0, 1.0, False),
    ):
        decision = home.at(now, True, False, room=temp(0.2), bath=asks(asked))
        share = decision.zones["bath"]
        assert (heats(decision), share.member, share.holds) == (True, "caller", holds), asked
        assert share.role is (Role.CALLS if holds else Role.ADDS)
        assert decision.end_w == (pytest.approx(300.0) if holds else None)
        assert decision.zones["room"].holds
    assert over(home.at(600.0, True, False, room=done(A), bath=asks(349.0)))


def test_with_a_hysteresis_as_large_as_the_threshold_the_hold_ends_where_nothing_is_asked() -> None:
    """The room keeps the call. Once the bath asks for 0 W, 349 W hold nothing any more. A zone
    without a power asks for 0 W however open it is, and holds the call no longer than others."""
    home = burning(with_hysteresis(T), T, room=temp(0.2), bath=asks(350.0))
    for now, asked, holds in ((240.0, 1.0, True), (300.0, 0.0, False), (360.0, 349.0, False)):
        decision = home.at(now, True, False, room=temp(0.2), bath=asks(asked))
        assert (heats(decision), decision.zones["bath"].holds) == (True, holds), asked
        assert decision.end_w == (0.0 if holds else None)
    home = burning(with_hysteresis(T), T, bath=asks(350.0), den=watts(1.0, None))
    assert heats(home.at(240.0, True, False, bath=asks(1.0), den=watts(1.0, None)))
    assert over(home.at(300.0, True, False, bath=asks(0.0), den=watts(1.0, None)))


def test_a_room_by_temperature_goes_on_to_its_own_end_after_the_sum_by_power() -> None:
    """In a mixed home the end by power ends the hold of the zones by power alone."""
    home = burning(P, T, bath=asks(350.0), room=temp(0.06))
    for now, asked, short in ((240.0, 299.0, 0.06), (300.0, 0.0, 0.0), (360.0, 0.0, -0.099)):
        decision = home.at(now, True, False, bath=asks(asked), room=temp(short))
        assert (heats(decision), decision.reason) == (True, HouseReason.LASTING), asked
        assert (decision.zones["room"].holds, decision.zones["bath"].holds) == (True, False)
        assert decision.zones["bath"].member == ("caller" if asked else None)
    assert over(home.at(420.0, True, False, bath=asks(0.0), room=temp(-0.1)))


@pytest.mark.parametrize("asked", [349.0, 350.0])
def test_a_zone_by_power_begins_a_burn_only_in_a_call_its_sum_holds(asked: float) -> None:
    """The floor by temperature called and is in its pause; the boiler is off. The bath's open valve
    begins a burn only where the zones by power hold the call too."""
    home = burning(P, T, floor=temp(1.0), bath=asks(asked))
    assert heats(home.at(240.0, True, False, floor=temp(1.0, "rest"), bath=asks(asked)))
    for boiler_on in (False, None):
        state = replace(home.state, heating=False, heat_since=None)
        other = Home(state=state, threshold_w=T)
        decision = other.at(300.0, boiler_on, True, floor=temp(1.0, "rest"), bath=asks(asked))
        assert decision.state.on is True
        assert heats(decision) is (asked == 350.0)


# …relays in their pauses


def test_only_the_watts_of_open_valves_hold_the_call() -> None:
    """A relay of 200 W pauses: it keeps its place, but the call goes on by the hall's watts alone,
    and those alone are told. Under the end it is over at once, however much the relay asks for;
    its next ON phase helps to begin one again only from the threshold on."""
    home = burning(P, T, floor=asks(200.0), hall=asks(300.0))
    resting = asks(200.0, "rest")
    decision = home.at(240.0, True, False, floor=resting, hall=asks(300.0))
    share = decision.zones["floor"]
    assert (heats(decision), decision.reason) == (True, HouseReason.LASTING)
    assert (decision.asked_w, decision.end_w) == (pytest.approx(300.0), pytest.approx(300.0))
    assert (share.member, share.holds, share.role) == ("joined", False, Role.CLOSED)
    assert (share.part, share.asked_w) == (0.0, pytest.approx(200.0))
    ended = home.at(300.0, True, False, floor=resting, hall=asks(299.9))
    assert (over(ended), ended.reason) == (True, HouseReason.BELOW_LIMIT)
    assert ended.asked_w == pytest.approx(299.9)
    again = {"since": 360.0}
    assert over(home.at(360.0, False, True, floor=asks(50.0, "opening", **again), hall=asks(299.9)))
    decision = home.at(420.0, False, True, floor=asks(50.1, "opening", **again), hall=asks(299.9))
    assert (heats(decision), decision.reason) == (True, HouseReason.TOGETHER)


def test_with_every_relay_in_its_pause_the_call_by_power_is_over() -> None:
    """Two relays of 350 W, each enough by itself: the first one's pause changes nothing, the second
    one's ends the call, whatever the boiler does."""
    for boiler_on in (True, False, None):
        home = burning(P, T, one=asks(350.0), two=asks(350.0))
        decision = home.at(240.0, True, False, one=asks(350.0, "rest"), two=asks(350.0))
        assert (heats(decision), decision.reason) == (True, HouseReason.ALONE)
        both = {"one": asks(350.0, "rest"), "two": asks(350.0, "rest")}
        ended = home.at(300.0, boiler_on, False, **both)
        assert (over(ended), ended.reason) == (True, HouseReason.NOT_OPEN)
        assert ended.asked_w == 0.0


@pytest.mark.parametrize("hall_valve", ["rest", "open"])
def test_a_shut_zone_by_power_lets_no_other_rooms_valve_carry_the_burn(hall_valve: str) -> None:
    """The hall may call alone and pauses; the cellar, which may not, has only begun to open. The
    warm room's valve carried the burn while the hall was open: for a shut one it does not."""
    cellar = asks(400.0, "opening", since=300.0, settings=not_alone(Keep.WHILE_COLD))
    home = burning(P, T, hall=asks(400.0), warm=temp(-1.0))
    at_first = home.at(300.0, True, False, hall=asks(400.0), warm=temp(-1.0), cellar=cellar)
    assert heats(at_first)
    decision = home.at(
        310.0, True, False, hall=asks(400.0, hall_valve), warm=temp(-1.0), cellar=cellar
    )
    assert (decision.state.on, decision.zones["cellar"].holds) == (True, True)
    assert heats(decision) is (hall_valve == "open")


def test_a_pause_its_actuator_outlasts_holds_the_call_and_begins_no_burn() -> None:
    """A relay off for less than its valve takes to close: the valve is still open, so its watts
    count. A boiler that runs burns on; one that does not is not begun by it."""
    home = burning(P, T, floor=asks(350.0))
    decision = home.at(240.0, True, False, floor=asks(300.0, "pause"))
    assert (heats(decision), decision.reason) == (True, HouseReason.LASTING)
    assert (decision.asked_w, decision.end_w) == (pytest.approx(300.0), pytest.approx(300.0))
    decision = home.at(250.0, False, False, floor=asks(300.0, "pause"))
    assert (heats(decision), decision.reason) == (False, HouseReason.RESTING)
    assert (decision.state.on, decision.zones["floor"].holds) == (True, True)


def test_a_relay_in_its_pause_starts_nothing() -> None:
    """Neither by the sum nor by its own watts."""
    for pause in (asks(200.0, "rest"), asks(2500.0, "rest"), asks(200.0, "rest", settings=OWN_100)):
        decision = against(T, one=pause, two=asks(200.0))
        assert over(decision)
        assert (decision.asked_w, decision.zones["one"].part) == (pytest.approx(200.0), 0.0)
    assert heats(against(T, one=asks(200.0), two=asks(200.0)))


def test_before_the_boiler_has_run_a_pause_takes_the_call_back() -> None:
    """For a start resting zones do not count, and until then the start has to hold."""
    for left, stays in ((299.9, False), (300.0, True)):
        home = Home(threshold_w=T)
        assert heats(home.at(0.0, False, True, one=asks(200.0), two=asks(left)))
        decision = home.at(60.0, False, False, one=asks(200.0, "rest"), two=asks(left))
        assert (heats(decision), over(decision)) == (stays, not stays)


def test_a_relay_in_its_pause_does_not_bring_the_sum_to_the_threshold() -> None:
    """The room began the call. The floor's 200 W in its pause and the bath's 150 W are no 350 W:
    they hold nothing, and with the room done the call is over. With the floor open they are."""
    floor, bath = asks(200.0, "rest"), asks(150.0)
    assert over(against(T, floor=floor, bath=bath))
    home = burning(P, T, room=temp(0.2), floor=asks(200.0), bath=asks(100.0))
    decision = home.at(240.0, True, False, room=temp(0.2), floor=floor, bath=bath)
    assert (decision.end_w, decision.asked_w) == (None, pytest.approx(150.0))
    kept = home.state
    assert over(home.at(300.0, True, False, room=done(A), floor=floor, bath=bath))
    home = Home(state=kept, threshold_w=T)
    decision = home.at(300.0, True, False, room=done(A), floor=asks(200.0), bath=bath)
    assert (heats(decision), decision.end_w) == (True, pytest.approx(300.0))


in_or_out = pytest.mark.parametrize("place", [True, False], ids=["in the call", "outside it"])
"""Whether the relay was open in the call before its pause, or has paused since before it."""


@in_or_out
@pytest.mark.parametrize(
    ("own", "bath_w", "end_w", "floor_end_w"),
    [(None, 150.0, 300.0, None), (100.0, 10.0, None, 50.0)],
    ids=["the sum", "its own watts"],
)
def test_a_relay_in_its_pause_holds_nothing_with_or_without_a_place_in_the_call(
    place: bool, own: float | None, bath_w: float, end_w: float | None, floor_end_w: float | None
) -> None:
    """A room by temperature began the call. The floor's 200 W make up the threshold, or are over
    its own 100 W: they are told and hold the call once it is open again, and not before."""

    def floor(valve: str) -> ZoneCall:
        return asks(200.0, valve, settings={"own": own})

    bath, room = asks(bath_w), temp(0.2)
    home = burning(
        P, T, room=room, floor=floor("open" if place else "rest"), bath=asks(min(bath_w, 100.0))
    )
    decision = home.at(240.0, True, False, room=room, floor=floor("rest"), bath=bath)
    share = decision.zones["floor"]
    assert (share.member is not None, share.holds, share.role) == (place, False, Role.CLOSED)
    assert decision.zones["bath"].holds is False
    assert decision.asked_w == pytest.approx(bath_w)
    assert (decision.end_w, share.end_w) == (None, None)
    after = Home(state=home.state, threshold_w=T)
    assert over(after.at(300.0, True, False, room=done(A), floor=floor("rest"), bath=bath))
    opened = home.at(300.0, True, False, room=done(A), floor=floor("open"), bath=bath)
    assert (heats(opened), opened.asked_w) == (True, pytest.approx(bath_w + 200.0))
    assert (opened.end_w, opened.zones["floor"].end_w) == (end_w, floor_end_w)


@pytest.mark.parametrize("opened", [True, False], ids=["open at first", "in its pause all along"])
def test_before_the_boiler_has_run_only_a_sum_of_open_valves_holds_down_to_its_end(
    opened: bool,
) -> None:
    """The room began the call; the bath asks for 310 W, the floor for 60. Only with the floor open
    has the sum been at 350 W, so that the bath alone holds it down to 300. Else the call is taken
    back as the room is done."""
    home, bath = Home(threshold_w=T), asks(310.0)
    given = {"room": temp(0.2), "bath": bath, "floor": asks(60.0, "open" if opened else "rest")}
    begun = home.at(0.0, False, True, **given)
    assert (heats(begun), begun.asked_w) == (True, pytest.approx(370.0 if opened else 310.0))
    given["floor"] = asks(60.0, "rest")
    decision = home.at(60.0, False, False, **given)
    assert (decision.end_w, decision.asked_w) == (300.0 if opened else None, 310.0)
    ended = home.at(120.0, False, False, room=done(A), bath=bath, floor=given["floor"])
    assert (heats(ended), over(ended)) == (opened, not opened)


@pytest.mark.parametrize(
    ("valve", "holds"),
    [
        *[(valve, True) for valve in ("open", "opening", "pause", "gap")],
        *[(valve, False) for valve in ("rest", "shut", "held", "unknown")],
    ],
)
def test_which_valves_watts_hold_the_call(valve: str, holds: bool) -> None:
    """Those in their run, a relay's pause that its actuator outlasts and a short gap in it. A relay
    in a longer pause, a valve reported shut, held open without a wish or not known asks for watts
    nobody can take."""
    home = burning(P, T, one=asks(200.0), two=asks(200.0))
    decision = home.at(240.0, True, False, one=asks(200.0, valve), two=asks(200.0))
    assert decision.state.on is holds
    assert over(decision) is not holds
    assert decision.asked_w == pytest.approx(400.0 if holds else 200.0)


# …its own watts

OWN_100: dict[str, Any] = {"own": 100.0}


@pytest.mark.parametrize(
    ("own", "power_w", "threshold_w", "hysteresis_w", "last", "under", "end_w"),
    [
        (100.0, 300.0, T, 50.0, 50.0, 49.9, 50.0),
        (100.0, 1000.0, T, 0.0, 100.0, 99.9, 100.0),
        (100.0, 1000.0, None, 50.0, 50.0, 49.9, 50.0),
        (100.0, 1000.0, 0.0, 50.0, 50.0, 49.9, 50.0),
        (100.0, 1000.0, T, 100.0, 0.01, 0.0, 0.0),
        (100.0, 1000.0, T, 5000.0, 0.01, 0.0, 0.0),
        (30.0, 1000.0, T, 50.0, 0.01, 0.0, 0.0),
        (1.0, 1000.0, T, 0.0, 1.0, 0.9, 1.0),
        (500.0, 300.0, T, 50.0, 250.0, 249.9, 250.0),
        (349.0, 1000.0, T, 50.0, 299.0, 298.9, 299.0),
    ],
    ids=[
        "100 W",
        "no hysteresis",
        "no threshold",
        "the threshold is off",
        "a hysteresis as large as its watts",
        "a larger one",
        "watts smaller than the hysteresis",
        "1 W",
        "more than its power: from all of it",
        "just under the threshold",
    ],
)
def test_a_zone_that_called_from_its_own_watts_ends_under_them_less_the_hysteresis(
    own: float,
    power_w: float,
    threshold_w: float | None,
    hysteresis_w: float,
    last: float,
    under: float,
    end_w: float,
) -> None:
    def bath(asked: float) -> ZoneCall:
        return watts(asked / power_w, power_w, settings={"own": own})

    start = min(own, power_w)
    for ran in (True, False):
        home = Home(with_hysteresis(hysteresis_w), threshold_w=threshold_w)
        begun = home.at(0.0, False, True, bath=bath(start))
        assert (heats(begun), begun.reason) == (True, HouseReason.ALONE)
        for now, asked in ((60.0, (start + last) / 2.0), (120.0, last)):
            decision = home.at(now, ran, False, bath=bath(asked))
            share = decision.zones["bath"]
            assert (heats(decision), share.member, share.holds) == (True, "caller", True), asked
            assert (share.role, share.end_w) == (Role.CALLS, pytest.approx(end_w))
            assert decision.end_w is None  # the sum has never been at the threshold
            reason = HouseReason.ALONE if asked >= start else HouseReason.LASTING
            assert decision.reason is reason
        assert over(home.at(180.0, ran, False, bath=bath(under)))
        if last < start:  # …and it starts at its own watts again, not at its end
            assert over(home.at(240.0, False, True, bath=bath((start + last) / 2.0)))
        assert heats(home.at(300.0, False, True, bath=bath(start)))


@pytest.mark.parametrize(
    ("bath_w", "hall_w", "goes_on", "end_w", "bath_end_w"),
    [
        (50.0, 40.0, True, None, 50.0),  # its own watts, whatever the others ask for
        (50.0, 0.0, True, None, 50.0),
        (49.9, 40.0, False, None, None),
        (49.9, 300.0, False, None, None),  # 349.9 W, never at the threshold in this call
        (49.9, 300.1, True, 300.0, None),  # 350 W: the sum
        (99.0, 1.0, True, None, 50.0),
    ],
)
def test_its_own_watts_beside_a_smaller_or_a_larger_sum(
    bath_w: float, hall_w: float, goes_on: bool, end_w: float | None, bath_end_w: float | None
) -> None:
    """The bath called from its 100 W, the hall was heated along at 40 W."""
    home = burning(P, T, bath=asks(100.0, settings=OWN_100), hall=asks(40.0))
    given = {"bath": asks(bath_w, settings=OWN_100), "hall": asks(hall_w)}
    decision = home.at(240.0, True, False, **given)
    assert (heats(decision), over(decision)) == (goes_on, not goes_on)
    assert decision.end_w == (None if end_w is None else pytest.approx(end_w))
    assert decision.zones["bath"].end_w == (None if bath_end_w is None else 50.0)
    assert decision.zones["hall"].end_w is None
    assert decision.zones["hall"].holds is (goes_on and hall_w > 0.0)


def test_the_sum_and_a_zones_own_watts_each_have_their_end() -> None:
    """The bath calls from 100 W, the hall makes up the 350 W: under one's end the other holds."""
    first = {"bath": asks(100.0, settings=OWN_100), "hall": asks(250.0)}
    home = burning(P, T, **first)
    share = home.at(240.0, True, False, **first).zones["bath"]
    assert share.end_w == pytest.approx(50.0)
    by_sum = home.at(300.0, True, False, bath=asks(40.0, settings=OWN_100), hall=asks(260.0))
    assert (by_sum.end_w, by_sum.zones["bath"].end_w) == (pytest.approx(300.0), None)
    assert (heats(by_sum), by_sum.zones["bath"].holds) == (True, True)
    assert over(home.at(360.0, True, False, bath=asks(40.0, settings=OWN_100), hall=asks(259.0)))

    home = burning(P, T, **first)
    by_own = home.at(240.0, True, False, bath=asks(50.0, settings=OWN_100), hall=asks(0.0))
    assert (by_own.end_w, by_own.zones["bath"].end_w) == (None, pytest.approx(50.0))
    assert (heats(by_own), by_own.zones["hall"].member) == (True, None)


def test_a_zone_under_the_end_of_its_own_watts_has_to_reach_them_again() -> None:
    """The hall's 350 W hold the call meanwhile. At 99 W the bath holds nothing of its own; as the
    hall is done, the call is over."""
    home = burning(P, T, bath=asks(100.0, settings=OWN_100), hall=asks(350.0))
    for now, asked, end_w in (
        (240.0, 50.0, 50.0),
        (300.0, 49.0, None),
        (360.0, 99.0, None),
        (420.0, 100.0, 50.0),
        (480.0, 49.0, None),
        (540.0, 99.0, None),
    ):
        given = {"bath": asks(asked, settings=OWN_100), "hall": asks(350.0)}
        decision = home.at(now, True, False, **given)
        assert (heats(decision), decision.zones["bath"].end_w) == (True, end_w), asked
    left = {"bath": asks(99.0, settings=OWN_100), "hall": asks(0.0)}
    assert over(home.at(600.0, True, False, **left))


def test_a_zone_heated_along_under_its_own_watts_holds_the_call_once_at_them() -> None:
    """The room by temperature began the call. At 99 W the bath is only heated along, at its 100 W
    it calls and holds it, down to 50 W."""
    given: dict[str, Any] = {"settings": OWN_100}
    home = burning(P, T, room=temp(0.2), bath=asks(99.0, **given))
    share = home.at(240.0, True, False, room=temp(0.2), bath=asks(99.0, **given)).zones["bath"]
    assert (share.member, share.role, share.holds) == ("joined", Role.ADDS, False)
    after = Home(state=home.state, threshold_w=T)
    assert over(after.at(300.0, True, False, room=done(A), bath=asks(99.0, **given)))
    share = home.at(300.0, True, False, room=temp(0.2), bath=asks(100.0, **given)).zones["bath"]
    assert (share.member, share.role, share.holds) == ("caller", Role.CALLS, True)
    assert heats(home.at(360.0, True, False, room=done(A), bath=asks(50.0, **given)))
    assert over(home.at(420.0, True, False, room=done(A), bath=asks(49.9, **given)))


def test_the_part_of_a_zone_is_1_at_least_while_its_own_watts_hold_the_call() -> None:
    """From its 100 W on, and then down to 50 W: under them only what it adds to the 350 W."""
    home = burning(P, T, room=temp(0.2), bath=asks(99.0, settings=OWN_100))
    for index, (asked, part) in enumerate(
        ((99.0, 99 / T), (100.0, 1.0), (50.0, 1.0), (49.0, 49 / T), (99.0, 99 / T), (700.0, 2.0))
    ):
        bath = asks(asked, settings=OWN_100)
        decision = home.at(240.0 + 60.0 * index, True, False, room=temp(0.2), bath=bath)
        assert decision.zones["bath"].part == pytest.approx(part), asked


def test_a_relay_that_called_from_its_own_watts_ends_the_call_with_its_pause() -> None:
    """Over its own 100 W all along; its next ON phase begins a call again only from there on."""
    given: dict[str, Any] = {"settings": OWN_100}
    home = burning(P, None, floor=asks(100.0, **given))
    decision = home.at(240.0, True, False, floor=asks(190.0, "rest", **given))
    assert (over(decision), decision.reason) == (True, HouseReason.NOT_OPEN)
    assert decision.asked_w == 0.0
    assert over(home.at(1800.0, False, True, floor=asks(99.0, **given)))
    assert heats(home.at(1860.0, False, True, floor=asks(100.0, **given)))


def test_a_pause_takes_a_zones_own_hold_away_though_the_call_goes_on() -> None:
    """The room holds the call through the floor's pause. Open again, the floor holds it by its own
    watts only once it is at them again, not from under them by the hysteresis."""
    given: dict[str, Any] = {"settings": OWN_100}
    home = burning(P, None, room=temp(0.2), floor=asks(100.0, **given))
    resting = asks(100.0, "rest", **given)
    decision = home.at(240.0, True, False, room=temp(0.2), floor=resting)
    assert (decision.state.on, decision.zones["floor"].member) == (True, "caller")
    for now, asked, end_w in ((300.0, 99.0, None), (360.0, 100.0, 50.0), (420.0, 50.0, 50.0)):
        decision = home.at(now, True, False, room=temp(0.2), floor=asks(asked, **given))
        assert decision.zones["floor"].end_w == pytest.approx(end_w)
        assert decision.zones["floor"].holds is (end_w is not None)


@pytest.mark.parametrize("valve", ["gap", "pause"])
def test_its_own_watts_reached_outside_the_call_count_for_nothing_later(valve: str) -> None:
    """The floor by temperature called and pauses, so nobody may join. The bath asks for 200 W while
    it is not reported open: over its 100 W, but no start. At 60 W it has them still to reach."""
    given: dict[str, Any] = {"settings": OWN_100}
    home, floor = burning(P, T, floor=temp(1.0)), temp(1.0, "rest")
    for now, bath in ((240.0, asks(200.0, valve, **given)), (300.0, asks(60.0, **given))):
        decision = home.at(now, True, False, floor=floor, bath=bath)
        share = decision.zones["bath"]
        assert (share.member, share.holds, share.end_w) == (None, False, None), now
        assert (decision.state.on, decision.state.own_on) == (True, frozenset())
    assert over(home.at(360.0, True, False, floor=done(A), bath=asks(60.0, **given)))


# …a zone that may not call alone


@pytest.mark.parametrize("keep", list(Keep))
@pytest.mark.parametrize("ran", [True, False], ids=["burning", "not yet"])
def test_beside_the_others_a_zone_that_may_not_call_alone_is_in_the_sum(
    keep: Keep, ran: bool
) -> None:
    """It asks for 2500 W; the hall for 175 W, so together they are at 350 W. "Never" adds no more
    than the hall to the end too; "while still cold" all its watts, once the boiler has run."""
    cellar = asks(2500.0, settings=not_alone(keep))
    home = Home(threshold_w=T)
    assert over(Home(threshold_w=T).at(0.0, cellar=cellar, hall=asks(174.9)))
    assert heats(home.at(0.0, False, True, cellar=cellar, hall=asks(175.0)))
    at = home.at(60.0, ran, False, cellar=cellar, hall=asks(150.0))
    assert (heats(at), at.end_w) == (True, pytest.approx(300.0))
    assert at.zones["cellar"].member == "joined"
    assert at.asked_w == pytest.approx(2650.0)  # nothing held back
    under = home.at(120.0, ran, False, cellar=cellar, hall=asks(149.9))
    cold = ran and keep is Keep.WHILE_COLD
    assert (heats(under), over(under)) == (cold, not cold)


def cellar_left_alone(
    asked: float, keep: Keep, power_w: Any = 1000.0, threshold_w: Any = T, **settings: Any
) -> Decision:
    """A call of a room by temperature and a cellar by power that may not call alone and asks for
    all of its heat; then the room is done, and the cellar asks for ``asked`` of its power."""
    given = {**not_alone(keep), **settings}
    home = burning(P, threshold_w, room=temp(0.2), cellar=watts(1.0, power_w, settings=given))
    left = watts(asked, power_w, settings=given)
    return home.at(240.0, True, False, room=done(A), cellar=left)


@pytest.mark.parametrize(
    ("power_w", "threshold_w", "last"),
    [(1000.0, T, 0.3), (350.0, T, 300.0 / 350.0), (1000.0, 150.0, 0.1), (1000.0, 40.0, 0.001)],
)
def test_while_still_cold_it_is_heated_on_alone_down_to_the_end_of_the_sum(
    power_w: float, threshold_w: float, last: float
) -> None:
    kept = cellar_left_alone(last, Keep.WHILE_COLD, power_w, threshold_w)
    share = kept.zones["cellar"]
    assert (heats(kept), kept.reason) == (True, HouseReason.LASTING)
    assert (share.member, share.holds, share.role) == ("joined", True, Role.ADDS)
    assert (share.own_limit, share.end_w) == (None, None)  # it never starts the boiler by itself
    assert share.part == 0.0  # and fills nothing of a start: there is no other
    assert kept.end_w == pytest.approx(max(threshold_w - 50.0, 0.0))
    under = max(last - 0.001, 0.0)
    assert over(cellar_left_alone(under, Keep.WHILE_COLD, power_w, threshold_w))
    assert over(cellar_left_alone(1.0, Keep.NEVER, power_w, threshold_w))


@pytest.mark.parametrize(
    ("power_w", "threshold_w"),
    [(349.0, T), (300.0, T), (None, T), (1000.0, None), (1000.0, 0.0)],
    ids=["just too small", "too small", "no power", "no threshold", "threshold off"],
)
def test_without_the_thresholds_watts_a_cold_cellar_is_not_heated_on_alone(
    power_w: float | None, threshold_w: float | None
) -> None:
    """All of its heat was never as much as the threshold; watts of its own stored for it do not
    help."""
    for keep in Keep:
        assert over(cellar_left_alone(1.0, keep, power_w, threshold_w))
        assert over(cellar_left_alone(1.0, keep, power_w, threshold_w, own=100.0))


@pytest.mark.parametrize("keep", list(Keep))
@pytest.mark.parametrize("hall", ["open", "pause", "rest"])
def test_when_the_valve_of_a_zone_that_may_not_call_alone_begins_a_burn(
    keep: Keep, hall: str
) -> None:
    """The boiler is off, both relays off for a moment, the call goes on by the sum. A burn begins
    through the cellar's valve while it is still cold, or while the hall's is open; with "never"
    the hall's longer pause ends the call."""
    cellar = asks(2500.0, settings=not_alone(keep))
    home = burning(P, T, hall=asks(200.0), cellar=cellar)
    off = asks(2500.0, "pause", settings=not_alone(keep))
    waits = home.at(240.0, False, False, hall=asks(200.0, "pause"), cellar=off)
    assert (heats(waits), waits.reason) == (False, HouseReason.RESTING)
    assert (waits.state.on, waits.end_w) == (True, pytest.approx(300.0))
    decision = home.at(300.0, False, True, hall=asks(200.0, hall), cellar=cellar)
    begins = hall != "rest" or keep is Keep.WHILE_COLD
    assert (decision.state.on, decision.end_w) == (begins, 300.0 if begins else None)
    assert (heats(decision), decision.zones["cellar"].holds) == (begins, begins)


@pytest.mark.parametrize("keep", list(Keep))
def test_a_call_held_by_anothers_own_watts_ends_with_that_ones_pause(keep: Keep) -> None:
    """The floor called from its 100 W and pauses. The sum has never been at the threshold, so the
    cellar's open valve holds nothing and begins no burn."""
    cellar, given = asks(200.0, settings=not_alone(keep)), {"settings": OWN_100}
    home = burning(P, T, floor=asks(100.0, **given), cellar=cellar)
    assert home.state.members == {"floor": True, "cellar": False}
    floor = asks(100.0, "rest", **given)
    decision = home.at(240.0, True, False, floor=floor, cellar=cellar)
    assert (over(decision), decision.reason) == (True, HouseReason.BELOW_LIMIT)
    assert heats(home.at(300.0, False, True, floor=asks(100.0, **given), cellar=cellar))


def test_two_zones_that_may_not_call_alone_hold_the_call_together() -> None:
    """The larger adds as much as the smaller: 175 W each to start, 150 W to go on."""
    given: dict[str, Any] = {"settings": not_alone(Keep.NEVER)}
    big = asks(1000.0, **given)
    assert over(against(T, cellar=big, attic=asks(174.0, **given)))
    home = burning(P, T, cellar=big, attic=asks(175.0, **given))
    assert heats(home.at(240.0, True, False, cellar=big, attic=asks(150.0, **given)))
    assert over(home.at(300.0, True, False, cellar=big, attic=asks(149.0, **given)))


@pytest.mark.parametrize("keep", list(Keep))
@pytest.mark.parametrize("beside", ["a caller by power", "a floor in its pause"])
def test_a_cellar_that_opens_outside_the_call_neither_joins_nor_holds_it(
    beside: str, keep: Keep
) -> None:
    """It asks for 463 W and may not call alone. The hall asks for 10 W, so the cellar adds no more:
    after the hall's own call, which a room holds on, or heated along by a floor that pauses. The
    call ends with the room or the floor."""
    cellar = asks(463.0, settings=not_alone(keep))
    shut = asks(463.0, "shut", settings=not_alone(keep))
    if beside == "a caller by power":
        home, by_temperature = burning(P, T, hall=asks(350.0), room=temp(0.06), cellar=shut), "open"
        home.at(240.0, True, False, hall=asks(10.0), room=temp(0.06), cellar=shut)
    else:
        home, by_temperature = burning(P, T, hall=asks(10.0), room=temp(1.0), cellar=shut), "rest"
    for now in (300.0, 360.0):
        room = temp(0.06, by_temperature)
        decision = home.at(now, True, False, hall=asks(10.0), room=room, cellar=cellar)
        assert (decision.state.on, decision.end_w) == (True, None)
        assert decision.zones["cellar"].member is None
        assert [name for name, share in decision.zones.items() if share.holds] == ["room"]
    assert over(home.at(420.0, True, False, hall=asks(10.0), room=done(A), cellar=cellar))


@pytest.mark.parametrize("keep", list(Keep))
def test_a_cellar_that_joined_counts_whole_from_the_next_evaluation_on(keep: Keep) -> None:
    """A room by temperature called, its valve is open: the cellar joins. While still cold it then
    holds the call by its 463 W, and is heated on alone down to 300 W."""
    given, cold = {"settings": not_alone(keep)}, keep is Keep.WHILE_COLD
    home = burning(P, T, room=temp(0.2), cellar=asks(463.0, "shut", **given))
    for now, holds in ((240.0, False), (300.0, cold)):
        decision = home.at(now, True, False, room=temp(0.2), cellar=asks(463.0, **given))
        share = decision.zones["cellar"]
        assert (share.member, share.holds) == ("joined", holds), now
        assert decision.end_w == (pytest.approx(300.0) if holds else None)
    left = home.at(360.0, True, False, room=done(A), cellar=asks(300.0, **given))
    assert (heats(left), over(left)) == (cold, not cold)
    assert over(home.at(420.0, True, False, room=done(A), cellar=asks(299.9, **given)))


# …a zone by power that is only heated along, in a call that zones by temperature hold on

held_or_not = pytest.mark.parametrize(
    ("own", "asked", "held"),
    [(None, 300.0, True), (None, 299.9, False), (100.0, 50.0, True), (100.0, 49.9, False)],
    ids=["by the sum", "under its end", "by its own watts", "under their end"],
)
"""The hall by power called the boiler; what it asks for now, and whether that holds the call."""


@held_or_not
@pytest.mark.parametrize("valve", ["open", "pause"])
def test_the_valve_of_a_zone_by_power_lets_a_room_join_only_while_power_holds_the_call(
    own: float | None, asked: float, held: bool, valve: str
) -> None:
    """A room holds the call on. The hall keeps its place in it, but lets nobody in any more."""
    given, room = {"settings": {"own": own}}, temp(0.06)
    home = burning(P, T, hall=asks(350.0, **given), room=room)
    for now in (240.0, 300.0):
        hall = asks(asked, valve, **given)
        decision = home.at(now, True, False, hall=hall, room=room, den=temp(0.07))
        share = decision.zones["hall"]
        assert (heats(decision), share.member, share.holds) == (True, "caller", held)
        assert share.role is (Role.CALLS if held else Role.ADDS)
        assert decision.zones["den"].member == ("joined" if held else None)


def test_beside_a_zone_heated_along_a_start_or_an_open_caller_still_lets_a_room_join() -> None:
    hall = asks(50.0)
    home = burning(P, T, hall=asks(350.0), room=temp(0.06))
    assert heats(home.at(240.0, True, False, hall=hall, room=temp(0.06)))
    for short, joins in ((0.139, False), (0.14, True)):  # with the room's 0.06 K a start
        after = Home(state=home.state, threshold_w=T)
        decision = after.at(300.0, True, False, hall=hall, room=temp(0.06), den=temp(short))
        assert decision.zones["den"].member == ("joined" if joins else None)
    home.at(300.0, True, False, hall=hall, room=temp(0.2))  # the room is a caller now
    for valve, joins in (("rest", False), ("open", True)):
        after = Home(state=home.state, threshold_w=T)
        room = temp(0.06, valve)
        decision = after.at(360.0, True, False, hall=hall, room=room, den=temp(0.07))
        assert decision.zones["den"].member == ("joined" if joins else None), valve


@held_or_not
@pytest.mark.parametrize("keep", list(Keep))
def test_a_cellar_by_temperature_has_company_only_while_power_holds_the_call(
    keep: Keep, own: float | None, asked: float, held: bool
) -> None:
    """It may not call alone and is not at its own limit: with the hall only heated along there is
    no other zone in the call, though the hall's valve is open."""
    given, cellar = {"settings": {"own": own}}, temp(HALF[A], settings=not_alone(keep))
    home = burning(P, T, hall=asks(350.0, **given), cellar=cellar)
    decision = home.at(240.0, True, False, hall=asks(asked, **given), cellar=cellar)
    assert (heats(decision), over(decision)) == (held, not held)
    assert decision.zones["cellar"].holds is held


def test_beside_a_zone_heated_along_a_cellar_goes_by_its_own_setting() -> None:
    """The room began the call and is done; the hall's 349 W have never been the threshold."""
    cases = ((Keep.NEVER, 1.0, False), (Keep.WHILE_COLD, 0.2, True), (Keep.WHILE_COLD, 0.19, False))
    for keep, short, goes_on in cases:
        given = {"hall": asks(349.0), "cellar": temp(short, settings=not_alone(keep))}
        home = burning(P, T, room=temp(1.0), **given)
        decision = home.at(240.0, True, False, room=done(A), **given)
        assert (heats(decision), over(decision)) == (goes_on, not goes_on), (keep, short)
        assert decision.zones["hall"].holds is False


@held_or_not
@pytest.mark.parametrize("valve", ["open", "pause", "rest"])
def test_a_zone_by_power_has_the_burn_carried_only_while_power_holds_the_call(
    own: float | None, asked: float, held: bool, valve: str
) -> None:
    """The floor by temperature may not call alone and pauses. The boiler runs on through the hall's
    valve only while the hall holds the call too; in the hall's own pause it holds nothing, and no
    warm room's valve carries the burn."""
    given = {"settings": {"own": own}}

    def floor(valve: str) -> ZoneCall:
        return temp(1.0, valve, settings=not_alone(Keep.WHILE_COLD))

    home = burning(P, T, hall=asks(350.0, **given), floor=floor("open"), room=temp(-1.0))
    hall = asks(asked, valve, **given)
    decision = home.at(240.0, True, False, hall=hall, floor=floor("rest"), room=temp(-1.0))
    assert (decision.state.on, decision.zones["floor"].holds) == (True, True)
    held = held and valve != "rest"
    assert (heats(decision), decision.zones["hall"].holds) == (held, held)
    assert decision.reason is (HouseReason.LASTING if held else HouseReason.RESTING)


@pytest.mark.parametrize("by", ["the sum", "another zone's own watts"])
def test_once_power_holds_the_call_again_all_its_zones_do(by: str) -> None:
    """The hall, long under its end, holds and calls again, and a room may join. A room that has
    joined keeps its place when that is over once more."""
    given: dict[str, Any] = {"settings": OWN_100}
    home = burning(P, T, hall=asks(350.0), bath=asks(5.0, **given), room=temp(0.06))
    back = (340.0, 10.0) if by == "the sum" else (50.0, 100.0)
    for index, (hall_w, bath_w, held) in enumerate(
        ((50.0, 5.0, False), (340.0, 9.0, False), (*back, True), (50.0, 49.0, False))
    ):
        zones = {"hall": asks(hall_w), "bath": asks(bath_w, **given), "room": temp(0.06)}
        decision = home.at(240.0 + 60.0 * index, True, False, **zones, den=temp(0.07))
        share = decision.zones["hall"]
        assert (heats(decision), share.member) == (True, "caller")
        assert (share.holds, decision.zones["bath"].holds) == (held, held), index
        assert share.role is (Role.CALLS if held else Role.ADDS)
        assert decision.zones["den"].member == ("joined" if index >= 2 else None)


@pytest.mark.parametrize(("asked", "ends"), [(50.0, 1200.0), (299.0, 1200.0), (300.0, 86400.0)])
def test_a_zone_that_asks_for_a_little_all_day_hands_no_call_on(asked: float, ends: float) -> None:
    """The hall by power calls for 5 min and then asks for 2 % of its heat all day. Two rooms by
    temperature, a little short, take turns of 20 min: the call ends with the first of them, and
    none begins again. Where the hall still holds it, it lasts all day."""
    home, heating, heated = Home(threshold_w=T), False, []
    for now in grid(86400.0 - 120.0, 120.0):
        first = now // 1200.0 % 2.0 == 0.0
        rooms = {"bath": temp(0.1 if first else -0.1), "den": temp(-0.1 if first else 0.1)}
        for name, call in rooms.items():
            rooms[name] = replace(call, weight=0.5)  # a quarter of its own limit
        hall = asks(500.0 if now < 300.0 else asked)
        heating = heats(home.at(now, heating, not heating, hall=hall, **rooms))
        if heating:
            heated.append(now)
    assert heated == grid(ends - 120.0, 120.0)


@pytest.mark.parametrize(
    ("valve", "role"),
    [
        ("shut", Role.CLOSED),
        ("rest", Role.CLOSED),
        ("unknown", Role.OPENING_UNKNOWN),
        ("pause", None),
    ],
)
def test_a_zone_shut_in_the_call_has_the_role_of_a_shut_one_by_power(
    valve: str, role: Role | None
) -> None:
    """Its watts are not in the sum; its place in the call stays. So too a relay in its pause, but
    not in one its actuator outlasts. By temperature a zone in the call keeps its role, unless its
    opening is not known. The study holds the call by power."""
    first = {"hall": asks(350.0), "bath": asks(10.0), "room": temp(0.2), "den": temp(0.06)}
    home = burning(P, T, study=asks(350.0), **first)
    decision = home.at(
        240.0,
        True,
        False,
        study=asks(350.0),
        hall=asks(350.0, valve),
        bath=asks(10.0, valve),
        room=temp(0.2, valve),
        den=temp(0.06, valve),
    )
    shares = [decision.zones[name] for name in first]
    assert [share.member for share in shares] == ["caller", "joined"] * 2
    assert [share.role for share in shares[:2]] == [role or Role.CALLS, role or Role.ADDS]
    unknown = Role.OPENING_UNKNOWN if valve == "unknown" else None
    assert [share.role for share in shares[2:]] == [unknown or Role.CALLS, unknown or Role.ADDS]
    assert [share.holds for share in shares] == [role is None] * 2 + [True] * 2


# …changed in the call


@pytest.mark.parametrize("ran", [True, False], ids=["burning", "not yet"])
@pytest.mark.parametrize(
    ("threshold_w", "hysteresis_w", "asked", "goes_on"),
    [
        (500.0, 50.0, 450.0, True),
        (500.0, 50.0, 449.9, False),
        (400.0, 50.0, 350.0, True),
        (400.1, 50.0, 350.0, False),
        (200.0, 50.0, 150.0, True),
        (200.0, 50.0, 149.9, False),
        (30.0, 50.0, 0.1, True),
        (0.0, 50.0, 2500.0, False),
        (None, 50.0, 2500.0, False),
        (T, 0.0, 349.9, False),
        (T, 0.0, 350.0, True),
        (T, 200.0, 150.0, True),
        (T, 200.0, 149.9, False),
        (T, 5000.0, 0.1, True),
        (500.0, 200.0, 300.0, True),
    ],
    ids=[
        "raised, at its end",
        "raised, under its end",
        "raised by the hysteresis",
        "raised by more",
        "lowered, at its end",
        "lowered, under its end",
        "lowered under the hysteresis",
        "switched off",
        "none",
        "no hysteresis any more",
        "no hysteresis, at the threshold",
        "a larger hysteresis, at its end",
        "a larger hysteresis, under its end",
        "the largest hysteresis",
        "both",
    ],
)
def test_a_threshold_or_a_hysteresis_changed_in_a_call_acts_at_once(
    threshold_w: float | None, hysteresis_w: float, asked: float, goes_on: bool, ran: bool
) -> None:
    """The call began at 350 W with 50 W. Without a threshold there is no sum to hold it; where VT
    does not tell it for a while, the one read last is given here."""
    home = Home(threshold_w=T)
    assert heats(home.at(0.0, False, True, hall=asks(350.0)))
    home.params, home.threshold_w = with_hysteresis(hysteresis_w), threshold_w
    decision = home.at(60.0, ran, False, hall=asks(asked))
    assert (heats(decision), over(decision)) == (goes_on, not goes_on)
    if goes_on:
        assert threshold_w is not None
        assert decision.end_w == pytest.approx(max(threshold_w - hysteresis_w, 0.0))


def test_a_threshold_lowered_to_the_sum_in_a_call_of_a_room_lets_the_sum_hold_it() -> None:
    home = burning(P, T, room=temp(0.2), bath=asks(300.0))
    for threshold_w, holds in ((300.1, False), (300.0, True)):
        home.threshold_w = threshold_w
        decision = home.at(240.0, True, False, room=temp(0.2), bath=asks(300.0))
        assert decision.zones["bath"].holds is holds
        assert decision.end_w == (pytest.approx(250.0) if holds else None)


@pytest.mark.parametrize("threshold_w", [None, 0.0, 5000.0])
def test_a_threshold_out_of_reach_leaves_a_zones_own_watts_to_hold_the_call(
    threshold_w: float | None,
) -> None:
    home = burning(P, T, bath=asks(100.0, settings=OWN_100), hall=asks(300.0))
    home.threshold_w = threshold_w
    decision = home.at(240.0, True, False, bath=asks(50.0, settings=OWN_100), hall=asks(300.0))
    assert (heats(decision), decision.end_w) == (True, None)
    assert decision.zones["bath"].end_w == pytest.approx(50.0)
    ended = home.at(300.0, True, False, bath=asks(49.0, settings=OWN_100), hall=asks(300.0))
    assert over(ended)


@pytest.mark.parametrize(
    ("power_w", "goes_on"), [(1000.0, True), (858.0, True), (857.0, False), (None, False)]
)
def test_a_power_changed_in_a_call_changes_the_watts_asked_for(
    power_w: float | None, goes_on: bool
) -> None:
    """35 % of 1000 W began it; 35 % of 858 W are 300.3 W. Without a power it asks for 0 W."""
    for ran in (True, False):
        home = Home(threshold_w=T)
        assert heats(home.at(0.0, False, True, hall=watts(0.35, 1000.0)))
        decision = home.at(60.0, ran, False, hall=watts(0.35, power_w))
        assert (heats(decision), over(decision)) == (goes_on, not goes_on)
        if power_w is None:
            assert decision.zones["hall"].role is Role.NO_POWER


# …who is over, and who is told what


@pytest.mark.parametrize("why", ["unsure", "off", "its window open", "cooling", "nothing to read"])
def test_the_watts_of_a_zone_that_is_out_hold_nothing(why: str) -> None:
    """Each of the two asks for 200 W; one falls out: 200 W are left, under the end."""
    given = {"valve": "rest", **DONE[why]}
    out = asks(200.0, **given)
    home = burning(P, T, hall=asks(200.0), bath=asks(200.0))
    assert over(home.at(240.0, True, False, hall=out, bath=asks(200.0)))


def test_a_tiny_request_holds_the_call_as_it_starts_it() -> None:
    """A relay at 0.4 % of 1000 W asks for 4 W, a valve at 1 % for 10 W: they count to the watt."""
    tiny = {"relay": watts(0.004, 1000.0), "valve": watts(0.01, 1000.0)}
    assert over(against(T, hall=asks(335.9), **tiny))
    home = burning(P, T, hall=asks(336.0), **tiny)
    assert [home.state.members[name] for name in tiny] == [False, False]
    assert heats(home.at(240.0, True, False, hall=asks(286.0), **tiny))
    assert over(home.at(300.0, True, False, hall=asks(285.9), **tiny))
    home = burning(with_hysteresis(T), T, hall=asks(336.0), **tiny)
    left = home.at(240.0, True, False, hall=asks(0.0), relay=tiny["relay"], valve=asks(0.0))
    assert (heats(left), left.asked_w, left.end_w) == (True, pytest.approx(4.0), 0.0)
    nothing = {name: asks(0.0) for name in ("hall", "relay", "valve")}
    assert over(home.at(300.0, True, False, **nothing))


@pytest.mark.parametrize(
    ("reason", "zones"),
    [
        (HouseReason.ALONE, {"hall": asks(350.0)}),
        (HouseReason.ALONE, {"hall": asks(100.0, settings=OWN_100)}),
        (HouseReason.TOGETHER, {"hall": asks(200.0), "bath": asks(150.0)}),
        (HouseReason.LASTING, {"hall": asks(349.9)}),
        (HouseReason.LASTING, {"hall": asks(300.0)}),
        (HouseReason.LASTING, {"hall": asks(150.0), "bath": asks(150.0)}),
        (HouseReason.LASTING, {"hall": asks(50.0, settings=OWN_100)}),
        (HouseReason.BELOW_LIMIT, {"hall": asks(299.9)}),
        (HouseReason.BELOW_LIMIT, {"hall": asks(49.9, settings=OWN_100)}),
        (HouseReason.BELOW_LIMIT, {"hall": asks(349.9, "rest")}),
        (HouseReason.NOT_OPEN, {"hall": asks(350.0, "rest")}),
        (HouseReason.NOTHING, {"hall": asks(0.0)}),
    ],
)
def test_every_reason_of_a_call_by_power(reason: HouseReason, zones: dict[str, ZoneCall]) -> None:
    """The call was begun by the sum and by the hall's own watts."""
    home = burning(P, T, hall=asks(350.0, settings=OWN_100), bath=asks(0.0))
    given = {"hall": zones["hall"], "bath": zones.get("bath", asks(0.0, "shut"))}
    decision = home.at(240.0, True, False, **given)
    assert decision.reason is reason
    assert heats(decision) is (
        reason in (HouseReason.ALONE, HouseReason.TOGETHER, HouseReason.LASTING)
    )
    assert over(decision) is not heats(decision)


def test_the_watts_asked_for_and_their_ends_are_told_in_a_call_and_out_of_it() -> None:
    """In a call and out of one the open zones' watts are told, never those of a shut valve, a
    relay's in its pause too, or of a silent room."""
    others = {
        "floor": asks(150.0, "rest"),
        "shut": asks(700.0, "shut"),
        "silent": asks(700.0, **SILENT),
        "room": temp(0.0),
    }
    before = against(T, hall=asks(320.0), **others)
    assert (over(before), before.asked_w) == (True, pytest.approx(320.0))
    home = burning(P, T, **{**others, "hall": asks(320.0), "floor": asks(150.0)})
    decision = home.at(240.0, True, False, hall=asks(320.0), **others)
    assert (heats(decision), decision.asked_w) == (True, pytest.approx(320.0))
    assert decision.end_w == pytest.approx(300.0)
    shares = decision.zones
    assert shares["floor"].asked_w == pytest.approx(150.0)  # a zone's own says what it asks for
    assert shares["shut"].asked_w == pytest.approx(700.0)
    assert shares["room"].asked_w is None
    assert {share.end_w for share in shares.values()} == {None}


# -- a member whose settings change in the call ----------------------------------------------------


@pytest.mark.parametrize(
    ("before", "after", "member"),
    [
        (temp(1.0), pct(0.5), "caller"),
        (temp(1.0), pct(0.15), "caller"),
        (temp(1.0), pct(0.149), None),
        (temp(1.0), pct(0.0), None),
        (temp(1.0), pct(0.5, has_percent=False), None),
        (temp(1.0), zone(None, 0.5, shortage_k=5.0), None),
        (pct(1.0), temp(0.0), "caller"),
        (pct(1.0), temp(-0.1), None),
    ],
    ids=[
        "asks",
        "at its new start",
        "under its new start",
        "over by its new end",
        "no percentage",
        "none chosen",
        "warm, not over",
        "over by temperature",
    ],
)
def test_a_way_changed_in_a_call_is_judged_by_the_new_way(
    before: ZoneCall, after: ZoneCall, member: str | None
) -> None:
    decision = burning(hall=before).at(240.0, True, False, hall=after)
    assert decision.zones["hall"].member == member
    assert heats(decision) is (member is not None)
    assert over(decision) is (member is None)


def test_a_zone_changed_to_power_in_a_call_of_another_is_heated_along() -> None:
    home = burning(hall=temp(1.0), bath=temp(1.0))
    decision = home.at(240.0, True, False, hall=pct(0.14), bath=temp(1.0))
    share = decision.zones["hall"]
    assert (heats(decision), share.member, share.holds) == (True, "caller", False)
    assert over(home.at(300.0, True, False, hall=pct(0.14), bath=done(A)))


@pytest.mark.parametrize("change", ["own", "size", "home"])
def test_a_limit_by_temperature_changed_in_a_call_is_in_force_at_once_and_ends_nothing(
    change: str,
) -> None:
    """Twice the limit: written in, by half the size or by the home's."""
    limit = LIMIT[A]
    before = after = temp(limit)
    params = P
    if change == "own":
        after = temp(limit, settings={"own": 2 * limit})
    elif change == "size":
        after = temp(limit, weight=0.5)
    else:
        params = replace(P, limit_k=0.4)
    for ran in (True, False):
        home = burning(hall=before) if ran else Home()
        if not ran:
            home.at(0.0, hall=before)
        home.params = params
        decision = home.at(240.0, ran, False, hall=after)
        share = decision.zones["hall"]
        assert (share.own_limit, share.part) == (pytest.approx(2 * limit), pytest.approx(0.5))
        assert share.member == ("caller" if ran else None)
        assert heats(decision) is ran  # before the boiler has run: taken back


@both_ways
def test_may_call_alone_switched_off_in_a_call_of_one_zone(way: Way) -> None:
    def after(value: float, keep: Keep) -> Decision:
        hall = zone(way, value, settings=not_alone(keep))
        return burning(hall=zone(way, 1.0)).at(240.0, True, False, hall=hall)

    assert over(after(1.0, Keep.NEVER))
    kept = after(1.0, Keep.WHILE_COLD)
    assert (kept.zones["hall"].member, heats(kept)) == ("joined", True)
    assert over(after(HALF[way], Keep.WHILE_COLD))


def test_may_call_alone_switched_off_and_on_again_beside_a_zone_by_power() -> None:
    """The hall called; barred it only adds, at most as much as the bath. Allowed again it is a
    caller once it reaches the threshold by itself."""
    home = burning(hall=pct(1.0), bath=pct(0.06))
    barred = home.at(
        240.0, True, False, hall=pct(1.0, settings=not_alone(Keep.NEVER)), bath=pct(0.06)
    )
    share = barred.zones["hall"]
    assert (heats(barred), share.member, share.holds) == (True, "joined", True)
    assert share.part == pytest.approx(60.0 / 150.0)
    for now, value, member in ((300.0, 0.149, "joined"), (360.0, 0.15, "caller")):
        decision = home.at(now, True, False, hall=pct(value), bath=pct(0.06))
        assert decision.zones["hall"].member == member


@pytest.mark.parametrize("way", [A], ids=["temperature"])
def test_may_call_alone_switched_off_and_on_again_beside_another_zone(way: Way) -> None:
    half, little = zone(way, HALF[way]), zone(way, 0.06)
    home = burning(hall=zone(way, 1.0), bath=half)
    barred = zone(way, 1.0, settings=not_alone(Keep.NEVER))
    decision = home.at(240.0, True, False, hall=barred, bath=half)
    assert (decision.zones["hall"].member, decision.zones["hall"].holds) == ("joined", True)
    barred = zone(way, HALF[way], settings=not_alone(Keep.NEVER))
    late = zone(way, 0.07, settings={"own": 1.0})
    decision = home.at(300.0, True, False, hall=barred, bath=little, den=late)
    assert filled(decision) < 1.0
    assert decision.zones["den"].member is None  # it lets no one in
    decision = home.at(360.0, True, False, hall=half, bath=little)
    assert decision.zones["hall"].member == "joined"  # on again: a caller once at its limit
    decision = home.at(420.0, True, False, hall=zone(way, LIMIT[way]), bath=little)
    assert decision.zones["hall"].member == "caller"


@both_ways
def test_whether_it_is_heated_on_changed_in_a_call_is_in_force_at_once(way: Way) -> None:
    def cellar(keep: Keep) -> ZoneCall:
        return zone(way, 1.0, settings=not_alone(keep))

    home = burning(hall=zone(way, 1.0), cellar=cellar(Keep.WHILE_COLD))
    assert heats(home.at(240.0, True, False, hall=done(way), cellar=cellar(Keep.WHILE_COLD)))
    assert over(home.at(300.0, True, False, hall=done(way), cellar=cellar(Keep.NEVER)))


@pytest.mark.parametrize(
    ("ends", "cold", "last"),
    [({"end_k": 0.3}, temp(1.0), temp(-0.2)), ({"hysteresis_w": 80.0}, pct(1.0), pct(0.07))],
    ids=["temperature", "percent"],
)
def test_an_end_changed_in_a_call_is_in_force_at_once(
    ends: dict[str, float], cold: ZoneCall, last: ZoneCall
) -> None:
    assert over(burning(hall=cold).at(240.0, True, False, hall=last))
    home = burning(hall=cold)
    home.params = replace(P, **ends)
    assert heats(home.at(240.0, True, False, hall=last))


@waiting
def test_a_time_already_run_is_kept_when_the_setting_changes(way: Way) -> None:
    home = Home(TEN)
    home.at(0.0, hall=zone(way, 1.0))
    assert not heats(home.at(400.0, hall=zone(way, 1.0)))
    home.params = replace(P, lasts_s=300.0)
    assert heats(home.at(410.0, hall=zone(way, 1.0)))


@both_ways
def test_a_zone_vt_no_longer_counts_leaves_the_call_and_the_house(way: Way) -> None:
    cold = zone(way, 1.0)
    decision = burning(hall=cold, bath=cold).at(240.0, True, False, bath=cold)
    assert heats(decision)
    assert set(decision.zones) == {"bath"}
    assert set(decision.state.members) == {"bath"}
    assert over(burning(hall=cold).at(240.0, True, False, bath=zone(way, HALF[way])))


# -- the heat --------------------------------------------------------------------------------------

NOW, HEAT_SINCE = 1000.0, 900.0


def in_call(heating: bool, heat_since: float | None = HEAT_SINCE, **members: bool) -> HouseState:
    """A call whose boiler has run, with these zones in it (True: a caller)."""
    return HouseState(
        heating=heating,
        heat_since=heat_since if heating else None,
        on=True,
        ran=True,
        members=members or {"hall": True},
    )


def heat_with(
    state: HouseState, boiler_on: object, off_taken: object = True, **zones: ZoneCall
) -> bool:
    decision = Home(state=state).at(NOW, boiler_on, off_taken, **zones)
    if heats(decision):
        kept = state.heat_since is not None
        assert decision.state.heat_since == (state.heat_since if kept else NOW)
        assert (decision.state.heating, decision.state.on) == (True, True)
    else:
        assert (decision.state.heating, decision.state.heat_since) == (False, None)
    return heats(decision)


FROM_BEFORE = ("opening", HEAT_SINCE)
FROM_LATER = ("opening", HEAT_SINCE + 1.0)


@both_ways
@pytest.mark.parametrize(
    ("heating", "boilers", "given"),
    [
        (True, (True,), {"open", "pause", "gap", FROM_BEFORE}),
        (False, (True,), {"open", "pause", "gap"}),
        (True, (False, None), {"open", FROM_BEFORE}),
        (False, (False, None), {"open", FROM_BEFORE, FROM_LATER}),
    ],
    ids=[
        "the burn stands",
        "the boiler runs, no heat stands",
        "heat stands, the boiler is not on yet",
        "nothing stands",
    ],
)
def test_heat_by_the_boilers_state(
    way: Way, heating: bool, boilers: tuple[bool | None, ...], given: set[object]
) -> None:
    """The zone that holds the call, its valve in every state: what gives heat, and what does not.
    The boiler's state not known is as good as off."""
    every = ["open", "pause", "gap", "rest", "shut", "held", "unknown", FROM_BEFORE, FROM_LATER]
    for boiler_on in boilers:
        for valve in every:
            kind, since = valve if isinstance(valve, tuple) else (valve, None)
            hall = zone(way, 1.0, kind, since)
            expected = valve in given
            assert heat_with(in_call(heating), boiler_on, hall=hall) is expected, (boiler_on, valve)


@both_ways
@pytest.mark.parametrize("off_taken", [False, None, 1, "yes"], ids=repr)
@pytest.mark.parametrize("boiler_on", [False, None])
def test_a_new_heat_waits_until_vt_has_taken_the_no_heat(
    way: Way, off_taken: object, boiler_on: object
) -> None:
    """So VT counts its delay from the beginning. Anything but a clear yes is no."""
    hall = zone(way, 1.0)
    assert not heat_with(in_call(False), boiler_on, off_taken, hall=hall)
    assert heat_with(in_call(False), boiler_on, True, hall=hall)
    assert heat_with(in_call(True), boiler_on, off_taken, hall=hall)  # it stands already
    assert heat_with(in_call(False), True, off_taken, hall=hall)  # the boiler runs: the water
    home = Home()
    begun = home.at(0.0, False, off_taken, hall=hall)
    assert (begun.outcome, begun.reason) == (Outcome.IDLE, HouseReason.NOT_OPEN)
    assert begun.zones["hall"].member == "caller"
    assert heats(home.at(1.0, False, True, hall=hall))


@both_ways
def test_a_heat_that_stands_without_its_beginning_is_no_error(way: Way) -> None:
    """After an evaluation that could not judge: only a valve open long enough goes on."""
    state = in_call(True, None)
    for boiler_on in (True, False, None):
        assert heat_with(state, boiler_on, hall=zone(way, 1.0))
        assert not heat_with(state, boiler_on, hall=zone(way, 1.0, "opening", since=1.0))


@both_ways
def test_a_heat_vt_was_not_told_does_not_date_the_next_one(way: Way) -> None:
    """The last answer never reached VT, but its beginning is still kept. The next heat goes by its
    own: a valve opened after the old one does not end it at once."""
    kept = replace(in_call(True), heating=False)
    hall = zone(way, 1.0, "opening", since=HEAT_SINCE + 50.0)
    home = Home(state=kept)
    begun = home.at(NOW, False, True, hall=hall)
    assert (heats(begun), begun.state.heat_since) == (True, NOW)
    assert heats(home.at(NOW + 5.0, False, False, hall=hall))


@both_ways
@pytest.mark.parametrize("wrong", ["on", 1, 0, "off", []], ids=repr)
def test_a_wrong_state_of_the_boiler_is_an_unknown_one(way: Way, wrong: object) -> None:
    for valve in VALVES:
        hall = zone(way, 1.0, valve, since=HEAT_SINCE)
        for heating in (True, False):
            unknown = heat_with(in_call(heating), None, hall=hall)
            assert heat_with(in_call(heating), wrong, hall=hall) is unknown, valve


ROOMS: dict[str, tuple[ZoneCall, bool]] = {
    "warm": (temp(-1.0), True),
    "warm, by per cent": (pct(0.0), True),
    "a small part": (temp(0.06), True),
    "silent": (temp(1.0, **SILENT), True),
    "no way chosen": (zone(None, 1.0), True),
    "no percentage": (pct(None, has_percent=False), True),
    "its actuator outlasts its pause": (temp(-1.0, "pause"), True),
    "its report missing for a moment": (temp(-1.0, "gap"), True),
    "open since before the burn": (temp(-1.0, "opening", since=HEAT_SINCE), True),
    "just opened": (temp(-1.0, "opening", since=HEAT_SINCE + 1.0), False),
    "may not call alone": (temp(-1.0, settings=not_alone()), False),
    "cold, may not call alone": (temp(1.0, settings=not_alone()), False),
    "held open": (temp(-1.0, "held"), False),
    "shut": (temp(-1.0, "shut"), False),
    "in its pause": (temp(-1.0, "rest"), False),
    "not known": (temp(-1.0, "unknown"), False),
}


@pytest.mark.parametrize("room", list(ROOMS))
def test_which_rooms_valve_carries_the_burn_through_a_floors_pause(room: str) -> None:
    """By temperature: the floor called and rests; the burn goes on through another room's open
    valve, but none begins through it, and none is held through it before the boiler runs."""
    another, carries = ROOMS[room]
    floor = temp(1.0, "rest")
    decision = Home(state=in_call(True, floor=True)).at(NOW, True, floor=floor, room=another)
    assert heats(decision) is carries
    assert decision.reason is (HouseReason.LASTING if carries else HouseReason.RESTING)
    assert decision.state.on is True
    assert decision.zones["room"].member is None
    for state, boiler_on in ((False, True), (False, False), (False, None), (True, False)):
        began = in_call(state, floor=True)
        assert not heat_with(began, boiler_on, floor=floor, room=another), (state, boiler_on)
    if room != "just opened":
        assert not heat_with(in_call(True, floor=True), None, floor=floor, room=another)


@pytest.mark.parametrize("room", list(ROOMS))
def test_no_rooms_valve_carries_the_burn_through_the_pause_of_a_floor_by_power(room: str) -> None:
    """Its pause ends the call: no other room's open valve keeps the boiler on for it."""
    home = Home(state=replace(in_call(True, floor=True), sum_on=True))
    decision = home.at(NOW, True, floor=pct(1.0, "rest"), room=ROOMS[room][0])
    assert (over(decision), decision.reason) == (True, HouseReason.NOT_OPEN)


@both_ways
def test_a_room_in_the_call_that_may_call_alone_carries_the_burn(way: Way) -> None:
    """By temperature a little short is enough; by power it holds the call by its own watts."""
    given = {"floor": zone(way, 1.0, "rest"), "room": zone(way, 0.06 if way is A else EDGE[B])}
    state = replace(in_call(True, floor=True, room=False), sum_on=way is B)
    assert heat_with(state, True, **given)
    barred = zone(way, 0.06 if way is A else EDGE[B], settings=not_alone(Keep.NEVER))
    assert not heat_with(state, True, floor=given["floor"], room=barred)


@both_ways
def test_no_other_room_carries_the_burn_of_zones_that_may_not_call_alone(way: Way) -> None:
    def floor(valve: str) -> ZoneCall:
        return zone(way, 1.0, valve, settings=not_alone(Keep.WHILE_COLD))

    state = in_call(True, floor=False)
    decision = Home(state=state).at(NOW, True, floor=floor("rest"), room=temp(-1.0))
    if way is A:
        assert (decision.outcome, decision.reason) == (Outcome.IDLE, HouseReason.RESTING)
        assert (decision.state.on, decision.zones["floor"].holds) == (True, True)
    else:
        assert over(decision)
    assert heat_with(state, True, floor=floor("open"), room=temp(-1.0))
    assert heat_with(state, True, floor=floor("pause"), room=temp(-1.0))


@both_ways
def test_a_valve_that_has_just_opened_does_not_take_over(way: Way) -> None:
    """The last open valve shuts while another has only begun to open: no heat at once; the call
    goes on, and the other heats once it has been open long enough, or anew once VT has stopped the
    boiler."""
    cold, shut = zone(way, 1.0), zone(way, 1.0, "shut")
    fresh = zone(way, 1.0, "opening", since=240.0)
    home = burning(hall=cold, study=shut)
    assert heats(home.at(240.0, True, False, hall=cold, study=fresh))
    decision = home.at(250.0, True, False, hall=shut, study=fresh)
    assert (decision.outcome, decision.reason) == (Outcome.IDLE, HouseReason.NOT_OPEN)
    assert (decision.state.on, decision.state.heat_since) == (True, None)
    stopped = Home(state=home.state)
    assert not heats(home.at(260.0, True, True, hall=shut, study=fresh))
    assert heats(home.at(420.0, True, True, hall=shut, study=zone(way, 1.0, since=240.0)))
    assert not heats(stopped.at(260.0, False, False, hall=shut, study=fresh))
    assert heats(stopped.at(270.0, False, True, hall=shut, study=fresh))
    assert stopped.state.heat_since == 270.0


def test_a_call_goes_on_through_a_relays_pause_and_heats_in_its_next_on_phase() -> None:
    """By temperature: the call stands through the pause, the boiler does not burn."""
    home = burning(floor=temp(1.0))
    resting = temp(1.0, "rest")
    for now, boiler_on in ((540.0, True), (600.0, False), (1790.0, False)):
        decision = home.at(now, boiler_on, True, floor=resting)
        assert (decision.outcome, decision.reason) == (Outcome.IDLE, HouseReason.RESTING)
        assert decision.zones["floor"].member == "caller"
    less = temp(EDGE[A], "opening", since=1800.0)
    decision = home.at(1800.0, False, True, floor=less)
    assert (decision.outcome, decision.reason) == (Outcome.HEAT, HouseReason.LASTING)
    assert filled(decision) == pytest.approx(EDGE[A] / LIMIT[A])
    assert heats(home.at(1980.0, True, False, floor=temp(EDGE[A], since=1800.0)))
    assert home.at(2400.0, True, False, floor=resting).state.on is True
    assert over(home.at(4400.0, False, True, floor=done(A)))


# -- why, and what each zone does ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("reason", "zones"),
    [
        (HouseReason.ALONE, {"hall": temp(0.2), "bath": temp(0.1)}),
        (HouseReason.TOGETHER, {"hall": temp(0.1), "bath": temp(0.1)}),
        (HouseReason.TOGETHER, {"hall": temp(1.0, settings=not_alone()), "bath": temp(0.1)}),
        # the zone at its limit is shut: the others start
        (HouseReason.TOGETHER, {"hall": temp(1.0, "shut"), "bath": temp(0.1), "den": temp(0.1)}),
        (HouseReason.NOTHING, {"hall": temp(-1.0), "bath": pct(0.0)}),
        (HouseReason.BELOW_LIMIT, {"hall": temp(-1.0), "bath": pct(0.004)}),
        (HouseReason.NOTHING, {"hall": temp(1.0, "shut", blocked=Block.ZONE_OFF)}),
        (HouseReason.BELOW_LIMIT, {"hall": temp(0.1), "bath": temp(-1.0)}),
        (HouseReason.NOT_ALONE, {"hall": temp(1.0, "shut", settings=not_alone())}),
        (HouseReason.NOT_ALONE, {"hall": temp(1.0, settings=not_alone())}),
        (HouseReason.NOT_ALONE, {"hall": pct(1.0, settings=not_alone())}),
        (HouseReason.NOT_ALONE, {"hall": pct(1.0, settings=not_alone()), "bath": temp(0.1)}),
        (HouseReason.BELOW_LIMIT, {"hall": pct(0.1, settings=not_alone()), "bath": temp(-1.0)}),
        (HouseReason.NOT_OPEN, {"hall": temp(1.0, "shut"), "bath": temp(-1.0)}),
        (HouseReason.NOT_OPEN, {"hall": temp(1.0, "held")}),
        (HouseReason.NOT_OPEN, {"hall": temp(0.1), "bath": temp(0.1, "rest")}),
        # by power the open ones ask for too little: the shut one's watts do not count
        (HouseReason.BELOW_LIMIT, {"hall": pct(0.1), "bath": pct(1.0, "rest")}),
        (HouseReason.BELOW_LIMIT, {"hall": pct(0.1), "bath": pct(1.0, "shut")}),
        (HouseReason.NOT_ALONE, {"hall": pct(1.0, settings=not_alone()), "bath": pct(1.0, "rest")}),
        (HouseReason.NOT_OPEN, {"hall": pct(0.1, "rest"), "bath": pct(1.0, "rest")}),
        (HouseReason.NOT_OPEN, {"hall": pct(0.1), "bath": temp(1.0, "rest")}),
        (HouseReason.OPENING_UNKNOWN, {"hall": pct(0.1), "bath": pct(1.0, "unknown")}),
        (HouseReason.OPENING_UNKNOWN, {"hall": temp(1.0, "unknown")}),
        (HouseReason.OPENING_UNKNOWN, {"hall": temp(0.1, "shut"), "bath": temp(0.1, "unknown")}),
        (HouseReason.NOT_OPEN, {"hall": temp(1.0, "shut"), "bath": temp(-1.0, "unknown")}),
        (HouseReason.NO_ZONE_DATA, {}),
        (HouseReason.NO_ZONE_DATA, {"hall": zone(None, 1.0)}),
        (HouseReason.NO_ZONE_DATA, {"hall": pct(None, has_percent=False)}),
        (HouseReason.NO_ZONE_DATA, {"hall": temp(None)}),
        (HouseReason.NO_ZONE_DATA, {"hall": temp(None), "bath": temp(1.0, **SILENT)}),
        (HouseReason.NO_ZONE_DATA, {"hall": pct(None, blocked=Block.NO_DATA)}),
        (HouseReason.ALL_SILENT, {"hall": temp(1.0, **SILENT), "bath": pct(1.0, **SILENT)}),
        (HouseReason.ALL_SILENT, {"hall": temp(1.0, **SILENT, blocked=Block.STALE)}),
        (
            HouseReason.ALL_SILENT,
            {"hall": temp(1.0, **SILENT), "bath": temp(1.0, "shut", blocked=Block.ZONE_OFF)},
        ),
    ],
)
def test_every_reason_before_a_call(reason: HouseReason, zones: dict[str, ZoneCall]) -> None:
    decision = once(**zones)
    assert decision.reason is reason
    heat = reason in (HouseReason.ALONE, HouseReason.TOGETHER)
    assert heats(decision) is heat
    assert over(decision) is not heat


@pytest.mark.parametrize(
    ("reason", "boiler_on", "zones"),
    [
        (HouseReason.LASTING, True, {"hall": temp(0.1)}),
        (HouseReason.LASTING, True, {"hall": temp(1.0, "pause")}),
        (HouseReason.ALONE, True, {"hall": temp(1.0)}),
        (HouseReason.RESTING, True, {"hall": temp(1.0, "rest")}),
        (HouseReason.RESTING, False, {"hall": temp(1.0, "pause")}),
        (HouseReason.NOT_OPEN, True, {"hall": temp(1.0, "shut")}),
        (HouseReason.NOT_OPEN, True, {"hall": temp(1.0, "held")}),
        (HouseReason.NOT_OPEN, True, {"hall": temp(1.0, "shut"), "bath": temp(1.0, "rest")}),
        # one rests, but the other's valve has opened and only needs its time
        (
            HouseReason.NOT_OPEN,
            True,
            {"hall": temp(1.0, "rest"), "bath": temp(1.0, "opening", since=NOW)},
        ),
        (HouseReason.OPENING_UNKNOWN, True, {"hall": temp(1.0, "unknown")}),
        (HouseReason.OPENING_UNKNOWN, False, {"hall": temp(1.0, "gap")}),
    ],
)
def test_every_reason_in_a_call(
    reason: HouseReason, boiler_on: bool, zones: dict[str, ZoneCall]
) -> None:
    decision = Home(state=in_call(True)).at(NOW, boiler_on, False, **zones)
    assert decision.reason is reason
    assert decision.state.on is True
    assert heats(decision) is (reason in (HouseReason.LASTING, HouseReason.ALONE))


@pytest.mark.parametrize(
    ("role", "call"),
    [
        (Role.QUIET, temp(1.0, "shut", blocked=Block.ZONE_OFF)),
        (Role.QUIET, pct(1.0, "shut", blocked=Block.WINDOW_OPEN)),
        (Role.QUIET, zone(None, 1.0, "shut", blocked=Block.COOLING)),
        (Role.NO_WAY, zone(None, 1.0)),
        (Role.NO_WAY, zone(None, 1.0, **SILENT)),
        (Role.UNSURE, temp(1.0, **SILENT)),
        (Role.UNSURE, temp(1.0, **SILENT, blocked=Block.STALE)),
        (Role.UNSURE, pct(1.0, **SILENT)),
        (Role.UNREADABLE, temp(None)),
        (Role.UNREADABLE, temp(None, blocked=Block.NO_DATA)),
        (Role.UNREADABLE, pct(None, blocked=Block.NO_DATA)),
        (Role.UNREADABLE, pct(None, blocked=Block.STALE)),
        (Role.NO_PERCENT, pct(None, has_percent=False)),
        (Role.HELD_OPEN, temp(1.0, "held")),
        (Role.HELD_OPEN, pct(0.0, "held")),
        (Role.CALLS, temp(0.2)),
        (Role.CALLS, pct(0.15, "opening", since=0.0)),
        (Role.CALLS, temp(0.2, "gap")),
        (Role.ADDS, temp(0.1)),
        (Role.ADDS, pct(1.0, settings=not_alone())),
        (Role.WARM, temp(0.049)),
        (Role.WARM, temp(-3.0, "shut")),
        (Role.QUIET, pct(0.0)),
        (Role.QUIET, pct(0.0, "unknown")),
        (Role.ADDS, pct(0.004)),
        (Role.ADDS, pct(0.1, settings={"own": 120.0})),
        (Role.CALLS, pct(0.12, settings={"own": 120.0})),
        (Role.CLOSED, pct(0.12, "shut", settings={"own": 120.0})),
        (Role.NO_POWER, watts(0.6, None, settings={"own": 600.0})),
        (Role.OPENING_UNKNOWN, temp(1.0, "unknown")),
        (Role.CLOSED, temp(1.0, "shut")),
        (Role.CLOSED, pct(1.0, "rest")),
    ],
)
def test_every_role_outside_a_call(role: Role, call: ZoneCall) -> None:
    share = once(hall=call).zones["hall"]
    assert share.role is role
    if role in (Role.NO_WAY, Role.UNSURE, Role.UNREADABLE, Role.NO_PERCENT):
        assert (share.value, share.part, share.holds) == (None, 0.0, False)
    if call.settings.way is B:
        never = call.power_w is None or call.settings.may_call is False
        assert (share.own_limit is None) is never
    else:
        assert (share.own_limit is None) is (call.settings.way is None)


@pytest.mark.parametrize("call", [temp(1.0, "shut"), pct(1.0, "shut")], ids=["A", "B"])
def test_a_shut_zone_whose_heads_are_switched_off_says_so(call: ZoneCall) -> None:
    decision = once(hall=replace(call, heads_off=True))
    assert decision.zones["hall"].role is Role.HEAD_OFF
    assert (decision.outcome, decision.reason) == (Outcome.IDLE, HouseReason.NOT_OPEN)
    for other in (False, None, 1, "off"):  # negative: only True says it
        odd = replace(call, heads_off=other)  # type: ignore[arg-type]
        assert once(hall=odd).zones["hall"].role is Role.CLOSED


@pytest.mark.parametrize(
    "call",
    [
        temp(1.0),
        pct(1.0),
        temp(1.0, "unknown"),
        temp(-1.0, "shut"),
        pct(0.0, "shut"),
        temp(1.0, "held"),
        temp(1.0, "shut", blocked=Block.ZONE_OFF),
        temp(1.0, **SILENT),
        zone(None, 1.0, "shut"),
        pct(None, has_percent=False),
        watts(0.6, None, "shut"),
    ],
)
def test_switched_off_heads_are_named_only_where_a_zone_needs_heat_behind_a_shut_valve(
    call: ZoneCall,
) -> None:
    assert once(hall=replace(call, heads_off=True)) == once(hall=call)


@pytest.mark.parametrize("bath", [temp(1.0), temp(0.1, "shut"), pct(0.3)], ids=["A", "shut", "B"])
def test_switched_off_heads_change_a_role_and_never_the_decision(bath: ZoneCall) -> None:
    plain = once(hall=temp(1.0, "shut"), bath=bath)
    off = once(hall=replace(temp(1.0, "shut"), heads_off=True), bath=bath)
    assert off.zones["hall"].role is Role.HEAD_OFF
    hall = replace(off.zones["hall"], role=Role.CLOSED)
    assert replace(off, zones={**off.zones, "hall": hall}) == plain


def test_a_zone_by_power_whose_heads_go_off_in_the_call_says_so() -> None:
    home = burning(P, T, hall=asks(350.0), study=asks(350.0))
    off = replace(asks(350.0, "shut"), heads_off=True)
    share = home.at(240.0, True, False, hall=off, study=asks(350.0)).zones["hall"]
    assert (share.member, share.holds, share.role) == ("caller", False, Role.HEAD_OFF)


@pytest.mark.parametrize("value", [1.0, 0.05, -0.05], ids=["cold", "small", "warm"])
def test_a_zone_by_temperature_whose_heads_go_off_in_the_call_says_so(value: float) -> None:
    """Switched off while the boiler runs for it: the boiler stops as for a shut valve, the zone
    keeps its place in the call, and only the words name the heads."""
    plain = burning(hall=temp(1.0)).at(240.0, True, False, hall=temp(value, "shut"))
    home = burning(hall=temp(1.0))
    off = home.at(240.0, True, False, hall=replace(temp(value, "shut"), heads_off=True))
    share = off.zones["hall"]
    assert (share.member, share.holds, share.role) == ("caller", True, Role.HEAD_OFF)
    assert (off.outcome, off.reason) == (Outcome.IDLE, HouseReason.NOT_OPEN)
    assert replace(off, zones={"hall": replace(share, role=Role.CALLS)}) == plain
    on = home.at(300.0, hall=temp(value))  # on again: the call goes on
    assert (on.outcome, on.zones["hall"].role) == (Outcome.HEAT, Role.CALLS)


@pytest.mark.parametrize("value", [1.0, 0.05, -0.05], ids=["cold", "small", "warm"])
def test_a_zone_by_temperature_whose_opening_gets_lost_in_the_call_says_so(value: float) -> None:
    """Its head or its valve is unavailable while the boiler runs for it: through a short gap the
    zone calls on; then the boiler stops, and the zone says what the house says."""
    home = burning(hall=temp(1.0))
    gap = home.at(240.0, True, False, hall=temp(value, "gap"))
    assert (gap.outcome, gap.zones["hall"].role) == (Outcome.HEAT, Role.CALLS)
    lost = home.at(300.0, True, False, hall=temp(value, "unknown"))
    share = lost.zones["hall"]
    assert (share.member, share.holds, share.role) == ("caller", True, Role.OPENING_UNKNOWN)
    assert (lost.outcome, lost.reason) == (Outcome.IDLE, HouseReason.OPENING_UNKNOWN)
    back = home.at(360.0, hall=temp(value))
    assert (back.outcome, back.zones["hall"].role) == (Outcome.HEAT, Role.CALLS)


def test_heads_that_go_off_in_a_call_another_zone_keeps_are_named_and_the_boiler_runs_on() -> None:
    zones = {"hall": temp(1.0), "bath": temp(0.15)}
    plain = burning(**zones).at(240.0, True, False, hall=temp(1.0), bath=temp(0.15, "shut"))
    off = burning(**zones).at(
        240.0, True, False, hall=temp(1.0), bath=replace(temp(0.15, "shut"), heads_off=True)
    )
    assert heats(off)
    assert (off.zones["bath"].member, off.zones["bath"].role) == ("joined", Role.HEAD_OFF)
    bath = replace(off.zones["bath"], role=plain.zones["bath"].role)
    assert replace(off, zones={**off.zones, "bath": bath}) == plain


@pytest.mark.parametrize("valve", ["open", "unknown"])
def test_in_the_call_the_heads_are_named_only_behind_a_shut_valve(valve: str) -> None:
    home, other = burning(hall=temp(1.0)), burning(hall=temp(1.0))
    off = home.at(240.0, True, False, hall=replace(temp(1.0, valve), heads_off=True))
    assert off == other.at(240.0, True, False, hall=temp(1.0, valve))


def test_a_zone_in_the_call_has_its_role_in_it_though_it_is_warm() -> None:
    """A zone just above its setpoint is still heated in the call."""
    last = temp(-0.05)
    state = in_call(True, hall=True, bath=False)
    zones = Home(state=state).at(NOW, True, hall=last, bath=last, den=last).zones
    assert [zones[name].role for name in ("hall", "bath")] == [Role.CALLS, Role.ADDS]
    assert zones["den"].role is Role.WARM
    assert [zones[name].value for name in ("hall", "bath", "den")] == [None, None, None]


def test_a_zone_by_power_in_the_call_has_its_role_in_it_while_it_asks_for_little() -> None:
    home = burning(hall=pct(0.15), bath=pct(0.01))
    zones = home.at(240.0, True, False, hall=pct(0.09), bath=pct(0.01), den=pct(0.0)).zones
    assert [share.role for share in zones.values()] == [Role.CALLS, Role.ADDS, Role.QUIET]
    assert [share.member for share in zones.values()] == ["caller", "joined", None]


def test_the_blocks_that_leave_a_zone_unreadable() -> None:
    assert {Block.NO_DATA, Block.STALE} <= set(UNREADABLE)
    assert not {Block.ZONE_OFF, Block.WINDOW_OPEN, Block.COOLING} & set(UNREADABLE)


def test_a_zone_without_a_chosen_way_has_no_say() -> None:
    """1 K short, asking for all of its heat, its valve open: no part, no start, no place in a
    call; its open valve still carries another's burn. Either way chosen, it starts the boiler."""
    unset = zone(None, 1.0, shortage_k=1.0)
    alone = once(hall=unset)
    assert over(alone)
    assert alone.reason is HouseReason.NO_ZONE_DATA
    share = alone.zones["hall"]
    assert (share.role, share.value, share.part) == (Role.NO_WAY, None, 0.0)
    assert (share.own_limit, share.member) == (None, None)
    beside = once(hall=unset, bath=temp(0.1))
    assert (beside.shortage_fill, heats(beside)) == (pytest.approx(0.5), False)
    in_it = burning(bath=temp(1.0)).at(240.0, True, False, hall=unset, bath=temp(1.0))
    assert in_it.zones["hall"].member is None
    for way in Way:
        chosen = replace(unset, settings=ZoneSettings(way=way))
        assert heats(once(hall=chosen)), way


# -- properties ------------------------------------------------------------------------------------


def random_zone(rng: random.Random) -> ZoneCall:
    way = rng.choice([A, B, None])
    value = rng.choice([-1.0, -0.05, 0.03, 0.06, 0.1, 0.2, 1.0])
    settings = {
        "may_call": rng.random() < 0.6,
        "keep": rng.choice(list(Keep)),
        "own": rng.choice([None, None, 0.1, 0.5, 1.0]),
    }
    if way is B:
        settings["own"] = rng.choice([None, None, 100.0, 500.0, 5000.0])
    kind = rng.choice(["open", "open", *VALVES])
    since = NOW - rng.choice([0.0, 50.0, 100.0, 101.0]) if kind == "opening" else None
    changes: dict[str, Any] = {}
    odd = rng.random()
    if odd < 0.08:
        changes = dict(SILENT)
    elif odd < 0.14:
        kind, changes = "shut", {"blocked": rng.choice([Block.ZONE_OFF, Block.WINDOW_OPEN])}
    elif odd < 0.2 and not {"counts", "resting"} & VALVES[kind].keys():
        changes = {"gone": True}
    return zone(
        way,
        max(value, 0.0) if way is not A else value,
        kind,
        since,
        weight=rng.choice([0.5, 1.0, 2.0]),
        settings=settings,
        **changes,
    )


def random_home(rng: random.Random) -> dict[str, ZoneCall]:
    """One to four zones; now and then one by per cent has no power."""
    names = ["hall", "bath", "den", "attic"][: rng.randint(1, 4)]
    zones = {name: random_zone(rng) for name in names}
    return {
        name: replace(call, power_w=None) if rng.random() < 0.15 else call
        for name, call in zones.items()
    }


RANDOM_THRESHOLDS = (THRESHOLD_W, THRESHOLD_W, 2 * THRESHOLD_W, 1500.0, 0.0, None)


def most_it_can_fill(call: ZoneCall, threshold_w: float | None, own_on: bool) -> float:
    """By power: the zone's watts over VT's threshold, at least 1 from its own watts on (less the
    hysteresis where it has reached them, ``own_on``), and nothing without its power. By
    temperature this says nothing."""
    settings, asks = call.settings, call.result.demand
    if settings.way is not B or asks is None:
        return math.inf
    power = call.power_w
    if power is None:
        return 0.0
    share = asks * power / threshold_w if threshold_w else 0.0
    own = settings.own if settings.may_call else None
    less = P.hysteresis_w if own_on else 0.0
    at_own = own is not None and asks > 0.0 and asks * power >= min(own, power) - less - 1e-3
    return max(share, 1.0) if at_own else share


def part_of(decision: Decision, zones: dict[str, ZoneCall], way: Way) -> float:
    return math.fsum(s.part for n, s in decision.zones.items() if zones[n].settings.way is way)


def random_state(rng: random.Random, zones: dict[str, ZoneCall]) -> HouseState:
    """No call, or one with some of the zones in it. By power the sum may have been at the threshold
    in it, and a caller with watts written in at them."""
    members = {name: rng.random() < 0.5 for name in zones if rng.random() < 0.7}
    if not members or rng.random() < 0.2:
        return HouseState()
    by_power = [name for name in members if zones[name].settings.way is B]
    own = [n for n in by_power if members[n] and zones[n].settings.own and zones[n].power_w]
    return replace(
        in_call(rng.random() < 0.6, **members),
        ran=rng.random() < 0.8,
        sum_on=bool(by_power) and rng.random() < 0.5,
        own_on=frozenset(name for name in own if rng.random() < 0.7),
    )


def test_no_heat_without_a_valve_that_may_take_it_and_each_way_has_its_own_sum() -> None:
    """Over random homes: heat only through a valve in its run of a zone that may take it, at the
    start only through one reported open that holds the call; by temperature the parts add up to
    the fill, and by power the watts are the counting zones', in a call too. By power no zone fills
    more than its watts give it, and one that cannot be counted nothing; one that does not count, a
    relay in its pause too, holds nothing; where neither the sum nor a zone's own watts hold the
    call, none holds it, is said to call or has the burn carried by another's valve."""
    rng = random.Random(20261228)
    seen = {"heat": 0, "carried": 0, "taken back": 0, "ended": 0, "begun": 0, "no power": 0}
    seen |= {"by the sum": 0, "by its own watts": 0, "heated along": 0, "resting in the call": 0}
    for _ in range(25000):
        zones = random_home(rng)
        state = random_state(rng, zones)
        threshold_w = rng.choice(RANDOM_THRESHOLDS)
        boiler_on, off_taken = rng.choice([True, False, None]), rng.random() < 0.7
        decision = Home(state=state, threshold_w=threshold_w).at(NOW, boiler_on, off_taken, **zones)
        label = (state, threshold_w, boiler_on, off_taken, zones, decision)
        shares = decision.zones
        assert set(shares) == set(zones), label
        assert isinstance(decision.state.own_on, frozenset), label
        by_temperature = [n for n, c in zones.items() if c.settings.way is A]
        if not by_temperature:
            assert decision.shortage_fill is None, label
        else:
            total = part_of(decision, zones, A)
            assert decision.shortage_fill in (None, pytest.approx(total)), label
            assert total == 0.0 or decision.shortage_fill is not None, label
        by_power = {n: c for n, c in zones.items() if c.settings.way is B}
        if not by_power:
            assert decision.asked_w is None, label
        else:
            asked = math.fsum(
                c.result.demand * c.power_w
                for c in by_power.values()
                if c.result.counts
                and not c.result.unsure
                and c.power_w is not None
                and c.result.demand is not None
                and not c.result.blocked
            )
            assert decision.asked_w == pytest.approx(asked), label
        ends = [decision.end_w, *(share.end_w for share in shares.values())]
        power_holds = any(end_w is not None for end_w in ends)
        for name, share in shares.items():
            facts = zones[name].result
            assert share.part >= 0.0, label
            most = most_it_can_fill(zones[name], threshold_w, name in state.own_on)
            assert share.part <= most + 1e-9, label
            if share.role is Role.NO_POWER:
                assert (share.part, most) == (0.0, 0.0), label
                assert share.member is None or not facts.counts, label
                seen["no power"] += 1
            if name in by_power and not facts.counts:
                assert (share.holds, share.end_w) == (False, None), label
                assert share.role not in (Role.CALLS, Role.ADDS), label
                seen["resting in the call"] += facts.resting and share.member is not None
            if share.member and name in by_power and not power_holds:
                assert not share.holds, label
                assert share.role is not Role.CALLS, label
                seen["heated along"] += 1
            assert share.part == 0.0 or (facts.counts and share.value is not None), label
            assert not share.holds or share.member is not None, label
            assert not (share.member and (facts.unsure or facts.gone or facts.blocked)), label
            if share.member == "caller":
                assert zones[name].settings.may_call, label
        members = {name: share.member == "caller" for name, share in shares.items() if share.member}
        assert dict(decision.state.members) == members, label
        assert decision.state.on is any(share.holds for share in shares.values()), label
        assert decision.state.on or not power_holds, label
        seen["by the sum"] += ends[0] is not None
        seen["by its own watts"] += power_holds and ends[0] is None
        if decision.state.on and not state.on:
            sums_ = (part_of(decision, zones, A), part_of(decision, zones, B))
            assert max(sums_) >= 1.0 - 1e-6, label
            seen["begun"] += 1
        seen["taken back"] += state.on and not state.ran and not decision.state.on
        seen["ended"] += state.on and state.ran and not decision.state.on
        if not heats(decision):
            continue
        holders = [zones[name].result for name, share in shares.items() if share.holds]
        assert decision.state.on, label
        if boiler_on is not True:
            assert any(facts.open_now for facts in holders), label
            assert state.heating or off_taken, label
        elif not state.heating:
            assert any(facts.open for facts in holders), label
        else:
            may = {name for name, call in zones.items() if call.settings.may_call}
            filled = {name for name, call in by_power.items() if call.result.counts and power_holds}
            held_along = may & members.keys() - (by_power.keys() - filled)
            valves = [*holders, *(zones[name].result for name in may if held_along)]
            assert any(facts.counts for facts in valves), label
            seen["carried"] += not any(facts.counts for facts in holders)
        seen["heat"] += 1
    assert min(seen.values()) > 100, seen


class Rule:
    """The rule of the two ways worked out a second time, in plain watts, from the text alone: who
    is in the call, who holds it, and where it ends by power. By temperature it waits for nothing
    here (``lasts_s`` 0). What it takes from the core: a zone's own limit by temperature and the
    least shortage that counts (``test_params.py`` holds them against the rule)."""

    def __init__(self, params: HouseParams) -> None:
        self.params = params
        self.on = self.ran = self.at_threshold = False
        self.callers: dict[str, bool] = {}
        self.at_its_watts: set[str] = set()

    @staticmethod
    def _held_back(asked: dict[str, float], barred: set[str]) -> float:
        """The sum, the largest of it, where barred, no more than all the others."""
        total = math.fsum(asked.values())
        largest = max(asked, key=asked.__getitem__, default="")
        others = total - asked.get(largest, 0.0)
        return min(total, 2.0 * others) if largest in barred else total

    def at(self, zones: dict[str, ZoneCall], boiler_on: bool | None, given_w: float | None) -> None:
        params, threshold = self.params, given_w or math.inf  # 0 is off
        says = {
            n: c
            for n, c in zones.items()
            if not c.result.unsure and c.result.blocked in (None, *UNREADABLE)
        }
        read = {n: c.result.shortage_k for n, c in says.items() if c.settings.way is A}
        read |= {n: c.result.demand for n, c in says.items() if c.settings.way is B}
        value = {n: v for n, v in read.items() if v is not None}
        least = least_shortage(params)
        due = {n for n, v in value.items() if v >= (least if n in self._by(says, A) else 1e-9)}
        run = {n for n, c in zones.items() if c.result.counts}
        may = {n for n, c in zones.items() if c.settings.may_call}
        barred, never = zones.keys() - may, self._never(zones)

        # by temperature: the parts of the zones' own limits
        limit = {
            n: own_limit(params, zones[n].settings, zones[n].weight) for n in self._by(says, A)
        }
        part = {n: value[n] / limit[n] for n in limit if n in due & run}
        full = {n for n in limit if n in due and value[n] >= limit[n] - 1e-6}
        short = self._held_back(part, barred) >= 1.0 - 1e-6 and self._open(zones, part)

        # by power: the watts asked for; for a start and for the end only those of the open valves
        power = {n: zones[n].power_w or 0.0 for n in self._by(says, B)}
        asked = {n: value[n] * power[n] for n in power if n in due}
        opened = {n: w for n, w in asked.items() if n in run}
        end_w = threshold - params.hysteresis_w if self.at_threshold else threshold
        own = {
            n: min(zones[n].settings.own, power[n])
            for n in asked
            if n in may and zones[n].settings.own and power[n]
        }
        ends = {n: w - params.hysteresis_w * (n in self.at_its_watts) for n, w in own.items()}
        full |= {n for n in asked if asked[n] >= min(own.get(n, math.inf), threshold) - 1e-3}
        kept = {n for n in own if n in opened and asked[n] >= ends[n] - 1e-3}
        enough = self._reaches(self._held_back(opened, barred), end_w)
        makers = {n for n, w in opened.items() if w and given_w} | kept
        asks = bool(enough or kept) and self._open(zones, makers)
        # one that may not call alone counts whole only with its place in the call, "while cold"
        capped = barred & (never | (zones.keys() - self.callers.keys()))
        self.at_threshold = self._reaches(self._held_back(opened, capped), end_w)
        self.at_its_watts = kept

        # the call
        starts, before = short or asks, dict(self.callers)
        if self.on:
            self.ran = self.ran or boiler_on is not False
            self.on = self.ran or starts
        elif starts:
            self.on, self.ran, before = True, boiler_on is not False, {}
        over = {n for n in limit if n in value and -value[n] >= params.end_k - 1e-6}
        over |= {n for n in power if n not in due}
        over |= {n for n in zones if n not in value or zones[n].result.gone}
        members = {
            n: n in may and (caller or n in full)
            for n, caller in before.items()
            if self.on and n in zones and n not in over
        }
        # a zone by power is as good as outside for the others while power does not hold the call
        along = set() if self.at_threshold or self.at_its_watts else set(power)
        if self.on and (starts or any(members[n] for n in (members.keys() & run) - along)):
            late = (due & run) - over - members.keys()
            members |= {n: n in may and n in full for n in late}

        # who holds it
        self.at_its_watts &= members.keys()
        along = set() if self.at_threshold or self.at_its_watts else set(power)
        self.holders = set()
        for n in members.keys() - along:
            beside = bool((members.keys() & run) - along - {n})
            if n in power:
                cold = self.at_threshold and n not in never
                holds = n in opened and (n in may or beside or cold)
            else:
                holds = n in may or beside or (n in full and n not in never)
            if holds:
                self.holders.add(n)
        self.on = bool(self.holders)
        self.callers = members if self.on else {}
        if not self.on:
            self.ran = self.at_threshold = False
            self.at_its_watts = set()
        self.asked_w = math.fsum(opened.values())
        self.end_w = max(threshold - params.hysteresis_w, 0.0) if self.at_threshold else None
        self.ends = {n: max(own[n] - params.hysteresis_w, 0.0) for n in self.at_its_watts}

    @staticmethod
    def _by(zones: dict[str, ZoneCall], way: Way) -> set[str]:
        return {n for n, c in zones.items() if c.settings.way is way}

    @staticmethod
    def _never(zones: dict[str, ZoneCall]) -> set[str]:
        return {n for n, c in zones.items() if c.settings.keep is Keep.NEVER}

    @staticmethod
    def _open(zones: dict[str, ZoneCall], names: Iterable[str]) -> bool:
        return any(zones[n].result.open_now for n in names)

    @staticmethod
    def _reaches(total: float, level: float) -> bool:
        return total > 0.0 and total >= level - 1e-3


@dataclasses.dataclass
class Wanderer:
    """A zone over time: its request or its shortage goes up and down by a little, its valve opens,
    pauses and shuts, and now and then it falls silent, is switched off or is done."""

    rng: random.Random
    way: Way | None
    value: float
    settings: dict[str, Any]
    weight: float
    power_w: float | None
    valve: str = "open"
    changes: dict[str, Any] = dataclasses.field(default_factory=dict)

    @classmethod
    def any(cls, rng: random.Random) -> Wanderer:
        way = rng.choice([A, B, B, B, None])
        settings = {
            "may_call": rng.random() < 0.6,
            "keep": rng.choice(list(Keep)),
            "own": rng.choice([None, None, 0.3 if way is A else rng.choice([40.0, 100.0, 5000.0])]),
        }
        power_w = rng.choice([None, 300.0, 1000.0, 1000.0, 2000.0])
        weight = rng.choice([0.5, 1.0, 2.0])
        return cls(rng, way, rng.uniform(0.0, 0.4), settings, weight, power_w)

    def step(self) -> ZoneCall:
        rng = self.rng
        self.value += rng.uniform(-0.05, 0.05)
        low, high = (-0.3, 0.3) if self.way is A else (0.0, 0.4)
        self.value = round(min(max(self.value, low), high), 3)
        if rng.random() < 0.25:
            self.valve = rng.choice([*["open"] * 6, *["rest"] * 3, *VALVES])
        if rng.random() < 0.1:
            odd: list[dict[str, Any]] = [*[{}] * 8, SILENT, {"blocked": Block.ZONE_OFF}]
            self.changes = rng.choice([*odd, {"demand": None, "shortage_k": None}, {"gone": True}])
        changes = {} if self.changes.get("gone") and self.valve != "shut" else self.changes
        call = zone(
            self.way, self.value, self.valve, weight=self.weight, settings=self.settings, **changes
        )
        return replace(call, weight=self.weight, power_w=self.power_w)


@pytest.mark.parametrize("seed", range(4))
def test_random_mixed_homes_decide_as_the_rule_worked_out_a_second_time(seed: int) -> None:
    """Homes over an hour, their requests wandering about VT's threshold and its end: the call, who
    is in it, who holds it, the watts and the ends are those of ``Rule`` at every step."""
    rng = random.Random(seed)
    seen = dict.fromkeys(
        (
            "by the hysteresis",
            "by its own watts",
            "by both",
            "one in its pause",
            "not held",
            "ended",
        ),
        0,
    )
    for _ in range(250):
        params = replace(P, hysteresis_w=rng.choice([0.0, 50.0, 50.0, 200.0, 5000.0]))
        threshold_w: float | None = rng.choice([150.0, T, T, T, 1500.0, 0.0, None])
        wanderers = {n: Wanderer.any(rng) for n in ("hall", "bath", "den")[: rng.randint(1, 3)]}
        home, rule, heating = Home(params), Rule(params), False
        for index in range(60):
            if rng.random() < 0.02:
                threshold_w = rng.choice([150.0, T, 1500.0, 0.0, None])
            home.threshold_w = threshold_w
            zones = {name: wanderer.step() for name, wanderer in wanderers.items()}
            boiler_on = rng.choice([heating, heating, heating, True, False, None])
            before = home.state
            decision = home.at(60.0 * index, boiler_on, not heating, **zones)
            heating = heats(decision)
            rule.at(zones, boiler_on, threshold_w)
            label = (seed, index, params, threshold_w, before, zones, decision)
            shares = decision.zones
            assert decision.state.on is rule.on, label
            assert dict(decision.state.members) == rule.callers, label
            assert {n for n, share in shares.items() if share.holds} == rule.holders, label
            assert (decision.asked_w or 0.0) == pytest.approx(rule.asked_w), label
            assert decision.end_w == pytest.approx(rule.end_w), label
            ends = {n: share.end_w for n, share in shares.items() if share.end_w is not None}
            assert ends == pytest.approx(rule.ends), label
            by_power = [n for n in shares if zones[n].settings.way is B]
            of_sum, of_own = rule.end_w is not None, bool(rule.ends)
            seen["by the hysteresis"] += of_sum and rule.asked_w < (threshold_w or 0.0)
            seen["by its own watts"] += of_own and not of_sum
            seen["by both"] += of_own and of_sum
            seen["one in its pause"] += (of_sum or of_own) and any(
                shares[n].member and zones[n].result.resting and not zones[n].result.counts
                for n in by_power
            )
            seen["not held"] += any(shares[n].member for n in by_power) and not (of_sum or of_own)
            seen["ended"] += before.ran and not rule.on
    assert min(seen.values()) > 50, seen


def test_by_temperature_nothing_of_vts_threshold_or_of_a_power_is_looked_at() -> None:
    """Random homes with no zone by per cent: the same decision to the last digit, whatever VT's
    threshold, the hysteresis and the zones' powers are, right or wrong."""
    rng = random.Random(29)
    heat = 0
    for _ in range(3000):
        zones = {
            name: call for name, call in random_home(rng).items() if call.settings.way is not B
        }
        state = random_state(rng, zones)
        boiler_on, off_taken = rng.choice([True, False, None]), rng.random() < 0.7
        expected = Home(state=state, threshold_w=None).at(NOW, boiler_on, off_taken, **zones)
        for threshold_w in (rng.choice([T, 0.0, 1e-3, 1e9]), rng.choice(NO_THRESHOLD)):
            other: dict[str, ZoneCall] = {
                name: replace(call, power_w=rng.choice([20.0, 1e7, *NO_POWER]))  # type: ignore[arg-type]
                for name, call in zones.items()
            }
            params = with_hysteresis(rng.choice([0.0, 50.0, 5000.0]))
            home = Home(params, state, threshold_w)
            assert home.at(NOW, boiler_on, off_taken, **other) == expected, (state, zones)
        heat += heats(expected)
    assert heat > 200


@both_ways
def test_a_clock_gone_back_ends_nothing_and_begins_the_waiting_anew(way: Way) -> None:
    home = Home()
    cold = zone(way, 1.0)
    home.at(5000.0, hall=cold)
    assert heats(home.at(5180.0, True, False, hall=cold))
    decision = home.at(100.0, True, False, hall=cold)
    assert heats(decision)
    assert decision.zones["hall"].member == "caller"
    assert decision.state.heat_since == 100.0
    home = Home(TEN)
    home.at(5000.0, hall=cold)
    home.at(5300.0, hall=zone(way, 1.0, "shut"))
    if way is B:
        assert heats(home.at(100.0, hall=cold))  # by power nothing waits
        return
    for now in (100.0, 500.0, 699.0):
        assert not heats(home.at(now, hall=cold)), now
    assert heats(home.at(700.0, hall=cold))


# -- wrong input -----------------------------------------------------------------------------------


WRONG_WEIGHTS = [
    *[0, 0.0, -1.0, 0.49, 2.01, math.nan, math.inf, -math.inf, 10**400],
    *[True, "2", None, [2.0]],
]


@pytest.mark.parametrize("weight", WRONG_WEIGHTS, ids=repr)
def test_a_wrong_weight_is_1(weight: object) -> None:
    at = once(hall=temp(0.2, weight=weight))
    assert heats(at)
    assert (at.zones["hall"].weight, at.shortage_fill) == (1.0, pytest.approx(1.0))
    assert not heats(once(hall=temp(0.19, weight=weight)))


@pytest.mark.parametrize("weight", [0.5, 2.0, *WRONG_WEIGHTS], ids=repr)
def test_by_per_cent_a_weight_right_or_wrong_changes_nothing(weight: Any) -> None:
    for value, starts in ((0.15, True), (0.149, False)):
        decision = once(hall=replace(pct(value), weight=weight))
        assert filled(decision) == pytest.approx(value / 0.15)
        assert heats(decision) is starts


@pytest.mark.parametrize("way", [None, "heat", "", 1, True, [], {}], ids=repr)
def test_a_wrong_way_is_none_chosen(way: object) -> None:
    decision = once(hall=zone(way, 1.0, shortage_k=5.0))
    assert over(decision)
    assert decision.zones["hall"].role is Role.NO_WAY


WRONG_OWN = [
    *[pytest.param(A, v, id=f"temperature {v!r}") for v in (-0.1, 2.5)],
    *[pytest.param(B, v, id=f"power {v!r}") for v in (-100.0, 0.0, 0.9, 2e7)],
    *[pytest.param(w, v, id=f"{w.value} {v!r}") for w in (A, B) for v in (math.nan, math.inf)],
    *[pytest.param(w, v, id=f"{w.value} {v!r}") for w in (A, B) for v in (True, "100", [])],
]


@pytest.mark.parametrize(("way", "own"), WRONG_OWN)
def test_a_wrong_limit_written_in_is_as_none(way: Way, own: object) -> None:
    limit = LIMIT[way] if way is A else THRESHOLD_W
    share = once(hall=zone(way, LIMIT[way], settings={"own": own})).zones["hall"]
    assert (share.own_limit, share.role) == (pytest.approx(limit), Role.CALLS)
    under = once(hall=zone(way, 0.7 * LIMIT[way], settings={"own": own}))
    assert (filled(under), heats(under)) == (pytest.approx(0.7), False)  # held to nobody's part


@both_ways
@pytest.mark.parametrize("may_call", [None, 0, "no", "", []], ids=repr)
def test_only_a_clear_no_keeps_a_zone_from_calling_alone(way: Way, may_call: object) -> None:
    assert heats(once(hall=zone(way, LIMIT[way], settings={"may_call": may_call})))
    assert not heats(once(hall=zone(way, LIMIT[way], settings={"may_call": False})))


@both_ways
@pytest.mark.parametrize("keep", [None, 1, "x", [], False], ids=repr)
def test_only_a_clear_never_lets_a_cold_zone_go(way: Way, keep: object) -> None:
    """Nothing usable said of a zone that may not call alone: it is heated on while it is cold, as
    it is by default."""

    def left_alone(said: object) -> Decision:
        cellar = zone(way, 1.0, settings={"may_call": False, "keep": said})
        home = burning(hall=zone(way, 1.0), cellar=cellar)
        return home.at(240.0, True, False, hall=done(way), cellar=cellar)

    assert heats(left_alone(keep))
    assert over(left_alone(Keep.NEVER))


@pytest.mark.parametrize("has_percent", [None, 1, 0, "no", []], ids=repr)
def test_only_a_clear_no_takes_a_request_away(has_percent: object) -> None:
    """The request is there and usable: a zone by per cent calls by it."""
    assert heats(once(hall=pct(0.15, has_percent=has_percent)))
    assert not heats(once(hall=pct(0.15, has_percent=False)))


@pytest.mark.parametrize("now", [math.nan, math.inf, -math.inf, "0", None, True, False, 10**400])
def test_no_usable_clock_gives_no_answer_and_clears_the_state(now: Any) -> None:
    decision = Home(state=in_call(True)).at(now, True, False, hall=temp(1.0))
    assert (decision.outcome, decision.reason) == (Outcome.DEFER, HouseReason.NO_CLOCK)
    assert (decision.shortage_fill, decision.asked_w, decision.state) == (None, None, HouseState())
    assert decision.end_w is None
    assert not decision.zones


WRONG_PARAMS = [
    replace(P, **{name: value})
    for name, values in {
        "limit_k": (-0.01, 2.01),
        "end_k": (-0.01, 0.51),
        "hysteresis_w": (-0.1, 5000.1),
        "lasts_s": (-1.0, 3600.1),
    }.items()
    for value in (*values, math.nan, math.inf, None, True, "0.1", 10**400)
]


@pytest.mark.parametrize("params", WRONG_PARAMS, ids=str)
def test_wrong_parameters_give_no_answer_and_clear_the_state(params: HouseParams) -> None:
    decision = Home(params, in_call(True)).at(100.0, True, False, hall=temp(1.0))
    assert (decision.outcome, decision.reason) == (Outcome.DEFER, HouseReason.BAD_PARAMS)
    assert (decision.shortage_fill, decision.asked_w, decision.state) == (None, None, HouseState())
    assert decision.end_w is None
    assert not decision.zones


def test_after_an_evaluation_that_could_not_judge_the_next_one_answers_at_once() -> None:
    home = Home(state=in_call(True))
    home.at(math.nan, True, False, hall=temp(1.0))
    assert heats(home.at(100.0, False, True, hall=temp(1.0)))


def test_a_wrong_setting_of_the_flags_does_not_stop_the_decision() -> None:
    """A wrong one silences the flags and leaves every decision as it was."""
    wrong = CheckParams(rogue_share=math.nan, rogue_min_run_s=10**400, never_s=0.0)
    assert check_errors(wrong) != []
    for field in ("rogue_share", "rogue_min_run_s", "never_s"):
        assert not hasattr(P, field)
    assert heats(once(hall=temp(1.0)))
    asked = RogueState(run_s=200000.0, asked_s=200000.0, last=0.0, over_since=0.0)
    assert is_rogue(asked, 3600.0, CheckParams()) is True  # control
    assert is_rogue(asked, 3600.0, wrong) is False
    spent = NeverState(last=0.0, no_rule=True, no_rule_s=1e6, unopened=True, unopened_s=1e6)
    assert never_reasons(spent, CheckParams()) != ()  # control
    assert never_reasons(spent, wrong) == ()


def test_the_checks_come_in_the_contracts_order() -> None:
    """Everything wrong at once: the parameters first, then the clock, then the zones."""
    bad = replace(P, limit_k=5.0)
    assert Home(bad).at(math.nan, hall=temp(None)).reason is HouseReason.BAD_PARAMS
    assert Home().at(math.nan, hall=temp(None)).reason is HouseReason.NO_CLOCK
    assert Home().at(100.0, hall=temp(None)).reason is HouseReason.NO_ZONE_DATA


def test_the_input_and_the_state_are_never_changed_and_the_answer_is_the_same() -> None:
    zones = {"hall": temp(1.0), "bath": pct(0.1), "den": temp(None)}
    for state in (HouseState(), in_call(True), in_call(True, hall=True, bath=False)):
        given = HouseInput(dict(zones), True, False, THRESHOLD_W)
        before = (replace(state, members=dict(state.members)), dict(zones))
        first = decide(state, given, P, NOW)
        second = decide(state, given, P, NOW)
        assert first == second
        assert (state, given.zones) == before


# -- a relay's phases, through the zone's step -----------------------------------------------------
#
# Every zone here is far from its limit, so what differs is its emitter alone. VT follows at once
# (its delay is 0): the boiler runs while the last answer was "heat".

RELAY_ZONE = ZoneParams(opening_s=180.0)


@dataclasses.dataclass(frozen=True)
class RelayZone:
    """A zone on a relay: what VT reports of its emitter, its request and its cycle, over time."""

    on: Callable[[float], object]
    demand: Callable[[float], object]
    cycle_s: object


def relay_on(on_s: float, cycle_s: float, start_s: float = 0.0) -> Callable[[float], bool]:
    """On for the first ``on_s`` of each ``cycle_s`` from ``start_s``, off before it."""
    return lambda now: now >= start_s and (now - start_s) % cycle_s < on_s


def steady(demand: float) -> Callable[[float], object]:
    return lambda now: demand


Trace = list[tuple[float, Decision]]


def relay_house(way: Way, zones: Sequence[RelayZone], stop: float, step_s: float = 10.0) -> Trace:
    """The zones stepped and the house decided at each step from 0 to ``stop``."""
    names = [f"zone_{number}" for number in range(len(zones))]
    states = dict.fromkeys(names, ZoneState())
    home, last = Home(), False
    out: Trace = []
    for now in grid(stop, step_s):
        calls = {}
        for name, relay in zip(names, zones, strict=True):
            demand = relay.demand(now)
            given = ZoneInput(
                heating_allowed=True,
                window_open=False,
                fresh=True,
                demand=demand,  # type: ignore[arg-type]
                current=18.5,
                target=21.0,
                opening=relay.on(now),  # type: ignore[arg-type]
                cycle_s=relay.cycle_s,  # type: ignore[arg-type]
                wanted=wanted_of(demand, True, None),
                cooling=False,
                relay=True,
            )
            step = step_zone(states[name], given, RELAY_ZONE, now)
            states[name] = step.state
            calls[name] = ZoneCall(step, ZoneSettings(way=way), power_w=MIDDLE_W)
        decision = home.at(now, last, not last, **calls)
        last = decision.outcome is Outcome.HEAT
        out.append((now, decision))
    return out


def heat_at(trace: Trace) -> list[float]:
    return [now for now, decision in trace if heats(decision)]


@both_ways
@pytest.mark.parametrize("step_s", [10.0, 30.0])
def test_a_relay_at_80_percent_on_300_s_heats_without_a_break(way: Way, step_s: float) -> None:
    """It is off for 60 s of each 300 s, and its actuator outlasts that."""
    trace = relay_house(
        way, [RelayZone(relay_on(240.0, 300.0), steady(0.8), 300.0)], 3000.0, step_s
    )
    assert heat_at(trace) == grid(3000.0, step_s)
    assert {decision.zones["zone_0"].role for _, decision in trace} == {Role.CALLS}


@both_ways
@pytest.mark.parametrize("step_s", [10.0, 30.0])
def test_a_relay_at_30_percent_on_1800_s_heats_only_while_it_is_on(way: Way, step_s: float) -> None:
    """On for 540 s, off for 1260 s: the water has no way. By temperature the call itself goes on,
    by power each pause ends it and the next ON phase begins one."""
    trace = relay_house(
        way, [RelayZone(relay_on(540.0, 1800.0), steady(0.3), 1800.0)], 5400.0, step_s
    )
    on = [now for now in grid(5400.0, step_s) if now % 1800.0 < 540.0]
    assert heat_at(trace) == on
    called = [now for now, decision in trace if decision.state.on]
    assert called == (grid(5400.0, step_s) if way is A else on)
    pause = HouseReason.RESTING if way is A else HouseReason.NOT_OPEN
    assert {decision.reason for _, decision in trace} == {HouseReason.ALONE, pause}


@both_ways
def test_a_relay_at_half_on_300_s_is_never_open_long_enough_and_stops_in_every_pause(
    way: Way,
) -> None:
    trace = relay_house(way, [RelayZone(relay_on(150.0, 300.0), steady(0.5), 300.0)], 3000.0)
    assert heat_at(trace) == [now for now in grid(3000.0, 10.0) if now % 300.0 < 150.0]


@both_ways
def test_a_request_of_0_in_a_pause_ends_the_heat_at_once_and_the_call_two_minutes_later(
    way: Way,
) -> None:
    """By per cent the zone is over at once. The relay said to be on again is held open: nothing."""
    relay = RelayZone(relay_on(240.0, 300.0), lambda now: 0.8 if now < 270.0 else 0.0, 300.0)
    trace = relay_house(way, [relay], 700.0)
    assert heat_at(trace) == grid(260.0, 10.0)
    call = [now for now, decision in trace if decision.state.on]
    assert call == grid(380.0 if way is A else 260.0, 10.0)


@both_ways
@pytest.mark.parametrize("bad", [None, math.nan, "0.8", 45, -0.1, math.inf], ids=repr)
def test_an_unreadable_request_in_a_pause_breaks_nothing(way: Way, bad: object) -> None:
    relay = RelayZone(relay_on(240.0, 300.0), lambda now: bad if now == 260.0 else 0.8, 300.0)
    assert heat_at(relay_house(way, [relay], 450.0)) == grid(450.0, 10.0)


@both_ways
@pytest.mark.parametrize("cycle", [None, 0.0, math.nan, "300", 59.0, 60001.0], ids=repr)
def test_with_an_unusable_cycle_the_heat_follows_the_relay(way: Way, cycle: object) -> None:
    trace = relay_house(way, [RelayZone(relay_on(240.0, 300.0), steady(0.8), cycle)], 900.0)
    assert heat_at(trace) == [now for now in grid(900.0, 10.0) if now % 300.0 < 240.0]
    if way is A:
        assert all(decision.state.on for _, decision in trace)  # a minute shut ends no call
    else:  # …by power it does: such a relay never rests, so its watts hold nothing
        assert [now for now, decision in trace if decision.state.on] == heat_at(trace)


@both_ways
def test_a_relay_that_stays_off_ends_the_call_after_its_cycle(way: Way) -> None:
    """Last on at 530 s: it rests to 2330 s, and is done at 2460 s. By power the call is over with
    its ON phase."""
    trace = relay_house(way, [RelayZone(lambda now: now < 540.0, steady(0.3), 1800.0)], 2600.0)
    last = 2450.0 if way is A else 530.0
    assert [now for now, decision in trace if decision.state.on] == grid(last, 10.0)


@both_ways
def test_one_relay_carries_the_burn_through_the_others_pauses(way: Way) -> None:
    short = RelayZone(relay_on(240.0, 300.0), steady(0.8), 300.0)
    long = RelayZone(relay_on(540.0, 1800.0), steady(0.3), 1800.0)
    assert heat_at(relay_house(way, [short, long], 3600.0)) == grid(3600.0, 10.0)


@both_ways
def test_two_relays_out_of_step_both_count_all_along(way: Way) -> None:
    first = RelayZone(relay_on(240.0, 300.0), steady(0.8), 300.0)
    second = RelayZone(relay_on(240.0, 300.0, 150.0), steady(0.8), 300.0)
    trace = relay_house(way, [first, second], 2100.0, 30.0)
    assert heat_at(trace) == grid(2100.0, 30.0)
    decision = trace[-1][1]
    assert [share.role for share in decision.zones.values()] == [Role.CALLS, Role.CALLS]
    assert filled(decision) == pytest.approx(2 * (2.5 / 0.2 if way is A else 0.8 / 0.15))


@both_ways
@pytest.mark.parametrize("unknown", [None, "off", 1, 0], ids=repr)
def test_an_unknown_opening_in_a_pause_keeps_the_burn_and_the_call(
    way: Way, unknown: object
) -> None:
    relay = RelayZone(lambda now: unknown if now == 260.0 else now < 240.0, steady(0.8), 300.0)
    trace = relay_house(way, [relay], 300.0)
    assert heat_at(trace) == grid(300.0, 10.0)


# -- the heating held off --------------------------------------------------------------------------


def told(
    home: Home,
    now: float,
    held_off: object,
    boiler_on: object = False,
    off_taken: bool = True,
    **zones: ZoneCall,
) -> Decision:
    """An evaluation with what the runtime says of the hold."""
    given = HouseInput(
        zones,
        boiler_on,  # type: ignore[arg-type]
        off_taken,
        home.threshold_w,  # type: ignore[arg-type]
        held_off=held_off,  # type: ignore[arg-type]
    )
    decision = decide(home.state, given, home.params, now)
    home.state = decision.state
    return decision


def but_for_the_heat(decision: Decision) -> tuple[object, ...]:
    """All a decision says but its answer and reason."""
    return (
        replace(decision.state, heating=False, heat_since=None),
        dict(decision.zones),
        decision.shortage_fill,
        decision.asked_w,
        decision.end_w,
    )


@pytest.mark.parametrize(
    "zones",
    [
        {"hall": temp(0.2)},
        {"hall": temp(0.1), "bath": temp(0.1)},
        {"hall": pct(0.15)},
        {"hall": pct(0.075), "bath": pct(0.075)},
    ],
    ids=["alone", "together", "alone by power", "together by power"],
)
def test_a_start_held_off_gives_no_heat_and_keeps_the_call(zones: dict[str, ZoneCall]) -> None:
    plain = once(**zones)
    held = told(Home(), 0.0, True, **zones)
    assert heats(plain)
    assert (held.outcome, held.reason) == (Outcome.IDLE, HouseReason.HELD_OFF)
    assert (held.state.heating, held.state.heat_since, held.state.on) == (False, None, True)
    assert but_for_the_heat(held) == but_for_the_heat(plain)


@both_ways
def test_a_hold_in_a_burn_ends_the_heat_at_once(way: Way) -> None:
    home, other = burning(hall=zone(way, 1.0)), burning(hall=zone(way, 1.0))
    plain = other.at(300.0, True, False, hall=zone(way, 1.0))
    held = told(home, 300.0, True, True, False, hall=zone(way, 1.0))
    assert heats(plain)
    assert (held.outcome, held.reason) == (Outcome.IDLE, HouseReason.HELD_OFF)
    assert but_for_the_heat(held) == but_for_the_heat(plain)


@pytest.mark.parametrize(
    ("valve", "off_taken", "heat"),
    [("open", True, True), ("open", False, False), ("shut", True, False), ("rest", True, False)],
)
def test_when_the_hold_ends_the_heat_is_given_as_any_other(
    valve: str, off_taken: bool, heat: bool
) -> None:
    home = burning(hall=temp(1.0))
    told(home, 300.0, True, True, False, hall=temp(1.0))
    told(home, 330.0, True, False, True, hall=temp(1.0))
    after = told(home, 360.0, False, False, off_taken, hall=temp(1.0, valve))
    assert heats(after) is heat
    assert after.reason is not HouseReason.HELD_OFF


@both_ways
def test_after_a_long_hold_a_zone_past_its_start_but_not_at_its_end_is_heated_on(
    way: Way,
) -> None:
    home = burning(hall=zone(way, 1.0))
    held = told(home, 300.0, True, True, False, hall=zone(way, EDGE[way]))
    assert (held.outcome, held.reason) == (Outcome.IDLE, HouseReason.HELD_OFF)
    held = told(home, 9000.0, True, hall=zone(way, EDGE[way]))
    assert (held.state.on, held.zones["hall"].member) == (True, "caller")
    after = told(home, 9030.0, False, hall=zone(way, EDGE[way]))
    assert (after.outcome, after.reason) == (Outcome.HEAT, HouseReason.LASTING)


@both_ways
def test_a_burn_first_seen_together_with_the_hold_counts_as_run(way: Way) -> None:
    home = Home()
    assert heats(told(home, 0.0, False, hall=zone(way, 1.0)))
    assert told(home, 30.0, True, True, False, hall=zone(way, 1.0)).state.ran is True
    told(home, 60.0, True, False, True, hall=zone(way, EDGE[way]))
    assert heats(told(home, 90.0, False, hall=zone(way, EDGE[way])))


@both_ways
def test_a_call_that_has_not_run_is_taken_back_once_no_start_holds(way: Way) -> None:
    home = Home()
    assert told(home, 0.0, True, hall=zone(way, 1.0)).state.on is True
    assert over(told(home, 3600.0, True, hall=zone(way, 0.0)))


@pytest.mark.parametrize("ran", [True, False], ids=["the boiler has run", "it has not"])
@both_ways
def test_a_relay_that_cycles_under_a_hold_keeps_one_reason(way: Way, ran: bool) -> None:
    """Five minutes on, five off: "resting" or "not open" would come with every pause."""
    home = burning(floor=zone(way, 1.0)) if ran else Home()
    for index in range(8):
        valve = "rest" if index % 2 else "open"
        decision = told(home, 300.0 * (index + 1), True, floor=zone(way, 1.0, valve))
        assert (decision.outcome, decision.reason) == (Outcome.IDLE, HouseReason.HELD_OFF)


@pytest.mark.parametrize(
    ("reason", "zones"),
    [
        (HouseReason.BELOW_LIMIT, {"hall": temp(0.1)}),
        (HouseReason.BELOW_LIMIT, {"hall": pct(0.1), "bath": pct(0.1, "shut")}),
        (HouseReason.NOTHING, {"hall": temp(-1.0)}),
        (HouseReason.NO_ZONE_DATA, {}),
    ],
)
def test_where_the_zones_need_too_little_the_reason_stays_its_own(
    reason: HouseReason, zones: dict[str, ZoneCall]
) -> None:
    held = told(Home(), 0.0, True, **zones)
    assert (held.outcome, held.reason) == (Outcome.IDLE, reason)


@pytest.mark.parametrize("valve", ["shut", "rest", "unknown"])
@both_ways
def test_where_the_zones_need_enough_the_hold_is_named_before_the_valve(
    way: Way, valve: str
) -> None:
    """No valve would bring the heat, and the reason would flip with each relay's cycle."""
    plain = once(hall=zone(way, 1.0, valve))
    held = told(Home(), 0.0, True, hall=zone(way, 1.0, valve))
    assert plain.reason in (HouseReason.NOT_OPEN, HouseReason.OPENING_UNKNOWN)
    assert (held.outcome, held.reason) == (Outcome.IDLE, HouseReason.HELD_OFF)
    assert but_for_the_heat(held) == but_for_the_heat(plain)


def test_before_vt_has_taken_the_no_heat_the_hold_is_named_too() -> None:
    held = told(Home(), 0.0, True, False, False, hall=temp(1.0))
    assert (held.outcome, held.reason) == (Outcome.IDLE, HouseReason.HELD_OFF)


@pytest.mark.parametrize("wrong", [False, None, 1, 0, "on", "true", math.nan], ids=repr)
def test_only_an_exact_true_holds(wrong: object) -> None:
    decision = told(Home(), 0.0, wrong, hall=temp(1.0))
    assert (decision.outcome, decision.reason) == (Outcome.HEAT, HouseReason.ALONE)


@pytest.mark.parametrize(
    ("params", "now"),
    [(replace(P, hysteresis_w=-1.0), 0.0), (P, math.nan)],
    ids=["params", "clock"],
)
def test_a_hold_leaves_vts_thresholds_to_decide(params: HouseParams, now: float) -> None:
    decision = told(Home(params), now, True, hall=temp(1.0))
    assert decision.outcome is Outcome.DEFER
    assert decision.reason in (HouseReason.BAD_PARAMS, HouseReason.NO_CLOCK)
