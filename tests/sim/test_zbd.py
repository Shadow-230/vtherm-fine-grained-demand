"""The adapter between the simulator and the plugin's core (plan-0.1 item D, §5.3, §6.4, §8.4).

The adapter must add nothing of its own: what it feeds the core, tick by tick, is what a direct
replay with ``step_zone``, ``call_of``, ``decide`` and the two flag observers would feed it, and
the results must be the same ones. A restart follows the core's own rules (no start-up gate: the
zones' first readings count open valves at once, plan G §4.7). While VT's state is not known
(``vt_known`` False: the plugin is blind, plan G §4.3, §7.1) the adapter answers ``None`` — VT's
thresholds decide — and steps the zones as unknown.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Sequence
from dataclasses import replace

import pytest

from custom_components.vtherm_zone_boiler_demand.core import never, rogue
from custom_components.vtherm_zone_boiler_demand.core.house import (
    Decision,
    HouseInput,
    HouseReason,
    HouseState,
    Outcome,
    ZoneCall,
    decide,
)
from custom_components.vtherm_zone_boiler_demand.core.never import NeverState
from custom_components.vtherm_zone_boiler_demand.core.params import (
    CheckParams,
    HouseParams,
    Way,
    ZoneParams,
    ZoneSettings,
)
from custom_components.vtherm_zone_boiler_demand.core.rogue import RogueState
from custom_components.vtherm_zone_boiler_demand.core.zone import (
    ZoneInput,
    ZoneState,
    step_zone,
)
from sim.model import Device, House
from sim.vt import ZoneView
from sim.zbd import Zbd, new_zbd, restart, zbd_step, zone_input

HouseMaker = Callable[..., House]
Views = Callable[..., ZoneView]
TICK_S = 30.0
A = ZoneSettings(way=Way.TEMPERATURE)
B = ZoneSettings(way=Way.PERCENT)
POWERS = (("a", 1000.0), ("b", 2000.0))
THRESHOLD_W = 350.0
"""VT's power threshold: the zone by per cent calls alone from 17.5 % of its 2000 W."""


def _house(house_factory: HouseMaker) -> House:
    base = house_factory(("a", "b"))
    return replace(base, zones=(base.zones[0], replace(base.zones[1], device=Device.SWITCH)))


def _zbd(
    house_factory: HouseMaker, threshold_w: float | None = THRESHOLD_W, b: ZoneSettings = B
) -> tuple[House, Zbd]:
    house = _house(house_factory)
    settings = {"a": A, "b": b}
    params = (ZoneParams(), HouseParams(), CheckParams())
    return house, new_zbd(house, *params, settings, threshold_w=threshold_w)


def _step(zbd: Zbd, views: Sequence[ZoneView], vt_known: bool, t: float) -> Decision | None:
    """A step with the boiler off, VT having taken every "no heat" the plugin gave."""
    off_taken = zbd.last is not None and zbd.last.outcome is Outcome.IDLE
    return zbd_step(zbd, views, vt_known, t, False, off_taken)


# --- zone_input -----------------------------------------------------------------------------------


def test_zone_input_maps_one_to_one(view_factory: Views):
    view = view_factory(
        demand=0.37,
        sensor_c=20.4,
        setpoint_c=21.5,
        opening=True,
        cycle_s=600.0,
        fresh=True,
    )
    assert zone_input(view, True) == ZoneInput(
        heating_allowed=True,
        window_open=False,
        fresh=True,
        demand=0.37,
        current=20.4,
        target=21.5,
        opening=True,
        cycle_s=600.0,
        wanted=True,
        cooling=False,
        relay=True,
    )


@pytest.mark.parametrize(("relay", "wanted"), [(True, True), (False, False)])
def test_a_request_under_one_per_cent_is_wanted_by_a_relay_only(
    view_factory: Views, relay: bool, wanted: bool
):
    assert zone_input(view_factory(demand=0.004), relay).wanted is wanted


@pytest.mark.parametrize("opening", [True, False, None])
def test_zone_input_keeps_the_openings_three_states(view_factory: Views, opening: bool | None):
    assert zone_input(view_factory(opening=opening), False).opening is opening


