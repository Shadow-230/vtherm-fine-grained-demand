"""The plugin's entities: the heat call, the agreement with VT, the two minute counters and one
request sensor per counted zone.

VT is stood in for by
``tests/vt_fakes.py`` (``DeciderApi``, the real ``vtherm_api`` API with its central boiler as a
fake; ``FakeApi`` for a VT that cannot ask a plugin); the plugin's entry is set up through Home
Assistant, so the platforms really add the entities. The clock is frozen and moved by the test.
Generic titles only; texts are read from the translations file, never copied.

The heat call's state is the answer VT gets (``runtime.answer``), not the last evaluation's
result: the tests where the two differ are the blind, the failed and the recovering plugin. Its
attributes say whether VT follows (``control``) and what VT's thresholds and boiler were at VT's
last question. Wrong, missing or unknown data shows as unknown or unavailable, never as "heat", and
no state or attribute carries an entity id. The plugin writes nothing to VT: it answers when VT
asks and asks VT to decide again; VT sends the commands.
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
from types import SimpleNamespace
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
from homeassistant.util.unit_system import US_CUSTOMARY_SYSTEM
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from custom_components.vtherm_zone_boiler_demand import PLATFORMS, async_unload_entry
from custom_components.vtherm_zone_boiler_demand import binary_sensor as binary_sensor_module
from custom_components.vtherm_zone_boiler_demand import entity as entity_module
from custom_components.vtherm_zone_boiler_demand import options as options_module
from custom_components.vtherm_zone_boiler_demand import runtime as runtime_module
from custom_components.vtherm_zone_boiler_demand import sensor as sensor_module
from custom_components.vtherm_zone_boiler_demand.const import DOMAIN
from custom_components.vtherm_zone_boiler_demand.core.compare import Agreement
from custom_components.vtherm_zone_boiler_demand.core.heat import HeatReason, Pump
from custom_components.vtherm_zone_boiler_demand.core.house import (
    HouseReason,
    Outcome,
    Role,
    ZoneShare,
)
from custom_components.vtherm_zone_boiler_demand.core.never import NeverCall
from custom_components.vtherm_zone_boiler_demand.core.params import (
    HeatParams,
    HouseParams,
    Way,
    ZoneSettings,
)
from custom_components.vtherm_zone_boiler_demand.core.reading import Problem
from custom_components.vtherm_zone_boiler_demand.core.zone import Block
from custom_components.vtherm_zone_boiler_demand.entity import (
    FAILED_REASON,
    NOT_CHOSEN,
    NOT_READABLE_REASON,
    SKIPPED_BLOCKS,
    UNREADABLE_BLOCKS,
    ZbdEntity,
    ZoneRequest,
    delta,
    heat_call_attributes,
    iso,
    limit_up,
    percent,
    zone_request_state,
)
from custom_components.vtherm_zone_boiler_demand.entity import (
    zone_attributes as entity_zone_attributes,
)
from custom_components.vtherm_zone_boiler_demand.heat import HEAT_KEY
from custom_components.vtherm_zone_boiler_demand.runtime import (
    STORE_KEY,
    ControlState,
    Settings,
    Snapshot,
    ZbdRuntime,
    ZoneView,
)
from custom_components.vtherm_zone_boiler_demand.vt_boundary import DeciderStatus, VtAsk
from custom_components.vtherm_zone_boiler_demand.zones import MANAGER_NAME, ZoneLinkFactory
from tests.vt_fakes import (
    ABSENT,
    THRESHOLD_ENTITIES,
    VT_DOMAIN,
    DeciderApi,
    FakeApi,
    FakeRuntime,
    FakeValve,
    OtherDecider,
    add_threshold,
    add_vt_entry,
    central_infos,
    climate_entity,
    decider_api,
    reset_vtherm_api_class,
    set_state,
    store_api,
)

TRANSLATIONS = (
    Path(__file__).resolve().parents[1]
    / "custom_components/vtherm_zone_boiler_demand/translations/en.json"
)
TEXTS = json.loads(TRANSLATIONS.read_text(encoding="utf-8")).get("entity", {})
"""The entity names; empty while the file lacks them, so the tests that need them fail alone."""
SETTLED_S = 150
"""Long enough for the first judged evaluation, VT's question that follows and the one after."""
STALE_AFTER_S = 2 * 3600
"""Older than the safety delay the fake zones carry (60 minutes): a silent temperature."""
TITLE = "Zone Boiler Demand"
"""The entry's title, hence the device's name."""
NO_ASK = {"on_percent": 0.0, "active": False, "current_temperature": 21.0}
POWER_W = 1000.0
"""Every zone's "Device power" in VT, unless a test says another."""
THRESHOLD_W = 150
"""VT's own power threshold, unless a test says another."""

HEAT_CALL_KEYS = {
    "answer",
    "reason",
    "control",
    "vt_thresholds",
    "vt_boiler",
    "asked_w",
    "end_w",
    "temperature_unit",
    "vt_power_threshold",
    "zones_calling",
    "zones_in_call",
    "zones_not_open",
    "zones_joining",
    "zones_unreadable",
    "zones_counted",
}
ZONE_KEYS = {
    "way",
    "role",
    "blocked",
    "problem",
    "may_call",
    "member",
    "holds",
    "open",
    "demand",
    "shortfall",
    "temperature_unit",
    "asked_w",
    "power_w",
    "own_limit",
    "own_limit_w",
    "to_end",
    "end_w",
    "asking_share",
    "rogue",
    "never",
}
CELSIUS = "°C"
FAHRENHEIT = "°F"


def zone_attributes(
    view: ZoneView, share: ZoneShare | None, settings: Settings, unit: str = CELSIUS
) -> dict[str, Any]:
    """The zone sensor's attributes, in Home Assistant's unit (Celsius unless a test says)."""
    return entity_zone_attributes(view, share, settings, unit)


@pytest.fixture(autouse=True)
def _fresh_vt_api_class() -> Any:
    reset_vtherm_api_class()
    yield
    reset_vtherm_api_class()


# --- the house the tests stand up -----------------------------------------------------------------


