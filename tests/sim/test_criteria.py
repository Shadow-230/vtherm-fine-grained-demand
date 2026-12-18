"""The criteria that judge a run (plan-0.1 item D, §5.4, §6.7, §8.6), on hand-made metrics.

Each criterion is put on both sides of its limit; the limits are the plan's (O6's half a kelvin
and an hour, ten seconds per call start, one per cent of gas, one per cent or a minute of needless
time). Numbers at a boundary are exact in binary or well clear of the epsilon.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import replace
from typing import Any

import pytest

from sim.criteria import Criterion, Verdict, better_baseline, comfort_baselines, compare, judge
from sim.metrics import RunMetrics, ZoneMetrics
from sim.model import House

HouseMaker = Callable[..., House]

HEALTHY = "ok"
BROKEN = "bad"


def zone(name: str = HEALTHY, **given: Any) -> ZoneMetrics:
    fields: dict[str, Any] = {
        "name": name,
        "short_01_s": 0.0,
        "short_05_s": 0.0,
        "worst_k": 0.0,
        "longest_cold_s": 0.0,
        "episodes": 0,
        "served": 0,
        "unservable": 0,
        "worst_wait_s": 0.0,
        "flips_max_h": 0,
        "flips_mean_h": 0.0,
        "chatter": 0,
        "heat_kwh": 0.0,
        "window_means": None,
    }
    fields.update(given)
    return ZoneMetrics(**fields)


def run(variant: str = "fgd_partial", **given: Any) -> RunMetrics:
    """A run in which nothing went wrong: the healthy zone fine, the broken one flagged."""
    fields: dict[str, Any] = {
        "house": "test",
        "weather": "cold",
        "variant": variant,
        "pi_hold": False,
        "tpi_vt": False,
        "seed": 1,
        "zones": (zone(HEALTHY), zone(BROKEN, short_05_s=259200.0, worst_k=3.0)),
        "needless_fgd_s": 0.0,
        "needless_defer_s": 0.0,
        "warm_call_s": 0.0,
        "bypass_fire_fgd_s": 0.0,
        "bypass_fire_defer_s": 0.0,
        "call_unopen_fgd_s": 0.0,
        "call_unopen_defer_s": 0.0,
        "call_starts": 10,
        "short_spells_fgd": 0,
        "short_spells_defer": 0,
        "gas_kwh": 100.0,
        "starts": 10,
        "burn_median_s": 600.0,
        "burn_min_s": 300.0,
        "warm_heat_kwh": 0.0,
        "group_only_s": 0.0,
        "defer_s": {},
        "flags": {BROKEN: (("never_open", 7200.0),)},
    }
    fields.update(given)
    return RunMetrics(**fields)


def baseline(variant: str, **given: Any) -> RunMetrics:
    return run(variant, **given)


def with_zone(metrics: RunMetrics, **given: Any) -> RunMetrics:
    """The healthy zone's metrics changed."""
    return replace(metrics, zones=(zone(HEALTHY, **given), *metrics.zones[1:]))


@pytest.fixture
def house(house_factory: HouseMaker) -> House:
    base = house_factory((HEALTHY, BROKEN))
    return replace(base, zones=(base.zones[0], replace(base.zones[1], broken=True)))


def verdicts(
    fgd: RunMetrics, baselines: Mapping[str, RunMetrics] | None, house: House
) -> dict[Criterion, Verdict]:
    chosen = baselines if baselines is not None else {"vt_count": baseline("vt_count")}
    return {v.criterion: v for v in judge(fgd, chosen, house)}


# --- all well --------------------------------------------------------------------------


def test_a_run_with_nothing_wrong_passes_every_criterion(house: House):
    result = verdicts(run(), None, house)
    for criterion in Criterion:
        if criterion in result:
            assert result[criterion].passed, (criterion, result[criterion].detail)
            assert result[criterion].house_finding is False
    assert {c for c in Criterion if c is not Criterion.REFERENCE} <= set(result)


# --- COMFORT: an hour at half a kelvin -------------------------------------------------


@pytest.mark.parametrize(
    ("longest_s", "passes"),
    [(0.0, True), (3590.0, True), (3600.0, True), (3600.0 + 1e-10, True), (3610.0, False)],
)
def test_comfort_limit_is_an_hour(house: House, longest_s: float, passes: bool):
    fgd = with_zone(run(), longest_cold_s=longest_s)
    verdict = verdicts(fgd, None, house)[Criterion.COMFORT]
    assert verdict.passed is passes
    if not passes:
        assert HEALTHY in verdict.detail
        assert "3610" in verdict.detail
        assert "3600" in verdict.detail


def test_a_broken_zone_may_stay_cold(house: House):
    fgd = run()
    broken = zone(BROKEN, longest_cold_s=200000.0, short_05_s=200000.0)
    fgd = replace(fgd, zones=(fgd.zones[0], broken))
    assert verdicts(fgd, None, house)[Criterion.COMFORT].passed


def test_comfort_looks_at_every_healthy_zone(house_factory: HouseMaker):
    three = house_factory(("ok", "ok2", "bad"))
    three = replace(three, zones=(*three.zones[:2], replace(three.zones[2], broken=True)))
    metrics = run(
        zones=(zone("ok"), zone("ok2", longest_cold_s=3610.0), zone("bad")),
        flags={"bad": (("rogue", 3600.0),)},
    )
    result = verdicts(metrics, {"vt_count": replace(metrics, variant="vt_count")}, three)
    assert result[Criterion.COMFORT].passed is False
    assert "ok2" in result[Criterion.COMFORT].detail


# --- SERVED ----------------------------------------------------------------------------


def test_served_needs_every_servable_episode_served(house: House):
    good = with_zone(run(), episodes=3, served=3)
    short = with_zone(run(), episodes=3, served=2)
    assert verdicts(good, None, house)[Criterion.SERVED].passed
    failed = verdicts(short, None, house)[Criterion.SERVED]
    assert failed.passed is False
    assert HEALTHY in failed.detail


