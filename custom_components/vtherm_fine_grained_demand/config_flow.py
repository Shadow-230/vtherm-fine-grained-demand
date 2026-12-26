"""The plugin's configuration: adding it, and its options.

Both flows are a menu of parts — General (the level of detail), When to heat, and at the advanced
level Advanced, a sub-menu of four parts (other reasons to heat, how many votes start the boiler,
small zones, the sensor "Heat unavailable"). Each part returns to its menu once its checks pass;
nothing is saved before "Create" (adding) or "Save and finish" (the options), which check
everything again. The menu's description lists what the plugin finds in Versatile Thermostat now;
those checks never block. What is stored, shown and refused is ``options.py``'s; VT is read only
through ``zones.py`` and ``vt_boundary.py``.
The plugin decides about the boiler once it is set up: the setup's notice stands on the page with
"Create", and saved options apply live, without a reload. The flows write nothing to VT, its
entities or the boiler.

The forms with several settings group them in sections, all open. Home Assistant's form draws an
error on a section, never on a field inside it, and a number refused by a selector inside a section
comes back as raw English: so those selectors carry no range, ``options.py`` refuses, and the error
stands on the first section with a wrong field, naming that field (one error at a time: a form has
one set of placeholders). Differences of temperature are shown in Home Assistant's unit; an answer
is read in the unit of the form that was shown.

The generated lines (the checks, the menus' states, the Zones note, the errors' placeholders) are
read in Home Assistant's system language; the static texts follow the user's profile language.
"""

from __future__ import annotations

import logging
import math
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, ClassVar, Final, TypeGuard

import probatio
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
from .core.params import PUMP_DOMAINS, ZoneParams
from .heat import own_entities
from .options import (
    ADVANCED_STEPS,
    ALONE,
    CELSIUS,
    FIELDS,
    LEVEL,
    LEVEL_ADVANCED,
    LEVEL_SIMPLE,
    RESTORE,
    Degrees,
    OptionError,
    OptionField,
    Section,
    Step,
    Unit,
    advanced_stored,
    alone_from_answer,
    apply_form,
    clean_options,
    error_values,
    first_problem,
    form_errors,
    form_values,
    merged,
    revision,
    shown_fields,
    shown_range,
    to_shown,
    to_stored,
)
from .runtime import ControlState, FgdRuntime
from .units import degrees_of, example, number_text
from .vt_boundary import (
    VT_DOMAIN,
    VtCentral,
    count_threshold_off,
    power_threshold_off,
    read_central,
)
from .zones import VtZone, ZonesUnreadable, vt_zones

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)

TITLE: Final = "VTherm Fine-Grained Demand"

_ADVANCED: Final = "advanced"
"""The main menus' item for the Advanced sub-menu (also its step id)."""
_BACK: Final = "back"
_VT_CHECK: Final = "vt_check"
_ZONES_NOTE: Final = "zones_note"
_MENU_STATE: Final = "menu_state"
_LEVEL_KEY: Final = "level"
"""The level select's translation key (``selector.level.options``)."""
_VOTES: Final = "votes"
"""The votes' unit of measurement and the number selector's translation key, so that the unit reads
``selector.votes.unit_of_measurement.votes`` in the translations."""
_SECTION_IDS: Final = frozenset(item.value for item in Section)
"""The ids of the form's sections: the keys of an answer that hold the section's fields."""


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
    """Why the Zones form offers what it does."""

    SOME = "some"
    NONE = "none"
    UNREADABLE = "unreadable"
    VT_MISSING = "vt_missing"


class MenuState(StrEnum):
    """A menu's state line."""

    LEFT = "left"
    READY = "ready"
    CHANGED = "changed"
    UNCHANGED = "unchanged"
    REPLACED = "replaced"
    PARTS_DONE = "parts_done"
    """The Advanced sub-menu: all its parts confirmed."""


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
        values = {"count": f"{count:g}", "power": f"{power:g}"}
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


