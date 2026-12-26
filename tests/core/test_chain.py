"""The zones and the house together, minute by minute: the pattern of VT #2345 (warm zones held a
little above their setpoint at low valve openings, one cold zone short of its own), a small zone on
a relay that is open for part of each of its cycles, a gap in a zone's data, a zone's first reading.

Written from plan-0.1 items B and C (§8.4) and plan G (§4.6 to §4.8, §7.1: no start-up gate, no
resume delay, no "VT decides" except for wrong parameters and no clock; a zone's first known
reading counts an open valve as open at once), not from the code. A toy zone model only, with
numbers of its own: the simulator (P3) judged the values. This checks that the parts fit: the
rules' mechanics at pinned values (``ZONE``, ``HOUSE``), the two reference cases at the plugin's
defaults (D-35, ``NEW_ZONE``, ``NEW_HOUSE``).
"""

from __future__ import annotations

import itertools
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Any

import pytest

from custom_components.vtherm_fine_grained_demand.core.house import (
    Decision,
    HouseInput,
    HouseReason,
    HouseState,
    Outcome,
    Role,
    call_of,
    decide,
)
from custom_components.vtherm_fine_grained_demand.core.params import HouseParams, ZoneParams
from custom_components.vtherm_fine_grained_demand.core.zone import (
    Block,
    Reason,
    ZoneInput,
    ZoneResult,
    ZoneState,
    step_zone,
)

ZONE = ZoneParams(
    wait_on_k=0.5,
    wait_s=1200.0,
    reached_k=0.1,
    lasting=True,
    lasting_off=0.10,
    partial_on_k=0.3,
    persist_s=300.0,
    opening_s=0.0,
    level2_shortfall_k=1.0,
    level3_shortfall_k=2.0,
    level_s=300.0,
)
HOUSE = HouseParams(persist_s=300.0)
"""The values the plan's draft started from (before D-35), pinned: the tests of the rules'
mechanics (a wait of 20 minutes, a persistence of 5, an opening that follows the relay) keep their
minutes. The reference cases below run on ``NEW_ZONE`` and ``NEW_HOUSE`` instead."""
NEW_ZONE = replace(
    ZoneParams(),
    request_on=0.95,
    request_off=0.50,
    wait_on_k=0.2,
    wait_s=300.0,
    reached_k=0.05,
    lasting=False,
    partial_on_k=0.15,
)
NEW_HOUSE = HouseParams()
"""The plugin's defaults (D-35, plan J) for the reference cases, with the seven values their
minutes are derived from (the demand's start and end, the wait's start and length, the one shared
end, the lasting demand off, the half's start) written out: a default that moves after a
simulation does not move these cases' arithmetic; the table in ``test_params.py`` pins
the defaults themselves."""
SLOW = replace(ZONE, opening_s=180.0)


def _always(now: float) -> bool:
    return True


@dataclass
class Zone:
    """A toy zone: its temperature, setpoint and demand, and what VT reports of its emitter and of
    the freshness of its data at each moment."""

    temperature: float
    target: float
    demand: float | Callable[[float], float]
    weight: float = 1.0
    cycle_s: float | None = 600.0
    power_w: float | None = None
    opening: Callable[[float], object] = _always
    cools_above: bool = False
    """The zone loses ``loss`` K a step without a call also above its setpoint, down to it (the
    others only while short of it): a zone driven past its setpoint cools again."""
    fresh: Callable[[float], object] = _always
    window_open: object | Callable[[float], object] = False
    allowed: object | Callable[[float], object] = True
    state: ZoneState = field(default_factory=ZoneState)

    def reading(self, now: float) -> ZoneInput:
        return ZoneInput(
            heating_allowed=self.allowed(now) if callable(self.allowed) else self.allowed,
            window_open=self.window_open(now) if callable(self.window_open) else self.window_open,
            fresh=self.fresh(now),
            demand=self.demand(now) if callable(self.demand) else self.demand,
            current=self.temperature,
            target=self.target,
            opening=self.opening(now),
            cycle_s=self.cycle_s,
        )


@dataclass(frozen=True)
class Step:
    """One step of the chain: the house's decision and every zone's result."""

    now: float
    decision: Decision
    results: tuple[ZoneResult, ...]

    @property
    def heating(self) -> bool:
        return self.decision.outcome is Outcome.HEAT

    @property
    def asking(self) -> bool:
        """Some zone asks, even partly."""
        return any(result.request > 0.0 for result in self.results)

    @property
    def open_asking(self) -> bool:
        """Some zone that is open asks."""
        return any(result.open and result.request > 0.0 for result in self.results)


def run(
    zones: list[Zone],
    minutes: float,
    gain: float = 0.0,
    loss: float = 0.0,
    step_s: float = 60.0,
    zone_params: ZoneParams = ZONE,
    house_params: HouseParams = HOUSE,
    house: HouseState | None = None,
) -> list[Step]:
    """Each step: every zone's request, the house's answer; the boiler warms the cold zones by
    ``gain`` K a step, they lose ``loss`` K a step without it. The house starts fresh unless a
    ``house`` state says otherwise."""
    house = HouseState() if house is None else house
    steps = []
    for index in range(round(minutes * 60.0 / step_s)):
        now = index * step_s
        results = []
        for zone in zones:
            result = step_zone(zone.state, zone.reading(now), zone_params, now)
            zone.state = result.state
            results.append(result)
        calls = tuple(
            call_of(result, zone.weight, zone.power_w)
            for result, zone in zip(results, zones, strict=True)
        )
        decision = decide(house, HouseInput(calls), house_params, now)
        house = decision.state
        steps.append(Step(now, decision, tuple(results)))
        for zone in zones:
            if zone.temperature < zone.target:
                zone.temperature += gain if decision.outcome is Outcome.HEAT else -loss
            elif zone.cools_above and decision.outcome is not Outcome.HEAT:
                zone.temperature -= loss
    return steps


def run_new(zones: list[Zone], minutes: float, **changes: Any) -> list[Step]:
    """``run`` at the plugin's defaults (D-35), for the reference cases."""
    return run(zones, minutes, **{"zone_params": NEW_ZONE, "house_params": NEW_HOUSE, **changes})


def warm_zones() -> list[Zone]:
    """Zones held just above their setpoint at low valve openings."""
    return [Zone(21.2, 21.0, demand) for demand in (0.12, 0.16, 0.21, 0.26)]


def heat_steps(steps: list[Step]) -> list[int]:
    return [index for index, step in enumerate(steps) if step.heating]


def assert_the_call_rests_on_open_requests(steps: list[Step]) -> None:
    """Every step: a call needs an open zone that asks; no zone asking even partly, no call."""
    for index, step in enumerate(steps):
        if step.heating:
            assert step.open_asking, f"step {index}: a call with no open zone asking"
        if not step.asking:
            assert not step.heating, f"step {index}: a call with no zone asking"


# -- warm zones held ajar beside a cold one (the pattern of VT #2345) ---------------------------


def test_warm_zones_held_ajar_never_start_the_boiler() -> None:
    steps = run(warm_zones(), 120)
    assert {step.decision.outcome for step in steps} == {Outcome.IDLE}
    assert all(not step.asking for step in steps)
    assert all(step.decision.reason is HouseReason.NO_REQUESTS for step in steps)


def test_the_cold_zone_at_a_low_valve_opening_is_served_after_its_bounded_wait() -> None:
    """0.8 K short at a low valve opening: a half request from minute 5 does not call alone; the
    first call comes at minute 20, when the bounded wait asks fully."""
    zones = [*warm_zones(), Zone(20.2, 21.0, 0.17)]
    steps = run(zones, 180, gain=0.03, loss=0.01)
    assert heat_steps(steps)[0] == 20
    cold = [step.results[-1] for step in steps]
    assert cold[4].request == 0.0
    assert (cold[5].request, cold[5].reason) == (0.5, Reason.PARTIAL_SHORTFALL)
    assert all(step.decision.outcome is Outcome.IDLE for step in steps[:20])
    assert steps[4].decision.reason is HouseReason.NO_REQUESTS  # nothing asked yet
    assert steps[19].decision.reason is HouseReason.TOO_WEAK  # a half is asked, not enough
    assert (cold[20].request, cold[20].reason) == (1.0, Reason.WAITED)
    assert steps[20].decision.reason is HouseReason.REQUESTS


def test_the_call_for_the_cold_zone_is_one_stretch_that_ends_with_its_requests() -> None:
    steps = run([*warm_zones(), Zone(20.2, 21.0, 0.17)], 180, gain=0.03, loss=0.01)
    heating = heat_steps(steps)
    assert heating == list(range(heating[0], heating[-1] + 1))  # no gap, no restart
    assert steps[-1].decision.outcome is Outcome.IDLE
    assert not steps[heating[-1] + 1].open_asking  # it ended at the first step nobody asked


