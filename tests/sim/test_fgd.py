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

from custom_components.vtherm_fine_grained_demand.core import never, rogue
from custom_components.vtherm_fine_grained_demand.core.house import (
    HouseInput,
    HouseReason,
    HouseState,
    Outcome,
    call_of,
    decide,
)
from custom_components.vtherm_fine_grained_demand.core.never import NeverState
from custom_components.vtherm_fine_grained_demand.core.params import (
    CheckParams,
    HouseParams,
    ZoneParams,
)
from custom_components.vtherm_fine_grained_demand.core.rogue import RogueState
from custom_components.vtherm_fine_grained_demand.core.zone import (
    ZoneInput,
    ZoneState,
    step_zone,
)
from sim.fgd import fgd_step, new_fgd, restart, zone_input
from sim.model import House
from sim.vt import ZoneView

HouseMaker = Callable[..., House]
Views = Callable[..., ZoneView]
TICK_S = 30.0


def _house(house_factory: HouseMaker) -> House:
    base = house_factory(("a", "b"))
    return replace(base, zones=(base.zones[0], replace(base.zones[1], weight=2.0)))


def _fgd(house_factory: HouseMaker):
    house = _house(house_factory)
    return house, new_fgd(house, ZoneParams(), HouseParams(), CheckParams())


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
    assert zone_input(view) == ZoneInput(
        heating_allowed=True,
        window_open=False,
        fresh=True,
        demand=0.37,
        current=20.4,
        target=21.5,
        opening=True,
        cycle_s=600.0,
    )


@pytest.mark.parametrize("opening", [True, False, None])
def test_zone_input_keeps_the_openings_three_states(view_factory: Views, opening: bool | None):
    assert zone_input(view_factory(opening=opening)).opening is opening


def test_zone_input_hands_over_missing_data_as_missing(view_factory: Views):
    given = zone_input(view_factory(fresh=False, demand=None, sensor_c=None))
    assert given.fresh is False
    assert given.demand is None
    assert given.current is None


def test_zone_input_does_not_clean_wrong_values(view_factory: Views):
    """A NaN reaches the core as NaN: the core, not the adapter, judges it."""
    given = zone_input(view_factory(demand=math.nan, sensor_c=math.inf))
    assert math.isnan(given.demand)  # type: ignore[arg-type]
    assert given.current == math.inf


# --- new_fgd ---------------------------------------------------------------------------


def test_a_zones_params_carry_the_house_zones_weight(house_factory: HouseMaker):
    _, fgd = _fgd(house_factory)
    assert fgd.zone_params["a"].weight == 1.0
    assert fgd.zone_params["b"].weight == 2.0
    assert fgd.zone_params["a"] == replace(ZoneParams(), weight=1.0)
    assert set(fgd.zones) == set(fgd.rogue) == set(fgd.never) == {"a", "b"}
    assert fgd.zones["a"] == ZoneState()
    assert fgd.house == HouseState()
    assert fgd.last is None


# --- the replay ------------------------------------------------------------------------


def _views(view_factory: Views, rng: random.Random, k: int) -> list[ZoneView]:
    """Two zones, a demand and a temperature wandering at random, now and then stale, unknown or
    with an opening unknown."""
    views = []
    for name, weight in (("a", 1.0), ("b", 2.0)):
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
                power_w=1000.0,
                weight=weight,
            )
        )
    return views


