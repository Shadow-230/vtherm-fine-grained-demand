"""The regulators and actuators of the simulator (plan-0.1 item D, §5.2, §6.2, §8.2): VT's TPI
formula and its on-time rule, the valve's threshold rule, the PI regulator with its dead band,
anti-windup and hold, and the actuators' travel and dead time.

Every expected number is worked out by hand from the formulas the plan states.
"""

from __future__ import annotations

import itertools
import math
from collections import deque

import pytest

from sim.model import Actuator, PiSettings, TpiSettings
from sim.regulators import (
    PiState,
    actuator_step,
    on_time_s,
    pi_step,
    tpi_percent,
    valve_command,
)

TPI = TpiSettings()  # coef_int 0.6, coef_ext 0.01, minimum 10 s, no cap


# --- TPI ---------------------------------------------------------------------------------------


def test_tpi_percent_is_vts_documented_formula():
    # 0.6 × (21 − 20) + 0.01 × (21 − 5) = 0.6 + 0.16
    assert tpi_percent(21.0, 20.0, 5.0, TPI) == pytest.approx(0.76)


def test_tpi_percent_at_the_setpoint_is_the_outdoor_term_alone():
    assert tpi_percent(21.0, 21.0, -10.0, TPI) == pytest.approx(0.31)  # 0.01 × 31


@pytest.mark.parametrize(
    ("room", "outdoor", "expected"),
    [
        (25.0, 5.0, 0.0),  # 0.6 × (−4) + 0.16 < 0: clamped at 0
        (10.0, 5.0, 1.0),  # 6.6 + 0.16 > 1: clamped at 1
        (21.0, 21.0, 0.0),
    ],
)
def test_tpi_percent_is_clamped_between_0_and_1(room: float, outdoor: float, expected: float):
    assert tpi_percent(21.0, room, outdoor, TPI) == expected


def test_tpi_percent_is_capped_by_max_on_percent():
    capped = TpiSettings(max_on_percent=0.3)
    assert tpi_percent(21.0, 20.0, 5.0, capped) == pytest.approx(0.3)
    roomy = TpiSettings(max_on_percent=0.9)
    assert tpi_percent(21.0, 20.0, 5.0, roomy) == pytest.approx(0.76)  # under the cap: unchanged


@pytest.mark.parametrize(
    "args", [(21.0, 20.0, math.nan), (21.0, math.nan, 5.0), (math.nan, 20.0, 5.0)]
)
def test_tpi_percent_refuses_nan(args: tuple[float, float, float]):
    with pytest.raises(ValueError):  # noqa: PT011 - the plan names the type, not the text
        tpi_percent(*args, TPI)


@pytest.mark.parametrize(
    ("percent", "expected_s"),
    [
        (0.0035, 0.0),  # 8.4 s rounds to 8, under the minimum of 10: no on-time
        (0.004, 10.0),  # 9.6 s rounds to 10: sufficient, raised to the minimum
        (0.0051, 12.0),  # 12.24 s: int() gives 12
        (0.0, 0.0),
        (1.0, 2400.0),
        (0.5, 1200.0),
    ],
)
def test_on_time_follows_vts_rounding_and_minimum(percent: float, expected_s: float):
    assert on_time_s(percent, 2400.0, 10.0) == expected_s


def test_a_negative_percent_gives_no_on_time():
    assert on_time_s(-0.1, 2400.0, 10.0) == 0.0


def test_on_time_of_a_short_cycle_cannot_exceed_the_cycle():
    assert on_time_s(1.0, 300.0, 10.0) == 300.0
    assert on_time_s(0.5, 300.0, 10.0) == 150.0


def test_on_time_with_no_minimum_keeps_the_small_values():
    assert on_time_s(0.0035, 2400.0, 0.0) == 8.0


