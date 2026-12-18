"""VT's central-boiler decision as the simulator models it (plan-0.1 item D, §3, §5.3, §6.3, §8.3):
the device count with VT's valve rule, the power sum with its rounding, the thresholds (each
disabled at 0, the power one read as an integer), the held state while VT starts or its demand is
unknown, and the activation delay.

Written from the plan's reading of VT's documented behaviour, not from VT's code.
"""

from __future__ import annotations

import math
from collections.abc import Callable

import pytest

from sim.vt import (
    VtSettings,
    VtState,
    ZoneView,
    vt_calls,
    vt_count,
    vt_power_w,
    vt_step,
    vt_valve_active,
)

Views = Callable[..., ZoneView]


# --- a valve counts as a device only when VT's reported opening says so -------------------------


@pytest.mark.parametrize(
    ("reported", "kwargs", "expected"),
    [
        (0.0, {}, False),  # a closed valve with VT's defaults
        (0.5, {}, True),  # any opening above 0 %
        (1.0, {}, True),
        (100.0, {}, True),
        (5.0, {"min_open_pct": 5.0}, False),  # at the minimum opening: not over it
        (5.5, {"min_open_pct": 5.0}, True),
        (10.0, {"max_closing_pct": 90.0}, False),  # 100 − 90 = 10 %: at it, not over
        (10.5, {"max_closing_pct": 90.0}, True),
        (10.0, {"max_closing_pct": 90.0, "regulation": True}, False),
        (10.5, {"max_closing_pct": 90.0, "regulation": True}, True),
        (3.0, {"min_open_pct": 5.0, "regulation": True}, True),  # a regulation valve ignores it
        (None, {}, False),  # not reported: not counted
        (math.nan, {}, False),  # a reading that is no number: not counted
        (-5.0, {}, False),
    ],
)
def test_vt_valve_active(reported: float | None, kwargs: dict[str, object], expected: bool):
    assert vt_valve_active(reported, **kwargs) is expected


# --- the count ---------------------------------------------------------------------------------


def test_the_count_counts_devices_not_zones(view_factory: Views):
    views = [
        view_factory(name="a", devices_active=2),  # two devices of one zone count 2
        view_factory(name="b", devices_active=0),
        view_factory(name="c", devices_active=1),
    ]
    assert vt_count(views) == 3


def test_the_count_of_no_views_is_zero():
    assert vt_count([]) == 0


# --- the power ---------------------------------------------------------------------------------


def test_the_power_counts_a_closed_valve_at_its_demand(view_factory: Views):
    # a valve zone at 0.05 under its threshold of 0.10 is closed, yet adds 0.05 × its power
    view = view_factory(demand=0.05, devices_active=0, power_w=1000.0)
    assert vt_power_w([view]) == pytest.approx(50.0)


def test_the_power_is_the_sum_of_power_times_demand(view_factory: Views):
    views = [
        view_factory(name="a", demand=0.5, power_w=1000.0),
        view_factory(name="b", demand=0.25, power_w=800.0),
        view_factory(name="c", demand=0.0, power_w=5000.0),
    ]
    assert vt_power_w(views) == pytest.approx(500.0 + 200.0)


def test_each_zone_is_rounded_to_a_hundredth_of_a_watt(view_factory: Views):
    # 100 W × 0.123456 = 12.3456 → 12.35; twice → 24.70 (VT rounds each, then adds)
    views = [
        view_factory(name="a", demand=0.123456, power_w=100.0),
        view_factory(name="b", demand=0.123456, power_w=100.0),
    ]
    assert vt_power_w(views) == pytest.approx(24.70, abs=1e-9)


def test_a_zone_without_a_demand_adds_no_power(view_factory: Views):
    views = [view_factory(name="a", demand=None, power_w=1000.0)]
    assert vt_power_w(views) == 0.0


# --- the call ------------------------------------------------------------------------------------


def test_count_at_the_threshold_calls_and_under_it_does_not(view_factory: Views):
    settings = VtSettings(count=1, power_w=0.0)
    assert vt_calls(settings, [view_factory(devices_active=1)]) is True
    assert vt_calls(settings, [view_factory(devices_active=0)]) is False
    two = VtSettings(count=2, power_w=0.0)
    assert vt_calls(two, [view_factory(devices_active=1)]) is False
    assert vt_calls(two, [view_factory(devices_active=2)]) is True
    split = [view_factory(name="a", devices_active=1), view_factory(name="b", devices_active=1)]
    assert vt_calls(two, split) is True


