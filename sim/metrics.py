"""What a run is measured on, streamed step by step (no trace is kept unless asked).

Every record stands for the step that **starts** at its ``t_s`` and lasts until the next record's
``t_s`` (the last one for as long as the one before it): the interval is counted with the state the
record holds. Only records from ``measured_from_s`` on are measured; earlier ones only set the
state the first measured record is compared with. "True" is the space's temperature, not the
sensor's. Every float limit is compared one way (``exceeds`` / ``reaches``).
"""

from __future__ import annotations

import math
from array import array
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field, replace
from typing import Literal

from custom_components.vtherm_fine_grained_demand.core.params import HouseParams, ZoneParams

from .model import Device, House, Zone

EPS = 1e-9
COMFORT_K = 0.5
"""A zone this far short of its setpoint is cold (O6)."""
COMFORT_S = 3600.0
"""…and may be so for this long at most (O6)."""
NEED_K = 0.1
"""A zone this far short of its setpoint needs heat (VT #2345's figure)."""
PLANT_ON = 0.95
"""G36's reset request, Addendum h §5.6.8.3 c — a zone needs heat while its valve is wide open: on
when its demand reaches this… (the judge's own figures, never the plugin's; not the plugin's
95/10 plant request)"""
PLANT_OFF = 0.85
"""…and held until its demand is under this."""
CHATTER_S = 60.0
"""A spell shorter than this is chatter (ISA-18.2's order)."""
GAS_TOLERANCE = 0.01
NEEDLESS_TOLERANCE = (0.01, 60.0)
"""A share and a time: the larger is the tolerance."""
SERVED_MARGIN_S = 60.0
EPISODE_GAP_S = 300.0
"""Cold spells closer than this are one episode."""
WITHIN_K = 0.1
"""A zone within this of its setpoint counts as held (the demand windows)."""
J_PER_KWH = 3.6e6

Source = Literal["fgd", "vt"]
Flags = Mapping[str, tuple[tuple[str, float], ...]]


def exceeds(x: float, limit: float) -> bool:
    """Whether ``x`` is over ``limit``: ``x > limit + EPS``."""
    return x > limit + EPS


def _reads_demand(demand: float | None) -> bool:
    """Whether a zone's demand, as VT reads it, is over 0 (``None``: VT reads none)."""
    return demand is not None and demand > 0.0


def reaches(x: float, limit: float) -> bool:
    """Whether ``x`` is at ``limit`` or over: ``x >= limit - EPS``."""
    return x >= limit - EPS


@dataclass(frozen=True, slots=True)
class StepRecord:
    t_s: float
    called: bool
    """The boiler's applied call."""
    source: Source
    """Whose decision the call is: the plugin's own answer, or VT's (a baseline, or a defer)."""
    asked: Mapping[str, bool]
    """Each zone: the plugin asks for heat (its request over 0)."""
    true_c: Mapping[str, float]
    demand: Mapping[str, float | None]
    open_zones: frozenset[str]
    """The zones physically open."""
    burner_w: float
    started: bool
    """The burner started at this step."""
    requests: Mapping[str, float]
    weights: Mapping[str, float]
    defer_reason: str | None
    emitted_w: Mapping[str, float]
    """Each zone's heat into its space, W."""
    outdoor_c: float = 0.0
    """The outdoor temperature of the step."""


