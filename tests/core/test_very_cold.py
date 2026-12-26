"""A very cold zone asks at once, at the plugin's defaults (plan 0.1 item I, part 1).

Written from plan-0.1-i.md §3, §5.1, §6 and §12.5, not from the code. A zone ``level2_shortfall_k``
(2.0 K) or more below its setpoint for ``level_s`` (120 s) asks fully whatever its demand, without
the bounded wait (``wait_s``, 600 s in these cases); the reason is ``VERY_COLD``. It is released as
the wait is (once the zone has reached its setpoint, ``reached_k``, for ``persist_s``: plan J's
part M), never at the grade's own release. The limits on the
shortfall take a tolerance of 1e-6 K, so that a temperature pair that rounds just under the limit
still counts. Times are seconds, a reading every 30 s unless a case says otherwise; the target is
21.0 °C unless a case says otherwise. The cases at pinned values (``P``) are in ``test_zone.py``.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import replace
from typing import Any

import pytest

from custom_components.vtherm_fine_grained_demand.core.house import (
    HouseInput,
    HouseState,
    Outcome,
    call_of,
    decide,
)
from custom_components.vtherm_fine_grained_demand.core.params import HouseParams, ZoneParams
from custom_components.vtherm_fine_grained_demand.core.zone import (
    Reason,
    ZoneInput,
    ZoneResult,
    ZoneState,
    step_zone,
)

D = replace(ZoneParams(), wait_on_k=0.3, wait_s=600.0, reached_k=0.05, partial_on_k=0.25)
"""The plugin's defaults but for the four values these cases' arithmetic stands on (the
wait 600 s from 0.3 K, the shared end 0.05 K, a half from 0.25 K; the defaults themselves are
pinned in ``test_params.py`` and may move after a simulation): grade 2 at 2.0 K for 120 s,
persistence 120 s."""


def reading(**changes: Any) -> ZoneInput:
    """A zone that may heat, fresh, at its setpoint, demand 0, its emitter open, a 10-min cycle."""
    base = ZoneInput(
        heating_allowed=True,
        window_open=False,
        fresh=True,
        demand=0.0,
        current=21.0,
        target=21.0,
        opening=True,
        cycle_s=600.0,
    )
    return replace(base, **changes)


def run(
    steps: Sequence[tuple[float, ZoneInput]],
    params: ZoneParams = D,
    state: ZoneState | None = None,
) -> list[ZoneResult]:
    state = state if state is not None else ZoneState()
    results = []
    for now, given in steps:
        result = step_zone(state, given, params, now)
        results.append(result)
        state = result.state
    return results


def at(results: Sequence[ZoneResult], step_s: float, now: float) -> ZoneResult:
    """The result at ``now`` of a run whose readings came every ``step_s`` from 0."""
    return results[round(now / step_s)]


def series(
    stop: float, make: Callable[[float], ZoneInput], step: float = 30.0
) -> list[tuple[float, ZoneInput]]:
    return [(step * i, make(step * i)) for i in range(round(stop / step) + 1)]


def cold(current: float, stop: float, params: ZoneParams = D, **changes: Any) -> list[ZoneResult]:
    """A zone at ``current`` (target 21.0) from 0 to ``stop``."""
    return run(series(stop, lambda t: reading(current=current, **changes)), params)


def ask(result: ZoneResult) -> tuple[float, Reason]:
    return result.request, result.reason


# -- the rule: 2.0 K held 120 s asks fully ----------------------------------------------------


def test_two_kelvin_short_for_120_seconds_asks_fully_as_very_cold() -> None:
    results = cold(19.0, 300)
    for now in (0.0, 30.0, 60.0, 90.0):
        assert ask(at(results, 30.0, now)) == (0.0, Reason.NONE), now
    for now in (120.0, 150.0, 300.0):
        assert ask(at(results, 30.0, now)) == (1.0, Reason.VERY_COLD), now
    assert at(results, 30.0, 120.0).state.very_cold is True


def test_the_hold_is_120_seconds_not_119() -> None:
    results = run([(0.0, reading(current=19.0)), (119.0, reading(current=19.0))])
    assert ask(results[1]) == (0.0, Reason.NONE)
    results = run([(0.0, reading(current=19.0)), (120.0, reading(current=19.0))])
    assert ask(results[1]) == (1.0, Reason.VERY_COLD)


@pytest.mark.parametrize("current", [19.01, 19.1, 19.5])
def test_a_shortfall_under_two_kelvin_waits_600_seconds_as_today(current: float) -> None:
    """1.99 K and 1.9 K are not very cold: the half of the moderate shortfall from 120 s, the
    full request from the wait's 600 s."""
    results = cold(current, 700)
    assert all(r.reason is not Reason.VERY_COLD for r in results)
    assert ask(at(results, 30.0, 150.0)) == (0.5, Reason.PARTIAL_SHORTFALL)
    assert ask(at(results, 30.0, 570.0)) == (0.5, Reason.PARTIAL_SHORTFALL)
    assert ask(at(results, 30.0, 600.0)) == (1.0, Reason.WAITED)


