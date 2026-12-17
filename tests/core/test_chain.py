"""The zones and the house together, minute by minute: the pattern of VT #2345 (warm zones held a
little above their setpoint at low valve openings, one cold zone short of its own), a small zone on
a relay that is open for part of each of its cycles, a gap in a zone's data, VT's own state
unknown for a minute, the start-up gate, the resume delay.

Written from plan-0.1 items B and C (§8.4), not from the code. A toy zone model only, with numbers
of its own: the simulator (P3) judges the values. This checks that the parts fit, at the plan's
default values.
"""

from __future__ import annotations

import itertools
from collections.abc import Callable
from dataclasses import dataclass, field, replace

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

ZONE, HOUSE = ZoneParams(), HouseParams()
SLOW = replace(ZONE, opening_s=180.0)
OPEN_GATE = HouseState(started=True)
"""The house's state with its start-up gate open: B's cases start from it."""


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
    vt: Callable[[float], object] = _always,
    house: HouseState = OPEN_GATE,
) -> list[Step]:
    """Each step: every zone's request, the house's answer; the boiler warms the cold zones by
    ``gain`` K a step, they lose ``loss`` K a step without it. The house starts with its gate open
    unless a ``house`` state says otherwise (``HouseState()``: a fresh start)."""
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
        decision = decide(house, HouseInput(calls, vt(now)), house_params, now)
        house = decision.state
        steps.append(Step(now, decision, tuple(results)))
        for zone in zones:
            if zone.temperature < zone.target:
                zone.temperature += gain if decision.outcome is Outcome.HEAT else -loss
    return steps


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
    assert steps[19].decision.reason is HouseReason.NO_REQUESTS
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


def test_a_big_shortfall_at_a_shut_valve_is_served_after_the_wait_and_then_released() -> None:
    steps = run([*warm_zones(), Zone(18.0, 21.0, 0.0)], 180, gain=0.05)
    heating = heat_steps(steps)
    assert heating[0] == 20
    assert heating == list(range(20, heating[-1] + 1))
    assert steps[-1].decision.outcome is Outcome.IDLE
    # the grade (information) never became a request on its own: 3 K short at minute 5
    assert steps[5].results[-1].grade == 3
    assert steps[5].results[-1].request == 0.5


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


# -- a 5-min-cycle switch zone: why the opening's delay defaults to 0 --------------------------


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
    """The reason the default is 0: a relay on for 150 s never reaches a 180 s delay."""
    steps = run([*warm_zones(), quick_zone()], 60, step_s=30.0, zone_params=SLOW)
    assert heat_steps(steps) == []
    assert all(step.decision.outcome is Outcome.IDLE for step in steps)
    assert all(not step.results[-1].open for step in steps)
    late = steps[20:]
    assert all(step.results[-1].request == 0.5 for step in late)  # it asks all the same
    assert all(step.decision.reason is HouseReason.NO_OPENING for step in late)


# -- flapping data: A's §13 ---------------------------------------------------------------------


def test_a_flapping_zone_still_finishes_its_wait_and_its_opening_is_proved_again() -> None:
    """The cold zone's data are stale at minutes 3, 7, 11, 15 and 19: its wait is not restarted
    (it asks fully at 20), but its opening is re-proved after the last gap, so the call waits for
    the delay (minutes 20–22 idle with ``NO_OPENING``, the first heat at 23)."""
    gaps = {180.0, 420.0, 660.0, 900.0, 1140.0}
    cold = Zone(20.2, 21.0, 0.17, fresh=lambda now: now not in gaps)
    steps = run([*warm_zones(), cold], 40, gain=0.03, loss=0.01, zone_params=SLOW)
    cold_results = [step.results[-1] for step in steps]
    assert [cold_results[m].blocked for m in (3, 7, 11, 15, 19)] == [Block.STALE] * 5
    assert (cold_results[20].request, cold_results[20].reason) == (1.0, Reason.WAITED)
    assert cold_results[20].open is False
    for minute in (20, 21, 22):
        assert steps[minute].decision.outcome is Outcome.IDLE
        assert steps[minute].decision.reason is HouseReason.NO_OPENING
    assert heat_steps(steps)[0] == 23


