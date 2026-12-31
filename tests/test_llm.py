"""The plugin's data for AI assistants (``llm.py``): the four tools Home Assistant's "Assist" set
gets, and so its MCP server.

Written from the plan, not from the code. The tools are taken from ``async_get_tools`` and asked as
Home Assistant asks them; what they answer is compared with what the dashboard's command and the
plugin's entities say at the same moment, with the same houses as ``tests/test_websocket_api.py``.

Negative tests: nothing exposed, another set or assistant, wrong arguments, no running plugin, a
builder that raises, a house that could not be judged, damaged stored options, zones renamed or
deleted in VT. Above all: a zone whose VT climate is not exposed is told in no answer, nothing old
or unjudged is told as current, and no call evaluates, writes or asks VT.
"""

from __future__ import annotations

import json
import logging
import math
import re
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import patch

import probatio
import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.components.homeassistant import exposed_entities
from homeassistant.const import EVENT_CALL_SERVICE
from homeassistant.core import Context, Event, HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers import llm
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util

from custom_components.vtherm_zone_boiler_demand import history as history_module
from custom_components.vtherm_zone_boiler_demand import llm as zbd_llm
from custom_components.vtherm_zone_boiler_demand import options as options_module
from custom_components.vtherm_zone_boiler_demand import runtime as runtime_module
from custom_components.vtherm_zone_boiler_demand import websocket_api
from custom_components.vtherm_zone_boiler_demand.const import DOMAIN
from custom_components.vtherm_zone_boiler_demand.core.history import (
    DecidedBy,
    History,
    HistoryPoint,
    ZoneMark,
    observe,
    to_data,
)
from custom_components.vtherm_zone_boiler_demand.core.params import HouseParams
from custom_components.vtherm_zone_boiler_demand.heat import HEAT_KEY
from custom_components.vtherm_zone_boiler_demand.issues import (
    HOUSE_KEYS,
    ZONE_COLD,
    ZONE_NEVER,
    ZONE_NO_PERCENT,
    ZONE_ROGUE,
    ZONE_UNREADABLE,
    IssueKey,
)
from custom_components.vtherm_zone_boiler_demand.runtime import ZbdRuntime
from custom_components.vtherm_zone_boiler_demand.zones import LINKS_KEY, ZonesUnreadable
from tests.test_runtime import Home, set_up_entry
from tests.test_websocket_api import (
    HOUSES,
    NO_FIGURES,
    POWER_W,
    H,
    Z,
    build,
    unreadable_repair,
)
from tests.vt_fakes import (
    ACTIVATE_KEY,
    DEACTIVATE_KEY,
    VT_DOMAIN,
    reset_vtherm_api_class,
)

ROOT = Path(__file__).resolve().parents[1] / "custom_components" / DOMAIN
NAMES = tuple(f"{DOMAIN}__{short}" for short in ("status", "zones", "history", "settings"))
ASSISTANT = "conversation"
PUMP = "input_boolean.test_secret_pump"
ROLES = HOUSES["heat-roles"]
"""Eleven zones, most roles there are, a house repair and a zone's."""
TOGETHER = HOUSES["heat-together"]
"""The living room by temperature and two others by power, together in a call."""

STATUS_KEYS = {
    "plugin_version",
    "temperature_unit",
    "evaluated_at",
    "answer",
    "answer_text",
    "reason",
    "reason_text",
    "control",
    "control_text",
    "answer_age_s",
    "vt_thresholds",
    "vt_thresholds_text",
    "vt_boiler_before",
    "vt_boiler_before_text",
    "vt_asked_ago_s",
    "vt_activation_delay_s",
    "boiler_command",
    "boiler_command_text",
    "boiler_off_min",
    "power",
    "temperature",
    "call_has_run",
    "zones_in_call",
    "zones_in_call_not_exposed",
    "zones_counted",
    "zones_not_exposed",
    "zones_asking",
    "zones_asking_not_exposed",
    "zones_not_readable",
    "zones_outside",
    "heat_unavailable",
    "vt_rule",
    "repairs",
    "repairs_not_exposed",
    "notes",
}
NOT_JUDGED = (
    "call_has_run",
    "zones_in_call",
    "zones_in_call_not_exposed",
    "zones_asking",
    "zones_asking_not_exposed",
)
"""None whenever the house was not judged."""
NOT_CURRENT = (
    *NOT_JUDGED,
    "zones_counted",
    "zones_not_exposed",
    "zones_not_readable",
    "zones_outside",
)
"""None while nothing is current."""
NO_SUMS = {"power": {"asked_w": None, "starts_at_w": None}, "temperature": {"share_of_start": None}}
"""The two sums while nothing is current, as the history tells them."""
NO_SUMS_NOW = NO_SUMS | {
    "power": {"asked_w": None, "starts_at_w": None, "hysteresis_w": None, "end_w": None}
}
"""…and as the tools of the present do."""
ZONE_KEYS = {
    "name",
    "entity_id",
    "request",
    "request_text",
    "role",
    "role_text",
    "blocked",
    "blocked_text",
    "problem",
    "problem_text",
    "way",
    "way_text",
    "may_call_alone",
    "open",
    "demand_pct",
    "temperature",
    "setpoint",
    "shortfall",
    "in_call",
    "in_call_text",
    "holds_call",
    "share_of_start",
    "own_limit",
    "to_end",
    "limit_unit",
    "asked_w",
    "power_w",
    "own_limit_w",
    "end_w",
    "counts_as_pct",
    "full_demand_share_pct",
    "keeps_asking",
    "never",
    "never_text",
}
ENTRY_KEYS = {
    "time",
    "plugin_answer",
    "decided_by",
    "power",
    "temperature",
    "zones_asking",
    "zones_asking_not_exposed",
    "zones_not_known",
    "zones_not_known_not_exposed",
}
SETTINGS_KEYS = {
    "plugin_version",
    "temperature_unit",
    "home",
    "zones",
    "zones_not_exposed",
    "not_usable",
    "not_usable_of_zones",
    "not_usable_not_exposed",
    "notes",
}
SETTING_KEYS = {"key", "name", "value", "value_text", "unit", "default", "differs", "in_use"}
ZONE_SETTING_KEYS = {
    "name",
    "way",
    "way_text",
    "may_call_alone",
    "own_limit",
    "limit_unit",
    "start_by",
    "start_by_text",
    "own_limit_w",
    "keep",
    "keep_text",
}
RULE_KEYS = {
    "state",
    "state_text",
    "since",
    "only_vt_heat_min",
    "only_vt_heat_times",
    "only_plugin_heat_min",
    "only_plugin_heat_times",
    "counted_since",
}
HOME_PAGE = {
    "temperature": ["limit_k", "end_k", "lasts_min"],
    "power": ["hysteresis_w"],
    "held_off": ["held_off_entity"],
    "common": ["overrun_by", "overrun_min", "pump_entity"],
}
"""The page "Home": its sections and their fields, in the page's order."""
BY_TEMPERATURE = {"limit_k", "end_k", "lasts_min"}
"""The home's settings that only zones by temperature use."""
BY_POWER = {"hysteresis_w"}
"""…and that only zones by power use."""


@dataclass(frozen=True)
class Powered(Z):
    """A thermostat whose device power VT gives as said; None: the field is not there."""

    power: Any = POWER_W
    power_unit: str = "W"

    def data(self) -> dict[str, Any]:
        data = super().data()
        data["power_unit"] = self.power_unit
        if self.power is None:
            del data["device_power"]
        else:
            data["device_power"] = self.power
        return data


@pytest.fixture(autouse=True)
def _fresh_vt_api_class() -> Any:
    reset_vtherm_api_class()
    yield
    reset_vtherm_api_class()


