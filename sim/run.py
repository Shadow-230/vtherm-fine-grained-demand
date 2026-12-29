"""The runner: ``python -m sim.run`` steps a house, its boiler, VT's decision and the plugin's core
in time and measures what happens (the plan's §5.3 for the order of a step).

One step is ``dt_s`` (10 s): (1) outdoor; (2) faults; (3) sensors; (4) regulators; (5) VT's
verdicts; (6) VT's step; (7) on a tick (30 s) the plugin's step; (8) the applied call; (9) the
burner; (10) actuators; (11) physics; (12) the metrics. Deterministic: a seed and the house fix
every number; the noise streams carry no variant (common random numbers).
"""

from __future__ import annotations

import argparse
import csv
import itertools
import math
import random
import sys
import time
from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass, fields, replace
from pathlib import Path
from typing import Any

from custom_components.vtherm_zone_boiler_demand.core.house import Outcome
from custom_components.vtherm_zone_boiler_demand.core.never import never_reasons
from custom_components.vtherm_zone_boiler_demand.core.params import (
    CheckParams,
    HouseParams,
    Way,
    ZoneParams,
    ZoneSettings,
    check_errors,
    house_errors,
    written,
    zone_errors,
)
from custom_components.vtherm_zone_boiler_demand.core.rogue import is_rogue
from custom_components.vtherm_zone_boiler_demand.core.zone import CYCLE_MAX_S, CYCLE_MIN_S

from .criteria import NO_WARM_BASELINE, Criterion, Verdict, compare, judge
from .houses import HOUSES, WEATHERS
from .metrics import (
    EPS,
    Accumulator,
    RunMetrics,
    Source,
    StepRecord,
    Trace,
    ZoneMetrics,
    labelled,
)
from .model import (
    Algorithm,
    Burner,
    Device,
    House,
    Outdoor,
    SimConfigError,
    Zone,
    burner_step,
    check_house,
    check_weather,
    initial_physics,
    step_physics,
)
from .regulators import (
    PiState,
    actuator_step,
    on_time_s,
    pi_step,
    tpi_percent,
    tune_tpi,
    valve_command,
)
from .variants import Kind, Variant, variants
from .vt import VtState, ZoneView, vt_step, vt_valve_active
from .zbd import Zbd, new_zbd, restart, zbd_step

DAY_S = 86400.0
READING_S = 60.0
SENSOR_STEP_K = 0.1
SENSOR_NOISE_K = 0.02
MAX_DAYS = 30
EXIT_FAILED = 1
EXIT_REFUSED = 2
EXIT_STOPPED = 3
EXIT_NO_ZBD = 4
BLIND = "blind"
"""Why VT's thresholds decide while the plugin cannot see VT."""
PLUGIN_DELAY_S = ZoneParams().opening_s
"""VT's activation delay in a run of the plugin that names none."""
VALVE_TIME = "zone.opening_s"
"""The parameter that is no override: it is always the run's VT delay."""

Override = tuple[str, float | bool]


@dataclass(frozen=True, slots=True)
class RunSpec:
    house: str
    variant: str
    weather: str
    seed: int = 1
    days_s: float = 3 * DAY_S
    warmup_s: float = DAY_S
    dt_s: float = 10.0
    tick_s: float = 30.0
    restart_at_s: float | None = DAY_S + DAY_S + 6.5 * 3600
    restart_gap_s: float = 120.0
    pi_hold: bool = False
    tpi_vt: bool = False
    vt_unknown: tuple[float, float] | None = None
    sensor_gap: tuple[str, float, float] | None = None
    overrides: tuple[tuple[str, float | bool], ...] = ()
    overrun_s: float | None = None
    """The pump's overrun after the boiler is called no more; ``None``: the house's own."""
    vt_delay_s: float | None = None
    """VT's activation delay: every start of the boiler waits for it, the plugin's too, and it is
    the plugin's valve time; ``None``: none for the baselines, ``PLUGIN_DELAY_S`` for the plugin."""
    cycle: tuple[str, float] | None = None
    """A zone and its VT cycle in seconds for this run; ``None``: the house's own."""
    settings: tuple[tuple[str, ZoneSettings], ...] = ()
    """What is set for single zones instead of the variant's settings: a mixed home. A zone by power
    has the watts it calls alone from in ``own``."""
    alone_from: float | None = None
    """…or those watts as a share of each zone's own power, for every zone by power that may call
    alone and has none written in; ``None``: only VT's power threshold."""


# --- checks -------------------------------------------------------------------------------


def _fault(spec: RunSpec, field: str, value: object, why: str) -> SimConfigError:
    return SimConfigError(f"run '{spec.house}/{spec.variant}': {field} = {value!r} — {why}")


def _finite(value: object) -> bool:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return False
    try:
        return math.isfinite(float(value))
    except OverflowError:
        return False


def _divides(whole: float, step: float) -> bool:
    ratio = whole / step
    return abs(ratio - round(ratio)) < 1e-9 and round(ratio) >= 1


def _apply(
    zone: ZoneParams,
    house: HouseParams,
    check: CheckParams,
    overrides: Sequence[Override],
) -> tuple[ZoneParams, HouseParams, CheckParams, list[str]]:
    """The parameters with the overrides set, and the overrides naming no field."""
    unknown: list[str] = []
    for key, value in overrides:
        scope, _, name = key.partition(".")
        change: dict[str, Any] = {name: value}
        if scope == "zone" and name in {f.name for f in fields(zone)}:
            zone = replace(zone, **change)
        elif scope == "house" and name in {f.name for f in fields(house)}:
            house = replace(house, **change)
        elif scope == "check" and name in {f.name for f in fields(check)}:
            check = replace(check, **change)
        else:
            unknown.append(key)
    return zone, house, check, unknown


def override_errors(
    overrides: Sequence[Override],
) -> tuple[list[str], list[str]]:
    """What is wrong with a set of overrides: (unknown names, the plugin's own refused fields).
    The names are ``zone.<field>``, ``house.<field>`` or ``check.<field>``."""
    zone, house, check, unknown = _apply(ZoneParams(), HouseParams(), CheckParams(), overrides)
    refused = zone_errors(zone) + house_errors(house) + check_errors(check)
    return unknown, refused


