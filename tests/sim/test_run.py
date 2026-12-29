"""The runner (plan-0.1 item D, §5.3, §6.8, §8.7): a run is deterministic and sees the same noise
whatever the variant, a spec and the command line refuse what cannot be run — each with its
message, before any run — and a good run leaves its files.

The tests use short specs (a few hours, no restart). The command line has no option for the
restart, so its runs carry the default one (day 2, 06:30) and last a day and a third at least; the
one that writes both variants' files is marked ``slow``.
"""

from __future__ import annotations

import csv
import functools
import math
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest

from custom_components.vtherm_zone_boiler_demand.core.params import Way, ZoneSettings
from sim.houses import ref_floor_relay
from sim.model import SimConfigError
from sim.run import RunSpec, check_spec, main, run_one
from sim.variants import variants

HOUR = 3600.0
DAY = 86400.0


def spec(**changes: Any) -> RunSpec:
    """A short spec: 6 h after an hour's warm-up, no restart."""
    fields: dict[str, Any] = {
        "house": "ref_vt_2345",
        "variant": "zbd",
        "weather": "mild",
        "days_s": 6 * HOUR,
        "warmup_s": HOUR,
        "restart_at_s": None,
    }
    fields.update(changes)
    return RunSpec(**fields)


# --- check_spec ------------------------------------------------------------------------


def test_a_good_spec_passes_and_so_does_the_default_one():
    check_spec(spec())
    check_spec(RunSpec(house="ref_vt_2345", variant="vt_count", weather="cold"))


REFUSED: list[tuple[str, dict[str, Any], str]] = [
    ("unknown house", {"house": "nowhere"}, "nowhere"),
    ("unknown variant", {"variant": "zbd_wishful"}, "zbd_wishful"),
    ("unknown weather", {"weather": "monsoon"}, "monsoon"),
    ("alone from 0", {"alone_from": 0.0}, "alone_from"),
    ("alone from over the power", {"alone_from": 1.01}, "alone_from"),
    ("alone from nan", {"alone_from": math.nan}, "alone_from"),
    ("days 0", {"days_s": 0.0}, "days_s"),
    ("days negative", {"days_s": -DAY}, "days_s"),
    ("days nan", {"days_s": math.nan}, "days_s"),
    ("days inf", {"days_s": math.inf}, "days_s"),
    ("days over 30", {"days_s": 31 * DAY}, "days_s"),
    ("warm-up negative", {"warmup_s": -1.0}, "warmup_s"),
    ("warm-up nan", {"warmup_s": math.nan}, "warmup_s"),
    ("warm-up inf", {"warmup_s": math.inf}, "warmup_s"),
    ("dt 0", {"dt_s": 0.0}, "dt_s"),
    ("dt negative", {"dt_s": -10.0}, "dt_s"),
    ("dt nan", {"dt_s": math.nan}, "dt_s"),
    ("dt not dividing the tick", {"dt_s": 20.0}, "dt_s"),
    ("dt not dividing a minute", {"dt_s": 7.0}, "dt_s"),
    ("restart before the warm-up's end", {"restart_at_s": HOUR / 2}, "restart_at_s"),
    ("restart at the run's end", {"restart_at_s": 7 * HOUR}, "restart_at_s"),
    ("restart after the run's end", {"restart_at_s": 9 * HOUR}, "restart_at_s"),
    ("restart nan", {"restart_at_s": math.nan}, "restart_at_s"),
    ("vt_unknown every <= for", {"vt_unknown": (60.0, 60.0)}, "vt_unknown"),
    ("vt_unknown every < for", {"vt_unknown": (60.0, 120.0)}, "vt_unknown"),
    ("vt_unknown nan", {"vt_unknown": (math.nan, 10.0)}, "vt_unknown"),
    ("vt_unknown inf", {"vt_unknown": (math.inf, 10.0)}, "vt_unknown"),
    ("vt_unknown negative", {"vt_unknown": (3600.0, -10.0)}, "vt_unknown"),
    ("sensor_gap unknown zone", {"sensor_gap": ("ghost", 3600.0, 60.0)}, "ghost"),
    ("sensor_gap every <= for", {"sensor_gap": ("hall", 60.0, 60.0)}, "sensor_gap"),
    ("sensor_gap inf", {"sensor_gap": ("hall", math.inf, 60.0)}, "sensor_gap"),
    ("sensor_gap nan", {"sensor_gap": ("hall", 3600.0, math.nan)}, "sensor_gap"),
    ("cycle unknown zone", {"house": "ref_floor_relay", "cycle": ("ghost", 300.0)}, "cycle"),
    ("cycle zone of another house", {"cycle": ("floor", 300.0)}, "cycle"),
    ("cycle zone no name", {"house": "ref_floor_relay", "cycle": (5, 300.0)}, "cycle"),
    ("cycle zero", {"house": "ref_floor_relay", "cycle": ("floor", 0.0)}, "cycle"),
    (
        "cycle 90 s is no whole minute",
        {"house": "ref_floor_relay", "cycle": ("floor", 90.0)},
        "cycle",
    ),
    ("cycle 59 s", {"house": "ref_floor_relay", "cycle": ("floor", 59.0)}, "cycle"),
    ("cycle 300.5 s", {"house": "ref_floor_relay", "cycle": ("floor", 300.5)}, "cycle"),
    ("cycle negative", {"house": "ref_floor_relay", "cycle": ("floor", -300.0)}, "cycle"),
    ("cycle nan", {"house": "ref_floor_relay", "cycle": ("floor", math.nan)}, "cycle"),
    ("cycle inf", {"house": "ref_floor_relay", "cycle": ("floor", math.inf)}, "cycle"),
    ("cycle -inf", {"house": "ref_floor_relay", "cycle": ("floor", -math.inf)}, "cycle"),
    ("cycle text", {"house": "ref_floor_relay", "cycle": ("floor", "300")}, "cycle"),
    ("cycle nothing", {"house": "ref_floor_relay", "cycle": ("floor", None)}, "cycle"),
    ("cycle a bool", {"house": "ref_floor_relay", "cycle": ("floor", True)}, "cycle"),
    ("cycle over 1000 min", {"house": "ref_floor_relay", "cycle": ("floor", 60060.0)}, "cycle"),
    (
        "cycle too large for a float",
        {"house": "ref_floor_relay", "cycle": ("floor", 10**400)},
        "cycle",
    ),
    ("vt_delay negative", {"vt_delay_s": -1.0}, "vt_delay_s"),
    ("vt_delay nan", {"vt_delay_s": math.nan}, "vt_delay_s"),
    ("vt_delay inf", {"vt_delay_s": math.inf}, "vt_delay_s"),
    ("overrun negative", {"overrun_s": -1.0}, "overrun_s"),
    ("overrun nan", {"overrun_s": math.nan}, "overrun_s"),
    ("overrun inf", {"overrun_s": math.inf}, "overrun_s"),
    ("vt_delay over the valve time", {"vt_delay_s": 601.0}, "vt_delay_s"),
    ("the valve time as an override", {"overrides": (("zone.opening_s", 180.0),)}, "opening_s"),
    ("override out of range", {"overrides": (("house.limit_k", 2.5),)}, "limit_k"),
    ("override nan", {"overrides": (("house.limit_k", math.nan),)}, "limit_k"),
    ("override inf", {"overrides": (("house.lasts_s", math.inf),)}, "lasts_s"),
    ("override of the wrong type", {"overrides": (("house.lasts_s", "900"),)}, "lasts_s"),
    ("override of an unknown field", {"overrides": (("zone.nothing", 1.0),)}, "nothing"),
    ("the home's limit by per cent", {"overrides": (("house.limit_pct", 0.2),)}, "limit_pct"),
    ("override of an unknown group", {"overrides": (("room.lasts_s", 900.0),)}, "room"),
    ("a check parameter out of range", {"overrides": (("check.never_s", 1.0),)}, "never_s"),
    ("settings for an unknown zone", {"settings": (("ghost", ZoneSettings()),)}, "ghost"),
    (
        "an own limit its way cannot have",
        {"settings": (("hall", ZoneSettings(way=Way.PERCENT, own=2e7)),)},
        "own limit",
    ),
]


