"""The parameters of a zone and of the house: cautious defaults, and every value checked.

Written from plan-0.1 items B and C (§6.1), not from the code. The defaults below are the values
the owner chose in D-35 (D7), after the simulator (P3); `ReadingParams` stays a draft until P6.
"""

from __future__ import annotations

import dataclasses
import math
from collections.abc import Callable
from dataclasses import replace
from typing import Any

import pytest

from custom_components.vtherm_fine_grained_demand.core.params import (
    POWER_RANGE_W,
    CheckParams,
    HouseParams,
    ReadingParams,
    ZoneParams,
    check_errors,
    field_range,
    house_errors,
    reading_errors,
    zone_errors,
)

ZONE_FIELDS = (
    "weight",
    "request_on",
    "request_off",
    "wait_on_k",
    "wait_off_k",
    "wait_s",
    "lasting",
    "lasting_on",
    "lasting_off",
    "partial_shortfall",
    "partial_on_k",
    "partial_off_k",
    "power_short_on_k",
    "power_short_off_k",
    "persist_s",
    "opening_s",
    "level2_shortfall_k",
    "level3_shortfall_k",
    "level_s",
    "level_release_k",
    "settle_max_s",
)
HOUSE_FIELDS = (
    "call_on",
    "call_off",
    "power_on_w",
    "power_off_w",
    "persist_s",
    "start_delay_s",
)
CHECK_FIELDS = (
    "rogue_share",
    "rogue_hold_s",
    "rogue_min_run_s",
    "rogue_reset_run_s",
    "rogue_on",
    "rogue_off",
    "never_s",
)

ZONE_DEFAULTS: dict[str, Any] = {
    "weight": 1.0,
    "request_on": 0.95,
    "request_off": 0.10,
    "wait_on_k": 0.3,
    "wait_off_k": 0.15,
    "wait_s": 600.0,
    "lasting": False,
    "lasting_on": 0.30,
    "lasting_off": 0.20,
    "partial_shortfall": True,
    "partial_on_k": 0.25,
    "partial_off_k": 0.2,
    "power_short_on_k": 0.1,
    "power_short_off_k": 0.0,
    "persist_s": 120.0,
    "opening_s": 180.0,
    "level2_shortfall_k": 2.0,
    "level3_shortfall_k": 3.0,
    "level_s": 120.0,
    "level_release_k": 0.3,
    "settle_max_s": 3600.0,
}
HOUSE_DEFAULTS: dict[str, Any] = {
    "call_on": 1.0,
    "call_off": 0.0,
    "power_on_w": None,
    "power_off_w": None,
    "persist_s": 180.0,
    "start_delay_s": 0.0,
}
CHECK_DEFAULTS: dict[str, Any] = {
    "rogue_share": 0.7,
    "rogue_hold_s": 3600.0,
    "rogue_min_run_s": 144000.0,
    "rogue_reset_run_s": 1440000.0,
    "rogue_on": 0.95,  # G36's reset request: the zone's valve over 95 % ...
    "rogue_off": 0.85,  # ... held until it is under 85 % (D-29)
    "never_s": 7200.0,
}

BOOL_FIELDS = ("lasting", "partial_shortfall")
NUMBER_FIELDS = tuple(name for name in ZONE_FIELDS if name not in BOOL_FIELDS)

# field: (low, high, what else must change for the low end to be valid, the same for the high end).
# None: no valid zone has that value — a contradiction always names a field (§6.1's pairs: an
# "off" limit can never reach the top of its range, level 2 never 5 K, level 3 never 0.2 K).
Changes = dict[str, Any] | None
RANGES: dict[str, tuple[float, float, Changes, Changes]] = {
    "weight": (0.0, 3.0, {}, {}),
    "request_on": (0.5, 1.0, {}, {}),
    "request_off": (0.0, 0.5, {}, {}),
    "wait_on_k": (
        0.2,
        2.0,
        {"wait_off_k": 0.1},
        {"level2_shortfall_k": 2.0, "level3_shortfall_k": 3.0},
    ),
    "wait_off_k": (0.0, 2.0, {}, None),
    "wait_s": (300.0, 3600.0, {}, {}),
    "lasting_on": (0.05, 0.9, {"lasting_off": 0.0}, {}),
    "lasting_off": (0.0, 0.5, {}, {"lasting_on": 0.9}),
    "partial_on_k": (0.1, 2.0, {"partial_off_k": 0.0}, {}),
    "partial_off_k": (0.0, 2.0, {}, None),
    "power_short_on_k": (0.0, 2.0, {"power_short_off_k": -0.1}, {}),
    "power_short_off_k": (-0.5, 2.0, {}, None),
    "persist_s": (0.0, 1800.0, {}, {}),
    "opening_s": (0.0, 600.0, {}, {}),
    "level2_shortfall_k": (
        0.2,
        5.0,
        {"level_release_k": 0.1, "wait_on_k": 0.2, "wait_off_k": 0.1},
        None,
    ),
    "level3_shortfall_k": (0.2, 5.0, None, {}),
    "level_s": (0.0, 3600.0, {}, {}),
    "level_release_k": (0.0, 2.0, {}, {"level2_shortfall_k": 3.0, "level3_shortfall_k": 4.0}),
    "settle_max_s": (0.0, 7200.0, {}, {}),
}


def test_the_defaults_are_valid() -> None:
    assert zone_errors(ZoneParams()) == []
    assert house_errors(HouseParams()) == []
    assert check_errors(CheckParams()) == []


def test_the_defaults_are_the_owners_values() -> None:
    """D-35: the values the owner chose after the simulator's runs (P3) and the literature, every
    field of the three classes."""
    assert dataclasses.asdict(ZoneParams()) == ZONE_DEFAULTS
    assert dataclasses.asdict(HouseParams()) == HOUSE_DEFAULTS
    assert dataclasses.asdict(CheckParams()) == CHECK_DEFAULTS


def test_the_chosen_defaults_keep_every_pair_ordered() -> None:
    """D-35's values: each "off" limit under its "on" one, grade 3 over grade 2 over the release,
    the wait no further below than grade 2, the persistence and the opening inside their ranges —
    and no field of the three classes named by the checks."""
    zone = ZoneParams()
    assert zone.request_off < zone.request_on
    assert zone.wait_off_k < zone.wait_on_k <= zone.level2_shortfall_k
    assert zone.lasting_off < zone.lasting_on
    assert zone.partial_off_k < zone.partial_on_k
    assert zone.power_short_off_k < zone.power_short_on_k
    assert zone.level_release_k < zone.level2_shortfall_k < zone.level3_shortfall_k
    assert HouseParams().call_off < HouseParams().call_on
    assert CheckParams().rogue_off < CheckParams().rogue_on
    assert CheckParams().rogue_min_run_s < CheckParams().rogue_reset_run_s
    for owner, check in ((ZoneParams, zone_errors), (HouseParams, house_errors)):
        assert check(owner()) == []
    assert check_errors(CheckParams()) == []