def test_without_any_persistence_the_same_gaps_would_restart_the_wait() -> None:
    """The contrast: a zone whose data flap every four minutes would never be served."""
    gaps = {180.0, 420.0, 660.0, 900.0, 1140.0}
    cold = Zone(20.2, 21.0, 0.17, fresh=lambda now: now not in gaps)
    steps = run(
        [*warm_zones(), cold], 39, gain=0.03, loss=0.01, zone_params=replace(ZONE, persist_s=0.0)
    )
    assert heat_steps(steps) == []


# -- VT's own state unknown, a zone's data gone -------------------------------------------------


def vt_gap(first: float, last: float) -> Callable[[float], object]:
    """VT's own state unknown from ``first`` to ``last`` (seconds), known otherwise."""
    return lambda now: None if first <= now <= last else True


def a_call_held_by_a_half() -> list[Zone]:
    """B asks fully for minutes 0–9 (a wide-open valve, then shut; no cycle known, so no lasting
    demand); A, 0.4 K short at a low valve opening, asks half from minute 5 and holds the call
    from minute 10."""
    return [
        Zone(20.6, 21.0, 0.17),
        Zone(21.0, 21.0, lambda now: 1.0 if now < 600.0 else 0.0, cycle_s=None),
    ]


def test_vt_unknown_for_a_minute_during_a_held_call_is_a_defer_then_the_call_again() -> None:
    """The minute after the gap the plugin judges again — the call is still held — but answers
    "VT decides" (``RESUMING``) for ``persist_s`` (5 min), then the call, held where it was."""
    steps = run(a_call_held_by_a_half(), 30, vt=vt_gap(900.0, 900.0))
    outcomes = [step.decision.outcome for step in steps]
    assert outcomes[:10] == [Outcome.HEAT] * 10
    assert steps[10].decision.reason is HouseReason.HELD  # B has stopped; A's half holds it
    assert [outcomes[m] for m in (14, 15, 16)] == [Outcome.HEAT, Outcome.DEFER, Outcome.DEFER]
    assert steps[15].decision.reason is HouseReason.VT_UNKNOWN
    assert [steps[m].decision.reason for m in range(16, 21)] == [HouseReason.RESUMING] * 5
    assert all(steps[m].decision.state.heating for m in range(16, 21))  # the judged call is kept
    assert outcomes[21:] == [Outcome.HEAT] * 9
    assert steps[21].decision.reason is HouseReason.HELD  # not idle


def test_vt_unknown_for_five_minutes_hands_the_held_call_to_vt_and_starts_afresh() -> None:
    """Unknown from minute 15 to 20: from 300 s the plugin's call is gone, and a half does not
    start one; the defer is long, so the start-up gate is armed again — zone B has no cycle, so
    it settles only after the cap (an hour): VT decides (``STARTING``) to the end of the test."""
    steps = run(a_call_held_by_a_half(), 25, vt=vt_gap(900.0, 1200.0))
    outcomes = [step.decision.outcome for step in steps]
    assert outcomes[15:21] == [Outcome.DEFER] * 6
    assert [step.decision.reason for step in steps[15:21]] == [HouseReason.VT_UNKNOWN] * 6
    assert outcomes[21:] == [Outcome.DEFER] * 4
    assert [step.decision.reason for step in steps[21:]] == [HouseReason.STARTING] * 4
    assert all(step.decision.state.heating is False for step in steps[21:])


def test_the_only_zones_data_gone_for_a_minute_is_a_defer_then_the_call_again() -> None:
    lone = Zone(20.0, 21.0, 1.0, fresh=lambda now: now != 300.0)
    steps = run([lone], 15)
    outcomes = [step.decision.outcome for step in steps]
    assert outcomes == [Outcome.HEAT] * 5 + [Outcome.DEFER] * 6 + [Outcome.HEAT] * 4
    assert steps[5].decision.reason is HouseReason.NO_ZONE_DATA
    assert [steps[m].decision.reason for m in range(6, 11)] == [HouseReason.RESUMING] * 5
    assert steps[11].decision.reason is HouseReason.REQUESTS


