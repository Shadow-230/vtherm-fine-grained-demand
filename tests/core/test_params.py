"""The parameters of a room and of the house: cautious defaults, and every value checked."""

from __future__ import annotations

import math
from dataclasses import replace
from typing import Any

import pytest

from custom_components.vtherm_fine_grained_demand.core.params import (
    HouseParams,
    RoomParams,
    house_errors,
    room_errors,
)


def test_the_defaults_are_valid() -> None:
    assert room_errors(RoomParams()) == []
    assert house_errors(HouseParams()) == []


def test_the_defaults_are_the_draft_values() -> None:
    """The values plan-0.1 starts from, to be settled in the simulator (P3)."""
    room = RoomParams()
    assert (room.weight, room.request_on, room.request_off) == (1.0, 0.95, 0.10)
    assert (room.wait_shortfall_k, room.wait_s) == (0.5, 1200.0)
    assert (room.level2_shortfall_k, room.level3_shortfall_k, room.level_s) == (1.0, 2.0, 300.0)
    house = HouseParams()
    assert (house.ignores, house.off_debounce_s, house.min_burn_s) == (0.0, 180.0, 120.0)
    assert house.power_on_w is None
    assert house.power_off_w is None
    assert (house.rogue_share, house.rogue_window_s) == (0.7, 3600.0)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("weight", -0.1),
        ("weight", 3.1),
        ("weight", math.nan),
        ("weight", math.inf),
        ("weight", "1"),
        ("weight", True),
        ("weight", None),
        ("request_on", 0.49),
        ("request_on", 1.01),
        ("request_off", -0.01),
        ("request_off", 0.51),
        ("wait_shortfall_k", 0.1),
        ("wait_shortfall_k", 2.1),
        ("wait_s", 299),
        ("wait_s", 3601),
        ("level2_shortfall_k", 0.0),
        ("level3_shortfall_k", 6.0),
        ("level_s", -1),
        ("level_release_k", -0.1),
    ],
)
def test_a_wrong_room_value_is_named(field: str, value: Any) -> None:
    """Negative: wrong type, range, NaN or infinity — the field is named, nothing raises."""
    assert room_errors(replace(RoomParams(), **{field: value})) == [field]


@pytest.mark.parametrize(
    ("changes", "errors"),
    [
        ({"request_on": 0.5, "request_off": 0.5}, ["request_off"]),
        ({"level2_shortfall_k": 2.0, "level3_shortfall_k": 2.0}, ["level3_shortfall_k"]),
        ({"level_release_k": 1.0}, ["level_release_k"]),
        ({"wait_shortfall_k": 1.5}, ["wait_shortfall_k"]),
    ],
)
def test_contradictory_room_values_are_named(changes: dict[str, Any], errors: list[str]) -> None:
    """Negative: off not below on; level 3 not above level 2; a release that swallows level 2;
    a bounded wait that starts above level 2."""
    assert room_errors(replace(RoomParams(), **changes)) == errors


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("ignores", -1),
        ("ignores", 5.5),
        ("ignores", math.nan),
        ("off_debounce_s", -1),
        ("off_debounce_s", 601),
        ("min_burn_s", 601),
        ("min_off_s", -5),
        ("min_off_s", 1801),
        ("rogue_share", 0.0),
        ("rogue_share", 1.01),
        ("rogue_window_s", 0),
        ("rogue_window_s", "3600"),
    ],
)
def test_a_wrong_house_value_is_named(field: str, value: Any) -> None:
    assert house_errors(replace(HouseParams(), **{field: value})) == [field]


@pytest.mark.parametrize(
    ("on", "off", "errors"),
    [
        (3000.0, 2000.0, []),
        (3000.0, None, ["power_off_w"]),
        (None, 2000.0, ["power_on_w"]),
        (3000.0, 3000.0, ["power_off_w"]),
        (-1.0, -2.0, ["power_on_w", "power_off_w"]),
        (math.nan, 100.0, ["power_on_w"]),
        (3000.0, math.inf, ["power_off_w"]),
    ],
)
def test_the_power_criterion_is_both_limits_or_none(
    on: float | None, off: float | None, errors: list[str]
) -> None:
    """Negative: one limit without the other, off not below on, negative, NaN, infinite."""
    params = replace(HouseParams(), power_on_w=on, power_off_w=off)
    assert house_errors(params) == errors
