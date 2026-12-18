"""The physics of a small house, its configuration and its checks.

A **space** is one node (capacity, loss to outdoors, couplings to other spaces, gains); an
**emitter** (a radiator or a floor slab) is one node between the water and its space; the boiler's
**water** is one node. Explicit Euler at the runner's step, which ``check_house`` keeps under half
the smallest time constant. Energy is conserved by construction: every transfer leaves one node
and enters another by the same amount.

Own model; the numbers' bases are in the plan (Hart-Davis et al. 2024 for the walls and the
radiator exponent, EN 442 / EN 1264 orders for the emitters, a boiler of 24 kW with a 30 %
minimum). Every number is a draft until the simulator has run.
"""

from __future__ import annotations

import math
import random
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum

COLD_WATER_C = 15.0
"""The ambient the boiler's water loses heat to, °C."""
DESIGN_OUTDOOR_C = -12.0
"""The outdoor temperature an emitter is sized for, °C."""
RADIATOR_DESIGN_DT_K = 34.0
"""Design mean water 55 °C over a room at 21 °C."""
RADIATOR_SUPPLY_DT_K = 5.0
"""Design drop from the supply (60 °C) to the radiator's mean water."""
RADIATOR_NOMINAL_DT_K = 50.0
"""EN 442's nominal temperature difference."""
FLOOR_DESIGN_DT_K = 7.0
"""Design slab 28 °C over a room at 21 °C; also the supply drop at design (35 → 28 °C)."""
FLOOR_SUPPLY_MAX_C = 35.0
"""The mixing limit of a floor's supply, °C."""
RADIATOR_EXPONENT = 1.3
FLOOR_EXPONENT = 1.1
RADIATOR_J_K_PER_W = 100.0
"""A radiator's capacity, J/K per watt of nominal output."""
FLOOR_J_K_PER_M2 = 120000.0
"""A floor slab's capacity, J/K per m² of floor (a 60 mm screed)."""
SPACE_J_K_PER_M2 = 150000.0
"""A space's effective capacity, J/K per m² of floor (ISO 13790 order, assumed)."""
SPACE_LOSS_W_K_PER_M2 = 2.0


class SimConfigError(ValueError):
    """A wrong configuration: ``<object> '<name>': <field> = <value!r> — <why>``."""


class EmitterKind(StrEnum):
    RADIATOR = "radiator"
    FLOOR = "floor"


class Actuator(StrEnum):
    TRV = "trv"
    """A motorised valve head: moves at 1 / ``travel_s`` per second."""
    THERMAL = "thermal"
    """A thermal (wax) actuator: its state rises by 1 / (``dead_s`` + ``travel_s``) per second
    while the relay powers it and falls at the same rate while not; water flows only above the
    share ``dead_s`` / (``dead_s`` + ``travel_s``) of the state, so a pulse shorter than
    ``dead_s`` passes none and a short one opens it only partly."""
    DIRECT = "direct"
    """Follows the command at once."""


class Device(StrEnum):
    VALVE = "valve"
    SWITCH = "switch"


class Algorithm(StrEnum):
    TPI = "tpi"
    PI = "pi"


@dataclass(frozen=True, slots=True)
class Pulse:
    """A daily pulse: from ``start_h`` for ``length_h`` hours, ``value`` W (gains) or W/K
    (airing)."""

    start_h: float
    length_h: float
    value: float


@dataclass(frozen=True, slots=True)
class Space:
    name: str
    area_m2: float
    capacity_j_k: float
    loss_w_k: float
    gains_w: float = 0.0
    gain_pulses: tuple[Pulse, ...] = ()
    airings: tuple[Pulse, ...] = ()
    window_w_k: float = 0.0


@dataclass(frozen=True, slots=True)
class Coupling:
    a: str
    b: str
    h_w_k: float


