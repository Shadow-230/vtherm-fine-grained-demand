"""The plugin's settings in the VTherm Dashboard's tab: two commands, for administrators only.

``settings`` reads two pages as the tab draws them: "Home", the options flow's page, and "Zones",
one section for each zone VT's central boiler counts, with the fields of the flow's page of one
zone, their keys ``<zone id>.<key>``. ``settings/save`` saves one page. Nothing here knows a
field, a default, a range, a check or a text of its own: the fields are ``options.FIELDS`` and
``options.ZONE_FIELDS``, the values ``form_values`` and ``shown_zone``, the checks
``form_errors`` and ``first_problem``, the changes ``apply_form`` and ``apply_zone``, and the
texts the ``options`` translations of the options flow in the language asked (English where a
text is missing). So a save here has the effect of "Save and finish" in the options flow, and the
running plugin applies it live through the entry's update listener, without a reload.

A field that depends on a choice carries the choice as its condition: it is shown when every pair of
``when`` holds, or every pair of ``or_when`` where that is not empty; a hidden one is sent with its
value. How the overrun is told is not asked here: the page shows the field in force.

**Safe by what it refuses.** A key that does not stand on the page for the choices made, a value
of the wrong type, a value out of its range or one that does not fit another: the answer is
``{"saved": false, "errors": {...}}`` with a text for each, and nothing is stored. A save of
"Zones" writes only the zones whose answers differ from what is stored. The entities chosen (the
boiler's pump, the one that holds the heating off) are shown by their names, only where one is
chosen, and changed only in the options flow: a save that carries one is refused, any other keeps
them. A save made from older settings (another editor, another unit, or other zones) is
refused with the error ``changed``: the revision the page was read with covers the stored
settings, the temperature unit and the zones shown.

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
    ZONE_NOTES,
    ZonesOffer,
    async_pictures,
    error_placeholders,
    field_entry,
    field_label,
    field_placeholders,
    option_text,
    page_notes,
    shown_zone,
    way_choices,
    zones_offer,
)
from .const import DOMAIN
from .options import (
    FIELDS,
    LIMIT_BY,
    NO_DRIFT_TOLERANCE,
    OVERRUN_BY,
    OWN_KEYS,
    START_BY,
    WAY,
    ZONE_FIELDS,
    Degrees,
    OptionField,
    Section,
    Step,
    apply_form,
    apply_zone,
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
from .vt_boundary import read_central
from .websocket_api import NOT_RUNNING
from .zones import VtZone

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
"""The error code of a save for a page there is none of."""

_REGISTERED: HassKey[bool] = HassKey(f"{DOMAIN}_settings_websocket")
_BASE: Final = "base"
"""The key of an error that stands on none of the page's fields."""
_LANGUAGE: Final = re.compile(r"[A-Za-z]{2,3}(?:[-_][A-Za-z0-9]{1,8}){0,3}")
"""What a language tag looks like; anything else is Home Assistant's own language."""
_PAGES: Final[tuple[Step, ...]] = (Step.HOME, Step.ZONES)
"""The pages, in the menus' order."""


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


def view_revision(options: object, degrees: Degrees, zones: tuple[VtZone, ...]) -> str:
    """What a page read is saved against: the stored settings (``options.revision``), the unit
    their differences are shown in, and the zones shown with whether VT gives each a percentage,
    so a save after any of them changed is refused."""
    shown = ",".join(f"{zone.unique_id}:{zone.has_percent}" for zone in zones)
    text = f"{revision(options)}|{degrees.symbol}|{shown}"
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


# The view


def _entity_name(hass: HomeAssistant, entity_id: object) -> str | None:
    """An entity as the page shows it: its name, its id when it has none or is not there; None
    without one."""
    if not isinstance(entity_id, str):
        return None
    state = hass.states.get(entity_id)
    name = state.attributes.get(ATTR_FRIENDLY_NAME) if state is not None else None
    return name if isinstance(name, str) and name else entity_id


