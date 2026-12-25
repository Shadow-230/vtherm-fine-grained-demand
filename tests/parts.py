"""CI's equal parts of the tests (``--part K/N``, ``tests/conftest.py``).

CI runs the Home Assistant tests in N jobs side by side. Each takes every N-th test of the
collection, from the K-th: one file's tests sit together in the collection, so each file — a
heavy one too — spreads over every part, and a new test lands in a part without a list to keep.
Every pytest-xdist worker collects the same tests in the same order and so keeps the same ones.

W52 (``plan-w52-six-parts.md``): with ``--part-record=<file>`` a part also writes what it ran — its
``K/N``, the tests collected before they were dealt and the tests it kept — so that the gathering
can prove that N is the number of parts and that every test ran once.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import tempfile
from collections.abc import Sequence
from pathlib import Path

import pytest

_PART = re.compile(r"([1-9][0-9]*)/([1-9][0-9]*)")


def parse_part(spec: str) -> tuple[int, int]:
    """``"K/N"`` as (K, N), 1 ≤ K ≤ N; anything else stops the run before a test runs."""
    found = _PART.fullmatch(spec)
    if found is None or int(found[1]) > int(found[2]):
        raise pytest.UsageError(f"--part takes K/N with 1 <= K <= N, not {spec!r}")
    return int(found[1]), int(found[2])


def split_part[T](items: Sequence[T], index: int, count: int) -> tuple[list[T], list[T]]:
    """Part ``index`` of ``count`` (from 1): the tests it runs and the ones it leaves to the
    other parts, both in the collection's order."""
    kept: list[T] = []
    left: list[T] = []
    for position, item in enumerate(items):
        (kept if position % count == index - 1 else left).append(item)
    return kept, left


def part_record(index: int, count: int, collected: int, kept: int) -> dict[str, object]:
    """The record of one part: ``{"part": "K/N", "collected": …, "kept": …}``."""
    return {"part": f"{index}/{count}", "collected": collected, "kept": kept}


def record_path(raw: str) -> Path:
    """The record's path as given, refused — before any test runs — where it names no file in
    a folder that exists: a record that cannot be written must fail the run, never be skipped."""
    path = Path(raw)
    if not raw.strip() or raw.endswith(("/", os.sep)) or path.name in ("", ".", ".."):
        raise pytest.UsageError(f"--part-record takes a file's path, not {raw!r}")
    if not path.parent.is_dir():
        raise pytest.UsageError(f"--part-record: the folder {str(path.parent)!r} does not exist")
    if path.is_dir():
        raise pytest.UsageError(f"--part-record: {raw!r} is a folder, not a file")
    return path


def write_record(path: Path, record: dict[str, object]) -> None:
    """The record whole or not at all: written beside its place, then moved into it. Any error
    leaves no half-written record (and no file beside it) and goes on to fail the run."""
    folder = path.parent
    if not folder.is_dir():
        raise pytest.UsageError(f"--part-record: the folder {str(folder)!r} does not exist")
    text = json.dumps(record, allow_nan=False) + "\n"
    handle, temporary = tempfile.mkstemp(dir=folder, prefix=f".{path.name}.", suffix=".part")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            stream.write(text)
        os.replace(temporary, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise
