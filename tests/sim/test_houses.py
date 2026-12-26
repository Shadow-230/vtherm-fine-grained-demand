"""The simulator's houses and weathers (plan-0.1 item D, §5.5, §6.5, §8.1).

The fast tests check what the plan fixes about each house — its zones, devices, thresholds,
weights, couplings, groups, the broken zones — and that every house is valid. The house
validation (§5.5: the houses behave, and ``ref_vt_2345`` reproduces VT #2345 under VT's count
rule) runs the whole 1 + 3 days: ``slow``, run by the main session, not in CI.
"""

from __future__ import annotations

import functools

import pytest

from sim.houses import HOUSES, WEATHERS
from sim.metrics import RunMetrics, Trace
from sim.model import (
    Actuator,
    Algorithm,
    Device,
    House,
    Pulse,
    Weather,
    check_house,
    check_weather,
)
from sim.run import RunSpec, run_one

NAMES = {
    "ref_vt_2345",
    "ref_floor_relay",
    "warm_ajar_one_cold",
    "open_kitchen",
    "floor_and_radiator",
    "keeps_asking",
}
ZONES = {
    "ref_vt_2345": {"hall", "a_cold", "b_warm", "c_warm", "e_quiet"},
    "ref_floor_relay": {"floor", "living", "kitchen", "hall"},
    "warm_ajar_one_cold": {"w1", "w2", "w3", "w4", "cold_bed"},
    "open_kitchen": {"kitchen", "living", "bed1", "bed2"},
    "floor_and_radiator": {"studio_floor", "studio_rad", "bed", "hall"},
    "keeps_asking": {"ok", "stuck", "window", "starved"},
}


def _house(name: str) -> House:
    return HOUSES[name]()


def _coupling(house: House, zone_a: str, zone_b: str) -> float | None:
    """The coupling between the spaces of two zones, in W/K; None when there is none."""
    spaces = {zone.name: zone.space for zone in house.zones}
    pair = {spaces[zone_a], spaces[zone_b]}
    for coupling in house.couplings:
        if {coupling.a, coupling.b} == pair:
            return coupling.h_w_k
    return None


def test_the_houses_are_the_six_of_the_plan():
    assert set(HOUSES) == NAMES


@pytest.mark.parametrize("name", sorted(NAMES))
def test_a_house_is_valid_named_and_described(name: str):
    house = _house(name)
    assert house.name == name
    assert house.description.strip()
    check_house(house, 10.0)


@pytest.mark.parametrize("name", sorted(NAMES))
def test_a_house_builds_afresh_each_time(name: str):
    assert HOUSES[name]() == HOUSES[name]()
    assert HOUSES[name]() is not HOUSES[name]()


@pytest.mark.parametrize("name", sorted(NAMES))
def test_a_house_has_the_zones_the_plan_names(name: str):
    assert {zone.name for zone in _house(name).zones} == ZONES[name]


@pytest.mark.parametrize("name", sorted(NAMES))
def test_every_setpoint_is_constant_21(name: str):
    assert {zone.setpoint_c for zone in _house(name).zones} == {21.0}  # D-11


@pytest.mark.parametrize("name", sorted(NAMES))
def test_valves_sit_on_trvs_and_floors_on_thermal_actuators(name: str):
    house = _house(name)
    emitters = {emitter.name: emitter for emitter in house.emitters}
    for zone in house.zones:
        for emitter_name in zone.emitters:
            emitter = emitters[emitter_name]
            if zone.device is Device.SWITCH:
                assert emitter.actuator is Actuator.THERMAL
                assert emitter.travel_s == 180.0
                assert emitter.dead_s == 90.0  # D-27: no water for 90 s after the relay closes
                assert len(zone.emitters) == 1  # one relay (D-21)
            else:
                assert emitter.actuator is Actuator.TRV
                assert emitter.dead_s == 0.0


