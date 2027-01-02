"""The plugin beside the real VT (14.0.0, from ``vendor/``) on a real Home Assistant.

Written from plan-0.1 item G (§9), not from the code; for a VT that can ask a plugin from
D-8. The set-up is the test's own: VT's central configuration with its central boiler on (commands
on a test ``input_boolean``), two over_switch proportional thermostats on test ``input_boolean``
switches, temperature sensors set through the state machine; one thermostat counted by VT's
central boiler, one not. Generic names only.

VT asks the plugin: its boiler follows the plugin's answer, through VT's own delay and commands,
and VT's reloads; without the plugin its thresholds decide. An older VT (``older_vt``: the same VT
without the one method by which the library knows that it can ask, as 13.0.2 is) raises
``NotSupported``: the plugin's decider is UNSUPPORTED, VT's boiler does exactly what it does
without the plugin, and the plugin still works out its answer from what VT's API offers (the
entities show it). Also: that the plugin sends VT nothing; its one write, the thresholds' button,
against VT's own number.

The plugin is run here as its runtime, not as a Home Assistant entry: the entry's repairs and
entities (items 5 and 6) are not part of this item, and their tests beside the real VT belong with
theirs. The answer's clock is the test's own (``FakeClock``), moved with the frozen wall clock.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import timedelta
from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant import core as ha
from homeassistant import loader
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import EVENT_CALL_SERVICE, EVENT_STATE_CHANGED
from homeassistant.core import Event, HomeAssistant, ServiceCall, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import frame, translation
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import (
    MockConfigEntry,
    async_fire_time_changed,
    async_test_home_assistant,
)

from custom_components.vtherm_zone_boiler_demand import runtime as runtime_module
from custom_components.vtherm_zone_boiler_demand.const import DOMAIN, VT_REQUIRED
from custom_components.vtherm_zone_boiler_demand.core.answer import ANSWER_MAX_AGE_S
from custom_components.vtherm_zone_boiler_demand.core.heat import HeatReason, Pump
from custom_components.vtherm_zone_boiler_demand.core.house import HouseReason, Outcome, Role
from custom_components.vtherm_zone_boiler_demand.core.params import (
    HeatParams,
    HeldOffParams,
    Way,
    ZoneSettings,
)
from custom_components.vtherm_zone_boiler_demand.core.reading import Problem
from custom_components.vtherm_zone_boiler_demand.heat import HeatWatch
from custom_components.vtherm_zone_boiler_demand.options import Settings
from custom_components.vtherm_zone_boiler_demand.runtime import (
    DEBOUNCE_S,
    Snapshot,
    ZbdRuntime,
    ZoneView,
)
from custom_components.vtherm_zone_boiler_demand.vt_boundary import (
    DeciderStatus,
    ThresholdResult,
    read_central,
    set_count_threshold,
)
from custom_components.vtherm_zone_boiler_demand.zones import (
    MANAGER_NAME,
    NOTIFY_KEY,
    Registration,
    links,
    vt_zones,
)
from tests.vt_fakes import FakeClock, loop_errors, reset_vtherm_api_class, vtherm_api_hass

VT = "versatile_thermostat"
BOILER = "input_boolean.test_boiler"
PUMP = "input_boolean.test_pump"
BOILER_SENSOR = "binary_sensor.central_central_boiler"
THRESHOLD = "number.central_number_activation_threshold"
CENTRAL_MODE = "select.central_mode"
OUTDOOR = "sensor.test_outdoor"
CENTRAL = "central"
ZONE_A = "zone_a"
ZONE_B = "zone_b"
NOON = "2026-12-18 12:00:00+00:00"
LOGGER = "custom_components.vtherm_zone_boiler_demand"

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


ZONE_T = "zone_t"
HELD_BACK = {ZONE_A: ZoneSettings(way=Way.TEMPERATURE, may_call=False)}
"""The zone's settings with its right to call the boiler alone taken away."""
TRV = "climate.test_trv"
TRV_VALVE = "number.test_trv_opening"


def trv_data() -> dict[str, Any]:
    """A thermostat over a climate (a radiator valve's head, invented) whose valve VT drives."""
    return {
        **zone_data("zone_t", True),
        "thermostat_type": "thermostat_over_climate",
        "underlying_entity_ids": [TRV],
        "auto_regulation_mode": "auto_regulation_valve",
        "opening_degree_entity_ids": [TRV_VALVE],
        "auto_regulation_dtemp": 0.5,
        "auto_regulation_periode_min": 5,
    }


@pytest.fixture(autouse=True)
def _fresh_vt_api_class() -> Any:
    """No test sees another's Home Assistant through VT's API class (vtherm_api.py:27, :44)."""
    reset_vtherm_api_class()
    yield
    reset_vtherm_api_class()


@pytest.fixture
def older_vt(monkeypatch: pytest.MonkeyPatch) -> None:
    """VT as it was up to 13.0.2: nothing in it says that it can ask a plugin about the boiler."""
    from custom_components.versatile_thermostat.vtherm_central_api import VersatileThermostatAPI

    monkeypatch.delattr(VersatileThermostatAPI, "_get_central_boiler_runtime")


