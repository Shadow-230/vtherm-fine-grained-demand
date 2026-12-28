"""One zone's step: whether its emitter is open and for how long, what it wants, its request and its
shortage, and what of it is unknown. A zone is one VT thermostat; its way of calling is the house's
matter.

Written from the rule, not from the code. Times are in seconds. ``P`` has no valve time, so "open
long enough" is "in its run"; ``SLOW`` has the default 180 s.
"""

from __future__ import annotations

import dataclasses
import math
import random
from collections.abc import Callable, Sequence
from dataclasses import replace
from typing import Any

import pytest

from custom_components.vtherm_zone_boiler_demand.core.params import ZoneParams
from custom_components.vtherm_zone_boiler_demand.core.reading import wanted_of
from custom_components.vtherm_zone_boiler_demand.core.zone import (
    CYCLE_MAX_S,
    CYCLE_MIN_S,
    HIGHEST_C,
    LOWEST_C,
    Block,
    ZoneInput,
    ZoneResult,
    ZoneState,
    cycle_of,
    step_zone,
)

P = ZoneParams(opening_s=0.0)
SLOW = ZoneParams(opening_s=180.0)


def reading(**changes: Any) -> ZoneInput:
    """A valve that may heat, its thermometer heard, at its setpoint, asking for a half, reported
    open, on a 10-min cycle; its wish follows its request unless given."""
    values: dict[str, Any] = {
        "heating_allowed": True,
        "window_open": False,
        "fresh": True,
        "demand": 0.5,
        "current": 21.0,
        "target": 21.0,
        "opening": True,
        "cycle_s": 600.0,
        "cooling": False,
        "relay": False,
        **changes,
    }
    if "wanted" not in values:
        values["wanted"] = wanted_of(values["demand"], values["relay"] is True, None)
    return ZoneInput(**values)


def run(
    steps: Sequence[tuple[float, ZoneInput]],
    params: ZoneParams = P,
    state: ZoneState | None = None,
) -> list[ZoneResult]:
    """Each (time, input) in turn, the state carried over, from a fresh zone unless one is given."""
    state = state if state is not None else ZoneState()
    results = []
    for now, given in steps:
        result = step_zone(state, given, params, now)
        results.append(result)
        state = result.state
    return results


def by_time(
    steps: Sequence[tuple[float, ZoneInput]], params: ZoneParams = SLOW
) -> dict[float, ZoneResult]:
    """As ``run``, keyed by the step's time (the times must differ)."""
    return dict(zip((t for t, _ in steps), run(steps, params), strict=True))


def times(stop: float, step: float = 60.0, start: float = 0.0) -> list[float]:
    """``start``, ``start + step``, … up to and including ``stop``."""
    return [start + step * i for i in range(round((stop - start) / step) + 1)]


def series(
    stop: float, make: Callable[[float], ZoneInput], step: float = 60.0, start: float = 0.0
) -> list[tuple[float, ZoneInput]]:
    return [(t, make(t)) for t in times(stop, step, start)]


# -- the contract's names -------------------------------------------------------------------------


def test_the_blocks_are_exactly_the_seven_of_the_contract() -> None:
    assert {block.value for block in Block} == {
        "bad_params",
        "no_clock",
        "zone_off",
        "window_open",
        "cooling",
        "stale",
        "no_data",
    }


def test_a_wish_a_cooling_and_a_kind_not_given_are_not_known() -> None:
    nothing = ZoneInput(None, None, None, None, None, None, None, None)
    assert (nothing.wanted, nothing.cooling, nothing.relay) == (None, None, None)


def test_a_new_state_holds_nothing() -> None:
    state = ZoneState()
    for field in dataclasses.fields(ZoneState):
        value = getattr(state, field.name)
        assert value in (None, False, 0, 0.0), field.name
    assert state.unsure is False
    assert state.counted is False
    assert state.closed_since is None


def test_the_cycle_limits_are_vts_one_to_a_thousand_minutes() -> None:
    assert CYCLE_MIN_S == 60.0
    assert CYCLE_MAX_S == 60000.0
    assert (LOWEST_C, HIGHEST_C) == (-40.0, 60.0)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (60.0, 60.0),
        (600, 600.0),
        (3000.0, 3000.0),
        (60000.0, 60000.0),
        (60000, 60000.0),
        (59.99, None),
        (60000.01, None),
        (0, None),
        (-600.0, None),
        (math.nan, None),
        (math.inf, None),
        (-math.inf, None),
        ("600", None),
        (True, None),
        (False, None),
        (None, None),
        ([600], None),
        (10**400, None),
        (-(10**400), None),
    ],
)
def test_a_cycle_is_a_finite_number_within_vts_range(value: object, expected: float | None) -> None:
    """Negative: text, a bool, NaN, infinity, out of VT's 1–1000 min are no cycle."""
    assert cycle_of(value) == expected


def test_the_result_reports_what_it_read() -> None:
    result = run([(0.0, reading(demand=0.4, current=20.5, target=21.0))])[0]
    assert result.demand == 0.4
    assert result.shortage_k == pytest.approx(0.5)
    assert result.blocked is None
    assert (result.unsure, result.gone) == (False, False)


# -- out of use: everything is forgotten ----------------------------------------------------------

OUT_OF_USE = [
    pytest.param({"heating_allowed": False}, Block.ZONE_OFF, id="off"),
    pytest.param({"window_open": True}, Block.WINDOW_OPEN, id="window"),
    pytest.param({"cooling": True}, Block.COOLING, id="cooling"),
    # a known limit wins over an unknown flag beside it
    pytest.param({"heating_allowed": False, "window_open": None}, Block.ZONE_OFF, id="off, ?"),
    pytest.param({"heating_allowed": None, "window_open": True}, Block.WINDOW_OPEN, id="?, window"),
    pytest.param(
        {"heating_allowed": "off", "window_open": True}, Block.WINDOW_OPEN, id="x, window"
    ),
    pytest.param({"window_open": True, "fresh": False}, Block.WINDOW_OPEN, id="silent, window"),
]


@pytest.mark.parametrize(("changes", "block"), OUT_OF_USE)
def test_a_zone_out_of_use_counts_nothing_whatever_its_emitter_says(
    changes: dict[str, Any], block: Block
) -> None:
    """Negative: the emitter reads open and the request is 90 %, yet the zone is off, cools or its
    window is open: not open, no run, no rest."""
    for opening in (True, False, None):
        given = reading(demand=0.9, current=20.0, opening=opening, relay=True, **changes)
        result = step_zone(ZoneState(), given, P, 0.0)
        assert result.blocked is block
        assert (result.open, result.open_now, result.counts) == (False, False, False)
        assert (result.resting, result.opening) == (False, False)
        assert result.open_since is None


@pytest.mark.parametrize(("changes", "block"), OUT_OF_USE)
def test_out_of_use_wipes_everything(changes: dict[str, Any], block: Block) -> None:
    """The run, the request that stood, the relay's cycle, the silence: all gone at once, so back
    in use the zone begins like a new one."""
    asking = reading(demand=0.8, current=20.0, relay=True)
    steps = [
        (0.0, asking),
        (200.0, asking),
        (240.0, replace(asking, opening=False)),  # its pause
        (250.0, reading(demand=None, current=20.0, opening=None, relay=True)),
        (260.0, replace(asking, **changes)),
        (270.0, asking),
        (449.0, asking),
        (450.0, asking),
    ]
    results = run(steps, SLOW)
    assert results[1].open is True
    assert results[4].blocked is block
    assert results[4].state == ZoneState()
    assert [r.open for r in results[5:]] == [False, False, True]
    assert results[5].open_since == 270.0


def test_out_of_use_a_request_that_stood_is_forgotten() -> None:
    steps = [(0.0, reading()), (10.0, reading(heating_allowed=False)), (20.0, reading(demand=None))]
    after = run(steps, SLOW)[-1]
    assert after.demand is None
    assert after.counts is False


@pytest.mark.parametrize("cooling", [None, False, 1, 1.0, "cooling", "true", [True]], ids=repr)
def test_only_a_plain_true_is_cooling(cooling: object) -> None:
    results = run([(0.0, reading()), (200.0, reading(cooling=cooling))], SLOW)
    assert results[1].blocked is None
    assert results[1].open is True


@pytest.mark.parametrize("opening", [None, True, False], ids=repr)
def test_vt_not_started_yet_wipes_nothing(opening: object) -> None:
    """Off without a temperature is a thermostat VT has not started: unknown, not off. For a minute
    nothing is lost (only a reported "shut" is believed), and it is no zone out of use."""
    unstarted = reading(
        heating_allowed=False,
        fresh=False,
        current=None,
        demand=None,
        opening=opening,
    )
    results = run(
        [(0.0, reading()), (200.0, reading()), (210.0, unstarted), (270.0, reading())], SLOW
    )
    gap = results[2]
    assert gap.blocked not in (Block.ZONE_OFF, Block.WINDOW_OPEN, Block.COOLING)
    assert gap.open_now is False
    assert gap.demand == 0.5  # the last request stands
    assert results[3].open is (opening is not False)
    first = run([(0.0, unstarted)], SLOW)[0]
    assert first.blocked is Block.STALE
    assert (first.counts, first.open_now) == (False, False)


# -- wrong parameters, no clock -------------------------------------------------------------------


@pytest.mark.parametrize("opening_s", [math.nan, -1.0, 600.1, None, "180", True, 10**400], ids=repr)
def test_wrong_parameters_end_everything(opening_s: Any) -> None:
    """Negative: a zone whose valve time is wrong counts for nothing and says so."""
    state = run([(0.0, reading()), (200.0, reading())], SLOW)[-1].state
    result = step_zone(state, reading(), replace(SLOW, opening_s=opening_s), 210.0)
    assert result.blocked is Block.BAD_PARAMS
    assert (result.open, result.open_now, result.counts) == (False, False, False)
    assert result.state == ZoneState()


@pytest.mark.parametrize("now", [math.nan, math.inf, -math.inf, "0", None, True, 10**400], ids=repr)
def test_a_wrong_clock_ends_everything(now: Any) -> None:
    """Negative: without a usable time no timer can be trusted."""
    state = run([(0.0, reading()), (200.0, reading())], SLOW)[-1].state
    result = step_zone(state, reading(), SLOW, now)
    assert result.blocked is Block.NO_CLOCK
    assert (result.open, result.open_now, result.counts) == (False, False, False)
    assert result.state == ZoneState()


