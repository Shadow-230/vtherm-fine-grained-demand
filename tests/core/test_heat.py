"""The law of the "Heat unavailable" sensor: ``core/heat.py``, pure, nothing raises.

Three functions and one state. ``asked`` takes one question of VT (its answer, the thresholds'
verdict, the command VT had sent before the question) and works out the boiler's command, ``step``
reads the pump and gives the verdict (the sensor, the reason, when the clock alone may change it),
``forget`` and ``new_pump`` are the two resets. Every case of a question, every verdict and every
reading of the pump is a test here, then whole sequences of them. The tests are written from the
rule, not from the code.

Times are seconds on one clock; the sequences' tests run each sequence twice, stepping every
second and stepping only where an event comes or the verdict's ``due`` says, and the two must give
the same verdict at every second.
"""

from __future__ import annotations

import dataclasses
import math
import random
from dataclasses import FrozenInstanceError, replace
from typing import Any, NamedTuple

import pytest

from custom_components.vtherm_zone_boiler_demand.core.heat import (
    PUMP_RUN_MAX_S,
    PUMP_STOP_MIN_S,
    PUMP_UNREADABLE_S,
    SAME_DECISION_S,
    START_PROOF_S,
    HeatReason,
    HeatState,
    HeatVerdict,
    Pump,
    asked,
    forget,
    new_pump,
    step,
)

OVERRUN = 300.0  # 5 min; the tests here pass it, they do not read the default

# --- the constants, the enums and the state -----------------------------------------------------


def test_the_constants_are_the_chosen_values() -> None:
    assert PUMP_RUN_MAX_S == 3600.0
    assert PUMP_STOP_MIN_S == 60.0
    assert PUMP_UNREADABLE_S == 120.0
    assert START_PROOF_S == 60.0
    assert SAME_DECISION_S == 1.0


def test_the_enums_values_are_the_translation_keys() -> None:
    """Each value of both has a text; the values are the keys of the sensor's states."""
    assert {member.value for member in Pump} == {"not_set", "running", "stopped", "unreadable"}
    assert {member.value for member in HeatReason} == {
        "boiler_on",
        "overrun",
        "pump_running",
        "minutes_over",
        "pump_stopped",
        "pump_too_long",
        "not_known",
    }
    assert Pump.NOT_SET == "not_set"
    assert HeatReason.NOT_KNOWN == "not_known"


def test_a_new_state_knows_nothing() -> None:
    state = HeatState()
    assert state.boiler is None
    assert state.decided is None
    assert state.off_since is None
    assert state.start_at is None
    assert state.proof_at is None
    assert state.start_lost is False
    assert state.gone is None
    assert state.pump is None
    assert state.pump_ran is False
    assert state.pump_stopped_at is None
    assert state.pump_lost_at is None
    assert tuple(field.name for field in dataclasses.fields(HeatState)) == (
        "boiler",
        "decided",
        "off_since",
        "start_at",
        "proof_at",
        "start_lost",
        "gone",
        "pump",
        "pump_ran",
        "pump_stopped_at",
        "pump_lost_at",
    )


def test_the_state_and_the_verdict_are_frozen() -> None:
    with pytest.raises(FrozenInstanceError):
        HeatState().boiler = True  # type: ignore[misc]
    verdict = HeatVerdict(None, HeatReason.NOT_KNOWN, None)
    with pytest.raises(FrozenInstanceError):
        verdict.unavailable = True  # type: ignore[misc]


# --- the helpers --------------------------------------------------------------------------------


def ask(
    state: HeatState,
    decided: bool | None,
    boiler: object,
    at: float,
    delay: object = 0.0,
    *,
    via: str = "answer",
) -> HeatState:
    """One question: D comes as the plugin's answer, or (``via="thresholds"``) as VT's thresholds
    with the answer None."""
    if via == "answer":
        return asked(state, decided, None, boiler, delay, at)  # type: ignore[arg-type]
    return asked(state, None, decided, boiler, delay, at)  # type: ignore[arg-type]


def stepped(
    state: HeatState, now: float | None, pump: Pump = Pump.NOT_SET, overrun_s: float = OVERRUN
) -> tuple[HeatState, HeatVerdict]:
    return step(state, pump, now, overrun_s)


def loaded(**changes: Any) -> HeatState:
    """A state with every field set, to prove what a row resets and what it keeps."""
    base = HeatState(
        boiler=True,
        decided=True,
        off_since=5.0,
        start_at=9.0,
        proof_at=70.0,
        start_lost=True,
        gone=HeatReason.MINUTES_OVER,
        pump=True,
        pump_ran=True,
        pump_stopped_at=3.0,
        pump_lost_at=4.0,
    )
    return replace(base, **changes)


def count_state(**changes: Any) -> HeatState:
    """The boiler off, a count running from 0 with no start to come."""
    return replace(HeatState(boiler=False, decided=False, off_since=0.0), **changes)


# --- ``asked``, row by row ------------------------------------------------------------------------
#
# The rows are the cases of a question in the order they are looked at: the first that fits decides.

BAD_ANSWERS: list[tuple[object, object]] = [
    (None, None),
    (1, None),
    ("on", "on"),
    (None, 1),
    (None, 0),
    ("True", None),
    (1.0, 1.0),
    ([], {}),
]
BAD_IDS = [
    "none-none",
    "int1-none",
    "on-on",
    "none-int1",
    "none-int0",
    "text-none",
    "floats",
    "lists",
]


@pytest.mark.parametrize(("answer", "thresholds"), BAD_ANSWERS, ids=BAD_IDS)
@pytest.mark.parametrize("boiler", [True, False, None], ids=["B-true", "B-false", "B-none"])
def test_row1_no_usable_answer_forgets_and_keeps_only_the_pump(
    answer: object, thresholds: object, boiler: object
) -> None:
    got = asked(loaded(), answer, thresholds, boiler, 0.0, 100.0)  # type: ignore[arg-type]
    assert got == HeatState(pump=True, pump_stopped_at=3.0, pump_lost_at=4.0)
    assert got == forget(loaded())
    _, verdict = stepped(got, 100.0)
    assert (verdict.unavailable, verdict.reason) == (None, HeatReason.NOT_KNOWN)


def test_forget_keeps_only_the_pumps_three_fields() -> None:
    assert forget(loaded()) == HeatState(pump=True, pump_stopped_at=3.0, pump_lost_at=4.0)
    assert forget(HeatState()) == HeatState()


def test_a_question_after_forget_is_a_new_count() -> None:
    state = forget(loaded())
    got = ask(state, False, True, 700.0)
    assert got.boiler is False
    assert got.off_since == 700.0
    assert got.start_lost is False


def test_an_answer_that_is_a_bool_wins_over_the_thresholds() -> None:
    got = asked(HeatState(), False, True, True, 0.0, 10.0)
    assert got.decided is False
    got = asked(HeatState(), True, False, True, 0.0, 10.0)
    assert got.decided is True


@pytest.mark.parametrize("decided", [True, False], ids=["thresholds-true", "thresholds-false"])
@pytest.mark.parametrize("answer", [None, 1, "on", 0.0], ids=["none", "int", "text", "float"])
def test_without_a_bool_answer_the_thresholds_decide(answer: object, decided: bool) -> None:
    got = asked(HeatState(), answer, decided, True, 0.0, 10.0)  # type: ignore[arg-type]
    assert got.decided is decided


def test_row2_vt_says_on_and_it_is_on_confirms_the_start() -> None:
    got = ask(loaded(decided=False), True, True, 100.0)
    assert got.boiler is True
    assert got.decided is True
    assert got.off_since is None
    assert got.start_at is None
    assert got.proof_at is None
    assert got.gone is None
    assert got.pump_ran is False
    assert got.start_lost is False
    assert (got.pump, got.pump_stopped_at, got.pump_lost_at) == (True, 3.0, 4.0)
    _, verdict = stepped(got, 100.0)
    assert (verdict.unavailable, verdict.reason, verdict.due) == (
        False,
        HeatReason.BOILER_ON,
        None,
    )


def test_row2_holds_when_the_thresholds_decide() -> None:
    got = ask(loaded(), True, True, 100.0, via="thresholds")
    assert got.boiler is True
    assert got.decided is True
    assert got.gone is None


def test_row3_the_same_stop_asked_again_within_a_second_is_one_decision() -> None:
    state = count_state(gone=HeatReason.MINUTES_OVER, pump_ran=True)
    for at in (1000.0, 1000.5, 1000.99):
        base = replace(state, off_since=1000.0)
        assert ask(base, False, True, at) == base


def test_row4_a_stop_asked_again_after_the_second_was_not_taken() -> None:
    base = count_state(off_since=1000.0, gone=HeatReason.MINUTES_OVER, pump_ran=True)
    got = ask(base, False, True, 1000.0 + SAME_DECISION_S)
    assert got.boiler is True
    assert got.decided is False
    assert got.start_lost is False  # plain ON: VT itself says the boiler is on
    assert got.off_since is None
    assert got.gone is None
    assert got.start_at is None
    assert got.proof_at is None
    assert got.pump_ran is False


def test_row4_again_while_the_boiler_is_on_stays_on() -> None:
    state = ask(count_state(off_since=0.0), False, True, 100.0)
    again = ask(state, False, True, 200.0)
    assert again == state
    assert again.boiler is True
    assert again.start_lost is False


def test_after_a_stop_that_was_not_taken_the_next_real_start_is_assumed_as_usual() -> None:
    state = ask(count_state(off_since=0.0), False, True, 100.0)
    state = ask(state, False, False, 900.0)  # VT stops it at last: a new count
    assert state.off_since == 900.0
    state = ask(state, True, False, 1500.0)
    state, verdict = stepped(state, 1500.0)
    assert state.boiler is True
    assert (verdict.unavailable, verdict.reason) == (False, HeatReason.BOILER_ON)


