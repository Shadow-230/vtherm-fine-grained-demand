"""The physics of the simulator (plan-0.1 item D, §5.1, §6.1, §8.1): decay, the radiator's law,
energy, couplings, the valve's flow, the burner, the checks of a house and of a weather, the
outdoor temperature, and the TPI tuning.

The numbers are worked out by hand from the model's equations, not read from the code. Every
house here is a small generic one (``house_factory``).
"""

from __future__ import annotations

import math
import random
import re
from collections.abc import Callable
from dataclasses import replace

import pytest

from sim.model import (
    Actuator,
    Algorithm,
    Boiler,
    Burner,
    Coupling,
    Device,
    EmitterKind,
    House,
    Outdoor,
    Pulse,
    SimConfigError,
    Weather,
    burner_step,
    check_house,
    check_weather,
    flow_fraction,
    initial_physics,
    step_physics,
)
from sim.regulators import tpi_percent, tune_tpi, valve_command

DT = 10.0
BAD_NUMBERS = (math.nan, math.inf, 0.0, -1.0)
"""Wrong for a capacity, an area, a loss, a nominal output, a flow or a cycle."""


def _full(house: House, value: float) -> dict[str, float]:
    return {emitter.name: value for emitter in house.emitters}


def _small_emitter(house: House, capacity: float) -> House:
    """The same house with emitters of a tiny heat capacity, so a test can follow one law."""
    return replace(house, emitters=tuple(replace(e, capacity_j_k=capacity) for e in house.emitters))


# --- the physics -------------------------------------------------------------------------------


def test_space_without_heat_decays_with_its_time_constant(house_factory: Callable[..., House]):
    house = _small_emitter(house_factory(capacity_j_k=1.0e6, loss_w_k=20.0), 1.0e3)
    physics = initial_physics(house)  # 21 °C; the time constant C / UA = 50000 s
    t = 0.0
    while t < 50000.0:
        step_physics(house, physics, _full(house, 0.0), 0.0, 0.0, t, DT)
        t += DT
    assert physics.spaces_c["a"] == pytest.approx(21.0 * math.exp(-1.0), rel=0.01)


def test_initial_physics_starts_at_setpoint_room_temperature_and_flow(
    house_factory: Callable[..., House],
):
    house = house_factory(("a", "b"))
    physics = initial_physics(house)
    assert physics.spaces_c == {"a": 21.0, "b": 21.0}
    assert physics.emitters_c == {"a_em": 21.0, "b_em": 21.0}
    assert physics.water_c == house.boiler.flow_c


@pytest.mark.parametrize(
    ("emitter_c", "expected_w"),
    [
        (70.0, 1000.0),  # ΔT 50 K: the nominal output
        (45.0, 1000.0 * 0.5**1.3),  # ΔT 25 K: nominal × 0.5^1.3 = 406.1 W
        (15.0, -1000.0 * 0.1**1.3),  # ΔT −5 K: a colder emitter takes heat, with the sign
    ],
)
def test_radiator_output_follows_its_power_law(
    house_factory: Callable[..., House], emitter_c: float, expected_w: float
):
    # A huge capacity on both sides keeps the temperatures put during the one step.
    base = house_factory(capacity_j_k=1.0e9)
    house = replace(base, emitters=(replace(base.emitters[0], capacity_j_k=1.0e9),))
    physics = initial_physics(house)
    physics.spaces_c["a"] = 20.0
    physics.emitters_c["a_em"] = emitter_c
    flows = step_physics(house, physics, _full(house, 0.0), 0.0, 20.0, 0.0, DT)
    assert flows.emitted_w["a_em"] == pytest.approx(expected_w, rel=0.01)


def test_energy_closes_over_a_day(house_factory: Callable[..., House]):
    house = replace(house_factory(gains_w=50.0), boiler=Boiler())
    space = house.spaces[0]
    emitter = house.emitters[0]
    physics = initial_physics(house)
    physics.spaces_c["a"] = 10.0
    physics.emitters_c["a_em"] = 10.0
    physics.water_c = 30.0

    def stored() -> float:
        return (
            space.capacity_j_k * physics.spaces_c["a"]
            + emitter.capacity_j_k * physics.emitters_c["a_em"]
            + house.boiler.water_j_k * physics.water_c
        )

    start = stored()
    burner_w, outdoor = 400.0, 0.0
    lost = 0.0
    t = 0.0
    while t < 86400.0:
        lost += (
            (space.loss_w_k * (physics.spaces_c["a"] - outdoor))
            + house.boiler.loss_w_k * (physics.water_c - 15.0)
        ) * DT
        step_physics(house, physics, _full(house, 1.0), burner_w, outdoor, t, DT)
        t += DT
    supplied = (burner_w + space.gains_w) * 86400.0
    assert stored() - start == pytest.approx(supplied - lost, abs=0.001 * supplied)


