"""The plugin's data for AI assistants: four tools that only read.

Home Assistant collects ``async_get_tools`` from every integration that has this file whenever it
puts a set of AI tools together, for its Model Context Protocol server and for a voice assistant
that uses a language model. The plugin has no MCP code of its own, and nothing in the package
imports this module: whatever fails here, the heating is not touched.

**Who gets them.** The tools stand in the set "Assist" only, and only while at least one of the
plugin's own entities is exposed to the assistant asking (Home Assistant's "Expose" screen); each
call checks it again, since a set once put together may still be in use. The Model Context Protocol
server puts it together anew for each call, so there a tool taken back is not found at all. A zone
is told only where its VT climate is exposed too; the others are counted and never named, in every
tool. An entity (the boiler's pump, the one that holds the heating off) is named only where it is
exposed. What a tool answers goes to the AI provider the user chose, so when in doubt less is told.

**What they tell** is what the dashboard's commands and the entities already show, worked out by the
same functions, and the settings the running plugin judges with. No tool evaluates, writes, calls a
service or asks VT. What is not current is not told as current (``websocket_api.dashboard_view``),
and of a house that could not be judged neither sum is told, nor the call.
Codes come with their texts in Home Assistant's language (``<key>_text``), temperatures in its unit,
times in its time zone.

A tool never raises: wrong arguments, a plugin that does not run or is not exposed any more and a
failure are error results.
"""

from __future__ import annotations

import logging
import math
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Final

import probatio
from homeassistant.components.homeassistant.const import DATA_EXPOSED_ENTITIES
from homeassistant.components.llm import LLMTools
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import llm as ha_llm
from homeassistant.helpers.translation import async_get_translations
from homeassistant.loader import async_get_integration
from homeassistant.util import dt as dt_util

from .config_flow import field_label, option_text, unit_text
from .const import DOMAIN
from .core.heat import HeatReason
from .core.history import ZoneMark
from .core.house import Role
from .core.params import Way, written
from .entity import (
    FAILED_REASON,
    NOT_CHOSEN,
    ZoneRequest,
    house_judged,
    start_by,
    watts,
    zone_attributes,
)
from .heat import HEAT_KEY
from .history import history_view
from .issues import zone_prefix
from .options import (
    FIELDS,
    KEEP,
    OWN_KEYS,
    START_BY,
    WAY,
    ZONE_FIELDS,
    ZONES,
    Group,
    OptionField,
    Section,
    Step,
    clean_options,
    field_of,
    form_values,
    shown_fields,
    to_shown,
)
from .units import degrees_of
from .websocket_api import NOT_RUNNING, dashboard_view, running_runtime
from .zones import VtZone, ZonesUnreadable, climate_entity_id, vt_zones

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry

    from .core.params import ZoneSettings
    from .options import Degrees
    from .runtime import ZbdRuntime, ZoneView

__all__ = [
    "FAILED",
    "INVALID_ARGUMENTS",
    "NOT_EXPOSED",
    "NO_LONGER_EXPOSED",
    "PROMPT",
    "TOOLS",
    "async_get_tools",
]

_LOGGER = logging.getLogger(__name__)