# -- contradictory and unknown zones -------------------------------------------------------------


@pytest.mark.parametrize("flag", ["heating_allowed", "window_open"])
def test_every_zone_with_an_unknown_mode_or_window_hands_the_decision_to_vt(flag: str) -> None:
    """B-20: unknown is not "off": with every zone unavailable the plugin says "VT decides"."""
    unknown = {"allowed": None} if flag == "heating_allowed" else {"window_open": None}
    zones = [Zone(21.2, 21.0, demand, **unknown) for demand in (0.12, 0.16, 0.21)]
    steps = run(zones, 10)
    assert {step.decision.outcome for step in steps} == {Outcome.DEFER}
    assert {step.decision.reason for step in steps} == {HouseReason.NO_ZONE_DATA}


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


def test_a_zone_whose_emitter_state_is_unknown_hands_the_call_to_vt() -> None:
    """Negative: VT cannot say whether the valve is open — the plugin does not call "no heat"."""
    for unknown in (None, "on", 1):
        steps = run([Zone(20.0, 21.0, 1.0, opening=lambda now, u=unknown: u)], 5)
        assert {step.decision.outcome for step in steps} == {Outcome.DEFER}
        assert {step.decision.reason for step in steps} == {HouseReason.OPENING_UNKNOWN}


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
# Zones held ajar at low valve openings beside one cold zone: A 0.4 K short at a demand of 0.17
# (20.6 against 21.0: 0.3999… K, clear of the 0.3 K and 0.5 K limits), B and C 0.2 K above their
# setpoint at 0.12 and 0.26, D and E at their setpoint with their valves shut. Every zone 1000 W.
# The numbers are the test's own; the issue is cited for the pattern only.

POWER_400 = replace(HOUSE, power_on_w=400.0, power_off_w=250.0)


def pattern(a_temperature: float = 20.6, b_temperature: float = 21.2) -> list[Zone]:
    return [
        Zone(a_temperature, 21.0, 0.17, power_w=1000.0),
        Zone(b_temperature, 21.0, 0.12, power_w=1000.0),
        Zone(21.2, 21.0, 0.26, power_w=1000.0),
        Zone(21.0, 21.0, 0.0, power_w=1000.0, opening=lambda now: False),
        Zone(21.0, 21.0, 0.0, power_w=1000.0, opening=lambda now: False),
    ]


