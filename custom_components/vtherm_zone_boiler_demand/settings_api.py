"""The plugin's settings in the VTherm Dashboard's tab: two commands, for administrators only.

``settings`` reads the pages of the options flow as the tab draws them; ``settings/save`` saves one
page. Nothing here knows a field, a default, a range, a check or a text of its own: the pages and
their fields are ``options.FIELDS`` at the level shown (``shown_fields``), the values are
``form_values``, the checks are ``form_errors`` and ``first_problem``, the changes are
``apply_form`` and ``alone_from_answer``, and the texts are the ``options`` translations of the
options flow in the language asked (English where a text is missing), the selectors the options
flow draws. So a save here has the effect of "Save and finish" in the options flow, and the running
plugin applies it live through the entry's update listener, without a reload.

**Safe by what it refuses.** A key not shown on the page, a value of the wrong type, a value out of
its range or a pair that does not fit: the answer is ``{"saved": false, "errors": {...}}`` with a
text for each, and nothing is stored (all of a save's fields or none, and a pair that
depends on each other stands on one page). A save carries every field its page shows; the zones'
ticks left out stay as they are stored. The boiler's pump is shown by its name and changed only in
the options flow: a save that carries it is refused, any other keeps it. A save made from older
settings (another editor, or another unit) is refused with the error ``changed``: the revision the
page was read with covers the stored settings and the temperature unit. The zones' switches'
``joining`` is outside the revision and is always kept (``merged``). The level a page is shown at is
the page's draft: a save stores it with the page, reading never does.

The revision is compared and the entry written with no ``await`` between them, so no other editor
can slip in. Loading the texts is Home Assistant's own cached translation read (an executor job).
No value of the user's is logged.
"""

from __future__ import annotations

import hashlib
import math
import re
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, Any, Final

import probatio
from homeassistant.components.websocket_api import async_register_command
from homeassistant.components.websocket_api.connection import ActiveConnection
from homeassistant.components.websocket_api.decorators import (
    async_response,
    require_admin,
    websocket_command,
)
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import ATTR_FRIENDLY_NAME
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.translation import async_get_translations
from homeassistant.util.hass_dict import HassKey

from .config_flow import (
    ZonesNote,
    ZonesOffer,
    error_placeholders,
    field_entry,
    field_label,
    field_placeholders,
    option_text,
    zones_offer,
)
from .const import DOMAIN
from .options import (
    ADVANCED_STEPS,
    ALONE,
    LEVEL,
    LEVEL_ADVANCED,
    LEVELS,
    RESTORE,
    Degrees,
    OptionField,
    Section,
    Step,
    alone_from_answer,
    apply_form,
    clean_options,
    field_of,
    first_problem,
    form_errors,
    form_values,
    merged,
    revision,
    shown_fields,
)
from .units import degrees_of
from .websocket_api import NOT_RUNNING

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry

__all__ = [
    "BAD_PAGE",
    "CHANGED",
    "COMMAND",
    "SAVE_COMMAND",
    "ApiError",
    "async_register",
    "settings_view",
    "view_revision",
]

COMMAND: Final = f"{DOMAIN}/settings"
"""The reading command's name, as the tab (``frontend/src/settings.ts``) sends it."""
SAVE_COMMAND: Final = f"{DOMAIN}/settings/save"
CHANGED: Final = "changed"
"""The error code of a save made from settings that changed meanwhile (or from another unit)."""
BAD_PAGE: Final = "bad_page"
"""The error code of a save for a page the level shown does not offer, or none."""

_REGISTERED: HassKey[bool] = HassKey(f"{DOMAIN}_settings_websocket")
_BASE: Final = "base"
"""The key of an error that stands on none of the page's fields."""
_LANGUAGE: Final = re.compile(r"[A-Za-z]{2,3}(?:[-_][A-Za-z0-9]{1,8}){0,3}")
"""What a language tag looks like; anything else is Home Assistant's own language."""
_PAGES: Final[tuple[Step, ...]] = (Step.GENERAL, Step.WHEN, *ADVANCED_STEPS)
"""The pages, in the menus' order; the advanced ones only at the advanced level."""


class ApiError(StrEnum):
    """An error text of the commands that is no ``OptionError`` (``selector.settings_error``)."""

    UNKNOWN_FIELD = "unknown_field"
    WRONG_TYPE = "wrong_type"


@dataclass(frozen=True, slots=True)
class _Texts:
    """The plugin's translations in one language, English where one is missing."""

    language: str
    options: Mapping[str, str]
    selector: Mapping[str, str]


