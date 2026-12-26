"""The two administrator commands of the dashboard's "Ustawienia" page
(``vtherm_fine_grained_demand/settings`` and ``.../settings/save``): ``settings_api.py`` with Home
Assistant, the fakes of VT and the options flow beside it.

Written from plan-0.1-j (A, C, D.5, D.6, J.2 "J3", J.4 "J3", J.7, and M for the end of the votes),
not from the code: the code is read only for the names and the shape of the answers. The house is
built here from ``tests/vt_fakes.py`` as ``tests/test_history.py`` builds it (VT's API with its
central boiler, thermostats as fake runtimes the plugin links through its factory, the plugin's
entry set up through Home Assistant); the questions go through a real websocket connection, so the
schema of the commands and Home Assistant's own check of an administrator stand in the way as they
do for the tab. A number that JSON cannot carry (NaN, infinity, an integer beyond any float) is
sent to the command's function directly.

What is asserted is what the user is left with: the answer's pages, sections, fields, values and
texts; the options stored (every refusal leaves them, and the writes to the entry, as they were,
not even the page's good values); what the running plugin judges with and the boiler gets, without
a reload; and that a save in the tab and the options flow, whichever comes second, are never
both silently applied. The negative tests cover every input the commands take: the plugin not
running, a user who is no administrator, an old revision or another unit, a page or a key that is
not offered, a value of the wrong type or out of its range, a pair that does not fit, a damaged
stored option, an id that was never a zone, a title with markup, a language nobody knows, two
saves at once, a log that must hold no value of the user's.
"""

from __future__ import annotations

import asyncio
import copy
import json
import logging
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
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_system import METRIC_SYSTEM, US_CUSTOMARY_SYSTEM
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from custom_components.vtherm_fine_grained_demand import settings_api
from custom_components.vtherm_fine_grained_demand.const import DOMAIN
from custom_components.vtherm_fine_grained_demand.core.params import (
    HeatParams,
    HouseParams,
    ZoneParams,
)
from custom_components.vtherm_fine_grained_demand.options import (
    CELSIUS,
    FAHRENHEIT,
    FIELDS,
    revision,
)
from custom_components.vtherm_fine_grained_demand.runtime import FgdRuntime
from custom_components.vtherm_fine_grained_demand.zones import (
    MANAGER_NAME,
    ZoneLinkFactory,
    ZonesUnreadable,
)
from tests.vt_fakes import (
    VT_DOMAIN,
    FakeRuntime,
    RecordingApi,
    add_vt_entry,
    central_infos,
    climate_entity,
    decider_api,
    reset_vtherm_api_class,
    set_state,
)

READ = "vtherm_fine_grained_demand/settings"
SAVE = "vtherm_fine_grained_demand/settings/save"
PACKAGE = "custom_components.vtherm_fine_grained_demand"
ENTRY_ID = "settings-entry"
TICK_S = 30
ZONE = ZoneParams()
HOUSE_PARAMS = HouseParams()
PLUGIN = settings_api.__file__
OMIT: Any = object()
"""A key of a message the test leaves out."""

PAGES_SIMPLE = ["general", "when"]
PAGES_ADVANCED = ["general", "when", "advanced_requests", "advanced_call", "zones", "advanced_heat"]
PUMP = "switch.pump"
"""A pump's entity (generic: nothing checks that it exists). The plugin's settings API shows it
and never saves it (plan K §6.4)."""
ADVANCED: dict[str, Any] = {"level": "advanced"}
NO_ASK = {"on_percent": 0.0, "is_device_active": False, "current_temperature": 21.0}

DEGREE_KEYS = (
    "wait_on_k",
    "reached_k",
    "partial_on_k",
    "power_short_on_k",
    "power_short_off_k",
)
"""The settings that are a difference of temperature: shown in the unit of Home Assistant."""
WHERE: dict[str, tuple[str, str]] = {
    "wait_on_k": ("zone", "wait_on_k"),
    "reached_k": ("zone", "reached_k"),
    "partial_on_k": ("zone", "partial_on_k"),
    "power_short_on_k": ("zone", "power_short_on_k"),
    "power_short_off_k": ("zone", "power_short_off_k"),
}
"""Where the plugin's settings keep them (the core's field), for the differences in kelvin."""

PAGE_OF = {
    "wait_on_k": "when",
    "wait_min": "when",
    "reached_k": "when",
    "demand_rule": "advanced_requests",
    "request_on_pct": "advanced_requests",
    "request_off_pct": "advanced_requests",
    "lasting": "advanced_requests",
    "lasting_on_pct": "advanced_requests",
    "lasting_off_pct": "advanced_requests",
    "partial_shortfall": "advanced_requests",
    "partial_on_k": "advanced_requests",
    "power_on_w": "advanced_requests",
    "power_off_w": "advanced_requests",
    "power_short_on_k": "advanced_requests",
    "power_short_off_k": "advanced_requests",
    "call_persist_s": "advanced_requests",
    "opening_s": "advanced_requests",
    "zone_persist_s": "advanced_requests",
    "call_on": "advanced_call",
    "call_off": "advanced_call",
    "overrun_min": "advanced_heat",
}
FLAGS = ("demand_rule", "lasting", "partial_shortfall")
NUMBERS = tuple(key for key in PAGE_OF if key not in FLAGS)
OPTIONAL = ("power_on_w", "power_off_w")

RANGES: dict[str, tuple[float, float]] = {
    "wait_on_k": (0.2, 2.0),
    "wait_min": (5, 60),
    "reached_k": (0.0, 0.5),
    "request_on_pct": (50, 100),
    "request_off_pct": (0, 50),
    "lasting_on_pct": (5, 90),
    "lasting_off_pct": (0, 50),
    "partial_on_k": (0.1, 2.0),
    "power_on_w": (1, 1_000_000),
    "power_off_w": (1, 1_000_000),
    "power_short_on_k": (0.0, 2.0),
    "power_short_off_k": (-0.5, 2.0),
    "call_persist_s": (0, 1800),
    "opening_s": (0, 600),
    "zone_persist_s": (0, 1800),
    "call_on": (1, 6),
    "call_off": (0, 5.5),
    "overrun_min": (0, 60),
}
"""The plan's table (A.2; plan K §6 for the heat minutes), in the shown unit of °C: both ends
belong to the range."""

EDGES: list[tuple[str, dict[str, Any]]] = [
    ("when", {"wait_on_k": 0.2}),
    ("when", {"wait_on_k": 2.0}),
    ("when", {"wait_min": 5}),
    ("when", {"wait_min": 60}),
    ("when", {"reached_k": 0}),
    ("when", {"reached_k": 0.1}),
    ("advanced_requests", {"request_on_pct": 50, "request_off_pct": 40}),
    ("advanced_requests", {"request_on_pct": 100}),
    ("advanced_requests", {"request_off_pct": 0}),
    ("advanced_requests", {"request_off_pct": 50}),
    ("advanced_requests", {"lasting_on_pct": 5, "lasting_off_pct": 0}),
    ("advanced_requests", {"lasting_on_pct": 90}),
    ("advanced_requests", {"lasting_on_pct": 60, "lasting_off_pct": 50}),
    ("advanced_requests", {"partial_on_k": 0.1}),
    ("advanced_requests", {"partial_on_k": 2.0}),
    ("advanced_requests", {"power_on_w": 2, "power_off_w": 1}),
    ("advanced_requests", {"power_on_w": 1_000_000, "power_off_w": 999_999}),
    ("advanced_requests", {"power_short_on_k": 0, "power_short_off_k": -0.5}),
    ("advanced_requests", {"power_short_on_k": 2.0}),
    ("advanced_requests", {"call_persist_s": 0}),
    ("advanced_requests", {"call_persist_s": 1800}),
    ("advanced_requests", {"opening_s": 0}),
    ("advanced_requests", {"opening_s": 600}),
    ("advanced_requests", {"zone_persist_s": 0}),
    ("advanced_requests", {"zone_persist_s": 1800}),
    ("advanced_call", {"call_on": 1}),
    ("advanced_call", {"call_on": 6, "call_off": 5.5}),
    ("advanced_call", {"call_on": 6, "call_off": 0}),
    ("advanced_heat", {"overrun_min": 0}),
    ("advanced_heat", {"overrun_min": 60}),
]
"""Every end of every range, accepted, with the companion a pair needs (the plan's A.2)."""

COMPANION = {
    "when": {"wait_min": 17},
    "advanced_requests": {"opening_s": 77},
    "advanced_call": {"call_off": 0.5},
    "advanced_heat": {"overrun_min": 7},
}
"""A good value of the same page, which a refusal must not store either."""

PAIRS: list[tuple[str, dict[str, Any], set[str]]] = [
    ("when", {"wait_on_k": 0.3, "reached_k": 0.3}, {"reached_k"}),
    ("when", {"wait_on_k": 0.25, "reached_k": 0.4}, {"reached_k"}),
    ("when", {"wait_on_k": 0.5, "reached_k": 0.3}, {"reached_k"}),
    ("advanced_requests", {"request_on_pct": 60, "request_off_pct": 60}, {"request_off_pct"}),
    (
        "advanced_requests",
        {"request_on_pct": 10, "request_off_pct": 95},
        {"request_on_pct", "request_off_pct"},
    ),
    ("advanced_requests", {"lasting_on_pct": 20, "lasting_off_pct": 20}, {"lasting_off_pct"}),
    ("advanced_requests", {"lasting_on_pct": 10, "lasting_off_pct": 40}, {"lasting_off_pct"}),
    ("advanced_requests", {"power_on_w": 500, "power_off_w": 600}, {"power_off_w"}),
    ("advanced_requests", {"power_on_w": 500, "power_off_w": 500}, {"power_off_w"}),
    ("advanced_requests", {"power_on_w": None, "power_off_w": 300}, {"power_off_w"}),
    ("advanced_requests", {"power_on_w": 1, "power_off_w": None}, {"power_on_w"}),
    (
        "advanced_requests",
        {"power_short_on_k": 0.1, "power_short_off_k": 0.1},
        {"power_short_off_k"},
    ),
    (
        "advanced_requests",
        {"power_short_on_k": 0, "power_short_off_k": 0.5},
        {"power_short_off_k"},
    ),
    ("advanced_call", {"call_on": 2, "call_off": 2}, {"call_off"}),
    ("advanced_call", {"call_on": 1, "call_off": 3}, {"call_off"}),
    ("advanced_call", {"call_on": 1.5, "call_off": 2.5}, {"call_off"}),
    (
        "advanced_requests",
        {
            "request_on_pct": 60,
            "request_off_pct": 60,
            "lasting_on_pct": 20,
            "lasting_off_pct": 20,
        },
        {"request_off_pct", "lasting_off_pct"},
    ),
]
"""Contradictory and swapped pairs at the advanced level, the defaults for the rest: where the
errors must stand (at least)."""


@pytest.fixture(autouse=True)
def _fresh_vt_api_class() -> Any:
    reset_vtherm_api_class()
    yield
    reset_vtherm_api_class()


def fahr(value: float) -> float:
    """A difference of temperature of ``value`` kelvin as °F shows it (no 32), two decimals."""
    return round(value * 1.8, 2)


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
    def runtime(self) -> FgdRuntime:
        runtime = self.entry.runtime_data
        assert isinstance(runtime, FgdRuntime)
        return runtime

    @property
    def options(self) -> dict[str, Any]:
        return copy.deepcopy(dict(self.entry.options))

    def add_zone(
        self, uid: str, *, title: str | None = None, counted: bool = True, **values: Any
    ) -> FakeRuntime:
        """A thermostat that asks (cold, full demand, valve open) unless ``values`` say not."""
        add_vt_entry(self.hass, uid, counted=counted, title=title or f"Zone {uid}")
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

    async def setup(self, options: dict[str, Any] | None = None) -> FgdRuntime:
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

    def switch_entity(self) -> str:
        registry = er.async_get(self.hass)
        found = [
            item.entity_id
            for item in er.async_entries_for_config_entry(registry, self.entry.entry_id)
            if item.domain == "switch"
        ]
        assert len(found) == 1, found
        return found[0]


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
    house: House, options: dict[str, Any] | None = None, *, settled: bool = False
) -> FgdRuntime:
    """One cold zone that asks, and the plugin's entry set up (and settled when asked)."""
    house.add_zone("z1")
    runtime = await house.setup(options)
    if settled:
        await house.settle()
    return runtime


# --- the commands, asked through a websocket connection -----------------------------------------


class Tab:
    """What the dashboard's page does: reads the settings, and saves a page with the revision and
    the level of what it read last. Every question opens a new connection."""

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
            "level": self.view["level"],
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
            "level": view["level"],
            "page": page,
            "values": dict(values),
        }
        settings_api.ws_settings_save(self.house.hass, connection, message)  # type: ignore[arg-type]
        await self.house.hass.async_block_till_done(wait_background_tasks=True)
        assert self.exceptions == []
        assert self.errors == []
        assert len(self.results) == 1
        return self.results.pop()


# --- reading the answer -------------------------------------------------------------------------


def page_of(view: Mapping[str, Any], page_id: str) -> dict[str, Any]:
    found = [page for page in view["pages"] if page["id"] == page_id]
    assert len(found) == 1, (page_id, [page["id"] for page in view["pages"]])
    result: dict[str, Any] = found[0]
    return result


def fields_of(page: Mapping[str, Any]) -> list[dict[str, Any]]:
    return [item for section in page["sections"] for item in section["fields"]]