@pytest.mark.parametrize("before", [True, None], ids=["decided-true", "decided-none"])
def test_row5_a_stop_after_an_on_starts_a_new_count(before: bool | None) -> None:
    state = loaded(decided=before)
    got = ask(state, False, True, 800.0)
    assert got.boiler is False
    assert got.decided is False
    assert got.off_since == 800.0
    assert got.start_at is None
    assert got.proof_at is None
    assert got.gone is None
    assert got.start_lost is False
    assert got.pump_ran is True  # the pump was last seen running
    assert (got.pump, got.pump_stopped_at, got.pump_lost_at) == (True, 3.0, 4.0)


@pytest.mark.parametrize(
    ("pump", "ran"), [(True, True), (False, False), (None, False)], ids=["on", "off", "never"]
)
def test_new_count_takes_pump_ran_from_the_last_good_reading(pump: bool | None, ran: bool) -> None:
    got = ask(loaded(pump=pump, pump_ran=not ran), False, True, 800.0)
    assert got.pump_ran is ran


def test_row5_also_when_the_start_was_only_assumed_or_lost() -> None:
    pending = loaded(boiler=False, start_at=900.0, proof_at=960.0, start_lost=False)
    assumed = loaded(boiler=True, start_at=None, proof_at=960.0, start_lost=False)
    lost = loaded(boiler=False, start_at=None, proof_at=None, start_lost=True)
    for state in (pending, assumed, lost):
        got = ask(state, False, True, 1000.0)
        assert got.off_since == 1000.0, state
        assert got.boiler is False
        assert got.start_lost is False
        assert got.gone is None
        assert got.proof_at is None
        assert got.start_at is None


def test_row6_a_start_assumed_and_withdrawn_keeps_the_old_count() -> None:
    state = loaded(boiler=True, start_at=None, proof_at=160.0, off_since=0.0, start_lost=False)
    got = ask(state, False, False, 100.0)
    assert got.boiler is False
    assert got.off_since == 0.0
    assert got.gone is HeatReason.MINUTES_OVER
    assert got.pump_ran is True
    assert got.start_at is None
    assert got.proof_at is None
    assert got.start_lost is False  # before proof_at


def test_row6_after_the_proof_the_start_is_lost() -> None:
    state = loaded(boiler=True, start_at=None, proof_at=160.0, off_since=0.0, start_lost=False)
    got = ask(state, False, False, 160.0)
    assert got.start_lost is False  # every question that decides "off" clears a lost start
    assert got.off_since == 0.0
    assert got.gone is HeatReason.MINUTES_OVER


def test_row6_without_a_count_the_count_starts_now() -> None:
    state = loaded(boiler=True, start_at=None, proof_at=160.0, off_since=None, start_lost=False)
    got = ask(state, False, False, 100.0)
    assert got.boiler is False
    assert got.off_since == 100.0


@pytest.mark.parametrize("boiler", [False, None], ids=["B-false", "B-none"])
def test_row7_a_start_withdrawn_before_it_went_out_keeps_the_count(boiler: object) -> None:
    state = count_state(
        off_since=0.0,
        start_at=1060.0,
        proof_at=1120.0,
        gone=HeatReason.MINUTES_OVER,
        pump_ran=True,
    )
    got = ask(state, False, boiler, 1030.0)
    assert got.boiler is False
    assert got.start_at is None
    assert got.proof_at is None
    assert got.off_since == 0.0
    assert got.gone is HeatReason.MINUTES_OVER
    assert got.pump_ran is True


@pytest.mark.parametrize("boiler", [False, None], ids=["B-false", "B-none"])
@pytest.mark.parametrize(
    "state",
    [
        HeatState(),
        loaded(boiler=True, proof_at=None, start_at=None, start_lost=False),
        loaded(boiler=True, proof_at=None, start_at=None, start_lost=True),
    ],
    ids=["new", "on-confirmed", "stop-not-taken"],
)
def test_row8_anything_else_is_a_new_count(state: HeatState, boiler: object) -> None:
    got = ask(state, False, boiler, 900.0)
    assert got.boiler is False
    assert got.off_since == 900.0
    assert got.gone is None
    assert got.start_at is None
    assert got.proof_at is None
    assert got.start_lost is False
    assert got.pump_ran is (state.pump is True)


def test_row8_a_command_that_is_not_known_does_not_withdraw_an_assumed_start() -> None:
    """Row 6 needs B False: with no command known the question is row 8's, a new count."""
    state = loaded(boiler=True, start_at=None, proof_at=160.0, off_since=0.0, start_lost=False)
    got = ask(state, False, None, 100.0)
    assert got.boiler is False
    assert got.off_since == 100.0
    assert got.gone is None


def test_row9_a_start_that_was_not_sent_is_refuted_at_the_proof() -> None:
    state = loaded(boiler=True, start_at=None, proof_at=160.0, off_since=0.0, start_lost=False)
    got = ask(state, True, False, 160.0)
    assert got.boiler is False
    assert got.start_lost is True
    assert got.off_since == 0.0
    assert got.gone is HeatReason.MINUTES_OVER
    assert got.pump_ran is True
    assert got.start_at is None
    assert got.proof_at is None
    assert got.decided is True


def test_row9_without_a_count_the_count_starts_now() -> None:
    state = loaded(boiler=True, start_at=None, proof_at=160.0, off_since=None, start_lost=False)
    got = ask(state, True, False, 170.0)
    assert got.boiler is False
    assert got.off_since == 170.0
    assert got.start_lost is True


@pytest.mark.parametrize("boiler", [False, None], ids=["B-false", "B-none"])
def test_row10_before_the_proof_a_start_is_neither_refuted_nor_repeated(boiler: object) -> None:
    state = loaded(boiler=True, start_at=None, proof_at=160.0, off_since=0.0, start_lost=False)
    got = ask(state, True, boiler, 159.0)
    assert got == replace(state, decided=True)


@pytest.mark.parametrize("boiler", [False, None], ids=["B-false", "B-none"])
def test_row10_a_lost_start_is_not_assumed_again(boiler: object) -> None:
    state = loaded(boiler=False, start_at=None, proof_at=None, start_lost=True)
    got = ask(state, True, boiler, 5000.0)
    assert got == replace(state, decided=True)


def refuted_start(delay: float = 0.0) -> HeatState:
    """A count that ran out (on), a start decided at 1000 and refuted at its proof: on again, the
    start lost."""
    state = ask(count_state(gone=HeatReason.MINUTES_OVER), True, False, 1000.0, delay)
    state, _ = stepped(state, 1000.0 + delay)
    assert state.boiler is True
    state = ask(state, True, False, 1000.0 + delay + START_PROOF_S, delay)
    assert state.start_lost is True
    state, verdict = stepped(state, 1000.0 + delay + START_PROOF_S)
    assert (verdict.unavailable, verdict.reason) == (True, HeatReason.MINUTES_OVER)
    return state


@pytest.mark.parametrize("delay", [0.0, 60.0], ids=["delay-0", "delay-60"])
@pytest.mark.parametrize("how", ["answer", "thresholds"])
def test_a_start_after_a_decided_stop_is_a_new_attempt_a_day_later(delay: float, how: str) -> None:
    """A start refuted (the sensor is on again), then decided off, then a day later the thresholds
    say heat with the boiler off: a start is assumed at its delay and the sensor goes off."""
    state = refuted_start(delay)
    assert state.start_lost is True
    state = ask(state, False, False, 1500.0, delay, via=how)  # decided off: nothing lost any more
    assert state.start_lost is False
    state, verdict = stepped(state, 1500.0)
    assert verdict.unavailable is True
    day = 1500.0 + 86400.0
    state = ask(state, True, False, day, delay, via=how)
    assert state.start_at == day + delay
    assert state.proof_at == day + delay + START_PROOF_S
    state, verdict = stepped(state, day)
    if delay:
        assert (verdict.unavailable, verdict.reason) == (True, HeatReason.MINUTES_OVER)
        assert verdict.due == day + delay
    state, verdict = stepped(state, day + delay)
    assert (verdict.unavailable, verdict.reason) == (False, HeatReason.BOILER_ON)


def test_a_lost_start_inside_one_unbroken_heat_decision_stays_remembered_until_vt_says_on() -> None:
    state = refuted_start()
    for at in (1200.0, 5000.0, 90000.0):
        state = ask(state, True, False, at)
        assert state.start_lost is True
        assert state.start_at is None
        state, verdict = stepped(state, at)
        assert verdict.unavailable is True
    state = ask(state, True, None, 100000.0)
    assert state.start_lost is True
    state = ask(state, True, True, 100100.0)  # VT says on
    assert state.start_lost is False
    assert state.boiler is True


def test_a_lost_start_is_forgotten_by_a_decided_stop_whichever_the_command() -> None:
    for boiler in (False, None, True):
        state = ask(refuted_start(), False, boiler, 2000.0)
        assert state.start_lost is False, boiler


def test_row10_a_start_with_no_bool_command_never_refutes() -> None:
    """B None never refutes, however late the question (row 10)."""
    state = ask(count_state(), True, False, 1000.0)
    state, _ = stepped(state, 1000.0)
    assert state.boiler is True
    for at in (1060.0, 2000.0, 100000.0):
        state = ask(state, True, None, at)
        assert state.boiler is True
        assert state.start_lost is False


