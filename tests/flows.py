"""Helpers for the flow tests (the setup's and the options'): the translations read in the test,
a VT house dressed in Home Assistant, forms read back, menus walked.

Nothing here is the plugin's code. Texts are asserted through the translation files, never as a
copied sentence; every name is generic.
"""

from __future__ import annotations

import json
import math
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from unittest.mock import patch

import probatio
import pytest
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import section

from custom_components.vtherm_zone_boiler_demand import config_flow as config_flow_module
from custom_components.vtherm_zone_boiler_demand import options as options_module
from custom_components.vtherm_zone_boiler_demand.options import OptionError
from tests.vt_fakes import (
    VT_DOMAIN,
    add_link,
    add_threshold,
    add_vt_entry,
    central_infos,
    vt_loaded,
)

TRANSLATIONS = (
    Path(__file__).resolve().parents[1] / "custom_components/vtherm_zone_boiler_demand/translations"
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
    step (``menu`` or ``init``)."""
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
    infos: Mapping[str, Any] | None = None,
    count: str | None = "1",
    power: str | None = "0",
    power_unit: str = "W",
    data: Mapping[str, Mapping[str, Any]] | None = None,
) -> None:
    """VT, as the plugin reads it: loaded or not, its central configuration, its thermostats
    (entry id, title, counted), one link that carries VT's merged configuration (``boiler``: with
    both commands, or ``infos`` as given; False: no link yet, as in the setup before VT has made
    any) and its two thresholds (``None``: not there), the power one in ``power_unit``."""
    if loaded:
        vt_loaded(hass)
    if central:
        add_vt_entry(hass, "central", central=True, counted=..., title="Central", climate=None)
    for entry_id, title, counted in zones:
        add_vt_entry(
            hass, entry_id, counted=counted, title=title, data=dict((data or {}).get(entry_id, {}))
        )
    if boiler:
        add_link(hass, "link-a", entry_infos=central_infos() if infos is None else dict(infos))
    if count is not None:
        add_threshold(hass, "count", count)
    if power is not None:
        add_threshold(hass, "power", power, power_unit)


@contextmanager
def vt_entries_unreadable(hass: HomeAssistant) -> Iterator[None]:
    """VT's config entries cannot be listed (anything else is listed as it is)."""
    original = hass.config_entries.async_entries

    def listing(domain: str | None = None, *args: Any, **kwargs: Any) -> Any:
        if domain == VT_DOMAIN:
            raise RuntimeError("unreadable")
        return original(domain, *args, **kwargs)

    with patch.object(hass.config_entries, "async_entries", side_effect=listing):
        yield


_OOR = OptionError.OUT_OF_RANGE.value

ERROR_CASES: list[tuple[str, dict[str, Any], dict[str, str]]] = [
    ("nan-limit", {"limit_k": math.nan}, {"temperature": _OOR}),
    ("limit-over", {"limit_k": 2.05}, {"temperature": _OOR}),
    ("end-over", {"end_k": 0.55}, {"temperature": _OOR}),
    ("lasts-over", {"lasts_min": 61}, {"temperature": _OOR}),
    ("nan-hysteresis", {"hysteresis_w": math.nan}, {"power": _OOR}),
    ("hysteresis-under", {"hysteresis_w": -1}, {"power": _OOR}),
    ("hysteresis-over", {"hysteresis_w": 5001}, {"power": _OOR}),
    ("nan-heat-minutes", {"overrun_min": math.nan}, {"common": _OOR}),
    ("pump-chosen-none-picked", {"overrun_by": "entity"}, {"common": "wrong_entity"}),
]
"""Wrong answers the home page refuses, in either flow: (id, what is typed, the errors as the form
shows them: on the section a field stands in)."""


def patch_everywhere(monkeypatch: pytest.MonkeyPatch, name: str, value: Any) -> None:
    """Replace ``name`` in the options module and in the flow module when it imported it by name
    (the plan does not say which way the flows import the checks)."""
    monkeypatch.setattr(options_module, name, value)
    if hasattr(config_flow_module, name):
        monkeypatch.setattr(config_flow_module, name, value)


def relay(power: object = 1000, cycle_min: object = 5, unit: str = "W") -> dict[str, Any]:
    """The entry data of a thermostat over relays: it has a percentage, a cycle and a power."""
    return {
        "thermostat_type": "thermostat_over_switch",
        "cycle_min": cycle_min,
        "device_power": power,
        "power_unit": unit,
    }


def no_percent(power: object = 1000) -> dict[str, Any]:
    """A thermostat over a climate that VT gives no percentage for."""
    return {
        "thermostat_type": "thermostat_over_climate",
        "auto_regulation_mode": "auto_regulation_strong",
        "device_power": power,
        "power_unit": "W",
    }