def test_a_threshold_of_zero_disables_its_criterion(view_factory: Views):
    busy = [view_factory(devices_active=3, demand=1.0, power_w=5000.0)]
    assert vt_calls(VtSettings(count=0, power_w=0.0), busy) is False
    assert vt_calls(VtSettings(count=0, power_w=1000.0), busy) is True  # only the power one is on
    assert vt_calls(VtSettings(count=1, power_w=0.0), busy) is True  # only the count one is on


def test_power_at_the_threshold_calls_and_a_watt_under_does_not(view_factory: Views):
    settings = VtSettings(count=0, power_w=450.0)
    at = [view_factory(demand=0.45, power_w=1000.0)]  # 450.0
    under = [view_factory(demand=0.449, power_w=1000.0)]  # 449.0
    assert vt_calls(settings, at) is True
    assert vt_calls(settings, under) is False


def test_the_power_threshold_is_read_as_an_integer(view_factory: Views):
    settings = VtSettings(count=0, power_w=450.7)  # int(450.7) = 450
    assert vt_calls(settings, [view_factory(demand=0.45, power_w=1000.0)]) is True  # 450.0
    assert vt_calls(settings, [view_factory(demand=0.4499, power_w=1000.0)]) is False  # 449.9


def test_either_criterion_calls(view_factory: Views):
    settings = VtSettings(count=2, power_w=900.0)
    count_only = [
        view_factory(name="a", devices_active=1),
        view_factory(name="b", devices_active=1),
    ]
    power_only = [view_factory(name="a", demand=1.0, power_w=1000.0, devices_active=0)]
    neither = [view_factory(name="a", demand=0.1, power_w=1000.0, devices_active=1)]
    assert vt_calls(settings, count_only) is True
    assert vt_calls(settings, power_only) is True
    assert vt_calls(settings, neither) is False


def test_with_both_thresholds_off_nothing_ever_calls(view_factory: Views):
    off = VtSettings(count=0, power_w=0.0)
    busy = [view_factory(name=n, devices_active=4, demand=1.0, power_w=9000.0) for n in "abc"]
    assert vt_calls(off, busy) is False


# --- the step: held states and the delay ---------------------------------------------------------


def test_the_decision_follows_the_condition_without_a_delay(view_factory: Views):
    settings, state = VtSettings(count=1), VtState()
    assert vt_step(settings, state, [view_factory(devices_active=1)], 0.0) is True
    assert state.on is True
    assert vt_step(settings, state, [view_factory(devices_active=0)], 10.0) is False  # off at once
    assert state.on is False


def test_while_starting_the_last_decision_is_kept(view_factory: Views):
    settings = VtSettings(count=1)
    on = VtState(on=True, starting=True)
    assert vt_step(settings, on, [view_factory(devices_active=0)], 0.0) is True
    assert on.on is True
    off = VtState(on=False, starting=True)
    assert vt_step(settings, off, [view_factory(devices_active=1)], 0.0) is False
    assert off.on is False


def test_with_a_demand_unknown_the_boiler_keeps_its_last_state(view_factory: Views):
    settings = VtSettings(count=1)
    unknown = view_factory(name="u", demand=None, devices_active=0)
    on = VtState(on=True)
    assert vt_step(settings, on, [unknown, view_factory(name="b", devices_active=0)], 0.0) is True
    off = VtState(on=False)
    assert vt_step(settings, off, [unknown, view_factory(name="b", devices_active=1)], 0.0) is False


def test_the_activation_delay_holds_the_start_back(view_factory: Views):
    settings = VtSettings(count=1, activation_delay_s=180.0)
    state = VtState()
    busy = [view_factory(devices_active=1)]
    assert vt_step(settings, state, busy, 0.0) is False  # the condition starts the delay
    assert state.pending_since == 0.0
    assert vt_step(settings, state, busy, 170.0) is False  # still running
    assert vt_step(settings, state, busy, 190.0) is True  # re-checked at its end: on
    assert state.on is True


def test_a_condition_that_fails_within_the_delay_cancels_it(view_factory: Views):
    settings = VtSettings(count=1, activation_delay_s=180.0)
    state = VtState()
    busy, idle = [view_factory(devices_active=1)], [view_factory(devices_active=0)]
    vt_step(settings, state, busy, 0.0)
    assert vt_step(settings, state, idle, 100.0) is False
    assert state.pending_since is None
    vt_step(settings, state, busy, 120.0)  # a fresh delay from here, not from 0
    assert vt_step(settings, state, busy, 120.0 + 170.0) is False
    assert vt_step(settings, state, busy, 120.0 + 190.0) is True


def test_stopping_is_never_delayed(view_factory: Views):
    settings = VtSettings(count=1, activation_delay_s=180.0)
    state = VtState(on=True)
    assert vt_step(settings, state, [view_factory(devices_active=0)], 0.0) is False
    assert state.on is False
    assert state.pending_since is None
