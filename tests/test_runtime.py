"""The house's loop: start, evaluations, events, the house gate, the log, robustness, the totals'
storage, unload, settings.

Written from plan-0.1 item E1 (§5, §6.5, §6.6, §8.4), not from the code. VT is stood in for by fakes
(``tests/vt_fakes.py``): a fake API the plugin registers its feature manager with, fake runtimes
the test links through VT's factory, and Home Assistant's registry, entries and states dressed as
VT's would be. The clock is frozen and moved by the test. Observing only: nothing is sent to VT or
the boiler; every failure answers "VT decides"; no exception goes into VT.
"""

from __future__ import annotations

import logging
import math
from dataclasses import replace
from datetime import timedelta
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntries, ConfigEntryState
from homeassistant.const import (
    EVENT_CALL_SERVICE,
    EVENT_COMPONENT_LOADED,
    EVENT_HOMEASSISTANT_FINAL_WRITE,
    MATCH_ALL,
)
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from custom_components.vtherm_fine_grained_demand import runtime as runtime_module
from custom_components.vtherm_fine_grained_demand.const import DOMAIN
from custom_components.vtherm_fine_grained_demand.core.compare import Agreement
from custom_components.vtherm_fine_grained_demand.core.house import (
    HouseReason,
    Outcome,
    Role,
)
from custom_components.vtherm_fine_grained_demand.core.params import (
    CheckParams,
    HouseParams,
    ReadingParams,
    ZoneParams,
)
from custom_components.vtherm_fine_grained_demand.core.reading import Problem
from custom_components.vtherm_fine_grained_demand.core.zone import Block
from custom_components.vtherm_fine_grained_demand.runtime import (
    DEBOUNCE_S,
    SAVE_DELAY_S,
    STORE_KEY,
    STORE_VERSION,
    TICK,
    FgdRuntime,
    Settings,
    Snapshot,
    ZoneView,
)
from custom_components.vtherm_fine_grained_demand.vt_boundary import BoilerState
from custom_components.vtherm_fine_grained_demand.zones import (
    MANAGER_NAME,
    NOTIFY_KEY,
    Registration,
    links,
)
from tests.vt_fakes import (
    VT_DOMAIN,
    Counter,
    FakeApi,
    FakeRuntime,
    FakeValve,
    add_vt_entry,
    climate_entity,
    loop_errors,
    reset_vtherm_api_class,
    set_state,
    store_api,
)

LOGGER = "custom_components.vtherm_fine_grained_demand"
BOILER = "binary_sensor.test_central_boiler"
SELECT = "select.test_central_mode"


@pytest.fixture(autouse=True)
def _fresh_vt_api_class() -> Any:
    reset_vtherm_api_class()
    yield
    reset_vtherm_api_class()


# --- the house the tests stand up -----------------------------------------------------------------


class Home:
    """VT's side of a house, as fakes: an API, zones with their entries, runtimes and states, a
    boiler sensor and a central-mode select; and the plugin's runtime beside them."""

    def __init__(self, hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
        self.hass = hass
        self.freezer = freezer
        self.api = FakeApi()
        self.fakes: dict[str, FakeRuntime] = {}
        self.runtimes: list[FgdRuntime] = []
        self.entry = MockConfigEntry(domain=DOMAIN, data={})
        self.entry.add_to_hass(hass)

    # VT's side

    def vt(self) -> None:
        """VT is loaded and has stored its API."""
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
        data: dict[str, Any] | None = None,
        **values: Any,
    ) -> FakeRuntime:
        add_vt_entry(self.hass, uid, counted=counted, title=title or f"Zone {uid}", data=data)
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
        """VT builds the thermostat's feature manager through the registered factory."""
        factory = self.api.registered[-1]
        return factory.create(self.fakes[uid])

    def refresh_sensors(self) -> None:
        """Every temperature sensor reports again (the same value): ``last_reported`` moves."""
        for uid in self.fakes:
            sensor = f"sensor.test_temp_{uid}"
            state = self.hass.states.get(sensor)
            if state is not None and state.state in ("unknown", "unavailable"):
                continue  # a sensor the test made unavailable stays so
            set_state(self.hass, sensor, "19.5")

    def add_boiler(self, state: str | None = "off") -> None:
        er.async_get(self.hass).async_get_or_create(
            "binary_sensor",
            VT_DOMAIN,
            "central_boiler_state",
            suggested_object_id="test_central_boiler",
        )
        if state is not None:
            set_state(self.hass, BOILER, state)

    def add_select(self, state: str | None = "Auto") -> None:
        er.async_get(self.hass).async_get_or_create(
            "select", VT_DOMAIN, "central_mode", suggested_object_id="test_central_mode"
        )
        if state is not None:
            set_state(self.hass, SELECT, state)

    # the plugin's side

    def make(self, settings: Settings | None = None) -> FgdRuntime:
        runtime = FgdRuntime(self.hass, self.entry, settings)
        self.runtimes.append(runtime)
        return runtime

    async def start(self, settings: Settings | None = None) -> FgdRuntime:
        runtime = self.make(settings)
        await runtime.async_start()
        await self.hass.async_block_till_done()
        return runtime

    async def stop(self) -> None:
        for runtime in self.runtimes:
            await runtime.async_stop()

    # time

    async def advance(self, seconds: float, step: float = 30.0) -> None:
        """Move the frozen clock on, ``step`` seconds at a time: the sensors report, timers fire."""
        left = seconds
        while left > 0:
            part = min(step, left)
            self.freezer.tick(timedelta(seconds=part))
            self.refresh_sensors()
            async_fire_time_changed(self.hass, dt_util.utcnow())
            await self.hass.async_block_till_done()
            left -= part


