"""The plugin's configuration: adding it, and its options.

Both flows are a menu of two pages — Home (the settings of the whole home) and Zones (a list of the
zones VT's central boiler counts, each with a page of its own). Where there are several, the list
leads to a page that sets many of them at once, group after group: it opens with nothing ticked and
nothing chosen, and is shown again after each group. Each page returns once its checks pass;
nothing is saved before "Create" (adding) or "Save and finish" (the options). Adding asks for the
page "Home" confirmed and a way of calling for every counted zone. The menu's description lists
what the plugin finds in Versatile Thermostat now; those checks never block. What is stored, shown
and refused is ``options.py``'s; VT is read only through ``zones.py`` and ``vt_boundary.py``. The
plugin decides about the boiler once it is set up: the setup's notice stands on the page with
"Create", and saved options apply live, without a reload. The flows write nothing to VT, its
entities or the boiler.

The page "Home" groups its settings in sections, all open. Home Assistant's form draws an error on
a section, never on a field inside it, and a number refused by a selector inside a section comes
back as raw English: so the selectors carry no range, ``options.py`` refuses, and the error stands
on the first section with a wrong field, naming that field (one error at a time: a form has one
set of placeholders). A field that depends on a choice carries the choice as its condition, so the
form swaps it at once and Home Assistant drops a hidden value. Differences of temperature are
shown in Home Assistant's unit; an answer is read in the unit of the form that was shown.

The generated lines (the checks, the menus' states, the notes, the list of zones, the errors'
placeholders) are read in Home Assistant's system language; the static texts follow the user's
profile language.
"""

from __future__ import annotations

import logging
import math
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from enum import StrEnum
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, ClassVar, Final, TypeGuard

import probatio
from homeassistant import data_entry_flow
from homeassistant.config_entries import (
    ConfigEntryBaseFlow,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.data_entry_flow import section
from homeassistant.helpers.selector import (
    BooleanSelector,
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)
from homeassistant.helpers.translation import async_get_translations

from .const import DOMAIN
from .core.params import (
    ON_OFF_DOMAINS,
    HouseParams,
    Way,
    ZoneSettings,
    own_limit,
    own_limit_w,
    usable_power,
    usable_threshold,
    weights,
    written,
)
from .entity import by_threshold, limit_up, start_by, watts_up
from .heat import own_entities
from .options import (
    BY_ENTITY,
    CELSIUS,
    FIELDS,
    HELD_OFF_ENTITY,
    MANY_FIELDS,
    OVERRUN_BY,
    WAY,
    ZONE_FIELDS,
    Degrees,
    ManyProblem,
    ManyZone,
    OptionField,
    Section,
    Step,
    Unit,
    apply_form,
    apply_many,
    apply_zone,
    clean_options,
    error_values,
    field_of,
    first_problem,
    form_errors,
    form_values,
    many_problem,
    merged,
    revision,
    settings_from_options,
    to_shown,
    to_stored,
    zone_settings,
    zone_values,
)
from .runtime import ControlState, ZbdRuntime
from .units import degrees_of, number_text
from .vt_boundary import (
    VtCentral,
    count_threshold_off,
    power_threshold_off,
    read_central,
)
from .zones import VT_DOMAIN, VtZone, ZonesUnreadable, vt_zones

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)

TITLE: Final = "Zone Boiler Demand"

_BACK: Final = "back"
"""The last entry of the list of zones: back to the menu."""
_MANY: Final = "many"
"""The first entry of the list of zones, where there are several: many zones at once."""
_ZONE: Final = "zone"
"""The key of the list of zones."""
_TICKED: Final = "zones"
"""The key of the zones ticked on the page of many."""
_MISFIT: Final = "misfit"
_VT_CHECK: Final = "vt_check"
_ZONES_NOTE: Final = "zones_note"
_MENU_STATE: Final = "menu_state"
_ZONE_LINE: Final = "zone_line"
_AUTO_NOTE: Final = "auto_note"
_THRESHOLD_NOTE: Final = "threshold_note"
_ALONE: Final = "alone"
_RELAY_NOTE: Final = "relay_note"
ZONE_NOTES: Final = ("way_note", "auto", "alone", "relay_note", "relay_note_w")
"""The notes (``page_notes``) that say something of one zone."""
_SECTION_IDS: Final = frozenset(item.value for item in Section)
"""The ids of the form's sections: the keys of an answer that hold the section's fields."""
_MET: Final = 1e-6
"""A limit is met from this far below it, so that binary noise adds nothing."""


class VtCheck(StrEnum):
    """A line of the menu's description: what the plugin finds in VT now."""

    VT_MISSING = "vt_missing"
    VT_FOUND = "vt_found"
    BOILER_NOT_CONFIGURED = "boiler_not_configured"
    BOILER_COMMAND_MISSING = "boiler_command_missing"
    BOILER_FOUND = "boiler_found"
    DECIDER_READY = "decider_ready"
    DECIDER_UNSUPPORTED = "decider_unsupported"
    DECIDER_TAKEN = "decider_taken"
    DECIDER_WAITING = "decider_waiting"
    THRESHOLDS_ZERO = "thresholds_zero"
    THRESHOLDS_SET = "thresholds_set"
    THRESHOLDS_UNKNOWN = "thresholds_unknown"
    ZONES_COUNTED = "zones_counted"
    ZONES_NONE = "zones_none"
    ZONES_UNREADABLE = "zones_unreadable"


class ZonesNote(StrEnum):
    """Why no zone is offered."""

    NONE = "none"
    UNREADABLE = "unreadable"
    VT_MISSING = "vt_missing"


class MenuState(StrEnum):
    """A menu's state line."""

    LEFT = "left"
    READY = "ready"
    READY_NO_ZONES = "ready_no_zones"
    """Ready, with no zone known that could be asked for its way."""
    ZONES_LEFT = "zones_left"
    CHANGED = "changed"
    UNCHANGED = "unchanged"
    REPLACED = "replaced"


_DECIDER_CHECKS: Final[Mapping[ControlState, VtCheck]] = MappingProxyType(
    {
        ControlState.ACTIVE: VtCheck.DECIDER_READY,
        ControlState.UNSUPPORTED: VtCheck.DECIDER_UNSUPPORTED,
        ControlState.TAKEN: VtCheck.DECIDER_TAKEN,
        ControlState.WAITING: VtCheck.DECIDER_WAITING,
    }
)
"""The options' line about the decider, by the control state. ``not_configured`` has none of its
own: it is the boiler's line (VT does not ask, or cannot switch the boiler)."""