@pytest.mark.parametrize(
    ("temperature", "demand", "gain", "loss"),
    [
        (20.2, 0.17, 0.03, 0.01),  # served after its bounded wait, then warmer
        (18.0, 0.0, 0.05, 0.0),  # a big shortfall at a shut valve
        (20.2, 1.0, 0.0, 0.0),  # a wide-open valve that never warms the zone
    ],
)
def test_no_open_request_no_call_and_no_call_held_past_the_last_request(
    temperature: float, demand: float, gain: float, loss: float
) -> None:
    """Every minute of the 180: a call needs an open zone that asks; no zone asking even partly,
    no call; the call ends at the first minute no open zone asks."""
    steps = run([*warm_zones(), Zone(temperature, 21.0, demand)], 180, gain=gain, loss=loss)
    assert_the_call_rests_on_open_requests(steps)
    assert heat_steps(steps), "the cold zone is served at some point"


def test_a_wide_open_valve_that_never_warms_the_zone_keeps_the_call_all_the_time() -> None:
    steps = run([*warm_zones(), Zone(20.2, 21.0, 1.0)], 180)
    assert heat_steps(steps) == list(range(180))
    assert all(step.decision.reason is HouseReason.REQUESTS for step in steps)


def test_a_big_shortfall_at_a_shut_valve_is_served_at_once_and_then_released() -> None:
    """Plan I §3: 3 K short is past grade 2 (1 K for 5 minutes at the pinned draft): it asks fully
    at minute 5, not after the bounded wait's 20 minutes, and is released as the wait is."""
    steps = run([*warm_zones(), Zone(18.0, 21.0, 0.0)], 180, gain=0.05)
    heating = heat_steps(steps)
    assert heating[0] == 5
    assert heating == list(range(5, heating[-1] + 1))
    assert steps[-1].decision.outcome is Outcome.IDLE
    # nothing asked before the 300 s of grade 2; then fully, as "very cold", not the half of the
    # moderate shortfall that is due at the same minute
    assert steps[4].results[-1].request == 0.0
    assert steps[5].results[-1].grade == 3
    assert (steps[5].results[-1].request, steps[5].results[-1].reason) == (1.0, Reason.VERY_COLD)
    assert steps[5].decision.reason is HouseReason.REQUESTS


# -- a small switch zone: counted in its relay's ON phase -------------------------------------


def small_zone(
    weight: float = 2.0,
    temperature: float = 20.95,
    demand: float | Callable[[float], float] = 0.45,
    power_w: float | None = None,
) -> Zone:
    """A small zone on a relay: weight 2 ("may start the boiler alone"), demand 0.45, a 40-min
    cycle, 0.05 K short, the relay on for the first 45 % of each cycle (18 min)."""
    return Zone(
        temperature,
        21.0,
        demand,
        weight=weight,
        cycle_s=2400.0,
        power_w=power_w,
        opening=lambda now: (now % 2400.0) < 1080.0,
    )


def relay_on(minute: int) -> bool:
    """The small zone's relay at the start of a minute: on for 18 of each 40 minutes."""
    return minute % 40 < 18


def test_a_small_switch_zone_calls_in_its_relays_on_phase_after_its_first_window() -> None:
    steps = run([*warm_zones(), small_zone()], 180)
    assert heat_steps(steps) == [m for m in range(180) if m >= 40 and relay_on(m)]
    assert not any(step.heating for step in steps[:40])  # no call before the first window is over
    assert all(step.decision.reason is HouseReason.NO_REQUESTS for step in steps[:40])
    for minute, step in enumerate(steps):
        if minute >= 40 and not relay_on(minute):
            assert step.decision.reason is HouseReason.NO_OPENING
            assert step.results[-1].request == 0.5  # it asks; it is not open
        if step.heating:
            assert step.decision.reason is HouseReason.REQUESTS
    assert Outcome.DEFER not in {step.decision.outcome for step in steps}


def test_with_a_delay_the_small_switch_zone_counts_after_the_delay() -> None:
    steps = run([*warm_zones(), small_zone()], 180, zone_params=SLOW)
    expected = [m for m in range(180) if m >= 40 and relay_on(m) and m % 40 >= 3]
    assert heat_steps(steps) == expected
    for minute in (40, 41, 42):  # the relay is on, the delay not over
        assert steps[minute].decision.reason is HouseReason.NO_OPENING
        assert steps[minute].results[-1].request == 0.5
        assert steps[minute].results[-1].open is False
    # G §4.7: the zone's first reading found its relay on, so that first phase counts as open at
    # once (it asks nothing yet); the exception is used up, the later phases wait the delay
    assert [steps[minute].results[-1].open for minute in range(18)] == [True] * 18


# -- a 5-min-cycle switch zone: what a delay of 180 s does to it (pinned values) ----------------


def quick_zone() -> Zone:
    """Weight 2, demand 0.5, a 5-min cycle, 0.05 K short, the relay on for the first 150 s of each
    cycle."""
    return Zone(
        20.95,
        21.0,
        0.5,
        weight=2.0,
        cycle_s=300.0,
        opening=lambda now: (now % 300.0) < 150.0,
    )


def test_a_five_minute_cycle_zone_calls_at_every_relay_on_step_after_its_first_window() -> None:
    steps = run([*warm_zones(), quick_zone()], 30, step_s=30.0)
    expected = [i for i in range(60) if 30.0 * i >= 300.0 and (30.0 * i) % 300.0 < 150.0]
    assert heat_steps(steps) == expected
    assert expected[0] == 10  # the first relay-on step after the first window (300 s)
    assert not any(step.heating for step in steps[:10])
    for index, step in enumerate(steps[10:], start=10):
        if (30.0 * index) % 300.0 >= 150.0:
            assert step.decision.outcome is Outcome.IDLE  # never while the relay is off


def test_with_a_delay_of_180_seconds_a_150_second_on_phase_is_never_counted() -> None:
    """(b) A relay on for 150 s never reaches a 180 s delay: the zone is never counted. (The draft
    defaulted to 0 s for this reason; D-35's 180 s keeps it, for the actuators it is made for.)
    A zone seen before: its first reading is no exception (G §4.7 counts a relay found on at the
    first reading, and plan L then holds it through its breaks: the next test)."""
    quick = quick_zone()
    quick.state = ZoneState(seen=True)
    steps = run([*warm_zones(), quick], 60, step_s=30.0, zone_params=SLOW)
    assert heat_steps(steps) == []
    assert all(step.decision.outcome is Outcome.IDLE for step in steps)
    assert all(step.results[-1].request == 0.0 for step in steps[:10])
    assert all(not step.results[-1].open for step in steps)
    late = steps[20:]
    assert all(step.results[-1].request == 0.5 for step in late)  # it asks all the same
    assert all(step.decision.reason is HouseReason.NO_OPENING for step in late)


def test_a_five_minute_cycle_zone_found_on_at_its_first_reading_is_held_through_its_breaks() -> (
    None
):
    """Plan L, rule 1 read literally (the plan leaves it open): the first on phase counts as open
    at once (G §4.7), the OFF phase to expect at a demand of 0.5 on 300 s is 150 s (under the 180-s
    delay) and each 150-s break is shorter than the delay: the zone is open all along, and the
    house calls from the zone's first request, after its 300 s window, without a break."""
    steps = run([*warm_zones(), quick_zone()], 60, step_s=30.0, zone_params=SLOW)
    assert all(step.results[-1].open for step in steps)
    assert heat_steps(steps) == list(range(10, 120))


# -- the opening at the defaults (D-35: 180 s) ---------------------------------------------------


@pytest.mark.parametrize(
    ("length", "counted"),
    [
        (150.0, []),
        (180.0, []),  # on at 600 … 750, off at 780: the relay is seen on for 150 s at most
        (210.0, [780.0]),  # on at 780, 180 s after 600: counted from then, and no longer
        (300.0, [780.0, 810.0, 840.0, 870.0]),
    ],
    ids=["pulse_150s", "pulse_180s", "pulse_210s", "pulse_300s"],
)
def test_at_the_defaults_a_relay_zone_asking_fully_counts_only_once_its_relay_was_on_180_seconds(
    length: float, counted: list[float]
) -> None:
    """A zone asking fully on its demand, its relay on from 600 s for ``length`` seconds, steps of
    30 s: the boiler is called only in the steps at or after 180 s of the relay being on; before,
    the house answers "no opening" and does not call for it alone. The zone's cycle is unknown, so
    nothing is held through the relay's break (plan L: the next test holds it)."""
    zone = Zone(20.0, 21.0, 1.0, cycle_s=None, opening=lambda now: 600.0 <= now < 600.0 + length)
    steps = run_new([*warm_zones(), zone], 20, step_s=30.0)
    assert [step.now for step in steps if step.heating] == counted
    asked = steps[0].results[-1]
    assert (asked.request, asked.open) == (1.0, False)
    for step in steps:
        if not step.heating:
            assert step.decision.outcome is Outcome.IDLE
            assert step.decision.reason is HouseReason.NO_OPENING
        else:
            assert step.decision.reason is HouseReason.REQUESTS