def check_spec(spec: RunSpec) -> None:
    """Refuse a wrong spec: ``SimConfigError`` naming the field."""
    if spec.house not in HOUSES:
        raise _fault(spec, "house", spec.house, f"unknown (known: {', '.join(HOUSES)})")
    house = HOUSES[spec.house]()
    names = [variant.name for variant in variants(house)]
    if spec.variant not in names:
        raise _fault(spec, "variant", spec.variant, f"unknown (known: {', '.join(names)})")
    if spec.weather not in WEATHERS:
        raise _fault(spec, "weather", spec.weather, f"unknown (known: {', '.join(WEATHERS)})")
    check_weather(WEATHERS[spec.weather])
    if isinstance(spec.seed, bool) or not isinstance(spec.seed, int):
        raise _fault(spec, "seed", spec.seed, "must be a whole number")
    if not _finite(spec.days_s) or not 0.0 < spec.days_s <= MAX_DAYS * DAY_S:
        raise _fault(spec, "days_s", spec.days_s, f"must be over 0 and at most {MAX_DAYS} days")
    if not _finite(spec.warmup_s) or not 0.0 <= spec.warmup_s <= MAX_DAYS * DAY_S:
        raise _fault(spec, "warmup_s", spec.warmup_s, f"must be 0 to {MAX_DAYS} days")
    if not _finite(spec.dt_s) or spec.dt_s <= 0.0:
        raise _fault(spec, "dt_s", spec.dt_s, "must be a positive finite number")
    if not _finite(spec.tick_s) or spec.tick_s <= 0.0:
        raise _fault(spec, "tick_s", spec.tick_s, "must be a positive finite number")
    if not _divides(spec.tick_s, spec.dt_s) or not _divides(READING_S, spec.dt_s):
        raise _fault(spec, "dt_s", spec.dt_s, f"must divide tick_s {spec.tick_s!r} and 60 s")
    if not _finite(spec.restart_gap_s) or spec.restart_gap_s < 0.0:
        raise _fault(spec, "restart_gap_s", spec.restart_gap_s, "must be 0 or more")
    if spec.overrun_s is not None and (not _finite(spec.overrun_s) or spec.overrun_s < 0.0):
        raise _fault(spec, "overrun_s", spec.overrun_s, "must be a finite number of 0 or more")
    if spec.vt_delay_s is not None and (not _finite(spec.vt_delay_s) or spec.vt_delay_s < 0.0):
        raise _fault(spec, "vt_delay_s", spec.vt_delay_s, "must be a finite number of 0 or more")
    end = spec.warmup_s + spec.days_s
    if spec.restart_at_s is not None and (
        not _finite(spec.restart_at_s) or not spec.warmup_s <= spec.restart_at_s < end
    ):
        raise _fault(
            spec,
            "restart_at_s",
            spec.restart_at_s,
            f"must be within the measured days, from {spec.warmup_s!r} up to {end!r}",
        )
    if spec.vt_unknown is not None:
        every, length = spec.vt_unknown
        if not _finite(every) or not _finite(length) or length < 0.0 or every <= length:
            raise _fault(spec, "vt_unknown", spec.vt_unknown, "needs finite 0 <= for_s < every_s")
    if spec.sensor_gap is not None:
        zone, every, length = spec.sensor_gap
        if zone not in {z.name for z in house.zones}:
            raise _fault(spec, "sensor_gap", spec.sensor_gap, f"unknown zone {zone!r}")
        if not _finite(every) or not _finite(length) or length < 0.0 or every <= length:
            raise _fault(spec, "sensor_gap", spec.sensor_gap, "needs finite 0 <= for_s < every_s")
    if spec.cycle is not None:
        zone, cycle_s = spec.cycle
        if zone not in {z.name for z in house.zones}:
            raise _fault(spec, "cycle", spec.cycle, f"unknown zone {zone!r}")
        if (
            not _finite(cycle_s)
            or not CYCLE_MIN_S <= cycle_s <= CYCLE_MAX_S
            or math.fmod(cycle_s, 60.0) != 0.0
        ):
            raise _fault(
                spec,
                "cycle",
                spec.cycle,
                f"must be whole minutes, {CYCLE_MIN_S:g} to {CYCLE_MAX_S:g} s",
            )
    variant = next(v for v in variants(house) if v.name == spec.variant)
    kind = variant.kind
    if kind is Kind.ZBD and zone_errors(ZoneParams(opening_s=_delay_of(spec, kind))):
        raise _fault(spec, "vt_delay_s", spec.vt_delay_s, "is over the plugin's longest valve time")
    if spec.alone_from is not None and (
        not _finite(spec.alone_from) or not 0.0 < spec.alone_from <= 1.0
    ):
        raise _fault(spec, "alone_from", spec.alone_from, "must be over 0 and at most 1")
    for zone, _ in spec.settings:
        if zone not in {z.name for z in house.zones}:
            raise _fault(spec, "settings", zone, "unknown zone")
    for settings in _settings_of(spec, variant, house).values():
        if settings.own is not None and written(settings) is None:
            raise _fault(spec, "settings", settings, "an own limit its way cannot have")
    if any(key == VALVE_TIME for key, _ in spec.overrides):
        raise _fault(spec, "overrides", VALVE_TIME, "is the run's vt_delay_s, not an override")
    unknown, refused = override_errors(spec.overrides)
    if unknown:
        raise _fault(spec, "overrides", unknown, "unknown field")
    if refused:
        raise _fault(
            spec, "overrides", spec.overrides, f"refused by the plugin's checks ({refused})"
        )
    check_house(house, spec.dt_s)


# --- one run ------------------------------------------------------------------------------


def _delay_of(spec: RunSpec, kind: Kind) -> float:
    if spec.vt_delay_s is not None:
        return spec.vt_delay_s
    return PLUGIN_DELAY_S if kind is Kind.ZBD else 0.0


def _settings_of(spec: RunSpec, variant: Variant, house: House) -> dict[str, ZoneSettings]:
    """What is set for each zone in this run."""
    named = dict(spec.settings)
    found = {zone.name: named.get(zone.name, variant.settings) for zone in house.zones}
    for zone in house.zones:
        chosen = found[zone.name]
        by_power = chosen.way is Way.PERCENT and chosen.may_call and chosen.own is None
        if spec.alone_from is not None and by_power:
            found[zone.name] = replace(chosen, own=spec.alone_from * zone.device_power_w)
    return found


