"""The house's decision: the zones' parts of their own way's sum, the call from its start to its
end, and the heat, which is given only while the water has an open way.

Written from the rule, not from the code. There are two sums, never added: by temperature the
shortages as shares of the zones' limits (the home's is 0.2 K here), by power the watts the zones
ask for against VT's power threshold (150 W here, so a zone of 1000 W reaches it at 15 %). The
ends are 0.1 K above the setpoint and 5 %. Each limit is met and just missed, in both ways; the
part "by power, in watts" has thresholds of its own. A zone is given as its step reports it
(``valve`` names what its emitter does); the last part steps relays through ``step_zone``. Times
are in seconds.
"""

from __future__ import annotations

import dataclasses
import math
import random
from collections.abc import Callable, Sequence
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
P = HouseParams(limit_k=0.2, end_k=0.1, end_pct=0.05)
THRESHOLD_W = 150.0
MIDDLE_W = 1000.0
LIMIT = {A: 0.2, B: THRESHOLD_W / MIDDLE_W}
"""What a middle zone needs to call alone, by its way."""
HALF = {A: 0.1, B: 0.075}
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


def burning(params: HouseParams = P, **zones: ZoneCall) -> Home:
    """A home whose call has begun at 0 s with these zones and whose boiler runs from 180 s."""
    home = Home(params)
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
    }
    assert {role.value for role in Role} == {
        "no_way",
        "calls",
        "adds",
        "held_open",
        "closed",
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
    given = HouseInput({"hall": call})
    assert (given.boiler_on, given.off_taken, given.threshold_w) == (None, True, None)
    state = HouseState()
    assert (state.heating, state.on, state.ran, dict(state.members)) == (False, False, False, {})
    assert (state.heat_since, state.start_since) == (None, None)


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


@pytest.mark.parametrize(("end_pct", "least"), [(0.05, 0.07), (0.0, 0.02), (0.1, 0.12)])
def test_by_per_cent_a_request_counts_from_two_points_above_the_end(
    end_pct: float, least: float
) -> None:
    params = replace(P, end_pct=end_pct)
    under = once(params, hall=pct(least - 0.001))
    share = under.zones["hall"]
    assert (share.value, share.part, share.role) == (None, 0.0, Role.QUIET)
    assert under.reason is HouseReason.NOTHING
    at = once(params, hall=pct(least)).zones["hall"]
    assert (at.value, at.part) == (pytest.approx(least), pytest.approx(least / 0.15))
    assert at.role is Role.ADDS


def test_by_per_cent_a_zone_in_the_call_stays_under_the_least_request_that_counts() -> None:
    decision = burning(hall=pct(0.2)).at(240.0, True, False, hall=pct(0.06))
    assert (decision.outcome, decision.reason) == (Outcome.HEAT, HouseReason.LASTING)
    assert decision.zones["hall"].member == "caller"
    assert (decision.zones["hall"].value, filled(decision)) == (None, 0.0)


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
        ({"hall": watts(0.07, 10000.0)}, 700.0),
        ({"hall": watts(0.069, 10000.0)}, 0.0),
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
        "the least request, of 10 kW",
        "just under the least request, of 10 kW",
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
    if asked_w or zones["hall"].result.demand != 0.069:  # under the least request: not pinned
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
    pytest.param(700.0, 10000.0, None, id="the least request"),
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
    assert under.reason in (HouseReason.BELOW_LIMIT, HouseReason.NOTHING)
    assert under.asked_w in (pytest.approx(own - 1.0), 0.0)  # 0 under the least request


@pytest.mark.parametrize(
    ("asks", "beside", "starts"),
    [
        (200.0, 150.0, True),  # nothing held back: 200 W and 150 W make the 350 W
        (200.0, 160.0, True),
        (200.0, 149.0, False),
        (249.0, 100.0, False),
        (240.0, 110.0, True),
        (100.0, 250.0, True),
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
    counted = beside if beside >= 70.0 else 0.0
    assert decision.asked_w == pytest.approx(asks + counted)
    assert heats(decision) is starts


@pytest.mark.parametrize(("own", "least"), [(1.0, 70.0), (50.0, 70.0), (69.0, 70.0), (70.0, 70.0)])
def test_watts_written_in_under_the_least_request_act_from_the_least(
    own: float, least: float
) -> None:
    """7 % of the zone's power: the start and the end stay apart, whatever is stored."""
    given: dict[str, Any] = {"settings": {"own": own}}
    under = against(None, hall=watts((least - 1.0) / 1000.0, 1000.0, **given))
    assert over(under)
    assert under.zones["hall"].value is None
    assert heats(against(None, hall=watts(least / 1000.0, 1000.0, **given)))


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


def test_a_zone_that_called_from_its_own_watts_is_heated_to_its_end() -> None:
    """Its own watts are for the start alone: under them the caller keeps the call until 5 %."""
    for power_w, threshold_w, own in ((300.0, T, 90.0), (1000.0, None, 300.0), (2000.0, T, 200.0)):
        given: dict[str, Any] = {"settings": {"own": own}}
        value = own / power_w
        home = Home(threshold_w=threshold_w)
        assert heats(home.at(0.0, bath=watts(value, power_w, **given)))
        for now, later in ((180.0, value - 0.01), (240.0, 0.06), (300.0, 0.05)):
            decision = home.at(now, True, False, bath=watts(later, power_w, **given))
            assert (decision.outcome, decision.reason) == (Outcome.HEAT, HouseReason.LASTING)
            assert decision.zones["bath"].role is Role.CALLS, later
        assert over(home.at(360.0, True, False, bath=watts(0.049, power_w, **given)))


def test_a_zone_that_joined_under_its_own_watts_holds_the_call_and_calls_once_at_them() -> None:
    given: dict[str, Any] = {"settings": {"own": 90.0}}
    home = Home(threshold_w=T)
    hall = temp(0.2)
    home.at(0.0, hall=hall, bath=watts(0.1, 300.0, **given))
    left = home.at(180.0, True, False, hall=done(A), bath=watts(0.1, 300.0, **given))
    assert (heats(left), left.zones["bath"].member) == (True, "joined")
    assert left.zones["bath"].role is Role.ADDS
    at = home.at(240.0, True, False, hall=done(A), bath=watts(0.3, 300.0, **given))
    assert (at.zones["bath"].member, at.zones["bath"].role) == ("caller", Role.CALLS)


def cellar_left_alone(
    asks: float, power_w: object, keep: Keep, threshold_w: object = T, **settings: Any
) -> Decision:
    """A call of a room by temperature and a cellar by per cent that may not call alone; the room is
    done, the cellar asks for ``asks``."""
    given = {**not_alone(keep), **settings}
    home = Home(threshold_w=threshold_w)
    assert heats(home.at(0.0, hall=temp(0.2), cellar=watts(1.0, power_w, settings=given)))
    left = watts(asks, power_w, settings=given)
    return home.at(180.0, True, False, hall=done(A), cellar=left)


@pytest.mark.parametrize(
    ("power_w", "threshold_w", "cold_from"),
    [
        (1000.0, T, 0.35),
        (300.0, T, 1.0),
        (None, T, 1.0),
        (1000.0, None, 1.0),
        (1000.0, 0.0, 1.0),
    ],
    ids=["1000 W", "too small for the threshold", "no power", "no threshold", "threshold off"],
)
def test_while_still_cold_goes_by_vts_threshold_and_by_100_per_cent_at_most(
    power_w: float | None, threshold_w: float | None, cold_from: float
) -> None:
    kept = cellar_left_alone(cold_from, power_w, Keep.WHILE_COLD, threshold_w)
    share = kept.zones["cellar"]
    assert (heats(kept), share.member, share.holds) == (True, "joined", True)
    assert share.own_limit is None  # it never starts the boiler by itself
    assert share.part == 0.0  # it does not raise its part: there is no other
    assert over(cellar_left_alone(cold_from - 0.01, power_w, Keep.WHILE_COLD, threshold_w))
    assert over(cellar_left_alone(1.0, power_w, Keep.NEVER, threshold_w))


def test_watts_stored_for_a_zone_that_may_not_call_alone_are_ignored() -> None:
    barred = watts(1.0, 1000.0, settings={**not_alone(), "own": 200.0})
    alone = against(T, cellar=barred)
    assert over(alone)
    assert (alone.reason, alone.asked_w) == (HouseReason.NOT_ALONE, pytest.approx(1000.0))
    assert alone.zones["cellar"].own_limit is None
    assert over(cellar_left_alone(0.34, 1000.0, Keep.WHILE_COLD, own=200.0))
    assert heats(cellar_left_alone(0.35, 1000.0, Keep.WHILE_COLD, own=900.0))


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
    room just short of its limit: nothing starts. Where that room calls, it is heated too, to its
    own end; it says why it does not call."""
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
    for now, value in ((180.0, 1.0), (240.0, 0.05)):
        left = home.at(now, True, False, hall=watts(value, power_w), room=done(A))
        assert (heats(left), left.zones["hall"].holds) == (True, True), value
    assert over(home.at(300.0, True, False, hall=watts(0.049, power_w), room=done(A)))


@pytest.mark.parametrize(
    ("role", "call"),
    [
        (Role.HELD_OPEN, watts(1.0, None, "held")),
        (Role.NO_POWER, watts(1.0, None)),
        (Role.NO_POWER, watts(1.0, None, "opening", since=0.0)),
        (Role.NO_POWER, watts(1.0, None, "shut")),
        (Role.NO_POWER, watts(1.0, None, "unknown")),
        (Role.NO_POWER, watts(0.07, None)),
        (Role.NO_POWER, watts(1.0, None, settings=not_alone())),
        (Role.NO_POWER, watts(0.5, None, settings={"own": 600.0})),
        (Role.QUIET, watts(0.069, None)),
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


@pytest.mark.parametrize("lost", ["threshold", "power"])
def test_a_threshold_or_a_power_lost_in_a_call_ends_no_burn_but_a_start_not_yet_run(
    lost: str,
) -> None:
    after = watts(0.35, None if lost == "power" else 1000.0)
    for ran in (True, False):
        home = Home(threshold_w=T)
        assert heats(home.at(0.0, hall=watts(0.35, 1000.0)))
        home.threshold_w = None if lost == "threshold" else T
        decision = home.at(180.0, ran, False, hall=after)
        assert heats(decision) is ran
        if ran:
            assert decision.zones["hall"].role is Role.CALLS
            assert heats(
                home.at(240.0, True, False, hall=replace(after, result=result(demand=0.05)))
            )
        else:
            assert over(decision)  # taken back: no start holds any more
            assert decision.zones["hall"].role is Role.NO_POWER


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
    ("starter", "holder", "done_way"),
    [(temp(0.2), pct(0.08), A), (pct(0.15), temp(0.1), B)],
    ids=["temperature starts", "power starts"],
)
def test_the_call_is_held_by_the_other_ways_zone(
    starter: ZoneCall, holder: ZoneCall, done_way: Way
) -> None:
    home = burning(hall=starter, bath=holder)
    decision = home.at(240.0, True, False, hall=done(done_way), bath=holder)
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
    """The sum falling ends nothing: a zone by temperature is heated to 0.1 K above its setpoint,
    one by per cent down to a request of 5 %."""
    before, at = (-0.099, -0.1) if way is A else (0.05, 0.049)
    home = burning(hall=zone(way, LIMIT[way]))
    for now, value in ((240.0, HALF[way]), (300.0, 0.06), (360.0, before)):
        decision = home.at(now, True, False, hall=zone(way, value))
        assert (decision.outcome, decision.reason) == (Outcome.HEAT, HouseReason.LASTING), value
        assert decision.zones["hall"].member == "caller"
        assert decision.zones["hall"].role is Role.CALLS
    ended = home.at(420.0, True, False, hall=zone(way, at))
    assert over(ended)
    assert ended.reason is HouseReason.NOTHING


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
    assert later(hall=hall, bath=zone(way, 0.049)) is None  # under the least that counts
    assert later(hall=hall, bath=zone(way, 0.07)) == "joined"


@both_ways
@pytest.mark.parametrize(
    ("valve", "joins"),
    [("open", True), ("pause", True), ("gap", True), ("rest", False), ("shut", False)],
)
def test_a_caller_in_its_run_lets_a_later_zone_in_though_no_start_holds(
    way: Way, valve: str, joins: bool
) -> None:
    """The hall called and is nearly warm: the two do not fill the measure. It keeps its place in
    any case, in its relay's pause too."""
    home = burning(hall=zone(way, 1.0))
    decision = home.at(240.0, True, False, hall=zone(way, 0.06, valve), den=zone(way, 0.07))
    assert filled(decision) < 1.0
    assert decision.zones["hall"].member == "caller"
    assert decision.zones["den"].member == ("joined" if joins else None)


@both_ways
@pytest.mark.parametrize("valve", ["shut", "open"])
def test_a_caller_done_in_this_evaluation_lets_nobody_in(way: Way, valve: str) -> None:
    """The caller is done, its valve shut or still open, and a joined zone holds the call on: zones
    a little short do not hand one call on for ever."""
    hall, joined, late = zone(way, 1.0), zone(way, HALF[way]), zone(way, 0.07)
    ended = done(way) if valve == "shut" else zone(way, -0.1 if way is A else 0.049)
    home = burning(hall=hall, bath=joined)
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
    """ "Never" does not hold the call, at any weight; "while still cold" holds it at its own limit,
    in its own pause too, and not under it."""
    limit = LIMIT[way] / weight
    assert over(with_the_other_done(way, Keep.NEVER, 1.0, valve, weight))
    cold = with_the_other_done(way, Keep.WHILE_COLD, limit, valve, weight)
    share = cold.zones["cellar"]
    assert (cold.state.on, share.member, share.holds) == (True, "joined", True)
    assert heats(cold) is (valve == "open")
    assert over(with_the_other_done(way, Keep.WHILE_COLD, limit - 0.002, valve, weight))


@both_ways
@pytest.mark.parametrize("keep", list(Keep))
@pytest.mark.parametrize(
    ("valve", "holds"),
    [("open", True), ("opening", True), ("pause", True), ("gap", True), ("rest", False)],
)
def test_beside_another_open_valve_of_the_call_it_holds_it_too(
    way: Way, keep: Keep, valve: str, holds: bool
) -> None:
    """Under its own limit it holds the call exactly while the other's valve is in its run."""
    cellar = zone(way, HALF[way], settings=not_alone(keep))
    home = burning(hall=zone(way, 1.0), cellar=cellar)
    decision = home.at(240.0, True, False, hall=zone(way, 1.0, valve), cellar=cellar)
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
    home = burning(hall=zone(way, 1.0), bath=zone(way, HALF[way], weight=0.5))
    last = -0.099 if way is A else 0.05
    for now, value in ((240.0, HALF[way]), (300.0, 0.06), (360.0, last)):
        bath = zone(way, value, weight=0.5)
        decision = home.at(now, True, False, hall=done(way), bath=bath)
        assert (decision.outcome, decision.reason) == (Outcome.HEAT, HouseReason.LASTING), value
        assert decision.zones["bath"].role is Role.ADDS
    warm = zone(way, -0.1 if way is A else 0.049, weight=0.5)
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
    assert shut.state.on is True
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
    decision = home.at(200.0, False, False, hall=zone(way, LIMIT[way] - 0.01))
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


# -- a member whose settings change in the call ----------------------------------------------------


@pytest.mark.parametrize(
    ("before", "after", "member"),
    [
        (temp(1.0), pct(0.5), "caller"),
        (temp(1.0), pct(0.06), "caller"),
        (temp(1.0), pct(0.04), None),
        (temp(1.0), pct(0.5, has_percent=False), None),
        (temp(1.0), zone(None, 0.5, shortage_k=5.0), None),
        (pct(1.0), temp(0.0), "caller"),
        (pct(1.0), temp(-0.1), None),
    ],
    ids=[
        "asks",
        "asks a little",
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


@pytest.mark.parametrize(
    ("way", "change", "part"),
    [
        (A, "own", 0.5),
        (A, "size", 0.5),
        (A, "home", 0.5),
        (B, "size", 0.5),
        (B, "home", 0.5),
    ],
)
def test_a_limit_changed_in_a_call_is_in_force_at_once_and_ends_nothing(
    way: Way, change: str, part: float
) -> None:
    """Twice the limit by temperature: written in, by half the size or by the home's. By power half
    the power, or twice VT's threshold."""
    limit = LIMIT[way]
    before = after = zone(way, limit)
    params, threshold_w = P, THRESHOLD_W
    if change == "own":
        after = zone(way, limit, settings={"own": 2 * limit})
    elif change == "size":
        after = zone(way, limit, weight=0.5)
    else:
        params, threshold_w = replace(P, limit_k=0.4), 2 * THRESHOLD_W
    for ran in (True, False):
        home = burning(hall=before) if ran else Home()
        if not ran:
            home.at(0.0, hall=before)
        home.params, home.threshold_w = params, threshold_w
        decision = home.at(240.0, ran, False, hall=after)
        share = decision.zones["hall"]
        own = 2 * limit
        if way is B:
            own = THRESHOLD_W if change == "size" else 2 * THRESHOLD_W
        assert (share.own_limit, share.part) == (pytest.approx(own), pytest.approx(part))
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


@both_ways
def test_may_call_alone_switched_off_and_on_again_beside_another_zone(way: Way) -> None:
    half, little = zone(way, HALF[way]), zone(way, 0.06)
    home = burning(hall=zone(way, 1.0), bath=half)
    barred = zone(way, 1.0, settings=not_alone(Keep.NEVER))
    decision = home.at(240.0, True, False, hall=barred, bath=half)
    assert (decision.zones["hall"].member, decision.zones["hall"].holds) == ("joined", True)
    barred = zone(way, HALF[way], settings=not_alone(Keep.NEVER))
    late = zone(way, 0.07, settings={"own": 1.0 if way is A else 1000.0})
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
    [({"end_k": 0.3}, temp(1.0), temp(-0.2)), ({"end_pct": 0.02}, pct(1.0), pct(0.03))],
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


@both_ways
@pytest.mark.parametrize("room", list(ROOMS))
def test_which_rooms_valve_carries_the_burn_through_a_floors_pause(way: Way, room: str) -> None:
    """The floor called and rests; the burn goes on through another room's open valve, but none
    begins through it, and none is held through it before the boiler runs."""
    another, carries = ROOMS[room]
    floor = zone(way, 1.0, "rest")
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


@both_ways
def test_a_room_in_the_call_that_may_call_alone_carries_the_burn(way: Way) -> None:
    given = {"floor": zone(way, 1.0, "rest"), "room": zone(way, 0.06)}
    assert heat_with(in_call(True, floor=True, room=False), True, **given)
    barred = zone(way, 0.06, settings=not_alone(Keep.NEVER))
    assert not heat_with(
        in_call(True, floor=True, room=False), True, floor=given["floor"], room=barred
    )


@both_ways
def test_no_other_room_carries_the_burn_of_zones_that_may_not_call_alone(way: Way) -> None:
    def floor(valve: str) -> ZoneCall:
        return zone(way, 1.0, valve, settings=not_alone(Keep.WHILE_COLD))

    state = in_call(True, floor=False)
    decision = Home(state=state).at(NOW, True, floor=floor("rest"), room=temp(-1.0))
    assert (decision.outcome, decision.reason) == (Outcome.IDLE, HouseReason.RESTING)
    assert (decision.state.on, decision.zones["floor"].holds) == (True, True)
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


@both_ways
def test_a_call_goes_on_through_a_relays_pause_and_heats_in_its_next_on_phase(way: Way) -> None:
    home = burning(floor=zone(way, 1.0))
    resting = zone(way, 1.0, "rest")
    for now, boiler_on in ((540.0, True), (600.0, False), (1790.0, False)):
        decision = home.at(now, boiler_on, True, floor=resting)
        assert (decision.outcome, decision.reason) == (Outcome.IDLE, HouseReason.RESTING)
        assert decision.zones["floor"].member == "caller"
    half = zone(way, HALF[way], "opening", since=1800.0)
    decision = home.at(1800.0, False, True, floor=half)
    assert (decision.outcome, decision.reason) == (Outcome.HEAT, HouseReason.LASTING)
    assert filled(decision) == pytest.approx(0.5)
    assert heats(home.at(1980.0, True, False, floor=zone(way, HALF[way], since=1800.0)))
    assert home.at(2400.0, True, False, floor=resting).state.on is True
    assert over(home.at(4400.0, False, True, floor=done(way)))


# -- why, and what each zone does ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("reason", "zones"),
    [
        (HouseReason.ALONE, {"hall": temp(0.2), "bath": temp(0.1)}),
        (HouseReason.TOGETHER, {"hall": temp(0.1), "bath": temp(0.1)}),
        (HouseReason.TOGETHER, {"hall": temp(1.0, settings=not_alone()), "bath": temp(0.1)}),
        # the zone at its limit is shut: the others start
        (HouseReason.TOGETHER, {"hall": temp(1.0, "shut"), "bath": temp(0.1), "den": temp(0.1)}),
        (HouseReason.NOTHING, {"hall": temp(-1.0), "bath": pct(0.06)}),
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
        (Role.QUIET, pct(0.069)),
        (Role.QUIET, pct(0.0, "unknown")),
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


@both_ways
def test_a_zone_in_the_call_has_its_role_in_it_though_it_is_warm(way: Way) -> None:
    """A zone just above its setpoint, or asking for 6 %, is still heated in the call."""
    last = zone(way, -0.05 if way is A else 0.06)
    state = in_call(True, hall=True, bath=False)
    zones = Home(state=state).at(NOW, True, hall=last, bath=last, den=last).zones
    assert [zones[name].role for name in ("hall", "bath")] == [Role.CALLS, Role.ADDS]
    assert zones["den"].role is (Role.WARM if way is A else Role.QUIET)
    assert [zones[name].value for name in ("hall", "bath", "den")] == [None, None, None]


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
    elif odd < 0.2 and not VALVES[kind].get("counts"):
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


def most_it_can_fill(call: ZoneCall, threshold_w: float | None) -> float:
    """By power: the zone's watts over VT's threshold, at least 1 from its own watts on, and
    nothing without its power. By temperature this says nothing."""
    settings, asks = call.settings, call.result.demand
    if settings.way is not B or asks is None:
        return math.inf
    power = call.power_w
    if power is None:
        return 0.0
    share = asks * power / threshold_w if threshold_w else 0.0
    own = settings.own if settings.may_call else None
    at_own = own is not None and asks * power >= min(max(own, 0.07 * power), power) - 1e-3
    return max(share, 1.0) if at_own else share


def part_of(decision: Decision, zones: dict[str, ZoneCall], way: Way) -> float:
    return math.fsum(s.part for n, s in decision.zones.items() if zones[n].settings.way is way)


def random_state(rng: random.Random, names: Sequence[str]) -> HouseState:
    if rng.random() < 0.3:
        return HouseState()
    members = {name: rng.random() < 0.5 for name in names if rng.random() < 0.7}
    heating = rng.random() < 0.6
    return replace(in_call(heating, **members), ran=rng.random() < 0.8, members=members)


def test_no_heat_without_a_valve_that_may_take_it_and_each_way_has_its_own_sum() -> None:
    """Over random homes: heat only through a valve in its run of a zone that may take it, at the
    start only through one reported open that holds the call; by temperature the parts add up to
    the fill, and by power the watts are the counting zones'. By power no zone fills more than its
    watts give it, and one that cannot be counted nothing."""
    rng = random.Random(20261228)
    seen = {"heat": 0, "carried": 0, "taken back": 0, "ended": 0, "begun": 0, "no power": 0}
    for _ in range(20000):
        zones = random_home(rng)
        state = random_state(rng, list(zones))
        threshold_w = rng.choice(RANDOM_THRESHOLDS)
        boiler_on, off_taken = rng.choice([True, False, None]), rng.random() < 0.7
        decision = Home(state=state, threshold_w=threshold_w).at(NOW, boiler_on, off_taken, **zones)
        label = (state, threshold_w, boiler_on, off_taken, zones, decision)
        shares = decision.zones
        assert set(shares) == set(zones), label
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
            counting = {
                n: c.result.demand * c.power_w
                for n, c in by_power.items()
                if c.result.counts
                and not c.result.unsure
                and c.power_w is not None
                and c.result.demand is not None
                and not c.result.blocked
            }
            least = math.fsum(v for n, v in counting.items() if shares[n].value is not None)
            assert least - 1e-6 <= decision.asked_w <= math.fsum(counting.values()) + 1e-6, label
        for name, share in shares.items():
            facts = zones[name].result
            assert share.part >= 0.0, label
            most = most_it_can_fill(zones[name], threshold_w)
            assert share.part <= most + 1e-9, label
            if share.role is Role.NO_POWER:
                assert (share.part, share.member, most) == (0.0, None, 0.0), label
                seen["no power"] += 1
            assert share.part == 0.0 or (facts.counts and share.value is not None), label
            assert not share.holds or share.member is not None, label
            assert not (share.member and (facts.unsure or facts.gone or facts.blocked)), label
            if share.member == "caller":
                assert zones[name].settings.may_call, label
        members = {name: share.member == "caller" for name, share in shares.items() if share.member}
        assert dict(decision.state.members) == members, label
        assert decision.state.on is any(share.holds for share in shares.values()), label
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
            may = [call.result for call in zones.values() if call.settings.may_call]
            assert any(facts.counts for facts in [*holders, *may]), label
            seen["carried"] += not any(facts.counts for facts in holders)
        seen["heat"] += 1
    assert min(seen.values()) > 100, seen


def test_by_temperature_nothing_of_vts_threshold_or_of_a_power_is_looked_at() -> None:
    """Random homes with no zone by per cent: the same decision to the last digit, whatever VT's
    threshold and the zones' powers are, right or wrong."""
    rng = random.Random(29)
    heat = 0
    for _ in range(3000):
        zones = {
            name: call for name, call in random_home(rng).items() if call.settings.way is not B
        }
        state = random_state(rng, list(zones))
        boiler_on, off_taken = rng.choice([True, False, None]), rng.random() < 0.7
        expected = Home(state=state, threshold_w=None).at(NOW, boiler_on, off_taken, **zones)
        for threshold_w in (rng.choice([T, 0.0, 1e-3, 1e9]), rng.choice(NO_THRESHOLD)):
            other: dict[str, ZoneCall] = {
                name: replace(call, power_w=rng.choice([20.0, 1e7, *NO_POWER]))  # type: ignore[arg-type]
                for name, call in zones.items()
            }
            home = Home(state=state, threshold_w=threshold_w)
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
    assert not decision.zones


WRONG_PARAMS = [
    replace(P, **{name: value})
    for name, values in {
        "limit_k": (-0.01, 2.01),
        "end_k": (-0.01, 0.51),
        "lasts_s": (-1.0, 3600.1),
    }.items()
    for value in (*values, math.nan, math.inf, None, True, "0.1", 10**400)
]


@pytest.mark.parametrize("params", WRONG_PARAMS, ids=str)
def test_wrong_parameters_give_no_answer_and_clear_the_state(params: HouseParams) -> None:
    decision = Home(params, in_call(True)).at(100.0, True, False, hall=temp(1.0))
    assert (decision.outcome, decision.reason) == (Outcome.DEFER, HouseReason.BAD_PARAMS)
    assert (decision.shortage_fill, decision.asked_w, decision.state) == (None, None, HouseState())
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
    """On for 540 s, off for 1260 s: the water has no way, the call itself goes on."""
    trace = relay_house(
        way, [RelayZone(relay_on(540.0, 1800.0), steady(0.3), 1800.0)], 5400.0, step_s
    )
    assert heat_at(trace) == [now for now in grid(5400.0, step_s) if now % 1800.0 < 540.0]
    assert all(decision.state.on for _, decision in trace)
    assert {decision.reason for _, decision in trace} == {HouseReason.ALONE, HouseReason.RESTING}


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
    assert all(decision.state.on for _, decision in trace)  # a minute shut ends no call


@both_ways
def test_a_relay_that_stays_off_ends_the_call_two_minutes_after_its_cycle(way: Way) -> None:
    """Last on at 530 s: it rests to 2330 s, and is done at 2460 s."""
    trace = relay_house(way, [RelayZone(lambda now: now < 540.0, steady(0.3), 1800.0)], 2600.0)
    assert [now for now, decision in trace if decision.state.on] == grid(2450.0, 10.0)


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