@pytest.mark.parametrize(
    ("length", "counted"),
    [
        (150.0, []),
        (180.0, []),
        (210.0, [780.0, 810.0, 840.0, 870.0, 900.0, 930.0, 960.0]),  # held until 990 s
        (300.0, [780.0 + 30.0 * i for i in range(10)]),  # off from 900 s, held until 1080 s
    ],
    ids=["pulse_150s", "pulse_180s", "pulse_210s", "pulse_300s"],
)
def test_at_the_defaults_a_relay_zone_served_the_delay_is_held_through_its_break(
    length: float, counted: list[float]
) -> None:
    """Plan L: the same zone with a cycle of 600 s at a demand of 1 (no OFF phase to expect): once
    its relay has been on 180 s, it stays open 180 s after the relay goes off; a pulse that never
    serves the delay is never held."""
    zone = Zone(20.0, 21.0, 1.0, cycle_s=600.0, opening=lambda now: 600.0 <= now < 600.0 + length)
    steps = run_new([*warm_zones(), zone], 20, step_s=30.0)
    assert [step.now for step in steps if step.heating] == counted
    for step in steps:
        if not step.heating:
            assert step.decision.outcome is Outcome.IDLE
            assert step.decision.reason is HouseReason.NO_OPENING
        else:
            assert step.decision.reason is HouseReason.REQUESTS


def test_at_the_defaults_a_relay_cycling_in_under_180_seconds_calls_only_in_its_first_phase() -> (
    None
):
    """Negative: a short cycle (300 s, the relay on for 150 s each) never reaches the delay: the
    zone asks fully all the time and the boiler is never called for it — except in the first
    phase, found on at the zone's first reading and so counted open at once (G §4.7, the price the
    plan accepts): steps 0 to 120 s, never again. The zone's cycle is unknown here, so nothing is
    held through the relay's breaks (plan L; with a cycle, the first phase is held: the next
    tests)."""
    zone = Zone(20.0, 21.0, 1.0, cycle_s=None, opening=lambda now: now % 300.0 < 150.0)
    steps = run_new([*warm_zones(), zone], 60, step_s=30.0)
    assert heat_steps(steps) == [0, 1, 2, 3, 4]
    assert all(step.results[-1].request == 1.0 for step in steps)
    assert [step.results[-1].open for step in steps[:5]] == [True] * 5
    assert all(not step.results[-1].open for step in steps[5:])
    assert {step.decision.reason for step in steps[5:]} == {HouseReason.NO_OPENING}
    assert {step.decision.reason for step in steps[:5]} == {HouseReason.REQUESTS}


def test_a_relay_cycling_in_under_180_seconds_found_on_is_held_through_its_breaks() -> None:
    """Plan L, rule 1 read literally (the plan leaves it open): the same zone with its cycle known,
    300 s at a demand of 1 (no OFF phase to expect): counted at its first reading, then back on
    within every 150-s break: open all along, the boiler called all along. Seen before, the same
    zone is never counted and never calls."""
    cycling = Zone(20.0, 21.0, 1.0, cycle_s=300.0, opening=lambda now: now % 300.0 < 150.0)
    steps = run_new([*warm_zones(), cycling], 60, step_s=30.0)
    assert heat_steps(steps) == list(range(120))
    seen = Zone(20.0, 21.0, 1.0, cycle_s=300.0, opening=lambda now: now % 300.0 < 150.0)
    seen.state = ZoneState(seen=True)
    steps = run_new([*warm_zones(), seen], 60, step_s=30.0)
    assert heat_steps(steps) == []
    assert not any(step.results[-1].open for step in steps)


# -- the house's persistence at the defaults (D-35: 180 s) --------------------------------------


def lone_asker(**changes: Any) -> Zone:
    """A lone zone asking fully on its demand, its valve open from the start, no cycle known."""
    return Zone(20.0, 21.0, 1.0, cycle_s=None, **changes)


def test_at_the_defaults_a_lone_asker_with_its_valve_open_heats_from_its_first_step() -> None:
    """G §4.7 and §4.6: no start-up gate, no resume delay, and the valve found open at the zone's
    first known reading counts as open at once: the call comes at the first step, minute 0, and
    stays — nothing "VT decides" anywhere."""
    steps = run_new([lone_asker()], 20)
    assert {step.decision.outcome for step in steps} == {Outcome.HEAT}
    assert {step.decision.reason for step in steps} == {HouseReason.REQUESTS}
    assert all(step.results[0].open for step in steps)


def test_at_the_defaults_a_valve_found_closed_at_the_first_reading_waits_the_delay() -> None:
    """The exception is for a valve found open: one that opens later (here at 120 s) waits the
    opening delay of 180 s, counted from when it opened: heat from 300 s, minute 5."""
    zone = lone_asker(opening=lambda now: now >= 120.0)
    steps = run_new([zone], 20)
    assert heat_steps(steps) == list(range(5, 20))
    assert {steps[m].decision.reason for m in range(5)} == {HouseReason.NO_OPENING}
    assert {step.decision.outcome for step in steps[:5]} == {Outcome.IDLE}


def test_at_the_defaults_the_exception_is_used_once_per_zone() -> None:
    """The valve closes at minute 5 and opens again at minute 8: the second opening waits 180 s
    (heat again from minute 11), whatever the first reading was."""
    zone = lone_asker(opening=lambda now: not 300.0 <= now < 480.0)
    steps = run_new([zone], 20)
    assert heat_steps(steps) == [*range(0, 5), *range(11, 20)]


def test_at_the_defaults_a_zone_first_read_late_still_counts_its_open_valve_at_once() -> None:
    """The zone's data are stale for the first 30 minutes (a zone linked late, a sensor that was
    silent): its first known reading, at minute 30, is its first reading (G §4.7, accepted)."""
    late = lone_asker(fresh=lambda now: now >= 1800.0)
    steps = run_new([*warm_zones(), late], 40)
    assert heat_steps(steps) == list(range(30, 40))
    assert {step.decision.reason for step in steps[:30]} == {HouseReason.NO_REQUESTS}
    assert steps[29].decision.zones[4].role is Role.UNREADABLE
    assert steps[30].decision.zones[4].role is Role.COUNTED


def test_at_the_defaults_a_zone_off_at_its_first_reading_has_used_the_exception_up() -> None:
    """Off at its first reading, on at minute 10 with its valve open since the start: the valve is
    "really" open only after the delay (G §4.7: an off zone's reading uses the exception up)."""
    zone = lone_asker(allowed=lambda now: now >= 600.0)
    steps = run_new([*warm_zones(), zone], 30)
    assert heat_steps(steps) == list(range(13, 30))
    assert {step.decision.reason for step in steps[10:13]} == {HouseReason.NO_OPENING}
    assert {step.decision.reason for step in steps[:10]} == {HouseReason.NO_REQUESTS}


def test_at_the_defaults_the_power_criterion_holds_180_seconds_each_way() -> None:
    """0.12 K short (no request by it) at a demand of 0.9 on 2000 W (1800 W from the first step:
    the valve found open at the zone's first reading counts at once, G §4.7): on after 180 s held,
    minute 3. The demand then falls to 0.25 (500 W, under the 600 W stop) at minute 20: off after
    180 s held, minute 23."""
    zone = Zone(20.88, 21.0, lambda now: 0.9 if now < 1200.0 else 0.25, power_w=2000.0)
    steps = run_new(
        [zone], 30, house_params=replace(NEW_HOUSE, power_on_w=1000.0, power_off_w=600.0)
    )
    assert steps[0].decision.power_w == pytest.approx(1800.0)
    assert steps[3].decision.power_w == pytest.approx(1800.0)
    assert [step.decision.outcome for step in steps[:3]] == [Outcome.IDLE] * 3
    assert heat_steps(steps) == list(range(3, 23))
    assert steps[3].decision.reason is HouseReason.POWER
    assert steps[22].decision.reason is HouseReason.POWER
    assert steps[23].decision.reason is HouseReason.NO_REQUESTS


def test_at_the_defaults_a_dip_of_the_power_shorter_than_180_seconds_does_not_stop_the_call() -> (
    None
):
    """Negative: under the stop for 150 s (minutes 20 to 22.5) and back: the criterion is held, no
    change of the answer."""
    zone = Zone(20.88, 21.0, lambda now: 0.25 if 1200.0 <= now < 1350.0 else 0.9, power_w=2000.0)
    house = replace(NEW_HOUSE, power_on_w=1000.0, power_off_w=600.0)
    steps = run_new([zone], 30, step_s=30.0, house_params=house)
    assert next(s.now for s in steps if s.heating) == 180.0
    assert all(step.heating for step in steps[6:])  # on from 180 s, never off


# -- no start-up gate (G §4.6): a short cycle zone is no known gap any more ---------------------


def test_at_the_defaults_a_short_cycle_zone_asking_fully_calls_at_its_first_step() -> None:
    """A zone with a cycle under 180 s, asking fully and open from t=0: the valve found open at its
    first reading counts at once, so the call comes at 0 s — no settling, no wait for 120 s or
    180 s; it never calls with no zone open."""
    zone = Zone(20.0, 21.0, 1.0, cycle_s=120.0)
    steps = run_new([zone], 6, step_s=30.0)
    assert [step.now for step in steps if step.heating] == [step.now for step in steps]
    assert {step.decision.reason for step in steps} == {HouseReason.REQUESTS}
    for step in steps:
        if step.heating:
            assert any(result.open for result in step.results), step.now  # never with all shut


