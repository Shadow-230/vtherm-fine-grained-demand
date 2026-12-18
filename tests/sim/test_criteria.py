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

from sim.criteria import Criterion, Verdict, better_baseline, comfort_baselines, judge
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


def test_needless_is_compared_with_the_baselines_that_keep_comfort_only(house: House):
    bad_but_thrifty = with_zone(
        baseline("vt_power_50", needless_defer_s=2000.0), longest_cold_s=4000.0
    )
    fine = baseline("vt_count", needless_defer_s=5000.0)
    baselines = {"vt_count": fine, "vt_power_50": bad_but_thrifty}
    assert verdicts(run(needless_fgd_s=5059.0), baselines, house)[Criterion.NEEDLESS].passed
    assert not verdicts(run(needless_fgd_s=5061.0), baselines, house)[Criterion.NEEDLESS].passed


def test_with_no_baseline_keeping_comfort_needless_is_compared_with_vt_count(house: House):
    count = with_zone(baseline("vt_count", needless_defer_s=5000.0), longest_cold_s=4000.0)
    thrifty = with_zone(baseline("vt_power_50", needless_defer_s=1000.0), longest_cold_s=5000.0)
    baselines = {"vt_count": count, "vt_power_50": thrifty}
    assert verdicts(run(needless_fgd_s=5059.0), baselines, house)[Criterion.NEEDLESS].passed
    assert not verdicts(run(needless_fgd_s=5061.0), baselines, house)[Criterion.NEEDLESS].passed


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
        "vt_power_50": _cold("vt_power_50", gas_kwh=40.0),  # does not count: a cold zone
    }
    fgd = run(gas_kwh=gas_kwh)
    assert verdicts(fgd, baselines, house)[Criterion.GAS].passed is passes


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
