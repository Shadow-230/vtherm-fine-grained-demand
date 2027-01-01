"""The 24-hour record kept for the chart in the VTherm Dashboard, and its one command
(``vtherm_zone_boiler_demand/history``): ``history.py`` with Home Assistant and the fakes of VT.

Written from plan-0.1-j (D.3, D.4, J.2, J.4 "J2"), not from the code; the record's own law is
``tests/core/test_history.py``. The house is built here with the fakes of ``tests/vt_fakes.py``
(VT's API with its central boiler, thermostats as fake runtimes the plugin links through its
factory); the plugin's entry is set up through Home Assistant, the time runs on 30-second ticks,
and the chart's question is asked through a real websocket connection.

What is asserted is what the chart would read and what VT and the boiler get: the sums, the zones
(added, removed, renamed), who decided, the limits as they were then, the power only while its
criterion is on, the gaps of a stop, a crash or a silence, never a zero for what is not known.
The record is written after the decision and outside it, so the negative tests make every part of
it fail (the point, the store, the clock, the whole recorder) and assert that the plugin's answer to
VT and the boiler's commands are what they would have been, and that the chart is asked all the
same. Also: a store that is damaged, empty, huge, from the future or of a version nobody knows; a
command with a wrong argument; with no entry, a stopped one or two; a user who is not an
administrator (the command is read only, as ``dashboard`` is); a removed entry takes its file.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from contextlib import suppress
from dataclasses import replace
from datetime import timedelta
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import EVENT_CALL_SERVICE
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from custom_components.vtherm_zone_boiler_demand import history as history_module
from custom_components.vtherm_zone_boiler_demand import runtime as runtime_module
from custom_components.vtherm_zone_boiler_demand.const import DOMAIN
from custom_components.vtherm_zone_boiler_demand.core.history import (
    WINDOW_S,
    DecidedBy,
    History,
    HistoryPoint,
    ZoneMark,
    observe,
    to_data,
)
from custom_components.vtherm_zone_boiler_demand.core.house import HouseReason, Role
from custom_components.vtherm_zone_boiler_demand.core.params import Way
from custom_components.vtherm_zone_boiler_demand.history import HISTORY_KEY, store_key
from custom_components.vtherm_zone_boiler_demand.runtime import ZbdRuntime
from custom_components.vtherm_zone_boiler_demand.zones import MANAGER_NAME, ZoneLinkFactory
from tests.vt_fakes import (
    THRESHOLD_ENTITIES,
    FakeRuntime,
    OtherDecider,
    RecordingApi,
    add_threshold,
    add_vt_entry,
    central_infos,
    climate_entity,
    decider_api,
    reset_vtherm_api_class,
    set_state,
)

COMMAND = "vtherm_zone_boiler_demand/history"
ENTRY_ID = "history-entry"
KEY = f"{DOMAIN}.{ENTRY_ID}.history"
SAVE_DELAY_S = 600
TICK_S = 30
SAFETY_DELAY_MIN = 60
NOW = dt_util.parse_datetime("2026-12-18 12:00:00+00:00")
assert NOW is not None
NOW_TS = NOW.timestamp()
ANSWER_KEYS = {"from", "to", "zones", "points", "gaps"}

POWER_W = 1000.0
"""Every zone's "Device power" in VT, unless a test says another."""

NO_ASK = {"on_percent": 0.0, "is_device_active": False, "current_temperature": 21.0}
"""A zone that asks nothing: warm, no demand, its valve closed."""


@pytest.fixture(autouse=True)
def _fresh_vt_api_class() -> Any:
    reset_vtherm_api_class()
    yield
    reset_vtherm_api_class()


# --- the house ----------------------------------------------------------------------------------