@dataclass(frozen=True, slots=True)
class Emitter:
    name: str
    space: str
    kind: EmitterKind
    nominal_w: float
    nominal_dt_k: float
    exponent: float
    capacity_j_k: float
    flow_w_k: float
    actuator: Actuator
    travel_s: float
    supply_max_c: float | None = None
    stuck: bool = False
    dead_s: float = 0.0
    """A thermal actuator's dead time before its stroke ``travel_s``; 0 for any other."""


@dataclass(frozen=True, slots=True)
class TpiSettings:
    coef_int: float = 0.6
    coef_ext: float = 0.01
    min_on_s: float = 10.0
    max_on_percent: float | None = None


@dataclass(frozen=True, slots=True)
class PiSettings:
    kp: float = 0.4
    ti_s: float = 10800.0
    tt_s: float = 3600.0
    deadband_k: float = 0.2
    deadband_speed: float = 0.1
    hold: bool = False


@dataclass(frozen=True, slots=True)
class Zone:
    name: str
    space: str
    emitters: tuple[str, ...]
    device: Device
    algorithm: Algorithm
    cycle_s: float
    device_power_w: float
    setpoint_c: float = 21.0
    threshold: float = 0.0
    weight: float = 1.0
    broken: bool = False
    tpi: TpiSettings = TpiSettings()
    pi: PiSettings = PiSettings()
    target_offset_k: float | None = 0.0
    """The shortfall ``tune_tpi`` aims at (the settled temperature is setpoint − this); None: the
    zone keeps its own coefficients and is not tuned."""
    tune_outdoor_c: float | None = None
    """The outdoor temperature ``tune_tpi`` solves this zone at; None: the weather's mean."""


@dataclass(frozen=True, slots=True)
class Boiler:
    max_w: float = 24000.0
    min_w: float = 7200.0
    flow_c: float = 60.0
    band_k: float = 5.0
    water_j_k: float = 125000.0
    loss_w_k: float = 5.0
    efficiency: float = 0.9
    start_loss_s: float = 2.5
    overrun_s: float = 180.0
    """How long the pump runs on after the boiler is called no more and the burner has stopped."""


@dataclass(frozen=True, slots=True)
class Weather:
    name: str
    mean_c: float
    amplitude_c: float
    coldest_h: float = 5.0
    noise_k: float = 0.3


@dataclass(frozen=True, slots=True)
class House:
    name: str
    description: str
    spaces: tuple[Space, ...]
    couplings: tuple[Coupling, ...]
    emitters: tuple[Emitter, ...]
    zones: tuple[Zone, ...]
    groups: tuple[tuple[str, ...], ...] = ()
    boiler: Boiler = Boiler()


# --- checks -------------------------------------------------------------------------------


def _fault(kind: str, name: str, field: str, value: object, why: str) -> SimConfigError:
    return SimConfigError(f"{kind} '{name}': {field} = {value!r} — {why}")


def _is_number(value: object) -> bool:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return False
    try:
        return math.isfinite(float(value))
    except OverflowError:
        return False


def _positive(kind: str, name: str, field: str, value: object) -> None:
    if not _is_number(value) or float(value) <= 0.0:  # type: ignore[arg-type]
        raise _fault(kind, name, field, value, "must be a positive finite number")


def _non_negative(kind: str, name: str, field: str, value: object) -> None:
    if not _is_number(value) or float(value) < 0.0:  # type: ignore[arg-type]
        raise _fault(kind, name, field, value, "must be a finite number, not negative")


def _finite(kind: str, name: str, field: str, value: object) -> None:
    if not _is_number(value):
        raise _fault(kind, name, field, value, "must be a finite number")


def _unique(kind: str, names: list[str]) -> None:
    seen: set[str] = set()
    for name in names:
        if name in seen:
            raise _fault(kind, name, "name", name, "duplicate name")
        seen.add(name)