def test_row11_vt_has_not_started_what_was_on_confirmed_a_new_count_then_a_start() -> None:
    state = loaded(boiler=True, proof_at=None, start_at=None, start_lost=False, pump=False)
    got = ask(state, True, False, 500.0, 60.0)
    assert got.boiler is False
    assert got.off_since == 500.0
    assert got.gone is None
    assert got.pump_ran is False
    assert got.start_at == 560.0
    assert got.proof_at == 560.0 + START_PROOF_S


def test_row12_vt_still_wants_on_and_it_is_on_changes_nothing() -> None:
    state = ask(HeatState(), True, True, 0.0)
    got = ask(state, True, None, 500.0)
    assert got == state


def test_row13_the_first_question_with_a_start_counts_and_starts() -> None:
    got = ask(HeatState(), True, False, 40.0, 0.0)
    assert got.boiler is False
    assert got.off_since == 40.0
    assert got.start_at == 40.0
    assert got.proof_at == 40.0 + START_PROOF_S
    assert got.start_lost is False


def test_row14_a_start_with_no_command_known_only_starts() -> None:
    got = ask(HeatState(), True, None, 40.0, 60.0)
    assert got.boiler is None
    assert got.off_since is None
    assert got.start_at == 100.0
    assert got.proof_at == 100.0 + START_PROOF_S
    assert got.decided is True


def test_row15_a_start_in_a_count_keeps_the_count_and_the_latch() -> None:
    state = count_state(gone=HeatReason.PUMP_STOPPED, pump_ran=True, off_since=0.0)
    got = ask(state, True, False, 1000.0, 30.0)
    assert got.boiler is False
    assert got.off_since == 0.0
    assert got.gone is HeatReason.PUMP_STOPPED
    assert got.pump_ran is True
    assert got.start_at == 1030.0
    assert got.proof_at == 1030.0 + START_PROOF_S


@pytest.mark.parametrize("delay", [0.0, 30.5, 600.0, 60], ids=["0", "30.5", "600", "int60"])
def test_a_known_delay_sets_the_start_and_its_proof(delay: float) -> None:
    got = ask(count_state(), True, False, 1000.0, delay)
    assert got.start_at == 1000.0 + delay
    assert got.proof_at == 1000.0 + delay + START_PROOF_S


@pytest.mark.parametrize(
    "delay",
    [None, math.nan, -1.0, 601.0, math.inf, -math.inf, "60", [], 10**400],
    ids=["none", "nan", "minus1", "601", "inf", "minus-inf", "text", "list", "huge-int"],
)
def test_an_unknown_delay_starts_at_once_and_is_proven_only_after_600_s(delay: object) -> None:
    """The cautious side: the heat is counted as available sooner (start now), and the start is
    taken as lost only 600 s plus the proof's minute after the question."""
    got = ask(count_state(), True, False, 1000.0, delay)
    assert got.start_at == 1000.0
    assert got.proof_at == 1000.0 + 600.0 + START_PROOF_S
    after, verdict = stepped(got, 1000.0)
    assert (verdict.unavailable, verdict.reason) == (False, HeatReason.BOILER_ON)
    # not refuted a second before, refuted at the proof
    early = ask(after, True, False, 1659.0, delay)
    assert early.boiler is True
    assert early.start_lost is False
    late = ask(after, True, False, 1660.0, delay)
    assert late.boiler is False
    assert late.start_lost is True


@pytest.mark.parametrize("delay", [0.0, 60.0], ids=["delay-0", "delay-60"])
def test_a_start_is_refuted_at_the_proof_and_not_a_second_before(delay: float) -> None:
    state = ask(count_state(gone=HeatReason.MINUTES_OVER), True, False, 1000.0, delay)
    proof = 1000.0 + delay + START_PROOF_S
    assert state.proof_at == proof
    state, _ = stepped(state, 1000.0 + delay)
    assert state.boiler is True
    nothing = ask(state, True, False, proof - 1.0, delay)
    assert nothing.boiler is True
    assert nothing.start_lost is False
    refuted = ask(state, True, False, proof, delay)
    assert refuted.boiler is False
    assert refuted.start_lost is True
    assert refuted.gone is HeatReason.MINUTES_OVER


def test_asked_never_changes_the_state_it_was_given() -> None:
    state = loaded()
    before = dataclasses.asdict(state)
    ask(state, False, True, 100.0)
    ask(state, True, False, 100.0)
    ask(state, None, None, 100.0)
    assert dataclasses.asdict(state) == before


@pytest.mark.parametrize("boiler", [1, 0, "on", "off", [], 1.0, math.nan], ids=repr)
def test_a_command_that_is_no_bool_is_no_command(boiler: object) -> None:
    """B is a bool or nothing: 1 and "on" are not a boolean, so a stop asked with them is row 8's
    (a new count), a start with them never refutes and never confirms."""
    got = ask(ask(HeatState(), True, True, 0.0), False, boiler, 500.0)
    assert got.boiler is False
    assert got.off_since == 500.0
    started = ask(count_state(), True, boiler, 500.0)
    assert started.boiler is False
    assert started.start_at == 500.0


# --- ``step`` -------------------------------------------------------------------------------------


def test_step_with_no_clock_changes_nothing_and_knows_nothing() -> None:
    state = loaded(start_at=0.0)
    got, verdict = stepped(state, None, Pump.RUNNING)
    assert got == state
    assert (verdict.unavailable, verdict.reason, verdict.due) == (
        None,
        HeatReason.NOT_KNOWN,
        None,
    )


@pytest.mark.parametrize("now", [math.nan, math.inf, -math.inf, "x", 10**400], ids=repr)
def test_step_with_a_clock_that_is_no_number_does_not_crash(now: object) -> None:
    got, verdict = step(count_state(), Pump.NOT_SET, now, OVERRUN)  # type: ignore[arg-type]
    assert isinstance(got, HeatState)
    assert isinstance(verdict, HeatVerdict)


def test_step_2_a_start_that_is_due_is_assumed_and_keeps_the_count() -> None:
    state = count_state(
        start_at=100.0, proof_at=160.0, gone=HeatReason.MINUTES_OVER, pump_ran=True, off_since=0.0
    )
    got, verdict = stepped(state, 100.0)
    assert got.boiler is True
    assert got.start_at is None
    assert got.off_since == 0.0
    assert got.gone is HeatReason.MINUTES_OVER
    assert got.pump_ran is True
    assert got.proof_at == 160.0
    assert (verdict.unavailable, verdict.reason) == (False, HeatReason.BOILER_ON)


def test_step_2_a_start_not_yet_due_waits() -> None:
    state = count_state(start_at=100.0, proof_at=160.0, gone=HeatReason.MINUTES_OVER)
    got, verdict = stepped(state, 99.0)
    assert got.boiler is False
    assert got.start_at == 100.0
    assert (verdict.unavailable, verdict.reason, verdict.due) == (
        True,
        HeatReason.MINUTES_OVER,
        100.0,
    )


# the verdicts, row by row: the first that fits is given


def test_verdict_row1_boiler_unknown_gives_unknown_and_wakes_at_the_start() -> None:
    _, verdict = stepped(HeatState(start_at=60.0), 0.0, Pump.RUNNING)
    assert (verdict.unavailable, verdict.reason, verdict.due) == (
        None,
        HeatReason.NOT_KNOWN,
        60.0,
    )
    _, verdict = stepped(HeatState(), 0.0)
    assert (verdict.unavailable, verdict.reason, verdict.due) == (None, HeatReason.NOT_KNOWN, None)


def test_verdict_row2_boiler_on_is_off_whatever_else_is_known() -> None:
    state = loaded(boiler=True, start_at=None, pump=False, pump_stopped_at=0.0)
    got, verdict = stepped(state, 100000.0, Pump.STOPPED)
    assert (verdict.unavailable, verdict.reason, verdict.due) == (
        False,
        HeatReason.BOILER_ON,
        None,
    )
    assert got.gone is state.gone  # nothing is latched


@pytest.mark.parametrize(
    "gone",
    [HeatReason.MINUTES_OVER, HeatReason.PUMP_STOPPED, HeatReason.PUMP_TOO_LONG],
    ids=lambda reason: reason.value,
)
def test_verdict_row3_the_latch_keeps_the_sensor_on_until_the_start(gone: HeatReason) -> None:
    state = count_state(gone=gone, start_at=500.0, pump=True, pump_ran=True)
    got, verdict = stepped(state, 100.0, Pump.RUNNING)
    assert (verdict.unavailable, verdict.reason, verdict.due) == (True, gone, 500.0)
    assert got.gone is gone
    _, verdict = stepped(count_state(gone=gone), 100.0)
    assert verdict.due is None


def test_verdict_row4_the_minutes_over_latch_at_the_limit() -> None:
    state = count_state()
    got, verdict = stepped(state, OVERRUN)
    assert (verdict.unavailable, verdict.reason, verdict.due) == (
        True,
        HeatReason.MINUTES_OVER,
        None,
    )
    assert got.gone is HeatReason.MINUTES_OVER
    _, verdict = stepped(replace(state, start_at=900.0), OVERRUN)
    assert verdict.due == 900.0


def test_verdict_row5_the_minutes_count_off_until_the_limit() -> None:
    state = count_state()
    got, verdict = stepped(state, OVERRUN - 1.0)
    assert (verdict.unavailable, verdict.reason, verdict.due) == (
        False,
        HeatReason.OVERRUN,
        OVERRUN,
    )
    assert got.gone is None
    _, verdict = stepped(replace(state, start_at=100.0), 50.0)
    assert verdict.due == 100.0  # the earliest of the limit and the start