class House:
    """VT's side as fakes, and the plugin's entry set up through Home Assistant beside it."""

    def __init__(self, hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
        self.hass = hass
        self.freezer = freezer
        self.api: RecordingApi = decider_api(hass, RecordingApi)
        self.fakes: dict[str, FakeRuntime] = {}
        self.entry = MockConfigEntry(domain=DOMAIN, data={}, entry_id=ENTRY_ID)
        self.entry.add_to_hass(hass)
        self.cleanups: list[Callable[[], None]] = []

    @property
    def boiler(self) -> Any:
        return self.api.boiler

    @property
    def runtime(self) -> ZbdRuntime:
        runtime = self.entry.runtime_data
        assert isinstance(runtime, ZbdRuntime)
        return runtime

    @property
    def recorder(self) -> history_module.HistoryRecorder:
        recorder = self.hass.data[HISTORY_KEY]
        assert isinstance(recorder, history_module.HistoryRecorder)
        return recorder

    def add_zone(
        self,
        uid: str,
        *,
        title: str | None = None,
        counted: bool = True,
        link: bool = True,
        power: float = POWER_W,
        **values: Any,
    ) -> FakeRuntime:
        """A thermostat that asks (cold, full demand, valve open) unless ``values`` say not."""
        data = {"device_power": power, "power_unit": "W"}
        add_vt_entry(self.hass, uid, counted=counted, title=title or f"Zone {uid}", data=data)
        infos = central_infos(delay=0, safety_delay_min=SAFETY_DELAY_MIN)
        base: dict[str, Any] = {
            "unique_id": uid,
            "entity_id": climate_entity(uid),
            "entry_infos": infos,
            "on_percent": 1.0,
            "is_device_active": True,
            "current_temperature": 19.5,
            "last_temperature_measure": dt_util.utcnow(),
        }
        fake = FakeRuntime(self.hass, **{**base, **values})
        self.fakes[uid] = fake
        set_state(self.hass, climate_entity(uid), "heat")
        if link:
            self.link(uid)
        return fake

    def link(self, uid: str) -> None:
        factory = self.api.get_feature_manager(MANAGER_NAME) or ZoneLinkFactory(self.hass)
        factory.create(self.fakes[uid])

    def vt_power(self, state: str) -> None:
        """VT's own power threshold of its central boiler, in watts."""
        add_threshold(self.hass, "power", None)
        set_state(self.hass, THRESHOLD_ENTITIES["power"], state, unit_of_measurement="W")

    async def setup(
        self, options: dict[str, Any] | None = None, way: str = "temperature"
    ) -> ZbdRuntime:
        """The entry is set up as Home Assistant does it; the recorder starts in the background.
        Each zone calls by ``way``, those added later too."""
        ways = {uid: {"way": way} for uid in ("z1", "z2", "z3", *self.fakes)}
        self.hass.config_entries.async_update_entry(
            self.entry, options={**(options or {}), "zones": ways}
        )
        assert await self.hass.config_entries.async_setup(self.entry.entry_id)
        await self.hass.async_block_till_done(wait_background_tasks=True)
        assert self.entry.state is ConfigEntryState.LOADED
        return self.runtime

    async def advance(self, seconds: float, step: float = TICK_S) -> None:
        """The clock moves ``step`` seconds at a time: the sensors report, the loop's timer fires,
        the decisions VT queued run."""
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
        """VT asks the plugin, as it does at every change on its side."""
        self.boiler.decide()
        await self.hass.async_block_till_done()

    async def settle(self) -> None:
        """Set up and run until VT follows the plugin: the plugin is the one that decides."""
        await self.advance(120)
        await self.asked_by_vt()
        await self.advance(60)

    async def stop(self) -> None:
        for cleanup in self.cleanups:
            with suppress(RuntimeError):  # a patch the test had stopped itself
                cleanup()
        self.cleanups.clear()
        if self.entry.state is ConfigEntryState.LOADED:
            await self.hass.config_entries.async_unload(self.entry.entry_id)


@pytest.fixture
async def house(
    hass: HomeAssistant, hass_storage: dict[str, Any], freezer: FrozenDateTimeFactory
) -> Any:
    freezer.move_to("2026-12-18 12:00:00+00:00")
    built = House(hass, freezer)
    yield built
    await built.stop()


async def running(house: House, *, settled: bool = True, **options: Any) -> ZbdRuntime:
    """One cold zone that asks, and the plugin's entry set up and settled."""
    house.add_zone("z1")
    runtime = await house.setup(options or None)
    if settled:
        await house.settle()
    return runtime


# --- the command, asked through a websocket connection ------------------------------------------


class Asker:
    """A signed-in user's websocket connection, and the history command asked through it."""

    def __init__(self, hass: HomeAssistant, connect: Any) -> None:
        self.hass = hass
        self._connect = connect
        self.client: Any = None
        self.token: str | None = None
        """The access token of another user than the default (administrator) one."""

    async def message(self, **extra: Any) -> dict[str, Any]:
        # a new connection for every question: one opened before the clock moved a long way may
        # have been closed by the server's own timers
        if self.token is None:
            self.client = await self._connect(self.hass)
        else:
            self.client = await self._connect(self.hass, access_token=self.token)
        await self.client.send_json_auto_id({"type": COMMAND, **extra})
        reply: dict[str, Any] = await self.client.receive_json()
        return reply

    async def __call__(self, **extra: Any) -> dict[str, Any]:
        reply = await self.message(**extra)
        assert reply["success"] is True, reply
        result: dict[str, Any] = reply["result"]
        return result


@pytest.fixture
def ask(hass: HomeAssistant, hass_ws_client: Any) -> Asker:
    return Asker(hass, hass_ws_client)


async def error_of(ask: Asker, **extra: Any) -> dict[str, Any]:
    reply = await ask.message(**extra)
    assert reply["success"] is False, reply
    error: dict[str, Any] = reply["error"]
    assert isinstance(error["message"], str)
    assert error["message"]
    return error


def decode(answer: dict[str, Any]) -> list[dict[str, Any]]:
    """What the chart draws: each point with every zone's state, the changes carried forward."""
    ids = [zone["id"] for zone in answer["zones"]]
    state: dict[str, str] = {}
    rows: list[dict[str, Any]] = []
    for t, shortage, asked_w, threshold_w, call, decided_by, changes, end_w in answer["points"]:
        for index, mark in changes:
            assert 0 <= index < len(ids)
            state[ids[index]] = mark
        rows.append(
            {
                "t": t,
                "shortage": shortage,
                "asked_w": asked_w,
                "threshold_w": threshold_w,
                "end_w": end_w,
                "call": call,
                "decided_by": decided_by,
                "zones": {uid: state.get(uid, "unknown") for uid in ids},
            }
        )
    return rows


def assert_whole_answer(answer: dict[str, Any]) -> None:
    """Every key always present, every time whole and in order, every number finite or null."""
    assert set(answer) == ANSWER_KEYS
    assert answer["to"] - answer["from"] == WINDOW_S
    json.dumps(answer, allow_nan=False)
    stamps = [row[0] for row in answer["points"]]
    assert stamps == sorted(stamps)
    assert all(len(row) == 8 for row in answer["points"])
    assert all(row[5] in {"plugin", "vt"} for row in answer["points"])
    for start, end in answer["gaps"]:
        assert start < end  # a gap is never of no length
        assert answer["from"] <= start
        assert end <= answer["to"]
    for zone in answer["zones"]:
        assert set(zone) == {"id", "title"}
    for row in answer["points"]:
        assert all(0 <= index < len(answer["zones"]) for index, _ in row[6])


def the_last(answer: dict[str, Any]) -> dict[str, Any]:
    return decode(answer)[-1]


def calls_of(answer: dict[str, Any]) -> list[bool | None]:
    """The call over time, each run of equal values once."""
    calls: list[bool | None] = []
    for row in decode(answer):
        if not calls or calls[-1] is not row["call"]:
            calls.append(row["call"])
    return calls


def warned(caplog: pytest.LogCaptureFixture) -> list[logging.LogRecord]:
    """The plugin's own warnings about the record (not Home Assistant's or asyncio's)."""
    package = history_module.__name__.rpartition(".")[0]
    return [
        r
        for r in caplog.records
        if r.levelno >= logging.WARNING
        and r.name.startswith(package)
        and "histor" in r.getMessage().lower()
    ]


def seeded(hass_storage: dict[str, Any], data: Any, *, version: int = 3, key: str = KEY) -> None:
    hass_storage[key] = {"version": version, "minor_version": 1, "key": key, "data": data}


def record_of_the_past(now_ts: float, *, minutes_ago: int = 30, call: bool = False) -> History:
    """A record as a run before this one left it: a house seen every minute from ``minutes_ago``
    minutes ago until 10 minutes ago, one zone, who decided the plugin."""
    history = History()
    start = now_ts - minutes_ago * 60
    for k in range(max(1, minutes_ago - 10)):
        at = start + k * 60
        point = HistoryPoint(
            at, 0.0, None, None, call, DecidedBy.PLUGIN, (("z-old", ZoneMark.NONE),)
        )
        history = observe(history, point, at, {"z-old": "Old zone"})
    return history


# --- what is kept and answered -------------------------------------------------------------------


def test_the_command_and_the_file_are_named_as_the_plan_says() -> None:
    assert history_module.COMMAND == COMMAND
    assert store_key("abc") == f"{DOMAIN}.abc.history"
    assert store_key(ENTRY_ID) == KEY
    assert history_module.STORE_VERSION == 3
    assert history_module.SAVE_DELAY_S == SAVE_DELAY_S


async def test_a_running_house_is_recorded_and_the_command_answers_it(
    house: House, ask: Asker
) -> None:
    await running(house)
    answer = await ask()
    assert_whole_answer(answer)
    assert answer["zones"] == [{"id": "z1", "title": "Zone z1"}]
    assert answer["gaps"] == []
    assert answer["to"] == int(dt_util.utcnow().timestamp())
    last = the_last(answer)
    assert last["call"] is True
    assert last["shortage"] is not None
    assert last["shortage"] >= 1.0  # the start is at 1
    assert last["asked_w"] is None  # no zone of the home calls by power
    assert last["decided_by"] == "plugin"
    assert last["zones"] == {"z1": "full"}
    assert house.boiler.is_on is True


async def test_the_chart_before_vt_has_asked_says_vt_decides_and_after_it_the_plugin(
    house: House, ask: Asker
) -> None:
    house.boiler.starting = True  # VT is starting: it does not ask the plugin yet
    await running(house, settled=False)
    await house.advance(90)
    answer = await ask()
    assert the_last(answer)["decided_by"] == "vt"  # the plugin has not been asked yet
    house.boiler.starting = False
    await house.asked_by_vt()
    await house.advance(60)
    assert the_last(await ask())["decided_by"] == "plugin"


async def test_the_same_state_seen_on_every_tick_makes_no_new_point(
    house: House, ask: Asker
) -> None:
    await running(house)
    before = (await ask())["points"]
    await house.advance(900)
    after = await ask()
    assert after["points"] == before
    assert after["gaps"] == []
    assert house.recorder.history.last_seen == pytest.approx(dt_util.utcnow().timestamp(), abs=1)


async def test_every_change_of_the_call_is_a_point_and_the_zone_follows(
    house: House, ask: Asker
) -> None:
    fake = house.add_zone("z1")
    await house.setup()
    await house.settle()
    fake.on_percent = 0.0  # warm and not asking
    fake.current_temperature = 21.5
    await house.advance(600)
    answer = await ask()
    assert the_last(answer)["call"] is False
    assert the_last(answer)["zones"] == {"z1": "none"}
    fake.on_percent = 1.0  # cold again
    fake.current_temperature = 19.0
    await house.advance(600)
    answer = await ask()
    # the first point is from before VT has started the boiler: a start comes one evaluation later
    assert calls_of(answer) == [False, True, False, True]
    assert the_last(answer)["zones"] == {"z1": "full"}
    assert the_last(answer)["shortage"] > 0


async def test_one_point_a_minute_at_most_while_the_zone_flickers(house: House, ask: Asker) -> None:
    house.add_zone("z1")  # asks all the time: the call does not change
    flicker = house.add_zone("z2")
    await house.setup()
    await house.settle()
    since = dt_util.utcnow().timestamp()
    for n in range(60):  # warm for a tick, then cold for four minutes: half an hour
        flicker.current_temperature = 19.5 if n % 9 != 0 else 21.5
        await house.advance(TICK_S)
    # (by the function: a connection's sign-in does not last this long on the frozen clock)
    answer = history_module.history_view(house.hass, house.runtime)
    assert calls_of(answer) == [False, True]  # one start, and the call stands through it all
    # (from the flicker on: a change of the call, as at the start, is a point of its own)
    minutes = [row[0] // 60 for row in answer["points"] if row[0] >= since]
    assert len(minutes) == len(set(minutes))  # not two in a minute, whatever the zone does
    assert len(minutes) >= 8  # and the flicker is there: it was not dropped
    states = {row["zones"]["z2"] for row in decode(answer)}
    assert "none" in states
    assert states & {"full", "full_uncounted"}


async def test_a_zone_that_asks_but_is_not_open_is_drawn_so_not_as_none(
    house: House, ask: Asker
) -> None:
    house.add_zone("z1", is_device_active=False)  # asks in full, its valve closed
    await house.setup()
    await house.settle()
    last = the_last(await ask())
    assert last["zones"]["z1"] == "full_uncounted"
    assert last["call"] is False  # not counted: nothing to call for
    assert last["shortage"] == 0.0  # judged: a sum of nothing, not "not known"


async def test_a_relay_in_its_pause_counts_in_the_chart_as_in_the_sum(
    house: House, ask: Asker
) -> None:
    """By power its watts are not in the sum, and the chart says that it does not count; the call
    goes on by the hall's."""
    house.vt_power("400")
    floor = house.add_zone("z1", on_percent=0.5, power=1000.0, cycle_min=30)
    floor.entry_infos = {**floor.entry_infos, "thermostat_type": "thermostat_over_switch"}
    house.add_zone("z2", on_percent=0.4, power=1000.0)
    await house.setup(way="percent")
    await house.settle()
    last = the_last(await ask())
    assert (last["asked_w"], last["zones"], last["call"]) == (
        900,
        {"z1": "full", "z2": "full"},
        True,
    )
    floor.is_device_active = False
    await house.advance(120)
    last = the_last(await ask())
    assert (last["asked_w"], last["call"]) == (400, True)
    assert last["zones"] == {"z1": "full_uncounted", "z2": "full"}


async def test_a_zone_the_plugin_cannot_read_is_unknown_and_the_others_are_not_hidden(
    house: House, ask: Asker
) -> None:
    house.add_zone("z1")
    house.add_zone("z2", current_temperature=None)  # VT has no temperature of it yet
    await house.setup()
    await house.settle()
    last = the_last(await ask())
    assert last["zones"]["z1"] == "full"
    assert last["zones"]["z2"] == "unknown"  # never drawn as "asks nothing"


async def test_a_zone_that_is_switched_off_in_vt_is_known_and_asks_nothing(
    house: House, ask: Asker
) -> None:
    house.add_zone("z1")
    house.add_zone("z2", vtherm_hvac_mode="off", requested_hvac_mode="off")
    await house.setup()
    await house.settle()
    assert the_last(await ask())["zones"]["z2"] in {"none", "unknown"}


# --- VT decides ----------------------------------------------------------------------------------


async def test_another_decider_in_vts_place_is_vt_deciding(house: House, ask: Asker) -> None:
    house.api.register_central_boiler_decider(OtherDecider(False))
    await running(house)
    answer = await ask()
    assert answer["points"] != []
    assert {row["decided_by"] for row in decode(answer)} == {"vt"}


async def test_a_failing_evaluation_is_not_known_and_after_it_vt_decides_never_a_zero(
    house: House, ask: Asker
) -> None:
    await running(house)
    assert the_last(await ask())["decided_by"] == "plugin"
    failing = patch.object(runtime_module, "read_central", side_effect=RuntimeError("boom"))
    failing.start()
    house.cleanups.append(failing.stop)
    await house.advance(60)  # its last answer still stands (it lives 120 s)
    during = the_last(await ask())
    assert during["shortage"] is None
    assert during["asked_w"] is None
    assert (during["threshold_w"], during["end_w"]) == (None, None)
    assert during["zones"] == {"z1": "unknown"}
    await house.advance(300)  # long enough that the plugin gives no answer
    answer = await ask()
    last = the_last(answer)
    assert last["call"] is None
    assert last["shortage"] is None
    assert last["decided_by"] == "vt"
    assert last["zones"] == {"z1": "unknown"}
    assert all(row["shortage"] != 0 for row in decode(answer) if row["t"] > answer["to"] - 320)
    failing.stop()
    await house.advance(600)  # judged again, then trusted again
    last = the_last(await ask())
    assert last["call"] is True
    assert last["decided_by"] == "plugin"
    assert last["shortage"] is not None
    assert last["zones"] == {"z1": "full"}


async def test_a_house_the_plugin_is_blind_in_is_not_drawn_as_quiet(
    house: House, ask: Asker
) -> None:
    """No thermostat can be read: nothing about sums or zones is known, and VT decides."""
    house.add_zone("z1", link=False)  # VT's entry exists; the plugin has no link to read it
    await house.setup()
    await house.advance(300)
    await house.asked_by_vt()
    await house.advance(60)
    answer = await ask()
    last = the_last(answer)
    assert (last["shortage"], last["asked_w"]) == (None, None)
    assert last["zones"].get("z1", "unknown") == "unknown"
    assert last["decided_by"] == "vt"


# --- the two sums and VT's threshold --------------------------------------------------------------


async def test_a_home_by_temperature_is_drawn_by_its_share_of_the_start_and_no_watts(
    house: House, ask: Asker
) -> None:
    house.vt_power("1500")  # VT's threshold is kept beside it, though no zone calls by power
    runtime = await running(house)
    runtime.apply_settings(
        replace(runtime.settings, house=replace(runtime.settings.house, limit_k=2.0, end_k=0.5))
    )
    await house.advance(180)
    answer = await ask()
    assert_whole_answer(answer)
    assert "power" not in answer
    assert all(row["asked_w"] is None for row in decode(answer))
    assert the_last(answer)["threshold_w"] == 1500
    assert runtime.snapshot is not None
    fill = runtime.snapshot.decision.shortage_fill
    assert the_last(answer)["shortage"] == pytest.approx(fill, abs=1e-4)


async def test_by_power_the_chart_carries_whole_watts_beside_vts_threshold(
    house: House, ask: Asker
) -> None:
    """Below the threshold no call; over it, as many watts as are asked: nothing is cut there."""
    house.vt_power("1500")
    bathroom = house.add_zone("z1", on_percent=0.99, power=1500.0)
    hall = house.add_zone("z2", **{**NO_ASK, "current_temperature": 19.5}, power=6000.0)
    await house.setup(way="percent")
    await house.settle()
    under = the_last(await ask())
    assert (under["asked_w"], under["threshold_w"], under["call"]) == (1485, 1500, False)
    assert under["shortage"] is None  # no zone by temperature has a say
    assert house.boiler.is_on is False
    bathroom.on_percent = 0.5
    hall.on_percent, hall.is_device_active = 1.0, True
    await house.advance(300)
    answer = await ask()
    assert_whole_answer(answer)
    over = the_last(answer)
    assert (over["asked_w"], over["threshold_w"], over["call"]) == (6750, 1500, True)
    for row in decode(answer):
        for key in ("asked_w", "threshold_w", "end_w"):
            assert row[key] is None or type(row[key]) is int
    assert house.boiler.is_on is True


@pytest.mark.parametrize("threshold", ["0", "unavailable", "-5", "nan"])
async def test_without_vts_power_threshold_the_watts_are_shown_and_start_nothing(
    house: House, ask: Asker, threshold: str
) -> None:
    house.vt_power(threshold)
    house.add_zone("z1")
    await house.setup(way="percent")
    await house.settle()
    last = the_last(await ask())
    assert (last["asked_w"], last["threshold_w"], last["call"]) == (1000, None, False)
    assert last["end_w"] is None
    assert house.boiler.is_on is False


@pytest.mark.parametrize(
    ("hysteresis", "end"), [(None, 1450), (0, 1500), (200, 1300), (1500, 0), (5000, 0)]
)
async def test_the_end_by_power_is_the_threshold_less_the_homes_hysteresis(
    house: House, ask: Asker, hysteresis: int | None, end: int
) -> None:
    """With no call too: the chart draws where one would end, by the setting of that time."""
    house.vt_power("1500")
    house.add_zone("z1", on_percent=0.5, power=1000.0)
    options = {} if hysteresis is None else {"house": {"hysteresis_w": hysteresis}}
    await house.setup(way="percent", options=options)
    await house.settle()
    last = the_last(await ask())
    assert (last["threshold_w"], last["end_w"], last["call"]) == (1500, end, False)


async def test_a_new_hysteresis_moves_the_end_from_then_on_and_not_before(
    house: House, ask: Asker
) -> None:
    house.vt_power("1500")
    house.add_zone("z1", on_percent=0.5, power=1000.0)
    runtime = await house.setup(way="percent")
    await house.settle()
    before = [row["end_w"] for row in decode(await ask())]
    assert before[-1] == 1450
    home = replace(runtime.settings.house, hysteresis_w=300.0)
    runtime.apply_settings(replace(runtime.settings, house=home))
    await house.advance(120)
    assert [row["end_w"] for row in decode(await ask())] == [*before, 1200]


async def test_the_end_is_the_setting_also_where_the_plugin_cannot_judge(
    house: House, ask: Asker
) -> None:
    """Blind, VT decides: its threshold and the setting stand, and the chart draws neither."""
    house.vt_power("1500")
    house.add_zone("z1", link=False)
    await house.setup(way="percent")
    await house.advance(300)
    last = the_last(await ask())
    assert (last["asked_w"], last["decided_by"]) == (None, "vt")
    assert (last["threshold_w"], last["end_w"]) == (1500, 1450)


def marked(runtime: ZbdRuntime, snapshot: Any, **states: Any) -> tuple[dict[str, str], Any]:
    """The chart's point of a snapshot changed by hand: each zone's mark, and the two sums."""
    shown = SimpleNamespace(
        snapshot=snapshot,
        command=states.get("command", True),
        control=runtime.control,
        failed=states.get("failed", False),
        blind=states.get("blind", False),
    )
    point, _titles = history_module.house_point(shown, NOW_TS)  # type: ignore[arg-type]
    return {uid: mark.value for uid, mark in point.zones}, (point.shortage, point.asked_w)


async def test_the_marks_follow_state_part_and_membership_by_the_zones_id(house: House) -> None:
    house.add_zone("z1")
    house.add_zone("z2", **NO_ASK)
    runtime = await house.setup()
    await house.settle()
    snapshot = runtime.snapshot
    assert snapshot is not None
    decision = snapshot.decision
    asking, quiet = decision.zones["z1"], decision.zones["z2"]

    def with_shares(shares: dict[str, Any], **changes: Any) -> Any:
        return replace(snapshot, decision=replace(decision, zones=shares, **changes))

    both = {"z2": quiet, "z1": asking}  # another order than the zones': matched by id
    assert marked(runtime, with_shares(both))[0] == {"z1": "full", "z2": "none"}
    outside = replace(asking, part=0.0, member=None)
    assert marked(runtime, with_shares({**both, "z1": outside}))[0]["z1"] == "full_uncounted"
    joined = replace(asking, part=0.0, member="joined")
    assert marked(runtime, with_shares({**both, "z1": joined}))[0]["z1"] == "full"
    for role in (Role.CLOSED, Role.HEAD_OFF, Role.OPENING_UNKNOWN):  # by power, its valve shut
        paused = replace(joined, role=role)
        assert marked(runtime, with_shares({**both, "z1": paused}))[0]["z1"] == "full_uncounted"
    missing = marked(runtime, with_shares({"z1": asking}))[0]
    assert missing == {"z1": "full", "z2": "unknown"}
    for unjudged in ({"failed": True}, {"blind": True}):
        marks, shown = marked(runtime, with_shares(both), **unjudged)
        assert marks == {"z1": "unknown", "z2": "unknown"}
        assert shown == (None, None)
    no_data = with_shares(both, reason=HouseReason.NO_ZONE_DATA)
    assert marked(runtime, no_data)[1] == (None, None)
    for fill, watts in ((0.0, 0.0), (0.123456, 1234.0), (1.0, None), (31.4159, 40000.0)):
        shortage, asked = marked(runtime, with_shares(both, shortage_fill=fill, asked_w=watts))[1]
        assert shortage == pytest.approx(fill, abs=1e-4)
        assert asked is None  # no zone by power in this house, whatever the sum holds
    zones = tuple(
        replace(view, settings=replace(view.settings, way=Way.PERCENT))
        if view.unique_id == "z1"
        else view
        for view in snapshot.zones
    )
    by_power = replace(snapshot, zones=zones)
    for watts in (0.0, 1234.0, 40000.0, None):
        shares = {"z1": replace(asking, asked_w=watts), "z2": quiet}
        changed = replace(by_power, decision=replace(decision, zones=shares, asked_w=watts))
        assert marked(runtime, changed)[1][1] == watts
    assert marked(runtime, with_shares(both, shortage_fill=None, asked_w=None))[1] == (None, None)


# --- zones: added, removed, renamed ----------------------------------------------------------


async def test_a_zone_added_later_is_unknown_before_it(house: House, ask: Asker) -> None:
    await running(house)
    house.add_zone("z2", title="Second")
    await house.advance(300)
    answer = await ask()
    assert sorted(zone["id"] for zone in answer["zones"]) == ["z1", "z2"]
    rows = decode(answer)
    assert rows[0]["zones"]["z2"] == "unknown"
    assert rows[-1]["zones"] == {"z1": "full", "z2": "full"}


async def test_a_zone_removed_is_unknown_after_it_never_none(house: House, ask: Asker) -> None:
    house.add_zone("z1")
    house.add_zone("z2")
    await house.setup()
    await house.settle()
    entry = house.hass.config_entries.async_get_entry("z2")
    assert entry is not None
    house.hass.config_entries.async_update_entry(
        entry, data={**entry.data, "used_by_controls_central_boiler": False}
    )
    await house.advance(300)
    answer = await ask()
    assert sorted(zone["id"] for zone in answer["zones"]) == ["z1", "z2"]  # still in the window
    rows = decode(answer)
    assert rows[0]["zones"]["z2"] == "full"
    assert rows[-1]["zones"]["z2"] == "unknown"
    assert rows[-1]["zones"]["z1"] == "full"


async def test_a_zone_renamed_shows_the_new_title_for_all_its_points(
    house: House, ask: Asker
) -> None:
    await running(house)
    entry = house.hass.config_entries.async_get_entry("z1")
    assert entry is not None
    house.hass.config_entries.async_update_entry(entry, title="Study")
    await house.advance(120)
    answer = await ask()
    assert answer["zones"] == [{"id": "z1", "title": "Study"}]
    assert the_last(answer)["zones"] == {"z1": "full"}


async def test_a_title_with_markup_is_sent_as_it_is_text_the_chart_shows_as_text(
    house: House, ask: Asker
) -> None:
    title = "<img src=x onerror=alert(1)> & co"
    house.add_zone("z1", title=title)
    await house.setup()
    await house.settle()
    assert (await ask())["zones"] == [{"id": "z1", "title": title}]


async def test_a_zone_without_a_title_is_listed_by_its_id(house: House, ask: Asker) -> None:
    house.add_zone("z1")
    entry = house.hass.config_entries.async_get_entry("z1")
    assert entry is not None
    house.hass.config_entries.async_update_entry(entry, title="")
    await house.setup()
    await house.settle()
    zones = (await ask())["zones"]
    assert [zone["id"] for zone in zones] == ["z1"]
    assert zones[0]["title"]


# --- stop, restart, crash: the store ---------------------------------------------------------


async def test_a_stop_writes_the_record_and_it_is_not_written_again_after_it(
    house: House, hass_storage: dict[str, Any]
) -> None:
    await running(house)
    assert KEY not in hass_storage  # written every 10 minutes and at stop
    stopped_at = int(dt_util.utcnow().timestamp())
    await house.hass.config_entries.async_unload(house.entry.entry_id)
    await house.hass.async_block_till_done()
    assert hass_storage[KEY]["version"] == 3
    data = hass_storage[KEY]["data"]
    assert data["last_seen"] == pytest.approx(stopped_at, abs=1)
    assert data["points"] != []
    assert data["zones"] == [["z1", "Zone z1"]]
    json.dumps(data, allow_nan=False)
    first = json.dumps(hass_storage[KEY], sort_keys=True)
    house.freezer.tick(timedelta(seconds=SAVE_DELAY_S + 1))
    async_fire_time_changed(house.hass, dt_util.utcnow())
    await house.hass.async_block_till_done()
    assert json.dumps(hass_storage[KEY], sort_keys=True) == first


async def test_a_restart_keeps_the_record_and_the_hour_without_the_plugin_is_a_gap(
    house: House, ask: Asker, hass_storage: dict[str, Any]
) -> None:
    await running(house)
    before = await ask()
    stopped_at = int(dt_util.utcnow().timestamp())
    assert await house.hass.config_entries.async_unload(house.entry.entry_id)
    await house.hass.async_block_till_done()
    assert (await error_of(ask))["code"] == "not_running"
    assert (
        HISTORY_KEY not in house.hass.data
    )  # nothing is recorded or answered from a stopped entry
    house.freezer.tick(timedelta(hours=1))
    assert await house.hass.config_entries.async_setup(house.entry.entry_id)
    await house.hass.async_block_till_done(wait_background_tasks=True)
    await house.advance(120)
    # (the sign-in of a connection does not last an hour of the frozen clock: asked by the function)
    answer = history_module.history_view(house.hass, house.runtime)
    assert_whole_answer(answer)
    first_points = [row for row in answer["points"] if row[0] <= stopped_at]
    assert first_points == before["points"]
    assert len(answer["gaps"]) == 1
    start, end = answer["gaps"][0]
    assert start == pytest.approx(stopped_at, abs=1)
    assert end - start >= 3600
    assert answer["points"][-1][0] >= end  # the first point after the gap is the plugin's again


async def test_a_crash_is_a_gap_from_what_the_last_write_knew(
    house: House, ask: Asker, hass_storage: dict[str, Any]
) -> None:
    """No clean stop: the file holds the last write, ten minutes older than the crash."""
    old = record_of_the_past(NOW_TS, minutes_ago=40)
    seeded(hass_storage, to_data(old))
    last_seen = old.last_seen
    assert last_seen is not None
    await running(house)
    answer = await ask()
    assert_whole_answer(answer)
    assert answer["zones"] != []
    ids = {zone["id"] for zone in answer["zones"]}
    assert ids == {"z-old", "z1"}
    assert len(answer["gaps"]) == 1
    assert answer["gaps"][0][0] == int(last_seen)
    first_new = min(row[0] for row in answer["points"] if row[0] > last_seen)
    assert answer["gaps"][0][1] <= first_new + 1


async def test_a_store_is_not_written_while_it_is_pending_and_is_written_every_ten_minutes(
    house: House, hass_storage: dict[str, Any]
) -> None:
    scheduled: list[Any] = []
    original = Store.async_delay_save

    def spy(self: Store[Any], *args: Any, **kwargs: Any) -> Any:
        if self.key == KEY:
            scheduled.append(dt_util.utcnow())
        return original(self, *args, **kwargs)

    with patch.object(Store, "async_delay_save", spy):
        await running(house, settled=False)
        await house.advance(SAVE_DELAY_S - 60)
        assert len(scheduled) == 1  # twenty evaluations, one write waiting
        assert KEY not in hass_storage
        await house.advance(120)
        assert KEY in hass_storage  # written after the delay
        assert hass_storage[KEY]["data"]["points"] != []
        await house.advance(TICK_S)
        assert len(scheduled) == 2  # and the next waits again


@pytest.mark.parametrize(
    "data",
    [
        None,
        5,
        "x",
        [],
        {},
        {"points": 5, "zones": "a", "gaps": 7, "last_seen": "x"},
        {"points": ["x", None, 3, "[]", "[1,2,3]"], "zones": [1, None], "last_seen": float("nan")},
        {"points": ["[1,2,3,4,5,6,[0,99]]"], "zones": [["z1", "t"]], "last_seen": 5},
    ],
    ids=lambda data: json.dumps(data, default=repr)[:50],
)
async def test_a_damaged_store_only_empties_the_chart_and_the_house_goes_on(
    house: House,
    ask: Asker,
    hass_storage: dict[str, Any],
    data: Any,
    caplog: pytest.LogCaptureFixture,
) -> None:
    seeded(hass_storage, data)
    runtime = await running(house)
    assert runtime.command is True
    assert house.boiler.is_on is True
    answer = await ask()
    assert_whole_answer(answer)
    last = the_last(answer)
    assert (last["call"], last["decided_by"], last["zones"]) == (True, "plugin", {"z1": "full"})
    assert answer["gaps"] == []
    assert not [r for r in caplog.records if r.levelno >= logging.ERROR]


@pytest.mark.parametrize("version", [0, 4, 99])
async def test_a_store_of_a_version_nobody_knows_is_started_again(
    house: House,
    ask: Asker,
    hass_storage: dict[str, Any],
    caplog: pytest.LogCaptureFixture,
    version: int,
) -> None:
    seeded(hass_storage, to_data(record_of_the_past(NOW_TS)), version=version)
    runtime = await running(house)
    assert runtime.command is True
    answer = await ask()
    assert_whole_answer(answer)
    assert [zone["id"] for zone in answer["zones"]] == ["z1"]
    assert the_last(answer)["call"] is True
    assert len(warned(caplog)) == 1  # not our file: that is told


def older_file(now_ts: float, version: int) -> dict[str, Any]:
    """What an earlier build stored: rows of eight values, of another measure, the half marks and
    a gap; written out by hand, for nothing makes such a file any more."""
    start = int(now_ts) - 3 * 3600
    limit = 1.0 if version == 1 else 100.0
    return {
        "zones": [["z1", "Zone z1"], ["z-old", "Old zone"]],
        "points": [
            json.dumps([start, 0.5, False, limit, 0.0, 1, [0, 1, 1, 0], 0]),
            json.dumps([start + 600, 1.5, True, limit, 0.0, 1, [0, 3, 1, 1], 1200]),
            json.dumps([start + 4000, 0.0, False, limit, 0.0, 0, [0, 0], None]),
        ],
        "gaps": [[start + 2000, start + 2600]],
        "last_seen": start + 9000,
    }


@pytest.mark.parametrize("version", [1, 2])
@pytest.mark.parametrize("kind", ["older", "record", "empty", "none", "list", "text", "number"])
async def test_an_older_record_starts_the_chart_again_without_a_fault(
    house: House,
    ask: Asker,
    hass_storage: dict[str, Any],
    caplog: pytest.LogCaptureFixture,
    version: int,
    kind: str,
) -> None:
    """A file of an earlier version holds another measure: nothing of it is shown, no warning is
    logged, and the next file is of the new version."""
    data: Any = {
        "older": older_file(NOW_TS, version),
        "record": to_data(record_of_the_past(NOW_TS)),
        "empty": {},
        "none": None,
        "list": [],
        "text": "old",
        "number": 7,
    }[kind]
    seeded(hass_storage, data, version=version)
    runtime = await running(house)
    assert runtime.command is True
    answer = await ask()
    assert_whole_answer(answer)
    assert [zone["id"] for zone in answer["zones"]] == ["z1"]
    assert min(row[0] for row in answer["points"]) == int(NOW_TS)
    assert answer["gaps"] == []
    assert hass_storage[KEY]["version"] == 3
    assert warned(caplog) == []
    assert not [r for r in caplog.records if r.levelno >= logging.ERROR]


async def test_rows_of_the_former_shape_in_a_current_file_are_not_shown(
    house: House, ask: Asker, hass_storage: dict[str, Any]
) -> None:
    """Negative: eight values where a row has seven is a damaged row, never read as watts."""
    seeded(hass_storage, older_file(NOW_TS, 2))
    await running(house)
    answer = await ask()
    assert_whole_answer(answer)
    assert [zone["id"] for zone in answer["zones"]] == ["z1"]
    assert min(row[0] for row in answer["points"]) == int(NOW_TS)


async def test_a_store_that_cannot_be_read_starts_again_with_a_message(
    house: House, ask: Asker, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    original = Store.async_load

    async def load(self: Store[Any]) -> Any:
        if self.key == KEY:
            raise OSError("disk unreadable")
        return await original(self)

    with patch.object(Store, "async_load", load):
        runtime = await running(house)
    assert runtime.command is True
    assert house.boiler.is_on is True
    assert_whole_answer(await ask())
    assert warned(caplog)


async def test_a_huge_store_is_read_within_the_caps(
    house: House, ask: Asker, hass_storage: dict[str, Any]
) -> None:
    start = int(NOW_TS) - 3 * 3600
    rows = [json.dumps([start + n, 1.0, None, None, n % 2 == 0, 1, []]) for n in range(10_000)]
    data = {
        "last_seen": start + 9_999,
        "zones": [[f"z-{n}", "t"] for n in range(5_000)],
        "points": rows,
        "gaps": [[start + n, start + n + 1] for n in range(5_000)],
    }
    seeded(hass_storage, data)
    runtime = await running(house)
    assert runtime.command is True
    answer = await ask()
    assert_whole_answer(answer)
    assert len(answer["points"]) <= 3000
    assert len(answer["gaps"]) <= 301


async def test_a_store_from_the_future_does_not_put_points_or_gaps_in_the_future(
    house: House, ask: Asker, hass_storage: dict[str, Any]
) -> None:
    """The clock is behind the file (it went back, or the file came from another machine)."""
    future = record_of_the_past(NOW_TS + 6 * 3600, minutes_ago=60)
    seeded(hass_storage, to_data(future))
    await running(house)
    answer = await ask()
    assert_whole_answer(answer)
    assert all(row[0] <= answer["to"] for row in answer["points"])
    assert all(end <= answer["to"] for _start, end in answer["gaps"])
    assert the_last(answer)["call"] is True


async def test_a_removed_entry_takes_its_file_and_an_unloaded_one_keeps_it(
    house: House, hass_storage: dict[str, Any]
) -> None:
    await running(house)
    await house.hass.config_entries.async_unload(house.entry.entry_id)
    await house.hass.async_block_till_done()
    assert KEY in hass_storage
    await house.hass.config_entries.async_remove(house.entry.entry_id)
    await house.hass.async_block_till_done()
    assert KEY not in hass_storage
    house.freezer.tick(timedelta(seconds=SAVE_DELAY_S + 1))
    async_fire_time_changed(house.hass, dt_util.utcnow())
    await house.hass.async_block_till_done()
    assert KEY not in hass_storage  # nothing writes it back


async def test_an_entry_removed_while_running_takes_its_file_and_the_command_with_it(
    house: House, ask: Asker, hass_storage: dict[str, Any]
) -> None:
    await running(house)
    await house.advance(SAVE_DELAY_S + 60)
    assert KEY in hass_storage
    await house.hass.config_entries.async_remove(house.entry.entry_id)
    await house.hass.async_block_till_done()
    assert KEY not in hass_storage
    assert HISTORY_KEY not in house.hass.data
    assert (await error_of(ask))["code"] == "not_running"


async def test_removing_one_entry_deletes_only_its_own_file(
    house: House, hass_storage: dict[str, Any]
) -> None:
    other_key = f"{DOMAIN}.other-entry.history"
    seeded(hass_storage, to_data(record_of_the_past(NOW_TS)), key=other_key)
    await running(house)
    await house.hass.config_entries.async_unload(house.entry.entry_id)
    await house.hass.config_entries.async_remove(house.entry.entry_id)
    await house.hass.async_block_till_done()
    assert KEY not in hass_storage
    assert other_key in hass_storage


async def test_a_recorder_stopped_before_it_read_the_store_does_not_write_over_it(
    house: House, hass_storage: dict[str, Any]
) -> None:
    house.add_zone("z1")
    runtime = await house.setup()
    old = to_data(record_of_the_past(NOW_TS))
    recorder = history_module.HistoryRecorder(house.hass, house.entry, runtime)
    seeded(hass_storage, old)
    await (
        recorder.async_stop()
    )  # never started: its record is empty, the file is not its to replace
    assert hass_storage[KEY]["data"] == old
    await recorder.async_stop()  # idempotent
    assert recorder.stopped is True


async def test_a_save_that_fails_at_stop_warns_and_the_stop_goes_on(
    house: House, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    await running(house)
    with patch.object(Store, "async_save", AsyncMock(side_effect=OSError("disk full"))):
        assert await house.hass.config_entries.async_unload(house.entry.entry_id)
    assert warned(caplog)
    assert house.entry.state is ConfigEntryState.NOT_LOADED


async def test_a_delayed_write_that_fails_does_not_disturb_the_next_one(
    house: House, hass_storage: dict[str, Any]
) -> None:
    await running(house)
    original = Store.async_delay_save

    def broken(self: Store[Any], *args: Any, **kwargs: Any) -> Any:
        if self.key == KEY:
            raise RuntimeError("cannot schedule")
        return original(self, *args, **kwargs)

    with patch.object(Store, "async_delay_save", broken):
        await house.advance(180)
        assert house.runtime.command is True
    await house.advance(SAVE_DELAY_S + 60)  # the store works again: the record is written
    assert KEY in hass_storage


# --- a failure of the record never disturbs the boiler's decision ----------------------------


def raising(message: str = "the record broke") -> Callable[..., Any]:
    def fail(*_args: Any, **_kwargs: Any) -> Any:
        raise RuntimeError(message)

    return fail


def break_the_point() -> Any:
    return patch.object(history_module, "house_point", raising())


def break_the_law() -> Any:
    return patch.object(history_module, "observe", raising())


def break_the_clock() -> Any:
    return patch.object(history_module, "dt_util", SimpleNamespace(utcnow=raising()))


def break_the_store() -> Any:
    original = Store.async_delay_save

    def broken(self: Store[Any], *args: Any, **kwargs: Any) -> Any:
        if self.key == KEY:
            raise RuntimeError("cannot schedule")
        return original(self, *args, **kwargs)

    return patch.object(Store, "async_delay_save", broken)


BREAKS = {
    "the point": break_the_point,
    "the law": break_the_law,
    "the clock": break_the_clock,
    "the store": break_the_store,
}


async def test_another_listener_of_the_runtime_that_fails_does_not_stop_the_record_or_the_decision(
    house: House, ask: Asker
) -> None:
    runtime = await running(house)
    runtime.async_add_listener(raising("another listener broke"))
    before = house.recorder.history.last_seen
    await house.advance(120)
    after = house.recorder.history.last_seen
    assert before is not None
    assert after is not None
    assert after > before
    assert runtime.command is True
    assert house.boiler.is_on is True
    assert_whole_answer(await ask())


async def test_a_clock_gone_back_drops_the_future_of_the_record_and_nothing_crashes(
    house: House,
) -> None:
    # (asked by the function: a connection's sign-in does not last a clock put back)
    runtime = await running(house)
    await house.advance(600)
    assert history_module.history_view(house.hass, runtime)["points"] != []
    house.freezer.tick(timedelta(hours=-2))  # the clock was put back two hours
    # asked before the loop has evaluated again: nothing of the future is shown
    answer = history_module.history_view(house.hass, runtime)
    assert_whole_answer(answer)
    assert all(row[0] <= answer["to"] for row in answer["points"])
    assert all(end <= answer["to"] for _start, end in answer["gaps"])
    for fake in house.fakes.values():  # the sensors report again, on the new time
        fake.last_temperature_measure = dt_util.utcnow()
    runtime.async_evaluate()
    await house.hass.async_block_till_done()
    now = dt_util.utcnow().timestamp()
    assert house.recorder.history.last_seen == pytest.approx(now, abs=1)
    assert all(point.at <= now for point in house.recorder.history.points)
    answer = history_module.history_view(house.hass, runtime)
    assert_whole_answer(answer)
    # the zone still asks (its valve timer began again with the clock): known, never "none"
    assert decode(answer)[-1]["zones"]["z1"] in {"full", "full_uncounted"}
    assert house.entry.state is ConfigEntryState.LOADED
    assert runtime.failed is False


@pytest.mark.parametrize("name", BREAKS)
async def test_a_failing_record_never_changes_what_vt_gets_or_what_the_boiler_does(
    house: House, ask: Asker, caplog: pytest.LogCaptureFixture, name: str
) -> None:
    fake = house.add_zone("z1")
    runtime = await house.setup()
    await house.settle()
    assert runtime.command is True
    with BREAKS[name]():
        await house.advance(300)
        # the plugin judges and answers as before, and the boiler's call stands
        assert runtime.failed is False
        assert runtime.command is True
        assert house.boiler.is_on is True
        # the zone stops asking: the answer follows it, the record being broken or not
        fake.on_percent = 0.0
        fake.current_temperature = 21.5
        await house.advance(600)
        assert runtime.command is False
        await house.advance(60)
        assert house.boiler.is_on is False
        # and the chart is still asked: an answer, never an error (the command's own clock is the
        # one that is broken in "the clock": it is asked below)
        if name != "the clock":
            assert_whole_answer(await ask())
    assert_whole_answer(await ask())
    # the plugin is running on
    fake.on_percent = 1.0
    fake.current_temperature = 19.0
    await house.advance(600)
    assert runtime.command is True
    assert house.boiler.is_on is True


@pytest.mark.parametrize("name", ["the point", "the law", "the clock", "the store"])
async def test_a_failing_record_says_so_without_flooding_the_log_and_recovers(
    house: House, ask: Asker, caplog: pytest.LogCaptureFixture, name: str
) -> None:
    await running(house)
    caplog.set_level(logging.DEBUG)
    with BREAKS[name]():
        await house.advance(600)  # twenty evaluations
    assert 1 <= len(warned(caplog)) <= 3
    assert not [r for r in caplog.records if r.levelno >= logging.ERROR]
    before = house.recorder.history.last_seen
    await house.advance(120)
    after = house.recorder.history.last_seen
    assert before is not None
    assert after is not None
    assert after > before  # recording is back
    answer = await ask()
    assert_whole_answer(answer)
    if name in {"the point", "the law", "the clock"}:
        # what was not seen is a gap in the chart, never a stretch of what it was before
        assert len(answer["gaps"]) >= 1


async def test_a_recorder_that_cannot_even_be_made_leaves_the_plugin_running(
    house: House, ask: Asker, caplog: pytest.LogCaptureFixture
) -> None:
    house.add_zone("z1")
    with patch.object(history_module.HistoryRecorder, "__init__", raising()):
        runtime = await house.setup()
        await house.settle()
    assert house.entry.state is ConfigEntryState.LOADED
    assert runtime.command is True
    assert house.boiler.is_on is True
    assert HISTORY_KEY not in house.hass.data
    assert warned(caplog)


async def test_a_recorder_that_cannot_start_leaves_the_plugin_running_and_the_chart_empty(
    house: House, ask: Asker
) -> None:
    house.add_zone("z1")
    with patch.object(history_module.HistoryRecorder, "_async_load", raising()):
        runtime = await house.setup()
        await house.settle()
    assert runtime.command is True
    assert house.boiler.is_on is True
    answer = await ask()  # the command was registered before the failure, or answers not at all
    assert_whole_answer(answer)
    assert answer["points"] == []


async def test_a_failing_clock_in_the_command_is_an_error_for_the_chart_not_for_the_plugin(
    house: House, ask: Asker
) -> None:
    runtime = await running(house)
    with patch.object(history_module, "dt_util", SimpleNamespace(utcnow=raising())):
        reply = await ask.message()
    assert reply["success"] is False
    assert reply["error"]["message"]
    assert runtime.command is True
    assert house.boiler.is_on is True
    assert_whole_answer(await ask())  # the next question is answered


# --- the command: read only, no argument, not running ------------------------------------------


async def test_asking_changes_nothing_a_hundred_times(house: House, ask: Asker) -> None:
    runtime = await running(house)
    snapshot = runtime.snapshot
    calls: list[Event] = []

    @callback
    def record(event: Event) -> None:
        calls.append(event)

    house.hass.bus.async_listen(EVENT_CALL_SERVICE, record)
    states = {s.entity_id: (s.state, dict(s.attributes)) for s in house.hass.states.async_all()}
    commands = list(house.boiler.commands)
    stored = json.dumps(to_data(house.recorder.history), sort_keys=True)
    first = await ask()
    for _ in range(100):
        assert await ask() == first
    assert runtime.snapshot is snapshot  # never evaluates
    assert calls == []
    assert house.boiler.commands == commands
    assert json.dumps(to_data(house.recorder.history), sort_keys=True) == stored
    assert {
        s.entity_id: (s.state, dict(s.attributes)) for s in house.hass.states.async_all()
    } == states


async def test_a_signed_in_user_who_is_not_an_administrator_may_ask(
    house: House, ask: Asker, hass_read_only_access_token: str
) -> None:
    await running(house)
    ask.token = hass_read_only_access_token
    answer = await ask()
    assert_whole_answer(answer)
    assert the_last(answer)["call"] is True


@pytest.mark.parametrize(
    "extra",
    [
        {"hours": 48},
        {"from": 0},
        {"to": 10**12},
        {"zone": "z1"},
        {"limit": 5},
        {"entity_id": "climate.x"},
        {"hours": None},
        {"from": "yesterday", "to": [1]},
    ],
    ids=lambda extra: next(iter(extra)),
)
async def test_an_argument_is_refused_and_the_answer_after_it_is_the_same(
    house: House, ask: Asker, extra: dict[str, Any]
) -> None:
    await running(house)
    before = await ask()
    error = await error_of(ask, **extra)
    assert error["code"] == "invalid_format"
    assert await ask() == before  # the window is 24 hours, whatever is asked


async def test_with_no_entry_at_all_the_answer_is_not_running(house: House, ask: Asker) -> None:
    await house.hass.config_entries.async_remove(house.entry.entry_id)
    history_module.async_register(house.hass)
    assert house.hass.config_entries.async_entries(DOMAIN) == []
    assert (await error_of(ask))["code"] == "not_running"


async def test_an_entry_that_is_not_loaded_is_not_running(house: House, ask: Asker) -> None:
    history_module.async_register(house.hass)
    assert house.entry.state is ConfigEntryState.NOT_LOADED
    assert (await error_of(ask))["code"] == "not_running"


async def test_an_entry_that_failed_to_set_up_is_not_running(house: House, ask: Asker) -> None:
    house.add_zone("z1")
    history_module.async_register(house.hass)
    with patch(
        "custom_components.vtherm_zone_boiler_demand.issues.IssueWatcher.async_start",
        side_effect=RuntimeError("the watcher broke"),
    ):
        assert not await house.hass.config_entries.async_setup(house.entry.entry_id)
        await house.hass.async_block_till_done()
    assert house.entry.state is ConfigEntryState.SETUP_ERROR
    assert (await error_of(ask))["code"] == "not_running"


async def test_an_unloaded_entry_is_not_running_and_the_next_setup_answers_again(
    house: House, ask: Asker
) -> None:
    await running(house)
    assert_whole_answer(await ask())
    assert await house.hass.config_entries.async_unload(house.entry.entry_id)
    await house.hass.async_block_till_done()
    assert (await error_of(ask))["code"] == "not_running"
    assert await house.hass.config_entries.async_setup(house.entry.entry_id)
    await house.hass.async_block_till_done(wait_background_tasks=True)
    await house.advance(60)
    assert_whole_answer(await ask())


async def test_a_loaded_entry_whose_runtime_has_stopped_is_not_running(
    house: House, ask: Asker
) -> None:
    runtime = await running(house)
    await runtime.async_stop()
    assert house.entry.state is ConfigEntryState.LOADED
    assert (await error_of(ask))["code"] == "not_running"


async def test_a_second_entry_that_is_not_running_does_not_hide_the_first(
    house: House, ask: Asker
) -> None:
    chosen = {"zones": {"z1": {"way": "temperature"}}}
    other = MockConfigEntry(domain=DOMAIN, data={}, entry_id="other-entry", options=chosen)
    other.add_to_hass(house.hass)
    await running(house)
    answer = await ask()
    assert [zone["id"] for zone in answer["zones"]] == ["z1"]
    assert the_last(answer)["call"] is True
    assert store_key("other-entry") != KEY


async def test_the_command_is_registered_once_however_often_the_entry_is_set_up(
    house: House, ask: Asker
) -> None:
    await running(house)
    for _ in range(3):
        assert await house.hass.config_entries.async_unload(house.entry.entry_id)
        assert await house.hass.config_entries.async_setup(house.entry.entry_id)
        await house.hass.async_block_till_done(wait_background_tasks=True)
    await house.advance(60)
    assert_whole_answer(await ask())


async def test_the_function_and_the_command_give_the_same_answer(house: House, ask: Asker) -> None:
    runtime = await running(house)
    assert history_module.history_view(house.hass, runtime) == await ask()


async def test_the_view_with_no_recorder_is_an_empty_record_with_every_key(house: House) -> None:
    runtime = await running(house)
    house.hass.data.pop(HISTORY_KEY)
    view = history_module.history_view(house.hass, runtime)
    assert set(view) == ANSWER_KEYS
    assert (view["points"], view["zones"], view["gaps"]) == ([], [], [])
