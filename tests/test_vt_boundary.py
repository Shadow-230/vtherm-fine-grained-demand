"""VT's central boiler, as the plugin meets it: the decider, its registration with VT's API, what is
read of VT's central configuration, and the one write (the thresholds' button).

Written from plan-0.1 item G (§4, §7.3, §8, §9), not from the code. VT's decider side is
``tests/vt_fakes.py``'s ``DeciderApi`` (the real ``vtherm_api`` 0.15.0 API with only the core's hook
overridden) and ``FakeBoiler``. Every test asserts what VT gets or does: the answer, the commands
that reach the boiler, the requests, no crash. Wrong, missing or mixed-up data is never "heat":
nothing is decided on what cannot be read, and nothing raises into VT or Home Assistant.
"""

from __future__ import annotations

import asyncio
import inspect
import logging
import math
from dataclasses import FrozenInstanceError
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import pytest
from homeassistant.const import MATCH_ALL
from homeassistant.core import EVENT_CALL_SERVICE, Event, HomeAssistant, StateMachine, callback
from homeassistant.helpers import entity_registry as er
from vtherm_api.central_boiler import (
    CentralBoilerDeciderAlreadyRegisteredError,
    CentralBoilerDeciderNotConfiguredError,
    CentralBoilerDeciderNotSupportedError,
    CentralBoilerDecisionRequest,
    InterfaceCentralBoilerDecider,
)

from custom_components.vtherm_zone_boiler_demand import vt_boundary as boundary
from custom_components.vtherm_zone_boiler_demand.const import VT_REQUIRED
from custom_components.vtherm_zone_boiler_demand.vt_boundary import (
    BoilerDecider,
    DeciderRegistration,
    DeciderStatus,
    Request,
    ThresholdResult,
    ToldThreshold,
    VtAsk,
    VtBoiler,
    VtCentral,
    count_threshold_off,
    power_threshold_off,
    read_central,
    set_count_threshold,
    told_threshold,
    vt_version,
)
from custom_components.vtherm_zone_boiler_demand.zones import LINKS_KEY
from tests.vt_fakes import (
    ABSENT,
    API_KEY,
    COUNT_THRESHOLD_UNIQUE_ID,
    DELAY_KEY,
    POWER_THRESHOLD_UNIQUE_ID,
    THRESHOLD_ENTITIES,
    VT_DOMAIN,
    BareApi,
    Command,
    DeciderApi,
    FakeApi,
    FakeClock,
    NumberService,
    OtherDecider,
    RecordingApi,
    add_link,
    add_threshold,
    central_infos,
    decider_api,
    replace_api,
    reset_vtherm_api_class,
    store_api,
    vt_loaded,
    vtherm_api_hass,
)

COUNT = THRESHOLD_ENTITIES["count"]
POWER = THRESHOLD_ENTITIES["power"]
PACKAGE_LOGGER = "custom_components.vtherm_zone_boiler_demand"


@pytest.fixture(autouse=True)
def _fresh_vt_api_class() -> Any:
    """No test sees another's Home Assistant through VT's class-level ``_hass``."""
    reset_vtherm_api_class()
    yield
    reset_vtherm_api_class()


def plugin_records(caplog: pytest.LogCaptureFixture, level: int) -> list[logging.LogRecord]:
    """The plugin's own log records of exactly ``level``."""
    return [
        record
        for record in caplog.records
        if record.levelno == level and record.name.startswith(PACKAGE_LOGGER)
    ]


def ask(decider: BoilerDecider, thresholds: bool = False, is_on: bool | None = None) -> Any:
    """What VT does at a decision: ask the decider with its request."""
    return decider.decide_central_boiler(CentralBoilerDecisionRequest(thresholds, is_on))


def register(
    hass: HomeAssistant,
    domain: str,
    unique_id: str,
    object_id: str,
    platform: str = VT_DOMAIN,
    disabled: bool = False,
) -> str:
    """Register an entity in the entity registry as an integration would; return its entity id."""
    entry = er.async_get(hass).async_get_or_create(
        domain,
        platform,
        unique_id,
        suggested_object_id=object_id,
        disabled_by=er.RegistryEntryDisabler.USER if disabled else None,
    )
    return entry.entity_id


# --- the names and the types ---------------------------------------------------------------------


def test_the_names_are_the_plans() -> None:
    assert {s.name for s in DeciderStatus} == {
        "OFF",
        "WAITING",
        "UNSUPPORTED",
        "TAKEN",
        "REFUSED",
        "REGISTERED",
    }
    assert {s.name for s in Request} == {"ACCEPTED", "NOT_CONFIGURED", "FAILED"}
    assert {s.name for s in ThresholdResult} == {
        "DONE",
        "NOT_ZERO",
        "NOT_KNOWN",
        "NOT_FOUND",
        "NOT_TAKEN",
    }
    assert ThresholdResult.NOT_KNOWN == "not_known"
    assert VT_DOMAIN == "versatile_thermostat"


@pytest.mark.parametrize(
    "gone",
    ["BoilerSource", "BoilerState", "heating_allowed", "is_vt_boiler", "really_there"],
)
def test_what_the_plan_removed_is_gone(gone: str) -> None:
    """The boiler's entity, the pick, the central mode and the gate are not read any more (D-4)."""
    assert not hasattr(boundary, gone)


def test_the_value_types_are_frozen() -> None:
    ask_record = VtAsk(thresholds=True, boiler_on=None, answer=False, at=1.0)
    with pytest.raises(FrozenInstanceError):
        ask_record.answer = True  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        VtBoiler().activate = True  # type: ignore[misc]
    central = VtCentral(
        vt_loaded=True,
        boiler=VtBoiler(),
        count_threshold=None,
        power_threshold=None,
        power_threshold_w=None,
        power_threshold_unit=None,
    )
    with pytest.raises(FrozenInstanceError):
        central.vt_loaded = False  # type: ignore[misc]


def test_a_boiler_read_from_nothing_knows_nothing() -> None:
    assert (VtBoiler().activate, VtBoiler().deactivate, VtBoiler().delay_s) == (None, None, None)


# --- the decider: what VT gets when it asks ------------------------------------------


@pytest.mark.parametrize("answer", [True, False, None])
def test_the_decider_answers_the_command_as_it_is(answer: bool | None) -> None:
    decider = BoilerDecider(Command(answer), FakeClock())
    assert ask(decider) is answer


def test_the_decider_is_what_vtherm_api_accepts_as_a_decider() -> None:
    decider = BoilerDecider(Command(None), FakeClock())
    assert isinstance(decider, InterfaceCentralBoilerDecider)
    assert not inspect.iscoroutinefunction(decider.decide_central_boiler)
    assert not isinstance(decider, type)


def test_nothing_is_remembered_before_the_first_question() -> None:
    assert BoilerDecider(Command(True), FakeClock()).asked is None


def test_what_vt_passed_and_got_is_remembered_with_the_runtimes_time() -> None:
    clock = FakeClock(500.0)
    decider = BoilerDecider(Command(True), clock)
    ask(decider, thresholds=False, is_on=None)
    assert decider.asked == VtAsk(thresholds=False, boiler_on=None, answer=True, at=500.0)
    clock.advance(30)
    decider = BoilerDecider(Command(None), clock)
    ask(decider, thresholds=True, is_on=True)
    assert decider.asked == VtAsk(thresholds=True, boiler_on=True, answer=None, at=530.0)
    clock.advance(30)
    ask(decider, thresholds=False, is_on=False)
    assert decider.asked == VtAsk(thresholds=False, boiler_on=False, answer=None, at=560.0)


def test_forgetting_clears_what_was_asked_and_is_idempotent() -> None:
    decider = BoilerDecider(Command(True), FakeClock())
    decider.forget()
    assert decider.asked is None
    ask(decider)
    assert decider.asked is not None
    decider.forget()
    assert decider.asked is None
    decider.forget()
    assert decider.asked is None


def test_the_command_is_read_at_each_question_not_remembered() -> None:
    command = Command(True)
    decider = BoilerDecider(command, FakeClock())
    assert ask(decider) is True
    command.value = False
    assert ask(decider) is False
    command.value = None
    assert ask(decider) is None
    assert decider.asked is not None
    assert decider.asked.answer is None


@pytest.mark.parametrize(
    "error",
    [RuntimeError("x"), ValueError("x"), KeyError("x"), TypeError("x"), ZeroDivisionError()],
    ids=repr,
)
def test_a_command_that_raises_is_no_answer_and_never_raises(
    error: Exception, caplog: pytest.LogCaptureFixture
) -> None:
    """Negative: the thresholds decide (None), VT sees nothing of the failure, and what was asked
    is still remembered, with no answer."""
    decider = BoilerDecider(Command(error), FakeClock())
    assert ask(decider, thresholds=True, is_on=False) is None
    assert decider.asked == VtAsk(thresholds=True, boiler_on=False, answer=None, at=1000.0)
    assert len(plugin_records(caplog, logging.WARNING)) == 1


def test_a_failing_command_warns_once_per_run(caplog: pytest.LogCaptureFixture) -> None:
    """One WARNING for a run of failures, not one per question (VT asks at every tick of its own);
    a run is the failures with no good answer between them (the reading chosen, plan §7.3)."""
    command = Command(RuntimeError("x"))
    decider = BoilerDecider(command, FakeClock())
    for _ in range(6):
        assert ask(decider) is None
    assert len(plugin_records(caplog, logging.WARNING)) == 1
    command.value = True
    assert ask(decider) is True
    assert len(plugin_records(caplog, logging.WARNING)) == 1
    command.value = RuntimeError("again")
    assert ask(decider) is None
    assert len(plugin_records(caplog, logging.WARNING)) == 2


def test_a_clock_that_raises_leaves_the_thresholds_to_vt(caplog: pytest.LogCaptureFixture) -> None:
    """Negative: an answer without its time is not given and not remembered; VT decides itself."""

    def broken() -> float:
        raise RuntimeError("no clock")

    decider = BoilerDecider(Command(True), broken)
    assert ask(decider, thresholds=True, is_on=True) is None
    assert decider.asked is None
    assert len(plugin_records(caplog, logging.WARNING)) == 1


def test_a_cancellation_is_not_swallowed() -> None:
    """Only ``Exception`` is caught, never ``BaseException`` (the contract's own rule)."""
    decider = BoilerDecider(Command(asyncio.CancelledError()), FakeClock())
    with pytest.raises(asyncio.CancelledError):
        ask(decider)


@pytest.mark.parametrize(
    "value",
    [1, 0, 1.0, 0.0, "on", "heat", "True", "", [], [True], {}, {"heat": True}, object(), b"x"],
    ids=lambda value: "object" if type(value) is object else repr(value),  # stable for xdist
)
def test_an_answer_that_is_not_a_bool_or_none_is_none(value: Any) -> None:
    """Negative: 1 and 0 are not heat and no heat; the thresholds decide, whatever VT does with
    them. Nothing wrong is decided from a value that only looks like an answer."""
    decider = BoilerDecider(Command(value), FakeClock())
    assert ask(decider) is None
    assert decider.asked is not None
    assert decider.asked.answer is None


async def test_a_coroutine_as_the_answer_is_none() -> None:
    async def pending() -> bool:
        return True

    coroutine = pending()
    decider = BoilerDecider(Command(coroutine), FakeClock())
    try:
        assert ask(decider) is None
    finally:
        coroutine.close()


@pytest.mark.parametrize(
    "request_object",
    [None, object(), "request", 5, {"threshold_decision": True}, SimpleNamespace()],
    ids=lambda value: "object" if type(value) is object else repr(value)[:30],
)
def test_a_request_that_is_not_one_still_gets_the_answer_and_is_remembered_as_unknown(
    request_object: Any,
) -> None:
    """Negative: VT's request is as the API defines it, but the decider never depends on it: the
    command is the answer, what could not be read is unknown (None), nothing raises."""
    decider = BoilerDecider(Command(True), FakeClock())
    assert decider.decide_central_boiler(request_object) is True
    assert decider.asked is not None
    assert decider.asked.thresholds is None
    assert decider.asked.boiler_on is None
    assert decider.asked.answer is True