def all_fields(view: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    return {item["key"]: item for page in view["pages"] for item in fields_of(page)}


READ_ONLY = ("pump_entity",)
"""The fields the page shows and never sends back (the pump's entity: plan K §6.4)."""


def values_of(view: Mapping[str, Any], page_id: str) -> dict[str, Any]:
    """What the page sends back when nothing was changed (a read-only field is not sent)."""
    return {
        item["key"]: item["value"]
        for item in fields_of(page_of(view, page_id))
        if item["key"] not in READ_ONLY
    }


def every_text(view: Any) -> list[str]:
    """Every text of the view the page draws: titles, descriptions, names, labels, units."""
    found: list[str] = []

    def walk(value: Any, key: str = "") -> None:
        if isinstance(value, Mapping):
            for name, item in value.items():
                walk(item, str(name))
        elif isinstance(value, list):
            for item in value:
                walk(item, key)
        elif isinstance(value, str) and key in {
            "title",
            "description",
            "name",
            "label",
            "unit_of_measurement",
        }:
            found.append(value)

    walk(view)
    return found


def translations(language: str = "en") -> dict[str, Any]:
    from pathlib import Path

    path = Path(PLUGIN).parent / "translations" / f"{language}.json"
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def label(key: str, language: str = "en") -> str:
    """The name of a setting in the options' texts, as the plugin's own files give it."""
    steps = translations(language)["options"]["step"]
    for step in steps.values():
        for source in (step, *step.get("sections", {}).values()):
            text = source.get("data", {}).get(key)
            if text is not None:
                assert isinstance(text, str)
                return text
    raise AssertionError(key)


def error_text(code: str, language: str = "en") -> str:
    text: str = translations(language)["options"]["error"][code]
    return text


def names(key: str, text: str) -> bool:
    """The error's text names the setting by its label, or (a power stop with no start) says what
    to give in its own words."""
    return label(key) in text or text == error_text("power_off_without_on")


def default_shown(key: str, per_k: float = 1.0) -> Any:
    """The default of a setting as a page shows it, from the core's own defaults."""
    zone = {
        "wait_on_k": ZONE.wait_on_k,
        "reached_k": ZONE.reached_k,
        "partial_on_k": ZONE.partial_on_k,
        "power_short_on_k": ZONE.power_short_on_k,
        "power_short_off_k": ZONE.power_short_off_k,
    }
    if key in zone:
        return round(zone[key] * per_k, 2) if per_k != 1.0 else zone[key]
    plain: dict[str, Any] = {
        "wait_min": ZONE.wait_s / 60,
        "demand_rule": ZONE.demand_rule,
        "request_on_pct": ZONE.request_on * 100,
        "request_off_pct": ZONE.request_off * 100,
        "lasting": ZONE.lasting,
        "lasting_on_pct": ZONE.lasting_on * 100,
        "lasting_off_pct": ZONE.lasting_off * 100,
        "partial_shortfall": ZONE.partial_shortfall,
        "power_on_w": HOUSE_PARAMS.power_on_w,
        "power_off_w": HOUSE_PARAMS.power_off_w,
        "call_persist_s": HOUSE_PARAMS.persist_s,
        "opening_s": ZONE.opening_s,
        "zone_persist_s": ZONE.persist_s,
        "call_on": HOUSE_PARAMS.call_on,
        "call_off": HOUSE_PARAMS.call_off,
        "overrun_min": HeatParams().overrun_s / 60,
    }
    value = plain[key]
    return round(value, 6) if isinstance(value, float) else value


@pytest.fixture
def fahrenheit(hass: HomeAssistant) -> None:
    hass.config.units = US_CUSTOMARY_SYSTEM


# --- the names, the registration ----------------------------------------------------------------


def test_the_commands_and_the_codes_are_named_as_the_plan_says() -> None:
    assert settings_api.COMMAND == READ
    assert settings_api.SAVE_COMMAND == SAVE
    assert settings_api.CHANGED == "changed"
    assert settings_api.BAD_PAGE == "bad_page"


async def test_the_commands_are_registered_once_however_often_the_entry_is_set_up(
    house: House, tab: Tab
) -> None:
    await running(house)
    for _ in range(3):
        assert await house.hass.config_entries.async_unload(house.entry.entry_id)
        assert await house.hass.config_entries.async_setup(house.entry.entry_id)
        await house.hass.async_block_till_done(wait_background_tasks=True)
    settings_api.async_register(house.hass)
    view = await tab.read()
    assert view["pages"]
    await tab.ok("when", {"wait_min": 8})


# --- reading ------------------------------------------------------------------------------------


async def test_the_simple_level_reads_two_pages_with_the_simple_settings_and_their_defaults(
    house: House, tab: Tab
) -> None:
    await running(house)
    view = await tab.read()
    assert [page["id"] for page in view["pages"]] == PAGES_SIMPLE
    assert (view["level"], view["stored_level"]) == ("simple", "simple")
    assert isinstance(view["revision"], str)
    assert view["revision"]
    when = page_of(view, "when")
    assert [section["id"] for section in when["sections"]] == ["cold"]
    assert [item["key"] for item in fields_of(when)] == ["wait_on_k", "wait_min"]
    assert values_of(view, "when") == {
        "wait_on_k": default_shown("wait_on_k"),
        "wait_min": default_shown("wait_min"),
    }
    json.dumps(view, allow_nan=False)


async def test_the_advanced_level_reads_every_setting_on_its_page_and_section_in_the_tables_order(
    house: House, tab: Tab
) -> None:
    await running(house, ADVANCED)
    view = await tab.read()
    assert [page["id"] for page in view["pages"]] == PAGES_ADVANCED
    assert (view["level"], view["stored_level"]) == ("advanced", "advanced")
    for page_id in ("when", "advanced_requests", "advanced_call", "advanced_heat"):
        expected = [item for item in FIELDS if item.step.value == page_id]
        assert [item["key"] for item in fields_of(page_of(view, page_id))] == [
            item.key for item in expected
        ]
        for section in page_of(view, page_id)["sections"]:
            keys = [item["key"] for item in section["fields"]]
            assert keys == [
                item.key
                for item in expected
                if (item.section.value if item.section else None) == section["id"]
            ]
    assert [s["id"] for s in page_of(view, "when")["sections"]] == ["cold", "reached"]
    assert [s["id"] for s in page_of(view, "advanced_requests")["sections"]] == [
        "regulator",
        "slightly_cold",
        "power",
        "delays",
    ]
    assert [s["id"] for s in page_of(view, "advanced_call")["sections"]] == [None]
    assert [s["id"] for s in page_of(view, "advanced_heat")["sections"]] == [None]
    assert set(PAGE_OF) <= set(all_fields(view))
    assert {key: item["value"] for key, item in all_fields(view).items() if key in PAGE_OF} == {
        key: default_shown(key) for key in PAGE_OF
    }


async def test_the_level_asked_changes_the_view_and_stores_nothing(house: House, tab: Tab) -> None:
    await running(house)
    mark = house.mark()
    stored = (await tab.read())["revision"]
    view = await tab.read(level="advanced")
    assert [page["id"] for page in view["pages"]] == PAGES_ADVANCED
    assert (view["level"], view["stored_level"]) == ("advanced", "simple")
    assert view["revision"] == stored  # the draft level is not part of what was stored
    back = await tab.read(level="simple")
    assert [page["id"] for page in back["pages"]] == PAGES_SIMPLE
    house.assert_untouched(mark)
    assert house.options.get("level", "simple") == "simple"


async def test_a_stored_advanced_level_can_be_looked_at_as_simple_without_storing_it(
    house: House, tab: Tab
) -> None:
    await running(house, ADVANCED)
    mark = house.mark()
    view = await tab.read(level="simple")
    assert [page["id"] for page in view["pages"]] == PAGES_SIMPLE
    assert (view["level"], view["stored_level"]) == ("simple", "advanced")
    house.assert_untouched(mark)


@pytest.mark.parametrize("level", ["expert", "", None, 1, True, ["advanced"], "ADVANCED"])
async def test_a_level_nobody_offers_is_refused_and_the_answer_after_it_is_the_same(
    house: House, tab: Tab, level: Any
) -> None:
    await running(house)
    before = await tab.read()
    reply = await tab.reply({"type": READ, "level": level})
    assert reply["success"] is False
    assert reply["error"]["code"] == "invalid_format"
    assert await tab.read() == before


@pytest.mark.parametrize(
    "extra",
    [{"hours": 48}, {"page": "when"}, {"language": 5}, {"language": None}, {"level": None}],
    ids=lambda extra: f"{next(iter(extra))}={extra[next(iter(extra))]!r}",
)
async def test_an_argument_the_reading_does_not_take_is_refused_and_nothing_changes(
    house: House, tab: Tab, extra: dict[str, Any]
) -> None:
    await running(house)
    before = await tab.read()
    mark = house.mark()
    reply = await tab.reply({"type": READ, **extra})
    assert reply["success"] is False
    assert reply["error"]["code"] == "invalid_format"
    assert await tab.read() == before
    house.assert_untouched(mark)


async def test_reading_a_hundred_times_stores_nothing_and_answers_the_same(
    house: House, tab: Tab
) -> None:
    await running(house, {"level": "advanced", "zone": {"wait_on_k": 0.4}})
    mark = house.mark()
    first = await tab.read()
    for _ in range(100):
        assert await tab.read() == first
    house.assert_untouched(mark)


async def test_a_stored_value_is_what_the_page_shows_in_the_shown_unit(
    house: House, tab: Tab
) -> None:
    stored = {
        "level": "advanced",
        "zone": {
            "wait_on_k": 0.4,
            "wait_s": 600.0,
            "request_on": 0.9,
            "lasting": True,
            "demand_rule": False,
            "opening_s": 60.0,
        },
        "house": {"power_on_w": 1000.0, "power_off_w": 600.0, "call_on": 2.5, "call_off": 1.0},
    }
    await running(house, stored)
    shown = {key: item["value"] for key, item in all_fields(await tab.read()).items()}
    assert shown["wait_on_k"] == 0.4
    assert shown["wait_min"] == 10
    assert shown["request_on_pct"] == 90
    assert shown["lasting"] is True
    assert shown["demand_rule"] is False
    assert shown["opening_s"] == 60
    assert (shown["power_on_w"], shown["power_off_w"]) == (1000, 600)
    assert (shown["call_on"], shown["call_off"]) == (2.5, 1.0)
    assert shown["reached_k"] == default_shown("reached_k")


async def test_the_power_pair_is_empty_when_it_is_not_stored_and_a_setting_that_may_be_empty(
    house: House, tab: Tab
) -> None:
    await running(house, ADVANCED)
    fields = all_fields(await tab.read())
    assert fields["power_on_w"]["value"] is None
    assert fields["power_off_w"]["value"] is None
    optional = [key for key, item in fields.items() if item["optional"] is True and key in PAGE_OF]
    assert optional == list(OPTIONAL)


async def test_each_setting_comes_with_its_selector_name_and_description(
    house: House, tab: Tab
) -> None:
    await running(house, ADVANCED)
    fields = all_fields(await tab.read())
    for key in FLAGS:
        assert fields[key]["selector"] == {"boolean": {}}
    for key in NUMBERS:
        selector = fields[key]["selector"]
        assert list(selector) == ["number"], key
        config = selector["number"]
        assert config["mode"] == "box"
        assert "min" not in config
        assert "max" not in config  # the server checks and says the range
    degrees = fields["wait_on_k"]["selector"]["number"]
    assert (degrees["unit_of_measurement"], degrees["step"]) == ("°C", CELSIUS.step)
    assert fields["wait_min"]["selector"]["number"]["unit_of_measurement"] == "min"
    assert fields["request_on_pct"]["selector"]["number"]["unit_of_measurement"] == "%"
    assert fields["power_on_w"]["selector"]["number"]["unit_of_measurement"] == "W"
    assert fields["opening_s"]["selector"]["number"]["unit_of_measurement"] == "s"
    votes = fields["call_on"]["selector"]["number"]
    assert votes["unit_of_measurement"] == "votes"
    assert votes["step"] == 0.5
    assert "translation_key" not in votes
    for key in PAGE_OF:
        assert fields[key]["name"] == label(key), key
        assert fields[key]["name"] != key
        assert fields[key]["description"]


async def test_the_general_page_has_the_level_and_the_restore_tick(house: House, tab: Tab) -> None:
    await running(house, ADVANCED)
    general = page_of(await tab.read(), "general")
    fields = fields_of(general)
    assert [item["key"] for item in fields] == ["level", "restore_defaults"]
    level, restore = fields
    assert level["value"] == "advanced"
    labels = translations()["selector"]["level"]["options"]
    assert level["selector"]["select"]["options"] == [
        {"value": "simple", "label": labels["simple"]},
        {"value": "advanced", "label": labels["advanced"]},
    ]
    assert (restore["value"], restore["selector"]) == (False, {"boolean": {}})
    assert general["title"] == translations()["options"]["step"]["general"]["title"]


async def test_pages_sections_and_titles_are_the_options_texts(house: House, tab: Tab) -> None:
    await running(house, ADVANCED)
    steps = translations()["options"]["step"]
    view = await tab.read()
    for page in view["pages"]:
        assert page["title"] == steps[page["id"]]["title"]
        for section in page["sections"]:
            if section["id"] is None:
                assert (section["name"], section["description"]) == ("", "")
                continue
            source = steps[page["id"]]["sections"][section["id"]]
            assert section["name"] == source["name"]
            assert section["description"] == source["description"]


async def test_the_zone_page_with_no_counted_zone_has_no_field_and_says_why(
    house: House, tab: Tab
) -> None:
    house.add_zone("z1", counted=False)
    await house.setup(ADVANCED)
    zones = page_of(await tab.read(), "zones")
    assert zones["sections"] == []
    assert translations()["selector"]["zones_note"]["options"]["none"] in zones["description"]
    assert "{" not in zones["description"]


async def test_the_zone_page_without_vt_has_no_field_and_says_why(house: House, tab: Tab) -> None:
    await running(house, ADVANCED)
    house.hass.config.components.remove(VT_DOMAIN)
    zones = page_of(await tab.read(), "zones")
    assert zones["sections"] == []
    assert translations()["selector"]["zones_note"]["options"]["vt_missing"] in zones["description"]


async def test_the_zone_page_when_vt_cannot_be_read_has_no_field_and_the_choice_is_kept(
    house: House, tab: Tab
) -> None:
    await running(house, {"level": "advanced", "alone": ["z1"]})
    with patch(f"{PACKAGE}.config_flow.vt_zones", side_effect=ZonesUnreadable("broken")):
        view = await tab.read()
        zones = page_of(view, "zones")
        assert zones["sections"] == []
        note = translations()["selector"]["zones_note"]["options"]["unreadable"]
        assert note in zones["description"]
        mark = house.mark()
        errors = await tab.errors("zones", {"alone": []})
        assert set(errors) == {"alone"}  # a field the page does not offer
        house.assert_untouched(mark)
    assert house.options["alone"] == ["z1"]


async def test_the_zone_page_lists_the_counted_zones_by_their_titles_and_ticks_the_stored(
    house: House, tab: Tab
) -> None:
    house.add_zone("za", title="Zone A")
    house.add_zone("zb", title="Zone B")
    house.add_zone("zc", title="Zone C", counted=False)
    await house.setup({"level": "advanced", "alone": ["zb", "zc", "gone"]})
    field = fields_of(page_of(await tab.read(), "zones"))[0]
    assert field["key"] == "alone"
    assert field["optional"] is True
    select = field["selector"]["select"]
    assert select["multiple"] is True
    assert {(item["value"], item["label"]) for item in select["options"]} == {
        ("za", "Zone A"),
        ("zb", "Zone B"),
    }
    assert field["value"] == ["zb"]  # only a zone the page offers can be ticked


@pytest.mark.parametrize(
    "title",
    [
        '<img src=x onerror="alert(1)">',
        "<b>bold</b> & <i>x</i>",
        "{note}",
        "{field} {low}",
        "Zone ‮ \u0000 \n tab\t",
        "a" * 5000,
    ],
    ids=["img", "b", "note", "placeholders", "control", "long"],
)
async def test_the_title_of_a_zone_with_markup_reaches_the_page_unchanged_as_text(
    house: House, tab: Tab, title: str
) -> None:
    house.add_zone("z1", title=title)
    await house.setup(ADVANCED)
    view = await tab.read()
    options = fields_of(page_of(view, "zones"))[0]["selector"]["select"]["options"]
    assert options == [{"value": "z1", "label": title}]
    assert json.loads(json.dumps(view, allow_nan=False)) == view


# --- the texts: the language and the unit -------------------------------------------------------


async def test_the_texts_are_in_the_language_asked_with_the_decimal_mark_of_it(
    house: House, tab: Tab
) -> None:
    await running(house, ADVANCED)
    pl = await tab.read(language="pl")
    en = await tab.read(language="en")
    steps = translations("pl")["options"]["step"]
    assert page_of(pl, "when")["title"] == steps["when"]["title"]
    assert page_of(pl, "when")["title"] != page_of(en, "when")["title"]
    assert page_of(pl, "when")["sections"][0]["name"] == steps["when"]["sections"]["cold"]["name"]
    assert all_fields(pl)["wait_on_k"]["name"] == label("wait_on_k", "pl")
    assert all_fields(en)["wait_on_k"]["name"] == label("wait_on_k", "en")
    assert "0,2 °C" in all_fields(pl)["wait_on_k"]["description"]
    assert "0.2 °C" in all_fields(en)["wait_on_k"]["description"]
    assert "0,2 °C" not in all_fields(en)["wait_on_k"]["description"]
    pl_unit = translations("pl")["selector"]["votes"]["unit_of_measurement"]["votes"]
    assert all_fields(pl)["call_on"]["selector"]["number"]["unit_of_measurement"] == pl_unit
    assert (pl["revision"], pl["level"]) == (en["revision"], en["level"])


@pytest.mark.parametrize("language", ["xx", "zz-ZZ", "tlh", "de", "en-GB", "zh-Hans"])
async def test_a_language_the_plugin_has_no_texts_for_gets_english(
    house: House, tab: Tab, language: str
) -> None:
    await running(house, ADVANCED)
    english = await tab.read(language="en")
    assert await tab.read(language=language) == english


@pytest.mark.parametrize(
    "language",
    ["", "<script>", "e", "english-with-a-very-long-tag-x", "en us", "../../etc", "pl\n", "1", "ł"],
)
async def test_something_that_is_no_language_tag_gets_the_language_of_home_assistant(
    house: House, tab: Tab, language: str
) -> None:
    await running(house, ADVANCED)
    house.hass.config.language = "pl"
    polish = await tab.read(language="pl")
    asked = await tab.read(language=language)
    assert asked == polish
    house.hass.config.language = "en"
    assert (await tab.read(language=language)) == await tab.read(language="en")


async def test_no_text_is_left_with_a_placeholder_or_a_fixed_unit_in_any_language_and_unit(
    house: House, tab: Tab, hass: HomeAssistant
) -> None:
    house.add_zone("z1", title="Zone")
    await house.setup(ADVANCED)
    for system, own, other in ((METRIC_SYSTEM, "°C", "°F"), (US_CUSTOMARY_SYSTEM, "°F", "°C")):
        hass.config.units = system
        for language in ("en", "pl"):
            texts = every_text(await tab.read(language=language))
            assert texts
            assert all("{" not in text and "}" not in text for text in texts), (language, own)
            assert not any(other in text for text in texts), (language, own, other)
            assert any(own in text for text in texts)
            assert not any(" K " in f" {text} " or text.endswith(" K") for text in texts)


async def test_in_fahrenheit_the_differences_are_shown_exactly_without_the_offset(
    house: House, tab: Tab, fahrenheit: None
) -> None:
    await running(house, ADVANCED)
    view = await tab.read()
    fields = all_fields(view)
    assert view["unit"] == "°F"
    for key in DEGREE_KEYS:
        assert fields[key]["value"] == default_shown(key, 1.8), key
        assert fields[key]["selector"]["number"]["unit_of_measurement"] == "°F"
        assert fields[key]["selector"]["number"]["step"] == FAHRENHEIT.step
    assert fields["wait_on_k"]["value"] == 0.36
    assert fields["reached_k"]["value"] == 0.09
    assert fields["partial_on_k"]["value"] == 0.27
    assert fields["power_short_on_k"]["value"] == 0.18
    assert fields["power_short_off_k"]["value"] == 0  # no 32 is ever added
    assert "0.36 °F" in fields["wait_on_k"]["description"]
    assert "70 °F" in fields["wait_on_k"]["description"]
    polish = all_fields(await tab.read(language="pl"))
    assert "0,36 °F" in polish["wait_on_k"]["description"]
    for key in NUMBERS:
        if key not in DEGREE_KEYS:
            assert fields[key]["selector"]["number"]["unit_of_measurement"] != "°F", key
            assert fields[key]["value"] == default_shown(key), key


async def test_a_stored_difference_is_shown_in_the_unit_of_the_moment(
    house: House, tab: Tab, hass: HomeAssistant
) -> None:
    await running(
        house, {"level": "advanced", "zone": {"wait_on_k": 0.35, "power_short_off_k": -0.5}}
    )
    assert all_fields(await tab.read())["power_short_off_k"]["value"] == -0.5
    hass.config.units = US_CUSTOMARY_SYSTEM
    fields = all_fields(await tab.read())
    assert fields["wait_on_k"]["value"] == 0.63
    assert fields["power_short_off_k"]["value"] == -0.9
    hass.config.units = METRIC_SYSTEM
    assert all_fields(await tab.read())["wait_on_k"]["value"] == 0.35
    assert house.options["zone"] == {"wait_on_k": 0.35, "power_short_off_k": -0.5}


# --- who may ask, and when the plugin is not there ----------------------------------------------


async def test_a_user_who_is_no_administrator_may_neither_read_nor_save(
    house: House, tab: Tab, hass_read_only_access_token: str
) -> None:
    await running(house, ADVANCED)
    view = await tab.read()
    mark = house.mark()
    tab.token = hass_read_only_access_token
    for message in (
        {"type": READ},
        tab.message("when", {"wait_min": 9}),
        tab.message("zones", {"alone": ["z1"]}, offered=["z1"]),
        tab.message("advanced_call", {"call_on": 2}),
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
    tab.view = {"revision": "x", "level": "simple"}
    assert (await tab.failure("when", {"wait_min": 9}))["code"] == "not_running"


async def test_an_entry_that_is_not_loaded_is_not_running(house: House, tab: Tab) -> None:
    settings_api.async_register(house.hass)
    assert house.entry.state is ConfigEntryState.NOT_LOADED
    assert (await tab.reply({"type": READ}))["error"]["code"] == "not_running"
    tab.view = {"revision": "x", "level": "simple"}
    mark = house.mark()
    assert (await tab.failure("when", {"wait_min": 9}))["code"] == "not_running"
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
    tab.view = {"revision": "x", "level": "simple"}
    assert (await tab.failure("when", {"wait_min": 9}))["code"] == "not_running"


async def test_an_unloaded_entry_is_not_running_and_the_next_setup_answers_again(
    house: House, tab: Tab
) -> None:
    await running(house)
    await tab.read()
    assert await house.hass.config_entries.async_unload(house.entry.entry_id)
    await house.hass.async_block_till_done()
    assert (await tab.reply({"type": READ}))["error"]["code"] == "not_running"
    mark = house.mark()
    assert (await tab.failure("when", {"wait_min": 9}))["code"] == "not_running"
    house.assert_untouched(mark)
    assert await house.hass.config_entries.async_setup(house.entry.entry_id)
    await house.hass.async_block_till_done(wait_background_tasks=True)
    await tab.read()
    await tab.ok("when", {"wait_min": 9})


async def test_a_loaded_entry_whose_runtime_has_stopped_is_not_running(
    house: House, tab: Tab
) -> None:
    runtime = await running(house)
    await tab.read()
    await runtime.async_stop()
    assert house.entry.state is ConfigEntryState.LOADED
    mark = house.mark()
    assert (await tab.reply({"type": READ}))["error"]["code"] == "not_running"
    assert (await tab.failure("when", {"wait_min": 9}))["code"] == "not_running"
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
        assert (await tab.failure("when", {"wait_min": 9}))["code"] == "not_running"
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
    await tab.ok("when", {"wait_min": 9})
    assert house.entry.options["zone"] == {"wait_s": 540.0}
    assert dict(other.options) == {}


# --- the page and the keys a save may carry -----------------------------------------------------


@pytest.mark.parametrize(
    "page",
    [
        "",
        "nowhere",
        "WHEN",
        "When",
        "when ",
        "init",
        "menu",
        "save",
        "advanced",
        "stale",
        "../when",
    ],
)
async def test_a_page_that_does_not_exist_is_refused_and_nothing_is_stored(
    house: House, tab: Tab, page: str
) -> None:
    await running(house, ADVANCED)
    await tab.read()
    mark = house.mark()
    error = await tab.failure(page, {"wait_min": 9})
    assert error["code"] == "bad_page"
    house.assert_untouched(mark)


@pytest.mark.parametrize("page", ["advanced_requests", "advanced_call", "zones", "advanced_heat"])
async def test_an_advanced_page_is_refused_at_the_simple_level(
    house: House, tab: Tab, page: str
) -> None:
    await running(house, {"level": "advanced", "zone": {"opening_s": 90.0}})
    await tab.read(level="simple")  # the page only looks at the simple level
    mark = house.mark()
    values = {"alone": []} if page == "zones" else {"opening_s": 10, "call_on": 2}
    assert (await tab.failure(page, values))["code"] == "bad_page"
    house.assert_untouched(mark)


@pytest.mark.parametrize("page", ["advanced_requests", "advanced_call", "zones", "advanced_heat"])
async def test_the_stored_level_does_not_open_an_advanced_page_the_draft_level_hides(
    house: House, tab: Tab, page: str
) -> None:
    await running(house, ADVANCED)
    await tab.read()
    mark = house.mark()
    error = await tab.failure(page, {}, level="simple")
    assert error["code"] == "bad_page"
    house.assert_untouched(mark)


@pytest.mark.parametrize(
    ("page", "key"),
    [
        ("when", "call_on"),
        ("when", "opening_s"),
        ("when", "level"),
        ("when", "restore_defaults"),
        ("when", "alone"),
        ("advanced_call", "wait_min"),
        ("advanced_requests", "call_off"),
        ("advanced_requests", "wait_on_k"),
        ("general", "wait_min"),
        ("general", "alone"),
        ("zones", "level"),
        ("zones", "wait_min"),
        ("when", "overrun_min"),
        ("advanced_call", "overrun_min"),
        ("general", "overrun_min"),
        ("zones", "overrun_min"),
        ("advanced_heat", "call_on"),
        ("advanced_heat", "wait_min"),
        ("advanced_heat", "level"),
        ("advanced_heat", "alone"),
    ],
)
async def test_a_key_of_another_page_is_refused_with_a_text_and_the_whole_page_is_not_stored(
    house: House, tab: Tab, page: str, key: str
) -> None:
    await running(house, ADVANCED)
    await tab.read()
    mark = house.mark()
    good = (
        {"alone": []}
        if page == "zones"
        else {"level": "advanced"}
        if page == "general"
        else (COMPANION[page])
    )
    errors = await tab.errors(page, {**good, key: 3}, offered=OMIT)
    assert set(errors) == {key}
    house.assert_untouched(mark)


@pytest.mark.parametrize(
    "key",
    [
        "joining",
        "zone",
        "house",
        "wait_off_k",
        "partial_off_k",
        "stale_cycles",
        "stale_default_min",
        "weight",
        "level2_shortfall_k",
        "boiler_entity_id",
        "reading",
        "",
        "__proto__",
        "<script>alert(1)</script>",
        "wait_min.x",
        "Wait_Min",
    ],
)
async def test_a_key_that_is_no_setting_is_refused_whatever_it_is_and_nothing_is_stored(
    house: House, tab: Tab, key: str
) -> None:
    await running(house, {"level": "advanced", "joining": ["z9"]})
    await tab.read()
    mark = house.mark()
    errors = await tab.errors("when", {"wait_min": 9, key: {"wait_s": 1}})
    assert set(errors) == {key}
    if key:
        assert key not in errors[key]  # a text of ours, not an echo of the key
    house.assert_untouched(mark)
    assert house.options["joining"] == ["z9"]


async def test_the_gone_settings_of_an_older_version_are_refused_not_stored(
    house: House, tab: Tab
) -> None:
    await running(house, ADVANCED)
    await tab.read()
    mark = house.mark()
    for key in ("wait_off_k", "partial_off_k"):
        errors = await tab.errors("when", {key: 0.1})
        assert set(errors) == {key}
    errors = await tab.errors("advanced_requests", {"partial_off_k": 0.1})
    assert set(errors) == {"partial_off_k"}
    house.assert_untouched(mark)


async def test_a_setting_hidden_at_the_simple_level_is_not_a_key_of_the_simple_page(
    house: House, tab: Tab
) -> None:
    await running(house, {"zone": {"reached_k": 0.1}})
    await tab.read()
    mark = house.mark()
    errors = await tab.errors("when", {"wait_min": 9, "reached_k": 0.2})
    assert set(errors) == {"reached_k"}
    house.assert_untouched(mark)
    assert house.options["zone"] == {"reached_k": 0.1}


@pytest.mark.parametrize(
    "message",
    [
        {"revision": OMIT},
        {"level": OMIT},
        {"page": OMIT},
        {"values": OMIT},
        {"revision": 5},
        {"revision": None},
        {"level": "expert"},
        {"level": None},
        {"page": 5},
        {"page": None},
        {"page": ["when"]},
        {"values": [1]},
        {"values": "wait_min"},
        {"values": None},
        {"language": 5},
        {"offered": "z1"},
        {"offered": [1]},
        {"offered": [None]},
        {"offered": {"z1": True}},
        {"revision": "x", "extra": 1},
        {"entity_id": "climate.x"},
    ],
    ids=lambda message: ",".join(f"{k}={'-' if v is OMIT else v!r}" for k, v in message.items()),
)
async def test_a_message_that_is_not_whole_is_refused_and_nothing_changes(
    house: House, tab: Tab, message: dict[str, Any]
) -> None:
    await running(house)
    before = await tab.read()
    mark = house.mark()
    reply = await tab.reply(tab.message("when", {"wait_min": 9}, **message))
    assert reply["success"] is False
    assert reply["error"]["code"] == "invalid_format"
    house.assert_untouched(mark)
    assert await tab.read() == before


# --- wrong values --------------------------------------------------------------------------------

WIRE_WRONG: list[Any] = [None, "", "7", "abc", " ", "NaN", "Infinity", True, False, [], [1], {}]
"""Wrong values a JSON message can carry for a number."""
DIRECT_WRONG: list[float | int] = [
    float("nan"),
    float("inf"),
    float("-inf"),
    10**400,
    -(10**400),
]
"""Wrong numbers JSON cannot carry: sent to the function itself."""


@pytest.mark.parametrize("key", NUMBERS)
async def test_a_number_of_the_wrong_type_is_refused_at_its_field_and_nothing_is_stored(
    house: House, tab: Tab, key: str
) -> None:
    await running(house, ADVANCED)
    await tab.read()
    mark = house.mark()
    page = PAGE_OF[key]
    for wrong in WIRE_WRONG:
        if key in OPTIONAL and wrong is None:
            continue  # an empty power field is how the criterion is switched off
        values = {**COMPANION[page], key: wrong}
        errors = await tab.errors(page, values)
        assert key in errors, (key, wrong)
        assert label(key) in errors[key], (key, wrong)
        assert set(errors) <= set(values)
        house.assert_untouched(mark)


@pytest.mark.parametrize("key", NUMBERS)
async def test_a_number_json_cannot_carry_is_refused_at_its_field_and_nothing_is_stored(
    house: House, tab: Tab, key: str
) -> None:
    await running(house, ADVANCED)
    view = await tab.read()
    mark = house.mark()
    direct = Direct(house)
    page = PAGE_OF[key]
    for wrong in DIRECT_WRONG:
        result = await direct.save(view, page, {**COMPANION[page], key: wrong})
        assert result["saved"] is False, (key, wrong)
        assert key in result["errors"], (key, wrong)
        assert label(key) in result["errors"][key]
        house.assert_untouched(mark)


@pytest.mark.parametrize("key", FLAGS)
async def test_a_flag_that_is_no_bool_is_refused_at_its_field_and_nothing_is_stored(
    house: House, tab: Tab, key: str
) -> None:
    await running(house, ADVANCED)
    await tab.read()
    mark = house.mark()
    for wrong in (0, 1, 1.0, "true", "on", "False", None, "", [], [True], {}):
        errors = await tab.errors("advanced_requests", {"opening_s": 77, key: wrong})
        assert key in errors, (key, wrong)
        assert label(key) in errors[key]
        house.assert_untouched(mark)


@pytest.mark.parametrize("wrong", ["expert", "", None, 1, True, ["advanced"], "ADVANCED", {}])
async def test_a_level_that_is_not_one_of_the_two_is_refused_at_its_field(
    house: House, tab: Tab, wrong: Any
) -> None:
    await running(house, ADVANCED)
    await tab.read()
    mark = house.mark()
    errors = await tab.errors("general", {"level": wrong})
    assert set(errors) == {"level"}
    house.assert_untouched(mark)


@pytest.mark.parametrize("wrong", ["yes", 1, 0, None, "", [], "True"])
async def test_a_restore_tick_that_is_no_bool_is_refused_and_nothing_is_restored(
    house: House, tab: Tab, wrong: Any
) -> None:
    await running(house, {"level": "advanced", "zone": {"opening_s": 90.0}, "alone": ["z1"]})
    await tab.read()
    mark = house.mark()
    errors = await tab.errors("general", {"level": "advanced", "restore_defaults": wrong})
    assert set(errors) == {"restore_defaults"}
    house.assert_untouched(mark)


@pytest.mark.parametrize(
    "wrong",
    ["z1", [1], [None], [""], [["z1"]], {"z1": True}, 5, True, ["z1", 2], [{"id": "z1"}]],
)
async def test_zones_that_are_no_list_of_ids_are_refused_and_the_stored_ones_stay(
    house: House, tab: Tab, wrong: Any
) -> None:
    await running(house, {"level": "advanced", "alone": ["z1"]})
    await tab.read()
    mark = house.mark()
    errors = await tab.errors("zones", {"alone": wrong})
    assert set(errors) == {"alone"}
    house.assert_untouched(mark)
    assert house.options["alone"] == ["z1"]


@pytest.mark.parametrize("key", NUMBERS)
@pytest.mark.parametrize("unit", ["celsius", "fahrenheit"])
async def test_just_outside_the_range_is_refused_at_its_field_with_the_range_in_the_users_unit(
    house: House, tab: Tab, hass: HomeAssistant, key: str, unit: str
) -> None:
    await running(house, ADVANCED)
    per_k = 1.8 if unit == "fahrenheit" else 1.0
    hass.config.units = US_CUSTOMARY_SYSTEM if unit == "fahrenheit" else METRIC_SYSTEM
    await tab.read()
    mark = house.mark()
    low, high = RANGES[key]
    if key in DEGREE_KEYS:
        low, high = fahr(low) if per_k != 1 else low, fahr(high) if per_k != 1 else high
        outside = (round(low - 0.01, 2), round(high + 0.01, 2))
    else:
        outside = (low - 1, high + 1)
    page = PAGE_OF[key]
    for wrong in outside:
        values = {**COMPANION[page], key: wrong}
        errors = await tab.errors(page, values)
        assert key in errors, (key, wrong)
        assert names(key, errors[key]), errors[key]
        symbol = "°F" if per_k != 1 else "°C"
        if key in DEGREE_KEYS:
            assert symbol in errors[key]
            assert ("°C" if symbol == "°F" else "°F") not in errors[key]
        assert "{" not in errors[key]
        house.assert_untouched(mark)


@pytest.mark.parametrize(("page", "values"), EDGES, ids=lambda item: str(item)[:60])
@pytest.mark.parametrize("unit", ["celsius", "fahrenheit"])
async def test_both_ends_of_every_range_are_accepted_and_come_back_as_typed(
    house: House, tab: Tab, hass: HomeAssistant, page: str, values: dict[str, Any], unit: str
) -> None:
    runtime = await running(house, ADVANCED)
    per_k = 1.8 if unit == "fahrenheit" else 1.0
    hass.config.units = US_CUSTOMARY_SYSTEM if unit == "fahrenheit" else METRIC_SYSTEM
    await tab.read()
    typed = {key: fahr(v) if key in DEGREE_KEYS and per_k != 1 else v for key, v in values.items()}
    result = await tab.ok(page, typed)
    again = all_fields(result["view"])
    for key, value in typed.items():
        assert again[key]["value"] == value, (key, value)
    for key, value in values.items():
        if key in DEGREE_KEYS:  # kelvin, exactly: the ends of the °F range are the ends in K
            group = getattr(runtime.settings, WHERE[key][0])
            assert getattr(group, WHERE[key][1]) == pytest.approx(value, abs=1e-12), key
    assert house.options["level"] == "advanced"


async def test_the_ends_of_the_fahrenheit_ranges_are_the_ends_in_kelvin_exactly(
    house: House, tab: Tab, fahrenheit: None
) -> None:
    runtime = await running(house, ADVANCED)
    await tab.read()
    await tab.ok("when", {"wait_on_k": 0.36, "reached_k": 0, "wait_min": 5})
    assert runtime.settings.zone.wait_on_k == 0.2
    assert runtime.settings.zone.reached_k == 0.0
    await tab.ok("when", {"wait_on_k": 3.6, "reached_k": 0.09, "wait_min": 5})
    assert runtime.settings.zone.wait_on_k == 2.0
    assert runtime.settings.zone.reached_k == 0.05
    await tab.ok("advanced_requests", {"power_short_on_k": 0, "power_short_off_k": -0.9})
    assert runtime.settings.zone.power_short_on_k == 0.0
    assert runtime.settings.zone.power_short_off_k == -0.5


@pytest.mark.parametrize(
    ("page", "values", "where"),
    PAIRS,
    ids=lambda item: str(sorted(item) if isinstance(item, set) else item)[:50],
)
@pytest.mark.parametrize("unit", ["celsius", "fahrenheit"])
async def test_a_pair_that_does_not_fit_is_refused_at_the_field_that_must_change(
    house: House,
    tab: Tab,
    hass: HomeAssistant,
    page: str,
    values: dict[str, Any],
    where: set[str],
    unit: str,
) -> None:
    await running(house, ADVANCED)
    if unit == "fahrenheit":
        hass.config.units = US_CUSTOMARY_SYSTEM
    await tab.read()
    mark = house.mark()
    typed = {
        key: fahr(v) if key in DEGREE_KEYS and unit == "fahrenheit" and v is not None else v
        for key, v in values.items()
    }
    errors = await tab.errors(page, {**COMPANION[page], **typed})
    assert where <= set(errors), errors
    assert set(errors) <= set(PAGE_OF) | {"base"}
    for key in where:
        assert names(key, errors[key])
    house.assert_untouched(mark)


async def test_an_error_between_two_settings_names_both_by_their_labels(
    house: House, tab: Tab
) -> None:
    await running(house, ADVANCED)
    await tab.read()
    errors = await tab.errors("advanced_call", {"call_on": 2, "call_off": 2})
    assert errors["call_off"] == error_text("not_below_on").format(
        field=label("call_off"), other=label("call_on")
    )
    errors = await tab.errors("advanced_requests", {"power_on_w": None, "power_off_w": 300})
    assert errors["power_off_w"] == error_text("power_off_without_on")
    errors = await tab.errors("advanced_requests", {"power_on_w": 1, "power_off_w": None})
    assert "power_on_w" in errors
    assert "{" not in errors["power_on_w"]
    errors = await tab.errors("when", {"wait_on_k": 0.1})
    assert errors["wait_on_k"] == error_text("out_of_range").format(
        field=label("wait_on_k"), low="0.2 °C", high="2 °C"
    )


async def test_the_error_texts_are_in_the_language_asked(house: House, tab: Tab) -> None:
    await running(house, ADVANCED)
    await tab.read()
    errors = await tab.errors("when", {"wait_on_k": 0.1}, language="pl")
    assert errors["wait_on_k"] == error_text("out_of_range", "pl").format(
        field=label("wait_on_k", "pl"), low="0,2 °C", high="2 °C"
    )
    errors = await tab.errors("when", {"wait_on_k": 0.1, "bogus": 1}, language="pl")
    assert set(errors) == {"bogus"}
    assert (
        errors["bogus"]
        == translations("pl")["selector"]["settings_error"]["options"]["unknown_field"]
    )
    errors = await tab.errors("when", {"wait_on_k": "hot"}, language="pl")
    assert label("wait_on_k", "pl") in errors["wait_on_k"]
    assert errors["wait_on_k"] != (await tab.errors("when", {"wait_on_k": "hot"}))["wait_on_k"]


async def test_two_errors_in_two_sections_are_both_collected_and_nothing_is_stored(
    house: House, tab: Tab
) -> None:
    await running(house, ADVANCED)
    await tab.read()
    mark = house.mark()
    errors = await tab.errors(
        "advanced_requests",
        {"request_on_pct": 120, "partial_on_k": 9, "opening_s": -1, "call_persist_s": 77},
    )
    assert set(errors) == {"request_on_pct", "partial_on_k", "opening_s"}
    house.assert_untouched(mark)


async def test_a_hidden_stored_setting_that_clashes_is_named_on_the_shown_one_at_the_simple_level(
    house: House, tab: Tab
) -> None:
    await running(house, {"zone": {"wait_on_k": 0.5, "reached_k": 0.2, "partial_on_k": 0.6}})
    await tab.read()
    mark = house.mark()
    errors = await tab.errors("when", {"wait_on_k": 0.2})
    assert set(errors) == {"wait_on_k"}
    assert "{" not in errors["wait_on_k"]
    assert label("wait_on_k") in errors["wait_on_k"]
    house.assert_untouched(mark)


async def test_a_stored_start_that_the_new_end_would_overtake_is_named_on_the_end(
    house: House, tab: Tab
) -> None:
    await running(
        house,
        {"level": "advanced", "zone": {"wait_on_k": 0.5, "reached_k": 0.3, "partial_on_k": 0.4}},
    )
    await tab.read()
    mark = house.mark()
    errors = await tab.errors("advanced_requests", {"partial_on_k": 0.2})
    assert set(errors) == {"partial_on_k"}
    house.assert_untouched(mark)


async def test_an_error_on_no_field_of_the_page_stands_under_base_and_nothing_is_stored(
    house: House, tab: Tab
) -> None:
    await running(house, ADVANCED)
    await tab.read()
    mark = house.mark()
    problem = ("advanced_call", {"call_off": "out_of_range"})
    from custom_components.vtherm_fine_grained_demand.options import Step

    with patch.object(settings_api, "first_problem", return_value=(Step(problem[0]), problem[1])):
        errors = await tab.errors("when", {"wait_min": 9})
    assert set(errors) == {"base"}
    house.assert_untouched(mark)


# --- valid saves --------------------------------------------------------------------------------


async def test_a_valid_save_is_stored_returns_the_new_view_and_the_next_save_follows_from_it(
    house: House, tab: Tab
) -> None:
    await running(house)
    await tab.read()
    result = await tab.ok("when", {"wait_on_k": 0.5, "wait_min": 10})
    assert set(result) == {"saved", "view"}
    assert house.options["zone"] == {"wait_on_k": 0.5, "wait_s": 600.0}
    assert values_of(result["view"], "when") == {"wait_on_k": 0.5, "wait_min": 10}
    assert result["view"] == await tab.read()  # what a fresh reading says
    await tab.ok("when", {"wait_min": 12})  # no new reading between the two saves
    assert house.options["zone"] == {"wait_on_k": 0.5, "wait_s": 720.0}
    await tab.ok("when", {"wait_on_k": default_shown("wait_on_k")})  # the default is not stored
    assert house.options["zone"] == {"wait_s": 720.0}


async def test_a_page_saved_with_part_of_its_values_keeps_the_others_as_stored(
    house: House, tab: Tab
) -> None:
    await running(house, {"zone": {"wait_on_k": 0.5, "wait_s": 600.0}})
    await tab.read()
    await tab.ok("when", {"wait_min": 7})
    assert house.options["zone"] == {"wait_on_k": 0.5, "wait_s": 420.0}


async def test_a_save_of_an_empty_page_changes_nothing_in_the_settings(
    house: House, tab: Tab
) -> None:
    await running(house, {"zone": {"wait_on_k": 0.5}})
    await tab.read()
    await tab.ok("when", {})
    assert house.options["zone"] == {"wait_on_k": 0.5}
    assert (house.options["level"], house.options["alone"]) == ("simple", [])


async def test_a_save_stores_the_page_at_the_level_it_was_shown_and_reading_never_does(
    house: House, tab: Tab
) -> None:
    await running(house)
    await tab.read(level="advanced")
    assert house.options.get("level", "simple") == "simple"
    result = await tab.ok("advanced_call", {"call_on": 2, "call_off": 1})
    assert (house.options["level"], result["view"]["stored_level"]) == ("advanced", "advanced")
    assert house.options["house"] == {"call_on": 2.0, "call_off": 1.0}
    await tab.read(level="simple")
    result = await tab.ok("when", {"wait_min": 8})
    assert house.options["level"] == "simple"
    assert house.options["house"] == {"call_on": 2.0, "call_off": 1.0}  # hidden, still working


async def test_the_level_alone_is_saved_from_the_general_page(house: House, tab: Tab) -> None:
    await running(house)
    await tab.read()
    result = await tab.ok("general", {"level": "advanced", "restore_defaults": False})
    assert house.options["level"] == "advanced"
    assert [page["id"] for page in result["view"]["pages"]] == PAGES_ADVANCED
    await tab.ok("general", {"level": "simple"})
    assert house.options["level"] == "simple"
    assert "restore_defaults" not in house.options


async def test_the_zone_ticks_are_saved_sorted_and_without_doubles(house: House, tab: Tab) -> None:
    house.add_zone("zb", title="B")
    house.add_zone("za", title="A")
    await house.setup(ADVANCED)
    await tab.read()
    await tab.ok("zones", {"alone": ["zb", "za", "zb"]}, offered=["za", "zb"])
    assert house.options["alone"] == ["za", "zb"]
    await tab.ok("zones", {"alone": []}, offered=["za", "zb"])
    assert house.options["alone"] == []


async def test_a_zone_that_became_counted_meanwhile_is_not_unticked_by_a_page_that_did_not_offer_it(
    house: House, tab: Tab, hass: HomeAssistant
) -> None:
    house.add_zone("za", title="A")
    house.add_zone("zb", title="B", counted=False)
    await house.setup({"level": "advanced", "alone": ["zb"]})
    view = await tab.read()
    offered = [
        o["value"] for o in fields_of(page_of(view, "zones"))[0]["selector"]["select"]["options"]
    ]
    assert offered == ["za"]
    vt_entry = hass.config_entries.async_get_entry("zb")
    assert vt_entry is not None
    hass.config_entries.async_update_entry(
        vt_entry, data={**vt_entry.data, "used_by_controls_central_boiler": True}
    )
    await tab.ok("zones", {"alone": ["za"]}, offered=offered)
    assert house.options["alone"] == ["za", "zb"]


async def test_without_the_offered_ids_the_zones_offered_now_are_the_ones_the_save_answers(
    house: House, tab: Tab, hass: HomeAssistant
) -> None:
    house.add_zone("za", title="A")
    house.add_zone("zb", title="B", counted=False)
    await house.setup({"level": "advanced", "alone": ["zb"]})
    await tab.read()
    vt_entry = hass.config_entries.async_get_entry("zb")
    assert vt_entry is not None
    hass.config_entries.async_update_entry(
        vt_entry, data={**vt_entry.data, "used_by_controls_central_boiler": True}
    )
    await tab.ok("zones", {"alone": ["za"]})
    assert house.options["alone"] == ["za"]  # zb is on offer now and was not ticked in the answer


async def test_a_stored_zone_that_vt_no_longer_has_is_dropped_by_the_save(
    house: House, tab: Tab
) -> None:
    house.add_zone("za", title="A")
    await house.setup({"level": "advanced", "alone": ["za", "deleted"]})
    view = await tab.read()
    assert fields_of(page_of(view, "zones"))[0]["value"] == ["za"]
    await tab.ok("zones", {"alone": ["za"]}, offered=["za"])
    assert house.options["alone"] == ["za"]


@pytest.mark.parametrize("offered", [["za", "zb"], [], None])
async def test_a_zones_save_without_an_answer_about_the_ticks_leaves_them(
    house: House, tab: Tab, offered: list[str] | None
) -> None:
    house.add_zone("za", title="A")
    house.add_zone("zb", title="B")
    await house.setup({"level": "advanced", "alone": ["zb"]})
    await tab.read()
    extra = {} if offered is None else {"offered": offered}
    await tab.ok("zones", {}, **extra)
    assert house.options["alone"] == ["zb"]


async def test_an_id_the_page_never_offered_is_not_stored_as_a_zone(house: House, tab: Tab) -> None:
    house.add_zone("za", title="A")
    await house.setup(ADVANCED)
    await tab.read()
    await tab.ok("zones", {"alone": ["za", "ghost", "z1"]}, offered=["za"])
    assert house.options["alone"] == ["za"]


async def test_a_zone_id_that_was_never_a_zone_is_not_stored_even_when_the_message_says_offered(
    house: House, tab: Tab
) -> None:
    house.add_zone("za", title="A")
    await house.setup(ADVANCED)
    await tab.read()
    await tab.ok("zones", {"alone": ["ghost"]}, offered=["ghost"])
    assert house.options["alone"] == []


async def test_a_zone_page_saved_with_a_thermostat_that_is_not_counted_keeps_it_out(
    house: House, tab: Tab
) -> None:
    house.add_zone("za", title="A")
    house.add_zone("zc", title="C", counted=False)
    await house.setup(ADVANCED)
    await tab.read()
    await tab.ok("zones", {"alone": ["za", "zc"]})
    assert house.options["alone"] == ["za"]


async def test_the_zone_ids_offered_matter_only_on_the_zone_page(house: House, tab: Tab) -> None:
    await running(house, ADVANCED)
    await tab.read()
    await tab.ok("when", {"wait_min": 9}, offered=["z1", "ghost"])
    assert house.options["zone"] == {"wait_s": 540.0}
    assert house.options["alone"] == []


async def test_restoring_the_defaults_clears_the_advanced_settings_and_keeps_the_simple_ones(
    house: House, tab: Tab
) -> None:
    stored = {
        "level": "advanced",
        "alone": ["z1"],
        "zone": {
            "wait_on_k": 0.5,
            "wait_s": 600.0,
            "reached_k": 0.1,
            "demand_rule": False,
            "opening_s": 60.0,
            "partial_on_k": 0.4,
        },
        "house": {"power_on_w": 1000.0, "power_off_w": 600.0, "call_on": 2.0},
        "joining": ["z9"],
    }
    await running(house, stored)
    await tab.read()
    await tab.ok("general", {"level": "advanced", "restore_defaults": True})
    options = house.options
    assert options["zone"] == {"wait_on_k": 0.5, "wait_s": 600.0}  # the simple ones stay
    assert options["alone"] == []
    assert "house" not in options
    assert options["joining"] == ["z9"]
    assert options["level"] == "advanced"
    assert "restore_defaults" not in options


async def test_without_the_tick_nothing_is_restored(house: House, tab: Tab) -> None:
    stored = {"level": "advanced", "alone": ["z1"], "zone": {"demand_rule": False}}
    await running(house, stored)
    await tab.read()
    for values in ({"level": "advanced"}, {"level": "advanced", "restore_defaults": False}, {}):
        await tab.ok("general", values)
        assert house.options["zone"] == {"demand_rule": False}
        assert house.options["alone"] == ["z1"]


async def test_restoring_while_leaving_for_the_simple_level_restores_and_switches_the_level(
    house: House, tab: Tab
) -> None:
    await running(house, {"level": "advanced", "zone": {"opening_s": 60.0}})
    await tab.read()
    await tab.ok("general", {"level": "simple", "restore_defaults": True})
    assert house.options["level"] == "simple"
    assert "zone" not in house.options


async def test_a_restore_that_leaves_a_simple_setting_that_no_longer_fits_is_refused(
    house: House, tab: Tab
) -> None:
    """With the real ranges this cannot happen; with an advanced default that moved, it must not
    be stored: the conflict is named on the restore tick."""
    stored = {"level": "advanced", "zone": {"wait_on_k": 0.2, "reached_k": 0.1, "opening_s": 60.0}}
    await running(house, stored)
    await tab.read()
    mark = house.mark()
    from custom_components.vtherm_fine_grained_demand import options as options_module

    real = options_module.zone_errors

    def moved(params: ZoneParams) -> list[str]:
        names = real(params)
        if params.reached_k == ZONE.reached_k and params.wait_on_k < 0.3:
            names.append("wait_on_k")
        return names

    with patch.object(options_module, "zone_errors", moved):
        errors = await tab.errors("general", {"level": "advanced", "restore_defaults": True})
    assert set(errors) == {"restore_defaults"}
    assert "{" not in errors["restore_defaults"]
    house.assert_untouched(mark)


async def test_the_power_pair_is_saved_with_its_automatic_stop_and_cleared_when_emptied(
    house: House, tab: Tab
) -> None:
    await running(house, ADVANCED)
    await tab.read()
    await tab.ok("advanced_requests", {"power_on_w": 1000, "power_off_w": None})
    assert house.options["house"] == {"power_on_w": 1000.0, "power_off_w": 700.0}
    fields = all_fields(await tab.read())
    assert (fields["power_on_w"]["value"], fields["power_off_w"]["value"]) == (1000, 700)
    await tab.ok("advanced_requests", {"power_on_w": 2000, "power_off_w": 1500})
    assert house.options["house"] == {"power_on_w": 2000.0, "power_off_w": 1500.0}
    await tab.ok("advanced_requests", {"power_on_w": None, "power_off_w": None})
    assert "house" not in house.options
    await tab.ok("advanced_requests", {"power_on_w": 2, "power_off_w": None})
    assert house.options["house"] == {"power_on_w": 2.0, "power_off_w": 1.0}


async def test_a_power_pair_missing_from_the_values_is_taken_as_emptied(
    house: House, tab: Tab
) -> None:
    """The options flow reads an empty field as no key at all: a page saved without the pair
    switches the criterion off, as the flow does. The tab sends every field (None when empty)."""
    await running(
        house, {"level": "advanced", "house": {"power_on_w": 1000.0, "power_off_w": 700.0}}
    )
    await tab.read()
    await tab.ok("advanced_requests", {"opening_s": 90})
    assert "house" not in house.options


async def test_other_stored_keys_and_the_zones_switches_are_kept_by_every_save(
    house: House, tab: Tab
) -> None:
    stored = {
        "level": "advanced",
        "joining": ["z1", "z7"],
        "somebody_elses": {"kept": [1, 2]},
        "boiler_entity_id": "switch.old",
        "reading": {"old": True},
    }
    await running(house, stored)
    await tab.read()
    for page, values in (
        ("when", {"wait_min": 9}),
        ("advanced_requests", {"opening_s": 90}),
        ("advanced_call", {"call_on": 2, "call_off": 1}),
        ("zones", {"alone": ["z1"]}),
        ("general", {"level": "simple"}),
    ):
        await tab.ok(page, values, offered=["z1"] if page == "zones" else OMIT)
        options = house.options
        assert options["joining"] == ["z1", "z7"]
        assert options["somebody_elses"] == {"kept": [1, 2]}
        assert "boiler_entity_id" not in options  # of an older version: dropped, as the flow does
        assert "reading" not in options


async def test_a_damaged_stored_option_is_read_as_its_default_and_a_save_stores_it_clean(
    house: House, tab: Tab
) -> None:
    damaged = {
        "level": 5,
        "alone": "z1",
        "zone": {"wait_on_k": "hot", "wait_s": float("inf"), "opening_s": 90.0},
        "house": "broken",
    }
    await running(house, damaged)
    view = await tab.read()
    assert (view["level"], view["stored_level"]) == ("simple", "simple")
    assert values_of(view, "when") == {
        "wait_on_k": default_shown("wait_on_k"),
        "wait_min": default_shown("wait_min"),
    }
    await tab.ok("when", {"wait_min": 9})
    assert house.options["zone"] == {"opening_s": 90.0, "wait_s": 540.0}
    assert house.options["level"] == "simple"
    assert house.options["alone"] == []
    assert "house" not in house.options


# --- stored as the options flow stores it -------------------------------------------------------


class Walk:
    """The options flow, walked as the user does: a menu, a part, the answer, and "save"."""

    def __init__(self, house: House) -> None:
        self.hass = house.hass
        self.entry = house.entry
        self.manager = house.hass.config_entries.options
        self.menu: Any = None

    async def open(self) -> Any:
        self.menu = await self.manager.async_init(self.entry.entry_id)
        assert self.menu["type"] is FlowResultType.MENU
        return self.menu

    async def pick(self, option: str) -> Any:
        if option == "general" and "general" not in self.menu["menu_options"]:
            option = "general_hidden"  # the simple level with advanced settings stored
        return await self.manager.async_configure(self.menu["flow_id"], {"next_step_id": option})

    async def part(self, option: str, answers: Mapping[str, Any], *, advanced: bool) -> None:
        if advanced:
            sub = await self.pick("advanced")
            assert sub["type"] is FlowResultType.MENU
        form = await (self.pick(option) if not advanced else self._pick_in(sub, option))
        assert form["type"] is FlowResultType.FORM, form
        assert not form.get("errors"), form["errors"]
        back = await self.manager.async_configure(form["flow_id"], dict(answers))
        assert back["type"] is FlowResultType.MENU, back
        if advanced:
            back = await self.manager.async_configure(back["flow_id"], {"next_step_id": "back"})
            assert back["type"] is FlowResultType.MENU, back
        self.menu = back

    async def _pick_in(self, sub: Any, option: str) -> Any:
        return await self.manager.async_configure(sub["flow_id"], {"next_step_id": option})

    async def save(self) -> Any:
        return await self.pick("save")


def nested(page: Mapping[str, Any], values: Mapping[str, Any]) -> dict[str, Any]:
    """The answers of a form with sections, as Home Assistant sends them: by section; a power
    field left empty is not sent."""
    answers: dict[str, Any] = {}
    for section in page["sections"]:
        part = {
            item["key"]: values[item["key"]]
            for item in section["fields"]
            if values.get(item["key"]) is not None
        }
        if section["id"] is None:
            answers.update(part)
        else:
            answers[section["id"]] = part
    return answers


INITIAL_SIMPLE: dict[str, Any] = {
    "level": "simple",
    "alone": ["z1"],
    "zone": {"reached_k": 0.1, "opening_s": 90.0},
    "house": {"power_on_w": 1000.0, "power_off_w": 600.0},
    "joining": ["z2"],
    "somebody_elses": 5,
}
INITIAL_ADVANCED: dict[str, Any] = {
    **INITIAL_SIMPLE,
    "level": "advanced",
    "zone": {
        "wait_on_k": 0.35,
        "wait_s": 480.0,
        "reached_k": 0.1,
        "opening_s": 90.0,
        "demand_rule": False,
    },
}

INITIAL_PUMP: dict[str, Any] = {
    **INITIAL_ADVANCED,
    "heat": {"overrun_s": 600.0, "pump_entity_id": PUMP},
}
INITIAL_SIMPLE_PUMP: dict[str, Any] = {
    **INITIAL_SIMPLE,
    "heat": {"overrun_s": 600.0, "pump_entity_id": PUMP},
}

SCENARIOS: list[tuple[str, dict[str, Any], str, dict[str, Any], bool]] = [
    ("simple-when", INITIAL_SIMPLE, "when", {"wait_on_k": 0.5, "wait_min": 10}, True),
    ("simple-when-same", INITIAL_SIMPLE, "when", {}, False),
    ("simple-level", INITIAL_SIMPLE, "general", {"level": "advanced"}, True),
    ("simple-restore", INITIAL_SIMPLE, "general", {"restore_defaults": True}, True),
    ("advanced-when", INITIAL_ADVANCED, "when", {"wait_on_k": 0.4, "reached_k": 0.1}, True),
    (
        "advanced-requests",
        INITIAL_ADVANCED,
        "advanced_requests",
        {
            "demand_rule": True,
            "request_on_pct": 80,
            "request_off_pct": 5,
            "lasting": True,
            "lasting_on_pct": 40,
            "lasting_off_pct": 10,
            "partial_shortfall": False,
            "partial_on_k": 0.5,
            "power_on_w": 2000,
            "power_off_w": 1500,
            "power_short_on_k": 0.2,
            "power_short_off_k": 0.05,
            "call_persist_s": 60,
            "opening_s": 120,
            "zone_persist_s": 30,
        },
        True,
    ),
    (
        "advanced-power-start-only",
        INITIAL_ADVANCED,
        "advanced_requests",
        {"power_on_w": 3000, "power_off_w": None},
        True,
    ),
    (
        "advanced-power-off",
        INITIAL_ADVANCED,
        "advanced_requests",
        {"power_on_w": None, "power_off_w": None},
        True,
    ),
    ("advanced-requests-same", INITIAL_ADVANCED, "advanced_requests", {}, False),
    ("advanced-call", INITIAL_ADVANCED, "advanced_call", {"call_on": 2.5, "call_off": 1.5}, True),
    ("advanced-zones", INITIAL_ADVANCED, "zones", {"alone": ["z2"]}, True),
    ("advanced-zones-none", INITIAL_ADVANCED, "zones", {"alone": []}, True),
    ("advanced-restore", INITIAL_ADVANCED, "general", {"restore_defaults": True}, True),
    ("advanced-to-simple", INITIAL_ADVANCED, "general", {"level": "simple"}, True),
    ("advanced-heat", INITIAL_ADVANCED, "advanced_heat", {"overrun_min": 10}, True),
    ("advanced-heat-same", INITIAL_ADVANCED, "advanced_heat", {}, False),
    ("advanced-heat-zero", INITIAL_ADVANCED, "advanced_heat", {"overrun_min": 0}, True),
    ("advanced-heat-pump-minutes", INITIAL_PUMP, "advanced_heat", {"overrun_min": 3}, True),
    ("advanced-heat-pump-same", INITIAL_PUMP, "advanced_heat", {}, False),
    (
        "advanced-heat-pump-default-minutes",
        INITIAL_PUMP,
        "advanced_heat",
        {"overrun_min": HeatParams().overrun_s / 60},
        True,
    ),
    ("advanced-restore-with-a-pump", INITIAL_PUMP, "general", {"restore_defaults": True}, True),
    (
        "simple-restore-with-a-pump",
        INITIAL_SIMPLE_PUMP,
        "general",
        {"restore_defaults": True},
        True,
    ),
]


@pytest.mark.parametrize("unit", ["celsius", "fahrenheit"])
@pytest.mark.parametrize(
    ("initial", "page", "overrides", "changes"),
    [item[1:] for item in SCENARIOS],
    ids=[item[0] for item in SCENARIOS],
)
async def test_a_save_in_the_tab_stores_exactly_what_the_options_flow_stores_for_the_same_answers(
    house: House,
    tab: Tab,
    hass: HomeAssistant,
    initial: dict[str, Any],
    page: str,
    overrides: dict[str, Any],
    changes: bool,
    unit: str,
) -> None:
    house.add_zone("z1", title="One")
    house.add_zone("z2", title="Two")
    await house.setup(copy.deepcopy(initial))
    if unit == "fahrenheit":
        hass.config.units = US_CUSTOMARY_SYSTEM
    view = await tab.read()
    answers = {
        **values_of(view, page),
        **{
            key: fahr(v) if key in DEGREE_KEYS and unit == "fahrenheit" and v is not None else v
            for key, v in overrides.items()
        },
    }
    if page == "general":
        answers = {"level": answers["level"], "restore_defaults": answers["restore_defaults"]}
    start = house.options
    await tab.ok(page, answers, **({"offered": ["z1", "z2"]} if page == "zones" else {}))
    by_tab = house.options
    assert (by_tab != start) is changes

    hass.config_entries.async_update_entry(house.entry, options=start)
    await hass.async_block_till_done()
    walk = Walk(house)
    await walk.open()
    advanced = page in ("advanced_requests", "advanced_call", "zones", "advanced_heat")
    form = answers if page in ("general", "zones") else nested(page_of(view, page), answers)
    if page == "advanced_heat" and "pump_entity_id" in start.get("heat", {}):
        # the tab never sends the pump and keeps it; the form shows it and is sent it back
        form = {**form, "pump_entity": start["heat"]["pump_entity_id"]}
    await walk.part(page, form, advanced=advanced)
    saved = await walk.save()
    assert saved["type"] is FlowResultType.CREATE_ENTRY, saved
    assert house.options == by_tab


# --- the unit, the revision, no drift -----------------------------------------------------------


def test_the_revision_of_a_view_covers_the_stored_settings_and_the_unit() -> None:
    options: dict[str, Any] = {"level": "advanced", "zone": {"wait_on_k": 0.4}, "alone": ["a"]}
    first = settings_api.view_revision(options, CELSIUS)
    assert settings_api.view_revision(copy.deepcopy(options), CELSIUS) == first
    assert settings_api.view_revision(options, FAHRENHEIT) != first
    assert settings_api.view_revision({**options, "zone": {"wait_on_k": 0.41}}, CELSIUS) != first
    assert settings_api.view_revision({**options, "level": "simple"}, CELSIUS) != first
    assert settings_api.view_revision({**options, "alone": []}, CELSIUS) != first
    assert settings_api.view_revision({**options, "joining": ["a", "b"]}, CELSIUS) == first
    assert settings_api.view_revision({**options, "other": 1}, CELSIUS) == first


@pytest.mark.parametrize("options", [None, "text", 5, [], {"zone": "broken"}, {"level": None}])
def test_the_revision_of_damaged_options_is_still_a_text_and_never_raises(options: object) -> None:
    for degrees in (CELSIUS, FAHRENHEIT):
        first = settings_api.view_revision(options, degrees)
        assert isinstance(first, str)
        assert first
        assert settings_api.view_revision(options, degrees) == first
    assert isinstance(revision(options), str)


def test_the_revision_reads_the_options_as_the_plugin_judges_them() -> None:
    assert revision({}) == revision({"level": "simple", "alone": []})
    assert revision({"zone": {"wait_on_k": 0.2}}) == revision({})  # the default is the absent
    assert revision({"zone": {"wait_on_k": 0.4}}) != revision({})


async def test_a_save_made_from_old_settings_is_refused_as_changed_and_nothing_is_stored(
    house: House, tab: Tab
) -> None:
    await running(house)
    old = await tab.read()
    await tab.ok("when", {"wait_min": 9})
    tab.view = old
    mark = house.mark()
    error = await tab.failure("when", {"wait_min": 12})
    assert error["code"] == settings_api.CHANGED
    house.assert_untouched(mark)
    assert house.options["zone"] == {"wait_s": 540.0}
    await tab.read()  # the page loads the new values and can be saved again
    await tab.ok("when", {"wait_min": 12})
    assert house.options["zone"] == {"wait_s": 720.0}


@pytest.mark.parametrize("wrong", ["", "0", "x" * 100, "ÿ", "0000000000000000", None])
async def test_a_revision_that_is_not_the_one_read_is_refused_as_changed(
    house: House, tab: Tab, wrong: Any
) -> None:
    await running(house)
    await tab.read()
    mark = house.mark()
    if wrong is None:
        reply = await tab.save("when", {"wait_min": 9}, revision=None)
        assert reply["error"]["code"] == "invalid_format"
    else:
        assert (await tab.failure("when", {"wait_min": 9}, revision=wrong))["code"] == "changed"
    house.assert_untouched(mark)


async def test_the_revision_is_checked_before_the_page_and_before_the_values(
    house: House, tab: Tab
) -> None:
    await running(house, ADVANCED)
    old = await tab.read()
    await tab.ok("when", {"wait_min": 9})
    tab.view = old
    mark = house.mark()
    assert (await tab.failure("nowhere", {"x": 1}))["code"] == "changed"
    assert (await tab.failure("when", {"bogus": 1}))["code"] == "changed"
    house.assert_untouched(mark)


async def test_a_save_after_another_one_with_the_same_values_still_needs_a_new_reading(
    house: House, tab: Tab
) -> None:
    await running(house)
    old = await tab.read()
    await tab.ok("when", {"wait_min": 9})
    await tab.ok("when", {"wait_min": 5})  # back to the first settings
    tab.view = old
    await tab.ok("when", {"wait_min": 6})  # the same settings again: the same revision
    assert house.options["zone"] == {"wait_s": 360.0}


async def test_a_save_made_after_the_unit_changed_is_refused_as_changed_and_stores_nothing(
    house: House, tab: Tab, hass: HomeAssistant
) -> None:
    await running(house, {"zone": {"wait_on_k": 0.35}})
    await tab.read()
    hass.config.units = US_CUSTOMARY_SYSTEM
    mark = house.mark()
    error = await tab.failure("when", {"wait_on_k": 0.54, "wait_min": 9})
    assert error["code"] == "changed"
    house.assert_untouched(mark)
    hass.config.units = METRIC_SYSTEM
    await tab.ok("when", {"wait_min": 9})  # the unit is back: the same page is valid again
    assert house.options["zone"] == {"wait_on_k": 0.35, "wait_s": 540.0}


async def test_after_the_unit_changed_a_new_reading_saves_in_the_new_unit_and_the_value_is_kept(
    house: House, tab: Tab, hass: HomeAssistant
) -> None:
    await running(house, {"zone": {"wait_on_k": 0.35}})
    await tab.read()
    hass.config.units = US_CUSTOMARY_SYSTEM
    view = await tab.read()
    assert values_of(view, "when")["wait_on_k"] == 0.63
    await tab.ok("when", values_of(view, "when"))
    assert house.options["zone"] == {"wait_on_k": 0.35}  # no drift: 0.63 °F is 0.35 K as it was
    await tab.ok("when", {"wait_on_k": 1.8, "wait_min": 5})
    assert house.options["zone"] == {"wait_on_k": 1.0}


async def test_a_page_saved_unchanged_ten_times_in_each_unit_moves_no_stored_value(
    house: House, tab: Tab, hass: HomeAssistant
) -> None:
    stored = {
        "level": "advanced",
        "alone": ["z1"],
        "zone": {
            "wait_on_k": 0.35,
            "wait_s": 480.0,
            "reached_k": 0.07,
            "request_on": 0.91,
            "request_off": 0.07,
            "lasting_on": 0.33,
            "partial_on_k": 0.31,
            "power_short_on_k": 0.17,
            "power_short_off_k": -0.07,
            "opening_s": 95.0,
            "persist_s": 77.0,
        },
        "house": {
            "power_on_w": 1234.0,
            "power_off_w": 777.0,
            "persist_s": 45.0,
            "call_on": 1.5,
            "call_off": 0.5,
        },
    }
    await running(house, stored)
    before = house.options
    for system in (US_CUSTOMARY_SYSTEM, METRIC_SYSTEM, US_CUSTOMARY_SYSTEM):
        hass = house.hass
        hass.config.units = system
        for _ in range(10):
            view = await tab.read()
            for page in PAGES_ADVANCED:
                values = values_of(view, page)
                await tab.ok(page, values, offered=["z1"] if page == "zones" else OMIT)
                assert house.options == before, (system, page)
            assert (await tab.read())["revision"] == view["revision"]


CONVERSIONS: list[tuple[str, dict[str, Any], dict[str, float]]] = [
    ("when", {"wait_on_k": 0.36}, {"wait_on_k": 0.2}),
    ("when", {"wait_on_k": 0.9}, {"wait_on_k": 0.5}),
    ("when", {"wait_on_k": 1.8}, {"wait_on_k": 1.0}),
    ("when", {"wait_on_k": 3.6}, {"wait_on_k": 2.0}),
    ("when", {"reached_k": 0}, {"reached_k": 0.0}),
    ("when", {"reached_k": 0.18}, {"reached_k": 0.1}),
    ("when", {"wait_on_k": 1.8, "reached_k": 0.18}, {"wait_on_k": 1.0, "reached_k": 0.1}),
    ("advanced_requests", {"partial_on_k": 0.18}, {"partial_on_k": 0.1}),
    ("advanced_requests", {"partial_on_k": 0.9}, {"partial_on_k": 0.5}),
    ("advanced_requests", {"partial_on_k": 3.6}, {"partial_on_k": 2.0}),
    ("advanced_requests", {"power_short_on_k": 0.36}, {"power_short_on_k": 0.2}),
    ("advanced_requests", {"power_short_on_k": 3.6}, {"power_short_on_k": 2.0}),
    (
        "advanced_requests",
        {"power_short_on_k": 0, "power_short_off_k": -0.9},
        {"power_short_on_k": 0.0, "power_short_off_k": -0.5},
    ),
    (
        "advanced_requests",
        {"power_short_on_k": 3.6, "power_short_off_k": 3.51},
        {"power_short_on_k": 2.0, "power_short_off_k": 1.95},
    ),
]
"""What is typed in °F (two decimals), and the kelvin the plugin then works with: exact."""


@pytest.mark.parametrize(("page", "typed", "kelvin"), CONVERSIONS, ids=lambda item: str(item)[:50])
async def test_a_difference_typed_in_fahrenheit_is_stored_in_kelvin_and_comes_back_the_same(
    house: House,
    tab: Tab,
    fahrenheit: None,
    page: str,
    typed: dict[str, Any],
    kelvin: dict[str, float],
) -> None:
    runtime = await running(house, ADVANCED)
    await tab.read()
    result = await tab.ok(page, typed)
    for key, expected in kelvin.items():
        group = getattr(runtime.settings, WHERE[key][0])
        assert getattr(group, WHERE[key][1]) == expected, key
        assert all_fields(result["view"])[key]["value"] == typed[key], key


async def test_zero_is_zero_in_fahrenheit_and_a_negative_end_is_not_shifted(
    house: House, tab: Tab, fahrenheit: None
) -> None:
    await running(house, ADVANCED)
    await tab.read()
    await tab.ok("advanced_requests", {"power_short_on_k": 0, "power_short_off_k": -0.9})
    assert house.options["zone"] == {"power_short_on_k": 0.0, "power_short_off_k": -0.5}
    fields = all_fields(await tab.read())
    assert (fields["power_short_on_k"]["value"], fields["power_short_off_k"]["value"]) == (0, -0.9)


# --- two editors --------------------------------------------------------------------------------


async def test_the_options_flow_after_a_save_in_the_tab_ends_changed_elsewhere_and_stores_nothing(
    house: House, tab: Tab
) -> None:
    await running(house, {"zone": {"wait_on_k": 0.4}})
    await tab.read()
    walk = Walk(house)
    await walk.open()
    await tab.ok("when", {"wait_min": 9})
    after_tab = house.options
    mark = house.mark()
    result = await walk.save()
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "changed_elsewhere"
    house.assert_untouched(mark)
    assert after_tab["zone"] == {"wait_on_k": 0.4, "wait_s": 540.0}


async def test_the_options_flow_changed_in_a_part_still_ends_changed_elsewhere_after_a_tab_save(
    house: House, tab: Tab
) -> None:
    await running(house)
    await tab.read()
    walk = Walk(house)
    await walk.open()
    answers = nested(page_of(tab.view, "when"), {"wait_on_k": 0.5, "wait_min": 7})
    await walk.part("when", answers, advanced=False)
    await tab.ok("when", {"wait_min": 9})
    mark = house.mark()
    result = await walk.save()
    assert (result["type"], result["reason"]) == (FlowResultType.ABORT, "changed_elsewhere")
    house.assert_untouched(mark)
    assert house.options["zone"] == {"wait_s": 540.0}  # what the flow had changed is not stored


async def test_the_options_flow_with_nothing_changed_meanwhile_saves_as_it_always_did(
    house: House, tab: Tab
) -> None:
    await running(house, {"zone": {"wait_on_k": 0.4}})
    walk = Walk(house)
    await walk.open()
    await walk.part("when", {"cold": {"wait_on_k": 0.5, "wait_min": 7}}, advanced=False)
    result = await walk.save()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert house.options["zone"] == {"wait_on_k": 0.5, "wait_s": 420.0}


async def test_a_tab_that_read_before_the_options_flow_saved_is_refused_as_changed(
    house: House, tab: Tab
) -> None:
    await running(house)
    await tab.read()
    walk = Walk(house)
    await walk.open()
    await walk.part("when", {"cold": {"wait_on_k": 0.5, "wait_min": 7}}, advanced=False)
    assert (await walk.save())["type"] is FlowResultType.CREATE_ENTRY
    mark = house.mark()
    assert (await tab.failure("when", {"wait_min": 9}))["code"] == "changed"
    house.assert_untouched(mark)
    await tab.read()
    await tab.ok("when", {"wait_min": 9})
    assert house.options["zone"] == {"wait_on_k": 0.5, "wait_s": 540.0}


async def test_a_flow_that_changed_nothing_is_aborted_all_the_same_when_the_tab_saved(
    house: House, tab: Tab
) -> None:
    await running(house)
    await tab.read()
    walk = Walk(house)
    await walk.open()
    await tab.ok("advanced_call", {"call_on": 1, "call_off": 0}, level="advanced")
    result = await walk.save()
    assert (result["type"], result["reason"]) == (FlowResultType.ABORT, "changed_elsewhere")


async def test_the_zones_switch_changes_neither_the_options_flow_nor_the_tab(
    house: House, tab: Tab, hass: HomeAssistant
) -> None:
    await running(house, {"zone": {"wait_on_k": 0.4}})
    await tab.read()
    walk = Walk(house)
    await walk.open()
    await walk.part("when", {"cold": {"wait_on_k": 0.5, "wait_min": 7}}, advanced=False)
    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": house.switch_entity()}, blocking=True
    )
    await hass.async_block_till_done()
    assert house.options["joining"] == ["z1"]
    revision_now = revision(house.entry.options)
    assert (await walk.save())["type"] is FlowResultType.CREATE_ENTRY
    assert house.options["joining"] == ["z1"]
    assert house.options["zone"] == {"wait_on_k": 0.5, "wait_s": 420.0}
    assert revision(house.entry.options) != revision_now
    # the page read before the switch was turned: it saves, and the switch's write stays
    tab.view = await tab.read()
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": house.switch_entity()}, blocking=True
    )
    await hass.async_block_till_done()
    assert "joining" not in house.options
    await tab.ok("when", {"wait_min": 9})
    assert "joining" not in house.options
    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": house.switch_entity()}, blocking=True
    )
    await hass.async_block_till_done()
    await tab.ok("when", {"wait_min": 10})  # the switch turned between: still not "changed"
    assert house.options["joining"] == ["z1"]