def test_two_kelvin_exactly_is_very_cold_and_one_hundredth_under_is_not() -> None:
    exact = cold(19.0, 150)
    under = cold(19.01, 150)
    assert ask(exact[-1]) == (1.0, Reason.VERY_COLD)
    assert ask(under[-1]) == (0.5, Reason.PARTIAL_SHORTFALL)


def test_a_zone_at_zero_level_seconds_asks_at_its_first_reading() -> None:
    params = replace(D, level_s=0.0)
    assert ask(run([(0.0, reading(current=19.0))], params)[0]) == (1.0, Reason.VERY_COLD)
    assert ask(run([(0.0, reading(current=19.01))], params)[0])[1] is not Reason.VERY_COLD


# -- whatever its demand ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("demand", "reason"),
    [(None, Reason.VERY_COLD), (0.0, Reason.VERY_COLD), (0.6, Reason.VERY_COLD)],
)
def test_the_very_cold_zone_asks_at_an_unknown_a_zero_and_a_moderate_demand(
    demand: float | None, reason: Reason
) -> None:
    results = cold(19.0, 150, demand=demand)
    assert ask(at(results, 30.0, 90.0))[0] == 0.0
    assert ask(at(results, 30.0, 120.0)) == (1.0, reason)


def test_a_valve_at_95_percent_keeps_the_reason_demand() -> None:
    """Demand is the first reason: the valve asks at once and says so; the very cold rule
    is there beneath it."""
    results = cold(19.0, 300, demand=0.95)
    assert all(ask(r) == (1.0, Reason.DEMAND) for r in results)


# -- the table of §3 --------------------------------------------------------------------------


def test_a_restart_with_the_valve_open_asks_at_120_seconds_and_counts_at_once() -> None:
    results = cold(19.0, 150, demand=0.6)
    assert all(r.open for r in results)  # the first reading counts an open valve as open
    assert ask(results[3])[0] == 0.0
    assert ask(results[4]) == (1.0, Reason.VERY_COLD)


def test_a_setpoint_raised_with_the_valve_opening_at_once_counts_after_180_seconds() -> None:
    """A zone already seen: asks at 120 s, is open at 180 s (the delay), so the boiler gets heat
    180 s after the opening, not 600 s."""
    results = run(
        series(300, lambda t: reading(current=19.0, demand=0.3)), state=ZoneState(seen=True)
    )
    assert (ask(at(results, 30.0, 120.0)), at(results, 30.0, 120.0).open) == (
        (1.0, Reason.VERY_COLD),
        False,
    )
    assert at(results, 30.0, 150.0).open is False
    assert at(results, 30.0, 180.0).open is True