def test_the_blocks_are_checked_in_the_contracts_order() -> None:
    """Mixed-up: every limit at once — the first of the list is the one reported."""
    everything = reading(heating_allowed=False, window_open=True, cooling=True, demand=None)
    bad = replace(SLOW, opening_s=-1.0)
    assert step_zone(ZoneState(), everything, bad, math.nan).blocked is Block.BAD_PARAMS
    assert step_zone(ZoneState(), everything, SLOW, math.nan).blocked is Block.NO_CLOCK
    assert step_zone(ZoneState(), everything, SLOW, 0.0).blocked is Block.ZONE_OFF
    allowed = replace(everything, heating_allowed=True)
    assert step_zone(ZoneState(), allowed, SLOW, 0.0).blocked is Block.WINDOW_OPEN
    shut = replace(allowed, window_open=False)
    assert step_zone(ZoneState(), shut, SLOW, 0.0).blocked is Block.COOLING
    warm = replace(shut, cooling=False)
    assert step_zone(ZoneState(), warm, SLOW, 0.0).blocked is Block.NO_DATA  # no request read yet
    unknown = replace(warm, heating_allowed=None)
    assert step_zone(ZoneState(), unknown, SLOW, 0.0).blocked is Block.STALE


# -- the request, the setpoint and the temperature: a lost reading stands under two minutes -------

WRONG_REQUESTS = [math.nan, math.inf, -math.inf, -0.01, 1.01, 45.0, "0.9", True, False, 10**400, []]


@pytest.mark.parametrize("demand", WRONG_REQUESTS, ids=repr)
def test_a_wrong_demand_is_unknown_never_a_full_valve(demand: object) -> None:
    """Negative: a percentage passed as 45 (not 0.45) must not read as a wide-open valve; from a
    fresh start there is no request at all, so the open emitter begins no run."""
    results = run(series(600, lambda t: reading(demand=demand, wanted=True)), SLOW)
    assert all(r.demand is None for r in results)
    assert not any(r.counts or r.open_now for r in results)
    assert all(r.blocked is Block.NO_DATA for r in results)


@pytest.mark.parametrize(
    "lost",
    [
        *[
            pytest.param({"demand": value, "wanted": True}, id=repr(value))
            for value in WRONG_REQUESTS
        ],
        pytest.param({"demand": None}, id="no request"),
        pytest.param({"wanted": None}, id="no wish"),
        pytest.param({"wanted": 1}, id="wish 1"),
        pytest.param({"wanted": "true"}, id="wish text"),
        pytest.param({"heating_allowed": None}, id="no mode"),
        pytest.param({"heating_allowed": "heat"}, id="mode text"),
        pytest.param({"window_open": None}, id="no window"),
        pytest.param({"window_open": 0}, id="window 0"),
        pytest.param({"current": None, "fresh": False}, id="no temperature"),
        pytest.param({"current": "20"}, id="temperature text"),
    ],
)
def test_a_lost_request_stands_under_two_minutes(lost: dict[str, Any]) -> None:
    """The request and the wish of the last good reading stand for 119 s; from 120 s there is none,
    the run ends with the wish at once, and no old reading comes back by itself."""
    good = reading(demand=0.4, current=20.0)
    bad = reading(**{"demand": 0.4, "current": 20.0, **lost})
    results = by_time(
        [
            *((t, good) for t in (0.0, 200.0, 300.0)),
            *((t, bad) for t in (310.0, 370.0, 429.0, 430.0, 500.0)),
        ]
    )
    for t in (310.0, 370.0, 429.0):
        assert results[t].demand == 0.4, t
        assert results[t].counts is True, t
        assert results[t].open is True, t
        assert results[t].blocked is None, t
    for t in (430.0, 500.0):
        assert results[t].demand is None, t
        assert (results[t].counts, results[t].open, results[t].open_now) == (False, False, False), t
        assert results[t].blocked in (Block.NO_DATA, Block.STALE), t


def test_a_reading_that_comes_back_in_time_was_never_lost() -> None:
    """Two losses of 119 s with one good reading between them: each has its own two minutes."""
    good, bad = reading(demand=0.4), reading(demand=None)
    steps = [(0.0, good), (200.0, good), (210.0, bad), (328.0, bad), (329.0, good), (330.0, bad)]
    results = by_time([*steps, (449.0, bad), (450.0, bad)])
    assert [results[t].demand for t in (328.0, 329.0, 330.0, 449.0)] == [0.4] * 4
    assert results[450.0].demand is None
    assert results[329.0].open_since == 0.0


@pytest.mark.parametrize("target", [None, math.nan, "21", True, 75.0, -60.0, 10**400], ids=repr)
def test_a_lost_setpoint_stands_under_two_minutes(target: object) -> None:
    """It takes the shortage alone: the request goes on, and so does the run."""
    good = reading(current=20.7)
    bad = reading(current=20.7, target=target)
    results = by_time([(0.0, good), (200.0, good), (210.0, bad), (329.0, bad), (330.0, bad)])
    assert results[329.0].shortage_k == pytest.approx(0.3)
    assert results[330.0].shortage_k is None
    for t in (210.0, 329.0, 330.0):
        assert (results[t].demand, results[t].open_now, results[t].open) == (0.5, True, True), t
        assert results[t].unsure is False


def test_the_shortage_that_stands_is_the_last_one_read_whatever_the_temperature_does() -> None:
    """The setpoint is lost while the room warms by 0.8 K: no new temperature is set against an old
    setpoint."""
    cold = reading(current=20.0)
    warmer = reading(current=20.8, target=None)
    results = by_time([(0.0, cold), (10.0, warmer), (129.0, warmer), (130.0, warmer)])
    assert results[10.0].shortage_k == pytest.approx(1.0)
    assert results[129.0].shortage_k == pytest.approx(1.0)
    assert results[130.0].shortage_k is None


def test_everything_lost_stands_under_two_minutes() -> None:
    """VT cannot be read at all."""
    nothing = ZoneInput(None, None, None, None, None, None, None, None)
    good = reading(current=20.7)
    results = by_time(
        [(0.0, good), (200.0, good), (210.0, nothing), (329.0, nothing), (330.0, nothing)]
    )
    for t in (210.0, 329.0):
        assert results[t].demand == 0.5, t
        assert results[t].shortage_k == pytest.approx(0.3), t
        assert results[t].open_now is False, t
        assert results[t].counts is True, t
    assert (results[330.0].demand, results[330.0].shortage_k) == (None, None)
    assert results[330.0].counts is False
    assert results[330.0].blocked is Block.STALE
    assert results[330.0].unsure is False  # nothing says that its thermometer is silent


@pytest.mark.parametrize(
    "lost", [{"heating_allowed": None}, {"window_open": None}, {"window_open": "off"}], ids=repr
)
def test_with_only_the_mode_or_the_window_unknown_the_shortage_goes_on_as_read(
    lost: dict[str, Any],
) -> None:
    """The temperature and the setpoint are there: only the request is lost, and the opening."""
    steps = [(0.0, reading(current=20.7)), (200.0, reading(current=20.6, **lost))]
    steps += [(400.0, reading(current=20.5, **lost)), (900.0, reading(current=20.4, **lost))]
    results = by_time(steps)
    assert results[200.0].shortage_k == pytest.approx(0.4)
    assert results[400.0].shortage_k == pytest.approx(0.5)
    assert results[900.0].shortage_k == pytest.approx(0.6)
    assert results[900.0].demand is None


def test_a_clock_gone_back_gives_a_lost_reading_two_minutes_from_the_new_time() -> None:
    bad = reading(demand=None)
    steps = [(4000.0, reading()), (5000.0, bad), (100.0, bad), (219.0, bad), (220.0, bad)]
    results = run(steps, SLOW)
    assert [r.demand for r in results] == [0.5, 0.5, 0.5, 0.5, None]


def test_without_a_percentage() -> None:
    """A thermostat of its own: no request, only VT's word that it heats. It opens like any other
    valve; when it stops heating the wish is gone."""
    heats = reading(demand=None, wanted=True)
    steps = [(0.0, heats), (179.0, heats), (180.0, heats)]
    results = run([*steps, (200.0, reading(demand=None, wanted=False, opening=False))], SLOW)
    assert [r.open for r in results] == [False, False, True, False]
    assert all(r.blocked is None and r.demand is None for r in results)
    assert [r.counts for r in results] == [True, True, True, False]


# -- the shortage ---------------------------------------------------------------------------------


def test_the_shortage_is_not_rounded() -> None:
    assert run([(0.0, reading(current=15.4, target=17.4))])[0].shortage_k == 17.4 - 15.4
    assert run([(0.0, reading(current=20.96, target=21.0))])[0].shortage_k == 21.0 - 20.96
    assert run([(0.0, reading(current=21.2))])[0].shortage_k == pytest.approx(-0.2)


def test_swapped_temperatures_are_no_shortage() -> None:
    """Negative: the setpoint below the zone's temperature is a warm zone, not a cold one."""
    result = run([(0.0, reading(current=23.0, target=19.0))])[0]
    assert result.shortage_k == pytest.approx(-4.0)


@pytest.mark.parametrize(
    "value", [math.nan, -math.inf, math.inf, -60.0, 75.0, "20", None, False, True, 10**400]
)
def test_a_wrong_temperature_gives_no_shortage(value: object) -> None:
    for field in ("current", "target"):
        results = run(series(600, lambda t, f=field: reading(**{f: value})))
        assert all(r.shortage_k is None for r in results)


def test_the_temperature_limits_are_inclusive() -> None:
    def short(**changes: Any) -> float | None:
        return run([(0.0, reading(**changes))])[0].shortage_k

    assert short(current=LOWEST_C, target=21.0) == pytest.approx(61.0)
    assert short(current=20.0, target=HIGHEST_C) == pytest.approx(40.0)
    assert short(current=LOWEST_C - 0.1, target=21.0) is None
    assert short(current=20.0, target=HIGHEST_C + 0.1) is None


# -- a silent thermometer, no temperature ---------------------------------------------------------