class Site:
    """VT's side as fakes (an API with VT's central boiler, zones) and the plugin's entry, set up
    through Home Assistant."""

    def __init__(self, hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
        self.hass = hass
        self.freezer = freezer
        self.api: Any = None
        self.fakes: dict[str, FakeRuntime] = {}
        self.silent: set[str] = set()
        """Zones whose temperature reports no more: VT's clock for them stands still."""
        self.vt_entries: dict[str, MockConfigEntry] = {}
        self.entry: MockConfigEntry | None = None
        self.way: Way | None = Way.TEMPERATURE
        """The way of calling chosen for every zone the options say nothing of; None: nobody has
        chosen one."""

    # VT's side

    def vt(self, cls: type[DeciderApi] = DeciderApi) -> Any:
        """VT is loaded and has stored its API: one with a central boiler that asks the decider."""
        self.api = decider_api(self.hass, cls)
        self.vt_power(str(THRESHOLD_W))
        return self.api

    def vt_power(self, state: str, unit: str = "W") -> None:
        """VT's own power threshold of its central boiler."""
        add_threshold(self.hass, "power", None)
        set_state(self.hass, THRESHOLD_ENTITIES["power"], state, unit_of_measurement=unit)

    def vt_without_decider(self) -> FakeApi:
        """VT as a release without the extension point: its API has no decider methods."""
        self.api = FakeApi()
        store_api(self.hass, self.api)
        return self.api

    @property
    def boiler(self) -> Any:
        assert isinstance(self.api, DeciderApi)
        return self.api.boiler

    def add_zone(
        self,
        uid: str,
        *,
        counted: bool = True,
        title: str | None = None,
        ready: bool = True,
        on_percent: float = 1.0,
        active: bool = True,
        commands: bool | None = True,
        power: float = POWER_W,
        **values: Any,
    ) -> FakeRuntime:
        name = f"Zone {uid}" if title is None else title
        data = {"device_power": power, "power_unit": "W"}
        entry = add_vt_entry(self.hass, uid, counted=counted, title=name or "x", data=data)
        if name == "":
            self.hass.config_entries.async_update_entry(entry, title="")
        self.vt_entries[uid] = entry
        if commands is True:
            wanted: dict[str, Any] = {}
        elif commands is False:  # VT's central boiler has no command: the keys are there, empty
            wanted = {"activate": "", "deactivate": ""}
        else:  # the keys are not in VT's settings at all
            wanted = {"activate": ABSENT, "deactivate": ABSENT}
        infos = central_infos(delay=0, safety_delay_min=60, **wanted)
        values.setdefault("current_temperature", 19.5 if ready else None)
        if "last_temperature_measure" in values:
            self.silent.add(uid)  # the test set it: the clock does not mend it
        values.setdefault("last_temperature_measure", dt_util.utcnow())
        fake = FakeRuntime(
            self.hass,
            unique_id=uid,
            entity_id=climate_entity(uid),
            entry_infos=infos,
            on_percent=on_percent,
            is_device_active=active,
            **values,
        )
        self.fakes[uid] = fake
        set_state(self.hass, climate_entity(uid), "heat")
        return fake

    def link(self, uid: str) -> Any:
        """VT builds the thermostat's feature manager through the factory the plugin registered."""
        if isinstance(self.api, FakeApi):
            factory = self.api.registered[-1] if self.api.registered else ZoneLinkFactory(self.hass)
            return factory.create(self.fakes[uid])
        # Before the plugin's setup nothing is registered: a factory made the same way serves.
        factory = self.api.get_feature_manager(MANAGER_NAME) or ZoneLinkFactory(self.hass)
        return factory.create(self.fakes[uid])

    def set_counted(self, uid: str, counted: bool) -> None:
        entry = self.vt_entries[uid]
        data = {**entry.data, "used_by_controls_central_boiler": counted}
        self.hass.config_entries.async_update_entry(entry, data=data)

    def go_silent(self, uid: str, *, stale: bool = True) -> None:
        """The zone's temperature reports no more (and, with ``stale``, is long out of date)."""
        self.silent.add(uid)
        if stale:
            self.fakes[uid].last_temperature_measure = dt_util.utcnow() - timedelta(
                seconds=STALE_AFTER_S
            )

    def break_read(self, uid: str) -> None:
        """The zone's temperature clock cannot be read at all (VT's runtime raises)."""
        self.silent.add(uid)
        self.fakes[uid].last_temperature_measure = RuntimeError("cannot be read")

    def fix_read(self, uid: str) -> None:
        self.silent.discard(uid)
        self.fakes[uid].last_temperature_measure = dt_util.utcnow()

    def thresholds(self, heat: bool) -> None:
        """VT's thresholds change: VT decides (and asks the plugin)."""
        self.boiler.set_thresholds(heat)

    # the plugin's side

    async def setup(self, options: Any = None, *, settings: Settings | None = None) -> Any:
        """Set the entry up; ``settings`` replaces what the options would give (for the pick, or
        wrong parameters, the options cannot carry yet)."""
        entry = MockConfigEntry(domain=DOMAIN, data={}, options=self.options(options), title=TITLE)
        entry.add_to_hass(self.hass)
        self.entry = entry
        if settings is None:
            assert await self.hass.config_entries.async_setup(entry.entry_id)
        else:
            ways = {uid: ZoneSettings(way=self.way) for uid in self.fakes}
            settings = replace(settings, zones={**ways, **settings.zones})
            patched = patch.object(
                options_module, "settings_from_options", return_value=(settings, ())
            )
            with patched:
                assert await self.hass.config_entries.async_setup(entry.entry_id)
        await self.hass.async_block_till_done()
        assert entry.state is ConfigEntryState.LOADED
        return entry

    def options(self, options: Any = None) -> dict[str, Any]:
        """The stored options, with ``way`` chosen for every zone they say nothing of."""
        given = dict(options or {})
        zones = given.get("zones", {})
        if self.way is not None and self.fakes and isinstance(zones, dict):
            given["zones"] = {**{uid: {"way": self.way.value} for uid in self.fakes}, **zones}
        return given

    @property
    def runtime(self) -> ZbdRuntime:
        assert self.entry is not None
        runtime = self.entry.runtime_data
        assert isinstance(runtime, ZbdRuntime)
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
        return self.snap.decision.zones[uid]

    # time

    def refresh_sensors(self) -> None:
        """Every temperature that is not silent reports again: VT's clock for it moves."""
        for uid, fake in self.fakes.items():
            if uid not in self.silent:
                fake.last_temperature_measure = dt_util.utcnow()

    async def advance(self, seconds: float, step: float = 30.0) -> None:
        """Move the clock on, ``step`` seconds at a time: the sensors report, the timer fires, the
        decisions VT queued run."""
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

    def heat_unavailable(self) -> State:
        return self.state("binary_sensor", "heat_unavailable")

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


async def asking_site(site: Site, thresholds: bool = False, **setup: Any) -> Site:
    """One zone that asks fully and is open, and VT that asks the plugin, its thresholds saying
    ``thresholds``; VT has followed."""
    site.vt()
    site.boiler.threshold_decision = thresholds
    site.add_zone("z1", on_percent=1.0)
    await site.setup(**setup)
    site.link("z1")
    await site.advance(SETTLED_S)
    assert site.snap.decision.outcome is Outcome.HEAT
    assert site.runtime.answer is Outcome.HEAT
    return site


async def idle_site(site: Site, thresholds: bool = False, **setup: Any) -> Site:
    """One zone that asks nothing, and VT that asks the plugin, its thresholds saying
    ``thresholds``."""
    site.vt()
    site.boiler.threshold_decision = thresholds
    site.add_zone("z1", **NO_ASK)
    await site.setup(**setup)
    site.link("z1")
    await site.advance(SETTLED_S)
    assert site.snap.decision.outcome is Outcome.IDLE
    assert site.runtime.answer is Outcome.IDLE
    return site


async def mixed_site(site: Site) -> Site:
    """z1 asks and is open; z2 asks and is closed; z3 reads, then its temperature goes silent."""
    site.vt()
    site.add_zone("z1", on_percent=1.0)
    site.add_zone("z2", on_percent=1.0, active=False)
    site.add_zone("z3", **NO_ASK)
    await site.setup()
    for uid in ("z1", "z2", "z3"):
        site.link(uid)
    await site.advance(SETTLED_S)
    site.go_silent("z3")
    await site.advance(60)
    assert site.view("z1").problem is None
    assert site.share("z1").role is Role.CALLS
    assert site.share("z2").role is Role.CLOSED
    assert site.view("z3").problem is Problem.STALE
    assert site.share("z3").role is Role.UNSURE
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
    site.add_zone("z1")
    site.add_zone("z2", title="Zone B")
    site.add_zone("z3", counted=False)  # a VT thermostat the central boiler does not count
    entry = await site.setup()
    entries = {(e.domain, e.unique_id) for e in site.plugin_entries()}
    expected = {
        ("binary_sensor", f"{entry.entry_id}_heat_call"),
        ("binary_sensor", f"{entry.entry_id}_heat_unavailable"),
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
    assert device.manufacturer == "Zone Boiler Demand for Versatile Thermostat"
    for other in dr.async_get(site.hass).devices:  # nothing of VT's devices is touched
        assert VT_DOMAIN not in {identifier[0] for identifier in other.identifiers}
    assert all(e.device_id == device.id for e in site.plugin_entries())


async def test_the_categories_and_the_names_are_the_plans(site: Site) -> None:
    site.vt()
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
    unavailable = registry.async_get(site.entity_id("binary_sensor", "heat_unavailable"))
    assert unavailable is not None
    assert unavailable.entity_category is None
    assert unavailable.device_class is None
    assert unavailable.original_device_class is None
    assert unavailable.disabled_by is None
    assert unavailable.hidden_by is None
    zone = registry.async_get(site.entity_id("sensor", "zone_request", "z1"))
    assert zone is not None
    assert zone.entity_category is EntityCategory.DIAGNOSTIC
    names = {
        "binary_sensor": {
            "heat_call": TEXTS["binary_sensor"]["heat_call"]["name"],
            "heat_unavailable": TEXTS["binary_sensor"]["heat_unavailable"]["name"],
        },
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
    site = await asking_site(site)
    climate = site.view("z1").entity_id
    assert climate is not None
    forbidden = [climate, "climate.", "switch.", "sensor.", "binary_sensor.", "number.", "script."]
    states = (
        site.heat(),
        site.heat_unavailable(),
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
    runtime = ZbdRuntime(hass, entry)
    entity = ZbdEntity(runtime, entry, "heat_call")
    assert entity.unique_id == f"{entry.entry_id}_heat_call"
    assert entity.translation_key == "heat_call"
    assert entity.has_entity_name is True
    assert entity.should_poll is False
    info = entity.device_info
    assert info is not None
    assert info.identifiers == {(DOMAIN, entry.entry_id)}
    assert info.entry_type is DeviceEntryType.SERVICE
    assert info.name == TITLE
    assert info.manufacturer == "Zone Boiler Demand for Versatile Thermostat"
    other = ZbdEntity(runtime, entry, "zone_request", unique_suffix="abc")
    assert other.unique_id == f"{entry.entry_id}_zone_request_abc"
    assert other.translation_key == "zone_request"


async def test_an_entity_is_unavailable_before_the_first_evaluation_and_after_the_stop(
    site: Site,
) -> None:
    entry = MockConfigEntry(domain=DOMAIN, data={}, title=TITLE)
    entry.add_to_hass(site.hass)
    runtime = ZbdRuntime(site.hass, entry)
    entity = ZbdEntity(runtime, entry, "heat_call")
    assert runtime.snapshot is None
    assert entity.available is False
    await runtime.async_start()
    assert runtime.snapshot is not None
    assert entity.available is True
    await runtime.async_stop()
    assert entity.available is False  # stopped: whatever the last snapshot said


# --- the heat call --------------------------------------------------------------------------------


async def test_a_zone_at_its_limit_is_on_and_named_with_its_way_and_shortfall(site: Site) -> None:
    site = await asking_site(site)
    state = site.heat()
    assert state.state == "on"
    attrs = state.attributes
    assert HEAT_CALL_KEYS <= set(attrs)
    assert attrs["answer"] == Outcome.HEAT.value
    assert attrs["reason"] == HouseReason.ALONE.value
    assert attrs["control"] == ControlState.ACTIVE.value == "active"
    assert attrs["vt_thresholds"] == "off"  # what VT's own rule said at its last question
    for gone in ("mode", "vt_boiler_source", "requests", "power_criterion", "fill"):
        assert gone not in attrs
    assert attrs["asked_w"] is None  # no zone of the home calls by power
    assert "points" not in attrs
    assert attrs["temperature_unit"] == CELSIUS
    assert attrs["vt_power_threshold"] == THRESHOLD_W
    assert attrs["zones_counted"] == 1
    assert attrs["zones_calling"] == [{"zone": "Zone z1", "way": "temperature", "shortfall": 1.5}]
    assert attrs["zones_in_call"] == ["Zone z1"]
    assert attrs["zones_joining"] == []
    assert attrs["zones_not_open"] == []
    assert attrs["zones_unreadable"] == []


async def test_nothing_asking_is_off_with_the_reason(site: Site) -> None:
    site = await idle_site(site)
    state = site.heat()
    assert state.state == "off"
    assert state.attributes["answer"] == Outcome.IDLE.value
    assert state.attributes["reason"] == HouseReason.NOTHING.value
    assert state.attributes["zones_calling"] == []
    assert state.attributes["zones_in_call"] == []
    assert state.attributes["asked_w"] is None


async def test_a_zone_asking_too_weakly_is_off_with_the_reason_below_limit(site: Site) -> None:
    site.way = Way.PERCENT
    site.vt()
    site.add_zone("z1", on_percent=0.1)  # 100 W, two thirds of VT's threshold of 150 W
    await site.setup()
    site.link("z1")
    await site.advance(SETTLED_S)
    state = site.heat()
    assert state.state == "off"
    assert state.attributes["reason"] == HouseReason.BELOW_LIMIT.value == "below_limit"
    assert state.attributes["asked_w"] == 100
    assert state.attributes["zones_calling"] == [
        {"zone": "Zone z1", "way": "percent", "asked_w": 100}
    ]
    assert site.share("z1").role is Role.ADDS
    assert site.runtime.answer is Outcome.IDLE


@pytest.mark.parametrize(
    ("demand", "power", "threshold", "unit", "asked_w", "answer"),
    [
        (1.0, 1000.0, "1000", "W", 1000, Outcome.HEAT),  # exactly
        (0.999, 1000.0, "1000", "W", 999, Outcome.IDLE),  # one watt under
        (0.5, 1000.0, "1", "kW", 500, Outcome.IDLE),
        (0.5, 1000.0, "0.5", "kW", 500, Outcome.HEAT),
        (1.0, 4000.0, "500", "W", 4000, Outcome.HEAT),  # nothing cut at the threshold
    ],
)
async def test_by_power_the_watts_asked_for_are_shown_beside_vts_threshold(
    site: Site,
    demand: float,
    power: float,
    threshold: str,
    unit: str,
    asked_w: int,
    answer: Outcome,
) -> None:
    site.way = Way.PERCENT
    site.vt()
    site.vt_power(threshold, unit)
    site.add_zone("z1", on_percent=demand, power=power)
    await site.setup()
    site.link("z1")
    await site.advance(SETTLED_S)
    attrs = site.heat().attributes
    assert attrs["asked_w"] == asked_w
    assert type(attrs["asked_w"]) is int
    zone = site.zone_request("z1").attributes
    assert (zone["asked_w"], zone["power_w"]) == (asked_w, power)
    assert (zone["own_limit"], zone["to_end"]) == (None, None)  # those are by temperature
    assert attrs["vt_power_threshold"] == float(threshold) * (1000 if unit == "kW" else 1)
    assert site.runtime.answer is answer
    assert site.heat().state == ("on" if answer is Outcome.HEAT else "off")


@pytest.mark.parametrize(
    ("state", "unit"), [("0", "W"), ("unavailable", "W"), ("nan", "W"), ("1500", "MW")]
)
async def test_without_a_power_threshold_the_watts_are_shown_and_start_nothing(
    site: Site, state: str, unit: str
) -> None:
    site.way = Way.PERCENT
    site.vt()
    site.vt_power(state, unit)
    site.add_zone("z1", on_percent=1.0)
    await site.setup()
    site.link("z1")
    await site.advance(SETTLED_S)
    heat = site.heat()
    assert heat.state == "off"  # it asks for everything, but has no watts of its own to call from
    assert heat.attributes["vt_power_threshold"] is None
    assert heat.attributes["asked_w"] == 1000
    zone = site.zone_request("z1")
    assert zone.state == "asks"
    assert (zone.attributes["asked_w"], zone.attributes["own_limit_w"]) == (1000, None)
    assert site.runtime.answer is Outcome.IDLE


@pytest.mark.parametrize("power", [1.0, 15.0, 2e7, -5.0])
async def test_a_zone_by_power_without_a_usable_power_shows_no_watts_of_its_own(
    site: Site, power: float
) -> None:
    """Negative: nothing is made up of VT's default or of a figure out of range."""
    site.way = Way.PERCENT
    site.vt()
    site.add_zone("z1", on_percent=1.0, power=power)
    await site.setup()
    site.link("z1")
    await site.advance(SETTLED_S)
    zone = site.zone_request("z1").attributes
    assert zone["role"] == Role.NO_POWER.value
    for key in ("asked_w", "power_w", "own_limit_w", "end_w"):
        assert zone[key] is None, key
    assert site.heat().attributes["asked_w"] is None  # nothing is known: no sum, not nought
    assert site.runtime.answer is Outcome.IDLE


OFF = {"vtherm_hvac_mode": "off", "requested_hvac_mode": "off"}


@pytest.mark.parametrize(
    ("zone", "asked_w"),
    [
        ({"on_percent": 0.0, "active": False}, 0),
        ({"on_percent": 0.0, "active": False, **OFF}, 0),
        ({"power": 1.0}, None),  # asking, with VT's default for no power
        ({"has_prop": False}, None),
        ({"ready": False}, None),
    ],
    ids=["asks-nothing", "off", "no-power", "no-percentage", "not-ready"],
)
async def test_nought_watts_is_told_only_where_it_is_known(
    site: Site, zone: dict[str, Any], asked_w: int | None
) -> None:
    """The home's sum is nought for zones known to ask for nothing, and nothing at all where
    nothing is known of any zone by power."""
    site.way = Way.PERCENT
    site.vt()
    site.add_zone("z1", **zone)
    await site.setup()
    site.link("z1")
    await site.advance(SETTLED_S)
    assert site.heat().attributes["asked_w"] == asked_w
    assert site.runtime.answer is not Outcome.HEAT


async def test_a_power_threshold_that_cannot_be_read_now_stands_as_last_read(site: Site) -> None:
    site.way = Way.PERCENT
    site = await asking_site(site)
    shown = site.heat().attributes["asked_w"]
    site.vt_power("unavailable")
    await site.advance(300)
    attrs = site.heat().attributes
    assert (attrs["vt_power_threshold"], attrs["asked_w"]) == (THRESHOLD_W, shown)
    assert site.heat().state == "on"
    site.vt_power("0")  # read, and off: that is no threshold any more
    await site.advance(60)
    assert site.heat().attributes["vt_power_threshold"] is None


async def test_a_zone_asking_nothing_beside_a_weak_one_does_not_change_the_reason(
    site: Site,
) -> None:
    site.way = Way.PERCENT
    site.vt()
    site.add_zone("z1", on_percent=0.1)
    site.add_zone("z2", **NO_ASK)
    await site.setup()
    site.link("z1")
    site.link("z2")
    await site.advance(SETTLED_S)
    assert site.heat().attributes["reason"] == HouseReason.BELOW_LIMIT.value


async def test_an_asking_zone_is_heat_once_vt_has_taken_no_heat_no_start_up_wait(
    site: Site,
) -> None:
    """An open valve counts at its first reading; the first answer is "no heat", so that VT counts
    its delay from the beginning, and the heat follows one evaluation later."""
    site.vt()
    site.add_zone("z1", on_percent=1.0)
    site.link("z1")
    await site.setup()
    await site.advance(60)
    state = site.heat()
    assert state.state == "on"
    assert state.attributes["answer"] == Outcome.HEAT.value
    assert state.attributes["reason"] == HouseReason.ALONE.value
    assert site.zone_request("z1").state == "asks"
    assert site.boiler.asks[0].answer is False


def test_there_is_no_observing_mode_left_in_what_the_entities_show() -> None:
    """The plugin decides: no mode is shown, and no docstring of what is shown says it only
    watches."""
    assert not hasattr(entity_module, "MODE_OBSERVE")
    for module in (entity_module, binary_sensor_module, sensor_module):
        text = (module.__doc__ or "").lower()
        assert text
        assert "observing mode" not in text
        assert "sends nothing" not in text
        assert "only observes" not in text


def test_the_reasons_of_the_start_up_and_the_settle_are_gone() -> None:
    names = {reason.value for reason in HouseReason}
    assert names.isdisjoint({"starting", "resuming", "vt_stopped", "vt_unknown"})


async def test_without_vt_the_heat_call_is_unknown_blind_and_nothing_is_asked(
    site: Site,
) -> None:
    await site.setup()
    state = site.heat()
    assert state.state == "unknown"
    attrs = state.attributes
    assert attrs["answer"] == Outcome.DEFER.value
    assert attrs["reason"] == NOT_READABLE_REASON == "vt_not_readable"
    assert attrs["control"] == ControlState.WAITING.value == "waiting"
    assert attrs["vt_thresholds"] is None
    assert attrs["vt_boiler"] is None
    assert attrs["zones_counted"] == 0
    assert attrs["zones_calling"] == []
    assert site.runtime.blind is True


async def test_a_vt_that_cannot_ask_a_plugin_still_shows_the_answer_and_says_unsupported(
    site: Site,
) -> None:
    """VT 13.0.2: the extension point is not there. The entities work, the control says so, and
    nothing is known of what VT's rule says."""
    site.vt_without_decider()
    site.add_zone("z1", on_percent=1.0)
    await site.setup()
    site.link("z1")
    await site.advance(SETTLED_S)
    state = site.heat()
    assert state.state == "on"  # what the plugin would answer
    attrs = state.attributes
    assert attrs["control"] == ControlState.UNSUPPORTED.value == "unsupported"
    assert attrs["vt_thresholds"] is None
    assert attrs["vt_boiler"] is None
    assert site.runtime.control.status is DeciderStatus.UNSUPPORTED
    assert site.agreement().state == Agreement.NOT_COMPARED.value


async def test_another_decider_makes_the_control_taken_and_the_answer_is_still_shown(
    site: Site,
) -> None:
    api = site.vt()
    other = OtherDecider(answer=False)
    api.register_central_boiler_decider(other)
    site.add_zone("z1", on_percent=1.0)
    await site.setup()
    site.link("z1")
    await site.advance(SETTLED_S)
    attrs = site.heat().attributes
    assert attrs["control"] == ControlState.TAKEN.value == "taken"
    assert site.heat().state == "on"
    assert site.runtime.control.status is DeciderStatus.TAKEN
    assert api.get_central_boiler_decider() is other
    json_bytes(dict(attrs))
    assert "OtherDecider" not in json.dumps(dict(attrs))  # the other's name is not in an attribute


async def test_both_boiler_commands_missing_make_the_control_not_configured(site: Site) -> None:
    site.vt()
    site.boiler.has_activate = False
    site.boiler.has_deactivate = False
    site.add_zone("z1", on_percent=1.0, commands=False)
    await site.setup()
    site.link("z1")
    await site.advance(SETTLED_S)
    attrs = site.heat().attributes
    assert attrs["control"] == ControlState.NOT_CONFIGURED.value == "not_configured"
    assert attrs["reason"] == HouseReason.NOT_OPEN.value  # the zones are judged all the same
    assert site.heat().state == "off"  # but no "heat" before VT can be told "no heat"
    assert site.boiler.commands == []  # and VT could send nothing


async def test_a_vt_that_takes_requests_but_never_asks_is_waiting(site: Site) -> None:
    site.vt()
    site.boiler.starting = True  # VT accepts requests and does not ask
    site.add_zone("z1", on_percent=1.0)
    await site.setup()
    site.link("z1")
    await site.advance(SETTLED_S)
    attrs = site.heat().attributes
    assert attrs["control"] == ControlState.WAITING.value == "waiting"
    assert attrs["vt_thresholds"] is None
    assert attrs["vt_boiler"] is None
    assert site.runtime.control.asked is None
    site.boiler.finish_starting()  # VT asks at last
    await site.advance(30)
    assert site.heat().attributes["control"] == ControlState.ACTIVE.value


async def test_the_heat_calls_control_is_the_one_place_that_names_the_state(site: Site) -> None:
    site = await asking_site(site)
    control = site.runtime.control
    assert site.heat().attributes["control"] == control.state.value
    assert control.state is ControlState.ACTIVE


async def test_the_thresholds_and_the_boiler_are_what_vt_said_at_its_last_question(
    site: Site,
) -> None:
    site = await asking_site(site, thresholds=False)
    assert site.boiler.burning  # VT followed the answer: it started the boiler
    site.boiler.decide()  # VT asks again: its rule says no heat, its boiler is on
    site.runtime.async_evaluate()
    await site.hass.async_block_till_done()
    attrs = site.heat().attributes
    assert (attrs["vt_thresholds"], attrs["vt_boiler"]) == ("off", "on")
    site.thresholds(True)  # VT's rule changes and VT asks again
    site.runtime.async_evaluate()
    await site.hass.async_block_till_done()
    attrs = site.heat().attributes
    assert (attrs["vt_thresholds"], attrs["vt_boiler"]) == ("on", "on")
    site.boiler.is_on = False  # VT's boiler is off at its next question
    site.boiler.decide()
    assert site.boiler.asks[-1].is_on is False
    site.runtime.async_evaluate()
    await site.hass.async_block_till_done()
    attrs = site.heat().attributes
    assert (attrs["vt_thresholds"], attrs["vt_boiler"]) == ("on", "off")
    json_bytes(dict(attrs))


@pytest.mark.parametrize(
    ("thresholds", "boiler_on", "expected"),
    [
        (True, True, ("on", "on")),
        (False, False, ("off", "off")),
        (True, False, ("on", "off")),
        (False, True, ("off", "on")),
        (None, None, (None, None)),
    ],
)
async def test_vts_last_question_is_shown_as_on_off_or_nothing(
    site: Site, thresholds: bool | None, boiler_on: bool | None, expected: tuple[str | None, ...]
) -> None:
    """Pure: ``vt_thresholds`` and ``vt_boiler`` are "on", "off" or None, whatever the types the
    question carried."""
    site = await mixed_site(site)
    asked = VtAsk(thresholds=thresholds, boiler_on=boiler_on, answer=True, at=10.0)
    control = replace(site.runtime.control, asked=asked)
    attrs = heat_call_attributes(site.snap, Outcome.HEAT, False, control, False)
    assert (attrs["vt_thresholds"], attrs["vt_boiler"]) == expected
    json_bytes(attrs)


class _Hostile:
    """A question whose fields cannot be read."""

    @property
    def threshold_decision(self) -> bool:
        raise RuntimeError("no thresholds")

    @property
    def is_on(self) -> bool:
        raise RuntimeError("no boiler")


@pytest.mark.parametrize(
    "request_",
    [
        SimpleNamespace(threshold_decision="on", is_on="off"),
        SimpleNamespace(threshold_decision=1, is_on=0),
        SimpleNamespace(threshold_decision=math.nan, is_on=[True]),
        SimpleNamespace(),
        _Hostile(),
        None,
    ],
    ids=["text", "numbers", "nan_and_list", "empty", "unreadable", "none"],
)
async def test_a_question_of_the_wrong_type_shows_nothing_of_it_and_crashes_nothing(
    site: Site, request_: object
) -> None:
    """Wrong or mixed up: what VT passes that is not a bool is not shown as "on" or "off"; the heat
    call still shows the plugin's answer and the control stays "active" (VT did ask)."""
    site = await asking_site(site)
    decider = site.api.get_central_boiler_decider()
    assert decider is not None
    assert decider.decide_central_boiler(request_) is True  # the answer VT gets is the same
    site.runtime.async_evaluate()
    await site.hass.async_block_till_done()
    state = site.heat()
    assert state.state == "on"
    assert state.attributes["vt_thresholds"] is None
    assert state.attributes["vt_boiler"] is None
    assert state.attributes["control"] == ControlState.ACTIVE.value
    json_bytes(dict(state.attributes))


async def test_without_a_control_the_control_and_the_vts_question_are_nothing(
    site: Site,
) -> None:
    site = await mixed_site(site)
    attrs = heat_call_attributes(site.snap, Outcome.HEAT, False)
    assert attrs["control"] is None
    assert attrs["vt_thresholds"] is None
    assert attrs["vt_boiler"] is None
    # VT has not asked: the control is "waiting" and there is nothing of VT's question
    never_asked = replace(site.runtime.control, asked=None)
    attrs = heat_call_attributes(site.snap, Outcome.HEAT, False, never_asked)
    assert attrs["control"] == ControlState.WAITING.value
    assert attrs["vt_thresholds"] is None
    assert attrs["vt_boiler"] is None


async def test_an_evaluation_that_raises_keeps_the_answer_for_a_while_with_the_reason(
    site: Site,
) -> None:
    """E3-25 and the control plan: the state is what VT gets. While the last answer stands (under
    120 s) it is shown, though the evaluation failed; the reason says the plugin cannot judge now,
    the zones are not shown as present ones, and what VT said stays."""
    site = await mixed_site(site)
    assert site.heat().attributes["zones_calling"] != []
    before = site.heat().attributes
    with evaluation_fails():
        site.runtime.async_evaluate()
        await site.hass.async_block_till_done()
        assert site.runtime.failed is True
        assert site.runtime.answer is Outcome.HEAT
        state = site.heat()
        assert state.state == "on"  # what VT gets, not what the last evaluation could judge
        attrs = state.attributes
        assert attrs["answer"] == Outcome.HEAT.value
        assert attrs["reason"] == FAILED_REASON == "evaluation_failed"
        assert attrs["zones_calling"] == []
        assert attrs["zones_not_open"] == []
        assert attrs["zones_unreadable"] == []
        assert attrs["zones_counted"] == 3
        for key in ("control", "vt_thresholds", "vt_boiler"):
            assert attrs[key] == before[key], key  # of VT's last question, not of the snapshot
        assert site.agreement().state == Agreement.NOT_COMPARED.value
    await site.advance(30)  # it recovers at the next good evaluation
    assert site.runtime.failed is False
    assert site.heat().state == "on"
    assert site.heat().attributes["zones_calling"] != []
    assert site.heat().attributes["reason"] == HouseReason.ALONE.value


async def test_failing_for_too_long_makes_the_heat_call_unknown_not_off(site: Site) -> None:
    """Missing: after 120 s without a judged evaluation the plugin gives VT no answer, so the heat
    call is unknown (never "off", which would be an answer); VT's thresholds decide."""
    site = await asking_site(site)
    with evaluation_fails():
        await site.advance(90)
        assert site.runtime.failed is True
        assert site.heat().state == "on"  # the answer is 90 s old: it stands
        await site.advance(60)  # 150 s
        assert site.runtime.command is None
        state = site.heat()
        assert state.state == "unknown"
        assert state.attributes["answer"] == Outcome.DEFER.value
        assert state.attributes["reason"] == FAILED_REASON
        assert site.boiler.threshold_decision is False
    await site.advance(30)
    # judged again, but not trusted for the recovery time: still no answer
    assert site.runtime.failed is False
    assert site.heat().state == "unknown"
    assert site.heat().attributes["reason"] == HouseReason.ALONE.value


async def test_a_plugin_that_cannot_read_vts_zones_shows_the_standing_answer_then_unknown(
    site: Site,
) -> None:
    """Blind: VT's zones cannot be read. The last answer stands for 120 s (the state shows it, the
    reason says why the plugin does not judge), then there is none and the state is unknown."""
    site = await asking_site(site)
    site.break_read("z1")
    await site.advance(60)
    assert site.runtime.blind is True
    state = site.heat()
    assert state.state == "on"
    assert state.attributes["answer"] == Outcome.HEAT.value
    assert state.attributes["reason"] == NOT_READABLE_REASON == "vt_not_readable"
    assert state.attributes["control"] == ControlState.ACTIVE.value
    await site.advance(90)  # 150 s without a judged evaluation
    state = site.heat()
    assert state.state == "unknown"
    assert state.attributes["answer"] == Outcome.DEFER.value
    assert state.attributes["reason"] == NOT_READABLE_REASON
    assert site.runtime.command is None


async def test_the_recovering_plugin_is_unknown_with_the_decisions_reason_then_on(
    site: Site,
) -> None:
    """Recovering: judged again, but the answer comes only after RECOVER_S of judged evaluations.
    The state is unknown while the decision already says heat (the two differ); the reason is the
    decision's, no longer "vt_not_readable". (VT's delay is 0, so the decision says heat at once,
    as it would for a zone VT keeps open.)"""
    site = await asking_site(site)
    site.break_read("z1")
    await site.advance(150)
    assert site.heat().state == "unknown"
    site.fix_read("z1")
    await site.advance(30)
    assert site.runtime.blind is False
    assert site.snap.decision.outcome is Outcome.HEAT  # the decision says heat ...
    state = site.heat()
    assert state.state == "unknown"  # ... but VT gets no answer yet
    assert state.attributes["answer"] == Outcome.DEFER.value
    assert state.attributes["reason"] == HouseReason.ALONE.value
    await site.advance(120)  # 150 s of judged evaluations: not yet
    assert site.heat().state == "unknown"
    await site.advance(90)  # more than 180 s
    assert site.heat().state == "on"
    assert site.heat().attributes["answer"] == Outcome.HEAT.value


@pytest.mark.parametrize("clock", [ABSENT, RuntimeError("no clock")], ids=["absent", "raising"])
async def test_zones_whose_temperature_clock_cannot_be_read_leave_the_plugin_blind(
    site: Site, clock: object
) -> None:
    """Missing: VT's runtime has no ``last_temperature_measure`` (an older VT) or it raises: every
    zone is a read error, the plugin sees nothing and gives no heat call, whatever the demand."""
    site.vt()
    site.add_zone("z1", on_percent=1.0, last_temperature_measure=clock)
    site.link("z1")
    await site.setup()
    await site.advance(SETTLED_S)
    assert site.runtime.blind is True
    state = site.heat()
    assert state.state == "unknown"  # never "on" on data nobody could read
    assert state.attributes["reason"] == NOT_READABLE_REASON
    assert site.view("z1").problem is Problem.READ_ERROR
    assert site.zone_request("z1").state == "unknown"
    assert True not in site.boiler.commands  # no start: VT's thresholds say no heat


@pytest.mark.parametrize(
    "clock",
    [None, datetime(2026, 12, 18, 12, 0), "yesterday"],
    ids=["none", "naive", "text"],
)
async def test_a_temperature_clock_that_is_no_time_is_a_zone_without_data_not_blindness(
    site: Site, clock: object
) -> None:
    """Wrong: a clock that is None, naive or a text is "no timestamp": the zone is unreadable and
    counts for nothing, but the plugin sees VT: "no heat" is its answer (not "VT decides")."""
    site.vt()
    site.add_zone("z1", on_percent=1.0, last_temperature_measure=clock)
    site.link("z1")
    await site.setup()
    await site.advance(SETTLED_S)
    assert site.runtime.blind is False
    assert site.view("z1").problem is Problem.NO_TIMESTAMP
    state = site.heat()
    assert state.state == "off"
    assert state.attributes["answer"] == Outcome.IDLE.value
    assert state.attributes["zones_unreadable"] == ["Zone z1"]
    assert site.zone_request("z1").state == "unknown"
    assert True not in site.boiler.commands


async def test_zones_that_are_not_linked_leave_the_plugin_blind_and_the_call_unknown(
    site: Site,
) -> None:
    site.vt()
    site.add_zone("z1", on_percent=1.0)
    site.add_zone("z2", on_percent=1.0)
    await site.setup()  # VT has not made a link: nothing of the zones can be read
    await site.advance(SETTLED_S)
    assert site.runtime.blind is True
    state = site.heat()
    assert state.state == "unknown"
    assert state.attributes["reason"] == NOT_READABLE_REASON
    assert state.attributes["zones_counted"] == 2
    assert True not in site.boiler.commands
    site.link("z1")  # one of two readable: not blind any more
    await site.advance(SETTLED_S)
    assert site.runtime.blind is False
    assert site.heat().state == "on"


async def test_nothing_of_the_last_snapshot_is_shown_as_current_while_failed(site: Site) -> None:
    """E3-25: while the last evaluation failed, the watts are None, the lists empty, and every
    zone's attributes and state are None; they come back with the next good evaluation. The control
    and VT's last question are of VT, not of the snapshot: they stay."""
    site = await mixed_site(site)
    lists = (
        "zones_calling",
        "zones_in_call",
        "zones_joining",
        "zones_not_open",
        "zones_unreadable",
    )
    good = site.heat().attributes
    for key in ("control", "vt_thresholds", "vt_boiler"):
        assert good[key] is not None, key
    with evaluation_fails():
        site.runtime.async_evaluate()
        await site.hass.async_block_till_done()
        assert site.runtime.failed is True
        attrs = site.heat().attributes
        assert attrs["asked_w"] is None
        for key in ("control", "vt_thresholds", "vt_boiler"):
            assert attrs[key] == good[key], key
        for key in lists:
            assert attrs[key] == [], key
        for uid in site.fakes:
            zone = site.zone_request(uid)
            assert zone.state == "unknown", uid
            assert ZONE_KEYS <= set(zone.attributes), uid
            assert {k: zone.attributes[k] for k in ZONE_KEYS} == dict.fromkeys(ZONE_KEYS), uid
    await site.advance(30)
    assert site.runtime.failed is False
    assert site.heat().attributes["zones_calling"] != []
    assert site.zone_request("z1").attributes["role"] is not None


@pytest.mark.parametrize("failed", [False, True])
@pytest.mark.parametrize("blind", [False, True])
async def test_the_reason_comes_in_the_plans_order(site: Site, failed: bool, blind: bool) -> None:
    """``evaluation_failed`` before ``vt_not_readable`` before the decision's."""
    site = await mixed_site(site)
    attrs = heat_call_attributes(site.snap, Outcome.DEFER, failed, site.runtime.control, blind)
    if failed:
        expected = "evaluation_failed"
    elif blind:
        expected = "vt_not_readable"
    else:
        expected = site.snap.decision.reason.value
    assert attrs["reason"] == expected


async def test_the_zone_lists_name_the_asking_the_closed_and_the_unreadable(site: Site) -> None:
    site = await mixed_site(site)
    attrs = site.heat().attributes
    assert attrs["zones_calling"] == [{"zone": "Zone z1", "way": "temperature", "shortfall": 1.5}]
    assert attrs["zones_in_call"] == ["Zone z1"]
    assert attrs["zones_not_open"] == ["Zone z2"]
    assert attrs["zones_unreadable"] == ["Zone z3"]
    assert attrs["zones_counted"] == 3


async def test_wrong_parameters_leave_the_lists_empty_and_crash_nothing(site: Site) -> None:
    """``decision.zones`` is empty on wrong parameters: the lists are empty, the watts None."""
    site.vt()
    site.add_zone("z1", on_percent=1.0)
    await site.setup(settings=Settings(house=HouseParams(limit_k=math.nan)))
    site.link("z1")
    await site.advance(SETTLED_S)
    assert site.snap.decision.reason is HouseReason.BAD_PARAMS
    assert site.snap.decision.zones == {}
    state = site.heat()
    assert state.state == "unknown"
    assert state.attributes["reason"] == HouseReason.BAD_PARAMS.value
    assert site.runtime.command is None  # the plugin cannot judge: VT's thresholds decide
    assert [ask.answer for ask in site.boiler.asks][-1] is None
    assert True not in site.boiler.commands
    assert state.attributes["asked_w"] is None
    for key in ("zones_calling", "zones_in_call", "zones_not_open", "zones_unreadable"):
        assert state.attributes[key] == [], key
    assert state.attributes["zones_counted"] == 1


async def test_the_watts_are_unknown_without_zone_data_never_zero(site: Site) -> None:
    site.way = Way.PERCENT
    site.vt()
    site.add_zone("z1", on_percent=None)
    await site.setup()
    site.link("z1")
    await site.advance(SETTLED_S)
    assert site.snap.decision.reason is HouseReason.NO_ZONE_DATA
    assert site.heat().attributes["asked_w"] is None
    assert site.heat().attributes["zones_unreadable"] == ["Zone z1"]


async def test_every_attribute_of_every_entity_is_json_serialisable(site: Site) -> None:
    site = await mixed_site(site)
    for state in (
        site.heat(),
        site.heat_unavailable(),
        site.agreement(),
        site.minutes("needless_call"),
    ):
        json_bytes(dict(state.attributes))
    for uid in ("z1", "z2", "z3"):
        json_bytes(dict(site.zone_request(uid).attributes))


# --- the pure attributes, from a real snapshot ----------------------------------------------------


async def test_the_heat_call_attributes_have_exactly_the_plans_keys(site: Site) -> None:
    site = await mixed_site(site)
    control = site.runtime.control
    for answer in Outcome:
        for failed in (False, True):
            for blind in (False, True):
                attrs = heat_call_attributes(site.snap, answer, failed, control, blind)
                assert set(attrs) == HEAT_CALL_KEYS
                assert attrs["answer"] == answer.value
                assert attrs["control"] == control.state.value
                json_bytes(attrs)
    bare = heat_call_attributes(site.snap, Outcome.HEAT, False)
    assert set(bare) == HEAT_CALL_KEYS
    assert not {"mode", "vt_boiler_source"} & set(bare)


async def test_the_reason_is_the_decisions_unless_the_check_failed(site: Site) -> None:
    site = await mixed_site(site)
    ok = heat_call_attributes(site.snap, Outcome.HEAT, False)
    assert ok["reason"] == site.snap.decision.reason.value
    bad = heat_call_attributes(site.snap, Outcome.DEFER, True)
    assert bad["reason"] == FAILED_REASON
    assert bad["zones_calling"] == bad["zones_not_open"] == bad["zones_unreadable"] == []
    assert bad["zones_joining"] == bad["zones_in_call"] == []
    assert bad["asked_w"] is None
    assert bad["zones_counted"] == len(site.snap.zones) == 3
    blind = heat_call_attributes(site.snap, Outcome.HEAT, False, blind=True)
    assert blind["asked_w"] is None
    assert blind["zones_calling"] == blind["zones_unreadable"] == []


async def test_a_zone_that_may_not_call_alone_counts_only_together_and_is_named(
    site: Site,
) -> None:
    site.vt()
    site.add_zone("z1", title="Zone A", on_percent=1.0)
    site.add_zone("z2", title="Zone B", **NO_ASK)
    await site.setup(options={"zones": {"z1": {"way": "temperature", "may_call": False}}})
    site.link("z1")
    site.link("z2")
    await site.advance(SETTLED_S)
    attrs = site.heat().attributes
    assert attrs["reason"] == HouseReason.NOT_ALONE.value == "not_alone"
    assert attrs["zones_joining"] == ["Zone A"]
    assert attrs["zones_calling"] == []
    assert attrs["zones_in_call"] == []
    assert attrs["asked_w"] is None
    assert site.share("z1").role is Role.ADDS
    assert site.zone_request("z1").attributes["may_call"] is False
    assert site.zone_request("z2").attributes["may_call"] is True
    # the request itself is not changed by the setting: it still asks
    assert site.zone_request("z1").state == "asks"
    assert heat_call_attributes(site.snap, Outcome.DEFER, True)["zones_joining"] == []
    json_bytes(attrs)


async def test_the_lists_of_the_heat_call(site: Site) -> None:
    """A part, silent, closed, unknown, held open, warm, and then a caller whose valve has shut:
    each zone in one list at most, the zones still called for apart."""
    site.vt()
    site.add_zone("part", on_percent=1.0)
    site.add_zone("silent", on_percent=1.0)
    site.add_zone("closed", on_percent=1.0, active=False)
    site.add_zone(
        "unknown", on_percent=1.0, active=False, valve_diagnostics=(FakeValve(is_active=None),)
    )
    site.add_zone("held", on_percent=0.0)
    site.add_zone("warm", on_percent=1.0, current_temperature=21.0)
    await site.setup()
    for uid in site.fakes:
        site.link(uid)
    site.go_silent("silent")
    await site.advance(SETTLED_S)
    attrs = site.heat().attributes
    named = {
        "zones_calling": [z["zone"] for z in attrs["zones_calling"]],
        "zones_joining": attrs["zones_joining"],
        "zones_not_open": attrs["zones_not_open"],
        "zones_unreadable": attrs["zones_unreadable"],
    }
    assert named == {
        "zones_calling": ["Zone part"],
        "zones_joining": [],
        "zones_not_open": ["Zone closed", "Zone unknown"],
        "zones_unreadable": ["Zone silent"],
    }
    assert attrs["zones_in_call"] == ["Zone part"]
    site.fakes["part"].is_device_active = False
    await site.advance(30)
    attrs = site.heat().attributes
    assert "Zone part" in attrs["zones_not_open"]
    assert attrs["zones_calling"] == []


@pytest.mark.parametrize(
    ("way", "other_open", "expected"),
    [
        (Way.TEMPERATURE, True, ["Zone caller", "Zone small"]),
        (Way.TEMPERATURE, False, ["Zone caller"]),
        (Way.PERCENT, True, ["Zone caller", "Zone small"]),
        (Way.PERCENT, False, []),
    ],
)
async def test_a_zone_in_the_call_that_does_not_hold_it_is_not_named_in_the_call(
    site: Site, way: Way, other_open: bool, expected: list[str]
) -> None:
    """May not call alone and "never": it holds the call only beside another zone's open valve. The
    caller is a relay: by temperature the call goes on through its pause, by power the watts of a
    shut zone hold nothing, so the call ends."""
    site.way = way
    site.vt()
    relay = {"thermostat_type": "thermostat_over_switch"}
    caller = site.add_zone("caller", on_percent=0.5, cycle_min=30)
    caller.entry_infos = {**caller.entry_infos, **relay}
    entry = site.vt_entries["caller"]
    data = {**entry.data, **relay, "cycle_min": 30}
    site.hass.config_entries.async_update_entry(entry, data=data)
    site.add_zone("small", on_percent=1.0)
    await site.setup(
        options={
            "zones": {
                "small": {"way": "percent", "start_by": "helps", "keep": "never"}
                if way is Way.PERCENT
                else {"way": "temperature", "may_call": False, "keep": "never"}
            }
        }
    )
    site.link("caller")
    site.link("small")
    await site.advance(SETTLED_S)
    assert site.heat().attributes["zones_in_call"] == ["Zone caller", "Zone small"]
    if not other_open:
        site.fakes["caller"].is_device_active = False
        await site.advance(30)
    assert site.heat().attributes["zones_in_call"] == expected


@pytest.mark.parametrize(
    ("asked", "shown"), [(1234.4, 1234), (0.0, 0), (40000.0, 40000), (None, None)]
)
async def test_the_homes_watts_are_whole_or_nothing(
    site: Site, asked: float | None, shown: int | None
) -> None:
    site = await mixed_site(site)
    shares = dict(site.snap.decision.zones)
    shares["z1"] = replace(shares["z1"], asked_w=asked)
    decision = replace(site.snap.decision, asked_w=asked, zones=shares)
    zones = tuple(
        replace(view, settings=replace(view.settings, way=Way.PERCENT))
        if view.unique_id == "z1"
        else view
        for view in site.snap.zones
    )
    snapshot = replace(site.snap, decision=decision, zones=zones)
    attrs = heat_call_attributes(snapshot, Outcome.HEAT, False)
    assert attrs["asked_w"] == shown
    assert shown is None or type(attrs["asked_w"]) is int


async def test_a_shortfall_in_the_heat_call_is_in_home_assistants_unit(site: Site) -> None:
    site.hass.config.units = US_CUSTOMARY_SYSTEM
    site.vt()
    site.add_zone("z1", current_temperature=67.1, target_temperature=69.8)
    await site.setup()
    site.link("z1")
    await site.advance(SETTLED_S)
    attrs = site.heat().attributes
    assert attrs["temperature_unit"] == FAHRENHEIT
    [row] = attrs["zones_calling"]
    assert row["shortfall"] == pytest.approx(2.7, abs=0.01)


async def test_a_zone_counts_as_calling_only_with_a_part(site: Site) -> None:
    site = await mixed_site(site)
    snapshot = site.snap
    shares = dict(snapshot.decision.zones)
    shares["z1"] = replace(shares["z1"], part=0.0, holds=False)
    quiet = replace(snapshot, decision=replace(snapshot.decision, zones=shares))
    attrs = heat_call_attributes(quiet, Outcome.HEAT, False)
    assert attrs["zones_calling"] == []
    assert attrs["zones_joining"] == ["Zone z1"]
    assert attrs["zones_in_call"] == []


async def test_a_decision_that_misses_a_zone_lists_nothing(site: Site) -> None:
    """Mixed up: a zone without its share: no zone is named on a guess."""
    site = await mixed_site(site)
    snapshot = site.snap
    one_missing = {k: v for k, v in snapshot.decision.zones.items() if k != "z2"}
    for zones in (one_missing, {}, {"other": snapshot.decision.zones["z1"]}):
        crooked = replace(snapshot, decision=replace(snapshot.decision, zones=zones))
        attrs = heat_call_attributes(crooked, Outcome.HEAT, False)
        for key in ("zones_calling", "zones_in_call", "zones_not_open", "zones_unreadable"):
            assert attrs[key] == [], key
        assert attrs["zones_counted"] == 3


async def test_shares_are_matched_by_id_not_by_place(site: Site) -> None:
    site = await mixed_site(site)
    snapshot = site.snap
    turned = replace(
        snapshot,
        decision=replace(snapshot.decision, zones=dict(reversed(snapshot.decision.zones.items()))),
    )
    assert heat_call_attributes(turned, Outcome.HEAT, False) == heat_call_attributes(
        snapshot, Outcome.HEAT, False
    )
    request = sensor_module.ZoneRequestSensor(site.runtime, site.entry, site.view("z2"))
    request.hass = site.hass
    with patch.object(ZbdRuntime, "snapshot", new_callable=PropertyMock, return_value=turned):
        attributes = request.extra_state_attributes
        assert attributes is not None
        assert attributes["role"] == Role.CLOSED.value
    missing = replace(turned, decision=replace(turned.decision, zones={}))
    with patch.object(ZbdRuntime, "snapshot", new_callable=PropertyMock, return_value=missing):
        assert request.native_value is None
        attributes = request.extra_state_attributes
        assert attributes is not None
        assert (attributes["role"], attributes["asked_w"]) == (None, None)


async def test_the_lists_keep_the_snapshots_order_and_the_titles_as_they_are(site: Site) -> None:
    site = await mixed_site(site)
    zones = list(site.snap.zones)
    zones[1] = replace(zones[1], title="")
    zones[2] = replace(zones[2], title="Zone {x} é")
    snapshot = replace(site.snap, zones=tuple(zones))
    attrs = heat_call_attributes(snapshot, Outcome.HEAT, False)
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
    assert attrs["way"] == "temperature"
    assert attrs["role"] == share.role.value == Role.CALLS.value
    assert attrs["blocked"] is None
    assert attrs["problem"] is None
    assert attrs["may_call"] is True
    assert attrs["member"] == "caller"
    assert attrs["holds"] is True
    assert attrs["open"] is view.result.open
    assert attrs["demand"] == 100.0
    assert attrs["shortfall"] == 1.5
    assert (attrs["asked_w"], attrs["power_w"]) == (None, None)  # by temperature
    assert (attrs["own_limit_w"], attrs["end_w"]) == (None, None)
    assert attrs["own_limit"] == 0.1
    assert attrs["to_end"] == 1.6  # its shortage and the end above the setpoint
    assert attrs["rogue"] is False
    assert attrs["never"] == []
    json_bytes(attrs)
    # the silent zone: what its problem is, no figure of the measure
    stale = zone_attributes(site.view("z3"), site.share("z3"), settings)
    assert stale["problem"] == Problem.STALE.value
    assert stale["role"] == Role.UNSURE.value
    assert stale["shortfall"] is None
    assert (stale["member"], stale["holds"], stale["to_end"]) == (
        None,
        False,
        None,
    )


async def test_a_zone_nobody_has_chosen_a_way_for_says_so(site: Site) -> None:
    site.way = None
    site.vt()
    site.add_zone("z1", on_percent=1.0)
    await site.setup()
    site.link("z1")
    await site.advance(SETTLED_S)
    state = site.zone_request("z1")
    assert state.state == "unknown"
    assert state.attributes["way"] == NOT_CHOSEN == "not_chosen"
    assert state.attributes["role"] == Role.NO_WAY.value
    assert state.attributes["own_limit"] is None
    assert state.attributes["to_end"] is None
    for key in ("asked_w", "power_w", "own_limit_w", "end_w"):
        assert state.attributes[key] is None, key
    assert site.heat().state == "off"
    assert site.heat().attributes["zones_calling"] == []


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (0.9999, 99.9),
        (1.0, 100.0),
        (0.1 + 0.2 + 0.7, 100.0),
        (0.125, 12.5),
        (0.29, 29.0),
        (0.57, 57.0),
        (0.58, 58.0),
        (0.0, 0.0),
        (None, None),
        (math.nan, None),
        (math.inf, None),
        (True, None),
        ("1", None),
        (10**400, None),
    ],
    ids=repr,
)
def test_a_figure_is_never_shown_as_reached_while_it_is_not(
    value: Any, expected: float | None
) -> None:
    assert percent(value) == expected


@pytest.mark.parametrize(
    ("record", "power", "threshold", "expected"),
    [
        ({"way": "percent"}, 1000.0, "400", 400),
        ({"way": "percent"}, 1500.0, "1000", 1000),
        ({"way": "percent"}, 1000.0, "1000", 1000),
        ({"way": "percent"}, 1000.0, "50", 50),  # however little that is
        ({"way": "percent"}, 1000.0, "1001", None),  # never by itself
        ({"way": "percent"}, 1000.0, "0", None),
        ({"way": "percent"}, 1.0, "400", None),  # VT's own default is no power
        ({"way": "percent", "start_by": "alone_from", "own_w": 300.0}, 1000.0, "1001", 300),
        ({"way": "percent", "start_by": "alone_from", "own_w": 300.0}, 1000.0, "0", 300),
        ({"way": "percent", "start_by": "alone_from", "own_w": 300.0}, 1000.0, "200", 200),
        ({"way": "percent", "start_by": "alone_from", "own_w": 1500.0}, 1000.0, "0", 1000),
        ({"way": "percent", "start_by": "alone_from", "own_w": 20.0}, 1000.0, "0", 20),
        ({"way": "percent", "start_by": "alone_from", "own_w": 300.0}, 1.0, "400", None),
    ],
)
async def test_the_watts_a_zone_calls_from_are_shown_only_where_it_calls_by_itself(
    site: Site,
    record: dict[str, Any],
    power: float,
    threshold: str,
    expected: int | None,
) -> None:
    site.vt()
    site.vt_power(threshold)
    site.add_zone("z1", power=power, **NO_ASK)
    await site.setup(options={"zones": {"z1": record}})
    site.link("z1")
    await site.advance(SETTLED_S)
    attrs = site.zone_request("z1").attributes
    assert attrs["own_limit_w"] == expected
    assert attrs["own_limit"] is None


async def test_the_own_limit_by_temperature_is_in_degrees_not_watts(site: Site) -> None:
    site.vt()
    site.add_zone("z1", **NO_ASK)
    await site.setup(options={"zones": {"z1": {"way": "temperature"}}})
    site.link("z1")
    await site.advance(SETTLED_S)
    attrs = site.zone_request("z1").attributes
    assert (attrs["own_limit"], attrs["own_limit_w"]) == (0.1, None)


@pytest.mark.parametrize(
    ("value", "digits", "expected"),
    [
        (18.75, 1, 18.8),
        (11.11, 1, 11.2),
        (15.0, 1, 15.0),
        (7.0, 1, 7.0),
        (7.5, 1, 7.5),
        (100.0, 1, 100.0),
        (0.074, 2, 0.08),
        (0.1, 2, 0.1),
        (0.2, 2, 0.2),
        (0.1 * 1.8, 2, 0.18),
        (None, 2, None),
        (math.nan, 2, None),
        (math.inf, 1, None),
        (True, 1, None),
        ("15", 1, None),
    ],
    ids=repr,
)
def test_a_limit_is_never_shown_lower_than_it_is(
    value: Any, digits: int, expected: float | None
) -> None:
    assert limit_up(value, digits) == expected


async def test_the_way_to_the_end(site: Site) -> None:
    site = await mixed_site(site)
    view, share = site.view("z1"), site.share("z1")
    settings = site.runtime.settings

    def to_end(
        way: Way = Way.TEMPERATURE,
        *,
        shortage: float | None = 0.3,
        member: str | None = "caller",
        unit: str = CELSIUS,
    ) -> Any:
        changed = replace(
            view,
            settings=replace(view.settings, way=way),
            result=replace(view.result, shortage_k=shortage),
        )
        found = zone_attributes(changed, replace(share, member=member), settings, unit)
        assert found["end_w"] is None  # its watts hold nothing
        return found["to_end"]

    assert to_end() == 0.4
    assert to_end(shortage=-0.2) == 0.0
    assert to_end(unit=FAHRENHEIT) == 0.72  # a difference: no offset
    assert to_end(member=None) is None
    assert to_end(shortage=None) is None
    assert to_end(Way.PERCENT) is None  # by power the end is a figure of its own


@pytest.mark.parametrize(
    ("end_w", "holds", "expected"),
    [
        (250.0, True, 250),
        (249.2, True, 250),  # a limit: up, as the start is
        (0.0, True, 0),  # until it asks for nothing
        (None, True, None),  # the sum holds the call, not its own watts
        (250.0, False, None),  # it holds nothing
        (math.nan, True, None),
        (math.inf, True, None),
    ],
)
async def test_the_end_of_a_zones_own_watts_is_shown_only_while_they_hold_the_call(
    site: Site, end_w: float | None, holds: bool, expected: int | None
) -> None:
    site = await mixed_site(site)
    view, share = site.view("z1"), site.share("z1")
    share = replace(share, end_w=end_w, holds=holds)
    settings = site.runtime.settings
    by_power = replace(view, settings=replace(view.settings, way=Way.PERCENT))
    assert zone_attributes(by_power, share, settings)["end_w"] == expected
    assert zone_attributes(view, share, settings)["end_w"] is None  # by temperature: no watts


@pytest.mark.parametrize(
    ("end_w", "expected"),
    [(300.0, 300), (299.2, 300), (0.0, 0), (None, None), (math.nan, None), (math.inf, None)],
)
async def test_the_end_of_the_sum_is_whole_or_nothing_and_only_while_it_is_current(
    site: Site, end_w: float | None, expected: int | None
) -> None:
    site = await mixed_site(site)
    snapshot = replace(site.snap, decision=replace(site.snap.decision, end_w=end_w))
    assert heat_call_attributes(snapshot, Outcome.HEAT, False)["end_w"] == expected
    assert heat_call_attributes(snapshot, Outcome.HEAT, True)["end_w"] is None  # it failed
    assert heat_call_attributes(snapshot, Outcome.HEAT, False, blind=True)["end_w"] is None


async def test_the_zone_attributes_round_demand_down_and_keep_two_decimals_of_a_kelvin(
    site: Site,
) -> None:
    site = await mixed_site(site)
    view, share = site.view("z1"), site.share("z1")
    for demand, shortfall, expected_demand, expected_shortfall in (
        (0.456, 1.256, 45.6, 1.26),
        (0.4549, 1.244, 45.4, 1.24),
        (0.0, 0.0, 0.0, 0.0),
        (1.0, 3.0, 100.0, 3.0),
    ):
        changed = replace(view, result=replace(view.result, demand=demand, shortage_k=shortfall))
        attrs = zone_attributes(changed, share, site.runtime.settings)
        assert attrs["demand"] == expected_demand
        assert attrs["shortfall"] == expected_shortfall
    unknown = replace(view, result=replace(view.result, demand=None, shortage_k=None))
    attrs = zone_attributes(unknown, share, site.runtime.settings)
    assert attrs["demand"] is None
    assert attrs["shortfall"] is None


async def test_the_shortfall_attribute_is_in_the_unit_it_names(site: Site) -> None:
    """Fahrenheit is a difference times 1.8, with no 32; the attribute says which unit it is in."""
    site = await mixed_site(site)
    view, share = site.view("z1"), site.share("z1")
    cases = (
        (0.0, 0.0, 0.0),
        (1.0, 1.0, 1.8),
        (1.5, 1.5, 2.7),
        (-0.5, -0.5, -0.9),
        (0.34, 0.34, 0.61),
    )
    for kelvin, in_celsius, in_fahrenheit in cases:
        changed = replace(view, result=replace(view.result, shortage_k=kelvin))
        celsius = zone_attributes(changed, share, site.runtime.settings, CELSIUS)
        fahrenheit = zone_attributes(changed, share, site.runtime.settings, FAHRENHEIT)
        assert celsius["shortfall"] == in_celsius
        assert celsius["temperature_unit"] == CELSIUS
        assert fahrenheit["shortfall"] == in_fahrenheit
        assert fahrenheit["temperature_unit"] == FAHRENHEIT


@pytest.mark.parametrize("unit", [CELSIUS, FAHRENHEIT])
@pytest.mark.parametrize(
    "bad", [None, math.nan, math.inf, -math.inf, "1.5", True, [1.5], 10**400], ids=repr
)
async def test_a_shortfall_that_is_not_a_finite_number_is_nothing_in_either_unit(
    site: Site, unit: str, bad: Any
) -> None:
    """Negative: wrong or missing is nothing, never a number; the unit is still said."""
    site = await mixed_site(site)
    view, share = site.view("z1"), site.share("z1")
    changed = replace(view, result=replace(view.result, shortage_k=bad))
    attrs = zone_attributes(changed, share, site.runtime.settings, unit)
    assert attrs["shortfall"] is None
    assert attrs["temperature_unit"] == unit
    json_bytes(attrs)


@pytest.mark.parametrize(
    ("value", "unit", "digits", "expected"),
    [
        (1.0, CELSIUS, 1, 1.0),
        (1.0, FAHRENHEIT, 1, 1.8),
        (0.0, FAHRENHEIT, 2, 0.0),
        (-0.5, FAHRENHEIT, 2, -0.9),
        (0.05, FAHRENHEIT, 2, 0.09),
        (2.0, FAHRENHEIT, 2, 3.6),
        (1.0, FAHRENHEIT, 0, 2.0),
        (True, FAHRENHEIT, 1, None),
        ("2", FAHRENHEIT, 1, None),
        (None, CELSIUS, 1, None),
        (math.nan, FAHRENHEIT, 1, None),
        (math.inf, CELSIUS, 1, None),
    ],
    ids=repr,
)
def test_a_difference_in_kelvin_becomes_one_in_homes_unit_without_the_offset(
    value: Any, unit: str, digits: int, expected: float | None
) -> None:
    assert delta(value, unit, digits) == expected


async def test_a_zone_sensor_in_a_fahrenheit_home_shows_the_shortfall_and_its_unit(
    site: Site,
) -> None:
    """A zone 1.5 K short reads 2.7 °F in a home on Fahrenheit and 1.5 °C in one on Celsius."""
    site.hass.config.units = US_CUSTOMARY_SYSTEM
    site.vt()
    site.add_zone("z1", on_percent=1.0, current_temperature=67.1, target_temperature=69.8)
    await site.setup()
    site.link("z1")
    await site.advance(SETTLED_S)
    attrs = site.zone_request("z1").attributes
    assert attrs["shortfall"] == 2.7
    assert attrs["temperature_unit"] == FAHRENHEIT
    json_bytes(dict(attrs))


async def test_a_zone_sensor_in_a_celsius_home_keeps_its_numbers_and_says_the_unit(
    site: Site,
) -> None:
    site = await mixed_site(site)
    attrs = site.zone_request("z1").attributes
    assert attrs["shortfall"] == 1.5
    assert attrs["temperature_unit"] == CELSIUS


async def test_a_failed_evaluation_shows_no_unit_either(site: Site) -> None:
    """Nothing of the last snapshot is shown as current: the unit goes with the numbers."""
    site = await mixed_site(site)
    with evaluation_fails():
        await site.advance(60)
    assert site.runtime.failed is True
    attrs = site.zone_request("z1").attributes
    assert attrs["shortfall"] is None
    assert attrs["temperature_unit"] is None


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
        result=replace(view.result, demand=bad, shortage_k=bad),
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


async def test_the_checks_flags_are_shown_as_the_snapshot_says(site: Site) -> None:
    site = await mixed_site(site)
    view, share = site.view("z1"), site.share("z1")
    flagged = replace(view, rogue=True, never=(NeverCall.NO_RULE, NeverCall.NEVER_OPEN))
    attrs = zone_attributes(flagged, share, site.runtime.settings)
    assert attrs["rogue"] is True
    assert attrs["never"] == ["no_rule", "never_open"]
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


@pytest.mark.parametrize("block", sorted(SKIPPED_BLOCKS), ids=lambda b: b.value)
async def test_a_zone_off_with_its_window_open_or_cooling_is_skipped(
    site: Site, block: Block
) -> None:
    site = await mixed_site(site)
    view = await _view(site, blocked=block)
    share = replace(site.share("z1"), role=Role.QUIET, value=None, member=None)
    assert zone_request_state(view, share, False) is ZoneRequest.SKIPPED


@pytest.mark.parametrize("block", [Block.BAD_PARAMS, Block.NO_CLOCK], ids=lambda b: b.value)
async def test_a_zone_that_cannot_be_judged_is_unknown(site: Site, block: Block) -> None:
    site = await mixed_site(site)
    view = await _view(site, blocked=block)
    assert zone_request_state(view, site.share("z1"), False) is None


@pytest.mark.parametrize(
    "role", [Role.UNREADABLE, Role.UNSURE, Role.NO_PERCENT], ids=lambda r: r.value
)
async def test_a_zone_whose_request_cannot_be_told_is_unknown(site: Site, role: Role) -> None:
    site = await mixed_site(site)
    share = replace(site.share("z1"), role=role)
    assert zone_request_state(site.view("z1"), share, False) is None


async def test_a_zone_without_a_share_is_unknown(site: Site) -> None:
    site = await mixed_site(site)
    assert zone_request_state(site.view("z1"), None, False) is None


async def test_the_safety_mode_makes_the_state_unknown_whatever_else_it_says(site: Site) -> None:
    site = await mixed_site(site)
    share = site.share("z1")
    view = replace(site.view("z1"), problem=Problem.SAFETY)
    assert zone_request_state(view, share, False) is None
    walled = replace(await _view(site, blocked=Block.WINDOW_OPEN), problem=Problem.SAFETY)
    assert zone_request_state(walled, share, False) is None  # before "skipped"


async def test_a_failed_check_makes_every_state_unknown(site: Site) -> None:
    site = await mixed_site(site)
    share = site.share("z1")
    assert zone_request_state(site.view("z1"), share, True) is None
    skipped = await _view(site, blocked=Block.ZONE_OFF)
    assert zone_request_state(skipped, share, True) is None


@pytest.mark.parametrize(
    ("way", "values", "expected"),
    [
        ("temperature", {"current_temperature": 20.96}, "none"),  # 0.04 K short
        ("temperature", {"current_temperature": 20.95}, "asks"),
        ("temperature", {"current_temperature": 21.5}, "none"),
        ("percent", {"on_percent": 0.0}, "none"),
        ("percent", {"on_percent": 0.004}, "asks"),  # every request counts
        ("temperature", {"hvac_action": "cooling"}, "skipped"),
        ("percent", {"hvac_action": "cooling"}, "skipped"),
    ],
    ids=repr,
)
async def test_the_state_follows_the_zones_way(
    site: Site, way: str, values: dict[str, Any], expected: str
) -> None:
    site.way = Way(way)
    site.vt()
    site.add_zone("z1", **{"on_percent": 0.5, **values})
    await site.setup()
    site.link("z1")
    await site.advance(SETTLED_S)
    assert site.zone_request("z1").state == expected


@pytest.mark.parametrize("way", [Way.TEMPERATURE, Way.PERCENT], ids=lambda w: w.value)
async def test_a_silent_zone_is_unknown_in_either_way(site: Site, way: Way) -> None:
    site.way = way
    site = await asking_site(site)
    site.go_silent("z1")
    await site.advance(60)
    assert site.zone_request("z1").state == "unknown"


async def test_a_request_lost_stands_for_two_minutes(site: Site) -> None:
    site.way = Way.PERCENT
    site = await asking_site(site)
    site.fakes["z1"].on_percent = None
    await site.advance(120)  # lost for 90 s since the first evaluation that found it so
    assert site.zone_request("z1").state == "asks"
    await site.advance(30)
    assert site.zone_request("z1").state == "unknown"


@pytest.mark.parametrize("may_call", [True, False], ids=["caller", "joined"])
async def test_a_zone_the_call_still_heats_asks_above_its_setpoint(
    site: Site, may_call: bool
) -> None:
    site.vt()
    site.add_zone("z1", on_percent=1.0)
    site.add_zone("z2", on_percent=1.0)
    await site.setup(options={"zones": {"z2": {"way": "temperature", "may_call": may_call}}})
    site.link("z1")
    site.link("z2")
    await site.advance(SETTLED_S)
    site.fakes["z2"].current_temperature = 21.05
    await site.advance(30)
    assert site.share("z2").member == ("caller" if may_call else "joined")
    assert site.zone_request("z2").state == "asks"
    site.fakes["z2"].current_temperature = 21.2  # past its end: done, no call for it
    await site.advance(30)
    assert site.zone_request("z2").state == "none"


def test_the_blocks_the_states_are_built_on_are_the_cores() -> None:
    assert SKIPPED_BLOCKS == {Block.ZONE_OFF, Block.WINDOW_OPEN, Block.COOLING}
    assert UNREADABLE_BLOCKS == {Block.BAD_PARAMS, Block.NO_CLOCK, Block.STALE, Block.NO_DATA}
    assert not SKIPPED_BLOCKS & UNREADABLE_BLOCKS
    assert {member.value for member in ZoneRequest} == {"none", "asks", "skipped"}


# --- the agreement --------------------------------------------------------------------------------


async def test_vt_heating_with_the_house_idle_is_needless_call_since_the_change(
    site: Site,
) -> None:
    site = await idle_site(site)
    assert site.agreement().state == Agreement.AGREE.value
    site.thresholds(True)  # VT's own rule would heat now; the plugin answers no heat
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
    site = await asking_site(site)  # VT's rule says no heat, the plugin says heat
    assert site.agreement().state == Agreement.ZONE_WAITING.value
    site.thresholds(True)
    await site.advance(60)
    assert site.agreement().state == Agreement.AGREE.value


@pytest.mark.parametrize("case", ["no_vt", "cannot_ask", "never_asks", "taken"])
async def test_where_vt_does_not_ask_the_plugin_nothing_is_compared(site: Site, case: str) -> None:
    """Missing: VT's rule is known only from its questions. Without them nothing is judged,
    neither a needless call nor a waiting zone."""
    if case == "cannot_ask":
        site.vt_without_decider()
    elif case != "no_vt":
        api = site.vt()
        if case == "never_asks":
            site.boiler.starting = True
        else:
            api.register_central_boiler_decider(OtherDecider(answer=None))
    site.add_zone("z1", **NO_ASK)
    if case != "no_vt":
        site.link("z1")
    await site.setup()
    await site.advance(SETTLED_S)
    assert site.agreement().state == Agreement.NOT_COMPARED.value
    await site.advance(120)
    assert site.minutes("needless_call").state == "0"
    assert site.minutes("zone_waiting").state == "0"


async def test_while_the_plugin_has_no_answer_nothing_is_compared(site: Site) -> None:
    """The plugin gives VT no answer (it cannot read the zones for too long): there is nothing to
    set beside VT's rule."""
    site = await idle_site(site, thresholds=True)
    assert site.agreement().state == Agreement.NEEDLESS_CALL.value
    site.break_read("z1")
    await site.advance(150)
    assert site.runtime.command is None
    assert site.agreement().state == Agreement.NOT_COMPARED.value


async def test_after_a_failed_evaluation_the_agreement_is_not_compared(site: Site) -> None:
    site = await idle_site(site, thresholds=True)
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
    """Needless from the start, evaluations fail for ten minutes, then it is needless still: while
    failed the state is not compared and has no start; the plugin gives no answer for a while after
    (it recovers: nothing to compare); then the start is that moment, not the first needless
    one; the minutes and the spell are those of before, plus the time after it."""
    site = await idle_site(site, thresholds=True)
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
    assert site.runtime.command is None  # recovering: VT's thresholds decide, nothing to compare
    assert site.agreement().state == Agreement.NOT_COMPARED.value
    await site.advance(240)
    agreement = site.agreement()
    assert agreement.state == Agreement.NEEDLESS_CALL.value
    since = as_time(agreement.attributes["since"])
    assert since > first
    assert since >= failed_at + timedelta(seconds=600)
    assert since <= dt_util.utcnow()
    after = site.minutes("needless_call")
    # the failed stretch and the recovery are in no total: only the time since the answer is back
    assert int(minutes.state) <= int(after.state) <= int(minutes.state) + 1
    assert after.attributes["spells"] == minutes.attributes["spells"] == 1  # and is no new spell


# --- the minutes ----------------------------------------------------------------------------------


async def test_ten_minutes_of_needless_call_are_ten_whole_minutes_in_one_spell(
    site: Site,
) -> None:
    site = await idle_site(site, thresholds=True)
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
    site = await asking_site(site)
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
    site = await idle_site(site, thresholds=True)
    registry = er.async_get(site.hass)
    for kind in ("needless_call", "zone_waiting"):
        state = site.minutes(kind)
        assert state.attributes["state_class"] == "total"
        assert state.attributes["state_class"] != "total_increasing"
        assert "last_reset" in state.attributes
        assert registry.async_get(state.entity_id) is not None


async def test_the_minutes_are_whole_minutes_only(site: Site) -> None:
    site = await idle_site(site, thresholds=True)
    await site.advance(90)
    assert site.minutes("needless_call").state.isdigit()  # whole minutes, never "1.5"


async def test_the_minutes_continue_after_a_restart_with_the_same_start_time(
    site: Site,
) -> None:
    site = await idle_site(site, thresholds=True)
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
    site = await idle_site(site, thresholds=True)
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
    site.add_zone("full", on_percent=1.0)
    site.add_zone("none", **NO_ASK)
    window = site.add_zone("window", on_percent=1.0)
    site.add_zone("off", vtherm_hvac_mode="off", requested_hvac_mode="off", hvac_off_reason="m")
    site.add_zone("stale", **NO_ASK)
    site.add_zone("unlinked", on_percent=1.0)
    safety = site.add_zone("safety", **NO_ASK)
    site.add_zone("unready", ready=False)
    await site.setup()
    links = {uid: site.link(uid) for uid in site.fakes if uid != "unlinked"}
    await site.advance(SETTLED_S)
    window.vtherm_hvac_mode = "off"
    window.requested_hvac_mode = "heat"
    window.hvac_off_reason = "hvac_off_window_detection"
    await links["window"].refresh_state()
    site.go_silent("stale")
    safety.vtherm_hvac_mode = "off"  # VT's safety turned the zone off, the user asked for heat
    safety.requested_hvac_mode = "heat"
    safety.hvac_off_reason = "hvac_off_safety_detection"
    await links["safety"].refresh_state()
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
        "full": "asks",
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
    assert full["demand"] == 100.0
    assert full["shortfall"] == 1.5
    assert full["open"] is True
    assert full["role"] == Role.CALLS.value
    assert full["member"] == "caller"
    assert site.zone_request("none").attributes["member"] is None
    assert site.zone_request("stale").attributes["problem"] == Problem.STALE.value
    assert site.zone_request("window").attributes["blocked"] == Block.WINDOW_OPEN.value


async def test_the_state_of_every_zone_is_unknown_after_a_failed_evaluation(site: Site) -> None:
    """E3-25: the last snapshot's request is not shown as the present one."""
    site = await zones_site(site)
    assert site.zone_request("full").state == "asks"
    with evaluation_fails():
        site.runtime.async_evaluate()
        await site.hass.async_block_till_done()
    for uid in site.fakes:
        state = site.zone_request(uid)
        assert state.state == "unknown", uid
    await site.advance(30)
    assert site.zone_request("full").state == "asks"


async def test_a_zone_sensor_holds_no_request_for_a_zone_nobody_can_read(site: Site) -> None:
    """Unlinked: nothing is known of it, so nothing is claimed: unknown, never "none"."""
    site.vt()
    site.add_zone("z1", **NO_ASK)
    await site.setup()
    await site.advance(60)
    assert site.view("z1").problem is Problem.UNLINKED
    assert site.zone_request("z1").state == "unknown"


# --- zones ticked and unticked in VT --------------------------------------------------------------


async def test_a_zone_ticked_in_vt_later_gets_its_sensor_at_the_next_evaluation(
    site: Site,
) -> None:
    site = await asking_site(site)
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
    site = await asking_site(site)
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
    site = await asking_site(site)
    site.add_zone("z2", on_percent=1.0)
    site.link("z2")
    await site.advance(60)
    before = site.entity_id("sensor", "zone_request", "z1")
    site.set_counted("z2", False)
    await site.advance(60)
    assert site.entity_id("sensor", "zone_request", "z1") == before
    assert site.zone_request("z1").state == "asks"


async def test_a_failed_evaluation_adds_and_removes_no_sensor(site: Site) -> None:
    site = await asking_site(site)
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
    site = await asking_site(site)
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
    assert site.zone_request("z1").state == "asks"
    caplog.clear()
    for counted in (False, True, False):
        site.set_counted("z2", counted)
        await site.advance(90)
        await site.hass.async_block_till_done()
        assert site.runtime.failed is False
        assert site.heat().state == "on"
        assert site.hass.states.get(disabled) is None
        assert site.zone_request("z1").state == "asks"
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
    site = await asking_site(site)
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
        if r.levelno == logging.WARNING and "zones' entities could not be updated" in r.getMessage()
    ]
    assert len(warnings) == 1  # logged once, not at every evaluation
    await site.advance(30)  # the next evaluation tries again, and now it works
    assert site.zone_request("z2").state != "unavailable"


async def test_unload_removes_the_listeners_and_makes_the_entities_unavailable(
    site: Site,
) -> None:
    site = await asking_site(site)
    runtime = site.runtime
    ids = [e.entity_id for e in site.plugin_entries()]
    assert len(ids) == 6  # the five of the house and the zone's request sensor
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
    site = await asking_site(site)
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
    site = await asking_site(site)
    before = {e.unique_id: e.entity_id for e in site.plugin_entries()}
    assert site.entry is not None
    assert await site.hass.config_entries.async_reload(site.entry.entry_id)
    await site.hass.async_block_till_done()
    assert {e.unique_id: e.entity_id for e in site.plugin_entries()} == before
    await site.advance(SETTLED_S)  # VT keeps its links; the new runtime reads them again
    assert site.heat().state == "on"


def test_there_are_two_platforms() -> None:
    assert PLATFORMS == ("binary_sensor", "sensor")


async def test_an_old_switch_stays_in_the_registry_and_nothing_fails(
    site: Site, caplog: pytest.LogCaptureFixture
) -> None:
    """A registry entry of a platform that is gone is left as Home Assistant keeps it."""
    site.vt()
    site.add_zone("z1")
    entry = MockConfigEntry(domain=DOMAIN, data={}, title=TITLE)
    entry.add_to_hass(site.hass)
    site.entry = entry
    old = er.async_get(site.hass).async_get_or_create(
        "switch", DOMAIN, f"{entry.entry_id}_zone_may_call_z1", config_entry=entry
    )
    assert await site.hass.config_entries.async_setup(entry.entry_id)
    await site.hass.async_block_till_done()
    assert await site.hass.config_entries.async_reload(entry.entry_id)
    await site.hass.async_block_till_done()
    assert await site.hass.config_entries.async_unload(entry.entry_id)
    await site.hass.async_block_till_done()
    assert er.async_get(site.hass).async_get(old.entity_id) is not None
    assert not [r for r in caplog.records if r.levelno >= logging.ERROR]


# --- titles ---------------------------------------------------------------------------------------


async def test_two_zones_with_the_same_title_are_two_sensors_each_with_its_own_state(
    site: Site,
) -> None:
    """Mixed up: VT lets two thermostats share a title; their unique ids differ."""
    site.vt()
    site.add_zone("z1", title="Zone A", on_percent=1.0)
    site.add_zone("z2", title="Zone A", **NO_ASK)
    await site.setup()
    site.link("z1")
    site.link("z2")
    await site.advance(SETTLED_S)
    one, two = site.zone_request("z1"), site.zone_request("z2")
    assert one.entity_id != two.entity_id
    assert site.unique_id("zone_request", "z1") != site.unique_id("zone_request", "z2")
    assert one.state == "asks"
    assert two.state == "none"
    calling = site.heat().attributes["zones_calling"]
    assert [c["zone"] for c in calling] == ["Zone A"]


async def test_a_zone_with_an_empty_title_still_gets_a_sensor(site: Site) -> None:
    site.vt()
    site.add_zone("z1", title="", on_percent=1.0)
    await site.setup()
    site.link("z1")
    await site.advance(SETTLED_S)
    assert site.view("z1").title == ""
    state = site.zone_request("z1")
    assert state.state == "asks"
    assert state.entity_id.startswith("sensor.")
    assert site.heat().attributes["zones_calling"][0]["zone"] == ""
    assert site.heat().state == "on"


async def test_a_zone_with_an_empty_title_is_named_by_its_id_without_stray_spaces(
    site: Site,
) -> None:
    """The name template holds the zone: an empty title would leave " request" with a leading
    space; the sensor is named by VT's entry id instead."""
    site.vt()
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
    site.add_zone("z1", title="Zone {A} %s", on_percent=1.0)
    await site.setup()
    site.link("z1")
    await site.advance(SETTLED_S)
    assert site.zone_request("z1").state == "asks"
    assert "Zone {A} %s" in site.zone_request("z1").attributes["friendly_name"]


# --- nothing is written to VT ---------------------------------------------------------------------


async def test_nothing_is_written_to_vt_the_boiler_or_the_devices(site: Site) -> None:
    site.vt()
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
    vt_states = {climate_entity("z1"): site.hass.states.get(climate_entity("z1"))}
    with patch.object(ConfigEntries, "async_update_entry", watching):
        await site.setup()
        site.link("z1")
        for heat in (True, False, True):
            await site.advance(300)
            site.thresholds(heat)  # VT's own rule changes: VT asks the plugin each time
        await site.advance(300)
    assert site.heat().state == "on"
    assert site.boiler.asks  # VT did ask the plugin
    assert [e for e in events if e.event_type == EVENT_CALL_SERVICE] == []  # no service at all
    assert VT_DOMAIN not in updated
    plugin_ids = {e.entity_id for e in site.plugin_entries()}
    changed = {
        e.data["entity_id"]
        for e in events
        if e.event_type == "state_changed" and e.data["entity_id"] not in plugin_ids
    }
    assert changed == set()  # nothing of VT's changes state: the boiler is VT's own call
    for entity_id, before in vt_states.items():
        assert site.hass.states.get(entity_id) == before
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


def unstarted(site: Site) -> tuple[ZbdRuntime, MockConfigEntry]:
    """A runtime that has not evaluated: it has no snapshot and answers "defer"."""
    entry = MockConfigEntry(domain=DOMAIN, data={}, title=TITLE)
    entry.add_to_hass(site.hass)
    runtime = ZbdRuntime(site.hass, entry)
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
    real.hass = site.hass  # the unit of the attributes is Home Assistant's: it is read from it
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
    with patch.object(ZbdRuntime, "snapshot", new_callable=PropertyMock, return_value=odd):
        assert counter.last_reset is None
        assert isinstance(counter.native_value, int)
        attributes = counter.extra_state_attributes
        assert attributes is not None
        assert attributes["counted_since"] is None
        json_bytes(attributes)


# --- the "Heat unavailable" sensor (plan K §5) ----------------------------------------------------

PUMP_ID = "input_boolean.test_pump"
"""The pump's entity as the owner would choose it: a generic helper id."""
SENSOR_KEYS = {"reason", "pump"}
"""The attributes of the sensor, besides Home Assistant's own ``friendly_name``."""


def sensor_attributes(state: State) -> dict[str, Any]:
    return {key: value for key, value in state.attributes.items() if key != "friendly_name"}


def idle_the_zone(site: Site, uid: str = "z1") -> None:
    """The zone asks nothing any more: the plugin answers "no heat" at its next evaluation."""
    fake = site.fakes[uid]
    fake.on_percent = 0.0
    fake.is_device_active = False
    fake.current_temperature = 21.0


async def until_the_boiler_stops(site: Site, limit_s: float = 1800.0) -> datetime:
    """Move the clock on, 30 s at a time, until VT has switched the boiler off; the moment."""
    waited = 0.0
    while site.boiler.burning:
        assert waited < limit_s, "VT never switched the boiler off"
        await site.advance(30)
        waited += 30
    await site.hass.async_block_till_done()  # the watch hears VT's question a turn later
    return dt_util.utcnow()


def test_the_heat_unavailable_sensor_is_a_binary_sensor_of_the_plugins_base() -> None:
    from homeassistant.components.binary_sensor import BinarySensorEntity

    assert binary_sensor_module.HEAT_UNAVAILABLE == "heat_unavailable"
    assert issubclass(binary_sensor_module.HeatUnavailableSensor, ZbdEntity)
    assert issubclass(binary_sensor_module.HeatUnavailableSensor, BinarySensorEntity)


async def test_the_sensor_is_one_entity_with_a_stable_unique_id_and_the_service_device(
    site: Site,
) -> None:
    site = await asking_site(site)
    assert site.entry is not None
    found = [
        e for e in site.plugin_entries() if e.unique_id == f"{site.entry.entry_id}_heat_unavailable"
    ]
    [entity] = found
    assert (entity.domain, entity.platform) == ("binary_sensor", DOMAIN)
    assert entity.entity_id == site.entity_id("binary_sensor", "heat_unavailable")
    assert entity.entity_category is None
    assert entity.device_class is None
    assert entity.original_device_class is None
    assert entity.disabled_by is None
    assert entity.hidden_by is None
    devices = dr.async_entries_for_config_entry(dr.async_get(site.hass), site.entry.entry_id)
    assert [entity.device_id] == [d.id for d in devices]
    name = TEXTS["binary_sensor"]["heat_unavailable"]["name"]
    assert site.heat_unavailable().attributes["friendly_name"] == f"{TITLE} {name}"
    assert "device_class" not in site.heat_unavailable().attributes


@pytest.mark.parametrize(
    "options",
    [
        {},
        {"heat": {"overrun_s": 0.0}},
        {"heat": {"overrun_s": 3600.0}},
        {"heat": {"pump_entity_id": PUMP_ID}},
        {"level": "advanced", "heat": {"overrun_s": 600.0, "pump_entity_id": PUMP_ID}},
        {"heat": {"pump_entity_id": "sensor.not_a_pump", "overrun_s": -5.0}},
        {"heat": "broken"},
    ],
    ids=["none", "zero", "hour", "pump", "both", "wrong-values", "not-a-group"],
)
async def test_the_sensor_is_created_whatever_the_settings_with_the_same_unique_id(
    site: Site, options: dict[str, Any]
) -> None:
    site.vt()
    site.add_zone("z1", on_percent=1.0)
    await site.setup(options)
    site.link("z1")
    await site.advance(SETTLED_S)
    assert site.entry is not None
    unique_ids = [e.unique_id for e in site.plugin_entries() if e.domain == "binary_sensor"]
    assert sorted(unique_ids) == sorted(
        [f"{site.entry.entry_id}_heat_call", f"{site.entry.entry_id}_heat_unavailable"]
    )
    assert site.heat_unavailable().state in ("on", "off")  # a state, not unknown or unavailable


async def test_a_pump_chosen_or_removed_changes_no_registry_entry(site: Site) -> None:
    site.hass.states.async_set(PUMP_ID, "on")
    site = await asking_site(site, options={"heat": {"pump_entity_id": PUMP_ID}})
    registry_before = {e.unique_id: e.entity_id for e in site.plugin_entries()}
    assert site.entry is not None
    site.hass.config_entries.async_update_entry(site.entry, options={})  # the pump is removed
    await site.hass.async_block_till_done()
    await site.advance(60)
    assert {e.unique_id: e.entity_id for e in site.plugin_entries()} == registry_before
    assert sensor_attributes(site.heat_unavailable())["pump"] == Pump.NOT_SET.value
    site.hass.config_entries.async_update_entry(
        site.entry, options={"heat": {"pump_entity_id": PUMP_ID}}
    )
    await site.hass.async_block_till_done()
    await site.advance(60)
    assert {e.unique_id: e.entity_id for e in site.plugin_entries()} == registry_before
    assert sensor_attributes(site.heat_unavailable())["pump"] == Pump.RUNNING.value


async def test_a_heating_boiler_is_off_with_the_reason_and_exactly_two_attributes(
    site: Site,
) -> None:
    site = await asking_site(site)
    assert site.boiler.burning  # VT followed the plugin's answer
    state = site.heat_unavailable()
    assert state.state == "off"  # the heat is available
    assert set(sensor_attributes(state)) == SENSOR_KEYS
    assert sensor_attributes(state) == {
        "reason": HeatReason.BOILER_ON.value,
        "pump": Pump.NOT_SET.value,
    }
    json_bytes(dict(state.attributes))


async def test_a_full_cycle_without_a_pump_is_off_until_the_minutes_are_over(site: Site) -> None:
    site = await asking_site(site)
    idle_the_zone(site)
    stopped = await until_the_boiler_stops(site)
    state = site.heat_unavailable()
    assert state.state == "off"
    assert sensor_attributes(state)["reason"] == HeatReason.OVERRUN.value
    overrun = HeatParams().overrun_s
    await site.advance(overrun - 30)
    assert site.heat_unavailable().state == "off"
    assert dt_util.utcnow() - stopped == timedelta(seconds=overrun - 30)
    await site.advance(29, step=1.0)
    assert site.heat_unavailable().state == "off"  # one second before the limit
    await site.advance(1, step=1.0)
    state = site.heat_unavailable()
    assert state.state == "on"  # on exactly at the limit
    assert sensor_attributes(state) == {
        "reason": HeatReason.MINUTES_OVER.value,
        "pump": Pump.NOT_SET.value,
    }
    # VT starts the boiler again: the sensor goes off at once
    site.fakes["z1"].on_percent = 1.0
    site.fakes["z1"].is_device_active = True
    site.fakes["z1"].current_temperature = 19.5
    for _ in range(40):
        await site.advance(30)
        if site.boiler.burning:
            break
    await site.hass.async_block_till_done()
    assert site.boiler.burning
    state = site.heat_unavailable()
    assert state.state == "off"
    assert sensor_attributes(state)["reason"] == HeatReason.BOILER_ON.value


async def test_a_full_cycle_with_a_pump_goes_on_a_minute_after_the_pump_stops(site: Site) -> None:
    site.hass.states.async_set(PUMP_ID, "on")
    site = await asking_site(site, options={"heat": {"pump_entity_id": PUMP_ID}})
    state = site.heat_unavailable()
    assert (state.state, sensor_attributes(state)["pump"]) == ("off", Pump.RUNNING.value)
    idle_the_zone(site)
    await until_the_boiler_stops(site)
    state = site.heat_unavailable()
    assert state.state == "off"
    assert sensor_attributes(state) == {
        "reason": HeatReason.PUMP_RUNNING.value,
        "pump": Pump.RUNNING.value,
    }
    await site.advance(90)
    assert site.heat_unavailable().state == "off"  # the pump runs on: longer than the minutes ago
    site.hass.states.async_set(PUMP_ID, "off")
    await site.hass.async_block_till_done()
    assert sensor_attributes(site.heat_unavailable())["pump"] == Pump.STOPPED.value
    await site.advance(30)
    assert site.heat_unavailable().state == "off"  # stopped for 30 s only
    await site.advance(31)
    state = site.heat_unavailable()
    assert state.state == "on"
    assert sensor_attributes(state) == {
        "reason": HeatReason.PUMP_STOPPED.value,
        "pump": Pump.STOPPED.value,
    }


async def test_a_pump_that_cannot_be_read_shows_unreadable_and_the_minutes_decide(
    site: Site,
) -> None:
    site.hass.states.async_set(PUMP_ID, "on")
    site = await asking_site(
        site, options={"heat": {"pump_entity_id": PUMP_ID, "overrun_s": 300.0}}
    )
    idle_the_zone(site)
    await until_the_boiler_stops(site)
    site.hass.states.async_set(PUMP_ID, "unavailable")
    await site.hass.async_block_till_done()
    assert sensor_attributes(site.heat_unavailable())["pump"] == Pump.UNREADABLE.value
    await site.advance(540)  # long past the minutes and the 2 minutes of grace
    state = site.heat_unavailable()
    assert state.state == "on"
    assert sensor_attributes(state)["pump"] == Pump.UNREADABLE.value


@pytest.mark.parametrize("value", ["unknown", "unavailable", "idle", "x", ""])
async def test_a_pump_in_a_state_that_is_no_on_or_off_is_unreadable_never_running(
    site: Site, value: str
) -> None:
    site.hass.states.async_set(PUMP_ID, value)
    site = await asking_site(site, options={"heat": {"pump_entity_id": PUMP_ID}})
    assert sensor_attributes(site.heat_unavailable())["pump"] == Pump.UNREADABLE.value
    assert site.heat_unavailable().state == "off"  # the boiler is on: the pump decides nothing


async def test_a_pump_that_does_not_exist_is_unreadable(site: Site) -> None:
    site = await asking_site(site, options={"heat": {"pump_entity_id": PUMP_ID}})
    assert sensor_attributes(site.heat_unavailable())["pump"] == Pump.UNREADABLE.value


async def test_no_entity_id_of_the_pump_is_in_any_state_or_attribute(site: Site) -> None:
    site.hass.states.async_set(PUMP_ID, "on", {"friendly_name": "Some pump"})
    site = await asking_site(site, options={"heat": {"pump_entity_id": PUMP_ID}})
    idle_the_zone(site)
    await until_the_boiler_stops(site)
    for state in (site.heat(), site.heat_unavailable(), site.agreement()):
        text = json.dumps(dict(state.attributes), default=str) + state.state
        assert PUMP_ID not in text, state.entity_id
        assert "test_pump" not in text, state.entity_id


async def test_a_held_off_heating_is_said_on_the_heat_call_and_heat_counts_as_unavailable(
    site: Site,
) -> None:
    held = "input_boolean.heating_off"
    set_state(site.hass, held, "off")
    site = await asking_site(site, options={"held_off": {"entity_id": held}})
    assert site.heat_unavailable().state == "off"
    set_state(site.hass, held, "on")
    await until_the_boiler_stops(site)
    heat = site.heat()
    assert heat.state == "off"
    assert heat.attributes["answer"] == Outcome.IDLE.value
    assert heat.attributes["reason"] == HouseReason.HELD_OFF.value == "held_off"
    await site.advance(HeatParams().overrun_s + 60)
    assert site.heat_unavailable().state == "on"
    for state in (site.heat(), site.heat_unavailable(), site.agreement()):
        text = json.dumps(dict(state.attributes), default=str) + state.state
        assert "heating_off" not in text, state.entity_id


async def test_without_vt_the_sensor_is_unknown_and_says_why(site: Site) -> None:
    await site.setup()
    state = site.heat_unavailable()
    assert state.state == "unknown"
    assert sensor_attributes(state) == {
        "reason": HeatReason.NOT_KNOWN.value,
        "pump": Pump.NOT_SET.value,
    }


async def test_a_vt_that_cannot_ask_a_plugin_leaves_the_sensor_unknown(site: Site) -> None:
    """VT 13.0.2: the extension point is not there: nothing is known of the boiler."""
    site.vt_without_decider()
    site.add_zone("z1", on_percent=1.0)
    await site.setup()
    site.link("z1")
    await site.advance(SETTLED_S)
    state = site.heat_unavailable()
    assert state.state == "unknown"
    assert sensor_attributes(state)["reason"] == HeatReason.NOT_KNOWN.value
    assert site.heat().state == "on"  # the rest of the plugin works as before


async def test_another_decider_leaves_the_sensor_unknown(site: Site) -> None:
    api = site.vt()
    api.register_central_boiler_decider(OtherDecider(answer=False))
    site.add_zone("z1", on_percent=1.0)
    await site.setup()
    site.link("z1")
    await site.advance(SETTLED_S)
    state = site.heat_unavailable()
    assert state.state == "unknown"
    assert sensor_attributes(state)["reason"] == HeatReason.NOT_KNOWN.value


async def test_both_boiler_commands_missing_leave_the_sensor_unknown(site: Site) -> None:
    site.vt()
    site.boiler.has_activate = False
    site.boiler.has_deactivate = False
    site.add_zone("z1", on_percent=1.0, commands=False)
    await site.setup()
    site.link("z1")
    await site.advance(SETTLED_S)
    state = site.heat_unavailable()
    assert state.state == "unknown"
    assert sensor_attributes(state)["reason"] == HeatReason.NOT_KNOWN.value
    assert site.boiler.commands == []


async def test_a_vt_that_takes_requests_but_never_asks_leaves_the_sensor_unknown(
    site: Site,
) -> None:
    site.vt()
    site.boiler.starting = True
    site.add_zone("z1", on_percent=1.0)
    await site.setup()
    site.link("z1")
    await site.advance(SETTLED_S)
    assert site.heat_unavailable().state == "unknown"
    site.boiler.finish_starting()
    await site.advance(30)
    assert site.heat_unavailable().state == "off"  # VT asks at last and starts the boiler


async def test_a_failed_evaluation_does_not_make_the_sensor_turn_on_by_itself(
    site: Site,
) -> None:
    """The sensor follows VT's boiler, not the plugin's judgement: while the boiler heats it
    stays off even when the plugin cannot evaluate."""
    site = await asking_site(site)
    with evaluation_fails():
        site.runtime.async_evaluate()
        await site.hass.async_block_till_done()
        assert site.heat_unavailable().state == "off"
    await site.advance(30)
    assert site.heat_unavailable().state == "off"


async def test_when_the_plugin_cannot_evaluate_the_sensor_follows_vts_own_stop(
    site: Site,
) -> None:
    """The plugin's answer is gone (VT's thresholds decide, here: no heat): VT stops the boiler,
    the sensor counts from that stop as from any other and goes on after the minutes."""
    site = await asking_site(site, thresholds=False)
    with evaluation_fails():
        await until_the_boiler_stops(site, limit_s=1800)
        assert site.heat_unavailable().state == "off"
        await site.advance(HeatParams().overrun_s + 30)
        assert site.heat_unavailable().state == "on"


async def test_unload_makes_the_sensor_unavailable_and_removes_the_watch(site: Site) -> None:
    site = await asking_site(site)
    assert HEAT_KEY in site.hass.data
    entity_id = site.entity_id("binary_sensor", "heat_unavailable")
    assert site.entry is not None
    assert await site.hass.config_entries.async_unload(site.entry.entry_id)
    await site.hass.async_block_till_done()
    state = site.hass.states.get(entity_id)
    assert state is not None
    assert state.state == "unavailable"
    assert HEAT_KEY not in site.hass.data


async def test_a_reload_starts_the_count_anew_and_the_sensor_is_unknown_until_vt_asks(
    site: Site,
) -> None:
    site = await asking_site(site)
    idle_the_zone(site)
    await until_the_boiler_stops(site)
    await site.advance(120)
    assert site.heat_unavailable().state == "off"
    assert site.entry is not None
    assert await site.hass.config_entries.async_reload(site.entry.entry_id)
    await site.hass.async_block_till_done()
    # nothing is stored: the count of the old run is gone, so the sensor never says "on" from it
    assert site.heat_unavailable().state != "on"
    await site.advance(30)
    assert site.heat_unavailable().state != "on"


async def test_a_sensor_disabled_by_the_user_changes_nothing_else(site: Site) -> None:
    site = await asking_site(site)
    registry = er.async_get(site.hass)
    disabled = site.entity_id("binary_sensor", "heat_unavailable")
    others = {e.entity_id for e in site.plugin_entries()} - {disabled}
    registry.async_update_entity(disabled, disabled_by=er.RegistryEntryDisabler.USER)
    assert site.entry is not None
    assert await site.hass.config_entries.async_reload(site.entry.entry_id)
    await site.hass.async_block_till_done()
    await site.advance(SETTLED_S)
    assert site.hass.states.get(disabled) is None
    assert site.heat().state == "on"
    assert site.zone_request("z1").state == "asks"
    assert others <= {e.entity_id for e in site.plugin_entries()}
    assert site.boiler.burning
    assert site.runtime.control.state is ControlState.ACTIVE


async def test_the_sensor_turning_on_asks_vt_for_nothing_and_sends_no_command(
    site: Site,
) -> None:
    """The sensor only reads: after the stop VT is sent no command and gets no request but the
    runtime's own, which finds that VT has followed, while the sensor counts and turns on."""
    site = await asking_site(site)
    commands_before = list(site.boiler.commands)
    idle_the_zone(site)
    await until_the_boiler_stops(site)
    commands_after_stop = list(site.boiler.commands)
    assert commands_after_stop == [*commands_before, False]
    requests_at_stop = site.boiler.requests
    await site.advance(HeatParams().overrun_s + 60)
    assert site.heat_unavailable().state == "on"
    assert site.boiler.commands == commands_after_stop
    assert site.boiler.requests == requests_at_stop + 1