def _params_of(
    variant: Variant, overrides: Sequence[Override]
) -> tuple[ZoneParams, HouseParams, CheckParams]:
    zone, house, check, _ = _apply(variant.zone, variant.house, variant.check, overrides)
    return zone, house, check


class _ZoneRun:
    """One zone's regulator, relay and sensor during a run."""

    __slots__ = (
        "awake",
        "command",
        "cycle_start",
        "demand",
        "emitters",
        "gap_every",
        "gap_for",
        "name",
        "on_time",
        "percent",
        "pi",
        "relay",
        "rng",
        "sensor_c",
        "zone",
    )

    def __init__(
        self, zone: Zone, emitters: tuple[str, ...], rng: random.Random, sensor_c: float
    ) -> None:
        self.zone = zone
        self.name = zone.name
        self.emitters = emitters
        self.rng = rng
        self.sensor_c = sensor_c
        self.percent = 0.0
        self.demand = 0.0
        self.awake = True
        self.pi = PiState()
        self.cycle_start = 0.0
        self.on_time = 0.0
        self.relay = False
        self.command = 0.0
        self.gap_every = 0.0
        self.gap_for = 0.0


def _in_spell(t_s: float, every_s: float, for_s: float) -> bool:
    """Whether ``t_s`` is in the last ``for_s`` of its period of ``every_s``."""
    return for_s > 0.0 and math.fmod(t_s, every_s) >= every_s - for_s - EPS