def _boiler_check(central: VtCentral, control: ControlState | None) -> VtCheck | None:
    """The line about VT's boiler commands: both there, none, or one missing; None (no line) while
    they cannot be told (the setup, before any link; an unusable value). A control state
    ``not_configured`` — VT took no request or does not ask — is no "found": the cautious line."""
    activate, deactivate = central.boiler.activate, central.boiler.deactivate
    check: VtCheck | None = None
    if activate is True and deactivate is True:
        check = VtCheck.BOILER_FOUND
    elif activate is False and deactivate is False:
        check = VtCheck.BOILER_NOT_CONFIGURED
    elif activate is False or deactivate is False:
        check = VtCheck.BOILER_COMMAND_MISSING
    if control is ControlState.NOT_CONFIGURED and check in (None, VtCheck.BOILER_FOUND):
        check = VtCheck.BOILER_NOT_CONFIGURED
    return check


def vt_checks(
    central: VtCentral,
    zones: tuple[VtZone, ...] | None,
    control: ControlState | None = None,
) -> tuple[tuple[VtCheck, dict[str, str]], ...]:
    """What the plugin finds in VT now, each check with its placeholders; ``zones`` None when
    VT's thermostats could not be read. ``control``: the plugin's state toward VT, given by the
    options only (the setup has none, so no line about it)."""
    if not central.vt_loaded:
        return ((VtCheck.VT_MISSING, {}),)
    checks: list[tuple[VtCheck, dict[str, str]]] = [(VtCheck.VT_FOUND, {})]
    boiler = _boiler_check(central, control)
    if boiler is not None:
        checks.append((boiler, {}))
    decider = _DECIDER_CHECKS.get(control) if control is not None else None
    if decider is not None:
        checks.append((decider, {}))
    count, power = central.count_threshold, central.power_threshold
    if count is None or power is None:
        checks.append((VtCheck.THRESHOLDS_UNKNOWN, {}))
    elif count_threshold_off(count) and power_threshold_off(power):
        checks.append((VtCheck.THRESHOLDS_ZERO, {}))
    else:
        unit = central.power_threshold_unit
        shown = f"{power:g}" if unit is None else f"{power:g} {unit}"  # as VT shows it
        values = {"count": f"{count:g}", "power": shown}
        checks.append((VtCheck.THRESHOLDS_SET, values))
    if zones is None:
        checks.append((VtCheck.ZONES_UNREADABLE, {}))
    else:
        counted = sum(1 for zone in zones if zone.counted)
        total = str(len(zones))
        if counted == 0:
            checks.append((VtCheck.ZONES_NONE, {"total": total}))
        else:
            checks.append((VtCheck.ZONES_COUNTED, {"counted": str(counted), "total": total}))
    return tuple(checks)


def counted_zones(zones: tuple[VtZone, ...]) -> tuple[VtZone, ...]:
    """The zones VT's central boiler counts, by their VT titles."""
    return tuple(
        sorted(
            (zone for zone in zones if zone.counted),
            key=lambda zone: (zone.title.casefold(), zone.unique_id),
        )
    )


@dataclass(frozen=True, slots=True)
class ZonesOffer:
    """The zones the pages show now, and why they show none when they do not."""

    zones: tuple[VtZone, ...]
    """The zones VT's central boiler counts; empty when none, or VT cannot be read."""
    weights: Mapping[str, float]
    """Each one's weight, from the powers of them all."""
    threshold_w: float | None
    """VT's own power threshold in watts: 0 is off; None while it cannot be read."""
    note: ZonesNote | None
    """Set only when there is no zone to show."""

    def zone(self, unique_id: str) -> VtZone | None:
        return next((zone for zone in self.zones if zone.unique_id == unique_id), None)


def _threshold_w(hass: HomeAssistant) -> float | None:
    """VT's power threshold in watts, as the running plugin takes it; None while VT shows none that
    can be read."""
    central = read_central(hass)
    if central.power_threshold_w is None:
        return None
    for entry in hass.config_entries.async_entries(DOMAIN):
        runtime = getattr(entry, "runtime_data", None)
        if isinstance(runtime, ZbdRuntime):
            told = runtime.threshold_of(central)
            return None if told is None else told.watts
    return central.power_threshold_w


def zones_offer(hass: HomeAssistant) -> ZonesOffer:
    """The zones to show now, from ``zones.py`` only. Never raises for an unreadable VT."""
    if VT_DOMAIN not in hass.config.components:
        return ZonesOffer((), {}, None, ZonesNote.VT_MISSING)
    threshold_w = _threshold_w(hass)
    try:
        zones = counted_zones(vt_zones(hass))
    except ZonesUnreadable:
        return ZonesOffer((), {}, threshold_w, ZonesNote.UNREADABLE)
    powers = {zone.unique_id: zone.power_w for zone in zones}
    return ZonesOffer(zones, weights(powers), threshold_w, None if zones else ZonesNote.NONE)


def unit_text(item: OptionField, degrees: Degrees) -> str:
    """The unit written beside ``item``'s number, in a form or an error text: Home Assistant's
    for a temperature difference."""
    return degrees.symbol if item.unit is Unit.DEGREES else item.unit.value


def _visible(item: OptionField) -> Any:
    """When the form shows ``item``, as Home Assistant's conditions, all of which have to hold;
    None: always. Home Assistant has no "or", so of two cases a choice that only one of them names
    must not have another value: in the other case it is hidden, and has none. Such a field is
    shown too while that choice is still to be made."""
    if not item.or_when:
        return [{"field": key, "value": wanted} for key, wanted in item.when] or None
    cases = dict(item.when), dict(item.or_when)
    conditions: list[dict[str, Any]] = []
    for key in {**cases[0], **cases[1]}:
        wanted = [case[key] for case in cases if key in case]
        asked = field_of(key)
        values: Sequence[object] = (asked.choices if asked else ()) or (True, False)
        others = [value for value in values if value not in wanted]
        if len(wanted) < len(cases):
            one = len(others) == 1
            conditions.append(
                {
                    "field": key,
                    "operator": "not_eq" if one else "not_in",
                    "value": others[0] if one else others,
                }
            )
        elif others:
            conditions.append({"field": key, "operator": "in", "value": wanted})
        else:
            conditions.append({"field": key, "operator": "exists"})
    return conditions


