"""The generic houses the plugin is judged on (setpoints 21 °C, constant) and the two weathers.

Each house is built from the same small parts: a space (150 kJ/(m²K), 2 W/(m²K) of loss unless
stated), emitters sized as a multiple (the *oversize*) of the space's design loss at −12 °C, a
valve with an opening threshold or a relay, and a regulator. The names are generic; no real home
is described. Every number is a draft until the validation has run (plan 0.1, item D, §5.5).
"""

from __future__ import annotations

from collections.abc import Callable

from .model import (
    DESIGN_OUTDOOR_C,
    SPACE_J_K_PER_M2,
    SPACE_LOSS_W_K_PER_M2,
    Actuator,
    Algorithm,
    Coupling,
    Device,
    Emitter,
    EmitterKind,
    House,
    PiSettings,
    Pulse,
    Space,
    TpiSettings,
    Weather,
    Zone,
    design_emitter,
)

TRV_TRAVEL_S = 60.0
THERMAL_TRAVEL_S = 180.0
THERMAL_DEAD_S = 90.0
"""A thermal actuator passes no water for this long after its relay closes (draft, D-27)."""
SETPOINT_C = 21.0
_TPI = TpiSettings()
_PI = PiSettings()

WALL_AND_DOOR_W_K = 30.4
"""A 7.2 m² internal wall (2 W/m²K) and a 2 m² door (8 W/m²K): Hart-Davis et al. 2024, Table 3."""
WALL_W_K = 18.4
"""The same wall without a door."""
OPEN_PLAN_W_K = 150.0
MILD_MEAN_C = 7.0
A_COLD_OVERSIZE = 1.6  # D-25 (1.3 leaves vt_count's needless_s at 0 on the mild day)
B_WARM_OVERSIZE = 1.3  # smallest of the list: ajar and 0.15 K warm 71 % of the mild days
C_WARM_OVERSIZE = 1.3  # as b_warm (70 %)
WINDOW_W_K = 80.0  # smallest of (80, 120, 160): never within 0.5 K, 19.4 °C at most (mild)


def _space(
    name: str,
    area_m2: float,
    loss_per_m2: float = SPACE_LOSS_W_K_PER_M2,
    gains_per_m2: float = 0.0,
    pulses: tuple[Pulse, ...] = (),
    airings: tuple[Pulse, ...] = (),
    window_w_k: float = 0.0,
) -> Space:
    return Space(
        name,
        area_m2,
        SPACE_J_K_PER_M2 * area_m2,
        loss_per_m2 * area_m2,
        gains_per_m2 * area_m2,
        pulses,
        airings,
        window_w_k,
    )


class _Builder:
    """Collects a house's parts."""

    def __init__(self, name: str, description: str) -> None:
        self.name = name
        self.description = description
        self.spaces: list[Space] = []
        self.emitters: list[Emitter] = []
        self.zones: list[Zone] = []
        self.couplings: list[Coupling] = []
        self.groups: list[tuple[str, ...]] = []

    def space(self, space: Space) -> Space:
        self.spaces.append(space)
        return space

    def zone(
        self,
        name: str,
        space: Space,
        kind: EmitterKind,
        oversize: float,
        device: Device,
        algorithm: Algorithm,
        cycle_s: float,
        threshold: float = 0.0,
        weight: float = 1.0,
        broken: bool = False,
        stuck: bool = False,
        tpi: TpiSettings = _TPI,
        pi: PiSettings = _PI,
        target_offset_k: float | None = 0.0,
        tune_outdoor_c: float | None = None,
    ) -> None:
        actuator = Actuator.THERMAL if device is Device.SWITCH else Actuator.TRV
        travel = THERMAL_TRAVEL_S if device is Device.SWITCH else TRV_TRAVEL_S
        dead = THERMAL_DEAD_S if device is Device.SWITCH else 0.0
        emitter = design_emitter(
            f"{name}_emitter", space, kind, oversize, actuator, travel, stuck=stuck, dead_s=dead
        )
        design_w = oversize * space.loss_w_k * (SETPOINT_C - DESIGN_OUTDOOR_C)
        self.emitters.append(emitter)
        self.zones.append(
            Zone(
                name,
                space.name,
                (emitter.name,),
                device,
                algorithm,
                cycle_s,
                design_w,
                SETPOINT_C,
                threshold,
                weight,
                broken,
                tpi,
                pi,
                target_offset_k,
                tune_outdoor_c,
            )
        )

    def couple(self, a: str, b: str, h_w_k: float) -> None:
        self.couplings.append(Coupling(a, b, h_w_k))

    def build(self) -> House:
        return House(
            self.name,
            self.description,
            tuple(self.spaces),
            tuple(self.couplings),
            tuple(self.emitters),
            tuple(self.zones),
            tuple(self.groups),
        )