# --- the valve's command -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("demand", "threshold", "expected"),
    [
        (0.05, 0.10, 0.0),  # under the threshold: closed
        (0.10, 0.10, 0.10),  # at it: its value
        (0.50, 0.10, 0.50),
        (0.0, 0.10, 0.0),
        (0.0, 0.0, 0.0),
        (1.0, 0.35, 1.0),
        (0.30, 0.35, 0.0),  # the starved zone's cap stays under its threshold: never opens
    ],
)
def test_valve_command_follows_vts_threshold_rule(demand: float, threshold: float, expected: float):
    assert valve_command(demand, threshold) == expected


# --- the PI regulator ----------------------------------------------------------------------------

KP, TI, TT = 0.4, 10800.0, 3600.0
KI = KP / TI
SETTINGS = PiSettings()


def test_pi_unsaturated_integral_grows_by_ki_h_e():
    state = PiState()
    out = pi_step(state, SETTINGS, 21.0, 20.5, 60.0, True)  # e = 0.5 K
    assert state.integral == pytest.approx(KI * 60.0 * 0.5)
    assert out == pytest.approx(KP * 0.5, abs=2e-3)  # 0.2, the integral's first step apart


def test_pi_integral_grows_each_step_while_the_error_stands():
    state = PiState()
    for _ in range(10):
        pi_step(state, SETTINGS, 21.0, 20.5, 60.0, True)
    assert state.integral == pytest.approx(10 * KI * 60.0 * 0.5, rel=1e-9)


def test_pi_inside_the_dead_band_the_integral_runs_at_a_tenth():
    inside, outside = PiState(), PiState()
    pi_step(inside, SETTINGS, 21.0, 20.875, 60.0, True)  # e = 0.125 K, within ±0.2 K
    pi_step(outside, SETTINGS, 21.0, 20.75, 60.0, True)  # e = 0.25 K, outside
    assert inside.integral == pytest.approx(0.1 * KI * 60.0 * 0.125)
    assert outside.integral == pytest.approx(KI * 60.0 * 0.25)


def test_pi_dead_band_edge_is_inside_and_works_for_a_negative_error():
    edge = PiSettings(deadband_k=0.25)
    at_edge = PiState()
    pi_step(at_edge, edge, 21.0, 20.75, 60.0, True)  # e = 0.25 exactly: still inside
    assert at_edge.integral == pytest.approx(0.1 * KI * 60.0 * 0.25)
    # e = −0.125 K: inside, the integral falls (it starts at 0.5, so the output is not at 0)
    above = PiState(integral=0.5)
    pi_step(above, SETTINGS, 21.0, 21.125, 60.0, True)
    assert above.integral == pytest.approx(0.5 - 0.1 * KI * 60.0 * 0.125)


def test_pi_output_is_always_a_fraction():
    state = PiState()
    for room in (10.0, 15.0, 20.0, 21.0, 22.0, 30.0, 21.0, 12.0):
        out = pi_step(state, SETTINGS, 21.0, room, 60.0, True)
        assert 0.0 <= out <= 1.0


def test_pi_anti_windup_bounds_the_integral_through_six_hours_of_saturation():
    state = PiState()
    for _ in range(6 * 60):  # 6 h at 3 K short, readings every minute
        out = pi_step(state, SETTINGS, 21.0, 18.0, 60.0, True)
    assert out == 1.0
    # Back-calculation settles where ki e = (v − 1) / Tt: I = 1 + ki e Tt − kp e = 0.2.
    assert state.integral == pytest.approx(0.2, abs=0.02)
    # Without it, six hours would have stacked ki × e × 21600 s = 2.4.
    assert state.integral < 0.5


def test_pi_leaves_saturation_within_tt_of_the_error_changing_sign():
    state = PiState()
    for _ in range(6 * 60):
        pi_step(state, SETTINGS, 21.0, 18.0, 60.0, True)
    out, left_after_s = 1.0, None
    for minute in range(1, 61):  # the room overshoots to 0.5 K above its setpoint
        out = pi_step(state, SETTINGS, 21.0, 21.5, 60.0, True)
        if out < 1.0:
            left_after_s = minute * 60.0
            break
    assert left_after_s is not None
    assert left_after_s <= TT


