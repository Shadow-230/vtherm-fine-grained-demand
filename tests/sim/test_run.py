"""The runner (plan-0.1 item D, §5.3, §6.8, §8.7): a run is deterministic and sees the same noise
whatever the variant, a spec and the command line refuse what cannot be run — each with its
message, before any run — and a good run leaves its files.

The tests use short specs (a few hours, no restart). The command line has no option for the
restart, so its runs carry the default one (day 2, 06:30) and last a day and a third at least; the
one that writes both variants' files is marked ``slow``.
"""

from __future__ import annotations

import csv
import dataclasses
import math
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest

from sim.model import SimConfigError
from sim.run import RunSpec, check_spec, main, run_one

HOUR = 3600.0
DAY = 86400.0


def spec(**changes: Any) -> RunSpec:
    """A short spec: 6 h after an hour's warm-up, no restart."""
    fields: dict[str, Any] = {
        "house": "ref_vt_2345",
        "variant": "fgd_partial",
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
    ("unknown variant", {"variant": "fgd_wishful"}, "fgd_wishful"),
    ("unknown weather", {"weather": "monsoon"}, "monsoon"),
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
    ("override breaking a pair", {"overrides": (("zone.wait_off_k", 0.9),)}, "wait_off_k"),
    ("override out of range", {"overrides": (("zone.wait_s", 5.0),)}, "wait_s"),
    ("override nan", {"overrides": (("zone.wait_s", math.nan),)}, "wait_s"),
    ("override inf", {"overrides": (("zone.wait_s", math.inf),)}, "wait_s"),
    ("override of the wrong type", {"overrides": (("zone.wait_s", "900"),)}, "wait_s"),
    ("a flag set to a number", {"overrides": (("zone.lasting", 1.0),)}, "lasting"),
    ("override of an unknown field", {"overrides": (("zone.nothing", 1.0),)}, "nothing"),
    ("override of an unknown group", {"overrides": (("room.wait_s", 900.0),)}, "room"),
    ("a house parameter out of range", {"overrides": (("house.call_on", 0.5),)}, "call_on"),
    ("a check parameter out of range", {"overrides": (("check.never_s", 1.0),)}, "never_s"),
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
        {"sensor_gap": ("hall", 3600.0, 60.0)},
        {"overrides": (("zone.wait_s", 900.0), ("house.persist_s", 120.0))},
        {"overrides": (("check.never_s", 3600.0), ("zone.lasting", False))},
    ],
)
def test_check_spec_accepts_what_can_be_run(changes: dict[str, Any]):
    check_spec(spec(**changes))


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


def _column(trace: object, word: str) -> list[float]:
    names = [f.name for f in dataclasses.fields(trace)]  # type: ignore[arg-type]
    for name in names:
        if word in name.lower():
            return list(getattr(trace, name))
    pytest.skip(f"Trace has no '{word}' column in its fields {names}: the contract names none")


def test_two_variants_see_the_same_outdoor_noise_and_two_seeds_do_not():
    short = {"days_s": 2 * HOUR, "warmup_s": HOUR / 2}
    _, count = run_one(spec(variant="vt_count", **short), keep_trace=True)
    _, plugin = run_one(spec(variant="fgd_partial", **short), keep_trace=True)
    _, other = run_one(spec(variant="vt_count", seed=2, **short), keep_trace=True)
    assert None not in (count, plugin, other)
    same, again, different = (_column(t, "outdoor") for t in (count, plugin, other))
    assert same == again
    assert same != different


# --- smoke: the plugin against VT's count rule -----------------------------------------


@pytest.mark.xfail(
    strict=True,
    reason=(
        "the draft defaults latch a lasting request in this house (demands of 0.13-0.2 stay above "
        "lasting_off after the start-up transient); D7 sets the values and removes this mark"
    ),
)
def test_the_plugin_calls_no_more_needlessly_than_vts_count_on_the_2345_house():
    long_enough = {"days_s": 6 * HOUR, "warmup_s": 6 * HOUR}
    plugin, _ = run_one(spec(variant="fgd_partial", **long_enough))
    count, _ = run_one(spec(variant="vt_count", **long_enough))
    assert plugin.needless_fgd_s <= count.needless_fgd_s + count.needless_defer_s