@dataclass(slots=True)
class Trace:
    """The run's records as columns; built only when asked (tests, ``--trace``)."""

    measured_from_s: float
    names: tuple[str, ...]
    t_s: array[float] = field(default_factory=lambda: array("d"))
    called: array[int] = field(default_factory=lambda: array("b"))
    fgd: array[int] = field(default_factory=lambda: array("b"))
    burner_w: array[float] = field(default_factory=lambda: array("d"))
    outdoor_c: array[float] = field(default_factory=lambda: array("d"))
    started: array[int] = field(default_factory=lambda: array("b"))
    defer: list[str | None] = field(default_factory=list)
    weights: dict[str, float] = field(default_factory=dict)
    asked: dict[str, array[int]] = field(default_factory=dict)
    true_c: dict[str, array[float]] = field(default_factory=dict)
    demand: dict[str, array[float]] = field(default_factory=dict)
    requests: dict[str, array[float]] = field(default_factory=dict)
    emitted_w: dict[str, array[float]] = field(default_factory=dict)
    open: dict[str, array[int]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for name in self.names:
            self.asked[name] = array("b")
            self.true_c[name] = array("d")
            self.demand[name] = array("d")
            self.requests[name] = array("d")
            self.emitted_w[name] = array("d")
            self.open[name] = array("b")

    def append(self, step: StepRecord) -> None:
        self.t_s.append(step.t_s)
        self.called.append(1 if step.called else 0)
        self.fgd.append(1 if step.source == "fgd" else 0)
        self.burner_w.append(step.burner_w)
        self.outdoor_c.append(step.outdoor_c)
        self.started.append(1 if step.started else 0)
        self.defer.append(step.defer_reason)
        for name in self.names:
            self.weights[name] = step.weights[name]
            self.asked[name].append(1 if step.asked[name] else 0)
            self.true_c[name].append(step.true_c[name])
            demand = step.demand[name]
            self.demand[name].append(math.nan if demand is None else demand)
            self.requests[name].append(step.requests[name])
            self.emitted_w[name].append(step.emitted_w[name])
            self.open[name].append(1 if name in step.open_zones else 0)

    def __len__(self) -> int:
        return len(self.t_s)

    def records(self) -> Iterator[StepRecord]:
        for i in range(len(self.t_s)):
            yield StepRecord(
                self.t_s[i],
                bool(self.called[i]),
                "fgd" if self.fgd[i] else "vt",
                {n: bool(self.asked[n][i]) for n in self.names},
                {n: self.true_c[n][i] for n in self.names},
                {
                    n: (None if math.isnan(self.demand[n][i]) else self.demand[n][i])
                    for n in self.names
                },
                frozenset(n for n in self.names if self.open[n][i]),
                self.burner_w[i],
                bool(self.started[i]),
                {n: self.requests[n][i] for n in self.names},
                dict(self.weights),
                self.defer[i],
                {n: self.emitted_w[n][i] for n in self.names},
                self.outdoor_c[i],
            )


@dataclass(frozen=True, slots=True)
class ZoneMetrics:
    name: str
    short_01_s: float
    short_05_s: float
    worst_k: float
    longest_cold_s: float
    episodes: int
    """Servable episodes of a shortfall reaching ``COMFORT_K``."""
    served: int
    unservable: int
    """Episodes in which the zone's demand stayed where it cannot open its emitter: reported
    apart, not judged."""
    worst_wait_s: float
    flips_max_h: int
    flips_mean_h: float
    chatter: int
    """The plugin's asking/not spells shorter than ``CHATTER_S``."""
    heat_kwh: float
    window_means: tuple[float, float, float] | None


@dataclass(frozen=True, slots=True)
class RunMetrics:
    house: str
    weather: str
    variant: str
    pi_hold: bool
    tpi_vt: bool
    seed: int
    zones: tuple[ZoneMetrics, ...]
    needless_fgd_s: float
    needless_defer_s: float
    warm_call_s: float
    bypass_fire_fgd_s: float
    bypass_fire_defer_s: float
    call_unopen_fgd_s: float
    call_unopen_defer_s: float
    call_starts: int
    short_spells_fgd: int
    short_spells_defer: int
    gas_kwh: float
    starts: int
    burn_median_s: float
    burn_min_s: float
    warm_heat_kwh: float
    group_only_s: float
    defer_s: Mapping[str, float]
    flags: Flags
    warm_starts_fgd: int = 0
    """The plugin's own call starts while every open zone was at or above its setpoint."""
    solo_unopen_fgd_s: float = 0.0
    """The plugin's own call on while one zone of weight over 1 asked alone and was shut."""
    lowflow_fire_s: float = 0.0
    """The burner firing while the heat the emitters actually give (their summed output) is under
    the burner's minimum output (shown, not a criterion)."""


class _Spells:
    """The spells of a boolean signal shorter than a limit, by the source of the spell's start. A
    spell counts only when both its start and its end were seen in the measured time."""

    __slots__ = ("limit", "short", "source", "start", "value")

    def __init__(self, limit: float) -> None:
        self.limit = limit
        self.short: dict[str, int] = {"fgd": 0, "vt": 0}
        self.value: bool | None = None
        self.start: float | None = None
        self.source: str = "vt"

    def feed(self, value: bool, t_s: float, source: str, measured: bool) -> None:
        if self.value is None:
            self.value, self.start, self.source = value, None, source
            return
        if value == self.value:
            return
        if self.start is not None and not reaches(t_s - self.start, self.limit):
            self.short[self.source] += 1
        self.value, self.start, self.source = value, (t_s if measured else None), source


class _ZoneAcc:
    """One zone's running measures."""

    def __init__(self, zone: Zone, zone_params: ZoneParams) -> None:
        self.zone = zone
        self.name = zone.name
        self.setpoint = zone.setpoint_c
        self.threshold = zone.threshold
        self.wait_limit = zone_params.wait_s + zone_params.persist_s + SERVED_MARGIN_S
        if zone.device is Device.SWITCH:
            self.wait_limit += zone.cycle_s
        self.window_s = max(zone.cycle_s, zone_params.persist_s)
        self.short_01 = 0.0
        self.short_05 = 0.0
        self.worst = 0.0
        self.longest_cold = 0.0
        self.episodes = 0
        self.served = 0
        self.unservable = 0
        self.worst_wait = 0.0
        self.ep_start: float | None = None
        self.ep_end = 0.0
        self.ep_servable = False
        self.ep_gap_open = False
        self.ep_served: float | None = None
        self.ep_run = 0.0
        self.ep_longest = 0.0
        self.prev_asked: bool | None = None
        self.plant = False
        self.flips_total = 0
        self.flips_hour: dict[int, int] = {}
        self.spells = _Spells(CHATTER_S)
        self.heat_j = 0.0
        self.w_start: float | None = None
        self.w_sum = 0.0
        self.w_known = 0.0
        self.w_held = True
        self.means: list[float] = []


def _percentile(sorted_values: list[float], share: float) -> float:
    """The nearest-rank percentile of an ascending list."""
    rank = max(1, math.ceil(share * len(sorted_values) - EPS))
    return sorted_values[rank - 1]


class Accumulator:
    """Streams the metrics of one run; ``add`` the records in time order, then ``result``."""

    def __init__(
        self,
        house: House,
        zone: ZoneParams,
        house_params: HouseParams,
        measured_from_s: float,
    ) -> None:
        self._house = house
        self._call_on = house_params.call_on
        self._from = measured_from_s
        self._zones = {z.name: _ZoneAcc(z, zone) for z in house.zones}
        self._group_of: dict[str, int] = {}
        for index, group in enumerate(house.groups):
            for member in group:
                self._group_of[member] = index
        self._pending: StepRecord | None = None
        self._last_dt = 0.0
        self._prev_called: bool | None = None
        self._call_spells = _Spells(CHATTER_S)
        self._burn_on = False
        self._burn_start: float | None = None
        self._burns: list[float] = []
        self._span_s = 0.0
        self._needless = {"fgd": 0.0, "vt": 0.0}
        self._bypass = {"fgd": 0.0, "vt": 0.0}
        self._unopen = {"fgd": 0.0, "vt": 0.0}
        self._warm_call = 0.0
        self._call_starts = 0
        self._starts = 0
        self._gas_j = 0.0
        self._warm_heat_j = 0.0
        self._group_only = 0.0
        self._defer: dict[str, float] = {}
        self._warm_starts = 0
        self._solo_unopen = 0.0
        self._lowflow = 0.0

    def add(self, step: StepRecord) -> None:
        pending = self._pending
        if pending is not None:
            dt = step.t_s - pending.t_s
            if not dt > 0.0:
                raise ValueError(f"records out of order: {pending.t_s!r} then {step.t_s!r}")
            self._last_dt = dt
            self._consume(pending, dt)
        self._pending = step

    def result(self, flags: Flags) -> RunMetrics:
        pending = self._pending
        if pending is not None and self._last_dt > 0.0:
            self._consume(pending, self._last_dt)
        self._pending = None
        for acc in self._zones.values():
            self._close(acc)
        boiler = self._house.boiler
        gas = self._gas_j / boiler.efficiency + self._starts * boiler.start_loss_s * boiler.max_w
        burns = sorted(self._burns)
        median = 0.0 if not burns else (burns[len(burns) // 2] + burns[(len(burns) - 1) // 2]) / 2.0
        hours = self._span_s / 3600.0
        zones = tuple(self._zone_metrics(acc, hours) for acc in self._zones.values())
        return RunMetrics(
            self._house.name,
            "",
            "",
            False,
            False,
            0,
            zones,
            self._needless["fgd"],
            self._needless["vt"],
            self._warm_call,
            self._bypass["fgd"],
            self._bypass["vt"],
            self._unopen["fgd"],
            self._unopen["vt"],
            self._call_starts,
            self._call_spells.short["fgd"],
            self._call_spells.short["vt"],
            gas / J_PER_KWH,
            self._starts,
            median,
            burns[0] if burns else 0.0,
            self._warm_heat_j / J_PER_KWH,
            self._group_only,
            dict(self._defer),
            flags,
            self._warm_starts,
            self._solo_unopen,
            self._lowflow,
        )

    # -- internals ---------------------------------------------------------------------------

    def _zone_metrics(self, acc: _ZoneAcc, hours: float) -> ZoneMetrics:
        means = sorted(acc.means)
        window = (_percentile(means, 0.5), _percentile(means, 0.9), means[-1]) if means else None
        return ZoneMetrics(
            acc.name,
            acc.short_01,
            acc.short_05,
            acc.worst,
            acc.longest_cold,
            acc.episodes,
            acc.served,
            acc.unservable,
            acc.worst_wait,
            max(acc.flips_hour.values(), default=0),
            acc.flips_total / hours if hours > 0.0 else 0.0,
            sum(acc.spells.short.values()),
            acc.heat_j / J_PER_KWH,
            window,
        )

    def _close(self, acc: _ZoneAcc) -> None:
        start = acc.ep_start
        if start is None:
            return
        end = acc.ep_end
        if acc.ep_servable:
            acc.episodes += 1
            first = acc.ep_served
            reached = first if first is not None and first < end else end
            wait = reached - start
            acc.worst_wait = max(acc.worst_wait, wait)
            if not exceeds(wait, acc.wait_limit):
                acc.served += 1
            acc.longest_cold = max(acc.longest_cold, acc.ep_longest, acc.ep_run)
        else:
            acc.unservable += 1
        acc.ep_start = None
        acc.ep_servable = False
        acc.ep_gap_open = False
        acc.ep_served = None
        acc.ep_run = 0.0
        acc.ep_longest = 0.0

    def _consume(self, rec: StepRecord, dt: float) -> None:
        t = rec.t_s
        measured = t >= self._from - EPS
        source = rec.source
        called = rec.called
        burning = rec.burner_w > 0.0
        self._call_spells.feed(called, t, source, measured)
        started_call = measured and called and self._prev_called is False
        self._prev_called = called
        if burning != self._burn_on:
            if burning:
                self._burn_start = t if measured else None
            elif self._burn_start is not None:
                self._burns.append(t - self._burn_start)
                self._burn_start = None
            self._burn_on = burning
        for name, acc in self._zones.items():
            # G36's reset request the judge holds on VT's demand (D-28, D-33); the latch runs
            # through the warm-up too, so its state at the start of the measured days is real
            demand = rec.demand[name]
            if demand is not None:
                if demand >= PLANT_ON - EPS:
                    acc.plant = True
                elif demand < PLANT_OFF - EPS:
                    acc.plant = False
            asked = rec.asked[name]
            acc.spells.feed(asked, t, source, measured)
            if measured and acc.prev_asked is not None and asked != acc.prev_asked:
                acc.flips_total += 1
                bucket = int((t - self._from) // 3600.0)
                acc.flips_hour[bucket] = acc.flips_hour.get(bucket, 0) + 1
            acc.prev_asked = asked
        if not measured:
            return

        self._span_s += dt
        if started_call:
            self._call_starts += 1
        if rec.started:
            self._starts += 1
        self._gas_j += rec.burner_w * dt
        if rec.defer_reason is not None:
            self._defer[rec.defer_reason] = self._defer.get(rec.defer_reason, 0.0) + dt
        shortfalls = {name: acc.setpoint - rec.true_c[name] for name, acc in self._zones.items()}
        none_open = not rec.open_zones
        if called:
            if not any(
                not acc.zone.broken
                and (
                    acc.plant
                    or (
                        reaches(shortfalls[name], NEED_K)
                        and (name in rec.open_zones or _reads_demand(rec.demand[name]))
                    )
                )
                for name, acc in self._zones.items()
            ):
                self._needless[source] += dt
            if self._all_warm(rec, shortfalls):
                self._warm_call += dt
            if none_open:
                self._unopen[source] += dt
            if source == "fgd":
                self._group_and_solo(rec, dt)
        if burning and none_open:
            self._bypass[source] += dt
        elif burning and sum(rec.emitted_w.values()) < self._house.boiler.min_w:
            self._lowflow += dt
        if (
            started_call
            and source == "fgd"
            and not none_open
            and all(not exceeds(shortfalls[zone], 0.0) for zone in rec.open_zones)
        ):
            self._warm_starts += 1
        for name, acc in self._zones.items():
            self._zone_step(acc, rec, dt, shortfalls[name])

    def _all_warm(self, rec: StepRecord, shortfalls: Mapping[str, float]) -> bool:
        for name, short in shortfalls.items():
            demand = rec.demand[name]
            idle = demand is None or demand <= 0.0
            if not (exceeds(-short, NEED_K) or idle):
                return False
        return True

    def _group_and_solo(self, rec: StepRecord, dt: float) -> None:
        plain = 0.0
        grouped = 0.0
        best: dict[int, float] = {}
        for name in self._zones:
            if name not in rec.open_zones:
                continue
            weighted = rec.weights[name] * rec.requests[name]
            plain += weighted
            group = self._group_of.get(name)
            if group is None:
                grouped += weighted
            else:
                best[group] = max(best.get(group, 0.0), weighted)
        grouped += sum(best.values())
        if reaches(plain, self._call_on) and not reaches(grouped, self._call_on):
            self._group_only += dt
        askers = [name for name in self._zones if rec.requests[name] > 0.0]
        if len(askers) == 1:
            name = askers[0]
            if rec.weights[name] > 1.0 and name not in rec.open_zones:
                self._solo_unopen += dt

    def _zone_step(self, acc: _ZoneAcc, rec: StepRecord, dt: float, short: float) -> None:
        t = rec.t_s
        name = acc.name
        if exceeds(short, 0.1):
            acc.short_01 += dt
        if exceeds(short, COMFORT_K):
            acc.short_05 += dt
        acc.worst = max(acc.worst, short)
        acc.heat_j += rec.emitted_w[name] * dt
        if exceeds(-short, NEED_K):
            self._warm_heat_j += rec.emitted_w[name] * dt
        demand = rec.demand[name]

        reach = reaches(short, COMFORT_K)
        if acc.ep_start is not None and t - acc.ep_end >= EPISODE_GAP_S - EPS:
            self._close(acc)
        if reach:
            if acc.ep_start is None:
                acc.ep_start = t
            acc.ep_end = t + dt
        if acc.ep_start is not None:
            blocked = demand is not None and (demand <= 0.0 or demand < acc.threshold)
            # servability is judged on the episode only: a step of a gap counts once a later
            # step reaching the limit bridges it, never as a tail after the episode's end
            if reach:
                if not blocked or acc.ep_gap_open:
                    acc.ep_servable = True
                acc.ep_gap_open = False
            elif not blocked:
                acc.ep_gap_open = True
            if acc.ep_served is None and rec.called and name in rec.open_zones:
                acc.ep_served = t
            if exceeds(short, COMFORT_K):
                acc.ep_run += dt
            else:
                acc.ep_longest = max(acc.ep_longest, acc.ep_run)
                acc.ep_run = 0.0

        if acc.w_start is None:
            acc.w_start = t
            acc.w_sum = acc.w_known = 0.0
            acc.w_held = True
        if demand is not None:
            acc.w_sum += demand * dt
            acc.w_known += dt
        if exceeds(abs(short), WITHIN_K):
            acc.w_held = False
        if t + dt - acc.w_start >= acc.window_s - EPS:
            if acc.w_held and acc.w_known > 0.0:
                acc.means.append(acc.w_sum / acc.w_known)
            acc.w_start = None


def metrics_of(
    trace: Trace,
    house: House,
    zone: ZoneParams,
    house_params: HouseParams,
    flags: Flags,
) -> RunMetrics:
    """The metrics of a kept trace: the same as streaming it through an ``Accumulator``."""
    accumulator = Accumulator(house, zone, house_params, trace.measured_from_s)
    for record in trace.records():
        accumulator.add(record)
    return accumulator.result(flags)


def labelled(
    metrics: RunMetrics, weather: str, variant: str, pi_hold: bool, tpi_vt: bool, seed: int
) -> RunMetrics:
    """The metrics with the run's labels (the accumulator knows only the house)."""
    return replace(
        metrics, weather=weather, variant=variant, pi_hold=pi_hold, tpi_vt=tpi_vt, seed=seed
    )