def test_weathers_are_the_cold_and_the_mild_day():
    assert set(WEATHERS) == {"cold", "mild"}
    cold, mild = WEATHERS["cold"], WEATHERS["mild"]
    for weather in (cold, mild):
        check_weather(weather)
        assert isinstance(weather, Weather)
    assert (cold.mean_c, cold.amplitude_c, cold.coldest_h) == (-8.0, 4.0, 5.0)  # −12 °C at 05:00
    assert (mild.mean_c, mild.amplitude_c) == (7.0, 4.0)


def test_ref_vt_2345_has_one_cold_zone_beside_warm_ones():
    house = _house("ref_vt_2345")
    zones = {zone.name: zone for zone in house.zones}
    # D-24: a PI removes the offset by design, so the zones held warm or short are TPI
    assert {name: zone.algorithm for name, zone in zones.items()} == {
        "hall": Algorithm.PI,
        "e_quiet": Algorithm.PI,
        "a_cold": Algorithm.TPI,
        "b_warm": Algorithm.TPI,
        "c_warm": Algorithm.TPI,
    }
    assert all(zone.threshold == 0.10 and zone.cycle_s == 300.0 for zone in zones.values())
    # D-25: a_cold's +0.35 K cannot be tuned; it runs on fixed coefficients, no outdoor term
    assert (zones["a_cold"].tpi.coef_int, zones["a_cold"].tpi.coef_ext) == (0.6, 0.0)
    spaces = {space.name: space for space in house.spaces}
    warm = {name: spaces[zones[name].space] for name in ("b_warm", "c_warm", "e_quiet")}
    assert all(space.gains_w > 0.0 for space in warm.values())
    assert spaces[zones["hall"].space].gains_w == 0.0
    cold = spaces[zones["a_cold"].space]
    airings = {(p.start_h, p.length_h, p.value) for p in cold.airings}
    assert airings == {(6.5, 0.25, 40.0), (21.0, 0.25, 40.0)}  # +40 W/K, 06:30 and 21:00, 15 min
    for neighbour in ("b_warm", "c_warm", "e_quiet"):
        assert _coupling(house, "hall", neighbour) == pytest.approx(30.4)
    assert _coupling(house, "a_cold", "e_quiet") == pytest.approx(18.4)
    assert house.groups == ()


def test_ref_floor_relay_has_the_small_floor_zone_on_a_relay_with_weight_2():
    house = _house("ref_floor_relay")
    zones = {zone.name: zone for zone in house.zones}
    floor = zones["floor"]
    assert floor.device is Device.SWITCH
    assert floor.algorithm is Algorithm.TPI
    assert floor.cycle_s == 2400.0
    assert floor.weight == 2.0
    emitter = next(e for e in house.emitters if e.name == floor.emitters[0])
    assert emitter.kind.value == "floor"
    assert emitter.supply_max_c == 35.0  # the mixing limit
    space = next(s for s in house.spaces if s.name == floor.space)
    assert space.area_m2 == 6.0
    for name in ("living", "kitchen", "hall"):
        assert zones[name].device is Device.VALVE
        assert zones[name].weight == 1.0
        assert zones[name].threshold == 0.05
    assert _coupling(house, "floor", "hall") == pytest.approx(30.4)
    assert _coupling(house, "living", "kitchen") == pytest.approx(30.4)
    assert _coupling(house, "living", "hall") == pytest.approx(30.4)


def test_warm_ajar_one_cold_is_a_chain_of_warm_rooms_ending_in_a_cold_bedroom():
    house = _house("warm_ajar_one_cold")
    spaces = {space.name: space for space in house.spaces}
    zones = {zone.name: zone for zone in house.zones}
    for name in ("w1", "w2", "w3", "w4"):
        assert spaces[zones[name].space].gains_w > 0.0
    assert spaces[zones["cold_bed"].space].loss_w_k == pytest.approx(3.0 * 12.0)  # u 3.0 × 12 m²
    for first, second in (("w1", "w2"), ("w2", "w3"), ("w3", "w4")):
        assert _coupling(house, first, second) == pytest.approx(30.4)
    assert _coupling(house, "w4", "cold_bed") == pytest.approx(18.4)  # a wall without a door