# What the keys mean, for those who read only the prompt or only the answers: a client of the Model
# Context Protocol server lists the tools and may never ask for the prompt.
_HIDDEN: Final = (
    "Zones not exposed to this assistant are only counted, in the keys that end in _not_exposed."
)
_CODES: Final = (
    "A key that ends in _text says its code in words. null: not known, or there is none."
)
_LIMIT_UNIT: Final = "own_limit and to_end are in limit_unit."
_MEASURE: Final = (
    "Two sums, never added: either one starts the boiler. power: the watts the open zones that "
    "call by power ask for together (asked_w; a zone whose relay is in its pause is not in it); at "
    "starts_at_w, the power threshold set in VT's central boiler, the boiler starts (null: off, or "
    "never read). Such a zone asks for its power_w times what its regulator demands. "
    "temperature: what the open zones that call by temperature fill of their start "
    "(share_of_start), which is 1; a zone fills it by its shortfall as a share of its "
    "own_limit. One zone can be enough: by temperature at its own_limit, by power at its "
    "own_limit_w. A zone that may not call alone counts at most as "
    "much as the others of its way together; one whose thermometer is silent (role unsure) not at "
    "all; one by power without power_w never starts the boiler, nor does one without starts_at_w, "
    "unless it is set to start it alone from given watts."
)
_CALL: Final = (
    "The call: until the boiler has run in it, it is taken back as soon as no start holds (by "
    "power: already the level where it would end); after that it goes on until nothing holds it. "
    "end_w beside asked_w: the zones by power hold it together until they ask for less; it is "
    "starts_at_w minus hysteresis_w, a setting of the home."
)
_HOLDS: Final = (
    "What holds the call. By temperature each zone in it, until it has had enough (to_end); one "
    "that may not call alone only while the valve of another zone in the call is open (not of one "
    "by power while nothing by power holds the call), or while it is still cold and its setting "
    "keep allows it. By power the zones together, until asked_w is "
    "under end_w (one that may not call alone counts there at most as much as the others, unless "
    "its keep is while_cold); and a zone set to call alone from given watts by itself too, until "
    "it asks for less than its own end_w: those watts minus hysteresis_w. A zone by power with its "
    "valve or relay shut holds nothing. end_w 0: until no open zone asks; null: no such hold now."
)
_REASONS: Final = (
    "Reason resting: the call goes on, the boiler stands still until a relay is on again; no other "
    "room's open valve can carry the burn meanwhile. Reason held_off: zones need heat, but the "
    "entity chosen in the settings (held_off_entity) holds the heating off: no heat until it is "
    "off again; a call that has run goes on. Reason all_silent: no thermometer reports, no "
    "heat until one does. Reason evaluation_failed: nothing current is known."
)
_ZONE_TERMS: Final = (
    "full_demand_share_pct: the share of a zone's running time at full demand since that count "
    "began, possibly weeks; keeps_asking: that share is suspiciously high; never: why the zone can "
    "never call. An old temperature is null, and the shortfall with it."
)
_VT_SIDE: Final = (
    "vt_thresholds and vt_boiler_before: what VT said at its last question, vt_asked_ago_s seconds "
    "ago, the second being its command before that question. vt_rule: the plugin's answer beside "
    "VT's own rule; only_vt_heat: only VT's rule would have heated; only_plugin_heat: only the "
    "plugin wanted heat."
)
PROMPT: Final = (
    "Zone Boiler Demand for Versatile Thermostat decides whether the house needs the boiler now: "
    "every zone that wants heat and has its valve open counts, by temperature (how far it is below "
    "its setpoint) or by power (the watts it asks for), as set for the zone; when the zones of "
    "either way need enough, the plugin asks Versatile Thermostat (VT) for heat, and VT switches "
    "the boiler. Its tools "
    f"({DOMAIN}__…) tell "
    "its answer and why, the zones as it sees them, its last 24 hours and its settings. They only "
    "read: none of them changes the boiler, a zone or a setting, and none reads the boiler itself. "
    "Temperatures are in the unit each answer names. "
    f"{_LIMIT_UNIT} {_HIDDEN} {_CODES} {_MEASURE} {_CALL} {_HOLDS} {_REASONS} {_ZONE_TERMS} "
    f"{_VT_SIDE}"
)
INVALID_ARGUMENTS: Final = "invalid_arguments"
FAILED: Final = "failed"
NO_LONGER_EXPOSED: Final = "not_exposed"
NOT_EXPOSED: Final = "set, not exposed"
"""What is told of an entity that is chosen but not exposed to the assistant asking."""
_NOT_RUNNING_MESSAGE: Final = (
    "Zone Boiler Demand is not running: it is not set up, it is disabled, or its setup failed. "
    "Check it under Settings → Devices & services."
)
_NO_LONGER_EXPOSED_MESSAGE: Final = (
    "Zone Boiler Demand is not exposed to this assistant any more, so nothing is told. To allow it "
    "again, expose one of its entities under Settings → Voice assistants → Expose."
)
_FAILED_MESSAGE: Final = (
    "The tool could not read Zone Boiler Demand's data; the error is in Home Assistant's log."
)

HOURS_MAX: Final = 24
"""The record's whole length, and the default."""
LIMIT_DEFAULT: Final = 50
LIMIT_MAX: Final = 200
NAME_MAX: Final = 100
"""A zone's name is cut there: it is the user's text and may be of any length."""
_TEXT_CATEGORIES: Final = ("entity", "options", "selector", "issues")
_HEAT_CALL: Final = "binary_sensor.heat_call"
_HEAT_UNAVAILABLE: Final = "binary_sensor.heat_unavailable"
_ZONE_REQUEST: Final = "sensor.zone_request"


def _exposed(hass: HomeAssistant, assistant: str, entity_id: str | None) -> bool:
    """Whether the entity is exposed to the assistant, as Home Assistant decides it, asked in the
    way that stores nothing; never while Home Assistant cannot tell."""
    exposure = hass.data.get(DATA_EXPOSED_ENTITIES)
    if exposure is None or entity_id is None:
        return False
    return exposure.async_get_should_expose(assistant, entity_id) is True


def _own_entity_exposed(hass: HomeAssistant, assistant: str) -> bool:
    """Whether an entity of the plugin's entry, not disabled, is exposed to the assistant."""
    registry = er.async_get(hass)
    return any(
        _exposed(hass, assistant, found.entity_id)
        for entry in hass.config_entries.async_entries(DOMAIN)
        for found in er.async_entries_for_config_entry(registry, entry.entry_id)
        if found.disabled_by is None
    )


@callback
def async_get_tools(
    hass: HomeAssistant, llm_context: ha_llm.LLMContext, api_id: str
) -> LLMTools | None:
    """The tools for "Assist", while one of the plugin's entities is exposed to the assistant
    asking; None for any other set or assistant."""
    assistant = llm_context.assistant
    if api_id != ha_llm.LLM_API_ASSIST or not isinstance(assistant, str) or not assistant:
        return None
    if not _own_entity_exposed(hass, assistant):
        return None
    return LLMTools(tools=[tool() for tool in TOOLS], prompt=PROMPT)


# What every tool shares