def test_reference_vt_2345_with_the_defaults_the_cold_zone_asks_half_and_nothing_calls() -> None:
    steps = run(pattern(), 120)
    assert {step.decision.outcome for step in steps} == {Outcome.IDLE}
    assert {step.decision.reason for step in steps} == {HouseReason.NO_REQUESTS}
    for minute, step in enumerate(steps):
        a, others = step.decision.zones[0], step.decision.zones[1:]
        if minute < 5:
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
    where VT would call; the plugin counts the cold zone only (170 W) and does not call."""
    zones = pattern()
    vt_sum = sum(
        zone.power_w * zone.demand  # type: ignore[operator]
        for zone in zones
        if zone.opening(0.0) is True
    )
    assert vt_sum == pytest.approx(550.0)
    assert vt_sum > POWER_400.power_on_w  # type: ignore[operator]
    steps = run(zones, 120, house_params=POWER_400)
    assert {step.decision.outcome for step in steps} == {Outcome.IDLE}
    assert {step.decision.reason for step in steps} == {HouseReason.NO_REQUESTS}
    for step in steps:
        shares = step.decision.zones
        assert shares[0].power_w == pytest.approx(170.0)
        assert shares[1].power_w == 0.0
        assert shares[2].power_w == 0.0
        assert step.decision.power_w == pytest.approx(170.0)
        assert step.decision.power_on is False


def test_reference_vt_2345_a_zone_over_half_a_kelvin_short_is_served_after_its_wait() -> None:
    """A 0.6 K short (20.4, clear of 0.5): half from minute 5, the bounded wait asks fully at
    minute 20, the first call."""
    steps = run(pattern(a_temperature=20.4), 120)
    assert heat_steps(steps) == list(range(20, 120))
    assert all(step.decision.outcome is Outcome.IDLE for step in steps[:20])
    first = steps[20]
    assert first.decision.reason is HouseReason.REQUESTS
    assert (first.results[0].request, first.results[0].reason) == (1.0, Reason.WAITED)
    assert (first.decision.zones[0].role, first.decision.zones[0].reason) == (
        Role.COUNTED,
        Reason.WAITED,
    )


def test_reference_vt_2345_two_zones_asking_half_each_call_from_minute_five() -> None:
    """A and B both 0.4 K short (20.6; B at 0.12): two halves, exactly 1.0 — a call."""
    steps = run(pattern(a_temperature=20.6, b_temperature=20.6), 120)
    assert heat_steps(steps) == list(range(5, 120))
    for step in steps[5:]:
        assert step.decision.reason is HouseReason.REQUESTS
        assert step.decision.weighted == 1.0
        assert [share.role for share in step.decision.zones[:2]] == [Role.COUNTED] * 2
        assert [share.reason for share in step.decision.zones[:2]] == [Reason.PARTIAL_SHORTFALL] * 2
        assert [share.role for share in step.decision.zones[2:]] == [Role.QUIET] * 3


def test_reference_vt_2345_the_call_ends_at_the_first_minute_no_open_zone_asks() -> None:
    """The same cold zone (20.4) with the boiler warming it by 0.03 K a minute and it losing 0.01 K
    without: one call from minute 20, ended by the zone's own release."""
    steps = run(pattern(a_temperature=20.4), 90, gain=0.03, loss=0.01)
    heating = heat_steps(steps)
    assert heating[0] == 20
    assert heating == list(range(20, heating[-1] + 1))  # one stretch
    assert steps[-1].decision.outcome is Outcome.IDLE
    assert not steps[heating[-1] + 1].open_asking  # it ended at the first step nobody asked
    assert_the_call_rests_on_open_requests(steps)


# -- item C, reference case: a small floor zone on a relay beside radiator zones -----------------
#
# Weight 2, demand 0.45 (a lasting demand), a 40-min cycle, the relay on for the first 18 minutes of
# each; 250 W; three of the warm zones beside it.


def floor_house(floor: Zone, *more: Zone) -> list[Zone]:
    return [*warm_zones()[:3], floor, *more]


def floor_on_minutes(first: int, last: int) -> list[int]:
    """The minutes in [first, last) in which the floor zone's relay is on."""
    return [m for m in range(first, last) if relay_on(m)]


def test_reference_floor_zone_of_weight_two_calls_in_its_on_minutes_after_its_first_window() -> (
    None
):
    steps = run(floor_house(small_zone(power_w=250.0)), 160)
    assert heat_steps(steps) == floor_on_minutes(40, 160)
    for minute, step in enumerate(steps):
        floor = step.decision.zones[3]
        if minute < 40:
            assert step.decision.reason is HouseReason.NO_REQUESTS
            assert floor.role is Role.QUIET
        elif relay_on(minute):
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
            assert (floor.role, floor.reason) == (Role.CLOSED, Reason.LASTING_DEMAND)
            assert floor.asked == 1.0
            assert floor.weighted == 0.0


def test_reference_floor_zone_of_weight_one_alone_never_calls() -> None:
    steps = run(floor_house(small_zone(weight=1.0, power_w=250.0)), 160)
    assert heat_steps(steps) == []
    assert {step.decision.reason for step in steps} == {HouseReason.NO_REQUESTS}
    for minute in (40, 50, 57):  # a half in its ON minutes
        floor = steps[minute].decision.zones[3]
        assert (floor.role, floor.weighted) == (Role.COUNTED, 0.5)
    assert steps[60].decision.zones[3].role is Role.CLOSED


