"""Helpers for the flow tests (the setup's and the options'): the translations read in the test,
a VT house dressed in Home Assistant, forms read back, menus walked.

Nothing here is the plugin's code. Texts are asserted through the translation files, never as a
copied sentence; every name is generic.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import probatio
from homeassistant.core import HomeAssistant

from tests.vt_fakes import add_central_boiler, add_threshold, add_vt_entry, vt_loaded

TRANSLATIONS = (
    Path(__file__).resolve().parents[1]
    / "custom_components/vtherm_fine_grained_demand/translations"
)
MISSING: Any = object()
"""A marker that has no default."""


def translations(language: str = "en") -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads((TRANSLATIONS / f"{language}.json").read_text("utf-8"))
    return loaded


def selector_text(kind: str, code: str, language: str = "en", **names: str) -> str:
    """The text ``selector.<kind>.options.<code>`` with its ``{name}`` placeholders filled."""
    text: str = translations(language)["selector"][kind]["options"][code]
    for name, value in names.items():
        text = text.replace("{" + name + "}", value)
    return text


def check_lines(*lines: tuple[str, Mapping[str, str]], language: str = "en") -> str:
    """The menu's ``checks`` placeholder for the given ``(code, names)`` lines."""
    return "\n".join(
        "- " + selector_text("vt_check", code, language, **names) for code, names in lines
    )


def menu_label(kind: str, step: str, option: str, language: str = "en") -> str:
    """The label of a menu item: ``kind`` is ``"config"`` or ``"options"``, ``step`` the menu's
    step (``menu``, ``init`` or ``advanced``)."""
    label: str = translations(language)[kind]["step"][step]["menu_options"][option]
    return label


def main_label(kind: str, option: str, language: str = "en") -> str:
    return menu_label(kind, "menu" if kind == "config" else "init", option, language)


# --- a VT house -----------------------------------------------------------------------------------

ZONES: tuple[tuple[str, str, bool], ...] = (
    ("za", "Zone A", True),
    ("zb", "Zone B", True),
    ("zc", "Zone C", False),
)
"""(entry id, title, counted by VT's central boiler)."""


def vt_house(
    hass: HomeAssistant,
    zones: Sequence[tuple[str, str, bool]] = ZONES,
    *,
    loaded: bool = True,
    central: bool = True,
    boiler: bool = True,
    configured: Any = True,
    count: str | None = "1",
    power: str | None = "0",
) -> None:
    """VT, as the plugin reads it: loaded or not, its central configuration, its thermostats
    (entry id, title, counted), its boiler sensor and its two thresholds (``None``: not there)."""
    if loaded:
        vt_loaded(hass)
    if central:
        add_vt_entry(hass, "central", central=True, counted=..., title="Central", climate=None)
    for entry_id, title, counted in zones:
        add_vt_entry(hass, entry_id, counted=counted, title=title)
    if boiler:
        add_central_boiler(hass, configured=configured)
    if count is not None:
        add_threshold(hass, "count", count)
    if power is not None:
        add_threshold(hass, "power", power)


# --- forms read back ------------------------------------------------------------------------------


def fields(result: Mapping[str, Any]) -> dict[str, tuple[Any, Any]]:
    """A form's fields: key -> (the marker, the selector or validator)."""
    schema = result.get("data_schema")
    assert schema is not None, "the form has no data_schema"
    return {str(marker.schema): (marker, validator) for marker, validator in schema.schema.items()}


def default_of(result: Mapping[str, Any], key: str) -> Any:
    """The default a form shows for ``key`` (``MISSING`` when it has none)."""
    marker = fields(result)[key][0]
    default = getattr(marker, "default", probatio.UNDEFINED)
    return MISSING if default is probatio.UNDEFINED else default()


def suggested_of(result: Mapping[str, Any], key: str) -> Any:
    """The suggested value a form shows for ``key`` (``MISSING`` when there is none)."""
    description = fields(result)[key][0].description
    if not isinstance(description, Mapping) or "suggested_value" not in description:
        return MISSING
    return description["suggested_value"]


def selector_config(result: Mapping[str, Any], key: str) -> Mapping[str, Any]:
    config: Mapping[str, Any] = fields(result)[key][1].config
    return config


def select_options(result: Mapping[str, Any], key: str) -> list[tuple[str, str]]:
    """The (value, label) pairs of a select field, in the order offered (a plain string option is
    its own label)."""
    return [
        (o, o) if isinstance(o, str) else (o["value"], o["label"])
        for o in selector_config(result, key)["options"]
    ]


# --- walking a flow -------------------------------------------------------------------------------


async def pick(manager: Any, result: Mapping[str, Any], option: str) -> Any:
    """Choose an item of a menu."""
    return await manager.async_configure(result["flow_id"], {"next_step_id": option})


async def send(manager: Any, result: Mapping[str, Any], answers: Mapping[str, Any]) -> Any:
    """Submit a form."""
    return await manager.async_configure(result["flow_id"], dict(answers))