def test_a_coupling_moves_equal_and_opposite_heat(house_factory: Callable[..., House]):
    house = house_factory(("a", "b"), couplings=(Coupling("a", "b", 30.4),))
    physics = initial_physics(house)
    # Symmetric around the outdoor temperature (15 °C) and the water's ambient (15 °C): what a
    # loses, b gains, loss and coupling alike.
    physics.spaces_c.update({"a": 20.0, "b": 10.0})
    physics.emitters_c.update({"a_em": 20.0, "b_em": 10.0})
    physics.water_c = 15.0
    step_physics(house, physics, _full(house, 0.0), 0.0, 15.0, 0.0, DT)
    fall, rise = 20.0 - physics.spaces_c["a"], physics.spaces_c["b"] - 10.0
    assert fall > 0.0
    assert rise == pytest.approx(fall, rel=1e-6)
    # By hand: (20 × 5 + 30.4 × 10) W × 10 s ÷ 3e5 J/K.
    assert fall == pytest.approx(404.0 * DT / 3.0e5, rel=1e-3)


def test_halving_the_step_changes_a_day_by_under_five_hundredths_of_a_kelvin(
    house_factory: Callable[..., House],
):
    house = house_factory()

    def day(dt_s: float) -> float:
        physics = initial_physics(house)
        physics.spaces_c["a"] = 10.0
        physics.emitters_c["a_em"] = 10.0
        t = 0.0
        while t < 86400.0:
            step_physics(house, physics, _full(house, 1.0), 400.0, 0.0, t, dt_s)
            t += dt_s
        return physics.spaces_c["a"]

    assert abs(day(10.0) - day(5.0)) < 0.05


# --- the water, the valve, the burner ------------------------------------------------------------


@pytest.mark.parametrize(
    ("position", "cold_point", "stuck", "expected"),
    [
        (0.1, 0.1, False, 0.0),  # at the cold point: nothing flows
        (0.05, 0.1, False, 0.0),  # under it: nothing
        (0.55, 0.1, False, 0.5),  # linear above: (0.55 − 0.1) / 0.9
        (1.0, 0.1, False, 1.0),
        (0.5, 0.0, False, 0.5),  # a cold point of 0: the position itself
        (0.0, 0.0, False, 0.0),
        (1.0, 0.1, True, 0.0),  # a stuck valve passes nothing whatever it reports
        (0.55, 0.1, True, 0.0),
    ],
)
def test_flow_fraction(position: float, cold_point: float, stuck: bool, expected: float):
    assert flow_fraction(position, cold_point, stuck) == pytest.approx(expected, abs=1e-12)


def test_flow_fraction_never_decreases_with_the_position():
    values = [flow_fraction(p / 100.0, 0.2, False) for p in range(0, 101)]
    assert values == sorted(values)
    assert values[0] == 0.0
    assert values[-1] == pytest.approx(1.0)


def test_a_zone_is_open_only_above_its_cold_point(house_factory: Callable[..., House]):
    house = house_factory(("a", "b"))  # threshold 0.1
    physics = initial_physics(house)
    positions = {"a_em": 0.11, "b_em": 0.1}
    flows = step_physics(house, physics, positions, 0.0, 0.0, 0.0, DT)
    assert flows.open_zones == frozenset({"a"})


def test_a_stuck_valve_is_not_open_and_draws_no_water(house_factory: Callable[..., House]):
    house = house_factory()
    stuck = replace(house, emitters=(replace(house.emitters[0], stuck=True),))
    physics = initial_physics(stuck)
    flows = step_physics(stuck, physics, _full(stuck, 1.0), 0.0, 0.0, 0.0, DT)
    assert flows.open_zones == frozenset()
    assert flows.drawn_w == pytest.approx(0.0, abs=1e-9)
    assert flows.emitted_w["a_em"] == pytest.approx(0.0, abs=1e-6)  # emitter at room temperature