def test_reference_floor_zone_of_weight_one_beside_a_radiator_calls_and_is_then_held() -> None:
    """The radiator 0.35 K short (20.65, clear of 0.3 K) and open asks half from minute 5; the
    floor's half joins it at minute 40, in an ON minute, and the call is held through the floor's
    OFF phase while the radiator asks."""
    radiator = Zone(20.65, 21.0, 0.17)
    steps = run(floor_house(small_zone(weight=1.0), radiator), 160)
    assert heat_steps(steps) == list(range(40, 160))
    assert all(step.decision.outcome is Outcome.IDLE for step in steps[:40])
    for minute in range(40, 160):
        reason = steps[minute].decision.reason
        assert reason is (HouseReason.REQUESTS if relay_on(minute) else HouseReason.HELD)
    held = steps[60].decision
    assert [share.role for share in held.zones[3:]] == [Role.CLOSED, Role.COUNTED]


def test_reference_floor_zone_counts_its_power_in_its_on_minutes_and_never_calls_by_power() -> None:
    """0.15 K short, 250 W at a demand of 0.45: 112.5 W while the relay is on, nothing while it is
    off; the call by power never comes (the sum stays far under the 1000 W threshold)."""
    power = replace(HOUSE, power_on_w=1000.0, power_off_w=600.0)
    steps = run(
        floor_house(small_zone(weight=1.0, temperature=20.85, power_w=250.0)),
        160,
        house_params=power,
    )
    for minute, step in enumerate(steps):
        floor = step.decision.zones[3]
        assert floor.power_w == pytest.approx(112.5 if relay_on(minute) else 0.0)
        assert step.decision.power_on is False
        assert step.decision.reason is not HouseReason.POWER
    assert heat_steps(steps) == []


def test_reference_floor_zone_only_0_05_k_short_adds_no_power_at_all() -> None:
    power = replace(HOUSE, power_on_w=1000.0, power_off_w=600.0)
    steps = run(floor_house(small_zone(weight=1.0, power_w=250.0)), 160, house_params=power)
    assert all(step.decision.zones[3].power_w == 0.0 for step in steps)
    assert all(step.decision.power_w == 0.0 for step in steps)
    assert heat_steps(steps) == []


def test_reference_floor_zone_whose_demand_falls_is_released_at_the_end_of_its_window() -> None:
    """Demand 0.05 from minute 80: the half request goes on through the window 80–120 (the floor
    calls in its ON minutes 80–97) and is released at its end, minute 120, the mean being under
    the limit."""
    floor = small_zone(demand=lambda now: 0.45 if now < 4800.0 else 0.05, power_w=250.0)
    steps = run(floor_house(floor), 160)
    assert heat_steps(steps) == floor_on_minutes(40, 120)
    assert steps[119].results[3].request == 0.5
    assert steps[120].results[3].request == 0.0
    assert all(step.decision.reason is HouseReason.NO_REQUESTS for step in steps[120:])


# -- item C: the gate on the toy ---------------------------------------------------------------


def starting_minutes(steps: list[Step]) -> list[int]:
    return [m for m, step in enumerate(steps) if step.decision.reason is HouseReason.STARTING]


def asker(**changes: object) -> Zone:
    """A lone zone that asks fully on its demand: a call once the gate lets the plugin judge."""
    return Zone(20.0, 21.0, 1.0, **changes)  # type: ignore[arg-type]


def test_the_gate_of_five_zones_with_ten_minute_cycles_opens_at_minute_ten() -> None:
    steps = run([*warm_zones(), asker()], 30, house=HouseState())
    assert starting_minutes(steps) == list(range(10))
    assert {step.decision.outcome for step in steps[:10]} == {Outcome.DEFER}
    assert steps[10].decision.reason is HouseReason.REQUESTS
    assert heat_steps(steps) == list(range(10, 30))
    assert [share.settled for share in steps[9].decision.zones] == [False] * 5
    assert [share.settled for share in steps[10].decision.zones] == [True] * 5