def test_the_three_classes_list_exactly_the_contracts_fields_in_order() -> None:
    assert tuple(field.name for field in dataclasses.fields(ZoneParams)) == ZONE_FIELDS
    assert tuple(field.name for field in dataclasses.fields(HouseParams)) == HOUSE_FIELDS
    assert tuple(field.name for field in dataclasses.fields(CheckParams)) == CHECK_FIELDS
    assert len(ZONE_FIELDS) == 21
    assert len(HOUSE_FIELDS) == 6
    assert len(CHECK_FIELDS) == 7  # D-29: the reset request's start and end


def test_the_renamed_fields_have_no_alias() -> None:
    """``ignores`` and ``wait_shortfall_k`` are gone — nothing reads them under the old name."""
    with pytest.raises(TypeError):
        ZoneParams(**{"wait_shortfall_k": 0.5})
    with pytest.raises(TypeError):
        HouseParams(**{"ignores": 0.0})
    assert not hasattr(ZoneParams(), "wait_shortfall_k")
    assert not hasattr(HouseParams(), "ignores")


def test_the_rogue_window_is_gone_with_no_alias() -> None:
    """Item C: the rogue check is G36's form (a hold, a minimum run), not a share of a window."""
    with pytest.raises(TypeError):
        HouseParams(**{"rogue_window_s": 3600.0})
    assert not hasattr(HouseParams(), "rogue_window_s")
    with pytest.raises(TypeError):
        ZoneParams(**{"rogue_window_s": 3600.0})


@pytest.mark.parametrize("name", CHECK_FIELDS)
def test_the_flags_settings_are_no_longer_in_the_house_with_no_alias(name: str) -> None:
    """C-19: the seven settings of the flags live in ``CheckParams``; ``HouseParams`` has none of
    them, and a wrong one cannot stop a decision."""
    with pytest.raises(TypeError):
        HouseParams(**{name: CHECK_DEFAULTS[name]})
    assert not hasattr(HouseParams(), name)
    assert hasattr(CheckParams(), name)
    with pytest.raises(TypeError):
        CheckParams(**{"call_on": 1.0})


def test_the_check_params_have_no_neighbours_fields() -> None:
    for name in (*HOUSE_FIELDS, *ZONE_FIELDS):
        assert not hasattr(CheckParams(), name) or name in CHECK_FIELDS


def test_the_house_has_no_boiler_timer() -> None:
    """The boiler's run times are Smart Boiler's or the boiler's own: no parameter, no alias."""
    for old in ("off_debounce_s", "min_burn_s", "min_off_s"):
        with pytest.raises(TypeError):
            HouseParams(**{old: 60.0})
        with pytest.raises(TypeError):
            ZoneParams(**{old: 60.0})


def test_the_parameters_are_frozen() -> None:
    with pytest.raises(dataclasses.FrozenInstanceError):
        ZoneParams().weight = 2.0  # type: ignore[misc]
    with pytest.raises(dataclasses.FrozenInstanceError):
        HouseParams().call_on = 2.0  # type: ignore[misc]
    with pytest.raises(dataclasses.FrozenInstanceError):
        CheckParams().never_s = 1.0  # type: ignore[misc]


# --- a zone: numbers ---------------------------------------------------------------------------


def test_the_range_table_covers_every_number_field() -> None:
    assert tuple(RANGES) == NUMBER_FIELDS
    assert len(NUMBER_FIELDS) == 19


def _wrong_values(field: str) -> list[Any]:
    low, high, _, _ = RANGES[field]
    return [
        low - 0.001,
        high + 0.001,
        math.nan,
        math.inf,
        -math.inf,
        "1",
        True,
        False,
        None,
        [],
        b"1",
        10**400,  # a whole number too large for a float: wrong, never an exception
        -(10**400),
    ]


@pytest.mark.parametrize(
    ("field", "value"),
    [(field, value) for field in NUMBER_FIELDS for value in _wrong_values(field)],
    ids=repr,
)
def test_a_wrong_zone_number_is_named_alone(field: str, value: Any) -> None:
    """Negative: just outside the range, NaN, infinity, text, a bool, nothing, a list — only the
    field is named (no contradiction is reported for a value that is already wrong), no crash."""
    assert zone_errors(replace(ZoneParams(), **{field: value})) == [field]


def test_a_zone_number_may_be_a_whole_number() -> None:
    params = replace(
        ZoneParams(), weight=2, wait_s=600, persist_s=0, opening_s=60, level_s=0, level_release_k=0
    )
    assert zone_errors(params) == []


@pytest.mark.parametrize("field", NUMBER_FIELDS)
def test_a_zone_numbers_low_end_is_valid_or_a_contradiction(field: str) -> None:
    low, _, changes, _ = RANGES[field]
    if changes is None:
        # level 3 at 0.2 K cannot be above level 2 (at least 0.2 K): the contradiction names it.
        assert zone_errors(replace(ZoneParams(), **{field: low})) == [field]
        return
    assert zone_errors(replace(ZoneParams(), **changes, **{field: low})) == []


@pytest.mark.parametrize("field", NUMBER_FIELDS)
def test_a_zone_numbers_high_end_is_valid_or_a_contradiction(field: str) -> None:
    _, high, _, changes = RANGES[field]
    if changes is None:
        # an "off" limit at the top of its range cannot lie below its "on" limit (whose range has
        # the same top), and level 2 at 5 K leaves no room for level 3: the contradiction names
        # the field itself, or level 3 for level 2.
        named = "level3_shortfall_k" if field == "level2_shortfall_k" else field
        assert zone_errors(replace(ZoneParams(), **{field: high})) == [named]
        return
    assert zone_errors(replace(ZoneParams(), **changes, **{field: high})) == []


# --- a zone: flags -----------------------------------------------------------------------------


@pytest.mark.parametrize("field", BOOL_FIELDS)
@pytest.mark.parametrize("value", [1, 0, 1.0, 0.0, "true", "false", "", None, [], math.nan])
def test_a_wrong_zone_flag_is_named(field: str, value: Any) -> None:
    """Negative: only ``True`` or ``False`` is a flag; a number, text or nothing is wrong."""
    assert zone_errors(replace(ZoneParams(), **{field: value})) == [field]