def run_one(spec: RunSpec, keep_trace: bool = False) -> tuple[RunMetrics, Trace | None]:
    """One run: its metrics, and its trace when asked for."""
    check_spec(spec)
    house = HOUSES[spec.house]()
    weather = WEATHERS[spec.weather]
    variant = next(v for v in variants(house) if v.name == spec.variant)
    if spec.pi_hold:
        house = replace(
            house,
            zones=tuple(
                replace(z, pi=replace(z.pi, hold=True)) if z.algorithm is Algorithm.PI else z
                for z in house.zones
            ),
        )
    if spec.cycle is not None:
        name, cycle_s = spec.cycle
        house = replace(
            house,
            zones=tuple(replace(z, cycle_s=cycle_s) if z.name == name else z for z in house.zones),
        )
    if spec.overrun_s is not None:
        house = replace(house, boiler=replace(house.boiler, overrun_s=spec.overrun_s))
    if not spec.tpi_vt:
        house = tune_tpi(house, weather)
    check_house(house, spec.dt_s)
    zone_params, house_params, check_params = _params_of(variant, spec.overrides)
    delay_s = _delay_of(spec, variant.kind)
    vt_settings = replace(variant.vt, activation_delay_s=delay_s)
    # the valve time is VT's delay; the metrics judge every variant by the plugin's
    zone_params = replace(
        zone_params, opening_s=PLUGIN_DELAY_S if spec.vt_delay_s is None else spec.vt_delay_s
    )

    dt = spec.dt_s
    steps = round((spec.warmup_s + spec.days_s) / dt)
    read_every = round(READING_S / dt)
    tick_every = round(spec.tick_s / dt)
    is_zbd = variant.kind is Kind.ZBD
    names = tuple(z.name for z in house.zones)

    physics = initial_physics(house)
    outdoor_model = Outdoor(weather, random.Random(f"{spec.seed}:{house.name}:outdoor"))
    burner = Burner()
    boiler = house.boiler
    zone_runs = [
        _ZoneRun(
            z,
            z.emitters,
            random.Random(f"{spec.seed}:{house.name}:sensor:{z.name}"),
            round(physics.spaces_c[z.space] / SENSOR_STEP_K) * SENSOR_STEP_K,
        )
        for z in house.zones
    ]
    if spec.sensor_gap is not None:
        for zr in zone_runs:
            if zr.name == spec.sensor_gap[0]:
                zr.gap_every, zr.gap_for = spec.sensor_gap[1], spec.sensor_gap[2]
    emitters = {e.name: e for e in house.emitters}
    positions = {e.name: 0.0 for e in house.emitters}
    histories: dict[str, deque[tuple[float, float]]] = {e.name: deque() for e in house.emitters}
    vt_state = VtState()
    zbd: Zbd | None = None
    if is_zbd:
        settings = _settings_of(spec, variant, house)
        zbd = new_zbd(house, zone_params, house_params, check_params, settings, variant.vt.power_w)
    accumulator = Accumulator(house, zone_params, spec.warmup_s)
    trace = Trace(spec.warmup_s, names) if keep_trace else None
    flags: dict[str, list[tuple[str, float]]] = {name: [] for name in names}
    flagged: set[tuple[str, str]] = set()

    outcome = Outcome.DEFER
    defer_reason: str | None = None
    first_tick = True
    applied = False
    heat_since: float | None = None  # the plugin's "heat", for VT's delay
    boiler_on, off_taken = False, False  # what the plugin is told: nothing until VT has asked
    restarted = False
    restart_end = math.inf
    restart_at = spec.restart_at_s
    restart_t = -1.0
    pump_until = -math.inf
    # the faults seen at the step before, to evaluate the plugin at every edge of one
    seen_known = True
    seen_gaps: dict[str, bool] = dict.fromkeys(names, False)
    seen_in_gap = False

    for k in range(steps):
        t = k * dt
        # (1) outdoor
        outdoor = outdoor_model.at(t, dt)
        # (2) faults
        if restart_at is not None and not restarted and t >= restart_at - EPS:
            restarted = True
            restart_t = t
            restart_end = t + spec.restart_gap_s
            vt_state.starting = True
            for zr in zone_runs:
                # after a restart only a TPI zone reads demand 0 until its next cycle; a PI zone
                # keeps its state and its demand
                if zr.zone.algorithm is Algorithm.TPI:
                    zr.awake = False
            if zbd is not None:
                restart(zbd)
            heat_since, off_taken = None, False
            first_tick = True
        if vt_state.starting and t >= restart_end - EPS:
            vt_state.starting = False
        in_gap = restarted and t < restart_end - EPS
        vt_known = not (
            spec.vt_unknown is not None and _in_spell(t, spec.vt_unknown[0], spec.vt_unknown[1])
        )
        # (3) sensors and (4) regulators
        reading = k % read_every == 0
        gaps: dict[str, bool] = {}
        for zr in zone_runs:
            zone = zr.zone
            gapped = zr.gap_for > 0.0 and _in_spell(t, zr.gap_every, zr.gap_for)
            gaps[zr.name] = gapped
            woke = False
            if reading:
                noise = zr.rng.gauss(0.0, SENSOR_NOISE_K)
                if not gapped:
                    true = physics.spaces_c[zone.space]
                    zr.sensor_c = round((true + noise) / SENSOR_STEP_K) * SENSOR_STEP_K
            if not zr.awake and t > restart_t + EPS and math.fmod(t, zone.cycle_s) < EPS:
                zr.awake = True
                woke = True
            if (reading or woke) and zr.awake and not gapped:
                if zone.algorithm is Algorithm.TPI:
                    zr.percent = tpi_percent(zone.setpoint_c, zr.sensor_c, outdoor, zone.tpi)
                else:
                    zr.percent = pi_step(
                        zr.pi, zone.pi, zone.setpoint_c, zr.sensor_c, READING_S, applied
                    )
                if zone.device is Device.VALVE:
                    zr.command = valve_command(zr.percent, zone.threshold)
            zr.demand = zr.percent if zr.awake else 0.0
            if zone.device is Device.SWITCH:
                if zr.awake and math.fmod(t, zone.cycle_s) < EPS:
                    zr.cycle_start = t
                    zr.on_time = on_time_s(zr.percent, zone.cycle_s, zone.tpi.min_on_s)
                zr.relay = (t - zr.cycle_start) < zr.on_time - EPS
        # (5) VT's verdicts
        views: list[ZoneView] = []
        for zr in zone_runs:
            zone = zr.zone
            if zone.device is Device.VALVE:
                active = sum(1 for name in zr.emitters if vt_valve_active(positions[name] * 100.0))
            else:
                active = len(zr.emitters) if zr.relay else 0
            views.append(
                ZoneView(
                    zr.name,
                    zr.demand,
                    active,
                    not in_gap and not gaps[zr.name],
                    zr.sensor_c,
                    zone.setpoint_c,
                    zone.cycle_s,
                    zone.device_power_w,
                    zone.weight,
                    active > 0,
                )
            )
        # (6) VT's step
        vt_step(vt_settings, vt_state, views, t)
        # (7) the plugin's step, on a tick and at every edge of a fault
        edge = vt_known != seen_known or in_gap != seen_in_gap or gaps != seen_gaps
        seen_known, seen_in_gap, seen_gaps = vt_known, in_gap, gaps
        if zbd is not None and (k % tick_every == 0 or first_tick or edge):
            boiler_on = False if first_tick else applied
            first_tick = False
            decision = zbd_step(zbd, views, vt_known, t, boiler_on, off_taken)
            # blind: no decision, VT's thresholds decide as on a defer
            decided = Outcome.DEFER if decision is None else decision.outcome
            if decided is Outcome.DEFER and outcome is not Outcome.DEFER:
                vt_state.on = applied
                vt_state.pending_since = None
            outcome = decided
            off_taken = outcome is Outcome.IDLE
            if outcome is Outcome.DEFER:
                defer_reason = BLIND if decision is None else decision.reason.value
            else:
                defer_reason = None
            for zr in zone_runs:
                if is_rogue(zbd.rogue[zr.name], t, check_params):
                    _flag(flags, flagged, zr.name, "rogue", t)
                for reason in never_reasons(zbd.never[zr.name], check_params):
                    _flag(flags, flagged, zr.name, reason.value, t)
        # (8) the applied call
        source: Source
        if zbd is None:
            called, source = vt_state.on, "vt"
        elif outcome is Outcome.HEAT:
            # VT delays the plugin's start as its own; a boiler that runs keeps running
            heat_since = t if heat_since is None else heat_since
            called, source = applied or t - heat_since >= delay_s - EPS, "zbd"
        elif outcome is Outcome.IDLE:
            called, source = False, "zbd"
        else:
            called, source = vt_state.on, "vt"
        if outcome is not Outcome.HEAT or zbd is None:
            heat_since = None  # "no heat" on the way drops the start
        applied = called
        # (9) the burner
        starts_before = burner.starts
        burner_w = burner_step(boiler, burner, called, physics.water_c)
        # the pump runs while the boiler is called or the burner fires, and its overrun after
        if called or burner_w > 0.0:
            pump_until = t + dt + boiler.overrun_s
        pump = t < pump_until - EPS
        # (10) actuators
        for zr in zone_runs:
            zone = zr.zone
            command = zr.command if zone.device is Device.VALVE else (1.0 if zr.relay else 0.0)
            for name in zr.emitters:
                emitter = emitters[name]
                positions[name] = actuator_step(
                    positions[name],
                    command,
                    emitter.actuator,
                    emitter.travel_s,
                    histories[name],
                    t,
                    dt,
                    emitter.dead_s,
                )
        # (12) the record's state of the spaces is the one the step starts from
        true_c = {zr.name: physics.spaces_c[zr.zone.space] for zr in zone_runs}
        # (11) physics
        flows = step_physics(house, physics, positions, burner_w, outdoor, t, dt, pump)
        # (12) metrics
        shares = zbd.last.zones if zbd is not None and zbd.last is not None else {}
        asked = {
            zr.name: zr.name in shares and shares[zr.name].value is not None for zr in zone_runs
        }
        record = StepRecord(
            t,
            called,
            source,
            asked,
            true_c,
            {zr.name: zr.demand for zr in zone_runs},
            flows.open_zones,
            burner_w,
            burner.starts > starts_before,
            defer_reason if source == "vt" and zbd is not None else None,
            {zr.name: sum(flows.emitted_w[name] for name in zr.emitters) for zr in zone_runs},
            outdoor,
        )
        accumulator.add(record)
        if trace is not None:
            trace.append(record)

    if zbd is not None:
        t_end = steps * dt
        for zr in zone_runs:
            if is_rogue(zbd.rogue[zr.name], t_end, check_params):
                _flag(flags, flagged, zr.name, "rogue", t_end)
            for reason in never_reasons(zbd.never[zr.name], check_params):
                _flag(flags, flagged, zr.name, reason.value, t_end)
    metrics = accumulator.result({name: tuple(found) for name, found in flags.items()})
    return (
        labelled(metrics, spec.weather, spec.variant, spec.pi_hold, spec.tpi_vt, spec.seed),
        trace,
    )


