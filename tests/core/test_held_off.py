"""The heating held off: what the chosen entity reads, followed over time.

Written from the rule, not from the code. Only "on" holds. A hold stands for 120 s on its last
reading once the entity cannot be read; "off" ends it at once. Times are seconds of a monotonic
clock.
"""

from __future__ import annotations

import dataclasses
import math
from typing import Any

import pytest

from custom_components.vtherm_zone_boiler_demand.core.held_off import (
    UNREADABLE_S,
    HeldOff,
    Signal,
    follow,
    held_for,
)
from custom_components.vtherm_zone_boiler_demand.core.params import HeldOffParams, field_range

NO_CLOCK = [None, math.nan, math.inf, -math.inf, True, "60", 10**400]


def after(*steps: tuple[Signal, object]) -> HeldOff:
    state = HeldOff()
    for signal, now in steps:
        state = follow(state, signal, now)
    return state


def test_the_names_of_the_contract() -> None:
    assert UNREADABLE_S == 120.0
    assert {signal.value for signal in Signal} == {"not_set", "on", "off", "unreadable"}
    assert HeldOff() == HeldOff(on=False, since=None, lost_at=None)
    with pytest.raises(dataclasses.FrozenInstanceError):
        HeldOff().on = True  # type: ignore[misc]
    assert HeldOffParams().entity_id is None
    assert field_range(HeldOffParams, "entity_id") is None


def test_on_holds_and_keeps_since_when() -> None:
    assert after((Signal.ON, 100.0)) == HeldOff(on=True, since=100.0)
    assert after((Signal.ON, 100.0), (Signal.ON, 5000.0)) == HeldOff(on=True, since=100.0)


@pytest.mark.parametrize("signal", [Signal.OFF, Signal.NOT_SET])
def test_off_or_nothing_picked_ends_a_hold_at_once(signal: Signal) -> None:
    assert after((Signal.ON, 100.0), (signal, 101.0)) == HeldOff()
    assert after((Signal.ON, 100.0), (Signal.UNREADABLE, 101.0), (signal, 102.0)) == HeldOff()
    assert after((signal, 100.0)) == HeldOff()


def test_what_cannot_be_read_holds_nothing_on_its_own() -> None:
    assert after((Signal.UNREADABLE, 0.0), (Signal.UNREADABLE, 1000.0)) == HeldOff()
    assert after((Signal.OFF, 0.0), (Signal.UNREADABLE, 1.0)) == HeldOff()


def test_a_hold_stands_for_two_minutes_without_a_reading() -> None:
    lost = after((Signal.ON, 10.0), (Signal.UNREADABLE, 100.0))
    assert lost == HeldOff(on=True, since=10.0, lost_at=100.0)
    stands = follow(lost, Signal.UNREADABLE, 219.9)
    assert stands == lost  # the two minutes count from the first evaluation that missed it
    assert follow(stands, Signal.UNREADABLE, 220.0) == HeldOff()
    assert follow(stands, Signal.UNREADABLE, 9000.0) == HeldOff()


def test_on_again_within_the_two_minutes_goes_on_as_the_same_hold() -> None:
    again = after((Signal.ON, 10.0), (Signal.UNREADABLE, 100.0), (Signal.ON, 200.0))
    assert again == HeldOff(on=True, since=10.0)
    assert follow(again, Signal.UNREADABLE, 300.0).lost_at == 300.0


def test_after_a_hold_has_run_out_the_next_on_begins_anew() -> None:
    steps = ((Signal.ON, 10.0), (Signal.UNREADABLE, 100.0), (Signal.UNREADABLE, 220.0))
    assert after(*steps, (Signal.UNREADABLE, 221.0)) == HeldOff()
    assert after(*steps, (Signal.ON, 300.0)) == HeldOff(on=True, since=300.0)


def test_a_clock_gone_back_before_the_loss_ends_the_hold() -> None:
    lost = after((Signal.ON, 10.0), (Signal.UNREADABLE, 100.0))
    assert follow(lost, Signal.UNREADABLE, 99.0) == HeldOff()


@pytest.mark.parametrize("now", [None, 50.0], ids=repr)
def test_a_since_that_is_missing_or_ahead_of_the_clock_is_replaced(now: float | None) -> None:
    since = None if now is None else 100.0
    state = follow(HeldOff(on=True, since=since), Signal.ON, 50.0)
    assert state == HeldOff(on=True, since=50.0)


@pytest.mark.parametrize("now", NO_CLOCK, ids=lambda value: type(value).__name__ + str(value)[:8])
def test_without_a_usable_clock_on_still_holds_and_a_lost_reading_does_not(now: Any) -> None:
    held = follow(HeldOff(), Signal.ON, now)
    assert (held.on, held.since, held.lost_at) == (True, None, None)
    assert held_for(held, 10.0) is None
    assert follow(HeldOff(on=True, since=1.0), Signal.UNREADABLE, now) == HeldOff()
    assert held_for(HeldOff(on=True, since=1.0), now) is None


def test_how_long_it_has_been_held() -> None:
    assert held_for(HeldOff(), 100.0) is None
    assert held_for(HeldOff(on=True, since=10.0), 100.0) == 90.0
    assert held_for(HeldOff(on=True, since=100.0), 10.0) == 0.0  # never negative