# -- flapping data: A's §13 ---------------------------------------------------------------------


def test_a_flapping_zone_still_finishes_its_wait_and_keeps_its_opening() -> None:
    """The cold zone's data are stale at minutes 3, 7, 11, 15 and 19, a minute each: its wait is
    not restarted (it asks fully at 20) and, since each gap is shorter than two minutes (plan
    §16.2), neither is its opening: the call comes at 20, with no wait for the delay."""
    gaps = {180.0, 420.0, 660.0, 900.0, 1140.0}
    cold = Zone(20.2, 21.0, 0.17, fresh=lambda now: now not in gaps)
    steps = run([*warm_zones(), cold], 40, gain=0.03, loss=0.01, zone_params=SLOW)
    cold_results = [step.results[-1] for step in steps]
    assert [cold_results[m].blocked for m in (3, 7, 11, 15, 19)] == [Block.STALE] * 5
    assert (cold_results[20].request, cold_results[20].reason) == (1.0, Reason.WAITED)
    assert cold_results[20].open is True
    assert steps[20].decision.outcome is Outcome.HEAT
    assert steps[20].decision.reason is HouseReason.REQUESTS
    assert heat_steps(steps)[0] == 20


def test_a_flapping_zone_whose_last_gap_lasts_two_minutes_proves_its_opening_again() -> None:
    """Stale at minutes 18 and 19: the gap is two minutes at the first good reading, so the wait
    is kept (it asks fully at 20) but the opening starts again: minutes 20–22 idle with
    ``NO_OPENING``, the first heat at 23."""
    gaps = {180.0, 420.0, 660.0, 900.0, 1080.0, 1140.0}
    cold = Zone(20.2, 21.0, 0.17, fresh=lambda now: now not in gaps)
    steps = run([*warm_zones(), cold], 40, gain=0.03, loss=0.01, zone_params=SLOW)
    cold_results = [step.results[-1] for step in steps]
    assert (cold_results[20].request, cold_results[20].reason) == (1.0, Reason.WAITED)
    assert cold_results[20].open is False
    for minute in (20, 21, 22):
        assert steps[minute].decision.outcome is Outcome.IDLE
        assert steps[minute].decision.reason is HouseReason.NO_OPENING
    assert heat_steps(steps)[0] == 23


def hour_of_gaps(gap_s: float) -> list[Step]:
    """A cold zone at the defaults, a step every 30 s: its emitter reads closed at the start (the
    first reading is used up), then open, but unknown for the first ``gap_s`` seconds of every
    150."""

    def opening(now: float) -> object:
        if now == 0.0:
            return False
        return None if now % 150.0 < gap_s else True

    return run_new([Zone(20.0, 21.0, 1.0, opening=opening)], 60, step_s=30.0)


@pytest.mark.parametrize("gap_s", [30.0, 90.0], ids=["gap_30s", "gap_90s"])
def test_an_opening_unknown_every_150_seconds_for_an_hour_still_calls(gap_s: float) -> None:
    """Plan §16.2: gaps shorter than the limit never restart the delay, so the zone proves its
    opening once (180 s after the first known open reading) and then calls at every reading that
    knows it; at the readings with no verdict it does not count, and the house says why."""
    steps = hour_of_gaps(gap_s)
    counted_from = gap_s + 180.0
    known = [step.now for step in steps if step.now % 150.0 >= gap_s and step.now > 0.0]
    assert [step.now for step in steps if step.heating] == [t for t in known if t >= counted_from]
    unknown = [step for step in steps if 0.0 < step.now and step.now % 150.0 < gap_s]
    assert unknown
    for step in unknown:
        assert step.decision.outcome is Outcome.IDLE
        assert step.decision.reason is HouseReason.OPENING_UNKNOWN
        assert step.decision.zones[0].role is Role.OPENING_UNKNOWN


def test_an_opening_unknown_for_two_minutes_of_every_150_seconds_never_calls() -> None:
    """Negative: a gap that reaches the limit restarts the delay each time and the window of
    known readings is shorter than the delay: no call in the hour, and never one with the zone
    unproved."""
    steps = hour_of_gaps(120.0)
    assert heat_steps(steps) == []
    assert all(step.decision.outcome is Outcome.IDLE for step in steps)


def test_without_any_persistence_the_same_gaps_would_restart_the_wait() -> None:
    """The contrast: a zone whose data flap every four minutes is never served by the wait; only
    once the gaps stop and it is 1 K short for 300 s does the very cold rule (plan I §3) ask."""
    gaps = {180.0, 420.0, 660.0, 900.0, 1140.0}
    cold = Zone(20.2, 21.0, 0.17, fresh=lambda now: now not in gaps)
    steps = run(
        [*warm_zones(), cold], 39, gain=0.03, loss=0.01, zone_params=replace(ZONE, persist_s=0.0)
    )
    cold_results = [step.results[-1] for step in steps]
    assert all(result.reason is not Reason.WAITED for result in cold_results)
    assert heat_steps(steps)[0] >= 25  # 1 K short from minute 20, held 300 s
    assert {result.reason for result in cold_results if result.request == 1.0} == {Reason.VERY_COLD}


# -- a zone's data gone (VT's own state is no input of the house any more, G §4.6) --------------


def a_call_held_by_a_half() -> list[Zone]:
    """B asks fully for minutes 0–9 (a wide-open valve, then shut; no cycle known, so no lasting
    demand); A, 0.4 K short at a low valve opening, asks half from minute 5 and holds the call
    from minute 10."""
    return [
        Zone(20.6, 21.0, 0.17),
        Zone(21.0, 21.0, lambda now: 1.0 if now < 600.0 else 0.0, cycle_s=None),
    ]


def test_the_only_zones_data_gone_for_a_minute_is_no_heat_for_that_minute_then_the_call() -> None:
    """G §4.6: no zone data → no heat, never "VT decides"; the minute after the gap the zone asks
    again at once and the call is back — no resume delay."""
    lone = Zone(20.0, 21.0, 1.0, fresh=lambda now: now != 300.0)
    steps = run([lone], 15)
    outcomes = [step.decision.outcome for step in steps]
    assert outcomes == [Outcome.HEAT] * 5 + [Outcome.IDLE] + [Outcome.HEAT] * 9
    assert (steps[5].decision.reason, steps[5].decision.zones[0].role) == (
        HouseReason.NO_ZONE_DATA,
        Role.UNREADABLE,
    )
    assert steps[5].decision.state.heating is False
    assert steps[6].decision.reason is HouseReason.REQUESTS


def test_a_held_call_is_dropped_when_every_zone_goes_unreadable_and_a_half_does_not_restart() -> (
    None
):
    """The call held by a half (zone A) and the other zone gone as well: nobody readable, the call
    ends, and a half does not start one again (G §4.6)."""
    zones = a_call_held_by_a_half()
    zones[0].fresh = lambda now: not 900.0 <= now < 960.0
    zones[1].fresh = lambda now: not 900.0 <= now < 960.0
    steps = run(zones, 20)
    assert [step.decision.outcome for step in steps[:15]] == [Outcome.HEAT] * 15
    assert steps[15].decision.outcome is Outcome.IDLE
    assert steps[15].decision.reason is HouseReason.NO_ZONE_DATA
    assert steps[15].decision.state.heating is False
    assert {step.decision.outcome for step in steps[16:]} == {Outcome.IDLE}


# -- contradictory and unknown zones -------------------------------------------------------------


@pytest.mark.parametrize("flag", ["heating_allowed", "window_open"])
def test_every_zone_with_an_unknown_mode_or_window_is_no_heat_not_a_hand_over(flag: str) -> None:
    """B-20: unknown is not "off": with every zone unavailable there is no zone data, which in
    control is "no heat" (G §4.6, D-1), never "VT decides"."""
    unknown = {"allowed": None} if flag == "heating_allowed" else {"window_open": None}
    zones = [Zone(21.2, 21.0, demand, **unknown) for demand in (0.12, 0.16, 0.21)]
    steps = run(zones, 10)
    assert {step.decision.outcome for step in steps} == {Outcome.IDLE}
    assert {step.decision.reason for step in steps} == {HouseReason.NO_ZONE_DATA}
    assert all(not step.decision.state.heating for step in steps)


def test_a_window_sensor_reading_unknown_every_15_minutes_does_not_restart_the_wait() -> None:
    """The cold zone's window reads None for one minute at 15 and 30: its bounded wait still
    asks at minute 20 and the first call is at 20."""
    cold = Zone(
        20.2,
        21.0,
        0.17,
        window_open=lambda now: None if now in (900.0, 1800.0) else False,
    )
    steps = run([*warm_zones(), cold], 40, gain=0.03, loss=0.01)
    assert steps[15].results[-1].blocked is Block.STALE
    assert heat_steps(steps)[0] == 20
    assert (steps[20].results[-1].request, steps[20].results[-1].reason) == (1.0, Reason.WAITED)