def test_one_wrong_reading_corrected_within_120_seconds_asks_nothing() -> None:
    results = run(
        series(
            600,
            lambda t: reading(current=18.5 if t == 60.0 else 21.0),
        )
    )
    assert all(r.request == 0.0 for r in results)
    assert all(r.state.very_cold is False for r in results)


def test_a_wrong_reading_of_120_seconds_asks_and_ends_120_seconds_after_the_right_value() -> None:
    results = run(series(600, lambda t: reading(current=18.5 if t <= 120.0 else 21.0)))
    assert ask(at(results, 30.0, 90.0))[0] == 0.0
    for now in (120.0, 150.0, 210.0, 240.0):
        assert ask(at(results, 30.0, now)) == (1.0, Reason.VERY_COLD), now
    # the right value is back at 150 s: released 120 s later, at 270 s
    assert ask(at(results, 30.0, 270.0)) == (0.0, Reason.NONE)
    assert at(results, 30.0, 270.0).state.very_cold is False
    assert ask(at(results, 30.0, 600.0)) == (0.0, Reason.NONE)


def test_the_shortfall_unknown_for_less_than_120_seconds_keeps_the_hold() -> None:
    """Known at 0 s, unknown at 30 to 90 s, known at 120 s: the hold goes on, the zone asks at
    its first known reading."""
    results = run(
        series(180, lambda t: reading(current=None if 30.0 <= t <= 90.0 else 19.0)),
    )
    for now in (30.0, 60.0, 90.0):
        assert ask(at(results, 30.0, now))[0] == 0.0
    assert ask(at(results, 30.0, 120.0)) == (1.0, Reason.VERY_COLD)


def test_the_shortfall_unknown_for_120_seconds_starts_the_hold_again() -> None:
    results = run(
        series(420, lambda t: reading(current=None if 30.0 <= t <= 150.0 else 19.0)),
    )
    assert ask(at(results, 30.0, 180.0))[0] == 0.0
    assert ask(at(results, 30.0, 270.0))[0] == 0.0
    assert ask(at(results, 30.0, 300.0)) == (1.0, Reason.VERY_COLD)  # 120 s after 180 s


def test_a_half_request_becomes_a_full_one_without_a_break() -> None:
    """1.5 K short asks half from 120 s; at 180 s it falls to 2.5 K and, 120 s later, asks fully:
    the request is never 0 in between."""
    results = run(series(420, lambda t: reading(current=19.5 if t < 180.0 else 18.5)))
    asked = [r.request for r in results]
    first = asked.index(0.5)
    assert first == 4  # 120 s
    assert asked[first:] == [0.5] * 6 + [1.0] * (len(asked) - first - 6)
    assert ask(at(results, 30.0, 270.0)) == (0.5, Reason.PARTIAL_SHORTFALL)
    assert ask(at(results, 30.0, 300.0)) == (1.0, Reason.VERY_COLD)


def test_a_window_vt_does_not_notice_asks_after_two_minutes_at_two_kelvin() -> None:
    """The sensor falls by 2 K: a request after 120 s, not 600 s."""
    results = run(series(300, lambda t: reading(current=21.0 if t < 60.0 else 19.0)))
    assert ask(at(results, 30.0, 150.0))[0] == 0.0
    assert ask(at(results, 30.0, 180.0)) == (1.0, Reason.VERY_COLD)


def test_a_wait_on_of_two_kelvin_leaves_nothing_to_wait_for() -> None:
    params = replace(D, wait_on_k=2.0)
    results = cold(19.0, 150, params)
    assert ask(results[-1]) == (1.0, Reason.VERY_COLD)
    assert ask(cold(19.01, 700, params)[-1])[1] is not Reason.WAITED


# -- after the call: the wait's release, not the grade's --------------------------------------