@pytest.mark.parametrize(
    ("changes", "mentions"),
    [pytest.param(changes, mentions, id=case) for case, changes, mentions in REFUSED],
)
def test_check_spec_refuses_and_says_what(changes: dict[str, Any], mentions: str):
    with pytest.raises(SimConfigError) as caught:
        check_spec(spec(**changes))
    assert mentions in str(caught.value)


@pytest.mark.parametrize(
    "changes",
    [
        {"warmup_s": 0.0},
        {"days_s": 30 * DAY},
        {"dt_s": 5.0},
        {"dt_s": 15.0},
        {"dt_s": 30.0},
        {"restart_at_s": 2 * HOUR},
        {"vt_unknown": (3600.0, 60.0)},
        {"vt_unknown": (420.0, 10.0)},  # a spell shorter than the plugin's tick
        {"sensor_gap": ("hall", 3600.0, 60.0)},
        {"sensor_gap": ("hall", 420.0, 10.0)},
        {"vt_delay_s": 0.0},
        {"vt_delay_s": 300.0},
        {"overrun_s": 0.0},
        {"overrun_s": 180.0},
        {"vt_delay_s": 600.0},
        {"overrides": (("house.lasts_s", 900.0), ("zone.persist_s", 120.0))},
        {"overrides": (("check.never_s", 3600.0), ("house.limit_k", 0.2))},
        {"settings": (("hall", ZoneSettings(way=Way.PERCENT, own=500.0)),)},
        {"settings": (("hall", ZoneSettings(way=Way.PERCENT, may_call=False)),)},
        {"house": "ref_floor_relay", "cycle": ("floor", 60.0)},
        {"house": "ref_floor_relay", "cycle": ("floor", 120.0)},
        {"house": "ref_floor_relay", "cycle": ("floor", 300.0)},
        {"house": "ref_floor_relay", "cycle": ("floor", 2400.0)},
        {"house": "ref_floor_relay", "cycle": ("floor", 60000.0)},
        {"house": "ref_floor_relay", "cycle": ("floor", 300)},
    ],
)
def test_check_spec_accepts_what_can_be_run(changes: dict[str, Any]):
    check_spec(spec(**changes))


# --- G0: the zone's cycle for one run (--cycle) ----------------------------------------


def test_a_spec_has_no_cycle_by_default():
    assert spec().cycle is None
    assert RunSpec(house="ref_vt_2345", variant="vt_count", weather="mild").cycle is None


@functools.cache
def floor_run(variant: str, cycle_s: float | None) -> Any:
    """The metrics of a short run of the floor house, the floor's cycle as given (None: the
    house's own)."""
    cycle = None if cycle_s is None else ("floor", cycle_s)
    metrics, _ = run_one(spec(house="ref_floor_relay", variant=variant, cycle=cycle))
    return metrics


def test_the_floors_own_cycle_given_explicitly_changes_no_number():
    """Default: today's results, number for number (the floor's cycle in the house is 40 min)."""
    assert floor_run("zbd", 2400.0) == floor_run("zbd", None)


def test_a_shorter_cycle_for_the_floor_is_a_different_run_and_a_repeatable_one():
    assert floor_run("zbd", 300.0) != floor_run("zbd", None)
    again, _ = run_one(spec(house="ref_floor_relay", variant="zbd", cycle=("floor", 300.0)))
    assert again == floor_run("zbd", 300.0)


def test_the_cycle_holds_for_every_variant():
    assert floor_run("vt_count", 300.0) != floor_run("vt_count", None)


# --- a run -----------------------------------------------------------------------------


def test_a_run_reports_what_it_was_asked_for():
    metrics, trace = run_one(spec(seed=3, variant="vt_count", pi_hold=True))
    assert (metrics.house, metrics.variant, metrics.weather) == ("ref_vt_2345", "vt_count", "mild")
    assert (metrics.seed, metrics.pi_hold, metrics.tpi_vt) == (3, True, False)
    assert {zone.name for zone in metrics.zones} == {
        "hall",
        "a_cold",
        "b_warm",
        "c_warm",
        "e_quiet",
    }
    assert trace is None  # a trace only when asked for


def test_the_same_spec_gives_the_same_metrics():
    first, _ = run_one(spec())
    second, _ = run_one(spec())
    assert first == second