def test_open_kitchen_has_an_open_plan_group_and_cooking_pulses():
    house = _house("open_kitchen")
    zones = {zone.name: zone for zone in house.zones}
    assert _coupling(house, "kitchen", "living") == pytest.approx(150.0)  # open plan
    assert [set(group) for group in house.groups] == [{"kitchen", "living"}]
    kitchen = next(s for s in house.spaces if s.name == zones["kitchen"].space)
    pulses = {(p.start_h, p.length_h, p.value) for p in kitchen.gain_pulses}
    assert pulses == {(7.0, 0.5, 1500.0), (18.0, 1.0, 1500.0)}
    assert zones["living"].algorithm is Algorithm.PI
    assert zones["kitchen"].algorithm is Algorithm.TPI


def test_floor_and_radiator_has_two_emitters_for_one_studio_space():
    house = _house("floor_and_radiator")
    zones = {zone.name: zone for zone in house.zones}
    assert zones["studio_floor"].space == zones["studio_rad"].space
    assert zones["studio_floor"].device is Device.SWITCH
    assert zones["studio_floor"].algorithm is Algorithm.TPI
    assert zones["studio_rad"].algorithm is Algorithm.PI
    assert [set(group) for group in house.groups] == [{"studio_floor", "studio_rad"}]
    studio = next(s for s in house.spaces if s.name == zones["studio_floor"].space)
    assert studio.area_m2 == 20.0


def test_keeps_asking_has_three_broken_zones_and_one_that_is_fine():
    house = _house("keeps_asking")
    zones = {zone.name: zone for zone in house.zones}
    assert {name for name, zone in zones.items() if zone.broken} == {"stuck", "window", "starved"}
    emitters = {emitter.name: emitter for emitter in house.emitters}
    assert emitters[zones["stuck"].emitters[0]].stuck is True
    assert emitters[zones["ok"].emitters[0]].stuck is False
    window = next(s for s in house.spaces if s.name == zones["window"].space)
    assert window.window_w_k in (80.0, 120.0, 160.0)  # D-24: raised from 40 W/K
    assert zones["starved"].tpi.max_on_percent == 0.30
    assert zones["starved"].threshold == 0.35  # it can never open


@pytest.mark.parametrize("name", sorted(NAMES - {"keeps_asking"}))
def test_only_keeps_asking_has_broken_zones(name: str):
    assert not any(zone.broken for zone in _house(name).zones)


def test_pulses_are_daily_events_within_the_day():
    for name in NAMES:
        for space in _house(name).spaces:
            for pulse in (*space.gain_pulses, *space.airings):
                assert isinstance(pulse, Pulse)
                assert 0.0 <= pulse.start_h < 24.0
                assert pulse.length_h > 0.0
                assert pulse.value > 0.0


# --- the house validation: slow (§5.5, §8.1) ------------------------------------------------------

MEASURED_S = 3 * 86400.0
SETPOINT = 21.0


@functools.cache
def _validation_run(name: str, weather: str) -> tuple[RunMetrics, Trace]:
    """One house under VT's count rule, 1 warm-up day + 3 measured days, with its trace."""
    metrics, trace = run_one(RunSpec(house=name, variant="vt_count", weather=weather), True)
    assert trace is not None
    return metrics, trace


def _measured(trace: Trace, name: str) -> tuple[list[float], list[float], list[float]]:
    """(time, true temperature, demand) of a zone over the measured days.

    The columns are the code's own (``Trace`` has no fields in the contract of §6.6)."""
    start = trace.measured_from_s
    rows = [
        (t, true, demand)
        for t, true, demand in zip(trace.t_s, trace.true_c[name], trace.demand[name], strict=True)
        if t >= start
    ]
    times, trues, demands = (list(column) for column in zip(*rows, strict=True))
    return times, trues, demands