WRONG_BOOLS = ["yes", 1, 0, "on", [], object()]


@pytest.mark.parametrize(
    "wrong", WRONG_BOOLS, ids=["text", "one", "zero", "on", "a list", "an object"]
)
def test_a_threshold_decision_or_state_that_is_not_a_bool_is_remembered_as_unknown(
    wrong: Any,
) -> None:
    decider = BoilerDecider(Command(False), FakeClock())
    request_object = SimpleNamespace(threshold_decision=wrong, is_on=wrong)
    assert decider.decide_central_boiler(request_object) is False
    assert decider.asked is not None
    assert decider.asked.thresholds is None
    assert decider.asked.boiler_on is None


# --- the decider's listener of questions (plan K §5) -------------------------------------


class Heard:
    """A listener of questions: what it was passed, in order, and what the decider remembered at
    that moment; it raises what is set."""

    def __init__(self, decider: list[BoilerDecider] | None = None) -> None:
        self.asks: list[VtAsk] = []
        self.remembered: list[VtAsk | None] = []
        self.raises: BaseException | None = None
        self._decider = decider

    def __call__(self, asked: VtAsk) -> None:
        self.asks.append(asked)
        if self._decider:
            self.remembered.append(self._decider[0].asked)
        if self.raises is not None:
            raise self.raises


def listening(
    command: Command | None = None, clock: FakeClock | None = None
) -> tuple[BoilerDecider, Heard]:
    heard = Heard([])
    decider = BoilerDecider(command or Command(True), clock or FakeClock(), heard)
    assert heard._decider is not None
    heard._decider.append(decider)
    return decider, heard


@pytest.mark.parametrize("answer", [True, False, None], ids=["heat", "no-heat", "thresholds"])
def test_a_listener_gets_each_question_once_after_it_is_remembered(answer: bool | None) -> None:
    clock = FakeClock(500.0)
    decider, heard = listening(Command(answer), clock)
    assert ask(decider, thresholds=True, is_on=False) is answer
    clock.advance(30)
    assert ask(decider, thresholds=False, is_on=True) is answer
    assert heard.asks == [
        VtAsk(thresholds=True, boiler_on=False, answer=answer, at=500.0),
        VtAsk(thresholds=False, boiler_on=True, answer=answer, at=530.0),
    ]
    # called last: what the decider remembered was already the question passed on
    assert heard.remembered == heard.asks


def test_the_answer_is_the_same_with_a_listener_and_without() -> None:
    for answer in (True, False, None, 1, "on", RuntimeError("x")):
        plain = BoilerDecider(Command(answer), FakeClock())
        heard_decider, _ = listening(Command(answer), FakeClock())
        for thresholds, is_on in ((True, None), (False, True), (False, False)):
            assert ask(heard_decider, thresholds, is_on) is ask(plain, thresholds, is_on)
            assert heard_decider.asked == plain.asked


def test_a_listener_is_not_called_when_the_clock_failed() -> None:
    """The question was not remembered (no time): nobody downstream gets a question without it."""

    def broken() -> float:
        raise RuntimeError("no clock")

    heard = Heard()
    decider = BoilerDecider(Command(True), broken, heard)
    assert ask(decider) is None
    assert heard.asks == []


def test_a_listener_is_given_a_question_even_when_the_command_failed() -> None:
    heard = Heard()
    decider = BoilerDecider(Command(RuntimeError("x")), FakeClock(), heard)
    assert ask(decider, thresholds=True, is_on=False) is None
    assert heard.asks == [VtAsk(thresholds=True, boiler_on=False, answer=None, at=1000.0)]


@pytest.mark.parametrize(
    "error",
    [RuntimeError("x"), ValueError("x"), KeyError("x"), TypeError("x"), ZeroDivisionError()],
    ids=repr,
)
def test_a_listener_that_raises_never_changes_the_answer_and_warns_once_per_run(
    error: Exception, caplog: pytest.LogCaptureFixture
) -> None:
    """Negative: VT gets what it would have got, the question is remembered, one WARNING for the
    run of failures and DEBUG after, never an exception into VT."""
    heard = Heard()
    heard.raises = error
    decider = BoilerDecider(Command(True), FakeClock(), heard)
    for _ in range(5):
        assert ask(decider, thresholds=False, is_on=True) is True
    assert decider.asked is not None
    assert decider.asked.answer is True
    assert len(heard.asks) == 5
    assert len(plugin_records(caplog, logging.WARNING)) == 1


def test_a_listener_that_recovers_warns_again_at_its_next_failure(
    caplog: pytest.LogCaptureFixture,
) -> None:
    heard = Heard()
    decider = BoilerDecider(Command(True), FakeClock(), heard)
    heard.raises = RuntimeError("one")
    ask(decider)
    ask(decider)
    assert len(plugin_records(caplog, logging.WARNING)) == 1
    heard.raises = None
    ask(decider)
    heard.raises = RuntimeError("two")
    assert ask(decider) is True
    assert len(plugin_records(caplog, logging.WARNING)) == 2


def test_the_listeners_flag_and_the_answers_are_apart(caplog: pytest.LogCaptureFixture) -> None:
    """A good answer does not reset the listener's run of failures, a failing listener does not
    hide the answer's next warning, and the other way round."""
    command = Command(True)
    heard = Heard()
    heard.raises = RuntimeError("listener")
    decider = BoilerDecider(command, FakeClock(), heard)
    for _ in range(4):  # good answers, a listener that keeps failing: one warning in all
        assert ask(decider) is True
    assert len(plugin_records(caplog, logging.WARNING)) == 1
    command.value = RuntimeError("answer")  # the answer fails now: its own first warning
    assert ask(decider) is None
    assert len(plugin_records(caplog, logging.WARNING)) == 2
    for _ in range(3):  # both keep failing: nothing more
        assert ask(decider) is None
    assert len(plugin_records(caplog, logging.WARNING)) == 2
    heard.raises = None  # the listener recovers; the answer still fails: still nothing
    assert ask(decider) is None
    assert len(plugin_records(caplog, logging.WARNING)) == 2
    command.value = True  # the answer recovers; and fails again: warns again, the listener's not
    assert ask(decider) is True
    command.value = RuntimeError("again")
    assert ask(decider) is None
    assert len(plugin_records(caplog, logging.WARNING)) == 3