@pytest.mark.parametrize("fresh", [False, None, 1, "yes"], ids=repr)
def test_unsure_has_no_shortage(fresh: object) -> None:
    """A thermometer silent for too long: no shortage at once, whatever it last said. The request
    and the opening are the valve's, and go on."""
    silent = reading(current=20.0, fresh=fresh)
    results = by_time([(0.0, reading(current=20.0)), (200.0, silent), (900.0, silent)])
    for t in (200.0, 900.0):
        assert results[t].unsure is True
        assert results[t].shortage_k is None
        assert (results[t].demand, results[t].open_now, results[t].open) == (0.5, True, True)
        assert results[t].gone is False
    back = by_time([(0.0, silent), (10.0, reading(current=20.0))])
    assert back[0.0].unsure is True
    assert (back[10.0].unsure, back[10.0].shortage_k) == (False, pytest.approx(1.0))


def test_after_a_silence_no_shortage_read_before_or_in_it_stands() -> None:
    """The thermometer is heard again just as the setpoint is lost: there is nothing to stand."""
    before = reading(current=20.0)
    silent = reading(current=19.0, fresh=False)
    heard = reading(current=20.0, target=None)
    results = by_time([(0.0, before), (10.0, silent), (20.0, heard)])
    assert results[0.0].shortage_k == pytest.approx(1.0)
    assert results[20.0].unsure is False
    assert results[20.0].shortage_k is None


@pytest.mark.parametrize("lost", [{"heating_allowed": None}, {"window_open": "?"}], ids=repr)
def test_with_the_mode_or_the_window_unknown_unsure_stays_as_it_was(lost: dict[str, Any]) -> None:
    unknown_and_silent = reading(fresh=None, **lost)
    sure = by_time([(0.0, reading()), (10.0, unknown_and_silent), (500.0, unknown_and_silent)])
    assert [sure[t].unsure for t in (10.0, 500.0)] == [False, False]
    unknown_and_heard = reading(**lost)
    unsure = by_time([(0.0, reading(fresh=False)), (10.0, unknown_and_heard)])
    assert unsure[10.0].unsure is True


@pytest.mark.parametrize("current", [None, math.nan, "20", True, 75.0], ids=repr)
def test_no_temperature(current: object) -> None:
    """The opening is not known at once, a reported "shut" believed; from two minutes on the zone is
    unsure too."""
    good = reading(current=20.7)
    bad = reading(current=current, fresh=False)
    results = by_time(
        [(0.0, good), (200.0, good), (210.0, bad), (329.0, bad), (330.0, bad), (340.0, good)]
    )
    for t in (210.0, 329.0):
        assert (results[t].opening_known, results[t].open_now) == (False, False), t
        assert results[t].counts is True, t
        assert results[t].unsure is False, t
        assert results[t].shortage_k == pytest.approx(0.3), t
    assert results[330.0].unsure is True
    assert (results[330.0].shortage_k, results[330.0].counts) == (None, False)
    assert (results[340.0].unsure, results[340.0].open_since) == (False, 340.0)
    shut = by_time([(0.0, good), (200.0, good), (210.0, replace(bad, opening=False))])
    assert (shut[210.0].opening_known, shut[210.0].counts) == (True, False)


def test_no_temperature_with_the_mode_unknown_too_leaves_unsure_as_it_was() -> None:
    bad = reading(current=None, fresh=False, heating_allowed=None)
    results = by_time([(0.0, reading()), (10.0, bad), (130.0, bad), (900.0, bad)])
    assert not any(result.unsure for result in results.values())


@pytest.mark.parametrize(
    "lost",
    [
        {"heating_allowed": None},
        {"heating_allowed": 1},
        {"heating_allowed": "heat"},
        {"window_open": None},
        {"window_open": "off"},
        {"window_open": 0},
        {"heating_allowed": None, "window_open": None},
        {"current": None, "fresh": False},
    ],
    ids=repr,
)
def test_not_known_only_a_reported_shut_is_believed(lost: dict[str, Any]) -> None:
    """Negative: "open" from a thermostat whose mode, window or temperature is unknown is no open
    valve in that evaluation, though a short gap does not break its run; "shut" is shut."""
    steps = [(0.0, reading()), (200.0, reading())]
    says_open = run([*steps, (210.0, reading(**lost)), (270.0, reading())], SLOW)
    assert (says_open[2].opening_known, says_open[2].open_now) == (False, False)
    assert (says_open[2].counts, says_open[2].held_open) == (True, False)
    assert (says_open[3].open_now, says_open[3].open_since) == (True, 0.0)
    says_shut = run([*steps, (210.0, reading(opening=False, **lost)), (270.0, reading())], SLOW)
    assert (says_shut[2].opening_known, says_shut[2].counts) == (True, False)
    assert (says_shut[3].open, says_shut[3].open_since) == (False, 270.0)
    from_the_start = run([(t, reading(**lost)) for t in (0.0, 180.0, 300.0)], SLOW)
    assert not any(r.counts or r.open_now or r.held_open for r in from_the_start)


# -- the real opening -----------------------------------------------------------------------------


def test_the_first_reading_begins_a_run() -> None:
    """Nothing says how long an emitter found open has been open: the run begins with the report,
    after a start of the plugin too."""
    results = by_time([(t, reading()) for t in (0.0, 179.0, 180.0)])
    assert [r.counts for r in results.values()] == [True, True, True]
    assert [r.open_now for r in results.values()] == [True, True, True]
    assert [r.open for r in results.values()] == [False, False, True]
    assert [r.opening for r in results.values()] == [True, True, False]
    assert {r.open_since for r in results.values()} == {0.0}


def test_counts_only_in_its_run() -> None:
    shut, held = reading(opening=False), reading(demand=0.0)
    unknown = reading(opening=None)
    steps = [(0.0, shut), (10.0, unknown), (20.0, held), (30.0, reading()), (40.0, unknown)]
    results = by_time([*steps, (50.0, reading()), (60.0, shut)])
    counts = [t for t, result in results.items() if result.counts]
    assert counts == [30.0, 40.0, 50.0]
    assert [t for t, result in results.items() if result.open_now] == [30.0, 50.0]
    assert all((r.open_since is not None) is r.counts for r in results.values())


@pytest.mark.parametrize("wish", [{"demand": 0.0}, {"demand": 0.004}, {"wanted": False}], ids=repr)
def test_a_held_emitter_is_as_good_as_shut(wish: dict[str, Any]) -> None:
    """VT says "active", but the zone does not want it (a bypass, a hand). Never wished: held at
    once. The wish gone: the run stands under two minutes, the zone not reported open meanwhile;
    wished again after that, a new run from then."""
    held = reading(**wish)
    first = run([(0.0, held)], P)[0]
    assert (first.held_open, first.opening_known) == (True, True)
    assert (first.open, first.open_now, first.counts, first.opening) == (False,) * 4
    steps = [(0.0, reading()), (200.0, reading()), (300.0, held), (419.0, held), (420.0, held)]
    results = by_time([*steps, (499.0, held), (500.0, reading()), (679.0, reading())])
    for t in (300.0, 419.0):
        assert (results[t].open_now, results[t].held_open) == (False, False), t
        assert (results[t].counts, results[t].open) == (True, True), t
    for t in (420.0, 499.0):
        assert (results[t].held_open, results[t].counts, results[t].open) == (True, False, False), t
    assert results[500.0].open_since == 500.0
    assert results[679.0].open is False
    in_time = by_time([*steps[:4], (419.5, reading())])
    assert (in_time[419.5].open, in_time[419.5].open_since) == (True, 0.0)


def test_an_open_emitter_in_a_warm_zone_is_held_open() -> None:
    """Contradictory: the emitter is open, the request 0, the zone 0.2 K above its setpoint."""
    result = step_zone(ZoneState(), reading(demand=0.0, current=21.2, opening=True), P, 0.0)
    assert (result.held_open, result.open, result.open_now) == (True, False, False)
    assert result.shortage_k == pytest.approx(-0.2)


def test_a_silent_thermometer_leaves_the_opening_alone() -> None:
    """The valve is VT's word, not the thermometer's: the run goes on through a silence of any
    length, and a shut valve is shut."""
    silent = reading(fresh=False)
    results = by_time(
        [(0.0, reading()), (100.0, silent), (180.0, silent), (900.0, silent), (910.0, reading())]
    )
    assert [r.open for r in results.values()] == [False, False, True, True, True]
    assert all(r.open_now for r in results.values())
    shut = by_time([(0.0, reading()), (200.0, silent), (210.0, replace(silent, opening=False))])
    assert (shut[200.0].open, shut[210.0].open) == (True, False)


# -- a relay's rest, and a zone its regulator has shut --------------------------------------------


def test_a_relay_rests_for_one_cycle() -> None:
    """25 % on 10 min: on for 150 s, never long enough open. Last reported open at 150 s, it rests
    for 600 s, and not at 601; it counts for nothing meanwhile."""
    on, off = reading(demand=0.25, relay=True), reading(demand=0.25, relay=True, opening=False)
    results = by_time(
        [(0.0, on), (150.0, on), (160.0, off), (749.0, off), (750.0, off), (751.0, off)]
    )
    assert [r.resting for r in results.values()] == [False, False, True, True, True, False]
    assert [r.counts for r in results.values()] == [True, True, False, False, False, False]
    assert not any(r.open for r in results.values())


def test_a_rest_runs_from_the_last_open_report_not_from_the_end_of_the_run() -> None:
    """80 % on 5 min: on until 230 s, its actuator outlasts the pause until 420 s; the rest is over
    300 s after the report, not after the run."""
    on = reading(demand=0.8, relay=True, cycle_s=300.0)
    off = replace(on, opening=False)
    results = by_time(series(540.0, lambda t: on if t < 240.0 else off, 10.0))
    assert results[410.0].counts is True
    assert results[420.0].counts is False
    assert [t for t, result in results.items() if result.resting] == times(530.0, 10.0, 240.0)


def test_a_relay_whose_report_is_missing_rests_for_one_cycle_too() -> None:
    """Its run breaks after two minutes of no report; until its cycle is over it may be in its
    pause."""
    on = reading(demand=0.25, relay=True)
    unknown = replace(on, opening=None)
    steps = [(0.0, on), (200.0, on), (210.0, unknown), (330.0, unknown)]
    results = by_time([*steps, (800.0, unknown), (801.0, unknown)])
    assert results[330.0].counts is False
    assert [results[t].resting for t in (330.0, 800.0, 801.0)] == [True, True, False]