def field_entry(
    item: OptionField,
    value: object,
    degrees: Degrees,
    *,
    choices: Sequence[str] | None = None,
    excluded: Collection[str] = (),
) -> tuple[
    data_entry_flow.Optional | data_entry_flow.Required,
    BooleanSelector | EntitySelector | NumberSelector | SelectSelector,
]:
    """The form's marker and selector of one setting. A choice with no value has nothing
    preselected. ``choices``: those offered, where not all of the field's. ``excluded``: the
    entities an entity's selector does not offer. A field shown only for some choices carries
    them as its condition."""
    visible = _visible(item)
    selector: BooleanSelector | EntitySelector | NumberSelector | SelectSelector
    if item.entity:
        selector = EntitySelector(
            EntitySelectorConfig(domain=list(ON_OFF_DOMAINS), exclude_entities=sorted(excluded))
        )
        suggested = None if value is None else {"suggested_value": value}
        return (
            data_entry_flow.Optional(item.key, description=suggested, visible=visible),
            selector,
        )
    if item.choices:
        selector = SelectSelector(
            SelectSelectorConfig(
                options=list(item.choices if choices is None else choices),
                translation_key=item.key,
                mode=SelectSelectorMode.LIST,
            )
        )
    elif item.flag:
        selector = BooleanSelector()
    else:
        step = degrees.step if item.unit is Unit.DEGREES else item.step_size
        config = NumberSelectorConfig(step=step, mode=NumberSelectorMode.BOX)
        if unit := unit_text(item, degrees):
            config["unit_of_measurement"] = unit
        selector = NumberSelector(config)
    if value is None:
        return data_entry_flow.Required(item.key, visible=visible), selector
    return data_entry_flow.Required(item.key, default=value, visible=visible), selector


def form_schema(
    fields: Sequence[OptionField],
    values: Mapping[str, Any],
    *,
    degrees: Degrees = CELSIUS,
    choices: Mapping[str, Sequence[str]] | None = None,
    excluded: Collection[str] = (),
) -> probatio.Schema:
    """The form of a page with ``values`` as its defaults. Settings of a section are grouped in
    it, the section open. ``choices``: what a choice offers, where not all of its values.
    ``excluded``: the entities no selector offers (the plugin's own)."""
    schema: dict[Any, Any] = {}
    buckets: dict[Section, dict[Any, Any]] = {}
    for item in fields:
        marker, selector = field_entry(
            item,
            values.get(item.key),
            degrees,
            choices=(choices or {}).get(item.key),
            excluded=excluded,
        )
        if item.section is None:
            schema[marker] = selector
            continue
        if item.section not in buckets:
            buckets[item.section] = {}
            schema[probatio.Required(item.section.value)] = buckets[item.section]
        buckets[item.section][marker] = selector
    for marker in list(schema):
        content = schema[marker]
        if isinstance(content, dict):
            schema[marker] = section(probatio.Schema(content), {"collapsed": False})
    return probatio.Schema(schema)


def flatten_answers(answers: Mapping[str, Any]) -> dict[str, Any]:
    """An answer of a form with sections as ``options.py`` reads it: the fields of each section
    beside the others, by their keys. Anything else is kept as it came."""
    flat: dict[str, Any] = {}
    for key, value in answers.items():
        if key in _SECTION_IDS and isinstance(value, Mapping):
            flat.update({name: answer for name, answer in value.items() if isinstance(name, str)})
        else:
            flat[key] = value
    return flat


def way_choices(zone: VtZone, options: Mapping[str, Any]) -> tuple[str, ...]:
    """The ways a zone's page offers: by power only where VT says how much the zone asks for, and
    where it is stored already (nothing switches by itself)."""
    offered = zone.has_percent is not False
    if offered or zone_settings(options, zone.unique_id).way is Way.PERCENT:
        return tuple(way.value for way in Way)
    return (Way.TEMPERATURE.value,)


def _is_number(value: object) -> TypeGuard[float]:
    """Whether ``value`` is a finite number (not a bool)."""
    return isinstance(value, int | float) and not isinstance(value, bool) and math.isfinite(value)


def _retyped(item: OptionField, value: Any, asked: Degrees, shown: Degrees) -> Any:
    """A typed value of a temperature difference, given in the unit of the form that was shown
    (``asked``), as the form to be shown now (``shown``) holds it; anything else, and anything that
    is no finite number, as it is."""
    if item.unit is not Unit.DEGREES or asked == shown or not _is_number(value):
        return value
    return to_shown(item, to_stored(item, float(value), degrees=asked), degrees=shown)


async def _async_texts(hass: HomeAssistant, category: str) -> dict[str, str]:
    """The plugin's translations of ``category`` in Home Assistant's language; empty when they
    cannot be read (the codes are shown then)."""
    try:
        return await async_get_translations(hass, hass.config.language, category, [DOMAIN])
    except Exception:
        _LOGGER.debug("Could not read the %s translations", category, exc_info=True)
        return {}


def option_text(texts: Mapping[str, str], selector: str, value: str) -> str:
    """A text of ``selector.<selector>.options.<value>``; the value itself when missing."""
    text = texts.get(f"component.{DOMAIN}.selector.{selector}.options.{value}")
    return text if isinstance(text, str) and text else value


def field_label(texts: Mapping[str, str], category: str, item: OptionField) -> str:
    """The label of a setting in the form (``…step.<step>[.sections.<section>].data.<key>``); its
    key when the translation is missing."""
    base = f"component.{DOMAIN}.{category}.step.{item.step.value}"
    if item.section is not None:
        base += f".sections.{item.section.value}"
    text = texts.get(f"{base}.data.{item.key}")
    return text if isinstance(text, str) and text else item.key


def error_number(value: object, unit: str, language: str) -> str:
    """A number of an error text, with its unit, written as the language writes it."""
    if _is_number(value):
        return number_text(float(value), unit, language)
    return str(value)