async def test_two_saves_at_once_from_the_same_reading_store_one_and_refuse_the_other(
    house: House, tab: Tab, hass_ws_client: Any
) -> None:
    await running(house)
    view = await tab.read()
    first = await hass_ws_client(house.hass)
    second = await hass_ws_client(house.hass)
    mark = house.mark()
    base = {"type": SAVE, "revision": view["revision"], "level": "simple", "page": "when"}
    await asyncio.gather(
        first.send_json_auto_id({**base, "values": {"wait_min": 8}}),
        second.send_json_auto_id({**base, "values": {"wait_min": 12}}),
    )
    replies = await asyncio.gather(first.receive_json(), second.receive_json())
    saved = [r for r in replies if r["success"] and r["result"]["saved"]]
    refused = [r for r in replies if not r["success"]]
    assert len(saved) == 1
    assert len(refused) == 1
    assert refused[0]["error"]["code"] == "changed"
    winner = 8 if replies[0] is saved[0] else 12
    assert house.options["zone"] == {"wait_s": winner * 60.0}
    assert len(house.writes) - mark[1] == 1


async def test_two_saves_of_different_pages_at_once_from_the_same_reading_store_one(
    house: House, tab: Tab, hass_ws_client: Any
) -> None:
    await running(house, ADVANCED)
    view = await tab.read()
    clients = [await hass_ws_client(house.hass), await hass_ws_client(house.hass)]
    base = {"type": SAVE, "revision": view["revision"], "level": "advanced"}
    await asyncio.gather(
        clients[0].send_json_auto_id({**base, "page": "when", "values": {"wait_min": 8}}),
        clients[1].send_json_auto_id({**base, "page": "advanced_call", "values": {"call_on": 2}}),
    )
    replies = await asyncio.gather(*(client.receive_json() for client in clients))
    assert sorted(r["success"] for r in replies) == [False, True]
    options = house.options
    assert ("zone" in options) != ("house" in options)