def _check_pulses(kind: str, name: str, field: str, pulses: tuple[Pulse, ...]) -> None:
    for pulse in pulses:
        label = f"{field}.start_h"
        if not _is_number(pulse.start_h) or not 0.0 <= pulse.start_h < 24.0:
            raise _fault(kind, name, label, pulse.start_h, "must be in [0, 24)")
        if not _is_number(pulse.length_h) or not 0.0 < pulse.length_h <= 24.0:
            raise _fault(kind, name, f"{field}.length_h", pulse.length_h, "must be in (0, 24]")
        _non_negative(kind, name, f"{field}.value", pulse.value)


def _check_space(space: Space) -> None:
    _positive("space", space.name, "area_m2", space.area_m2)
    _positive("space", space.name, "capacity_j_k", space.capacity_j_k)
    _positive("space", space.name, "loss_w_k", space.loss_w_k)
    _non_negative("space", space.name, "gains_w", space.gains_w)
    _non_negative("space", space.name, "window_w_k", space.window_w_k)
    _check_pulses("space", space.name, "gain_pulses", space.gain_pulses)
    _check_pulses("space", space.name, "airings", space.airings)


def _check_emitter(emitter: Emitter, spaces: set[str]) -> None:
    name = emitter.name
    if emitter.space not in spaces:
        raise _fault("emitter", name, "space", emitter.space, "unknown space")
    _positive("emitter", name, "nominal_w", emitter.nominal_w)
    _positive("emitter", name, "nominal_dt_k", emitter.nominal_dt_k)
    if not _is_number(emitter.exponent) or not 1.0 <= emitter.exponent <= 1.6:
        raise _fault("emitter", name, "exponent", emitter.exponent, "must be in [1.0, 1.6]")
    _positive("emitter", name, "capacity_j_k", emitter.capacity_j_k)
    _positive("emitter", name, "flow_w_k", emitter.flow_w_k)
    if emitter.actuator is Actuator.DIRECT:
        _non_negative("emitter", name, "travel_s", emitter.travel_s)
    else:
        _positive("emitter", name, "travel_s", emitter.travel_s)
    _non_negative("emitter", name, "dead_s", emitter.dead_s)
    if emitter.supply_max_c is not None:
        _finite("emitter", name, "supply_max_c", emitter.supply_max_c)


def _check_zone(zone: Zone, house: House, emitters: dict[str, Emitter]) -> None:
    name = zone.name
    if zone.space not in {space.name for space in house.spaces}:
        raise _fault("zone", name, "space", zone.space, "unknown space")
    if not zone.emitters:
        raise _fault("zone", name, "emitters", zone.emitters, "a zone needs an emitter")
    for emitter_name in zone.emitters:
        emitter = emitters.get(emitter_name)
        if emitter is None:
            raise _fault("zone", name, "emitters", emitter_name, "unknown emitter")
        if emitter.space != zone.space:
            raise _fault("zone", name, "emitters", emitter_name, "the emitter is in another space")
    _positive("zone", name, "cycle_s", zone.cycle_s)
    _positive("zone", name, "device_power_w", zone.device_power_w)
    _finite("zone", name, "setpoint_c", zone.setpoint_c)
    if not _is_number(zone.threshold) or not 0.0 <= zone.threshold < 1.0:
        raise _fault("zone", name, "threshold", zone.threshold, "must be in [0, 1)")
    if not _is_number(zone.weight) or zone.weight not in (0.0, 1.0, 2.0):
        raise _fault("zone", name, "weight", zone.weight, "must be 0, 1 or 2")
    if zone.device is Device.SWITCH:
        if len(zone.emitters) != 1:
            raise _fault(
                "zone", name, "emitters", zone.emitters, "a switch zone has exactly one relay"
            )
        if emitters[zone.emitters[0]].actuator is Actuator.TRV:
            raise _fault("zone", name, "device", zone.device, "a switch zone cannot drive a TRV")
    if zone.target_offset_k is not None:
        _finite("zone", name, "target_offset_k", zone.target_offset_k)
    if zone.tune_outdoor_c is not None:
        _finite("zone", name, "tune_outdoor_c", zone.tune_outdoor_c)
    _non_negative("zone", name, "tpi.coef_int", zone.tpi.coef_int)
    _non_negative("zone", name, "tpi.coef_ext", zone.tpi.coef_ext)
    _non_negative("zone", name, "tpi.min_on_s", zone.tpi.min_on_s)
    cap = zone.tpi.max_on_percent
    if cap is not None and (not _is_number(cap) or not 0.0 < cap <= 1.0):
        raise _fault("zone", name, "tpi.max_on_percent", cap, "must be in (0, 1]")
    _positive("zone", name, "pi.kp", zone.pi.kp)
    _positive("zone", name, "pi.ti_s", zone.pi.ti_s)
    _positive("zone", name, "pi.tt_s", zone.pi.tt_s)
    _non_negative("zone", name, "pi.deadband_k", zone.pi.deadband_k)
    if not _is_number(zone.pi.deadband_speed) or not 0.0 <= zone.pi.deadband_speed <= 1.0:
        raise _fault("zone", name, "pi.deadband_speed", zone.pi.deadband_speed, "must be in [0, 1]")