@pytest.mark.parametrize("changes", [{"window_open": True}, {"allowed": False}])
def test_a_zone_with_its_window_open_or_off_calls_for_nothing(changes: dict[str, bool]) -> None:
    """Negative: its valve open, its demand full, its power large — the zone counts nothing."""
    loud = Zone(20.0, 21.0, 1.0, power_w=50000.0, **changes)
    power = replace(HOUSE, power_on_w=1000.0, power_off_w=600.0)
    steps = run([*warm_zones(), loud], 30, house_params=power)
    assert {step.decision.outcome for step in steps} == {Outcome.IDLE}
    assert all(step.results[-1].request == 0.0 for step in steps)
    assert all(step.decision.power_w == 0.0 for step in steps)


def test_a_zone_whose_emitter_state_is_unknown_counts_as_not_open_and_is_no_heat() -> None:
    """Negative: VT cannot say whether the valve is open — the zone counts as not open (G §4.6),
    so no call is made for it, with the reason named; never a hand-over to VT."""
    for unknown in (None, "on", 1):
        steps = run([Zone(20.0, 21.0, 1.0, opening=lambda now, u=unknown: u)], 5)
        assert {step.decision.outcome for step in steps} == {Outcome.IDLE}
        assert {step.decision.reason for step in steps} == {HouseReason.OPENING_UNKNOWN}
        assert all(step.decision.state.heating is False for step in steps)


def test_a_call_under_way_ends_when_the_only_asking_zones_emitter_becomes_unknown() -> None:
    """The call is made, then the opening becomes unknown for good: the call ends at once (nothing
    else is open), and starts again when the state is known."""
    unknown_from = 600.0
    back_at = 900.0
    lone = Zone(
        20.0,
        21.0,
        1.0,
        opening=lambda now: None if unknown_from <= now < back_at else True,
    )
    steps = run([lone], 20)
    assert heat_steps(steps) == [*range(0, 10), *range(15, 20)]
    assert {steps[m].decision.reason for m in range(10, 15)} == {HouseReason.OPENING_UNKNOWN}
    assert steps[15].decision.reason is HouseReason.REQUESTS


def test_a_zone_of_unknown_opening_beside_an_open_one_asking_fully_changes_nothing() -> None:
    unknown = Zone(20.0, 21.0, 1.0, opening=lambda now: None)
    steps = run([unknown, Zone(20.0, 21.0, 1.0)], 5)
    assert {step.decision.outcome for step in steps} == {Outcome.HEAT}


def test_a_zone_of_known_closed_valve_asking_fully_is_no_call_and_no_handing_over() -> None:
    shut = Zone(20.0, 21.0, 1.0, opening=lambda now: False)
    steps = run([*warm_zones(), shut], 5)
    assert {step.decision.outcome for step in steps} == {Outcome.IDLE}
    assert {step.decision.reason for step in steps} == {HouseReason.NO_OPENING}


# -- VT's power criterion through the zone -------------------------------------------------------


POWER = replace(HOUSE, power_on_w=1000.0, power_off_w=600.0)


def test_the_power_criterion_counts_a_zone_short_of_its_setpoint_after_the_persistence() -> None:
    """0.15 K short at a demand of 0.9 on 2000 W: 1800 W held 300 s calls at minute 5."""
    steps = run([Zone(20.85, 21.0, 0.9, power_w=2000.0)], 30, house_params=POWER)
    assert heat_steps(steps)[0] == 5
    assert steps[5].decision.reason is HouseReason.POWER
    assert steps[5].decision.power_w == pytest.approx(1800.0)
    assert all(step.decision.outcome is Outcome.IDLE for step in steps[:5])


def test_the_power_criterion_ignores_a_zone_that_is_at_its_setpoint() -> None:
    """A valve held open at 90 % on a zone only 0.05 K short counts nothing: it is warm enough."""
    steps = run([Zone(20.95, 21.0, 0.9, power_w=2000.0)], 60, house_params=POWER)
    assert {step.decision.outcome for step in steps} == {Outcome.IDLE}
    assert all(step.decision.power_w == 0.0 for step in steps)


def test_the_power_criterion_ignores_a_zone_whose_valve_is_known_closed() -> None:
    shut = Zone(20.85, 21.0, 0.9, power_w=2000.0, opening=lambda now: False)
    steps = run([shut], 30, house_params=POWER)
    assert {step.decision.outcome for step in steps} == {Outcome.IDLE}
    assert all(step.decision.power_w == 0.0 for step in steps)


# -- item C, reference case: the pattern of VT #2345 -------------------------------------------
#
# Zones held ajar at low valve openings beside one cold zone: A 0.18 K short at a demand of 0.17
# (20.82 against 21.0, clear of the defaults' 0.15 K partial limit and 0.2 K wait limit), B and C
# 0.2 K above their setpoint at 0.12 and 0.26, D and E at their setpoint with their valves shut.
# Every zone 1000 W. The numbers are the test's own; the issue is cited for the pattern only.
#
# These run at the plugin's defaults (D-35: persistence 120 s, wait 300 s over 0.2 K, a half over
# 0.15 K, an opening delay of 180 s), so the minutes are derived from them: a zone short enough
# asks half after 2 minutes, the wait asks fully at minute 5. A valve found open at the zone's
# first reading counts as open at once (G §4.7), so the valves of this pattern count from minute 0
# and the delay of 180 s no longer shows (the floor zone's relay shows it from its second phase).

POWER_400 = replace(NEW_HOUSE, power_on_w=400.0, power_off_w=250.0)


def pattern(a_temperature: float = 20.82, b_temperature: float = 21.2) -> list[Zone]:
    return [
        Zone(a_temperature, 21.0, 0.17, power_w=1000.0),
        Zone(b_temperature, 21.0, 0.12, power_w=1000.0),
        Zone(21.2, 21.0, 0.26, power_w=1000.0),
        Zone(21.0, 21.0, 0.0, power_w=1000.0, opening=lambda now: False),
        Zone(21.0, 21.0, 0.0, power_w=1000.0, opening=lambda now: False),
    ]


def test_reference_vt_2345_with_the_defaults_the_cold_zone_asks_half_and_nothing_calls() -> None:
    """(a) Re-derived for D-35 and G. 0.18 K short, under the wait's 0.2 K: a half from minute 2
    (the persistence, 120 s); the valve was found open at the zone's first reading, so it counts
    from the start and minute 2 is counted at once; a half alone never calls."""
    steps = run_new(pattern(), 120)
    assert {step.decision.outcome for step in steps} == {Outcome.IDLE}
    assert [step.decision.reason for step in steps] == [HouseReason.NO_REQUESTS] * 2 + [
        HouseReason.TOO_WEAK  # a half is asked from minute 2: counted, and not enough
    ] * 118
    for minute, step in enumerate(steps):
        a, others = step.decision.zones[0], step.decision.zones[1:]
        assert step.results[0].open is True
        if minute < 2:
            assert (step.results[0].request, a.role, a.reason) == (0.0, Role.QUIET, Reason.NONE)
        else:
            assert (step.results[0].request, step.results[0].reason) == (
                0.5,
                Reason.PARTIAL_SHORTFALL,
            )
            assert (a.role, a.reason, a.weighted) == (
                Role.COUNTED,
                Reason.PARTIAL_SHORTFALL,
                0.5,
            )
            assert step.decision.weighted == 0.5
        assert [share.role for share in others] == [Role.QUIET] * 4
        assert [share.reason for share in others] == [Reason.NONE] * 4


def test_reference_vt_2345_the_power_criterion_counts_only_the_zone_short_of_its_setpoint() -> None:
    """VT's own sum (power × demand over the open zones) is 550 W — over the 400 W threshold,
    where VT would call; the plugin counts the cold zone only (170 W) and does not call.

    (a) At the defaults the valve, found open at the zone's first reading, counts from the first
    step (G §4.7): the 170 W from then, power criterion never reached (400 W)."""
    zones = pattern()
    vt_sum = sum(
        zone.power_w * zone.demand  # type: ignore[operator]
        for zone in zones
        if zone.opening(0.0) is True
    )
    assert vt_sum == pytest.approx(550.0)
    assert vt_sum > POWER_400.power_on_w  # type: ignore[operator]
    steps = run_new(zones, 120, house_params=POWER_400)
    assert {step.decision.outcome for step in steps} == {Outcome.IDLE}
    assert [step.decision.reason for step in steps] == [HouseReason.NO_REQUESTS] * 2 + [
        HouseReason.TOO_WEAK  # the half the cold zone asks from minute 2
    ] * 118
    for minute, step in enumerate(steps):
        shares = step.decision.zones
        assert shares[0].power_w == pytest.approx(170.0), minute
        assert shares[1].power_w == 0.0
        assert shares[2].power_w == 0.0
        assert step.decision.power_w == pytest.approx(170.0)
        assert step.decision.power_on is False