async def _async_texts(hass: HomeAssistant, language: str) -> _Texts:
    """The options and selector translations in ``language``. Home Assistant reads and caches them
    in an executor job, adding English for what ``language`` lacks."""
    options = await async_get_translations(hass, language, "options", [DOMAIN])
    selector = await async_get_translations(hass, language, "selector", [DOMAIN])
    return _Texts(language, options, selector)


def _language(hass: HomeAssistant, asked: object) -> str:
    """The language asked when it is a language tag, else Home Assistant's own."""
    if isinstance(asked, str) and _LANGUAGE.fullmatch(asked):
        return asked.replace("_", "-")
    return str(hass.config.language)


def _step_text(
    texts: _Texts, step: Step, kind: str, section: Section | None = None, key: str | None = None
) -> str:
    """A text of the options flow: ``step.<step>[.sections.<section>].<kind>[.<key>]``; empty when
    missing."""
    path = f"component.{DOMAIN}.options.step.{step.value}"
    if section is not None:
        path += f".sections.{section.value}"
    path += f".{kind}" if key is None else f".{kind}.{key}"
    text = texts.options.get(path)
    return text if isinstance(text, str) else ""


def _filled(text: str, placeholders: Mapping[str, str]) -> str:
    """``text`` with its ``{name}`` placeholders put in, as Home Assistant's own forms put them."""
    for name, value in placeholders.items():
        text = text.replace("{" + name + "}", value)
    return text


def _running_entry(hass: HomeAssistant) -> ConfigEntry | None:
    """The loaded entry whose runtime has not stopped; there is at most one entry."""
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.state is not ConfigEntryState.LOADED:
            continue
        runtime = getattr(entry, "runtime_data", None)
        if runtime is not None and not runtime.stopped:
            return entry
    return None


def view_revision(options: object, degrees: Degrees) -> str:
    """What a page read is saved against: the stored settings (``options.revision``) and the unit
    their differences are shown in, so a save after the unit changed is refused as well."""
    text = f"{revision(options)}|{degrees.symbol}"
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


# The view


def _pages_at(level: str) -> tuple[Step, ...]:
    """The pages the level shows."""
    return _PAGES if level == LEVEL_ADVANCED else (Step.GENERAL, Step.WHEN)


def _number_selector(item: OptionField, degrees: Degrees, texts: _Texts) -> dict[str, Any]:
    """A number's selector as the options flow draws it, in box mode with no range (the server
    checks it and says the range), the votes' unit already translated."""
    _marker, selector = field_entry(item, None, degrees, ranged=False)
    serialized: Any = selector.serialize()["selector"]
    kind, config = next(iter(serialized.items()))
    config = dict(config)
    key = config.pop("translation_key", None)
    if key is not None:  # the votes: the form's own translation key, here the text itself
        unit = config.get("unit_of_measurement", "")
        path = f"component.{DOMAIN}.selector.{key}.unit_of_measurement.{unit}"
        config["unit_of_measurement"] = texts.selector.get(path, "")
    return {kind: config}


def _entity_name(hass: HomeAssistant, entity_id: object) -> str | None:
    """An entity as the page shows it: its name, its id when it has none or is not there; None
    without one."""
    if not isinstance(entity_id, str):
        return None
    state = hass.states.get(entity_id)
    name = state.attributes.get(ATTR_FRIENDLY_NAME) if state is not None else None
    return name if isinstance(name, str) and name else entity_id


def _field(
    hass: HomeAssistant,
    item: OptionField,
    value: object,
    degrees: Degrees,
    texts: _Texts,
    placeholders: Mapping[str, str],
) -> dict[str, Any]:
    """One setting of a page: its texts, the value now, its selector. An entity (the pump) is
    shown by its name; the page draws that selector as read-only."""
    selector: dict[str, Any]
    if item.entity:
        selector, value = {"entity": {}}, _entity_name(hass, value)
    elif item.flag:
        selector = {"boolean": {}}
    else:
        selector = _number_selector(item, degrees, texts)
    name = _step_text(texts, item.step, "data", item.section, item.key)
    description = _step_text(texts, item.step, "data_description", item.section, item.key)
    return {
        "key": item.key,
        "name": _filled(name, placeholders) or item.key,
        "description": _filled(description, placeholders),
        "value": value,
        "selector": selector,
        "optional": item.optional,
    }