def _check_boiler(house: House) -> None:
    boiler = house.boiler
    name = house.name
    _positive("boiler", name, "max_w", boiler.max_w)
    _positive("boiler", name, "min_w", boiler.min_w)
    if boiler.min_w > boiler.max_w:
        raise _fault("boiler", name, "min_w", boiler.min_w, "over max_w")
    _finite("boiler", name, "flow_c", boiler.flow_c)
    _positive("boiler", name, "band_k", boiler.band_k)
    _positive("boiler", name, "water_j_k", boiler.water_j_k)
    _non_negative("boiler", name, "loss_w_k", boiler.loss_w_k)
    _positive("boiler", name, "efficiency", boiler.efficiency)
    _non_negative("boiler", name, "start_loss_s", boiler.start_loss_s)
    _non_negative("boiler", name, "overrun_s", boiler.overrun_s)


def time_constants(house: House) -> list[tuple[str, float]]:
    """Each node's time constant, s, with the emitters' conductance linearized at nominal."""
    taus: list[tuple[str, float]] = []
    for space in house.spaces:
        conductance = space.loss_w_k + space.window_w_k
        conductance += max((pulse.value for pulse in space.airings), default=0.0)
        for coupling in house.couplings:
            if space.name in (coupling.a, coupling.b):
                conductance += coupling.h_w_k
        for emitter in house.emitters:
            if emitter.space == space.name:
                conductance += emitter.exponent * emitter.nominal_w / emitter.nominal_dt_k
        taus.append((f"space '{space.name}'", space.capacity_j_k / conductance))
    drawn = 0.0
    for emitter in house.emitters:
        drawn += emitter.flow_w_k
        conductance = emitter.flow_w_k + emitter.exponent * emitter.nominal_w / emitter.nominal_dt_k
        taus.append((f"emitter '{emitter.name}'", emitter.capacity_j_k / conductance))
    taus.append(("the boiler's water", house.boiler.water_j_k / (drawn + house.boiler.loss_w_k)))
    return taus


def check_house(house: House, dt_s: float) -> None:
    """Refuse a wrong house or step: raises ``SimConfigError`` on the first fault."""
    name = house.name
    _positive("house", name, "dt_s", dt_s)
    _unique("space", [space.name for space in house.spaces])
    _unique("emitter", [emitter.name for emitter in house.emitters])
    _unique("zone", [zone.name for zone in house.zones])
    for space in house.spaces:
        _check_space(space)
    spaces = {space.name for space in house.spaces}
    for coupling in house.couplings:
        label = f"{coupling.a}-{coupling.b}"
        for end in (coupling.a, coupling.b):
            if end not in spaces:
                raise _fault("coupling", label, "space", end, "unknown space")
        if coupling.a == coupling.b:
            raise _fault("coupling", label, "b", coupling.b, "a space coupled to itself")
        _non_negative("coupling", label, "h_w_k", coupling.h_w_k)
    for emitter in house.emitters:
        _check_emitter(emitter, spaces)
    emitters = {emitter.name: emitter for emitter in house.emitters}
    owner: dict[str, str] = {}
    for zone in house.zones:
        _check_zone(zone, house, emitters)
        for emitter_name in zone.emitters:
            if emitter_name in owner:
                raise _fault("emitter", emitter_name, "zone", zone.name, "an emitter in two zones")
            owner[emitter_name] = zone.name
    zone_names = {zone.name for zone in house.zones}
    for group in house.groups:
        for member in group:
            if member not in zone_names:
                raise _fault("group", ",".join(group), "member", member, "unknown zone")
    _check_boiler(house)
    for node, tau in time_constants(house):
        if dt_s > 0.5 * tau:
            raise _fault(
                "house", name, "dt_s", dt_s, f"over half the time constant of {node} ({tau:.0f} s)"
            )


