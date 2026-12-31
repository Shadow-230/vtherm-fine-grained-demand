"""The two administrator commands of the dashboard's settings page
(``vtherm_zone_boiler_demand/settings`` and ``.../settings/save``): ``settings_api.py`` with Home
Assistant, the fakes of VT and the options flow beside it.

Written from the plan, not from the code. The house is built here from ``tests/vt_fakes.py``; the
questions go through a real websocket connection, so the schema of the commands and Home
Assistant's own check of an administrator stand in the way as they do for the tab. A number that
JSON cannot carry is sent to the command's function directly. What is asserted is what the user is
left with: the pages, the options stored (every refusal leaves them as they were), what the running
plugin judges with, and that a save in the tab and the options flow are never both silently applied.
"""

from __future__ import annotations

import asyncio
import copy
import json
import logging
import math
from collections.abc import Mapping
from datetime import timedelta
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_system import METRIC_SYSTEM, US_CUSTOMARY_SYSTEM
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from custom_components.vtherm_zone_boiler_demand import settings_api
from custom_components.vtherm_zone_boiler_demand.const import DOMAIN
from custom_components.vtherm_zone_boiler_demand.core.params import HouseParams, Way
from custom_components.vtherm_zone_boiler_demand.options import revision
from custom_components.vtherm_zone_boiler_demand.runtime import (
    STORE_KEY,
    STORE_VERSION,
    ZbdRuntime,
)
from custom_components.vtherm_zone_boiler_demand.zones import MANAGER_NAME, ZoneLinkFactory
from tests.flows import default_of, no_percent, relay, selector_text, send, translations
from tests.vt_fakes import (
    THRESHOLD_ENTITIES,
    FakeRuntime,
    RecordingApi,
    add_threshold,
    add_vt_entry,
    central_infos,
    climate_entity,
    decider_api,
    reset_vtherm_api_class,
    set_state,
)

READ = "vtherm_zone_boiler_demand/settings"
SAVE = "vtherm_zone_boiler_demand/settings/save"
PACKAGE = "custom_components.vtherm_zone_boiler_demand"
ENTRY_ID = "settings-entry"
TICK_S = 30
HOUSE = HouseParams()
PUMP = "switch.pump"
OMIT: Any = object()
"""A key of a message the test leaves out."""


@pytest.fixture(autouse=True)
def _fresh_vt_api_class() -> Any:
    reset_vtherm_api_class()
    yield
    reset_vtherm_api_class()


# --- the house ----------------------------------------------------------------------------------


