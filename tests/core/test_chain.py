"""The zones and the house together, minute by minute: VT #2345 (warm zones held just above their
valves' cold point, one cold zone at a low valve opening), a small zone on a relay that is open for
part of each of its cycles, a gap in a zone's data, VT's own state unknown for a minute.

Written from plan-0.1 item B (§8.4), not from the code. A toy zone model only: the simulator (P3)
judges the values, and item C restates the two reference cases on the plugin's own criteria. This
checks that the parts fit, at the plan's default values.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field, replace

import pytest

from custom_components.vtherm_fine_grained_demand.core.house import (
    Decision,
    HouseInput,
    HouseReason,
    HouseState,
    Outcome,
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
) -> list[Step]:
    """Each step: every zone's request, the house's answer; the boiler warms the cold zones by
    ``gain`` K a step, they lose ``loss`` K a step without it."""
    house = HouseState()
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
    """Zones held just above their setpoint by a valve open 13–23 %."""
    return [Zone(21.1, 21.0, demand) for demand in (0.13, 0.18, 0.23, 0.23)]


def heat_steps(steps: list[Step]) -> list[int]:
    return [index for index, step in enumerate(steps) if step.heating]


def assert_the_call_rests_on_open_requests(steps: list[Step]) -> None:
    """Every step: a call needs an open zone that asks; no zone asking even partly, no call."""
    for index, step in enumerate(steps):
        if step.heating:
            assert step.open_asking, f"step {index}: a call with no open zone asking"
        if not step.asking:
            assert not step.heating, f"step {index}: a call with no zone asking"


# -- VT #2345 -------------------------------------------------------------------------------


def test_warm_zones_held_ajar_never_start_the_boiler() -> None:
    steps = run(warm_zones(), 120)
    assert {step.decision.outcome for step in steps} == {Outcome.IDLE}
    assert all(not step.asking for step in steps)
    assert all(step.decision.reason is HouseReason.NO_REQUESTS for step in steps)


def test_the_cold_zone_at_19_percent_is_served_after_its_bounded_wait() -> None:
    """0.8 K short at a valve of 19 %: a half request from minute 5 does not call alone; the first
    call comes at minute 20, when the bounded wait asks fully."""
    zones = [*warm_zones(), Zone(20.2, 21.0, 0.19)]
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
    steps = run([*warm_zones(), Zone(20.2, 21.0, 0.19)], 180, gain=0.03, loss=0.01)
    heating = heat_steps(steps)
    assert heating == list(range(heating[0], heating[-1] + 1))  # no gap, no restart
    assert steps[-1].decision.outcome is Outcome.IDLE
    assert not steps[heating[-1] + 1].open_asking  # it ended at the first step nobody asked


@pytest.mark.parametrize(
    ("temperature", "demand", "gain", "loss"),
    [
        (20.2, 0.19, 0.03, 0.01),  # served after its bounded wait, then warmer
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


def small_zone() -> Zone:
    """Weight 2 ("may start the boiler alone"), demand 0.52, a 45-min cycle, 0.05 K short, the
    relay on for the first 52 % of each cycle (23.4 min)."""
    return Zone(
        20.95,
        21.0,
        0.52,
        weight=2.0,
        cycle_s=2700.0,
        opening=lambda now: (now % 2700.0) < 1404.0,
    )


def relay_on(minute: int) -> bool:
    """The small zone's relay at the start of a minute: on for 23.4 of each 45 minutes."""
    return minute % 45 <= 23


def test_a_small_switch_zone_calls_in_its_relays_on_phase_after_its_first_window() -> None:
    steps = run([*warm_zones(), small_zone()], 180)
    assert heat_steps(steps) == [m for m in range(180) if m >= 45 and relay_on(m)]
    assert not any(step.heating for step in steps[:45])  # no call before the first window is over
    assert all(step.decision.reason is HouseReason.NO_REQUESTS for step in steps[:45])
    for minute, step in enumerate(steps):
        if minute >= 45 and not relay_on(minute):
            assert step.decision.reason is HouseReason.NO_OPENING
            assert step.results[-1].request == 0.5  # it asks; it is not open
        if step.heating:
            assert step.decision.reason is HouseReason.REQUESTS
    assert Outcome.DEFER not in {step.decision.outcome for step in steps}