def test_two_hours_of_ticks_equal_a_direct_replay_of_the_core(
    house_factory: HouseMaker, view_factory: Views
):
    house, fgd = _fgd(house_factory)
    rng_fgd, rng_replay = random.Random(11), random.Random(11)
    params, house_params, check = ZoneParams(), HouseParams(), CheckParams()
    zone_params = {z.name: replace(params, weight=z.weight) for z in house.zones}
    zone_states = {z.name: ZoneState() for z in house.zones}
    rogue_states = {z.name: RogueState() for z in house.zones}
    never_states = {z.name: NeverState() for z in house.zones}
    house_state = HouseState()

    for k in range(240):  # 2 h at the 30-s tick
        t = k * TICK_S
        views = _views(view_factory, rng_fgd, k)
        decision = fgd_step(fgd, views, True, t)

        replay = _views(view_factory, rng_replay, k)
        calls = []
        for view in replay:
            given = ZoneInput(
                heating_allowed=True,
                window_open=False,
                fresh=view.fresh,
                demand=view.demand,
                current=view.sensor_c,
                target=view.setpoint_c,
                opening=view.opening,
                cycle_s=view.cycle_s,
            )
            result = step_zone(zone_states[view.name], given, zone_params[view.name], t)
            zone_states[view.name] = result.state
            rogue_states[view.name] = rogue.observe(rogue_states[view.name], result, t, check)
            never_states[view.name] = never.observe_never(
                never_states[view.name], given, result, zone_params[view.name], t
            )
            calls.append(call_of(result, view.weight, view.power_w))
            assert fgd.results[view.name] == result, (k, view.name)
        expected = decide(house_state, HouseInput(calls), house_params, t)
        house_state = expected.state

        assert decision == expected, k
        assert fgd.last == expected
        assert fgd.house == house_state
    assert fgd.zones == zone_states
    assert fgd.rogue == rogue_states
    assert fgd.never == never_states


# --- restart and VT unknown ------------------------------------------------------------


def _busy(view_factory: Views, **given: object) -> list[ZoneView]:
    both: dict[str, object] = {"demand": 1.0, "sensor_c": 19.0, "opening": True, **given}
    return [
        view_factory(name="a", weight=1.0, **both),
        view_factory(name="b", weight=2.0, **both),
    ]


def _run(fgd, view_factory: Views, ticks: int, start: float = 0.0, **given: object) -> float:
    t = start
    for _ in range(ticks):
        fgd_step(fgd, _busy(view_factory, **given), True, t)
        t += TICK_S
    return t


def test_restart_clears_the_zones_and_the_house_but_keeps_the_flags(
    house_factory: HouseMaker, view_factory: Views
):
    _, fgd = _fgd(house_factory)
    _run(fgd, view_factory, 60)
    assert fgd.zones["a"] != ZoneState()  # something has been learnt
    assert fgd.house != HouseState()
    rogue_before, never_before = dict(fgd.rogue), dict(fgd.never)
    assert rogue_before["a"] != RogueState()

    restart(fgd)

    assert fgd.zones == {"a": ZoneState(), "b": ZoneState()}
    assert fgd.house == HouseState()
    assert fgd.rogue == rogue_before
    assert fgd.never == never_before


def test_after_a_restart_the_first_answer_is_heat_at_once_for_open_valves(
    house_factory: HouseMaker, view_factory: Views
):
    """No start-up gate (G §4.6): the first answer after a restart is the call, the valves found
    open at the zones' first readings counting at once (G §4.7)."""
    _, fgd = _fgd(house_factory)
    t = _run(fgd, view_factory, 60)
    assert fgd.last is not None
    assert fgd.last.outcome is Outcome.HEAT  # two zones fully asking and open: calling
    restart(fgd)
    decision = fgd_step(fgd, _busy(view_factory), True, t)
    assert decision is not None
    assert decision.outcome is Outcome.HEAT
    assert decision.reason is HouseReason.REQUESTS


def test_after_a_restart_a_valve_found_closed_waits_for_its_delay(
    house_factory: HouseMaker, view_factory: Views
):
    """A restart gives the first-reading exception back: a closed first reading uses it up, the
    valve that opens a tick later waits the opening delay (180 s) from then."""
    _, fgd = _fgd(house_factory)
    t = _run(fgd, view_factory, 60)
    restart(fgd)
    decision = fgd_step(fgd, _busy(view_factory, opening=False), True, t)
    assert decision is not None
    assert decision.outcome is Outcome.IDLE
    outcomes = []
    for _ in range(8):
        t += TICK_S
        decision = fgd_step(fgd, _busy(view_factory), True, t)
        assert decision is not None
        outcomes.append(decision.outcome)
    # opened at the first of these ticks: counted 180 s later, six ticks on
    assert outcomes == [Outcome.IDLE] * 6 + [Outcome.HEAT] * 2


def test_zones_not_fresh_after_a_restart_never_make_the_plugin_heat(
    house_factory: HouseMaker, view_factory: Views
):
    _, fgd = _fgd(house_factory)
    t = _run(fgd, view_factory, 60)
    restart(fgd)
    for _ in range(4):  # the 120-s gap, at the 30-s tick
        decision = fgd_step(fgd, _busy(view_factory, fresh=False), True, t)
        assert decision is not None
        assert decision.outcome is Outcome.IDLE  # no zone data is no heat, not a hand-over
        assert decision.reason is HouseReason.NO_ZONE_DATA
        t += TICK_S