def test_a_listener_that_raises_is_not_the_answers_failure(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The answer failing first does not use up the listener's warning either."""
    heard = Heard()
    decider = BoilerDecider(Command(RuntimeError("answer")), FakeClock(), heard)
    heard.raises = RuntimeError("listener")
    ask(decider)
    assert len(plugin_records(caplog, logging.WARNING)) == 2


def test_a_listener_is_optional_and_a_decider_without_one_works_as_before() -> None:
    decider = BoilerDecider(Command(True), FakeClock(), None)
    assert ask(decider) is True
    assert decider.asked is not None


def test_a_listener_does_not_see_the_deciders_forgetting() -> None:
    decider, heard = listening()
    ask(decider)
    decider.forget()
    assert len(heard.asks) == 1
    assert decider.asked is None


# --- the registration with VT's API -------------------------------------------------


def make(
    hass: HomeAssistant,
    api_class: type[DeciderApi] = DeciderApi,
    answer: Any = True,
) -> tuple[Any, DeciderRegistration, BoilerDecider, Command]:
    """VT loaded with a fresh API of ``api_class``; the plugin's decider, its registration (not
    started) and the command the decider reads."""
    api = decider_api(hass, api_class)
    command = Command(answer)
    decider = BoilerDecider(command, FakeClock())
    return api, DeciderRegistration(hass, decider), decider, command


async def test_the_registration_is_off_before_start_even_with_vt_present(
    hass: HomeAssistant,
) -> None:
    api, registration, _decider, _command = make(hass, RecordingApi)
    assert registration.status is DeciderStatus.OFF
    assert registration.check() is DeciderStatus.OFF
    assert registration.status is DeciderStatus.OFF
    await hass.async_block_till_done()
    assert api.calls == []  # not registered with, not asked, not requested
    assert api.get_central_boiler_decider() is None
    assert api.boiler.requests == 0


async def test_started_it_registers_with_the_stored_api(hass: HomeAssistant) -> None:
    api, registration, decider, _command = make(hass)
    registration.start()
    assert registration.check() is DeciderStatus.REGISTERED
    assert registration.status is DeciderStatus.REGISTERED
    assert registration.other is None
    assert api.get_central_boiler_decider() is decider


async def test_checking_again_registers_once(hass: HomeAssistant) -> None:
    api, registration, _decider, _command = make(hass, RecordingApi)
    registration.start()
    for _ in range(5):
        assert registration.check() is DeciderStatus.REGISTERED
    assert api.calls.count("register") == 1


async def test_vt_asks_the_decider_as_soon_as_it_is_registered(hass: HomeAssistant) -> None:
    api, registration, decider, _command = make(hass, answer=True)
    registration.start()
    registration.check()
    await hass.async_block_till_done()
    assert len(api.boiler.asks) == 1
    assert decider.asked == VtAsk(
        thresholds=False,
        boiler_on=None,
        answer=True,
        at=1000.0,
    )


@pytest.mark.parametrize(
    ("answer", "thresholds", "commands"),
    [
        (True, False, [True]),
        (False, True, [False]),
        (None, True, [True]),
        (None, False, [False]),
    ],
)
async def test_vt_follows_the_answer_and_the_thresholds_decide_only_on_none(
    hass: HomeAssistant, answer: bool | None, thresholds: bool, commands: list[bool]
) -> None:
    """Heat starts the boiler against the thresholds, no heat stops it against them, None leaves
    them to decide; what reaches the boiler is the commands VT sends."""
    api, registration, _decider, _command = make(hass, answer=answer)
    api.boiler.threshold_decision = thresholds
    registration.start()
    registration.check()
    await hass.async_block_till_done()
    assert api.boiler.commands == commands


@pytest.mark.parametrize(
    "answer",
    [1, 0, "on", "heat", [], object()],
    ids=lambda v: "object" if type(v) is object else repr(v),
)
async def test_an_answer_that_is_not_a_bool_never_reaches_the_boiler_as_heat(
    hass: HomeAssistant, answer: Any
) -> None:
    """Negative: with the thresholds saying no heat, a command that looks like "heat" but is not
    a bool sends nothing but the thresholds' own command."""
    api, registration, _decider, _command = make(hass, answer=answer)
    api.boiler.threshold_decision = False
    registration.start()
    registration.check()
    await hass.async_block_till_done()
    assert api.boiler.commands == [False]
    assert api.boiler.trace == [False]


async def test_a_command_that_raises_leaves_the_thresholds_to_vt(hass: HomeAssistant) -> None:
    api, registration, _decider, _command = make(hass, answer=RuntimeError("broken"))
    api.boiler.threshold_decision = True
    registration.start()
    registration.check()
    await hass.async_block_till_done()
    assert api.boiler.commands == [True]
    assert api.boiler.asks[0].answer is None


async def test_stopping_removes_the_decider_and_vt_decides_by_the_thresholds(
    hass: HomeAssistant,
) -> None:
    api, registration, _decider, _command = make(hass, answer=True)
    api.boiler.threshold_decision = False
    registration.start()
    registration.check()
    await hass.async_block_till_done()
    assert api.boiler.commands == [True]
    registration.stop()
    assert registration.status is DeciderStatus.OFF
    assert api.get_central_boiler_decider() is None
    await hass.async_block_till_done()
    assert api.boiler.commands == [True, False]  # removing makes VT decide again, by thresholds


async def test_after_stop_it_is_off_and_does_nothing(hass: HomeAssistant) -> None:
    api, registration, _decider, _command = make(hass, RecordingApi)
    registration.start()
    registration.check()
    registration.stop()
    calls = list(api.calls)
    assert registration.check() is DeciderStatus.OFF
    assert registration.status is DeciderStatus.OFF
    assert registration.request() is not Request.ACCEPTED
    assert api.calls == calls
    assert api.get_central_boiler_decider() is None


async def test_stop_twice_removes_once_and_is_no_error(hass: HomeAssistant) -> None:
    api, registration, _decider, _command = make(hass)
    registration.start()
    registration.check()
    await hass.async_block_till_done()
    registration.stop()
    await hass.async_block_till_done()
    decisions = len(api.boiler.decisions)
    registration.stop()
    await hass.async_block_till_done()
    assert len(api.boiler.decisions) == decisions
    assert registration.status is DeciderStatus.OFF


async def test_stop_without_start_is_no_error(hass: HomeAssistant) -> None:
    api, registration, _decider, _command = make(hass, RecordingApi)
    registration.stop()
    registration.stop()
    assert registration.status is DeciderStatus.OFF
    assert "register" not in api.calls


async def test_stop_leaves_another_plugins_registration_alone(hass: HomeAssistant) -> None:
    api, registration, _decider, _command = make(hass)
    other = OtherDecider()
    api.register_central_boiler_decider(other)
    registration.start()
    assert registration.check() is DeciderStatus.TAKEN
    registration.stop()
    assert api.get_central_boiler_decider() is other


async def test_a_restart_registers_again(hass: HomeAssistant) -> None:
    api, registration, decider, _command = make(hass)
    registration.start()
    registration.check()
    registration.stop()
    assert registration.check() is DeciderStatus.OFF
    registration.start()
    assert registration.check() is DeciderStatus.REGISTERED
    assert api.get_central_boiler_decider() is decider


async def test_the_decider_registered_is_the_one_given(hass: HomeAssistant) -> None:
    """VT holds exactly the plugin's decider: not a copy, not a wrapper that answers on its own."""
    api, registration, decider, command = make(hass, answer=False)
    registration.start()
    registration.check()
    registered = api.get_central_boiler_decider()
    assert registered is decider
    command.value = True
    assert registered.decide_central_boiler(CentralBoilerDecisionRequest(False, None)) is True


# --- waiting: VT not there yet -------------------------------------------------------


async def test_without_vt_it_waits_and_creates_nothing(hass: HomeAssistant) -> None:
    registration = DeciderRegistration(hass, BoilerDecider(Command(True), FakeClock()))
    registration.start()
    assert registration.check() is DeciderStatus.WAITING
    assert VT_DOMAIN not in hass.data
    assert vtherm_api_hass() is None


async def test_with_vt_loaded_but_no_api_stored_it_waits_and_creates_nothing(
    hass: HomeAssistant,
) -> None:
    vt_loaded(hass)
    registration = DeciderRegistration(hass, BoilerDecider(Command(True), FakeClock()))
    registration.start()
    assert registration.check() is DeciderStatus.WAITING
    assert VT_DOMAIN not in hass.data
    assert vtherm_api_hass() is None


@pytest.mark.parametrize("data", [None, 5, "text", [], {"other": 1}, {API_KEY: None}], ids=repr)
async def test_wrong_data_in_vts_domain_is_waiting_and_no_crash(
    hass: HomeAssistant, data: Any
) -> None:
    vt_loaded(hass)
    hass.data[VT_DOMAIN] = data
    registration = DeciderRegistration(hass, BoilerDecider(Command(True), FakeClock()))
    registration.start()
    assert registration.check() is DeciderStatus.WAITING


async def test_a_stored_api_with_vt_not_loaded_is_waiting(hass: HomeAssistant) -> None:
    api = DeciderApi()
    hass.data.setdefault(VT_DOMAIN, {})[API_KEY] = api
    registration = DeciderRegistration(hass, BoilerDecider(Command(True), FakeClock()))
    registration.start()
    assert registration.check() is DeciderStatus.WAITING
    assert api.get_central_boiler_decider() is None


async def test_it_registers_when_vt_appears_later(hass: HomeAssistant) -> None:
    registration = DeciderRegistration(hass, BoilerDecider(Command(True), FakeClock()))
    registration.start()
    assert registration.check() is DeciderStatus.WAITING
    api = decider_api(hass)
    assert registration.check() is DeciderStatus.REGISTERED
    assert api.get_central_boiler_decider() is not None


async def test_vt_going_away_and_back_keeps_one_registration(hass: HomeAssistant) -> None:
    """VT's reload: its API object and the registration survive (M8); while VT is unloaded the
    plugin only waits, and it finds itself registered when VT is back, never registering twice."""
    api, registration, decider, _command = make(hass, RecordingApi)
    registration.start()
    assert registration.check() is DeciderStatus.REGISTERED
    hass.config.components.remove(VT_DOMAIN)
    assert registration.check() is DeciderStatus.WAITING
    vt_loaded(hass)
    assert registration.check() is DeciderStatus.REGISTERED
    assert api.calls.count("register") == 1
    assert api.get_central_boiler_decider() is decider


async def test_a_components_set_that_cannot_be_read_is_waiting(hass: HomeAssistant) -> None:
    class Raising:
        def __contains__(self, item: object) -> bool:
            raise RuntimeError("components broken")

    api, registration, _decider, _command = make(hass, RecordingApi)
    registration.start()
    original = hass.config.components
    hass.config.components = Raising()  # type: ignore[assignment]
    try:
        assert registration.check() is DeciderStatus.WAITING
    finally:
        hass.config.components = original
    assert "register" not in api.calls


# --- unsupported: a VT that cannot ask -----------------------------------------------


@pytest.mark.parametrize("api_class", [FakeApi, BareApi])
async def test_an_api_without_the_decider_method_is_unsupported(
    hass: HomeAssistant, api_class: type
) -> None:
    store_api(hass, api_class())
    registration = DeciderRegistration(hass, BoilerDecider(Command(True), FakeClock()))
    registration.start()
    assert registration.check() is DeciderStatus.UNSUPPORTED
    assert registration.status is DeciderStatus.UNSUPPORTED


async def test_a_decider_method_that_is_not_callable_is_unsupported(hass: HomeAssistant) -> None:
    class Odd(FakeApi):
        register_central_boiler_decider = 5

    store_api(hass, Odd())
    registration = DeciderRegistration(hass, BoilerDecider(Command(True), FakeClock()))
    registration.start()
    assert registration.check() is DeciderStatus.UNSUPPORTED


async def test_a_decider_method_that_raises_when_looked_up_is_not_registered(
    hass: HomeAssistant,
) -> None:
    class Hostile:
        @property
        def register_central_boiler_decider(self) -> Any:
            raise RuntimeError("api broken")

    store_api(hass, Hostile())
    registration = DeciderRegistration(hass, BoilerDecider(Command(True), FakeClock()))
    registration.start()
    assert registration.check() in (DeciderStatus.UNSUPPORTED, DeciderStatus.REFUSED)
    assert registration.status is not DeciderStatus.REGISTERED


async def test_vt_that_says_it_cannot_consult_a_decider_is_unsupported(hass: HomeAssistant) -> None:
    """VT 13.0.2 with ``vtherm_api`` 0.15.0: the method is there, raises NotSupported (F2, F10)."""
    api, registration, _decider, _command = make(hass, RecordingApi)
    api.supported = False
    registration.start()
    assert registration.check() is DeciderStatus.UNSUPPORTED
    assert api.get_central_boiler_decider() is None


def loaded_vt(version: object) -> Any:
    """Home Assistant's loader with a loaded VT of ``version`` (an error: it cannot tell)."""
    kwargs = (
        {"side_effect": version}
        if isinstance(version, Exception)
        else {"return_value": SimpleNamespace(version=version)}
    )
    return patch.object(boundary, "async_get_loaded_integration", **kwargs)


@pytest.mark.parametrize(
    ("version", "expected"),
    [
        ("13.0.2", "13.0.2"),
        ("13.1.0-beta1", "13.1.0-beta1"),
        (None, None),
        (RuntimeError("the loader failed"), None),
    ],
)
async def test_vts_version_is_read_from_the_loader(
    hass: HomeAssistant, version: object, expected: str | None
) -> None:
    with loaded_vt(version):
        assert vt_version(hass) == expected
        assert read_central(hass).version == expected


async def test_without_a_loaded_vt_there_is_no_version(hass: HomeAssistant) -> None:
    assert vt_version(hass) is None


@pytest.mark.parametrize(
    "version", ["14.0.0", "13.1.0", "14.0.0-beta1", "12.0.0", "nonsense", None]
)
async def test_a_vt_that_can_ask_is_registered_with_whatever_its_version_says(
    hass: HomeAssistant, version: str | None
) -> None:
    """A pre-release is as good as the release: the number never decides."""
    api, registration, _decider, _command = make(hass, RecordingApi)
    registration.start()
    with loaded_vt(version):
        assert registration.check() is DeciderStatus.REGISTERED
    assert api.get_central_boiler_decider() is not None


async def test_a_vt_that_cannot_ask_is_logged_once_with_both_versions(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    api, registration, _decider, _command = make(hass, RecordingApi)
    api.supported = False
    registration.start()
    with loaded_vt("13.0.2"):
        for _ in range(3):
            assert registration.check() is DeciderStatus.UNSUPPORTED
    said = [r.getMessage() for r in caplog.records if r.levelname == "WARNING"]
    assert len(said) == 1
    assert "Versatile Thermostat 13.0.2 cannot ask" in said[0]
    assert f"needs Versatile Thermostat {VT_REQUIRED} or newer" in said[0]


async def test_an_api_with_no_decider_side_at_all_is_logged_once_too(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    """An older VT set up before the plugin's library was updated: its API object has no decider's
    side until Home Assistant restarts."""
    api = FakeApi()
    store_api(hass, api)
    registration = DeciderRegistration(hass, BoilerDecider(Command(True), FakeClock()))
    registration.start()
    with loaded_vt("12.1.1"):
        for _ in range(3):
            assert registration.check() is DeciderStatus.UNSUPPORTED
    said = [r.getMessage() for r in caplog.records if r.levelname == "WARNING"]
    assert len(said) == 1
    assert "Versatile Thermostat 12.1.1 cannot ask" in said[0]


async def test_unsupported_is_remembered_for_that_api_object(hass: HomeAssistant) -> None:
    api, registration, _decider, _command = make(hass, RecordingApi)
    api.supported = False
    registration.start()
    for _ in range(4):
        assert registration.check() is DeciderStatus.UNSUPPORTED
    assert api.calls.count("register") == 1
    assert "request" not in api.calls


async def test_a_new_api_object_drops_the_remembered_refusal(hass: HomeAssistant) -> None:
    api, registration, _decider, _command = make(hass, RecordingApi)
    api.supported = False
    registration.start()
    assert registration.check() is DeciderStatus.UNSUPPORTED
    newer = replace_api(hass, DeciderApi)
    assert registration.check() is DeciderStatus.REGISTERED
    assert newer.get_central_boiler_decider() is not None


# --- taken: another plugin decides ---------------------------------------------------


async def test_another_decider_is_not_replaced_and_is_named(hass: HomeAssistant) -> None:
    api, registration, decider, _command = make(hass)
    other = OtherDecider()
    api.register_central_boiler_decider(other)
    registration.start()
    assert registration.check() is DeciderStatus.TAKEN
    assert registration.status is DeciderStatus.TAKEN
    assert registration.other is not None
    assert registration.other.endswith("OtherDecider")
    assert "vt_fakes" in registration.other
    assert api.get_central_boiler_decider() is other
    await hass.async_block_till_done()
    assert other.asked >= 1
    assert decider.asked is None


async def test_another_decider_that_cannot_be_read_is_taken_without_a_name(
    hass: HomeAssistant,
) -> None:
    """Negative: VT refuses the plugin and cannot say whose decider it has: it is left in place."""
    api, registration, _decider, _command = make(hass)
    other = OtherDecider()
    api.register_central_boiler_decider(other)
    registration.start()
    with patch.object(api, "get_central_boiler_decider", side_effect=RuntimeError("unreadable")):
        assert registration.check() is DeciderStatus.TAKEN
    assert registration.other is None
    assert api.get_central_boiler_decider() is other


async def test_our_registration_is_remembered_when_vt_cannot_say(hass: HomeAssistant) -> None:
    """Negative: once registered, an API that cannot be read does not make it register again."""
    api, registration, decider, _command = make(hass, RecordingApi)
    registration.start()
    assert registration.check() is DeciderStatus.REGISTERED
    with patch.object(api, "get_central_boiler_decider", side_effect=RuntimeError("unreadable")):
        assert registration.check() is DeciderStatus.REGISTERED
    assert api.calls.count("register") == 1
    assert api.get_central_boiler_decider() is decider


async def test_taken_stays_taken_after_the_other_has_gone_until_a_restart(
    hass: HomeAssistant,
) -> None:
    """Not taken over later by itself (§4.10); only a restart of the plugin's entry tries again."""
    api, registration, decider, _command = make(hass, RecordingApi)
    remove_other = api.register_central_boiler_decider(OtherDecider())
    registration.start()
    assert registration.check() is DeciderStatus.TAKEN
    remove_other()
    assert api.get_central_boiler_decider() is None
    for _ in range(3):
        assert registration.check() is DeciderStatus.TAKEN
    assert api.get_central_boiler_decider() is None
    registration.stop()
    registration.start()
    assert registration.check() is DeciderStatus.REGISTERED
    assert api.get_central_boiler_decider() is decider


async def test_a_taken_registration_never_asks_vt_to_decide(hass: HomeAssistant) -> None:
    api, registration, _decider, _command = make(hass, RecordingApi)
    api.register_central_boiler_decider(OtherDecider())
    registration.start()
    registration.check()
    api.calls.clear()
    assert registration.request() is not Request.ACCEPTED
    assert "request" not in api.calls


# --- refused: anything else ----------------------------------------------------------


@pytest.mark.parametrize(
    "error",
    [TypeError("not a decider"), RuntimeError("wrong thread"), Exception("other")],
    ids=repr,
)
async def test_any_other_refusal_is_refused_and_never_raises(
    hass: HomeAssistant, error: Exception
) -> None:
    api, registration, _decider, _command = make(hass, RecordingApi)
    api.fail_register = error
    registration.start()
    assert registration.check() is DeciderStatus.REFUSED
    assert registration.status is DeciderStatus.REFUSED
    assert api.get_central_boiler_decider() is None


async def test_a_remover_that_is_not_a_function_does_not_break_the_plugin(
    hass: HomeAssistant,
) -> None:
    """Negative: VT's API is expected to hand back a remover; if it does not, nothing raises."""
    api, registration, _decider, _command = make(hass, RecordingApi)
    api.hand_back = None
    registration.start()
    assert registration.check() in (DeciderStatus.REGISTERED, DeciderStatus.REFUSED)
    registration.stop()
    registration.stop()


async def test_a_remover_that_raises_is_swallowed_at_stop(hass: HomeAssistant) -> None:
    api, registration, _decider, _command = make(hass, RecordingApi)

    def broken() -> None:
        raise RuntimeError("remover broken")

    api.hand_back = broken
    registration.start()
    registration.check()
    registration.stop()
    assert registration.status is DeciderStatus.OFF


# --- a new API object ----------------------------------------------------------------


async def test_a_new_api_object_forgets_what_was_asked_and_registers_there(
    hass: HomeAssistant,
) -> None:
    api, registration, decider, _command = make(hass, answer=True)
    registration.start()
    registration.check()
    await hass.async_block_till_done()
    assert decider.asked is not None
    newer = replace_api(hass, DeciderApi)
    assert registration.check() is DeciderStatus.REGISTERED
    assert decider.asked is None  # what the old API asked says nothing of the new one
    assert newer.get_central_boiler_decider() is decider
    await hass.async_block_till_done()
    assert decider.asked is not None
    assert api is not newer


async def test_taken_stays_taken_even_when_vt_stores_a_new_api_object(
    hass: HomeAssistant,
) -> None:
    """The plan's order: a new API object drops the remembered refusal and what was asked, but
    TAKEN stays until the plugin's own stop (§7.3). A restart of the entry tries again."""
    api, registration, decider, _command = make(hass)
    api.register_central_boiler_decider(OtherDecider())
    registration.start()
    assert registration.check() is DeciderStatus.TAKEN
    newer = replace_api(hass, DeciderApi)
    assert registration.check() is DeciderStatus.TAKEN
    assert newer.get_central_boiler_decider() is None
    registration.stop()
    registration.start()
    assert registration.check() is DeciderStatus.REGISTERED
    assert newer.get_central_boiler_decider() is decider


async def test_our_registration_gone_from_the_api_is_registered_again(hass: HomeAssistant) -> None:
    api, registration, decider, _command = make(hass, RecordingApi)
    registration.start()
    assert registration.check() is DeciderStatus.REGISTERED
    api.remover()  # something else removed it, behind the plugin's back
    assert api.get_central_boiler_decider() is None
    assert registration.check() is DeciderStatus.REGISTERED
    assert api.get_central_boiler_decider() is decider


# --- the log -------------------------------------------------------------------------


async def test_it_logs_at_info_only_when_it_registers_and_when_it_is_removed(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    _api, registration, _decider, _command = make(hass)
    registration.start()
    for _ in range(5):
        registration.check()
    assert len(plugin_records(caplog, logging.INFO)) == 1
    registration.stop()
    assert len(plugin_records(caplog, logging.INFO)) == 2
    registration.stop()
    registration.check()
    assert len(plugin_records(caplog, logging.INFO)) == 2


async def test_waiting_and_unsupported_log_nothing_at_info(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    registration = DeciderRegistration(hass, BoilerDecider(Command(True), FakeClock()))
    registration.start()
    for _ in range(3):
        registration.check()
    api = decider_api(hass, RecordingApi)
    api.supported = False
    for _ in range(3):
        registration.check()
    assert plugin_records(caplog, logging.INFO) == []


# --- asking VT to decide again -------------------------------------------------------


async def test_a_request_makes_vt_decide_after_the_caller_returns(hass: HomeAssistant) -> None:
    api, registration, _decider, command = make(hass, answer=False)
    registration.start()
    registration.check()
    await hass.async_block_till_done()
    decisions = len(api.boiler.decisions)
    command.value = True
    assert registration.request() is Request.ACCEPTED
    assert api.boiler.requests >= 1
    assert len(api.boiler.decisions) == decisions  # never inside the call
    await hass.async_block_till_done()
    assert len(api.boiler.decisions) == decisions + 1
    assert api.boiler.commands[-1] is True


async def test_a_request_without_commands_is_not_configured(hass: HomeAssistant) -> None:
    api, registration, _decider, _command = make(hass)
    registration.start()
    registration.check()
    await hass.async_block_till_done()
    requests = api.boiler.requests
    api.boiler.has_activate = False
    api.boiler.has_deactivate = False
    assert registration.request() is Request.NOT_CONFIGURED
    assert api.boiler.requests == requests


async def test_a_request_while_vts_central_configuration_is_unloaded_is_not_configured(
    hass: HomeAssistant,
) -> None:
    api, registration, _decider, _command = make(hass)
    registration.start()
    registration.check()
    await hass.async_block_till_done()
    api.boiler.reload_central()
    assert registration.request() is Request.NOT_CONFIGURED
    api.boiler.central_loaded()
    assert registration.request() is Request.ACCEPTED


@pytest.mark.parametrize(
    "error",
    [RuntimeError("inside an answer"), Exception("other"), OSError("x")],
    ids=repr,
)
async def test_a_request_that_fails_is_failed_and_never_raises(
    hass: HomeAssistant, error: Exception
) -> None:
    api, registration, _decider, _command = make(hass, RecordingApi)
    registration.start()
    registration.check()
    api.fail_request = error
    assert registration.request() is Request.FAILED


async def test_a_not_configured_error_from_the_api_is_not_configured(hass: HomeAssistant) -> None:
    api, registration, _decider, _command = make(hass, RecordingApi)
    registration.start()
    registration.check()
    api.fail_request = CentralBoilerDeciderNotConfiguredError("no commands")
    assert registration.request() is Request.NOT_CONFIGURED


async def test_a_request_to_an_api_that_stopped_supporting_it_is_failed(
    hass: HomeAssistant,
) -> None:
    api, registration, _decider, _command = make(hass)
    registration.start()
    registration.check()
    api.supported = False
    assert registration.request() is Request.FAILED


async def test_a_request_before_start_reaches_nothing(hass: HomeAssistant) -> None:
    api, registration, _decider, _command = make(hass, RecordingApi)
    assert registration.request() is not Request.ACCEPTED
    assert "request" not in api.calls
    assert api.boiler.requests == 0


async def test_a_request_while_waiting_or_unsupported_is_not_accepted(hass: HomeAssistant) -> None:
    waiting = DeciderRegistration(hass, BoilerDecider(Command(True), FakeClock()))
    waiting.start()
    waiting.check()
    assert waiting.request() is not Request.ACCEPTED
    api = decider_api(hass, RecordingApi)
    api.supported = False
    waiting.check()
    assert waiting.status is DeciderStatus.UNSUPPORTED
    assert waiting.request() is not Request.ACCEPTED
    assert api.boiler.requests == 0


async def test_a_request_from_inside_the_answer_fails_and_queues_nothing(
    hass: HomeAssistant,
) -> None:
    """The contract: the decider never requests (VT would raise ``RuntimeError`` and the thresholds
    decide). The plugin's own call, made from there, is no crash and no queued decision."""
    api = decider_api(hass)
    seen: list[Request] = []
    holder: list[DeciderRegistration] = []

    def command() -> bool:
        seen.append(holder[0].request())
        return True

    registration = DeciderRegistration(hass, BoilerDecider(command, FakeClock()))
    holder.append(registration)
    registration.start()
    registration.check()
    await hass.async_block_till_done()
    assert seen
    assert all(result is Request.FAILED for result in seen)
    assert api.boiler.requests == 1  # only the registration's own, which made VT ask
    assert api.boiler.commands == [True]


# --- VT's central configuration, read ------------------------------------------------


async def test_vt_loaded_follows_the_components(hass: HomeAssistant) -> None:
    assert VT_DOMAIN not in hass.config.components
    assert read_central(hass).vt_loaded is False
    hass.config.components.add(VT_DOMAIN)
    assert read_central(hass).vt_loaded is True
    hass.config.components.remove(VT_DOMAIN)
    assert read_central(hass).vt_loaded is False


async def test_nothing_known_without_a_link(hass: HomeAssistant) -> None:
    central = read_central(hass)
    assert central.boiler == VtBoiler()
    assert central.count_threshold is None
    assert central.power_threshold is None
    assert central.power_threshold_w is None


@pytest.mark.parametrize(
    ("activate", "deactivate", "expected"),
    [
        ("script.test_on", "script.test_off", (True, True)),
        ({"service": "script.test_on"}, {"service": "script.test_off"}, (True, True)),
        ("script.test_on", ABSENT, (True, False)),
        (ABSENT, "script.test_off", (False, True)),
        ("script.test_on", "", (True, False)),
        ("", "script.test_off", (False, True)),
        ("", "", (False, False)),
        ({}, {}, (False, False)),
    ],
    ids=repr,
)
async def test_the_commands_are_there_when_a_non_empty_text_or_mapping(
    hass: HomeAssistant,
    activate: Any,
    deactivate: Any,
    expected: tuple[bool, bool],
) -> None:
    add_link(hass, "z1", entry_infos=central_infos(activate, deactivate))
    boiler = read_central(hass).boiler
    assert (boiler.activate, boiler.deactivate) == expected


@pytest.mark.parametrize("wrong", [5, 1.5, True, False, None, ["script.test_on"], b"x"], ids=repr)
async def test_a_command_of_a_wrong_type_is_never_there(hass: HomeAssistant, wrong: Any) -> None:
    """Negative: a number, a bool, nothing or a list is no command; the other one is still read."""
    add_link(hass, "z1", entry_infos=central_infos(wrong, "script.test_off"))
    boiler = read_central(hass).boiler
    assert boiler.activate is not True
    assert boiler.deactivate is True
    add_link(hass, "z1", entry_infos=central_infos("script.test_on", wrong))
    boiler = read_central(hass).boiler
    assert boiler.activate is True
    assert boiler.deactivate is not True


async def test_the_delay_is_read_in_seconds(hass: HomeAssistant) -> None:
    add_link(hass, "z1", entry_infos=central_infos(delay=60))
    assert read_central(hass).boiler.delay_s == 60.0


@pytest.mark.parametrize(
    ("value", "expected"),
    [(0, 0.0), (60, 60.0), (600, 600.0), (2.5, 2.5), (0.0, 0.0)],
    ids=repr,
)
async def test_a_delay_within_vts_range_is_kept(
    hass: HomeAssistant, value: Any, expected: float
) -> None:
    add_link(hass, "z1", entry_infos=central_infos(delay=value))
    assert read_central(hass).boiler.delay_s == expected


@pytest.mark.parametrize(
    "value",
    ["60", "", None, True, False, math.nan, math.inf, -math.inf, [], {}, object(), 10**400],
    ids=lambda value: "object" if type(value) is object else repr(value)[:20],
)
async def test_a_delay_that_is_not_a_finite_number_is_unknown(
    hass: HomeAssistant, value: Any
) -> None:
    """Negative: text, a bool, NaN, infinity or a huge number: unknown, not 0 (a start that waits
    nothing) and not guessed; the commands are still read."""
    add_link(hass, "z1", entry_infos=central_infos(delay=value))
    boiler = read_central(hass).boiler
    assert boiler.delay_s is None
    assert (boiler.activate, boiler.deactivate) == (True, True)


@pytest.mark.parametrize("value", [-1, -0.5, 601, 10000], ids=repr)
async def test_a_delay_outside_vts_range_is_never_a_longer_or_negative_wait(
    hass: HomeAssistant, value: Any
) -> None:
    """VT's form accepts 0 to 600 s; the reading may drop what is outside it or keep it only inside
    the range, but never hands on a negative or longer delay (the plan leaves the choice open)."""
    add_link(hass, "z1", entry_infos=central_infos(delay=value))
    delay = read_central(hass).boiler.delay_s
    assert delay is None or 0.0 <= delay <= 600.0


async def test_the_delay_alone_does_not_make_a_boiler(hass: HomeAssistant) -> None:
    add_link(hass, "z1", entry_infos={DELAY_KEY: 60})
    assert read_central(hass).boiler == VtBoiler()


async def test_other_settings_without_the_commands_do_not_make_a_boiler(
    hass: HomeAssistant,
) -> None:
    add_link(hass, "z1", entry_infos={"temperature_sensor_entity_id": "sensor.x", "cycle_min": 5})
    assert read_central(hass).boiler == VtBoiler()


async def test_the_first_link_by_unique_id_with_a_command_key_is_read(hass: HomeAssistant) -> None:
    add_link(hass, "b2", entry_infos=central_infos("script.b_on", "script.b_off", 30))
    add_link(hass, "a1", entry_infos={"cycle_min": 5})
    add_link(hass, "c3", entry_infos=central_infos("", "", 90))
    boiler = read_central(hass).boiler
    assert (boiler.activate, boiler.deactivate, boiler.delay_s) == (True, True, 30.0)


async def test_contradicting_links_are_read_by_the_first_unique_id(hass: HomeAssistant) -> None:
    """VT gives each thermostat the central data overlaid by its own: a thermostat with other
    commands is the first one's word against another's, and the first by id decides, always the
    same."""
    add_link(hass, "z9", entry_infos=central_infos("", "", 0))
    add_link(hass, "a0", entry_infos=central_infos("script.test_on", "script.test_off", 10))
    boiler = read_central(hass).boiler
    assert (boiler.activate, boiler.deactivate, boiler.delay_s) == (True, True, 10.0)


@pytest.mark.parametrize(
    "infos",
    [None, 5, "text", ["central_boiler_activation_service"], RuntimeError("broken"), ABSENT],
    ids=repr,
)
async def test_a_link_whose_settings_are_not_a_mapping_is_skipped(
    hass: HomeAssistant, infos: Any
) -> None:
    add_link(hass, "a1", entry_infos=infos)
    add_link(hass, "b2", entry_infos=central_infos("script.test_on", ABSENT))
    boiler = read_central(hass).boiler
    assert (boiler.activate, boiler.deactivate) == (True, False)


async def test_links_that_cannot_give_settings_leave_the_boiler_unknown(
    hass: HomeAssistant,
) -> None:
    add_link(hass, "a1", entry_infos=RuntimeError("broken"))
    add_link(hass, "b2", entry_infos=None)
    assert read_central(hass).boiler == VtBoiler()


@pytest.mark.parametrize("registry", [None, 5, "text", [1]], ids=repr)
async def test_a_links_registry_that_is_not_one_leaves_the_boiler_unknown(
    hass: HomeAssistant, registry: Any
) -> None:
    hass.data[LINKS_KEY] = registry
    assert read_central(hass).boiler == VtBoiler()


async def test_the_commands_of_a_swapped_pair_are_read_as_given(hass: HomeAssistant) -> None:
    """Mixed up: both commands naming the same service are still two commands; the plugin does
    not judge what they do, only that they are there."""
    add_link(hass, "z1", entry_infos=central_infos("script.same", "script.same"))
    boiler = read_central(hass).boiler
    assert (boiler.activate, boiler.deactivate) == (True, True)


# --- the thresholds, read ------------------------------------------------------------


def thresholds(hass: HomeAssistant, count: str | None, power: str | None) -> None:
    assert add_threshold(hass, "count", count) == COUNT
    assert add_threshold(hass, "power", power) == POWER


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("2", 2.0),
        ("0", 0.0),
        ("2.5", 2.5),
        ("1500.5", 1500.5),
        ("-1", -1.0),
        ("abc", None),
        ("", None),
        ("nan", None),
        ("NaN", None),
        ("inf", None),
        ("-inf", None),
        ("Infinity", None),
        ("1e999", None),
        ("unknown", None),
        ("unavailable", None),
        ("two", None),
        ("2,5", None),
    ],
    ids=repr,
)
async def test_the_thresholds_are_finite_numbers_or_nothing(
    hass: HomeAssistant, text: str, expected: float | None
) -> None:
    """Negative: text, NaN and infinity are no threshold — never read as 0 or as a limit."""
    thresholds(hass, text, text)
    central = read_central(hass)
    assert central.count_threshold == expected
    assert central.power_threshold == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, None),
        (0, True),
        (0.0, True),
        (0.1, True),
        (0.5, True),
        (0.99, True),
        (0.999999, True),
        (1, False),
        (1.0, False),
        (1.01, False),
        (2.5, False),
        (1500.5, False),
        (10000.0, False),
        (-1, False),
        (-0.5, False),
        (-1e-9, False),
    ],
    ids=repr,
)
def test_the_count_threshold_is_off_for_vt_when_it_is_below_one(
    value: float | None, expected: bool | None
) -> None:
    """E3-26, GT: VT truncates the count threshold to an integer and treats 0 as off, so 0 up to
    but not including 1 is off; a value below 0 is outside VT's range and is not called off; no
    threshold is no verdict."""
    assert count_threshold_off(value) is expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, None),
        (0, True),
        (0.0, True),
        (-0.0, True),
        (0.1, False),
        (0.5, False),
        (0.99, False),
        (0.999999, False),
        (1e-9, False),
        (1, False),
        (1.0, False),
        (2.5, False),
        (1500.5, False),
        (10000.0, False),
        (-1, False),
        (-0.5, False),
        (-1e-9, False),
    ],
    ids=repr,
)
def test_the_power_threshold_is_off_for_vt_only_at_zero(
    value: float | None, expected: bool | None
) -> None:
    """GT: the power threshold is in kW with a step of a tenth, so 0.1 and 0.5 kW are real
    thresholds: only 0 is off. A value below 0 is outside VT's range and is not called off; no
    threshold is no verdict."""
    assert power_threshold_off(value) is expected


