"""The house's loop and its answer to VT: start, evaluations, events, what VT gets when it asks, the
requests that make VT follow, the log, robustness, the totals' storage, unload, settings.

Written from plan-0.1 item G (§2 with D-7, §4, §7.5, §8, §9 "4 runtime"), not from the code. VT is
stood in for by ``tests/vt_fakes.py``: ``DeciderApi`` (the real ``vtherm_api`` 0.15.0 API with only
the core's hook overridden) and ``FakeBoiler`` (VT's central boiler: thresholds, ``is_on``, the
delay, queued decisions), fake thermostat runtimes the test links through the plugin's factory, and
Home Assistant's registry and entries dressed as VT's would be. There is no observing mode (D-7):
a working plugin always answers heat or no heat; ``None`` only when it does not work.

Two clocks, as in the plugin: the zones, the house, the answer and VT's questions are timed on the
loop's time (a ``FakeClock`` the test moves); the age of what VT reports, the checks, the comparison
and what is shown go by the time of day (the frozen one). ``Home.advance`` moves both together and
fires the loop's timer. Every test asserts what VT gets or does: the command, the boiler's own
commands, the requests, no crash.
"""

from __future__ import annotations

import asyncio
import logging
import math
from collections.abc import Callable
from contextlib import suppress
from dataclasses import fields, replace
from datetime import timedelta
from enum import StrEnum
from itertools import pairwise
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import (
    ConfigEntries,
    ConfigEntryDisabler,
    ConfigEntryState,
)
from homeassistant.const import (
    EVENT_CALL_SERVICE,
    EVENT_COMPONENT_LOADED,
    EVENT_HOMEASSISTANT_FINAL_WRITE,
)
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from custom_components.vtherm_zone_boiler_demand import runtime as runtime_module
from custom_components.vtherm_zone_boiler_demand.const import DOMAIN
from custom_components.vtherm_zone_boiler_demand.core.answer import (
    ANSWER_MAX_AGE_S,
    FOLLOW_MARGIN_S,
    RECOVER_S,
)
from custom_components.vtherm_zone_boiler_demand.core.compare import Agreement
from custom_components.vtherm_zone_boiler_demand.core.heat import START_PROOF_S
from custom_components.vtherm_zone_boiler_demand.core.held_off import UNREADABLE_S, Signal
from custom_components.vtherm_zone_boiler_demand.core.house import (
    HouseReason,
    Outcome,
    Role,
)
from custom_components.vtherm_zone_boiler_demand.core.params import (
    NO_SAFETY_DELAY_S,
    CheckParams,
    HeatParams,
    HeldOffParams,
    HouseParams,
    Keep,
    Way,
    ZoneParams,
    ZoneSettings,
)
from custom_components.vtherm_zone_boiler_demand.core.reading import Problem
from custom_components.vtherm_zone_boiler_demand.core.zone import Block
from custom_components.vtherm_zone_boiler_demand.held_off import held_off_signal
from custom_components.vtherm_zone_boiler_demand.issues import WATCHER_KEY, IssueWatcher
from custom_components.vtherm_zone_boiler_demand.runtime import (
    DEBOUNCE_S,
    SAVE_DELAY_S,
    STORE_KEY,
    STORE_VERSION,
    TICK,
    ControlView,
    Settings,
    Snapshot,
    ZbdRuntime,
    ZoneView,
)
from custom_components.vtherm_zone_boiler_demand.vt_boundary import DeciderStatus, read_central
from custom_components.vtherm_zone_boiler_demand.zones import (
    MANAGER_NAME,
    NOTIFY_KEY,
    Registration,
    ZoneLinkFactory,
    links,
)
from tests.vt_fakes import (
    ABSENT,
    DELAY_KEY,
    THRESHOLD_ENTITIES,
    VT_DOMAIN,
    Counter,
    FakeApi,
    FakeClock,
    FakeRuntime,
    FakeUnderlying,
    FakeValve,
    OtherDecider,
    RecordingApi,
    add_threshold,
    add_vt_entry,
    central_infos,
    climate_entity,
    decider_api,
    loop_errors,
    replace_api,
    reset_vtherm_api_class,
    set_state,
    store_api,
)

LOGGER = "custom_components.vtherm_zone_boiler_demand"
SELECT = "select.test_central_mode"
BOILER_SENSOR = "binary_sensor.test_central_boiler"
SAFETY_DELAY_MIN = 60
"""The safety delay the fake zones carry: a temperature older than this is stale."""
OPENING_S = ZoneParams().opening_s
PERSIST_S = ZoneParams().persist_s
ALLOWED_S = FOLLOW_MARGIN_S
"""How long VT's boiler may differ from the command before VT is asked again (no delay)."""
NO_ASK = {"on_percent": 0.0, "active": False, "current_temperature": 21.0}
"""A zone that asks nothing in either way: warm, no demand, its valve closed."""
BY_TEMPERATURE = ZoneSettings(way=Way.TEMPERATURE)
BY_PERCENT = ZoneSettings(way=Way.PERCENT)
KILOWATT = {"device_power": 1000, "power_unit": "W"}
"""A zone's power, as its VT entry holds it."""
PROOF_S = START_PROOF_S + TICK.total_seconds()
"""How long a start that does not come true may bring a question at each evaluation."""
SETTLED_S = 150
"""Long enough for VT to have followed and for the follow-up request to have found it so."""


@pytest.fixture(autouse=True)
def _fresh_vt_api_class() -> Any:
    reset_vtherm_api_class()
    yield
    reset_vtherm_api_class()


# --- VT's API as these tests need it ----------------------------------------------------------


class TimedApi(RecordingApi):
    """A ``RecordingApi`` that notes when the plugin asked VT to decide again, and whether it did
    so from inside VT's question (which VT refuses)."""

    def __init__(self) -> None:
        super().__init__()
        self.clock: Callable[[], float] = FakeClock()
        self.asked_at: list[float] = []
        """Every request, accepted or not."""
        self.accepted_at: list[float] = []
        self.requested_in_answer = 0

    def request_central_boiler_decision(self) -> None:
        if getattr(self.boiler, "_in_answer", False):
            self.requested_in_answer += 1
        self.asked_at.append(self.clock())
        super().request_central_boiler_decision()
        self.accepted_at.append(self.clock())


class NoManagerApi(TimedApi):
    """VT's API after a restart into a version that takes no feature manager of the plugin: the
    decider's side works, the zones cannot be read. It shares the old API's boiler."""

    def register_feature_manager(self, factory: Any) -> None:
        raise RuntimeError("this VT takes no feature manager")


def take_over(new: TimedApi, old: TimedApi) -> None:
    """``new`` is the API VT stores from now on: the same boiler, the same clock."""
    new.boiler = old.boiler
    old.boiler.api = new
    new.clock = old.clock


# --- the house the tests stand up -------------------------------------------------------------


class Home:
    """VT's side of a house, as fakes: an API with VT's central boiler, zones with their entries and
    runtimes; and the plugin's runtime beside them."""

    def __init__(self, hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
        self.hass = hass
        self.freezer = freezer
        self.clock = FakeClock(1000.0)
        self.api: TimedApi | None = None
        self.fakes: dict[str, FakeRuntime] = {}
        self.silent: set[str] = set()
        """Zones whose temperature sensor reports no more: VT's clock for them stands still."""
        self.way: Way | None = Way.TEMPERATURE
        """The way of calling chosen for every zone the settings say nothing of; None: nobody has
        chosen one."""
        self.delay_s = 0.0
        """VT's activation delay in the zones' settings, so a valve's time (``valve_time``)."""
        self.runtimes: list[ZbdRuntime] = []
        self.cleanups: list[Callable[[], None]] = []
        """What the test patched and must undo at its end, whatever it asserted."""
        self.entry = MockConfigEntry(domain=DOMAIN, data={})
        self.entry.add_to_hass(hass)

    # VT's side

    def vt(self, cls: type[TimedApi] = TimedApi) -> TimedApi:
        """VT is loaded and has stored its API, with a central boiler that asks the decider."""
        api = decider_api(self.hass, cls)
        api.clock = self.clock
        self.api = api
        return api

    def new_api(self, cls: type[TimedApi]) -> TimedApi:
        """VT stores a new API object (its integration restarted); the boiler stays."""
        assert self.api is not None
        old = self.api
        api = replace_api(self.hass, cls)
        take_over(api, old)
        self.api = api
        return api

    @property
    def boiler(self) -> Any:
        assert self.api is not None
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
        data: dict[str, Any] | None = None,
        **values: Any,
    ) -> FakeRuntime:
        add_vt_entry(self.hass, uid, counted=counted, title=title or f"Zone {uid}", data=data)
        values.setdefault("current_temperature", 19.5 if ready else None)
        fake = FakeRuntime(
            self.hass,
            unique_id=uid,
            entity_id=climate_entity(uid),
            entry_infos=central_infos(delay=self.delay_s, safety_delay_min=SAFETY_DELAY_MIN),
            on_percent=on_percent,
            is_device_active=active,
            last_temperature_measure=dt_util.utcnow(),
            **values,
        )
        self.fakes[uid] = fake
        set_state(self.hass, climate_entity(uid), "heat")
        return fake

    def link(self, uid: str) -> Any:
        """VT builds the thermostat's feature manager through the factory the plugin registered
        (or, where it registered none, through one made the same way)."""
        assert self.api is not None
        factory = self.api.get_feature_manager(MANAGER_NAME) or ZoneLinkFactory(self.hass)
        return factory.create(self.fakes[uid])

    def link_all(self) -> None:
        for uid in self.fakes:
            self.link(uid)

    def refresh_sensors(self) -> None:
        """Every temperature sensor that is not silent reports again: VT's clock moves."""
        for uid, fake in self.fakes.items():
            if uid not in self.silent:
                fake.last_temperature_measure = dt_util.utcnow()

    def infos(self, **changes: Any) -> None:
        """Change what VT's merged settings say in every zone (the commands, the delay)."""
        for fake in self.fakes.values():
            fake.entry_infos = {**fake.entry_infos, **changes}

    def valve_time(self, seconds: float) -> None:
        """VT's activation delay: what every zone's settings say, now and later, and what VT's
        boiler waits before it starts."""
        self.delay_s = seconds
        self.infos(**{DELAY_KEY: seconds})
        self.boiler.activation_delay_s = seconds

    def power_threshold(self, state: str, unit: object = "W") -> None:
        """What VT's power threshold shows; the plugin reads it at its next evaluation."""
        add_threshold(self.hass, "power", state, unit)

    def thresholds(self, heat: bool) -> None:
        """What VT's thresholds say, without VT deciding yet."""
        self.boiler.threshold_decision = heat

    async def set_thresholds(self, heat: bool) -> None:
        """The thresholds change: VT decides (M1)."""
        self.boiler.set_thresholds(heat)
        await self.hass.async_block_till_done()

    # the plugin's side

    def chosen(self, settings: Settings | None = None) -> Settings:
        """The settings, with ``way`` chosen for every zone they say nothing of."""
        given = settings if settings is not None else Settings()
        ways = {uid: ZoneSettings(way=self.way) for uid in self.fakes}
        return replace(given, zones={**ways, **given.zones})

    def options(self, options: Any = None) -> dict[str, Any]:
        """The stored options, with ``way`` chosen for every zone they say nothing of."""
        given = dict(options or {})
        zones = given.get("zones", {})
        if self.way is not None and self.fakes and isinstance(zones, dict):
            given["zones"] = {**{uid: {"way": self.way.value} for uid in self.fakes}, **zones}
        return given

    def make(self, settings: Settings | None = None) -> ZbdRuntime:
        runtime = ZbdRuntime(self.hass, self.entry, self.chosen(settings), clock=self.clock)
        self.runtimes.append(runtime)
        return runtime

    async def start(self, settings: Settings | None = None, *, decider: bool = True) -> ZbdRuntime:
        """As the setup does: start, the first evaluation, and last the decider."""
        runtime = self.make(settings)
        await runtime.async_start()
        if decider:
            runtime.start_decider()
        await self.hass.async_block_till_done()
        return runtime

    async def stop(self) -> None:
        for cleanup in self.cleanups:
            with suppress(RuntimeError):  # a patch the test had already stopped
                cleanup()
        self.cleanups.clear()
        for runtime in self.runtimes:
            await runtime.async_stop()

    # time

    def start_in(self) -> float | None:
        """Seconds until the delay of VT's pending start ends; None without one."""
        due = self.boiler.start_due if self.api is not None else None
        return None if due is None else (due - dt_util.utcnow()).total_seconds()

    async def settle(self) -> None:
        """Let everything queued run: the plugin's evaluation, its request, VT's decision."""
        for _ in range(4):
            await asyncio.sleep(0)
            await self.hass.async_block_till_done()

    async def advance(self, seconds: float, step: float = 30.0) -> None:
        """Move both clocks on, ``step`` seconds at a time: the sensors report, a pending start of
        VT ends its delay on time, the timer fires, the decisions VT queued run."""
        left = seconds
        while left > 0:
            wait = self.start_in()
            part = min(step, left) if wait is None else min(step, left, max(wait, 0.001))
            self.freezer.tick(timedelta(seconds=part))
            self.clock.advance(part)
            self.refresh_sensors()
            wait = self.start_in()
            if wait is not None and wait <= 0.0:
                self.boiler.finish_delay()
                await self.settle()
            async_fire_time_changed(self.hass, dt_util.utcnow())
            await self.settle()
            left -= part