class World:
    """A Home Assistant with the test's inputs, VT's entries and, when asked, the runtime."""

    def __init__(self, hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
        self.hass = hass
        self.freezer = freezer
        self.clock = FakeClock(1000.0)
        self.entries: dict[str, MockConfigEntry] = {}
        self.runtimes: list[ZbdRuntime] = []
        self.watches: list[HeatWatch] = []
        self.temps: dict[str, str] = {}
        self.way: Way | None = Way.TEMPERATURE
        """The way of calling chosen for every zone the settings say nothing of; None: nobody has
        chosen one."""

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
                    "test_pump": {},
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
            self.clock.advance(part)
            if report:
                self.refresh()
            async_fire_time_changed(self.hass, dt_util.utcnow())
            await self.hass.async_block_till_done()
            left -= part

    async def until(self, moment: float) -> None:
        """Move on to ``moment`` of the plugin's clock, a second at a time."""
        await self.advance(moment - self.clock(), step=1)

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

    def trv(self, *, mode: str = "heat", action: str | None = "idle", opening: float = 100) -> None:
        """The radiator head and its valve as the device reports them (the test is the device)."""
        attributes: dict[str, Any] = {
            "hvac_modes": ["off", "heat"],
            "temperature": 21.0,
            "current_temperature": 15.0,
            "min_temp": 5.0,
            "max_temp": 30.0,
        }
        if action is not None:
            attributes["hvac_action"] = action
        self.hass.states.async_set(TRV, mode, attributes)
        self.hass.states.async_set(TRV_VALVE, str(opening), {"min": 0, "max": 100, "step": 1})

    async def add_trv(self, **device: Any) -> MockConfigEntry:
        self.trv(**device)
        return await self.add(ZONE_T, trv_data())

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

    def chosen(self, settings: Settings | None = None) -> Settings:
        """The settings, with ``way`` chosen for every zone they say nothing of."""
        given = settings if settings is not None else Settings()
        ways = {uid: ZoneSettings(way=self.way) for uid in (ZONE_A, ZONE_B, ZONE_T, "zone_c")}
        return replace(given, zones={**ways, **given.zones})

    async def plugin(self, *, decider: bool = True, settings: Settings | None = None) -> ZbdRuntime:
        """The plugin's runtime, set up as the entry's setup does: start, then the decider."""
        entry = MockConfigEntry(domain=DOMAIN, data={})
        entry.add_to_hass(self.hass)
        runtime = ZbdRuntime(self.hass, entry, self.chosen(settings), clock=self.clock)
        await runtime.async_start()
        if decider:
            runtime.start_decider()
        await self.hass.async_block_till_done()
        self.runtimes.append(runtime)
        return runtime

    def watch(self) -> HeatWatch:
        """The "Heat unavailable" sensor's watch beside the last runtime, started as the setup
        starts it (before the decider); stopped at the end of the test with the runtimes."""
        watch = HeatWatch(self.hass, self.runtime)
        watch.async_start()
        self.watches.append(watch)
        return watch

    @property
    def runtime(self) -> ZbdRuntime:
        assert self.runtimes
        return self.runtimes[-1]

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

    def attrs(self, entity_id: str) -> Any:
        state = self.hass.states.get(entity_id)
        assert state is not None, entity_id
        return state.attributes


@pytest.fixture
async def world(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> AsyncIterator[World]:
    freezer.move_to(NOON)
    w = World(hass, freezer)
    await w.inputs()
    yield w
    for watch in w.watches:
        watch.async_stop()
    for runtime in w.runtimes:
        await runtime.async_stop()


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


async def test_the_plugin_set_up_before_vt_waits_and_registers_when_vt_loads(
    world: World,
) -> None:
    runtime = await world.plugin()
    # VT is not there: a state, not a failure; the plugin has not created VT's API
    assert world.snap.registration is Registration.WAITING
    assert runtime.control.status is DeciderStatus.WAITING
    assert runtime.blind is True
    assert runtime.command is None
    assert runtime.answer is Outcome.DEFER
    assert VT not in world.hass.data
    assert vtherm_api_hass() is None
    await world.vt_house()
    await world.advance(30)
    assert world.snap.registration is Registration.REGISTERED
    assert world.api.list_feature_managers() == [MANAGER_NAME]
    assert sorted(links(world.hass)) == [ZONE_A, ZONE_B]
    assert runtime.control.status is DeciderStatus.REGISTERED


async def test_thermostats_added_to_vt_after_the_plugin_are_linked(world: World) -> None:
    await world.vt()
    await world.plugin()
    await world.advance(30)
    assert world.snap.registration is Registration.REGISTERED
    assert len(links(world.hass)) == 0
    assert world.runtime.command is False  # VT is there, no zone yet: no heat, not none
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


async def test_a_flag_that_is_not_a_boolean_does_not_count_the_zone(world: World) -> None:
    """VT counts only an entry whose flag is ``True``; the text "true" is not that."""
    await world.vt_house(counted_b="true")
    counted = {zone.unique_id for zone in vt_zones(world.hass) if zone.counted}
    assert counted == {ZONE_A}
    await world.plugin()
    await world.advance(30)
    assert [z.unique_id for z in world.snap.zones] == [ZONE_A]
    assert ZONE_B in world.snap.others


# --- what the plugin reads of a zone ---------------------------------------------------------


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
    assert published["configuration"]["cycle_min"] == 5
    assert given.cycle_s == 300.0
    assert (given.wanted, given.relay, given.cooling) == (True, True, False)
    assert given.current == pytest.approx(20.0)
    assert given.target == pytest.approx(20.5)


async def test_a_thermostat_that_is_off_may_not_heat_until_vt_is_asked_to_heat(
    world: World,
) -> None:
    await world.vt_house()
    await world.plugin()
    await world.advance(60)
    given = world.zone(ZONE_A).reading.given
    assert given.heating_allowed is False
    assert world.runtime.command is False  # off: no heat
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


async def test_the_plugin_answers_heat_for_a_zone_vt_heats_with_an_open_valve(
    world: World,
) -> None:
    await world.vt_house()
    await world.heat(ZONE_A, 30.0)  # far above the room: VT's duty is full
    await world.plugin()
    await world.advance(120)
    assert world.state("input_boolean.test_zone_a_switch") == "on"
    assert world.runtime.command is True
    assert world.runtime.answer is Outcome.HEAT
    assert world.snap.decision.outcome is Outcome.HEAT
    assert world.runtime.blind is False


async def test_no_heat_when_vt_asks_for_none(world: World) -> None:
    await world.vt_house()
    await world.plugin()
    await world.advance(120)
    assert world.runtime.command is False
    assert world.snap.decision.outcome is Outcome.IDLE
    assert world.snap.decision.reason is HouseReason.NOTHING


# --- VT asks the plugin: its boiler follows the plugin's answer -------------------------------


async def test_vts_boiler_follows_the_plugin_and_not_the_thresholds(world: World) -> None:
    await world.vt_house()
    runtime = await world.plugin()
    watch = world.watch()
    await world.advance(60)
    assert runtime.control.status is DeciderStatus.REGISTERED
    assert runtime.control.state is runtime_module.ControlState.ACTIVE
    # a shortage under the zone's limit: VT heats it a little, and its relay meets the threshold
    world.temp(ZONE_A, "20.95")
    await world.heat(ZONE_A, 21.0)
    await world.advance(30)
    assert world.state("input_boolean.test_zone_a_switch") == "on"
    asked = runtime.control.asked
    assert asked is not None
    assert (asked.thresholds, asked.answer) == (True, False)
    assert world.snap.decision.reason is HouseReason.BELOW_LIMIT
    assert world.state(BOILER) == "off"
    # two degrees short: "heat" with the open relay
    world.temp(ZONE_A, "19.0")
    await world.advance(330)
    assert world.state("input_boolean.test_zone_a_switch") == "on"
    assert runtime.command is True
    assert world.state(BOILER) == "on"
    assert world.state(BOILER_SENSOR) == "on"
    assert world.snap.boiler_on is True
    assert watch.unavailable is False
    # the zone far above its setpoint asks nothing: the call ends, and VT switches the boiler off
    world.temp(ZONE_A, "31.0")
    await world.advance(600)
    assert runtime.command is False
    assert world.state(BOILER) == "off"
    assert world.state(BOILER_SENSOR) == "off"
    assert world.snap.boiler_on is False
    assert runtime.failed is False


async def test_a_zone_vt_does_not_count_never_starts_its_boiler(world: World) -> None:
    await world.vt_house()
    await world.plugin()
    await world.advance(60)
    await world.heat(ZONE_B, 30.0)
    await world.advance(600)
    assert world.state("input_boolean.test_zone_b_switch") == "on"
    assert world.runtime.control.state is runtime_module.ControlState.ACTIVE
    asked = world.runtime.control.asked
    assert asked is not None
    assert asked.answer is False
    assert world.state(BOILER) == "off"


async def test_the_plugin_stopped_vts_thresholds_decide_at_once(world: World) -> None:
    await world.vt_house()
    world.way = None
    runtime = await world.plugin()
    await world.advance(60)
    await world.heat(ZONE_A, 30.0)
    await world.advance(60)
    assert world.state(BOILER) == "off"  # the plugin's answer: no way of calling is chosen
    await runtime.async_stop()
    assert world.api.get_central_boiler_decider() is None
    await world.advance(60)
    assert world.state(BOILER) == "on"  # VT's own rule: one zone on, threshold one


@pytest.mark.parametrize("whole", [False, True], ids=["central_configuration", "all_of_vt"])
async def test_a_reload_of_vt_does_not_switch_a_boiler_that_heats(
    world: World, whole: bool
) -> None:
    await world.vt_house()
    # one zone on and a threshold of two: the plugin's answer alone holds the boiler on
    await world.call("number", "set_value", entity_id=THRESHOLD, value=2)
    runtime = await world.plugin()
    await world.heat(ZONE_A, 30.0)
    await world.advance(300)
    asked = runtime.control.asked
    assert asked is not None
    assert (asked.thresholds, asked.answer) == (False, True)
    assert world.state(BOILER) == "on"
    decider = world.api.get_central_boiler_decider()
    recorder = Recorder(world)
    if whole:
        await world.reload_vt()
    else:
        assert await world.hass.config_entries.async_reload(world.entries[CENTRAL].entry_id)
        await world.hass.async_block_till_done()
    await world.advance(420)
    trace = recorder.stop()
    assert [state for _, state in boiler_states(trace) if state != "on"] == []
    assert world.state(BOILER) == "on"
    assert world.api.get_central_boiler_decider() is decider
    assert runtime.control.status is DeciderStatus.REGISTERED
    assert runtime.control.state is runtime_module.ControlState.ACTIVE


async def delayed_house(world: World, delay: int, **central: Any) -> None:
    """VT with this activation delay, its count threshold one, and the relay thermostat;
    ``central``: more of its central configuration."""
    await world.vt()
    await world.add(
        CENTRAL, {**central_data(), "central_boiler_activation_delay_sec": delay, **central}
    )
    await world.add(ZONE_A, zone_data("zone_a", True))
    await world.call("number", "set_value", entity_id=THRESHOLD, value=1)


def switched(trace: Trace, entity_id: str) -> list[tuple[float, str]]:
    """The entity's states with their times, in the order they came."""
    return [(item[1], item[3]) for item in trace if item[0] == "state" and item[2] == entity_id]


@pytest.mark.parametrize("delay", [90, 180])
async def test_vts_own_delay_is_counted_once(world: World, delay: int) -> None:
    """The plugin says "heat" with the open relay, and VT alone counts the valve's time: the boiler
    starts one delay after the relay went on, not two."""
    await delayed_house(world, delay)
    runtime = await world.plugin()
    await world.advance(60)
    recorder = Recorder(world)
    await world.heat(ZONE_A, 30.0)
    await world.advance(DEBOUNCE_S, step=1)
    assert runtime.command is True
    assert world.state(BOILER) == "off"  # answered "heat"; VT's delay runs
    await world.advance(delay + 60, step=1)
    trace = recorder.stop()
    [(opened, _)] = switched(trace, "input_boolean.test_zone_a_switch")
    [(started, state)] = boiler_states(trace)
    assert state == "on"
    assert delay <= started - opened <= delay + DEBOUNCE_S + 1


async def test_a_relay_off_and_on_in_vts_delay_begins_it_anew(world: World) -> None:
    """The relay goes off and on again within seconds, two thirds into VT's delay: VT is told "no
    heat" in between, and counts the whole delay from the second opening."""
    await delayed_house(world, 180)
    runtime = await world.plugin()
    await world.advance(60)
    recorder = Recorder(world)
    await world.heat(ZONE_A, 30.0)
    await world.advance(120, step=1)
    assert runtime.command is True
    await world.call("climate", "set_hvac_mode", entity_id="climate.zone_a", hvac_mode="off")
    await world.advance(3, step=1)
    await world.call("climate", "set_hvac_mode", entity_id="climate.zone_a", hvac_mode="heat")
    await world.advance(300, step=1)
    trace = recorder.stop()
    relay = switched(trace, "input_boolean.test_zone_a_switch")
    assert [state for _, state in relay] == ["on", "off", "on"]
    [(started, state)] = boiler_states(trace)
    assert state == "on"
    again = relay[2][0]
    assert 180 <= started - again <= 180 + 2 * DEBOUNCE_S + 1
    assert runtime.command is True


async def shut_and_open_while_the_boiler_is_away(world: World, since: float, begin: float) -> None:
    """VT's central configuration is unloaded at ``begin`` (seconds from ``since``), the zone is off
    from 5 to 25 s after, and the configuration is set up again 10 s later. VT keeps a start it
    still holds over all of it, and cannot be told "no heat"."""
    hass, central = world.hass, world.entries[CENTRAL].entry_id
    await world.until(since + begin)
    assert world.state(BOILER) == "off"
    assert await hass.config_entries.async_unload(central)
    await world.until(since + begin + 5)
    await world.call("climate", "set_hvac_mode", entity_id="climate.zone_a", hvac_mode="off")
    await world.until(since + begin + 25)
    await world.call("climate", "set_hvac_mode", entity_id="climate.zone_a", hvac_mode="heat")
    while world.clock() < since + begin + 34:
        await world.advance(1, step=1)
        assert world.state("input_boolean.test_zone_a_switch") == "on"
        assert world.runtime.control.state is runtime_module.ControlState.NOT_CONFIGURED
        assert world.runtime.command is False
    await world.until(since + begin + 35)
    assert await hass.config_entries.async_setup(central)
    await hass.async_block_till_done()


async def test_a_start_vt_began_again_never_meets_a_valve_that_has_shut_since(world: World) -> None:
    """VT cannot send its start, for the service is gone, and begins its delay a second time. The
    relay goes off and on while VT's central configuration is away: the boiler starts one whole
    delay after that, not at the end of the second one."""
    service = ("test", "start_boiler")

    async def start_boiler(_call: ServiceCall) -> None:
        await world.hass.services.async_call(
            "input_boolean", "turn_on", {"entity_id": BOILER}, blocking=True
        )

    world.hass.services.async_register(*service, start_boiler)
    await delayed_house(
        world, 180, central_boiler_activation_service=f"{BOILER}/{'.'.join(service)}"
    )
    runtime = await world.plugin()
    await world.advance(60)
    recorder, since = Recorder(world), world.clock()
    await world.heat(ZONE_A, 30.0)
    await world.until(since + 170)
    assert runtime.command is True
    world.hass.services.async_remove(*service)
    await world.until(since + 249)
    world.hass.services.async_register(*service, start_boiler)
    await shut_and_open_while_the_boiler_is_away(world, since, 250)
    await world.until(since + 540)
    trace = recorder.stop()
    [(started, state)] = boiler_states(trace)
    assert state == "on"
    again = switched(trace, "input_boolean.test_zone_a_switch")[2][0]
    assert again == pytest.approx(275, abs=1)
    assert 180 <= started - again <= 180 + 60
    assert runtime.command is True


async def test_a_start_older_than_the_plugin_never_meets_a_valve_that_has_shut_since(
    world: World,
) -> None:
    """The plugin starts again while VT's central configuration is away and a start still waits:
    VT has asked the new one nothing yet, and the relay has been off since that start began."""
    await delayed_house(world, 180)
    first = await world.plugin()
    await world.advance(60)
    recorder, since = Recorder(world), world.clock()
    await world.heat(ZONE_A, 30.0)
    await world.until(since + 100)
    assert first.command is True
    central = world.entries[CENTRAL].entry_id
    assert await world.hass.config_entries.async_unload(central)
    await world.until(since + 105)
    await world.call("climate", "set_hvac_mode", entity_id="climate.zone_a", hvac_mode="off")
    await world.until(since + 110)
    await first.async_stop()
    second = await world.plugin()
    await world.until(since + 125)
    await world.call("climate", "set_hvac_mode", entity_id="climate.zone_a", hvac_mode="heat")
    while world.clock() < since + 134:
        await world.advance(1, step=1)
        assert second.control.state is runtime_module.ControlState.NOT_CONFIGURED
        assert second.control.asked is None
        assert second.command is False
    await world.until(since + 135)
    assert await world.hass.config_entries.async_setup(central)
    await world.until(since + 390)
    trace = recorder.stop()
    [(started, state)] = boiler_states(trace)
    assert state == "on"
    again = switched(trace, "input_boolean.test_zone_a_switch")[2][0]
    assert again == pytest.approx(125, abs=1)
    assert 180 <= started - again <= 180 + 60
    assert second.command is True


async def test_a_start_that_waits_for_the_boiler_never_meets_a_valve_that_has_just_opened(
    world: World,
) -> None:
    """VT's delay ends while the boiler's switch is unavailable: VT keeps the start until it is
    back, over the reload of its central configuration too. The relay goes off meanwhile and on
    again minutes later: the boiler starts one whole delay after that, not with the reload."""
    await delayed_house(world, 60)
    runtime = await world.plugin()
    await world.advance(60)
    recorder, since = Recorder(world), world.clock()
    await world.heat(ZONE_A, 30.0)
    await world.until(since + 30)
    assert runtime.command is True
    world.hass.states.async_set(BOILER, "unavailable")
    central = world.entries[CENTRAL].entry_id
    await world.until(since + 70)
    assert await world.hass.config_entries.async_unload(central)
    await world.until(since + 75)
    await world.call("climate", "set_hvac_mode", entity_id="climate.zone_a", hvac_mode="off")
    await world.until(since + 200)
    world.hass.states.async_set(BOILER, "off")
    await world.until(since + 300)
    await world.call("climate", "set_hvac_mode", entity_id="climate.zone_a", hvac_mode="heat")
    await world.until(since + 305)
    assert runtime.control.state is runtime_module.ControlState.NOT_CONFIGURED
    assert runtime.command is False
    assert await world.hass.config_entries.async_setup(central)
    await world.until(since + 460)
    trace = recorder.stop()
    again = switched(trace, "input_boolean.test_zone_a_switch")[2][0]
    assert again == pytest.approx(300, abs=1)
    [(started, _)] = [item for item in boiler_states(trace) if item[1] == "on"]
    assert 60 <= started - again <= 60 + 60
    assert runtime.command is True


async def test_a_call_that_ends_within_vts_delay_never_starts_the_boiler(world: World) -> None:
    """The plugin's "no heat" while VT's delay runs ends the start, though the relay is still on and
    VT's threshold is met."""
    await delayed_house(world, 300)
    runtime = await world.plugin()
    await world.advance(60)
    recorder = Recorder(world)
    await world.heat(ZONE_A, 30.0)
    while runtime.command is not True:
        await world.advance(30)
    # the user takes the zone's right to call: the plugin's answer ends, the relay stays on
    runtime.apply_settings(Settings(zones=HELD_BACK))
    await world.advance(30)
    asked = runtime.control.asked
    assert asked is not None
    assert (asked.thresholds, asked.answer) == (True, False)
    await world.advance(600)
    assert [state for _, state in boiler_states(recorder.stop()) if state == "on"] == []
    # the threshold no longer met, so that VT starts no delay of its own once the plugin stops
    await world.call("climate", "set_hvac_mode", entity_id="climate.zone_a", hvac_mode="off")
    await world.advance(30)


# --- an older VT cannot ask: the decider is unsupported, VT decides as ever ------------------


async def test_an_older_vt_has_no_decider_so_the_plugin_is_unsupported_and_works_all_the_same(
    older_vt: None, world: World, caplog: pytest.LogCaptureFixture
) -> None:
    await world.vt_house()
    await world.heat(ZONE_A, 30.0)
    caplog.set_level(logging.DEBUG, logger=LOGGER)
    runtime = await world.plugin()
    await world.advance(300)
    assert runtime.control.status is DeciderStatus.UNSUPPORTED
    assert runtime.control.state is runtime_module.ControlState.UNSUPPORTED
    assert runtime.control.asked is None
    assert runtime.control.configured is None
    assert runtime.control.left_on is False
    assert world.api.get_central_boiler_decider() is None
    # the plugin's answer is still its own, for the entities
    assert runtime.command is True
    assert runtime.answer is Outcome.HEAT
    # VT's own thresholds decide, as without the plugin
    assert world.state(BOILER_SENSOR) == "on"
    assert world.state(BOILER) == "on"
    assert runtime.failed is False
    bad = [r for r in caplog.records if r.name.startswith(LOGGER) and r.levelno >= logging.ERROR]
    assert bad == []
    # the log says it once, with the version needed
    said = [
        r for r in caplog.records if r.name.startswith(LOGGER) and VT_REQUIRED in r.getMessage()
    ]
    assert [r.levelno for r in said] == [logging.WARNING]
    assert f"needs Versatile Thermostat {VT_REQUIRED} or newer" in said[0].getMessage()


async def test_an_older_vt_keeps_deciding_by_its_thresholds_while_the_plugin_says_the_opposite(
    older_vt: None,
    world: World,
) -> None:
    """The plugin's answer is its own and VT's boiler follows VT's own rule, the thresholds."""
    await world.vt_house()
    world.way = None
    runtime = await world.plugin()
    await world.advance(120)
    assert runtime.command is False
    assert world.state(BOILER) == "off"
    # no way of calling is chosen, so the plugin says "no heat"; VT's boiler follows VT's threshold
    await world.heat(ZONE_A, 30.0)
    await world.advance(120)
    assert world.state(BOILER) == "on"  # VT's own rule: one zone on, threshold one
    assert runtime.command is False
    # nor does a "heat" wait here for VT to take the "no heat": it never asks
    world.way = Way.TEMPERATURE
    runtime.apply_settings(world.chosen())
    assert runtime.command is True
    assert world.state(BOILER) == "on"


@pytest.mark.parametrize("mode", ["Stopped", "Cool only", "Frost protection"])
async def test_the_central_mode_is_never_read_the_zones_own_data_decide(
    world: World, mode: str
) -> None:
    await world.vt_house()
    await world.heat(ZONE_A, 30.0)
    await world.plugin()
    await world.advance(120)
    assert world.runtime.command is True
    await world.call("select", "select_option", entity_id=CENTRAL_MODE, option=mode)
    await world.advance(120)
    assert world.runtime.blind is False
    assert world.runtime.command is False  # VT turned the zone off or cooled it: nothing asks
    assert world.runtime.failed is False


# --- negative: what VT or the data get wrong ------------------------------------------------------


async def test_a_zone_whose_sensor_is_unavailable_for_a_while_still_counts(world: World) -> None:
    """F15: VT keeps the last value and its clock runs on; the plugin reads VT's clock, not the
    sensor's state, so a short silence changes nothing."""
    await world.vt_house()
    await world.heat(ZONE_A, 30.0)
    await world.plugin()
    await world.advance(120)
    assert world.runtime.command is True
    world.temps.pop(ZONE_A)
    world.hass.states.async_set("sensor.test_zone_a_temperature", "unavailable")
    await world.advance(120)
    assert world.zone(ZONE_A).problem is None
    assert world.runtime.command is True


async def test_all_sensors_silent_past_vts_safety_delay_give_no_heat_not_none(
    world: World,
) -> None:
    await world.vt_house()
    await world.heat(ZONE_A, 30.0)
    await world.plugin()
    await world.advance(120)
    assert world.runtime.command is True
    await world.advance(3900, report=False)  # past VT's 60 minutes: VT's safety mode
    assert world.zone(ZONE_A).problem in (Problem.STALE, Problem.SAFETY)
    assert world.runtime.blind is False
    assert world.runtime.command is False  # not None: the plugin works, nothing is known


async def own_delay_house(world: World, **delay: Any) -> None:
    """VT's central configuration and one thermostat of its own, whose safety delay is as given
    (a key left out is a thermostat with none)."""
    await world.vt()
    await world.add(CENTRAL, central_data())
    data = zone_data("zone_a", True)
    data.pop("safety_delay_min")
    data.update(delay)
    await world.add(ZONE_A, data)
    await world.call("number", "set_value", entity_id=THRESHOLD, value=1)


async def test_a_long_safety_delay_in_vt_is_trusted_as_long_as_it_is_and_no_longer(
    world: World,
) -> None:
    """VT's own value is the limit, uncut: 150 minutes of silence is fresh under a delay of 180
    (the plugin used to stop at two hours) and stale past it."""
    await own_delay_house(world, safety_delay_min=180)
    await world.heat(ZONE_A, 30.0)
    await world.plugin()
    await world.advance(120)
    assert world.runtime.command is True
    await world.advance(150 * 60, report=False)
    assert world.zone(ZONE_A).problem is None
    assert world.zone(ZONE_A).reading.delay_missing is False
    assert world.runtime.command is True
    await world.advance(45 * 60, report=False)
    assert world.zone(ZONE_A).problem in (Problem.STALE, Problem.SAFETY)
    assert world.runtime.command is False


async def test_a_short_safety_delay_in_vt_is_taken_as_it_is(world: World) -> None:
    await own_delay_house(world, safety_delay_min=10)
    await world.heat(ZONE_A, 30.0)
    await world.plugin()
    await world.advance(120)
    assert world.runtime.command is True
    await world.advance(15 * 60, report=False)
    assert world.zone(ZONE_A).problem in (Problem.STALE, Problem.SAFETY)
    assert world.runtime.command is False


async def test_a_thermostat_without_a_safety_delay_is_told_missing_and_judged_by_an_hour(
    world: World,
) -> None:
    """The reading says the delay is missing (the repair for the house hangs on it); the plugin
    judges the zone by its own hour, and nothing is decided on the missing value."""
    await own_delay_house(world)
    await world.heat(ZONE_A, 30.0)
    await world.plugin()
    await world.advance(120)
    assert world.zone(ZONE_A).reading.delay_missing is True
    assert world.runtime.command is True
    await world.advance(3300, report=False)
    assert world.zone(ZONE_A).problem is None
    assert world.runtime.command is True
    await world.advance(900, report=False)
    assert world.zone(ZONE_A).problem in (Problem.STALE, Problem.SAFETY)
    assert world.runtime.command is False


async def test_a_sensor_that_repeats_the_same_value_looks_old_after_the_safety_delay(
    world: World,
) -> None:
    """§10.2: VT's clock moves with the state's ``last_updated``, which the same value does not
    move; the zone stops asking, and the cure is in VT (its "last seen" entity)."""
    await world.vt_house()
    await world.heat(ZONE_A, 30.0)
    await world.plugin()
    await world.advance(120)
    assert world.runtime.command is True
    await world.advance(3900)  # the sensor reports 19.0 again and again
    assert world.zone(ZONE_A).problem in (Problem.STALE, Problem.SAFETY)
    assert world.runtime.command is False


async def test_a_counted_zone_vt_never_built_is_unknown_and_holds_the_others_back_not(
    world: World,
) -> None:
    """VT's entry flagged as counted whose climate was never created: unlinked, not ignored, but
    one unknown zone does not stop the house: the plugin is not blind."""
    await world.vt_house()
    broken = zone_data("zone_c", True)
    broken.pop("thermostat_type")
    await world.add("zone_c", broken)
    await world.heat(ZONE_A, 30.0)
    await world.plugin()
    await world.advance(120)
    assert sorted(links(world.hass)) == [ZONE_A, ZONE_B]
    assert world.zone("zone_c").linked is False
    assert world.zone("zone_c").problem is Problem.UNLINKED
    assert world.runtime.blind is False
    assert world.runtime.command is True


async def test_every_counted_zone_unloaded_by_vt_is_blind_the_answer_stands_then_vt_decides(
    world: World,
) -> None:
    await world.vt_house()
    await world.heat(ZONE_A, 30.0)
    await world.plugin()
    await world.advance(120)
    assert world.runtime.command is True
    old = links(world.hass)[ZONE_A]
    assert await world.hass.config_entries.async_unload(world.entries[ZONE_A].entry_id)
    await world.hass.async_block_till_done()
    await world.advance(30)
    assert ZONE_A not in links(world.hass)
    assert world.zone(ZONE_A).linked is False
    assert world.runtime.blind is True
    assert world.runtime.command is True  # the last answer stands for a while
    await world.advance(ANSWER_MAX_AGE_S)
    assert world.runtime.command is None
    assert await world.hass.config_entries.async_setup(world.entries[ZONE_A].entry_id)
    await world.hass.async_block_till_done()
    await world.advance(30)
    assert links(world.hass)[ZONE_A] is not old
    assert world.zone(ZONE_A).linked is True
    assert world.runtime.blind is False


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


async def test_an_older_vt_switches_its_boiler_the_same_with_and_without_the_plugin(
    older_vt: None, world: World, freezer: FrozenDateTimeFactory
) -> None:
    """The boiler's trace on an older VT is VT's own: the plugin's decider is unsupported there and
    changes nothing (the plan's "VT's boiler trace the same as without the plugin")."""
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
        assert beside.runtime.control.status is DeciderStatus.UNSUPPORTED
        assert sorted(links(other)) == [ZONE_A, ZONE_B]
        assert beside.api.list_feature_managers() == [MANAGER_NAME]
        for runtime in beside.runtimes:
            await runtime.async_stop()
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


# --- the "Heat unavailable" sensor's watch beside the real VT (plan K §9) -------------------------


async def test_with_an_older_vt_the_heat_watch_is_unknown_whatever_the_boiler_does(
    older_vt: None,
    world: World,
) -> None:
    """An older VT does not ask the plugin: nothing is known of when VT switched its boiler, so the
    sensor is unknown with its reason, through a whole day of VT's own switching."""
    await world.vt_house()
    await world.plugin()
    watch = world.watch()
    await world.advance(120)
    assert (watch.unavailable, watch.reason, watch.pump) == (
        None,
        HeatReason.NOT_KNOWN,
        Pump.NOT_SET,
    )
    await world.heat(ZONE_A, 30.0)
    seen: set[bool | None] = set()
    for _ in range(20):
        await world.advance(30)
        seen.add(watch.unavailable)
    assert world.state(BOILER) == "on"  # VT's own rule heats
    await world.call("climate", "set_hvac_mode", entity_id=f"climate.{ZONE_A}", hvac_mode="off")
    for _ in range(40):
        await world.advance(30)
        seen.add(watch.unavailable)
    assert world.state(BOILER) == "off"  # and stops, as without the plugin
    assert seen == {None}
    assert watch.reason is HeatReason.NOT_KNOWN
    assert watch.boiler is None
    assert watch.off_for_s is None
    assert world.runtime.control.status is DeciderStatus.UNSUPPORTED


async def test_with_an_older_vt_a_pump_is_still_read_and_the_sensor_stays_unknown(
    older_vt: None,
    world: World,
) -> None:
    await world.vt_house()
    await world.plugin(settings=Settings(heat=HeatParams(pump_entity_id=PUMP)))
    watch = world.watch()
    await world.advance(60)
    assert watch.pump is Pump.STOPPED
    await world.call("input_boolean", "turn_on", entity_id=PUMP)
    assert (watch.unavailable, watch.pump) == (None, Pump.RUNNING)
    await world.call("input_boolean", "turn_off", entity_id=PUMP)
    await world.advance(300)
    assert (watch.unavailable, watch.reason, watch.pump) == (
        None,
        HeatReason.NOT_KNOWN,
        Pump.STOPPED,
    )
    world.hass.states.async_set(PUMP, "unavailable")
    await world.advance(300)
    assert (watch.unavailable, watch.pump) == (None, Pump.UNREADABLE)


async def test_the_heat_watch_sends_nothing_to_vt_or_the_boiler(world: World) -> None:
    await world.vt_house()
    await world.heat(ZONE_A, 21.0)
    await world.advance(60)
    await world.plugin(settings=Settings(heat=HeatParams(pump_entity_id=PUMP)))
    world.watch()
    recorder = Recorder(world)
    await world.advance(600)
    await world.call("input_boolean", "turn_on", entity_id=PUMP)
    await world.advance(600)
    trace = recorder.stop()
    calls = [item for item in trace if item[0] == "call"]
    # the test's own call to the pump is the only one that is not VT's to its boiler and switches
    own = [item for item in calls if "test_pump" in item[4]]
    assert len(own) == 1
    others = [item for item in calls if item not in own]
    assert all(item[2] == "input_boolean" for item in others), others
    assert all("test_pump" not in item[4] for item in others)


async def test_an_older_vt_switches_its_boiler_the_same_with_the_heat_watch_beside(
    older_vt: None, world: World, freezer: FrozenDateTimeFactory
) -> None:
    """The trace of VT's boiler on an older VT is VT's own: the watch, with a pump that flickers,
    changes none of it."""
    await world.vt_house()
    without = await scenario(world)
    for entry in world.entries.values():
        assert await world.hass.config_entries.async_unload(entry.entry_id)
    await world.hass.async_block_till_done()
    reset_vtherm_api_class()

    async with another_home_assistant(freezer) as other:
        beside = World(other, freezer)
        await beside.inputs()
        await beside.vt_house()
        await beside.plugin(settings=Settings(heat=HeatParams(pump_entity_id=PUMP)))
        watch = beside.watch()
        await beside.advance(30)
        advance = beside.advance
        turns = 0

        async def flickering(seconds: float, step: float = 30.0, *, report: bool = True) -> None:
            """The pump's entity turns on and off before each move of the clock, as a pump does."""
            nonlocal turns
            turns += 1
            other.states.async_set(PUMP, "on" if turns % 2 else "off")
            await advance(seconds, step, report=report)

        beside.advance = flickering  # type: ignore[method-assign]
        with_watch = await scenario(beside)
        assert turns > 5
        assert watch.unavailable is None
        watch.async_stop()
        for runtime in beside.runtimes:
            await runtime.async_stop()
    assert boiler_states(with_watch) == boiler_states(without)
    assert unordered(with_watch) == unordered(without)


# --- reloads and letting go ------------------------------------------------------------------


async def test_vts_reload_removes_the_links_and_brings_them_back_without_a_duplicate(
    world: World,
) -> None:
    await world.vt_house()
    await world.heat(ZONE_A, 21.0)
    await world.plugin()
    await world.advance(300)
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


async def test_while_vt_reloads_the_plugin_is_blind_and_the_answer_stands_for_a_while(
    world: World,
) -> None:
    """VT's thermostats gone for a moment (a reload's middle): the last answer stands."""
    await world.vt_house()
    await world.heat(ZONE_A, 30.0)
    await world.plugin()
    await world.advance(120)
    assert world.runtime.command is True
    for entry_id in (ZONE_A, ZONE_B):
        assert await world.hass.config_entries.async_unload(world.entries[entry_id].entry_id)
    await world.hass.async_block_till_done()
    await world.advance(30)
    assert len(links(world.hass)) == 0
    assert world.runtime.blind is True
    assert world.runtime.command is True
    await world.advance(ANSWER_MAX_AGE_S)
    assert world.runtime.command is None


async def test_the_plugins_reload_keeps_the_links_and_registers_again_without_a_duplicate(
    world: World,
) -> None:
    await world.vt_house()
    first = await world.plugin()
    await world.advance(30)
    before = dict(links(world.hass))
    api = world.api
    assert api.get_feature_manager(MANAGER_NAME) is not None
    await first.async_stop()
    assert api.get_feature_manager(MANAGER_NAME) is None
    await world.plugin()
    await world.advance(30)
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


async def test_a_plugin_started_again_counts_a_zone_with_an_open_valve_at_once(
    world: World,
) -> None:
    """Re-enabling: a new runtime, one first reading per zone: VT's valve is open now, so the zone
    asks at once, and "heat" follows as soon as VT has taken the first "no heat"."""
    await world.vt_house()
    await world.heat(ZONE_A, 30.0)
    first = await world.plugin()
    await world.advance(120)
    assert first.command is True
    await first.async_stop()
    assert first.command is None
    second = await world.plugin()
    assert world.snap.decision.zones[ZONE_A].role is Role.CALLS
    assert second.command is False
    await world.advance(30)
    assert second.command is True
    assert world.state(BOILER) == "on"


async def test_with_the_plugin_unloaded_vt_keeps_switching_its_boiler(world: World) -> None:
    await world.vt_house()
    runtime = await world.plugin()
    await world.heat(ZONE_A, 21.0)
    await world.advance(300)
    assert world.state(BOILER) == "on"
    await runtime.async_stop()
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


async def test_unticking_the_counted_thermostat_leaves_no_zone_counted_and_no_heat(
    world: World,
) -> None:
    await world.vt_house()
    await world.heat(ZONE_A, 30.0)
    await world.plugin()
    await world.advance(120)
    assert [z.unique_id for z in world.snap.zones] == [ZONE_A]
    assert world.runtime.command is True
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
    assert world.runtime.command is False  # no counted zone: no heat, not none


# --- a thermostat over a climate whose valve VT drives (VT's issue 2322) ---------------------
#
# VT 14.0.0: such a thermostat is "active" while its valve reports open, whatever its climate
# reports and also where that climate is off. VT 13.1.0 asked the climate too: a head that
# reported idle with its valve held open made ``is_device_active`` False, and the plugin reads
# VT's own ``hvac_action`` there, which follows the valve (``tests/test_zones.py`` holds both).
# The test is the device: it sets the states of the head and of its valve; VT's commands to them
# are not obeyed.


async def trv_house(world: World, **device: Any) -> None:
    """VT, its central boiler, the counted relay thermostat (off) and a counted thermostat over a
    head with a valve, in a cold room asked for 21 degrees."""
    await world.vt()
    await world.add(CENTRAL, central_data())
    await world.call("number", "set_value", entity_id=THRESHOLD, value=1)
    world.temp(ZONE_T, "15.0")
    await world.add_trv(**device)
    await world.heat(ZONE_T, 21.0)
    world.trv(**device)  # VT's commands to the head are not obeyed: it reports what the test says


def vt_view(world: World) -> Any:
    return links(world.hass)[ZONE_T].runtime


async def test_vt_calls_a_head_that_reports_idle_with_its_valve_open_active_and_heating(
    world: World,
) -> None:
    """The fact the rule rests on, as VT 14.0.0 has it: active by the valve, no valve diagnostics, a
    head that is on, and an action of "heating" that follows the valve."""
    await trv_house(world, action="idle", opening=100)
    await world.plugin()
    await world.advance(60)
    thermostat = vt_view(world)
    assert thermostat.is_device_active is True
    assert thermostat.valve_diagnostics == ()
    assert thermostat.hvac_action == "heating"
    assert [str(u.observed_hvac_mode) for u in thermostat.underlying_diagnostics] == ["heat"]


async def test_the_zone_is_open_and_the_plugin_answers_heat_for_a_cold_room_with_such_a_head(
    world: World,
) -> None:
    await trv_house(world, action="idle", opening=100)
    runtime = await world.plugin()
    await world.advance(120)
    assert world.zone(ZONE_T).problem is None
    assert world.zone(ZONE_T).reading.given.opening is True
    assert runtime.command is True
    assert runtime.answer is Outcome.HEAT


async def test_the_valve_closed_the_zone_is_closed_and_there_is_no_heat(world: World) -> None:
    await trv_house(world, action="idle", opening=100)
    runtime = await world.plugin()
    await world.advance(120)
    assert runtime.command is True
    world.trv(action="idle", opening=0)  # the valve closes
    await world.advance(900)
    thermostat = vt_view(world)
    assert thermostat.is_device_active is False
    assert thermostat.hvac_action != "heating"
    assert world.zone(ZONE_T).problem is None  # known and closed, not unknown
    assert world.zone(ZONE_T).reading.given.opening is False
    assert runtime.command is False


async def test_a_head_that_is_off_is_closed_though_vt_calls_it_active_by_its_valve(
    world: World,
) -> None:
    """The valve's report alone makes the thermostat active; the boiler must not start for a head
    that is off, and must once the head is on again."""
    await trv_house(world, mode="off", action="off", opening=100)
    runtime = await world.plugin()
    await world.advance(900)
    assert vt_view(world).is_device_active is True
    assert [str(u.observed_hvac_mode) for u in vt_view(world).underlying_diagnostics] == ["off"]
    assert world.zone(ZONE_T).problem is None  # known and closed, not unknown
    assert world.zone(ZONE_T).reading.given.opening is False
    assert world.zone(ZONE_T).reading.heads_off is True
    assert runtime.command is False
    assert world.state(BOILER) == "off"
    world.trv(mode="heat", action="idle", opening=100)
    await world.advance(120)
    assert world.zone(ZONE_T).reading.given.opening is True
    assert runtime.command is True
    assert world.state(BOILER) == "on"


async def test_a_head_switched_off_in_the_call_stops_the_boiler_and_is_named(world: World) -> None:
    """Only the head, while the boiler runs for its zone; its valve goes on reporting open."""
    await trv_house(world, action="idle", opening=100)
    runtime = await world.plugin()
    await world.advance(120)
    assert runtime.command is True
    world.trv(mode="off", action="off", opening=100)
    await world.advance(60)
    assert vt_view(world).is_device_active is True
    assert world.snap.decision.zones[ZONE_T].role is Role.HEAD_OFF
    assert runtime.command is False
    assert world.state(BOILER) == "off"
    world.trv(mode="heat", action="idle", opening=100)
    await world.advance(120)
    assert world.snap.decision.zones[ZONE_T].role is Role.CALLS
    assert runtime.command is True


async def test_a_head_that_gets_lost_in_the_call_stops_the_boiler_after_the_gap_and_says_so(
    world: World,
) -> None:
    """Unavailable while the boiler runs for its zone; its valve goes on reporting open."""
    await trv_house(world, action="idle", opening=100)
    runtime = await world.plugin()
    await world.advance(120)
    assert runtime.command is True
    world.trv(mode="unavailable", action=None, opening=100)
    await world.advance(60)  # a short gap: the zone calls on
    assert world.snap.decision.zones[ZONE_T].role is Role.CALLS
    assert runtime.command is True
    await world.advance(90)
    assert world.snap.decision.reason is HouseReason.OPENING_UNKNOWN
    assert world.snap.decision.zones[ZONE_T].role is Role.OPENING_UNKNOWN
    assert runtime.command is False
    assert world.state(BOILER) == "off"
    await world.advance(600)  # out of the call by now: it says the same
    assert world.snap.decision.zones[ZONE_T].role is Role.OPENING_UNKNOWN
    world.trv(mode="heat", action="idle", opening=100)
    await world.advance(120)
    assert world.snap.decision.zones[ZONE_T].role is Role.CALLS
    assert runtime.command is True


async def test_a_head_that_is_unavailable_is_unknown_though_its_valve_reports_open(
    world: World,
) -> None:
    await trv_house(world, action="idle", opening=100)
    world.trv(mode="unavailable", action=None, opening=100)
    runtime = await world.plugin()
    await world.advance(120)
    assert vt_view(world).is_device_active is True
    assert world.zone(ZONE_T).reading.given.opening is None
    assert runtime.command is not True
    assert world.state(BOILER) == "off"
    world.trv(mode="heat", action="idle", opening=100)
    await world.advance(120)
    assert world.zone(ZONE_T).reading.given.opening is True
    assert runtime.command is True


async def test_a_head_that_reports_heating_is_open_as_vt_says_it(world: World) -> None:
    await trv_house(world, action="heating", opening=100)
    runtime = await world.plugin()
    await world.advance(120)
    assert vt_view(world).is_device_active is True
    assert world.zone(ZONE_T).reading.given.opening is True
    assert runtime.command is True


# --- the thresholds' button against VT's own number ------------------------------------------


def power_threshold_entity(world: World) -> str:
    entity_id = er.async_get(world.hass).async_get_entity_id(
        "number", VT, "boiler_power_activation_threshold"
    )
    assert entity_id is not None
    return entity_id


async def both_thresholds(world: World, count: float, power: float) -> None:
    await world.call("number", "set_value", entity_id=THRESHOLD, value=count)
    await world.call("number", "set_value", entity_id=power_threshold_entity(world), value=power)


async def test_the_button_sets_vts_own_number_to_one_and_vt_then_heats(world: World) -> None:
    await world.vt_house()
    await both_thresholds(world, 0, 0)
    await world.heat(ZONE_A, 30.0)
    await world.advance(120)
    central = read_central(world.hass)
    assert central.count_threshold == 0.0
    assert central.power_threshold == 0.0
    assert world.state(BOILER) == "off"  # both zero: VT's thresholds never heat
    result = await set_count_threshold(world.hass)
    assert result is ThresholdResult.DONE
    assert float(world.state(THRESHOLD)) == 1.0  # VT's own number reads it
    assert read_central(world.hass).count_threshold == 1.0
    await world.advance(120)
    assert world.state(BOILER) == "on"  # VT's own rule, with the number as VT holds it


@pytest.mark.parametrize(
    ("count", "power"),
    [(2, 0), (0, 500)],
    ids=["count-set", "power-set"],
)
async def test_the_button_leaves_a_threshold_that_is_set_alone(
    world: World, count: float, power: float
) -> None:
    await world.vt_house()
    await both_thresholds(world, count, power)
    await world.advance(30)
    result = await set_count_threshold(world.hass)
    assert result is ThresholdResult.NOT_ZERO
    assert float(world.state(THRESHOLD)) == float(count)
    assert float(world.state(power_threshold_entity(world))) == float(power)


async def test_the_button_changes_nothing_else_in_vt(world: World) -> None:
    await world.vt_house()
    await both_thresholds(world, 0, 0)
    before = {
        e.entry_id: (dict(e.data), dict(e.options))
        for e in world.hass.config_entries.async_entries(VT)
    }
    calls: list[Event] = []

    @callback
    def record(event: Event) -> None:
        calls.append(event)

    world.hass.bus.async_listen(EVENT_CALL_SERVICE, record)
    assert await set_count_threshold(world.hass) is ThresholdResult.DONE
    await world.hass.async_block_till_done()
    assert [(c.data["domain"], c.data["service"]) for c in calls] == [("number", "set_value")]
    assert {
        e.entry_id: (dict(e.data), dict(e.options))
        for e in world.hass.config_entries.async_entries(VT)
    } == before


# --- by power: VT's own power threshold, and only the valves that are open --------------------

FULL_W = {"device_power": 1000, "power_unit": "w"}
"""A thermostat's power, in the words VT stores."""


async def percent_house(
    world: World, threshold: float, *, central: dict[str, Any] | None = None
) -> None:
    """VT with one counted relay thermostat of 1000 W that calls by power; VT's threshold of
    active devices is off, its power threshold as given, in the unit its number has."""
    world.way = Way.PERCENT
    await world.vt()
    await world.add(CENTRAL, central_data() | (central or {}))
    await world.add(ZONE_A, zone_data("zone_a", True) | FULL_W)
    await both_thresholds(world, 0, threshold)


@pytest.mark.parametrize(
    ("central", "unit", "above", "reached"),
    [({}, "W", 1001, 1000), ({"power_unit": "kw"}, "kW", 1.1, 1.0)],
    ids=["watts", "kilowatts"],
)
async def test_a_zone_by_power_starts_the_boiler_at_vts_own_power_threshold(
    world: World, central: dict[str, Any], unit: str, above: float, reached: float
) -> None:
    """VT's number is changed while everything runs: it counts at once, nothing is reloaded."""
    await percent_house(world, above, central=central)
    number = power_threshold_entity(world)
    assert world.attrs(number)["unit_of_measurement"] == unit
    runtime = await world.plugin()
    await world.heat(ZONE_A, 30.0)  # far above the room: VT's duty is full, all of its 1000 W
    await world.advance(120)
    share = world.snap.decision.zones[ZONE_A]
    assert world.state("input_boolean.test_zone_a_switch") == "on"
    assert world.zone(ZONE_A).power_w == 1000.0
    assert 0.9 < share.part < 1.0
    assert share.asked_w == world.snap.decision.asked_w
    assert 900.0 < world.snap.decision.asked_w <= 1000.0
    assert world.snap.decision.shortage_fill is None  # no zone by temperature
    assert world.snap.decision.reason is HouseReason.BELOW_LIMIT
    assert runtime.command is False
    assert world.state(BOILER) == "off"
    await world.call("number", "set_value", entity_id=number, value=reached)
    await world.advance(60)
    assert read_central(world.hass).power_threshold_w == 1000.0
    assert world.snap.threshold_w == 1000.0
    assert world.snap.decision.zones[ZONE_A].part == pytest.approx(1.0)
    assert runtime.command is True
    assert world.state(BOILER) == "on"
    assert world.runtime is runtime
    assert runtime.failed is False


HOME_POWER = "sensor.test_home_power"
AUTO_UNIT = {"power_sensor_entity_id": HOME_POWER, "power_unit": "auto"}
"""VT's central configuration with the home's power sensor, VT's unit left to follow it."""


def home_power(world: World) -> None:
    """The home's power sensor reports, in kW."""
    world.hass.states.async_set(HOME_POWER, "2.4", {"unit_of_measurement": "kW"})


def shown_threshold(world: World) -> tuple[float, str]:
    """VT's own number for its power threshold, as the user sees it."""
    number = power_threshold_entity(world)
    return float(world.state(number)), world.attrs(number)["unit_of_measurement"]


async def second_kilowatt(world: World) -> None:
    """Another counted thermostat of 1000 W, off: with it the zones have 2000 W."""
    await world.add(ZONE_B, zone_data("zone_b", True) | FULL_W)


@pytest.mark.parametrize("reach", [False, True], ids=["zones-under-it", "zones-over-it"])
async def test_the_homes_power_sensor_gone_makes_no_lower_threshold_of_vts_number(
    world: World, reach: bool
) -> None:
    """VT's number follows the unit of the sensor and is not converted: 1.5 kW becomes 1.5 W while
    the sensor is missing. The zone asks for some 260 W: many times 1.5 W, far under 1500 W."""
    home_power(world)
    await percent_house(world, 1.5, central=AUTO_UNIT)
    if reach:
        await second_kilowatt(world)
    assert shown_threshold(world) == (1.5, "kW")
    runtime = await world.plugin()
    await world.heat(ZONE_A, 19.2)
    await world.advance(60)
    assert world.snap.threshold_w == 1500.0
    world.hass.states.async_remove(HOME_POWER)
    asked: list[float] = []
    for _ in range(20):
        await world.advance(30)
        asked.append(world.snap.decision.zones[ZONE_A].part)
        assert runtime.command is False
        assert world.state(BOILER) == "off"
    assert shown_threshold(world) == (1.5, "W")  # the fact the rule rests on
    assert read_central(world.hass).power_threshold_w == 1.5
    assert world.snap.threshold_w == 1500.0
    assert 0.1 < max(asked) < 0.3  # it did ask, with its valve open
    home_power(world)
    await world.advance(60)
    assert shown_threshold(world) == (1.5, "kW")
    assert (world.snap.threshold_w, runtime.command) == (1500.0, False)
    world.hass.states.async_remove(HOME_POWER)
    await world.advance(60)
    number = power_threshold_entity(world)
    await world.call("number", "set_value", entity_id=number, value=200)  # the user's, in W
    burned = set()
    for _ in range(12):  # a whole cycle of its relay: the boiler rests while that is off
        await world.advance(30)
        burned.add((runtime.command, world.state(BOILER)))
    assert world.snap.threshold_w == 200.0
    assert (True, "on") in burned
    assert runtime.failed is False


async def test_a_start_while_the_homes_power_sensor_is_missing_heals_once_it_is_back(
    world: World,
) -> None:
    """The plugin starts while VT shows 1.5 kW as 1.5 W and can know no better; the sensor back,
    VT shows 1.5 kW, which the zones' 2000 W can reach: a small request starts nothing then."""
    home_power(world)
    await percent_house(world, 1.5, central=AUTO_UNIT)
    await second_kilowatt(world)
    world.hass.states.async_remove(HOME_POWER)
    await world.advance(60)
    assert shown_threshold(world) == (1.5, "W")
    runtime = await world.plugin()
    await world.advance(60)
    assert world.snap.threshold_w == 1.5
    home_power(world)
    await world.advance(60)
    assert shown_threshold(world) == (1.5, "kW")
    assert world.snap.threshold_w == 1500.0
    await world.heat(ZONE_A, 19.2)  # some 260 W
    asked: list[float] = []
    for present in (True, False):
        if not present:
            world.hass.states.async_remove(HOME_POWER)
        for _ in range(12):
            await world.advance(30)
            asked.append(world.snap.decision.zones[ZONE_A].part)
            assert world.snap.threshold_w == 1500.0
            assert runtime.command is False
            assert world.state(BOILER) == "off"
    assert 0.1 < max(asked) < 0.3  # it did ask, with its valve open
    assert runtime.failed is False


async def test_the_homes_power_sensor_come_later_makes_no_higher_threshold_of_vts_number(
    world: World,
) -> None:
    """The other way round: 900 W, set while the sensor was not there, becomes 900 kW."""
    await percent_house(world, 900, central=AUTO_UNIT)
    assert shown_threshold(world) == (900.0, "W")
    runtime = await world.plugin()
    await world.advance(60)
    home_power(world)
    await world.advance(60)
    assert shown_threshold(world) == (900.0, "kW")
    assert world.snap.threshold_w == 900.0
    assert runtime.command is False
    await world.heat(ZONE_A, 30.0)  # all of its 1000 W
    await world.advance(120)
    assert world.snap.decision.zones[ZONE_A].part == pytest.approx(1000.0 / 900.0)
    assert runtime.command is True
    assert world.state(BOILER) == "on"


async def test_what_counts_by_power_is_the_share_of_the_power_vt_asks_for(
    world: World,
) -> None:
    """VT asks for 45.5 % of 1000 W: under a threshold of 500 W, over one of 400 W."""
    await percent_house(world, 500)
    world.temp(ZONE_A, "20.0")
    runtime = await world.plugin()
    await world.advance(60)
    await world.heat(ZONE_A, 20.5)
    await world.advance(30)
    assert world.state("input_boolean.test_zone_a_switch") == "on"
    assert world.snap.decision.zones[ZONE_A].part == pytest.approx(0.91, abs=0.02)
    assert runtime.command is False
    assert world.state(BOILER) == "off"
    await world.call("number", "set_value", entity_id=power_threshold_entity(world), value=400)
    await world.advance(30)
    assert world.state("input_boolean.test_zone_a_switch") == "on"
    assert world.snap.decision.zones[ZONE_A].part == pytest.approx(1.14, abs=0.02)
    assert runtime.command is True
    assert world.state(BOILER) == "on"


async def test_a_zone_by_power_with_its_valve_shut_starts_nothing_until_it_opens(
    world: World,
) -> None:
    """The head's valve reports 0 while VT asks for all of its power: many times over VT's
    threshold, and still no call."""
    world.way = Way.PERCENT
    await world.vt()
    await world.add(CENTRAL, central_data())
    await both_thresholds(world, 0, 100)
    world.temp(ZONE_T, "15.0")
    world.trv(action="idle", opening=0)
    await world.add(ZONE_T, trv_data() | FULL_W)
    await world.heat(ZONE_T, 21.0)
    world.trv(action="idle", opening=0)  # VT's commands to the head are not obeyed
    runtime = await world.plugin()
    await world.advance(300)
    given = world.zone(ZONE_T).reading.given
    assert given.opening is False
    assert given.demand is not None
    assert given.demand * 1000.0 > 100.0
    assert world.snap.decision.zones[ZONE_T].part == 0.0
    assert runtime.command is False
    assert world.state(BOILER) == "off"
    world.trv(action="idle", opening=100)
    await world.advance(120)
    assert world.zone(ZONE_T).reading.given.opening is True
    assert runtime.command is True
    assert world.state(BOILER) == "on"


async def test_with_vts_power_threshold_off_only_watts_given_start_the_boiler(
    world: World,
) -> None:
    await percent_house(world, 0)
    runtime = await world.plugin()
    await world.heat(ZONE_A, 30.0)
    await world.advance(120)
    assert world.snap.decision.zones[ZONE_A].role is Role.NO_POWER
    assert runtime.command is False
    assert world.state(BOILER) == "off"
    given = ZoneSettings(way=Way.PERCENT, own=300.0)
    runtime.apply_settings(world.chosen(Settings(zones={ZONE_A: given})))
    await world.advance(60)
    assert world.snap.decision.zones[ZONE_A].role is Role.CALLS
    assert runtime.command is True
    assert world.state(BOILER) == "on"


# --- a zone that may not call the boiler alone, beside the real VT --------------------------------


@pytest.mark.parametrize("target", [20.5, 22.0])
async def test_a_zone_that_may_not_call_alone_does_not_however_cold(
    world: World, target: float
) -> None:
    """A room of 19.0, 1.5 and 3 K short: VT's duty is high, and the zone is held back."""
    await world.vt_house()
    await world.heat(ZONE_A, target)
    runtime = await world.plugin(settings=Settings(zones=HELD_BACK))
    await world.advance(1800)
    share = world.snap.decision.zones[ZONE_A]
    assert world.zone(ZONE_A).settings.may_call is False
    assert share.value == pytest.approx(target - 19.0)  # it asks; its setting holds it back
    assert (share.part, share.member) == (0.0, None)
    assert world.snap.decision.outcome is Outcome.IDLE
    assert world.snap.decision.reason is HouseReason.NOT_ALONE
    assert runtime.command is False
    assert world.state(BOILER) == "off"
    assert runtime.failed is False


async def test_an_older_vt_still_decides_by_its_thresholds_whatever_the_setting_says(
    older_vt: None,
    world: World,
) -> None:
    """VT cannot ask the plugin: the setting does nothing to VT's boiler, as the guide says."""
    await world.vt_house()
    await world.heat(ZONE_A, 20.5)
    runtime = await world.plugin(settings=Settings(zones=HELD_BACK))
    await world.advance(300)
    assert runtime.control.status is DeciderStatus.UNSUPPORTED
    assert world.api.get_central_boiler_decider() is None
    assert world.state(BOILER) == "on"  # VT's own rule: one zone on, threshold one
    assert world.state(BOILER_SENSOR) == "on"


async def test_the_zone_calls_at_once_when_it_may_again(world: World) -> None:
    await world.vt_house()
    await world.heat(ZONE_A, 20.5)
    runtime = await world.plugin(settings=Settings(zones=HELD_BACK))
    await world.advance(300)
    assert runtime.command is False
    await world.advance(300)
    assert world.state("input_boolean.test_zone_a_switch") == "on"
    runtime.apply_settings(world.chosen())
    assert world.zone(ZONE_A).settings.may_call is True
    assert world.snap.decision.outcome is Outcome.HEAT
    assert runtime.command is True


async def test_settings_for_an_id_that_is_no_thermostat_of_vt_change_nothing(world: World) -> None:
    """Mixed up: a stale option naming a thermostat VT no longer has holds nobody back."""
    await world.vt_house()
    await world.heat(ZONE_A, 20.5)
    held = ZoneSettings(way=Way.TEMPERATURE, may_call=False)
    runtime = await world.plugin(settings=Settings(zones={"gone": held, ZONE_B: held}))
    await world.advance(300)
    assert world.zone(ZONE_A).settings.may_call is True
    assert set(world.snap.decision.zones) == {ZONE_A}
    assert world.snap.decision.outcome is Outcome.HEAT
    assert runtime.command is True


# --- what a thermostat's entry says of it, against VT's own classes ---------------------------


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({}, True),
        (
            {
                "thermostat_type": "thermostat_over_valve",
                "underlying_entity_ids": [TRV_VALVE],
            },
            True,
        ),
        ({**trv_data(), "name": "Zone A"}, True),
        (
            {
                "thermostat_type": "thermostat_over_climate",
                "underlying_entity_ids": [TRV],
                "auto_regulation_mode": "auto_regulation_none",
            },
            False,
        ),
        (
            {
                "thermostat_type": "thermostat_over_climate",
                "underlying_entity_ids": [TRV],
                "auto_regulation_mode": "auto_regulation_light",
                "auto_regulation_dtemp": 0.5,
                "auto_regulation_periode_min": 5,
            },
            False,
        ),
    ],
    ids=["relay", "valve", "head-with-its-valve", "head", "head-regulated"],
)
async def test_whether_a_zone_has_a_percentage_is_what_vts_own_class_says(
    world: World, changes: dict[str, Any], expected: bool
) -> None:
    """The entry is read before VT has built the thermostat; both must say the same."""
    await world.vt()
    world.trv()
    await world.add(CENTRAL, central_data())
    await world.plugin()
    await world.add(ZONE_A, {**zone_data("zone_a", True), **changes})
    await world.advance(30)
    [zone] = [zone for zone in vt_zones(world.hass) if zone.unique_id == ZONE_A]
    assert zone.has_percent is expected
    assert links(world.hass)[ZONE_A].runtime.has_prop is expected
    assert world.zone(ZONE_A).has_percent is expected