def test_zone_input_hands_over_missing_data_as_missing(view_factory: Views):
    given = zone_input(view_factory(fresh=False, demand=None, sensor_c=None), False)
    assert given.fresh is False
    assert given.demand is None
    assert given.wanted is None
    assert given.current is None


def test_zone_input_does_not_clean_wrong_values(view_factory: Views):
    """A NaN reaches the core as NaN: the core, not the adapter, judges it."""
    given = zone_input(view_factory(demand=math.nan, sensor_c=math.inf), False)
    assert math.isnan(given.demand)  # type: ignore[arg-type]
    assert given.current == math.inf


# --- new_zbd ---------------------------------------------------------------------------


def test_new_zbd_takes_the_settings_and_the_relays(house_factory: HouseMaker):
    _, zbd = _zbd(house_factory)
    assert zbd.settings == {"a": A, "b": B}
    assert zbd.relays == {"b"}
    assert set(zbd.zones) == set(zbd.rogue) == set(zbd.never) == {"a", "b"}
    assert zbd.zones["a"] == ZoneState()
    assert zbd.house == HouseState()
    assert zbd.last is None


def test_a_zone_not_named_has_nothing_set(house_factory: HouseMaker):
    house = _house(house_factory)
    zbd = new_zbd(house, ZoneParams(), HouseParams(), CheckParams(), {"a": A})
    assert zbd.settings["b"] == ZoneSettings()


# --- the replay ------------------------------------------------------------------------


def _views(view_factory: Views, rng: random.Random, k: int) -> list[ZoneView]:
    """Two zones, a demand and a temperature wandering at random, now and then stale, unknown or
    with an opening unknown."""
    views = []
    for name, power in POWERS:
        stale = k % 41 in (7, 8) and name == "a"
        views.append(
            view_factory(
                name=name,
                demand=None if k % 53 == 5 else rng.choice((0.0, 0.05, 0.2, 0.5, 1.0)),
                sensor_c=round(19.0 + 3.0 * rng.random(), 1),
                setpoint_c=21.0,
                fresh=not stale,
                opening=rng.choice((True, False, None, True)),
                cycle_s=300.0,
                power_w=power,
            )
        )
    return views


def test_two_hours_of_ticks_equal_a_direct_replay_of_the_core(
    house_factory: HouseMaker, view_factory: Views
):
    _, zbd = _zbd(house_factory)
    rng_zbd, rng_replay = random.Random(11), random.Random(11)
    params, house_params, check = ZoneParams(), HouseParams(), CheckParams()
    zone_states = {name: ZoneState() for name, _ in POWERS}
    rogue_states = {name: RogueState() for name, _ in POWERS}
    never_states = {name: NeverState() for name, _ in POWERS}
    house_state = HouseState()
    weight = {"a": 1000.0 / 1500.0, "b": 2000.0 / 1500.0}  # each power over the median
    settings = {"a": A, "b": B}

    for k in range(240):  # 2 h at the 30-s tick
        t = k * TICK_S
        boiler_on, off_taken = k % 7 == 0, k % 3 == 0
        views = _views(view_factory, rng_zbd, k)
        decision = zbd_step(zbd, views, True, t, boiler_on, off_taken)

        calls = {}
        for view in _views(view_factory, rng_replay, k):
            relay = view.name == "b"
            result = step_zone(zone_states[view.name], zone_input(view, relay), params, t)
            zone_states[view.name] = result.state
            rogue_states[view.name] = rogue.observe(rogue_states[view.name], result, t, check)
            never_states[view.name] = never.observe_never(
                never_states[view.name], result, params, t
            )
            calls[view.name] = ZoneCall(
                result, settings[view.name], weight[view.name], power_w=view.power_w
            )
            assert zbd.results[view.name] == result, (k, view.name)
        given = HouseInput(calls, boiler_on, off_taken, THRESHOLD_W)
        expected = decide(house_state, given, house_params, t)
        house_state = expected.state

        assert decision == expected, k
        assert zbd.last == expected
        assert zbd.house == house_state
    assert zbd.zones == zone_states
    assert zbd.rogue == rogue_states
    assert zbd.never == never_states