def test_pi_hold_freezes_the_integral_while_the_boiler_is_not_called():
    held = PiSettings(hold=True)
    state = PiState(integral=0.3)
    for _ in range(20):
        out = pi_step(state, held, 21.0, 20.0, 60.0, False)
    assert state.integral == 0.3
    assert out == pytest.approx(KP * 1.0 + 0.3)  # the output still follows the error


def test_pi_hold_lets_the_integral_run_while_the_boiler_is_called():
    held = PiSettings(hold=True)
    state = PiState(integral=0.3)
    pi_step(state, held, 21.0, 20.0, 60.0, True)
    assert state.integral > 0.3


def test_pi_without_hold_the_integral_runs_whether_the_boiler_is_called_or_not():
    state = PiState(integral=0.3)
    pi_step(state, SETTINGS, 21.0, 20.0, 60.0, False)
    assert state.integral == pytest.approx(0.3 + KI * 60.0 * 1.0)


# --- the actuators -------------------------------------------------------------------------


def _run(
    actuator: Actuator,
    travel_s: float,
    commands: list[tuple[float, float]],
    until_s: float,
    dt_s: float = 10.0,
) -> list[tuple[float, float]]:
    """(time, position) each step, the command changing at the given times; a start at rest."""
    history: deque[tuple[float, float]] = deque()
    position, command, trace = 0.0, 0.0, []
    changes = dict(commands)
    t = 0.0
    while t <= until_s:
        command = changes.get(t, command)
        history.append((t, command))
        position = actuator_step(position, command, actuator, travel_s, history, t, dt_s)
        trace.append((t, position))
        t += dt_s
    return trace


def test_a_trv_reaches_a_full_command_in_its_travel_time():
    trace = _run(Actuator.TRV, 60.0, [(0.0, 1.0)], 100.0)
    at = dict(trace)
    assert at[0.0] == pytest.approx(1.0 / 6.0)  # 10 s of a 60 s stroke
    assert at[20.0] == pytest.approx(0.5)
    assert at[50.0] == pytest.approx(1.0)
    assert at[100.0] == 1.0


def test_a_trv_does_not_overshoot_a_small_command_and_closes_at_the_same_speed():
    trace = _run(Actuator.TRV, 60.0, [(0.0, 0.05), (100.0, 0.0)], 130.0)
    at = dict(trace)
    assert at[0.0] == pytest.approx(0.05)  # a step of 1/6 would overshoot: it stops at the command
    assert at[90.0] == pytest.approx(0.05)
    assert at[110.0] == pytest.approx(0.0, abs=1e-12)  # 0.05 closes inside one step
    assert all(0.0 <= p <= 1.0 for _, p in trace)


def test_a_trv_closes_a_full_stroke_in_its_travel_time():
    trace = _run(Actuator.TRV, 60.0, [(0.0, 1.0), (100.0, 0.0)], 200.0)
    at = dict(trace)
    assert at[100.0] == pytest.approx(1.0 - 1.0 / 6.0)
    assert at[150.0] == pytest.approx(0.0, abs=1e-9)


def test_a_direct_actuator_follows_at_once():
    trace = _run(Actuator.DIRECT, 0.0, [(0.0, 0.7), (50.0, 0.0)], 100.0)
    at = dict(trace)
    assert at[0.0] == 0.7
    assert at[60.0] == 0.0