@pytest.mark.parametrize("off", [count_threshold_off, power_threshold_off])
@pytest.mark.parametrize(
    "value",
    [
        math.nan,
        math.inf,
        -math.inf,
        "0",
        "0.5",
        "",
        "unknown",
        "unavailable",
        [],
        (0,),
        {},
        object(),
        False,
        True,
        1j,
        10**400,
        -(10**400),
    ],
    ids=lambda value: "object" if type(value) is object else repr(value)[:24],  # stable for xdist
)
def test_a_threshold_that_is_not_a_finite_number_is_never_called_off(off: Any, value: Any) -> None:
    """Negative: wrong type or not finite — a text, a bool, NaN, infinity, a huge int — is no
    ground for saying a threshold is off, nor on: no verdict (None); nothing raises."""
    assert off(value) is None


@pytest.mark.parametrize(
    ("state", "count_off", "power_off"),
    [("0", True, True), ("0.5", True, False), ("0.9", True, False), ("1", False, False)],
)
async def test_vts_own_fractional_threshold_is_read_whole_and_off_by_its_own_rule(
    hass: HomeAssistant, state: str, count_off: bool, power_off: bool
) -> None:
    """VT's power threshold has a step of a tenth: a 0.5 set in its UI is read as 0.5 (never
    rounded up) and is a real threshold for the power criterion, while the count threshold
    truncates it to 0 (off)."""
    thresholds(hass, state, state)
    central = read_central(hass)
    assert central.power_threshold == float(state)
    assert count_threshold_off(central.count_threshold) is count_off
    assert power_threshold_off(central.power_threshold) is power_off