def _extra_field(
    step: Step,
    key: str,
    value: object,
    selector: dict[str, Any],
    texts: _Texts,
    placeholders: Mapping[str, str],
    *,
    optional: bool,
) -> dict[str, Any]:
    """A field of a page that is no ``OptionField``: the level, the restore tick, small zones."""
    name = _step_text(texts, step, "data", key=key)
    description = _step_text(texts, step, "data_description", key=key)
    return {
        "key": key,
        "name": _filled(name, placeholders) or key,
        "description": _filled(description, placeholders),
        "value": value,
        "selector": selector,
        "optional": optional,
    }


def _plain_section(fields: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The one section of a page that has none: no id, no texts of its own."""
    return [{"id": None, "name": "", "description": "", "fields": fields}] if fields else []


def _general_page(
    stored: Mapping[str, Any], texts: _Texts, placeholders: Mapping[str, str]
) -> list[dict[str, Any]]:
    """General: the level (the stored one is the value), and the tick that restores the advanced
    settings to their defaults."""
    values = form_values(stored, Step.GENERAL)
    levels = [
        {"value": level, "label": option_text(texts.selector, LEVEL, level)} for level in LEVELS
    ]
    return _plain_section(
        [
            _extra_field(
                Step.GENERAL,
                LEVEL,
                values[LEVEL],
                {"select": {"options": levels, "mode": "list"}},
                texts,
                placeholders,
                optional=False,
            ),
            _extra_field(
                Step.GENERAL, RESTORE, False, {"boolean": {}}, texts, placeholders, optional=False
            ),
        ]
    )


def _zones_page(
    stored: Mapping[str, Any],
    offer: ZonesOffer,
    texts: _Texts,
    placeholders: Mapping[str, str],
) -> list[dict[str, Any]]:
    """Small zones: the zones VT's central boiler counts, those ticked now as the value. With none
    on offer the page has no field (its note says why)."""
    if not offer.choices:
        return []
    ids = [choice["value"] for choice in offer.choices]
    ticked = [item for item in form_values(stored, Step.ZONES)[ALONE] if item in ids]
    options = [{"value": choice["value"], "label": choice["label"]} for choice in offer.choices]
    return _plain_section(
        [
            _extra_field(
                Step.ZONES,
                ALONE,
                ticked,
                {"select": {"options": options, "multiple": True, "mode": "list"}},
                texts,
                placeholders,
                optional=True,
            )
        ]
    )


def _sections(
    hass: HomeAssistant,
    step: Step,
    options: Mapping[str, Any],
    degrees: Degrees,
    texts: _Texts,
    placeholders: Mapping[str, str],
) -> list[dict[str, Any]]:
    """The sections of a page of settings: those with a field shown at the level, in the form's
    order; fields with no section stand in one without an id."""
    values = form_values(options, step, degrees)
    sections: list[dict[str, Any]] = []
    current: Section | None = None
    for item in shown_fields(options, step):
        if not sections or item.section != current:
            current = item.section
            name = description = ""
            if current is not None:
                name = _step_text(texts, step, "name", current)
                description = _step_text(texts, step, "description", current)
            sections.append(
                {
                    "id": current.value if current is not None else None,
                    "name": _filled(name, placeholders),
                    "description": _filled(description, placeholders),
                    "fields": [],
                }
            )
        sections[-1]["fields"].append(
            _field(hass, item, values[item.key], degrees, texts, placeholders)
        )
    return sections


def _page(
    hass: HomeAssistant,
    step: Step,
    stored: Mapping[str, Any],
    shown: Mapping[str, Any],
    degrees: Degrees,
    offer: ZonesOffer,
    texts: _Texts,
    placeholders: Mapping[str, str],
) -> dict[str, Any]:
    """One page: its texts and its sections. ``stored``: the options as stored (their values are
    what the page shows); ``shown``: the same at the level the page is shown at."""
    if step is Step.GENERAL:
        sections = _general_page(stored, texts, placeholders)
    elif step is Step.ZONES:
        sections = _zones_page(stored, offer, texts, placeholders)
        note = ZonesNote.SOME if offer.choices else (offer.note or ZonesNote.NONE)
        placeholders = {
            **placeholders,
            "note": option_text(texts.selector, "zones_note", note.value),
        }
    else:
        sections = _sections(hass, step, shown, degrees, texts, placeholders)
    return {
        "id": step.value,
        "title": _filled(_step_text(texts, step, "title"), placeholders),
        "description": _filled(_step_text(texts, step, "description"), placeholders),
        "sections": sections,
    }


def settings_view(
    hass: HomeAssistant, entry: ConfigEntry, texts: _Texts, level: str | None = None
) -> dict[str, Any]:
    """The answer of the reading command and the view a save returns: the pages at ``level`` (the
    stored level when None or unknown), the settings as stored, the revision to save against. Reads
    only."""
    degrees = degrees_of(hass)
    stored, _problems = clean_options(entry.options)
    shown_level = level if level in LEVELS else stored[LEVEL]
    shown = {**stored, LEVEL: shown_level}
    offer = zones_offer(hass)
    placeholders = field_placeholders(degrees, texts.language)
    pages = [
        _page(hass, step, stored, shown, degrees, offer, texts, placeholders)
        for step in _pages_at(shown_level)
    ]
    return {
        "revision": view_revision(entry.options, degrees),
        "level": shown_level,
        "stored_level": stored[LEVEL],
        "unit": degrees.symbol,
        "pages": pages,
    }


# The save


def _finite(value: object) -> bool:
    """Whether ``value`` is a finite number (a bool is none)."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return False
    try:
        return math.isfinite(float(value))
    except OverflowError:
        return False


def _page_keys(
    step: Step, shown: Mapping[str, Any], offer: ZonesOffer
) -> dict[str, OptionField | None]:
    """The keys a save of ``step`` may carry, each with its setting (None for the level, the
    restore tick and the small zones). Not the pump: it is changed in the options flow only."""
    if step is Step.GENERAL:
        return {LEVEL: None, RESTORE: None}
    if step is Step.ZONES:
        return {ALONE: None} if offer.choices else {}
    return {item.key: item for item in shown_fields(shown, step) if not item.entity}


def _right_type(key: str, value: object, item: OptionField | None) -> bool:
    """Whether ``value`` is the kind of value the field holds: a level, a bool, a list of zone ids,
    a finite number, or (the power pair only) nothing."""
    if key == LEVEL:
        return isinstance(value, str) and value in LEVELS
    if key == ALONE:
        return isinstance(value, list | tuple) and all(
            isinstance(entry, str) and entry for entry in value
        )
    if key == RESTORE or (item is not None and item.flag):
        return isinstance(value, bool)
    if item is not None and item.optional and value is None:
        return True
    return _finite(value)


def _api_text(texts: _Texts, code: ApiError, key: str, placeholders: Mapping[str, str]) -> str:
    """The text of an ``ApiError``, its ``{field}`` the setting's name."""
    item = field_of(key)
    label = field_label(texts.options, "options", item) if item is not None else key
    text = option_text(texts.selector, "settings_error", code.value)
    return _filled(text, {**placeholders, "field": label})


def _error_text(
    texts: _Texts,
    code: str,
    candidate: Mapping[str, Any],
    step: Step,
    key: str,
    degrees: Degrees,
    placeholders: Mapping[str, str],
) -> str:
    """The text of an ``OptionError`` on ``key``: the options flow's, with the setting's name, the
    range and the other setting as the flow names them, in the user's unit."""
    text = texts.options.get(f"component.{DOMAIN}.options.error.{code}") or code
    found = dict(placeholders)
    item = field_of(key)
    if item is not None:
        found.update(
            error_placeholders(
                texts.options, "options", candidate, step, item, code, degrees, texts.language
            )
        )
    return _filled(text, found)


def _offered(asked: object, offer: ZonesOffer) -> list[str]:
    """The zone ids the page offered (as it sent them back, without any that VT does not have),
    else those on offer now."""
    if isinstance(asked, list | tuple):
        return [
            item
            for item in asked
            if isinstance(item, str) and (offer.existing is None or item in offer.existing)
        ]
    return [choice["value"] for choice in offer.choices]


def _save(
    hass: HomeAssistant, entry: ConfigEntry, texts: _Texts, step: Step, msg: Mapping[str, Any]
) -> dict[str, Any]:
    """Check one page and, when it is whole and right, store it. No ``await``: nothing can change
    the entry between the checks and the write."""
    degrees = degrees_of(hass)
    stored, _problems = clean_options(entry.options)
    level: str = msg["level"]
    shown = {**stored, LEVEL: level}
    offer = zones_offer(hass)
    placeholders = field_placeholders(degrees, texts.language)
    values: Mapping[str, Any] = msg["values"]
    keys = _page_keys(step, shown, offer)

    refused: dict[str, str] = {}
    for key, value in values.items():
        if key not in keys:
            refused[str(key)] = _api_text(texts, ApiError.UNKNOWN_FIELD, str(key), placeholders)
        elif not _right_type(key, value, keys[key]):
            refused[key] = _api_text(texts, ApiError.WRONG_TYPE, key, placeholders)
    if refused:
        return {"saved": False, "errors": refused}

    base: Mapping[str, Any] = shown
    answers: dict[str, Any] = dict(values)
    if step is Step.GENERAL:
        base = stored
        answers = {LEVEL: values.get(LEVEL, level), RESTORE: values.get(RESTORE, False)}
        applied = apply_form(base, step, answers, degrees)
    elif step is Step.ZONES and ALONE not in values:
        applied = shown  # no answer about the zones: their ticks stay as they are stored
    elif step is Step.ZONES:
        offered = _offered(msg.get("offered"), offer)
        alone = alone_from_answer(stored.get(ALONE), offered, values[ALONE], offer.existing)
        applied = {**shown, ALONE: alone}
    else:
        applied = apply_form(base, step, answers, degrees)

    errors = form_errors(base, step, answers, degrees) if step is not Step.ZONES else {}
    where = step
    if not errors:
        problem = first_problem(applied)
        if problem is not None:
            where, errors = problem
    if errors:
        return {
            "saved": False,
            "errors": {
                (key if key in keys else _BASE): _error_text(
                    texts, code, applied, where, key, degrees, placeholders
                )
                for key, code in errors.items()
            },
        }
    hass.config_entries.async_update_entry(entry, options=merged(applied, entry.options))
    return {"saved": True, "view": settings_view(hass, entry, texts)}


# The commands


@websocket_command(
    {
        probatio.Required("type"): COMMAND,
        probatio.Optional("language"): str,
        probatio.Optional("level"): probatio.In(LEVELS),
    }
)
@require_admin
@async_response
async def ws_settings(
    hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]
) -> None:
    """The settings page: the pages at the level asked (the stored one by default), read from the
    stored options; nothing is stored."""
    if _running_entry(hass) is None:
        connection.send_error(msg["id"], NOT_RUNNING, "The plugin is not running")
        return
    texts = await _async_texts(hass, _language(hass, msg.get("language")))
    entry = _running_entry(hass)  # the texts were awaited: the plugin may have stopped meanwhile
    if entry is None:
        connection.send_error(msg["id"], NOT_RUNNING, "The plugin is not running")
        return
    connection.send_result(msg["id"], settings_view(hass, entry, texts, msg.get("level")))