def test_verdict_row6_a_pump_running_for_an_hour_ends_the_heat() -> None:
    state = count_state(pump=True, pump_ran=True)
    got, verdict = stepped(state, PUMP_RUN_MAX_S - 1.0, Pump.RUNNING)
    assert (verdict.unavailable, verdict.reason, verdict.due) == (
        False,
        HeatReason.PUMP_RUNNING,
        PUMP_RUN_MAX_S,
    )
    got, verdict = stepped(state, PUMP_RUN_MAX_S, Pump.RUNNING)
    assert (verdict.unavailable, verdict.reason) == (True, HeatReason.PUMP_TOO_LONG)
    assert got.gone is HeatReason.PUMP_TOO_LONG


def test_verdict_row6_goes_before_a_short_stop() -> None:
    state = count_state(pump=False, pump_ran=True, pump_stopped_at=PUMP_RUN_MAX_S - 10.0)
    _, verdict = stepped(state, PUMP_RUN_MAX_S, Pump.STOPPED)
    assert (verdict.unavailable, verdict.reason) == (True, HeatReason.PUMP_TOO_LONG)


def test_verdict_row7_an_unreadable_pump_decides_for_two_minutes() -> None:
    state = count_state(pump=True, pump_ran=True, pump_lost_at=10.0)
    _, verdict = stepped(state, 10.0 + PUMP_UNREADABLE_S - 1.0, Pump.UNREADABLE, overrun_s=0.0)
    assert (verdict.unavailable, verdict.reason, verdict.due) == (
        False,
        HeatReason.OVERRUN,
        10.0 + PUMP_UNREADABLE_S,
    )
    _, verdict = stepped(replace(state, start_at=100.0), 50.0, Pump.UNREADABLE, overrun_s=0.0)
    assert verdict.due == 100.0


def test_verdict_row7_then_the_minutes_decide() -> None:
    state = count_state(pump=True, pump_ran=True, pump_lost_at=10.0)
    got, verdict = stepped(state, 10.0 + PUMP_UNREADABLE_S, Pump.UNREADABLE, overrun_s=0.0)
    assert (verdict.unavailable, verdict.reason) == (True, HeatReason.MINUTES_OVER)
    assert got.gone is HeatReason.MINUTES_OVER


def test_verdict_row8_a_pump_stopped_for_a_minute_ends_the_heat() -> None:
    state = count_state(pump=False, pump_ran=True, pump_stopped_at=100.0)
    got, verdict = stepped(state, 100.0 + PUMP_STOP_MIN_S, Pump.STOPPED)
    assert (verdict.unavailable, verdict.reason, verdict.due) == (
        True,
        HeatReason.PUMP_STOPPED,
        None,
    )
    assert got.gone is HeatReason.PUMP_STOPPED


def test_verdict_row9_a_pump_just_stopped_is_still_the_overrun() -> None:
    state = count_state(pump=False, pump_ran=True, pump_stopped_at=100.0)
    got, verdict = stepped(state, 100.0 + PUMP_STOP_MIN_S - 1.0, Pump.STOPPED)
    assert (verdict.unavailable, verdict.reason, verdict.due) == (
        False,
        HeatReason.OVERRUN,
        100.0 + PUMP_STOP_MIN_S,
    )
    assert got.gone is None
    _, verdict = stepped(replace(state, start_at=130.0), 120.0, Pump.STOPPED)
    assert verdict.due == 130.0


def test_verdict_row10_a_running_pump_holds_the_sensor_off() -> None:
    state = count_state(pump=True, pump_ran=True)
    _, verdict = stepped(state, 1000.0, Pump.RUNNING, overrun_s=0.0)
    assert (verdict.unavailable, verdict.reason, verdict.due) == (
        False,
        HeatReason.PUMP_RUNNING,
        PUMP_RUN_MAX_S,
    )
    _, verdict = stepped(replace(state, start_at=2000.0), 1000.0, Pump.RUNNING, overrun_s=0.0)
    assert verdict.due == 2000.0


def test_every_limit_is_reached_at_equality() -> None:
    """The minutes, the pump's hour, its stop, the unreadable pump: on at the instant, off a second
    before."""
    cases: list[tuple[HeatState, Pump, float, float]] = [
        (count_state(), Pump.NOT_SET, OVERRUN, OVERRUN),
        (count_state(pump=True, pump_ran=True), Pump.RUNNING, 0.0, PUMP_RUN_MAX_S),
        (
            count_state(pump=False, pump_ran=True, pump_stopped_at=10.0),
            Pump.STOPPED,
            0.0,
            10.0 + PUMP_STOP_MIN_S,
        ),
        (
            count_state(pump=True, pump_ran=True, pump_lost_at=10.0),
            Pump.UNREADABLE,
            0.0,
            10.0 + PUMP_UNREADABLE_S,
        ),
    ]
    for state, reading, overrun, moment in cases:
        _, before = stepped(state, moment - 1.0, reading, overrun)
        _, at = stepped(state, moment, reading, overrun)
        assert before.unavailable is False, reading
        assert at.unavailable is True, reading


@pytest.mark.parametrize("minutes_s", [0.0, 60.0, 300.0, 3600.0], ids=["0", "60", "300", "3600"])
def test_without_a_pump_the_sensor_is_on_exactly_at_the_limit(minutes_s: float) -> None:
    state = ask(ask(HeatState(), True, True, -100.0), False, True, 0.0)
    off, verdict = stepped(state, 0.0, Pump.NOT_SET, minutes_s)
    if minutes_s == 0.0:
        assert verdict.unavailable is True  # on in the same step
    else:
        assert verdict.unavailable is False
        _, before = stepped(off, minutes_s - 1.0, Pump.NOT_SET, minutes_s)
        assert before.unavailable is False
    _, at = stepped(off, minutes_s, Pump.NOT_SET, minutes_s)
    assert (at.unavailable, at.reason) == (True, HeatReason.MINUTES_OVER)


@pytest.mark.parametrize(
    "overrun",
    [math.nan, -1.0, 3601.0, math.inf, -math.inf, None, "300", []],
    ids=["nan", "minus1", "3601", "inf", "minus-inf", "none", "text", "list"],
)
def test_a_wrong_overrun_counts_as_an_hour(overrun: object) -> None:
    state = ask(ask(HeatState(), True, True, -100.0), False, True, 0.0)
    _, before = step(state, Pump.NOT_SET, PUMP_RUN_MAX_S - 1.0, overrun)  # type: ignore[arg-type]
    assert (before.unavailable, before.reason) == (False, HeatReason.OVERRUN)
    _, early = step(state, Pump.NOT_SET, OVERRUN + 1.0, overrun)  # type: ignore[arg-type]
    assert early.unavailable is False
    _, at = step(state, Pump.NOT_SET, PUMP_RUN_MAX_S, overrun)  # type: ignore[arg-type]
    assert at.unavailable is True


# the pump's reading


def test_reading_not_set_clears_the_pumps_three_fields() -> None:
    state = count_state(pump=True, pump_stopped_at=10.0, pump_lost_at=20.0, pump_ran=True)
    got, _ = stepped(state, 50.0, Pump.NOT_SET)
    assert (got.pump, got.pump_stopped_at, got.pump_lost_at) == (None, None, None)


def test_with_no_pump_chosen_the_minutes_count_even_if_the_pump_ran() -> None:
    state = count_state(pump_ran=True)
    _, verdict = stepped(state, OVERRUN, Pump.NOT_SET)
    assert (verdict.unavailable, verdict.reason) == (True, HeatReason.MINUTES_OVER)


def test_reading_stopped_keeps_the_first_moment_of_the_stop() -> None:
    state = count_state(pump=True, pump_ran=True, pump_lost_at=5.0)
    first, _ = stepped(state, 100.0, Pump.STOPPED)
    assert first.pump is False
    assert first.pump_stopped_at == 100.0
    assert first.pump_lost_at is None
    second, _ = stepped(first, 130.0, Pump.STOPPED)
    assert second.pump_stopped_at == 100.0


def test_reading_unreadable_keeps_the_rest_and_the_first_moment() -> None:
    state = count_state(pump=True, pump_ran=True, pump_stopped_at=None)
    first, _ = stepped(state, 100.0, Pump.UNREADABLE)
    assert first.pump_lost_at == 100.0
    assert first.pump is True
    assert first.pump_ran is True
    second, _ = stepped(first, 130.0, Pump.UNREADABLE)
    assert second.pump_lost_at == 100.0
    stopped = count_state(pump=False, pump_ran=True, pump_stopped_at=50.0)
    got, _ = stepped(stopped, 100.0, Pump.UNREADABLE)
    assert got.pump is False
    assert got.pump_stopped_at == 50.0
    assert got.pump_lost_at == 100.0


def test_reading_running_clears_the_stop_and_the_loss_and_notes_the_pump_ran() -> None:
    state = count_state(pump=False, pump_ran=False, pump_stopped_at=10.0, pump_lost_at=5.0)
    got, _ = stepped(state, 100.0, Pump.RUNNING)
    assert got.pump is True
    assert got.pump_stopped_at is None
    assert got.pump_lost_at is None
    assert got.pump_ran is True  # a count, no latch, before the limit


@pytest.mark.parametrize(
    "changes",
    [
        {"off_since": None},
        {"gone": HeatReason.PUMP_STOPPED},
    ],
    ids=["no-count", "latched"],
)
def test_reading_running_notes_the_pump_ran_only_inside_a_count(changes: dict[str, Any]) -> None:
    state = count_state(pump=False, pump_ran=False, **changes)
    got, _ = stepped(state, 100.0, Pump.RUNNING)
    assert got.pump_ran is False