async def test_a_threshold_state_that_is_not_known_is_no_verdict(hass: HomeAssistant) -> None:
    thresholds(hass, "unavailable", "banana")
    central = read_central(hass)
    assert count_threshold_off(central.count_threshold) is None
    assert power_threshold_off(central.power_threshold) is None
    hass.states.async_set(COUNT, "unknown")
    hass.states.async_set(POWER, "unknown")
    central = read_central(hass)
    assert count_threshold_off(central.count_threshold) is None
    assert power_threshold_off(central.power_threshold) is None


async def test_the_two_thresholds_are_read_apart(hass: HomeAssistant) -> None:
    thresholds(hass, "2", "1500")
    central = read_central(hass)
    assert central.count_threshold == 2.0
    assert (central.power_threshold, central.power_threshold_w) == (1500.0, 1500.0)


@pytest.mark.parametrize(
    ("state", "unit", "shown", "watts"),
    [
        ("350", "W", 350.0, 350.0),
        ("350.5", "W", 350.5, 350.5),
        ("0.5", "W", 0.5, 0.5),
        ("0.35", "kW", 0.35, 350.0),
        ("1.5", "kW", 1.5, 1500.0),
        ("0", "W", 0.0, 0.0),  # off, and known to be off
        ("0.0", "kW", 0.0, 0.0),
    ],
)
async def test_the_power_threshold_is_given_in_watts_too(
    hass: HomeAssistant, state: str, unit: str, shown: float, watts: float
) -> None:
    add_threshold(hass, "power", state, unit)
    central = read_central(hass)
    assert central.power_threshold == shown  # as VT shows it
    assert central.power_threshold_w == pytest.approx(watts)
    assert central.power_threshold_unit == unit


@pytest.mark.parametrize(
    "unit", [ABSENT, None, "", "MW", "VA", "BTU/h", "%", 5, True, ["W"], {"W": 1}], ids=repr
)
async def test_a_power_threshold_in_a_unit_not_known_has_no_watts(
    hass: HomeAssistant, unit: object
) -> None:
    """Negative: another unit or none is never taken for watts: no zone is measured by a figure
    a thousand times off. The number itself is still shown."""
    add_threshold(hass, "power", "350", unit)
    central = read_central(hass)
    assert central.power_threshold == 350.0
    assert (central.power_threshold_w, central.power_threshold_unit) == (None, None)