def test_a_broken_zones_unserved_episodes_do_not_count(house: House):
    fgd = run()
    broken = zone(BROKEN, episodes=5, served=0, short_05_s=259200.0)
    fgd = replace(fgd, zones=(fgd.zones[0], broken))
    assert verdicts(fgd, None, house)[Criterion.SERVED].passed


# --- NO_BYPASS: ten seconds per call start ---------------------------------------------


@pytest.mark.parametrize(
    ("fire_s", "unopen_s", "passes"),
    [
        (0.0, 0.0, True),
        (30.0, 30.0, True),
        (30.5, 0.0, False),
        (0.0, 31.0, False),
        (200.0, 0.0, False),
    ],
)
def test_no_bypass_allows_ten_seconds_per_call_start(
    house: House, fire_s: float, unopen_s: float, passes: bool
):
    fgd = run(call_starts=3, bypass_fire_fgd_s=fire_s, call_unopen_fgd_s=unopen_s)
    assert verdicts(fgd, None, house)[Criterion.NO_BYPASS].passed is passes


def test_ten_seconds_for_one_call_start_pass_and_twenty_do_not(house: House):
    one = run(call_starts=1, bypass_fire_fgd_s=10.0, call_unopen_fgd_s=10.0)
    twenty = run(call_starts=1, bypass_fire_fgd_s=20.0, call_unopen_fgd_s=0.0)
    assert verdicts(one, None, house)[Criterion.NO_BYPASS].passed
    assert not verdicts(twenty, None, house)[Criterion.NO_BYPASS].passed


def test_a_bypass_in_vts_own_time_is_not_the_plugins(house: House):
    fgd = run(bypass_fire_defer_s=5000.0, call_unopen_defer_s=5000.0)
    assert verdicts(fgd, None, house)[Criterion.NO_BYPASS].passed


# --- FLICKER ---------------------------------------------------------------------------


def test_request_chatter_fails_flicker(house: House):
    fgd = with_zone(run(), chatter=1)
    assert not verdicts(fgd, None, house)[Criterion.FLICKER].passed


def test_a_short_call_spell_in_the_plugins_own_time_fails_flicker(house: House):
    assert not verdicts(run(short_spells_fgd=1), None, house)[Criterion.FLICKER].passed


def test_a_short_call_spell_while_vt_decides_is_not_the_plugins(house: House):
    assert verdicts(run(short_spells_defer=7), None, house)[Criterion.FLICKER].passed


# --- NEEDLESS --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("baseline_s", "fgd_s", "passes"),
    [
        (10000.0, 10100.0, True),  # one per cent of 10000 = 100 s
        (10000.0, 10101.0, False),
        (1000.0, 1060.0, True),  # one per cent is 10 s: the minute is the larger
        (1000.0, 1061.0, False),
        (0.0, 60.0, True),
        (0.0, 61.0, False),
        (5000.0, 100.0, True),  # far fewer: of course
    ],
)
def test_needless_time_may_exceed_the_baselines_by_one_per_cent_or_a_minute(
    house: House, baseline_s: float, fgd_s: float, passes: bool
):
    vt = baseline("vt_count", needless_defer_s=baseline_s)
    fgd = run(needless_fgd_s=fgd_s)
    assert verdicts(fgd, {"vt_count": vt}, house)[Criterion.NEEDLESS].passed is passes


@pytest.mark.parametrize(
    ("own_s", "defer_s", "passes"),
    [
        (100.0, 4900.0, True),  # a total of 5000: as VT's count rule
        (100.0, 4960.0, True),  # 5060: the tolerance, a minute
        (100.0, 4961.0, False),
        (5000.0, 0.0, True),
        (0.0, 5061.0, False),  # all of it in VT's own time while the plugin defers
    ],
)
def test_needless_judges_the_plugins_total_over_both_sources(
    house: House, own_s: float, defer_s: float, passes: bool
):
    vt = baseline("vt_count", needless_defer_s=5000.0)
    fgd = run(needless_fgd_s=own_s, needless_defer_s=defer_s)
    assert verdicts(fgd, {"vt_count": vt}, house)[Criterion.NEEDLESS].passed is passes


def test_a_baseline_that_fails_the_comfort_hour_is_compared_with_if_it_is_as_warm(house: House):
    """D-32 amended: the two sums alone decide whether a baseline is as warm; passing COMFORT is
    not asked of it (in a house where no setting passes, nothing would be judged)."""
    bad_but_thrifty = with_zone(
        baseline("vt_power_50", needless_defer_s=2000.0), longest_cold_s=4000.0
    )
    fine = baseline("vt_count", needless_defer_s=5000.0)
    baselines = {"vt_count": fine, "vt_power_50": bad_but_thrifty}
    assert verdicts(run(needless_fgd_s=2059.0), baselines, house)[Criterion.NEEDLESS].passed
    assert not verdicts(run(needless_fgd_s=2061.0), baselines, house)[Criterion.NEEDLESS].passed


def test_a_baseline_that_passes_comfort_but_is_colder_is_not_compared_with(house: House):
    colder = _warmth(baseline("vt_power_50", needless_defer_s=2000.0), 9000.0)
    fine = baseline("vt_count", needless_defer_s=5000.0)
    baselines = {"vt_count": fine, "vt_power_50": colder}
    assert verdicts(run(needless_fgd_s=5059.0), baselines, house)[Criterion.NEEDLESS].passed
    assert not verdicts(run(needless_fgd_s=5061.0), baselines, house)[Criterion.NEEDLESS].passed


