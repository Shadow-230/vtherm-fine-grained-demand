"""What Home Assistant's hassfest and HACS check before a release, the release script, and the
wiring of the workflows that test and release (``CONTRIBUTING.md``, "Checks" and "Releases").

hassfest is not part of the installed Home Assistant package, so its rules for the manifest, the
translations and the icons (Home Assistant 2026.9.3) are written here from what they require;
HACS's from its documentation.
"""

from __future__ import annotations

import ast
import fnmatch
import functools
import hashlib
import json
import os
import re
import shlex
import shutil
import string
import subprocess
import sys
import tomllib
import zipfile
from collections.abc import Iterator, Mapping, Sequence
from itertools import combinations, pairwise
from pathlib import Path
from typing import Any

import pytest
import voluptuous as vol
from awesomeversion import AwesomeVersion, AwesomeVersionStrategy
from homeassistant.const import Platform
from homeassistant.helpers import config_validation as cv

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components/vtherm_zone_boiler_demand"
TRANSLATIONS = sorted((COMPONENT / "translations").glob("*.json"))
# The VT the plugin needs (13.1.0) needs Home Assistant 2026.11.0 (its hacs.json): the plugin's
# minimum follows it.
MIN_HOME_ASSISTANT = "2026.11.0"


def _load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


MANIFEST = _load(COMPONENT / "manifest.json")

# --- manifest -----------------------------------------------------------------------------


def test_manifest_keys_are_in_hassfest_order() -> None:
    """``domain`` and ``name`` first, then the rest alphabetically."""
    keys = list(MANIFEST)
    assert keys[:2] == ["domain", "name"]
    assert keys[2:] == sorted(keys[2:])


def test_manifest_holds_what_a_custom_integration_needs() -> None:
    assert MANIFEST["domain"] == COMPONENT.name
    assert MANIFEST["name"]
    assert isinstance(MANIFEST["codeowners"], list)
    assert all(isinstance(owner, str) for owner in MANIFEST["codeowners"])
    assert MANIFEST["iot_class"] in {
        "assumed_state",
        "calculated",
        "cloud_polling",
        "cloud_push",
        "local_polling",
        "local_push",
    }
    assert MANIFEST["integration_type"] in {
        "device",
        "entity",
        "hardware",
        "helper",
        "hub",
        "service",
        "system",
    }
    assert MANIFEST["config_flow"] is True
    assert (COMPONENT / "config_flow.py").is_file()
    for key in ("dependencies", "after_dependencies", "requirements"):
        assert MANIFEST[key] == sorted(set(MANIFEST[key])), key


# What Home Assistant's loader accepts for a custom integration's version (a pre-release such
# as 0.2.3-beta.1 is SemVer).
VERSION_STRATEGIES = [
    AwesomeVersionStrategy.CALVER,
    AwesomeVersionStrategy.SEMVER,
    AwesomeVersionStrategy.SIMPLEVER,
    AwesomeVersionStrategy.BUILDVER,
    AwesomeVersionStrategy.PEP440,
]


def test_manifest_version_is_the_placeholder_a_release_replaces() -> None:
    """The repository holds ``0.0.0``; the release workflow writes the tag's version into the
    zip's copy, so no file changes for a release (plan GH, §3). Home Assistant still refuses a
    custom integration without a valid version."""
    assert MANIFEST["version"] == "0.0.0"
    AwesomeVersion(MANIFEST["version"], ensure_strategy=VERSION_STRATEGIES)


def test_a_pre_release_version_is_one_home_assistant_accepts() -> None:
    """A beta (-beta.N), a release candidate (-rc.N) and the release are SemVer, in that order,
    the tag's leading v aside; the placeholder is SemVer too."""
    versions = [AwesomeVersion(v) for v in ("0.2.3-beta.1", "0.2.3-beta.2", "0.2.3-rc.1", "0.2.3")]
    for version in versions:
        AwesomeVersion(version, ensure_strategy=[AwesomeVersionStrategy.SEMVER])
    assert all(a < b for a, b in pairwise(versions))
    assert AwesomeVersion("v0.0.0") == AwesomeVersion("0.0.0")
    AwesomeVersion("0.0.0", ensure_strategy=[AwesomeVersionStrategy.SEMVER])
    release = _release_script()
    for tag in ("v0.2.7", "v0.2.7-beta.1", "v0.2.7-rc.2", "v0.10.3"):
        version, _kind = release.version_of(tag)
        AwesomeVersion(version, ensure_strategy=[AwesomeVersionStrategy.SEMVER])
        assert AwesomeVersion(f"v{version}") == AwesomeVersion(version)


@pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")
def test_session_summaries_are_ignored() -> None:
    """A session summary is the user's own file and never enters the repository."""
    result = subprocess.run(
        ["git", "check-ignore", "-q", "session-summary-x.md"],
        cwd=ROOT,
        capture_output=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0


def test_requires_the_vtherm_api_its_contract_was_checked_on() -> None:
    # The first release with the decider's side (``vtherm_api.central_boiler``): control needs it.
    assert MANIFEST["requirements"] == ["vtherm_api>=0.15.0"]


def test_manifest_links_to_the_repository() -> None:
    """hassfest needs ``documentation``, HACS ``issue_tracker`` and ``codeowners`` too."""
    assert MANIFEST["documentation"].startswith("https://")
    assert MANIFEST["issue_tracker"].startswith("https://")
    assert MANIFEST["codeowners"]


def test_the_integration_it_reads_is_set_up_before_it_and_never_required() -> None:
    """Versatile Thermostat starts first where it is installed (an after-dependency); the
    plugin is set up without it and says so, so VT is never a hard dependency. Nothing of
    SmartPI is read or called."""
    assert "versatile_thermostat" in MANIFEST["after_dependencies"]
    assert "versatile_thermostat" not in MANIFEST["dependencies"]
    assert "vtherm_smartpi" not in MANIFEST["after_dependencies"]


def test_the_vtherm_dashboard_is_never_required() -> None:
    """The dashboard is optional, and Home Assistant is not even told to wait for it: a display
    add-on that hangs at its start must not hold back the heating."""
    from custom_components.vtherm_zone_boiler_demand.dashboard import DASHBOARD_DOMAIN

    for key in ("dependencies", "after_dependencies", "requirements"):
        assert not any(DASHBOARD_DOMAIN in entry for entry in MANIFEST[key]), key


def _imported_modules(tree: ast.AST) -> Iterator[str]:
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            yield node.module
            yield from (f"{node.module}.{alias.name}" for alias in node.names)


def test_imported_integrations_are_declared() -> None:
    """hassfest: code from another integration needs it among the (after) dependencies;
    entity platforms excepted, Home Assistant's core integrations, and an integration the plugin
    has a platform for (a file of the plugin named as the integration — ``repairs.py``,
    ``diagnostics.py``), which Home Assistant gathers lazily, set-up order apart (hassfest's
    ``dependencies.py``, 2026.10.4 and 2026.11.3: ``CORE_INTEGRATIONS``, "These have a platform
    specified in this integration")."""
    allowed = (
        {platform.value for platform in Platform}
        | {"homeassistant", "persistent_notification"}
        | {path.stem for path in COMPONENT.glob("*.py")}
        | set(MANIFEST["dependencies"])
        | set(MANIFEST["after_dependencies"])
    )
    found: set[tuple[str, str]] = set()
    for path in COMPONENT.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for module in _imported_modules(tree):
            parts = module.split(".")
            if parts[:2] == ["homeassistant", "components"] and len(parts) > 2:
                found.add((path.name, parts[2]))
    assert found, "the walk found no imports"
    assert sorted(item for item in found if item[1] not in allowed) == []


def _release_problems(root: Path) -> list[str]:
    """What a release from ``root`` would wrongly carry: anything in ``custom_components/`` but
    the plugin, and a manifest of another integration under it."""
    components = root / "custom_components"
    problems = [
        f"{path.name} in custom_components"
        for path in sorted(components.iterdir())
        if path.name != "vtherm_zone_boiler_demand" and path.name != "__pycache__"
    ]
    for manifest in sorted((components / "vtherm_zone_boiler_demand").rglob("manifest.json")):
        domain = _load(manifest).get("domain")
        if domain != "vtherm_zone_boiler_demand":
            problems.append(f"{manifest.relative_to(root)}: {domain}")
    return problems


def test_the_release_holds_only_the_plugin() -> None:
    """HACS installs what ``custom_components/`` holds — the plugin alone; a test stub or the
    simulator (``sim/``) shipped there would override a real integration on the user's system."""
    assert _release_problems(ROOT) == []


def test_the_license_travels_with_the_integration() -> None:
    """The AGPL-3.0 (the owner, 2026-12-14) asks that a copy given on carries the license: HACS
    and the release's zip give the integration's folder alone, so its own LICENSE is the
    repository's, word for word."""
    folder = COMPONENT / "LICENSE"
    assert folder.read_bytes() == (ROOT / "LICENSE").read_bytes()
    assert "GNU AFFERO GENERAL PUBLIC LICENSE" in folder.read_text(encoding="utf-8")


def test_the_release_check_finds_a_stub(tmp_path: Path) -> None:
    """Negative: another integration copied in beside the plugin, or its manifest under the
    plugin, is found."""
    plugin = tmp_path / "custom_components/vtherm_zone_boiler_demand"
    plugin.mkdir(parents=True)
    (plugin / "manifest.json").write_text(json.dumps({"domain": "vtherm_zone_boiler_demand"}))
    assert _release_problems(tmp_path) == []
    (plugin / "sub").mkdir()
    (plugin / "sub/manifest.json").write_text(json.dumps({"domain": "some_stub"}))
    (tmp_path / "custom_components/other_integration").mkdir()
    assert _release_problems(tmp_path) == [
        "other_integration in custom_components",
        "custom_components/vtherm_zone_boiler_demand/sub/manifest.json: some_stub",
    ]


# --- HACS ---------------------------------------------------------------------------------


def test_hacs_manifest() -> None:
    """HACS offers the release only from the Home Assistant version it was tested on."""
    hacs = _load(ROOT / "hacs.json")
    allowed = {
        "name",
        "content_in_root",
        "zip_release",
        "filename",
        "hide_default_branch",
        "country",
        "homeassistant",
        "hacs",
        "persistent_directory",
    }
    assert set(hacs) <= allowed
    assert hacs["name"] == MANIFEST["name"]
    assert hacs["homeassistant"] == MIN_HOME_ASSISTANT
    AwesomeVersion(hacs["homeassistant"], ensure_strategy=[AwesomeVersionStrategy.CALVER])


def test_the_release_script_names_this_plugin_and_no_other() -> None:
    """Plan GH, §5.2: the script's names are this plugin's — the folder the zip's files come
    from is the integration's domain, the title the product's, the links this repository's. The
    repository's own manifest and ``hacs.json`` say the same."""
    release = _release_script()
    assert release.DOMAIN == "vtherm_zone_boiler_demand" == MANIFEST["domain"]
    assert release.PRODUCT == "Zone Boiler Demand for Versatile Thermostat" == MANIFEST["name"]
    assert release.REPOSITORY == "https://github.com/Shadow-230/vtherm-zone-boiler-demand"
    assert MANIFEST["documentation"] == release.REPOSITORY
    assert (
        release.GUIDE
        == release.REPOSITORY + "/blob/{tag}/docs/en/user-guide/user-guide.md#installation"
    )
    assert release.PACKAGE == "vtherm_zone_boiler_demand.zip"
    for name in ("DOMAIN", "PRODUCT", "REPOSITORY", "GUIDE", "PACKAGE"):
        assert "smart" not in getattr(release, name).lower(), name


def test_the_folder_the_domain_the_zip_and_the_names_agree() -> None:
    """One name everywhere: the integration's folder is its domain, the zip is named after it,
    and ``hacs.json`` carries the manifest's name and that zip."""
    hacs = _load(ROOT / "hacs.json")
    folders = [path.name for path in (ROOT / "custom_components").iterdir() if path.is_dir()]
    assert "vtherm_zone_boiler_demand" in folders
    assert MANIFEST["domain"] in folders
    assert (ROOT / "custom_components" / MANIFEST["domain"] / "manifest.json").is_file()
    assert hacs["filename"] == f"{MANIFEST['domain']}.zip"
    assert hacs["name"] == MANIFEST["name"]
    assert _release_script().FOLDER == f"custom_components/{MANIFEST['domain']}/"


def test_hacs_installs_the_releases_zip() -> None:
    """HACS installs the release's zip (its manifest carries the tag's
    version); the default branch stays offered (plan GH, §3)."""
    hacs = _load(ROOT / "hacs.json")
    assert hacs["zip_release"] is True
    assert hacs["filename"] == _release_script().PACKAGE
    assert hacs["filename"] == "vtherm_zone_boiler_demand.zip"
    assert hacs["filename"].endswith(".zip")
    assert "hide_default_branch" not in hacs


def _ci_select_script() -> Any:
    """``scripts/ci_select.py`` loaded by path, as ``_release_script`` loads ``release.py``: the
    number of parts is read from its ``PARTS``, never written here (plan GH, §4.4)."""
    import importlib.util
    import sys

    name = "vtherm_zone_boiler_demand_ci_select_for_the_release_tests"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts/ci_select.py")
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


# Each tests step asks the script for its part's K/N, passes it to pytest and has pytest write
# the part's record (``CONTRIBUTING.md``, "Checks").
SPLIT_CALL = 'part="$(python scripts/ci_select.py split --part="$PART")"'
FULL_SET_RECORD = '--part-record=".tmp/record.$GROUP-$PART.json"'
EARLY_RECORD = "--part-record=.tmp/record.json"
CHECK_RECORD = 'python scripts/ci_select.py check-record --part="$PART" --record=.tmp/record.json'
# Every `--part` in a step: pytest's takes the split's output, the script's the matrix's part.
_PART_OPTION = re.compile(r"--part(?![\w-])(=|\s+)(\S*)")


def _case_branch(run: str, name: str) -> str:
    """One branch of the tests step's ``case "$PART"``, its continued lines joined and its runs
    of blanks made one."""
    begin = run.index(f"{name})")
    joined = re.sub(r"\s*\\\n\s*", " ", run[begin : run.index(";;", begin)])
    return re.sub(r"[ \t]+", " ", joined)


def _tests_step(job: Mapping[str, Any]) -> dict[str, Any]:
    found = [step for step in job["steps"] if "pytest" in step.get("run", "")]
    assert len(found) == 1, f"{len(found)} steps run pytest"
    step: dict[str, Any] = found[0]
    return step


def _check_parts_shape(workflow: Mapping[str, Any], parts: Sequence[str]) -> None:
    """The parts' matrix, names and commands against ``PARTS``: the three matrices (the parts,
    and the two early warnings that run every test) equal ``PARTS`` — the core and ``"1"`` to
    ``"N"``; the names say ``of N``; each tests step takes K/N from ``split`` and passes
    ``--part-record``; no command writes a number after ``$PART/``; the parts upload their
    records; each early warning checks its own record right after its tests."""
    parts = list(parts)
    count = len(parts) - 1
    assert count >= 1, parts
    assert parts == ["core", *(str(k) for k in range(1, count + 1))], parts
    jobs = workflow["jobs"]
    label = f"format('part {{0}} of {count}', matrix.part)"
    full_set = jobs["parts"]
    early = [jobs["latest-vtherm-api"], jobs["latest-vt"]]
    for job in (full_set, *early):
        assert job["strategy"]["matrix"]["part"] == parts, job.get("name")
        assert label in job["name"], job["name"]
        tests = _tests_step(job)
        assert label in tests["name"], tests["name"]
        assert str(tests["env"]["PART"]).strip() == "${{ matrix.part }}"
        run = tests["run"]
        assert "set -euo pipefail" in run
        core = _case_branch(run, "core")
        assert "--part" not in core, core
        assert "ci_select.py" not in core, core
        others = _case_branch(run, "*")
        assert SPLIT_CALL in others, others
        assert others.index(SPLIT_CALL) < others.index("python -m pytest"), others
        assert '--ignore=tests/core --part "$part"' in others, others
        record = FULL_SET_RECORD if job is full_set else EARLY_RECORD
        assert others.rstrip().endswith(record), others
    assert str(_tests_step(full_set)["env"]["GROUP"]).strip() == "${{ matrix.group }}"
    (upload,) = [s for s in full_set["steps"] if "upload-artifact" in s.get("uses", "")]
    assert ".tmp/record.*" in [line.strip() for line in upload["with"]["path"].splitlines()]
    for job in early:
        steps = job["steps"]
        tests = _tests_step(job)
        checks = [s for s in steps if CHECK_RECORD in s.get("run", "")]
        assert len(checks) == 1, job["name"]
        (check,) = checks
        assert steps.index(check) == steps.index(tests) + 1, job["name"]
        assert str(check.get("if", "")).strip() == "matrix.part != 'core'", check.get("if")
        assert str(check["env"]["PART"]).strip() == "${{ matrix.part }}"
    for job_id, job in jobs.items():
        for step in job.get("steps", []):
            run = step.get("run", "")
            assert not re.search(r"\$\{?PART\}?\"?\s*/", run), (job_id, step.get("name"))
            for line in re.sub(r"\\\n\s*", " ", run).splitlines():
                for sign, value in _PART_OPTION.findall(line):
                    if "ci_select.py" in line and sign == "=":
                        assert value.startswith('"$PART"'), (job_id, line)
                    else:
                        assert value == '"$part"', (job_id, line)


def test_the_parts_of_the_workflow_are_the_parts_of_the_script() -> None:
    """The three matrices are ``PARTS`` (read from the script), the core and ``"1"`` to ``"2"``
    (plan GH, §4.4); the names count from it; no command writes the number; the record of each
    part is written, uploaded and, in the early warnings, checked."""
    script_parts = tuple(_ci_select_script().PARTS)
    assert script_parts == CI_PARTS
    assert script_parts == ("core", "1", "2", "3", "4")  # the one place that says the number itself
    _check_parts_shape(_tests_yml(), script_parts)


def _replace_in(workflow: dict[str, Any], job: str, old: str, new: str) -> None:
    """``old`` replaced in the job's tests step; it must be there, or the change tests nothing."""
    step = _tests_step(workflow["jobs"][job])
    assert old in step["run"], (job, old)
    step["run"] = step["run"].replace(old, new)


def _drop_check_record(workflow: dict[str, Any], job: str) -> None:
    steps = workflow["jobs"][job]["steps"]
    found = [s for s in steps if CHECK_RECORD in s.get("run", "")]
    assert found, job
    steps.remove(found[0])


def _edit_check_record(workflow: dict[str, Any], job: str, **over: Any) -> None:
    step = next(s for s in workflow["jobs"][job]["steps"] if CHECK_RECORD in s.get("run", ""))
    for key, value in over.items():
        if value is None:
            step.pop(key, None)
        else:
            step[key] = value


def _move_check_record_last(workflow: dict[str, Any], job: str) -> None:
    steps = workflow["jobs"][job]["steps"]
    step = next(s for s in steps if CHECK_RECORD in s.get("run", ""))
    steps.remove(step)
    steps.insert(0, step)


def _upload_without_records(workflow: dict[str, Any]) -> None:
    (upload,) = [
        s for s in workflow["jobs"]["parts"]["steps"] if "upload-artifact" in s.get("uses", "")
    ]
    lines = upload["with"]["path"].splitlines()
    assert any(".tmp/record.*" in line for line in lines)
    upload["with"]["path"] = "\n".join(line for line in lines if ".tmp/record.*" not in line)


def _matrix(workflow: dict[str, Any], job: str, parts: list[str]) -> None:
    workflow["jobs"][job]["strategy"]["matrix"]["part"] = parts


def _rename(workflow: dict[str, Any], job: str, old: str, new: str) -> None:
    target = workflow["jobs"][job]
    assert old in target["name"], target["name"]
    target["name"] = target["name"].replace(old, new)


# The one place that says the number of parts (plan GH, §4.4): the core tests and four parts of the
# others. Every other test of the number derives from these: the last dealt part, N, N - 1, N + 1.
CI_PARTS = ("core", "1", "2", "3", "4")
ALL_PARTS = list(CI_PARTS)
LAST_PART = ALL_PARTS[-1]
PART_COUNT = len(ALL_PARTS) - 1
WRONG_SHAPES: dict[str, Any] = {
    "the parts' matrix one part short": lambda w: _matrix(w, "parts", ALL_PARTS[:-1]),
    "the parts' matrix one part more": lambda w: _matrix(
        w, "parts", [*ALL_PARTS, str(PART_COUNT + 1)]
    ),
    "the parts' matrix with a part twice": lambda w: _matrix(
        w, "parts", [*ALL_PARTS[:-1], ALL_PARTS[-2]]
    ),
    "the parts' matrix without the core": lambda w: _matrix(w, "parts", ALL_PARTS[1:]),
    "the parts' matrix out of order": lambda w: _matrix(
        w, "parts", [ALL_PARTS[0], *reversed(ALL_PARTS[1:])]
    ),
    "an early warning one part short": lambda w: _matrix(w, "latest-vtherm-api", ALL_PARTS[:-1]),
    "the other early warning two parts more": lambda w: _matrix(
        w, "latest-vt", [*ALL_PARTS, str(PART_COUNT + 1), str(PART_COUNT + 2)]
    ),
    "a written number in the full set's command": lambda w: _replace_in(
        w, "parts", '--part "$part"', f'--part "$PART/{PART_COUNT}"'
    ),
    "the old command at one part short": lambda w: _replace_in(
        w, "parts", '--part "$part"', f'--part "$PART/{PART_COUNT - 1}"'
    ),
    "a number without the variable": lambda w: _replace_in(
        w, "parts", '--part "$part"', f'--part "{LAST_PART}/{PART_COUNT}"'
    ),
    "a written number in an early warning": lambda w: _replace_in(
        w, "latest-vt", '--part "$part"', f'--part "$PART/{PART_COUNT}"'
    ),
    "the split not asked": lambda w: _replace_in(
        w, "parts", SPLIT_CALL, f'part="$PART/{PART_COUNT}"'
    ),
    "the split asked for another part": lambda w: _replace_in(
        w, "latest-vtherm-api", SPLIT_CALL, SPLIT_CALL.replace('"$PART"', '"1"')
    ),
    "no record in the full set": lambda w: _replace_in(w, "parts", FULL_SET_RECORD, ""),
    "the record under one name for every part": lambda w: _replace_in(
        w, "parts", FULL_SET_RECORD, "--part-record=.tmp/record.json"
    ),
    "no record in an early warning": lambda w: _replace_in(
        w, "latest-vtherm-api", EARLY_RECORD, ""
    ),
    "the records not uploaded": _upload_without_records,
    "no check of the record": lambda w: _drop_check_record(w, "latest-vt"),
    "the check also in the core part": lambda w: _edit_check_record(
        w, "latest-vtherm-api", **{"if": None}
    ),
    "the check only in the core part": lambda w: _edit_check_record(
        w, "latest-vtherm-api", **{"if": "matrix.part == 'core'"}
    ),
    "the check before the tests": lambda w: _move_check_record_last(w, "latest-vt"),
    "the job's name one part short": lambda w: _rename(
        w, "parts", f"of {PART_COUNT}'", f"of {PART_COUNT - 1}'"
    ),
    "an early warning's name one part short": lambda w: _rename(
        w, "latest-vtherm-api", f"of {PART_COUNT}'", f"of {PART_COUNT - 1}'"
    ),
    "an early warning's name one part more": lambda w: _rename(
        w, "latest-vt", f"of {PART_COUNT}'", f"of {PART_COUNT + 1}'"
    ),
}


def test_every_wrong_shape_really_differs_from_the_real_workflow() -> None:
    """With two parts a slice of the good list can come out the same or empty; every case is
    asserted to change the workflow, and every list a case puts into a matrix to differ from
    ``PARTS``, so no case passes by changing nothing."""
    import copy

    for case, change in WRONG_SHAPES.items():
        workflow = copy.deepcopy(_tests_yml())
        change(workflow)
        assert workflow != _tests_yml(), case
    assert ALL_PARTS[:-1] != ALL_PARTS
    assert [*ALL_PARTS[:-1], ALL_PARTS[-2]] != ALL_PARTS
    assert ALL_PARTS[1:] != ALL_PARTS
    assert [ALL_PARTS[0], *reversed(ALL_PARTS[1:])] != ALL_PARTS


@pytest.mark.parametrize("case", sorted(WRONG_SHAPES))
def test_a_workflow_whose_parts_differ_from_the_scripts_fails_the_tie(case: str) -> None:
    """Negative: a matrix that differs from ``PARTS``, a number written into a command, a
    record not written, not uploaded or not checked, or a name that counts other parts → the
    check above fails."""
    import copy

    workflow = copy.deepcopy(_tests_yml())
    _check_parts_shape(workflow, CI_PARTS)  # the real workflow passes it, so the change counts
    WRONG_SHAPES[case](workflow)
    with pytest.raises(AssertionError):
        _check_parts_shape(workflow, CI_PARTS)


@pytest.mark.parametrize(
    "parts",
    [
        CI_PARTS[:-1],
        (*CI_PARTS, str(PART_COUNT + 1)),
        (*CI_PARTS, str(PART_COUNT + 1), str(PART_COUNT + 2)),
        CI_PARTS[:1],
        CI_PARTS[1:],
        (*CI_PARTS, CI_PARTS[-1]),
        (CI_PARTS[0], *reversed(CI_PARTS[1:])),
    ],
    ids=repr,
)
def test_a_script_whose_parts_differ_from_the_workflows_fails_the_tie(
    parts: tuple[str, ...],
) -> None:
    """Negative: ``PARTS`` one part short, one or two more, empty beside the core, without the
    core, with the last part twice or out of order, against the workflow → the check fails."""
    assert parts != CI_PARTS
    _check_parts_shape(_tests_yml(), CI_PARTS)  # the real pair passes, so the change counts
    with pytest.raises(AssertionError):
        _check_parts_shape(_tests_yml(), parts)


def test_ci_runs_the_core_tests_on_their_own_then_the_rest_in_parts() -> None:
    """CI runs the core tests without Home Assistant's pytest plugin — "no Home Assistant",
    sockets closed — and every other test with it, side by side in parts for each Home Assistant
    version: the core tests and equal parts of the others, each every N-th test (``--part K/N``,
    ``tests/parts.py``), K/N from the script's ``PARTS``, which leave out only the core tests —
    every test once, as each part's record shows; coverage with branches in each part, no floor
    there, and the floor judged once, in the job the rulesets require, over the parts combined,
    which it checks all passed. Each part lists its slowest tests."""
    workflow = _workflow("tests.yml")
    parts = workflow["jobs"]["parts"]
    assert parts["strategy"]["matrix"]["group"] == ["ha", "ha-minimum"]
    assert parts["strategy"]["matrix"]["part"] == list(CI_PARTS)
    run = next(step["run"] for step in parts["steps"] if "pytest" in step.get("run", ""))
    assert "coverage=(--cov --cov-branch --cov-report= --cov-fail-under=0)" in run
    assert "slowest=(--durations=20)" in run

    def part(name: str) -> str:
        begin = run.index(f"{name})")
        return run[begin : run.index(";;", begin)]

    core = part("core")
    assert "-p no:homeassistant" in core
    assert "--disable-socket" in core
    assert core.rstrip().endswith("tests/core")
    others = part("*")
    assert "--ignore=tests/core" in others
    assert "--ignore=" not in others.replace("--ignore=tests/core", "")
    # As many parts as the matrix has beside the core tests, K/N from the script.
    count = len(parts["strategy"]["matrix"]["part"]) - 1
    assert _case_branch(run, "*").rstrip().endswith(FULL_SET_RECORD)
    assert '--part "$part"' in others
    assert f"part {{0}} of {count}" in parts["name"]
    assert 'mv .tmp/coverage ".tmp/coverage.$GROUP-$PART"' in run
    for name in ("core", "*"):
        assert '"${coverage[@]}"' in part(name), name
        assert '"${slowest[@]}"' in part(name), name
        assert "-p no:homeassistant" not in part(name) or name == "core"
    ids = _ids()
    required = workflow["jobs"][ids["versions"]]
    # The dashboard's tiles and their browser tests too; the parts' own result and the selection's
    # outputs as well.
    assert set(_needs(required)) == {ids[r] for r in ("select", "parts", "page", "browser")}
    labels = [entry["label"] for entry in required["strategy"]["matrix"]["include"]]
    assert labels == list(VERSION_LABELS)
    checks = "\n".join(step.get("run", "") for step in required["steps"])
    # Each version's floor over its own parts only: the group ends the artifact's name, so the
    # supported version's pattern cannot take the oldest version's "…-ha-minimum" (2026-12-07),
    # and a coverage file from elsewhere fails the check (the gather step; its cases are tested
    # below by running it).
    upload = next(s for s in parts["steps"] if "upload-artifact" in s.get("uses", ""))
    assert upload["with"]["name"] == "coverage-${{ matrix.part }}-${{ matrix.group }}"
    download = next(s for s in required["steps"] if "download-artifact" in s.get("uses", ""))
    assert download["with"]["pattern"] == "coverage-*-${{ matrix.group }}"
    assert "coverage combine" in checks
    assert "floors = {" in checks
    assert 'floors = {package + "config_flow.py": 100.0}' in checks
    assert "floors.get(name, 95.0)" in checks


def test_ci_runs_the_browser_tests_in_the_real_dashboard() -> None:
    """The tiles in CI, in the real VTherm Dashboard — the packages from the lock file, then the
    browser of the Playwright it pins, the dashboard's release through the script that checks its
    SHA-256, the module built, and the browser tests with every suite required, so a missing
    dashboard or browser fails the job instead of skipping; the screenshots are kept even when a
    view fails. Skipped, as the page's job, for a documentation-only change."""
    jobs = _workflow("tests.yml")["jobs"]
    ids = _ids()
    job = jobs[ids["browser"]]
    assert _needs(job) == [ids["select"]]
    assert job["if"] == jobs[ids["page"]]["if"]
    assert job["defaults"]["run"]["working-directory"] == "frontend"
    runs = [step.get("run", "").strip() for step in job["steps"]]

    def at(text: str) -> int:
        return next(i for i, run in enumerate(runs) if text in run)

    assert runs.index("npm ci") < at("playwright install")
    assert "--only-shell chromium" in runs[at("playwright install")]
    assert at("scripts/bootstrap_dashboard.sh") < at("npm run e2e")
    assert at("npm run build") < at("npm run e2e")
    assert runs[at("npm run e2e")] == "E2E_REQUIRED=1 npm run e2e"
    upload = next(s for s in job["steps"] if "upload-artifact" in s.get("uses", ""))
    # Kept even when a view failed (``always()``), but not where nothing was run: on an accepted
    # marker the job ran no browser.
    marker_ok = f"needs.{ids['select']}.outputs.marker_ok"
    assert _wants(upload["if"], {marker_ok: "false"}, failed=True)
    assert _wants(upload["if"], {marker_ok: ""}, failed=True)
    assert not _wants(upload["if"], {marker_ok: "true"}, failed=True)
    assert upload["with"]["path"] == ".tmp/pictures/"
    assert upload["with"]["include-hidden-files"] is True


def test_no_job_waits_for_or_reads_a_job_that_does_not_exist() -> None:
    """Every ``needs:`` and every ``needs.<job>`` expression of ``tests.yml`` names a job of the
    file, and a job that reads another's result waits for it — a required job waiting for a job
    that does not exist is skipped for good, and GitHub counts a skipped required job as passed."""
    jobs = _workflow("tests.yml")["jobs"]
    for job_id, job in jobs.items():
        assert set(_needs(job)) <= set(jobs) - {job_id}, (job_id, _needs(job))
        text = json.dumps(job, default=str)
        for referred in re.findall(r"needs\.([A-Za-z0-9_-]+)\.", text):
            assert referred in jobs, (job_id, referred)
            assert referred in _needs(job), (job_id, referred)


def _workflow(name: str) -> dict[Any, Any]:
    import yaml

    loaded: dict[Any, Any] = yaml.safe_load(
        (ROOT / ".github/workflows" / name).read_text(encoding="utf-8")
    )
    return loaded


def test_ci_canaries_run_weekly_on_demand_and_check_types() -> None:
    """The upstream canaries run on a weekly schedule and on demand, not only on a push; the
    newest-vtherm_api job runs mypy; a job runs the newest VT release."""
    workflow = _workflow("tests.yml")
    triggers = workflow[True]  # YAML 1.1 reads the key ``on`` as true
    assert triggers["schedule"]
    assert "workflow_dispatch" in triggers
    jobs = workflow["jobs"]
    for job in ("latest-vtherm-api", "latest-vt"):
        runs = [step.get("run", "") for step in jobs[job]["steps"]]
        assert "mypy" in [run.strip() for run in runs]
        assert any("pytest" in run for run in runs)
        # In the tests' parts, side by side: types and the core tests in the core part, every
        # other test in the full set's equal parts — every test once, K/N from the script, and
        # the part's record checked after its tests.
        assert (
            jobs[job]["strategy"]["matrix"]["part"] == jobs["parts"]["strategy"]["matrix"]["part"]
        )
        assert jobs[job]["strategy"]["fail-fast"] is False
        mypy = next(step for step in jobs[job]["steps"] if step.get("run", "").strip() == "mypy")
        assert mypy["if"] == "matrix.part == 'core'"
        tests = next(run for run in runs if "pytest" in run)
        core = tests[tests.index("core)") : tests.index(";;")]
        assert "-p no:homeassistant" in core
        assert core.rstrip().endswith("tests/core")
        others = _case_branch(tests, "*")
        assert '--ignore=tests/core --part "$part"' in others
        assert SPLIT_CALL in others
        assert others.rstrip().endswith(EARLY_RECORD)
        assert any(CHECK_RECORD in run for run in runs)
    newest = "\n".join(step.get("run", "") for step in jobs["latest-vt"]["steps"])
    assert "releases/latest" in newest
    assert "vtherm-api" in newest
    # By the commit the tag points at, checked to be one: never by the tag, which can move.
    fetch = next(
        r for r in (s.get("run", "") for s in jobs["latest-vt"]["steps"]) if "vendor.sh" in r
    )
    call = 'scripts/vendor.sh "$repo" "$commit" versatile_thermostat-latest versatile_thermostat'
    assert fetch.index('case "$commit" in') < fetch.index("exit 1") < fetch.index(call)
    assert fetch.count("vendor.sh") == 1
    assert "smartpi" not in newest.lower()  # nothing here loads SmartPI (plan GH, §4.2)
    assert "workflow_dispatch" in _workflow("validate.yml")[True]


def test_ci_cancels_only_an_outdated_pull_request_run() -> None:
    """A newer commit on the same pull request cancels the run it makes outdated (2026-12-07);
    a push to ``qas`` or ``main``, the schedule and a manual run are each a group of their own,
    never cancelled and never waiting on another."""
    for name in ("tests.yml", "validate.yml"):
        concurrency = _workflow(name)["concurrency"]
        assert concurrency["cancel-in-progress"] == "${{ github.event_name == 'pull_request' }}"
        group = concurrency["group"]
        assert group.startswith("${{ github.workflow }}-"), name
        assert "format('pr-{0}', github.event.pull_request.number)" in group, name
        assert "format('run-{0}', github.run_id)" in group, name


def test_ci_canary_runs_the_page_with_the_newest_dashboard_sdk() -> None:
    """The newest VTherm Dashboard SDK, beside the pinned one, on the same triggers as the other
    canaries — a failure is a finding: the dashboard's plugin API changed under the plugin. The
    packages come from the lock file first, then only the SDK is raised; its tests and its build
    run; the build is not compared with the committed module, which the pinned SDK makes."""
    jobs = _workflow("tests.yml")["jobs"]
    job = jobs["latest-dashboard-sdk"]
    # On the same triggers as the others: the comparison job names the events, each early warning
    # its own output of it.
    _check_early_warning_condition(job, "dashboard_sdk")
    assert job["defaults"]["run"]["working-directory"] == "frontend"
    runs = [step.get("run", "").strip() for step in job["steps"]]
    assert runs.index("npm ci") < next(
        i for i, run in enumerate(runs) if "@vtherm/dashboard-sdk@latest" in run
    )
    assert "npm test" in runs
    assert "npm run build" in runs
    assert not any("git status" in run for run in runs)
    # The newest SDK differs from the pinned one exactly when the canary matters: nothing in the
    # job may judge the installed version against package.json's pin (``npm ls`` does, and failed
    # before the tests ran).
    assert not any("npm ls" in run for run in runs)


def test_ci_fetches_upstream_by_full_commit_and_pins_actions() -> None:
    """VT is fetched by the full commit, not by a tag that can move — in the shared test
    environment (`.github/actions/test-env`), through ``scripts/vendor.sh`` called on one line
    (the script that reads the pin reads line by line), which the parts and the newest-
    vtherm_api canary use as it is — and every action runs from a full commit, not from a branch
    or tag; only the repository's own action is used by its path. Nothing of SmartPI is
    fetched."""
    import yaml

    commit = re.compile(r"[0-9a-f]{40}")
    action = yaml.safe_load(
        (ROOT / ".github/actions/test-env/action.yml").read_text(encoding="utf-8")
    )
    fetch = "\n".join(step.get("run", "") for step in action["runs"]["steps"])
    assert "refs/tags" not in fetch
    assert re.search(
        r"^\s*scripts/vendor\.sh [\w.-]+/versatile_thermostat [0-9a-f]{40}\b", fetch, re.MULTILINE
    ), fetch
    assert "smartpi" not in fetch.lower()
    tests = _workflow("tests.yml")
    for job in ("parts", "latest-vtherm-api"):
        local = [
            s for s in tests["jobs"][job]["steps"] if s.get("uses") == "./.github/actions/test-env"
        ]
        assert local, job
        assert all((s.get("with") or {}).get("vendor", "pinned") == "pinned" for s in local), job
    steps = [
        step
        for name in ("tests.yml", "validate.yml", "release.yml")
        for job in _workflow(name)["jobs"].values()
        for step in job["steps"]
    ]
    for step in steps + action["runs"]["steps"]:
        uses = step.get("uses")
        if uses is None or uses == "./.github/actions/test-env":
            continue
        assert commit.fullmatch(uses.rpartition("@")[2]), uses


def test_hacs_checks_the_brand() -> None:
    """Since Home Assistant 2026.3 the brand ships in the integration's ``brand/`` folder,
    which the HACS action checks — no longer ignored."""
    workflow = (ROOT / ".github/workflows/validate.yml").read_text(encoding="utf-8")
    assert "ignore:" not in workflow


def _release_script() -> Any:
    import importlib.util
    import sys

    name = "vtherm_zone_boiler_demand_release_script"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts/release.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module  # dataclasses look their module up there
    spec.loader.exec_module(module)
    return module


# --- the release script: a release from main with no file changed ----------------------------
#
# The tests that need git make a repository of their own in ``tmp_path``: a minimal plugin folder
# whose manifest says 0.0.0, a changelog, a commit and a tag. They set a name and an email on each
# command only, never in a configuration; no test touches this repository's git.

needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")

_MANIFEST_AT_TAG: dict[str, Any] = {
    "domain": "vtherm_zone_boiler_demand",
    "name": "Zone Boiler Demand for Versatile Thermostat — a test copy",
    "version": "0.0.0",
    "requirements": ["zeta>=1", "alpha>=2"],
    "codeowners": ["@someone"],
}
_INSTALLATION = (
    "- **Installation**: Home Assistant now installs each release's zip, its version written in\n"
    "  it. Before, it installed the release tag's files. Nothing to do: the update comes as\n"
    "  before."
)
_INSTALLATION_FLAT = (
    "- **Installation**: Home Assistant now installs each release's zip, its version written in "
    "it. Before, it installed the release tag's files. Nothing to do: the update comes as before."
)
_FIX = "- **Fix**: a thing is put right. Before, it went wrong."
_UNRELEASED = f"### Changed\n\n{_INSTALLATION}\n\n### Fixed\n\n{_FIX}\n"
_FILED = (
    "## [0.2.6] — 2026-12-16\n\n### Fixed\n\n- **Old**: an old fix.\n\n"
    "## [0.2.5] — 2026-12-16\n\n### Fixed\n\n- **Older**: an older fix.\n"
)
_PUBLISHED_TEXT = "v0.2.6 false\nv0.2.5 false\n"
_ERROR_PUBLISHED = "the published releases could not be read: nothing checked, nothing drafted"


def _changelog(unreleased: str = _UNRELEASED, filed: str = _FILED) -> str:
    body = f"{unreleased.strip()}\n\n" if unreleased.strip() else ""
    return f"# Changelog\n\nIntro.\n\n## [Unreleased]\n\n{body}{filed}"


def _git(repo: Path, *args: str) -> str:
    done = subprocess.run(
        [
            "git",
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.invalid",
            "-c",
            "commit.gpgsign=false",
            "-c",
            "tag.gpgsign=false",
            *args,
        ],
        cwd=repo,
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    return done.stdout.strip()


def _make_repo(
    tmp_path: Path,
    *,
    changelog: str | None = None,
    manifest: Any = _MANIFEST_AT_TAG,
    tag: str | None = "v0.2.7",
    links: dict[str, str] | None = None,
    name: str = "repo",
) -> Path:
    """A repository holding a plugin folder, a changelog and a README, one commit, one tag.
    ``manifest``: a dict (written as the plugin's own file is), a string (written as it is) or
    None (no file)."""
    repo = tmp_path / name
    component = repo / "custom_components/vtherm_zone_boiler_demand"
    (component / "brand").mkdir(parents=True)
    (component / "translations").mkdir()
    (component / "__init__.py").write_text("VALUE = 1\n", encoding="utf-8")
    (component / "brand/icon.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00\xff\x00 binary")
    (component / "translations/en.json").write_text('{"title": "Boiler"}\n', encoding="utf-8")
    (component / "LICENSE").write_text("a licence text\n", encoding="utf-8")
    if isinstance(manifest, dict):
        text = json.dumps(manifest, indent=2, ensure_ascii=False) + "\n"
        (component / "manifest.json").write_text(text, encoding="utf-8")
    elif manifest is not None:
        (component / "manifest.json").write_text(manifest, encoding="utf-8")
    (repo / "README.md").write_text("a readme\n", encoding="utf-8")
    (repo / "CHANGELOG.md").write_text(
        _changelog() if changelog is None else changelog, encoding="utf-8"
    )
    for link, target in (links or {}).items():
        os.symlink(target, component / link)
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "a release's tree")
    if tag is not None:
        _git(repo, "tag", tag)
    return repo


def _published(*pairs: tuple[str, bool]) -> list[Any]:
    release = _release_script()
    return [release.Published(tag, pre) for tag, pre in pairs]


_REGULAR = (("v0.2.6", False), ("v0.2.5", False))


def _zip_entries(path: Path) -> dict[str, bytes]:
    with zipfile.ZipFile(path) as archive:
        return {info.filename: archive.read(info) for info in archive.infolist()}


def _write_zip(path: Path, entries: dict[str, bytes]) -> None:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in entries.items():
            archive.writestr(name, data)


def _manifest_text(version: str, base: dict[str, Any] = _MANIFEST_AT_TAG) -> bytes:
    return (json.dumps({**base, "version": version}, indent=2, ensure_ascii=False) + "\n").encode()


# --- the tag ------------------------------------------------------------------------------

_BAD_TAGS = [
    "0.2.7",
    "v0.2",
    "v0.2.7.1",
    "v0.2.7b1",
    "v0.2.7-alpha.1",
    "v0.2.7-beta",
    "v0.2.7-beta.",
    "v0.2.7-beta.1x",
    "v0.2.7-rc",
    "v0.2.7-RC.1",
    " v0.2.7",
    "v0.2.7\n",
    "v0.02.7",
    "v00.2.7",
    "v0.2.07",
    "v0.2.7-beta.01",
    "v0.2.7-rc.007",
    "",
]


def test_a_tag_names_a_version_the_project_uses() -> None:
    release = _release_script()
    assert release.version_of("v0.2.7") == ("0.2.7", None)
    assert release.version_of("v0.2.7-beta.1") == ("0.2.7-beta.1", "beta")
    assert release.version_of("v0.2.7-rc.12") == ("0.2.7-rc.12", "rc")
    # A zero alone is a number: only a leading zero in front of other digits is refused.
    assert release.version_of("v0.2.0") == ("0.2.0", None)
    assert release.version_of("v0.10.3") == ("0.10.3", None)
    assert release.version_of("v10.0.0-beta.0")[1] == "beta"


@pytest.mark.parametrize("tag", _BAD_TAGS, ids=repr)
def test_a_tag_that_is_no_version_is_refused(tag: str) -> None:
    """Negative: wrong shape, a missing number, trailing text, a leading zero, nothing at all."""
    release = _release_script()
    with pytest.raises(release.ReleaseError, match=r"a release tag is v<MAJOR\.MINOR\.PATCH>"):
        release.version_of(tag)


# --- the published releases ----------------------------------------------------------------


def test_the_published_releases_are_read_from_the_file_gh_writes() -> None:
    """One release per line, ``<tag> <true|false>`` (the pre-release flag), a space or a tab;
    blank lines are skipped and the order does not matter."""
    release = _release_script()
    text = "v0.2.7-beta.1 true\n\nv0.2.6\tfalse\r\nv0.2.5 false\n\n"
    assert release.parse_published(text) == [
        release.Published("v0.2.7-beta.1", True),
        release.Published("v0.2.6", False),
        release.Published("v0.2.5", False),
    ]
    assert release.parse_published("v0.2.6 false") == [release.Published("v0.2.6", False)]
    # frozen: one release's record never changes under the check
    with pytest.raises(AttributeError):
        release.Published("v0.2.6", False).tag = "v0.2.7"


_BAD_PUBLISHED = {
    "a line that is no tag": "latest true\n",
    "a bad line among good ones": "v0.2.6 false\nlatest true\nv0.2.5 false\n",
    "no flag": "v0.2.6\n",
    "a flag that is no bool": "v0.2.6 maybe\n",
    "a flag in capitals": "v0.2.6 True\n",
    "a flag that is a number": "v0.2.6 1\n",
    "a leading zero in a tag": "v0.02.6 false\n",
    "a tag listed twice": "v0.2.6 false\nv0.2.6 false\n",
    "a tag listed twice with two flags": "v0.2.7-beta.1 true\nv0.2.7-beta.1 false\n",
    "a beta marked as a release": "v0.2.7-beta.1 false\n",
    "a release candidate marked as a release": "v0.2.7-rc.1 false\n",
    "a release marked as a pre-release": "v0.2.7 true\n",
}


@pytest.mark.parametrize("text", list(_BAD_PUBLISHED.values()), ids=list(_BAD_PUBLISHED))
def test_published_releases_that_cannot_be_trusted_are_refused(text: str) -> None:
    """Negative: nothing is checked against a list that is malformed, contradictory or that
    names a tag twice — the run stops and drafts nothing."""
    release = _release_script()
    with pytest.raises(release.ReleaseError, match=_ERROR_PUBLISHED):
        release.parse_published(text)


@pytest.mark.parametrize("text", ["", "\n", "\n\n  \n", "\t\n"], ids=repr)
def test_no_published_release_at_all_is_an_empty_list_not_an_error(text: str) -> None:
    """Plan GH, §4.3 (1): a repository that has published nothing has an empty list — the first
    release's run reads it. ``check_changelog`` decides whether that is
    believable (see below)."""
    release = _release_script()
    assert release.parse_published(text) == []


def test_the_published_releases_file_is_read(tmp_path: Path) -> None:
    release = _release_script()
    file = tmp_path / "published.txt"
    file.write_text(_PUBLISHED_TEXT, encoding="utf-8")
    assert release.read_published(file) == _published(*_REGULAR)


def test_a_published_releases_file_that_is_missing_or_unreadable_is_refused(
    tmp_path: Path,
) -> None:
    """Negative: no file named, a file that is not there, a folder in its place — a failed read
    stops the run even where an empty list is allowed."""
    release = _release_script()
    (tmp_path / "folder").mkdir()
    for path in (None, tmp_path / "absent.txt", tmp_path / "folder"):
        with pytest.raises(release.ReleaseError, match=_ERROR_PUBLISHED):
            release.read_published(path)


def test_an_empty_published_releases_file_reads_as_the_empty_list(tmp_path: Path) -> None:
    """The file the workflow's ``gh`` call writes is empty where nothing was ever published: it
    reads as the text does — an empty list."""
    release = _release_script()
    file = tmp_path / "published.txt"
    file.write_text("", encoding="utf-8")
    assert release.read_published(file) == release.parse_published("") == []


def test_a_published_releases_file_that_is_no_text_is_refused(tmp_path: Path) -> None:
    release = _release_script()
    file = tmp_path / "published.txt"
    file.write_bytes(b"\xff\xfe\x00 not utf-8 \x80\n")
    with pytest.raises(release.ReleaseError, match=_ERROR_PUBLISHED):
        release.read_published(file)


# --- the order of the tags -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("tag", "published"),
    [
        ("v0.2.7", [("v0.2.6", False)]),
        ("v0.2.7", [("v0.2.7-rc.3", True)]),
        ("v0.2.7-rc.1", [("v0.2.7-beta.5", True)]),
        ("v0.2.7-beta.10", [("v0.2.7-beta.9", True)]),
        ("v0.10.0", [("v0.9.9", False)]),
        ("v0.2.10", [("v0.2.9", False)]),
        ("v1.0.0", [("v0.99.99", False), ("v0.2.6", False)]),
        ("v0.2.8", [("v0.2.6", False), ("v0.2.5", False)]),  # v0.2.7 refused: not published
        # the tag's own release is published already (the phone path): left out
        ("v0.2.7", [("v0.2.7", False), ("v0.2.6", False)]),
        ("v0.2.7-beta.1", [("v0.2.7-beta.1", True), ("v0.2.6", False)]),
    ],
)
def test_a_tag_newer_than_every_published_release_passes(
    tag: str, published: list[tuple[str, bool]]
) -> None:
    release = _release_script()
    assert release.check_order(tag, _published(*published)) is None


