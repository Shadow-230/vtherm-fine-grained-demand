"""The plugin's settings (``options.py``, pure): what the options store, what a page shows and what
is refused. Written from the plan, not from the code: positive and negative at every input boundary,
every default and range read from ``core/params.py`` at run time.
"""

from __future__ import annotations

import copy
import math
from typing import Any

import pytest

from custom_components.vtherm_zone_boiler_demand.core.params import (
    OWN_RANGE,
    HeatParams,
    HouseParams,
    Keep,
    Way,
    ZoneSettings,
    field_range,
)
from custom_components.vtherm_zone_boiler_demand.options import (
    CELSIUS,
    FAHRENHEIT,
    FIELDS,
    ZONE_FIELDS,
    Degrees,
    OptionField,
    Step,
    apply_form,
    apply_zone,
    clean_options,
    form_values,
    revision,
    settings_from_options,
    shown_fields,
    zone_settings,
)

HOUSE = HouseParams()
HEAT = HeatParams()
PUMP = "switch.pump"

HOME_DEFAULTS_SHOWN = {
    "limit_k": HOUSE.limit_k,
    "end_k": HOUSE.end_k,
    "limit_pct": round(HOUSE.limit_pct * 100, 6),
    "end_pct": round(HOUSE.end_pct * 100, 6),
    "lasts_min": round(HOUSE.lasts_s / 60, 6),
    "overrun_by": "minutes",
    "overrun_min": round(HEAT.overrun_s / 60, 6),
    "pump_entity": None,
}

RANGES: dict[str, tuple[float, float]] = {
    "limit_k": (0, 2),
    "end_k": (0, 0.5),
    "limit_pct": (1, 100),
    "end_pct": (0, 50),
    "lasts_min": (0, 60),
    "overrun_min": (0, 60),
}
"""The plan's ranges, as a form in °C shows them: both ends belong."""
STORED: dict[str, tuple[str, str, float]] = {
    "limit_k": ("house", "limit_k", 1.0),
    "end_k": ("house", "end_k", 1.0),
    "limit_pct": ("house", "limit_pct", 0.01),
    "end_pct": ("house", "end_pct", 0.01),
    "lasts_min": ("house", "lasts_s", 60.0),
    "overrun_min": ("heat", "overrun_s", 60.0),
}
"""Where each number of the home page is stored, and what one shown unit is there."""


def home(options: dict[str, Any], degrees: Degrees = CELSIUS, **answers: Any) -> dict[str, Any]:
    return apply_form(options, Step.HOME, answers, degrees)


def zone(options: dict[str, Any], uid: str = "a", **answers: Any) -> dict[str, Any]:
    return apply_zone(options, uid, answers, CELSIUS)


def by_key(key: str) -> OptionField:
    return next(item for item in (*FIELDS, *ZONE_FIELDS) if item.key == key)


# --- the pages -----------------------------------------------------------------------------------


def test_the_two_pages_hold_the_plans_fields() -> None:
    assert {item.key for item in FIELDS} == {
        "limit_k",
        "end_k",
        "limit_pct",
        "end_pct",
        "lasts_min",
        "overrun_by",
        "overrun_min",
        "pump_entity",
    }
    assert {item.key for item in ZONE_FIELDS} == {
        "way",
        "may_call",
        "limit_by",
        "own_k",
        "own_pct",
        "keep",
    }


def test_empty_options_show_the_cores_defaults() -> None:
    values = form_values({}, Step.HOME)
    assert {key: values[key] for key in HOME_DEFAULTS_SHOWN} == HOME_DEFAULTS_SHOWN
    assert clean_options({}) == ({}, ())