def test_an_open_valve_draws_water_by_its_flow_conductance(house_factory: Callable[..., House]):
    base = house_factory(("a",))
    house = replace(
        base,
        boiler=replace(base.boiler, water_j_k=1.0e9),
        emitters=(replace(base.emitters[0], capacity_j_k=1.0e9),),
    )
    physics = initial_physics(house)
    physics.water_c = 60.0
    flows = step_physics(house, physics, _full(house, 1.0), 0.0, 0.0, 0.0, DT)
    assert flows.open_zones == frozenset({"a"})
    assert flows.drawn_w == pytest.approx(200.0 * (60.0 - 21.0), rel=0.01)  # g × (T_w − T_e)


def test_with_the_pump_off_no_water_reaches_an_open_emitter(house_factory: Callable[..., House]):
    base = house_factory(("a",))
    house = replace(
        base,
        boiler=replace(base.boiler, water_j_k=1.0e9),
        emitters=(replace(base.emitters[0], capacity_j_k=1.0e9),),
    )
    physics = initial_physics(house)
    physics.water_c = 60.0  # hot water behind a fully open valve
    flows = step_physics(house, physics, _full(house, 1.0), 0.0, 0.0, 0.0, DT, pump=False)
    assert flows.drawn_w == pytest.approx(0.0, abs=1e-9)
    assert flows.open_zones == frozenset()
    assert physics.emitters_c["a_em"] == pytest.approx(21.0, abs=1e-6)  # nothing arrived


def test_with_the_pump_off_an_emitter_still_gives_its_stored_heat(
    house_factory: Callable[..., House],
):
    house = house_factory(("a",))
    physics = initial_physics(house)
    physics.emitters_c["a_em"] = 50.0  # warm from before
    flows = step_physics(house, physics, _full(house, 1.0), 0.0, 0.0, 0.0, DT, pump=False)
    assert flows.emitted_w["a_em"] > 0.0
    assert flows.drawn_w == pytest.approx(0.0, abs=1e-9)


def test_the_pump_is_on_by_default(house_factory: Callable[..., House]):
    house = house_factory(("a",))
    physics = initial_physics(house)
    physics.water_c = 60.0
    flows = step_physics(house, physics, _full(house, 1.0), 0.0, 0.0, 0.0, DT)
    assert flows.drawn_w > 0.0


def test_the_pump_overruns_for_180_s_by_default():
    assert Boiler().overrun_s == 180.0


@pytest.mark.parametrize("bad", [-1.0, math.nan, math.inf, -math.inf])
def test_check_house_refuses_an_overrun_that_is_no_time(
    house_factory: Callable[..., House], bad: float
):
    house = house_factory(("a", "b"))
    wrong = replace(house, boiler=replace(house.boiler, overrun_s=bad))
    with pytest.raises(SimConfigError) as caught:
        check_house(wrong, DT)
    assert "overrun_s" in str(caught.value)


@pytest.mark.parametrize("bad", [-1.0, math.nan, math.inf, -math.inf])
def test_check_house_refuses_a_dead_time_that_is_no_time(
    house_factory: Callable[..., House], bad: float
):
    house = house_factory(("a", "b"), actuator=Actuator.THERMAL, travel_s=180.0)
    wrong = replace(house, emitters=(replace(house.emitters[0], dead_s=bad), *house.emitters[1:]))
    with pytest.raises(SimConfigError) as caught:
        check_house(wrong, DT)
    message = str(caught.value)
    assert "dead_s" in message
    assert house.emitters[0].name in message


@pytest.mark.parametrize("fine", [0.0, 90.0, 300.0])
def test_check_house_accepts_a_dead_time_of_zero_or_more(
    house_factory: Callable[..., House], fine: float
):
    house = house_factory(("a", "b"), actuator=Actuator.THERMAL, travel_s=180.0)
    fitted = replace(house, emitters=tuple(replace(e, dead_s=fine) for e in house.emitters))
    check_house(fitted, DT)


def test_an_emitter_has_no_dead_time_unless_given_one(house_factory: Callable[..., House]):
    assert all(e.dead_s == 0.0 for e in house_factory(("a", "b")).emitters)