def check_weather(weather: Weather) -> None:
    name = weather.name
    _finite("weather", name, "mean_c", weather.mean_c)
    _non_negative("weather", name, "amplitude_c", weather.amplitude_c)
    if not _is_number(weather.coldest_h) or not 0.0 <= weather.coldest_h < 24.0:
        raise _fault("weather", name, "coldest_h", weather.coldest_h, "must be in [0, 24)")
    _non_negative("weather", name, "noise_k", weather.noise_k)


# --- sizing -------------------------------------------------------------------------------


def design_emitter(
    name: str,
    space: Space,
    kind: EmitterKind,
    oversize: float,
    actuator: Actuator,
    travel_s: float,
    setpoint_c: float = 21.0,
    stuck: bool = False,
    dead_s: float = 0.0,
) -> Emitter:
    """An emitter sized as ``oversize`` times the space's design loss at −12 °C (its wall and
    ceiling loss, not its window, airing or neighbours): the design output at design
    temperatures; nominal output, flow conductance and capacity follow from it."""
    _positive("emitter", name, "oversize", oversize)
    design_w = oversize * space.loss_w_k * (setpoint_c - DESIGN_OUTDOOR_C)
    if kind is EmitterKind.RADIATOR:
        scale = math.pow(RADIATOR_NOMINAL_DT_K / RADIATOR_DESIGN_DT_K, RADIATOR_EXPONENT)
        nominal_w = design_w * scale
        return Emitter(
            name,
            space.name,
            kind,
            nominal_w,
            RADIATOR_NOMINAL_DT_K,
            RADIATOR_EXPONENT,
            RADIATOR_J_K_PER_W * nominal_w,
            design_w / RADIATOR_SUPPLY_DT_K,
            actuator,
            travel_s,
            None,
            stuck,
            dead_s,
        )
    return Emitter(
        name,
        space.name,
        kind,
        design_w,
        FLOOR_DESIGN_DT_K,
        FLOOR_EXPONENT,
        FLOOR_J_K_PER_M2 * space.area_m2,
        design_w / FLOOR_DESIGN_DT_K,
        actuator,
        travel_s,
        FLOOR_SUPPLY_MAX_C,
        stuck,
        dead_s,
    )


def design_output_w(emitter: Emitter, boiler: Boiler) -> float:
    """The emitter's output with its valve fully open, its room at 21 °C and the water at the
    boiler's flow temperature."""
    return steady_output_w(emitter, 1.0, 21.0, boiler.flow_c)


def steady_output_w(
    emitter: Emitter, flow_fraction_: float, room_c: float, water_c: float
) -> float:
    """The emitter's output once settled at a flow fraction, with the water at ``water_c``."""
    supply = water_c if emitter.supply_max_c is None else min(water_c, emitter.supply_max_c)
    gain = emitter.flow_w_k * flow_fraction_
    k = emitter.nominal_w / math.pow(emitter.nominal_dt_k, emitter.exponent)
    low, high = (room_c, supply) if supply > room_c else (supply, room_c)
    for _ in range(80):
        mid = 0.5 * (low + high)
        delta = mid - room_c
        out = k * math.copysign(math.pow(abs(delta), emitter.exponent), delta)
        if gain * (supply - mid) - out > 0.0:
            low = mid
        else:
            high = mid
    delta = 0.5 * (low + high) - room_c
    return k * math.copysign(math.pow(abs(delta), emitter.exponent), delta)


