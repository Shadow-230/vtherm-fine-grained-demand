"""Shared test setup.

``custom_components`` is imported here, before any Home Assistant fixture runs, as a namespace
package spanning this repository and ``vendor/custom_components`` (VT). Home Assistant's loader
imports ``custom_components`` from its test configuration directory only when the module is not
loaded yet, and that directory holds a regular package that would hide ours.
"""

from __future__ import annotations

from pathlib import Path

import pytest

import custom_components

assert getattr(custom_components, "__file__", None) is None, (
    "custom_components must stay a namespace package (no __init__.py) so vendor/ can join it"
)

_HERE = Path(__file__).resolve().parent
_PLAIN_TESTS = (_HERE / "core", _HERE / "sim")
"""Tests that run without Home Assistant: the core's and the simulator's."""


@pytest.fixture(autouse=True)
def _custom_integrations(request: pytest.FixtureRequest) -> None:
    """Every test outside ``tests/core`` and ``tests/sim`` may load custom integrations: this
    plugin and VT."""
    if any(request.path.is_relative_to(folder) for folder in _PLAIN_TESTS):
        return
    request.getfixturevalue("enable_custom_integrations")