def test_one_zone_stale_for_a_minute_at_minute_four_delays_the_gate_to_minute_fifteen() -> None:
    zone = asker(fresh=lambda now: now != 240.0)
    steps = run([*warm_zones(), zone], 30, house=HouseState())
    assert starting_minutes(steps) == list(range(15))
    assert steps[15].decision.reason is HouseReason.REQUESTS
    assert steps[4].decision.zones[4].role is Role.UNREADABLE


def test_one_zone_with_a_forty_minute_cycle_holds_the_gate_until_minute_forty() -> None:
    steps = run([*warm_zones(), asker(cycle_s=2400.0)], 60, house=HouseState())
    assert starting_minutes(steps) == list(range(40))
    assert steps[40].decision.reason is HouseReason.REQUESTS


def test_one_zone_that_is_never_fresh_keeps_the_gate_closed_all_along() -> None:
    steps = run([*warm_zones(), asker(fresh=lambda now: False)], 120, house=HouseState())
    assert starting_minutes(steps) == list(range(120))
    assert {step.decision.outcome for step in steps} == {Outcome.DEFER}
    last = steps[-1].decision.zones
    assert last[4].settled is False
    assert last[4].role is Role.UNREADABLE
    assert [share.settled for share in last[:4]] == [True] * 4


def test_one_zone_whose_opening_is_never_known_keeps_the_gate_closed_not_a_defer_on_it() -> None:
    """The gate comes first: "starting", never "opening unknown"."""
    steps = run([*warm_zones(), asker(opening=lambda now: None)], 120, house=HouseState())
    assert starting_minutes(steps) == list(range(120))
    last = steps[-1].decision.zones[4]
    assert (last.settled, last.role) == (False, Role.OPENING_UNKNOWN)


def test_a_zone_that_is_off_with_no_fresh_data_keeps_the_gate_closed() -> None:
    off = Zone(21.0, 21.0, 0.0, allowed=False, fresh=lambda now: False)
    steps = run([*warm_zones(), off], 120, house=HouseState())
    assert starting_minutes(steps) == list(range(120))
    assert steps[-1].decision.zones[4].settled is False


def test_a_zone_that_is_off_with_fresh_data_does_not() -> None:
    off = Zone(21.0, 21.0, 0.0, allowed=False)
    steps = run([*warm_zones(), asker(), off], 30, house=HouseState())
    assert starting_minutes(steps) == list(range(10))
    assert steps[10].decision.reason is HouseReason.REQUESTS
    assert steps[10].decision.zones[5].settled is True


def test_once_the_gate_is_open_a_later_stale_zone_closes_it_no_more() -> None:
    zone = asker(fresh=lambda now: not 1200.0 <= now < 1260.0)
    steps = run([*warm_zones(), zone], 40, house=HouseState())
    assert starting_minutes(steps) == list(range(10))
    assert steps[20].decision.zones[4].role is Role.UNREADABLE
    assert steps[20].decision.reason is not HouseReason.STARTING
    assert Outcome.HEAT in {step.decision.outcome for step in steps[10:]}


# -- item C: flapping, fast (A's §13) ------------------------------------------------------------


def changes_of(outcomes: list[Outcome]) -> int:
    """How many times the answer changes from one step to the next."""
    return sum(1 for before, after in itertools.pairwise(outcomes) if before is not after)


def vt_flaps(minutes: list[int]) -> Callable[[float], object]:
    """VT's own state unknown for one step at each of the given minutes."""
    return lambda now: None if now in {60.0 * m for m in minutes} else True


