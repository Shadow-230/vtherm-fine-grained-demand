"""The plugin beside the real VT (12.1.1, from ``vendor/``) on a real Home Assistant.

Written from plan-0.1 item E1 (§8.5). The set-up is the test's own: VT's central configuration with
its central boiler on (commands on a test ``input_boolean``), two over_switch proportional
thermostats on test ``input_boolean`` switches, temperature sensors set through the state machine;
one thermostat counted by VT's central boiler, one not. Generic names only. VT's behaviour is its
own; what is checked is what the plugin reads of it, and that VT behaves the same with the plugin.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager
from datetime import timedelta
from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant import config_entries, loader
from homeassistant import core as ha
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import EVENT_CALL_SERVICE, EVENT_STATE_CHANGED
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.data_entry_flow import FlowResultType, InvalidData
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import frame, translation
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import (
    MockConfigEntry,
    async_fire_time_changed,
    async_test_home_assistant,
)

from custom_components.vtherm_fine_grained_demand.config_flow import ZonesNote
from custom_components.vtherm_fine_grained_demand.const import DOMAIN
from custom_components.vtherm_fine_grained_demand.core.house import HouseReason, Outcome
from custom_components.vtherm_fine_grained_demand.core.reading import Problem
from custom_components.vtherm_fine_grained_demand.core.zone import settle_hold
from custom_components.vtherm_fine_grained_demand.runtime import (
    TICK,
    FgdRuntime,
    Snapshot,
    ZoneView,
)
from custom_components.vtherm_fine_grained_demand.vt_boundary import (
    BoilerSource,
    BoilerState,
    read_central,
)
from custom_components.vtherm_fine_grained_demand.zones import (
    MANAGER_NAME,
    NOTIFY_KEY,
    Registration,
    links,
    vt_zones,
)
from tests.flows import check_lines, pick, select_options, selector_text, send
from tests.vt_fakes import loop_errors, reset_vtherm_api_class, vtherm_api_hass

VT = "versatile_thermostat"
BOILER = "input_boolean.test_boiler"
BOILER_SENSOR = "binary_sensor.central_central_boiler"
THRESHOLD = "number.central_number_activation_threshold"
CENTRAL_MODE = "select.central_mode"
OUTDOOR = "sensor.test_outdoor"
CENTRAL = "central"
ZONE_A = "zone_a"
ZONE_B = "zone_b"
NOON = "2026-12-18 12:00:00+00:00"

NO_CENTRAL = {
    "use_main_central_config": False,
    "use_tpi_central_config": False,
    "use_window_central_config": False,
    "use_motion_central_config": False,
    "use_power_central_config": False,
    "use_presence_central_config": False,
    "use_advanced_central_config": False,
    "use_presets_central_config": False,
}


def central_data(*, boiler: bool = True) -> dict[str, Any]:
    return {
        "name": "Central",
        "thermostat_type": "thermostat_central_config",
        "external_temperature_sensor_entity_id": OUTDOOR,
        "temp_min": 7.0,
        "temp_max": 35.0,
        "step_temperature": 0.1,
        "use_central_boiler_feature": boiler,
        "central_boiler_activation_service": f"{BOILER}/input_boolean.turn_on",
        "central_boiler_deactivation_service": f"{BOILER}/input_boolean.turn_off",
        "central_boiler_activation_delay_sec": 0,
        "keep_alive_boiler_delay_sec": 0,
    }


def zone_data(key: str, counted: object = True) -> dict[str, Any]:
    return {
        **NO_CENTRAL,
        "name": f"Zone {key[-1].upper()}",
        "thermostat_type": "thermostat_over_switch",
        "temperature_sensor_entity_id": f"sensor.test_{key}_temperature",
        "external_temperature_sensor_entity_id": OUTDOOR,
        "cycle_min": 5,
        "temp_min": 7.0,
        "temp_max": 35.0,
        "step_temperature": 0.5,
        "underlying_entity_ids": [f"input_boolean.test_{key}_switch"],
        "proportional_function": "tpi",
        "tpi_coef_int": 0.6,
        "tpi_coef_ext": 0.01,
        "minimal_activation_delay": 0,
        "minimal_deactivation_delay": 0,
        "safety_delay_min": 60,
        "safety_min_on_percent": 0.5,
        "safety_default_on_percent": 0.1,
        "used_by_controls_central_boiler": counted,
    }


@pytest.fixture(autouse=True)
def _fresh_vt_api_class() -> Any:
    """No test sees another's Home Assistant through VT's API class (vtherm_api.py:27, :44)."""
    reset_vtherm_api_class()
    yield
    reset_vtherm_api_class()


class World:
    """A Home Assistant with the test's inputs, VT's entries and, when asked, the plugin's."""

    def __init__(self, hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
        self.hass = hass
        self.freezer = freezer
        self.entries: dict[str, MockConfigEntry] = {}
        self.plugin_entry: MockConfigEntry | None = None
        self.temps: dict[str, str] = {}

    # --- the test's inputs ---

    async def inputs(self) -> None:
        assert await async_setup_component(
            self.hass,
            "input_boolean",
            {
                "input_boolean": {
                    "test_boiler": {},
                    "test_zone_a_switch": {},
                    "test_zone_b_switch": {},
                }
            },
        )
        self.hass.states.async_set(OUTDOOR, "5.0")
        self.temp(ZONE_A, "19.0")
        self.temp(ZONE_B, "19.0")

    def temp(self, zone: str, value: str) -> None:
        self.temps[zone] = value
        self.hass.states.async_set(f"sensor.test_{zone}_temperature", value)

    def refresh(self) -> None:
        """Every sensor reports again, the same value: ``last_reported`` moves, VT sees none."""
        self.hass.states.async_set(OUTDOOR, "5.0")
        for zone, value in self.temps.items():
            self.hass.states.async_set(f"sensor.test_{zone}_temperature", value)

    async def advance(self, seconds: float, step: float = 30.0, *, report: bool = True) -> None:
        left = seconds
        while left > 0:
            part = min(step, left)
            self.freezer.tick(timedelta(seconds=part))
            if report:
                self.refresh()
            async_fire_time_changed(self.hass, dt_util.utcnow())
            await self.hass.async_block_till_done()
            left -= part

    # --- VT ---

    async def vt(self) -> None:
        assert await async_setup_component(self.hass, VT, {})
        await self.hass.async_block_till_done()

    async def add(self, entry_id: str, data: dict[str, Any]) -> MockConfigEntry:
        entry = MockConfigEntry(domain=VT, entry_id=entry_id, title=data.get("name"), data=data)
        entry.add_to_hass(self.hass)
        await self.hass.config_entries.async_setup(entry.entry_id)
        await self.hass.async_block_till_done()
        self.entries[entry_id] = entry
        return entry

    async def vt_house(self, *, boiler: bool = True, counted_b: object = False) -> None:
        """VT, its central configuration and the two thermostats; the boiler's count threshold 1."""
        await self.vt()
        await self.add(CENTRAL, central_data(boiler=boiler))
        await self.add(ZONE_A, zone_data("zone_a", True))
        await self.add(ZONE_B, zone_data("zone_b", counted_b))
        if boiler:
            await self.call("number", "set_value", entity_id=THRESHOLD, value=1)

    async def call(self, domain: str, service: str, **data: Any) -> None:
        await self.hass.services.async_call(domain, service, data, blocking=True)
        await self.hass.async_block_till_done()

    async def heat(self, zone: str, target: float) -> None:
        entity = f"climate.{zone}"
        await self.call("climate", "set_hvac_mode", entity_id=entity, hvac_mode="heat")
        await self.call("climate", "set_temperature", entity_id=entity, temperature=target)

    async def reload_vt(self) -> None:
        await self.call(VT, "reload")

    # --- the plugin ---

    async def plugin(self) -> MockConfigEntry:
        entry = MockConfigEntry(domain=DOMAIN, data={})
        entry.add_to_hass(self.hass)
        assert await self.hass.config_entries.async_setup(entry.entry_id)
        await self.hass.async_block_till_done()
        self.plugin_entry = entry
        return entry

    @property
    def runtime(self) -> FgdRuntime:
        assert self.plugin_entry is not None
        runtime = self.plugin_entry.runtime_data
        assert isinstance(runtime, FgdRuntime)
        return runtime

    @property
    def snap(self) -> Snapshot:
        snapshot = self.runtime.snapshot
        assert snapshot is not None
        return snapshot

    def zone(self, unique_id: str) -> ZoneView:
        found = [z for z in self.snap.zones if z.unique_id == unique_id]
        assert len(found) == 1, [z.unique_id for z in self.snap.zones]
        return found[0]

    @property
    def api(self) -> Any:
        return self.hass.data[VT]["vtherm_api"]

    def state(self, entity_id: str) -> str:
        state = self.hass.states.get(entity_id)
        assert state is not None, entity_id
        return state.state

    def attrs(self, entity_id: str) -> Mapping[str, Any]:
        state = self.hass.states.get(entity_id)
        assert state is not None, entity_id
        return state.attributes


@pytest.fixture
async def world(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> World:
    freezer.move_to(NOON)
    w = World(hass, freezer)
    await w.inputs()
    return w


# --- the set-up order -----------------------------------------------------------------------------


async def test_the_plugin_set_up_after_vt_registers_once_and_links_each_thermostat(
    world: World,
) -> None:
    await world.vt_house()
    await world.plugin()
    await world.advance(30)
    assert world.snap.registration is Registration.REGISTERED
    assert world.api.list_feature_managers() == [MANAGER_NAME]
    assert sorted(links(world.hass)) == [ZONE_A, ZONE_B]
    for unique_id in (ZONE_A, ZONE_B):
        thermostat = links(world.hass)[unique_id].runtime
        assert thermostat.get_feature_manager(MANAGER_NAME) is links(world.hass)[unique_id]
        assert len(thermostat.external_manager) == 1


async def test_the_plugin_set_up_before_vt_registers_when_vt_loads(world: World) -> None:
    await world.plugin()
    # VT is not there: a state, not a failure; the plugin has not created VT's API
    assert world.snap.registration is Registration.WAITING
    assert world.snap.decision.reason is HouseReason.VT_UNKNOWN
    assert world.runtime.answer is Outcome.DEFER
    assert VT not in world.hass.data
    assert vtherm_api_hass() is None
    await world.vt_house()
    await world.advance(30)
    assert world.snap.registration is Registration.REGISTERED
    assert world.api.list_feature_managers() == [MANAGER_NAME]
    assert sorted(links(world.hass)) == [ZONE_A, ZONE_B]


async def test_thermostats_added_to_vt_after_the_plugin_are_linked(world: World) -> None:
    await world.vt()
    await world.plugin()
    await world.advance(30)
    assert world.snap.registration is Registration.REGISTERED
    assert len(links(world.hass)) == 0
    await world.add(CENTRAL, central_data())
    await world.add(ZONE_A, zone_data("zone_a", True))
    assert sorted(links(world.hass)) == [ZONE_A]
    await world.add(ZONE_B, zone_data("zone_b", False))
    assert sorted(links(world.hass)) == [ZONE_A, ZONE_B]
    assert world.api.list_feature_managers() == [MANAGER_NAME]


async def test_the_plugin_never_creates_vts_api(world: World) -> None:
    """VT's API is VT's own class; the plugin only finds it, never makes one."""
    await world.plugin()
    await world.advance(120)
    assert VT not in world.hass.data
    assert vtherm_api_hass() is None
    await world.vt_house()
    await world.advance(60)
    api = world.api
    assert hasattr(api, "central_boiler_manager")
    assert type(api).__name__ == "VersatileThermostatAPI"


async def test_vt_zones_counts_the_thermostat_vt_counts_and_not_the_central_entry(
    world: World,
) -> None:
    await world.vt_house()
    zones = {zone.unique_id: zone for zone in vt_zones(world.hass)}
    assert sorted(zones) == [ZONE_A, ZONE_B]
    assert zones[ZONE_A].counted is True
    assert zones[ZONE_B].counted is False
    assert zones[ZONE_A].obeys_central_mode is True


async def test_a_flag_that_is_not_a_boolean_does_not_count_the_zone(world: World) -> None:
    """VT counts only an entry whose flag is ``True``; the text "true" is not that."""
    await world.vt_house(counted_b="true")
    counted = {zone.unique_id for zone in vt_zones(world.hass) if zone.counted}
    assert counted == {ZONE_A}
    await world.plugin()
    await world.advance(30)
    assert [z.unique_id for z in world.snap.zones] == [ZONE_A]
    assert ZONE_B in world.snap.others


# --- what the plugin reads of a zone and of VT's boiler -------------------------------------------


async def test_the_counted_zones_reading_is_vts(world: World) -> None:
    await world.vt_house()
    world.temp(ZONE_A, "20.0")
    await world.heat(ZONE_A, 20.5)
    await world.plugin()
    await world.advance(60)
    given = world.zone(ZONE_A).reading.given
    published = world.attrs("climate.zone_a")
    assert world.zone(ZONE_A).problem is None
    assert given.heating_allowed is True
    assert given.window_open is False
    assert given.fresh is True
    # VT's own duty, as it published it: the plugin asks nothing of its own
    assert published["on_percent"] == pytest.approx(0.455, abs=0.01)  # VT publishes two decimals
    assert given.demand == pytest.approx(published["on_percent"])
    # VT's cycle in minutes, as seconds
    assert published["configuration"]["cycle_min"] == 5
    assert given.cycle_s == 300.0
    assert given.current == pytest.approx(20.0)
    assert given.target == pytest.approx(20.5)


async def test_a_thermostat_that_is_off_may_not_heat_until_vt_is_asked_to_heat(
    world: World,
) -> None:
    await world.vt_house()
    await world.plugin()
    await world.advance(60)
    # VT's thermostat is off: not a zone that may heat, whatever its sensor says
    given = world.zone(ZONE_A).reading.given
    assert given.heating_allowed is False
    assert world.snap.decision.outcome is not Outcome.HEAT
    await world.heat(ZONE_A, 21.0)
    await world.advance(60)
    assert world.zone(ZONE_A).reading.given.heating_allowed is True


async def test_the_opening_follows_the_switch(world: World) -> None:
    await world.vt_house()
    await world.heat(ZONE_A, 21.0)
    await world.plugin()
    await world.advance(60)
    assert world.state("input_boolean.test_zone_a_switch") == "on"
    assert world.zone(ZONE_A).reading.given.opening is True
    # the room is warm: VT's duty falls to nothing and its switch opens at the cycle's end
    world.temp(ZONE_A, "23.0")
    await world.advance(660)
    assert world.state("input_boolean.test_zone_a_switch") == "off"
    assert world.zone(ZONE_A).reading.given.opening is False


async def test_the_zone_that_vt_does_not_count_is_not_in_the_decision(world: World) -> None:
    await world.vt_house()
    await world.heat(ZONE_B, 21.0)
    await world.plugin()
    await world.advance(60)
    assert [z.unique_id for z in world.snap.zones] == [ZONE_A]
    assert ZONE_B in world.snap.others


async def test_vts_boiler_sensor_is_found_and_its_state_is_vts(world: World) -> None:
    await world.vt_house()
    await world.plugin()
    await world.advance(30)
    central = world.snap.central
    assert central.vt_loaded is True
    assert central.boiler_source is BoilerSource.FOUND
    assert central.boiler_entity_id == BOILER_SENSOR
    assert central.boiler is BoilerState.OFF
    assert central.boiler_on is False
    assert central.count_threshold == 1.0
    assert central.central_mode == world.state(CENTRAL_MODE)
    # VT starts the boiler: the plugin's reading follows
    await world.heat(ZONE_A, 21.0)
    await world.advance(30)
    assert world.state(BOILER_SENSOR) == "on"
    assert world.snap.central.boiler is BoilerState.ON
    assert world.snap.central.boiler_on is True
    assert world.state(BOILER) == "on"


async def test_without_vts_central_boiler_the_sensor_is_missing_and_nothing_is_decided_on_it(
    world: World,
) -> None:
    await world.vt_house(boiler=False)
    await world.heat(ZONE_A, 21.0)
    await world.plugin()
    await world.advance(1800)
    central = world.snap.central
    assert central.boiler_source is BoilerSource.MISSING
    assert central.boiler_entity_id is None
    assert central.boiler is BoilerState.MISSING
    # VT has no boiler to switch here, and the plugin writes to none
    assert world.state(BOILER) == "off"


async def test_the_central_mode_is_read_from_vts_select(world: World) -> None:
    await world.vt_house()
    await world.plugin()
    await world.advance(30)
    assert world.snap.central.central_mode == "Auto"
    await world.call("select", "select_option", entity_id=CENTRAL_MODE, option="Stopped")
    await world.advance(30)
    assert world.snap.central.central_mode == "Stopped"
    # every counted zone obeys the mode: VT heats nothing, the answer is IDLE, not a guess
    assert world.snap.decision.outcome is Outcome.IDLE
    assert world.snap.decision.reason is HouseReason.VT_STOPPED


async def test_cool_only_leaves_the_decision_to_vt(world: World) -> None:
    await world.vt_house()
    await world.plugin()
    await world.call("select", "select_option", entity_id=CENTRAL_MODE, option="Cool only")
    await world.advance(900)
    assert world.snap.central.central_mode == "Cool only"
    assert world.snap.decision.outcome is Outcome.DEFER
    assert world.runtime.answer is Outcome.DEFER


# --- negative: what VT or the data get wrong ------------------------------------------------------


async def test_a_zone_whose_sensor_is_unavailable_is_stale_and_asks_nothing(world: World) -> None:
    await world.vt_house()
    await world.heat(ZONE_A, 21.0)
    await world.plugin()
    await world.advance(900)
    world.temps.pop(ZONE_A)
    world.hass.states.async_set("sensor.test_zone_a_temperature", "unavailable")
    await world.advance(60)
    assert world.zone(ZONE_A).problem is Problem.STALE
    assert world.zone(ZONE_A).result.request == 0.0
    assert world.runtime.answer is not Outcome.HEAT


async def test_a_counted_zone_vt_never_built_keeps_the_gate_closed(world: World) -> None:
    """VT's entry flagged as counted whose climate was never created: unlinked, not ignored."""
    await world.vt_house()
    broken = zone_data("zone_c", True)
    broken.pop("thermostat_type")
    await world.add("zone_c", broken)
    await world.heat(ZONE_A, 21.0)
    await world.plugin()
    await world.advance(1800)
    assert sorted(links(world.hass)) == [ZONE_A, ZONE_B]
    assert world.zone("zone_c").linked is False
    assert world.zone("zone_c").problem is Problem.UNLINKED
    # one zone in the house cannot be judged: the plugin does not say "heat"
    assert world.runtime.answer is Outcome.DEFER


async def test_a_zone_vt_has_unloaded_is_unlinked_and_the_answer_is_defer(world: World) -> None:
    await world.vt_house()
    await world.heat(ZONE_A, 21.0)
    await world.plugin()
    await world.advance(900)
    old = links(world.hass)[ZONE_A]
    assert await world.hass.config_entries.async_unload(world.entries[ZONE_A].entry_id)
    await world.hass.async_block_till_done()
    await world.advance(30)
    assert ZONE_A not in links(world.hass)
    assert world.zone(ZONE_A).linked is False
    assert world.runtime.answer is Outcome.DEFER
    assert await world.hass.config_entries.async_setup(world.entries[ZONE_A].entry_id)
    await world.hass.async_block_till_done()
    await world.advance(30)
    assert links(world.hass)[ZONE_A] is not old
    assert world.zone(ZONE_A).linked is True


# --- the plugin leaves VT as it is ----------------------------------------------------------------


Trace = list[tuple[Any, ...]]


class Recorder:
    """The boiler's and the switches' states and every service call, with the time since start."""

    WATCHED = (BOILER, "input_boolean.test_zone_a_switch", "input_boolean.test_zone_b_switch")

    def __init__(self, world: World) -> None:
        self.world = world
        self.trace: Trace = []
        self.start = dt_util.utcnow()
        self._unsubs = [
            world.hass.bus.async_listen(EVENT_STATE_CHANGED, self._state),
            world.hass.bus.async_listen(EVENT_CALL_SERVICE, self._call),
        ]

    def _at(self) -> float:
        return round((dt_util.utcnow() - self.start).total_seconds(), 3)

    @callback
    def _state(self, event: Event) -> None:
        entity = event.data["entity_id"]
        new = event.data["new_state"]
        old = event.data["old_state"]
        if entity in self.WATCHED and new is not None and (old is None or old.state != new.state):
            self.trace.append(("state", self._at(), entity, new.state))

    @callback
    def _call(self, event: Event) -> None:
        data = event.data["service_data"]
        self.trace.append(
            (
                "call",
                self._at(),
                event.data["domain"],
                event.data["service"],
                repr(sorted((key, repr(value)) for key, value in data.items())),
            )
        )

    def stop(self) -> Trace:
        for unsub in self._unsubs:
            unsub()
        return self.trace


def boiler_states(trace: Trace) -> list[tuple[float, str]]:
    """The boiler switch's states with their times, in the order they came."""
    return [(item[1], item[3]) for item in trace if item[0] == "state" and item[2] == BOILER]


def unordered(trace: Trace) -> Trace:
    """Everything that happened, with its time: two thermostats whose cycles fall at the same
    instant may be served in either order (VT's own timers), and that is not a difference."""
    return sorted(trace)


async def scenario(world: World) -> Trace:
    """The same heating day, as VT drives it: both thermostats asked to heat, one satisfied, off."""
    await world.reload_vt()
    world.temps.clear()
    world.temp(ZONE_A, "19.0")
    world.temp(ZONE_B, "19.0")
    await world.advance(60)
    await world.call("number", "set_value", entity_id=THRESHOLD, value=1)
    await world.call("input_boolean", "turn_off", entity_id=BOILER)
    for zone in (ZONE_A, ZONE_B):
        # VT restores a thermostat across a reload: the day starts from the same point each time
        entity = f"climate.{zone}"
        await world.call("climate", "set_hvac_mode", entity_id=entity, hvac_mode="off")
        await world.call("climate", "set_temperature", entity_id=entity, temperature=7.0)
    await world.advance(60)
    recorder = Recorder(world)
    await world.heat(ZONE_A, 21.0)
    await world.heat(ZONE_B, 21.0)
    await world.advance(660)
    world.temp(ZONE_A, "22.0")
    await world.advance(660)
    await world.heat(ZONE_B, 15.0)
    await world.advance(300)
    await world.call("climate", "set_hvac_mode", entity_id="climate.zone_a", hvac_mode="off")
    await world.advance(300)
    return recorder.stop()


@asynccontextmanager
async def another_home_assistant(freezer: FrozenDateTimeFactory) -> AsyncIterator[HomeAssistant]:
    """A second Home Assistant, as the ``hass`` fixture makes one, for after the first has been
    used and emptied: VT keeps what it restored across a reload, so a scenario run twice in one
    instance is not the same scenario."""
    freezer.move_to(NOON)
    async with async_test_home_assistant(asyncio.get_running_loop(), True) as other:
        other.data.pop(loader.DATA_CUSTOM_COMPONENTS, None)
        frame.async_setup(other)
        await translation.async_load_integrations(other, {ha.DOMAIN})
        yield other
        for entry in other.config_entries.async_entries():
            if entry.state is ConfigEntryState.LOADED:
                await other.config_entries.async_unload(entry.entry_id)
        await other.async_block_till_done()
        await other.async_stop(force=True)


async def test_vt_switches_its_boiler_the_same_with_and_without_the_plugin(
    world: World, freezer: FrozenDateTimeFactory
) -> None:
    await world.vt_house()
    without = await scenario(world)
    assert world.hass.data[VT]["vtherm_api"].list_feature_managers() == []
    # the scenario does something: the boiler goes on and off, and VT calls its services for it
    assert [state for _, state in boiler_states(without)][:2] == ["on", "off"]
    assert any(item[0] == "call" and item[3] == "turn_on" for item in without)
    for entry in world.entries.values():
        assert await world.hass.config_entries.async_unload(entry.entry_id)
    await world.hass.async_block_till_done()
    reset_vtherm_api_class()

    async with another_home_assistant(freezer) as other:
        beside = World(other, freezer)
        await beside.inputs()
        await beside.vt_house()
        await beside.plugin()
        await beside.advance(30)
        with_plugin = await scenario(beside)
        # the scenario ran with the plugin beside VT's thermostats
        assert beside.snap.registration is Registration.REGISTERED
        assert sorted(links(other)) == [ZONE_A, ZONE_B]
        assert beside.api.list_feature_managers() == [MANAGER_NAME]
    # the boiler's states, in order and in time, and every service call, are VT's own
    assert boiler_states(with_plugin) == boiler_states(without)
    assert unordered(with_plugin) == unordered(without)


async def test_the_plugin_sends_nothing_to_vt_or_the_boiler(world: World) -> None:
    await world.vt_house()
    await world.heat(ZONE_A, 21.0)
    await world.advance(60)
    await world.plugin()
    recorder = Recorder(world)
    await world.advance(1200)
    trace = recorder.stop()
    # whatever VT does by itself in these 20 minutes, none of it is a call from the plugin: the
    # only service calls are VT's own to its boiler and switches
    calls = [item for item in trace if item[0] == "call"]
    assert all(item[2] == "input_boolean" for item in calls), calls


# --- reloads --------------------------------------------------------------------------------------


async def test_vts_reload_removes_the_links_and_brings_them_back_without_a_duplicate(
    world: World,
) -> None:
    await world.vt_house()
    await world.heat(ZONE_A, 21.0)
    await world.plugin()
    await world.advance(900)
    before = dict(links(world.hass))
    assert sorted(before) == [ZONE_A, ZONE_B]
    api = world.api
    await world.reload_vt()
    await world.advance(30)
    after = dict(links(world.hass))
    assert sorted(after) == [ZONE_A, ZONE_B]
    assert after[ZONE_A] is not before[ZONE_A]
    assert world.api is api
    assert api.list_feature_managers() == [MANAGER_NAME]
    for unique_id in (ZONE_A, ZONE_B):
        thermostat = after[unique_id].runtime
        assert len(thermostat.external_manager) == 1
        assert thermostat.get_feature_manager(MANAGER_NAME) is after[unique_id]
    assert world.zone(ZONE_A).linked is True


async def test_while_vt_reloads_the_answer_is_defer(world: World) -> None:
    """VT's thermostats gone for a moment (a reload's middle): the plugin asks nothing."""
    await world.vt_house()
    await world.heat(ZONE_A, 21.0)
    await world.plugin()
    await world.advance(900)
    for entry_id in (ZONE_A, ZONE_B):
        assert await world.hass.config_entries.async_unload(world.entries[entry_id].entry_id)
    await world.hass.async_block_till_done()
    await world.advance(30)
    assert len(links(world.hass)) == 0
    assert world.runtime.answer is Outcome.DEFER
    assert world.snap.decision.outcome is not Outcome.HEAT


async def test_the_plugins_reload_keeps_the_links_and_registers_again_without_a_duplicate(
    world: World,
) -> None:
    await world.vt_house()
    plugin = await world.plugin()
    await world.advance(30)
    before = dict(links(world.hass))
    api = world.api
    first_factory = api.get_feature_manager(MANAGER_NAME)
    assert first_factory is not None
    assert await world.hass.config_entries.async_reload(plugin.entry_id)
    await world.hass.async_block_till_done()
    await world.advance(30)
    assert plugin.state is ConfigEntryState.LOADED
    assert world.api is api
    assert api.list_feature_managers() == [MANAGER_NAME]
    assert api.get_feature_manager(MANAGER_NAME) is not None
    # the links outlive the plugin's reload: the same objects, one manager in each thermostat
    assert dict(links(world.hass)) == before
    for link in before.values():
        assert len(link.runtime.external_manager) == 1
        assert link.runtime.get_feature_manager(MANAGER_NAME) is link
    assert world.zone(ZONE_A).linked is True
    assert world.snap.registration is Registration.REGISTERED


async def test_with_the_plugin_unloaded_vt_keeps_switching_its_boiler(world: World) -> None:
    await world.vt_house()
    plugin = await world.plugin()
    await world.heat(ZONE_A, 21.0)
    await world.advance(60)
    assert world.state(BOILER) == "on"
    assert await world.hass.config_entries.async_unload(plugin.entry_id)
    await world.hass.async_block_till_done()
    assert plugin.state is ConfigEntryState.NOT_LOADED
    assert world.hass.data.get(NOTIFY_KEY) is None
    # VT's thermostat is still alive and still drives its boiler
    world.temp(ZONE_A, "23.0")
    with loop_errors(world.hass) as errors:
        await world.advance(660)
        assert world.state("input_boolean.test_zone_a_switch") == "off"
        assert world.state(BOILER) == "off"
        await world.heat(ZONE_A, 25.0)
        await world.advance(60)
    assert errors == []
    assert world.state(BOILER) == "on"


async def test_unticking_the_counted_thermostat_leaves_no_zone_counted(world: World) -> None:
    await world.vt_house()
    await world.heat(ZONE_A, 21.0)
    await world.plugin()
    await world.advance(900)
    assert [z.unique_id for z in world.snap.zones] == [ZONE_A]
    entry = world.entries[ZONE_A]
    world.hass.config_entries.async_update_entry(
        entry, data={**entry.data, "used_by_controls_central_boiler": False}
    )
    await world.hass.async_block_till_done()
    await world.reload_vt()
    await world.advance(60)
    assert [z.unique_id for z in vt_zones(world.hass) if z.counted] == []
    assert world.snap.zones == ()
    assert ZONE_A in world.snap.others
    assert world.snap.decision.reason is HouseReason.NO_ZONE_DATA
    assert world.runtime.answer is Outcome.DEFER


# --- the configuration and options flows read VT as it is (E2, §8.5) ------------------------------


def expected_checks(world: World) -> list[str]:
    """What the flows' menu lists about VT's house (central configuration, boiler sensor and
    thresholds, two thermostats of which one is counted), as the translations read."""
    central = read_central(world.hass)
    assert central.count_threshold == 1.0
    assert central.power_threshold is not None
    return check_lines(
        ("vt_found", {}),
        ("boiler_found", {}),
        ("thresholds_set", {"count": "1", "power": f"{central.power_threshold:g}"}),
        ("zones_counted", {"counted": "1", "total": "2"}),
    ).splitlines()


async def test_the_setups_menu_lists_what_vt_has(world: World) -> None:
    await world.vt_house()
    first = await world.hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    menu = await send(world.hass.config_entries.flow, first, {"level": "simple"})
    assert menu["type"] is FlowResultType.MENU
    assert menu["description_placeholders"]["checks"].splitlines() == expected_checks(world)


async def test_the_setups_zones_form_offers_only_the_zone_vt_counts(world: World) -> None:
    await world.vt_house()
    manager = world.hass.config_entries.flow
    first = await manager.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    menu = await send(manager, first, {"level": "simple"})
    form = await pick(manager, menu, "zones")
    assert form["type"] is FlowResultType.FORM
    assert select_options(form, "alone") == [(ZONE_A, "Zone A")]
    assert form["description_placeholders"]["note"] == selector_text(
        "zones_note", ZonesNote.SOME.value
    )
    # a zone VT does not count is refused, not offered
    with pytest.raises(InvalidData):
        await send(manager, form, {"alone": [ZONE_B]})


async def test_the_setup_made_through_the_flow_runs_beside_vt(world: World) -> None:
    await world.vt_house()
    await world.heat(ZONE_A, 21.0)
    manager = world.hass.config_entries.flow
    first = await manager.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    menu = await send(manager, first, {"level": "simple"})
    menu = await send(manager, await pick(manager, menu, "zones"), {"alone": [ZONE_A]})
    menu = await send(manager, await pick(manager, menu, "when"), {})
    result = await pick(manager, menu, "finish")
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["options"] == {"level": "simple", "alone": [ZONE_A]}
    await world.hass.async_block_till_done()
    [entry] = world.hass.config_entries.async_entries(DOMAIN)
    world.plugin_entry = entry
    await world.advance(60)
    assert world.zone(ZONE_A).weight == 2.0
    assert world.runtime.settings.alone == frozenset({ZONE_A})


async def test_the_options_menu_lists_what_vt_has_and_a_zone_chosen_there_weighs_double(
    world: World,
) -> None:
    await world.vt_house()
    await world.heat(ZONE_A, 21.0)
    entry = await world.plugin()
    await world.advance(60)
    assert world.zone(ZONE_A).weight == 1.0
    manager = world.hass.config_entries.options
    menu = await manager.async_init(entry.entry_id)
    assert menu["step_id"] == "init"
    assert menu["description_placeholders"]["checks"].splitlines() == expected_checks(world)
    form = await pick(manager, menu, "zones")
    assert select_options(form, "alone") == [(ZONE_A, "Zone A")]
    menu = await send(manager, form, {"alone": [ZONE_A]})
    result = await pick(manager, menu, "save")
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await world.hass.async_block_till_done()
    assert entry.options["alone"] == [ZONE_A]
    await world.advance(60)
    assert world.zone(ZONE_A).weight == 2.0


async def test_the_flows_write_nothing_to_vt(world: World) -> None:
    await world.vt_house()
    entry = await world.plugin()
    vt_before = {
        e.entry_id: (dict(e.data), dict(e.options))
        for e in world.hass.config_entries.async_entries(VT)
    }
    states_before = {s.entity_id: s.state for s in world.hass.states.async_all()}
    manager = world.hass.config_entries.options
    menu = await manager.async_init(entry.entry_id)
    menu = await send(manager, await pick(manager, menu, "zones"), {"alone": [ZONE_A]})
    menu = await send(manager, await pick(manager, menu, "when"), {"wait_min": 21})
    await pick(manager, menu, "save")
    await world.hass.async_block_till_done()
    assert {
        e.entry_id: (dict(e.data), dict(e.options))
        for e in world.hass.config_entries.async_entries(VT)
    } == vt_before
    for entity_id, state in states_before.items():
        if entity_id.startswith(("climate.", "number.", "select.", "input_boolean.")):
            now = world.hass.states.get(entity_id)
            assert now is not None
            assert now.state == state, entity_id


# --- the entities beside the real VT (E3a, plan-0.1-e3 §8.5) --------------------------------------


def plugin_entity(world: World, domain: str, key: str, suffix: str | None = None) -> str | None:
    """The plugin's entity id for a key, from the registry by its unique id; None when absent."""
    assert world.plugin_entry is not None
    unique_id = f"{world.plugin_entry.entry_id}_{key}" + (f"_{suffix}" if suffix else "")
    return er.async_get(world.hass).async_get_entity_id(domain, DOMAIN, unique_id)


def plugin_state(world: World, domain: str, key: str, suffix: str | None = None) -> Any:
    entity_id = plugin_entity(world, domain, key, suffix)
    assert entity_id is not None, (domain, key, suffix)
    state = world.hass.states.get(entity_id)
    assert state is not None, entity_id
    return state


async def test_with_vts_central_boiler_on_the_entities_are_created_for_the_counted_zones(
    world: World,
) -> None:
    await world.vt_house()
    await world.plugin()
    await world.advance(30)
    assert world.plugin_entry is not None
    registry = er.async_get(world.hass)
    unique_ids = {
        e.unique_id
        for e in er.async_entries_for_config_entry(registry, world.plugin_entry.entry_id)
    }
    prefix = world.plugin_entry.entry_id
    assert unique_ids == {
        f"{prefix}_heat_call",
        f"{prefix}_vt_agreement",
        f"{prefix}_needless_call_time",
        f"{prefix}_zone_waiting_time",
        f"{prefix}_zone_request_{ZONE_A}",  # the counted thermostat; none for the other
    }
    assert plugin_entity(world, "sensor", "zone_request", ZONE_B) is None
    zone = plugin_state(world, "sensor", "zone_request", ZONE_A)
    assert "Zone A" in zone.attributes["friendly_name"]  # VT's own title, through {zone}


async def test_the_heat_call_shows_vts_own_boiler_sensor_and_follows_it(world: World) -> None:
    await world.vt_house()
    await world.plugin()
    await world.advance(30)
    attrs = plugin_state(world, "binary_sensor", "heat_call").attributes
    assert attrs["vt_boiler_source"] == BoilerSource.FOUND.value
    assert attrs["vt_boiler"] == world.state(BOILER_SENSOR) == BoilerState.OFF.value
    assert attrs["mode"] == "observe"
    # VT starts the boiler by itself: the heat call's reading of it follows
    await world.heat(ZONE_A, 21.0)
    await world.advance(30)
    assert world.state(BOILER_SENSOR) == "on"
    attrs = plugin_state(world, "binary_sensor", "heat_call").attributes
    assert attrs["vt_boiler"] == BoilerState.ON.value
    # the plugin has not judged yet (every zone must be known for a cycle): VT decides
    assert plugin_state(world, "binary_sensor", "heat_call").state == "unknown"
    assert plugin_state(world, "sensor", "vt_agreement").state == "not_compared"
    # nothing of VT's changed because of the entities
    assert world.state(BOILER) == "on"


async def test_the_entities_state_what_the_runtime_decided_beside_vt(world: World) -> None:
    await world.vt_house()
    world.temp(ZONE_A, "19.0")
    await world.heat(ZONE_A, 21.0)
    await world.plugin()
    await world.advance(30)
    # long enough for the start-up gate (one of the zone's cycles) and for the house to judge:
    # read from the plugin's own parameters and VT's cycle, whatever they are (D7 is pending)
    params = world.runtime.settings
    cycle = world.zone(ZONE_A).reading.given.cycle_s
    wait = (
        settle_hold(cycle, params.zone)
        + params.house.persist_s
        + params.house.start_delay_s
        + 2 * TICK.total_seconds()
    )
    await world.advance(wait)
    snapshot = world.snap
    # VT 12.1.1's zone is two degrees short and heating, so its own boiler is on ...
    assert world.state(BOILER_SENSOR) == "on"
    # ... and the plugin, judging the same zone, calls for heat: the two agree
    assert snapshot.decision.reason is not HouseReason.STARTING
    assert world.runtime.answer is Outcome.HEAT
    assert snapshot.decision.outcome is Outcome.HEAT
    heat = plugin_state(world, "binary_sensor", "heat_call")
    assert heat.state == "on"
    assert heat.attributes["answer"] == Outcome.HEAT.value
    assert heat.attributes["vt_boiler"] == BoilerState.ON.value
    assert heat.attributes["zones_counted"] == len(snapshot.zones) == 1
    assert [z["zone"] for z in heat.attributes["zones_calling"]] != []
    assert plugin_state(world, "sensor", "vt_agreement").state == "agree"
    assert snapshot.compare.kind.value == "agree"
    needless = plugin_state(world, "sensor", "needless_call_time")
    waiting = plugin_state(world, "sensor", "zone_waiting_time")
    assert needless.state == str(int(snapshot.compare.needless_s // 60))
    assert waiting.state == str(int(snapshot.compare.waiting_s // 60))
    zone = plugin_state(world, "sensor", "zone_request", ZONE_A)
    view = world.zone(ZONE_A)
    assert view.problem is None
    assert view.result.blocked is None
    assert zone.state in {"partial", "full"}
    assert zone.attributes["rule"] == view.result.reason.value
    assert zone.attributes["open"] is view.result.open is True


async def test_a_thermostat_unticked_in_vt_loses_its_request_sensor_beside_vt(
    world: World,
) -> None:
    await world.vt_house()
    await world.heat(ZONE_A, 21.0)
    await world.plugin()
    await world.advance(120)
    entity_id = plugin_entity(world, "sensor", "zone_request", ZONE_A)
    assert entity_id is not None
    assert plugin_state(world, "sensor", "zone_request", ZONE_A).state != "unavailable"
    entry = world.entries[ZONE_A]
    world.hass.config_entries.async_update_entry(
        entry, data={**entry.data, "used_by_controls_central_boiler": False}
    )
    await world.hass.async_block_till_done()
    await world.advance(60)
    state = world.hass.states.get(entity_id)
    assert state is not None
    assert state.state == "unavailable"  # no longer provided; the registry entry stays
    assert er.async_get(world.hass).async_get(entity_id) is not None
    assert world.snap.zones == ()


async def test_the_entities_change_nothing_in_vt(world: World) -> None:
    """The entities are the plugin's own: VT's entries, states and entities are as they were."""
    await world.vt_house()
    await world.heat(ZONE_A, 21.0)
    vt_entries = {
        e.entry_id: (dict(e.data), dict(e.options))
        for e in world.hass.config_entries.async_entries(VT)
    }
    registry = er.async_get(world.hass)
    vt_entities = {e.entity_id for e in registry.entities.values() if e.platform == VT}
    await world.plugin()
    await world.advance(900)
    assert {
        e.entry_id: (dict(e.data), dict(e.options))
        for e in world.hass.config_entries.async_entries(VT)
    } == vt_entries
    assert {e.entity_id for e in registry.entities.values() if e.platform == VT} == vt_entities
    assert world.plugin_entry is not None
    for device in dr.async_get(world.hass).devices:
        if (DOMAIN, world.plugin_entry.entry_id) in device.identifiers:
            assert {identifier[0] for identifier in device.identifiers} == {DOMAIN}
    own = dr.async_entries_for_config_entry(dr.async_get(world.hass), world.plugin_entry.entry_id)
    assert len(own) == 1  # the plugin's own device, and no VT device carries its entry
    assert own[0].identifiers == {(DOMAIN, world.plugin_entry.entry_id)}


# --- the repairs beside the real VT (E3b, plan-0.1-e3 §8.5, §8.8, §8.9) ---------------------------


def plugin_issues(world: World) -> dict[str, Any]:
    from homeassistant.helpers import issue_registry as ir

    registry = ir.async_get(world.hass)
    return {iid: issue for (domain, iid), issue in registry.issues.items() if domain == DOMAIN}


async def test_a_healthy_house_beside_vt_raises_no_repair_after_the_hold(world: World) -> None:
    from custom_components.vtherm_fine_grained_demand.issues import VT_HOLD

    await world.vt_house()
    await world.plugin()
    await world.advance(VT_HOLD.raise_s + 300, step=60)
    assert world.snap.registration is Registration.REGISTERED
    assert world.snap.central.boiler_source is BoilerSource.FOUND
    assert plugin_issues(world) == {}


async def turn_vts_central_boiler_off(world: World) -> None:
    """In VT's central configuration, then VT reloads: its boiler sensor is no longer provided."""
    central = world.entries[CENTRAL]
    world.hass.config_entries.async_update_entry(
        central, data={**central.data, "use_central_boiler_feature": False}
    )
    await world.reload_vt()
    await world.advance(30)


async def test_vts_boiler_sensor_left_over_after_its_feature_is_turned_off_is_missing(
    world: World,
) -> None:
    from custom_components.vtherm_fine_grained_demand.issues import VT_HOLD

    await world.vt_house()
    registry = er.async_get(world.hass)
    entry = registry.async_get(BOILER_SENSOR)
    assert entry is not None  # VT's own entry, enabled
    await turn_vts_central_boiler_off(world)
    left = world.hass.states.get(BOILER_SENSOR)
    assert registry.async_get(BOILER_SENSOR) is not None  # the registry entry stays ...
    assert left is not None
    assert left.state == "unavailable"  # ... as Home Assistant's placeholder, not a sensor
    assert left.attributes.get("restored") is True
    await world.plugin()
    await world.advance(VT_HOLD.raise_s + 120, step=60)
    central = world.snap.central
    assert central.boiler_source is BoilerSource.MISSING
    assert central.boiler is BoilerState.MISSING
    issue = plugin_issues(world)["boiler_missing"]
    assert issue.is_fixable is True
    assert issue.translation_key == "boiler_missing"


async def test_the_pick_is_used_beside_vt_and_vts_own_sensor_wins_when_it_is_back(
    world: World,
) -> None:
    from homeassistant.components.repairs import repairs_flow_manager

    from custom_components.vtherm_fine_grained_demand.issues import VT_HOLD

    await world.vt_house()
    await turn_vts_central_boiler_off(world)
    entry = await world.plugin()
    await world.advance(VT_HOLD.raise_s + 120, step=60)
    assert "boiler_missing" in plugin_issues(world)
    vt_before = {
        e.entry_id: (dict(e.data), dict(e.options))
        for e in world.hass.config_entries.async_entries(VT)
    }
    assert await async_setup_component(world.hass, "repairs", {})
    manager = repairs_flow_manager(world.hass)
    flow = await manager.async_init(DOMAIN, context={"issue_id": "boiler_missing"})
    assert flow["type"] is FlowResultType.FORM
    done = await manager.async_configure(flow["flow_id"], {"entity_id": BOILER})
    assert done["type"] is FlowResultType.CREATE_ENTRY
    await world.hass.async_block_till_done()
    assert entry.options["boiler_entity_id"] == BOILER  # the test's own boolean, a switch's twin
    assert "boiler_missing" not in plugin_issues(world)
    await world.advance(120, step=60)
    assert world.snap.central.boiler_source is BoilerSource.PICKED
    assert world.snap.central.boiler_entity_id == BOILER
    assert world.snap.central.boiler is BoilerState.OFF
    attrs = plugin_state(world, "binary_sensor", "heat_call").attributes
    assert attrs["vt_boiler_source"] == BoilerSource.PICKED.value
    assert {  # the pick wrote nothing of VT's
        e.entry_id: (dict(e.data), dict(e.options))
        for e in world.hass.config_entries.async_entries(VT)
    } == vt_before
    # VT's central boiler is turned on again: its own sensor is there and wins over the pick
    central = world.entries[CENTRAL]
    world.hass.config_entries.async_update_entry(
        central, data={**central.data, "use_central_boiler_feature": True}
    )
    await world.reload_vt()
    await world.advance(120, step=60)
    again = world.snap.central
    assert again.boiler_source is BoilerSource.FOUND
    assert again.boiler_entity_id == BOILER_SENSOR
    assert entry.options["boiler_entity_id"] == BOILER  # kept: nothing clears a pick in 0.1