@pytest.mark.parametrize(
    ("threshold_w", "own", "demand", "outcome"),
    [
        (350.0, None, 0.18, Outcome.HEAT),
        (350.0, None, 0.17, Outcome.IDLE),
        (700.0, None, 0.34, Outcome.IDLE),
        (350.0, 0.3, 0.3, Outcome.HEAT),
        (350.0, 0.3, 0.29, Outcome.IDLE),
        (0.0, None, 1.0, Outcome.IDLE),
        (0.0, 0.3, 0.3, Outcome.HEAT),
        (None, None, 1.0, Outcome.IDLE),
    ],
)
def test_the_zones_watts_the_threshold_and_an_own_per_cent_reach_the_core(
    house_factory: HouseMaker,
    view_factory: Views,
    threshold_w: float | None,
    own: float | None,
    demand: float,
    outcome: Outcome,
):
    """The zone by per cent (2000 W) alone; the other one is warm and asks for nothing."""
    _, zbd = _zbd(house_factory, threshold_w, replace(B, own=own))
    views = [
        view_factory(name="a", demand=0.0, sensor_c=21.5, opening=False),
        view_factory(name="b", demand=demand, sensor_c=21.5, opening=True, power_w=2000.0),
    ]
    for k in range(4):
        decision = _step(zbd, views, True, k * TICK_S)
    assert decision is not None
    assert decision.outcome is outcome


def test_a_zone_vt_does_not_count_is_no_part_of_the_house(
    house_factory: HouseMaker, view_factory: Views
):
    _, zbd = _zbd(house_factory)
    views = [
        view_factory(name="a", sensor_c=19.0, setpoint_c=21.0, opening=True),
        view_factory(name="b", opening=True, weight=0.0),
    ]
    decision = _step(zbd, views, True, 0.0)
    assert decision is not None
    assert set(decision.zones) == {"a"}
    assert set(zbd.zones) == {"a", "b"}  # its own memory goes on


# --- restart and VT unknown ------------------------------------------------------------


def _busy(view_factory: Views, **given: object) -> list[ZoneView]:
    both: dict[str, object] = {"demand": 1.0, "sensor_c": 19.0, "opening": True, **given}
    return [view_factory(name=name, power_w=power, **both) for name, power in POWERS]


def _run(zbd: Zbd, view_factory: Views, ticks: int, start: float = 0.0) -> float:
    t = start
    for _ in range(ticks):
        _step(zbd, _busy(view_factory), True, t)
        t += TICK_S
    return t


def test_restart_clears_the_zones_and_the_house_but_keeps_the_flags(
    house_factory: HouseMaker, view_factory: Views
):
    _, zbd = _zbd(house_factory)
    _run(zbd, view_factory, 60)
    assert zbd.zones["a"] != ZoneState()  # something has been learnt
    assert zbd.house != HouseState()
    rogue_before, never_before = dict(zbd.rogue), dict(zbd.never)
    assert rogue_before["a"] != RogueState()

    restart(zbd)

    assert zbd.zones == {"a": ZoneState(), "b": ZoneState()}
    assert zbd.house == HouseState()
    assert zbd.rogue == rogue_before
    assert zbd.never == never_before


def test_after_a_restart_no_heat_is_given_before_vt_has_taken_a_no_heat(
    house_factory: HouseMaker, view_factory: Views
):
    """Nothing is kept over a restart: the first answer is "no heat", so that VT counts its delay
    from the beginning, and the next one is the call."""
    _, zbd = _zbd(house_factory)
    t = _run(zbd, view_factory, 60)
    assert zbd.last is not None
    assert zbd.last.outcome is Outcome.HEAT
    restart(zbd)
    first = _step(zbd, _busy(view_factory), True, t)
    assert first is not None
    assert (first.outcome, first.reason) == (Outcome.IDLE, HouseReason.NOT_OPEN)
    second = _step(zbd, _busy(view_factory), True, t + TICK_S)
    assert second is not None
    assert second.outcome is Outcome.HEAT