def test_reading_running_after_the_limit_does_not_note_the_pump_ran() -> None:
    state = count_state(pump=False, pump_ran=False)
    got, _ = stepped(state, OVERRUN, Pump.RUNNING)
    assert got.pump_ran is False
    got, _ = stepped(state, OVERRUN - 1.0, Pump.RUNNING)
    assert got.pump_ran is True


def undone() -> HeatState:
    """The minutes counted only because a running pump could not be read."""
    return count_state(
        gone=HeatReason.MINUTES_OVER,
        pump_ran=True,
        pump=True,
        pump_lost_at=100.0,
    )


def test_reading_running_undoes_the_minutes_that_counted_for_an_unreadable_pump() -> None:
    got, verdict = stepped(undone(), 400.0, Pump.RUNNING)
    assert got.gone is None
    assert got.pump_lost_at is None
    assert (verdict.unavailable, verdict.reason) == (False, HeatReason.PUMP_RUNNING)


@pytest.mark.parametrize(
    ("changes", "now"),
    [
        ({"gone": HeatReason.PUMP_STOPPED}, 400.0),
        ({"pump_ran": False}, 400.0),
        ({"pump": False}, 400.0),
        ({"pump": None}, 400.0),
        ({"pump_lost_at": None}, 400.0),
        ({}, PUMP_RUN_MAX_S),
    ],
    ids=["other-latch", "pump-did-not-run", "last-was-stopped", "never-read", "never-lost", "hour"],
)
def test_the_undoing_needs_every_condition(changes: dict[str, Any], now: float) -> None:
    got, verdict = stepped(replace(undone(), **changes), now, Pump.RUNNING)
    assert got.gone is not None
    assert verdict.unavailable is True


def test_a_pump_that_was_not_running_at_the_switching_off_leaves_the_minutes() -> None:
    """When the pump was not seen running at or after the switching off, the minutes count whatever
    the pump does now."""
    state = count_state(pump=False, pump_ran=False, pump_stopped_at=-500.0)
    _, verdict = stepped(state, 100.0, Pump.STOPPED)
    assert (verdict.unavailable, verdict.reason) == (False, HeatReason.OVERRUN)
    _, verdict = stepped(state, OVERRUN, Pump.STOPPED)
    assert (verdict.unavailable, verdict.reason) == (True, HeatReason.MINUTES_OVER)


# --- ``new_pump`` ------------------------------------------------------------------------------


def test_new_pump_forgets_the_pump_and_keeps_the_count_the_latch_and_pump_ran() -> None:
    state = loaded()
    got = new_pump(state)
    assert got == replace(state, pump=None, pump_stopped_at=None, pump_lost_at=None)
    assert got.off_since == state.off_since
    assert got.gone is state.gone
    assert got.pump_ran is True


# --- whole sequences of questions and pump changes ------------------------------------------------

Event = tuple[Any, ...]


def q(
    t: int, decided: bool | None, boiler: bool | None, delay: object = 0.0, via: str = "answer"
) -> Event:
    """A question of VT at t: the answer (or the thresholds when ``via`` says), VT's command, VT's
    delay."""
    if via == "answer":
        return ("q", t, decided, None, boiler, delay)
    return ("q", t, None, decided, boiler, delay)


def p(t: int, reading: Pump) -> Event:
    """The pump's reading changes at t."""
    return ("p", t, reading)


class Trace(NamedTuple):
    verdicts: dict[int, tuple[bool | None, HeatReason]]
    states: dict[int, HeatState]


def run(events: list[Event], overrun_s: float, horizon: int, *, every_second: bool) -> Trace:
    """Play the events through ``asked`` and ``step`` the way the runtime does: each question and
    each change of the pump is followed by a step; between them the clock steps every second, or
    only where the last verdict's ``due`` says."""
    by_time: dict[int, list[Event]] = {}
    for event in events:
        by_time.setdefault(event[1], []).append(event)
    state = HeatState()
    reading = Pump.NOT_SET
    verdict = HeatVerdict(None, HeatReason.NOT_KNOWN, None)
    verdicts: dict[int, tuple[bool | None, HeatReason]] = {}
    states: dict[int, HeatState] = {}
    for now in range(min(by_time), horizon + 1):
        acted = False
        for event in by_time.get(now, []):
            if event[0] == "q":
                state = asked(state, event[2], event[3], event[4], event[5], float(now))
            else:
                reading = event[2]
            state, verdict = step(state, reading, float(now), overrun_s)
            acted = True
        if not acted and (every_second or (verdict.due is not None and verdict.due <= now)):
            state, verdict = step(state, reading, float(now), overrun_s)
        verdicts[now] = (verdict.unavailable, verdict.reason)
        states[now] = state
    return Trace(verdicts, states)


Expected = list[tuple[int, bool | None, HeatReason | None]]
ON = True
OFF = False
BOILER_ON = HeatReason.BOILER_ON
OVERRUN_R = HeatReason.OVERRUN
RUNNING = HeatReason.PUMP_RUNNING
MINUTES = HeatReason.MINUTES_OVER
STOPPED_R = HeatReason.PUMP_STOPPED
TOO_LONG = HeatReason.PUMP_TOO_LONG
T, F = True, False


class Seq(NamedTuple):
    events: list[Event]
    overrun_s: float
    expected: Expected
    horizon: int = 5000