def _flag(
    flags: dict[str, list[tuple[str, float]]],
    flagged: set[tuple[str, str]],
    zone: str,
    reason: str,
    t_s: float,
) -> None:
    """Record a flag at the first time it is seen."""
    if (zone, reason) not in flagged:
        flagged.add((zone, reason))
        flags[zone].append((reason, t_s))


# --- the command line ---------------------------------------------------------------------


@dataclass(slots=True)
class _Done:
    spec: RunSpec
    metrics: RunMetrics
    trace: Trace | None


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m sim.run",
        description="Run the simulator for one house; writes runs.csv, zones.csv, verdicts.csv, "
        "summary.txt and spec.txt into --out. Exit 0: all criteria pass; 1: one fails; "
        "2: refused; 3: stopped by --max-runs or --max-minutes; 4: no plugin run was judged. "
        "With --compare BASE CAND: D-12 on two result folders, written to --out as compare.txt "
        "(exit 0: the candidate replaces the base; 1: it does not; 2: refused).",
        allow_abbrev=False,
    )
    parser.add_argument("--out", type=Path, help="an empty or new directory (required)")
    parser.add_argument("--house", help=f"one of: {', '.join(HOUSES)} (required unless --compare)")
    parser.add_argument(
        "--compare",
        nargs=2,
        metavar=("BASE_DIR", "CAND_DIR"),
        type=Path,
        help="compare the plugin's runs in two result folders (D-12) instead of running",
    )
    parser.add_argument(
        "--overrun", type=float, help="the pump's overrun in seconds (default: the house's, 180)"
    )
    parser.add_argument(
        "--vt-delay",
        type=float,
        help="VT's activation delay in seconds, the plugin's valve time (default: 0 for the "
        "baselines, 180 for the plugin)",
    )
    parser.add_argument("--weather", action="append", help="repeatable; default all")
    parser.add_argument("--variant", action="append", help="repeatable; default all")
    parser.add_argument("--seed", action="append", type=int, help="repeatable; default 1")
    parser.add_argument("--days", type=float, default=3.0, help="measured days after a warm-up day")
    parser.add_argument(
        "--pi-hold",
        nargs="?",
        const="on",
        default="off",
        choices=("off", "on", "both"),
        help="hold the PI zones' integral while the boiler is not called (bare flag: on)",
    )
    parser.add_argument(
        "--tpi-vt",
        nargs="?",
        const="on",
        default="off",
        choices=("off", "on", "both"),
        help="VT's default TPI coefficients instead of the tuned ones (bare flag: on)",
    )
    parser.add_argument("--vt-unknown", help="EVERY,FOR seconds")
    parser.add_argument("--sensor-gap", help="ZONE,EVERY,FOR seconds")
    parser.add_argument(
        "--cycle", help="ZONE,SECONDS: the zone's VT cycle, for every variant (whole minutes)"
    )
    parser.add_argument("--set", action="append", default=[], dest="sets", help="zone.F=V")
    parser.add_argument("--sweep", action="append", default=[], help="zone.F=V1,V2 (at most two)")
    parser.add_argument("--trace", action="store_true", help="also write a per-minute CSV per run")
    parser.add_argument("--max-runs", type=int, default=120)
    parser.add_argument("--max-minutes", type=float, default=45.0)
    return parser


def _value(text: str, option: str) -> float | bool:
    """A value of a ``--set`` or ``--sweep``; ``option`` (the option and its assignment) names
    what a refusal is about."""
    lowered = text.strip().lower()
    if lowered in ("true", "false"):
        return lowered == "true"
    try:
        return float(text)
    except ValueError:
        raise SimConfigError(f"{option}: not a number, true or false") from None


def _assign(text: str, option: str) -> tuple[str, str]:
    key, sign, value = text.partition("=")
    if not sign or not key or not value:
        raise SimConfigError(f"{option} {text!r} — expected zone.FIELD=VALUE")
    return key.strip(), value.strip()


def _numbers(text: str, count: int, option: str) -> list[float]:
    parts = text.split(",")
    if len(parts) != count:
        raise SimConfigError(f"{option} {text!r} — expected {count} comma-separated values")
    try:
        return [float(part) for part in parts]
    except ValueError:
        raise SimConfigError(f"{option} {text!r} — not numbers") from None


def _axis(choice: str, applies: bool) -> list[bool]:
    if choice == "off":
        return [False]
    if choice == "on":
        return [True]
    return [False, True] if applies else [False]


def _describe(overrides: Sequence[Override]) -> str:
    return " with ".join(
        f"{key} = {value:g}" if not isinstance(value, bool) else f"{key} = {value}"
        for key, value in overrides
    )