@pytest.mark.parametrize(
    ("chosen", "shown"),
    [
        ({"way": None, "may_call": True, "limit_by": "auto"}, {"way", "may_call", "limit_by"}),
        ({"way": None, "may_call": True, "limit_by": "value"}, {"way", "may_call", "limit_by"}),
        (
            {"way": "temperature", "may_call": True, "limit_by": "value"},
            {"way", "may_call", "limit_by", "own_k"},
        ),
        (
            {"way": "percent", "may_call": True, "limit_by": "value"},
            {"way", "may_call", "limit_by", "own_pct"},
        ),
        (
            {"way": "percent", "may_call": False, "limit_by": "auto"},
            {"way", "may_call", "limit_by", "keep"},
        ),
    ],
)
def test_only_what_belongs_to_the_choices_is_shown(chosen: dict[str, Any], shown: set[str]) -> None:
    assert {item.key for item in shown_fields(ZONE_FIELDS, chosen)} == shown


@pytest.mark.parametrize(("chosen", "key"), [("minutes", "overrun_min"), ("entity", "pump_entity")])
def test_only_one_of_the_minutes_and_the_pump_is_shown(chosen: str, key: str) -> None:
    keys = {item.key for item in shown_fields(FIELDS, {"overrun_by": chosen})}
    assert key in keys
    assert {"overrun_min", "pump_entity"} - {key} == {"overrun_min", "pump_entity"} - keys


# --- conversions, ranges, no drift ----------------------------------------------------------------


def test_fifteen_per_cent_is_stored_as_a_fraction() -> None:
    stored = home({}, limit_pct=20)
    assert stored == {"house": {"limit_pct": pytest.approx(0.2)}}
    assert home(stored, limit_pct=15) == {}


def test_a_difference_in_fahrenheit_has_no_offset() -> None:
    stored = home({}, FAHRENHEIT, limit_k=0.36, end_k=0.09)
    assert stored["house"] == {"limit_k": pytest.approx(0.2), "end_k": pytest.approx(0.05)}
    shown = form_values(stored, Step.HOME, FAHRENHEIT)
    assert (shown["limit_k"], shown["end_k"]) == (0.36, 0.09)


@pytest.mark.parametrize("degrees", [CELSIUS, FAHRENHEIT], ids=["c", "f"])
def test_a_page_saved_unchanged_moves_nothing(degrees: Degrees) -> None:
    options = {"house": {"limit_k": 0.33, "end_k": 0.07}, "zones": {"a": {"way": "temperature"}}}
    result = options
    for _ in range(10):
        result = apply_form(result, Step.HOME, form_values(result, Step.HOME, degrees), degrees)
    assert result == options


@pytest.mark.parametrize("key", sorted(RANGES))
def test_each_range_just_in_and_just_out(key: str) -> None:
    group, name, factor = STORED[key]
    low, high = RANGES[key]
    step = 0.01
    for value in (low, high):
        raw = {group: {name: value * factor}}
        assert clean_options(raw)[1] == (), value
    for value in (low - step, high + step):
        cleaned, problems = clean_options({group: {name: value * factor}})
        assert problems == (f"{group}.{name}",), value
        assert cleaned == {}


@pytest.mark.parametrize("key", sorted(RANGES))
def test_the_ranges_are_the_cores(key: str) -> None:
    group, name, factor = STORED[key]
    owner = HouseParams if group == "house" else HeatParams
    limits = field_range(owner, name)
    assert limits is not None
    assert (limits[0] / factor, limits[1] / factor) == pytest.approx(RANGES[key])


@pytest.mark.parametrize("bad", ["1", math.nan, math.inf, True, None, [], 15, 10**400], ids=repr)
def test_a_wrong_value_of_a_known_name_is_named_and_back_at_its_default(bad: Any) -> None:
    raw = {"house": {"limit_pct": bad, "end_pct": 0.1}}
    cleaned, problems = clean_options(raw)
    assert problems == ("house.limit_pct",)
    assert cleaned == {"house": {"end_pct": 0.1}}
    assert settings_from_options(raw)[0].house.limit_pct == HOUSE.limit_pct


@pytest.mark.parametrize("raw", [{"zones": []}, {"zones": "text"}, {"zones": 5}])
def test_zones_that_are_no_mapping_are_named(raw: dict[str, Any]) -> None:
    cleaned, problems = clean_options(raw)
    assert problems == ("zones",)
    assert "zones" not in cleaned