def zone_choices(zones: tuple[VtZone, ...]) -> list[SelectOptionDict]:
    """The zones VT's central boiler counts, by their VT titles."""
    counted = sorted(
        (zone for zone in zones if zone.counted),
        key=lambda zone: (zone.title.casefold(), zone.unique_id),
    )
    return [SelectOptionDict(value=zone.unique_id, label=zone.title) for zone in counted]


@dataclass(frozen=True, slots=True)
class ZonesOffer:
    """What the Small zones form offers now, and why it offers nothing when it does not."""

    choices: list[SelectOptionDict]
    """The zones VT's central boiler counts; empty when none, or VT cannot be read."""
    existing: frozenset[str] | None
    """Every thermostat of VT now; None when they cannot be told (a stored id is then kept)."""
    note: ZonesNote | None
    """Set only when VT is missing or its thermostats cannot be read."""


def zones_offer(hass: HomeAssistant) -> ZonesOffer:
    """The zones to offer now, from ``zones.py`` only. Never raises for an unreadable VT."""
    if VT_DOMAIN not in hass.config.components:
        return ZonesOffer([], None, ZonesNote.VT_MISSING)
    try:
        zones = vt_zones(hass)
    except ZonesUnreadable:
        return ZonesOffer([], None, ZonesNote.UNREADABLE)
    return ZonesOffer(zone_choices(zones), frozenset(zone.unique_id for zone in zones), None)


def unit_text(item: OptionField, degrees: Degrees) -> str:
    """The unit written beside ``item``'s number, in a form or an error text: Home Assistant's
    for a temperature difference, none for votes and plain counts (the selector's own
    translation names the votes)."""
    if item.unit is Unit.DEGREES:
        return degrees.symbol
    if item.unit is Unit.VOTES:
        return ""
    return item.unit.value


def _optional(key: str, value: object) -> probatio.Optional:
    """The marker of a setting that may be left empty, ``value`` suggested when there is one."""
    if value is None:
        return probatio.Optional(key)
    return probatio.Optional(key, description={"suggested_value": value})


def field_entry(
    item: OptionField,
    value: object,
    degrees: Degrees,
    *,
    ranged: bool,
    excluded: Collection[str] = (),
) -> tuple[
    probatio.Optional | probatio.Required, BooleanSelector | EntitySelector | NumberSelector
]:
    """The form's marker and selector of one setting. ``ranged``: the number carries its range as
    the selector's min and max (Home Assistant then refuses beyond it with its own message); not
    inside a section, where that message would not stand on the field. ``excluded``: the entities
    an entity's selector does not offer."""
    if item.flag:
        return probatio.Required(item.key, default=value), BooleanSelector()
    if item.entity:
        entities = EntitySelectorConfig(
            domain=list(PUMP_DOMAINS), exclude_entities=sorted(excluded)
        )
        return _optional(item.key, value), EntitySelector(entities)
    step = degrees.step if item.unit is Unit.DEGREES else item.step_size
    config = NumberSelectorConfig(step=step, mode=NumberSelectorMode.BOX)
    if ranged:
        limits = shown_range(item, degrees=degrees)
        if limits is not None:
            config["min"], config["max"] = limits
    unit = unit_text(item, degrees)
    if item.unit is Unit.VOTES:
        config["unit_of_measurement"] = _VOTES
        config["translation_key"] = _VOTES
    elif unit:
        config["unit_of_measurement"] = unit
    if item.optional:
        return _optional(item.key, value), NumberSelector(config)
    return probatio.Required(item.key, default=value), NumberSelector(config)