async def test_a_change_made_while_the_texts_load_makes_the_save_changed(
    house: House, tab: Tab
) -> None:
    await running(house)
    await tab.read()
    real = settings_api._async_texts

    async def elsewhere(hass: HomeAssistant, language: str) -> Any:
        texts = await real(hass, language)
        hass.config_entries.async_update_entry(house.entry, options={"zone": {"wait_s": 900.0}})
        return texts

    with patch.object(settings_api, "_async_texts", elsewhere):
        assert (await tab.failure("when", {"wait_min": 9}))["code"] == "changed"
    assert house.options["zone"] == {"wait_s": 900.0}


# --- applied without a reload -------------------------------------------------------------------


async def test_a_saved_setting_decides_the_next_evaluation_without_a_reload(
    house: House, tab: Tab
) -> None:
    runtime = await running(house, settled=True)
    assert house.boiler.is_on is True
    registrations = house.api.calls.count("register")
    await tab.read(level="advanced")
    await tab.ok("advanced_call", {"call_on": 2, "call_off": 1.5})
    assert house.runtime.settings.house.call_on == 2.0
    await house.advance(600)
    await house.asked_by_vt()
    await house.advance(300)
    assert house.boiler.is_on is False  # one vote is no longer enough to go on
    assert house.entry.runtime_data is runtime
    assert house.entry.state is ConfigEntryState.LOADED
    assert house.api.calls.count("register") == registrations
    await tab.ok("advanced_call", {"call_on": 1, "call_off": 0})
    await house.advance(600)
    await house.asked_by_vt()
    await house.advance(300)
    assert house.boiler.is_on is True
    assert house.entry.runtime_data is runtime
    assert house.api.calls.count("register") == registrations


