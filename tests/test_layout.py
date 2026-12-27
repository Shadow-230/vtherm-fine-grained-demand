"""The plugin's boundaries: VT only through ``vtherm_api``, and only in its two modules.

- ``zones.py`` reads the zones (a feature manager);
- ``vt_boundary.py`` talks to VT's central boiler (the decider, registered through VT's API, and
  what is read of VT's central configuration).

No module imports VT's own code (``custom_components.versatile_thermostat``): VT's rule for plugins.

The plugin writes nothing to VT or to the boiler: its only call of a service is the thresholds'
button (plan item G, D-3), ``number.set_value`` in ``vt_boundary.py``, and no module sets a state
or fires an event by hand.

The plugin's old name (before its rename) does not come back in any tracked file or file name.
"""

from __future__ import annotations

import ast
import re
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PACKAGE_DIR = ROOT / "custom_components" / "vtherm_zone_boiler_demand"
VT_API_MODULES = {"zones.py", "vt_boundary.py"}
SERVICE_CALL_MODULE = "vt_boundary.py"
"""The one module that may call a service."""
HAND_WRITES = frozenset({"async_set", "async_fire"})
"""Writing a state or firing an event by hand: no module does."""


def imported(path: Path) -> set[str]:
    """Every absolute module name ``path`` imports."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and not node.level and node.module:
            names.add(node.module)
    return names


def offences(path: Path, relative: str) -> list[str]:
    """What ``path`` (``relative`` inside the package) imports against the boundaries."""
    found: list[str] = []
    for name in sorted(imported(path)):
        top = name.split(".")[0]
        if name == "custom_components.versatile_thermostat" or name.startswith(
            "custom_components.versatile_thermostat."
        ):
            found.append(f"{relative} imports VT's own code: {name}")
        elif top == "vtherm_api" and relative not in VT_API_MODULES:
            found.append(f"{relative} imports vtherm_api outside {sorted(VT_API_MODULES)}")
    return found


def test_vt_only_through_vtherm_api_in_its_modules() -> None:
    modules = sorted(PACKAGE_DIR.rglob("*.py"))
    assert modules
    found = [
        offence
        for module in modules
        for offence in offences(module, module.relative_to(PACKAGE_DIR).as_posix())
    ]
    assert found == []


@pytest.mark.parametrize(
    ("source", "relative", "expected"),
    [
        (
            "from custom_components.versatile_thermostat.const import X\n",
            "zones.py",
            ["zones.py imports VT's own code: custom_components.versatile_thermostat.const"],
        ),
        (
            "import vtherm_api\n",
            "sensor.py",
            ["sensor.py imports vtherm_api outside ['vt_boundary.py', 'zones.py']"],
        ),
        ("from vtherm_api import VThermAPI\n", "vt_boundary.py", []),
        ("import vtherm_api\n", "zones.py", []),
        (
            # the old module name is no longer allowed
            "import vtherm_api\n",
            "rooms.py",
            ["rooms.py imports vtherm_api outside ['vt_boundary.py', 'zones.py']"],
        ),
        (
            "from vtherm_api.x import Y\n",
            "core/demand.py",
            ["core/demand.py imports vtherm_api outside ['vt_boundary.py', 'zones.py']"],
        ),
    ],
)
def test_the_check_finds_each_offence(
    tmp_path: Path, source: str, relative: str, expected: list[str]
) -> None:
    """Negative: VT's own code anywhere, and ``vtherm_api`` outside its modules, are found."""
    module = tmp_path / "module.py"
    module.write_text(source, encoding="utf-8")
    assert offences(module, relative) == expected