def _valve_zone(
    builder: _Builder,
    name: str,
    space: Space,
    oversize: float,
    threshold: float,
    algorithm: Algorithm,
    broken: bool = False,
    stuck: bool = False,
    tpi: TpiSettings = _TPI,
    target_offset_k: float | None = 0.0,
    tune_outdoor_c: float | None = None,
) -> None:
    builder.zone(
        name,
        space,
        EmitterKind.RADIATOR,
        oversize,
        Device.VALVE,
        algorithm,
        300.0,
        threshold,
        broken=broken,
        stuck=stuck,
        tpi=tpi,
        target_offset_k=target_offset_k,
        tune_outdoor_c=tune_outdoor_c,
    )


def ref_vt_2345() -> House:
    """VT #2345's pattern: warm zones held ajar beside a cold one, on TPI valve zones tuned for an
    offset (D-24: a PI removes the offset by design); the hall and a quiet room stay on PI."""
    b = _Builder(
        "ref_vt_2345",
        "Warm zones held ajar above their opening threshold, one cold zone that airs, "
        "each zone its own regulator.",
    )
    hall = b.space(_space("hall", 12.0, loss_per_m2=1.5))
    a_cold = b.space(
        _space(
            "a_cold",
            10.0,
            loss_per_m2=2.5,
            airings=(Pulse(6.5, 0.25, 40.0), Pulse(21.0, 0.25, 40.0)),
        )
    )
    b_warm = b.space(_space("b_warm", 12.0, gains_per_m2=10.0))
    c_warm = b.space(_space("c_warm", 14.0, gains_per_m2=10.0))
    e_quiet = b.space(_space("e_quiet", 12.0, gains_per_m2=20.0))
    _valve_zone(b, "hall", hall, 1.3, 0.10, Algorithm.PI)
    _valve_zone(b, "e_quiet", e_quiet, 1.3, 0.10, Algorithm.PI)
    # D-24: the warm zones are TPI zones tuned at the mild day's mean for 0.15 K above setpoint;
    # their oversizes are the smallest of (1.3, 1.6, 2.0, 2.5, 3.0) that reproduce #2345 there.
    # D-25: a_cold is not tuned (target_offset_k None): fixed coefficients, an installer who left
    # the outdoor one at 0 (a +0.35 K target is out of reach of its proportional term alone).
    _valve_zone(
        b,
        "a_cold",
        a_cold,
        A_COLD_OVERSIZE,
        0.10,
        Algorithm.TPI,
        tpi=TpiSettings(coef_int=0.6, coef_ext=0.0),
        target_offset_k=None,
    )
    for name, space, oversize in (
        ("b_warm", b_warm, B_WARM_OVERSIZE),
        ("c_warm", c_warm, C_WARM_OVERSIZE),
    ):
        _valve_zone(
            b,
            name,
            space,
            oversize,
            0.10,
            Algorithm.TPI,
            target_offset_k=-0.15,
            tune_outdoor_c=MILD_MEAN_C,
        )
    b.couple("hall", "b_warm", WALL_AND_DOOR_W_K)
    b.couple("hall", "c_warm", WALL_AND_DOOR_W_K)
    b.couple("hall", "e_quiet", WALL_AND_DOOR_W_K)
    b.couple("a_cold", "e_quiet", WALL_W_K)
    return b.build()


def ref_floor_relay() -> House:
    """A small floor zone on a relay (weight 2) beside radiator zones on valves."""
    b = _Builder(
        "ref_floor_relay",
        "A small floor zone on a relay with a thermal actuator, of weight 2, beside three "
        "radiator zones on valves.",
    )
    floor = b.space(_space("floor", 6.0))
    living = b.space(_space("living", 24.0))
    kitchen = b.space(_space("kitchen", 10.0))
    hall = b.space(_space("hall", 10.0))
    b.zone(
        "floor",
        floor,
        EmitterKind.FLOOR,
        1.3,
        Device.SWITCH,
        Algorithm.TPI,
        2400.0,
        weight=2.0,
    )
    for name, space in (("living", living), ("kitchen", kitchen), ("hall", hall)):
        _valve_zone(b, name, space, 1.3, 0.05, Algorithm.TPI)
    b.couple("floor", "hall", WALL_AND_DOOR_W_K)
    b.couple("living", "kitchen", WALL_AND_DOOR_W_K)
    b.couple("living", "hall", WALL_AND_DOOR_W_K)
    return b.build()