@dataclass(frozen=True, slots=True)
class _Ask:
    """One call: the running plugin, the assistant asking and the texts."""

    hass: HomeAssistant
    runtime: ZbdRuntime
    entry: ConfigEntry
    assistant: str
    texts: Mapping[str, str]
    version: str | None
    zones: Mapping[str, VtZone] | None
    """VT's thermostats now, by id: the only names told. None while VT cannot be read."""

    @property
    def unit(self) -> str:
        return str(self.hass.config.units.temperature_unit)

    def zone(self, unique_id: str) -> tuple[str, str] | None:
        """The name and the climate's id of a zone that may be told: one VT has now, its climate
        exposed to the assistant. None for any other. Every tool names a zone through this."""
        entity_id = climate_entity_id(self.hass, unique_id)
        zone = self.zones.get(unique_id) if self.zones is not None else None
        if entity_id is None or zone is None:
            return None
        if not _exposed(self.hass, self.assistant, entity_id):
            return None
        return _name(zone.title) or _name(unique_id), entity_id

    def text(self, path: str, code: object) -> str | None:
        """The text of a code, ``path`` without the part before the entity's name; the code itself
        when there is none; None beside None."""
        if code is None:
            return None
        return self.texts.get(f"component.{DOMAIN}.{path}.{code}") or str(code)

    def state(self, entity: str, code: object) -> str | None:
        return self.text(f"entity.{entity}.state", code)

    def attribute(self, entity: str, name: str, code: object) -> str | None:
        return self.text(f"entity.{entity}.state_attributes.{name}.state", code)

    def coded(self, entity: str, values: Mapping[str, Any], *names: str) -> dict[str, Any]:
        """The named attributes of ``entity``, each code with its text beside it."""
        told: dict[str, Any] = {}
        for name in names:
            told[name] = values[name]
            told[f"{name}_text"] = self.attribute(entity, name, values[name])
        return told


def _name(title: str) -> str:
    """A title in one line of at most ``NAME_MAX`` characters."""
    return " ".join(title.split())[:NAME_MAX].rstrip()


def _time(seconds: object) -> str | None:
    """UTC seconds as ISO 8601 in Home Assistant's time zone, whole seconds; None for no time."""
    if isinstance(seconds, bool) or not isinstance(seconds, int | float):
        return None
    try:
        return dt_util.as_local(dt_util.utc_from_timestamp(math.floor(seconds))).isoformat()
    except OverflowError, OSError, ValueError:
        return None


def _zones_now(hass: HomeAssistant) -> dict[str, VtZone] | None:
    """VT's thermostats by id; None while VT cannot be read."""
    try:
        return {zone.unique_id: zone for zone in vt_zones(hass)}
    except ZonesUnreadable:
        return None


def _judged(ask: _Ask, view: Mapping[str, Any]) -> bool:
    """Whether the last evaluation is current and could judge the house: the dashboard's answer has
    the house then, and the sums of its zones."""
    snapshot = ask.runtime.snapshot
    if view["house"] is None or snapshot is None or ask.runtime.blind:
        return False
    return house_judged(snapshot)