def _selector(
    item: OptionField, degrees: Degrees, texts: _Texts, choices: tuple[str, ...]
) -> dict[str, Any]:
    """A field's selector as the options flow draws it, a choice with its labels."""
    if item.entity:
        return {"entity": {}}
    if item.flag:
        return {"boolean": {}}
    if item.choices:
        options = [
            {"value": value, "label": option_text(texts.selector, item.key, value)}
            for value in choices
        ]
        return {"select": {"options": options, "mode": "list"}}
    _marker, selector = field_entry(item, None, degrees)
    serialized: Any = selector.serialize()["selector"]
    return dict(serialized)


def _home_sections(
    hass: HomeAssistant,
    stored: Mapping[str, Any],
    degrees: Degrees,
    texts: _Texts,
    placeholders: Mapping[str, str],
) -> list[dict[str, Any]]:
    """The sections of "Home", with the fields in force: of the two that tell the overrun only
    one, no choice between them, and before its text what the choice's says; an entity only where
    one is chosen, else its section goes too when nothing is left in it."""
    values = form_values(stored, Step.HOME, degrees)
    sections: list[dict[str, Any]] = []
    current: Section | None = None
    overrun = _filled(
        _step_text(texts, Step.HOME, "data_description", Section.COMMON, OVERRUN_BY), placeholders
    )
    for item in shown_fields(FIELDS, values):
        if item.key == OVERRUN_BY or (item.entity and values[item.key] is None):
            continue
        if item.section is not None and item.section != current:
            current = item.section
            name = _step_text(texts, Step.HOME, "name", current)
            description = _step_text(texts, Step.HOME, "description", current)
            sections.append(
                {
                    "id": current.value,
                    "name": _filled(name, placeholders),
                    "description": _filled(description, placeholders),
                    "fields": [],
                }
            )
        value = values[item.key]
        name = _step_text(texts, Step.HOME, "data", item.section, item.key)
        description = _filled(
            _step_text(texts, Step.HOME, "data_description", item.section, item.key), placeholders
        )
        if item.when and item.when[0][0] == OVERRUN_BY:
            description = "\n\n".join(filter(None, (overrun, description)))
        sections[-1]["fields"].append(
            {
                "key": item.key,
                "name": _filled(name, placeholders) or item.key,
                "description": description,
                "value": _entity_name(hass, value) if item.entity else value,
                "selector": _selector(item, degrees, texts, item.choices),
                "when": [],
                "or_when": [],
            }
        )
    return sections


def _pairs(unique_id: str, case: tuple[tuple[str, object], ...]) -> list[dict[str, object]]:
    """The conditions of one case, each on a field of the same zone."""
    return [{"field": f"{unique_id}.{key}", "value": value} for key, value in case]


def _zone_sections(
    stored: Mapping[str, Any],
    offer: ZonesOffer,
    degrees: Degrees,
    texts: _Texts,
    delay_s: float | None,
) -> list[dict[str, Any]]:
    """One section for each zone, every field with its condition and its value; under a zone only
    what is said of that zone."""
    sections: list[dict[str, Any]] = []
    for zone in offer.zones:
        notes = page_notes(
            offer,
            stored,
            texts.selector,
            degrees,
            texts.language,
            unique_id=zone.unique_id,
            delay_s=delay_s,
        )
        said = {
            WAY: notes["way_note"],
            LIMIT_BY: "\n\n".join(filter(None, (notes["auto"], notes["relay_note"]))),
            START_BY: "\n\n".join(filter(None, (notes["alone"], notes["relay_note_w"]))),
        }
        values = shown_zone(offer, stored, zone.unique_id, degrees)
        offered = way_choices(zone, stored)
        fields = [
            {
                "key": f"{zone.unique_id}.{item.key}",
                "name": _step_text(texts, Step.ZONE, "data", key=item.key) or item.key,
                "description": said.get(item.key, ""),
                "value": values[item.key],
                "selector": _selector(
                    item, degrees, texts, offered if item.key == WAY else item.choices
                ),
                "when": _pairs(zone.unique_id, item.when),
                "or_when": _pairs(zone.unique_id, item.or_when),
            }
            for item in ZONE_FIELDS
        ]
        sections.append(
            {"id": zone.unique_id, "name": zone.title, "description": "", "fields": fields}
        )
    return sections