@pytest.fixture
async def home(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> Any:
    freezer.move_to("2026-12-18 12:00:00+00:00")
    house = Home(hass, freezer)
    yield house
    await house.stop()


def snap(runtime: FgdRuntime) -> Snapshot:
    snapshot = runtime.snapshot
    assert snapshot is not None
    return snapshot


def view(runtime: FgdRuntime, uid: str) -> ZoneView:
    found = [z for z in snap(runtime).zones if z.unique_id == uid]
    assert len(found) == 1
    return found[0]


def messages(caplog: pytest.LogCaptureFixture, level: int | None = None) -> list[str]:
    return [
        record.getMessage()
        for record in caplog.records
        if record.name.startswith(LOGGER) and (level is None or record.levelno == level)
    ]


# --- the names are the plan's ---------------------------------------------------------------------


def test_the_loop_constants_are_the_plans() -> None:
    assert timedelta(seconds=30) == TICK
    assert DEBOUNCE_S == 5.0
    assert STORE_VERSION == 1
    assert f"{DOMAIN}.checks" == STORE_KEY
    assert SAVE_DELAY_S == 600


def test_settings_default_to_the_cores_defaults() -> None:
    settings = Settings()
    assert settings.zone == ZoneParams()
    assert settings.house == HouseParams()
    assert settings.checks == CheckParams()
    assert settings.reading == ReadingParams()
    assert settings.alone == frozenset()
    assert settings.boiler_entity_id is None


# --- before and at the start ----------------------------------------------------------------------


async def test_a_runtime_that_has_not_started_answers_vt_decides(home: Home) -> None:
    runtime = home.make()
    assert runtime.snapshot is None
    assert runtime.failed is False
    assert runtime.answer is not None
    assert runtime.answer is Outcome.DEFER
    await runtime.async_stop()


async def test_with_no_vt_the_answer_is_vt_decides_and_vt_unknown(home: Home) -> None:
    runtime = await home.start()
    snapshot = snap(runtime)
    assert snapshot.decision.outcome is Outcome.DEFER
    assert snapshot.decision.reason is HouseReason.VT_UNKNOWN
    assert snapshot.central.vt_loaded is False
    assert snapshot.registration is Registration.WAITING
    assert snapshot.zones == ()
    assert runtime.answer is Outcome.DEFER
    assert runtime.failed is False
    assert VT_DOMAIN not in home.hass.data


async def test_with_vt_but_no_zone_there_is_no_zone_data(home: Home) -> None:
    home.vt()
    runtime = await home.start()
    snapshot = snap(runtime)
    assert snapshot.decision.outcome is Outcome.DEFER
    assert snapshot.decision.reason is HouseReason.NO_ZONE_DATA
    assert snapshot.registration is Registration.REGISTERED
    assert len(home.api.registered) == 1
    assert home.api.registered[0].name == MANAGER_NAME


async def test_a_zone_that_is_ready_and_fresh_starts_closed_then_asks_for_heat(
    home: Home,
) -> None:
    home.vt()
    home.add_zone("z1", on_percent=1.0)
    runtime = await home.start()
    home.link("z1")
    await home.advance(30)
    assert snap(runtime).decision.outcome is Outcome.DEFER
    assert snap(runtime).decision.reason is HouseReason.STARTING
    await home.advance(300)
    assert snap(runtime).decision.reason is HouseReason.STARTING
    assert runtime.answer is Outcome.DEFER
    await home.advance(420)
    assert snap(runtime).decision.outcome is Outcome.HEAT
    assert runtime.answer is Outcome.HEAT
    assert view(runtime, "z1").problem is None
    assert view(runtime, "z1").linked is True


async def test_a_zone_that_asks_nothing_ends_in_idle(home: Home) -> None:
    home.vt()
    home.add_zone("z1", on_percent=0.0, active=False, current_temperature=21.0)
    runtime = await home.start()
    home.link("z1")
    await home.advance(30)
    assert snap(runtime).decision.outcome is Outcome.DEFER
    await home.advance(720)
    assert snap(runtime).decision.outcome is Outcome.IDLE
    assert snap(runtime).decision.reason is HouseReason.NO_REQUESTS


async def test_the_snapshot_is_the_zones_as_the_house_saw_them(home: Home) -> None:
    home.vt()
    home.add_zone("z1", title="Alpha")
    home.add_zone("z2", title="Beta", on_percent=0.0)
    home.add_zone("z3", counted=False, title="Gamma")
    runtime = await home.start()
    home.link("z1")
    home.link("z2")
    home.link("z3")
    await home.advance(30)
    snapshot = snap(runtime)
    assert [z.unique_id for z in snapshot.zones] == ["z1", "z2"]
    assert [z.title for z in snapshot.zones] == ["Alpha", "Beta"]
    assert [z.entity_id for z in snapshot.zones] == [climate_entity("z1"), climate_entity("z2")]
    assert snapshot.others == ("z3",)
    assert len(snapshot.decision.zones) == 2
    assert snapshot.at == pytest.approx(dt_util.utcnow().timestamp(), abs=1.0)
    assert all(z.weight == 1.0 for z in snapshot.zones)
    assert all(z.rogue is False and z.never == () for z in snapshot.zones)


async def test_the_clock_is_home_assistants_utc_time(home: Home) -> None:
    home.vt()
    runtime = await home.start()
    first = snap(runtime).at
    await home.advance(30)
    second = snap(runtime).at
    assert second - first == pytest.approx(30.0, abs=1.0)


async def test_the_entry_set_up_through_home_assistant_runs_without_vt(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """VT missing is a state, not a failure: the entry loads, answers "VT decides", unloads."""
    freezer.move_to("2026-12-18 12:00:00+00:00")
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    runtime = entry.runtime_data
    assert isinstance(runtime, FgdRuntime)
    assert snap(runtime).decision.reason is HouseReason.VT_UNKNOWN
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.NOT_LOADED
    assert runtime.answer is Outcome.DEFER
    assert hass.data.get(NOTIFY_KEY) is None


async def test_vt_loading_later_registers_and_evaluates(home: Home) -> None:
    runtime = await home.start()
    assert snap(runtime).registration is Registration.WAITING
    home.vt()
    home.hass.bus.async_fire(EVENT_COMPONENT_LOADED, {"component": VT_DOMAIN})
    await home.hass.async_block_till_done()
    assert len(home.api.registered) == 1
    assert snap(runtime).registration is Registration.REGISTERED
    assert snap(runtime).decision.reason is HouseReason.NO_ZONE_DATA


async def test_the_boiler_sensor_and_the_central_mode_are_in_the_snapshot(home: Home) -> None:
    home.vt()
    home.add_boiler("on")
    home.add_select("Heat only")
    runtime = await home.start()
    central = snap(runtime).central
    assert central.vt_loaded is True
    assert central.boiler_entity_id == BOILER
    assert central.boiler is BoilerState.ON
    assert central.boiler_on is True
    assert central.central_mode == "Heat only"


async def test_a_pick_in_the_settings_is_the_boiler_when_vt_has_none(home: Home) -> None:
    home.vt()
    set_state(home.hass, "binary_sensor.test_picked", "on")
    runtime = await home.start(Settings(boiler_entity_id="binary_sensor.test_picked"))
    assert snap(runtime).central.boiler_entity_id == "binary_sensor.test_picked"
    assert snap(runtime).central.boiler_on is True


# --- evaluations ----------------------------------------------------------------------------------


async def test_an_evaluation_runs_every_thirty_seconds(home: Home) -> None:
    home.vt()
    home.add_zone("z1")
    runtime = await home.start()
    home.link("z1")
    await home.advance(60)
    calls = Counter()
    runtime.async_add_listener(calls)
    await home.advance(30)
    assert calls.calls == 1
    await home.advance(90)
    assert calls.calls == 4


async def test_no_evaluation_runs_between_ticks(home: Home) -> None:
    home.vt()
    runtime = await home.start()
    await home.advance(60)
    calls = Counter()
    runtime.async_add_listener(calls)
    await home.advance(29)
    assert calls.calls == 0


async def test_a_zone_climate_change_is_evaluated_within_the_debounce(home: Home) -> None:
    home.vt()
    home.add_zone("z1")
    runtime = await home.start()
    home.link("z1")
    await home.advance(30)
    await home.advance(10, step=10)
    calls = Counter()
    runtime.async_add_listener(calls)
    set_state(home.hass, climate_entity("z1"), "off", is_ready=True, preset_mode="none")
    await home.hass.async_block_till_done()
    assert calls.calls == 1


async def test_a_zone_climate_change_never_evaluates_inline(home: Home) -> None:
    """The state change is VT's own call stack: the evaluation comes on the next loop turn."""
    home.vt()
    home.add_zone("z1")
    runtime = await home.start()
    home.link("z1")
    await home.advance(30)
    await home.advance(10, step=10)
    calls = Counter()
    runtime.async_add_listener(calls)
    set_state(home.hass, climate_entity("z1"), "off", is_ready=True, preset_mode="none")
    assert calls.calls == 0  # plan §6.5/E1-20: nothing ran inside the call that set the state
    await home.hass.async_block_till_done()
    assert calls.calls == 1


async def test_a_boiler_sensor_change_never_evaluates_inline(home: Home) -> None:
    home.vt()
    home.add_boiler("off")
    home.add_zone("z1")
    runtime = await home.start()
    home.link("z1")
    await home.advance(30)
    await home.advance(10, step=10)
    calls = Counter()
    runtime.async_add_listener(calls)
    set_state(home.hass, BOILER, "on")
    assert calls.calls == 0
    await home.hass.async_block_till_done()
    assert calls.calls == 1
    assert snap(runtime).central.boiler_on is True


async def test_ten_changes_in_a_second_are_at_most_two_evaluations(home: Home) -> None:
    home.vt()
    home.add_zone("z1")
    runtime = await home.start()
    home.link("z1")
    await home.advance(30)
    await home.advance(10, step=10)
    calls = Counter()
    runtime.async_add_listener(calls)
    for i in range(10):
        set_state(home.hass, climate_entity("z1"), "heat", is_ready=True, preset_mode=f"p{i}")
        await home.hass.async_block_till_done()
    # the first change evaluates at once, the other nine are held back
    assert calls.calls == 1
    # the evaluation held back runs once, at the end of the cooldown, and is the last one
    home.freezer.tick(timedelta(seconds=DEBOUNCE_S + 1))
    async_fire_time_changed(home.hass, dt_util.utcnow())
    await home.hass.async_block_till_done()
    assert calls.calls == 2


async def test_a_boiler_sensor_change_is_evaluated(home: Home) -> None:
    home.vt()
    home.add_boiler("off")
    runtime = await home.start()
    await home.advance(10, step=10)
    assert snap(runtime).central.boiler_on is False
    set_state(home.hass, BOILER, "on")
    await home.hass.async_block_till_done()
    assert snap(runtime).central.boiler_on is True


async def test_a_central_mode_change_is_evaluated(home: Home) -> None:
    home.vt()
    home.add_select("Auto")
    runtime = await home.start()
    await home.advance(10, step=10)
    assert snap(runtime).central.central_mode == "Auto"
    set_state(home.hass, SELECT, "Stopped")
    await home.hass.async_block_till_done()
    assert snap(runtime).central.central_mode == "Stopped"
    assert snap(runtime).decision.reason is HouseReason.VT_STOPPED


async def test_the_tracked_set_follows_a_zone_added_and_removed(home: Home) -> None:
    home.vt()
    home.add_zone("z1")
    runtime = await home.start()
    home.link("z1")
    await home.advance(30)
    await home.advance(10, step=10)
    calls = Counter()
    runtime.async_add_listener(calls)
    # a zone VT builds later: its link notifies, the next evaluation tracks its climate
    home.add_zone("z2")
    home.link("z2")
    await home.hass.async_block_till_done()
    await home.advance(10, step=10)
    before = calls.calls
    set_state(home.hass, climate_entity("z2"), "heat", is_ready=True, preset_mode="eco")
    await home.hass.async_block_till_done()
    assert calls.calls == before + 1
    # the zone goes: its link stops and its entry leaves; its changes are no longer followed
    home.hass.config_entries._entries.pop("z2")
    links(home.hass)["z2"].stop_listening()
    await home.hass.async_block_till_done()
    await home.advance(10, step=10)
    assert [z.unique_id for z in snap(runtime).zones] == ["z1"]
    before = calls.calls
    set_state(home.hass, climate_entity("z2"), "heat", is_ready=True, preset_mode="comfort")
    await home.hass.async_block_till_done()
    assert calls.calls == before


async def test_a_link_notifies_only_through_the_debouncer_never_inline(home: Home) -> None:
    home.vt()
    home.add_zone("z1")
    runtime = await home.start()
    await home.advance(40, step=10)
    calls = Counter()
    runtime.async_add_listener(calls)
    home.link("z1")
    assert calls.calls == 0
    await home.hass.async_block_till_done()
    assert calls.calls == 1
    assert view(runtime, "z1").linked is True


async def test_five_links_in_a_row_are_at_most_two_evaluations(home: Home) -> None:
    home.vt()
    for uid in ("z1", "z2", "z3", "z4", "z5"):
        home.add_zone(uid)
    runtime = await home.start()
    await home.advance(40, step=10)
    calls = Counter()
    runtime.async_add_listener(calls)
    for uid in ("z1", "z2", "z3", "z4", "z5"):
        home.link(uid)
    await home.hass.async_block_till_done()
    assert 1 <= calls.calls <= 2


async def test_a_refresh_from_vt_is_an_evaluation_on_the_next_turn(home: Home) -> None:
    home.vt()
    home.add_zone("z1")
    runtime = await home.start()
    link = home.link("z1")
    await home.advance(40, step=10)
    calls = Counter()
    runtime.async_add_listener(calls)
    assert await link.refresh_state() is False
    assert calls.calls == 0
    await home.hass.async_block_till_done()
    assert calls.calls == 1


# --- the house's gate -----------------------------------------------------------------------------


async def ready_house(home: Home, mode: str | None, **zone_data: Any) -> FgdRuntime:
    home.vt()
    home.add_select(mode)
    home.add_zone("z1", data=zone_data.get("data"))
    runtime = await home.start()
    home.link("z1")
    await home.advance(30)
    return runtime


async def test_cool_only_is_vt_decides(home: Home) -> None:
    runtime = await ready_house(home, "Cool only")
    await home.advance(900)
    assert snap(runtime).decision.outcome is Outcome.DEFER
    assert snap(runtime).decision.reason is HouseReason.VT_UNKNOWN


async def test_stopped_with_every_zone_obeying_is_idle_vt_stopped(home: Home) -> None:
    runtime = await ready_house(home, "Stopped")
    assert snap(runtime).decision.outcome is Outcome.IDLE
    assert snap(runtime).decision.reason is HouseReason.VT_STOPPED
    assert runtime.answer is Outcome.IDLE


async def test_stopped_with_a_zone_that_ignores_the_central_mode_is_vt_decides(
    home: Home,
) -> None:
    runtime = await ready_house(home, "Stopped", data={"use_central_mode": False})
    assert snap(runtime).decision.outcome is Outcome.DEFER
    assert snap(runtime).decision.reason is HouseReason.VT_UNKNOWN


async def test_stopped_with_one_zone_ignoring_it_beside_one_obeying_is_vt_decides(
    home: Home,
) -> None:
    home.vt()
    home.add_select("Stopped")
    home.add_zone("z1")
    home.add_zone("z2", data={"use_central_mode": False})
    runtime = await home.start()
    home.link("z1")
    home.link("z2")
    await home.advance(30)
    assert snap(runtime).decision.reason is HouseReason.VT_UNKNOWN


@pytest.mark.parametrize("mode", ["unavailable", "unknown", "auto", "Off", ""])
async def test_an_unavailable_or_unknown_central_mode_is_vt_decides(home: Home, mode: str) -> None:
    runtime = await ready_house(home, mode)
    await home.advance(900)
    assert snap(runtime).decision.outcome is Outcome.DEFER
    assert snap(runtime).decision.reason is HouseReason.VT_UNKNOWN


async def test_a_select_without_a_state_is_vt_decides(home: Home) -> None:
    runtime = await ready_house(home, None)
    assert snap(runtime).decision.reason is HouseReason.VT_UNKNOWN


async def test_heat_only_is_as_auto(home: Home) -> None:
    auto = await ready_house(home, "Auto")
    await home.advance(720)
    assert snap(auto).decision.outcome is Outcome.HEAT
    set_state(home.hass, SELECT, "Heat only")
    await home.hass.async_block_till_done()
    assert snap(auto).decision.outcome is Outcome.HEAT
    assert snap(auto).decision.reason is HouseReason.REQUESTS
    assert snap(auto).central.central_mode == "Heat only"


async def test_frost_protection_is_as_auto(home: Home) -> None:
    runtime = await ready_house(home, "Frost protection")
    await home.advance(720)
    assert snap(runtime).decision.outcome is Outcome.HEAT


async def test_no_select_at_all_is_as_auto(home: Home) -> None:
    home.vt()
    home.add_zone("z1")
    runtime = await home.start()
    home.link("z1")
    await home.advance(720)
    assert snap(runtime).central.central_mode_found is False
    assert snap(runtime).decision.outcome is Outcome.HEAT


# --- the zones ------------------------------------------------------------------------------------


async def test_a_counted_zone_without_a_link_is_unlinked_and_keeps_the_gate_closed(
    home: Home,
) -> None:
    home.vt()
    home.add_zone("z1")
    home.add_zone("z2")
    runtime = await home.start()
    home.link("z1")
    await home.advance(3 * 3600)
    assert view(runtime, "z2").problem is Problem.UNLINKED
    assert view(runtime, "z2").linked is False
    assert view(runtime, "z1").problem is None
    assert snap(runtime).decision.outcome is Outcome.DEFER
    assert snap(runtime).decision.reason is HouseReason.STARTING


async def test_the_gate_opens_when_the_missing_link_comes(home: Home) -> None:
    home.vt()
    home.add_zone("z1")
    home.add_zone("z2")
    runtime = await home.start()
    home.link("z1")
    await home.advance(1800)
    assert snap(runtime).decision.reason is HouseReason.STARTING
    home.link("z2")
    await home.advance(900)
    assert snap(runtime).decision.outcome is Outcome.HEAT


async def test_a_zone_that_is_not_counted_is_in_others_not_in_the_decision(home: Home) -> None:
    home.vt()
    home.add_zone("z1")
    home.add_zone("z2", counted=False)
    runtime = await home.start()
    home.link("z1")
    home.link("z2")
    await home.advance(720)
    snapshot = snap(runtime)
    assert snapshot.others == ("z2",)
    assert [z.unique_id for z in snapshot.zones] == ["z1"]
    assert len(snapshot.decision.zones) == 1
    assert snapshot.decision.outcome is Outcome.HEAT


async def test_a_zone_that_is_not_ready_is_named_and_not_a_request(home: Home) -> None:
    home.vt()
    home.add_zone("z1", ready=False)
    runtime = await home.start()
    home.link("z1")
    await home.advance(3600)
    assert view(runtime, "z1").problem is Problem.NOT_READY
    assert snap(runtime).decision.outcome is Outcome.DEFER
    set_state(home.hass, climate_entity("z1"), "heat", is_ready=True, preset_mode="none")
    await home.advance(900)
    assert view(runtime, "z1").problem is None
    assert snap(runtime).decision.outcome is Outcome.HEAT


async def test_a_zone_whose_sensor_goes_silent_becomes_stale_and_asks_nothing(
    home: Home,
) -> None:
    home.vt()
    home.add_zone("z1")
    runtime = await home.start()
    home.link("z1")
    await home.advance(720)
    assert snap(runtime).decision.outcome is Outcome.HEAT
    # the sensor stops reporting: no refresh, the clock moves on past VT's safety delay (60 min)
    for _ in range(130):
        home.freezer.tick(timedelta(seconds=30))
        async_fire_time_changed(home.hass, dt_util.utcnow())
        await home.hass.async_block_till_done()
    assert view(runtime, "z1").problem is Problem.STALE
    assert view(runtime, "z1").result.blocked is Block.STALE
    assert view(runtime, "z1").result.request == 0.0
    assert snap(runtime).decision.outcome is Outcome.DEFER


async def test_an_unavailable_sensor_is_stale_at_once(home: Home) -> None:
    home.vt()
    home.add_zone("z1")
    runtime = await home.start()
    home.link("z1")
    await home.advance(720)
    set_state(home.hass, "sensor.test_temp_z1", "unavailable")
    await home.advance(30, step=30)
    assert view(runtime, "z1").problem is Problem.STALE
    assert snap(runtime).decision.outcome is Outcome.DEFER


async def test_a_window_open_zone_is_blocked_and_the_house_goes_idle(home: Home) -> None:
    home.vt()
    home.add_zone("z1")
    runtime = await home.start()
    link = home.link("z1")
    await home.advance(720)
    assert snap(runtime).decision.outcome is Outcome.HEAT
    fake = home.fakes["z1"]
    fake.vtherm_hvac_mode = "off"
    fake.hvac_off_reason = "hvac_off_window_detection"
    fake.requested_hvac_mode = "heat"
    await link.refresh_state()
    await home.advance(30)
    assert view(runtime, "z1").result.blocked is Block.WINDOW_OPEN
    assert snap(runtime).decision.outcome is Outcome.IDLE


async def test_a_zone_in_vts_safety_is_unknown_and_never_asks(home: Home) -> None:
    home.vt()
    home.add_zone("z1")
    runtime = await home.start()
    home.link("z1")
    await home.advance(720)
    set_state(
        home.hass,
        climate_entity("z1"),
        "heat",
        is_ready=True,
        preset_mode="none",
        safety_manager={"safety_state": "on"},
    )
    await home.advance(60)
    assert view(runtime, "z1").problem is Problem.SAFETY
    assert view(runtime, "z1").result.request == 0.0
    assert snap(runtime).decision.outcome is Outcome.DEFER


async def test_a_zone_with_an_unknown_underlying_while_off_keeps_the_gate_closed(
    home: Home,
) -> None:
    # plan E1-22 (pinned): an off zone whose underlying is unknown never settles, for hours.
    home.vt()
    home.add_zone(
        "z1", vtherm_hvac_mode="off", hvac_off_reason="hvac_off_central_mode", active=False
    )
    set_state(home.hass, "switch.test_heater_z1", "unavailable")
    runtime = await home.start()
    home.link("z1")
    await home.advance(2 * 3600)
    assert snap(runtime).decision.outcome is Outcome.DEFER
    assert snap(runtime).decision.reason is HouseReason.STARTING
    assert view(runtime, "z1").problem is None


async def test_vt_reloading_a_zone_defers_meanwhile_and_recovers(home: Home) -> None:
    home.vt()
    home.add_zone("z1")
    runtime = await home.start()
    link = home.link("z1")
    await home.advance(720)
    assert snap(runtime).decision.outcome is Outcome.HEAT
    link.stop_listening()
    await home.hass.async_block_till_done()
    assert view(runtime, "z1").problem is Problem.UNLINKED
    assert snap(runtime).decision.outcome is Outcome.DEFER
    await home.advance(60)
    assert runtime.answer is Outcome.DEFER
    home.link("z1")
    await home.advance(3 * 3600)
    assert view(runtime, "z1").problem is None
    assert snap(runtime).decision.outcome is Outcome.HEAT


async def test_the_weight_is_two_for_a_zone_that_may_start_the_boiler_alone(home: Home) -> None:
    home.vt()
    home.add_zone("z1")
    home.add_zone("z2", on_percent=0.0, current_temperature=21.0)
    runtime = await home.start(Settings(alone=frozenset({"z1"})))
    home.link("z1")
    home.link("z2")
    await home.advance(720)
    assert view(runtime, "z1").weight == 2.0
    assert view(runtime, "z2").weight == 1.0
    shares = snap(runtime).decision.zones
    assert shares[0].asked == 2.0
    assert shares[1].asked == 0.0
    assert shares[0].role is Role.COUNTED


async def test_the_default_weight_is_one(home: Home) -> None:
    home.vt()
    home.add_zone("z1")
    runtime = await home.start()
    home.link("z1")
    await home.advance(720)
    assert view(runtime, "z1").weight == 1.0
    assert snap(runtime).decision.zones[0].asked == 1.0


async def set_up_entry(home: Home, options: Any) -> FgdRuntime:
    """Set the home's entry up through Home Assistant with the given stored options, as the
    options flow's save (or a hand edit) leaves them; return the runtime the entry holds."""
    home.hass.config_entries.async_update_entry(home.entry, options=options)
    assert await home.hass.config_entries.async_setup(home.entry.entry_id)
    await home.hass.async_block_till_done()
    assert home.entry.state is ConfigEntryState.LOADED
    runtime = home.entry.runtime_data
    assert isinstance(runtime, FgdRuntime)
    home.runtimes.append(runtime)
    return runtime


SETTINGS_WARNING = "Some settings could not be used and are back at their defaults"


def settings_warnings(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [m for m in messages(caplog, logging.WARNING) if SETTINGS_WARNING in m]


async def test_a_runtime_exposes_the_settings_it_judges_with(home: Home) -> None:
    """``FgdRuntime.settings`` is the one the runtime judges with (plan-0.1-e2 §6.4)."""
    settings = Settings(alone=frozenset({"z1"}))
    assert home.make(settings).settings is settings
    assert home.make().settings == Settings()


async def test_an_entry_set_up_with_options_judges_with_them(home: Home) -> None:
    """E2: ``alone`` and a changed wait reach the runtime; a ticked zone weighs two, another one."""
    home.vt()
    home.add_zone("z1")
    home.add_zone("z2", on_percent=0.0, current_temperature=21.0)
    wait = ZoneParams().wait_s + 60.0
    options = {"level": "advanced", "alone": ["z1"], "zone": {"wait_s": wait}}
    runtime = await set_up_entry(home, options)
    assert runtime.settings == Settings(
        zone=replace(ZoneParams(), wait_s=wait), alone=frozenset({"z1"})
    )
    home.link("z1")
    home.link("z2")
    await home.advance(720)
    assert view(runtime, "z1").weight == 2.0
    assert view(runtime, "z2").weight == 1.0


async def test_an_entry_with_no_options_judges_with_the_defaults(
    home: Home, caplog: pytest.LogCaptureFixture
) -> None:
    home.vt()
    home.add_zone("z1")
    runtime = await set_up_entry(home, {})
    assert runtime.settings == Settings()
    home.link("z1")
    await home.advance(720)
    assert view(runtime, "z1").weight == 1.0
    assert settings_warnings(caplog) == []


async def test_valid_options_log_no_warning(home: Home, caplog: pytest.LogCaptureFixture) -> None:
    home.vt()
    home.add_zone("z1")
    options = {"level": "simple", "alone": ["z1"], "zone": {"wait_s": ZoneParams().wait_s + 60.0}}
    await set_up_entry(home, options)
    assert settings_warnings(caplog) == []


async def test_an_alone_id_of_no_zone_is_harmless(
    home: Home, caplog: pytest.LogCaptureFixture
) -> None:
    """Missing: a zone VT no longer has is named in ``alone``: nobody gets its weight, nothing
    is logged, nothing fails."""
    home.vt()
    home.add_zone("z1")
    runtime = await set_up_entry(home, {"alone": ["gone"]})
    assert runtime.settings.alone == frozenset({"gone"})
    home.link("z1")
    await home.advance(720)
    assert view(runtime, "z1").weight == 1.0
    assert snap(runtime).decision.outcome is Outcome.HEAT
    assert settings_warnings(caplog) == []


INVALID_OPTIONS = [
    (
        {"zone": {"weight": 0, "request_off": 0.9}, "level": "x"},
        ("level", "zone.weight", "zone.request_off"),
    ),
    ({"house": {"call_on": True}}, ("house.call_on",)),
    ({"reading": {"stale_cycles": "x"}}, ("reading.stale_cycles",)),
    ({"zone": []}, ("zone",)),
    ({"alone": "z1"}, ("alone",)),
    ({"zone": {"request_on": 0.5, "request_off": 0.5}}, ("zone.request_off",)),
    ({"house": {"power_on_w": 3000.0}}, ("house.power_on_w",)),
    ({"house": {"power_off_w": 2000.0}}, ("house.power_off_w",)),
    ({"house": {"persist_s": 0.0, "start_delay_s": 60.0}}, ("house.start_delay_s",)),
    ({"zone": {"lasting": 1, "wait_min": 10}}, ("zone.lasting", "zone.wait_min")),
    # (D-35: the default grade is 2 K, the wait's own top, so no stored wait is "above the grade"
    # any more; the wait's release above its start is the contradiction left)
    ({"zone": {"wait_on_k": 0.4, "wait_off_k": 0.45}}, ("zone.wait_off_k",)),
]

# plan §6.2.3: the stored fields a check names are dropped (back at their defaults) and the rest
# of the stored values stay; only when no stored field is named does the group go. So for a
# clashing pair the "off" value goes and the "on" value stays; for a start delay with no house
# hold the delay goes and the hold (0) stays.
KEPT_WITH_THE_REFUSED_DROPPED: dict[int, Settings] = {
    5: Settings(zone=replace(ZoneParams(), request_on=0.5)),
    8: Settings(house=replace(HouseParams(), persist_s=0.0)),
    10: Settings(zone=replace(ZoneParams(), wait_on_k=0.4)),
}


@pytest.mark.parametrize(
    ("options", "named"),
    INVALID_OPTIONS,
    ids=[
        "plans-example",
        "bool-for-number",
        "text-for-number",
        "group-is-a-list",
        "alone-is-text",
        "pair-clash",
        "start-without-stop",
        "stop-without-start",
        "delay-without-hold",
        "flag-and-form-key",
        "release-above-the-wait",
    ],
)
async def test_stored_options_the_core_refuses_are_replaced_by_the_defaults_and_logged_once(
    home: Home, caplog: pytest.LogCaptureFixture, options: dict[str, Any], named: tuple[str, ...]
) -> None:
    """Negative (hand edit, a narrower range after an update): one WARNING naming each, the
    refused fields back at their defaults (the others kept, §6.2.3), and the answer is the one the
    defaults give — never ``BAD_PARAMS``."""
    home.vt()
    home.add_zone("z1")
    with caplog.at_level(logging.WARNING, logger=LOGGER):
        runtime = await set_up_entry(home, options)
    warnings = settings_warnings(caplog)
    assert len(warnings) == 1
    for name in named:
        assert name in warnings[0]
    expected = KEPT_WITH_THE_REFUSED_DROPPED.get(INVALID_OPTIONS.index((options, named)))
    assert runtime.settings == (expected if expected is not None else Settings())
    assert runtime.failed is False
    home.link("z1")
    await home.advance(900)
    assert snap(runtime).decision.reason is not HouseReason.BAD_PARAMS
    assert view(runtime, "z1").result.blocked is not Block.BAD_PARAMS
    assert view(runtime, "z1").problem is not Problem.BAD_PARAMS
    assert snap(runtime).decision.outcome is Outcome.HEAT
    assert settings_warnings(caplog) == warnings  # not repeated at every evaluation


async def test_a_wrong_value_among_good_ones_is_replaced_alone(
    home: Home, caplog: pytest.LogCaptureFixture
) -> None:
    """The good values are kept, the refused one is back at its default."""
    home.vt()
    home.add_zone("z1")
    wait = ZoneParams().wait_s + 60.0
    runtime = await set_up_entry(
        home, {"alone": ["z1"], "zone": {"wait_s": wait, "request_off": 0.9}}
    )
    assert runtime.settings == Settings(
        zone=replace(ZoneParams(), wait_s=wait), alone=frozenset({"z1"})
    )
    warnings = settings_warnings(caplog)
    assert len(warnings) == 1
    assert "zone.request_off" in warnings[0]
    assert "wait_s" not in warnings[0]


async def test_the_plugin_adds_no_update_listener_to_its_entry(home: Home) -> None:
    """The options flow reloads the entry; a listener would reload it twice."""
    home.vt()
    await set_up_entry(home, {"level": "simple", "alone": []})
    assert home.entry.update_listeners == []


async def test_a_wrong_house_setting_defers_with_bad_params_and_raises_nothing(
    home: Home,
) -> None:
    home.vt()
    home.add_zone("z1")
    runtime = await home.start(Settings(house=HouseParams(call_on=math.nan)))
    home.link("z1")
    await home.advance(900)
    assert snap(runtime).decision.outcome is Outcome.DEFER
    assert snap(runtime).decision.reason is HouseReason.BAD_PARAMS
    assert runtime.failed is False
    assert runtime.answer is Outcome.DEFER


async def test_a_wrong_zone_setting_blocks_every_zone_and_defers(home: Home) -> None:
    home.vt()
    home.add_zone("z1")
    runtime = await home.start(Settings(zone=ZoneParams(request_on=math.inf)))
    home.link("z1")
    await home.advance(900)
    assert view(runtime, "z1").result.blocked is Block.BAD_PARAMS
    assert snap(runtime).decision.outcome is Outcome.DEFER
    assert runtime.failed is False


async def test_a_wrong_reading_setting_makes_every_zone_unknown_and_defers(home: Home) -> None:
    home.vt()
    home.add_zone("z1")
    runtime = await home.start(Settings(reading=ReadingParams(stale_cycles=math.nan)))
    home.link("z1")
    await home.advance(900)
    assert view(runtime, "z1").problem is Problem.BAD_PARAMS
    assert snap(runtime).decision.outcome is Outcome.DEFER
    assert runtime.failed is False


async def test_a_wrong_check_setting_changes_no_decision(home: Home) -> None:
    home.vt()
    home.add_zone("z1")
    runtime = await home.start(Settings(checks=CheckParams(rogue_share=math.nan)))
    home.link("z1")
    await home.advance(900)
    assert snap(runtime).decision.outcome is Outcome.HEAT
    assert runtime.failed is False


# --- the log --------------------------------------------------------------------------------------


async def test_the_house_line_names_the_answer_the_boiler_and_the_central_mode(
    home: Home, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG, logger=LOGGER)
    home.vt()
    home.add_boiler("on")
    home.add_select("Heat only")
    home.add_zone("z1", title="Alpha")
    runtime = await home.start()
    home.link("z1")
    await home.advance(30)
    lines = [m for m in messages(caplog, logging.DEBUG) if m.startswith("Observing:")]
    assert lines
    last = lines[-1]
    assert "defer" in last
    assert "starting" in last
    assert "central mode: Heat only" in last
    assert "boiler: on" in last
    assert snap(runtime).decision.reason is HouseReason.STARTING


async def test_one_line_per_zone_when_its_line_changes_and_none_when_nothing_changed(
    home: Home, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG, logger=LOGGER)
    home.vt()
    home.add_zone("z1", title="Alpha")
    runtime = await home.start()
    home.link("z1")
    await home.advance(30)
    zone_lines = [m for m in messages(caplog) if m.startswith("Zone Alpha:")]
    assert len(zone_lines) >= 1
    first = zone_lines[-1]
    assert "problem none" in first
    assert "opening True" in first
    house_lines = [m for m in messages(caplog) if m.startswith("Observing:")]
    # nothing changes: three more ticks, no new zone line and no new house line
    await home.advance(90)
    assert [m for m in messages(caplog) if m.startswith("Zone Alpha:")] == zone_lines
    assert [m for m in messages(caplog) if m.startswith("Observing:")] == house_lines
    # the sensor goes unavailable: the zone's line changes
    set_state(home.hass, "sensor.test_temp_z1", "unavailable")
    await home.advance(30)
    after = [m for m in messages(caplog) if m.startswith("Zone Alpha:")]
    assert len(after) == len(zone_lines) + 1
    assert "problem stale" in after[-1]
    assert "blocked stale" in after[-1]
    assert runtime.failed is False


async def test_the_house_line_comes_again_when_the_answer_changes(
    home: Home, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG, logger=LOGGER)
    home.vt()
    home.add_select("Auto")
    home.add_zone("z1", title="Alpha")
    await home.start()
    home.link("z1")
    await home.advance(720)
    before = len([m for m in messages(caplog) if m.startswith("Observing:")])
    set_state(home.hass, SELECT, "Stopped")
    await home.hass.async_block_till_done()
    lines = [m for m in messages(caplog) if m.startswith("Observing:")]
    assert len(lines) == before + 1
    assert "central mode: Stopped" in lines[-1]
    assert "idle" in lines[-1]


async def test_the_log_carries_no_entity_id_of_a_zone(
    home: Home, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG, logger=LOGGER)
    home.vt()
    home.add_zone("z1", title="Alpha")
    await home.start()
    home.link("z1")
    await home.advance(720)
    zone_lines = [m for m in messages(caplog) if m.startswith("Zone ")]
    assert zone_lines
    assert not any("climate." in m or "sensor." in m for m in zone_lines)


# --- robustness -----------------------------------------------------------------------------------


async def test_a_failing_read_defers_logs_error_once_and_recovers(
    home: Home, caplog: pytest.LogCaptureFixture
) -> None:
    home.vt()
    home.add_zone("z1")
    runtime = await home.start()
    home.link("z1")
    await home.advance(720)
    before = snap(runtime)
    assert before.decision.outcome is Outcome.HEAT
    calls = Counter()
    runtime.async_add_listener(calls)
    caplog.set_level(logging.DEBUG, logger=LOGGER)
    # plan §6.5: `read_central` is the runtime's own imported name.
    with patch.object(runtime_module, "read_central", side_effect=RuntimeError("boom")):
        await home.advance(90)
    assert runtime.failed is True
    assert runtime.answer is Outcome.DEFER
    assert runtime.snapshot is before
    assert calls.calls >= 3
    errors = [m for m in messages(caplog, logging.ERROR) if "evaluation failed" in m]
    assert len(errors) == 1
    # the next good tick recovers: the answer is the plugin's again
    await home.advance(30)
    assert runtime.failed is False
    assert runtime.snapshot is not before
    # the zones' states were kept through the 90 seconds of failures: still asking, no new start
    assert runtime.answer is Outcome.HEAT
    assert len([m for m in messages(caplog, logging.ERROR) if "evaluation failed" in m]) == 1


def vt_entries_unreadable() -> Any:
    """Home Assistant cannot list VT's config entries (other domains are listed as ever)."""
    real = ConfigEntries.async_entries

    def failing(self: ConfigEntries, domain: str | None = None, *args: Any, **kwargs: Any) -> Any:
        if domain == VT_DOMAIN:
            raise RuntimeError("entries broken")
        return real(self, domain, *args, **kwargs)

    return patch.object(ConfigEntries, "async_entries", failing)


async def test_vts_entries_that_cannot_be_read_defer_and_keep_everything(
    home: Home, hass_storage: dict[str, Any], caplog: pytest.LogCaptureFixture
) -> None:
    """Not "VT has no zones": the evaluation fails, the answer is "VT decides", and the previous
    snapshot, the zones' states and the checks' totals stay as they were."""
    home.vt()
    home.add_zone("z1", on_percent=1.0)
    runtime = await home.start()
    home.link("z1")
    await home.advance(900)
    assert runtime.answer is Outcome.HEAT
    before = snap(runtime)
    home.hass.bus.async_fire(EVENT_HOMEASSISTANT_FINAL_WRITE)  # the totals as of now, to disk
    await home.hass.async_block_till_done()
    saved = hass_storage[STORE_KEY]["data"]
    assert saved["zones"]["z1"]["run_s"] > 0
    caplog.set_level(logging.DEBUG, logger=LOGGER)
    with vt_entries_unreadable():
        runtime.async_evaluate()
    assert runtime.failed is True
    assert runtime.answer is Outcome.DEFER
    assert runtime.snapshot is before
    assert len([m for m in messages(caplog, logging.ERROR) if "evaluation failed" in m]) == 1
    await runtime.async_stop()
    assert hass_storage[STORE_KEY]["data"] == saved


async def test_after_vts_entries_were_unreadable_the_next_evaluation_succeeds(home: Home) -> None:
    home.vt()
    home.add_zone("z1", on_percent=1.0)
    runtime = await home.start()
    home.link("z1")
    await home.advance(900)
    before = snap(runtime)
    with vt_entries_unreadable():
        await home.advance(60)
    assert runtime.failed is True
    assert runtime.answer is Outcome.DEFER
    assert runtime.snapshot is before
    await home.advance(30)
    assert runtime.failed is False
    assert runtime.snapshot is not before
    # the zone's state was kept: no new start-up wait, the request goes on
    assert runtime.answer is Outcome.HEAT
    assert [z.unique_id for z in snap(runtime).zones] == ["z1"]


async def test_a_second_failure_after_a_recovery_is_logged_again(
    home: Home, caplog: pytest.LogCaptureFixture
) -> None:
    home.vt()
    runtime = await home.start()
    caplog.set_level(logging.DEBUG, logger=LOGGER)
    for _ in range(2):
        with patch.object(runtime_module, "read_central", side_effect=RuntimeError("boom")):
            runtime.async_evaluate()
            runtime.async_evaluate()
        assert runtime.failed is True
        runtime.async_evaluate()
        assert runtime.failed is False
    assert len([m for m in messages(caplog, logging.ERROR) if "evaluation failed" in m]) == 2


async def test_a_failure_before_any_snapshot_answers_vt_decides(home: Home) -> None:
    home.vt()
    runtime = home.make()
    with patch.object(runtime_module, "read_central", side_effect=RuntimeError("boom")):
        await runtime.async_start()
    assert runtime.failed is True
    assert runtime.snapshot is None
    assert runtime.answer is Outcome.DEFER


async def test_a_listener_that_raises_does_not_stop_the_others(home: Home) -> None:
    home.vt()
    runtime = await home.start()
    first, last = Counter(), Counter()

    def broken() -> None:
        raise RuntimeError("listener broke")

    runtime.async_add_listener(first)
    runtime.async_add_listener(broken)
    runtime.async_add_listener(last)
    runtime.async_evaluate()
    assert first.calls == 1
    assert last.calls == 1
    assert runtime.failed is False


async def test_a_removed_listener_is_not_called(home: Home) -> None:
    home.vt()
    runtime = await home.start()
    calls = Counter()
    remove = runtime.async_add_listener(calls)
    runtime.async_evaluate()
    assert calls.calls == 1
    remove()
    runtime.async_evaluate()
    assert calls.calls == 1
    remove()  # twice: no error
    runtime.async_evaluate()
    assert calls.calls == 1


async def test_a_second_start_changes_nothing(home: Home) -> None:
    home.vt()
    home.add_zone("z1")
    runtime = await home.start()
    home.link("z1")
    await runtime.async_start()
    await home.hass.async_block_till_done()
    assert len(home.api.registered) == 1
    await home.advance(60)
    calls = Counter()
    runtime.async_add_listener(calls)
    await home.advance(30)
    assert calls.calls == 1  # one timer, not two


async def test_a_runtime_stopped_while_its_totals_load_never_starts(home: Home) -> None:
    home.vt()
    home.add_zone("z1")
    runtime = home.make()

    async def stop_during_load(self: Any) -> None:
        await runtime.async_stop()

    with patch.object(Store, "async_load", stop_during_load):
        await runtime.async_start()
    await home.hass.async_block_till_done()
    assert runtime.stopped is True
    assert runtime.snapshot is None
    assert runtime.answer is Outcome.DEFER
    assert NOTIFY_KEY not in home.hass.data
    assert home.api.registered == []


async def test_listeners_that_cannot_be_cancelled_do_not_stop_the_stop(
    home: Home, hass_storage: dict[str, Any]
) -> None:
    def cancel_fails() -> None:
        raise RuntimeError("cancel broken")

    home.vt()
    home.add_zone("z1")
    with (
        patch.object(runtime_module, "async_track_time_interval", return_value=cancel_fails),
        patch.object(runtime_module, "async_track_state_change_event", return_value=cancel_fails),
    ):
        runtime = await home.start()
        home.link("z1")
        await runtime.async_stop()
    assert runtime.stopped is True
    assert runtime.answer is Outcome.DEFER
    assert "z1" in hass_storage[STORE_KEY]["data"]["zones"]


async def test_a_delayed_save_that_cannot_be_scheduled_warns_and_the_loop_goes_on(
    home: Home, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG, logger=LOGGER)
    home.vt()
    home.add_zone("z1")
    with patch.object(Store, "async_delay_save", side_effect=RuntimeError("store broken")):
        runtime = await home.start()
        home.link("z1")
        await home.advance(90)
    assert runtime.failed is False
    assert runtime.snapshot is not None
    assert any("could not be saved" in m for m in messages(caplog, logging.WARNING))


async def test_a_failed_evaluation_calls_the_listeners_too(home: Home) -> None:
    home.vt()
    runtime = await home.start()
    calls = Counter()
    runtime.async_add_listener(calls)
    with patch.object(runtime_module, "read_central", side_effect=RuntimeError("boom")):
        runtime.async_evaluate()
    assert calls.calls == 1
    assert runtime.failed is True


async def test_an_evaluation_that_fails_leaves_the_states_as_they_were(home: Home) -> None:
    """None half-updated: the evaluation after a failure continues from the last good one."""
    home.vt()
    home.add_zone("z1")
    runtime = await home.start()
    home.link("z1")
    await home.advance(720)
    assert snap(runtime).decision.outcome is Outcome.HEAT
    with patch.object(runtime_module, "read_central", side_effect=RuntimeError("boom")):
        for _ in range(3):
            runtime.async_evaluate()
    assert runtime.failed is True
    runtime.async_evaluate()
    assert runtime.failed is False
    # the gate did not re-arm: the zone's state kept its settling, the answer is not "starting"
    assert snap(runtime).decision.reason is not HouseReason.STARTING


async def test_reading_that_raises_in_a_fake_runtime_is_a_read_error_not_a_failure(
    home: Home,
) -> None:
    home.vt()
    home.add_zone("z1")
    runtime = await home.start()
    home.link("z1")
    home.fakes["z1"].on_percent = RuntimeError("broken")
    await home.advance(60)
    assert view(runtime, "z1").problem is Problem.READ_ERROR
    assert runtime.failed is False
    assert snap(runtime).decision.outcome is Outcome.DEFER


async def test_a_valve_with_an_unknown_opening_while_asking_is_unknown_not_heat(
    home: Home,
) -> None:
    home.vt()
    home.add_zone("z1", active=False)
    home.fakes["z1"].valve_diagnostics = (FakeValve(is_active=None),)
    runtime = await home.start()
    home.link("z1")
    await home.advance(1800)
    assert view(runtime, "z1").reading.given.opening is None
    assert snap(runtime).decision.outcome is not Outcome.HEAT


# --- nothing is written ---------------------------------------------------------------------------


async def test_nothing_is_written_to_vt_or_the_boiler(home: Home) -> None:
    home.vt()
    home.add_boiler("off")
    home.add_select("Auto")
    home.add_zone("z1")
    events: list[Event] = []

    @callback
    def record(event: Event) -> None:
        events.append(event)

    home.hass.bus.async_listen(MATCH_ALL, record)
    entities_before = set(er.async_get(home.hass).entities)
    services_before = {d: set(s) for d, s in home.hass.services.async_services().items()}
    entries_before = len(home.hass.config_entries.async_entries())
    runtime = await home.start()
    home.link("z1")
    for state in ("on", "off", "on", "off"):
        await home.advance(300)
        set_state(home.hass, BOILER, state)
        await home.hass.async_block_till_done()
    assert snap(runtime).decision.outcome is Outcome.HEAT
    assert [e for e in events if e.event_type == EVENT_CALL_SERVICE] == []
    changed = {e.data["entity_id"] for e in events if e.event_type == "state_changed"}
    assert changed == {BOILER}
    assert {e.event_type for e in events} <= {"state_changed", "state_reported"}
    assert set(er.async_get(home.hass).entities) == entities_before
    assert {d: set(s) for d, s in home.hass.services.async_services().items()} == services_before
    assert len(home.hass.config_entries.async_entries()) == entries_before
    for uid in home.fakes:
        assert home.hass.states.get(climate_entity(uid)) is not None


async def test_vts_data_is_not_touched(home: Home) -> None:
    home.vt()
    home.add_zone("z1")
    before = dict(home.hass.data[VT_DOMAIN])
    entry = home.hass.config_entries.async_get_entry("z1")
    assert entry is not None
    data_before = dict(entry.data)
    runtime = await home.start()
    home.link("z1")
    await home.advance(900)
    assert dict(home.hass.data[VT_DOMAIN]) == before
    assert dict(entry.data) == data_before
    assert runtime.failed is False


# --- the totals' storage --------------------------------------------------------------------------

TOTALS = {"run_s": 100.0, "asked_s": 50.0, "no_rule_s": 7.0, "unopened_s": 3.0}


def stored(hass_storage: dict[str, Any], data: Any) -> None:
    hass_storage[STORE_KEY] = {
        "version": STORE_VERSION,
        "minor_version": 1,
        "key": STORE_KEY,
        "data": data,
    }


async def restored(home: Home, hass_storage: dict[str, Any], zone: Any) -> dict[str, Any]:
    """Start with ``zone`` as the stored entry of z1, stop at once, and return what was saved."""
    stored(hass_storage, {"zones": {"z1": zone}})
    home.vt()
    home.add_zone("z1")
    await home.start()
    await home.stop()
    saved = hass_storage[STORE_KEY]["data"]["zones"]["z1"]
    assert isinstance(saved, dict)
    return saved


async def test_saved_totals_are_restored(home: Home, hass_storage: dict[str, Any]) -> None:
    assert await restored(home, hass_storage, dict(TOTALS)) == TOTALS


@pytest.mark.parametrize("bad", ["x", -1, -0.5, math.nan, True, False, None, [], 10**400, math.inf])
@pytest.mark.parametrize("field", ["run_s", "no_rule_s", "unopened_s"])
async def test_a_wrong_total_restores_as_zero(
    home: Home, hass_storage: dict[str, Any], field: str, bad: Any
) -> None:
    """Negative: text, negative, NaN, infinity, a bool, nothing, a list, a huge int: 0.0."""
    saved = await restored(home, hass_storage, {**TOTALS, field: bad})
    assert saved[field] == 0.0
    for other in TOTALS:
        if other != field and other != "asked_s":
            assert saved[other] == TOTALS[other]


@pytest.mark.parametrize("bad", ["x", -1, math.nan, True, None, 10**400])
async def test_a_wrong_asked_total_restores_as_zero(
    home: Home, hass_storage: dict[str, Any], bad: Any
) -> None:
    saved = await restored(home, hass_storage, {**TOTALS, "asked_s": bad})
    assert saved["asked_s"] == 0.0
    assert saved["run_s"] == 100.0


async def test_asking_never_exceeds_running_after_a_restore(
    home: Home, hass_storage: dict[str, Any]
) -> None:
    saved = await restored(home, hass_storage, {**TOTALS, "run_s": 50.0, "asked_s": 80.0})
    assert saved["run_s"] == 50.0
    assert saved["asked_s"] == 50.0


async def test_a_wrong_run_total_takes_the_asked_one_down_with_it(
    home: Home, hass_storage: dict[str, Any]
) -> None:
    saved = await restored(home, hass_storage, {**TOTALS, "run_s": "x", "asked_s": 80.0})
    assert saved["run_s"] == 0.0
    assert saved["asked_s"] == 0.0


async def test_the_never_totals_have_no_order_and_are_kept_as_they_are(
    home: Home, hass_storage: dict[str, Any]
) -> None:
    saved = await restored(home, hass_storage, {**TOTALS, "no_rule_s": 9.0, "unopened_s": 2.0})
    assert saved["no_rule_s"] == 9.0
    assert saved["unopened_s"] == 2.0
    saved = await restored(home, hass_storage, {**TOTALS, "no_rule_s": 2.0, "unopened_s": 9.0})
    assert saved["no_rule_s"] == 2.0
    assert saved["unopened_s"] == 9.0


@pytest.mark.parametrize("entry", [[], "text", 5, None, ["run_s"], True], ids=repr)
async def test_a_zone_entry_that_is_not_a_dict_is_skipped(
    home: Home, hass_storage: dict[str, Any], entry: Any
) -> None:
    saved = await restored(home, hass_storage, entry)
    assert saved == dict.fromkeys(TOTALS, 0.0)


async def test_a_missing_field_restores_as_zero(home: Home, hass_storage: dict[str, Any]) -> None:
    saved = await restored(home, hass_storage, {"run_s": 100.0})
    assert saved["run_s"] == 100.0
    assert saved["asked_s"] == 0.0
    assert saved["no_rule_s"] == 0.0
    assert saved["unopened_s"] == 0.0


@pytest.mark.parametrize("top", [[], "text", 5, None, {"zones": []}, {"zones": "x"}, {"other": 1}])
async def test_a_wrong_top_level_restores_nothing_and_warns_or_stays_quiet(
    home: Home,
    hass_storage: dict[str, Any],
    caplog: pytest.LogCaptureFixture,
    top: Any,
) -> None:
    """Negative: whatever the file holds, nothing is restored, the plugin starts and stops."""
    caplog.set_level(logging.DEBUG, logger=LOGGER)
    stored(hass_storage, top)
    home.vt()
    home.add_zone("z1")
    runtime = await home.start()
    assert runtime.failed is False
    await home.stop()
    saved = hass_storage[STORE_KEY]["data"]["zones"]["z1"]
    assert saved == dict.fromkeys(TOTALS, 0.0)
    # E3-31, each part on its own: a "zones" that is absent says nothing (nothing stored of it),
    # one that is not a mapping, or data that is not a mapping, says so once; None is no data
    warned = [m for m in messages(caplog, logging.WARNING) if "could not be restored" in m]
    quiet = top is None or (isinstance(top, dict) and "zones" not in top)
    assert len(warned) == (0 if quiet else 1)


@pytest.mark.parametrize("top", [[], "text", 5])
async def test_a_wrong_top_level_warns_once(
    home: Home,
    hass_storage: dict[str, Any],
    caplog: pytest.LogCaptureFixture,
    top: Any,
) -> None:
    caplog.set_level(logging.DEBUG, logger=LOGGER)
    stored(hass_storage, top)
    home.vt()
    await home.start()
    warnings = [m for m in messages(caplog, logging.WARNING) if "could not be restored" in m]
    assert len(warnings) == 1


async def test_a_load_error_restores_nothing_and_the_plugin_still_starts(
    home: Home, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG, logger=LOGGER)
    home.vt()
    home.add_zone("z1")
    with patch.object(Store, "async_load", AsyncMock(side_effect=OSError("disk gone"))):
        runtime = await home.start()
    assert runtime.failed is False
    assert snap(runtime).decision.reason in (HouseReason.NO_ZONE_DATA, HouseReason.STARTING)
    assert [m for m in messages(caplog, logging.WARNING) if "could not be restored" in m]


async def test_no_stored_file_is_a_clean_start(
    home: Home, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG, logger=LOGGER)
    home.vt()
    runtime = await home.start()
    assert runtime.failed is False
    assert [m for m in messages(caplog, logging.WARNING) if "could not be restored" in m] == []


async def test_the_totals_are_saved_at_stop_for_the_counted_zones_only(
    home: Home, hass_storage: dict[str, Any]
) -> None:
    stored(
        hass_storage,
        {"zones": {"z1": dict(TOTALS), "gone": dict(TOTALS), "z3": dict(TOTALS)}},
    )
    home.vt()
    home.add_zone("z1")
    home.add_zone("z3", counted=False)
    await home.start()
    await home.stop()
    saved = hass_storage[STORE_KEY]
    assert saved["version"] == STORE_VERSION
    assert set(saved["data"]["zones"]) == {"z1"}
    assert saved["data"]["zones"]["z1"] == TOTALS


async def test_a_zone_added_later_is_saved_too(home: Home, hass_storage: dict[str, Any]) -> None:
    home.vt()
    home.add_zone("z1")
    await home.start()
    home.add_zone("z2")
    home.link("z2")
    await home.advance(60)
    await home.stop()
    assert set(hass_storage[STORE_KEY]["data"]["zones"]) == {"z1", "z2"}


async def test_the_totals_are_scheduled_for_saving_after_an_evaluation(
    home: Home, hass_storage: dict[str, Any]
) -> None:
    """A delayed save is pending, so Home Assistant's final write (a clean shutdown) saves the
    totals of the counted zones without the plugin's own stop being reached."""
    home.vt()
    home.add_zone("z1")
    await home.start()
    home.link("z1")
    await home.advance(60)
    assert STORE_KEY not in hass_storage
    home.hass.bus.async_fire(EVENT_HOMEASSISTANT_FINAL_WRITE)
    await home.hass.async_block_till_done()
    assert STORE_KEY in hass_storage
    assert set(hass_storage[STORE_KEY]["data"]["zones"]) == {"z1"}


async def test_the_totals_reach_the_store_while_running_not_only_at_stop(
    home: Home, hass_storage: dict[str, Any]
) -> None:
    """With an evaluation every 30 s, a save that is only delayed is put off at each evaluation and
    never happens (Home Assistant's ``Store.async_delay_save``): the totals must be written at
    least every ``SAVE_DELAY_S`` of running, not only at stop (a crash would lose them)."""
    home.vt()
    home.add_zone("z1", on_percent=1.0)
    await home.start()
    home.link("z1")
    await home.advance(SAVE_DELAY_S + 120)
    assert STORE_KEY in hass_storage  # before any stop
    first = hass_storage[STORE_KEY]["data"]["zones"]["z1"]
    assert set(first) >= {"run_s", "asked_s", "no_rule_s", "unopened_s"}
    await home.advance(SAVE_DELAY_S + 60)
    second = hass_storage[STORE_KEY]["data"]["zones"]["z1"]
    assert second["run_s"] > first["run_s"]


async def test_a_save_that_fails_at_stop_warns_and_stop_returns(
    home: Home, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG, logger=LOGGER)
    home.vt()
    home.add_zone("z1")
    runtime = await home.start()
    with patch.object(Store, "async_save", AsyncMock(side_effect=OSError("disk full"))):
        await runtime.async_stop()
    assert [m for m in messages(caplog, logging.WARNING) if "could not be saved" in m]
    assert runtime.answer is Outcome.DEFER


async def test_a_delayed_save_firing_after_stop_never_raises(
    home: Home, hass_storage: dict[str, Any]
) -> None:
    home.vt()
    home.add_zone("z1")
    runtime = await home.start()
    home.link("z1")
    await home.advance(60)
    with patch.object(Store, "async_save", AsyncMock(side_effect=OSError("disk full"))):
        await runtime.async_stop()
    with loop_errors(home.hass) as caught:
        home.freezer.tick(timedelta(seconds=SAVE_DELAY_S + 1))
        async_fire_time_changed(home.hass, dt_util.utcnow())
        await home.hass.async_block_till_done()
    assert caught == []


async def test_nothing_more_is_saved_after_a_clean_stop(
    home: Home, hass_storage: dict[str, Any]
) -> None:
    home.vt()
    home.add_zone("z1")
    runtime = await home.start()
    home.link("z1")
    await home.advance(60)
    await runtime.async_stop()
    first = dict(hass_storage[STORE_KEY]["data"]["zones"])
    home.freezer.tick(timedelta(seconds=SAVE_DELAY_S + 1))
    async_fire_time_changed(home.hass, dt_util.utcnow())
    await home.hass.async_block_till_done()
    assert dict(hass_storage[STORE_KEY]["data"]["zones"]) == first


# --- unload ---------------------------------------------------------------------------------------


async def test_after_stop_nothing_is_evaluated_on_a_tick_or_an_event(home: Home) -> None:
    home.vt()
    home.add_boiler("off")
    home.add_zone("z1")
    runtime = await home.start()
    home.link("z1")
    await home.advance(720)
    calls = Counter()
    runtime.async_add_listener(calls)
    await runtime.async_stop()
    snapshot = runtime.snapshot
    await home.advance(120)
    set_state(home.hass, climate_entity("z1"), "off", is_ready=True, preset_mode="none")
    set_state(home.hass, BOILER, "on")
    await home.hass.async_block_till_done()
    runtime.async_evaluate()
    runtime.async_request_evaluation()
    await home.hass.async_block_till_done()
    assert calls.calls == 0
    assert runtime.snapshot is snapshot


async def test_after_stop_the_notify_is_cleared_and_the_factory_unregistered(home: Home) -> None:
    home.vt()
    home.add_zone("z1")
    runtime = await home.start()
    assert home.hass.data.get(NOTIFY_KEY) is not None
    link = home.link("z1")
    await home.hass.async_block_till_done()
    await runtime.async_stop()
    assert home.hass.data.get(NOTIFY_KEY) is None
    assert home.api.unregistered == [MANAGER_NAME]
    # VT's managers stay inert: a link call after the stop does nothing and raises nothing
    assert await link.refresh_state() is False
    assert link.stop_listening() is None
    await home.hass.async_block_till_done()


async def test_after_stop_the_answer_is_vt_decides_even_with_a_snapshot_that_said_heat(
    home: Home,
) -> None:
    home.vt()
    home.add_zone("z1")
    runtime = await home.start()
    home.link("z1")
    await home.advance(720)
    assert runtime.answer is Outcome.HEAT
    await runtime.async_stop()
    assert runtime.snapshot is not None
    assert runtime.snapshot.decision.outcome is Outcome.HEAT
    assert runtime.answer is Outcome.DEFER


async def test_stopping_twice_is_no_error(home: Home) -> None:
    home.vt()
    runtime = await home.start()
    await runtime.async_stop()
    await runtime.async_stop()
    assert runtime.answer is Outcome.DEFER
    assert home.api.unregistered.count(MANAGER_NAME) >= 1


async def test_stopping_a_runtime_that_never_started_is_no_error(home: Home) -> None:
    runtime = home.make()
    await runtime.async_stop()
    await runtime.async_stop()
    assert runtime.answer is Outcome.DEFER


async def test_a_notify_set_by_a_newer_runtime_is_not_cleared_by_the_older_one(
    home: Home,
) -> None:
    home.vt()
    old = await home.start()
    new = await home.start()
    notify = home.hass.data.get(NOTIFY_KEY)
    assert notify is not None
    await old.async_stop()
    assert home.hass.data.get(NOTIFY_KEY) is notify
    await new.async_stop()
    assert home.hass.data.get(NOTIFY_KEY) is None


async def test_a_new_runtime_after_a_stop_reads_the_same_links(home: Home) -> None:
    """The plugin's reload: VT keeps its managers; the next runtime reads them, registers again."""
    home.vt()
    home.add_zone("z1")
    old = await home.start()
    link = home.link("z1")
    await home.advance(60)
    assert view(old, "z1").linked is True
    await old.async_stop()
    new = await home.start()
    assert links(home.hass)["z1"] is link
    assert view(new, "z1").linked is True
    assert len(home.api.registered) == 2
    assert snap(new).registration is Registration.REGISTERED
    await home.advance(900)
    assert snap(new).decision.outcome is Outcome.HEAT


async def test_the_runtime_survives_vt_removing_its_api(home: Home) -> None:
    home.vt()
    home.add_zone("z1")
    runtime = await home.start()
    home.link("z1")
    await home.advance(720)
    del home.hass.data[VT_DOMAIN]
    await home.advance(60)
    assert runtime.failed is False
    # VT's API is gone, VT's climates are not: the factory is waiting, the zone still read
    assert snap(runtime).registration is Registration.WAITING
    assert view(runtime, "z1").linked is True
    assert view(runtime, "z1").problem is None
    assert runtime.answer is Outcome.HEAT


async def test_vt_leaving_the_components_is_vt_decides(home: Home) -> None:
    home.vt()
    home.add_zone("z1")
    runtime = await home.start()
    home.link("z1")
    await home.advance(720)
    home.hass.config.components.remove(VT_DOMAIN)
    await home.advance(30)
    assert snap(runtime).decision.outcome is Outcome.DEFER
    assert snap(runtime).decision.reason is HouseReason.VT_UNKNOWN


# --- the comparison with VT's boiler (E3a, plan-0.1-e3 §6.2, §8.2) ---

SETTLED_S = 750
"""Long enough for the start-up gate to open for a zone linked at the start (as the tests above)."""
NO_ASK = {"on_percent": 0.0, "active": False, "current_temperature": 21.0}


def compare_of(runtime: FgdRuntime) -> Any:
    return snap(runtime).compare


async def idle_house(home: Home, boiler: str | None) -> FgdRuntime:
    """One zone that asks nothing, the gate open, VT's boiler as given."""
    home.vt()
    home.add_boiler(boiler)
    home.add_zone("z1", **NO_ASK)
    runtime = await home.start()
    home.link("z1")
    await home.advance(SETTLED_S)
    assert snap(runtime).decision.outcome is Outcome.IDLE
    return runtime


async def asking_house(home: Home, boiler: str | None) -> FgdRuntime:
    """One zone that asks and is open, the gate open, VT's boiler as given."""
    home.vt()
    home.add_boiler(boiler)
    home.add_zone("z1", on_percent=1.0)
    runtime = await home.start()
    home.link("z1")
    await home.advance(SETTLED_S)
    assert snap(runtime).decision.outcome is Outcome.HEAT
    return runtime


async def test_vt_heating_while_the_zones_ask_nothing_counts_needless_call_minutes(
    home: Home,
) -> None:
    runtime = await idle_house(home, "on")
    assert compare_of(runtime).kind.value == "needless_call"
    before = compare_of(runtime).needless_s
    await home.advance(600)
    assert compare_of(runtime).needless_s - before == pytest.approx(600.0, abs=30.0)
    assert compare_of(runtime).waiting_s == 0.0
    assert compare_of(runtime).needless_spells == 1


async def test_the_plugin_heating_while_vt_is_off_counts_waiting_minutes(home: Home) -> None:
    runtime = await asking_house(home, "off")
    assert compare_of(runtime).kind.value == "zone_waiting"
    before = compare_of(runtime).waiting_s
    await home.advance(600)
    assert compare_of(runtime).waiting_s - before == pytest.approx(600.0, abs=30.0)
    assert compare_of(runtime).needless_s == 0.0
    assert compare_of(runtime).waiting_spells == 1


async def test_the_two_agreeing_counts_agreement_and_no_spell(home: Home) -> None:
    runtime = await asking_house(home, "on")
    before = compare_of(runtime).agree_s
    await home.advance(300)
    state = compare_of(runtime)
    assert state.kind.value == "agree"
    assert state.agree_s - before == pytest.approx(300.0, abs=30.0)
    assert state.needless_s == state.waiting_s == 0.0
    assert state.needless_spells == state.waiting_spells == 0


async def test_while_the_house_defers_the_time_is_not_compared(home: Home) -> None:
    home.vt()
    home.add_boiler("on")
    home.add_zone("z1", **NO_ASK)
    runtime = await home.start()
    home.link("z1")
    await home.advance(300)
    assert snap(runtime).decision.reason is HouseReason.STARTING
    state = compare_of(runtime)
    assert state.kind.value == "not_compared"
    assert state.unjudged_s == pytest.approx(300.0, abs=60.0)
    assert state.needless_s == state.waiting_s == state.agree_s == 0.0
    assert state.needless_spells == state.waiting_spells == 0


async def test_a_boiler_that_is_not_known_is_not_compared(home: Home) -> None:
    runtime = await idle_house(home, "unavailable")
    assert snap(runtime).central.boiler_on is None
    assert compare_of(runtime).kind.value == "not_compared"
    await home.advance(120)
    assert compare_of(runtime).needless_s == compare_of(runtime).waiting_s == 0.0
    assert compare_of(runtime).agree_s == 0.0


async def test_the_comparison_follows_a_change_of_vts_boiler(home: Home) -> None:
    runtime = await idle_house(home, "off")
    assert compare_of(runtime).kind.value == "agree"
    set_state(home.hass, BOILER, "on")
    await home.advance(120)
    assert compare_of(runtime).kind.value == "needless_call"
    assert compare_of(runtime).needless_spells == 1
    set_state(home.hass, BOILER, "off")
    await home.advance(60)
    assert compare_of(runtime).kind.value == "agree"
    set_state(home.hass, BOILER, "on")
    await home.advance(60)
    assert compare_of(runtime).needless_spells == 2


async def test_a_failed_evaluation_counts_no_time_in_any_total(home: Home) -> None:
    """E3-24: the time until the next success is in no total; the 10 minutes are shorter than
    the gap, so only this rule keeps them out."""
    runtime = await idle_house(home, "on")
    await home.advance(300)
    before = compare_of(runtime)
    assert before.kind.value == "needless_call"
    with patch.object(runtime_module, "read_central", side_effect=RuntimeError("boom")):
        await home.advance(600)
        assert runtime.failed is True
        assert snap(runtime).compare is before  # the snapshot is as it was
        assert runtime._compare.last is None  # the plan's field (§6.2): nothing carried over
    await home.advance(30)  # the first success: the time since the failure is not added
    assert runtime.failed is False
    after_first = compare_of(runtime)
    assert after_first.needless_s == before.needless_s
    assert after_first.unjudged_s == before.unjudged_s
    assert after_first.agree_s == before.agree_s
    assert after_first.waiting_s == before.waiting_s
    assert after_first.counted_since == before.counted_since
    await home.advance(60)
    assert compare_of(runtime).needless_s - before.needless_s == pytest.approx(60.0, abs=1.0)
    assert compare_of(runtime).needless_spells == before.needless_spells  # no new spell


async def test_a_failed_evaluation_makes_the_kind_not_compared_and_changes_nothing_else(
    home: Home,
) -> None:
    """E3-24 as amended: the kind found before the failure does not run on (not compared, its
    start unknown); what was last judged and every total stay."""
    runtime = await idle_house(home, "on")
    before = runtime._compare
    assert before.kind is Agreement.NEEDLESS_CALL
    assert before.since is not None
    with patch.object(runtime_module, "read_central", side_effect=RuntimeError("boom")):
        runtime.async_evaluate()
    assert runtime._compare == replace(before, last=None, kind=Agreement.NOT_COMPARED, since=None)
    assert runtime._compare.judged == before.judged


async def test_the_comparison_after_a_failed_stretch_starts_again_without_a_new_spell(
    home: Home,
) -> None:
    """Needless before, evaluations fail, needless after: the agreement is not compared with no
    start while failed; after the recovery its start is the recovery time, not the old one; the
    minutes and the spells are those of before (the failed stretch counts nowhere, and the same
    kind before and after is not a new spell)."""
    runtime = await idle_house(home, "on")
    await home.advance(300)
    before = compare_of(runtime)
    before_at = snap(runtime).at
    assert before.kind is Agreement.NEEDLESS_CALL
    with patch.object(runtime_module, "read_central", side_effect=RuntimeError("boom")):
        await home.advance(600)
        assert runtime.failed is True
        assert runtime._compare.kind is Agreement.NOT_COMPARED
        assert runtime._compare.since is None
    await home.advance(30)
    assert runtime.failed is False
    recovered = compare_of(runtime)
    assert recovered.kind is Agreement.NEEDLESS_CALL
    assert recovered.since is not None
    assert before.since is not None
    # the recovery, not t0: after the failed stretch, not later than the last evaluation
    assert recovered.since >= before_at + 600
    assert recovered.since <= snap(runtime).at
    assert recovered.needless_s == before.needless_s
    assert recovered.needless_spells == before.needless_spells
    assert recovered.waiting_spells == before.waiting_spells


COMPARE = {
    "counted_since": 1_700_000_000.0,
    "agree_s": 10.0,
    "needless_s": 600.0,
    "waiting_s": 120.0,
    "unjudged_s": 30.0,
    "needless_spells": 3,
    "waiting_spells": 2,
}
NOW_TS = 1_797_595_200.0  # 2026-12-18 12:00:00 UTC, the fixture's clock


async def restored_compare(
    home: Home, hass_storage: dict[str, Any], compare: Any, zones: Any = None
) -> dict[str, Any]:
    """Start (no zone: the house defers) with ``compare`` stored, stop at once, and return what
    was saved under "compare"."""
    stored(hass_storage, {"zones": {} if zones is None else zones, "compare": compare})
    home.vt()
    await home.start()
    await home.stop()
    saved = hass_storage[STORE_KEY]["data"]["compare"]
    assert isinstance(saved, dict)
    return saved


async def test_the_store_holds_the_comparison_with_its_seven_keys(
    home: Home, hass_storage: dict[str, Any]
) -> None:
    runtime = await idle_house(home, "on")
    await home.advance(300)
    await home.stop()
    saved = hass_storage[STORE_KEY]["data"]
    assert set(saved) == {"zones", "compare"}
    assert set(saved["compare"]) == set(COMPARE)
    live = compare_of(runtime)
    assert saved["compare"]["needless_s"] == live.needless_s > 0.0
    assert saved["compare"]["counted_since"] == live.counted_since
    assert saved["compare"]["needless_spells"] == 1
    assert "z1" in saved["zones"]  # the zones' part is as it was


async def test_a_saved_comparison_is_restored(home: Home, hass_storage: dict[str, Any]) -> None:
    assert await restored_compare(home, hass_storage, dict(COMPARE)) == COMPARE


async def test_a_restored_comparison_is_in_the_snapshot_and_the_count_goes_on(
    home: Home, hass_storage: dict[str, Any]
) -> None:
    stored(hass_storage, {"zones": {}, "compare": dict(COMPARE)})
    home.vt()
    runtime = await home.start()
    state = compare_of(runtime)
    assert state.counted_since == COMPARE["counted_since"]
    assert state.needless_s == COMPARE["needless_s"]
    assert state.waiting_s == COMPARE["waiting_s"]
    assert state.agree_s == COMPARE["agree_s"]
    assert state.needless_spells == 3
    assert state.waiting_spells == 2
    assert state.kind.value == "not_compared"  # the house defers: VT has no zone here
    await home.advance(120)
    assert compare_of(runtime).unjudged_s > COMPARE["unjudged_s"]
    assert compare_of(runtime).needless_s == COMPARE["needless_s"]


async def test_the_kind_the_last_and_the_spell_are_not_restored(
    home: Home, hass_storage: dict[str, Any]
) -> None:
    """A spell does not continue across a restart: what the store may hold beyond the seven keys
    is not read, and not written back."""
    extra = {
        **COMPARE,
        "last": NOW_TS - 5.0,
        "kind": "needless_call",
        "since": 5.0,
        "judged": "needless_call",
    }
    stored(hass_storage, {"zones": {}, "compare": extra})
    home.vt()
    runtime = await home.start()
    state = compare_of(runtime)
    assert state.judged is None
    assert state.kind.value == "not_compared"
    assert state.since == pytest.approx(NOW_TS, abs=2.0)
    await home.stop()
    assert set(hass_storage[STORE_KEY]["data"]["compare"]) == set(COMPARE)


async def test_no_stored_comparison_starts_at_zero_without_a_warning(
    home: Home, hass_storage: dict[str, Any], caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG, logger=LOGGER)
    stored(hass_storage, {"zones": {"z1": dict(TOTALS)}})
    home.vt()
    home.add_zone("z1")
    runtime = await home.start()
    state = compare_of(runtime)
    assert state.needless_s == state.waiting_s == state.agree_s == 0.0
    assert state.needless_spells == state.waiting_spells == 0
    assert [m for m in messages(caplog, logging.WARNING) if "could not be restored" in m] == []


@pytest.mark.parametrize("bad", ["x", 5, [], True, 1.5], ids=repr)
async def test_a_comparison_that_is_not_a_mapping_restarts_and_warns_once(
    home: Home, hass_storage: dict[str, Any], caplog: pytest.LogCaptureFixture, bad: Any
) -> None:
    caplog.set_level(logging.DEBUG, logger=LOGGER)
    saved = await restored_compare(home, hass_storage, bad, zones={"z1": dict(TOTALS)})
    assert saved["needless_s"] == saved["waiting_s"] == saved["agree_s"] == 0.0
    assert saved["needless_spells"] == saved["waiting_spells"] == 0
    warnings = [
        m
        for m in messages(caplog, logging.WARNING)
        if "could not be restored" in m and "comparison" in m
    ]
    assert len(warnings) == 1


@pytest.mark.parametrize("field", ["agree_s", "needless_s", "waiting_s", "unjudged_s"])
@pytest.mark.parametrize(
    "bad", [-1, -0.5, math.nan, math.inf, "5", True, False, None, [], 10**400], ids=repr
)
async def test_a_wrong_comparison_total_restores_as_zero(
    home: Home, hass_storage: dict[str, Any], field: str, bad: Any
) -> None:
    """Negative: a negative, NaN, infinite, text, bool, missing, list or huge total is 0.0; the
    others are kept."""
    saved = await restored_compare(home, hass_storage, {**COMPARE, field: bad})
    assert saved[field] == 0.0
    for other in ("agree_s", "needless_s", "waiting_s", "unjudged_s"):
        if other != field:
            assert saved[other] == COMPARE[other]


@pytest.mark.parametrize("field", ["needless_spells", "waiting_spells"])
@pytest.mark.parametrize("bad", [2.5, 3.0, True, -1, "3", None, [], math.nan, 10**400], ids=repr)
async def test_a_wrong_spell_count_restores_as_zero(
    home: Home, hass_storage: dict[str, Any], field: str, bad: Any
) -> None:
    saved = await restored_compare(home, hass_storage, {**COMPARE, field: bad})
    assert saved[field] == 0
    assert isinstance(saved[field], int)
    other = "waiting_spells" if field == "needless_spells" else "needless_spells"
    assert saved[other] == COMPARE[other]


@pytest.mark.parametrize("bad", [True, False, "x", math.nan, math.inf, 10**400, [], None], ids=repr)
async def test_a_counted_since_that_is_not_a_finite_number_is_not_restored(
    home: Home, hass_storage: dict[str, Any], bad: Any
) -> None:
    """Not restored (None): the first evaluation then starts the count now."""
    saved = await restored_compare(home, hass_storage, {**COMPARE, "counted_since": bad})
    assert saved["counted_since"] == pytest.approx(NOW_TS, abs=2.0)
    assert saved["needless_s"] == COMPARE["needless_s"]


async def test_a_missing_comparison_field_restores_as_zero(
    home: Home, hass_storage: dict[str, Any]
) -> None:
    saved = await restored_compare(home, hass_storage, {"needless_s": 600.0})
    assert saved["needless_s"] == 600.0
    assert saved["waiting_s"] == 0.0
    assert saved["needless_spells"] == 0
    assert saved["counted_since"] == pytest.approx(NOW_TS, abs=2.0)


async def test_an_integer_total_is_a_total(home: Home, hass_storage: dict[str, Any]) -> None:
    saved = await restored_compare(home, hass_storage, {**COMPARE, "needless_s": 600})
    assert saved["needless_s"] == 600.0


async def test_a_broken_zones_part_does_not_block_the_comparison(
    home: Home, hass_storage: dict[str, Any], caplog: pytest.LogCaptureFixture
) -> None:
    """E3-31: each part is restored on its own."""
    caplog.set_level(logging.DEBUG, logger=LOGGER)
    stored(hass_storage, {"zones": "x", "compare": dict(COMPARE)})
    home.vt()
    home.add_zone("z1")
    await home.start()
    await home.stop()
    saved = hass_storage[STORE_KEY]["data"]
    assert saved["zones"]["z1"] == dict.fromkeys(TOTALS, 0.0)
    assert saved["compare"] == COMPARE
    warnings = [m for m in messages(caplog, logging.WARNING) if "could not be restored" in m]
    assert len(warnings) == 1
    assert "check totals" in warnings[0]


async def test_a_broken_comparison_part_does_not_block_the_zones(
    home: Home, hass_storage: dict[str, Any], caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG, logger=LOGGER)
    stored(hass_storage, {"zones": {"z1": dict(TOTALS)}, "compare": []})
    home.vt()
    home.add_zone("z1")
    await home.start()
    await home.stop()
    saved = hass_storage[STORE_KEY]["data"]
    assert saved["zones"]["z1"] == TOTALS
    assert saved["compare"]["needless_s"] == 0.0
    assert saved["compare"]["needless_spells"] == 0
    warnings = [m for m in messages(caplog, logging.WARNING) if "could not be restored" in m]
    assert len(warnings) == 1
    assert "comparison" in warnings[0]


async def test_both_parts_broken_warn_once_each(
    home: Home, hass_storage: dict[str, Any], caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG, logger=LOGGER)
    stored(hass_storage, {"zones": [], "compare": "x"})
    home.vt()
    runtime = await home.start()
    assert runtime.failed is False
    warnings = [m for m in messages(caplog, logging.WARNING) if "could not be restored" in m]
    assert len(warnings) == 2
    assert sum("comparison" in m for m in warnings) == 1


async def test_a_missing_zones_part_is_silent_and_the_comparison_is_restored(
    home: Home, hass_storage: dict[str, Any], caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG, logger=LOGGER)
    stored(hass_storage, {"compare": dict(COMPARE)})
    home.vt()
    home.add_zone("z1")
    await home.start()
    await home.stop()
    saved = hass_storage[STORE_KEY]["data"]
    assert saved["zones"]["z1"] == dict.fromkeys(TOTALS, 0.0)
    assert saved["compare"] == COMPARE
    assert [m for m in messages(caplog, logging.WARNING) if "could not be restored" in m] == []


@pytest.mark.parametrize("data", [[], "text", 5, None], ids=repr)
async def test_data_that_is_not_a_mapping_restores_nothing_with_todays_warning(
    home: Home, hass_storage: dict[str, Any], caplog: pytest.LogCaptureFixture, data: Any
) -> None:
    caplog.set_level(logging.DEBUG, logger=LOGGER)
    stored(hass_storage, data)
    home.vt()
    runtime = await home.start()
    assert runtime.failed is False
    state = compare_of(runtime)
    assert state.needless_s == state.waiting_s == state.agree_s == 0.0
    warnings = [m for m in messages(caplog, logging.WARNING) if "could not be restored" in m]
    assert len(warnings) == (0 if data is None else 1)  # None: no data, as a clean start
    assert all("check totals" in m for m in warnings)


async def test_a_load_error_restores_neither_part(
    home: Home, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG, logger=LOGGER)
    home.vt()
    with patch.object(Store, "async_load", AsyncMock(side_effect=OSError("disk gone"))):
        runtime = await home.start()
    assert runtime.failed is False
    assert compare_of(runtime).needless_s == 0.0
    assert [m for m in messages(caplog, logging.WARNING) if "could not be restored" in m]


async def test_a_store_older_than_the_last_state_shown_is_the_new_start(
    home: Home, hass_storage: dict[str, Any]
) -> None:
    """After a crash the stored total may be lower than what was shown: it is taken as it is —
    never refused, never reset to zero."""
    runtime = await idle_house(home, "on")
    await home.advance(900)
    shown = compare_of(runtime).needless_s
    await home.stop()
    stored(hass_storage, {"zones": {}, "compare": {**COMPARE, "needless_s": shown - 300.0}})
    again = await home.start()
    assert compare_of(again).needless_s == shown - 300.0
    assert compare_of(again).counted_since == COMPARE["counted_since"]


# --- ZoneView: the asking share and the run time ---


async def test_a_view_carries_the_asking_share_and_the_run_time_of_the_zones_totals(
    home: Home,
) -> None:
    runtime = await asking_house(home, "on")
    await home.advance(300)
    zone = view(runtime, "z1")
    totals = runtime.totals["zones"]["z1"]
    assert zone.run_s == totals["run_s"] > 0.0
    assert zone.asking_share is not None
    assert zone.asking_share == pytest.approx(totals["asked_s"] / totals["run_s"])
    assert 0.0 < zone.asking_share <= 1.0


async def test_a_view_before_any_run_time_has_no_asking_share(home: Home) -> None:
    home.vt()
    home.add_zone("z1")
    runtime = await home.start()
    zone = view(runtime, "z1")
    assert zone.run_s == 0.0
    assert zone.asking_share is None


async def test_a_view_after_a_restore_starts_from_the_restored_totals(
    home: Home, hass_storage: dict[str, Any]
) -> None:
    stored(hass_storage, {"zones": {"z1": {**TOTALS, "run_s": 200.0, "asked_s": 50.0}}})
    home.vt()
    home.add_zone("z1")
    runtime = await home.start()
    zone = view(runtime, "z1")
    assert zone.run_s == 200.0
    assert zone.asking_share == 0.25


def test_the_new_fields_come_last_with_their_defaults() -> None:
    fields = ZoneView.__dataclass_fields__
    assert fields["asking_share"].default is None
    assert fields["run_s"].default == 0.0
    assert list(fields)[-2:] == ["asking_share", "run_s"]
    assert list(Snapshot.__dataclass_fields__)[-1] == "compare"


# --- the totals, read-only ---


async def test_the_totals_are_a_read_only_view_equal_to_what_the_store_writes(
    home: Home, hass_storage: dict[str, Any]
) -> None:
    runtime = await asking_house(home, "on")
    await home.advance(120)
    totals = runtime.totals
    with pytest.raises(TypeError):
        totals["zones"] = {}  # type: ignore[index]
    with pytest.raises(AttributeError):
        runtime.totals = {}  # type: ignore[misc]
    await home.stop()
    assert dict(runtime.totals) == hass_storage[STORE_KEY]["data"]
    assert set(runtime.totals) == {"zones", "compare"}


# --- the entry, the platforms and a failure ---


async def test_a_setup_that_fails_at_the_platforms_stops_the_runtime_and_reraises(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    hass_storage: dict[str, Any],
) -> None:
    """E3-28: the runtime has started when forwarding the platforms raises: it is stopped (no
    timer, the factory unregistered, the totals saved) and Home Assistant sees the error."""
    freezer.move_to("2026-12-18 12:00:00+00:00")
    api = FakeApi()
    store_api(hass, api)
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    with patch.object(
        ConfigEntries, "async_forward_entry_setups", AsyncMock(side_effect=RuntimeError("boom"))
    ):
        assert not await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_ERROR
    runtime = entry.runtime_data
    assert isinstance(runtime, FgdRuntime)
    assert runtime.stopped is True
    assert runtime.answer is Outcome.DEFER
    assert api.unregistered == [MANAGER_NAME]
    assert hass.data.get(NOTIFY_KEY) is None
    assert STORE_KEY in hass_storage  # the totals saved at the stop
    at = runtime.snapshot.at if runtime.snapshot is not None else None
    freezer.tick(timedelta(seconds=TICK.total_seconds() * 3))
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done()
    assert (runtime.snapshot.at if runtime.snapshot is not None else None) == at


# --- the reset of a zone that keeps asking (E3b, plan-0.1-e3 §6.2, §8.7) ---
#
# ``reset_rogue`` is called by the repair's fix flow once the user confirms. It sets one zone's
# run and asking time back to zero (the never totals reset themselves, other zones are not
# touched), evaluates at once so the snapshot and the totals follow, and never calls
# ``Store.async_save``: the totals go through the usual delayed save.

KEEPING = {"run_s": 1000.0, "asked_s": 900.0, "no_rule_s": 7.0, "unopened_s": 3.0}
"""A zone that has asked for nine tenths of its run time; the never totals are small numbers."""


def quick_checks() -> Settings:
    """The checks' minimum run time and hold made short, so a zone is flagged within a test (read
    from the defaults, never a copied number)."""
    return Settings(checks=replace(CheckParams(), rogue_min_run_s=100.0, rogue_hold_s=60.0))


async def rogue_house(home: Home, hass_storage: dict[str, Any], *, two: bool = False) -> FgdRuntime:
    """z1 (and z2) asking, open, with stored totals over the share; flagged after a few ticks."""
    stored(
        hass_storage,
        {"zones": {"z1": dict(KEEPING), "z2": {**KEEPING, "run_s": 2000.0, "asked_s": 1800.0}}},
    )
    home.vt()
    home.add_boiler("off")
    home.add_zone("z1", on_percent=1.0)
    if two:
        home.add_zone("z2", on_percent=1.0)
    runtime = await home.start(quick_checks())
    home.link("z1")
    if two:
        home.link("z2")
    await home.advance(SETTLED_S + 120)
    assert view(runtime, "z1").rogue is True
    return runtime


def zone_totals(runtime: FgdRuntime, uid: str) -> dict[str, float]:
    zones = runtime.totals["zones"]
    return dict(zones[uid])  # type: ignore[index, call-overload]


async def test_a_reset_sets_the_run_and_asking_time_to_zero_and_the_flag_goes(
    home: Home, hass_storage: dict[str, Any]
) -> None:
    runtime = await rogue_house(home, hass_storage)
    before = zone_totals(runtime, "z1")
    assert before["run_s"] > KEEPING["run_s"]
    assert before["asked_s"] > 0.0
    assert view(runtime, "z1").asking_share is not None
    assert runtime.reset_rogue("z1") is True
    zone = view(runtime, "z1")
    assert zone.rogue is False
    assert zone.run_s == 0.0
    assert zone.asking_share is None
    after = zone_totals(runtime, "z1")
    assert after["run_s"] == 0.0
    assert after["asked_s"] == 0.0


async def test_a_reset_leaves_the_never_totals_and_the_other_zones_alone(
    home: Home, hass_storage: dict[str, Any]
) -> None:
    runtime = await rogue_house(home, hass_storage, two=True)
    z1_before, z2_before = zone_totals(runtime, "z1"), zone_totals(runtime, "z2")
    assert runtime.reset_rogue("z1") is True
    z1_after = zone_totals(runtime, "z1")
    assert (z1_after["no_rule_s"], z1_after["unopened_s"]) == (
        z1_before["no_rule_s"],
        z1_before["unopened_s"],
    )
    assert zone_totals(runtime, "z2") == z2_before
    other = view(runtime, "z2")
    assert other.run_s == z2_before["run_s"]
    assert other.rogue is True  # the other zone keeps its flag


async def test_a_reset_evaluates_once_so_the_listeners_see_it_and_the_comparison_goes_on(
    home: Home, hass_storage: dict[str, Any]
) -> None:
    runtime = await rogue_house(home, hass_storage)
    calls = Counter()
    runtime.async_add_listener(calls)
    at = snap(runtime).at
    before = snap(runtime).compare
    assert runtime.reset_rogue("z1") is True
    assert calls.calls == 1
    assert snap(runtime).at >= at
    assert snap(runtime).compare.counted_since == before.counted_since
    assert runtime.failed is False


async def test_the_zone_asks_again_from_zero_after_a_reset_not_from_the_old_totals(
    home: Home, hass_storage: dict[str, Any]
) -> None:
    runtime = await rogue_house(home, hass_storage)
    assert runtime.reset_rogue("z1") is True
    await home.advance(120)
    zone = view(runtime, "z1")
    assert 0.0 < zone.run_s <= 120.0 + TICK.total_seconds()
    assert zone.asking_share is not None
    assert zone.asking_share <= 1.0
    assert zone.run_s < KEEPING["run_s"]  # counted again from zero, not from the old totals


async def latched_house(home: Home, on_percent: float) -> FgdRuntime:
    """z1 open and at the given demand, the default checks, run for a while past the start."""
    home.vt()
    home.add_boiler("off")
    home.add_zone("z1", on_percent=on_percent)
    runtime = await home.start()
    home.link("z1")
    await home.advance(SETTLED_S + 120)
    return runtime


async def test_after_a_reset_a_zone_still_at_full_demand_counts_asking_time_at_once(
    home: Home,
) -> None:
    """The latch is kept (G36's reset request: over 95 %): the next interval is asking time, so
    the share is whole from the first tick, not zero until the demand is seen again."""
    runtime = await latched_house(home, 1.0)
    assert view(runtime, "z1").asking_share is not None
    assert runtime.reset_rogue("z1") is True
    assert view(runtime, "z1").run_s == 0.0  # the totals restart from zero
    await home.advance(60)
    totals = zone_totals(runtime, "z1")
    assert 0.0 < totals["run_s"] <= 60.0 + TICK.total_seconds()
    assert totals["asked_s"] == pytest.approx(totals["run_s"])
    assert view(runtime, "z1").asking_share == pytest.approx(1.0)


async def test_after_a_reset_a_zone_latched_and_now_between_85_and_95_percent_asks_at_once(
    home: Home,
) -> None:
    """The latch (set over 95 %, released under 85 %) is kept by the reset: a zone at 90 % that
    was latched before it counts asking time at once, with its totals restarted from zero."""
    runtime = await latched_house(home, 1.0)
    home.fakes["z1"].on_percent = 0.9  # between the release and the start: the latch holds
    await home.advance(120)
    before = zone_totals(runtime, "z1")
    assert before["asked_s"] > 0.0  # it asked while it was at full demand and after
    assert runtime.reset_rogue("z1") is True
    zone = view(runtime, "z1")
    assert (zone.run_s, zone.asking_share) == (0.0, None)
    await home.advance(60)
    totals = zone_totals(runtime, "z1")
    assert 0.0 < totals["run_s"] <= 60.0 + TICK.total_seconds()
    assert totals["asked_s"] == pytest.approx(totals["run_s"])
    assert totals["run_s"] < before["run_s"]


async def test_after_a_reset_a_zone_that_was_never_latched_in_that_band_asks_nothing(
    home: Home,
) -> None:
    """Negative: at 90 % from the start the latch was never set; the reset does not set it: the
    zone runs and its asking time stays zero."""
    runtime = await latched_house(home, 0.9)
    assert zone_totals(runtime, "z1")["asked_s"] == 0.0
    assert runtime.reset_rogue("z1") is True
    await home.advance(60)
    totals = zone_totals(runtime, "z1")
    assert totals["run_s"] > 0.0
    assert totals["asked_s"] == 0.0


async def test_a_reset_is_logged_at_info_with_the_zones_title(
    home: Home, hass_storage: dict[str, Any], caplog: pytest.LogCaptureFixture
) -> None:
    runtime = await rogue_house(home, hass_storage)
    caplog.set_level(logging.DEBUG, logger=LOGGER)
    caplog.clear()
    assert runtime.reset_rogue("z1") is True
    infos = [m for m in messages(caplog, logging.INFO) if "Zone z1" in m]
    assert len(infos) == 1


async def test_a_reset_writes_the_zeros_through_the_delayed_save_and_never_through_async_save(
    home: Home, hass_storage: dict[str, Any]
) -> None:
    runtime = await rogue_house(home, hass_storage)
    with patch.object(Store, "async_save", AsyncMock(side_effect=AssertionError("async_save"))):
        assert runtime.reset_rogue("z1") is True
        await home.advance(SAVE_DELAY_S + 60)
        written = hass_storage[STORE_KEY]["data"]["zones"]["z1"]
        # written by the delayed save after the reset: the time since it, not the old totals
        assert written["run_s"] <= SAVE_DELAY_S + 60 + TICK.total_seconds()
        assert written["asked_s"] <= written["run_s"]
        assert written["run_s"] < KEEPING["run_s"]
        assert runtime.failed is False


async def test_a_reset_taken_before_the_last_save_is_in_the_stop_save(
    home: Home, hass_storage: dict[str, Any]
) -> None:
    runtime = await rogue_house(home, hass_storage)
    assert runtime.reset_rogue("z1") is True
    await home.stop()
    saved = hass_storage[STORE_KEY]["data"]["zones"]["z1"]
    assert saved["run_s"] == 0.0
    assert saved["asked_s"] == 0.0


async def test_a_zone_that_is_not_counted_cannot_be_reset_and_nothing_changes(
    home: Home, hass_storage: dict[str, Any], caplog: pytest.LogCaptureFixture
) -> None:
    runtime = await rogue_house(home, hass_storage)
    calls = Counter()
    runtime.async_add_listener(calls)
    totals = {uid: zone_totals(runtime, uid) for uid in ("z1",)}
    snapshot = snap(runtime)
    caplog.set_level(logging.DEBUG, logger=LOGGER)
    caplog.clear()
    assert runtime.reset_rogue("not_a_zone") is False
    assert calls.calls == 0
    assert snap(runtime) is snapshot
    assert {uid: zone_totals(runtime, uid) for uid in totals} == totals
    assert not [m for m in messages(caplog, logging.INFO) if "starts again" in m]


@pytest.mark.parametrize("unique_id", [None, 5, 1.5, "", "Z1", "z1 ", True], ids=repr)
async def test_a_wrong_unique_id_is_no_zone_and_resets_nothing(
    home: Home, hass_storage: dict[str, Any], unique_id: Any
) -> None:
    """Negative: whatever the caller hands over, no zone's totals change and nothing is raised."""
    runtime = await rogue_house(home, hass_storage)
    totals = zone_totals(runtime, "z1")
    assert runtime.reset_rogue(unique_id) is False
    assert zone_totals(runtime, "z1") == totals
    assert view(runtime, "z1").rogue is True


async def test_a_zone_unticked_in_vt_cannot_be_reset(
    home: Home, hass_storage: dict[str, Any]
) -> None:
    runtime = await rogue_house(home, hass_storage, two=True)
    entries = home.hass.config_entries.async_entries(VT_DOMAIN)
    entry = next(e for e in entries if e.entry_id == "z2")
    home.hass.config_entries.async_update_entry(
        entry, data={**entry.data, "used_by_controls_central_boiler": False}
    )
    await home.advance(60)
    assert "z2" not in {z.unique_id for z in snap(runtime).zones}
    assert runtime.reset_rogue("z2") is False
    assert runtime.reset_rogue("z1") is True


async def test_nothing_can_be_reset_after_stop(home: Home, hass_storage: dict[str, Any]) -> None:
    runtime = await rogue_house(home, hass_storage)
    await runtime.async_stop()
    saved = dict(hass_storage[STORE_KEY]["data"]["zones"]["z1"])
    snapshot = snap(runtime)
    assert runtime.reset_rogue("z1") is False
    assert snap(runtime) is snapshot
    assert zone_totals(runtime, "z1")["run_s"] > 0.0
    assert hass_storage[STORE_KEY]["data"]["zones"]["z1"] == saved
    assert runtime.answer is Outcome.DEFER


async def test_a_runtime_that_has_not_started_cannot_reset_anything(home: Home) -> None:
    runtime = home.make()
    assert runtime.reset_rogue("z1") is False
    assert runtime.snapshot is None


async def test_a_reset_twice_in_a_row_is_harmless(home: Home, hass_storage: dict[str, Any]) -> None:
    runtime = await rogue_house(home, hass_storage)
    assert runtime.reset_rogue("z1") is True
    assert runtime.reset_rogue("z1") is True
    zone = view(runtime, "z1")
    assert zone.run_s == 0.0
    assert zone.asking_share is None


async def test_a_reset_while_the_evaluation_fails_does_not_raise_into_the_caller(
    home: Home, hass_storage: dict[str, Any]
) -> None:
    runtime = await rogue_house(home, hass_storage)
    with patch.object(runtime_module, "read_central", side_effect=RuntimeError("boom")):
        result = runtime.reset_rogue("z1")
    assert result is True  # the zone had its totals; the failed evaluation is the runtime's
    assert runtime.answer is Outcome.DEFER  # VT decides while the evaluation fails
    await home.advance(60)  # the next evaluations succeed again
    assert runtime.failed is False


async def test_a_reset_writes_nothing_to_vt(home: Home, hass_storage: dict[str, Any]) -> None:
    runtime = await rogue_house(home, hass_storage)
    calls: list[Event] = []

    @callback
    def record(event: Event) -> None:
        calls.append(event)

    home.hass.bus.async_listen(EVENT_CALL_SERVICE, record)
    states = {s.entity_id: (s.state, dict(s.attributes)) for s in home.hass.states.async_all()}
    assert runtime.reset_rogue("z1") is True
    await home.hass.async_block_till_done()
    assert calls == []
    assert {
        s.entity_id: (s.state, dict(s.attributes)) for s in home.hass.states.async_all()
    } == states