@pytest.mark.parametrize("unit", ["W", "kW"])
@pytest.mark.parametrize(
    "state", ["unavailable", "unknown", "", "abc", "nan", "inf", "-inf", "1e999", "2,5"]
)
async def test_a_power_threshold_that_is_no_number_has_no_watts(
    hass: HomeAssistant, state: str, unit: str
) -> None:
    """Negative: not readable is not "off": there it would be 0."""
    add_threshold(hass, "power", state, unit)
    assert read_central(hass).power_threshold_w is None


async def test_a_power_threshold_below_0_never_becomes_one_to_reach(hass: HomeAssistant) -> None:
    """Outside VT's range: whichever way it is read, no zone reaches it."""
    add_threshold(hass, "power", "-350")
    watts = read_central(hass).power_threshold_w
    assert watts is None or watts <= 0.0


# --- the power threshold that holds: a change of its unit alone is none -------------------------


def told(
    hass: HomeAssistant,
    state: str,
    unit: object,
    last: ToldThreshold | None = None,
    total_w: float = 0.0,
) -> ToldThreshold | None:
    """What holds once VT's number shows this, after ``last``, where the zones have ``total_w``."""
    add_threshold(hass, "power", state, unit)
    return told_threshold(read_central(hass), last, total_w)


@pytest.mark.parametrize("total_w", [0.0, 1000.0, 5000.0])
@pytest.mark.parametrize(
    ("state", "unit", "watts"),
    [
        ("1.5", "kW", 1500.0),
        ("1.5", "W", 1.5),
        ("500", "W", 500.0),
        ("0", "W", 0.0),
        ("0", "kW", 0),
    ],
)
async def test_the_first_power_threshold_is_taken_as_shown(
    hass: HomeAssistant, state: str, unit: str, watts: float, total_w: float
) -> None:
    """With nothing told before there is no other reading to hold it against."""
    assert told(hass, state, unit, None, total_w) == ToldThreshold(float(state), unit, watts)


@pytest.mark.parametrize(
    ("state", "unit", "again", "other", "total_w", "watts"),
    [
        # shown lower while the home's power sensor is missing
        ("1.5", "kW", "1.5", "W", 5000.0, 1500.0),
        ("1.5", "kW", "1.5", "W", 1000.0, 1500.0),  # out of the zones' reach, and still the last
        ("1.5", "kW", "1.5", "W", 0.0, 1500.0),
        # shown higher once a sensor in kW is there
        ("500", "W", "500", "kW", 5000.0, 500.0),
        ("500", "W", "500.0", "kW", 5000.0, 500.0),  # the same number, written another way
        ("500", "W", "500", "kW", 0.0, 500.0),
        ("500", "W", "500", "kW", math.nan, 500.0),
        # the lower one came first, a zone can have it, and the zones do not reach the other
        ("20", "W", "20", "kW", 19_999.0, 20.0),
        ("25", "W", "25", "kW", 0.0, 25.0),
        ("25", "W", "25", "kW", math.nan, 25.0),
        # the higher one came first, and the zones reach neither, as far as is known
        ("500", "kW", "500", "W", 499.0, 500_000.0),
        ("500", "kW", "500", "W", 0.0, 500_000.0),
        ("500", "kW", "500", "W", math.nan, 500_000.0),
        # off stays off
        ("0", "W", "0.0", "kW", 5000.0, 0.0),
        ("0.0", "kW", "0", "W", 5000.0, 0.0),
    ],
)
async def test_the_same_number_in_the_other_unit_is_no_new_threshold(
    hass: HomeAssistant,
    state: str,
    unit: str,
    again: str,
    other: str,
    total_w: float,
    watts: float,
) -> None:
    """VT changes the unit with the home's power sensor and does not convert the number."""
    first = told(hass, state, unit, None, total_w)
    assert first is not None
    held = told(hass, again, other, first, total_w)
    assert held == first
    assert told(hass, again, other, held, total_w) == first  # for as long as it is shown so
    back = told(hass, state, unit, held, total_w)
    assert back == first
    assert back.watts == watts


@pytest.mark.parametrize(
    "total_w",
    [1500.0, 1500.1, 5000.0, 1000.0, 0.0, math.nan],
    ids=["exactly", "just", "well", "out-of-reach", "no-power", "nan"],
)
async def test_a_reading_too_small_for_any_zone_gives_way_to_the_larger(
    hass: HomeAssistant, total_w: float
) -> None:
    """The plugin started while the sensor was missing: 1.5 W was the first it was told. No home
    means it, whatever is known of the zones' power."""
    first = told(hass, "1.5", "W", None, total_w)
    assert first == ToldThreshold(1.5, "W", 1.5)
    healed = told(hass, "1.5", "kW", first, total_w)
    assert healed == ToldThreshold(1.5, "kW", 1500.0)
    assert told(hass, "1.5", "W", healed, total_w) == healed  # the sensor is missing again


async def test_the_larger_reading_holds_once_the_zones_powers_are_known(
    hass: HomeAssistant,
) -> None:
    first = told(hass, "25", "W")
    held = told(hass, "25", "kW", first, 0.0)
    assert held == first
    assert told(hass, "25", "kW", held, 25_000.0) == ToldThreshold(25.0, "kW", 25_000.0)


@pytest.mark.parametrize("total_w", [500.0, 5000.0, 499_999.0], ids=["exactly", "well", "most"])
async def test_the_smaller_reading_holds_where_the_zones_reach_only_that_one(
    hass: HomeAssistant, total_w: float
) -> None:
    """500 W was first told as 500 kW: under that no zone would ever start the boiler."""
    first = told(hass, "500", "kW", None, total_w)
    assert first == ToldThreshold(500.0, "kW", 500_000.0)
    healed = told(hass, "500", "W", first, total_w)
    assert healed == ToldThreshold(500.0, "W", 500.0)
    assert told(hass, "500", "kW", healed, total_w) == healed


async def test_a_total_of_as_many_kilowatts_is_reached_in_spite_of_rounding(
    hass: HomeAssistant,
) -> None:
    """16.1 kW comes out a hair over 16,100 W."""
    first = told(hass, "16.1", "W", None, 16_100.0)
    healed = told(hass, "16.1", "kW", first, 16_100.0)
    assert healed is not None
    assert healed.watts == pytest.approx(16_100.0)


@pytest.mark.parametrize(
    ("state", "unit", "then", "other", "watts"),
    [
        ("1.5", "kW", "2", "kW", 2000.0),
        ("1.5", "kW", "1500", "W", 1500.0),
        ("1.5", "kW", "200", "W", 200.0),
        ("500", "W", "0.6", "kW", 600.0),
        ("500", "W", "501", "W", 501.0),
        ("1.5", "kW", "0", "W", 0.0),  # switched off, whatever the unit
        ("0", "W", "1.5", "kW", 1500.0),
    ],
)
@pytest.mark.parametrize("total_w", [0.0, 5000.0])
@pytest.mark.parametrize("held_first", [False, True], ids=["at-once", "after-the-unit-changed"])
async def test_another_number_is_a_new_threshold_with_its_unit_or_without(
    hass: HomeAssistant,
    state: str,
    unit: str,
    then: str,
    other: str,
    watts: float,
    held_first: bool,
    total_w: float,
) -> None:
    last = told(hass, state, unit, None, total_w)
    if held_first:
        last = told(hass, state, "W" if unit == "kW" else "kW", last, total_w)
    assert told(hass, then, other, last, total_w) == ToldThreshold(float(then), other, watts)


@pytest.mark.parametrize(
    ("state", "unit"),
    [
        ("unavailable", "kW"),
        ("unknown", "kW"),
        ("nan", "kW"),
        ("inf", "kW"),
        ("2,5", "kW"),
        ("much", "kW"),
        ("", "kW"),
        ("-2", "kW"),
        ("-1.5", "W"),
        ("2", ABSENT),
        ("2", None),
        ("2", "MW"),
        ("2", "%"),
        ("2", 5),
    ],
    ids=repr,
)
async def test_a_power_threshold_that_cannot_be_read_leaves_the_last_one(
    hass: HomeAssistant, state: str, unit: object
) -> None:
    """Negative: neither watts nor a unit come out of it, so nothing new is told; after it the
    same number in the other unit is still no new one."""
    first = told(hass, "1.5", "kW", None, 5000.0)
    held = told(hass, state, unit, first, 5000.0)
    central = read_central(hass)
    assert (central.power_threshold_w, central.power_threshold_unit) == (None, None)
    assert held == first == ToldThreshold(1.5, "kW", 1500.0)
    assert told(hass, "1.5", "W", held, 5000.0) == first
    assert told(hass, state, unit, None, 5000.0) is None  # nothing was ever told: still nothing


async def test_a_power_threshold_whose_entity_is_gone_leaves_the_last_one(
    hass: HomeAssistant,
) -> None:
    first = told(hass, "1.5", "kW")
    hass.states.async_remove(POWER)
    assert told_threshold(read_central(hass), first, 5000.0) == first
    assert told_threshold(read_central(hass), None, 5000.0) is None


async def test_a_missing_threshold_state_or_entity_is_none(hass: HomeAssistant) -> None:
    thresholds(hass, None, None)
    central = read_central(hass)
    assert central.count_threshold is None
    assert (central.power_threshold, central.power_threshold_w) == (None, None)
    hass.states.async_set(COUNT, "1")
    central = read_central(hass)
    assert central.count_threshold == 1.0
    assert (central.power_threshold, central.power_threshold_w) == (None, None)


async def test_thresholds_not_registered_at_all_are_none(hass: HomeAssistant) -> None:
    hass.states.async_set(COUNT, "2")
    hass.states.async_set(POWER, "500", {"unit_of_measurement": "W"})
    central = read_central(hass)
    assert central.count_threshold is None
    assert (central.power_threshold, central.power_threshold_w) == (None, None)


async def test_a_power_threshold_the_user_has_disabled_is_none(hass: HomeAssistant) -> None:
    add_threshold(hass, "power", "350")
    er.async_get(hass).async_update_entity(POWER, disabled_by=er.RegistryEntryDisabler.USER)
    central = read_central(hass)
    assert (central.power_threshold, central.power_threshold_w) == (None, None)


async def test_a_threshold_of_another_platform_is_not_vts(hass: HomeAssistant) -> None:
    other = register(
        hass,
        "number",
        COUNT_THRESHOLD_UNIQUE_ID,
        "test_other_count",
        platform="other_platform",
    )
    hass.states.async_set(other, "9")
    assert read_central(hass).count_threshold is None


async def test_thresholds_with_the_unique_ids_swapped_are_read_by_their_ids(
    hass: HomeAssistant,
) -> None:
    """Mixed up: the entity ids say nothing, only VT's unique ids do."""
    count_id = register(hass, "number", COUNT_THRESHOLD_UNIQUE_ID, "test_power_threshold")
    power_id = register(hass, "number", POWER_THRESHOLD_UNIQUE_ID, "test_count_threshold")
    hass.states.async_set(count_id, "3")
    hass.states.async_set(power_id, "700")
    central = read_central(hass)
    assert central.count_threshold == 3.0
    assert central.power_threshold == 700.0


# --- a registry or a state machine that fails ----------------------------------------


def quiet(caplog: pytest.LogCaptureFixture) -> None:
    """No warning or error from the plugin: a failing read is logged at DEBUG only."""
    loud = [
        record
        for record in caplog.records
        if record.levelno >= logging.WARNING and record.name.startswith(PACKAGE_LOGGER)
    ]
    assert loud == []


