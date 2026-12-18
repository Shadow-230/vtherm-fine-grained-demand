"""The plugin's entities: the heat call, the agreement with VT, the two minute counters and one
request sensor per counted zone.

Written from plan-0.1 item E3 (§5, §6.3, §6.4, §8.3, E3-21, E3-23, E3-25, E3-28, E3-34), not from
the code. VT is stood in for by fakes (``tests/vt_fakes.py``); the plugin's entry is set up through
Home Assistant, so the platforms really add the entities. The clock is frozen and moved by the
test. Generic titles only; texts are read from the translations file, never copied. The heat call
is an observation: nothing is sent to VT or the boiler, nothing of VT's is written. Wrong, missing
or unknown data shows as unknown or unavailable, never as "heat", and no state or attribute
carries an entity id.
"""

from __future__ import annotations

import json
import logging
import math
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, PropertyMock, patch

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntries, ConfigEntryState
from homeassistant.const import EVENT_CALL_SERVICE, MATCH_ALL, EntityCategory
from homeassistant.core import Event, HomeAssistant, State, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceEntryType
from homeassistant.helpers.json import json_bytes
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from custom_components.vtherm_fine_grained_demand import async_unload_entry
from custom_components.vtherm_fine_grained_demand import binary_sensor as binary_sensor_module
from custom_components.vtherm_fine_grained_demand import options as options_module
from custom_components.vtherm_fine_grained_demand import runtime as runtime_module
from custom_components.vtherm_fine_grained_demand import sensor as sensor_module
from custom_components.vtherm_fine_grained_demand.const import DOMAIN
from custom_components.vtherm_fine_grained_demand.core.compare import Agreement
from custom_components.vtherm_fine_grained_demand.core.house import (
    HouseReason,
    Outcome,
    Role,
    ZoneShare,
)
from custom_components.vtherm_fine_grained_demand.core.never import NeverCall
from custom_components.vtherm_fine_grained_demand.core.params import HouseParams
from custom_components.vtherm_fine_grained_demand.core.reading import Problem
from custom_components.vtherm_fine_grained_demand.core.zone import Block, Reason
from custom_components.vtherm_fine_grained_demand.entity import (
    FAILED_REASON,
    MODE_OBSERVE,
    SKIPPED_BLOCKS,
    UNREADABLE_BLOCKS,
    FgdEntity,
    PowerCriterion,
    ZoneRequest,
    heat_call_attributes,
    iso,
    zone_attributes,
    zone_request_state,
)
from custom_components.vtherm_fine_grained_demand.runtime import (
    STORE_KEY,
    FgdRuntime,
    Settings,
    Snapshot,
    ZoneView,
)
from custom_components.vtherm_fine_grained_demand.vt_boundary import BoilerSource, BoilerState
from tests.vt_fakes import (
    VT_DOMAIN,
    FakeApi,
    FakeRuntime,
    add_vt_entry,
    climate_entity,
    reset_vtherm_api_class,
    set_state,
    store_api,
)

TRANSLATIONS = (
    Path(__file__).resolve().parents[1]
    / "custom_components/vtherm_fine_grained_demand/translations/en.json"
)
TEXTS = json.loads(TRANSLATIONS.read_text(encoding="utf-8")).get("entity", {})
"""The entity names; empty while the file lacks them, so the tests that need them fail alone."""
BOILER = "binary_sensor.test_central_boiler"
PICKED = "binary_sensor.test_picked_boiler"
SETTLED_S = 750
"""Long enough for the start-up gate to open for zones linked at the start."""
TITLE = "Fine-Grained Demand"
"""The entry's title, hence the device's name."""
NO_ASK = {"on_percent": 0.0, "active": False, "current_temperature": 21.0}

HEAT_CALL_KEYS = {
    "answer",
    "reason",
    "mode",
    "vt_boiler",
    "vt_boiler_source",
    "requests",
    "power_criterion",
    "zones_calling",
    "zones_not_open",
    "zones_unreadable",
    "zones_counted",
}
ZONE_KEYS = {
    "rule",
    "role",
    "blocked",
    "problem",
    "alone",
    "open",
    "demand",
    "shortfall",
    "waiting_since",
    "settled",
    "asking_share",
    "rogue",
    "never",
}


@pytest.fixture(autouse=True)
def _fresh_vt_api_class() -> Any:
    reset_vtherm_api_class()
    yield
    reset_vtherm_api_class()


# --- the house the tests stand up -----------------------------------------------------------------