def test_an_open_report_that_cannot_be_believed_does_not_lengthen_the_rest() -> None:
    """Reported open at 200 s, and at 210 s by a thermostat whose mode is unknown: the cycle runs
    from 200 s."""
    on = reading(demand=0.25, relay=True)
    off = replace(on, opening=False)
    steps = [(0.0, on), (200.0, on), (210.0, replace(on, heating_allowed=None))]
    results = by_time([*steps, (310.0, off), (800.0, off), (801.0, off)])
    assert [results[t].resting for t in (310.0, 800.0, 801.0)] == [True, True, False]


def test_with_its_request_lost_a_relay_rests_for_under_two_minutes() -> None:
    """The rest needs a wish, and the last one stands no longer."""
    on = reading(demand=0.25, relay=True)
    lost = reading(demand=None, relay=True, opening=False)
    results = by_time([(0.0, on), (150.0, on), (160.0, lost), (279.0, lost), (280.0, lost)])
    assert [results[t].resting for t in (160.0, 279.0, 280.0)] == [True, True, False]


def test_a_clock_gone_back_gives_a_rest_one_cycle_from_the_new_time() -> None:
    on = reading(demand=0.25, relay=True)
    off = replace(on, opening=False)
    steps = [(5000.0, on), (5010.0, off), (100.0, off), (700.0, off), (701.0, off)]
    assert [r.resting for r in run(steps, SLOW)] == [False, True, True, True, False]


def test_a_relays_rest_is_five_minutes_at_least() -> None:
    on = reading(demand=0.25, relay=True, cycle_s=120.0)
    off = replace(on, opening=False)
    results = by_time([(0.0, on), (30.0, on), (40.0, off), (330.0, off), (331.0, off)])
    assert [r.resting for r in results.values()] == [False, False, True, True, False]


def test_a_request_of_zero_ends_a_relays_rest_at_once() -> None:
    on = reading(demand=0.25, relay=True)
    off = replace(on, opening=False)
    none = reading(demand=0.0, relay=True, opening=False)
    results = by_time([(0.0, on), (150.0, on), (160.0, off), (170.0, none), (180.0, off)])
    assert [results[t].resting for t in (160.0, 170.0, 180.0)] == [True, False, True]


def test_in_a_pause_its_actuator_outlasts_a_relay_counts_and_rests() -> None:
    on = reading(demand=0.8, relay=True, cycle_s=300.0)
    off = replace(on, opening=False)
    results = by_time([(0.0, on), (200.0, on), (240.0, off), (300.0, on)])
    pause = results[240.0]
    assert (pause.open, pause.counts, pause.resting, pause.open_now) == (True, True, True, False)
    assert (results[300.0].open_now, results[300.0].resting) == (True, False)


@pytest.mark.parametrize(
    "kind",
    [
        {"relay": False},
        {"relay": None},
        {"relay": "yes"},
        {"relay": 1},
        {"relay": True, "cycle_s": None},
        {"relay": True, "cycle_s": 0.0},
        {"relay": True, "cycle_s": math.nan},
        {"relay": True, "cycle_s": 59.0},
        {"relay": True, "cycle_s": "300"},
        {"relay": False, "demand": None, "wanted": True},
    ],
    ids=repr,
)
def test_only_a_relay_has_a_pause(kind: dict[str, Any]) -> None:
    """A valve, a kind that is not known, a relay with no usable cycle, a thermostat without a
    percentage: reported shut, it is shut at once and rests for nothing."""
    on = reading(**{"demand": 0.8, "wanted": True, "cycle_s": 300.0, **kind})
    results = by_time([(0.0, on), (200.0, on), (240.0, replace(on, opening=False))])
    assert results[200.0].open is True
    shut = results[240.0]
    assert (shut.open, shut.counts, shut.resting) == (False, False, False)


def test_while_the_thermostat_cannot_be_read_a_relays_last_cycle_stands() -> None:
    on = reading(demand=0.8, relay=True, cycle_s=300.0)
    off = replace(on, opening=False)
    unread = ZoneInput(None, None, None, None, None, None, False, None)
    results = by_time([(0.0, on), (200.0, on), (240.0, off), (250.0, unread), (260.0, off)])
    assert [results[t].open for t in (240.0, 250.0, 260.0)] == [True, True, True]
    assert [results[t].resting for t in (240.0, 250.0, 260.0)] == [True, True, True]


def test_a_gap_before_the_run_is_long_enough_gives_no_pause() -> None:
    """Reported open until 160 s, unknown from 170 s, found shut at 200 s: shut since 170 s, so its
    run was never long enough and nothing is left open; it still rests."""
    on = reading(demand=0.8, relay=True, cycle_s=300.0)
    steps = [(0.0, on), (160.0, on), (170.0, replace(on, opening=None))]
    result = run([*steps, (200.0, replace(on, opening=False))], SLOW)[-1]
    assert (result.open, result.counts, result.resting) == (False, False, True)
    served = [(0.0, on), (190.0, on), (195.0, replace(on, opening=None))]
    twin = run([*served, (200.0, replace(on, opening=False))], SLOW)[-1]
    assert (twin.open, twin.counts, twin.resting) == (True, True, True)


def test_a_valve_time_that_only_the_gap_filled_gives_no_pause() -> None:
    """Reported open until 160 s and unknown from 170 s; the gap goes on at 185 s, 180 s after the
    run's start. Found shut at 200 s, it is shut since 170 s: too short a run to outlast a pause."""
    on = reading(demand=0.8, relay=True, cycle_s=300.0)
    unknown = replace(on, opening=None)
    steps = [(0.0, on), (160.0, on), (170.0, unknown), (185.0, unknown)]
    results = by_time([*steps, (200.0, replace(on, opening=False))])
    assert results[185.0].open is True
    shut = results[200.0]
    assert (shut.open, shut.counts, shut.resting) == (False, False, True)


def gone_at(steps: Sequence[tuple[float, ZoneInput]]) -> list[float]:
    return [t for t, result in by_time(steps).items() if result.gone]


def test_gone() -> None:
    """Two minutes without a wish, or two minutes of neither counting nor resting, each for
    itself."""
    good = reading()
    fell = reading(demand=0.0)  # the emitter still active: nothing but the wish is gone
    steps = [(0.0, good), (200.0, good), (300.0, fell), (419.0, fell), (420.0, fell)]
    assert gone_at([*steps, (430.0, good)]) == [420.0]
    shut = reading(opening=False)  # a wish, but the head is shut
    steps = [(0.0, good), (200.0, good), (300.0, shut), (419.0, shut), (420.0, shut)]
    assert gone_at([*steps, (430.0, good)]) == [420.0]
    lost = reading(demand=None)  # the request stands two minutes, then its wish is gone for two
    steps = [(0.0, good), (200.0, good), *((t, lost) for t in (300.0, 419.0, 420.0, 539.0, 540.0))]
    assert gone_at(steps) == [540.0]


def test_gone_after_a_relays_cycle() -> None:
    on = reading(demand=0.25, relay=True)
    off = replace(on, opening=False)
    steps = [(0.0, on), (150.0, on), *((t, off) for t in (160.0, 750.0, 751.0, 870.0, 871.0))]
    assert gone_at(steps) == [871.0]


def test_the_two_times_of_gone_do_not_add_up() -> None:
    """A wish gone for 100 s, then a wish with the valve shut for 100 s: neither has lasted."""
    good, fell, shut = reading(), reading(demand=0.0), reading(opening=False)
    steps = [(0.0, good), (200.0, good), (300.0, fell), (400.0, shut), (499.0, shut)]
    assert gone_at(steps) == []


def test_a_zone_that_never_wished_is_gone_after_two_minutes() -> None:
    assert gone_at(series(180, lambda t: reading(demand=0.0, opening=False))) == [120.0, 180.0]


# -- the run of the opening -----------------------------------------------------------------------


def test_with_no_delay_a_zone_is_open_with_its_emitter_and_closed_at_once() -> None:
    steps = [
        (0.0, reading(demand=0.5, cycle_s=300.0, opening=True)),
        (60.0, reading(demand=0.5, cycle_s=300.0, opening=False)),
        (120.0, reading(demand=0.5, cycle_s=300.0, opening=True)),
    ]
    results = run(steps)
    assert [r.open for r in results] == [True, False, True]
    assert [r.opening_known for r in results] == [True, True, True]


def test_with_a_delay_the_emitter_must_stay_open_for_it() -> None:
    steps = [
        (0.0, reading(opening=True)),
        (179.0, reading(opening=True)),
        (180.0, reading(opening=True)),
        (200.0, reading(opening=False)),  # closed at once
        (260.0, reading(opening=True)),
        (439.0, reading(opening=True)),
        (440.0, reading(opening=True)),  # 180 s after the new start
    ]
    results = run(steps, SLOW)
    assert [r.open for r in results] == [False, False, True, False, False, False, True]


def test_at_the_defaults_the_emitter_is_open_after_180_seconds_and_not_before() -> None:
    """The boundary is read at 179 s and at 180 s of the valve's own report."""
    steps = [
        (0.0, reading(opening=False)),
        (60.0, reading()),
        (239.0, reading()),
        (240.0, reading()),
    ]
    results = run(steps, ZoneParams())
    assert [r.open for r in results] == [False, False, False, True]
    assert [r.counts for r in results] == [False, True, True, True]


def test_pulses_shorter_than_the_valve_time_never_open_the_zone() -> None:
    """Negative: a relay on for 120 s of each 300 s never reaches 180 s, though the plugin starts
    in one of its phases: it counts while it is on and is never open long enough."""
    results = by_time(
        series(
            3000, lambda t: reading(demand=0.4, relay=True, cycle_s=300.0, opening=t % 300 < 120)
        )
    )
    assert not any(r.open for r in results.values())
    assert [t for t, r in results.items() if r.counts] == [t for t in results if t % 300 < 120]


@pytest.mark.parametrize("unknown", [None, "on", 1, 1.0, "true", 0, "", [True]])
def test_an_unknown_opening_is_not_open_and_is_not_known(unknown: object) -> None:
    """Negative: anything but ``True`` or ``False`` — None, text, a number — is unknown, which
    is never read as open."""
    result = run([(0.0, reading(opening=unknown, demand=1.0))])[0]
    assert (result.open, result.open_now, result.counts) == (False, False, False)
    assert result.opening_known is False
    assert result.blocked is None