@pytest.mark.parametrize("field", BOOL_FIELDS)
@pytest.mark.parametrize("value", [True, False])
def test_a_zone_flag_is_valid(field: str, value: bool) -> None:
    assert zone_errors(replace(ZoneParams(), **{field: value})) == []


# --- a zone: contradictions --------------------------------------------------------------------

GRADES_1_2: dict[str, Any] = {"level2_shortfall_k": 1.0, "level3_shortfall_k": 2.0}
"""The grades the plan's draft started from (before D-35), pinned for the rules' edges."""


@pytest.mark.parametrize(
    ("changes", "errors"),
    [
        ({"request_on": 0.5, "request_off": 0.5}, ["request_off"]),
        ({"wait_on_k": 0.4, "wait_off_k": 0.4}, ["wait_off_k"]),
        ({"wait_on_k": 0.3, "wait_off_k": 0.5}, ["wait_off_k"]),
        ({"lasting_on": 0.1, "lasting_off": 0.1}, ["lasting_off"]),
        ({"lasting_on": 0.1, "lasting_off": 0.2}, ["lasting_off"]),
        ({"partial_on_k": 0.2, "partial_off_k": 0.2}, ["partial_off_k"]),
        ({"partial_on_k": 0.2, "partial_off_k": 0.5}, ["partial_off_k"]),
        ({"power_short_on_k": 0.1, "power_short_off_k": 0.1}, ["power_short_off_k"]),
        ({"power_short_on_k": 0.1, "power_short_off_k": 0.5}, ["power_short_off_k"]),
        ({"level2_shortfall_k": 2.0, "level3_shortfall_k": 2.0}, ["level3_shortfall_k"]),
        ({"level2_shortfall_k": 2.0, "level3_shortfall_k": 1.5}, ["level3_shortfall_k"]),
        # the release and the wait against grade 2: the rule's mechanics, pinned at a grade 2 of
        # 1 K (not the default's 2 K, D-35), where the wait's range can go over it
        ({**GRADES_1_2, "level_release_k": 1.0}, ["level_release_k"]),
        ({**GRADES_1_2, "level_release_k": 1.5}, ["level_release_k"]),
        ({**GRADES_1_2, "wait_on_k": 1.5}, ["wait_on_k"]),
        # at the edge of a contradiction, on its valid side
        ({**GRADES_1_2, "wait_on_k": 1.0}, []),
        ({**GRADES_1_2, "level_release_k": 0.99}, []),
        ({**GRADES_1_2, "level3_shortfall_k": 1.01}, []),
        # the same edges against the default grades (2 K, 3 K)
        ({"level_release_k": 2.0}, ["level_release_k"]),
        ({"level_release_k": 1.99}, []),
        ({"wait_on_k": 2.0}, []),
        ({"level3_shortfall_k": 2.0}, ["level3_shortfall_k"]),
        ({"level3_shortfall_k": 2.01}, []),
    ],
)
def test_contradictory_zone_values_name_one_field(
    changes: dict[str, Any], errors: list[str]
) -> None:
    """Negative: an off limit not below its on limit, level 3 not above level 2, a release that
    swallows level 2, a bounded wait that starts above level 2: each alone names its field."""
    assert zone_errors(replace(ZoneParams(), **changes)) == errors


def test_all_eight_contradictions_at_once_name_each_field_in_order() -> None:
    params = replace(
        ZoneParams(),
        request_on=0.5,
        request_off=0.5,
        wait_on_k=1.5,
        wait_off_k=1.5,
        lasting_on=0.2,
        lasting_off=0.2,
        partial_on_k=0.2,
        partial_off_k=0.2,
        power_short_on_k=0.2,
        power_short_off_k=0.2,
        level2_shortfall_k=1.0,
        level3_shortfall_k=1.0,
        level_release_k=1.0,
    )
    assert zone_errors(params) == [
        "request_off",
        "wait_on_k",
        "wait_off_k",
        "lasting_off",
        "partial_off_k",
        "power_short_off_k",
        "level3_shortfall_k",
        "level_release_k",
    ]


@pytest.mark.parametrize(
    ("changes", "errors"),
    [
        # a contradiction is judged only when both of its fields are valid: no double naming
        ({"request_on": 0.4}, ["request_on"]),
        ({"request_off": 0.6, "request_on": 0.5}, ["request_off"]),
        ({"wait_off_k": -1.0, "wait_on_k": 0.5}, ["wait_off_k"]),
        ({"wait_on_k": 3.0}, ["wait_on_k"]),
        ({"lasting_on": 0.01, "lasting_off": 0.1}, ["lasting_on"]),
        ({"partial_on_k": 0.05, "partial_off_k": 0.1}, ["partial_on_k"]),
        ({"power_short_on_k": math.nan, "power_short_off_k": 0.0}, ["power_short_on_k"]),
        ({"level2_shortfall_k": math.nan}, ["level2_shortfall_k"]),
        ({"level3_shortfall_k": "2"}, ["level3_shortfall_k"]),
        (
            {"level2_shortfall_k": None, "level_release_k": 5.0},
            ["level2_shortfall_k", "level_release_k"],
        ),
    ],
)
def test_a_contradiction_is_not_added_to_a_wrong_value(
    changes: dict[str, Any], errors: list[str]
) -> None:
    assert zone_errors(replace(ZoneParams(), **changes)) == errors


def test_everything_wrong_in_a_zone_names_each_field_once_in_order() -> None:
    params = ZoneParams(**dict.fromkeys(ZONE_FIELDS, "wrong"))
    assert zone_errors(params) == list(ZONE_FIELDS)


def test_the_zone_check_follows_the_zone_order_not_the_house_order() -> None:
    """``persist_s`` is in both classes: in a zone's list it stands where the zone has it."""
    params = replace(ZoneParams(), persist_s=-1.0, weight=-1.0)
    assert zone_errors(params) == ["weight", "persist_s"]
    params = replace(ZoneParams(), persist_s=-1.0, opening_s=-1.0, level_s=-1.0, wait_s=1.0)
    assert zone_errors(params) == ["wait_s", "persist_s", "opening_s", "level_s"]


