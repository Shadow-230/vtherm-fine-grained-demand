"""The "Heat unavailable" sensor beside VT's central boiler: ``HeatWatch`` and its entity.

Written from plan K (§3, §5, §9), not from the code. VT is stood in for by ``tests/vt_fakes.py``
(the real ``vtherm_api`` API with a fake central boiler that asks the registered decider and sends
its commands); the plugin's runtime runs on the test's own clock (``FakeClock``, moved with the
frozen wall clock), the watch is the real one; the entry-level tests set the plugin up through Home
Assistant. The pump is a test ``input_boolean``. Generic names only.

What is asserted is always what the sensor shows (``unavailable`` and ``reason``) and what VT does:
the sensor never changes a command, a request or a decision, and a pump that cannot be read, a VT
that cannot ask or a watch that cannot start leave the plugin controlling as before.
"""

from __future__ import annotations

import logging
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any
from unittest.mock import patch

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import Event, HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir

from custom_components.vtherm_zone_boiler_demand import heat as heat_module
from custom_components.vtherm_zone_boiler_demand import runtime as runtime_module
from custom_components.vtherm_zone_boiler_demand.const import DOMAIN
from custom_components.vtherm_zone_boiler_demand.core.heat import HeatReason, Pump
from custom_components.vtherm_zone_boiler_demand.core.params import HeatParams
from custom_components.vtherm_zone_boiler_demand.heat import (
    HEAT_KEY,
    HeatWatch,
    own_entities,
    pump_reading,
)
from custom_components.vtherm_zone_boiler_demand.options import Settings
from custom_components.vtherm_zone_boiler_demand.runtime import ControlState, ZbdRuntime
from custom_components.vtherm_zone_boiler_demand.vt_boundary import DeciderStatus, VtAsk
from tests.test_entities import SETTLED_S, Site
from tests.test_runtime import NO_ASK, Home, requests, want
from tests.test_runtime import flip as flip_command
from tests.vt_fakes import (
    ACTIVATE_KEY,
    OtherDecider,
    central_infos,
    reset_vtherm_api_class,
)

PUMP = "input_boolean.test_pump"
MINUTES_S = 47.0
"""The overrun these tests use: not a multiple of the loop's 30 s tick, so its end is the watch's
own moment and no evaluation falls on it."""
ON, OFF = True, False
BOILER_ON = HeatReason.BOILER_ON
OVERRUN = HeatReason.OVERRUN
MINUTES_OVER = HeatReason.MINUTES_OVER
PUMP_RUNNING = HeatReason.PUMP_RUNNING
PUMP_STOPPED = HeatReason.PUMP_STOPPED
NOT_KNOWN = HeatReason.NOT_KNOWN


@pytest.fixture(autouse=True)
def _fresh_vt_api_class() -> Any:
    reset_vtherm_api_class()
    yield
    reset_vtherm_api_class()