@pytest.mark.parametrize("fine", [0.0, 60.0, 600.0])
def test_check_house_accepts_an_overrun_of_zero_or_more(
    house_factory: Callable[..., House], fine: float
):
    house = house_factory(("a", "b"))
    check_house(replace(house, boiler=replace(house.boiler, overrun_s=fine)), DT)


def test_a_floor_is_fed_at_the_mixing_limit(house_factory: Callable[..., House]):
    base = house_factory(("a",))
    floor = replace(
        base.emitters[0],
        kind=EmitterKind.FLOOR,
        supply_max_c=35.0,
        flow_w_k=100.0,
        capacity_j_k=1.0e9,
        actuator=Actuator.DIRECT,
    )
    house = replace(base, boiler=replace(base.boiler, water_j_k=1.0e9), emitters=(floor,))
    physics = initial_physics(house)
    physics.water_c = 60.0
    physics.emitters_c["a_em"] = 25.0
    flows = step_physics(house, physics, _full(house, 1.0), 0.0, 0.0, 0.0, DT)
    assert flows.drawn_w == pytest.approx(100.0 * (35.0 - 25.0), rel=0.01)


def test_the_burner_starts_at_the_bottom_of_its_band_and_stops_at_the_top():
    boiler = Boiler()  # flow 60, band ±5, 24 kW, minimum 7.2 kW
    burner = Burner()
    assert burner_step(boiler, burner, True, 55.5) == 0.0  # above the bottom: not yet
    assert (burner.on, burner.starts) == (False, 0)
    assert burner_step(boiler, burner, True, 55.0) == pytest.approx(24000.0)  # at it: a start
    assert (burner.on, burner.starts) == (True, 1)
    assert burner_step(boiler, burner, True, 60.0) == pytest.approx(12000.0)  # 24000 × 5 / 10
    assert burner_step(boiler, burner, True, 64.9) > 0.0
    assert burner_step(boiler, burner, True, 65.0) == 0.0  # at the top: off
    assert burner.on is False
    assert burner.starts == 1


def test_the_burner_stops_when_the_call_ends_and_never_starts_uncalled():
    boiler = Boiler()
    burner = Burner()
    assert burner_step(boiler, burner, False, 40.0) == 0.0
    assert burner.starts == 0
    burner_step(boiler, burner, True, 50.0)
    assert burner.on is True
    assert burner_step(boiler, burner, False, 50.0) == 0.0
    assert burner.on is False


def test_the_burner_never_runs_under_its_minimum():
    boiler = Boiler()
    burner = Burner()
    burner_step(boiler, burner, True, 50.0)
    for water_c in (55.0, 58.0, 60.0, 62.0, 63.5, 64.0, 64.9):
        power = burner_step(boiler, burner, True, water_c)
        assert boiler.min_w <= power <= boiler.max_w, water_c
    # By hand at 63 °C: 24000 × 2 / 10 = 4800 W, raised to the minimum.
    assert burner_step(boiler, burner, True, 63.0) == pytest.approx(7200.0)


def test_called_with_every_valve_shut_the_burner_cycles_into_the_bypass(
    house_factory: Callable[..., House],
):
    house = house_factory()
    boiler = house.boiler
    physics = initial_physics(house)
    physics.water_c = 50.0
    burner = Burner()
    powers: list[float] = []
    hottest = 0.0
    t = 0.0
    while t < 3 * 3600.0:
        power = burner_step(boiler, burner, True, physics.water_c)
        flows = step_physics(house, physics, _full(house, 0.0), power, 15.0, t, DT)
        assert flows.open_zones == frozenset()
        powers.append(power)
        hottest = max(hottest, physics.water_c)
        t += DT
    assert burner.starts >= 2  # a start, a burn to the top of the band, a rest, a second start
    assert any(p == 0.0 for p in powers)
    assert all(p == 0.0 or p >= boiler.min_w for p in powers)
    assert hottest < boiler.flow_c + boiler.band_k + 1.0  # an overshoot of under a kelvin


# --- the outdoor temperature ---------------------------------------------------------------