def test_after_the_call_it_goes_on_to_1_9_and_0_06_kelvin_and_ends_120_seconds_under_0_05() -> None:
    """Plan M: the request goes on to the setpoint, not to where the old stop was (0.15 K)."""

    def current(t: float) -> float:
        if t < 150.0:
            return 18.5  # 2.5 K: asks from 120 s
        if t < 300.0:
            return 19.1  # 1.9 K
        if t < 480.0:
            return 20.94  # 0.06 K: above the shared end of 0.05 K: not reached
        return 20.96  # 0.04 K: reached, released after 120 s

    results = run(series(720, lambda t: reading(current=current(t))))
    for now in range(120, 570, 30):
        assert ask(at(results, 30.0, float(now))) == (1.0, Reason.VERY_COLD), now
    assert ask(at(results, 30.0, 570.0)) == (1.0, Reason.VERY_COLD)  # 90 s under 0.05 K
    assert ask(at(results, 30.0, 600.0)) == (0.0, Reason.NONE)  # 120 s: ended
    assert at(results, 30.0, 600.0).state.very_cold is False
    assert ask(at(results, 30.0, 720.0)) == (0.0, Reason.NONE)


def test_a_wait_on_near_two_kelvin_does_not_ask_again_at_1_8_kelvin_after_its_release() -> None:
    """``wait_on_k`` 2.0: once released at the setpoint, 1.8 K must stay quiet: the request
    follows the shortfall now, never the grade kept down to 1.7 K."""
    params = replace(D, wait_on_k=2.0, partial_shortfall=False)

    def current(t: float) -> float:
        return 18.5 if t < 150.0 else 20.99 if t < 600.0 else 19.2

    results = run(series(1500, lambda t: reading(current=current(t))), params)
    assert ask(at(results, 30.0, 120.0)) == (1.0, Reason.VERY_COLD)
    # at its setpoint from 150 s: released 120 s later, at 270 s
    assert ask(at(results, 30.0, 240.0)) == (1.0, Reason.VERY_COLD)
    assert all(r.request == 0.0 for r in results[9:])
    assert all(r.state.very_cold is False for r in results[9:])


def test_a_very_cold_zone_warmed_to_1_8_kelvin_goes_on_asking_it_has_not_reached_its_setpoint() -> (
    None
):
    """Plan M, the other side: the zone driven from 2.5 K to 1.8 K short and no further is still
    short of its setpoint, so its request goes on (it used to be released near the wait's stop)."""
    params = replace(D, wait_on_k=2.0, partial_shortfall=False)
    results = run(series(1500, lambda t: reading(current=18.5 if t < 150.0 else 19.2)), params)
    assert all(r.request == 1.0 for r in results[4:])


# -- with the house: weight and call level ----------------------------------------------------


def house_of(
    weights_and_results: Sequence[tuple[float, ZoneResult]], params: HouseParams
) -> Outcome:
    calls = tuple(call_of(result, weight) for weight, result in weights_and_results)
    return decide(HouseState(), HouseInput(calls), params, 1000.0).outcome


def test_a_very_cold_zone_of_weight_one_alone_does_not_call_at_call_on_two_weight_two_does() -> (
    None
):
    result = cold(19.0, 150)[-1]
    two = HouseParams(call_on=2.0, call_off=0.0)
    assert house_of([(1.0, result)], two) is Outcome.IDLE
    assert house_of([(2.0, result)], two) is Outcome.HEAT
    assert house_of([(1.0, result)], HouseParams()) is Outcome.HEAT


def test_a_very_cold_zone_beside_a_half_one_counts_a_full_request() -> None:
    very_cold = cold(19.0, 150)[-1]
    half = cold(19.5, 150)[-1]
    assert half.request == 0.5
    two = HouseParams(call_on=2.0, call_off=0.0)
    assert house_of([(1.0, very_cold), (1.0, half)], two) is Outcome.IDLE  # 1.5 < 2
    assert house_of([(1.0, very_cold), (1.0, half)], HouseParams()) is Outcome.HEAT
    assert house_of([(1.0, half)], HouseParams()) is Outcome.IDLE


