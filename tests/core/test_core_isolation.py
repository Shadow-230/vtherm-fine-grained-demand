"""``core`` stays pure: standard library and its own modules only, never Home Assistant."""

from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CORE_DIR = ROOT / "custom_components" / "vtherm_fine_grained_demand" / "core"
CORE_PACKAGE = "custom_components.vtherm_fine_grained_demand.core"


def _module_package(path: Path) -> str:
    """The dotted package that relative imports in ``path`` resolve against (its folder)."""
    return ".".join((CORE_PACKAGE, *path.relative_to(CORE_DIR).parent.parts))


def _resolve_relative(package: str, level: int, module: str | None) -> str:
    base = package.split(".")
    if level > 1:
        base = base[: -(level - 1)]
    return ".".join([*base, module] if module else base)


def _is_allowed(name: str) -> bool:
    return (
        name.split(".")[0] in sys.stdlib_module_names
        or name == CORE_PACKAGE
        or name.startswith(CORE_PACKAGE + ".")
    )


def violations(path: Path, package: str | None = None) -> list[str]:
    """Every import in ``path`` that is neither the standard library nor ``core`` itself."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    package = package if package is not None else _module_package(path)
    found: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = (
                [_resolve_relative(package, node.level, node.module)]
                if node.level
                else [node.module or ""]
            )
        else:
            continue
        found.extend(
            f"{path.name}:{node.lineno} imports {name}" for name in names if not _is_allowed(name)
        )
    return found


def test_core_imports_only_stdlib_and_itself() -> None:
    modules = sorted(CORE_DIR.rglob("*.py"))
    assert modules, "core/ has no modules"
    assert [v for module in modules for v in violations(module)] == []


def test_the_check_finds_a_forbidden_import(tmp_path: Path) -> None:
    """Negative: the check is not blind — Home Assistant, a third-party package and a relative
    import leaving ``core`` are each found."""
    module = tmp_path / "bad.py"
    module.write_text(
        "import homeassistant.core\nfrom vtherm_api import VThermAPI\nfrom .. import const\n"
        "import math\nfrom . import other\n",
        encoding="utf-8",
    )
    found = violations(module, package=CORE_PACKAGE)
    assert found == [
        "bad.py:1 imports homeassistant.core",
        "bad.py:2 imports vtherm_api",
        "bad.py:3 imports custom_components.vtherm_fine_grained_demand",
    ]


def test_core_imports_without_home_assistant_in_a_fresh_process() -> None:
    script = (
        "import importlib, pkgutil, sys\n"
        f"import {CORE_PACKAGE} as core\n"
        "for info in pkgutil.walk_packages(core.__path__, core.__name__ + '.'):\n"
        "    importlib.import_module(info.name)\n"
        "bad = sorted(m for m in sys.modules if m.split('.')[0] == 'homeassistant')\n"
        "print(bad)\n"
        "sys.exit(1 if bad else 0)\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", script], cwd=ROOT, capture_output=True, text=True, timeout=60
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_core_imports_in_this_process() -> None:
    """The package itself loads here too (the other check runs it in a fresh process)."""
    import importlib

    core = importlib.import_module(CORE_PACKAGE)
    assert core.__doc__