def method_calls(path: Path, names: frozenset[str]) -> list[ast.Call]:
    """Every call in ``path`` of a method (``x.name(...)``) whose name is in ``names``."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    return [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr in names
    ]


def service_calls(path: Path) -> list[ast.Call]:
    return method_calls(path, frozenset({"async_call"}))


def test_the_only_service_call_is_the_thresholds_button() -> None:
    """D-3: one write, and it is in ``vt_boundary.py``; the plugin never switches a boiler, a
    helper or a zone itself (VT sends the commands)."""
    found = {
        module.relative_to(PACKAGE_DIR).as_posix(): len(service_calls(module))
        for module in sorted(PACKAGE_DIR.rglob("*.py"))
    }
    assert {name: count for name, count in found.items() if count} == {SERVICE_CALL_MODULE: 1}


def test_the_service_call_is_number_set_value_and_blocking() -> None:
    (call,) = service_calls(PACKAGE_DIR / SERVICE_CALL_MODULE)
    assert len(call.args) >= 2
    # the domain and the service are given as text, or as names of module constants (not read here)
    for arg, expected in zip(call.args[:2], ("number", "set_value"), strict=True):
        if isinstance(arg, ast.Constant):
            assert arg.value == expected
        else:
            assert isinstance(arg, ast.Name | ast.Attribute)
    keywords = {keyword.arg: keyword.value for keyword in call.keywords}
    blocking = keywords.get("blocking")
    assert isinstance(blocking, ast.Constant)
    assert blocking.value is True


def test_no_module_writes_a_state_or_fires_an_event_by_hand() -> None:
    found = [
        f"{module.relative_to(PACKAGE_DIR).as_posix()}: {call.func.attr}"  # type: ignore[attr-defined]
        for module in sorted(PACKAGE_DIR.rglob("*.py"))
        for call in method_calls(module, HAND_WRITES)
    ]
    assert found == []


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("hass.services.async_call('number', 'set_value', {})\n", 1),
        ("await hass.services.async_call('light', 'turn_on', {}, blocking=True)\n", 1),
        ("a.async_call(1)\nb.async_call(2)\n", 2),
        ("async_call(1)\n", 0),  # a plain function of that name is not a service call
        ("hass.services.async_call_later(1)\n", 0),
        ("x = hass.services.async_call\n", 0),  # mentioned, not called
        ("hass.states.async_set('light.x', 'on')\n", 0),
    ],
)
def test_the_check_counts_service_calls(tmp_path: Path, source: str, expected: int) -> None:
    module = tmp_path / "module.py"
    module.write_text(source, encoding="utf-8")
    assert len(service_calls(module)) == expected


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("hass.states.async_set('light.x', 'on')\n", 1),
        ("hass.bus.async_fire('event')\n", 1),
        ("hass.states.get('light.x')\n", 0),
        ("hass.bus.async_listen('event', cb)\n", 0),
    ],
)
def test_the_check_finds_hand_writes(tmp_path: Path, source: str, expected: int) -> None:
    module = tmp_path / "module.py"
    module.write_text(source, encoding="utf-8")
    assert len(method_calls(module, HAND_WRITES)) == expected


# --- the old name does not come back ----------------------------------------------------------
#
# The plugin was renamed (2026-12-27). Its old name lives on only where history or the way from
# the first beta needs it. The patterns are built from pieces, so that this file does not match
# itself and needs no exception of its own.

_OLD = "fi" + "ne"
_ABBREVIATION = "f" + "gd"
OLD_IDENTIFIER = re.compile(
    "|".join([_OLD + "_grained", _OLD + "grained", _OLD + "-grained-demand"]), re.IGNORECASE
)
"""The old name in its identifier forms: ``<old>_grained``, ``<old>grained`` (also CamelCase),
and the address ``<old>-grained-demand``."""
OLD_ABBREVIATION = re.compile(_ABBREVIATION, re.IGNORECASE)
"""The old abbreviation, in any case, as a part of any word."""
OLD_DISPLAY_NAME = re.compile(
    f"(?i:{_OLD}[- ]grained demand)|{_OLD.capitalize()}[- ]Grained",
)
"""The old display name, as the first beta showed it: whole in any case, or its title-case first
half, which is what is left where a line, a picture's text or a list breaks the name in two."""

PLANS = "docs/en/development/plans/"
GUIDES = frozenset({"docs/en/user-guide/user-guide.md", "docs/pl/user-guide/user-guide.md"})
BOARDS = frozenset({"docs/en/development/plan.md", "docs/pl/development/plan.md"})
LOCK = "frontend/package-lock.json"
CHANGELOG = "CHANGELOG.md"


def _history_or_guide(relative: str) -> bool:
    return relative.startswith(PLANS) or relative in GUIDES


def _history_guide_or_lock(relative: str) -> bool:
    return _history_or_guide(relative) or relative == LOCK


def _history_guide_board_or_changelog(relative: str) -> bool:
    return _history_or_guide(relative) or relative in BOARDS or relative == CHANGELOG