def test_outdoor_without_noise_is_the_days_sine():
    weather = Weather("test", mean_c=-8.0, amplitude_c=4.0, coldest_h=5.0, noise_k=0.0)
    outdoor = Outdoor(weather, random.Random("1:h:outdoor"))
    series = {}
    t = 0.0
    while t <= 86400.0:
        series[t] = outdoor.at(t, DT)
        t += DT
    assert series[5 * 3600.0] == pytest.approx(-12.0, abs=1e-9)  # the minimum at 05:00
    assert series[17 * 3600.0] == pytest.approx(-4.0, abs=1e-9)  # the maximum 12 h later
    assert series[11 * 3600.0] == pytest.approx(-8.0, abs=1e-9)  # the mean a quarter day on
    assert min(series.values()) == pytest.approx(-12.0, abs=1e-9)


def test_outdoor_noise_is_seeded_and_bounded():
    weather = Weather("test", mean_c=7.0, amplitude_c=4.0, coldest_h=5.0, noise_k=0.3)

    def day(seed: str) -> list[float]:
        outdoor = Outdoor(weather, random.Random(seed))
        return [outdoor.at(t * DT, DT) for t in range(8640)]

    same, again, other = day("1:h:outdoor"), day("1:h:outdoor"), day("2:h:outdoor")
    assert same == again
    assert same != other
    clean = Outdoor(replace(weather, noise_k=0.0), random.Random("x"))
    for t, value in enumerate(same):
        assert abs(value - clean.at(t * DT, DT)) < 3.0  # ten times the noise: a runaway only


# --- the checks ----------------------------------------------------------------------------

Mutate = Callable[[House], House]


def _space(**changes: object) -> Mutate:
    return lambda h: replace(h, spaces=(replace(h.spaces[0], **changes), *h.spaces[1:]))


def _emitter(**changes: object) -> Mutate:
    return lambda h: replace(h, emitters=(replace(h.emitters[0], **changes), *h.emitters[1:]))


def _zone(**changes: object) -> Mutate:
    return lambda h: replace(h, zones=(replace(h.zones[0], **changes), *h.zones[1:]))


def _tpi(**changes: object) -> Mutate:
    return lambda h: replace(
        h, zones=(replace(h.zones[0], tpi=replace(h.zones[0].tpi, **changes)), *h.zones[1:])
    )


def _boiler(**changes: object) -> Mutate:
    return lambda h: replace(h, boiler=replace(h.boiler, **changes))


REFUSED: list[tuple[str, Mutate, str, str]] = []
"""(id, how to spoil a two-zone house, a regex for the object's name in the message, a regex for
the field). The message is "<object> '<name>': <field> = <value!r> — <why>" (§6.1)."""
for _field in ("capacity_j_k", "area_m2", "loss_w_k"):
    for _bad in BAD_NUMBERS:
        REFUSED.append((f"space.{_field}={_bad}", _space(**{_field: _bad}), "a", _field))
for _field in ("nominal_w", "nominal_dt_k", "capacity_j_k", "flow_w_k"):
    for _bad in BAD_NUMBERS:
        REFUSED.append((f"emitter.{_field}={_bad}", _emitter(**{_field: _bad}), "a_em", _field))
for _bad in (0.9, 1.7, math.nan, math.inf):
    REFUSED.append((f"emitter.exponent={_bad}", _emitter(exponent=_bad), "a_em", "exponent"))
for _bad in (0.0, -1.0, math.nan):
    REFUSED.append((f"emitter.travel_s={_bad}", _emitter(travel_s=_bad), "a_em", "travel_s"))
for _bad in BAD_NUMBERS:
    REFUSED.append((f"zone.cycle_s={_bad}", _zone(cycle_s=_bad), "a", "cycle_s"))
for _bad in (-0.1, 1.0, 1.5, math.nan, math.inf):
    REFUSED.append((f"zone.threshold={_bad}", _zone(threshold=_bad), "a", "threshold"))
for _bad in (3.0, 0.5, -1.0, math.nan):
    REFUSED.append((f"zone.weight={_bad}", _zone(weight=_bad), "a", "weight"))
for _bad in (0.0, -0.1, 1.5, math.nan):
    REFUSED.append((f"tpi.max_on_percent={_bad}", _tpi(max_on_percent=_bad), "a", "max_on_percent"))
