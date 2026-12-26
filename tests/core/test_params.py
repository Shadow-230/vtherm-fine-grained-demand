"""The parameters of a zone and of the house: cautious defaults, and every value checked.

Written from plan-0.1 items B and C (§6.1), not from the code. The defaults below are the values
the owner chose in D-35 (D7), after the simulator (P3), as changed by plan J (parts A, E, M): the
wait is 5 minutes, `demand_rule` is new, `reached_k` replaces `wait_off_k` and `partial_off_k`, and
the reading's settings are gone. `reached_k`, `wait_s`, `request_on` and `lasting` may still change
after a simulation: **this file's table is the only place that pins the defaults' numbers**; every
other test reads them from `core/params.py` or passes its own parameters.
"""

from __future__ import annotations

import dataclasses
import math
from collections.abc import Callable
from dataclasses import replace
from typing import Any

import pytest

from custom_components.vtherm_fine_grained_demand.core.params import (
    NO_SAFETY_DELAY_S,
    POWER_RANGE_W,
    PUMP_DOMAINS,
    CheckParams,
    HeatParams,
    HouseParams,
    ZoneParams,
    check_errors,
    field_range,
    heat_errors,
    house_errors,
    pump_entity_ok,
    zone_errors,
)

ZONE_FIELDS = (
    "weight",
    "demand_rule",
    "request_on",
    "request_off",
    "wait_on_k",
    "wait_s",
    "reached_k",
    "lasting",
    "lasting_on",
    "lasting_off",
    "partial_shortfall",
    "partial_on_k",
    "power_short_on_k",
    "power_short_off_k",
    "persist_s",
    "opening_s",
    "level2_shortfall_k",
    "level3_shortfall_k",
    "level_s",
    "level_release_k",
)
HOUSE_FIELDS = (
    "call_on",
    "call_off",
    "power_on_w",
    "power_off_w",
    "persist_s",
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
    "demand_rule": True,
    "request_on": 0.95,
    "request_off": 0.50,
    "wait_on_k": 0.2,
    "wait_s": 300.0,
    "reached_k": 0.05,
    "lasting": False,
    "lasting_on": 0.30,
    "lasting_off": 0.20,
    "partial_shortfall": True,
    "partial_on_k": 0.15,
    "power_short_on_k": 0.1,
    "power_short_off_k": 0.0,
    "persist_s": 120.0,
    "opening_s": 180.0,
    "level2_shortfall_k": 2.0,
    "level3_shortfall_k": 3.0,
    "level_s": 120.0,
    "level_release_k": 0.3,
}
HOUSE_DEFAULTS: dict[str, Any] = {
    "call_on": 1.0,
    "call_off": 0.0,
    "power_on_w": None,
    "power_off_w": None,
    "persist_s": 180.0,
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

BOOL_FIELDS = ("demand_rule", "lasting", "partial_shortfall")
NUMBER_FIELDS = tuple(name for name in ZONE_FIELDS if name not in BOOL_FIELDS)

# field: (low, high, what else must change for the low end to be valid, the same for the high end).
# None: no valid zone has that value — a contradiction always names a field (§6.1's pairs: an
# "off" limit can never reach the top of its range, level 2 never 5 K, level 3 never 0.2 K).
Changes = dict[str, Any] | None
RANGES: dict[str, tuple[float, float, Changes, Changes]] = {
    "weight": (0.0, 3.0, {}, {}),
    # the default end is 0.5, the low end of the start: the end must go lower
    "request_on": (0.5, 1.0, {"request_off": 0.4}, {}),
    "request_off": (0.0, 0.5, {}, {}),
    "wait_on_k": (0.2, 2.0, {}, {"level2_shortfall_k": 2.0, "level3_shortfall_k": 3.0}),
    "wait_s": (300.0, 3600.0, {}, {}),
    # the shared end stands under both starts: at the top of its range they must be higher
    "reached_k": (0.0, 0.5, {}, {"wait_on_k": 0.6, "partial_on_k": 0.6}),
    "lasting_on": (0.05, 0.9, {"lasting_off": 0.0}, {}),
    "lasting_off": (0.0, 0.5, {}, {"lasting_on": 0.9}),
    "partial_on_k": (0.1, 2.0, {}, {}),
    "power_short_on_k": (0.0, 2.0, {"power_short_off_k": -0.1}, {}),
    "power_short_off_k": (-0.5, 2.0, {}, None),
    "persist_s": (0.0, 1800.0, {}, {}),
    "opening_s": (0.0, 600.0, {}, {}),
    "level2_shortfall_k": (
        0.2,
        5.0,
        {"level_release_k": 0.1, "wait_on_k": 0.2},
        None,
    ),
    "level3_shortfall_k": (0.2, 5.0, None, {}),
    "level_s": (0.0, 3600.0, {}, {}),
    "level_release_k": (0.0, 2.0, {}, {"level2_shortfall_k": 3.0, "level3_shortfall_k": 4.0}),
}


def test_the_defaults_are_valid() -> None:
    assert zone_errors(ZoneParams()) == []
    assert house_errors(HouseParams()) == []
    assert check_errors(CheckParams()) == []


def test_the_defaults_are_the_owners_values() -> None:
    """D-35: the values the owner chose after the simulator's runs (P3) and the literature, every
    field of the three classes; the two starts by temperature (0.2 K, 0.15 K) and the demand's end
    (0.50) after the runs with VT's own regulators (2026-12-26)."""
    assert dataclasses.asdict(ZoneParams()) == ZONE_DEFAULTS
    assert dataclasses.asdict(HouseParams()) == HOUSE_DEFAULTS
    assert dataclasses.asdict(CheckParams()) == CHECK_DEFAULTS


def test_the_chosen_defaults_keep_every_pair_ordered() -> None:
    """D-35's values: each "off" limit under its "on" one, grade 3 over grade 2 over the release,
    the wait no further below than grade 2, the persistence and the opening inside their ranges —
    and no field of the three classes named by the checks."""
    zone = ZoneParams()
    assert zone.request_off < zone.request_on
    assert zone.reached_k < zone.wait_on_k <= zone.level2_shortfall_k
    assert zone.lasting_off < zone.lasting_on
    assert zone.reached_k < zone.partial_on_k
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
    assert len(ZONE_FIELDS) == 20  # J: demand_rule and reached_k in, the two other ends out
    assert len(HOUSE_FIELDS) == 5  # G: no start delay
    assert len(CHECK_FIELDS) == 7  # D-29: the reset request's start and end


def test_the_renamed_fields_have_no_alias() -> None:
    """``ignores`` and ``wait_shortfall_k`` are gone — nothing reads them under the old name."""
    with pytest.raises(TypeError):
        ZoneParams(**{"wait_shortfall_k": 0.5})
    with pytest.raises(TypeError):
        HouseParams(**{"ignores": 0.0})
    assert not hasattr(ZoneParams(), "wait_shortfall_k")
    assert not hasattr(HouseParams(), "ignores")


@pytest.mark.parametrize("name", ["wait_off_k", "partial_off_k"])
def test_the_two_old_ends_are_gone_with_no_alias(name: str) -> None:
    """M.1: one shared end, ``reached_k``, replaces both; nothing reads them under the old names."""
    with pytest.raises(TypeError):
        ZoneParams(**{name: 0.1})
    assert not hasattr(ZoneParams(), name)
    assert field_range(ZoneParams, name) is None


def test_the_reading_params_are_gone() -> None:
    """J: the reading's three settings (and their check) are no longer parameters; the one value
    left, VT's own default delay, is a constant of ``params``."""
    from custom_components.vtherm_fine_grained_demand.core import params

    assert not hasattr(params, "ReadingParams")
    assert not hasattr(params, "reading_errors")
    assert NO_SAFETY_DELAY_S == 3600.0  # VT's own default, 60 min (plan E)
    assert isinstance(NO_SAFETY_DELAY_S, float)


def test_the_wait_is_five_minutes_and_not_shorter() -> None:
    """Plan J: the default wait is 300 s, and 300 s is also the shortest the check allows."""
    assert ZoneParams().wait_s == 300.0
    assert zone_errors(replace(ZoneParams(), wait_s=300.0)) == []
    assert zone_errors(replace(ZoneParams(), wait_s=299.0)) == ["wait_s"]


def test_demand_rule_is_a_zone_flag_on_by_default() -> None:
    assert ZoneParams().demand_rule is True
    assert field_range(ZoneParams, "demand_rule") is None
    assert zone_errors(replace(ZoneParams(), demand_rule=False)) == []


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
    """The boiler's run times are the boiler's or its controller's: no parameter, no alias."""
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
    assert len(NUMBER_FIELDS) == 17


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
        # the one shared end (M.1): under the wait's start and under the partial start, each
        # judged alone (the other start put out of the way), the end itself named
        ({"wait_on_k": 0.4, "partial_on_k": 0.6, "reached_k": 0.4}, ["reached_k"]),
        ({"wait_on_k": 0.4, "partial_on_k": 0.6, "reached_k": 0.5}, ["reached_k"]),
        ({"wait_on_k": 0.6, "partial_on_k": 0.4, "reached_k": 0.4}, ["reached_k"]),
        ({"wait_on_k": 0.6, "partial_on_k": 0.4, "reached_k": 0.5}, ["reached_k"]),
        ({"wait_on_k": 0.4, "partial_on_k": 0.6, "reached_k": 0.39}, []),
        ({"wait_on_k": 0.6, "partial_on_k": 0.4, "reached_k": 0.39}, []),
        # over both starts: named once, not twice
        ({"wait_on_k": 0.2, "partial_on_k": 0.1, "reached_k": 0.3}, ["reached_k"]),
        # 0 is the exact setpoint: valid under any start
        ({"reached_k": 0.0}, []),
        ({"lasting_on": 0.1, "lasting_off": 0.1}, ["lasting_off"]),
        ({"lasting_on": 0.1, "lasting_off": 0.2}, ["lasting_off"]),
        # the end is held under the partial start even with the partial rule off
        ({"partial_shortfall": False, "partial_on_k": 0.2, "reached_k": 0.2}, ["reached_k"]),
        ({"partial_shortfall": False, "partial_on_k": 0.2, "reached_k": 0.3}, ["reached_k"]),
        ({"partial_shortfall": False, "partial_on_k": 0.2, "reached_k": 0.19}, []),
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


def test_all_the_contradictions_at_once_name_each_field_in_order() -> None:
    params = replace(
        ZoneParams(),
        request_on=0.5,
        request_off=0.5,
        wait_on_k=1.5,
        reached_k=0.2,
        lasting_on=0.2,
        lasting_off=0.2,
        partial_on_k=0.2,
        power_short_on_k=0.2,
        power_short_off_k=0.2,
        level2_shortfall_k=1.0,
        level3_shortfall_k=1.0,
        level_release_k=1.0,
    )
    assert zone_errors(params) == [
        "request_off",
        "wait_on_k",
        "reached_k",
        "lasting_off",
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
        ({"reached_k": -1.0, "wait_on_k": 0.5}, ["reached_k"]),
        ({"reached_k": 0.51, "wait_on_k": 0.4}, ["reached_k"]),
        ({"reached_k": math.nan, "wait_on_k": 0.4}, ["reached_k"]),
        ({"reached_k": 0.4, "partial_on_k": 0.6, "wait_on_k": 0.1}, ["wait_on_k"]),
        ({"wait_on_k": 3.0}, ["wait_on_k"]),
        ({"lasting_on": 0.01, "lasting_off": 0.1}, ["lasting_on"]),
        ({"partial_on_k": 0.05, "reached_k": 0.1}, ["partial_on_k"]),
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
    )
    assert house_errors(params) == list(HOUSE_FIELDS)


def test_everything_wrong_in_the_house_as_text_names_each_field_once() -> None:
    params = HouseParams(**dict.fromkeys(HOUSE_FIELDS, "wrong"))
    assert house_errors(params) == list(HOUSE_FIELDS)


def test_the_house_check_follows_the_house_order_not_the_zone_order() -> None:
    """``persist_s`` is in both classes: in the house's list it stands after the power pair."""
    params = replace(HouseParams(), persist_s=-1.0, call_off=-1.0)
    assert house_errors(params) == ["call_off", "persist_s"]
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


# --- G: the start-up gate's settings are gone ----------------------------------------------------


def test_the_start_up_gates_settings_are_gone() -> None:
    """G removes the gate and the settling: neither a zone's settle cap nor the house's start delay
    is a parameter any longer, and nothing accepts them under the old name."""
    assert "settle_max_s" not in {f.name for f in dataclasses.fields(ZoneParams)}
    assert "start_delay_s" not in {f.name for f in dataclasses.fields(HouseParams)}
    assert not hasattr(ZoneParams(), "settle_max_s")
    assert not hasattr(HouseParams(), "start_delay_s")
    with pytest.raises(TypeError):
        ZoneParams(**{"settle_max_s": 600.0})
    with pytest.raises(TypeError):
        HouseParams(**{"start_delay_s": 600.0})
    assert "settle_max_s" not in dataclasses.asdict(ZoneParams())
    assert "start_delay_s" not in dataclasses.asdict(HouseParams())


@pytest.mark.parametrize(
    "value", [-0.001, 1800.001, math.nan, math.inf, "180", True, None, [], 10**400], ids=repr
)
def test_the_house_persistence_stays_for_the_power_criterion_and_is_checked(value: Any) -> None:
    """The house's ``persist_s`` is still a field and still range-checked (the power criterion's
    hold); only the gate's other field went. Negative: a wrong one is named alone."""
    assert house_errors(replace(HouseParams(), persist_s=value)) == ["persist_s"]


@pytest.mark.parametrize("value", [0.0, 0, 180.0, 1800.0, 1800])
def test_the_house_persistence_accepts_its_range(value: float) -> None:
    assert house_errors(replace(HouseParams(), persist_s=value)) == []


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


# --- E2 (plan-0.1-e2 §6.1, §8.1): the ranges the checks apply, for the options' forms -------------

Owner = type[ZoneParams] | type[HouseParams] | type[CheckParams]

HOUSE_RANGES: dict[str, tuple[float, float]] = {
    "call_on": (1.0, 6.0),
    "call_off": (0.0, 5.5),
    "persist_s": (0.0, 1800.0),
}
# What else must change for an end to be valid (the "off" call limit is below the "on" one).
HOUSE_ENDS: dict[str, tuple[Changes, Changes]] = {
    "call_on": ({}, {}),
    "call_off": ({}, {"call_on": 6.0}),
    "persist_s": ({}, {}),
}
CHECKS: dict[Owner, Callable[[Any], list[str]]] = {
    ZoneParams: zone_errors,
    HouseParams: house_errors,
    CheckParams: check_errors,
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
        (ZoneParams, "demand_rule"),
        (ZoneParams, "lasting"),
        (ZoneParams, "partial_shortfall"),
        (ZoneParams, "nope"),
        (ZoneParams, ""),
        (ZoneParams, "Weight"),
        (ZoneParams, " weight"),
        (ZoneParams, "__class__"),
        (ZoneParams, "call_on"),  # a house field asked of the zone
        (HouseParams, "wait_s"),  # a zone field asked of the house
        (HouseParams, "reached_k"),
        (CheckParams, "persist_s"),
        (CheckParams, "reached_k"),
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


# --- the heat sensor's two settings (plan K §6.1) ---------------------------------------------

HEAT_FIELDS = ("overrun_s", "pump_entity_id")
HEAT_DEFAULTS: dict[str, Any] = {
    "overrun_s": 300.0,
    "pump_entity_id": None,
}  # the owner's rule: 5 min


def test_the_heat_defaults_are_the_owners_rule_and_valid() -> None:
    """Plan K: 5 minutes of overrun, no pump (the minutes count). This is the one place that pins
    the number; every other test reads it from ``HeatParams``."""
    assert dataclasses.asdict(HeatParams()) == HEAT_DEFAULTS
    assert tuple(field.name for field in dataclasses.fields(HeatParams)) == HEAT_FIELDS
    assert heat_errors(HeatParams()) == []


def test_the_heat_params_are_frozen_and_take_no_other_field() -> None:
    with pytest.raises(dataclasses.FrozenInstanceError):
        HeatParams().overrun_s = 1.0  # type: ignore[misc]
    with pytest.raises(TypeError):
        HeatParams(**{"pump": "switch.x"})
    assert not hasattr(HeatParams(), "pump")


def test_the_pump_domains_are_the_three_that_are_on_or_off() -> None:
    assert PUMP_DOMAINS == ("binary_sensor", "input_boolean", "switch")


def test_the_overruns_range_is_zero_to_an_hour_and_the_pump_has_none() -> None:
    assert field_range(HeatParams, "overrun_s") == (0.0, 3600.0)
    assert field_range(HeatParams, "pump_entity_id") is None
    assert field_range(HeatParams, "nothing") is None


@pytest.mark.parametrize("value", [0.0, 60.0, 300.0, 3600.0, 0, 3600, 1.5], ids=repr)
def test_an_overrun_inside_the_range_is_valid(value: float) -> None:
    assert heat_errors(HeatParams(overrun_s=value)) == []


@pytest.mark.parametrize(
    "value",
    [
        -0.001,
        3600.001,
        -1.0,
        3601.0,
        math.nan,
        math.inf,
        -math.inf,
        "300",
        True,
        False,
        None,
        [],
        b"300",
        10**400,
        -(10**400),
    ],
    ids=[
        "just-below",
        "just-above",
        "minus-1",
        "3601",
        "nan",
        "inf",
        "minus-inf",
        "text",
        "true",
        "false",
        "none",
        "list",
        "bytes",
        "huge-int",
        "minus-huge-int",
    ],
)
def test_a_wrong_overrun_is_named_alone_and_nothing_crashes(value: Any) -> None:
    assert heat_errors(HeatParams(overrun_s=value)) == ["overrun_s"]


VALID_PUMPS = [
    "binary_sensor.boiler_pump",
    "input_boolean.pump",
    "switch.pump_2",
    "switch.1",
    "binary_sensor.a_b_c",
    "input_boolean.x9",
]
WRONG_PUMPS: list[tuple[str, Any]] = [
    ("other-domain-sensor", "sensor.x"),
    ("other-domain-climate", "climate.x"),
    ("no-object", "binary_sensor."),
    ("no-domain", ".x"),
    ("no-dot", "binary_sensor"),
    ("empty", ""),
    ("uuid", "0a1b2c3d4e5f60718293a4b5c6d7e8f9"),
    ("upper-case", "switch.Pump"),
    ("upper-domain", "Switch.pump"),
    ("leading-underscore", "switch._pump"),
    ("trailing-underscore", "switch.pump_"),
    ("double-underscore", "switch.pu__mp"),
    ("dash", "switch.pu-mp"),
    ("space-inside", "switch.pu mp"),
    ("leading-space", " switch.pump"),
    ("trailing-space", "switch.pump "),
    ("trailing-newline", "switch.pump\n"),
    ("non-ascii", "switch.pompa_é"),
    ("two-ids-space", "switch.a switch.b"),
    ("two-ids-comma", "switch.a,switch.b"),
    ("two-dots", "switch.a.b"),
    ("a-list", ["switch.pump"]),
    ("a-tuple", ("switch.pump",)),
    ("a-number", 5),
    ("true", True),
    ("false", False),
    ("a-float", 1.5),
    ("nan", math.nan),
    ("bytes", b"switch.pump"),
    ("a-dict", {"entity_id": "switch.pump"}),
]


@pytest.mark.parametrize("value", VALID_PUMPS, ids=VALID_PUMPS)
def test_a_pump_of_each_domain_is_valid(value: str) -> None:
    assert pump_entity_ok(value) is True
    assert heat_errors(HeatParams(pump_entity_id=value)) == []


def test_each_pump_domain_has_a_valid_id() -> None:
    for domain in PUMP_DOMAINS:
        assert pump_entity_ok(f"{domain}.pump") is True


@pytest.mark.parametrize(
    "value", [item[1] for item in WRONG_PUMPS], ids=[item[0] for item in WRONG_PUMPS]
)
def test_a_wrong_pump_is_not_ok_and_is_named_alone(value: Any) -> None:
    assert pump_entity_ok(value) is False
    assert heat_errors(HeatParams(pump_entity_id=value)) == ["pump_entity_id"]


def test_no_pump_is_valid_for_the_params_though_it_is_no_entity_id() -> None:
    """None is the default: the minutes count. ``pump_entity_ok`` itself judges an id."""
    assert heat_errors(HeatParams(pump_entity_id=None)) == []
    assert pump_entity_ok(None) is False


def test_both_wrong_are_named_in_the_fields_order() -> None:
    assert heat_errors(HeatParams(overrun_s=-1.0, pump_entity_id="sensor.x")) == [
        "overrun_s",
        "pump_entity_id",
    ]
    assert heat_errors(HeatParams(overrun_s=60.0, pump_entity_id="sensor.x")) == ["pump_entity_id"]
    assert heat_errors(HeatParams(overrun_s=math.nan, pump_entity_id="switch.pump")) == [
        "overrun_s"
    ]


def test_the_heat_check_never_raises_on_anything() -> None:
    weird: list[Any] = [None, 1, "x", [], {}, math.nan, math.inf, 10**400, b"x", object()]
    for value in weird:
        for other in weird:
            assert isinstance(heat_errors(HeatParams(overrun_s=value, pump_entity_id=other)), list)
        assert isinstance(pump_entity_ok(value), bool)


def test_the_heat_settings_leave_the_other_classes_alone() -> None:
    for name in HEAT_FIELDS:
        assert not hasattr(ZoneParams(), name)
        assert not hasattr(HouseParams(), name)
        assert not hasattr(CheckParams(), name)
        with pytest.raises(TypeError):
            HouseParams(**{name: HEAT_DEFAULTS[name]})