@pytest.fixture
async def home(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> Any:
    freezer.move_to("2026-12-18 12:00:00+00:00")
    house = Home(hass, freezer)
    yield house
    await house.stop()


def snap(runtime: ZbdRuntime) -> Snapshot:
    snapshot = runtime.snapshot
    assert snapshot is not None
    return snapshot


def view(runtime: ZbdRuntime, uid: str) -> ZoneView:
    found = [z for z in snap(runtime).zones if z.unique_id == uid]
    assert len(found) == 1
    return found[0]


def messages(caplog: pytest.LogCaptureFixture, level: int | None = None) -> list[str]:
    return [
        record.getMessage()
        for record in caplog.records
        if record.name.startswith(LOGGER) and (level is None or record.levelno == level)
    ]


def fail_evaluations() -> Any:
    """Every evaluation raises (started and stopped by the test)."""
    return patch.object(runtime_module, "read_central", side_effect=RuntimeError("boom"))


async def house(
    home: Home,
    heat: bool = True,
    *,
    thresholds: bool | None = None,
    cls: type[TimedApi] = TimedApi,
    settled: float = SETTLED_S,
    settings: Settings | None = None,
) -> ZbdRuntime:
    """One zone, linked, that asks (``heat``) or does not; VT's thresholds as given (before the
    plugin registers, so VT's first question already finds the plugin); settled."""
    home.vt(cls)
    if thresholds is not None:
        home.thresholds(thresholds)
    if heat:
        home.add_zone("z1", data=KILOWATT if home.way is Way.PERCENT else None)
    else:
        home.add_zone("z1", **NO_ASK)
    home.link("z1")
    runtime = await home.start(settings)
    await home.advance(settled)
    assert runtime.command is heat
    return runtime


def asks_of(home: Home) -> list[Any]:
    return home.boiler.asks


# --- the names are the plan's -----------------------------------------------------------------


def test_the_loop_constants_are_the_plans() -> None:
    assert timedelta(seconds=30) == TICK
    assert DEBOUNCE_S == 5.0
    assert STORE_VERSION == 1
    assert f"{DOMAIN}.checks" == STORE_KEY
    assert SAVE_DELAY_S == 600


def test_settings_default_to_the_cores_defaults() -> None:
    settings = Settings()
    assert settings.house == HouseParams()
    assert settings.checks == CheckParams()
    assert settings.heat == HeatParams()
    assert dict(settings.zones) == {}
    assert settings.zone_of("z1") == ZoneSettings()
    assert settings.zone_of("z1").way is None  # no way of calling until somebody chooses it


def test_there_is_no_mode_and_no_boiler_pick_in_the_settings() -> None:
    """D-7 and D-4: the plugin controls once set up; no entity's state is read for the boiler."""
    names = {f.name for f in fields(Settings)}
    assert names == {"house", "checks", "zones", "heat", "held_off"}
    assert not hasattr(Settings(), "control")


def test_the_control_view_is_what_the_plan_lists() -> None:
    assert [f.name for f in fields(ControlView)] == [
        "status",
        "other",
        "asked",
        "configured",
        "left_on",
        "unanswered",
    ]
    assert {s.name for s in runtime_module.ControlState} == {
        "ACTIVE",
        "WAITING",
        "UNSUPPORTED",
        "TAKEN",
        "NOT_CONFIGURED",
    }
    assert {s.value for s in runtime_module.ControlState} == {
        "active",
        "waiting",
        "unsupported",
        "taken",
        "not_configured",
    }


# --- before and at the start ------------------------------------------------------------------


async def test_a_runtime_that_has_not_started_gives_no_command(home: Home) -> None:
    runtime = home.make()
    assert runtime.snapshot is None
    assert runtime.failed is False
    assert runtime.command is None
    assert runtime.answer is Outcome.DEFER
    assert runtime.answer_age_s is None
    assert runtime.control.status is DeciderStatus.OFF
    await runtime.async_stop()


async def test_with_no_vt_the_plugin_is_blind_and_vt_decides(home: Home) -> None:
    runtime = await home.start()
    snapshot = snap(runtime)
    assert snapshot.registration is Registration.WAITING
    assert snapshot.zones == ()
    assert runtime.blind is True
    assert runtime.command is None
    assert runtime.answer is Outcome.DEFER
    assert runtime.control.status is DeciderStatus.WAITING
    assert runtime.failed is False
    assert VT_DOMAIN not in home.hass.data


async def test_with_vt_but_no_zone_the_answer_is_no_heat_not_none(home: Home) -> None:
    """D-1: no counted zone at all is "no heat"; the plugin is not blind (it sees VT)."""
    home.vt()
    runtime = await home.start()
    assert snap(runtime).decision.reason is HouseReason.NO_ZONE_DATA
    assert snap(runtime).registration is Registration.REGISTERED
    assert runtime.blind is False
    assert runtime.command is False
    assert runtime.answer is Outcome.IDLE
    assert home.api is not None
    assert home.api.get_feature_manager(MANAGER_NAME) is not None
    assert [a.answer for a in asks_of(home)] == [False]
    assert runtime.control.status is DeciderStatus.REGISTERED


async def test_vt_loading_later_registers_and_evaluates(home: Home) -> None:
    runtime = await home.start()
    assert runtime.control.status is DeciderStatus.WAITING
    assert runtime.command is None
    api = home.vt()
    home.hass.bus.async_fire(EVENT_COMPONENT_LOADED, {"component": VT_DOMAIN})
    await home.hass.async_block_till_done()
    assert snap(runtime).registration is Registration.REGISTERED
    assert api.get_feature_manager(MANAGER_NAME) is not None
    assert runtime.control.status is DeciderStatus.REGISTERED
    assert runtime.command is False
    assert [a.answer for a in asks_of(home)] == [False]


async def test_a_zone_with_an_open_valve_makes_heat_as_soon_as_vt_has_taken_the_no_heat(
    home: Home,
) -> None:
    """The first answer after a start is "no heat"; the heat follows one evaluation after VT has
    asked, with no waiting for the others or a cycle."""
    home.vt()
    home.add_zone("z1", on_percent=1.0, active=True)
    home.link("z1")
    runtime = await home.start()
    assert runtime.command is False
    assert snap(runtime).decision.reason is HouseReason.NOT_OPEN
    assert view(runtime, "z1").problem is None
    assert view(runtime, "z1").linked is True
    assert [a.answer for a in asks_of(home)] == [False]
    await home.advance(TICK.total_seconds())
    assert runtime.command is True
    assert runtime.answer is Outcome.HEAT
    assert snap(runtime).decision.outcome is Outcome.HEAT
    assert snap(runtime).decision.reason is HouseReason.ALONE
    assert home.boiler.trace == [False, True]
    assert [a.answer for a in asks_of(home)][1] is True


async def test_a_house_in_which_nobody_has_chosen_a_way_gives_no_heat(home: Home) -> None:
    """A cold room at full demand with its valve open has no say until a way is chosen for it."""
    home.way = None
    home.vt()
    home.add_zone("z1")
    home.link("z1")
    runtime = await home.start()
    await home.advance(300)
    decision = snap(runtime).decision
    assert runtime.command is False
    assert decision.reason is HouseReason.NO_ZONE_DATA
    assert decision.zones["z1"].role is Role.NO_WAY
    assert (decision.zones["z1"].value, decision.zones["z1"].part) == (None, 0.0)
    assert view(runtime, "z1").settings.way is None
    assert True not in home.boiler.commands
    assert runtime.failed is False
    assert runtime.blind is False
    home.way = Way.TEMPERATURE
    runtime.apply_settings(home.chosen())
    await home.hass.async_block_till_done()
    assert runtime.command is True  # chosen: it calls at once


async def test_a_zone_that_asks_nothing_gives_no_heat(home: Home) -> None:
    home.vt()
    home.add_zone("z1", **NO_ASK)
    home.link("z1")
    runtime = await home.start()
    assert runtime.command is False
    assert snap(runtime).decision.outcome is Outcome.IDLE
    assert snap(runtime).decision.reason is HouseReason.NOTHING
    assert True not in home.boiler.commands


async def test_the_snapshot_is_the_zones_as_the_house_saw_them(home: Home) -> None:
    home.vt()
    home.add_zone("z1", title="Alpha")
    home.add_zone("z2", title="Beta", on_percent=0.0)
    home.add_zone("z3", counted=False, title="Gamma")
    home.link_all()
    runtime = await home.start()
    snapshot = snap(runtime)
    assert [z.unique_id for z in snapshot.zones] == ["z1", "z2"]
    assert [z.title for z in snapshot.zones] == ["Alpha", "Beta"]
    assert [z.entity_id for z in snapshot.zones] == [climate_entity("z1"), climate_entity("z2")]
    assert snapshot.others == ("z3",)
    assert set(snapshot.decision.zones) == {"z1", "z2"}
    assert snapshot.at == pytest.approx(dt_util.utcnow().timestamp(), abs=1.0)
    assert all(z.weight == 1.0 for z in snapshot.zones)
    assert all(z.settings == BY_TEMPERATURE for z in snapshot.zones)
    assert all(z.power_w is None and z.has_percent is None for z in snapshot.zones)
    assert snapshot.threshold_w is None  # VT's power threshold is not there to read
    assert all(z.rogue is False and z.never == () for z in snapshot.zones)
    assert snapshot.central.vt_loaded is True


async def test_the_snapshot_has_the_time_of_day_and_the_house_the_loops_time(home: Home) -> None:
    """Moved apart: the answer's age, a valve's run and a "heat" follow the loop's time alone."""
    runtime = await house(home, True, settled=60)
    at = snap(runtime).at
    since = view(runtime, "z1").result.open_since
    heat_since = snap(runtime).decision.state.heat_since
    assert (since, heat_since) == (1000.0, 1030.0)
    assert runtime.answer_age_s == pytest.approx(0.0, abs=1.0)
    home.clock.advance(100)  # only the loop's clock
    assert runtime.answer_age_s == pytest.approx(100.0, abs=1.0)
    assert snap(runtime).at == at
    home.freezer.tick(timedelta(seconds=500))  # only the wall clock
    assert runtime.answer_age_s == pytest.approx(100.0, abs=1.0)
    home.refresh_sensors()
    runtime.async_evaluate()
    assert snap(runtime).at - at == pytest.approx(500.0, abs=1.0)
    assert view(runtime, "z1").result.open_since == since
    assert snap(runtime).decision.state.heat_since == heat_since


async def test_the_clock_is_the_loops_time_unless_one_is_given(home: Home) -> None:
    home.vt()
    home.add_zone("z1")
    home.link("z1")
    runtime = ZbdRuntime(home.hass, home.entry, home.chosen())
    home.runtimes.append(runtime)
    await runtime.async_start()
    runtime.start_decider()
    await home.hass.async_block_till_done()
    runtime.async_evaluate()  # VT has asked and got "no heat": the heat follows
    age = runtime.answer_age_s
    assert age is not None
    assert 0.0 <= age < 5.0
    assert runtime.command is True


# --- what VT gets: no heat before the data, heat at the first reading -------------------------


async def test_vt_asks_while_every_device_is_silent_and_gets_no_heat(home: Home) -> None:
    home.vt()
    home.add_zone("z1", ready=False)
    home.add_zone("z2", ready=False)
    home.link_all()
    runtime = await home.start()
    await home.advance(300)
    assert runtime.blind is False
    assert runtime.command is False
    assert asks_of(home)
    assert all(a.answer is False for a in asks_of(home))
    assert True not in home.boiler.commands
    assert view(runtime, "z1").problem is Problem.NOT_READY


async def test_the_first_zone_with_an_open_valve_then_makes_heat(home: Home) -> None:
    home.vt()
    z1 = home.add_zone("z1", ready=False)
    home.add_zone("z2", ready=False)
    home.link_all()
    runtime = await home.start()
    await home.advance(120)
    assert runtime.command is False
    assert True not in home.boiler.commands
    z1.current_temperature = 19.5  # z1 reports; z2 stays silent
    link = links(home.hass)["z1"]
    await link.refresh_state()
    await home.advance(30)
    assert runtime.command is True
    assert home.boiler.trace[-1] is True
    assert asks_of(home)[-1].answer is True
    assert view(runtime, "z2").problem is Problem.NOT_READY  # the silent one holds nobody back


async def test_a_zone_that_reports_after_hours_counts_at_once_if_its_valve_is_open(
    home: Home,
) -> None:
    home.vt()
    z1 = home.add_zone("z1", ready=False)
    home.link("z1")
    runtime = await home.start()
    await home.advance(3 * 3600)
    assert runtime.command is False
    z1.current_temperature = 19.5
    await home.advance(30)
    assert runtime.command is True


async def test_a_valve_that_opens_makes_heat_at_once_and_the_boiler_follows_after_vts_delay(
    home: Home,
) -> None:
    home.vt()
    home.valve_time(OPENING_S)
    z1 = home.add_zone("z1", active=False)
    home.link("z1")
    runtime = await home.start()
    await home.advance(120)
    assert runtime.command is False  # known, closed: asks, not open
    assert snap(runtime).decision.reason is HouseReason.NOT_OPEN
    z1.is_device_active = True  # VT opens it
    await home.advance(30)
    assert runtime.command is True
    await home.advance(OPENING_S - 30)
    assert True not in home.boiler.commands
    await home.advance(30)
    assert home.boiler.burning is True
    assert runtime.command is True


# --- a thermostat over climates whose valve VT drives (VT's issue 2322) --------------------------
#
# VT says such a zone is not active while a climate reports idle with its valve held open; its
# ``hvac_action`` follows the valve. A cold room with one asks for heat; the same room with the
# valve closed does not. The climates' names are invented.


def trv_values(**changes: Any) -> dict[str, Any]:
    values: dict[str, Any] = {
        "active": False,
        "valve_diagnostics": (),
        "underlying_diagnostics": (
            FakeUnderlying(entity_id="climate.test_trv_a", observed_hvac_mode="heat"),
        ),
        "hvac_action": "heating",
    }
    values.update(changes)
    return values


async def test_a_cold_room_with_a_trv_whose_valve_vt_holds_open_makes_heat(home: Home) -> None:
    home.vt()
    home.add_zone("z1", **trv_values())
    home.link("z1")
    runtime = await home.start()
    await home.advance(120)
    assert view(runtime, "z1").problem is None
    assert runtime.command is True
    assert home.boiler.trace[-1] is True
    assert asks_of(home)[-1].answer is True


async def test_the_same_room_with_the_valve_closed_makes_no_heat_until_it_opens(
    home: Home,
) -> None:
    home.vt()
    home.valve_time(OPENING_S)
    z1 = home.add_zone("z1", **trv_values(hvac_action="idle"))
    home.link("z1")
    runtime = await home.start()
    await home.advance(120)
    assert runtime.command is False  # known, asks, valve closed
    z1.hvac_action = "heating"  # VT opens the valve
    await home.advance(30)
    assert runtime.command is True
    await home.advance(OPENING_S - 30)
    assert True not in home.boiler.commands
    await home.advance(30)
    assert home.boiler.burning is True
    z1.hvac_action = "idle"  # the valve closes again: no way for the water, at once
    await home.advance(30)
    assert runtime.command is False
    assert home.boiler.burning is False


@pytest.mark.parametrize(
    "changes",
    [
        {"underlying_diagnostics": (FakeUnderlying(observed_hvac_mode="off"),)},
        {"underlying_diagnostics": (FakeUnderlying(observed_hvac_mode=None),)},
        {"underlying_diagnostics": ()},
        {"valve_diagnostics": (FakeValve(is_active=False),)},
        {"hvac_action": "idle"},
        {"hvac_action": "off"},
        {"hvac_action": "cooling"},
        {"hvac_action": None},
        {"hvac_action": 5},
    ],
    ids=repr,
)
async def test_a_trv_zone_whose_valve_nothing_shows_open_makes_no_heat(
    home: Home, changes: dict[str, Any]
) -> None:
    """Negative: a climate off, no climate known, a relay or valve of the thermostat's own, or an
    action that is not "heating": VT's own "not active" stands, and a cold room does not call."""
    home.vt()
    home.add_zone("z1", **trv_values(**changes))
    home.link("z1")
    runtime = await home.start()
    await home.advance(300)
    assert runtime.failed is False
    assert runtime.command is False
    assert True not in home.boiler.commands


@pytest.mark.parametrize("active", [True, False], ids=["vt-14", "vt-13"])
async def test_a_zone_whose_head_is_switched_off_says_so_until_it_is_on_again(
    home: Home, active: bool
) -> None:
    """Its valve may still report open. Nothing but the words changes: no heat for it."""
    home.vt()
    off = (FakeUnderlying(observed_hvac_mode="off"),)
    z1 = home.add_zone("z1", **trv_values(active=active, underlying_diagnostics=off))
    home.link("z1")
    runtime = await home.start()
    await home.advance(300)
    decision = snap(runtime).decision
    assert (decision.reason, decision.zones["z1"].role) == (HouseReason.NOT_OPEN, Role.HEAD_OFF)
    assert runtime.command is False
    z1.underlying_diagnostics = (FakeUnderlying(observed_hvac_mode="heat"),)
    await home.advance(60)
    assert snap(runtime).decision.zones["z1"].role is Role.CALLS
    assert runtime.command is True
    z1.underlying_diagnostics = off  # switched off again, now in the call it made
    await home.advance(60)
    decision = snap(runtime).decision
    assert (decision.reason, decision.zones["z1"].role) == (HouseReason.NOT_OPEN, Role.HEAD_OFF)
    assert runtime.command is False


@pytest.mark.parametrize(
    "changes",
    [
        {"hvac_action": ABSENT},
        {"hvac_action": RuntimeError("broken")},
        {"underlying_diagnostics": ABSENT},
        {"underlying_diagnostics": RuntimeError("broken")},
        {"underlying_diagnostics": [FakeUnderlying(observed_hvac_mode="heat")]},
    ],
    ids=repr,
)
async def test_a_trv_zone_whose_action_or_climates_cannot_be_read_never_makes_heat(
    home: Home, changes: dict[str, Any]
) -> None:
    """Negative: what VT's API cannot say is no proof of an open valve; nothing is decided as heat,
    nothing crashes, the plugin goes on working."""
    home.vt()
    home.add_zone("z1", **trv_values(**changes))
    home.link("z1")
    runtime = await home.start()
    await home.advance(300)
    assert runtime.failed is False
    assert runtime.command is not True
    assert True not in home.boiler.commands


async def test_a_zone_whose_emitter_state_is_unknown_is_not_helped_by_a_heating_action(
    home: Home,
) -> None:
    home.vt()
    home.add_zone("z1", **trv_values(active=None))
    home.link("z1")
    runtime = await home.start()
    await home.advance(300)
    assert runtime.command is not True
    assert True not in home.boiler.commands


async def test_a_trv_zone_beside_a_relay_zone_in_the_same_house(home: Home) -> None:
    """The relay zone's valve is closed and the TRV's is open: the house heats for the one that
    is open."""
    home.vt()
    home.add_zone("z1", **NO_ASK)
    home.add_zone("z2", **trv_values())
    home.link_all()
    runtime = await home.start()
    await home.advance(300)
    assert runtime.command is True
    assert view(runtime, "z2").problem is None


async def test_an_off_zone_that_is_switched_on_makes_heat_and_the_boiler_waits_vts_delay(
    home: Home,
) -> None:
    home.vt()
    home.valve_time(OPENING_S)
    z1 = home.add_zone(
        "z1",
        vtherm_hvac_mode="off",
        requested_hvac_mode="off",
        hvac_off_reason="hvac_off_user",
        active=False,
    )
    home.link("z1")
    runtime = await home.start()
    await home.advance(120)
    assert runtime.command is False
    assert view(runtime, "z1").result.blocked is Block.ZONE_OFF
    z1.vtherm_hvac_mode = "heat"
    z1.requested_hvac_mode = "heat"
    z1.hvac_off_reason = None
    z1.is_device_active = True  # its valve is open at once, as VT's relay would be
    await home.advance(30)
    assert runtime.command is True
    await home.advance(OPENING_S - 30)
    assert True not in home.boiler.commands
    await home.advance(30)
    assert home.boiler.burning is True


async def test_a_zone_unticked_with_its_valve_open_and_ticked_again_gives_the_boiler_a_new_delay(
    home: Home,
) -> None:
    home.vt()
    home.valve_time(OPENING_S)
    home.add_zone("z1")
    home.link("z1")
    runtime = await home.start()
    await home.advance(30 + OPENING_S)
    assert runtime.command is True
    assert home.boiler.burning is True
    entry = home.hass.config_entries.async_get_entry("z1")
    assert entry is not None
    home.hass.config_entries.async_update_entry(
        entry, data={**entry.data, "used_by_controls_central_boiler": False}
    )
    await home.advance(150)  # a gap of two minutes or more (§16.2): the opening is not kept
    assert "z1" not in {z.unique_id for z in snap(runtime).zones}
    assert runtime.command is False  # no counted zone: no heat
    assert home.boiler.burning is False
    home.hass.config_entries.async_update_entry(
        entry, data={**entry.data, "used_by_controls_central_boiler": True}
    )
    await home.advance(30)
    assert runtime.command is True  # watched again, its valve reported open
    await home.advance(OPENING_S - 30)
    assert home.boiler.burning is False
    await home.advance(30)
    assert home.boiler.burning is True


async def test_a_zone_unticked_for_a_minute_keeps_the_opening_it_had_proved(
    home: Home,
) -> None:
    """§16.2: a spell shorter than two minutes is a short gap: the valve that had served its delay
    counts again at the first reading after it, with no new wait."""
    home.vt()
    home.add_zone("z1")
    home.link("z1")
    runtime = await home.start()
    await home.advance(OPENING_S + 60)
    assert runtime.command is True
    entry = home.hass.config_entries.async_get_entry("z1")
    assert entry is not None
    home.hass.config_entries.async_update_entry(
        entry, data={**entry.data, "used_by_controls_central_boiler": False}
    )
    await home.advance(30)
    assert runtime.command is False  # no counted zone: no heat
    home.hass.config_entries.async_update_entry(
        entry, data={**entry.data, "used_by_controls_central_boiler": True}
    )
    await home.advance(60)
    assert runtime.command is True


async def test_a_zone_back_from_a_long_silence_with_its_valve_open_makes_heat_at_once(
    home: Home,
) -> None:
    """Only the thermometer was silent: VT went on reporting the valve, so it is still open."""
    home.vt()
    home.add_zone("z1")
    home.link("z1")
    runtime = await home.start()
    await home.advance(60)
    assert runtime.command is True
    home.silent.add("z1")
    await home.advance(SAFETY_DELAY_MIN * 60 + PERSIST_S + 300)
    assert view(runtime, "z1").problem is Problem.STALE
    assert runtime.command is False
    assert view(runtime, "z1").result.open is True
    home.silent.discard("z1")
    await home.advance(30)
    assert view(runtime, "z1").problem is None
    assert runtime.command is True


async def test_a_zone_with_an_unknown_opening_is_not_open_and_no_heat_follows(
    home: Home,
) -> None:
    home.vt()
    home.add_zone("z1", active=False)
    home.fakes["z1"].valve_diagnostics = (FakeValve(is_active=None),)
    home.link("z1")
    runtime = await home.start()
    await home.advance(1800)
    assert view(runtime, "z1").reading.given.opening is None
    assert runtime.command is False
    assert snap(runtime).decision.outcome is Outcome.IDLE
    assert snap(runtime).decision.reason is HouseReason.OPENING_UNKNOWN
    assert True not in home.boiler.commands


async def test_heat_stands_two_minutes_when_the_opening_of_the_asking_zone_becomes_unknown(
    home: Home,
) -> None:
    runtime = await house(home, True, settled=90)
    z1 = home.fakes["z1"]
    z1.is_device_active = False
    z1.valve_diagnostics = (FakeValve(is_active=None),)
    await home.advance(PERSIST_S)
    assert view(runtime, "z1").result.opening_known is False
    assert runtime.command is True  # unknown for less than two minutes
    await home.advance(30)
    assert runtime.command is False
    assert home.boiler.is_on is False


# --- "no data" is no heat, never none ---------------------------------------------------------


async def test_all_sensors_silent_past_the_limit_give_no_heat_not_none(home: Home) -> None:
    runtime = await house(home, True, settled=60)
    home.silent.add("z1")
    await home.advance(SAFETY_DELAY_MIN * 60 + 600)
    assert view(runtime, "z1").problem is Problem.STALE
    assert view(runtime, "z1").result.unsure is True
    assert view(runtime, "z1").result.shortage_k is None
    assert snap(runtime).decision.reason is HouseReason.ALL_SILENT
    assert runtime.blind is False
    assert runtime.command is False
    assert runtime.answer is Outcome.IDLE
    assert asks_of(home)[-1].answer is False
    assert home.boiler.is_on is False


async def test_a_zone_that_is_not_ready_is_named_and_not_a_request(home: Home) -> None:
    home.vt()
    z1 = home.add_zone("z1", ready=False)
    home.link("z1")
    runtime = await home.start()
    await home.advance(600)
    assert view(runtime, "z1").problem is Problem.NOT_READY
    assert view(runtime, "z1").result.unsure is True
    assert runtime.command is False
    z1.current_temperature = 19.5
    await home.advance(60)
    assert view(runtime, "z1").problem is None
    assert runtime.command is True


async def test_one_of_two_zones_silent_does_not_hold_the_other_back(home: Home) -> None:
    home.vt()
    home.add_zone("z1")
    home.add_zone("z2", ready=False)
    home.link_all()
    runtime = await home.start()
    await home.advance(60)
    assert runtime.blind is False
    assert runtime.command is True


async def test_a_sensor_whose_state_is_unavailable_changes_nothing_the_api_decides(
    home: Home,
) -> None:
    """D-4: every datum comes from VT's API; the state of a sensor or a climate is not read."""
    runtime = await house(home, True, settled=60)
    for entity_id in ("sensor.test_temp_z1", climate_entity("z1")):
        set_state(home.hass, entity_id, "unavailable")
    await home.advance(120)
    assert view(runtime, "z1").problem is None
    assert runtime.command is True


async def test_the_zones_own_clock_alone_makes_it_unknown_not_the_outdoor_one(
    home: Home,
) -> None:
    """§4.8: VT's safety mode with the zone still heating (heat mode, fresh room clock) does not
    make it unknown: it asks by its own demand."""
    home.vt()
    home.add_zone("z1")
    home.link("z1")
    set_state(
        home.hass,
        climate_entity("z1"),
        "heat",
        safety_manager={"safety_state": "on"},
    )
    runtime = await home.start()
    await home.advance(120)
    assert view(runtime, "z1").problem is None
    assert runtime.command is True


async def test_a_zone_turned_off_by_vts_safety_is_off_with_its_problem_and_asks_nothing(
    home: Home,
) -> None:
    home.vt()
    home.add_zone(
        "z1",
        vtherm_hvac_mode="off",
        requested_hvac_mode="heat",
        hvac_off_reason="hvac_off_safety_detection",
        active=False,
    )
    home.link("z1")
    runtime = await home.start()
    await home.advance(120)
    assert view(runtime, "z1").problem is Problem.SAFETY
    assert view(runtime, "z1").result.blocked is Block.ZONE_OFF
    assert runtime.command is False


async def test_a_window_open_zone_asks_nothing_and_the_house_goes_to_no_heat(home: Home) -> None:
    runtime = await house(home, True, settled=60)
    fake = home.fakes["z1"]
    fake.vtherm_hvac_mode = "off"
    fake.hvac_off_reason = "hvac_off_window_detection"
    fake.requested_hvac_mode = "heat"
    await links(home.hass)["z1"].refresh_state()
    await home.advance(60)
    assert view(runtime, "z1").result.blocked is Block.WINDOW_OPEN
    assert runtime.command is False
    assert home.boiler.is_on is False


async def test_a_zone_that_is_not_counted_is_in_others_not_in_the_decision(home: Home) -> None:
    home.vt()
    home.add_zone("z1")
    home.add_zone("z2", counted=False)
    home.link_all()
    runtime = await home.start()
    await home.advance(60)
    snapshot = snap(runtime)
    assert snapshot.others == ("z2",)
    assert [z.unique_id for z in snapshot.zones] == ["z1"]
    assert set(snapshot.decision.zones) == {"z1"}
    assert runtime.command is True


# --- the central mode is never read -----------------------------------------------------------


def add_select(home: Home, state: str | None) -> None:
    er.async_get(home.hass).async_get_or_create(
        "select", VT_DOMAIN, "central_mode", suggested_object_id="test_central_mode"
    )
    if state is not None:
        set_state(home.hass, SELECT, state)


@pytest.mark.parametrize(
    "mode", ["Stopped", "Cool only", "Frost protection", "Auto", "unavailable"]
)
async def test_the_central_modes_state_is_never_read(home: Home, mode: str) -> None:
    """D-4: whatever the select says, the answer is made of the zones' own data."""
    home.vt()
    add_select(home, mode)
    home.add_zone("z1")
    home.link("z1")
    runtime = await home.start()
    await home.advance(60)
    assert runtime.command is True


async def test_a_change_of_the_central_mode_or_of_vts_boiler_sensor_wakes_nothing(
    home: Home,
) -> None:
    runtime = await house(home, True, settled=60)
    add_select(home, "Auto")
    er.async_get(home.hass).async_get_or_create(
        "binary_sensor",
        VT_DOMAIN,
        "central_boiler_state",
        suggested_object_id="test_central_boiler",
    )
    set_state(home.hass, BOILER_SENSOR, "off")
    await home.advance(10, step=10)
    calls = Counter()
    runtime.async_add_listener(calls)
    set_state(home.hass, SELECT, "Stopped")
    set_state(home.hass, BOILER_SENSOR, "on")
    await home.hass.async_block_till_done()
    assert calls.calls == 0
    assert runtime.command is True


@pytest.mark.parametrize("ignoring", [False, True], ids=["all-obey", "one-ignores-it"])
@pytest.mark.parametrize("mode", ["Stopped", "Cool only", "Frost protection"])
async def test_each_central_mode_as_the_zones_show_it(
    home: Home, mode: str, ignoring: bool
) -> None:
    """What VT does to the zones that follow the central mode shows in their own data (F13): off
    with its reason, cooling, or the frost setpoint. A zone that ignores it goes on heating, and
    the plugin answers heat for it."""
    home.vt()
    add_select(home, mode)
    if mode == "Stopped":
        follower = {"vtherm_hvac_mode": "off", "hvac_off_reason": "hvac_off_central_mode"}
    elif mode == "Cool only":
        follower = {"vtherm_hvac_mode": "cool", "requested_hvac_mode": "heat"}
    else:
        follower = {"target_temperature": 7.0, "on_percent": 0.0}
    home.add_zone("z1", active=False, **{"on_percent": 0.0, **follower})
    if ignoring:
        home.add_zone("z2")
    home.link_all()
    runtime = await home.start()
    await home.advance(120)
    assert runtime.blind is False
    assert runtime.command is ignoring
    assert home.boiler.burning is ignoring


# --- failures: the last answer stands, then VT's thresholds -----------------------------------


class Cause(StrEnum):
    FAILS = "evaluation_fails"
    NO_MANAGER = "feature_manager_not_registered"
    UNLINKED = "every_zone_unlinked"
    READ_ERROR = "every_zone_a_read_error"
    BAD_PARAMS = "bad_parameters"
    NO_MEASURE = "every_zone_without_last_temperature_measure"
    MEASURE_RAISES = "every_zone_whose_last_temperature_measure_raises"


def break_it(home: Home, runtime: ZbdRuntime, cause: Cause) -> Callable[[], None]:
    """Make the plugin unable to judge; the returned function undoes it where that can be undone."""
    if cause is Cause.FAILS:
        patcher = fail_evaluations()
        patcher.start()
        home.cleanups.append(patcher.stop)
        return patcher.stop
    if cause is Cause.NO_MANAGER:
        home.new_api(NoManagerApi)
        return lambda: None
    if cause is Cause.UNLINKED:
        for link in list(links(home.hass).values()):
            link.stop_listening()

        def relink() -> None:
            for uid in home.fakes:
                home.link(uid)

        return relink
    if cause is Cause.READ_ERROR:
        for fake in home.fakes.values():
            fake.on_percent = RuntimeError("unreadable")

        def mend() -> None:
            for fake in home.fakes.values():
                fake.on_percent = 1.0

        return mend
    if cause in (Cause.NO_MEASURE, Cause.MEASURE_RAISES):
        home.silent.update(home.fakes)  # the test's sensors report no more, VT has no clock
        for fake in home.fakes.values():
            fake.last_temperature_measure = (
                ABSENT if cause is Cause.NO_MEASURE else RuntimeError("unreadable")
            )

        def refresh() -> None:
            home.silent.clear()
            for fake in home.fakes.values():
                fake.last_temperature_measure = dt_util.utcnow()

        return refresh
    runtime.apply_settings(home.chosen(Settings(house=HouseParams(limit_k=math.nan))))
    return lambda: runtime.apply_settings(home.chosen())


@pytest.mark.parametrize("thresholds", [True, False], ids=["thresholds-on", "thresholds-off"])
@pytest.mark.parametrize("last", [True, False], ids=["last-heat", "last-no-heat"])
@pytest.mark.parametrize("cause", list(Cause), ids=lambda c: c.value)
async def test_when_the_plugin_cannot_judge_the_last_answer_stands_then_the_thresholds_decide(
    home: Home, cause: Cause, last: bool, thresholds: bool
) -> None:
    runtime = await house(home, last, thresholds=thresholds)
    assert home.boiler.threshold_decision is thresholds
    assert home.boiler.is_on is last
    commands = list(home.boiler.commands)
    break_it(home, runtime, cause)
    for _ in range(3):  # 30, 60, 90 s: the answer is younger than the limit
        await home.advance(TICK.total_seconds())
        assert runtime.command is last
        assert (runtime.answer_age_s or 0.0) < ANSWER_MAX_AGE_S
        home.boiler.decide()  # VT asks, for its own reasons
        await home.hass.async_block_till_done()
        assert home.boiler.decisions[-1].answer is last
        assert home.boiler.commands == commands  # nothing sent to the boiler
    await home.advance(TICK.total_seconds())  # 120 s: too old
    assert runtime.command is None
    assert runtime.answer is Outcome.DEFER
    await home.hass.async_block_till_done()
    assert home.boiler.decisions[-1].answer is None
    assert home.boiler.decisions[-1].wanted is thresholds
    assert home.boiler.is_on is thresholds
    assert runtime.failed is (cause is Cause.FAILS)


async def test_after_the_hand_over_the_answer_comes_back_only_after_the_recovery_time(
    home: Home,
) -> None:
    runtime = await house(home, True, thresholds=False)
    undo = break_it(home, runtime, Cause.FAILS)
    await home.advance(ANSWER_MAX_AGE_S + 60)
    assert runtime.command is None
    assert home.boiler.is_on is False  # the thresholds say no heat
    undo()
    await home.advance(30)  # the first judged evaluation after the gap
    assert runtime.command is None
    await home.advance(RECOVER_S - 30)
    assert runtime.command is None
    assert home.boiler.is_on is False
    await home.advance(30)
    assert runtime.command is True
    assert home.boiler.is_on is True


@pytest.mark.parametrize("thresholds", [True, False], ids=["thresholds-on", "thresholds-off"])
@pytest.mark.parametrize("last", [True, False], ids=["last-heat", "last-no-heat"])
async def test_failure_and_success_in_turn_for_an_hour_send_no_command_to_the_boiler(
    home: Home, last: bool, thresholds: bool
) -> None:
    runtime = await house(home, last, thresholds=not last if thresholds is last else thresholds)
    commands = list(home.boiler.commands)
    requests = len(home.api.asked_at) if home.api else 0
    patcher = fail_evaluations()
    home.cleanups.append(patcher.stop)
    for tick in range(120):  # an hour of 30-second ticks: a failure every second one
        if tick % 2 == 0:
            patcher.start()
        try:
            await home.advance(TICK.total_seconds())
        finally:
            if tick % 2 == 0:
                patcher.stop()
        assert runtime.command is last
        home.boiler.decide()
        await home.hass.async_block_till_done()
        assert home.boiler.decisions[-1].answer is last
    assert home.boiler.commands == commands
    assert home.api is not None
    assert len(home.api.asked_at) == requests
    assert runtime.failed is False


async def test_two_failures_then_a_success_still_never_hand_over(home: Home) -> None:
    runtime = await house(home, True, thresholds=False)
    commands = list(home.boiler.commands)
    patcher = fail_evaluations()
    home.cleanups.append(patcher.stop)
    for tick in range(60):
        failing = tick % 3 != 2  # judged every third tick: a gap of 90 s
        if failing:
            patcher.start()
        try:
            await home.advance(TICK.total_seconds())
        finally:
            if failing:
                patcher.stop()
        assert runtime.command is True
    assert home.boiler.commands == commands


async def test_a_gap_of_the_limit_between_judged_evaluations_hands_over_and_recovers_slowly(
    home: Home,
) -> None:
    runtime = await house(home, True, thresholds=False)
    patcher = fail_evaluations()
    home.cleanups.append(patcher.stop)
    patcher.start()
    await home.advance(ANSWER_MAX_AGE_S)
    patcher.stop()
    assert runtime.command is None
    await home.advance(30)
    assert runtime.command is None  # judged again, but not trusted yet


async def test_one_of_two_zones_readable_is_not_blind(home: Home) -> None:
    home.vt()
    home.add_zone("z1")
    home.add_zone("z2", **NO_ASK)
    home.link_all()
    runtime = await home.start()
    await home.advance(60)
    links(home.hass)["z2"].stop_listening()
    await home.advance(60)
    assert view(runtime, "z2").problem is Problem.UNLINKED
    assert runtime.blind is False
    assert runtime.command is True
    home.fakes["z1"].on_percent = RuntimeError("unreadable")
    await home.advance(60)
    assert runtime.blind is True  # one unlinked, one a read error: it sees nothing
    await home.advance(ANSWER_MAX_AGE_S)
    assert runtime.command is None


async def test_unlinked_beside_a_stale_zone_is_not_blind_and_gives_no_heat(home: Home) -> None:
    home.vt()
    home.add_zone("z1")
    home.add_zone("z2")
    home.link_all()
    runtime = await home.start()
    await home.advance(60)
    links(home.hass)["z1"].stop_listening()
    home.silent.add("z2")
    await home.advance(SAFETY_DELAY_MIN * 60 + 300)
    assert view(runtime, "z1").problem is Problem.UNLINKED
    assert view(runtime, "z2").problem is Problem.STALE
    assert runtime.blind is False
    assert runtime.command is False


async def test_blind_from_the_start_has_no_answer_at_all(home: Home) -> None:
    """No judged evaluation has happened: nothing to stand, so VT's thresholds decide."""
    home.vt(NoManagerApi)
    home.add_zone("z1")
    home.link("z1")
    runtime = await home.start()
    await home.advance(300)
    assert runtime.blind is True
    assert runtime.command is None
    assert runtime.control.status is DeciderStatus.REGISTERED
    assert all(a.answer is None for a in asks_of(home))
    assert runtime.answer_age_s is None


async def test_wrong_settings_do_not_judge_and_raise_nothing(home: Home) -> None:
    home.vt()
    home.add_zone("z1")
    home.link("z1")
    runtime = await home.start(Settings(house=HouseParams(limit_k=math.nan)))
    await home.advance(300)
    assert snap(runtime).decision.outcome is Outcome.DEFER
    assert snap(runtime).decision.reason is HouseReason.BAD_PARAMS
    assert runtime.failed is False
    assert runtime.command is None


async def test_a_wrong_check_setting_changes_no_decision(home: Home) -> None:
    home.vt()
    home.add_zone("z1")
    home.link("z1")
    runtime = await home.start(Settings(checks=CheckParams(rogue_share=math.nan)))
    await home.advance(300)
    assert runtime.command is True
    assert runtime.failed is False


# --- asking VT again: one request per change --------------------------------------------------


def want(home: Home, heat: bool) -> None:
    """The zone asks for heat with its valve open, or asks nothing."""
    zone = home.fakes["z1"]
    zone.on_percent = 1.0 if heat else 0.0
    zone.is_device_active = heat
    zone.current_temperature = 19.5 if heat else 21.0


async def flip(home: Home, runtime: ZbdRuntime, heat: bool) -> float:
    """The zone changes its mind; ticks until the command follows. Returns the loop's time then."""
    want(home, heat)
    for _ in range(40):
        await home.advance(TICK.total_seconds())
        if runtime.command is heat:
            return home.clock.now
    raise AssertionError(f"the command never became {heat}")


def requests(home: Home) -> list[float]:
    assert home.api is not None
    return list(home.api.asked_at)


@pytest.mark.parametrize("heat", [True, False], ids=["to-heat", "to-no-heat"])
async def test_one_request_per_change_and_one_that_finds_vt_has_followed_then_none(
    home: Home, heat: bool
) -> None:
    """After a start VT is asked again at the next evaluation: only its next question says that the
    boiler is on. After a stop the plugin knows, and asks only after the allowed time."""
    runtime = await house(home, not heat, thresholds=heat)
    await home.advance(600)
    base = len(requests(home))
    changed = await flip(home, runtime, heat)
    assert requests(home)[base] == changed  # the change is asked for at once
    await home.advance(ALLOWED_S + TICK.total_seconds() * 2)
    new = requests(home)[base:]
    assert len(new) == 2  # the change, and the one that finds VT has followed
    if heat:
        assert new[1] - new[0] == TICK.total_seconds()
    else:
        assert ALLOWED_S <= new[1] - new[0] <= ALLOWED_S + TICK.total_seconds()
    assert home.boiler.is_on is heat
    await home.advance(100 * TICK.total_seconds())  # a hundred unchanged ticks
    assert len(requests(home)) == base + 2
    assert home.api is not None
    assert home.api.requested_in_answer == 0


async def test_a_start_waits_out_vts_delay_and_vt_is_asked_once_more_when_it_is_over(
    home: Home,
) -> None:
    runtime = await house(home, False, thresholds=False)
    home.valve_time(60)
    await home.advance(30)
    base = len(requests(home))
    changed = await flip(home, runtime, True)
    await home.advance(30)
    assert requests(home)[base:] == [changed]  # VT's start still waits out its delay
    assert True not in home.boiler.commands
    await home.advance(30)
    assert home.boiler.is_on is True
    assert home.boiler.trace[-1] is True
    assert requests(home)[base:] == [changed, changed + 60]
    await home.advance(100 * TICK.total_seconds())
    assert len(requests(home)) == base + 2


async def test_the_activation_delay_is_added_to_the_allowed_time_for_a_start_never_made(
    home: Home,
) -> None:
    """VT takes the requests and asks nothing: they are repeated only after the margin and the
    delay a start may take."""
    runtime = await house(home, False, thresholds=False)
    home.valve_time(300)
    await home.advance(30)
    home.boiler.starting = True
    base = len(requests(home))
    await flip(home, runtime, True)
    await home.advance(1500)
    new = requests(home)[base:]
    assert len(new) >= 3
    assert all(
        ALLOWED_S + 300 <= b - a <= ALLOWED_S + 300 + TICK.total_seconds() for a, b in pairwise(new)
    )


async def test_a_delay_not_set_counts_as_none_for_a_start(home: Home) -> None:
    """VT waits nothing where the field is not set, so a start that does not come is asked for
    again after the margin alone."""
    runtime = await house(home, False, thresholds=False)
    for fake in home.fakes.values():
        fake.entry_infos = central_infos(delay=ABSENT, safety_delay_min=SAFETY_DELAY_MIN)
    home.boiler.fail_command = "call"  # VT cannot follow: the repeats show the allowed time
    await home.advance(30)
    base = len(requests(home))
    changed = await flip(home, runtime, True)
    await home.advance(1500)
    new = [at for at in requests(home)[base:] if at > changed + PROOF_S]
    assert len(new) >= 10
    assert all(ALLOWED_S <= b - a <= ALLOWED_S + TICK.total_seconds() for a, b in pairwise(new))


async def test_one_request_per_change_also_while_vt_accepts_but_does_not_ask(home: Home) -> None:
    runtime = await house(home, True, thresholds=False)
    await home.advance(600)
    home.boiler.starting = True  # VT accepts requests and never asks (M4)
    asked = len(asks_of(home))
    base = len(requests(home))
    changed = await flip(home, runtime, False)
    assert requests(home)[base] == changed
    await home.advance(1000)
    new = requests(home)[base:]
    assert len(asks_of(home)) == asked  # VT really did not ask
    assert 5 <= len(new) <= 1 + 1000 // int(ALLOWED_S) + 1
    assert all(b - a >= ALLOWED_S for a, b in pairwise(new))
    assert home.boiler.is_on is True  # VT did nothing
    home.boiler.finish_starting()
    await home.hass.async_block_till_done()
    assert home.boiler.is_on is False
    await home.advance(600)
    settled = len(requests(home))
    await home.advance(100 * TICK.total_seconds())
    assert len(requests(home)) == settled


async def test_the_hand_over_after_a_failed_evaluation_is_asked_for_at_that_tick(
    home: Home,
) -> None:
    runtime = await house(home, True, thresholds=False)
    await home.advance(300)
    base = len(requests(home))
    break_it(home, runtime, Cause.FAILS)
    await home.advance(3 * TICK.total_seconds())
    assert runtime.command is True
    assert len(requests(home)) == base
    await home.advance(TICK.total_seconds())
    assert runtime.command is None
    assert len(requests(home)) == base + 1  # the command changed: asked once, though failing
    assert home.boiler.is_on is False
    await home.advance(100 * TICK.total_seconds())
    assert len(requests(home)) <= base + 1 + 1  # at most the one that finds VT has followed
    assert runtime.failed is True


async def test_a_command_that_fails_at_the_call_is_asked_again_once_per_allowed_time(
    home: Home,
) -> None:
    runtime = await house(home, False, thresholds=False)
    home.boiler.fail_command = "call"  # a missing service, bad data: is_on stays as it was
    base = len(requests(home))
    sent = len(home.boiler.commands)
    changed = await flip(home, runtime, True)
    await home.advance(900)
    new = requests(home)[base:]
    assert new[0] == changed
    later = [at for at in new if at > changed + PROOF_S]
    assert len(new) - len(later) <= 4  # the change, and one or two while the start may come true
    assert len(later) >= 5
    assert all(b - a >= ALLOWED_S for a, b in pairwise(later))
    assert home.boiler.is_on is False  # it never took effect
    assert len(home.boiler.commands) - sent >= len(new) - 1  # VT repeats at each decision
    home.boiler.fail_command = None  # the service is fixed
    await home.advance(ALLOWED_S + 60)
    assert home.boiler.is_on is True
    await home.advance(600)
    settled = len(requests(home))
    await home.advance(100 * TICK.total_seconds())
    assert len(requests(home)) == settled


async def test_a_switch_that_fails_while_executing_brings_no_more_requests(home: Home) -> None:
    """M7: VT sets ``is_on`` though the boiler did nothing; the plugin sees no difference."""
    runtime = await house(home, False, thresholds=False)
    home.boiler.fail_command = "executing"
    await home.advance(30)
    base = len(requests(home))
    trace = list(home.boiler.trace)
    await flip(home, runtime, True)
    await home.advance(ALLOWED_S + 90)
    assert home.boiler.is_on is True
    assert home.boiler.trace == trace  # the boiler never switched
    assert len(requests(home)) == base + 2
    await home.advance(100 * TICK.total_seconds())
    assert len(requests(home)) == base + 2


async def test_new_link_objects_are_asked_for_until_vt_accepts(home: Home) -> None:
    """VT reloaded a thermostat: other link objects, so the plugin asks again, once accepted not
    more; while VT's central configuration is not loaded the request is refused and tried at each
    evaluation."""
    runtime = await house(home, True, thresholds=False)
    await home.advance(600)
    base = len(requests(home))
    assert home.api is not None
    links(home.hass)["z1"].stop_listening()
    home.link("z1")  # VT builds it again
    await home.advance(TICK.total_seconds())
    assert len(requests(home)) == base + 1
    assert len(home.api.accepted_at) == len(requests(home))
    await home.advance(100 * TICK.total_seconds())
    assert len(requests(home)) == base + 1
    assert runtime.command is True

    home.boiler.reload_central()  # VT's central configuration is unloaded
    links(home.hass)["z1"].stop_listening()
    home.link("z1")
    refused = len(requests(home))
    accepted = len(home.api.accepted_at)
    await home.advance(5 * TICK.total_seconds())
    assert len(requests(home)) - refused >= 5  # at each evaluation (an event may add one)
    assert len(home.api.accepted_at) == accepted  # none taken
    assert runtime.control.configured is False
    home.boiler.central_loaded()
    await home.hass.async_block_till_done()
    await home.advance(TICK.total_seconds())
    assert len(home.api.accepted_at) == accepted + 1
    assert runtime.control.configured is True
    settled = len(requests(home))
    await home.advance(100 * TICK.total_seconds())
    assert len(requests(home)) == settled


async def test_a_request_is_never_made_from_inside_vts_question(
    home: Home, caplog: pytest.LogCaptureFixture
) -> None:
    runtime = await house(home, False, thresholds=True)
    for heat in (True, False, True, False):
        await flip(home, runtime, heat)
        await home.advance(300)
    assert home.api is not None
    assert home.api.requested_in_answer == 0
    assert all(not isinstance(d.answer, BaseException) for d in home.boiler.decisions)
    assert not [m for m in messages(caplog, logging.WARNING) if "answer" in m]


async def test_nothing_is_requested_while_the_decider_is_not_registered(home: Home) -> None:
    home.vt()
    home.add_zone("z1")
    home.link("z1")
    runtime = await home.start(decider=False)
    await home.advance(600)
    assert runtime.command is False  # no heat until VT has asked
    assert snap(runtime).decision.reason is HouseReason.NOT_OPEN
    assert requests(home) == []
    assert asks_of(home) == []
    assert runtime.control.status is DeciderStatus.OFF


# --- the control view: what the plugin knows of VT's following --------------------------------


async def test_the_decider_is_registered_last_and_taken_back_by_stop_decider(home: Home) -> None:
    runtime = await house(home, True, thresholds=False)
    assert runtime.control.status is DeciderStatus.REGISTERED
    assert runtime.control.other is None
    assert runtime.control.asked is not None
    assert runtime.control.configured is True
    assert runtime.control.left_on is False
    assert home.boiler.is_on is True
    assert home.api is not None
    assert home.api.get_central_boiler_decider() is not None
    runtime.stop_decider()
    runtime.stop_decider()  # twice: no error
    await home.hass.async_block_till_done()
    assert runtime.control.status is DeciderStatus.OFF
    assert home.api.get_central_boiler_decider() is None
    assert home.boiler.decisions[-1].asked is False
    assert home.boiler.is_on is False  # the thresholds say no heat, at that moment
    assert runtime.command is True  # the plugin still works, VT no longer asks
    await home.advance(300)
    assert home.api.get_central_boiler_decider() is None
    count = len(requests(home))  # no more requests are made once the decider is gone
    await home.advance(300)
    assert len(requests(home)) == count


async def test_a_decider_started_after_the_runtime_stopped_is_never_registered(home: Home) -> None:
    runtime = await house(home, True)
    await runtime.async_stop()
    runtime.start_decider()
    await home.hass.async_block_till_done()
    assert home.api is not None
    assert home.api.get_central_boiler_decider() is None
    assert runtime.command is None
    assert runtime.control.status is DeciderStatus.OFF


async def test_the_runtime_stopping_takes_the_decider_back_first(home: Home) -> None:
    runtime = await house(home, True, thresholds=False)
    await runtime.async_stop()
    await home.hass.async_block_till_done()
    assert home.api is not None
    assert home.api.get_central_boiler_decider() is None
    assert home.boiler.decisions[-1].asked is False
    assert home.boiler.is_on is False


async def test_another_decider_is_not_replaced_and_not_taken_over_later(home: Home) -> None:
    api = home.vt()
    other = OtherDecider(False)
    remover = api.register_central_boiler_decider(other)
    home.add_zone("z1")
    home.link("z1")
    runtime = await home.start()
    await home.advance(120)
    assert runtime.control.status is DeciderStatus.TAKEN
    assert runtime.control.other is not None
    assert "OtherDecider" in runtime.control.other
    assert api.get_central_boiler_decider() is other
    assert runtime.command is True  # the entities still show the plugin's answer
    assert runtime.control.asked is None
    assert home.boiler.is_on is False  # the other decider says no heat
    remover()  # the other one goes
    await home.advance(300)
    assert api.get_central_boiler_decider() is None
    assert runtime.control.status is DeciderStatus.TAKEN  # until the plugin is started again
    assert requests(home) == []
    again = await home.start()
    assert again.control.status is DeciderStatus.REGISTERED
    assert api.get_central_boiler_decider() is not None


async def test_a_vt_that_cannot_ask_still_shows_the_plugins_answer(home: Home) -> None:
    api = home.vt()
    api.supported = False
    home.add_zone("z1")
    home.link("z1")
    runtime = await home.start()
    await home.advance(300)
    assert runtime.control.status is DeciderStatus.UNSUPPORTED
    assert runtime.control.asked is None
    assert runtime.command is True
    assert runtime.answer is Outcome.HEAT
    assert requests(home) == []
    assert runtime.failed is False


async def test_an_api_with_no_decider_methods_at_all_is_unsupported(home: Home) -> None:
    """An older VT set up before the plugin's library was updated: its API object has no decider's
    side until Home Assistant restarts, and VT's thresholds decide."""
    api = FakeApi()
    store_api(home.hass, api)
    home.add_zone("z1")
    ZoneLinkFactory(home.hass).create(home.fakes["z1"])
    runtime = await home.start()
    await home.advance(120)
    assert runtime.control.status is DeciderStatus.UNSUPPORTED
    assert runtime.command is True
    assert runtime.failed is False


async def test_a_registration_vt_refuses_is_tried_again_at_each_evaluation(home: Home) -> None:
    api = home.vt()
    api.fail_register = RuntimeError("refused")
    home.add_zone("z1")
    home.link("z1")
    runtime = await home.start()
    await home.advance(60)
    assert runtime.control.status is DeciderStatus.REFUSED
    assert runtime.command is True
    assert requests(home) == []
    api.fail_register = None
    await home.advance(60)
    assert runtime.control.status is DeciderStatus.REGISTERED
    assert home.boiler.is_on is True


async def test_a_new_api_object_from_vt_gets_the_decider_again(home: Home) -> None:
    runtime = await house(home, True, thresholds=False)
    new = home.new_api(TimedApi)
    await home.advance(TICK.total_seconds())
    assert new.get_central_boiler_decider() is not None
    assert runtime.control.status is DeciderStatus.REGISTERED
    assert new.get_feature_manager(MANAGER_NAME) is not None
    assert runtime.control.asked is not None
    assert runtime.command is True
    assert home.boiler.is_on is True


async def test_with_vt_not_loaded_the_control_is_waiting_and_unknown(home: Home) -> None:
    runtime = await home.start()
    assert runtime.control.status is DeciderStatus.WAITING
    assert runtime.control.configured is None
    assert runtime.control.asked is None
    assert runtime.control.other is None
    assert runtime.control.left_on is False


async def test_vt_asking_is_remembered_with_what_it_passed_and_got(home: Home) -> None:
    runtime = await house(home, True, thresholds=False)
    asked = runtime.control.asked
    assert asked is not None
    assert asked.thresholds is False
    assert asked.answer is True
    assert asked.boiler_on is True  # the follow-up question found VT has followed
    assert 0.0 <= home.clock.now - asked.at <= 2 * ALLOWED_S + 60


# --- the boiler left on -----------------------------------------------------------------------


async def test_vts_central_boiler_turned_off_while_it_runs_leaves_the_boiler_on(
    home: Home,
) -> None:
    runtime = await house(home, True, thresholds=False)
    assert runtime.control.asked is not None
    assert runtime.control.asked.boiler_on is True
    assert runtime.control.left_on is False
    home.boiler.has_activate = False
    home.boiler.has_deactivate = False  # VT's central boiler is turned off (M9)
    await flip(home, runtime, False)
    await home.advance(120)
    assert runtime.control.configured is False
    assert runtime.control.left_on is True
    assert home.boiler.is_on is True  # nothing can switch it off now
    assert runtime.failed is False
    assert runtime.command is False
    home.boiler.has_activate = True
    home.boiler.has_deactivate = True  # turned on again: VT decides and asks
    home.boiler.decide()
    await home.hass.async_block_till_done()
    assert runtime.control.left_on is False
    assert runtime.control.configured is True
    assert home.boiler.is_on is False


async def test_a_boiler_that_was_not_on_is_not_left_on(home: Home) -> None:
    runtime = await house(home, False, thresholds=False)
    home.boiler.has_activate = False
    home.boiler.has_deactivate = False
    await flip(home, runtime, True)
    await home.advance(300)
    assert runtime.control.configured is False
    assert runtime.control.left_on is False


async def test_a_start_decided_long_ago_counts_as_on_when_vt_never_told_the_state(
    home: Home,
) -> None:
    """``asked.boiler_on`` is None (VT reloaded), VT was told to heat, and more than the allowed
    time has passed: the boiler is taken to be on."""
    runtime = await house(home, True, thresholds=False)
    home.boiler.central_loaded(commands_changed=True)  # loads again: ``is_on`` unknown, VT asks
    await home.hass.async_block_till_done()
    asked = runtime.control.asked
    assert asked is not None
    assert asked.boiler_on is None
    assert asked.answer is True
    home.boiler.has_activate = False
    home.boiler.has_deactivate = False
    want(home, False)
    await home.advance(TICK.total_seconds())
    assert runtime.command is False
    assert runtime.control.configured is False
    assert runtime.control.asked is asked
    assert runtime.control.left_on is False  # decided a moment ago: VT may still be starting it
    await home.advance(ALLOWED_S + TICK.total_seconds())
    assert runtime.control.left_on is True


async def test_a_normal_stop_followed_by_lost_commands_does_not_leave_the_boiler_on(
    home: Home,
) -> None:
    """§17.1: ``asked.boiler_on`` is the state before VT's last question. The plugin stopped the
    boiler normally (VT answered False and switched it off); VT's commands are lost within 60 s;
    the follow-up request finds VT not configured. The boiler is off: not left on."""
    runtime = await house(home, True, thresholds=False)
    assert home.boiler.is_on is True
    await flip(home, runtime, False)  # the stop: VT is asked, answers, switches off
    await home.hass.async_block_till_done()
    assert home.boiler.is_on is False
    asked = runtime.control.asked
    assert asked is not None
    assert (asked.boiler_on, asked.answer) == (True, False)  # the state before the question
    home.boiler.has_activate = False
    home.boiler.has_deactivate = False  # within 60 s of the stop
    for _ in range(40):  # 20 minutes, one tick at a time
        await home.advance(TICK.total_seconds())
        assert runtime.control.left_on is False
    assert runtime.control.configured is False  # the follow-up request did find VT unconfigured
    assert home.boiler.is_on is False
    assert runtime.failed is False


async def test_a_stop_by_the_thresholds_then_lost_commands_does_not_leave_the_boiler_on(
    home: Home,
) -> None:
    """§17.1: the plugin's answer is None (its evaluations fail) and VT's thresholds say no heat:
    VT switched the boiler off; its commands are lost; a new request finds VT not configured. The
    boiler is not left on."""
    runtime = await house(home, True, thresholds=False)
    assert home.boiler.is_on is True
    with fail_evaluations():
        await home.advance(ANSWER_MAX_AGE_S + 2 * TICK.total_seconds())
        assert runtime.command is None
        assert home.boiler.is_on is False  # the thresholds took over
        asked = runtime.control.asked
        assert asked is not None
        assert (asked.boiler_on, asked.answer, asked.thresholds) == (True, None, False)
        home.boiler.has_activate = False
        home.boiler.has_deactivate = False
        links(home.hass)["z1"].stop_listening()
        home.link("z1")  # VT built the link again: the plugin asks (until VT accepts)
        for _ in range(10):
            await home.advance(TICK.total_seconds())
            assert runtime.control.left_on is False
        assert runtime.control.configured is False
    assert home.boiler.is_on is False


async def test_a_boiler_still_on_by_the_thresholds_when_the_commands_are_lost_is_left_on(
    home: Home,
) -> None:
    """The existing rule stays where the boiler really is on: the plugin does not work, VT's
    thresholds say heat, the commands are lost and a request finds VT not configured."""
    runtime = await house(home, True, thresholds=True)
    with fail_evaluations():
        await home.advance(ANSWER_MAX_AGE_S + 2 * TICK.total_seconds())
        assert runtime.command is None
        assert home.boiler.is_on is True
        home.boiler.has_activate = False
        home.boiler.has_deactivate = False
        links(home.hass)["z1"].stop_listening()
        home.link("z1")
        await home.advance(2 * TICK.total_seconds())
        assert runtime.control.configured is False
        assert runtime.control.left_on is True


async def test_a_reload_of_vts_central_configuration_in_mid_burn_keeps_the_boiler_and_its_state(
    home: Home,
) -> None:
    """§17.8 (VT 88cda8f keeps ``is_on`` over a reload): VT's configuration goes and comes back
    while the boiler burns for a zone that goes on asking: nothing is switched, the plugin's
    answer stays True, VT still says the boiler is on."""
    runtime = await house(home, True, thresholds=False)
    assert home.boiler.is_on is True
    burnt = list(home.boiler.trace)
    sent = list(home.boiler.commands)
    home.boiler.reload_central()
    await home.advance(120)
    assert home.boiler.is_on is True  # VT leaves the boiler alone while its configuration is away
    home.boiler.central_loaded()
    await home.hass.async_block_till_done()
    assert home.boiler.is_on is True
    asked = runtime.control.asked
    assert asked is not None
    assert (asked.boiler_on, asked.answer) == (True, True)  # not None: the state was kept
    assert runtime.control.configured is True
    assert runtime.control.left_on is False
    await home.advance(600)
    assert home.boiler.trace == burnt
    assert home.boiler.commands == sent  # not one command more: the burner never stopped
    assert runtime.control.left_on is False
    assert runtime.command is True


async def test_a_stop_while_vts_central_configuration_is_away_is_taken_up_when_it_is_back(
    home: Home,
) -> None:
    """§17.8: the zone stops asking during the reload; VT cannot be told, the boiler goes on; when
    the configuration is back VT asks, gets False and switches the boiler off."""
    runtime = await house(home, True, thresholds=False)
    home.boiler.reload_central()
    await flip(home, runtime, False)
    assert home.boiler.is_on is True
    assert runtime.control.configured is False
    home.boiler.central_loaded()
    await home.hass.async_block_till_done()
    await home.advance(TICK.total_seconds())
    assert home.boiler.is_on is False
    assert runtime.control.configured is True
    assert runtime.control.left_on is False
    asked = runtime.control.asked
    assert asked is not None
    assert (asked.boiler_on, asked.answer) == (True, False)


# --- ControlView.state and unanswered ---------------------------------------------------------


async def test_state_is_active_when_vt_asks_and_follows(home: Home) -> None:
    runtime = await house(home, True)
    assert runtime.control.state is runtime_module.ControlState.ACTIVE
    assert runtime.control.unanswered is False


async def test_state_waiting_before_the_decider_starts_and_while_vt_is_missing(
    home: Home,
) -> None:
    home.vt()
    home.add_zone("z1")
    home.link("z1")
    off = await home.start(decider=False)
    assert off.control.status is DeciderStatus.OFF
    assert off.control.state is runtime_module.ControlState.WAITING
    await off.async_stop()
    home.hass.config.components.remove(VT_DOMAIN)
    missing = await home.start()
    assert missing.control.status is DeciderStatus.WAITING
    assert missing.control.state is runtime_module.ControlState.WAITING


@pytest.mark.parametrize("how", ["unsupported", "refused"])
async def test_state_unsupported_for_a_vt_that_cannot_ask_or_refused(home: Home, how: str) -> None:
    api = home.vt()
    if how == "unsupported":
        api.supported = False
    else:
        api.fail_register = RuntimeError("refused")
    home.add_zone("z1")
    home.link("z1")
    runtime = await home.start()
    assert runtime.control.state is runtime_module.ControlState.UNSUPPORTED


async def test_state_taken_for_another_decider(home: Home) -> None:
    api = home.vt()
    api.register_central_boiler_decider(OtherDecider())
    runtime = await home.start()
    assert runtime.control.state is runtime_module.ControlState.TAKEN


async def test_state_not_configured_when_vt_refused_a_request(home: Home) -> None:
    runtime = await house(home, False, thresholds=False)
    home.boiler.has_activate = False
    home.boiler.has_deactivate = False
    await flip(home, runtime, True)
    assert runtime.control.status is DeciderStatus.REGISTERED
    assert runtime.control.configured is False
    assert runtime.control.state is runtime_module.ControlState.NOT_CONFIGURED


async def test_state_waiting_while_vt_never_asked_and_unanswered_after_the_margin(
    home: Home,
) -> None:
    """VT accepts the plugin's requests and never asks (it is not ready): "waiting" at once, and
    ``unanswered`` once FOLLOW_MARGIN_S has passed since the **first** accepted request — a repeated
    request does not start the time again."""
    home.vt()
    home.boiler.starting = True
    home.add_zone("z1")
    home.link("z1")
    runtime = await home.start()
    await home.advance(TICK.total_seconds())
    assert home.api is not None
    first = home.api.accepted_at[0]
    now = home.clock.now
    assert runtime.control.asked is None
    assert runtime.control.state is runtime_module.ControlState.WAITING
    home.clock.now = first + FOLLOW_MARGIN_S - 1
    assert runtime.control.unanswered is False
    home.clock.now = first + FOLLOW_MARGIN_S
    assert runtime.control.unanswered is True
    home.clock.now = now
    await home.advance(300)  # repeated requests every allowed time
    assert len(home.api.accepted_at) >= 3
    assert runtime.control.unanswered is True
    assert runtime.control.state is runtime_module.ControlState.WAITING
    home.boiler.finish_starting()  # VT asks at last
    await home.hass.async_block_till_done()
    assert runtime.control.asked is not None
    assert runtime.control.unanswered is False
    assert runtime.control.state is runtime_module.ControlState.ACTIVE


async def test_state_waiting_when_the_questions_stopped_after_a_request(home: Home) -> None:
    """VT asked once, then went silent (not ready again): a request it takes and does not answer
    makes the control "waiting" again after the margin."""
    runtime = await house(home, True, thresholds=False)
    assert runtime.control.state is runtime_module.ControlState.ACTIVE
    home.boiler.starting = True
    await flip(home, runtime, False)
    first_request = requests(home)[-1]
    assert runtime.control.unanswered is False
    assert first_request == home.clock.now
    home.clock.now = first_request + FOLLOW_MARGIN_S
    assert runtime.control.unanswered is True
    assert runtime.control.state is runtime_module.ControlState.WAITING


# --- settings apply live ----------------------------------------------------------------------


async def test_settings_saved_while_a_start_must_last_send_no_command_and_lose_no_timer(
    home: Home,
) -> None:
    home.vt()
    home.thresholds(False)
    home.add_zone("z1", active=False)
    home.link("z1")
    lasting = HouseParams(lasts_s=300.0)
    runtime = await home.start(Settings(house=lasting))
    await home.advance(TICK.total_seconds())
    home.fakes["z1"].is_device_active = True  # VT opens it: the start holds from the next tick
    await home.advance(TICK.total_seconds())
    assert runtime.command is False
    assert snap(runtime).decision.reason is HouseReason.TOO_SHORT
    await home.advance(120)
    registrations = home.api.calls.count("register") if home.api else 0
    link = links(home.hass)["z1"]
    commands = list(home.boiler.commands)
    calls = Counter()
    runtime.async_add_listener(calls)
    runtime.apply_settings(home.chosen(Settings(house=replace(lasting, end_k=0.2))))
    assert calls.calls == 1  # one evaluation, at once
    assert runtime.settings.house.end_k == 0.2
    assert runtime.failed is False
    await home.advance(150)
    assert runtime.command is False
    await home.advance(TICK.total_seconds())
    assert runtime.command is True  # counted from the opening, not from the saving
    assert home.api is not None
    assert home.api.calls.count("register") == registrations
    assert links(home.hass)["z1"] is link
    assert runtime.control.status is DeciderStatus.REGISTERED
    assert home.boiler.commands == [*commands, True]


async def test_settings_saved_while_the_boiler_burns_change_nothing_it_does(home: Home) -> None:
    runtime = await house(home, True, thresholds=False)
    base = len(requests(home))
    commands = list(home.boiler.commands)
    decider = home.api.get_central_boiler_decider() if home.api else None
    own = replace(BY_TEMPERATURE, own=0.5)
    runtime.apply_settings(Settings(zones={"z1": own}))
    await home.hass.async_block_till_done()
    assert view(runtime, "z1").settings == own
    assert snap(runtime).decision.zones["z1"].own_limit == pytest.approx(0.5)
    assert runtime.command is True
    assert home.boiler.commands == commands
    assert len(requests(home)) == base
    assert home.api is not None
    assert home.api.get_central_boiler_decider() is decider
    assert home.boiler.is_on is True


async def test_wrong_settings_saved_in_mid_burn_keep_the_answer_then_hand_over(home: Home) -> None:
    runtime = await house(home, True, thresholds=False)
    commands = list(home.boiler.commands)
    runtime.apply_settings(home.chosen(Settings(house=HouseParams(limit_k=math.nan))))
    for _ in range(3):
        await home.advance(TICK.total_seconds())
        assert runtime.command is True
    assert home.boiler.commands == commands
    await home.advance(TICK.total_seconds())
    assert runtime.command is None
    assert home.boiler.is_on is False  # the thresholds decide: the plugin does not work
    runtime.apply_settings(home.chosen())  # corrected
    await home.advance(RECOVER_S + TICK.total_seconds())
    assert runtime.command is True


async def test_settings_applied_to_a_stopped_runtime_do_nothing(home: Home) -> None:
    runtime = await house(home, True)
    await runtime.async_stop()
    snapshot, settings = snap(runtime), runtime.settings
    runtime.apply_settings(Settings(zones={"z1": BY_PERCENT}))
    assert runtime.snapshot is snapshot
    assert runtime.settings is settings


# --- the entry: setup, settings from the options, letting go ----------------------------------
#
# The real config flow, the real repairs' watcher and the real entities are set up with the entry.
# Home Assistant's forwarding of the platforms is only watched (``parts``): it runs as it is, and a
# test makes it fail or refuse where the case needs it. What is tested here is the setup's own
# order and what it leaves with VT.


class Parts:
    """The platforms' forwarding and unloading as Home Assistant does them, watched. A test sets
    ``forward.side_effect`` to run something before the real forwarding or to make it fail, and
    ``unload.return_value`` to a boolean to make Home Assistant's unload of the platforms give that
    answer in place of its own (the platforms stay set up)."""

    def __init__(self) -> None:
        self.forward = AsyncMock(return_value=None)
        self.unload = AsyncMock(return_value=None)


@pytest.fixture
def parts(monkeypatch: pytest.MonkeyPatch) -> Parts:
    found = Parts()
    real_forward = ConfigEntries.async_forward_entry_setups
    real_unload = ConfigEntries.async_unload_platforms

    async def forward(self: ConfigEntries, entry: Any, platforms: Any) -> None:
        await found.forward(entry, platforms)
        await real_forward(self, entry, platforms)

    async def unload(self: ConfigEntries, entry: Any, platforms: Any) -> bool:
        forced = await found.unload(entry, platforms)
        if forced is not None:
            return bool(forced)
        return await real_unload(self, entry, platforms)

    monkeypatch.setattr(ConfigEntries, "async_forward_entry_setups", forward)
    monkeypatch.setattr(ConfigEntries, "async_unload_platforms", unload)
    return found


async def set_up_entry(home: Home, options: Any = None) -> ZbdRuntime:
    """Set the home's entry up through Home Assistant with the given stored options (and the zones'
    way of calling, ``Home.options``); return the runtime the entry holds."""
    home.hass.config_entries.async_update_entry(home.entry, options=home.options(options))
    assert await home.hass.config_entries.async_setup(home.entry.entry_id)
    await home.hass.async_block_till_done()
    assert home.entry.state is ConfigEntryState.LOADED
    runtime = home.entry.runtime_data
    assert isinstance(runtime, ZbdRuntime)
    home.runtimes.append(runtime)
    return runtime


SETTINGS_WARNING = "Some settings could not be used and are back at their defaults"


def settings_warnings(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [m for m in messages(caplog, logging.WARNING) if SETTINGS_WARNING in m]


async def test_the_setup_registers_the_decider_last_after_the_first_evaluation(
    home: Home, parts: Parts
) -> None:
    api = home.vt()
    seen: dict[str, Any] = {}

    def at_platforms(*_args: Any, **_kwargs: Any) -> None:
        runtime = home.entry.runtime_data
        seen["platforms"] = (api.get_central_boiler_decider(), runtime.snapshot)

    parts.forward.side_effect = at_platforms
    original = IssueWatcher.async_start

    def watcher_start(self: IssueWatcher) -> None:
        seen["watcher"] = api.get_central_boiler_decider()
        original(self)

    with patch.object(IssueWatcher, "async_start", watcher_start):
        runtime = await set_up_entry(home)
    assert seen["platforms"][0] is None  # nothing registered yet
    assert seen["platforms"][1] is not None  # the first evaluation came first
    assert seen["watcher"] is None
    assert api.get_central_boiler_decider() is not None
    assert runtime.control.status is DeciderStatus.REGISTERED
    assert isinstance(home.hass.data[WATCHER_KEY], IssueWatcher)
    assert [a.answer for a in asks_of(home)][-1] is False  # VT asked at once: no zone, no heat


async def test_a_setup_finished_in_a_running_house_cuts_the_burn_once_and_heats_on_for_a_zone_open(
    home: Home, parts: Parts
) -> None:
    home.vt()
    home.thresholds(True)
    home.add_zone("z1")
    home.link("z1")
    home.boiler.decide()  # before the plugin, VT's thresholds start the boiler
    assert home.boiler.is_on is True
    before = len(home.boiler.commands)
    runtime = await set_up_entry(home)
    assert runtime.command is False
    assert home.boiler.commands[before:] == [False]
    await home.advance(TICK.total_seconds())
    assert runtime.command is True
    assert asks_of(home)[-1].answer is True
    await home.advance(300)
    assert home.boiler.commands[before:] == [False, True]  # once, and not again
    assert home.boiler.is_on is True


async def test_a_setup_finished_in_a_running_house_with_no_zone_open_switches_off(
    home: Home, parts: Parts
) -> None:
    home.vt()
    home.thresholds(True)
    home.add_zone("z1", active=False)  # asks, its valve closed
    home.link("z1")
    home.boiler.decide()
    assert home.boiler.is_on is True
    runtime = await set_up_entry(home)
    assert runtime.command is False
    assert home.boiler.is_on is False
    assert home.boiler.commands[-1:] == [False]
    await home.advance(300)
    assert home.boiler.is_on is False


async def test_a_setup_before_vt_is_loaded_registers_once_vt_is(home: Home, parts: Parts) -> None:
    runtime = await set_up_entry(home, {"zones": {"z1": {"way": "temperature"}}})
    assert runtime.control.status is DeciderStatus.WAITING
    assert runtime.command is None
    assert runtime.failed is False
    api = home.vt()
    home.add_zone("z1")
    home.link("z1")
    home.hass.bus.async_fire(EVENT_COMPONENT_LOADED, {"component": VT_DOMAIN})
    await home.hass.async_block_till_done()
    assert runtime.control.status is DeciderStatus.REGISTERED
    assert api.calls.count("register") == 1
    assert runtime.command is False  # VT has only just asked
    await home.advance(120)
    assert runtime.command is True
    assert api.calls.count("register") == 1


async def test_both_commands_missing_is_not_configured_and_no_crash(
    home: Home, parts: Parts, caplog: pytest.LogCaptureFixture
) -> None:
    home.vt()
    home.boiler.has_activate = False
    home.boiler.has_deactivate = False
    home.add_zone("z1")
    home.infos(**central_infos(activate="", deactivate=""))
    home.link("z1")
    runtime = await set_up_entry(home)
    await home.advance(120)
    assert runtime.failed is False
    assert snap(runtime).decision.state.on is True  # the zones are judged all the same
    assert runtime.command is False  # but no "heat" before VT can be told "no heat"
    assert snap(runtime).central.boiler.activate is False
    assert snap(runtime).central.boiler.deactivate is False
    assert runtime.control.configured is False
    assert runtime.control.state is runtime_module.ControlState.NOT_CONFIGURED
    assert home.boiler.commands == []
    assert not list(messages(caplog, logging.ERROR))


async def test_an_entry_with_the_older_builds_options_starts_and_decides(
    home: Home, parts: Parts, caplog: pytest.LogCaptureFixture
) -> None:
    """Stored values of settings the plugin no longer has are dropped without a word; a stray mode
    is an unknown key like any other."""
    home.vt()
    home.add_zone("z1")
    home.link("z1")
    options = {
        "level": "advanced",
        "boiler_entity_id": "binary_sensor.test_picked",
        "mode": "control",
        "start_delay_min": 5,
        "settle_max_min": 10,
        "house": {"start_delay_s": 300.0},
        "zone": {"settle_max_s": 900.0},
    }
    with caplog.at_level(logging.WARNING, logger=LOGGER):
        runtime = await set_up_entry(home, options)
    assert settings_warnings(caplog) == []
    assert runtime.settings == home.chosen()
    await home.advance(TICK.total_seconds())
    assert runtime.command is True
    assert home.boiler.is_on is True


async def test_saved_options_apply_at_once_without_a_reload(home: Home, parts: Parts) -> None:
    home.vt()
    home.add_zone("z1")
    home.add_zone("z2", on_percent=0.0, current_temperature=21.0)
    home.link_all()
    runtime = await set_up_entry(home)
    assert home.api is not None
    registrations = home.api.calls.count("register")
    decider = home.api.get_central_boiler_decider()
    assert view(runtime, "z1").settings == BY_TEMPERATURE
    saved = home.options({"house": {"limit_k": 0.5}, "zones": {"z1": {"way": "percent"}}})
    home.hass.config_entries.async_update_entry(home.entry, options=saved)
    await home.hass.async_block_till_done()
    assert home.entry.runtime_data is runtime  # not reloaded
    assert home.entry.state is ConfigEntryState.LOADED
    assert runtime.stopped is False
    assert runtime.settings.house == HouseParams(limit_k=0.5)
    assert view(runtime, "z1").settings == BY_PERCENT
    assert view(runtime, "z2").settings == BY_TEMPERATURE
    assert home.api.calls.count("register") == registrations
    assert home.api.get_central_boiler_decider() is decider
    assert len(home.entry.update_listeners) == 1
    assert parts.forward.await_count == 1  # the platforms were set up once


async def test_an_entry_with_no_options_judges_with_the_defaults_and_no_way_chosen(
    home: Home, parts: Parts, caplog: pytest.LogCaptureFixture
) -> None:
    home.way = None
    home.vt()
    home.add_zone("z1")
    home.link("z1")
    runtime = await set_up_entry(home)
    assert home.entry.options == {}
    assert runtime.settings == Settings()
    assert view(runtime, "z1").settings == ZoneSettings()
    await home.advance(120)
    assert runtime.command is False
    assert runtime.failed is False
    assert settings_warnings(caplog) == []


async def test_valid_options_log_no_warning(
    home: Home, parts: Parts, caplog: pytest.LogCaptureFixture
) -> None:
    home.vt()
    options = {
        "house": {"limit_k": 0.2, "end_k": 0.0, "lasts_s": 60.0},
        "heat": {"overrun_s": 600.0},
        "zones": {
            "z1": {"way": "temperature", "own_k": 0.3},
            "z2": {"way": "percent", "start_by": "alone_from", "own_w": 300.0},
            "z3": {"way": "percent", "start_by": "helps", "keep": "never"},
        },
    }
    runtime = await set_up_entry(home, options)
    assert runtime.settings.zone_of("z1") == replace(BY_TEMPERATURE, own=0.3)
    assert runtime.settings.zone_of("z2") == replace(BY_PERCENT, own=300.0)
    assert runtime.settings.zone_of("z3") == ZoneSettings(Way.PERCENT, False, None, Keep.NEVER)
    assert settings_warnings(caplog) == []


INVALID_OPTIONS = [
    (
        "two-wrong-one-good",
        {"house": {"limit_k": 2.5, "end_k": -0.1, "lasts_s": 60.0}},
        ("house.limit_k", "house.end_k"),
        Settings(house=HouseParams(lasts_s=60.0), zones={"z1": BY_TEMPERATURE}),
    ),
    ("bool-for-number", {"house": {"end_k": True}}, ("house.end_k",), None),
    ("text-for-number", {"house": {"end_k": "x"}}, ("house.end_k",), None),
    ("not-a-number", {"house": {"limit_k": math.nan}}, ("house.limit_k",), None),
    ("degrees-out-of-range", {"house": {"end_k": 15}}, ("house.end_k",), None),
    ("group-is-a-list", {"house": []}, ("house",), None),
    ("zones-is-a-list", {"zones": ["z1"]}, ("zones",), Settings()),
    ("a-zone-is-text", {"zones": {"z1": "percent"}}, ("zones.z1",), Settings()),
    ("a-way-there-is-not", {"zones": {"z1": {"way": "both"}}}, ("zones.z1.way",), Settings()),
    (
        "own-limit-out-of-its-range",
        {"zones": {"z1": {"way": "temperature", "own_k": 2.5}}},
        ("zones.z1.own_k",),
        None,
    ),
    (
        "flag-is-a-number",
        {"zones": {"z1": {"way": "temperature", "may_call": 0}}},
        ("zones.z1.may_call",),
        None,
    ),
]


@pytest.mark.parametrize(
    ("options", "named", "expected"),
    [pytest.param(o, n, e, id=i) for i, o, n, e in INVALID_OPTIONS],
)
async def test_stored_options_the_core_refuses_are_replaced_by_the_defaults_and_logged_once(
    home: Home,
    parts: Parts,
    caplog: pytest.LogCaptureFixture,
    options: dict[str, Any],
    named: tuple[str, ...],
    expected: Settings | None,
) -> None:
    """Negative (hand edit, a narrower range after an update): one WARNING naming each, the refused
    values back at their defaults, and the plugin still decides — never ``BAD_PARAMS``. A zone
    whose way cannot be used has none: it does not call."""
    home.vt()
    home.add_zone("z1")
    home.link("z1")
    with caplog.at_level(logging.WARNING, logger=LOGGER):
        runtime = await set_up_entry(home, options)
    warnings = settings_warnings(caplog)
    assert len(warnings) == 1
    for name in named:
        assert name in warnings[0]
    assert runtime.settings == (expected if expected is not None else home.chosen())
    assert runtime.failed is False
    await home.advance(120)
    assert snap(runtime).decision.reason is not HouseReason.BAD_PARAMS
    assert view(runtime, "z1").result.blocked is None
    assert runtime.command is (runtime.settings.zone_of("z1").way is not None)
    assert settings_warnings(caplog) == warnings


async def test_a_wrong_value_among_good_ones_is_replaced_alone(
    home: Home, parts: Parts, caplog: pytest.LogCaptureFixture
) -> None:
    home.vt()
    options = {
        "house": {"lasts_s": 60.0, "end_k": 15},
        "zones": {
            "z1": {"way": "percent", "start_by": "alone_from", "own_w": 0.0},
            "z2": {"way": "temperature"},
        },
    }
    runtime = await set_up_entry(home, options)
    assert runtime.settings == Settings(
        house=HouseParams(lasts_s=60.0), zones={"z1": BY_PERCENT, "z2": BY_TEMPERATURE}
    )
    warnings = settings_warnings(caplog)
    assert len(warnings) == 1
    assert "house.end_k" in warnings[0]
    assert "zones.z1.own_w" in warnings[0]
    assert "lasts_s" not in warnings[0]
    assert "z2" not in warnings[0]


@pytest.mark.parametrize(
    "options",
    [
        {"reading": {"stale_cycles": 3.0, "stale_min_s": 3600.0}},
        {"reading": "damaged"},
        {"reading": {}},
        {"reading": None},
        {"zone": {"wait_s": 1200.0, "weight": 2.0}},
        {"zone": {"wait_s": "x", "request_on": math.nan}},
        {"house": {"call_on": 2.0, "power_on_w": "x"}},
        {"alone": ["z1"], "joining": "z1", "level": "advanced"},
        {"zones": {"z1": {"way": "temperature", "weight": 2.0}}},
        {"house": {"limit_pct": 0.2}},
        {"house": {"limit_pct": "x"}},
        {"house": {"end_pct": 0.2}},
        {"house": {"end_pct": "x"}},
        {"zones": {"z1": {"way": "temperature", "own_pct": 0.3}}},
    ],
    ids=[
        "reading",
        "reading-damaged",
        "reading-empty",
        "reading-none",
        "zone",
        "zone-damaged",
        "votes",
        "lists-of-zones",
        "in-a-zones-record",
        "limit-by-per-cent",
        "limit-by-per-cent-damaged",
        "end-by-per-cent",
        "end-by-per-cent-damaged",
        "per-cent-of-a-zone",
    ],
)
async def test_the_keys_of_an_older_version_are_dropped_without_a_word_or_a_repair(
    home: Home, parts: Parts, caplog: pytest.LogCaptureFixture, options: dict[str, Any]
) -> None:
    """Stored names the plugin does not know: gone, whatever they hold; no warning, no "settings
    replaced" repair, the defaults in force."""
    home.vt()
    home.add_zone("z1")
    home.link("z1")
    with caplog.at_level(logging.WARNING, logger=LOGGER):
        runtime = await set_up_entry(home, options)
    assert runtime.settings == home.chosen()
    assert settings_warnings(caplog) == []
    await home.advance(120)
    raised = [issue_id for (domain, issue_id) in ir.async_get(home.hass).issues if domain == DOMAIN]
    assert "settings_replaced" not in raised
    assert runtime.failed is False


async def test_a_runtime_exposes_the_settings_it_judges_with(home: Home) -> None:
    settings = Settings(zones={"z1": BY_PERCENT})
    given = ZbdRuntime(home.hass, home.entry, settings)
    plain = ZbdRuntime(home.hass, home.entry)
    home.runtimes += [given, plain]
    assert given.settings is settings
    assert plain.settings == Settings()


async def test_unloading_the_entry_takes_the_decider_back_and_vt_decides_at_once(
    home: Home, parts: Parts
) -> None:
    home.vt()
    home.thresholds(False)
    home.add_zone("z1")
    home.link("z1")
    runtime = await set_up_entry(home)
    await home.advance(TICK.total_seconds())
    assert home.boiler.is_on is True
    plugin_entities = [
        e.entity_id
        for e in er.async_entries_for_config_entry(er.async_get(home.hass), home.entry.entry_id)
    ]
    assert plugin_entities  # the entities were set up
    for entity_id in plugin_entities:
        assert home.hass.states.get(entity_id) is not None
    assert await home.hass.config_entries.async_unload(home.entry.entry_id)
    await home.hass.async_block_till_done()
    assert home.entry.state is ConfigEntryState.NOT_LOADED
    assert runtime.stopped is True
    assert runtime.command is None
    assert runtime.answer is Outcome.DEFER
    assert home.api is not None
    assert home.api.get_central_boiler_decider() is None
    assert home.api.get_feature_manager(MANAGER_NAME) is None
    assert home.boiler.decisions[-1].asked is False
    assert home.boiler.is_on is False  # the thresholds' own decision, at that moment
    assert home.hass.data.get(NOTIFY_KEY) is None
    assert WATCHER_KEY not in home.hass.data  # the repairs' watcher is stopped
    for entity_id in plugin_entities:  # none shows a value any more (a restored one is unavailable)
        state = home.hass.states.get(entity_id)
        assert state is None or state.state == "unavailable"


async def test_a_failing_setup_never_registers_and_stops_the_runtime(
    home: Home, parts: Parts
) -> None:
    api = home.vt()
    home.add_zone("z1")
    home.link("z1")
    parts.forward.side_effect = RuntimeError("boom")
    assert not await home.hass.config_entries.async_setup(home.entry.entry_id)
    await home.hass.async_block_till_done()
    assert home.entry.state is ConfigEntryState.SETUP_ERROR
    runtime = home.entry.runtime_data
    assert runtime.stopped is True
    assert runtime.command is None
    assert "register" not in api.calls
    assert api.get_central_boiler_decider() is None
    assert asks_of(home) == []
    assert api.get_feature_manager(MANAGER_NAME) is None
    assert home.hass.data.get(NOTIFY_KEY) is None


async def test_a_watcher_that_cannot_start_fails_the_setup_without_a_registration(
    home: Home, parts: Parts
) -> None:
    api = home.vt()

    def boom() -> None:
        raise RuntimeError("watcher broke")

    with patch.object(IssueWatcher, "async_start", side_effect=boom):
        assert not await home.hass.config_entries.async_setup(home.entry.entry_id)
        await home.hass.async_block_till_done()
    assert home.entry.state is ConfigEntryState.SETUP_ERROR
    assert home.entry.runtime_data.stopped is True
    assert api.get_central_boiler_decider() is None
    assert "register" not in api.calls


async def test_a_refused_unload_of_a_plugin_that_stays_keeps_the_registration(
    home: Home, parts: Parts
) -> None:
    home.vt()
    home.add_zone("z1")
    home.link("z1")
    runtime = await set_up_entry(home)
    decider = home.api.get_central_boiler_decider() if home.api else None
    assert decider is not None
    parts.unload.return_value = False
    assert not await home.hass.config_entries.async_unload(home.entry.entry_id)
    await home.hass.async_block_till_done()
    assert home.entry.state is ConfigEntryState.FAILED_UNLOAD
    assert runtime.stopped is False
    assert runtime.control.status is DeciderStatus.REGISTERED
    assert home.api is not None
    assert home.api.get_central_boiler_decider() is decider
    await home.advance(120)
    assert runtime.command is True  # it goes on working
    assert asks_of(home)[-1].answer is True
    assert isinstance(home.hass.data[WATCHER_KEY], IssueWatcher)  # the watcher goes on, too


async def test_disabling_with_a_refused_unload_takes_the_decider_back_all_the_same(
    home: Home, parts: Parts
) -> None:
    home.vt()
    home.thresholds(False)
    home.add_zone("z1")
    home.link("z1")
    runtime = await set_up_entry(home)
    await home.advance(TICK.total_seconds())
    assert home.boiler.is_on is True
    parts.unload.return_value = False
    await home.hass.config_entries.async_set_disabled_by(
        home.entry.entry_id, ConfigEntryDisabler.USER
    )
    await home.hass.async_block_till_done()
    assert home.entry.disabled_by is ConfigEntryDisabler.USER
    assert home.api is not None
    assert home.api.get_central_boiler_decider() is None
    assert home.boiler.decisions[-1].asked is False
    assert home.boiler.is_on is False  # the thresholds decide at that moment
    assert runtime.control.status is DeciderStatus.OFF


async def test_removing_with_a_refused_unload_takes_the_decider_back_all_the_same(
    home: Home, parts: Parts
) -> None:
    home.vt()
    home.thresholds(False)
    home.add_zone("z1")
    home.link("z1")
    await set_up_entry(home)
    await home.advance(TICK.total_seconds())
    assert home.boiler.is_on is True
    parts.unload.return_value = False
    await home.hass.config_entries.async_remove(home.entry.entry_id)
    await home.hass.async_block_till_done()
    assert home.api is not None
    assert home.api.get_central_boiler_decider() is None
    assert home.boiler.decisions[-1].asked is False
    assert home.boiler.is_on is False


async def test_removing_a_plugin_that_never_started_raises_nothing(
    home: Home, parts: Parts
) -> None:
    home.vt()
    await home.hass.config_entries.async_remove(home.entry.entry_id)
    await home.hass.async_block_till_done()
    assert home.api is not None
    assert home.api.get_central_boiler_decider() is None


async def test_re_enabling_registers_again_and_heats_once_vt_has_asked(
    home: Home, parts: Parts
) -> None:
    home.vt()
    home.thresholds(False)
    home.add_zone("z1")
    home.link("z1")
    first = await set_up_entry(home)
    await home.advance(TICK.total_seconds())
    assert first.command is True
    await home.hass.config_entries.async_set_disabled_by(
        home.entry.entry_id, ConfigEntryDisabler.USER
    )
    await home.hass.async_block_till_done()
    assert home.entry.state is ConfigEntryState.NOT_LOADED
    assert home.api is not None
    assert home.api.get_central_boiler_decider() is None
    assert home.boiler.is_on is False
    await home.hass.config_entries.async_set_disabled_by(home.entry.entry_id, None)
    await home.hass.async_block_till_done()
    assert home.entry.state is ConfigEntryState.LOADED
    second = home.entry.runtime_data
    assert second is not first
    home.runtimes.append(second)
    assert second.control.status is DeciderStatus.REGISTERED
    assert second.command is False
    await home.advance(TICK.total_seconds())
    assert second.command is True
    assert home.boiler.is_on is True


# --- events and the loop ----------------------------------------------------------------------


async def test_an_evaluation_runs_every_thirty_seconds(home: Home) -> None:
    runtime = await house(home, True, settled=60)
    calls = Counter()
    runtime.async_add_listener(calls)
    await home.advance(30)
    assert calls.calls == 1
    await home.advance(90)
    assert calls.calls == 4


async def test_no_evaluation_runs_between_ticks(home: Home) -> None:
    runtime = await house(home, True, settled=60)
    calls = Counter()
    runtime.async_add_listener(calls)
    await home.advance(29)
    assert calls.calls == 0


async def test_a_zone_climate_change_is_evaluated_within_the_debounce_and_never_inline(
    home: Home,
) -> None:
    runtime = await house(home, True, settled=60)
    await home.advance(10, step=10)
    calls = Counter()
    runtime.async_add_listener(calls)
    set_state(home.hass, climate_entity("z1"), "off", preset_mode="none")
    assert calls.calls == 0  # nothing ran inside the call that set the state
    await home.hass.async_block_till_done()
    assert calls.calls == 1


async def test_ten_changes_in_a_second_are_at_most_two_evaluations(home: Home) -> None:
    runtime = await house(home, True, settled=60)
    await home.advance(10, step=10)
    calls = Counter()
    runtime.async_add_listener(calls)
    for i in range(10):
        set_state(home.hass, climate_entity("z1"), "heat", preset_mode=f"p{i}")
        await home.hass.async_block_till_done()
    assert calls.calls == 1  # the first at once, the other nine held back
    home.freezer.tick(timedelta(seconds=DEBOUNCE_S + 1))
    async_fire_time_changed(home.hass, dt_util.utcnow())
    await home.hass.async_block_till_done()
    assert calls.calls == 2


async def test_the_tracked_set_follows_a_zone_added_and_removed(home: Home) -> None:
    runtime = await house(home, True, settled=60)
    await home.advance(10, step=10)
    calls = Counter()
    runtime.async_add_listener(calls)
    home.add_zone("z2")
    home.link("z2")  # a zone VT builds later: its link wakes the loop
    await home.hass.async_block_till_done()
    await home.advance(10, step=10)
    before = calls.calls
    set_state(home.hass, climate_entity("z2"), "heat", preset_mode="eco")
    await home.hass.async_block_till_done()
    assert calls.calls == before + 1
    home.hass.config_entries._entries.pop("z2")  # the zone goes
    links(home.hass)["z2"].stop_listening()
    await home.hass.async_block_till_done()
    await home.advance(10, step=10)
    assert [z.unique_id for z in snap(runtime).zones] == ["z1"]
    before = calls.calls
    set_state(home.hass, climate_entity("z2"), "heat", preset_mode="comfort")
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
    home.link_all()
    await home.hass.async_block_till_done()
    assert 1 <= calls.calls <= 2


async def test_a_refresh_from_vt_is_an_evaluation_on_the_next_turn(home: Home) -> None:
    runtime = await house(home, True, settled=60)
    await home.advance(10, step=10)
    calls = Counter()
    runtime.async_add_listener(calls)
    assert await links(home.hass)["z1"].refresh_state() is False
    assert calls.calls == 0
    await home.hass.async_block_till_done()
    assert calls.calls == 1


async def test_a_second_start_changes_nothing(home: Home) -> None:
    runtime = await house(home, True, settled=60)
    await runtime.async_start()
    await home.hass.async_block_till_done()
    assert home.api is not None
    assert home.api.list_feature_managers() == [MANAGER_NAME]
    calls = Counter()
    runtime.async_add_listener(calls)
    await home.advance(30)
    assert calls.calls == 1  # one timer, not two


async def test_the_zones_changes_are_followed_and_vts_boiler_sensor_and_select_are_not(
    home: Home,
) -> None:
    """The climates' changes, VT's cycle ends and the links wake the loop (§7.5)."""
    runtime = await house(home, True, settled=60)
    await home.advance(10, step=10)
    calls = Counter()
    runtime.async_add_listener(calls)
    set_state(home.hass, BOILER_SENSOR, "on")
    set_state(home.hass, SELECT, "Stopped")
    await home.hass.async_block_till_done()
    assert calls.calls == 0
    set_state(home.hass, climate_entity("z1"), "heat", preset_mode="comfort")
    await home.hass.async_block_till_done()
    assert calls.calls == 1


# --- the log ----------------------------------------------------------------------------------


async def test_one_line_per_zone_when_its_line_changes_and_none_when_nothing_changed(
    home: Home, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG, logger=LOGGER)
    home.vt()
    home.add_zone("z1", title="Alpha")
    home.link("z1")
    runtime = await home.start()
    await home.advance(30)
    zone_lines = [m for m in messages(caplog) if m.startswith("Zone Alpha:")]
    assert len(zone_lines) >= 1
    assert "problem none" in zone_lines[-1]
    assert "blocked none" in zone_lines[-1]
    assert "wanted True" in zone_lines[-1]
    assert "unsure False" in zone_lines[-1]
    assert "opening True" in zone_lines[-1]
    await home.advance(90)
    assert [m for m in messages(caplog) if m.startswith("Zone Alpha:")] == zone_lines
    home.silent.add("z1")  # the sensor goes silent past VT's safety delay
    await home.advance(SAFETY_DELAY_MIN * 60 + 120)
    after = [m for m in messages(caplog) if m.startswith("Zone Alpha:")]
    assert len(after) == len(zone_lines) + 1
    assert "problem stale" in after[-1]
    assert "unsure True" in after[-1]
    assert runtime.failed is False


async def test_the_log_carries_no_entity_id_of_a_zone(
    caplog: pytest.LogCaptureFixture, home: Home
) -> None:
    caplog.set_level(logging.DEBUG, logger=LOGGER)
    home.vt()
    home.add_zone("z1", title="Alpha")
    home.link("z1")
    await home.start()
    await home.advance(300)
    zone_lines = [m for m in messages(caplog) if m.startswith("Zone ")]
    assert zone_lines
    assert not any("climate." in m or "sensor." in m for m in zone_lines)


# --- robustness -------------------------------------------------------------------------------


async def test_a_failing_evaluation_logs_error_once_keeps_the_answer_and_recovers(
    home: Home, caplog: pytest.LogCaptureFixture
) -> None:
    runtime = await house(home, True, thresholds=False)
    before = snap(runtime)
    calls = Counter()
    runtime.async_add_listener(calls)
    caplog.set_level(logging.DEBUG, logger=LOGGER)
    with fail_evaluations():
        await home.advance(60)
    assert runtime.failed is True
    assert runtime.command is True  # the last answer stands
    assert runtime.snapshot is before
    assert calls.calls >= 2
    errors = [m for m in messages(caplog, logging.ERROR) if "evaluation failed" in m]
    assert len(errors) == 1
    await home.advance(30)
    assert runtime.failed is False
    assert runtime.snapshot is not before
    assert runtime.command is True
    assert len([m for m in messages(caplog, logging.ERROR) if "evaluation failed" in m]) == 1


def vt_entries_unreadable() -> Any:
    """Home Assistant cannot list VT's config entries (other domains are listed as ever)."""
    real = ConfigEntries.async_entries

    def failing(self: ConfigEntries, domain: str | None = None, *args: Any, **kwargs: Any) -> Any:
        if domain == VT_DOMAIN:
            raise RuntimeError("entries broken")
        return real(self, domain, *args, **kwargs)

    return patch.object(ConfigEntries, "async_entries", failing)


async def test_vts_entries_that_cannot_be_read_fail_the_evaluation_and_keep_everything(
    home: Home, hass_storage: dict[str, Any], caplog: pytest.LogCaptureFixture
) -> None:
    """Not "VT has no zones" (which would be no heat): the evaluation fails, the answer stands,
    and the snapshot, the states and the totals stay as they were."""
    runtime = await house(home, True, thresholds=False, settled=900)
    before = snap(runtime)
    home.hass.bus.async_fire(EVENT_HOMEASSISTANT_FINAL_WRITE)
    await home.hass.async_block_till_done()
    saved = hass_storage[STORE_KEY]["data"]
    assert saved["zones"]["z1"]["run_s"] > 0
    caplog.set_level(logging.DEBUG, logger=LOGGER)
    with vt_entries_unreadable():
        runtime.async_evaluate()
    assert runtime.failed is True
    assert runtime.command is True
    assert runtime.snapshot is before
    assert len([m for m in messages(caplog, logging.ERROR) if "evaluation failed" in m]) == 1
    await runtime.async_stop()
    assert hass_storage[STORE_KEY]["data"] == saved


async def test_after_vts_entries_were_unreadable_the_next_evaluation_succeeds(home: Home) -> None:
    runtime = await house(home, True, thresholds=False, settled=900)
    before = snap(runtime)
    with vt_entries_unreadable():
        await home.advance(60)
    assert runtime.failed is True
    assert runtime.snapshot is before
    await home.advance(30)
    assert runtime.failed is False
    assert runtime.snapshot is not before
    assert runtime.command is True
    assert [z.unique_id for z in snap(runtime).zones] == ["z1"]


async def test_a_second_failure_after_a_recovery_is_logged_again(
    home: Home, caplog: pytest.LogCaptureFixture
) -> None:
    home.vt()
    runtime = await home.start()
    caplog.set_level(logging.DEBUG, logger=LOGGER)
    for _ in range(2):
        with fail_evaluations():
            runtime.async_evaluate()
            runtime.async_evaluate()
        assert runtime.failed is True
        runtime.async_evaluate()
        assert runtime.failed is False
    assert len([m for m in messages(caplog, logging.ERROR) if "evaluation failed" in m]) == 2


async def test_a_failure_before_any_judged_evaluation_gives_no_command(home: Home) -> None:
    home.vt()
    runtime = home.make()
    with fail_evaluations():
        await runtime.async_start()
    assert runtime.failed is True
    assert runtime.snapshot is None
    assert runtime.command is None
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


async def test_a_runtime_stopped_while_its_totals_load_never_starts(home: Home) -> None:
    api = home.vt()
    home.add_zone("z1")
    runtime = home.make()

    async def stop_during_load(self: Any) -> None:
        await runtime.async_stop()

    with patch.object(Store, "async_load", stop_during_load):
        await runtime.async_start()
    await home.hass.async_block_till_done()
    assert runtime.stopped is True
    assert runtime.snapshot is None
    assert runtime.command is None
    assert NOTIFY_KEY not in home.hass.data
    assert api.get_feature_manager(MANAGER_NAME) is None
    assert api.get_central_boiler_decider() is None


async def test_listeners_that_cannot_be_cancelled_do_not_stop_the_stop(
    home: Home, hass_storage: dict[str, Any]
) -> None:
    def cancel_fails() -> None:
        raise RuntimeError("cancel broken")

    home.vt()
    home.add_zone("z1")
    home.link("z1")
    with (
        patch.object(runtime_module, "async_track_time_interval", return_value=cancel_fails),
        patch.object(runtime_module, "async_track_state_change_event", return_value=cancel_fails),
    ):
        runtime = await home.start()
        await runtime.async_stop()
    assert runtime.stopped is True
    assert runtime.answer is Outcome.DEFER
    assert home.api is not None
    assert home.api.get_central_boiler_decider() is None
    assert "z1" in hass_storage[STORE_KEY]["data"]["zones"]


async def test_a_delayed_save_that_cannot_be_scheduled_warns_and_the_loop_goes_on(
    home: Home, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG, logger=LOGGER)
    home.vt()
    home.add_zone("z1")
    home.link("z1")
    with patch.object(Store, "async_delay_save", side_effect=RuntimeError("store broken")):
        runtime = await home.start()
        await home.advance(90)
    assert runtime.failed is False
    assert runtime.snapshot is not None
    assert runtime.command is True
    assert any("could not be saved" in m for m in messages(caplog, logging.WARNING))


async def test_a_failed_evaluation_calls_the_listeners_too(home: Home) -> None:
    home.vt()
    runtime = await home.start()
    calls = Counter()
    runtime.async_add_listener(calls)
    with fail_evaluations():
        runtime.async_evaluate()
    assert calls.calls == 1
    assert runtime.failed is True


async def test_an_evaluation_that_fails_leaves_the_states_as_they_were(home: Home) -> None:
    """None half-updated: after the failures the zone's state goes on — its opening is not counted
    again from zero."""
    home.vt()
    home.add_zone("z1", active=False)
    home.link("z1")
    runtime = await home.start()
    home.fakes["z1"].is_device_active = True
    await home.advance(TICK.total_seconds())
    since = view(runtime, "z1").result.open_since
    assert since is not None
    await home.advance(2 * TICK.total_seconds())
    with fail_evaluations():
        for _ in range(3):
            runtime.async_evaluate()
    assert runtime.failed is True
    await home.advance(TICK.total_seconds())
    assert runtime.failed is False
    assert view(runtime, "z1").result.open_since == since
    assert runtime.command is True


async def test_a_zone_whose_reading_raises_is_a_read_error_not_a_failure(home: Home) -> None:
    home.vt()
    home.add_zone("z1")
    home.link("z1")
    home.fakes["z1"].on_percent = RuntimeError("broken")
    runtime = await home.start()
    await home.advance(60)
    assert view(runtime, "z1").problem is Problem.READ_ERROR
    assert runtime.failed is False
    assert runtime.blind is True  # its only zone cannot be read
    assert runtime.command is None


async def test_nothing_is_written_to_vt_or_the_boiler_by_the_plugin(home: Home) -> None:
    """The plugin sends no service call; VT commands the boiler on its own account."""
    home.vt()
    home.add_zone("z1")
    home.link("z1")
    events: list[Event] = []

    @callback
    def record(event: Event) -> None:
        events.append(event)

    home.hass.bus.async_listen(EVENT_CALL_SERVICE, record)
    entities_before = set(er.async_get(home.hass).entities)
    services_before = {d: set(s) for d, s in home.hass.services.async_services().items()}
    entry = home.hass.config_entries.async_get_entry("z1")
    assert entry is not None
    data_before = dict(entry.data)
    vt_data_before = dict(home.hass.data[VT_DOMAIN])
    runtime = await home.start()
    for heat in (True, False, True):
        await home.set_thresholds(heat)
        await home.advance(300)
    assert runtime.command is True
    assert events == []
    assert set(er.async_get(home.hass).entities) == entities_before
    assert {d: set(s) for d, s in home.hass.services.async_services().items()} == services_before
    assert dict(entry.data) == data_before
    assert dict(home.hass.data[VT_DOMAIN]) == vt_data_before


# --- stop and the survivors -------------------------------------------------------------------


async def test_after_stop_nothing_is_evaluated_on_a_tick_or_an_event(home: Home) -> None:
    runtime = await house(home, True, settled=60)
    calls = Counter()
    runtime.async_add_listener(calls)
    await runtime.async_stop()
    snapshot = runtime.snapshot
    await home.advance(120)
    set_state(home.hass, climate_entity("z1"), "off")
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
    assert home.api is not None
    assert home.api.get_feature_manager(MANAGER_NAME) is None
    assert await link.refresh_state() is False  # VT's managers stay inert
    assert link.stop_listening() is None
    await home.hass.async_block_till_done()


async def test_after_stop_the_command_is_none_even_with_a_snapshot_that_said_heat(
    home: Home,
) -> None:
    runtime = await house(home, True, settled=60)
    assert runtime.command is True
    await runtime.async_stop()
    assert runtime.snapshot is not None
    assert runtime.snapshot.decision.outcome is Outcome.HEAT
    assert runtime.command is None
    assert runtime.answer is Outcome.DEFER


async def test_stopping_twice_is_no_error(home: Home) -> None:
    home.vt()
    runtime = await home.start()
    await runtime.async_stop()
    await runtime.async_stop()
    assert runtime.answer is Outcome.DEFER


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


async def test_a_new_runtime_after_a_stop_reads_the_same_links_and_registers_again(
    home: Home,
) -> None:
    """The plugin's reload: VT keeps its managers; the next runtime reads them, registers again,
    and says "no heat" until VT has asked it."""
    home.vt()
    home.add_zone("z1")
    old = await home.start()
    link = home.link("z1")
    await home.advance(60)
    assert view(old, "z1").linked is True
    assert old.command is True
    await old.async_stop()
    new = await home.start()
    assert links(home.hass)["z1"] is link
    assert view(new, "z1").linked is True
    assert snap(new).registration is Registration.REGISTERED
    assert new.control.status is DeciderStatus.REGISTERED
    assert new.command is False
    await home.advance(TICK.total_seconds())
    assert new.command is True


@pytest.mark.parametrize("how", ["api-removed", "vt-not-loaded"])
async def test_vt_going_away_is_blind_the_answer_stands_then_vt_decides(
    home: Home, how: str
) -> None:
    runtime = await house(home, True, thresholds=False)
    if how == "api-removed":
        del home.hass.data[VT_DOMAIN]
    else:
        home.hass.config.components.remove(VT_DOMAIN)
    await home.advance(60)
    assert runtime.failed is False
    assert snap(runtime).registration is Registration.WAITING
    assert view(runtime, "z1").linked is True  # VT's thermostats are still there
    assert runtime.blind is True
    assert runtime.command is True  # the last answer stands
    await home.advance(ANSWER_MAX_AGE_S)
    assert runtime.command is None


# --- the comparison with VT's own rule --------------------------------------------------------


def compare_of(runtime: ZbdRuntime) -> Any:
    return snap(runtime).compare


async def idle_house(home: Home, thresholds: bool | None) -> ZbdRuntime:
    """One zone that asks nothing, VT's thresholds as given."""
    home.vt()
    if thresholds is not None:
        home.thresholds(thresholds)
    home.add_zone("z1", **NO_ASK)
    home.link("z1")
    runtime = await home.start()
    await home.advance(SETTLED_S)
    assert snap(runtime).decision.outcome is Outcome.IDLE
    return runtime


async def asking_house(home: Home, thresholds: bool | None) -> ZbdRuntime:
    """One zone that asks and is open, VT's thresholds as given."""
    home.vt()
    if thresholds is not None:
        home.thresholds(thresholds)
    home.add_zone("z1", on_percent=1.0)
    home.link("z1")
    runtime = await home.start()
    await home.advance(SETTLED_S)
    assert snap(runtime).decision.outcome is Outcome.HEAT
    return runtime


async def test_vt_heating_while_the_zones_ask_nothing_counts_needless_call_minutes(
    home: Home,
) -> None:
    runtime = await idle_house(home, True)
    assert compare_of(runtime).kind is Agreement.NEEDLESS_CALL
    before = compare_of(runtime).needless_s
    await home.advance(600)
    assert compare_of(runtime).needless_s - before == pytest.approx(600.0, abs=30.0)
    assert compare_of(runtime).waiting_s == 0.0
    assert compare_of(runtime).needless_spells == 1


async def test_the_plugin_heating_while_the_thresholds_say_no_counts_waiting_minutes(
    home: Home,
) -> None:
    runtime = await asking_house(home, False)
    assert compare_of(runtime).kind is Agreement.ZONE_WAITING
    before = compare_of(runtime).waiting_s
    await home.advance(600)
    assert compare_of(runtime).waiting_s - before == pytest.approx(600.0, abs=30.0)
    assert compare_of(runtime).needless_s == 0.0
    assert compare_of(runtime).waiting_spells == 1


async def test_the_two_agreeing_counts_agreement_and_no_spell(home: Home) -> None:
    runtime = await asking_house(home, True)
    before = compare_of(runtime).agree_s
    await home.advance(300)
    state = compare_of(runtime)
    assert state.kind is Agreement.AGREE
    assert state.agree_s - before == pytest.approx(300.0, abs=30.0)
    assert state.needless_s == state.waiting_s == 0.0
    assert state.needless_spells == state.waiting_spells == 0


async def test_while_the_plugin_has_no_answer_the_time_is_not_compared(home: Home) -> None:
    """Blind from the start: no judged evaluation, no answer — nothing to compare."""
    home.vt()
    home.thresholds(True)
    home.add_zone("z1", **NO_ASK)  # no link: unlinked, so blind
    runtime = await home.start()
    await home.advance(300)
    assert runtime.blind is True
    state = compare_of(runtime)
    assert state.kind is Agreement.NOT_COMPARED
    assert state.unjudged_s == pytest.approx(300.0, abs=60.0)
    assert state.needless_s == state.waiting_s == state.agree_s == 0.0
    assert state.needless_spells == state.waiting_spells == 0


@pytest.mark.parametrize("how", ["vt-never-asks", "another-decider", "unsupported"])
async def test_where_vt_does_not_ask_the_plugin_the_kind_is_not_compared(
    home: Home, how: str
) -> None:
    api = home.vt()
    if how == "vt-never-asks":
        home.boiler.starting = True
    elif how == "another-decider":
        api.register_central_boiler_decider(OtherDecider())
    else:
        api.supported = False
    home.add_zone("z1", **NO_ASK)
    home.link("z1")
    runtime = await home.start()
    await home.advance(300)
    assert runtime.command is False  # the plugin has its answer
    state = compare_of(runtime)
    assert state.kind is Agreement.NOT_COMPARED
    assert state.agree_s == state.needless_s == state.waiting_s == 0.0


async def test_the_comparison_follows_a_change_of_vts_thresholds(home: Home) -> None:
    runtime = await idle_house(home, False)
    assert compare_of(runtime).kind is Agreement.AGREE
    await home.set_thresholds(True)
    await home.advance(120)
    assert compare_of(runtime).kind is Agreement.NEEDLESS_CALL
    assert compare_of(runtime).needless_spells == 1
    await home.set_thresholds(False)
    await home.advance(60)
    assert compare_of(runtime).kind is Agreement.AGREE
    await home.set_thresholds(True)
    await home.advance(60)
    assert compare_of(runtime).needless_spells == 2


async def test_a_failed_evaluation_counts_no_time_in_any_total(home: Home) -> None:
    runtime = await idle_house(home, True)
    await home.advance(300)
    before = compare_of(runtime)
    assert before.kind is Agreement.NEEDLESS_CALL
    with fail_evaluations():
        await home.advance(60)  # shorter than the answer's limit: the plugin still answers
        assert runtime.failed is True
        assert snap(runtime).compare is before
        assert runtime._compare.last is None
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
    assert compare_of(runtime).needless_spells == before.needless_spells


async def test_a_failed_evaluation_makes_the_kind_not_compared_and_changes_nothing_else(
    home: Home,
) -> None:
    runtime = await idle_house(home, True)
    before = runtime._compare
    assert before.kind is Agreement.NEEDLESS_CALL
    assert before.since is not None
    with fail_evaluations():
        runtime.async_evaluate()
    assert runtime._compare == replace(before, last=None, kind=Agreement.NOT_COMPARED, since=None)
    assert runtime._compare.judged == before.judged


async def test_the_comparison_after_a_failed_stretch_starts_again_without_a_new_spell(
    home: Home,
) -> None:
    runtime = await idle_house(home, True)
    await home.advance(300)
    before = compare_of(runtime)
    before_at = snap(runtime).at
    assert before.kind is Agreement.NEEDLESS_CALL
    with fail_evaluations():
        await home.advance(60)
        assert runtime.failed is True
        assert runtime._compare.kind is Agreement.NOT_COMPARED
        assert runtime._compare.since is None
    await home.advance(30)
    assert runtime.failed is False
    recovered = compare_of(runtime)
    assert recovered.kind is Agreement.NEEDLESS_CALL
    assert recovered.since is not None
    assert recovered.since >= before_at + 60
    assert recovered.since <= snap(runtime).at
    assert recovered.needless_s == before.needless_s
    assert recovered.needless_spells == before.needless_spells
    assert recovered.waiting_spells == before.waiting_spells


# --- the totals' storage ----------------------------------------------------------------------

TOTALS = {"run_s": 100.0, "asked_s": 50.0, "no_rule_s": 7.0, "unopened_s": 3.0}
COMPARE = {
    "basis": "thresholds",
    "counted_since": 1_700_000_000.0,
    "agree_s": 10.0,
    "needless_s": 600.0,
    "waiting_s": 120.0,
    "unjudged_s": 30.0,
    "needless_spells": 3,
    "waiting_spells": 2,
}
NOW_TS = 1_797_595_200.0  # 2026-12-18 12:00:00 UTC, the fixture's clock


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


async def restored_compare(
    home: Home, hass_storage: dict[str, Any], compare: Any, zones: Any = None
) -> dict[str, Any]:
    """Start (no zone) with ``compare`` stored, stop at once, and return what was saved."""
    stored(hass_storage, {"zones": {} if zones is None else zones, "compare": compare})
    home.vt()
    await home.start()
    await home.stop()
    saved = hass_storage[STORE_KEY]["data"]["compare"]
    assert isinstance(saved, dict)
    return saved


async def test_saved_totals_are_restored(home: Home, hass_storage: dict[str, Any]) -> None:
    assert await restored(home, hass_storage, dict(TOTALS)) == TOTALS


@pytest.mark.parametrize("bad", ["x", -1, -0.5, math.nan, True, False, None, [], 10**400, math.inf])
@pytest.mark.parametrize("field", ["run_s", "no_rule_s", "unopened_s"])
async def test_a_wrong_total_restores_as_zero(
    home: Home, hass_storage: dict[str, Any], field: str, bad: Any
) -> None:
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
    caplog.set_level(logging.DEBUG, logger=LOGGER)
    stored(hass_storage, top)
    home.vt()
    home.add_zone("z1")
    runtime = await home.start()
    assert runtime.failed is False
    await home.stop()
    saved = hass_storage[STORE_KEY]["data"]["zones"]["z1"]
    assert saved == dict.fromkeys(TOTALS, 0.0)
    warned = [m for m in messages(caplog, logging.WARNING) if "could not be restored" in m]
    quiet = top is None or (isinstance(top, dict) and "zones" not in top)
    assert len(warned) == (0 if quiet else 1)


@pytest.mark.parametrize("top", [[], "text", 5])
async def test_a_wrong_top_level_warns_once(
    home: Home, hass_storage: dict[str, Any], caplog: pytest.LogCaptureFixture, top: Any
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
    home.link("z1")
    with patch.object(Store, "async_load", AsyncMock(side_effect=OSError("disk gone"))):
        runtime = await home.start()
    assert runtime.failed is False
    await home.advance(TICK.total_seconds())
    assert runtime.command is True
    assert [m for m in messages(caplog, logging.WARNING) if "could not be restored" in m]


async def test_no_stored_file_is_a_clean_start(
    home: Home, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG, logger=LOGGER)
    home.vt()
    runtime = await home.start()
    assert runtime.failed is False
    assert [m for m in messages(caplog, logging.WARNING) if "could not be restored" in m] == []


async def test_the_totals_are_saved_at_stop_for_the_zones_vt_still_has(
    home: Home, hass_storage: dict[str, Any]
) -> None:
    """A zone unticked in VT when the plugin starts keeps its totals; one VT no longer has does
    not."""
    unticked = {**TOTALS, "run_s": 200.0}
    stored(hass_storage, {"zones": {"z1": dict(TOTALS), "gone": dict(TOTALS), "z3": unticked}})
    home.vt()
    home.add_zone("z1")
    home.add_zone("z3", counted=False)
    await home.start()
    await home.stop()
    saved = hass_storage[STORE_KEY]
    assert saved["version"] == STORE_VERSION
    assert saved["data"]["zones"] == {"z1": TOTALS, "z3": unticked}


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
    home.vt()
    home.add_zone("z1", on_percent=1.0)
    await home.start()
    home.link("z1")
    await home.advance(SAVE_DELAY_S + 120)
    assert STORE_KEY in hass_storage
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


async def test_the_store_holds_the_comparison_with_its_basis_and_seven_keys(
    home: Home, hass_storage: dict[str, Any]
) -> None:
    runtime = await idle_house(home, True)
    await home.advance(300)
    await home.stop()
    saved = hass_storage[STORE_KEY]["data"]
    assert set(saved) == {"zones", "compare"}
    assert set(saved["compare"]) == set(COMPARE)
    assert saved["compare"]["basis"] == "thresholds"
    live = compare_of(runtime)
    assert saved["compare"]["needless_s"] == live.needless_s > 0.0
    assert saved["compare"]["counted_since"] == live.counted_since
    assert saved["compare"]["needless_spells"] == 1
    assert "z1" in saved["zones"]


async def test_a_saved_comparison_is_restored(home: Home, hass_storage: dict[str, Any]) -> None:
    assert await restored_compare(home, hass_storage, dict(COMPARE)) == COMPARE


@pytest.mark.parametrize(
    "basis", [ABSENT, "boiler_sensor", "", None, 5, ["thresholds"], True], ids=repr
)
async def test_a_comparison_made_with_another_basis_or_none_is_a_fresh_start(
    home: Home, hass_storage: dict[str, Any], basis: Any
) -> None:
    """Totals without ``"basis": "thresholds"`` were made with the state of an entity: they start
    again, and what is saved afterwards carries the new basis."""
    compare = {k: v for k, v in COMPARE.items() if k != "basis"}
    if basis is not ABSENT:
        compare["basis"] = basis
    saved = await restored_compare(home, hass_storage, compare)
    assert saved["needless_s"] == saved["waiting_s"] == saved["agree_s"] == 0.0
    assert saved["needless_spells"] == saved["waiting_spells"] == 0
    assert saved["basis"] == "thresholds"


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
    await home.advance(120)
    assert compare_of(runtime).needless_s == COMPARE["needless_s"]


async def test_the_kind_the_last_and_the_spell_are_not_restored(
    home: Home, hass_storage: dict[str, Any]
) -> None:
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
    saved = await restored_compare(home, hass_storage, {**COMPARE, "counted_since": bad})
    assert saved["counted_since"] == pytest.approx(NOW_TS, abs=2.0)
    assert saved["needless_s"] == COMPARE["needless_s"]


async def test_a_missing_comparison_field_restores_as_zero(
    home: Home, hass_storage: dict[str, Any]
) -> None:
    saved = await restored_compare(home, hass_storage, {"basis": "thresholds", "needless_s": 600.0})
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
async def test_data_that_is_not_a_mapping_restores_nothing(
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
    assert len(warnings) == (0 if data is None else 1)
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
    runtime = await idle_house(home, True)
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
    runtime = await asking_house(home, True)
    await home.advance(300)
    zone = view(runtime, "z1")
    totals = runtime.totals["zones"]["z1"]  # type: ignore[index]
    assert zone.run_s == totals["run_s"] > 0.0
    assert zone.asking_share is not None
    assert zone.asking_share == pytest.approx(totals["asked_s"] / totals["run_s"])
    assert 0.0 < zone.asking_share <= 1.0


async def test_a_view_before_any_run_time_has_no_asking_share(home: Home) -> None:
    home.vt()
    home.add_zone("z1")
    home.link("z1")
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
    home.link("z1")
    runtime = await home.start()
    zone = view(runtime, "z1")
    assert zone.run_s == 200.0
    assert zone.asking_share == 0.25


def test_the_new_fields_come_last_with_their_defaults() -> None:
    zone_fields = ZoneView.__dataclass_fields__
    assert zone_fields["asking_share"].default is None
    assert zone_fields["run_s"].default == 0.0
    assert zone_fields["power_w"].default is None
    assert zone_fields["has_percent"].default is None
    assert list(zone_fields)[-3:] == ["settings", "power_w", "has_percent"]
    assert Snapshot.__dataclass_fields__["boiler_on"].default is None
    assert Snapshot.__dataclass_fields__["threshold_w"].default is None
    assert {
        name: Snapshot.__dataclass_fields__[name].default
        for name in list(Snapshot.__dataclass_fields__)[-5:]
    } == {
        "boiler_on": None,
        "threshold_w": None,
        "held_off": False,
        "held_for_s": None,
        "held_off_signal": Signal.NOT_SET,
    }


async def test_the_totals_are_a_read_only_view_equal_to_what_the_store_writes(
    home: Home, hass_storage: dict[str, Any]
) -> None:
    runtime = await asking_house(home, True)
    await home.advance(120)
    totals = runtime.totals
    with pytest.raises(TypeError):
        totals["zones"] = {}  # type: ignore[index]
    with pytest.raises(AttributeError):
        runtime.totals = {}  # type: ignore[misc]
    await home.stop()
    assert dict(runtime.totals) == hass_storage[STORE_KEY]["data"]
    assert set(runtime.totals) == {"zones", "compare"}


# --- the reset of a zone that keeps asking ----------------------------------------------------

KEEPING = {"run_s": 1000.0, "asked_s": 900.0, "no_rule_s": 7.0, "unopened_s": 3.0}
"""A zone that has asked for nine tenths of its run time; the never totals are small numbers."""
RUN_S = 240


def quick_checks() -> Settings:
    """The checks' minimum run time and hold made short, so a zone is flagged within a test."""
    return Settings(checks=replace(CheckParams(), rogue_min_run_s=100.0, rogue_hold_s=60.0))


async def rogue_house(home: Home, hass_storage: dict[str, Any], *, two: bool = False) -> ZbdRuntime:
    """z1 (and z2) asking, open, with stored totals over the share; flagged after a few ticks."""
    stored(
        hass_storage,
        {"zones": {"z1": dict(KEEPING), "z2": {**KEEPING, "run_s": 2000.0, "asked_s": 1800.0}}},
    )
    home.vt()
    home.add_zone("z1", on_percent=1.0)
    if two:
        home.add_zone("z2", on_percent=1.0)
    home.link_all()
    runtime = await home.start(quick_checks())
    await home.advance(RUN_S)
    assert view(runtime, "z1").rogue is True
    return runtime


def zone_totals(runtime: ZbdRuntime, uid: str) -> dict[str, float]:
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
    assert other.rogue is True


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
    assert zone.run_s < KEEPING["run_s"]


async def latched_house(home: Home, on_percent: float) -> ZbdRuntime:
    """z1 open and at the given demand, the default checks, run for a while."""
    home.vt()
    home.add_zone("z1", on_percent=on_percent)
    home.link("z1")
    runtime = await home.start()
    await home.advance(RUN_S)
    return runtime


async def test_after_a_reset_a_zone_still_at_full_demand_counts_asking_time_at_once(
    home: Home,
) -> None:
    runtime = await latched_house(home, 1.0)
    assert view(runtime, "z1").asking_share is not None
    assert runtime.reset_rogue("z1") is True
    assert view(runtime, "z1").run_s == 0.0
    await home.advance(60)
    totals = zone_totals(runtime, "z1")
    assert 0.0 < totals["run_s"] <= 60.0 + TICK.total_seconds()
    assert totals["asked_s"] == pytest.approx(totals["run_s"])
    assert view(runtime, "z1").asking_share == pytest.approx(1.0)


async def test_after_a_reset_a_zone_latched_and_now_between_85_and_95_percent_asks_at_once(
    home: Home,
) -> None:
    runtime = await latched_house(home, 1.0)
    home.fakes["z1"].on_percent = 0.9  # between the release and the start: the latch holds
    await home.advance(120)
    before = zone_totals(runtime, "z1")
    assert before["asked_s"] > 0.0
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


async def test_a_zone_that_is_not_known_cannot_be_reset_and_nothing_changes(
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
    runtime = await rogue_house(home, hass_storage)
    totals = zone_totals(runtime, "z1")
    assert runtime.reset_rogue(unique_id) is False
    assert zone_totals(runtime, "z1") == totals
    assert view(runtime, "z1").rogue is True


async def test_a_zone_unticked_in_vt_cannot_be_reset(
    home: Home, hass_storage: dict[str, Any]
) -> None:
    runtime = await rogue_house(home, hass_storage, two=True)
    entry = home.hass.config_entries.async_get_entry("z2")
    assert entry is not None
    home.hass.config_entries.async_update_entry(
        entry, data={**entry.data, "used_by_controls_central_boiler": False}
    )
    await home.advance(60)
    assert "z2" not in {z.unique_id for z in snap(runtime).zones}
    before = zone_totals(runtime, "z2")
    assert runtime.reset_rogue("z2") is False
    assert runtime.reset_rogue("z1") is True
    assert zone_totals(runtime, "z2") == before


# --- a zone unticked in VT for a moment keeps its totals ---------------------------------------


def tick(home: Home, uid: str, counted: bool) -> None:
    """The user ticks the thermostat for VT's central boiler, or takes the tick away."""
    entry = home.hass.config_entries.async_get_entry(uid)
    assert entry is not None
    data = {**entry.data, "used_by_controls_central_boiler": counted}
    home.hass.config_entries.async_update_entry(entry, data=data)


async def counted_house(home: Home, hass_storage: dict[str, Any]) -> ZbdRuntime:
    """One zone for each count: z1 runs and asks, z2 asks behind a shut valve, z3 has no request."""
    uids = ("z1", "z2", "z3")
    stored(hass_storage, {"zones": {uid: dict(KEEPING) for uid in uids}})
    home.vt()
    home.add_zone("z1", on_percent=1.0)
    home.add_zone("z2", on_percent=1.0, active=False)
    home.add_zone("z3").on_percent = None
    home.link_all()
    runtime = await home.start(quick_checks())
    await home.advance(RUN_S)
    assert zone_totals(runtime, "z1")["asked_s"] > KEEPING["asked_s"]
    assert zone_totals(runtime, "z2")["unopened_s"] > KEEPING["unopened_s"]
    assert zone_totals(runtime, "z3")["no_rule_s"] > KEEPING["no_rule_s"]
    return runtime


@pytest.mark.parametrize("evaluations", [1, 10])
async def test_a_zone_unticked_for_a_while_keeps_its_totals_and_they_grow_on(
    home: Home, hass_storage: dict[str, Any], evaluations: int
) -> None:
    runtime = await counted_house(home, hass_storage)
    before = {uid: zone_totals(runtime, uid) for uid in home.fakes}
    assert view(runtime, "z1").rogue is True
    for uid in home.fakes:
        tick(home, uid, False)
    for _ in range(evaluations):
        await home.advance(30)
        assert snap(runtime).zones == ()
        assert {uid: zone_totals(runtime, uid) for uid in home.fakes} == before
    for uid in home.fakes:
        tick(home, uid, True)
    await home.advance(30)
    assert {uid: zone_totals(runtime, uid) for uid in home.fakes} == before
    assert view(runtime, "z1").run_s == before["z1"]["run_s"]
    assert view(runtime, "z1").rogue is False  # how long it has been over the share begins anew
    await home.advance(30)
    for uid, name in (
        ("z1", "run_s"),
        ("z1", "asked_s"),
        ("z2", "unopened_s"),
        ("z3", "no_rule_s"),
    ):
        assert zone_totals(runtime, uid)[name] == before[uid][name] + 30.0
    await home.advance(30)
    assert view(runtime, "z1").rogue is True


async def test_the_totals_of_an_unticked_zone_are_stored(
    home: Home, hass_storage: dict[str, Any]
) -> None:
    runtime = await counted_house(home, hass_storage)
    before = {uid: zone_totals(runtime, uid) for uid in home.fakes}
    tick(home, "z2", False)
    await home.advance(30)
    await home.stop()
    saved = hass_storage[STORE_KEY]["data"]["zones"]
    assert set(saved) == {"z1", "z2", "z3"}
    assert saved["z2"] == before["z2"]


async def test_a_spell_of_an_open_valve_begins_anew_after_a_zone_was_unticked(home: Home) -> None:
    """Its valve is open for good, but the count of asking behind a shut valve ends only once it has
    been seen open for two minutes on end."""
    home.vt()
    home.valve_time(OPENING_S)
    home.add_zone("z1", active=False)
    home.link("z1")
    runtime = await home.start()
    await home.advance(300)
    await switch(home, "z1", True)
    await home.advance(OPENING_S + 60)
    assert view(runtime, "z1").result.open is True
    unopened = zone_totals(runtime, "z1")["unopened_s"]
    assert unopened > 0.0
    tick(home, "z1", False)
    await home.advance(30)
    tick(home, "z1", True)
    await home.advance(30)
    assert view(runtime, "z1").result.open is True
    await home.advance(PERSIST_S - 30)
    assert zone_totals(runtime, "z1")["unopened_s"] == unopened
    await home.advance(30)
    assert zone_totals(runtime, "z1")["unopened_s"] == 0.0


async def test_a_zone_removed_from_vt_loses_its_totals(
    home: Home, hass_storage: dict[str, Any]
) -> None:
    runtime = await counted_house(home, hass_storage)
    tick(home, "z2", False)
    await home.advance(30)
    assert await home.hass.config_entries.async_remove("z2")
    await home.advance(30)
    zones = runtime.totals["zones"]
    assert set(zones) == {"z1", "z3"}  # type: ignore[call-overload]
    await home.stop()
    assert set(hass_storage[STORE_KEY]["data"]["zones"]) == {"z1", "z3"}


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
    with fail_evaluations():
        result = runtime.reset_rogue("z1")
    assert result is True
    assert runtime.command is True  # the last answer stands while the evaluation fails
    await home.advance(60)
    assert runtime.failed is False


async def test_a_reset_writes_nothing_to_vt(home: Home, hass_storage: dict[str, Any]) -> None:
    runtime = await rogue_house(home, hass_storage)
    calls: list[Event] = []

    @callback
    def record(event: Event) -> None:
        calls.append(event)

    home.hass.bus.async_listen(EVENT_CALL_SERVICE, record)
    states = {s.entity_id: (s.state, dict(s.attributes)) for s in home.hass.states.async_all()}
    commands = list(home.boiler.commands)
    assert runtime.reset_rogue("z1") is True
    await home.hass.async_block_till_done()
    assert calls == []
    assert {
        s.entity_id: (s.state, dict(s.attributes)) for s in home.hass.states.async_all()
    } == states
    assert home.boiler.commands == commands


# --- VT's safety delay is the limit; what a zone's own settings do -----------------------------


@pytest.mark.parametrize(
    ("minutes", "silent_min", "asks"),
    [(180, 170, True), (180, 190, False), (10, 9, True), (10, 12, False), (1440, 600, True)],
    ids=lambda v: str(v),
)
async def test_a_temperature_is_trusted_as_long_as_vt_says_and_no_longer(
    home: Home, minutes: int, silent_min: int, asks: bool
) -> None:
    """VT's safety delay for the zone, uncut, is how long a silent sensor's last value counts: a
    zone short of heat asks while it is fresh and, once the delay has run out, no longer."""
    home.vt()
    home.add_zone("z1")
    home.infos(safety_delay_min=minutes)
    home.link("z1")
    runtime = await home.start()
    await home.advance(300)
    assert runtime.command is True
    home.silent.add("z1")
    await home.advance(silent_min * 60 + (0 if asks else PERSIST_S + 60), step=60)
    assert runtime.command is asks
    assert (view(runtime, "z1").problem is Problem.STALE) is (not asks)


@pytest.mark.parametrize("delay", [ABSENT, None, 0, -5, "60", True, math.nan, math.inf], ids=repr)
async def test_a_zone_without_a_usable_safety_delay_is_trusted_by_the_plugins_own_limit(
    home: Home, delay: Any
) -> None:
    """Negative: whatever VT gives wrongly, the limit is the plugin's own (fresh a little under it,
    stale a little over) and the call follows; nothing is guessed from the wrong value."""
    home.vt()
    home.add_zone("z1")
    infos = {k: v for k, v in home.fakes["z1"].entry_infos.items() if k != "safety_delay_min"}
    if delay is not ABSENT:
        infos["safety_delay_min"] = delay
    home.fakes["z1"].entry_infos = infos
    home.link("z1")
    runtime = await home.start()
    await home.advance(300)
    assert runtime.command is True
    home.silent.add("z1")
    await home.advance(NO_SAFETY_DELAY_S - 600, step=60)
    assert runtime.command is True
    assert view(runtime, "z1").reading.delay_missing is True
    await home.advance(NO_SAFETY_DELAY_S, step=60)
    assert runtime.command is False
    assert view(runtime, "z1").problem is Problem.STALE


async def test_a_zone_vt_gives_no_delay_leaves_the_house_able_to_decide(home: Home) -> None:
    home.vt()
    home.add_zone("z1", on_percent=0.0, current_temperature=21.0)
    home.add_zone("z2")
    home.fakes["z2"].entry_infos = central_infos(delay=0)  # no safety delay at all
    home.link_all()
    runtime = await home.start()
    await home.advance(300)
    assert view(runtime, "z1").reading.delay_missing is False
    assert view(runtime, "z2").reading.delay_missing is True
    assert runtime.command is True  # z2 asks: its limit is the plugin's own
    assert runtime.failed is False


async def test_a_vt_configuration_that_cannot_be_read_gives_no_delay_verdict_and_still_judges(
    home: Home,
) -> None:
    home.vt()
    home.add_zone("z1")
    home.fakes["z1"].entry_infos = RuntimeError("broken")
    home.link("z1")
    runtime = await home.start()
    await home.advance(300)
    assert view(runtime, "z1").reading.delay_missing is None
    assert runtime.command is True
    assert runtime.failed is False


async def test_a_zone_that_may_not_call_alone_does_not_however_cold(home: Home) -> None:
    home.vt()
    home.add_zone("z1", current_temperature=18.0)
    home.link("z1")
    alone = replace(BY_TEMPERATURE, may_call=False)
    runtime = await home.start(Settings(zones={"z1": alone}))
    await home.advance(900)
    assert view(runtime, "z1").settings == alone
    assert snap(runtime).decision.shortage_fill == 0.0
    assert snap(runtime).decision.reason is HouseReason.NOT_ALONE
    assert runtime.command is False
    assert True not in home.boiler.commands


RELAY = "thermostat_over_switch"


def add_relay(
    home: Home, uid: str, *, cycle_min: float = 30, on_percent: float = 0.2, **values: Any
) -> FakeRuntime:
    """A zone on a relay with the cycle and the request given: VT says of both what they are, and
    the test switches it (``is_device_active``)."""
    fake = home.add_zone(
        uid,
        on_percent=on_percent,
        cycle_min=cycle_min,
        data={"thermostat_type": RELAY, "cycle_min": cycle_min},
        **values,
    )
    fake.entry_infos = {**fake.entry_infos, "thermostat_type": RELAY}
    return fake


@pytest.mark.parametrize(
    ("on_s", "burns"), [(300, True), (150, False)], ids=["on-longer", "on-shorter"]
)
async def test_a_relay_zone_starts_the_boiler_only_if_it_stays_on_longer_than_vts_delay(
    home: Home, on_s: int, burns: bool
) -> None:
    """A 30-minute cycle of a relay: its ON phase is the opening. The plugin says "heat" with it;
    VT counts its delay, and a phase shorter than that starts nothing."""
    home.vt()
    home.valve_time(OPENING_S)
    z1 = add_relay(home, "z1", active=False, current_temperature=19.0)
    home.link("z1")
    runtime = await home.start()
    await home.advance(120)
    z1.is_device_active = True
    await home.advance(30)
    assert runtime.command is True
    await home.advance(on_s - 30)
    z1.is_device_active = False
    await home.advance(30)
    assert runtime.command is False
    assert (True in home.boiler.commands) is burns
    assert home.boiler.burning is False
    assert runtime.failed is False


# --- does the boiler run, as far as VT says ---------------------------------------------------
#
# VT passes the state before each question: after a start it says "off" while the boiler burns,
# until it is asked once more.


async def switch(home: Home, uid: str, on: bool) -> None:
    """VT opens or shuts the zone's emitter and tells the plugin at once."""
    home.fakes[uid].is_device_active = on
    await links(home.hass)[uid].refresh_state()
    await home.settle()


async def test_what_is_known_of_the_boiler(home: Home) -> None:
    home.vt()
    home.valve_time(60)
    home.add_zone("z1")
    home.link("z1")
    runtime = await home.start()
    assert snap(runtime).boiler_on is False  # VT has not asked: nothing of a call can have run
    await home.advance(60)
    assert runtime.command is True
    assert snap(runtime).boiler_on is False  # VT counts its delay
    await home.advance(60)
    assert home.boiler.burning is True
    assert snap(runtime).boiler_on is True
    home.boiler.reload_central()
    await home.advance(60)
    assert snap(runtime).boiler_on is True  # VT's last word stands while it reloads
    home.boiler.central_loaded()
    want(home, False)
    await home.advance(60)
    assert home.boiler.burning is False
    assert snap(runtime).boiler_on is False


@pytest.mark.parametrize("how", ["unsupported", "taken"])
async def test_where_vt_will_not_ask_the_boiler_is_unknown_and_the_answer_is_still_shown(
    home: Home, how: str
) -> None:
    api = home.vt()
    if how == "unsupported":
        api.supported = False
    else:
        api.register_central_boiler_decider(OtherDecider())
    home.add_zone("z1")
    home.link("z1")
    runtime = await home.start()
    await home.advance(120)
    assert snap(runtime).boiler_on is None
    assert snap(runtime).decision.reason is HouseReason.ALONE
    assert runtime.command is True


async def test_without_a_clock_nothing_is_known_of_the_boiler(home: Home) -> None:
    def broken() -> float:
        raise RuntimeError("no clock")

    home.vt()
    home.add_zone("z1")
    home.link("z1")
    runtime = ZbdRuntime(home.hass, home.entry, home.chosen(), clock=broken)
    home.runtimes.append(runtime)
    await runtime.async_start()
    runtime.start_decider()
    await home.advance(120)
    assert snap(runtime).boiler_on is None
    assert runtime.command is None
    assert runtime.failed is False


async def test_a_call_begun_before_vt_has_asked_has_not_run(home: Home) -> None:
    """Nothing of it can have reached the boiler, so it is taken back once no start holds."""
    home.vt()
    home.boiler.starting = True
    z1 = home.add_zone("z1")
    home.link("z1")
    runtime = await home.start()
    await home.advance(60)
    assert snap(runtime).decision.state.on is True
    assert runtime.command is False
    z1.current_temperature = 21.0 - HouseParams().limit_k / 2.0  # under its limit again
    await home.advance(30)
    assert snap(runtime).decision.state.on is False
    assert snap(runtime).decision.reason is HouseReason.BELOW_LIMIT
    home.boiler.finish_starting()
    await home.advance(120)
    assert runtime.command is False
    assert True not in home.boiler.commands


def take_the_boiler_out(home: Home, *, dropped: bool = False) -> None:
    """VT's central boiler loses its commands; ``dropped``: VT also drops, without a word, a start
    that waited, as after a thermostat changed while its central configuration was unloaded."""
    if dropped:
        home.boiler.reload_central()
        home.boiler.decide()
        home.boiler.loaded = True
        assert home.boiler.pending_start is False
    home.boiler.has_activate = home.boiler.has_deactivate = False


async def shut_and_opened_without_a_boiler(home: Home, *, dropped: bool) -> ZbdRuntime:
    """VT was last told "heat" and lost its central boiler in the delay; the valve has been shut
    since and is open again."""
    home.vt()
    home.valve_time(OPENING_S)
    home.add_zone("z1")
    home.link("z1")
    runtime = await home.start()
    await home.advance(60)
    assert asks_of(home)[-1].answer is True
    assert home.boiler.pending_start is True
    take_the_boiler_out(home, dropped=dropped)
    await switch(home, "z1", False)
    assert runtime.command is False
    assert runtime.control.state is runtime_module.ControlState.NOT_CONFIGURED
    assert asks_of(home)[-1].answer is True  # still VT's last question
    await home.advance(30)
    await switch(home, "z1", True)
    assert runtime.command is False
    return runtime


async def test_without_a_boiler_a_heat_is_held_until_vt_asks_at_its_delays_end(home: Home) -> None:
    """The start VT still holds asks once more when its delay is over: "no heat" ends it, and only
    then is a new "heat" given."""
    runtime = await shut_and_opened_without_a_boiler(home, dropped=False)
    before = len(asks_of(home))
    await home.advance(OPENING_S - 60 - 1)  # the start was decided 60 s ago
    assert len(asks_of(home)) == before
    assert runtime.command is False
    await home.advance(1 + 30)
    assert asks_of(home)[before].answer is False
    assert runtime.command is True
    assert True not in home.boiler.commands


async def test_without_a_boiler_a_heat_is_held_for_as_long_as_vt_asks_nothing(home: Home) -> None:
    """VT may hold the start for as long as it likes: "heat" comes only after it has a boiler again,
    has asked and got "no heat"."""
    runtime = await shut_and_opened_without_a_boiler(home, dropped=True)
    before = len(asks_of(home))
    for _minute in range(60):
        await home.advance(60)
        assert runtime.command is False
        assert snap(runtime).decision.reason is HouseReason.NOT_OPEN
        assert snap(runtime).boiler_on is None
    assert len(asks_of(home)) == before
    home.boiler.has_activate = home.boiler.has_deactivate = True
    await home.advance(60)
    assert asks_of(home)[before].answer is False
    assert asks_of(home)[-1].answer is True
    assert runtime.command is True
    assert True not in home.boiler.commands


async def test_without_a_boiler_from_the_start_a_heat_is_held_too(home: Home) -> None:
    """VT has asked this plugin nothing, and may hold a start from before it."""
    home.vt()
    home.valve_time(OPENING_S)
    home.boiler.has_activate = home.boiler.has_deactivate = False
    home.add_zone("z1")
    home.link("z1")
    runtime = await home.start()
    await home.advance(3600)
    assert runtime.control.state is runtime_module.ControlState.NOT_CONFIGURED
    assert runtime.control.asked is None
    assert runtime.command is False
    home.boiler.has_activate = home.boiler.has_deactivate = True
    await home.advance(60)
    assert asks_of(home)[0].answer is False
    assert runtime.command is True


async def test_without_a_boiler_a_heat_is_not_held_where_vt_was_last_told_no_heat(
    home: Home,
) -> None:
    runtime = await house(home, False, thresholds=False)
    home.valve_time(OPENING_S)
    home.boiler.has_activate = home.boiler.has_deactivate = False
    await home.advance(30)
    want(home, True)
    await home.advance(30)
    assert runtime.control.state is runtime_module.ControlState.NOT_CONFIGURED
    assert runtime.command is True


@pytest.mark.parametrize("how", ["unsupported", "taken"])
async def test_where_vt_cannot_ask_this_plugin_no_heat_is_held(home: Home, how: str) -> None:
    api = home.vt()
    if how == "unsupported":
        api.supported = False
    else:
        api.register_central_boiler_decider(OtherDecider())
    home.valve_time(OPENING_S)
    home.add_zone("z1")
    home.link("z1")
    runtime = await home.start()
    await home.advance(30)
    assert runtime.command is True


async def test_a_start_vt_could_not_send_is_unknown_not_off(home: Home) -> None:
    """Whether the boiler runs is not known then: the call is not taken back, nor its heat."""
    runtime = await house(home, False, thresholds=False)
    home.boiler.fail_command = "call"
    await flip(home, runtime, True)
    await home.advance(PROOF_S)
    assert home.boiler.is_on is False
    assert snap(runtime).boiler_on is None
    home.fakes["z1"].current_temperature = 21.0 - HouseParams().limit_k / 2.0
    await home.advance(60)
    assert snap(runtime).decision.shortage_fill < 1.0
    assert snap(runtime).decision.state.on is True
    assert runtime.command is True
    want(home, False)
    await home.advance(60)
    assert runtime.command is False
    assert snap(runtime).boiler_on is False  # a stop decided: VT's word counts again


@pytest.mark.parametrize("delay", [0, 60, 120])
async def test_a_start_is_confirmed_at_the_next_evaluation(home: Home, delay: int) -> None:
    """The evaluation after the start asks VT once more. With no delay that is the next tick, and
    what it was judged with is still unknown; VT's answer stands in the one after."""
    runtime = await house(home, False, thresholds=False)
    home.valve_time(delay)
    await home.advance(30)
    base, sent = len(requests(home)), len(home.boiler.commands)
    changed = await flip(home, runtime, True)
    await home.advance(delay + 30)
    assert snap(runtime).boiler_on is (True if delay else None)
    await home.advance(30)
    assert snap(runtime).boiler_on is True
    assert requests(home)[base:] == [changed, changed + max(delay, 30)]  # once more, that is all
    await home.advance(600)
    assert len(requests(home)) == base + 2
    assert home.boiler.commands[sent:] == [True]


@pytest.mark.parametrize("delay", [60, 180])
async def test_a_start_is_confirmed_too_where_vt_did_not_know_the_boilers_state(
    home: Home, delay: int
) -> None:
    """VT's question at the end of its delay still says "unknown": the count is not begun anew."""
    runtime = await house(home, False, thresholds=False)
    home.valve_time(delay)
    await home.advance(30)
    home.boiler.is_on = None
    heard: list[Any] = []
    runtime.async_add_ask_listener(heard.append)
    changed, sent = await flip(home, runtime, True), len(home.boiler.commands)
    await home.advance(delay - 1, step=1)
    assert snap(runtime).boiler_on is not True
    await home.advance(DEBOUNCE_S + 1, step=1)
    assert home.boiler.commands[sent:] == [True]
    assert snap(runtime).boiler_on is True
    asked = [ask.boiler_on for ask in heard if ask.at > changed]
    assert asked == [None, True]
    await home.advance(600)
    assert home.boiler.commands[sent:] == [True]
    assert snap(runtime).boiler_on is True


async def test_a_start_is_known_seconds_after_it_not_at_the_next_tick(home: Home) -> None:
    """A relay on for 189 s of 300 with a delay of 180 s, the loop's tick 15 s after the start: its
    pause begins 9 s after the start and is short enough for the valve to stay open, so the boiler
    burns on. Were it not known by then that the boiler runs, it would burn 9 s in each cycle."""
    home.vt()
    home.valve_time(OPENING_S)
    add_relay(home, "z1", cycle_min=5, on_percent=0.63, active=False)
    home.link("z1")
    runtime = await home.start()
    await home.advance(120)
    await home.advance(15, step=15)
    for _ in range(6):
        await switch(home, "z1", True)
        await home.advance(189, step=3)
        await switch(home, "z1", False)
        assert runtime.command is True
        await home.advance(111, step=3)
    assert home.boiler.trace == [False, True]


@pytest.mark.parametrize(
    ("fails", "known"),
    [("call", True), ("entity", True), ("call", False)],
    ids=["the-command-raises", "its-entity-is-missing", "vts-state-unknown"],
)
async def test_a_start_that_fails_asks_for_one_evaluation_only(
    home: Home, fails: str, known: bool
) -> None:
    runtime = await house(home, False, thresholds=False)
    home.boiler.fail_command = fails
    if not known:
        home.boiler.is_on = None
    base = len(requests(home))
    await flip(home, runtime, True)
    calls = Counter()
    runtime.async_add_listener(calls)
    await home.advance(120, step=5)
    assert calls.calls <= 4 + 1  # the ticks, and one of its own
    assert len(requests(home)) - base <= 1 + 4 + 1  # the change, and one at most for each
    assert runtime.command is True
    assert home.boiler.is_on is not True
    home.boiler.fail_command = None
    await home.advance(ALLOWED_S + 60)
    assert home.boiler.is_on is True
    assert home.boiler.burning is True


# --- the valve and VT's delay -----------------------------------------------------------------
#
# First the water's way, then the boiler. VT counts the valve's time once, by its activation delay;
# the plugin keeps watch over the valve meanwhile.

DELAYS = pytest.mark.parametrize("delay", [60, 180])


async def burn(home: Home) -> None:
    """From the start of the plugin until the boiler burns and the plugin knows it."""
    await home.advance(TICK.total_seconds())
    await home.advance(home.delay_s)
    await home.advance(TICK.total_seconds())
    assert home.boiler.burning is True
    assert snap(home.runtimes[-1]).boiler_on is True


@DELAYS
async def test_the_boiler_starts_one_delay_after_the_valve_opened(home: Home, delay: int) -> None:
    home.vt()
    home.valve_time(delay)
    home.add_zone("z1", active=False)
    home.link("z1")
    runtime = await home.start()
    await home.advance(120)
    await switch(home, "z1", True)
    assert runtime.command is True
    await home.advance(delay - 1)
    assert True not in home.boiler.commands
    await home.advance(1)
    assert home.boiler.burning is True


@DELAYS
async def test_the_valve_shut_in_vts_delay_starts_nothing_and_the_next_heat_counts_anew(
    home: Home, delay: int
) -> None:
    home.vt()
    home.valve_time(delay)
    home.add_zone("z1")
    home.link("z1")
    runtime = await home.start()
    await home.advance(delay)  # the heat came at 30 s: 30 s of VT's delay are left
    assert runtime.command is True
    assert home.boiler.pending_start is True
    base = len(asks_of(home))
    await switch(home, "z1", False)
    assert runtime.command is False
    assert home.boiler.pending_start is False
    await home.advance(3, step=1)
    await switch(home, "z1", True)
    await home.advance(5, step=1)
    assert runtime.command is True
    assert [a.answer for a in asks_of(home)[base:]] == [False, True]
    await home.advance(delay - 5)
    assert True not in home.boiler.commands
    await home.advance(5)
    assert home.boiler.burning is True


@DELAYS
async def test_a_second_valve_opened_later_never_takes_over_the_delay(
    home: Home, delay: int
) -> None:
    home.vt()
    home.valve_time(delay)
    home.add_zone("z1")
    home.add_zone("z2", active=False)
    home.link_all()
    runtime = await home.start()
    await home.advance(delay)
    await switch(home, "z2", True)
    await home.advance(10, step=5)
    assert runtime.command is True
    await switch(home, "z1", False)
    assert runtime.command is False
    assert home.boiler.pending_start is False
    await home.advance(30)
    assert runtime.command is True  # by the second valve now, its delay counted from here
    await home.advance(delay - 1)
    assert True not in home.boiler.commands
    await home.advance(1)
    assert home.boiler.burning is True


@pytest.mark.parametrize("jump", [3600, -110], ids=["forwards", "backwards"])
async def test_a_time_of_day_corrected_in_vts_delay_makes_no_valve_open_for_longer(
    home: Home, jump: int
) -> None:
    """The first valve brings the "heat"; the second has been open for 20 s when the first shuts,
    whatever the time of day says since its correction in between."""

    async def evaluate() -> None:  # Home Assistant's timers stand still after a step backwards
        runtime.async_evaluate()
        await home.settle()

    home.vt()
    home.valve_time(OPENING_S)
    home.add_zone("z1", active=False)
    home.add_zone("z2", active=False)
    home.link_all()
    runtime = await home.start()
    await home.advance(60)
    await switch(home, "z1", True)
    assert home.boiler.pending_start is True
    await home.advance(100, step=10)
    await switch(home, "z2", True)
    opened = home.clock()
    await home.advance(10, step=5)
    home.freezer.tick(timedelta(seconds=jump))
    home.boiler.start_due += timedelta(seconds=jump)  # VT's timer is not on the time of day
    home.refresh_sensors()
    await evaluate()
    assert runtime.command is True
    await home.advance(10, step=5)
    await switch(home, "z1", False)
    assert runtime.command is False
    assert home.boiler.pending_start is False
    while home.clock() < opened + OPENING_S:
        await home.advance(10, step=10)
        await evaluate()
        assert True not in home.boiler.commands
    assert runtime.command is True  # by the second valve, its delay counted from the "no heat" on
    await home.advance(60, step=10)
    assert home.boiler.burning is True


@pytest.mark.parametrize("second", ["in-the-call", "out-of-it", "may-not-call-alone"])
@pytest.mark.parametrize("missing", [1, 0], ids=["a-second-short", "open-long-enough"])
@DELAYS
async def test_a_second_valve_takes_over_the_burn_once_open_for_the_valve_time(
    home: Home, delay: int, missing: int, second: str
) -> None:
    """The first valve shuts in the burn. Out of the call the second room is warm; its valve
    carries the burn on all the same, unless it may not call alone."""
    home.vt()
    home.valve_time(delay)
    home.add_zone("z1")
    warm: dict[str, Any] = {"on_percent": 0.5, "current_temperature": 21.0}
    home.add_zone("z2", active=False, **({} if second == "in-the-call" else warm))
    home.link_all()
    other = replace(BY_TEMPERATURE, may_call=second != "may-not-call-alone")
    runtime = await home.start(Settings(zones={"z2": other}))
    await burn(home)
    await switch(home, "z2", True)
    await home.advance(delay - missing)
    member = snap(runtime).decision.zones["z2"].member
    assert member == ("caller" if second == "in-the-call" else None)
    await switch(home, "z1", False)
    carried = missing == 0 and second != "may-not-call-alone"
    assert runtime.command is carried
    assert home.boiler.trace == ([False, True] if carried else [False, True, False])


@pytest.mark.parametrize("beside", ["nothing", "a-warm-room", "a-silent-room"])
@DELAYS
async def test_a_call_rests_through_a_relays_pause(home: Home, delay: int, beside: str) -> None:
    """A floor on for 6 of 30 minutes, its shortage under its limit once the boiler has run."""
    home.vt()
    home.valve_time(delay)
    z1 = add_relay(home, "z1", active=False)
    if beside != "nothing":
        home.add_zone("z2", on_percent=0.5, current_temperature=21.0)
    if beside == "a-silent-room":
        home.silent.add("z2")
        home.fakes["z2"].entry_infos = {**home.fakes["z2"].entry_infos, "safety_delay_min": 1}
    home.link_all()
    runtime = await home.start()
    await home.advance(120)
    if beside != "nothing":
        assert view(runtime, "z2").result.unsure is (beside == "a-silent-room")
    await switch(home, "z1", True)
    assert runtime.command is True
    await home.advance(360)
    assert home.boiler.trace == [False, True]
    z1.current_temperature = 21.0 - HouseParams().limit_k / 2.0
    await switch(home, "z1", False)
    await home.advance(1440)
    decision = snap(runtime).decision
    assert decision.state.on is True
    assert decision.zones["z1"].holds is True
    if beside == "nothing":
        assert runtime.command is False
        assert decision.reason is HouseReason.RESTING
        assert home.boiler.trace == [False, True, False]
    else:
        assert runtime.command is True
        assert decision.reason is HouseReason.LASTING
        assert home.boiler.trace == [False, True]  # the other room's valve carries the burn
    await switch(home, "z1", True)
    assert runtime.command is True
    assert snap(runtime).decision.reason is HouseReason.LASTING
    assert snap(runtime).decision.shortage_fill < 1.0  # no full measure is asked for again
    await home.advance(delay)
    again = [False, True] if beside == "nothing" else []
    assert home.boiler.trace == [False, True, *again]


@DELAYS
async def test_a_plugin_started_in_mid_burn_gives_no_heat_for_one_delay(
    home: Home, delay: int
) -> None:
    home.vt()
    home.thresholds(True)
    home.add_zone("z1")
    home.link("z1")
    home.boiler.decide()
    assert home.boiler.trace == [True]
    home.valve_time(delay)
    runtime = await home.start()
    assert home.boiler.trace == [True, False]
    await home.advance(30)
    assert runtime.command is True
    await home.advance(delay - 1)
    assert home.boiler.burning is False
    await home.advance(1)
    assert home.boiler.trace == [True, False, True]


@DELAYS
async def test_thresholds_that_count_a_delay_are_cancelled_first(home: Home, delay: int) -> None:
    """VT's own rule had begun its delay before the plugin came, with no valve watched."""
    home.vt()
    home.valve_time(delay)
    home.thresholds(True)
    home.boiler.is_on = False
    home.add_zone("z1")
    home.link("z1")
    home.boiler.decide()
    assert home.boiler.pending_start is True
    await home.advance(delay / 2)
    runtime = await home.start()
    assert runtime.command is False
    assert home.boiler.pending_start is False
    await home.advance(30)
    assert runtime.command is True
    await home.advance(delay - 1)
    assert home.boiler.commands == []
    await home.advance(1)
    assert home.boiler.commands == [True]


@pytest.mark.parametrize("dropped", [False, True], ids=["kept", "a-thermostat-changed"])
@DELAYS
async def test_a_reload_of_vt_in_its_delay(home: Home, delay: int, dropped: bool) -> None:
    """VT keeps the pending start over its reload, unless a thermostat changes meanwhile: then it
    counts its delay from its first question after it."""
    home.vt()
    home.valve_time(delay)
    home.add_zone("z1")
    home.link("z1")
    runtime = await home.start()
    await home.advance(30 + delay / 2)
    assert home.boiler.pending_start is True
    home.boiler.reload_central()
    if dropped:
        home.boiler.decide()
    await home.advance(10, step=10)
    home.boiler.central_loaded()
    await home.hass.async_block_till_done()
    left = delay if dropped else delay / 2 - 10
    await home.advance(left - 1)
    assert True not in home.boiler.commands
    await home.advance(1)
    assert home.boiler.trace == [False, True]
    await home.advance(300)
    assert home.boiler.trace == [False, True]
    assert runtime.command is True
    assert runtime.failed is False


async def test_a_relays_pause_that_ends_in_vts_reload_fails_nothing(home: Home) -> None:
    home.vt()
    home.valve_time(60)
    add_relay(home, "z1", active=False)
    home.link("z1")
    runtime = await home.start()
    await home.advance(30)
    await switch(home, "z1", True)
    await home.advance(360)
    await switch(home, "z1", False)
    assert home.boiler.trace == [False, True, False]
    await home.advance(1430)
    home.boiler.reload_central()
    await home.advance(10, step=10)
    await switch(home, "z1", True)  # the pause ends while VT cannot be asked
    await home.advance(30)
    assert runtime.command is True
    assert runtime.control.configured is False
    home.boiler.central_loaded()
    await home.hass.async_block_till_done()
    await home.advance(59)
    assert home.boiler.trace == [False, True, False]
    await home.advance(1)
    assert home.boiler.trace == [False, True, False, True]
    assert runtime.failed is False


# --- what cannot be judged, and what the core is told -----------------------------------------


@pytest.mark.parametrize("cause", list(Cause), ids=lambda c: c.value)
async def test_what_cannot_be_judged_in_vts_delay_is_no_heat(home: Home, cause: Cause) -> None:
    """Nobody watches the valve then: the last "heat" stands only while the boiler runs."""
    runtime = await house(home, False, thresholds=False)
    home.valve_time(300)
    await home.advance(30)
    await flip(home, runtime, True)
    assert home.boiler.pending_start is True
    break_it(home, runtime, cause)
    await home.advance(TICK.total_seconds())
    assert runtime.command is False
    assert asks_of(home)[-1].answer is False
    assert home.boiler.pending_start is False
    await home.advance(300)
    assert True not in home.boiler.commands


async def test_the_core_is_told_what_vt_is_told(home: Home) -> None:
    runtime = await house(home, True, thresholds=False)
    assert runtime._house.heating is True
    undo = break_it(home, runtime, Cause.FAILS)
    await home.advance(60)
    assert runtime.command is True
    assert runtime._house.heating is True  # the last answer stands: the boiler runs
    await home.advance(ANSWER_MAX_AGE_S)
    assert runtime.command is None
    assert runtime._house.heating is False
    undo()
    await home.advance(30)
    assert snap(runtime).decision.outcome is Outcome.HEAT
    assert runtime.command is None  # judged again, but not trusted yet
    assert runtime._house.heating is False
    await home.advance(RECOVER_S)
    assert runtime.command is True
    assert runtime._house.heating is True


WAYS = pytest.mark.parametrize("way", list(Way), ids=lambda w: w.value)


@WAYS
async def test_all_thermometers_silent_end_the_call_at_once(home: Home, way: Way) -> None:
    home.way = way
    home.power_threshold("350")
    runtime = await house(home, True, settled=90)
    home.infos(safety_delay_min=5)
    home.silent.add("z1")
    await home.advance(270)
    assert runtime.command is True
    await home.advance(60)
    assert snap(runtime).decision.reason is HouseReason.ALL_SILENT
    assert runtime.command is False  # an answer: the thresholds do not take over
    assert home.boiler.burning is False


@WAYS
async def test_zones_that_never_had_a_temperature_give_no_heat(home: Home, way: Way) -> None:
    home.way = way
    home.vt()
    home.thresholds(True)
    home.add_zone("z1", ready=False)
    home.link("z1")
    runtime = await home.start()
    for _ in range(10):
        await home.advance(30)
        assert runtime.command is False
    assert snap(runtime).decision.reason is HouseReason.ALL_SILENT
    assert True not in home.boiler.commands


# --- the zones: weight, valve time, way, settings ---------------------------------------------


@pytest.mark.parametrize(
    ("uid", "short_k", "heats"),
    [
        ("small", 0.15, False),
        ("small", 0.2, True),
        ("middle", 0.1, True),
        ("big", 0.05, True),
        ("plain", 0.05, False),
        ("plain", 0.1, True),
        ("form", 0.05, False),
        ("older", 0.1, True),
    ],
)
async def test_a_zones_weight_follows_its_power(
    home: Home, uid: str, short_k: float, heats: bool
) -> None:
    """500, 1000 and 2000 W: half, once and twice the middle power. No power, or the 1 that VT
    fills in by itself, weighs as the middle one and is no part of the middle."""
    home.vt()
    powers = {
        "small": {"device_power": 500, "power_unit": "W"},
        "middle": {"device_power": 1000, "power_unit": "W"},
        "big": {"device_power": 2000, "power_unit": "W"},
        "plain": {},
        "form": {"device_power": 1, "power_unit": "W"},
        "older": {"device_power": 1, "power_unit": "kW"},
    }
    for zone, power in powers.items():
        home.add_zone(zone, data=power, **NO_ASK)
    asking = home.fakes[uid]
    asking.on_percent, asking.is_device_active = 0.5, True
    asking.current_temperature = 21.0 - short_k
    home.link_all()
    runtime = await home.start(Settings(house=HouseParams(limit_k=0.1)))
    await home.advance(60)
    weights = {"small": 0.5, "middle": 1.0, "big": 2.0, "plain": 1.0, "form": 1.0, "older": 1.0}
    assert {z.unique_id: z.weight for z in snap(runtime).zones} == weights
    watts = {"small": 500.0, "middle": 1000.0, "big": 2000.0}
    assert {z.unique_id: z.power_w for z in snap(runtime).zones if z.power_w is not None} == watts
    limits = {zone: share.own_limit for zone, share in snap(runtime).decision.zones.items()}
    assert limits == pytest.approx({zone: 0.1 / weight for zone, weight in weights.items()})
    assert runtime.command is heats


async def test_the_middle_power_is_that_of_every_zone_vt_counts(home: Home) -> None:
    """A zone off counts for it, one VT does not count does not; a weight stands while VT's
    thermostat cannot be read, or its entry is not loaded."""
    home.vt()
    kilowatt = {"device_power": 1000, "power_unit": "W"}
    double = {"device_power": 2000, "power_unit": "W"}
    home.add_zone("z1", data=kilowatt)
    home.add_zone("z2", data=double, vtherm_hvac_mode="off", requested_hvac_mode="off")
    home.add_zone("z3", data=double, **NO_ASK)
    home.add_zone("z4", data={"device_power": 100, "power_unit": "W"}, counted=False)
    home.link_all()
    runtime = await home.start()
    await home.advance(60)
    assert view(runtime, "z1").weight == 0.5
    links(home.hass)["z1"].stop_listening()
    entry = home.hass.config_entries.async_get_entry("z3")
    assert isinstance(entry, MockConfigEntry)
    entry.mock_state(home.hass, ConfigEntryState.NOT_LOADED)
    await home.advance(300)
    assert view(runtime, "z1").problem is Problem.UNLINKED
    assert (view(runtime, "z1").weight, view(runtime, "z1").power_w) == (0.5, 1000.0)
    assert view(runtime, "z3").weight == 1.0


@pytest.mark.parametrize(
    ("infos", "valve_s"),
    [
        (central_infos(delay=0), 0),
        (central_infos(delay=600), 600),
        (central_infos(), 0),
        (RuntimeError("unreadable"), 180),
    ],
    ids=["none", "the-longest", "not-set", "never-read"],
)
async def test_vts_delay_is_the_valves_time(home: Home, infos: Any, valve_s: int) -> None:
    home.vt()
    home.add_zone("z1")
    home.fakes["z1"].entry_infos = infos
    home.link("z1")
    runtime = await home.start()
    if valve_s:
        await home.advance(valve_s - 30)
        assert view(runtime, "z1").result.opening is True
        assert view(runtime, "z1").result.open is False
        await home.advance(30)
    assert view(runtime, "z1").result.open is True


async def test_the_valves_time_follows_vt_and_the_last_one_read_stands(home: Home) -> None:
    home.vt()
    home.valve_time(60)
    z1 = home.add_zone("z1")
    home.link("z1")
    runtime = await home.start()
    since = view(runtime, "z1").result.open_since
    await home.advance(120)
    assert view(runtime, "z1").result.open is True
    home.infos(**{DELAY_KEY: 300})  # changed in VT while the valve is open: its run goes on
    await home.advance(30)
    assert view(runtime, "z1").result.open is False
    assert view(runtime, "z1").result.open_since == since
    await home.advance(150)
    assert view(runtime, "z1").result.open is True
    z1.entry_infos = RuntimeError("unreadable")  # nothing of VT's boiler can be read any more
    z1.is_device_active = False
    await home.advance(30)
    z1.is_device_active = True
    await home.advance(30 + 270)
    assert view(runtime, "z1").result.open is False
    await home.advance(30)
    assert view(runtime, "z1").result.open is True


@pytest.mark.parametrize(("share", "heats"), [(0.15, True), (0.14, False)], ids=["15", "14"])
async def test_a_zone_by_temperature_and_one_by_power_are_not_added(
    home: Home, share: float, heats: bool
) -> None:
    """Half of the limit by temperature beside 150 or 140 W of VT's 150 W power threshold."""
    home.vt()
    home.power_threshold("150")
    home.add_zone("z1", on_percent=0.5, current_temperature=20.9)
    home.add_zone("z2", on_percent=share, current_temperature=21.5, data=KILOWATT)
    home.link_all()
    limits = HouseParams(limit_k=0.2)
    runtime = await home.start(Settings(house=limits, zones={"z2": BY_PERCENT}))
    await home.advance(60)
    decision = snap(runtime).decision
    assert decision.zones["z1"].part == pytest.approx(0.5)
    assert decision.zones["z2"].part == pytest.approx(share / 0.15)
    assert decision.shortage_fill == pytest.approx(0.5)
    assert decision.asked_w == pytest.approx(1000.0 * share)
    assert decision.reason is (HouseReason.ALONE if heats else HouseReason.BELOW_LIMIT)
    assert runtime.command is heats


HEAD: dict[str, Any] = {
    "data": {"thermostat_type": "thermostat_over_climate"},
    "has_prop": False,
    "hvac_action": "heating",
}
"""A head with its own regulator: VT gives no percentage for it."""


async def test_a_zone_by_per_cent_without_a_percentage_has_no_say(home: Home) -> None:
    home.way = Way.PERCENT
    home.vt()
    home.add_zone("z1", **HEAD)
    home.link("z1")
    runtime = await home.start()
    await home.advance(300)
    share = snap(runtime).decision.zones["z1"]
    assert view(runtime, "z1").has_percent is False
    assert (share.role, share.value, share.part) == (Role.NO_PERCENT, None, 0.0)
    assert snap(runtime).decision.reason is HouseReason.NO_ZONE_DATA
    assert runtime.command is False


async def test_a_head_without_a_percentage_calls_by_temperature_while_it_heats(
    home: Home,
) -> None:
    home.vt()
    z1 = home.add_zone("z1", **HEAD)
    home.link("z1")
    runtime = await home.start()
    await home.advance(60)
    assert runtime.command is True
    assert view(runtime, "z1").result.blocked is None
    z1.hvac_action, z1.is_device_active = "idle", False
    await home.advance(30)
    assert runtime.command is False
    assert view(runtime, "z1").result.shortage_k == pytest.approx(1.5)
    await home.advance(PERSIST_S)
    assert snap(runtime).decision.state.on is False  # its regulator has shut it: it is done
    z1.hvac_action, z1.is_device_active = "heating", True
    await home.advance(30)
    assert runtime.command is True


async def test_a_zones_settings_apply_at_once_in_a_running_call(home: Home) -> None:
    runtime = await house(home, True, thresholds=False)
    home.power_threshold("350")
    entry = home.hass.config_entries.async_get_entry("z1")
    assert entry is not None
    home.hass.config_entries.async_update_entry(entry, data={**entry.data, **KILOWATT})
    before = snap(runtime).decision
    since = view(runtime, "z1").result.open_since
    registrations = home.api.calls.count("register") if home.api else 0

    def share_with(settings: ZoneSettings) -> Any:
        runtime.apply_settings(Settings(zones={"z1": settings}))
        assert view(runtime, "z1").settings == settings
        assert view(runtime, "z1").result.open_since == since
        return snap(runtime).decision.zones["z1"]

    by_value = share_with(replace(BY_TEMPERATURE, own=0.5))
    assert (by_value.own_limit, by_value.part) == pytest.approx((0.5, 3.0))
    by_percent = share_with(BY_PERCENT)
    assert (by_percent.value, by_percent.member, by_percent.holds) == (1.0, "caller", True)
    not_alone = share_with(replace(BY_PERCENT, may_call=False))
    assert (not_alone.member, not_alone.holds) == ("joined", True)  # while it is still cold
    assert runtime.command is True
    assert snap(runtime).decision.state.heat_since == before.state.heat_since  # one "heat"
    await home.hass.async_block_till_done()
    assert home.boiler.trace == [False, True]
    share_with(replace(BY_PERCENT, may_call=False, keep=Keep.NEVER))
    assert snap(runtime).decision.state.on is False
    assert runtime.command is False
    await home.hass.async_block_till_done()
    assert home.boiler.trace == [False, True, False]
    assert home.api is not None
    assert home.api.calls.count("register") == registrations


@pytest.mark.parametrize(
    ("way", "values", "heats"),
    [
        (Way.PERCENT, {"current_temperature": 10.0, "on_percent": 0.05}, False),
        (Way.PERCENT, {"target_temperature": math.nan, "on_percent": 1.0}, True),
        (Way.TEMPERATURE, {"current_temperature": 21.5, "on_percent": 1.0}, False),
        (Way.TEMPERATURE, {"current_temperature": 20.5, "on_percent": 0.01}, True),
    ],
    ids=["b-cold", "b-no-setpoint", "a-full-request-when-warm", "a-least-request-when-cold"],
)
async def test_a_way_ignores_the_others_figures(
    home: Home, way: Way, values: dict[str, Any], heats: bool
) -> None:
    home.way = way
    home.vt()
    home.power_threshold("350")
    home.add_zone("z1", data=KILOWATT, **values)
    home.link("z1")
    runtime = await home.start()
    await home.advance(300)
    assert runtime.command is heats
    assert home.boiler.burning is heats
    assert runtime.failed is False


# --- by per cent: the zones' watts against VT's power threshold ---------------------------------

POWER = THRESHOLD_ENTITIES["power"]


async def asking_watts(
    home: Home,
    *requests: float,
    threshold: str | None = "350",
    unit: object = "W",
    power: dict[str, Any] = KILOWATT,
    **settings: Any,
) -> ZbdRuntime:
    """Warm zones by per cent with these requests, their valves open; five minutes later."""
    home.way = Way.PERCENT
    home.vt()
    if threshold is not None:
        home.power_threshold(threshold, unit)
    for number, request in enumerate(requests, 1):
        home.add_zone(f"z{number}", on_percent=request, current_temperature=21.5, data=power)
    home.link_all()
    zones = {uid: replace(BY_PERCENT, **settings) for uid in home.fakes}
    runtime = await home.start(Settings(zones=zones))
    await home.advance(300)
    return runtime


@pytest.mark.parametrize(
    ("threshold", "unit", "requests", "heats"),
    [
        ("350", "W", (0.35,), True),
        ("350", "W", (0.34,), False),
        ("350", "W", (0.2, 0.2), True),
        ("350", "W", (0.2,), False),
        ("0.35", "kW", (0.35,), True),
        ("0.35", "kW", (0.34,), False),
        ("3500", "W", (1.0, 1.0), False),
    ],
)
async def test_zones_by_per_cent_call_once_their_watts_reach_vts_threshold(
    home: Home, threshold: str, unit: str, requests: tuple[float, ...], heats: bool
) -> None:
    runtime = await asking_watts(home, *requests, threshold=threshold, unit=unit)
    assert snap(runtime).threshold_w == pytest.approx(350.0 if threshold != "3500" else 3500.0)
    assert snap(runtime).decision.asked_w == pytest.approx(1000.0 * sum(requests))
    assert snap(runtime).decision.shortage_fill is None
    assert runtime.command is heats
    assert home.boiler.burning is heats


async def test_a_shut_zones_watts_are_not_counted(home: Home) -> None:
    """Where VT's own sum counts them."""
    runtime = await asking_watts(home, 0.2, 0.2)
    assert runtime.command is True
    home.fakes["z1"].on_percent = home.fakes["z2"].on_percent = 0.0
    await home.advance(300)
    assert runtime.command is False
    home.fakes["z1"].on_percent = home.fakes["z2"].on_percent = 0.2
    home.fakes["z2"].is_device_active = False
    await home.advance(300)
    assert snap(runtime).decision.asked_w == pytest.approx(200.0)
    assert runtime.command is False


NO_THRESHOLD: list[tuple[str | None, object]] = [
    ("0", "W"),
    ("0.0", "kW"),
    ("-350", "W"),
    (None, "W"),
    ("unavailable", "W"),
    ("unknown", "W"),
    ("abc", "W"),
    ("nan", "W"),
    ("350", ABSENT),
    ("350", "BTU/h"),
]
"""VT's power threshold off, not there, or nothing that can be read as watts."""


@pytest.mark.parametrize(("threshold", "unit"), NO_THRESHOLD, ids=repr)
async def test_without_vts_threshold_zones_by_per_cent_start_nothing(
    home: Home, threshold: str | None, unit: object
) -> None:
    """Negative: they ask for all of their heat, and the plugin goes on working: its answer is "no
    heat", and it says what is missing. One with watts of its own calls all the same."""
    runtime = await asking_watts(home, 1.0, 1.0, threshold=threshold, unit=unit)
    assert runtime.command is False
    assert True not in home.boiler.commands
    assert runtime.failed is False
    decision = snap(runtime).decision
    assert {share.role for share in decision.zones.values()} == {Role.NO_POWER}
    assert decision.reason is HouseReason.BELOW_LIMIT
    assert decision.asked_w == pytest.approx(2000.0)
    runtime.apply_settings(Settings(zones={"z1": replace(BY_PERCENT, own=300.0), "z2": BY_PERCENT}))
    await home.advance(60)
    assert runtime.command is True
    assert {share.member for share in snap(runtime).decision.zones.values()} == {"caller", "joined"}


@pytest.mark.parametrize(
    "power",
    [
        {},
        {"device_power": 1, "power_unit": "W"},
        {"device_power": 1, "power_unit": "kW"},
        {"device_power": 15, "power_unit": "W"},
        {"device_power": 20000, "power_unit": "kW"},
        {"device_power": "1000", "power_unit": "W"},
    ],
    ids=["none", "the-forms", "the-older-forms", "too-small", "too-large", "text"],
)
async def test_without_a_power_a_zone_by_per_cent_starts_nothing(
    home: Home, power: dict[str, Any]
) -> None:
    runtime = await asking_watts(home, 1.0, power=power)
    assert runtime.command is False
    assert True not in home.boiler.commands
    assert runtime.failed is False
    share = snap(runtime).decision.zones["z1"]
    assert (share.role, share.part, share.own_limit) == (Role.NO_POWER, 0.0, None)


@pytest.mark.parametrize("own", [200.0, 300.0])
async def test_watts_of_its_own_go_before_vts_threshold(home: Home, own: float) -> None:
    runtime = await asking_watts(home, (own - 10.0) / 1000.0, own=own)
    assert runtime.command is False
    home.fakes["z1"].on_percent = own / 1000.0
    await home.advance(30)
    assert runtime.command is True


@pytest.mark.parametrize("lost", ["unavailable", "another unit", "no unit", "no state"])
async def test_the_last_power_threshold_read_stands(home: Home, lost: str) -> None:
    """It cannot be read any more, for an hour: a start still goes by the last one."""
    runtime = await asking_watts(home, 0.2)
    assert runtime.command is False
    if lost == "no state":
        home.hass.states.async_remove(POWER)
    elif lost == "unavailable":
        home.power_threshold("unavailable")
    else:
        home.power_threshold("200", "BTU/h" if lost == "another unit" else ABSENT)
    await home.advance(3600)
    assert snap(runtime).central.power_threshold_w is None
    assert snap(runtime).threshold_w == 350.0
    assert runtime.command is False
    home.fakes["z1"].on_percent = 0.35
    await home.advance(30)
    assert runtime.command is True


@pytest.mark.parametrize("between", [None, "unavailable"], ids=["at-once", "after-a-gap"])
async def test_a_threshold_shown_a_thousand_times_lower_by_its_unit_alone_starts_nothing(
    home: Home, between: str | None
) -> None:
    """VT gives its number the unit W while the home's power sensor is missing, and does not
    convert it: 1.5 kW is shown as 1.5 W, which any request would reach. The zone's 1000 W do not
    reach 1.5 kW either: the last one stands all the same."""
    runtime = await asking_watts(home, 0.2, threshold="1.5", unit="kW")
    assert (snap(runtime).threshold_w, runtime.command) == (1500.0, False)
    if between is not None:
        home.power_threshold(between)
        await home.advance(300)
    home.power_threshold("1.5", "W")
    await home.advance(3600)
    assert snap(runtime).central.power_threshold_w == 1.5  # what VT shows
    assert snap(runtime).threshold_w == 1500.0
    assert snap(runtime).decision.zones["z1"].part == pytest.approx(200.0 / 1500.0)
    assert runtime.command is False
    assert True not in home.boiler.commands
    home.power_threshold("1.5", "kW")  # the sensor is back
    await home.advance(300)
    assert (snap(runtime).threshold_w, runtime.command) == (1500.0, False)
    home.power_threshold("200", "W")  # another number: a threshold somebody has set
    await home.advance(30)
    assert (snap(runtime).threshold_w, runtime.command) == (200.0, True)


async def test_a_threshold_shown_a_thousand_times_higher_by_its_unit_alone_holds_no_call_back(
    home: Home,
) -> None:
    """The other way round: 500 W is shown as 500 kW once the sensor, in kW, is there."""
    runtime = await asking_watts(home, 0.2, threshold="500", unit="W")
    home.power_threshold("500", "kW")
    await home.advance(300)
    assert snap(runtime).central.power_threshold_w == 500_000.0
    assert (snap(runtime).threshold_w, runtime.command) == (500.0, False)
    home.fakes["z1"].on_percent = 0.5
    await home.advance(30)
    assert runtime.command is True
    assert home.boiler.burning is True
    home.fakes["z1"].on_percent = 0.0
    await home.advance(300)
    assert runtime.command is False
    home.power_threshold("0.6", "kW")
    home.fakes["z1"].on_percent = 0.5
    await home.advance(300)
    assert (snap(runtime).threshold_w, runtime.command) == (600.0, False)


async def started_with_the_other_unit(
    home: Home, number: str, unit: str, then: str, *zones: dict[str, Any]
) -> ZbdRuntime:
    """The plugin starts while VT shows its threshold in one unit, with quiet zones by per cent
    (what ``add_zone`` takes of each); then VT shows the same number in the other."""
    home.way = Way.PERCENT
    home.vt()
    home.power_threshold(number, unit)
    for count, given in enumerate(zones, 1):
        home.add_zone(f"z{count}", on_percent=0.0, current_temperature=21.5, **given)
    home.link_all()
    runtime = await home.start()
    await home.advance(300)
    first = snap(runtime).central.power_threshold_w
    assert first is not None
    assert snap(runtime).threshold_w == first  # nothing else is known
    home.power_threshold(number, then)
    await home.advance(300)
    return runtime


def watts_of(power: object, unit: str = "W") -> dict[str, Any]:
    return {"device_power": power, "power_unit": unit}


@pytest.mark.parametrize("power", [2000, 1400, None], ids=["enough", "too-little", "no-power"])
async def test_a_start_at_a_thousandth_of_the_threshold_heals_whatever_the_zones_have(
    home: Home, power: int | None
) -> None:
    """1.5 kW was first told as 1.5 W, which no home means: an eighth of a zone's power reaches it
    many times over."""
    data = {} if power is None else watts_of(power)
    runtime = await started_with_the_other_unit(home, "1.5", "W", "kW", {"data": data})
    assert snap(runtime).threshold_w == 1500.0
    home.fakes["z1"].on_percent = 0.125
    await home.advance(3600)
    assert runtime.command is False
    assert True not in home.boiler.commands
    home.power_threshold("1.5", "W")  # the sensor is missing again
    await home.advance(300)
    assert (snap(runtime).threshold_w, runtime.command) == (1500.0, False)
    assert runtime.failed is False


@pytest.mark.parametrize(
    ("second", "healed"),
    [
        ({"data": watts_of(1000)}, True),
        ({"data": watts_of(300)}, True),  # the two reach it exactly
        ({"data": watts_of(0.3, "kW")}, True),
        ({"data": watts_of(299)}, False),
        ({"data": watts_of(9000), "counted": False}, False),
        ({"data": {}}, False),
        ({"data": watts_of(1, "kW")}, False),  # VT's own default, no power given
        ({"data": watts_of(20_000, "kW")}, False),  # over what any zone can have
        ({"data": watts_of("9000")}, False),
        ({"data": watts_of(math.nan)}, False),
        ({"data": watts_of(-9000)}, False),
    ],
    ids=[
        "enough",
        "exactly",
        "exactly-in-kilowatts",
        "too-little",
        "not-counted",
        "no-power",
        "vts-default",
        "too-large",
        "text",
        "nan",
        "below-0",
    ],
)
async def test_a_start_at_a_thousand_times_the_threshold_heals_by_the_power_of_the_zones(
    home: Home, second: dict[str, Any], healed: bool
) -> None:
    """500 W was first told as 500 kW, under which the house stays cold. z1 has 200 W. Only what VT
    counts, with a power that is used, is added to it: without 500 W together the last stands."""
    runtime = await started_with_the_other_unit(
        home, "500", "kW", "W", {"data": watts_of(200)}, second
    )
    assert snap(runtime).threshold_w == (500.0 if healed else 500_000.0)
    for fake in home.fakes.values():
        fake.on_percent = 1.0
    await home.advance(300)
    assert runtime.command is healed
    assert home.boiler.burning is healed
    assert runtime.failed is False


async def test_a_power_too_small_to_be_used_does_not_help_the_zones_reach_the_threshold(
    home: Home,
) -> None:
    given = ({"data": watts_of(490)}, {"data": watts_of(15)})
    runtime = await started_with_the_other_unit(home, "500", "kW", "W", *given)
    assert snap(runtime).threshold_w == 500_000.0


async def test_a_power_entered_later_heals_the_threshold_without_a_new_start(home: Home) -> None:
    given = {"data": watts_of(400)}
    runtime = await started_with_the_other_unit(home, "500", "kW", "W", given)
    assert snap(runtime).threshold_w == 500_000.0
    entry = home.hass.config_entries.async_get_entry("z1")
    assert entry is not None
    home.hass.config_entries.async_update_entry(entry, data={**entry.data, "device_power": 2000})
    await home.advance(60)
    assert snap(runtime).threshold_w == 500.0
    home.power_threshold("500", "kW")
    home.fakes["z1"].on_percent = 0.3
    await home.advance(300)
    assert (snap(runtime).threshold_w, runtime.command) == (500.0, True)


@pytest.mark.parametrize(
    ("threshold", "helpers", "heats"),
    [("1001", 1, False), ("1000", 1, True), ("2001", 2, True)],
    ids=["over-its-power", "its-power", "two-helpers"],
)
async def test_helpers_by_temperature_add_nothing_to_the_sum_by_power(
    home: Home, threshold: str, helpers: int, heats: bool
) -> None:
    """z1 asks for all its 1000 W; the cold helpers may not call alone. One of them starts nothing,
    two of them make their own start by temperature."""
    home.vt()
    home.power_threshold(threshold)
    home.add_zone("z1", on_percent=1.0, current_temperature=21.5, data=KILOWATT)
    zones = {"z1": BY_PERCENT}
    for count in range(2, 2 + helpers):
        home.add_zone(f"z{count}", on_percent=1.0, current_temperature=17.0, data=KILOWATT)
        zones[f"z{count}"] = replace(BY_TEMPERATURE, may_call=False)
    home.link_all()
    runtime = await home.start(Settings(zones=zones))
    await home.advance(600)
    assert runtime.command is heats
    assert snap(runtime).decision.asked_w == pytest.approx(1000.0)


async def test_the_form_judges_a_threshold_by_the_power_of_the_zones_last_read(
    home: Home,
) -> None:
    """Between two evaluations the settings page reads VT's number itself."""
    runtime = await asking_watts(home, 0.0, threshold="500", unit="kW")
    home.power_threshold("500", "W")
    held = runtime.threshold_of(read_central(home.hass))
    assert held is not None
    assert held.watts == 500.0


async def test_a_new_start_takes_the_power_threshold_as_it_is_shown(home: Home) -> None:
    """What was held is not kept over a start."""
    first = await asking_watts(home, 0.2, threshold="500", unit="W")
    home.power_threshold("500", "kW")
    await home.advance(300)
    assert snap(first).threshold_w == 500.0
    await first.async_stop()
    second = await home.start(Settings(zones={"z1": BY_PERCENT}))
    await home.advance(300)
    assert snap(second).threshold_w == 500_000.0
    home.fakes["z1"].on_percent = 1.0
    await home.advance(300)
    assert second.command is False


async def test_a_power_threshold_switched_off_is_no_lost_one(home: Home) -> None:
    """0 is read, and is off at once; set again, the zone calls by it."""
    runtime = await asking_watts(home, 0.2)
    home.power_threshold("0")
    await home.advance(30)
    home.fakes["z1"].on_percent = 1.0
    await home.advance(300)
    assert not snap(runtime).threshold_w
    assert snap(runtime).decision.zones["z1"].role is Role.NO_POWER
    assert runtime.command is False
    home.power_threshold("unavailable")  # the last one read was "off"
    await home.advance(300)
    assert runtime.command is False
    home.power_threshold("350")
    await home.advance(30)
    assert runtime.command is True


async def held_by_the_hysteresis(home: Home) -> ZbdRuntime:
    """Two zones called with 400 W together; now they ask for 320 W: under VT's 350 W, and not under
    the 300 W where the call ends."""
    runtime = await asking_watts(home, 0.2, 0.2)
    assert home.boiler.burning is True
    home.fakes["z1"].on_percent = home.fakes["z2"].on_percent = 0.16
    await home.advance(120)
    decision = snap(runtime).decision
    assert (decision.reason, decision.asked_w) == (HouseReason.LASTING, pytest.approx(320.0))
    assert decision.end_w == pytest.approx(300.0)
    assert (runtime.command, home.boiler.burning) == (True, True)
    return runtime


@pytest.mark.parametrize(
    ("state", "unit"),
    [("unavailable", "W"), (None, "W"), ("350", "BTU/h"), ("350", "kW")],
    ids=["unavailable", "no-state", "another-unit", "a-thousand-times-higher"],
)
async def test_a_call_goes_on_to_the_end_by_the_last_power_threshold_read(
    home: Home, state: str | None, unit: str
) -> None:
    """VT's number is lost for half an hour: the call neither ends nor goes on for ever."""
    runtime = await held_by_the_hysteresis(home)
    commands = list(home.boiler.commands)
    if state is None:
        home.hass.states.async_remove(POWER)
    else:
        home.power_threshold(state, unit)
    await home.advance(1800)
    assert snap(runtime).central.power_threshold_w != 350.0
    assert snap(runtime).threshold_w == 350.0
    assert snap(runtime).decision.end_w == pytest.approx(300.0)
    assert (runtime.command, home.boiler.commands) == (True, commands)
    home.fakes["z1"].on_percent = 0.139  # 299 W together
    await home.advance(30)
    assert (runtime.command, home.boiler.burning) == (False, False)


@pytest.mark.parametrize(
    ("then", "goes_on"),
    [("370", True), ("371", False), ("3500", False), ("0", False), ("200", True), ("5", True)],
)
async def test_a_power_threshold_changed_in_a_call_moves_its_end_at_once(
    home: Home, then: str, goes_on: bool
) -> None:
    """320 W hold it up to a threshold of 370 W. Raised further, or off, it ends the call at the
    next evaluation."""
    runtime = await held_by_the_hysteresis(home)
    commands = list(home.boiler.commands)
    home.power_threshold(then)
    await home.advance(30)
    end_w = max(float(then) - 50.0, 0.0)
    assert snap(runtime).decision.end_w == (pytest.approx(end_w) if goes_on else None)
    assert (runtime.command, home.boiler.burning) == (goes_on, goes_on)
    assert home.boiler.commands == (commands if goes_on else [*commands, False])


@pytest.mark.parametrize(
    ("hysteresis_w", "goes_on"), [(30.0, True), (29.0, False), (0.0, False), (5000.0, True)]
)
async def test_a_hysteresis_changed_in_a_call_moves_its_end_and_keeps_the_call(
    home: Home, hysteresis_w: float, goes_on: bool
) -> None:
    """Judged at once by the new one, with no new start: what the sum has reached stays."""
    runtime = await held_by_the_hysteresis(home)
    commands, before = list(home.boiler.commands), snap(runtime).decision.state
    changed = replace(HouseParams(), hysteresis_w=hysteresis_w)
    runtime.apply_settings(replace(runtime.settings, house=changed))
    for _ in range(2):
        state = snap(runtime).decision.state
        assert (runtime.command, state.on, state.sum_on) == (goes_on,) * 3
        assert state.heat_since == (before.heat_since if goes_on else None)
        await home.advance(60)
    assert home.boiler.commands == (commands if goes_on else [*commands, False])


async def test_an_evaluation_that_fails_leaves_a_call_held_under_the_threshold(home: Home) -> None:
    """320 W would start nothing: after the failure the call still goes on to its end at 300 W."""
    runtime = await held_by_the_hysteresis(home)
    commands = list(home.boiler.commands)
    with fail_evaluations():
        await home.advance(60)
        assert (runtime.failed, runtime.command) == (True, True)
    await home.advance(30)
    decision = snap(runtime).decision
    assert (runtime.failed, runtime.command) == (False, True)
    assert (decision.reason, decision.end_w) == (HouseReason.LASTING, pytest.approx(300.0))
    assert home.boiler.commands == commands
    home.fakes["z1"].on_percent = 0.139
    await home.advance(30)
    assert runtime.command is False


# --- what the heat sensor reads of the runtime (plan K §5) -------------------------------------


async def test_the_runtimes_clock_and_vts_delay_are_public(home: Home) -> None:
    runtime = home.make()
    assert runtime.now() == home.clock.now
    assert runtime.vt_delay_s is None  # nothing read yet
    home.clock.advance(12.5)
    assert runtime.now() == home.clock.now
    await runtime.async_stop()


async def test_a_clock_that_fails_gives_no_time_and_no_crash(home: Home) -> None:
    def broken() -> float:
        raise RuntimeError("no clock")

    runtime = ZbdRuntime(home.hass, home.entry, None, clock=broken)
    assert runtime.now() is None
    await runtime.async_stop()


@pytest.mark.parametrize(
    ("delay", "known"), [(0, 0.0), (60, 60.0), (ABSENT, 0.0), ("x", 0.0)], ids=str
)
async def test_vts_delay_is_what_the_last_evaluation_read(
    home: Home, delay: Any, known: float | None
) -> None:
    home.vt()
    home.add_zone("z1")
    home.infos(**{DELAY_KEY: delay})
    if delay is ABSENT:
        for fake in home.fakes.values():
            fake.entry_infos = central_infos(delay=ABSENT, safety_delay_min=SAFETY_DELAY_MIN)
    home.link("z1")
    runtime = await home.start()
    await home.advance(60)
    assert runtime.vt_delay_s == known


async def test_a_listener_of_questions_gets_each_one_in_order_and_never_inline(
    home: Home,
) -> None:
    home.vt()
    home.add_zone("z1")
    home.link("z1")
    runtime = home.make()
    await runtime.async_start()
    first: list[Any] = []
    second: list[Any] = []
    inside: list[bool] = []

    def hear(into: list[Any]) -> Callable[[Any], None]:
        def listener(ask: Any) -> None:
            inside.append(bool(getattr(home.boiler, "_in_answer", False)))
            into.append(ask)

        return listener

    assert runtime.async_add_ask_listener(hear(first)) is not None
    assert runtime.async_add_ask_listener(hear(second)) is not None
    runtime.start_decider()
    await home.hass.async_block_till_done()
    await home.advance(SETTLED_S)
    await flip(home, runtime, False)
    await flip(home, runtime, True)
    await home.advance(SETTLED_S)
    asked = asks_of(home)
    assert len(asked) >= 3
    assert [a.answer for a in first] == [a.answer for a in asked]  # every question, in order
    assert [a.boiler_on for a in first] == [a.is_on for a in asked]
    assert second == first
    assert inside
    assert not any(inside)  # never from inside VT's question
    times = [a.at for a in first]
    assert times == sorted(times)


async def test_a_listener_is_scheduled_after_the_question_not_run_in_it(home: Home) -> None:
    home.vt()
    home.add_zone("z1", **NO_ASK)
    home.link("z1")
    runtime = home.make()
    await runtime.async_start()
    runtime.start_decider()
    await home.hass.async_block_till_done()
    heard: list[Any] = []
    assert runtime.async_add_ask_listener(heard.append) is not None
    home.boiler.decide()  # VT asks, synchronously
    assert heard == []  # the listener waits for the loop's next turn
    await home.hass.async_block_till_done()
    assert len(heard) == 1
    assert heard[0].answer is False


async def test_a_removed_listener_hears_nothing_more(home: Home) -> None:
    home.vt()
    home.add_zone("z1")
    home.link("z1")
    runtime = await home.start()
    heard: list[Any] = []
    remove = runtime.async_add_ask_listener(heard.append)
    assert remove is not None
    home.boiler.decide()
    await home.hass.async_block_till_done()
    assert len(heard) == 1
    remove()
    remove()  # twice is harmless
    home.boiler.decide()
    await home.hass.async_block_till_done()
    assert len(heard) == 1


async def test_a_listener_removed_in_the_turn_of_a_question_is_told_nothing(home: Home) -> None:
    """The question is scheduled for the listener; it is removed before the loop's next turn:
    it hears nothing of that question, and another listener still does."""
    home.vt()
    home.add_zone("z1")
    home.link("z1")
    runtime = await home.start()
    gone: list[Any] = []
    stays: list[Any] = []
    remove = runtime.async_add_ask_listener(gone.append)
    assert remove is not None
    assert runtime.async_add_ask_listener(stays.append) is not None
    home.boiler.decide()  # scheduled, not yet told
    remove()
    await home.hass.async_block_till_done()
    assert gone == []
    assert len(stays) == 1


async def test_a_stopped_runtime_takes_no_listener_and_tells_none(home: Home) -> None:
    home.vt()
    home.add_zone("z1")
    home.link("z1")
    runtime = await home.start()
    heard: list[Any] = []
    assert runtime.async_add_ask_listener(heard.append) is not None
    await runtime.async_stop()
    runtime.async_add_ask_listener(heard.append)  # taken without a fault, never told
    home.boiler.decide()
    await home.hass.async_block_till_done()
    assert heard == []


async def test_a_question_that_is_in_flight_when_the_runtime_stops_is_not_told(
    home: Home,
) -> None:
    home.vt()
    home.add_zone("z1")
    home.link("z1")
    runtime = await home.start()
    heard: list[Any] = []
    assert runtime.async_add_ask_listener(heard.append) is not None
    home.boiler.decide()  # scheduled, not yet told
    await runtime.async_stop()
    await home.hass.async_block_till_done()
    assert heard == []


async def test_a_listener_that_raises_leaves_the_answer_and_the_other_listeners(
    home: Home,
) -> None:
    """Negative: whatever a listener does, VT gets its answer, the runtime goes on and the next
    question is told to the others."""
    home.vt()
    home.add_zone("z1")
    home.link("z1")
    runtime = await home.start()
    await home.advance(60)
    heard: list[Any] = []

    def broken(_ask: Any) -> None:
        raise RuntimeError("listener")

    assert runtime.async_add_ask_listener(broken) is not None
    assert runtime.async_add_ask_listener(heard.append) is not None
    with loop_errors(home.hass):
        home.boiler.decide()
        await home.hass.async_block_till_done()
        home.boiler.decide()
        await home.hass.async_block_till_done()
    assert len(heard) == 2
    assert asks_of(home)[-1].answer is True
    assert runtime.failed is False
    assert runtime.command is True


async def test_a_listener_changes_no_request_no_command_and_no_answer(home: Home) -> None:
    """The same heating cycle twice, the second with listeners: VT is asked, answered and
    commanded the same, and the plugin makes the same requests."""
    runtime = await house(home, False, thresholds=False)
    await home.advance(300)

    async def cycle() -> dict[str, Any]:
        base = (len(requests(home)), len(home.boiler.commands), len(home.boiler.trace))
        base_asks = len(asks_of(home))
        await flip(home, runtime, True)
        await home.advance(600)
        await flip(home, runtime, False)
        await home.advance(600)
        return {
            "requests": len(requests(home)) - base[0],
            "commands": home.boiler.commands[base[1] :],
            "trace": home.boiler.trace[base[2] :],
            "answers": [a.answer for a in asks_of(home)[base_asks:]],
            "is_on": [a.is_on for a in asks_of(home)[base_asks:]],
        }

    without = await cycle()
    heard: list[Any] = []
    assert runtime.async_add_ask_listener(heard.append) is not None
    assert runtime.async_add_ask_listener(lambda _ask: None) is not None
    with_listeners = await cycle()
    assert with_listeners == without
    assert without["commands"] == [True, False]
    assert len(heard) == len(with_listeners["answers"])
    assert home.api is not None
    assert home.api.requested_in_answer == 0


# --- the heating held off ---------------------------------------------------------------------

HOLD = "binary_sensor.boiler_hold"
HELD = Settings(held_off=HeldOffParams(entity_id=HOLD))


async def hold(home: Home, state: str | None, **attributes: Any) -> None:
    """The entity that holds the heating off shows ``state`` (None: it is gone)."""
    if state is None:
        home.hass.states.async_remove(HOLD)
    else:
        set_state(home.hass, HOLD, state, **attributes)
    await home.settle()


def assert_held(runtime: ZbdRuntime, home: Home) -> None:
    assert runtime.command is False
    assert snap(runtime).held_off is True
    assert snap(runtime).decision.reason is HouseReason.HELD_OFF
    assert home.boiler.is_on is False


async def test_the_hold_stops_the_boiler_at_once_and_its_end_starts_it_again(home: Home) -> None:
    set_state(home.hass, HOLD, "off")
    runtime = await house(home, True, settings=HELD)
    assert (snap(runtime).held_off, snap(runtime).held_off_signal) == (False, Signal.OFF)
    assert snap(runtime).held_for_s is None
    await hold(home, "on")
    assert_held(runtime, home)
    assert home.boiler.decisions[-1].answer is False
    assert snap(runtime).held_off_signal is Signal.ON
    await home.advance(600)
    assert_held(runtime, home)
    assert snap(runtime).held_for_s == pytest.approx(600.0, abs=TICK.total_seconds())
    await hold(home, "off")
    assert runtime.command is True
    await home.advance(30)
    assert (runtime.command, home.boiler.is_on) == (True, True)
    assert (snap(runtime).held_off, snap(runtime).held_for_s) == (False, None)


async def test_a_hold_does_not_wait_for_the_debounce(home: Home) -> None:
    """A thermostat has just changed, so the next evaluation would come 5 s later: VT could ask
    meanwhile and start the boiler."""
    set_state(home.hass, HOLD, "off")
    runtime = await house(home, True, settings=HELD)
    runtime.async_request_evaluation()
    await home.settle()
    await hold(home, "on")
    assert_held(runtime, home)


async def test_an_entity_that_flutters_brings_no_flood_of_evaluations(home: Home) -> None:
    set_state(home.hass, HOLD, "off")
    runtime = await house(home, True, settings=HELD)
    await home.advance(DEBOUNCE_S + 1)
    calls = Counter()
    runtime.async_add_listener(calls)
    for _ in range(20):
        await hold(home, "on")
        await hold(home, "off")
    assert calls.calls <= 3  # a hold at once, its end at once, a hold again; then the debounce
    assert runtime.command is False
    await home.advance(30)
    assert runtime.command is True


async def test_without_an_entity_picked_nothing_holds(home: Home) -> None:
    set_state(home.hass, HOLD, "on")
    runtime = await house(home, True)
    assert (snap(runtime).held_off, snap(runtime).held_off_signal) == (False, Signal.NOT_SET)


@pytest.mark.parametrize("state", [None, "unavailable", "unknown", "standby", "ON"])
async def test_an_entity_that_cannot_be_read_from_the_start_holds_nothing(
    home: Home, state: str | None
) -> None:
    if state is not None:
        set_state(home.hass, HOLD, state)
    runtime = await house(home, True, settings=HELD)
    assert (snap(runtime).held_off, snap(runtime).held_off_signal) == (False, Signal.UNREADABLE)


@pytest.mark.parametrize("state", [None, "unavailable", "unknown", "standby"])
async def test_a_hold_stands_for_two_minutes_after_the_entity_is_lost(
    home: Home, state: str | None
) -> None:
    set_state(home.hass, HOLD, "on")
    runtime = await house(home, False, settings=HELD)
    want(home, True)
    await home.advance(60)
    assert_held(runtime, home)
    await hold(home, state)
    assert snap(runtime).held_off_signal is Signal.UNREADABLE  # seen at once, not at a tick
    await home.advance(UNREADABLE_S - 30)
    assert_held(runtime, home)
    assert snap(runtime).held_off_signal is Signal.UNREADABLE
    await home.advance(60)
    assert (snap(runtime).held_off, runtime.command) == (False, True)


async def test_another_entity_picked_during_a_hold_is_judged_from_nothing(home: Home) -> None:
    set_state(home.hass, HOLD, "on")
    set_state(home.hass, "switch.other_hold", "unavailable")
    runtime = await house(home, False, settings=HELD)
    want(home, True)
    await home.advance(30)
    assert_held(runtime, home)
    other = HeldOffParams(entity_id="switch.other_hold")
    runtime.apply_settings(home.chosen(Settings(held_off=other)))
    await home.advance(30)
    assert (snap(runtime).held_off, runtime.command) == (False, True)


async def test_the_field_emptied_during_a_hold_ends_it(home: Home) -> None:
    set_state(home.hass, HOLD, "on")
    runtime = await house(home, False, settings=HELD)
    want(home, True)
    await home.advance(30)
    assert_held(runtime, home)
    runtime.apply_settings(home.chosen(Settings()))
    await home.advance(30)
    assert (snap(runtime).held_off_signal, runtime.command) == (Signal.NOT_SET, True)


async def test_another_entity_picked_is_followed_in_place_of_the_first(home: Home) -> None:
    other = "switch.other_hold"
    set_state(home.hass, HOLD, "off")
    set_state(home.hass, other, "off")
    runtime = await house(home, True, settings=HELD)
    chosen = Settings(held_off=HeldOffParams(entity_id=other))
    runtime.apply_settings(home.chosen(chosen))
    await home.advance(30)
    calls = Counter()
    runtime.async_add_listener(calls)
    set_state(home.hass, other, "off", friendly_name="Other")
    await hold(home, "on")
    assert calls.calls == 0
    set_state(home.hass, other, "on")
    await home.settle()
    assert_held(runtime, home)


async def test_the_reading_survives_a_state_machine_that_raises(hass: HomeAssistant) -> None:
    with patch.object(type(hass.states), "get", side_effect=RuntimeError("boom")):
        assert held_off_signal(hass, HOLD) is Signal.UNREADABLE


async def test_an_attribute_of_the_entity_asks_for_no_evaluation(home: Home) -> None:
    set_state(home.hass, HOLD, "off")
    runtime = await house(home, True, settings=HELD)
    await home.advance(30)
    calls = Counter()
    runtime.async_add_listener(calls)
    await hold(home, "off", friendly_name="Boiler hold")
    await home.advance(DEBOUNCE_S + 1)
    assert calls.calls == 0
    await hold(home, "on")
    assert calls.calls > 0


@pytest.mark.parametrize("cause", [Cause.UNLINKED, Cause.FAILS])
async def test_an_evaluation_that_judges_nothing_keeps_a_held_no_heat(
    home: Home, cause: Cause
) -> None:
    """The entity goes off while the plugin cannot judge: nothing makes it "heat" again."""
    set_state(home.hass, HOLD, "off")
    runtime = await house(home, True, settings=HELD, thresholds=False)
    await hold(home, "on")
    break_it(home, runtime, cause)
    await home.advance(30)
    await hold(home, "off")
    await home.advance(30)
    assert runtime.command is False
    assert home.boiler.is_on is False


@pytest.mark.parametrize("cause", [Cause.UNLINKED, Cause.FAILS])
async def test_a_hold_that_begins_where_nothing_is_judged_ends_a_standing_heat(
    home: Home, cause: Cause
) -> None:
    set_state(home.hass, HOLD, "off")
    runtime = await house(home, True, settings=HELD, thresholds=False)
    break_it(home, runtime, cause)
    await home.advance(30)
    assert runtime.command is True  # it stands while VT says the boiler runs
    await hold(home, "on")
    assert runtime.command is False
    assert home.boiler.is_on is False
    await hold(home, "off")
    await home.advance(30)
    assert runtime.command is False


async def test_an_answer_too_old_leaves_vts_thresholds_to_decide_though_held(home: Home) -> None:
    set_state(home.hass, HOLD, "off")
    runtime = await house(home, True, settings=HELD, thresholds=True)
    await hold(home, "on")
    assert_held(runtime, home)
    break_it(home, runtime, Cause.FAILS)
    await home.advance(ANSWER_MAX_AGE_S + 30)
    assert runtime.command is None
    assert home.boiler.is_on is True


@pytest.mark.parametrize("how", ["waiting", "not_configured"])
async def test_a_hold_while_vt_cannot_command_crashes_nothing(home: Home, how: str) -> None:
    set_state(home.hass, HOLD, "off")
    home.vt()
    if how == "waiting":
        home.boiler.starting = True
    else:
        home.boiler.has_activate = False
        home.boiler.has_deactivate = False
    home.add_zone("z1")
    home.link("z1")
    runtime = await home.start(HELD)
    await hold(home, "on")
    await home.advance(SETTLED_S)
    assert (runtime.failed, runtime.command) == (False, False)
    if how == "waiting":
        home.boiler.finish_starting()
        await home.settle()
    assert True not in home.boiler.commands


async def test_a_hold_that_toggles_faster_than_vts_delay_lets_no_start_through(
    home: Home,
) -> None:
    set_state(home.hass, HOLD, "on")
    home.vt()
    home.valve_time(OPENING_S)
    home.add_zone("z1")
    home.link("z1")
    runtime = await home.start(HELD)
    await home.advance(SETTLED_S + OPENING_S)
    for _ in range(6):
        await hold(home, "off")
        await home.advance(60)
        await hold(home, "on")
        await home.advance(60)
    assert True not in home.boiler.commands
    assert runtime.failed is False
    await hold(home, "off")
    await home.advance(OPENING_S * 2)
    assert home.boiler.burning is True


async def test_a_hold_over_before_the_loop_has_turned_changes_nothing(home: Home) -> None:
    set_state(home.hass, HOLD, "off")
    runtime = await house(home, True, settings=HELD)
    set_state(home.hass, HOLD, "on")
    set_state(home.hass, HOLD, "off")
    await home.advance(60)
    assert (runtime.command, home.boiler.is_on, runtime.failed) == (True, True, False)


async def test_held_time_is_in_no_comparison_and_counts_for_no_zone(home: Home) -> None:
    set_state(home.hass, HOLD, "off")
    runtime = await house(home, True, settings=HELD, thresholds=True)
    await hold(home, "on")
    await home.advance(30)
    compare, checked = compare_of(runtime), view(runtime, "z1")
    await home.advance(600)
    after = compare_of(runtime)
    assert after.kind is Agreement.NOT_COMPARED
    assert after.unjudged_s - compare.unjudged_s == pytest.approx(600.0, abs=1.0)
    assert (after.needless_s, after.waiting_s, after.agree_s) == (
        compare.needless_s,
        compare.waiting_s,
        compare.agree_s,
    )
    assert view(runtime, "z1").run_s == checked.run_s
    assert view(runtime, "z1").asking_share == checked.asking_share


async def test_after_stop_the_entity_is_followed_no_more_and_nothing_is_remembered(
    home: Home,
) -> None:
    set_state(home.hass, HOLD, "on")
    runtime = await house(home, False, settings=HELD)
    calls = Counter()
    runtime.async_add_listener(calls)
    await runtime.async_stop()
    await hold(home, "off")
    await hold(home, "unavailable")
    assert calls.calls == 0
    again = await home.start(HELD)
    assert snap(again).held_off is False