def test_the_small_floor_zone_on_a_relay_never_makes_the_plugin_burn_into_a_shut_circuit():
    run = spec(
        house="ref_floor_relay",
        variant="fgd_partial",
        days_s=6 * HOUR,
        warmup_s=6 * HOUR,
        overrides=(("zone.opening_s", 180.0),),
    )
    metrics, _ = run_one(run)
    allowed = 10.0 * max(metrics.call_starts, 1)
    assert metrics.bypass_fire_fgd_s <= allowed
    assert metrics.call_unopen_fgd_s <= allowed


# --- faults ----------------------------------------------------------------------------


def test_vt_unknown_makes_the_plugin_defer_for_that_time_only():
    metrics, _ = run_one(spec(vt_unknown=(HOUR, 60.0)))
    unknown = metrics.defer_s.get("vt_unknown", 0.0)
    assert 240.0 <= unknown <= 480.0  # a minute an hour for six hours, to the 30-s tick


def test_vts_own_decision_is_not_affected_by_its_state_being_unknown():
    clean, _ = run_one(spec(variant="vt_count"))
    faulty, _ = run_one(spec(variant="vt_count", vt_unknown=(HOUR, 60.0)))
    assert sum(faulty.defer_s.values()) == 0.0
    assert faulty.gas_kwh == clean.gas_kwh
    assert faulty.starts == clean.starts


def test_a_restart_closes_the_gate_for_at_least_a_cycle():
    plain, _ = run_one(spec())
    restarted, _ = run_one(spec(restart_at_s=HOUR + 2 * HOUR))
    assert plain.defer_s.get("starting", 0.0) == 0.0  # the warm-up opened the gate
    assert restarted.defer_s.get("starting", 0.0) >= 300.0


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
        (["--variant", "fgd_wishful"], "fgd_wishful"),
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
        (["--set", "zone.wait_off_k=0.9"], "wait_off_k"),
        (["--set", "zone.nothing=1"], "nothing"),
        (["--set", "zone.wait_s=abc"], "wait_s"),
        (["--set", "zone.wait_s"], "wait_s"),
        (["--set", "wait_s=900"], "wait_s"),
        (["--max-runs", "x"], "max-runs"),
    ],
)
def test_the_command_line_refuses_with_exit_2_and_a_message(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], more: list[str], mentions: str
):
    code, printed = cli(capsys, base(tmp_path, *more))
    assert code == 2
    assert mentions in printed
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
        "zone.wait_s=600,900",
        "--sweep",
        "zone.wait_on_k=0.4,0.5",
        "--sweep",
        "zone.lasting_on=0.2,0.3",
    ]
    code, printed = cli(capsys, base(tmp_path, *more))
    assert code == 2
    assert "sweep" in printed.lower()
    assert not (tmp_path / "out" / "runs.csv").exists()


def test_a_refused_sweep_combination_stops_everything_before_the_first_run(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    more = ["--sweep", "zone.wait_on_k=0.5,0.8", "--sweep", "zone.wait_off_k=0.3,0.5"]
    code, printed = cli(capsys, base(tmp_path, *more))
    assert code == 2
    assert "zone.wait_off_k = 0.5" in printed
    assert "zone.wait_on_k = 0.5" in printed
    assert "refused by the plugin's checks (wait_off_k)" in printed
    assert not (tmp_path / "out" / "runs.csv").exists()


def test_a_sweep_against_a_set_value_is_checked_too(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    more = ["--sweep", "zone.wait_on_k=0.5,0.8", "--set", "zone.wait_off_k=0.5"]
    code, printed = cli(capsys, base(tmp_path, *more))
    assert code == 2
    assert "refused by the plugin's checks (wait_off_k)" in printed


# --- the command line, whole runs ------------------------------------------------------


FILES = {"runs.csv", "zones.csv", "verdicts.csv", "summary.txt", "spec.txt"}
RUN = ["--days", "1.3", "--variant", "vt_count", "--variant", "fgd_partial"]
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