@pytest.mark.parametrize("temperature", [20.6, 20.4], ids=["0.4_k_short", "0.6_k_short"])
def test_reference_vt_2345_a_zone_over_the_waits_limit_is_served_after_its_wait(
    temperature: float,
) -> None:
    """(a) A 0.4 or 0.6 K short (over the defaults' 0.2 K wait; under the draft's 0.5 K the 0.4 K
    zone was only ever served by halves): half from minute 2, counted at once (G §4.7), the bounded
    wait (plan J: 300 s) asks fully at minute 5, the first call."""
    steps = run_new(pattern(a_temperature=temperature), 120)
    assert heat_steps(steps) == list(range(5, 120))
    assert all(step.decision.outcome is Outcome.IDLE for step in steps[:5])
    first = steps[5]
    assert first.decision.reason is HouseReason.REQUESTS
    assert (first.results[0].request, first.results[0].reason) == (1.0, Reason.WAITED)
    assert (first.decision.zones[0].role, first.decision.zones[0].reason) == (
        Role.COUNTED,
        Reason.WAITED,
    )


def test_reference_vt_2345_two_zones_asking_half_each_call_from_minute_two() -> None:
    """(a) A and B both 0.18 K short (20.82; B at 0.12): two halves from minute 2, exactly 1.0, a
    call at once, both valves having been found open at their first readings (G §4.7)."""
    steps = run_new(pattern(a_temperature=20.82, b_temperature=20.82), 120)
    assert heat_steps(steps) == list(range(2, 120))
    assert all(step.decision.reason is HouseReason.NO_REQUESTS for step in steps[:2])
    for step in steps[2:]:
        assert step.decision.reason is HouseReason.REQUESTS
        assert step.decision.weighted == 1.0
        assert [share.role for share in step.decision.zones[:2]] == [Role.COUNTED] * 2
        assert [share.reason for share in step.decision.zones[:2]] == [Reason.PARTIAL_SHORTFALL] * 2
        assert [share.role for share in step.decision.zones[2:]] == [Role.QUIET] * 3


def test_reference_vt_2345_the_call_ends_at_the_first_minute_no_open_zone_asks() -> None:
    """(a) The cold zone (20.4) with the boiler warming it by 0.03 K a minute and it losing 0.01 K
    without: one call from minute 5 (the wait, 300 s), ended by the zone's own release.

    Derived (plan M: every request goes on to the setpoint): five idle minutes cost 0.05 K, so
    the call starts at 20.35 (0.65 K short) and the zone is 0.03 K warmer each minute of it; the
    shortfall falls under the shared end (0.05 K) at minute 26 (0.02 K) and has stayed under it for
    120 s at minute 28: the last call minute is 27, minute 28 asks nothing (the half the zone asked
    from minute 2 ends with it)."""
    steps = run_new(pattern(a_temperature=20.4), 50, gain=0.03, loss=0.01)
    heating = heat_steps(steps)
    assert heating[0] == 5
    assert heating == list(range(5, heating[-1] + 1))  # one stretch
    assert heating[-1] == 27
    assert steps[26].results[0].shortfall == pytest.approx(0.02)
    before = steps[25].results[0].shortfall
    assert before is not None
    assert before >= NEW_ZONE.reached_k - 1e-6  # not yet at its setpoint: still asking
    assert steps[-1].decision.outcome is Outcome.IDLE
    assert not steps[heating[-1] + 1].open_asking  # it ended at the first step nobody asked
    assert_the_call_rests_on_open_requests(steps)


def test_reference_vt_2345_the_zone_that_cools_again_is_served_again_after_its_wait() -> None:
    """(a) After the first call (minutes 5–27) the zone, driven to 21.01 (past its setpoint, so it
    cools by 0.01 K a minute from minute 28): 0.15 K short at minute 44, 0.2 K at minute 49. The
    half it asks from minute 46 (0.15 K held 120 s) does not call; the wait (300 s from minute 49)
    asks fully at minute 54: a second call, and nothing in between."""
    zones = pattern(a_temperature=20.4)
    zones[0].cools_above = True
    steps = run_new(zones, 60, gain=0.03, loss=0.01)
    heating = heat_steps(steps)
    assert heating[:23] == list(range(5, 28))
    assert heating[23:] == list(range(54, 60))
    assert all(step.decision.outcome is Outcome.IDLE for step in steps[28:54])
    assert steps[45].results[0].request == 0.0
    assert (steps[46].results[0].request, steps[46].results[0].reason) == (
        0.5,
        Reason.PARTIAL_SHORTFALL,
    )
    assert steps[53].results[0].request == 0.5
    assert (steps[54].results[0].request, steps[54].results[0].reason) == (1.0, Reason.WAITED)
    assert_the_call_rests_on_open_requests(steps)


# -- item C, reference case: a small floor zone on a relay beside radiator zones -----------------
#
# Weight 2, demand 0.45, a 40-min cycle, the relay on for the first 18 minutes of each; 250 W;
# three of the warm zones beside it. At the plugin's defaults (D-35: the lasting demand off, a
# half over 0.15 K short, the opening 180 s, persistence 120 s) the floor asks on its shortfall:
# 0.18 K (20.82, under the wait's 0.2 K) from minute 2. Its first ON phase was found on at the
# zone's first reading, so it counts as open at once (G §4.7: minutes 0 to 17); from the second
# phase on it is counted from the third minute of each ON phase — the relay's minutes 3 to 17 of
# each 40.


def floor_house(floor: Zone, *more: Zone) -> list[Zone]:
    return [*warm_zones()[:3], floor, *more]


def floor_on_minutes(first: int, last: int) -> list[int]:
    """The minutes in [first, last) in which the floor zone's relay is on."""
    return [m for m in range(first, last) if relay_on(m)]


def floor_open_minutes(first: int, last: int) -> list[int]:
    """The minutes in [first, last) in which the floor zone counts, the first phase aside: its
    relay on for 180 s."""
    return [m for m in range(first, last) if relay_on(m) and m % 40 >= 3]


def floor_counted_minutes(last: int) -> list[int]:
    """The minutes before ``last`` in which the floor zone counts: the whole first ON phase (found
    on at its first reading, G §4.7), then the third minute of each phase on."""
    return [*range(0, 18), *floor_open_minutes(40, last)]


def test_reference_floor_zone_of_weight_two_calls_in_its_open_minutes_on_its_shortfall() -> None:
    """(a) Re-derived for D-35 and G: no lasting demand to wait for; 0.18 K short asks half from
    minute 2 (weight 2 × ½ = 1: it calls alone), counted in its first ON phase at once (minutes 2
    to 17) and from the third minute of each later relay ON phase."""
    steps = run_new(floor_house(small_zone(temperature=20.82, power_w=250.0)), 160)
    assert heat_steps(steps) == [m for m in floor_counted_minutes(160) if m >= 2]
    for minute, step in enumerate(steps):
        floor = step.decision.zones[3]
        if minute < 2:
            assert step.decision.reason is HouseReason.NO_REQUESTS
            assert floor.role is Role.QUIET
        elif minute in floor_counted_minutes(160):
            assert step.decision.reason is HouseReason.REQUESTS
            assert (floor.role, floor.reason, floor.weighted) == (
                Role.COUNTED,
                Reason.PARTIAL_SHORTFALL,
                1.0,
            )
        else:
            # relay off, or on for under 180 s: it asks (½ × 2) and is not counted
            assert (step.decision.outcome, step.decision.reason) == (
                Outcome.IDLE,
                HouseReason.NO_OPENING,
            )
            role = Role.OPENING if relay_on(minute) else Role.CLOSED  # §17.4
            assert (floor.role, floor.reason) == (role, Reason.PARTIAL_SHORTFALL)
            assert floor.asked == 1.0
            assert floor.weighted == 0.0


def test_reference_floor_zone_only_0_05_k_short_asks_nothing_at_the_defaults() -> None:
    """(a) D-35: the lasting demand is off. A floor 0.05 K short at a steady 0.45 demand — under
    the draft it asked half after its first 40-minute window — asks nothing and calls nothing: the
    shortfall is under the 0.15 K partial limit and the demand under 0.95."""
    steps = run_new(floor_house(small_zone(power_w=250.0)), 160)
    assert heat_steps(steps) == []
    assert {step.decision.reason for step in steps} == {HouseReason.NO_REQUESTS}
    assert all(step.results[3].request == 0.0 for step in steps)
    assert all(step.decision.zones[3].role is Role.QUIET for step in steps)