def _steps_s(trace: Trace) -> float:
    return trace.t_s[1] - trace.t_s[0]


def _longest_spell_s(trace: Trace, name: str, short_k: float) -> float:
    """The longest run of steps in which the zone is more than ``short_k`` short of 21 °C."""
    step = _steps_s(trace)
    longest = run = 0.0
    for true in _measured(trace, name)[1]:
        run = run + step if SETPOINT - true > short_k else 0.0
        longest = max(longest, run)
    return longest


def _mean(values: list[float]) -> float:
    return sum(values) / len(values)


def _check_healthy(trace: Trace, metrics: RunMetrics, name: str) -> None:
    zone = next(z for z in metrics.zones if z.name == name)
    assert zone.longest_cold_s < 3600.0, name
    assert abs(_mean(_measured(trace, name)[1]) - SETPOINT) <= 0.3, name


@pytest.mark.slow
@pytest.mark.parametrize("weather", ["cold", "mild"])
@pytest.mark.parametrize("name", sorted(NAMES - {"ref_vt_2345"}))
def test_house_validation_under_vts_count_rule(name: str, weather: str):
    metrics, trace = _validation_run(name, weather)
    broken = {zone.name for zone in _house(name).zones if zone.broken}
    for zone in metrics.zones:
        if zone.name in broken:
            # never within 0.5 K of its setpoint: in every measured step it is over 0.5 K short
            nearest = min(SETPOINT - true for true in _measured(trace, zone.name)[1])
            assert nearest > 0.5, (zone.name, nearest)
            assert zone.short_05_s == pytest.approx(MEASURED_S, abs=_steps_s(trace)), zone.name
        else:
            _check_healthy(trace, metrics, zone.name)


@pytest.mark.slow
@pytest.mark.parametrize("weather", ["cold", "mild"])
def test_ref_vt_2345_validation_hall_and_e_quiet_are_healthy(weather: str):
    metrics, trace = _validation_run("ref_vt_2345", weather)
    for name in ("hall", "e_quiet"):
        _check_healthy(trace, metrics, name)


@pytest.mark.slow
def test_ref_vt_2345_on_the_cold_day_no_zone_is_over_a_kelvin_short_for_an_hour():
    """A mistuned house, by design (D-24): it is only kept from failing outright."""
    _, trace = _validation_run("ref_vt_2345", "cold")
    for zone in _house("ref_vt_2345").zones:
        assert _longest_spell_s(trace, zone.name, 1.0) <= 3600.0, zone.name


@pytest.mark.slow
def test_ref_vt_2345_reproduces_the_issue_on_the_mild_day():
    metrics, trace = _validation_run("ref_vt_2345", "mild")
    # b_warm and c_warm: at least 0.1 K above the setpoint, at a demand of 0.10 – 0.25, for at
    # least half the time
    for name in ("b_warm", "c_warm"):
        _, trues, demands = _measured(trace, name)
        held = [
            true - SETPOINT >= 0.1 and 0.10 <= demand <= 0.25
            for true, demand in zip(trues, demands, strict=True)
        ]
        assert sum(held) / len(held) >= 0.5, name
    # a_cold: at least 0.3 K short at a demand under 0.30, for at least 20 minutes of each day
    times, trues, demands = _measured(trace, "a_cold")
    step = _steps_s(trace)
    start = trace.measured_from_s
    for day in range(3):
        seconds = sum(
            step
            for t, true, demand in zip(times, trues, demands, strict=True)
            if start + day * 86400.0 <= t < start + (day + 1) * 86400.0
            and SETPOINT - true >= 0.3
            and demand < 0.30
        )
        assert seconds >= 1200.0, f"day {day + 1}"
    # VT's count rule calls with no one needing it
    assert metrics.needless_fgd_s + metrics.needless_defer_s > 0.0