REFUSED += [
    ("space.gains_w<0", _space(gains_w=-1.0), "a", "gains_w"),
    ("space.gains_w=nan", _space(gains_w=math.nan), "a", "gains_w"),
    ("space.window_w_k<0", _space(window_w_k=-1.0), "a", "window_w_k"),
    ("gain pulse<0", _space(gain_pulses=(Pulse(6.0, 1.0, -5.0),)), "a", "value"),
    ("gain pulse length<0", _space(gain_pulses=(Pulse(6.0, -1.0, 5.0),)), "a", "length_h"),
    ("airing<0", _space(airings=(Pulse(6.0, 1.0, -10.0),)), "a", "value"),
    ("airing nan", _space(airings=(Pulse(6.0, 1.0, math.nan),)), "a", "value"),
    ("boiler min>max", _boiler(min_w=30000.0), "boiler", "min_w"),
    ("boiler max=nan", _boiler(max_w=math.nan), "boiler", "max_w"),
    ("unknown space of an emitter", _emitter(space="ghost"), "a_em", "space"),
    ("unknown space of a zone", _zone(space="ghost"), "a", "space"),
    ("unknown emitter of a zone", _zone(emitters=("ghost",)), "a", "ghost"),
    ("a zone without emitters", _zone(emitters=()), "a", "emitters"),
    (
        "a switch zone on a TRV",
        _zone(device=Device.SWITCH, threshold=0.0),
        "a",
        "actuator|device",
    ),
    (
        "a duplicate space",
        lambda h: replace(h, spaces=(*h.spaces, h.spaces[0])),
        "a",
        "name",
    ),
    (
        "a duplicate emitter",
        lambda h: replace(h, emitters=(*h.emitters, h.emitters[0])),
        "a_em",
        "name",
    ),
    (
        "a duplicate zone",
        lambda h: replace(h, zones=(*h.zones, h.zones[0])),
        "a",
        "name",
    ),
    (
        "a self-coupling",
        lambda h: replace(h, couplings=(Coupling("a", "a", 10.0),)),
        "a",
        "",
    ),
    (
        "a coupling to a ghost",
        lambda h: replace(h, couplings=(Coupling("a", "ghost", 10.0),)),
        "ghost",
        "",
    ),
    (
        "a negative coupling",
        lambda h: replace(h, couplings=(Coupling("a", "b", -1.0),)),
        "a|b",
        "h_w_k",
    ),
    (
        "a coupling of nan",
        lambda h: replace(h, couplings=(Coupling("a", "b", math.nan),)),
        "a|b",
        "h_w_k",
    ),
    (
        "an unknown group member",
        lambda h: replace(h, groups=(("a", "ghost"),)),
        "ghost",
        "",
    ),
]
del _field, _bad


@pytest.mark.parametrize(
    ("spoil", "name", "field"),
    [pytest.param(spoil, name, field, id=case) for case, spoil, name, field in REFUSED],
)
def test_check_house_refuses_and_names_the_object_and_the_field(
    house_factory: Callable[..., House], spoil: Mutate, name: str, field: str
):
    house = spoil(house_factory(("a", "b")))
    with pytest.raises(SimConfigError) as caught:
        check_house(house, DT)
    message = str(caught.value)
    assert re.search(name, message), message
    assert re.search(field, message), message


def test_check_house_refuses_an_emitter_in_two_zones(house_factory: Callable[..., House]):
    house = house_factory(("a", "b"))
    shared = replace(house, zones=(house.zones[0], replace(house.zones[1], emitters=("a_em",))))
    with pytest.raises(SimConfigError, match="a_em"):
        check_house(shared, DT)


def test_check_house_refuses_a_switch_zone_with_two_relays(house_factory: Callable[..., House]):
    base = house_factory(actuator=Actuator.THERMAL, travel_s=180.0)
    second = replace(base.emitters[0], name="a_em2")
    switch = replace(base.zones[0], device=Device.SWITCH, threshold=0.0)
    one_relay = replace(base, zones=(switch,))
    check_house(one_relay, DT)  # one relay on a thermal actuator is what a switch zone is
    two_relays = replace(
        base,
        emitters=(*base.emitters, second),
        zones=(replace(switch, emitters=("a_em", "a_em2")),),
    )
    with pytest.raises(SimConfigError, match=r"a_em2|emitters"):
        check_house(two_relays, DT)


@pytest.mark.parametrize("dt_s", [1.0, 5.0, 10.0])
def test_check_house_accepts_a_valid_house_at_a_fine_step(
    house_factory: Callable[..., House], dt_s: float
):
    check_house(house_factory(("a", "b"), couplings=(Coupling("a", "b", 30.4),)), dt_s)