# -- a short gap does not break the run -----------------------------------------------------------
#
# A gap is an unknown opening, or a zone whose mode, window or temperature is unknown. Under 120 s
# the run goes on through it, though in those evaluations the zone is not reported open; its length
# is judged at every step of it and at the first good reading.

OPEN = reading(opening=True)
NO_VERDICT = reading(opening=None)


def opened(
    steps: Sequence[tuple[float, ZoneInput]],
    params: ZoneParams = SLOW,
) -> list[bool]:
    return [result.open for result in run(steps, params)]


@pytest.mark.parametrize(
    ("gap_s", "kept"),
    [
        (1.0, True),
        (60.0, True),
        (119.0, True),
        (119.999, True),
        (120.0, False),
        (120.001, False),
        (121.0, False),
        (600.0, False),
    ],
    ids=["1s", "60s", "119s", "119_999s", "120s", "120_001s", "121s", "600s"],
)
def test_an_unknown_opening_keeps_the_delay_under_the_limit_and_clears_it_at_it(
    gap_s: float, kept: bool
) -> None:
    """A zone open long enough loses the verdict for ``gap_s``: under the limit its run goes on;
    from the limit on it proves its opening again."""
    back = 250.0 + gap_s
    steps = [
        (0.0, OPEN),
        (200.0, OPEN),
        (250.0, NO_VERDICT),
        (back, OPEN),
        (back + 179.0, OPEN),
        (back + 180.0, OPEN),
    ]
    results = run(steps, SLOW)
    assert results[1].open is True
    gap = results[2]
    assert (gap.open, gap.counts, gap.open_now) == (True, True, False)
    expected = [True, True, True] if kept else [False, False, True]
    assert [r.open for r in results[3:]] == expected


def test_a_gap_is_judged_while_it_goes_on_not_only_when_it_ends() -> None:
    """Still unknown at the limit: the opening is already gone, whatever comes after."""
    steps = [
        (0.0, OPEN),
        (250.0, NO_VERDICT),
        (369.0, NO_VERDICT),  # 119 s
        (370.0, NO_VERDICT),  # 120 s
    ]
    results = run(steps, SLOW)
    assert [r.open_since for r in results] == [0.0, 0.0, 0.0, None]
    assert [r.counts for r in results] == [True, True, True, False]
    assert not any(r.open_now for r in results[1:])


def test_during_a_gap_the_request_goes_on_and_only_the_report_is_missing() -> None:
    steps = [(0.0, reading(demand=1.0)), (200.0, reading(demand=1.0))]
    steps += [(t, reading(demand=1.0, opening=None)) for t in (250.0, 300.0, 340.0)]
    results = run(steps, SLOW)
    for result in results[2:]:
        assert (result.demand, result.blocked) == (1.0, None)
        assert (result.open, result.open_now, result.opening_known) == (True, False, False)


def test_a_gap_that_ends_closed_does_not_count() -> None:
    """After a gap a valve reported shut is shut at once: the gap's kept start is worth nothing
    then."""
    steps = [
        (0.0, OPEN),
        (200.0, OPEN),
        (250.0, NO_VERDICT),
        (300.0, reading(opening=False)),
        (310.0, OPEN),
        (489.0, OPEN),
        (490.0, OPEN),
    ]
    results = run(steps, SLOW)
    assert results[3].open is False
    assert results[3].open_since is None
    assert results[3].state.opening_unknown_since is None
    assert [r.open for r in results[4:]] == [False, False, True]  # 180 s after 310


def test_the_gap_field_is_set_kept_and_cleared_by_a_known_opening() -> None:
    assert ZoneState().opening_unknown_since is None
    steps = [
        (0.0, OPEN),
        (250.0, NO_VERDICT),
        (300.0, NO_VERDICT),
        (330.0, OPEN),
        (340.0, reading(opening=False)),
    ]
    results = run(steps, SLOW)
    assert [r.state.opening_unknown_since for r in results] == [None, 250.0, 250.0, None, None]


UNREAD = reading(heating_allowed=None)
"""The thermostat's mode is unknown, though its emitter is said to be active."""


@pytest.mark.parametrize("gap", [(NO_VERDICT, UNREAD), (UNREAD, NO_VERDICT)], ids=["one", "other"])
def test_an_unknown_opening_and_an_unknown_mode_are_one_gap(
    gap: tuple[ZoneInput, ZoneInput],
) -> None:
    steps = [(0.0, OPEN), (200.0, OPEN), (250.0, gap[0]), (300.0, gap[1])]
    results = run([*steps, (369.0, OPEN)], SLOW)  # 119 s since 250
    assert [r.state.opening_unknown_since for r in results[2:4]] == [250.0, 250.0]
    assert results[4].open is True
    late = run([*steps, (370.0, OPEN)], SLOW)
    assert late[4].open is False  # 120 s: one unbroken gap, not two short ones


def test_an_unread_zone_that_reports_its_emitter_closed_ends_the_run_at_once() -> None:
    steps = [
        (0.0, OPEN),
        (200.0, OPEN),
        (250.0, replace(UNREAD, opening=False)),
        (260.0, OPEN),
        (439.0, OPEN),
        (440.0, OPEN),
    ]
    results = run(steps, SLOW)
    assert results[2].open_since is None
    assert [r.open for r in results[3:]] == [False, False, True]


@pytest.mark.parametrize("persist_s", [60.0, 120.0, 300.0])
def test_the_gap_limit_is_persist_s(persist_s: float) -> None:
    params = replace(SLOW, persist_s=persist_s)
    for gap_s, kept in ((persist_s - 1.0, True), (persist_s, False), (persist_s + 1.0, False)):
        steps = [(0.0, OPEN), (200.0, OPEN), (250.0, NO_VERDICT), (250.0 + gap_s, OPEN)]
        assert opened(steps, params)[3] is kept, (persist_s, gap_s)


def test_with_persist_s_0_every_gap_breaks_the_run() -> None:
    params = replace(SLOW, persist_s=0.0)
    steps = [(0.0, OPEN), (200.0, OPEN), (250.0, NO_VERDICT), (251.0, OPEN), (430.0, OPEN)]
    results = run(steps, params)
    assert results[2].open_since is None
    assert [r.open for r in results[3:]] == [False, False]
    assert run([*steps, (431.0, OPEN)], params)[-1].open is True


def test_two_gaps_with_a_good_reading_between_them_are_two_short_gaps() -> None:
    """The limit is of one gap: 220 s of unknown opening in all, in two pieces of 110 s, keep it."""
    steps = [
        (0.0, OPEN),
        (200.0, OPEN),
        (250.0, NO_VERDICT),
        (360.0, OPEN),  # 110 s
        (370.0, NO_VERDICT),
        (480.0, OPEN),  # 110 s
    ]
    results = run(steps, SLOW)
    assert [r.open for r in results] == [False, True, True, True, True, True]
    assert [r.open_now for r in results] == [True, True, False, True, False, True]
    assert results[3].state.opening_unknown_since is None
    assert results[4].state.opening_unknown_since == 370.0  # its own start


def test_a_second_gap_that_reaches_the_limit_clears_what_the_first_kept() -> None:
    steps = [
        (0.0, OPEN),
        (200.0, OPEN),
        (250.0, NO_VERDICT),
        (300.0, OPEN),
        (310.0, NO_VERDICT),
        (430.0, OPEN),  # 120 s since 310
    ]
    results = run(steps, SLOW)
    assert results[3].open is True
    assert results[5].open is False
    assert results[5].open_since == 430.0


def test_a_gap_before_the_delay_is_served_keeps_the_time_counted() -> None:
    """The gap's time counts: 100 s open, 60 s of gap, then the 20 s left make 180."""
    steps = [
        (0.0, OPEN),
        (100.0, OPEN),
        (110.0, NO_VERDICT),
        (170.0, OPEN),
        (179.0, OPEN),
        (180.0, OPEN),
    ]
    assert opened(steps) == [False, False, False, False, False, True]


@pytest.mark.parametrize(
    "wrong",
    [None, "on", "true", 1, 1.0, 0, "", [True], math.nan, math.inf],
    ids=["none", "on", "true", "one", "one_float", "zero", "empty", "list", "nan", "inf"],
)
def test_a_wrong_verdict_is_a_gap_and_never_an_opening(wrong: object) -> None:
    """Negative: anything but True or False is unknown, and a lasting one breaks the run."""
    short = [
        (0.0, OPEN),
        (200.0, OPEN),
        (250.0, reading(opening=wrong)),
        (300.0, reading(opening=wrong)),
        (340.0, OPEN),
    ]
    results = run(short, SLOW)
    assert [r.open_now for r in results] == [True, True, False, False, True]
    assert [r.open for r in results] == [False, True, True, True, True]
    assert all(r.opening_known is False for r in results[2:4])
    long = [*short[:4], (370.0, reading(opening=wrong)), (380.0, OPEN)]
    results = run(long, SLOW)
    assert results[4].open_since is None
    assert results[5].open is False


def test_a_zone_that_never_gets_a_verdict_is_never_open() -> None:
    steps = series(3600, lambda t: reading(demand=1.0, opening=None))
    for result in run(steps, SLOW):
        assert (result.open, result.counts) == (False, False)
        assert result.demand == 1.0


def test_an_opening_unknown_at_the_first_reading_has_nothing_to_keep() -> None:
    result = run([(0.0, NO_VERDICT)])[0]
    assert (result.open_since, result.open) == (None, False)


@pytest.mark.parametrize(
    "block",
    [
        {"heating_allowed": False},
        {"window_open": True},
        {"cooling": True},
    ],
    ids=["zone_off", "window_open", "cooling"],
)
def test_a_zone_out_of_use_in_a_gap_loses_the_opening_at_once(
    block: dict[str, Any],
) -> None:
    steps = [
        (0.0, OPEN),
        (200.0, OPEN),
        (250.0, NO_VERDICT),
        (260.0, replace(OPEN, **block)),
        (270.0, OPEN),
        (449.0, OPEN),
        (450.0, OPEN),
    ]
    results = run(steps, SLOW)
    assert results[3].open_since is None
    assert results[3].state.opening_unknown_since is None
    assert [r.open for r in results[4:]] == [False, False, True]


