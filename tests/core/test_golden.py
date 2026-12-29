"""A home whose zones all call one way decides as it did before the two ways had sums of their own.

Long seeded walks of small homes: relays in their pauses, valves shutting, zones going silent or
out of use, the boiler by VT's word and a home that waits. Every answer goes into a digest; the
expected digests were taken from the plugin as it stood with one common sum (commit b8e8a7c).
By temperature ``lasts_s`` is 0 or 5 min; by power it is 0 and no watts are written in.

Not recorded, being named or measured anew: the sum's field (the sum of the parts is recorded),
a zone's own limit by power, and the reason "not_alone", which stands where "below_limit" did.
"""

from __future__ import annotations

import hashlib
import math
import random
from typing import Any

import pytest

from custom_components.vtherm_zone_boiler_demand.core.house import (
    HouseInput,
    HouseState,
    Outcome,
    ZoneCall,
    decide,
)
from custom_components.vtherm_zone_boiler_demand.core.params import (
    HouseParams,
    Keep,
    Way,
    ZoneSettings,
)
from custom_components.vtherm_zone_boiler_demand.core.zone import Block, ZoneResult, ZoneState

STEP_S = 30.0
STEPS = 120
HOMES = 150
VALVES: tuple[dict[str, bool], ...] = (
    {"open": True, "open_now": True, "counts": True, "opening_known": True},
    {"opening": True, "open_now": True, "counts": True, "opening_known": True},
    {"open": True, "counts": True, "resting": True, "opening_known": True},
    {"open": True, "counts": True},
    {"resting": True, "opening_known": True},
    {"opening_known": True},
    {"held_open": True, "opening_known": True},
    {},
)


def _zone_result(
    valve: dict[str, bool], since: float | None, value: float, way: Way, odd: str
) -> ZoneResult:
    values: dict[str, Any] = dict.fromkeys(
        ("open", "open_now", "opening", "held_open", "counts", "resting", "gone"), False
    )
    values.update(opening_known=False, blocked=None, unsure=False, state=ZoneState())
    values.update(valve)
    values["open_since"] = since if values["counts"] else None
    values["shortage_k"] = value if way is Way.TEMPERATURE else -3.0
    values["demand"] = value if way is Way.PERCENT else 0.01
    if odd == "silent":
        values.update(unsure=True, shortage_k=None)
    elif odd == "off":
        values.update(blocked=Block.ZONE_OFF)
    elif odd == "stale":
        values.update(blocked=Block.STALE, unsure=True)
    elif odd == "gone" and not values["counts"]:
        values.update(gone=True)
    elif odd == "unread":
        values.update(shortage_k=None, demand=None, blocked=Block.NO_DATA)
    return ZoneResult(**values)