SEQUENCES: dict[str, Seq] = {
    # a: q T/F at 0, q T/T at 100, q F/T at 1000, q F/F at 1100 -> the count is not restarted
    "a": Seq(
        [q(0, T, F), q(100, T, T), q(1000, F, T), q(1100, F, F)],
        300.0,
        [
            (0, OFF, BOILER_ON),
            (100, OFF, BOILER_ON),
            (999, OFF, BOILER_ON),
            (1000, OFF, OVERRUN_R),
            (1100, OFF, OVERRUN_R),
            (1299, OFF, OVERRUN_R),
            (1300, ON, MINUTES),
            (5000, ON, MINUTES),
        ],
    ),
    # b: the stop never taken, 0 min
    "b": Seq(
        [
            q(0, F, T),
            q(100, F, T),
            q(200, F, T),
            q(300, F, T, via="thresholds"),
            q(900, F, F),
        ],
        0.0,
        [
            (0, ON, MINUTES),
            (99, ON, MINUTES),
            (100, OFF, BOILER_ON),
            (200, OFF, BOILER_ON),
            (300, OFF, BOILER_ON),
            (899, OFF, BOILER_ON),
            (900, ON, MINUTES),
        ],
    ),
    # c: b with 1 min
    "c1": Seq(
        [q(0, F, T), q(100, F, T), q(200, F, T), q(300, F, T, via="thresholds"), q(900, F, F)],
        60.0,
        [
            (0, OFF, OVERRUN_R),
            (59, OFF, OVERRUN_R),
            (60, ON, MINUTES),
            (99, ON, MINUTES),
            (100, OFF, BOILER_ON),
            (899, OFF, BOILER_ON),
            (900, OFF, OVERRUN_R),
            (959, OFF, OVERRUN_R),
            (960, ON, MINUTES),
        ],
    ),
    # c: b with 5 min
    "c5": Seq(
        [q(0, F, T), q(100, F, T), q(200, F, T), q(300, F, T, via="thresholds"), q(900, F, F)],
        300.0,
        [
            (0, OFF, OVERRUN_R),
            (99, OFF, OVERRUN_R),
            (100, OFF, BOILER_ON),
            (299, OFF, BOILER_ON),
            (300, OFF, BOILER_ON),
            (899, OFF, BOILER_ON),
            (900, OFF, OVERRUN_R),
            (1199, OFF, OVERRUN_R),
            (1200, ON, MINUTES),
        ],
    ),
    # d: b with a pump that runs and stops at 150
    "d": Seq(
        [
            p(-10, Pump.RUNNING),
            q(0, F, T),
            q(100, F, T),
            p(150, Pump.STOPPED),
            q(900, F, F),
        ],
        0.0,
        [
            (0, OFF, RUNNING),
            (99, OFF, RUNNING),
            (100, OFF, BOILER_ON),
            (150, OFF, BOILER_ON),
            (899, OFF, BOILER_ON),
            (900, ON, MINUTES),
            (2000, ON, MINUTES),
        ],
    ),
    # f: the start never sent, the sensor on
    "f": Seq(
        [q(0, F, T), q(1000, T, F), q(1100, T, F), q(1200, T, F), q(1300, T, F)],
        300.0,
        [
            (299, OFF, OVERRUN_R),
            (300, ON, MINUTES),
            (999, ON, MINUTES),
            (1000, OFF, BOILER_ON),
            (1059, OFF, BOILER_ON),
            (1099, OFF, BOILER_ON),
            (1100, ON, MINUTES),
            (1200, ON, MINUTES),
            (1300, ON, MINUTES),
            (5000, ON, MINUTES),
        ],
    ),
    # g: f, then VT gets it out: q T/T at 1400, q F/T at 2000
    "g": Seq(
        [
            q(0, F, T),
            q(1000, T, F),
            q(1100, T, F),
            q(1200, T, F),
            q(1300, T, F),
            q(1400, T, T),
            q(2000, F, T),
        ],
        300.0,
        [
            (1300, ON, MINUTES),
            (1399, ON, MINUTES),
            (1400, OFF, BOILER_ON),
            (1999, OFF, BOILER_ON),
            (2000, OFF, OVERRUN_R),
            (2299, OFF, OVERRUN_R),
            (2300, ON, MINUTES),
        ],
    ),
    # h: f, then VT gets it out unseen: q F/T at 2000 -> a new count, not "stop not taken"
    "h": Seq(
        [
            q(0, F, T),
            q(1000, T, F),
            q(1100, T, F),
            q(1200, T, F),
            q(1300, T, F),
            q(2000, F, T),
        ],
        300.0,
        [
            (1999, ON, MINUTES),
            (2000, OFF, OVERRUN_R),
            (2299, OFF, OVERRUN_R),
            (2300, ON, MINUTES),
            (4000, ON, MINUTES),
        ],
    ),
    # i: a failed start during the count
    "i": Seq(
        [q(0, F, T), q(100, T, F), q(200, T, F)],
        300.0,
        [
            (99, OFF, OVERRUN_R),
            (100, OFF, BOILER_ON),
            (199, OFF, BOILER_ON),
            (200, OFF, OVERRUN_R),
            (299, OFF, OVERRUN_R),
            (300, ON, MINUTES),
            (1000, ON, MINUTES),
        ],
    ),
    # j: i with a pump that stops at 120
    "j": Seq(
        [
            p(-10, Pump.RUNNING),
            q(0, F, T),
            q(100, T, F),
            p(120, Pump.STOPPED),
            q(200, T, F),
        ],
        300.0,
        [
            (0, OFF, RUNNING),
            (99, OFF, RUNNING),
            (100, OFF, BOILER_ON),
            (150, OFF, BOILER_ON),
            (199, OFF, BOILER_ON),
            (200, ON, STOPPED_R),
            (5000, ON, STOPPED_R),
        ],
    ),
    # k: delay 60, the sensor on
    "k": Seq(
        [
            q(0, F, T),
            q(1000, T, F, 60.0),
            q(1030, T, F, 60.0),
            q(1060, T, F, 60.0),
        ],
        300.0,
        [
            (300, ON, MINUTES),
            (1000, ON, MINUTES),
            (1030, ON, MINUTES),
            (1059, ON, MINUTES),
            (1060, OFF, BOILER_ON),
        ],
    ),
    # l: delay 60, the start withdrawn before it went out
    "l": Seq(
        [q(0, F, T), q(1000, T, F, 60.0), q(1030, F, F, 60.0)],
        300.0,
        [(300, ON, MINUTES), (1000, ON, MINUTES), (1030, ON, MINUTES), (1100, ON, MINUTES)],
    ),
    # m: delay unknown, VT waits 300
    "m": Seq(
        [q(0, T, F, None), q(200, T, F, None), q(400, T, T, None)],
        300.0,
        [
            (0, OFF, BOILER_ON),
            (199, OFF, BOILER_ON),
            (200, OFF, BOILER_ON),
            (399, OFF, BOILER_ON),
            (400, OFF, BOILER_ON),
            (1000, OFF, BOILER_ON),
        ],
    ),
    # n: a start assumed and withdrawn at once
    "n": Seq(
        [q(0, F, T), q(1000, T, F), q(1010, F, F)],
        300.0,
        [
            (999, ON, MINUTES),
            (1000, OFF, BOILER_ON),
            (1009, OFF, BOILER_ON),
            (1010, ON, MINUTES),
            (2000, ON, MINUTES),
        ],
    ),
    # o: the pump stands still at the stop, starts at 20, stops at 500
    "o": Seq(
        [p(-10, Pump.STOPPED), q(0, F, T), p(20, Pump.RUNNING), p(500, Pump.STOPPED)],
        300.0,
        [
            (0, OFF, OVERRUN_R),
            (19, OFF, OVERRUN_R),
            (20, OFF, RUNNING),
            (300, OFF, RUNNING),
            (499, OFF, RUNNING),
            (500, OFF, OVERRUN_R),
            (559, OFF, OVERRUN_R),
            (560, ON, STOPPED_R),
            (5000, ON, STOPPED_R),
        ],
    ),
    # p: o with 0 min
    "p0": Seq(
        [p(-10, Pump.STOPPED), q(0, F, T), p(20, Pump.RUNNING), p(500, Pump.STOPPED)],
        0.0,
        [(0, ON, MINUTES), (20, ON, MINUTES), (500, ON, MINUTES), (560, ON, MINUTES)],
    ),
    # p: the pump starts at 301
    "p301": Seq(
        [p(-10, Pump.STOPPED), q(0, F, T), p(301, Pump.RUNNING), p(900, Pump.STOPPED)],
        300.0,
        [
            (299, OFF, OVERRUN_R),
            (300, ON, MINUTES),
            (301, ON, MINUTES),
            (899, ON, MINUTES),
            (1000, ON, MINUTES),
            (5000, ON, MINUTES),
        ],
    ),
    # q: the pump stops 30 s before the stop, back 10 s after it
    "q": Seq(
        [
            p(-100, Pump.RUNNING),
            q(-50, T, T),
            p(-30, Pump.STOPPED),
            q(0, F, T),
            p(10, Pump.RUNNING),
        ],
        300.0,
        [
            (-50, OFF, BOILER_ON),
            (0, OFF, OVERRUN_R),
            (9, OFF, OVERRUN_R),
            (10, OFF, RUNNING),
            (300, OFF, RUNNING),
            (1000, OFF, RUNNING),
            (3599, OFF, RUNNING),
            (3600, ON, TOO_LONG),
        ],
        horizon=4000,
    ),
    # r: the pump runs, unreadable from 100, "running" at 400, stops at 500
    "r": Seq(
        [
            p(-10, Pump.RUNNING),
            q(0, F, T),
            p(100, Pump.UNREADABLE),
            p(400, Pump.RUNNING),
            p(500, Pump.STOPPED),
        ],
        300.0,
        [
            (0, OFF, RUNNING),
            (99, OFF, RUNNING),
            (100, OFF, OVERRUN_R),
            (219, OFF, OVERRUN_R),
            (299, OFF, OVERRUN_R),
            (300, ON, MINUTES),
            (399, ON, MINUTES),
            (400, OFF, RUNNING),
            (499, OFF, RUNNING),
            (500, OFF, OVERRUN_R),
            (559, OFF, OVERRUN_R),
            (560, ON, STOPPED_R),
        ],
    ),
    # s: r with "stopped" at 400, "running" at 410
    "s1": Seq(
        [
            p(-10, Pump.RUNNING),
            q(0, F, T),
            p(100, Pump.UNREADABLE),
            p(400, Pump.STOPPED),
            p(410, Pump.RUNNING),
        ],
        300.0,
        [(300, ON, MINUTES), (400, ON, MINUTES), (410, ON, MINUTES), (5000, ON, MINUTES)],
    ),
    # s: r with the first "running" at 3600
    "s2": Seq(
        [p(-10, Pump.RUNNING), q(0, F, T), p(100, Pump.UNREADABLE), p(3600, Pump.RUNNING)],
        300.0,
        [
            (300, ON, MINUTES),
            (3599, ON, MINUTES),
            (3600, ON, MINUTES),
            (5000, ON, MINUTES),
        ],
    ),
    # t: r, with a start assumed at 350 and refuted at 450
    "t": Seq(
        [
            p(-10, Pump.RUNNING),
            q(0, F, T),
            p(100, Pump.UNREADABLE),
            q(350, T, F),
            p(400, Pump.RUNNING),
            q(450, T, F),
        ],
        300.0,
        [
            (299, OFF, OVERRUN_R),
            (300, ON, MINUTES),
            (349, ON, MINUTES),
            (350, OFF, BOILER_ON),
            (400, OFF, BOILER_ON),
            (449, OFF, BOILER_ON),
            (450, OFF, RUNNING),
            (3599, OFF, RUNNING),
            (3600, ON, TOO_LONG),
        ],
        horizon=4000,
    ),
    # u: the pump runs, unreadable from 50, stop not taken at 100, q F/F at 900
    "u": Seq(
        [
            p(-10, Pump.RUNNING),
            q(0, F, T),
            p(50, Pump.UNREADABLE),
            q(100, F, T),
            q(900, F, F),
            p(1300, Pump.RUNNING),
        ],
        300.0,
        [
            (0, OFF, RUNNING),
            (49, OFF, RUNNING),
            (50, OFF, OVERRUN_R),
            (99, OFF, OVERRUN_R),
            (100, OFF, BOILER_ON),
            (899, OFF, BOILER_ON),
            (900, OFF, OVERRUN_R),
            (1199, OFF, OVERRUN_R),
            (1200, ON, MINUTES),
            (1299, ON, MINUTES),
            (1300, OFF, RUNNING),
        ],
    ),
    # v: after a restart, q F/F at 0 / q F/- at 0
    "v-ff": Seq(
        [q(0, F, F)],
        300.0,
        [(0, OFF, OVERRUN_R), (299, OFF, OVERRUN_R), (300, ON, MINUTES)],
    ),
    "v-fnone": Seq(
        [q(0, F, None)],
        300.0,
        [(0, OFF, OVERRUN_R), (299, OFF, OVERRUN_R), (300, ON, MINUTES)],
    ),
    # v: q T/- at 0 with delay 60: unknown, off at 60
    "v-tnone": Seq(
        [q(0, T, None, 60.0)],
        300.0,
        [(0, None, HeatReason.NOT_KNOWN), (59, None, HeatReason.NOT_KNOWN), (60, OFF, BOILER_ON)],
        horizon=1000,
    ),
}


def checked(trace: Trace, expected: Expected, label: str) -> None:
    for at, unavailable, reason in expected:
        got = trace.verdicts[at]
        assert got[0] is unavailable, (
            f"{label}: at {at} the sensor is {got}, expected {unavailable}"
        )
        if reason is not None:
            assert got[1] == reason, f"{label}: at {at} the reason is {got[1]}, expected {reason}"


