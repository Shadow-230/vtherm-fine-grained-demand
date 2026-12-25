"""CI's equal parts (``tests/parts.py``): every test in exactly one part, each file spread over
all of them, and a part named wrong refused instead of running nothing.

``CONTRIBUTING.md``, Checks: with ``--part-record`` each part writes what it ran
— its ``K/N``, the tests collected before they were dealt and those it kept —, whole or not at
all, by one process; a record that cannot be written fails the run, never a silent skip. The
hook's tests run pytest itself, from the repository, on this file's own pure tests."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from tests.parts import parse_part, part_record, record_path, split_part, write_record

ROOT = Path(__file__).resolve().parents[1]
COUNTS = [1, 2, 3, 4, 5, 6, 7, 8]
SIZES = [0, 1, 3, 4, 5, 17, 100]
SIX = 6


@pytest.mark.parametrize("count", COUNTS)
@pytest.mark.parametrize("size", SIZES)
def test_the_parts_hold_every_test_once(count: int, size: int) -> None:
    items = [f"test_{i}" for i in range(size)]
    kept = [split_part(items, index, count)[0] for index in range(1, count + 1)]
    flat = [item for part in kept for item in part]
    assert sorted(flat) == sorted(items)
    assert len(flat) == len(set(flat))
    for index in range(1, count + 1):
        part, left = split_part(items, index, count)
        assert sorted(part + left) == sorted(items)
        assert not set(part) & set(left)


def test_a_file_spreads_over_every_part_in_its_order() -> None:
    """Consecutive tests (one file's) go to the six parts in turn, so a heavy file weighs on each
    part alike, and each part keeps the collection's order; sizes differ by one at most."""
    items = [f"a{i}" for i in range(3)] + [f"b{i}" for i in range(10)]
    parts = [split_part(items, index, SIX)[0] for index in range(1, SIX + 1)]
    assert parts == [
        ["a0", "b3", "b9"],
        ["a1", "b4"],
        ["a2", "b5"],
        ["b0", "b6"],
        ["b1", "b7"],
        ["b2", "b8"],
    ]
    assert max(map(len, parts)) - min(map(len, parts)) <= 1


@pytest.mark.parametrize("size", SIZES)
def test_six_parts_differ_in_size_by_one_at_most(size: int) -> None:
    sizes = [len(split_part(range(size), index, SIX)[0]) for index in range(1, SIX + 1)]
    assert sum(sizes) == size
    assert max(sizes) - min(sizes) <= 1


@pytest.mark.parametrize(
    ("spec", "expected"),
    [("1/6", (1, 6)), ("6/6", (6, 6)), ("3/6", (3, 6)), ("1/1", (1, 1)), ("8/8", (8, 8))],
)
def test_a_part_is_k_of_n(spec: str, expected: tuple[int, int]) -> None:
    assert parse_part(spec) == expected


WRONG_PARTS = ["0/6", "7/6", "6/0", "6", "1/6/2", "a/6", "-1/6", "", " 1/6", "1/6 ", "1 /6", "06/6"]


@pytest.mark.parametrize("spec", WRONG_PARTS)
def test_a_wrong_part_is_refused(spec: str) -> None:
    with pytest.raises(pytest.UsageError):
        parse_part(spec)


# --- the record, as a function ---------------------------------------------------------------


def test_a_record_names_k_of_n_and_the_two_counts() -> None:
    assert part_record(6, 6, 61, 10) == {"part": "6/6", "collected": 61, "kept": 10}


def test_a_record_is_written_whole_as_one_json_object(tmp_path: Path) -> None:
    path = tmp_path / "record.ha-2.json"
    write_record(path, part_record(2, 6, 61, 10))
    assert json.loads(path.read_bytes().decode("utf-8")) == {
        "part": "2/6",
        "collected": 61,
        "kept": 10,
    }
    assert [p.name for p in tmp_path.iterdir()] == ["record.ha-2.json"]


def test_a_record_replaces_an_earlier_one_whole(tmp_path: Path) -> None:
    path = tmp_path / "record.json"
    path.write_text('{"part": "1/4", "collected": 3, "kept": 1, "stale": true}', encoding="utf-8")
    write_record(path, part_record(1, 6, 61, 11))
    assert json.loads(path.read_text("utf-8")) == {"part": "1/6", "collected": 61, "kept": 11}
    assert [p.name for p in tmp_path.iterdir()] == ["record.json"]


def test_a_record_that_fails_while_written_leaves_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Negative: the move into place fails → the error goes on (the run fails), no record and no
    file beside it is left."""
    path = tmp_path / "record.json"

    def refuse(*_: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", refuse)
    with pytest.raises(OSError, match="disk full"):
        write_record(path, part_record(1, 6, 61, 11))
    assert list(tmp_path.iterdir()) == []


def test_a_record_that_cannot_be_encoded_leaves_nothing(tmp_path: Path) -> None:
    """Negative: a value JSON cannot hold (NaN) → refused, nothing written."""
    path = tmp_path / "record.json"
    with pytest.raises(ValueError, match="JSON"):
        write_record(path, {"part": "1/6", "collected": float("nan"), "kept": 1})
    assert list(tmp_path.iterdir()) == []


def test_a_record_in_a_missing_folder_is_refused(tmp_path: Path) -> None:
    with pytest.raises(pytest.UsageError):
        write_record(tmp_path / "missing" / "record.json", part_record(1, 6, 61, 11))
    with pytest.raises(pytest.UsageError):
        record_path(str(tmp_path / "missing" / "record.json"))
    assert list(tmp_path.iterdir()) == []


def test_a_record_path_that_names_no_file_is_refused(tmp_path: Path) -> None:
    (tmp_path / "folder").mkdir()
    for raw in ("", " ", f"{tmp_path}/", str(tmp_path / "folder"), f"{tmp_path}/.."):
        with pytest.raises(pytest.UsageError):
            record_path(raw)


def test_a_record_path_in_a_folder_that_exists_is_taken(tmp_path: Path) -> None:
    assert record_path(str(tmp_path / "record.json")) == tmp_path / "record.json"


# --- the hook in a real pytest run -----------------------------------------------------------

# This file's own pure tests, collected in a fixed order: the run each part is dealt from.
TARGET = "tests/test_parts.py::test_the_parts_hold_every_test_once"
COLLECTED = len(COUNTS) * len(SIZES)
_SUMMARY = re.compile(r"(\d+) (passed|failed|deselected|error|errors)\b")


def _env(**extra: str) -> dict[str, str]:
    """This process's environment without what its own run hands down (pytest-xdist's worker
    names, pytest's options, coverage's subprocess switches)."""
    env = {
        name: value
        for name, value in os.environ.items()
        if not name.startswith(("PYTEST_", "COV_CORE_", "COVERAGE_"))
    }
    env.update(extra)
    return env


def _command(tmp_path: Path, tag: str, *args: str, target: str = TARGET) -> list[str]:
    # A basetemp of its own: the child would otherwise empty this run's (pyproject's addopts).
    return [
        sys.executable,
        "-m",
        "pytest",
        "-q",
        "-p",
        "no:cacheprovider",
        f"--basetemp={tmp_path / f'basetemp-{tag}'}",
        *args,
        target,
    ]


def _start(
    tmp_path: Path,
    tag: str,
    *args: str,
    env: dict[str, str] | None = None,
    target: str = TARGET,
) -> subprocess.Popen[str]:
    return subprocess.Popen(
        _command(tmp_path, tag, *args, target=target),
        cwd=ROOT,
        env=env if env is not None else _env(),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )


class _Done:
    def __init__(self, process: subprocess.Popen[str]) -> None:
        self.output, _ = process.communicate(timeout=240)
        self.code = process.returncode
        self.counts: dict[str, int] = {}
        for number, word in _SUMMARY.findall(self.output.splitlines()[-1] if self.output else ""):
            self.counts[word.rstrip("s") if word == "errors" else word] = int(number)


def _pytest(
    tmp_path: Path,
    tag: str,
    *args: str,
    env: dict[str, str] | None = None,
    target: str = TARGET,
) -> _Done:
    return _Done(_start(tmp_path, tag, *args, env=env, target=target))


def _load(path: Path) -> dict[str, object]:
    loaded = json.loads(path.read_bytes().decode("utf-8"))
    assert isinstance(loaded, dict)
    return loaded


def test_six_parts_record_what_each_ran_and_together_every_test_once(tmp_path: Path) -> None:
    """Positive: each of the six parts records ``K/6``, the tests collected and the tests it ran;
    the kept counts are the tests each part really ran and add up to the collected count."""
    folder = tmp_path / "records"
    folder.mkdir()
    started = {
        index: _start(
            tmp_path,
            f"p{index}",
            "--part",
            f"{index}/{SIX}",
            f"--part-record={folder / f'record.ha-{index}.json'}",
        )
        for index in range(1, SIX + 1)
    }
    done = {index: _Done(process) for index, process in started.items()}
    kept_sum = 0
    for index, ran in done.items():
        assert ran.code == 0, ran.output
        record = _load(folder / f"record.ha-{index}.json")
        expected_kept = len(range(index - 1, COLLECTED, SIX))
        assert record == {"part": f"{index}/{SIX}", "collected": COLLECTED, "kept": expected_kept}
        assert ran.counts.get("passed") == record["kept"], ran.output
        assert ran.counts.get("passed", 0) + ran.counts.get("deselected", 0) == COLLECTED
        kept_sum += expected_kept
    assert kept_sum == COLLECTED
    assert sorted(p.name for p in folder.iterdir()) == [
        f"record.ha-{index}.json" for index in range(1, SIX + 1)
    ]


def test_under_pytest_xdist_one_worker_writes_the_same_record_whole(tmp_path: Path) -> None:
    """Positive: with two workers, each collecting every test, the record is there once, whole,
    the same as the only process writes, and nothing is left beside it."""
    folder = tmp_path / "records"
    folder.mkdir()
    ran = _pytest(tmp_path, "x", "-n", "2", "--part", "4/6", f"--part-record={folder / 'r.json'}")
    assert ran.code == 0, ran.output
    kept = len(range(3, COLLECTED, SIX))
    assert _load(folder / "r.json") == {"part": "4/6", "collected": COLLECTED, "kept": kept}
    assert ran.counts.get("passed") == kept, ran.output
    assert [p.name for p in folder.iterdir()] == ["r.json"]


def test_a_worker_name_inherited_from_another_run_does_not_stop_the_only_process(
    tmp_path: Path,
) -> None:
    """Mixed-up: a run without pytest-xdist started from inside a worker inherits its
    ``PYTEST_XDIST_WORKER``; the only process still writes its record."""
    path = tmp_path / "record.json"
    env = _env(PYTEST_XDIST_WORKER="gw1", PYTEST_XDIST_WORKER_COUNT="2")
    ran = _pytest(tmp_path, "w", "--part", "2/6", f"--part-record={path}", env=env)
    assert ran.code == 0, ran.output
    assert _load(path)["part"] == "2/6"


def test_a_record_in_a_missing_folder_fails_the_run_before_any_test(tmp_path: Path) -> None:
    """Negative: the record's folder does not exist → the run fails at its start (a usage
    error), no test runs, and no record or folder appears: never a silent skip."""
    missing = tmp_path / "missing"
    for tag, extra in (("m1", ()), ("m2", ("-n", "2"))):
        ran = _pytest(
            tmp_path, tag, *extra, "--part", "1/6", f"--part-record={missing / 'record.json'}"
        )
        assert ran.code == pytest.ExitCode.USAGE_ERROR, ran.output
        assert "does not exist" in ran.output
        assert " passed" not in ran.output
        assert not missing.exists()


def test_a_record_path_that_is_a_folder_fails_the_run(tmp_path: Path) -> None:
    folder = tmp_path / "a-folder"
    folder.mkdir()
    ran = _pytest(tmp_path, "d", "--part", "1/6", f"--part-record={folder}")
    assert ran.code == pytest.ExitCode.USAGE_ERROR, ran.output
    assert " passed" not in ran.output
    assert list(folder.iterdir()) == []


def test_without_part_no_record_is_written(tmp_path: Path) -> None:
    """Negative: ``--part-record`` without ``--part`` (the core tests' form) writes nothing, and
    the run is the whole collection."""
    path = tmp_path / "record.json"
    ran = _pytest(tmp_path, "n", f"--part-record={path}")
    assert ran.code == 0, ran.output
    assert ran.counts.get("passed") == COLLECTED
    assert not path.exists()
    assert [p.name for p in tmp_path.iterdir() if not p.name.startswith("basetemp-")] == []


@pytest.mark.parametrize("spec", ["0/6", "7/6", "6/0", "6", "1/6/2", "a/6"])
def test_a_wrong_part_stops_the_run_before_any_test_and_writes_no_record(
    tmp_path: Path, spec: str
) -> None:
    path = tmp_path / "record.json"
    ran = _pytest(tmp_path, "bad", f"--part={spec}", f"--part-record={path}")
    assert ran.code == pytest.ExitCode.USAGE_ERROR, ran.output
    assert "--part takes K/N" in ran.output
    assert " passed" not in ran.output
    assert not path.exists()


def test_an_earlier_record_never_stands_for_a_run_that_wrote_none(tmp_path: Path) -> None:
    """Stale: a record from an earlier run is removed as the run starts, so a run that ends
    before its collection is dealt (here: a test that is not found) leaves no record."""
    path = tmp_path / "record.json"
    path.write_text(
        json.dumps({"part": "1/6", "collected": COLLECTED, "kept": 10}), encoding="utf-8"
    )
    ran = _pytest(
        tmp_path,
        "s",
        "--part",
        "1/6",
        f"--part-record={path}",
        target="tests/test_parts.py::no_such_test",
    )
    assert ran.code != 0, ran.output
    assert not path.exists()


# --- the tests this repository leaves out by default (the ``slow`` marker) ------------------------

# The simulator's long runs are marked ``slow`` and left out by pyproject's ``-m 'not slow'``. The
# dealing hook runs last (``trylast``), so a part counts and deals what will run, never the slow
# ones: its record then adds up to the tests that ran. Collection only, so no simulator run starts.
SIM = "tests/sim"
_NODE_ID = re.compile(r"^tests/[\w/.-]+\.py::\S.*$")


def _ids(output: str) -> list[str]:
    return [line for line in output.splitlines() if _NODE_ID.match(line)]


def _collected(tmp_path: Path, tag: str, *args: str, target: str = SIM) -> tuple[_Done, list[str]]:
    ran = _pytest(tmp_path, tag, "--collect-only", *args, target=target)
    assert ran.code == 0, ran.output
    return ran, _ids(ran.output)


def test_a_part_deals_the_tests_that_will_run_and_never_a_slow_one(tmp_path: Path) -> None:
    """Positive: with the default ``-m 'not slow'`` the parts' records count no slow test; the
    kept tests of the parts are exactly the tests that run, each in one part."""
    folder = tmp_path / "records"
    folder.mkdir()
    _, running = _collected(tmp_path, "all")
    _, slow = _collected(tmp_path, "slow", "-m", "slow")
    assert running
    assert slow
    assert not set(running) & set(slow)

    dealt: list[list[str]] = []
    for index in (1, 2):
        _, ids = _collected(
            tmp_path,
            f"p{index}",
            "--part",
            f"{index}/2",
            f"--part-record={folder / f'record.{index}.json'}",
        )
        record = _load(folder / f"record.{index}.json")
        assert record == {"part": f"{index}/2", "collected": len(running), "kept": len(ids)}
        assert not set(ids) & set(slow)
        dealt.append(ids)

    assert not set(dealt[0]) & set(dealt[1])
    assert sorted(dealt[0] + dealt[1]) == sorted(running)
    assert dealt[0] == running[0::2]
    assert dealt[1] == running[1::2]


def test_asked_for_the_slow_tests_a_part_deals_those_and_no_others(tmp_path: Path) -> None:
    """Positive: ``-m slow`` beside ``--part`` deals the slow tests only, and the record counts
    them (the record is the tests that will run, whatever the marker expression is)."""
    path = tmp_path / "record.json"
    _, slow = _collected(tmp_path, "slow", "-m", "slow")
    _, ids = _collected(tmp_path, "p", "-m", "slow", "--part", "1/2", f"--part-record={path}")
    assert ids == slow[0::2]
    assert _load(path) == {"part": "1/2", "collected": len(slow), "kept": len(ids)}


def test_a_selection_by_name_is_counted_before_the_parts_are_dealt(tmp_path: Path) -> None:
    """Mixed-up: ``-k`` beside ``--part`` (CI passes none) is applied first, so the record still
    says what the part will run, not the whole file: ``collected`` is the selection's size."""
    path = tmp_path / "record.json"
    target = "tests/test_parts.py"
    _, chosen = _collected(tmp_path, "k", "-k", "test_a_wrong_part_is_refused", target=target)
    assert len(chosen) == len(WRONG_PARTS)
    _, ids = _collected(
        tmp_path,
        "kp",
        "-k",
        "test_a_wrong_part_is_refused",
        "--part",
        "2/3",
        f"--part-record={path}",
        target=target,
    )
    assert ids == chosen[1::3]
    assert _load(path) == {"part": "2/3", "collected": len(chosen), "kept": len(ids)}


def test_a_wrong_part_beside_the_slow_marker_is_still_refused(tmp_path: Path) -> None:
    """Negative: the marker does not soften the part's own check: a wrong K/N stops the run at its
    start whatever else is asked, and writes no record."""
    path = tmp_path / "record.json"
    ran = _pytest(
        tmp_path,
        "w",
        "--collect-only",
        "-m",
        "slow",
        "--part",
        "3/2",
        f"--part-record={path}",
        target=SIM,
    )
    assert ran.code == pytest.ExitCode.USAGE_ERROR, ran.output
    assert "--part takes K/N" in ran.output
    assert not _ids(ran.output)
    assert not path.exists()