@pytest.mark.parametrize(
    ("tag", "published", "newest"),
    [
        ("v0.2.5", [("v0.2.6", False)], "v0.2.6"),
        ("v0.2.5", [("v0.2.4", False), ("v0.2.6", False), ("v0.2.3", False)], "v0.2.6"),
        ("v0.2.7-rc.1", [("v0.2.7", False), ("v0.2.6", False)], "v0.2.7"),
        ("v0.2.7-beta.2", [("v0.2.7-rc.1", True)], "v0.2.7-rc.1"),
        ("v0.2.7-beta.1", [("v0.2.7-beta.2", True)], "v0.2.7-beta.2"),
        ("v0.2.7", [("v0.2.8-beta.1", True)], "v0.2.8-beta.1"),
        ("v0.9.9", [("v0.10.0", False)], "v0.10.0"),
        ("v0.2.9", [("v0.2.10", False)], "v0.2.10"),
        ("v0.2.7", [("v0.2.7", False), ("v0.2.8", False)], "v0.2.8"),
    ],
)
def test_a_tag_not_newer_than_a_published_release_is_refused(
    tag: str, published: list[tuple[str, bool]], newest: str
) -> None:
    """Negative: older, the same version at a lower stage (an rc after the release, a beta after
    a release candidate), numbers compared as numbers, the newest of several named."""
    release = _release_script()
    with pytest.raises(release.ReleaseError) as caught:
        release.check_order(tag, _published(*published))
    assert f"{tag} is not newer than {newest}, the newest published release" in str(caught.value)


def test_the_release_before_is_the_newest_published_regular_one() -> None:
    release = _release_script()
    published = _published(
        ("v0.2.7-beta.1", True),
        ("v0.2.6", False),
        ("v0.2.5", False),
        ("v0.2.8-rc.1", True),
        ("v0.2.10", False),
        ("v0.2.9", False),
    )
    assert release.release_before("v0.2.7", published) == "v0.2.6"
    assert release.release_before("v0.2.7-rc.1", published) == "v0.2.6"
    assert release.release_before("v0.2.9", published) == "v0.2.6"
    assert release.release_before("v0.2.11", published) == "v0.2.10"
    assert release.release_before("v0.2.6", published) == "v0.2.5"
    assert release.release_before("v0.2.5", published) is None
    assert release.release_before("v0.1.0", published) is None
    # a pre-release alone, a release newer than the tag alone: none before
    assert release.release_before("v0.3.0-beta.2", _published(("v0.3.0-beta.1", True))) is None
    assert release.release_before("v0.2.5", _published(("v0.2.6", False))) is None


# --- the changelog (pure: its text and the published releases, no git, no files) -------------


def test_unreleased_is_the_text_under_its_heading() -> None:
    release = _release_script()
    assert release.unreleased(_changelog()) == _UNRELEASED.strip()
    only = "# Changelog\n\n## [Unreleased]\n\n### Fixed\n\n- An item.\n"
    assert release.unreleased(only) == "### Fixed\n\n- An item."
    assert release.unreleased("## [Unreleased]\n\nA paragraph.\n\n## [0.1.0]\n\nOld.\n") == (
        "A paragraph."
    )


_BAD_CHANGELOGS = {
    "two headings": (
        _changelog() + "\n## [Unreleased]\n\n### Fixed\n\n- Again.\n",
        r"\[Unreleased\] must be one, and first",
    ),
    "after a released section": (
        "# Changelog\n\n## [0.2.6] — 2026-12-16\n\n### Fixed\n\n- Old.\n\n"
        "## [Unreleased]\n\n### Fixed\n\n- New.\n",
        r"\[Unreleased\] must be one, and first",
    ),
    "no heading": (
        "# Changelog\n\n## [0.2.6] — 2026-12-16\n\n### Fixed\n\n- Old.\n",
        r"\[Unreleased\]",
    ),
    "empty": (_changelog(""), r"\[Unreleased\] is empty: nothing to release"),
    "only blank lines": (
        "# Changelog\n\n## [Unreleased]\n\n\n   \n\n\n" + _FILED,
        r"\[Unreleased\] is empty: nothing to release",
    ),
    "only headings": (
        _changelog("### Changed\n\n### Fixed\n"),
        r"\[Unreleased\] is empty: nothing to release",
    ),
    "last section, nothing in it": (
        "# Changelog\n\n## [Unreleased]\n",
        r"\[Unreleased\] is empty: nothing to release",
    ),
}


@pytest.mark.parametrize(
    ("text", "match"), list(_BAD_CHANGELOGS.values()), ids=list(_BAD_CHANGELOGS)
)
def test_an_unreleased_section_that_cannot_be_released_is_refused(text: str, match: str) -> None:
    """Negative: the changelog's guards, on its text alone."""
    release = _release_script()
    with pytest.raises(release.ReleaseError, match=match):
        release.unreleased(text)
    with pytest.raises(release.ReleaseError, match=match):
        release.check_changelog(text, "v0.2.7", _published(*_REGULAR))


def test_the_changelog_passes_for_the_next_tag() -> None:
    release = _release_script()
    published = _published(*_REGULAR)
    assert release.check_changelog(_changelog(), "v0.2.7", published) == _UNRELEASED.strip()
    # a beta needs no section for a beta before it: only the newest regular release
    beta = _published(("v0.2.7-beta.1", True), *_REGULAR)
    assert release.check_changelog(_changelog(), "v0.2.7-rc.1", beta) == _UNRELEASED.strip()
    # the first release: no release before, no section asked for
    assert release.check_changelog(_changelog(filed=""), "v0.1.0", []) == _UNRELEASED.strip()


@pytest.mark.parametrize("tag", ["v0.1.0", "v0.1.0-beta.1", "v0.1.0-rc.1"])
def test_the_first_release_passes_with_nothing_published_and_nothing_filed(tag: str) -> None:
    """Plan GH, §4.3 (1): an empty list of published releases passes while the changelog has no
    filed ``## [X.Y.Z]`` section — a repository's first release, a beta or a release."""
    release = _release_script()
    assert release.check_changelog(_changelog(filed=""), tag, []) == _UNRELEASED.strip()
    # a filed pre-release heading is no filed regular release
    beta_filed = _changelog(filed="## [0.0.9-beta.1] — 2026-12-16\n\n### Fixed\n\n- x.\n")
    assert release.check_changelog(beta_filed, tag, []) == _UNRELEASED.strip()


@pytest.mark.parametrize(
    "filed",
    [
        "## [0.2.6] — 2026-12-16\n\n### Fixed\n\n- **Old**: an old fix.\n",
        "## [0.2.6]\n\n### Fixed\n\n- **Old**: an old fix.\n",
        _FILED,
        "## [0.0.1] — 2026-12-01\n\n- x.\n",
    ],
    ids=["dated", "undated", "two", "an older one"],
)
@pytest.mark.parametrize("tag", ["v0.2.7", "v0.2.7-beta.1", "v0.3.0"])
def test_an_empty_list_with_a_filed_release_is_refused(tag: str, filed: str) -> None:
    """Negative: a changelog that has filed a release while the list of published ones is empty
    is a list that cannot be believed (a read that succeeded but wrongly listed nothing): the
    check of the tag's order would be skipped, so the run stops, with the very error
    ``read_published`` raises for a failed read."""
    release = _release_script()
    with pytest.raises(release.ReleaseError, match=_ERROR_PUBLISHED) as caught:
        release.check_changelog(_changelog(filed=filed), tag, [])
    assert "(no release listed)" in str(caught.value)


def test_a_version_filed_before_cannot_be_released_again() -> None:
    """Negative: ``## [0.2.7]`` is there already, with or without a date after it."""
    release = _release_script()
    published = _published(*_REGULAR)
    for heading in ("## [0.2.7] — 2026-12-10", "## [0.2.7]"):
        text = _changelog(filed=f"{heading}\n\n### Fixed\n\n- Hm.\n\n{_FILED}")
        with pytest.raises(release.ReleaseError, match=r"already has \[0\.2\.7\]: filed before"):
            release.check_changelog(text, "v0.2.7", published)


def test_the_release_before_must_be_filed_first() -> None:
    """Negative: with no section for the release before — or an empty one — its notes would be
    repeated in the next release's; a beta before it, with no section, is not asked for."""
    release = _release_script()
    published = _published(*_REGULAR)
    missing = _changelog(filed="## [0.2.5] — 2026-12-16\n\n### Fixed\n\n- x.\n")
    empty = _changelog(filed="## [0.2.6] — 2026-12-16\n\n## [0.2.5] — 2026-12-16\n\n- x.\n")
    for text in (missing, empty):
        with pytest.raises(release.ReleaseError, match=r"no section \[0\.2\.6\]"):
            release.check_changelog(text, "v0.2.7", published)
    # the same when the tag is a pre-release: its release before is the regular v0.2.6
    with pytest.raises(release.ReleaseError, match=r"no section \[0\.2\.6\]"):
        release.check_changelog(missing, "v0.2.7-beta.1", published)
    # a published beta of 0.2.6 with no section is fine: the release before is the regular one
    ok = _published(("v0.2.6-beta.1", True), *_REGULAR)
    assert release.check_changelog(_changelog(), "v0.2.7", ok) == _UNRELEASED.strip()


# --- the notes: prepare, on a repository of its own ------------------------------------------


@needs_git
def test_a_release_takes_its_notes_from_unreleased(tmp_path: Path) -> None:
    """The notes are ``[Unreleased]``'s text, its wrapped lines joined, no heading repeating the
    version (the owner, 2026-12-14), ending with the link comparing the release with the newest
    published regular release; the title is "Zone Boiler Demand for Versatile Thermostat
    v<version>"."""
    release = _release_script()
    repo = _make_repo(tmp_path)
    done = release.prepare("v0.2.7", _published(*_REGULAR), repo)
    assert (done.tag, done.version, done.prerelease) == ("v0.2.7", "0.2.7", False)
    assert done.title == "Zone Boiler Demand for Versatile Thermostat v0.2.7"
    assert done.notes.startswith("### Changed\n\n" + _INSTALLATION_FLAT + "\n\n### Fixed\n\n")
    assert _FIX in done.notes
    assert "an old fix" not in done.notes  # a filed section is not the notes
    assert "pre-release" not in done.notes
    assert "Unreleased" not in done.notes
    assert done.notes.rstrip().endswith(
        f"**Full Changelog**: {release.REPOSITORY}/compare/v0.2.6...v0.2.7"
    )
    assert done.notes.endswith("\n")
    assert "\n\n**Full Changelog**" in done.notes  # a blank line before it, as every block


@needs_git
def test_a_beta_and_a_release_candidate_are_pre_releases_with_the_same_notes(
    tmp_path: Path,
) -> None:
    """A beta's and a release candidate's notes are ``[Unreleased]`` too, opened by
    the pre-release sentence; their release before is the newest regular release, whatever
    pre-releases were published between, and nothing of theirs has to be filed."""
    release = _release_script()
    repo = _make_repo(tmp_path, tag="v0.2.7-beta.2")
    _git(repo, "tag", "v0.2.7-rc.1")
    published = _published(("v0.2.7-beta.1", True), *_REGULAR)
    beta = release.prepare("v0.2.7-beta.2", published, repo)
    assert (beta.version, beta.prerelease) == ("0.2.7-beta.2", True)
    assert beta.title == "Zone Boiler Demand for Versatile Thermostat v0.2.7-beta.2"
    assert beta.notes.startswith("A pre-release, for testing.")
    assert "pre-release switch" in beta.notes
    assert (
        "https://github.com/Shadow-230/vtherm-zone-boiler-demand"
        "/blob/v0.2.7-beta.2/docs/en/user-guide/user-guide.md#installation"
    ) in beta.notes
    first_block, _, rest = beta.notes.partition("\n\n")
    assert "\n" not in first_block
    assert rest.startswith("### Changed\n\n" + _INSTALLATION_FLAT)
    assert beta.notes.rstrip().endswith(
        f"**Full Changelog**: {release.REPOSITORY}/compare/v0.2.6...v0.2.7-beta.2"
    )
    rc = release.prepare(
        "v0.2.7-rc.1", [*published, release.Published("v0.2.7-beta.2", True)], repo
    )
    assert (rc.prerelease, rc.title) == (
        True,
        "Zone Boiler Demand for Versatile Thermostat v0.2.7-rc.1",
    )
    assert rc.notes.startswith("A pre-release, for testing.")
    assert _INSTALLATION_FLAT in rc.notes
    assert rc.notes.rstrip().endswith("/compare/v0.2.6...v0.2.7-rc.1")


@needs_git
def test_the_first_release_has_no_link_and_needs_no_section_before_it(tmp_path: Path) -> None:
    """With no published regular release there is none to compare with and none to have filed."""
    release = _release_script()
    repo = _make_repo(tmp_path, changelog=_changelog(filed=""), tag="v0.3.0-beta.2")
    done = release.prepare("v0.3.0-beta.2", _published(("v0.3.0-beta.1", True)), repo)
    assert "Full Changelog" not in done.notes
    assert _INSTALLATION_FLAT in done.notes


@needs_git
@pytest.mark.parametrize("tag", ["v0.1.0-beta.1", "v0.1.0"])
def test_the_first_ever_release_is_drafted_with_nothing_published(tmp_path: Path, tag: str) -> None:
    """Plan GH, §4.3 (1): nothing published yet and nothing filed — the notes, the zip and the
    outputs are written, no link to compare with, and the pre-release flag is the tag's."""
    release = _release_script()
    repo = _make_repo(tmp_path, changelog=_changelog(filed=""), tag=tag)
    done = release.prepare(tag, [], repo)
    assert done.title == f"Zone Boiler Demand for Versatile Thermostat {tag}"
    assert done.prerelease is (tag != "v0.1.0")
    assert "Full Changelog" not in done.notes
    assert _INSTALLATION_FLAT in done.notes
    published = tmp_path / "published.txt"
    published.write_text("", encoding="utf-8")  # what ``gh`` writes for no release
    argv = _argv(tmp_path, tag, published, "--output", str(tmp_path / "outputs"))
    assert release.main(argv, root=repo) == 0
    assert (tmp_path / "notes.md").is_file()
    assert (tmp_path / "p.zip").is_file()
    assert f"prerelease={'false' if tag == 'v0.1.0' else 'true'}" in (
        tmp_path / "outputs"
    ).read_text(encoding="utf-8")


@needs_git
def test_a_release_refused_leaves_no_trace_in_the_next_one(tmp_path: Path) -> None:
    """The deadlock case: v0.2.6 is the newest published release; v0.2.7 was pushed and refused
    (or left a draft), so it is not published and blocks nothing; v0.2.8 passes, and its release
    before is v0.2.6 — the link says so."""
    release = _release_script()
    repo = _make_repo(tmp_path, tag="v0.2.8")
    published = _published(*_REGULAR)  # no v0.2.7: a draft and a refusal are not in the file
    done = release.prepare("v0.2.8", published, repo)
    assert done.notes.rstrip().endswith(
        f"**Full Changelog**: {release.REPOSITORY}/compare/v0.2.6...v0.2.8"
    )


@needs_git
def test_the_tags_own_release_published_before_the_run_is_left_out(tmp_path: Path) -> None:
    """The phone path publishes the release (with the notes and the zip Claude gives) before the
    run: it is in the list, and the tag is not refused as older than itself; the link still
    compares with the regular release before it."""
    release = _release_script()
    repo = _make_repo(tmp_path)
    done = release.prepare("v0.2.7", _published(("v0.2.7", False), *_REGULAR), repo)
    assert done.notes.rstrip().endswith("/compare/v0.2.6...v0.2.7")
    repo = _make_repo(tmp_path, tag="v0.2.7-beta.1", name="beta")
    done = release.prepare("v0.2.7-beta.1", _published(("v0.2.7-beta.1", True), *_REGULAR), repo)
    assert done.prerelease is True
    assert done.notes.rstrip().endswith("/compare/v0.2.6...v0.2.7-beta.1")


@needs_git
def test_the_files_come_from_the_ref_not_the_working_folder(tmp_path: Path) -> None:
    """The changelog and the manifest are read from the ref's tree: a changelog edited or a
    manifest changed after the tag, uncommitted or committed, changes nothing; ``--ref`` names a
    commit (a tag is not needed) and its own changelog counts."""
    release = _release_script()
    repo = _make_repo(tmp_path)
    (repo / "CHANGELOG.md").write_text(_changelog("", _FILED), encoding="utf-8")  # emptied now
    done = release.prepare("v0.2.7", _published(*_REGULAR), repo)
    assert _INSTALLATION_FLAT in done.notes
    (repo / "CHANGELOG.md").write_text(
        _changelog("### Fixed\n\n- **Later**: a later change.\n"), encoding="utf-8"
    )
    _git(repo, "commit", "-q", "-a", "-m", "a later change")
    later = _git(repo, "rev-parse", "HEAD")
    tagged = release.prepare("v0.2.7", _published(*_REGULAR), repo)
    assert "Later" not in tagged.notes
    from_commit = release.prepare("v0.2.7", _published(*_REGULAR), repo, ref=later)
    assert "- **Later**: a later change." in from_commit.notes
    assert _INSTALLATION_FLAT not in from_commit.notes
    # a tag that was never made is no obstacle where the ref is given
    new = release.prepare("v0.2.9", _published(*_REGULAR), repo, ref=later)
    assert new.title == "Zone Boiler Demand for Versatile Thermostat v0.2.9"


@needs_git
def test_a_manifest_in_the_working_folder_does_not_stand_for_the_trees(tmp_path: Path) -> None:
    """Negative: the tag's tree has no manifest; a good one beside it, untracked, is not read."""
    release = _release_script()
    repo = _make_repo(tmp_path, manifest=None)
    component = repo / "custom_components/vtherm_zone_boiler_demand"
    (component / "manifest.json").write_text('{"version": "0.0.0"}', encoding="utf-8")
    with pytest.raises(release.ReleaseError, match=r"manifest\.json"):
        release.prepare("v0.2.7", _published(*_REGULAR), repo)


def _git_finds_a_repository(folder: Path) -> bool:
    """Whether plain git, started in ``folder`` with this process's environment, finds one."""
    done = subprocess.run(
        ["git", "rev-parse", "--git-dir"],
        cwd=folder,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    return done.returncode == 0


def _close_the_way_up(monkeypatch: pytest.MonkeyPatch, ceiling: Path) -> None:
    """Keep git, started below ``ceiling``, from climbing into it or above it. pytest's temporary
    folder lies inside the project's checkout, so without this a folder meant to be no repository
    is read as the project's own. The path is resolved: git compares it with the real path of the
    folder it walks through, which a link in it would make differ. The variables that point git
    at a repository directly are cleared too (a git hook sets them)."""
    for name in (
        "GIT_DIR",
        "GIT_WORK_TREE",
        "GIT_COMMON_DIR",
        "GIT_INDEX_FILE",
        "GIT_OBJECT_DIRECTORY",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(ceiling.resolve()))


@needs_git
def test_git_that_cannot_read_a_folder_is_an_error_not_silence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Negative: no repository here — the run refuses; it never carries on with nothing read.
    The folder lies under pytest's temporary folder, inside the project's checkout: git is kept
    from climbing out of it, and the test proves that git finds no repository there."""
    release = _release_script()
    plain = tmp_path / "plain"
    plain.mkdir()
    _close_the_way_up(monkeypatch, tmp_path)
    assert not _git_finds_a_repository(plain), "git found a repository above the test's folder"
    with pytest.raises(release.ReleaseError, match="git cannot read it here"):
        release.prepare("v0.2.7", _published(*_REGULAR), plain)
    with pytest.raises(release.ReleaseError, match="git cannot read it here"):
        release.package(plain, "v0.2.7", tmp_path / "x.zip", "0.2.7")
    assert not (tmp_path / "x.zip").exists()


@needs_git
def test_a_plain_folder_in_a_repository_with_the_tag_is_no_repository_once_git_may_not_climb(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Mixed up: the surrounding repository does hold the tag and a plain folder lies in it. With
    git free to climb, the folder reads the tag from the repository above (the trap); with the way
    up closed at the repository's folder, the refusal is the one of no repository at all, whatever
    tags the checkout around the tests holds."""
    release = _release_script()
    repo = _make_repo(tmp_path)
    plain = repo / "plain"
    plain.mkdir()
    assert _git_finds_a_repository(plain)
    trapped = release.prepare("v0.2.7", _published(*_REGULAR), plain)
    assert _INSTALLATION_FLAT in trapped.notes
    _close_the_way_up(monkeypatch, repo)
    assert _git_finds_a_repository(repo)
    assert not _git_finds_a_repository(plain), "git found a repository above the test's folder"
    with pytest.raises(release.ReleaseError, match="git cannot read it here"):
        release.prepare("v0.2.7", _published(*_REGULAR), plain)


@needs_git
def test_a_ref_that_looks_like_an_option_is_refused(tmp_path: Path) -> None:
    """Negative: ``--ref -x`` is a ref git cannot read, never an option passed to git."""
    release = _release_script()
    repo = _make_repo(tmp_path)
    for ref in ("-x", "--output=elsewhere", "--help"):
        with pytest.raises(release.ReleaseError, match="git cannot read it here"):
            release.prepare("v0.2.7", _published(*_REGULAR), repo, ref=ref)
        with pytest.raises(release.ReleaseError, match="git cannot read it here"):
            release.package(repo, ref, tmp_path / "x.zip", "0.2.7")
    assert not (repo / "elsewhere").exists()
    assert not (tmp_path / "x.zip").exists()


# --- what is refused, through the functions and through main ------------------------------------


def _refusal(**case: Any) -> dict[str, Any]:
    case.setdefault("tag", "v0.2.7")
    case.setdefault("published", _PUBLISHED_TEXT)
    case.setdefault("repo", {})
    case.setdefault("ref", None)
    return case


_MANIFESTS = {
    "missing": None,
    "not JSON": "{not json",
    "empty": "",
    "a list": "[]",
    "a string": '"0.0.0"',
    "no version": '{"domain": "vtherm_zone_boiler_demand"}',
    "version null": '{"version": null}',
    "version a number": '{"version": 7}',
    "version a list": '{"version": ["0.0.0"]}',
}
_REFUSALS: dict[str, dict[str, Any]] = {
    **{
        f"tag {tag!r}": _refusal(tag=tag, match=r"a release tag is v<MAJOR\.MINOR\.PATCH>")
        for tag in (
            "0.2.7",
            "v0.2.7b1",
            "v0.2.7-alpha.1",
            "v0.2.7-beta",
            "v0.2.7-beta.1x",
            "v0.02.7",
            "v0.2.7-beta.01",
            "",
        )
    },
    "no --published": _refusal(published="@none", match=_ERROR_PUBLISHED),
    "--published absent": _refusal(published="@absent", match=_ERROR_PUBLISHED),
    "--published a folder": _refusal(published="@folder", match=_ERROR_PUBLISHED),
    # An empty list is believed only where the changelog has filed no release (plan GH, §4.3):
    # the default changelog of ``_make_repo`` has two.
    "nothing published, yet releases filed": _refusal(
        published="", match=rf"{_ERROR_PUBLISHED} \(no release listed\)"
    ),
    "nothing but blank lines published, yet releases filed": _refusal(
        published="\n  \n", match=rf"{_ERROR_PUBLISHED} \(no release listed\)"
    ),
    "nothing published, a beta tag, yet a release filed": _refusal(
        tag="v0.2.7-beta.1", published="", match=rf"{_ERROR_PUBLISHED} \(no release listed\)"
    ),
    **{
        f"published: {name}": _refusal(published=text, match=_ERROR_PUBLISHED)
        for name, text in _BAD_PUBLISHED.items()
    },
    "older than the newest published": _refusal(
        tag="v0.2.5", match=r"v0\.2\.5 is not newer than v0\.2\.6, the newest published release"
    ),
    "the release candidate after its release": _refusal(
        tag="v0.2.7-rc.1",
        published="v0.2.7 false\nv0.2.6 false\n",
        match=r"v0\.2\.7-rc\.1 is not newer than v0\.2\.7",
    ),
    "older than a published pre-release": _refusal(
        published="v0.2.8-beta.1 true\nv0.2.6 false\n",
        match=r"v0\.2\.7 is not newer than v0\.2\.8-beta\.1",
    ),
    "the tag missing locally": _refusal(
        repo={"tag": None}, match=r"v0\.2\.7: git cannot read it here"
    ),
    "a commit git does not know": _refusal(ref="0" * 40, match="git cannot read it here"),
    "a ref that is no name": _refusal(ref="no-such-branch", match="git cannot read it here"),
    **{
        f"changelog: {name}": _refusal(repo={"changelog": text}, match=match)
        for name, (text, match) in _BAD_CHANGELOGS.items()
    },
    "the version filed before": _refusal(
        repo={"changelog": _changelog(filed="## [0.2.7] — 2026-12-10\n\n### Fixed\n\n- x.\n")},
        match=r"CHANGELOG\.md already has \[0\.2\.7\]: filed before",
    ),
    "the release before not filed": _refusal(
        repo={"changelog": _changelog(filed="## [0.2.5] — 2026-12-16\n\n### Fixed\n\n- x.\n")},
        match=r"CHANGELOG\.md has no section \[0\.2\.6\]: file 0\.2\.6's bookkeeping first",
    ),
    "the release before empty": _refusal(
        repo={"changelog": _changelog(filed="## [0.2.6] — 2026-12-16\n\n## [0.2.5]\n\n- x.\n")},
        match=r"has no section \[0\.2\.6\]",
    ),
    **{
        f"manifest {name}": _refusal(repo={"manifest": text}, match=r"manifest\.json")
        for name, text in _MANIFESTS.items()
    },
}


def _published_file(tmp_path: Path, spec: str) -> Path | None:
    """``@none``: no file named; ``@absent``: a name with no file; ``@folder``: a folder; else
    the text of the file."""
    path = tmp_path / "published.txt"
    if spec == "@none":
        return None
    if spec == "@folder":
        path.mkdir()
    elif spec != "@absent":
        path.write_text(spec, encoding="utf-8")
    return path


def _argv(tmp_path: Path, tag: str, published: Path | None, *extra: str) -> list[str]:
    argv = [tag]
    if published is not None:
        argv += ["--published", str(published)]
    argv += ["--notes", str(tmp_path / "notes.md"), "--package", str(tmp_path / "p.zip")]
    return [*argv, *extra]


def _repo_for(tmp_path: Path, case: dict[str, Any]) -> Path:
    kwargs = dict(case["repo"])
    kwargs.setdefault("tag", case["tag"] or None)
    return _make_repo(tmp_path, **kwargs)


@needs_git
@pytest.mark.parametrize("case", list(_REFUSALS.values()), ids=list(_REFUSALS))
def test_a_tag_that_cannot_be_released_raises_the_error_it_names(
    tmp_path: Path, case: dict[str, Any]
) -> None:
    """Negative: each guard of the script, called as the workflow's run does."""
    release = _release_script()
    repo = _repo_for(tmp_path, case)
    path = _published_file(tmp_path, case["published"])

    def check() -> None:
        release.prepare(case["tag"], release.read_published(path), repo, ref=case["ref"])

    with pytest.raises(release.ReleaseError, match=case["match"]):
        check()


@needs_git
@pytest.mark.parametrize("case", list(_REFUSALS.values()), ids=list(_REFUSALS))
def test_a_refused_tag_stops_the_run_with_an_error_and_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], case: dict[str, Any]
) -> None:
    """Negative, at the workflow's level: ``main`` returns 1 and prints ``::error::`` with the
    reason; no notes, no zip, no outputs — nothing is drafted — and the repository is untouched."""
    release = _release_script()
    repo = _repo_for(tmp_path, case)
    extra = ["--output", str(tmp_path / "outputs")]
    if case["ref"]:
        extra += ["--ref", case["ref"]]
    argv = _argv(tmp_path, case["tag"], _published_file(tmp_path, case["published"]), *extra)
    assert release.main(argv, root=repo) == 1
    out = capsys.readouterr().out
    assert "::error::" in out
    assert re.search(case["match"], out), out
    assert not (tmp_path / "notes.md").exists()
    assert not (tmp_path / "p.zip").exists()
    assert not (tmp_path / "outputs").exists()
    assert _git(repo, "status", "--porcelain") == ""