def _plan(args: argparse.Namespace) -> list[RunSpec]:
    """Every run the command line asks for, each checked; ``SimConfigError`` on the first fault."""
    if args.house not in HOUSES:
        raise SimConfigError(f"house '{args.house}': unknown (known: {', '.join(HOUSES)})")
    house = HOUSES[args.house]()
    kinds = {v.name: v.kind for v in variants(house)}
    names = args.variant or list(kinds)
    weathers = args.weather or list(WEATHERS)
    seeds = args.seed or [1]
    sets = [
        (key, _value(value, f"--set {key}={value}"))
        for key, value in (_assign(t, "--set") for t in args.sets)
    ]
    if len(args.sweep) > 2:
        raise SimConfigError(f"--sweep given {len(args.sweep)} times — at most two fields")
    sweeps = [
        (key, [_value(v, f"--sweep {key}={v}") for v in value.split(",")])
        for key, value in (_assign(t, "--sweep") for t in args.sweep)
    ]
    combos: list[tuple[Override, ...]] = []
    for values in itertools.product(*(vals for _, vals in sweeps)):
        swept = tuple((key, value) for (key, _), value in zip(sweeps, values, strict=True))
        combos.append(swept + tuple(sets))
    vt_unknown = None
    if args.vt_unknown is not None:
        every, length = _numbers(args.vt_unknown, 2, "--vt-unknown")
        vt_unknown = (every, length)
    sensor_gap = None
    if args.sensor_gap is not None:
        zone, _, rest = args.sensor_gap.partition(",")
        every, length = _numbers(rest, 2, "--sensor-gap")
        sensor_gap = (zone, every, length)
    cycle = None
    if args.cycle is not None:
        zone, _, rest = args.cycle.partition(",")
        cycle = (zone, _numbers(rest, 1, "--cycle")[0])
    has_pi = any(z.algorithm is Algorithm.PI for z in house.zones)
    has_tpi = any(z.algorithm is Algorithm.TPI for z in house.zones)
    days_s = args.days * DAY_S
    default = RunSpec(args.house, names[0], weathers[0])
    end = default.warmup_s + days_s
    restart_at = (
        default.restart_at_s
        if (default.restart_at_s is not None and default.restart_at_s < end)
        else None
    )
    specs: list[RunSpec] = []
    for overrides in combos or [tuple(sets)]:
        if any(key == VALVE_TIME for key, _ in overrides):
            raise SimConfigError(f"{VALVE_TIME}: not an override, give --vt-delay")
        unknown, refused = override_errors(overrides)
        if unknown:
            raise SimConfigError(f"{_describe(overrides)}: unknown field ({', '.join(unknown)})")
        if refused:
            raise SimConfigError(
                f"{_describe(overrides)}: refused by the plugin's checks ({', '.join(refused)})"
            )
        for weather, seed in itertools.product(weathers, seeds):
            for pi_hold, tpi_vt in itertools.product(
                _axis(args.pi_hold, has_pi), _axis(args.tpi_vt, has_tpi)
            ):
                for name in names:
                    spec = RunSpec(
                        args.house,
                        name,
                        weather,
                        seed,
                        days_s,
                        restart_at_s=restart_at,
                        pi_hold=pi_hold,
                        tpi_vt=tpi_vt,
                        vt_unknown=vt_unknown,
                        sensor_gap=sensor_gap,
                        overrides=overrides if kinds.get(name) is Kind.ZBD else (),
                        overrun_s=args.overrun,
                        vt_delay_s=args.vt_delay,
                        cycle=cycle,
                    )
                    check_spec(spec)
                    specs.append(spec)
    return specs


def _number(value: object) -> str:
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, float):
        return f"{value:.6g}"
    return str(value)


def _overrides_text(spec: RunSpec) -> str:
    return ";".join(f"{key}={_number(value)}" for key, value in spec.overrides)


def _flags_text(metrics: RunMetrics) -> str:
    return ";".join(
        f"{zone}:{reason}@{when:.0f}"
        for zone, found in metrics.flags.items()
        for reason, when in found
    )