@pytest.mark.parametrize(
    ("own_s", "passes"),
    [(100.0, True), (5059.0, True), (5060.0, True), (5061.0, False), (90000.0, False)],
)
def test_with_no_baseline_as_warm_as_the_plugin_needless_is_compared_with_vt_count(
    house: House, own_s: float, passes: bool
):
    """D-33 2: an empty pool falls back on vt_count (the setting VT users have), same tolerance
    (one per cent or a minute); never a pass. The plugin is warmer than every baseline here."""
    count = _warmth(baseline("vt_count", needless_defer_s=5000.0), 9000.0)
    thrifty = _warmth(baseline("vt_power_50", needless_defer_s=1000.0), 8000.0)
    baselines = {"vt_count": count, "vt_power_50": thrifty}
    verdict = verdicts(_warmth(run(needless_fgd_s=own_s), 1000.0), baselines, house)[
        Criterion.NEEDLESS
    ]
    assert verdict.passed is passes
    assert verdict.house_finding is False
    assert "vt_count" in verdict.detail


def test_the_fall_back_is_vt_count_whatever_the_other_baselines_call(house: House):
    count = _warmth(baseline("vt_count", needless_defer_s=5000.0), 9000.0)
    thrifty = _warmth(baseline("vt_power_50", needless_defer_s=0.0), 8000.0)
    fgd = _warmth(run(needless_fgd_s=5059.0), 1000.0)
    verdict = verdicts(fgd, {"vt_count": count, "vt_power_50": thrifty}, house)[Criterion.NEEDLESS]
    assert verdict.passed is True  # not against the 0 of a colder setting


def test_a_colder_baseline_with_no_needless_call_does_not_fail_the_plugin(house: House):
    """It calls nothing needlessly because it heats less: not the comparison asked for."""
    baselines = {
        "vt_count": _warmth(baseline("vt_count", needless_defer_s=5000.0), 1000.0),
        "vt_power_50": _warmth(baseline("vt_power_50", needless_defer_s=0.0), 9000.0),
    }
    fgd = _warmth(run(needless_fgd_s=5059.0), 1000.0)
    assert verdicts(fgd, baselines, house)[Criterion.NEEDLESS].passed is True
    fails = _warmth(run(needless_fgd_s=5061.0), 1000.0)
    assert verdicts(fails, baselines, house)[Criterion.NEEDLESS].passed is False


def test_an_as_warm_baseline_with_less_needless_call_does_fail_the_plugin(house: House):
    baselines = {"vt_count": _warmth(baseline("vt_count", needless_defer_s=3000.0), 1000.0)}
    verdict = verdicts(_warmth(run(needless_fgd_s=3061.0), 1000.0), baselines, house)[
        Criterion.NEEDLESS
    ]
    assert verdict.passed is False
    assert verdict.house_finding is False
    ok = verdicts(_warmth(run(needless_fgd_s=3060.0), 1000.0), baselines, house)
    assert ok[Criterion.NEEDLESS].passed is True


def test_a_baseline_as_warm_in_the_tenth_but_colder_in_the_half_kelvin_is_not_in_the_pool(
    house: House,
):
    """Σ short_01_s alike, Σ short_05_s five times the plugin's: heated less where it matters."""
    baselines = {
        "vt_count": _warmth(baseline("vt_count", needless_defer_s=5000.0), 1000.0, 1000.0),
        "vt_power_100": _warmth(baseline("vt_power_100", needless_defer_s=0.0), 1000.0, 5000.0),
    }
    fgd = _warmth(run(needless_fgd_s=5059.0), 1000.0, 1000.0)
    assert verdicts(fgd, baselines, house)[Criterion.NEEDLESS].passed is True
    only = {
        "vt_count": _warmth(baseline("vt_count", needless_defer_s=5000.0), 9000.0, 9000.0),
        "vt_power_100": baselines["vt_power_100"],
    }
    verdict = verdicts(fgd, only, house)[Criterion.NEEDLESS]
    assert verdict.passed is True  # the pool is empty: against vt_count's 5000 s, 5059 s is fine
    assert "vt_count" in verdict.detail
    over = _warmth(run(needless_fgd_s=5061.0), 1000.0, 1000.0)
    assert verdicts(over, only, house)[Criterion.NEEDLESS].passed is False


@pytest.mark.parametrize(
    ("baseline_short_05_s", "in_pool"),
    [
        (2100.0, True),
        (2160.0, True),  # the limit itself: 2000 × 1.05 + 60
        (2161.0, False),  # a second over it
        (9000.0, False),
    ],
)
def test_the_half_kelvin_bound_of_as_warm_is_five_per_cent_and_a_minute(
    house: House, baseline_short_05_s: float, in_pool: bool
):
    """A baseline with no needless call fails the plugin only while it is in the pool; out of it
    the pool is empty and the plugin meets vt_count (here a colder house with the same 5000 s)."""
    baselines = {
        "vt_count": _warmth(baseline("vt_count", needless_defer_s=5000.0), 9000.0, 9000.0),
        "vt_power_50": _warmth(baseline("vt_power_50"), 1000.0, baseline_short_05_s),
    }
    fgd = _warmth(run(needless_fgd_s=5000.0), 1000.0, 2000.0)
    assert verdicts(fgd, baselines, house)[Criterion.NEEDLESS].passed is (not in_pool)


def test_the_small_plugin_leaves_a_minute_of_room_in_the_half_kelvin_bound_too(house: House):
    fgd = _warmth(run(needless_fgd_s=5000.0), 0.0, 0.0)
    count = _warmth(baseline("vt_count", needless_defer_s=5000.0), 9000.0, 9000.0)
    near = {"vt_count": count, "vt_power_50": _warmth(baseline("vt_power_50"), 0.0, 60.0)}
    far = {"vt_count": count, "vt_power_50": _warmth(baseline("vt_power_50"), 0.0, 61.0)}
    assert verdicts(fgd, near, house)[Criterion.NEEDLESS].passed is False
    assert verdicts(fgd, far, house)[Criterion.NEEDLESS].passed is True