def test_reference_floor_zone_with_the_lasting_demand_on_calls_after_its_first_window() -> None:
    """(a) The opt-in at the defaults (lasting on, 0.30 / 0.20): 0.05 K short at a steady 0.45
    demand, the mean over the 40-minute cycle reaches 0.30 at its first window's end, minute 40;
    counted from the third minute of each ON phase (the opening, 180 s): minutes 43–57, 83–97…"""
    lasting = replace(NEW_ZONE, lasting=True)
    steps = run_new(floor_house(small_zone(power_w=250.0)), 160, zone_params=lasting)
    assert heat_steps(steps) == floor_open_minutes(40, 160)
    for minute, step in enumerate(steps):
        floor = step.decision.zones[3]
        if minute < 40:
            assert step.decision.reason is HouseReason.NO_REQUESTS
            assert floor.role is Role.QUIET
        elif minute in floor_open_minutes(40, 160):
            assert step.decision.reason is HouseReason.REQUESTS
            assert (floor.role, floor.reason, floor.weighted) == (
                Role.COUNTED,
                Reason.LASTING_DEMAND,
                1.0,
            )
        else:
            assert (step.decision.outcome, step.decision.reason) == (
                Outcome.IDLE,
                HouseReason.NO_OPENING,
            )
            role = Role.OPENING if relay_on(minute) else Role.CLOSED  # §17.4
            assert (floor.role, floor.reason) == (role, Reason.LASTING_DEMAND)
            assert floor.asked == 1.0
            assert floor.weighted == 0.0


def test_reference_floor_zone_of_weight_one_alone_never_calls() -> None:
    """(a) A half of weight 1 is 0.5: under the call's 1. Counted in its open minutes only."""
    steps = run_new(floor_house(small_zone(weight=1.0, temperature=20.82, power_w=250.0)), 160)
    assert heat_steps(steps) == []
    assert {step.decision.reason for step in steps[:2]} == {HouseReason.NO_REQUESTS}
    # from minute 2 the floor asks half: asked, and not enough, whether it counts or not
    assert {step.decision.reason for step in steps[2:]} == {HouseReason.TOO_WEAK}
    for minute in (2, 3, 10, 17, 43, 50, 57):  # a half in its open ON minutes, first phase too
        floor = steps[minute].decision.zones[3]
        assert (floor.role, floor.weighted) == (Role.COUNTED, 0.5)
    for minute in (20, 60):  # relay off
        assert steps[minute].decision.zones[3].role is Role.CLOSED
    for minute in (40, 41, 42):  # relay on for under 180 s (a later phase): its valve just opened
        assert steps[minute].decision.zones[3].role is Role.OPENING


def test_reference_floor_zone_of_weight_one_beside_a_radiator_calls_and_is_then_held() -> None:
    """(a) The radiator 0.18 K short (20.82, as the floor) and open asks half from minute 2, the
    floor's half joins it at once (its first ON phase was found on at its first reading, G §4.7):
    a call at minute 2, held through the floor's OFF phase while the radiator asks, and again
    counted by the floor in minutes 43–57, 83–97…"""
    radiator = Zone(20.82, 21.0, 0.17)
    steps = run_new(floor_house(small_zone(weight=1.0, temperature=20.82), radiator), 160)
    assert heat_steps(steps) == list(range(2, 160))
    assert all(step.decision.outcome is Outcome.IDLE for step in steps[:2])
    open_minutes = floor_counted_minutes(160)
    for minute in range(2, 160):
        reason = steps[minute].decision.reason
        assert reason is (HouseReason.REQUESTS if minute in open_minutes else HouseReason.HELD)
    held = steps[60].decision
    assert [share.role for share in held.zones[3:]] == [Role.CLOSED, Role.COUNTED]


def test_reference_floor_zone_counts_its_power_in_its_open_minutes_and_never_calls_by_power() -> (
    None
):
    """(a) 0.12 K short, 250 W at a demand of 0.45: 112.5 W while the relay has been on for 180 s
    (the whole first ON phase, found on at the zone's first reading, G §4.7), nothing while it is
    off or on for less; the call by power never comes (the sum stays far under the 1000 W
    threshold). 0.12 K is under the partial limit (0.15 K): no request either."""
    power = replace(NEW_HOUSE, power_on_w=1000.0, power_off_w=600.0)
    steps = run_new(
        floor_house(small_zone(weight=1.0, temperature=20.88, power_w=250.0)),
        160,
        house_params=power,
    )
    open_minutes = floor_counted_minutes(160)
    for minute, step in enumerate(steps):
        floor = step.decision.zones[3]
        assert floor.power_w == pytest.approx(112.5 if minute in open_minutes else 0.0)
        assert step.decision.power_on is False
        assert step.decision.reason is not HouseReason.POWER
    assert heat_steps(steps) == []


def test_reference_floor_zone_only_0_05_k_short_adds_no_power_at_all() -> None:
    power = replace(NEW_HOUSE, power_on_w=1000.0, power_off_w=600.0)
    steps = run_new(floor_house(small_zone(weight=1.0, power_w=250.0)), 160, house_params=power)
    assert all(step.decision.zones[3].power_w == 0.0 for step in steps)
    assert all(step.decision.power_w == 0.0 for step in steps)
    assert heat_steps(steps) == []


def test_reference_floor_zone_whose_demand_falls_is_released_at_the_end_of_its_window() -> None:
    """(a) With the lasting demand on (the opt-in), at the defaults' 0.30 / 0.20: demand 0.05
    from minute 80: the half request goes on through the window 80–120 (the floor calls in its
    open ON minutes 83–97) and is released at its end, minute 120, the mean being under 0.20 and
    the zone (0.03 K short, under the shared end of 0.05 K) at its setpoint in the plan's sense."""
    lasting = replace(NEW_ZONE, lasting=True)
    floor = small_zone(
        temperature=20.97, demand=lambda now: 0.45 if now < 4800.0 else 0.05, power_w=250.0
    )
    steps = run_new(floor_house(floor), 160, zone_params=lasting)
    assert heat_steps(steps) == floor_open_minutes(40, 120)
    assert steps[119].results[3].request == 0.5
    assert steps[120].results[3].request == 0.0
    assert all(step.decision.reason is HouseReason.NO_REQUESTS for step in steps[120:])


def test_reference_floor_zone_still_short_of_its_setpoint_is_not_released_by_a_low_mean() -> None:
    """Plan M: the half request is taken away only when the zone has reached its setpoint. The
    floor 0.05 K short (not under the shared end of 0.05 K: not reached) keeps its half through
    the window with the mean at 0.05, and goes on calling in its open ON minutes to the end."""
    lasting = replace(NEW_ZONE, lasting=True)
    floor = small_zone(
        temperature=20.95, demand=lambda now: 0.45 if now < 4800.0 else 0.05, power_w=250.0
    )
    steps = run_new(floor_house(floor), 200, zone_params=lasting)
    assert heat_steps(steps) == floor_open_minutes(40, 200)
    assert all(step.results[3].request == 0.5 for step in steps[40:])
    assert all(step.results[3].reason is Reason.LASTING_DEMAND for step in steps[40:])


def test_reference_floor_zone_released_once_the_shared_end_is_wider_than_its_shortfall() -> None:
    """The same floor, 0.05 K short, with the shared end at 0.1 K: it has reached its setpoint in
    the plan's sense and is released at the window's end, minute 120."""
    lasting = replace(NEW_ZONE, lasting=True, reached_k=0.1)
    floor = small_zone(
        temperature=20.95, demand=lambda now: 0.45 if now < 4800.0 else 0.05, power_w=250.0
    )
    steps = run_new(floor_house(floor), 160, zone_params=lasting)
    assert heat_steps(steps) == floor_open_minutes(40, 120)
    assert steps[119].results[3].request == 0.5
    assert steps[120].results[3].request == 0.0


def test_reference_floor_zone_whose_mean_sits_between_the_limits_is_released_not_held() -> None:
    """Negative (lasting on, 0.30 / 0.20): a peak turns the lasting demand on; the next window's
    mean sits at 0.15, under the 0.20 release, though it is over the draft's 0.10: it is released
    at the window's end and asks nothing, so the floor never calls again. Window 1 (minutes
    0–40): demand 0.45 — on at minute 40; window 2 (40–80): 0.15 — off at minute 80."""
    lasting = replace(NEW_ZONE, lasting=True)
    floor = small_zone(
        temperature=20.97, demand=lambda now: 0.45 if now < 2400.0 else 0.15, power_w=250.0
    )
    steps = run_new(floor_house(floor), 160, zone_params=lasting)
    assert steps[39].results[3].request == 0.0
    assert steps[40].results[3].request == 0.5
    assert steps[79].results[3].request == 0.5
    assert steps[80].results[3].request == 0.0
    assert heat_steps(steps) == floor_open_minutes(40, 80)
    assert all(step.results[3].request == 0.0 for step in steps[80:])
    assert all(step.decision.reason is HouseReason.NO_REQUESTS for step in steps[80:])
    assert all(step.decision.zones[3].role is Role.QUIET for step in steps[80:])


# -- G: no start-up gate; what the toy house does at its start and with unreadable zones --------


def asker(**changes: object) -> Zone:
    """A lone zone that asks fully on its demand: a call as soon as it is open."""
    return Zone(20.0, 21.0, 1.0, **changes)  # type: ignore[arg-type]