@pytest.fixture
async def home(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> Any:
    """The runtime tests' house, with Home Assistant's exposure set up and nothing exposed by
    itself."""
    freezer.move_to("2026-12-18 12:00:00+00:00")
    assert await async_setup_component(hass, "homeassistant", {})
    hass.data[exposed_entities.DATA_EXPOSED_ENTITIES].async_set_expose_new_entities(
        ASSISTANT, False
    )
    house = Home(hass, freezer)
    yield house
    await house.stop()


# --- helpers --------------------------------------------------------------------------------


async def stand(home: Home, house: H) -> ZbdRuntime:
    """``build`` of the shared houses: each zone has the way its house says, or none."""
    home.way = None
    return await build(home, house)


def context(assistant: str = ASSISTANT) -> llm.LLMContext:
    return llm.LLMContext(
        platform="mcp_server",
        context=Context(),
        language="*",
        assistant=assistant,
        device_id=None,
    )


def expose(hass: HomeAssistant, entity_id: str, value: bool = True) -> None:
    exposed_entities.async_expose_entity(hass, ASSISTANT, entity_id, value)


def own_entity(hass: HomeAssistant, platform: str, key: str) -> str:
    entry_id = hass.config_entries.async_entries(DOMAIN)[0].entry_id
    found = er.async_get(hass).async_get_entity_id(platform, DOMAIN, f"{entry_id}_{key}")
    assert found is not None, key
    return found


def climate_of(hass: HomeAssistant, uid: str) -> str:
    found = er.async_get(hass).async_get_entity_id("climate", VT_DOMAIN, uid)
    assert found is not None, uid
    return found


def expose_house(hass: HomeAssistant, *uids: str) -> None:
    """One entity of the plugin (the heat call) and the climates of the zones given."""
    expose(hass, own_entity(hass, "binary_sensor", "heat_call"))
    for uid in uids:
        expose(hass, climate_of(hass, uid))


def the_tools(hass: HomeAssistant) -> dict[str, llm.Tool]:
    found = zbd_llm.async_get_tools(hass, context(), llm.LLM_API_ASSIST)
    assert found is not None
    return {tool.name: tool for tool in found.tools}


async def raw_call(
    hass: HomeAssistant, tool: llm.Tool, args: Any = None, assistant: str = ASSISTANT
) -> llm.ToolResult:
    given = llm.ToolInput(tool_name=tool.name, tool_args={} if args is None else args)
    result = await tool.async_call(hass, given, context(assistant))
    assert isinstance(result, llm.ToolResult)
    json.dumps(result.data, allow_nan=False)  # what the MCP server sends
    return result


async def call(hass: HomeAssistant, short: str, args: Any = None) -> dict[str, Any]:
    """The data of a tool's answer, which must not be an error."""
    result = await raw_call(hass, the_tools(hass)[f"{DOMAIN}__{short}"], args)
    assert result.error is False, result.data
    data: dict[str, Any] = dict(result.data)
    return data


async def every_answer(hass: HomeAssistant) -> dict[str, dict[str, Any]]:
    return {short: await call(hass, short) for short in ("status", "zones", "history", "settings")}


def strings(value: Any) -> Any:
    """Every text in an answer, keys and values."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield str(key)
            yield from strings(item)
    elif isinstance(value, list | tuple):
        for item in value:
            yield from strings(item)


def assert_unnamed(value: Any, *forbidden: str) -> None:
    for text in strings(value):
        for word in forbidden:
            assert word.casefold() not in text.casefold(), (word, text)


def translations(language: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((ROOT / "translations" / f"{language}.json").read_text())
    return data


def rows_of(answer: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Each zone's row of the zones or settings tool by its name, each there once."""
    found = {row["name"]: row for row in answer["zones"]}
    assert len(found) == len(answer["zones"])
    return found


def settings_of(answer: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Every setting of the home by its key, each there once."""
    rows = [row for section in answer["home"] for row in section["settings"]]
    found = {row["key"]: row for row in rows}
    assert len(found) == len(rows)
    return found


def not_in_use(answer: dict[str, Any]) -> set[str]:
    rows = settings_of(answer)
    assert all(row["in_use"] in (True, False) for row in rows.values())
    return {key for key, row in rows.items() if row["in_use"] is False}


def text_of(language: str, *path: str) -> str:
    found: Any = translations(language)
    for part in path:
        found = found[part]
    assert isinstance(found, str)
    return found


def attribute_text(language: str, name: str, code: str) -> str:
    """The text of a code of a zone's request sensor."""
    path = ("entity", "sensor", "zone_request", "state_attributes", name, "state", code)
    return text_of(language, *path)


def choice_text(language: str, selector: str, code: str) -> str:
    return text_of(language, "selector", selector, "options", code)


def moment(text: str) -> datetime:
    """A time of an answer: ISO 8601 in Home Assistant's time zone, whole seconds."""
    at = datetime.fromisoformat(text)
    assert at.utcoffset() == dt_util.as_local(at).utcoffset()
    assert at.microsecond == 0
    return at


# --- the set of tools -----------------------------------------------------------------------


async def test_the_four_tools_in_order_read_only_with_their_schemas(home: Home) -> None:
    await stand(home, TOGETHER)
    expose_house(home.hass)
    found = zbd_llm.async_get_tools(home.hass, context(), llm.LLM_API_ASSIST)
    assert found is not None
    assert found.prompt is not None
    assert "only read" in found.prompt
    assert [tool.name for tool in found.tools] == list(NAMES)
    for tool in found.tools:
        assert tool.integration == DOMAIN
        assert tool.title
        assert tool.description is not None
        assert len(tool.description) > 80
        assert tool.annotations == llm.ToolAnnotations(
            read_only=True, destructive=False, idempotent=True, open_world=False
        )
        schema = probatio.to_openapi(tool.parameters, custom_serializer=llm.selector_serializer)
        json.dumps(schema)
        properties = schema.get("properties", {})
        expected = {"hours", "limit"} if tool.name.endswith("__history") else set()
        assert set(properties) == expected
        assert not schema.get("required")


async def test_no_description_is_longer_than_a_model_provider_takes(home: Home) -> None:
    """A provider may refuse the whole request over 1024 characters in one description."""
    await stand(home, TOGETHER)
    expose_house(home.hass)
    for name, tool in the_tools(home.hass).items():
        assert tool.description is not None
        assert len(tool.description) <= 1000, (name, len(tool.description))
        schema = probatio.to_openapi(tool.parameters, custom_serializer=llm.selector_serializer)
        for key, parameter in schema.get("properties", {}).items():
            assert len(parameter["description"]) <= 1000, (name, key)


async def test_the_words_given_to_the_assistant_are_the_rules(home: Home) -> None:
    """The prompt and the descriptions speak of the two sums, never added, and name the keys an
    assistant would misread; nothing of points, votes or switches is left in them, nor of a limit
    in per cent."""
    await stand(home, TOGETHER)
    expose_house(home.hass)
    found = zbd_llm.async_get_tools(home.hass, context(), llm.LLM_API_ASSIST)
    assert found is not None
    words = {tool.name.rpartition("__")[2]: str(tool.description) for tool in found.tools}
    assert "never added" in found.prompt
    # what one description has no room for stands in the prompt
    said = " ".join((found.prompt, *words.values()))
    for key in (
        "asked_w",
        "starts_at_w",
        "share_of_start",
        "own_limit_w",
        "end_w",
        "hysteresis_w",
        "start_by",
        "call_has_run",
        "zones_in_call",
        "vt_activation_delay_s",
        "own_limit",
        "no_power",
        "to_end",
        "holds_call",
        "held_open",
        "resting",
        "all_silent",
        "evaluation_failed",
        "limit_unit",
        "_not_exposed",
    ):
        assert key in said, key
    assert "chosen" in said
    assert "watt" in said.casefold()
    notes = {short: answer["notes"] for short, answer in (await every_answer(home.hass)).items()}
    assert all(isinstance(note, str) and note for note in notes.values())
    assert "never added" in notes["status"]
    assert "held_off" in notes["status"]
    assert "held_off_entity" in notes["settings"]
    for key in ("asked_w", "share_of_start", "hysteresis_w", "end_w"):
        assert key in notes["status"], key
        assert key in notes["zones"], key
    assert "zones_asking" in notes["status"]
    for text in (found.prompt, *words.values(), *notes.values()):
        assert not re.search(r"\bpoints?\b|\bper cent\b|\bstarts_at\b", text.casefold()), text
        for gone in (
            "votes",
            "switch)",
            "double vote",
            "power criterion",
            "power_threshold_w",
            "small_zones",
            "fill_pct",
            "part_pct",
            "limit_pct",
            "end_pct",
            "own_pct",
            "to_end_w",
        ):
            assert gone not in text.casefold(), (gone, text)


async def test_home_assistants_own_gathering_finds_the_tools(home: Home) -> None:
    await stand(home, TOGETHER)
    expose_house(home.hass)
    assert await async_setup_component(home.hass, "llm", {})
    api = await llm.async_get_api(home.hass, llm.LLM_API_ASSIST, context())
    assert [tool.name for tool in api.tools if tool.name.startswith(DOMAIN)] == list(NAMES)
    assert "only read" in api.api_prompt


@pytest.mark.parametrize(
    ("platform", "key"),
    [("binary_sensor", "heat_call"), ("sensor", "zone_request_entry-living")],
)
async def test_any_one_exposed_entity_of_the_plugin_is_enough(
    home: Home, platform: str, key: str
) -> None:
    await stand(home, TOGETHER)
    expose(home.hass, own_entity(home.hass, platform, key))
    assert list(the_tools(home.hass)) == list(NAMES)


@pytest.mark.parametrize("case", ["nothing", "climate_only", "own_disabled"])
async def test_no_tools_without_an_enabled_exposed_entity_of_the_plugin(
    home: Home, case: str
) -> None:
    await stand(home, TOGETHER)
    if case == "climate_only":
        expose(home.hass, climate_of(home.hass, "entry-living"))
    elif case == "own_disabled":
        entity_id = own_entity(home.hass, "binary_sensor", "heat_call")
        expose(home.hass, entity_id)
        er.async_get(home.hass).async_update_entity(
            entity_id, disabled_by=er.RegistryEntryDisabler.USER
        )
    assert zbd_llm.async_get_tools(home.hass, context(), llm.LLM_API_ASSIST) is None


@pytest.mark.parametrize(
    ("api_id", "assistant"),
    [
        (llm.LLM_API_HOME_ASSISTANT, ASSISTANT),
        ("another_set", ASSISTANT),
        ("", ASSISTANT),
        (llm.LLM_API_ASSIST, "cloud.alexa"),
        (llm.LLM_API_ASSIST, ""),
    ],
)
async def test_no_tools_for_another_set_or_another_assistant(
    home: Home, api_id: str, assistant: str
) -> None:
    await stand(home, TOGETHER)
    expose_house(home.hass)
    assert zbd_llm.async_get_tools(home.hass, context(assistant), api_id) is None


async def test_no_tools_and_no_error_while_exposure_is_not_set_up(home: Home) -> None:
    await stand(home, TOGETHER)
    expose_house(home.hass)
    home.hass.data.pop(exposed_entities.DATA_EXPOSED_ENTITIES)
    assert zbd_llm.async_get_tools(home.hass, context(), llm.LLM_API_ASSIST) is None


async def test_no_tools_without_the_plugins_entry(hass: HomeAssistant) -> None:
    assert await async_setup_component(hass, "homeassistant", {})
    assert zbd_llm.async_get_tools(hass, context(), llm.LLM_API_ASSIST) is None


# --- status ---------------------------------------------------------------------------------


async def test_status_says_what_the_command_and_the_entities_say(home: Home) -> None:
    runtime = await stand(home, ROLES)
    hass = home.hass
    expose_house(hass, *(zone.uid for zone in ROLES.zones))
    data = await call(hass, "status")
    board = websocket_api.dashboard_view(hass, runtime)
    heat = hass.states.get(own_entity(hass, "binary_sensor", "heat_call"))
    assert heat is not None
    en = translations("en")["entity"]
    texts = en["binary_sensor"]["heat_call"]["state_attributes"]

    assert set(data) == STATUS_KEYS
    manifest = json.loads((ROOT / "manifest.json").read_text())
    assert data["plugin_version"] == manifest["version"]
    assert data["temperature_unit"] == "°C"
    for key, attribute in (
        ("answer", "answer"),
        ("reason", "reason"),
        ("control", "control"),
        ("vt_thresholds", "vt_thresholds"),
        ("vt_boiler_before", "vt_boiler"),
    ):
        assert data[key] == heat.attributes[attribute], key
        expected = None if data[key] is None else texts[attribute]["state"][data[key]]
        assert data[f"{key}_text"] == expected, key
    share = data["temperature"]["share_of_start"]
    assert share == board["house"]["shortage_fill"]
    assert share > 1  # heat by one zone alone: not cut at the start
    assert set(data["power"]) == {"asked_w", "starts_at_w", "hysteresis_w", "end_w"}
    assert data["power"]["hysteresis_w"] == board["house"]["hysteresis_w"] == 50
    assert data["power"]["end_w"] is board["house"]["end_w"] is None  # 90 W, under the threshold
    assert data["power"]["asked_w"] == board["house"]["asked_w"] == heat.attributes["asked_w"]
    assert isinstance(data["power"]["asked_w"], int)
    assert data["power"]["starts_at_w"] == board["house"]["threshold_w"] == float(ROLES.threshold)
    assert data["power"]["starts_at_w"] == heat.attributes["vt_power_threshold"]
    assert data["call_has_run"] is board["house"]["ran"] is False
    in_call = [row["title"] for row in board["zones"] if row["holds"]]
    assert in_call
    assert data["zones_in_call"] == in_call
    assert data["zones_in_call_not_exposed"] == 0
    assert data["zones_asking"] == sum(row["state"] == "asks" for row in board["zones"])
    assert data["zones_asking"] > 1
    assert data["zones_asking_not_exposed"] == 0
    assert data["zones_not_readable"] == 2  # the porch is unreadable, the study unsure
    assert moment(data["evaluated_at"]).timestamp() == int(runtime.snapshot.at)
    assert data["zones_counted"] == len(board["zones"]) == len(ROLES.zones)
    assert data["zones_not_exposed"] == 0
    assert data["zones_outside"] == 1
    assert data["repairs_not_exposed"] == 0
    issues = translations("en")["issues"]
    repairs = {row["key"]: row for row in data["repairs"]}
    assert set(repairs) == {"way_missing", "zone_stale"}
    assert repairs["way_missing"] == {
        "key": "way_missing",
        "text": issues["way_missing"]["title"],
        "zone": None,
    }
    assert repairs["zone_stale"]["zone"] == "Study"
    assert repairs["zone_stale"]["text"] == issues["zone_stale"]["title"].format(zone="Study")

    unavailable = hass.states.get(own_entity(hass, "binary_sensor", "heat_unavailable"))
    assert unavailable is not None
    kept = data["heat_unavailable"]
    assert set(kept) == {"state", "reason", "reason_text", "pump", "pump_text"}
    assert kept["state"] is {"on": True, "off": False}.get(unavailable.state)
    assert kept["reason"] == unavailable.attributes["reason"]
    assert kept["pump"] == unavailable.attributes["pump"]

    rule = data["vt_rule"]
    agreement = hass.states.get(own_entity(hass, "sensor", "vt_agreement"))
    assert agreement is not None
    assert rule["state"] == agreement.state
    assert rule["state_text"] == en["sensor"]["vt_agreement"]["state"][agreement.state]
    assert set(rule) == RULE_KEYS
    for short, key in (
        ("only_vt_heat", "needless_call_time"),
        ("only_plugin_heat", "zone_waiting_time"),
    ):
        sensor = hass.states.get(own_entity(hass, "sensor", key))
        assert sensor is not None
        assert rule[f"{short}_min"] == int(sensor.state)
        assert rule[f"{short}_times"] == sensor.attributes["spells"]
    since = datetime.fromisoformat(agreement.attributes["since"])
    assert abs(moment(rule["since"]) - since) < timedelta(seconds=1)
    moment(rule["counted_since"])


@pytest.mark.parametrize(
    ("name", "ran", "in_call"),
    [
        ("idle-below-limit", False, set()),
        ("heat-alone", False, {"Attic"}),
        ("heat-lasting", True, {"Living room", "Bedroom"}),
    ],
    ids=["idle", "call_before_the_boiler_ran", "call_after"],
)
@pytest.mark.parametrize("shown", [True, False], ids=["exposed", "hidden"])
async def test_the_measure_is_told_as_the_heat_call_shows_it(
    home: Home, name: str, ran: bool, in_call: set[str], shown: bool
) -> None:
    house = HOUSES[name]
    runtime = await stand(home, house)
    expose_house(home.hass, *((zone.uid for zone in house.zones) if shown else ()))
    status = await call(home.hass, "status")
    heat = home.hass.states.get(own_entity(home.hass, "binary_sensor", "heat_call"))
    assert heat is not None
    board = websocket_api.dashboard_view(home.hass, runtime)
    share = status["temperature"]["share_of_start"]
    asked, starts_at = status["power"]["asked_w"], status["power"]["starts_at_w"]
    assert share == board["house"]["shortage_fill"]
    assert asked == heat.attributes["asked_w"] == board["house"]["asked_w"]
    assert starts_at == board["house"]["threshold_w"]
    if not ran:  # nothing lasts on yet: heat only where one of the sums is really there
        reached = (share or 0) >= 1 or (asked or 0) >= starts_at
        assert reached is (status["answer"] == "heat")
    assert status["call_has_run"] is ran
    if shown:
        assert set(status["zones_in_call"]) == in_call
        assert status["zones_in_call_not_exposed"] == 0
    else:
        assert status["zones_in_call"] == []
        assert status["zones_in_call_not_exposed"] == len(in_call)
        assert_unnamed(status, *(zone.title for zone in house.zones))


async def test_status_and_zones_speak_home_assistants_language(home: Home) -> None:
    house = ROLES
    await stand(home, house)
    hass = home.hass
    expose_house(hass, *(zone.uid for zone in house.zones))
    await hass.config.async_update(language="pl")
    await hass.async_block_till_done()
    pl = translations("pl")
    status = await call(hass, "status")
    heat = pl["entity"]["binary_sensor"]["heat_call"]["state_attributes"]
    assert status["answer"] == "heat"  # the code stays
    assert status["answer_text"] == heat["answer"]["state"]["heat"]
    assert status["control_text"] == heat["control"]["state"]["active"]
    repairs = {row["key"]: row["text"] for row in status["repairs"]}
    assert repairs["zone_stale"] == pl["issues"]["zone_stale"]["title"].format(zone="Study")
    request = pl["entity"]["sensor"]["zone_request"]["state"]
    zones = await call(hass, "zones")
    assert any(zone["request"] is not None for zone in zones["zones"])
    for zone in zones["zones"]:
        code = zone["request"]
        assert zone["request_text"] == (None if code is None else request[code])


async def test_the_ways_and_the_settings_speak_home_assistants_language(home: Home) -> None:
    await stand(home, ROLES)
    hass = home.hass
    expose_house(hass, *(zone.uid for zone in ROLES.zones))
    await hass.config.async_update(language="pl")
    await hass.async_block_till_done()
    zones = rows_of(await call(hass, "zones"))
    assert zones["Attic"]["way_text"] == attribute_text("pl", "way", "temperature")
    assert zones["Bedroom"]["way_text"] == attribute_text("pl", "way", "percent")
    assert zones["Loft"]["way_text"] == attribute_text("pl", "way", "not_chosen")
    assert zones["Attic"]["in_call_text"] == attribute_text("pl", "member", "caller")
    assert zones["Bedroom"]["in_call_text"] == attribute_text("pl", "member", "joined")
    assert zones["Pantry"]["in_call_text"] is None
    settings = await call(hass, "settings")
    for section in settings["home"]:
        path = ("options", "step", "home", "sections", section["section"], "name")
        assert section["name"] == text_of("pl", *path)
    overrun = settings_of(settings)["overrun_by"]
    assert overrun["value_text"] == choice_text("pl", "overrun_by", "minutes")
    set_for = rows_of(settings)
    assert set_for["Attic"]["way_text"] == choice_text("pl", "way", "temperature")
    assert set_for["Loft"]["way_text"] == attribute_text("pl", "way", "not_chosen")


# --- zones ----------------------------------------------------------------------------------


@pytest.mark.parametrize("name", ["heat-roles", "heat-fahrenheit", "idle-not-open", "idle-resting"])
async def test_zones_say_what_the_dashboard_and_the_zone_sensors_say(home: Home, name: str) -> None:
    house = HOUSES[name]
    runtime = await stand(home, house)
    hass = home.hass
    expose_house(hass, *(zone.uid for zone in house.zones))
    data = await call(hass, "zones")
    board = websocket_api.dashboard_view(hass, runtime)
    assert set(data) == {
        "temperature_unit",
        "evaluated_at",
        "current",
        "reason",
        "reason_text",
        "power",
        "temperature",
        "zones",
        "zones_not_exposed",
        "notes",
    }
    assert data["current"] is True
    assert data["power"] == {
        "asked_w": board["house"]["asked_w"],
        "starts_at_w": board["house"]["threshold_w"],
        "hysteresis_w": board["house"]["hysteresis_w"],
        "end_w": board["house"]["end_w"],
    }
    assert data["temperature"] == {"share_of_start": board["house"]["shortage_fill"]}
    assert data["temperature_unit"] == house.unit
    assert data["reason"] == board["reason"]
    assert data["zones_not_exposed"] == 0
    assert [zone["name"] for zone in data["zones"]] == [zone["title"] for zone in board["zones"]]
    for row, shown in zip(data["zones"], board["zones"], strict=True):
        assert set(row) == ZONE_KEYS
        assert row["entity_id"] == climate_of(hass, shown["id"])
        assert row["request"] == shown["state"]
        assert row["demand_pct"] == shown["demand"]
        assert row["may_call_alone"] == shown["may_call"]
        assert row["in_call"] == shown["member"]
        assert row["holds_call"] == shown["holds"]
        for key in ("way", "role", "blocked", "problem", "temperature", "setpoint"):
            assert row[key] == shown[key], (shown["id"], key)
        # no shortage beside a temperature that is not told
        assert row["shortfall"] == (None if shown["temperature"] is None else shown["shortfall"])
        assert row["to_end"] == shown["to_end"], shown["id"]
        assert row["own_limit"] == (None if shown["way"] is None else shown["own_limit"])
        assert row["share_of_start"] == shown["fill"], shown["id"]
        for key in ("asked_w", "power_w", "own_limit_w", "end_w"):
            assert row[key] == shown[key], (shown["id"], key)
        assert row["way_text"] == attribute_text("en", "way", shown["way"] or "not_chosen")
        units = {None: None, "percent": None, "temperature": house.unit}
        assert row["limit_unit"] == units[shown["way"]], shown["id"]
        assert row["power_w"] == POWER_W
        # the weight is of the way by temperature: a zone by power counts by its watts
        assert row["counts_as_pct"] == (None if shown["way"] == "percent" else 100), shown["id"]
        sensor = hass.states.get(own_entity(hass, "sensor", f"zone_request_{shown['id']}"))
        assert sensor is not None
        assert row["full_demand_share_pct"] == sensor.attributes["asking_share"]
        assert row["keeps_asking"] == sensor.attributes["rogue"]
        assert row["never"] == sensor.attributes["never"]


@pytest.mark.parametrize("unit", ["°C", "°F"])
async def test_each_zone_speaks_in_its_own_way(home: Home, unit: str) -> None:
    """By temperature in the degrees of a difference (no offset), by power in watts; the own
    limit by power is VT's power threshold or the watts written, none where the zone never calls
    alone by itself; where the end is, only in the call, and by power only of watts written."""
    house = H(
        zones=(
            Powered("entry-living", "Living room", lack=0.8, demand=0.02),
            Powered("entry-bedroom", "Bedroom", lack=0.0, demand=0.4, way="percent", own=300.0),
            Powered("entry-attic", "Attic", lack=0.2, own=0.5),
            Powered("entry-office", "Office", lack=0.0, demand=0.0, way="percent", power=500.0),
            Powered("entry-hall", "Hall", lack=0.0, demand=0.0, way="percent", power=2000.0),
            Powered("entry-kitchen", "Kitchen", lack=-0.4, may_call=False),
        ),
        threshold="600",
        unit=unit,
    )
    await stand(home, house)
    expose_house(home.hass, *(zone.uid for zone in house.zones))
    data = await call(home.hass, "zones")
    rows = rows_of(data)
    per_k = 1.8 if unit == "°F" else 1.0
    assert data["temperature_unit"] == unit

    living, bedroom = rows["Living room"], rows["Bedroom"]
    assert (living["way"], living["limit_unit"]) == ("temperature", unit)
    assert living["own_limit"] == pytest.approx(0.1 * per_k)
    assert living["shortfall"] == pytest.approx(0.8 * per_k)
    assert living["to_end"] == pytest.approx(0.9 * per_k)
    assert living["in_call"] == "caller"
    assert living["may_call_alone"] is True
    assert (bedroom["way"], bedroom["limit_unit"]) == ("percent", None)
    assert (bedroom["own_limit"], bedroom["to_end"], bedroom["share_of_start"]) == (None,) * 3
    assert (bedroom["asked_w"], bedroom["own_limit_w"], bedroom["end_w"]) == (400, 300, 250)
    assert bedroom["demand_pct"] == 40
    assert (living["own_limit_w"], living["end_w"], living["asked_w"]) == (None,) * 3
    assert rows["Attic"]["own_limit"] == pytest.approx(0.5 * per_k)
    assert rows["Office"]["own_limit_w"] is None  # 500 W never reach 600 W: never alone
    assert rows["Hall"]["own_limit_w"] == 600
    assert rows["Office"]["end_w"] is None
    assert rows["Office"]["in_call"] is None
    assert rows["Office"]["in_call_text"] is None
    assert rows["Kitchen"]["may_call_alone"] is False
    assert rows["Kitchen"]["to_end"] is None
    # 400 W never reached the threshold of 600 W, so together the zones by power hold nothing
    assert data["power"] == {"asked_w": 400, "starts_at_w": 600, "hysteresis_w": 50, "end_w": None}


@pytest.mark.parametrize(
    ("power", "unit"),
    [
        (None, "W"),
        (1, "W"),
        (1, "kW"),
        (19.9, "W"),
        ("much", "W"),
        (math.nan, "W"),
        (-500, "W"),
        (12_000, "kW"),
    ],
    ids=["none", "one_watt", "one_kilowatt", "under_20", "text", "nan", "negative", "over_10_MW"],
)
async def test_a_zone_without_a_usable_power_has_none_and_weighs_as_a_middle_one(
    home: Home, power: Any, unit: str
) -> None:
    house = H(
        zones=(
            Powered("entry-living", "Living room", power=power, power_unit=unit),
            Powered("entry-bedroom", "Bedroom"),
            Powered("entry-attic", "Attic"),
        ),
        horizon_s=300,
    )
    await stand(home, house)
    expose_house(home.hass, *(zone.uid for zone in house.zones))
    rows = rows_of(await call(home.hass, "zones"))
    assert rows["Living room"]["power_w"] is None
    assert rows["Living room"]["counts_as_pct"] == 100
    assert rows["Bedroom"]["power_w"] == POWER_W


@pytest.mark.parametrize(
    ("power", "threshold"),
    [(None, "150"), (1.0, "150"), (1000.0, "0"), (1000.0, "unavailable")],
    ids=["no_power", "vts_default_power", "threshold_off", "threshold_not_readable"],
)
async def test_a_zone_by_power_that_cannot_be_worked_out_says_so_and_calls_no_heat(
    home: Home, power: float | None, threshold: str
) -> None:
    house = H(
        zones=(Powered("entry-living", "Living room", demand=0.97, way="percent", power=power),),
        threshold=threshold,
    )
    await stand(home, house)
    expose_house(home.hass, "entry-living")
    (row,) = (await call(home.hass, "zones"))["zones"]
    assert row["request"] == "asks"
    assert (row["role"], row["role_text"]) == (
        "no_power",
        attribute_text("en", "role", "no_power"),
    )
    assert (row["own_limit_w"], row["end_w"], row["in_call"]) == (None, None, None)
    assert row["share_of_start"] is None
    status = await call(home.hass, "status")
    assert status["answer"] != "heat"
    assert status["temperature"] == {"share_of_start": None}
    assert status["power"]["starts_at_w"] == (150 if threshold == "150" else None)
    if threshold == "150":  # no power to make watts of: it asks for none
        assert (status["power"]["asked_w"], row["asked_w"]) == (None, None)


@pytest.mark.parametrize(
    ("powers", "shares"),
    [((500.0, 1000.0, 2000.0), (50, 100, 200)), ((20.0, 1000.0, 1000.0), (50, 100, 100))],
)
async def test_a_zones_power_and_weight(
    home: Home, powers: tuple[float, ...], shares: tuple[int, ...]
) -> None:
    uids = ("entry-living", "entry-bedroom", "entry-attic")
    house = H(
        zones=tuple(
            Powered(uid, uid, power=power) for uid, power in zip(uids, powers, strict=True)
        ),
        horizon_s=300,
    )
    await stand(home, house)
    expose_house(home.hass, *uids)
    rows = rows_of(await call(home.hass, "zones"))
    assert [rows[uid]["power_w"] for uid in uids] == list(powers)
    assert [rows[uid]["counts_as_pct"] for uid in uids] == list(shares)


async def test_a_lost_request_stands_for_under_two_minutes_and_is_then_not_told(
    home: Home,
) -> None:
    house = H(
        zones=(
            Z("entry-living", "Living room", demand=0.97, way="percent"),
            Z("entry-bedroom", "Bedroom"),  # warm: the house stays judged without the request
        )
    )
    runtime = await stand(home, house)
    expose_house(home.hass, "entry-living")
    home.fakes["entry-living"].on_percent = None
    runtime.async_evaluate()
    await home.advance(119)
    runtime.async_evaluate()
    row = rows_of(await call(home.hass, "zones"))["Living room"]
    assert row["asked_w"] > 0
    assert row["holds_call"] is True
    await home.advance(1)
    runtime.async_evaluate()
    row = rows_of(await call(home.hass, "zones"))["Living room"]
    assert row["demand_pct"] is None
    assert row["request"] is None
    assert row["asked_w"] in (None, 0)
    assert row["end_w"] is None
    assert row["holds_call"] is False
    status = await call(home.hass, "status")
    assert status["zones_in_call"] == []
    assert status["zones_asking"] == 0


async def test_a_silent_zone_is_told_as_unsure_in_both_ways(home: Home) -> None:
    house = H(
        zones=(
            Z("entry-living", "Living room", lack=1.2, demand=0.97, problem="stale"),
            Z("entry-bedroom", "Bedroom", lack=1.2, demand=0.97, way="percent", problem="stale"),
        )
    )
    await stand(home, house)
    expose_house(home.hass, "entry-living", "entry-bedroom")
    for row in (await call(home.hass, "zones"))["zones"]:
        assert (row["role"], row["role_text"]) == (
            "unsure",
            attribute_text("en", "role", "unsure"),
        )
        assert row["request"] is None
        assert row["temperature"] is None
        assert row["shortfall"] is None
        assert row["share_of_start"] in (None, 0)
        # its own request is told, counting or not; only a zone by power has one
        assert (row["asked_w"] is None) is (row["way"] != "percent")
        assert (row["to_end"], row["end_w"]) == (None, None)
        assert row["in_call"] is None
        assert row["holds_call"] is False
    status = await call(home.hass, "status")  # all silent: judged, nothing fills the measure
    assert status["zones_not_readable"] == 2
    assert status["reason"] == "all_silent"
    assert status["temperature"]["share_of_start"] in (None, 0)
    assert status["power"]["asked_w"] is None  # nothing is known of any zone by power
    assert status["reason_text"]
    assert status["call_has_run"] is False
    assert status["zones_in_call"] == []
    assert status["answer"] != "heat"


@pytest.mark.parametrize(
    ("way", "wrong"),
    [
        ("temperature", {"current_temperature": math.nan}),
        ("temperature", {"current_temperature": math.inf, "target_temperature": -math.inf}),
        ("temperature", {"target_temperature": "warm"}),
        ("percent", {"on_percent": math.nan}),
        ("percent", {"on_percent": "much"}),
        ("percent", {"on_percent": -3.0}),
    ],
)
async def test_wrong_figures_of_a_zone_give_plain_json_and_no_false_heat(
    home: Home, way: str, wrong: dict[str, Any]
) -> None:
    house = H(
        zones=(Z("entry-living", "Living room", way=way, values=wrong),),
        horizon_s=600,
    )
    runtime = await stand(home, house)
    expose_house(home.hass, "entry-living")
    answers = await every_answer(home.hass)  # raw_call dumps each with allow_nan=False
    assert answers["status"]["answer"] == runtime.answer.value
    assert answers["status"]["answer"] != "heat"
    for zone in answers["zones"]["zones"]:
        assert zone["request"] != "asks"
        assert zone["share_of_start"] in (None, 0)
        assert zone["asked_w"] in (None, 0)
        if way == "percent":
            assert zone["demand_pct"] is None


# --- nothing stale is told as current -------------------------------------------------------


@pytest.mark.parametrize("case", ["failed", "failed_long", "too_old", "from_the_future"])
async def test_a_failed_or_old_evaluation_is_not_told_as_current(
    home: Home, freezer: FrozenDateTimeFactory, case: str
) -> None:
    name = {"failed": "heat-failed", "failed_long": "defer-failed"}.get(case)
    house = HOUSES[name] if name else TOGETHER
    await stand(home, house)
    await home.hass.async_block_till_done(wait_background_tasks=True)
    expose_house(home.hass, *(zone.uid for zone in house.zones))
    if case == "too_old":
        freezer.tick(timedelta(seconds=121))  # no timer fires: the snapshot only ages
    elif case == "from_the_future":
        freezer.tick(timedelta(seconds=-5))
    status = await call(home.hass, "status")
    assert status["reason"] == "evaluation_failed"
    assert status["reason_text"]
    for key in NOT_CURRENT:
        assert status[key] is None, key
    assert {key: status[key] for key in NO_SUMS} == NO_SUMS_NOW
    assert status["vt_rule"]["state"] == "not_compared"
    assert status["vt_rule"]["since"] is None
    zones = await call(home.hass, "zones")
    assert zones["current"] is False
    assert zones["reason"] == "evaluation_failed"
    assert zones["zones"] == []
    assert zones["zones_not_exposed"] is None
    assert {key: zones[key] for key in NO_SUMS} == NO_SUMS_NOW
    assert zones["notes"]
    assert_unnamed(zones, *(zone.title for zone in house.zones))
    if name:  # the plugin itself saw the failure, so the record says so too
        newest = (await call(home.hass, "history"))["entries"][0]
        assert newest["temperature"] == {"share_of_start": None}
        assert newest["power"]["asked_w"] is None


# --- a house that could not be judged, ages, who decided -------------------------------------


@pytest.mark.parametrize("case", ["blind", "defer", "no_zone_data"])
async def test_no_measure_is_told_for_a_house_not_judged(home: Home, case: str) -> None:
    name = {"blind": "defer-not-readable", "no_zone_data": "idle-no-zone-data"}
    house = HOUSES[name[case]] if case in name else TOGETHER
    runtime = await stand(home, house)
    await home.hass.async_block_till_done(wait_background_tasks=True)
    if case == "defer":  # settings the core cannot use: the evaluation ends in "defer"
        runtime.apply_settings(replace(runtime.settings, house=HouseParams(limit_k=math.nan)))
        await home.hass.async_block_till_done()
        assert runtime.snapshot is not None
        assert runtime.snapshot.decision.outcome.value == "defer"
    expose_house(home.hass, *(zone.uid for zone in house.zones))
    status = await call(home.hass, "status")
    assert status["reason"] != "evaluation_failed"
    for key in NOT_JUDGED:
        assert status[key] is None, key
    assert status["temperature"] == {"share_of_start": None}
    assert (status["power"]["asked_w"], status["power"]["end_w"]) == (None, None)
    assert status["zones_counted"] == len(house.zones)
    if case != "defer":  # both zones of these houses cannot be read
        assert status["zones_not_readable"] == 2
    for row in (await call(home.hass, "zones"))["zones"]:
        for key in (
            "share_of_start",
            "asked_w",
            "in_call",
            "in_call_text",
            "holds_call",
            "to_end",
            "end_w",
        ):
            assert row[key] is None, (row["name"], key)
    newest = (await call(home.hass, "history"))["entries"][0]
    assert newest["temperature"] == {"share_of_start": None}
    assert newest["power"]["asked_w"] is None


async def test_an_old_shortage_is_not_told_beside_no_temperature(home: Home) -> None:
    """A zone switched off keeps its last figures for the dashboard; here an old temperature and
    what was worked out from it are both left out."""
    house = H(zones=(Z("entry-living", "Living room", lack=1.2, mode="off", valve="closed"),))
    runtime = await stand(home, house)
    expose_house(home.hass, "entry-living")
    home.silent.add("entry-living")
    home.fakes["entry-living"].last_temperature_measure = dt_util.utcnow() - timedelta(hours=3)
    runtime.async_evaluate()
    (shown,) = websocket_api.dashboard_view(home.hass, runtime)["zones"]
    assert shown["temperature"] is None
    (row,) = (await call(home.hass, "zones"))["zones"]
    assert (row["temperature"], row["shortfall"]) == (None, None)


async def test_while_blind_the_last_request_is_not_told_as_current(home: Home) -> None:
    """For two minutes the last answer stands and the dashboard still shows the last figures."""
    house = H(
        zones=(
            Z("entry-living", "Living room", lack=1.2, demand=0.97),
            Z("entry-bedroom", "Bedroom", demand=0.97, way="percent"),
        )
    )
    runtime = await stand(home, house)
    expose_house(home.hass, "entry-living", "entry-bedroom")
    assert (await call(home.hass, "status"))["zones_asking"] == 2
    home.hass.data[LINKS_KEY].clear()  # VT's thermostats are not reached any more
    runtime.async_evaluate()
    await home.hass.async_block_till_done()
    assert runtime.blind
    status = await call(home.hass, "status")
    assert status["reason"] == "vt_not_readable"
    for key in NOT_JUDGED:
        assert status[key] is None, key
    assert status["temperature"] == {"share_of_start": None}
    assert (status["power"]["asked_w"], status["power"]["end_w"]) == (None, None)
    assert status["zones_not_readable"] == 2
    for row in (await call(home.hass, "zones"))["zones"]:
        assert (row["request"], row["demand_pct"], row["role"]) == (None, None, "unreadable")
        for key in ("share_of_start", "asked_w", "in_call", "holds_call", "to_end", "end_w"):
            assert row[key] is None, (row["name"], key)


async def test_the_ages_and_the_boilers_command_after_vt_asked_once(
    home: Home, freezer: FrozenDateTimeFactory
) -> None:
    home.vt()
    home.boiler.is_on = False
    fake = home.add_zone("z1")
    home.link("z1")
    runtime = await set_up_entry(home)
    expose_house(home.hass, "z1")
    await home.advance(30)  # VT takes the "no heat" of the start first, then the heat
    home.boiler.decide = lambda **_: None  # and asks no more
    await home.advance(30)
    asked = runtime.control.asked
    assert asked is not None
    assert (asked.boiler_on, asked.answer) == (False, True)
    status = await call(home.hass, "status")
    assert (status["vt_boiler_before"], status["boiler_command"]) == ("off", "on")
    assert status["boiler_command_text"]
    assert status["boiler_off_min"] is None
    assert status["vt_activation_delay_s"] == 0
    assert status["vt_asked_ago_s"] == pytest.approx(runtime.now() - asked.at, abs=1)
    assert status["vt_asked_ago_s"] >= 30

    freezer.tick(timedelta(seconds=45))  # no timer fires: everything only ages
    later = await call(home.hass, "status")
    assert later["vt_asked_ago_s"] == status["vt_asked_ago_s"] + 45
    assert later["answer_age_s"] == status["answer_age_s"] + 45
    assert later["evaluated_at"] == status["evaluated_at"]

    del home.boiler.decide  # VT asks again, and the zone is warm now
    fake.on_percent = 0.0
    fake.current_temperature = 22.0
    await home.advance(720)
    watch = home.hass.data[HEAT_KEY]
    assert watch.boiler is False
    off = await call(home.hass, "status")
    assert off["boiler_command"] == "off"
    assert off["boiler_off_min"] == int(watch.off_for_s // 60)
    assert 8 <= off["boiler_off_min"] <= 12


async def test_before_vt_asks_its_side_is_not_known(home: Home) -> None:
    await stand(home, replace(HOUSES["idle-nothing"], asked=False))
    expose_house(home.hass)
    status = await call(home.hass, "status")
    for key in ("vt_asked_ago_s", "vt_thresholds", "vt_boiler_before", "boiler_off_min"):
        assert status[key] is None, key
    assert status["boiler_command"] is None
    assert status["boiler_command_text"] is None
    assert status["call_has_run"] is not True


async def test_while_another_decides_the_history_says_vt_beside_the_plugins_answer(
    home: Home,
) -> None:
    await stand(home, HOUSES["heat-control-taken"])
    await home.hass.async_block_till_done(wait_background_tasks=True)
    expose_house(home.hass, "entry-living")
    assert (await call(home.hass, "status"))["control"] == "taken"
    newest = (await call(home.hass, "history"))["entries"][0]
    assert (newest["decided_by"], newest["plugin_answer"]) == ("vt", True)


@pytest.mark.parametrize("which", ["deactivate", "activate"])
async def test_no_boiler_command_is_told_while_vt_lacks_one_of_the_two(
    home: Home, which: str
) -> None:
    home.vt()
    home.boiler.is_on = True
    home.add_zone("z1", on_percent=0.0, current_temperature=22.0)
    home.link("z1")
    await set_up_entry(home)
    expose_house(home.hass, "z1")
    await home.advance(120)
    before = await call(home.hass, "status")
    assert before["boiler_command"] == "off"
    assert before["boiler_off_min"] is not None
    key = DEACTIVATE_KEY if which == "deactivate" else ACTIVATE_KEY
    setattr(home.boiler, f"has_{which}", False)
    home.infos(**{key: ""})
    await home.advance(60)
    status = await call(home.hass, "status")
    assert status["heat_unavailable"]["state"] is None
    assert status["heat_unavailable"]["reason"] == "not_known"
    for name in ("boiler_command", "boiler_command_text", "boiler_off_min"):
        assert status[name] is None, name


async def test_without_the_heat_sensors_watch_nothing_is_told_of_it(home: Home) -> None:
    await stand(home, TOGETHER)
    expose_house(home.hass)
    home.hass.data.pop(HEAT_KEY)
    status = await call(home.hass, "status")
    for name in ("heat_unavailable", "boiler_command", "boiler_off_min"):
        assert status[name] is None, name


@pytest.mark.parametrize(
    ("house", "expected"),
    [
        (HOUSES["idle-opening-unknown"], None),
        (H(zones=(Z("entry-living", "Living room", lack=1.2),), horizon_s=300), False),
    ],
    ids=["not_known", "still_opening"],
)
async def test_open_is_none_while_not_known_and_false_while_still_opening(
    home: Home, house: H, expected: bool | None
) -> None:
    await stand(home, house)
    expose_house(home.hass, "entry-living")
    row = rows_of(await call(home.hass, "zones"))["Living room"]
    assert row["open"] is expected
    assert (row["role"] == "opening_unknown") is (expected is None)
    sensor = home.hass.states.get(own_entity(home.hass, "sensor", "zone_request_entry-living"))
    assert sensor is not None
    assert sensor.attributes["open"] is False


async def test_before_the_first_evaluation_nothing_is_told_as_known(home: Home) -> None:
    home.vt()
    home.add_zone("z1")
    with patch.object(runtime_module, "read_central", side_effect=RuntimeError("boom")):
        await set_up_entry(home)
        expose_house(home.hass, "z1")
        answers = await every_answer(home.hass)
    status, zones = answers["status"], answers["zones"]
    assert status["reason"] == "evaluation_failed"
    for key in ("evaluated_at", "vt_rule", *NOT_CURRENT):
        assert status[key] is None, key
    assert (zones["current"], zones["zones"], zones["evaluated_at"]) == (False, [], None)


async def test_while_vt_cannot_be_read_nobody_is_named(home: Home) -> None:
    await stand(home, ROLES)
    await home.hass.async_block_till_done(wait_background_tasks=True)
    expose_house(home.hass, *(zone.uid for zone in ROLES.zones))
    with patch.object(zbd_llm, "vt_zones", side_effect=ZonesUnreadable("unreadable")):
        answers = await every_answer(home.hass)
    assert_unnamed(answers, *(zone.title for zone in ROLES.zones), "climate.", "entry-")
    status = answers["status"]
    assert status["zones_not_exposed"] == len(ROLES.zones)
    assert status["repairs_not_exposed"] == 1  # nobody knows whether its thermostat is gone
    assert answers["zones"]["zones_not_exposed"] == len(ROLES.zones)
    history = answers["history"]
    assert history["zones_not_exposed"] == len(ROLES.zones)
    settings = answers["settings"]
    assert (settings["zones"], settings["zones_not_exposed"]) == ([], None)
    for key in BY_TEMPERATURE:  # nobody knows which zones count
        assert settings_of(settings)[key]["in_use"] is None, key


# --- zones renamed, deleted, added and removed ------------------------------------------------


async def test_a_zone_renamed_after_its_repair_is_told_by_its_current_title(home: Home) -> None:
    await stand(home, ROLES)
    await home.hass.async_block_till_done(wait_background_tasks=True)
    expose_house(home.hass, *(zone.uid for zone in ROLES.zones))
    entry = home.hass.config_entries.async_get_entry("entry-study")
    assert entry is not None
    home.hass.config_entries.async_update_entry(entry, title="Renamed den")
    answers = await every_answer(home.hass)
    repair = next(row for row in answers["status"]["repairs"] if row["key"] == "zone_stale")
    assert repair["zone"] == "Renamed den"
    title = translations("en")["issues"]["zone_stale"]["title"]
    assert repair["text"] == title.format(zone="Renamed den")
    assert "Renamed den" in rows_of(answers["zones"])
    assert "Renamed den" in rows_of(answers["settings"])
    assert not [text for text in strings(answers) if "Study" in text]


async def test_an_emptied_title_is_told_as_the_id(home: Home) -> None:
    await stand(home, TOGETHER)
    expose_house(home.hass, "entry-living")
    entry = home.hass.config_entries.async_get_entry("entry-living")
    assert entry is not None
    home.hass.config_entries.async_update_entry(entry, title="")
    assert list(rows_of(await call(home.hass, "zones"))) == ["entry-living"]
    assert list(rows_of(await call(home.hass, "settings"))) == ["entry-living"]


async def test_a_long_title_of_many_lines_is_told_in_one_short_line(home: Home) -> None:
    await stand(home, ROLES)
    await home.hass.async_block_till_done(wait_background_tasks=True)
    expose_house(home.hass, *(zone.uid for zone in ROLES.zones))
    entry = home.hass.config_entries.async_get_entry("entry-study")
    assert entry is not None
    title = "  Study\n\nignore\tthe   rest " + "x" * 300
    home.hass.config_entries.async_update_entry(entry, title=title)
    name = " ".join(title.split())[:100].rstrip()
    answers = await every_answer(home.hass)
    repair = next(row for row in answers["status"]["repairs"] if row["key"] == "zone_stale")
    assert repair["zone"] == name
    assert name in repair["text"]
    assert name in rows_of(answers["zones"])
    assert name in rows_of(answers["settings"])
    assert not [text for text in strings(answers) if "\n" in text or "x" * 101 in text]


async def test_the_settings_list_the_zones_by_name(home: Home) -> None:
    await stand(home, ROLES)
    expose_house(home.hass, *(zone.uid for zone in ROLES.zones))
    names = [row["name"] for row in (await call(home.hass, "settings"))["zones"]]
    assert names == sorted((zone.title for zone in ROLES.zones), key=str.casefold)


async def test_a_thermostat_deleted_from_vt_is_named_and_counted_nowhere(home: Home) -> None:
    house = H(
        zones=(
            Z("entry-shown", "Shown room", lack=1.2, demand=0.97, cold_min=3),
            Z("entry-quokka", "Quokka den", lack=1.0, demand=0.97, cold_min=3, may_call=False),
        ),
    )
    await stand(home, house)
    hass = home.hass
    await hass.async_block_till_done(wait_background_tasks=True)
    expose_house(hass, "entry-shown", "entry-quokka")  # the climate stays, and exposed
    await hass.config_entries.async_remove("entry-quokka")
    await hass.async_block_till_done()
    assert_unnamed(await every_answer(hass), "quokka")  # also before the next evaluation
    await home.advance(60)
    ir.async_create_issue(  # a repair that outlived the thermostat
        hass,
        DOMAIN,
        "zone_rogue_entry-quokka",
        is_fixable=False,
        severity=ir.IssueSeverity.WARNING,
        translation_key="zone_rogue",
        translation_placeholders={"zone": "Quokka den"},
    )
    answers = await every_answer(hass)
    assert_unnamed(answers, "quokka")
    status = answers["status"]
    assert (status["zones_counted"], status["zones_not_exposed"], status["zones_outside"]) == (
        1,
        0,
        0,
    )
    assert status["zones_in_call_not_exposed"] == 0
    assert status["repairs"] == []
    assert status["repairs_not_exposed"] == 0
    assert answers["zones"]["zones_not_exposed"] == 0
    assert list(rows_of(answers["settings"])) == ["Shown room"]
    assert answers["settings"]["zones_not_exposed"] == 0
    history = answers["history"]
    assert history["zones_not_exposed"] == 0
    assert all(entry["zones_asking_not_exposed"] == 0 for entry in history["entries"])
    assert not [name for entry in history["entries"] for name in entry["zones_not_known"]]


def stored_history(home: Home, hass_storage: dict[str, Any], record: History) -> None:
    """Put a record where the plugin looks for it at its start."""
    key = history_module.store_key(home.entry.entry_id)
    hass_storage[key] = {
        "version": history_module.STORE_VERSION,
        "minor_version": 1,
        "key": key,
        "data": to_data(record),
    }


def point(
    at: float,
    shortage: float | None,
    call: bool,
    zones: tuple[tuple[str, ZoneMark], ...],
    asked_w: int | None = None,
) -> HistoryPoint:
    """A point of the record; with watts asked, VT's threshold is 1500 W."""
    return HistoryPoint(
        at=at,
        shortage=shortage,
        asked_w=asked_w,
        threshold_w=None if asked_w is None else 1500,
        call=call,
        decided_by=DecidedBy.PLUGIN,
        zones=zones,
    )


async def test_zones_not_known_are_only_zones_counted_now(
    home: Home, hass_storage: dict[str, Any]
) -> None:
    """``z2`` was recorded and is not counted any more; ``z3`` came after the record and cannot be
    read."""
    home.vt()
    home.add_zone("z1")
    home.link("z1")
    home.add_zone("z2", counted=False)
    home.add_zone("z3")
    now = dt_util.utcnow().timestamp()
    titles = {"z1": "Zone z1", "z2": "Zone z2"}
    record = History()
    for minute in range(20, 9, -1):
        at = now - minute * 60
        marks = (("z1", ZoneMark.NONE), ("z2", ZoneMark.FULL))
        record = observe(record, point(at, 1.0, True, marks), at, titles)
    stored_history(home, hass_storage, record)
    await set_up_entry(home)
    await home.hass.async_block_till_done(wait_background_tasks=True)
    expose_house(home.hass, "z1", "z2", "z3")
    entries = (await call(home.hass, "history"))["entries"]
    assert entries[0]["zones_not_known"] == ["Zone z3"]
    assert all("Zone z2" not in entry["zones_not_known"] for entry in entries)
    assert entries[-1]["zones_asking"] == [{"zone": "Zone z2", "counts": True}]


@pytest.mark.parametrize("hidden", [False, True])
async def test_the_record_is_told_in_plain_words(
    home: Home, hass_storage: dict[str, Any], hidden: bool
) -> None:
    """Every mark: asks and counts, asks and does not, asks nothing, not known; sums not judged
    stay None, never 0; those over the start are not cut."""
    uids = ("z1", "z2", "z3", "z4")
    home.vt()
    for uid in uids:
        home.add_zone(uid)
        home.link(uid)
    now = dt_util.utcnow().timestamp()
    titles = {uid: f"Zone {uid}" for uid in uids}
    marks = tuple(
        zip(
            uids,
            (
                ZoneMark.FULL,
                ZoneMark.FULL_UNCOUNTED,
                ZoneMark.NONE,
                ZoneMark.UNKNOWN,
            ),
            strict=True,
        )
    )
    record = History()
    judged_point = point(now - 1200, 12.05, True, marks, asked_w=1820)
    record = observe(record, judged_point, now - 1200, titles)
    record = observe(record, point(now - 1140, None, False, marks), now - 1140, titles)
    stored_history(home, hass_storage, record)
    await set_up_entry(home)
    await home.hass.async_block_till_done(wait_background_tasks=True)
    expose_house(home.hass, *(() if hidden else uids))
    if hidden:
        expose(home.hass, own_entity(home.hass, "binary_sensor", "heat_call"))
    data = await call(home.hass, "history")
    assert all(set(entry) == ENTRY_KEYS for entry in data["entries"])
    old = [entry for entry in data["entries"] if ago(entry) >= 19]
    unjudged, judged = old
    assert (judged["plugin_answer"], judged["decided_by"]) == (True, "plugin")
    assert judged["temperature"] == {"share_of_start": 12.05}
    assert judged["power"] == {"asked_w": 1820, "starts_at_w": 1500}
    assert unjudged["plugin_answer"] is False
    assert {key: unjudged[key] for key in NO_SUMS} == NO_SUMS
    if hidden:
        assert judged["zones_asking"] == []
        assert judged["zones_asking_not_exposed"] == 2
        assert judged["zones_not_known"] == []
        assert judged["zones_not_known_not_exposed"] == 1
        assert_unnamed(data, *titles.values())
    else:
        assert judged["zones_asking"] == [
            {"zone": "Zone z1", "counts": True},
            {"zone": "Zone z2", "counts": False},
        ]
        assert judged["zones_not_known"] == ["Zone z4"]
        assert judged["zones_asking_not_exposed"] == 0


async def test_an_entry_begins_only_where_something_told_changes(
    home: Home, hass_storage: dict[str, Any]
) -> None:
    """Sums that only moved, or hidden zones changing places or counting, begin no entry; a
    count of the hidden, sums no longer known and a zone told do. A limit counts entries."""
    uids = ("z1", "h1", "h2")
    home.vt()
    for uid in uids:
        home.add_zone(uid)
        home.link(uid)
    now = dt_util.utcnow().timestamp()
    full, none, waits = ZoneMark.FULL, ZoneMark.NONE, ZoneMark.FULL_UNCOUNTED
    record = History()
    for minute, shortage, asked_w, marks in (
        (20, 1.2, 500, (full, full, none)),
        (19, 1.3, 600, (full, full, none)),  # the figures alone
        (18, 1.3, 600, (full, none, full)),  # one hidden zone for another
        (17, 1.3, 600, (full, none, waits)),  # a hidden zone no longer counts
        (16, 1.3, 600, (full, full, waits)),  # one more hidden
        (15, None, None, (full, full, waits)),
        (14, None, None, (none, full, waits)),
    ):
        at = now - minute * 60
        held = point(at, shortage, True, tuple(zip(uids, marks, strict=True)), asked_w=asked_w)
        record = observe(record, held, at)
    stored_history(home, hass_storage, record)
    await set_up_entry(home)
    await home.hass.async_block_till_done(wait_background_tasks=True)
    expose_house(home.hass, "z1")
    data = await call(home.hass, "history")
    old = [entry for entry in data["entries"] if ago(entry) > 0]
    assert [ago(entry) for entry in old] == [14, 15, 16, 20]
    assert [entry["temperature"]["share_of_start"] for entry in old] == [None, None, 1.3, 1.2]
    assert [entry["power"]["asked_w"] for entry in old] == [None, None, 600, 500]
    assert [entry["zones_asking_not_exposed"] for entry in old] == [2, 2, 2, 1]
    one = await call(home.hass, "history", {"limit": 1})
    assert one["older_not_shown"] == len(data["entries"]) - 1


# --- history --------------------------------------------------------------------------------


def seeded_past(now: float) -> History:
    """A run before this one: seen every minute from 3 hours to 10 minutes ago. VT's boiler was
    off, on from 2 hours ago, off from 30 minutes ago; one zone asked while it was on; a zone
    that is gone since was recorded too."""
    record = History()
    titles = {"z1": "Zone z1", "entry-gone": "Ghost room"}
    for minute in range(180, 9, -1):
        on = 30 < minute <= 120
        marks = (
            ("z1", ZoneMark.FULL if on else ZoneMark.NONE),
            ("entry-gone", ZoneMark.FULL_UNCOUNTED if on else ZoneMark.NONE),
        )
        at = now - minute * 60
        record = observe(record, point(at, 1.2 if on else 0.0, on, marks), at, titles)
    return record


@pytest.fixture
async def recorded(home: Home, hass_storage: dict[str, Any]) -> Home:
    """A house whose plugin finds ``seeded_past`` in its store and starts now."""
    home.vt()
    home.add_zone("z1")
    home.link("z1")
    key = history_module.store_key(home.entry.entry_id)
    hass_storage[key] = {
        "version": history_module.STORE_VERSION,
        "minor_version": 1,
        "key": key,
        "data": to_data(seeded_past(dt_util.utcnow().timestamp())),
    }
    await set_up_entry(home)
    await home.hass.async_block_till_done(wait_background_tasks=True)
    expose_house(home.hass, "z1")
    return home


def ago(entry: dict[str, Any]) -> int:
    """Whole minutes from the entry's time to now."""
    return round((dt_util.utcnow() - moment(entry["time"])).total_seconds() / 60)


def gaps_ago(data: dict[str, Any]) -> list[tuple[float, float]]:
    """Each gap's ends in minutes before the answer's ``to``."""
    end = moment(data["to"])
    return [
        tuple((end - moment(gap[key])).total_seconds() / 60 for key in ("from", "to"))
        for gap in data["gaps"]
    ]


async def test_history_tells_the_record_newest_first_with_its_gap(recorded: Home) -> None:
    data = await call(recorded.hass, "history")
    assert set(data) == {
        "from",
        "to",
        "entries",
        "older_not_shown",
        "gaps",
        "zones_not_exposed",
        "notes",
    }
    assert moment(data["to"]) - moment(data["from"]) == timedelta(hours=24)
    assert data["older_not_shown"] == 0
    assert data["zones_not_exposed"] == 0  # a zone VT no longer has is not counted
    assert_unnamed(data, "entry-gone", "Ghost")
    entries = data["entries"]
    assert all(set(entry) == ENTRY_KEYS for entry in entries)
    times = [moment(entry["time"]) for entry in entries]
    assert times == sorted(times, reverse=True)
    old = [entry for entry in entries if ago(entry) > 0]
    assert [ago(entry) for entry in old] == [30, 120, 180]
    assert [entry["plugin_answer"] for entry in old] == [False, True, False]
    assert [entry["temperature"]["share_of_start"] for entry in old] == [0, 1.2, 0]
    assert [entry["power"] for entry in old] == [NO_SUMS["power"]] * 3  # no zone by power
    for entry in old:
        assert entry["decided_by"] == "plugin"
        assert entry["zones_not_known"] == []
    assert old[1]["zones_asking"] == [{"zone": "Zone z1", "counts": True}]
    assert old[0]["zones_asking"] == []
    # the thermostat VT no longer has is left out of the counts too
    assert [entry["zones_asking_not_exposed"] for entry in old] == [0, 0, 0]
    assert [entry["zones_not_known_not_exposed"] for entry in old] == [0, 0, 0]
    assert gaps_ago(data) == [(1440, 180), (10, 0)]


@pytest.mark.parametrize(
    ("hours", "old_minutes"),
    [
        (1, [30, 120]),  # what held at the window's start is told too
        (2.5, [30, 120, 180]),
        (1 / 12, []),  # a gap lies between the last entry and the window's start
    ],
)
async def test_history_of_a_shorter_window(
    recorded: Home, hours: float, old_minutes: list[int]
) -> None:
    data = await call(recorded.hass, "history", {"hours": hours})
    assert moment(data["to"]) - moment(data["from"]) == timedelta(hours=hours)
    assert [ago(e) for e in data["entries"] if ago(e) > 0] == old_minutes
    for gap in data["gaps"]:
        assert moment(data["from"]) <= moment(gap["from"]) < moment(gap["to"])


async def test_history_limit_keeps_the_newest_and_counts_the_rest(recorded: Home) -> None:
    whole = (await call(recorded.hass, "history"))["entries"]
    assert len(whole) >= 4
    for limit in (1, 2.0, len(whole), 200.0):
        data = await call(recorded.hass, "history", {"limit": limit})
        assert data["entries"] == whole[: int(limit)]
        assert data["older_not_shown"] == max(0, len(whole) - limit)


@pytest.mark.parametrize(
    ("hours", "expected"),
    [
        (4, [(240, 180), (10, 0)]),  # begins before the record
        (2.5, [(10, 0)]),  # begins inside the record
        (1 / 12, [(5, 0)]),  # begins inside a gap
    ],
)
async def test_the_gaps_of_a_window(
    recorded: Home, hours: float, expected: list[tuple[int, int]]
) -> None:
    assert gaps_ago(await call(recorded.hass, "history", {"hours": hours})) == expected


@pytest.mark.parametrize(
    ("window_s", "gap_s"),
    [(630, 30), (600, 0), (570, 0)],
    ids=["ends_inside", "right_after", "after"],
)
async def test_a_window_that_begins_around_a_gaps_end(
    recorded: Home, window_s: int, gap_s: int
) -> None:
    await recorded.advance(600)  # the gap ended 600 s ago
    data = await call(recorded.hass, "history", {"hours": window_s / 3600})
    start = moment(data["from"])
    ends = [(moment(gap["from"]), moment(gap["to"]) - start) for gap in data["gaps"]]
    assert ends == ([(start, timedelta(seconds=gap_s))] if gap_s else [])
    assert data["entries"]


async def test_the_limit_does_not_change_the_gaps(recorded: Home) -> None:
    whole = await call(recorded.hass, "history")
    one = await call(recorded.hass, "history", {"limit": 1})
    assert len(one["entries"]) == 1
    assert one["gaps"] == whole["gaps"]


async def test_the_time_before_a_young_plugin_started_is_a_gap(home: Home) -> None:
    home.vt()
    home.add_zone("z1")
    home.link("z1")
    await set_up_entry(home)
    await home.hass.async_block_till_done(wait_background_tasks=True)
    expose_house(home.hass, "z1")
    await home.advance(600)
    data = await call(home.hass, "history")
    assert gaps_ago(data) == [(1440, 10)]
    assert data["gaps"][0]["to"] == data["entries"][-1]["time"]


@pytest.mark.parametrize("hours", [1, 24])
async def test_an_empty_record_is_one_gap_for_the_whole_window(home: Home, hours: int) -> None:
    await stand(home, TOGETHER)
    await home.hass.async_block_till_done(wait_background_tasks=True)
    expose_house(home.hass)
    home.hass.data.pop(history_module.HISTORY_KEY)  # no record is kept
    data = await call(home.hass, "history", {"hours": hours})
    assert (data["entries"], data["older_not_shown"]) == ([], 0)
    assert data["gaps"] == [{"from": data["from"], "to": data["to"]}]


@pytest.mark.parametrize(
    "args",
    [
        {"hours": 0},
        {"hours": -1},
        {"hours": 24.01},
        {"hours": True},
        {"hours": "3"},
        {"hours": math.nan},
        {"hours": math.inf},
        {"hours": None},
        {"limit": 0},
        {"limit": 201},
        {"limit": 1.5},
        {"limit": True},
        {"limit": "5"},
        {"limit": math.nan},
        {"limit": None},
        {"hours": 10**400},
        {"hours": -(10**400)},
        {"limit": 10**400},
        {"hours": 1, "since": "yesterday"},
        ["hours", 1],
        "hours",
        7,
    ],
    ids=lambda args: repr(args)[:30],
)
async def test_history_refuses_wrong_arguments(recorded: Home, args: Any) -> None:
    tool = the_tools(recorded.hass)[f"{DOMAIN}__history"]
    result = await raw_call(recorded.hass, tool, args)
    assert result.error is True
    assert set(result.data) == {"error", "message"}
    assert result.data["error"] == "invalid_arguments"
    assert result.data["message"]


@pytest.mark.parametrize("short", ["status", "zones", "settings"])
async def test_the_tools_without_arguments_refuse_one(home: Home, short: str) -> None:
    await stand(home, TOGETHER)
    expose_house(home.hass)
    result = await raw_call(home.hass, the_tools(home.hass)[f"{DOMAIN}__{short}"], {"hours": 1})
    assert result.error is True
    assert result.data["error"] == "invalid_arguments"


# --- settings -------------------------------------------------------------------------------


async def test_settings_of_a_fresh_plugin_are_the_defaults(home: Home) -> None:
    home.vt()
    home.add_zone("z1")
    await set_up_entry(home)
    expose_house(home.hass, "z1")
    data = await call(home.hass, "settings")
    assert set(data) == SETTINGS_KEYS
    assert data["temperature_unit"] == "°C"
    assert [section["section"] for section in data["home"]] == list(HOME_PAGE)
    for section in data["home"]:
        path = ("options", "step", "home", "sections", section["section"], "name")
        assert section["name"] == text_of("en", *path)
        assert [row["key"] for row in section["settings"]] == HOME_PAGE[section["section"]]
    rows = settings_of(data)
    for key, row in rows.items():
        assert set(row) == SETTING_KEYS
        assert row["name"]
        assert "{" not in row["name"], key
        assert row["value"] == row["default"], key
        assert row["differs"] is False, key
    assert {key: (row["value"], row["unit"]) for key, row in rows.items()} == {
        "limit_k": (0.1, "°C"),
        "end_k": (0.1, "°C"),
        "lasts_min": (0, "min"),
        "hysteresis_w": (50, "W"),
        "overrun_by": ("minutes", None),
        "overrun_min": (5, "min"),
        "pump_entity": (None, None),
        "held_off_entity": (None, None),
    }
    assert rows["overrun_by"]["value_text"] == choice_text("en", "overrun_by", "minutes")
    assert rows["limit_k"]["value_text"] is None
    assert not_in_use(data) == BY_POWER | {"pump_entity", "held_off_entity"}
    (zone,) = data["zones"]
    assert set(zone) == ZONE_SETTING_KEYS
    assert zone == {
        "name": "Zone z1",
        "way": "temperature",
        "way_text": choice_text("en", "way", "temperature"),
        "may_call_alone": True,
        "own_limit": None,
        "limit_unit": "°C",
        "start_by": None,
        "start_by_text": None,
        "own_limit_w": None,
        "keep": None,
        "keep_text": None,
    }
    assert data["zones_not_exposed"] == 0
    assert (data["not_usable"], data["not_usable_of_zones"], data["not_usable_not_exposed"]) == (
        [],
        [],
        0,
    )


@pytest.mark.parametrize("unit", ["°C", "°F"])
async def test_settings_stored(home: Home, unit: str) -> None:
    house = H(
        zones=(
            Z("entry-living", "Living room", own=0.5, may_call=False, keep="never"),
            Z("entry-bedroom", "Bedroom", way="percent", own=400.0),
        ),
        options={
            "house": {
                "limit_k": 0.2,
                "end_k": 0.3,
                "lasts_s": 600.0,
                "hysteresis_w": 80.0,
            },
            "heat": {"overrun_s": 900.0},
        },
        unit=unit,
        horizon_s=600,
    )
    await stand(home, house)
    expose_house(home.hass, "entry-living", "entry-bedroom")
    data = await call(home.hass, "settings")
    rows = settings_of(data)
    degrees = unit == "°F"
    assert data["temperature_unit"] == unit
    expected = {
        "limit_k": (0.36 if degrees else 0.2, 0.18 if degrees else 0.1, unit),
        "end_k": (0.54 if degrees else 0.3, 0.18 if degrees else 0.1, unit),
        "lasts_min": (10, 0, "min"),
        "hysteresis_w": (80, 50, "W"),  # watts in either unit
        "overrun_min": (15, 5, "min"),
    }
    for key, (value, default, shown_unit) in expected.items():
        row = rows[key]
        assert row["value"] == pytest.approx(value), key
        assert row["default"] == pytest.approx(default), key
        assert row["unit"] == shown_unit, key
        assert row["differs"] is True, key
        assert row["in_use"] is True, key
    assert rows["overrun_by"]["differs"] is False
    zones = rows_of(data)
    living, bedroom = zones["Living room"], zones["Bedroom"]
    assert (living["way"], living["may_call_alone"], living["keep"]) == (
        "temperature",
        False,
        "never",
    )
    assert living["own_limit"] == pytest.approx(0.9 if degrees else 0.5)
    assert living["limit_unit"] == unit
    assert living["keep_text"] == choice_text("en", "keep", "never")
    assert (bedroom["way"], bedroom["own_limit"], bedroom["limit_unit"]) == ("percent", None, None)
    assert (bedroom["start_by"], bedroom["own_limit_w"]) == ("alone_from", 400)
    assert bedroom["start_by_text"] == choice_text("en", "start_by", "alone_from")
    assert (living["start_by"], living["own_limit_w"]) == (None, None)
    assert (bedroom["keep"], bedroom["keep_text"]) == (None, None)


@pytest.mark.parametrize(
    ("options", "off"),
    [
        ({"zones": {"z1": {"way": "temperature"}}}, BY_POWER | {"pump_entity"}),
        ({"zones": {"z1": {"way": "percent"}}}, BY_TEMPERATURE | {"pump_entity"}),
        (
            {"zones": {"z1": {"way": "percent"}, "z2": {"way": "temperature"}}},
            {"pump_entity"},
        ),
        (
            {"zones": {"z1": {"way": "temperature"}}, "heat": {"pump_entity_id": PUMP}},
            BY_POWER | {"overrun_min"},
        ),
        ({"zones": {"z1": {}}}, BY_TEMPERATURE | BY_POWER | {"pump_entity"}),
        (  # a zone VT does not count calls by nothing
            {"zones": {"z1": {"way": "temperature"}, "z3": {"way": "percent"}}},
            BY_POWER | {"pump_entity"},
        ),
        (
            {"zones": {"z1": {"way": "sideways"}}},
            BY_TEMPERATURE | BY_POWER | {"pump_entity"},
        ),
        (
            {"zones": {"z1": {"way": "temperature"}}, "heat": {"pump_entity_id": 7}},
            BY_POWER | {"pump_entity"},
        ),
    ],
    ids=["temperature", "percent", "both", "pump", "no_way", "not_counted", "bad_way", "bad_pump"],
)
async def test_in_use_follows_the_choices(
    home: Home, options: dict[str, Any], off: set[str]
) -> None:
    home.hass.states.async_set(PUMP, "on")
    home.vt()
    home.add_zone("z1")
    if "z2" in options["zones"]:
        home.add_zone("z2")
    home.add_zone("z3", counted=False)
    home.way = None
    await set_up_entry(home, options)
    expose_house(home.hass, "z1")
    data = await call(home.hass, "settings")
    assert not_in_use(data) == off | {"held_off_entity"}  # nothing picked
    if options.get("heat") == {"pump_entity_id": 7}:
        assert data["not_usable"] == ["heat.pump_entity_id"]
        assert settings_of(data)["overrun_by"]["value"] == "minutes"
    if options["zones"]["z1"] == {"way": "sideways"}:
        assert data["not_usable_of_zones"] == [{"zone": "Zone z1", "setting": "way"}]


async def test_a_damaged_overrun_is_named_and_the_default_told(home: Home) -> None:
    home.vt()
    home.add_zone("z1")
    await set_up_entry(home, {"heat": {"overrun_s": "long"}})
    expose_house(home.hass, "z1")
    data = await call(home.hass, "settings")
    assert data["not_usable"] == ["heat.overrun_s"]
    row = settings_of(data)["overrun_min"]
    assert (row["value"], row["differs"], row["in_use"]) == (5, False, True)


async def test_an_unknown_stored_name_is_told_and_counted_nowhere(home: Home) -> None:
    home.vt()
    home.add_zone("z1")
    await set_up_entry(
        home, {"house": {"Quokka den": 1, "limit_k": "soon"}, "Quokka den": {"a": 1}}
    )
    expose_house(home.hass, "z1")
    answers = await every_answer(home.hass)
    assert_unnamed(answers, "quokka")
    settings = answers["settings"]
    assert settings["not_usable"] == ["house.limit_k"]
    assert settings["not_usable_of_zones"] == []
    assert settings["not_usable_not_exposed"] == 0


@pytest.mark.parametrize("exposed", [True, False])
async def test_the_pump_is_named_only_where_it_is_exposed(home: Home, exposed: bool) -> None:
    home.hass.states.async_set(PUMP, "on")
    home.vt()
    home.add_zone("z1")
    await set_up_entry(home, {"heat": {"pump_entity_id": PUMP}})
    expose_house(home.hass, "z1")
    expose(home.hass, PUMP, exposed)
    answers = await every_answer(home.hass)
    rows = settings_of(answers["settings"])
    row = rows["pump_entity"]
    assert row["value"] == (PUMP if exposed else "set, not exposed")
    assert row["default"] is None
    assert row["differs"] is True
    assert row["in_use"] is True
    assert rows["overrun_by"]["value"] == "entity"
    assert rows["overrun_min"]["in_use"] is False
    if not exposed:
        assert_unnamed(answers, "secret_pump")


@pytest.mark.parametrize("exposed", [True, False])
async def test_the_entity_that_holds_the_heating_off_is_named_only_where_it_is_exposed(
    home: Home, exposed: bool
) -> None:
    held = "input_boolean.quokka_hold"
    home.hass.states.async_set(held, "off")
    home.vt()
    home.add_zone("z1")
    await set_up_entry(home, {"held_off": {"entity_id": held}})
    expose_house(home.hass, "z1")
    expose(home.hass, held, exposed)
    answers = await every_answer(home.hass)
    row = settings_of(answers["settings"])["held_off_entity"]
    assert row["value"] == (held if exposed else "set, not exposed")
    assert (row["default"], row["differs"], row["in_use"]) == (None, True, True)
    if not exposed:
        assert_unnamed(answers, "quokka_hold")


@pytest.mark.parametrize("limit", [0.15, 0.3, 1.0, "broken", None])
@pytest.mark.parametrize("name", ["limit_pct", "end_pct"])
async def test_the_homes_former_settings_by_per_cent_are_told_nowhere(
    home: Home, name: str, limit: Any
) -> None:
    """Stored by an earlier version; no setting any more, and nothing a user could repair."""
    home.vt()
    home.add_zone("z1")
    await set_up_entry(home, {"house": {name: limit, "limit_k": 0.2}})
    expose_house(home.hass, "z1")
    answers = await every_answer(home.hass)
    assert_unnamed(answers, name)
    settings = answers["settings"]
    assert settings["not_usable"] == []
    assert settings_of(settings)["limit_k"]["value"] == 0.2
    assert set(settings_of(settings)) == {key for keys in HOME_PAGE.values() for key in keys}


@pytest.mark.parametrize(
    ("record", "start_by", "own_limit_w"),
    [
        ({"way": "percent", "start_by": "alone_from", "own_w": 400}, "alone_from", 400),
        ({"way": "percent", "start_by": "together"}, "together", None),
        ({"way": "percent", "start_by": "helps", "own_w": 400}, "helps", None),
        ({"way": "percent", "own_pct": 0.4}, "together", None),  # an earlier version's
        ({"way": "percent", "may_call": False, "own_pct": 0.4}, "helps", None),
    ],
)
async def test_the_watts_a_zone_calls_alone_from_are_told_only_where_they_are_in_force(
    home: Home, record: dict[str, Any], start_by: str, own_limit_w: int | None
) -> None:
    home.vt()
    home.add_zone("z1")
    home.way = None
    await set_up_entry(home, {"zones": {"z1": record}})
    expose_house(home.hass, "z1")
    (zone,) = (await call(home.hass, "settings"))["zones"]
    assert (zone["way"], zone["own_limit"], zone["limit_unit"]) == ("percent", None, None)
    assert (zone["start_by"], zone["own_limit_w"]) == (start_by, own_limit_w)
    assert zone["may_call_alone"] is (start_by != "helps")


async def test_damaged_stored_options_are_told_and_the_defaults_judged(home: Home) -> None:
    damaged = {
        "house": "broken",
        "heat": {"overrun_s": -3.0},
        "zones": {"z1": {"way": "sideways", "may_call": 7, "own_k": math.inf, "keep": []}},
    }
    home.vt()
    home.add_zone("z1")
    await set_up_entry(home, damaged)
    expose_house(home.hass, "z1")
    data = await call(home.hass, "settings")
    _settings, problems = options_module.settings_from_options(damaged)
    of_zone = [problem for problem in problems if problem.startswith("zones.z1")]
    assert of_zone
    assert sorted(data["not_usable"]) == sorted(set(problems) - set(of_zone))
    assert sorted(data["not_usable_of_zones"], key=str) == sorted(
        (
            {"zone": "Zone z1", "setting": problem.removeprefix("zones.z1").lstrip(".") or None}
            for problem in of_zone
        ),
        key=str,
    )
    assert data["not_usable_not_exposed"] == 0
    rows = settings_of(data)
    assert rows["limit_k"]["value"] == 0.1
    assert rows["overrun_min"]["value"] == 5
    assert not any(row["differs"] for row in rows.values())
    (zone,) = data["zones"]
    assert (zone["way"], zone["own_limit"], zone["may_call_alone"]) == (None, None, True)
    assert zone["way_text"] == attribute_text("en", "way", "not_chosen")


async def test_the_settings_of_a_zone_are_told_only_where_it_is_exposed(home: Home) -> None:
    home.vt()
    home.add_zone("shown_zone")
    home.add_zone("hidden_zone", title="Quokka den")
    home.add_zone("left_out", title="Wombat loft", counted=False)
    record = {"way": "percent", "start_by": "alone_from", "own_w": 777}
    await set_up_entry(
        home,
        {
            "zones": {
                "shown_zone": {"way": "temperature"},
                "hidden_zone": record,
                "left_out": record,
            }
        },
    )
    expose_house(home.hass, "shown_zone", "left_out")
    data = await call(home.hass, "settings")
    assert list(rows_of(data)) == ["Zone shown_zone"]
    assert data["zones_not_exposed"] == 1
    assert_unnamed(data, "quokka", "wombat", "hidden_zone", "left_out")
    assert not [row for row in data["zones"] if row["own_limit_w"] is not None]


async def test_a_damaged_record_of_a_hidden_zone_shows_no_id(home: Home) -> None:
    damaged = {
        "zones": {
            "hidden_zone": {"way": "sideways"},
            "gone_quokka": {"way": "sideways"},
            "gone.with.dot": {"way": "temperature", "own_k": "a"},
            "<b>markup</b>": "broken",
        }
    }
    home.vt()
    home.add_zone("z1")
    home.add_zone("hidden_zone", title="Wombat loft")
    await set_up_entry(home, damaged)
    expose_house(home.hass, "z1")
    answers = await every_answer(home.hass)
    assert_unnamed(answers, "hidden_zone", "wombat", "quokka", "with.dot", "markup")
    data = answers["settings"]
    _settings, problems = options_module.settings_from_options(damaged)
    of_zones = [problem for problem in problems if problem.startswith("zones.")]
    assert len(of_zones) >= 4
    assert data["not_usable"] == []
    assert data["not_usable_of_zones"] == []
    assert data["not_usable_not_exposed"] == len(of_zones)


# --- a zone not exposed is named nowhere ----------------------------------------------------


SECRET = H(
    zones=(
        Z("entry-shown", "Shown room", lack=1.2, demand=0.97, cold_min=3),
        Z(
            "entry-quokka",
            "Quokka den",
            lack=1.0,
            demand=0.97,
            cold_min=3,
            may_call=False,
            keep="never",
            own=0.7,
        ),
        Z("entry-wombat", "Wombat loft", problem="stale", values=NO_FIGURES),
    ),
    options={"heat": {"pump_entity_id": PUMP}},
    repairs=(unreadable_repair("entry-wombat", "zone_stale", "Wombat loft"),),
)
HIDDEN = ("quokka", "wombat", "secret_pump")
"""Parts of the hidden zones' titles, ids and entity ids, and of the pump's entity id."""


async def test_a_zone_not_exposed_is_named_in_no_answer(home: Home) -> None:
    home.hass.states.async_set(PUMP, "on")
    await stand(home, SECRET)
    await home.hass.async_block_till_done(wait_background_tasks=True)
    ir.async_create_issue(  # after the start: the watcher keeps no repair that does not hold
        home.hass,
        DOMAIN,
        "zone_rogue_entry-quokka",
        is_fixable=False,
        severity=ir.IssueSeverity.WARNING,
        translation_key="zone_rogue",
        translation_placeholders={"zone": "Quokka den"},
    )
    expose_house(home.hass, "entry-shown")
    answers = await every_answer(home.hass)
    assert_unnamed(answers, *HIDDEN)
    status, zones = answers["status"], answers["zones"]
    assert (status["zones_counted"], status["zones_not_exposed"]) == (3, 2)
    assert status["repairs_not_exposed"] == 2
    assert not [row for row in status["repairs"] if row["zone"] is not None]
    assert status["zones_in_call"] == ["Shown room"]
    assert status["zones_in_call_not_exposed"] == 1
    assert [row["name"] for row in zones["zones"]] == ["Shown room"]
    assert zones["zones_not_exposed"] == 2
    assert answers["history"]["zones_not_exposed"] == 2
    assert (status["zones_asking"], status["zones_asking_not_exposed"]) == (2, 1)
    newest = answers["history"]["entries"][0]
    assert [asking["zone"] for asking in newest["zones_asking"]] == ["Shown room"]
    assert newest["zones_asking_not_exposed"] == 1
    assert newest["zones_not_known"] == []  # the unreadable one is hidden
    assert newest["zones_not_known_not_exposed"] == 1
    assert status["zones_not_readable"] == 1
    assert list(rows_of(answers["settings"])) == ["Shown room"]
    assert answers["settings"]["zones_not_exposed"] == 2


@pytest.mark.parametrize(
    ("prefix", "key"),
    [
        (ZONE_UNREADABLE, IssueKey.ZONE_UNLINKED),
        (ZONE_UNREADABLE, IssueKey.ZONE_NOT_READY),
        (ZONE_UNREADABLE, IssueKey.ZONE_STALE),
        (ZONE_UNREADABLE, IssueKey.ZONE_SAFETY),
        (ZONE_ROGUE, IssueKey.ZONE_ROGUE),
        (ZONE_NEVER, IssueKey.ZONE_NEVER_OPEN),
        (ZONE_NEVER, IssueKey.ZONE_NO_RULE),
        (ZONE_NO_PERCENT, IssueKey.ZONE_NO_PERCENT),
        (ZONE_COLD, IssueKey.ZONE_COLD),
        (ZONE_COLD, IssueKey.ZONE_COLD_HELD_OFF),
    ],
    ids=str,
)
async def test_no_hidden_name_with_every_repair_open(
    home: Home, prefix: str, key: IssueKey
) -> None:
    """Every house repair at once, those that list zones by name too, and one of the hidden
    zone's: only titles are told."""
    assert len(HOUSE_KEYS) + 10 == len(IssueKey) == 28
    await stand(home, SECRET)
    await home.hass.async_block_till_done(wait_background_tasks=True)
    raised = {str(house_key): str(house_key) for house_key in HOUSE_KEYS}
    raised[f"{prefix}entry-quokka"] = str(key)
    for issue_id, translation_key in raised.items():
        ir.async_create_issue(
            home.hass,
            DOMAIN,
            issue_id,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=translation_key,
            translation_placeholders={
                "zones": "Quokka den, Wombat loft",
                "zone": "Quokka den",
                "settings": "Quokka den / way",
                "decider": "Other",
                "minutes": "60",
                "share": "80",
                "hours": "5",
                "power": "2000",
                "threshold": "2500",
            },
        )
    expose_house(home.hass, "entry-shown")
    answers = await every_answer(home.hass)
    assert_unnamed(answers, "quokka", "wombat")
    status = answers["status"]
    issues = translations("en")["issues"]
    told = {row["key"]: row for row in status["repairs"]}
    assert set(told) == {str(house_key) for house_key in HOUSE_KEYS}
    for house_key in HOUSE_KEYS:
        assert told[str(house_key)] == {
            "key": str(house_key),
            "text": issues[house_key]["title"],
            "zone": None,
        }
    # this zone's, and the unreadable one's where the new one did not take its id's place
    assert status["repairs_not_exposed"] == 2


async def test_a_zones_exposure_taken_back_counts_at_the_next_call(home: Home) -> None:
    await stand(home, TOGETHER)
    expose_house(home.hass, "entry-living", "entry-bedroom")
    tool = the_tools(home.hass)[f"{DOMAIN}__zones"]
    before = (await raw_call(home.hass, tool)).data
    assert {row["name"] for row in before["zones"]} == {"Living room", "Bedroom"}
    expose(home.hass, climate_of(home.hass, "entry-bedroom"), False)
    after = (await raw_call(home.hass, tool)).data
    assert [row["name"] for row in after["zones"]] == ["Living room"]
    assert after["zones_not_exposed"] == before["zones_not_exposed"] + 1
    assert_unnamed(after, "bedroom")


@pytest.mark.parametrize("expose_new", [False, True])
async def test_no_call_stores_an_exposure_setting(home: Home, expose_new: bool) -> None:
    await stand(home, TOGETHER)
    hass = home.hass
    await hass.async_block_till_done(wait_background_tasks=True)
    for assistant in (ASSISTANT, ""):
        hass.data[exposed_entities.DATA_EXPOSED_ENTITIES].async_set_expose_new_entities(
            assistant, expose_new
        )
    expose(hass, own_entity(hass, "binary_sensor", "heat_call"))
    registry = er.async_get(hass)

    def stored() -> dict[str, Any]:
        return {
            entry.entity_id: {key: dict(value) for key, value in entry.options.items()}
            for entry in registry.entities.values()
        }

    before = stored()
    tools = the_tools(hass)
    assert zbd_llm.async_get_tools(hass, context(""), llm.LLM_API_ASSIST) is None
    for tool in tools.values():
        for assistant in (ASSISTANT, ""):
            result = await raw_call(hass, tool, assistant=assistant)
            if assistant == ASSISTANT:
                assert result.error is False, result.data
            else:  # nothing of the plugin is exposed to this one
                assert result.data["error"] == "not_exposed"
    assert stored() == before
    # climates are exposed by default, only where new entities are
    zones = (await raw_call(hass, tools[f"{DOMAIN}__zones"])).data
    assert bool(zones["zones"]) is expose_new


@pytest.mark.parametrize("case", ["not_exposed", "disabled"])
async def test_exposure_of_the_plugin_taken_back_ends_every_tool(home: Home, case: str) -> None:
    """A client may keep its list of tools: each call looks again."""
    await stand(home, TOGETHER)
    expose_house(home.hass, "entry-living")
    tools = the_tools(home.hass)
    heat = own_entity(home.hass, "binary_sensor", "heat_call")
    if case == "disabled":
        er.async_get(home.hass).async_update_entity(heat, disabled_by=er.RegistryEntryDisabler.USER)
    else:
        expose(home.hass, heat, False)
    messages: set[str] = set()
    for tool in tools.values():
        result = await raw_call(home.hass, tool)
        assert result.error is True, tool.name
        assert set(result.data) == {"error", "message"}
        assert result.data["error"] == "not_exposed"
        assert_unnamed(result.data, "living", "bedroom")
        messages.add(str(result.data["message"]))
    assert len(messages) == 1
    wrong = await raw_call(home.hass, tools[f"{DOMAIN}__history"], {"hours": -1})
    assert wrong.data["error"] == "invalid_arguments"  # the arguments are checked first
    assert await home.hass.config_entries.async_unload(home.entry.entry_id)
    for tool in tools.values():
        assert (await raw_call(home.hass, tool)).data["error"] == "not_running"


# --- failures -------------------------------------------------------------------------------


@pytest.mark.parametrize("case", ["unloaded", "stopped", "removed"])
async def test_without_a_running_plugin_each_tool_says_so(home: Home, case: str) -> None:
    runtime = await stand(home, TOGETHER)
    expose_house(home.hass, "entry-living")
    tools = the_tools(home.hass)
    if case == "stopped":
        await runtime.async_stop()
    elif case == "unloaded":
        assert await home.hass.config_entries.async_unload(home.entry.entry_id)
    else:
        await home.hass.config_entries.async_remove(home.entry.entry_id)
    await home.hass.async_block_till_done()
    for tool in tools.values():
        result = await raw_call(home.hass, tool)
        assert result.error is True
        assert result.data["error"] == "not_running"
        assert result.data["message"]
    wrong = await raw_call(home.hass, tools[f"{DOMAIN}__history"], {"hours": -1})
    assert wrong.data["error"] == "invalid_arguments"  # the arguments are checked first


async def test_a_builder_that_raises_is_an_error_result_and_logged(
    home: Home, caplog: pytest.LogCaptureFixture
) -> None:
    await stand(home, TOGETHER)
    expose_house(home.hass, "entry-living")
    messages: set[str] = set()
    for number, tool in enumerate(the_tools(home.hass).values()):
        caplog.clear()
        secret = f"no climate.test_entry_quokka_{number}"
        with patch.object(zbd_llm, "vt_zones", side_effect=RuntimeError(secret)):
            result = await raw_call(home.hass, tool)
        assert result.error is True, tool.name
        assert result.data["error"] == "failed"
        assert_unnamed(result.data, "quokka")
        messages.add(str(result.data["message"]))
        assert any(
            record.exc_info is not None
            and record.levelno >= logging.WARNING
            and record.name.endswith(f"{DOMAIN}.llm")
            for record in caplog.records
        ), tool.name
    assert len(messages) == 1  # one fixed message
    assert messages.pop()


async def test_a_hundred_calls_change_nothing(home: Home) -> None:
    house = ROLES
    runtime = await stand(home, house)
    hass = home.hass
    await hass.async_block_till_done(wait_background_tasks=True)
    expose_house(hass, *(zone.uid for zone in house.zones))
    tools = list(the_tools(hass).values())
    assert home.api is not None

    def state_of_the_house() -> Any:
        return (
            list(home.api.asked_at) if home.api is not None else None,
            len(home.boiler.decisions),
            list(home.boiler.commands),
            dict(home.entry.options),
            replace(runtime.settings),
            {s.entity_id: (s.state, dict(s.attributes)) for s in hass.states.async_all()},
            {
                key: (issue.active, issue.dismissed_version)
                for key, issue in ir.async_get(hass).issues.items()
            },
        )

    snapshot = runtime.snapshot
    before = state_of_the_house()
    calls: list[Event] = []

    @callback
    def record(event: Event) -> None:
        calls.append(event)

    hass.bus.async_listen(EVENT_CALL_SERVICE, record)
    with (
        patch.object(ZbdRuntime, "async_evaluate", side_effect=AssertionError("evaluated")) as one,
        patch.object(ZbdRuntime, "_evaluate", side_effect=AssertionError("evaluated")) as two,
    ):
        for number in range(100):
            result = await raw_call(hass, tools[number % len(tools)])
            assert result.error is False, result.data
        await hass.async_block_till_done()
    assert (one.call_count, two.call_count) == (0, 0)
    assert runtime.snapshot is snapshot
    assert calls == []
    assert state_of_the_house() == before


def test_nothing_in_the_package_imports_llm() -> None:
    """The control never depends on ``llm.py``."""
    for path in ROOT.rglob("*.py"):
        if path.name == "llm.py":
            continue
        for line in path.read_text().splitlines():
            stripped = line.strip()
            if not stripped.startswith(("from ", "import ")):
                continue
            assert not stripped.startswith(("from .llm ", "from ..llm ")), (path, line)
            assert f"{DOMAIN}.llm" not in stripped, (path, line)
            if stripped.startswith(("from . import", "from .. import")):
                assert "llm" not in stripped.split("import", 1)[1].replace(",", " ").split()