async def test_a_registry_that_raises_leaves_the_thresholds_unknown(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    thresholds(hass, "2", "1500")
    hass.config.components.add(VT_DOMAIN)
    caplog.set_level(logging.DEBUG)
    with patch.object(
        er.EntityRegistry, "async_get_entity_id", side_effect=RuntimeError("registry broken")
    ):
        central = read_central(hass)
    assert central.vt_loaded is True
    assert central.count_threshold is None
    assert (central.power_threshold, central.power_threshold_w) == (None, None)
    quiet(caplog)


async def test_no_entity_registry_at_all_leaves_the_thresholds_unknown(
    hass: HomeAssistant,
) -> None:
    thresholds(hass, "2", "1500")
    with patch.object(er, "async_get", side_effect=RuntimeError("no registry")):
        central = read_central(hass)
    assert central.count_threshold is None
    assert central.power_threshold is None


@pytest.mark.parametrize("error", [RuntimeError("x"), KeyError("x"), ValueError("x"), TypeError()])
async def test_any_exception_in_the_registry_is_swallowed(
    hass: HomeAssistant, error: Exception
) -> None:
    thresholds(hass, "2", "1500")
    with patch.object(er.EntityRegistry, "async_get_entity_id", side_effect=error):
        assert read_central(hass).count_threshold is None


class _RaisingComponents:
    def __contains__(self, item: object) -> bool:
        raise RuntimeError("components broken")


async def test_loaded_components_that_cannot_be_read_are_vt_not_loaded(
    hass: HomeAssistant,
) -> None:
    original = hass.config.components
    hass.config.components = _RaisingComponents()  # type: ignore[assignment]
    try:
        central = read_central(hass)
    finally:
        hass.config.components = original
    assert central.vt_loaded is False


async def test_a_state_machine_that_raises_leaves_the_thresholds_unknown(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    thresholds(hass, "2", "1500")
    caplog.set_level(logging.DEBUG)
    with patch.object(StateMachine, "get", side_effect=RuntimeError("states broken")):
        central = read_central(hass)
    assert central.count_threshold is None
    assert (central.power_threshold, central.power_threshold_w) == (None, None)
    quiet(caplog)


# --- nothing written, nothing created by reading -------------------------------------


async def test_reading_writes_nothing_and_creates_nothing(hass: HomeAssistant) -> None:
    add_link(hass, "z1", entry_infos=central_infos(delay=30))
    thresholds(hass, "2", "1500")
    hass.config.components.add(VT_DOMAIN)
    service = NumberService(hass).register()
    events: list[Event] = []

    @callback
    def record(event: Event) -> None:
        events.append(event)

    hass.bus.async_listen(MATCH_ALL, record)
    await hass.async_block_till_done()
    states_before = {s.entity_id: (s.state, dict(s.attributes)) for s in hass.states.async_all()}
    data_before = set(hass.data)
    registry_before = {e.entity_id for e in er.async_get(hass).entities.values()}
    events.clear()

    for _ in range(3):
        read_central(hass)
    await hass.async_block_till_done()

    assert events == []
    assert service.calls == []
    assert {
        s.entity_id: (s.state, dict(s.attributes)) for s in hass.states.async_all()
    } == states_before
    assert set(hass.data) == data_before
    assert VT_DOMAIN not in hass.data
    assert {e.entity_id for e in er.async_get(hass).entities.values()} == registry_before


async def test_reading_never_creates_vts_api(hass: HomeAssistant) -> None:
    hass.config.components.add(VT_DOMAIN)
    read_central(hass)
    assert VT_DOMAIN not in hass.data
    assert vtherm_api_hass() is None


# --- the thresholds' button ----------------------------------------------------------


def calls_of(hass: HomeAssistant) -> list[Event]:
    """Every service call made from now on, as Home Assistant fires it."""
    events: list[Event] = []

    @callback
    def record(event: Event) -> None:
        events.append(event)

    hass.bus.async_listen(EVENT_CALL_SERVICE, record)
    return events


async def test_both_off_sets_the_count_to_one_and_reads_it_back(hass: HomeAssistant) -> None:
    thresholds(hass, "0", "0")
    service = NumberService(hass).register()
    assert await set_count_threshold(hass) is ThresholdResult.DONE
    assert len(service.calls) == 1
    assert service.calls[0]["value"] == 1
    assert service.calls[0]["entity_id"] in (COUNT, [COUNT])
    assert hass.states.get(COUNT).state == "1"  # type: ignore[union-attr]
    assert hass.states.get(POWER).state == "0"  # type: ignore[union-attr]


async def test_it_is_the_only_service_call(hass: HomeAssistant) -> None:
    thresholds(hass, "0", "0")
    NumberService(hass).register()
    events = calls_of(hass)
    assert await set_count_threshold(hass) is ThresholdResult.DONE
    await hass.async_block_till_done()
    assert [(e.data["domain"], e.data["service"]) for e in events] == [("number", "set_value")]


@pytest.mark.parametrize(("count", "power"), [("0.0", "0.0"), ("0", "0.0"), ("0.0", "0")])
async def test_a_zero_shown_as_a_decimal_is_zero(
    hass: HomeAssistant, count: str, power: str
) -> None:
    thresholds(hass, count, power)
    service = NumberService(hass, shown="1.0").register()
    assert await set_count_threshold(hass) is ThresholdResult.DONE
    assert len(service.calls) == 1


async def test_a_number_that_takes_the_value_a_moment_later_is_done(hass: HomeAssistant) -> None:
    thresholds(hass, "0", "0")
    NumberService(hass, delay_s=0.3).register()
    assert await set_count_threshold(hass) is ThresholdResult.DONE


async def test_done_twice_touches_the_number_once(hass: HomeAssistant) -> None:
    thresholds(hass, "0", "0")
    service = NumberService(hass).register()
    assert await set_count_threshold(hass) is ThresholdResult.DONE
    assert await set_count_threshold(hass) is ThresholdResult.NOT_ZERO
    assert len(service.calls) == 1


@pytest.mark.parametrize(
    ("count", "power"),
    [
        ("1", "0"),
        ("2", "0"),
        ("9", "0"),
        ("0", "1"),
        ("0", "0.5"),
        ("0", "0.1"),
        ("0", "1500"),
        ("3", "2"),
        ("2.5", "0"),
        ("1", "0.5"),
    ],
    ids=repr,
)
async def test_a_non_zero_threshold_is_never_touched(
    hass: HomeAssistant, count: str, power: str
) -> None:
    """D-3: one threshold the user set is a real choice; the button does nothing, not even for the
    other one."""
    thresholds(hass, count, power)
    service = NumberService(hass).register()
    states = {entity: hass.states.get(entity).state for entity in (COUNT, POWER)}  # type: ignore[union-attr]
    assert await set_count_threshold(hass) is ThresholdResult.NOT_ZERO
    assert service.calls == []
    assert {entity: hass.states.get(entity).state for entity in (COUNT, POWER)} == states  # type: ignore[union-attr]


def shown_states(hass: HomeAssistant) -> dict[str, str | None]:
    """What both thresholds show now (None: no state)."""
    found = {entity: hass.states.get(entity) for entity in (COUNT, POWER)}
    return {entity: state.state if state is not None else None for entity, state in found.items()}


@pytest.mark.parametrize(
    ("count", "power"),
    [
        ("unknown", "0"),
        ("0", "unknown"),
        ("unavailable", "0"),
        ("0", "unavailable"),
        ("unknown", "unknown"),
        ("abc", "0"),
        ("0", "nan"),
        ("0", "inf"),
        ("nan", "0"),
        ("-1", "0"),
        ("0", "-1"),
        ("", "0"),
        (None, "0"),
        ("0", None),
        (None, None),
    ],
    ids=repr,
)
async def test_a_threshold_that_is_unknown_is_never_taken_for_zero(
    hass: HomeAssistant, count: str | None, power: str | None
) -> None:
    """Negative (§17.2): neither threshold is known to be on and one cannot be read — missing,
    unavailable, NaN, infinite, out of range: ``NOT_KNOWN``, nothing touched. What cannot be read
    as off is not off."""
    thresholds(hass, count, power)
    service = NumberService(hass).register()
    states = shown_states(hass)
    result = await set_count_threshold(hass)
    assert result is ThresholdResult.NOT_KNOWN
    assert service.calls == []
    assert shown_states(hass) == states


@pytest.mark.parametrize(
    ("count", "power"),
    [
        ("unknown", "2"),
        ("unavailable", "1"),
        ("abc", "3"),
        ("nan", "1500"),
        ("-1", "1"),
        ("2", "unknown"),
        ("1", "unavailable"),
        ("5", "nan"),
        ("3", "inf"),
        ("1", "-1"),
        (None, "1"),
        ("2", None),
    ],
    ids=repr,
)
async def test_one_threshold_known_to_be_on_closes_the_button_whatever_the_other_is(
    hass: HomeAssistant, count: str | None, power: str | None
) -> None:
    """§17.2: ``NOT_ZERO`` — the user has set one — as soon as one threshold is known and not off,
    though the other cannot be read. Nothing is touched."""
    thresholds(hass, count, power)
    service = NumberService(hass).register()
    assert await set_count_threshold(hass) is ThresholdResult.NOT_ZERO
    assert service.calls == []


async def test_a_missing_power_number_is_unknown_not_zero(hass: HomeAssistant) -> None:
    """The power number missing beside a zero count: nothing can be said of it — ``NOT_KNOWN``."""
    add_threshold(hass, "count", "0")
    service = NumberService(hass).register()
    assert await set_count_threshold(hass) is ThresholdResult.NOT_KNOWN
    assert service.calls == []


async def test_a_missing_power_number_beside_a_count_that_is_on_is_not_zero(
    hass: HomeAssistant,
) -> None:
    add_threshold(hass, "count", "2")
    service = NumberService(hass).register()
    assert await set_count_threshold(hass) is ThresholdResult.NOT_ZERO
    assert service.calls == []


async def test_a_power_number_without_a_state_yet_is_not_known(hass: HomeAssistant) -> None:
    """VT is still starting: the entity is registered, its state is not there yet."""
    thresholds(hass, "0", None)
    service = NumberService(hass).register()
    assert await set_count_threshold(hass) is ThresholdResult.NOT_KNOWN
    assert service.calls == []


async def test_not_known_leaves_the_door_open_for_a_later_try(hass: HomeAssistant) -> None:
    """Nothing was touched, so once VT shows both numbers off the same call sets the count."""
    thresholds(hass, "unavailable", "0")
    service = NumberService(hass).register()
    assert await set_count_threshold(hass) is ThresholdResult.NOT_KNOWN
    hass.states.async_set(COUNT, "0")  # VT is running again
    assert await set_count_threshold(hass) is ThresholdResult.DONE
    assert len(service.calls) == 1


async def test_no_number_at_all_is_not_found(hass: HomeAssistant) -> None:
    service = NumberService(hass).register()
    assert await set_count_threshold(hass) is ThresholdResult.NOT_FOUND
    assert service.calls == []


async def test_the_count_number_missing_beside_a_zero_power_is_not_found(
    hass: HomeAssistant,
) -> None:
    add_threshold(hass, "power", "0")
    service = NumberService(hass).register()
    assert await set_count_threshold(hass) is ThresholdResult.NOT_FOUND
    assert service.calls == []


async def test_a_number_of_another_platform_is_never_set(hass: HomeAssistant) -> None:
    """Mixed up: another integration's number with VT's unique id is not VT's number."""
    foreign = register(
        hass, "number", COUNT_THRESHOLD_UNIQUE_ID, "test_foreign_count", platform="other_platform"
    )
    hass.states.async_set(foreign, "0")
    add_threshold(hass, "power", "0")
    service = NumberService(hass).register()
    assert await set_count_threshold(hass) is ThresholdResult.NOT_FOUND
    assert service.calls == []
    assert hass.states.get(foreign).state == "0"  # type: ignore[union-attr]


async def test_the_power_number_is_never_the_one_set(hass: HomeAssistant) -> None:
    thresholds(hass, "0", "0")
    service = NumberService(hass).register()
    await set_count_threshold(hass)
    targets = [
        entity_id
        for call in service.calls
        for entity_id in (
            call["entity_id"] if isinstance(call["entity_id"], list) else [call["entity_id"]]
        )
    ]
    assert targets == [COUNT]


async def test_a_disabled_number_is_never_called(hass: HomeAssistant) -> None:
    register(
        hass,
        "number",
        COUNT_THRESHOLD_UNIQUE_ID,
        "test_boiler_count_threshold",
        disabled=True,
    )
    add_threshold(hass, "power", "0")
    service = NumberService(hass).register()
    assert await set_count_threshold(hass) is ThresholdResult.NOT_FOUND  # VT's count: not there
    assert service.calls == []


async def test_a_number_that_refuses_the_value_is_not_taken(hass: HomeAssistant) -> None:
    thresholds(hass, "0", "0")
    service = NumberService(hass, mode="refuse").register()
    assert await set_count_threshold(hass) is ThresholdResult.NOT_TAKEN
    assert len(service.calls) == 1
    assert hass.states.get(COUNT).state == "0"  # type: ignore[union-attr]


async def test_a_missing_service_is_not_taken_and_no_crash(hass: HomeAssistant) -> None:
    thresholds(hass, "0", "0")
    assert await set_count_threshold(hass) is ThresholdResult.NOT_TAKEN


async def test_a_number_that_ignores_the_value_is_not_taken_after_a_wait(
    hass: HomeAssistant,
) -> None:
    """The plugin waits up to 5 s for the state to read 1, and then says it was not taken."""
    thresholds(hass, "0", "0")
    service = NumberService(hass, mode="ignore").register()
    started = hass.loop.time()
    assert await set_count_threshold(hass) is ThresholdResult.NOT_TAKEN
    assert hass.loop.time() - started < 10.0
    assert len(service.calls) == 1


async def test_a_number_that_shows_another_value_is_not_taken(hass: HomeAssistant) -> None:
    """Read back, not assumed: a state of 2 is not the 1 that was asked for."""
    thresholds(hass, "0", "0")
    NumberService(hass, shown="2").register()
    assert await set_count_threshold(hass) is ThresholdResult.NOT_TAKEN


async def test_a_registry_that_cannot_be_read_touches_nothing(hass: HomeAssistant) -> None:
    thresholds(hass, "0", "0")
    service = NumberService(hass).register()
    with patch.object(er, "async_get", side_effect=RuntimeError("no registry")):
        result = await set_count_threshold(hass)
    assert result in (ThresholdResult.NOT_FOUND, ThresholdResult.NOT_KNOWN)
    assert service.calls == []


async def test_a_state_machine_that_cannot_be_read_touches_nothing(hass: HomeAssistant) -> None:
    thresholds(hass, "0", "0")
    service = NumberService(hass).register()
    with patch.object(StateMachine, "get", side_effect=RuntimeError("states broken")):
        result = await set_count_threshold(hass)
    assert result in (ThresholdResult.NOT_KNOWN, ThresholdResult.NOT_FOUND)
    assert service.calls == []


# --- the fake host itself: it must behave as the contract and the plan's facts say ----------------
#
# Later items' tests stand on ``DeciderApi`` and ``FakeBoiler``; these pin them to ``vtherm_api``
# 0.15.0's released contract (the real ``VThermAPI`` runs in them) and to the plan's facts M1-M13.


def other(answer: bool | None = None) -> OtherDecider:
    return OtherDecider(answer)


async def test_the_fake_api_follows_the_released_contract(hass: HomeAssistant) -> None:
    api = decider_api(hass)
    first = other()
    remove = api.register_central_boiler_decider(first)
    assert api.get_central_boiler_decider() is first
    with pytest.raises(CentralBoilerDeciderAlreadyRegisteredError):
        api.register_central_boiler_decider(other())
    remove()
    assert api.get_central_boiler_decider() is None
    remove()  # acts once
    second = other()
    api.register_central_boiler_decider(second)
    remove()  # does not remove another registration
    assert api.get_central_boiler_decider() is second
    api.supported = False
    with pytest.raises(CentralBoilerDeciderNotSupportedError):
        api.register_central_boiler_decider(other())
    with pytest.raises(CentralBoilerDeciderNotSupportedError):
        api.request_central_boiler_decision()


async def test_the_fake_boiler_asks_a_decider_with_the_state_before_the_decision(
    hass: HomeAssistant,
) -> None:
    api = decider_api(hass)
    seen: list[Any] = []

    class Spy:
        def decide_central_boiler(self, request: Any) -> bool | None:
            seen.append((request.threshold_decision, request.is_on))
            return True

    api.register_central_boiler_decider(Spy())
    await hass.async_block_till_done()
    api.boiler.decide()
    assert seen == [(False, None), (False, True)]
    assert api.boiler.commands == [True]  # the same result a second time sends nothing


async def test_the_fake_boiler_decides_after_the_caller_returns_and_refuses_inside(
    hass: HomeAssistant,
) -> None:
    api = decider_api(hass)
    inside: list[Exception] = []

    class Greedy:
        def decide_central_boiler(self, request: Any) -> bool | None:
            try:
                api.request_central_boiler_decision()
            except RuntimeError as err:
                inside.append(err)
            return None

    api.boiler.threshold_decision = True
    api.register_central_boiler_decider(Greedy())
    assert api.boiler.decisions == []
    await hass.async_block_till_done()
    assert len(api.boiler.decisions) == 1
    assert len(inside) == 1
    assert api.boiler.commands == [True]


async def test_the_fake_boiler_without_commands_is_not_configured(hass: HomeAssistant) -> None:
    api = decider_api(hass)
    api.boiler.has_activate = api.boiler.has_deactivate = False
    with pytest.raises(CentralBoilerDeciderNotConfiguredError):
        api.request_central_boiler_decision()
    api.boiler.has_deactivate = True
    api.request_central_boiler_decision()
    api.boiler.loaded = False
    with pytest.raises(CentralBoilerDeciderNotConfiguredError):
        api.request_central_boiler_decision()


@pytest.mark.parametrize(
    ("answer", "thresholds", "expected"),
    [(True, False, True), (False, True, False), (None, True, True), (None, False, False)],
)
async def test_the_fake_boiler_follows_a_bool_and_the_thresholds_otherwise(
    hass: HomeAssistant, answer: bool | None, thresholds: bool, expected: bool
) -> None:
    api = decider_api(hass)
    api.boiler.threshold_decision = thresholds
    api.register_central_boiler_decider(other(answer))
    await hass.async_block_till_done()
    assert api.boiler.is_on is expected
    assert api.boiler.commands == [expected]


@pytest.mark.parametrize("answer", [1, "on", 0, [], RuntimeError("x")], ids=repr)
async def test_the_fake_boiler_lets_the_thresholds_decide_on_a_bad_answer(
    hass: HomeAssistant, answer: Any
) -> None:
    api = decider_api(hass)

    class Odd:
        def decide_central_boiler(self, request: Any) -> Any:
            if isinstance(answer, Exception):
                raise answer
            return answer

    api.boiler.threshold_decision = True
    api.register_central_boiler_decider(Odd())
    await hass.async_block_till_done()
    assert api.boiler.commands == [True]


async def test_the_fake_boiler_keeps_a_waiting_start_and_false_cancels_it(
    hass: HomeAssistant,
) -> None:
    api = decider_api(hass)
    boiler = api.boiler
    decider = other(True)
    api.register_central_boiler_decider(decider)
    boiler.activation_delay_s = 60.0
    boiler.is_on = False
    boiler.decide()
    assert boiler.pending_start is True
    boiler.decide()  # "already scheduled": nothing new
    assert boiler.commands == []
    decider.answer = False
    boiler.decide()
    assert boiler.pending_start is False
    assert boiler.commands == []  # off already: nothing to switch off
    decider.answer = True
    boiler.decide()
    boiler.finish_delay()
    assert boiler.commands == [True]
    assert boiler.pending_start is False
    decider.answer = False
    boiler.decide()
    assert boiler.commands == [True, False]  # off at once, with no delay


async def test_the_fake_boiler_does_not_ask_while_starting_and_asks_when_done(
    hass: HomeAssistant,
) -> None:
    api = decider_api(hass)
    decider = other(True)
    api.boiler.starting = True
    api.register_central_boiler_decider(decider)
    api.request_central_boiler_decision()  # accepted even now
    await hass.async_block_till_done()
    assert decider.asked == 0
    assert api.boiler.commands == []
    api.boiler.finish_starting()
    assert decider.asked == 1
    assert api.boiler.commands == [True]


async def test_the_fake_boiler_keeps_the_boiler_while_its_configuration_is_unloaded(
    hass: HomeAssistant,
) -> None:
    api = decider_api(hass)
    decider = other(True)
    api.register_central_boiler_decider(decider)
    await hass.async_block_till_done()
    assert api.boiler.commands == [True]
    api.boiler.reload_central()
    decider.answer = False
    api.boiler.decide()
    assert api.boiler.commands == [True]
    api.boiler.central_loaded()
    assert api.boiler.is_on is False
    assert api.boiler.commands == [True, False]


async def test_the_fake_boiler_keeps_is_on_over_a_reload_unless_the_commands_changed(
    hass: HomeAssistant,
) -> None:
    """§17.8 (VT 88cda8f): a reload of VT's central configuration keeps ``is_on``; only changed
    commands make it unknown, and VT's next question then passes None."""
    api = decider_api(hass)
    decider = other(True)
    api.register_central_boiler_decider(decider)
    await hass.async_block_till_done()
    assert api.boiler.is_on is True
    api.boiler.reload_central()
    api.boiler.central_loaded()
    assert api.boiler.is_on is True
    assert api.boiler.decisions[-1].is_on is True  # the question of the reload: still on
    assert api.boiler.commands == [True]  # nothing sent again
    api.boiler.reload_central()
    api.boiler.central_loaded(commands_changed=True)
    assert api.boiler.decisions[-1].is_on is None
    assert api.boiler.commands == [True, True]  # unknown state: the start is sent again


async def test_a_command_failing_at_the_call_leaves_is_on_and_is_sent_again(
    hass: HomeAssistant,
) -> None:
    api = decider_api(hass)
    api.boiler.fail_command = "call"
    api.register_central_boiler_decider(other(True))
    await hass.async_block_till_done()
    assert api.boiler.is_on is None
    assert api.boiler.commands == [True]
    assert api.boiler.trace == []
    api.boiler.decide()
    assert api.boiler.commands == [True, True]
    api.boiler.fail_command = None
    api.boiler.decide()
    assert api.boiler.is_on is True
    assert api.boiler.trace == [True]


async def test_a_switch_failing_while_executing_still_sets_is_on_and_is_not_sent_again(
    hass: HomeAssistant,
) -> None:
    api = decider_api(hass)
    api.boiler.fail_command = "executing"
    api.register_central_boiler_decider(other(True))
    await hass.async_block_till_done()
    assert api.boiler.is_on is True
    assert api.boiler.commands == [True]
    assert api.boiler.trace == []
    assert api.boiler.burning is False
    api.boiler.decide()
    assert api.boiler.commands == [True]


@pytest.mark.parametrize("missing", ["activate", "deactivate"])
async def test_with_one_command_missing_nothing_is_sent_and_is_on_is_still_set(
    hass: HomeAssistant, missing: str
) -> None:
    api = decider_api(hass)
    api.boiler.has_activate = missing != "activate"
    api.boiler.has_deactivate = missing != "deactivate"
    decider = other(missing == "activate")
    api.register_central_boiler_decider(decider)
    await hass.async_block_till_done()
    assert api.boiler.commands == []
    assert api.boiler.is_on is (missing == "activate")


async def test_removing_the_decider_hands_the_boiler_to_the_thresholds(
    hass: HomeAssistant,
) -> None:
    api = decider_api(hass)
    api.boiler.threshold_decision = False
    remove = api.register_central_boiler_decider(other(True))
    await hass.async_block_till_done()
    assert api.boiler.is_on is True
    remove()
    await hass.async_block_till_done()
    assert api.boiler.is_on is False
    assert api.boiler.commands == [True, False]


async def test_recording_api_records_and_fails_as_told(hass: HomeAssistant) -> None:
    api = decider_api(hass, RecordingApi)
    api.fail_register = TypeError("no")
    with pytest.raises(TypeError):
        api.register_central_boiler_decider(other())
    api.fail_register = None
    api.register_central_boiler_decider(other())
    api.request_central_boiler_decision()
    api.fail_request = RuntimeError("no")
    with pytest.raises(RuntimeError):
        api.request_central_boiler_decision()
    assert api.calls == ["register", "register", "request", "request"]