# --- the zip: the ref's tree, the tag's version in its manifest ---------------------------------

_COMPONENT = "custom_components/vtherm_zone_boiler_demand"
_COMPONENT_FILES = [
    "LICENSE",
    "__init__.py",
    "brand/icon.png",
    "manifest.json",
    "translations/en.json",
]


@needs_git
@pytest.mark.parametrize("version", ["0.2.7", "0.2.7-beta.1"])
def test_the_zip_holds_the_trees_files_at_its_top_with_the_tags_version(
    tmp_path: Path, version: str
) -> None:
    """The integration's folder at the ref, its files at the zip's top (a manual installation
    or HACS's extract goes into ``custom_components/vtherm_zone_boiler_demand/``), names sorted;
    the manifest is the tree's JSON with only ``version`` set — keys in their order, two-space
    indent, a final newline — and nothing outside the plugin's folder comes along."""
    release = _release_script()
    repo = _make_repo(tmp_path)
    target = tmp_path / "out.zip"
    names = release.package(repo, "v0.2.7", target, version)
    assert names == sorted(_COMPONENT_FILES)
    entries = _zip_entries(target)
    assert list(entries) == names
    for name in names:
        if name != "manifest.json":
            assert entries[name] == (repo / _COMPONENT / name).read_bytes(), name
    assert entries["manifest.json"] == _manifest_text(version)
    parsed = json.loads(entries["manifest.json"])
    assert list(parsed) == list(_MANIFEST_AT_TAG)
    assert parsed == {**_MANIFEST_AT_TAG, "version": version}
    assert "—" in entries["manifest.json"].decode("utf-8")  # not escaped
    # the working folder is as it was: the placeholder stays, nothing was written there
    assert json.loads((repo / _COMPONENT / "manifest.json").read_text())["version"] == "0.0.0"
    assert _git(repo, "status", "--porcelain") == ""


@needs_git
def test_the_zip_is_the_tag_s_tree_not_the_working_folder(tmp_path: Path) -> None:
    """Negative: files changed, added or left behind in the working folder — a tracked file
    edited, an untracked one, compiled Python, a manifest with another name and version — and a
    commit made after the tag do not reach the zip, which equals the tag's tree."""
    release = _release_script()
    repo = _make_repo(tmp_path)
    component = repo / _COMPONENT
    originals = {name: (component / name).read_bytes() for name in _COMPONENT_FILES}
    (component / "translations/en.json").write_text('{"title": "Later"}\n', encoding="utf-8")
    _git(repo, "commit", "-q", "-a", "-m", "after the tag")
    (component / "__init__.py").write_text("VALUE = 2\n", encoding="utf-8")
    (component / "manifest.json").write_text(
        json.dumps({**_MANIFEST_AT_TAG, "name": "Changed", "version": "9.9.9"}), encoding="utf-8"
    )
    (component / "extra.py").write_text("EXTRA = 1\n", encoding="utf-8")
    (component / "__pycache__").mkdir()
    (component / "__pycache__/extra.cpython-312.pyc").write_bytes(b"pyc")
    working = (component / "manifest.json").read_bytes()
    target = tmp_path / "out.zip"
    names = release.package(repo, "v0.2.7", target, "0.2.7")
    assert names == sorted(_COMPONENT_FILES)
    entries = _zip_entries(target)
    for name in _COMPONENT_FILES:
        if name != "manifest.json":
            assert entries[name] == originals[name], name
    assert json.loads(entries["manifest.json"]) == {**_MANIFEST_AT_TAG, "version": "0.2.7"}
    assert (component / "manifest.json").read_bytes() == working  # not rewritten
    release.verify_package(repo, "v0.2.7", target, "0.2.7")


@needs_git
def test_compiled_python_in_the_tree_is_not_zipped(tmp_path: Path) -> None:
    """A ``__pycache__`` or a ``.pyc`` that somehow entered the tree never goes into the zip."""
    release = _release_script()
    repo = _make_repo(tmp_path)
    component = repo / _COMPONENT
    (component / "__pycache__").mkdir()
    (component / "__pycache__/x.cpython-312.pyc").write_bytes(b"pyc")
    (component / "compiled.pyc").write_bytes(b"pyc")
    _git(repo, "add", "-f", "-A")
    _git(repo, "commit", "-q", "-m", "compiled files")
    _git(repo, "tag", "v0.2.8")
    names = release.package(repo, "v0.2.8", tmp_path / "out.zip", "0.2.8")
    assert names == sorted(_COMPONENT_FILES)
    assert list(_zip_entries(tmp_path / "out.zip")) == names


@needs_git
def test_a_link_in_the_tree_is_refused(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Negative: a tree entry that is no regular file (a link) would be written as what it points
    to, or as its text — the package refuses, and ``main`` leaves no zip."""
    release = _release_script()
    repo = _make_repo(tmp_path, links={"alias.py": "__init__.py"})
    with pytest.raises(release.ReleaseError, match="not a regular file in the tree"):
        release.package(repo, "v0.2.7", tmp_path / "out.zip", "0.2.7")
    published = _published_file(tmp_path, _PUBLISHED_TEXT)
    assert release.main(_argv(tmp_path, "v0.2.7", published), root=repo) == 1
    out = capsys.readouterr().out
    assert "::error::" in out
    assert "not a regular file in the tree" in out
    assert not (tmp_path / "p.zip").exists()
    assert not (tmp_path / "notes.md").exists()


@needs_git
def test_a_submodule_in_the_tree_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Negative: a gitlink (mode 160000) under the plugin's folder is no file to put in a zip —
    the package refuses, and ``main`` leaves no zip and no notes."""
    release = _release_script()
    repo = _make_repo(tmp_path, tag=None)
    _git(repo, "update-index", "--add", "--cacheinfo", f"160000,{'ab' * 20},{_COMPONENT}/sub")
    _git(repo, "commit", "-q", "-m", "a submodule")
    _git(repo, "tag", "v0.2.7")
    with pytest.raises(release.ReleaseError, match="not a regular file in the tree"):
        release.package(repo, "v0.2.7", tmp_path / "out.zip", "0.2.7")
    assert not (tmp_path / "out.zip").exists()
    published = _published_file(tmp_path, _PUBLISHED_TEXT)
    assert release.main(_argv(tmp_path, "v0.2.7", published), root=repo) == 1
    out = capsys.readouterr().out
    assert "::error::" in out
    assert "not a regular file in the tree" in out
    assert not (tmp_path / "p.zip").exists()
    assert not (tmp_path / "notes.md").exists()


@needs_git
def test_awkward_names_and_modes_are_zipped_as_they_are(tmp_path: Path) -> None:
    """A name with a space and non-ASCII letters, a file with the executable bit: each goes in
    with its exact name and bytes, and the zip verifies against the tree."""
    release = _release_script()
    repo = _make_repo(tmp_path, tag=None)
    component = repo / _COMPONENT
    (component / "sub dir").mkdir()
    (component / "sub dir/zażółć.py").write_bytes("NAME = 'zażółć'\n".encode())
    (component / "run.sh").write_bytes(b"#!/bin/sh\nexit 0\n")
    (component / "run.sh").chmod(0o755)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "awkward names")
    _git(repo, "tag", "v0.2.8")
    assert _git(repo, "ls-files", "-s", f"{_COMPONENT}/run.sh").startswith("100755")
    target = tmp_path / "out.zip"
    names = release.package(repo, "v0.2.8", target, "0.2.8")
    assert names == sorted([*_COMPONENT_FILES, "sub dir/zażółć.py", "run.sh"])
    entries = _zip_entries(target)
    assert list(entries) == names
    assert entries["sub dir/zażółć.py"] == "NAME = 'zażółć'\n".encode()
    assert entries["run.sh"] == b"#!/bin/sh\nexit 0\n"
    assert release.verify_package(repo, "v0.2.8", target, "0.2.8") is None


@needs_git
def test_the_repositorys_own_tree_is_zipped_as_committed(tmp_path: Path) -> None:
    """The real tree at HEAD: the zip's names are the files ``git ls-tree`` lists under the
    plugin's folder (read here, apart from the script), none compiled; every file's bytes are the
    blob's but the manifest's, which is the tree's JSON with only ``version`` set."""
    release = _release_script()
    prefix = f"{_COMPONENT}/"

    def git_out(*args: str) -> bytes:
        done = subprocess.run(
            ["git", *args], cwd=ROOT, capture_output=True, timeout=120, check=False
        )
        if done.returncode != 0:
            pytest.skip("the repository is not a git checkout with a commit")
        return done.stdout

    listed = git_out("ls-tree", "-r", "-z", "--name-only", "HEAD", "--", prefix)
    paths = sorted(p.decode() for p in listed.split(b"\0") if p)
    assert paths, "the plugin's folder is not in HEAD"
    expected = [p[len(prefix) :] for p in paths]
    assert not [n for n in expected if "__pycache__" in n or n.endswith(".pyc")]
    target = tmp_path / "own.zip"
    names = release.package(ROOT, "HEAD", target, "0.2.7")
    assert names == sorted(expected)
    entries = _zip_entries(target)
    assert list(entries) == names
    for path in paths:
        name = path[len(prefix) :]
        blob = git_out("cat-file", "blob", f"HEAD:{path}")
        if name == "manifest.json":
            tree = json.loads(blob)
            written = json.loads(entries[name])
            assert written == {**tree, "version": "0.2.7"}
            assert list(written) == list(tree)
        else:
            assert entries[name] == blob, name
    assert release.verify_package(ROOT, "HEAD", target, "0.2.7") is None


@needs_git
def test_a_zip_equal_to_the_tree_is_verified(tmp_path: Path) -> None:
    release = _release_script()
    repo = _make_repo(tmp_path)
    release.package(repo, "v0.2.7", tmp_path / "out.zip", "0.2.7")
    assert release.verify_package(repo, "v0.2.7", tmp_path / "out.zip", "0.2.7") is None


def _reversed_manifest(entries: dict[str, bytes]) -> dict[str, bytes]:
    parsed = json.loads(entries["manifest.json"])
    text = json.dumps(dict(reversed(list(parsed.items()))), indent=2, ensure_ascii=False) + "\n"
    return {**entries, "manifest.json": text.encode()}


_CRAFTED: dict[str, tuple[Any, str, tuple[str, ...]]] = {
    "a wrong version": (
        lambda e: {**e, "manifest.json": _manifest_text("0.2.8")},
        r"the zip's manifest says .*0\.2\.8",
        (),
    ),
    "the placeholder left in": (
        lambda e: {**e, "manifest.json": _manifest_text("0.0.0")},
        r"the zip's manifest says .*0\.0\.0",
        (),
    ),
    "another key's value": (
        lambda e: {
            **e,
            "manifest.json": _manifest_text("0.2.7", {**_MANIFEST_AT_TAG, "name": "Other"}),
        },
        r"(?i)manifest",
        (),
    ),
    "a key more": (
        lambda e: {
            **e,
            "manifest.json": _manifest_text("0.2.7", {**_MANIFEST_AT_TAG, "extra": True}),
        },
        r"(?i)manifest",
        (),
    ),
    "a key fewer": (
        lambda e: {
            **e,
            "manifest.json": _manifest_text(
                "0.2.7", {k: v for k, v in _MANIFEST_AT_TAG.items() if k != "codeowners"}
            ),
        },
        r"(?i)manifest",
        (),
    ),
    "the keys in another order": (_reversed_manifest, r"(?i)manifest", ()),
    "a manifest that is no JSON": (
        lambda e: {**e, "manifest.json": b"{not json"},
        r"(?i)manifest",
        (),
    ),
    "a file missing": (
        lambda e: {k: v for k, v in e.items() if k != "__init__.py"},
        r"the zip differs from v0\.2\.7's tree",
        ("__init__.py",),
    ),
    "a file more": (
        lambda e: {**e, "extra.py": b"x"},
        r"the zip differs from v0\.2\.7's tree",
        ("extra.py",),
    ),
    "a file whose bytes differ": (
        lambda e: {**e, "brand/icon.png": b"changed"},
        r"the zip differs from v0\.2\.7's tree",
        ("brand/icon.png",),
    ),
    "compiled Python": (
        lambda e: {**e, "__pycache__/x.cpython-312.pyc": b"pyc"},
        r"the zip differs from v0\.2\.7's tree",
        ("__pycache__/x.cpython-312.pyc",),
    ),
    "a .pyc at the top": (
        lambda e: {**e, "compiled.pyc": b"pyc"},
        r"the zip differs from v0\.2\.7's tree",
        ("compiled.pyc",),
    ),
    "a copy under the plugin's folder": (
        lambda e: {**e, f"{_COMPONENT}/__init__.py": e["__init__.py"]},
        r"the zip differs from v0\.2\.7's tree",
        (f"{_COMPONENT}/__init__.py",),
    ),
    "several differences, all named": (
        lambda e: {**{k: v for k, v in e.items() if k != "__init__.py"}, "LICENSE": b"other"},
        r"the zip differs from v0\.2\.7's tree",
        ("__init__.py", "LICENSE"),
    ),
}


@needs_git
@pytest.mark.parametrize("case", list(_CRAFTED.values()), ids=list(_CRAFTED))
def test_a_zip_that_differs_from_the_tree_is_refused_naming_what_differs(
    tmp_path: Path, case: tuple[Any, str, tuple[str, ...]]
) -> None:
    """Negative: ``verify_package`` reopens the zip; a wrong version, any other change to the
    manifest, a file missing, extra, changed or compiled is found, each file named."""
    mutate, match, named = case
    release = _release_script()
    repo = _make_repo(tmp_path)
    good = tmp_path / "good.zip"
    release.package(repo, "v0.2.7", good, "0.2.7")
    bad = tmp_path / "bad.zip"
    _write_zip(bad, mutate(_zip_entries(good)))
    with pytest.raises(release.ReleaseError, match=match) as caught:
        release.verify_package(repo, "v0.2.7", bad, "0.2.7")
    for name in named:
        assert name in str(caught.value), name


@needs_git
def test_a_zip_that_is_missing_or_no_zip_is_refused(tmp_path: Path) -> None:
    """Negative: nothing to reopen, or something that is no archive."""
    release = _release_script()
    repo = _make_repo(tmp_path)
    with pytest.raises(release.ReleaseError, match="the zip cannot be read"):
        release.verify_package(repo, "v0.2.7", tmp_path / "absent.zip", "0.2.7")
    (tmp_path / "junk.zip").write_bytes(b"not a zip at all")
    with pytest.raises(release.ReleaseError, match="the zip cannot be read"):
        release.verify_package(repo, "v0.2.7", tmp_path / "junk.zip", "0.2.7")


# --- main -----------------------------------------------------------------------------------


