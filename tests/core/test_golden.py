"""A home whose zones all call by temperature decides as it did before the two ways had sums of
their own, and before a call by power ended in watts.

Long seeded walks of small homes: relays in their pauses, valves shutting, zones going silent or
out of use, the boiler by VT's word and a home that waits; ``lasts_s`` is 0 or 5 min. Every answer
goes into a digest; the expected digests were taken from the plugin as it stood with one common sum
(commit b8e8a7c). VT's threshold and the zones' powers are given and change nothing.

Not recorded, being named or measured anew: the sum's field (the sum of the parts is recorded), the
reason "not_alone", which stands where "below_limit" did, and the role of a zone in the call whose
opening is not known, which went by its place in the call. By power the rule is another one
since: ``test_house.py`` walks such homes beside the rule worked out a second time.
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
    Role,
    ZoneCall,
    ZoneShare,
    decide,
)
from custom_components.vtherm_zone_boiler_demand.core.params import (
    HouseParams,
    Keep,
    Way,
    ZoneSettings,
)
from custom_components.vtherm_zone_boiler_demand.core.zone import Block, ZoneResult, ZoneState

PLACE_ROLE = {"caller": Role.CALLS, "joined": Role.ADDS}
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


def _zone_result(valve: dict[str, bool], since: float | None, value: float, odd: str) -> ZoneResult:
    values: dict[str, Any] = dict.fromkeys(
        ("open", "open_now", "opening", "held_open", "counts", "resting", "gone"), False
    )
    values.update(opening_known=False, blocked=None, unsure=False, state=ZoneState())
    values.update(valve)
    values["open_since"] = since if values["counts"] else None
    values["shortage_k"] = value
    values["demand"] = 0.01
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


def _role_before(share: ZoneShare, result: ZoneResult) -> Role:
    """The role as it was named then."""
    unknown = not result.opening_known and not result.counts
    if share.role is Role.OPENING_UNKNOWN and share.member is not None and unknown:
        return PLACE_ROLE[share.member]
    return share.role


def walk(seed: int) -> tuple[str, dict[str, int]]:
    """The digest of every answer of ``HOMES`` homes over an hour each, and what they met."""
    rng = random.Random(seed)
    digest = hashlib.sha256()
    met = {"heat": 0, "idle": 0, "call": 0, "joined": 0, "held cold": 0, "too short": 0}
    values = (-0.5, -0.1, -0.05, 0.03, 0.05, 0.06, 0.09, 0.1, 0.11, 0.2, 0.3, 1.0)
    for _ in range(HOMES):
        params = HouseParams(
            limit_k=rng.choice((0.0, 0.1, 0.2)),
            lasts_s=rng.choice((0.0, 300.0)),
        )
        threshold_w = rng.choice((150.0, 350.0, 1500.0, 0.0, None))
        names = ["hall", "bath", "den", "attic"][: rng.randint(1, 4)]
        zones = {
            name: {
                "settings": ZoneSettings(
                    way=Way.TEMPERATURE,
                    may_call=rng.random() < 0.7,
                    own=rng.choice((None, None, 0.1, 0.4)),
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
                    _zone_result(zone["valve"], zone["since"], zone["value"], zone["odd"]),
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
                    _role_before(share, calls[name].result).value,
                    None if share.value is None else round(share.value, 9),
                    round(share.part, 9),
                    None if share.own_limit is None else round(share.own_limit, 9),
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


GOLDEN = {
    1: "1a78154d543dfcfa72f495f26884d631c05e66bb02fea462d2eb99c1ce5cfdae",
    2: "8efcc358e0d55005e919afdb1254028f764307dc6c84121e1b35fd5ac287228e",
    3: "fae03af7c46137651c7f7b62c67f1b96f83731ec4f09f61567e9c971e5fbf0f3",
}


@pytest.mark.parametrize("seed", list(GOLDEN))
def test_a_home_by_temperature_answers_as_before(seed: int) -> None:
    found, met = walk(seed)
    assert met["heat"] > 500, met
    assert met["idle"] > 500, met
    assert min(met["joined"], met["held cold"], met["too short"]) > 100, met
    assert found == GOLDEN[seed]
