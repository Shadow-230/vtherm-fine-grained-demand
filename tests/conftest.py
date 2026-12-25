"""Shared test setup.

``custom_components`` is imported here, before any Home Assistant fixture runs, as a namespace
package spanning this repository and ``vendor/custom_components`` (VT). Home Assistant's loader
imports ``custom_components`` from its test configuration directory only when the module is not
loaded yet, and that directory holds a regular package that would hide ours.

CI's parts of the tests (``--part K/N``, ``--part-record FILE``, ``tests/parts.py``) are dealt here
too.
"""

from __future__ import annotations

import contextlib
from pathlib import Path

import pytest

import custom_components
from tests.parts import parse_part, part_record, record_path, split_part, write_record

assert getattr(custom_components, "__file__", None) is None, (
    "custom_components must stay a namespace package (no __init__.py) so vendor/ can join it"
)

_HERE = Path(__file__).resolve().parent
_PLAIN_TESTS = (_HERE / "core", _HERE / "sim")
"""Tests that run without Home Assistant: the core's and the simulator's."""

# The pytest-xdist worker that writes a part's record (``CONTRIBUTING.md``, Checks): pytest-xdist
# 3.8.0 names its workers gw0, gw1, … (execnet's gateway ids) and hands each its id as
# ``config.workerinput["workerid"]`` (also exported as PYTEST_XDIST_WORKER, which a process the
# tests start would inherit). The controller collects nothing; without pytest-xdist the only
# process collects and writes.
_RECORD_WRITER = "gw0"


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--part",
        metavar="K/N",
        help="run only part K of N: every N-th test from the K-th (CI's parts, tests/parts.py)",
    )
    parser.addoption(
        "--part-record",
        metavar="FILE",
        help="with --part: write the part's K/N, the tests collected and the tests kept to FILE "
        "(JSON, written whole or not at all; the folder must exist)",
    )


def _writes_the_record(config: pytest.Config) -> bool:
    """One process writes the record: worker gw0 under pytest-xdist, else the only process."""
    worker = getattr(config, "workerinput", None)
    if worker is None:
        return True
    return bool(worker.get("workerid") == _RECORD_WRITER)


def pytest_configure(config: pytest.Config) -> None:
    """A wrong ``--part`` or a record that cannot be written stops the run before any test; the
    controller (or the only process) removes an earlier run's record, so that a run that ends
    before writing its own never leaves one behind for the gathering."""
    spec = config.getoption("--part")
    if spec is None:
        return
    parse_part(spec)
    raw = config.getoption("--part-record")
    if raw is None:
        return
    path = record_path(raw)
    if getattr(config, "workerinput", None) is None:
        with contextlib.suppress(FileNotFoundError):
            path.unlink()


@pytest.hookimpl(trylast=True)
def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """``--part K/N``: this run keeps its part of the collection; the others are deselected.
    With ``--part-record`` one process writes what the part collected and kept.

    ``trylast``: the hook runs after pytest's own ``-m``, ``-k`` and ``--deselect``, so a part
    deals only the tests that will run. This repository's ``pyproject.toml`` leaves the ``slow``
    simulator runs out (``-m 'not slow'``): dealt before that, a part would count tests it never
    runs, and the parts' records would not add up to what ran."""
    spec = config.getoption("--part")
    if spec is None:
        return
    index, count = parse_part(spec)
    collected = len(items)
    kept, left = split_part(items, index, count)
    raw = config.getoption("--part-record")
    if raw is not None and _writes_the_record(config):
        write_record(record_path(raw), part_record(index, count, collected, len(kept)))
    if left:
        config.hook.pytest_deselected(items=left)
    items[:] = kept


@pytest.fixture(autouse=True)
def _custom_integrations(request: pytest.FixtureRequest) -> None:
    """Every test outside ``tests/core`` and ``tests/sim`` may load custom integrations: this
    plugin and VT."""
    if any(request.path.is_relative_to(folder) for folder in _PLAIN_TESTS):
        return
    request.getfixturevalue("enable_custom_integrations")