def test_the_warmth_for_needless_is_summed_over_the_healthy_zones_only(house: House):
    broken_cold = replace(
        baseline("vt_count"),
        zones=(
            zone(HEALTHY, short_01_s=1000.0, short_05_s=1000.0),
            zone(BROKEN, short_01_s=259200.0, short_05_s=259200.0),
        ),
    )
    fgd = _warmth(run(needless_fgd_s=5000.0), 1000.0, 1000.0)
    assert verdicts(fgd, {"vt_count": broken_cold}, house)[Criterion.NEEDLESS].passed is False


def test_the_lowest_of_several_comfortable_baselines_is_the_one_to_match(house: House):
    baselines = {
        "vt_count": baseline("vt_count", needless_defer_s=8000.0),
        "vt_power_100": baseline("vt_power_100", needless_defer_s=3000.0),
    }
    assert verdicts(run(needless_fgd_s=3060.0), baselines, house)[Criterion.NEEDLESS].passed
    assert not verdicts(run(needless_fgd_s=3061.0), baselines, house)[Criterion.NEEDLESS].passed


# --- the baselines ---------------------------------------------------------------------


def _cold(name: str, **given: Any) -> RunMetrics:
    return with_zone(baseline(name, **given), longest_cold_s=3610.0)


def test_comfort_baselines_are_those_that_keep_the_hour(house: House):
    baselines = {
        "vt_count": baseline("vt_count"),
        "vt_power_50": _cold("vt_power_50"),
        "vt_power_100": with_zone(baseline("vt_power_100"), longest_cold_s=3600.0),
        "vt_power_150": _cold("vt_power_150"),
    }
    assert sorted(comfort_baselines(baselines, house)) == ["vt_count", "vt_power_100"]


def test_a_baseline_whose_only_cold_zone_is_broken_keeps_comfort(house: House):
    broken_cold = replace(
        baseline("vt_count"),
        zones=(zone(HEALTHY), zone(BROKEN, longest_cold_s=100000.0, short_05_s=259200.0)),
    )
    assert comfort_baselines({"vt_count": broken_cold}, house) == ("vt_count",)


def test_no_baseline_keeping_comfort_gives_an_empty_tuple(house: House):
    baselines = {"vt_count": _cold("vt_count"), "vt_power_50": _cold("vt_power_50")}
    assert comfort_baselines(baselines, house) == ()


def test_the_better_baseline_is_the_one_using_least_gas_among_those_keeping_comfort(house: House):
    baselines = {
        "vt_count": baseline("vt_count", gas_kwh=120.0),
        "vt_power_50": _cold("vt_power_50", gas_kwh=60.0),  # thriftier, but leaves a zone cold
        "vt_power_100": baseline("vt_power_100", gas_kwh=110.0),
        "vt_power_150": baseline("vt_power_150", gas_kwh=115.0),
    }
    assert better_baseline(baselines, house) == "vt_power_100"


def test_with_none_keeping_comfort_the_better_baseline_is_vt_count(house: House):
    baselines = {
        "vt_count": _cold("vt_count", gas_kwh=120.0),
        "vt_power_50": _cold("vt_power_50", gas_kwh=60.0),
    }
    assert better_baseline(baselines, house) == "vt_count"


# --- GAS -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("gas_kwh", "passes"),
    [(80.0, True), (100.0, True), (101.0, True), (101.5, False), (130.0, False)],
)
def test_gas_may_exceed_the_better_baseline_by_one_per_cent(
    house: House, gas_kwh: float, passes: bool
):
    baselines = {
        "vt_count": baseline("vt_count", gas_kwh=100.0),
        "vt_power_50": _warmth(baseline("vt_power_50", gas_kwh=40.0), 9000.0),  # a colder house
    }
    fgd = run(gas_kwh=gas_kwh)
    assert verdicts(fgd, baselines, house)[Criterion.GAS].passed is passes


# --- GAS at equal warmth (D-28 2) --------------------------------------------------------


def _warmth(metrics: RunMetrics, short_01_s: float, short_05_s: float = 0.0) -> RunMetrics:
    """The run with its healthy zone short of a tenth of a kelvin for ``short_01_s`` and of half a
    kelvin for ``short_05_s``."""
    return with_zone(metrics, short_01_s=short_01_s, short_05_s=short_05_s)


def test_a_colder_baseline_with_less_gas_does_not_fail_the_plugin(house: House):
    """It keeps the comfort hour but lets the house sag: its gas is the price of that."""
    baselines = {
        "vt_count": _warmth(baseline("vt_count", gas_kwh=100.0), 0.0),
        "vt_power_50": _warmth(baseline("vt_power_50", gas_kwh=60.0), 5000.0),
    }
    fgd = _warmth(run(gas_kwh=100.0), 1000.0)
    verdict = verdicts(fgd, baselines, house)[Criterion.GAS]
    assert verdict.passed is True


def test_a_baseline_as_warm_with_less_gas_does_fail_the_plugin(house: House):
    baselines = {"vt_count": _warmth(baseline("vt_count", gas_kwh=90.0), 1000.0)}
    fgd = _warmth(run(gas_kwh=100.0), 1000.0)
    verdict = verdicts(fgd, baselines, house)[Criterion.GAS]
    assert verdict.passed is False
    assert "vt_count" in verdict.detail
    assert verdict.house_finding is False


def test_a_baseline_warmer_than_the_plugin_counts_too(house: House):
    baselines = {"vt_count": _warmth(baseline("vt_count", gas_kwh=90.0), 0.0)}
    fgd = _warmth(run(gas_kwh=100.0), 1000.0)
    assert verdicts(fgd, baselines, house)[Criterion.GAS].passed is False