def limit_text(limit: float, degrees: Degrees, language: str) -> str:
    """A zone's limit by temperature, in kelvin, as a person reads it: two decimals at most,
    rounded up, so that the zone acts at the figure shown."""
    return number_text(limit_up(limit * degrees.per_k, 2) or 0.0, degrees.symbol, language)


def watts_text(power: float, language: str) -> str:
    """A power as a person reads it, in whole watts; a limit is given up (``watts_up``)."""
    return number_text(round(power), Unit.WATTS.value, language)


def error_placeholders(
    texts: Mapping[str, str],
    category: str,
    candidate: Mapping[str, Any],
    step: Step,
    item: OptionField,
    code: str,
    degrees: Degrees,
    language: str,
    offer: ZonesOffer,
    unique_id: str = "",
) -> dict[str, str]:
    """The placeholders of an error's text: the setting's label (``field``), and the numbers
    ``options.py`` says of the error, in the unit and the language given. ``candidate``: the
    options the error was found in (the answers applied)."""
    found: dict[str, str] = {"field": field_label(texts, category, item)}
    unit = unit_text(item, degrees)
    zone = offer.zone(unique_id)
    values = error_values(
        candidate,
        step,
        item.key,
        code,
        degrees,
        unique_id,
        power_w=None if zone is None else zone.power_w,
        threshold_w=offer.threshold_w,
    )
    for name, value in values.items():
        found[name] = error_number(round(value, 2), unit, language)
    return found


def zone_line(
    zone: VtZone,
    offer: ZonesOffer,
    options: Mapping[str, Any],
    selector: Mapping[str, str],
    degrees: Degrees,
    language: str,
) -> str:
    """A zone of the list in a few words: its title, its way and from where it calls."""
    house = settings_from_options(options)[0].house
    settings = zone_settings(options, zone.unique_id)
    way = settings.way
    if way is None:
        return f"{zone.title} · {option_text(selector, _ZONE_LINE, 'no_way')}"
    if way is Way.PERCENT:
        last = _power_line(zone, offer, settings, selector, language)
    elif not settings.may_call:
        last = option_text(selector, _ZONE_LINE, "not_alone")
    else:
        weight = offer.weights.get(zone.unique_id, 1.0)
        limit = limit_text(own_limit(house, settings, weight), degrees, language)
        last = option_text(selector, _ZONE_LINE, "from").replace("{limit}", limit)
    return f"{zone.title} · {option_text(selector, _ZONE_LINE, way.value)} · {last}"


def many_line(
    zone: VtZone,
    offer: ZonesOffer,
    options: Mapping[str, Any],
    selector: Mapping[str, str],
    degrees: Degrees,
    language: str,
) -> str:
    """A zone of the page of many: its title, its power in VT, and what is set for it now."""
    power = usable_power(zone.power_w)
    if power is None:
        shown = option_text(selector, _ZONE_LINE, "power_missing")
    else:
        shown = watts_text(power, language)
    named = replace(zone, title=f"{zone.title} ({shown})")
    if zone_settings(options, zone.unique_id).way is None:
        return f"{named.title} · {option_text(selector, _ZONE_LINE, 'not_set')}"
    return zone_line(named, offer, options, selector, degrees, language)


def misfits_text(
    problem: ManyProblem, offer: ZonesOffer, selector: Mapping[str, str], language: str
) -> str:
    """The zones of many that do not fit, by their titles, each with the limit it breaks."""
    names: list[str] = []
    for unique_id, code, values in problem.zones:
        zone = offer.zone(unique_id)
        text = option_text(selector, _MISFIT, code.value)
        for name, value in values.items():
            text = text.replace("{" + name + "}", watts_text(value, language))
        names.append(text.replace("{zone}", unique_id if zone is None else zone.title))
    return ", ".join(names)


def _power_line(
    zone: VtZone,
    offer: ZonesOffer,
    settings: ZoneSettings,
    selector: Mapping[str, str],
    language: str,
) -> str:
    """When a zone by power starts the boiler; or that it does not call now: VT does not say how
    much it asks for, it has no power, or it waits for VT's power threshold and there is none."""
    choice = start_by(settings) or "no_percent"
    no_threshold = by_threshold(settings) and usable_threshold(offer.threshold_w) is None
    if zone.has_percent is False or usable_power(zone.power_w) is None or no_threshold:
        choice = "no_percent"
    limit = watts_up(own_limit_w(settings, zone.power_w, offer.threshold_w))
    text = option_text(selector, _ZONE_LINE, choice)
    return text.replace("{limit}", "" if limit is None else watts_text(limit, language))


def zones_without_way(offer: ZonesOffer, options: Mapping[str, Any]) -> list[str]:
    """The titles of the counted zones for which no way of calling is chosen."""
    return [
        zone.title for zone in offer.zones if zone_settings(options, zone.unique_id).way is None
    ]


def _auto_note(
    zone: VtZone,
    weight: float,
    options: Mapping[str, Any],
    selector: Mapping[str, str],
    degrees: Degrees,
    language: str,
) -> str:
    """The automatic limit of a zone by temperature and what stands behind it: the figure in force,
    a written value that is raised, and the zone's weight."""
    house: HouseParams = settings_from_options(options)[0].house
    settings = zone_settings(options, zone.unique_id)
    automatic = own_limit(house, ZoneSettings(way=Way.TEMPERATURE), weight)
    own_k = limit_text(automatic, degrees, language)
    lines = [option_text(selector, _AUTO_NOTE, "temperature").replace("{own_k}", own_k)]
    value = written(settings) if settings.way is Way.TEMPERATURE else None
    if value is not None:
        limit = own_limit(house, settings, weight)
        if limit > value + _MET:
            own = limit_text(limit, degrees, language)
            lines.append(option_text(selector, _AUTO_NOTE, "in_force").replace("{own}", own))
    if usable_power(zone.power_w) is None:
        lines.append(option_text(selector, _AUTO_NOTE, "no_power"))
    else:
        times = number_text(round(weight, 2), "×", language)
        lines.append(option_text(selector, _AUTO_NOTE, "weight").replace("{weight}", times))
    return " ".join(lines)