def warm_ajar_one_cold() -> House:
    """Four warm zones with gains in a row, held ajar, and one cold bedroom at the end."""
    b = _Builder(
        "warm_ajar_one_cold",
        "Four warm zones with internal gains in a row and one cold, leaky bedroom beside the last.",
    )
    warm = [
        b.space(_space(name, area, gains_per_m2=8.0))
        for name, area in (("w1", 14.0), ("w2", 12.0), ("w3", 16.0), ("w4", 10.0))
    ]
    cold_bed = b.space(_space("cold_bed", 12.0, loss_per_m2=3.0))
    for space in warm:
        _valve_zone(b, space.name, space, 1.3, 0.10, Algorithm.TPI)
    _valve_zone(b, "cold_bed", cold_bed, 1.1, 0.10, Algorithm.TPI)
    b.couple("w1", "w2", WALL_AND_DOOR_W_K)
    b.couple("w2", "w3", WALL_AND_DOOR_W_K)
    b.couple("w3", "w4", WALL_AND_DOOR_W_K)
    b.couple("w4", "cold_bed", WALL_W_K)
    return b.build()


def open_kitchen() -> House:
    """A kitchen open to a living room (a zone group), with cooking gains, and two bedrooms."""
    b = _Builder(
        "open_kitchen",
        "A kitchen open to the living room, with cooking gains, and two bedrooms beyond it.",
    )
    kitchen = b.space(
        _space("kitchen", 12.0, pulses=(Pulse(7.0, 0.5, 1500.0), Pulse(18.0, 1.0, 1500.0)))
    )
    living = b.space(_space("living", 24.0))
    bed1 = b.space(_space("bed1", 12.0))
    bed2 = b.space(_space("bed2", 10.0))
    _valve_zone(b, "kitchen", kitchen, 1.3, 0.05, Algorithm.TPI)
    _valve_zone(b, "living", living, 1.3, 0.10, Algorithm.PI)
    _valve_zone(b, "bed1", bed1, 1.3, 0.05, Algorithm.TPI)
    _valve_zone(b, "bed2", bed2, 1.3, 0.05, Algorithm.TPI)
    b.couple("kitchen", "living", OPEN_PLAN_W_K)
    b.couple("living", "bed1", WALL_AND_DOOR_W_K)
    b.couple("bed1", "bed2", WALL_AND_DOOR_W_K)
    b.groups.append(("kitchen", "living"))
    return b.build()


def floor_and_radiator() -> House:
    """One space heated by a floor on a relay and a radiator on a valve (a zone group), and two
    radiator rooms."""
    b = _Builder(
        "floor_and_radiator",
        "One studio heated by a floor on a relay and a radiator on a valve, and two rooms.",
    )
    studio = b.space(_space("studio", 20.0))
    bed = b.space(_space("bed", 12.0))
    hall = b.space(_space("hall", 10.0))
    b.zone("studio_floor", studio, EmitterKind.FLOOR, 0.7, Device.SWITCH, Algorithm.TPI, 2400.0)
    _valve_zone(b, "studio_rad", studio, 0.7, 0.10, Algorithm.PI)
    _valve_zone(b, "bed", bed, 1.3, 0.05, Algorithm.TPI)
    _valve_zone(b, "hall", hall, 1.3, 0.05, Algorithm.TPI)
    b.couple("studio", "bed", WALL_AND_DOOR_W_K)
    b.couple("studio", "hall", WALL_AND_DOOR_W_K)
    b.groups.append(("studio_floor", "studio_rad"))
    return b.build()


def keeps_asking() -> House:
    """One healthy zone and three that cannot reach their setpoint: a stuck valve, a window left
    open, a valve that can never open."""
    b = _Builder(
        "keeps_asking",
        "One healthy zone beside a stuck valve, an open window and a valve that cannot open.",
    )
    ok = b.space(_space("ok", 12.0))
    stuck = b.space(_space("stuck", 10.0))
    window = b.space(_space("window", 12.0, window_w_k=WINDOW_W_K))
    starved = b.space(_space("starved", 10.0))
    _valve_zone(b, "ok", ok, 2.0, 0.05, Algorithm.TPI)
    _valve_zone(b, "stuck", stuck, 1.3, 0.05, Algorithm.TPI, broken=True, stuck=True)
    _valve_zone(b, "window", window, 1.3, 0.05, Algorithm.TPI, broken=True)
    _valve_zone(
        b,
        "starved",
        starved,
        1.3,
        0.35,
        Algorithm.TPI,
        broken=True,
        tpi=TpiSettings(max_on_percent=0.30),
    )
    b.couple("ok", "stuck", WALL_AND_DOOR_W_K)
    b.couple("window", "starved", WALL_W_K)
    return b.build()


HOUSES: dict[str, Callable[[], House]] = {
    "ref_vt_2345": ref_vt_2345,
    "ref_floor_relay": ref_floor_relay,
    "warm_ajar_one_cold": warm_ajar_one_cold,
    "open_kitchen": open_kitchen,
    "floor_and_radiator": floor_and_radiator,
    "keeps_asking": keeps_asking,
}

WEATHERS: dict[str, Weather] = {
    "cold": Weather("cold", -8.0, 4.0),
    "mild": Weather("mild", MILD_MEAN_C, 4.0),
}