@pytest.mark.parametrize("name", list(SEQUENCES), ids=list(SEQUENCES))
def test_section_4_3_sequence_stepped_every_second(name: str) -> None:
    seq = SEQUENCES[name]
    checked(run(seq.events, seq.overrun_s, seq.horizon, every_second=True), seq.expected, name)


@pytest.mark.parametrize("name", list(SEQUENCES), ids=list(SEQUENCES))
def test_section_4_3_sequence_stepped_only_at_events_and_dues(name: str) -> None:
    seq = SEQUENCES[name]
    checked(run(seq.events, seq.overrun_s, seq.horizon, every_second=False), seq.expected, name)


@pytest.mark.parametrize("name", list(SEQUENCES), ids=list(SEQUENCES))
def test_section_4_3_stepping_at_each_due_gives_the_verdicts_of_stepping_every_second(
    name: str,
) -> None:
    seq = SEQUENCES[name]
    every = run(seq.events, seq.overrun_s, seq.horizon, every_second=True)
    dues = run(seq.events, seq.overrun_s, seq.horizon, every_second=False)
    assert dues.verdicts == every.verdicts, name


def _random_events(rng: random.Random) -> tuple[list[Event], float]:
    events: list[Event] = []
    for _ in range(rng.randint(4, 14)):
        at = rng.randint(0, 3000)
        if rng.random() < 0.55:
            decided = rng.choice([True, False, False, None])
            boiler = rng.choice([True, False, None])
            delay = rng.choice([0.0, 0.0, 60.0, 300.0, None])
            events.append(q(at, decided, boiler, delay))
        else:
            events.append(p(at, rng.choice(list(Pump))))
    events.sort(key=lambda event: event[1])
    return events, rng.choice([0.0, 60.0, 300.0, 900.0, 3600.0])


@pytest.mark.parametrize("seed", range(30), ids=str)
def test_random_sequences_step_the_same_every_second_or_at_the_dues(seed: int) -> None:
    """The ``due`` is where the clock alone may change the verdict: for a random run of questions
    and pump changes, stepping only at the events and the dues never differs from every second."""
    events, overrun = _random_events(random.Random(seed))
    every = run(events, overrun, 6000, every_second=True)
    dues = run(events, overrun, 6000, every_second=False)
    for at in every.verdicts:
        assert dues.verdicts[at] == every.verdicts[at], f"seed {seed}: first difference at {at}"


# --- the same stop twice within a second ----------------------------------------------------------


def test_the_same_stop_asked_twice_within_a_second_is_one_count_from_the_first() -> None:
    state = ask(HeatState(), True, True, 900.0)
    first = ask(state, False, True, 1000.0)
    second = ask(first, False, True, 1000.4)
    assert second.off_since == 1000.0
    assert second.boiler is False
    assert second == first
    got, verdict = stepped(second, 1299.0)
    assert verdict.unavailable is False
    got, verdict = stepped(got, 1300.0)
    assert verdict.unavailable is True


# --- a start withdrawn before any step ------------------------------------------------------------


def test_a_start_withdrawn_before_it_went_out_keeps_the_old_latch() -> None:
    state, _ = stepped(ask(HeatState(), False, True, 0.0), OVERRUN)
    assert state.gone is HeatReason.MINUTES_OVER
    state = ask(state, True, False, 1000.0)
    state = ask(state, False, False, 1000.0)
    state, verdict = stepped(state, 1000.0)
    assert (verdict.unavailable, verdict.reason) == (True, HeatReason.MINUTES_OVER)


# --- the stop that is never taken, and the start that is never sent ----------------------------


@pytest.mark.parametrize("overrun", [0.0, 60.0, 300.0], ids=["0min", "1min", "5min"])
@pytest.mark.parametrize("pump", [Pump.NOT_SET, Pump.RUNNING], ids=["no-pump", "pump-runs"])
def test_a_stop_never_taken_turns_the_sensor_on_at_most_once_and_before_the_second_question(
    overrun: float, pump: Pump
) -> None:
    events = [q(100 * n, F, T) for n in range(50)]
    events.insert(0, p(-10, pump))
    trace = run(events, overrun, 5200, every_second=True)
    on_at = [at for at, (unavailable, _) in trace.verdicts.items() if unavailable is True]
    assert all(at < 100 for at in on_at), on_at
    for at in range(100, 5201):
        assert trace.verdicts[at] == (False, BOILER_ON), at
    again = run(events, overrun, 5200, every_second=False)
    assert again.verdicts == trace.verdicts


@pytest.mark.parametrize("first", [True, False, None], ids=["B-true", "B-false", "B-none"])
def test_the_count_of_a_stop_starts_from_the_first_question_whatever_its_command(
    first: bool | None,
) -> None:
    state = ask(ask(HeatState(), True, True, -100.0), False, first, 0.0)
    assert state.off_since == 0.0
    assert state.boiler is False
    for at in (100.0, 200.0, 300.0):
        state = ask(state, False, True, at)
    assert state.boiler is True
    assert state.start_lost is False


@pytest.mark.parametrize("delay", [0.0, 60.0], ids=["delay-0", "delay-60"])
def test_a_start_never_sent_turns_the_sensor_off_once_and_back_to_the_old_verdict(
    delay: float,
) -> None:
    events = [q(0, F, T)] + [q(1000 + 100 * n, T, F, delay) for n in range(50)]
    trace = run(events, 300.0, 7000, every_second=True)
    runs: list[bool | None] = []
    for at in range(300, 7001):
        value = trace.verdicts[at][0]
        if not runs or runs[-1] is not value:
            runs.append(value)
    assert runs == [True, False, True]
    # after the refutation the verdict stays as it was before the start
    last_off = max(at for at in range(300, 7001) if trace.verdicts[at][0] is False)
    assert last_off < 1000 + delay + 2 * START_PROOF_S + 100
    assert trace.verdicts[7000] == (True, MINUTES)
    assert run(events, 300.0, 7000, every_second=False).verdicts == trace.verdicts


@pytest.mark.parametrize(
    "delay", [None, math.nan, -1.0, 601.0], ids=["none", "nan", "minus1", "601"]
)
def test_a_start_with_an_unknown_delay_is_refuted_only_660_s_after_the_question(
    delay: object,
) -> None:
    events = [q(0, F, T), q(1000, T, F, delay), q(1659, T, F, delay), q(1660, T, F, delay)]
    trace = run(events, 300.0, 2000, every_second=True)
    assert trace.verdicts[999] == (True, MINUTES)
    assert trace.verdicts[1000] == (False, BOILER_ON)
    assert trace.verdicts[1659] == (False, BOILER_ON)
    assert trace.verdicts[1660] == (True, MINUTES)


# --- the pump ----------------------------------------------------------------------------------


def test_a_stop_of_59_s_does_not_count_and_one_of_60_s_does() -> None:
    short = run(
        [p(-10, Pump.RUNNING), q(0, F, T), p(100, Pump.STOPPED), p(159, Pump.RUNNING)],
        OVERRUN,
        1000,
        every_second=True,
    )
    assert all(short.verdicts[at][0] is False for at in range(0, 1000)), "59 s: stays off"
    long = run(
        [p(-10, Pump.RUNNING), q(0, F, T), p(100, Pump.STOPPED), p(161, Pump.RUNNING)],
        OVERRUN,
        1000,
        every_second=True,
    )
    assert long.verdicts[159] == (False, OVERRUN_R)
    assert long.verdicts[160] == (True, STOPPED_R)
    assert long.verdicts[999] == (True, STOPPED_R)


def test_many_short_stops_end_the_heat_only_after_an_hour() -> None:
    events: list[Event] = [p(-10, Pump.RUNNING), q(0, F, T)]
    for beat in range(0, 3700, 100):
        events.append(p(beat + 50, Pump.STOPPED))
        events.append(p(beat + 80, Pump.RUNNING))
    trace = run(events, OVERRUN, 3800, every_second=True)
    for at in range(0, 3600):
        assert trace.verdicts[at][0] is False, at
    assert trace.verdicts[3600] == (True, TOO_LONG)
    assert trace.verdicts[3800] == (True, TOO_LONG)
    assert run(events, OVERRUN, 3800, every_second=False).verdicts == trace.verdicts


def test_a_pump_that_never_stops_counts_for_an_hour_at_most() -> None:
    trace = run([p(-10, Pump.RUNNING), q(0, F, T)], OVERRUN, 4000, every_second=True)
    assert trace.verdicts[3599] == (False, RUNNING)
    assert trace.verdicts[3600] == (True, TOO_LONG)
    assert trace.verdicts[4000] == (True, TOO_LONG)


def test_a_pump_that_starts_again_after_the_sensor_went_on_does_not_turn_it_off() -> None:
    trace = run(
        [
            p(-10, Pump.RUNNING),
            q(0, F, T),
            p(100, Pump.STOPPED),
            p(300, Pump.RUNNING),
            p(2000, Pump.STOPPED),
            p(2100, Pump.RUNNING),
        ],
        OVERRUN,
        5000,
        every_second=True,
    )
    assert trace.verdicts[160] == (True, STOPPED_R)
    for at in range(160, 5001):
        assert trace.verdicts[at] == (True, STOPPED_R), at


def test_a_pump_stopped_long_before_the_switching_off_and_never_back_leaves_the_minutes() -> None:
    trace = run(
        [p(-5000, Pump.RUNNING), p(-4000, Pump.STOPPED), q(-100, T, T), q(0, F, T)],
        OVERRUN,
        1000,
        every_second=True,
    )
    assert trace.verdicts[299] == (False, OVERRUN_R)
    assert trace.verdicts[300] == (True, MINUTES)