# --- the house ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("call_on", 0.99),
        ("call_on", 6.01),
        ("call_on", math.nan),
        ("call_on", math.inf),
        ("call_on", "1"),
        ("call_on", True),
        ("call_on", None),
        ("call_on", 10**400),
        ("call_off", -(10**400)),
        ("persist_s", 10**400),
        ("call_off", -0.1),
        ("call_off", 5.6),
        ("call_off", math.inf),
        ("call_off", -math.inf),
        ("call_off", math.nan),
        ("call_off", "0"),
        ("call_off", False),
        ("call_off", None),
        ("persist_s", -1),
        ("persist_s", 1801),
        ("persist_s", math.nan),
        ("persist_s", math.inf),
        ("persist_s", "300"),
        ("persist_s", True),
        ("persist_s", None),
    ],
)
def test_a_wrong_house_value_is_named(field: str, value: Any) -> None:
    """Negative: wrong type, range, NaN or infinity — only the field is named, nothing raises."""
    assert house_errors(replace(HouseParams(), **{field: value})) == [field]


@pytest.mark.parametrize(
    "changes",
    [
        {"call_on": 1.0},
        {"call_on": 6.0},
        {"call_on": 6},
        {"call_off": 0.0},
        {"call_off": 0},
        {"call_on": 6.0, "call_off": 5.5},
        {"persist_s": 0.0},
        {"persist_s": 1800.0},
    ],
)
def test_the_ends_of_a_house_range_are_valid(changes: dict[str, Any]) -> None:
    assert house_errors(replace(HouseParams(), **changes)) == []


@pytest.mark.parametrize(
    ("changes", "errors"),
    [
        ({"call_on": 2.0, "call_off": 2.0}, ["call_off"]),
        ({"call_on": 2.0, "call_off": 3.0}, ["call_off"]),
        ({"call_on": 1.0, "call_off": 1.0}, ["call_off"]),
        ({"call_on": 1.0, "call_off": 0.99}, []),
        # a contradiction is not added to a value that is already wrong
        ({"call_on": 0.5, "call_off": 0.0}, ["call_on"]),
        ({"call_on": 2.0, "call_off": 6.0}, ["call_off"]),
    ],
)
def test_the_call_pair_must_have_off_below_on(changes: dict[str, Any], errors: list[str]) -> None:
    assert house_errors(replace(HouseParams(), **changes)) == errors


@pytest.mark.parametrize(
    ("on", "off", "errors"),
    [
        (None, None, []),
        (3000.0, 2000.0, []),
        # B-19: the "off" limit is at least 1 W, as the "on" limit (a sum is never under 0, so an
        # "off" limit of 0 would never switch the criterion off)
        (2.0, 1.0, []),
        (3000.0, 1.0, []),
        (1e6, 1.0, []),
        (1e6, 999999.0, []),
        (1.0, 0.0, ["power_off_w"]),
        (3000.0, 0.0, ["power_off_w"]),
        (3000.0, 0.999, ["power_off_w"]),
        (2.0, 0.999, ["power_off_w"]),
        (1.0, 1.0, ["power_off_w"]),
        (3000.0, None, ["power_off_w"]),
        (None, 2000.0, ["power_on_w"]),
        (None, 0.0, ["power_on_w", "power_off_w"]),
        (3000.0, 3000.0, ["power_off_w"]),
        (3000.0, 3500.0, ["power_off_w"]),
        (1e6, 1e6, ["power_off_w"]),
        (-1.0, -2.0, ["power_on_w", "power_off_w"]),
        (math.nan, 100.0, ["power_on_w"]),
        (3000.0, math.inf, ["power_off_w"]),
        (3000.0, math.nan, ["power_off_w"]),
        (3000.0, -0.1, ["power_off_w"]),
        (math.inf, 100.0, ["power_on_w"]),
        (1e6 + 1.0, 100.0, ["power_on_w"]),
        (3000.0, 1e6 + 1.0, ["power_off_w"]),
        (True, 0.0, ["power_on_w", "power_off_w"]),
        (True, 100.0, ["power_on_w"]),
        (3000.0, False, ["power_off_w"]),
        ("3000", 100.0, ["power_on_w"]),
        (3000.0, "100", ["power_off_w"]),
        (10**400, 100.0, ["power_on_w"]),
        (3000.0, -(10**400), ["power_off_w"]),
        # the "on" limit's lower bound is 1 W: below it that limit is wrong, and a missing "off"
        # limit is named too
        (0.0, None, ["power_on_w", "power_off_w"]),
        (0.0, 0.0, ["power_on_w", "power_off_w"]),
        (0.5, 0.0, ["power_on_w", "power_off_w"]),
        (0.5, 0.25, ["power_on_w", "power_off_w"]),
        (0.99, None, ["power_on_w", "power_off_w"]),
    ],
)
def test_the_power_criterion_is_both_limits_or_none(on: Any, off: Any, errors: list[str]) -> None:
    """Negative: one limit without the other, off not below on, below 1 W, negative, NaN,
    infinite, a bool, text."""
    params = replace(HouseParams(), power_on_w=on, power_off_w=off)
    assert house_errors(params) == errors


def test_each_house_error_is_named_once_in_field_order() -> None:
    """Negative: everything wrong at once — each field once, in the order the dataclass lists."""
    params = HouseParams(
        call_on=0.5,
        call_off=-1.0,
        power_on_w=-1.0,
        power_off_w=-2.0,
        persist_s=-1.0,
        start_delay_s=-1.0,
    )
    assert house_errors(params) == list(HOUSE_FIELDS)


def test_everything_wrong_in_the_house_as_text_names_each_field_once() -> None:
    params = HouseParams(**dict.fromkeys(HOUSE_FIELDS, "wrong"))
    assert house_errors(params) == list(HOUSE_FIELDS)


def test_the_house_check_follows_the_house_order_not_the_zone_order() -> None:
    """``persist_s`` is in both classes: in the house's list it stands after the power pair."""
    params = replace(HouseParams(), persist_s=-1.0, call_off=-1.0, start_delay_s=-1.0)
    assert house_errors(params) == ["call_off", "persist_s", "start_delay_s"]
    params = replace(HouseParams(), persist_s=-1.0, power_on_w=0.0, power_off_w=-1.0)
    assert house_errors(params) == ["power_on_w", "power_off_w", "persist_s"]


def test_the_checks_do_not_change_their_input() -> None:
    zone, house = ZoneParams(weight=-1.0), HouseParams(call_on=0.0)
    checks = CheckParams(rogue_share=0.0)
    zone_errors(zone)
    house_errors(house)
    check_errors(checks)
    assert zone == ZoneParams(weight=-1.0)
    assert house == HouseParams(call_on=0.0)
    assert checks == CheckParams(rogue_share=0.0)


# --- item C: the start delay, the settle cap, and the flags' own settings -------------------------