def test_another_seed_is_another_day():
    first, _ = run_one(spec(seed=1))
    other, _ = run_one(spec(seed=2))
    assert first.gas_kwh != other.gas_kwh


def test_two_variants_see_the_same_outdoor_noise_and_two_seeds_do_not():
    short = {"days_s": 2 * HOUR, "warmup_s": HOUR / 2}
    _, count = run_one(spec(variant="vt_count", **short), keep_trace=True)
    _, plugin = run_one(spec(variant="zbd", **short), keep_trace=True)
    _, other = run_one(spec(variant="vt_count", seed=2, **short), keep_trace=True)
    assert None not in (count, plugin, other)
    same, again, different = (list(t.outdoor_c) for t in (count, plugin, other))
    assert len(same) > 100
    assert same == again
    assert same != different


# --- smoke: the plugin against VT's count rule -----------------------------------------


@pytest.mark.slow
def test_the_plugin_calls_no_more_needlessly_than_vts_count_on_the_2345_house():
    """D-19's form: the plugin's total needless call is at most VT's count rule's plus the larger
    of one per cent and a minute, over a warm-up day and a measured day."""
    day = {"days_s": DAY, "warmup_s": DAY}
    plugin, _ = run_one(spec(variant="zbd", **day))
    count, _ = run_one(spec(variant="vt_count", **day))
    own = plugin.needless_zbd_s + plugin.needless_defer_s
    theirs = count.needless_zbd_s + count.needless_defer_s
    assert own <= theirs + max(0.01 * theirs, 60.0), (own, theirs)


def test_the_small_floor_zone_on_a_relay_never_makes_the_plugin_burn_into_a_shut_circuit():
    run = spec(house="ref_floor_relay", variant="zbd", days_s=6 * HOUR, warmup_s=6 * HOUR)
    metrics, _ = run_one(run)
    allowed = 10.0 * max(metrics.call_starts, 1)
    assert metrics.bypass_fire_zbd_s <= allowed
    assert metrics.call_unopen_zbd_s <= allowed


def _starts_into_a_shut_floor(vt_delay_s: float | None) -> tuple[int, int]:
    """The boiler's starts in a day of the floor house in which only the floor has a say (the
    others have no way chosen), and those of them with the floor still shut."""
    others = tuple((name, ZoneSettings()) for name in ("living", "kitchen", "hall"))
    run = spec(
        house="ref_floor_relay",
        variant="zbd",
        warmup_s=0.0,
        days_s=DAY,
        vt_delay_s=vt_delay_s,
        settings=others,
    )
    _, trace = run_one(run, keep_trace=True)
    assert trace is not None
    starts = [i for i in range(1, len(trace.t_s)) if trace.called[i] and not trace.called[i - 1]]
    return len(starts), sum(not trace.open["floor"][i] for i in starts)


def test_without_vts_delay_the_plugin_starts_the_boiler_while_the_floor_is_still_shut():
    """The relay closes, the wax has its dead time to run, and with no delay in VT the boiler
    starts into a shut floor. This is what the delay is there to prevent; it must show, not be
    tuned away."""
    starts, shut = _starts_into_a_shut_floor(0.0)
    assert starts > 0
    assert shut > 0


def test_with_vts_delay_the_boiler_starts_only_once_the_floor_is_open():
    starts, shut = _starts_into_a_shut_floor(None)
    assert starts > 0
    assert shut == 0


# --- by per cent: the variant's own power threshold -------------------------------------

FLOOR_POWERS = {zone.name: zone.device_power_w for zone in ref_floor_relay().zones}


def _by_percent(**changes: Any) -> tuple[Any, list[int]]:
    """A day of the floor house by per cent, with no delay in VT: its trace and the steps at which
    the boiler is called."""
    run = {"house": "ref_floor_relay", "variant": "zbd_percent", "days_s": DAY, "warmup_s": 0.0}
    _, trace = run_one(spec(**run, vt_delay_s=0.0, **changes), keep_trace=True)
    assert trace is not None
    called = trace.called
    return trace, [i for i in range(1, len(called)) if called[i] and not called[i - 1]]


def test_by_per_cent_the_boiler_starts_only_at_the_variants_power_threshold():
    """At every start the zones ask for the threshold's watts at least (that only the open ones
    are counted is tested in the core)."""
    house = ref_floor_relay()
    variant = next(v for v in variants(house) if v.name == "zbd_percent")
    assert 0.0 < variant.vt.power_w < sum(FLOOR_POWERS.values())
    trace, starts = _by_percent()
    assert starts
    for step in starts:
        asked = sum(trace.demand[name][step] * power for name, power in FLOOR_POWERS.items())
        assert asked >= variant.vt.power_w - 1.0, trace.t_s[step]


def test_a_zone_of_a_run_can_call_from_watts_of_its_own():
    """The floor from 15 % of its power: it starts the boiler before the home's watts do."""
    own = ZoneSettings(way=Way.PERCENT, own=0.15 * FLOOR_POWERS["floor"])
    plain, starts = _by_percent()
    trace, earlier = _by_percent(settings=(("floor", own),))
    assert trace.t_s[earlier[0]] < plain.t_s[starts[0]]
    assert trace.demand["floor"][earlier[0]] >= 0.15


# --- the pump --------------------------------------------------------------------------


def _off_runs(trace: Any, margin: int) -> list[int]:
    """The steps k with the boiler uncalled and the burner out for the ``margin`` steps before
    it and the one after."""
    quiet = [not trace.called[i] and trace.burner_w[i] == 0.0 for i in range(len(trace.t_s))]
    return [
        k for k in range(margin, len(quiet) - 1) if all(quiet[j] for j in range(k - margin, k + 2))
    ]


@pytest.mark.parametrize(
    "house", ["ref_vt_2345", "ref_floor_relay", "warm_ajar_one_cold", "open_kitchen"]
)
def test_once_the_call_and_the_burner_are_over_no_water_reaches_the_emitters(house: str):
    """With no overrun the pump stops at once: the emitters only give their stored heat, so
    no zone's output rises while nothing is called and nothing burns."""
    _, trace = run_one(spec(house=house, variant="vt_power_150", overrun_s=0.0), keep_trace=True)
    quiet = _off_runs(trace, 1)
    for k in quiet:
        for name in trace.names:
            out = trace.emitted_w[name]
            assert out[k + 1] <= out[k] + 0.5, (name, trace.t_s[k])
    assert len(quiet) > 60, house  # half an hour of quiet or more in these hours