def test_bad_parameters_or_no_clock_in_a_gap_lose_the_opening_at_once() -> None:
    state = run([(0.0, OPEN), (200.0, OPEN), (250.0, NO_VERDICT)], SLOW)[-1].state
    assert state.open_since == 0.0
    bad = step_zone(state, OPEN, replace(SLOW, opening_s=math.nan), 260.0)
    assert bad.blocked is Block.BAD_PARAMS
    assert (bad.state.open_since, bad.state.opening_unknown_since) == (None, None)
    for now in (math.nan, math.inf, None, "0"):
        broken = step_zone(state, OPEN, SLOW, now)
        assert broken.blocked is Block.NO_CLOCK
        assert (broken.state.open_since, broken.state.opening_unknown_since) == (None, None)


def test_a_clock_that_goes_back_in_a_gap_restarts_the_gap() -> None:
    steps = [
        (5000.0, OPEN),
        (5100.0, NO_VERDICT),
        (100.0, NO_VERDICT),  # the clock went back
    ]
    results = run(steps, SLOW)
    assert results[2].state.opening_unknown_since == 100.0
    assert results[2].open is False
    cleared = run([*steps, (219.0, NO_VERDICT), (220.0, NO_VERDICT), (230.0, OPEN)], SLOW)
    assert cleared[4].open_since is None  # 120 s from the new start
    assert cleared[5].open is False
    assert run([*steps, (230.0, OPEN), (409.0, OPEN)], SLOW)[-1].open is False
    assert run([*steps, (230.0, OPEN), (410.0, OPEN)], SLOW)[-1].open is True


def test_a_clock_that_goes_back_after_a_gap_never_leaves_a_start_in_the_future() -> None:
    steps = [(5000.0, OPEN), (5100.0, NO_VERDICT), (5110.0, OPEN), (100.0, OPEN)]
    results = run(steps, SLOW)
    state = results[3].state
    assert state.open_since is None or state.open_since <= 100.0
    assert state.opening_unknown_since is None


def test_the_closed_emitter_is_known_and_not_open() -> None:
    result = run([(0.0, reading(opening=False))])[0]
    assert (result.open, result.opening_known) == (False, True)


# -- the clock goes back --------------------------------------------------------------------------


def test_a_clock_that_goes_back_restarts_the_delay_of_the_opening() -> None:
    steps = [
        (5000.0, reading(opening=True)),
        *series(280, lambda t: reading(opening=True), start=100),
    ]
    results = run(steps, SLOW)
    assert [r.open for r in results] == [False, False, False, False, True]


# -- a relay's OFF phase that its actuator outlasts -----------------------------------------------
#
# A relay once open long enough stays so while the emitter has been reported shut for less than the
# valve time (at exactly that time it is shut), where the OFF phase to expect,
# ``(1 - request) * max(cycle_s, 300)``, is shorter than the valve time (equal up to 1e-6 s is not
# shorter); a request of 0, or no usable cycle: no such phase. The emitter active again once the
# valve time or more has passed since it was first reported shut begins a new run. One step every
# 10 s, so every boundary is read exactly.
# The default relay below: a request of 80 % on a 300-s cycle (60 s off per cycle to expect).


def relay_on(on_s: float, cycle_s: float, start_s: float = 0.0) -> Callable[[float], bool]:
    """The relay's ON phase: on for the first ``on_s`` of each ``cycle_s`` from ``start_s``, off
    before it."""
    return lambda t: t >= start_s and (t - start_s) % cycle_s < on_s


def trace(
    on: Callable[[float], object],
    stop: float,
    step_s: float = 10.0,
    params: ZoneParams = SLOW,
    extra: Callable[[float], dict[str, Any]] | None = None,
    **changes: Any,
) -> dict[float, ZoneResult]:
    """The zone's result at each step from 0 to ``stop``: VT reports the emitter as ``on`` says,
    the demand 0.8 and the cycle 300 s unless ``changes`` say otherwise; ``extra`` adds to one
    step's reading."""
    base: dict[str, Any] = {"demand": 0.8, "cycle_s": 300.0, "relay": True, **changes}

    def make(t: float) -> ZoneInput:
        given = reading(**{**base, "opening": on(t)})
        return replace(given, **extra(t)) if extra is not None else given

    steps = series(stop, make, step_s)
    return dict(zip((t for t, _ in steps), run(steps, params), strict=True))


def open_at(results: dict[float, ZoneResult]) -> list[float]:
    """The times at which the zone counts as open."""
    return [t for t, result in results.items() if result.open]


def test_a_relay_open_long_enough_stays_so_for_less_than_opening_s() -> None:
    """80 % on 300 s, the relay on until 230 s: open long enough from 180 s, off from 240 s; open
    until the emitter has been shut 180 s — at 419 s (here 410 s), and shut at 420 s."""
    results = trace(lambda t: t < 240.0, 500.0)
    assert open_at(results) == times(410.0, 10.0, 180.0)
    assert all(result.opening_known for result in results.values())  # the pause is a known report
    assert all(result.blocked is None for result in results.values())


@pytest.mark.parametrize(
    ("opening_s", "demand", "cycle_s"),
    [
        (60.0, 0.9, 300.0),
        (180.0, 0.8, 300.0),
        (180.0, 1.0, 600.0),
        (600.0, 0.5, 1000.0),
    ],
    ids=["60 s", "180 s", "180 s at a demand of 1", "600 s"],
)
def test_the_pause_lasts_opening_s_from_the_first_closed_reading(
    opening_s: float, demand: float, cycle_s: float
) -> None:
    off_at = opening_s + 50.0
    results = trace(
        lambda t: t < off_at,
        off_at + opening_s + 40.0,
        params=replace(SLOW, opening_s=opening_s),
        demand=demand,
        cycle_s=cycle_s,
    )
    assert open_at(results) == times(off_at + opening_s - 10.0, 10.0, opening_s)


def test_with_opening_s_0_the_zone_follows_the_relay_exactly() -> None:
    """No delay, no pause: a demand of 1 on a 10-minute cycle expects no OFF phase at all, and the
    zone closes with its relay."""
    results = trace(
        lambda t: t < 240.0,
        500.0,
        params=replace(SLOW, opening_s=0.0),
        demand=1.0,
        cycle_s=600.0,
    )
    assert open_at(results) == times(230.0, 10.0, 0.0)


def test_the_steps_every_30_seconds_judge_the_same_way() -> None:
    results = trace(lambda t: t < 240.0, 500.0, step_s=30.0)
    assert open_at(results) == times(390.0, 30.0, 180.0)  # 420 s is closed (exactly 180 s)


def test_an_on_phase_under_opening_s_never_counts_and_nothing_stays_open() -> None:
    """A relay on for 170 s: never counted, so its OFF phase is no break — the zone is not open at
    any step, a demand of 1 and a short cycle notwithstanding."""
    results = trace(lambda t: t < 170.0, 600.0, demand=1.0, cycle_s=300.0)
    assert open_at(results) == []
    assert not any(result.state.counted for result in results.values())


@pytest.mark.parametrize(
    ("on_s", "cycle_s", "demand"),
    [(150.0, 300.0, 0.5), (170.0, 300.0, 0.4), (100.0, 120.0, 0.8), (20.0, 60.0, 0.5)],
    ids=["50 % on 300 s", "57 % on 300 s", "chatter 100/20", "chatter 20/40"],
)
def test_an_on_phase_under_opening_s_never_counts_however_often_it_returns(
    on_s: float, cycle_s: float, demand: float
) -> None:
    results = trace(relay_on(on_s, cycle_s), 3000.0, demand=demand, cycle_s=cycle_s)
    assert open_at(results) == []


def test_the_emitter_active_again_within_the_pause_is_open_all_along_and_its_start_is_kept() -> (
    None
):
    """Off from 240 s, active again at 290 s: open at once and all along, no new delay; the
    opening's start (0 s) is the same before, in and after the break. Off again at 480 s: a new
    hold of 180 s."""
    results = trace(lambda t: t < 240.0 or 290.0 <= t < 480.0, 700.0)
    assert open_at(results) == times(650.0, 10.0, 180.0)
    assert {results[t].state.open_since for t in times(650.0, 10.0, 180.0)} == {0.0}


def test_a_relay_that_chatters_after_the_delay_is_served_stays_open_all_along() -> None:
    results = trace(lambda t: t < 200.0 or (t - 200.0) % 40.0 < 20.0, 3000.0)
    assert open_at(results) == times(3000.0, 10.0, 180.0)


def test_a_pause_that_is_over_closes_the_zone_and_the_next_opening_waits_the_whole_delay() -> None:
    results = trace(lambda t: t < 240.0 or t >= 500.0, 900.0)
    assert open_at(results) == [*times(410.0, 10.0, 180.0), *times(900.0, 10.0, 680.0)]


def test_a_pause_never_starts_again_without_a_new_served_opening() -> None:
    """The relay on again from 500 s to 590 s (under the delay): its break after is no pause."""
    results = trace(lambda t: t < 240.0 or 500.0 <= t < 600.0, 900.0)
    assert open_at(results) == times(410.0, 10.0, 180.0)


@pytest.mark.parametrize(
    ("demand", "cycle_s"),
    [
        (0.5, 360.0),  # the OFF phase to expect is exactly 180 s: closed
        (0.5, 600.0),
        (0.3, 1800.0),
        # exactly opening_s up to rounding (1 - 0.8 is not exact in binary): not shorter
        (0.8, 900.0),
        (0.9, 1800.0),
        (0.4, 300.0),
        (0.7, 600.0),
        (0.85, 1200.0),
        # a cycle under 5 minutes counts as 5 minutes: 285 s and 240 s are over the delay
        (0.05, 60.0),
        (0.05, 120.0),
        (0.2, 60.0),
        (0.2, 120.0),
    ],
    ids=[
        "exactly opening_s",
        "300 s off",
        "30 % on 1800 s",
        "0.8 on 900 s",
        "0.9 on 1800 s",
        "0.4 on 300 s",
        "0.7 on 600 s",
        "0.85 on 1200 s",
        "0.05 on 60 s",
        "0.05 on 120 s",
        "0.2 on 60 s",
        "0.2 on 120 s",
    ],
)
def test_an_off_phase_to_expect_of_opening_s_or_more_closes_the_zone_with_its_relay(
    demand: float, cycle_s: float
) -> None:
    results = trace(lambda t: t < 240.0, 500.0, demand=demand, cycle_s=cycle_s)
    assert open_at(results) == times(230.0, 10.0, 180.0)