def form_schema(
    step: Step,
    values: Mapping[str, Any],
    *,
    fields: Sequence[OptionField] | None = None,
    degrees: Degrees = CELSIUS,
    restore: bool = False,
    excluded: Collection[str] = (),
) -> probatio.Schema:
    """The form of General or a part with settings, with ``values`` as its defaults. ``fields``:
    the settings the form shows (``shown_fields``; None: all the step's). Settings of a section
    are grouped in it, the section open; their numbers carry no range. ``excluded``: the entities
    no selector offers (the plugin's own)."""
    schema: dict[Any, Any] = {}
    if step is Step.GENERAL:
        schema[probatio.Required(LEVEL, default=values[LEVEL])] = SelectSelector(
            SelectSelectorConfig(
                options=[LEVEL_SIMPLE, LEVEL_ADVANCED],
                translation_key=_LEVEL_KEY,
                mode=SelectSelectorMode.LIST,
            )
        )
        if restore:
            default = values.get(RESTORE) is True
            schema[probatio.Required(RESTORE, default=default)] = BooleanSelector()
        return probatio.Schema(schema)
    shown = tuple(item for item in FIELDS if item.step is step) if fields is None else fields
    buckets: dict[Section, dict[Any, Any]] = {}
    for item in shown:
        marker, selector = field_entry(
            item,
            values.get(item.key),
            degrees,
            ranged=item.section is None,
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


_BY_KEY: Final = {item.key: item for item in FIELDS}


def error_number(value: object, unit: str, language: str) -> str:
    """A number of an error text, with its unit, written as the language writes it."""
    if _is_number(value):
        return number_text(float(value), unit, language)
    return str(value)


def error_placeholders(
    texts: Mapping[str, str],
    category: str,
    candidate: Mapping[str, Any],
    step: Step,
    item: OptionField,
    code: str,
    degrees: Degrees,
    language: str,
) -> dict[str, str]:
    """The placeholders of an error's text: the setting's label (``field``), and what
    ``options.py`` says of the error (``low``, ``high``, ``other``: a label), in the unit and the
    language given. ``candidate``: the options the error was found in (the answers applied)."""
    found: dict[str, str] = {"field": field_label(texts, category, item)}
    unit = unit_text(item, degrees)
    for name, value in error_values(candidate, step, item.key, code, degrees).items():
        if name == "other":
            partner = _BY_KEY.get(str(value))
            found[name] = field_label(texts, category, partner) if partner else str(value)
        else:
            found[name] = error_number(value, unit, language)
    return found


def _plain_number(value: float, language: str) -> str:
    """A number without a unit."""
    return number_text(value, "", language).strip()


def field_placeholders(degrees: Degrees, language: str) -> dict[str, str]:
    """The placeholders the texts of the settings' fields and errors carry, always all of them (the
    error's four empty until an error fills them): the "When to heat" example and the very cold
    zone's numbers in the user's unit, written as ``language`` writes them."""
    zone = ZoneParams()
    return {
        "very_cold": number_text(zone.level2_shortfall_k * degrees.per_k, degrees.symbol, language),
        "very_cold_min": _plain_number(zone.level_s / 60.0, language),
        **example(degrees, language),
        "field": "",
        "other": "",
        "low": "",
        "high": "",
    }


def _control_state(entry: ConfigEntry | None) -> ControlState | None:
    """The plugin's state toward VT while its entry runs; None when it does not (or cannot be
    told): the options then have no line about it. Never raises."""
    try:
        runtime = getattr(entry, "runtime_data", None) if entry is not None else None
        if isinstance(runtime, FgdRuntime):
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


_MAIN_PARTS: Final = (Step.GENERAL.value, Step.WHEN.value, _ADVANCED)
"""The main menus' parts, in their order."""


def _part_of(step: Step) -> str:
    """The main menu's item that holds ``step``."""
    return _ADVANCED if step in ADVANCED_STEPS else step.value


def _part_of_problem(problem: str, level: object) -> str:
    """The main menu's part a problem of ``clean_options`` belongs to: the part of the setting
    (``alone``: small zones), General when the setting is not shown at the current ``level``, and
    for anything else."""
    shown = level == LEVEL_ADVANCED
    for item in FIELDS:
        if problem == f"{item.group.value}.{item.name}":
            if not shown and (item.advanced or item.step in ADVANCED_STEPS):
                return Step.GENERAL.value
            return _part_of(item.step)
    if problem == ALONE:
        return _part_of(Step.ZONES) if shown else Step.GENERAL.value
    return Step.GENERAL.value


class _Parts(ConfigEntryBaseFlow):
    """The parts both flows share: General, When to heat and the Advanced sub-menu."""

    _CATEGORY: ClassVar[str]
    """The translations' category: ``config`` or ``options``."""
    _MAIN: ClassVar[str]
    """The main menu's step id: ``menu`` or ``init``."""

    def __init__(self) -> None:
        super().__init__()
        self._options: dict[str, Any] = {LEVEL: LEVEL_SIMPLE, ALONE: []}
        """The options as the forms have made them: canonical, nothing saved yet."""
        self._confirmed: set[Step] = set()
        self._pending: dict[Step, dict[str, str]] = {}
        """Errors for a form "Create" / "Save and finish" opens."""
        self._changed: set[Step] = set()
        self._zones_shown: list[str] | None = None
        """The zone ids the last shown Zones form offered (empty: the form without a field);
        None before it is shown."""
        self._shown_degrees: Degrees | None = None
        """The unit of the last shown form of settings: its answer is read in it, also when Home
        Assistant's unit changes before "Submit"; None before any is shown."""

    # The menus

    async def _async_main_menu(self) -> ConfigFlowResult:
        raise NotImplementedError

    def _main_items(self) -> list[str]:
        """The main menu's parts; its last item is the flow's."""
        simple = self._options.get(LEVEL) != LEVEL_ADVANCED
        general = "general_hidden" if simple and advanced_stored(self._options) else "general"
        items = [general, Step.WHEN.value]
        if not simple:
            items.append(_ADVANCED)
        return items

    def _missing_parts(self) -> list[str]:
        """The main menu's parts not confirmed yet (Advanced until all its parts are)."""
        steps: tuple[Step, ...] = (Step.GENERAL, Step.WHEN)
        if self._options.get(LEVEL) == LEVEL_ADVANCED:
            steps += ADVANCED_STEPS
        missing: list[str] = []
        for step in steps:
            if step not in self._confirmed and _part_of(step) not in missing:
                missing.append(_part_of(step))
        return missing

    def _changed_parts(self) -> list[str]:
        """The main menu's parts changed in this flow, in menu order."""
        parts = {_part_of(step) for step in self._changed}
        return [part for part in _MAIN_PARTS if part in parts]

    async def _async_state(
        self, state: MenuState, parts: Sequence[str] = (), menu: str | None = None
    ) -> str:
        """A menu's state line, naming ``parts`` by their labels in ``menu`` (the main menu by
        default), in Home Assistant's language."""
        states = await _async_texts(self.hass, "selector")
        text = option_text(states, _MENU_STATE, state.value)
        if not parts:
            return text
        labels = await _async_texts(self.hass, self._CATEGORY)
        prefix = f"component.{DOMAIN}.{self._CATEGORY}.step.{menu or self._MAIN}.menu_options"
        names = ", ".join(labels.get(f"{prefix}.{part}") or part for part in parts)
        return f"{text} {names}."

    async def async_step_advanced(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """The Advanced sub-menu: its parts, then "Back"."""
        return self.async_show_menu(
            step_id=_ADVANCED,
            menu_options=[*(step.value for step in ADVANCED_STEPS), _BACK],
            description_placeholders={"state": await self._async_advanced_state()},
        )

    async def _async_advanced_state(self) -> str:
        """The setup's: the parts still to confirm, or all confirmed."""
        left = [step.value for step in ADVANCED_STEPS if step not in self._confirmed]
        if left:
            return await self._async_state(MenuState.LEFT, left, _ADVANCED)
        return await self._async_state(MenuState.PARTS_DONE)

    async def async_step_back(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Back from the Advanced sub-menu to the main menu."""
        return await self._async_main_menu()

    # The parts

    async def _async_step_of(self, step: Step) -> ConfigFlowResult:
        """``step``'s form without input."""
        if step is Step.GENERAL:
            return await self.async_step_general()
        if step is Step.ZONES:
            return await self.async_step_zones()
        return await self._async_field_step(step, None)

    async def _async_confirmed(self, step: Step, before: Mapping[str, Any]) -> ConfigFlowResult:
        """``step`` passed its checks: confirmed (changed when the options did), back to the menu
        it was opened from."""
        self._confirmed.add(step)
        if self._options != before:
            self._changed.add(step)
        if step in ADVANCED_STEPS:
            return await self.async_step_advanced()
        return await self._async_main_menu()

    async def _async_problem(self, problem: tuple[Step, dict[str, str]]) -> ConfigFlowResult:
        """Open the form that can fix what "Create" / "Save and finish" found, with its errors —
        never a step the current menus do not offer (an advanced part at the simple level): then
        General, which says an advanced setting hidden at this level does not fit."""
        step, errors = problem
        offered: tuple[Step, ...] = (Step.GENERAL, Step.WHEN)
        if self._options.get(LEVEL) == LEVEL_ADVANCED:
            offered += ADVANCED_STEPS
        if step not in offered:
            step, errors = Step.GENERAL, {LEVEL: OptionError.HIDDEN_CONFLICT.value}
        self._pending[step] = dict(errors)
        return await self._async_step_of(step)

    async def async_step_general(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """The level of detail, and "Restore advanced settings to their defaults"."""
        if user_input is not None:
            errors = form_errors(self._options, Step.GENERAL, user_input)
            if not errors:
                before = self._options
                self._options = apply_form(self._options, Step.GENERAL, user_input)
                return await self._async_confirmed(Step.GENERAL, before)
            values: dict[str, Any] = {
                LEVEL: user_input.get(LEVEL, form_values(self._options, Step.GENERAL)[LEVEL]),
                RESTORE: user_input.get(RESTORE) is True,
            }
        else:
            errors = self._pending.pop(Step.GENERAL, {})
            values = form_values(self._options, Step.GENERAL)
        return self.async_show_form(
            step_id=Step.GENERAL.value,
            data_schema=form_schema(Step.GENERAL, values, restore=True),
            errors=errors or None,
        )

    async def async_step_general_hidden(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """General, so named in the menu while hidden advanced settings are active."""
        return await self.async_step_general(user_input)

    async def async_step_zones(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Small zones: the zones that may start the boiler alone (a double vote), among those
        VT's central boiler counts."""
        hass = self.hass
        offer = zones_offer(hass)
        existing, note, offered = offer.existing, offer.note, offer.choices
        offered_ids = [choice["value"] for choice in offered]
        stored_alone = self._options.get(ALONE)
        stored = [
            item
            for item in (stored_alone if isinstance(stored_alone, list | tuple) else [])
            if isinstance(item, str)
        ]
        if user_input is not None:
            # The answer is read against what the shown form offered, not what VT offers now: a
            # zone counted (or VT unloaded) between showing and submitting changes nothing.
            shown = self._zones_shown if self._zones_shown is not None else offered_ids
            self._zones_shown = None
            alone = alone_from_answer(stored, shown, user_input.get(ALONE), existing)
            before = self._options
            self._options = {**self._options, ALONE: alone}
            return await self._async_confirmed(Step.ZONES, before)
        texts = await _async_texts(hass, "selector")
        self._zones_shown = offered_ids
        if not offered:
            note = note or ZonesNote.NONE
            return self.async_show_form(
                step_id=Step.ZONES.value,
                description_placeholders={"note": option_text(texts, _ZONES_NOTE, note.value)},
            )
        suggested = [item for item in stored if item in offered_ids]
        selector = SelectSelector(
            SelectSelectorConfig(options=offered, multiple=True, mode=SelectSelectorMode.LIST)
        )
        return self.async_show_form(
            step_id=Step.ZONES.value,
            data_schema=probatio.Schema(
                {probatio.Optional(ALONE, description={"suggested_value": suggested}): selector}
            ),
            description_placeholders={
                "note": option_text(texts, _ZONES_NOTE, ZonesNote.SOME.value)
            },
        )

    async def async_step_when(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """When to heat: the cold zone's shortfall and wait, and (advanced) when it stops asking."""
        return await self._async_field_step(Step.WHEN, user_input)

    async def async_step_advanced_requests(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Advanced: the other reasons to heat."""
        return await self._async_field_step(Step.ADVANCED_REQUESTS, user_input)

    async def async_step_advanced_call(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Advanced: how many votes start the boiler."""
        return await self._async_field_step(Step.ADVANCED_CALL, user_input)

    async def async_step_advanced_heat(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Advanced: the sensor "Heat unavailable" — the minutes, and the boiler's pump."""
        return await self._async_field_step(Step.ADVANCED_HEAT, user_input)

    def _own_entities(self, step: Step) -> frozenset[str]:
        """The plugin's own entities, for a form that lets the user pick one; else none."""
        picks = any(item.entity for item in shown_fields(self._options, step))
        return own_entities(self.hass) if picks else frozenset()

    async def _async_field_step(
        self, step: Step, user_input: dict[str, Any] | None
    ) -> ConfigFlowResult:
        """A form of settings: refused with its error and the typed values kept, or applied and
        confirmed. The answer is read in the unit of the form that was shown. Home Assistant sends
        an emptied entity field as absent, which here means removed: the form always shows it."""
        degrees = degrees_of(self.hass)
        if user_input is not None:
            asked = self._shown_degrees or degrees
            answers = flatten_answers(user_input)
            for item in shown_fields(self._options, step):
                if item.entity:
                    answers.setdefault(item.key, None)
            errors = form_errors(
                self._options,
                step,
                answers,
                degrees=asked,
                own_entities=self._own_entities(step),
            )
            if not errors:
                before = self._options
                self._options = apply_form(self._options, step, answers, degrees=asked)
                return await self._async_confirmed(step, before)
            candidate = apply_form(self._options, step, answers, degrees=asked)
            shown = form_values(self._options, step, degrees=degrees)
            values = {
                item.key: _retyped(item, answers[item.key], asked, degrees)
                if item.key in answers
                else (None if item.optional else shown.get(item.key))
                for item in shown_fields(self._options, step)
            }
        else:
            errors = self._pending.pop(step, {})
            candidate = self._options
            values = form_values(self._options, step, degrees=degrees)
        return await self._async_show_fields(step, values, candidate, errors, degrees)

    async def _async_show_fields(
        self,
        step: Step,
        values: Mapping[str, Any],
        candidate: Mapping[str, Any],
        errors: Mapping[str, str],
        degrees: Degrees,
    ) -> ConfigFlowResult:
        """Show ``step``'s form in ``degrees``. Of ``errors`` (by form key, for ``candidate``, the
        options with the refused answer) only the first, in the form's order, is shown: on its
        section, or on its field where the form has none. The placeholders are always complete."""
        self._shown_degrees = degrees
        placeholders = field_placeholders(degrees, self.hass.config.language)
        shown_errors: dict[str, str] | None = None
        fields = shown_fields(self._options, step)
        if errors:
            found = next(((item, errors[item.key]) for item in fields if item.key in errors), None)
            if found is None:
                shown_errors = dict(errors)
            else:
                item, code = found
                shown_errors = {(item.section.value if item.section else item.key): code}
                placeholders.update(
                    await self._async_error_placeholders(candidate, step, item, code, degrees)
                )
        return self.async_show_form(
            step_id=step.value,
            data_schema=form_schema(
                step, values, fields=fields, degrees=degrees, excluded=self._own_entities(step)
            ),
            errors=shown_errors,
            description_placeholders=placeholders,
        )

    async def _async_error_placeholders(
        self,
        candidate: Mapping[str, Any],
        step: Step,
        item: OptionField,
        code: str,
        degrees: Degrees,
    ) -> dict[str, str]:
        """The placeholders of an error's text: the setting's label, and what ``options.py`` says
        of the error (``low``, ``high``, ``other``), in Home Assistant's language and unit."""
        language = self.hass.config.language
        texts = await _async_texts(self.hass, self._CATEGORY)
        return error_placeholders(
            texts, self._CATEGORY, candidate, step, item, code, degrees, language
        )


class FineGrainedDemandConfigFlow(_Parts, ConfigFlow, domain=DOMAIN):
    """Adding the plugin: one entry per Home Assistant (``single_config_entry``)."""

    VERSION = 1
    _CATEGORY: ClassVar[str] = "config"
    _MAIN: ClassVar[str] = "menu"

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """The first form is General."""
        return await self.async_step_general()

    async def _async_main_menu(self) -> ConfigFlowResult:
        return await self.async_step_menu()

    async def async_step_menu(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """The parts, then "Configuration incomplete" until each shown part is confirmed, then
        "Create"."""
        missing = self._missing_parts()
        if missing:
            state = await self._async_state(MenuState.LEFT, missing)
        else:
            state = await self._async_state(MenuState.READY)
        return self.async_show_menu(
            step_id=self._MAIN,
            menu_options=[*self._main_items(), "incomplete" if missing else "finish"],
            description_placeholders={
                "checks": await async_checks_text(self.hass),
                "state": state,
            },
        )

    async def async_step_incomplete(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """The first part not confirmed yet (Advanced: its sub-menu)."""
        missing = self._missing_parts()
        if not missing:
            return await self.async_step_menu()
        if missing[0] == _ADVANCED:
            return await self.async_step_advanced()
        return await self._async_step_of(Step(missing[0]))

    async def async_step_finish(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Check everything again, then create the entry: no data, the settings in the
        options."""
        problem = first_problem(self._options)
        if problem is not None:
            return await self._async_problem(problem)
        return self.async_create_entry(title=TITLE, data={}, options=self._options)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> FineGrainedDemandOptionsFlow:
        """The options: the same parts, saved together."""
        return FineGrainedDemandOptionsFlow()


class FineGrainedDemandOptionsFlow(_Parts, OptionsFlow):
    """The options: a menu of the parts, each returning to it; "Save and finish" saves them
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
        """The parts, then "Save and finish"; the description names what could not be used and
        what changed in this flow."""
        self._load()
        lines: list[str] = []
        if self._problems:
            level = self._options.get(LEVEL)
            parts = {_part_of_problem(problem, level) for problem in self._problems}
            replaced = [part for part in _MAIN_PARTS if part in parts]
            lines.append(await self._async_state(MenuState.REPLACED, replaced))
        changed = self._changed_parts() if self._options != self._original else []
        if changed:
            lines.append(await self._async_state(MenuState.CHANGED, changed))
        else:
            lines.append(await self._async_state(MenuState.UNCHANGED))
        return self.async_show_menu(
            step_id=self._MAIN,
            menu_options=[*self._main_items(), "save"],
            description_placeholders={
                "checks": await async_checks_text(self.hass, self.config_entry),
                "state": " ".join(lines),
            },
        )

    async def _async_advanced_state(self) -> str:
        """The options': the advanced parts changed in this flow, or none."""
        changed = [step.value for step in ADVANCED_STEPS if step in self._changed]
        if changed and self._options != self._original:
            return await self._async_state(MenuState.CHANGED, changed, _ADVANCED)
        return await self._async_state(MenuState.UNCHANGED)

    async def async_step_save(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Check everything again, then save once: E2's keys from this flow, every other key as
        stored now (the zones' switches' ``joining`` included). Nothing reloads. The settings
        changed elsewhere since this flow read them (the dashboard's tab saved): nothing is saved,
        the flow ends with ``changed_elsewhere``, and the user opens the options again."""
        self._load()
        if revision(self.config_entry.options) != self._revision:
            return self.async_abort(reason="changed_elsewhere")
        problem = first_problem(self._options)
        if problem is not None:
            return await self._async_problem(problem)
        current = self.config_entry.options
        data = merged(self._options, current)
        return self.async_create_entry(data=data)
