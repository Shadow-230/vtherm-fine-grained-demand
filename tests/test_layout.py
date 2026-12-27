"""The plugin's boundaries: VT only through ``vtherm_api``, and only in its two modules.

- ``zones.py`` reads the zones (a feature manager);
- ``vt_boundary.py`` talks to VT's central boiler (the decider, registered through VT's API, and
  what is read of VT's central configuration).

No module imports VT's own code (``custom_components.versatile_thermostat``): VT's rule for plugins.

The plugin writes nothing to VT or to the boiler: its only call of a service is the thresholds'
button (plan item G, D-3), ``number.set_value`` in ``vt_boundary.py``, and no module sets a state
or fires an event by hand.
"""

from __future__ import annotations

import ast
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