@pytest.mark.parametrize(
    ("demand", "cycle_s"),
    [
        (0.5, 359.0),  # 179.5 s: open
        (0.8, 300.0),
        (0.8, CYCLE_MIN_S),
        (1.0, CYCLE_MAX_S),
        (0.9999, 600.0),
        (0.9, 60.0),  # a short cycle counts as 300 s: 30 s
        (0.9, 120.0),
        (0.41, 300.0),  # just over 0.4 on 300 s: 177 s
        (0.5, 300.0),
    ],
)
def test_an_off_phase_to_expect_under_opening_s_is_outlasted(demand: float, cycle_s: float) -> None:
    results = trace(lambda t: t < 240.0, 500.0, demand=demand, cycle_s=cycle_s)
    assert open_at(results) == times(410.0, 10.0, 180.0)


def test_the_emitter_active_again_after_opening_s_of_closed_time_starts_a_new_opening() -> None:
    """Off from 200 s, the verdict unknown from 371 s (a gap of 109 s does not break the run),
    active again at 480 s: 280 s since it was first reported shut, so a new run — open long enough
    from 660 s, not before."""
    steps: list[tuple[float, ZoneInput]] = [
        *(
            (t, reading(demand=0.8, relay=True, cycle_s=300.0, opening=t < 200.0))
            for t in times(370.0, 10.0)
        ),
        (371.0, reading(demand=0.8, relay=True, cycle_s=300.0, opening=None)),
        *(
            (t, reading(demand=0.8, relay=True, cycle_s=300.0, opening=True))
            for t in times(800.0, 10.0, 480.0)
        ),
    ]
    results = dict(zip((t for t, _ in steps), run(steps, SLOW), strict=True))
    assert [t for t, r in results.items() if r.open] == [
        *times(370.0, 10.0, 180.0),
        371.0,  # shut for 171 s by then
        *times(800.0, 10.0, 660.0),
    ]


def test_the_emitter_active_again_at_a_late_evaluation_starts_a_new_opening() -> None:
    """Closed at 200 s and the next evaluation at 385 s with the relay on: 185 s since it was
    first reported closed, so a new opening — open from 565 s, not before."""
    steps: list[tuple[float, ZoneInput]] = [
        *(
            (t, reading(demand=0.8, relay=True, cycle_s=300.0, opening=t < 200.0))
            for t in times(200.0, 10.0)
        ),
        *(
            (t, reading(demand=0.8, relay=True, cycle_s=300.0, opening=True))
            for t in times(800.0, 10.0, 385.0)
        ),
    ]
    results = dict(zip((t for t, _ in steps), run(steps, SLOW), strict=True))
    assert [t for t, r in results.items() if r.open] == [
        *times(200.0, 10.0, 180.0),
        *times(800.0, 10.0, 565.0),
    ]


@pytest.mark.parametrize("back_at", [370.0, 379.0])
def test_the_emitter_active_again_within_opening_s_of_closed_time_is_open_all_along(
    back_at: float,
) -> None:
    """The edge of the same rule: active again 170 s or 179 s after it was first reported closed,
    the zone is still open, so it goes on."""
    steps: list[tuple[float, ZoneInput]] = [
        *(
            (t, reading(demand=0.8, relay=True, cycle_s=300.0, opening=t < 200.0))
            for t in times(190.0, 10.0)
        ),
        (200.0, reading(demand=0.8, relay=True, cycle_s=300.0, opening=False)),
        (back_at, reading(demand=0.8, relay=True, cycle_s=300.0, opening=True)),
        (back_at + 10.0, reading(demand=0.8, relay=True, cycle_s=300.0, opening=True)),
    ]
    results = run(steps, SLOW)
    assert [r.open for r in results[-2:]] == [True, True]


def test_the_emitter_active_again_exactly_opening_s_after_it_shut_starts_a_new_opening() -> None:
    """No evaluation in between: a second sooner it is the run from 0 s that goes on."""
    on = reading(demand=0.8, relay=True, cycle_s=300.0)
    steps = [(0.0, on), (190.0, on), (200.0, replace(on, opening=False))]
    assert by_time([*steps, (379.0, on)])[379.0].open_since == 0.0
    again = by_time([*steps, (380.0, on)])[380.0]
    assert (again.open_since, again.open) == (380.0, False)


def test_a_relay_at_half_on_300_s_counts_in_its_phases_and_only_rests_between_them() -> None:
    """On for 150 s: never open long enough, though the OFF phase to expect is short."""
    results = trace(relay_on(150.0, 300.0), 3000.0, demand=0.5, cycle_s=300.0)
    assert open_at(results) == []
    assert [t for t, r in results.items() if r.counts] == [t for t in results if t % 300.0 < 150.0]
    assert [t for t, r in results.items() if r.resting] == [
        t for t in results if t % 300.0 >= 150.0
    ]


BAD_DEMANDS: list[object] = [
    None,
    math.nan,
    math.inf,
    -math.inf,
    "0.8",
    45,
    -0.1,
    1.5,
    True,
    False,
    [],
    0.0,
    0,
]
BAD_CYCLES: list[object] = [
    None,
    0.0,
    0,
    math.nan,
    math.inf,
    -math.inf,
    "300",
    59.0,
    59.99,
    60001.0,
    -300.0,
    True,
    [],
]


@pytest.mark.parametrize("demand", BAD_DEMANDS, ids=repr)
@pytest.mark.parametrize("when", [240.0, 260.0], ids=["at the first OFF step", "in the pause"])
def test_a_request_of_zero_ends_the_pause_at_once_and_a_lost_one_stands(
    demand: object, when: float
) -> None:
    """The request falling to 0 ends the pause at once, for good: coming back it does not bring it
    back. A request that is not 0–1 (a percentage, negative, NaN, text, None) is a lost one: the
    last good one stands, and the pause goes on."""
    results = trace(
        lambda t: t < 240.0,
        500.0,
        extra=lambda t: (
            {"demand": demand, "wanted": wanted_of(demand, True, None)} if t == when else {}
        ),
    )
    zero = demand == 0.0 and not isinstance(demand, bool)
    assert open_at(results) == times(when - 10.0 if zero else 410.0, 10.0, 180.0)
    assert all(result.blocked is None for result in results.values())  # no crash, nothing blocked


def test_a_request_of_zero_ends_a_pause_that_is_longer_than_the_whole_cycle() -> None:
    """A valve time of 10 min on a 5-min cycle: even a request of 0 expects an OFF phase shorter
    than the valve time, and still ends the pause at once."""

    def opened(zero_at: float | None) -> list[float]:
        return open_at(
            trace(
                lambda t: t < 700.0,
                1400.0,
                params=replace(SLOW, opening_s=600.0),
                extra=lambda t: {"demand": 0.0, "wanted": False} if t == zero_at else {},
            )
        )

    assert opened(None) == times(1290.0, 10.0, 600.0)
    assert opened(720.0) == times(710.0, 10.0, 600.0)


@pytest.mark.parametrize("cycle_s", BAD_CYCLES, ids=repr)
@pytest.mark.parametrize("when", [240.0, 260.0], ids=["at the first OFF step", "in the pause"])
def test_a_cycle_that_is_unknown_or_out_of_range_ends_the_pause_at_once_for_good(
    cycle_s: object, when: float
) -> None:
    results = trace(
        lambda t: t < 240.0,
        500.0,
        extra=lambda t: {"cycle_s": cycle_s} if t == when else {},
    )
    assert open_at(results) == times(when - 10.0, 10.0, 180.0)


@pytest.mark.parametrize("cycle_s", BAD_CYCLES, ids=repr)
def test_with_no_usable_cycle_the_zone_follows_the_relay_all_along(cycle_s: object) -> None:
    results = trace(lambda t: t < 240.0, 500.0, cycle_s=cycle_s)
    assert open_at(results) == times(230.0, 10.0, 180.0)


@pytest.mark.parametrize("demand", BAD_DEMANDS, ids=repr)
def test_with_no_usable_request_all_along_a_relay_never_opens(demand: object) -> None:
    results = trace(lambda t: t < 240.0, 500.0, demand=demand, current=20.0)
    assert open_at(results) == []
    assert not any(result.counts or result.resting for result in results.values())


# -- a gap, an unread zone and the blocks in a pause ----------------------------------------------


@pytest.mark.parametrize("unknown", [None, "off", "on", 1, 0, "", "false", [False], 0.0], ids=repr)
def test_an_unknown_opening_in_a_pause_is_not_reported_open_and_the_pause_began_with_the_gap(
    unknown: object,
) -> None:
    """On until 230 s; the verdict unknown from 240 s (two steps), reported shut at 260 s: shut
    since the gap began, 240 s — open through the gap and until 419 s."""
    results = trace(lambda t: unknown if 240.0 <= t < 260.0 else t < 240.0, 500.0)
    assert open_at(results) == times(410.0, 10.0, 180.0)
    for t in (240.0, 250.0):
        assert (results[t].open_now, results[t].opening_known) == (False, False)
        assert results[t].blocked is None


def test_an_emitter_already_shut_before_a_gap_counts_its_pause_from_then() -> None:
    """Off from 240 s, the verdict unknown at 250–260 s, shut again at 270 s: the pause counts from
    240 s and ends at 420 s."""
    results = trace(lambda t: None if 250.0 <= t < 270.0 else t < 240.0, 500.0)
    assert open_at(results) == times(410.0, 10.0, 180.0)


def test_a_gap_as_long_as_the_limit_breaks_the_run_and_the_emitter_found_shut_is_shut() -> None:
    results = trace(lambda t: None if 240.0 <= t < 360.0 else t < 240.0, 600.0)
    assert open_at(results) == times(350.0, 10.0, 180.0)


def test_an_unknown_opening_that_goes_on_is_open_for_no_longer_than_the_limit() -> None:
    results = trace(lambda t: None if t >= 240.0 else True, 700.0)
    assert open_at(results) == times(350.0, 10.0, 180.0)


@pytest.mark.parametrize("unknown", [None, "off", 1, 0], ids=repr)
def test_a_zone_with_an_unknown_opening_from_its_start_is_never_open(
    unknown: object,
) -> None:
    results = trace(lambda t: unknown, 1000.0, demand=1.0)
    assert open_at(results) == []
    assert not any(result.opening_known for result in results.values())