def _threshold_note(offer: ZonesOffer, selector: Mapping[str, str], language: str) -> str:
    """What VT's own power threshold is now, from which the zones by power start the boiler."""
    if offer.threshold_w is None:
        return option_text(selector, _THRESHOLD_NOTE, "unknown")
    threshold = usable_threshold(offer.threshold_w)
    if threshold is None:
        return option_text(selector, _THRESHOLD_NOTE, "off")
    power = watts_text(watts_up(threshold) or 0, language)
    return option_text(selector, _THRESHOLD_NOTE, "set").replace("{power}", power)


def _reaches(power: float, threshold: float) -> bool:
    """Whether a zone of this power reaches the threshold by itself."""
    return power >= threshold * (1.0 - _MET)


def _alone_note(zone: VtZone, offer: ZonesOffer, selector: Mapping[str, str], language: str) -> str:
    """Whether a zone by power can reach VT's power threshold by itself, or why it cannot be
    told."""
    threshold, power = usable_threshold(offer.threshold_w), usable_power(zone.power_w)
    if power is None:
        return option_text(selector, _ALONE, "no_power")
    if threshold is None:
        return option_text(selector, _ALONE, "unknown" if offer.threshold_w is None else "off")
    reaches = _reaches(power, threshold)
    text = option_text(selector, _ALONE, "reaches" if reaches else "never")
    limit = watts_up(threshold) or 0
    shown = max(round(power), limit) if reaches else min(round(power), limit - 1)
    text = text.replace("{power}", watts_text(shown, language))
    return text.replace("{threshold}", watts_text(limit, language))


def _weak_note(offer: ZonesOffer, selector: Mapping[str, str]) -> str:
    """The zones that by power cannot reach VT's threshold by themselves, whatever they ask for;
    empty where there is none, or where it cannot be told (``_threshold_note`` says so)."""
    threshold = usable_threshold(offer.threshold_w)
    if threshold is None:
        return ""
    weak = [
        zone.title
        for zone in offer.zones
        if zone.has_percent is not False
        and (power := usable_power(zone.power_w)) is not None
        and not _reaches(power, threshold)
    ]
    if not weak:
        return ""
    return option_text(selector, _ALONE, "never_many").replace("{zones}", ", ".join(weak))


def _relay_notes(
    zone: VtZone, delay_s: float | None, selector: Mapping[str, str], language: str
) -> tuple[str, str]:
    """From how long a turn of its relay, and from how many watts asked for, the zone's valve has
    time to open: a share of the relay's cycle by temperature, watts by power. Each empty where it
    cannot be told; both without a relay."""
    cycle, power = zone.relay_cycle_s, usable_power(zone.power_w)
    if cycle is None or cycle <= 0 or delay_s is None or delay_s <= 0:
        return "", ""
    share = min(delay_s / cycle, 1.0)
    on_time = option_text(selector, _RELAY_NOTE, "on_time")
    on_time = on_time.replace("{n}", number_text(math.ceil(share * 100.0 - _MET), "%", language))
    if power is None:
        return on_time, ""
    asked = watts_text(math.ceil(share * power - _MET), language)
    return on_time, option_text(selector, _RELAY_NOTE, "from").replace("{n}", asked)


def shown_zone(
    offer: ZonesOffer, options: Mapping[str, Any], unique_id: str, degrees: Degrees
) -> dict[str, Any]:
    """The values of a zone's page (``zone_values``) with what VT says of the zone now."""
    house = settings_from_options(options)[0].house
    zone = offer.zone(unique_id)
    by_temperature = ZoneSettings(way=Way.TEMPERATURE)
    automatic = own_limit(house, by_temperature, offer.weights.get(unique_id, 1.0))
    return zone_values(
        options,
        unique_id,
        {Way.TEMPERATURE: automatic},
        degrees,
        power_w=None if zone is None else zone.power_w,
        threshold_w=offer.threshold_w,
    )


def page_notes(
    offer: ZonesOffer,
    options: Mapping[str, Any],
    selector: Mapping[str, str],
    degrees: Degrees,
    language: str,
    *,
    unique_id: str = "",
    delay_s: float | None = None,
) -> dict[str, str]:
    """The lines the pages make from what VT says now, each empty where it has nothing to say:
    ``note`` (why there is no zone), ``power_note``, ``threshold_note``, and of the zone
    ``unique_id`` ``way_note``, ``auto``, ``alone``, ``relay_note`` (by temperature) and
    ``relay_note_w`` (by power). ``delay_s``: VT's activation delay."""
    notes = dict.fromkeys(("note", "power_note", "threshold_note", *ZONE_NOTES), "")
    notes["threshold_note"] = _threshold_note(offer, selector, language)
    if offer.note is not None:
        notes["note"] = option_text(selector, _ZONES_NOTE, offer.note.value)
    without = [zone for zone in offer.zones if usable_power(zone.power_w) is None]
    # One zone alone by temperature needs no power: there is none to compare it with.
    by_power = [
        zone for zone in without if zone_settings(options, zone.unique_id).way is Way.PERCENT
    ]
    if by_power or (without and len(offer.zones) > 1):
        text = option_text(selector, "power_note", "no_power")
        titles = ", ".join(zone.title for zone in without)
        notes["power_note"] = text.replace("{zones}", titles)
    zone = offer.zone(unique_id)
    if zone is None:
        return notes
    if zone.has_percent is False:
        lost = zone_settings(options, unique_id).way is Way.PERCENT
        notes["way_note"] = option_text(selector, "way_note", "lost" if lost else "no_percent")
    weight = offer.weights.get(unique_id, 1.0)
    notes["auto"] = _auto_note(zone, weight, options, selector, degrees, language)
    notes["alone"] = _alone_note(zone, offer, selector, language)
    notes["relay_note"], notes["relay_note_w"] = _relay_notes(zone, delay_s, selector, language)
    return notes


async def async_pictures(hass: HomeAssistant) -> str:
    """The address the pictures of the page "Home" are served from, the folder served when Home
    Assistant's frontend runs; empty when that fails (the pictures' own words stand then)."""
    try:
        from .dashboard import STATIC_URL, async_serve, frontend_running

        if frontend_running(hass):
            await async_serve(hass)
    except Exception:
        _LOGGER.debug("Could not serve the pictures of the settings", exc_info=True)
        return ""
    return STATIC_URL