@pytest.fixture
async def home(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> Any:
    freezer.move_to("2026-12-18 12:00:00+00:00")
    house = Home(hass, freezer)
    yield house
    await house.stop()


@pytest.fixture
async def site(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> Site:
    freezer.move_to("2026-12-18 12:00:00+00:00")
    return Site(hass, freezer)


async def flip(home: Home, runtime: ZbdRuntime, heat: bool) -> float:
    """``flip`` of the runtime's tests, and the turn in which the watch hears VT's question."""
    moment = await flip_command(home, runtime, heat)
    await home.hass.async_block_till_done()
    return moment


# --- the rig ------------------------------------------------------------------------------------


@dataclass
class Rig:
    home: Home
    runtime: ZbdRuntime
    watch: HeatWatch
    asks: list[VtAsk]
    """Every question of VT the runtime heard, in order."""

    def shown(self) -> tuple[bool | None, HeatReason]:
        return (self.watch.unavailable, self.watch.reason)

    @property
    def now(self) -> float:
        return self.home.clock.now

    def stops(self) -> list[VtAsk]:
        """The questions that found the boiler on and were answered "no heat"."""
        return [a for a in self.asks if a.answer is False and a.boiler_on is True]

    def starts(self) -> list[VtAsk]:
        """The questions that found the boiler off and were answered "heat"."""
        return [a for a in self.asks if a.answer is True and a.boiler_on is False]


def heat_settings(minutes: float = MINUTES_S, pump: str | None = None) -> Settings:
    return Settings(heat=HeatParams(overrun_s=minutes, pump_entity_id=pump))


async def rig(
    home: Home,
    *,
    heating: bool = True,
    minutes: float = MINUTES_S,
    pump: str | None = None,
    pump_state: str | None = "on",
    started: bool = True,
    settled: float = SETTLED_S,
) -> Rig:
    """One zone, VT asking the plugin, the watch started before the decider (as the setup does):
    settled, with the boiler on (``heating``) or off."""
    home.vt()
    home.add_zone("z1", **({} if heating else NO_ASK))
    home.link("z1")
    if pump is not None and pump_state is not None:
        home.hass.states.async_set(pump, pump_state)
    runtime = home.make(heat_settings(minutes, pump))
    await runtime.async_start()
    asks: list[VtAsk] = []
    assert runtime.async_add_ask_listener(asks.append) is not None
    watch = HeatWatch(home.hass, runtime)
    home.cleanups.append(watch.async_stop)
    if started:
        watch.async_start()
    runtime.start_decider()
    await home.hass.async_block_till_done()
    await home.advance(settled)
    return Rig(home, runtime, watch, asks)


async def to(r: Rig, moment: float, step: float = 1.0) -> None:
    """Move the clock on to ``moment`` (never back), ``step`` seconds at a time."""
    left = moment - r.now
    assert left >= 0, (moment, r.now)
    if left:
        await r.home.advance(left, step=step)


async def sampled(r: Rig, seconds: float, step: float = 5.0) -> list[tuple[float, bool | None]]:
    """The sensor after each step of ``seconds`` in all."""
    out: list[tuple[float, bool | None]] = []
    left = seconds
    while left > 0:
        part = min(step, left)
        await r.home.advance(part, step=part)
        await r.home.hass.async_block_till_done()  # the watch hears VT's question a turn later
        out.append((r.now, r.watch.unavailable))
        left -= part
    return out


@contextmanager
def counting_evaluations() -> Any:
    """Count the plugin's evaluations (each reads VT's central configuration)."""
    with patch.object(runtime_module, "read_central", wraps=runtime_module.read_central) as read:
        yield read


# --- a full cycle -------------------------------------------------------------------------------


async def test_a_full_cycle_without_a_pump(home: Home) -> None:
    r = await rig(home)
    assert home.boiler.is_on is True
    assert r.shown() == (OFF, BOILER_ON)
    assert r.watch.pump is Pump.NOT_SET
    await flip(home, r.runtime, False)
    assert home.boiler.is_on is False
    stop = r.stops()[0]
    assert r.shown() == (OFF, OVERRUN)  # the water still heats
    due = stop.at + MINUTES_S
    await to(r, due - 1)
    assert r.shown() == (OFF, OVERRUN)
    with counting_evaluations() as read:
        await to(r, due)
    assert read.call_count == 0  # the due minute is the watch's own: no evaluation woke it
    assert r.shown() == (ON, MINUTES_OVER)
    await home.advance(600)
    assert r.shown() == (ON, MINUTES_OVER)


async def test_the_sensor_follows_vts_start_in_the_next_turn_without_an_evaluation(
    home: Home,
) -> None:
    r = await rig(home, heating=False)
    await home.advance(MINUTES_S + 60)
    assert r.shown() == (ON, MINUTES_OVER)
    home.boiler.starting = True  # VT accepts requests and does not ask
    want(home, True)
    for _ in range(40):
        await home.advance(30)
        if r.runtime.command is True:
            break
    assert r.runtime.command is True
    assert home.boiler.is_on is False
    assert r.shown() == (ON, MINUTES_OVER)  # nothing is known of VT's decision yet
    with counting_evaluations() as read:
        home.boiler.finish_starting()
        await home.hass.async_block_till_done()
    assert read.call_count == 0
    assert home.boiler.is_on is True
    assert r.shown() == (OFF, BOILER_ON)


async def test_a_full_cycle_with_a_pump(home: Home) -> None:
    r = await rig(home, pump=PUMP)
    assert r.watch.pump is Pump.RUNNING
    assert r.shown() == (OFF, BOILER_ON)
    await flip(home, r.runtime, False)
    assert r.shown() == (OFF, PUMP_RUNNING)
    await home.advance(MINUTES_S * 3, step=5)  # the minutes pass; the pump still runs
    assert r.shown() == (OFF, PUMP_RUNNING)
    home.hass.states.async_set(PUMP, "off")
    await home.hass.async_block_till_done()
    stopped = r.now
    assert r.watch.pump is Pump.STOPPED
    assert r.shown() == (OFF, OVERRUN)
    await to(r, stopped + 59)
    assert r.shown() == (OFF, OVERRUN)
    await to(r, stopped + 60)
    assert r.shown() == (ON, PUMP_STOPPED)
    home.hass.states.async_set(PUMP, "on")  # the pump comes back: the heat has ended all the same
    await home.hass.async_block_till_done()
    await home.advance(300)
    assert r.shown() == (ON, PUMP_STOPPED)


async def test_a_stop_of_the_pump_shorter_than_a_minute_counts_for_nothing(home: Home) -> None:
    r = await rig(home, pump=PUMP)
    await flip(home, r.runtime, False)
    home.hass.states.async_set(PUMP, "off")
    await home.hass.async_block_till_done()
    await home.advance(30)
    home.hass.states.async_set(PUMP, "on")
    await home.hass.async_block_till_done()
    await home.advance(300, step=10)
    assert r.shown() == (OFF, PUMP_RUNNING)


async def test_the_pump_stopped_before_the_boiler_stops_leaves_the_minutes(home: Home) -> None:
    r = await rig(home, pump=PUMP)
    home.hass.states.async_set(PUMP, "off")  # it stood still when VT stops the boiler
    await home.hass.async_block_till_done()
    await home.advance(30)
    await flip(home, r.runtime, False)
    stop = r.stops()[0]
    assert r.shown() == (OFF, OVERRUN)
    await to(r, stop.at + MINUTES_S - 1)
    assert r.shown() == (OFF, OVERRUN)
    await to(r, stop.at + MINUTES_S)
    assert r.shown() == (ON, MINUTES_OVER)


# --- VT's activation delay ----------------------------------------------------------------------


async def test_with_an_activation_delay_the_sensor_goes_off_when_the_start_goes_out(
    home: Home,
) -> None:
    r = await rig(home, heating=False)
    await home.advance(MINUTES_S + 60)
    assert r.shown() == (ON, MINUTES_OVER)
    home.valve_time(60)
    await home.advance(30)  # the delay is read at the next evaluation
    assert r.runtime.vt_delay_s == 60.0
    want(home, True)
    for _ in range(40):
        await home.advance(30)
        if r.starts():
            break
    start = r.starts()[0]
    assert home.boiler.pending_start is True
    assert r.shown() == (ON, MINUTES_OVER)  # VT has not started the boiler yet
    await to(r, start.at + 59)
    assert r.shown() == (ON, MINUTES_OVER)
    await to(r, start.at + 60)
    assert home.boiler.is_on is True
    assert r.shown() == (OFF, BOILER_ON)
    await home.advance(30)
    # VT asked as its delay ended, and once more for the plugin to know that the boiler runs
    assert [ask.boiler_on for ask in r.asks if ask.at >= start.at + 60] == [False, True]
    assert r.shown() == (OFF, BOILER_ON)


async def test_without_a_delay_the_start_turns_the_sensor_off_at_once(home: Home) -> None:
    r = await rig(home, heating=False)
    await home.advance(MINUTES_S + 60)
    assert r.shown() == (ON, MINUTES_OVER)
    assert r.runtime.vt_delay_s == 0.0
    want(home, True)
    for _ in range(40):
        await home.advance(30)
        if r.starts():
            break
    assert home.boiler.is_on is True
    assert r.shown() == (OFF, BOILER_ON)


# --- a command that fails ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("minutes", "goes_on"),
    [(0.0, True), (60.0, True), (300.0, False)],
    ids=["0-min", "1-min", "5-min"],
)
async def test_a_stop_that_never_goes_out_is_on_at_most_before_the_second_question(
    home: Home, minutes: float, goes_on: bool
) -> None:
    """§4.3 b and c, through the real requests of the runtime: the command fails at the call, VT is
    asked again, and the second question shows that the boiler is still on. The sensor is on at
    most once, before that question, and never after it."""
    r = await rig(home, minutes=minutes)
    home.boiler.fail_command = "call"
    await flip(home, r.runtime, False)
    assert home.boiler.is_on is True
    at_first = r.shown()[0]
    seen = await sampled(r, 600)
    assert len(r.stops()) >= 2
    first, second = r.stops()[0], r.stops()[1]
    assert first.at < second.at
    on = [at for at, value in seen if value is True]
    assert (at_first is True or bool(on)) is goes_on
    assert all(at < second.at for at in on)
    assert all(value is False for at, value in seen if at >= second.at)
    assert r.shown() == (OFF, BOILER_ON)
    assert home.boiler.is_on is True


async def test_a_stop_that_goes_out_late_counts_from_the_question_that_found_it_off(
    home: Home,
) -> None:
    r = await rig(home, minutes=60.0)
    home.boiler.fail_command = "call"
    await flip(home, r.runtime, False)
    await home.advance(300, step=10)
    assert r.shown() == (OFF, BOILER_ON)
    home.boiler.fail_command = None
    late: list[VtAsk] = []
    for _ in range(40):
        await home.advance(30)
        await home.hass.async_block_till_done()
        late = [a for a in r.asks if a.answer is False and a.boiler_on is False]
        if late:
            break
    assert home.boiler.is_on is False
    assert late
    found = late[0]
    assert r.now - found.at < 30
    assert r.shown() == (OFF, OVERRUN)  # a new count from that question
    await to(r, found.at + 59)
    assert r.shown() == (OFF, OVERRUN)
    await to(r, found.at + 60)
    assert r.shown() == (ON, MINUTES_OVER)


async def test_a_start_that_never_goes_out_turns_the_sensor_off_once_and_back_on(
    home: Home,
) -> None:
    """§4.3 f, through the real requests: the start's command fails at the call; the next question
    finds the boiler still off a minute after the start was assumed."""
    r = await rig(home, heating=False)
    await home.advance(MINUTES_S + 60)
    assert r.shown() == (ON, MINUTES_OVER)
    home.boiler.fail_command = "call"
    want(home, True)
    for _ in range(40):
        await home.advance(30)
        if r.starts():
            break
    first = r.starts()[0]
    assert home.boiler.is_on is False
    seen = await sampled(r, 600)
    values = [value for _, value in seen]
    runs = [value for index, value in enumerate(values) if index == 0 or value != values[index - 1]]
    assert runs[-1] is True
    assert (
        runs.count(False) <= 1
    )  # one "off" spell at most (the start assumed), then the old verdict
    assert len(r.starts()) >= 2
    assert r.shown() == (ON, MINUTES_OVER)
    assert first.at < r.starts()[1].at


# --- the pump that cannot be read --------------------------------------------------------------


@pytest.mark.parametrize("bad", ["unavailable", "unknown", "idle", "removed"], ids=str)
async def test_a_pump_that_cannot_be_read_leaves_the_minutes_and_no_repair(
    home: Home, bad: str
) -> None:
    r = await rig(home, pump=PUMP)
    if bad == "removed":
        home.hass.states.async_remove(PUMP)
    else:
        home.hass.states.async_set(PUMP, bad)
    await home.hass.async_block_till_done()
    await home.advance(150)  # past the two minutes: the pump no longer decides
    assert r.watch.pump is Pump.UNREADABLE
    await flip(home, r.runtime, False)
    stop = r.stops()[0]
    assert r.watch.pump is Pump.UNREADABLE
    assert r.shown() == (OFF, OVERRUN)
    await to(r, stop.at + MINUTES_S)
    assert r.shown() == (ON, MINUTES_OVER)
    assert not ir.async_get(home.hass).issues
    assert r.runtime.failed is False


async def test_a_pump_that_comes_back_on_within_the_hour_turns_the_sensor_off_again(
    home: Home,
) -> None:
    r = await rig(home, pump=PUMP)
    home.hass.states.async_set(PUMP, "unavailable")
    await home.hass.async_block_till_done()
    await home.advance(150)
    await flip(home, r.runtime, False)
    await home.advance(MINUTES_S + 30)
    assert r.shown() == (ON, MINUTES_OVER)
    home.hass.states.async_set(PUMP, "on")
    await home.hass.async_block_till_done()
    assert r.watch.pump is Pump.RUNNING
    assert r.shown() == (OFF, PUMP_RUNNING)


async def test_a_renamed_pump_is_the_removed_one_until_it_is_chosen_again(home: Home) -> None:
    r = await rig(home, pump=PUMP)
    home.hass.states.async_remove(PUMP)
    home.hass.states.async_set("input_boolean.test_pump_new_name", "on")
    await home.hass.async_block_till_done()
    await home.advance(150)
    assert r.watch.pump is Pump.UNREADABLE
    await flip(home, r.runtime, False)
    stop = r.stops()[0]
    await to(r, stop.at + MINUTES_S)
    assert r.shown() == (ON, MINUTES_OVER)
    assert not ir.async_get(home.hass).issues


async def test_pump_reading_of_what_the_state_says(hass: HomeAssistant) -> None:
    assert pump_reading(hass, None) is Pump.NOT_SET
    hass.states.async_set(PUMP, "on")
    assert pump_reading(hass, PUMP) is Pump.RUNNING
    hass.states.async_set(PUMP, "off")
    assert pump_reading(hass, PUMP) is Pump.STOPPED
    for other in ("unavailable", "unknown", "idle", "ON", "1", "", "heat"):
        hass.states.async_set(PUMP, other)
        assert pump_reading(hass, PUMP) is Pump.UNREADABLE, other
    assert pump_reading(hass, "input_boolean.test_missing") is Pump.UNREADABLE


@pytest.mark.parametrize("entity_id", ["", "not an id", "input_boolean.", 5, ["x"]], ids=repr)
async def test_pump_reading_of_an_id_that_is_no_entity_never_raises(
    hass: HomeAssistant, entity_id: Any
) -> None:
    assert pump_reading(hass, entity_id) in (Pump.NOT_SET, Pump.UNREADABLE)


async def test_pump_reading_survives_a_state_machine_that_raises(hass: HomeAssistant) -> None:
    with patch.object(type(hass.states), "get", side_effect=RuntimeError("boom")):
        assert pump_reading(hass, PUMP) is Pump.UNREADABLE


# --- the pump set, changed and removed while the plugin runs ----------------------------------


@pytest.mark.parametrize("phase", ["heating", "count"], ids=str)
async def test_the_pump_set_changed_and_removed_live_in_each_phase(home: Home, phase: str) -> None:
    r = await rig(home)
    home.hass.states.async_set(PUMP, "on")
    other = "binary_sensor.test_other_pump"
    home.hass.states.async_set(other, "off")
    if phase == "count":
        await flip(home, r.runtime, False)
    assert r.watch.pump is Pump.NOT_SET

    r.runtime.apply_settings(home.chosen(heat_settings(MINUTES_S, PUMP)))
    await home.advance(30)
    assert r.watch.pump is Pump.RUNNING
    r.runtime.apply_settings(home.chosen(heat_settings(MINUTES_S, other)))
    await home.advance(30)
    assert r.watch.pump is Pump.STOPPED
    home.hass.states.async_set(PUMP, "off")  # the old one no longer matters
    await home.hass.async_block_till_done()
    assert r.watch.pump is Pump.STOPPED
    r.runtime.apply_settings(home.chosen(heat_settings(MINUTES_S, None)))
    await home.advance(30)
    assert r.watch.pump is Pump.NOT_SET
    assert r.runtime.command is (phase == "heating")  # the settings of the sensor change no answer
    assert home.boiler.is_on is (phase == "heating")
    assert r.runtime.failed is False


async def test_a_pump_chosen_in_the_middle_of_the_count_starts_with_its_present_reading(
    home: Home,
) -> None:
    r = await rig(home)
    await flip(home, r.runtime, False)
    stop = r.stops()[0]
    home.hass.states.async_set(PUMP, "on")
    r.runtime.apply_settings(home.chosen(heat_settings(MINUTES_S, PUMP)))
    await home.advance(30)
    assert r.watch.pump is Pump.RUNNING
    # seen running inside the count (before its limit): from now on the pump decides
    await to(r, stop.at + MINUTES_S + 1)
    assert r.shown() == (OFF, PUMP_RUNNING)
    assert not ir.async_get(home.hass).issues


async def test_raising_the_minutes_does_not_turn_the_sensor_off_once_it_is_on(home: Home) -> None:
    r = await rig(home)
    await flip(home, r.runtime, False)
    await home.advance(MINUTES_S + 30)
    assert r.shown() == (ON, MINUTES_OVER)
    r.runtime.apply_settings(home.chosen(heat_settings(3000.0)))
    await home.advance(60)
    assert r.shown() == (ON, MINUTES_OVER)


async def test_new_minutes_count_from_the_same_switching_off(home: Home) -> None:
    r = await rig(home)
    await flip(home, r.runtime, False)
    stop = r.stops()[0]
    r.runtime.apply_settings(home.chosen(heat_settings(200.0)))
    await home.advance(30)
    assert r.shown() == (OFF, OVERRUN)
    await to(r, stop.at + 199)
    assert r.shown() == (OFF, OVERRUN)
    await to(r, stop.at + 200)
    assert r.shown() == (ON, MINUTES_OVER)


# --- VT as it may be ----------------------------------------------------------------------------


async def test_a_vt_that_cannot_ask_leaves_the_sensor_unknown(home: Home) -> None:
    api = home.vt()
    api.supported = False
    home.add_zone("z1")
    home.link("z1")
    runtime = home.make(heat_settings())
    await runtime.async_start()
    watch = HeatWatch(home.hass, runtime)
    home.cleanups.append(watch.async_stop)
    watch.async_start()
    runtime.start_decider()
    await home.advance(300)
    assert runtime.control.status is DeciderStatus.UNSUPPORTED
    assert (watch.unavailable, watch.reason) == (None, NOT_KNOWN)


async def test_another_decider_leaves_the_sensor_unknown(home: Home) -> None:
    api = home.vt()
    api.register_central_boiler_decider(OtherDecider(True))
    home.add_zone("z1")
    home.link("z1")
    runtime = home.make(heat_settings())
    await runtime.async_start()
    watch = HeatWatch(home.hass, runtime)
    home.cleanups.append(watch.async_stop)
    watch.async_start()
    runtime.start_decider()
    await home.advance(300)
    assert runtime.control.status is DeciderStatus.TAKEN
    assert (watch.unavailable, watch.reason) == (None, NOT_KNOWN)


async def test_vt_before_it_is_loaded_leaves_the_sensor_unknown(home: Home) -> None:
    runtime = home.make(heat_settings())
    await runtime.async_start()
    watch = HeatWatch(home.hass, runtime)
    home.cleanups.append(watch.async_stop)
    watch.async_start()
    runtime.start_decider()
    await home.advance(120)
    assert runtime.control.status is DeciderStatus.WAITING
    assert (watch.unavailable, watch.reason) == (None, NOT_KNOWN)


async def test_vt_that_stops_asking_leaves_the_sensor_unknown_and_it_returns_when_vt_asks(
    home: Home,
) -> None:
    r = await rig(home)
    assert r.shown() == (OFF, BOILER_ON)
    home.boiler.starting = True  # VT takes requests and does not ask
    want(home, False)
    await home.advance(300)
    assert r.runtime.command is False
    assert r.runtime.control.state is ControlState.WAITING
    assert r.shown() == (None, NOT_KNOWN)
    home.boiler.finish_starting()  # VT asks again: the boiler is stopped
    await home.hass.async_block_till_done()
    assert r.runtime.control.state is ControlState.ACTIVE
    assert home.boiler.is_on is False
    assert r.shown() == (OFF, OVERRUN)  # a new count, from this question


@pytest.mark.parametrize("which", ["activate", "both"], ids=str)
async def test_a_command_missing_from_vts_central_boiler_leaves_the_sensor_unknown(
    home: Home, which: str
) -> None:
    r = await rig(home)
    assert r.shown() == (OFF, BOILER_ON)
    home.boiler.has_activate = False
    if which == "both":
        home.boiler.has_deactivate = False
        home.infos(**central_infos(activate="", deactivate=""))
    else:
        home.infos(**{ACTIVATE_KEY: ""})
    await home.advance(60)
    assert r.shown() == (None, NOT_KNOWN)
    assert r.runtime.failed is False
    home.boiler.has_activate = True
    home.boiler.has_deactivate = True
    home.infos(**central_infos())
    await home.advance(60)
    assert r.shown()[0] is not True  # nothing wrong is decided; the boiler is still on


@pytest.mark.parametrize("commands_changed", [False, True], ids=["same-commands", "new-commands"])
async def test_vt_reloaded_during_the_count_never_turns_the_sensor_on_sooner(
    home: Home, commands_changed: bool
) -> None:
    r = await rig(home, minutes=300.0)
    await flip(home, r.runtime, False)
    stop = r.stops()[0]
    home.boiler.reload_central()
    await home.advance(60)
    home.boiler.central_loaded(commands_changed=commands_changed)
    await home.hass.async_block_till_done()
    while r.now < stop.at + 295:
        await home.advance(5, step=5)
        assert r.shown()[0] is not True, r.now - stop.at
    await to(r, stop.at + 300)
    assert r.shown() == (ON, MINUTES_OVER)


@pytest.mark.parametrize("commands_changed", [False, True], ids=["same-commands", "new-commands"])
async def test_vt_reloaded_while_the_boiler_heats_keeps_the_sensor_off(
    home: Home, commands_changed: bool
) -> None:
    r = await rig(home)
    home.boiler.reload_central()
    await home.advance(60)
    home.boiler.central_loaded(commands_changed=commands_changed)
    await home.hass.async_block_till_done()
    await home.advance(300, step=10)
    assert r.shown() == (OFF, BOILER_ON)


async def test_a_failed_evaluation_leaves_the_sensor_following_vt(home: Home) -> None:
    """The plugin cannot judge and answers None: VT's thresholds decide; VT stops the boiler and
    the sensor goes on after the minutes, as for any stop."""
    r = await rig(home, minutes=60.0)
    assert r.shown() == (OFF, BOILER_ON)
    with patch.object(runtime_module, "read_central", side_effect=RuntimeError("boom")):
        await home.advance(120)
        assert r.runtime.command is None
        home.boiler.set_thresholds(False)
        await home.hass.async_block_till_done()
        assert home.boiler.is_on is False
        assert r.shown() == (OFF, OVERRUN)
        await home.advance(70, step=5)
    assert r.shown() == (ON, MINUTES_OVER)
    assert r.runtime.stopped is False


# --- a restart and a stop ----------------------------------------------------------------------


async def test_a_watch_started_later_knows_nothing_until_vt_asks_and_counts_from_then(
    home: Home,
) -> None:
    r = await rig(home, minutes=300.0)
    await flip(home, r.runtime, False)
    first_stop = r.stops()[0]
    again = HeatWatch(home.hass, r.runtime)
    home.cleanups.append(again.async_stop)
    assert (again.unavailable, again.reason, again.pump) == (None, NOT_KNOWN, Pump.NOT_SET)
    again.async_start()
    await home.hass.async_block_till_done()
    assert (again.unavailable, again.reason) == (None, NOT_KNOWN)  # nobody has asked since
    await home.advance(100)
    home.boiler.decide()  # VT asks: the boiler is off, no heat
    await home.hass.async_block_till_done()
    assert (again.unavailable, again.reason) == (OFF, OVERRUN)
    # the first question it heard: the runtime's own request may have come before this one
    asked_at = next(ask.at for ask in r.asks if ask.at > first_stop.at)
    await to(r, asked_at + 299)
    assert again.unavailable is False
    assert r.watch.unavailable is True  # the old count ended before
    await to(r, asked_at + 300)
    assert again.unavailable is True


async def test_stopping_the_watch_with_its_timer_pending_leaves_nothing_behind(home: Home) -> None:
    r = await rig(home, minutes=300.0)
    await flip(home, r.runtime, False)
    seen: list[None] = []
    r.watch.async_add_listener(lambda: seen.append(None))
    r.watch.async_stop()
    r.watch.async_stop()  # idempotent
    before = (r.watch.unavailable, r.watch.reason)
    await home.advance(900)
    assert (r.watch.unavailable, r.watch.reason) == before
    assert seen == []


async def test_a_listener_hears_only_changes(home: Home) -> None:
    r = await rig(home, minutes=300.0)
    heard: list[tuple[bool | None, HeatReason]] = []
    r.watch.async_add_listener(lambda: heard.append(r.shown()))
    await home.advance(600)  # twenty evaluations, nothing changes
    assert heard == []
    await flip(home, r.runtime, False)
    await home.advance(400, step=5)
    assert heard
    assert heard[-1] == (ON, MINUTES_OVER)


async def test_a_removed_listener_is_not_called(home: Home) -> None:
    r = await rig(home, minutes=300.0)
    seen: list[None] = []
    remove = r.watch.async_add_listener(lambda: seen.append(None))
    remove()
    remove()
    await flip(home, r.runtime, False)
    await home.advance(400, step=5)
    assert seen == []


async def test_a_listener_that_raises_does_not_stop_the_watch(
    home: Home, caplog: pytest.LogCaptureFixture
) -> None:
    r = await rig(home, minutes=300.0)

    def broken() -> None:
        raise RuntimeError("listener")

    r.watch.async_add_listener(broken)
    with caplog.at_level(logging.DEBUG):
        await flip(home, r.runtime, False)
        await home.advance(400, step=5)
    assert home.boiler.is_on is False  # VT is not touched by it
    assert r.runtime.failed is False
    assert r.runtime.command is False


# --- the sensor changes nothing ----------------------------------------------------------------


async def cycle(r: Rig, flicker: bool) -> dict[str, Any]:
    """One heating cycle; what VT was asked, what it did and what the plugin requested."""
    home = r.home
    before = (
        len(requests(home)),
        len(home.boiler.commands),
        len(home.boiler.trace),
        len(home.boiler.asks),
    )
    want(home, True)
    for _ in range(4):
        await home.advance(30)
    for index in range(6):
        if flicker:
            home.hass.states.async_set(PUMP, "off" if index % 2 else "on")
        await home.advance(30)
    await flip(home, r.runtime, False)
    for index in range(10):
        if flicker:
            home.hass.states.async_set(PUMP, "off" if index % 2 else "on")
        await home.advance(30)
    home.hass.states.async_set(PUMP, "on")
    await home.advance(120)
    return {
        "requests": len(requests(home)) - before[0],
        "commands": home.boiler.commands[before[1] :],
        "trace": home.boiler.trace[before[2] :],
        "answers": [a.answer for a in home.boiler.asks[before[3] :]],
        "asked_is_on": [a.is_on for a in home.boiler.asks[before[3] :]],
    }


@pytest.mark.parametrize("pump", [None, PUMP], ids=["no-pump", "flickering-pump"])
async def test_the_requests_the_commands_and_the_trace_are_the_same_with_the_watch_and_without(
    home: Home, pump: str | None
) -> None:
    r = await rig(home, heating=False, pump=pump, started=False)
    await home.advance(300)
    without = await cycle(r, flicker=False)
    await home.advance(300)
    r.watch.async_start()
    await home.advance(30)
    with_watch = await cycle(r, flicker=pump is not None)
    assert with_watch == without
    assert without["commands"] == [True, False]
    assert without["trace"] == [True, False]
    assert r.runtime.failed is False
    assert home.api is not None
    assert home.api.requested_in_answer == 0


# --- the entry: what happens when the watch cannot start --------------------------------------


async def test_a_watch_that_cannot_start_leaves_the_plugin_controlling_with_no_sensor(
    site: Site, caplog: pytest.LogCaptureFixture
) -> None:
    site.vt()
    site.add_zone("z1", on_percent=1.0)
    with patch.object(HeatWatch, "async_start", side_effect=RuntimeError("boom")):
        entry = await site.setup()
    assert entry.state is ConfigEntryState.LOADED
    site.link("z1")
    await site.advance(SETTLED_S)
    assert HEAT_KEY not in site.hass.data
    assert site.runtime.command is True
    assert site.boiler.is_on is True
    unique_ids = {e.unique_id for e in site.plugin_entries()}
    assert not any(uid.endswith("_heat_unavailable") for uid in unique_ids)
    assert any(
        record.levelno == logging.WARNING and "eat" in record.getMessage()
        for record in caplog.records
    )


async def test_a_watch_that_cannot_be_made_leaves_the_plugin_controlling_with_no_sensor(
    site: Site,
) -> None:
    site.vt()
    site.add_zone("z1", on_percent=1.0)
    with patch(
        "custom_components.vtherm_zone_boiler_demand.HeatWatch",
        side_effect=RuntimeError("boom"),
        create=True,
    ):
        entry = await site.setup()
    assert entry.state is ConfigEntryState.LOADED
    site.link("z1")
    await site.advance(SETTLED_S)
    assert site.runtime.command is True


async def test_unloading_the_entry_stops_the_watch_and_removes_its_key(site: Site) -> None:
    site.vt()
    site.add_zone("z1", on_percent=1.0)
    entry = await site.setup()
    site.link("z1")
    await site.advance(SETTLED_S)
    watch = site.hass.data[HEAT_KEY]
    assert isinstance(watch, HeatWatch)
    assert await site.hass.config_entries.async_unload(entry.entry_id)
    await site.hass.async_block_till_done()
    assert HEAT_KEY not in site.hass.data
    seen: list[None] = []
    watch.async_add_listener(lambda: seen.append(None))
    await site.advance(300)
    assert seen == []


async def test_one_of_the_plugins_own_sensors_stored_as_the_pump_makes_no_loop(site: Site) -> None:
    """Negative: stored by hand (the form refuses it), the entity is followed like any other, and
    the sensor that follows itself never flickers or loops."""
    site.vt()
    site.add_zone("z1", on_percent=1.0)
    entry = await site.setup()
    site.link("z1")
    await site.advance(SETTLED_S)
    own = site.entity_id("binary_sensor", "heat_unavailable")
    site.hass.config_entries.async_update_entry(entry, options={"heat": {"pump_entity_id": own}})
    await site.hass.async_block_till_done()
    changes: list[Event] = []
    site.hass.bus.async_listen(
        "state_changed",
        lambda event: changes.append(event) if event.data["entity_id"] == own else None,
    )
    await site.advance(300)
    assert len(changes) <= 6
    watch = site.hass.data[HEAT_KEY]
    assert watch.pump in (Pump.RUNNING, Pump.STOPPED, Pump.UNREADABLE)
    assert site.runtime.failed is False


async def test_the_own_entities_are_every_registry_entry_of_the_plugin(
    hass: HomeAssistant,
) -> None:
    registry = er.async_get(hass)
    mine = registry.async_get_or_create("sensor", DOMAIN, "a", suggested_object_id="mine_a")
    disabled = registry.async_get_or_create(
        "binary_sensor",
        DOMAIN,
        "b",
        suggested_object_id="mine_b",
        disabled_by=er.RegistryEntryDisabler.USER,
    )
    registry.async_get_or_create("sensor", "other_platform", "c", suggested_object_id="theirs")
    found = own_entities(hass)
    assert found == frozenset({mine.entity_id, disabled.entity_id})
    assert isinstance(found, frozenset)


async def test_the_own_entities_are_empty_when_the_registry_cannot_be_read(
    hass: HomeAssistant,
) -> None:
    with patch.object(er, "async_get", side_effect=RuntimeError("no registry")):
        assert own_entities(hass) == frozenset()


# --- a failure of the watch itself --------------------------------------------------------------


async def test_a_verdict_that_fails_is_unknown_with_one_warning_and_comes_back(
    home: Home, caplog: pytest.LogCaptureFixture
) -> None:
    r = await rig(home)
    told: list[tuple[bool | None, HeatReason]] = []
    r.watch.async_add_listener(lambda: told.append(r.shown()))
    commands = list(home.boiler.commands)
    with (
        caplog.at_level(logging.WARNING, logger=heat_module.__name__),
        patch.object(heat_module, "step", side_effect=RuntimeError("broken")),
    ):
        await home.advance(120)
        assert r.shown() == (None, NOT_KNOWN)
        assert home.boiler.commands == commands  # the plugin controls as before
        assert r.runtime.control.state is ControlState.ACTIVE
    warned = [rec for rec in caplog.records if rec.name == heat_module.__name__]
    assert len(warned) == 1
    await home.advance(30)
    assert r.shown() == (OFF, BOILER_ON)
    assert told == [(None, NOT_KNOWN), (OFF, BOILER_ON)]


async def test_a_question_that_cannot_be_taken_leaves_the_boiler_unknown_until_the_next(
    home: Home,
) -> None:
    r = await rig(home)
    with patch.object(heat_module, "asked", side_effect=RuntimeError("broken")):
        home.boiler.decide()
        await home.hass.async_block_till_done()
        assert r.shown() == (None, NOT_KNOWN)
    r.watch.update()
    assert r.shown() == (None, NOT_KNOWN)  # what followed from the earlier questions is forgotten
    assert r.watch.boiler is None
    assert r.watch.off_for_s is None
    home.boiler.decide()
    await home.hass.async_block_till_done()
    assert r.shown() == (OFF, BOILER_ON)