def test_a_silent_thermometer_in_a_pause_changes_nothing() -> None:
    results = trace(
        lambda t: t < 240.0, 500.0, extra=lambda t: {"fresh": False} if t >= 250.0 else {}
    )
    assert open_at(results) == times(410.0, 10.0, 180.0)
    assert results[250.0].unsure is True


def test_an_unread_zone_whose_relay_is_reported_shut_goes_on_with_its_pause() -> None:
    results = trace(
        lambda t: t < 240.0, 500.0, extra=lambda t: {"window_open": None} if t == 250.0 else {}
    )
    assert open_at(results) == times(410.0, 10.0, 180.0)


def test_an_unread_zone_that_reports_its_relay_active_is_a_gap_and_the_pause_begins_with_it() -> (
    None
):
    """Unread at 250 s with the emitter reported active, shut again at 260 s: shut since the gap
    began (250 s), so the pause ends at 430 s."""
    results = trace(
        lambda t: t <= 250.0, 600.0, extra=lambda t: {"window_open": None} if t == 250.0 else {}
    )
    assert open_at(results) == times(420.0, 10.0, 180.0)
    assert results[250.0].open_now is False


@pytest.mark.parametrize(
    "changes",
    [{"heating_allowed": False}, {"window_open": True}, {"cooling": True}],
    ids=["the zone off", "its window open", "cooling"],
)
def test_a_zone_out_of_use_in_a_pause_is_not_open_and_the_pause_is_gone_after(
    changes: dict[str, Any],
) -> None:
    results = trace(lambda t: t < 240.0, 500.0, extra=lambda t: changes if t == 250.0 else {})
    assert results[250.0].open is False
    assert results[250.0].blocked in (Block.ZONE_OFF, Block.WINDOW_OPEN, Block.COOLING)
    assert open_at(results) == times(240.0, 10.0, 180.0)


def test_wrong_parameters_in_a_pause_close_the_zone_and_the_pause_is_gone_after() -> None:
    bad = replace(SLOW, opening_s=-1.0)
    state, opened = ZoneState(), []
    for t in times(500.0, 10.0):
        params = bad if t == 250.0 else SLOW
        result = step_zone(
            state, reading(demand=0.8, relay=True, cycle_s=300.0, opening=t < 240.0), params, t
        )
        state = result.state
        if t == 250.0:
            assert result.blocked is Block.BAD_PARAMS
            assert result.open is False
        if result.open:
            opened.append(t)
    assert opened == times(240.0, 10.0, 180.0)


@pytest.mark.parametrize("clock", [math.nan, math.inf, "250", None], ids=repr)
def test_no_clock_in_a_pause_closes_the_zone_and_the_pause_is_gone_after(clock: object) -> None:
    state, opened = ZoneState(), []
    for t in times(500.0, 10.0):
        now = clock if t == 250.0 else t
        result = step_zone(
            state, reading(demand=0.8, relay=True, cycle_s=300.0, opening=t < 240.0), SLOW, now
        )
        state = result.state
        if t == 250.0:
            assert result.blocked is Block.NO_CLOCK
            assert result.open is False
        if result.open:
            opened.append(t)
    assert opened == times(240.0, 10.0, 180.0)


def test_a_clock_gone_back_never_lengthens_the_pause_beyond_opening_s_from_the_new_time() -> None:
    """Off from 240 s, the clock back to 100 s at the step after 300 s: from there the pause is
    at most 180 s, whatever the closed time stored."""
    before = [
        (t, reading(demand=0.8, relay=True, cycle_s=300.0, opening=t < 240.0))
        for t in times(300.0, 10.0)
    ]
    after = [
        (t, reading(demand=0.8, relay=True, cycle_s=300.0, opening=False))
        for t in times(500.0, 10.0, 100.0)
    ]
    results = run(before + after, SLOW)[len(before) :]
    for (t, _), result in zip(after, results, strict=True):
        if t >= 100.0 + 180.0:
            assert result.open is False, t
        assert result.blocked is None


def test_the_pause_starts_from_the_first_closed_reading_and_the_state_records_it() -> None:
    results = trace(lambda t: t < 240.0, 500.0)
    assert [results[t].state.counted for t in (170.0, 180.0, 230.0)] == [False, True, True]
    for t in (240.0, 300.0, 410.0):
        held = results[t]
        assert held.open is True
        assert held.opening_known is True
        assert held.state.counted is True
        assert held.state.closed_since == 240.0
    assert results[420.0].open is False
    assert results[420.0].state.counted is False


def test_the_state_stays_frozen_in_a_pause() -> None:
    state = trace(lambda t: t < 240.0, 300.0)[300.0].state
    with pytest.raises(dataclasses.FrozenInstanceError):
        state.counted = False  # type: ignore[misc]
    with pytest.raises(dataclasses.FrozenInstanceError):
        state.closed_since = 1.0  # type: ignore[misc]
    with pytest.raises(dataclasses.FrozenInstanceError):
        ZoneState().counted = True  # type: ignore[misc]


def test_a_relay_never_reported_open_has_no_pause() -> None:
    results = trace(lambda t: False, 500.0)
    assert open_at(results) == []


# -- never crashes, never decides wrong -----------------------------------------------------------

ODD: dict[str, list[Any]] = {
    "heating_allowed": [True, True, True, False, None, 1, "yes"],
    "window_open": [False, False, False, True, None, 0, "off"],
    "fresh": [True, True, False, None, 1],
    "demand": [0.0, 0.3, 0.8, 1.0, None, math.nan, math.inf, -1.0, 45.0, "0.5", True, 10**400],
    "current": [21.0, 20.0, 20.5, None, math.nan, -math.inf, 75.0, "20", False, -(10**400)],
    "target": [21.0, 22.0, None, math.nan, "21", True],
    "opening": [True, True, False, None, 1, "on", 0.5],
    "cycle_s": [600.0, 300.0, 1800.0, None, 0, math.nan, "x", True, 59, 1e9, 10**400],
    "wanted": [True, True, True, False, None, 1, "yes"],
    "cooling": [False, False, False, False, True, None, 1, "cool"],
    "relay": [True, True, False, None, 1, "relay"],
}


@pytest.mark.parametrize("seed", range(20))
def test_whatever_it_is_given_a_zone_reports_nothing_wrong(seed: int) -> None:
    """A seeded walk over right and odd readings, the clock now and then going back: no crash, and
    every result holds together."""
    rng = random.Random(seed)
    state, now = ZoneState(), 1000.0
    for _ in range(400):
        given = ZoneInput(**{name: rng.choice(values) for name, values in ODD.items()})
        if given.demand is not None:  # else a head without a percentage: its wish alone
            wish = wanted_of(given.demand, given.relay is True, None)
            given = replace(given, wanted=rng.choice([wish, wish, wish, None, 1, "yes"]))
        params = replace(SLOW, opening_s=rng.choice([0.0, 60.0, 180.0, 600.0]))
        now += rng.choice([10.0, 30.0, 60.0, 60.0, 300.0, -600.0])
        result = step_zone(state, given, params, now)
        state = result.state
        for name in ("open", "open_now", "opening_known", "opening", "held_open", "counts"):
            assert isinstance(getattr(result, name), bool), name
        for name in ("resting", "gone", "unsure"):
            assert isinstance(getattr(result, name), bool), name
        assert result.counts is (result.open_since is not None)
        assert result.counts is (result.open or result.opening)
        assert not (result.open and result.opening)
        if result.opening_known and result.open_since is not None:
            assert result.open_since <= now
        assert not (result.held_open and result.counts)
        assert not (result.resting and result.open_now)
        assert result.demand is None or 0.0 <= result.demand <= 1.0
        assert result.shortage_k is None or math.isfinite(result.shortage_k)
        if result.unsure:
            assert result.shortage_k is None
        if result.open_now:
            assert result.counts
            assert given.opening is True
            assert given.wanted is not False
            assert (given.heating_allowed, given.window_open) == (True, False)
        if result.held_open:
            assert given.opening is True
        if result.blocked in (Block.ZONE_OFF, Block.WINDOW_OPEN, Block.COOLING):
            assert (result.counts, result.resting, result.held_open) == (False, False, False)
            assert state == ZoneState()


@pytest.mark.parametrize("seed", range(20))
def test_wrong_readings_never_keep_a_shut_emitter_open_beyond_the_rule(seed: int) -> None:
    """A random walk over wrong and right readings of a relay: open with its emitter reported shut,
    the request in force is above 0 and the OFF phase to expect is shorter than the valve time."""
    rng = random.Random(seed)
    demands = [0.0, 0.3, 0.8, 1.0, None, math.nan, 45, -0.1, "0.8", True]
    cycles = [60.0, 300.0, 1800.0, None, 0.0, math.nan, 59.0, 60001.0, "300"]
    openings: list[object] = [True, True, False, False, None, "off", 1, 0]
    state = ZoneState()
    for now in times(6000.0, 30.0):
        given = reading(
            demand=rng.choice(demands),
            cycle_s=rng.choice(cycles),
            opening=rng.choice(openings),
            relay=True,
            fresh=rng.random() < 0.9,
            heating_allowed=rng.random() < 0.95,
            window_open=rng.random() > 0.95,
        )
        params = replace(SLOW, opening_s=rng.choice([0.0, 60.0, 180.0, 600.0]))
        result = step_zone(state, given, params, now)
        state = result.state
        if result.open and given.opening is False:
            assert result.blocked is None
            assert result.demand is not None
            assert result.demand > 0.0
            cycle = cycle_of(given.cycle_s)
            assert cycle is not None
            assert (1.0 - result.demand) * max(cycle, 300.0) < params.opening_s


# -- purity ---------------------------------------------------------------------------------------


def test_the_input_and_the_state_are_never_changed() -> None:
    given = reading(demand=1.0, current=19.9)
    state = run([(0.0, given), (300.0, given)])[-1].state
    before = (replace(given), replace(state))
    step_zone(state, given, P, 360.0)
    step_zone(state, given, P, 360.0)
    assert (given, state) == before


def test_the_same_step_gives_the_same_result() -> None:
    given = reading(demand=0.4, current=20.6, relay=True, cycle_s=3000.0)
    state = run(series(1200, lambda t: given), SLOW)[-1].state
    assert step_zone(state, given, SLOW, 1260.0) == step_zone(state, given, SLOW, 1260.0)