@pytest.mark.parametrize(
    ("gas_kwh", "passes"),
    [(10.0, True), (10.1, True), (10.2, False), (500.0, False)],
)
def test_no_baseline_as_warm_means_the_gas_is_compared_with_vt_count(
    house: House, gas_kwh: float, passes: bool
):
    """D-33 2: an empty pool falls back on vt_count × 1.01, never to a pass; the detail names it.
    The plugin is warmer than every baseline here."""
    baselines = {
        "vt_count": _warmth(baseline("vt_count", gas_kwh=10.0), 9000.0),
        "vt_power_50": _warmth(baseline("vt_power_50", gas_kwh=5.0), 8000.0),
    }
    fgd = _warmth(run(gas_kwh=gas_kwh), 1000.0)
    verdict = verdicts(fgd, baselines, house)[Criterion.GAS]
    assert verdict.passed is passes
    assert "vt_count" in verdict.detail
    assert verdict.house_finding is False


@pytest.mark.parametrize(
    ("baseline_short_s", "eligible"),
    [
        (2100.0, True),  # a twentieth over the plugin's 2000 s
        (2160.0, True),  # the limit itself: 2000 × 1.05 + 60
        (2161.0, False),  # a second over it
        (5000.0, False),
    ],
)
def test_a_baseline_is_as_warm_up_to_five_per_cent_and_a_minute_more_time_short(
    house: House, baseline_short_s: float, eligible: bool
):
    """Only an eligible baseline can fail the plugin's gas: this one burns less than it. Out of
    the pool, vt_count (a colder house with more gas) is what the plugin meets (D-33)."""
    baselines = {
        "vt_count": _warmth(baseline("vt_count", gas_kwh=500.0), 9000.0),
        "vt_power_50": _warmth(baseline("vt_power_50", gas_kwh=50.0), baseline_short_s),
    }
    fgd = _warmth(run(gas_kwh=100.0), 2000.0)
    assert verdicts(fgd, baselines, house)[Criterion.GAS].passed is (not eligible)


def test_a_baseline_as_warm_in_the_tenth_but_colder_in_the_half_kelvin_does_not_count_for_gas(
    house: House,
):
    """D-32: ref_vt_2345's case: Σ short_01_s alike, Σ short_05_s eight times the plugin's."""
    count = _warmth(baseline("vt_count", gas_kwh=500.0), 9000.0, 9000.0)  # a colder house
    baselines = {
        "vt_count": count,
        "vt_power_100": _warmth(baseline("vt_power_100", gas_kwh=90.0), 1000.0, 8000.0),
    }
    fgd = _warmth(run(gas_kwh=100.0), 1000.0, 1000.0)
    verdict = verdicts(fgd, baselines, house)[Criterion.GAS]
    assert verdict.passed is True  # the pool is empty: against vt_count's 500 kWh, not 90
    assert "vt_count" in verdict.detail
    alike = {
        **baselines,
        "vt_power_100": _warmth(baseline("vt_power_100", gas_kwh=90.0), 1000.0, 1000.0),
    }
    assert verdicts(fgd, alike, house)[Criterion.GAS].passed is False


@pytest.mark.parametrize(
    ("baseline_short_05_s", "eligible"),
    [(2100.0, True), (2160.0, True), (2161.0, False), (9000.0, False)],
)
def test_the_half_kelvin_bound_of_as_warm_for_gas(
    house: House, baseline_short_05_s: float, eligible: bool
):
    """Out of the pool, the plugin meets vt_count instead (here a colder house with 500 kWh)."""
    baselines = {
        "vt_count": _warmth(baseline("vt_count", gas_kwh=500.0), 9000.0, 9000.0),
        "vt_power_50": _warmth(baseline("vt_power_50", gas_kwh=50.0), 0.0, baseline_short_05_s),
    }
    fgd = _warmth(run(gas_kwh=100.0), 0.0, 2000.0)  # 2000 × 1.05 + 60 = 2160
    assert verdicts(fgd, baselines, house)[Criterion.GAS].passed is (not eligible)


def test_a_small_plugin_shortfall_still_leaves_a_minute_of_room(house: House):
    """Both barely short: 0 × 1.05 + 60 s is what a baseline may be short and still be as warm."""
    count = _warmth(baseline("vt_count", gas_kwh=500.0), 9000.0)  # a colder house
    near = {"vt_count": count, "vt_power_50": _warmth(baseline("vt_power_50", gas_kwh=50.0), 60.0)}
    far = {"vt_count": count, "vt_power_50": _warmth(baseline("vt_power_50", gas_kwh=50.0), 61.0)}
    fgd = _warmth(run(gas_kwh=100.0), 0.0)
    assert verdicts(fgd, near, house)[Criterion.GAS].passed is False
    assert verdicts(fgd, far, house)[Criterion.GAS].passed is True


def test_the_warmth_is_summed_over_the_healthy_zones_only(house_factory: HouseMaker):
    three = house_factory(("ok", "ok2", BROKEN))
    three = replace(three, zones=(*three.zones[:2], replace(three.zones[2], broken=True)))

    def made(variant: str, ok: float, ok2: float, bad: float, **given: Any) -> RunMetrics:
        zones = (
            zone("ok", short_01_s=ok),
            zone("ok2", short_01_s=ok2),
            zone(BROKEN, short_01_s=bad, short_05_s=259200.0),
        )
        return run(variant, zones=zones, **given)

    fgd = made("fgd_partial", 500.0, 500.0, 0.0, gas_kwh=100.0)  # a sum of 1000 s
    # 1100 s over the healthy zones (the broken zone's 200000 s is nobody's comfort): within
    # 1000 × 1.05 + 60 = 1110 s, as warm, and with half the gas
    as_warm = made("vt_count", 600.0, 500.0, 200000.0, gas_kwh=50.0)
    assert verdicts(fgd, {"vt_count": as_warm}, three)[Criterion.GAS].passed is False
    # 1200 s over the healthy zones, though each zone alone is under the plugin's sum: colder
    # (vt_count itself is a much colder house with more gas, so the pool is empty and the plugin
    # meets that one, D-33)
    colder = made("vt_power_50", 600.0, 600.0, 0.0, gas_kwh=50.0)
    far = made("vt_count", 9000.0, 9000.0, 0.0, gas_kwh=500.0)
    assert verdicts(fgd, {"vt_count": far, "vt_power_50": colder}, three)[Criterion.GAS].passed