# --- forms read back ------------------------------------------------------------------------------


def _walk(result: Mapping[str, Any]) -> Iterator[tuple[str | None, Any, Any]]:
    """Every field of a form with the id of the section it stands in (None: outside any): the
    sections themselves are not yielded."""
    schema = result.get("data_schema")
    assert schema is not None, "the form has no data_schema"
    for marker, validator in schema.schema.items():
        if isinstance(validator, section):
            for inner, selector in validator.schema.schema.items():
                yield str(marker.schema), inner, selector
        else:
            yield None, marker, validator


def fields(result: Mapping[str, Any]) -> dict[str, tuple[Any, Any]]:
    """A form's fields, those inside sections too: key -> (the marker, the selector or
    validator). The sections are not fields: ``sections_of`` lists them."""
    return {str(marker.schema): (marker, validator) for _, marker, validator in _walk(result)}


def sections_of(result: Mapping[str, Any]) -> dict[str, list[str]]:
    """A form's sections, in order, each with the keys of its fields in order."""
    found: dict[str, list[str]] = {}
    schema = result.get("data_schema")
    assert schema is not None, "the form has no data_schema"
    for marker, validator in schema.schema.items():
        if isinstance(validator, section):
            found[str(marker.schema)] = [str(inner.schema) for inner in validator.schema.schema]
    return found


def section_options(result: Mapping[str, Any], name: str) -> Mapping[str, Any]:
    """The options of one section of a form (``collapsed``)."""
    schema = result.get("data_schema")
    assert schema is not None, "the form has no data_schema"
    for marker, validator in schema.schema.items():
        if isinstance(validator, section) and str(marker.schema) == name:
            return dict(validator.options)
    raise AssertionError(f"no section {name}")


def sectioned(result: Mapping[str, Any], answers: Mapping[str, Any]) -> dict[str, Any]:
    """Flat answers as Home Assistant's frontend sends them for this form: the fields of a section
    inside it, every section of the form present (a section left out is sent empty, as the frontend
    does). A key the form has not stays at the top; a section given whole is kept."""
    schema = result.get("data_schema")
    if schema is None:
        return dict(answers)
    where = {str(inner.schema): name for name, inner, _ in _walk(result) if name}
    sent: dict[str, Any] = {name: {} for name in sections_of(result)}
    for key, value in answers.items():
        if key in where:
            sent[where[key]][key] = value
        elif key in sent and isinstance(value, Mapping):
            sent[key].update(value)
        else:
            sent[key] = value
    return sent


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


def shown_of(result: Mapping[str, Any], key: str) -> Any:
    """The value a form shows for ``key``: its default, else its suggested value (``MISSING`` when
    it shows none)."""
    shown = default_of(result, key)
    return suggested_of(result, key) if shown is MISSING else shown


def field_label(kind: str, step: str, key: str, language: str = "en") -> str:
    """The label of a form field in the translations (``kind``: ``config`` or ``options``),
    wherever it stands: in a section of the step or directly in it."""
    node = translations(language)[kind]["step"][step]
    for name in node.get("sections", {}):
        if key in node["sections"][name]["data"]:
            label: str = node["sections"][name]["data"][key]
            return label
    label = node["data"][key]
    return label


def error_text(kind: str, code: str, language: str = "en", **names: str) -> str:
    """The text ``<kind>.error.<code>`` with its ``{name}`` placeholders filled."""
    text: str = translations(language)[kind]["error"][code]
    for name, value in names.items():
        text = text.replace("{" + name + "}", value)
    return text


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


def conditions(result: Mapping[str, Any], key: str) -> set[tuple[str, object]]:
    """The conditions under which a form shows ``key``, as (other field, its value; a tuple where
    any one of several will do); none when it is always shown."""
    visible = getattr(fields(result)[key][0], "visible", None)
    if visible is None:
        return set()
    listed = visible if isinstance(visible, list) else [visible]
    assert all(c.get("operator", "eq") in ("eq", "in") for c in listed), listed
    return {
        (c["field"], tuple(c["value"]) if c.get("operator") == "in" else c["value"]) for c in listed
    }


def error_codes(result: Mapping[str, Any]) -> dict[str, str]:
    return dict(result["errors"] or {})


# --- walking a flow -------------------------------------------------------------------------------


async def pick(manager: Any, result: Mapping[str, Any], option: str) -> Any:
    """Choose an item of a menu."""
    return await manager.async_configure(result["flow_id"], {"next_step_id": option})


async def send(manager: Any, result: Mapping[str, Any], answers: Mapping[str, Any]) -> Any:
    """Submit a form: flat answers are put in their sections (``sectioned``)."""
    return await manager.async_configure(result["flow_id"], sectioned(result, answers))