# --- weather ------------------------------------------------------------------------------


class Outdoor:
    """The day's sine plus a seeded noise smoothed over one hour (an AR(1) with the weather's
    standard deviation)."""

    def __init__(self, weather: Weather, rng: random.Random) -> None:
        self._weather = weather
        self._rng = rng
        self._noise = rng.gauss(0.0, weather.noise_k)

    def at(self, t_s: float, dt_s: float) -> float:
        """The outdoor temperature at ``t_s``; call once per step, in order."""
        weather = self._weather
        keep = math.exp(-dt_s / 3600.0)
        self._noise = keep * self._noise + math.sqrt(1.0 - keep * keep) * weather.noise_k * (
            self._rng.gauss(0.0, 1.0)
        )
        phase = 2.0 * math.pi * (t_s / 3600.0 - weather.coldest_h) / 24.0
        return weather.mean_c - weather.amplitude_c * math.cos(phase) + self._noise


# --- state --------------------------------------------------------------------------------


@dataclass(slots=True)
class Physics:
    spaces_c: dict[str, float]
    emitters_c: dict[str, float]
    water_c: float


def initial_physics(house: House) -> Physics:
    """Spaces at their setpoint, emitters at room temperature, the water at the flow temperature."""
    setpoint = {zone.space: zone.setpoint_c for zone in reversed(house.zones)}
    spaces = {space.name: setpoint.get(space.name, 21.0) for space in house.spaces}
    emitters = {emitter.name: spaces[emitter.space] for emitter in house.emitters}
    return Physics(spaces, emitters, house.boiler.flow_c)


@dataclass(frozen=True, slots=True)
class Flows:
    emitted_w: dict[str, float]
    """Each emitter's output into its space, W."""
    drawn_w: float
    """What the emitters drew from the water, W."""
    open_zones: frozenset[str]
    """The zones with a physically open emitter."""


def flow_fraction(position: float, cold_point: float, stuck: bool) -> float:
    """The share of full flow at a physical position: nothing up to the cold point, linear above
    it; a stuck valve passes nothing."""
    if stuck or position <= cold_point:
        return 0.0
    return min(1.0, (position - cold_point) / (1.0 - cold_point))


def pulse_active(pulse: Pulse, t_s: float) -> bool:
    """Whether a daily pulse is on at ``t_s`` (it may run across midnight)."""
    hour = (t_s / 3600.0) % 24.0
    end = pulse.start_h + pulse.length_h
    return pulse.start_h <= hour < end or (end > 24.0 and hour < end - 24.0)


class _Emitter:
    __slots__ = ("cap", "cold", "exponent", "flow", "k", "name", "space", "stuck", "supply", "zone")

    def __init__(self, emitter: Emitter, cold: float, zone: str) -> None:
        self.name = emitter.name
        self.space = emitter.space
        self.k = emitter.nominal_w / math.pow(emitter.nominal_dt_k, emitter.exponent)
        self.exponent = emitter.exponent
        self.flow = emitter.flow_w_k
        self.cap = emitter.capacity_j_k
        self.supply = emitter.supply_max_c
        self.cold = cold
        self.stuck = emitter.stuck
        self.zone = zone


class _Tables:
    """What ``step_physics`` reads about a house, laid out once."""

    def __init__(self, house: House) -> None:
        self.house = house
        owner = {name: zone for zone in house.zones for name in zone.emitters}
        self.emitters = [
            _Emitter(
                emitter,
                owner[emitter.name].threshold if emitter.name in owner else 0.0,
                owner[emitter.name].name if emitter.name in owner else "",
            )
            for emitter in house.emitters
        ]
        self.spaces = house.spaces
        self.couplings = house.couplings
        self.boiler = house.boiler