def test_vt_unknown_makes_the_plugin_blind_at_those_ticks_only(
    house_factory: HouseMaker, view_factory: Views
):
    """``vt_known`` False: no decision (VT's thresholds decide), at those ticks only."""
    _, fgd = _fgd(house_factory)
    t = _run(fgd, view_factory, 40)  # the plugin is calling
    unknown_ticks = {2, 3}
    decisions = []
    for k in range(10):
        decisions.append(fgd_step(fgd, _busy(view_factory), k not in unknown_ticks, t))
        t += TICK_S
    assert [k for k, decision in enumerate(decisions) if decision is None] == [2, 3]
    assert all(
        decision.outcome in {Outcome.HEAT, Outcome.IDLE} for decision in decisions if decision
    )
    assert all(decision.outcome is Outcome.HEAT for decision in decisions[:2] if decision)


def test_a_long_blind_tick_run_steps_the_zones_as_unknown_so_the_valves_prove_their_opening(
    house_factory: HouseMaker, view_factory: Views
):
    """G §4.7 with §16.2: a blind spell is a gap of the whole zone. One of four ticks (120 s, the
    limit) clears the opening: the valves have to prove it again — 180 s: six ticks idle with "no
    opening", then the call — though the zones are the same and the first reading's exception is
    used up."""
    _, fgd = _fgd(house_factory)
    t = _run(fgd, view_factory, 40)
    for _ in range(4):
        assert fgd_step(fgd, _busy(view_factory), False, t) is None
        t += TICK_S
    after = []
    for _ in range(8):
        decision = fgd_step(fgd, _busy(view_factory), True, t)
        assert decision is not None
        after.append((decision.outcome, decision.reason))
        t += TICK_S
    assert after[:6] == [(Outcome.IDLE, HouseReason.NO_OPENING)] * 6
    assert after[-1] == (Outcome.HEAT, HouseReason.REQUESTS)


def test_a_short_blind_spell_keeps_the_openings_it_had_proved(
    house_factory: HouseMaker, view_factory: Views
):
    """§16.2: two blind ticks (60 s) are a gap shorter than the limit: the valves that had served
    their delay count again at the first tick that knows them — no idle ticks, no wait."""
    _, fgd = _fgd(house_factory)
    t = _run(fgd, view_factory, 40)
    for _ in range(2):
        assert fgd_step(fgd, _busy(view_factory), False, t) is None
        t += TICK_S
    for _ in range(6):
        decision = fgd_step(fgd, _busy(view_factory), True, t)
        assert decision is not None
        assert (decision.outcome, decision.reason) == (Outcome.HEAT, HouseReason.REQUESTS)
        t += TICK_S


def test_a_long_blind_spell_never_heats_and_the_first_known_tick_does_not_either(
    house_factory: HouseMaker, view_factory: Views
):
    """Blind for ten minutes: every answer None; the first known tick after it cannot call (its
    valves are not proved open), whatever the zones asked before."""
    _, fgd = _fgd(house_factory)
    t = _run(fgd, view_factory, 40)
    for _ in range(20):
        assert fgd_step(fgd, _busy(view_factory), False, t) is None
        t += TICK_S
    decision = fgd_step(fgd, _busy(view_factory), True, t)
    assert decision is not None
    assert decision.outcome is Outcome.IDLE


def test_a_blind_house_from_the_start_never_answers(house_factory: HouseMaker, view_factory: Views):
    _, fgd = _fgd(house_factory)
    t = 0.0
    for _ in range(100):
        assert fgd_step(fgd, _busy(view_factory), False, t) is None
        t += TICK_S


def test_wrong_data_never_makes_the_plugin_heat(house_factory: HouseMaker, view_factory: Views):
    _, fgd = _fgd(house_factory)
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
            views = [
                view_factory(name=n, setpoint_c=21.0, weight=w, **given)
                for n, w in (("a", 1.0), ("b", 2.0))
            ]
            decision = fgd_step(fgd, views, True, t)
            assert decision is not None
            assert decision.outcome is not Outcome.HEAT, given
            t += TICK_S