def test_after_a_restart_a_valve_found_closed_gives_no_heat_until_it_is_reported_open(
    house_factory: HouseMaker, view_factory: Views
):
    """The valve time is VT's to count: the plugin asks as soon as the valve is reported open."""
    _, zbd = _zbd(house_factory)
    t = _run(zbd, view_factory, 60)
    restart(zbd)
    for _ in range(2):
        decision = _step(zbd, _busy(view_factory, opening=False), True, t)
        assert decision is not None
        assert decision.outcome is Outcome.IDLE
        t += TICK_S
    decision = _step(zbd, _busy(view_factory), True, t)
    assert decision is not None
    assert decision.outcome is Outcome.HEAT


def test_zones_not_fresh_after_a_restart_never_make_the_plugin_heat(
    house_factory: HouseMaker, view_factory: Views
):
    _, zbd = _zbd(house_factory)
    t = _run(zbd, view_factory, 60)
    restart(zbd)
    for _ in range(4):
        decision = _step(zbd, _busy(view_factory, fresh=False), True, t)
        assert decision is not None
        assert decision.outcome is Outcome.IDLE  # no heat, not a hand-over
        assert decision.reason is HouseReason.ALL_SILENT
        t += TICK_S


def test_vt_unknown_makes_the_plugin_blind_at_those_ticks_only(
    house_factory: HouseMaker, view_factory: Views
):
    """``vt_known`` False: no decision (VT's thresholds decide), at those ticks only."""
    _, zbd = _zbd(house_factory)
    t = _run(zbd, view_factory, 40)  # the plugin is calling
    unknown_ticks = {2, 3}
    decisions = []
    for k in range(10):
        decisions.append(_step(zbd, _busy(view_factory), k not in unknown_ticks, t))
        t += TICK_S
    assert [k for k, decision in enumerate(decisions) if decision is None] == [2, 3]
    assert all(decision.outcome is Outcome.HEAT for decision in decisions[:2] if decision)
    assert decisions[-1] is not None
    assert decisions[-1].outcome is Outcome.HEAT


def test_a_long_blind_spell_ends_the_call_and_it_begins_anew(
    house_factory: HouseMaker, view_factory: Views
):
    """Blind for ten minutes: every answer None, the zones stepped as unknown; the first known
    tick gives "no heat", for VT to count its delay from the beginning, and the next one heats."""
    _, zbd = _zbd(house_factory)
    t = _run(zbd, view_factory, 40)
    for _ in range(20):
        assert _step(zbd, _busy(view_factory), False, t) is None
        t += TICK_S
    assert zbd.house.on is False
    outcomes = []
    for _ in range(2):
        decision = _step(zbd, _busy(view_factory), True, t)
        assert decision is not None
        outcomes.append(decision.outcome)
        t += TICK_S
    assert outcomes == [Outcome.IDLE, Outcome.HEAT]


def test_a_blind_house_from_the_start_never_answers(house_factory: HouseMaker, view_factory: Views):
    _, zbd = _zbd(house_factory)
    t = 0.0
    for _ in range(100):
        assert _step(zbd, _busy(view_factory), False, t) is None
        t += TICK_S


def test_wrong_data_never_makes_the_plugin_heat(house_factory: HouseMaker, view_factory: Views):
    _, zbd = _zbd(house_factory)
    t = 0.0
    wrong: Sequence[dict[str, object]] = (
        {"demand": math.nan, "sensor_c": math.nan},
        {"demand": 7.0, "sensor_c": 1000.0},
        {"demand": -1.0, "sensor_c": -273.0},
        {"demand": math.inf, "sensor_c": None},
        {"demand": None, "sensor_c": None, "opening": None},
    )
    for given in wrong:
        for _ in range(30):
            views = [view_factory(name=n, setpoint_c=21.0, **given) for n, _ in POWERS]
            decision = _step(zbd, views, True, t)
            assert decision is not None
            assert decision.outcome is not Outcome.HEAT, given
            t += TICK_S