def test_with_a_delay_the_small_switch_zone_counts_after_the_delay() -> None:
    steps = run([*warm_zones(), small_zone()], 180, zone_params=SLOW)
    expected = [m for m in range(180) if m >= 45 and relay_on(m) and m % 45 >= 3]
    assert heat_steps(steps) == expected
    for minute in (45, 46, 47):  # the relay is on, the delay not over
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
    cold = Zone(20.2, 21.0, 0.19, fresh=lambda now: now not in gaps)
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
    cold = Zone(20.2, 21.0, 0.19, fresh=lambda now: now not in gaps)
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
    demand); A, 0.4 K short at a valve of 19 %, asks half from minute 5 and holds the call from
    minute 10."""
    return [
        Zone(20.6, 21.0, 0.19),
        Zone(21.0, 21.0, lambda now: 1.0 if now < 600.0 else 0.0, cycle_s=None),
    ]


def test_vt_unknown_for_a_minute_during_a_held_call_is_a_defer_then_the_call_again() -> None:
    steps = run(a_call_held_by_a_half(), 20, vt=vt_gap(900.0, 900.0))
    outcomes = [step.decision.outcome for step in steps]
    assert outcomes[:10] == [Outcome.HEAT] * 10
    assert steps[10].decision.reason is HouseReason.HELD  # B has stopped; A's half holds it
    assert [outcomes[m] for m in (14, 15, 16)] == [Outcome.HEAT, Outcome.DEFER, Outcome.HEAT]
    assert steps[15].decision.reason is HouseReason.VT_UNKNOWN
    assert steps[16].decision.reason is HouseReason.HELD  # not idle
    assert outcomes[16:] == [Outcome.HEAT] * 4


def test_vt_unknown_for_five_minutes_hands_the_held_call_to_vt_and_starts_afresh() -> None:
    """Unknown from minute 15 to 20: from 300 s the plugin's call is gone, and a half does not
    start one."""
    steps = run(a_call_held_by_a_half(), 25, vt=vt_gap(900.0, 1200.0))
    outcomes = [step.decision.outcome for step in steps]
    assert outcomes[15:21] == [Outcome.DEFER] * 6
    assert steps[21].decision.outcome is Outcome.IDLE
    assert steps[21].decision.reason is HouseReason.NO_REQUESTS


def test_the_only_zones_data_gone_for_a_minute_is_a_defer_then_the_call_again() -> None:
    lone = Zone(20.0, 21.0, 1.0, fresh=lambda now: now != 300.0)
    steps = run([lone], 10)
    outcomes = [step.decision.outcome for step in steps]
    assert outcomes == [Outcome.HEAT] * 5 + [Outcome.DEFER] + [Outcome.HEAT] * 4
    assert steps[5].decision.reason is HouseReason.NO_ZONE_DATA
    assert steps[6].decision.reason is HouseReason.REQUESTS


# -- contradictory and unknown zones -------------------------------------------------------------


@pytest.mark.parametrize("flag", ["heating_allowed", "window_open"])
def test_every_zone_with_an_unknown_mode_or_window_hands_the_decision_to_vt(flag: str) -> None:
    """B-20: unknown is not "off": with every zone unavailable the plugin says "VT decides"."""
    unknown = {"allowed": None} if flag == "heating_allowed" else {"window_open": None}
    zones = [Zone(21.1, 21.0, demand, **unknown) for demand in (0.13, 0.18, 0.23)]
    steps = run(zones, 10)
    assert {step.decision.outcome for step in steps} == {Outcome.DEFER}
    assert {step.decision.reason for step in steps} == {HouseReason.NO_ZONE_DATA}


def test_a_window_sensor_reading_unknown_every_15_minutes_does_not_restart_the_wait() -> None:
    """The cold zone's window reads None for one minute at 15 and 30: its bounded wait still
    asks at minute 20 and the first call is at 20."""
    cold = Zone(
        20.2,
        21.0,
        0.19,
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