@pytest.mark.parametrize("exponent", [1.0, 1.6])
def test_check_house_accepts_the_exponent_limits(
    house_factory: Callable[..., House], exponent: float
):
    check_house(_emitter(exponent=exponent)(house_factory()), DT)


@pytest.mark.parametrize("threshold", [0.0, 0.99])
def test_check_house_accepts_the_threshold_limits(
    house_factory: Callable[..., House], threshold: float
):
    check_house(house_factory(threshold=threshold), DT)


@pytest.mark.parametrize("weight", [0.0, 1.0, 2.0])
def test_check_house_accepts_the_weights(house_factory: Callable[..., House], weight: float):
    check_house(house_factory(weight=weight), DT)


@pytest.mark.parametrize("max_on_percent", [0.3, 1.0])
def test_check_house_accepts_a_max_on_percent_in_range(
    house_factory: Callable[..., House], max_on_percent: float
):
    check_house(_tpi(max_on_percent=max_on_percent)(house_factory()), DT)


def test_check_house_accepts_a_direct_actuator_without_travel(
    house_factory: Callable[..., House],
):
    check_house(house_factory(actuator=Actuator.DIRECT, travel_s=0.0), DT)


@pytest.mark.parametrize("dt_s", [0.0, -10.0, math.nan, math.inf, 1.0e6])
def test_check_house_refuses_a_step_that_is_not_stable(
    house_factory: Callable[..., House], dt_s: float
):
    with pytest.raises(SimConfigError, match="dt_s"):
        check_house(house_factory(), dt_s)


def test_a_step_of_an_hour_is_over_half_of_any_time_constant(
    house_factory: Callable[..., House],
):
    # The water node (125 kJ/K over a few hundred W/K) answers in minutes, not hours.
    check_house(house_factory(), 10.0)
    with pytest.raises(SimConfigError, match="dt_s"):
        check_house(house_factory(), 3600.0)


GOOD_WEATHER = Weather("w", mean_c=7.0, amplitude_c=4.0, coldest_h=5.0, noise_k=0.3)


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"mean_c": math.nan}, "mean_c"),
        ({"mean_c": math.inf}, "mean_c"),
        ({"amplitude_c": math.nan}, "amplitude_c"),
        ({"amplitude_c": -0.1}, "amplitude_c"),
        ({"coldest_h": -1.0}, "coldest_h"),
        ({"coldest_h": 24.0}, "coldest_h"),
        ({"coldest_h": 30.0}, "coldest_h"),
        ({"coldest_h": math.nan}, "coldest_h"),
        ({"noise_k": -0.3}, "noise_k"),
        ({"noise_k": math.nan}, "noise_k"),
    ],
)
def test_check_weather_refuses(changes: dict[str, float], field: str):
    with pytest.raises(SimConfigError) as caught:
        check_weather(replace(GOOD_WEATHER, **changes))
    assert field in str(caught.value)
    assert "'w'" in str(caught.value)


@pytest.mark.parametrize(
    "changes",
    [{}, {"amplitude_c": 0.0}, {"coldest_h": 0.0}, {"coldest_h": 23.99}, {"noise_k": 0.0}],
)
def test_check_weather_accepts(changes: dict[str, float]):
    check_weather(replace(GOOD_WEATHER, **changes))


# --- the TPI tuning ------------------------------------------------------------------------

FLAT = Weather("flat", mean_c=0.0, amplitude_c=0.0, coldest_h=5.0, noise_k=0.0)