def test_a_record_that_is_no_mapping_is_named_and_the_others_hold() -> None:
    raw = {"zones": {"a": "text", "b": {"way": "percent"}}}
    cleaned, problems = clean_options(raw)
    assert problems == ("zones.a",)
    assert cleaned == {"zones": {"b": {"way": "percent"}}}


@pytest.mark.parametrize(
    ("name", "bad"),
    [
        ("way", "both"),
        ("way", None),
        ("may_call", 0),
        ("may_call", "false"),
        ("own_k", "0.2"),
        ("own_k", math.nan),
        ("own_k", 2.1),
        ("own_k", -0.1),
        ("keep", "always"),
    ],
)
def test_a_wrong_name_in_a_record_is_named_and_the_rest_of_it_holds(name: str, bad: Any) -> None:
    record = {"way": "temperature", "may_call": False, name: bad}
    cleaned, problems = clean_options({"zones": {"a": record}})
    assert f"zones.a.{name}" in problems
    kept = cleaned.get("zones", {}).get("a", {})
    assert name not in kept
    if name != "may_call":
        assert kept.get("may_call") is False


def test_an_unknown_stored_name_is_ignored_without_a_word() -> None:
    raw = {
        "house": {"call_on": 2, "limit_k": 0.3},
        "zones": {"a": {"way": "percent", "weight": 0}},
        "zone": {"wait_on_k": 0.4},
        "level": "advanced",
        "alone": ["a"],
        "joining": ["a"],
        "later": {"x": 1},
    }
    cleaned, problems = clean_options(raw)
    assert problems == ()
    assert cleaned["house"] == {"limit_k": 0.3}
    assert cleaned["zones"] == {"a": {"way": "percent"}}
    for key in ("zone", "level", "alone", "joining", "later"):
        assert cleaned[key] == raw[key], key  # not ours: stays as stored, unread


@pytest.mark.parametrize("raw", [None, "text", 5, []])
def test_options_that_are_no_mapping_read_as_the_defaults(raw: object) -> None:
    settings, problems = settings_from_options(raw)
    assert problems
    assert settings.house == HOUSE


def test_the_value_of_the_other_way_is_dropped_without_a_word() -> None:
    raw = {"zones": {"a": {"way": "temperature", "own_pct": 0.3, "keep": "never"}}}
    cleaned, problems = clean_options(raw)
    assert problems == ()
    assert cleaned == {"zones": {"a": {"way": "temperature"}}}


def test_minutes_beside_a_pump_are_dropped_without_a_word() -> None:
    cleaned, problems = clean_options({"heat": {"overrun_s": 60.0, "pump_entity_id": PUMP}})
    assert problems == ()
    assert cleaned == {"heat": {"pump_entity_id": PUMP}}


# --- a zone --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "options",
    [
        {},
        {"zones": {}},
        {"zones": {"b": {"way": "percent"}}},
        {"zones": {"a": {}}},
        {"zones": {"a": {"way": "both"}}},
        {"zones": {"a": "text"}},
        {"zones": []},
        None,
        "text",
    ],
    ids=repr,
)
def test_a_zone_nobody_has_chosen_a_way_for_has_none(options: Any) -> None:
    assert zone_settings(options, "a") == ZoneSettings()
    assert zone_settings(options, "a").way is None


@pytest.mark.parametrize(
    ("record", "expected"),
    [
        ({"way": "temperature"}, ZoneSettings(way=Way.TEMPERATURE)),
        ({"way": "temperature", "own_k": 0.3}, ZoneSettings(way=Way.TEMPERATURE, own=0.3)),
        ({"way": "percent", "own_pct": 0.4}, ZoneSettings(way=Way.PERCENT, own=0.4)),
        (
            {"way": "percent", "may_call": False, "keep": "never"},
            ZoneSettings(way=Way.PERCENT, may_call=False, keep=Keep.NEVER),
        ),
        ({"way": "temperature", "own_pct": 0.4}, ZoneSettings(way=Way.TEMPERATURE)),
    ],
)
def test_the_zones_record_is_read_by_its_way(
    record: dict[str, Any], expected: ZoneSettings
) -> None:
    options = {"zones": {"a": record}}
    assert zone_settings(options, "a") == expected
    assert settings_from_options(options)[0].zone_of("a") == expected
    assert settings_from_options(options)[0].zone_of("other") == ZoneSettings()


