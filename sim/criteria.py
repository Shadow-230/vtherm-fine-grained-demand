"""The criteria the plugin's values are judged by (O6 and the plan's §5.4), and D-12's rule for
replacing a draft value.

A criterion that ``vt_count`` fails as well, in the same house and weather, is a **house finding**
(D-22): reported, not held against the plugin's values. NEEDLESS, GAS and FLAGS compare with or
read the plugin's own run, so they never are.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum

from .metrics import (
    COMFORT_K,
    COMFORT_S,
    GAS_TOLERANCE,
    NEEDLESS_TOLERANCE,
    RunMetrics,
    ZoneMetrics,
    exceeds,
    reaches,
)
from .model import House

BYPASS_S_PER_START = 10.0
"""A call may start on a shut system this long before it counts (VT's own lag)."""
REFERENCE_HOUSES = ("ref_vt_2345", "ref_floor_relay")
COMFORT_WORSE_SHARE = 0.05
COMFORT_WORSE_S = 60.0
COMFORT_WORSE_K = 0.05
GAIN_SHARE = 0.10


class Criterion(StrEnum):
    SERVED = "served"
    COMFORT = "comfort"
    NO_BYPASS = "no_bypass"
    NEEDLESS = "needless"
    FLICKER = "flicker"
    GAS = "gas"
    FLAGS = "flags"
    REFERENCE = "reference"


@dataclass(frozen=True, slots=True)
class Verdict:
    criterion: Criterion
    passed: bool
    house_finding: bool
    detail: str


def _healthy(house: House) -> set[str]:
    return {zone.name for zone in house.zones if not zone.broken}


@dataclass(frozen=True, slots=True)
class _Fault:
    """One thing a criterion fails on: a zone (or a house-wide measure), with its measure."""

    key: str
    text: str
    measure: float
    tolerance: float
    """The absolute part of the tolerance for being "no worse" than ``vt_count`` (60 s, 0.05 K)."""
    also: float = 0.0
    """A second measure that must be no worse as well (COMFORT: the time over 0.5 K short)."""


TIME_TOLERANCE_S = 60.0
WORSE_SHARE = 0.05
WARM_SHARE = 1.0 + WORSE_SHARE
NO_WARM_BASELINE = "no baseline as warm as the plugin; compared with vt_count"
"""What GAS's and NEEDLESS's detail says when no baseline is as warm as the plugin: each is then
judged against ``vt_count`` alone (D-33), never passed by default."""


def _comfort_faults(run: RunMetrics, house: House) -> list[_Fault]:
    healthy = _healthy(house)
    return [
        _Fault(
            z.name,
            f"zone '{z.name}': {z.longest_cold_s:.0f} s more than {COMFORT_K} K short "
            f"(limit {COMFORT_S:.0f} s)",
            z.longest_cold_s,
            TIME_TOLERANCE_S,
            z.short_05_s,
        )
        for z in run.zones
        if z.name in healthy and exceeds(z.longest_cold_s, COMFORT_S)
    ]


def _served_faults(run: RunMetrics, house: House) -> list[_Fault]:
    healthy = _healthy(house)
    return [
        _Fault(
            z.name,
            f"zone '{z.name}': {z.served} of {z.episodes} episodes served "
            f"(worst wait {z.worst_wait_s:.0f} s)",
            z.worst_wait_s,
            TIME_TOLERANCE_S,
        )
        for z in run.zones
        if z.name in healthy and z.served < z.episodes
    ]


def _bypass_faults(run: RunMetrics, own: bool) -> list[_Fault]:
    limit = BYPASS_S_PER_START * run.call_starts
    fire = run.bypass_fire_fgd_s if own else run.bypass_fire_defer_s
    unopen = run.call_unopen_fgd_s if own else run.call_unopen_defer_s
    faults = []
    if exceeds(fire, limit):
        text = f"burner fired {fire:.0f} s with no zone open (limit {limit:.0f} s)"
        faults.append(_Fault("fire", text, fire, TIME_TOLERANCE_S))
    if exceeds(unopen, limit):
        text = f"call on {unopen:.0f} s with no zone open (limit {limit:.0f} s)"
        faults.append(_Fault("unopen", text, unopen, TIME_TOLERANCE_S))
    return faults


def _flicker_faults(run: RunMetrics, own: bool) -> list[_Fault]:
    faults = [
        _Fault(
            z.name,
            f"zone '{z.name}': {z.chatter} request spells under the chatter limit",
            float(z.chatter),
            0.0,
        )
        for z in run.zones
        if z.chatter > 0
    ]
    spells = run.short_spells_fgd if own else run.short_spells_defer
    if spells > 0:
        text = f"{spells} call spells under the chatter limit"
        faults.append(_Fault("calls", text, float(spells), 0.0))
    return faults


def _house_finding(own: list[_Fault], base: list[_Fault]) -> bool:
    """A failure is a house finding only zone by zone, where ``vt_count`` fails as well and the
    plugin is no worse there than ``vt_count`` plus max(5 %, 60 s / 0.05 K) (D-26)."""
    if not own:
        return False
    by_key = {fault.key: fault for fault in base}
    for fault in own:
        twin = by_key.get(fault.key)
        if twin is None:
            return False
        for own_measure, base_measure in ((fault.measure, twin.measure), (fault.also, twin.also)):
            allowed = base_measure + max(WORSE_SHARE * base_measure, fault.tolerance)
            if exceeds(own_measure, allowed):
                return False
    return True


def _needless_total(run: RunMetrics) -> float:
    return run.needless_fgd_s + run.needless_defer_s


def _same_cell(fgd: RunMetrics, baselines: Mapping[str, RunMetrics]) -> None:
    for name, base in baselines.items():
        for field_name in ("house", "weather", "pi_hold", "tpi_vt", "seed"):
            if getattr(base, field_name) != getattr(fgd, field_name):
                raise ValueError(
                    f"baseline '{name}': {field_name} = {getattr(base, field_name)!r} — the run "
                    f"judged has {getattr(fgd, field_name)!r}"
                )


def comfort_baselines(baselines: Mapping[str, RunMetrics], house: House) -> tuple[str, ...]:
    """The baselines that keep the comfort criterion, in the mapping's order."""
    return tuple(name for name, run in baselines.items() if not _comfort_faults(run, house))


def better_baseline(baselines: Mapping[str, RunMetrics], house: House) -> str:
    """The baseline with the least gas among those that keep the comfort criterion; ``vt_count``
    when none does (D-9)."""
    keeping = comfort_baselines(baselines, house)
    if not keeping:
        if "vt_count" not in baselines:
            raise ValueError("no baseline keeps the comfort criterion and 'vt_count' is missing")
        return "vt_count"
    return min(keeping, key=lambda name: baselines[name].gas_kwh)


def _warmth_s(run: RunMetrics, house: House) -> tuple[float, float]:
    """The time the non-broken zones were 0.1 K and 0.5 K or more short, each summed over the
    zones."""
    healthy = _healthy(house)
    return (
        sum(z.short_01_s for z in run.zones if z.name in healthy),
        sum(z.short_05_s for z in run.zones if z.name in healthy),
    )


def warm_baselines(
    fgd: RunMetrics, baselines: Mapping[str, RunMetrics], house: House
) -> tuple[str, ...]:
    """The baselines GAS and NEEDLESS compare with (D-28, D-32): those that keep the house at
    least as warm as the plugin did: the time short of the setpoint by 0.1 K and by 0.5 K, each
    summed over the non-broken zones, at most the plugin's × 1.05 + 60 s. Passing COMFORT is not
    required (where no setting passes it, the two sums alone decide)."""
    own = _warmth_s(fgd, house)
    limits = tuple(WARM_SHARE * value + TIME_TOLERANCE_S for value in own)
    return tuple(
        name
        for name in baselines
        if not any(
            exceeds(value, limit)
            for value, limit in zip(_warmth_s(baselines[name], house), limits, strict=True)
        )
    )


def _verdict(
    criterion: Criterion, faults: Sequence[str | _Fault], also: bool, none: str
) -> Verdict:
    if not faults:
        return Verdict(criterion, True, False, none)
    texts = [fault if isinstance(fault, str) else fault.text for fault in faults]
    return Verdict(criterion, False, also, "; ".join(texts))


def judge(
    fgd: RunMetrics, baselines: Mapping[str, RunMetrics], house: House
) -> tuple[Verdict, ...]:
    """The plugin's run against the criteria, with the baselines of the same house, weather,
    ``pi_hold``, ``tpi_vt`` and seed. ``ValueError`` when a baseline is of another cell, or when
    ``vt_count`` is missing."""
    _same_cell(fgd, baselines)
    if "vt_count" not in baselines:
        raise ValueError("the baselines have no 'vt_count'")
    ref = baselines["vt_count"]
    verdicts: list[Verdict] = []

    served = _served_faults(fgd, house)
    verdicts.append(
        _verdict(
            Criterion.SERVED,
            served,
            _house_finding(served, _served_faults(ref, house)),
            "every servable episode served",
        )
    )
    comfort = _comfort_faults(fgd, house)
    verdicts.append(
        _verdict(
            Criterion.COMFORT,
            comfort,
            _house_finding(comfort, _comfort_faults(ref, house)),
            "no zone more than 0.5 K short for over an hour",
        )
    )
    bypass = _bypass_faults(fgd, True)
    verdicts.append(
        _verdict(
            Criterion.NO_BYPASS,
            bypass,
            _house_finding(bypass, _bypass_faults(ref, False)),
            "no call or burn on a shut system beyond the tolerance",
        )
    )

    warm = warm_baselines(fgd, baselines, house)
    pool = warm if warm else ("vt_count",)
    note = "" if warm else f" ({NO_WARM_BASELINE})"
    needless: list[str] = []
    lowest = min(_needless_total(baselines[name]) for name in pool)
    share, seconds = NEEDLESS_TOLERANCE
    allowed = lowest + max(share * lowest, seconds)
    own_needless = _needless_total(fgd)
    if exceeds(own_needless, allowed):
        needless.append(
            f"{own_needless:.0f} s of needless call against {lowest:.0f} s of the "
            f"baselines as warm (allowed {allowed:.0f} s){note}"
        )
    verdicts.append(
        _verdict(
            Criterion.NEEDLESS,
            needless,
            False,
            "no more needless call" if warm else NO_WARM_BASELINE,
        )
    )

    flicker = _flicker_faults(fgd, True)
    verdicts.append(
        _verdict(
            Criterion.FLICKER,
            flicker,
            _house_finding(flicker, _flicker_faults(ref, False)),
            "no chatter",
        )
    )

    gas: list[str] = []
    leanest = min(pool, key=lambda name: baselines[name].gas_kwh)
    gas_limit = (1.0 + GAS_TOLERANCE) * baselines[leanest].gas_kwh
    if exceeds(fgd.gas_kwh, gas_limit):
        gas.append(
            f"{fgd.gas_kwh:.2f} kWh of gas against {baselines[leanest].gas_kwh:.2f} kWh of "
            f"'{leanest}' (allowed {gas_limit:.2f} kWh){note}"
        )
    gas_ok = f"no more gas than '{leanest}'" if warm else NO_WARM_BASELINE
    verdicts.append(_verdict(Criterion.GAS, gas, False, gas_ok))

    flagged = {name for name, found in fgd.flags.items() if found}
    flags: list[str] = []
    for zone in house.zones:
        if not zone.broken and zone.name in flagged:
            names = ", ".join(reason for reason, _ in fgd.flags[zone.name])
            flags.append(f"zone '{zone.name}' is healthy but flagged ({names})")
        if zone.broken and zone.name not in flagged:
            flags.append(f"zone '{zone.name}' is broken and not flagged")
    verdicts.append(_verdict(Criterion.FLAGS, flags, False, "the flags are right"))

    verdicts.append(_reference(fgd, house, verdicts))
    return tuple(verdicts)


def _reference(fgd: RunMetrics, house: House, verdicts: list[Verdict]) -> Verdict:
    if house.name not in REFERENCE_HOUSES:
        return Verdict(Criterion.REFERENCE, True, False, "not a reference house")
    faults = [
        f"{verdict.criterion.value} fails: {verdict.detail}"
        for verdict in verdicts
        if not verdict.passed and not verdict.house_finding
    ]
    if house.name == "ref_vt_2345" and fgd.warm_starts_fgd > 0:
        faults.append(f"{fgd.warm_starts_fgd} calls started with every open zone at its setpoint")
    if house.name == "ref_floor_relay":
        limit = BYPASS_S_PER_START * fgd.call_starts
        if exceeds(fgd.solo_unopen_fgd_s, limit):
            faults.append(
                f"{fgd.solo_unopen_fgd_s:.0f} s of call while the floor asked alone and was shut "
                f"(limit {limit:.0f} s)"
            )
    return _verdict(Criterion.REFERENCE, faults, False, "the reference holds")


# --- D-12: the rule for a value ----------------------------------------------------------

type Key = tuple[str, str, str, bool, bool, int]


@dataclass(frozen=True, slots=True)
class Comparison:
    """A draft's runs against another value's, over the same cells (D-12 (2) and (3); (1), every
    criterion passing, is judged apart by ``judge``)."""

    comfort_ok: bool
    worsened: tuple[str, ...]
    """Each comfort measure worse by more than its tolerance, with the figures."""
    needless_draft_s: float
    needless_other_s: float
    gain_s: float
    """The mean over the seeds of what the other value saves, s."""
    gain_share: float
    seed_spread_s: float
    """The largest difference between the seeds' gains, s."""
    gain: bool
    replaces: bool
    """``comfort_ok`` and ``gain``."""


def _key(run: RunMetrics) -> Key:
    return (run.house, run.weather, run.variant, run.pi_hold, run.tpi_vt, run.seed)


def _index(runs: Sequence[RunMetrics], what: str) -> dict[Key, RunMetrics]:
    found: dict[Key, RunMetrics] = {}
    for run in runs:
        key = _key(run)
        if key in found:
            raise ValueError(f"{what}: two runs for {key!r}")
        found[key] = run
    return found


def _zone_worse(key: Key, draft: ZoneMetrics, other: ZoneMetrics) -> list[str]:
    worse: list[str] = []
    measures = (
        ("short_01_s", draft.short_01_s, other.short_01_s, COMFORT_WORSE_S),
        ("short_05_s", draft.short_05_s, other.short_05_s, COMFORT_WORSE_S),
        ("worst_k", draft.worst_k, other.worst_k, COMFORT_WORSE_K),
        ("longest_cold_s", draft.longest_cold_s, other.longest_cold_s, COMFORT_WORSE_S),
        ("worst_wait_s", draft.worst_wait_s, other.worst_wait_s, COMFORT_WORSE_S),
    )
    for name, before, after, absolute in measures:
        tolerance = max(COMFORT_WORSE_SHARE * before, absolute)
        if exceeds(after - before, tolerance):
            worse.append(
                f"{key[0]}/{key[1]}/{key[2]}/seed {key[5]} zone '{draft.name}': {name} "
                f"{before:.2f} -> {after:.2f} (tolerance {tolerance:.2f})"
            )
    return worse


def compare(draft: Sequence[RunMetrics], other: Sequence[RunMetrics]) -> Comparison:
    """D-12 on the plugin's runs of a draft value and of another, over the same cells: comfort no
    worse than the draft's by more than max(5 %, 60 s or 0.05 K) in any measure of any zone, and a
    gain in the total needless call (``needless_fgd_s`` + ``needless_defer_s``) of at least 10 %
    that is also over the seed spread (the largest difference between the seeds' gains).
    ``ValueError`` when the cells differ."""
    before = _index(draft, "draft")
    after = _index(other, "other")
    if before.keys() != after.keys():
        raise ValueError("the draft's and the other value's runs are not over the same cells")
    worsened: list[str] = []
    per_seed: dict[int, list[float]] = {}
    for key, run in before.items():
        twin = after[key]
        twins = {z.name: z for z in twin.zones}
        for zone in run.zones:
            worsened.extend(_zone_worse(key, zone, twins[zone.name]))
        pair = per_seed.setdefault(key[5], [0.0, 0.0])
        pair[0] += _needless_total(run)
        pair[1] += _needless_total(twin)
    seeds = len(per_seed)
    draft_total = sum(pair[0] for pair in per_seed.values())
    other_total = sum(pair[1] for pair in per_seed.values())
    gains = [pair[0] - pair[1] for pair in per_seed.values()]
    mean_gain = sum(gains) / seeds if seeds else 0.0
    spread = max(gains) - min(gains) if gains else 0.0
    share = mean_gain / (draft_total / seeds) if draft_total > 0.0 else 0.0
    gain = draft_total > 0.0 and reaches(share, GAIN_SHARE) and exceeds(mean_gain, spread)
    comfort_ok = not worsened
    return Comparison(
        comfort_ok,
        tuple(worsened),
        draft_total,
        other_total,
        mean_gain,
        share,
        spread,
        gain,
        comfort_ok and gain,
    )