def test_fast_flapping_of_vts_state_gives_one_steady_answer_and_keeps_the_call() -> None:
    """VT's state unknown at minutes 15, 17, …, 25: "VT decides" from 15 to 30 (unknown at the odd
    minutes, resuming at the even ones and from 26), then the call, held — two changes of outcome
    in 40 minutes, instead of a heat and a defer at every other step."""
    steps = run(a_call_held_by_a_half(), 40, vt=vt_flaps([15, 17, 19, 21, 23, 25]))
    outcomes = [step.decision.outcome for step in steps]
    assert outcomes[:15] == [Outcome.HEAT] * 15
    assert outcomes[15:31] == [Outcome.DEFER] * 16
    assert outcomes[31:] == [Outcome.HEAT] * 9
    assert changes_of(outcomes) == 2
    reasons = [step.decision.reason for step in steps[15:31]]
    odd = [HouseReason.VT_UNKNOWN if m % 2 else HouseReason.RESUMING for m in range(15, 26)]
    assert reasons == [*odd, *[HouseReason.RESUMING] * 5]
    assert all(step.decision.reason is HouseReason.HELD for step in steps[31:])
    assert all(step.decision.state.heating for step in steps[15:])  # the call kept all along


def test_fast_flapping_of_a_lone_zones_data_gives_one_steady_answer() -> None:
    lone = Zone(20.0, 21.0, 1.0, fresh=lambda now: now not in {60.0 * m for m in range(5, 16, 2)})
    steps = run([lone], 30)
    outcomes = [step.decision.outcome for step in steps]
    assert outcomes == [Outcome.HEAT] * 5 + [Outcome.DEFER] * 16 + [Outcome.HEAT] * 9
    reasons = [step.decision.reason for step in steps[5:21]]
    assert (
        reasons
        == [HouseReason.NO_ZONE_DATA if m % 2 else HouseReason.RESUMING for m in range(5, 16)]
        + [HouseReason.RESUMING] * 5
    )
    assert steps[21].decision.reason is HouseReason.REQUESTS


def test_fast_flapping_of_a_zones_opening_gives_one_steady_answer() -> None:
    """At setpoint and asking on its demand: with its emitter's state unknown at minutes 5, 7, …,
    15 the house defers (``OPENING_UNKNOWN``) and resumes after the last gap."""
    gaps = {60.0 * m for m in range(5, 16, 2)}
    lone = Zone(21.0, 21.0, 1.0, opening=lambda now: None if now in gaps else True)
    steps = run([lone], 30)
    outcomes = [step.decision.outcome for step in steps]
    assert outcomes == [Outcome.HEAT] * 5 + [Outcome.DEFER] * 16 + [Outcome.HEAT] * 9
    reasons = [step.decision.reason for step in steps[5:21]]
    assert (
        reasons
        == [HouseReason.OPENING_UNKNOWN if m % 2 else HouseReason.RESUMING for m in range(5, 16)]
        + [HouseReason.RESUMING] * 5
    )
    assert steps[21].decision.reason is HouseReason.REQUESTS


# -- item C: flapping, slow — not damped (§5, §13) ------------------------------------------------


def test_a_flap_slower_than_the_persistence_still_alternates_once_each_way_per_persistence() -> (
    None
):
    """VT's state unknown at minutes 14, 21, 28, 35, 42: at each, ``VT_UNKNOWN``, then ``RESUMING``
    five times, then one heat (``HELD``), then the next — the delay does not damp a flap whose
    known spells last as long as itself."""
    steps = run(a_call_held_by_a_half(), 50, vt=vt_flaps([14, 21, 28, 35, 42]))
    pattern = [
        (HouseReason.VT_UNKNOWN, Outcome.DEFER),
        *[(HouseReason.RESUMING, Outcome.DEFER)] * 5,
        (HouseReason.HELD, Outcome.HEAT),
    ]
    assert [(s.decision.reason, s.decision.outcome) for s in steps[14:49]] == pattern * 5
    assert steps[49].decision.reason is HouseReason.HELD
    assert all(step.decision.outcome is Outcome.HEAT for step in steps[:14])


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
    assert steps[16].decision.reason is HouseReason.NO_REQUESTS