def test_the_lowest_gas_among_the_as_warm_baselines_sets_the_limit(house: House):
    baselines = {
        "vt_count": _warmth(baseline("vt_count", gas_kwh=120.0), 1000.0),
        "vt_power_50": _warmth(baseline("vt_power_50", gas_kwh=90.0), 1000.0),
        "vt_power_100": _warmth(baseline("vt_power_100", gas_kwh=30.0), 9000.0),  # colder
    }
    fine = _warmth(run(gas_kwh=90.5), 1000.0)  # 90 × 1.01 = 90.9
    over = _warmth(run(gas_kwh=91.0), 1000.0)
    assert verdicts(fine, baselines, house)[Criterion.GAS].passed is True
    assert verdicts(over, baselines, house)[Criterion.GAS].passed is False


def test_a_baseline_that_fails_comfort_but_is_as_warm_does_set_the_gas_limit(house: House):
    """D-32 amended: the two sums alone decide, not the comfort hour."""
    baselines = {
        "vt_count": _warmth(baseline("vt_count", gas_kwh=100.0), 1000.0),
        "vt_power_50": with_zone(
            baseline("vt_power_50", gas_kwh=40.0), longest_cold_s=3610.0, short_01_s=0.0
        ),
    }
    fgd = _warmth(run(gas_kwh=100.0), 1000.0)
    verdict = verdicts(fgd, baselines, house)[Criterion.GAS]
    assert verdict.passed is False
    assert "vt_power_50" in verdict.detail


def test_a_baseline_that_fails_comfort_and_is_colder_does_not_set_the_gas_limit(house: House):
    baselines = {
        "vt_count": _warmth(baseline("vt_count", gas_kwh=100.0), 1000.0),
        "vt_power_50": with_zone(
            baseline("vt_power_50", gas_kwh=40.0), longest_cold_s=3610.0, short_01_s=9000.0
        ),
    }
    assert verdicts(_warmth(run(gas_kwh=100.0), 1000.0), baselines, house)[Criterion.GAS].passed


def test_a_broken_zones_shortfall_is_not_part_of_the_warmth(house: House):
    """The baseline's broken zone sits cold all the time; that does not make it a colder house."""
    broken_cold = replace(
        baseline("vt_count", gas_kwh=50.0),
        zones=(zone(HEALTHY, short_01_s=1000.0), zone(BROKEN, short_01_s=259200.0)),
    )
    fgd = _warmth(run(gas_kwh=100.0), 1000.0)
    assert verdicts(fgd, {"vt_count": broken_cold}, house)[Criterion.GAS].passed is False


def test_a_house_without_a_baseline_as_warm_still_judges_the_other_criteria(house: House):
    baselines = {"vt_count": _warmth(baseline("vt_count"), 90000.0)}  # gas 100 kWh
    fgd = with_zone(run(gas_kwh=100.0), short_01_s=0.0, longest_cold_s=3610.0)
    result = verdicts(fgd, baselines, house)
    assert result[Criterion.GAS].passed is True
    assert result[Criterion.COMFORT].passed is False


# --- FLAGS -----------------------------------------------------------------------------


def test_a_flag_on_a_healthy_zone_fails(house: House):
    flags = {HEALTHY: (("rogue", 3600.0),), BROKEN: (("never_open", 7200.0),)}
    assert not verdicts(run(flags=flags), None, house)[Criterion.FLAGS].passed


def test_a_broken_zone_that_is_not_flagged_fails(house: House):
    failed = verdicts(run(flags={}), None, house)[Criterion.FLAGS]
    assert not failed.passed
    assert BROKEN in failed.detail


@pytest.mark.parametrize(
    "flags",
    [
        {BROKEN: (("never_open", 7200.0),)},
        {BROKEN: (("rogue", 3600.0),)},
        {BROKEN: (("rogue", 3600.0), ("never_open", 7200.0))},  # a zone can hold both
    ],
)
def test_a_flagged_broken_zone_passes(house: House, flags: dict[str, Any]):
    assert verdicts(run(flags=flags), None, house)[Criterion.FLAGS].passed


# --- REFERENCE -------------------------------------------------------------------------


def test_a_reference_house_must_pass_all_the_others(house: House):
    reference = replace(house, name="ref_vt_2345")
    ok = verdicts(run(), None, reference)[Criterion.REFERENCE]
    assert ok.passed
    failing = with_zone(run(), longest_cold_s=3610.0)
    assert not verdicts(failing, None, reference)[Criterion.REFERENCE].passed


def test_another_house_is_not_held_to_the_reference_rule(house: House):
    failing = with_zone(run(), longest_cold_s=3610.0)
    result = verdicts(failing, None, house)
    assert Criterion.REFERENCE not in result or result[Criterion.REFERENCE].passed


# --- a failure the baseline shares is the house's --------------------------------------


def test_a_criterion_vt_count_fails_as_well_is_a_house_finding(house: House):
    fgd = with_zone(run(), longest_cold_s=3610.0)
    count = with_zone(baseline("vt_count"), longest_cold_s=3610.0)
    verdict = verdicts(fgd, {"vt_count": count}, house)[Criterion.COMFORT]
    assert verdict.passed is False
    assert verdict.house_finding is True


def test_a_criterion_only_the_plugin_fails_is_the_plugins(house: House):
    fgd = with_zone(run(), longest_cold_s=3610.0)
    verdict = verdicts(fgd, {"vt_count": baseline("vt_count")}, house)[Criterion.COMFORT]
    assert verdict.passed is False
    assert verdict.house_finding is False


@pytest.fixture
def three(house_factory: HouseMaker) -> House:
    """Two healthy zones, ok and ok2, and the broken one."""
    base = house_factory(("ok", "ok2", BROKEN))
    return replace(base, zones=(*base.zones[:2], replace(base.zones[2], broken=True)))


