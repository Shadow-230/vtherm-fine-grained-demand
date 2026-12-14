"""The rooms and the house together, minute by minute, on the case of VT #2345: warm rooms held
just above their valves' cold point, one cold room at a low valve opening.

A toy room model only — the simulator (P3) judges the values; this checks the parts fit.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from custom_components.vtherm_fine_grained_demand.core.house import (
    HouseInput,
    HouseState,
    Outcome,
    call_of,
    decide,
)
from custom_components.vtherm_fine_grained_demand.core.params import HouseParams, RoomParams
from custom_components.vtherm_fine_grained_demand.core.room import RoomInput, RoomState, step_room

ROOM, HOUSE = RoomParams(), HouseParams()


@dataclass
class Room:
    temperature: float
    target: float
    demand: float
    state: RoomState = field(default_factory=RoomState)

    def reading(self) -> RoomInput:
        return RoomInput(True, False, True, self.demand, self.temperature, self.target)


def run(rooms: list[Room], minutes: int, gain: float, loss: float) -> list[Outcome]:
    """Each minute: every room's request, the house's answer; the boiler warms the cold rooms by
    ``gain`` K a minute, they lose ``loss`` K a minute without it."""
    house = HouseState()
    answers = []
    for minute in range(minutes):
        now = minute * 60.0
        calls = []
        for room in rooms:
            result = step_room(room.state, room.reading(), ROOM, now)
            room.state = result.state
            calls.append(call_of(result, ROOM.weight))
        decision = decide(house, HouseInput(tuple(calls), True), HOUSE, now)
        house = decision.state
        answers.append(decision.outcome)
        for room in rooms:
            if room.temperature < room.target:
                room.temperature += gain if decision.outcome is Outcome.HEAT else -loss
    return answers


def starts(answers: list[Outcome]) -> int:
    return sum(
        1
        for before, after in zip([Outcome.IDLE, *answers], answers, strict=False)
        if before is not Outcome.HEAT and after is Outcome.HEAT
    )


def test_warm_rooms_held_ajar_never_start_the_boiler() -> None:
    warm = [Room(21.1, 21.0, demand) for demand in (0.13, 0.18, 0.23, 0.23)]
    assert set(run(warm, 120, gain=0.0, loss=0.0)) == {Outcome.IDLE}


def test_the_cold_room_at_19_percent_is_served_after_its_bounded_wait() -> None:
    warm = [Room(21.1, 21.0, demand) for demand in (0.13, 0.18, 0.23, 0.23)]
    cold = Room(20.2, 21.0, 0.19)
    answers = run([*warm, cold], 180, gain=0.03, loss=0.01)
    first = answers.index(Outcome.HEAT)
    assert first == 20  # 20 min short by at least 0.5 K
    # #2345: VT re-lit every ~3.5 min. Here 4 starts in 3 hours, each burn 10 min or more (the
    # criteria of plan-0.1: at most 6 an hour, a median burn of 10 min or more).
    assert starts(answers) <= 4
    burns = [
        len(run_)
        for run_ in "".join("h" if a is Outcome.HEAT else "." for a in answers).split(".")
        if run_
    ]
    assert min(burns) >= 10