def _explanations(texts: _Texts, placeholders: Mapping[str, str]) -> str:
    """What the fields of a zone mean, said once for all the zones: each field's name and text of
    the flow's page of one zone, without what is said of a zone."""
    empty = {**placeholders, **dict.fromkeys(ZONE_NOTES, "")}
    parts: list[str] = []
    for item in ZONE_FIELDS:
        text = _filled(_step_text(texts, Step.ZONE, "data_description", key=item.key), empty)
        if text := text.strip():
            name = _step_text(texts, Step.ZONE, "data", key=item.key) or item.key
            parts.append(f"**{name}**\n\n{text}")
    return "\n\n".join(parts)


def _page(
    step: Step,
    sections: list[dict[str, Any]],
    texts: _Texts,
    placeholders: Mapping[str, str],
) -> dict[str, Any]:
    """One page: its texts and its sections."""
    description = _filled(_step_text(texts, step, "description"), placeholders).strip()
    if step is Step.ZONES and sections:
        description = f"{description}\n\n{_explanations(texts, placeholders)}"
    return {
        "id": step.value,
        "title": _filled(_step_text(texts, step, "title"), placeholders),
        "description": description,
        "sections": sections,
    }


def settings_view(
    hass: HomeAssistant, entry: ConfigEntry, texts: _Texts, pictures: str = ""
) -> dict[str, Any]:
    """The answer of the reading command and the view a save returns: the pages, the revision to
    save against and the unit. ``pictures``: the address of the pictures. Reads only."""
    degrees = degrees_of(hass)
    stored, _problems = clean_options(entry.options)
    offer = zones_offer(hass)
    delay_s = read_central(hass).boiler.delay_s
    notes = page_notes(offer, stored, texts.selector, degrees, texts.language)
    placeholders = field_placeholders(notes, pictures)
    home = _home_sections(hass, stored, degrees, texts, placeholders)
    zones = _zone_sections(stored, offer, degrees, texts, delay_s)
    return {
        "revision": view_revision(entry.options, degrees, offer.zones),
        "unit": degrees.symbol,
        "pages": [
            _page(Step.HOME, home, texts, placeholders),
            _page(Step.ZONES, zones, texts, placeholders),
        ],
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


def _right_type(value: object, item: OptionField, choices: tuple[str, ...]) -> bool:
    """Whether ``value`` is the kind of value the field holds: one of the choices offered, a bool
    or a finite number; an own limit sent empty is a missing one, which the checks name."""
    if item.choices:
        return isinstance(value, str) and value in choices
    if item.flag:
        return isinstance(value, bool)
    return _finite(value) or (value is None and item.key in OWN_KEYS.values())


def _differs(answer: object, shown: object) -> bool:
    """Whether an answer is another value than the one shown."""
    if (
        isinstance(answer, int | float)
        and isinstance(shown, int | float)
        and _finite(answer)
        and _finite(shown)
    ):
        return abs(answer - shown) > NO_DRIFT_TOLERANCE
    return answer != shown


def _api_text(texts: _Texts, code: ApiError, key: str, placeholders: Mapping[str, str]) -> str:
    """The text of an ``ApiError``, its ``{field}`` the setting's name."""
    item = field_of(key.rpartition(".")[2])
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
    offer: ZonesOffer,
    unique_id: str = "",
) -> str:
    """The text of an ``OptionError`` on ``key``: the options flow's, with the setting's name and
    the numbers as the flow names them, in the user's unit."""
    text = texts.options.get(f"component.{DOMAIN}.options.error.{code}") or code
    found = dict(placeholders)
    item = field_of(key)
    if item is not None:
        found.update(
            error_placeholders(
                texts.options,
                "options",
                candidate,
                step,
                item,
                code,
                degrees,
                texts.language,
                offer,
                unique_id,
            )
        )
    return _filled(text, found)