def _cold_zones(**longest: float) -> RunMetrics:
    """A run in which the named healthy zones were cold for the given seconds."""
    names = ("ok", "ok2")
    zones = tuple(zone(n, longest_cold_s=longest.get(n, 0.0)) for n in names)
    return run(zones=(*zones, zone(BROKEN, short_05_s=259200.0)))


@pytest.mark.parametrize(
    ("count_s", "fgd_s", "finding"),
    [
        (3700.0, 3700.0, True),  # the same zone, as bad
        (5000.0, 3700.0, True),  # the plugin better than VT's count rule
        (3700.0, 3885.0, True),  # worse by 185 s, which is 5 % of 3700: tolerated
        (3700.0, 3890.0, False),  # 5 s more: the plugin's own
        (3700.0, 18500.0, False),  # five times worse: the plugin's failure, not the house's
    ],
)
def test_a_house_finding_only_where_the_plugin_is_no_worse_than_vt_count(
    three: House, count_s: float, fgd_s: float, finding: bool
):
    fgd = _cold_zones(ok=fgd_s)
    count = _cold_zones(ok=count_s)
    verdict = verdicts(fgd, {"vt_count": replace(count, variant="vt_count")}, three)
    assert verdict[Criterion.COMFORT].passed is False
    assert verdict[Criterion.COMFORT].house_finding is finding


def _zone_run(longest_s: float, short_05_s: float) -> RunMetrics:
    zones = (zone("ok", longest_cold_s=longest_s, short_05_s=short_05_s), zone("ok2"))
    return run(zones=(*zones, zone(BROKEN, short_05_s=259200.0)))


@pytest.mark.parametrize(
    ("count_short_s", "fgd_short_s", "finding"),
    [
        (10000.0, 10000.0, True),  # the same time short of half a kelvin
        (10000.0, 10500.0, True),  # +500 s: 5 % of 10000, tolerated
        (10000.0, 10600.0, False),  # 600 s more
        (10000.0, 50000.0, False),  # five times as much: the plugin's failure
        (100.0, 160.0, True),  # +60 s on a small figure
        (100.0, 170.0, False),  # +70 s
        (10000.0, 2000.0, True),  # far less than VT's rule
    ],
)
def test_a_house_finding_needs_the_time_short_to_be_alike_as_well(
    three: House, count_short_s: float, fgd_short_s: float, finding: bool
):
    """The longest spell is the same (3700 s on both), so only ``short_05_s`` can tell."""
    fgd = _zone_run(3700.0, fgd_short_s)
    count = replace(_zone_run(3700.0, count_short_s), variant="vt_count")
    verdict = verdicts(fgd, {"vt_count": count}, three)[Criterion.COMFORT]
    assert verdict.passed is False
    assert verdict.house_finding is finding


def test_a_longer_spell_with_the_same_time_short_is_still_the_plugins(three: House):
    fgd = _zone_run(5000.0, 10000.0)
    count = replace(_zone_run(3700.0, 10000.0), variant="vt_count")
    assert verdicts(fgd, {"vt_count": count}, three)[Criterion.COMFORT].house_finding is False


def test_a_failure_on_another_zone_than_vt_counts_is_the_plugins(three: House):
    fgd = _cold_zones(ok2=3700.0)
    count = replace(_cold_zones(ok=3700.0), variant="vt_count")
    verdict = verdicts(fgd, {"vt_count": count}, three)[Criterion.COMFORT]
    assert verdict.passed is False
    assert verdict.house_finding is False


def test_one_zone_that_is_the_plugins_alone_makes_the_whole_failure_the_plugins(three: House):
    fgd = _cold_zones(ok=3700.0, ok2=3700.0)
    count = replace(_cold_zones(ok=3700.0), variant="vt_count")  # ok2 is fine under VT's rule
    verdict = verdicts(fgd, {"vt_count": count}, three)[Criterion.COMFORT]
    assert verdict.passed is False
    assert verdict.house_finding is False


def test_a_passed_criterion_is_never_a_house_finding(house: House):
    count = with_zone(baseline("vt_count"), longest_cold_s=3610.0)
    verdict = verdicts(run(), {"vt_count": count}, house)[Criterion.COMFORT]
    assert verdict.passed is True
    assert verdict.house_finding is False


# --- runs that do not belong together --------------------------------------------------


@pytest.mark.parametrize(
    "changes",
    [
        {"house": "another"},
        {"weather": "mild"},
        {"pi_hold": True},
        {"tpi_vt": True},
        {"seed": 2},
    ],
)
def test_judge_refuses_a_baseline_from_another_run(house: House, changes: dict[str, Any]):
    odd = replace(baseline("vt_count"), **changes)
    with pytest.raises(ValueError):  # noqa: PT011 - the plan names the type, not the text
        judge(run(), {"vt_count": odd}, house)


def test_judge_refuses_one_odd_baseline_among_good_ones(house: House):
    baselines = {
        "vt_count": baseline("vt_count"),
        "vt_power_50": replace(baseline("vt_power_50"), seed=3),
    }
    with pytest.raises(ValueError):  # noqa: PT011 - the plan names the type, not the text
        judge(run(), baselines, house)


# --- compare: one value of a draft against another (§8.6, D-12) --------------------------


def _seeds(own_s: list[float], **given: Any) -> list[RunMetrics]:
    """The plugin's runs over seeds 1, 2, ...: the needless time of each seed in the plugin's own
    time and in VT's (split four to six, so that only the total can give the figures)."""
    return [
        run(
            seed=seed,
            needless_fgd_s=0.4 * total,
            needless_defer_s=0.6 * total,
            **given,
        )
        for seed, total in enumerate(own_s, start=1)
    ]


def _with_cold(runs: list[RunMetrics], **given: Any) -> list[RunMetrics]:
    return [replace(r, zones=(zone(HEALTHY, **given), *r.zones[1:])) for r in runs]