@websocket_command(
    {
        probatio.Required("type"): SAVE_COMMAND,
        probatio.Optional("language"): str,
        probatio.Required("revision"): str,
        probatio.Required("level"): probatio.In(LEVELS),
        probatio.Required("page"): str,
        probatio.Required("values"): dict,
        probatio.Optional("offered"): [str],
    }
)
@require_admin
@async_response
async def ws_settings_save(
    hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]
) -> None:
    """Save one page. Refused, nothing stored: the plugin not running (``not_running``), settings
    or unit changed since the page was read (``changed``), a page the level does not offer
    (``bad_page``). Refused with the errors (``saved`` false): a key not on the page, a wrong type,
    a value out of its range, a pair that does not fit. Else stored as the options flow stores it,
    and the new view returned."""
    if _running_entry(hass) is None:
        connection.send_error(msg["id"], NOT_RUNNING, "The plugin is not running")
        return
    texts = await _async_texts(hass, _language(hass, msg.get("language")))
    # From here to the write nothing is awaited: the revision is checked on what is stored now.
    entry = _running_entry(hass)
    if entry is None:
        connection.send_error(msg["id"], NOT_RUNNING, "The plugin is not running")
        return
    if msg["revision"] != view_revision(entry.options, degrees_of(hass)):
        connection.send_error(msg["id"], CHANGED, "The settings changed meanwhile")
        return
    page = _page_named(msg["page"], msg["level"])
    if page is None:
        connection.send_error(msg["id"], BAD_PAGE, "This page is not offered")
        return
    connection.send_result(msg["id"], _save(hass, entry, texts, page, msg))


def _page_named(name: str, level: str) -> Step | None:
    """The page ``name`` when the level offers it, else None."""
    for step in _pages_at(level):
        if step.value == name:
            return step
    return None


@callback
def async_register(hass: HomeAssistant) -> None:
    """Register the two commands, once per run of Home Assistant."""
    if hass.data.get(_REGISTERED):
        return
    async_register_command(hass, ws_settings)
    async_register_command(hass, ws_settings_save)
    hass.data[_REGISTERED] = True