def _check(
    values: Mapping[str, Any],
    keys: Mapping[str, tuple[OptionField, tuple[str, ...]]],
    texts: _Texts,
    placeholders: Mapping[str, str],
) -> dict[str, str]:
    """The answers that are not on the page or are no value their field can have."""
    refused: dict[str, str] = {}
    for key, value in values.items():
        if key not in keys:
            refused[str(key)] = _api_text(texts, ApiError.UNKNOWN_FIELD, str(key), placeholders)
        elif not _right_type(value, *keys[key]):
            refused[key] = _api_text(texts, ApiError.WRONG_TYPE, key, placeholders)
    return refused


def _save_home(
    stored: Mapping[str, Any],
    values: Mapping[str, Any],
    degrees: Degrees,
    texts: _Texts,
    placeholders: Mapping[str, str],
    offer: ZonesOffer,
) -> tuple[Mapping[str, Any], dict[str, str]]:
    """ "Home" with the answers applied, and why it is refused (empty when it is not). Neither the
    choice of how the overrun is told nor an entity is among its keys."""
    chosen = {**form_values(stored, Step.HOME, degrees), **values}
    chosen[OVERRUN_BY] = form_values(stored, Step.HOME, degrees)[OVERRUN_BY]
    keys = {
        item.key: (item, item.choices)
        for item in shown_fields(FIELDS, chosen)
        if not item.entity and item.key != OVERRUN_BY
    }
    if refused := _check(values, keys, texts, placeholders):
        return stored, refused
    applied = apply_form(stored, Step.HOME, values, degrees)
    errors = form_errors(stored, Step.HOME, values, degrees)
    return applied, {
        (key if key in keys else _BASE): _error_text(
            texts, code, applied, Step.HOME, key, degrees, placeholders, offer
        )
        for key, code in errors.items()
    }


def _save_zones(
    stored: Mapping[str, Any],
    values: Mapping[str, Any],
    degrees: Degrees,
    texts: _Texts,
    placeholders: Mapping[str, str],
    offer: ZonesOffer,
) -> tuple[Mapping[str, Any], dict[str, str]]:
    """ "Zones" with the answers applied, and why it is refused (empty when it is not). Only a zone
    whose answers differ from what is shown of it is written."""
    keys: dict[str, tuple[OptionField, tuple[str, ...]]] = {}
    changed: dict[str, dict[str, Any]] = {}
    for zone in offer.zones:
        shown = shown_zone(offer, stored, zone.unique_id, degrees)
        prefix = f"{zone.unique_id}."
        answers = {
            key.removeprefix(prefix): value
            for key, value in values.items()
            if key.startswith(prefix)
        }
        for item in shown_fields(ZONE_FIELDS, {**shown, **answers}):
            choices = way_choices(zone, stored) if item.key == WAY else item.choices
            keys[prefix + item.key] = item, choices
        if any(_differs(value, shown.get(key)) for key, value in answers.items()):
            changed[zone.unique_id] = answers
    if refused := _check(values, keys, texts, placeholders):
        return stored, refused
    applied = stored
    errors: dict[str, str] = {}
    for unique_id, answers in changed.items():
        changing = offer.zone(unique_id)
        found = form_errors(
            applied,
            Step.ZONE,
            answers,
            degrees,
            unique_id=unique_id,
            power_w=None if changing is None else changing.power_w,
            threshold_w=offer.threshold_w,
        )
        applied = apply_zone(applied, unique_id, answers, degrees)
        for key, code in found.items():
            errors[f"{unique_id}.{key}"] = _error_text(
                texts, code, applied, Step.ZONE, key, degrees, placeholders, offer, unique_id
            )
    return applied, errors