def _write_csv(path: Path, header: list[str], rows: list[list[str]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)


def _label(done: _Done) -> list[str]:
    spec, metrics = done.spec, done.metrics
    return [
        metrics.house,
        metrics.weather,
        metrics.variant,
        str(metrics.pi_hold),
        str(metrics.tpi_vt),
        str(metrics.seed),
        _overrides_text(spec),
        "" if spec.cycle is None else f"{spec.cycle[0]}={_number(float(spec.cycle[1]))}",
    ]


LABEL = ["house", "weather", "variant", "pi_hold", "tpi_vt", "seed", "overrides", "cycle"]


def _label_text(done: _Done) -> str:
    """The label in one line of text; the cycle only when one was given."""
    *label, cycle = _label(done)
    return " ".join([*label, f"cycle {cycle}"] if cycle else label)


def _write_outputs(
    out: Path,
    argv: Sequence[str],
    done: list[_Done],
    verdicts: list[tuple[_Done, tuple[Verdict, ...]]],
    notes: list[str],
    stopped: str | None,
) -> None:
    out.mkdir(parents=True, exist_ok=True)
    scalar = [
        f.name
        for f in fields(RunMetrics)
        if f.name not in ("house", "weather", "variant", "pi_hold", "tpi_vt", "seed", "zones")
        and f.name not in ("defer_s", "flags")
    ]
    runs = [
        [
            *_label(d),
            *(_number(getattr(d.metrics, name)) for name in scalar),
            ";".join(f"{k}={v:.0f}" for k, v in sorted(d.metrics.defer_s.items())),
            _flags_text(d.metrics),
        ]
        for d in done
    ]
    _write_csv(out / "runs.csv", [*LABEL, *scalar, "defer_s", "flags"], runs)
    zone_fields = [
        "short_01_s",
        "short_05_s",
        "worst_k",
        "longest_cold_s",
        "episodes",
        "served",
        "unservable",
        "worst_wait_s",
        "flips_max_h",
        "flips_mean_h",
        "chatter",
        "heat_kwh",
    ]
    zone_rows = []
    for d in done:
        for z in d.metrics.zones:
            means = "" if z.window_means is None else ";".join(f"{m:.4f}" for m in z.window_means)
            zone_rows.append(
                [*_label(d), z.name, *(_number(getattr(z, name)) for name in zone_fields), means]
            )
    _write_csv(out / "zones.csv", [*LABEL, "zone", *zone_fields, "window_means"], zone_rows)
    verdict_rows = [
        [*_label(d), v.criterion.value, str(v.passed), str(v.house_finding), v.detail]
        for d, vs in verdicts
        for v in vs
    ]
    _write_csv(
        out / "verdicts.csv",
        [*LABEL, "criterion", "passed", "house_finding", "detail"],
        verdict_rows,
    )
    lines = [f"runs: {len(done)}"]
    if stopped is not None:
        lines.append(f"stopped: {stopped}")
    lines.extend(notes)
    for d, vs in verdicts:
        failed = [v for v in vs if not v.passed]
        label = _label_text(d)
        if not failed:
            lines.append(f"{label}: all criteria pass")
        for v in failed:
            kind = "house finding" if v.house_finding else "FAILS"
            lines.append(f"{label}: {v.criterion.value} {kind}: {v.detail}")
    (out / "summary.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (out / "spec.txt").write_text(
        "argv: " + " ".join(argv) + "\n" + "\n".join(repr(d.spec) for d in done) + "\n",
        encoding="utf-8",
    )
    for index, d in enumerate(done):
        if d.trace is not None:
            _write_trace(out / f"trace-{index:03d}-{d.spec.weather}-{d.spec.variant}.csv", d)


def _write_trace(path: Path, done: _Done) -> None:
    trace = done.trace
    assert trace is not None
    every = max(1, round(60.0 / done.spec.dt_s))
    header = ["t_s", "called", "burner_w", "defer"]
    for name in trace.names:
        header += [f"{name}.true_c", f"{name}.demand", f"{name}.asked", f"{name}.open"]
    rows = []
    for i in range(0, len(trace), every):
        row = [
            f"{trace.t_s[i]:.0f}",
            str(trace.called[i]),
            f"{trace.burner_w[i]:.0f}",
            trace.defer[i] or "",
        ]
        for name in trace.names:
            row += [
                f"{trace.true_c[name][i]:.3f}",
                f"{trace.demand[name][i]:.3f}",
                str(trace.asked[name][i]),
                str(trace.open[name][i]),
            ]
        rows.append(row)
    _write_csv(path, header, rows)


COMPARE_KEYS = (
    "needless_zbd_s",
    "needless_defer_s",
)
COMPARE_ZONE_KEYS = ("short_01_s", "short_05_s", "worst_k", "longest_cold_s", "worst_wait_s")


def _read_csv(path: Path) -> list[dict[str, str]]:
    try:
        with path.open(newline="", encoding="utf-8") as handle:
            return list(csv.DictReader(handle))
    except OSError as exc:
        raise SimConfigError(f"--compare: cannot read {str(path)!r} ({exc.strerror})") from None


def _read_number(row: dict[str, str], name: str, kind: str, path: Path, required: bool) -> float:
    text = row.get(name)
    if text is None or text == "":
        if required:
            what = (
                "has no column" if text is None else f"has an empty cell in {_where(row)}, column"
            )
            raise SimConfigError(f"--compare: {str(path)!r} {what} '{name}'")
        return 0
    where = _where(row)
    try:
        number = float(text)
    except ValueError:
        raise SimConfigError(
            f"--compare: {str(path)!r}, {where}: '{name}' = {text!r} is not a number"
        ) from None
    if not math.isfinite(number):
        raise SimConfigError(
            f"--compare: {str(path)!r}, {where}: '{name}' = {text!r} is not a finite number"
        )
    # every figure read is a time, a count, an energy or a shortfall: none is below 0
    if number < 0.0:
        raise SimConfigError(f"--compare: {str(path)!r}, {where}: '{name}' = {text!r} is negative")
    return int(number) if kind == "int" else number


def _where(row: dict[str, str]) -> str:
    """The cell of a row, for a message."""
    parts = [row.get(name, "?") for name in ("house", "weather", "variant", "seed", "zone")]
    return "cell " + "/".join(part for part in parts if part != "?")


def _cell(row: dict[str, str], path: Path) -> tuple[str, ...]:
    try:
        return tuple(row[name] for name in LABEL)
    except KeyError as exc:
        raise SimConfigError(f"--compare: {str(path)!r} has no column {exc}") from None


def _zone_row(row: dict[str, str], path: Path) -> ZoneMetrics:
    values: dict[str, Any] = {}
    for f in fields(ZoneMetrics):
        if f.name in ("name", "window_means"):
            continue
        number = _read_number(row, f.name, str(f.type), path, f.name in COMPARE_ZONE_KEYS)
        values[f.name] = number
    text = row.get("window_means", "")
    try:
        means = tuple(float(part) for part in text.split(";")) if text else None
    except ValueError:
        means = ()
    if means is not None and (len(means) != 3 or not all(math.isfinite(m) for m in means)):
        raise SimConfigError(
            f"--compare: {str(path)!r}, {_where(row)}: 'window_means' = {text!r} "
            "is not three finite numbers"
        )
    return ZoneMetrics(name=row.get("zone", ""), window_means=means, **values)


def _load_runs(folder: Path) -> list[RunMetrics]:
    """The plugin's runs of a result folder (runs.csv and zones.csv), as metrics."""
    runs_path, zones_path = folder / "runs.csv", folder / "zones.csv"
    zones: dict[tuple[str, ...], list[ZoneMetrics]] = {}
    for row in _read_csv(zones_path):
        zones.setdefault(_cell(row, zones_path), []).append(_zone_row(row, zones_path))
    runs: list[RunMetrics] = []
    for row in _read_csv(runs_path):
        if not row.get("variant", "").startswith("zbd"):
            continue
        values: dict[str, Any] = {}
        for f in fields(RunMetrics):
            if f.name in ("house", "weather", "variant", "pi_hold", "tpi_vt", "seed"):
                continue
            if f.name in ("zones", "defer_s", "flags"):
                continue
            values[f.name] = _read_number(
                row, f.name, str(f.type), runs_path, f.name in COMPARE_KEYS
            )
        cell = _cell(row, runs_path)
        runs.append(
            RunMetrics(
                house=row["house"],
                weather=row["weather"],
                variant=row["variant"],
                pi_hold=row["pi_hold"] == "True",
                tpi_vt=row["tpi_vt"] == "True",
                seed=int(_read_number(row, "seed", "int", runs_path, True)),
                zones=tuple(zones.get(cell, ())),
                defer_s={},
                flags={},
                **values,
            )
        )
    return runs


def _failed_criteria(folder: Path) -> list[str]:
    """What a result folder's own verdicts failed (a house finding is not a failure)."""
    path = folder / "verdicts.csv"
    return [
        f"{' '.join(row.get(name, '') for name in LABEL[:6])}: {row.get('criterion', '')}: "
        f"{row.get('detail', '')}"
        for row in _read_csv(path)
        if row.get("passed") == "False" and row.get("house_finding") != "True"
    ]


def _require_verdicts(folder: Path, runs: Sequence[RunMetrics]) -> None:
    """Refuse a folder in which a plugin run has no verdict rows (made without baselines)."""
    judged = {
        tuple(row.get(name, "") for name in LABEL[:6]) for row in _read_csv(folder / "verdicts.csv")
    }
    for run in runs:
        cell = (
            run.house,
            run.weather,
            run.variant,
            str(run.pi_hold),
            str(run.tpi_vt),
            str(run.seed),
        )
        if cell not in judged:
            raise SimConfigError(
                f"--compare: {str(folder)!r} has a plugin run without verdicts "
                f"({'/'.join(cell)}): it was made without baselines"
            )


def _cycles(folder: Path) -> dict[tuple[str, ...], str]:
    """The zone cycle (``--cycle``, empty: the house's own) of each plugin run of a folder."""
    path = folder / "runs.csv"
    return {
        _cell(row, path)[:6]: row["cycle"] or ""
        for row in _read_csv(path)
        if row.get("variant", "").startswith("zbd")
    }


def _require_same_cycles(base: Path, cand: Path) -> None:
    """Refuse two folders whose runs of the same cell were made with different zone cycles."""
    other = _cycles(cand)
    for cell, cycle in _cycles(base).items():
        if other.get(cell, cycle) != cycle:
            raise SimConfigError(
                f"--compare: cycle differs in cell {'/'.join(cell)}: "
                f"{cycle or 'not set'} in the base, {other[cell] or 'not set'} in the candidate"
            )


def _compare_main(base: Path, cand: Path, out: Path, arguments: Sequence[str]) -> int:
    """``--compare``: D-12 on two result folders; ``compare.txt`` into ``out``; exit 0 when the
    candidate replaces the base, 1 when not, 2 when refused."""
    try:
        draft, other = _load_runs(base), _load_runs(cand)
        for folder, runs in ((base, draft), (cand, other)):
            if not runs:
                raise SimConfigError(f"--compare: no plugin run in {str(folder)!r}")
            _require_verdicts(folder, runs)
        _require_same_cycles(base, cand)
        result = compare(draft, other)
        failed = _failed_criteria(cand)
    except SimConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_REFUSED
    except ValueError as exc:
        print(f"error: --compare: {exc}", file=sys.stderr)
        return EXIT_REFUSED
    replaces = result.replaces and not failed
    lines = [
        f"base: {base}",
        f"candidate: {cand}",
        f"plugin runs compared: {len(draft)}",
        f"comfort no worse: {result.comfort_ok}",
        *(f"  worse: {text}" for text in result.worsened),
        f"needless call, base: {result.needless_draft_s:.0f} s, candidate: "
        f"{result.needless_other_s:.0f} s",
        f"gain (mean over the seeds): {result.gain_s:.0f} s = {100 * result.gain_share:.1f} %, "
        f"seed spread {result.seed_spread_s:.0f} s; gain counts: {result.gain}",
        f"the candidate's own criteria: {'all pass' if not failed else 'FAIL'}",
        *(f"  fails: {text}" for text in failed),
        f"verdict: the candidate {'replaces' if replaces else 'does not replace'} the base",
    ]
    out.mkdir(parents=True, exist_ok=True)
    (out / "compare.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (out / "spec.txt").write_text("argv: " + " ".join(arguments) + "\n", encoding="utf-8")
    print(lines[-1])
    return 0 if replaces else EXIT_FAILED


def main(argv: Sequence[str] | None = None) -> int:
    """The command line; the exit code: 0 pass, 1 a criterion fails, 2 refused, 3 stopped, 4 no
    plugin run judged."""
    arguments = list(sys.argv[1:] if argv is None else argv)
    try:
        args = _parser().parse_args(arguments)
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else EXIT_REFUSED
    out: Path | None = args.out
    if out is None:
        print("error: --out is required", file=sys.stderr)
        return EXIT_REFUSED
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        print(f"error: --out {str(out)!r} — exists and is not an empty directory", file=sys.stderr)
        return EXIT_REFUSED
    if args.compare is not None:
        if args.house is not None:
            print("error: --compare makes no runs: give it without --house", file=sys.stderr)
            return EXIT_REFUSED
        return _compare_main(args.compare[0], args.compare[1], out, arguments)
    if args.house is None:
        print("error: --house is required (or --compare)", file=sys.stderr)
        return EXIT_REFUSED
    try:
        specs = _plan(args)
    except SimConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_REFUSED

    started = time.monotonic()
    done: list[_Done] = []
    seen: set[RunSpec] = set()
    stopped: str | None = None
    for spec in specs:
        if spec in seen:
            continue
        if len(done) >= args.max_runs:
            stopped = f"--max-runs {args.max_runs} reached"
            break
        if time.monotonic() - started > args.max_minutes * 60.0:
            stopped = f"--max-minutes {args.max_minutes:g} reached"
            break
        try:
            metrics, trace = run_one(spec, keep_trace=args.trace)
        except SimConfigError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return EXIT_REFUSED
        seen.add(spec)
        done.append(_Done(spec, metrics, trace))

    verdicts, notes = _judge_all(done)
    if not verdicts:
        notes.append("no plugin run was judged: nothing was checked against the criteria")
    _write_outputs(out, arguments, done, verdicts, notes, stopped)
    print(f"{len(done)} runs written to {out}" + (f"; stopped: {stopped}" if stopped else ""))
    if not verdicts:
        print("no plugin run was judged (exit 4)", file=sys.stderr)
    if stopped is not None:
        return EXIT_STOPPED
    if not verdicts:
        return EXIT_NO_ZBD
    failed = any(not v.passed and not v.house_finding for _, vs in verdicts for v in vs)
    return EXIT_FAILED if failed else 0


def _judge_all(done: list[_Done]) -> tuple[list[tuple[_Done, tuple[Verdict, ...]]], list[str]]:
    """Each plugin run against the baselines of its cell that were run."""
    cells: dict[tuple[str, str, bool, bool, int], dict[str, RunMetrics]] = {}
    for d in done:
        m = d.metrics
        if m.variant.startswith("vt_") and not d.spec.overrides:
            cells.setdefault((m.house, m.weather, m.pi_hold, m.tpi_vt, m.seed), {})[m.variant] = m
    verdicts: list[tuple[_Done, tuple[Verdict, ...]]] = []
    notes: list[str] = []
    for d in done:
        m = d.metrics
        if not m.variant.startswith("zbd"):
            continue
        baselines = cells.get((m.house, m.weather, m.pi_hold, m.tpi_vt, m.seed), {})
        if "vt_count" not in baselines:
            notes.append(f"not judged (no vt_count baseline ran): {_label_text(d)}")
            continue
        judged = judge(m, baselines, HOUSES[m.house]())
        verdicts.append((d, judged))
        for v in judged:
            if v.criterion in (Criterion.GAS, Criterion.NEEDLESS) and NO_WARM_BASELINE in v.detail:
                outcome = "passes" if v.passed else "FAILS"
                notes.append(f"{v.criterion.value} {outcome}, {NO_WARM_BASELINE}: {_label_text(d)}")
    return verdicts, notes


if __name__ == "__main__":
    sys.exit(main())
