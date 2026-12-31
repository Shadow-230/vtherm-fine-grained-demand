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
    ALONE_FROM,
    CELSIUS,
    FAHRENHEIT,
    FIELDS,
    HELPS,
    START_BY,
    TOGETHER,
    ZONE_FIELDS,
    Degrees,
    ManyZone,
    OptionError,
    OptionField,
    Section,
    Step,
    Unit,
    apply_form,
    apply_many,
    apply_zone,
    clean_options,
    error_values,
    form_errors,
    form_values,
    many_answers,
    many_problem,
    revision,
    settings_from_options,
    shown_fields,
    zone_settings,
    zone_values,
)

HOUSE = HouseParams()
HEAT = HeatParams()
PUMP = "switch.pump"

HOME_DEFAULTS_SHOWN = {
    "limit_k": HOUSE.limit_k,
    "end_k": HOUSE.end_k,
    "lasts_min": round(HOUSE.lasts_s / 60, 6),
    "hysteresis_w": HOUSE.hysteresis_w,
    "overrun_by": "minutes",
    "overrun_min": round(HEAT.overrun_s / 60, 6),
    "pump_entity": None,
    "held_off_entity": None,
}

RANGES: dict[str, tuple[float, float]] = {
    "limit_k": (0, 2),
    "end_k": (0, 0.5),
    "lasts_min": (0, 60),
    "hysteresis_w": (0, 5000),
    "overrun_min": (0, 60),
}
"""The plan's ranges, as a form in °C shows them: both ends belong."""
STORED: dict[str, tuple[str, str, float]] = {
    "limit_k": ("house", "limit_k", 1.0),
    "end_k": ("house", "end_k", 1.0),
    "lasts_min": ("house", "lasts_s", 60.0),
    "hysteresis_w": ("house", "hysteresis_w", 1.0),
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
        "lasts_min",
        "hysteresis_w",
        "overrun_by",
        "overrun_min",
        "pump_entity",
        "held_off_entity",
    }
    assert {item.key for item in ZONE_FIELDS} == {
        "way",
        "may_call",
        "limit_by",
        "own_k",
        "start_by",
        "own_w",
        "keep",
    }


def test_by_power_the_home_sets_the_hysteresis_alone() -> None:
    """The start is VT's own power threshold: no setting of the plugin's stands beside it."""
    assert not hasattr(Section, "PERCENT")
    assert [item.key for item in FIELDS if item.section is Section.POWER] == ["hysteresis_w"]
    assert by_key("lasts_min").section is Section.TEMPERATURE
    field = by_key("hysteresis_w")
    assert (field.unit, field.step_size, field.when) == (Unit.WATTS, 10, ())


def test_the_section_by_power_stands_between_the_two_others() -> None:
    sections = list(dict.fromkeys(item.section for item in FIELDS))
    assert sections == [Section.TEMPERATURE, Section.POWER, Section.HELD_OFF, Section.COMMON]


def test_when_a_zone_by_power_starts_the_boiler_is_one_choice_of_three() -> None:
    assert START_BY == "start_by"
    assert (TOGETHER, ALONE_FROM, HELPS) == ("together", "alone_from", "helps")
    assert by_key(START_BY).choices == (TOGETHER, ALONE_FROM, HELPS)
    assert Unit.WATTS == "W"
    assert by_key("own_w").unit is Unit.WATTS
    assert not hasattr(Unit, "PERCENT")
    assert not hasattr(OptionError, "END_TOO_HIGH")


AUTO = {"limit_by": "auto"}
WRITTEN = {"limit_by": "value"}


def test_empty_options_show_the_cores_defaults() -> None:
    values = form_values({}, Step.HOME)
    assert {key: values[key] for key in HOME_DEFAULTS_SHOWN} == HOME_DEFAULTS_SHOWN
    assert clean_options({}) == ({}, ())