@pytest.mark.parametrize("way", [w.value for w in Way])
def test_a_chosen_way_is_always_stored(way: str) -> None:
    assert zone({}, way=way, may_call=True, limit_by="auto") == {"zones": {"a": {"way": way}}}


def test_saving_one_zone_leaves_every_other_record() -> None:
    gone = {"way": "temperature", "own_k": 0.5}
    wrong = {"way": "both", "own_k": "x"}
    options = {"zones": {"gone": gone, "wrong": wrong, "a": {"way": "percent"}}}
    before = copy.deepcopy(options)
    result = zone(options, way="temperature", may_call=False, limit_by="auto", keep="never")
    assert options == before
    assert result["zones"]["gone"] is options["zones"]["gone"]
    assert result["zones"]["wrong"] is options["zones"]["wrong"]
    assert result["zones"]["a"] == {"way": "temperature", "may_call": False, "keep": "never"}


def test_only_the_shown_is_stored() -> None:
    value = zone({}, way="temperature", may_call=True, limit_by="value", own_k=0.3, own_pct=40)
    assert value == {"zones": {"a": {"way": "temperature", "own_k": pytest.approx(0.3)}}}
    other = zone(value, way="percent", may_call=True, limit_by="value", own_k=0.3, own_pct=40)
    assert other == {"zones": {"a": {"way": "percent", "own_pct": pytest.approx(0.4)}}}
    off = zone(other, way="percent", may_call=False, limit_by="auto", keep="never")
    assert off == {"zones": {"a": {"way": "percent", "may_call": False, "keep": "never"}}}
    on = zone(off, way="percent", may_call=True, limit_by="auto", keep="never")
    assert on == {"zones": {"a": {"way": "percent"}}}


def test_a_value_chosen_is_kept_though_it_equals_the_automatic_one() -> None:
    result = zone({}, way="percent", limit_by="value", own_pct=round(HOUSE.limit_pct * 100, 6))
    assert result["zones"]["a"]["own_pct"] == pytest.approx(HOUSE.limit_pct)


def test_the_hidden_own_limit_never_acts() -> None:
    options = zone({}, way="temperature", limit_by="value", own_k=1.5)
    result = zone(options, way="temperature", limit_by="auto", own_k=1.5)
    assert zone_settings(result, "a").own is None


@pytest.mark.parametrize("own", OWN_RANGE[Way.TEMPERATURE])
def test_both_ends_of_a_zones_own_limit_are_taken(own: float) -> None:
    result = zone({}, way="temperature", limit_by="value", own_k=own)
    assert zone_settings(result, "a").own == pytest.approx(own)
    assert clean_options(result)[1] == ()


def test_a_pump_chosen_stores_it_and_removes_the_minutes() -> None:
    stored = home({"heat": {"overrun_s": 60.0}}, overrun_by="entity", pump_entity=PUMP)
    assert stored == {"heat": {"pump_entity_id": PUMP}}
    back = home(stored, overrun_by="minutes", overrun_min=2)
    assert back == {"heat": {"overrun_s": 120.0}}


def test_a_pump_chosen_but_not_picked_never_uses_the_stored_one() -> None:
    options = {"heat": {"pump_entity_id": PUMP}}
    result = home(options, overrun_by="entity", pump_entity=None)
    assert result.get("heat", {}).get("pump_entity_id") != PUMP


def test_a_key_absent_from_the_answers_stays_as_stored() -> None:
    options = {"house": {"limit_k": 0.4}, "heat": {"pump_entity_id": PUMP}}
    assert home(options) == options


def test_the_revision_covers_the_zones() -> None:
    base = revision({})
    assert revision({"zones": {"a": {"way": "percent"}}}) != base
    assert revision({"house": {"limit_k": 0.4}}) != base
    assert revision({"joining": ["a"], "level": "advanced", "zone": {"x": 1}}) == base