class Site:
    """VT's side as fakes (an API, zones, a boiler sensor) and the plugin's entry, set up through
    Home Assistant."""

    def __init__(self, hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
        self.hass = hass
        self.freezer = freezer
        self.api = FakeApi()
        self.fakes: dict[str, FakeRuntime] = {}
        self.vt_entries: dict[str, MockConfigEntry] = {}
        self.entry: MockConfigEntry | None = None

    # VT's side

    def vt(self) -> None:
        store_api(self.hass, self.api)

    def add_zone(
        self,
        uid: str,
        *,
        counted: bool = True,
        title: str | None = None,
        ready: bool = True,
        on_percent: float = 1.0,
        active: bool = True,
        **values: Any,
    ) -> FakeRuntime:
        name = f"Zone {uid}" if title is None else title
        entry = add_vt_entry(self.hass, uid, counted=counted, title=name or "x")
        if name == "":
            self.hass.config_entries.async_update_entry(entry, title="")
        self.vt_entries[uid] = entry
        sensor, heater = f"sensor.test_temp_{uid}", f"switch.test_heater_{uid}"
        fake = FakeRuntime(
            self.hass,
            unique_id=uid,
            entity_id=climate_entity(uid),
            entry_infos={
                "temperature_sensor_entity_id": sensor,
                "underlying_entity_ids": [heater],
                "safety_delay_min": 60,
            },
            on_percent=on_percent,
            is_device_active=active,
            **values,
        )
        self.fakes[uid] = fake
        set_state(self.hass, sensor, "19.5")
        set_state(self.hass, heater, "on" if active else "off")
        set_state(self.hass, climate_entity(uid), "heat", is_ready=ready, preset_mode="none")
        return fake

    def link(self, uid: str) -> Any:
        return self.api.registered[-1].create(self.fakes[uid])

    def set_counted(self, uid: str, counted: bool) -> None:
        entry = self.vt_entries[uid]
        data = {**entry.data, "used_by_controls_central_boiler": counted}
        self.hass.config_entries.async_update_entry(entry, data=data)

    def add_boiler(self, state: str | None = "off") -> None:
        er.async_get(self.hass).async_get_or_create(
            "binary_sensor",
            VT_DOMAIN,
            "central_boiler_state",
            suggested_object_id="test_central_boiler",
        )
        if state is not None:
            set_state(self.hass, BOILER, state)

    # the plugin's side

    async def setup(self, options: Any = None, *, settings: Settings | None = None) -> Any:
        """Set the entry up; ``settings`` replaces what the options would give (for the pick, or
        wrong parameters, the options cannot carry yet)."""
        entry = MockConfigEntry(domain=DOMAIN, data={}, options=options or {}, title=TITLE)
        entry.add_to_hass(self.hass)
        self.entry = entry
        if settings is None:
            assert await self.hass.config_entries.async_setup(entry.entry_id)
        else:
            with patch.object(options_module, "settings_from_options", return_value=(settings, ())):
                assert await self.hass.config_entries.async_setup(entry.entry_id)
        await self.hass.async_block_till_done()
        assert entry.state is ConfigEntryState.LOADED
        return entry

    @property
    def runtime(self) -> FgdRuntime:
        assert self.entry is not None
        runtime = self.entry.runtime_data
        assert isinstance(runtime, FgdRuntime)
        return runtime

    @property
    def snap(self) -> Snapshot:
        snapshot = self.runtime.snapshot
        assert snapshot is not None
        return snapshot

    def view(self, uid: str) -> ZoneView:
        found = [z for z in self.snap.zones if z.unique_id == uid]
        assert len(found) == 1, [z.unique_id for z in self.snap.zones]
        return found[0]

    def share(self, uid: str) -> ZoneShare:
        ids = [z.unique_id for z in self.snap.zones]
        return self.snap.decision.zones[ids.index(uid)]

    # time

    def refresh_sensors(self) -> None:
        for uid in self.fakes:
            sensor = f"sensor.test_temp_{uid}"
            state = self.hass.states.get(sensor)
            if state is not None and state.state in ("unknown", "unavailable"):
                continue
            set_state(self.hass, sensor, "19.5")

    async def advance(self, seconds: float, step: float = 30.0) -> None:
        left = seconds
        while left > 0:
            part = min(step, left)
            self.freezer.tick(timedelta(seconds=part))
            self.refresh_sensors()
            async_fire_time_changed(self.hass, dt_util.utcnow())
            await self.hass.async_block_till_done()
            left -= part

    # the entities

    def unique_id(self, key: str, suffix: str | None = None) -> str:
        assert self.entry is not None
        return f"{self.entry.entry_id}_{key}" + (f"_{suffix}" if suffix else "")

    def entity_id(self, domain: str, key: str, suffix: str | None = None) -> str:
        found = er.async_get(self.hass).async_get_entity_id(
            domain, DOMAIN, self.unique_id(key, suffix)
        )
        assert found is not None, (domain, key, suffix)
        return found

    def state(self, domain: str, key: str, suffix: str | None = None) -> State:
        state = self.hass.states.get(self.entity_id(domain, key, suffix))
        assert state is not None, (domain, key, suffix)
        return state

    def heat(self) -> State:
        return self.state("binary_sensor", "heat_call")

    def agreement(self) -> State:
        return self.state("sensor", "vt_agreement")

    def minutes(self, kind: str) -> State:
        return self.state("sensor", f"{kind}_time")

    def zone_request(self, uid: str) -> State:
        return self.state("sensor", "zone_request", uid)

    def plugin_entries(self) -> list[er.RegistryEntry]:
        assert self.entry is not None
        return er.async_entries_for_config_entry(er.async_get(self.hass), self.entry.entry_id)


@pytest.fixture
async def site(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> Site:
    freezer.move_to("2026-12-18 12:00:00+00:00")
    return Site(hass, freezer)


async def asking_site(site: Site, boiler: str | None = "off", **setup: Any) -> Site:
    """One zone that asks fully and is open (the zone is ticked, so is counted), the gate open."""
    site.vt()
    site.add_boiler(boiler)
    site.add_zone("z1", on_percent=1.0)
    await site.setup(**setup)
    site.link("z1")
    await site.advance(SETTLED_S)
    assert site.snap.decision.outcome is Outcome.HEAT
    return site


async def idle_site(site: Site, boiler: str | None = "off", **setup: Any) -> Site:
    """One zone that asks nothing, the gate open."""
    site.vt()
    site.add_boiler(boiler)
    site.add_zone("z1", **NO_ASK)
    await site.setup(**setup)
    site.link("z1")
    await site.advance(SETTLED_S)
    assert site.snap.decision.outcome is Outcome.IDLE
    return site


async def mixed_site(site: Site) -> Site:
    """z1 asks and is open; z2 asks and is closed; z3 settled, then its sensor goes silent."""
    site.vt()
    site.add_boiler("off")
    site.add_zone("z1", on_percent=1.0)
    site.add_zone("z2", on_percent=1.0, active=False)
    site.add_zone("z3", **NO_ASK)
    await site.setup()
    for uid in ("z1", "z2", "z3"):
        site.link(uid)
    await site.advance(SETTLED_S)
    set_state(site.hass, "sensor.test_temp_z3", "unavailable")
    await site.advance(60)
    assert site.view("z1").problem is None
    assert site.share("z1").role is Role.COUNTED
    assert site.share("z2").role is Role.CLOSED
    assert site.view("z3").problem is Problem.STALE
    assert site.share("z3").role is Role.UNREADABLE
    return site


@contextmanager
def evaluation_fails() -> Iterator[None]:
    with patch.object(runtime_module, "read_central", side_effect=RuntimeError("boom")):
        yield


def as_time(text: Any) -> datetime:
    assert isinstance(text, str)
    parsed = datetime.fromisoformat(text)
    assert parsed.tzinfo is not None
    return parsed


def moment(seconds: float) -> datetime:
    return datetime.fromtimestamp(seconds, UTC)


# --- the device and the entities ------------------------------------------------------------------


async def test_setup_creates_one_service_device_with_the_entities_of_the_plan(site: Site) -> None:
    site.vt()
    site.add_boiler("off")
    site.add_zone("z1")
    site.add_zone("z2", title="Zone B")
    site.add_zone("z3", counted=False)  # a VT thermostat the central boiler does not count
    entry = await site.setup()
    entries = {(e.domain, e.unique_id) for e in site.plugin_entries()}
    expected = {
        ("binary_sensor", f"{entry.entry_id}_heat_call"),
        ("sensor", f"{entry.entry_id}_vt_agreement"),
        ("sensor", f"{entry.entry_id}_needless_call_time"),
        ("sensor", f"{entry.entry_id}_zone_waiting_time"),
        ("sensor", f"{entry.entry_id}_zone_request_z1"),
        ("sensor", f"{entry.entry_id}_zone_request_z2"),
    }
    assert entries == expected  # no entity for the thermostat that is not counted
    devices = dr.async_entries_for_config_entry(dr.async_get(site.hass), entry.entry_id)
    assert len(devices) == 1
    device = devices[0]
    assert device.identifiers == {(DOMAIN, entry.entry_id)}
    assert device.entry_type is DeviceEntryType.SERVICE
    assert device.name == entry.title
    assert device.manufacturer == "VTherm Fine-Grained Demand"
    for other in dr.async_get(site.hass).devices:  # nothing of VT's devices is touched
        assert VT_DOMAIN not in {identifier[0] for identifier in other.identifiers}
    assert all(e.device_id == device.id for e in site.plugin_entries())


async def test_the_categories_and_the_names_are_the_plans(site: Site) -> None:
    site.vt()
    site.add_boiler("off")
    site.add_zone("z1", title="Zone A")
    await site.setup()
    registry = er.async_get(site.hass)
    for key in ("vt_agreement", "needless_call_time", "zone_waiting_time"):
        found = registry.async_get(site.entity_id("sensor", key))
        assert found is not None
        assert found.entity_category is None
    heat = registry.async_get(site.entity_id("binary_sensor", "heat_call"))
    assert heat is not None
    assert heat.entity_category is None
    assert heat.device_class is None
    assert heat.original_device_class is None
    zone = registry.async_get(site.entity_id("sensor", "zone_request", "z1"))
    assert zone is not None
    assert zone.entity_category is EntityCategory.DIAGNOSTIC
    names = {
        "binary_sensor": {"heat_call": TEXTS["binary_sensor"]["heat_call"]["name"]},
        "sensor": {
            "vt_agreement": TEXTS["sensor"]["vt_agreement"]["name"],
            "needless_call_time": TEXTS["sensor"]["needless_call_time"]["name"],
            "zone_waiting_time": TEXTS["sensor"]["zone_waiting_time"]["name"],
        },
    }
    for domain, keys in names.items():
        for key, name in keys.items():
            friendly = site.state(domain, key).attributes["friendly_name"]
            assert friendly == f"{TITLE} {name}"
    zone_name = TEXTS["sensor"]["zone_request"]["name"].format(zone="Zone A")
    assert site.zone_request("z1").attributes["friendly_name"] == f"{TITLE} {zone_name}"


async def test_the_zone_sensors_state_and_the_entities_carry_no_entity_id(site: Site) -> None:
    site = await asking_site(site, "off")
    climate = site.view("z1").entity_id
    assert climate is not None
    forbidden = [climate, BOILER, "climate.", "switch.test", "sensor.test", "binary_sensor.test"]
    states = (
        site.heat(),
        site.agreement(),
        site.minutes("needless_call"),
        site.minutes("zone_waiting"),
        site.zone_request("z1"),
    )
    for state in states:
        text = json.dumps(dict(state.attributes), default=str) + state.state
        for entity_id in forbidden:
            assert entity_id not in text, (state.entity_id, entity_id)


async def test_the_entity_base_has_the_plans_identity(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(domain=DOMAIN, data={}, title=TITLE)
    entry.add_to_hass(hass)
    runtime = FgdRuntime(hass, entry)
    entity = FgdEntity(runtime, entry, "heat_call")
    assert entity.unique_id == f"{entry.entry_id}_heat_call"
    assert entity.translation_key == "heat_call"
    assert entity.has_entity_name is True
    assert entity.should_poll is False
    info = entity.device_info
    assert info is not None
    assert info.identifiers == {(DOMAIN, entry.entry_id)}
    assert info.entry_type is DeviceEntryType.SERVICE
    assert info.name == TITLE
    assert info.manufacturer == "VTherm Fine-Grained Demand"
    other = FgdEntity(runtime, entry, "zone_request", unique_suffix="abc")
    assert other.unique_id == f"{entry.entry_id}_zone_request_abc"
    assert other.translation_key == "zone_request"


async def test_an_entity_is_unavailable_before_the_first_evaluation_and_after_the_stop(
    site: Site,
) -> None:
    entry = MockConfigEntry(domain=DOMAIN, data={}, title=TITLE)
    entry.add_to_hass(site.hass)
    runtime = FgdRuntime(site.hass, entry)
    entity = FgdEntity(runtime, entry, "heat_call")
    assert runtime.snapshot is None
    assert entity.available is False
    await runtime.async_start()
    assert runtime.snapshot is not None
    assert entity.available is True
    await runtime.async_stop()
    assert entity.available is False  # stopped: whatever the last snapshot said


# --- the heat call --------------------------------------------------------------------------------


async def test_a_zone_asking_fully_and_open_is_on_and_named_with_its_rule(site: Site) -> None:
    site = await asking_site(site, "off")
    state = site.heat()
    assert state.state == "on"
    attrs = state.attributes
    assert HEAT_CALL_KEYS <= set(attrs)
    assert attrs["answer"] == Outcome.HEAT.value
    assert attrs["reason"] == HouseReason.REQUESTS.value
    assert attrs["mode"] == MODE_OBSERVE == "observe"
    assert attrs["vt_boiler"] == BoilerState.OFF.value
    assert attrs["vt_boiler_source"] == BoilerSource.FOUND.value
    assert attrs["power_criterion"] == PowerCriterion.NOT_SET.value
    assert attrs["requests"] == round(site.snap.decision.weighted, 2)
    assert attrs["zones_counted"] == 1
    rule = site.share("z1").reason
    assert rule is not None
    assert rule is not Reason.NONE
    assert attrs["zones_calling"] == [{"zone": "Zone z1", "rule": rule.value, "request": "full"}]
    assert attrs["zones_not_open"] == []
    assert attrs["zones_unreadable"] == []


async def test_nothing_asking_is_off_with_the_reason(site: Site) -> None:
    site = await idle_site(site, "off")
    state = site.heat()
    assert state.state == "off"
    assert state.attributes["answer"] == Outcome.IDLE.value
    assert state.attributes["reason"] == HouseReason.NO_REQUESTS.value
    assert state.attributes["zones_calling"] == []
    assert state.attributes["requests"] == 0


async def test_the_start_up_is_unknown_not_off_and_not_unavailable(site: Site) -> None:
    site.vt()
    site.add_boiler("off")
    site.add_zone("z1", on_percent=1.0)
    await site.setup()
    site.link("z1")
    await site.advance(60)
    state = site.heat()
    assert state.state == "unknown"
    assert state.attributes["answer"] == Outcome.DEFER.value
    assert state.attributes["reason"] == HouseReason.STARTING.value
    assert site.agreement().state == Agreement.NOT_COMPARED.value


async def test_without_vt_the_heat_call_is_unknown_and_the_boiler_nowhere(site: Site) -> None:
    await site.setup()
    state = site.heat()
    assert state.state == "unknown"
    assert state.attributes["answer"] == Outcome.DEFER.value
    assert state.attributes["vt_boiler"] == BoilerState.MISSING.value
    assert state.attributes["vt_boiler_source"] == BoilerSource.MISSING.value
    assert state.attributes["zones_counted"] == 0
    assert state.attributes["zones_calling"] == []


async def test_a_pick_in_the_settings_is_the_boilers_source(site: Site) -> None:
    site.vt()
    set_state(site.hass, PICKED, "on")
    site.add_zone("z1", **NO_ASK)
    await site.setup(settings=Settings(boiler_entity_id=PICKED))
    site.link("z1")
    await site.advance(SETTLED_S)
    attrs = site.heat().attributes
    assert attrs["vt_boiler_source"] == BoilerSource.PICKED.value
    assert attrs["vt_boiler"] == BoilerState.ON.value
    assert PICKED not in json.dumps(dict(attrs))
    assert site.agreement().state == Agreement.NEEDLESS_CALL.value


async def test_vts_boiler_sensor_wins_over_a_pick(site: Site) -> None:
    site.vt()
    site.add_boiler("off")
    set_state(site.hass, PICKED, "on")
    site.add_zone("z1", **NO_ASK)
    await site.setup(settings=Settings(boiler_entity_id=PICKED))
    assert site.heat().attributes["vt_boiler_source"] == BoilerSource.FOUND.value
    assert site.heat().attributes["vt_boiler"] == BoilerState.OFF.value


async def test_an_evaluation_that_raises_is_unknown_with_the_reason_and_empty_lists(
    site: Site,
) -> None:
    """E3-25: the last snapshot's zones are not shown as the present ones; the entity stays
    available (the plugin is there, it just cannot judge) and the answer is "VT decides"."""
    site = await mixed_site(site)
    assert site.heat().attributes["zones_calling"] != []
    with evaluation_fails():
        site.runtime.async_evaluate()
        await site.hass.async_block_till_done()
    assert site.runtime.failed is True
    state = site.heat()
    assert state.state == "unknown"  # never "on", although the last snapshot said heat
    assert state.attributes["answer"] == Outcome.DEFER.value
    assert state.attributes["reason"] == FAILED_REASON == "evaluation_failed"
    assert state.attributes["zones_calling"] == []
    assert state.attributes["zones_not_open"] == []
    assert state.attributes["zones_unreadable"] == []
    assert state.attributes["zones_counted"] == 3
    assert site.agreement().state == Agreement.NOT_COMPARED.value
    await site.advance(30)  # it recovers at the next good evaluation
    assert site.runtime.failed is False
    assert site.heat().state == "on"
    assert site.heat().attributes["zones_calling"] != []


async def test_nothing_of_the_last_snapshot_is_shown_as_current_while_failed(site: Site) -> None:
    """E3-25: while the last evaluation failed, VT's boiler, its source, the requests and the
    power criterion are None, the three lists are empty, and every zone's attributes and state
    are None; they come back with the next good evaluation."""
    site = await mixed_site(site)
    good = site.heat().attributes
    for key in ("vt_boiler", "vt_boiler_source", "requests", "power_criterion"):
        assert good[key] is not None, key
    with evaluation_fails():
        site.runtime.async_evaluate()
        await site.hass.async_block_till_done()
        assert site.runtime.failed is True
        attrs = site.heat().attributes
        for key in ("vt_boiler", "vt_boiler_source", "requests", "power_criterion"):
            assert attrs[key] is None, key
        for key in ("zones_calling", "zones_not_open", "zones_unreadable"):
            assert attrs[key] == [], key
        assert site.heat().state == "unknown"
        for uid in site.fakes:
            zone = site.zone_request(uid)
            assert zone.state == "unknown", uid
            assert ZONE_KEYS <= set(zone.attributes), uid
            assert {k: zone.attributes[k] for k in ZONE_KEYS} == dict.fromkeys(ZONE_KEYS), uid
    await site.advance(30)
    assert site.runtime.failed is False
    for key in ("vt_boiler", "vt_boiler_source", "requests", "power_criterion"):
        assert site.heat().attributes[key] is not None, key
    assert site.zone_request("z1").attributes["rule"] is not None


async def test_the_zone_lists_name_the_asking_the_closed_and_the_unreadable(site: Site) -> None:
    site = await mixed_site(site)
    attrs = site.heat().attributes
    rule = site.share("z1").reason
    assert rule is not None
    assert attrs["zones_calling"] == [{"zone": "Zone z1", "rule": rule.value, "request": "full"}]
    assert attrs["zones_not_open"] == ["Zone z2"]
    assert attrs["zones_unreadable"] == ["Zone z3"]
    assert attrs["zones_counted"] == 3


async def test_wrong_parameters_leave_the_lists_empty_and_crash_nothing(site: Site) -> None:
    """``decision.zones`` is empty on wrong parameters: the three lists are then empty."""
    site.vt()
    site.add_boiler("off")
    site.add_zone("z1", on_percent=1.0)
    await site.setup(settings=Settings(house=HouseParams(call_on=math.nan)))
    site.link("z1")
    await site.advance(SETTLED_S)
    assert site.snap.decision.reason is HouseReason.BAD_PARAMS
    assert site.snap.decision.zones == ()
    state = site.heat()
    assert state.state == "unknown"
    assert state.attributes["reason"] == HouseReason.BAD_PARAMS.value
    assert state.attributes["zones_calling"] == []
    assert state.attributes["zones_not_open"] == []
    assert state.attributes["zones_unreadable"] == []
    assert state.attributes["zones_counted"] == 1


async def test_a_power_start_value_shows_the_power_criterion(site: Site) -> None:
    site.vt()
    site.add_boiler("off")
    site.add_zone("z1", **NO_ASK)
    settings = Settings(house=HouseParams(power_on_w=1000.0, power_off_w=500.0))
    await site.setup(settings=settings)
    site.link("z1")
    await site.advance(SETTLED_S)
    assert site.heat().attributes["power_criterion"] == PowerCriterion.OFF.value


async def test_every_attribute_of_every_entity_is_json_serialisable(site: Site) -> None:
    site = await mixed_site(site)
    for state in (site.heat(), site.agreement(), site.minutes("needless_call")):
        json_bytes(dict(state.attributes))
    for uid in ("z1", "z2", "z3"):
        json_bytes(dict(site.zone_request(uid).attributes))


# --- the pure attributes, from a real snapshot ----------------------------------------------------


async def test_the_heat_call_attributes_have_exactly_the_plans_keys(site: Site) -> None:
    site = await mixed_site(site)
    for answer in Outcome:
        for failed in (False, True):
            attrs = heat_call_attributes(site.snap, answer, failed, site.runtime.settings)
            assert set(attrs) == HEAT_CALL_KEYS
            assert attrs["answer"] == answer.value
            json_bytes(attrs)


async def test_the_reason_is_the_decisions_unless_the_check_failed(site: Site) -> None:
    site = await mixed_site(site)
    ok = heat_call_attributes(site.snap, Outcome.HEAT, False, site.runtime.settings)
    assert ok["reason"] == site.snap.decision.reason.value
    bad = heat_call_attributes(site.snap, Outcome.DEFER, True, site.runtime.settings)
    assert bad["reason"] == FAILED_REASON
    assert bad["zones_calling"] == bad["zones_not_open"] == bad["zones_unreadable"] == []
    assert bad["zones_counted"] == len(site.snap.zones) == 3


async def test_the_requests_are_rounded_to_two_digits(site: Site) -> None:
    site = await mixed_site(site)
    decision = replace(site.snap.decision, weighted=1.23456)
    attrs = heat_call_attributes(
        replace(site.snap, decision=decision), Outcome.HEAT, False, site.runtime.settings
    )
    assert attrs["requests"] == 1.23


@pytest.mark.parametrize(
    ("power_on_w", "power_on", "expected"),
    [
        (None, False, "not_set"),
        (None, True, "not_set"),
        (1000.0, True, "on"),
        (1000.0, False, "off"),
    ],
)
async def test_the_power_criterion_follows_the_start_value_and_the_decision(
    site: Site, power_on_w: float | None, power_on: bool, expected: str
) -> None:
    site = await mixed_site(site)
    settings = replace(
        site.runtime.settings, house=replace(site.runtime.settings.house, power_on_w=power_on_w)
    )
    snapshot = replace(site.snap, decision=replace(site.snap.decision, power_on=power_on))
    attrs = heat_call_attributes(snapshot, Outcome.HEAT, False, settings)
    assert attrs["power_criterion"] == expected


async def test_a_zone_counts_as_calling_only_when_counted_with_a_weight(site: Site) -> None:
    site = await mixed_site(site)
    snapshot = site.snap
    shares = list(snapshot.decision.zones)
    z1 = shares[0]
    # a partial request counted: named "partial"
    zones = list(snapshot.zones)
    zones[0] = replace(zones[0], result=replace(zones[0].result, request=0.5))
    half = replace(snapshot, zones=tuple(zones))
    attrs = heat_call_attributes(half, Outcome.HEAT, False, site.runtime.settings)
    assert attrs["zones_calling"][0]["request"] == "partial"
    # counted but nothing of it counts: not named
    shares[0] = replace(z1, weighted=0.0)
    quiet = replace(snapshot, decision=replace(snapshot.decision, zones=tuple(shares)))
    attrs = heat_call_attributes(quiet, Outcome.HEAT, False, site.runtime.settings)
    assert attrs["zones_calling"] == []
    # power only is not "asking (open)"
    shares[0] = replace(z1, role=Role.POWER_ONLY)
    power = replace(snapshot, decision=replace(snapshot.decision, zones=tuple(shares)))
    attrs = heat_call_attributes(power, Outcome.HEAT, False, site.runtime.settings)
    assert attrs["zones_calling"] == []
    # a share without a rule is named "none"
    shares[0] = replace(z1, reason=None)
    unruled = replace(snapshot, decision=replace(snapshot.decision, zones=tuple(shares)))
    attrs = heat_call_attributes(unruled, Outcome.HEAT, False, site.runtime.settings)
    assert attrs["zones_calling"][0]["rule"] == "none"


async def test_a_decision_not_aligned_with_the_zones_lists_nothing(site: Site) -> None:
    """Mixed up: more zones than shares (or fewer): no zone is named on a guess."""
    site = await mixed_site(site)
    snapshot = site.snap
    for zones in (
        snapshot.decision.zones[:-1],
        (*snapshot.decision.zones, snapshot.decision.zones[0]),
        (),
    ):
        crooked = replace(snapshot, decision=replace(snapshot.decision, zones=zones))
        attrs = heat_call_attributes(crooked, Outcome.HEAT, False, site.runtime.settings)
        assert attrs["zones_calling"] == []
        assert attrs["zones_not_open"] == []
        assert attrs["zones_unreadable"] == []
        assert attrs["zones_counted"] == 3


async def test_the_lists_keep_the_snapshots_order_and_the_titles_as_they_are(site: Site) -> None:
    site = await mixed_site(site)
    zones = list(site.snap.zones)
    zones[1] = replace(zones[1], title="")
    zones[2] = replace(zones[2], title="Zone {x} é")
    snapshot = replace(site.snap, zones=tuple(zones))
    attrs = heat_call_attributes(snapshot, Outcome.HEAT, False, site.runtime.settings)
    assert attrs["zones_not_open"] == [""]
    assert attrs["zones_unreadable"] == ["Zone {x} é"]


def test_iso_is_utc_iso_8601() -> None:
    text = iso(0.0)
    assert text is not None
    assert as_time(text) == moment(0.0)
    assert as_time(text).utcoffset() == timedelta(0)
    later = iso(1_797_595_200.5)
    assert later is not None
    assert as_time(later) == moment(1_797_595_200.5)


@pytest.mark.parametrize("bad", [None, math.nan, math.inf, -math.inf], ids=repr)
def test_iso_of_nothing_or_not_finite_is_none(bad: float | None) -> None:
    assert iso(bad) is None


@pytest.mark.parametrize("bad", [10**400, 1e300, -1e300, 1e20], ids=repr)
def test_iso_of_a_time_no_date_can_hold_is_none_not_a_crash(bad: float) -> None:
    """Wrong: a "time" beyond any date is shown as nothing."""
    assert iso(bad) is None


async def test_the_zone_attributes_have_exactly_the_plans_keys_and_values(site: Site) -> None:
    site = await mixed_site(site)
    settings = site.runtime.settings
    view, share = site.view("z1"), site.share("z1")
    attrs = zone_attributes(view, share, settings)
    assert set(attrs) == ZONE_KEYS
    assert attrs["rule"] == view.result.reason.value
    assert attrs["role"] == share.role.value == Role.COUNTED.value
    assert attrs["blocked"] is None
    assert attrs["problem"] is None
    assert attrs["alone"] is False
    assert attrs["open"] is view.result.open
    assert attrs["demand"] == round(view.result.demand * 100) == 100  # type: ignore[operator]
    assert attrs["shortfall"] == round(view.result.shortfall, 1)  # type: ignore[arg-type]
    assert attrs["shortfall"] == 1.5
    cold = view.result.state.cold_since
    assert cold is not None
    assert as_time(attrs["waiting_since"]) == moment(cold)
    assert attrs["settled"] is view.result.settled
    assert attrs["rogue"] is False
    assert attrs["never"] == []
    json_bytes(attrs)
    # the unreadable zone: what blocks it and what its problem is, no demand to show
    stale = zone_attributes(site.view("z3"), site.share("z3"), settings)
    assert stale["problem"] == Problem.STALE.value
    assert stale["role"] == Role.UNREADABLE.value
    assert stale["blocked"] == site.view("z3").result.blocked.value  # type: ignore[union-attr]


async def test_the_zone_attributes_round_to_whole_percent_and_tenths_of_a_kelvin(
    site: Site,
) -> None:
    site = await mixed_site(site)
    view, share = site.view("z1"), site.share("z1")
    for demand, shortfall, expected_demand, expected_shortfall in (
        (0.456, 1.26, 46, 1.3),
        (0.4549, 1.24, 45, 1.2),
        (0.0, 0.0, 0, 0.0),
        (1.0, 3.0, 100, 3.0),
    ):
        changed = replace(view, result=replace(view.result, demand=demand, shortfall=shortfall))
        attrs = zone_attributes(changed, share, site.runtime.settings)
        assert attrs["demand"] == expected_demand
        assert isinstance(attrs["demand"], int)
        assert attrs["shortfall"] == expected_shortfall
    unknown = replace(view, result=replace(view.result, demand=None, shortfall=None))
    attrs = zone_attributes(unknown, share, site.runtime.settings)
    assert attrs["demand"] is None
    assert attrs["shortfall"] is None


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf], ids=repr)
async def test_a_number_that_is_not_finite_shows_as_nothing_not_a_crash(
    site: Site, bad: float
) -> None:
    """Mixed up: the core never gives one, but an attribute is never the place for NaN."""
    site = await mixed_site(site)
    view, share = site.view("z1"), site.share("z1")
    changed = replace(
        view,
        asking_share=bad,
        result=replace(view.result, demand=bad, shortfall=bad),
    )
    attrs = zone_attributes(changed, share, site.runtime.settings)
    assert attrs["demand"] is None
    assert attrs["shortfall"] is None
    assert attrs["asking_share"] is None
    json_bytes(attrs)


async def test_the_asking_share_is_a_whole_percent_or_nothing(site: Site) -> None:
    site = await mixed_site(site)
    view, share = site.view("z1"), site.share("z1")
    for value, expected in ((None, None), (0.0, 0), (0.456, 46), (1.0, 100)):
        attrs = zone_attributes(replace(view, asking_share=value), share, site.runtime.settings)
        assert attrs["asking_share"] == expected
    assert (
        zone_attributes(replace(view, asking_share=0.456), share, site.runtime.settings)[
            "asking_share"
        ]
        == 46
    )


async def test_alone_is_the_zones_option_never_the_weight(site: Site) -> None:
    """E3-23: whatever the weight says, ``alone`` is whether the zone is in the Zones option."""
    site = await mixed_site(site)
    view, share = site.view("z1"), site.share("z1")
    plain = site.runtime.settings
    chosen = replace(plain, alone=frozenset({"z1"}))
    heavy = replace(view, weight=2.0)
    light = replace(view, weight=1.0)
    assert zone_attributes(heavy, share, plain)["alone"] is False
    assert zone_attributes(light, share, plain)["alone"] is False
    assert zone_attributes(heavy, share, chosen)["alone"] is True
    assert zone_attributes(light, share, chosen)["alone"] is True
    other = replace(plain, alone=frozenset({"z2", "gone"}))
    assert zone_attributes(view, share, other)["alone"] is False


async def test_the_checks_flags_are_shown_as_the_snapshot_says(site: Site) -> None:
    site = await mixed_site(site)
    view, share = site.view("z1"), site.share("z1")
    flagged = replace(view, rogue=True, never=(NeverCall.NO_RULE, NeverCall.WEIGHT_ZERO))
    attrs = zone_attributes(flagged, share, site.runtime.settings)
    assert attrs["rogue"] is True
    assert attrs["never"] == ["no_rule", "weight_zero"]
    assert zone_attributes(view, None, site.runtime.settings)["role"] is None


async def test_no_zone_attribute_holds_an_entity_id(site: Site) -> None:
    site = await mixed_site(site)
    for uid in ("z1", "z2", "z3"):
        attrs = zone_attributes(site.view(uid), site.share(uid), site.runtime.settings)
        text = json.dumps(attrs, default=str)
        assert "climate." not in text
        assert "sensor." not in text
        assert "switch." not in text


async def _view(site: Site, **result: Any) -> ZoneView:
    base = site.view("z1")
    return replace(base, result=replace(base.result, **result))


@pytest.mark.parametrize(
    ("request_value", "expected"),
    [
        (1.0, ZoneRequest.FULL),
        (0.99, ZoneRequest.PARTIAL),
        (0.5, ZoneRequest.PARTIAL),
        (0.49, ZoneRequest.NONE),
        (0.0, ZoneRequest.NONE),
    ],
)
async def test_the_request_states_are_none_partial_full(
    site: Site, request_value: float, expected: ZoneRequest
) -> None:
    site = await mixed_site(site)
    assert zone_request_state(await _view(site, request=request_value), False) is expected


@pytest.mark.parametrize("block", sorted(SKIPPED_BLOCKS), ids=lambda b: b.value)
async def test_a_zone_off_or_with_its_window_open_is_skipped(site: Site, block: Block) -> None:
    site = await mixed_site(site)
    assert zone_request_state(await _view(site, blocked=block, request=0.0), False) is (
        ZoneRequest.SKIPPED
    )


@pytest.mark.parametrize("block", sorted(UNREADABLE_BLOCKS), ids=lambda b: b.value)
async def test_a_zone_that_cannot_be_read_is_unknown(site: Site, block: Block) -> None:
    site = await mixed_site(site)
    assert zone_request_state(await _view(site, blocked=block, request=0.0), False) is None


async def test_a_problem_makes_the_state_unknown_whatever_else_it_says(site: Site) -> None:
    site = await mixed_site(site)
    for problem in Problem:
        view = replace(await _view(site, request=1.0), problem=problem)
        assert zone_request_state(view, False) is None
        walled = replace(await _view(site, blocked=Block.WINDOW_OPEN), problem=problem)
        assert zone_request_state(walled, False) is None  # the problem comes before "skipped"


async def test_a_failed_check_makes_every_state_unknown(site: Site) -> None:
    site = await mixed_site(site)
    for request_value in (0.0, 0.5, 1.0):
        view = await _view(site, request=request_value)
        assert zone_request_state(view, True) is None
    skipped = await _view(site, blocked=Block.ZONE_OFF)
    assert zone_request_state(skipped, True) is None


def test_the_blocks_the_states_are_built_on_are_the_cores() -> None:
    assert SKIPPED_BLOCKS == {Block.ZONE_OFF, Block.WINDOW_OPEN}
    assert UNREADABLE_BLOCKS == {Block.BAD_PARAMS, Block.NO_CLOCK, Block.STALE, Block.NO_DATA}
    assert not SKIPPED_BLOCKS & UNREADABLE_BLOCKS
    assert {member.value for member in ZoneRequest} == {"none", "partial", "full", "skipped"}
    assert {member.value for member in PowerCriterion} == {"on", "off", "not_set"}


# --- the agreement --------------------------------------------------------------------------------


async def test_vt_heating_with_the_house_idle_is_needless_call_since_the_change(
    site: Site,
) -> None:
    site = await idle_site(site, "off")
    assert site.agreement().state == Agreement.AGREE.value
    set_state(site.hass, BOILER, "on")
    await site.advance(120)
    state = site.agreement()
    assert state.state == Agreement.NEEDLESS_CALL.value
    since = as_time(state.attributes["since"])
    assert since == moment(site.snap.compare.since)  # type: ignore[arg-type]
    assert since <= dt_util.utcnow()
    assert since >= dt_util.utcnow() - timedelta(seconds=150)
    await site.advance(300)
    assert as_time(site.agreement().attributes["since"]) == since  # moves only at a change
    assert set(site.agreement().attributes["options"]) == {m.value for m in Agreement}
    assert site.agreement().attributes["device_class"] == "enum"


async def test_the_plugin_heating_while_vt_is_off_is_a_zone_waiting(site: Site) -> None:
    site = await asking_site(site, "off")
    assert site.agreement().state == Agreement.ZONE_WAITING.value
    set_state(site.hass, BOILER, "on")
    await site.advance(60)
    assert site.agreement().state == Agreement.AGREE.value


@pytest.mark.parametrize("boiler", ["unavailable", "unknown", "banana", None], ids=repr)
async def test_a_boiler_that_is_not_known_is_not_compared(site: Site, boiler: str | None) -> None:
    """Missing or wrong: nothing is judged on it, neither a needless call nor a waiting zone."""
    site = await idle_site(site, boiler)
    assert site.agreement().state == Agreement.NOT_COMPARED.value
    await site.advance(120)
    assert site.minutes("needless_call").state == "0"
    assert site.minutes("zone_waiting").state == "0"


async def test_after_a_failed_evaluation_the_agreement_is_not_compared(site: Site) -> None:
    site = await idle_site(site, "on")
    assert site.agreement().state == Agreement.NEEDLESS_CALL.value
    with evaluation_fails():
        site.runtime.async_evaluate()
        await site.hass.async_block_till_done()
    assert site.agreement().state == Agreement.NOT_COMPARED.value
    await site.advance(30)
    assert site.agreement().state == Agreement.NEEDLESS_CALL.value


async def test_the_agreement_after_a_failed_stretch_starts_again_and_counts_nothing_twice(
    site: Site,
) -> None:
    """Needless from the start, evaluations fail for ten minutes, then it is needless still:
    while failed the state is not compared and has no start; after the recovery the start is the
    recovery, not the first needless moment; the minutes and the spell are those of before."""
    site = await idle_site(site, "on")
    await site.advance(300)
    first = as_time(site.agreement().attributes["since"])
    minutes = site.minutes("needless_call")
    assert minutes.attributes["spells"] == 1
    failed_at = dt_util.utcnow()
    with evaluation_fails():
        await site.advance(600)
        assert site.runtime.failed is True
        agreement = site.agreement()
        assert agreement.state == Agreement.NOT_COMPARED.value
        assert agreement.attributes["since"] is None
    await site.advance(30)
    assert site.runtime.failed is False
    agreement = site.agreement()
    assert agreement.state == Agreement.NEEDLESS_CALL.value
    since = as_time(agreement.attributes["since"])
    assert since > first
    assert since >= failed_at + timedelta(seconds=600)
    assert since <= dt_util.utcnow()
    after = site.minutes("needless_call")
    assert after.state == minutes.state  # the failed stretch is in no total
    assert after.attributes["spells"] == minutes.attributes["spells"] == 1  # and is no new spell


# --- the minutes ----------------------------------------------------------------------------------


async def test_ten_minutes_of_needless_call_are_ten_whole_minutes_in_one_spell(
    site: Site,
) -> None:
    site = await idle_site(site, "on")
    before = site.snap.compare.needless_s
    await site.advance(600)
    state = site.minutes("needless_call")
    compare = site.snap.compare
    assert compare.needless_s - before == pytest.approx(600.0, abs=30.0)
    assert state.state == str(int(compare.needless_s // 60))
    assert int(state.state) >= 9
    assert state.attributes["spells"] == 1
    assert state.attributes["unit_of_measurement"] == "min"
    assert state.attributes["device_class"] == "duration"
    assert state.attributes["state_class"] == "total"
    last_reset = as_time(state.attributes["last_reset"])
    assert last_reset == moment(compare.counted_since)  # type: ignore[arg-type]
    assert as_time(state.attributes["counted_since"]) == last_reset
    assert site.minutes("zone_waiting").state == "0"


async def test_the_waiting_minutes_count_a_zone_waiting_for_vt(site: Site) -> None:
    site = await asking_site(site, "off")
    await site.advance(600)
    state = site.minutes("zone_waiting")
    assert state.state == str(int(site.snap.compare.waiting_s // 60))
    assert int(state.state) >= 9
    assert state.attributes["spells"] == 1
    assert site.minutes("needless_call").state == "0"


async def test_the_minute_counters_are_totals_with_a_start_time_never_a_meter(
    site: Site,
) -> None:
    """E3-21: ``total_increasing`` would read a total restored a little lower as a reset."""
    site = await idle_site(site, "on")
    registry = er.async_get(site.hass)
    for kind in ("needless_call", "zone_waiting"):
        state = site.minutes(kind)
        assert state.attributes["state_class"] == "total"
        assert state.attributes["state_class"] != "total_increasing"
        assert "last_reset" in state.attributes
        assert registry.async_get(state.entity_id) is not None


async def test_the_minutes_are_whole_minutes_only(site: Site) -> None:
    site = await idle_site(site, "on")
    await site.advance(90)
    assert site.minutes("needless_call").state.isdigit()  # whole minutes, never "1.5"


async def test_the_minutes_continue_after_a_restart_with_the_same_start_time(
    site: Site,
) -> None:
    site = await idle_site(site, "on")
    await site.advance(900)
    before = site.minutes("needless_call")
    entity_id = before.entity_id
    assert int(before.state) >= 14
    assert site.entry is not None
    assert await site.hass.config_entries.async_reload(site.entry.entry_id)
    await site.hass.async_block_till_done()
    after = site.hass.states.get(entity_id)
    assert after is not None
    assert after.state == before.state
    assert after.attributes["last_reset"] == before.attributes["last_reset"]
    assert after.attributes["counted_since"] == before.attributes["counted_since"]
    assert after.attributes["spells"] == before.attributes["spells"]


async def test_a_lower_restored_total_is_taken_and_last_reset_is_unchanged(
    site: Site, hass_storage: dict[str, Any]
) -> None:
    """E3-21: a crash can leave the store older than the last state shown: the new state is
    lower, and `last_reset` does not move, so the statistics read a small negative change, never
    a meter reset."""
    site = await idle_site(site, "on")
    await site.advance(1200)
    before = site.minutes("needless_call")
    assert site.entry is not None
    assert await site.hass.config_entries.async_unload(site.entry.entry_id)
    await site.hass.async_block_till_done()
    data = hass_storage[STORE_KEY]["data"]
    shown_s = data["compare"]["needless_s"]
    data["compare"]["needless_s"] = shown_s - 600.0
    assert await site.hass.config_entries.async_setup(site.entry.entry_id)
    await site.hass.async_block_till_done()
    after = site.hass.states.get(before.entity_id)
    assert after is not None
    assert int(after.state) == int(before.state) - 10
    assert after.attributes["last_reset"] == before.attributes["last_reset"]
    assert after.attributes["state_class"] == "total"


# --- a request sensor for each zone ---------------------------------------------------------------


async def zones_site(site: Site) -> Site:
    """Eight counted zones in the states the sensor shows: asking, quiet, window open, zone off,
    silent sensor, never linked, in VT's safety, not ready."""
    site.vt()
    site.add_boiler("off")
    site.add_zone("full", on_percent=1.0)
    site.add_zone("none", **NO_ASK)
    window = site.add_zone("window", on_percent=1.0)
    site.add_zone("off", vtherm_hvac_mode="off", requested_hvac_mode="off", hvac_off_reason="m")
    site.add_zone("stale", **NO_ASK)
    site.add_zone("unlinked", on_percent=1.0)
    site.add_zone("safety", **NO_ASK)
    site.add_zone("unready", ready=False)
    await site.setup()
    links = {uid: site.link(uid) for uid in site.fakes if uid != "unlinked"}
    await site.advance(SETTLED_S)
    window.vtherm_hvac_mode = "off"
    window.requested_hvac_mode = "heat"
    window.hvac_off_reason = "hvac_off_window_detection"
    await links["window"].refresh_state()
    set_state(site.hass, "sensor.test_temp_stale", "unavailable")
    set_state(
        site.hass,
        climate_entity("safety"),
        "heat",
        is_ready=True,
        preset_mode="none",
        safety_manager={"safety_state": "on"},
    )
    await site.advance(90)
    return site


async def test_each_zones_sensor_shows_its_request_or_unknown(site: Site) -> None:
    site = await zones_site(site)
    problems = {z.unique_id: z.problem for z in site.snap.zones}
    blocked = {z.unique_id: z.result.blocked for z in site.snap.zones}
    assert blocked["window"] is Block.WINDOW_OPEN
    assert blocked["off"] is Block.ZONE_OFF
    assert problems["stale"] is Problem.STALE
    assert problems["unlinked"] is Problem.UNLINKED
    assert problems["safety"] is Problem.SAFETY
    assert problems["unready"] is Problem.NOT_READY
    expected = {
        "full": "full",
        "none": "none",
        "window": "skipped",
        "off": "skipped",
        "stale": "unknown",
        "unlinked": "unknown",
        "safety": "unknown",
        "unready": "unknown",
    }
    for uid, text in expected.items():
        state = site.zone_request(uid)
        assert state.state == text, uid
        assert state.state != "unavailable"  # the zone is counted: the sensor is there
    assert site.zone_request("full").attributes["device_class"] == "enum"
    assert set(site.zone_request("full").attributes["options"]) == {m.value for m in ZoneRequest}


async def test_a_zones_attributes_are_the_snapshots(site: Site) -> None:
    site = await zones_site(site)
    for uid in site.fakes:
        attrs = site.zone_request(uid).attributes
        expected = zone_attributes(site.view(uid), site.share(uid), site.runtime.settings)
        for key, value in expected.items():
            assert attrs[key] == value, (uid, key)
        assert set(ZONE_KEYS) <= set(attrs)
    full = site.zone_request("full").attributes
    assert full["demand"] == 100
    assert full["shortfall"] == 1.5
    assert full["open"] is True
    assert full["role"] == Role.COUNTED.value
    assert full["waiting_since"] is not None
    assert site.zone_request("none").attributes["waiting_since"] is None
    assert site.zone_request("stale").attributes["problem"] == Problem.STALE.value
    assert site.zone_request("window").attributes["blocked"] == Block.WINDOW_OPEN.value


async def test_alone_follows_the_zones_option_whatever_the_weight(site: Site) -> None:
    site.vt()
    site.add_boiler("off")
    site.add_zone("z1", on_percent=1.0)
    site.add_zone("z2", on_percent=1.0)
    await site.setup(options={"alone": ["z1"]})
    site.link("z1")
    site.link("z2")
    await site.advance(SETTLED_S)
    assert site.view("z1").weight == 2.0
    assert site.view("z2").weight == 1.0
    assert site.zone_request("z1").attributes["alone"] is True
    assert site.zone_request("z2").attributes["alone"] is False


async def test_the_state_of_every_zone_is_unknown_after_a_failed_evaluation(site: Site) -> None:
    """E3-25: the last snapshot's request is not shown as the present one."""
    site = await zones_site(site)
    assert site.zone_request("full").state == "full"
    with evaluation_fails():
        site.runtime.async_evaluate()
        await site.hass.async_block_till_done()
    for uid in site.fakes:
        state = site.zone_request(uid)
        assert state.state == "unknown", uid
    await site.advance(30)
    assert site.zone_request("full").state == "full"


async def test_a_zone_sensor_holds_no_request_for_a_zone_nobody_can_read(site: Site) -> None:
    """Unlinked: nothing is known of it, so nothing is claimed: unknown, never "none"."""
    site.vt()
    site.add_boiler("off")
    site.add_zone("z1", **NO_ASK)
    await site.setup()
    await site.advance(60)
    assert site.view("z1").problem is Problem.UNLINKED
    assert site.zone_request("z1").state == "unknown"


# --- zones ticked and unticked in VT --------------------------------------------------------------


async def test_a_zone_ticked_in_vt_later_gets_its_sensor_at_the_next_evaluation(
    site: Site,
) -> None:
    site = await asking_site(site, "off")
    site.add_zone("z2", on_percent=1.0, counted=False)
    site.link("z2")
    await site.advance(30)
    assert site.snap.others == ("z2",)
    assert (
        er.async_get(site.hass).async_get_entity_id(
            "sensor", DOMAIN, site.unique_id("zone_request", "z2")
        )
        is None
    )
    site.set_counted("z2", True)
    await site.advance(30)
    assert site.zone_request("z2").state != "unavailable"
    assert (
        site.zone_request("z2")
        .attributes["friendly_name"]
        .endswith(TEXTS["sensor"]["zone_request"]["name"].format(zone="Zone z2"))
    )


async def test_a_zone_unticked_loses_its_sensor_and_it_comes_back_with_the_same_entity_id(
    site: Site,
) -> None:
    site = await asking_site(site, "off")
    site.add_zone("z2", on_percent=1.0)
    site.link("z2")
    await site.advance(60)
    entity_id = site.entity_id("sensor", "zone_request", "z2")
    assert site.zone_request("z2").state != "unavailable"
    site.set_counted("z2", False)
    await site.advance(30)
    await site.hass.async_block_till_done()
    gone = site.hass.states.get(entity_id)
    assert gone is not None
    assert gone.state == "unavailable"  # the registry entry stays: "no longer provided"
    assert er.async_get(site.hass).async_get(entity_id) is not None
    assert site.zone_request("z2").state == "unavailable"
    site.set_counted("z2", True)
    await site.advance(60)
    assert site.entity_id("sensor", "zone_request", "z2") == entity_id  # the same entity id
    assert site.hass.states.get(entity_id).state != "unavailable"  # type: ignore[union-attr]


async def test_the_zones_that_stay_are_not_touched_when_another_goes(site: Site) -> None:
    site = await asking_site(site, "off")
    site.add_zone("z2", on_percent=1.0)
    site.link("z2")
    await site.advance(60)
    before = site.entity_id("sensor", "zone_request", "z1")
    site.set_counted("z2", False)
    await site.advance(60)
    assert site.entity_id("sensor", "zone_request", "z1") == before
    assert site.zone_request("z1").state == "full"


async def test_a_failed_evaluation_adds_and_removes_no_sensor(site: Site) -> None:
    site = await asking_site(site, "off")
    site.add_zone("z2", on_percent=1.0, counted=False)
    site.link("z2")
    await site.advance(30)
    site.add_zone("z3", on_percent=1.0)
    site.link("z3")
    site.set_counted("z2", True)
    before = {e.entity_id for e in site.plugin_entries()}
    with evaluation_fails():
        await site.advance(90)
        assert site.runtime.failed is True
        assert {e.entity_id for e in site.plugin_entries()} == before
        for entity_id in before:
            assert site.hass.states.get(entity_id) is not None
    await site.advance(60)  # the next good evaluation applies what VT now says
    assert site.runtime.failed is False
    assert {e.entity_id for e in site.plugin_entries()} > before
    assert site.zone_request("z2").state != "unavailable"
    assert site.zone_request("z3").state != "unavailable"


async def test_a_disabled_zone_sensor_and_then_the_zone_unticked_logs_nothing(
    site: Site, caplog: pytest.LogCaptureFixture
) -> None:
    """The user disables a zone's request sensor, the entry reloads, then the zone is unticked in
    VT's central boiler: the plugin has nothing to remove for the sensor Home Assistant never
    added, and logs no warning, no error and no forgotten task, now or on ticking it again."""
    site = await asking_site(site, "off")
    site.add_zone("z2", on_percent=1.0)
    site.link("z2")
    await site.advance(SETTLED_S)
    registry = er.async_get(site.hass)
    disabled = site.entity_id("sensor", "zone_request", "z2")
    registry.async_update_entity(disabled, disabled_by=er.RegistryEntryDisabler.USER)
    assert site.entry is not None
    assert await site.hass.config_entries.async_reload(site.entry.entry_id)
    await site.hass.async_block_till_done()
    await site.advance(SETTLED_S)
    assert site.hass.states.get(disabled) is None  # disabled: no state
    assert site.zone_request("z1").state == "full"
    caplog.clear()
    for counted in (False, True, False):
        site.set_counted("z2", counted)
        await site.advance(90)
        await site.hass.async_block_till_done()
        assert site.runtime.failed is False
        assert site.heat().state == "on"
        assert site.hass.states.get(disabled) is None
        assert site.zone_request("z1").state == "full"
    noisy = [
        r
        for r in caplog.records
        if r.levelno >= logging.WARNING
        # asyncio's slow-callback note comes from the test's jumps of the clock, not the plugin
        and not (r.name == "asyncio" and r.levelno == logging.WARNING and "took" in r.getMessage())
    ]
    assert [(r.name, r.getMessage()) for r in noisy] == []
    assert "was never retrieved" not in caplog.text


async def test_a_listener_that_cannot_update_the_sensors_never_stops_the_runtime(
    site: Site, caplog: pytest.LogCaptureFixture
) -> None:
    """Missing or wrong: Home Assistant refuses the new entities; the evaluation, the heat call
    and the other sensors go on."""
    site = await asking_site(site, "off")
    site.add_zone("z2", on_percent=1.0, counted=False)
    site.link("z2")
    await site.advance(30)
    site.set_counted("z2", True)
    with patch.object(sensor_module, "ZoneRequestSensor", side_effect=RuntimeError("boom")):
        await site.advance(90)
    assert site.runtime.failed is False
    assert site.heat().state == "on"
    warnings = [
        r
        for r in caplog.records
        if r.levelno == logging.WARNING and "request sensors could not be updated" in r.getMessage()
    ]
    assert len(warnings) == 1  # logged once, not at every evaluation
    await site.advance(30)  # the next evaluation tries again, and now it works
    assert site.zone_request("z2").state != "unavailable"


async def test_unload_removes_the_listeners_and_makes_the_entities_unavailable(
    site: Site,
) -> None:
    site = await asking_site(site, "off")
    runtime = site.runtime
    ids = [e.entity_id for e in site.plugin_entries()]
    assert len(ids) == 5
    assert site.entry is not None
    assert await site.hass.config_entries.async_unload(site.entry.entry_id)
    await site.hass.async_block_till_done()
    assert runtime.stopped is True
    assert runtime._listeners == []  # the entities' and the sensors' listeners are gone
    for entity_id in ids:
        state = site.hass.states.get(entity_id)
        assert state is not None
        assert state.state == "unavailable"
    # a later change of VT's zones reaches no entity: nothing is evaluated any more
    site.add_zone("z2", on_percent=1.0)
    await site.advance(120)
    assert {e.entity_id for e in site.plugin_entries()} == set(ids)


async def test_a_platform_that_fails_to_unload_leaves_the_runtime_running(site: Site) -> None:
    site = await asking_site(site, "off")
    runtime = site.runtime
    assert site.entry is not None
    with patch.object(ConfigEntries, "async_unload_platforms", AsyncMock(return_value=False)):
        assert await async_unload_entry(site.hass, site.entry) is False
    assert runtime.stopped is False
    at = site.snap.at
    await site.advance(60)
    assert site.snap.at > at  # still evaluating
    assert site.heat().state == "on"


async def test_a_reload_gives_the_same_entities(site: Site) -> None:
    site = await asking_site(site, "off")
    before = {e.unique_id: e.entity_id for e in site.plugin_entries()}
    assert site.entry is not None
    assert await site.hass.config_entries.async_reload(site.entry.entry_id)
    await site.hass.async_block_till_done()
    assert {e.unique_id: e.entity_id for e in site.plugin_entries()} == before
    await site.advance(SETTLED_S)  # VT keeps its links; the new runtime reads them again
    assert site.heat().state == "on"


# --- titles ---------------------------------------------------------------------------------------


async def test_two_zones_with_the_same_title_are_two_sensors_each_with_its_own_state(
    site: Site,
) -> None:
    """Mixed up: VT lets two thermostats share a title; their unique ids differ."""
    site.vt()
    site.add_boiler("off")
    site.add_zone("z1", title="Zone A", on_percent=1.0)
    site.add_zone("z2", title="Zone A", **NO_ASK)
    await site.setup()
    site.link("z1")
    site.link("z2")
    await site.advance(SETTLED_S)
    one, two = site.zone_request("z1"), site.zone_request("z2")
    assert one.entity_id != two.entity_id
    assert site.unique_id("zone_request", "z1") != site.unique_id("zone_request", "z2")
    assert one.state == "full"
    assert two.state == "none"
    calling = site.heat().attributes["zones_calling"]
    assert [c["zone"] for c in calling] == ["Zone A"]


async def test_a_zone_with_an_empty_title_still_gets_a_sensor(site: Site) -> None:
    site.vt()
    site.add_boiler("off")
    site.add_zone("z1", title="", on_percent=1.0)
    await site.setup()
    site.link("z1")
    await site.advance(SETTLED_S)
    assert site.view("z1").title == ""
    state = site.zone_request("z1")
    assert state.state == "full"
    assert state.entity_id.startswith("sensor.")
    assert site.heat().attributes["zones_calling"][0]["zone"] == ""
    assert site.heat().state == "on"


async def test_a_zone_with_an_empty_title_is_named_by_its_id_without_stray_spaces(
    site: Site,
) -> None:
    """The name template holds the zone: an empty title would leave " request" with a leading
    space; the sensor is named by VT's entry id instead."""
    site.vt()
    site.add_boiler("off")
    site.add_zone("z1", title="", on_percent=1.0)
    await site.setup()
    site.link("z1")
    await site.advance(SETTLED_S)
    name = TEXTS["sensor"]["zone_request"]["name"].format(zone="z1")
    friendly = site.zone_request("z1").attributes["friendly_name"]
    assert friendly == f"{TITLE} {name}"
    assert "z1" in friendly
    assert "  " not in friendly
    assert friendly == friendly.strip()
    entry = er.async_get(site.hass).async_get(site.entity_id("sensor", "zone_request", "z1"))
    assert entry is not None
    assert "z1" in entry.entity_id


async def test_a_title_with_braces_is_shown_as_it_is(site: Site) -> None:
    site.vt()
    site.add_boiler("off")
    site.add_zone("z1", title="Zone {A} %s", on_percent=1.0)
    await site.setup()
    site.link("z1")
    await site.advance(SETTLED_S)
    assert site.zone_request("z1").state == "full"
    assert "Zone {A} %s" in site.zone_request("z1").attributes["friendly_name"]


# --- nothing is written to VT ---------------------------------------------------------------------


async def test_nothing_is_written_to_vt_the_boiler_or_the_devices(site: Site) -> None:
    site.vt()
    site.add_boiler("off")
    site.add_zone("z1", on_percent=1.0)
    events: list[Event] = []

    @callback
    def record(event: Event) -> None:
        events.append(event)

    site.hass.bus.async_listen(MATCH_ALL, record)
    updated: list[str] = []
    real = ConfigEntries.async_update_entry

    def watching(self: ConfigEntries, entry: Any, **kwargs: Any) -> bool:
        updated.append(entry.domain)
        return real(self, entry, **kwargs)

    registry = er.async_get(site.hass)
    others_before = {e.entity_id: (e.platform, e.unique_id) for e in registry.entities.values()}
    vt_states = {
        entity_id: site.hass.states.get(entity_id)
        for entity_id in (BOILER, climate_entity("z1"), "sensor.test_temp_z1")
    }
    with patch.object(ConfigEntries, "async_update_entry", watching):
        await site.setup()
        site.link("z1")
        for state in ("on", "off", "on"):
            await site.advance(300)
            set_state(site.hass, BOILER, state)
        await site.advance(300)
    assert site.heat().state == "on"
    assert [e for e in events if e.event_type == EVENT_CALL_SERVICE] == []
    assert VT_DOMAIN not in updated
    plugin_ids = {e.entity_id for e in site.plugin_entries()}
    changed = {
        e.data["entity_id"]
        for e in events
        if e.event_type == "state_changed" and e.data["entity_id"] not in plugin_ids
    }
    assert changed <= {BOILER}  # the test's own change of VT's boiler, nothing else of VT's
    for entity_id, before in vt_states.items():
        after = site.hass.states.get(entity_id)
        assert after is not None
        assert before is not None
        if entity_id != BOILER:
            assert after == before
    for entity_id, (platform, unique_id) in others_before.items():
        entry = registry.async_get(entity_id)
        assert entry is not None
        assert (entry.platform, entry.unique_id) == (platform, unique_id)
    added = {e.platform for e in registry.entities.values() if e.entity_id not in others_before}
    assert added == {DOMAIN}
    assert site.entry is not None
    for device in dr.async_get(site.hass).devices:
        assert VT_DOMAIN not in {identifier[0] for identifier in device.identifiers}
        assert {identifier[0] for identifier in device.identifiers} <= {DOMAIN}
    own = dr.async_entries_for_config_entry(dr.async_get(site.hass), site.entry.entry_id)
    assert [d.identifiers for d in own] == [{(DOMAIN, site.entry.entry_id)}]


# --- entities without data, zones gone, times no date can hold ------------------------------------


def unstarted(site: Site) -> tuple[FgdRuntime, MockConfigEntry]:
    """A runtime that has not evaluated: it has no snapshot and answers "defer"."""
    entry = MockConfigEntry(domain=DOMAIN, data={}, title=TITLE)
    entry.add_to_hass(site.hass)
    runtime = FgdRuntime(site.hass, entry)
    assert runtime.snapshot is None
    return runtime, entry


async def test_every_entity_without_a_snapshot_has_no_value_and_no_attributes(site: Site) -> None:
    """Nothing is decided on data that is not there: unknown, never "heat", no crash."""
    site = await asking_site(site)
    view = site.view("z1")
    runtime, entry = unstarted(site)
    heat = binary_sensor_module.HeatCallSensor(runtime, entry)
    agreement = sensor_module.AgreementSensor(runtime, entry)
    counters = [
        sensor_module.MinutesSensor(runtime, entry, Agreement.NEEDLESS_CALL),
        sensor_module.MinutesSensor(runtime, entry, Agreement.ZONE_WAITING),
    ]
    request = sensor_module.ZoneRequestSensor(runtime, entry, view)
    assert heat.is_on is None
    assert heat.extra_state_attributes is None
    assert agreement.native_value is None
    assert agreement.extra_state_attributes is None
    for counter in counters:
        assert counter.native_value is None
        assert counter.last_reset is None
        assert counter.extra_state_attributes is None
    assert request.available is False
    assert request.native_value is None
    assert request.extra_state_attributes is None


async def test_a_zone_that_is_not_in_the_snapshot_has_no_state_and_is_unavailable(
    site: Site,
) -> None:
    """A request sensor outlives its zone for a moment (the zone is unticked): it reads as
    unavailable, with no value and no attributes, rather than showing another zone's."""
    site = await mixed_site(site)
    gone = replace(site.view("z1"), unique_id="zone-that-is-not-counted")
    request = sensor_module.ZoneRequestSensor(site.runtime, site.entry, gone)
    assert request.available is False
    assert request.native_value is None
    assert request.extra_state_attributes is None
    real = sensor_module.ZoneRequestSensor(site.runtime, site.entry, site.view("z1"))
    assert real.available is True
    assert real.native_value == site.state("sensor", "zone_request", "z1").state
    assert real.extra_state_attributes is not None


@pytest.mark.parametrize(
    "counted_since",
    [None, math.nan, math.inf, -math.inf, 1e30, -1e30, 10**400],
    ids=["none", "nan", "inf", "minus_inf", "huge", "minus_huge", "beyond_a_float"],
)
async def test_a_counting_start_no_date_can_hold_gives_no_last_reset_and_no_crash(
    site: Site, counted_since: float | None
) -> None:
    site = await asking_site(site)
    snapshot = site.snap
    odd = replace(snapshot, compare=replace(snapshot.compare, counted_since=counted_since))
    counter = sensor_module.MinutesSensor(site.runtime, site.entry, Agreement.NEEDLESS_CALL)
    with patch.object(FgdRuntime, "snapshot", new_callable=PropertyMock, return_value=odd):
        assert counter.last_reset is None
        assert isinstance(counter.native_value, int)
        attributes = counter.extra_state_attributes
        assert attributes is not None
        assert attributes["counted_since"] is None
        json_bytes(attributes)
