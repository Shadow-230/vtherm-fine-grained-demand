"""``sim`` stays apart (plan-0.1 item D, §6, §8.7): the standard library, itself and the plugin's
core only — never Home Assistant, ``vtherm_api``, VT, ``numpy`` or the plugin's other modules —
and no use of the global random generator, so every run is a function of its spec.

The walk is tested on planted files too, so that a pass means the check can fail.
"""

from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path

import pytest

import sim

SIM_DIR = Path(sim.__file__).resolve().parent  # wherever the package under test is
CORE_PACKAGE = "custom_components.vtherm_fine_grained_demand.core"


def _resolve_relative(level: int, module: str | None) -> str:
    """A relative import inside ``sim`` resolves against the package ``sim`` (all modules sit in it,
    or in a sub-package of it, at most one level deep)."""
    base = "sim"
    return f"{base}.{module}" if module else base


def _is_allowed(name: str) -> bool:
    top = name.split(".")[0]
    return (
        top in sys.stdlib_module_names
        or top == "sim"
        or name == CORE_PACKAGE
        or name.startswith(CORE_PACKAGE + ".")
    )


def violations(path: Path) -> list[str]:
    """Every import in ``path`` that is neither standard library, ``sim`` nor the core, every
    dynamic import, and every use of the global random generator."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    found: list[str] = []
    for node in ast.walk(tree):
        where = f"{path.name}:{getattr(node, 'lineno', 0)}"
        if isinstance(node, ast.Import):
            found += [
                f"{where} imports {alias.name}"
                for alias in node.names
                if not _is_allowed(alias.name)
            ]
        elif isinstance(node, ast.ImportFrom):
            name = _resolve_relative(node.level, node.module) if node.level else node.module or ""
            if not _is_allowed(name):
                found.append(f"{where} imports {name}")
            if name == "random":
                found += [
                    f"{where} imports random.{alias.name}"
                    for alias in node.names
                    if alias.name != "Random"
                ]
        elif isinstance(node, ast.Call):
            callee = node.func
            if isinstance(callee, ast.Name) and callee.id == "__import__":
                found.append(f"{where} calls __import__")
            if isinstance(callee, ast.Attribute) and callee.attr == "import_module":
                found.append(f"{where} calls import_module")
        elif (
            isinstance(node, ast.Attribute)
            and isinstance(node.value, ast.Name)
            and node.value.id == "random"
            and node.attr != "Random"
        ):
            found.append(f"{where} uses random.{node.attr}")
    return found


def test_sim_imports_only_the_standard_library_itself_and_the_core():
    modules = sorted(SIM_DIR.rglob("*.py"))
    assert modules, "sim/ has no modules"
    assert [v for module in modules for v in violations(module)] == []


def test_importing_the_runner_loads_no_home_assistant_numpy_or_vt():
    """In a process of its own, so that what other tests imported before does not matter."""
    code = (
        "import sys\n"
        "sys.path.insert(0, sys.argv[1])\n"
        "import sim.houses, sim.run  # noqa: F401\n"
        "bad = sorted(m for m in sys.modules\n"
        "             if m.split('.')[0] in ('homeassistant', 'vtherm_api', 'numpy')\n"
        "             or m.startswith('custom_components.versatile_thermostat'))\n"
        "print(bad)\n"
        "sys.exit(1 if bad else 0)\n"
    )
    root = str(SIM_DIR.parent)
    done = subprocess.run(
        [sys.executable, "-I", "-c", code, root],
        cwd=root,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert done.returncode == 0, done.stdout + done.stderr


def test_sim_has_the_modules_the_plan_names():
    names = {path.name for path in SIM_DIR.glob("*.py")}
    assert {
        "__init__.py",
        "model.py",
        "regulators.py",
        "houses.py",
        "vt.py",
        "fgd.py",
        "variants.py",
        "metrics.py",
        "criteria.py",
        "run.py",
    } <= names


@pytest.mark.parametrize(
    "source",
    [
        "import homeassistant\n",
        "from homeassistant.core import HomeAssistant\n",
        "import vtherm_api\n",
        "from vtherm_api import something\n",
        "import numpy as np\n",
        "from numpy import array\n",
        "from custom_components.versatile_thermostat import base_thermostat\n",
        "import custom_components.versatile_thermostat.sensor\n",
        "from custom_components.vtherm_fine_grained_demand import config_flow\n",
        "from custom_components.vtherm_fine_grained_demand.rooms import Room\n",
        "from tests.sim import conftest\n",
        "x = __import__('numpy')\n",
        "import importlib\nimportlib.import_module('numpy')\n",
        "import random\nx = random.random()\n",
        "import random\nrandom.seed(1)\n",
        "from random import choice\n",
    ],
    ids=lambda s: s.strip().splitlines()[-1][:50],
)
def test_the_walk_reports_a_planted_violation(tmp_path: Path, source: str):
    planted = tmp_path / "planted.py"
    planted.write_text(source, encoding="utf-8")
    assert violations(planted) != []


@pytest.mark.parametrize(
    "source",
    [
        "import math\nimport random\nrng = random.Random('1:house:outdoor')\n",
        "from random import Random\n",
        "from collections import deque\nfrom dataclasses import dataclass\n",
        "from sim.model import House\nfrom sim import model\n",
        "from .model import House\nfrom . import model\n",
        f"from {CORE_PACKAGE}.zone import step_zone\n",
        f"from {CORE_PACKAGE} import params\n",
    ],
    ids=lambda s: s.strip().splitlines()[-1][:50],
)
def test_the_walk_lets_the_allowed_imports_through(tmp_path: Path, source: str):
    allowed = tmp_path / "allowed.py"
    allowed.write_text(source, encoding="utf-8")
    assert violations(allowed) == []