def test_a_fresh_house_with_an_asking_zone_calls_at_its_first_step() -> None:
    """The start-up gate is gone (G §4.6): no settling, no "VT decides" for ten minutes."""
    steps = run([*warm_zones(), asker()], 30)
    assert heat_steps(steps) == list(range(30))
    assert {step.decision.reason for step in steps} == {HouseReason.REQUESTS}
    assert {step.decision.outcome for step in steps} == {Outcome.HEAT}


@pytest.mark.parametrize("cycle_s", [None, 120.0, 600.0, 2400.0])
def test_the_zones_cycle_does_not_hold_the_first_call_back(cycle_s: float | None) -> None:
    """A zone with a long cycle, or none known, used to hold the whole house's gate closed."""
    steps = run([*warm_zones(), asker(cycle_s=cycle_s)], 60)
    assert heat_steps(steps) == list(range(60))


def test_one_zone_stale_for_a_minute_at_minute_four_is_no_call_for_that_minute_only() -> None:
    zone = asker(fresh=lambda now: now != 240.0)
    steps = run([*warm_zones(), zone], 30)
    assert heat_steps(steps) == [m for m in range(30) if m != 4]
    assert steps[4].decision.zones[4].role is Role.UNREADABLE
    assert (steps[4].decision.outcome, steps[4].decision.reason) == (
        Outcome.IDLE,
        HouseReason.NO_REQUESTS,
    )


def test_one_zone_that_is_never_fresh_is_never_heard_and_holds_nobody_back() -> None:
    steps = run([*warm_zones(), asker(fresh=lambda now: False)], 120)
    assert {step.decision.outcome for step in steps} == {Outcome.IDLE}
    assert {step.decision.reason for step in steps} == {HouseReason.NO_REQUESTS}
    last = steps[-1].decision.zones
    assert last[4].role is Role.UNREADABLE
    assert last[4].asked == 0.0
    assert [share.role for share in last[:4]] == [Role.QUIET] * 4


def test_the_only_zone_never_fresh_is_no_zone_data_all_along() -> None:
    steps = run([asker(fresh=lambda now: False)], 120)
    assert {step.decision.outcome for step in steps} == {Outcome.IDLE}
    assert {step.decision.reason for step in steps} == {HouseReason.NO_ZONE_DATA}
    assert all(not step.decision.state.heating for step in steps)


def test_one_zone_whose_opening_is_never_known_is_idle_with_its_reason_not_a_hand_over() -> None:
    """The asking zone's valve state unknown beside quiet zones: IDLE, ``OPENING_UNKNOWN``."""
    steps = run([*warm_zones(), asker(opening=lambda now: None)], 120)
    assert {step.decision.outcome for step in steps} == {Outcome.IDLE}
    assert {step.decision.reason for step in steps} == {HouseReason.OPENING_UNKNOWN}
    assert steps[-1].decision.zones[4].role is Role.OPENING_UNKNOWN
    assert all(not step.decision.state.heating for step in steps)


def test_a_zone_that_is_off_with_no_fresh_data_holds_nobody_back() -> None:
    off = Zone(21.0, 21.0, 0.0, allowed=False, fresh=lambda now: False)
    steps = run([*warm_zones(), off], 120)
    assert {step.decision.outcome for step in steps} == {Outcome.IDLE}
    assert {step.decision.reason for step in steps} == {HouseReason.NO_REQUESTS}


def test_a_zone_that_is_off_with_fresh_data_does_not_hold_the_call_either() -> None:
    off = Zone(21.0, 21.0, 0.0, allowed=False)
    steps = run([*warm_zones(), asker(), off], 30)
    assert heat_steps(steps) == list(range(30))
    assert steps[0].decision.reason is HouseReason.REQUESTS


def test_a_later_stale_zone_ends_the_call_for_its_minutes_only() -> None:
    zone = asker(fresh=lambda now: not 1200.0 <= now < 1260.0)
    steps = run([*warm_zones(), zone], 40)
    assert steps[20].decision.zones[4].role is Role.UNREADABLE
    assert steps[20].decision.outcome is Outcome.IDLE
    assert heat_steps(steps) == [m for m in range(40) if m != 20]


# -- item C: flapping, fast (A's §13) ------------------------------------------------------------


def changes_of(outcomes: list[Outcome]) -> int:
    """How many times the answer changes from one step to the next."""
    return sum(1 for before, after in itertools.pairwise(outcomes) if before is not after)


def test_fast_flapping_of_a_lone_zones_data_is_no_heat_in_each_gap_and_the_call_between() -> None:
    """G §4.6: no resume delay and no hand-over: each gap minute is "no zone data", no heat; the
    next minute the zone asks again and the call is back. (The runtime's "no flipping" of the
    answer is not the core's: here the outcome alternates.)"""
    gap_minutes = set(range(5, 16, 2))
    lone = Zone(20.0, 21.0, 1.0, fresh=lambda now: now not in {60.0 * m for m in gap_minutes})
    steps = run([lone], 30)
    for minute, step in enumerate(steps):
        if minute in gap_minutes:
            assert (step.decision.outcome, step.decision.reason) == (
                Outcome.IDLE,
                HouseReason.NO_ZONE_DATA,
            )
            assert step.decision.state.heating is False
        else:
            assert (step.decision.outcome, step.decision.reason) == (
                Outcome.HEAT,
                HouseReason.REQUESTS,
            )
    assert changes_of([step.decision.outcome for step in steps]) == 12
    assert Outcome.DEFER not in {step.decision.outcome for step in steps}


def test_fast_flapping_of_a_zones_opening_is_no_heat_in_each_gap_and_the_call_between() -> None:
    """At setpoint and asking on its demand: with its emitter's state unknown at minutes 5, 7, …,
    15 the house is idle with ``OPENING_UNKNOWN`` in each gap (an unknown opening counts as not
    open) and the call is back the minute after — never a defer."""
    gap_minutes = set(range(5, 16, 2))
    gaps = {60.0 * m for m in gap_minutes}
    lone = Zone(21.0, 21.0, 1.0, opening=lambda now: None if now in gaps else True)
    steps = run([lone], 30)
    for minute, step in enumerate(steps):
        if minute in gap_minutes:
            assert (step.decision.outcome, step.decision.reason) == (
                Outcome.IDLE,
                HouseReason.OPENING_UNKNOWN,
            )
            assert step.decision.state.heating is False
        else:
            assert (step.decision.outcome, step.decision.reason) == (
                Outcome.HEAT,
                HouseReason.REQUESTS,
            )
    assert Outcome.DEFER not in {step.decision.outcome for step in steps}


def test_a_held_call_is_not_kept_by_a_zone_whose_opening_flaps_beside_a_half() -> None:
    """A call held by a half (zone A open and asking half) is not touched by another zone's
    unknown opening: the call goes on, held, the whole time."""
    zones = a_call_held_by_a_half()
    zones[1].opening = lambda now: None if 960.0 <= now < 1200.0 else True
    steps = run(zones, 30)
    assert [step.decision.outcome for step in steps[:10]] == [Outcome.HEAT] * 10
    assert all(step.decision.outcome is Outcome.HEAT for step in steps[10:])
    assert all(step.decision.reason is HouseReason.HELD for step in steps[10:])


# -- item C: a zone's own data flapping among readable zones (C-15's residual) ------------------


def test_a_zone_whose_data_flap_among_readable_zones_alternates_heat_and_idle() -> None:
    """Recorded for P3 and the flicker diagnostic: an unknown zone asks nothing in its gaps
    (B-5), so the call drops and returns with each gap; no defer, as the others are readable."""
    gaps = {60.0 * m for m in range(15, 26, 2)}
    cold = Zone(20.0, 21.0, 1.0, fresh=lambda now: now not in gaps)
    steps = run([*warm_zones(), cold], 30)
    for minute, step in enumerate(steps):
        flapping = 15 <= minute <= 25 and minute % 2 == 1
        if flapping:
            assert (step.decision.outcome, step.decision.reason) == (
                Outcome.IDLE,
                HouseReason.NO_REQUESTS,
            )
            assert step.decision.zones[4].role is Role.UNREADABLE
        else:
            assert (step.decision.outcome, step.decision.reason) == (
                Outcome.HEAT,
                HouseReason.REQUESTS,
            )
    outcomes = [step.decision.outcome for step in steps]
    assert changes_of(outcomes) == 12
    assert Outcome.DEFER not in set(outcomes)


def test_a_call_held_by_a_half_is_dropped_by_one_gap_of_that_zone_and_not_started_again() -> None:
    """Zone A's data gone for one minute (15): the held call drops at once (B's rule: unknown asks
    nothing) and A's half alone cannot start one again."""
    zones = a_call_held_by_a_half()
    zones[0].fresh = lambda now: now != 900.0
    steps = run(zones, 30)
    assert [step.decision.outcome for step in steps[:15]] == [Outcome.HEAT] * 15
    assert {step.decision.outcome for step in steps[15:]} == {Outcome.IDLE}
    assert steps[15].decision.reason is HouseReason.NO_REQUESTS
    assert steps[16].results[0].request == 0.5
    assert steps[16].decision.reason is HouseReason.TOO_WEAK