# -- the tolerance of 1e-6 K (§12.5) ----------------------------------------------------------


def test_a_pair_that_rounds_just_under_two_kelvin_is_still_two() -> None:
    """17.4 - 15.4 is 1.9999999999999982 in binary floating point: the zone is very cold."""
    results = cold(15.4, 150, target=17.4)
    assert ask(results[-1]) == (1.0, Reason.VERY_COLD)


def test_a_pair_that_rounds_just_under_0_3_kelvin_starts_the_wait() -> None:
    """19.4 - 19.1 is 0.29999999999999716: the wait runs, and asks fully at 600 s."""
    results = cold(19.1, 700, target=19.4)
    assert ask(at(results, 30.0, 570.0))[1] is not Reason.WAITED
    assert ask(at(results, 30.0, 600.0)) == (1.0, Reason.WAITED)


def test_one_hundredth_under_the_limits_is_not_the_limit() -> None:
    assert ask(cold(15.41, 150, target=17.4)[-1])[1] is not Reason.VERY_COLD  # 1.99 K
    results = cold(19.11, 700, target=19.4)  # 0.29 K: under wait_on_k
    assert all(r.reason is not Reason.WAITED for r in results)
    assert all(r.request < 1.0 for r in results)  # at most the moderate shortfall's half


def test_start_and_release_do_not_overlap_when_the_limits_are_closer_than_the_tolerance() -> None:
    """``wait_on_k`` 0.3 and ``reached_k`` 0.2999995: a shortfall of 0.2999992 starts the wait
    (the tolerance) and must not release it at the same time (no flicker)."""
    params = replace(D, reached_k=0.2999995, partial_on_k=0.6, partial_shortfall=False)
    results = cold(20.7000008, 1500, params)
    assert ask(at(results, 30.0, 570.0)) == (0.0, Reason.NONE)
    assert all(
        ask(at(results, 30.0, float(t))) == (1.0, Reason.WAITED) for t in range(600, 1501, 30)
    )


def test_equal_limits_of_the_wait_are_refused_so_they_never_overlap() -> None:
    params = replace(D, reached_k=0.3, partial_on_k=0.6)
    result = cold(19.0, 150, params)[-1]
    assert result.request == 0.0
    assert result.blocked is not None


@pytest.mark.parametrize("partial_shortfall", [True, False])
def test_the_shared_end_not_under_the_partial_start_is_refused_even_with_the_rule_off(
    partial_shortfall: bool,
) -> None:
    """The coder's choice, from the plan's pairs: ``reached_k`` under ``partial_on_k`` always, as
    the check does not look at the flag. Nothing is asked of a zone with such settings."""
    params = replace(D, reached_k=0.25, partial_on_k=0.25, partial_shortfall=partial_shortfall)
    results = cold(19.0, 300, params)
    assert all(r.request == 0.0 for r in results)
    assert all(r.blocked is not None for r in results)


# -- negative: input that is wrong, missing, stale or mixed up -------------------------------------


@pytest.mark.parametrize(
    "wrong", [math.nan, math.inf, -math.inf, "18.5", True, None, 66.0, -273.15, 10**400]
)
def test_a_wrong_temperature_never_makes_a_very_cold_zone(wrong: object) -> None:
    """The zone's temperature or its setpoint wrong (NaN, infinity, text, a bool, a value in
    degrees Fahrenheit's size): no shortfall, so no request, however long it lasts."""
    for field in ("current", "target"):
        given = reading(**{"current": 18.5, "target": 21.0, field: wrong})
        results = run(series(900, lambda t, g=given: g))
        assert all(r.request == 0.0 for r in results), field
        assert all(r.reason is Reason.NONE for r in results), field
        assert all(r.state.very_cold is False for r in results), field