def field_placeholders(notes: Mapping[str, str], pictures: str) -> dict[str, str]:
    """The placeholders the texts of the pages and errors carry, always all of them (an error's
    empty until an error fills them): the pictures' address and the notes (``page_notes``)."""
    return {
        "pictures": pictures,
        **notes,
        "zone": "",
        "field": "",
        "low": "",
        "high": "",
        "threshold": "",
    }


def _control_state(entry: ConfigEntry | None) -> ControlState | None:
    """The plugin's state toward VT while its entry runs; None when it does not (or cannot be
    told): the options then have no line about it. Never raises."""
    try:
        runtime = getattr(entry, "runtime_data", None) if entry is not None else None
        if isinstance(runtime, ZbdRuntime):
            return runtime.control.state
    except Exception:
        _LOGGER.debug("Could not read the plugin's state toward VT", exc_info=True)
    return None


async def async_checks_text(hass: HomeAssistant, entry: ConfigEntry | None = None) -> str:
    """The menu's lines about VT: one "- " line per check, in Home Assistant's language. The
    options pass their ``entry``, for the line about the decider. Never raises."""
    central = read_central(hass)
    zones: tuple[VtZone, ...] | None
    try:
        zones = vt_zones(hass)
    except ZonesUnreadable:
        zones = None
    texts = await _async_texts(hass, "selector")
    lines: list[str] = []
    for code, values in vt_checks(central, zones, _control_state(entry)):
        text = option_text(texts, _VT_CHECK, code.value)
        for name, value in values.items():
            text = text.replace("{" + name + "}", value)
        lines.append("- " + text)
    return "\n".join(lines)


_MAIN_PARTS: Final = (Step.HOME, Step.ZONES)
"""The main menus' parts, in their order."""


def _part_of_problem(problem: str) -> Step:
    """The page a problem of ``clean_options`` belongs to."""
    return Step.ZONES if problem.startswith(Step.ZONES.value) else Step.HOME