def test_a_wrong_start_delay_is_named_alone() -> None:
    """Negative: just outside the range, NaN, infinity, text, a bool, nothing, a list, a whole
    number too large for a float — only the field is named, nothing raises."""
    for value in (
        -0.001,
        3600.001,
        math.nan,
        math.inf,
        -math.inf,
        "600",
        True,
        False,
        None,
        [],
        10**400,
        -(10**400),
    ):
        assert house_errors(replace(HouseParams(), start_delay_s=value)) == ["start_delay_s"]


@pytest.mark.parametrize("value", [0.0, 0, 3600.0, 3600, 600.0])
def test_the_start_delay_accepts_its_range(value: float) -> None:
    assert house_errors(replace(HouseParams(), start_delay_s=value)) == []


def test_the_new_zone_number_is_the_last_field_and_a_wrong_one_is_named_in_its_place() -> None:
    params = replace(ZoneParams(), settle_max_s=-1.0, level_s=-1.0, weight=-1.0)
    assert zone_errors(params) == ["weight", "level_s", "settle_max_s"]


@pytest.mark.parametrize("value", [0, 0.0, 7200, 7200.0, 3600, 1.0e-3])
def test_the_settle_cap_accepts_its_range(value: float) -> None:
    assert zone_errors(replace(ZoneParams(), settle_max_s=value)) == []


# --- the flags' settings (C-19): their own class, their own check -------------------------------

# field: (low, high) of each number (§6.1).
CHECK_RANGES: dict[str, tuple[float, float]] = {
    "rogue_share": (0.01, 1.0),
    "rogue_hold_s": (0.0, 86400.0),
    "rogue_min_run_s": (0.0, 3600000.0),
    "rogue_reset_run_s": (3600.0, 3600000.0),
    "rogue_on": (0.5, 1.0),
    "rogue_off": (0.5, 1.0),  # D-30: an end near 0 would rebuild the plant request D-29 removes
    "never_s": (600.0, 86400.0),
}
# What else must change for an end to be valid: None where no valid house has that value (the
# minimum run is always below the reset run: the contradiction names the minimum).
CHECK_ENDS: dict[str, tuple[dict[str, Any] | None, dict[str, Any] | None]] = {
    "rogue_share": ({}, {}),
    "rogue_hold_s": ({}, {}),
    "rogue_min_run_s": ({}, None),
    "rogue_reset_run_s": ({"rogue_min_run_s": 0.0}, {}),
    # both ends range 0.5 – 1.0 and the end must stay under the start: no valid band has the
    # start at 0.5 (nothing under it) or the end at 1.0 (nothing over it); the contradiction names
    # the end in both cases
    "rogue_on": (None, {}),
    "rogue_off": ({}, None),
    "never_s": ({}, {}),
}


def _wrong_check_values(field: str) -> list[Any]:
    low, high = CHECK_RANGES[field]
    return [
        low - 0.001,
        high + 0.001,
        math.nan,
        math.inf,
        -math.inf,
        "600",
        True,
        False,
        None,
        [],
        10**400,
        -(10**400),
    ]


@pytest.mark.parametrize(
    ("field", "value"),
    [(field, value) for field in CHECK_RANGES for value in _wrong_check_values(field)],
    ids=repr,
)
def test_a_wrong_check_number_is_named_alone(field: str, value: Any) -> None:
    """Negative: just outside the range, NaN, infinity, text, a bool, nothing, a list, a whole
    number too large for a float — only the field is named, no contradiction is added, no crash."""
    assert check_errors(replace(CheckParams(), **{field: value})) == [field]


@pytest.mark.parametrize("field", CHECK_RANGES)
def test_a_check_numbers_low_end_is_valid(field: str) -> None:
    low = CHECK_RANGES[field][0]
    changes = CHECK_ENDS[field][0]
    if changes is None:
        # a band that starts at 0.5 has no end under it: the contradiction names the end
        assert check_errors(replace(CheckParams(), **{field: low})) == ["rogue_off"]
        return
    assert check_errors(replace(CheckParams(), **changes, **{field: low})) == []


@pytest.mark.parametrize("field", ["rogue_on", "rogue_off"])
def test_a_band_end_just_under_a_half_is_refused_and_a_half_accepted(field: str) -> None:
    """D-30: both the start and the end of the rogue band range 0.5 to 1.0."""
    assert check_errors(replace(CheckParams(), **{field: 0.49})) == [field]
    assert check_errors(replace(CheckParams(), **{field: math.nextafter(0.5, 0.0)})) == [field]
    assert check_errors(replace(CheckParams(), rogue_on=0.75, rogue_off=0.5)) == []
    assert check_errors(replace(CheckParams(), rogue_on=1.0, rogue_off=0.5)) == []
    assert check_errors(replace(CheckParams(), rogue_on=0.5, rogue_off=0.5)) == ["rogue_off"]


@pytest.mark.parametrize("field", CHECK_RANGES)
def test_a_check_numbers_high_end_is_valid_or_a_contradiction(field: str) -> None:
    high = CHECK_RANGES[field][1]
    changes = CHECK_ENDS[field][1]
    if changes is None:
        # a minimum run at the top of the reset run's range cannot lie below that reset run
        assert check_errors(replace(CheckParams(), **{field: high})) == [field]
        return
    assert check_errors(replace(CheckParams(), **changes, **{field: high})) == []


@pytest.mark.parametrize("field", [name for name in CHECK_RANGES if name != "rogue_off"])
def test_a_check_number_may_be_a_whole_number(field: str) -> None:
    changes = CHECK_ENDS[field][0] or {}  # the band's start has none: its default end is valid
    value = 1 if field in ("rogue_share", "rogue_on") else int(CHECK_RANGES[field][0])
    assert check_errors(replace(CheckParams(), **changes, **{field: value})) == []


@pytest.mark.parametrize(
    ("changes", "errors"),
    [
        # the minimum run must be below the reset run: equal is wrong, one under is valid
        ({"rogue_min_run_s": 1440000.0, "rogue_reset_run_s": 1440000.0}, ["rogue_min_run_s"]),
        ({"rogue_min_run_s": 1440001.0, "rogue_reset_run_s": 1440000.0}, ["rogue_min_run_s"]),
        ({"rogue_min_run_s": 1439999.0, "rogue_reset_run_s": 1440000.0}, []),
        ({"rogue_min_run_s": 3600.0, "rogue_reset_run_s": 3600.0}, ["rogue_min_run_s"]),
        ({"rogue_min_run_s": 3599.0, "rogue_reset_run_s": 3600.0}, []),
        ({"rogue_min_run_s": 0.0, "rogue_reset_run_s": 3600.0}, []),
        # the defaults' reset run alone: a minimum run at or above it
        ({"rogue_min_run_s": 2000000.0}, ["rogue_min_run_s"]),
        # a reset run at the low end of its range, the default minimum run above it
        ({"rogue_reset_run_s": 3600.0}, ["rogue_min_run_s"]),
        ({"rogue_reset_run_s": 144000.0}, ["rogue_min_run_s"]),
        ({"rogue_reset_run_s": 144001.0}, []),
    ],
)
def test_the_minimum_run_must_be_below_the_reset_run(
    changes: dict[str, Any], errors: list[str]
) -> None:
    assert check_errors(replace(CheckParams(), **changes)) == errors