OLD_NAME_RULES: tuple[tuple[str, re.Pattern[str], Callable[[str], bool]], ...] = (
    ("the old abbreviation", OLD_ABBREVIATION, _history_guide_or_lock),
    ("the old identifier", OLD_IDENTIFIER, _history_or_guide),
    ("the old display name", OLD_DISPLAY_NAME, _history_guide_board_or_changelog),
)
"""Each rule: what it names, its pattern, and where the old name may stay (the plans are frozen
history; the guide's part for those who have the first beta; the board's and the changelog's
rows on it; the lock file's hashes may hold the abbreviation by chance)."""


def tracked_files(root: Path) -> list[str]:
    """The files git tracks under ``root``, as ``/``-separated paths from it."""
    done = subprocess.run(
        ["git", "ls-files", "-z"], cwd=root, capture_output=True, check=True, timeout=60
    )
    return [name for name in done.stdout.decode("utf-8").split("\0") if name]


def old_name_in_text(relative: str, text: str) -> list[str]:
    """Where ``text`` of the file ``relative`` names the old plugin, as ``file:line: …``."""
    found: list[str] = []
    for label, pattern, allowed in OLD_NAME_RULES:
        if allowed(relative):
            continue
        for number, line in enumerate(text.splitlines(), start=1):
            found.extend(
                f"{relative}:{number}: {label}: {hit.group(0)}" for hit in pattern.finditer(line)
            )
    return found


def old_name_in_path(relative: str) -> list[str]:
    """Where the path itself (a file or a folder name) names the old plugin."""
    return [
        f"{relative}: {label} in the path: {hit.group(0)}"
        for label, pattern, allowed in OLD_NAME_RULES
        if not allowed(relative)
        for hit in pattern.finditer(relative)
    ]


def old_name_in_files(root: Path) -> list[str]:
    """Every place in the tracked files of ``root``: names and text, binary files skipped."""
    found: list[str] = []
    for relative in tracked_files(root):
        found.extend(old_name_in_path(relative))
        path = root / relative
        if path.is_symlink() or not path.is_file():
            continue
        data = path.read_bytes()
        if b"\0" in data:
            continue
        found.extend(old_name_in_text(relative, data.decode("utf-8", errors="replace")))
    return found


needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")


@needs_git
def test_the_old_name_does_not_come_back() -> None:
    """The tracked files, and their names, carry the plugin's new name; the old one stays only in
    the frozen plans, the changelog, the guide's part for the first beta and the board's row."""
    assert old_name_in_files(ROOT) == []


OLD_FORMS = [
    _OLD + "_grained_demand",
    "vtherm_" + _OLD + "_grained_demand",
    "vtherm-" + _OLD + "-grained-demand",
    "Vtherm" + _OLD.capitalize() + "Grained",
    _OLD.capitalize() + "GrainedDemandConfigFlow",
    _ABBREVIATION.capitalize() + "Runtime",
    "needless_" + _ABBREVIATION + "_s",
    _ABBREVIATION.upper(),
]


@pytest.mark.parametrize("form", OLD_FORMS)
def test_an_old_identifier_is_found_with_its_line(form: str) -> None:
    """Negative: each form of the old name is found, in any case, on its own line."""
    [hit] = old_name_in_text("custom_components/x.py", f"ok\nok\nx = {form}\n")
    assert hit.startswith("custom_components/x.py:3: ")


def test_the_old_display_name_is_found_in_the_readme() -> None:
    name = _OLD.capitalize() + "-Grained Demand"
    assert old_name_in_text("README.md", f"# VTherm {name}\n") == [
        f"README.md:1: the old display name: {name}"
    ]


def test_the_old_display_name_broken_over_two_lines_is_found() -> None:
    """Negative: a name wrapped (or split in a picture's text) leaves its title-case half."""
    text = "A plugin called VTherm " + _OLD.capitalize() + "-Grained\nDemand, once.\n"
    assert old_name_in_text("docs/en/index.md", text) == [
        f"docs/en/index.md:1: the old display name: {_OLD.capitalize()}-Grained"
    ]
    assert old_name_in_text("docs/en/index.md", "fine-grained control of the heat\n") == []


@pytest.mark.parametrize("name", [_OLD.capitalize() + " Grained Demand", _OLD + "-grained demand"])
def test_the_display_name_with_a_space_or_in_lower_case_is_found(name: str) -> None:
    assert len(old_name_in_text("docs/en/index.md", f"see {name}.\n")) == 1