def test_fahrenheit_sized_temperatures_both_are_no_shortfall() -> None:
    """66 °F against 70 °F is 2.2 K, but as degrees Celsius neither is a room temperature."""
    results = cold(66.0, 900, target=70.0)
    assert all(r.request == 0.0 and r.shortfall is None for r in results)


def test_swapped_temperatures_are_never_very_cold() -> None:
    """The setpoint at 18.5 and the zone at 21.0 is a warm zone, not a cold one."""
    results = cold(21.0, 900, target=18.5)
    assert all(r.request == 0.0 for r in results)
    assert all(r.state.very_cold is False for r in results)


def test_a_clock_gone_back_in_the_hold_starts_the_hold_again() -> None:
    steps = [
        (1000.0, reading(current=19.0)),
        (1100.0, reading(current=19.0)),  # 100 s: not yet
        (500.0, reading(current=19.0)),  # the clock jumped back
        (560.0, reading(current=19.0)),
        (619.0, reading(current=19.0)),
        (620.0, reading(current=19.0)),  # 120 s after the jump
    ]
    results = run(steps)
    assert [r.request for r in results] == [0.0, 0.0, 0.0, 0.0, 0.0, 1.0]
    assert results[-1].reason is Reason.VERY_COLD


def test_a_stale_spell_of_90_seconds_keeps_the_hold_and_of_150_seconds_ends_it() -> None:
    def stale(until: float) -> list[ZoneResult]:
        return run(
            series(480, lambda t: reading(current=19.0, fresh=not 30.0 <= t <= until)),
        )

    short = stale(120.0)  # stale 30 s to 120 s: 90 s
    assert ask(at(short, 30.0, 150.0)) == (1.0, Reason.VERY_COLD)  # the hold from 0 s went on
    long = stale(180.0)  # stale 30 s to 180 s: 150 s
    assert ask(at(long, 30.0, 210.0))[0] == 0.0  # the hold starts again at 210 s
    assert ask(at(long, 30.0, 300.0))[0] == 0.0
    assert ask(at(long, 30.0, 330.0)) == (1.0, Reason.VERY_COLD)


@pytest.mark.parametrize(
    "change", [{"window_open": True}, {"heating_allowed": False}], ids=["window", "off"]
)
def test_a_window_or_a_zone_off_within_the_hold_starts_it_again(change: dict[str, object]) -> None:
    results = run(series(300, lambda t: reading(current=19.0, **(change if t == 60.0 else {}))))
    assert results[2].blocked is not None
    assert ask(at(results, 30.0, 120.0))[0] == 0.0  # not 120 s after 0 s
    assert ask(at(results, 30.0, 180.0))[0] == 0.0
    assert ask(at(results, 30.0, 210.0)) == (1.0, Reason.VERY_COLD)  # 120 s after 90 s
    assert results[2].state.very_cold is False


def test_two_cold_readings_with_a_warm_one_between_do_not_add_up() -> None:
    """2.5 K at 0 s, warm at 30 s, 2.5 K again from 60 s: the hold runs from 60 s."""
    results = run(series(240, lambda t: reading(current=21.0 if t == 30.0 else 18.5)))
    assert all(r.request == 0.0 for r in results[:6])  # to 150 s
    assert ask(at(results, 30.0, 180.0)) == (1.0, Reason.VERY_COLD)


def test_a_wrong_clock_never_makes_a_very_cold_zone() -> None:
    for now in (math.nan, math.inf, "100", None):
        result = step_zone(ZoneState(), reading(current=18.5), D, now)
        assert result.request == 0.0
        assert result.blocked is not None


def test_wrong_parameters_never_make_a_very_cold_zone() -> None:
    for params in (replace(D, level2_shortfall_k=math.nan), replace(D, level_s=-1.0)):
        result = step_zone(ZoneState(), reading(current=15.0), params, 1000.0)
        assert result.request == 0.0
        assert result.blocked is not None