def test_with_no_minutes_and_the_pump_running_at_the_stop_the_pump_decides() -> None:
    trace = run(
        [p(-10, Pump.RUNNING), q(-5, T, T), q(0, F, T), p(500, Pump.STOPPED)],
        0.0,
        1000,
        every_second=True,
    )
    assert trace.verdicts[0] == (False, RUNNING)
    assert trace.verdicts[499] == (False, RUNNING)
    assert trace.verdicts[559] == (False, OVERRUN_R)
    assert trace.verdicts[560] == (True, STOPPED_R)


# --- the unreadable pump -----------------------------------------------------------------------


def test_an_unreadable_pump_still_decides_for_119_s_and_the_minutes_decide_at_120_s() -> None:
    events = [p(-10, Pump.RUNNING), q(-5, T, T), q(0, F, T), p(10, Pump.UNREADABLE)]
    trace = run(events, 0.0, 400, every_second=True)
    assert trace.verdicts[9] == (False, RUNNING)
    assert trace.verdicts[10] == (False, OVERRUN_R)
    assert trace.verdicts[10 + 119] == (False, OVERRUN_R)
    assert trace.verdicts[10 + 120] == (True, MINUTES)
    assert run(events, 0.0, 400, every_second=False).verdicts == trace.verdicts


def test_an_unreadable_pump_readable_again_before_the_latch_lets_the_pump_decide() -> None:
    events = [
        p(-10, Pump.RUNNING),
        q(-5, T, T),
        q(0, F, T),
        p(10, Pump.UNREADABLE),
        p(129, Pump.RUNNING),
    ]
    trace = run(events, 0.0, 600, every_second=True)
    assert trace.verdicts[128] == (False, OVERRUN_R)
    assert trace.verdicts[129] == (False, RUNNING)
    assert trace.verdicts[600] == (False, RUNNING)


def test_a_pump_unreadable_from_the_start_leaves_the_minutes() -> None:
    trace = run([p(-10, Pump.UNREADABLE), q(-5, T, T), q(0, F, T)], OVERRUN, 600, every_second=True)
    assert trace.verdicts[0] == (False, OVERRUN_R)
    assert trace.verdicts[299] == (False, OVERRUN_R)
    assert trace.verdicts[300] == (True, MINUTES)


def test_stopped_then_unreadable_then_stopped_is_one_stop() -> None:
    trace = run(
        [
            p(-10, Pump.RUNNING),
            q(-5, T, T),
            q(0, F, T),
            p(100, Pump.STOPPED),
            p(130, Pump.UNREADABLE),
            p(150, Pump.STOPPED),
        ],
        OVERRUN,
        600,
        every_second=True,
    )
    assert trace.verdicts[159] == (False, OVERRUN_R)
    assert trace.verdicts[160] == (True, STOPPED_R)


# --- the order of two events at one instant ----------------------------------------------------

OFFSETS = [-10, 0, 10]


@pytest.mark.parametrize("offset", OFFSETS, ids=["before", "with", "after"])
def test_a_pump_stop_before_with_or_after_the_switching_off(offset: int) -> None:
    """Before: the pump stood still at the stop, the minutes count. After (the pump seen running
    at the stop): the pump decides, a minute after it stopped."""
    events = [
        p(-100, Pump.RUNNING),
        q(-50, T, T),
        p(offset, Pump.STOPPED),
        q(0, F, T),
    ]
    trace = run(events, OVERRUN, 1000, every_second=True)
    if offset < 0:
        assert trace.verdicts[299] == (False, OVERRUN_R)
        assert trace.verdicts[300] == (True, MINUTES)
    elif offset > 0:
        assert trace.verdicts[0] == (False, RUNNING)
        assert trace.verdicts[offset + 59] == (False, OVERRUN_R)
        assert trace.verdicts[offset + 60] == (True, STOPPED_R)
    else:
        # at one instant the heat has not ended yet, and it has ended long after (by the pump or
        # by the minutes: which, the order decides)
        assert trace.verdicts[0][0] is False
        assert trace.verdicts[999][0] is True


def test_a_pump_stop_and_the_switching_off_at_one_instant_end_in_the_same_on_or_off() -> None:
    """For the two orders of the two events at one instant only the final on or off is the same; the
    reason and the moment differ."""
    pump_first = run(
        [p(-100, Pump.RUNNING), q(-50, T, T), p(0, Pump.STOPPED), q(0, F, T)],
        OVERRUN,
        1000,
        every_second=True,
    )
    stop_first = run(
        [p(-100, Pump.RUNNING), q(-50, T, T), q(0, F, T), p(0, Pump.STOPPED)],
        OVERRUN,
        1000,
        every_second=True,
    )
    assert pump_first.verdicts[0][0] is stop_first.verdicts[0][0] is False
    assert pump_first.verdicts[1000][0] is stop_first.verdicts[1000][0] is True
    # the pump that had stopped before the stop leaves the minutes; the pump seen running at the
    # stop decides
    assert pump_first.verdicts[300] == (True, MINUTES)
    assert stop_first.verdicts[60] == (True, STOPPED_R)


@pytest.mark.parametrize("offset", OFFSETS, ids=["before", "with", "after"])
@pytest.mark.parametrize("pump_first", [True, False], ids=["pump-first", "start-first"])
def test_a_pump_start_before_with_or_after_a_start_gives_the_same_stop_later(
    offset: int, pump_first: bool
) -> None:
    """Whichever way the pump's start and VT's start fall, the boiler's next stop finds the pump
    running and lets it decide."""
    start = q(1000, T, F)
    pump_on = p(1000 + offset, Pump.RUNNING)
    start_events = [pump_on, start] if pump_first or offset != 0 else [start, pump_on]
    events = [
        p(-100, Pump.STOPPED),
        q(-50, F, T),
        *start_events,
        q(2000, F, T),
    ]
    trace = run(events, OVERRUN, 2500, every_second=True)
    assert trace.verdicts[249] == (False, OVERRUN_R)  # the count began at -50
    assert trace.verdicts[250] == (True, MINUTES)
    assert trace.verdicts[1000 + 20] == (False, BOILER_ON)
    assert trace.verdicts[2000] == (False, RUNNING)
    assert run(events, OVERRUN, 2500, every_second=False).verdicts == trace.verdicts


# --- the answer ---------------------------------------------------------------------------------


def test_the_answer_none_lets_the_thresholds_decide_through_a_whole_cycle() -> None:
    events = [
        q(0, T, F, via="thresholds"),
        q(100, T, T, via="thresholds"),
        q(1000, F, T, via="thresholds"),
        q(1100, F, F, via="thresholds"),
    ]
    thresholds = run(events, OVERRUN, 2000, every_second=True)
    answered = run(
        [q(0, T, F), q(100, T, T), q(1000, F, T), q(1100, F, F)], OVERRUN, 2000, every_second=True
    )
    assert thresholds.verdicts == answered.verdicts


def test_an_answer_and_thresholds_both_unusable_make_the_sensor_unknown() -> None:
    state = ask(ask(HeatState(), True, True, 0.0), False, True, 100.0)
    for answer, thresholds in BAD_ANSWERS:
        got = asked(state, answer, thresholds, True, 0.0, 200.0)  # type: ignore[arg-type]
        _, verdict = stepped(got, 200.0)
        assert verdict.unavailable is None
        assert verdict.reason is HeatReason.NOT_KNOWN


def test_forget_then_a_question_is_a_new_count_not_the_old_one() -> None:
    state = ask(HeatState(), False, True, 0.0)
    state = forget(state)
    state = ask(state, False, True, 500.0)
    assert state.off_since == 500.0
    _, verdict = stepped(state, 800.0)
    assert (verdict.unavailable, verdict.reason) == (True, MINUTES)


def test_the_unknown_after_a_no_now_step_leaves_the_state_for_the_next_one() -> None:
    state = ask(HeatState(), False, True, 0.0)
    got, verdict = stepped(state, None)
    assert got == state
    assert verdict.unavailable is None
    _, verdict = stepped(got, 300.0)
    assert (verdict.unavailable, verdict.reason) == (True, MINUTES)


# --- nothing raises ---------------------------------------------------------------------------

WEIRD: list[Any] = [None, 1, 0, "x", [], {}, math.nan, math.inf, -math.inf, 10**400, b"1", object()]


def test_nothing_raises_whatever_the_inputs() -> None:
    states = [HeatState(), loaded(), count_state(), count_state(start_at=0.0)]
    for state in states:
        for weird in WEIRD:
            got = asked(state, weird, weird, weird, weird, 100.0)
            assert isinstance(got, HeatState)
            got = asked(state, True, False, weird, weird, 100.0)
            assert isinstance(got, HeatState)
            got = asked(state, False, True, weird, weird, 100.0)
            assert isinstance(got, HeatState)
            for reading in Pump:
                result = step(state, reading, 100.0, weird)
                assert isinstance(result[0], HeatState)
                assert isinstance(result[1], HeatVerdict)
                result = step(state, reading, weird, OVERRUN)
                assert isinstance(result[0], HeatState)
                assert isinstance(result[1], HeatVerdict)


def test_nothing_raises_with_the_time_going_backwards_or_a_clock_far_ahead() -> None:
    state = ask(ask(HeatState(), True, True, 1000.0), False, True, 2000.0)
    for now in (-1.0, 0.0, 1999.0, 1e12):
        got, verdict = stepped(state, now, Pump.RUNNING)
        assert isinstance(got, HeatState)
        assert verdict.unavailable in (True, False, None)
    state = ask(state, False, True, 1500.0)
    assert isinstance(state, HeatState)