class House:
    """VT's side as fakes, and the plugin's entry set up through Home Assistant beside it."""

    def __init__(
        self,
        hass: HomeAssistant,
        freezer: FrozenDateTimeFactory,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        self.hass = hass
        self.freezer = freezer
        self.api: RecordingApi = decider_api(hass, RecordingApi)
        self.fakes: dict[str, FakeRuntime] = {}
        self.entry = MockConfigEntry(domain=DOMAIN, data={}, entry_id=ENTRY_ID)
        self.entry.add_to_hass(hass)
        self.writes: list[dict[str, Any]] = []
        """Every write to a config entry since the house was built: what it was asked."""
        real = hass.config_entries.async_update_entry

        def spy(entry: Any, **kwargs: Any) -> Any:
            self.writes.append(dict(kwargs))
            return real(entry, **kwargs)

        monkeypatch.setattr(hass.config_entries, "async_update_entry", spy)

    @property
    def boiler(self) -> Any:
        return self.api.boiler

    @property
    def runtime(self) -> ZbdRuntime:
        runtime = self.entry.runtime_data
        assert isinstance(runtime, ZbdRuntime)
        return runtime

    @property
    def options(self) -> dict[str, Any]:
        return copy.deepcopy(dict(self.entry.options))

    def add_zone(
        self,
        uid: str,
        *,
        title: str | None = None,
        counted: bool = True,
        data: dict[str, Any] | None = None,
        **values: Any,
    ) -> FakeRuntime:
        """A thermostat that asks (cold, full demand, valve open) unless ``values`` say not."""
        add_vt_entry(self.hass, uid, counted=counted, title=title or f"Zone {uid}", data=data)
        base: dict[str, Any] = {
            "unique_id": uid,
            "entity_id": climate_entity(uid),
            "entry_infos": central_infos(delay=0, safety_delay_min=60),
            "on_percent": 1.0,
            "is_device_active": True,
            "current_temperature": 19.5,
            "last_temperature_measure": dt_util.utcnow(),
        }
        fake = FakeRuntime(self.hass, **{**base, **values})
        self.fakes[uid] = fake
        set_state(self.hass, climate_entity(uid), "heat")
        factory = self.api.get_feature_manager(MANAGER_NAME) or ZoneLinkFactory(self.hass)
        factory.create(fake)
        return fake

    def vt_power(self, state: str, unit: str = "W") -> None:
        """VT's own power threshold of its central boiler."""
        add_threshold(self.hass, "power", None)
        set_state(self.hass, THRESHOLD_ENTITIES["power"], state, unit_of_measurement=unit)

    async def setup(self, options: dict[str, Any] | None = None) -> ZbdRuntime:
        if options is not None:
            self.hass.config_entries.async_update_entry(self.entry, options=options)
        assert await self.hass.config_entries.async_setup(self.entry.entry_id)
        await self.hass.async_block_till_done(wait_background_tasks=True)
        assert self.entry.state is ConfigEntryState.LOADED
        return self.runtime

    async def advance(self, seconds: float, step: float = TICK_S) -> None:
        left = seconds
        while left > 0:
            part = min(step, left)
            self.freezer.tick(timedelta(seconds=part))
            for fake in self.fakes.values():
                fake.last_temperature_measure = dt_util.utcnow()
            async_fire_time_changed(self.hass, dt_util.utcnow())
            await self.hass.async_block_till_done()
            left -= part

    async def asked_by_vt(self) -> None:
        self.boiler.decide()
        await self.hass.async_block_till_done()

    async def settle(self) -> None:
        await self.advance(120)
        await self.asked_by_vt()
        await self.advance(60)

    async def stop(self) -> None:
        if self.entry.state is ConfigEntryState.LOADED:
            await self.hass.config_entries.async_unload(self.entry.entry_id)

    def mark(self) -> tuple[dict[str, Any], int]:
        """The options and the number of writes now, to compare with later."""
        return self.options, len(self.writes)

    def assert_untouched(self, mark: tuple[dict[str, Any], int]) -> None:
        """Nothing was stored since ``mark``: the options as they were, no write at all."""
        options, writes = mark
        assert self.options == options
        assert self.writes[writes:] == []


@pytest.fixture
async def house(
    hass: HomeAssistant,
    hass_storage: dict[str, Any],
    freezer: FrozenDateTimeFactory,
    monkeypatch: pytest.MonkeyPatch,
) -> Any:
    freezer.move_to("2026-12-18 12:00:00+00:00")
    built = House(hass, freezer, monkeypatch)
    yield built
    await built.stop()


async def running(
    house: House, options: dict[str, Any] | None = None, *, data: dict[str, Any] | None = None
) -> ZbdRuntime:
    """One cold zone that asks (``z1``), and the plugin's entry set up."""
    house.add_zone("z1", data=data)
    return await house.setup(options)


# --- the commands ---------------------------------------------------------------------------------


class Tab:
    """What the dashboard's page does: reads the settings, saves a page with the revision
    of what it read last. Every question opens a new connection."""

    def __init__(self, house: House, connect: Any) -> None:
        self.house = house
        self._connect = connect
        self.token: str | None = None
        """The access token of another user than the default (an administrator)."""
        self.view: dict[str, Any] = {}

    async def reply(self, message: dict[str, Any]) -> dict[str, Any]:
        hass = self.house.hass
        if self.token is None:
            client = await self._connect(hass)
        else:
            client = await self._connect(hass, access_token=self.token)
        await client.send_json_auto_id(message)
        reply: dict[str, Any] = await client.receive_json()
        return reply

    async def read(self, **extra: Any) -> dict[str, Any]:
        reply = await self.reply({"type": READ, **extra})
        assert reply["success"] is True, reply
        self.view = reply["result"]
        return self.view

    def message(self, page: str, values: Any, /, **extra: Any) -> dict[str, Any]:
        message: dict[str, Any] = {
            "type": SAVE,
            "revision": self.view["revision"],
            "page": page,
            "values": values,
        }
        message.update(extra)
        return {key: value for key, value in message.items() if value is not OMIT}

    async def save(self, page: str, values: Any, /, **extra: Any) -> dict[str, Any]:
        """The raw reply to a save made from the last view."""
        return await self.reply(self.message(page, values, **extra))

    async def ok(self, page: str, values: Any, /, **extra: Any) -> dict[str, Any]:
        """A save that is stored: the result; the next saves are made from the view it returns."""
        reply = await self.save(page, values, **extra)
        assert reply["success"] is True, reply
        result: dict[str, Any] = reply["result"]
        assert result["saved"] is True, result
        self.view = result["view"]
        return result

    async def errors(self, page: str, values: Any, /, **extra: Any) -> dict[str, str]:
        """A save that is refused with the texts of its errors, nothing stored."""
        reply = await self.save(page, values, **extra)
        assert reply["success"] is True, reply
        result = reply["result"]
        assert result["saved"] is False, result
        assert set(result) == {"saved", "errors"}
        errors: dict[str, str] = result["errors"]
        assert errors
        assert all(isinstance(text, str) and text for text in errors.values()), errors
        return errors

    async def failure(self, page: str, values: Any, /, **extra: Any) -> dict[str, Any]:
        """A save that is refused with an error code."""
        reply = await self.save(page, values, **extra)
        assert reply["success"] is False, reply
        error: dict[str, Any] = reply["error"]
        assert isinstance(error["message"], str)
        assert error["message"]
        return error


@pytest.fixture
def tab(house: House, hass_ws_client: Any) -> Tab:
    return Tab(house, hass_ws_client)


class Direct:
    """A save made past the websocket's schema (so JSON need not carry the value): the command's
    function called with a connection that records its answers. For NaN, infinity and an integer
    beyond every float; an administrator."""

    def __init__(self, house: House) -> None:
        self.house = house
        self.results: list[Any] = []
        self.errors: list[tuple[str, str]] = []
        self.exceptions: list[BaseException] = []

    async def save(self, view: Mapping[str, Any], page: str, values: Mapping[str, Any]) -> Any:
        connection = SimpleNamespace(
            user=SimpleNamespace(is_admin=True),
            send_result=lambda _id, result: self.results.append(result),
            send_error=lambda _id, code, message: self.errors.append((code, message)),
            async_handle_exception=lambda _msg, err: self.exceptions.append(err),
        )
        message = {
            "id": 1,
            "type": SAVE,
            "revision": view["revision"],
            "page": page,
            "values": dict(values),
        }
        settings_api.ws_settings_save(self.house.hass, connection, message)  # type: ignore[arg-type]
        await self.house.hass.async_block_till_done(wait_background_tasks=True)
        assert self.exceptions == []
        assert self.errors == []
        assert len(self.results) == 1
        return self.results.pop()


# --- reading the answer ---------------------------------------------------------------------------


def page_of(view: Mapping[str, Any], page_id: str) -> dict[str, Any]:
    found = [page for page in view["pages"] if page["id"] == page_id]
    assert len(found) == 1, (page_id, [page["id"] for page in view["pages"]])
    result: dict[str, Any] = found[0]
    return result


def fields_of(view: Mapping[str, Any], page_id: str) -> dict[str, dict[str, Any]]:
    return {
        item["key"]: item
        for section in page_of(view, page_id)["sections"]
        for item in section["fields"]
    }


def values_of(view: Mapping[str, Any], page_id: str) -> dict[str, Any]:
    """What the page would send back untouched: the shown fields, the entities apart."""
    fields = fields_of(view, page_id)
    values = {key: item["value"] for key, item in fields.items()}

    def holds(case: list[dict[str, Any]]) -> bool:
        return all(values.get(c["field"]) == c["value"] for c in case)

    return {
        key: value
        for key, value in values.items()
        if key not in ("pump_entity", "held_off_entity")
        and (
            holds(fields[key]["when"])
            or (bool(fields[key]["or_when"]) and holds(fields[key]["or_when"]))
        )
    }


def when(item: Mapping[str, Any], name: str = "when") -> set[tuple[str, object]]:
    return {(c["field"], c["value"]) for c in item[name]}


# --- reading ------------------------------------------------------------------------------------


async def test_the_view_has_the_home_page_and_the_zones_page(house: House, tab: Tab) -> None:
    house.add_zone("z1", title="Hall")
    house.add_zone("z2", title="Attic", counted=False)
    await house.setup({})
    view = await tab.read()
    assert [page["id"] for page in view["pages"]] == ["home", "zones"]
    assert "level" not in view
    assert view["unit"] == "°C"
    assert [section["id"] for section in page_of(view, "home")["sections"]] == [
        "temperature",
        "power",
        "common",
    ]
    assert "held_off_entity" not in fields_of(view, "home")  # nothing picked, nothing to show
    [section] = page_of(view, "zones")["sections"]
    assert (section["id"], section["name"]) == ("z1", "Hall")
    # the two choices of a way's own may wait until a way is stored
    assert set(fields_of(view, "zones")) - {"z1.limit_by", "z1.start_by"} == {
        f"z1.{key}" for key in ("way", "may_call", "own_k", "own_w", "keep")
    }
    assert not {"limit_pct", "end_pct"} & set(fields_of(view, "home"))


@pytest.mark.parametrize("language", ["en", "pl"])
@pytest.mark.parametrize("units", [METRIC_SYSTEM, US_CUSTOMARY_SYSTEM], ids=["metric", "us"])
async def test_the_panel_asks_the_hysteresis_in_watts_in_a_section_of_its_own(
    house: House, tab: Tab, hass: HomeAssistant, language: str, units: Any
) -> None:
    hass.config.units = units
    house.vt_power("350")
    await running(house, {"house": {"hysteresis_w": 80.0}})
    [section] = [
        part
        for part in page_of(await tab.read(language=language), "home")["sections"]
        if part["id"] == "power"
    ]
    told = translations(language)["options"]["step"]["home"]["sections"]["power"]
    assert section["name"] == told["name"]
    note = selector_text("threshold_note", "set", language, power="350 W")
    assert section["description"] == told["description"].replace("{threshold_note}", note)
    [field] = section["fields"]
    assert (field["key"], field["value"]) == ("hysteresis_w", 80)
    assert (field["when"], field["or_when"]) == ([], [])
    assert field["name"] == told["data"]["hysteresis_w"]
    assert field["description"] == told["data_description"]["hysteresis_w"]
    config = field["selector"]["number"]
    assert (config["unit_of_measurement"], config["step"], config["mode"]) == ("W", 10, "box")


async def test_no_way_is_preselected_in_the_panel(house: House, tab: Tab) -> None:
    house.add_zone("z1")
    house.add_zone("z2", data=no_percent())
    await house.setup({})
    fields = fields_of(await tab.read(), "zones")
    for uid in ("z1", "z2"):
        assert fields[f"{uid}.way"]["value"] is None, uid


@pytest.mark.parametrize("way", ["temperature", "percent"])
async def test_the_panels_fields_carry_the_forms_conditions(
    house: House, tab: Tab, way: str
) -> None:
    await running(house, {"zones": {"z1": {"way": way}}})
    view = await tab.read()
    zones = fields_of(view, "zones")
    assert when(zones["z1.limit_by"]) == {("z1.way", "temperature")}
    assert when(zones["z1.own_k"]) == {("z1.way", "temperature"), ("z1.limit_by", "value")}
    assert when(zones["z1.may_call"]) == {("z1.way", "temperature")}
    assert when(zones["z1.start_by"]) == {("z1.way", "percent")}
    assert when(zones["z1.own_w"]) == {("z1.way", "percent"), ("z1.start_by", "alone_from")}
    keys = [item["key"] for s in page_of(view, "zones")["sections"] for item in s["fields"]]
    assert len(keys) == len(set(keys))  # each field once
    keep = zones["z1.keep"]
    assert when(keep) == {("z1.way", "temperature"), ("z1.may_call", False)}
    assert when(keep, "or_when") == {("z1.way", "percent"), ("z1.start_by", "helps")}
    for key, item in (*zones.items(), *fields_of(view, "home").items()):
        assert key == "z1.keep" or item["or_when"] == [], key
    assert when(zones["z1.way"]) == set()
    assert zones["z1.limit_by"]["value"] == "auto"
    assert zones["z1.start_by"]["value"] == (None if way == "temperature" else "together")
    assert zones["z1.keep"]["value"] == "while_cold"  # a hidden field is sent with its value
    home = fields_of(view, "home")
    assert "overrun_by" not in home
    assert "pump_entity" not in home
    assert when(home["overrun_min"]) == set()


@pytest.mark.parametrize(
    ("way", "key", "other"),
    [
        ("temperature", "z1.limit_by", "z1.start_by"),
        ("percent", "z1.start_by", "z1.limit_by"),
    ],
)
async def test_the_choice_of_a_limit_is_the_ways_own(
    house: House, tab: Tab, way: str, key: str, other: str
) -> None:
    """Negative: without a way, and with the other way, the choice is no answer to give."""
    await running(house)
    await tab.read()
    unknown = translations("en")["selector"]["settings_error"]["options"]["unknown_field"]
    answer = {"z1.limit_by": "value", "z1.start_by": "helps"}

    async def refused(name: str) -> None:
        mark = house.mark()
        errors = await tab.errors("zones", {name: answer[name]})
        assert set(errors) == {name}
        assert errors[name].startswith(unknown.split("{")[0])
        house.assert_untouched(mark)

    for name in (key, other):
        await refused(name)
    chosen = {"z1.start_by": "together"} if way == "percent" else {}
    await tab.ok("zones", {"z1.way": way, **chosen})
    stands = "together" if way == "percent" else "auto"
    assert fields_of(tab.view, "zones")[key]["value"] == stands
    await refused(other)


async def test_a_way_by_power_is_not_saved_until_its_start_is_chosen(
    house: House, tab: Tab
) -> None:
    await running(house)
    await tab.read()
    mark = house.mark()
    errors = await tab.errors("zones", {"z1.way": "percent"})
    assert set(errors) == {"z1.start_by"}
    text = translations("en")["options"]["error"]["not_chosen"]
    assert errors["z1.start_by"].startswith(text.split("{")[0])
    assert "{" not in errors["z1.start_by"]
    house.assert_untouched(mark)


@pytest.mark.parametrize(
    ("chosen", "stands"),
    [
        ({"z1.way": "percent", "z1.start_by": "helps"}, True),
        ({"z1.way": "temperature", "z1.may_call": False}, True),
        ({"z1.way": "percent", "z1.start_by": "together"}, False),
        ({"z1.way": "temperature"}, False),
    ],
    ids=["helps", "may-not-call", "together", "may-call"],
)
async def test_when_to_keep_a_call_is_asked_of_a_zone_that_never_calls_alone(
    house: House, tab: Tab, chosen: dict[str, Any], stands: bool
) -> None:
    """Either of the two cases asks it (``when`` or ``or_when``); elsewhere it is no answer."""
    await running(house)
    await tab.read()
    answers = {**chosen, "z1.keep": "never"}
    if stands:
        await tab.ok("zones", answers)
        assert house.options["zones"]["z1"]["keep"] == "never"
        return
    mark = house.mark()
    assert set(await tab.errors("zones", answers)) == {"z1.keep"}
    house.assert_untouched(mark)


async def test_stored_watts_that_became_odd_block_no_other_save_in_the_tab(
    house: House, tab: Tab
) -> None:
    """VT's power and threshold changed after a zone was saved: its watts stand as they are, and
    the home page and another zone are saved all the same."""
    odd = {"way": "percent", "start_by": "alone_from", "own_w": 900}
    house.vt_power("400")
    house.add_zone("z1", data=relay(500))
    house.add_zone("z2", data=relay(1000))
    await house.setup({"zones": {"z1": odd}})
    await tab.read()
    await tab.ok("zones", {"z2.way": "percent", "z2.start_by": "together"})
    await tab.ok("home", {"limit_k": 0.3})
    assert house.options["zones"]["z1"] == odd
    errors = await tab.errors("zones", {"z1.own_w": 901})  # its own page is judged
    assert set(errors) == {"z1.own_w"}


async def test_a_way_by_power_and_its_watts_are_saved_together(house: House, tab: Tab) -> None:
    await running(house)
    await tab.read()
    answers = {"z1.way": "percent", "z1.start_by": "alone_from", "z1.own_w": 300}
    await tab.ok("zones", answers)
    record = {"way": "percent", "start_by": "alone_from", "own_w": 300}
    assert house.options == {"zones": {"z1": record}}
    fields = fields_of(tab.view, "zones")
    assert (fields["z1.start_by"]["value"], fields["z1.own_w"]["value"]) == ("alone_from", 300)
    await tab.ok("zones", {"z1.start_by": "helps"})  # its watts have no say any more
    assert house.options == {"zones": {"z1": {"way": "percent", "start_by": "helps"}}}


@pytest.mark.parametrize(
    ("power", "threshold", "code", "named"),
    [
        (1000, "400", "reaches", {"power": "1000 W", "threshold": "400 W"}),
        (500, "1000", "never", {"power": "500 W", "threshold": "1000 W"}),
        (1000, "0", "off", {}),
        (1, "1000", "no_power", {}),
        (1000, "unavailable", "unknown", {}),
        (1000, "nan", "unknown", {}),
    ],
)
async def test_the_panel_says_whether_a_zone_by_power_can_start_the_boiler_alone(
    house: House, tab: Tab, power: int, threshold: str, code: str, named: dict[str, str]
) -> None:
    house.vt_power(threshold)
    await running(house, {"zones": {"z1": {"way": "percent"}}}, data=relay(power))
    fields = fields_of(await tab.read(), "zones")
    assert selector_text("alone", code, **named) in fields["z1.start_by"]["description"]


@pytest.mark.parametrize(
    ("state", "unit", "code", "named"),
    [
        ("1.5", "kW", "set", {"power": "1500 W"}),
        ("0", "W", "off", {}),
        ("unavailable", "W", "unknown", {}),
        ("1500", "MW", "unknown", {}),
    ],
)
async def test_the_panels_home_page_says_vts_power_threshold(
    house: House, tab: Tab, state: str, unit: str, code: str, named: dict[str, str]
) -> None:
    house.vt_power(state, unit)
    await running(house)
    home, _zone = threshold_lines(await tab.read())
    assert selector_text("threshold_note", code, **named) in home


def threshold_lines(view: Mapping[str, Any]) -> tuple[str, str]:
    """Where the panel speaks of VT's power threshold: the home's section by power, and the zone's
    field."""
    sections = {section["id"]: section for section in page_of(view, "home")["sections"]}
    description = sections["power"]["description"]
    return description, fields_of(view, "zones")["z1.start_by"]["description"]


async def test_the_panel_says_the_threshold_the_plugin_goes_by_while_its_unit_alone_changed(
    house: House, tab: Tab
) -> None:
    """1.5 kW is shown by VT as 1.5 W while the home's power sensor is missing."""
    house.vt_power("1.5", "kW")
    await running(house, {"zones": {"z1": {"way": "percent"}}}, data=relay(2000))
    kept = {"power": "2000 W", "threshold": "1500 W"}
    for state, unit in (("1.5", "kW"), ("1.5", "W")):
        house.vt_power(state, unit)
        await house.advance(60)
        home, zone = threshold_lines(await tab.read())
        assert selector_text("threshold_note", "set", power="1500 W") in home, unit
        assert selector_text("alone", "reaches", **kept) in zone, unit
    house.vt_power("1000", "W")  # another number is said at once, before the next evaluation
    home, zone = threshold_lines(await tab.read())
    assert selector_text("threshold_note", "set", power="1000 W") in home
    assert selector_text("alone", "reaches", power="2000 W", threshold="1000 W") in zone


@pytest.mark.parametrize(
    ("number", "first", "then", "power", "before", "after"),
    [
        ("1.5", "W", "kW", 2000, "2 W", 1500),  # whole watts
        ("1.5", "W", "kW", 1000, "2 W", 1500),
        ("500", "kW", "W", 500, "500000 W", 500),
        ("500", "kW", "W", 499, "500000 W", 500_000),
    ],
    ids=["too-small-for-any-zone", "out-of-reach-too", "only-the-smaller-in-reach", "neither"],
)
async def test_the_panel_says_the_reading_that_holds_once_the_unit_alone_changed(
    house: House, tab: Tab, number: str, first: str, then: str, power: int, before: str, after: int
) -> None:
    """The plugin started while VT showed its number in the other unit. The panel says at once what
    the next evaluation goes by, and the same after it."""
    house.vt_power(number, first)
    runtime = await running(house, {"zones": {"z1": {"way": "percent"}}}, data=relay(power))
    home, _zone = threshold_lines(await tab.read())
    assert selector_text("threshold_note", "set", power=before) in home
    house.vt_power(number, then)
    for _ in range(2):
        home, zone = threshold_lines(await tab.read())
        assert selector_text("threshold_note", "set", power=f"{after} W") in home
        assert f"{after} W" in zone
        await house.advance(60)
    assert runtime.snapshot is not None
    assert runtime.snapshot.threshold_w == float(after)


@pytest.mark.parametrize(
    ("state", "unit"), [("unavailable", "kW"), ("nan", "kW"), ("1.5", "MW")], ids=repr
)
async def test_the_panel_says_a_threshold_not_readable_now_is_that_and_never_off(
    house: House, tab: Tab, state: str, unit: str
) -> None:
    """The running plugin goes on by the last one; the panel says what VT shows now."""
    house.vt_power("1.5", "kW")
    runtime = await running(house, {"zones": {"z1": {"way": "percent"}}}, data=relay(2000))
    house.vt_power(state, unit)
    await house.advance(60)
    assert runtime.snapshot is not None
    assert runtime.snapshot.threshold_w == 1500.0
    home, zone = threshold_lines(await tab.read())
    for kind, text in (("threshold_note", home), ("alone", zone)):
        assert selector_text(kind, "unknown") in text
        assert selector_text(kind, "off") not in text
    assert selector_text("threshold_note", "set", power="1500 W") not in home
    for code in ("reaches", "never"):
        said = selector_text("alone", code, power="2000 W", threshold="1500 W")
        assert said not in zone, code


@pytest.mark.parametrize(
    ("watts", "code", "named"),
    [
        (0, "out_of_range", "1 W"),
        (1001, "own_too_high", "1000"),
        (500, "own_needless", "500"),
        (900, "own_needless", "500"),
    ],
)
async def test_the_panel_refuses_watts_that_do_not_fit_the_zone_or_the_threshold(
    house: House, tab: Tab, watts: int, code: str, named: str
) -> None:
    house.vt_power("500")
    await running(house, data=relay(1000))
    await tab.read()
    mark = house.mark()
    answers = {"z1.way": "percent", "z1.start_by": "alone_from", "z1.own_w": watts}
    errors = await tab.errors("zones", answers)
    assert set(errors) == {"z1.own_w"}
    text = translations("en")["options"]["error"][code]
    assert errors["z1.own_w"].startswith(text.split("{")[0])
    assert named in errors["z1.own_w"]
    assert "{" not in errors["z1.own_w"]
    house.assert_untouched(mark)


@pytest.mark.parametrize("pump", [False, True], ids=["minutes", "pump"])
async def test_the_overruns_own_text_stands_before_its_field(
    house: House, tab: Tab, pump: bool
) -> None:
    await running(house, {"heat": {"pump_entity_id": PUMP}} if pump else {})
    home = fields_of(await tab.read(), "home")
    section = translations("en")["options"]["step"]["home"]["sections"]["common"]
    text = section["data_description"]["overrun_by"].split("{")[0].strip()
    assert text
    assert home["pump_entity" if pump else "overrun_min"]["description"].startswith(text)


@pytest.mark.parametrize(
    ("way", "by", "choice", "key"),
    [
        ("temperature", "z1.limit_by", "value", "z1.own_k"),
        ("percent", "z1.start_by", "alone_from", "z1.own_w"),
    ],
)
async def test_an_own_limit_sent_with_no_number_is_refused_at_its_field(
    house: House, tab: Tab, way: str, by: str, choice: str, key: str
) -> None:
    await running(house, {"zones": {"z1": {"way": way}}})
    await tab.read()
    mark = house.mark()
    errors = await tab.errors("zones", {by: choice, key: None})
    assert set(errors) == {key}
    out_of_range = translations("en")["options"]["error"]["out_of_range"]
    assert errors[key].startswith(out_of_range.split("{")[0])
    house.assert_untouched(mark)


async def test_a_picked_entity_that_holds_the_heating_off_is_shown_and_kept(
    house: House, tab: Tab
) -> None:
    stored = {"held_off": {"entity_id": "input_boolean.heating_off"}}
    set_state(house.hass, "input_boolean.heating_off", "off", friendly_name="Boiler hold")
    await running(house, stored)
    view = await tab.read()
    assert [section["id"] for section in page_of(view, "home")["sections"]] == [
        "temperature",
        "power",
        "held_off",
        "common",
    ]
    row = fields_of(view, "home")["held_off_entity"]
    assert (row["value"], row["selector"]) == ("Boiler hold", {"entity": {}})
    errors = await tab.errors("home", {"held_off_entity": None})
    assert "held_off_entity" in errors
    await tab.ok("home", {"limit_k": 0.3})
    assert house.options == {"house": {"limit_k": 0.3}, **stored}


async def test_with_a_stored_pump_the_panel_has_the_pump_alone(house: House, tab: Tab) -> None:
    await running(house, {"heat": {"pump_entity_id": PUMP}})
    home = fields_of(await tab.read(), "home")
    assert "pump_entity" in home
    assert "overrun_min" not in home
    assert "overrun_by" not in home


@pytest.mark.parametrize("language", ["en", "pl"])
@pytest.mark.parametrize("threshold", ["1500", "500", "0", "unavailable"])
async def test_the_texts_are_the_options_flows_without_placeholders(
    house: House, tab: Tab, language: str, threshold: str
) -> None:
    house.vt_power(threshold)
    await running(house, {"zones": {"z1": {"way": "percent"}}}, data=relay())
    view = await tab.read(language=language)
    steps = translations(language)["options"]["step"]
    assert page_of(view, "home")["title"] == steps["home"]["title"]
    assert page_of(view, "zones")["title"] == steps["zones"]["title"]
    texts = json.dumps(view, ensure_ascii=False)
    names = ("half", "auto", "way_note", "relay_note", "relay_note_w", "note", "power_note")
    for name in (*names, "threshold_note", "alone", "power", "threshold", "pictures", "limit"):
        assert "{" + name + "}" not in texts, (language, name)


async def test_reading_stores_nothing(house: House, tab: Tab) -> None:
    await running(house)
    mark = house.mark()
    first = await tab.read()
    for _ in range(5):
        assert await tab.read() == first
    house.assert_untouched(mark)


async def test_in_fahrenheit_the_differences_have_no_offset(
    house: House, tab: Tab, hass: HomeAssistant
) -> None:
    hass.config.units = US_CUSTOMARY_SYSTEM
    await running(house, {"house": {"limit_k": 0.2}})
    home = fields_of(await tab.read(), "home")
    assert home["limit_k"]["value"] == 0.36
    assert home["end_k"]["value"] == round(HOUSE.end_k * 1.8, 2)


# --- saving ---------------------------------------------------------------------------------------


async def test_a_saved_way_decides_the_next_evaluation(house: House, tab: Tab) -> None:
    runtime = await running(house)
    await tab.read()
    registrations = house.api.calls.count("register")
    await house.settle()
    assert house.boiler.is_on is False  # nobody has chosen: the zone has no say
    await tab.ok("zones", {"z1.way": "temperature"})
    assert house.runtime.settings.zone_of("z1").way is Way.TEMPERATURE
    await house.settle()
    assert house.boiler.is_on is True
    assert house.entry.runtime_data is runtime
    assert house.api.calls.count("register") == registrations


async def test_a_zone_by_power_without_a_threshold_calls_only_from_watts_saved(
    house: House, tab: Tab
) -> None:
    """VT's power threshold is off, the zone asks for everything: by itself it cannot start the
    boiler; from the moment its own watts are saved it does."""
    house.vt_power("0")
    await running(house, data=relay(1000))
    await tab.read()
    await tab.ok("zones", {"z1.way": "percent", "z1.start_by": "together"})
    await house.settle()
    assert house.boiler.is_on is False
    await tab.ok("zones", {"z1.start_by": "alone_from", "z1.own_w": 300})
    await house.settle()
    assert house.boiler.is_on is True


async def test_watts_of_a_small_part_of_a_zones_power_are_saved(house: House, tab: Tab) -> None:
    """From 1 W: no least share of the zone's power stands in the way."""
    house.vt_power("500")
    await running(house, data=relay(20_000))
    await tab.read()
    for watts in (1, 499):
        answers = {"z1.way": "percent", "z1.start_by": "alone_from", "z1.own_w": watts}
        await tab.ok("zones", answers)
        assert house.options["zones"]["z1"]["own_w"] == watts
        assert house.runtime.settings.zone_of("z1").own == watts


async def test_a_hysteresis_is_saved_applied_at_once_and_not_stored_at_its_default(
    house: House, tab: Tab
) -> None:
    runtime = await running(house)
    await tab.read()
    assert fields_of(tab.view, "home")["hysteresis_w"]["value"] == HOUSE.hysteresis_w
    for watts in (0, 5000, 120):
        await tab.ok("home", {"hysteresis_w": watts})
        assert house.options == {"house": {"hysteresis_w": watts}}
        assert fields_of(tab.view, "home")["hysteresis_w"]["value"] == watts
        assert runtime.settings.house == HouseParams(hysteresis_w=watts)
    await tab.ok("home", {"hysteresis_w": HOUSE.hysteresis_w})
    assert house.options == {}
    assert runtime.settings.house == HOUSE


@pytest.mark.parametrize(("watts", "goes_on"), [(100, True), (0, False)])
async def test_the_hysteresis_saved_says_whether_a_call_by_power_goes_on_under_the_threshold(
    house: House, tab: Tab, watts: int, goes_on: bool
) -> None:
    house.vt_power("500")
    await running(house, {"zones": {"z1": {"way": "percent"}}}, data=relay(1000))
    await tab.read()
    await tab.ok("home", {"hysteresis_w": watts})
    await house.settle()
    assert house.boiler.is_on is True
    house.fakes["z1"].on_percent = 0.45  # 450 W, under the 500 W it started at
    await house.settle()
    assert house.boiler.is_on is goes_on


async def test_a_page_of_zones_saves_only_the_changed_ones(house: House, tab: Tab) -> None:
    house.add_zone("z1")
    house.add_zone("z2", data=no_percent())
    lost = {"way": "percent", "start_by": "alone_from", "own_w": 400}
    gone = {"way": "temperature"}
    await house.setup({"zones": {"z2": lost, "gone": gone}})
    view = await tab.read()
    values = values_of(view, "zones")
    values["z1.way"] = "temperature"
    await tab.ok("zones", values)
    assert house.options["zones"] == {"z1": {"way": "temperature"}, "z2": lost, "gone": gone}


async def test_a_zone_page_saved_unchanged_stores_no_way(house: House, tab: Tab) -> None:
    await running(house)
    await tab.read()
    await tab.ok("zones", {})
    assert "zones" not in house.options


@pytest.mark.parametrize(
    ("stored", "minutes"),
    [({"pump_entity_id": PUMP}, None), ({"overrun_s": 120.0}, 4)],
    ids=["pump", "minutes"],
)
async def test_the_panel_leaves_what_it_cannot_ask(
    house: House, tab: Tab, stored: dict[str, Any], minutes: int | None
) -> None:
    await running(house, {"heat": dict(stored)})
    await tab.read()
    await tab.ok("home", {"limit_k": 0.3})
    assert house.options == {"house": {"limit_k": 0.3}, "heat": stored}
    if minutes is not None:
        await tab.ok("home", {"overrun_min": minutes})
        assert house.options["heat"] == {"overrun_s": minutes * 60.0}


@pytest.mark.parametrize(
    ("page", "values", "key"),
    [
        *(
            (
                "zones",
                {"z1.way": "percent", "z1.start_by": "alone_from", "z1.own_w": watts},
                "z1.own_w",
            )
            for watts in (0, -5, 2e7)
        ),
        ("zones", {"z1.way": "percent"}, "z1.start_by"),
        ("zones", {"z1.way": "percent", "z1.start_by": "sometimes"}, "z1.start_by"),
        (
            "zones",
            {"z1.way": "percent", "z1.start_by": "together", "z1.own_w": 300},
            "z1.own_w",
        ),
        (
            "zones",
            {"z1.way": "percent", "z1.start_by": "helps", "z1.may_call": False},
            "z1.may_call",
        ),
        (
            "zones",
            {"z1.way": "percent", "z1.start_by": "together", "z1.limit_by": "value"},
            "z1.limit_by",
        ),
        ("zones", {"z1.way": "temperature", "z1.start_by": "helps"}, "z1.start_by"),
        (
            "zones",
            {"z1.way": "temperature", "z1.limit_by": "value", "z1.own_k": 2.1},
            "z1.own_k",
        ),
        ("zones", {"z1.way": "both"}, "z1.way"),
        ("zones", {"z1.may_call": 1}, "z1.may_call"),
        ("zones", {"z1.own_k": 0.5}, "z1.own_k"),
        ("zones", {"nowhere.way": "percent"}, "nowhere.way"),
        ("zones", {"way": "percent"}, "way"),
        ("home", {"limit_k": "0.3"}, "limit_k"),
        ("home", {"limit_k": 2.05}, "limit_k"),
        ("home", {"hysteresis_w": -1}, "hysteresis_w"),
        ("home", {"hysteresis_w": 5001}, "hysteresis_w"),
        ("home", {"hysteresis_w": "50"}, "hysteresis_w"),
        ("home", {"hysteresis_w": True}, "hysteresis_w"),
        ("home", {"hysteresis_w": None}, "hysteresis_w"),
        ("home", {"limit_pct": 15}, "limit_pct"),
        ("home", {"end_pct": 5}, "end_pct"),
        ("home", {"pump_entity": PUMP}, "pump_entity"),
        ("home", {"held_off_entity": "binary_sensor.boiler_hold"}, "held_off_entity"),
        ("home", {"held_off_entity": None}, "held_off_entity"),
        ("home", {"overrun_by": "entity"}, "overrun_by"),
        ("home", {"call_on": 2}, "call_on"),
    ],
)
async def test_a_refusal_stands_at_the_field_and_nothing_is_stored(
    house: House, tab: Tab, page: str, values: dict[str, Any], key: str
) -> None:
    await running(house)
    await tab.read()
    mark = house.mark()
    errors = await tab.errors(page, values)
    assert key in errors, errors
    assert all("{" not in text for text in errors.values()), errors
    house.assert_untouched(mark)


async def test_the_homes_former_settings_by_per_cent_go_with_the_next_save(
    house: House, tab: Tab
) -> None:
    await running(house, {"house": {"limit_pct": 0.4, "end_pct": 0.2, "limit_k": 0.3}})
    assert not {"limit_pct", "end_pct"} & set(fields_of(await tab.read(), "home"))
    await tab.ok("home", {"lasts_min": 3})
    assert house.options == {"house": {"limit_k": 0.3, "lasts_s": 180.0}}


@pytest.mark.parametrize("bad", [math.nan, math.inf, 10**400], ids=["nan", "inf", "huge"])
@pytest.mark.parametrize("key", ["limit_k", "hysteresis_w"])
async def test_a_number_json_cannot_carry_is_refused(
    house: House, tab: Tab, key: str, bad: Any
) -> None:
    await running(house)
    view = await tab.read()
    mark = house.mark()
    result = await Direct(house).save(view, "home", {key: bad})
    assert result["saved"] is False
    assert set(result["errors"]) == {key}
    house.assert_untouched(mark)


@pytest.mark.parametrize("page", ["general", "when", "zone", "", "advanced_heat"])
async def test_a_page_that_does_not_exist_is_refused(house: House, tab: Tab, page: str) -> None:
    await running(house)
    await tab.read()
    mark = house.mark()
    assert (await tab.failure(page, {}))["code"] == "bad_page"
    house.assert_untouched(mark)


@pytest.mark.parametrize("change", ["added", "removed", "percentage"])
async def test_a_page_for_other_zones_is_refused_as_changed(
    house: House, tab: Tab, change: str
) -> None:
    await running(house)
    await tab.read()
    entry = house.hass.config_entries.async_get_entry("z1")
    assert entry is not None
    if change == "added":
        house.add_zone("z2")
    elif change == "removed":
        await house.hass.config_entries.async_remove("z1")
    else:
        house.hass.config_entries.async_update_entry(entry, data={**entry.data, **no_percent()})
    mark = house.mark()
    assert (await tab.failure("zones", {"z1.way": "percent"}))["code"] == "changed"
    house.assert_untouched(mark)


# --- who may ask, and when the plugin is not there ----------------------------------------------


async def test_a_user_who_is_no_administrator_may_neither_read_nor_save(
    house: House, tab: Tab, hass_read_only_access_token: str
) -> None:
    await running(house, {})
    view = await tab.read()
    mark = house.mark()
    tab.token = hass_read_only_access_token
    for message in (
        {"type": READ},
        tab.message("home", {"lasts_min": 9}),
        tab.message("zones", {"z1.way": "percent"}),
        tab.message("nowhere", {}),
    ):
        reply = await tab.reply(message)
        assert reply["success"] is False, message
        assert reply["error"]["code"] == "unauthorized"
        assert "result" not in reply
    house.assert_untouched(mark)
    tab.token = None
    assert await tab.read() == view


async def test_the_options_are_closed_to_a_user_who_is_no_administrator_as_the_tab_is(
    house: House,
    tab: Tab,
    hass_client: Any,
    hass_read_only_access_token: str,
) -> None:
    """Home Assistant's own rule for the options flow, beside the tab's: nothing is stored."""
    await running(house)
    await tab.read()  # a websocket connection sets the web server up
    assert await async_setup_component(house.hass, "config", {})
    mark = house.mark()
    client = await hass_client(hass_read_only_access_token)
    response = await client.post(
        "/api/config/config_entries/options/flow", json={"handler": house.entry.entry_id}
    )
    assert response.status == 401
    house.assert_untouched(mark)


async def test_with_no_entry_at_all_both_commands_say_not_running(house: House, tab: Tab) -> None:
    await house.hass.config_entries.async_remove(house.entry.entry_id)
    settings_api.async_register(house.hass)
    assert house.hass.config_entries.async_entries(DOMAIN) == []
    reply = await tab.reply({"type": READ})
    assert (reply["success"], reply["error"]["code"]) == (False, "not_running")
    tab.view = {"revision": "x"}
    assert (await tab.failure("home", {"lasts_min": 9}))["code"] == "not_running"


async def test_an_entry_that_is_not_loaded_is_not_running(house: House, tab: Tab) -> None:
    settings_api.async_register(house.hass)
    assert house.entry.state is ConfigEntryState.NOT_LOADED
    assert (await tab.reply({"type": READ}))["error"]["code"] == "not_running"
    tab.view = {"revision": "x"}
    mark = house.mark()
    assert (await tab.failure("home", {"lasts_min": 9}))["code"] == "not_running"
    house.assert_untouched(mark)


async def test_an_entry_that_failed_to_set_up_is_not_running(house: House, tab: Tab) -> None:
    house.add_zone("z1")
    settings_api.async_register(house.hass)
    with patch(
        f"{PACKAGE}.issues.IssueWatcher.async_start", side_effect=RuntimeError("the watcher broke")
    ):
        assert not await house.hass.config_entries.async_setup(house.entry.entry_id)
        await house.hass.async_block_till_done()
    assert house.entry.state is ConfigEntryState.SETUP_ERROR
    assert (await tab.reply({"type": READ}))["error"]["code"] == "not_running"
    tab.view = {"revision": "x"}
    assert (await tab.failure("home", {"lasts_min": 9}))["code"] == "not_running"


async def test_an_unloaded_entry_is_not_running_and_the_next_setup_answers_again(
    house: House, tab: Tab
) -> None:
    await running(house)
    await tab.read()
    assert await house.hass.config_entries.async_unload(house.entry.entry_id)
    await house.hass.async_block_till_done()
    assert (await tab.reply({"type": READ}))["error"]["code"] == "not_running"
    mark = house.mark()
    assert (await tab.failure("home", {"lasts_min": 9}))["code"] == "not_running"
    house.assert_untouched(mark)
    assert await house.hass.config_entries.async_setup(house.entry.entry_id)
    await house.hass.async_block_till_done(wait_background_tasks=True)
    await tab.read()
    await tab.ok("home", {"lasts_min": 9})


async def test_a_loaded_entry_whose_runtime_has_stopped_is_not_running(
    house: House, tab: Tab
) -> None:
    runtime = await running(house)
    await tab.read()
    await runtime.async_stop()
    assert house.entry.state is ConfigEntryState.LOADED
    mark = house.mark()
    assert (await tab.reply({"type": READ}))["error"]["code"] == "not_running"
    assert (await tab.failure("home", {"lasts_min": 9}))["code"] == "not_running"
    house.assert_untouched(mark)


async def test_a_plugin_that_stops_while_the_texts_load_is_not_running_for_the_save_either(
    house: House, tab: Tab
) -> None:
    runtime = await running(house)
    await tab.read()
    mark = house.mark()
    real = settings_api._async_texts

    async def stopping(hass: HomeAssistant, language: str) -> Any:
        await runtime.async_stop()
        return await real(hass, language)

    with patch.object(settings_api, "_async_texts", stopping):
        assert (await tab.failure("home", {"lasts_min": 9}))["code"] == "not_running"
    house.assert_untouched(mark)


async def test_a_plugin_that_stops_while_the_texts_load_is_not_running_for_the_reading_either(
    house: House, tab: Tab
) -> None:
    runtime = await running(house)
    mark = house.mark()
    real = settings_api._async_texts

    async def stopping(hass: HomeAssistant, language: str) -> Any:
        await runtime.async_stop()
        return await real(hass, language)

    with patch.object(settings_api, "_async_texts", stopping):
        reply = await tab.reply({"type": READ})
    assert (reply["success"], reply["error"]["code"]) == (False, "not_running")
    house.assert_untouched(mark)


async def test_a_second_entry_that_is_not_running_does_not_hide_the_first(
    house: House, tab: Tab
) -> None:
    other = MockConfigEntry(domain=DOMAIN, data={}, entry_id="other-entry")
    other.add_to_hass(house.hass)
    await running(house)
    await tab.read()
    await tab.ok("home", {"lasts_min": 9})
    assert house.entry.options["house"] == {"lasts_s": 540.0}
    assert dict(other.options) == {}


@pytest.mark.parametrize("options", [None, "text", 5, [], {"zones": "broken"}, {"house": 1}])
def test_the_revision_of_damaged_options_is_still_a_text(options: object) -> None:
    assert isinstance(revision(options), str)


async def test_a_save_made_from_old_settings_is_refused_as_changed(house: House, tab: Tab) -> None:
    await running(house)
    old = await tab.read()
    await tab.ok("home", {"lasts_min": 9})
    tab.view = old
    mark = house.mark()
    assert (await tab.failure("home", {"lasts_min": 12}))["code"] == "changed"
    house.assert_untouched(mark)


async def test_a_save_made_after_the_unit_changed_is_refused_as_changed(
    house: House, tab: Tab, hass: HomeAssistant
) -> None:
    await running(house)
    await tab.read()
    hass.config.units = US_CUSTOMARY_SYSTEM
    mark = house.mark()
    assert (await tab.failure("home", {"limit_k": 0.3}))["code"] == "changed"
    house.assert_untouched(mark)


async def test_two_saves_at_once_from_the_same_reading_store_one(house: House, tab: Tab) -> None:
    await running(house)
    await tab.read()
    replies = await asyncio.gather(
        tab.save("home", {"lasts_min": 9}), tab.save("zones", {"z1.way": "temperature"})
    )
    assert sorted(reply["success"] for reply in replies) == [False, True]
    assert len(house.writes) == 1


async def test_the_options_flow_after_a_save_in_the_tab_ends_changed_elsewhere(
    house: House, tab: Tab
) -> None:
    await running(house)
    await tab.read()
    manager = house.hass.config_entries.options
    menu = await manager.async_init(house.entry.entry_id)
    await tab.ok("home", {"lasts_min": 9})
    mark = house.mark()
    result = await manager.async_configure(menu["flow_id"], {"next_step_id": "save"})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "changed_elsewhere"
    house.assert_untouched(mark)


async def test_a_tab_that_read_before_the_options_flow_saved_is_refused_as_changed(
    house: House, tab: Tab
) -> None:
    await running(house)
    await tab.read()
    manager = house.hass.config_entries.options
    menu = await manager.async_init(house.entry.entry_id)
    form = await manager.async_configure(menu["flow_id"], {"next_step_id": "home"})
    menu = await send(manager, form, {"lasts_min": 9})
    await manager.async_configure(menu["flow_id"], {"next_step_id": "save"})
    await house.hass.async_block_till_done()
    mark = house.mark()
    assert (await tab.failure("home", {"lasts_min": 12}))["code"] == "changed"
    house.assert_untouched(mark)


# --- wrong types, the log, the totals -----------------------------------------------------------

NOT_A_NUMBER: list[Any] = [True, "0.3", math.nan, 10**400, [0.3]]
NOT_A_CHOICE: list[Any] = [True, "zzz", math.nan, 10**400, ["auto"]]
NOT_A_FLAG: list[Any] = ["true", 1, math.nan, 10**400, [True]]
BY_DEGREES = {"way": "temperature", "own_k": 0.5, "may_call": False}
BY_POWER = {"way": "percent", "start_by": "alone_from", "own_w": 300}


@pytest.mark.parametrize(
    ("record", "page", "key", "bad"),
    [
        (record, page, key, bad)
        for record, page, key, values in (
            (BY_DEGREES, "home", "limit_k", NOT_A_NUMBER),
            (BY_DEGREES, "home", "lasts_min", NOT_A_NUMBER),
            (BY_DEGREES, "home", "overrun_min", NOT_A_NUMBER),
            (BY_DEGREES, "zones", "z1.own_k", NOT_A_NUMBER),
            (BY_DEGREES, "zones", "z1.way", NOT_A_CHOICE),
            (BY_DEGREES, "zones", "z1.limit_by", NOT_A_CHOICE),
            (BY_DEGREES, "zones", "z1.keep", NOT_A_CHOICE),
            (BY_DEGREES, "zones", "z1.may_call", NOT_A_FLAG),
            (BY_POWER, "zones", "z1.start_by", NOT_A_CHOICE),
            (BY_POWER, "zones", "z1.own_w", NOT_A_NUMBER),
        )
        for bad in values
    ],
    ids=lambda item: item["way"] if isinstance(item, dict) else str(item)[:20],
)
async def test_a_value_of_the_wrong_type_is_refused_at_its_field(
    house: House, tab: Tab, record: dict[str, Any], page: str, key: str, bad: Any
) -> None:
    await running(house, {"zones": {"z1": dict(record)}})
    view = await tab.read()
    mark = house.mark()
    result = await Direct(house).save(view, page, {key: bad})
    assert result["saved"] is False
    assert set(result["errors"]) == {key}
    house.assert_untouched(mark)


async def test_the_log_holds_no_value_of_the_users(
    house: House, tab: Tab, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG, logger=PACKAGE)
    stored = {
        "house": {"limit_k": 7777.5},
        "heat": {"pump_entity_id": "sensor.cellar_secret"},
        "zones": {"z1": {"way": "percent", "start_by": "alone_from", "own_w": 8888.5}},
    }
    await running(house, stored)
    await tab.read()
    await tab.errors("zones", {"z1.way": "typed_secret"})
    await tab.errors("home", {"limit_k": 9999.5})
    await tab.ok("home", {"lasts_min": 9})
    logged = [
        record.getMessage() + str(record.exc_info or "")
        for record in caplog.records
        if record.name.startswith(PACKAGE)
    ]
    assert any("house.limit_k" in line for line in logged)  # the settings are named
    for value in ("7777", "8888", "9999", "secret"):
        assert not [line for line in logged if value in line], value


TOTALS = {"run_s": 100.0, "asked_s": 50.0, "no_rule_s": 7.0, "unopened_s": 3.0}


@pytest.mark.parametrize("through", ["tab", "options"])
async def test_the_checks_totals_are_kept_through_a_save(
    house: House, tab: Tab, hass_storage: dict[str, Any], through: str
) -> None:
    hass_storage[STORE_KEY] = {
        "version": STORE_VERSION,
        "minor_version": 1,
        "key": STORE_KEY,
        "data": {"zones": {"z1": dict(TOTALS)}},
    }
    add_vt_entry(house.hass, "z1", counted=True, title="Zone z1")  # no link: nothing opens
    runtime = await house.setup()
    if through == "tab":
        await tab.read()
        await tab.ok("zones", {"z1.way": "temperature"})
    else:
        manager = house.hass.config_entries.options
        menu = await manager.async_init(house.entry.entry_id)
        form = await manager.async_configure(menu["flow_id"], {"next_step_id": "home"})
        menu = await send(manager, form, {"lasts_min": 9})
        await manager.async_configure(menu["flow_id"], {"next_step_id": "save"})
    await house.hass.async_block_till_done()
    assert house.entry.runtime_data is runtime
    await house.stop()
    saved = hass_storage[STORE_KEY]["data"]["zones"]["z1"]
    for name, total in TOTALS.items():
        assert saved[name] >= total, name


# --- no drift -----------------------------------------------------------------------------------

DRIFTING: dict[str, Any] = {
    "house": {
        "limit_k": 0.35,
        "end_k": 0.07,
        "lasts_s": 95.0,
    },
    "heat": {"overrun_s": 77.0},
    "zones": {
        "z1": {"way": "temperature", "own_k": 0.33},
        "z2": {"way": "percent", "start_by": "alone_from", "own_w": 234.5},
        "z3": {"way": "percent", "start_by": "helps", "keep": "never"},
    },
}


async def test_a_page_saved_unchanged_ten_times_in_each_unit_moves_no_stored_value(
    house: House, tab: Tab, hass: HomeAssistant
) -> None:
    for uid in DRIFTING["zones"]:
        house.add_zone(uid)
    await house.setup(copy.deepcopy(DRIFTING))
    assert house.options == DRIFTING
    for system in (US_CUSTOMARY_SYSTEM, METRIC_SYSTEM, US_CUSTOMARY_SYSTEM):
        hass.config.units = system
        for _ in range(10):
            view = await tab.read()
            for page in ("home", "zones"):
                await tab.ok(page, values_of(tab.view, page))
                assert house.options == DRIFTING, (system, page)
            assert (await tab.read())["revision"] == view["revision"]


@pytest.mark.parametrize("unit", ["celsius", "fahrenheit"])
@pytest.mark.parametrize("page", ["home", "zones"])
async def test_the_tab_stores_exactly_what_the_options_flow_stores_for_the_same_answers(
    house: House, tab: Tab, hass: HomeAssistant, unit: str, page: str
) -> None:
    if unit == "fahrenheit":
        hass.config.units = US_CUSTOMARY_SYSTEM
    degrees = 1.8 if unit == "fahrenheit" else 1.0
    for uid in ("z1", "z2", "z3"):
        house.add_zone(uid)
    start = {"zones": {"z2": {"way": "temperature"}}}
    await house.setup(copy.deepcopy(start))
    home = {
        "limit_k": round(0.3 * degrees, 2),
        "end_k": round(0.15 * degrees, 2),
        "lasts_min": 3,
        "overrun_min": 4,
    }
    zones = {
        "z1": {"way": "temperature", "limit_by": "value", "own_k": round(0.45 * degrees, 2)},
        "z2": {"way": "percent", "start_by": "alone_from", "own_w": 330},
        "z3": {"way": "percent", "start_by": "helps", "keep": "never"},
    }
    await tab.read()
    if page == "home":
        await tab.ok("home", home)
    else:
        await tab.ok(
            "zones",
            {
                f"{uid}.{key}": answers[key]
                for uid, answers in zones.items()
                for key in ("way", "start_by", "own_w")
                if key in answers
            },
        )
        await tab.ok(
            "zones",
            {
                f"{uid}.{key}": value
                for uid, answers in zones.items()
                for key, value in answers.items()
            },
        )
    by_tab = house.options
    assert by_tab != start

    hass.config_entries.async_update_entry(house.entry, options=copy.deepcopy(start))
    await hass.async_block_till_done()
    manager = hass.config_entries.options
    menu = await manager.async_init(house.entry.entry_id)
    if page == "home":
        form = await manager.async_configure(menu["flow_id"], {"next_step_id": "home"})
        menu = await send(manager, form, home)
    else:
        listed = await manager.async_configure(menu["flow_id"], {"next_step_id": "zones"})
        for uid, answers in zones.items():
            form = await send(manager, listed, {"zone": uid})
            listed = await send(manager, form, answers)
        menu = await send(manager, listed, {"zone": default_of(listed, "zone")})
    saved = await manager.async_configure(menu["flow_id"], {"next_step_id": "save"})
    assert saved["type"] is FlowResultType.CREATE_ENTRY, saved
    assert house.options == by_tab


# Every value in °F from the low end of the range to the high one.
TYPED_F = [step / 100 for step in range(9, 361)]


async def test_every_difference_typed_in_fahrenheit_is_shown_back_by_the_tab(
    house: House, tab: Tab, hass: HomeAssistant
) -> None:
    hass.config.units = US_CUSTOMARY_SYSTEM
    await running(house, {"zones": {"z1": {"way": "temperature"}}})
    view = await tab.read()
    direct = Direct(house)
    for typed in TYPED_F:
        result = await direct.save(view, "home", {"limit_k": typed})
        assert result["saved"] is True, (typed, result)
        view = result["view"]
        assert fields_of(view, "home")["limit_k"]["value"] == typed
        answers = {"z1.limit_by": "value", "z1.own_k": typed}
        result = await direct.save(view, "zones", answers)
        assert result["saved"] is True, (typed, result)
        view = result["view"]
        assert fields_of(view, "zones")["z1.own_k"]["value"] == typed


async def test_every_difference_typed_in_fahrenheit_is_shown_back_by_the_options_flow(
    house: House, hass: HomeAssistant
) -> None:
    hass.config.units = US_CUSTOMARY_SYSTEM
    await running(house, {"zones": {"z1": {"way": "temperature"}}})
    manager = hass.config_entries.options
    menu = await manager.async_init(house.entry.entry_id)

    async def step(step_id: str) -> Any:
        return await manager.async_configure(menu["flow_id"], {"next_step_id": step_id})

    for typed in TYPED_F:
        menu = await send(manager, await step("home"), {"limit_k": typed})
        form = await step("home")
        assert default_of(form, "limit_k") == typed
        menu = await send(manager, form, {})
        listed = await step("zones")
        form = await send(manager, listed, {"zone": "z1"})
        listed = await send(manager, form, {"limit_by": "value", "own_k": typed})
        form = await send(manager, listed, {"zone": "z1"})
        assert default_of(form, "own_k") == typed
        listed = await send(manager, form, {})
        menu = await send(manager, listed, {"zone": default_of(listed, "zone")})