RESET_BOTH = ["rogue_min_run_s", "rogue_reset_run_s"]


@pytest.mark.parametrize(
    ("changes", "errors"),
    [
        # a contradiction is judged only when both fields are valid: no double naming
        ({"rogue_min_run_s": -1.0, "rogue_reset_run_s": 3600.0}, ["rogue_min_run_s"]),
        ({"rogue_min_run_s": 144000.0, "rogue_reset_run_s": 100.0}, ["rogue_reset_run_s"]),
        ({"rogue_min_run_s": 5000000.0, "rogue_reset_run_s": 4000000.0}, RESET_BOTH),
        ({"rogue_min_run_s": math.nan, "rogue_reset_run_s": math.nan}, RESET_BOTH),
        ({"rogue_min_run_s": "x", "rogue_reset_run_s": None}, RESET_BOTH),
        ({"rogue_min_run_s": -1.0, "rogue_reset_run_s": 0.0}, RESET_BOTH),
        ({"rogue_min_run_s": True, "rogue_reset_run_s": False}, RESET_BOTH),
        ({"rogue_min_run_s": 10**400, "rogue_reset_run_s": -(10**400)}, RESET_BOTH),
        ({"rogue_min_run_s": math.inf, "rogue_reset_run_s": 3600.0}, ["rogue_min_run_s"]),
        ({"rogue_min_run_s": 0.0, "rogue_reset_run_s": math.nan}, ["rogue_reset_run_s"]),
    ],
)
def test_both_run_fields_wrong_are_each_named_once_without_a_contradiction(
    changes: dict[str, Any], errors: list[str]
) -> None:
    assert check_errors(replace(CheckParams(), **changes)) == errors


def test_the_rogue_check_counts_the_reset_request_standard_values() -> None:
    """D-29: the rogue check reads the zone's demand, on over 95 %, held until under 85 %."""
    assert CheckParams().rogue_on == 0.95
    assert CheckParams().rogue_off == 0.85
    assert check_errors(CheckParams()) == []


@pytest.mark.parametrize(
    ("on", "off", "errors"),
    [
        # the end of the band must be under its start: equal is wrong, one step under is valid
        (0.875, 0.875, ["rogue_off"]),
        (0.875, 0.9375, ["rogue_off"]),
        (0.875, 0.8125, []),
        (0.5, 0.5, ["rogue_off"]),
        (0.5, 0.4375, ["rogue_off"]),  # D-30: the end ranges 0.5 – 1.0 as well
        (0.5, 0.0, ["rogue_off"]),
        (1.0, 1.0, ["rogue_off"]),
        (1.0, 0.9375, []),
        (0.95, 0.85, []),  # the defaults
    ],
)
def test_the_end_of_the_rogue_band_must_be_under_its_start(
    on: float, off: float, errors: list[str]
) -> None:
    assert check_errors(replace(CheckParams(), rogue_on=on, rogue_off=off)) == errors


@pytest.mark.parametrize(
    ("on", "off", "errors"),
    [
        # a contradiction is judged only when both fields are valid: no double naming
        (0.25, 0.875, ["rogue_on"]),  # a wrong start; the end is fine alone
        (0.9375, -0.125, ["rogue_off"]),  # a wrong end; the start is fine alone
        (0.25, -0.125, ["rogue_on", "rogue_off"]),
        (math.nan, math.nan, ["rogue_on", "rogue_off"]),
        ("x", None, ["rogue_on", "rogue_off"]),
        (True, False, ["rogue_on", "rogue_off"]),
        (10**400, -(10**400), ["rogue_on", "rogue_off"]),
        (math.inf, 0.5, ["rogue_on"]),
        (0.9375, math.nan, ["rogue_off"]),
    ],
)
def test_both_rogue_band_fields_wrong_are_each_named_once_without_a_contradiction(
    on: Any, off: Any, errors: list[str]
) -> None:
    assert check_errors(replace(CheckParams(), rogue_on=on, rogue_off=off)) == errors


def test_the_house_errors_stand_in_the_house_order_with_the_start_delay_last() -> None:
    params = replace(HouseParams(), start_delay_s=-1.0, persist_s=-1.0, call_off=-1.0)
    assert house_errors(params) == ["call_off", "persist_s", "start_delay_s"]


def test_each_check_error_is_named_once_in_field_order() -> None:
    """Negative: everything wrong at once — each field once, in the order the dataclass lists."""
    params = CheckParams(
        never_s=0.0,
        rogue_off=-1.0,
        rogue_on=0.0,
        rogue_reset_run_s=0.0,
        rogue_min_run_s=-1.0,
        rogue_hold_s=-1.0,
        rogue_share=0.0,
    )
    assert check_errors(params) == list(CHECK_FIELDS)


def test_everything_wrong_in_the_checks_as_text_names_each_field_once() -> None:
    params = CheckParams(**dict.fromkeys(CHECK_FIELDS, "wrong"))
    assert check_errors(params) == list(CHECK_FIELDS)


def test_the_check_errors_stand_in_the_check_order() -> None:
    params = replace(CheckParams(), never_s=1.0, rogue_hold_s=-1.0, rogue_share=0.0)
    assert check_errors(params) == ["rogue_share", "rogue_hold_s", "never_s"]


def test_a_wrong_check_value_does_not_make_the_house_wrong() -> None:
    """C-19's reason: the house's parameters hold none of the flags' settings, so a wrong setting
    of a flag is not a reason for the house to be wrong."""
    wrong = CheckParams(rogue_share=math.nan, never_s=0.0)
    assert check_errors(wrong) == ["rogue_share", "never_s"]
    assert house_errors(HouseParams()) == []


# --- the reading's settings (E1, plan-e1 §6.1): when a zone's temperature is stale --------------