def test_the_pump_runs_on_after_the_call_for_the_overrun_it_is_given():
    """A longer overrun keeps the water moving for longer, so the heat the zones get differs."""

    def heat(**changes: Any) -> float:
        metrics, _ = run_one(spec(variant="vt_power_150", days_s=24 * HOUR, **changes))
        assert metrics.call_starts > 0  # calls ended in between, so the overrun ran
        return sum(zone.heat_kwh for zone in metrics.zones)

    assert heat(overrun_s=0.0) != heat(overrun_s=600.0)
    assert heat(overrun_s=180.0) == heat()  # 180 s is the house's own


def test_the_pump_does_not_stop_while_the_boiler_is_called():
    """Whatever the overrun, a call with the burner on and valves open gives heat to the zones."""
    metrics, _ = run_one(spec(variant="zbd", overrun_s=0.0))
    assert sum(zone.heat_kwh for zone in metrics.zones) > 0.0


# --- faults ----------------------------------------------------------------------------


def test_vt_unknown_makes_the_plugin_blind_for_that_time_only():
    """G §4.3, §7.1: VT's state unknown is the plugin blind: VT's thresholds decide, with the
    reason "blind" (the old "vt_unknown" is gone)."""
    metrics, _ = run_one(spec(vt_unknown=(HOUR, 60.0)))
    blind = metrics.defer_s.get("blind", 0.0)
    assert 240.0 <= blind <= 480.0  # a minute an hour for six hours, to the 30-s tick
    assert "vt_unknown" not in metrics.defer_s


def test_a_vt_unknown_spell_shorter_than_a_tick_is_still_seen():
    """Ten seconds every seven minutes never meets a 30-s tick by chance for long: the plugin is
    also evaluated at the edges of the fault, so each spell shows."""
    metrics, _ = run_one(spec(vt_unknown=(420.0, 10.0)))
    blind = metrics.defer_s.get("blind", 0.0)
    assert blind >= 250.0  # about 51 spells in six hours, each at least most of its 10 s
    assert blind <= 900.0  # and never more than a tick's worth for each


def test_a_vt_unknown_spell_is_blind_whatever_its_phase_against_the_tick():
    """Moving the fault by a tick's third does not make it invisible."""
    seen = []
    for every in (420.0, 425.0, 435.0):
        metrics, _ = run_one(spec(vt_unknown=(every, 10.0)))
        seen.append(metrics.defer_s.get("blind", 0.0))
    assert all(s > 0.0 for s in seen), seen


def test_no_run_defers_for_any_start_up_or_resume_reason():
    """The start-up gate and the resume delay are gone (G §4.6): nothing is ever deferred for
    "starting", "resuming" or "vt_stopped", whatever faults the run carries."""
    gone = {"starting", "resuming", "vt_stopped", "vt_unknown"}
    for changes in (
        {},
        {"restart_at_s": 2 * HOUR},
        {"vt_unknown": (HOUR, 60.0)},
        {"sensor_gap": ("hall", HOUR, 600.0)},
    ):
        metrics, _ = run_one(spec(**changes))
        assert not gone & set(metrics.defer_s), changes


def test_while_blind_the_call_is_vts_and_nowhere_else():
    """Inside a blind spell the call comes from VT's thresholds (not the plugin's), marked
    "blind"; outside it the plugin's own answer stands and nothing is marked."""
    spell = 600.0
    _, trace = run_one(spec(vt_unknown=(HOUR, spell)), keep_trace=True)
    assert trace is not None
    checked_in = checked_out = 0
    for i, t in enumerate(trace.t_s):
        phase = math.fmod(t, HOUR)
        if t < HOUR:  # the first period: the plugin's first evaluation is not the test's concern
            continue
        if phase >= HOUR - spell + 30.0:  # inside the spell, a tick clear of its edge
            assert trace.zbd[i] == 0, t
            assert trace.defer[i] == "blind", t
            checked_in += 1
        elif phase < HOUR - spell - 30.0:  # outside it, a tick clear of its edge
            assert trace.zbd[i] == 1, t
            assert trace.defer[i] is None, t
            checked_out += 1
    assert checked_in > 100
    assert checked_out > 100


def test_a_sensor_gap_shorter_than_a_tick_runs_and_decides_nothing_wrong():
    clean, _ = run_one(spec())
    gapped, _ = run_one(spec(sensor_gap=("hall", 420.0, 10.0)))
    assert gapped.gas_kwh > 0.0
    assert all(math.isfinite(zone.worst_k) for zone in gapped.zones)
    # a gap of seconds on one zone must not turn the whole house cold
    assert (
        max(z.longest_cold_s for z in gapped.zones)
        <= max(z.longest_cold_s for z in clean.zones) + 1800.0
    )


def _first(flags: Sequence[int], times: Sequence[float]) -> float:
    return next((t for f, t in zip(flags, times, strict=True) if f), math.inf)


def test_vts_activation_delay_holds_back_the_baselines_call():
    _, now = run_one(spec(variant="vt_count", warmup_s=0.0), keep_trace=True)
    _, late = run_one(spec(variant="vt_count", warmup_s=0.0, vt_delay_s=600.0), keep_trace=True)
    first_now = _first(now.called, now.t_s)
    first_late = _first(late.called, late.t_s)
    assert first_now <= 60.0  # the valves open and the count rule calls at once
    assert first_late >= first_now + 600.0 - 10.0  # the delay is VT's whole activation delay
    assert sum(late.called) < sum(now.called)  # and the call it held back is time not called


def test_vts_activation_delay_delays_the_plugins_heat_too():
    firsts = {}
    for delay in (0.0, 600.0):
        _, trace = run_one(spec(variant="zbd", warmup_s=0.0, vt_delay_s=delay), keep_trace=True)
        heat = [c and f for c, f in zip(trace.called, trace.zbd, strict=True)]
        firsts[delay] = _first(heat, trace.t_s)
    assert math.isfinite(firsts[0.0])
    assert firsts[600.0] >= firsts[0.0] + 600.0 - 10.0