def test_a_wax_actuator_opens_at_one_over_its_travel_per_second_while_powered():
    # Powered from 100 s: the stroke takes travel_s (180 s), so it is whole at about 270 s.
    trace = _run(Actuator.THERMAL, 180.0, [(100.0, 1.0)], 500.0)
    at = dict(trace)
    for t in (0.0, 50.0, 90.0):
        assert at[t] == 0.0, t  # unpowered: shut
    assert at[190.0] == pytest.approx(100.0 / 180.0, abs=0.06)  # 100 s into the stroke
    assert at[140.0] == pytest.approx(50.0 / 180.0, abs=0.06)
    for t in (290.0, 400.0, 500.0):
        assert at[t] == 1.0, t  # fully open and no more


def test_a_wax_actuator_closes_at_the_same_rate_when_unpowered():
    trace = _run(Actuator.THERMAL, 180.0, [(100.0, 1.0), (400.0, 0.0)], 800.0)
    at = dict(trace)
    assert at[400.0] == pytest.approx(1.0 - 10.0 / 180.0, abs=0.06)  # begins to close at once
    assert at[490.0] == pytest.approx(1.0 - 100.0 / 180.0, abs=0.06)
    for t in (590.0, 700.0, 800.0):
        assert at[t] == 0.0, t


def test_a_wax_pulse_shorter_than_its_travel_opens_it_only_partly():
    # Powered 90 s of a 180 s stroke: at most half open, then back to shut.
    trace = _run(Actuator.THERMAL, 180.0, [(100.0, 1.0), (190.0, 0.0)], 800.0)
    top = max(position for _, position in trace)
    assert top == pytest.approx(0.5, abs=0.06)
    assert top < 1.0
    assert dict(trace)[800.0] == 0.0


def test_a_wax_actuator_toggled_inside_its_travel_follows_the_power_not_a_replay():
    # Powered 100–200 s, off 200–230 s, powered again: it never shuts between, and ends open.
    trace = _run(Actuator.THERMAL, 180.0, [(100.0, 1.0), (200.0, 0.0), (230.0, 1.0)], 900.0)
    at = dict(trace)
    assert at[190.0] == pytest.approx(0.556, abs=0.06)  # the first peak
    assert min(at[t] for t in (200.0, 210.0, 220.0)) == pytest.approx(0.39, abs=0.06)
    assert min(at[t] for t in (200.0, 210.0, 220.0)) > 0.0  # a dip, not a close
    assert at[800.0] == 1.0


@pytest.mark.parametrize("travel_s", [60.0, 180.0, 300.0])
def test_a_wax_actuator_stays_within_zero_and_one_and_moves_a_step_at_a_time(travel_s: float):
    commands = [(0.0, 1.0), (500.0, 0.0), (900.0, 1.0), (940.0, 0.0), (1000.0, 1.0)]
    trace = _run(Actuator.THERMAL, travel_s, commands, 2000.0)
    positions = [position for _, position in trace]
    assert all(0.0 <= p <= 1.0 for p in positions)
    steps = [abs(b - a) for a, b in itertools.pairwise(positions)]
    assert max(steps) <= 10.0 / travel_s + 1e-9


def test_a_wax_actuator_never_needs_the_history():
    """The position follows from the power alone: an empty history gives the same answer."""
    for powered in (1.0, 0.0):
        with_history = actuator_step(
            0.4, powered, Actuator.THERMAL, 180.0, deque([(0.0, 1.0)]), 5.0, 10.0
        )
        without = actuator_step(0.4, powered, Actuator.THERMAL, 180.0, deque(), 5.0, 10.0)
        assert with_history == without


@pytest.mark.parametrize(
    ("demand", "threshold", "expected"),
    [
        (0.5373, 0.10, 0.54),  # VT commands a whole percent
        (0.1234, 0.10, 0.12),
        (0.5, 0.10, 0.5),
        (0.0049, 0.0, 0.0),  # under half a percent: nothing
        (0.99, 0.10, 0.99),
        (0.05, 0.10, 0.0),  # still under the threshold
    ],
)
def test_valve_command_is_in_whole_percent(demand: float, threshold: float, expected: float):
    assert valve_command(demand, threshold) == pytest.approx(expected, abs=1e-12)