@needs_git
def test_main_writes_the_notes_the_zip_and_the_outputs(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The workflow reads the title and whether it is a pre-release from the step's outputs
    (appended to the file ``--output`` names), drafts with the notes and the zip."""
    release = _release_script()
    repo = _make_repo(tmp_path)
    published = _published_file(tmp_path, _PUBLISHED_TEXT)
    outputs = tmp_path / "outputs"
    outputs.write_text("earlier=1\n", encoding="utf-8")
    argv = _argv(tmp_path, "v0.2.7", published, "--output", str(outputs))
    assert release.main(argv, root=repo) == 0
    assert outputs.read_text(encoding="utf-8").splitlines() == [
        "earlier=1",
        "title=Zone Boiler Demand for Versatile Thermostat v0.2.7",
        "prerelease=false",
    ]
    notes = (tmp_path / "notes.md").read_text(encoding="utf-8")
    assert notes == release.prepare("v0.2.7", _published(*_REGULAR), repo).notes
    entries = _zip_entries(tmp_path / "p.zip")
    assert json.loads(entries["manifest.json"])["version"] == "0.2.7"
    assert sorted(entries) == sorted(_COMPONENT_FILES)
    assert "::error::" not in capsys.readouterr().out
    assert _git(repo, "status", "--porcelain") == ""


@needs_git
def test_main_prints_the_outputs_without_an_output_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    release = _release_script()
    repo = _make_repo(tmp_path, tag="v0.2.7-rc.1")
    published = _published_file(tmp_path, "v0.2.6 false\nv0.2.5 false\nv0.2.7-beta.1 true\n")
    assert release.main(_argv(tmp_path, "v0.2.7-rc.1", published), root=repo) == 0
    assert (
        capsys.readouterr().out
        == "title=Zone Boiler Demand for Versatile Thermostat v0.2.7-rc.1\nprerelease=true\n"
    )
    assert (tmp_path / "notes.md").read_text(encoding="utf-8").startswith("A pre-release")
    version = json.loads(_zip_entries(tmp_path / "p.zip")["manifest.json"])["version"]
    assert version == "0.2.7-rc.1"


@needs_git
def test_main_builds_a_release_from_a_commit_with_no_tag(tmp_path: Path) -> None:
    """``--ref``: the release shown to the owner before the tag is pushed, from main's commit."""
    release = _release_script()
    repo = _make_repo(tmp_path, tag=None)
    sha = _git(repo, "rev-parse", "HEAD")
    published = _published_file(tmp_path, _PUBLISHED_TEXT)
    assert release.main(_argv(tmp_path, "v0.2.7", published, "--ref", sha), root=repo) == 0
    assert json.loads(_zip_entries(tmp_path / "p.zip")["manifest.json"])["version"] == "0.2.7"
    assert _INSTALLATION_FLAT in (tmp_path / "notes.md").read_text(encoding="utf-8")


@needs_git
def test_a_zip_that_fails_its_check_is_deleted_and_nothing_is_drafted(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Negative: ``main`` checks the zip it wrote against the tree; a mismatch leaves no zip, no
    notes and no outputs, and the run stops with an error."""
    release = _release_script()
    repo = _make_repo(tmp_path)
    real = release.package

    def tampered(root: Path, ref: str, target: Path, version: str) -> list[str]:
        names: list[str] = real(root, ref, target, version)
        with zipfile.ZipFile(target, "a") as archive:
            archive.writestr("extra.py", "EXTRA = 1\n")
        return names

    monkeypatch.setattr(release, "package", tampered)
    published = _published_file(tmp_path, _PUBLISHED_TEXT)
    argv = _argv(tmp_path, "v0.2.7", published, "--output", str(tmp_path / "outputs"))
    assert release.main(argv, root=repo) == 1
    out = capsys.readouterr().out
    assert "::error::" in out
    assert "extra.py" in out
    assert not (tmp_path / "p.zip").exists()
    assert not (tmp_path / "notes.md").exists()
    assert not (tmp_path / "outputs").exists()


@needs_git
@pytest.mark.parametrize(
    "name",
    [
        "older than the newest published",
        "no --published",
        "nothing published, yet releases filed",
        "published: a flag that is no bool",
        "manifest missing",
        "manifest version a number",
        "the tag missing locally",
    ],
)
def test_a_refusal_removes_the_notes_and_the_zip_an_earlier_run_left(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], name: str
) -> None:
    """Negative: a refused run leaves nothing at the paths it was given, not even what an earlier
    run wrote there — the step that drafts must never find notes or a zip of another tag."""
    release = _release_script()
    case = _REFUSALS[name]
    repo = _repo_for(tmp_path, case)
    (tmp_path / "notes.md").write_text("notes of an earlier run\n", encoding="utf-8")
    (tmp_path / "p.zip").write_bytes(b"a zip of an earlier run")
    argv = _argv(tmp_path, case["tag"], _published_file(tmp_path, case["published"]))
    assert release.main(argv, root=repo) == 1
    assert "::error::" in capsys.readouterr().out
    assert not (tmp_path / "notes.md").exists()
    assert not (tmp_path / "p.zip").exists()


@needs_git
@pytest.mark.parametrize(
    ("unreleased", "absent"),
    [
        (f"### Changed\n\n### Fixed\n\n{_FIX}\n", "### Changed"),
        (f"### Changed\n\n\n### Added\n\n### Fixed\n\n{_FIX}\n", "### Added"),
        (f"### Fixed\n\n{_FIX}\n\n### Added\n", "### Added"),
    ],
    ids=["empty first", "two empty before", "empty last"],
)
def test_a_heading_with_no_item_is_left_out_of_the_notes(
    tmp_path: Path, unreleased: str, absent: str
) -> None:
    release = _release_script()
    repo = _make_repo(tmp_path, changelog=_changelog(unreleased))
    notes = release.prepare("v0.2.7", _published(*_REGULAR), repo).notes
    assert absent not in notes
    assert "### Fixed" in notes
    assert _FIX in notes
    assert notes.startswith("### Fixed\n\n" + _FIX)


@needs_git
def test_a_package_path_that_is_a_folder_stops_the_run_with_an_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Negative: ``--package`` naming a folder — return 1 and ``::error::``, no traceback, no
    notes (the zip cannot be written, so nothing may be drafted)."""
    release = _release_script()
    repo = _make_repo(tmp_path)
    (tmp_path / "p.zip").mkdir()
    published = _published_file(tmp_path, _PUBLISHED_TEXT)
    assert release.main(_argv(tmp_path, "v0.2.7", published), root=repo) == 1
    out = capsys.readouterr().out
    assert "::error::" in out
    assert "Traceback" not in out
    assert not (tmp_path / "notes.md").exists()


def _patched(path: Path, mutate: Any) -> None:
    data = bytearray(path.read_bytes())
    mutate(data)
    path.write_bytes(bytes(data))


def _unsupported_method(data: bytearray) -> None:
    """Set every member's compression method to an id no reader knows, in both headers."""
    for signature, offset in ((b"PK\x03\x04", 8), (b"PK\x01\x02", 10)):
        at = data.find(signature)
        while at != -1:
            data[at + offset : at + offset + 2] = b"\x63\x00"
            at = data.find(signature, at + 4)


def _corrupt_deflate(data: bytearray) -> None:
    """Spoil the first compressed byte of the first member: an invalid deflate block."""
    name_length = int.from_bytes(data[26:28], "little")
    extra_length = int.from_bytes(data[28:30], "little")
    start = 30 + name_length + extra_length
    data[start : start + 4] = b"\xff\xff\xff\xff"


def _flip_a_stored_byte(data: bytearray) -> None:
    """Change a stored member's text, its checksum left as it was."""
    at = data.find(b"VALUE = 1")
    data[at : at + 9] = b"VALUE = 2"


@needs_git
@pytest.mark.parametrize("damage", ["method", "deflate", "crc"])
def test_a_zip_whose_member_cannot_be_read_back_is_refused(tmp_path: Path, damage: str) -> None:
    """Negative: a member with an unknown compression method, an invalid deflate stream or a bad
    checksum is a ``ReleaseError`` — never a raw exception out of the zip library."""
    release = _release_script()
    repo = _make_repo(tmp_path)
    bad = tmp_path / "bad.zip"
    if damage == "crc":
        with zipfile.ZipFile(bad, "w", zipfile.ZIP_STORED) as archive:
            for name, data in _zip_entries_of_tree(release, repo, tmp_path).items():
                archive.writestr(name, data)
        _patched(bad, _flip_a_stored_byte)
    else:
        release.package(repo, "v0.2.7", bad, "0.2.7")
        _patched(bad, _unsupported_method if damage == "method" else _corrupt_deflate)
    with pytest.raises(release.ReleaseError, match="the zip cannot be read"):
        release.verify_package(repo, "v0.2.7", bad, "0.2.7")


def _zip_entries_of_tree(release: Any, repo: Path, tmp_path: Path) -> dict[str, bytes]:
    release.package(repo, "v0.2.7", tmp_path / "good.zip", "0.2.7")
    return _zip_entries(tmp_path / "good.zip")


# --- the bookkeeping: ``--file <tag> --date <date>`` ----------------------------------------

_INSTALL_ITEM = (
    "- **Installation**: Home Assistant now installs the zip.\n  Before, the tag's files."
)
_PAGES_ITEM = "- **Pages**: a second item right below the first."
_FIX_ITEM = "- **Fix**: a fix at the tag."
_LATE_ITEM = "- **Late**: added after the tag.\n  With a wrapped line."
_DIAG_ITEM = "- **Attribute**: a new one, added after the tag."
_AT_TAG = f"### Changed\n\n{_INSTALL_ITEM}\n{_PAGES_ITEM}\n\n### Fixed\n\n{_FIX_ITEM}\n"
_NOW = f"{_AT_TAG}{_LATE_ITEM}\n\n### Diagnostics\n\n{_DIAG_ITEM}\n"


def _parse_changelog(text: str) -> dict[str, dict[str, list[str]]]:
    """Section heading → ``###`` heading → items (an item: its lines, joined with newlines)."""
    sections: dict[str, dict[str, list[str]]] = {}
    headings: dict[str, list[str]] = {}
    items: list[str] = []
    for line in text.splitlines():
        if line.startswith("## "):
            headings = sections.setdefault(line, {})
        elif line.startswith("### "):
            items = headings.setdefault(line, [])
        elif line.startswith("- "):
            items.append(line)
        elif line.startswith("  ") and items:
            items[-1] += "\n" + line
    return sections


def _file_repo(
    tmp_path: Path,
    *,
    at_tag: str = _AT_TAG,
    now: str = _NOW,
    filed: str = _FILED,
    now_filed: str | None = None,
    tag: str | None = "v0.2.7",
) -> Path:
    """A repository whose tag holds ``at_tag`` under ``[Unreleased]``; the changelog in the
    working folder (not committed) holds ``now``."""
    repo = _make_repo(tmp_path, changelog=_changelog(at_tag, filed), tag=tag)
    (repo / "CHANGELOG.md").write_text(
        _changelog(now, filed if now_filed is None else now_filed), encoding="utf-8"
    )
    return repo


@needs_git
def test_filing_moves_each_item_held_at_the_tag_and_keeps_the_later_ones(tmp_path: Path) -> None:
    """The items ``[Unreleased]`` held at the tag go, one by one, under the same headings
    in ``## [<version>] — <date>`` right after it; a heading left empty goes; an item added since
    stays under its heading; the sections below and the text above are untouched."""
    release = _release_script()
    repo = _file_repo(tmp_path)
    before = (repo / "CHANGELOG.md").read_text(encoding="utf-8")
    release.file_release(repo, "v0.2.7", "2026-12-17")
    text = (repo / "CHANGELOG.md").read_text(encoding="utf-8")
    sections = _parse_changelog(text)
    assert list(sections) == [
        "## [Unreleased]",
        "## [0.2.7] — 2026-12-17",
        "## [0.2.6] — 2026-12-16",
        "## [0.2.5] — 2026-12-16",
    ]
    assert list(sections["## [Unreleased]"]) == ["### Fixed", "### Diagnostics"]
    assert sections["## [Unreleased]"]["### Fixed"] == [_LATE_ITEM]
    assert sections["## [Unreleased]"]["### Diagnostics"] == [_DIAG_ITEM]
    assert "### Changed" not in sections["## [Unreleased]"]
    filed = sections["## [0.2.7] — 2026-12-17"]
    assert list(filed) == ["### Changed", "### Fixed"]
    assert filed["### Changed"] == [_INSTALL_ITEM, _PAGES_ITEM]
    assert filed["### Fixed"] == [_FIX_ITEM]
    assert text.startswith("# Changelog\n\nIntro.\n\n## [Unreleased]\n")
    assert text.endswith(_FILED)  # the sections below are untouched
    assert before.endswith(_FILED)
    assert "\n\n\n" not in text
    assert text.endswith("\n")
    # the next release passes the changelog's guards: [0.2.7] is filed, [Unreleased] holds the rest
    published = _published(("v0.2.7", False), *_REGULAR)
    assert "Late" in release.check_changelog(text, "v0.2.8", published)


@needs_git
def test_filing_everything_leaves_unreleased_empty(tmp_path: Path) -> None:
    """Nothing added since the tag: ``[Unreleased]`` is left with no heading at all, the new
    section follows it after one blank line."""
    release = _release_script()
    repo = _file_repo(tmp_path, now=_AT_TAG)
    release.file_release(repo, "v0.2.7", "2026-12-17")
    text = (repo / "CHANGELOG.md").read_text(encoding="utf-8")
    assert text.startswith(
        "# Changelog\n\nIntro.\n\n## [Unreleased]\n\n## [0.2.7] — 2026-12-17\n\n### Changed\n\n"
    )
    sections = _parse_changelog(text)
    assert sections["## [Unreleased]"] == {}
    assert sections["## [0.2.7] — 2026-12-17"] == {
        "### Changed": [_INSTALL_ITEM, _PAGES_ITEM],
        "### Fixed": [_FIX_ITEM],
    }
    assert text.endswith(_FILED)
    assert "\n\n\n" not in text


@needs_git
def test_main_files_a_release(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    release = _release_script()
    repo = _file_repo(tmp_path)
    assert release.main(["--file", "v0.2.7", "--date", "2026-12-17"], root=repo) == 0
    assert "::error::" not in capsys.readouterr().out
    sections = _parse_changelog((repo / "CHANGELOG.md").read_text(encoding="utf-8"))
    assert "## [0.2.7] — 2026-12-17" in sections
    assert sections["## [Unreleased]"]["### Fixed"] == [_LATE_ITEM]


_FILE_REFUSALS: dict[str, dict[str, Any]] = {
    "an item at the tag gone now": {"now": _NOW.replace(f"{_PAGES_ITEM}\n", "")},
    "an item at the tag worded another way now": {
        "now": _NOW.replace("a second item", "another item")
    },
    "an item at the tag wrapped another way now": {
        "now": _NOW.replace(
            "Home Assistant now installs the zip.\n  Before,",
            "Home Assistant now installs the zip. Before,",
        )
    },
    "all the items filed by hand": {"now": ""},
    "the section already there": {
        "now_filed": f"## [0.2.7] — 2026-12-10\n\n### Fixed\n\n- Hand-filed.\n\n{_FILED}"
    },
    "a beta tag": {"tag": "v0.2.7-beta.1"},
    "a release candidate tag": {"tag": "v0.2.7-rc.2"},
    "the tag missing locally": {"repo_tag": "v0.2.7", "tag": "v0.2.9"},
    "nothing in the tag's unreleased": {"at_tag": ""},
    "only headings in the tag's unreleased": {"at_tag": "### Changed\n\n### Fixed\n"},
    "a tag that is no version": {"repo_tag": None, "tag": "0.2.7"},
    "a tag with a leading zero": {"repo_tag": None, "tag": "v0.02.7"},
    "no date": {"date": ""},
    "a month that is none": {"date": "2026-13-01"},
    "a day that is none": {"date": "2026-02-30"},
    "day first": {"date": "17.12.2026"},
    "slashes": {"date": "2026/12/17"},
    "words": {"date": "tomorrow"},
}


def _file_case(tmp_path: Path, case: dict[str, Any]) -> tuple[Path, str, str]:
    kwargs = {k: v for k, v in case.items() if k in {"at_tag", "now", "now_filed"}}
    tag = case.get("tag", "v0.2.7")
    kwargs["tag"] = case.get("repo_tag", tag)
    return _file_repo(tmp_path, **kwargs), tag, case.get("date", "2026-12-17")


@needs_git
@pytest.mark.parametrize("case", list(_FILE_REFUSALS.values()), ids=list(_FILE_REFUSALS))
def test_a_release_that_cannot_be_filed_changes_nothing(
    tmp_path: Path, case: dict[str, Any]
) -> None:
    """Negative: an item at the tag missing from the current ``[Unreleased]`` (it was filed or
    reworded by hand), the section already there, a beta or a release candidate (they are not
    filed), a tag missing here, nothing to file, a date that is none — the error says why
    and the changelog is as it was, byte for byte, with no file left beside it."""
    release = _release_script()
    repo, tag, date = _file_case(tmp_path, case)
    before = (repo / "CHANGELOG.md").read_bytes()
    state = _git(repo, "status", "--porcelain")
    with pytest.raises(release.ReleaseError) as caught:
        release.file_release(repo, tag, date)
    assert str(caught.value)
    assert (repo / "CHANGELOG.md").read_bytes() == before
    assert _git(repo, "status", "--porcelain") == state


@needs_git
@pytest.mark.parametrize("case", list(_FILE_REFUSALS.values()), ids=list(_FILE_REFUSALS))
def test_filing_refused_stops_main_with_an_error_and_the_changelog_unchanged(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], case: dict[str, Any]
) -> None:
    release = _release_script()
    repo, tag, date = _file_case(tmp_path, case)
    before = (repo / "CHANGELOG.md").read_bytes()
    assert release.main(["--file", tag, "--date", date], root=repo) == 1
    assert "::error::" in capsys.readouterr().out
    assert (repo / "CHANGELOG.md").read_bytes() == before


@needs_git
def test_filing_without_a_date_argument_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Negative: ``--file <tag>`` alone — the script refuses (1, or the argument parser's 2),
    and nothing is filed under a date it had to guess."""
    release = _release_script()
    repo = _file_repo(tmp_path)
    before = (repo / "CHANGELOG.md").read_bytes()
    try:
        code = release.main(["--file", "v0.2.7"], root=repo)
    except SystemExit as stop:
        code = stop.code
    assert code in (1, 2)
    capsys.readouterr()
    assert (repo / "CHANGELOG.md").read_bytes() == before


def test_release_notes_join_the_changelogs_wrapped_lines() -> None:
    """GitHub shows every line break of a release's notes, so the lines the changelog wraps at
    100 characters are joined; headings, list items, tables and code keep their own lines (the
    user, 2026-11-29)."""
    release = _release_script()
    text = "\n".join(
        [
            "A first paragraph",
            "wrapped here.",
            "",
            "**Monitor**",
            "",
            "- An item",
            "  wrapped, with a 2026.",
            "  - a nested item",
            "1. A numbered one",
            "   wrapped.",
            "### A heading",
            "| a | b |",
            "|---|---|",
            "```",
            "code line one",
            "code line two",
            "```",
            "After the code",
            "joined.",
        ]
    )
    assert release.unwrap(text).splitlines() == [
        "A first paragraph wrapped here.",
        "",
        "**Monitor**",
        "",
        "- An item wrapped, with a 2026.",
        "  - a nested item",
        "1. A numbered one wrapped.",
        "### A heading",
        "| a | b |",
        "|---|---|",
        "```",
        "code line one",
        "code line two",
        "```",
        "After the code joined.",
    ]


def test_the_changelog_is_ready_for_the_next_release() -> None:
    """The repository's own changelog: ``[Unreleased]`` is its first section and every section
    heading appears once; where ``[Unreleased]`` holds items, they unwrap with no line left over
    and the changelog's guards pass for the next tag. While no regular release is filed (the
    first release is still to come) the next tag is ``v0.1.0`` and nothing is published; after
    that it is the next patch tag after the newest section, that section's tag given as the
    newest published release. Right after a release's bookkeeping ``[Unreleased]`` is empty, and
    this never fails for that."""
    release = _release_script()
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    lines = text.splitlines()
    headings = [line for line in lines if line.startswith("## [")]
    assert headings[0].startswith("## [Unreleased]")
    names = [heading.split("]")[0] for heading in headings]
    assert len(names) == len(set(names)), "a section heading appears twice"
    start = lines.index(headings[0])
    end = lines.index(headings[1]) if len(headings) > 1 else len(lines)
    body = "\n".join(lines[start + 1 : end]).strip()
    held = [line for line in body.splitlines() if line.strip() and not line.startswith("###")]
    if not held:
        return
    notes = release.unwrap(body)
    # No continuation line left: an indented line is a nested list item, never a wrapped one.
    left = [
        x for x in notes.splitlines() if x.startswith(" ") and not release.BLOCK.match(x.strip())
    ]
    assert left == []
    regular = [h for h in headings[1:] if re.fullmatch(r"## \[\d+\.\d+\.\d+\].*", h)]
    if not regular:
        # Nothing filed yet: the first release. Its list of published releases is empty.
        assert release.check_changelog(text, "v0.1.0", []) == body
        return
    newest = re.fullmatch(r"## \[(\d+)\.(\d+)\.(\d+)\].*", headings[1])
    assert newest is not None, f"the newest section is no release: {headings[1]}"
    major, minor, patch = (int(part) for part in newest.groups())
    published = _published((f"v{major}.{minor}.{patch}", False))
    assert release.check_changelog(text, f"v{major}.{minor}.{patch + 1}", published) == body


def test_the_release_workflow_drafts_from_a_tag_on_main() -> None:
    """The release workflow runs only on a pushed version tag, writes only with its own job's
    token, refuses a tag that is not on main, reads the published releases, checks the tag
    against them with scripts/release.py and makes a draft — the owner publishes; a release
    already made with GitHub's form gets the zip only (the zip carries the tag's version)."""
    workflow = _workflow("release.yml")
    triggers = workflow[True]  # YAML 1.1 reads the key ``on`` as true
    assert list(triggers) == ["push"]
    assert triggers["push"] == {
        "tags": [
            "v[0-9]+.[0-9]+.[0-9]+",
            "v[0-9]+.[0-9]+.[0-9]+-beta.[0-9]+",
            "v[0-9]+.[0-9]+.[0-9]+-rc.[0-9]+",
        ]
    }
    assert workflow["permissions"] == {}
    (job,) = workflow["jobs"].values()
    assert job["permissions"] == {"contents": "write"}
    runs = "\n".join(step.get("run", "") for step in job["steps"])
    assert 'git merge-base --is-ancestor "$GITHUB_SHA" origin/main' in runs
    assert job["steps"][0]["with"]["fetch-depth"] == 0
    assert "python3 scripts/release.py" in runs
    assert "flags=(--draft --verify-tag)" in runs
    assert "flags+=(--prerelease)" in runs
    assert "gh release upload" in runs
    assert "gh release edit" not in runs
    assert "--draft=false" not in runs
    assert _release_script().PACKAGE in runs  # the zip the draft carries is the one built
    # The published releases are read first, drafts left out, into the file the check reads; a
    # failed read stops the run (a plain redirect under the default ``bash -e``: no pipe, no
    # ``|| true``, no ``continue-on-error``), so nothing is checked against an empty list.
    steps = job["steps"]
    names = [step.get("name") for step in steps]
    read = steps[names.index("The published releases")]
    check = next(s for s in steps if "scripts/release.py" in s.get("run", ""))
    assert steps.index(read) < steps.index(check)
    assert steps.index(read) > next(
        i for i, s in enumerate(steps) if "is-ancestor" in s.get("run", "")
    )
    assert read["env"]["GH_TOKEN"] == "${{ github.token }}"
    command = " ".join(read["run"].split())
    assert 'gh api "repos/$GITHUB_REPOSITORY/releases" --paginate' in command
    assert "select(.draft | not)" in command
    assert '> "$RUNNER_TEMP/published.txt"' in command
    assert not command.rstrip().endswith("|")
    assert "||" not in command  # the jq filter's own pipes are single
    assert "set +e" not in command
    for step in (read, check):
        assert "shell" not in step
        assert "continue-on-error" not in step
    assert '--published "$RUNNER_TEMP/published.txt"' in check["run"]
    # The draft step: where the release exists, a published one that lists the zip is left as it
    # is (``--clobber`` deletes the old file before it uploads, and a failed upload would leave
    # the release every update installs with none); otherwise the zip is uploaded; a new release
    # is a draft, a pre-release where the check says so.
    draft = next(s for s in steps if "gh release create" in s.get("run", ""))["run"]
    order = [
        draft.index('gh release view "$GITHUB_REF_NAME"'),
        draft.index("--json isDraft"),
        draft.index("--json assets"),
        draft.index(_release_script().PACKAGE, draft.index("--json assets")),
        draft.index("exit 0"),
        draft.index("gh release upload"),
        draft.index("--clobber", draft.index("gh release upload")),  # not the comment's
        draft.index("flags=(--draft --verify-tag)"),
        draft.index("gh release create"),
    ]
    assert order == sorted(order), "the draft step's checks are out of order"
    assert draft.count("gh release upload") == 1
    upload = draft[draft.index("gh release upload") :].splitlines()[0]
    assert "--clobber" in upload
    assert "flags+=(--prerelease)" in draft
    assert "--verify-tag" in draft
    # The runner's own Python runs the script: 3.12 on ubuntu-latest.
    script = (ROOT / "scripts/release.py").read_text(encoding="utf-8")
    ast.parse(script, feature_version=(3, 12))


def _png_size(path: Path) -> tuple[int, int]:
    data = path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n", path
    return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")


def test_the_brand_images_meet_home_assistants_sizes() -> None:
    """The icon square at 256 and 512 pixels; the logo's shortest side 128-256 pixels, its
    @2x 256-512 (Home Assistant's brand rules)."""
    brand = ROOT / "custom_components/vtherm_zone_boiler_demand/brand"
    assert _png_size(brand / "icon.png") == (256, 256)
    assert _png_size(brand / "icon@2x.png") == (512, 512)
    assert 128 <= min(_png_size(brand / "logo.png")) <= 256
    assert 256 <= min(_png_size(brand / "logo@2x.png")) <= 512


# --- translations -------------------------------------------------------------------------

# Keys hassfest checks as translation keys: lower case letters and digits, joined by single
# hyphens or underscores; slugs (entity domains, exception keys) take underscores only.
TRANSLATION_KEY = re.compile(r"[a-z0-9]+(?:[-_][a-z0-9]+)*")
SLUG = re.compile(r"[a-z0-9]+(?:_[a-z0-9]+)*")
REFERENCE = re.compile(r"\[%key:[^%\]]+%\]")
URL = re.compile(r"\b[a-z][a-z0-9+.-]*://|\bwww\.", re.IGNORECASE)

TOP_KEYS = {
    "title", "config", "options", "selector", "device", "entity", "exceptions", "issues",
    "services",  # an action for automations
}  # fmt: skip
FLOW_KEYS = {"step", "error", "abort", "progress", "create_entry"}
STEP_KEYS = {
    "title",
    "description",
    "data",
    "data_description",
    "menu_options",
    "menu_option_descriptions",
    "submit",
    "sections",
}
SELECTOR_KEYS = {"choices", "options", "unit_of_measurement", "fields"}
ENTITY_KEYS = {"name", "state", "state_attributes", "unit_of_measurement"}
ATTRIBUTE_KEYS = {"name", "state"}


class _Checker:
    """Collects every break of hassfest's translation rules, with where it is."""

    def __init__(self) -> None:
        self.problems: list[str] = []

    def keys(self, where: str, mapping: object, allowed: set[str]) -> dict[str, Any]:
        if not isinstance(mapping, dict):
            self.problems.append(f"{where}: not an object")
            return {}
        if extra := sorted(set(mapping) - allowed):
            self.problems.append(f"{where}: unknown keys {extra}")
        return mapping

    def key(self, where: str, key: str, form: re.Pattern[str] = TRANSLATION_KEY) -> None:
        if not form.fullmatch(key):
            self.problems.append(f"{where}: key {key!r} is not in translation-key form")

    def text(self, where: str, value: object, placeholders: bool = True) -> None:
        if not isinstance(value, str) or not value:
            self.problems.append(f"{where}: not a text")
            return
        try:
            cv.string_with_no_html(value)
        except vol.Invalid:
            self.problems.append(f"{where}: reads as HTML")
        if value != value.strip():
            self.problems.append(f"{where}: leading or trailing space")
        if re.search(r"'\{\w+\}'", value):
            self.problems.append(f"{where}: a placeholder in single quotes")
        try:
            fields = [field for _, field, _, _ in string.Formatter().parse(value) if field]
        except ValueError:
            self.problems.append(f"{where}: an unmatched brace")
            fields = []
        if fields and not placeholders:
            self.problems.append(f"{where}: placeholders are not allowed here")
        for field in fields:
            if not field.isidentifier():
                self.problems.append(f"{where}: placeholder {field!r} is not an identifier")
        if "[%" in value or "%]" in value:
            # Home Assistant resolves ``[%key:…%]`` references only in a core
            # integration's strings.json, when it builds its translations; a custom
            # integration's translation files are read as they are, so any reference — even a
            # whole value — would reach the user as its raw text.
            kind = "a whole-value reference" if REFERENCE.fullmatch(value) else "a reference"
            self.problems.append(f"{where}: {kind}, which Home Assistant leaves unresolved here")
        if URL.search(value):
            self.problems.append(f"{where}: a URL (use a placeholder)")

    def texts(self, where: str, mapping: object, placeholders: bool = True) -> None:
        if not isinstance(mapping, dict):
            self.problems.append(f"{where}: not an object")
            return
        for key, value in mapping.items():
            self.text(f"{where}.{key}", value, placeholders)

    def flow(self, where: str, flow: object) -> None:
        flow = self.keys(where, flow, FLOW_KEYS)
        steps = flow.get("step")
        if not isinstance(steps, dict):
            self.problems.append(f"{where}.step: not an object")
            steps = {}
        for step_id, step in steps.items():
            at = f"{where}.step.{step_id}"
            step = self.keys(at, step, STEP_KEYS)
            for key in ("title", "description", "submit"):
                if key in step:
                    self.text(f"{at}.{key}", step[key])
            for key in ("data", "data_description", "menu_options", "menu_option_descriptions"):
                if key in step:
                    self.texts(f"{at}.{key}", step[key])
        for key in FLOW_KEYS - {"step"}:
            if key in flow:
                self.texts(f"{where}.{key}", flow[key])

    def strings(self, strings: object) -> list[str]:
        strings = self.keys("", strings, TOP_KEYS)
        for flow in ("config", "options"):
            if flow in strings:
                self.flow(flow, strings[flow])
        for name, selector in strings.get("selector", {}).items():
            self.key("selector", name, SLUG)
            selector = self.keys(f"selector.{name}", selector, SELECTOR_KEYS)
            for part in ("choices", "options", "unit_of_measurement"):
                for key, value in selector.get(part, {}).items():
                    self.key(f"selector.{name}.{part}", key)
                    self.text(f"selector.{name}.{part}.{key}", value)
        for domain, entities in strings.get("entity", {}).items():
            self.key("entity", domain, SLUG)
            for key, entity in entities.items():
                at = f"entity.{domain}.{key}"
                self.key(f"entity.{domain}", key)
                entity = self.keys(at, entity, ENTITY_KEYS)
                if "name" in entity:
                    self.text(f"{at}.name", entity["name"])
                if "unit_of_measurement" in entity:
                    self.text(f"{at}.unit_of_measurement", entity["unit_of_measurement"], False)
                for state, value in entity.get("state", {}).items():
                    self.key(f"{at}.state", state)
                    self.text(f"{at}.state.{state}", value, placeholders=False)
                for attribute, texts in entity.get("state_attributes", {}).items():
                    where = f"{at}.state_attributes.{attribute}"
                    self.key(f"{at}.state_attributes", attribute)
                    texts = self.keys(where, texts, ATTRIBUTE_KEYS)
                    if "name" in texts:
                        self.text(f"{where}.name", texts["name"], placeholders=False)
                    for state, value in texts.get("state", {}).items():
                        self.key(f"{where}.state", state)
                        self.text(f"{where}.state.{state}", value, placeholders=False)
        for key, device in strings.get("device", {}).items():
            # hassfest: a device's translated name only (verified 2026-10-06).
            self.key("device", key)
            device = self.keys(f"device.{key}", device, {"name"})
            if "name" in device:
                self.text(f"device.{key}.name", device["name"], placeholders=False)
        for key, action in strings.get("services", {}).items():
            # hassfest: an action's name and description, and each field's.
            self.key("services", key, SLUG)
            action = self.keys(f"services.{key}", action, {"name", "description", "fields"})
            for part in ("name", "description"):
                if part in action:
                    self.text(f"services.{key}.{part}", action[part], placeholders=False)
            for field, texts in action.get("fields", {}).items():
                where = f"services.{key}.fields.{field}"
                self.key(f"services.{key}.fields", field, SLUG)
                texts = self.keys(where, texts, {"name", "description", "example"})
                for part in ("name", "description"):
                    if part in texts:
                        self.text(f"{where}.{part}", texts[part], placeholders=False)
        for key, exception in strings.get("exceptions", {}).items():
            self.key("exceptions", key, SLUG)
            exception = self.keys(f"exceptions.{key}", exception, {"message"})
            if "message" in exception:
                self.text(f"exceptions.{key}.message", exception["message"])
        for key, issue in strings.get("issues", {}).items():
            where = f"issues.{key}"
            issue = self.keys(where, issue, {"title", "description", "fix_flow"})
            self.text(f"{where}.title", issue.get("title"))
            if ("description" in issue) == ("fix_flow" in issue):
                self.problems.append(f"{where}: a description or a fix flow, one of the two")
            if "description" in issue:
                self.text(f"{where}.description", issue["description"])
            if "fix_flow" in issue:
                self.flow(f"{where}.fix_flow", issue["fix_flow"])
        return self.problems


@pytest.mark.parametrize("path", TRANSLATIONS, ids=lambda path: path.name)
def test_translations_follow_hassfest_rules(path: Path) -> None:
    """P18, P98: no HTML (``<prefix>`` reads as a tag), no URLs, no stray spaces or braces,
    placeholders only where Home Assistant fills them, keys in translation-key form."""
    assert _Checker().strings(_load(path)) == []


def test_the_checker_catches_what_hassfest_rejects() -> None:
    """The rules above are not vacuous: each break is reported."""
    broken = {
        "config": {
            "step": {
                "user": {
                    "title": "Topic <prefix>/set",
                    "description": " Leading space",
                    "data": {"a": "See https://example.org", "b": "Quoted '{name}'"},
                    "data_descriptions": {},
                }
            }
        },
        "entity": {
            "sensor": {
                "Bad-Key": {"name": "x", "state": {"on": "On {value}"}},
            }
        },
        "exceptions": {"e": {"message": "Unmatched { brace"}},
        "issues": {
            "i": {"title": "Mixed [%key:common::x%] text", "description": "ok"},
            "j": {"title": "[%key:common::state::on%]", "description": "ok"},
        },
    }
    problems = "\n".join(_Checker().strings(broken))
    for expected in (
        "user.title: reads as HTML",
        "user.description: leading or trailing space",
        "data.a: a URL",
        "data.b: a placeholder in single quotes",
        "unknown keys ['data_descriptions']",
        "key 'Bad-Key' is not in translation-key form",
        "state.on: placeholders are not allowed here",
        "message: an unmatched brace",
        "i.title: a reference, which Home Assistant leaves unresolved here",
        "j.title: a whole-value reference, which Home Assistant leaves unresolved here",
    ):
        assert expected in problems, expected


# --- icons --------------------------------------------------------------------------------


def test_icons_follow_hassfest_rules() -> None:
    """Material Design icons only; a state icon differs from the default it replaces."""
    icons = _load(COMPONENT / "icons.json")
    checker = _Checker()
    checker.keys("", icons, {"entity"})

    def icon(where: str, value: object) -> None:
        if not isinstance(value, str) or not value.startswith("mdi:"):
            checker.problems.append(f"{where}: not a Material Design icon")

    for domain, entities in icons.get("entity", {}).items():
        checker.key("entity", domain, SLUG)
        for key, entry in entities.items():
            at = f"entity.{domain}.{key}"
            checker.key(f"entity.{domain}", key)
            entry = checker.keys(at, entry, {"default", "state"})
            icon(f"{at}.default", entry.get("default"))
            for state, value in entry.get("state", {}).items():
                checker.key(f"{at}.state", state)
                icon(f"{at}.state.{state}", value)
                if value == entry.get("default"):
                    checker.problems.append(f"{at}.state.{state}: the same as the default")
    assert checker.problems == []


def test_ci_builds_the_dashboards_tiles_as_committed() -> None:
    """CI installs the packages from the lock file, runs the tiles' tests, builds them — their types
    checked first — and fails where the module committed beside the plugin differs from what the
    source builds; with the Node.js version ``scripts/bootstrap_node.sh`` puts on the developer's
    machine."""
    workflow = _workflow("tests.yml")
    ids = _ids()
    page = workflow["jobs"][ids["page"]]
    assert _needs(page) == [ids["select"]]
    assert page["if"] == f"needs.{ids['select']}.outputs.run == 'true'"
    assert page["defaults"]["run"]["working-directory"] == "frontend"
    setup = next(s for s in page["steps"] if s.get("uses", "").startswith("actions/setup-node@"))
    script = (ROOT / "scripts" / "bootstrap_node.sh").read_text(encoding="utf-8")
    pinned = re.search(r'^VERSION="v([0-9.]+)"', script, re.MULTILINE)
    assert pinned is not None
    assert str(setup["with"]["node-version"]) == pinned.group(1)
    runs = [s.get("run", "") for s in page["steps"]]
    commands = [run for run in runs if run in ("npm ci", "npm test", "npm run build")]
    assert commands == ["npm ci", "npm test", "npm run build"]
    check = next(i for i, run in enumerate(runs) if "git status --porcelain" in run)
    assert (
        "git status --porcelain -- ../custom_components/vtherm_zone_boiler_demand/frontend"
        in runs[check]
    )
    assert check > runs.index("npm run build")
    package = json.loads((ROOT / "frontend" / "package.json").read_text(encoding="utf-8"))
    assert package["scripts"]["build"] == "tsc --noEmit && node scripts/build.mjs"


# --- the wiring of tests.yml ---------------------------------------------------------------------
#
# Written from the plan's §5.4 (the checks' names) and ``CONTRIBUTING.md``, "Checks", not from the
# workflow: the jobs
# are found by their names (the plan fixes those), the steps by what they run. CI's equivalent of
# control's outcome, asserted by the negative tests: doubt never makes less run, and a required
# check never passes for a job that did not pass. Steps that call the selection's script are
# executed as GitHub runs them (``bash -e``) in a folder of their own, under stand-ins for every
# tool but bash, python and coreutils; nothing here touches the network. All names, ids, versions
# and digests are invented.

DASH = "–"  # the en dash (U+2013) the rulesets' contexts carry
FULL_SET = f"Tests {DASH} full set"
# The two per-version jobs' names: no ruleset requires them (``Tests – full set`` is the one
# required check), so they can be renamed or reshaped without blocking a merge.
VERSION_LABELS = (
    f"Parts and floors {DASH} supported Home Assistant version",
    f"Parts and floors {DASH} oldest supported Home Assistant version",
)
# The names the plugin's own earlier set-up gave them, when the rulesets required them
# (``Tests – supported …``): required by no ruleset now, and in no workflow.
OLD_VERSION_LABELS = (
    f"Tests {DASH} supported Home Assistant version",
    f"Tests {DASH} oldest supported Home Assistant version",
)
GITHUB_ACTIONS_APP = 15368
CI_GROUPS = ("ha", "ha-minimum")
# ``CI_PARTS`` (the core tests and four parts of the others, tied to the script's PARTS) is
# defined above, with the one statement of the number.
CI_DEALT = CI_PARTS[1:]
CI_BEYOND = str(len(CI_DEALT) + 1)
CI_COLLECTED = 61  # the tests every part collected before they were dealt (invented)
STARTED = "2026-12-20T12:00:00Z"
CI_TREE = "0123456789abcdef0123456789abcdef01234567"
CI_COMMIT = "89abcdef0123456789abcdef0123456789abcdef"
CI_LISTS = {
    "ha": ["alpha==1.0", "beta==2.0.1", "gamma-delta==3.1+cpu"],
    "ha-minimum": ["alpha==0.9", "beta==2.0.1", "epsilon==5"],
}
MARKER_RUN = "777"


def _digest_of(lines: Sequence[str]) -> str:
    """The plan's fingerprint, written here independently of the script."""
    pairs = sorted(
        (re.sub(r"[-_.]+", "-", n).lower(), v) for n, _, v in (x.partition("==") for x in lines)
    )
    return hashlib.sha256("".join(f"{n}=={v}\n" for n, v in pairs).encode()).hexdigest()


CI_DIGESTS = {group: _digest_of(lines) for group, lines in CI_LISTS.items()}


@functools.cache
def _tests_yml() -> dict[Any, Any]:
    return _workflow("tests.yml")


def _job_names(job: Mapping[str, Any]) -> list[str]:
    """The names the job reports under: its own, or its matrix's labels."""
    name = job.get("name", "")
    include = job.get("strategy", {}).get("matrix", {}).get("include", [])
    if name == "${{ matrix.label }}":
        return [entry["label"] for entry in include if "label" in entry]
    return [] if "${{" in name else [name]


def _all_runs(job: Mapping[str, Any]) -> str:
    return "\n".join(step.get("run", "") for step in job.get("steps", []))


@functools.cache
def _ids() -> dict[str, str]:
    """The job ids by role, found by the names the plan fixes and by what the jobs run."""
    found: dict[str, str] = {}
    for job_id, job in _tests_yml()["jobs"].items():
        names = _job_names(job)
        matrix = job.get("strategy", {}).get("matrix", {})
        if "What to run" in names:
            role = "select"
        elif FULL_SET in names:
            role = "full_set"
        elif "Full set passed" in names:
            role = "marker"
        elif "The dashboard's tiles in a browser" in names:
            role = "browser"
        elif "The dashboard's tiles" in names:
            role = "page"
        elif VERSION_LABELS[0] in names:
            role = "versions"
        elif "ci_select.py compare-upstream" in _all_runs(job):
            role = "upstream"
        elif "group" in matrix and "part" in matrix and not job.get("name", "").startswith("Early"):
            role = "parts"
        else:
            continue
        assert role not in found, f"two jobs for {role}: {found[role]}, {job_id}"
        found[role] = job_id
    wanted = {"select", "full_set", "marker", "page", "browser", "versions", "upstream", "parts"}
    assert set(found) == wanted, f"jobs not found: {sorted(wanted - set(found))}"
    return found


def _job(role: str) -> dict[str, Any]:
    job: dict[str, Any] = _tests_yml()["jobs"][_ids()[role]]
    return job


def _early_ids() -> dict[str, str]:
    """The early warnings by the output of the comparison job each one waits for."""
    jobs = _tests_yml()["jobs"]
    found = {
        "vtherm_api": "latest-vtherm-api",
        "vt": "latest-vt",
        "dashboard_sdk": "latest-dashboard-sdk",
    }
    for job_id in found.values():
        assert jobs[job_id]["name"].startswith(f"Early warning {DASH} ")
    return found


def _needs(job: Mapping[str, Any]) -> list[str]:
    needs = job.get("needs", [])
    return [needs] if isinstance(needs, str) else list(needs)


def _step_running(job: Mapping[str, Any], text: str) -> dict[str, Any]:
    found = [step for step in job["steps"] if text in step.get("run", "")]
    assert len(found) == 1, f"{len(found)} steps run {text!r}"
    step: dict[str, Any] = found[0]
    return step


def _steps_using(job: Mapping[str, Any], action: str) -> list[dict[str, Any]]:
    return [step for step in job["steps"] if step.get("uses", "").startswith(f"{action}@")]


# The expressions of ``if:`` and ``${{ … }}``: the few forms the workflow uses, read as GitHub
# reads them — a missing value is the empty string, strings compare without regard to case — so
# a condition's outcome can be asked for any value, missing or odd ones included.


class _Text(str):
    def __eq__(self, other: object) -> bool:
        return isinstance(other, str) and self.casefold() == other.casefold()

    def __ne__(self, other: object) -> bool:
        return not self.__eq__(other)

    __hash__ = str.__hash__


_TOKEN = re.compile(
    r"\s*(?:(?P<text>'(?:[^']|'')*')|(?P<op>&&|\|\||==|!=|!|\(|\))"
    r"|(?P<name>[A-Za-z_][\w.\-]*)(?P<call>\(\))?)"
)
_STATUS = re.compile(r"\b(?:always|success|failure|cancelled)\(\)")


def _python_of(expression: str) -> str:
    source: list[str] = []
    position = 0
    while expression[position:].strip():
        token = _TOKEN.match(expression, position)
        assert token is not None, f"cannot read {expression!r} at {position}"
        position = token.end()
        if token["text"] is not None:
            source.append(f"_Text({token['text'][1:-1].replace("''", "'")!r})")
        elif token["op"] is not None:
            source.append({"&&": " and ", "||": " or ", "!": " not "}.get(token["op"], token["op"]))
        elif token["call"]:
            source.append(f"_fn[{token['name']!r}]()")
        else:
            source.append(f"_look({token['name']!r})")
    return "".join(source)


def _evaluate(
    expression: str,
    context: Mapping[str, str | None],
    *,
    failed: bool = False,
    cancelled: bool = False,
) -> tuple[Any, bool]:
    """The expression's value and whether it holds a status function."""
    text = expression.strip()
    if text.startswith("${{") and text.endswith("}}"):
        text = text[3:-2].strip()

    def look(path: str) -> _Text:
        value = context.get(path)
        return _Text("" if value is None else str(value))

    functions = {
        "always": lambda: True,
        "success": lambda: not failed and not cancelled,
        "failure": lambda: failed,
        "cancelled": lambda: cancelled,
    }
    value = eval(  # the repository's own workflow text
        _python_of(text), {"__builtins__": {}}, {"_Text": _Text, "_look": look, "_fn": functions}
    )
    return value, _STATUS.search(text) is not None


def _wants(
    condition: Any,
    context: Mapping[str, str | None],
    *,
    failed: bool = False,
    cancelled: bool = False,
) -> bool:
    """Whether GitHub runs a step or job with this ``if`` (none: ``success()``)."""
    if condition is None:
        return not failed and not cancelled
    if isinstance(condition, bool):
        return condition
    value, has_status = _evaluate(str(condition), context, failed=failed, cancelled=cancelled)
    return bool(value) if has_status else bool(value) and not failed and not cancelled


def _expand(text: str, context: Mapping[str, str | None]) -> str:
    return re.sub(
        r"\$\{\{(.*?)\}\}", lambda m: str(_evaluate(m.group(1), context)[0]), str(text), flags=re.S
    )


def _ctx(
    group: str = "ha",
    part: str = "core",
    select: Mapping[str, str | None] | None = None,
    results: Mapping[str, str | None] | None = None,
    **extra: str,
) -> dict[str, str | None]:
    """The values a job's expressions read: the selection's outputs, the jobs' results, the
    matrix. ``None`` leaves a key out, as GitHub does for an output a failed job never set."""
    ids = _ids()
    context: dict[str, str | None] = {"matrix.group": group, "matrix.part": part}
    outputs: dict[str, str | None] = {
        "documents_only": "false",
        "documents": "false",  # the lane
        "refused": "false",
        "run": "true",
        "marker_ok": "false",
        "marker_run": "",
        "marker_evidence_date": "",
        "digest_ha": "",
        "digest_ha_minimum": "",
        "packages_ha": "",
        "packages_ha_minimum": "",
        "started": STARTED,
    }
    outputs.update(select or {})
    for name, value in outputs.items():
        context[f"needs.{ids['select']}.outputs.{name}"] = value
    states: dict[str, str | None] = dict.fromkeys(
        ("select", "parts", "page", "browser", "versions", "full_set"), "success"
    )
    states["documents"] = "skipped"  # the lane's job, skipped unless the selection says so
    states.update(results or {})
    for role, value in states.items():
        # The lane's job is found by its id, which the plan fixes: ``documents``.
        context[f"needs.{ids.get(role, role)}.result"] = value
    context["github.token"] = "invented-token"
    context.update(extra)
    return context


# The sandbox: a folder with a copy of the script, tools of the test's own in front on the path.


def _tool(box: Path, name: str, body: str) -> None:
    path = box / "_bin" / name
    path.write_text(body, encoding="utf-8")
    path.chmod(0o755)


def _box(root: Path) -> Path:
    """A folder as a checkout: the script, and a ``python`` and ``python3`` that are this one."""
    (root / "scripts").mkdir(parents=True)
    shutil.copy(ROOT / "scripts/ci_select.py", root / "scripts/ci_select.py")
    (root / "_bin").mkdir()
    for name in ("python", "python3"):
        _tool(root, name, f'#!/bin/sh\nexec "{sys.executable}" "$@"\n')
    return root


class _Ran:
    def __init__(self, done: subprocess.CompletedProcess[str], output: Path, summary: Path) -> None:
        self.code = done.returncode
        self.stdout = done.stdout
        self.stderr = done.stderr
        self.output_text = output.read_text(encoding="utf-8")
        self.summary = summary.read_text(encoding="utf-8")
        self.outputs: dict[str, str] = {}
        for line in self.output_text.splitlines():
            name, sign, value = line.partition("=")
            if sign:
                self.outputs[name] = value

    @property
    def text(self) -> str:
        return "\n".join((self.stdout, self.stderr, self.summary, self.output_text))


def _run(
    box: Path,
    step: Mapping[str, Any],
    context: Mapping[str, str | None],
    *,
    extra: Mapping[str, str] | None = None,
    tag: str = "step",
) -> _Ran:
    """The step's ``run:`` as GitHub runs it by default (``bash -e``), with the ``env:`` the step
    declares, expanded from ``context``, and the files GitHub gives it for outputs and summary."""
    assert "shell" not in step, "the plan's steps run in GitHub's default shell"
    declared = {name: _expand(value, context) for name, value in step.get("env", {}).items()}
    output, summary = box / f"_out-{tag}", box / f"_summary-{tag}"
    output.write_text("", encoding="utf-8")
    summary.write_text("", encoding="utf-8")
    env = {
        "PATH": f"{box / '_bin'}:/usr/bin:/bin",
        "HOME": str(box),
        "LC_ALL": "C.UTF-8",
        "GITHUB_OUTPUT": str(output),
        "GITHUB_STEP_SUMMARY": str(summary),
        "GITHUB_SERVER_URL": "https://github.example",
        "GITHUB_REPOSITORY": "owner/repository",
        **(extra or {}),
        **declared,
    }
    bash = shutil.which("bash")
    assert bash is not None
    done = subprocess.run(
        [bash, "-e", "-c", step["run"]],
        cwd=box,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    return _Ran(done, output, summary)


def _put(folder: Path, files: Mapping[str, str]) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        (folder / name).write_text(content, encoding="utf-8")


def _installed_text(group: str, part: str, lines: Sequence[str], digest: str | None = None) -> str:
    header = [
        f"# group: {group}",
        f"# part: {part}",
        f"# digest: {digest or _digest_of(lines)}",
        "# python: 3.14.11",
        "# image: ubuntu24 20261215.1",
    ]
    return "\n".join([*header, *sorted(lines)]) + "\n"


def _confirmed_text(group: str, part: str, run: Any = MARKER_RUN, digest: str | None = None) -> str:
    return json.dumps(
        {
            "group": group,
            "part": part,
            "marker_run": int(run) if str(run).isdigit() else run,
            "digest": digest or CI_DIGESTS[group],
            "python": "3.14.11",
            "image": "ubuntu24 20261215.1",
        }
    )


def _kept_of(index: int, count: int, collected: int = CI_COLLECTED) -> int:
    """Part ``index`` of ``count``'s share: every count-th test from the index-th."""
    return len(range(index - 1, collected, count))


def _part_record_text(part: str, spec: str | None = None, **over: Any) -> str:
    """A part's record as pytest leaves it (``--part-record``): its K/N and the two counts."""
    count = len(CI_DEALT)
    body: dict[str, Any] = {
        "part": spec or f"{part}/{count}",
        "collected": CI_COLLECTED,
        "kept": _kept_of(int(part), count),
    }
    body.update(over)
    return json.dumps(body)


def _tested_files(group: str, parts: Sequence[str] = CI_PARTS) -> dict[str, str]:
    """What the parts that tested hand on: coverage, the list installed and, beside the core,
    the part's record."""
    files: dict[str, str] = {}
    for part in parts:
        files[f"coverage.{group}-{part}"] = "coverage data"
        files[f"installed.{group}-{part}.txt"] = _installed_text(group, part, CI_LISTS[group])
        if part != "core":
            files[f"record.{group}-{part}.json"] = _part_record_text(part)
    return files


def _confirmed_files(group: str, parts: Sequence[str] = CI_PARTS, **kw: Any) -> dict[str, str]:
    return {f"confirmed.{group}-{part}": _confirmed_text(group, part, **kw) for part in parts}


def _marker_select() -> dict[str, str | None]:
    """The selection's outputs where it accepted a marker for the run ``MARKER_RUN``."""
    return {
        "marker_ok": "true",
        "marker_run": MARKER_RUN,
        "marker_evidence_date": "2026-12-19T10:00:00Z",
        "digest_ha": CI_DIGESTS["ha"],
        "digest_ha_minimum": CI_DIGESTS["ha-minimum"],
        "packages_ha": " ".join(CI_LISTS["ha"]),
        "packages_ha_minimum": " ".join(CI_LISTS["ha-minimum"]),
    }


# --- names, conditions, needs ----------------------------------------------------------------


def test_the_required_check_full_set_reports_beside_the_two_per_version_jobs() -> None:
    """``Tests – full set`` is the one required check; beside it
    the two per-version jobs report under names of their own, ``Parts and floors – …``, which no
    ruleset requires. The names match byte for byte, the en dash (U+2013) included: a hyphen typed
    in its place would name a check no run reports and block every merge."""
    jobs = _tests_yml()["jobs"]
    ids = _ids()
    assert jobs[ids["full_set"]]["name"] == "Tests – full set"
    assert _job_names(jobs[ids["versions"]]) == [
        "Parts and floors – supported Home Assistant version",
        "Parts and floors – oldest supported Home Assistant version",
    ]
    names = [name for job in jobs.values() for name in _job_names(job)]
    for name in (FULL_SET, *VERSION_LABELS):
        assert names.count(name) == 1, name
    assert not any("Tests - " in name for name in names)  # no hyphen in the en dash's place
    assert not any("Parts and floors - " in name for name in names)


def test_the_old_names_of_the_per_version_jobs_are_gone_from_every_workflow() -> None:
    """Neither ``Tests – supported …`` nor ``Tests – oldest supported …`` names a job
    of ``tests.yml`` or appears in any workflow file — not with a hyphen in the dash's place
    either."""
    jobs = _tests_yml()["jobs"]
    names = {name for job in jobs.values() for name in _job_names(job)}
    for old in OLD_VERSION_LABELS:
        assert old not in names, old
        assert old.replace(DASH, "-") not in names, old
    workflows = sorted((ROOT / ".github/workflows").glob("*.yml"))
    assert "tests.yml" in {path.name for path in workflows}
    for path in workflows:
        text = path.read_text("utf-8")
        for old in OLD_VERSION_LABELS:
            assert old not in text, (path.name, old)
            assert old.replace(DASH, "-") not in text, (path.name, old)


@pytest.mark.parametrize("name", [*VERSION_LABELS, *OLD_VERSION_LABELS])
def test_a_per_version_name_with_a_hyphen_for_the_en_dash_is_no_job_name(name: str) -> None:
    """A name typed with ``-`` instead of ``–`` is the name of no job: the check it would name is
    one no run reports."""
    typed = name.replace(DASH, "-")
    assert typed != name
    names = {n for job in _tests_yml()["jobs"].values() for n in _job_names(job)}
    assert typed not in names
    assert typed.encode() not in {n.encode() for n in names}


def test_each_version_group_keeps_its_own_label() -> None:
    """The matrix pairs the supported version's group (``ha``) with the supported label and the
    oldest's (``ha-minimum``) with the oldest label — swapped, a failing floor would be reported
    under the other version's name. Exactly two entries, no label twice, one leg failing does not
    cancel the other."""
    strategy = _job("versions")["strategy"]
    assert [(e["group"], e["label"]) for e in strategy["matrix"]["include"]] == [
        ("ha", VERSION_LABELS[0]),
        ("ha-minimum", VERSION_LABELS[1]),
    ]
    assert strategy["fail-fast"] is False


@pytest.mark.parametrize("role", ["full_set", "versions"])
def test_a_required_job_runs_whatever_became_of_the_jobs_before(role: str) -> None:
    """GitHub counts a skipped required job as passed: every required job, both per-version jobs
    included, carries ``if: always()``, so a selection that failed, a part that failed or a run
    cancelled in between still runs it — and it fails."""
    job = _job(role)
    assert str(job["if"]).strip() == "always()"
    for failed in (False, True):
        assert _wants(job["if"], {}, failed=failed)
    assert not job.get("continue-on-error")


def test_the_required_jobs_wait_for_every_job_they_judge() -> None:
    ids = _ids()
    judged = {ids[role] for role in ("select", "parts", "page", "browser")}
    assert judged <= set(_needs(_job("versions")))
    assert judged | {ids["versions"]} <= set(_needs(_job("full_set")))
    assert judged | {ids["versions"], ids["full_set"]} <= set(_needs(_job("marker")))
    for role in ("parts", "page", "browser", "upstream"):
        assert ids["select"] in _needs(_job(role)), role
    # Neither a required job nor the marker waits for an early warning, nor counts it.
    outside = {ids["upstream"], *_early_ids().values()}
    for role in ("versions", "full_set", "marker"):
        assert not outside & set(_needs(_job(role))), role


@pytest.mark.parametrize("role", ["parts", "page", "browser"])
def test_a_job_that_tests_has_a_job_level_condition_on_run_alone(role: str) -> None:
    job = _job(role)
    key = f"needs.{_ids()['select']}.outputs.run"
    condition = str(job["if"])
    assert set(re.findall(r"needs\.[\w-]+\.[\w.]+", condition)) == {key}
    assert _wants(condition, {key: "true"})
    others = {
        f"needs.{_ids()['select']}.outputs.{name}": "true"
        for name in ("documents_only", "documents", "refused", "marker_ok")
    }
    assert _wants(condition, {key: "true", **others})
    for value in ("false", "", "maybe", "0", None):
        assert not _wants(condition, {key: value}), value
        assert not _wants(condition, {key: value, **others}), value


def test_no_checkout_picks_a_ref_and_the_selections_keeps_the_whole_history() -> None:
    """Every checkout keeps GitHub's default ref (in a pull request, the merge); the selection's
    keeps the whole history, else the base and ``before`` commits are missing and "documents
    only" never fires."""
    for job_id, job in _tests_yml()["jobs"].items():
        for step in _steps_using(job, "actions/checkout"):
            assert "ref" not in (step.get("with") or {}), job_id
            assert "repository" not in (step.get("with") or {}), job_id
    first = _job("select")["steps"][0]
    assert first["uses"].startswith("actions/checkout@")
    assert first["with"]["fetch-depth"] == 0


def test_the_selection_job_has_actions_read_and_contents_read_only() -> None:
    workflow = _tests_yml()
    assert workflow["permissions"] == {"contents": "read"}
    ids = _ids()
    assert workflow["jobs"][ids["select"]]["permissions"] == {
        "contents": "read",
        "actions": "read",
    }
    for job_id, job in workflow["jobs"].items():
        if job_id != ids["select"]:
            assert job.get("permissions", {"contents": "read"}) == {"contents": "read"}, job_id
    assert "write" not in json.dumps(workflow["permissions"])


def test_the_workflow_runs_on_the_events_the_plan_names() -> None:
    """Pull requests of any base (the switch changes no workflow file), pushes to ``qas`` and
    ``main``, the weekly schedule as it runs, and by hand with the early warnings' input."""
    triggers = _tests_yml()[True]
    assert set(triggers) == {"push", "pull_request", "schedule", "workflow_dispatch"}
    assert set(triggers["push"]) == {"branches"}
    assert sorted(triggers["push"]["branches"]) == ["main", "qas"]
    assert not triggers["pull_request"]  # no branch or path filter: the selection decides
    assert triggers["schedule"] == [{"cron": "0 4 * * 1"}]
    given = triggers["workflow_dispatch"]["inputs"]["early_warnings"]
    assert given["type"] == "choice"
    assert given["options"] == ["if-newer", "always"]
    assert given["default"] == "if-newer"
    assert list(triggers["workflow_dispatch"]["inputs"]) == ["early_warnings"]


def test_no_trigger_or_condition_names_a_branch_but_qas_and_main() -> None:
    """So the owner's switch, which makes every shortcut off, changes no workflow file."""
    text = json.dumps(_tests_yml())
    named = re.findall(
        r"(?:ref_name|base_ref|head_ref|github\.ref)\s*[=!]=\s*'([^']*)'"
        r"|'([^']*)'\s*[=!]=\s*(?:github\.(?:ref_name|base_ref|head_ref|ref))",
        text,
    )
    assert {a or b for a, b in named} <= {"qas", "main"}
    assert not re.search(r"(?<!/)\bdev\b(?!/)|refs/heads|claude/|feature/|\bmaster\b", text)
    for trigger in _tests_yml()[True].values():
        if isinstance(trigger, dict) and "branches" in trigger:
            assert set(trigger["branches"]) <= {"qas", "main"}


def test_the_workflow_never_runs_a_forks_code_with_a_token_and_resolves_nothing_anew() -> None:
    """No ``pull_request_target``, no ``workflow_run``, no ``uv pip compile`` (a fresh resolution
    is not what was tested): in the workflow nor in the test environment's action."""
    import yaml

    texts = [
        json.dumps(_tests_yml()),
        json.dumps(
            yaml.safe_load((ROOT / ".github/actions/test-env/action.yml").read_text("utf-8"))
        ),
    ]
    for text in texts:
        assert "pull_request_target" not in text
        assert "github.event.workflow_run" not in text
        assert not re.search(r"""["']workflow_run["']\s*:""", text)  # a trigger of that name
        assert not re.search(r"pip\s+compile", text)
    assert set(_tests_yml()[True]) <= {"push", "pull_request", "schedule", "workflow_dispatch"}


def test_the_token_is_only_in_steps_that_call_gh_or_download_an_artifact() -> None:
    """``GH_TOKEN`` / ``github-token`` in the steps that call ``gh api`` or
    ``actions/download-artifact`` and nowhere else; never in a step that runs the script (which
    opens no connection and reads no token), and never in a job's or the workflow's ``env``."""
    workflow = _tests_yml()
    assert "env" not in workflow
    token = re.compile(r"github\.token|secrets\.|GH_TOKEN|GITHUB_TOKEN|github-token")
    holders = 0
    for job_id, job in workflow["jobs"].items():
        assert "env" not in job or not token.search(json.dumps(job["env"])), job_id
        for step in job["steps"]:
            held = token.search(json.dumps({"env": step.get("env"), "with": step.get("with")}))
            run = step.get("run", "")
            if "ci_select.py" in run:
                assert not held, f"{job_id}: a step that runs the script holds the token"
            if held:
                holders += 1
                assert re.search(r"\bgh\b", run) or step.get("uses", "").startswith(
                    "actions/download-artifact@"
                ), f"{job_id}: {step.get('name')}"
    assert holders >= 2  # the lookup, the download (and the comparison's fetch)
    ids = _ids()
    for role in ("versions", "full_set", "marker", "parts", "page", "browser"):
        for step in _job(role)["steps"]:
            blob = json.dumps({"env": step.get("env"), "with": step.get("with")})
            assert not token.search(blob), f"{ids[role]}: {step.get('name')}"
    for job in _tests_yml()["jobs"].values():
        for step in _steps_using(job, "actions/download-artifact"):
            if "github-token" in step.get("with", {}):
                assert "run-id" in step["with"]  # a token only to read another run's artifact


def test_only_the_selections_download_reads_another_runs_artifact() -> None:
    """The marker's content: ``actions/download-artifact`` with ``run-id`` and ``github-token``
    by the tree's own name, into a folder of its own, where the lookup found one."""
    job = _job("select")
    (download,) = _steps_using(job, "actions/download-artifact")
    given = download["with"]
    assert given["name"] == f"full-set-${{{{ steps.{_tree_id(job)}.outputs.tree }}}}"
    pick = _step_running(job, "ci_select.py pick")
    assert given["run-id"] == f"${{{{ steps.{pick['id']}.outputs.marker_run }}}}"
    assert given["github-token"] == "${{ github.token }}"
    key = f"steps.{pick['id']}.outputs.marker_run"
    assert _wants(download["if"], {key: "123"})
    for value in ("", None):  # nothing picked, or the picking failed
        assert not _wants(download["if"], {key: value})
    for other in _tests_yml()["jobs"].values():
        for step in _steps_using(other, "actions/download-artifact"):
            if step is not download:
                assert "run-id" not in step["with"]


def _tree_id(job: Mapping[str, Any]) -> str:
    step = _step_running(job, "rev-parse")
    return str(step["id"])


@pytest.mark.parametrize("role", ["select", "marker"])
def test_the_tree_is_the_trees_not_the_commits(role: str, tmp_path: Path) -> None:
    """The marker is named after ``git rev-parse HEAD^{tree}``, so a rebase or a merge commit of
    the very same code finds it; the commit's own id would never be found again."""
    repo = _make_repo(tmp_path)
    box = repo
    (box / "_bin").mkdir()
    step = _step_running(_job(role), "rev-parse")
    ran = _run(box, step, _ctx())
    assert ran.code == 0, ran.text
    tree = _git(repo, "rev-parse", "HEAD^{tree}")
    assert ran.outputs == {"tree": tree}
    assert tree != _git(repo, "rev-parse", "HEAD")


# --- the command line: every value as --name=value ----------------------------------------------

EXPECTED_OPTIONS: dict[str, set[str]] = {
    "select": {
        "event",
        "base",
        "head-branch",
        "head-repository-id",
        "repository-id",
        "tree",
        "base-sha",
        "before",
        "switch",
        "artifacts",
        "runs",
        "marker",
    },
    "pick": {"artifacts", "runs", "repository-id", "tree"},
    "compare": {"group", "part", "freeze", "out-dir"},
    "split": {"part"},
    "check-record": {"part", "record"},
    "gate": {"selection-result", "documents-only", "documents", "refused", "run"},
    "gather": {"group", "dir", "parts-result", "page-result", "browser-result"},
    "verdict": {
        "selection-result",
        "documents-only",
        "documents",
        "refused",
        "run",
        "documents-result",
        "parts-result",
        "page-result",
        "browser-result",
        "ha-result",
        "ha-minimum-result",
    },
    "write-marker": {
        "dir",
        "tree",
        "commit",
        "run-id",
        "run-attempt",
        "event",
        "run-date",
        "out",
        "parts-result",
        "page-result",
        "browser-result",
        "ha-result",
        "ha-minimum-result",
        "verdict-result",
    },
    "compare-upstream": {
        "pyproject",
        "action",
        "lock",
        "dashboard-script",
        "pypi",
        "newest",
        "event",
        "base",
        "marker-ok",
        "mode",
    },
}
COMMAND_OF_ROLE = {
    "select": {"select", "pick"},
    "parts": {"compare", "split"},
    "versions": {"gate", "gather"},
    "full_set": {"verdict"},
    "marker": {"write-marker"},
    "upstream": {"compare-upstream"},
}
# The two early warnings that run every test ask for their K/N and check their record.
COMMAND_OF_EARLY_WARNING = {
    "vtherm_api": {"split", "check-record"},
    "vt": {"split", "check-record"},
}


def _script_jobs() -> list[tuple[str, dict[str, Any], set[str]]]:
    """Every job that calls the script, with the sub-commands it must call."""
    jobs: list[tuple[str, dict[str, Any], set[str]]] = [
        (role, _job(role), commands) for role, commands in COMMAND_OF_ROLE.items()
    ]
    for name, commands in COMMAND_OF_EARLY_WARNING.items():
        jobs.append((name, _tests_yml()["jobs"][_early_ids()[name]], commands))
    return jobs


def _invocations(run: str) -> list[tuple[str, list[str]]]:
    """The script's sub-commands in a step's text, with their arguments as the shell passes them
    (quotes removed, ``$NAME`` left as it is)."""
    joined = re.sub(r"\\\n\s*", " ", run)
    found: list[tuple[str, list[str]]] = []
    for line in joined.splitlines():
        called = re.search(r"\bpython3?\s+scripts/ci_select\.py\s(.*)", line)
        if called is None:  # a message that names the script is not a call
            continue
        rest = called.group(1)
        for end in (')"', " >>", " >", " ;", " &&", " ||"):
            rest = rest.split(end, 1)[0]
        tokens = shlex.split(rest)
        if tokens and not tokens[0].startswith("-"):
            found.append((tokens[0], tokens[1:]))
    return found


def test_every_value_reaches_the_script_as_name_equals_value() -> None:
    """``--name=value`` only, so that an empty value or one that begins with a dash is still a
    value (a dash-led value passed as a separate argument is a wrong command line); the options
    of each sub-command are exactly the interface's — ``select`` takes no upstream input — and
    every ``$NAME`` an argument reads is declared by the step's ``env``."""
    seen: dict[str, set[str]] = {}
    for role, job, commands in _script_jobs():
        used: set[str] = set()
        for step in job["steps"]:
            for command, arguments in _invocations(step.get("run", "")):
                used.add(command)
                assert command in EXPECTED_OPTIONS, command
                options: list[str] = []
                for argument in arguments:
                    assert re.fullmatch(r"--[a-z][a-z-]*=.*", argument, re.S), (command, argument)
                    options.append(argument.partition("=")[0][2:])
                assert len(options) == len(set(options)), (command, options)
                assert set(options) == EXPECTED_OPTIONS[command], (command, options)
                # A name is the step's ``env`` or a variable its own text sets from it.
                known = set(step.get("env", {})) | set(
                    re.findall(r"^\s*([A-Za-z_]+)=", step["run"], re.M)
                )
                for name in re.findall(r"\$\{?([A-Za-z_]+)", " ".join(arguments)):
                    assert name in known, (command, name)
                seen.setdefault(command, set()).add(role)
        assert used == commands, (role, used)
    assert set(seen) == set(EXPECTED_OPTIONS)


def test_the_steps_that_run_the_script_hold_no_expression_in_their_text() -> None:
    """The marker's digests and lists, like every other value, come through ``env:``: an
    expression written into a script's text is code a crafted value could run."""
    for role, job, _ in _script_jobs():
        for step in job["steps"]:
            if role in COMMAND_OF_EARLY_WARNING and "ci_select.py" not in step.get("run", ""):
                continue  # an early warning's other steps are not the script's
            assert "${{" not in step.get("run", ""), (role, step.get("name"))


def test_the_script_runs_from_the_checkout_in_every_job_that_calls_it() -> None:
    for _, job, _ in _script_jobs():
        steps = job["steps"]
        first_call = next(i for i, s in enumerate(steps) if "ci_select.py" in s.get("run", ""))
        assert any(s.get("uses", "").startswith("actions/checkout@") for s in steps[:first_call])


# --- the selection job ------------------------------------------------------------------------

SELECT_OUTPUTS = (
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
)


def test_the_selection_hands_on_exactly_what_the_script_prints() -> None:
    job = _job("select")
    step = _step_running(job, "ci_select.py select")
    assert set(job["outputs"]) == set(SELECT_OUTPUTS)
    for name in SELECT_OUTPUTS:
        assert str(job["outputs"][name]).strip() == f"${{{{ steps.{step['id']}.outputs.{name} }}}}"


def test_the_selections_steps_run_in_the_plans_order_and_ignore_only_the_lookups_errors() -> None:
    """The lookup (``gh api`` into files, errors ignored), ``pick``, the download where
    ``marker_run`` is not empty (errors ignored), then ``select`` — whose own failure is not
    ignored: only the selection job failing fails the required check, and nothing it hands on
    is then trusted."""
    job = _job("select")
    steps = job["steps"]
    lookup = next(s for s in steps if "gh api" in s.get("run", ""))
    pick = _step_running(job, "ci_select.py pick")
    (download,) = _steps_using(job, "actions/download-artifact")
    select = _step_running(job, "ci_select.py select")
    order = [steps.index(s) for s in (lookup, pick, download, select)]
    assert order == sorted(order)
    for ignored in (lookup, pick, download):
        assert ignored.get("continue-on-error") is True
    assert not select.get("continue-on-error")
    assert not job.get("continue-on-error")
    assert "actions/artifacts?name=full-set-" in lookup["run"]
    assert "actions/runs/" in lookup["run"]
    assert lookup["env"]["GH_TOKEN"] == "${{ github.token }}"


def test_the_lookups_files_are_the_files_pick_and_select_read() -> None:
    job = _job("select")
    lookup = next(s for s in job["steps"] if "gh api" in s.get("run", ""))
    options = {}
    for command in ("pick", "select"):
        step = _step_running(job, f"ci_select.py {command} ")
        ((_, arguments),) = _invocations(step["run"])
        options[command] = dict(a[2:].split("=", 1) for a in arguments)
    assert options["pick"]["artifacts"] == options["select"]["artifacts"]
    assert options["pick"]["runs"] == options["select"]["runs"]
    assert options["pick"]["artifacts"] in lookup["run"]
    assert f"{options['pick']['runs']}/run-" in lookup["run"]
    (download,) = _steps_using(job, "actions/download-artifact")
    assert options["select"]["marker"] == f"{download['with']['path']}/marker.json"
    assert download["with"]["path"] not in ("", ".", ".tmp", ".tmp/")


def _record(box: Path, stdout: str = "", code: int = 0) -> dict[str, str]:
    """Stand-ins for ``python`` and ``python3`` that write down their arguments and print
    ``stdout``; returns the extra environment they read."""
    body = (
        f"#!{sys.executable}\n"
        "import json, os, sys\n"
        "with open(os.environ['RECORDED'], 'a', encoding='utf-8') as f:\n"
        "    f.write(json.dumps(sys.argv[1:]) + '\\n')\n"
        "sys.stdout.write(os.environ.get('RECORDED_STDOUT', ''))\n"
        "sys.exit(int(os.environ.get('RECORDED_EXIT', '0')))\n"
    )
    for name in ("python", "python3"):
        _tool(box, name, body)
    return {
        "RECORDED": str(box / "recorded.jsonl"),
        "RECORDED_STDOUT": stdout,
        "RECORDED_EXIT": str(code),
    }


def _recorded(box: Path) -> list[list[str]]:
    path = box / "recorded.jsonl"
    return (
        [json.loads(line) for line in path.read_text("utf-8").splitlines()] if path.exists() else []
    )


def _arguments(call: list[str]) -> dict[str, str]:
    assert call[0] == "scripts/ci_select.py"
    assert all(re.fullmatch(r"--[a-z-]+=.*", a, re.S) for a in call[2:]), call
    return dict(a[2:].split("=", 1) for a in call[2:])


SELECT_SENTINELS = {
    "github.event_name": "event-sentinel",
    "github.base_ref": "base-ref-sentinel",
    "github.ref_name": "ref-name-sentinel",
    "github.head_ref": "head-ref-sentinel",
    "github.event.pull_request.head.repo.id": "head-repo-sentinel",
    "github.repository_id": "repo-id-sentinel",
    "github.event.pull_request.base.sha": "base-sha-sentinel",
    "github.event.before": "before-sentinel",
    "vars.CI_FULL_SET_EVERYWHERE": "switch-sentinel",
}


def _select_call(tmp_path: Path, values: Mapping[str, str]) -> tuple[dict[str, str], _Ran]:
    box = _box(tmp_path)
    job = _job("select")
    extra = _record(box, "run=true\nmarker_ok=false\n")
    context = _ctx(**{f"steps.{_tree_id(job)}.outputs.tree": CI_TREE})
    context.update(values)
    ran = _run(box, _step_running(job, "ci_select.py select"), context, extra=extra)
    assert ran.code == 0, ran.text
    (call,) = _recorded(box)
    assert call[1] == "select"
    return _arguments(call), ran


def test_the_selection_is_given_the_events_values_under_the_interfaces_options(
    tmp_path: Path,
) -> None:
    """Each option takes the value the plan names: ``base`` a pull request's ``github.base_ref``,
    a push's ``github.ref_name``; ``switch`` the repository variable as it is."""
    given, ran = _select_call(tmp_path, SELECT_SENTINELS)
    assert given["event"] == "event-sentinel"
    assert given["base"] == "base-ref-sentinel"
    assert given["head-branch"] == "head-ref-sentinel"
    assert given["head-repository-id"] == "head-repo-sentinel"
    assert given["repository-id"] == "repo-id-sentinel"
    assert given["tree"] == CI_TREE
    assert given["base-sha"] == "base-sha-sentinel"
    assert given["before"] == "before-sentinel"
    assert given["switch"] == "switch-sentinel"
    assert ran.outputs == {"run": "true", "marker_ok": "false"}  # what the script printed


def test_the_base_of_a_push_is_its_branch(tmp_path: Path) -> None:
    given, _ = _select_call(
        tmp_path, {**SELECT_SENTINELS, "github.base_ref": "", "github.ref_name": "qas"}
    )
    assert given["base"] == "qas"


@pytest.mark.parametrize(
    "value", ["", "--evil", "-x", "--switch=true", "a b", "true --run=true", '"quoted"', "$(id)"]
)
def test_a_value_that_is_empty_or_dash_led_or_odd_is_still_one_value(
    value: str, tmp_path: Path
) -> None:
    """Every value of a name the sender controls — a branch, the variable — arrives whole, as the
    value of its own option: never as an option, never split, never run."""
    odd = {k: value for k in SELECT_SENTINELS if k != "github.base_ref"}
    odd["github.base_ref"] = value
    given, _ = _select_call(tmp_path, odd)
    assert set(given) == EXPECTED_OPTIONS["select"]
    for option in ("event", "head-branch", "head-repository-id", "base-sha", "before", "switch"):
        assert given[option] == value, option


def test_a_selection_that_fails_hands_on_nothing(tmp_path: Path) -> None:
    box = _box(tmp_path)
    job = _job("select")
    extra = _record(box, "run=true\nmarker_ok=true\n", code=3)
    context = _ctx(**{f"steps.{_tree_id(job)}.outputs.tree": CI_TREE})
    ran = _run(box, _step_running(job, "ci_select.py select"), context, extra=extra)
    assert ran.code != 0
    assert ran.output_text == ""


def test_the_selection_says_what_it_was_given_before_it_decides(tmp_path: Path) -> None:
    _, ran = _select_call(tmp_path, SELECT_SENTINELS)
    for sentinel in ("event-sentinel", "base-ref-sentinel", "before-sentinel", "base-sha-sentinel"):
        assert sentinel in ran.stdout
    assert "sentinel" not in ran.output_text  # the log says it; what is handed on is the script's


def test_the_picking_gets_the_repository_and_the_tree(tmp_path: Path) -> None:
    box = _box(tmp_path)
    job = _job("select")
    extra = _record(box, f"marker_run={MARKER_RUN}\n")
    context = _ctx(
        **{
            f"steps.{_tree_id(job)}.outputs.tree": CI_TREE,
            "github.repository_id": "4242",
        }
    )
    ran = _run(box, _step_running(job, "ci_select.py pick"), context, extra=extra)
    assert ran.code == 0
    (call,) = _recorded(box)
    given = _arguments(call)
    assert given["repository-id"] == "4242"
    assert given["tree"] == CI_TREE
    assert ran.outputs == {"marker_run": MARKER_RUN}


# --- the Python jobs (every part of both versions) --------------------------------------------

MARKER_ENV = {
    "MARKER_OK": "marker_ok",
    "MARKER_RUN": "marker_run",
    "MARKER_DIGEST_HA": "digest_ha",
    "MARKER_DIGEST_HA_MINIMUM": "digest_ha_minimum",
    "MARKER_PACKAGES_HA": "packages_ha",
    "MARKER_PACKAGES_HA_MINIMUM": "packages_ha_minimum",
}


def _compare_step() -> dict[str, Any]:
    return _step_running(_job("parts"), "ci_select.py compare")


def test_the_parts_list_what_they_installed_straight_after_the_environment() -> None:
    """After the test environment's action — and nothing between, as a lint, type or test step
    there could not wait for the answer — one step lists the packages (``uv pip freeze
    --system``) and has the script compare them; the marker's digests and lists reach it through
    ``env:`` from the selection's outputs, the matrix's group and part as the only other values."""
    job = _job("parts")
    steps = job["steps"]
    compare = _compare_step()
    at = steps.index(compare)
    assert steps[at - 1]["uses"] == "./.github/actions/test-env"
    for before in steps[:at]:
        assert before["uses"].startswith(("actions/checkout@", "./.github/actions/test-env"))
        assert "if" not in before
    assert "uv pip freeze --system" in compare["run"]
    select = _ids()["select"]
    env = compare["env"]
    for name, output in MARKER_ENV.items():
        assert str(env[name]).strip() == f"${{{{ needs.{select}.outputs.{output} }}}}", name
    rest = {str(v).strip() for k, v in env.items() if k not in MARKER_ENV}
    assert rest == {"${{ matrix.group }}", "${{ matrix.part }}"}
    assert not compare.get("continue-on-error")


def test_no_step_of_the_parts_can_fail_unseen() -> None:
    for job in (_job("parts"), _job("page"), _job("browser"), _job("versions"), _job("full_set")):
        assert not job.get("continue-on-error")
        for step in job["steps"]:
            assert not step.get("continue-on-error"), step.get("name")


def _exempt(step: Mapping[str, Any]) -> bool:
    """The steps that run whether or not the packages were the marked run's: the upload (its
    ``confirmed`` file is the part's answer) and the check of ``hacs.json``."""
    return step.get("uses", "").startswith("actions/upload-artifact@") or "hacs.json" in step.get(
        "run", ""
    )


@pytest.mark.parametrize("group", CI_GROUPS)
@pytest.mark.parametrize("part", CI_PARTS)
def test_every_step_after_the_comparison_skips_only_where_same_is_true(
    group: str, part: str
) -> None:
    """A step skips only where the output is ``true``: ``!= 'true'``, never ``== 'false'``, so a
    missing, empty or odd output runs the lint, the types and the tests."""
    job = _job("parts")
    compare = _compare_step()
    key = f"steps.{compare['id']}.outputs.same"
    after = job["steps"][job["steps"].index(compare) + 1 :]
    assert [s for s in after if not _exempt(s)], "no test, lint or type step after the comparison"
    for step in after:
        ours = _ctx(group=group, part=part)
        if _exempt(step):
            assert _wants(step.get("if"), {**ours, key: "true"}) == (
                "hacs.json" not in step.get("run", "") or (group == "ha-minimum" and part == "core")
            ), step.get("name")
            continue
        assert not _wants(step.get("if"), {**ours, key: "true"}), step.get("name")
        runs = [_wants(step.get("if"), {**ours, key: value}) for value in ("false", "", None, "x")]
        assert len(set(runs)) == 1, (step.get("name"), runs)
        if part == "core":
            assert runs[0], step.get("name")


def test_the_lint_the_types_and_the_tests_are_among_the_steps_that_skip() -> None:
    job = _job("parts")
    compare = _compare_step()
    after = job["steps"][job["steps"].index(compare) + 1 :]
    skipping = [s.get("run", "").strip() for s in after if not _exempt(s)]
    for command in (
        "ruff check .",
        "ruff format --check .",
        "mypy",
        "mypy --python-version 3.12 scripts/ci_select.py",
    ):
        assert command in skipping, command
    assert any("pytest" in run for run in skipping)
    # The part that does not lint still tests: the test step has no part condition of its own.
    tests = next(s for s in after if "pytest" in s.get("run", ""))
    key = f"steps.{compare['id']}.outputs.same"
    assert _wants(tests.get("if"), {**_ctx(part=LAST_PART), key: "false"})


_PYTHONS = {"python", "python3"}


def _options_that_deselect(script: str) -> list[str]:
    """The tokens of a shell script that narrow a pytest run before the collection hook of
    ``tests/conftest.py`` counts it: ``-k``, ``-m`` (not ``python -m``), ``--deselect``,
    ``--lf`` and ``--last-failed``, alone or joined to their value (``-k"x"``, ``--deselect=x``,
    ``-qk``). A line continuation is read as the one line it is, comments are dropped."""
    lexer = shlex.shlex(script.replace("\\\n", " "), posix=True)
    lexer.whitespace_split = True
    tokens = list(lexer)
    found: list[str] = []
    for before, token in zip(["", *tokens], tokens, strict=False):
        if token.startswith("--"):
            if token.startswith(("--deselect", "--lf", "--last-failed")):
                found.append(token)
        elif re.match(r"-[A-Za-z]*[km]", token) and not (token == "-m" and before in _PYTHONS):
            found.append(token)
    return found


def test_only_the_slow_simulator_runs_are_left_out_of_the_full_set() -> None:
    """The parts' records count the tests left after the project's own options: those may leave out
    the ``slow`` tests and nothing else, and only the simulator's tests may be slow."""
    options = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    addopts = options["tool"]["pytest"]["ini_options"]["addopts"]
    assert _options_that_deselect(addopts) == ["-m"]
    words = shlex.split(addopts)
    assert words[words.index("-m") + 1] == "not slow"
    assert not [word for word in words if word.startswith("--ignore")]
    slow = {
        path.relative_to(ROOT).parts[:2]
        for path in (ROOT / "tests").rglob("*.py")
        if re.search(r"\bmark\.slow\b", path.read_text(encoding="utf-8"))
        and path != Path(__file__).resolve()
    }
    assert slow == {("tests", "sim")}


def test_no_part_run_of_the_workflow_narrows_its_tests_beside_part() -> None:
    """The record counts what is left after pytest's own ``-k``, ``-m`` and ``--deselect`` (and
    ``--lf``): a command that passed one beside ``--part`` would run fewer tests, and the parts'
    records would still add up. No ``run`` script that
    passes ``--part`` to pytest — the job ``parts`` and the two early warnings — passes any of
    them, on a continuation line too."""
    scripts = {
        (name, step.get("name", "")): step["run"]
        for name, job in _tests_yml()["jobs"].items()
        for step in job.get("steps", [])
        if "pytest" in step.get("run", "") and "--part" in step["run"]
    }
    assert {name for name, _ in scripts} == {"parts", "latest-vtherm-api", "latest-vt"}
    for (name, step), script in scripts.items():
        assert _options_that_deselect(script) == [], (name, step)

    # The check itself sees what it must: the options on a line of their own, after a
    # continuation, joined to their value, and not `python -m`.
    (script,) = {s for (name, _), s in scripts.items() if name == "parts"}
    pytest_line = '--part "$part"'
    assert pytest_line in script
    for extra in (
        "-k slow",
        '-k"not slow"',
        "-m slow",
        "-qk slow",
        "--deselect=tests/a.py::t",
        "--deselect tests/a.py::t",
        "--lf",
        "--last-failed",
    ):
        for wrapped in (f"{extra} {pytest_line}", f"\\\n    {extra} \\\n    {pytest_line}"):
            assert _options_that_deselect(script.replace(pytest_line, wrapped)), wrapped
    assert "-m" in script  # `python -m pytest` is there, and is not an option of pytest


def test_the_parts_upload_their_files_and_the_check_of_hacs_json_runs_either_way() -> None:
    job = _job("parts")
    (upload,) = _steps_using(job, "actions/upload-artifact")
    given = upload["with"]
    assert given["name"] == "coverage-${{ matrix.part }}-${{ matrix.group }}"
    assert [line.strip() for line in given["path"].strip().splitlines()] == [
        ".tmp/coverage.*",
        ".tmp/installed.*.txt",
        ".tmp/confirmed.*",
        ".tmp/record.*",
    ]
    # The record is never taken for a part's coverage by the floors' combine.
    assert not fnmatch.fnmatch(f"record.ha-{LAST_PART}.json", "coverage.*")
    assert given["if-no-files-found"] == "error"
    assert given["include-hidden-files"] is True
    hacs = next(s for s in job["steps"] if "hacs.json" in s.get("run", ""))
    assert hacs["if"].strip() == "matrix.group == 'ha-minimum' && matrix.part == 'core'"
    assert "steps." not in hacs["if"]
    for same in ("true", "false", ""):
        assert _wants(upload.get("if"), {f"steps.{_compare_step()['id']}.outputs.same": same})
    # A part that failed uploads nothing a gathering could take for a pass.
    assert not _wants(upload.get("if"), {}, failed=True)


# The comparison step, run as GitHub runs it. ``uv`` is a stand-in that prints a fixed list.

FREEZE = {group: "\n".join(lines) + "\n" for group, lines in CI_LISTS.items()}


def _fake_uv(box: Path, listing: str, code: int = 0) -> dict[str, str]:
    _tool(
        box,
        "uv",
        '#!/bin/sh\necho "$@" >> "$UV_LOG"\ncat "$UV_OUTPUT"\nexit "$UV_EXIT"\n',
    )
    (box / "uv-output.txt").write_text(listing, encoding="utf-8")
    return {
        "UV_LOG": str(box / "uv.log"),
        "UV_OUTPUT": str(box / "uv-output.txt"),
        "UV_EXIT": str(code),
    }


def _compare(
    tmp_path: Path,
    group: str,
    part: str,
    listing: str,
    *,
    select: Mapping[str, str | None] | None = None,
    code: int = 0,
    script: str | None = None,
) -> tuple[_Ran, Path]:
    box = _box(tmp_path)
    if script is not None:
        (box / "scripts/ci_select.py").write_text(script, encoding="utf-8")
    extra = _fake_uv(box, listing, code)
    context = _ctx(
        group=group, part=part, select=select if select is not None else _marker_select()
    )
    ran = _run(box, _compare_step(), context, extra=extra)
    return ran, box


@pytest.mark.parametrize("group", CI_GROUPS)
@pytest.mark.parametrize("part", CI_PARTS)
def test_the_packages_of_the_marked_run_confirm_the_part(
    group: str, part: str, tmp_path: Path
) -> None:
    ran, box = _compare(tmp_path, group, part, FREEZE[group])
    assert ran.code == 0, ran.text
    assert ran.output_text.splitlines() == ["same=true"]
    assert (box / "uv.log").read_text().split() == ["pip", "freeze", "--system"]
    written = sorted(p.name for p in (box / ".tmp").iterdir() if p.name != "freeze.txt")
    assert written == [f"confirmed.{group}-{part}"]
    body = json.loads((box / ".tmp" / written[0]).read_text("utf-8"))
    assert body["marker_run"] == int(MARKER_RUN)
    assert body["digest"] == CI_DIGESTS[group]
    assert (body["group"], body["part"]) == (group, part)
    # Where it is a file the gathering takes, never one the coverage's combine would read.
    assert not fnmatch.fnmatch(written[0], "coverage.*")
    assert fnmatch.fnmatch(written[0], "confirmed.*")


def _changed(group: str) -> str:
    return FREEZE[group].replace("beta==2.0.1", "beta==2.0.2")


NOT_THE_SAME = {
    "another version of a package": lambda g: (_changed(g), {}),
    "a package added": lambda g: (FREEZE[g] + "zeta==1\n", {}),
    "a package removed": lambda g: ("\n".join(CI_LISTS[g][1:]) + "\n", {}),
    "no marker accepted": lambda g: (FREEZE[g], {"marker_ok": "false"}),
    "marker_ok empty": lambda g: (FREEZE[g], {"marker_ok": ""}),
    "marker_ok odd": lambda g: (FREEZE[g], {"marker_ok": "maybe"}),
    "marker_ok missing": lambda g: (FREEZE[g], {"marker_ok": None}),
    "no digest for this version": lambda g: (
        FREEZE[g],
        {"digest_ha" if g == "ha" else "digest_ha_minimum": ""},
    ),
    "digest missing for this version": lambda g: (
        FREEZE[g],
        {"digest_ha" if g == "ha" else "digest_ha_minimum": None},
    ),
    "digest of the wrong length": lambda g: (
        FREEZE[g],
        {"digest_ha" if g == "ha" else "digest_ha_minimum": CI_DIGESTS[g][:63]},
    ),
    "digest not hexadecimal": lambda g: (
        FREEZE[g],
        {"digest_ha" if g == "ha" else "digest_ha_minimum": "z" * 64},
    ),
    "the two versions' digests swapped": lambda g: (
        FREEZE[g],
        {"digest_ha": CI_DIGESTS["ha-minimum"], "digest_ha_minimum": CI_DIGESTS["ha"]},
    ),
    "the other version's digest only": lambda g: (
        FREEZE[g],
        {
            "digest_ha" if g == "ha" else "digest_ha_minimum": CI_DIGESTS[
                "ha-minimum" if g == "ha" else "ha"
            ]
        },
    ),
    "an empty list": lambda g: ("", {}),
    "comments only": lambda g: ("# nothing\n\n", {}),
    "an editable install": lambda g: (FREEZE[g] + "-e git+https://example.invalid/x#egg=x\n", {}),
    "a package from a url": lambda g: (FREEZE[g] + "zeta @ https://example.invalid/z.whl\n", {}),
    "a range, not a version": lambda g: (FREEZE[g] + "zeta>=1\n", {}),
    "a name twice with two versions": lambda g: (FREEZE[g] + "Alpha_==9\nalpha==8\n", {}),
    "a name twice, spelt differently": lambda g: (FREEZE[g] + "Gamma_Delta==1\n", {}),
    "unreadable bytes": lambda g: ("alpha==1.0\n\x00\x01 not a list\n", {}),
}


@pytest.mark.parametrize("case", sorted(NOT_THE_SAME))
@pytest.mark.parametrize("group", CI_GROUPS)
def test_any_doubt_about_the_packages_runs_the_tests(group: str, case: str, tmp_path: Path) -> None:
    """The step ends with ``same=false`` and exit 0 — the tests run, the job does not fail there
    — and leaves the part's list for the marker's writer, never a ``confirmed`` file."""
    listing, over = NOT_THE_SAME[case](group)
    select = {**_marker_select(), **over}
    ran, box = _compare(tmp_path, group, LAST_PART, listing, select=select)
    assert ran.code == 0, ran.text
    assert ran.output_text.splitlines() == ["same=false"], case
    written = sorted(p.name for p in (box / ".tmp").iterdir() if p.name != "freeze.txt")
    assert not any(name.startswith("confirmed.") for name in written), case
    assert all(name == f"installed.{group}-{LAST_PART}.txt" for name in written), (case, written)
    for name in written:
        assert not fnmatch.fnmatch(name, "coverage.*")
        assert fnmatch.fnmatch(name, "installed.*.txt")


def test_a_part_that_tests_says_which_packages_differ_from_the_marked_run(tmp_path: Path) -> None:
    ran, _ = _compare(tmp_path, "ha", "1", _changed("ha"))
    assert ran.outputs == {"same": "false"}
    assert "beta" in ran.summary + ran.stderr
    assert "2.0.1" in ran.summary + ran.stderr
    assert "2.0.2" in ran.summary + ran.stderr


def test_a_part_that_tests_writes_the_list_the_marker_is_made_of(tmp_path: Path) -> None:
    ran, box = _compare(tmp_path, "ha-minimum", "core", _changed("ha-minimum"), select={})
    assert ran.outputs == {"same": "false"}
    text = (box / ".tmp/installed.ha-minimum-core.txt").read_text("utf-8")
    lines = text.splitlines()
    assert "# group: ha-minimum" in lines
    assert "# part: core" in lines
    digest = next(line for line in lines if line.startswith("# digest: "))[10:]
    assert digest == _digest_of([x for x in lines if not x.startswith("#")])
    assert not fnmatch.fnmatch("installed.ha-minimum-core.txt", "coverage.*")


@pytest.mark.parametrize("code", [1, 2, 127])
def test_a_freeze_that_fails_runs_the_tests_though_it_printed_the_right_list(
    code: int, tmp_path: Path
) -> None:
    ran, _ = _compare(tmp_path, "ha", LAST_PART, FREEZE["ha"], code=code)
    assert ran.code == 0, ran.text
    assert ran.output_text.splitlines() == ["same=false"]


CRASHES = {
    "an exception": "raise RuntimeError('boom')\n",
    "an exit": "import sys\nsys.exit(3)\n",
    "no output": "pass\n",
    "an output after a failure": "import sys\nprint('same=true')\nsys.exit(1)\n",
    "capital letters": "print('same=TRUE')\n",
    "a syntax error": "def (:\n",
}


@pytest.mark.parametrize("case", sorted(CRASHES))
def test_a_script_that_crashes_or_says_nothing_clear_runs_the_tests(
    case: str, tmp_path: Path
) -> None:
    ran, _ = _compare(tmp_path, "ha", LAST_PART, FREEZE["ha"], script=CRASHES[case])
    assert ran.code == 0, ran.text
    assert ran.output_text.splitlines() == ["same=false"], case


def test_a_missing_script_runs_the_tests(tmp_path: Path) -> None:
    box = _box(tmp_path)
    (box / "scripts/ci_select.py").unlink()
    extra = _fake_uv(box, FREEZE["ha"])
    ran = _run(box, _compare_step(), _ctx(select=_marker_select()), extra=extra)
    assert ran.code == 0, ran.text
    assert ran.output_text.splitlines() == ["same=false"]


# The tests step, run as GitHub runs it. ``python`` is a stand-in: a call of the script goes to the
# real one (its ``split`` answers K/N), and a call of pytest is recorded and, given ``--part`` and
# ``--part-record``, leaves the record where pytest would — whole (``good``), not at all
# (``missing``), or naming the part ``RECORD_PART`` says (a command at the wrong N).
_STAND_IN = f"""#!{sys.executable}
import json, os, sys
args = sys.argv[1:]
if args[:1] == ["scripts/ci_select.py"]:
    os.execv({sys.executable!r}, [{sys.executable!r}, *args])
with open(os.environ["RECORDED"], "a", encoding="utf-8") as f:
    f.write(json.dumps(args) + "\\n")
spec = args[args.index("--part") + 1] if "--part" in args else None
record = next((a.split("=", 1)[1] for a in args if a.startswith("--part-record=")), None)
mode = os.environ.get("RECORD_MODE", "good")
if spec is not None and record is not None and mode != "missing":
    index, count = (int(x) for x in spec.split("/"))
    collected = int(os.environ.get("COLLECTED", "{CI_COLLECTED}"))
    named = spec if mode == "good" else os.environ["RECORD_PART"]
    kept = len(range(index - 1, collected, count))
    with open(record, "w", encoding="utf-8") as f:
        json.dump({{"part": named, "collected": collected, "kept": kept}}, f)
if os.environ["RECORDED_EXIT"] == "0":
    open(".tmp/coverage", "w").close()
sys.exit(int(os.environ["RECORDED_EXIT"]))
"""


def _tests_box(root: Path) -> Path:
    box = _box(root)
    (box / ".tmp").mkdir()
    _tool(box, "python", _STAND_IN)
    return box


def _run_tests_step(
    root: Path,
    step: Mapping[str, Any],
    group: str,
    part: str,
    *,
    code: int = 0,
    mode: str = "good",
    named: str = "",
) -> tuple[_Ran, Path, list[list[str]]]:
    """The tests step in a box of its own; returns the run, the box and pytest's calls."""
    box = _tests_box(root)
    extra = {
        "RECORDED": str(box / "args"),
        "RECORDED_EXIT": str(code),
        "RECORD_MODE": mode,
        "RECORD_PART": named,
    }
    ran = _run(box, step, _ctx(group=group, part=part), extra=extra)
    calls_file = box / "args"
    calls = (
        [json.loads(line) for line in calls_file.read_text("utf-8").splitlines()]
        if calls_file.exists()
        else []
    )
    return ran, box, calls


@pytest.mark.parametrize("group", CI_GROUPS)
@pytest.mark.parametrize("part", ["core", CI_PARTS[1], LAST_PART])
def test_a_failing_test_run_fails_its_step_and_leaves_no_coverage_for_the_gathering(
    group: str, part: str, tmp_path: Path
) -> None:
    """The tests step: the core runs ``tests/core`` with no ``--part``; any other part takes its
    K/N from the script — ``N/N`` for the last — and leaves its record beside its coverage; a
    test run that fails fails the step and leaves no coverage for the gathering."""
    tests = _tests_step(_job("parts"))
    ok, box, calls = _run_tests_step(tmp_path / "ok", tests, group, part)
    assert ok.code == 0, ok.text
    (call,) = calls
    written = sorted(p.name for p in (box / ".tmp").iterdir())
    if part == "core":
        assert written == [f"coverage.{group}-{part}"]
        assert "tests/core" in call
        assert "--part" not in call
        assert not any(a.startswith("--part-record") for a in call)
    else:
        assert written == [f"coverage.{group}-{part}", f"record.{group}-{part}.json"]
        assert "tests/core" not in call
        assert "--ignore=tests/core" in call
        assert call[call.index("--part") + 1] == f"{part}/{len(CI_DEALT)}"
        assert call.count("--part") == 1
        assert f"--part-record=.tmp/record.{group}-{part}.json" in call
        record = json.loads((box / ".tmp" / f"record.{group}-{part}.json").read_text("utf-8"))
        assert record["part"] == f"{part}/{len(CI_DEALT)}"
    bad, other_box, _ = _run_tests_step(tmp_path / "failing", tests, group, part, code=1)
    assert bad.code != 0
    assert not [p for p in (other_box / ".tmp").iterdir() if p.name.startswith("coverage.")]
    upload = _steps_using(_job("parts"), "actions/upload-artifact")[0]
    assert not _wants(upload.get("if"), {}, failed=True)


@pytest.mark.parametrize("part", [CI_BEYOND, "0", "", f"1/{PART_COUNT}", "core2"])
def test_a_part_the_script_does_not_hold_stops_the_tests_step_before_pytest(
    part: str, tmp_path: Path
) -> None:
    """Negative: a matrix entry ``PARTS`` does not hold (one part too many, an empty one) → the
    split refuses, ``set -e`` stops the step, pytest never runs and nothing is left to upload."""
    jobs = (_job("parts"), _tests_yml()["jobs"]["latest-vtherm-api"])
    for index, job in enumerate(jobs):
        ran, box, calls = _run_tests_step(tmp_path / f"job{index}", _tests_step(job), "ha", part)
        assert ran.code != 0, ran.text
        assert calls == []
        assert list((box / ".tmp").iterdir()) == []


def _gathered_from_the_tests_steps(
    root: Path, group: str, edits: Mapping[str, Mapping[str, str]] | None = None
) -> dict[str, str]:
    """Every part's tests step run in its own box; what each leaves — coverage and record — with
    the list its comparison step leaves, as the per-version job downloads them."""
    tests = _tests_step(_job("parts"))
    files: dict[str, str] = {}
    for part in CI_PARTS:
        edit = (edits or {}).get(part, {})
        ran, box, _ = _run_tests_step(
            root / part,
            tests,
            group,
            part,
            mode=edit.get("mode", "good"),
            named=edit.get("named", ""),
        )
        assert ran.code == 0, ran.text
        for path in (box / ".tmp").iterdir():
            files[path.name] = path.read_text("utf-8")
        files[f"installed.{group}-{part}.txt"] = _installed_text(group, part, CI_LISTS[group])
    return files


@pytest.mark.parametrize("group", CI_GROUPS)
def test_the_records_the_tests_steps_leave_pass_the_gathering(group: str, tmp_path: Path) -> None:
    """Positive: every part's tests step at K/N from the script, its record whole → the version
    tested (the floors follow)."""
    files = _gathered_from_the_tests_steps(tmp_path / "parts", group)
    assert sum(name.startswith("record.") for name in files) == len(CI_DEALT)
    failed, outputs, text = _version_job(tmp_path / "job", group, files)
    assert not failed, text
    assert outputs == {"case": "tested"}


@pytest.mark.parametrize(
    "edit",
    [
        pytest.param({"mode": "missing"}, id="the-last-record-missing"),
        pytest.param(
            {"mode": "named", "named": f"{LAST_PART}/{PART_COUNT - 1}"}, id="the-last-record-N-1"
        ),
        pytest.param(
            {"mode": "named", "named": f"{LAST_PART}/{PART_COUNT + 1}"}, id="the-last-record-N+1"
        ),
    ],
)
def test_a_record_missing_or_at_another_n_fails_the_gathering(
    edit: dict[str, str], tmp_path: Path
) -> None:
    """Negative: the last part's tests step leaves no record, or one naming ``N/(N-1)`` (a
    command at one part fewer) or ``N/(N+1)`` → the version fails: never ``tested``, so no floor
    and no marker."""
    assert edit.get("named") != f"{LAST_PART}/{PART_COUNT}"  # not the good record
    files = _gathered_from_the_tests_steps(tmp_path / "parts", "ha", {CI_PARTS[-1]: edit})
    failed, outputs, text = _version_job(tmp_path / "job", "ha", files)
    assert failed, text
    assert outputs.get("case") not in ("tested", "confirmed")
    assert "Traceback" not in text


def _early_check(root: Path, job_id: str, part: str, **edit: str) -> tuple[_Ran, _Ran | None]:
    """An early warning's tests step, then its record's check where its ``if`` lets it run."""
    job = _tests_yml()["jobs"][job_id]
    tests = _tests_step(job)
    ran, box, _ = _run_tests_step(
        root, tests, "ha", part, mode=edit.get("mode", "good"), named=edit.get("named", "")
    )
    check = next(s for s in job["steps"] if CHECK_RECORD in s.get("run", ""))
    if ran.code != 0 or not _wants(check.get("if"), _ctx(part=part)):
        return ran, None
    return ran, _run(box, check, _ctx(part=part), tag="check")


@pytest.mark.parametrize("job_id", ["latest-vtherm-api", "latest-vt"])
@pytest.mark.parametrize("part", ["1", LAST_PART])
def test_an_early_warning_checks_its_own_record(job_id: str, part: str, tmp_path: Path) -> None:
    """Positive: the part's record is good → the tests step and the check pass."""
    ran, check = _early_check(tmp_path, job_id, part)
    assert ran.code == 0, ran.text
    assert check is not None
    assert check.code == 0, check.text


@pytest.mark.parametrize("job_id", ["latest-vtherm-api", "latest-vt"])
def test_an_early_warning_runs_no_check_in_its_core_part(job_id: str, tmp_path: Path) -> None:
    ran, check = _early_check(tmp_path, job_id, "core")
    assert ran.code == 0, ran.text
    assert check is None


@pytest.mark.parametrize("job_id", ["latest-vtherm-api", "latest-vt"])
@pytest.mark.parametrize(
    "edit",
    [
        pytest.param({"mode": "missing"}, id="record-missing"),
        pytest.param(
            {"mode": "named", "named": f"{LAST_PART}/{PART_COUNT - 1}"}, id="record-at-N-1"
        ),
        pytest.param(
            {"mode": "named", "named": f"{LAST_PART}/{PART_COUNT + 1}"}, id="record-at-N+1"
        ),
        pytest.param(
            {"mode": "named", "named": f"{PART_COUNT - 1}/{PART_COUNT}"},
            id="record-of-another-part",
        ),
    ],
)
def test_an_early_warning_whose_record_does_not_hold_fails(
    job_id: str, edit: dict[str, str], tmp_path: Path
) -> None:
    """Negative: the record missing, naming another N or another part → the check fails the
    job."""
    assert edit.get("named", "") != f"{LAST_PART}/{PART_COUNT}"
    ran, check = _early_check(tmp_path, job_id, LAST_PART, **edit)
    assert ran.code == 0, ran.text
    assert check is not None
    assert check.code != 0, check.text


# --- the dashboard's two jobs ---------------------------------------------------------------


@pytest.mark.parametrize("role", ["page", "browser"])
def test_the_page_jobs_skip_every_step_but_the_summary_on_marker_ok_alone(role: str) -> None:
    """The packages come from the lock file with its checksums, part of the tree, so on an
    accepted marker the job says so and skips the rest; anything but ``true`` runs it all."""
    job = _job(role)
    key = f"needs.{_ids()['select']}.outputs.marker_ok"
    summary = _step_running(job, "GITHUB_STEP_SUMMARY")
    for step in job["steps"]:
        for failed in (False, True):
            assert not _wants(step.get("if"), {key: "true"}, failed=failed) or step is summary
        for value in ("false", "", None, "maybe", "0", "yes"):
            assert _wants(step.get("if"), {key: value}) == (step is not summary), (
                step.get("name"),
                value,
            )
    marker = _job("marker")
    expression = _step_running(marker, "ci_select.py write-marker")["env"]["MARKER_OK"]
    assert expression.strip() == f"${{{{ {key} }}}}"  # the very output these jobs skip on


@pytest.mark.parametrize("role", ["page", "browser"])
def test_the_page_jobs_say_which_run_they_rely_on(role: str, tmp_path: Path) -> None:
    box = _box(tmp_path)
    step = _step_running(_job(role), "GITHUB_STEP_SUMMARY")
    context = _ctx(
        select={"marker_ok": "true", "marker_run": MARKER_RUN, "marker_evidence_date": STARTED},
        **{"github.workspace": str(box)},
    )
    ran = _run(box, step, context)
    assert ran.code == 0, ran.text
    assert f"/actions/runs/{MARKER_RUN}" in ran.summary
    assert STARTED in ran.summary


# --- the marker's own output ------------------------------------------------------------------


def test_the_marker_is_written_from_the_output_the_parts_skip_on() -> None:
    """The very output the parts skip their steps on (``marker_ok``) is the one the marker's
    writer is given, so a marker is never made on an accepted marker's say-so alone."""
    key = f"needs.{_ids()['select']}.outputs.marker_ok"
    expression = _step_running(_job("marker"), "ci_select.py write-marker")["env"]["MARKER_OK"]
    assert expression.strip() == f"${{{{ {key} }}}}"
    compare = _compare_step()
    assert str(compare["env"]["MARKER_OK"]).strip() == f"${{{{ {key} }}}}"


# --- the two jobs per version ---------------------------------------------------------------


def _version_job(
    tmp_path: Path,
    group: str,
    files: Mapping[str, str] | None,
    *,
    results: Mapping[str, str | None] | None = None,
    select: Mapping[str, str | None] | None = None,
) -> tuple[bool, dict[str, str], str]:
    """Run the gate and the gathering of a per-version job as GitHub does; returns whether the
    job failed, the gathering's outputs and everything they said."""
    box = _box(tmp_path)
    job = _job("versions")
    folder = box / _steps_using(job, "actions/download-artifact")[0]["with"]["path"]
    if files is not None:
        _put(folder, files)
    context = _ctx(group=group, select=select, results=results)
    gate = _step_running(job, "ci_select.py gate")
    gather = _step_running(job, "ci_select.py gather")
    first = _run(box, gate, context, tag="gate")
    if first.code != 0:
        return True, {}, first.text
    context[f"steps.{gate['id']}.outputs.outcome"] = first.outputs.get("outcome")
    assert _wants(gate.get("if"), {}), "the gate always runs"
    if not _wants(gather.get("if"), context):
        return False, {}, first.text
    second = _run(box, gather, context, tag="gather")
    return second.code != 0, second.outputs, first.text + second.text


def test_the_per_version_job_reads_the_selection_before_anything_else() -> None:
    job = _job("versions")
    steps = job["steps"]
    gate = _step_running(job, "ci_select.py gate")
    assert steps[0]["uses"].startswith("actions/checkout@")
    assert steps.index(gate) == 1
    key = f"steps.{gate['id']}.outputs.outcome"
    for step in steps[2:]:
        assert _wants(
            step.get("if"),
            {
                key: "run",
                f"steps.{_step_running(job, 'ci_select.py gather')['id']}.outputs.case": "tested",
            },
        )
        for outcome in ("documents_only", "documents", "refused", "broken", "", None, "RUN2"):
            assert not _wants(step.get("if"), {key: outcome}), (step.get("name"), outcome)


def test_the_per_version_job_downloads_its_versions_parts_into_a_folder_of_its_own() -> None:
    job = _job("versions")
    (download,) = _steps_using(job, "actions/download-artifact")
    given = download["with"]
    assert given["pattern"] == "coverage-*-${{ matrix.group }}"
    assert given["merge-multiple"] is True
    folder = given["path"]
    assert folder not in ("", ".", ".tmp", ".tmp/")
    gather = _step_running(job, "ci_select.py gather")
    ((_, arguments),) = _invocations(gather["run"])
    assert f"--dir={folder}" in arguments
    # Nothing else writes there: no other download, and no step but the gathering and the
    # coverage's combine names it.
    for step in job["steps"]:
        if step is not download and "uses" in step:
            assert step.get("with", {}).get("path") != folder
    namers = [s for s in job["steps"] if folder in s.get("run", "")]
    assert gather in namers
    assert all("coverage combine" in s["run"] or s is gather for s in namers)
    env = gather["env"]
    select = _ids()["select"]
    for name, output in (
        ("MARKER_OK", "marker_ok"),
        ("MARKER_RUN", "marker_run"),
        ("MARKER_DIGEST_HA", "digest_ha"),
        ("MARKER_DIGEST_HA_MINIMUM", "digest_ha_minimum"),
    ):
        assert str(env[name]).strip() == f"${{{{ needs.{select}.outputs.{output} }}}}", name
    results = {str(v).strip() for k, v in env.items() if k not in MARKER_ENV}
    ids = _ids()
    assert results >= {
        f"${{{{ needs.{ids[r]}.result }}}}" for r in ("parts", "page", "browser")
    } | {"${{ matrix.group }}"}


def test_the_floors_of_each_version_are_checked_only_where_its_parts_all_tested() -> None:
    job = _job("versions")
    gather = _step_running(job, "ci_select.py gather")
    key = f"steps.{gather['id']}.outputs.case"
    gate = _step_running(job, "ci_select.py gate")
    gate_key = f"steps.{gate['id']}.outputs.outcome"
    floors = _step_running(job, "coverage combine")
    assert "floors = {" in floors["run"]
    assert "95.0" in floors["run"]
    assert 'package + "config_flow.py": 100.0' in floors["run"]
    for step in job["steps"]:
        if "uses" in step and step["uses"].startswith("actions/setup-"):
            assert _wants(step.get("if"), {gate_key: "run", key: "tested"})
    for case in ("confirmed", "mixed", "failed", "", None, "TESTED2"):
        assert not _wants(floors["if"], {gate_key: "run", key: case}), case
    assert _wants(floors["if"], {gate_key: "run", key: "tested"})


@pytest.mark.parametrize("group", CI_GROUPS)
def test_a_version_whose_parts_all_tested_goes_on_to_the_floors(group: str, tmp_path: Path) -> None:
    failed, outputs, text = _version_job(tmp_path, group, _tested_files(group))
    assert not failed, text
    assert outputs == {"case": "tested"}


@pytest.mark.parametrize("group", CI_GROUPS)
def test_a_version_whose_parts_all_tested_passes_though_a_marker_was_accepted(
    group: str, tmp_path: Path
) -> None:
    failed, outputs, text = _version_job(
        tmp_path, group, _tested_files(group), select=_marker_select()
    )
    assert not failed, text
    assert outputs == {"case": "tested"}


@pytest.mark.parametrize("group", CI_GROUPS)
def test_a_version_whose_parts_all_confirmed_passes_naming_the_run(
    group: str, tmp_path: Path
) -> None:
    failed, outputs, text = _version_job(
        tmp_path, group, _confirmed_files(group), select=_marker_select()
    )
    assert not failed, text
    assert outputs == {"case": "confirmed"}
    assert MARKER_RUN in text


@pytest.mark.parametrize("group", CI_GROUPS)
def test_a_run_of_documents_only_passes_with_nothing_downloaded(group: str, tmp_path: Path) -> None:
    failed, outputs, text = _version_job(
        tmp_path,
        group,
        None,
        results={"parts": "skipped", "page": "skipped", "browser": "skipped"},
        select={"documents_only": "true", "run": "false"},
    )
    assert not failed, text
    assert outputs == {}


BAD_RESULTS = ("failure", "cancelled", "skipped", "")


@pytest.mark.parametrize("which", ["parts", "page", "browser"])
@pytest.mark.parametrize("result", BAD_RESULTS)
@pytest.mark.parametrize("kind", ["tested", "confirmed"])
def test_a_job_that_did_not_pass_fails_the_version_though_every_parts_files_are_there(
    kind: str, result: str, which: str, tmp_path: Path
) -> None:
    """Artifacts stay with a run across its attempts: after a re-run a part that failed before
    its upload leaves its first attempt's file, and the files alone could pass with the parts
    red. The parts', the page's and the browser's results are read first, in every case."""
    files = _tested_files("ha") if kind == "tested" else _confirmed_files("ha")
    failed, outputs, text = _version_job(
        tmp_path, "ha", files, results={which: result}, select=_marker_select()
    )
    assert failed, text
    assert outputs.get("case") not in ("tested", "confirmed")
    assert "Traceback" not in text


@pytest.mark.parametrize("which", ["parts", "page", "browser"])
def test_a_job_that_did_not_pass_fails_the_version_in_the_mixed_case_too(
    which: str, tmp_path: Path
) -> None:
    files = {
        **_tested_files("ha", CI_PARTS[:-1]),
        **_confirmed_files("ha", CI_PARTS[-1:]),
    }
    failed, _, text = _version_job(
        tmp_path, "ha", files, results={which: "failure"}, select=_marker_select()
    )
    assert failed, text


def _mixed_splits() -> list[tuple[tuple[str, ...], tuple[str, ...]]]:
    """Every way the parts (the core included) can split into the ones that tested and the ones
    that confirmed, each side holding at least one: with two parts and the core, six splits."""
    splits = []
    for size in range(1, len(CI_PARTS)):
        for tested in combinations(CI_PARTS, size):
            splits.append((tested, tuple(p for p in CI_PARTS if p not in tested)))
    return splits


@pytest.mark.parametrize("group", CI_GROUPS)
@pytest.mark.parametrize(
    ("tested", "confirmed"), _mixed_splits(), ids=lambda parts: "+".join(parts) or "-"
)
def test_parts_that_tested_and_parts_that_confirmed_fail_asking_for_a_rerun(
    group: str, tested: tuple[str, ...], confirmed: tuple[str, ...], tmp_path: Path
) -> None:
    """A package released in the seconds while the jobs were starting: a re-run of the failed
    jobs alone would find the same mix, so the message says to re-run all jobs. Every split of
    the parts into the tested and the confirmed — one part tested and the rest confirmed, one
    confirmed and the rest tested, the core on either side — is the mixed case."""
    assert tested
    assert confirmed
    assert sorted(tested + confirmed) == sorted(CI_PARTS)
    files = {**_tested_files(group, tested), **_confirmed_files(group, confirmed)}
    assert files != _tested_files(group)
    assert files != _confirmed_files(group)
    failed, outputs, text = _version_job(tmp_path, group, files, select=_marker_select())
    assert failed
    assert outputs.get("case") == "mixed"
    assert "re-run all jobs" in text


def _without(files: dict[str, str], name: str) -> dict[str, str]:
    return {k: v for k, v in files.items() if k != name}


_LAST = LAST_PART


def _records_at(group: str, count: int) -> dict[str, str]:
    """Every part's record as a command at ``/count`` would leave it, its shares adding up."""
    return {
        f"record.{group}-{part}.json": _part_record_text(
            part, spec=f"{part}/{count}", kept=_kept_of(int(part), count)
        )
        for part in CI_DEALT
    }


def _one_part_short_run(group: str) -> dict[str, str]:
    """The files of a run at one part fewer than ``PARTS`` — the core and every dealt part but
    the last tested, their records at ``K/(N-1)`` — as if the workflow ran at N − 1: the last
    part never ran."""
    files = _tested_files(group, CI_PARTS[:-1])
    files.update({k: v for k, v in _records_at(group, PART_COUNT - 1).items() if k in files})
    return files


def _swapped_records(group: str) -> dict[str, str]:
    """The first and the last dealt part's records, each in the other's file: both whole, their
    shares adding up, the names the wrong way round."""
    first, last = CI_DEALT[0], CI_DEALT[-1]
    files = _tested_files(group)
    one, other = files[f"record.{group}-{first}.json"], files[f"record.{group}-{last}.json"]
    assert one != other  # nothing swapped otherwise
    files[f"record.{group}-{first}.json"], files[f"record.{group}-{last}.json"] = other, one
    return files


WRONG_FILES: dict[str, Any] = {
    "one part fewer tested, the last missing": lambda g: _tested_files(g, CI_PARTS[:-1]),
    "one part fewer confirmed, the last missing": lambda g: _confirmed_files(g, CI_PARTS[:-1]),
    "a run at one part fewer, its files only, tested": _one_part_short_run,
    "every record at N - 1": lambda g: {**_tested_files(g), **_records_at(g, PART_COUNT - 1)},
    "every record at N + 1": lambda g: {**_tested_files(g), **_records_at(g, PART_COUNT + 1)},
    "one record at N + 1": lambda g: {
        **_tested_files(g),
        f"record.{g}-{CI_DEALT[0]}.json": _part_record_text(
            CI_DEALT[0],
            spec=f"{CI_DEALT[0]}/{PART_COUNT + 1}",
            kept=_kept_of(int(CI_DEALT[0]), PART_COUNT + 1),
        ),
    },
    "one record at N - 1": lambda g: {
        **_tested_files(g),
        f"record.{g}-{_LAST}.json": _part_record_text(
            _LAST,
            spec=f"{_LAST}/{PART_COUNT - 1}",
            kept=_kept_of(int(_LAST), PART_COUNT - 1),
        ),
    },
    "two records swapped": _swapped_records,
    "the last record missing": lambda g: _without(_tested_files(g), f"record.{g}-{_LAST}.json"),
    "the first record missing": lambda g: _without(
        _tested_files(g), f"record.{g}-{CI_DEALT[0]}.json"
    ),
    "no record at all": lambda g: {
        k: v for k, v in _tested_files(g).items() if not k.startswith("record.")
    },
    "the last record at N - 1": lambda g: {
        **_tested_files(g),
        f"record.{g}-{_LAST}.json": _part_record_text(_LAST, spec=f"{_LAST}/{PART_COUNT - 1}"),
    },
    "a record of another part": lambda g: {
        **_tested_files(g),
        f"record.{g}-{_LAST}.json": _part_record_text(CI_DEALT[0]),
    },
    "a record that is no JSON": lambda g: {
        **_tested_files(g),
        f"record.{g}-{_LAST}.json": "not json",
    },
    "a record whose kept do not add up": lambda g: {
        **_tested_files(g),
        f"record.{g}-{_LAST}.json": _part_record_text(_LAST, kept=0),
    },
    "a record whose collected differs": lambda g: {
        **_tested_files(g),
        f"record.{g}-{_LAST}.json": _part_record_text(_LAST, collected=CI_COLLECTED + 1),
    },
    "a record beside a confirmed part": lambda g: {
        **_confirmed_files(g),
        f"record.{g}-{_LAST}.json": _part_record_text(_LAST),
    },
    "a record for the core": lambda g: {
        **_tested_files(g),
        f"record.{g}-core.json": _part_record_text(CI_DEALT[0]),
    },
    "a record beyond the count": lambda g: {
        **_tested_files(g),
        f"record.{g}-{CI_BEYOND}.json": _part_record_text(CI_DEALT[0]),
    },
    "a record of the other version": lambda g: {
        **_tested_files(g),
        f"record.{'ha-minimum' if g == 'ha' else 'ha'}-1.json": _part_record_text("1"),
    },
    "no file at all": lambda g: {},
    "a part both tested and confirmed": lambda g: {
        **_tested_files(g),
        f"confirmed.{g}-{CI_DEALT[0]}": _confirmed_text(g, CI_DEALT[0]),
    },
    "a confirmed file naming another run": lambda g: {
        **_confirmed_files(g, CI_PARTS[:-1]),
        f"confirmed.{g}-{_LAST}": _confirmed_text(g, _LAST, run="778"),
    },
    "a confirmed file naming the other version's digest": lambda g: {
        **_confirmed_files(g, CI_PARTS[:-1]),
        f"confirmed.{g}-{_LAST}": _confirmed_text(
            g, _LAST, digest=CI_DIGESTS["ha-minimum" if g == "ha" else "ha"]
        ),
    },
    "a confirmed file that is empty": lambda g: {
        **_confirmed_files(g, CI_PARTS[:-1]),
        f"confirmed.{g}-{_LAST}": "",
    },
    "a confirmed file that is no JSON": lambda g: {
        **_confirmed_files(g, CI_PARTS[:-1]),
        f"confirmed.{g}-{_LAST}": "not json",
    },
    "a confirmed file of another version": lambda g: {
        **_confirmed_files(g, CI_PARTS[:-1]),
        f"confirmed.{g}-{_LAST}": _confirmed_text("ha-minimum" if g == "ha" else "ha", _LAST),
    },
    "a coverage file of the other version": lambda g: {
        **_tested_files(g),
        f"coverage.{'ha-minimum' if g == 'ha' else 'ha'}-1": "coverage data",
    },
    "a list of the other version": lambda g: {
        **_tested_files(g),
        f"installed.{'ha-minimum' if g == 'ha' else 'ha'}-{_LAST}.txt": _installed_text(
            "ha-minimum" if g == "ha" else "ha", _LAST, CI_LISTS["ha"]
        ),
    },
    "a confirmed file of the other version, every part tested": lambda g: {
        **_tested_files(g),
        f"confirmed.{'ha-minimum' if g == 'ha' else 'ha'}-{_LAST}": _confirmed_text(
            "ha-minimum" if g == "ha" else "ha", _LAST
        ),
    },
    "a coverage file of another part": lambda g: {
        **_tested_files(g),
        f"coverage.{g}-{CI_BEYOND}": "data",
    },
    "a list of another part": lambda g: {
        **_tested_files(g),
        f"installed.{g}-{CI_BEYOND}.txt": _installed_text(g, CI_BEYOND, CI_LISTS[g]),
    },
    "a confirmed file of another part": lambda g: {
        **_confirmed_files(g),
        f"confirmed.{g}-x": _confirmed_text(g, "x"),
    },
}


@pytest.mark.parametrize("case", sorted(WRONG_FILES))
@pytest.mark.parametrize("group", CI_GROUPS)
def test_every_wrong_set_of_files_really_differs_from_the_good_ones(group: str, case: str) -> None:
    """With two parts a slice, a "last" and an "N - 1" can coincide with the good set and a case
    then tests nothing: every changed set is asserted to differ from both good ones, the parts
    that tested and the parts that confirmed (their files themselves are tested to pass)."""
    wrong = WRONG_FILES[case](group)
    assert wrong != _tested_files(group), case
    assert wrong != _confirmed_files(group), case


@pytest.mark.parametrize("case", sorted(WRONG_FILES))
@pytest.mark.parametrize("group", CI_GROUPS)
def test_files_that_are_missing_wrong_or_not_this_versions_fail_the_version(
    group: str, case: str, tmp_path: Path
) -> None:
    failed, outputs, text = _version_job(
        tmp_path, group, WRONG_FILES[case](group), select=_marker_select()
    )
    assert failed, (case, text)
    assert outputs.get("case") not in ("tested", "confirmed"), case
    assert "Traceback" not in text


@pytest.mark.parametrize("group", CI_GROUPS)
@pytest.mark.parametrize(
    "select",
    [
        {"marker_ok": "false"},
        {"marker_ok": ""},
        {"marker_ok": None},
        {"marker_ok": "maybe"},
        {"marker_run": ""},
        {"marker_run": "778"},
        {"digest_ha": "", "digest_ha_minimum": ""},
        {"digest_ha": None, "digest_ha_minimum": None},
        {"digest_ha": "0" * 64, "digest_ha_minimum": "0" * 64},
        {"digest_ha": CI_DIGESTS["ha-minimum"], "digest_ha_minimum": CI_DIGESTS["ha"]},
    ],
    ids=lambda s: ",".join(f"{k}={v!r}" for k, v in s.items()),
)
def test_every_parts_confirmed_file_passes_only_with_the_accepted_marker_it_names(
    group: str, select: dict[str, str | None], tmp_path: Path
) -> None:
    failed, outputs, text = _version_job(
        tmp_path, group, _confirmed_files(group), select={**_marker_select(), **select}
    )
    assert failed, text
    assert outputs.get("case") != "confirmed"


@pytest.mark.parametrize("group", CI_GROUPS)
def test_a_missing_folder_of_parts_fails_the_version(group: str, tmp_path: Path) -> None:
    failed, _, text = _version_job(tmp_path, group, None, select=_marker_select())
    assert failed, text


SELECTION_FAILS: dict[str, Any] = {
    "the selection failed": ({"select": "failure"}, dict.fromkeys(SELECT_OUTPUTS)),
    "the selection was cancelled": ({"select": "cancelled"}, dict.fromkeys(SELECT_OUTPUTS)),
    "the selection was skipped": ({"select": "skipped"}, dict.fromkeys(SELECT_OUTPUTS)),
    "the selection failed after printing": ({"select": "failure"}, {}),
    "refused": ({}, {"refused": "true", "run": "false"}),
    "refused and run": ({}, {"refused": "true"}),
    "refused and documents only": (
        {},
        {"refused": "true", "documents_only": "true", "run": "false"},
    ),
    "nothing true": ({}, {"run": "false"}),
    "documents only and run": ({}, {"documents_only": "true"}),
    "all three": ({}, {"documents_only": "true", "refused": "true"}),
    "run empty": ({}, {"run": ""}),
    "run missing": ({}, {"run": None}),
    "run odd": ({}, {"run": "yes"}),
    "everything empty": (
        {},
        dict.fromkeys(("documents_only", "documents", "refused", "run"), ""),
    ),
    # The lane is the fourth output; exactly one of the four is true.
    "the lane and run": ({}, {"documents": "true"}),
    "the lane and documents only": (
        {},
        {"documents": "true", "documents_only": "true", "run": "false"},
    ),
    "the lane and refused": ({}, {"documents": "true", "refused": "true", "run": "false"}),
    "all four": ({}, {"documents": "true", "documents_only": "true", "refused": "true"}),
    "the lane empty": ({}, {"documents": "", "run": "false"}),
    "the lane missing": ({}, {"documents": None, "run": "false"}),
    "the lane odd": ({}, {"documents": "yes", "run": "false"}),
}


@pytest.mark.parametrize("case", sorted(SELECTION_FAILS))
@pytest.mark.parametrize("group", CI_GROUPS)
def test_a_selection_that_failed_or_is_not_one_true_fails_the_version(
    group: str, case: str, tmp_path: Path
) -> None:
    """The job still runs (``if: always()``) and fails: the selection's outputs are exactly one
    ``true`` of ``documents_only``, ``documents``, ``refused``, ``run`` — and ``refused`` is a
    failure."""
    results, select = SELECTION_FAILS[case]
    failed, outputs, text = _version_job(
        tmp_path, group, _tested_files(group), results=results, select=select
    )
    assert failed, (case, text)
    assert outputs == {}


# --- Tests – full set -----------------------------------------------------------------------


def _full_set(
    tmp_path: Path,
    *,
    results: Mapping[str, str | None] | None = None,
    select: Mapping[str, str | None] | None = None,
) -> _Ran:
    box = _box(tmp_path)
    job = _job("full_set")
    context = _ctx(results=results, select=select)
    assert _wants(job["if"], context, failed=True)
    return _run(box, _step_running(job, "ci_select.py verdict"), context)


def test_the_full_set_reads_each_jobs_own_result_and_lists_the_matrix_job() -> None:
    job = _job("full_set")
    ids = _ids()
    step = _step_running(job, "ci_select.py verdict")
    values = {str(v).strip() for v in step["env"].values()}
    for role in ("select", "parts", "page", "browser", "versions"):
        assert f"${{{{ needs.{ids[role]}.result }}}}" in values, role
    for output in ("documents_only", "documents", "refused", "run"):
        assert f"${{{{ needs.{ids['select']}.outputs.{output} }}}}" in values
    assert "${{ needs.documents.result }}" in values  # the lane's job, by its id
    assert ids["versions"] in _needs(job)
    assert job["steps"][0]["uses"].startswith("actions/checkout@")


def test_the_full_set_passes_where_the_run_tested_and_every_job_passed(tmp_path: Path) -> None:
    ran = _full_set(tmp_path)
    assert ran.code == 0, ran.text


@pytest.mark.parametrize(
    "select",
    [
        {"documents_only": "true", "run": "false"},
    ],
)
def test_the_full_set_passes_for_documents_only_whatever_the_skipped_jobs_say(
    select: dict[str, str], tmp_path: Path
) -> None:
    ran = _full_set(
        tmp_path,
        select=select,
        results={
            "parts": "skipped",
            "page": "skipped",
            "browser": "skipped",
            "versions": "success",
        },
    )
    assert ran.code == 0, ran.text


@pytest.mark.parametrize("which", ["parts", "page", "browser", "versions"])
@pytest.mark.parametrize("result", BAD_RESULTS)
def test_the_full_set_fails_unless_each_job_it_judges_is_success(
    which: str, result: str, tmp_path: Path
) -> None:
    """With ``run`` every one of the parts, the page, the browser and the per-version jobs must be
    ``success``; the per-version jobs are one matrix job, whose result is not ``success`` where
    either version's job is not."""
    ran = _full_set(tmp_path, results={which: result})
    assert ran.code != 0, ran.text
    assert "Traceback" not in ran.text


@pytest.mark.parametrize("case", sorted(SELECTION_FAILS))
def test_the_full_set_fails_where_the_selection_failed_or_is_not_one_true(
    case: str, tmp_path: Path
) -> None:
    results, select = SELECTION_FAILS[case]
    ran = _full_set(tmp_path, results=results, select=select)
    assert ran.code != 0, (case, ran.text)
    assert "Traceback" not in ran.text


def test_the_full_set_fails_for_documents_only_where_the_selection_failed(tmp_path: Path) -> None:
    ran = _full_set(
        tmp_path,
        results={"select": "failure"},
        select={"documents_only": "true", "run": "false"},
    )
    assert ran.code != 0, ran.text


# --- the lane for documents alone ---------------------------------------------------------------
#
# Written from the plan's §5.4 and ``CONTRIBUTING.md``, "Checks", not from the workflow: the job's
# id, name, ``needs``, ``if``, time limit, steps, the ``env`` names and the options of ``gate`` and
# ``verdict`` are the ones those fix. What the lane's run must not do is asserted as plainly as
# what it does: it starts no part, no page, no browser, no marker and no early warning, writes and
# uploads nothing, and the required check passes only where the job ``documents`` did.

DOCUMENTS_JOB = "documents"
LANE_NAME = "Documents' tests – not the full set"
LANE_SELECT = {"documents": "true", "run": "false"}  # a lane run's selection
LANE_RESULTS = {"parts": "skipped", "page": "skipped", "browser": "skipped", "documents": "success"}
FOUR_OUTPUTS = ("documents_only", "documents", "refused", "run")
# Every way the four outputs are not exactly one true: two or more true, and none.
NOT_ONE_TRUE: list[tuple[str, ...]] = [
    *(c for size in (2, 3, 4) for c in combinations(FOUR_OUTPUTS, size)),
    (),
]


def _lane() -> dict[str, Any]:
    jobs = _tests_yml()["jobs"]
    assert DOCUMENTS_JOB in jobs, "tests.yml has no job `documents`"
    job: dict[str, Any] = jobs[DOCUMENTS_JOB]
    return job


def _lane_tests_step() -> dict[str, Any]:
    return _step_running(_lane(), "ci_select.py document-tests")


def _only_true(*names: str) -> dict[str, str | None]:
    return {name: "true" if name in names else "false" for name in FOUR_OUTPUTS}


def test_the_lane_job_has_the_name_needs_condition_and_time_limit_the_plan_fixes() -> None:
    job = _lane()
    assert job["name"] == LANE_NAME
    assert job["name"].encode() == b"Documents' tests \xe2\x80\x93 not the full set"  # U+2013
    names = [name for other in _tests_yml()["jobs"].values() for name in _job_names(other)]
    assert names.count(LANE_NAME) == 1
    assert LANE_NAME.replace(DASH, "-") not in names  # a hyphen in the en dash's place
    assert _needs(job) == ["select"]
    assert str(job["if"]).strip() == "needs.select.outputs.documents == 'true'"
    assert job["timeout-minutes"] == 10
    assert job["runs-on"] == _job("parts")["runs-on"]
    assert job.get("permissions", {"contents": "read"}) == {"contents": "read"}
    for key in ("strategy", "outputs", "env", "continue-on-error", "container", "services"):
        assert key not in job, key


def test_the_lane_job_runs_on_the_selections_documents_output_alone() -> None:
    """Exactly ``true`` of the one output, and no status function: where the selection failed or
    was cancelled the job is skipped (and the required check, which always runs, fails)."""
    condition = str(_lane()["if"])
    key = "needs.select.outputs.documents"
    assert set(re.findall(r"needs\.[\w-]+\.[\w.]+", condition)) == {key}
    assert not _STATUS.search(condition)
    assert _wants(condition, {key: "true"})
    for value in ("false", "", "maybe", "1", "yes", "truthy", None):
        assert not _wants(condition, {key: value}), value
    assert not _wants(condition, {key: "true"}, failed=True)  # the selection failed
    assert not _wants(condition, {key: "true"}, cancelled=True)
    others = {
        f"needs.select.outputs.{name}": "true"
        for name in ("documents_only", "refused", "run", "marker_ok")
    }
    assert not _wants(condition, {key: "false", **others})


@pytest.mark.parametrize(
    "select",
    [{}, {"documents_only": "true", "run": "false"}, {"refused": "true", "run": "false"}],
    ids=["run", "pictures only", "refused"],
)
def test_the_lane_job_does_not_run_where_the_selection_chose_anything_else(
    select: dict[str, str],
) -> None:
    assert not _wants(_lane()["if"], _ctx(select=select))
    assert _wants(_lane()["if"], _ctx(select=LANE_SELECT))


def test_the_lane_job_checks_out_sets_up_the_environment_and_runs_one_step_of_tests() -> None:
    steps = _lane()["steps"]
    assert len(steps) == 3
    assert steps[0]["uses"].startswith("actions/checkout@")
    assert steps[1]["uses"] == "./.github/actions/test-env"
    assert steps[1]["with"] == {"group": "ha"}  # the supported version; the pinned VT
    assert steps[2] == _lane_tests_step()
    for step in steps:
        assert "if" not in step, step
        assert not step.get("continue-on-error"), step
        assert "shell" not in step, step  # GitHub's default shell: ``bash -e``


def test_the_lane_step_writes_the_list_into_its_file_summarises_it_and_runs_pytest_on_it() -> None:
    run = _lane_tests_step()["run"]
    assert "${{" not in run
    assert _invocations(run) == [("document-tests", [])]  # the command takes no option
    lines = [line.rstrip() for line in run.splitlines()]
    write = "python scripts/ci_select.py document-tests > .tmp/document-tests.txt"
    read = "mapfile -t tests < .tmp/document-tests.txt"
    pytest_line = 'python -m pytest -q -n auto "${tests[@]}"'
    for line in (write, read, pytest_line):
        assert lines.count(line) == 1, line
    summary = [i for i, line in enumerate(lines) if "GITHUB_STEP_SUMMARY" in line]
    assert summary, "the list is not written into the step's summary"
    assert lines.index(write) < min(summary)
    assert lines.index(write) < lines.index(read) < lines.index(pytest_line)
    assert max(summary) < lines.index(pytest_line)


def test_a_failing_document_tests_command_fails_the_step_and_is_not_hidden() -> None:
    """The command's failure must end the step: no pipe after it (a pipe hides the first
    command's exit code without ``pipefail``), no ``||``, no ``;`` joining it to another command,
    no ``set +e``, nothing wrapped round it."""
    run = _lane_tests_step()["run"]
    rows = [r for r in run.splitlines() if r.startswith("python") and "document-tests" in r]
    assert rows == ["python scripts/ci_select.py document-tests > .tmp/document-tests.txt"]
    for row in run.splitlines():
        assert "||" not in row, row
        assert not re.search(r"\|\s*(?:true|tee|cat|head|sed|:)\b", row), row
    assert not re.search(r"set\s+\+e|\|\|\s*(?:true|:)|\btrap\b", run)


def _lane_run(
    tmp_path: Path, listing: str, *, list_exit: int = 0, pytest_exit: int = 0
) -> tuple[_Ran, list[list[str]], Path]:
    """The lane's tests step run as GitHub runs it (``bash -e``), ``python`` a stand-in that
    writes its arguments down, prints ``listing`` for ``document-tests`` and exits as told."""
    box = _box(tmp_path)
    (box / ".tmp").mkdir()  # the test environment's action makes it
    body = (
        f"#!{sys.executable}\n"
        "import json, os, sys\n"
        "args = sys.argv[1:]\n"
        "with open(os.environ['RECORDED'], 'a', encoding='utf-8') as f:\n"
        "    f.write(json.dumps(args) + '\\n')\n"
        "if args[:2] == ['scripts/ci_select.py', 'document-tests']:\n"
        "    sys.stdout.write(os.environ['LISTING'])\n"
        "    sys.exit(int(os.environ['LIST_EXIT']))\n"
        "sys.exit(int(os.environ['PYTEST_EXIT']))\n"
    )
    for name in ("python", "python3"):
        _tool(box, name, body)
    extra = {
        "RECORDED": str(box / "recorded.jsonl"),
        "LISTING": listing,
        "LIST_EXIT": str(list_exit),
        "PYTEST_EXIT": str(pytest_exit),
    }
    ran = _run(box, _lane_tests_step(), _ctx(), extra=extra)
    return ran, _recorded(box), box


LANE_LIST = (
    "tests/test_docs.py\ntests/test_release.py::test_the_changelog_is_ready_for_the_next_release\n"
)


def test_the_lane_step_runs_pytest_on_exactly_the_list_the_command_printed(tmp_path: Path) -> None:
    ran, calls, box = _lane_run(tmp_path, LANE_LIST)
    assert ran.code == 0, ran.text
    entries = LANE_LIST.split()
    assert calls == [
        ["scripts/ci_select.py", "document-tests"],
        ["-m", "pytest", "-q", "-n", "auto", *entries],
    ]
    assert (box / ".tmp/document-tests.txt").read_text("utf-8") == LANE_LIST
    for entry in entries:
        assert entry in ran.summary, entry


@pytest.mark.parametrize("printed", ["", "tests/test_docs.py\n"], ids=["nothing", "partial"])
def test_a_failed_document_tests_command_runs_no_pytest_and_fails_the_step(
    printed: str, tmp_path: Path
) -> None:
    """The command exits 1 on a bad list (an empty one included): the step fails there, and no
    test is started on what it may have printed."""
    ran, calls, _ = _lane_run(tmp_path, printed, list_exit=1)
    assert ran.code != 0, ran.text
    assert calls == [["scripts/ci_select.py", "document-tests"]]


@pytest.mark.parametrize("code", [1, 2, 5])
def test_a_failing_pytest_fails_the_lane_step(code: int, tmp_path: Path) -> None:
    """A failed test, an interrupted run, no test collected: each ends the step red."""
    ran, calls, _ = _lane_run(tmp_path, LANE_LIST, pytest_exit=code)
    assert ran.code != 0, ran.text
    assert len(calls) == 2


def test_the_lane_job_uploads_nothing_writes_no_marker_measures_nothing_and_has_no_matrix() -> None:
    job = _lane()
    dump = json.dumps(job)
    used = {step["uses"].partition("@")[0] for step in job["steps"] if "uses" in step}
    assert used == {"actions/checkout", "./.github/actions/test-env"}  # no upload, no download
    for word in ("upload-artifact", "download-artifact", "retention-days", "full-set-"):
        assert word not in dump, word
    assert not re.search(r"marker", dump, re.I)  # writes none, reads none
    assert "write-marker" not in dump
    assert not re.search(r"--cov|coverage|--durations|--part\b", dump, re.I)  # no measure, no split
    assert "strategy" not in job
    assert "matrix" not in dump
    assert "no:homeassistant" not in dump  # the shared conftest needs Home Assistant
    assert not re.search(r"github\.token|secrets\.|GH_TOKEN|GITHUB_TOKEN|github-token", dump)
    assert not re.search(r"\bgh\s+api\b|\bcurl\b", dump)  # no network read of its own


def test_no_job_but_the_lane_runs_the_documents_list() -> None:
    for job_id, job in _tests_yml()["jobs"].items():
        if job_id != DOCUMENTS_JOB:
            assert "document-tests" not in _all_runs(job), job_id


def test_the_selection_hands_the_lane_on_as_an_output() -> None:
    job = _job("select")
    step = _step_running(job, "ci_select.py select")
    assert str(job["outputs"]["documents"]).strip() == (
        f"${{{{ steps.{step['id']}.outputs.documents }}}}"
    )


def test_the_full_set_waits_for_the_lane_and_stays_the_required_check() -> None:
    """``full-set`` lists ``documents`` among its needs beside every job it listed, still runs
    always (a skipped lane job is its normal state), and keeps the name the rulesets require."""
    job = _job("full_set")
    ids = _ids()
    assert set(_needs(job)) >= {
        ids[role] for role in ("select", "parts", "page", "browser", "versions")
    } | {DOCUMENTS_JOB}
    assert job["name"] == "Tests – full set"
    assert job["name"].encode() == b"Tests \xe2\x80\x93 full set"
    assert str(job["if"]).strip() == "always()"
    for failed in (False, True):
        assert _wants(job["if"], {}, failed=failed)
    assert "always()" not in str(_lane()["if"])  # the lane's job is skipped unless chosen
    for path in sorted((ROOT / ".github/rulesets").glob("*.json")):
        text = path.read_text("utf-8")
        assert "Documents'" not in text, path.name  # the lane is no required check


def test_the_per_version_gate_and_the_verdict_are_given_the_lane() -> None:
    """``--documents="$DOCUMENTS"`` with ``DOCUMENTS`` from the selection's output, in the gate
    (one step for both versions) and in the verdict; ``--documents-result="$DOCUMENTS_RESULT"``
    from the lane job's result in the verdict alone."""
    output = "${{ needs.select.outputs.documents }}"
    gate = _step_running(_job("versions"), "ci_select.py gate")
    verdict = _step_running(_job("full_set"), "ci_select.py verdict")
    for command, step in (("gate", gate), ("verdict", verdict)):
        ((_, arguments),) = [c for c in _invocations(step["run"]) if c[0] == command]
        assert "--documents=$DOCUMENTS" in arguments, command
        assert _same_expression(step["env"]["DOCUMENTS"]) == output, command
        assert "--documents-only=$DOCUMENTS_ONLY" in arguments, command  # pictures alone, as before
    ((_, arguments),) = [c for c in _invocations(verdict["run"]) if c[0] == "verdict"]
    assert "--documents-result=$DOCUMENTS_RESULT" in arguments
    assert _same_expression(verdict["env"]["DOCUMENTS_RESULT"]) == "${{ needs.documents.result }}"
    ((_, gate_arguments),) = [c for c in _invocations(gate["run"]) if c[0] == "gate"]
    assert not [a for a in gate_arguments if a.startswith("--documents-result")]
    assert "DOCUMENTS_RESULT" not in gate["env"]  # the gate reads the selection, not the lane


@pytest.mark.parametrize("role", ["parts"])
def test_the_jobs_that_test_keep_their_condition_on_run_so_a_lane_run_starts_none(
    role: str,
) -> None:
    job = _job(role)
    assert str(job["if"]).strip() == "needs.select.outputs.run == 'true'"
    assert _needs(job) == ["select"]
    assert not _wants(job["if"], _ctx(select=LANE_SELECT))
    assert not _wants(job["if"], _ctx(select={**LANE_SELECT, "marker_ok": "true"}))
    assert _wants(job["if"], _ctx())  # the whole set still starts it


def test_the_marker_keeps_its_condition_on_run_so_a_lane_run_writes_none() -> None:
    job = _job("marker")
    condition = " ".join(str(job["if"]).split())
    assert "needs.select.outputs.run == 'true'" in condition
    assert _wants(job["if"], _ctx())
    # Whatever the other jobs report, a run of the lane writes no marker.
    for results in (
        {},
        {"parts": "skipped", "page": "skipped", "browser": "skipped", "documents": "success"},
        {"parts": "success", "full_set": "success", "documents": "success"},
    ):
        assert not _wants(job["if"], _ctx(select=LANE_SELECT, results=results)), results


@pytest.mark.parametrize("marker_ok", ["false", "true", ""])
@pytest.mark.parametrize(
    ("event", "base"), [("pull_request", "qas"), ("push", "qas"), ("push", "")]
)
def test_the_comparison_job_does_not_run_in_a_lane_run(
    event: str, base: str, marker_ok: str
) -> None:
    """The early warnings start only where ``run`` is true and a marker was accepted (or into
    ``main``, by hand, on the schedule): a lane run is none of these, so its comparison job — and
    the three early warnings that wait for it — are skipped."""
    job = _job("upstream")
    assert "needs.select.outputs.run == 'true'" in " ".join(str(job["if"]).split())
    context = _ctx(
        select={**LANE_SELECT, "marker_ok": marker_ok},
        **{"github.event_name": event, "github.base_ref": base},
    )
    assert not _wants(job["if"], context)


@pytest.mark.parametrize("name", ["vtherm_api", "vt", "dashboard_sdk"])
def test_no_early_warning_needs_reads_or_waits_for_the_lane(name: str) -> None:
    job = _tests_yml()["jobs"][_early_ids()[name]]
    upstream = _ids()["upstream"]
    assert _needs(job) == [upstream]
    assert DOCUMENTS_JOB not in _needs(job)
    assert not re.search(r"needs\.documents|outputs\.documents\b|document-tests", json.dumps(job))
    # With the comparison job skipped (what a lane run gives) the warning is skipped too.
    key = f"needs.{upstream}.outputs.{name}"
    assert not _wants(job["if"], {key: None, f"needs.{upstream}.result": "skipped"})


@pytest.mark.parametrize("role", ["select", "parts", "upstream"])
def test_no_job_that_decides_what_runs_waits_for_the_lane(role: str) -> None:
    assert DOCUMENTS_JOB not in _needs(_job(role))


def test_only_the_lanes_own_condition_reads_the_documents_output() -> None:
    readers = [
        job_id
        for job_id, job in _tests_yml()["jobs"].items()
        if re.search(r"outputs\.documents\b", str(job.get("if", "")))
    ]
    assert readers == [DOCUMENTS_JOB]


@pytest.mark.parametrize(("event", "base"), [("pull_request", "qas"), ("push", "qas")])
def test_a_lane_run_starts_exactly_the_selection_the_lane_and_the_two_required_jobs(
    event: str, base: str
) -> None:
    """Every job's own condition, read as GitHub reads it, for the selection of a lane run: the
    four that start are the selection, the lane's job, the per-version jobs (which pass at once)
    and the required check. The parts, the marker, the comparison and the early warnings do
    not."""
    ids = _ids()
    context = _ctx(
        select=LANE_SELECT,
        results=LANE_RESULTS,
        **{"github.event_name": event, "github.base_ref": base, "needs.upstream.result": "skipped"},
    )
    started = {
        job_id for job_id, job in _tests_yml()["jobs"].items() if _wants(job.get("if"), context)
    }
    assert started == {ids["select"], DOCUMENTS_JOB, ids["versions"], ids["full_set"]}


# The selection's outputs as a lane run, a run of pictures alone and the whole set differ in
# exactly one of the four: the verdict passes the lane only where its job passed.


def test_the_full_set_passes_for_the_lane_where_its_job_passed(tmp_path: Path) -> None:
    ran = _full_set(tmp_path, select=LANE_SELECT, results=LANE_RESULTS)
    assert ran.code == 0, ran.text
    assert "the documents' tests passed" in ran.text
    assert "the full set did not run" in ran.text


@pytest.mark.parametrize(
    "result", ["failure", "cancelled", "skipped", "", None, "Success"], ids=repr
)
def test_the_full_set_fails_for_the_lane_unless_its_job_reports_success(
    result: str | None, tmp_path: Path
) -> None:
    """Only ``success``, as GitHub spells it, passes: a lane job that failed, was cancelled,
    was skipped (the selection said lane and the job did not run) or has no result is a failure
    that names the documents' tests."""
    ran = _full_set(tmp_path, select=LANE_SELECT, results={**LANE_RESULTS, "documents": result})
    assert ran.code != 0, ran.text
    assert "documents' tests" in ran.text
    assert "Traceback" not in ran.text


def test_the_full_set_fails_for_the_lane_where_the_selection_failed(tmp_path: Path) -> None:
    ran = _full_set(tmp_path, select=LANE_SELECT, results={**LANE_RESULTS, "select": "failure"})
    assert ran.code != 0, ran.text


@pytest.mark.parametrize("true", NOT_ONE_TRUE, ids=lambda t: "+".join(t) or "none")
def test_the_full_set_fails_where_the_four_outputs_are_not_exactly_one_true(
    true: tuple[str, ...], tmp_path: Path
) -> None:
    """Each pair of the four (and every larger set, and none) fails — the lane's job having
    passed does not make it pass."""
    ran = _full_set(tmp_path, select=_only_true(*true), results=LANE_RESULTS)
    assert ran.code != 0, (true, ran.text)
    assert "Traceback" not in ran.text


def test_the_full_set_fails_for_a_refusal_whatever_the_lane_says(tmp_path: Path) -> None:
    ran = _full_set(tmp_path, select={"refused": "true", "run": "false"}, results=LANE_RESULTS)
    assert ran.code != 0, ran.text


@pytest.mark.parametrize("which", ["parts", "page", "browser", "versions"])
@pytest.mark.parametrize("result", BAD_RESULTS)
def test_a_whole_run_with_one_job_not_success_fails_though_the_lane_job_says_success(
    which: str, result: str, tmp_path: Path
) -> None:
    ran = _full_set(tmp_path, results={which: result, "documents": "success"})
    assert ran.code != 0, ran.text


@pytest.mark.parametrize("lane", ["skipped", "success", "failure", "cancelled", ""])
def test_a_whole_run_does_not_read_the_lane_jobs_result(lane: str, tmp_path: Path) -> None:
    """With ``run`` every job but the lane's decides; the lane's job is skipped there (and its
    result, whatever it says, is not read)."""
    ran = _full_set(tmp_path, results={"documents": lane})
    assert ran.code == 0, ran.text


def test_pictures_alone_still_pass_with_the_lane_job_skipped(tmp_path: Path) -> None:
    ran = _full_set(
        tmp_path,
        select={"documents_only": "true", "run": "false"},
        results={"parts": "skipped", "page": "skipped", "browser": "skipped"},
    )
    assert ran.code == 0, ran.text
    assert "documents' tests passed" not in ran.text  # pictures alone ran no test


def _gate(tmp_path: Path, select: Mapping[str, str | None]) -> _Ran:
    box = _box(tmp_path)
    return _run(box, _step_running(_job("versions"), "ci_select.py gate"), _ctx(select=select))


def test_the_gate_names_the_lane_and_passes_it(tmp_path: Path) -> None:
    ran = _gate(tmp_path, LANE_SELECT)
    assert ran.code == 0, ran.text
    assert ran.outputs == {"outcome": "documents"}


@pytest.mark.parametrize("true", NOT_ONE_TRUE, ids=lambda t: "+".join(t) or "none")
def test_the_gate_fails_where_the_four_outputs_are_not_exactly_one_true(
    true: tuple[str, ...], tmp_path: Path
) -> None:
    ran = _gate(tmp_path, _only_true(*true))
    assert ran.code != 0, (true, ran.text)
    assert ran.outputs.get("outcome") not in ("run", "documents", "documents_only")


@pytest.mark.parametrize("group", CI_GROUPS)
def test_a_lane_run_passes_each_version_with_nothing_downloaded(group: str, tmp_path: Path) -> None:
    failed, outputs, text = _version_job(
        tmp_path, group, None, results=LANE_RESULTS, select=LANE_SELECT
    )
    assert not failed, text
    assert outputs == {}  # no gathering, no floors, no coverage


@pytest.mark.parametrize("group", CI_GROUPS)
def test_a_lane_run_with_files_left_by_an_earlier_attempt_still_gathers_nothing(
    group: str, tmp_path: Path
) -> None:
    """Artifacts stay with a run across its attempts: even where earlier parts' files are in the
    folder the lane's gate hands on nothing and the floors are not read."""
    failed, outputs, text = _version_job(
        tmp_path, group, _tested_files(group), results=LANE_RESULTS, select=LANE_SELECT
    )
    assert not failed, text
    assert outputs == {}


# --- Full set passed ------------------------------------------------------------------------


def _marker_step() -> dict[str, Any]:
    return _step_running(_job("marker"), "ci_select.py write-marker")


def _write_marker(
    tmp_path: Path,
    files: Mapping[str, str],
    *,
    results: Mapping[str, str | None] | None = None,
    select: Mapping[str, str | None] | None = None,
) -> tuple[_Ran, Path]:
    box = _box(tmp_path)
    job = _job("marker")
    (download,) = _steps_using(job, "actions/download-artifact")
    _put(box / download["with"]["path"], files)
    context = _ctx(
        results=results,
        select=select,
        **{
            f"steps.{_tree_id(job)}.outputs.tree": CI_TREE,
            "github.sha": CI_COMMIT,
            "github.run_id": "9001",
            "github.run_attempt": "1",
            "github.event_name": "pull_request",
        },
    )
    ran = _run(box, _marker_step(), context)
    return ran, box


def _both_tested() -> dict[str, str]:
    return {**_tested_files("ha"), **_tested_files("ha-minimum")}


def _marker_path(box: Path) -> Path:
    ((_, arguments),) = _invocations(_marker_step()["run"])
    return box / dict(a[2:].split("=", 1) for a in arguments)["out"]


def test_the_marker_job_waits_for_nothing_but_the_jobs_it_judges() -> None:
    job = _job("marker")
    ids = _ids()
    assert not {ids["upstream"], *_early_ids().values()} & set(_needs(job))
    assert "validate" not in json.dumps(job).lower()
    base = _ctx()
    assert _wants(job["if"], base)
    for role, result in (
        ("parts", "failure"),
        ("parts", "skipped"),
        ("parts", ""),
        ("full_set", "failure"),
        ("full_set", "skipped"),
        ("full_set", ""),
    ):
        assert not _wants(job["if"], _ctx(results={role: result})), (role, result)
    for output in ({"run": "false", "documents_only": "true"}, {"run": "false", "refused": "true"}):
        assert not _wants(job["if"], _ctx(select=output)), output
    assert not _wants(job["if"], _ctx(select={"run": ""}))


def test_the_marker_job_downloads_every_part_of_both_versions_into_a_folder_of_its_own() -> None:
    job = _job("marker")
    (download,) = _steps_using(job, "actions/download-artifact")
    assert download["with"]["pattern"] == "coverage-*"
    assert download["with"]["merge-multiple"] is True
    folder = download["with"]["path"]
    assert folder not in ("", ".", ".tmp", ".tmp/")
    ((_, arguments),) = _invocations(_marker_step()["run"])
    assert f"--dir={folder}" in arguments
    # The per-version jobs' folder is a different one: the two never meet.
    other = _steps_using(_job("versions"), "actions/download-artifact")[0]["with"]["path"]
    assert other != folder


def test_the_marker_is_uploaded_under_the_trees_name_for_seven_days() -> None:
    job = _job("marker")
    (upload,) = _steps_using(job, "actions/upload-artifact")
    given = upload["with"]
    assert given["name"] == f"full-set-${{{{ steps.{_tree_id(job)}.outputs.tree }}}}"
    assert given["retention-days"] == 7
    assert given["overwrite"] is True
    assert given["if-no-files-found"] == "error"
    ((_, arguments),) = _invocations(_marker_step()["run"])
    assert given["path"].strip() == dict(a[2:].split("=", 1) for a in arguments)["out"]
    key = f"steps.{_marker_step()['id']}.outputs.written"
    assert _wants(upload["if"], {key: "true"})
    for value in ("false", "", None, "TRUEISH", "no"):
        assert not _wants(upload["if"], {key: value}), value


def test_the_marker_is_written_where_every_python_job_tested_and_passed(tmp_path: Path) -> None:
    ran, box = _write_marker(tmp_path, _both_tested())
    assert ran.code == 0, ran.text
    assert ran.outputs == {"written": "true"}
    marker = json.loads(_marker_path(box).read_text("utf-8"))
    assert marker["version"] == 1
    assert marker["tree"] == CI_TREE
    assert marker["commit"] == CI_COMMIT
    assert marker["run_id"] == 9001
    assert marker["run_attempt"] == 1
    assert marker["event"] == "pull_request"
    assert marker["created"] == STARTED
    assert marker["evidence_date"] == STARTED
    assert set(marker["groups"]) == set(CI_GROUPS)
    for group in CI_GROUPS:
        assert marker["groups"][group] == {
            "digest": CI_DIGESTS[group],
            "packages": sorted(CI_LISTS[group]),
        }
    assert "constraint" not in json.dumps(marker).lower()
    assert set(marker) == {
        "version",
        "tree",
        "commit",
        "run_id",
        "run_attempt",
        "event",
        "created",
        "evidence_date",
        "groups",
    }


def test_the_evidence_date_of_a_marker_made_on_an_accepted_one_is_the_accepted_ones(
    tmp_path: Path,
) -> None:
    """Beside an accepted marker the new one carries that marker's date, so the 7 days (counted
    from the evidence) never begin anew for what was only confirmed; the Python jobs all
    tested."""
    select = {
        "marker_ok": "true",
        "marker_run": MARKER_RUN,
        "marker_evidence_date": "2026-12-18T08:00:00Z",
    }
    ran, box = _write_marker(tmp_path, _both_tested(), select=select)
    assert ran.outputs == {"written": "true"}
    marker = json.loads(_marker_path(box).read_text("utf-8"))
    assert marker["evidence_date"] == "2026-12-18T08:00:00Z"
    assert marker["created"] == STARTED


NO_MARKER = {
    "a part confirmed": lambda: {
        **{
            k: v
            for k, v in _both_tested().items()
            if k
            not in (
                f"coverage.ha-{_LAST}",
                f"installed.ha-{_LAST}.txt",
                f"record.ha-{_LAST}.json",
            )
        },
        **_confirmed_files("ha", (_LAST,)),
    },
    "a confirmed file beside a part that tested": lambda: {
        **_both_tested(),
        **_confirmed_files("ha-minimum", (_LAST,)),
    },
    "a whole version confirmed": lambda: {**_confirmed_files("ha"), **_tested_files("ha-minimum")},
    "everything confirmed": lambda: {**_confirmed_files("ha"), **_confirmed_files("ha-minimum")},
    "a list missing": lambda: _without(_both_tested(), f"installed.ha-{CI_DEALT[0]}.txt"),
    "a part missing": lambda: {
        **_tested_files("ha"),
        **_tested_files("ha-minimum", CI_PARTS[:-1]),
    },
    "the last part's record missing": lambda: _without(
        _both_tested(), f"record.ha-minimum-{_LAST}.json"
    ),
    "the files of a run at N - 1 in one version": lambda: {
        **_tested_files("ha"),
        **_one_part_short_run("ha-minimum"),
    },
    "every record at N - 1": lambda: {**_both_tested(), **_records_at("ha", PART_COUNT - 1)},
    "every record at N + 1": lambda: {
        **_both_tested(),
        **_records_at("ha-minimum", PART_COUNT + 1),
    },
    "two records swapped": lambda: {**_both_tested(), **_swapped_records("ha")},
    "the kept not adding up": lambda: {
        **_both_tested(),
        f"record.ha-{_LAST}.json": _part_record_text(
            _LAST, kept=_kept_of(int(_LAST), PART_COUNT) + 1
        ),
    },
    "a record that is cut": lambda: {**_both_tested(), f"record.ha-{CI_DEALT[0]}.json": "{"},
    "no file at all": lambda: {},
    "a list that is empty": lambda: {**_both_tested(), f"installed.ha-{CI_DEALT[0]}.txt": ""},
    "a list whose digest is not its own": lambda: {
        **_both_tested(),
        f"installed.ha-{CI_DEALT[0]}.txt": _installed_text(
            "ha", CI_DEALT[0], CI_LISTS["ha"], digest="0" * 64
        ),
    },
    "a version whose parts disagree": lambda: {
        **_both_tested(),
        f"installed.ha-{_LAST}.txt": _installed_text("ha", _LAST, [*CI_LISTS["ha"], "zeta==1"]),
    },
    "the other version's list in a part": lambda: {
        **_both_tested(),
        f"installed.ha-minimum-{_LAST}.txt": _installed_text("ha-minimum", _LAST, CI_LISTS["ha"]),
    },
    "a list in the wrong group": lambda: {
        **_both_tested(),
        f"installed.ha-{_LAST}.txt": _installed_text("ha-minimum", _LAST, CI_LISTS["ha"]),
    },
}


@pytest.mark.parametrize("case", sorted(NO_MARKER))
def test_every_no_marker_case_really_differs_from_the_good_files(case: str) -> None:
    """With two parts "the last" and "N - 1" can coincide with the good set: every case is
    asserted to change the files the marker's writer gets (the good ones pass, tested above)."""
    assert NO_MARKER[case]() != _both_tested(), case


@pytest.mark.parametrize("case", sorted(NO_MARKER))
def test_no_marker_is_written_where_any_job_confirmed_or_a_digest_differs(
    case: str, tmp_path: Path
) -> None:
    """Any doubt writes none: a cost, never a failure (exit 0), and the upload is skipped."""
    ran, box = _write_marker(tmp_path, NO_MARKER[case]())
    assert ran.code == 0, (case, ran.text)
    assert ran.outputs == {"written": "false"}, case
    assert not _marker_path(box).exists(), case
    assert "Traceback" not in ran.text


@pytest.mark.parametrize("which", ["parts", "page", "browser", "versions", "full_set"])
@pytest.mark.parametrize("result", BAD_RESULTS)
def test_no_marker_is_written_where_a_job_did_not_pass(
    which: str, result: str, tmp_path: Path
) -> None:
    ran, box = _write_marker(tmp_path, _both_tested(), results={which: result})
    assert ran.code == 0, ran.text
    assert ran.outputs == {"written": "false"}
    assert not _marker_path(box).exists()


def test_no_marker_is_written_on_an_accepted_one_without_its_evidence_date(tmp_path: Path) -> None:
    select = {"marker_ok": "true", "marker_run": MARKER_RUN, "marker_evidence_date": ""}
    ran, box = _write_marker(tmp_path, _both_tested(), select=select)
    assert ran.code == 0, ran.text
    assert ran.outputs == {"written": "false"}
    assert not _marker_path(box).exists()


# --- the early warnings ---------------------------------------------------------------------


def test_the_comparison_job_names_the_events_the_early_warnings_run_on() -> None:
    """Each early warning runs where its newest differs from its pin, on a pull request into
    ``main``, on a run that accepted a marker and by hand; every one on the schedule (the script
    prints them all ``true`` then). The comparison job runs on those events and no other."""
    job = _job("upstream")
    ids = _ids()
    key = f"needs.{ids['select']}.outputs"

    def runs(
        event: str,
        base: str = "",
        marker_ok: str = "false",
        run: str | None = "true",
        selection: str = "success",
        cancelled: bool = False,
    ) -> bool:
        context = _ctx(
            select={"run": run, "marker_ok": marker_ok},
            results={"select": selection},
            **{"github.event_name": event, "github.base_ref": base},
        )
        return _wants(job["if"], context, cancelled=cancelled)

    assert runs("schedule")
    assert runs("workflow_dispatch")
    assert runs("pull_request", "main")
    assert runs("pull_request", "qas", marker_ok="true")
    assert runs("push", marker_ok="true")
    assert not runs("pull_request", "qas")
    assert not runs("push")
    assert not runs("pull_request", "main", run="")
    assert not runs("pull_request", "main", run="false")  # a refusal, documents only
    # On the schedule and by hand it runs whatever became of the selection, so "every one on the
    # schedule" holds where the selection failed too.
    for selection in ("failure", "skipped", "cancelled"):
        assert runs("schedule", run=None, selection=selection), selection
        assert runs("workflow_dispatch", run=None, selection=selection), selection
        assert runs("schedule", run="false", selection=selection), selection
        # The other two cases need a selection that ran through.
        assert not runs("pull_request", "main", selection=selection), selection
        assert not runs("push", marker_ok="true", selection=selection), selection
    # A run cancelled runs none of it.
    assert not runs("schedule", cancelled=True)
    assert not runs("workflow_dispatch", cancelled=True)
    assert key + ".run" in job["if"]
    assert "!cancelled()" in job["if"]
    assert f"needs.{ids['select']}.result" in job["if"]


def test_the_comparison_fetches_into_the_files_the_script_reads() -> None:
    job = _job("upstream")
    fetch = next(s for s in job["steps"] if "pypi.org" in s.get("run", ""))
    compare = _step_running(job, "ci_select.py compare-upstream")
    ((_, arguments),) = _invocations(compare["run"])
    given = dict(a[2:].split("=", 1) for a in arguments)
    assert given["pypi"] in fetch["run"]
    assert given["newest"] in fetch["run"]
    assert set(given) == EXPECTED_OPTIONS["compare-upstream"]
    for option in ("pyproject", "action", "lock", "dashboard-script"):
        assert (ROOT / given[option]).is_file(), option
    assert fetch.get("continue-on-error") is True  # a failed fetch is a difference: it runs
    select = _ids()["select"]
    expected = {
        "EVENT": "${{ github.event_name }}",
        "MARKER_OK": f"${{{{ needs.{select}.outputs.marker_ok }}}}",
        "MODE": "${{ inputs.early_warnings }}",
    }
    for name, value in expected.items():
        assert str(compare["env"][name]).strip() == value
    for name in ("pypi.org", "releases/latest", "dist-tags.latest"):
        assert name in fetch["run"], name
    # The keys the script looks for: one misspelt would run that early warning every time.
    joined = re.sub(r"\\\n\s*", " ", fetch["run"])
    written = re.search(r"jq -n .*'\{([^}]*)\}'", joined)
    assert written is not None
    keys = [pair.split(":")[0].strip().strip('"') for pair in written[1].split(",")]
    assert keys == [name for name in _ci_select_script().UPSTREAM if name != "vtherm-api"]
    assert set(job["outputs"]) == set(_early_ids())
    for name, value in job["outputs"].items():
        assert str(value).strip() == f"${{{{ steps.{compare['id']}.outputs.{name} }}}}"


def _check_early_warning_condition(job: Mapping[str, Any], output: str) -> None:
    """The early warning's own output of the comparison job, or the comparison failing; no event
    and no branch named here — the comparison job names them."""
    upstream = _ids()["upstream"]
    assert _needs(job) == [upstream]
    condition = str(job["if"])
    assert set(re.findall(r"needs\.[\w-]+\.[\w.]+", condition)) == {
        f"needs.{upstream}.outputs.{output}",
        f"needs.{upstream}.result",
    }
    assert not re.search(
        r"github\.(?:event_name|ref|base_ref|head_ref)|\bqas\b|\bmain\b", condition
    )
    key, result = f"needs.{upstream}.outputs.{output}", f"needs.{upstream}.result"
    assert _wants(condition, {key: "true", result: "success"})
    assert not _wants(condition, {key: "false", result: "success"})
    assert _wants(condition, {key: None, result: "failure"})  # the comparison failed: it runs
    assert _wants(condition, {key: "false", result: "failure"})
    # A job cut short (its time limit) is a doubt too: its early warning runs.
    assert _wants(condition, {key: None, result: "cancelled"})
    assert _wants(condition, {key: "false", result: "cancelled"})
    assert not _wants(condition, {key: None, result: "skipped"})  # no comparison: no warning
    # Where the whole run was cancelled nothing starts.
    assert not _wants(condition, {key: "true", result: "success"}, cancelled=True)
    assert not _wants(condition, {key: None, result: "failure"}, cancelled=True)


@pytest.mark.parametrize("output", ["vtherm_api", "vt", "dashboard_sdk"])
def test_each_early_warning_waits_for_its_own_output_and_a_failed_comparison(output: str) -> None:
    job = _tests_yml()["jobs"][_early_ids()[output]]
    _check_early_warning_condition(job, output)
    # Never counted: no required job nor the marker lists it (checked above); nor does it block.
    assert "permissions" not in job or job["permissions"] == {"contents": "read"}


def test_the_early_warnings_run_the_same_parts_and_check_types_as_before() -> None:
    """The two early warnings that run every test run the full set's parts, which are the
    script's ``PARTS``; each checks its own record after its tests (no gathering job sums them,
    and they gate nothing)."""
    jobs = _tests_yml()["jobs"]
    parts = _job("parts")["strategy"]["matrix"]["part"]
    assert parts == list(_ci_select_script().PARTS)
    for name in ("vtherm_api", "vt"):
        job = jobs[_early_ids()[name]]
        assert job["strategy"]["matrix"]["part"] == parts
        assert any(s.get("run", "").strip() == "mypy" for s in job["steps"])
        (check,) = [s for s in job["steps"] if "ci_select.py check-record" in s.get("run", "")]
        assert not _wants(check.get("if"), {"matrix.part": "core"})
        for part in parts[1:]:
            assert _wants(check.get("if"), {"matrix.part": part}), part
        assert not _wants(check.get("if"), {"matrix.part": parts[-1]}, failed=True)
        assert not check.get("continue-on-error")
    sdk = jobs[_early_ids()["dashboard_sdk"]]
    assert any("npm test" in s.get("run", "") for s in sdk["steps"])
    assert any("npm run build" in s.get("run", "") for s in sdk["steps"])


def _part_template(count: int) -> str:
    shown = f"format('part {{0}} of {count}', matrix.part)"
    return f"${{{{ matrix.part == 'core' && 'core' || {shown} }}}}"


def test_the_checks_are_named_as_the_plan_fixes() -> None:
    """The plan's §5.4: the names GitHub reports, byte for byte (the en dash U+2013 included),
    the parts' and the early warnings' counting the parts as ``PARTS`` does."""
    jobs = _tests_yml()["jobs"]
    ids = _ids()
    template = _part_template(PART_COUNT)
    assert jobs[ids["select"]]["name"] == "What to run"
    assert jobs[ids["page"]]["name"] == "The dashboard's tiles"
    assert jobs[ids["browser"]]["name"] == "The dashboard's tiles in a browser"
    parts = jobs[ids["parts"]]
    assert parts["name"] == f"${{{{ matrix.label }}}} {DASH} {template}"
    labels = {e["group"]: e["label"] for e in parts["strategy"]["matrix"]["include"]}
    assert labels == {
        "ha": "Supported Home Assistant",
        "ha-minimum": "Oldest supported Home Assistant",
    }
    rendered = [
        f"{label} {DASH} " + ("core" if part == "core" else f"part {part} of {PART_COUNT}")
        for label in labels.values()
        for part in parts["strategy"]["matrix"]["part"]
    ]
    assert f"Supported Home Assistant {DASH} part 1 of {PART_COUNT}" in rendered
    assert f"Oldest supported Home Assistant {DASH} core" in rendered
    assert len(rendered) == len(set(rendered)) == 2 * len(CI_PARTS)
    assert jobs[DOCUMENTS_JOB]["name"] == f"Documents' tests {DASH} not the full set"
    assert _job_names(jobs[ids["versions"]]) == [
        f"Parts and floors {DASH} supported Home Assistant version",
        f"Parts and floors {DASH} oldest supported Home Assistant version",
    ]
    assert jobs[ids["full_set"]]["name"] == f"Tests {DASH} full set"
    assert jobs[ids["marker"]]["name"] == "Full set passed"
    assert jobs[ids["upstream"]]["name"] == "Newer releases upstream?"
    early = _early_ids()
    assert jobs[early["vtherm_api"]]["name"] == (
        f"Early warning {DASH} newest vtherm_api {DASH} {template}"
    )
    assert jobs[early["vt"]]["name"] == (
        f"Early warning {DASH} newest Versatile Thermostat {DASH} {template}"
    )
    assert jobs[early["dashboard_sdk"]]["name"] == (
        f"Early warning {DASH} newest VTherm Dashboard SDK"
    )
    # Each name is the name of one job: no check reported twice, none under a hyphen.
    names = [name for job in jobs.values() for name in _job_names(job)]
    assert not any(" - " in name for name in names), names


def test_the_workflows_jobs_are_exactly_the_ones_the_plan_names() -> None:
    """The jobs of ``tests.yml``: the selection, the parts, the dashboard's tiles and their browser
    tests, the documents' lane, the per-version jobs, the required check, the marker, the
    comparison and the three early warnings — and no other."""
    jobs = _tests_yml()["jobs"]
    ids = _ids()
    assert set(jobs) == {
        ids["select"],
        ids["parts"],
        ids["page"],
        ids["browser"],
        DOCUMENTS_JOB,
        ids["versions"],
        ids["full_set"],
        ids["marker"],
        ids["upstream"],
        "latest-vtherm-api",
        "latest-vt",
        "latest-dashboard-sdk",
    }
    assert set(_needs(jobs[ids["full_set"]])) == {
        ids["select"],
        ids["parts"],
        ids["page"],
        ids["browser"],
        DOCUMENTS_JOB,
        ids["versions"],
    }


def test_hacs_json_names_the_zip_the_release_workflow_builds() -> None:
    """``hacs.json``'s ``filename`` is the file the release workflow uploads (a name HACS would
    ask for and the release does not hold is an error at every install)."""
    hacs = _load(ROOT / "hacs.json")
    text = (ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8")
    assert hacs["filename"] in text
    assert text.count(hacs["filename"]) >= 1
    assert hacs["filename"] == _release_script().PACKAGE


# --- the rulesets, validate.yml and release.yml ---------------------------------------------


def _jobs_that_always_run() -> set[str]:
    return {
        name
        for job in _tests_yml()["jobs"].values()
        if str(job.get("if", "")).strip() == "always()"
        for name in _job_names(job)
    }


def test_every_required_check_is_the_name_of_a_job_that_always_runs() -> None:
    """Each ``context`` of every ruleset is, byte for byte (the en dash included), the name of a
    job of ``tests.yml`` that has ``if: always()`` — a skipped required job counts as passed —
    with ``integration_id`` 15368, GitHub Actions."""
    names = _jobs_that_always_run()
    assert {FULL_SET, *VERSION_LABELS} <= names
    contexts: list[str] = []
    for path in sorted((ROOT / ".github/rulesets").glob("*.json")):
        for rule in json.loads(path.read_text("utf-8"))["rules"]:
            if rule["type"] != "required_status_checks":
                continue
            checks = rule["parameters"]["required_status_checks"]
            assert checks, path.name
            for check in checks:
                assert check["integration_id"] == GITHUB_ACTIONS_APP, (path.name, check)
                assert check["context"] in names, (path.name, check["context"])
                assert check["context"].encode() in {n.encode() for n in names}
                contexts.append(check["context"])
    assert contexts
    assert "Tests - full set" not in names  # a hyphen is not the en dash


def test_the_rulesets_require_the_full_set_alone_and_no_per_version_job() -> None:
    """The one required check of ``qas`` and ``main`` is ``Tests – full set``, from GitHub
    Actions (15368), and nothing else — the two per-version jobs, under their old names or their
    new ones, are required by no ruleset, so renaming them blocks no merge."""
    rulesets = {path.name: path for path in (ROOT / ".github/rulesets").glob("*.json")}
    assert {"qas.json", "main.json"} <= set(rulesets)
    per_version = {*VERSION_LABELS, *OLD_VERSION_LABELS}
    for file_name, path in sorted(rulesets.items()):
        rules = json.loads(path.read_text("utf-8"))["rules"]
        required = [r for r in rules if r["type"] == "required_status_checks"]
        assert len(required) == (file_name in {"qas.json", "main.json"}), file_name
        for rule in required:
            checks = rule["parameters"]["required_status_checks"]
            assert checks == [{"context": FULL_SET, "integration_id": GITHUB_ACTIONS_APP}], (
                file_name,
                checks,
            )
            assert not {check["context"] for check in checks} & per_version
    assert FULL_SET.encode("utf-8") == b"Tests \xe2\x80\x93 full set"  # U+2013, not a hyphen


def test_no_ruleset_names_the_branch_dev_and_none_is_left_for_it() -> None:
    """The flow is ``claude/<topic>`` → ``qas`` → ``main`` (plan GH, §1): ``dev`` goes, its
    ruleset file with it, and no ruleset still names it — a rule for a branch that is gone, or a
    required check on it, would only mislead."""
    paths = sorted((ROOT / ".github/rulesets").glob("*.json"))
    assert paths
    assert "dev.json" not in {path.name for path in paths}
    for path in paths:
        text = path.read_text("utf-8")
        assert not re.search(r"refs/heads/dev\b|\"dev\"|\bdev\b", text), path.name
        ruleset = json.loads(text)
        assert ruleset["target"] in ("branch", "tag"), path.name
    included = {
        path.name: json.loads(path.read_text("utf-8"))["conditions"]["ref_name"]["include"]
        for path in paths
        if path.name in {"qas.json", "main.json"}
    }
    assert included == {"qas.json": ["refs/heads/qas"], "main.json": ["refs/heads/main"]}


def _rule(name: str, kind: str) -> dict[str, Any]:
    rules = json.loads((ROOT / ".github/rulesets" / name).read_text("utf-8"))["rules"]
    (found,) = [rule for rule in rules if rule["type"] == kind]
    return dict(found.get("parameters", {}))


def test_qas_asks_for_no_approval_and_main_for_the_owners() -> None:
    """Claude merges its own pull requests into ``qas`` once the one required check is green; the
    owner approves ``qas`` → ``main`` (code owner review); the branch must be up to date with
    ``qas`` before a merge, not with ``main``'s sources (plan GH, §2)."""
    qas, main = _rule("qas.json", "pull_request"), _rule("main.json", "pull_request")
    assert qas["required_approving_review_count"] == 0
    assert main["required_approving_review_count"] >= 1
    assert main["require_code_owner_review"] is True
    assert (ROOT / ".github/CODEOWNERS").is_file()
    strict = {
        name: _rule(name, "required_status_checks")["strict_required_status_checks_policy"]
        for name in ("qas.json", "main.json")
    }
    assert strict == {"qas.json": True, "main.json": False}
    for name in ("qas.json", "main.json"):
        kinds = {
            r["type"] for r in json.loads((ROOT / ".github/rulesets" / name).read_text())["rules"]
        }
        assert {"deletion", "non_fast_forward"} <= kinds, name  # never deleted, never forced


def test_validate_and_release_leave_the_selection_alone() -> None:
    """``validate.yml`` and ``release.yml`` neither use the selection nor the marker, and
    ``validate.yml`` keeps its own triggers."""
    for name in ("validate.yml", "release.yml"):
        text = (ROOT / ".github/workflows" / name).read_text("utf-8")
        for word in ("ci_select", "full-set", "marker", "Tests –"):
            assert word not in text, (name, word)
    validate = _workflow("validate.yml")
    triggers = validate[True]
    assert set(triggers) == {"push", "pull_request", "workflow_dispatch", "schedule"}
    assert triggers["push"] == {"branches": ["qas", "main"]}
    assert triggers["schedule"] == [{"cron": "0 3 * * 1"}]
    assert set(validate["jobs"]) == {"hassfest", "hacs"}
    assert validate["permissions"] == {"contents": "read"}


def test_the_marker_jobs_folder_is_used_by_the_writer_alone() -> None:
    job = _job("marker")
    (download,) = _steps_using(job, "actions/download-artifact")
    folder = download["with"]["path"]
    assert [s for s in job["steps"] if folder in s.get("run", "")] == [_marker_step()]
    for step in job["steps"]:
        if step is not download:
            assert step.get("with", {}).get("path") != folder


def test_the_selections_marker_folder_holds_only_the_markers_download() -> None:
    job = _job("select")
    (download,) = _steps_using(job, "actions/download-artifact")
    folder = download["with"]["path"]
    for step in job["steps"]:
        if step is not download:
            assert step.get("with", {}).get("path") != folder
            assert not re.search(rf"{re.escape(folder)}(?!/marker\.json)", step.get("run", "")), (
                step
            )


def test_the_reader_of_conditions_tells_a_skip_on_true_from_a_skip_on_false() -> None:
    """The tests above judge the workflow by this reader, so it is itself checked: a step that
    skips on ``== 'false'`` runs the tests only where the output says so, one that skips on
    ``!= 'true'`` runs them on a missing or empty output too (GitHub compares strings without
    regard to case and reads a missing value as empty)."""
    key = "steps.p.outputs.same"
    runs_on_doubt = "steps.p.outputs.same != 'true'"
    skips_on_doubt = "steps.p.outputs.same == 'false'"
    for value in ("false", "", None, "maybe"):
        assert _wants(runs_on_doubt, {key: value})
    assert not _wants(runs_on_doubt, {key: "true"})
    assert not _wants(runs_on_doubt, {key: "TRUE"})
    assert not _wants(skips_on_doubt, {key: ""})
    assert not _wants(skips_on_doubt, {key: None})
    assert _wants(skips_on_doubt, {key: "false"})
    assert _wants("matrix.part == 'core' && " + runs_on_doubt, {key: "", "matrix.part": "core"})
    assert not _wants("matrix.part == 'core' && " + runs_on_doubt, {key: "", "matrix.part": "1"})
    assert _wants("always() && a.b != 'true'", {}, failed=True)
    assert not _wants("a.b != 'true'", {}, failed=True)  # an implicit success()
    assert _wants("${{ !cancelled() && (a == 'x' || b == 'y') }}", {"b": "y"})
    assert _wants("${{ x.y || z }}", {"z": "main"})
    assert not _wants("${{ x.y || z }}", {})
    assert not _wants("${{ !cancelled() && a == 'x' }}", {"a": "x"}, cancelled=True)
    assert _wants("${{ always() }}", {}, cancelled=True)


# --- a pull request that changes the script is not judged by its own copy ----------------------

CHANGES = {
    "the script": ("scripts/ci_select.py", True),
    "another file": ("README.md", False),
    "a file named like the script": ("scripts/ci_select_extra.py", False),
    "a file beside it": ("scripts/release.py", False),
    "the script's copy elsewhere": ("docs/scripts/ci_select.py", False),
}
BASES = ("first", "second", "", "0" * 40, "f" * 40, "not-a-commit", "--version")


def _switch_given(
    tmp_path: Path, *, event: str, change: str, base: str, switch: str | None
) -> tuple[str, str]:
    """Run the selection step's own text in a repository of two commits, the second changing
    ``change``; returns the ``--switch`` the script is given and the step's summary."""
    box = _box(tmp_path)
    repo = box
    _git(repo, "init", "-q", "-b", "main")
    (repo / "README.md").write_text("one\n", encoding="utf-8")
    (repo / "scripts/release.py").write_text("one\n", encoding="utf-8")
    (repo / "scripts/ci_select_extra.py").write_text("one\n", encoding="utf-8")
    (repo / "docs/scripts").mkdir(parents=True)
    (repo / "docs/scripts/ci_select.py").write_text("one\n", encoding="utf-8")
    _git(repo, "add", "README.md", "scripts", "docs")
    _git(repo, "commit", "-q", "-m", "first")
    first = _git(repo, "rev-parse", "HEAD")
    target = repo / change
    target.write_text(target.read_text("utf-8") + "# changed\n", encoding="utf-8")
    _git(repo, "add", "-A", "README.md", "scripts", "docs")
    _git(repo, "commit", "-q", "-m", "second")
    second = _git(repo, "rev-parse", "HEAD")
    shas = {"first": first, "second": second}.get(base, base)
    extra = _record(box, "run=true\n")
    job = _job("select")
    context = _ctx(
        **{
            f"steps.{_tree_id(job)}.outputs.tree": CI_TREE,
            "github.event_name": event,
            "github.event.pull_request.base.sha": shas,
            "vars.CI_FULL_SET_EVERYWHERE": switch,
        }
    )
    ran = _run(box, _step_running(job, "ci_select.py select"), context, extra=extra)
    assert ran.code == 0, ran.text
    (call,) = _recorded(box)
    return _arguments(call)["switch"], ran.summary


@pytest.mark.parametrize("switch", ["", "false", "FALSE", " false ", "no", "--x", "true"])
def test_a_pull_request_that_changes_the_script_runs_the_full_set_whatever_the_variable_says(
    switch: str, tmp_path: Path
) -> None:
    given, summary = _switch_given(
        tmp_path, event="pull_request", change="scripts/ci_select.py", base="first", switch=switch
    )
    assert given == "true"
    assert "scripts/ci_select.py" in summary  # says why the full set runs


@pytest.mark.parametrize("switch", [None, "", "false", " false ", "x", "--x", "TRUE", "true"])
@pytest.mark.parametrize("case", sorted(k for k, (_, hit) in CHANGES.items() if not hit))
def test_a_pull_request_that_leaves_the_script_alone_passes_the_variable_on_unchanged(
    case: str, switch: str | None, tmp_path: Path
) -> None:
    change, _ = CHANGES[case]
    given, summary = _switch_given(
        tmp_path, event="pull_request", change=change, base="first", switch=switch
    )
    assert given == (switch or "")
    assert "ci_select" not in summary


@pytest.mark.parametrize("base", ["second", "", "0" * 40, "f" * 40, "not-a-commit", "--version"])
def test_a_base_that_shows_no_change_or_cannot_be_read_passes_the_variable_on_unchanged(
    base: str, tmp_path: Path
) -> None:
    """The comparison is the selection's own to make: where git cannot tell, the owner's value is
    handed on as it is and the script's own rules (an unreadable diff runs everything) hold."""
    for switch in ("", "false", "x"):
        given, _ = _switch_given(
            tmp_path / f"s{switch or 'empty'}",
            event="pull_request",
            change="scripts/ci_select.py",
            base=base,
            switch=switch,
        )
        assert given == switch


@pytest.mark.parametrize("event", ["push", "workflow_dispatch", "schedule", "", "unknown"])
@pytest.mark.parametrize("switch", ["", "false", "x", "--x", "true"])
@pytest.mark.parametrize("base", ["first", "", "0" * 40])
def test_on_any_other_event_the_variables_own_value_reaches_the_switch(
    event: str, switch: str, base: str, tmp_path: Path
) -> None:
    given, summary = _switch_given(
        tmp_path, event=event, change="scripts/ci_select.py", base=base, switch=switch
    )
    assert given == switch
    assert "ci_select" not in summary


def test_the_selection_step_names_the_event_and_the_script_it_looks_for() -> None:
    run = _step_running(_job("select"), "ci_select.py select")["run"]
    assert 'git diff --name-only "$BASE_SHA" HEAD -- scripts/ci_select.py' in run
    assert "pull_request" in run


# --- Tests – full set names the run that tested -------------------------------------------------


def _full_set_note() -> dict[str, Any]:
    return _step_running(_job("full_set"), "GITHUB_STEP_SUMMARY")


def test_the_full_set_names_the_run_that_tested_before_its_verdict() -> None:
    job = _job("full_set")
    note = _full_set_note()
    verdict = _step_running(job, "ci_select.py verdict")
    assert job["steps"].index(note) < job["steps"].index(verdict)
    select = _ids()["select"]
    key = f"needs.{select}.outputs.marker_ok"
    assert _wants(note["if"], {key: "true"}, failed=False)
    for value in ("false", "", None, "maybe", "0"):
        assert not _wants(note["if"], {key: value}), value
    # No script and no token: a summary line, nothing that decides.
    assert "ci_select" not in note["run"]
    assert "${{" not in note["run"]
    assert not re.search(r"github\.token|secrets\.|GH_TOKEN|github-token", json.dumps(note))
    assert not note.get("continue-on-error")
    assert "uses" not in note
    for name, output in (("MARKER_RUN", "marker_run"), ("EVIDENCE", "marker_evidence_date")):
        assert str(note["env"][name]).strip() == f"${{{{ needs.{select}.outputs.{output} }}}}"


def test_the_full_set_summary_gives_the_run_with_its_link_and_the_evidence_date(
    tmp_path: Path,
) -> None:
    box = _box(tmp_path)
    context = _ctx(
        select={
            "marker_ok": "true",
            "marker_run": MARKER_RUN,
            "marker_evidence_date": "2026-12-19T10:00:00Z",
        }
    )
    ran = _run(box, _full_set_note(), context)
    assert ran.code == 0, ran.text
    assert f"https://github.example/owner/repository/actions/runs/{MARKER_RUN}" in ran.summary
    assert f"[{MARKER_RUN}]" in ran.summary
    assert "2026-12-19T10:00:00Z" in ran.summary


# --- the selection job holds no credentials, its fetches are bound --------------------------------


def test_the_selections_checkout_keeps_the_history_and_no_credentials() -> None:
    job = _job("select")
    given = job["steps"][0]["with"]
    assert given["fetch-depth"] == 0
    assert given["persist-credentials"] is False
    # Nothing after the checkout fetches, so git needs no token.
    for step in job["steps"][1:]:
        assert not re.search(
            r"\bgit\s+(?:fetch|pull|push|clone|ls-remote|remote|submodule)\b", step.get("run", "")
        ), step.get("name")


def test_the_lookups_loop_reads_nothing_from_its_input() -> None:
    """``gh api`` inside ``while read`` would take the rest of the loop's input as its own."""
    job = _job("select")
    lookup = next(s for s in job["steps"] if "gh api" in s.get("run", ""))
    joined = re.sub(r"\\\n\s*", " ", lookup["run"])
    inside = [line for line in joined.splitlines() if "actions/runs/$run" in line]
    assert len(inside) == 1
    assert "< /dev/null" in inside[0]
    assert re.search(r"done\s*<\s*\S+run-ids", joined)  # the loop's input is the file


def test_every_fetch_of_the_comparison_job_is_bound_by_a_time_limit() -> None:
    fetch = next(s for s in _job("upstream")["steps"] if "pypi.org" in s.get("run", ""))
    joined = re.sub(r"\\\n\s*", " ", fetch["run"])
    assert re.findall(r"\bcurl\b", joined)
    for line in joined.splitlines():
        if re.search(r"\bcurl\b", line):
            assert "--max-time" in line, line
        for tool in ("gh api", "npm view"):
            for found in re.finditer(re.escape(tool), line):
                assert line[: found.start()].rstrip().endswith("timeout 60"), line
    assert len(re.findall(r"timeout 60 (?:gh api|npm view)", joined)) == len(
        re.findall(r"\b(?:gh api|npm view)\b", joined)
    )


# --- a step that decides always runs, and every argument is the run's own value ----------------

DECIDING = {
    "full_set": "ci_select.py verdict",
    "versions": "ci_select.py gate",
    "marker": "ci_select.py write-marker",
    "parts": "ci_select.py compare",
    "select": "ci_select.py select",
    "upstream": "ci_select.py compare-upstream",
}


@pytest.mark.parametrize("role", sorted(DECIDING))
def test_a_step_that_decides_has_no_condition_and_cannot_fail_unseen(role: str) -> None:
    """The verdict, the gate, the marker's writer, the parts' comparison, the selection and the
    upstream comparison always run: a condition on any of them could leave a required check
    passing with no verdict, or a part skipping its tests on no comparison."""
    job = _job(role)
    step = _step_running(job, DECIDING[role])
    assert "if" not in step
    assert not step.get("continue-on-error")


def test_the_gathering_runs_exactly_where_the_gate_said_run() -> None:
    job = _job("versions")
    gate = _step_running(job, "ci_select.py gate")
    gather = _step_running(job, "ci_select.py gather")
    key = f"steps.{gate['id']}.outputs.outcome"
    condition = str(gather["if"])
    assert set(re.findall(r"[A-Za-z_][\w-]*(?:\.[\w-]+)+", condition)) == {key}
    others = {
        f"needs.{_ids()['select']}.outputs.{name}": value
        for name in ("marker_ok", "marker_run", "documents_only", "documents", "refused", "run")
        for value in ("true", "false", "")
    }
    for marker_ok in ("true", "false", "", None):
        for refused in ("true", "false"):
            context = {
                **others,
                f"needs.{_ids()['select']}.outputs.marker_ok": marker_ok,
                f"needs.{_ids()['select']}.outputs.refused": refused,
            }
            assert _wants(condition, {**context, key: "run"})
    for outcome in ("documents_only", "documents", "refused", "broken", "", None, "ru", "runs"):
        assert not _wants(condition, {key: outcome}), outcome
        assert not _wants(condition, {**others, key: outcome}), outcome


def _tables() -> dict[str, tuple[str, dict[str, str]]]:
    """Per sub-command: the job's role and, per option, what it is given — ``"${{ … }}"``: the
    step's variable for that argument must carry exactly this expression; ``"path"``: a fixed
    path of the interface, written in the step; ``"$name"``: a shell variable the step itself
    sets from its own environment."""
    ids = _ids()
    select = ids["select"]

    def out(name: str) -> str:
        return f"${{{{ needs.{select}.outputs.{name} }}}}"

    def result(role: str) -> str:
        return f"${{{{ needs.{ids.get(role, role)}.result }}}}"  # the lane's job: its id

    def tree(role: str) -> str:
        return f"${{{{ steps.{_tree_id(_job(role))}.outputs.tree }}}}"

    event = "${{ github.event_name }}"
    base = "${{ github.base_ref || github.ref_name }}"
    repository_id = "${{ github.repository_id }}"
    selection = {
        "selection-result": result("select"),
        "documents-only": out("documents_only"),
        "documents": out("documents"),
        "refused": out("refused"),
        "run": out("run"),
    }
    results = {
        "parts-result": result("parts"),
        "page-result": result("page"),
        "browser-result": result("browser"),
    }
    return {
        "select": (
            "select",
            {
                "event": event,
                "base": base,
                "head-branch": "${{ github.head_ref }}",
                "head-repository-id": "${{ github.event.pull_request.head.repo.id }}",
                "repository-id": repository_id,
                "tree": tree("select"),
                "base-sha": "${{ github.event.pull_request.base.sha }}",
                "before": "${{ github.event.before }}",
                "switch": "$switch",
                "artifacts": ".tmp/select/artifacts.json",
                "runs": ".tmp/select/runs",
                "marker": ".tmp/select/marker/marker.json",
            },
        ),
        "pick": (
            "select",
            {
                "artifacts": ".tmp/select/artifacts.json",
                "runs": ".tmp/select/runs",
                "repository-id": repository_id,
                "tree": tree("select"),
            },
        ),
        "compare": (
            "parts",
            {
                "group": "${{ matrix.group }}",
                "part": "${{ matrix.part }}",
                "freeze": ".tmp/freeze.txt",
                "out-dir": ".tmp",
            },
        ),
        # The parts' tests step and the early warnings' — each from the matrix's part.
        "split": ("parts", {"part": "${{ matrix.part }}"}),
        "check-record": (
            "vtherm_api",
            {"part": "${{ matrix.part }}", "record": ".tmp/record.json"},
        ),
        "gate": ("versions", dict(selection)),
        "gather": (
            "versions",
            {"group": "${{ matrix.group }}", "dir": ".tmp/parts", **results},
        ),
        "verdict": (
            "full_set",
            {
                **selection,
                "documents-result": result("documents"),
                **results,
                "ha-result": result("versions"),
                "ha-minimum-result": result("versions"),
            },
        ),
        "write-marker": (
            "marker",
            {
                "dir": ".tmp/full-set",
                "tree": tree("marker"),
                "commit": "${{ github.sha }}",
                "run-id": "${{ github.run_id }}",
                "run-attempt": "${{ github.run_attempt }}",
                "event": event,
                "run-date": out("started"),
                "out": ".tmp/marker/marker.json",
                **results,
                "ha-result": result("versions"),
                "ha-minimum-result": result("versions"),
                "verdict-result": result("full_set"),
            },
        ),
        "compare-upstream": (
            "upstream",
            {
                "pyproject": "pyproject.toml",
                "action": ".github/actions/test-env/action.yml",
                "lock": "frontend/package-lock.json",
                "dashboard-script": "scripts/bootstrap_dashboard.sh",
                "pypi": ".tmp/upstream/pypi.json",
                "newest": ".tmp/upstream/newest.json",
                "event": event,
                "base": base,
                "marker-ok": out("marker_ok"),
                "mode": "${{ inputs.early_warnings }}",
            },
        ),
    }


def _same_expression(text: str) -> str:
    return re.sub(r"\$\{\{\s*(.*?)\s*\}\}", r"${{ \1 }}", str(text).strip(), flags=re.S)


@pytest.mark.parametrize("command", sorted(EXPECTED_OPTIONS))
def test_every_argument_is_the_runs_own_value_or_a_fixed_path(command: str) -> None:
    """Each argument of each call is exactly one variable (``--name=$NAME``, nothing before or
    after it) whose ``env`` entry is the expression the plan gives, or one of the fixed paths the
    interface names — never a literal that would stand for a value (``--mode=always``,
    ``--ha-minimum-result=success``)."""
    role, table = _tables()[command]
    assert set(table) == EXPECTED_OPTIONS[command]
    jobs = [job for _, job, commands in _script_jobs() if command in commands]
    assert jobs, command
    assert role in COMMAND_OF_EARLY_WARNING or _job(role) in jobs, (command, role)
    for job in jobs:
        step = _step_running(job, f"ci_select.py {command} ")
        ((_, arguments),) = [c for c in _invocations(step["run"]) if c[0] == command]
        given = dict(a[2:].split("=", 1) for a in arguments)
        assert set(given) == set(table)
        env = step.get("env", {})
        for option, expected in table.items():
            value = given[option]
            if expected.startswith("${{"):
                assert re.fullmatch(r"\$[A-Za-z_][A-Za-z_0-9]*", value), (command, option, value)
                name = value[1:]
                assert name in env, (command, option, name)
                assert _same_expression(env[name]) == expected, (command, option, name)
            elif expected.startswith("$"):
                assert value == expected, (command, option)
                assert re.search(rf"^\s*{expected[1:]}=", step["run"], re.M), (command, option)
            else:
                assert value == expected, (command, option)


def test_the_selections_switch_starts_as_the_owners_repository_variable() -> None:
    step = _step_running(_job("select"), "ci_select.py select ")
    assert _same_expression(step["env"]["SWITCH"]) == "${{ vars.CI_FULL_SET_EVERYWHERE }}"
    assert re.search(r'^\s*switch="\$SWITCH"\s*$', step["run"], re.M)


ENV_THE_SCRIPT_READS = {
    "gather": (
        "versions",
        ("MARKER_OK", "MARKER_RUN", "MARKER_DIGEST_HA", "MARKER_DIGEST_HA_MINIMUM"),
    ),
    "write-marker": ("marker", ("MARKER_OK", "MARKER_RUN", "MARKER_EVIDENCE_DATE")),
}


@pytest.mark.parametrize("command", sorted(ENV_THE_SCRIPT_READS))
def test_the_marker_the_script_reads_through_the_environment_is_the_selections(
    command: str,
) -> None:
    role, names = ENV_THE_SCRIPT_READS[command]
    select = _ids()["select"]
    step = _step_running(_job(role), f"ci_select.py {command} ")
    outputs = {
        "MARKER_OK": "marker_ok",
        "MARKER_RUN": "marker_run",
        "MARKER_DIGEST_HA": "digest_ha",
        "MARKER_DIGEST_HA_MINIMUM": "digest_ha_minimum",
        "MARKER_EVIDENCE_DATE": "marker_evidence_date",
    }
    for name in names:
        expected = f"${{{{ needs.{select}.outputs.{outputs[name]} }}}}"
        assert _same_expression(step["env"][name]) == expected, name


def test_the_floors_read_the_folder_the_parts_were_downloaded_into() -> None:
    """The per-version job's ``coverage combine`` takes the one folder: the download's ``path``
    and the gathering's ``--dir``."""
    job = _job("versions")
    (download,) = _steps_using(job, "actions/download-artifact")
    folder = download["with"]["path"]
    gather = _step_running(job, "ci_select.py gather")
    ((_, arguments),) = _invocations(gather["run"])
    assert f"--dir={folder}" in arguments
    floors = _step_running(job, "coverage combine")
    combined = re.findall(r"coverage combine(?:\s+(\S+))?", floors["run"])
    assert combined == [folder]