READING_FIELDS = ("stale_cycles", "stale_default_s", "stale_max_s")
READING_DEFAULTS: dict[str, Any] = {
    "stale_cycles": 2.0,
    "stale_default_s": 3600.0,
    "stale_max_s": 7200.0,
}
# field: (low, high) of each number (§6.1).
READING_RANGES: dict[str, tuple[float, float]] = {
    "stale_cycles": (1.0, 10.0),
    "stale_default_s": (300.0, 7200.0),
    "stale_max_s": (600.0, 86400.0),
}
# What else must change for an end to be valid: the default may never exceed the cap.
READING_ENDS: dict[str, tuple[dict[str, Any], dict[str, Any]]] = {
    "stale_cycles": ({}, {}),
    "stale_default_s": ({}, {}),
    "stale_max_s": ({"stale_default_s": 300.0}, {}),
}


def _wrong_reading_values(field: str) -> list[Any]:
    low, high = READING_RANGES[field]
    return [
        low - 0.001,
        high + 0.001,
        math.nan,
        math.inf,
        -math.inf,
        "3600",
        True,
        False,
        None,
        [],
        10**400,
        -(10**400),
    ]


def test_the_reading_params_are_the_three_fields_in_the_plans_order() -> None:
    assert tuple(f.name for f in dataclasses.fields(ReadingParams)) == READING_FIELDS


def test_the_reading_defaults_are_the_plans_and_valid() -> None:
    params = ReadingParams()
    for name, value in READING_DEFAULTS.items():
        assert getattr(params, name) == value
    assert reading_errors(params) == []


def test_the_reading_params_are_frozen_and_slotted() -> None:
    params = ReadingParams()
    with pytest.raises(dataclasses.FrozenInstanceError):
        params.stale_cycles = 3.0  # type: ignore[misc]
    assert not hasattr(params, "__dict__")


@pytest.mark.parametrize("field", READING_RANGES)
def test_a_reading_numbers_low_end_is_valid(field: str) -> None:
    low = READING_RANGES[field][0]
    changes = READING_ENDS[field][0]
    assert reading_errors(replace(ReadingParams(), **changes, **{field: low})) == []


@pytest.mark.parametrize("field", READING_RANGES)
def test_a_reading_numbers_high_end_is_valid(field: str) -> None:
    high = READING_RANGES[field][1]
    changes = READING_ENDS[field][1]
    assert reading_errors(replace(ReadingParams(), **changes, **{field: high})) == []


@pytest.mark.parametrize("field", READING_RANGES)
def test_a_reading_number_may_be_a_whole_number(field: str) -> None:
    low = READING_RANGES[field][0]
    changes = READING_ENDS[field][0]
    assert reading_errors(replace(ReadingParams(), **changes, **{field: int(low)})) == []


@pytest.mark.parametrize(
    ("field", "value"),
    [(field, value) for field in READING_RANGES for value in _wrong_reading_values(field)],
    ids=repr,
)
def test_a_wrong_reading_number_is_named_alone(field: str, value: Any) -> None:
    """Negative: just outside the range, NaN, infinity, text, a bool, nothing, a list, a whole
    number too large for a float — only the field is named, no crash."""
    assert reading_errors(replace(ReadingParams(), **{field: value})) == [field]


def test_a_default_above_the_cap_is_named_on_the_default() -> None:
    """Negative, contradictory: the default can never be above the cap."""
    params = ReadingParams(stale_default_s=7200.0, stale_max_s=3600.0)
    assert reading_errors(params) == ["stale_default_s"]


def test_a_default_equal_to_the_cap_is_valid() -> None:
    assert reading_errors(ReadingParams(stale_default_s=3600.0, stale_max_s=3600.0)) == []


def test_a_contradiction_is_not_added_to_a_wrong_cap() -> None:
    """Negative: with the cap itself wrong, only the cap is named, not the default."""
    params = ReadingParams(stale_default_s=7200.0, stale_max_s=math.nan)
    assert reading_errors(params) == ["stale_max_s"]


def test_a_contradiction_is_not_added_to_a_wrong_default() -> None:
    params = ReadingParams(stale_default_s=math.inf, stale_max_s=600.0)
    assert reading_errors(params) == ["stale_default_s"]


def test_a_huge_default_and_a_low_cap_name_the_default_once() -> None:
    params = ReadingParams(stale_default_s=10**400, stale_max_s=600.0)
    assert reading_errors(params) == ["stale_default_s"]


def test_everything_wrong_in_the_reading_names_each_field_once_in_order() -> None:
    params = ReadingParams(stale_cycles=0.0, stale_default_s=0.0, stale_max_s=0.0)
    assert reading_errors(params) == list(READING_FIELDS)


def test_everything_wrong_in_the_reading_as_text_names_each_field_once() -> None:
    params = ReadingParams(**dict.fromkeys(READING_FIELDS, "wrong"))  # type: ignore[arg-type]
    assert reading_errors(params) == list(READING_FIELDS)


def test_the_reading_errors_stand_in_the_reading_order() -> None:
    params = replace(ReadingParams(), stale_max_s=1.0, stale_cycles=11.0)
    assert reading_errors(params) == ["stale_cycles", "stale_max_s"]


def test_a_wrong_reading_value_does_not_make_the_other_params_wrong() -> None:
    """A wrong reading setting is the reading's own: the zone, house and check params stand."""
    wrong = ReadingParams(stale_cycles=math.nan)
    assert reading_errors(wrong) == ["stale_cycles"]
    assert zone_errors(ZoneParams()) == []
    assert house_errors(HouseParams()) == []
    assert check_errors(CheckParams()) == []


def test_the_reading_check_does_not_change_its_input() -> None:
    params = ReadingParams(stale_cycles=2.0, stale_default_s=9000.0)
    before = dataclasses.astuple(params)
    assert reading_errors(params) == ["stale_default_s"]
    assert dataclasses.astuple(params) == before


# --- E2 (plan-0.1-e2 §6.1, §8.1): the ranges the checks apply, for the options' forms -------------

Owner = type[ZoneParams] | type[HouseParams] | type[CheckParams] | type[ReadingParams]

HOUSE_RANGES: dict[str, tuple[float, float]] = {
    "call_on": (1.0, 6.0),
    "call_off": (0.0, 5.5),
    "persist_s": (0.0, 1800.0),
    "start_delay_s": (0.0, 3600.0),
}
# What else must change for an end to be valid (the "off" call limit is below the "on" one).
HOUSE_ENDS: dict[str, tuple[Changes, Changes]] = {
    "call_on": ({}, {}),
    "call_off": ({}, {"call_on": 6.0}),
    "persist_s": ({"start_delay_s": 0.0}, {}),
    "start_delay_s": ({}, {}),
}
CHECKS: dict[Owner, Callable[[Any], list[str]]] = {
    ZoneParams: zone_errors,
    HouseParams: house_errors,
    CheckParams: check_errors,
    ReadingParams: reading_errors,
}


