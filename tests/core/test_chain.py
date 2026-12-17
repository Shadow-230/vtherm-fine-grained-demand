"""The zones and the house together, minute by minute, on the case of VT #2345: warm zones held
just above their valves' cold point, one cold zone at a low valve opening.

A toy zone model only: the simulator (P3) judges the values, and item C restates the two reference
cases on the plugin's own criteria. This checks the parts fit.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pytest

from custom_components.vtherm_fine_grained_demand.core.house import (
    HouseInput,
    HouseState,
    Outcome,
    call_of,
    decide,
)
from custom_components.vtherm_fine_grained_demand.core.params import HouseParams, ZoneParams
from custom_components.vtherm_fine_grained_demand.core.zone import ZoneInput, ZoneState, step_zone

ZONE, HOUSE = ZoneParams(), HouseParams()


@dataclass
class Zone:
    temperature: float
    target: float
    demand: float
    state: ZoneState = field(default_factory=ZoneState)

    def reading(self) -> ZoneInput:
        return ZoneInput(True, False, True, self.demand, self.temperature, self.target)


def run(zones: list[Zone], minutes: int, gain: float, loss: float) -> list[tuple[Outcome, bool]]:
    """Each minute: every zone's request, the house's answer; the boiler warms the cold zones by
    ``gain`` K a minute, they lose ``loss`` K a minute without it. Returns each minute's answer
    and whether any zone's level was above 0."""
    house = HouseState()
    answers = []
    for minute in range(minutes):
        now = minute * 60.0
        calls = []
        asked = False
        for zone in zones:
            result = step_zone(zone.state, zone.reading(), ZONE, now)
            zone.state = result.state
            asked = asked or result.level > 0
            calls.append(call_of(result, ZONE.weight))
        decision = decide(house, HouseInput(tuple(calls), True), HOUSE, now)
        house = decision.state
        answers.append((decision.outcome, asked))
        for zone in zones:
            if zone.temperature < zone.target:
                zone.temperature += gain if decision.outcome is Outcome.HEAT else -loss
    return answers


def warm_zones() -> list[Zone]:
    return [Zone(21.1, 21.0, demand) for demand in (0.13, 0.18, 0.23, 0.23)]


def test_warm_zones_held_ajar_never_start_the_boiler() -> None:
    answers = run(warm_zones(), 120, gain=0.0, loss=0.0)
    assert {outcome for outcome, _ in answers} == {Outcome.IDLE}


def test_the_cold_zone_at_19_percent_is_served_after_its_bounded_wait() -> None:
    cold = Zone(20.2, 21.0, 0.19)
    answers = run([*warm_zones(), cold], 180, gain=0.03, loss=0.01)
    outcomes = [outcome for outcome, _ in answers]
    assert outcomes.index(Outcome.HEAT) == 20  # 20 min short by at least 0.5 K


@pytest.mark.parametrize(
    ("temperature", "demand", "gain", "loss"),
    [
        (20.2, 0.19, 0.03, 0.01),  # served after its bounded wait, then warmer
        (18.0, 0.0, 0.05, 0.0),  # a big shortfall at a shut valve
        (20.2, 1.0, 0.0, 0.0),  # a wide-open valve that never warms the zone
    ],
)
def test_no_request_no_call_and_no_call_held_past_the_last_request(
    temperature: float, demand: float, gain: float, loss: float
) -> None:
    """Every minute of the 180, the answer is heat exactly when a zone asks (weight 1, no ignores,
    power criterion off): no hold after the last request, no rest before the next."""
    cold = Zone(temperature, 21.0, demand)
    answers = run([*warm_zones(), cold], 180, gain=gain, loss=loss)
    for minute, (outcome, asked) in enumerate(answers):
        assert (outcome is Outcome.HEAT) is asked, f"minute {minute}"


def test_the_calls_end_with_the_requests() -> None:
    """The cold zone warms up and stops asking: the boiler is idle again that very minute."""
    cold = Zone(20.2, 21.0, 0.19)
    answers = run([*warm_zones(), cold], 180, gain=0.03, loss=0.01)
    first = next(i for i, (outcome, _) in enumerate(answers) if outcome is Outcome.HEAT)
    ended = next(i for i, (_, asked) in enumerate(answers) if i > first and not asked)
    assert answers[ended][0] is Outcome.IDLE