# --- the heating held off ------------------------------------------------------------------------

HOLD = "binary_sensor.boiler_hold"


async def held_house(world: World, delay: int) -> ZbdRuntime:
    """``delayed_house`` with the plugin following the entity that holds the heating off."""
    await delayed_house(world, delay)
    world.hass.states.async_set(HOLD, "off")
    runtime = await world.plugin(settings=Settings(held_off=HeldOffParams(entity_id=HOLD)))
    await world.advance(60)
    return runtime


async def test_vts_boiler_goes_off_with_the_entity_and_on_again_after_vts_whole_delay(
    world: World,
) -> None:
    runtime = await held_house(world, 90)
    recorder = Recorder(world)
    await world.heat(ZONE_A, 30.0)
    await world.advance(180, step=1)
    assert world.state(BOILER) == "on"
    world.hass.states.async_set(HOLD, "on")
    await world.advance(DEBOUNCE_S + 60, step=1)
    assert (world.state(BOILER), runtime.command) == ("off", False)
    assert world.snap.decision.reason is HouseReason.HELD_OFF
    released = (dt_util.utcnow() - recorder.start).total_seconds()
    world.hass.states.async_set(HOLD, "off")
    await world.advance(180, step=1)
    states = boiler_states(recorder.stop())
    assert [state for _, state in states] == ["on", "off", "on"]
    assert 90 <= states[-1][0] - released <= 90 + 2 * DEBOUNCE_S + 1


async def test_a_hold_during_vts_delay_cancels_the_start(world: World) -> None:
    runtime = await held_house(world, 180)
    recorder = Recorder(world)
    await world.heat(ZONE_A, 30.0)
    await world.advance(120, step=1)
    assert runtime.command is True
    world.hass.states.async_set(HOLD, "on")
    await world.advance(600, step=5)
    assert runtime.command is False
    assert boiler_states(recorder.stop()) == []
    # the threshold no longer met, so that VT starts no delay of its own once the plugin stops
    await world.call("climate", "set_hvac_mode", entity_id="climate.zone_a", hvac_mode="off")
    await world.advance(30)