@pytest.mark.parametrize(
    ("gains_w", "offset_k"),
    [
        (0.0, None),  # the default offset
        (100.0, None),
        (0.0, 0.0),
        (100.0, 0.0),
        (0.0, -0.15),  # warm, as D-24's b_warm and c_warm
        (100.0, -0.15),
        (0.0, 0.35),  # short, as D-24's a_cold
    ],
)
def test_tuned_tpi_holds_the_setpoint_less_the_offset_at_the_mean_temperature(
    house_factory: Callable[..., House], gains_w: float, offset_k: float | None
):
    """The settled temperature is the setpoint less ``offset_k`` (default 0) at the tuned outdoor
    temperature. With TPI's own feedback (0.6 per kelvin) a mistuned command of a few hundredths
    moves the room by a few hundredths of a kelvin: 0.05 K is the tolerance."""
    base = house_factory(capacity_j_k=3.0e5, gains_w=gains_w)
    house = tune_tpi(base, FLAT) if offset_k is None else tune_tpi(base, FLAT, offset_k=offset_k)
    zone, emitter = house.zones[0], house.emitters[0]
    assert zone.tpi.coef_ext > 0.0
    physics = initial_physics(house)
    burner = Burner()
    room: list[float] = []
    t = 0.0
    while t < 40 * 3600.0:
        percent = tpi_percent(zone.setpoint_c, physics.spaces_c["a"], FLAT.mean_c, zone.tpi)
        power = burner_step(house.boiler, burner, True, physics.water_c)
        step_physics(
            house,
            physics,
            {emitter.name: valve_command(percent, zone.threshold)},
            power,
            FLAT.mean_c,
            t,
            DT,
        )
        room.append(physics.spaces_c["a"])
        t += DT
    last_six_hours = room[-2160:]
    settled = sum(last_six_hours) / len(last_six_hours)
    assert settled == pytest.approx(zone.setpoint_c - (offset_k or 0.0), abs=0.05)


def test_a_warm_offset_needs_more_outdoor_coefficient_and_a_short_one_less(
    house_factory: Callable[..., House],
):
    """Holding the room warmer takes more heat, so more of the outdoor term; short, less."""
    base = house_factory(capacity_j_k=3.0e5)
    warm = tune_tpi(base, FLAT, offset_k=-0.15).zones[0].tpi.coef_ext
    level = tune_tpi(base, FLAT).zones[0].tpi.coef_ext
    short = tune_tpi(base, FLAT, offset_k=0.35).zones[0].tpi.coef_ext
    assert warm > level > short > 0.0


def test_tune_tpi_refuses_a_target_the_proportional_term_alone_overshoots(
    house_factory: Callable[..., House],
):
    """With 100 W of gains, the 0.35 K short the proportional term gives (0.6 × 0.35 = 0.21)
    already exceeds the command that holds that room (about 0.2): the outdoor coefficient would
    have to be negative. The target cannot be met, so nothing is tuned and the zone is named."""
    base = house_factory(capacity_j_k=3.0e5, gains_w=100.0)
    tune_tpi(base, FLAT, offset_k=0.0)  # the same house holds its setpoint
    with pytest.raises(SimConfigError) as caught:
        tune_tpi(base, FLAT, offset_k=0.35)
    assert "'a'" in str(caught.value)
    assert "0.35" in str(caught.value)


def test_tune_tpi_refuses_a_need_over_the_zones_own_cap(house_factory: Callable[..., House]):
    base = house_factory(capacity_j_k=3.0e5)
    capped = replace(
        base, zones=(replace(base.zones[0], tpi=replace(base.zones[0].tpi, max_on_percent=0.05)),)
    )
    tune_tpi(base, FLAT)  # the same house without the cap can be held
    with pytest.raises(SimConfigError, match="'a'"):
        tune_tpi(capped, FLAT, offset_k=0.0)


@pytest.mark.parametrize("offset_k", [math.nan, math.inf, -math.inf])
def test_tune_tpi_refuses_an_offset_that_is_no_number(
    house_factory: Callable[..., House], offset_k: float
):
    with pytest.raises(ValueError):  # noqa: PT011 - SimConfigError or its base, the plan names none
        tune_tpi(house_factory(), FLAT, offset_k=offset_k)


def test_tune_tpi_leaves_everything_but_the_coefficient_alone(
    house_factory: Callable[..., House],
):
    house = house_factory()
    tuned = tune_tpi(house, FLAT)
    assert tuned.spaces == house.spaces
    assert tuned.emitters == house.emitters
    assert tuned.boiler == house.boiler
    changed = replace(tuned.zones[0], tpi=house.zones[0].tpi)
    assert changed == house.zones[0]


def test_tune_tpi_refuses_a_zone_that_cannot_be_held(house_factory: Callable[..., House]):
    # 21 K × 20 W/K = 420 W of loss against an emitter of 100 W at ΔT 50 K: a command over 1.
    weak = house_factory(nominal_w=100.0)
    with pytest.raises(SimConfigError, match="'a'"):
        tune_tpi(weak, FLAT)


def test_tune_tpi_leaves_a_pi_zone_alone(house_factory: Callable[..., House]):
    house = house_factory(algorithm=Algorithm.PI)
    assert tune_tpi(house, FLAT).zones == house.zones