def _save(
    hass: HomeAssistant,
    entry: ConfigEntry,
    texts: _Texts,
    step: Step,
    values: Mapping[str, Any],
    pictures: str,
) -> dict[str, Any]:
    """Check one page and, when it is whole and right, store it. No ``await``: nothing can change
    the entry between the checks and the write."""
    degrees = degrees_of(hass)
    stored, _problems = clean_options(entry.options)
    offer = zones_offer(hass)
    notes = page_notes(offer, stored, texts.selector, degrees, texts.language)
    placeholders = field_placeholders(notes, pictures)
    save = _save_home if step is Step.HOME else _save_zones
    applied, errors = save(stored, values, degrees, texts, placeholders, offer)
    if not errors and (problem := first_problem(applied)) is not None:
        where, found = problem
        key, code = next(iter(found.items()))
        text = _error_text(texts, code, applied, where, key, degrees, placeholders, offer)
        errors = {_BASE: text}
    if errors:
        return {"saved": False, "errors": errors}
    hass.config_entries.async_update_entry(entry, options=merged(applied, entry.options))
    return {"saved": True, "view": settings_view(hass, entry, texts, pictures)}


# The commands


@websocket_command(
    {
        probatio.Required("type"): COMMAND,
        probatio.Optional("language"): str,
    }
)
@require_admin
@async_response
async def ws_settings(
    hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]
) -> None:
    """The settings pages, read from the stored options; nothing is stored."""
    if _running_entry(hass) is None:
        connection.send_error(msg["id"], NOT_RUNNING, "The plugin is not running")
        return
    texts = await _async_texts(hass, _language(hass, msg.get("language")))
    pictures = await async_pictures(hass)
    entry = _running_entry(hass)  # the texts were awaited: the plugin may have stopped meanwhile
    if entry is None:
        connection.send_error(msg["id"], NOT_RUNNING, "The plugin is not running")
        return
    connection.send_result(msg["id"], settings_view(hass, entry, texts, pictures))


@websocket_command(
    {
        probatio.Required("type"): SAVE_COMMAND,
        probatio.Optional("language"): str,
        probatio.Required("revision"): str,
        probatio.Required("page"): str,
        probatio.Required("values"): dict,
    }
)
@require_admin
@async_response
async def ws_settings_save(
    hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]
) -> None:
    """Save one page. Refused, nothing stored: the plugin not running (``not_running``), settings,
    unit or zones changed since the page was read (``changed``), a page there is none of
    (``bad_page``). Refused with the errors (``saved`` false): a key not on the page, a wrong type,
    a value out of its range or one that does not fit another. Else stored as the options flow
    stores it, and the new view returned."""
    if _running_entry(hass) is None:
        connection.send_error(msg["id"], NOT_RUNNING, "The plugin is not running")
        return
    texts = await _async_texts(hass, _language(hass, msg.get("language")))
    pictures = await async_pictures(hass)
    # From here to the write nothing is awaited: the revision is checked on what is stored now.
    entry = _running_entry(hass)
    if entry is None:
        connection.send_error(msg["id"], NOT_RUNNING, "The plugin is not running")
        return
    current = view_revision(entry.options, degrees_of(hass), zones_offer(hass).zones)
    if msg["revision"] != current:
        connection.send_error(msg["id"], CHANGED, "The settings changed meanwhile")
        return
    page = next((step for step in _PAGES if step.value == msg["page"]), None)
    if page is None:
        connection.send_error(msg["id"], BAD_PAGE, "There is no such page")
        return
    connection.send_result(msg["id"], _save(hass, entry, texts, page, msg["values"], pictures))


@callback
def async_register(hass: HomeAssistant) -> None:
    """Register the two commands, once per run of Home Assistant."""
    if hass.data.get(_REGISTERED):
        return
    async_register_command(hass, ws_settings)
    async_register_command(hass, ws_settings_save)
    hass.data[_REGISTERED] = True