def _rows(ask: _Ask, view: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The dashboard's rows of the zones, less what is not current: the shortfall beside an old
    temperature; of a house not judged, what the zones ask for and their places in the call; and
    while nothing of VT can be read, what the last readings left standing for a while."""
    judged = _judged(ask, view)
    rows: list[dict[str, Any]] = []
    for given in view["zones"]:
        row = dict(given)
        if row["temperature"] is None:
            row["shortfall"] = None
        if not judged:
            row.update(dict.fromkeys(("fill", "asked_w", "member", "holds", "to_end", "end_w")))
        if ask.runtime.blind:
            row.update(state=None, demand=None)
            if row["role"] not in (Role.NO_WAY, Role.UNSURE):
                row["role"] = Role.UNREADABLE.value
        rows.append(row)
    return rows


def _sums(asked_w: object, starts_at_w: object, share: object) -> dict[str, Any]:
    """The two sums that start the boiler, each beside its start; they are never added."""
    return {
        "power": {"asked_w": asked_w, "starts_at_w": starts_at_w},
        "temperature": {"share_of_start": share},
    }


def _house_sums(house: Mapping[str, Any] | None) -> dict[str, Any]:
    """The sums now, that by power with its end too."""
    now = house or {}
    sums = _sums(now.get("asked_w"), now.get("threshold_w"), now.get("shortage_fill"))
    sums["power"].update({key: now.get(key) for key in ("hysteresis_w", "end_w")})
    return sums


def _on_off(value: bool | None) -> str | None:
    return None if value is None else ("on" if value else "off")


def _error(code: str, message: str) -> ha_llm.ToolResult:
    return ha_llm.ToolResult(data={"error": code, "message": message}, error=True)


async def _async_texts(hass: HomeAssistant) -> dict[str, str]:
    """The plugin's texts in Home Assistant's language, English where one is missing."""
    texts: dict[str, str] = {}
    for category in _TEXT_CATEGORIES:
        texts.update(await async_get_translations(hass, hass.config.language, category, [DOMAIN]))
    return texts


class ReadTool(ha_llm.Tool):
    """A tool that only reads: the arguments checked, the running plugin found, the answer built
    from memory; an error result, never an exception, where any of it fails."""

    integration = DOMAIN
    notes: str
    """What the description has no room for, told with every answer."""
    annotations = ha_llm.ToolAnnotations(
        read_only=True, destructive=False, idempotent=True, open_world=False
    )

    async def async_call(
        self, hass: HomeAssistant, tool_input: ha_llm.ToolInput, llm_context: ha_llm.LLMContext
    ) -> ha_llm.ToolResult:
        try:
            args = self.parameters(tool_input.tool_args)
        except probatio.Invalid as err:
            return _error(INVALID_ARGUMENTS, f"Wrong arguments: {err}")
        try:
            texts = await _async_texts(hass)
            version = (await async_get_integration(hass, DOMAIN)).version
            # From here on nothing waits: the answer is of one moment.
            runtime = running_runtime(hass)
            entry = next(
                (
                    found
                    for found in hass.config_entries.async_entries(DOMAIN)
                    if getattr(found, "runtime_data", None) is runtime
                ),
                None,
            )
            if runtime is None or entry is None:
                return _error(NOT_RUNNING, _NOT_RUNNING_MESSAGE)
            assistant = str(llm_context.assistant or "")
            if not _own_entity_exposed(hass, assistant):
                return _error(NO_LONGER_EXPOSED, _NO_LONGER_EXPOSED_MESSAGE)
            ask = _Ask(
                hass,
                runtime,
                entry,
                assistant,
                texts,
                None if version is None else str(version),
                _zones_now(hass),
            )
            return ha_llm.ToolResult(data={**self.answer(ask, args), "notes": self.notes})
        except Exception:
            _LOGGER.exception("The AI assistants' tool %s failed", self.name)
            return _error(FAILED, _FAILED_MESSAGE)

    def answer(self, ask: _Ask, args: Mapping[str, Any]) -> dict[str, Any]:
        """The tool's answer, plain JSON data."""
        raise NotImplementedError


# The tools


class StatusTool(ReadTool):
    name = f"{DOMAIN}__status"
    title = "Boiler demand status"
    description = (
        "Whether Zone Boiler Demand asks for the boiler's heat now, and why. answer: what "
        "Versatile Thermostat (VT) gets when it asks: heat, idle (no heat), or defer. With defer, "
        "or while control is not active, VT's own thresholds, or another plugin (control taken), "
        "decide. power: the watts the open zones ask for (asked_w); at starts_at_w the boiler "
        "starts. temperature: what the others fill of their start, 1. Either starts it, the two "
        "are never added. With call_has_run true the call goes on for zones_in_call: by "
        "temperature until each has had enough, by power until they ask for under end_w (null: "
        "notes). After the answer turns to heat VT still waits vt_activation_delay_s; a valve "
        "must stay open all that time. zones_asking: how many need heat. boiler_command: VT's "
        "last command, worked out from its questions, not a reading of the boiler. "
        "heat_unavailable: whether the radiators get no heat from it. repairs: what needs the "
        "user. notes: more. Use it for "
        "'does the house call the boiler, and why?'."
    )
    notes = (
        f"{_MEASURE} {_CALL} {_HOLDS} {_REASONS} {_VT_SIDE} answer_age_s: since the plugin last "
        "judged the house. "
        f"{_HIDDEN} zones_asking and zones_counted include them. {_CODES}"
    )

    def answer(self, ask: _Ask, args: Mapping[str, Any]) -> dict[str, Any]:
        view = dashboard_view(ask.hass, ask.runtime)
        house, rows = view["house"], _rows(ask, view)
        current, judged = house is not None, _judged(ask, view)
        told = {row["id"]: ask.zone(row["id"]) for row in rows}
        hidden = [row for row in rows if told[row["id"]] is None]
        in_call = [told[row["id"]] for row in rows if row["holds"]]
        names = [zone[0] for zone in in_call if zone is not None]
        repairs, repairs_hidden = _repairs(ask, view["issues"])
        age = ask.runtime.answer_age_s
        return {
            "plugin_version": ask.version,
            "temperature_unit": ask.unit,
            "evaluated_at": _evaluated_at(ask),
            **ask.coded(_HEAT_CALL, view, "answer", "reason", "control"),
            "answer_age_s": None if age is None else round(age),
            **_vt_said(ask),
            **_house_sums(house),
            "call_has_run": house["ran"] if judged else None,
            "zones_in_call": names if judged else None,
            "zones_in_call_not_exposed": len(in_call) - len(names) if judged else None,
            "zones_counted": len(rows) if current else None,
            "zones_not_exposed": len(hidden) if current else None,
            "zones_asking": _asking(rows) if judged else None,
            "zones_asking_not_exposed": _asking(hidden) if judged else None,
            "zones_not_readable": (
                sum(row["role"] in (Role.UNREADABLE, Role.UNSURE) for row in rows)
                if current
                else None
            ),
            "zones_outside": len(view["others"]) if current else None,
            "heat_unavailable": _heat_unavailable(ask),
            "vt_rule": _vt_rule(ask, current=current),
            "repairs": repairs,
            "repairs_not_exposed": repairs_hidden,
        }


def _evaluated_at(ask: _Ask) -> str | None:
    """When the zones were last read; None before the first time."""
    snapshot = ask.runtime.snapshot
    return None if snapshot is None else _time(snapshot.at)


def _asking(rows: Iterable[Mapping[str, Any]]) -> int:
    return sum(row["state"] == ZoneRequest.ASKS for row in rows)


def _vt_said(ask: _Ask) -> dict[str, Any]:
    """VT's side: its last question, its command to the boiler as worked out from the questions, and
    its activation delay; None for what is not known."""
    runtime, asked = ask.runtime, ask.runtime.control.asked
    watch, now = ask.hass.data.get(HEAT_KEY), runtime.now()
    thresholds = _on_off(asked.thresholds) if asked is not None else None
    before = _on_off(asked.boiler_on) if asked is not None else None
    command = off_for_s = None
    # Where the sensor "Heat unavailable" does not trust VT's word (VT lacks one of the boiler's
    # commands), neither does this: "off" would be told of a boiler nobody switched off.
    if watch is not None and watch.reason is not HeatReason.NOT_KNOWN:
        command, off_for_s = _on_off(watch.boiler), watch.off_for_s
    delay_s = runtime.vt_delay_s
    return {
        "vt_thresholds": thresholds,
        "vt_thresholds_text": ask.attribute(_HEAT_CALL, "vt_thresholds", thresholds),
        "vt_boiler_before": before,
        "vt_boiler_before_text": ask.attribute(_HEAT_CALL, "vt_boiler", before),
        "vt_asked_ago_s": None if asked is None or now is None else round(now - asked.at),
        "vt_activation_delay_s": None if delay_s is None else round(delay_s),
        "boiler_command": command,
        "boiler_command_text": ask.attribute(_HEAT_CALL, "vt_boiler", command),
        "boiler_off_min": None if off_for_s is None else int(off_for_s // 60),
    }


def _heat_unavailable(ask: _Ask) -> dict[str, Any] | None:
    """What the sensor "Heat unavailable" shows; None while it is not kept."""
    watch = ask.hass.data.get(HEAT_KEY)
    if watch is None:
        return None
    values = {"reason": watch.reason.value, "pump": watch.pump.value}
    return {"state": watch.unavailable, **ask.coded(_HEAT_UNAVAILABLE, values, *values)}


def _vt_rule(ask: _Ask, *, current: bool) -> dict[str, Any] | None:
    """The plugin's answer beside VT's own rule, and the totals; None before the first
    evaluation."""
    snapshot = ask.runtime.snapshot
    if snapshot is None:
        return None
    compare = snapshot.compare
    state = compare.kind.value if current else "not_compared"
    return {
        "state": state,
        "state_text": ask.state("sensor.vt_agreement", state),
        "since": _time(compare.since) if current else None,
        "only_vt_heat_min": int(compare.needless_s // 60),
        "only_vt_heat_times": compare.needless_spells,
        "only_plugin_heat_min": int(compare.waiting_s // 60),
        "only_plugin_heat_times": compare.waiting_spells,
        "counted_since": _time(compare.counted_since),
    }


def _repairs(ask: _Ask, issues: Iterable[Mapping[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    """The open repairs, and how many are of zones not exposed (never named)."""
    told: list[dict[str, Any]] = []
    hidden = 0
    for issue in issues:
        key, name = issue["key"], None
        text = ask.texts.get(f"component.{DOMAIN}.issues.{key}.title") or key
        prefix = zone_prefix(issue["id"])
        if prefix is not None:
            unique_id = issue["id"].removeprefix(prefix)
            zone = ask.zone(unique_id)
            if zone is None:
                # One of a thermostat that is gone is about to go too: not counted, unless VT cannot
                # be read and so nobody knows.
                hidden += ask.zones is None or unique_id in ask.zones
                continue
            name = zone[0]  # the name now: the repair keeps the one it was raised with
            text = text.replace("{zone}", name)
        told.append({"key": key, "text": text, "zone": name})
    return told, hidden


class ZonesTool(ReadTool):
    name = f"{DOMAIN}__zones"
    title = "Zones and the boiler"
    description = (
        "Each zone (a VT thermostat its central boiler counts) as the plugin sees it, the coldest "
        "first. way: how it calls the boiler. temperature: by its shortfall below the setpoint "
        "(negative above); it starts the boiler alone at own_limit; share_of_start: what it adds, "
        "1 starts. percent: by power, the watts it asks for (asked_w of power_w); it starts the "
        "boiler alone at own_limit_w, null: never. Both only if may_call_alone. null: not chosen, "
        "the zone does not call until it is in the settings. to_end: what is left until it has "
        "had enough. end_w: its own watts hold the call until it asks for less. holds_call: the "
        "call goes on for it. role: what it does, or why it does not count; held_open: open, "
        "not at its request; head_off: its radiator heads are switched off; no_power: its power or "
        "VT's threshold is missing. open: long enough. "
        "power_w null: not in VT. counts_as_pct, by temperature: its size, 100 for middle "
        "power. current false: nothing is current. "
        "notes: more. Use it for 'which zone keeps the boiler on?', 'why does this zone not call?'."
    )
    notes = f"{_MEASURE} {_CALL} {_HOLDS} {_LIMIT_UNIT} {_ZONE_TERMS} {_HIDDEN} {_CODES}"

    def answer(self, ask: _Ask, args: Mapping[str, Any]) -> dict[str, Any]:
        view = dashboard_view(ask.hass, ask.runtime)
        details, current = _zone_details(ask), view["reason"] != FAILED_REASON
        zones: list[dict[str, Any]] = []
        hidden = 0
        for row in _rows(ask, view):
            zone = ask.zone(row["id"])
            if zone is None:
                hidden += 1
                continue
            zones.append(
                {
                    "name": zone[0],
                    "entity_id": zone[1],
                    "request": row["state"],
                    "request_text": ask.state(_ZONE_REQUEST, row["state"]),
                    **ask.coded(_ZONE_REQUEST, row, "role", "blocked", "problem"),
                    "way": row["way"],
                    "way_text": ask.attribute(_ZONE_REQUEST, "way", row["way"] or NOT_CHOSEN),
                    "may_call_alone": row["may_call"],
                    "demand_pct": row["demand"],
                    "temperature": row["temperature"],
                    "setpoint": row["setpoint"],
                    "shortfall": row["shortfall"],
                    "in_call": row["member"],
                    "in_call_text": ask.attribute(_ZONE_REQUEST, "member", row["member"]),
                    "holds_call": row["holds"],
                    "share_of_start": row["fill"],
                    "own_limit": row["own_limit"],
                    "to_end": row["to_end"],
                    "limit_unit": _limit_unit(row["way"], ask.unit),
                    "asked_w": row["asked_w"],
                    "power_w": row["power_w"],
                    "own_limit_w": row["own_limit_w"],
                    "end_w": row["end_w"],
                    **details[row["id"]],
                }
            )
        return {
            "temperature_unit": ask.unit,
            "current": current,
            "evaluated_at": _evaluated_at(ask),
            **ask.coded(_HEAT_CALL, view, "reason"),
            **_house_sums(view["house"]),
            "zones": zones,
            "zones_not_exposed": hidden if current else None,
        }


def _limit_unit(way: str | None, degrees: str) -> str | None:
    """The unit of a zone's own limit and end by temperature; by power there are none, and the
    figures in watts say so by their names."""
    return degrees if way == Way.TEMPERATURE else None


def _zone_details(ask: _Ask) -> dict[str, dict[str, Any]]:
    """What the dashboard's rows do not have, by the zone's id."""
    snapshot = ask.runtime.snapshot
    if snapshot is None:
        return {}
    return {view.unique_id: _details(ask, view) for view in snapshot.zones}


def _details(ask: _Ask, view: ZoneView) -> dict[str, Any]:
    attributes = zone_attributes(view, None, ask.runtime.settings, ask.unit)
    never = attributes["never"]
    weighed = view.settings.way is not Way.PERCENT  # by power the watts count, no weight
    return {
        "open": view.result.open if view.result.opening_known else None,  # the sensor says no
        "counts_as_pct": round(view.weight * 100) if weighed else None,
        "full_demand_share_pct": attributes["asking_share"],
        "keeps_asking": attributes["rogue"],
        "never": never,
        "never_text": [ask.attribute(_ZONE_REQUEST, "never", code) for code in never],
    }


def _number(value: object) -> float:
    """A number given as an argument; a bool, a text, NaN and infinity are none."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise probatio.Invalid("expected a number")
    try:
        number = float(value)
    except OverflowError as err:
        raise probatio.Invalid("expected a smaller number") from err
    if not math.isfinite(number):
        raise probatio.Invalid("expected a finite number")
    return number


def _whole(value: object) -> int:
    """A whole number given as an argument (50.0 is one: JSON knows no difference)."""
    number = _number(value)
    if not number.is_integer():
        raise probatio.Invalid("expected a whole number")
    return int(number)


class HistoryTool(ReadTool):
    name = f"{DOMAIN}__history"
    title = "Boiler demand history"
    description = (
        "What the plugin answered over the last hours (24 at most), the newest first. An entry "
        "begins where the answer, who decides or what a zone does changes, and holds until the "
        "next newer one or a gap (nobody watched); the last can be from before the window. "
        "plugin_answer: true for heat, false for none, null for no answer. decided_by vt: VT's own "
        "thresholds, or another plugin (control taken), decided, whatever plugin_answer says; what "
        "they decided is not in the record. power, temperature: the two sums at the entry's time; "
        "asked_w at starts_at_w or share_of_start at 1 starts the boiler, a running call goes on "
        "below them. zones_asking: who needed heat; counts true: it counted or was in the call, "
        "false: it did not, for example with its valve shut. zones_not_known: not readable, a "
        "silent thermometer, no way of calling chosen, or by power with no request given. "
        "older_not_shown: entries left out by limit. Use it for 'how often did the "
        "house call the boiler last night, and which zone did?'."
    )
    notes = (
        "counts true: a zone that only counts together, one that calls alone and one the call "
        "still heats just above its setpoint look the same. power: the watts the open zones that "
        "call by power asked for, without those whose relay was in its pause; "
        "temperature: what the open zones that call by temperature filled of their start; "
        "the two are never added, and move on within an entry. A zone not counted then is "
        "in zones_not_known; a thermostat VT no longer has is left out. "
        f"{_HIDDEN} {_CODES}"
    )
    parameters = probatio.Schema(
        {
            probatio.Optional(
                "hours",
                default=HOURS_MAX,
                description="How many hours to look back from now (more than 0, at most 24).",
            ): probatio.All(
                _number,
                probatio.Coerce(float),
                probatio.Range(min=0, max=HOURS_MAX, min_included=False),
            ),
            probatio.Optional(
                "limit",
                default=LIMIT_DEFAULT,
                description="The most entries to tell, the newest first (1 to 200).",
            ): probatio.All(_whole, probatio.Coerce(int), probatio.Range(min=1, max=LIMIT_MAX)),
        }
    )

    def answer(self, ask: _Ask, args: Mapping[str, Any]) -> dict[str, Any]:
        record = history_view(ask.hass, ask.runtime)
        end = record["to"]
        start = max(record["from"], end - math.ceil(args["hours"] * 3600))
        zones = _recorded(ask, record)
        gaps = [(max(first, start), last) for first, last in record["gaps"] if last > start]
        entries = _entries(record, zones)
        inside = [entry for entry in entries if entry[0] > start]
        before = [entry for entry in entries if entry[0] <= start]
        # What held at the window's start, unless nobody watched any more by then.
        if before and not any(before[-1][0] <= first <= start for first, _last in record["gaps"]):
            inside.insert(0, before[-1])
        else:  # nothing is known before the first entry or the first gap: a time nobody watched
            until = min([end, *(entry[0] for entry in inside[:1]), *(gap[0] for gap in gaps[:1])])
            if gaps and gaps[0][0] == until:
                gaps[0] = (start, gaps[0][1])
            elif until > start:
                gaps.insert(0, (start, until))
        told = inside[-args["limit"] :]
        return {
            "from": _time(start),
            "to": _time(end),
            "entries": [{"time": _time(at), **entry} for at, entry in reversed(told)],
            "older_not_shown": len(inside) - len(told),
            "gaps": [{"from": _time(first), "to": _time(last)} for first, last in gaps],
            "zones_not_exposed": sum(zone.name is None and not zone.gone for zone in zones),
        }


@dataclass(frozen=True, slots=True)
class _Recorded:
    """A zone of the record as it stands now."""

    name: str | None
    """None: it may not be told."""
    gone: bool
    """VT no longer has the thermostat, so whether it was exposed is not known: it is left out.
    While VT cannot be read none is gone."""
    counted: bool
    """Judged now: one no longer counted is not "not known" ever since."""


def _recorded(ask: _Ask, record: Mapping[str, Any]) -> list[_Recorded]:
    """The record's zones, by their places in it."""
    snapshot = ask.runtime.snapshot
    counted = {view.unique_id for view in snapshot.zones} if snapshot is not None else set()
    zones: list[_Recorded] = []
    for unique_id in (zone["id"] for zone in record["zones"]):
        zone = ask.zone(unique_id)
        gone = ask.zones is not None and unique_id not in ask.zones
        zones.append(_Recorded(None if zone is None else zone[0], gone, unique_id in counted))
    return zones


def _entries(record: Mapping[str, Any], zones: list[_Recorded]) -> list[tuple[int, dict[str, Any]]]:
    """The record as it is told, oldest first, each entry with its time. A point begins an entry
    where anything told but the figures of the sums changes, and after a gap; an entry has the
    figures at its time."""
    marks: dict[int, str] = {}
    entries: list[tuple[int, dict[str, Any]]] = []
    said: tuple[object, ...] | None = None
    seen = 0
    for at, shortage, asked_w, threshold_w, call, decided_by, changed, _end in record["points"]:
        marks.update(changed)
        asked = _asked(marks, zones)
        says = (call, decided_by, shortage is None, asked_w is None, threshold_w is None, asked)
        if says != said or any(seen <= first < at for first, _last in record["gaps"]):
            answer = {"plugin_answer": call, "decided_by": decided_by}
            entries.append((at, {**answer, **_sums(asked_w, threshold_w, shortage), **asked}))
        said, seen = says, at
    return entries


def _asked(marks: Mapping[int, str], zones: list[_Recorded]) -> dict[str, Any]:
    """Who needed heat, and of whom nothing was known, by the zones' marks at their places."""
    asking: list[dict[str, Any]] = []
    not_known: list[str] = []
    asking_hidden = not_known_hidden = 0
    for index, mark in sorted(marks.items()):
        zone = zones[index]
        if mark == ZoneMark.NONE or zone.gone:
            continue
        if mark != ZoneMark.UNKNOWN:
            if zone.name is None:
                asking_hidden += 1
            else:
                asking.append({"zone": zone.name, "counts": mark == ZoneMark.FULL})
        elif zone.counted:
            if zone.name is None:
                not_known_hidden += 1
            else:
                not_known.append(zone.name)
    return {
        "zones_asking": asking,
        "zones_asking_not_exposed": asking_hidden,
        "zones_not_known": not_known,
        "zones_not_known_not_exposed": not_known_hidden,
    }


class SettingsTool(ReadTool):
    name = f"{DOMAIN}__settings"
    title = "Boiler demand settings"
    description = (
        "The settings the plugin judges with now. home: its page 'Home' by sections: for the zones "
        "by temperature the limit (there a zone of middle power starts the boiler by itself), the "
        "end and how long the shortage must last; for those by power hysteresis_w, how far under "
        "its start a call ends; and how to tell that the water still heats, for the sensor "
        "'Heat unavailable'. in_use false: it does nothing now. zones: way null: not "
        "chosen, the zone does not call the boiler until it is. By temperature: own_limit, null: "
        "worked out from the zone's power (the figure in force is in the zones tool). By power "
        "(way percent): start_by, when it starts the boiler, and own_limit_w, the watts given for "
        "alone_from. keep, only where it may not call alone: whether it is heated on once the "
        "other zones are done. not_usable, not_usable_of_zones (setting null: all of it): stored "
        "settings that were wrong and are back at their defaults; not_usable_not_exposed counts "
        "the others. Use it for 'how is it set up?'."
    )
    notes = (
        "own_limit is in limit_unit. Where the zones by power start the boiler is set in VT, as "
        "its central boiler's power threshold. held_off_entity: while this entity is on, the "
        "plugin does not call the boiler; when it cannot be read, the plugin decides as without "
        "it. "
        "in_use false: no counted zone calls that way, another choice hides it, or no entity is "
        "chosen. not_usable_not_exposed: also those of thermostats VT no longer "
        f"has. An entity is named only where it is exposed. {_HIDDEN} {_CODES}"
    )

    def answer(self, ask: _Ask, args: Mapping[str, Any]) -> dict[str, Any]:
        settings, degrees = ask.runtime.settings, degrees_of(ask.hass)
        zones: list[dict[str, Any]] = []
        ways: set[str] | None = None  # by which the counted zones call; None: not known
        hidden: int | None = None
        if ask.zones is not None:
            counted = [zone.unique_id for zone in ask.zones.values() if zone.counted]
            ways = {str(settings.zone_of(unique_id).way) for unique_id in counted}
            for unique_id in counted:
                if (zone := ask.zone(unique_id)) is not None:
                    zones.append(_zone_set(ask, zone[0], settings.zone_of(unique_id), degrees))
            zones.sort(key=lambda row: str(row["name"]).casefold())
            hidden = len(counted) - len(zones)
        return {
            "plugin_version": ask.version,
            "temperature_unit": ask.unit,
            "home": _home(ask, degrees, ways),
            "zones": zones,
            "zones_not_exposed": hidden,
            **_not_usable(ask),
        }


_WAY_OF_SECTION: Final = {"temperature": Way.TEMPERATURE.value, "power": Way.PERCENT.value}
"""The way of calling a section of the page is for; the other sections are for every home."""


def _home(ask: _Ask, degrees: Degrees, ways: Collection[str] | None) -> list[dict[str, Any]]:
    """The settings of the home by the sections of their page, as it shows them."""
    stored, _problems = clean_options(ask.entry.options)
    values = form_values(stored, Step.HOME, degrees)
    default = form_values({}, Step.HOME, degrees)
    shown = shown_fields(FIELDS, values)
    sections: dict[Section, list[dict[str, Any]]] = {}
    for item in FIELDS:
        if item.section is None:
            continue
        value, standard = values[item.key], default[item.key]
        in_use: bool | None = item in shown and not (item.entity and value is None)
        if (way := _WAY_OF_SECTION.get(item.section.value)) is not None:
            in_use = None if ways is None else way in ways
        sections.setdefault(item.section, []).append(
            {
                "key": item.key,
                "name": field_label(ask.texts, "options", item),
                "value": _shown(ask, item, value),
                "value_text": option_text(ask.texts, item.key, value) if item.choices else None,
                "unit": unit_text(item, degrees) or None,
                "default": standard,
                "differs": value != standard,
                "in_use": in_use,
            }
        )
    path = f"component.{DOMAIN}.options.step.{Step.HOME.value}.sections"
    return [
        {
            "section": section.value,
            "name": ask.texts.get(f"{path}.{section.value}.name") or section.value,
            "settings": rows,
        }
        for section, rows in sections.items()
    ]


def _shown(ask: _Ask, item: OptionField, value: Any) -> Any:
    """A value as the form shows it; an entity only where it is exposed."""
    if item.entity and value is not None and not _exposed(ask.hass, ask.assistant, value):
        return NOT_EXPOSED
    return value


def _zone_set(ask: _Ask, name: str, zone: ZoneSettings, degrees: Degrees) -> dict[str, Any]:
    """What is set for a zone that may be told."""
    way, own, own_w = zone.way, written(zone), None
    if way is Way.PERCENT:
        own, own_w = None, watts(own)
    elif own is not None and (item := field_of(OWN_KEYS[Way.TEMPERATURE])) is not None:
        own = to_shown(item, own, degrees)
    starts = start_by(zone)
    keep = None if zone.may_call else zone.keep.value
    return {
        "name": name,
        "way": None if way is None else way.value,
        "way_text": (
            ask.attribute(_ZONE_REQUEST, "way", NOT_CHOSEN)
            if way is None
            else option_text(ask.texts, WAY, way.value)
        ),
        "may_call_alone": zone.may_call,
        "own_limit": own,
        "limit_unit": _limit_unit(way, degrees.symbol),
        "start_by": starts,
        "start_by_text": None if starts is None else option_text(ask.texts, START_BY, starts),
        "own_limit_w": own_w,
        "keep": keep,
        "keep_text": None if keep is None else option_text(ask.texts, KEEP, keep),
    }


_HOME_PROBLEMS: Final = frozenset({"options", *(group.value for group in Group)}) | {
    f"{item.group.value}.{item.name}" for item in FIELDS if item.name
}
"""What ``clean_options`` may name that is no zone's."""
_ZONE_NAMES: Final = frozenset(item.name for item in ZONE_FIELDS if item.name)


def _not_usable(ask: _Ask) -> dict[str, Any]:
    """The stored settings that could not be used: the home's by name, a zone's only where the zone
    may be told. Any other is counted: it has an id in it, and that can be any text."""
    problems = ask.runtime.settings_problems
    home = [problem for problem in problems if problem in _HOME_PROBLEMS]
    of_zones = [
        {"zone": found[0], "setting": found[1]}
        for problem in problems
        if problem not in _HOME_PROBLEMS and (found := _zone_problem(ask, problem)) is not None
    ]
    return {
        "not_usable": home,
        "not_usable_of_zones": of_zones,
        "not_usable_not_exposed": len(problems) - len(home) - len(of_zones),
    }


def _zone_problem(ask: _Ask, problem: str) -> tuple[str, str | None] | None:
    """The name of the zone a problem is of, and the setting (None: its whole record); None where
    the zone may not be told or VT does not have it."""
    found: dict[str, str | None] = {}
    for unique_id in ask.zones or ():
        where = f"{ZONES}.{unique_id}"
        setting = problem.removeprefix(f"{where}.")
        if problem == where:
            found[unique_id] = None
        elif setting != problem and setting in _ZONE_NAMES:
            found[unique_id] = setting
    if not found:
        return None
    unique_id = max(found, key=len)  # an id may end as another one's setting does
    zone = ask.zone(unique_id)
    return None if zone is None else (zone[0], found[unique_id])


TOOLS: Final[tuple[type[ReadTool], ...]] = (StatusTool, ZonesTool, HistoryTool, SettingsTool)
"""The tools, in the order they are offered."""
