"""The parameters: cautious defaults, every value checked, and what is counted from them: the zones'
weights by their power, the least value that counts, a zone's own limit by temperature and, by
power, the request and the watts from which it calls alone.

Written from the rule, not from the code. **This file's tables are the only place that pins the
defaults' numbers**; every other test reads them from ``core/params.py`` or passes its own.
"""

from __future__ import annotations

import dataclasses
import math
from collections.abc import Callable
from dataclasses import replace
from typing import Any

import pytest

from custom_components.vtherm_zone_boiler_demand.core import params as params_module
from custom_components.vtherm_zone_boiler_demand.core.params import (
    LEAST_POWER_W,
    NO_SAFETY_DELAY_S,
    OWN_RANGE,
    PUMP_DOMAINS,
    CheckParams,
    HeatParams,
    HouseParams,
    Keep,
    Way,
    ZoneParams,
    ZoneSettings,
    calls_alone_from,
    check_errors,
    field_range,
    heat_errors,
    house_errors,
    least_value,
    own_limit,
    own_limit_w,
    pump_entity_ok,
    usable_threshold,
    weights,
    zone_errors,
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

ZONE_DEFAULTS: dict[str, Any] = {"persist_s": 120.0, "opening_s": 180.0}
HOUSE_DEFAULTS: dict[str, Any] = {
    "limit_k": 0.1,
    "end_k": 0.1,
    "end_pct": 0.05,
    "lasts_s": 0.0,
    "least_k": 0.05,
    "apart_k": 0.1,
    "least_over_end": 0.02,
    "weight_min": 0.5,
    "weight_max": 2.0,
    "break_s": 120.0,
}
SETTINGS_DEFAULTS: dict[str, Any] = {
    "way": None,  # nobody has chosen: the zone has no say
    "may_call": True,
    "own": None,
    "keep": Keep.WHILE_COLD,
}
CHECK_DEFAULTS: dict[str, Any] = {
    "rogue_share": 0.7,
    "rogue_hold_s": 3600.0,
    "rogue_min_run_s": 144000.0,
    "rogue_reset_run_s": 1440000.0,
    "rogue_on": 0.95,  # G36's reset request: the zone's valve over 95 % ...
    "rogue_off": 0.85,  # ... held until it is under 85 %
    "never_s": 7200.0,
}

# The numbers that can be set (a zone's comes from VT, the house's from the settings); every other
# number of the two classes is fixed and has no range.
ZONE_RANGES: dict[str, tuple[float, float]] = {"opening_s": (0.0, 600.0)}
HOUSE_RANGES: dict[str, tuple[float, float]] = {
    "limit_k": (0.0, 2.0),
    "end_k": (0.0, 0.5),
    "lasts_s": (0.0, 3600.0),
}
FIXED = {
    ZoneParams: ("persist_s",),
    HouseParams: (
        "end_pct",
        "least_k",
        "apart_k",
        "least_over_end",
        "weight_min",
        "weight_max",
        "break_s",
    ),
}
Changes = dict[str, Any] | None


def test_the_defaults_are_valid() -> None:
    assert zone_errors(ZoneParams()) == []
    assert house_errors(HouseParams()) == []
    assert check_errors(CheckParams()) == []


def test_the_defaults_are_the_chosen_values() -> None:
    assert dataclasses.asdict(ZoneParams()) == ZONE_DEFAULTS
    assert dataclasses.asdict(HouseParams()) == HOUSE_DEFAULTS
    assert dataclasses.asdict(ZoneSettings()) == SETTINGS_DEFAULTS
    assert dataclasses.asdict(CheckParams()) == CHECK_DEFAULTS
    assert LEAST_POWER_W == 20.0
    assert NO_SAFETY_DELAY_S == 3600.0  # VT's own default, 60 min
    assert OWN_RANGE[Way.PERCENT] == (1.0, 1e7)  # watts
    assert OWN_RANGE[Way.TEMPERATURE] == (0.0, 2.0)


def test_the_end_by_power_is_no_setting() -> None:
    assert field_range(HouseParams, "end_pct") is None
    assert HouseParams().end_pct == 0.05
    assert not hasattr(params_module, "OWN_PCT_SUGGESTED")


def test_the_home_has_no_limit_by_per_cent() -> None:
    """The measure by per cent is VT's own power threshold: no number of the plugin's stands
    beside it."""
    assert not hasattr(HouseParams(), "limit_pct")
    assert field_range(HouseParams, "limit_pct") is None


def test_the_names_of_the_choices() -> None:
    assert [way.value for way in Way] == ["temperature", "percent"]
    assert [keep.value for keep in Keep] == ["while_cold", "never"]


@pytest.mark.parametrize("name", CHECK_FIELDS)
def test_the_flags_settings_are_not_the_houses(name: str) -> None:
    """The seven settings of the flags live in ``CheckParams``; ``HouseParams`` has none of them,
    and a wrong one cannot stop a decision."""
    with pytest.raises(TypeError):
        HouseParams(**{name: CHECK_DEFAULTS[name]})
    assert not hasattr(HouseParams(), name)
    assert hasattr(CheckParams(), name)
    with pytest.raises(TypeError):
        CheckParams(**{"limit_k": 0.1})


def test_the_check_params_have_no_neighbours_fields() -> None:
    for name in (*HOUSE_DEFAULTS, *ZONE_DEFAULTS, *SETTINGS_DEFAULTS):
        assert not hasattr(CheckParams(), name)


def test_the_house_has_no_boiler_timer() -> None:
    """How long the boiler burns and rests is the boiler's or its controller's: no parameter."""
    for name in ("off_debounce_s", "min_burn_s", "min_off_s"):
        with pytest.raises(TypeError):
            HouseParams(**{name: 60.0})
        with pytest.raises(TypeError):
            ZoneParams(**{name: 60.0})


def test_the_parameters_are_frozen() -> None:
    with pytest.raises(dataclasses.FrozenInstanceError):
        ZoneParams().opening_s = 2.0  # type: ignore[misc]
    with pytest.raises(dataclasses.FrozenInstanceError):
        HouseParams().limit_k = 2.0  # type: ignore[misc]
    with pytest.raises(dataclasses.FrozenInstanceError):
        ZoneSettings().may_call = False  # type: ignore[misc]
    with pytest.raises(dataclasses.FrozenInstanceError):
        CheckParams().never_s = 1.0  # type: ignore[misc]


# --- the numbers that can be set ---------------------------------------------------------------


def _wrong_values(limits: tuple[float, float]) -> list[Any]:
    low, high = limits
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


@pytest.mark.parametrize("value", _wrong_values(ZONE_RANGES["opening_s"]), ids=repr)
def test_a_wrong_valve_time_is_named(value: Any) -> None:
    """Negative: just outside the range, NaN, infinity, text, a bool, nothing, a list."""
    assert zone_errors(replace(ZoneParams(), opening_s=value)) == ["opening_s"]


@pytest.mark.parametrize("value", [0.0, 0, 60, 180.0, 600.0, 600])
def test_a_valve_time_inside_vts_range_is_valid(value: float) -> None:
    assert zone_errors(replace(ZoneParams(), opening_s=value)) == []


@pytest.mark.parametrize(
    ("field", "value"),
    [(field, value) for field, limits in HOUSE_RANGES.items() for value in _wrong_values(limits)],
    ids=repr,
)
def test_wrong_house_numbers_are_named(field: str, value: Any) -> None:
    """Negative: each number of the house alone; only the field is named, nothing raises."""
    assert house_errors(replace(HouseParams(), **{field: value})) == [field]


@pytest.mark.parametrize("field", HOUSE_RANGES)
def test_the_ends_of_a_house_range_are_valid(field: str) -> None:
    for end in HOUSE_RANGES[field]:
        assert house_errors(replace(HouseParams(), **{field: end})) == []
    assert house_errors(replace(HouseParams(), **{field: 0})) == []


def test_wrong_house_numbers_are_each_named_once_in_the_fields_order() -> None:
    wrong = replace(HouseParams(), **dict.fromkeys(HOUSE_RANGES, "wrong"))
    order = [field.name for field in dataclasses.fields(HouseParams) if field.name in HOUSE_RANGES]
    assert house_errors(wrong) == order
    two = replace(HouseParams(), lasts_s=-1.0, limit_k=math.nan)
    assert house_errors(two) == [name for name in order if name in ("lasts_s", "limit_k")]


def test_a_start_near_the_end_is_no_error() -> None:
    """The rule itself holds the start and the end apart (``least_value``, ``own_limit``)."""
    assert house_errors(HouseParams(limit_k=0.0, end_k=0.0)) == []


def test_the_checks_do_not_change_their_input() -> None:
    zone, house = ZoneParams(opening_s=-1.0), HouseParams(limit_k=-1.0)
    checks = CheckParams(rogue_share=0.0)
    zone_errors(zone)
    house_errors(house)
    check_errors(checks)
    assert zone == ZoneParams(opening_s=-1.0)
    assert house == HouseParams(limit_k=-1.0)
    assert checks == CheckParams(rogue_share=0.0)


# --- the zones' weights, by their power ---------------------------------------------------------


@pytest.mark.parametrize(
    ("powers", "expected"),
    [
        ({}, {}),
        ({"a": 2000.0, "b": 1000.0, "c": 500.0}, {"a": 2.0, "b": 1.0, "c": 0.5}),
        # an even count: the mean of the two in the middle, not either of them
        ({"a": 500.0, "b": 2000.0}, {"a": 0.5, "b": 1.6}),
        (
            {"a": 1000.0, "b": 1000.0, "c": 3000.0, "d": 3000.0},
            {"a": 0.5, "b": 0.5, "c": 1.5, "d": 1.5},
        ),
        # held between a half and two
        ({"a": 100.0, "b": 1000.0, "c": 9000.0}, {"a": 0.5, "b": 1.0, "c": 2.0}),
        ({"a": 350}, {"a": 1.0}),
        ({"a": 800.0, "b": 800, "c": 800.0}, {"a": 1.0, "b": 1.0, "c": 1.0}),
        # 20 W is a power
        ({"a": 20.0, "b": 40.0, "c": 80.0}, {"a": 0.5, "b": 1.0, "c": 2.0}),
        # and so is 10 MW
        ({"a": 1e7, "b": 8e6, "c": 4e6}, {"a": 1.25, "b": 1.0, "c": 0.5}),
    ],
    ids=["none", "three", "two", "four", "held", "one", "alike", "from-20-w", "to-10-mw"],
)
def test_weights(powers: dict[str, Any], expected: dict[str, float]) -> None:
    assert weights(powers) == pytest.approx(expected)


@pytest.mark.parametrize(
    "power",
    [
        *[19.9, 1, 1.0, 0, -1000.0, 10000001.0, 1e308, math.nan, math.inf, -math.inf],
        *["1000", True, None, [], 10**400],
    ],
    ids=repr,
)
def test_a_zone_without_a_power_weighs_one_and_is_no_part_of_the_median(power: Any) -> None:
    found = weights({"a": 2000.0, "odd": power, "b": 1000.0, "c": 500.0})
    assert found == pytest.approx({"a": 2.0, "odd": 1.0, "b": 1.0, "c": 0.5})
    assert weights({"odd": power}) == {"odd": 1.0}
    assert weights({"odd": power, "a": 700.0}) == {"odd": 1.0, "a": 1.0}
    assert weights({"odd": power, "too": power}) == {"odd": 1.0, "too": 1.0}


def test_the_weights_leave_the_powers_as_they_were() -> None:
    powers = {"a": 2000.0, "b": None, "c": 500.0}
    weights(powers)
    assert powers == {"a": 2000.0, "b": None, "c": 500.0}


# --- the least value that counts, and a zone's own limit -----------------------------------------


@pytest.mark.parametrize(
    ("way", "end", "least"),
    [
        (Way.TEMPERATURE, 0.0, 0.1),
        (Way.TEMPERATURE, 0.03, 0.07),
        (Way.TEMPERATURE, 0.05, 0.05),
        (Way.TEMPERATURE, 0.1, 0.05),
        (Way.TEMPERATURE, 0.5, 0.05),
        (Way.PERCENT, 0.0, 0.02),
        (Way.PERCENT, 0.05, 0.07),
        (Way.PERCENT, 0.1, 0.12),
        (Way.PERCENT, 0.5, 0.52),
    ],
)
def test_least_value(way: Way, end: float, least: float) -> None:
    """At least 0.05 °C, and 0.1 °C from the end; by per cent, 2 points above the end."""
    field = "end_k" if way is Way.TEMPERATURE else "end_pct"
    assert least_value(replace(HouseParams(), **{field: end}), way) == pytest.approx(least)


def test_the_least_value_of_a_way_knows_nothing_of_the_other_ways_end() -> None:
    house = HouseParams(end_k=0.0, end_pct=0.5)
    assert least_value(replace(house, end_pct=0.05), Way.TEMPERATURE) == pytest.approx(0.1)
    assert least_value(replace(house, end_k=0.5), Way.PERCENT) == pytest.approx(0.52)


HOME = HouseParams(limit_k=0.1, end_k=0.1, end_pct=0.05)
A = ZoneSettings(way=Way.TEMPERATURE)
B = ZoneSettings(way=Way.PERCENT)


@pytest.mark.parametrize(
    ("house", "zone", "weight", "own"),
    [
        # by itself: the home's limit by its weight
        (HOME, A, 2.0, 0.05),
        (HOME, A, 1.0, 0.1),
        (HOME, A, 0.5, 0.2),
        # written in: that number, whatever the weight
        (HOME, replace(A, own=0.5), 2.0, 0.5),
        (HOME, replace(A, own=0.5), 0.5, 0.5),
        (HOME, replace(A, own=2), 1.0, 2.0),
        # …also where it may not call alone
        (HOME, replace(A, own=0.5, may_call=False), 1.0, 0.5),
        # never over what can be written in
        (replace(HOME, limit_k=2.0), A, 0.5, 2.0),
        (replace(HOME, limit_k=1.2), A, 0.5, 2.0),
        # never under the least value that counts
        (replace(HOME, limit_k=0.0), A, 1.0, 0.05),
        (replace(HOME, limit_k=0.0, end_k=0.0), A, 1.0, 0.1),
        (replace(HOME, end_k=0.0), A, 2.0, 0.1),
        (HOME, replace(A, own=0), 1.0, 0.05),
        (HOME, replace(A, own=0.02), 1.0, 0.05),
        (replace(HOME, end_k=0.0), replace(A, own=0.06), 1.0, 0.1),
    ],
)
def test_own_limit_by_temperature(
    house: HouseParams, zone: ZoneSettings, weight: float, own: float
) -> None:
    assert own_limit(house, zone, weight) == pytest.approx(own)


WRONG_OWN = [math.nan, math.inf, -math.inf, "0.5", True, False, [], 10**400, -0.01]


@pytest.mark.parametrize("own", [*WRONG_OWN, 2.01, 15], ids=repr)
def test_a_wrong_written_shortage_is_the_homes_limit(own: Any) -> None:
    assert own_limit(HOME, replace(A, own=own), 0.5) == pytest.approx(0.2)


def test_by_temperature_the_start_and_the_end_always_stay_apart() -> None:
    """Over every setting's whole range: the own limit is 0.1 °C from the end, never under the
    least value and never over what can be written in."""
    for weight in (0.5, 1.0, 1.7, 2.0):
        for limit in (0.0, 0.01, 0.05, 0.1, 0.7, 2.0):
            for end in (0.0, 0.03, 0.1, 0.5):
                house = replace(HOME, limit_k=limit, end_k=end)
                for zone in (A, replace(A, own=limit)):
                    own = own_limit(house, zone, weight)
                    assert least_value(house, Way.TEMPERATURE) <= own <= 2.0
                    assert own + end >= 0.1 - 1e-9


# --- by per cent: VT's power threshold, and the request from which a zone calls alone -------------


@pytest.mark.parametrize(
    ("value", "watts"),
    [(350.0, 350.0), (350, 350.0), (0.1, 0.1), (1, 1.0), (1e7, 1e7), (1e12, 1e12)],
)
def test_a_threshold_is_any_finite_number_over_0(value: object, watts: float) -> None:
    assert usable_threshold(value) == watts


@pytest.mark.parametrize(
    "value",
    [
        *[0, 0.0, -0.0, -1, -350.0, math.nan, math.inf, -math.inf, 10**400],
        *["350", "", "unavailable", True, False, None, [350.0], {}],
    ],
    ids=repr,
)
def test_0_is_no_threshold_and_neither_is_anything_that_is_no_number(value: object) -> None:
    assert usable_threshold(value) is None


@pytest.mark.parametrize(
    ("zone", "power_w", "threshold_w", "alone_from"),
    [
        # by itself: the request at which its own watts reach VT's threshold
        (B, 1000.0, 350.0, 0.35),
        (B, 2000.0, 350.0, 0.175),
        (B, 350.0, 350.0, 1.0),
        # it never does by itself: over all it can ask for
        (B, 300.0, 350.0, 350.0 / 300.0),
        (B, 100.0, 3500.0, 35.0),
        # never under the least request that counts
        (B, 10000.0, 350.0, 0.07),
        # nothing to work it out from
        (B, None, 350.0, None),
        (B, 1000.0, None, None),
        (B, 1000.0, 0.0, None),
        (B, None, None, None),
        # watts written in, as a share of its power: the smaller of that and the threshold's
        (replace(B, own=200.0), 1000.0, 350.0, 0.2),
        (replace(B, own=600.0), 1000.0, 350.0, 0.35),
        (replace(B, own=200.0), 300.0, 350.0, 200.0 / 300.0),
        (replace(B, own=300), 300.0, 350.0, 1.0),
        # …and alone where there is no threshold
        (replace(B, own=200.0), 1000.0, None, 0.2),
        (replace(B, own=200.0), 1000.0, 0.0, 0.2),
        # more than its power: it acts from all of its power
        (replace(B, own=1200.0), 1000.0, None, 1.0),
        (replace(B, own=1e7), 1000.0, None, 1.0),
        # less than the least request: from the least one
        (replace(B, own=10.0), 1000.0, None, 0.07),
        (replace(B, own=1.0), 1000.0, 350.0, 0.07),
        # without its power the watts are no request
        (replace(B, own=200.0), None, 350.0, None),
        (replace(B, own=200.0), 10.0, None, None),
    ],
)
def test_the_request_from_which_a_zone_calls_alone(
    zone: ZoneSettings, power_w: float | None, threshold_w: float | None, alone_from: float | None
) -> None:
    found = calls_alone_from(HOME, zone, power_w, threshold_w)
    assert found == (None if alone_from is None else pytest.approx(alone_from))


@pytest.mark.parametrize(
    ("zone", "power_w", "threshold_w", "watts"),
    [
        (B, 1000.0, 350.0, 350.0),
        (B, 2000.0, 350.0, 350.0),
        (B, 350.0, 350.0, 350.0),
        (B, 10000.0, 350.0, 700.0),  # the least request: 7 % of 10 kW
        # it cannot start the boiler by itself
        (B, 300.0, 350.0, None),
        (B, None, 350.0, None),
        (B, 1000.0, None, None),
        (B, 1000.0, 0.0, None),
        (replace(B, own=200.0), None, 350.0, None),
        (replace(B, own=200.0), None, None, None),
        # written in
        (replace(B, own=200.0), 1000.0, 350.0, 200.0),
        (replace(B, own=600.0), 1000.0, 350.0, 350.0),
        (replace(B, own=200.0), 300.0, 350.0, 200.0),
        (replace(B, own=300.0), 300.0, 350.0, 300.0),
        (replace(B, own=200.0), 1000.0, None, 200.0),
        (replace(B, own=200.0), 1000.0, 0.0, 200.0),
        (replace(B, own=1200.0), 1000.0, None, 1000.0),
        (replace(B, own=10.0), 1000.0, None, 70.0),
        # a zone that never calls alone, whatever its power and what is written in
        (replace(B, may_call=False), 1000.0, 350.0, None),
        (replace(B, may_call=False, own=200.0), 1000.0, 350.0, None),
    ],
)
def test_the_watts_from_which_a_zone_calls_alone(
    zone: ZoneSettings, power_w: float | None, threshold_w: float | None, watts: float | None
) -> None:
    found = own_limit_w(HOME, zone, power_w, threshold_w)
    assert found == (None if watts is None else pytest.approx(watts))


NO_WATTS = [None, 0, 1.0, 19.9, -1000.0, 1e308, math.nan, math.inf, "1000", True, [], 10**400]


@pytest.mark.parametrize("power", NO_WATTS, ids=repr)
def test_without_a_usable_power_there_are_no_watts(power: object) -> None:
    for zone in (B, replace(B, own=200.0)):
        assert own_limit_w(HOME, zone, power, 350.0) is None


@pytest.mark.parametrize(
    "threshold", [None, 0, -350.0, math.nan, math.inf, "350", True, 10**400], ids=repr
)
def test_without_a_usable_threshold_only_the_watts_written_in_count(threshold: object) -> None:
    assert own_limit_w(HOME, B, 1000.0, threshold) is None
    assert own_limit_w(HOME, replace(B, own=200.0), 1000.0, threshold) == pytest.approx(200.0)


@pytest.mark.parametrize("own", [None, 200.0, 900.0], ids=repr)
@pytest.mark.parametrize(
    ("power_w", "threshold_w", "cold_from"),
    [
        (1000.0, 350.0, 0.35),
        (300.0, 350.0, 1.0),  # held to all of its power: else it would never be "still cold"
        (10000.0, 350.0, 0.07),
        (None, 350.0, 1.0),
        (1000.0, None, 1.0),
        (1000.0, 0.0, 1.0),
    ],
)
def test_the_request_at_which_a_zone_that_may_not_call_alone_is_still_cold(
    own: float | None, power_w: float | None, threshold_w: float | None, cold_from: float
) -> None:
    """Watts stored for it are ignored: their field is not on the page."""
    zone = replace(B, may_call=False, own=own)
    assert calls_alone_from(HOME, zone, power_w, threshold_w) == pytest.approx(cold_from)


@pytest.mark.parametrize(
    "own", [math.nan, math.inf, -math.inf, "200", True, False, [], 10**400, -200.0, 0, 0.9, 2e7]
)
def test_wrong_written_watts_are_none(own: Any) -> None:
    zone = replace(B, own=own)
    assert calls_alone_from(HOME, zone, 1000.0, 350.0) == pytest.approx(0.35)
    assert calls_alone_from(HOME, zone, 1000.0, None) is None
    assert own_limit_w(HOME, zone, 1000.0, None) is None


def test_by_power_the_start_by_itself_and_the_end_always_stay_apart() -> None:
    """Whatever VT's threshold, the zone's power and the watts written in: 2 points at least."""
    for threshold in (0.1, 35.0, 350.0, 1e6, None):
        for power in (20.0, 350.0, 1000.0, 1e7):
            for own in (None, 1.0, 350.0, 1e7):
                for may in (True, False):
                    zone = replace(B, may_call=may, own=own)
                    alone_from = calls_alone_from(HOME, zone, power, threshold)
                    if alone_from is not None:
                        assert alone_from >= least_value(HOME, Way.PERCENT) - 1e-9


# --- the flags' settings: their own class, their own check ----------------------------------------

# field: (low, high) of each number.
CHECK_RANGES: dict[str, tuple[float, float]] = {
    "rogue_share": (0.01, 1.0),
    "rogue_hold_s": (0.0, 86400.0),
    "rogue_min_run_s": (0.0, 3600000.0),
    "rogue_reset_run_s": (3600.0, 3600000.0),
    "rogue_on": (0.5, 1.0),
    "rogue_off": (0.5, 1.0),  # an end near 0 would hold the flag's request on any demand at all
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
    """Both the start and the end of the rogue band range 0.5 to 1.0."""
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


@pytest.mark.parametrize(
    ("on", "off", "errors"),
    [
        # the end of the band must be under its start: equal is wrong, one step under is valid
        (0.875, 0.875, ["rogue_off"]),
        (0.875, 0.9375, ["rogue_off"]),
        (0.875, 0.8125, []),
        (0.5, 0.5, ["rogue_off"]),
        (0.5, 0.4375, ["rogue_off"]),  # the end ranges 0.5 – 1.0 as well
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
    """The house's parameters hold none of the flags' settings, so a wrong setting of a flag is not
    a reason for the house to be wrong."""
    wrong = CheckParams(rogue_share=math.nan, never_s=0.0)
    assert check_errors(wrong) == ["rogue_share", "never_s"]
    assert house_errors(HouseParams()) == []


# --- the ranges the checks apply, for the settings' forms -----------------------------------------

Owner = type[ZoneParams] | type[HouseParams] | type[CheckParams]

CHECKS: dict[Owner, Callable[[Any], list[str]]] = {
    ZoneParams: zone_errors,
    HouseParams: house_errors,
    CheckParams: check_errors,
}


@dataclasses.dataclass(frozen=True)
class RangeCase:
    """One ranged field: its class, its name, the range it has, and what else must change for the
    low end and for the high end to be valid (None: no valid object has that end)."""

    owner: Owner
    name: str
    limits: tuple[float, float]
    low_changes: Changes
    high_changes: Changes


def _range_cases() -> list[RangeCase]:
    cases = [RangeCase(ZoneParams, n, limits, {}, {}) for n, limits in ZONE_RANGES.items()]
    cases += [RangeCase(HouseParams, n, limits, {}, {}) for n, limits in HOUSE_RANGES.items()]
    cases += [
        RangeCase(CheckParams, n, limits, *CHECK_ENDS[n]) for n, limits in CHECK_RANGES.items()
    ]
    return cases


RANGE_CASES = _range_cases()
RANGE_IDS = [f"{case.owner.__name__}.{case.name}" for case in RANGE_CASES]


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
    # a rogue band that starts at its low end has no end under it: the contradiction names that
    named = {"rogue_on": "rogue_off"}.get(case.name, case.name)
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
def test_every_number_that_can_be_set_has_a_range_and_a_fixed_one_has_none(owner: Owner) -> None:
    """A field a later change adds is judged here: it gets a range, or its place in ``FIXED``."""
    for field in dataclasses.fields(owner):
        found = field_range(owner, field.name)
        if field.name in FIXED.get(owner, ()):
            assert found is None, field.name
        else:
            assert found is not None, field.name
            assert found[0] < found[1], field.name


@pytest.mark.parametrize(
    ("owner", "name"),
    [
        (ZoneParams, "nope"),
        (ZoneParams, ""),
        (ZoneParams, "Opening_s"),
        (ZoneParams, " opening_s"),
        (ZoneParams, "__class__"),
        (ZoneParams, "limit_k"),  # a house field asked of the zone
        (HouseParams, "opening_s"),  # a zone field asked of the house
        (HouseParams, "persist_s"),
        (CheckParams, "persist_s"),
        (CheckParams, "end_k"),
    ],
    ids=lambda value: value.__name__ if isinstance(value, type) else repr(value),
)
def test_field_range_is_none_for_an_unknown_name_or_a_name_of_another_class(
    owner: Owner, name: str
) -> None:
    """Negative: a made-up name, a name with the wrong case, a name of another class."""
    assert field_range(owner, name) is None


# --- the heat sensor's two settings ---------------------------------------------------------------

HEAT_FIELDS = ("overrun_s", "pump_entity_id")
HEAT_DEFAULTS: dict[str, Any] = {"overrun_s": 300.0, "pump_entity_id": None}


def test_the_heat_defaults_are_the_chosen_values_and_valid() -> None:
    """5 minutes of overrun, no pump (the minutes count)."""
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