_TABLES: dict[int, _Tables] = {}


def _tables(house: House) -> _Tables:
    cached = _TABLES.get(id(house))
    if cached is not None and cached.house is house:
        return cached
    if len(_TABLES) >= 64:
        _TABLES.clear()
    tables = _Tables(house)
    _TABLES[id(house)] = tables
    return tables


def step_physics(
    house: House,
    physics: Physics,
    positions: Mapping[str, float],
    burner_w: float,
    outdoor: float,
    t_s: float,
    dt_s: float,
    pump: bool = True,
) -> Flows:
    """Advance the house by ``dt_s`` (mutates ``physics``): the emitters' physical positions, the
    burner's output and the outdoor temperature are what the step is given. With the pump off no
    water reaches the emitters, whatever their valves."""
    tables = _tables(house)
    spaces_c, emitters_c = physics.spaces_c, physics.emitters_c
    water = physics.water_c
    heat_in: dict[str, float] = {space.name: 0.0 for space in tables.spaces}
    emitted: dict[str, float] = {}
    open_zones: set[str] = set()
    drawn = 0.0
    new_emitters: dict[str, float] = {}
    for emitter in tables.emitters:
        fraction = flow_fraction(positions.get(emitter.name, 0.0), emitter.cold, emitter.stuck)
        if not pump:
            fraction = 0.0
        if fraction > 0.0 and emitter.zone:
            open_zones.add(emitter.zone)
        supply = water if emitter.supply is None or water < emitter.supply else emitter.supply
        temperature = emitters_c[emitter.name]
        delta = temperature - spaces_c[emitter.space]
        output = emitter.k * math.copysign(math.pow(abs(delta), emitter.exponent), delta)
        feed = emitter.flow * fraction * (supply - temperature)
        new_emitters[emitter.name] = temperature + dt_s * (feed - output) / emitter.cap
        heat_in[emitter.space] += output
        emitted[emitter.name] = output
        drawn += feed
    for coupling in tables.couplings:
        flow = coupling.h_w_k * (spaces_c[coupling.a] - spaces_c[coupling.b])
        heat_in[coupling.a] -= flow
        heat_in[coupling.b] += flow
    new_spaces: dict[str, float] = {}
    for space in tables.spaces:
        temperature = spaces_c[space.name]
        loss = space.loss_w_k + space.window_w_k
        for airing in space.airings:
            if pulse_active(airing, t_s):
                loss += airing.value
        gains = space.gains_w
        for pulse in space.gain_pulses:
            if pulse_active(pulse, t_s):
                gains += pulse.value
        net = heat_in[space.name] - loss * (temperature - outdoor) + gains
        new_spaces[space.name] = temperature + dt_s * net / space.capacity_j_k
    boiler = tables.boiler
    water_net = burner_w - drawn - boiler.loss_w_k * (water - COLD_WATER_C)
    physics.water_c = water + dt_s * water_net / boiler.water_j_k
    spaces_c.update(new_spaces)
    emitters_c.update(new_emitters)
    return Flows(emitted, drawn, frozenset(open_zones))


# --- the boiler ---------------------------------------------------------------------------


@dataclass(slots=True)
class Burner:
    on: bool = False
    starts: int = 0


def burner_step(boiler: Boiler, burner: Burner, called: bool, water_c: float) -> float:
    """The burner's output, W: starts when called and the water is a band under the flow
    temperature, modulates between the minimum and the maximum, stops when the call ends or the
    water is a band over."""
    if not called:
        burner.on = False
        return 0.0
    if not burner.on:
        if water_c > boiler.flow_c - boiler.band_k:
            return 0.0
        burner.on = True
        burner.starts += 1
    elif water_c >= boiler.flow_c + boiler.band_k:
        burner.on = False
        return 0.0
    share = boiler.max_w * (boiler.flow_c + boiler.band_k - water_c) / (2.0 * boiler.band_k)
    return max(boiler.min_w, min(boiler.max_w, share))