def test_the_plugin_is_working_from_the_first_step_and_vt_decides_nothing_then():
    """No start-up gate, so with VT's state known the plugin answers at once and VT's own
    thresholds are not the call: no step of a clean run is VT's."""
    for delay in (0.0, 600.0):
        _, trace = run_one(spec(variant="zbd", warmup_s=0.0, vt_delay_s=delay), keep_trace=True)
        assert trace is not None
        assert all(trace.zbd[i] == 1 for i in range(len(trace.t_s)))
        assert all(reason is None for reason in trace.defer)


def test_vts_own_decision_is_not_affected_by_its_state_being_unknown():
    clean, _ = run_one(spec(variant="vt_count"))
    faulty, _ = run_one(spec(variant="vt_count", vt_unknown=(HOUR, 60.0)))
    assert sum(faulty.defer_s.values()) == 0.0
    assert faulty.gas_kwh == clean.gas_kwh
    assert faulty.starts == clean.starts


def test_a_restart_closes_no_gate_and_defers_to_nobody():
    """G §4.6: the plugin's start is no start-up gate: after a restart the plugin answers at once
    (heat or no heat, even no zone data is "no heat"), never "VT decides"."""
    plain, _ = run_one(spec())
    restarted, trace = run_one(spec(restart_at_s=HOUR + 2 * HOUR), keep_trace=True)
    assert trace is not None
    assert sum(plain.defer_s.values()) == 0.0
    assert sum(restarted.defer_s.values()) == 0.0
    assert "starting" not in restarted.defer_s
    assert all(trace.zbd[i] == 1 for i in range(len(trace.t_s)))


def test_after_a_restart_a_tpi_zone_reads_no_demand_but_a_pi_zone_keeps_its_own():
    at = HOUR + 2 * HOUR
    _, trace = run_one(spec(restart_at_s=at), keep_trace=True)
    k = round(at / 10.0)
    before, just_after, later = k - 2, k + 2, k + 12  # 20 s before, 20 s and 120 s after
    pi, tpi = trace.demand["hall"], trace.demand["b_warm"]
    assert pi[before] > 0.05  # the PI zone is asking before ...
    assert abs(pi[just_after] - pi[before]) <= 0.05  # ... and its state survives the restart
    assert tpi[before] > 0.0  # the TPI zone has a demand before ...
    assert tpi[just_after] == 0.0  # ... and reads nothing until its next cycle
    assert math.isfinite(tpi[later])  # no promise about it before its cycle ends


def test_a_zone_gone_stale_for_a_while_still_runs_and_decides_nothing_wrong():
    metrics, _ = run_one(spec(sensor_gap=("hall", HOUR, 600.0)))
    assert metrics.gas_kwh > 0.0
    assert all(math.isfinite(zone.worst_k) for zone in metrics.zones)


# --- the command line ------------------------------------------------------------------


def cli(capsys: pytest.CaptureFixture[str], argv: Sequence[str]) -> tuple[int, str]:
    """The exit code and everything printed."""
    capsys.readouterr()
    try:
        code = main(list(argv))
    except SystemExit as stop:  # argparse's own refusals
        code = 2 if stop.code is None else int(stop.code)
    seen = capsys.readouterr()
    return code, seen.out + seen.err


def base(out: Path, *more: str) -> list[str]:
    return ["--out", str(out / "out"), "--house", "ref_vt_2345", "--weather", "mild", *more]


@pytest.mark.parametrize(
    ("more", "mentions"),
    [
        (["--house", "nowhere"], "nowhere"),
        (["--weather", "monsoon"], "monsoon"),
        (["--variant", "zbd_wishful"], "zbd_wishful"),
        (["--days", "0"], "days"),
        (["--days", "-3"], "days"),
        (["--days", "31"], "days"),
        (["--days", "nan"], "days"),
        (["--days", "many"], "days"),
        (["--seed", "x"], "seed"),
        (["--vt-unknown", "60,60"], "unknown"),
        (["--vt-unknown", "abc"], "unknown"),
        (["--sensor-gap", "ghost,3600,60"], "ghost"),
        (["--sensor-gap", "hall,3600"], "sensor"),
        (["--set", "house.end_k=0.9"], "end_k"),
        (["--set", "zone.opening_s=60"], "opening_s"),
        (["--set", "house.lasts_s=maybe"], "lasts_s"),
        (["--set", "zone.nothing=1"], "nothing"),
        (["--set", "house.lasts_s=abc"], "lasts_s"),
        (["--set", "house.lasts_s"], "lasts_s"),
        (["--set", "lasts_s=900"], "lasts_s"),
        (["--max-runs", "x"], "max-runs"),
        (["--house", "ref_floor_relay", "--cycle", "ghost,300"], "cycle"),
        (["--cycle", "floor,300"], "cycle"),  # the floor is not a zone of this house
        (["--house", "ref_floor_relay", "--cycle", "floor,0"], "cycle"),
        (["--house", "ref_floor_relay", "--cycle", "floor,90"], "cycle"),
        (["--house", "ref_floor_relay", "--cycle", "floor,-300"], "cycle"),
        (["--house", "ref_floor_relay", "--cycle", "floor,nan"], "cycle"),
        (["--house", "ref_floor_relay", "--cycle", "floor,inf"], "cycle"),
        (["--house", "ref_floor_relay", "--cycle", "floor,abc"], "cycle"),
        (["--house", "ref_floor_relay", "--cycle", "floor,60060"], "cycle"),
        (["--house", "ref_floor_relay", "--cycle", "floor"], "cycle"),
        (["--house", "ref_floor_relay", "--cycle", "floor,300,1"], "cycle"),
        (["--house", "ref_floor_relay", "--cycle", ""], "cycle"),
    ],
)
def test_the_command_line_refuses_with_exit_2_and_a_message(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], more: list[str], mentions: str
):
    code, printed = cli(capsys, base(tmp_path, *more))
    assert code == 2
    assert mentions in printed
    assert "unrecognized" not in printed  # refused for its value, not for being an unknown option
    assert not (tmp_path / "out" / "runs.csv").exists()  # nothing was run


def test_the_command_line_refuses_a_missing_out(capsys: pytest.CaptureFixture[str]):
    code, printed = cli(capsys, ["--house", "ref_vt_2345", "--weather", "mild"])
    assert code == 2
    assert "--out" in printed