@pytest.mark.parametrize(
    "relative",
    [
        PLANS + "plan-0.1.md",
        PLANS + "sub/plan-0.2.md",
        "docs/en/user-guide/user-guide.md",
        "docs/pl/user-guide/user-guide.md",
    ],
)
def test_history_and_the_guide_may_keep_every_old_form(relative: str) -> None:
    """The exceptions let through: the frozen plans and the guide's part for the first beta."""
    text = "\n".join([*OLD_FORMS, "VTherm " + _OLD.capitalize() + "-Grained Demand"])
    assert old_name_in_text(relative, text) == []


@pytest.mark.parametrize("relative", [CHANGELOG, *sorted(BOARDS)])
def test_the_changelog_and_the_board_may_keep_the_display_name_only(relative: str) -> None:
    """The display name passes there; the identifiers and the abbreviation do not."""
    assert old_name_in_text(relative, _OLD.capitalize() + "-Grained Demand\n") == []
    assert len(old_name_in_text(relative, _ABBREVIATION + "\n")) == 1
    assert len(old_name_in_text(relative, _OLD + "_grained\n")) == 1


def test_the_lock_file_may_keep_the_abbreviation_only() -> None:
    """Hashes hold three letters by chance; an identifier there is still the old name."""
    assert old_name_in_text(LOCK, "sha512-a" + _ABBREVIATION.upper() + "z\n") == []
    assert len(old_name_in_text(LOCK, _OLD + "-grained-demand\n")) == 1
    assert len(old_name_in_text("frontend/package.json", _ABBREVIATION + "\n")) == 1


@pytest.mark.parametrize(
    "relative",
    [
        "custom_components/vtherm_" + _OLD + "_grained_demand/const.py",
        "frontend/src/vtherm-" + _OLD + "-grained-demand-cards.ts",
        "docs/images/" + _ABBREVIATION + "-overview.svg",
        "scripts/" + _OLD.capitalize() + "Grained.py",
    ],
)
def test_an_old_name_in_a_file_or_folder_name_is_found(relative: str) -> None:
    """Negative: the check reads the names of files and folders too."""
    [hit] = old_name_in_path(relative)
    assert hit.startswith(f"{relative}: ")
    assert "in the path" in hit


def test_the_exceptions_hold_for_names_too() -> None:
    assert old_name_in_path(PLANS + "plan-" + _ABBREVIATION + "-x.md") == []
    assert old_name_in_path(PLANS + "vtherm-" + _OLD + "-grained-demand/notes.md") == []
    assert old_name_in_path("docs/en/user-guide/user-guide.md") == []
    assert old_name_in_path("custom_components/vtherm_zone_boiler_demand/const.py") == []


def test_the_new_name_is_not_taken_for_the_old_one() -> None:
    text = "Zone Boiler Demand for Versatile Thermostat\nvtherm_zone_boiler_demand\nZbdRuntime\n"
    assert old_name_in_text("README.md", text) == []
    assert old_name_in_text("custom_components/vtherm_zone_boiler_demand/x.py", text) == []


@needs_git
def test_the_check_reads_tracked_text_and_skips_binary_and_untracked_files(tmp_path: Path) -> None:
    """Negative, end to end on a repository of its own: a planted old name is found in text and in
    a path; a binary file, an untracked file and the exceptions are let through."""

    def git(*args: str) -> None:
        subprocess.run(["git", *args], cwd=tmp_path, capture_output=True, check=True, timeout=60)

    git("init", "-q")
    files = {
        "a.py": f"x = 1\n# the {_ABBREVIATION} way\n",
        "docs/note.md": "clean\n",
        f"docs/{_ABBREVIATION}-notes.md": "clean\n",
        PLANS + "plan.md": f"{_ABBREVIATION}\n",
        CHANGELOG: _OLD.capitalize() + "-Grained Demand\n",
    }
    for relative, text in files.items():
        target = tmp_path / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    (tmp_path / "picture.png").write_bytes(b"\0" + _ABBREVIATION.encode())
    (tmp_path / "untracked.txt").write_text(_ABBREVIATION, encoding="utf-8")
    git("add", *files, "picture.png")
    assert sorted(tracked_files(tmp_path)) == sorted([*files, "picture.png"])
    assert sorted(old_name_in_files(tmp_path)) == sorted(
        [
            f"a.py:2: the old abbreviation: {_ABBREVIATION}",
            f"docs/{_ABBREVIATION}-notes.md: the old abbreviation in the path: {_ABBREVIATION}",
        ]
    )