@pytest.mark.parametrize(
    ("chosen", "shown"),
    [
        ({"way": None, "may_call": True, **AUTO}, {"way"}),
        ({"way": None, "may_call": True, **WRITTEN}, {"way"}),
        ({"way": "temperature", "may_call": True, **AUTO}, {"way", "may_call", "limit_by"}),
        (
            {"way": "temperature", "may_call": True, **WRITTEN},
            {"way", "may_call", "limit_by", "own_k"},
        ),
        (
            {"way": "temperature", "may_call": False, **WRITTEN},
            {"way", "may_call", "limit_by", "own_k", "keep"},
        ),
        ({"way": "percent", "start_by": None}, {"way", "start_by"}),
        ({"way": "percent", "start_by": "together"}, {"way", "start_by"}),
        ({"way": "percent", "start_by": "alone_from"}, {"way", "start_by", "own_w"}),
        ({"way": "percent", "start_by": "helps"}, {"way", "start_by", "keep"}),
        # nothing of the other way's choices shows
        (
            {"way": "percent", "may_call": False, **WRITTEN, "start_by": "together"},
            {"way", "start_by"},
        ),
        (
            {"way": "temperature", "may_call": True, **AUTO, "start_by": "alone_from"},
            {"way", "may_call", "limit_by"},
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


def test_the_minutes_a_shortage_must_last_are_stored_in_seconds_and_a_default_not_at_all() -> None:
    stored = home({}, lasts_min=5)
    assert stored == {"house": {"lasts_s": pytest.approx(300.0)}}
    assert home(stored, lasts_min=round(HOUSE.lasts_s / 60, 6)) == {}


@pytest.mark.parametrize(
    ("typed", "stored"),
    [(0, 0.0), (10, 10.0), (55, 55.0), (49.4, 49.0), (120.6, 121.0), (5000, 5000.0)],
)
def test_the_hysteresis_is_stored_in_whole_watts(typed: float, stored: float) -> None:
    options = home({}, hysteresis_w=typed)
    assert options == {"house": {"hysteresis_w": stored}}
    assert clean_options(options) == (options, ())
    assert form_values(options, Step.HOME)["hysteresis_w"] == stored
    assert settings_from_options(options)[0].house == HouseParams(hysteresis_w=stored)


@pytest.mark.parametrize("typed", [HOUSE.hysteresis_w, int(HOUSE.hysteresis_w), 50.2], ids=repr)
def test_the_default_hysteresis_is_not_stored(typed: float) -> None:
    assert home({}, hysteresis_w=typed) == {}
    assert home({"house": {"hysteresis_w": 80.0}}, hysteresis_w=typed) == {}
    assert clean_options({"house": {"hysteresis_w": typed}})[1] == ()


def test_a_hysteresis_is_the_same_number_in_fahrenheit() -> None:
    options = home({}, FAHRENHEIT, hysteresis_w=90)
    assert options == {"house": {"hysteresis_w": 90.0}}
    assert form_values(options, Step.HOME, FAHRENHEIT)["hysteresis_w"] == 90.0
    assert form_values({}, Step.HOME, FAHRENHEIT)["hysteresis_w"] == HOUSE.hysteresis_w


@pytest.mark.parametrize("bad", [-1, 5001, math.nan, math.inf, "50", True, None, []], ids=repr)
def test_a_hysteresis_that_makes_no_sense_is_refused(bad: Any) -> None:
    assert form_errors({}, Step.HOME, {"hysteresis_w": bad}) == {"hysteresis_w": "out_of_range"}
    numbers = error_values({}, Step.HOME, "hysteresis_w", "out_of_range")
    assert numbers == {"low": 0.0, "high": 5000.0}


@pytest.mark.parametrize("good", [0, 0.0, 50, 5000])
def test_a_hysteresis_of_the_range_is_taken_whatever_the_zones_have(good: float) -> None:
    """Also one over a threshold or over a zone's own watts: they are then held until they ask for
    nothing."""
    options = {"zones": {"a": {"way": "percent", "start_by": "alone_from", "own_w": 20.0}}}
    assert form_errors(options, Step.HOME, {"hysteresis_w": good}) == {}
    assert home(options, hysteresis_w=good)["zones"] == options["zones"]


def test_a_difference_in_fahrenheit_has_no_offset() -> None:
    stored = home({}, FAHRENHEIT, limit_k=0.36, end_k=0.09)
    assert stored["house"] == {"limit_k": pytest.approx(0.2), "end_k": pytest.approx(0.05)}
    shown = form_values(stored, Step.HOME, FAHRENHEIT)
    assert (shown["limit_k"], shown["end_k"]) == (0.36, 0.09)


@pytest.mark.parametrize("degrees", [CELSIUS, FAHRENHEIT], ids=["c", "f"])
def test_a_page_saved_unchanged_moves_nothing(degrees: Degrees) -> None:
    house = {"limit_k": 0.33, "end_k": 0.07, "hysteresis_w": 72.0}
    options = {"house": house, "zones": {"a": {"way": "temperature"}}}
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
    raw = {"house": {"end_k": bad, "limit_k": 0.3}}
    cleaned, problems = clean_options(raw)
    assert problems == ("house.end_k",)
    assert cleaned == {"house": {"limit_k": 0.3}}
    assert settings_from_options(raw)[0].house.end_k == HOUSE.end_k


@pytest.mark.parametrize(
    "bad", ["50", math.nan, math.inf, -math.inf, True, None, [], -1, 5001, 10**400], ids=repr
)
def test_a_wrong_stored_hysteresis_is_named_and_back_at_its_default(bad: Any) -> None:
    raw = {"house": {"hysteresis_w": bad, "limit_k": 0.3}}
    cleaned, problems = clean_options(raw)
    assert problems == ("house.hysteresis_w",)
    assert cleaned == {"house": {"limit_k": 0.3}}
    settings, problems = settings_from_options(raw)
    assert settings.house == HouseParams(limit_k=0.3)
    assert problems == ("house.hysteresis_w",)
    assert form_values(cleaned, Step.HOME)["hysteresis_w"] == HOUSE.hysteresis_w


@pytest.mark.parametrize("raw", [{"zones": []}, {"zones": "text"}, {"zones": 5}])
def test_zones_that_are_no_mapping_are_named(raw: dict[str, Any]) -> None:
    cleaned, problems = clean_options(raw)
    assert problems == ("zones",)
    assert "zones" not in cleaned


def test_a_record_that_is_no_mapping_is_named_and_the_others_hold() -> None:
    raw = {"zones": {"a": "text", "b": {"way": "temperature"}}}
    cleaned, problems = clean_options(raw)
    assert problems == ("zones.a",)
    assert cleaned == {"zones": {"b": {"way": "temperature"}}}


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


@pytest.mark.parametrize(
    ("name", "bad"),
    [
        ("start_by", "sometimes"),
        ("start_by", None),
        ("start_by", 1),
        ("start_by", True),
        ("own_w", "200"),
        ("own_w", math.nan),
        ("own_w", math.inf),
        ("own_w", True),
        ("own_w", 0),
        ("own_w", -200),
        ("own_w", 0.5),
        ("own_w", 2e7),
        ("own_w", 10**400),
    ],
    ids=repr,
)
def test_a_wrong_name_in_a_record_by_power_is_named_and_the_way_holds(name: str, bad: Any) -> None:
    record = {"way": "percent", "start_by": "alone_from", "own_w": 200.0, name: bad}
    cleaned, problems = clean_options({"zones": {"a": record}})
    assert f"zones.a.{name}" in problems
    kept = cleaned["zones"]["a"]
    assert kept["way"] == "percent"
    assert kept.get(name) != bad
    settings = zone_settings({"zones": {"a": record}}, "a")
    assert (settings.way, settings.may_call) == (Way.PERCENT, True)
    if name == "own_w":
        assert settings.own is None


@pytest.mark.parametrize(
    "record",
    [
        {"way": "percent", "start_by": "together"},
        {"way": "percent", "start_by": "alone_from", "own_w": 200.0},
        {"way": "percent", "start_by": "helps", "keep": "never"},
    ],
)
def test_a_record_by_power_is_canonical_as_it_stands(record: dict[str, Any]) -> None:
    assert clean_options({"zones": {"a": record}}) == ({"zones": {"a": record}}, ())


def test_an_unknown_stored_name_is_ignored_without_a_word() -> None:
    raw = {
        "house": {"call_on": 2, "limit_k": 0.3, "end_pct": 0.2},
        "zones": {"a": {"way": "percent", "start_by": "together", "weight": 0, "own_pct": 0.3}},
        "zone": {"wait_on_k": 0.4},
        "level": "advanced",
        "alone": ["a"],
        "joining": ["a"],
        "later": {"x": 1},
    }
    cleaned, problems = clean_options(raw)
    assert problems == ()
    assert cleaned["house"] == {"limit_k": 0.3}
    assert cleaned["zones"] == {"a": {"way": "percent", "start_by": "together"}}
    for key in ("zone", "level", "alone", "joining", "later"):
        assert cleaned[key] == raw[key], key  # not ours: stays as stored, unread


@pytest.mark.parametrize("stored", [0.15, 0.4, 0, 15, "0.2", None, math.nan, []], ids=repr)
@pytest.mark.parametrize("name", ["limit_pct", "end_pct"])
def test_a_per_cent_of_the_home_of_an_older_version_goes_without_a_word(
    name: str, stored: Any
) -> None:
    """Right or wrong. The rest of the home's settings holds, and nobody is told of a change of the
    settings that is none."""
    cleaned, problems = clean_options({"house": {name: stored, "end_k": 0.05}})
    assert (cleaned, problems) == ({"house": {"end_k": 0.05}}, ())
    assert clean_options({"house": {name: stored}}) == ({}, ())
    settings, problems = settings_from_options({"house": {name: stored}})
    assert (settings.house, problems) == (HOUSE, ())
    assert revision({"house": {name: stored}}) == revision({})


@pytest.mark.parametrize("raw", [None, "text", 5, []])
def test_options_that_are_no_mapping_read_as_the_defaults(raw: object) -> None:
    settings, problems = settings_from_options(raw)
    assert problems
    assert settings.house == HOUSE


def test_the_value_of_the_other_way_is_dropped_without_a_word() -> None:
    raw = {"zones": {"a": {"way": "temperature", "own_w": 300, "start_by": "helps"}}}
    cleaned, problems = clean_options(raw)
    assert problems == ()
    assert cleaned == {"zones": {"a": {"way": "temperature"}}}


@pytest.mark.parametrize(
    ("may_call", "start_by"), [(None, "together"), (True, "together"), (False, "helps")]
)
def test_a_record_by_power_of_an_older_version_has_its_choice_made(
    may_call: bool | None, start_by: str
) -> None:
    """Read, shown and saved again without a question."""
    record: dict[str, Any] = {"way": "percent", "own_pct": 0.3}
    if may_call is not None:
        record["may_call"] = may_call
    raw = {"zones": {"a": record}}
    assert clean_options(raw) == ({"zones": {"a": {"way": "percent", "start_by": start_by}}}, ())
    assert zone_values(raw, "a", {})["start_by"] == start_by
    assert form_errors(raw, Step.ZONE, {"way": "percent"}, unique_id="a") == {}
    assert zone_settings(raw, "a").may_call is (start_by == "together")


@pytest.mark.parametrize(("typed", "stored"), [(249.6, 250.0), (249.4, 249.0), (250, 250.0)])
def test_watts_are_stored_whole(typed: float, stored: float) -> None:
    saved = zone({}, way="percent", start_by="alone_from", own_w=typed)
    assert saved["zones"]["a"]["own_w"] == stored


def test_choices_by_power_without_their_watts_count_together_with_the_others() -> None:
    raw = {"zones": {"a": {"way": "percent", "start_by": "alone_from"}}}
    cleaned, problems = clean_options(raw)
    assert cleaned == {"zones": {"a": {"way": "percent", "start_by": "together"}}}
    assert problems == ("zones.a.own_w",)


@pytest.mark.parametrize("start_by", ["together", "helps"])
def test_watts_stored_beside_a_choice_that_has_no_field_for_them_do_not_act(start_by: str) -> None:
    raw = {"zones": {"a": {"way": "percent", "start_by": start_by, "own_w": 300.0}}}
    cleaned, problems = clean_options(raw)
    assert problems == ()
    assert "own_w" not in cleaned["zones"]["a"]
    assert zone_settings(raw, "a").own is None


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
        {"zones": {"b": {"way": "percent", "start_by": "together"}}},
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
        (
            {"way": "temperature", "may_call": False, "own_k": 0.3},
            ZoneSettings(way=Way.TEMPERATURE, may_call=False, own=0.3),
        ),
        ({"way": "temperature", "own_w": 400}, ZoneSettings(way=Way.TEMPERATURE)),
        ({"way": "percent", "start_by": "together"}, ZoneSettings(way=Way.PERCENT)),
        (
            {"way": "percent", "start_by": "alone_from", "own_w": 400},
            ZoneSettings(way=Way.PERCENT, own=400.0),
        ),
        (
            {"way": "percent", "start_by": "helps", "keep": "never"},
            ZoneSettings(way=Way.PERCENT, may_call=False, keep=Keep.NEVER),
        ),
        ({"way": "percent", "start_by": "helps"}, ZoneSettings(way=Way.PERCENT, may_call=False)),
        # the choice says whether it may call alone, whatever else is stored
        (
            {"way": "percent", "start_by": "together", "may_call": False},
            ZoneSettings(way=Way.PERCENT),
        ),
        # stored by an earlier version, without the choice
        ({"way": "percent"}, ZoneSettings(way=Way.PERCENT)),
        ({"way": "percent", "own_pct": 0.4}, ZoneSettings(way=Way.PERCENT)),
        (
            {"way": "percent", "may_call": False, "keep": "never", "own_pct": 0.4},
            ZoneSettings(way=Way.PERCENT, may_call=False, keep=Keep.NEVER),
        ),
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
    answers: dict[str, Any] = {"way": way, "may_call": True, **AUTO}
    expected = {"way": way}
    if way == "percent":
        answers = {"way": way, "start_by": "together"}
        expected["start_by"] = "together"
    assert zone({}, **answers) == {"zones": {"a": expected}}


def test_saving_one_zone_leaves_every_other_record() -> None:
    gone = {"way": "temperature", "own_k": 0.5}
    wrong = {"way": "both", "own_k": "x"}
    odd = {"way": "percent", "start_by": "alone_from", "own_w": 5.0}
    options = {"zones": {"gone": gone, "wrong": wrong, "odd": odd, "a": {"way": "percent"}}}
    before = copy.deepcopy(options)
    result = zone(options, way="temperature", may_call=False, limit_by="auto", keep="never")
    assert options == before
    assert result["zones"]["gone"] is options["zones"]["gone"]
    assert result["zones"]["wrong"] is options["zones"]["wrong"]
    assert result["zones"]["odd"] is options["zones"]["odd"]
    assert result["zones"]["a"] == {"way": "temperature", "may_call": False, "keep": "never"}


def test_only_the_shown_is_stored() -> None:
    both: dict[str, Any] = {**WRITTEN, "own_k": 0.3, "own_w": 400, "keep": "never"}
    value = zone({}, way="temperature", may_call=True, start_by="alone_from", **both)
    assert value == {"zones": {"a": {"way": "temperature", "own_k": pytest.approx(0.3)}}}
    other = zone(value, way="percent", may_call=True, start_by="alone_from", **both)
    assert other == {"zones": {"a": {"way": "percent", "start_by": "alone_from", "own_w": 400}}}
    off = zone(other, way="percent", start_by="helps", **both)
    assert off == {"zones": {"a": {"way": "percent", "start_by": "helps", "keep": "never"}}}
    on = zone(off, way="percent", start_by="together", **both)
    assert on == {"zones": {"a": {"way": "percent", "start_by": "together"}}}


def test_the_choice_of_one_way_says_nothing_of_the_others_limit() -> None:
    by_temperature = zone({}, way="temperature", limit_by="auto", start_by="helps", own_k=0.3)
    assert by_temperature == {"zones": {"a": {"way": "temperature"}}}
    by_power = zone({}, way="percent", limit_by="value", start_by="together", own_w=400)
    assert by_power == {"zones": {"a": {"way": "percent", "start_by": "together"}}}


def test_a_value_chosen_is_kept_though_it_equals_the_one_shown_first() -> None:
    result = zone({}, way="temperature", limit_by="value", own_k=HOUSE.limit_k)
    assert result["zones"]["a"]["own_k"] == pytest.approx(HOUSE.limit_k)
    result = zone({}, way="percent", start_by="alone_from", own_w=300)
    assert result["zones"]["a"]["own_w"] == pytest.approx(300)


def test_the_hidden_own_limit_never_acts() -> None:
    options = zone({}, way="temperature", may_call=True, **WRITTEN, own_k=1.5)
    assert zone_settings(options, "a").own is not None
    result = zone(options, way="temperature", may_call=True, **AUTO, own_k=1.5)
    assert zone_settings(result, "a").own is None
    options = zone({}, way="percent", start_by="alone_from", own_w=400)
    assert zone_settings(options, "a").own == pytest.approx(400)
    for choice in ("together", "helps"):
        result = zone(options, way="percent", start_by=choice, own_w=400)
        assert zone_settings(result, "a").own is None


@pytest.mark.parametrize("own", OWN_RANGE[Way.TEMPERATURE])
def test_both_ends_of_a_zones_own_limit_by_temperature_are_taken(own: float) -> None:
    result = zone({}, way="temperature", may_call=True, **WRITTEN, own_k=own)
    assert zone_settings(result, "a").own == pytest.approx(own)
    assert clean_options(result)[1] == ()


@pytest.mark.parametrize("own", OWN_RANGE[Way.PERCENT])
def test_both_ends_of_a_zones_own_watts_are_taken(own: float) -> None:
    result = zone({}, way="percent", start_by="alone_from", own_w=own)
    assert zone_settings(result, "a").own == pytest.approx(own)
    assert clean_options(result)[1] == ()


def test_nothing_is_chosen_beforehand_by_power() -> None:
    values = zone_values({}, "a", {Way.TEMPERATURE: 0.1})
    assert (values["way"], values["start_by"]) == (None, None)


@pytest.mark.parametrize(
    ("power_w", "threshold_w", "shown"),
    [
        (1000.0, None, 300),
        (1000.0, 0.0, 300),
        (1000.0, 350.0, 300),
        (2000.0, 1500.0, 600),
        (1234.0, None, 370),
        (100.0, None, 30),
        (1000.0, 3000.0, 300),
        (20.0, None, 10),
        (20000.0, 350.0, 340),
    ],
)
def test_the_watts_a_zones_page_shows_first(
    power_w: float, threshold_w: float | None, shown: float
) -> None:
    """30 % of the zone's power, rounded to 10 W."""
    options = {"zones": {"a": {"way": "percent", "start_by": "together"}}}
    values = zone_values(options, "a", {}, power_w=power_w, threshold_w=threshold_w)
    assert values["own_w"] == pytest.approx(shown)


@pytest.mark.parametrize(
    ("power_w", "threshold_w"),
    [(1000.0, 300.0), (1000.0, 250.0), (1000.0, 60.0), (20000.0, 10.0), (20.0, 1.5)],
)
def test_the_watts_shown_first_are_never_at_or_over_the_threshold(
    power_w: float, threshold_w: float
) -> None:
    values = zone_values({}, "a", {}, power_w=power_w, threshold_w=threshold_w)
    assert 1 <= values["own_w"] < threshold_w
    assert values["own_w"] == round(values["own_w"])


@pytest.mark.parametrize(
    "power_w", [None, 0, 1.0, -1000.0, math.nan, math.inf, "1000", True], ids=repr
)
def test_without_a_power_no_watts_are_shown(power_w: object) -> None:
    values = zone_values({}, "a", {}, power_w=power_w, threshold_w=350.0)
    assert values["own_w"] is None


def test_the_watts_stored_are_shown_as_stored() -> None:
    options = {"zones": {"a": {"way": "percent", "start_by": "alone_from", "own_w": 450.0}}}
    values = zone_values(options, "a", {}, power_w=1000.0, threshold_w=1500.0)
    assert (values["start_by"], values["own_w"]) == ("alone_from", pytest.approx(450.0))


# --- the choice and the watts written in ----------------------------------------------------------


def errors_of(
    answers: dict[str, Any],
    power_w: object = 1000.0,
    threshold_w: object = None,
    options: dict[str, Any] | None = None,
    uid: str = "a",
) -> dict[str, str]:
    given = {"way": "percent", **answers}
    return form_errors(
        options or {}, Step.ZONE, given, unique_id=uid, power_w=power_w, threshold_w=threshold_w
    )


@pytest.mark.parametrize("answers", [{}, {"start_by": None}], ids=["absent", "none"])
def test_the_choice_by_power_has_to_be_made(answers: dict[str, Any]) -> None:
    assert set(errors_of(answers)) == {"start_by"}


@pytest.mark.parametrize("bad", ["sometimes", "", 1, True, []], ids=repr)
def test_a_wrong_choice_is_refused(bad: Any) -> None:
    assert set(errors_of({"start_by": bad})) == {"start_by"}


@pytest.mark.parametrize(
    ("own_w", "power_w", "threshold_w", "code", "values"),
    [
        # from 1 W, however small a part of its power that is
        (1, 1000.0, None, None, {}),
        (1, 20000.0, 350.0, None, {}),
        (69, 1000.0, 350.0, None, {}),
        (0, 1000.0, None, "out_of_range", {"low": 1, "high": 100_000}),
        (0, 1000.0, 350.0, "out_of_range", {"low": 1, "high": 100_000}),
        (1000, 1000.0, None, None, {}),
        (1001, 1000.0, None, "own_too_high", {"high": 1000}),
        (5000, 1000.0, 3000.0, "own_too_high", {"high": 1000}),
        (349, 1000.0, 350.0, None, {}),
        (350, 1000.0, 350.0, "own_needless", {"threshold": 350}),
        (900, 1000.0, 350.0, "own_needless", {"threshold": 350}),
        (999, 1000.0, 1000.0, None, {}),
        (1000, 1000.0, 1000.0, "own_needless", {"threshold": 1000}),
        (1000, 1000.0, 1500.0, None, {}),  # the threshold is over its power
        (350, 1000.0, 0.0, None, {}),
        (99, 2000.0, 100.0, None, {}),
        (100, 2000.0, 100.0, "own_needless", {"threshold": 100}),
        # a threshold of 1 W or less: no watts are under it
        (1, 2000.0, 1.0, "own_no_room", {"threshold": 1}),
        (5000, 2000.0, 0.5, "own_no_room", {"threshold": 1}),
        (None, 2000.0, 1.0, "own_no_room", {"threshold": 1}),
        (1, 2000.0, 1.5, None, {}),
        (2, 2000.0, 1.5, "own_needless", {"threshold": 2}),
    ],
)
def test_the_watts_on_a_zones_page_fit_its_power_and_the_threshold(
    own_w: float | None,
    power_w: float,
    threshold_w: float | None,
    code: str | None,
    values: dict[str, float],
) -> None:
    answers = {"start_by": "alone_from", "own_w": own_w}
    found = errors_of(answers, power_w, threshold_w)
    assert found == ({} if code is None else {"own_w": code})
    if code is not None:
        applied = zone({}, way="percent", **answers)
        numbers = error_values(
            applied,
            Step.ZONE,
            "own_w",
            code,
            unique_id="a",
            power_w=power_w,
            threshold_w=threshold_w,
        )
        assert numbers == values


@pytest.mark.parametrize(
    "power_w", [None, 0, 1.0, -1.0, math.nan, math.inf, "1000", True], ids=repr
)
@pytest.mark.parametrize("own_w", [5, 350, 5000])
def test_without_a_power_the_watts_are_not_judged(power_w: object, own_w: float) -> None:
    assert errors_of({"start_by": "alone_from", "own_w": own_w}, power_w, 350.0) == {}


@pytest.mark.parametrize("power_w", [100.0, 300.0, 1010.0, 2000.0, 20000.0])
@pytest.mark.parametrize("threshold_w", [None, 0.0, 0.5, 1.0, 1.5, 10.0, 60.0, 350.0, 1500.0])
def test_the_watts_shown_first_can_be_saved(power_w: float, threshold_w: float | None) -> None:
    """The page never proposes watts it refuses; where none fit, it proposes none."""
    start = zone_values({}, "a", {}, power_w=power_w, threshold_w=threshold_w)["own_w"]
    found = errors_of({"start_by": "alone_from", "own_w": start}, power_w, threshold_w)
    no_room = threshold_w is not None and 0.0 < threshold_w <= 1.0
    assert (start is None) is no_room
    assert found == ({"own_w": "own_no_room"} if no_room else {})


@pytest.mark.parametrize("threshold_w", [None, math.nan, math.inf, -350.0, "350", True], ids=repr)
def test_without_a_threshold_no_watts_are_needless(threshold_w: object) -> None:
    assert errors_of({"start_by": "alone_from", "own_w": 1000}, 1000.0, threshold_w) == {}


@pytest.mark.parametrize("bad", [math.nan, math.inf, "200", True], ids=repr)
def test_watts_that_are_no_number_are_out_of_range(bad: Any) -> None:
    assert errors_of({"start_by": "alone_from", "own_w": bad}) == {"own_w": "out_of_range"}


@pytest.mark.parametrize(
    ("own_w", "code"),
    [(0, "out_of_range"), (-200, "out_of_range"), (0.4, "out_of_range"), (2e7, "own_too_high")],
)
def test_with_the_power_known_watts_off_the_range_are_told_by_the_figure_allowed(
    own_w: float, code: str
) -> None:
    assert errors_of({"start_by": "alone_from", "own_w": own_w}) == {"own_w": code}


@pytest.mark.parametrize(
    ("own_w", "fits"),
    [(0, False), (0.4, False), (1, True), (100_000, True), (100_001, False), (2e7, False)],
)
def test_without_a_power_the_watts_stay_from_1_w_to_100_kw(own_w: float, fits: bool) -> None:
    found = errors_of({"start_by": "alone_from", "own_w": own_w}, None)
    assert found == ({} if fits else {"own_w": "out_of_range"})


def test_the_choice_of_own_watts_asks_for_them() -> None:
    assert set(errors_of({"start_by": "alone_from"}, power_w=None)) == {"own_w"}


@pytest.mark.parametrize("choice", ["together", "helps"])
def test_hidden_watts_are_not_judged(choice: str) -> None:
    assert errors_of({"start_by": choice, "own_w": 1}, 1000.0, 350.0) == {}


def test_a_stored_odd_value_blocks_no_other_page() -> None:
    """VT's later change can leave stored watts over a power or a threshold."""
    odd = {"way": "percent", "start_by": "alone_from", "own_w": 5000.0}
    options = {"zones": {"b": odd}}
    assert errors_of({"start_by": "together"}, 1000.0, 350.0, options) == {}
    answers = {"start_by": "alone_from", "own_w": 200}
    assert errors_of(answers, 1000.0, 350.0, options) == {}
    assert form_errors(options, Step.HOME, {"limit_k": 0.2}) == {}
    saved = errors_of({"start_by": "alone_from", "own_w": 5000}, 1000.0, 350.0, options, "b")
    assert saved == {"own_w": "own_too_high"}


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


HOLD = "binary_sensor.boiler_hold"


@pytest.mark.parametrize("entity", [HOLD, "input_boolean.heating_off", "switch.hold"])
def test_the_entity_that_holds_the_heating_off_is_stored_and_removed(entity: str) -> None:
    before = {"house": {"limit_k": 0.4}}
    stored = home(before, held_off_entity=entity)
    assert stored == {"house": {"limit_k": 0.4}, "held_off": {"entity_id": entity}}
    assert settings_from_options(stored)[0].held_off.entity_id == entity
    assert clean_options(stored) == (stored, ())
    assert form_values(stored, Step.HOME)["held_off_entity"] == entity
    assert home(stored) == stored  # an answer the page does not send keeps what is stored
    assert home(stored, held_off_entity=None) == before
    assert revision(stored) != revision(before)


def test_options_from_before_the_field_hold_nothing_off() -> None:
    settings, problems = settings_from_options({"heat": {"pump_entity_id": PUMP}})
    assert (settings.held_off.entity_id, problems) == (None, ())
    assert form_values({}, Step.HOME)["held_off_entity"] is None


@pytest.mark.parametrize(
    ("raw", "problem"),
    [
        ("binary_sensor.boiler_hold", "held_off"),
        ([HOLD], "held_off"),
        (5, "held_off"),
        ({"entity_id": "sensor.boiler_hold"}, "held_off.entity_id"),
        ({"entity_id": "binary_sensor."}, "held_off.entity_id"),
        ({"entity_id": [HOLD]}, "held_off.entity_id"),
        ({"entity_id": 1}, "held_off.entity_id"),
        ({"entity_id": True}, "held_off.entity_id"),
    ],
    ids=repr,
)
def test_a_wrong_stored_entity_is_named_and_holds_nothing_off(raw: object, problem: str) -> None:
    options = {"held_off": raw, "house": {"limit_k": 0.3}}
    cleaned, problems = clean_options(options)
    assert (cleaned, problems) == ({"house": {"limit_k": 0.3}}, (problem,))
    assert settings_from_options(options)[0].held_off.entity_id is None


@pytest.mark.parametrize(
    ("answer", "own", "expected"),
    [
        (None, (), None),
        (HOLD, (), None),
        ("switch.ours", ("switch.ours",), "own_entity"),
        ("sensor.boiler_hold", (), "wrong_entity"),
        ("boiler_hold", (), "wrong_entity"),
        (5, (), "wrong_entity"),
        ([HOLD], (), "wrong_entity"),
    ],
    ids=repr,
)
def test_what_the_field_of_the_hold_refuses(
    answer: object, own: tuple[str, ...], expected: str | None
) -> None:
    errors = form_errors({}, Step.HOME, {"held_off_entity": answer}, own_entities=own)
    assert errors == ({} if expected is None else {"held_off_entity": expected})


def test_the_revision_covers_the_zones() -> None:
    base = revision({})
    assert revision({"zones": {"a": {"way": "percent", "start_by": "together"}}}) != base
    assert revision({"house": {"limit_k": 0.4}}) != base
    assert revision({"house": {"hysteresis_w": 0}}) != base
    assert revision({"house": {"hysteresis_w": HOUSE.hysteresis_w}}) == base
    assert revision({"joining": ["a"], "level": "advanced", "zone": {"x": 1}}) == base


# --- many zones at once ---------------------------------------------------------------------------

BY_TEMPERATURE = {"set_to": "temperature"}
BY_TOGETHER = {"set_to": "together"}


def from_w(watts: object) -> dict[str, Any]:
    """The page of many answered "by power, also alone from"."""
    return {"set_to": "alone_from", "own_w": watts}


def ticked(*powers: object) -> list[ManyZone]:
    """Zones "z1", "z2", ... of these powers, each saying how much it asks for."""
    return [ManyZone(f"z{n}", power, True) for n, power in enumerate(powers, 1)]


@pytest.mark.parametrize(
    ("answers", "as_on_a_zones_page"),
    [
        (BY_TEMPERATURE, {"way": "temperature"}),
        (BY_TEMPERATURE | {"own_w": 300}, {"way": "temperature"}),
        (BY_TOGETHER, {"way": "percent", "start_by": "together"}),
        (BY_TOGETHER | {"own_w": 300}, {"way": "percent", "start_by": "together"}),
        (from_w(300), {"way": "percent", "start_by": "alone_from", "own_w": 300}),
        (
            {"set_to": "alone_from"},
            {"way": "percent", "start_by": "alone_from", "own_w": None},
        ),
    ],
    ids=repr,
)
def test_each_choice_of_many_says_what_a_zones_page_would(
    answers: dict[str, Any], as_on_a_zones_page: dict[str, Any]
) -> None:
    assert many_answers(answers) == as_on_a_zones_page


NOT_A_CHOICE: list[dict[str, Any]] = [
    {},
    {"own_w": 300},
    {"set_to": None},
    {"set_to": ""},
    {"set_to": "percent"},
    {"set_to": "helps"},
    {"set_to": "Temperature"},
    {"set_to": 1},
    {"set_to": True},
    {"set_to": ["together"]},
]


@pytest.mark.parametrize("answers", NOT_A_CHOICE, ids=repr)
def test_without_a_choice_of_the_three_nothing_is_said_or_applied(
    answers: dict[str, Any],
) -> None:
    options = {"zones": {"z1": {"way": "temperature"}}}
    assert many_answers(answers) == {}
    assert apply_many(options, ["z1", "z2"], answers) == options
    problem = many_problem(options, ticked(1000, 1000), answers, 1500)
    assert problem is not None
    assert (problem.key, problem.code) == ("set_to", OptionError.NOT_CHOSEN)
    assert problem.zones == ()


@pytest.mark.parametrize(
    "answers", [BY_TEMPERATURE, BY_TOGETHER, from_w(300)], ids=lambda a: a["set_to"]
)
def test_answers_that_fit_every_zone_have_no_problem(answers: dict[str, Any]) -> None:
    assert many_problem({}, ticked(1000, 2000, 500), answers, 1500) is None


@pytest.mark.parametrize("answers", [BY_TOGETHER, from_w(300), from_w(None)], ids=repr)
def test_by_power_each_zone_without_a_request_is_named(answers: dict[str, Any]) -> None:
    zones = [
        ManyZone("z1", 1000, False),
        ManyZone("z2", 1000, True),
        ManyZone("z3", 1000, None),  # not known: not refused
        ManyZone("z4", None, False),
    ]
    problem = many_problem({}, zones, answers, 1500)
    assert problem is not None
    assert (problem.key, problem.code) == ("set_to", OptionError.NO_PERCENT)
    assert [uid for uid, _, _ in problem.zones] == ["z1", "z4"]


def test_by_temperature_a_zone_without_a_request_or_a_power_is_fine() -> None:
    zones = [ManyZone("z1", None, False), ManyZone("z2", 1, None)]
    assert many_problem({}, zones, BY_TEMPERATURE | {"own_w": math.nan}, 100) is None


@pytest.mark.parametrize("answers", [{"set_to": "alone_from"}, from_w(None)], ids=repr)
def test_watts_of_many_not_written_in_are_asked_for(answers: dict[str, Any]) -> None:
    problem = many_problem({}, ticked(1000), answers, 1500)
    assert problem is not None
    assert (problem.key, problem.code, problem.zones) == ("own_w", OptionError.NOT_GIVEN, ())


@pytest.mark.parametrize(
    "watts",
    ["300", "", True, False, [300], math.nan, math.inf, -math.inf, 0, -1, 100_001, 10**400],
    ids=lambda w: repr(w)[:12],
)
def test_watts_of_many_off_the_range_are_refused_with_it(watts: object) -> None:
    problem = many_problem({}, ticked(1000), from_w(watts), None)
    assert problem is not None
    assert (problem.key, problem.code) == ("own_w", OptionError.OUT_OF_RANGE)
    assert dict(problem.values) == dict(zip(("low", "high"), OWN_RANGE[Way.PERCENT], strict=True))
    assert problem.zones == ()


@pytest.mark.parametrize("watts", [1, 100_000])
def test_both_ends_of_the_range_of_many_are_taken(watts: int) -> None:
    assert many_problem({}, ticked(None), from_w(watts), None) is None


@pytest.mark.parametrize(
    ("watts", "threshold", "fits"),
    [
        (399, 400, True),
        (400, 400, False),
        (401, 400, False),
        (400, 399.5, False),
        (900, None, True),
        (900, 0, True),
        (900, math.nan, True),
        (900, "400", True),
    ],
    ids=repr,
)
def test_watts_of_many_at_or_over_vts_threshold_are_needless(
    watts: int, threshold: object, fits: bool
) -> None:
    problem = many_problem({}, ticked(1000, 1000), from_w(watts), threshold)
    if fits:
        assert problem is None
        return
    assert problem is not None
    assert (problem.key, problem.code) == ("own_w", OptionError.OWN_NEEDLESS)
    assert dict(problem.values) == {"threshold": 400}


@pytest.mark.parametrize(
    ("power", "threshold", "watts", "code", "limit"),
    [
        (1000, None, 1, None, {}),
        (100_000, None, 1, None, {}),
        (1000, None, 1000, None, {}),
        (1000, None, 1001, OptionError.OWN_TOO_HIGH, {"high": 1000}),
        (1000, 1500, 1200, OptionError.OWN_TOO_HIGH, {"high": 1000}),
        (2000, 100, 99, None, {}),
        (None, 1500, 1200, None, {}),
        (1, 1500, 1200, None, {}),
        (0, 1500, 1200, None, {}),
        (math.nan, 1500, 1200, None, {}),
        ("1000", 1500, 1200, None, {}),
    ],
    ids=repr,
)
def test_watts_of_many_are_judged_by_each_zones_own_limits(
    power: object,
    threshold: object,
    watts: int,
    code: OptionError | None,
    limit: dict[str, int],
) -> None:
    problem = many_problem({}, ticked(power), from_w(watts), threshold)
    if code is None:
        assert problem is None
        return
    assert problem is not None
    assert (problem.key, problem.code) == ("own_w", OptionError.OWN_NOT_ALL)
    assert [(uid, why, dict(values)) for uid, why, values in problem.zones] == [("z1", code, limit)]


def test_every_zone_the_watts_do_not_fit_is_named_in_order() -> None:
    zones = ticked(2000, 500, 80, None, 1000)
    problem = many_problem({}, zones, from_w(600), None)
    assert problem is not None
    assert [(uid, why, dict(values)) for uid, why, values in problem.zones] == [
        ("z2", OptionError.OWN_TOO_HIGH, {"high": 500}),
        ("z3", OptionError.OWN_TOO_HIGH, {"high": 80}),
    ]


BEFORE: dict[str, dict[str, Any]] = {
    "none": {},
    "temperature": {"way": "temperature"},
    "own-limit": {"way": "temperature", "own_k": 0.5},
    "not-alone": {"way": "temperature", "may_call": False, "keep": "never"},
    "together": {"way": "percent", "start_by": "together"},
    "alone-from": {"way": "percent", "start_by": "alone_from", "own_w": 300},
    "helps": {"way": "percent", "start_by": "helps", "keep": "never"},
    "earlier-helps": {"way": "percent", "may_call": False},
    "broken": {"way": "sometimes", "own_k": "x", "keep": 3},
}
"""What a zone may have stored before."""
MANY_CHOICES: list[tuple[dict[str, Any], dict[str, Any]]] = [
    (BY_TEMPERATURE, {"way": "temperature"}),
    (BY_TOGETHER, {"way": "percent", "start_by": "together"}),
    (from_w(400), {"way": "percent", "start_by": "alone_from", "own_w": 400}),
]


@pytest.mark.parametrize(("many", "own_page"), MANY_CHOICES, ids=["temperature", "tog", "from"])
def test_many_gives_each_ticked_zone_what_its_own_page_would(
    many: dict[str, Any], own_page: dict[str, Any]
) -> None:
    options = {"zones": copy.deepcopy(BEFORE), "later_key": "x"}
    original = copy.deepcopy(options)
    ids = [uid for uid in BEFORE if uid != "alone-from"]
    ids.append("new")
    result = apply_many(options, ids, many)
    assert options == original  # never changed in place
    one_by_one = options
    for uid in ids:
        one_by_one = apply_zone(one_by_one, uid, own_page)
    assert result == one_by_one
    assert result["zones"]["alone-from"] == BEFORE["alone-from"]  # not ticked
    assert result["later_key"] == "x"
    assert apply_many(result, ids, many) == result  # twice changes nothing more


@pytest.mark.parametrize(
    ("before", "many", "after"),
    [
        ("own-limit", BY_TEMPERATURE, {"way": "temperature", "own_k": 0.5}),
        ("not-alone", BY_TEMPERATURE, {"way": "temperature", "may_call": False, "keep": "never"}),
        # never alone by power is replaced by the new answer, and what hung on it goes
        ("helps", BY_TEMPERATURE, {"way": "temperature"}),
        ("helps", BY_TOGETHER, {"way": "percent", "start_by": "together"}),
        ("alone-from", BY_TOGETHER, {"way": "percent", "start_by": "together"}),
        ("own-limit", BY_TOGETHER, {"way": "percent", "start_by": "together"}),
        ("not-alone", BY_TOGETHER, {"way": "percent", "start_by": "together"}),
        ("earlier-helps", BY_TOGETHER, {"way": "percent", "start_by": "together"}),
        ("alone-from", from_w(500), {"way": "percent", "start_by": "alone_from", "own_w": 500}),
    ],
    ids=repr,
)
def test_what_the_page_of_many_does_not_show_stays_where_it_belongs(
    before: str, many: dict[str, Any], after: dict[str, Any]
) -> None:
    options = {"zones": {"z1": BEFORE[before]}}
    assert apply_many(options, ["z1"], many) == {"zones": {"z1": after}}


def test_many_applied_to_no_zone_changes_nothing() -> None:
    options = {"zones": {"z1": {"way": "temperature"}}}
    assert apply_many(options, [], BY_TOGETHER) == options


def test_a_refusal_of_many_leaves_the_options_as_they_were() -> None:
    options = {"zones": {"z1": {"way": "temperature"}}}
    original = copy.deepcopy(options)
    assert many_problem(options, ticked(1000, 100), from_w(500), None) is not None
    assert options == original