def test_an_out_folder_that_is_not_empty_is_refused_and_left_alone(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    out = tmp_path / "out"
    out.mkdir()
    (out / "earlier.txt").write_text("keep me")
    code, printed = cli(capsys, base(tmp_path))
    assert code == 2
    assert printed.strip()
    assert sorted(p.name for p in out.iterdir()) == ["earlier.txt"]
    assert (out / "earlier.txt").read_text() == "keep me"


def test_three_sweep_fields_are_refused(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    more = [
        "--sweep",
        "house.lasts_s=600,900",
        "--sweep",
        "house.limit_k=0.4,0.5",
        "--sweep",
        "house.end_pct=0.03,0.04",
    ]
    code, printed = cli(capsys, base(tmp_path, *more))
    assert code == 2
    assert "sweep" in printed.lower()
    assert not (tmp_path / "out" / "runs.csv").exists()


def test_a_refused_sweep_combination_stops_everything_before_the_first_run(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    more = ["--sweep", "house.limit_k=0.5,0.8", "--sweep", "house.end_k=0.1,0.9"]
    code, printed = cli(capsys, base(tmp_path, *more))
    assert code == 2
    assert "house.end_k = 0.9" in printed
    assert "house.limit_k = 0.5" in printed
    assert "refused by the plugin's checks (end_k)" in printed
    assert not (tmp_path / "out" / "runs.csv").exists()


def test_a_sweep_against_a_set_value_is_checked_too(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    more = ["--sweep", "house.limit_k=0.5,0.8", "--set", "house.end_k=0.9"]
    code, printed = cli(capsys, base(tmp_path, *more))
    assert code == 2
    assert "refused by the plugin's checks (end_k)" in printed


# --- the command line, whole runs ------------------------------------------------------


FILES = {"runs.csv", "zones.csv", "verdicts.csv", "summary.txt", "spec.txt"}
RUN = ["--days", "1.3", "--variant", "vt_count", "--variant", "zbd"]
"""A day and a third after the day's warm-up: the default restart (day 2, 06:30) falls in it."""


def _rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


@pytest.mark.slow
def test_a_good_run_writes_its_five_files(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    code, printed = cli(capsys, base(tmp_path, *RUN))
    assert code in (0, 1), printed  # 1: a criterion failed, which a short run may well do
    out = tmp_path / "out"
    assert {p.name for p in out.iterdir()} >= FILES
    assert len(_rows(out / "runs.csv")) == 2  # one row a run
    assert (out / "spec.txt").read_text().strip()
    assert (out / "summary.txt").read_text().strip()
    assert _rows(out / "zones.csv")  # a row for each zone of each run


def test_max_runs_stops_with_exit_3_and_the_files_of_the_runs_done(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    code, printed = cli(capsys, base(tmp_path, *RUN, "--max-runs", "1"))
    assert code == 3, printed
    out = tmp_path / "out"
    assert {p.name for p in out.iterdir()} >= FILES
    assert len(_rows(out / "runs.csv")) == 1


def test_the_command_line_runs_the_floor_on_a_cycle_of_its_own(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    """``--cycle floor,300`` for the floor house: every variant runs; a run is made (here the
    first of two, stopped at once by --max-runs: exit 3, one row)."""
    more = ["--house", "ref_floor_relay", "--cycle", "floor,300", *RUN, "--max-runs", "1"]
    code, printed = cli(capsys, base(tmp_path, *more))
    assert code == 3, printed
    assert len(_rows(tmp_path / "out" / "runs.csv")) == 1
    # the run's spec is written, the cycle in it
    assert "cycle=('floor', 300.0)" in (tmp_path / "out" / "spec.txt").read_text()


# --- exit 4: nothing of the plugin was judged ------------------------------------------


@pytest.mark.parametrize(
    "variants",
    [["vt_count"], ["zbd"]],
    ids=["only VT's own rule", "the plugin without a baseline to judge it against"],
)
def test_a_run_that_judges_no_plugin_run_exits_4_and_says_so(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], variants: list[str]
):
    flags = [arg for v in variants for arg in ("--variant", v)]
    code, printed = cli(capsys, base(tmp_path, "--days", "1.3", *flags))
    assert code == 4, printed
    assert "judged" in printed.lower()
    out = tmp_path / "out"
    assert {p.name for p in out.iterdir()} >= FILES  # what was run is still written
    assert len(_rows(out / "runs.csv")) == 1


@pytest.mark.parametrize(
    "extra",
    [
        ["--vt-delay", "-1"],
        ["--vt-delay", "nan"],
        ["--vt-delay", "inf"],
        ["--vt-delay", "abc"],
        ["--overrun", "-1"],
        ["--overrun", "nan"],
        ["--overrun", "inf"],
        ["--overrun", "abc"],
    ],
)
def test_the_command_line_refuses_a_delay_or_an_overrun_that_is_no_time(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], extra: list[str]
):
    code, printed = cli(capsys, base(tmp_path, "--variant", "vt_count", *extra))
    assert code == 2, printed
    assert extra[0].lstrip("-").replace("-", "_").split("_")[0] in printed.lower()
    assert not (tmp_path / "out" / "runs.csv").exists()  # refused before the first run


# --- --compare: D-12 on two result folders ---------------------------------------------


@pytest.fixture(scope="module")
def judged_run(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The result folder of the plugin's run beside VT's count rule (about ten seconds), so that
    the plugin's run is judged and has verdict rows."""
    out = tmp_path_factory.mktemp("base") / "out"
    argv = ["--out", str(out), "--house", "ref_vt_2345", "--weather", "mild"]
    code = main([*argv, "--days", "1.3", "--variant", "vt_count", "--variant", "zbd"])
    assert code in (0, 1)  # judged: a short run may well fail a criterion
    assert any(r["variant"] == "zbd" for r in _rows(out / "verdicts.csv"))
    return out


@pytest.fixture(scope="module")
def result_folder(judged_run: Path, tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The base the comparisons start from: the judged run's folder with the two figures the
    comparisons turn on fixed (the plugin's needless call 3600 s, the hall's longest cold spell
    810 s) so that they do not move with the plugin's defaults — at D-35's defaults the plugin
    calls no needless minute in this short run, and a half of nothing is no gain."""
    fixed = tmp_path_factory.mktemp("fixed") / "out"
    return _derive(
        judged_run,
        fixed,
        runs={"needless_zbd_s": "3600.0", "needless_defer_s": "0.0"},
        zones={"longest_cold_s": "810.0"},
    )


@pytest.fixture(scope="module")
def unjudged_folder(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The result folder of a plugin run with no baseline: no verdict rows (exit 4)."""
    out = tmp_path_factory.mktemp("unjudged") / "out"
    argv = ["--out", str(out), "--house", "ref_vt_2345", "--weather", "mild"]
    assert main([*argv, "--days", "1.3", "--variant", "zbd"]) == 4
    assert (out / "runs.csv").exists()
    return out


def _plugin_row(folder: Path) -> dict[str, str]:
    return next(r for r in _rows(folder / "runs.csv") if r["variant"].startswith("zbd"))


def _derive(
    base_dir: Path,
    into: Path,
    *,
    runs: dict[str, str] | None = None,
    zones: dict[str, str] | None = None,
    zone: str = "hall",
    verdicts: list[dict[str, str]] | None = None,
) -> Path:
    """A copy of a result folder with some figures changed: ``runs`` in every run row, ``zones``
    in the rows of one zone, and ``verdicts`` as the whole verdict file."""
    into.mkdir(parents=True)
    for name in ("runs.csv", "zones.csv", "verdicts.csv"):
        rows = _rows(base_dir / name)
        with (base_dir / name).open(newline="", encoding="utf-8") as handle:
            header = next(csv.reader(handle))
        if name == "runs.csv" and runs:
            for row in rows:
                row.update(runs)
        if name == "zones.csv" and zones:
            for row in rows:
                if row["zone"] == zone:
                    row.update(zones)
        if name == "verdicts.csv":
            if verdicts is not None:
                rows = verdicts
            else:  # the candidate's own criteria are not what these tests are about
                for row in rows:
                    row["passed"] = "True"
        with (into / name).open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=header)
            writer.writeheader()
            writer.writerows(rows)
    return into


def _compare(
    capsys: pytest.CaptureFixture[str], base_dir: Path, cand: Path, out: Path
) -> tuple[int, str]:
    return cli(capsys, ["--compare", str(base_dir), str(cand), "--out", str(out)])


def _needless(result_dir: Path) -> float:
    return float(_plugin_row(result_dir)["needless_zbd_s"])


def test_comparing_a_folder_with_itself_replaces_nothing(
    result_folder: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    out = tmp_path / "cmp"
    code, printed = _compare(capsys, result_folder, result_folder, out)
    assert code == 1, printed  # no gain: the candidate does not replace the base
    verdict = (out / "compare.txt").read_text()
    assert "does not replace" in verdict
    assert "comfort no worse: True" in verdict


def test_a_candidate_with_half_the_needless_call_and_the_same_comfort_replaces(
    result_folder: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    half = str(_needless(result_folder) / 2.0)
    cand = _derive(result_folder, tmp_path / "cand", runs={"needless_zbd_s": half})
    code, printed = _compare(capsys, result_folder, cand, tmp_path / "cmp")
    assert code == 0, printed
    assert "replaces" in (tmp_path / "cmp" / "compare.txt").read_text()


def test_a_gain_under_a_tenth_does_not_replace(
    result_folder: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    nearly = str(_needless(result_folder) * 0.95)
    cand = _derive(result_folder, tmp_path / "cand", runs={"needless_zbd_s": nearly})
    code, printed = _compare(capsys, result_folder, cand, tmp_path / "cmp")
    assert code == 1, printed


def test_the_gain_counts_the_plugins_whole_needless_call(
    result_folder: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    """Time moved from the plugin's own call into VT's (deferred) call is no gain."""
    total = _needless(result_folder)
    moved = {"needless_zbd_s": "0", "needless_defer_s": str(total)}
    cand = _derive(result_folder, tmp_path / "cand", runs=moved)
    code, printed = _compare(capsys, result_folder, cand, tmp_path / "cmp")
    assert code == 1, printed


@pytest.mark.parametrize(
    ("longest_s", "replaces"),
    [(810.0 + 50.0, True), (810.0 + 600.0, False)],  # 60 s is the tolerance on a small figure
)
def test_a_candidate_with_a_worse_comfort_does_not_replace_whatever_it_saves(
    result_folder: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    longest_s: float,
    replaces: bool,
):
    half = str(_needless(result_folder) / 2.0)
    cand = _derive(
        result_folder,
        tmp_path / "cand",
        runs={"needless_zbd_s": half},
        zones={"longest_cold_s": str(longest_s)},
    )
    code, printed = _compare(capsys, result_folder, cand, tmp_path / "cmp")
    assert code == (0 if replaces else 1), printed
    if not replaces:
        text = (tmp_path / "cmp" / "compare.txt").read_text()
        assert "hall" in text
        assert "longest_cold_s" in text


def test_a_candidate_that_fails_a_criterion_of_its_own_does_not_replace(
    result_folder: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    half = str(_needless(result_folder) / 2.0)
    run = _plugin_row(result_folder)
    failed = {
        **{k: run[k] for k in ("house", "weather", "variant", "pi_hold", "tpi_vt", "seed")},
        "overrides": "",
        "criterion": "COMFORT",
        "passed": "False",
        "house_finding": "False",
        "detail": "hall: 4000 s over half a kelvin",
    }
    cand = _derive(
        result_folder, tmp_path / "cand", runs={"needless_zbd_s": half}, verdicts=[failed]
    )
    code, printed = _compare(capsys, result_folder, cand, tmp_path / "cmp")
    assert code == 1, printed
    assert "COMFORT" in (tmp_path / "cmp" / "compare.txt").read_text()


def test_a_failure_that_is_the_houses_finding_does_not_stop_a_replacement(
    result_folder: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    half = str(_needless(result_folder) / 2.0)
    run = _plugin_row(result_folder)
    finding = {
        **{k: run[k] for k in ("house", "weather", "variant", "pi_hold", "tpi_vt", "seed")},
        "overrides": "",
        "criterion": "COMFORT",
        "passed": "False",
        "house_finding": "True",
        "detail": "the house's own",
    }
    cand = _derive(
        result_folder, tmp_path / "cand", runs={"needless_zbd_s": half}, verdicts=[finding]
    )
    code, printed = _compare(capsys, result_folder, cand, tmp_path / "cmp")
    assert code == 0, printed


@pytest.mark.parametrize("bad", ["nan", "inf", "-inf"])
def test_a_comfort_figure_that_is_no_number_never_lets_a_candidate_replace(
    result_folder: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str], bad: str
):
    half = str(_needless(result_folder) / 2.0)
    cand = _derive(
        result_folder,
        tmp_path / "cand",
        runs={"needless_zbd_s": half},
        zones={"longest_cold_s": bad},
    )
    code, printed = _compare(capsys, result_folder, cand, tmp_path / "cmp")
    assert code != 0, printed  # refused (2) or not replacing (1), never a replacement


@pytest.mark.parametrize("bad", ["nan", "-1", "abc"])
def test_a_needless_figure_that_is_no_time_never_lets_a_candidate_replace(
    result_folder: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str], bad: str
):
    cand = _derive(result_folder, tmp_path / "cand", runs={"needless_zbd_s": bad})
    code, printed = _compare(capsys, result_folder, cand, tmp_path / "cmp")
    assert code in (1, 2), printed


def test_compare_refuses_a_folder_whose_plugin_run_has_no_verdict_rows(
    result_folder: Path,
    unjudged_folder: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
):
    """A run without baselines (exit 4) was never checked: it may not stand as a candidate."""
    code, printed = _compare(capsys, result_folder, unjudged_folder, tmp_path / "cmp")
    assert code == 2, printed
    assert str(unjudged_folder) in printed
    assert not (tmp_path / "cmp" / "compare.txt").exists()


def test_compare_refuses_it_as_the_base_too(
    result_folder: Path,
    unjudged_folder: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
):
    code, printed = _compare(capsys, unjudged_folder, result_folder, tmp_path / "cmp")
    assert code == 2, printed
    assert str(unjudged_folder) in printed


def test_compare_refuses_a_folder_that_is_not_there(
    result_folder: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    ghost = tmp_path / "ghost"
    code, printed = _compare(capsys, result_folder, ghost, tmp_path / "cmp")
    assert code == 2, printed
    assert "ghost" in printed


def test_compare_refuses_a_folder_without_a_plugin_run(
    result_folder: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    cand = _derive(result_folder, tmp_path / "cand", runs={"variant": "vt_count"})
    code, printed = _compare(capsys, result_folder, cand, tmp_path / "cmp")
    assert code == 2, printed
    assert "plugin" in printed.lower()


def test_compare_refuses_folders_over_other_cells(
    result_folder: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    cand = _derive(result_folder, tmp_path / "cand", runs={"weather": "cold"})
    code, printed = _compare(capsys, result_folder, cand, tmp_path / "cmp")
    assert code == 2, printed


def test_compare_refuses_folders_with_another_seed(
    result_folder: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    cand = _derive(result_folder, tmp_path / "cand", runs={"seed": "2"})
    code, printed = _compare(capsys, result_folder, cand, tmp_path / "cmp")
    assert code == 2, printed


@pytest.fixture(scope="module")
def floor_folders(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path]:
    """Two result folders of the floor house over the same cells: the floor on its own cycle, and
    on a cycle of 300 s (``--cycle floor,300``)."""
    folders = []
    for extra in ([], ["--cycle", "floor,300"]):
        out = tmp_path_factory.mktemp("floor") / "out"
        argv = ["--out", str(out), "--house", "ref_floor_relay", "--weather", "mild"]
        code = main([*argv, "--days", "1.3", "--variant", "vt_count", "--variant", "zbd", *extra])
        assert code in (0, 1)
        folders.append(out)
    return folders[0], folders[1]


def test_compare_does_not_pair_folders_run_on_different_cycles(
    floor_folders: tuple[Path, Path], tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    own, short = floor_folders
    for base_dir, cand in ((own, short), (short, own)):
        code, printed = _compare(capsys, base_dir, cand, tmp_path / f"cmp-{base_dir.parent.name}")
        assert code == 2, printed
        assert "cycle" in printed.lower()


def test_compare_pairs_folders_run_on_the_same_cycle(
    floor_folders: tuple[Path, Path], tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    for index, folder in enumerate(floor_folders):
        cand = _derive(folder, tmp_path / f"cand-{index}")
        code, printed = _compare(capsys, folder, cand, tmp_path / f"cmp-{index}")
        assert code in (0, 1), printed


def test_compare_names_a_figure_that_is_not_a_number(
    result_folder: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    cand = _derive(result_folder, tmp_path / "cand", runs={"needless_zbd_s": "plenty"})
    code, printed = _compare(capsys, result_folder, cand, tmp_path / "cmp")
    assert code == 2, printed
    assert "needless_zbd_s" in printed


def test_compare_makes_no_runs_and_refuses_a_house(
    result_folder: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    argv = ["--compare", str(result_folder), str(result_folder), "--house", "ref_vt_2345"]
    code, printed = cli(capsys, [*argv, "--out", str(tmp_path / "cmp")])
    assert code == 2, printed


def test_compare_wants_two_folders(
    result_folder: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    code, printed = cli(capsys, ["--compare", str(result_folder), "--out", str(tmp_path / "cmp")])
    assert code == 2, printed


def test_compare_leaves_a_folder_that_is_not_empty_alone(
    result_folder: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    taken = tmp_path / "cmp"
    taken.mkdir()
    (taken / "keep.txt").write_text("mine")
    code, printed = _compare(capsys, result_folder, result_folder, taken)
    assert code == 2, printed
    assert {p.name for p in taken.iterdir()} == {"keep.txt"}


def test_every_zone_of_a_run_can_call_from_a_share_of_its_power():
    """As the watts of each zone, but for a zone whose own settings are given."""
    share = ZoneSettings(way=Way.PERCENT, own=0.15 * FLOOR_POWERS["floor"])
    helper = ZoneSettings(way=Way.PERCENT, may_call=False)
    others = tuple((name, helper) for name in FLOOR_POWERS if name != "floor")
    trace, starts = _by_percent(settings=(("floor", share), *others))
    same, again = _by_percent(settings=others, alone_from=0.15)
    assert starts
    assert (again, same.called) == (starts, trace.called)