async def test_a_refused_save_changes_nothing_the_plugin_judges_with(
    house: House, tab: Tab
) -> None:
    runtime = await running(house, settled=True)
    settings = runtime.settings
    await tab.read(level="advanced")
    await tab.errors("advanced_call", {"call_on": 0.5, "call_off": 0})
    await tab.errors("advanced_call", {"call_on": 2, "call_off": "x"})
    await tab.failure("advanced_call", {"call_on": 2}, revision="old")
    assert runtime.settings == settings
    await house.advance(300)
    assert house.boiler.is_on is True


async def test_a_saved_setting_reaches_the_running_settings_as_the_options_flow_would_set_it(
    house: House, tab: Tab
) -> None:
    runtime = await running(house)
    await tab.read(level="advanced")
    await tab.ok("when", {"wait_on_k": 0.5, "wait_min": 10, "reached_k": 0.1})
    await tab.ok("advanced_requests", {"demand_rule": False, "power_on_w": 1000, "opening_s": 60})
    await tab.ok("zones", {"alone": ["z1"]}, offered=["z1"])
    settings = runtime.settings
    assert (settings.zone.wait_on_k, settings.zone.wait_s) == (0.5, 600.0)
    assert settings.zone.reached_k == 0.1
    assert settings.zone.demand_rule is False
    assert (settings.house.power_on_w, settings.house.power_off_w) == (1000.0, 700.0)
    assert settings.zone.opening_s == 60.0
    assert settings.alone == frozenset({"z1"})