def walk(way: Way, seed: int) -> tuple[str, dict[str, int]]:
    """The digest of every answer of ``HOMES`` homes over an hour each, and what they met."""
    rng = random.Random(seed)
    digest = hashlib.sha256()
    met = {"heat": 0, "idle": 0, "call": 0, "joined": 0, "held cold": 0, "too short": 0}
    temperature = way is Way.TEMPERATURE
    values = (
        (-0.5, -0.1, -0.05, 0.03, 0.05, 0.06, 0.09, 0.1, 0.11, 0.2, 0.3, 1.0)
        if temperature
        else (0.0, 0.04, 0.05, 0.06, 0.07, 0.1, 0.15, 0.2, 0.35, 0.5, 1.0)
    )
    for _ in range(HOMES):
        params = HouseParams(
            limit_k=rng.choice((0.0, 0.1, 0.2)),
            lasts_s=rng.choice((0.0, 300.0)) if temperature else 0.0,
        )
        threshold_w = rng.choice((150.0, 350.0, 1500.0, 0.0, None))
        names = ["hall", "bath", "den", "attic"][: rng.randint(1, 4)]
        zones = {
            name: {
                "settings": ZoneSettings(
                    way=way,
                    may_call=rng.random() < 0.7,
                    own=rng.choice((None, None, 0.1, 0.4)) if temperature else None,
                    keep=rng.choice(list(Keep)),
                ),
                "weight": rng.choice((0.5, 1.0, 2.0)),
                "power": rng.choice((300.0, 1000.0, 2000.0, None)),
                "value": rng.choice(values),
                "valve": rng.choice(VALVES[:3]),
                "since": 0.0,
                "odd": "",
            }
            for name in names
        }
        state = HouseState()
        heating = False
        for index in range(STEPS):
            now = index * STEP_S
            for zone in zones.values():
                if rng.random() < 0.12:
                    zone["value"] = rng.choice(values)
                if rng.random() < 0.12:
                    zone["valve"] = rng.choice((*VALVES[:3], *VALVES))
                    zone["since"] = now
                if rng.random() < 0.06:
                    zone["odd"] = rng.choice(
                        ("", "", "", "silent", "off", "stale", "gone", "unread")
                    )
            calls = {
                name: ZoneCall(
                    _zone_result(zone["valve"], zone["since"], zone["value"], way, zone["odd"]),
                    zone["settings"],
                    zone["weight"],
                    power_w=zone["power"],
                )
                for name, zone in zones.items()
            }
            boiler_on = rng.choice((heating, heating, heating, True, False, None))
            off_taken = rng.random() < 0.8
            given = HouseInput(calls, boiler_on, off_taken, threshold_w)
            answer = decide(state, given, params, now)
            state = answer.state
            heating = answer.outcome is Outcome.HEAT
            reason = answer.reason.value
            reason = "below_limit" if reason == "not_alone" else reason
            shares = [
                (
                    name,
                    share.role.value,
                    None if share.value is None else round(share.value, 9),
                    round(share.part, 9),
                    round(share.own_limit, 9)
                    if temperature and share.own_limit is not None
                    else None,
                    share.member,
                    share.holds,
                )
                for name, share in answer.zones.items()
            ]
            row = (
                answer.outcome.value,
                reason,
                state.on,
                state.ran,
                state.heating,
                state.heat_since,
                sorted(state.members.items()),
                round(math.fsum(share.part for share in answer.zones.values()), 9),
                shares,
            )
            digest.update(repr(row).encode())
            met["heat"] += heating
            met["idle"] += not heating
            met["call"] += state.on
            met["joined"] += any(share.member == "joined" for share in answer.zones.values())
            met["held cold"] += any(
                share.holds and not zones[name]["settings"].may_call
                for name, share in answer.zones.items()
            )
            met["too short"] += reason == "too_short"
    return digest.hexdigest(), met


GOLDEN: dict[tuple[Way, int], str] = {
    (Way.TEMPERATURE, 1): "1a78154d543dfcfa72f495f26884d631c05e66bb02fea462d2eb99c1ce5cfdae",
    (Way.TEMPERATURE, 2): "8efcc358e0d55005e919afdb1254028f764307dc6c84121e1b35fd5ac287228e",
    (Way.TEMPERATURE, 3): "fae03af7c46137651c7f7b62c67f1b96f83731ec4f09f61567e9c971e5fbf0f3",
    (Way.PERCENT, 1): "f967872fd3b948b6edfe508b2afd2cf3fb1ff885c8151df4d1eef934da137b67",
    (Way.PERCENT, 2): "2a34c31459f41d0b1dbccfda3075786d8cd4aa5aa3a86319c6e7a616b737beba",
    (Way.PERCENT, 3): "0d79ea0b1d974761f6e073d89d1ea3a11c52235d1f37a38fb41eacd50f637bab",
}


@pytest.mark.parametrize(("way", "seed"), list(GOLDEN), ids=lambda value: str(value))
def test_a_home_of_one_way_answers_as_before(way: Way, seed: int) -> None:
    found, met = walk(way, seed)
    assert met["heat"] > 500, met
    assert met["idle"] > 500, met
    assert met["joined"] > 100, met
    assert met["held cold"] > 100, met
    assert met["too short"] > 100 or way is Way.PERCENT, met
    assert found == GOLDEN[way, seed]