@pytest.mark.parametrize(
    ("before_s", "after_s", "worse"),
    [
        (2000.0, 2080.0, False),  # +4 % of the draft's value
        (2000.0, 2100.0, False),  # +5 %, the tolerance itself
        (2000.0, 2120.0, True),  # +6 %
        (100.0, 150.0, False),  # +50 s, under a minute
        (100.0, 160.0, False),  # +60 s, the tolerance itself
        (100.0, 170.0, True),  # +70 s
        (2000.0, 1000.0, False),  # better is never worse
    ],
)
def test_compare_tolerates_a_worsening_of_5_percent_or_a_minute(
    before_s: float, after_s: float, worse: bool
):
    draft = _with_cold(_seeds([10000.0]), longest_cold_s=before_s)
    other = _with_cold(_seeds([10000.0]), longest_cold_s=after_s)
    result = compare(draft, other)
    assert result.comfort_ok is (not worse)
    assert bool(result.worsened) is worse
    if worse:
        assert HEALTHY in result.worsened[0]
        assert "longest_cold_s" in result.worsened[0]


@pytest.mark.parametrize(
    ("before_k", "after_k", "worse"),
    [
        (0.5, 0.53125, False),  # +0.031 K, under 0.05 K
        (0.5, 0.5625, True),  # +0.0625 K
        (2.0, 2.0625, False),  # 5 % of 2 K is 0.1 K
        (2.0, 2.125, True),
    ],
)
def test_compare_tolerates_a_worsening_of_5_percent_or_a_twentieth_of_a_kelvin(
    before_k: float, after_k: float, worse: bool
):
    draft = _with_cold(_seeds([10000.0]), worst_k=before_k)
    other = _with_cold(_seeds([10000.0]), worst_k=after_k)
    assert compare(draft, other).comfort_ok is (not worse)


@pytest.mark.parametrize("measure", ["short_01_s", "short_05_s", "worst_wait_s"])
def test_compare_watches_every_comfort_measure(measure: str):
    draft = _with_cold(_seeds([10000.0]), **{measure: 100.0})
    other = _with_cold(_seeds([10000.0]), **{measure: 400.0})
    result = compare(draft, other)
    assert result.comfort_ok is False
    assert measure in result.worsened[0]


def test_compare_does_not_look_at_a_broken_zone_differently_from_the_figures_it_is_given():
    """The broken zone's figures are in the zones, too: a worsening there is a worsening."""
    draft = _seeds([10000.0])
    other = [
        replace(r, zones=(r.zones[0], zone(BROKEN, short_05_s=1.0e6))) for r in _seeds([10000.0])
    ]
    assert compare(draft, other).comfort_ok is False


@pytest.mark.parametrize(
    ("other_s", "gain"),
    [
        (9000.0, True),  # exactly a tenth
        (8000.0, True),
        (9100.0, False),  # 9 %
        (10000.0, False),
        (11000.0, False),  # a loss
    ],
)
def test_compare_wants_a_gain_of_a_tenth_of_the_needless_time(other_s: float, gain: bool):
    result = compare(_seeds([10000.0] * 3), _seeds([other_s] * 3))
    assert result.gain is gain
    assert result.replaces is gain  # the comfort is the same
    assert result.gain_s == pytest.approx(10000.0 - other_s)


def test_compare_counts_the_needless_time_in_both_sources_together():
    """The plugin's own and the one it left to VT: moving time from one to the other is no gain."""
    draft = [run(seed=1, needless_fgd_s=10000.0, needless_defer_s=0.0)]
    moved = [run(seed=1, needless_fgd_s=0.0, needless_defer_s=10000.0)]
    assert compare(draft, moved).gain is False
    saved = [run(seed=1, needless_fgd_s=0.0, needless_defer_s=8000.0)]
    result = compare(draft, saved)
    assert result.gain is True
    assert result.needless_draft_s == pytest.approx(10000.0)
    assert result.needless_other_s == pytest.approx(8000.0)


def test_compare_wants_the_gain_over_the_spread_between_the_seeds():
    # each seed saves 3000, 500, -500: a mean of 1000 (a tenth) but a spread of 3500
    unsteady = compare(_seeds([10000.0] * 3), _seeds([7000.0, 9500.0, 10500.0]))
    assert unsteady.gain_share == pytest.approx(0.1)
    assert unsteady.seed_spread_s == pytest.approx(3500.0)
    assert unsteady.gain is False
    assert unsteady.replaces is False
    steady = compare(_seeds([10000.0] * 3), _seeds([9000.0] * 3))
    assert steady.seed_spread_s == pytest.approx(0.0)
    assert steady.gain is True


def test_compare_replaces_only_with_comfort_and_gain_together():
    draft = _with_cold(_seeds([10000.0] * 2), longest_cold_s=1000.0)
    worse = _with_cold(_seeds([5000.0] * 2), longest_cold_s=2000.0)
    result = compare(draft, worse)
    assert result.gain is True
    assert result.comfort_ok is False
    assert result.replaces is False


def test_compare_with_no_needless_time_at_all_has_no_gain():
    result = compare(_seeds([0.0] * 2), _seeds([0.0] * 2))
    assert result.gain is False
    assert result.gain_share == 0.0


def test_compare_refuses_runs_over_other_cells():
    draft = _seeds([10000.0] * 2)
    with pytest.raises(ValueError):  # noqa: PT011 - the plan names the type, not the text
        compare(draft, _seeds([9000.0] * 3))
    with pytest.raises(ValueError):  # noqa: PT011
        compare(draft, [replace(r, weather="mild") for r in _seeds([9000.0] * 2)])
    with pytest.raises(ValueError):  # noqa: PT011
        compare(draft, [])


def test_compare_refuses_two_runs_for_one_cell():
    twice = [run(seed=1), run(seed=1)]
    with pytest.raises(ValueError):  # noqa: PT011
        compare(twice, twice)