# --- the heat sensor's page (plan K §6.4) --------------------------------------------------------


def heat_page(view: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    return {item["key"]: item for item in fields_of(page_of(view, "advanced_heat"))}


def with_pump(minutes: float | None = None) -> dict[str, Any]:
    heat: dict[str, Any] = {"pump_entity_id": PUMP}
    if minutes is not None:
        heat["overrun_s"] = minutes * 60
    return {**ADVANCED, "heat": heat}


async def test_the_heat_page_has_the_minutes_as_a_number_and_the_pump_as_an_entity(
    house: House, tab: Tab
) -> None:
    await running(house, ADVANCED)
    view = await tab.read()
    shown = heat_page(view)
    assert list(shown) == ["overrun_min", "pump_entity"]
    minutes = shown["overrun_min"]
    assert minutes["value"] == HeatParams().overrun_s / 60
    number = minutes["selector"]["number"]
    assert (number["mode"], number["unit_of_measurement"], number["step"]) == ("box", "min", 1)
    assert "min" not in number
    assert "max" not in number  # the server checks and says the range
    pump = shown["pump_entity"]
    assert pump["selector"] == {"entity": {}}
    assert pump["value"] is None
    assert pump["optional"] is True
    for key in shown:
        assert shown[key]["name"] == label(key), key
        assert shown[key]["description"], key
    assert (
        page_of(view, "advanced_heat")["title"]
        == (translations()["options"]["step"]["advanced_heat"]["title"])
    )
    json.dumps(view, allow_nan=False)


async def test_the_heat_page_is_not_in_the_simple_level_view(house: House, tab: Tab) -> None:
    await running(house, with_pump(10))
    view = await tab.read(level="simple")
    assert [page["id"] for page in view["pages"]] == PAGES_SIMPLE
    assert "pump_entity" not in all_fields(view)
    assert "overrun_min" not in all_fields(view)


async def test_a_stored_number_of_minutes_is_shown_in_minutes(house: House, tab: Tab) -> None:
    await running(house, with_pump(12))
    shown = heat_page(await tab.read())
    assert shown["overrun_min"]["value"] == 12


PUMP_NAMES: list[tuple[str, dict[str, Any] | None, str]] = [
    ("friendly-name", {"friendly_name": "Boiler pump"}, "Boiler pump"),
    ("markup-is-text", {"friendly_name": "<b>Pump</b> & co"}, "<b>Pump</b> & co"),
    ("no-name", {}, PUMP),
    ("empty-name", {"friendly_name": ""}, PUMP),
    ("name-not-text", {"friendly_name": 5}, PUMP),
    ("name-none", {"friendly_name": None}, PUMP),
    ("gone", None, PUMP),
]


@pytest.mark.parametrize(
    ("attributes", "shown"),
    [item[1:] for item in PUMP_NAMES],
    ids=[item[0] for item in PUMP_NAMES],
)
async def test_the_pump_is_shown_by_its_friendly_name_else_by_its_id(
    house: House, tab: Tab, attributes: dict[str, Any] | None, shown: str
) -> None:
    if attributes is not None:
        house.hass.states.async_set(PUMP, "on", attributes)
    await running(house, with_pump())
    pump = heat_page(await tab.read())["pump_entity"]
    assert pump["value"] == shown
    assert pump["selector"] == {"entity": {}}
    json.dumps(pump, allow_nan=False)


async def test_the_pump_shown_follows_a_rename_and_a_removal(house: House, tab: Tab) -> None:
    house.hass.states.async_set(PUMP, "on", {"friendly_name": "First"})
    await running(house, with_pump())
    assert heat_page(await tab.read())["pump_entity"]["value"] == "First"
    house.hass.states.async_set(PUMP, "on", {"friendly_name": "Second"})
    assert heat_page(await tab.read())["pump_entity"]["value"] == "Second"
    house.hass.states.async_remove(PUMP)
    assert heat_page(await tab.read())["pump_entity"]["value"] == PUMP


async def test_the_minutes_are_saved_in_seconds_and_the_pump_is_kept(
    house: House, tab: Tab
) -> None:
    runtime = await running(house, with_pump())
    await tab.read()
    result = await tab.ok("advanced_heat", {"overrun_min": 10})
    assert house.options["heat"] == {"overrun_s": 600.0, "pump_entity_id": PUMP}
    assert runtime.settings.heat == HeatParams(overrun_s=600.0, pump_entity_id=PUMP)
    shown = heat_page(result["view"])
    assert shown["overrun_min"]["value"] == 10
    assert shown["pump_entity"]["value"] == PUMP
    assert result["view"] == await tab.read()


async def test_minutes_saved_with_no_pump_store_no_pump(house: House, tab: Tab) -> None:
    runtime = await running(house, ADVANCED)
    await tab.read()
    await tab.ok("advanced_heat", {"overrun_min": 15})
    assert house.options["heat"] == {"overrun_s": 900.0}
    assert runtime.settings.heat == HeatParams(overrun_s=900.0)


async def test_minutes_set_back_to_the_default_leave_the_pump_alone_in_the_group(
    house: House, tab: Tab
) -> None:
    await running(house, with_pump(10))
    await tab.read()
    await tab.ok("advanced_heat", {"overrun_min": HeatParams().overrun_s / 60})
    assert house.options["heat"] == {"pump_entity_id": PUMP}


async def test_a_page_saved_with_no_values_keeps_the_minutes_and_the_pump(
    house: House, tab: Tab
) -> None:
    await running(house, with_pump(10))
    await tab.read()
    mark = house.mark()
    await tab.ok("advanced_heat", {})
    assert house.options["heat"] == {"overrun_s": 600.0, "pump_entity_id": PUMP}
    assert house.options == {**mark[0], "alone": []}  # every save writes the list, empty or not


@pytest.mark.parametrize(
    "value",
    [PUMP, "switch.other", "sensor.pump", None, "", 5, True, ["switch.pump"], {"entity": PUMP}],
    ids=lambda item: f"{type(item).__name__}-{item}",
)
async def test_a_save_that_carries_the_pump_is_refused_whatever_it_says_and_nothing_is_stored(
    house: House, tab: Tab, value: Any
) -> None:
    await running(house, with_pump(10))
    await tab.read()
    mark = house.mark()
    errors = await tab.errors("advanced_heat", {"overrun_min": 20, "pump_entity": value})
    assert set(errors) == {"pump_entity"}
    assert (
        errors["pump_entity"]
        == (translations()["selector"]["settings_error"]["options"]["unknown_field"])
    )
    house.assert_untouched(mark)
    assert house.options["heat"] == {"overrun_s": 600.0, "pump_entity_id": PUMP}


async def test_a_save_that_carries_the_pump_on_another_page_is_refused_too(
    house: House, tab: Tab
) -> None:
    await running(house, ADVANCED)
    await tab.read()
    mark = house.mark()
    for page in ("when", "advanced_call", "advanced_requests", "general"):
        errors = await tab.errors(page, {**COMPANION.get(page, {}), "pump_entity": PUMP})
        assert set(errors) == {"pump_entity"}, page
        house.assert_untouched(mark)
    assert "heat" not in house.options


async def test_the_pump_sent_beside_a_wrong_minute_count_changes_nothing(
    house: House, tab: Tab
) -> None:
    await running(house, ADVANCED)
    await tab.read()
    mark = house.mark()
    errors = await tab.errors("advanced_heat", {"overrun_min": 99, "pump_entity": PUMP})
    assert "pump_entity" in errors  # a key the page does not take is named first (as for any key)
    house.assert_untouched(mark)


async def test_an_old_revision_after_the_pump_was_changed_is_refused_as_changed(
    house: House, tab: Tab
) -> None:
    await running(house, with_pump(10))
    old = await tab.read()
    options = house.options
    house.hass.config_entries.async_update_entry(
        house.entry, options={**options, "heat": {**options["heat"], "pump_entity_id": "switch.b"}}
    )
    await house.hass.async_block_till_done()
    tab.view = old
    mark = house.mark()
    error = await tab.failure("advanced_heat", {"overrun_min": 3})
    assert error["code"] == settings_api.CHANGED
    house.assert_untouched(mark)
    await tab.read()  # a new reading shows the new pump and can be saved again
    await tab.ok("advanced_heat", {"overrun_min": 3})
    assert house.options["heat"] == {"overrun_s": 180.0, "pump_entity_id": "switch.b"}


def test_the_revision_follows_the_pump_and_the_minutes() -> None:
    base: dict[str, Any] = {"level": "advanced"}
    first = settings_api.view_revision(base, CELSIUS)
    with_minutes = settings_api.view_revision({**base, "heat": {"overrun_s": 600.0}}, CELSIUS)
    with_pump_only = settings_api.view_revision({**base, "heat": {"pump_entity_id": PUMP}}, CELSIUS)
    other_pump = settings_api.view_revision(
        {**base, "heat": {"pump_entity_id": "switch.b"}}, CELSIUS
    )
    assert len({first, with_minutes, with_pump_only, other_pump}) == 4
    assert settings_api.view_revision({**base, "heat": {}}, CELSIUS) == first


@pytest.mark.parametrize("heat", ["x", [], 5, {"overrun_s": "x"}, {"pump_entity_id": 5}])
async def test_a_damaged_stored_heat_group_reads_as_the_default_and_a_save_stores_it_clean(
    house: House, tab: Tab, heat: Any
) -> None:
    await running(house, {**ADVANCED, "heat": heat})
    shown = heat_page(await tab.read())
    assert shown["overrun_min"]["value"] == HeatParams().overrun_s / 60
    assert shown["pump_entity"]["value"] is None
    await tab.ok("advanced_heat", {"overrun_min": 8})
    assert house.options["heat"] == {"overrun_s": 480.0}


async def test_restoring_the_defaults_in_the_tab_resets_the_minutes_and_keeps_the_pump(
    house: House, tab: Tab
) -> None:
    runtime = await running(house, with_pump(10))
    await tab.read()
    result = await tab.ok("general", {"level": "advanced", "restore_defaults": True})
    assert house.options["heat"] == {"pump_entity_id": PUMP}
    assert runtime.settings.heat == HeatParams(pump_entity_id=PUMP)
    assert heat_page(result["view"])["overrun_min"]["value"] == HeatParams().overrun_s / 60
    assert heat_page(result["view"])["pump_entity"]["value"] == PUMP


async def test_a_save_of_the_heat_page_applies_at_once_without_a_reload(
    house: House, tab: Tab
) -> None:
    runtime = await running(house, with_pump())
    registrations = house.api.calls.count("register")
    await tab.read()
    await tab.ok("advanced_heat", {"overrun_min": 3})
    assert runtime.settings.heat == HeatParams(overrun_s=180.0, pump_entity_id=PUMP)
    assert house.entry.runtime_data is runtime
    assert house.entry.state is ConfigEntryState.LOADED
    assert house.api.calls.count("register") == registrations


# --- the log ------------------------------------------------------------------------------------


async def test_the_pump_is_never_written_to_the_log_by_the_settings_api(
    house: House, tab: Tab, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    secret_id = "switch.secret_pump_3371"
    secret_name = "SECRET-PUMP-NAME-8842"
    house.hass.states.async_set(secret_id, "on", {"friendly_name": secret_name})
    house.add_zone("z1")
    await house.setup({**ADVANCED, "heat": {"pump_entity_id": secret_id}})
    await tab.read(language="pl")
    await tab.ok("advanced_heat", {"overrun_min": 11})
    await tab.errors("advanced_heat", {"overrun_min": 11, "pump_entity": secret_id})
    await tab.errors("advanced_heat", {"overrun_min": secret_name})
    await tab.ok("general", {"level": "advanced", "restore_defaults": True})
    ours = [r for r in caplog.records if r.name.startswith(PACKAGE)]
    assert ours
    for record in ours:
        text = " ".join(
            [record.getMessage(), record.exc_text or "", str(record.args), str(record.__dict__)]
        )
        assert secret_id not in text, record.getMessage()
        assert secret_name not in text, record.getMessage()


async def test_no_value_of_the_user_is_ever_written_to_the_log(
    house: House, tab: Tab, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    secrets = ["SECRET-TEXT-9271", "SECRET-KEY-5512", "13.3719", "SECRET-ZONE-3340", "SECRET-LANG"]
    house.add_zone("z1", title=secrets[3])
    await house.setup(ADVANCED)
    await tab.read(language="pl")
    await tab.ok("when", {"wait_min": 13.3719})
    await tab.errors("when", {"wait_min": secrets[0], secrets[1]: secrets[0]})
    await tab.errors("when", {"wait_on_k": 91.3719})
    await tab.errors("when", {"wait_on_k": 0.3, "reached_k": 0.3})
    await tab.errors("advanced_requests", {"opening_s": [secrets[0]], "power_on_w": secrets[0]})
    await tab.errors("zones", {"alone": [secrets[0], 5]}, offered=[secrets[0]])
    await tab.ok("zones", {"alone": ["z1", secrets[0]]}, offered=["z1", secrets[0]])
    await tab.failure("when", {"wait_min": 8}, revision=secrets[0])
    await tab.failure(secrets[1], {})
    await tab.read(language=secrets[4])
    direct = Direct(house)
    await direct.save(tab.view, "when", {"wait_min": float("nan")})
    await house.hass.async_block_till_done()
    ours = [r for r in caplog.records if r.name.startswith(PACKAGE)]
    for record in ours:
        text = " ".join(
            [record.getMessage(), record.exc_text or "", str(record.args), str(record.__dict__)]
        )
        for secret in secrets[:3] + secrets[4:]:
            assert secret not in text, (record.name, record.getMessage())
        assert record.levelno < logging.WARNING, record.getMessage()
    assert ours  # the plugin did log (set-up, at least), so the check above looked at something


async def test_a_refusal_or_a_failure_in_the_plugin_leaves_no_traceback_in_the_log(
    house: House, tab: Tab, caplog: pytest.LogCaptureFixture, hass_read_only_access_token: str
) -> None:
    await running(house, ADVANCED)
    await tab.read()
    await tab.failure("nowhere", {})
    await tab.failure("when", {}, revision="old")
    await tab.errors("when", {"wait_min": "x"})
    tab.token = hass_read_only_access_token
    await tab.reply({"type": READ})
    errors = [
        r for r in caplog.records if r.levelno >= logging.ERROR and r.name.startswith(PACKAGE)
    ]
    assert errors == []


async def test_the_function_the_websocket_calls_for_the_view_gives_the_same_answer(
    house: House, tab: Tab
) -> None:
    await running(house, ADVANCED)
    view = await tab.read(language="en")
    texts = await settings_api._async_texts(house.hass, "en")
    assert settings_api.settings_view(house.hass, house.entry, texts) == view
    assert settings_api.settings_view(house.hass, house.entry, texts, "simple")["level"] == "simple"
    assert settings_api.settings_view(house.hass, house.entry, texts, "nonsense") == view
