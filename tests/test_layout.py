"""The plugin's boundaries: VT only through ``vtherm_api``, and only in its two modules.

- ``zones.py`` reads the zones (a feature manager);
- ``vt_boundary.py`` talks to VT's central boiler (the extension point, detected, and before it is
  released the entity VT's central boiler switches).

No module imports VT's own code (``custom_components.versatile_thermostat``): VT's rule for plugins.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

PACKAGE_DIR = (
    Path(__file__).resolve().parents[1] / "custom_components" / "vtherm_fine_grained_demand"
)
VT_API_MODULES = {"zones.py", "vt_boundary.py"}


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