@dataclasses.dataclass(frozen=True)
class RangeCase:
    """One ranged field: its class, its name, the range the plan's tables give, and what else must
    change for the low end and for the high end to be valid (None: no valid object has that end)."""

    owner: Owner
    name: str
    limits: tuple[float, float]
    low_changes: Changes
    high_changes: Changes


def _range_cases() -> list[RangeCase]:
    cases = [RangeCase(ZoneParams, n, (r[0], r[1]), r[2], r[3]) for n, r in RANGES.items()]
    cases += [
        RangeCase(HouseParams, n, limits, *HOUSE_ENDS[n]) for n, limits in HOUSE_RANGES.items()
    ]
    cases += [
        RangeCase(CheckParams, n, limits, *CHECK_ENDS[n]) for n, limits in CHECK_RANGES.items()
    ]
    cases += [
        RangeCase(ReadingParams, n, limits, *READING_ENDS[n])
        for n, limits in READING_RANGES.items()
    ]
    return cases


RANGE_CASES = _range_cases()
RANGE_IDS = [f"{case.owner.__name__}.{case.name}" for case in RANGE_CASES]


def test_power_range_is_one_watt_to_a_million() -> None:
    assert POWER_RANGE_W == (1.0, 1e6)


@pytest.mark.parametrize("case", RANGE_CASES, ids=RANGE_IDS)
def test_field_range_is_the_range_the_check_applies(case: RangeCase) -> None:
    found = field_range(case.owner, case.name)
    assert found == case.limits
    assert found is not None
    assert all(isinstance(end, float) for end in found)


@pytest.mark.parametrize("case", RANGE_CASES, ids=RANGE_IDS)
def test_the_ends_field_range_gives_are_accepted_or_a_contradiction(case: RangeCase) -> None:
    """The closed range: both ends valid (with what else must change for the pair rules); where
    no valid object has that end, the field itself is named."""
    found = field_range(case.owner, case.name)
    assert found is not None
    check = CHECKS[case.owner]
    # level 2 at the top of its range leaves no room for level 3: the contradiction names that
    # and a rogue band that starts at its low end has no end under it: the contradiction names that
    contradiction = {"level2_shortfall_k": "level3_shortfall_k", "rogue_on": "rogue_off"}
    named = contradiction.get(case.name, case.name)
    for end, changes in ((found[0], case.low_changes), (found[1], case.high_changes)):
        if changes is None:
            assert named in check(replace(case.owner(), **{case.name: end}))
        else:
            assert check(replace(case.owner(), **changes, **{case.name: end})) == []


@pytest.mark.parametrize("case", RANGE_CASES, ids=RANGE_IDS)
def test_just_outside_field_range_is_refused_and_only_the_field_is_named(case: RangeCase) -> None:
    """Negative: just below and just above the range the function gives — each other field at its
    default, so only the field's own range speaks."""
    found = field_range(case.owner, case.name)
    assert found is not None
    check = CHECKS[case.owner]
    for outside in (found[0] - 0.001, found[1] + 0.001):
        assert check(replace(case.owner(), **{case.name: outside})) == [case.name]


@pytest.mark.parametrize("owner", list(CHECKS), ids=lambda owner: owner.__name__)
def test_every_numeric_field_has_a_range_and_every_flag_has_none(owner: Owner) -> None:
    """A field a later change adds is judged here: a number gets a range, a flag gets None."""
    for field in dataclasses.fields(owner):
        found = field_range(owner, field.name)
        if isinstance(field.default, bool):
            assert found is None, field.name
        else:
            assert found is not None, field.name
            assert found[0] < found[1], field.name


@pytest.mark.parametrize(
    ("owner", "name"),
    [
        (ZoneParams, "lasting"),
        (ZoneParams, "partial_shortfall"),
        (ZoneParams, "nope"),
        (ZoneParams, ""),
        (ZoneParams, "Weight"),
        (ZoneParams, " weight"),
        (ZoneParams, "__class__"),
        (ZoneParams, "call_on"),  # a house field asked of the zone
        (HouseParams, "wait_s"),  # a zone field asked of the house
        (HouseParams, "stale_cycles"),
        (CheckParams, "persist_s"),
        (ReadingParams, "weight"),
    ],
    ids=lambda value: value.__name__ if isinstance(value, type) else repr(value),
)
def test_field_range_is_none_for_a_flag_an_unknown_name_or_a_name_of_another_class(
    owner: Owner, name: str
) -> None:
    """Negative: a flag, a made-up name, a name with the wrong case, a name of another class."""
    assert field_range(owner, name) is None


def test_the_names_two_classes_share_have_each_their_own_range() -> None:
    assert field_range(ZoneParams, "persist_s") == (0.0, 1800.0)
    assert field_range(HouseParams, "persist_s") == (0.0, 1800.0)


@pytest.mark.parametrize("name", ["power_on_w", "power_off_w"])
def test_field_range_of_the_power_pair_is_the_power_range(name: str) -> None:
    assert field_range(HouseParams, name) == POWER_RANGE_W


def test_the_power_range_is_the_one_the_house_check_applies() -> None:
    low, high = POWER_RANGE_W

    def errors(on: float, off: float) -> list[str]:
        return house_errors(replace(HouseParams(), power_on_w=on, power_off_w=off))

    # the ends are valid for the start (the stop may be the one named) …
    assert "power_on_w" not in errors(low, low)
    assert "power_on_w" not in errors(high, low)
    assert errors(high, high - 1.0) == []
    assert errors(3000.0, low) == []
    # … and just outside them is wrong, as before
    assert "power_on_w" in errors(low - 0.001, low)
    assert "power_on_w" in errors(high + 1.0, low)
    assert errors(3000.0, low - 0.001) == ["power_off_w"]
    assert errors(3000.0, high + 1.0) == ["power_off_w"]


@pytest.mark.parametrize(
    ("on", "off", "named"),
    [
        (1.0, 0.5, ["power_off_w"]),
        (1e6, 1.0, []),
        (0.999, 0.5, ["power_on_w", "power_off_w"]),
        (1e6 + 1.0, 1.0, ["power_on_w"]),
        (1e6 + 1.0, 1e6 + 1.0, ["power_on_w", "power_off_w"]),
    ],
    ids=["start-at-the-floor", "start-at-the-ceiling", "start-below", "start-above", "both-above"],
)
def test_the_power_range_behaviour_is_unchanged(on: float, off: float, named: list[str]) -> None:
    assert house_errors(replace(HouseParams(), power_on_w=on, power_off_w=off)) == named