class _Parts(ConfigEntryBaseFlow):
    """The pages both flows share: Home, the list of zones and one zone."""

    _CATEGORY: ClassVar[str]
    """The translations' category: ``config`` or ``options``."""
    _MAIN: ClassVar[str]
    """The main menu's step id: ``menu`` or ``init``."""

    def __init__(self) -> None:
        super().__init__()
        self._options: dict[str, Any] = {}
        """The options as the forms have made them: canonical, nothing saved yet."""
        self._confirmed: set[Step] = set()
        self._pending: dict[str, str] = {}
        """Errors for the page "Home" that "Create" / "Save and finish" opens."""
        self._changed: set[Step] = set()
        self._zone = ""
        """The zone whose page is open."""
        self._shown_degrees: Degrees | None = None
        """The unit of the last shown form of settings: its answer is read in it, also when Home
        Assistant's unit changes before "Submit"; None before any is shown."""

    # The menus

    async def _async_main_menu(self) -> ConfigFlowResult:
        raise NotImplementedError

    async def _async_state(self, state: MenuState, parts: Sequence[str] = ()) -> str:
        """A menu's state line, naming ``parts`` by their labels in the main menu, in Home
        Assistant's language."""
        states = await _async_texts(self.hass, "selector")
        text = option_text(states, _MENU_STATE, state.value)
        if not parts:
            return text
        labels = await _async_texts(self.hass, self._CATEGORY)
        prefix = f"component.{DOMAIN}.{self._CATEGORY}.step.{self._MAIN}.menu_options"
        names = ", ".join(labels.get(f"{prefix}.{part}") or part for part in parts)
        return f"{text} {names}."

    # The pages

    async def _async_problem(self, errors: Mapping[str, str]) -> ConfigFlowResult:
        """Open the page "Home" with what "Create" / "Save and finish" found."""
        self._pending = dict(errors)
        return await self.async_step_home()

    async def async_step_home(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """The limits of the whole home, what holds the heating off, and how the overrun is told:
        refused with its error and the typed values kept, or applied and confirmed. The answer is
        read in the unit of the form that was shown. Home Assistant sends an emptied entity field
        as absent, which here means removed."""
        degrees = degrees_of(self.hass)
        offer = zones_offer(self.hass)
        candidate: Mapping[str, Any] = self._options
        errors: Mapping[str, str]
        if user_input is not None:
            asked = self._shown_degrees or degrees
            answers = flatten_answers(user_input)
            answers.setdefault(HELD_OFF_ENTITY, None)
            if answers.get(OVERRUN_BY) == BY_ENTITY:
                answers.setdefault("pump_entity", None)
            errors = form_errors(
                self._options,
                Step.HOME,
                answers,
                degrees=asked,
                own_entities=own_entities(self.hass),
            )
            if not errors:
                before = self._options
                self._options = apply_form(self._options, Step.HOME, answers, degrees=asked)
                self._confirmed.add(Step.HOME)
                if self._options != before:
                    self._changed.add(Step.HOME)
                return await self._async_main_menu()
            candidate = apply_form(self._options, Step.HOME, answers, degrees=asked)
            values = form_values(self._options, Step.HOME, degrees=degrees)
            for item in FIELDS:
                if item.key in answers:
                    values[item.key] = _retyped(item, answers[item.key], asked, degrees)
        else:
            errors, self._pending = self._pending, {}
            values = form_values(self._options, Step.HOME, degrees=degrees)
        return await self._async_show_fields(Step.HOME, values, candidate, errors, degrees, offer)

    async def async_step_zones(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """The list of the zones VT's central boiler counts, those without a way of calling
        first; picking one opens its page."""
        offer = zones_offer(self.hass)
        if user_input is not None:
            picked = user_input.get(_ZONE)
            if picked == _BACK:
                return await self._async_main_menu()
            if picked == _MANY:
                return await self.async_step_many()
            if isinstance(picked, str) and offer.zone(picked) is not None:
                self._zone = picked
                return await self.async_step_zone()
        degrees = degrees_of(self.hass)
        language = self.hass.config.language
        texts = await _async_texts(self.hass, "selector")
        ordered = sorted(
            offer.zones,
            key=lambda zone: zone_settings(self._options, zone.unique_id).way is not None,
        )
        lines = [
            SelectOptionDict(
                value=zone.unique_id,
                label=zone_line(
                    zone,
                    offer,
                    self._options,
                    texts,
                    degrees,
                    language,
                ),
            )
            for zone in ordered
        ]
        if len(offer.zones) > 1:
            many = SelectOptionDict(value=_MANY, label=option_text(texts, _ZONE_LINE, _MANY))
            lines.insert(0, many)
        lines.append(SelectOptionDict(value=_BACK, label=option_text(texts, _ZONE_LINE, _BACK)))
        selector = SelectSelector(SelectSelectorConfig(options=lines, mode=SelectSelectorMode.LIST))
        return self.async_show_form(
            step_id=Step.ZONES.value,
            data_schema=probatio.Schema({probatio.Required(_ZONE, default=_BACK): selector}),
            description_placeholders=page_notes(offer, self._options, texts, degrees, language),
        )

    async def async_step_many(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Many zones at once: those ticked are set alike, then the page is shown again with
        nothing ticked and nothing chosen, for the next group. Nothing ticked: back to the menu.
        What does not fit one of them is set for none, and the answers stay. A zone VT no longer
        counts is left out; with fewer than two zones there is only the list."""
        offer = zones_offer(self.hass)
        if len(offer.zones) < 2:
            return await self.async_step_zones()
        answers: dict[str, Any] = {}
        problem: ManyProblem | None = None
        if user_input is not None:
            ticked = user_input.get(_TICKED) or []
            if not ticked:
                return await self._async_main_menu()
            zones = [zone for zone in offer.zones if zone.unique_id in ticked]
            answers = {**user_input, _TICKED: [zone.unique_id for zone in zones]}
            if zones:
                asked = [ManyZone(zone.unique_id, zone.power_w, zone.has_percent) for zone in zones]
                problem = many_problem(self._options, asked, answers, offer.threshold_w)
                if problem is None:
                    changed = apply_many(self._options, answers[_TICKED], answers)
                    if changed != self._options:
                        self._changed.add(Step.ZONES)
                    self._options = changed
                    answers = {}
        return await self._async_show_many(offer, answers, problem)

    async def _async_show_many(
        self, offer: ZonesOffer, answers: Mapping[str, Any], problem: ManyProblem | None
    ) -> ConfigFlowResult:
        """The page of many zones with ``answers`` (none: nothing ticked, nothing chosen). No field
        is required, so that the page can always be left; ``problem`` stands on its field."""
        degrees, language = degrees_of(self.hass), self.hass.config.language
        texts = await _async_texts(self.hass, "selector")
        lines = [
            SelectOptionDict(
                value=zone.unique_id,
                label=many_line(zone, offer, self._options, texts, degrees, language),
            )
            for zone in offer.zones
        ]
        zones = SelectSelector(
            SelectSelectorConfig(options=lines, multiple=True, mode=SelectSelectorMode.LIST)
        )
        # The ticks are suggested, not a default: an answer without the key ticks none.
        ticks = {"suggested_value": answers.get(_TICKED, [])}
        schema: dict[Any, Any] = {probatio.Optional(_TICKED, description=ticks, default=[]): zones}
        for item in MANY_FIELDS:
            value = answers.get(item.key)
            suggested = None if value is None else {"suggested_value": value}
            marker = data_entry_flow.Optional(
                item.key, description=suggested, visible=_visible(item)
            )
            schema[marker] = field_entry(item, value, degrees)[1]
        notes = page_notes(offer, self._options, texts, degrees, language)
        left = len(zones_without_way(offer, self._options))
        placeholders = {
            **field_placeholders(notes, ""),
            "weak_note": _weak_note(offer, texts),
            "zones": "",
            "done": str(len(offer.zones) - left),
            "all": str(len(offer.zones)),
        }
        errors: dict[str, str] | None = None
        if problem is not None:
            errors = {problem.key: problem.code.value}
            item = next(item for item in MANY_FIELDS if item.key == problem.key)
            labels = await _async_texts(self.hass, self._CATEGORY)
            placeholders["field"] = field_label(labels, self._CATEGORY, item)
            placeholders["zones"] = misfits_text(problem, offer, texts, language)
            for name, value in problem.values.items():
                placeholders[name] = watts_text(value, language)
        return self.async_show_form(
            step_id=Step.MANY.value,
            data_schema=probatio.Schema(schema),
            errors=errors,
            description_placeholders=placeholders,
        )

    async def async_step_zone(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """One zone's settings; saved, back to the list. A zone VT no longer counts: the list,
        nothing written."""
        offer = zones_offer(self.hass)
        zone = offer.zone(self._zone)
        if zone is None:
            return await self.async_step_zones()
        degrees = degrees_of(self.hass)
        candidate: Mapping[str, Any] = self._options
        errors: Mapping[str, str] = {}
        answers: Mapping[str, Any] = {}
        asked = self._shown_degrees or degrees
        if user_input is not None:
            answers = user_input
            errors = form_errors(
                self._options,
                Step.ZONE,
                answers,
                degrees=asked,
                unique_id=zone.unique_id,
                power_w=zone.power_w,
                threshold_w=offer.threshold_w,
            )
            candidate = apply_zone(self._options, zone.unique_id, answers, degrees=asked)
            if not errors:
                if candidate != self._options:
                    self._changed.add(Step.ZONES)
                self._options = dict(candidate)
                return await self.async_step_zones()
        values = shown_zone(offer, self._options, zone.unique_id, degrees)
        for item in ZONE_FIELDS:
            if item.key in answers:
                values[item.key] = _retyped(item, answers[item.key], asked, degrees)
        return await self._async_show_fields(Step.ZONE, values, candidate, errors, degrees, offer)

    async def _async_show_fields(
        self,
        step: Step,
        values: Mapping[str, Any],
        candidate: Mapping[str, Any],
        errors: Mapping[str, str],
        degrees: Degrees,
        offer: ZonesOffer,
    ) -> ConfigFlowResult:
        """Show ``step``'s form in ``degrees``. Of ``errors`` (by form key, for ``candidate``, the
        options with the refused answer) only the first, in the form's order, is shown: on its
        section, or on its field where the form has none. The placeholders are always complete."""
        self._shown_degrees = degrees
        language = self.hass.config.language
        selector = await _async_texts(self.hass, "selector")
        zone = offer.zone(self._zone) if step is Step.ZONE else None
        notes = page_notes(
            offer,
            self._options,
            selector,
            degrees,
            language,
            unique_id=zone.unique_id if zone else "",
            delay_s=read_central(self.hass).boiler.delay_s,
        )
        pictures = await async_pictures(self.hass)
        placeholders = field_placeholders(notes, pictures)
        choices: dict[str, Sequence[str]] = {}
        if zone is not None:
            placeholders["zone"] = zone.title
            choices[WAY] = way_choices(zone, self._options)
        fields = FIELDS if step is Step.HOME else ZONE_FIELDS
        shown_errors: dict[str, str] | None = None
        found = next(((item, errors[item.key]) for item in fields if item.key in errors), None)
        if found is not None:
            item, code = found
            shown_errors = {(item.section.value if item.section else item.key): code}
            texts = await _async_texts(self.hass, self._CATEGORY)
            placeholders.update(
                error_placeholders(
                    texts,
                    self._CATEGORY,
                    candidate,
                    step,
                    item,
                    code,
                    degrees,
                    language,
                    offer,
                    self._zone,
                )
            )
        return self.async_show_form(
            step_id=step.value,
            data_schema=form_schema(
                fields,
                values,
                degrees=degrees,
                choices=choices,
                excluded=own_entities(self.hass) if step is Step.HOME else frozenset(),
            ),
            errors=shown_errors,
            description_placeholders=placeholders,
        )


class ZoneBoilerDemandConfigFlow(_Parts, ConfigFlow, domain=DOMAIN):
    """Adding the plugin: one entry per Home Assistant (``single_config_entry``)."""

    VERSION = 1
    _CATEGORY: ClassVar[str] = "config"
    _MAIN: ClassVar[str] = "menu"

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """The first page is the menu."""
        return await self.async_step_menu()

    async def _async_main_menu(self) -> ConfigFlowResult:
        return await self.async_step_menu()

    async def async_step_menu(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """The pages, then "Configuration incomplete" until "Home" is confirmed and every counted
        zone has its way of calling, then "Create". Where VT's zones cannot be read, none is
        asked."""
        offer = zones_offer(self.hass)
        unchosen = zones_without_way(offer, self._options)
        lines: list[str] = []
        if Step.HOME not in self._confirmed:
            lines.append(await self._async_state(MenuState.LEFT, [Step.HOME.value]))
        if unchosen:
            text = await self._async_state(MenuState.ZONES_LEFT)
            lines.append(text.replace("{zones}", ", ".join(unchosen)))
        last = "incomplete" if lines else "finish"
        if not lines:
            ready = MenuState.READY if offer.note is None else MenuState.READY_NO_ZONES
            lines.append(await self._async_state(ready))
        return self.async_show_menu(
            step_id=self._MAIN,
            menu_options=[*(step.value for step in _MAIN_PARTS), last],
            description_placeholders={
                "checks": await async_checks_text(self.hass),
                "state": " ".join(lines),
            },
        )

    async def async_step_incomplete(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """The first page still to fill in."""
        if Step.HOME not in self._confirmed:
            return await self.async_step_home()
        if zones_without_way(zones_offer(self.hass), self._options):
            return await self.async_step_zones()
        return await self.async_step_menu()

    async def async_step_finish(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Check everything again, then create the entry: no data, the settings in the
        options."""
        problem = first_problem(self._options)
        if problem is not None:
            return await self._async_problem(problem[1])
        if zones_without_way(zones_offer(self.hass), self._options):
            return await self.async_step_incomplete()
        return self.async_create_entry(title=TITLE, data={}, options=self._options)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> ZoneBoilerDemandOptionsFlow:
        """The options: the same pages, saved together."""
        return ZoneBoilerDemandOptionsFlow()


class ZoneBoilerDemandOptionsFlow(_Parts, OptionsFlow):
    """The options: a menu of the pages, each returning to it; "Save and finish" saves them
    together. A save never reloads the entry: the running plugin applies the new settings through
    its update listener, and its registration with VT and the boiler's run go on."""

    _CATEGORY: ClassVar[str] = "options"
    _MAIN: ClassVar[str] = "init"

    def __init__(self) -> None:
        super().__init__()
        self._loaded = False
        self._problems: tuple[str, ...] = ()
        """What ``clean_options`` could not use in the stored options."""
        self._original: dict[str, Any] = {}
        self._revision = ""
        """The revision of the stored settings this flow started from: another one at the save
        means they were changed elsewhere (the dashboard's settings) while this window was open."""

    def _load(self) -> None:
        """The stored options made canonical, once (what the plugin cannot use is back at its
        default, named in the menu)."""
        if self._loaded:
            return
        self._options, self._problems = clean_options(self.config_entry.options)
        self._original = dict(self._options)
        self._revision = revision(self.config_entry.options)
        self._loaded = True

    async def _async_main_menu(self) -> ConfigFlowResult:
        return await self.async_step_init()

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """The pages, then "Save and finish"; the description names what could not be used and
        what changed in this flow."""
        self._load()
        lines: list[str] = []
        if self._problems:
            parts = {_part_of_problem(problem) for problem in self._problems}
            replaced = [part.value for part in _MAIN_PARTS if part in parts]
            lines.append(await self._async_state(MenuState.REPLACED, replaced))
        changed = [part.value for part in _MAIN_PARTS if part in self._changed]
        if changed and self._options != self._original:
            lines.append(await self._async_state(MenuState.CHANGED, changed))
        else:
            lines.append(await self._async_state(MenuState.UNCHANGED))
        return self.async_show_menu(
            step_id=self._MAIN,
            menu_options=[*(step.value for step in _MAIN_PARTS), "save"],
            description_placeholders={
                "checks": await async_checks_text(self.hass, self.config_entry),
                "state": " ".join(lines),
            },
        )

    async def async_step_save(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Check everything again, then save once: the forms' keys from this flow, every other key
        as stored now. Nothing reloads. The settings changed elsewhere since this flow read them
        (the dashboard's tab saved): nothing is saved, the flow ends with ``changed_elsewhere``,
        and the user opens the options again."""
        self._load()
        if revision(self.config_entry.options) != self._revision:
            return self.async_abort(reason="changed_elsewhere")
        problem = first_problem(self._options)
        if problem is not None:
            return await self._async_problem(problem[1])
        current = self.config_entry.options
        data = merged(self._options, current)
        return self.async_create_entry(data=data)
