"""The script that decides which tests GitHub runs (``scripts/ci_select.py``).

The step plan GH (sections 4, 5.1 and 6) says what this repository has: four parts of
the other tests beside the core (every test of the count derives from
``PARTS``, and ``test_constants`` states the number once),
no SmartPI, the dashboard's SDK and zip as the two pins beside VT's and the API's,
one vendor call as the VT pin, the lane's documents and tests as ours, and the guarded
folders. The outcome every negative test asserts is CI's equivalent of
control's: doubt never makes less run — the full set (``run`` with ``marker_ok`` false, ``same``
false, not documents only), a warning that runs, a refusal or a failed gathering, never a
confirmation. All names, ids, versions and digests below are invented.

The selection has four outputs, exactly one true — ``documents_only`` (pictures alone: nothing
runs), ``documents`` (the lane: a change to documents alone, into qas, runs the documents' tests
and not the full set), ``refused``, ``run`` —, and the tests below assert which is true and whether
the required check passes, for every input that could let code reach qas with only the documents'
tests run.

With fewer parts a slice or a position of a larger count would be empty or missing and prove
nothing: so every altered set of files, records or results is asserted to differ from the good one.

The script is loaded by path, as ``tests/test_release.py`` loads ``release.py``, inside the ``ci``
fixture: a missing script fails these tests, never the collection of the others.
"""

from __future__ import annotations

import ast
import datetime as dt
import hashlib
import itertools
import json
import os
import re
import shutil
import subprocess
import sys
import tomllib
from collections.abc import Callable, Iterable, Iterator, Mapping
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/ci_select.py"
UTC = dt.UTC

# --- loading the script --------------------------------------------------------------------


def _load_script() -> Any:
    import importlib.util

    name = "vtherm_zone_boiler_demand_ci_select_script"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module  # its dataclasses look their module up there
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(name, None)
        raise
    return module


@pytest.fixture
def ci() -> Any:
    assert SCRIPT.is_file(), "scripts/ci_select.py is missing"
    return _load_script()


needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")

# --- invented data and builders ------------------------------------------------------------

MISSING: Any = object()
NOW = dt.datetime(2026, 12, 20, 12, 0, 0, tzinfo=UTC)
CREATED = NOW - dt.timedelta(hours=1)
EVIDENCE = NOW - dt.timedelta(hours=2)
REPO_ID = 4242
FORK_ID = 9999
RUN_ID = 777
ART_ID = 55
TREE = "0123456789abcdef0123456789abcdef01234567"
OTHER_TREE = "fedcba9876543210fedcba9876543210fedcba98"
COMMIT = "89abcdef0123456789abcdef0123456789abcdef"
WORKFLOW = ".github/workflows/tests.yml"
GROUP_NAMES = ("ha", "ha-minimum")
# The core tests and four parts of the others (the step plan GH, 4.4). Everything below that
# depends on the number derives from PART_NAMES; `test_constants` states the number itself, once.
PART_NAMES = ("core", "1", "2", "3", "4")
DEALT = PART_NAMES[1:]  # the parts dealt by `--part K/N`, each with its record
FIRST = DEALT[0]
LAST = DEALT[-1]
COUNT = len(DEALT)  # N of `--part K/N`
BEYOND = str(COUNT + 1)  # a part the count does not hold
COLLECTED = 61  # the tests every part collected before they were dealt (invented)
LISTS = {
    "ha": ["alpha==1.0", "beta==2.0.1", "gamma-delta==3.1+cpu"],
    "ha-minimum": ["alpha==0.9", "beta==2.0.1", "epsilon==5"],
}
CODE = ["custom_components/vtherm_zone_boiler_demand/climate.py"]
# Documents no test reads: only the pictures (the list's one pattern).
DOCS = ["docs/images/boiler/screen.png", "docs/images/a.png"]
# Every Markdown file is read by `tests/test_docs.py`, so each changes the tests' run.
FORMER_MEMBERS = [
    "docs/en/development/plan.md",
    "docs/en/development/plans/plan-0.1.md",
    "docs/pl/development/plans/plan-dc-docs-corrections.md",
    "docs/en/testing/reports/unreleased.md",
    "docs/pl/testing/reports/0.2.7.md",
    "docs/en/technical/technical.md",
    "docs/pl/technical/technical.md",
    "docs/en/README.md",
    "docs/pl/README.md",
    "README.md",
    "README.pl.md",
    "CLAUDE.md",
    "CONTRIBUTING.md",
]
# The lane (`CONTRIBUTING.md`, Checks): every kind of document, beside the changelog; each a
# document only the documents' tests read.
LANE_PATHS = [
    *FORMER_MEMBERS,
    "CHANGELOG.md",
    "docs/en/specification/device-connections.md",
    "docs/pl/user-guide/user-guide.md",
    "docs/en/user-guide/hot-water.md",
    "docs/en/development/plans/plan-gh.md",
    "docs/xx/a/b/c/d/deep.md",
    "docs/en/a.md",
    "docs/en/sub/README.md",
    "docs/pl/a-b.md",
]
LANE_PICTURES = ["docs/images/a.png", "docs/images/boiler/screen.png", "docs/images/deep/x.svg"]
# The lane's runs (event, base, head branch, head repository, push or pull request): into qas only.
LANE_EVENTS = [
    ("pull_request", "qas", "claude/t", REPO_ID),
    ("push", "qas", None, None),
]
# Paths that are no document of the lane: the whole set runs (the plan's "not a document").
NOT_LANE = [
    "docs/en/specification/device-template.yaml",
    "docs/pl/specification/device-template.yaml",
    "LICENSE",
    "translations/en.json",
    "translations/pl.json",
    "frontend/translations/en.json",
    "frontend/translations/pl.json",
    "hacs.json",
    "custom_components/vtherm_zone_boiler_demand/manifest.json",
    "custom_components/vtherm_zone_boiler_demand/device_files/some_device.yaml",
    "pyproject.toml",
    ".github/workflows/tests.yml",
    "scripts/ci_select.py",
    "custom_components/vtherm_zone_boiler_demand/climate.py",
    "custom_components/vtherm_zone_boiler_demand/NOTES.md",
    "frontend/README.md",
    "frontend/src/NOTES.md",
    "tests/README.md",
    "tests/notes.md",
    "sim/README.md",
    ".github/README.md",
    ".github/pull_request_template.md",
    "devenv/README.md",
    "devenv/notes.md",
    "tests/test_docs.py",
    "tests/test_docs_more.py",
    "tests/core/test_docs.py",
    "tests/integration/test_guide_hot_water.py",
]


def ts(moment: dt.datetime) -> str:
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def norm_name(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def digest_of(lines: Iterable[str]) -> str:
    """The plan's fingerprint, written here independently of the script."""
    pairs = sorted((norm_name(n), v) for n, _, v in (line.partition("==") for line in lines))
    body = "".join(f"{n}=={v}\n" for n, v in pairs)
    return hashlib.sha256(body.encode()).hexdigest()


DIGESTS = {group: digest_of(lines) for group, lines in LISTS.items()}


def good_marker(
    *,
    tree: str = TREE,
    created: dt.datetime = CREATED,
    evidence: dt.datetime = EVIDENCE,
    **over: Any,
) -> dict[str, Any]:
    marker: dict[str, Any] = {
        "version": 1,
        "tree": tree,
        "commit": COMMIT,
        "run_id": RUN_ID,
        "run_attempt": 1,
        "event": "pull_request",
        "created": ts(created),
        "evidence_date": ts(evidence),
        "groups": {
            group: {"digest": DIGESTS[group], "packages": sorted(LISTS[group])}
            for group in GROUP_NAMES
        },
    }
    marker.update(over)
    return marker


def good_entry(
    *, tree: str = TREE, created: dt.datetime = CREATED, art_id: int = ART_ID
) -> dict[str, Any]:
    return {
        "id": art_id,
        "name": f"full-set-{tree}",
        "expired": False,
        "created_at": ts(created),
        "size_in_bytes": 1234,
        "workflow_run": {
            "id": RUN_ID,
            "repository_id": REPO_ID,
            "head_repository_id": REPO_ID,
        },
    }


def good_run(*, run_id: int = RUN_ID, attempt: int = 1) -> dict[str, Any]:
    return {"id": run_id, "path": WORKFLOW, "run_attempt": attempt, "status": "completed"}


def set_key(target: dict[str, Any], key: str, value: Any) -> None:
    if value is MISSING:
        target.pop(key, None)
    else:
        target[key] = value


def entry_set(key: str, value: Any = MISSING) -> Callable[..., None]:
    return lambda entry, run, runs: set_key(entry, key, value)


def wrun_set(key: str, value: Any = MISSING) -> Callable[..., None]:
    return lambda entry, run, runs: set_key(entry["workflow_run"], key, value)


def run_set(key: str, value: Any = MISSING) -> Callable[..., None]:
    return lambda entry, run, runs: set_key(run, key, value)


def pick(
    ci: Any,
    entries: list[Any] | None = None,
    runs: Any = MISSING,
    *,
    tree: str = TREE,
    now: dt.datetime = NOW,
    artifacts: Any = MISSING,
) -> Any:
    if entries is None:
        entries = [good_entry()]
    if runs is MISSING:
        runs = {RUN_ID: good_run()}
    if artifacts is MISSING:
        artifacts = {"total_count": len(entries), "artifacts": entries}
    return ci.pick_marker(artifacts, runs, tree, REPO_ID, now)


def candidate(ci: Any, *, attempt: int = 1, created: dt.datetime = CREATED) -> Any:
    return ci.Candidate(artifact_id=ART_ID, run_id=RUN_ID, created_at=created, run_attempt=attempt)


def accept(ci: Any, marker: Any, *, cand: Any = MISSING, now: dt.datetime = NOW) -> Any:
    if cand is MISSING:
        cand = candidate(ci)
    return ci.accept_marker(cand, marker, TREE, now)


def make_event(
    ci: Any,
    name: str = "pull_request",
    base: str | None = "qas",
    head: str | None = "claude/topic",
    head_repo: int | None = REPO_ID,
    repo: int = REPO_ID,
) -> Any:
    return ci.Event(
        name=name,
        base=base,
        head_branch=head,
        head_repository_id=head_repo,
        repository_id=repo,
    )


def listing(lines: Iterable[str]) -> str:
    return "\n".join(lines) + "\n"


def installed_text(group: str, part: str, lines: Iterable[str], digest: str | None = None) -> str:
    own = digest if digest is not None else digest_of(lines)
    header = [
        f"# group: {group}",
        f"# part: {part}",
        f"# digest: {own}",
        "# python: 3.14.11",
        "# image: ubuntu24 20261215.1",
    ]
    return listing([*header, *sorted(lines)])


def confirmed_text(
    group: str, part: str, run: Any = RUN_ID, digest: Any = None, **over: Any
) -> str:
    body: dict[str, Any] = {
        "group": group,
        "part": part,
        "marker_run": run,
        "digest": DIGESTS[group] if digest is None else digest,
        "python": "3.14.11",
        "image": "ubuntu24 20261215.1",
    }
    body.update(over)
    return json.dumps(body)


def confirmed_files(group: str, **kw: Any) -> dict[str, str | None]:
    return {f"confirmed.{group}-{part}": confirmed_text(group, part, **kw) for part in PART_NAMES}


def kept_of(index: int, count: int, collected: int = COLLECTED) -> int:
    """How many of `collected` tests part `index` of `count` keeps: every count-th from the
    index-th (written here from the plan, not from `tests/parts.py`)."""
    return len(range(index - 1, collected, count))


def record_text(
    part: str,
    *,
    spec: Any = None,
    collected: Any = COLLECTED,
    kept: Any = MISSING,
    **over: Any,
) -> str:
    """A part's record as the tests step leaves it: `{"part": "K/N", "collected", "kept"}`, N the
    number of parts beside the core, kept that part's share of the collected tests."""
    count = len(DEALT)
    body: dict[str, Any] = {
        "part": f"{part}/{count}" if spec is None else spec,
        "collected": collected,
        "kept": kept_of(int(part), count) if kept is MISSING else kept,
    }
    body.update(over)
    return json.dumps(body)


def record_name(group: str, part: str) -> str:
    return f"record.{group}-{part}.json"


def record_files(group: str, parts: Iterable[str] = DEALT) -> dict[str, str | None]:
    return {record_name(group, part): record_text(part) for part in parts}


def coverage_files(group: str) -> dict[str, str | None]:
    files: dict[str, str | None] = {}
    for part in PART_NAMES:
        files[f"coverage.{group}-{part}"] = "binary coverage data"
        files[f"installed.{group}-{part}.txt"] = installed_text(group, part, LISTS[group])
    files.update(record_files(group))
    return files


def both_groups_tested() -> dict[str, str | None]:
    return {**coverage_files("ha"), **coverage_files("ha-minimum")}


GOOD_RESULTS = {"parts": "success", "page": "success", "browser": "success"}
ALL_RESULTS = {**GOOD_RESULTS, "ha": "success", "ha-minimum": "success", "verdict": "success"}
# The jobs the verdict reads where the full set ran: each must be exactly `success`.
VERDICT_JOBS = ["parts", "page", "browser", "ha", "ha-minimum"]


OUTPUT_NAMES = ("documents_only", "documents", "refused", "run")  # exactly one is true


def one_true(which: str) -> dict[str, str]:
    return {k: ("true" if k == which else "false") for k in OUTPUT_NAMES}


# --- the constants -------------------------------------------------------------------------


def test_constants(ci: Any) -> None:
    """The contract's constants: the groups, the parts (the core and four: the only test that
    states the number), the workflow's path, the 7 days."""
    assert tuple(ci.GROUPS) == GROUP_NAMES
    assert tuple(ci.PARTS) == PART_NAMES
    assert tuple(ci.PARTS) == ("core", "1", "2", "3", "4")
    assert COUNT == 4
    assert FIRST != LAST
    assert ci.WORKFLOW_PATH == WORKFLOW
    assert ci.MAX_AGE == dt.timedelta(days=7)


PICTURE_SUFFIXES = (".png", ".svg", ".jpg", ".jpeg", ".gif", ".webp")
# Names the list must never take as a picture: whatever the pattern's text, each runs the tests.
NOT_PICTURES = [
    # A name that is only the suffix names no picture: doubt, so the tests run.
    "docs/images/.png",
    "docs/images/sub/.svg",
    "docs/images/README.md",
    "docs/images/sub/x.md",
    "docs/images/no-extension",
    "docs/images/a b",
    "docs/images/.hidden",
    "docs/images/sub/.hidden",
    "docs/images/a.PNG",
    "docs/images/a.Png",
    "docs/images/a.JPG",
    "docs/images/a.JPEG",
    "docs/images/a.png.md",
    "docs/images/a.svg.md",
    "docs/images/a.png~",
    "docs/images/a.png.bak",
    "docs/images/a.pngx",
    "docs/images/a.svgz",
    "docs/images/a.jpegx",
    "docs/images/a.webp2",
    "docs/images/a.png.",
    "docs/images/apng",
    "docs/images/png",
    "docs/images/a.bmp",
    "docs/images/a.tiff",
    "docs/images/a.ico",
    "docs/images/a.pdf",
    "docs/images/a.py",
    "docs/images/a.json",
    "docs/images/sub/a.txt",
]


def _no_test_reads_patterns(ci: Any) -> list[str]:
    return [getattr(p, "pattern", p) for p in ci.NO_TEST_READS]


def test_no_test_reads_list(ci: Any) -> None:
    """The list of documents no test reads is exactly one full-match pattern, and it names the
    pictures by file type: the six suffixes under `docs/images/`, at any depth, and nothing else.
    Every Markdown document is read by the documents' test. Asserted on
    behaviour, not on the pattern's text."""
    patterns = _no_test_reads_patterns(ci)
    assert len(patterns) == 1
    pattern = patterns[0]
    for suffix in PICTURE_SUFFIXES:
        for path in (
            f"docs/images/a{suffix}",
            f"docs/images/boiler/screen{suffix}",
            f"docs/images/deep/er/still{suffix}",
            f"docs/images/a b{suffix}",
            f"docs/images/.hidden{suffix}",
        ):
            assert re.fullmatch(pattern, path), path
    for path in NOT_PICTURES:
        assert not re.fullmatch(pattern, path), path
    for path in ("docs/images", "docs/images/", "docs/en/a.png", "a.png", "images/a.png", ""):
        assert not re.fullmatch(pattern, path), path


def test_groups_are_the_dependency_groups_of_pyproject(ci: Any) -> None:
    """GROUPS names groups that exist in pyproject.toml, and the workflow file exists."""
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    for group in ci.GROUPS:
        assert group in pyproject["dependency-groups"]
    assert (ROOT / ci.WORKFLOW_PATH).is_file()


# --- documents_only ------------------------------------------------------------------------


@pytest.mark.parametrize(
    "path",
    [
        "docs/images/a.png",
        "docs/images/boiler/screen.png",
        "docs/images/deep/er/still.jpg",
        "docs/images/a.svg",
        "docs/images/a.jpg",
        "docs/images/a.jpeg",
        "docs/images/a.gif",
        "docs/images/sub/a.webp",
        "docs/images/.hidden.png",
        "docs/images/a b.png",
        "docs/images/a.png.png",
        "docs/images/a.md.png",
    ],
)
def test_documents_no_test_reads_are_documents_only(ci: Any, path: str) -> None:
    """Positive: a change to a picture alone — a name under `docs/images/` that ends in one of the
    six picture suffixes, the one thing no test reads — runs no test."""
    assert ci.documents_only([path]) is True


def test_many_documents_no_test_reads_together(ci: Any) -> None:
    """Positive: several pictures together are documents only."""
    assert ci.documents_only(["docs/images/a.png", "docs/images/sub/b.svg"]) is True
    every = [f"docs/images/p{n}{s}" for n, s in enumerate(PICTURE_SUFFIXES)]
    assert ci.documents_only(every) is True
    for event in ("pull_request", "push"):
        sel = ci.select(make_event(ci, event, "qas", "claude/t", REPO_ID), every, False, None)
        assert sel.documents_only is True
        assert sel.run is False


@pytest.mark.parametrize("path", NOT_PICTURES)
def test_a_file_in_the_pictures_folder_that_is_no_picture_runs_the_tests(
    ci: Any, path: str
) -> None:
    """Negative: the pictures are named by file type, not by folder. A Markdown file under
    `docs/images/` (the documents' test reads it), a file with no extension, a hidden file without a
    picture ending, an upper-case ending, a picture's name with something after the suffix
    (`a.png.md`, `a.png~`, `a.pngx`) or a type not in the list runs the tests — alone, beside a real
    picture, in either order, and at the selection on both paths that decide it."""
    assert ci.documents_only([path]) is False
    assert ci.documents_only(["docs/images/a.png", path]) is False
    assert ci.documents_only([path, "docs/images/a.png"]) is False
    assert ci.documents_only([path, path]) is False
    for event in ("pull_request", "push"):
        for files in ([path], ["docs/images/a.png", path], [path, "docs/images/a.png"]):
            sel = ci.select(make_event(ci, event, "qas", "claude/t", REPO_ID), files, False, None)
            assert sel.run is True, (event, files)
            assert sel.documents_only is False, (event, files)
            assert sel.documents is False, (event, files)
            assert sel.refused is False, (event, files)


@pytest.mark.parametrize("path", FORMER_MEMBERS)
def test_a_former_member_of_the_list_alone_now_runs_the_tests(ci: Any, path: str) -> None:
    """Negative: each document the old list covered — a plan, a report, the technical document in
    each language, the READMEs, `CLAUDE.md`, `CONTRIBUTING.md` — is read
    by the documents' test now, so alone it is not documents only."""
    assert ci.documents_only([path]) is False


@pytest.mark.parametrize("path", FORMER_MEMBERS)
@pytest.mark.parametrize("event", ["pull_request", "push"])
def test_a_former_member_alone_is_the_lane_at_the_selection(ci: Any, path: str, event: str) -> None:
    """At the selection's level: a pull request into qas or a push to qas with no marker that
    changes only such a Markdown document runs the lane — the documents' tests, not the full set
    (documents, not run, not documents only, not refused)."""
    sel = ci.select(make_event(ci, event, "qas", "claude/t", REPO_ID), [path], False, None)
    assert sel.documents is True
    assert sel.run is False
    assert sel.documents_only is False
    assert sel.refused is False
    assert sel.marker_ok is False


@pytest.mark.parametrize("path", FORMER_MEMBERS)
def test_a_picture_with_a_markdown_file_is_the_lane(ci: Any, path: str) -> None:
    """Pictures together with Markdown run the lane, in either order — never "documents
    only", which is pictures alone."""
    assert ci.documents_only(["docs/images/a.png", path]) is False
    assert ci.documents_only([path, "docs/images/a.png"]) is False
    for files in (["docs/images/a.png", path], [path, "docs/images/a.png"]):
        sel = ci.select(
            make_event(ci, "pull_request", "qas", "claude/t", REPO_ID), files, False, None
        )
        assert sel.documents is True
        assert sel.run is False
        assert sel.documents_only is False


@pytest.mark.parametrize(
    "path",
    [
        "docs/images",
        "docs/images/",
        "xdocs/images/a.png",
        "docs/imagesx/a.png",
        "docs/image/a.png",
        "docs/Images/a.png",
        "docs/en/images/a.png",
        "/docs/images/a.png",
        "./docs/images/a.png",
        "docs/images/../x.md",
        "docs/images/../README.md",
        "docs/images/./a.png",
        "docs/images//a.png",
        "docs//images/a.png",
        "docs/images/a.png/",
        " docs/images/a.png",
        "docs/images/a.png ",
        "docs/images/a.png\n",
        "docs\\images\\a.png",
        "",
    ],
)
def test_a_path_that_only_looks_like_a_picture_runs_the_tests(ci: Any, path: str) -> None:
    """Negative: the list's one pattern is matched in full and the path must be clean — a bare
    folder, a prefixed or misspelt one, a `..` that leaves it, an empty segment or name is not a
    picture, so it is not documents only (alone, beside a picture, and at the selection)."""
    assert ci.documents_only([path]) is False
    assert ci.documents_only(["docs/images/a.png", path]) is False
    sel = ci.select(make_event(ci, "pull_request", "qas", "claude/t", REPO_ID), [path], False, None)
    assert sel.documents_only is False
    assert sel.documents is False
    assert sel.run is True


@pytest.mark.parametrize(
    "path",
    [
        "CHANGELOG.md",
        "LICENSE",
        "docs/pl/specification/device-template.yaml",
        "docs/en/specification/device-connections.md",
        "docs/en/user-guide/hot-water.md",
        "notes.md",
        "docs/en/notes.md",
        ".gitignore",
        "foo/bar.py",
        "./README.md",
        "README.md ",
        " README.md",
        "README.md\n",
        "README.MD",
        "Readme.md",
        "readme.md",
        "docs/README.md",
        "docs/en/sub/README.md",
        "docs/en/development",
        "docs/en/development/",
        "docs/en/developmentx/a.md",
        "docs/images/",
        "docs/images",
        "devenv/runner.py",
        "devenv/README.md",
        "devenv/README.md/x",
        ".github/workflows/tests.yml",
        ".github/rulesets/main.json",
        "hacs.json",
        "pyproject.toml",
        "scripts/ci_select.py",
        "custom_components/vtherm_zone_boiler_demand/climate.py",
        "frontend/src/main.ts",
        "",
    ],
)
def test_other_paths_are_not_documents_only(ci: Any, path: str) -> None:
    """Negative: any path outside the list (or spelt a little differently) runs the full set."""
    assert ci.documents_only([path]) is False


@pytest.mark.parametrize(
    "files",
    [
        None,
        [],
        (),
        "",
        "README.md",
        [None],
        [5],
        [b"README.md"],
        [["README.md"]],
        ["README.md", None],
        ["docs/images/a.png", "CHANGELOG.md"],
        ["docs/images/a.png", ".github/workflows/tests.yml"],
        ["docs/images/a.png", "docs/en/user-guide/hot-water.md"],
        ["docs/images/a.png", "custom_components/vtherm_zone_boiler_demand/climate.py"],
        ["custom_components/vtherm_zone_boiler_demand/climate.py", "docs/images/a.png"],
        ["docs/images/a.png", "README.md"],
        ["docs/en/development/x.md", "docs/images/a.png"],
    ],
    ids=lambda f: repr(f)[:60],
)
def test_documents_only_doubt_runs_everything(ci: Any, files: Any) -> None:
    """Negative: no list, an empty one, wrong types, or one path outside the list is not
    documents only (a rename counts both names, a deleted file its name)."""
    assert ci.documents_only(files) is False


# --- the lane: documents alone run the documents' tests, not the full set -------------

LANE_REASON = "the documents' tests, not the full set"


def lane_selection(
    ci: Any,
    files: Any,
    *,
    event: str = "pull_request",
    base: str | None = "qas",
    head: str | None = "claude/t",
    head_repo: int | None = REPO_ID,
    marker_ok: bool = False,
    switch: str | None = None,
) -> Any:
    return ci.select(make_event(ci, event, base, head, head_repo), files, marker_ok, switch)


def test_the_lanes_lists(ci: Any) -> None:
    """The lane's lists beside the pictures': `DOCUMENTS` and `DOCUMENT_TESTS` are tuples of
    text; `DOCUMENTS` are full-match patterns that cover no picture (pictures alone run nothing,
    so the two never overlap); `DOCUMENT_TESTS` holds the documents' test file, run whole, and the
    changelog's one test as a node id (the step plan GH, 5.1); `NO_TEST_READS` is as it was. Here
    there is no devenv README among the documents (4.2)."""
    assert isinstance(ci.DOCUMENTS, tuple)
    assert isinstance(ci.DOCUMENT_TESTS, tuple)
    assert ci.DOCUMENTS
    assert all(isinstance(p, str) for p in (*ci.DOCUMENTS, *ci.DOCUMENT_TESTS))
    patterns = [re.compile(p) for p in ci.DOCUMENTS]
    for picture in (*LANE_PICTURES, "docs/images/a.jpg", "docs/images/a.webp"):
        assert not any(p.fullmatch(picture) for p in patterns), picture
    assert not any(p.fullmatch("devenv/README.md") for p in patterns)
    assert len(_no_test_reads_patterns(ci)) == 1
    assert sorted(ci.DOCUMENT_TESTS) == sorted(
        [
            "tests/test_docs.py",
            "tests/test_release.py::test_the_changelog_is_ready_for_the_next_release",
        ]
    )


@pytest.mark.parametrize("path", LANE_PATHS)
def test_each_document_of_the_lane_alone_is_lane_only(ci: Any, path: str) -> None:
    """Positive: every row of the plan's table, alone — a Markdown file under `docs/<two-letter
    language>/` at any depth, a top-level document, the changelog — is the
    lane's, and no picture, so not "documents only" (which is pictures alone)."""
    assert ci.lane_only([path]) is True
    assert ci.documents_only([path]) is False


def test_documents_of_the_lane_together_with_or_without_pictures(ci: Any) -> None:
    """Positive: many documents together, the same path twice, and with pictures in either place
    are the lane's; pictures alone are not (they run nothing: `documents_only`)."""
    assert ci.lane_only(LANE_PATHS) is True
    assert ci.lane_only([LANE_PATHS[0], LANE_PATHS[0]]) is True
    assert ci.lane_only([*LANE_PICTURES, *LANE_PATHS]) is True
    assert ci.lane_only([*LANE_PATHS, *LANE_PICTURES]) is True
    assert ci.lane_only([*LANE_PICTURES[:1], LANE_PATHS[0], *LANE_PICTURES[1:]]) is True
    assert ci.lane_only(["docs/images/a.png", "README.md"]) is True
    assert ci.lane_only(LANE_PICTURES) is False
    assert ci.documents_only(LANE_PICTURES) is True
    assert ci.documents_only([*LANE_PICTURES, "README.md"]) is False


@pytest.mark.parametrize(("event", "base", "head", "head_repo"), LANE_EVENTS)
@pytest.mark.parametrize("path", LANE_PATHS)
def test_a_document_alone_is_the_lane_at_the_selection(
    ci: Any, event: str, base: str, head: str | None, head_repo: int | None, path: str
) -> None:
    """Positive, at the selection: a pull request into qas and a push to qas with no marker that
    change a document alone run the lane — `documents` and nothing else true, no marker accepted —
    and its reason says the documents' tests, not the full set."""
    sel = lane_selection(ci, [path], event=event, base=base, head=head, head_repo=head_repo)
    assert [sel.documents_only, sel.documents, sel.refused, sel.run] == [False, True, False, False]
    assert sel.marker_ok is False
    assert LANE_REASON in sel.reason


@pytest.mark.parametrize(("event", "base", "head", "head_repo"), LANE_EVENTS)
def test_many_documents_with_pictures_are_the_lane_at_the_selection(
    ci: Any, event: str, base: str, head: str | None, head_repo: int | None
) -> None:
    """Positive: every document of the lane together, the same path twice, and with pictures in
    either order — the lane."""
    for files in (
        LANE_PATHS,
        [LANE_PATHS[0]] * 2,
        [*LANE_PICTURES, *LANE_PATHS],
        [*LANE_PATHS, *LANE_PICTURES],
    ):
        sel = lane_selection(ci, files, event=event, base=base, head=head, head_repo=head_repo)
        assert sel.documents is True
        assert [sel.documents_only, sel.refused, sel.run] == [False, False, False]


@pytest.mark.parametrize(("event", "base", "head", "head_repo"), LANE_EVENTS)
def test_pictures_alone_still_run_nothing_at_the_selection(
    ci: Any, event: str, base: str, head: str | None, head_repo: int | None
) -> None:
    """Positive: pictures alone keep their answer — `documents_only`, not the lane — and the
    reason "documents only"."""
    sel = lane_selection(ci, LANE_PICTURES, event=event, base=base, head=head, head_repo=head_repo)
    assert [sel.documents_only, sel.documents, sel.refused, sel.run] == [True, False, False, False]
    assert "documents only" in sel.reason
    assert LANE_REASON not in sel.reason


@pytest.mark.parametrize("path", NOT_LANE)
def test_a_path_that_is_no_document_of_the_lane_runs_the_whole_set(ci: Any, path: str) -> None:
    """Negative, not a document: the device template (users copy it as a device file), the
    licence, every translation, the manifests, a device file, `pyproject.toml`, the workflow, the
    selection script, a Markdown file in a code folder (`custom_components/` ships in the zip), and
    any test file, `tests/test_docs.py` too — alone, beside a document of the lane
    and beside a picture, in either order, never the lane."""
    assert ci.lane_only([path]) is False
    assert ci.lane_only(["README.md", path]) is False
    assert ci.lane_only([path, "README.md"]) is False
    assert ci.lane_only([*LANE_PICTURES, path]) is False
    assert ci.documents_only([path]) is False
    for event, base, head, head_repo in LANE_EVENTS:
        for files in (
            [path],
            ["README.md", path],
            [path, "README.md"],
            ["docs/images/a.png", path],
        ):
            sel = lane_selection(ci, files, event=event, base=base, head=head, head_repo=head_repo)
            assert [sel.documents_only, sel.documents, sel.refused, sel.run] == [
                False,
                False,
                False,
                True,
            ], (event, files)


# Wrong form of a path: each is refused alone and beside a good document, in either order.
WRONG_PATH_FORMS = [
    " docs/en/a.md",
    "docs/en/a.md ",
    "docs/en/a.md\n",
    "docs/en/a.md\r",
    "\tdocs/en/a.md",
    "docs/en/a.md\0",
    "./docs/en/a.md",
    "docs//en/a.md",
    "docs/en//a.md",
    "docs/en/../en/a.md",
    "docs/en/../../README.md",
    "docs/en/./a.md",
    "docs/en/sub/..",
    "/docs/en/a.md",
    "docs\\en\\a.md",
    "docs/en/a.md/",
    "docs/en/a.MD",
    "docs/en/a.Md",
    "docs/en/a.md.py",
    "docs/en/a.md.bak",
    "docs/en/a.mdx",
    "docs/en/.md",
    "docs/en/",
    "docs/en",
    "docs/",
    "docs",
    "docs/x.md",
    "docs/eng/a.md",
    "docs/EN/a.md",
    "docs/e/a.md",
    "docs/e1/a.md",
    "docs/1e/a.md",
    "docs/e-/a.md",
    "docs/éé/a.md",
    "Docs/en/a.md",
    "DOCS/en/a.md",
    "xdocs/en/a.md",
    "docs/images/README.md",
    "docs/images/sub/x.md",
    "docs/images/a.png.md",
    "readme.md",
    "Readme.md",
    "README.MD",
    "README.md ",
    " README.md",
    "README.md\n",
    "./README.md",
    "/README.md",
    "README.md/",
    "README.md/x",
    "README.pl.md.bak",
    "README.pl.md ",
    "README.fr.md",
    "sub/README.md",
    "CONTRIBUTING.md.bak",
    "contributing.md",
    "claude.md",
    "CLAUDE.MD",
    "CHANGELOG.MD",
    "changelog.md",
    "./CHANGELOG.md",
    "CHANGELOG.md\n",
    "devenv/readme.md",
    "devenv//README.md",
    "devenv/./README.md",
    "x/devenv/README.md",
    "devenv/README.md/x",
    "devenv/README.md",  # the devenv README is no document of the lane here (4.2)
    "",
]


@pytest.mark.parametrize("path", WRONG_PATH_FORMS, ids=repr)
def test_a_wrongly_formed_path_is_never_the_lane(ci: Any, path: str) -> None:
    """Negative, wrong form: a space or line break around the path, `./`, `//`, `..`, a leading `/`,
    a backslash, a trailing `/`, a wrong-case or longer ending (`.MD`, `.md.py`, `.mdx`), a
    language folder that is not two lower-case letters (`docs/eng/`, `docs/EN/`, none), the
    pictures' folder, a name that is only the ending (`docs/en/.md`), a README that is not the
    top-level one — each runs the whole set, alone and beside a document of the lane."""
    assert ci.lane_only([path]) is False
    assert ci.lane_only(["docs/en/a.md", path]) is False
    assert ci.lane_only([path, "docs/en/a.md"]) is False
    assert ci.lane_only(["README.md", path, "CHANGELOG.md"]) is False
    for event, base, head, head_repo in LANE_EVENTS:
        for files in ([path], ["docs/en/a.md", path], [path, "docs/en/a.md"]):
            sel = lane_selection(ci, files, event=event, base=base, head=head, head_repo=head_repo)
            assert sel.documents is False, (event, files)
            assert sel.run is True, (event, files)
            assert sel.documents_only is False, (event, files)
            assert sel.refused is False, (event, files)


WRONG_LISTS = [
    None,
    [],
    (),
    "",
    "README.md",
    "docs/en/a.md",
    b"README.md",
    b"docs/en/a.md",
    5,
    5.5,
    True,
    {"README.md": 1},
    {"README.md"},
    [None],
    [5],
    [True],
    [b"README.md"],
    [["README.md"]],
    [("README.md",)],
    [{"README.md"}],
    ["README.md", None],
    [None, "README.md"],
    ["README.md", 5],
    ["README.md", b"CLAUDE.md"],
    ["README.md", ["CLAUDE.md"]],
    ["docs/images/a.png", None],
]


@pytest.mark.parametrize("files", WRONG_LISTS, ids=lambda f: repr(f)[:50])
def test_a_wrong_file_list_is_never_the_lane(ci: Any, files: Any) -> None:
    """Negative, wrong type: no list, an empty one, a string or bytes (not a list of names), a
    number, a nested list, `None` inside — doubt, so the whole set at the selection (a bare string
    is not a list of one path; its characters are not paths)."""
    assert ci.lane_only(files) is False
    assert ci.documents_only(files) is False
    for event, base, head, head_repo in LANE_EVENTS:
        sel = lane_selection(ci, files, event=event, base=base, head=head, head_repo=head_repo)
        assert [sel.documents_only, sel.documents, sel.refused, sel.run] == [
            False,
            False,
            False,
            True,
        ]


@pytest.mark.parametrize(
    "mixed",
    [
        ["README.md", "custom_components/vtherm_zone_boiler_demand/climate.py"],
        ["custom_components/vtherm_zone_boiler_demand/climate.py", "README.md"],
        ["docs/en/a.md", "scripts/ci_select.py", "docs/pl/a.md"],
        ["docs/en/a.md", ".github/workflows/tests.yml"],
        [".github/workflows/tests.yml", "docs/en/a.md"],
        ["docs/en/a.md", "docs/images/a.png", "custom_components/x.py"],
        ["docs/images/a.png", "custom_components/x.py"],
        ["docs/en/a.md", ""],
        ["", "docs/en/a.md"],
        ["docs/en/a.md", "", "README.md"],
        ["docs/images/a.png", ""],
        ["", "docs/images/a.png"],
        ["CHANGELOG.md", "tests/test_docs.py"],
        ["tests/test_docs.py", "docs/en/a.md"],
        ["docs/en/a.md", "docs/en/specification/device-template.yaml"],
        ["docs/en/a.md", "translations/en.json"],
        ["docs/en/a.md", "LICENSE"],
    ],
    ids=lambda f: "+".join(p.rsplit("/", 1)[-1] or "empty" for p in f),
)
def test_a_document_with_one_other_path_is_never_the_lane(ci: Any, mixed: list[str]) -> None:
    """Negative, mixed: a document of the lane (or a picture) with one code path, in either order,
    or with an empty path — the whole set. One path outside the lane is enough."""
    assert ci.lane_only(mixed) is False
    assert ci.documents_only(mixed) is False
    for event, base, head, head_repo in LANE_EVENTS:
        sel = lane_selection(ci, mixed, event=event, base=base, head=head, head_repo=head_repo)
        assert [sel.documents_only, sel.documents, sel.refused, sel.run] == [
            False,
            False,
            False,
            True,
        ]


LANE_FILE_SETS = {
    "a-document": ["docs/en/a.md"],
    "many-documents": LANE_PATHS,
    "documents-with-pictures": ["docs/images/a.png", "README.md"],
    "pictures-alone": ["docs/images/a.png"],
}


@pytest.mark.parametrize(
    "base",
    [
        "dev",
        "feature/x",
        "claude/topic",
        "qas/x",
        "QAS",
        "Qas",
        "qas ",
        " qas",
        "qas\n",
        "refs/heads/qas",
        "origin/qas",
        "mainx",
        "",
        None,
    ],
    ids=repr,
)
@pytest.mark.parametrize("name", sorted(LANE_FILE_SETS))
def test_a_pull_request_into_another_base_runs_the_whole_set(
    ci: Any, base: str | None, name: str
) -> None:
    """Negative, the base: "documents only" and the lane are for a pull request into `qas`
    alone — a base changed to `qas` later brings no earlier green check with it. Into a work
    branch, `dev`, a base spelt a little differently, an empty or a missing base, the whole set
    runs, pictures alone included."""
    sel = lane_selection(ci, LANE_FILE_SETS[name], base=base)
    assert [sel.documents_only, sel.documents, sel.refused, sel.run] == [False, False, False, True]
    assert sel.marker_ok is False


@pytest.mark.parametrize("name", sorted(LANE_FILE_SETS))
@pytest.mark.parametrize(
    ("head", "head_repo", "want"),
    [("qas", REPO_ID, "run"), ("claude/t", REPO_ID, "refused"), ("qas", FORK_ID, "refused")],
)
def test_documents_into_main_are_never_the_lane(
    ci: Any, name: str, head: str, head_repo: int, want: str
) -> None:
    """Negative, the event: documents into `main` — from this repository's `qas` the whole set (or
    a confirmation, below), from anywhere else refused. Never the lane, never "documents only"."""
    sel = lane_selection(ci, LANE_FILE_SETS[name], base="main", head=head, head_repo=head_repo)
    assert sel.documents is False
    assert sel.documents_only is False
    assert sel.run is (want == "run")
    assert sel.refused is (want == "refused")


@pytest.mark.parametrize("name", sorted(LANE_FILE_SETS))
def test_documents_into_main_from_qas_with_a_marker_confirm_never_the_lane(
    ci: Any, name: str
) -> None:
    sel = lane_selection(ci, LANE_FILE_SETS[name], base="main", head="qas", marker_ok=True)
    assert [sel.documents_only, sel.documents, sel.refused, sel.run] == [False, False, False, True]
    assert sel.marker_ok is True


@pytest.mark.parametrize("name", sorted(LANE_FILE_SETS))
@pytest.mark.parametrize(
    ("event", "base", "marker_ok"),
    [
        ("push", "main", False),
        ("push", "main", True),
        ("push", "qas", True),
        ("push", "dev", False),
        ("push", "feature/x", False),
        ("push", "QAS", False),
        ("push", None, False),
        ("push", "", False),
        ("workflow_dispatch", "qas", False),
        ("workflow_dispatch", "main", False),
        ("schedule", "main", False),
        ("schedule", "qas", True),
        ("pull_request_target", "qas", False),
        ("issue_comment", "qas", False),
        ("something_new", "qas", True),
        ("", "qas", False),
        ("", None, False),
    ],
    ids=repr,
)
def test_documents_on_any_other_event_run_the_whole_set(
    ci: Any, name: str, event: str, base: str | None, marker_ok: bool
) -> None:
    """Negative, the event: a push to `main`, to another branch or with a missing ref; a push to
    `qas` with a marker (it confirms the run: marker accepted, the whole set stays `run`); the
    schedule, a run by hand and an unknown or empty event — never the lane, never "documents
    only". Only a pull request into `qas` and a push to `qas` with no marker can be either."""
    sel = lane_selection(
        ci,
        LANE_FILE_SETS[name],
        event=event,
        base=base,
        head=None,
        head_repo=None,
        marker_ok=marker_ok,
    )
    assert [sel.documents_only, sel.documents, sel.refused, sel.run] == [False, False, False, True]
    # Only a push to qas or to main takes the marker it was given (the run then confirms).
    assert sel.marker_ok is (marker_ok and event == "push" and base in ("qas", "main"))


@pytest.mark.parametrize("name", sorted(LANE_FILE_SETS))
@pytest.mark.parametrize("switch", ["true", "TRUE", "True", "1", "yes", "on", "x", "falsey"])
@pytest.mark.parametrize(("event", "base", "head", "head_repo"), LANE_EVENTS)
def test_the_switch_on_never_gives_the_lane(
    ci: Any,
    name: str,
    switch: str,
    event: str,
    base: str,
    head: str | None,
    head_repo: int | None,
) -> None:
    """Negative, the owner's switch: on, every run is the whole set, a lane or "documents only"
    included, and no marker is accepted."""
    for marker_ok in (False, True):
        sel = lane_selection(
            ci,
            LANE_FILE_SETS[name],
            event=event,
            base=base,
            head=head,
            head_repo=head_repo,
            marker_ok=marker_ok,
            switch=switch,
        )
        assert [sel.documents_only, sel.documents, sel.refused, sel.run] == [
            False,
            False,
            False,
            True,
        ]
        assert sel.marker_ok is False


@pytest.mark.parametrize("switch", [None, "", "false", "FALSE", " false "])
@pytest.mark.parametrize(("event", "base", "head", "head_repo"), LANE_EVENTS)
def test_the_switch_off_leaves_the_lane(
    ci: Any,
    switch: str | None,
    event: str,
    base: str,
    head: str | None,
    head_repo: int | None,
) -> None:
    """The switch unset, empty or false is the normal selection: the lane stays the lane, and a
    marker given beside a documents-only change is not accepted (the lane writes none either)."""
    for marker_ok in (False, True):
        sel = lane_selection(
            ci,
            ["README.md"],
            event=event,
            base=base,
            head=head,
            head_repo=head_repo,
            marker_ok=marker_ok,
            switch=switch,
        )
        if event == "push" and marker_ok:
            assert sel.run is True
            assert sel.documents is False
            assert sel.marker_ok is True
        else:
            assert sel.documents is True
            assert sel.marker_ok is False


# --- switch_on -----------------------------------------------------------------------------


@pytest.mark.parametrize("raw", [None, "", " ", "false", "FALSE", "False", " false ", "\tfalse\n"])
def test_switch_is_off(ci: Any, raw: str | None) -> None:
    """The owner's variable unset, empty or false (any case, spaces ignored) is off."""
    assert ci.switch_on(raw) is False


@pytest.mark.parametrize("raw", ["true", "TRUE", "True", "1", "yes", "on", "0", "no", "falsey"])
def test_switch_is_on_for_anything_else(ci: Any, raw: str) -> None:
    """Anything but off counts as on: more tests run, never fewer."""
    assert ci.switch_on(raw) is True


# --- select --------------------------------------------------------------------------------

GUIDE = ["docs/images/a.png", "docs/en/user-guide/hot-water.md"]
REN = ["docs/images/moved.png", "custom_components/vtherm_zone_boiler_demand/old.py"]
EV = "pull_request"

# (id, event name, base, head branch, head repository id, files, marker_ok, switch, kind)
SELECT_CASES: list[tuple[Any, ...]] = [
    ("pr-qas-code", EV, "qas", "claude/t", REPO_ID, CODE, False, None, "run"),
    ("pr-qas-code-marker", EV, "qas", "claude/t", REPO_ID, CODE, True, None, "run+ok"),
    ("pr-dev-code-marker", EV, "dev", "claude/t", REPO_ID, CODE, True, "", "run+ok"),
    ("pr-other-base", EV, "feature/x", "claude/t", REPO_ID, CODE, False, "false", "run"),
    ("pr-qas-docs", EV, "qas", "claude/t", REPO_ID, DOCS, False, None, "docs"),
    ("pr-qas-docs-marker-given", EV, "qas", "claude/t", REPO_ID, DOCS, True, None, "docs"),
    # "Documents only" is for a pull request into qas alone; into any other base, pictures
    # included, the whole set runs.
    ("pr-dev-docs", EV, "dev", "claude/t", REPO_ID, DOCS, False, None, "run"),
    ("pr-work-base-docs", EV, "feature/x", "claude/t", REPO_ID, DOCS, False, None, "run"),
    ("pr-dev-lane", EV, "dev", "claude/t", REPO_ID, LANE_PATHS, False, None, "run"),
    ("pr-work-base-lane", EV, "feature/x", "claude/t", REPO_ID, LANE_PATHS, False, None, "run"),
    ("pr-dev-lane-marker", EV, "dev", "claude/t", REPO_ID, LANE_PATHS, True, None, "run+ok"),
    ("pr-qas-no-files", EV, "qas", "claude/t", REPO_ID, None, False, None, "run"),
    ("pr-qas-no-files-marker", EV, "qas", "claude/t", REPO_ID, None, True, None, "run+ok"),
    ("pr-qas-empty-files", EV, "qas", "claude/t", REPO_ID, [], False, None, "run"),
    ("pr-qas-guide", EV, "qas", "claude/t", REPO_ID, GUIDE, False, None, "lane"),
    ("pr-qas-lane", EV, "qas", "claude/t", REPO_ID, LANE_PATHS, False, None, "lane"),
    ("pr-qas-lane-marker-given", EV, "qas", "claude/t", REPO_ID, LANE_PATHS, True, None, "lane"),
    (
        "pr-qas-lane-and-code",
        EV,
        "qas",
        "claude/t",
        REPO_ID,
        [*LANE_PATHS, *CODE],
        False,
        None,
        "run",
    ),
    (
        "pr-qas-code-and-lane",
        EV,
        "qas",
        "claude/t",
        REPO_ID,
        [*CODE, *LANE_PATHS],
        True,
        None,
        "run+ok",
    ),
    (
        "pr-qas-not-lane",
        EV,
        "qas",
        "claude/t",
        REPO_ID,
        [*LANE_PATHS, *NOT_LANE],
        False,
        None,
        "run",
    ),
    ("pr-main-from-qas-lane", EV, "main", "qas", REPO_ID, LANE_PATHS, False, None, "run"),
    ("pr-main-from-qas-lane-marker", EV, "main", "qas", REPO_ID, LANE_PATHS, True, None, "run+ok"),
    ("pr-main-from-work-lane", EV, "main", "claude/t", REPO_ID, LANE_PATHS, False, None, "refused"),
    ("pr-no-base-lane", EV, None, "claude/t", REPO_ID, LANE_PATHS, False, None, "run"),
    ("pr-empty-base-lane", EV, "", "claude/t", REPO_ID, LANE_PATHS, False, None, "run"),
    ("pr-upper-base-lane", EV, "QAS", "claude/t", REPO_ID, LANE_PATHS, False, None, "run"),
    ("pr-qas-rename", EV, "qas", "claude/t", REPO_ID, REN, False, None, "run"),
    ("pr-main-from-qas-code", EV, "main", "qas", REPO_ID, CODE, False, None, "run"),
    ("pr-main-from-qas-marker", EV, "main", "qas", REPO_ID, CODE, True, None, "run+ok"),
    ("pr-main-from-qas-docs", EV, "main", "qas", REPO_ID, DOCS, False, None, "run"),
    ("pr-main-from-qas-docs-marker", EV, "main", "qas", REPO_ID, DOCS, True, None, "run+ok"),
    ("pr-main-from-qas-no-files", EV, "main", "qas", REPO_ID, None, False, None, "run"),
    ("pr-main-from-work", EV, "main", "claude/t", REPO_ID, CODE, False, None, "refused"),
    ("pr-main-from-work-marker", EV, "main", "claude/t", REPO_ID, CODE, True, None, "refused"),
    ("pr-main-from-work-docs", EV, "main", "claude/t", REPO_ID, DOCS, False, None, "refused"),
    ("pr-main-from-fork-qas", EV, "main", "qas", FORK_ID, CODE, False, None, "refused"),
    ("pr-main-from-fork-qas-marker", EV, "main", "qas", FORK_ID, DOCS, True, None, "refused"),
    ("pr-main-no-head-repo", EV, "main", "qas", None, CODE, False, None, "refused"),
    ("pr-main-no-head-branch", EV, "main", None, REPO_ID, CODE, True, None, "refused"),
    ("pr-main-head-QAS", EV, "main", "QAS", REPO_ID, CODE, False, None, "refused"),
    ("pr-main-head-qas-suffix", EV, "main", "qas/x", REPO_ID, CODE, False, None, "refused"),
    ("pr-main-head-feature-qas", EV, "main", "feature/qas", REPO_ID, CODE, False, None, "refused"),
    ("pr-main-head-qas-space", EV, "main", "qas ", REPO_ID, CODE, False, None, "refused"),
    ("push-qas-marker", "push", "qas", None, None, CODE, True, None, "run+ok"),
    ("push-qas-marker-docs", "push", "qas", None, None, DOCS, True, None, "run+ok"),
    ("push-qas-docs", "push", "qas", None, None, DOCS, False, None, "docs"),
    ("push-qas-code", "push", "qas", None, None, CODE, False, None, "run"),
    ("push-qas-no-files", "push", "qas", None, None, None, False, None, "run"),
    ("push-qas-empty-files", "push", "qas", None, None, [], False, None, "run"),
    ("push-qas-guide", "push", "qas", None, None, GUIDE, False, None, "lane"),
    ("push-qas-lane", "push", "qas", None, None, LANE_PATHS, False, None, "lane"),
    ("push-qas-lane-marker", "push", "qas", None, None, LANE_PATHS, True, None, "run+ok"),
    ("push-qas-lane-and-code", "push", "qas", None, None, [*LANE_PATHS, *CODE], False, None, "run"),
    ("push-qas-not-lane", "push", "qas", None, None, [*LANE_PATHS, *NOT_LANE], False, None, "run"),
    ("push-main-lane", "push", "main", None, None, LANE_PATHS, False, None, "run"),
    ("push-main-lane-marker", "push", "main", None, None, LANE_PATHS, True, None, "run+ok"),
    ("push-other-lane", "push", "feature/x", None, None, LANE_PATHS, False, None, "run"),
    ("push-no-ref-lane", "push", None, None, None, LANE_PATHS, False, None, "run"),
    ("dispatch-lane", "workflow_dispatch", "qas", None, None, LANE_PATHS, False, None, "run"),
    ("schedule-lane", "schedule", "main", None, None, LANE_PATHS, False, None, "run"),
    ("unknown-event-lane", "issue_comment", "qas", None, None, LANE_PATHS, False, None, "run"),
    ("empty-event-lane", "", None, None, None, LANE_PATHS, False, None, "run"),
    ("switch-true-pr-lane", EV, "qas", "claude/t", REPO_ID, LANE_PATHS, False, "true", "run"),
    ("switch-yes-push-lane", "push", "qas", None, None, LANE_PATHS, False, "yes", "run"),
    ("switch-false-lane", EV, "qas", "claude/t", REPO_ID, LANE_PATHS, False, "false", "lane"),
    ("switch-empty-lane", "push", "qas", None, None, LANE_PATHS, False, "", "lane"),
    ("push-main", "push", "main", None, None, CODE, False, None, "run"),
    ("push-main-marker", "push", "main", None, None, CODE, True, None, "run+ok"),
    ("push-main-docs", "push", "main", None, None, DOCS, False, None, "run"),
    ("push-other", "push", "feature/x", None, None, DOCS, False, None, "run"),
    ("push-no-ref", "push", None, None, None, DOCS, False, None, "run"),
    ("dispatch-code", "workflow_dispatch", "qas", None, None, CODE, False, None, "run"),
    ("dispatch-marker-given", "workflow_dispatch", "qas", None, None, DOCS, True, None, "run"),
    ("schedule", "schedule", "main", None, None, DOCS, False, None, "run"),
    ("schedule-marker-given", "schedule", "main", None, None, CODE, True, None, "run"),
    ("unknown-event", "issue_comment", "qas", None, None, DOCS, False, None, "run"),
    ("unknown-event-marker", "pull_request_target", "qas", None, None, DOCS, True, None, "run"),
    ("empty-event", "", None, None, None, DOCS, True, None, "run"),
    ("switch-true-pr-docs", EV, "qas", "claude/t", REPO_ID, DOCS, True, "true", "run"),
    ("switch-TRUE-pr", EV, "qas", "claude/t", REPO_ID, DOCS, True, "TRUE", "run"),
    ("switch-1-pr", EV, "qas", "claude/t", REPO_ID, CODE, True, "1", "run"),
    ("switch-yes-push", "push", "qas", None, None, DOCS, True, "yes", "run"),
    ("switch-true-pr-main", EV, "main", "qas", REPO_ID, CODE, True, "true", "run"),
    ("switch-true-push-main", "push", "main", None, None, CODE, True, "true", "run"),
    ("switch-false-normal", EV, "qas", "claude/t", REPO_ID, DOCS, False, "false", "docs"),
    ("switch-FALSE-normal", EV, "qas", "claude/t", REPO_ID, DOCS, True, "FALSE", "docs"),
    ("switch-padded-false-normal", EV, "qas", "claude/t", REPO_ID, CODE, True, " false ", "run+ok"),
    ("switch-empty-normal", "push", "qas", None, None, DOCS, False, "", "docs"),
]


def check_selection(sel: Any, kind: str) -> None:
    flags = {
        "documents_only": sel.documents_only,
        "documents": sel.documents,
        "refused": sel.refused,
        "run": sel.run,
    }
    assert all(isinstance(v, bool) for v in (*flags.values(), sel.marker_ok))
    assert sum(flags.values()) == 1, f"exactly one outcome must be true, got {flags}"
    want = {
        "docs": "documents_only",
        "lane": "documents",
        "refused": "refused",
        "run": "run",
        "run+ok": "run",
    }[kind]
    assert flags[want], f"expected {want}, got {flags}"
    assert sel.marker_ok is (kind == "run+ok")
    assert isinstance(sel.reason, str)
    if kind == "lane":
        assert LANE_REASON in sel.reason
    if kind == "docs":
        assert "documents only" in sel.reason


@pytest.mark.parametrize(
    ("name", "base", "head", "head_repo", "files", "marker_ok", "switch", "kind"),
    [pytest.param(*case[1:], id=case[0]) for case in SELECT_CASES],
)
def test_select(
    ci: Any,
    name: str,
    base: str | None,
    head: str | None,
    head_repo: int | None,
    files: Any,
    marker_ok: bool,
    switch: str | None,
    kind: str,
) -> None:
    """The plan's rules for each event, with doubt (no files, no head, unknown event) running."""
    sel = ci.select(make_event(ci, name, base, head, head_repo), files, marker_ok, switch)
    check_selection(sel, kind)


@pytest.mark.parametrize("base", [None, ""])
@pytest.mark.parametrize("files", [DOCS, None, CODE])
def test_pull_request_without_a_base_never_runs_nothing(
    ci: Any, base: str | None, files: Any
) -> None:
    """Negative: a pull request whose base is missing is never confirmed as documents only
    (the cautious reading: it could be `main`), and a missing base is not a marker either."""
    sel = ci.select(make_event(ci, EV, base), files, False, None)
    assert not sel.documents_only
    assert not sel.documents
    assert sel.run or sel.refused
    assert sel.marker_ok is False


_EVENTS = [
    ("pull_request", "qas", "claude/t", REPO_ID),
    ("pull_request", "dev", "claude/t", REPO_ID),
    ("pull_request", "", "claude/t", REPO_ID),
    ("pull_request", None, None, None),
    ("pull_request", "main", "qas", REPO_ID),
    ("pull_request", "main", "claude/t", REPO_ID),
    ("pull_request", "main", "qas", FORK_ID),
    ("pull_request", "main", None, None),
    ("push", "qas", None, None),
    ("push", "main", None, None),
    ("push", "feature/x", None, None),
    ("push", None, None, None),
    ("workflow_dispatch", "qas", None, None),
    ("schedule", "main", None, None),
    ("something_new", "qas", None, None),
    ("", None, None, None),
]
_FILES = [
    None,
    [],
    CODE,
    DOCS,
    GUIDE,
    REN,
    [*DOCS, *CODE],
    ["README.MD"],
    LANE_PATHS,
    [*LANE_PATHS, *CODE],
    [*LANE_PATHS, "docs/en/specification/device-template.yaml"],
]


@pytest.mark.parametrize(
    ("event", "files", "marker_ok", "switch"),
    list(itertools.product(_EVENTS, _FILES, [False, True], [None, "", "false", "true", "x"])),
)
def test_selection_invariant(
    ci: Any, event: tuple[Any, ...], files: Any, marker_ok: bool, switch: str | None
) -> None:
    """In every case exactly one of documents_only, documents, refused, run is true, and marker_ok
    is true only with run — never a confirmation beside a refusal, a documents-only skip or the
    lane; and the lane and "documents only" belong to a pull request into qas and a push to qas
    alone, never with the switch on, never beside a path outside their lists."""
    name, base, head, head_repo = event
    sel = ci.select(make_event(ci, name, base, head, head_repo), files, marker_ok, switch)
    assert [sel.documents_only, sel.documents, sel.refused, sel.run].count(True) == 1
    if sel.marker_ok:
        assert sel.run
        assert marker_ok
    if ci.switch_on(switch):
        assert sel.run
        assert not sel.marker_ok
    if name == "pull_request" and base == "main" and (head != "qas" or head_repo != REPO_ID):
        assert not sel.run or ci.switch_on(switch)
    if files is None or files == [] or "README.MD" in (files or []):
        assert not sel.documents_only
        assert not sel.documents
    if sel.documents or sel.documents_only:
        assert base == "qas"
        assert name in ("pull_request", "push")
        assert not sel.marker_ok
        assert files
        assert not any(path in CODE or path.endswith(".yaml") for path in files)
    if sel.documents:
        assert ci.lane_only(files) is True
        assert LANE_REASON in sel.reason
    if sel.documents_only:
        assert ci.documents_only(files) is True


# --- pick_marker ---------------------------------------------------------------------------


def test_pick_marker_takes_a_good_marker(ci: Any) -> None:
    """Positive: this repository's, this workflow's, unexpired marker for the tree is picked."""
    got = pick(ci)
    assert got is not None
    assert got.artifact_id == ART_ID
    assert got.run_id == RUN_ID
    assert got.created_at == CREATED
    assert got.run_attempt == 1


def test_pick_marker_returns_the_runs_current_attempt(ci: Any) -> None:
    """Positive: the candidate carries the run's current attempt, read with the run."""
    got = pick(ci, runs={RUN_ID: good_run(attempt=3)})
    assert got is not None
    assert got.run_attempt == 3


BAD_ENTRIES = [
    pytest.param(entry_set("name", "full-set-" + OTHER_TREE), id="name-other-tree"),
    pytest.param(entry_set("name", "marker-" + TREE), id="name-other-prefix"),
    pytest.param(entry_set("name", ""), id="name-empty"),
    pytest.param(entry_set("name", None), id="name-null"),
    pytest.param(entry_set("name"), id="name-missing"),
    pytest.param(entry_set("expired", True), id="expired"),
    pytest.param(entry_set("expired"), id="expired-missing"),
    pytest.param(entry_set("expired", None), id="expired-null"),
    pytest.param(entry_set("expired", "false"), id="expired-text"),
    pytest.param(entry_set("expired", 0), id="expired-zero"),
    pytest.param(entry_set("created_at", ts(NOW + dt.timedelta(minutes=1))), id="created-future"),
    pytest.param(entry_set("created_at"), id="created-missing"),
    pytest.param(entry_set("created_at", None), id="created-null"),
    pytest.param(entry_set("created_at", 1700000000), id="created-number"),
    pytest.param(entry_set("created_at", "yesterday"), id="created-text"),
    pytest.param(entry_set("created_at", "2026-12-20"), id="created-date-only"),
    pytest.param(entry_set("created_at", "2026-12-20T10:00:00"), id="created-naive"),
    pytest.param(entry_set("created_at", "2026-12-20T10:00:00+00:00"), id="created-offset-form"),
    pytest.param(entry_set("created_at", "2026-12-20 10:00:00Z"), id="created-space"),
    pytest.param(entry_set("created_at", ["2026-12-20T10:00:00Z"]), id="created-list"),
    pytest.param(entry_set("id"), id="id-missing"),
    pytest.param(entry_set("id", "55"), id="id-text"),
    pytest.param(entry_set("id", True), id="id-bool"),
    pytest.param(entry_set("id", None), id="id-null"),
    pytest.param(entry_set("workflow_run"), id="no-workflow-run"),
    pytest.param(entry_set("workflow_run", None), id="workflow-run-null"),
    pytest.param(entry_set("workflow_run", []), id="workflow-run-list"),
    pytest.param(entry_set("workflow_run", "x"), id="workflow-run-text"),
    pytest.param(wrun_set("id"), id="workflow-run-id-missing"),
    pytest.param(wrun_set("id", str(RUN_ID)), id="workflow-run-id-text"),
    pytest.param(wrun_set("id", None), id="workflow-run-id-null"),
    pytest.param(wrun_set("repository_id", FORK_ID), id="other-repository"),
    pytest.param(wrun_set("repository_id"), id="repository-missing"),
    pytest.param(wrun_set("repository_id", str(REPO_ID)), id="repository-text"),
    pytest.param(wrun_set("repository_id", True), id="repository-bool"),
    pytest.param(wrun_set("head_repository_id", FORK_ID), id="fork-head"),
    pytest.param(wrun_set("head_repository_id"), id="head-repository-missing"),
    pytest.param(wrun_set("head_repository_id", None), id="head-repository-null"),
    pytest.param(wrun_set("head_repository_id", str(REPO_ID)), id="head-repository-text"),
    pytest.param(lambda entry, run, runs: runs.clear(), id="run-not-found"),
    pytest.param(
        lambda entry, run, runs: runs.update({RUN_ID + 1: runs.pop(RUN_ID)}), id="run-other-id"
    ),
    pytest.param(lambda entry, run, runs: runs.update({RUN_ID: None}), id="run-null"),
    pytest.param(lambda entry, run, runs: runs.update({RUN_ID: [run]}), id="run-list"),
    pytest.param(lambda entry, run, runs: runs.update({RUN_ID: "x"}), id="run-text"),
    pytest.param(run_set("id", RUN_ID + 1), id="run-document-of-another-run"),
    pytest.param(run_set("id"), id="run-id-missing"),
    pytest.param(run_set("path", ".github/workflows/validate.yml"), id="another-workflow"),
    pytest.param(run_set("path", "./" + WORKFLOW), id="path-dot-slash"),
    pytest.param(run_set("path", WORKFLOW + "@refs/heads/main"), id="path-with-ref"),
    pytest.param(run_set("path", WORKFLOW.upper()), id="path-upper"),
    pytest.param(run_set("path"), id="path-missing"),
    pytest.param(run_set("path", None), id="path-null"),
    pytest.param(run_set("run_attempt", 0), id="attempt-zero"),
    pytest.param(run_set("run_attempt", -1), id="attempt-negative"),
    pytest.param(run_set("run_attempt", "1"), id="attempt-text"),
    pytest.param(run_set("run_attempt", True), id="attempt-bool"),
    pytest.param(run_set("run_attempt", 1.0), id="attempt-float"),
    pytest.param(run_set("run_attempt", None), id="attempt-null"),
    pytest.param(run_set("run_attempt"), id="attempt-missing"),
]


@pytest.mark.parametrize("mutate", BAD_ENTRIES)
def test_pick_marker_refuses_a_bad_entry(ci: Any, mutate: Callable[..., None]) -> None:
    """Negative: an entry failing any one check gives no candidate, so no marker (the full set)."""
    entry = good_entry()
    run = good_run()
    runs: dict[Any, Any] = {RUN_ID: run}
    mutate(entry, run, runs)
    assert pick(ci, [entry], runs) is None


@pytest.mark.parametrize(
    "artifacts",
    [
        None,
        [],
        "artifacts",
        5,
        {},
        {"artifacts": None},
        {"artifacts": {}},
        {"artifacts": "x"},
        {"artifacts": 3},
        {"artifacts": []},
        {"artifacts": [None, 5, "x", []]},
    ],
    ids=lambda a: repr(a)[:40],
)
def test_pick_marker_refuses_a_lookup_it_cannot_read(ci: Any, artifacts: Any) -> None:
    """Negative: a missing, empty or malformed lookup answer (API error, rate limit) gives none."""
    assert pick(ci, artifacts=artifacts) is None


@pytest.mark.parametrize("runs", [None, [], "x", 5, {}])
def test_pick_marker_refuses_runs_it_cannot_read(ci: Any, runs: Any) -> None:
    """Negative: no runs, or runs of the wrong type, give no candidate and no exception."""
    assert pick(ci, runs=runs) is None


def test_pick_marker_ignores_markers_of_other_trees(ci: Any) -> None:
    """Negative: a good marker of another tree is not this tree's."""
    other = good_entry(tree=OTHER_TREE)
    assert pick(ci, [other]) is None
    got = pick(ci, [other, good_entry(art_id=ART_ID + 1)])
    assert got is not None
    assert got.artifact_id == ART_ID + 1


def test_pick_marker_skips_a_bad_entry_and_takes_the_good_one(ci: Any) -> None:
    """Negative: one bad entry (and junk) beside a good one → only the good one."""
    bad = good_entry(art_id=ART_ID + 1, created=CREATED + dt.timedelta(minutes=5))
    bad["expired"] = True
    got = pick(ci, [None, "x", bad, good_entry()])
    assert got is not None
    assert got.artifact_id == ART_ID


def test_pick_marker_takes_the_newest_by_created_at(ci: Any) -> None:
    """Of two passing markers for one tree, the newer by created_at, wherever it stands."""
    older = good_entry(art_id=10, created=CREATED - dt.timedelta(hours=3))
    newer = good_entry(art_id=11, created=CREATED)
    for order in ([older, newer], [newer, older]):
        got = pick(ci, order)
        assert got is not None
        assert got.artifact_id == 11
        assert got.created_at == CREATED


def test_pick_marker_equal_times_take_the_larger_id(ci: Any) -> None:
    """Equal created_at: the larger artifact id."""
    for order in (
        [good_entry(art_id=3), good_entry(art_id=9)],
        [good_entry(art_id=9), good_entry(art_id=3)],
    ):
        got = pick(ci, order)
        assert got is not None
        assert got.artifact_id == 9


def test_pick_marker_a_newer_failing_one_gives_way_to_an_older_passing_one(ci: Any) -> None:
    """A newer artifact whose run fails the checks is skipped; the older passing one is taken."""
    newer = good_entry(art_id=11, created=CREATED)
    newer["workflow_run"]["id"] = RUN_ID + 1
    older = good_entry(art_id=10, created=CREATED - dt.timedelta(hours=3))
    runs = {RUN_ID: good_run(), RUN_ID + 1: {**good_run(run_id=RUN_ID + 1), "path": "other.yml"}}
    got = pick(ci, [newer, older], runs)
    assert got is not None
    assert got.artifact_id == 10


def test_pick_marker_naive_now_is_a_programming_error(ci: Any) -> None:
    """The one exception a pure function raises: a naive `now`."""
    with pytest.raises(ValueError):  # noqa: PT011 - the contract names the type only
        pick(ci, now=dt.datetime(2026, 12, 20, 12, 0, 0))


# --- accept_marker -------------------------------------------------------------------------


def test_accept_marker_takes_a_good_marker(ci: Any) -> None:
    """Positive: the marker of this tree and run, young enough, its digests the fingerprints."""
    got = accept(ci, good_marker())
    assert got is not None
    assert got.run_id == RUN_ID
    assert got.evidence_date == EVIDENCE
    assert got.digests == DIGESTS
    assert got.packages == {
        group: {norm_name(n): v for n, _, v in (line.partition("==") for line in LISTS[group])}
        for group in GROUP_NAMES
    }


def test_accept_marker_boundaries_that_pass(ci: Any) -> None:
    """Positive: evidence just under 7 days old, or exactly the artifact's creation, passes."""
    young_enough = NOW - dt.timedelta(days=7) + dt.timedelta(seconds=1)
    assert accept(ci, good_marker(evidence=young_enough)) is not None
    assert accept(ci, good_marker(evidence=CREATED)) is not None


def mark_set(key: str, value: Any = MISSING) -> Callable[[dict[str, Any]], None]:
    return lambda marker: set_key(marker, key, value)


def group_set(group: str, key: str, value: Any = MISSING) -> Callable[[dict[str, Any]], None]:
    return lambda marker: set_key(marker["groups"][group], key, value)


def swap_digests(marker: dict[str, Any]) -> None:
    ha, minimum = marker["groups"]["ha"], marker["groups"]["ha-minimum"]
    ha["digest"], minimum["digest"] = minimum["digest"], ha["digest"]


def drop_group(name: str) -> Callable[[dict[str, Any]], None]:
    return lambda marker: marker["groups"].pop(name)


def add_group(marker: dict[str, Any]) -> None:
    marker["groups"]["third"] = dict(marker["groups"]["ha"])


def at(offset: dt.timedelta) -> str:
    return ts(NOW + offset)


BAD_MARKERS = [
    pytest.param(mark_set("version", 2), id="version-2"),
    pytest.param(mark_set("version", "1"), id="version-text"),
    pytest.param(mark_set("version", True), id="version-bool"),
    pytest.param(mark_set("version"), id="version-missing"),
    pytest.param(mark_set("tree", OTHER_TREE), id="tree-other"),
    pytest.param(mark_set("tree"), id="tree-missing"),
    pytest.param(mark_set("tree", None), id="tree-null"),
    pytest.param(mark_set("tree", 5), id="tree-number"),
    pytest.param(mark_set("run_id", RUN_ID + 1), id="run-other"),
    pytest.param(mark_set("run_id", str(RUN_ID)), id="run-text"),
    pytest.param(mark_set("run_id", None), id="run-null"),
    pytest.param(mark_set("run_id"), id="run-missing"),
    pytest.param(mark_set("run_attempt", 2), id="attempt-other"),
    pytest.param(mark_set("run_attempt", "1"), id="attempt-text"),
    pytest.param(mark_set("run_attempt", True), id="attempt-bool"),
    pytest.param(mark_set("run_attempt"), id="attempt-missing"),
    pytest.param(mark_set("evidence_date"), id="evidence-missing"),
    pytest.param(mark_set("evidence_date", None), id="evidence-null"),
    pytest.param(mark_set("evidence_date", 1766232000), id="evidence-number"),
    pytest.param(mark_set("evidence_date", [ts(EVIDENCE)]), id="evidence-list"),
    pytest.param(mark_set("evidence_date", {}), id="evidence-object"),
    pytest.param(mark_set("evidence_date", "not a date"), id="evidence-text"),
    pytest.param(mark_set("evidence_date", ""), id="evidence-empty"),
    pytest.param(mark_set("evidence_date", "2026-12-20"), id="evidence-date-only"),
    pytest.param(mark_set("evidence_date", "2026-12-20T10:00:00"), id="evidence-naive"),
    pytest.param(mark_set("evidence_date", "2026-12-20T10:00:00+00:00"), id="evidence-offset-form"),
    pytest.param(mark_set("evidence_date", at(dt.timedelta(hours=1))), id="evidence-future"),
    pytest.param(
        mark_set("evidence_date", at(-dt.timedelta(days=7))), id="evidence-exactly-7-days"
    ),
    pytest.param(mark_set("evidence_date", at(-dt.timedelta(days=8))), id="evidence-8-days"),
    pytest.param(mark_set("evidence_date", at(-dt.timedelta(days=30))), id="evidence-30-days"),
    pytest.param(
        mark_set("evidence_date", ts(CREATED + dt.timedelta(minutes=1))),
        id="evidence-after-created",
    ),
    pytest.param(mark_set("groups"), id="groups-missing"),
    pytest.param(mark_set("groups", None), id="groups-null"),
    pytest.param(mark_set("groups", []), id="groups-list"),
    pytest.param(mark_set("groups", {}), id="groups-empty"),
    pytest.param(drop_group("ha"), id="no-ha-group"),
    pytest.param(drop_group("ha-minimum"), id="no-minimum-group"),
    pytest.param(add_group, id="third-group"),
    pytest.param(mark_set("groups", {"ha": None, "ha-minimum": None}), id="groups-null-values"),
    pytest.param(mark_set("groups", {"ha": [], "ha-minimum": []}), id="groups-list-values"),
    pytest.param(group_set("ha", "digest"), id="ha-digest-missing"),
    pytest.param(group_set("ha-minimum", "digest"), id="minimum-digest-missing"),
    pytest.param(group_set("ha", "digest", 5), id="digest-number"),
    pytest.param(group_set("ha", "digest", [DIGESTS["ha"]]), id="digest-list"),
    pytest.param(group_set("ha", "digest", None), id="digest-null"),
    pytest.param(group_set("ha", "digest", ""), id="digest-empty"),
    pytest.param(group_set("ha", "digest", DIGESTS["ha"][:63]), id="digest-63"),
    pytest.param(group_set("ha", "digest", DIGESTS["ha"] + "0"), id="digest-65"),
    pytest.param(group_set("ha", "digest", DIGESTS["ha"].upper()), id="digest-upper-case"),
    pytest.param(group_set("ha", "digest", "g" * 64), id="digest-not-hex"),
    pytest.param(group_set("ha", "digest", " " + DIGESTS["ha"]), id="digest-padded"),
    pytest.param(group_set("ha", "digest", "0" * 64), id="digest-not-the-fingerprint"),
    pytest.param(swap_digests, id="digests-swapped"),
    pytest.param(group_set("ha", "packages"), id="packages-missing"),
    pytest.param(group_set("ha", "packages", None), id="packages-null"),
    pytest.param(group_set("ha", "packages", "alpha==1.0"), id="packages-text"),
    pytest.param(group_set("ha", "packages", {"alpha": "1.0"}), id="packages-object"),
    pytest.param(group_set("ha", "packages", []), id="packages-empty"),
    pytest.param(group_set("ha", "packages", [5]), id="packages-number-entry"),
    pytest.param(group_set("ha", "packages", [None]), id="packages-null-entry"),
    pytest.param(group_set("ha", "packages", ["alpha"]), id="packages-no-version"),
    pytest.param(group_set("ha", "packages", ["alpha>=1.0"]), id="packages-range"),
    pytest.param(group_set("ha", "packages", ["-e ."]), id="packages-editable"),
    pytest.param(
        group_set("ha", "packages", ["alpha @ https://example.invalid/a.whl"]), id="packages-url"
    ),
    pytest.param(
        group_set("ha", "packages", [*LISTS["ha"], "alpha==2.0"]), id="packages-name-twice"
    ),
    pytest.param(
        group_set("ha", "packages", [*LISTS["ha"][:-1], "gamma-delta==9.9"]),
        id="packages-another-list-than-the-digest",
    ),
    pytest.param(
        group_set("ha", "packages", [*LISTS["ha"], "not a line"]), id="packages-one-bad-line"
    ),
]


@pytest.mark.parametrize("mutate", BAD_MARKERS)
def test_accept_marker_refuses_a_bad_marker(ci: Any, mutate: Callable[..., None]) -> None:
    """Negative: each wrong, missing or mixed-up field gives no marker (the full set)."""
    marker = good_marker()
    mutate(marker)
    assert accept(ci, marker) is None


@pytest.mark.parametrize("marker", [None, [], "x", 5, True, [good_marker()]], ids=repr)
def test_accept_marker_refuses_what_is_not_an_object(ci: Any, marker: Any) -> None:
    """Negative: a marker that is not a JSON object (a failed or empty download) gives none."""
    assert accept(ci, marker) is None


def test_accept_marker_without_a_candidate(ci: Any) -> None:
    """Negative: no candidate (nothing picked) accepts nothing, whatever the content."""
    assert accept(ci, good_marker(), cand=None) is None


def test_accept_marker_candidate_of_another_attempt(ci: Any) -> None:
    """Negative: a marker of attempt 1 where the run's current attempt is 2 (a later re-run that
    failed or wrote none) is refused."""
    assert accept(ci, good_marker(), cand=candidate(ci, attempt=2)) is None
    assert accept(ci, good_marker(run_attempt=2), cand=candidate(ci, attempt=2)) is not None


def test_accept_marker_candidate_created_before_the_evidence(ci: Any) -> None:
    """Negative: an artifact created before its own evidence date contradicts itself."""
    early = candidate(ci, created=EVIDENCE - dt.timedelta(minutes=1))
    assert accept(ci, good_marker(), cand=early) is None


def test_accept_marker_second_of_a_chain_is_refused_by_the_first_evidence(ci: Any) -> None:
    """The second marker's age is its evidence date's: created a minute ago, tested 8 days ago →
    refused; the same marker with evidence 6 days old passes."""
    created = NOW - dt.timedelta(minutes=1)
    old = good_marker(created=created, evidence=NOW - dt.timedelta(days=8))
    assert accept(ci, old, cand=candidate(ci, created=created)) is None
    fresh = good_marker(created=created, evidence=NOW - dt.timedelta(days=6))
    assert accept(ci, fresh, cand=candidate(ci, created=created)) is not None


def test_accept_marker_naive_now_is_a_programming_error(ci: Any) -> None:
    """The one exception a pure function raises: a naive `now`."""
    with pytest.raises(ValueError):  # noqa: PT011 - the contract names the type only
        accept(ci, good_marker(), now=dt.datetime(2026, 12, 20, 12, 0, 0))


def test_a_newer_marker_with_bad_content_is_not_replaced_by_the_older(ci: Any) -> None:
    """Negative: pick takes the newer artifact; its content failing, no marker — never the older
    (less confirmed, never less tested)."""
    older = good_entry(art_id=10, created=CREATED - dt.timedelta(hours=3))
    newer = good_entry(art_id=11, created=CREATED)
    picked = pick(ci, [older, newer])
    assert picked is not None
    assert picked.artifact_id == 11
    bad = good_marker()
    swap_digests(bad)
    assert ci.accept_marker(picked, bad, TREE, NOW) is None


# --- evidence_date -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("page_confirmed", "accepted", "want"),
    [
        (False, None, NOW),
        (False, EVIDENCE, NOW),
        (True, EVIDENCE, EVIDENCE),
    ],
    ids=["every-job-tested", "tested-ignores-an-accepted-date", "page-confirmed"],
)
def test_evidence_date(
    ci: Any, page_confirmed: bool, accepted: dt.datetime | None, want: dt.datetime
) -> None:
    """Every job tested → the run's date; the page's jobs confirmed → the accepted marker's, so a
    chain of confirmations never renews the 7 days."""
    assert ci.evidence_date(NOW, page_confirmed, accepted) == want


def test_evidence_date_confirmed_without_a_marker_writes_none(ci: Any) -> None:
    """Negative: confirmed with no accepted marker → no date, so no marker is written."""
    assert ci.evidence_date(NOW, True, None) is None


def test_a_chain_of_two_markers_ends_7_days_after_the_first_test(ci: Any) -> None:
    """The second marker carries the first one's evidence date: refused 7 days after it."""
    first_test = NOW
    second = ci.evidence_date(first_test + dt.timedelta(days=5), True, first_test)
    assert second == first_test
    later = first_test + dt.timedelta(days=7, minutes=1)
    created = later - dt.timedelta(minutes=1)
    marker = good_marker(created=created, evidence=second)
    assert accept(ci, marker, cand=candidate(ci, created=created), now=later) is None


# --- packages, fingerprint, encode ---------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "want"),
    [
        ("alpha==1.0\n", {"alpha": "1.0"}),
        ("alpha==1.0", {"alpha": "1.0"}),
        ("alpha==1.0\r\nbeta==2\r\n", {"alpha": "1.0", "beta": "2"}),
        ("  alpha==1.0  \n", {"alpha": "1.0"}),
        ("# a comment\n\nalpha==1.0\n   \n# another\n", {"alpha": "1.0"}),
        ("Foo_Bar==1.0\n", {"foo-bar": "1.0"}),
        ("foo.bar==1.0\n", {"foo-bar": "1.0"}),
        ("Foo__Bar..baz--qux==1\n", {"foo-bar-baz-qux": "1"}),
        ("alpha==1.0\npip==25.0\n", {"alpha": "1.0"}),
        ("PIP==25.0\nalpha==1.0\n", {"alpha": "1.0"}),
        ("alpha==1.0\nalpha==1.0\n", {"alpha": "1.0"}),
        ("Foo_Bar==1\nfoo-bar==1\n", {"foo-bar": "1"}),
        (
            "alpha==1.0+cpu\nbeta==1!2.0\ngamma==2.0.post1\ndelta==1.0rc1\n",
            {"alpha": "1.0+cpu", "beta": "1!2.0", "gamma": "2.0.post1", "delta": "1.0rc1"},
        ),
    ],
    ids=repr,
)
def test_packages_parses_a_listing(ci: Any, text: str, want: dict[str, str]) -> None:
    """Positive: lines stripped, blanks and comments skipped, names normalised, pip dropped."""
    assert ci.packages(text) == want


@pytest.mark.parametrize(
    "text",
    [
        None,
        "",
        "   \n\n",
        "# only a comment\n",
        "pip==25.0\n",
        "-e .\n",
        "-e git+https://example.invalid/x.git#egg=x\n",
        "alpha @ https://example.invalid/a.whl\n",
        "alpha>=1\n",
        "alpha~=1.0\n",
        "alpha===1.0\n",
        "alpha==\n",
        "==1.0\n",
        "alpha\n",
        "alpha == 1.0\n",
        "alpha[extra]==1.0\n",
        "alpha==1.0 ; python_version < '3.13'\n",
        "_alpha==1.0\n",
        "älpha==1.0\n",
        "alpha==1.\ufffd\n",
        "alpha==1.0\x00\n",
        "alpha==1.0\nnot a package line\n",
        "alpha==1.0\n-e .\n",
        "alpha==1.0\nalpha==2.0\n",
        "Foo_Bar==1\nfoo-bar==2\n",
        "foo.bar==1\nFoo-Bar==2\n",
        b"alpha==1.0\n",
        5,
        ["alpha==1.0"],
    ],
    ids=repr,
)
def test_packages_refuses_what_it_cannot_read(ci: Any, text: Any) -> None:
    """Negative: nothing left, any other line, or one name at two versions → None."""
    assert ci.packages(text) is None
    assert ci.fingerprint(text) is None


def test_fingerprint_is_the_sha256_of_the_sorted_lines(ci: Any) -> None:
    """Positive: the fingerprint equals the independently computed digest, 64 lower-case hex."""
    got = ci.fingerprint(listing(LISTS["ha"]))
    assert got == DIGESTS["ha"]
    assert re.fullmatch(r"[0-9a-f]{64}", got)


def test_fingerprint_does_not_depend_on_form(ci: Any) -> None:
    """Positive: order, blank lines, comments, a pip line, and name spelling do not change it."""
    plain = ci.fingerprint("alpha==1.0\nfoo-bar==2\n")
    assert plain is not None
    for variant in (
        "foo-bar==2\nalpha==1.0\n",
        "\n# note\nalpha==1.0\n\nfoo-bar==2\n\n",
        "alpha==1.0\nfoo-bar==2\npip==25.1\n",
        "pip==25.1\nAlpha==1.0\nFoo_Bar==2\n",
        "alpha==1.0\nfoo.bar==2\n",
        "alpha==1.0\r\nfoo-bar==2\r\n",
    ):
        assert ci.fingerprint(variant) == plain, variant


def test_fingerprint_changes_with_the_packages(ci: Any) -> None:
    """A changed version, an added or a removed package changes the digest."""
    base = ci.fingerprint("alpha==1.0\nbeta==2\n")
    assert ci.fingerprint("alpha==1.1\nbeta==2\n") != base
    assert ci.fingerprint("alpha==1.0\nbeta==2\ngamma==1\n") != base
    assert ci.fingerprint("alpha==1.0\n") != base
    assert ci.fingerprint("alpha==1.0\ngamma==2\n") != base


def test_encode_is_one_sorted_line(ci: Any) -> None:
    """The list on one line: sorted name==version, one space between; empty is empty."""
    assert ci.encode({"b": "2", "a": "1", "c-d": "3.0+x"}) == "a==1 b==2 c-d==3.0+x"
    assert ci.encode({}) == ""
    assert ci.packages(ci.encode({"b": "2", "a": "1"}).replace(" ", "\n")) == {"a": "1", "b": "2"}


# --- same, confirmed_ok --------------------------------------------------------------------

D1 = DIGESTS["ha"]
D2 = DIGESTS["ha-minimum"]


def test_same_only_where_marker_ok_and_the_digests_are_equal(ci: Any) -> None:
    """Positive: marker_ok and two equal valid digests → true."""
    assert ci.same(True, D1, D1) is True


@pytest.mark.parametrize(
    ("marker_ok", "marker_digest", "digest"),
    [
        (False, D1, D1),
        (False, None, None),
        (True, None, D1),
        (True, D1, None),
        (True, None, None),
        (True, "", D1),
        (True, D1, ""),
        (True, "", ""),
        (True, D1, D2),
        (True, D2, D1),
        (True, D1.upper(), D1.upper()),
        (True, D1[:63], D1[:63]),
        (True, "g" * 64, "g" * 64),
        (True, " " + D1, " " + D1),
        (True, D1, D1.upper()),
        (True, 5, 5),
        (True, [D1], [D1]),
    ],
    ids=lambda v: repr(v)[:20],
)
def test_same_is_false_on_any_doubt(
    ci: Any, marker_ok: bool, marker_digest: Any, digest: Any
) -> None:
    """Negative: no marker, a missing, empty, invalid or different digest → false, so it tests."""
    assert ci.same(marker_ok, marker_digest, digest) is False


def test_marker_digests_swapped_between_versions_are_not_the_same(ci: Any) -> None:
    """Negative: each version's jobs compare their own digest; swapped, neither matches."""
    assert ci.same(True, D2, ci.fingerprint(listing(LISTS["ha"]))) is False
    assert ci.same(True, D1, ci.fingerprint(listing(LISTS["ha-minimum"]))) is False


def confirmed_ok(
    ci: Any,
    files: Any,
    *,
    group: str = "ha",
    marker_ok: bool = True,
    run: Any = RUN_ID,
    digest: Any = D1,
) -> Any:
    return ci.confirmed_ok(group, marker_ok, run, digest, files)


def test_confirmed_ok_where_every_parts_file_names_the_marker(ci: Any) -> None:
    """Positive: marker_ok and every part's good file naming the accepted run and digest → true."""
    assert len(confirmed_files("ha")) == len(PART_NAMES)
    assert confirmed_ok(ci, confirmed_files("ha")) is True
    got = ci.confirmed_ok("ha-minimum", True, RUN_ID, D2, confirmed_files("ha-minimum"))
    assert got is True


def test_confirmed_ok_without_marker_ok(ci: Any) -> None:
    """Negative: every part's good file does not confirm where no marker was accepted."""
    assert confirmed_ok(ci, confirmed_files("ha"), marker_ok=False) is False


@pytest.mark.parametrize("run", [None, RUN_ID + 1, str(RUN_ID), True, 0])
def test_confirmed_ok_with_another_accepted_run(ci: Any, run: Any) -> None:
    """Negative: files naming another run than the accepted one (or a bad run) → false."""
    assert confirmed_ok(ci, confirmed_files("ha"), run=run) is False


@pytest.mark.parametrize("digest", [None, "", D2, D1.upper(), D1[:63], 5])
def test_confirmed_ok_with_another_accepted_digest(ci: Any, digest: Any) -> None:
    """Negative: the files carry D1; another version's digest or a bad one accepted → false."""
    assert confirmed_ok(ci, confirmed_files("ha"), digest=digest) is False


def edit_file(file_part: str, /, **over: Any) -> Callable[[dict[str, Any]], None]:
    """Replace one confirmed file by one whose JSON fields (marker_run, digest, ...) differ."""

    def edit(files: dict[str, Any]) -> None:
        body = json.loads(confirmed_text("ha", file_part))
        body.update(over)
        files[f"confirmed.ha-{file_part}"] = json.dumps(body)

    return edit


def put_file(name: str, value: Any) -> Callable[[dict[str, Any]], None]:
    return lambda files: files.__setitem__(name, value)


BAD_CONFIRMED = [
    pytest.param(lambda f: f.pop(f"confirmed.ha-{FIRST}"), id="one-file-fewer"),
    pytest.param(lambda f: f.pop(f"confirmed.ha-{LAST}"), id="the-last-part-missing"),
    pytest.param(lambda f: f.pop("confirmed.ha-core"), id="the-core-missing"),
    pytest.param(lambda f: f.clear(), id="no-files"),
    pytest.param(put_file(f"confirmed.ha-{FIRST}", None), id="file-unreadable"),
    pytest.param(put_file(f"confirmed.ha-{FIRST}", ""), id="file-empty"),
    pytest.param(put_file(f"confirmed.ha-{FIRST}", "not json"), id="file-not-json"),
    pytest.param(put_file(f"confirmed.ha-{FIRST}", "[1, 2]"), id="file-a-list"),
    pytest.param(put_file(f"confirmed.ha-{FIRST}", '"text"'), id="file-a-string"),
    pytest.param(put_file(f"confirmed.ha-{FIRST}", "null"), id="file-null"),
    pytest.param(put_file(f"confirmed.ha-{FIRST}", "{"), id="file-cut"),
    pytest.param(edit_file(FIRST, marker_run=RUN_ID + 1), id="file-another-run"),
    pytest.param(edit_file(FIRST, marker_run=str(RUN_ID)), id="file-run-text"),
    pytest.param(edit_file(FIRST, marker_run=None), id="file-run-null"),
    pytest.param(edit_file(FIRST, marker_run=True), id="file-run-bool"),
    pytest.param(edit_file(FIRST, digest=D2), id="file-another-versions-digest"),
    pytest.param(edit_file(FIRST, digest="0" * 64), id="file-unknown-digest"),
    pytest.param(edit_file(FIRST, digest=D1.upper()), id="file-digest-upper-case"),
    pytest.param(edit_file(FIRST, group="ha-minimum"), id="file-another-group"),
    pytest.param(edit_file(FIRST, group=5), id="file-group-number"),
    pytest.param(edit_file(FIRST, part=LAST), id="file-another-part"),
    pytest.param(edit_file(FIRST, part=int(FIRST)), id="file-part-number"),
    pytest.param(
        lambda f: f.update({f"confirmed.ha-{FIRST}": json.dumps({"group": "ha", "part": FIRST})}),
        id="file-without-run-and-digest",
    ),
    pytest.param(edit_file(LAST, marker_run=RUN_ID + 1), id="the-last-part-another-run"),
    pytest.param(edit_file(LAST, digest=D2), id="the-last-part-another-digest"),
    pytest.param(
        put_file(f"confirmed.ha-{BEYOND}", confirmed_text("ha", BEYOND)),
        id="a-file-beyond-the-count",
    ),
    pytest.param(
        lambda f: (
            f.pop(f"confirmed.ha-{LAST}"),
            f.update({f"confirmed.ha-{BEYOND}": confirmed_text("ha", BEYOND)}),
        ),
        id="a-part-that-does-not-exist",
    ),
    pytest.param(put_file(record_name("ha", FIRST), record_text(FIRST)), id="a-record-beside"),
    pytest.param(
        lambda f: f.update({"confirmed.ha-minimum-core": confirmed_text("ha-minimum", "core")}),
        id="another-versions-file-beside",
    ),
    pytest.param(
        lambda f: f.update({"coverage.ha-core": "binary coverage data"}),
        id="a-coverage-file-beside",
    ),
]


@pytest.mark.parametrize("mutate", BAD_CONFIRMED)
def test_confirmed_ok_refuses_a_bad_file_set(ci: Any, mutate: Callable[..., Any]) -> None:
    """Negative: a file fewer (the last part's, or the core's), an empty or unreadable one,
    another run or digest, a mix-up of version or part, a part beyond the count, or an extra file
    (a record too) → false, so the per-version job fails rather than passes."""
    files = confirmed_files("ha")
    mutate(files)
    assert files != confirmed_files("ha")  # each altered set differs from the good one
    assert confirmed_ok(ci, files) is False


@pytest.mark.parametrize("group", ["", "x", "HA", "ha-min", None])
def test_confirmed_ok_with_an_unknown_group(ci: Any, group: Any) -> None:
    """Negative: a group that is not one of the two → false."""
    assert confirmed_ok(ci, confirmed_files("ha"), group=group) is False


def test_confirmed_ok_files_of_the_other_version(ci: Any) -> None:
    """Negative: the other version's good files do not confirm this version."""
    assert confirmed_ok(ci, confirmed_files("ha-minimum")) is False
    assert confirmed_ok(ci, confirmed_files("ha-minimum"), digest=D2) is False


# --- gate and verdict ----------------------------------------------------------------------


@pytest.mark.parametrize("which", OUTPUT_NAMES)
def test_gate_names_the_one_true_output(ci: Any, which: str) -> None:
    """Positive: a successful selection with exactly one true output of the four."""
    assert ci.gate("success", one_true(which)) == which


@pytest.mark.parametrize("selection", ["failure", "skipped", "cancelled", "", "Success", "SUCCESS"])
def test_gate_broken_where_the_selection_did_not_succeed(ci: Any, selection: str) -> None:
    """Negative: the selection job failed, was skipped or cancelled → broken, never a pass."""
    for which in OUTPUT_NAMES:
        assert ci.gate(selection, one_true(which)) == "broken"


def _flags(**true: str) -> dict[str, str]:
    return {name: true.get(name, "false") for name in OUTPUT_NAMES}


BROKEN_OUTPUTS = [
    # none true
    _flags(),
    # two true: each pair of the four
    *[
        {name: ("true" if name in pair else "false") for name in OUTPUT_NAMES}
        for pair in itertools.combinations(OUTPUT_NAMES, 2)
    ],
    # three and four true
    *[
        {name: ("true" if name in trio else "false") for name in OUTPUT_NAMES}
        for trio in itertools.combinations(OUTPUT_NAMES, 3)
    ],
    dict.fromkeys(OUTPUT_NAMES, "true"),
    # empty, other spellings of true
    dict.fromkeys(OUTPUT_NAMES, ""),
    _flags(documents_only="True"),
    _flags(documents="True"),
    _flags(documents="TRUE"),
    _flags(run="TRUE"),
    _flags(run="1"),
    _flags(documents="1"),
    _flags(documents=" true"),
    _flags(refused="yes"),
    # a missing output: each of the four, and the three the old selection had (no `documents`)
    *[{k: v for k, v in one_true("run").items() if k != name} for name in OUTPUT_NAMES],
    *[{k: v for k, v in one_true("documents").items() if k != name} for name in OUTPUT_NAMES],
    {"documents_only": "false", "refused": "false", "run": "true"},
    {"documents_only": "true", "refused": "false", "run": "false"},
    {"refused": "false", "run": "true"},
    {},
]


@pytest.mark.parametrize("outputs", BROKEN_OUTPUTS, ids=repr)
def test_gate_broken_where_the_outputs_are_not_exactly_one_true(
    ci: Any, outputs: dict[str, str]
) -> None:
    """Negative: none, two, three or four true, other spellings of true, or a missing output —
    the fourth, `documents`, included — → broken."""
    assert ci.gate("success", outputs) == "broken"


def test_verdict_passes(ci: Any) -> None:
    """Positive: documents only passes with no jobs; run passes where all five are success."""
    assert ci.verdict("success", one_true("documents_only"), {})[0] is True
    ok, message = ci.verdict(
        "success", one_true("run"), {**GOOD_RESULTS, "ha": "success", "ha-minimum": "success"}
    )
    assert ok is True
    assert isinstance(message, str)


LANE_PASSED = "documents only: the documents' tests passed — the full set did not run"
# What the other jobs report where the lane ran: the per-version jobs and the rest are skipped.
LANE_OTHERS = dict.fromkeys(VERDICT_JOBS, "skipped")


def test_verdict_passes_where_the_lane_passed(ci: Any) -> None:
    """Positive: `documents` with the job `documents` at `success` passes, and says that
    the documents' tests passed and the full set did not run."""
    ok, message = ci.verdict(
        "success", one_true("documents"), {**LANE_OTHERS, "documents": "success"}
    )
    assert ok is True
    assert message == LANE_PASSED
    ok_alone, _ = ci.verdict("success", one_true("documents"), {"documents": "success"})
    assert ok_alone is True


@pytest.mark.parametrize(
    "value", ["failure", "cancelled", "skipped", "", "Success", " success", MISSING]
)
def test_verdict_fails_unless_the_lane_succeeded(ci: Any, value: Any) -> None:
    """Negative: `documents` with the job at anything but exactly `success` — failure,
    cancelled, skipped (the job never ran), empty, another spelling or missing — fails, and the
    message names the documents' tests."""
    results = {**LANE_OTHERS, "documents": "success"}
    set_key(results, "documents", value)
    ok, message = ci.verdict("success", one_true("documents"), results)
    assert ok is False
    assert "the documents' tests" in message
    # The other jobs passing does not stand for the lane: they are not what the lane ran.
    everything = {**GOOD_RESULTS, "ha": "success", "ha-minimum": "success"}
    set_key(everything, "documents", value)
    assert ci.verdict("success", one_true("documents"), everything)[0] is False


def test_verdict_fails_where_the_lane_ran_with_no_results_at_all(ci: Any) -> None:
    ok, message = ci.verdict("success", one_true("documents"), {})
    assert ok is False
    assert "the documents' tests" in message


@pytest.mark.parametrize("documents", ["success", "skipped", "failure", MISSING])
def test_verdict_with_run_does_not_read_the_documents_result(ci: Any, documents: Any) -> None:
    """With `run` the lane did not run; its result is not read: all five jobs `success` pass —
    `skipped`, as the workflow reports an unstarted job, or missing — and a job that failed still
    fails, whatever `documents` says, even `success`."""
    results = {**GOOD_RESULTS, "ha": "success", "ha-minimum": "success"}
    set_key(results, "documents", documents)
    assert ci.verdict("success", one_true("run"), results)[0] is True
    broken = {**results, "ha": "failure", "documents": "success"}
    assert ci.verdict("success", one_true("run"), broken)[0] is False


@pytest.mark.parametrize("job", VERDICT_JOBS)
def test_verdict_a_lane_success_never_stands_for_the_full_set(ci: Any, job: str) -> None:
    """Negative: `run` with every job but one successful and `documents` at `success` still fails —
    the documents' tests are not the full set."""
    results = {**GOOD_RESULTS, "ha": "success", "ha-minimum": "success", "documents": "success"}
    results[job] = "failure"
    ok, message = ci.verdict("success", one_true("run"), results)
    assert ok is False
    assert message
    results[job] = "skipped"
    assert ci.verdict("success", one_true("run"), results)[0] is False


def test_verdict_refused_with_a_lane_success_fails(ci: Any) -> None:
    """Negative: `refused` with `documents` at `success` and every job green fails."""
    results = {**GOOD_RESULTS, "ha": "success", "ha-minimum": "success", "documents": "success"}
    ok, message = ci.verdict("success", one_true("refused"), results)
    assert ok is False
    assert message
    assert ci.verdict("success", one_true("refused"), {"documents": "success"})[0] is False


@pytest.mark.parametrize("outputs", BROKEN_OUTPUTS, ids=repr)
def test_verdict_fails_where_the_outputs_are_not_exactly_one_true(
    ci: Any, outputs: dict[str, str]
) -> None:
    """Negative: with the selection successful and every job green, `documents` included, outputs
    that are none, two or more true, misspelt or missing fail the required check — each pair of
    the four, and the lane's `success` is no excuse."""
    results = {**GOOD_RESULTS, "ha": "success", "ha-minimum": "success", "documents": "success"}
    assert ci.verdict("success", outputs, results)[0] is False


@pytest.mark.parametrize("job", VERDICT_JOBS)
@pytest.mark.parametrize("value", ["failure", "skipped", "cancelled", "", "Success", MISSING])
def test_verdict_fails_unless_every_job_succeeded(ci: Any, job: str, value: Any) -> None:
    """Negative: with `run`, any of the five jobs not exactly `success` (or missing) → fail."""
    results = {**GOOD_RESULTS, "ha": "success", "ha-minimum": "success"}
    set_key(results, job, value)
    ok, message = ci.verdict("success", one_true("run"), results)
    assert ok is False
    assert isinstance(message, str)
    assert message


@pytest.mark.parametrize("selection", ["failure", "skipped", "cancelled", ""])
def test_verdict_fails_where_the_selection_did_not_succeed(ci: Any, selection: str) -> None:
    """Negative: a broken selection fails the required check, whatever the jobs say."""
    results = {**GOOD_RESULTS, "ha": "success", "ha-minimum": "success", "documents": "success"}
    for which in ("documents_only", "documents", "run"):
        assert ci.verdict(selection, one_true(which), results)[0] is False


def test_verdict_refused_and_broken_outputs_fail(ci: Any) -> None:
    """Negative: refused fails with a message; two true outputs fail; no outputs fail."""
    results = {**GOOD_RESULTS, "ha": "success", "ha-minimum": "success"}
    ok, message = ci.verdict("success", one_true("refused"), results)
    assert ok is False
    assert message
    two = {"documents_only": "true", "documents": "false", "refused": "false", "run": "true"}
    assert ci.verdict("success", two, results)[0] is False
    assert ci.verdict("success", {}, results)[0] is False


# --- gather --------------------------------------------------------------------------------


def gather(
    ci: Any,
    files: dict[str, Any],
    *,
    group: str = "ha",
    results: Mapping[str, str] = GOOD_RESULTS,
    marker_ok: bool = True,
    run: Any = RUN_ID,
    digest: Any = D1,
) -> tuple[str, str]:
    return ci.gather(group, results, marker_ok, run, digest, files)


def part_files(group: str, kinds: Mapping[str, str]) -> dict[str, str | None]:
    """kinds: part → tested, confirmed, both or none; a part dealt by `--part` that tested has
    its record beside its coverage, as the tests step leaves it."""
    files: dict[str, str | None] = {}
    for part, kind in kinds.items():
        if kind in ("tested", "both"):
            files[f"coverage.{group}-{part}"] = "binary coverage data"
            files[f"installed.{group}-{part}.txt"] = installed_text(group, part, LISTS[group])
            if part != "core":
                files[record_name(group, part)] = record_text(part)
        if kind in ("confirmed", "both"):
            files[f"confirmed.{group}-{part}"] = confirmed_text(group, part)
    return files


@pytest.mark.parametrize("marker_ok", [False, True])
def test_gather_all_tested(ci: Any, marker_ok: bool) -> None:
    """Positive: every part's coverage file with its record and no confirmed one → tested (the
    floors follow)."""
    case, message = gather(ci, coverage_files("ha"), marker_ok=marker_ok)
    assert case == "tested"
    assert isinstance(message, str)


def test_the_good_records_add_up_to_the_collected_tests() -> None:
    """The invented records hold what a good run leaves: N the count, kept adding up."""
    records = [json.loads(str(text)) for text in record_files("ha").values()]
    assert [r["part"] for r in records] == [f"{k}/{COUNT}" for k in DEALT]
    assert sum(r["kept"] for r in records) == COLLECTED
    assert {r["collected"] for r in records} == {COLLECTED}


def test_gather_all_tested_for_the_oldest_version(ci: Any) -> None:
    """Positive: the same for the second group, whose names carry the group's hyphen."""
    case, _ = gather(ci, coverage_files("ha-minimum"), group="ha-minimum", digest=D2)
    assert case == "tested"


def test_gather_all_confirmed(ci: Any) -> None:
    """Positive: every part's confirmed file naming the accepted run and digest, marker_ok →
    confirmed (a confirmed part has no record)."""
    assert gather(ci, confirmed_files("ha"))[0] == "confirmed"
    case, _ = gather(ci, confirmed_files("ha-minimum"), group="ha-minimum", digest=D2)
    assert case == "confirmed"


@pytest.mark.parametrize("job", ["parts", "page", "browser"])
@pytest.mark.parametrize("value", ["failure", "skipped", "cancelled", "", MISSING])
@pytest.mark.parametrize("kind", ["tested", "confirmed"])
def test_gather_fails_where_a_result_is_not_success(
    ci: Any, job: str, value: Any, kind: str
) -> None:
    """Negative: artifacts outlive an attempt, so files alone prove nothing: the parts', page's
    or browser's result not success → failed, with every part's files in place."""
    results = dict(GOOD_RESULTS)
    set_key(results, job, value)
    assert results != GOOD_RESULTS
    files = coverage_files("ha") if kind == "tested" else confirmed_files("ha")
    case, message = gather(ci, files, results=results)
    assert case == "failed"
    assert message


def test_gather_mixed_asks_for_all_jobs_to_run_again(ci: Any) -> None:
    """Negative: some parts tested, some confirmed (a package released during the start) → mixed,
    and the message says to re-run all jobs."""
    kinds = {**dict.fromkeys(PART_NAMES, "confirmed"), "core": "tested", FIRST: "tested"}
    files = part_files("ha", kinds)
    case, message = gather(ci, files)
    assert case == "mixed"
    assert "re-run all jobs" in message
    one = part_files("ha", {**dict.fromkeys(PART_NAMES, "confirmed"), "core": "tested"})
    assert gather(ci, one)[0] == "mixed"
    last = part_files("ha", {**dict.fromkeys(PART_NAMES, "tested"), LAST: "confirmed"})
    assert gather(ci, last)[0] == "mixed"
    # With few parts every case must still be a real mixture: tested and confirmed side by side,
    # and each differs from the all-tested and the all-confirmed set.
    all_tested = part_files("ha", dict.fromkeys(PART_NAMES, "tested"))
    all_confirmed = part_files("ha", dict.fromkeys(PART_NAMES, "confirmed"))
    for mixture in (files, one, last):
        assert mixture != all_tested
        assert mixture != all_confirmed
        assert any(name.startswith("confirmed.") for name in mixture)
        assert any(name.startswith("coverage.") for name in mixture)


@pytest.mark.parametrize(
    ("marker_ok", "run", "digest"),
    [
        (False, RUN_ID, D1),
        (True, RUN_ID + 1, D1),
        (True, RUN_ID, D2),
        (True, None, D1),
        (True, RUN_ID, None),
    ],
    ids=["no-marker", "another-run", "another-digest", "no-run", "no-digest"],
)
def test_gather_confirmed_without_the_marker_it_names_fails(
    ci: Any, marker_ok: bool, run: Any, digest: Any
) -> None:
    """Negative: every part's confirmed file passes only with marker_ok and each naming the
    accepted run and this version's digest."""
    case, message = gather(ci, confirmed_files("ha"), marker_ok=marker_ok, run=run, digest=digest)
    assert case == "failed"
    assert message


BAD_PART_SETS = [
    pytest.param({**dict.fromkeys(PART_NAMES, "tested"), FIRST: "none"}, id="one-part-missing"),
    pytest.param({**dict.fromkeys(PART_NAMES, "tested"), LAST: "none"}, id="the-last-part-missing"),
    pytest.param({**dict.fromkeys(PART_NAMES, "tested"), FIRST: "both"}, id="one-part-both"),
    pytest.param(dict.fromkeys(PART_NAMES, "both"), id="all-both"),
    pytest.param(dict.fromkeys(PART_NAMES, "none"), id="no-files"),
    pytest.param(
        {**dict.fromkeys(PART_NAMES, "confirmed"), "core": "none"}, id="confirmed-and-none"
    ),
    pytest.param({**dict.fromkeys(PART_NAMES, "confirmed"), LAST: "both"}, id="confirmed-and-both"),
    pytest.param(
        {**dict.fromkeys(PART_NAMES, "confirmed"), LAST: "none"}, id="confirmed-the-last-missing"
    ),
]


@pytest.mark.parametrize("kinds", BAD_PART_SETS)
def test_gather_fails_where_a_part_has_both_files_or_neither(
    ci: Any, kinds: dict[str, str]
) -> None:
    """Negative: a part with its coverage and its confirmed file, or with neither → failed."""
    assert kinds != dict.fromkeys(PART_NAMES, "tested")  # each set differs from the good one
    assert kinds != dict.fromkeys(PART_NAMES, "confirmed")
    case, message = gather(ci, part_files("ha", kinds))
    assert case == "failed"
    assert message


@pytest.mark.parametrize(
    "name",
    [
        "coverage.ha-minimum-core",
        f"coverage.ha-{BEYOND}",
        "coverage.ha",
        "coverage.other-core",
        "coverage.ha-",
        "installed.ha-minimum-1.txt",
        f"installed.ha-{BEYOND}.txt",
        "installed.other-2.txt",
        "confirmed.ha-minimum-core",
        f"confirmed.ha-{BEYOND}",
        "confirmed.other-3",
        f"record.ha-{BEYOND}.json",
        "record.ha-minimum-1.json",
        "record.other-1.json",
        "record.ha-core.json",
        "record.ha-0.json",
        "record.ha-2",
        "record.ha-2.txt",
        "record.ha.json",
    ],
)
@pytest.mark.parametrize("kind", ["tested", "confirmed"])
def test_gather_fails_on_a_file_of_another_version_or_part(ci: Any, name: str, kind: str) -> None:
    """Negative: a coverage, installed, confirmed or record file not of this group's parts
    (the other version's, another part's, the core's record, a part beyond the count) → failed,
    even where every part's files are in place."""
    files = coverage_files("ha") if kind == "tested" else confirmed_files("ha")
    files[name] = record_text("1") if name.startswith("record.") else "x"
    assert gather(ci, files)[0] == "failed"


# The record (the number checked at run time): each part dealt by `--part K/N` that tested
# leaves `record.<group>-<part>.json`; the gathering refuses a missing or unreadable one, K other
# than its part, N other than the count, `collected` differing between parts, or `kept` figures
# that do not add up to `collected` — so a command at the wrong N never passes with tests unrun.


def every_record(**kw: Callable[[str], Any]) -> Callable[[dict[str, Any]], None]:
    """Every part's record rewritten, each field from a function of the part."""

    def edit(files: dict[str, Any]) -> None:
        for part in DEALT:
            files[record_name("ha", part)] = record_text(
                part, **{name: make(part) for name, make in kw.items()}
            )

    return edit


def one_record(part: str, text: Any) -> Callable[[dict[str, Any]], None]:
    return lambda files: files.__setitem__(record_name("ha", part), text)


def one_record_with(part: str, **over: Any) -> Callable[[dict[str, Any]], None]:
    return one_record(part, record_text(part, **over))


def drop_record(part: str) -> Callable[[dict[str, Any]], None]:
    return lambda files: files.pop(record_name("ha", part))


def swap_records(first: str, second: str) -> Callable[[dict[str, Any]], None]:
    def edit(files: dict[str, Any]) -> None:
        a, b = record_name("ha", first), record_name("ha", second)
        files[a], files[b] = files[b], files[a]

    return edit


SHORT = COUNT - 1  # N − 1: one part fewer than the count
LONG = COUNT + 1  # N + 1: one part more
SPEC = f"{FIRST}/{COUNT}"  # the first part's `part` field as the good record writes it
KEPT_FIRST = kept_of(int(FIRST), COUNT)
KEPT_LAST = kept_of(int(LAST), COUNT)


def a_run_at_one_fewer(files: dict[str, Any]) -> None:
    """What a run at `--part K/(N−1)` leaves under N-part PARTS: the core and the first N−1 parts
    tested, their records saying `K/(N−1)` and adding up; the last part never ran."""
    for part in DEALT[SHORT:]:
        for name in (f"coverage.ha-{part}", f"installed.ha-{part}.txt", record_name("ha", part)):
            files.pop(name)
    for part in DEALT[:SHORT]:
        files[record_name("ha", part)] = record_text(
            part, spec=f"{part}/{SHORT}", kept=kept_of(int(part), SHORT)
        )


def a_command_at_one_fewer(files: dict[str, Any]) -> None:
    """Every part ran, but its command said `/(N−1)`: N too small, and the last part cannot be K
    of N − 1."""
    every_record(
        spec=lambda p: f"{p}/{SHORT}",
        kept=lambda p: kept_of(int(p), SHORT) if int(p) <= SHORT else 0,
    )(files)


def counts_that_hold_as_numbers(collected: Any, kept: Any) -> Callable[[dict[str, Any]], None]:
    """N records whose kept add up to collected only if a bool or a float counts as a whole
    number: N tests, one per part."""

    def edit(files: dict[str, Any]) -> None:
        for part in DEALT:
            files[record_name("ha", part)] = record_text(part, collected=collected, kept=kept)

    return edit


BAD_RECORDS = [
    # N other than the count (N − 1, 0, N + 1), K other than the part.
    pytest.param(every_record(spec=lambda p: f"{p}/{SHORT}"), id="n-one-fewer-everywhere"),
    pytest.param(a_command_at_one_fewer, id="a-command-at-one-fewer"),
    pytest.param(a_run_at_one_fewer, id="a-run-at-one-fewer-only"),
    pytest.param(every_record(spec=lambda p: f"{p}/0", kept=lambda p: 0), id="n-zero-everywhere"),
    pytest.param(every_record(spec=lambda p: f"{p}/{LONG}"), id="n-one-more-everywhere"),
    pytest.param(
        every_record(spec=lambda p: f"{p}/{LONG}", kept=lambda p: kept_of(int(p), LONG)),
        id="n-one-more-its-own-shares",
    ),
    pytest.param(
        one_record_with(FIRST, spec=f"{FIRST}/{SHORT}"), id="n-one-fewer-in-the-first-part"
    ),
    pytest.param(one_record_with(LAST, spec=f"{LAST}/{LONG}"), id="n-one-more-in-the-last-part"),
    pytest.param(one_record_with(FIRST, spec=f"{LAST}/{COUNT}"), id="k-other-than-its-part"),
    pytest.param(swap_records(FIRST, LAST), id="k-two-records-swapped"),
    pytest.param(every_record(spec=lambda p: f"{FIRST}/{COUNT}"), id="k-every-record-says-part-1"),
    pytest.param(one_record_with(FIRST, spec=f"0/{COUNT}"), id="k-zero"),
    pytest.param(one_record_with(FIRST, spec=f"{BEYOND}/{COUNT}"), id="k-beyond-n"),
    # The form of `part`.
    pytest.param(one_record_with(FIRST, spec=FIRST), id="part-without-n"),
    pytest.param(one_record_with(FIRST, spec=f"{SPEC}/1"), id="part-three-numbers"),
    pytest.param(one_record_with(FIRST, spec=f" {SPEC}"), id="part-with-a-space"),
    pytest.param(one_record_with(FIRST, spec=f"{SPEC}\n"), id="part-with-a-line-end"),
    pytest.param(one_record_with(FIRST, spec=""), id="part-empty"),
    pytest.param(one_record_with(FIRST, spec=int(FIRST)), id="part-a-number"),
    pytest.param(
        one_record(FIRST, json.dumps({"part": None, "collected": COLLECTED, "kept": KEPT_FIRST})),
        id="part-null",
    ),
    pytest.param(one_record_with(FIRST, spec=[FIRST, str(COUNT)]), id="part-a-list"),
    # Missing or unreadable.
    pytest.param(drop_record(FIRST), id="a-record-missing"),
    pytest.param(drop_record(LAST), id="the-last-record-missing"),
    pytest.param(lambda f: [f.pop(record_name("ha", p)) for p in DEALT], id="no-record-at-all"),
    pytest.param(one_record(FIRST, None), id="record-unreadable"),
    pytest.param(one_record(FIRST, ""), id="record-empty"),
    pytest.param(one_record(FIRST, "not json"), id="record-not-json"),
    pytest.param(one_record(FIRST, "{"), id="record-cut"),
    pytest.param(one_record(FIRST, "[1, 2]"), id="record-a-list"),
    pytest.param(one_record(FIRST, f'"{SPEC}"'), id="record-a-string"),
    pytest.param(one_record(FIRST, "null"), id="record-null"),
    pytest.param(one_record(FIRST, "{}"), id="record-an-empty-object"),
    pytest.param(
        one_record(FIRST, json.dumps({"part": SPEC, "kept": KEPT_FIRST})), id="no-collected"
    ),
    pytest.param(
        one_record(FIRST, json.dumps({"part": SPEC, "collected": COLLECTED})), id="no-kept"
    ),
    pytest.param(
        one_record(FIRST, json.dumps({"collected": COLLECTED, "kept": KEPT_FIRST})),
        id="no-part",
    ),
    # The counts: wrong type, NaN, range.
    pytest.param(one_record_with(FIRST, collected=str(COLLECTED)), id="collected-as-text"),
    pytest.param(one_record_with(FIRST, kept=str(KEPT_FIRST)), id="kept-as-text"),
    pytest.param(one_record_with(FIRST, collected=None), id="collected-null"),
    pytest.param(one_record_with(FIRST, kept=None), id="kept-null"),
    pytest.param(
        one_record(FIRST, f'{{"part": "{SPEC}", "collected": NaN, "kept": {KEPT_FIRST}}}'),
        id="collected-nan",
    ),
    pytest.param(
        one_record(FIRST, f'{{"part": "{SPEC}", "collected": {COLLECTED}, "kept": NaN}}'),
        id="kept-nan",
    ),
    pytest.param(
        one_record(FIRST, f'{{"part": "{SPEC}", "collected": Infinity, "kept": {KEPT_FIRST}}}'),
        id="collected-infinite",
    ),
    pytest.param(counts_that_hold_as_numbers(COUNT, True), id="kept-as-true-adding-up"),
    pytest.param(counts_that_hold_as_numbers(float(COUNT), 1.0), id="counts-as-floats-adding-up"),
    pytest.param(counts_that_hold_as_numbers(True, 1), id="collected-as-true"),
    # A key more than the three, or one written twice (as text: a dict cannot hold it).
    pytest.param(one_record_with(FIRST, stale=True), id="an-extra-key"),
    pytest.param(
        one_record(
            FIRST,
            f'{{"part": "{LAST}/{COUNT}", "part": "{SPEC}", "collected": {COLLECTED}, '
            f'"kept": {KEPT_FIRST}}}',
        ),
        id="part-twice",
    ),
    pytest.param(
        one_record(
            FIRST,
            f'{{"part": "{SPEC}", "collected": {COLLECTED + 1}, "collected": {COLLECTED}, '
            f'"kept": {KEPT_FIRST}}}',
        ),
        id="collected-twice",
    ),
    # Contradictory: `collected` differs, `kept` does not add up.
    pytest.param(one_record_with(LAST, collected=COLLECTED + 1), id="collected-differs-in-one"),
    pytest.param(
        every_record(collected=lambda p: COLLECTED + int(p)), id="collected-differs-everywhere"
    ),
    pytest.param(one_record_with(FIRST, kept=KEPT_FIRST - 1), id="kept-adding-up-to-less"),
    pytest.param(one_record_with(FIRST, kept=KEPT_FIRST + 1), id="kept-adding-up-to-more"),
    pytest.param(
        every_record(collected=lambda p: COLLECTED * 2), id="collected-twice-what-was-kept"
    ),
    pytest.param(
        lambda f: (
            one_record_with(FIRST, kept=-1)(f),
            one_record_with(LAST, kept=KEPT_LAST + KEPT_FIRST + 1)(f),
        ),
        id="kept-negative-the-sum-holding",
    ),
    pytest.param(
        lambda f: (
            one_record_with(FIRST, kept=0)(f),
            one_record_with(LAST, kept=KEPT_LAST + KEPT_FIRST)(f),
        ),
        id="one-part-kept-all-of-anothers-the-sum-holding",
    ),
]


def test_the_good_records_stand_for_the_count_and_each_bad_set_differs_from_them() -> None:
    """With fewer parts a slice or a lookup of a larger count would be empty and prove nothing: so
    every altered set of records is asserted to differ from the good one — a mutation that changed
    nothing would pass the test below for the wrong reason."""
    assert COUNT > SHORT >= 1
    assert len({SHORT, COUNT, LONG}) == 3
    assert sum(kept_of(int(part), COUNT) for part in DEALT) == COLLECTED
    good = coverage_files("ha")
    for case in BAD_RECORDS:
        mutate = case.values[0]
        files = coverage_files("ha")
        mutate(files)
        assert files != good, case.id


@pytest.mark.parametrize("mutate", BAD_RECORDS)
def test_gather_fails_on_a_record_that_does_not_prove_every_test_ran_once(
    ci: Any, mutate: Callable[..., Any]
) -> None:
    """Negative: every part tested, but a record missing, unreadable or of the wrong form, N or K
    wrong (a command at N − 1, 0 or N + 1), `collected` differing, or `kept` not adding up →
    failed, never tested: the floors are not reached and no marker follows."""
    files = coverage_files("ha")
    mutate(files)
    case, message = gather(ci, files)
    assert case == "failed"
    assert message


def test_gather_fails_where_no_test_was_collected(ci: Any) -> None:
    """Negative (the cautious reading; the plan names it for `check-record` only): every record
    says nothing was collected and nothing kept — the sum holds, yet no test ran → failed."""
    files = coverage_files("ha")
    for part in DEALT:
        files[record_name("ha", part)] = record_text(part, collected=0, kept=0)
    assert gather(ci, files)[0] == "failed"


@pytest.mark.parametrize(
    "name", [record_name("ha", FIRST), record_name("ha", LAST), record_name("ha", "core")]
)
def test_gather_a_record_beside_a_confirmed_file_is_a_stray_file(ci: Any, name: str) -> None:
    """Negative: a confirmed part ran no test, so a record beside it (or one for the core) is a
    stray file → failed, never confirmed."""
    files = confirmed_files("ha")
    files[name] = record_text(FIRST)
    case, message = gather(ci, files)
    assert case == "failed"
    assert message


def test_gather_a_record_for_the_core_beside_tested_parts_fails(ci: Any) -> None:
    files = coverage_files("ha")
    files[record_name("ha", "core")] = record_text("1")
    assert gather(ci, files)[0] == "failed"


def test_gather_fails_on_the_other_versions_files_sent_here(ci: Any) -> None:
    """Negative: asked for `ha`, given only the other version's files → failed."""
    assert gather(ci, coverage_files("ha-minimum"))[0] == "failed"
    assert gather(ci, confirmed_files("ha-minimum"))[0] == "failed"


def test_gather_fails_on_an_unreadable_confirmed_file(ci: Any) -> None:
    """Negative: a confirmed file unreadable (None) → failed, not confirmed."""
    files = confirmed_files("ha")
    files["confirmed.ha-1"] = None
    assert gather(ci, files)[0] == "failed"


@pytest.mark.parametrize("group", ["", "x", "HA", None])
def test_gather_fails_for_an_unknown_group(ci: Any, group: Any) -> None:
    """Negative: a group that is not one of the two → failed."""
    assert gather(ci, coverage_files("ha"), group=group)[0] == "failed"


def test_gather_fails_on_no_files(ci: Any) -> None:
    """Negative: an empty download folder → failed."""
    assert gather(ci, {})[0] == "failed"


# --- build_marker --------------------------------------------------------------------------


def build(ci: Any, **over: Any) -> tuple[Any, str]:
    kwargs: dict[str, Any] = {
        "tree": TREE,
        "commit": COMMIT,
        "run_id": 901,
        "run_attempt": 2,
        "event": "pull_request",
        "run_date": NOW,
        "marker_ok": False,
        "accepted_evidence": None,
        "results": dict(ALL_RESULTS),
        "files": both_groups_tested(),
    }
    kwargs.update(over)
    return ci.build_marker(**kwargs)


def test_build_marker_where_every_job_tested(ci: Any) -> None:
    """Positive: the marker carries the tree, commit, run, attempt, event, dates, and per version
    its digest and sorted list; the evidence date is the run's."""
    marker, message = build(ci)
    assert isinstance(message, str)
    assert marker is not None
    assert marker["version"] == 1
    assert marker["tree"] == TREE
    assert marker["commit"] == COMMIT
    assert marker["run_id"] == 901
    assert marker["run_attempt"] == 2
    assert marker["event"] == "pull_request"
    assert marker["created"] == ts(NOW)
    assert marker["evidence_date"] == ts(NOW)
    assert set(marker["groups"]) == set(GROUP_NAMES)
    for group in GROUP_NAMES:
        assert marker["groups"][group]["digest"] == DIGESTS[group]
        assert marker["groups"][group]["packages"] == sorted(LISTS[group])
    json.dumps(marker)  # JSON-serialisable


def test_build_marker_page_confirmed_takes_the_accepted_evidence_date(ci: Any) -> None:
    """Positive: with a marker accepted, the evidence date is the accepted marker's."""
    marker, _ = build(ci, marker_ok=True, accepted_evidence=EVIDENCE)
    assert marker is not None
    assert marker["created"] == ts(NOW)
    assert marker["evidence_date"] == ts(EVIDENCE)


def test_build_marker_round_trips_through_accept_marker(ci: Any) -> None:
    """The marker the script writes is one the script accepts (same tree, run, attempt)."""
    marker, _ = build(ci)
    assert marker is not None
    cand = ci.Candidate(artifact_id=1, run_id=901, created_at=NOW, run_attempt=2)
    got = ci.accept_marker(cand, marker, TREE, NOW + dt.timedelta(minutes=5))
    assert got is not None
    assert got.digests == DIGESTS


def test_build_marker_ignores_a_pip_line_and_comments_in_the_files(ci: Any) -> None:
    """Positive: pip in an installed file does not change the list the marker carries."""
    files = both_groups_tested()
    text = files["installed.ha-core.txt"]
    assert text is not None
    files["installed.ha-core.txt"] = text + "pip==25.0\n"
    marker, _ = build(ci, files=files)
    assert marker is not None
    assert marker["groups"]["ha"]["packages"] == sorted(LISTS["ha"])


def _drop_file(name: str) -> Callable[[dict[str, Any]], None]:
    return lambda files: files.pop(name)


def _put(name: str, value: Any) -> Callable[[dict[str, Any]], None]:
    return lambda files: files.__setitem__(name, value)


def _another_list(name: str, group: str, part: str) -> Callable[[dict[str, Any]], None]:
    other = [*LISTS[group], "zeta==9"]
    return lambda files: files.__setitem__(name, installed_text(group, part, other))


BAD_BUILDS = [
    pytest.param(_put("confirmed.ha-core", confirmed_text("ha", "core")), id="a-confirmed-file"),
    pytest.param(
        _put(f"confirmed.ha-minimum-{LAST}", confirmed_text("ha-minimum", LAST)),
        id="a-confirmed-file-2",
    ),
    pytest.param(_drop_file("installed.ha-core.txt"), id="installed-missing"),
    pytest.param(_drop_file(f"installed.ha-minimum-{FIRST}.txt"), id="installed-minimum-missing"),
    pytest.param(_drop_file(f"installed.ha-{LAST}.txt"), id="the-last-parts-list-missing"),
    pytest.param(
        _drop_file(f"installed.ha-minimum-{LAST}.txt"), id="the-last-minimum-list-missing"
    ),
    pytest.param(
        _put(f"installed.ha-{LAST}.txt", installed_text("ha", LAST, [*LISTS["ha"], "zeta==9"])),
        id="the-last-parts-digest-differs",
    ),
    pytest.param(_drop_file(record_name("ha", LAST)), id="the-last-record-missing"),
    pytest.param(_drop_file(record_name("ha-minimum", LAST)), id="the-last-minimum-record-missing"),
    pytest.param(_put(record_name("ha-minimum", FIRST), None), id="a-record-unreadable"),
    pytest.param(_put(record_name("ha", FIRST), "{"), id="a-record-cut"),
    pytest.param(_put(record_name("ha", "core"), record_text(FIRST)), id="a-record-for-the-core"),
    pytest.param(
        _put(record_name("ha", BEYOND), record_text(FIRST)), id="a-record-beyond-the-count"
    ),
    pytest.param(_put("installed.ha-1.txt", None), id="installed-unreadable"),
    pytest.param(_put("installed.ha-1.txt", ""), id="installed-empty"),
    pytest.param(_put("installed.ha-1.txt", "# digest: " + D1 + "\n"), id="installed-no-packages"),
    pytest.param(_put("installed.ha-1.txt", "alpha==1.0\n"), id="installed-no-digest"),
    pytest.param(
        _put("installed.ha-1.txt", installed_text("ha", "1", LISTS["ha"], digest="0" * 64)),
        id="digest-not-its-fingerprint",
    ),
    pytest.param(
        _put("installed.ha-2.txt", installed_text("ha", "2", LISTS["ha"], digest=D2)),
        id="digest-of-the-other-version",
    ),
    pytest.param(
        _put("installed.ha-2.txt", installed_text("ha", "2", LISTS["ha"]) + "-e .\n"),
        id="installed-an-editable-line",
    ),
    pytest.param(
        _another_list(f"installed.ha-{FIRST}.txt", "ha", FIRST), id="one-part-another-list"
    ),
    pytest.param(
        _another_list("installed.ha-minimum-core.txt", "ha-minimum", "core"),
        id="one-minimum-part-another-list",
    ),
]


@pytest.mark.parametrize("mutate", BAD_BUILDS)
def test_build_marker_writes_none_on_a_bad_file(ci: Any, mutate: Callable[..., Any]) -> None:
    """Negative: a confirmed file, a missing or unreadable installed file or record, a digest
    that is not its own fingerprint, or parts' digests that differ → no marker, and a reason."""
    files = both_groups_tested()
    mutate(files)
    assert files != both_groups_tested()  # each altered set differs from the good one
    marker, message = build(ci, files=files)
    assert marker is None
    assert message


@pytest.mark.parametrize("mutate", BAD_RECORDS)
@pytest.mark.parametrize("group", GROUP_NAMES)
def test_build_marker_writes_none_on_a_record_that_does_not_prove_every_test_ran_once(
    ci: Any, mutate: Callable[..., Any], group: str
) -> None:
    """Negative: either version's records with N too small or too large, K wrong, `kept` not
    adding up, or missing or unreadable → no marker, and a reason (the gathering's cases, as
    the marker's writer must not trust that the gathering ran)."""
    own = coverage_files("ha")
    mutate(own)
    other = "ha-minimum" if group == "ha" else "ha"
    files = {**coverage_files(other), **as_group(own, group)}
    marker, message = build(ci, files=files)
    assert marker is None
    assert message


def as_group(files: Mapping[str, str | None], group: str) -> dict[str, str | None]:
    """The first group's tested files as `group`'s: the same parts and records, each part's
    coverage and list written for `group` itself."""
    out: dict[str, str | None] = {}
    for name, text in files.items():
        found = re.fullmatch(r"(coverage|installed|record)\.ha-([^.]+)(?:\.txt|\.json)?", name)
        assert found is not None, name
        kind, part = found.groups()
        if kind == "record":
            out[record_name(group, part)] = text
        elif kind == "coverage":
            out[f"coverage.{group}-{part}"] = text
        else:
            out[f"installed.{group}-{part}.txt"] = installed_text(group, part, LISTS[group])
    return out


def test_build_marker_where_every_job_tested_with_good_records(ci: Any) -> None:
    """Positive: both versions' every part tested, its list and its record good → a marker."""
    files = both_groups_tested()
    assert sum(name.startswith("record.") for name in files) == 2 * len(DEALT)
    marker, _ = build(ci, files=files)
    assert marker is not None
    assert as_group(coverage_files("ha"), "ha-minimum") == coverage_files("ha-minimum")


def test_build_marker_confirmed_without_an_accepted_evidence_date(ci: Any) -> None:
    """Negative: a marker accepted but no evidence date to carry → none."""
    marker, message = build(ci, marker_ok=True, accepted_evidence=None)
    assert marker is None
    assert message


@pytest.mark.parametrize("job", [*VERDICT_JOBS, "verdict"])
@pytest.mark.parametrize("value", ["failure", "skipped", "cancelled", "", MISSING])
def test_build_marker_writes_none_unless_every_job_succeeded(ci: Any, job: str, value: Any) -> None:
    """Negative: any of the six results not success (or missing) → no marker."""
    results = dict(ALL_RESULTS)
    set_key(results, job, value)
    marker, message = build(ci, results=results)
    assert marker is None
    assert message


def test_build_marker_with_no_files(ci: Any) -> None:
    """Negative: no downloaded files at all → no marker."""
    marker, message = build(ci, files={})
    assert marker is None
    assert message


def test_build_marker_one_group_only(ci: Any) -> None:
    """Negative: only one version's files came in → no marker."""
    marker, _ = build(ci, files=coverage_files("ha"))
    assert marker is None


# --- package_changes -----------------------------------------------------------------------


def test_package_changes_names_added_removed_and_changed(ci: Any) -> None:
    """Positive: each differing name with the marker's and the installed version, sorted."""
    marker = {"a": "1", "b": "1", "c": "1", "same": "3"}
    installed = {"a": "1", "b": "2", "d": "1", "same": "3"}
    assert ci.package_changes(marker, installed) == [
        ("b", "1", "2"),
        ("c", "1", None),
        ("d", None, "1"),
    ]


def test_package_changes_of_equal_and_empty_lists(ci: Any) -> None:
    """No difference → nothing; against an empty marker every installed name is added."""
    assert ci.package_changes({"a": "1"}, {"a": "1"}) == []
    assert ci.package_changes({}, {}) == []
    assert ci.package_changes({}, {"b": "1", "a": "2"}) == [("a", None, "2"), ("b", None, "1")]


# --- pins_from, newest_pypi, differs, early_warnings ---------------------------------------

VT_COMMIT = "0123456789abcdef0123456789abcdef01234567"
NEWER_COMMIT = "fedcba9876543210fedcba9876543210fedcba98"
PYPROJECT = (
    '[dependency-groups]\ntest = [\n    "vtherm-api==7.8.9",\n    "ruff==1.0.0",\n]\n'
    'ha = ["pytest-homeassistant==2026.1.1"]\n'
)
# The VT pin's form (the step plan GH, 4.3 and 5.1): the call of `scripts/vendor.sh` with the
# owner and name, the commit and the rest, all on one line.
VENDOR_CALL = "scripts/vendor.sh jmcollin78/versatile_thermostat {vt} versatile_thermostat-1.2.3"
ACTION = (
    "runs:\n  using: composite\n  steps:\n    - run: |\n"
    f"        {VENDOR_CALL} versatile_thermostat\n"
)
# What the real action file looked like before the call went on one line: a call broken over two
# lines gives no pin, so the early warning runs.
ACTION_BROKEN = (
    "runs:\n  using: composite\n  steps:\n    - run: |\n"
    "        scripts/vendor.sh jmcollin78/versatile_thermostat \\\n"
    "          {vt} versatile_thermostat-1.2.3 versatile_thermostat\n"
)
LOCK = json.dumps(
    {
        "name": "page",
        "lockfileVersion": 3,
        "packages": {
            "": {"dependencies": {"@vtherm/dashboard-sdk": "2.3.4", "lit": "3.3.3"}},
            "node_modules/@vtherm/dashboard-sdk": {
                "version": "2.3.4",
                "resolved": "https://registry.example.invalid/sdk-2.3.4.tgz",
            },
        },
    },
    indent=2,
)
DASH = '#!/usr/bin/env bash\nset -euo pipefail\n\nVERSION="5.6.7"\nSHA256="{sha}"\n'
GOOD_PINS = {
    "vtherm-api": "7.8.9",
    "versatile_thermostat": VT_COMMIT,
    "dashboard-sdk": "2.3.4",
    "dashboard": "5.6.7",
}


def pins(ci: Any, **over: str) -> dict[str, str | None]:
    texts = {
        "pyproject": PYPROJECT,
        "action": ACTION.format(vt=VT_COMMIT),
        "lock": LOCK,
        "dashboard_script": DASH.format(sha="a" * 64),
    }
    texts.update(over)
    return ci.pins_from(
        texts["pyproject"], texts["action"], texts["lock"], texts["dashboard_script"]
    )


def test_pins_from_finds_every_pin(ci: Any) -> None:
    """Positive: the four pins from the four files' forms, and only those four."""
    assert pins(ci) == GOOD_PINS
    assert tuple(pins(ci)) == tuple(GOOD_PINS)
    assert tuple(ci.UPSTREAM) == (
        "vtherm-api",
        "versatile_thermostat",
        "dashboard-sdk",
        "dashboard",
    )


def test_pins_from_the_real_repository_finds_every_pin(ci: Any) -> None:
    """The real files' form: every pin found (not None), and equal to what an independent read of
    each file says — so a change of those files' form shows here. (The action file's call must be
    on one line, as the plan says: `ci_select.py` reads the pin line by line.)"""
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    action = (ROOT / ".github/actions/test-env/action.yml").read_text(encoding="utf-8")
    lock = (ROOT / "frontend/package-lock.json").read_text(encoding="utf-8")
    script = (ROOT / "scripts/bootstrap_dashboard.sh").read_text(encoding="utf-8")
    found = ci.pins_from(pyproject, action, lock, script)
    assert set(found) == set(GOOD_PINS)
    assert all(found[key] for key in GOOD_PINS), found
    api = [
        r.partition("==")[2]
        for r in tomllib.loads(pyproject)["dependency-groups"]["test"]
        if isinstance(r, str) and r.startswith("vtherm-api==")
    ]
    assert found["vtherm-api"] == api[0]
    commits = re.findall(
        r"^[ \t]*scripts/vendor\.sh[ \t]+\S+/(versatile_thermostat)[ \t]+([0-9a-f]{40})\b",
        action,
        re.M,
    )
    assert len(commits) == 1, "the VT pin is one call of scripts/vendor.sh, on one line"
    assert found["versatile_thermostat"] == dict(commits)["versatile_thermostat"]
    sdk = json.loads(lock)["packages"]["node_modules/@vtherm/dashboard-sdk"]["version"]
    assert found["dashboard-sdk"] == sdk
    assert found["dashboard"] == re.search(r'^VERSION="([^"]+)"', script, re.M).group(1)  # type: ignore[union-attr]


def test_pins_from_the_same_commit_twice_is_that_commit(ci: Any) -> None:
    """Positive: the same call twice gives the one commit (nothing contradicts)."""
    action = ACTION.format(vt=VT_COMMIT) + f"        {VENDOR_CALL.format(vt=VT_COMMIT)}\n"
    assert pins(ci, action=action)["versatile_thermostat"] == VT_COMMIT


@pytest.mark.parametrize(
    ("override", "lost"),
    [
        ({"pyproject": PYPROJECT.replace("==7.8.9", ">=7.8.9")}, "vtherm-api"),
        ({"pyproject": PYPROJECT.replace('"vtherm-api==7.8.9",', "")}, "vtherm-api"),
        ({"pyproject": PYPROJECT.replace("==7.8.9", "==")}, "vtherm-api"),
        ({"pyproject": PYPROJECT.replace("==7.8.9", "==not a version")}, "vtherm-api"),
        ({"pyproject": "[dependency-groups\ntest = ["}, "vtherm-api"),
        ({"pyproject": ""}, "vtherm-api"),
        (
            {
                "pyproject": PYPROJECT.replace(
                    '"vtherm-api==7.8.9",', '"vtherm-api==7.8.9", "vtherm-api==7.8.8",'
                )
            },
            "vtherm-api",
        ),
        ({"action": ACTION.format(vt="abc123")}, "versatile_thermostat"),
        ({"action": ACTION.format(vt=VT_COMMIT + "0")}, "versatile_thermostat"),
        ({"action": ACTION.format(vt="v1.2.3")}, "versatile_thermostat"),
        ({"action": ACTION.format(vt="main")}, "versatile_thermostat"),
        ({"action": ACTION.format(vt="")}, "versatile_thermostat"),
        # The vendor call over two lines: no pin, so the early warning runs (5.1).
        ({"action": ACTION_BROKEN.format(vt=VT_COMMIT)}, "versatile_thermostat"),
        (
            {
                "action": ACTION.format(vt=VT_COMMIT).replace(
                    "scripts/vendor.sh jmcollin78/", "scripts/vendor.sh \\\n          jmcollin78/"
                )
            },
            "versatile_thermostat",
        ),
        # A call in a comment, in another script or of another repository is no pin.
        (
            {
                "action": ACTION.format(vt=VT_COMMIT).replace(
                    "scripts/vendor.sh", "# scripts/vendor.sh"
                )
            },
            "versatile_thermostat",
        ),
        (
            {
                "action": ACTION.format(vt=VT_COMMIT).replace(
                    "scripts/vendor.sh", "tools/scripts/vendor.sh"
                )
            },
            "versatile_thermostat",
        ),
        (
            {
                "action": ACTION.format(vt=VT_COMMIT).replace(
                    "jmcollin78/versatile_thermostat", "someone/another_repository"
                )
            },
            "versatile_thermostat",
        ),
        # Two different commits: no one pin.
        (
            {
                "action": ACTION.format(vt=VT_COMMIT)
                + f"        {VENDOR_CALL.format(vt=NEWER_COMMIT)}\n"
            },
            "versatile_thermostat",
        ),
        ({"action": ""}, "versatile_thermostat"),
        ({"lock": "not json"}, "dashboard-sdk"),
        ({"lock": ""}, "dashboard-sdk"),
        ({"lock": "[]"}, "dashboard-sdk"),
        ({"lock": json.dumps({"packages": {}})}, "dashboard-sdk"),
        ({"lock": LOCK.replace('"version": "2.3.4"', '"version": ""')}, "dashboard-sdk"),
        ({"lock": LOCK.replace('"version": "2.3.4"', '"version": 5')}, "dashboard-sdk"),
        ({"lock": LOCK.replace('"version": "2.3.4"', '"version": "latest"')}, "dashboard-sdk"),
        ({"dashboard_script": "#!/bin/sh\n"}, "dashboard"),
        ({"dashboard_script": DASH.format(sha="x").replace('"5.6.7"', '""')}, "dashboard"),
        ({"dashboard_script": DASH.format(sha="x").replace('"5.6.7"', '"5 6"')}, "dashboard"),
        ({"dashboard_script": DASH.format(sha="x").replace("VERSION", "# VERSION")}, "dashboard"),
        ({"dashboard_script": ""}, "dashboard"),
    ],
    ids=lambda v: repr(v)[:50] if not isinstance(v, dict) else next(iter(v)),
)
def test_pins_from_a_pin_not_found_or_malformed_is_none(
    ci: Any, override: dict[str, str], lost: str
) -> None:
    """Negative: a pin not found, malformed, or contradicted by a second one is None (so its early
    warning runs), and the others are still found."""
    got = pins(ci, **override)
    assert got != GOOD_PINS  # each altered case differs from the good one
    lost_keys = lost.split("+")
    for key in lost_keys:
        assert got[key] is None, key
    assert {k: v for k, v in got.items() if k not in lost_keys} == {
        k: v for k, v in GOOD_PINS.items() if k not in lost_keys
    }


def pypi(**releases: Any) -> dict[str, Any]:
    return {"info": {"version": "0"}, "releases": releases}


FILE_OK = [{"filename": "x.whl", "yanked": False}]
FILE_YANKED = [{"filename": "x.whl", "yanked": True}]


def test_newest_pypi_takes_the_highest_final_release(ci: Any) -> None:
    """Positive: a numeric comparison (1.10 over 1.9), post releases above their base."""
    doc = pypi(**{"1.9": FILE_OK, "1.10": FILE_OK, "1.2": FILE_OK, "0.14.1": FILE_OK})
    assert ci.newest_pypi(doc) == "1.10"
    assert ci.newest_pypi(pypi(**{"1.0": FILE_OK, "1.0.post1": FILE_OK})) == "1.0.post1"
    assert ci.newest_pypi(pypi(**{"2": FILE_OK, "1.5.3": FILE_OK})) == "2"


def test_newest_pypi_skips_pre_releases_and_yanked_ones(ci: Any) -> None:
    """Positive: a newer pre-release, or a newer yanked release, is not the newest."""
    doc = pypi(
        **{
            "1.0": FILE_OK,
            "2.0rc1": FILE_OK,
            "2.0a1": FILE_OK,
            "2.0b2": FILE_OK,
            "2.0.dev1": FILE_OK,
            "1.5": FILE_YANKED,
        }
    )
    assert ci.newest_pypi(doc) == "1.0"


def test_newest_pypi_a_release_with_one_file_left_counts(ci: Any) -> None:
    """Positive: not every file yanked → the release counts; a file with no `yanked` key too."""
    both = [{"yanked": True}, {"yanked": False}]
    assert ci.newest_pypi(pypi(**{"1.0": FILE_OK, "1.1": both})) == "1.1"
    assert ci.newest_pypi(pypi(**{"1.0": FILE_OK, "1.1": [{"filename": "x"}]})) == "1.1"


@pytest.mark.parametrize(
    "document",
    [
        None,
        [],
        "x",
        5,
        {},
        {"releases": None},
        {"releases": []},
        {"releases": {}},
        {"releases": "1.0"},
        {"releases": {"1.0": "x"}},
        {"releases": {"1.0": None}},
        {"releases": {"1.0": []}},
        {"releases": {"1.0": {}}},
        {"releases": {"1.0": FILE_YANKED}},
        {"releases": {"1.0": [{"yanked": True}, {"yanked": True}]}},
        {"releases": {"2.0rc1": FILE_OK, "2.0a1": FILE_OK}},
        {"releases": {"1.0": FILE_YANKED, "2.0rc1": FILE_OK}},
        {"releases": {"abc": FILE_OK, "v1.0": FILE_OK, "1.0-1": FILE_OK, "": FILE_OK}},
        {"releases": {"1.0": ["x"]}},
        {"info": {"version": "9.9"}},
    ],
    ids=lambda d: repr(d)[:50],
)
def test_newest_pypi_finds_nothing_in_a_bad_or_empty_document(ci: Any, document: Any) -> None:
    """Negative: malformed, or only pre-releases or yanked releases, → None (no newer release
    found; the comparison then fails and the warning runs)."""
    assert ci.newest_pypi(document) is None


def test_differs_equal_is_no_warning_and_any_difference_is(ci: Any) -> None:
    """Positive: equal → False; newer or older → True; a leading v is dropped."""
    pin = {"a": "1.0", "b": "1.0", "c": "v2.0", "d": VT_COMMIT}
    newest = {"a": "1.0", "b": "1.1", "c": "2.0", "d": NEWER_COMMIT}
    assert ci.differs(pin, newest) == {"a": False, "b": True, "c": False, "d": True}
    assert ci.differs({"a": "1.0"}, {"a": "0.9"}) == {"a": True}
    assert ci.differs({"a": "1.0"}, {"a": "v1.0"}) == {"a": False}


@pytest.mark.parametrize(
    ("pin", "newest"),
    [
        (None, "1.0"),
        ("1.0", None),
        (None, None),
        ("", "1.0"),
        ("1.0", ""),
        ("", ""),
        ("1.0", "1.0 "),
        ("1.0", "vv1.0"),
    ],
)
def test_differs_missing_or_empty_side_runs_the_warning(
    ci: Any, pin: str | None, newest: str | None
) -> None:
    """Negative: a side missing, empty or oddly spelt counts as different → the warning runs."""
    assert ci.differs({"a": pin}, {"a": newest}) == {"a": True}


def test_differs_a_pin_with_no_newest_entry_runs_its_warning(ci: Any) -> None:
    """Negative: a key the newest mapping lacks is a difference, and extra keys are ignored."""
    assert ci.differs({"a": "1", "b": "2"}, {"a": "1", "z": "9"}) == {"a": False, "b": True}


ALL_FALSE = {"vtherm_api": False, "vt": False, "dashboard_sdk": False}
ALL_TRUE = {"vtherm_api": True, "vt": True, "dashboard_sdk": True}
NO_DIFF = dict.fromkeys(GOOD_PINS, False)


def warn(
    ci: Any,
    differ: Mapping[str, bool],
    *,
    event: str = "pull_request",
    base: str | None = "qas",
    marker_ok: bool = False,
    mode: str | None = None,
) -> dict[str, bool]:
    return ci.early_warnings(differ, make_event(ci, event, base), marker_ok, mode)


def test_early_warnings_on_the_schedule_every_one_runs(ci: Any) -> None:
    """Positive: the schedule runs every early warning, whatever differs."""
    assert warn(ci, NO_DIFF, event="schedule", base="main") == ALL_TRUE
    assert warn(ci, NO_DIFF, event="schedule", base="main", marker_ok=True) == ALL_TRUE


def test_early_warnings_by_hand(ci: Any) -> None:
    """Positive: by hand `if-newer` runs those that differ; anything else runs every one."""
    one = {**NO_DIFF, "versatile_thermostat": True}
    got = warn(ci, one, event="workflow_dispatch", base="qas", mode="if-newer")
    assert got == {"vtherm_api": False, "vt": True, "dashboard_sdk": False}
    assert warn(ci, NO_DIFF, event="workflow_dispatch", mode="if-newer") == ALL_FALSE


@pytest.mark.parametrize(
    "mode", [None, "", "always", "IF-NEWER", "If-Newer", " if-newer", "newer", "x", "1"]
)
def test_early_warnings_by_hand_any_other_mode_is_always(ci: Any, mode: str | None) -> None:
    """Negative: an unknown value of the manual run's input counts as `always`."""
    assert warn(ci, NO_DIFF, event="workflow_dispatch", mode=mode) == ALL_TRUE


def test_early_warnings_each_pin_starts_its_own_warning(ci: Any) -> None:
    """`vt` is VT's pin differing, `vtherm_api` is the API's, `dashboard_sdk` is the SDK or the
    zip: no one starts another, and no SmartPI warning exists here (4.2)."""
    kw = {"event": "workflow_dispatch", "mode": "if-newer"}
    assert warn(ci, {**NO_DIFF, "versatile_thermostat": True}, **kw) == {**ALL_FALSE, "vt": True}
    assert warn(ci, {**NO_DIFF, "dashboard": True}, **kw) == {**ALL_FALSE, "dashboard_sdk": True}
    assert warn(ci, {**NO_DIFF, "dashboard-sdk": True}, **kw) == {
        **ALL_FALSE,
        "dashboard_sdk": True,
    }
    assert warn(ci, {**NO_DIFF, "vtherm-api": True}, **kw) == {**ALL_FALSE, "vtherm_api": True}
    assert set(warn(ci, NO_DIFF, **kw)) == {"vtherm_api", "vt", "dashboard_sdk"}


def test_early_warnings_on_a_pull_request_into_main_or_with_a_marker(ci: Any) -> None:
    """Positive: a pull request into main, or any run that accepted a marker, runs those that
    differ; other runs run none."""
    one = {**NO_DIFF, "vtherm-api": True}
    only_api = {**ALL_FALSE, "vtherm_api": True}
    assert warn(ci, one, base="main") == only_api
    assert warn(ci, NO_DIFF, base="main") == ALL_FALSE
    assert warn(ci, one, base="qas", marker_ok=True) == only_api
    assert warn(ci, one, event="push", base="qas", marker_ok=True) == only_api
    assert warn(ci, one, event="push", base="main", marker_ok=True) == only_api
    assert warn(ci, one, base="qas", marker_ok=False) == ALL_FALSE
    assert warn(ci, one, event="push", base="qas", marker_ok=False) == ALL_FALSE
    assert warn(ci, one, event="push", base="main", marker_ok=False) == ALL_FALSE


@pytest.mark.parametrize("event", ["schedule", "workflow_dispatch"])
@pytest.mark.parametrize("marker_ok", [False, True])
def test_early_warnings_comparison_failed_runs_every_warning(
    ci: Any, event: str, marker_ok: bool
) -> None:
    """Negative: a comparison that gave nothing (every key missing) runs every warning where the
    event would run those that differ."""
    got = warn(ci, {}, event=event, marker_ok=marker_ok, mode="if-newer")
    assert got == ALL_TRUE


def test_early_warnings_missing_keys_count_as_different(ci: Any) -> None:
    """Negative: a key missing in `differ` counts as True, per warning."""
    partial = {k: v for k, v in NO_DIFF.items() if k != "dashboard"}
    assert warn(ci, partial, base="main") == {**ALL_FALSE, "dashboard_sdk": True}
    assert warn(ci, {}, base="main") == ALL_TRUE
    partial = {k: v for k, v in NO_DIFF.items() if k != "versatile_thermostat"}
    assert warn(ci, partial, base="qas", marker_ok=True) == {**ALL_FALSE, "vt": True}


def test_early_warnings_upstream_release_beside_a_good_marker_runs_that_warning(ci: Any) -> None:
    """An upstream release other than a pin, with a good marker → that warning runs, and the
    marker stays as the marker says (the selection does not read upstream)."""
    sel = ci.select(make_event(ci), CODE, True, None)
    assert sel.marker_ok is True
    one = {**NO_DIFF, "dashboard-sdk": True}
    assert warn(ci, one, marker_ok=sel.marker_ok) == {**ALL_FALSE, "dashboard_sdk": True}


# --- the command line ----------------------------------------------------------------------

ENV_NAMES = [
    "MARKER_OK",
    "MARKER_RUN",
    "MARKER_DIGEST_HA",
    "MARKER_DIGEST_HA_MINIMUM",
    "MARKER_PACKAGES_HA",
    "MARKER_PACKAGES_HA_MINIMUM",
    "MARKER_EVIDENCE_DATE",
    "ImageOS",
    "ImageVersion",
    "GITHUB_STEP_SUMMARY",
    "GH_TOKEN",
    "GITHUB_TOKEN",
]


@pytest.fixture
def env(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    """No step-environment variable of the job running these tests leaks into a command."""
    for name in ENV_NAMES:
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


class Out:
    def __init__(self, code: int, out: str, err: str) -> None:
        self.code = code
        self.text = out
        self.err = err
        self.lines = out.splitlines()
        self.values: dict[str, str] = {}
        for line in self.lines:
            name, sep, value = line.partition("=")
            assert sep == "=", f"not a name=value line: {line!r}"
            assert re.fullmatch(r"[a-z_]+", name), line
            assert name not in self.values, f"{name} printed twice"
            self.values[name] = value
            if value in ("True", "False", "TRUE", "FALSE"):
                raise AssertionError(f"booleans are lower case only: {line!r}")


def equals_form(argv: list[str]) -> list[str]:
    """`--name value` pairs as `--name=value`, as the workflow passes them: an empty value or
    one that begins with a dash is then still a value, never an option. The helpers build
    `name, value` pairs after the sub-command; a stray token stays as it is."""
    if not argv:
        return argv
    out = [argv[0]]
    rest = argv[1:]
    index = 0
    while index < len(rest):
        if rest[index].startswith("--") and "=" not in rest[index] and index + 1 < len(rest):
            out.append(f"{rest[index]}={rest[index + 1]}")
            index += 2
        else:
            out.append(rest[index])
            index += 1
    return out


def cli(ci: Any, capsys: pytest.CaptureFixture[str], argv: list[str], *, raw: bool = False) -> Out:
    capsys.readouterr()
    if not raw:
        argv = equals_form(argv)
    try:
        code = ci.main(argv)
    except SystemExit as exc:
        code = exc.code if isinstance(exc.code, int) else 1
    except Exception as exc:  # a crash: non-zero, never a pass
        code = 70
        print(f"crashed: {exc!r}", file=sys.stderr)
    captured = capsys.readouterr()
    return Out(code, captured.out, captured.err)


SELECT_KEYS = {
    "documents_only",
    "documents",
    "refused",
    "run",
    "marker_ok",
    "marker_run",
    "marker_evidence_date",
    "digest_ha",
    "digest_ha_minimum",
    "packages_ha",
    "packages_ha_minimum",
    "started",
}


def test_main_is_typed_as_the_interface_says(ci: Any, capsys: pytest.CaptureFixture[str]) -> None:
    """`main(argv)` returns an int and takes `None` for the process's arguments."""
    res = cli(
        ci,
        capsys,
        [
            "gate",
            "--selection-result",
            "success",
            "--documents-only",
            "false",
            "--documents",
            "false",
            "--refused",
            "false",
            "--run",
            "true",
        ],
    )
    assert isinstance(res.code, int)


@pytest.mark.parametrize(
    "argv",
    [
        [],
        ["bogus"],
        ["gate", "--nonsense", "x"],
        ["gate", "--selection-result"],
        ["select", "--event"],
    ],
    ids=repr,
)
def test_a_wrong_command_line_exits_2(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch, argv: list[str]
) -> None:
    """Negative: no sub-command, an unknown one, an unknown option or a missing value → argparse's
    exit 2, with nothing on standard output."""
    res = cli(ci, capsys, argv)
    assert res.code == 2
    assert res.text == ""


# -- gate --


def gate_argv(selection: str, which: str | None, **over: str) -> list[str]:
    flags = {k: ("true" if k == which else "false") for k in OUTPUT_NAMES}
    flags.update(over)
    return [
        "gate",
        "--selection-result",
        selection,
        "--documents-only",
        flags["documents_only"],
        "--documents",
        flags["documents"],
        "--refused",
        flags["refused"],
        "--run",
        flags["run"],
    ]


@pytest.mark.parametrize(
    ("which", "code"), [("documents_only", 0), ("documents", 0), ("run", 0), ("refused", 1)]
)
def test_cli_gate(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch, which: str, code: int
) -> None:
    """The gate prints `outcome=<which>`; exit 0 for documents_only, documents and run, 1 for
    refused."""
    res = cli(ci, capsys, gate_argv("success", which))
    assert res.lines == [f"outcome={which}"]
    assert res.code == code


@pytest.mark.parametrize(
    "argv",
    [
        gate_argv("failure", "run"),
        gate_argv("skipped", "documents_only"),
        gate_argv("failure", "documents"),
        gate_argv("success", None),
        gate_argv("success", "run", refused="true"),
        gate_argv("success", "run", documents_only="true", refused="true"),
        gate_argv("success", "run", documents="true"),
        gate_argv("success", "documents", documents_only="true"),
        gate_argv("success", "documents", refused="true"),
        gate_argv("success", "documents", documents="True"),
        gate_argv("success", "documents", documents="1"),
        gate_argv("success", "documents", documents=""),
        gate_argv("success", "run", run="True"),
        gate_argv("success", "run", run="1"),
        gate_argv("success", "run", run=""),
    ],
    ids=lambda a: " ".join(a[2:]),
)
def test_cli_gate_broken_exits_1(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch, argv: list[str]
) -> None:
    """Negative: a failed selection or outputs that are not exactly one `true` → `outcome=broken`
    and exit 1 (never a pass) — or a refusal of the command line itself (exit 2)."""
    res = cli(ci, capsys, argv)
    assert res.code in (1, 2)
    assert res.values.get("outcome", "broken") == "broken"


# -- verdict --


def verdict_argv(selection: str, which: str, **over: str) -> list[str]:
    results = {
        "parts": "success",
        "page": "success",
        "browser": "success",
        "ha": "success",
        "ha-minimum": "success",
        "documents": "skipped",  # as the workflow reports the job where the lane did not run
    }
    unknown = {k.replace("_", "-") for k in over} - set(results)
    assert not unknown, f"no such job here: {unknown}"
    results.update({k.replace("_", "-"): v for k, v in over.items()})
    flags = {k: ("true" if k == which else "false") for k in OUTPUT_NAMES}
    return [
        "verdict",
        "--selection-result",
        selection,
        "--documents-only",
        flags["documents_only"],
        "--documents",
        flags["documents"],
        "--refused",
        flags["refused"],
        "--run",
        flags["run"],
        "--parts-result",
        results["parts"],
        "--page-result",
        results["page"],
        "--browser-result",
        results["browser"],
        "--ha-result",
        results["ha"],
        "--ha-minimum-result",
        results["ha-minimum"],
        "--documents-result",
        results["documents"],
    ]


def test_cli_verdict_passes(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch
) -> None:
    """Positive: run with every job success, and documents only, exit 0; nothing on stdout."""
    for which in ("run", "documents_only"):
        res = cli(ci, capsys, verdict_argv("success", which))
        assert res.code == 0
        assert res.text == ""


def test_cli_verdict_passes_where_the_lane_passed(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch
) -> None:
    """Positive: `--documents=true` with `--documents-result=success`, the per-version jobs
    skipped as they are in the lane, exits 0 and prints nothing on standard output."""
    argv = verdict_argv(
        "success",
        "documents",
        documents="success",
        parts="skipped",
        page="skipped",
        browser="skipped",
        ha="skipped",
        ha_minimum="skipped",
    )
    res = cli(ci, capsys, argv)
    assert res.code == 0
    assert res.text == ""


@pytest.mark.parametrize("value", ["failure", "cancelled", "skipped", "", "Success"])
def test_cli_verdict_fails_unless_the_lane_succeeded(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch, value: str
) -> None:
    """Negative: the lane with its job anything but `success` → exit 1, even where every
    other job reports `success`."""
    res = cli(ci, capsys, verdict_argv("success", "documents", documents=value))
    assert res.code == 1


def test_cli_verdict_a_lane_success_never_stands_for_the_full_set(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch
) -> None:
    """Negative: `run` with one job failed fails whatever `--documents-result` says; refused with
    the lane's job at `success` fails."""
    res = cli(ci, capsys, verdict_argv("success", "run", documents="success", ha="failure"))
    assert res.code == 1
    assert cli(ci, capsys, verdict_argv("success", "refused", documents="success")).code == 1
    assert cli(ci, capsys, verdict_argv("success", "run", documents="success")).code == 0


@pytest.mark.parametrize("job", ["parts", "page", "browser", "ha", "ha_minimum"])
@pytest.mark.parametrize("value", ["failure", "skipped", "cancelled", ""])
def test_cli_verdict_fails_unless_every_job_succeeded(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch, job: str, value: str
) -> None:
    """Negative: with `run`, one job not success → exit 1 (the required check fails)."""
    res = cli(ci, capsys, verdict_argv("success", "run", **{job: value}))
    assert res.code == 1


def test_cli_verdict_fails_on_refusal_and_a_broken_selection(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch
) -> None:
    """Negative: refused, or a selection that failed, → exit 1."""
    assert cli(ci, capsys, verdict_argv("success", "refused")).code == 1
    assert cli(ci, capsys, verdict_argv("failure", "run")).code == 1
    assert cli(ci, capsys, verdict_argv("skipped", "documents_only")).code == 1
    assert cli(ci, capsys, verdict_argv("failure", "documents", documents="success")).code == 1


@pytest.mark.parametrize(
    "over",
    [
        {"documents_only": "true"},
        {"refused": "true"},
        {"run": "true"},
        {"documents": "false"},
        {"documents": ""},
        {"documents": "True"},
        {"documents": "1"},
    ],
    ids=repr,
)
def test_cli_verdict_fails_where_the_outputs_are_not_exactly_one_true(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch, over: dict[str, str]
) -> None:
    """Negative: the lane's flag beside another true one, or the lane's flag not exactly `true`,
    fails the check — the job's `success` is no excuse."""
    argv = verdict_argv("success", "documents", documents="success")
    for name, value in over.items():
        index = argv.index("--" + name.replace("_", "-")) + 1
        argv[index] = value
    assert cli(ci, capsys, argv).code in (1, 2)


# -- compare --


def freeze_file(tmp_path: Path, text: str | bytes, name: str = "freeze.txt") -> Path:
    path = tmp_path / name
    if isinstance(text, bytes):
        path.write_bytes(text)
    else:
        path.write_text(text, encoding="utf-8")
    return path


def marker_env(
    env: pytest.MonkeyPatch, *, ok: str = "true", run: str = str(RUN_ID), **over: str
) -> None:
    values = {
        "MARKER_OK": ok,
        "MARKER_RUN": run,
        "MARKER_DIGEST_HA": D1,
        "MARKER_DIGEST_HA_MINIMUM": D2,
        "MARKER_PACKAGES_HA": " ".join(sorted(LISTS["ha"])),
        "MARKER_PACKAGES_HA_MINIMUM": " ".join(sorted(LISTS["ha-minimum"])),
        "ImageOS": "ubuntu24",
        "ImageVersion": "20261215.1",
    }
    values.update(over)
    for name, value in values.items():
        env.setenv(name, value)


def compare_argv(freeze: Path, out_dir: Path, group: str = "ha", part: str = "core") -> list[str]:
    return [
        "compare",
        "--group",
        group,
        "--part",
        part,
        "--freeze",
        str(freeze),
        "--out-dir",
        str(out_dir),
    ]


def written(out_dir: Path) -> list[str]:
    return sorted(p.name for p in out_dir.iterdir()) if out_dir.exists() else []


def test_cli_compare_same_confirms_and_writes_the_confirmed_file(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Positive: marker_ok and the same packages (pip and comments aside) → `same=true` and a
    confirmed file naming the marker's run and digest; no installed file."""
    marker_env(env)
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    freeze = freeze_file(
        tmp_path, "# freeze\n" + listing(["Gamma_Delta==3.1+cpu", *LISTS["ha"][:2], "pip==25.0"])
    )
    res = cli(ci, capsys, compare_argv(freeze, out_dir))
    assert res.code == 0
    assert res.lines == ["same=true"]
    assert written(out_dir) == ["confirmed.ha-core"]
    body = json.loads((out_dir / "confirmed.ha-core").read_text(encoding="utf-8"))
    assert body["group"] == "ha"
    assert body["part"] == "core"
    assert body["marker_run"] == RUN_ID
    assert isinstance(body["marker_run"], int)
    assert body["digest"] == D1
    assert isinstance(body["python"], str)
    assert "ubuntu24" in body["image"]


def test_cli_compare_oldest_version_uses_its_own_digest(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Positive: group ha-minimum compares with MARKER_DIGEST_HA_MINIMUM."""
    marker_env(env)
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    res = cli(
        ci,
        capsys,
        compare_argv(
            freeze_file(tmp_path, listing(LISTS["ha-minimum"])), out_dir, "ha-minimum", LAST
        ),
    )
    assert res.lines == ["same=true"]
    assert written(out_dir) == [f"confirmed.ha-minimum-{LAST}"]


def test_cli_compare_without_a_marker_writes_the_installed_file(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Positive: no marker → `same=false`, and the installed file with its header, its sorted
    list without pip, and a digest that is the list's fingerprint."""
    marker_env(env, ok="false", run="", MARKER_DIGEST_HA="", MARKER_PACKAGES_HA="")
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    freeze = freeze_file(tmp_path, listing(["pip==25.0", "Gamma_Delta==3.1+cpu", *LISTS["ha"][:2]]))
    res = cli(ci, capsys, compare_argv(freeze, out_dir, "ha", "2"))
    assert res.code == 0
    assert res.lines == ["same=false"]
    assert written(out_dir) == ["installed.ha-2.txt"]
    lines = (out_dir / "installed.ha-2.txt").read_text(encoding="utf-8").splitlines()
    assert "# group: ha" in lines
    assert "# part: 2" in lines
    assert f"# digest: {D1}" in lines
    assert any(line.startswith("# python: ") for line in lines)
    assert any(line.startswith("# image: ") for line in lines)
    assert [line for line in lines if not line.startswith("#")] == sorted(LISTS["ha"])


def test_cli_compare_names_the_changed_packages_in_the_summary(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Positive: a job that tests although a marker exists prints which packages differ."""
    marker_env(env)
    summary = tmp_path / "summary.md"
    env.setenv("GITHUB_STEP_SUMMARY", str(summary))
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    changed = ["alpha==1.1", "beta==2.0.1", "zeta==1", "gamma-delta==3.1+cpu"]
    res = cli(ci, capsys, compare_argv(freeze_file(tmp_path, listing(changed)), out_dir))
    assert res.lines == ["same=false"]
    text = summary.read_text(encoding="utf-8")
    assert "alpha" in text
    assert "zeta" in text
    assert written(out_dir) == ["installed.ha-core.txt"]


def test_cli_compare_missing_image_is_unknown(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The runner's image variables missing → `unknown`, information only, no failure."""
    marker_env(env, ok="false")
    env.delenv("ImageOS")
    env.delenv("ImageVersion")
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    res = cli(ci, capsys, compare_argv(freeze_file(tmp_path, listing(LISTS["ha"])), out_dir))
    assert res.lines == ["same=false"]
    assert "# image: unknown" in (out_dir / "installed.ha-core.txt").read_text(encoding="utf-8")


def assert_no_confirmation(res: Out, out_dir: Path) -> None:
    assert "same=true" not in res.lines
    assert not [n for n in written(out_dir) if n.startswith("confirmed.")]
    if res.code == 0:
        assert res.lines == ["same=false"]


BAD_FREEZES = [
    pytest.param("", id="empty"),
    pytest.param("\n\n   \n", id="blank"),
    pytest.param("# only a comment\n", id="comments-only"),
    pytest.param("pip==25.0\n", id="only-pip"),
    pytest.param(listing([*LISTS["ha"], "-e /work/plugin"]), id="editable"),
    pytest.param(listing([*LISTS["ha"], "plugin @ https://example.invalid/p.whl"]), id="url"),
    pytest.param(listing([*LISTS["ha"], "extra>=1"]), id="range"),
    pytest.param(listing([*LISTS["ha"], "alpha==2.0"]), id="name-twice"),
    pytest.param(listing([*LISTS["ha"], "Foo_Bar==1", "foo-bar==2"]), id="name-twice-spelt-apart"),
    pytest.param(b"\xff\xfe\x00alpha==1.0\n", id="not-utf8"),
    pytest.param(listing(LISTS["ha-minimum"]), id="the-other-versions-list"),
    pytest.param(listing([*LISTS["ha"], "zeta==1"]), id="an-added-package"),
    pytest.param(listing(LISTS["ha"][:2]), id="a-removed-package"),
]


@pytest.mark.parametrize("text", BAD_FREEZES)
def test_cli_compare_a_freeze_that_does_not_match_never_confirms(
    ci: Any,
    capsys: pytest.CaptureFixture[str],
    env: pytest.MonkeyPatch,
    tmp_path: Path,
    text: str | bytes,
) -> None:
    """Negative: an unreadable or malformed freeze, or other packages → no `same=true` and no
    confirmed file (the job tests); the step does not fail on it."""
    marker_env(env)
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    res = cli(ci, capsys, compare_argv(freeze_file(tmp_path, text), out_dir))
    assert_no_confirmation(res, out_dir)
    if text in ("", "\n\n   \n", "# only a comment\n", "pip==25.0\n") or isinstance(text, bytes):
        assert not [n for n in written(out_dir) if n.startswith("installed.")]


def test_cli_compare_a_missing_freeze_never_confirms(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Negative: no freeze file at all (the freeze failed) → no confirmation, nothing written."""
    marker_env(env)
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    res = cli(ci, capsys, compare_argv(tmp_path / "nothing.txt", out_dir))
    assert_no_confirmation(res, out_dir)
    assert written(out_dir) == []


@pytest.mark.parametrize(
    "over",
    [
        {"ok": "false"},
        {"ok": ""},
        {"ok": "1"},
        {"ok": "yes"},
        {"ok": "maybe"},
        {"run": ""},
        {"run": "abc"},
        {"MARKER_DIGEST_HA": ""},
        {"MARKER_DIGEST_HA": D1.upper()},
        {"MARKER_DIGEST_HA": D1[:63]},
        {"MARKER_DIGEST_HA": "g" * 64},
        {"MARKER_DIGEST_HA": D2},
        {"MARKER_DIGEST_HA": "0" * 64},
    ],
    ids=repr,
)
def test_cli_compare_a_marker_that_does_not_hold_never_confirms(
    ci: Any,
    capsys: pytest.CaptureFixture[str],
    env: pytest.MonkeyPatch,
    tmp_path: Path,
    over: dict[str, str],
) -> None:
    """Negative: marker_ok not `true`, no or a bad run, or a missing, invalid or other digest in
    the environment (the digests swapped between versions) → `same=false`, no confirmed file."""
    marker_env(env, **over)
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    res = cli(ci, capsys, compare_argv(freeze_file(tmp_path, listing(LISTS["ha"])), out_dir))
    assert_no_confirmation(res, out_dir)


def test_cli_compare_no_marker_variables_at_all(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Negative: none of the MARKER_* variables set → `same=false`, the installed file written."""
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    res = cli(ci, capsys, compare_argv(freeze_file(tmp_path, listing(LISTS["ha"])), out_dir))
    assert res.code == 0
    assert res.lines == ["same=false"]
    assert written(out_dir) == ["installed.ha-core.txt"]


def test_cli_compare_swapped_digests_between_versions(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Negative: the marker's two digests swapped → each version's job finds its digest
    different and tests."""
    marker_env(env, MARKER_DIGEST_HA=D2, MARKER_DIGEST_HA_MINIMUM=D1)
    for group in GROUP_NAMES:
        out_dir = tmp_path / group
        out_dir.mkdir()
        freeze = freeze_file(tmp_path, listing(LISTS[group]), f"{group}.txt")
        res = cli(ci, capsys, compare_argv(freeze, out_dir, group))
        assert_no_confirmation(res, out_dir)


@pytest.mark.parametrize("part", DEALT)
def test_cli_compare_takes_the_dealt_parts(
    ci: Any,
    capsys: pytest.CaptureFixture[str],
    env: pytest.MonkeyPatch,
    tmp_path: Path,
    part: str,
) -> None:
    """Positive: each part dealt by `--part K/N`, the first and the last, is a part: the same
    packages confirm, the file names it."""
    marker_env(env)
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    res = cli(
        ci, capsys, compare_argv(freeze_file(tmp_path, listing(LISTS["ha"])), out_dir, part=part)
    )
    assert res.code == 0
    assert res.lines == ["same=true"]
    assert written(out_dir) == [f"confirmed.ha-{part}"]
    body = json.loads((out_dir / f"confirmed.ha-{part}").read_text(encoding="utf-8"))
    assert body["part"] == part


@pytest.mark.parametrize(
    "extra",
    [
        ["--group", "nope"],
        ["--part", "9"],
        ["--part", ""],
        ["--part", BEYOND],
        ["--part", "6"],  # a part of a larger count: no part here
        ["--part", "0"],
        ["--part", f"{COUNT}/{COUNT}"],
    ],
    ids=repr,
)
def test_cli_compare_an_unknown_group_or_part_never_confirms(
    ci: Any,
    capsys: pytest.CaptureFixture[str],
    env: pytest.MonkeyPatch,
    tmp_path: Path,
    extra: list[str],
) -> None:
    """Negative: a group or part outside the plan's → refused by the command line or no
    confirmation, and no confirmed file."""
    marker_env(env)
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    argv = compare_argv(freeze_file(tmp_path, listing(LISTS["ha"])), out_dir)
    argv += extra
    res = cli(ci, capsys, argv)
    assert "same=true" not in res.lines
    assert not [n for n in written(out_dir) if n.startswith("confirmed.")]


# -- gather --


def gather_argv(directory: Path, group: str = "ha", **over: str) -> list[str]:
    results = {"parts": "success", "page": "success", "browser": "success"}
    results.update(over)
    return [
        "gather",
        "--group",
        group,
        "--dir",
        str(directory),
        "--parts-result",
        results["parts"],
        "--page-result",
        results["page"],
        "--browser-result",
        results["browser"],
    ]


def put_dir(directory: Path, files: Mapping[str, str | None]) -> Path:
    directory.mkdir(exist_ok=True)
    for name, text in files.items():
        if text is not None:
            (directory / name).write_text(text, encoding="utf-8")
    return directory


def test_cli_gather_tested(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Positive: every part's coverage file and its record (read under its name, in the folder)
    → `case=tested`, exit 0."""
    marker_env(env, ok="false")
    res = cli(ci, capsys, gather_argv(put_dir(tmp_path / "d", coverage_files("ha"))))
    assert res.lines == ["case=tested"]
    assert res.code == 0


@pytest.mark.parametrize(
    "mutate",
    [
        pytest.param(drop_record(LAST), id="the-last-record-missing"),
        pytest.param(every_record(spec=lambda p: f"{p}/{SHORT}"), id="n-one-fewer"),
        pytest.param(every_record(spec=lambda p: f"{p}/{LONG}"), id="n-one-more"),
        pytest.param(one_record_with(LAST, spec=f"{LAST}/{LONG}"), id="n-one-more-in-one"),
        pytest.param(swap_records(FIRST, LAST), id="k-swapped"),
        pytest.param(one_record_with(FIRST, kept=KEPT_FIRST + 1), id="kept-adding-up-to-more"),
        pytest.param(one_record_with(LAST, collected=COLLECTED - 1), id="collected-differs"),
        pytest.param(a_run_at_one_fewer, id="a-run-at-one-fewer-only"),
    ],
)
def test_cli_gather_a_bad_record_exits_1(
    ci: Any,
    capsys: pytest.CaptureFixture[str],
    env: pytest.MonkeyPatch,
    tmp_path: Path,
    mutate: Callable[..., Any],
) -> None:
    """Negative: the records in the folder do not prove every test ran once → failed, exit 1,
    with a reason on standard error."""
    marker_env(env, ok="false")
    files = coverage_files("ha")
    mutate(files)
    assert files != coverage_files("ha")  # the altered set differs from the good one
    res = cli(ci, capsys, gather_argv(put_dir(tmp_path / "d", files)))
    assert res.lines == ["case=failed"]
    assert res.code == 1
    assert res.err.strip()


def test_cli_gather_an_unreadable_record_exits_1(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Negative: a record that is not valid UTF-8, or a folder in its place → failed, exit 1."""
    marker_env(env, ok="false")
    directory = put_dir(tmp_path / "d", coverage_files("ha"))
    (directory / record_name("ha", FIRST)).write_bytes(b"\xff\xfe\x00")
    res = cli(ci, capsys, gather_argv(directory))
    assert res.lines == ["case=failed"]
    assert res.code == 1
    other = put_dir(tmp_path / "e", coverage_files("ha"))
    (other / record_name("ha", LAST)).unlink()
    (other / record_name("ha", LAST)).mkdir()
    res = cli(ci, capsys, gather_argv(other))
    assert res.values.get("case", "failed") == "failed"
    assert res.code != 0


def test_cli_gather_confirmed(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Positive: every part's confirmed file naming the marker, marker_ok → `case=confirmed`,
    exit 0."""
    marker_env(env)
    res = cli(ci, capsys, gather_argv(put_dir(tmp_path / "d", confirmed_files("ha"))))
    assert res.lines == ["case=confirmed"]
    assert res.code == 0


def test_cli_gather_the_oldest_version(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Positive: the second group reads MARKER_DIGEST_HA_MINIMUM."""
    marker_env(env)
    files = confirmed_files("ha-minimum")
    res = cli(ci, capsys, gather_argv(put_dir(tmp_path / "d", files), "ha-minimum"))
    assert res.lines == ["case=confirmed"]


def test_cli_gather_mixed_exits_1(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Negative: some parts tested and some confirmed → `case=mixed`, exit 1, re-run advised."""
    marker_env(env)
    kinds = {**dict.fromkeys(PART_NAMES, "confirmed"), "core": "tested"}
    res = cli(ci, capsys, gather_argv(put_dir(tmp_path / "d", part_files("ha", kinds))))
    assert res.lines == ["case=mixed"]
    assert res.code == 1
    assert "re-run all jobs" in res.err


@pytest.mark.parametrize("job", ["parts", "page", "browser"])
@pytest.mark.parametrize("kind", ["tested", "confirmed"])
def test_cli_gather_a_result_not_success_exits_1(
    ci: Any,
    capsys: pytest.CaptureFixture[str],
    env: pytest.MonkeyPatch,
    tmp_path: Path,
    job: str,
    kind: str,
) -> None:
    """Negative: a failed parts, page or browser job with every part's files in place → failed,
    exit 1."""
    marker_env(env)
    files = coverage_files("ha") if kind == "tested" else confirmed_files("ha")
    res = cli(ci, capsys, gather_argv(put_dir(tmp_path / "d", files), **{job: "failure"}))
    assert res.lines == ["case=failed"]
    assert res.code == 1


def test_cli_gather_confirmed_without_the_marker_exits_1(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Negative: every part's confirmed file and marker_ok false → failed, exit 1."""
    marker_env(env, ok="false")
    res = cli(ci, capsys, gather_argv(put_dir(tmp_path / "d", confirmed_files("ha"))))
    assert res.lines == ["case=failed"]
    assert res.code == 1


def test_cli_gather_confirmed_naming_another_run_or_digest_exits_1(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Negative: the files name another run, or the other version's digest → failed."""
    marker_env(env, run=str(RUN_ID + 1))
    res = cli(ci, capsys, gather_argv(put_dir(tmp_path / "a", confirmed_files("ha"))))
    assert res.lines == ["case=failed"]
    marker_env(env, MARKER_DIGEST_HA=D2)
    res = cli(ci, capsys, gather_argv(put_dir(tmp_path / "b", confirmed_files("ha"))))
    assert res.lines == ["case=failed"]
    assert res.code == 1


def test_cli_gather_an_unreadable_confirmed_file_exits_1(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Negative: a confirmed file that is not valid UTF-8 reads as unreadable → failed, 1."""
    marker_env(env)
    directory = put_dir(tmp_path / "d", confirmed_files("ha"))
    (directory / "confirmed.ha-2").write_bytes(b"\xff\xfe\x00")
    res = cli(ci, capsys, gather_argv(directory))
    assert res.lines == ["case=failed"]
    assert res.code == 1


def test_cli_gather_an_empty_or_missing_folder_exits_1(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Negative: no downloaded files, or no folder → never tested or confirmed; exit non-zero."""
    marker_env(env)
    (tmp_path / "empty").mkdir()
    for folder in (tmp_path / "empty", tmp_path / "missing"):
        res = cli(ci, capsys, gather_argv(folder))
        assert res.code != 0
        assert res.values.get("case", "failed") == "failed"


def test_cli_gather_files_of_the_other_version_exit_1(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Negative: a folder holding the other version's files (a wrong download pattern) → failed."""
    marker_env(env)
    files = {**coverage_files("ha"), **coverage_files("ha-minimum")}
    res = cli(ci, capsys, gather_argv(put_dir(tmp_path / "d", files)))
    assert res.lines == ["case=failed"]
    assert res.code == 1


# -- write-marker --


def write_marker_argv(directory: Path, out: Path, **over: str) -> list[str]:
    values = {
        "tree": TREE,
        "commit": COMMIT,
        "run-id": "901",
        "run-attempt": "1",
        "event": "pull_request",
        "run-date": ts(NOW),
        "parts-result": "success",
        "page-result": "success",
        "browser-result": "success",
        "ha-result": "success",
        "ha-minimum-result": "success",
        "verdict-result": "success",
    }
    values.update({k.replace("_", "-"): v for k, v in over.items()})
    argv = ["write-marker", "--dir", str(directory), "--out", str(out)]
    for name, value in values.items():
        argv += [f"--{name}", value]
    return argv


def test_cli_write_marker_writes_the_marker(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Positive: every job tested and passed → the file, `written=true`, exit 0."""
    env.setenv("MARKER_OK", "false")
    out = tmp_path / "marker.json"
    res = cli(ci, capsys, write_marker_argv(put_dir(tmp_path / "d", both_groups_tested()), out))
    assert res.code == 0
    assert res.lines == ["written=true"]
    marker = json.loads(out.read_text(encoding="utf-8"))
    assert marker["version"] == 1
    assert marker["tree"] == TREE
    assert marker["run_id"] == 901
    assert marker["run_attempt"] == 1
    assert marker["evidence_date"] == ts(NOW)
    assert marker["groups"]["ha"]["digest"] == D1
    assert marker["groups"]["ha-minimum"]["digest"] == D2


def test_cli_write_marker_carries_the_accepted_evidence_date(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Positive: with a marker accepted, the evidence date is MARKER_EVIDENCE_DATE."""
    marker_env(env, MARKER_EVIDENCE_DATE=ts(EVIDENCE))
    out = tmp_path / "marker.json"
    res = cli(ci, capsys, write_marker_argv(put_dir(tmp_path / "d", both_groups_tested()), out))
    assert res.lines == ["written=true"]
    assert json.loads(out.read_text(encoding="utf-8"))["evidence_date"] == ts(EVIDENCE)


def assert_not_written(res: Out, out: Path) -> None:
    assert res.code == 0, "no marker is a cost, not a failure"
    assert res.lines == ["written=false"]
    assert not out.exists()


def test_cli_write_marker_a_confirmed_file_writes_none(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Negative: a confirmed file among the downloaded ones → no marker, exit 0."""
    env.setenv("MARKER_OK", "false")
    files = both_groups_tested()
    files["confirmed.ha-core"] = confirmed_text("ha", "core")
    files.pop("coverage.ha-core")
    out = tmp_path / "marker.json"
    assert_not_written(cli(ci, capsys, write_marker_argv(put_dir(tmp_path / "d", files), out)), out)


@pytest.mark.parametrize("job", [*VERDICT_JOBS, "verdict"])
def test_cli_write_marker_a_job_not_success_writes_none(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch, tmp_path: Path, job: str
) -> None:
    """Negative: any one of the six results not success → no marker, exit 0."""
    env.setenv("MARKER_OK", "false")
    out = tmp_path / "marker.json"
    argv = write_marker_argv(
        put_dir(tmp_path / "d", both_groups_tested()), out, **{f"{job}-result": "failure"}
    )
    assert_not_written(cli(ci, capsys, argv), out)


@pytest.mark.parametrize("evidence", ["", "not a date", "2026-12-20", "2026-12-20T10:00:00+00:00"])
def test_cli_write_marker_confirmed_without_a_usable_evidence_date_writes_none(
    ci: Any,
    capsys: pytest.CaptureFixture[str],
    env: pytest.MonkeyPatch,
    tmp_path: Path,
    evidence: str,
) -> None:
    """Negative: a marker accepted but its evidence date empty or malformed → no marker."""
    marker_env(env, MARKER_EVIDENCE_DATE=evidence)
    out = tmp_path / "marker.json"
    assert_not_written(
        cli(ci, capsys, write_marker_argv(put_dir(tmp_path / "d", both_groups_tested()), out)), out
    )


def test_cli_write_marker_without_the_files_writes_none(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Negative: an empty or missing download folder, or one version's files only → no marker."""
    env.setenv("MARKER_OK", "false")
    (tmp_path / "empty").mkdir()
    for index, folder in enumerate([tmp_path / "empty", tmp_path / "missing"]):
        out = tmp_path / f"m{index}.json"
        assert_not_written(cli(ci, capsys, write_marker_argv(folder, out)), out)
    out = tmp_path / "one.json"
    assert_not_written(
        cli(ci, capsys, write_marker_argv(put_dir(tmp_path / "half", coverage_files("ha")), out)),
        out,
    )


def test_cli_write_marker_a_bad_run_date_writes_none(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Negative: the run date is not a date → no marker, exit 0."""
    env.setenv("MARKER_OK", "false")
    out = tmp_path / "marker.json"
    argv = write_marker_argv(put_dir(tmp_path / "d", both_groups_tested()), out, run_date="soon")
    assert_not_written(cli(ci, capsys, argv), out)


def test_cli_write_marker_digests_that_differ_within_a_version_write_none(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Negative: one part of a version installed another list → no marker."""
    env.setenv("MARKER_OK", "false")
    files = both_groups_tested()
    files[f"installed.ha-{FIRST}.txt"] = installed_text("ha", FIRST, [*LISTS["ha"], "zeta==9"])
    out = tmp_path / "marker.json"
    assert_not_written(cli(ci, capsys, write_marker_argv(put_dir(tmp_path / "d", files), out)), out)


@pytest.mark.parametrize(
    "edit",
    [
        pytest.param(lambda f: f.pop(record_name("ha", LAST)), id="the-last-record-missing"),
        pytest.param(
            lambda f: f.update(
                {record_name("ha-minimum", p): record_text(p, spec=f"{p}/{SHORT}") for p in DEALT}
            ),
            id="n-one-fewer",
        ),
        pytest.param(
            lambda f: f.update(
                {record_name("ha", p): record_text(p, spec=f"{p}/{LONG}") for p in DEALT}
            ),
            id="n-one-more",
        ),
        pytest.param(
            lambda f: f.update({record_name("ha", LAST): record_text(LAST, spec=f"{LAST}/{LONG}")}),
            id="n-one-more-in-one-record",
        ),
        pytest.param(
            lambda f: f.update({record_name("ha", FIRST): record_text(FIRST, kept=0)}),
            id="kept-not-adding-up",
        ),
        pytest.param(
            lambda f: f.update(
                {
                    record_name("ha", FIRST): f.get(record_name("ha", LAST)),
                    record_name("ha", LAST): f.get(record_name("ha", FIRST)),
                }
            ),
            id="two-records-swapped",
        ),
    ],
)
def test_cli_write_marker_a_record_that_does_not_hold_writes_none(
    ci: Any,
    capsys: pytest.CaptureFixture[str],
    env: pytest.MonkeyPatch,
    tmp_path: Path,
    edit: Callable[[dict[str, Any]], Any],
) -> None:
    """Negative: in the folder the marker's writer reads, a record missing, N too small or too
    large, or kept not adding up → no marker, exit 0."""
    env.setenv("MARKER_OK", "false")
    files = both_groups_tested()
    edit(files)
    assert files != both_groups_tested()  # the altered set differs from the good one
    out = tmp_path / "marker.json"
    assert_not_written(cli(ci, capsys, write_marker_argv(put_dir(tmp_path / "d", files), out)), out)


# -- split, check-record (the parts' K/N from one place, and its record checked) --


class Raw:
    def __init__(self, code: int, out: str, err: str) -> None:
        self.code = code
        self.text = out
        self.err = err


def raw_cli(ci: Any, capsys: pytest.CaptureFixture[str], argv: list[str]) -> Raw:
    """As `cli`, for the two commands whose standard output is not `name=value` lines."""
    capsys.readouterr()
    try:
        code = ci.main(equals_form(argv))
    except SystemExit as exc:
        code = exc.code if isinstance(exc.code, int) else 1
    except Exception as exc:  # a crash: non-zero, never a pass
        code = 70
        print(f"crashed: {exc!r}", file=sys.stderr)
    captured = capsys.readouterr()
    return Raw(code, captured.out, captured.err)


@pytest.mark.parametrize("part", DEALT)
def test_cli_split_prints_k_of_the_count(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch, part: str
) -> None:
    """Positive: `split --part=K` prints `K/N` and a line end, N the number of parts beside the
    core, and exits 0."""
    res = raw_cli(ci, capsys, ["split", "--part", part])
    assert res.code == 0, res.err
    assert res.text == f"{part}/{len(DEALT)}\n"
    assert res.text == f"{part}/{len(ci.PARTS) - 1}\n"


@pytest.mark.parametrize(
    "part",
    ["core", "0", BEYOND, "", "9", "6", f"{FIRST}/{COUNT}", "01", " 1", "1 ", "-1", "a", "CORE"],
)
def test_cli_split_refuses_the_core_and_unknown_parts(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch, part: str
) -> None:
    """Negative: the core part, an empty value or a part PARTS does not hold → nothing on
    standard output (so the step's `--part "$part"` gets no K/N) and a non-zero exit."""
    res = raw_cli(ci, capsys, ["split", "--part", part])
    assert res.code != 0
    assert res.text == ""


@pytest.mark.parametrize(
    "argv",
    [["split"], ["split", "--part"], ["split", "--part=1", "--part-count=6"]],
    ids=repr,
)
def test_cli_split_a_wrong_command_line_prints_nothing(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch, argv: list[str]
) -> None:
    capsys.readouterr()
    try:
        code = ci.main(argv)
    except SystemExit as exc:
        code = exc.code if isinstance(exc.code, int) else 1
    assert code != 0
    assert capsys.readouterr().out == ""


def test_split_runs_as_a_program_as_the_tests_step_calls_it(tmp_path: Path) -> None:
    """`part="$(python scripts/ci_select.py split --part="$PART")"`: the last part prints
    `N/N`; the core prints nothing and exits non-zero, so `set -e` stops the step."""
    clean = {k: v for k, v in os.environ.items() if k not in ENV_NAMES}

    def run(part: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(SCRIPT), "split", f"--part={part}"],
            capture_output=True,
            text=True,
            env=clean,
            timeout=60,
            check=False,
            cwd=tmp_path,
        )

    good = run(LAST)
    assert good.returncode == 0, good.stderr
    assert good.stdout == f"{LAST}/{COUNT}\n"
    for part in ("core", BEYOND, ""):
        bad = run(part)
        assert bad.returncode != 0, part
        assert bad.stdout == "", part


def check_record(
    ci: Any, capsys: pytest.CaptureFixture[str], tmp_path: Path, part: str, text: str | bytes | None
) -> Raw:
    path = tmp_path / "record.json"
    if isinstance(text, bytes):
        path.write_bytes(text)
    elif text is not None:
        path.write_text(text, encoding="utf-8")
    return raw_cli(ci, capsys, ["check-record", "--part", part, "--record", str(path)])


@pytest.mark.parametrize("part", DEALT)
def test_cli_check_record_passes_a_good_record(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch, tmp_path: Path, part: str
) -> None:
    """Positive: the record names this part of N and keeps at least one test → exit 0."""
    res = check_record(ci, capsys, tmp_path, part, record_text(part))
    assert res.code == 0, res.err


BAD_SINGLE_RECORDS = [
    pytest.param(FIRST, record_text(FIRST, spec=f"{FIRST}/{SHORT}"), id="n-one-fewer"),
    pytest.param(LAST, record_text(LAST, spec=f"{LAST}/{SHORT}"), id="the-last-part-of-one-fewer"),
    pytest.param(FIRST, record_text(FIRST, spec=f"{FIRST}/{LONG}"), id="n-one-more"),
    pytest.param(FIRST, record_text(FIRST, spec=f"{FIRST}/0", kept=0), id="n-zero"),
    pytest.param(FIRST, record_text(LAST), id="k-of-another-part"),
    pytest.param(FIRST, record_text(FIRST, spec=FIRST), id="part-without-n"),
    pytest.param(FIRST, record_text(FIRST, spec=int(FIRST)), id="part-a-number"),
    pytest.param(FIRST, record_text(FIRST, spec=f" {SPEC}"), id="part-with-a-space"),
    pytest.param(FIRST, record_text(FIRST, kept=0), id="no-test-kept"),
    pytest.param(FIRST, record_text(FIRST, collected=0, kept=0), id="nothing-collected"),
    pytest.param(FIRST, record_text(FIRST, kept=-1), id="kept-negative"),
    pytest.param(FIRST, record_text(FIRST, kept=COLLECTED + 1), id="kept-more-than-collected"),
    pytest.param(FIRST, record_text(FIRST, kept=str(KEPT_FIRST)), id="kept-as-text"),
    pytest.param(FIRST, record_text(FIRST, kept=True), id="kept-as-true"),
    pytest.param(FIRST, record_text(FIRST, kept=float(KEPT_FIRST)), id="kept-as-a-float"),
    pytest.param(FIRST, record_text(FIRST, stale=True), id="an-extra-key"),
    pytest.param(
        FIRST,
        f'{{"part": "{LAST}/{COUNT}", "part": "{SPEC}", "collected": {COLLECTED}, '
        f'"kept": {KEPT_FIRST}}}',
        id="part-twice",
    ),
    pytest.param(
        FIRST,
        f'{{"part": "{SPEC}", "collected": {COLLECTED + 1}, "collected": {COLLECTED}, '
        f'"kept": {KEPT_FIRST}}}',
        id="collected-twice",
    ),
    pytest.param(FIRST, record_text(FIRST, collected=None), id="collected-null"),
    pytest.param(
        FIRST, f'{{"part": "{SPEC}", "collected": NaN, "kept": {KEPT_FIRST}}}', id="collected-nan"
    ),
    pytest.param(
        FIRST, f'{{"part": "{SPEC}", "collected": {COLLECTED}, "kept": NaN}}', id="kept-nan"
    ),
    pytest.param(FIRST, json.dumps({"part": SPEC, "collected": COLLECTED}), id="no-kept"),
    pytest.param(FIRST, json.dumps({"collected": COLLECTED, "kept": KEPT_FIRST}), id="no-part"),
    pytest.param(FIRST, None, id="missing"),
    pytest.param(FIRST, "", id="empty"),
    pytest.param(FIRST, "not json", id="not-json"),
    pytest.param(FIRST, "{", id="cut"),
    pytest.param(FIRST, "[1, 2]", id="a-list"),
    pytest.param(FIRST, "null", id="null"),
    pytest.param(FIRST, b"\xff\xfe\x00", id="not-utf8"),
]


def test_every_bad_single_record_differs_from_the_good_one() -> None:
    """With fewer parts a case written for a larger count could be the good record by accident: no
    bad record equals the good record of the part it is checked for."""
    for case in BAD_SINGLE_RECORDS:
        part, text = case.values
        assert text != record_text(part), case.id


@pytest.mark.parametrize(("part", "text"), BAD_SINGLE_RECORDS)
def test_cli_check_record_fails_a_record_that_does_not_hold(
    ci: Any,
    capsys: pytest.CaptureFixture[str],
    env: pytest.MonkeyPatch,
    tmp_path: Path,
    part: str,
    text: str | bytes | None,
) -> None:
    """Negative: N one fewer, zero or one more, K wrong, no test kept, a count of the wrong type,
    NaN or out of range, a missing or unreadable record → the early warning's job fails (exit
    1), saying why on standard error."""
    res = check_record(ci, capsys, tmp_path, part, text)
    assert res.code == 1, (res.code, res.err)
    assert res.err.strip()


def test_cli_check_record_a_folder_in_the_records_place_fails(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    (tmp_path / "record.json").mkdir()
    res = raw_cli(
        ci, capsys, ["check-record", "--part", "1", "--record", str(tmp_path / "record.json")]
    )
    assert res.code != 0


@pytest.mark.parametrize("part", ["core", BEYOND, "0", "", f"{FIRST}/{COUNT}", "6", "9"])
def test_cli_check_record_refuses_the_core_and_unknown_parts(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch, tmp_path: Path, part: str
) -> None:
    """Negative: asked for the core, an empty value or a part PARTS does not hold, even beside a
    record that is good for part 1 → never exit 0."""
    res = check_record(ci, capsys, tmp_path, part, record_text("1"))
    assert res.code != 0


# -- the texts --

_COUNTED = re.compile(
    r"\b(?:two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fourteen|twenty|[0-9]+)"
    r"\s+(?:\w+\s+)?(?:parts?|files|Python jobs)\b"
    r"|\bpart\s+[0-9]+\s+of\s+[0-9]+",
    re.IGNORECASE,
)


@pytest.mark.parametrize(
    "text",
    [
        "all five parts tested",
        "the five parts installed different packages",
        "the five confirmed files of this group",
        "all ten Python jobs tested",
        "part 2 of 6",
        "the 6 parts",
    ],
)
def test_the_texts_check_finds_a_count(text: str) -> None:
    assert _COUNTED.search(text)


def test_no_message_of_the_script_names_a_number_of_parts() -> None:
    """No message, docstring or other text of the script counts
    the parts, their files or the Python jobs, so that a later change of the count touches only
    PARTS and the matrices."""
    found = [
        node.value
        for node in ast.walk(script_tree())
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and _COUNTED.search(node.value)
    ]
    for node in ast.walk(script_tree()):
        if isinstance(node, ast.JoinedStr):
            text = "".join(v.value for v in node.values if isinstance(v, ast.Constant))
            if _COUNTED.search(text):
                found.append(text)
    assert found == []


# -- pick, select --


def real_now() -> dt.datetime:
    return dt.datetime.now(UTC).replace(microsecond=0)


def write_world(
    tmp_path: Path,
    tree: str,
    *,
    marker: Any = MISSING,
    entry_over: Callable[[dict[str, Any]], None] | None = None,
    run_over: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, str]:
    """The lookup's, the runs' and the download's files for a marker made minutes ago."""
    now = real_now()
    created, evidence = now - dt.timedelta(minutes=5), now - dt.timedelta(minutes=10)
    entry = good_entry(tree=tree, created=created)
    run = good_run()
    if entry_over is not None:
        entry_over(entry)
    if run_over is not None:
        run_over(run)
    runs = tmp_path / "runs"
    runs.mkdir(exist_ok=True)
    (runs / f"run-{RUN_ID}.json").write_text(json.dumps(run), encoding="utf-8")
    artifacts = tmp_path / "artifacts.json"
    artifacts.write_text(json.dumps({"total_count": 1, "artifacts": [entry]}), encoding="utf-8")
    body = (
        good_marker(tree=tree, created=created, evidence=evidence) if marker is MISSING else marker
    )
    marker_file = tmp_path / "marker.json"
    marker_file.write_text(body if isinstance(body, str) else json.dumps(body), encoding="utf-8")
    return {
        "artifacts": str(artifacts),
        "runs": str(runs),
        "marker": str(marker_file),
        "evidence": ts(evidence),
    }


def pick_argv(files: Mapping[str, str], tree: str = TREE, repo_id: int = REPO_ID) -> list[str]:
    return [
        "pick",
        "--artifacts",
        files["artifacts"],
        "--runs",
        files["runs"],
        "--repository-id",
        str(repo_id),
        "--tree",
        tree,
    ]


def test_cli_pick_names_the_run_of_a_good_marker(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Positive: a good marker → `marker_run=<run>`, exit 0."""
    res = cli(ci, capsys, pick_argv(write_world(tmp_path, TREE)))
    assert res.lines == [f"marker_run={RUN_ID}"]
    assert res.code == 0


def test_cli_pick_prints_an_empty_value_where_none_passes(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Negative: another tree, another repository, an expired marker, a fork's run or a run of
    another workflow → `marker_run=` (nothing is downloaded), exit 0."""
    files = write_world(tmp_path, TREE)
    for argv in (pick_argv(files, tree=OTHER_TREE), pick_argv(files, repo_id=FORK_ID)):
        res = cli(ci, capsys, argv)
        assert res.lines == ["marker_run="]
        assert res.code == 0
    cases = {
        "expired": {"entry_over": lambda e: e.__setitem__("expired", True)},
        "fork": {
            "entry_over": lambda e: e["workflow_run"].__setitem__("head_repository_id", FORK_ID)
        },
        "other-workflow": {"run_over": lambda r: r.__setitem__("path", ".github/workflows/x.yml")},
        "old-attempt-run": {"run_over": lambda r: r.pop("run_attempt")},
    }
    for name, over in cases.items():
        folder = tmp_path / name
        folder.mkdir()
        res = cli(ci, capsys, pick_argv(write_world(folder, TREE, **over)))
        assert res.lines == ["marker_run="], name
        assert res.code == 0


@pytest.mark.parametrize("kind", ["missing", "empty", "not-json", "a-list", "null"])
def test_cli_pick_a_lookup_file_it_cannot_read_gives_none(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch, tmp_path: Path, kind: str
) -> None:
    """Negative: the lookup's file missing or empty (API error, rate limit, missing token) or not
    JSON → `marker_run=`, exit 0."""
    files = write_world(tmp_path, TREE)
    target = Path(files["artifacts"])
    if kind == "missing":
        target.unlink()
    else:
        target.write_text({"empty": "", "not-json": "<html>", "a-list": "[]", "null": "null"}[kind])
    res = cli(ci, capsys, pick_argv(files))
    assert res.lines == ["marker_run="]
    assert res.code == 0


@pytest.mark.parametrize("kind", ["no-folder", "empty-folder", "not-json", "wrong-run-file"])
def test_cli_pick_runs_it_cannot_read_give_none(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch, tmp_path: Path, kind: str
) -> None:
    """Negative: the run's document missing, unreadable, or filed under another run's name
    → `marker_run=`."""
    files = write_world(tmp_path, TREE)
    runs = Path(files["runs"])
    document = runs / f"run-{RUN_ID}.json"
    if kind == "no-folder":
        shutil.rmtree(runs)
    elif kind == "empty-folder":
        document.unlink()
    elif kind == "not-json":
        document.write_text("{")
    else:
        document.rename(runs / f"run-{RUN_ID + 1}.json")
    res = cli(ci, capsys, pick_argv(files))
    assert res.lines == ["marker_run="]
    assert res.code == 0


@pytest.fixture
def repo_factory(tmp_path: Path) -> Callable[..., tuple[Path, str, str]]:
    """Makes a small repository: a base commit and one change; returns (repo, base sha, tree)."""

    def run_git(repo: Path, *args: str) -> str:
        done = subprocess.run(
            [
                "git",
                "-c",
                "user.name=Test",
                "-c",
                "user.email=test@example.invalid",
                "-c",
                "commit.gpgsign=false",
                *args,
            ],
            cwd=repo,
            capture_output=True,
            text=True,
            timeout=60,
            check=True,
        )
        return done.stdout.strip()

    def make(change: str, name: str = "repo") -> tuple[Path, str, str]:
        repo = tmp_path / name
        repo.mkdir()
        base = {
            "custom_components/x.py": "print(1)\n" * 20,
            "docs/en/development/plan.md": "plan\n" * 20,
            "README.md": "readme\n",
            "docs/en/user-guide/guide.md": "guide\n",
            "docs/images/a.png": "picture a\n",
            "docs/images/b.png": "picture b\n",
        }
        for path, text in base.items():
            (repo / path).parent.mkdir(parents=True, exist_ok=True)
            (repo / path).write_text(text, encoding="utf-8")
        run_git(repo, "init", "-q", "-b", "main")
        run_git(repo, "add", "-A")
        run_git(repo, "commit", "-q", "-m", "base")
        base_sha = run_git(repo, "rev-parse", "HEAD")
        if change == "code":
            (repo / "custom_components/x.py").write_text("print(2)\n", encoding="utf-8")
        elif change == "docs":
            (repo / "docs/images/a.png").write_text("new picture a\n", encoding="utf-8")
            (repo / "docs/images/b.png").write_text("new picture b\n", encoding="utf-8")
        elif change == "plan":
            (repo / "docs/en/development/plan.md").write_text("new plan\n", encoding="utf-8")
        elif change == "readme":
            (repo / "README.md").write_text("new readme\n", encoding="utf-8")
        elif change == "picture-and-readme":
            (repo / "docs/images/a.png").write_text("new picture a\n", encoding="utf-8")
            (repo / "README.md").write_text("new readme\n", encoding="utf-8")
        elif change == "guide":
            (repo / "docs/en/user-guide/guide.md").write_text("new guide\n", encoding="utf-8")
        elif change == "changelog":
            (repo / "CHANGELOG.md").write_text("changes\n", encoding="utf-8")
        elif change == "code-to-docs":
            run_git(repo, "mv", "custom_components/x.py", "docs/images/moved.png")
        elif change == "delete-code":
            run_git(repo, "rm", "-q", "custom_components/x.py")
        elif change == "docs-and-code":
            # A file no test reads (a picture) beside code: the code alone runs the tests.
            (repo / "docs/images/a.png").write_text("new picture a\n", encoding="utf-8")
            (repo / "custom_components/x.py").write_text("print(3)\n", encoding="utf-8")
        elif change == "add-picture-and-code":
            (repo / "docs/images/new.png").write_text("new picture\n", encoding="utf-8")
            (repo / "custom_components/x.py").write_text("print(3)\n", encoding="utf-8")
        elif change == "add-picture":
            (repo / "docs/images/new.png").write_text("new picture\n", encoding="utf-8")
        elif change == "add-nested-picture":
            (repo / "docs/images/boiler").mkdir()
            (repo / "docs/images/boiler/new.webp").write_text("new picture\n", encoding="utf-8")
        elif change == "delete-picture":
            run_git(repo, "rm", "-q", "docs/images/a.png")
        elif change == "delete-all-pictures":
            run_git(repo, "rm", "-q", "docs/images/a.png", "docs/images/b.png")
        elif change == "rename-picture":
            run_git(repo, "mv", "docs/images/a.png", "docs/images/renamed.png")
        elif change == "rename-picture-to-code":
            run_git(repo, "mv", "docs/images/a.png", "custom_components/y.py")
        elif change == "rename-plan-to-picture":
            run_git(repo, "mv", "docs/en/development/plan.md", "docs/images/plan.png")
        elif change == "delete-and-add-picture":
            run_git(repo, "rm", "-q", "docs/images/a.png")
            (repo / "docs/images/new.png").write_text("new picture\n", encoding="utf-8")
        elif change == "delete-and-modify-picture":
            run_git(repo, "rm", "-q", "docs/images/a.png")
            (repo / "docs/images/b.png").write_text("new picture b\n", encoding="utf-8")
        elif change in ("picture-to-symlink", "picture-to-symlink-and-add-picture"):
            # A type change (git's status T): the tracked picture becomes a link to no file.
            (repo / "docs/images/a.png").unlink()
            try:
                (repo / "docs/images/a.png").symlink_to("missing-target.png")
            except OSError:
                pytest.skip("the filesystem keeps no symbolic links")
            if change.endswith("add-picture"):
                (repo / "docs/images/new.png").write_text("new picture\n", encoding="utf-8")
        elif change == "picture-to-folder":
            # The old name is gone; a folder of that name holds a picture of another name.
            (repo / "docs/images/a.png").unlink()
            (repo / "docs/images/a.png").mkdir()
            (repo / "docs/images/a.png/inner.png").write_text("inner\n", encoding="utf-8")
        elif change == "picture-mode-change":
            (repo / "docs/images/a.png").chmod(0o755)
            if not run_git(repo, "status", "--porcelain").strip():
                pytest.skip("the filesystem keeps no execute bit")
        elif change == "add-markdown-in-pictures-folder":
            (repo / "docs/images/README.md").write_text("about the pictures\n", encoding="utf-8")
        elif change == "add-picture-without-suffix":
            (repo / "docs/images/new").write_text("new picture\n", encoding="utf-8")
        elif change == "add-picture-and-markdown-in-pictures-folder":
            (repo / "docs/images/new.png").write_text("new picture\n", encoding="utf-8")
            (repo / "docs/images/README.md").write_text("about the pictures\n", encoding="utf-8")
        elif change == "add-document":
            (repo / "docs/en/new.md").write_text("a new document\n", encoding="utf-8")
        elif change == "add-nested-document":
            (repo / "docs/pl/specification/deeper").mkdir(parents=True)
            (repo / "docs/pl/specification/deeper/x.md").write_text("x\n", encoding="utf-8")
        elif change == "all-documents":
            (repo / "README.md").write_text("new readme\n", encoding="utf-8")
            (repo / "docs/en/development/plan.md").write_text("new plan\n", encoding="utf-8")
            (repo / "docs/en/user-guide/guide.md").write_text("new guide\n", encoding="utf-8")
            (repo / "CHANGELOG.md").write_text("changes\n", encoding="utf-8")
            (repo / "docs/images/a.png").write_text("new picture a\n", encoding="utf-8")
        elif change == "document-mode-change":
            (repo / "README.md").chmod(0o755)
            if not run_git(repo, "status", "--porcelain").strip():
                pytest.skip("the filesystem keeps no execute bit")
        elif change == "delete-document":
            run_git(repo, "rm", "-q", "README.md")
        elif change == "delete-document-and-edit-another":
            run_git(repo, "rm", "-q", "README.md")
            (repo / "docs/en/user-guide/guide.md").write_text("new guide\n", encoding="utf-8")
        elif change == "rename-document":
            run_git(repo, "mv", "README.md", "docs/en/readme-moved.md")
        elif change == "rename-document-in-its-folder":
            run_git(repo, "mv", "docs/en/user-guide/guide.md", "docs/en/user-guide/guide-new.md")
        elif change == "rename-document-to-picture":
            run_git(repo, "mv", "README.md", "docs/images/readme.png")
        elif change in ("document-to-symlink", "document-to-symlink-and-edit-another"):
            # A type change (git's status T): the tracked document becomes a link.
            (repo / "README.md").unlink()
            try:
                (repo / "README.md").symlink_to("docs/en/development/plan.md")
            except OSError:
                pytest.skip("the filesystem keeps no symbolic links")
            if change.endswith("another"):
                (repo / "docs/en/user-guide/guide.md").write_text("new guide\n", encoding="utf-8")
        elif change in (
            "add-symlink-document",
            "add-symlink-picture",
            "add-symlink-and-document",
            "add-symlink-in-the-root",
        ):
            # A link ADDED (mode 120000) at a path that would pass for a document or a picture.
            target = {
                "add-symlink-document": "docs/en/link.md",
                "add-symlink-picture": "docs/images/link.png",
                "add-symlink-and-document": "docs/en/link.md",
                "add-symlink-in-the-root": "CONTRIBUTING.md",
            }[change]
            try:
                (repo / target).symlink_to("/dev/null")
            except OSError:
                pytest.skip("the filesystem keeps no symbolic links")
            if change == "add-symlink-and-document":
                (repo / "README.md").write_text("new readme\n", encoding="utf-8")
        elif change in ("add-gitlink-document", "add-gitlink-and-document"):
            # A gitlink ADDED (mode 160000) at a document's path: put into the index by hand.
            if change.endswith("and-document"):
                (repo / "README.md").write_text("new readme\n", encoding="utf-8")
                run_git(repo, "add", "README.md")
            run_git(
                repo, "update-index", "--add", "--cacheinfo", f"160000,{base_sha},docs/en/sub.md"
            )
        elif change == "document-and-code":
            (repo / "README.md").write_text("new readme\n", encoding="utf-8")
            (repo / "custom_components/x.py").write_text("print(3)\n", encoding="utf-8")
        elif change in ("add-test-docs", "add-test-docs-and-document"):
            (repo / "tests").mkdir()
            (repo / "tests/test_docs.py").write_text("def test_it() -> None: ...\n", "utf-8")
            if change.endswith("document"):
                (repo / "README.md").write_text("new readme\n", encoding="utf-8")
        elif change == "document-and-workflow":
            (repo / ".github/workflows").mkdir(parents=True)
            (repo / ".github/workflows/tests.yml").write_text("name: x\n", encoding="utf-8")
            (repo / "README.md").write_text("new readme\n", encoding="utf-8")
        elif change in (
            "add-translation",
            "add-license",
            "add-device-template",
            "add-markdown-in-code-folder",
            "add-markdown-in-tests",
            "add-selection-script",
            "add-manifest",
        ):
            target = {
                "add-translation": "translations/en.json",
                "add-license": "LICENSE",
                "add-device-template": "docs/en/specification/device-template.yaml",
                "add-markdown-in-code-folder": "custom_components/NOTES.md",
                "add-markdown-in-tests": "tests/notes.md",
                "add-selection-script": "scripts/ci_select.py",
                "add-manifest": "hacs.json",
            }[change]
            (repo / target).parent.mkdir(parents=True, exist_ok=True)
            (repo / target).write_text("{}\n", encoding="utf-8")
            (repo / "README.md").write_text("new readme\n", encoding="utf-8")
        else:
            raise AssertionError(change)
        if not change.startswith("add-gitlink"):
            run_git(repo, "add", "-A")
        run_git(repo, "commit", "-q", "-m", "change")
        return repo, base_sha, run_git(repo, "rev-parse", "HEAD^{tree}")

    return make


def select_argv(
    files: Mapping[str, str] | None,
    *,
    event: str = "pull_request",
    base: str = "qas",
    head: str = "claude/topic",
    head_repo: str = str(REPO_ID),
    repo_id: str = str(REPO_ID),
    tree: str = TREE,
    base_sha: str = "",
    before: str = "",
    switch: str = "",
    tmp_path: Path | None = None,
) -> list[str]:
    nothing = str((tmp_path or Path("/nonexistent-dir")) / "nothing")
    return [
        "select",
        "--event",
        event,
        "--base",
        base,
        "--head-branch",
        head,
        "--head-repository-id",
        head_repo,
        "--repository-id",
        repo_id,
        "--tree",
        tree,
        "--base-sha",
        base_sha,
        "--before",
        before,
        "--switch",
        switch,
        "--artifacts",
        files["artifacts"] if files else nothing + ".json",
        "--runs",
        files["runs"] if files else nothing + "-runs",
        "--marker",
        files["marker"] if files else nothing + "-marker.json",
    ]


def check_select_output(res: Out, kind: str, *, data_empty: bool = True) -> None:
    assert res.code == 0
    assert set(res.values) == SELECT_KEYS
    for name in (*OUTPUT_NAMES, "marker_ok"):
        assert res.values[name] in ("true", "false"), res.lines
    flags = [res.values[n] == "true" for n in OUTPUT_NAMES]
    assert flags.count(True) == 1, res.lines
    if res.values["marker_ok"] == "true":
        assert res.values["run"] == "true"
    want = {
        "docs": "documents_only",
        "lane": "documents",
        "refused": "refused",
        "run": "run",
        "run+ok": "run",
    }[kind]
    assert res.values[want] == "true", res.lines
    assert (res.values["marker_ok"] == "true") is (kind == "run+ok"), res.lines
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", res.values["started"])
    if kind != "run+ok" and data_empty:
        for name in (
            "marker_run",
            "marker_evidence_date",
            "digest_ha",
            "digest_ha_minimum",
            "packages_ha",
            "packages_ha_minimum",
        ):
            assert res.values[name] == "", f"{name} must be empty without a marker: {res.lines}"


@needs_git
def test_cli_select_a_marker_is_accepted_and_its_data_handed_on(
    ci: Any,
    capsys: pytest.CaptureFixture[str],
    env: pytest.MonkeyPatch,
    tmp_path: Path,
    repo_factory: Any,
) -> None:
    """Positive: a pull request into qas with code and a good marker → run, marker_ok, and the
    marker's run, evidence date, digests and lists for the parts."""
    repo, base_sha, tree = repo_factory("code")
    env.chdir(repo)
    (tmp_path / "w").mkdir()
    files = write_world(tmp_path / "w", tree)
    res = cli(ci, capsys, select_argv(files, tree=tree, base_sha=base_sha))
    check_select_output(res, "run+ok")
    assert res.values["marker_run"] == str(RUN_ID)
    assert res.values["marker_evidence_date"] == files["evidence"]
    assert res.values["digest_ha"] == D1
    assert res.values["digest_ha_minimum"] == D2
    assert res.values["packages_ha"] == " ".join(sorted(LISTS["ha"]))
    assert res.values["packages_ha_minimum"] == " ".join(sorted(LISTS["ha-minimum"]))
    stamp = dt.datetime.strptime(res.values["started"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    assert abs(real_now() - stamp) < dt.timedelta(minutes=2)


CHANGE_KINDS = [
    ("code", "run"),
    ("docs", "docs"),
    # A Markdown document (also with pictures, or the changelog) added or modified alone is
    # the lane: the documents' tests, not the full set.
    ("plan", "lane"),
    ("readme", "lane"),
    ("picture-and-readme", "lane"),
    ("guide", "lane"),
    ("changelog", "lane"),
    ("add-document", "lane"),
    ("add-nested-document", "lane"),
    ("all-documents", "lane"),
    ("document-mode-change", "lane"),
    # Anything beside a document that is no document of the lane: the whole set.
    ("document-and-code", "run"),
    ("add-test-docs", "run"),
    ("add-test-docs-and-document", "run"),
    ("document-and-workflow", "run"),
    ("add-translation", "run"),
    ("add-license", "run"),
    ("add-device-template", "run"),
    ("add-markdown-in-code-folder", "run"),
    ("add-markdown-in-tests", "run"),
    ("add-selection-script", "run"),
    ("add-manifest", "run"),
    # A deleted, renamed or retyped document, an added link or gitlink: doubt, the whole set.
    ("delete-document", "run"),
    ("delete-document-and-edit-another", "run"),
    ("rename-document", "run"),
    ("rename-document-in-its-folder", "run"),
    ("rename-document-to-picture", "run"),
    ("document-to-symlink", "run"),
    ("document-to-symlink-and-edit-another", "run"),
    ("add-symlink-document", "run"),
    ("add-symlink-picture", "run"),
    ("add-symlink-and-document", "run"),
    ("add-symlink-in-the-root", "run"),
    ("add-gitlink-document", "run"),
    ("add-gitlink-and-document", "run"),
    ("code-to-docs", "run"),
    ("delete-code", "run"),
    ("docs-and-code", "run"),
    ("add-picture-and-code", "run"),
    # An added or a modified picture alone is documents only; a deleted or a renamed one is
    # doubt (the old name is a deletion), so the tests run.
    ("add-picture", "docs"),
    ("add-nested-picture", "docs"),
    ("delete-picture", "run"),
    ("delete-all-pictures", "run"),
    ("rename-picture", "run"),
    ("rename-picture-to-code", "run"),
    ("rename-plan-to-picture", "run"),
    ("delete-and-add-picture", "run"),
    ("delete-and-modify-picture", "run"),
    # Only a file ADDED or MODIFIED can be documents only: a type change (a picture replaced by a
    # link to no file, which the documents' test then finds broken) or a picture replaced by a
    # folder (its old name is gone) is doubt; a mode change alone is a modification.
    ("picture-to-symlink", "run"),
    ("picture-to-symlink-and-add-picture", "run"),
    ("picture-to-folder", "run"),
    ("picture-mode-change", "docs"),
    # By file type: a Markdown file or a file with no picture suffix in the pictures' folder.
    ("add-markdown-in-pictures-folder", "run"),
    ("add-picture-without-suffix", "run"),
    ("add-picture-and-markdown-in-pictures-folder", "run"),
]


@needs_git
@pytest.mark.parametrize(("change", "kind"), CHANGE_KINDS)
def test_cli_select_pull_request_files_from_git(
    ci: Any,
    capsys: pytest.CaptureFixture[str],
    env: pytest.MonkeyPatch,
    tmp_path: Path,
    repo_factory: Any,
    change: str,
    kind: str,
) -> None:
    """The files of a pull request come from git between its base and HEAD: pictures alone, added
    or modified → documents only; Markdown documents (the user guide, a plan, a README, the
    changelog), with pictures or not, added or modified → the lane; code, a test file, a
    translation, a file that is no document of the lane, a rename from code to a picture (both
    names count), a deleted code file, a deleted or renamed document or picture (a deletion is
    doubt), a link or a gitlink added (even at a document's path), a Markdown file or a
    suffix-less file in the pictures' folder → run."""
    repo, base_sha, tree = repo_factory(change)
    env.chdir(repo)
    res = cli(ci, capsys, select_argv(None, tree=tree, base_sha=base_sha, tmp_path=tmp_path))
    check_select_output(res, kind)


@needs_git
@pytest.mark.parametrize(("change", "kind"), CHANGE_KINDS)
def test_cli_select_push_to_qas_files_since_before(
    ci: Any,
    capsys: pytest.CaptureFixture[str],
    env: pytest.MonkeyPatch,
    tmp_path: Path,
    repo_factory: Any,
    change: str,
    kind: str,
) -> None:
    """A push to qas without a marker: only pictures added or modified since `before` →
    documents only; Markdown documents of the lane (with pictures or not) → the lane; else run (a
    deletion, a rename, a retyped file, a link or a gitlink added, code)."""
    repo, base_sha, tree = repo_factory(change)
    env.chdir(repo)
    argv = select_argv(
        None,
        event="push",
        base="qas",
        head="",
        head_repo="",
        tree=tree,
        before=base_sha,
        tmp_path=tmp_path,
    )
    check_select_output(cli(ci, capsys, argv), kind)


def stub_git(monkeypatch: pytest.MonkeyPatch, answers: list[Any]) -> list[list[str]]:
    """Stands in for `subprocess.run`: each call, in order, gets the next answer — bytes (its
    standard output) or an exception to raise. Returns the list of command lines it saw."""
    seen: list[list[str]] = []
    queue = list(answers)

    def fake(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[bytes]:
        seen.append(list(command))
        answer = queue.pop(0) if queue else b""
        if isinstance(answer, BaseException):
            raise answer
        return subprocess.CompletedProcess(command, 0, stdout=answer, stderr=b"")

    monkeypatch.setattr(subprocess, "run", fake)
    return seen


GIT_CALL_NAMES = ["the commit check", "the changed names", "the other-status names"]
BASE_40 = "1" * 40


def test_changed_files_with_git_working_gives_the_names(
    ci: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Positive: the commit check, the changed names and an empty list of paths with another status
    than added or modified → the names."""
    stub_git(monkeypatch, [b"", b"docs/images/a.png\0docs/images/b.svg\0", b""])
    got = ci._changed_files(make_event(ci, "pull_request"), BASE_40, None)
    assert got is not None
    assert sorted(got) == ["docs/images/a.png", "docs/images/b.svg"]


@pytest.mark.parametrize("deleted", [b"docs/images/a.png\0", b"custom_components/x.py\0"])
@pytest.mark.parametrize("event", ["pull_request", "push"])
def test_changed_files_a_path_not_added_or_modified_is_doubt(
    ci: Any, monkeypatch: pytest.MonkeyPatch, deleted: bytes, event: str
) -> None:
    """Negative: the third answer lists the paths whose status is not added or modified (deleted,
    type-changed, unmerged, unknown). Any non-empty list, a picture in it or not → None, so the
    tests run."""
    stub_git(monkeypatch, [b"", b"docs/images/b.png\0", deleted])
    base, before = (BASE_40, None) if event == "pull_request" else (None, BASE_40)
    assert ci._changed_files(make_event(ci, event), base, before) is None


@pytest.mark.parametrize("call", [0, 1, 2], ids=GIT_CALL_NAMES)
@pytest.mark.parametrize(
    "failure",
    [
        subprocess.CalledProcessError(1, ["git"]),
        subprocess.TimeoutExpired(["git"], 60),
        OSError("git is gone"),
        b"\xff\xfe\0",
    ],
    ids=["error", "timeout", "oserror", "undecodable"],
)
def test_changed_files_a_failure_of_any_git_call_is_doubt(
    ci: Any, monkeypatch: pytest.MonkeyPatch, call: int, failure: Any
) -> None:
    """Negative: a git error, a timeout, a missing git or an undecodable answer on any one of the
    three calls — the third (the other-status paths) too — ends as None, the tests run, no crash.
    (An undecodable answer is only meaningful where the answer is a list of names: the last two.)"""
    if call == 0 and isinstance(failure, bytes):
        pytest.skip("the commit check's output is not read")
    answers: list[Any] = [b"", b"docs/images/a.png\0", b""]
    answers[call] = failure
    stub_git(monkeypatch, answers)
    assert ci._changed_files(make_event(ci, "pull_request"), BASE_40, None) is None


@pytest.mark.parametrize("failure", ["error", "timeout"])
def test_a_git_failure_on_the_third_call_alone_runs_the_tests_at_the_selection(
    ci: Any, monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    """Negative, through to the selection: pictures changed, and the third call failing →
    `select` gets no files, so it runs the tests, not documents only."""
    error: BaseException = (
        subprocess.CalledProcessError(1, ["git"])
        if failure == "error"
        else subprocess.TimeoutExpired(["git"], 60)
    )
    stub_git(monkeypatch, [b"", b"docs/images/a.png\0", error])
    files = ci._changed_files(make_event(ci, "pull_request"), BASE_40, None)
    sel = ci.select(make_event(ci, "pull_request", "qas", "claude/t", REPO_ID), files, False, None)
    assert sel.run is True
    assert sel.documents_only is False


@pytest.mark.parametrize(
    "failure",
    [
        subprocess.CalledProcessError(1, ["git"]),
        subprocess.TimeoutExpired(["git"], 60),
        OSError("git is gone"),
        b"\xff\xfe\0",
    ],
    ids=["error", "timeout", "oserror", "undecodable"],
)
@pytest.mark.parametrize("event", ["pull_request", "push"])
def test_a_failure_of_the_modes_read_alone_runs_the_whole_set(
    ci: Any, monkeypatch: pytest.MonkeyPatch, failure: Any, event: str
) -> None:
    """Negative: the changed names and the other-status names are good, and only the read of
    the files' modes (`git diff --raw`: a link is mode 120000, a gitlink 160000) fails or is
    unreadable → no list, so a document change is not the lane; through to the selection, the
    whole set. Each call is answered by what it asks, not by its place in the order."""
    seen: list[list[str]] = []

    def fake(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[bytes]:
        seen.append(list(command))
        if "--raw" in command:
            if isinstance(failure, bytes):
                return subprocess.CompletedProcess(command, 0, stdout=failure, stderr=b"")
            raise failure
        if any(part.startswith("--diff-filter") for part in command):
            out = b""
        elif "--name-only" in command:
            out = b"README.md\0docs/en/a.md\0"
        else:
            out = b""
        return subprocess.CompletedProcess(command, 0, stdout=out, stderr=b"")

    monkeypatch.setattr(subprocess, "run", fake)
    base, before = (BASE_40, None) if event == "pull_request" else (None, BASE_40)
    files = ci._changed_files(make_event(ci, event), base, before)
    assert any("--raw" in command for command in seen), "the modes are read with `git diff --raw`"
    assert files is None
    sel = ci.select(make_event(ci, event, "qas", "claude/t", REPO_ID), files, False, None)
    assert [sel.documents_only, sel.documents, sel.refused, sel.run] == [False, False, False, True]


@needs_git
@pytest.mark.parametrize("change", ["readme", "all-documents"])
@pytest.mark.parametrize(
    "before", ["", "0" * 40, "0" * 64, "1" * 40, "not-a-commit", "--version", "-x"]
)
def test_cli_select_a_before_git_cannot_use_runs_everything_for_documents_too(
    ci: Any,
    capsys: pytest.CaptureFixture[str],
    env: pytest.MonkeyPatch,
    tmp_path: Path,
    repo_factory: Any,
    before: str,
    change: str,
) -> None:
    """Negative: as below, for a change that would be the lane — an unknown or all-zero `before`
    gives no list, so the whole set, never the lane."""
    repo, _, tree = repo_factory(change)
    env.chdir(repo)
    argv = select_argv(
        None,
        event="push",
        base="qas",
        head="",
        head_repo="",
        tree=tree,
        before=before,
        tmp_path=tmp_path,
    )
    check_select_output(cli(ci, capsys, argv), "run")


@needs_git
@pytest.mark.parametrize("change", ["readme", "all-documents"])
@pytest.mark.parametrize("base_sha", ["", "1" * 40, "0" * 40, "nope", "-x"])
def test_cli_select_a_base_git_cannot_use_runs_everything_for_documents_too(
    ci: Any,
    capsys: pytest.CaptureFixture[str],
    env: pytest.MonkeyPatch,
    tmp_path: Path,
    repo_factory: Any,
    base_sha: str,
    change: str,
) -> None:
    """Negative: a pull request into qas that would be the lane, with no base commit, an unknown
    or an all-zero one → no list, so the whole set, never the lane."""
    repo, _, tree = repo_factory(change)
    env.chdir(repo)
    res = cli(ci, capsys, select_argv(None, tree=tree, base_sha=base_sha, tmp_path=tmp_path))
    check_select_output(res, "run")


@needs_git
@pytest.mark.parametrize(
    "before", ["", "0" * 40, "0" * 64, "1" * 40, "not-a-commit", "--version", "-x"]
)
def test_cli_select_a_before_git_cannot_use_runs_everything(
    ci: Any,
    capsys: pytest.CaptureFixture[str],
    env: pytest.MonkeyPatch,
    tmp_path: Path,
    repo_factory: Any,
    before: str,
) -> None:
    """Negative: a push to qas whose `before` is missing, all zeros, unknown to git or not even a
    commit → the files are unknown, so run (never documents only), exit 0."""
    repo, _, tree = repo_factory("docs")
    env.chdir(repo)
    argv = select_argv(
        None,
        event="push",
        base="qas",
        head="",
        head_repo="",
        tree=tree,
        before=before,
        tmp_path=tmp_path,
    )
    check_select_output(cli(ci, capsys, argv), "run")


@needs_git
@pytest.mark.parametrize("base_sha", ["", "1" * 40, "0" * 40, "nope", "-x"])
def test_cli_select_a_base_git_cannot_use_runs_everything(
    ci: Any,
    capsys: pytest.CaptureFixture[str],
    env: pytest.MonkeyPatch,
    tmp_path: Path,
    repo_factory: Any,
    base_sha: str,
) -> None:
    """Negative: a pull request whose base commit is missing or unknown to git, with only
    documents changed → run (the files cannot be known), exit 0."""
    repo, _, tree = repo_factory("docs")
    env.chdir(repo)
    check_select_output(
        cli(ci, capsys, select_argv(None, tree=tree, base_sha=base_sha, tmp_path=tmp_path)), "run"
    )


@pytest.mark.parametrize("value", ["-x", "--version"])
def test_cli_a_dash_led_value_as_a_separate_argument_is_a_wrong_command_line(
    ci: Any,
    capsys: pytest.CaptureFixture[str],
    env: pytest.MonkeyPatch,
    tmp_path: Path,
    value: str,
) -> None:
    """Negative: the workflow passes `--name=value`; a value that begins with a dash passed as a
    separate argument is read as an option, so the command line is wrong (exit 2) and nothing
    on standard output confirms anything."""
    marker_env(env)
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    freeze = freeze_file(tmp_path, listing(LISTS["ha"]))
    select = select_argv(None, event="push", base="qas", before=value, tmp_path=tmp_path)
    compare = [*compare_argv(freeze, out_dir)[:-4], "--freeze", value, "--out-dir", str(out_dir)]
    for argv in (select, compare):
        res = cli(ci, capsys, argv, raw=True)
        assert res.code == 2
        for confirming in ("documents_only=true", "marker_ok=true", "same=true"):
            assert confirming not in res.lines
    assert written(out_dir) == []


@needs_git
def test_cli_select_outside_a_git_repository_runs_everything(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Negative: a git error (not a repository) → files unknown → run, exit 0."""
    plain = tmp_path / "plain"
    plain.mkdir()
    env.chdir(plain)
    env.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    res = cli(ci, capsys, select_argv(None, base_sha="1" * 40, tmp_path=tmp_path))
    check_select_output(res, "run")


@needs_git
@pytest.mark.parametrize("switch", ["true", "TRUE", "1", "yes"])
def test_cli_select_the_switch_runs_everything_without_a_marker(
    ci: Any,
    capsys: pytest.CaptureFixture[str],
    env: pytest.MonkeyPatch,
    tmp_path: Path,
    repo_factory: Any,
    switch: str,
) -> None:
    """The owner's switch on → run, marker_ok false and no marker data, though a good marker and
    a documents-only change are there."""
    repo, base_sha, tree = repo_factory("docs")
    env.chdir(repo)
    (tmp_path / "w").mkdir()
    files = write_world(tmp_path / "w", tree)
    res = cli(ci, capsys, select_argv(files, tree=tree, base_sha=base_sha, switch=switch))
    check_select_output(res, "run", data_empty=False)


@needs_git
@pytest.mark.parametrize("switch", ["", "false", "FALSE", " false "])
def test_cli_select_the_switch_off_is_the_normal_selection(
    ci: Any,
    capsys: pytest.CaptureFixture[str],
    env: pytest.MonkeyPatch,
    tmp_path: Path,
    repo_factory: Any,
    switch: str,
) -> None:
    """The switch unset, empty or false → the normal selection (documents only here)."""
    repo, base_sha, tree = repo_factory("docs")
    env.chdir(repo)
    res = cli(
        ci,
        capsys,
        select_argv(None, tree=tree, base_sha=base_sha, switch=switch, tmp_path=tmp_path),
    )
    check_select_output(res, "docs")


@needs_git
def test_cli_select_pull_request_into_main(
    ci: Any,
    capsys: pytest.CaptureFixture[str],
    env: pytest.MonkeyPatch,
    tmp_path: Path,
    repo_factory: Any,
) -> None:
    """Into main: from this repository's qas → run, documents included; from a work branch or a
    fork's qas → refused, exit 0 (the gate then fails the required check)."""
    repo, base_sha, tree = repo_factory("docs")
    env.chdir(repo)
    common = {"base": "main", "tree": tree, "base_sha": base_sha, "tmp_path": tmp_path}
    check_select_output(cli(ci, capsys, select_argv(None, head="qas", **common)), "run")
    check_select_output(
        cli(ci, capsys, select_argv(None, head="claude/topic", **common)), "refused"
    )
    check_select_output(
        cli(ci, capsys, select_argv(None, head="qas", head_repo=str(FORK_ID), **common)), "refused"
    )
    check_select_output(
        cli(ci, capsys, select_argv(None, head="qas", head_repo="", **common)), "refused"
    )


@needs_git
@pytest.mark.parametrize("change", ["readme", "all-documents", "docs"])
def test_cli_select_documents_into_main_are_never_the_lane(
    ci: Any,
    capsys: pytest.CaptureFixture[str],
    env: pytest.MonkeyPatch,
    tmp_path: Path,
    repo_factory: Any,
    change: str,
) -> None:
    """Negative: a change of documents into main — from this repository's qas the whole set,
    from a work branch or a fork's qas refused; a push to main the whole set. Never the lane,
    never "documents only"."""
    repo, base_sha, tree = repo_factory(change)
    env.chdir(repo)
    common = {"base": "main", "tree": tree, "base_sha": base_sha, "tmp_path": tmp_path}
    check_select_output(cli(ci, capsys, select_argv(None, head="qas", **common)), "run")
    check_select_output(
        cli(ci, capsys, select_argv(None, head="claude/topic", **common)), "refused"
    )
    check_select_output(
        cli(ci, capsys, select_argv(None, head="qas", head_repo=str(FORK_ID), **common)), "refused"
    )
    push = select_argv(
        None,
        event="push",
        base="main",
        head="",
        head_repo="",
        tree=tree,
        before=base_sha,
        tmp_path=tmp_path,
    )
    check_select_output(cli(ci, capsys, push), "run")


@needs_git
@pytest.mark.parametrize("change", ["readme", "all-documents", "docs"])
@pytest.mark.parametrize("base", ["dev", "feature/x", "QAS"])
def test_cli_select_documents_into_another_base_run_the_whole_set(
    ci: Any,
    capsys: pytest.CaptureFixture[str],
    env: pytest.MonkeyPatch,
    tmp_path: Path,
    repo_factory: Any,
    change: str,
    base: str,
) -> None:
    """Negative (the base): a pull request into a work branch, `dev` or another spelling of
    qas runs the whole set — pictures alone included — whatever its files."""
    repo, base_sha, tree = repo_factory(change)
    env.chdir(repo)
    res = cli(
        ci, capsys, select_argv(None, base=base, tree=tree, base_sha=base_sha, tmp_path=tmp_path)
    )
    check_select_output(res, "run")


@needs_git
@pytest.mark.parametrize("change", ["readme", "all-documents"])
@pytest.mark.parametrize("switch", ["true", "TRUE", "1", "yes"])
@pytest.mark.parametrize("event", ["pull_request", "push"])
def test_cli_select_the_switch_runs_everything_for_the_lane_too(
    ci: Any,
    capsys: pytest.CaptureFixture[str],
    env: pytest.MonkeyPatch,
    tmp_path: Path,
    repo_factory: Any,
    change: str,
    switch: str,
    event: str,
) -> None:
    """The owner's switch on → run, never the lane, though the change is documents of the lane."""
    repo, base_sha, tree = repo_factory(change)
    env.chdir(repo)
    argv = select_argv(
        None,
        event=event,
        head="" if event == "push" else "claude/topic",
        head_repo="" if event == "push" else str(REPO_ID),
        tree=tree,
        base_sha=base_sha if event == "pull_request" else "",
        before=base_sha if event == "push" else "",
        switch=switch,
        tmp_path=tmp_path,
    )
    check_select_output(cli(ci, capsys, argv), "run")


@needs_git
@pytest.mark.parametrize("switch", ["", "false", "FALSE", " false "])
def test_cli_select_the_switch_off_leaves_the_lane(
    ci: Any,
    capsys: pytest.CaptureFixture[str],
    env: pytest.MonkeyPatch,
    tmp_path: Path,
    repo_factory: Any,
    switch: str,
) -> None:
    """The switch unset, empty or false is the normal selection: documents of the lane, the lane."""
    repo, base_sha, tree = repo_factory("all-documents")
    env.chdir(repo)
    res = cli(
        ci,
        capsys,
        select_argv(None, tree=tree, base_sha=base_sha, switch=switch, tmp_path=tmp_path),
    )
    check_select_output(res, "lane")


@needs_git
def test_cli_select_a_marker_does_not_turn_the_lane_into_a_confirmation_on_a_pull_request(
    ci: Any,
    capsys: pytest.CaptureFixture[str],
    env: pytest.MonkeyPatch,
    tmp_path: Path,
    repo_factory: Any,
) -> None:
    """A pull request into qas of documents is the lane whatever the marker lookup holds — a good
    marker for the tree, a broken one — and no marker data is handed on: the lane needs none and
    confirms nothing."""
    repo, base_sha, tree = repo_factory("all-documents")
    env.chdir(repo)
    (tmp_path / "good").mkdir()
    good = write_world(tmp_path / "good", tree)
    check_select_output(cli(ci, capsys, select_argv(good, tree=tree, base_sha=base_sha)), "lane")
    (tmp_path / "bad").mkdir()
    bad = write_world(tmp_path / "bad", tree, marker="<html>rate limit</html>")
    check_select_output(cli(ci, capsys, select_argv(bad, tree=tree, base_sha=base_sha)), "lane")


@needs_git
def test_cli_select_a_push_to_qas_with_a_marker_confirms_documents_and_is_never_the_lane(
    ci: Any,
    capsys: pytest.CaptureFixture[str],
    env: pytest.MonkeyPatch,
    tmp_path: Path,
    repo_factory: Any,
) -> None:
    """A push to qas whose tree has a good marker is a confirmation (`run`, `marker_ok`), the
    marker's data handed on — the lane is only for a tree no whole run vouched for."""
    repo, base_sha, tree = repo_factory("all-documents")
    env.chdir(repo)
    (tmp_path / "w").mkdir()
    files = write_world(tmp_path / "w", tree)
    argv = select_argv(
        files, event="push", base="qas", head="", head_repo="", tree=tree, before=base_sha
    )
    res = cli(ci, capsys, argv)
    check_select_output(res, "run+ok")
    assert res.values["documents"] == "false"
    assert res.values["marker_run"] == str(RUN_ID)


@needs_git
def test_cli_select_a_push_to_qas_with_a_bad_marker_is_the_lane(
    ci: Any,
    capsys: pytest.CaptureFixture[str],
    env: pytest.MonkeyPatch,
    tmp_path: Path,
    repo_factory: Any,
) -> None:
    """A push to qas of documents whose marker does not hold (broken, or another tree's) → the
    lane, as for a tree with no marker; never `run` on the strength of a marker that failed."""
    repo, base_sha, tree = repo_factory("all-documents")
    env.chdir(repo)
    (tmp_path / "w").mkdir()
    files = write_world(tmp_path / "w", OTHER_TREE)
    argv = select_argv(
        files, event="push", base="qas", head="", head_repo="", tree=tree, before=base_sha
    )
    check_select_output(cli(ci, capsys, argv), "lane")


@needs_git
@pytest.mark.parametrize("event", ["workflow_dispatch", "schedule", "issue_comment", ""])
def test_cli_select_by_hand_schedule_and_unknown_events_run_for_the_lane_too(
    ci: Any,
    capsys: pytest.CaptureFixture[str],
    env: pytest.MonkeyPatch,
    tmp_path: Path,
    repo_factory: Any,
    event: str,
) -> None:
    """By hand, on the schedule or for an unknown event, documents of the lane → run, no marker."""
    repo, base_sha, tree = repo_factory("all-documents")
    env.chdir(repo)
    (tmp_path / "w").mkdir()
    files = write_world(tmp_path / "w", tree)
    argv = select_argv(
        files, event=event, base="qas", head="", head_repo="", tree=tree, base_sha=base_sha
    )
    check_select_output(cli(ci, capsys, argv), "run", data_empty=False)


@needs_git
def test_cli_select_a_marker_for_a_push_to_main(
    ci: Any,
    capsys: pytest.CaptureFixture[str],
    env: pytest.MonkeyPatch,
    tmp_path: Path,
    repo_factory: Any,
) -> None:
    """A push to main with a good marker → run, marker_ok; with an unknown `before` too (the
    marker does not need the file list)."""
    repo, _, tree = repo_factory("code")
    env.chdir(repo)
    (tmp_path / "w").mkdir()
    files = write_world(tmp_path / "w", tree)
    argv = select_argv(
        files, event="push", base="main", head="", head_repo="", tree=tree, before="0" * 40
    )
    check_select_output(cli(ci, capsys, argv), "run+ok")


@needs_git
@pytest.mark.parametrize("event", ["workflow_dispatch", "schedule", "issue_comment", ""])
def test_cli_select_by_hand_schedule_and_unknown_events_run_without_a_marker(
    ci: Any,
    capsys: pytest.CaptureFixture[str],
    env: pytest.MonkeyPatch,
    tmp_path: Path,
    repo_factory: Any,
    event: str,
) -> None:
    """By hand, on the schedule or for an unknown event → run, marker_ok false, though a good
    marker exists."""
    repo, base_sha, tree = repo_factory("docs")
    env.chdir(repo)
    (tmp_path / "w").mkdir()
    files = write_world(tmp_path / "w", tree)
    argv = select_argv(
        files, event=event, base="main", head="", head_repo="", tree=tree, base_sha=base_sha
    )
    check_select_output(cli(ci, capsys, argv), "run", data_empty=False)


def swap_marker_digests(marker: dict[str, Any]) -> dict[str, Any]:
    swap_digests(marker)
    return marker


def marker_edit(edit: Callable[[dict[str, Any]], Any]) -> Callable[[str], Any]:
    def make(tree: str) -> Any:
        marker = good_marker(
            tree=tree,
            created=real_now() - dt.timedelta(minutes=5),
            evidence=real_now() - dt.timedelta(minutes=10),
        )
        edit(marker)
        return marker

    return make


BAD_WORLDS = [
    pytest.param({"marker": "<html>rate limit</html>"}, id="marker-not-json"),
    pytest.param({"marker": ""}, id="marker-empty"),
    pytest.param({"marker": "[]"}, id="marker-a-list"),
    pytest.param({"marker": "null"}, id="marker-null"),
    pytest.param({"marker": marker_edit(swap_digests)}, id="digests-swapped"),
    pytest.param({"marker": marker_edit(mark_set("evidence_date"))}, id="no-evidence-date"),
    pytest.param(
        {"marker": marker_edit(mark_set("evidence_date", ts(real_now() - dt.timedelta(days=8))))},
        id="evidence-8-days-old",
    ),
    pytest.param(
        {"marker": marker_edit(group_set("ha", "digest", "0" * 64))}, id="digest-not-fingerprint"
    ),
    pytest.param(
        {"marker": marker_edit(group_set("ha-minimum", "packages", ["-e ."]))}, id="bad-list-line"
    ),
    pytest.param(
        {"marker": marker_edit(mark_set("tree", OTHER_TREE))}, id="marker-of-another-tree"
    ),
    pytest.param({"entry_over": lambda e: e.__setitem__("expired", True)}, id="expired"),
    pytest.param(
        {"entry_over": lambda e: e["workflow_run"].__setitem__("head_repository_id", FORK_ID)},
        id="fork",
    ),
    pytest.param(
        {"run_over": lambda r: r.__setitem__("path", ".github/workflows/x.yml")},
        id="other-workflow",
    ),
    pytest.param({"run_over": lambda r: r.__setitem__("run_attempt", 2)}, id="a-later-attempt"),
]


@needs_git
@pytest.mark.parametrize("world", BAD_WORLDS)
def test_cli_select_a_marker_that_does_not_hold_means_the_full_set(
    ci: Any,
    capsys: pytest.CaptureFixture[str],
    env: pytest.MonkeyPatch,
    tmp_path: Path,
    repo_factory: Any,
    world: dict[str, Any],
) -> None:
    """Negative: the download unreadable, empty or of the wrong kind, a marker that fails any
    check, or a lookup entry or run that fails → run with marker_ok false and no marker data,
    exit 0 — never a confirmation."""
    repo, base_sha, tree = repo_factory("code")
    env.chdir(repo)
    (tmp_path / "w").mkdir()
    over = dict(world)
    if callable(over.get("marker")):
        over["marker"] = over["marker"](tree)
    files = write_world(tmp_path / "w", tree, **over)
    res = cli(ci, capsys, select_argv(files, tree=tree, base_sha=base_sha))
    check_select_output(res, "run")


@needs_git
@pytest.mark.parametrize("missing", ["artifacts", "runs", "marker", "all"])
def test_cli_select_a_missing_file_means_the_full_set(
    ci: Any,
    capsys: pytest.CaptureFixture[str],
    env: pytest.MonkeyPatch,
    tmp_path: Path,
    repo_factory: Any,
    missing: str,
) -> None:
    """Negative: the lookup's file, the runs' folder or the downloaded marker missing (an API
    error, a rate limit, a missing token, a failed download) → run, marker_ok false, exit 0."""
    repo, base_sha, tree = repo_factory("code")
    env.chdir(repo)
    (tmp_path / "w").mkdir()
    files = write_world(tmp_path / "w", tree)
    for key in ("artifacts", "runs", "marker") if missing == "all" else (missing,):
        target = Path(files[key])
        shutil.rmtree(target) if target.is_dir() else target.unlink()
    res = cli(ci, capsys, select_argv(files, tree=tree, base_sha=base_sha))
    check_select_output(res, "run")


@needs_git
def test_cli_select_a_broken_marker_does_not_change_a_documents_only_answer(
    ci: Any,
    capsys: pytest.CaptureFixture[str],
    env: pytest.MonkeyPatch,
    tmp_path: Path,
    repo_factory: Any,
) -> None:
    """A pull request of documents no test reads is documents only whatever the marker lookup
    gave (it needs no marker): the files rule, not the marker."""
    repo, base_sha, tree = repo_factory("docs")
    env.chdir(repo)
    (tmp_path / "w").mkdir()
    files = write_world(tmp_path / "w", tree, marker="<html>rate limit</html>")
    check_select_output(cli(ci, capsys, select_argv(files, tree=tree, base_sha=base_sha)), "docs")


@pytest.mark.parametrize("bad", ["abc", "-1", "1.5"])
def test_cli_select_a_repository_id_that_is_not_a_number(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch, tmp_path: Path, bad: str
) -> None:
    """Negative: a repository id that is not a number is refused by the command line (exit 2) or
    leaves the full set — never documents only, never a marker."""
    plain = tmp_path / "plain"
    plain.mkdir()
    env.chdir(plain)
    env.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    res = cli(ci, capsys, select_argv(None, repo_id=bad, base_sha="1" * 40, tmp_path=tmp_path))
    if res.code == 2:
        return
    assert res.code == 0
    assert res.values.get("documents_only") == "false"
    assert res.values.get("marker_ok") == "false"


# -- compare-upstream --


NEWEST_KEYS = (
    "versatile_thermostat",
    "dashboard-sdk",
    "dashboard",
)  # the newest-release file (PyPI covers the API)


def upstream_argv(
    tmp_path: Path,
    *,
    event: str = "workflow_dispatch",
    base: str = "",
    marker_ok: str = "false",
    mode: str = "if-newer",
    pypi_doc: Any = MISSING,
    newest: Any = MISSING,
    **paths: Path,
) -> list[str]:
    found = {
        "pyproject": ROOT / "pyproject.toml",
        "action": ROOT / ".github/actions/test-env/action.yml",
        "lock": ROOT / "frontend/package-lock.json",
        "dashboard-script": ROOT / "scripts/bootstrap_dashboard.sh",
    }
    found.update({k.replace("_", "-"): v for k, v in paths.items()})
    real = pins_of_the_repository()
    if pypi_doc is MISSING:
        pypi_doc = {"releases": {real["vtherm-api"]: FILE_OK}}
    if newest is MISSING:
        newest = {k: real[k] for k in NEWEST_KEYS}
    pypi_file = tmp_path / "pypi.json"
    newest_file = tmp_path / "newest.json"
    pypi_file.write_text(
        pypi_doc if isinstance(pypi_doc, str) else json.dumps(pypi_doc), encoding="utf-8"
    )
    newest_file.write_text(
        newest if isinstance(newest, str) else json.dumps(newest), encoding="utf-8"
    )
    return [
        "compare-upstream",
        "--pyproject",
        str(found["pyproject"]),
        "--action",
        str(found["action"]),
        "--lock",
        str(found["lock"]),
        "--dashboard-script",
        str(found["dashboard-script"]),
        "--pypi",
        str(pypi_file),
        "--newest",
        str(newest_file),
        "--event",
        event,
        "--base",
        base,
        "--marker-ok",
        marker_ok,
        "--mode",
        mode,
    ]


def pins_of_the_repository() -> dict[str, str]:
    """The real pins by an independent read (no call into the script)."""
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    api = next(
        r.partition("==")[2]
        for r in pyproject["dependency-groups"]["test"]
        if isinstance(r, str) and r.startswith("vtherm-api==")
    )
    action = (ROOT / ".github/actions/test-env/action.yml").read_text(encoding="utf-8")
    commits = dict(
        re.findall(
            r"^[ \t]*scripts/vendor\.sh[ \t]+\S+/(versatile_thermostat)[ \t]+([0-9a-f]{40})\b",
            action,
            re.M,
        )
    )
    lock = json.loads((ROOT / "frontend/package-lock.json").read_text(encoding="utf-8"))
    script = (ROOT / "scripts/bootstrap_dashboard.sh").read_text(encoding="utf-8")
    match = re.search(r'^VERSION="([^"]+)"', script, re.M)
    assert match is not None
    return {
        "vtherm-api": api,
        "versatile_thermostat": commits["versatile_thermostat"],
        "dashboard-sdk": lock["packages"]["node_modules/@vtherm/dashboard-sdk"]["version"],
        "dashboard": match.group(1),
    }


def upstream_values(res: Out) -> dict[str, str]:
    assert res.code == 0
    assert set(res.values) == {"vtherm_api", "vt", "dashboard_sdk"}
    assert all(v in ("true", "false") for v in res.values.values())
    return res.values


def test_cli_compare_upstream_nothing_newer(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Positive: by hand with `if-newer`, upstream equal to the pins → no warning runs; with
    `always`, or on the schedule, every one."""
    got = upstream_values(cli(ci, capsys, upstream_argv(tmp_path)))
    assert set(got.values()) == {"false"}
    always = upstream_values(cli(ci, capsys, upstream_argv(tmp_path, mode="always")))
    assert set(always.values()) == {"true"}
    sched = upstream_values(cli(ci, capsys, upstream_argv(tmp_path, event="schedule", base="main")))
    assert set(sched.values()) == {"true"}


def test_cli_compare_upstream_each_newer_release_runs_its_warning(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Positive: a newer PyPI release → vtherm_api; another VT commit → vt; a newer SDK or zip →
    dashboard_sdk; each starts its own warning alone. `v` in front of a tag is dropped."""
    real = pins_of_the_repository()
    newer_api = {"releases": {real["vtherm-api"]: FILE_OK, "999.0": FILE_OK}}
    got = upstream_values(cli(ci, capsys, upstream_argv(tmp_path, pypi_doc=newer_api)))
    assert got == {"vtherm_api": "true", "vt": "false", "dashboard_sdk": "false"}
    base = {k: real[k] for k in NEWEST_KEYS}
    for key, field in (
        ("versatile_thermostat", "vt"),
        ("dashboard-sdk", "dashboard_sdk"),
        ("dashboard", "dashboard_sdk"),
    ):
        newest = {**base, key: "9" * 40 if "_" in key else "999.0.0"}
        got = upstream_values(cli(ci, capsys, upstream_argv(tmp_path, newest=newest)))
        assert got[field] == "true", key
        assert list(got.values()).count("true") == 1, key
    tagged = {**base, "dashboard": "v" + real["dashboard"]}
    assert set(
        upstream_values(cli(ci, capsys, upstream_argv(tmp_path, newest=tagged))).values()
    ) == {"false"}


def test_cli_compare_upstream_a_release_older_than_the_pin_runs_no_vt_warning(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """GitHub's newest release is VT 13.0.2 while the pinned 13.1.0 is a pre-release: no run against
    it, however the comparison was started; the other warnings are untouched."""
    real = pins_of_the_repository()
    assert ci.VT_OLDER_THAN_THE_PIN != real["versatile_thermostat"]
    older = {**{k: real[k] for k in NEWEST_KEYS}, "versatile_thermostat": ci.VT_OLDER_THAN_THE_PIN}
    by_hand = upstream_values(cli(ci, capsys, upstream_argv(tmp_path, newest=older)))
    assert set(by_hand.values()) == {"false"}
    for how in ({"mode": "always"}, {"event": "schedule", "base": "main"}):
        got = upstream_values(cli(ci, capsys, upstream_argv(tmp_path, newest=older, **how)))
        assert got == {"vtherm_api": "true", "vt": "false", "dashboard_sdk": "true"}


def test_cli_compare_upstream_a_vendor_call_over_two_lines_runs_the_vt_warning(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Negative (5.1): the call of `scripts/vendor.sh` broken over two lines gives no pin, so the
    VT warning runs although the newest commit equals the one written there — and the other
    comparison is untouched."""
    real = pins_of_the_repository()
    action = tmp_path / "broken.yml"
    action.write_text(ACTION_BROKEN.format(vt=real["versatile_thermostat"]), encoding="utf-8")
    got = upstream_values(cli(ci, capsys, upstream_argv(tmp_path, action=action)))
    assert got == {"vtherm_api": "false", "vt": "true", "dashboard_sdk": "false"}
    whole = tmp_path / "whole.yml"
    whole.write_text(ACTION.format(vt=real["versatile_thermostat"]), encoding="utf-8")
    got = upstream_values(cli(ci, capsys, upstream_argv(tmp_path, action=whole)))
    assert got == {"vtherm_api": "false", "vt": "false", "dashboard_sdk": "false"}


def test_cli_compare_upstream_pull_request_into_main(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A pull request into main runs those that differ; into qas without a marker none."""
    real = pins_of_the_repository()
    newer = {"releases": {real["vtherm-api"]: FILE_OK, "999.0": FILE_OK}}
    got = upstream_values(
        cli(ci, capsys, upstream_argv(tmp_path, event="pull_request", base="main", pypi_doc=newer))
    )
    assert got["vtherm_api"] == "true"
    got = upstream_values(
        cli(ci, capsys, upstream_argv(tmp_path, event="pull_request", base="qas", pypi_doc=newer))
    )
    assert set(got.values()) == {"false"}
    got = upstream_values(
        cli(
            ci,
            capsys,
            upstream_argv(
                tmp_path, event="pull_request", base="qas", marker_ok="true", pypi_doc=newer
            ),
        )
    )
    assert got["vtherm_api"] == "true"


@pytest.mark.parametrize(
    ("what", "expect"),
    [
        ("pypi-missing", {"vtherm_api": "true"}),
        ("pypi-not-json", {"vtherm_api": "true"}),
        ("pypi-only-prereleases", {"vtherm_api": "true"}),
        ("pypi-only-yanked", {"vtherm_api": "true"}),
        ("newest-missing", {"vt": "true", "dashboard_sdk": "true"}),
        ("newest-not-json", {"vt": "true", "dashboard_sdk": "true"}),
        ("newest-a-list", {"vt": "true", "dashboard_sdk": "true"}),
        ("newest-empty-values", {"vt": "true", "dashboard_sdk": "true"}),
        ("newest-no-dashboard", {"dashboard_sdk": "true"}),
        ("newest-no-vt", {"vt": "true"}),
        ("pyproject-missing", {"vtherm_api": "true"}),
        ("action-missing", {"vt": "true"}),
        ("lock-missing", {"dashboard_sdk": "true"}),
        ("script-missing", {"dashboard_sdk": "true"}),
        ("everything-missing", {"vtherm_api": "true", "vt": "true", "dashboard_sdk": "true"}),
    ],
)
def test_cli_compare_upstream_a_comparison_that_failed_runs_its_warning(
    ci: Any,
    capsys: pytest.CaptureFixture[str],
    env: pytest.MonkeyPatch,
    tmp_path: Path,
    what: str,
    expect: dict[str, str],
) -> None:
    """Negative: an unreadable or malformed file, a pin not found, the newest empty or not a
    version, or PyPI with only pre-releases or yanked releases above the pin → that comparison
    failed, so its warning runs (the others are as the pins say); exit 0."""
    real = pins_of_the_repository()
    kwargs: dict[str, Any] = {}
    nothing = tmp_path / "does-not-exist"
    base = {k: real[k] for k in NEWEST_KEYS}
    if what == "pypi-not-json":
        kwargs["pypi_doc"] = "<html>"
    elif what == "pypi-only-prereleases":
        kwargs["pypi_doc"] = {"releases": {"999.0rc1": FILE_OK, "999.0a1": FILE_OK}}
    elif what == "pypi-only-yanked":
        kwargs["pypi_doc"] = {"releases": {"999.0": FILE_YANKED}}
    elif what == "newest-not-json":
        kwargs["newest"] = "{"
    elif what == "newest-a-list":
        kwargs["newest"] = []
    elif what == "newest-empty-values":
        kwargs["newest"] = dict.fromkeys(base, "")
    elif what == "newest-no-dashboard":
        kwargs["newest"] = {k: v for k, v in base.items() if k != "dashboard"}
    elif what == "newest-no-vt":
        kwargs["newest"] = {k: v for k, v in base.items() if k != "versatile_thermostat"}
    elif what == "pyproject-missing":
        kwargs["pyproject"] = nothing
    elif what == "action-missing":
        kwargs["action"] = nothing
    elif what == "lock-missing":
        kwargs["lock"] = nothing
    elif what == "script-missing":
        kwargs["dashboard_script"] = nothing
    elif what == "everything-missing":
        kwargs.update(pyproject=nothing, action=nothing, lock=nothing, dashboard_script=nothing)
    argv = upstream_argv(tmp_path, **kwargs)
    if what in ("pypi-missing", "everything-missing"):
        (tmp_path / "pypi.json").unlink()
    if what in ("newest-missing", "everything-missing"):
        (tmp_path / "newest.json").unlink()
    got = upstream_values(cli(ci, capsys, argv))
    for name, value in got.items():
        assert value == expect.get(name, "false"), (what, got)


@pytest.mark.parametrize("mode", ["", "x", "IF-NEWER", "Always"])
def test_cli_compare_upstream_an_unknown_mode_is_always(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch, tmp_path: Path, mode: str
) -> None:
    """Negative: an unknown value of the manual run's `early_warnings` input → every warning."""
    got = upstream_values(cli(ci, capsys, upstream_argv(tmp_path, mode=mode)))
    assert set(got.values()) == {"true"}


# -- write-marker file naming and the script as a process --


def test_the_script_runs_as_a_program(tmp_path: Path) -> None:
    """`python scripts/ci_select.py gate …` prints the outcome and exits per the table; a wrong
    command line exits 2; neither needs a token or a network."""
    assert SCRIPT.is_file()
    clean = {k: v for k, v in os.environ.items() if k not in ENV_NAMES}
    argv = [sys.executable, str(SCRIPT), *gate_argv("success", "run")]
    done = subprocess.run(
        argv, capture_output=True, text=True, env=clean, timeout=60, check=False, cwd=tmp_path
    )
    assert done.returncode == 0
    assert done.stdout.splitlines() == ["outcome=run"]
    refused = subprocess.run(
        [*argv[:2], *gate_argv("success", "refused")],
        capture_output=True,
        text=True,
        env=clean,
        timeout=60,
        check=False,
        cwd=tmp_path,
    )
    assert refused.returncode == 1
    assert refused.stdout.splitlines() == ["outcome=refused"]
    wrong = subprocess.run(
        [sys.executable, str(SCRIPT), "bogus"],
        capture_output=True,
        text=True,
        env=clean,
        timeout=60,
        check=False,
        cwd=tmp_path,
    )
    assert wrong.returncode == 2
    assert wrong.stdout == ""


# --- document-tests: the lane's list, checked ----------------------------------------

CHECKOUT = {
    "tests/test_a.py": (
        "def test_alpha() -> None:\n    pass\n\n\ndef test_beta() -> None:\n    pass\n"
    ),
    "tests/sub/test_b.py": (
        "class TestX:\n    def test_inner(self) -> None:\n        pass\n\n\n"
        "def test_outer() -> None:\n    pass\n"
    ),
    "tests/test_c.py": (
        "# def test_commented(): pass\n"
        "TEXT = 'def test_text(): pass'\n"
        "test_assigned = 1\n"
        "from elsewhere import test_imported\n"
    ),
    "tests/test_broken.py": "def (:\n",
    "tests/dir/test_d.py": "def test_in_dir() -> None:\n    pass\n",
}
GOOD_LISTS = [
    ("tests/test_a.py",),
    ("tests/test_a.py", "tests/sub/test_b.py"),
    ("tests/test_a.py", "tests/sub/test_b.py::test_outer"),
    ("tests/sub/test_b.py::test_outer", "tests/test_a.py"),
    ("tests/test_a.py::test_alpha", "tests/test_a.py::test_beta"),
    ("tests/dir/test_d.py::test_in_dir",),
]
BAD_LISTS = {
    # an empty list
    "empty": (),
    # a duplicate: a file twice, a node id twice, a duplicate with another between
    "file-twice": ("tests/test_a.py", "tests/test_a.py"),
    "node-id-twice": ("tests/test_a.py::test_alpha", "tests/test_a.py::test_alpha"),
    "duplicate-apart": ("tests/test_a.py", "tests/sub/test_b.py", "tests/test_a.py"),
    # an odd segment: an empty one, `.` and `..`, a leading or trailing `/`
    "dot-dot": ("tests/../tests/test_a.py",),
    "dot-dot-with-a-test": ("tests/../tests/test_a.py::test_alpha",),
    "dot-slash": ("./tests/test_a.py",),
    "dot-slash-with-a-test": ("./tests/test_a.py::test_alpha",),
    "double-slash": ("tests//test_a.py",),
    "inner-dot": ("tests/./test_a.py",),
    "leading-slash": ("/tests/test_a.py",),
    "trailing-slash": ("tests/test_a.py/",),
    "above-the-root": ("../tests/test_a.py",),
    "only-dot": (".",),
    "only-dot-dot": ("..",),
    "empty-entry": ("",),
    "empty-entry-beside-a-good-one": ("tests/test_a.py", ""),
    "backslash": ("tests\\test_a.py",),
    # a file the checkout lacks, or no file at all
    "missing-file": ("tests/test_missing.py",),
    "missing-file-with-a-test": ("tests/test_missing.py::test_alpha",),
    "missing-beside-a-good-one": ("tests/test_a.py", "tests/test_missing.py"),
    "good-after-a-missing-one": ("tests/test_missing.py", "tests/test_a.py"),
    "wrong-folder": ("test_a.py",),
    "a-folder": ("tests",),
    "a-folder-with-a-test": ("tests/dir::test_in_dir",),
    "no-file-before-the-test": ("::test_alpha",),
    # a node id whose file exists but defines no such test (a top-level `def test_…` only)
    "no-such-test": ("tests/test_a.py::test_gamma",),
    "a-longer-name": ("tests/test_a.py::test_alpha_",),
    "another-case": ("tests/test_a.py::Test_Alpha",),
    "a-parametrized-id": ("tests/test_a.py::test_alpha[1]",),
    "a-method-in-a-class": ("tests/sub/test_b.py::test_inner",),
    "a-class-path": ("tests/sub/test_b.py::TestX::test_inner",),
    "a-class": ("tests/sub/test_b.py::TestX",),
    "a-comment": ("tests/test_c.py::test_commented",),
    "a-string": ("tests/test_c.py::test_text",),
    "an-assignment": ("tests/test_c.py::test_assigned",),
    "an-import": ("tests/test_c.py::test_imported",),
    "a-file-that-does-not-parse": ("tests/test_broken.py::test_x",),
    "a-good-test-beside-a-bad-one": ("tests/test_a.py::test_alpha", "tests/test_a.py::test_gamma"),
    # an empty name after `::`
    "empty-name": ("tests/test_a.py::",),
    "blank-name": ("tests/test_a.py:: ",),
    # wrong type
    "none-inside": (None,),
    "number-inside": (5,),
    "bytes-inside": (b"tests/test_a.py",),
    "none-beside-a-good-one": ("tests/test_a.py", None),
    "nested-list": (["tests/test_a.py"],),
    "a-bare-string": "tests/test_a.py",
    "no-list-at-all": None,
    "a-number": 5,
}


def checkout(tmp_path: Path) -> Path:
    return tree_with(tmp_path / "checkout", CHECKOUT)


def test_document_tests_the_real_list_is_good(ci: Any) -> None:
    """Positive: the module's list, read in this checkout, gives the same list back — every
    entry's file is there and every node id's test is defined at the top of its file (read here with
    `ast`, apart from the script)."""
    got = ci.document_tests(ROOT)
    assert got is not None
    assert list(got) == list(ci.DOCUMENT_TESTS)
    assert len(set(got)) == len(got)
    for entry in got:
        path, sep, name = entry.partition("::")
        assert (ROOT / path).is_file(), entry
        if sep:
            tree = ast.parse((ROOT / path).read_text(encoding="utf-8"))
            defined = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}
            assert name in defined, entry


def test_document_tests_the_default_is_the_modules_list(ci: Any) -> None:
    assert ci.document_tests(ROOT) == ci.document_tests(ROOT, ci.DOCUMENT_TESTS)


@pytest.mark.parametrize("entries", GOOD_LISTS, ids=lambda e: "+".join(e))
def test_document_tests_a_good_list_is_given_back_in_order(
    ci: Any, tmp_path: Path, entries: tuple[str, ...]
) -> None:
    """Positive: files, and node ids of top-level tests, in a made-up checkout: given back as
    they are, in their order."""
    got = ci.document_tests(checkout(tmp_path), entries)
    assert got is not None
    assert list(got) == list(entries)


@pytest.mark.parametrize("name", sorted(BAD_LISTS))
def test_document_tests_a_bad_list_is_none(ci: Any, tmp_path: Path, name: str) -> None:
    """Negative: an empty list, a duplicate, an odd segment, a missing file, a node id of a test
    the file does not define, an empty name after `::`, a wrong type — no list: one bad entry
    spoils the whole list, a good one beside it does not save it."""
    assert ci.document_tests(checkout(tmp_path), BAD_LISTS[name]) is None


def test_document_tests_a_root_that_is_no_folder_is_none(ci: Any, tmp_path: Path) -> None:
    """Negative: a checkout that is not there gives no list, whatever the entries."""
    assert ci.document_tests(tmp_path / "nowhere", ("tests/test_a.py",)) is None
    assert ci.document_tests(tmp_path / "nowhere", ("tests/test_a.py::test_alpha",)) is None


def test_cli_document_tests_prints_the_real_list(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch
) -> None:
    """Positive: from the repository's folder the command prints the module's list, one entry per
    line, and exits 0; it takes no option and reads the current folder as the checkout."""
    env.chdir(ROOT)
    res = raw_cli(ci, capsys, ["document-tests"])
    assert res.code == 0, res.err
    assert res.text == "".join(f"{entry}\n" for entry in ci.DOCUMENT_TESTS)
    assert res.text.count("\n") == len(ci.DOCUMENT_TESTS)


@pytest.mark.parametrize("entries", GOOD_LISTS, ids=lambda e: "+".join(e))
def test_cli_document_tests_reads_the_current_folder_and_the_list_as_it_is(
    ci: Any,
    capsys: pytest.CaptureFixture[str],
    env: pytest.MonkeyPatch,
    tmp_path: Path,
    entries: tuple[str, ...],
) -> None:
    """Positive: the command checks the current folder against the module's list as it is when
    called — a made-up checkout and a list put in its place — and prints exactly that list."""
    env.chdir(checkout(tmp_path))
    env.setattr(ci, "DOCUMENT_TESTS", entries)
    res = raw_cli(ci, capsys, ["document-tests"])
    assert res.code == 0, res.err
    assert res.text == "".join(f"{entry}\n" for entry in entries)


@pytest.mark.parametrize("name", sorted(BAD_LISTS))
def test_cli_document_tests_a_bad_list_prints_nothing_and_exits_1(
    ci: Any,
    capsys: pytest.CaptureFixture[str],
    env: pytest.MonkeyPatch,
    tmp_path: Path,
    name: str,
) -> None:
    """Negative: a bad list — nothing on standard output (the workflow redirects it into the file
    the tests are read from, so an empty file and a failed step are all that is left), the reason
    on standard error, exit 1: never a partial list."""
    env.chdir(checkout(tmp_path))
    env.setattr(ci, "DOCUMENT_TESTS", BAD_LISTS[name])
    res = raw_cli(ci, capsys, ["document-tests"])
    assert res.code == 1, name
    assert res.text == ""
    assert res.err.strip(), name


@pytest.mark.parametrize("extra", [["--list"], ["tests/test_a.py"], ["--root", "."], [""]])
def test_cli_document_tests_takes_no_option(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch, extra: list[str]
) -> None:
    """Negative: an option or an argument is a wrong command line (exit 2); nothing is printed."""
    env.chdir(ROOT)
    res = raw_cli(ci, capsys, ["document-tests", *extra])
    assert res.code == 2
    assert res.text == ""


def test_document_tests_runs_as_a_program(tmp_path: Path) -> None:
    """`python scripts/ci_select.py document-tests` from the repository's folder prints the list and
    exits 0; from a folder that is no checkout it prints nothing and exits 1 — neither needs a
    token or a network."""
    clean = {k: v for k, v in os.environ.items() if k not in ENV_NAMES}
    done = subprocess.run(
        [sys.executable, str(SCRIPT), "document-tests"],
        capture_output=True,
        text=True,
        env=clean,
        timeout=60,
        check=False,
        cwd=ROOT,
    )
    assert done.returncode == 0, done.stderr
    lines = done.stdout.splitlines()
    assert lines
    assert len(set(lines)) == len(lines)
    assert all("::" in line or line.endswith(".py") for line in lines)
    elsewhere = subprocess.run(
        [sys.executable, str(SCRIPT), "document-tests"],
        capture_output=True,
        text=True,
        env=clean,
        timeout=60,
        check=False,
        cwd=tmp_path,
    )
    assert elsewhere.returncode == 1
    assert elsewhere.stdout == ""
    assert elsewhere.stderr.strip()


# --- static checks of the script -----------------------------------------------------------


def script_tree() -> ast.Module:
    assert SCRIPT.is_file(), "scripts/ci_select.py is missing"
    return ast.parse(SCRIPT.read_text(encoding="utf-8"), feature_version=(3, 12))


def test_script_parses_as_python_312() -> None:
    """The selection job runs the script on the runner's Python (3.12): the grammar is 3.12's
    (as far as `ast` checks it), and nothing of 3.14's syntax (template strings) is used."""
    tree = script_tree()
    assert not [n for n in ast.walk(tree) if type(n).__name__ in ("TemplateStr", "Interpolation")]
    future = [n for n in tree.body if isinstance(n, ast.ImportFrom) and n.module == "__future__"]
    assert future
    assert any(a.name == "annotations" for n in future for a in n.names)


FORBIDDEN_MODULES = {
    "urllib",
    "http",
    "socket",
    "ssl",
    "ftplib",
    "smtplib",
    "telnetlib",
    "xmlrpc",
    "requests",
    "httpx",
    "aiohttp",
    "urllib3",
}


def test_script_imports_only_the_standard_library_and_no_network_module() -> None:
    """No network code in the script: standard library only, no urllib, http, socket or ssl."""
    tree = script_tree()
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0, "relative imports"
            imported.add((node.module or "").split(".")[0])
    assert imported
    assert not imported & FORBIDDEN_MODULES, imported & FORBIDDEN_MODULES
    assert imported <= set(sys.stdlib_module_names) | {"__future__"}, imported - set(
        sys.stdlib_module_names
    )
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "__import__"
        ):
            raise AssertionError("dynamic import")


def doc_free_strings(tree: ast.Module) -> Iterator[str]:
    docstrings = {
        id(node.body[0].value)
        for node in ast.walk(tree)
        if isinstance(node, ast.Module | ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)
        and node.body
        and isinstance(node.body[0], ast.Expr)
        and isinstance(node.body[0].value, ast.Constant)
    }
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and id(node) not in docstrings
        ):
            yield node.value


def test_script_calls_no_uv_gh_or_curl_and_no_pip_compile() -> None:
    """The script fetches nothing and resolves nothing: no `uv`, `gh` or `curl` command, no
    `uv pip compile` (the steps do that work)."""
    tree = script_tree()
    for text in doc_free_strings(tree):
        assert text not in {"uv", "gh", "curl"}, text
        assert not text.startswith(("uv ", "gh ", "curl ")), text
        assert "pip compile" not in text, text
    for node in ast.walk(tree):
        if (
            not isinstance(node, ast.Call)
            or not node.args
            or not isinstance(node.args[0], ast.List)
        ):
            continue
        func = node.func
        name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
        first = node.args[0].elts[0] if node.args[0].elts else None
        if name in {"run", "Popen", "check_output", "check_call", "call"} and isinstance(
            first, ast.Constant
        ):
            assert first.value == "git", f"only git is called, not {first.value!r}"


def test_script_reads_no_token() -> None:
    """The token stays in the steps that call `gh api` or download: never in the script."""
    source = SCRIPT.read_text(encoding="utf-8")
    assert "GH_TOKEN" not in source
    assert "GITHUB_TOKEN" not in source
    assert "github-token" not in source


ALLOWED_ENV = {
    "MARKER_OK",
    "MARKER_RUN",
    "MARKER_DIGEST_HA",
    "MARKER_DIGEST_HA_MINIMUM",
    "MARKER_PACKAGES_HA",
    "MARKER_PACKAGES_HA_MINIMUM",
    "MARKER_EVIDENCE_DATE",
    "ImageOS",
    "ImageVersion",
    "GITHUB_STEP_SUMMARY",
}


def env_problems(tree: ast.Module) -> list[str]:
    """Every read of the environment in `tree` that is not one of the ten named variables.

    A key is either a constant string among the ten, or a value looked up (`TABLE[x]`) in a
    module-level table (a dict, tuple or list display) whose entries are all constant strings
    among the ten. Any other computed key — an f-string, a concatenation, a bare variable, a call
    — is a problem, as is the environment used as a whole (`dict(os.environ)`, a loop over it).
    """
    parents = {id(child): node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    tables: set[str] = set()
    for stmt in tree.body:
        if isinstance(stmt, ast.Assign | ast.AnnAssign) and stmt.value is not None:
            targets = stmt.targets if isinstance(stmt, ast.Assign) else [stmt.target]
            display = stmt.value
            if isinstance(display, ast.Dict):
                entries = display.values
            elif isinstance(display, ast.Tuple | ast.List):
                entries = display.elts
            else:
                continue
            if entries and all(
                isinstance(e, ast.Constant) and e.value in ALLOWED_ENV for e in entries
            ):
                tables.update(t.id for t in targets if isinstance(t, ast.Name))
    problems: list[str] = []

    def key_ok(key: ast.expr) -> bool:
        if isinstance(key, ast.Constant):
            return key.value in ALLOWED_ENV
        return (
            isinstance(key, ast.Subscript)
            and isinstance(key.value, ast.Name)
            and key.value.id in tables
        )

    def check(key: ast.expr | None, where: ast.AST) -> None:
        if key is None or not key_ok(key):
            problems.append(ast.unparse(where))

    for node in ast.walk(tree):
        is_environ = (isinstance(node, ast.Attribute) and node.attr == "environ") or (
            isinstance(node, ast.Name) and node.id == "environ"
        )
        if is_environ:
            parent = parents[id(node)]
            if isinstance(parent, ast.Subscript) and parent.value is node:
                check(parent.slice, parent)
            elif isinstance(parent, ast.Compare) and node in parent.comparators:
                check(parent.left, parent)
            elif isinstance(parent, ast.Attribute) and parent.attr in {"get", "__getitem__"}:
                call = parents[id(parent)]
                if isinstance(call, ast.Call) and call.args:
                    check(call.args[0], call)
                else:
                    problems.append(ast.unparse(parent))
            else:
                problems.append(f"environ used as a whole: {ast.unparse(parent)}")
        if isinstance(node, ast.Call):
            func = node.func
            name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
            if name == "getenv":
                check(node.args[0] if node.args else None, node)
    for text in doc_free_strings(tree):
        if (
            re.fullmatch(r"(MARKER|GITHUB|GH|RUNNER|INPUT)_[A-Z_]+", text)
            and text not in ALLOWED_ENV
        ):
            problems.append(f"a name that is not among the ten: {text}")
    return problems


def test_script_reads_no_environment_variable_but_those_named() -> None:
    """The interface names ten variables; any other (a token, a path) is not read, and a key
    that is not a constant string is a value looked up in the script's one table of names."""
    assert env_problems(script_tree()) == []


@pytest.mark.parametrize(
    "source",
    [
        'import os\nx = os.environ.get("HOME")\n',
        'import os\nx = os.environ["GH_TOKEN"]\n',
        'import os\nx = os.getenv("PATH")\n',
        'import os\nx = os.environ.get(f"X_{y}")\n',
        'import os\nx = os.environ["A" + b]\n',
        'import os\nx = os.environ.get("MARKER_" + name)\n',
        "import os\nx = os.environ.get(name)\n",
        'import os\nx = os.getenv(f"MARKER_{name}")\n',
        'import os\nx = "A" in os.environ\n',
        "import os\nx = dict(os.environ)\n",
        "import os\nfor k in os.environ:\n    pass\n",
        'import os\nT = {"ha": "MARKER_OK", "z": "HOME"}\nx = os.environ.get(T[g])\n',
        'import os\nT = {"ha": "MARKER_OK"}\nx = os.environ.get(U[g])\n',
        'from os import environ\nx = environ.get(f"{a}")\n',
    ],
)
def test_the_environment_check_refuses_other_reads(source: str) -> None:
    """The check itself: another variable, a token, a computed key (f-string, concatenation, a
    bare variable), a table with a foreign name, or the whole environment is refused."""
    assert env_problems(ast.parse(source))


@pytest.mark.parametrize(
    "source",
    [
        'import os\nx = os.environ.get("MARKER_OK", "")\n',
        'import os\nx = os.environ["ImageOS"]\n',
        'import os\nx = os.getenv("GITHUB_STEP_SUMMARY")\n',
        'import os\nx = "MARKER_RUN" in os.environ\n',
        'import os\nT = {"ha": "MARKER_DIGEST_HA", "m": "MARKER_DIGEST_HA_MINIMUM"}\n'
        "x = os.environ.get(T[g], '')\n",
        'import os\nT = ("MARKER_OK", "MARKER_RUN")\nx = os.environ.get(T[0])\n',
    ],
)
def test_the_environment_check_accepts_the_named_reads(source: str) -> None:
    """The check itself: a named variable, and a value from the table of named ones, pass."""
    assert env_problems(ast.parse(source)) == []


# --- gaps found in review: the marker's writing, foreign files, path segments, ----------------
# --- abbreviated options, over-long numbers ------------------------------------------------


@pytest.mark.parametrize("raw", [None, "", "True", "TRUE", "yes", "1", "on", "maybe"])
def test_cli_write_marker_anything_but_exactly_false_writes_none(
    ci: Any,
    capsys: pytest.CaptureFixture[str],
    env: pytest.MonkeyPatch,
    tmp_path: Path,
    raw: str | None,
) -> None:
    """Negative: with every job tested and every result success, a MARKER_OK that is unset,
    empty or anything but exactly `false` — and no MARKER_EVIDENCE_DATE — writes no marker. Only
    `false` says the page's jobs tested; anything else means they may have confirmed, and a
    marker written then would carry the run's date as its evidence, so the 7 days would renew
    themselves."""
    if raw is not None:
        env.setenv("MARKER_OK", raw)
    out = tmp_path / "marker.json"
    argv = write_marker_argv(put_dir(tmp_path / "d", both_groups_tested()), out)
    assert_not_written(cli(ci, capsys, argv), out)


def test_cli_write_marker_an_evidence_date_after_the_run_writes_none(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Negative: a marker accepted whose evidence date is after the run's own date → no marker."""
    marker_env(env, MARKER_EVIDENCE_DATE=ts(NOW + dt.timedelta(hours=1)))
    out = tmp_path / "marker.json"
    argv = write_marker_argv(put_dir(tmp_path / "d", both_groups_tested()), out)
    assert_not_written(cli(ci, capsys, argv), out)


def test_build_marker_an_evidence_date_after_the_run_writes_none(ci: Any) -> None:
    """Negative: `marker_ok` with an accepted evidence date an hour after the run → no marker."""
    marker, message = build(ci, marker_ok=True, accepted_evidence=NOW + dt.timedelta(hours=1))
    assert marker is None
    assert message


FOREIGN_FILES = {
    f"coverage.ha-{BEYOND}": "binary coverage data",
    "installed.other-1.txt": installed_text("other", "1", LISTS["ha"]),
    "sub/installed.ha-core.txt": installed_text("ha", "core", LISTS["ha"]),
    "confirmed.ha-minimum-9": confirmed_text("ha-minimum", "9"),
    record_name("ha", BEYOND): record_text("1"),
    record_name("ha-minimum", "core"): record_text("1"),
    "sub/" + record_name("ha", "1"): record_text("1"),
    record_name("other", "1"): record_text("1"),
}


@pytest.mark.parametrize("name", sorted(FOREIGN_FILES))
def test_build_marker_a_foreign_file_beside_the_good_ones_writes_none(ci: Any, name: str) -> None:
    """Negative: a file that is not one of the two groups' parts (another part, a part beyond
    the count, another group, a subfolder, the core's record, a confirmed file of a part that
    does not exist) → no marker."""
    files = both_groups_tested()
    # Per version: every part's coverage and list, and a record for each part beside the core.
    assert len(files) == 2 * (2 * len(PART_NAMES) + len(DEALT))
    assert name not in files
    files[name] = FOREIGN_FILES[name]
    marker, message = build(ci, files=files)
    assert marker is None
    assert message


@pytest.mark.parametrize(
    ("group", "part"),
    [("ha-minimum", LAST), ("ha", FIRST)],
    ids=["content-says-the-other-group", "content-says-another-part"],
)
def test_build_marker_an_installed_file_naming_another_group_or_part_writes_none(
    ci: Any, group: str, part: str
) -> None:
    """Negative: the last part's installed file whose own header says another group or another
    part — a file in the wrong place, whatever its digest — → no marker."""
    files = both_groups_tested()
    assert (group, part) != ("ha", LAST)  # not the file's own header
    files[f"installed.ha-{LAST}.txt"] = installed_text(group, part, LISTS["ha"])
    marker, message = build(ci, files=files)
    assert marker is None
    assert message


PATH_SEGMENTS = [
    # The first group (under `docs/en/`) is refused by the list itself, whatever the
    # segment check does: list-level negatives, kept as extra cover. The `docs/images/` samples
    # below them are the ones that reach the segment check.
    "docs/en/development/../../custom_components/x.py",
    "docs/en/development/../../../custom_components/x.py",
    "docs/en//development/x.md",
    "docs//en/development/x.md",
    "docs/en/development/./x.md",
    "docs/./en/development/x.md",
    "docs/en/development/..",
    "docs/en/development/../x.md",
    "docs/en/development//x.md",
    "docs/images/../../custom_components/x.py",
    "docs/images/./a.png",
    "docs/images/../x.md",
    "docs/images/../README.md",
    "docs/images//a.png",
    "docs/images/sub/../a.png",
    "docs/en/../README.md",
    "docs/en/technical/.",
]


@pytest.mark.parametrize("path", PATH_SEGMENTS)
def test_documents_only_a_path_with_odd_segments_is_not_documents_only(ci: Any, path: str) -> None:
    """Negative: `..`, `.` or an empty segment can lead out of the folder a pattern names, so a
    path that has one is not documents only — alone or beside a good document."""
    assert ci.documents_only([path]) is False
    assert ci.documents_only(["docs/images/a.png", path]) is False
    assert ci.documents_only([path, "docs/images/b.png"]) is False


@pytest.mark.parametrize("group", ["ha", "ha-minimum"])
@pytest.mark.parametrize("part", PART_NAMES)
def test_gather_a_confirmed_part_with_an_installed_file_fails(
    ci: Any, group: str, part: str
) -> None:
    """Negative: a part with its confirmed file and also an installed file (a tested part's
    file), and no coverage, is neither tested nor confirmed → failed, never confirmed."""
    files = confirmed_files(group)
    files[f"installed.{group}-{part}.txt"] = installed_text(group, part, LISTS[group])
    case, message = gather(ci, files, group=group, digest=DIGESTS[group])
    assert case == "failed"
    assert message


def abbreviated(argv: list[str], full: str, short: str) -> list[str]:
    """`argv` (in `--name=value` form) with the option `full` spelt as its prefix `short`."""
    assert any(a.startswith(f"{full}=") for a in argv), full
    return [short + a[len(full) :] if a.startswith(f"{full}=") else a for a in argv]


NO_CONFIRMATION = (
    "outcome=run",
    "outcome=documents_only",
    "outcome=documents",
    "documents_only=true",
    "documents=true",
    "marker_ok=true",
    "same=true",
)


@pytest.mark.parametrize(
    ("full", "short"),
    [
        ("--selection-result", "--sel"),
        ("--selection-result", "--selection"),
        ("--documents-only", "--doc"),
        ("--documents", "--docum"),
        ("--refused", "--ref"),
        ("--run", "--ru"),
    ],
)
def test_cli_gate_takes_full_option_names_only(
    ci: Any,
    capsys: pytest.CaptureFixture[str],
    env: pytest.MonkeyPatch,
    full: str,
    short: str,
) -> None:
    """Negative: an abbreviated option of `gate` is a wrong command line (exit 2) and prints no
    outcome — argparse would take a unique prefix, which a typo could turn into another option."""
    argv = abbreviated(equals_form(gate_argv("success", "run")), full, short)
    res = cli(ci, capsys, argv, raw=True)
    assert res.code == 2
    assert not [line for line in res.lines if line in NO_CONFIRMATION]
    assert res.lines == []


@pytest.mark.parametrize(
    ("full", "short"),
    [
        ("--documents", "--docum"),
        ("--documents-result", "--documents-r"),
        ("--documents-result", "--documents-res"),
        ("--ha-result", "--ha-r"),
    ],
)
def test_cli_verdict_takes_full_option_names_only(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch, full: str, short: str
) -> None:
    """Negative: an abbreviated option of `verdict` — the lane's two included — is a wrong command
    line (exit 2): the lane's `success` is never read from a half-spelt name."""
    argv = abbreviated(
        equals_form(verdict_argv("success", "documents", documents="success")), full, short
    )
    res = cli(ci, capsys, argv, raw=True)
    assert res.code == 2
    assert res.lines == []


@pytest.mark.parametrize(
    ("full", "short"),
    [
        ("--event", "--ev"),
        ("--head-branch", "--head-b"),
        ("--repository-id", "--repository"),
        ("--tree", "--tre"),
        ("--before", "--bef"),
        ("--switch", "--sw"),
        ("--artifacts", "--art"),
        ("--runs", "--ru"),
        ("--marker", "--mar"),
    ],
)
def test_cli_select_takes_full_option_names_only(
    ci: Any,
    capsys: pytest.CaptureFixture[str],
    env: pytest.MonkeyPatch,
    tmp_path: Path,
    full: str,
    short: str,
) -> None:
    """Negative: an abbreviated option of `select` (`--bef=…` for `--before=…`) → exit 2 and no
    `documents_only=true`, `marker_ok=true` or outcome on standard output."""
    argv = equals_form(
        select_argv(None, event="push", base="qas", before="0" * 40, tmp_path=tmp_path)
    )
    res = cli(ci, capsys, abbreviated(argv, full, short), raw=True)
    assert res.code == 2
    assert not [line for line in res.lines if line in NO_CONFIRMATION]
    assert res.lines == []


@pytest.mark.parametrize(
    ("full", "short"),
    [("--group", "--gr"), ("--part", "--pa"), ("--freeze", "--fre"), ("--out-dir", "--out")],
)
def test_cli_compare_takes_full_option_names_only(
    ci: Any,
    capsys: pytest.CaptureFixture[str],
    env: pytest.MonkeyPatch,
    tmp_path: Path,
    full: str,
    short: str,
) -> None:
    """Negative: an abbreviated option of `compare` → exit 2, no `same=true`, nothing written —
    though the packages and the marker would have made it `same=true` in full."""
    marker_env(env)
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    freeze = freeze_file(tmp_path, listing(LISTS["ha"]))
    argv = abbreviated(equals_form(compare_argv(freeze, out_dir)), full, short)
    res = cli(ci, capsys, argv, raw=True)
    assert res.code == 2
    assert not [line for line in res.lines if line in NO_CONFIRMATION]
    assert res.lines == []
    assert written(out_dir) == []


# -- over-long numbers: never a crash, always the cautious value --

BIG = "9" * 5000  # beyond the 4300 digits Python converts to an int by default
BIG_INT = 10**5000


def plain_cwd(env: pytest.MonkeyPatch, tmp_path: Path) -> None:
    plain = tmp_path / "plain"
    plain.mkdir()
    env.chdir(plain)
    env.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))


@needs_git
@pytest.mark.parametrize("option", ["repo_id", "head_repo"])
def test_cli_select_an_over_long_repository_id_runs_everything(
    ci: Any,
    capsys: pytest.CaptureFixture[str],
    env: pytest.MonkeyPatch,
    tmp_path: Path,
    repo_factory: Any,
    option: str,
) -> None:
    """Negative: a 5000-digit `--repository-id` or `--head-repository-id` does not crash the
    script: exit 0, `run=true`, `marker_ok=false`, never documents only (code changed)."""
    repo, base_sha, tree = repo_factory("code")
    env.chdir(repo)
    res = cli(
        ci,
        capsys,
        select_argv(None, tree=tree, base_sha=base_sha, tmp_path=tmp_path, **{option: BIG}),
    )
    check_select_output(res, "run")


@pytest.mark.parametrize("what", ["marker-run", "artifact-id", "run-id", "run-file-name"])
def test_cli_pick_and_select_an_over_long_number_in_the_lookup_never_crash(
    ci: Any,
    capsys: pytest.CaptureFixture[str],
    env: pytest.MonkeyPatch,
    tmp_path: Path,
    what: str,
) -> None:
    """Negative: a 5000-digit number as the marker's run, an artifact's id, a run document's id
    or a run file's name → no crash: `pick` prints `marker_run=` and `select` runs everything
    with `marker_ok=false`, both exit 0."""
    tree = TREE
    files = write_world(tmp_path, tree)
    artifacts = Path(files["artifacts"])
    runs = Path(files["runs"])
    placeholder = '"@@BIG@@"'
    if what == "marker-run":
        marker = Path(files["marker"])
        marker.write_text(
            marker.read_text(encoding="utf-8").replace(f'"run_id": {RUN_ID}', f'"run_id": {BIG}'),
            encoding="utf-8",
        )
    elif what == "artifact-id":
        document = json.loads(artifacts.read_text(encoding="utf-8"))
        document["artifacts"][0]["id"] = "@@BIG@@"
        artifacts.write_text(json.dumps(document).replace(placeholder, BIG), encoding="utf-8")
    else:
        document = json.loads(artifacts.read_text(encoding="utf-8"))
        # A file's name takes at most 255 bytes: 200 digits there (far beyond any run id), and
        # 5000 where the number is inside a file's content.
        digits = "9" * 200 if what == "run-file-name" else BIG
        document["artifacts"][0]["workflow_run"]["id"] = "@@BIG@@"
        artifacts.write_text(json.dumps(document).replace(placeholder, digits), encoding="utf-8")
        run = json.loads((runs / f"run-{RUN_ID}.json").read_text(encoding="utf-8"))
        (runs / f"run-{RUN_ID}.json").unlink()
        run["id"] = "@@BIG@@"
        name = f"run-{RUN_ID}.json" if what == "run-id" else f"run-{digits}.json"
        (runs / name).write_text(json.dumps(run).replace(placeholder, digits), encoding="utf-8")
    picked = cli(ci, capsys, pick_argv(files, tree=tree))
    assert picked.code == 0
    assert len(picked.lines) == 1
    assert picked.lines[0].startswith("marker_run=")
    plain_cwd(env, tmp_path)
    res = cli(ci, capsys, select_argv(files, tree=tree, base_sha="1" * 40))
    check_select_output(res, "run")


def test_cli_compare_an_over_long_marker_run_is_not_the_same(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Negative: a 5000-digit MARKER_RUN → `same=false`, exit 0, no confirmed file, no crash."""
    marker_env(env, run=BIG)
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    res = cli(ci, capsys, compare_argv(freeze_file(tmp_path, listing(LISTS["ha"])), out_dir))
    assert res.code == 0
    assert res.lines == ["same=false"]
    assert not [n for n in written(out_dir) if n.startswith("confirmed.")]


def test_cli_gather_an_over_long_marker_run_is_not_confirmed(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Negative: a 5000-digit MARKER_RUN with every part's confirmed file → failed (exit 1), never
    confirmed, no crash."""
    marker_env(env, run=BIG)
    res = cli(ci, capsys, gather_argv(put_dir(tmp_path / "d", confirmed_files("ha"))))
    assert res.values.get("case") == "failed"
    assert res.code == 1


def test_confirmed_ok_and_gather_over_long_numbers_are_cautious(ci: Any) -> None:
    """Negative: files that name a 5000-digit run, or an accepted run that is one, are not
    confirmed — and nothing raises."""
    huge_text = confirmed_text("ha", "core").replace(
        f'"marker_run": {RUN_ID}', f'"marker_run": {BIG}'
    )
    files = confirmed_files("ha")
    files["confirmed.ha-core"] = huge_text
    assert confirmed_ok(ci, files) is False
    assert gather(ci, files)[0] == "failed"
    assert confirmed_ok(ci, confirmed_files("ha"), run=BIG_INT) is False
    assert gather(ci, confirmed_files("ha"), run=BIG_INT)[0] == "failed"


def test_pure_functions_over_long_numbers_do_not_raise(ci: Any) -> None:
    """Negative: ints of 5000 digits in the repository ids, an artifact's and a run's id, a
    marker's run and PyPI's versions → cautious values, no exception."""
    event = make_event(ci, "pull_request", "qas", "claude/t", head_repo=BIG_INT, repo=BIG_INT)
    assert ci.select(event, CODE, False, None).run is True
    entry = good_entry(art_id=BIG_INT)
    entry["workflow_run"].update(id=BIG_INT, repository_id=REPO_ID, head_repository_id=REPO_ID)
    got = pick(ci, [entry], {BIG_INT: good_run(run_id=BIG_INT)})
    assert got is None or got.run_id == BIG_INT
    assert accept(ci, good_marker(run_id=BIG_INT)) is None
    assert accept(ci, good_marker(run_attempt=BIG_INT)) is None
    version = "1." + "9" * 5000
    document = {"releases": {"1.0": FILE_OK, version: FILE_OK}}
    assert ci.newest_pypi(document) in (None, "1.0", version)
    assert ci.differs({"a": version}, {"a": "1.0"}) == {"a": True}


def test_cli_compare_upstream_an_over_long_pypi_version_still_prints_its_outputs(
    ci: Any, capsys: pytest.CaptureFixture[str], env: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Negative: a 5000-digit version in PyPI's document → both outputs, exit 0 (the
    comparison either finds the number or fails, so its warning runs; it never crashes)."""
    document = {"releases": {"1.0": FILE_OK, "1." + "9" * 5000: FILE_OK}}
    res = cli(ci, capsys, upstream_argv(tmp_path, pypi_doc=document))
    upstream_values(res)


# --- the lane's guard ----------------------------------------------------------------------
#
# The lane runs the tests that read documents (`DOCUMENT_TESTS`). This guard keeps that list
# true, heuristically (a missed read only delays a finding: the next whole run shows it, and
# nothing reaches `main` untested): every file of the guarded folders that holds a code string
# naming a document is a listed test (or a node id's file), or is excused here with its reason.
# A code string names a document where it ends in `.md` or a picture type, or has `docs` as a path
# segment — a constant, a piece of an f-string (`f"docs/{lang}/x.md"` leaves `docs/` and `/x.md`),
# one part of a joined path (`ROOT / "docs" / lang / "x.md"`), the top-level documents' names (all
# of which end in `.md`). A docstring, a comment, a sentence (a string with a space) and a web
# address read nothing. A picture is read by the link check of `tests/test_docs.py` alone.
# This file is left out: its own strings are the examples.

# `frontend/src` and `frontend/e2e` stay for the VTherm Dashboard item (a folder that does not
# exist is skipped); the step plan GH, 4.2, 6.
GUARDED_FOLDERS = ["tests", "frontend/src", "frontend/e2e", "scripts", "sim"]
SELF = "tests/test_ci_select.py"
SELECTOR = "scripts/ci_select.py"  # holds the lane's lists itself, as data
CODE_SUFFIXES = {".py", ".ts", ".tsx", ".js", ".mjs"}
PICTURE_READER = "tests/test_docs.py"  # the link check: that a linked picture exists
_LITERAL = re.compile(r"""(["'`])((?:\\.|(?!\1)[^\\\n])*)\1""")
_CONCAT = re.compile(r"""(["'])([^"'\n]*)\1\s*\+\s*(["'])([^"'\n]*)\3""")
_JOIN = re.compile(r"(?:join|resolve)\(([^()]*)\)")


def _typescript_candidates(source: str) -> list[tuple[str, bool]]:
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.S)
    source = re.sub(r"(^|\s)//.*$", r"\1", source, flags=re.M)
    previous = None
    while previous != source:
        previous = source
        source = _CONCAT.sub(lambda m: '"' + m.group(2) + m.group(4) + '"', source)
    found: list[tuple[str, bool]] = []
    for line in source.splitlines():
        anchored = bool(re.search(r"readFile|readFileSync|resolve\(|join\(", line))
        found.extend((m.group(2), anchored) for m in _LITERAL.finditer(line))
        for call in _JOIN.finditer(line):
            parts = [m.group(2) for m in _LITERAL.finditer(call.group(1))]
            if parts:
                found.append(("/".join(parts), anchored))
    return found


def _python_strings(source: str) -> list[str] | None:
    """Every string constant of a Python file — a piece of an f-string and a part of a joined path
    included — but no docstring; None where the file does not parse."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return None
    docstrings: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
            first = node.body[0] if node.body else None
            if (
                isinstance(first, ast.Expr)
                and isinstance(first.value, ast.Constant)
                and isinstance(first.value.value, str)
            ):
                docstrings.add(id(first.value))
    return [
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and id(node) not in docstrings
    ]


def _path_like(text: str) -> bool:
    """A sentence (any white space), an empty string and a web address name no path."""
    return (
        bool(text)
        and not any(c.isspace() for c in text)
        and not text.startswith(("http://", "https://"))
    )


def _names_a_document(text: str) -> bool:
    """A code string that names a document: it ends in `.md` or a picture type, or has `docs` as a
    path segment."""
    return _path_like(text) and (
        text.endswith((".md", *PICTURE_SUFFIXES)) or "docs" in text.split("/")
    )


def _names_the_pictures_folder(strings: Iterable[str]) -> bool:
    """`docs` and `images` as path segments in the file's strings, whole (`docs/images/a.png`) or
    in parts (`ROOT / "docs" / "images" / "a.png"`): the pictures live nowhere else."""
    words = [text.split("/") for text in strings if _path_like(text)]
    return any("docs" in w for w in words) and any("images" in w for w in words)


def lane_guard_findings(
    base: Path,
    listed: Iterable[str],
    excused: Mapping[str, str],
    *,
    skip: tuple[str, ...] = (SELF, SELECTOR),
) -> list[str]:
    """What is wrong with the lane's list under the guarded folders of `base`: a file that names
    a document and is neither listed (a node id counts by its file) nor excused; an excuse with no
    reason; a listed or excused file that is gone or names no document any more; a picture named
    anywhere but by the link check."""
    found: dict[str, list[str]] = {}
    findings: list[str] = []
    for folder in GUARDED_FOLDERS:
        for path in sorted((base / folder).rglob("*")) if (base / folder).is_dir() else []:
            relative = path.relative_to(base).as_posix()
            if (
                not path.is_file()
                or relative in skip
                or "node_modules" in path.parts
                or "__pycache__" in path.parts
                or path.suffix not in CODE_SUFFIXES
            ):
                continue
            source = path.read_text(encoding="utf-8", errors="replace")
            if path.suffix == ".py":
                strings = _python_strings(source)
                if strings is None:
                    findings.append(f"{relative}: does not parse, so it cannot be searched")
                    continue
            else:
                strings = [text for text, _ in _typescript_candidates(source)]
            names = [text for text in strings if _names_a_document(text)]
            if names:
                found[relative] = names
            if relative != PICTURE_READER and _names_the_pictures_folder(strings):
                findings.append(f"{relative}: names the pictures' folder (`docs` and `images`)")
    listed_files = {entry.partition("::")[0] for entry in listed}
    for relative, names in sorted(found.items()):
        if relative in listed_files:
            continue
        if relative not in excused:
            findings.append(f"{relative}: names a document, {names[0]}, and is not in the lane")
        elif not excused[relative].strip():
            findings.append(f"{relative}: excused with no reason")
    for relative in sorted(listed_files):
        if not (base / relative).is_file():
            findings.append(f"{relative}: listed for the lane, and gone")
        elif relative not in found:
            findings.append(f"{relative}: listed for the lane, and names no document")
    for relative in sorted(excused):
        if relative in listed_files:
            findings.append(f"{relative}: excused, and listed for the lane")
        elif not (base / relative).is_file():
            findings.append(f"{relative}: excused, and gone")
        elif relative not in found:
            findings.append(f"{relative}: excused, and names no document")
    return findings


def tree_with(tmp_path: Path, files: Mapping[str, str]) -> Path:
    for name, text in files.items():
        target = tmp_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    return tmp_path


# Files that name a document and are not in the lane, each with why (searched by hand in this
# repository, each hit read): none of them reads a document the lane's tests would have to cover.
LANE_GUARD_EXCUSES = {
    "scripts/release.py": "reads CHANGELOG.md at a tag, on main; its one test of the real "
    "changelog is in the lane's list (the step plan GH, 5.1)",
    "scripts/brand.py": "writes the pictures (icons, logos, banners) into docs/images/; reads "
    "no document",
    "scripts/readme_images.py": "writes the README's pictures (.svg) into docs/images/; reads "
    "no document",
    "frontend/e2e/browser.mjs": "writes the views' screenshots (.png) into .tmp/pictures/; reads "
    "no document",
    "frontend/e2e/server.mjs": "names the media types it serves (.svg, .png) to the browser; "
    "reads no document",
    "frontend/src/settings.ts": "shows only the plugin's own pictures, those of its folder that end "
    "in .svg; reads no document",
    "tests/test_frontend.py": "reads the two pictures of the plugin's own folder, no document",
}
CHANGELOG_TEST = "tests/test_release.py::test_the_changelog_is_ready_for_the_next_release"


def test_lane_guard_finds_nothing_in_the_real_repository(ci: Any) -> None:
    """Every test, page test, script or simulator file that names a document — a constant, a piece
    of an f-string, a part of a joined path — is in `DOCUMENT_TESTS` or excused with its reason
    (`LANE_GUARD_EXCUSES`), and no code but the link check names the pictures' folder. Else a
    change to that document would run the lane without the test that reads it."""
    assert lane_guard_findings(ROOT, ci.DOCUMENT_TESTS, LANE_GUARD_EXCUSES) == []


def test_lane_guard_guards_the_folders_of_this_repository() -> None:
    """The guarded folders: the tests, the scripts and the simulator, and the page's folders for
    the dashboard item to come."""
    assert GUARDED_FOLDERS == ["tests", "frontend/src", "frontend/e2e", "scripts", "sim"]
    assert not any(folder.startswith("devenv") for folder in GUARDED_FOLDERS)


def test_lane_guard_every_excuse_of_the_real_repository_has_a_reason() -> None:
    """The excuses are real files and each says why: an empty reason is what the guard refuses.
    The scripts that write the pictures into `docs/images/` are excused by name, with that
    reason (the step plan GH, 6)."""
    assert {"scripts/brand.py", "scripts/readme_images.py"} <= set(LANE_GUARD_EXCUSES)
    for relative, reason in LANE_GUARD_EXCUSES.items():
        assert (ROOT / relative).is_file(), relative
        assert len(reason.split()) >= 4, relative


def test_lane_guard_the_changelogs_test_is_in_the_lane(ci: Any) -> None:
    """`scripts/release.py` names `CHANGELOG.md` and is excused only because the one test that reads
    the real file is in the lane's list; without it the excuse would hide a gap."""
    assert "scripts/release.py" in LANE_GUARD_EXCUSES
    assert CHANGELOG_TEST in ci.DOCUMENT_TESTS


def lane_findings(
    base: Path, listed: Iterable[str] = (), excused: Mapping[str, str] | None = None
) -> list[str]:
    return lane_guard_findings(base, tuple(listed), excused or {})


LANE_READS = {
    "a-whole-path": 'text = Path("docs/en/user-guide/user-guide.md").read_text()\n',
    "a-path-in-parts": ('text = (ROOT / "docs" / lang / "user-guide/user-guide.md").read_text()\n'),
    "an-f-string": 'text = (ROOT / f"docs/{lang}/x.md").read_text()\n',
    "an-f-string-with-a-suffix": 'text = open(f"{folder}/x.md").read()\n',
    "a-root-readme": 'text = (ROOT / "README.md").read_text()\n',
    "a-polish-readme": 'text = (ROOT / "README.pl.md").read_text()\n',
    "contributing-joined-to-the-root": 'text = ROOT.joinpath("CONTRIBUTING.md").read_text()\n',
    "claude-md": 'text = Path("CLAUDE.md").read_text()\n',
    "the-changelog": 'text = (ROOT / "CHANGELOG.md").read_text()\n',
    "os-path-join": 'text = open(os.path.join("docs", "pl", "technical", "t.md")).read()\n',
    "the-docs-folder-walked": 'files = list((ROOT / "docs").rglob("*"))\n',
    "a-bare-docs-segment": 'folder = ROOT / "docs" / language\n',
    "a-yaml-under-docs": 'template = ROOT / "docs" / "en" / "specification" / "t.yaml"\n',
    "a-picture-name": 'data = Path("docs/images/a.png").read_bytes()\n',
    "a-picture-in-parts": ('data = (ROOT / "docs" / "images" / "boiler" / "a.png").read_bytes()\n'),
    "the-pictures-folder-in-parts": 'files = list((ROOT / "docs" / "images").glob("*"))\n',
}


@pytest.mark.parametrize("name", sorted(LANE_READS))
@pytest.mark.parametrize("folder", ["tests", "tests/core", "scripts", "sim"])
def test_lane_guard_finds_a_python_read_of_a_document_not_in_the_lane(
    tmp_path: Path, name: str, folder: str
) -> None:
    """Negative: an unlisted Python file that reads a document — whole, in parts, in an f-string
    or under a plain name joined to the root — is found, in each guarded folder."""
    base = tree_with(tmp_path, {f"{folder}/test_made_up.py": LANE_READS[name]})
    found = lane_findings(base)
    assert found, name
    assert all(item.startswith(f"{folder}/test_made_up.py") for item in found)


LANE_PAGE_READS = {
    "a-whole-path": 'const text = readFileSync("docs/en/x.md", "utf8");\n',
    "single-quotes": "const t = fs.readFileSync('docs/pl/x.md');\n",
    "a-template": "const t = readFileSync(`docs/${lang}/x.md`);\n",
    "built-from-parts": 'const p = path.join("docs", lang, "x.md");\n',
    "in-halves": 'const p = "docs/" + "en/" + "x.md";\n',
    "a-root-document": 'const t = readFileSync(join(root, "README.md"));\n',
    "claude-md": 'const t = fs.readFileSync("CLAUDE.md");\n',
    "a-picture": 'const data = readFileSync("docs/images/a.png");\n',
}


@pytest.mark.parametrize("name", sorted(LANE_PAGE_READS))
@pytest.mark.parametrize(
    "path", ["frontend/src/made-up.test.ts", "frontend/e2e/made-up.mjs", "frontend/src/made-up.ts"]
)
def test_lane_guard_finds_a_page_read_of_a_document_not_in_the_lane(
    tmp_path: Path, name: str, path: str
) -> None:
    """Negative: a page test, an e2e module or a page source that reads a document is found."""
    base = tree_with(tmp_path, {path: LANE_PAGE_READS[name]})
    found = lane_findings(base)
    assert found, name
    assert all(item.startswith(path) for item in found)


@pytest.mark.parametrize(
    "source",
    [
        'data = Path("docs/images/a.png").read_bytes()\n',
        'data = (ROOT / "docs" / "images" / "a.png").read_bytes()\n',
        'files = list((ROOT / "docs" / lang / "images").glob("*"))\n',
        'folder = ROOT / "docs"\nname = "images"\n',
    ],
    ids=["a-whole-path", "in-parts", "the-folder-only", "split-over-two-lines"],
)
@pytest.mark.parametrize("state", ["unlisted", "listed", "excused"])
def test_lane_guard_a_picture_is_read_by_the_link_check_alone(
    tmp_path: Path, source: str, state: str
) -> None:
    """Negative: code that names the pictures' folder is found whatever else is said of the file —
    listed for the lane or excused with a reason. The link check (`tests/test_docs.py`) is the one
    file that may: a picture added or changed alone runs no test."""
    name = "tests/test_made_up.py"
    base = tree_with(tmp_path, {name: source})
    listed = [name] if state == "listed" else []
    excused = {name: "a plain reason that is long enough"} if state == "excused" else {}
    found = lane_findings(base, listed, excused)
    assert any("pictures' folder" in item and item.startswith(name) for item in found), found
    reader = tree_with(tmp_path / "reader", {PICTURE_READER: source})
    assert lane_findings(reader, [PICTURE_READER]) == []


QUIET = {
    "tests/test_a.py": (
        '"""See docs/en/development/plans/plan-x.md and README.md (a mention)."""\n'
        "# docs/en/testing/reports/x.md in a comment\n"
        'reason = "needs vendor/ (docs/en/development/plans/plan-0.1.md, A5)"\n'
        'sentence = "see README.md for details"\n'
        'link = "https://github.com/owner/repo/blob/main/docs/en/user-guide/user-guide.md#x"\n'
        "\n\n"
        "def test_one() -> None:\n"
        '    """docs/en/x.md"""\n'
        "\n\n"
        "class Holder:\n"
        '    """CLAUDE.md"""\n'
    ),
    "tests/core/test_b.py": 'NAME = "settings"\nfolder = "tests/core"\n',
    "frontend/src/page.test.ts": (
        "// docs/en/development/plans/plan-x.md is only named in a comment\n"
        "/* README.md in a block comment, docs/images/x.png */\n"
        'const url = "https://example.invalid/docs/en/x.md";\n'
    ),
    "frontend/e2e/page.mjs": "const a = 1;\n",
    "scripts/tool.py": 'print("see README.md for details")\n',
    "sim/thing.py": "VALUE = 1\n",
    "devenv/step.py": 'NAME = "docs-free"\n',
}


def test_lane_guard_leaves_mentions_and_web_addresses_alone(tmp_path: Path) -> None:
    """A mention in a docstring (module, function or class), a comment, a sentence and a web
    address read nothing: no finding."""
    assert lane_findings(tree_with(tmp_path, QUIET)) == []


def test_lane_guard_leaves_a_listed_test_alone_whole_or_by_node_id(tmp_path: Path) -> None:
    """A test that reads a document is no finding where it is listed — by file, or by a node id
    (its file counts)."""
    source = 'text = (ROOT / "docs" / lang / "x.md").read_text()\n'
    base = tree_with(tmp_path, {"tests/test_a.py": source, "tests/test_b.py": source})
    assert lane_findings(base, ["tests/test_a.py", "tests/test_b.py::test_it"]) == []
    assert lane_findings(base, ["tests/test_a.py"])  # test_b.py alone is not


def test_lane_guard_leaves_an_excused_file_with_a_reason_alone(tmp_path: Path) -> None:
    source = 'text = (ROOT / "README.md").read_text()\n'
    base = tree_with(tmp_path, {"tests/test_a.py": source})
    assert lane_findings(base, excused={"tests/test_a.py": "names it, reads nothing real"}) == []


@pytest.mark.parametrize("reason", ["", " ", "\n\t "])
def test_lane_guard_finds_an_excuse_with_no_reason(tmp_path: Path, reason: str) -> None:
    """Negative: an excused file with an empty or blank reason is found."""
    base = tree_with(tmp_path, {"tests/test_a.py": 'text = (ROOT / "README.md").read_text()\n'})
    found = lane_findings(base, excused={"tests/test_a.py": reason})
    assert found
    assert "no reason" in found[0]


def test_lane_guard_finds_a_listed_test_that_names_no_document_any_more(tmp_path: Path) -> None:
    """Negative: a listed file (or a node id's file) that holds no such string is found: the
    lane would run a test for nothing, and the list would no longer say what is read."""
    base = tree_with(tmp_path, {"tests/test_a.py": "VALUE = 1\n"})
    for entry in ("tests/test_a.py", "tests/test_a.py::test_it"):
        found = lane_findings(base, [entry])
        assert found == ["tests/test_a.py: listed for the lane, and names no document"]


def test_lane_guard_finds_a_listed_file_that_is_gone(tmp_path: Path) -> None:
    """Negative: a listed file, or a node id's file, that is not there is found."""
    base = tree_with(tmp_path, {"tests/test_other.py": "VALUE = 1\n"})
    for entry in ("tests/test_gone.py", "tests/test_gone.py::test_it"):
        assert lane_findings(base, [entry]) == ["tests/test_gone.py: listed for the lane, and gone"]


def test_lane_guard_finds_an_excuse_that_is_stale(tmp_path: Path) -> None:
    """Negative: an excused file that is gone, or names no document any more, or is also listed
    is found: the short list of excuses stays true."""
    reason = "a reason that is long enough"
    quiet = tree_with(tmp_path / "quiet", {"tests/test_quiet.py": "VALUE = 1\n"})
    assert lane_findings(quiet, excused={"tests/test_gone.py": reason}) == [
        "tests/test_gone.py: excused, and gone"
    ]
    assert lane_findings(quiet, excused={"tests/test_quiet.py": reason}) == [
        "tests/test_quiet.py: excused, and names no document"
    ]
    reads = tree_with(
        tmp_path / "reads", {"tests/test_both.py": 'text = (ROOT / "README.md").read_text()\n'}
    )
    both = lane_findings(reads, ["tests/test_both.py"], {"tests/test_both.py": reason})
    assert both == ["tests/test_both.py: excused, and listed for the lane"]


def test_lane_guard_finds_a_file_it_cannot_read(tmp_path: Path) -> None:
    """Negative: a Python file that does not parse cannot be searched, so it is a finding, not a
    silent pass."""
    base = tree_with(tmp_path, {"tests/test_broken.py": "def (:\n"})
    found = lane_findings(base)
    assert found
    assert found[0].startswith("tests/test_broken.py")


def test_lane_guard_leaves_out_this_file_and_the_script_and_nothing_else(tmp_path: Path) -> None:
    """This test file names such paths as examples, and the script holds the lane's lists as data:
    the only two files the guard leaves out by name."""
    source = 'text = (ROOT / "docs" / lang / "x.md").read_text()\n'
    for left_out in (SELF, SELECTOR):
        base = tree_with(tmp_path / left_out.replace("/", "-"), {left_out: source})
        assert lane_findings(base) == []
        assert lane_guard_findings(base, (), {}, skip=())
    other = tree_with(tmp_path / "other", {"tests/test_ci_select_more.py": source})
    assert lane_findings(other)


def test_lane_guard_does_not_search_what_is_not_code_or_is_not_its_folders(
    tmp_path: Path,
) -> None:
    """What it does not see, and what that costs (the plan): a shell script, a workflow, a Markdown
    file or a package folder reading a document, and a path held in a constant imported from
    another module. Each makes one documents-only change run too few tests; the break shows at the
    next whole run, and nothing reaches `main` untested."""
    reads_a_document = 'cat "docs/en/x.md" README.md\n'
    imported = "from tests.test_docs import BOARD\ntext = BOARD.read_text()\n"
    base = tree_with(
        tmp_path,
        {
            "tests/helper.sh": reads_a_document,
            ".github/workflows/x.yml": reads_a_document,
            "tests/notes.md": reads_a_document,
            "frontend/src/node_modules/pkg/index.js": 'read("docs/en/x.md")\n',
            "tests/__pycache__/test_x.py": 'open("docs/en/x.md")\n',
            "custom_components/x.py": 'open("docs/en/x.md")\n',
            "devenv/read.py": 'open("docs/en/x.md")\n',  # devenv is no guarded folder here
            "tests/test_imported.py": imported,
        },
    )
    assert lane_findings(base) == []
