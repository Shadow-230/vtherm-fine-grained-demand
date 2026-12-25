"""The options: the table of fields, the conversions, what is stored, the checks of each form.

Written from plan-0.1 item E2 (§5, §6.2, §8.2), not from the code. ``options.py`` imports nothing of
Home Assistant: these tests judge what the runtime would run on (``Settings``), what is stored and
what the user is told (the error code on the form key).

Independent of the defaults (D7 changes them in ``core/params.py`` only): no test below asserts a
default's number. Every default is read at run time from the core's dataclasses; a value meant to
differ from its default is the default moved by a step inside its range; a relation between
defaults is asserted first, or ``defaults()`` is patched.
"""

from __future__ import annotations

import copy
import dataclasses
import math
from collections.abc import Callable, Mapping
from dataclasses import replace
from types import MappingProxyType
from typing import Any, NamedTuple

import pytest

from custom_components.vtherm_fine_grained_demand import options as options_module
from custom_components.vtherm_fine_grained_demand import runtime as runtime_module
from custom_components.vtherm_fine_grained_demand.core.params import (
    CheckParams,
    HouseParams,
    ReadingParams,
    ZoneParams,
    field_range,
    house_errors,
    reading_errors,
    zone_errors,
)
from custom_components.vtherm_fine_grained_demand.options import (
    ADVANCED_STEPS,
    ALONE,
    E2_KEYS,
    FIELDS,
    JOINING,
    LEVEL,
    LEVEL_ADVANCED,
    LEVEL_SIMPLE,
    NOT_SHOWN,
    POWER_OFF_SHARE,
    RESTORE,
    Group,
    OptionError,
    OptionField,
    Settings,
    Step,
    Unit,
    advanced_stored,
    all_errors,
    apply_form,
    clean_options,
    defaults,
    field_of,
    first_problem,
    form_errors,
    form_values,
    joining_of,
    merged,
    restore_advanced,
    settings_from_options,
    shown_range,
    to_shown,
    to_stored,
    with_may_call,
)

OOR = OptionError.OUT_OF_RANGE.value
NOT_BELOW = OptionError.NOT_BELOW_ON.value
CANON: dict[str, Any] = {"level": "simple", "alone": []}
NAN = math.nan

# --- the plan's table (§6.2.1): the contract, as data ---------------------------------------------


class Row(NamedTuple):
    step: Step
    key: str
    group: Group
    name: str
    unit: Unit | None  # None: a flag (the plan gives no unit)
    size: float | None
    flag: bool = False
    optional: bool = False


WHEN, REQ, CALL, STALE = (
    Step.WHEN,
    Step.ADVANCED_REQUESTS,
    Step.ADVANCED_CALL,
    Step.ADVANCED_STALE,
)
Z, H, R = Group.ZONE, Group.HOUSE, Group.READING
K, S, MIN, W, PCT, N = Unit.KELVIN, Unit.SECONDS, Unit.MINUTES, Unit.WATTS, Unit.PERCENT, Unit.COUNT

ROWS: tuple[Row, ...] = (
    Row(WHEN, "wait_on_k", Z, "wait_on_k", K, 0.05),
    Row(WHEN, "wait_min", Z, "wait_s", MIN, 1),
    Row(WHEN, "power_on_w", H, "power_on_w", W, 1, optional=True),
    Row(WHEN, "power_off_w", H, "power_off_w", W, 1, optional=True),
    Row(REQ, "request_on_pct", Z, "request_on", PCT, 1),
    Row(REQ, "request_off_pct", Z, "request_off", PCT, 1),
    Row(REQ, "wait_off_k", Z, "wait_off_k", K, 0.05),
    Row(REQ, "lasting", Z, "lasting", None, None, flag=True),
    Row(REQ, "lasting_on_pct", Z, "lasting_on", PCT, 1),
    Row(REQ, "lasting_off_pct", Z, "lasting_off", PCT, 1),
    Row(REQ, "partial_shortfall", Z, "partial_shortfall", None, None, flag=True),
    Row(REQ, "partial_on_k", Z, "partial_on_k", K, 0.05),
    Row(REQ, "partial_off_k", Z, "partial_off_k", K, 0.05),
    Row(REQ, "power_short_on_k", Z, "power_short_on_k", K, 0.05),
    Row(REQ, "power_short_off_k", Z, "power_short_off_k", K, 0.05),
    Row(REQ, "zone_persist_s", Z, "persist_s", S, 10),
    Row(REQ, "opening_s", Z, "opening_s", S, 10),
    Row(CALL, "call_on", H, "call_on", N, 0.5),
    Row(CALL, "call_off", H, "call_off", N, 0.5),
    Row(CALL, "call_persist_s", H, "persist_s", S, 10),
    Row(STALE, "stale_cycles", R, "stale_cycles", N, 0.5),
    Row(STALE, "stale_default_min", R, "stale_default_s", MIN, 5),
    Row(STALE, "stale_max_min", R, "stale_max_s", MIN, 10),
)
ROW = {row.key: row for row in ROWS}
KEYS = [row.key for row in ROWS]
PLAIN = [row for row in ROWS if not row.optional]
PLAIN_KEYS = [row.key for row in PLAIN]
NUMERIC = [row for row in ROWS if not row.flag]
NUMERIC_KEYS = [row.key for row in NUMERIC]
FLAG_KEYS = [row.key for row in ROWS if row.flag]
ADVANCED_ROWS = [row for row in ROWS if row.step in ADVANCED_STEPS]
WHEN_ROWS = [row for row in ROWS if row.step is Step.WHEN]
FIELD_STEPS = [Step.WHEN, *ADVANCED_STEPS]

CORE: dict[Group, Any] = {Z: ZoneParams, H: HouseParams, R: ReadingParams}
CORE_CHECK: dict[Group, Callable[[Any], list[str]]] = {
    Z: zone_errors,
    H: house_errors,
    R: reading_errors,
}
NOT_SHOWN_EXPECTED = {
    (Z, "weight"),
    (Z, "level2_shortfall_k"),
    (Z, "level3_shortfall_k"),
    (Z, "level_s"),
    (Z, "level_release_k"),
}


# --- helpers: the reference conversions and values, from the core (never a default's number) ------


def ref_stored(unit: Unit | None, shown: float) -> float:
    if unit is PCT:
        return shown / 100
    if unit is MIN:
        return shown * 60
    return shown


def ref_shown(unit: Unit | None, stored: float) -> float:
    if unit is PCT:
        return round(stored * 100, 6)
    if unit is MIN:
        return round(stored / 60, 6)
    return stored


def default_of(row: Row) -> Any:
    """The core's default, in the core's unit (None for an empty power value)."""
    return getattr(CORE[row.group](), row.name)


def default_shown_of(row: Row) -> Any:
    default = default_of(row)
    if row.flag or default is None:
        return default
    return ref_shown(row.unit, default)


def bounds(row: Row) -> tuple[float, float]:
    """The shown range: the core's range through the reference conversion."""
    found = field_range(CORE[row.group], row.name)
    assert found is not None
    return ref_shown(row.unit, found[0]), ref_shown(row.unit, found[1])


def moved(row: Row) -> Any:
    """A shown value that differs from the default and is valid on its own: the default moved by
    one or more steps inside its range (a flag: the opposite)."""
    default = default_of(row)
    if row.flag:
        return not default
    assert default is not None, row.key
    found = field_range(CORE[row.group], row.name)
    assert found is not None
    base = ref_shown(row.unit, default)
    assert row.size is not None
    for k in (1, -1, 2, -2, 3, -3):
        shown = round(base + k * row.size, 6)
        stored = ref_stored(row.unit, shown)
        if not found[0] <= stored <= found[1] or stored == default:
            continue
        if CORE_CHECK[row.group](replace(CORE[row.group](), **{row.name: stored})) == []:
            return shown
    raise AssertionError(f"no valid value near the default of {row.key}")


def moved_stored(row: Row) -> Any:
    shown = moved(row)
    return shown if row.flag else ref_stored(row.unit, shown)


def opts(
    *,
    level: str = LEVEL_SIMPLE,
    alone: tuple[str, ...] = (),
    zone: Mapping[str, Any] | None = None,
    house: Mapping[str, Any] | None = None,
    reading: Mapping[str, Any] | None = None,
    **extra: Any,
) -> dict[str, Any]:
    """Canonical options: a group only when non-empty, no value equal to its default."""
    out: dict[str, Any] = {"level": level, "alone": sorted(set(alone))}
    for group, values in ((Z, zone), (H, house), (R, reading)):
        kept = {
            name: value
            for name, value in (values or {}).items()
            if value != getattr(CORE[group](), name)
        }
        if kept:
            out[group.value] = kept
    out.update(extra)
    return out


def with_value(row: Row, stored: Any, **more: Any) -> dict[str, Any]:
    """Canonical options holding one stored value (in the core's unit)."""
    return opts(**{row.group.value: {row.name: stored}}, **more)


ROW_FIELD: dict[str, OptionField] = {field.key: field for field in FIELDS}
"""The module's own fields by form key (a key it lacks fails the test that asks for it)."""


@pytest.fixture
def patch_defaults(monkeypatch: pytest.MonkeyPatch) -> Callable[..., None]:
    """Make ``defaults()`` return the core's defaults with some fields moved (D7 in one place)."""

    def patch(
        zone: Mapping[str, Any] | None = None,
        house: Mapping[str, Any] | None = None,
        reading: Mapping[str, Any] | None = None,
    ) -> None:
        groups = {
            Z: replace(ZoneParams(), **(zone or {})),
            H: replace(HouseParams(), **(house or {})),
            R: replace(ReadingParams(), **(reading or {})),
        }
        monkeypatch.setattr(options_module, "defaults", lambda: dict(groups))

    return patch


# --- the names of the contract --------------------------------------------------------------------


def test_the_constants_are_the_plans() -> None:
    assert (LEVEL, LEVEL_SIMPLE, LEVEL_ADVANCED) == ("level", "simple", "advanced")
    assert ALONE == "alone"
    assert RESTORE == "restore_defaults"
    assert POWER_OFF_SHARE == 0.7
    assert frozenset({"level", "alone", "zone", "house", "reading"}) == E2_KEYS


def test_the_enums_hold_the_texts_the_translations_key_on() -> None:
    assert {member.value for member in Group} == {"zone", "house", "reading"}
    assert {member.name: member.value for member in Step} == {
        "GENERAL": "general",
        "ZONES": "zones",
        "WHEN": "when",
        "ADVANCED_REQUESTS": "advanced_requests",
        "ADVANCED_CALL": "advanced_call",
        "ADVANCED_STALE": "advanced_stale",
    }
    assert ADVANCED_STEPS == (
        Step.ADVANCED_REQUESTS,
        Step.ADVANCED_CALL,
        Step.ADVANCED_STALE,
    )
    assert {member.name: member.value for member in Unit} == {
        "PERCENT": "%",
        "KELVIN": "K",
        "SECONDS": "s",
        "MINUTES": "min",
        "WATTS": "W",
        "COUNT": "",
    }
    assert {member.name: member.value for member in OptionError} == {
        "OUT_OF_RANGE": "out_of_range",
        "NOT_BELOW_ON": "not_below_on",
        "WAIT_ABOVE_GRADE": "wait_above_grade",
        "WAIT_NOT_ABOVE_RELEASE": "wait_not_above_release",
        "STALE_DEFAULT_ABOVE_MAX": "stale_default_above_max",
        "POWER_OFF_WITHOUT_ON": "power_off_without_on",
        "POWER_ON_TOO_LOW": "power_on_too_low",
        "RESTORE_CONFLICT": "restore_conflict",
        "HIDDEN_CONFLICT": "hidden_conflict",
    }


def test_runtime_settings_is_the_options_settings() -> None:
    assert runtime_module.Settings is options_module.Settings
    assert Settings is options_module.Settings


def test_settings_keep_the_runtimes_fields_and_are_frozen() -> None:
    names = [field.name for field in dataclasses.fields(Settings)]
    assert names == ["zone", "house", "checks", "reading", "alone", "joining"]  # plan I §5.3
    settings = Settings()
    assert settings.alone == frozenset()
    assert settings.joining == frozenset()
    with pytest.raises(dataclasses.FrozenInstanceError):
        settings.alone = frozenset({"z1"})  # type: ignore[misc]
    with pytest.raises(dataclasses.FrozenInstanceError):
        settings.joining = frozenset({"z1"})  # type: ignore[misc]


def test_the_boiler_pick_and_the_start_settings_are_gone() -> None:
    """Item 3 removes them: the names, the setting and the check that belonged to them."""
    for gone in ("BOILER", "BOILER_DOMAINS", "valid_boiler_pick"):
        assert not hasattr(options_module, gone), gone
    assert not hasattr(OptionError, "START_DELAY_NEEDS_HOLD")
    assert "start_delay_needs_hold" not in {member.value for member in OptionError}
    assert not hasattr(Settings(), "boiler_entity_id")
    assert {f.name for f in dataclasses.fields(Settings)}.isdisjoint({"boiler_entity_id"})
    assert not {"start_delay_min", "settle_max_min"} & {item.key for item in FIELDS}
    assert not {"start_delay_s", "settle_max_s"} & {item.name for item in FIELDS}
    for key in ("start_delay_min", "settle_max_min", "boiler_entity_id"):
        assert field_of(key) is None


# --- completeness ---------------------------------------------------------------------------------


def test_every_core_field_is_in_exactly_one_of_fields_and_not_shown() -> None:
    """A field D7 or a later change adds fails here until it is placed."""
    shown = [(field.group, field.name) for field in FIELDS]
    assert len(shown) == len(set(shown)), "a field is listed twice"
    for group, owner in CORE.items():
        for core_field in dataclasses.fields(owner):
            pair = (group, core_field.name)
            assert (pair in shown) != (pair in NOT_SHOWN), f"{pair} must be in exactly one"
    known = {(group, f.name) for group, owner in CORE.items() for f in dataclasses.fields(owner)}
    assert set(shown) <= known
    assert set(NOT_SHOWN) <= known


def test_not_shown_is_the_plans_list() -> None:
    assert frozenset(NOT_SHOWN_EXPECTED) == frozenset(NOT_SHOWN)


def test_no_check_param_is_a_field_and_there_is_no_check_group() -> None:
    check_names = {field.name for field in dataclasses.fields(CheckParams)}
    assert not {field.name for field in FIELDS} & check_names
    assert not {name for _, name in NOT_SHOWN} & check_names
    assert {group.value for group in Group} == {"zone", "house", "reading"}


def test_the_form_keys_are_unique() -> None:
    keys = [field.key for field in FIELDS]
    assert len(keys) == len(set(keys))


def test_every_numeric_field_has_a_range() -> None:
    for field in FIELDS:
        found = field_range(CORE[field.group], field.name)
        if field.flag:
            assert found is None, field.key
            assert shown_range(field) is None, field.key
        else:
            assert found is not None, field.key
            assert shown_range(field) is not None, field.key


def test_every_field_belongs_to_when_or_an_advanced_step() -> None:
    for field in FIELDS:
        assert field.step in (Step.WHEN, *ADVANCED_STEPS), field.key


def test_the_table_is_the_plans_exactly_in_order() -> None:
    assert [(f.step, f.key, f.group, f.name, f.flag, f.optional) for f in FIELDS] == [
        (r.step, r.key, r.group, r.name, r.flag, r.optional) for r in ROWS
    ]


@pytest.mark.parametrize("key", KEYS)
def test_each_fields_unit_and_step_size_are_the_plans(key: str) -> None:
    row = ROW[key]
    field = ROW_FIELD[key]
    if not row.flag:
        assert field.unit is row.unit
        assert field.step_size == row.size


def test_only_the_power_pair_is_optional_and_only_two_fields_are_flags() -> None:
    assert [f.key for f in FIELDS if f.optional] == ["power_on_w", "power_off_w"]
    assert [f.key for f in FIELDS if f.flag] == ["lasting", "partial_shortfall"]


@pytest.mark.parametrize("key", KEYS)
def test_field_of_finds_each_key(key: str) -> None:
    found = field_of(key)
    assert isinstance(found, OptionField)
    assert found.key == key


@pytest.mark.parametrize(
    "key",
    [
        "",
        "nope",
        "persist_s",
        "wait_s",
        "level",
        "alone",
        "restore_defaults",
        "WAIT_MIN",
        " wait_min",
    ],
    ids=repr,
)
def test_field_of_is_none_for_what_is_not_a_form_key(key: str) -> None:
    """Negative: a core name that is not a form key, a made-up key, a general key, a wrong case."""
    assert field_of(key) is None


# --- defaults at run time (D7 in one place) -------------------------------------------------------


def test_defaults_are_fresh_instances_of_the_cores_classes() -> None:
    first, second = defaults(), defaults()
    assert first == second
    assert set(first) == {Z, H, R}
    assert first[Z] == ZoneParams()
    assert first[H] == HouseParams()
    assert first[R] == ReadingParams()
    for group in first:
        assert first[group] is not second[group]


def test_empty_options_read_as_the_defaults_without_a_problem() -> None:
    assert settings_from_options({}) == (Settings(), ())


def test_the_forms_show_the_cores_defaults() -> None:
    assert HouseParams().power_on_w is None  # the power criterion is off by default
    values = form_values({}, Step.WHEN)
    assert values["wait_min"] == ref_shown(MIN, ZoneParams().wait_s)
    assert values["wait_on_k"] == ZoneParams().wait_on_k
    assert values["power_on_w"] is None
    assert values["power_off_w"] is None


def test_a_changed_default_reaches_the_form_and_stores_nothing(
    patch_defaults: Callable[..., None],
) -> None:
    """D7 changes ``core/params.py`` only: the form follows ``defaults()``, and an answer equal to
    it is stored as nothing, so a later default reaches every entry that did not store the value."""
    patched = ZoneParams().wait_s + 60.0
    patch_defaults(zone={"wait_s": patched})
    assert form_values({}, Step.WHEN)["wait_min"] == ref_shown(MIN, patched)
    result = apply_form(CANON, Step.WHEN, {"wait_min": ref_shown(MIN, patched)})
    assert result == CANON
    # the old default is now a change from the default, and is stored
    old = ZoneParams().wait_s
    stored = apply_form(CANON, Step.WHEN, {"wait_min": ref_shown(MIN, old)})
    assert stored["zone"]["wait_s"] == old


@pytest.mark.parametrize("step", FIELD_STEPS, ids=lambda step: step.value)
def test_form_values_follow_the_defaults_when_nothing_is_stored(step: Step) -> None:
    values = form_values(CANON, step)
    expected_keys = [row.key for row in ROWS if row.step is step]
    assert set(values) == set(expected_keys)
    for row in ROWS:
        if row.step is step:
            assert values[row.key] == default_shown_of(row), row.key


def test_form_values_of_general_and_zones() -> None:
    assert form_values(CANON, Step.GENERAL) == {LEVEL: LEVEL_SIMPLE}
    assert form_values(opts(level=LEVEL_ADVANCED), Step.GENERAL) == {LEVEL: LEVEL_ADVANCED}
    assert form_values(CANON, Step.ZONES) == {ALONE: []}
    assert form_values(opts(alone=("b", "a")), Step.ZONES) == {ALONE: ["a", "b"]}


@pytest.mark.parametrize("key", PLAIN_KEYS)
def test_a_stored_value_shows_in_its_shown_unit(key: str) -> None:
    row = ROW[key]
    options = with_value(row, moved_stored(row))
    assert form_values(options, row.step)[key] == moved(row)


def test_the_stored_power_pair_shows_and_an_unstored_one_shows_none() -> None:
    options = opts(house={"power_on_w": 3000.0, "power_off_w": 2100.0})
    assert form_values(options, Step.WHEN)["power_on_w"] == 3000.0
    assert form_values(options, Step.WHEN)["power_off_w"] == 2100.0
    assert form_values(CANON, Step.WHEN)["power_on_w"] is None


# --- conversions ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("key", "shown", "stored"),
    [
        ("request_on_pct", 95, 0.95),
        ("request_off_pct", 7, 0.07),
        ("wait_min", 15, 900.0),
        ("wait_min", 2.5, 150.0),
        ("stale_default_min", 15, 900.0),
        ("opening_s", 30.0, 30.0),
        ("wait_on_k", 0.55, 0.55),
        ("call_on", 2.5, 2.5),
        ("power_on_w", 3000, 3000),
    ],
    ids=lambda value: str(value),
)
def test_to_stored_converts_to_the_cores_unit(key: str, shown: float, stored: float) -> None:
    result = to_stored(ROW_FIELD[key], shown)
    assert result == stored
    assert isinstance(result, float)


@pytest.mark.parametrize(
    ("key", "stored", "shown"),
    [
        ("request_on_pct", 0.95, 95.0),
        ("request_off_pct", 0.07, 7.0),
        ("wait_min", 900.0, 15.0),
        ("wait_min", 150.0, 2.5),
        ("wait_min", 1200.0, 20.0),
        ("opening_s", 30.0, 30.0),
        ("wait_on_k", 0.55, 0.55),
        ("call_off", 1.5, 1.5),
    ],
    ids=lambda value: str(value),
)
def test_to_shown_converts_from_the_cores_unit(key: str, stored: float, shown: float) -> None:
    assert to_shown(ROW_FIELD[key], stored) == shown


@pytest.mark.parametrize("key", NUMERIC_KEYS)
def test_the_conversions_round_trip(key: str) -> None:
    field = ROW_FIELD[key]
    for stored in field_range(CORE[ROW[key].group], ROW[key].name) or ():
        assert to_stored(field, to_shown(field, stored)) == pytest.approx(stored, rel=1e-9)


@pytest.mark.parametrize("key", NUMERIC_KEYS)
def test_shown_range_is_the_cores_range_through_the_conversion(key: str) -> None:
    row = ROW[key]
    low, high = bounds(row)
    assert shown_range(ROW_FIELD[key]) == (low, high)


def test_shown_range_of_the_percent_and_minute_fields() -> None:
    low, high = field_range(ZoneParams, "request_on") or (0.0, 0.0)
    assert shown_range(ROW_FIELD["request_on_pct"]) == (round(low * 100, 6), round(high * 100, 6))
    low, high = field_range(ZoneParams, "wait_s") or (0.0, 0.0)
    assert shown_range(ROW_FIELD["wait_min"]) == (round(low / 60, 6), round(high / 60, 6))
    assert shown_range(ROW_FIELD["lasting"]) is None
    assert shown_range(ROW_FIELD["partial_shortfall"]) is None


@pytest.mark.parametrize("step", [Step.WHEN, *ADVANCED_STEPS], ids=lambda step: step.value)
def test_unchanged_answers_store_nothing(step: Step) -> None:
    """What the form showed, sent back as it was (an empty field is absent), is canonical without
    groups: nothing equal to a default is stored."""
    shown = {key: value for key, value in form_values(CANON, step).items() if value is not None}
    assert apply_form(CANON, step, shown) == CANON


# --- apply_form -----------------------------------------------------------------------------------


def test_canonical_options_of_nothing() -> None:
    assert clean_options({}) == (CANON, ())


@pytest.mark.parametrize("key", PLAIN_KEYS)
def test_apply_form_stores_a_moved_value_in_the_cores_unit_in_its_group(key: str) -> None:
    row = ROW[key]
    result = apply_form(CANON, row.step, {key: moved(row)})
    stored = result[row.group.value][row.name]
    if row.flag:
        assert stored is moved(row)
    else:
        assert stored == pytest.approx(ref_stored(row.unit, moved(row)), rel=1e-9)
        assert isinstance(stored, float)
    # nothing else came with it, and no other group
    assert list(result[row.group.value]) == [row.name]
    assert {k for k in result if k not in ("level", "alone")} == {row.group.value}
    assert result["level"] == "simple"
    assert result["alone"] == []


@pytest.mark.parametrize("key", PLAIN_KEYS)
def test_apply_form_removes_a_value_set_back_to_its_default(key: str) -> None:
    row = ROW[key]
    stored = with_value(row, moved_stored(row))
    assert row.group.value in stored
    result = apply_form(stored, row.step, {key: default_shown_of(row)})
    assert result == CANON


@pytest.mark.parametrize("key", FLAG_KEYS)
def test_a_flag_set_to_not_its_default_is_stored_and_to_its_default_removed(key: str) -> None:
    row = ROW[key]
    default = default_of(row)
    assert isinstance(default, bool)
    stored = apply_form(CANON, row.step, {key: not default})
    assert stored[row.group.value][row.name] is (not default)
    assert apply_form(stored, row.step, {key: default}) == CANON


@pytest.mark.parametrize("key", PLAIN_KEYS)
def test_a_key_absent_from_the_answers_stays_as_stored(key: str) -> None:
    row = ROW[key]
    stored = with_value(row, moved_stored(row))
    other = next(r for r in PLAIN if r.step is row.step and r.key != key)
    result = apply_form(stored, row.step, {other.key: default_shown_of(other)})
    assert result == stored


def test_apply_form_takes_only_the_steps_own_keys() -> None:
    """Unknown answer keys, and the keys of other steps, are ignored."""
    answers = {
        "wait_min": moved(ROW["wait_min"]),
        "request_on_pct": moved(ROW["request_on_pct"]),
        "nope": 1,
        "level": LEVEL_ADVANCED,
        "alone": ["z1"],
        "restore_defaults": True,
    }
    result = apply_form(CANON, Step.WHEN, answers)
    assert result == with_value(ROW["wait_min"], moved_stored(ROW["wait_min"]))


def test_apply_form_does_not_change_its_inputs() -> None:
    options = opts(
        alone=("z1",),
        zone={"wait_s": moved_stored(ROW["wait_min"])},
        house={"power_on_w": 3000.0, "power_off_w": 2100.0},
        later_key={"nested": [1, 2]},
    )
    answers = {"wait_min": moved(ROW["wait_min"]), "power_on_w": 4000.0}
    before_options, before_answers = copy.deepcopy(options), copy.deepcopy(answers)
    apply_form(options, Step.WHEN, answers)
    assert options == before_options
    assert answers == before_answers
    general = {LEVEL: LEVEL_ADVANCED, RESTORE: True}
    before_general = copy.deepcopy(general)
    apply_form(options, Step.GENERAL, general)
    assert options == before_options
    assert general == before_general


def test_apply_form_keeps_an_unknown_top_level_key_and_the_other_groups() -> None:
    options = opts(
        alone=("z1",),
        house={"call_on": moved_stored(ROW["call_on"])},
        later_key="x",
    )
    result = apply_form(options, Step.WHEN, {"wait_min": moved(ROW["wait_min"])})
    assert result["later_key"] == "x"
    assert result["alone"] == ["z1"]
    assert result["house"] == options["house"]
    assert "wait_s" in result["zone"]


def test_the_power_start_alone_gives_the_stop_at_the_share_of_it() -> None:
    result = apply_form(CANON, Step.WHEN, {"power_on_w": 3000})
    assert result["house"] == {"power_on_w": 3000.0, "power_off_w": 2100.0}
    assert all(isinstance(value, float) for value in result["house"].values())


def test_the_computed_stop_is_at_least_one_watt() -> None:
    result = apply_form(CANON, Step.WHEN, {"power_on_w": 1})
    assert result["house"]["power_off_w"] == 1.0
    assert isinstance(result["house"]["power_off_w"], float)


def test_the_computed_stop_is_rounded_to_a_whole_watt() -> None:
    start = 1234.0
    result = apply_form(CANON, Step.WHEN, {"power_on_w": start})
    assert result["house"]["power_off_w"] == float(max(1.0, round(start * POWER_OFF_SHARE)))


def test_a_given_stop_is_stored_as_given() -> None:
    result = apply_form(CANON, Step.WHEN, {"power_on_w": 3000, "power_off_w": 2500})
    assert result["house"] == {"power_on_w": 3000.0, "power_off_w": 2500.0}


def test_no_start_removes_both_even_when_stored_before() -> None:
    stored = opts(house={"power_on_w": 3000.0, "power_off_w": 2100.0})
    result = apply_form(stored, Step.WHEN, {"wait_min": moved(ROW["wait_min"])})
    assert "house" not in result
    # a stop with no start is not kept either
    result = apply_form(stored, Step.WHEN, {"power_off_w": 2000})
    assert "house" not in result


def test_a_new_start_replaces_a_stored_pair() -> None:
    stored = opts(house={"power_on_w": 3000.0, "power_off_w": 2100.0})
    result = apply_form(stored, Step.WHEN, {"power_on_w": 5000})
    assert result["house"] == {"power_on_w": 5000.0, "power_off_w": 3500.0}


def test_other_steps_leave_the_power_pair_alone() -> None:
    stored = opts(house={"power_on_w": 3000.0, "power_off_w": 2100.0})
    result = apply_form(stored, Step.ADVANCED_CALL, {"call_on": moved(ROW["call_on"])})
    assert result["house"]["power_on_w"] == 3000.0
    assert result["house"]["power_off_w"] == 2100.0


@pytest.mark.parametrize(
    "bad",
    [NAN, math.inf, -math.inf, True, False, "5", None, [], 10**400, -(10**400)],
    ids=["nan", "inf", "-inf", "true", "false", "text", "none", "list", "huge", "-huge"],
)
@pytest.mark.parametrize("key", [k for k in NUMERIC_KEYS if k not in ("power_on_w", "power_off_w")])
def test_a_wrong_number_is_stored_as_given_for_form_errors_to_name(key: str, bad: Any) -> None:
    """Negative: nothing raises, nothing is converted; the checks name the key."""
    row = ROW[key]
    result = apply_form(CANON, row.step, {key: bad})
    stored = result[row.group.value][row.name]
    assert type(stored) is type(bad)
    assert stored is bad or stored == bad or (isinstance(bad, float) and math.isnan(stored))


@pytest.mark.parametrize("bad", ["true", 1, 0, 1.0, None, []], ids=repr)
@pytest.mark.parametrize("key", FLAG_KEYS)
def test_a_wrong_flag_is_stored_as_given(key: str, bad: Any) -> None:
    row = ROW[key]
    result = apply_form(CANON, row.step, {key: bad})
    stored = result[row.group.value][row.name]
    assert stored is bad or stored == bad
    assert type(stored) is type(bad)


# --- apply_form: General --------------------------------------------------------------------------


def rich_options() -> dict[str, Any]:
    """Options with a When-to-heat value, the power pair, a zone, and advanced values in every
    advanced step, and a key of E3's."""
    return opts(
        level=LEVEL_ADVANCED,
        alone=("z1",),
        zone={
            "wait_s": moved_stored(ROW["wait_min"]),
            "request_off": moved_stored(ROW["request_off_pct"]),
            "opening_s": moved_stored(ROW["opening_s"]),
        },
        house={
            "power_on_w": 3000.0,
            "power_off_w": 2100.0,
            "call_on": moved_stored(ROW["call_on"]),
            "persist_s": moved_stored(ROW["call_persist_s"]),
        },
        reading={"stale_cycles": moved_stored(ROW["stale_cycles"])},
        later_key="x",
    )


def test_general_sets_the_level_from_the_answer() -> None:
    assert apply_form(CANON, Step.GENERAL, {LEVEL: LEVEL_ADVANCED})["level"] == LEVEL_ADVANCED
    assert apply_form(opts(level=LEVEL_ADVANCED), Step.GENERAL, {LEVEL: LEVEL_SIMPLE}) == CANON


@pytest.mark.parametrize("bad", ["expert", "Simple", "", None, 5, True, ["advanced"]], ids=repr)
def test_general_ignores_a_level_that_is_not_one_of_the_two(bad: Any) -> None:
    """Negative: the level stays as it was; nothing raises."""
    before = opts(level=LEVEL_ADVANCED)
    assert apply_form(before, Step.GENERAL, {LEVEL: bad}) == before


def test_general_without_the_level_keeps_it() -> None:
    before = opts(level=LEVEL_ADVANCED)
    assert apply_form(before, Step.GENERAL, {}) == before


def test_restore_removes_every_advanced_value_and_keeps_the_rest() -> None:
    before = rich_options()
    result = apply_form(before, Step.GENERAL, {LEVEL: LEVEL_SIMPLE, RESTORE: True})
    assert result["level"] == LEVEL_SIMPLE
    assert result["alone"] == ["z1"]
    assert result["later_key"] == "x"
    assert result["zone"] == {"wait_s": before["zone"]["wait_s"]}
    assert result["house"] == {"power_on_w": 3000.0, "power_off_w": 2100.0}
    assert "reading" not in result
    assert not advanced_stored(result)


@pytest.mark.parametrize("not_a_tick", [False, None, 1, "true", 0, "", [True]], ids=repr)
def test_only_exactly_true_restores(not_a_tick: Any) -> None:
    """Negative: a box that is not exactly True restores nothing."""
    before = rich_options()
    result = apply_form(before, Step.GENERAL, {LEVEL: LEVEL_ADVANCED, RESTORE: not_a_tick})
    assert result == before


# --- form_errors: General -------------------------------------------------------------------------


def test_general_with_nothing_to_clash_has_no_error() -> None:
    assert form_errors(rich_options(), Step.GENERAL, {LEVEL: LEVEL_SIMPLE, RESTORE: True}) == {}
    assert form_errors(CANON, Step.GENERAL, {LEVEL: LEVEL_ADVANCED}) == {}


def test_a_restore_that_clashes_with_when_to_heat_is_refused_on_the_box(
    patch_defaults: Callable[..., None],
) -> None:
    """The restore would bring back a release (``wait_off_k``) that the stored shortfall
    (``wait_on_k``) no longer exceeds: refused, naming the box."""
    patch_defaults(zone={"wait_off_k": 0.5})
    # canonical against the patched defaults: both values differ from them
    options = {**CANON, "level": LEVEL_ADVANCED, "zone": {"wait_on_k": 0.4, "wait_off_k": 0.3}}
    assert 0.4 != ZoneParams().wait_on_k
    ticked = {LEVEL: LEVEL_SIMPLE, RESTORE: True}
    assert form_errors(options, Step.GENERAL, ticked) == {
        RESTORE: OptionError.RESTORE_CONFLICT.value
    }
    # the same answers without the tick are fine: nothing is restored
    unticked = {LEVEL: LEVEL_SIMPLE, RESTORE: False}
    assert form_errors(options, Step.GENERAL, unticked) == {}
    assert form_errors(options, Step.GENERAL, {LEVEL: LEVEL_SIMPLE}) == {}
    # and nothing was stored by asking
    assert options["zone"] == {"wait_on_k": 0.4, "wait_off_k": 0.3}


# --- form_errors: boundaries ----------------------------------------------------------------------


class Pair(NamedTuple):
    """An on/off pair of one step, with values inside both ranges."""

    step: Step
    on_key: str
    off_key: str
    on: float
    equal: float  # the off value equal to the on value
    below: float  # the off value just below it
    swapped: tuple[float, float] | None  # (on, off) the wrong way round, both inside their ranges


PAIRS = {
    "request": Pair(REQ, "request_on_pct", "request_off_pct", 50.0, 50.0, 49.0, None),
    "lasting": Pair(REQ, "lasting_on_pct", "lasting_off_pct", 30.0, 30.0, 29.0, (20.0, 40.0)),
    "partial": Pair(REQ, "partial_on_k", "partial_off_k", 0.5, 0.5, 0.45, (0.3, 0.8)),
    "power_short": Pair(REQ, "power_short_on_k", "power_short_off_k", 0.5, 0.5, 0.45, (0.2, 0.9)),
    "call": Pair(CALL, "call_on", "call_off", 2.0, 2.0, 1.5, (2.0, 3.0)),
}


@pytest.mark.parametrize("pair", list(PAIRS))
def test_an_off_value_equal_to_its_on_value_is_named_on_the_off_key(pair: str) -> None:
    p = PAIRS[pair]
    answers = {p.on_key: p.on, p.off_key: p.equal}
    assert form_errors(CANON, p.step, answers) == {p.off_key: NOT_BELOW}


@pytest.mark.parametrize("pair", list(PAIRS))
def test_an_off_value_just_below_its_on_value_is_fine(pair: str) -> None:
    p = PAIRS[pair]
    assert form_errors(CANON, p.step, {p.on_key: p.on, p.off_key: p.below}) == {}


@pytest.mark.parametrize("pair", [name for name, p in PAIRS.items() if p.swapped is not None])
def test_swapped_on_and_off_values_name_the_off_key(pair: str) -> None:
    """Contradictory: the values the wrong way round."""
    p = PAIRS[pair]
    assert p.swapped is not None
    answers = {p.on_key: p.swapped[0], p.off_key: p.swapped[1]}
    assert form_errors(CANON, p.step, answers) == {p.off_key: NOT_BELOW}


def test_an_off_value_typed_alone_is_judged_against_the_stored_on_value() -> None:
    row_on, row_off = ROW["call_on"], ROW["call_off"]
    assert form_errors(CANON, CALL, {"call_off": 5.0}) == {"call_off": NOT_BELOW}
    # the on value typed alone, over a stored off value above it: the off key is named
    stored = with_value(row_off, 2.5)
    assert form_errors(stored, CALL, {"call_on": 2.0}) == {"call_off": NOT_BELOW}
    assert row_on.step is CALL


def test_the_stale_default_may_equal_the_longest_age_and_not_exceed_it() -> None:
    assert form_errors(CANON, STALE, {"stale_default_min": 60, "stale_max_min": 60}) == {}
    assert form_errors(CANON, STALE, {"stale_default_min": 70, "stale_max_min": 60}) == {
        "stale_default_min": OptionError.STALE_DEFAULT_ABOVE_MAX.value
    }


def test_the_stale_default_typed_alone_is_judged_against_the_stored_longest_age() -> None:
    stored = with_value(ROW["stale_max_min"], 3600.0)
    assert form_errors(stored, STALE, {"stale_default_min": 90}) == {
        "stale_default_min": OptionError.STALE_DEFAULT_ABOVE_MAX.value
    }
    assert form_errors(stored, STALE, {"stale_default_min": 60}) == {}


def test_the_cold_zones_shortfall_may_equal_the_grade_and_not_exceed_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """D-35: the default grade (2 K) is the top of the wait's own range, so at the defaults the
    form takes nothing above it; the refusal is judged against a lower grade (1 K, the draft's)
    that ``defaults()`` is patched to give — the grade is not a field the form shows."""
    grade = ZoneParams().level2_shortfall_k
    release = ZoneParams().wait_off_k
    assert release < grade
    low, high = field_range(ZoneParams, "wait_on_k") or (0.0, 0.0)
    assert low <= grade <= high
    assert form_errors(CANON, Step.WHEN, {"wait_on_k": grade}) == {}
    assert grade == high  # nothing the form takes is above the default grade
    lower = {
        **options_module.defaults(),
        Z: replace(ZoneParams(), level2_shortfall_k=1.0, level3_shortfall_k=2.0),
    }
    monkeypatch.setattr(options_module, "defaults", lambda: dict(lower))
    assert form_errors(CANON, Step.WHEN, {"wait_on_k": 1.0}) == {}
    above = round(1.0 + 0.05, 6)
    assert above <= high
    assert form_errors(CANON, Step.WHEN, {"wait_on_k": above}) == {
        "wait_on_k": OptionError.WAIT_ABOVE_GRADE.value
    }


def test_the_release_must_stay_below_the_cold_zones_shortfall_across_steps() -> None:
    """``wait_off_k`` (Advanced) stored; When to heat answers a ``wait_on_k`` that does not leave
    room for it: the error is on ``wait_on_k``, naming the advanced release."""
    release = 0.5
    assert release <= ZoneParams().level2_shortfall_k
    low, high = field_range(ZoneParams, "wait_off_k") or (0.0, 0.0)
    assert low <= release <= high
    assert release != ZoneParams().wait_off_k
    stored = opts(zone={"wait_off_k": release})
    assert stored["zone"]["wait_off_k"] == release
    assert form_errors(stored, Step.WHEN, {"wait_on_k": 0.5}) == {
        "wait_on_k": OptionError.WAIT_NOT_ABOVE_RELEASE.value
    }
    assert form_errors(stored, Step.WHEN, {"wait_on_k": 0.55}) == {}


def test_the_same_pair_from_the_advanced_step_names_the_release() -> None:
    """The cold zone's shortfall stored; the release typed in Advanced reaches it."""
    shortfall = 0.5
    stored = opts(zone={"wait_on_k": shortfall})
    assert form_errors(stored, REQ, {"wait_off_k": 0.5}) == {"wait_off_k": NOT_BELOW}
    assert form_errors(stored, REQ, {"wait_off_k": 0.45}) == {}


def test_a_stale_release_error_of_another_value_does_not_remap() -> None:
    """The remap is for a ``wait_off_k`` that fails as ``NOT_BELOW_ON`` only: an out-of-range
    release stored is not blamed on When to heat's field."""
    stored = opts(zone={"wait_off_k": NAN})
    assert form_errors(stored, Step.WHEN, {"wait_on_k": 0.55}) == {}


def test_a_stop_without_a_start_is_named_alone() -> None:
    assert form_errors(CANON, Step.WHEN, {"power_off_w": 2000}) == {
        "power_off_w": OptionError.POWER_OFF_WITHOUT_ON.value
    }
    # nothing else, whatever else was typed beside it
    answers = {"power_off_w": 2000, "wait_min": 1, "wait_on_k": 99}
    assert form_errors(CANON, Step.WHEN, answers) == {
        "power_off_w": OptionError.POWER_OFF_WITHOUT_ON.value
    }


def test_a_stop_equal_to_the_start_is_named() -> None:
    assert form_errors(CANON, Step.WHEN, {"power_on_w": 3000, "power_off_w": 3000}) == {
        "power_off_w": NOT_BELOW
    }
    assert form_errors(CANON, Step.WHEN, {"power_on_w": 3000, "power_off_w": 3500}) == {
        "power_off_w": NOT_BELOW
    }
    assert form_errors(CANON, Step.WHEN, {"power_on_w": 3000, "power_off_w": 2999}) == {}


def test_a_start_of_one_watt_alone_leaves_no_room_for_the_stop() -> None:
    assert form_errors(CANON, Step.WHEN, {"power_on_w": 1}) == {
        "power_on_w": OptionError.POWER_ON_TOO_LOW.value
    }
    # with a stop given the same start is judged by the pair, not by the missing stop
    assert form_errors(CANON, Step.WHEN, {"power_on_w": 2}) == {}


def test_a_start_alone_is_fine_when_the_computed_stop_is_below_it() -> None:
    assert form_errors(CANON, Step.WHEN, {"power_on_w": 3000}) == {}
    assert form_errors(CANON, Step.WHEN, {"wait_min": moved(ROW["wait_min"])}) == {}


def test_a_start_below_the_range_is_out_of_range() -> None:
    assert form_errors(CANON, Step.WHEN, {"power_on_w": 0.5, "power_off_w": 1.0}) == {
        "power_on_w": OOR
    }
    # a start of half a watt with no stop is named on the start, one way or the other
    named = form_errors(CANON, Step.WHEN, {"power_on_w": 0.5})
    assert list(named) == ["power_on_w"]
    assert named["power_on_w"] in (OOR, OptionError.POWER_ON_TOO_LOW.value)


def test_the_power_range_ends_are_accepted() -> None:
    low, high = field_range(HouseParams, "power_on_w") or (0.0, 0.0)
    assert form_errors(CANON, Step.WHEN, {"power_on_w": high, "power_off_w": low}) == {}
    assert form_errors(CANON, Step.WHEN, {"power_on_w": high + 1, "power_off_w": low}) == {
        "power_on_w": OOR
    }
    assert form_errors(CANON, Step.WHEN, {"power_on_w": 3000, "power_off_w": high + 1}) == {
        "power_off_w": OOR
    }


def test_a_house_hold_of_zero_is_fine_now_that_the_start_delay_is_gone() -> None:
    """The rule "a start delay needs a hold" went with the delay: the hold (the power criterion's)
    stands alone, and an answer for the gone key is not a form key."""
    assert form_errors(CANON, CALL, {"call_persist_s": 0}) == {}
    stored = with_value(ROW["call_persist_s"], 0.0)
    assert stored["house"] == {"persist_s": 0.0}
    assert all_errors(stored) == {}
    assert first_problem(stored) is None
    assert form_errors(CANON, CALL, {"call_persist_s": 0, "start_delay_min": 1}) == {}
    assert "start_delay_min" not in form_values(CANON, CALL)
    assert "settle_max_min" not in form_values(CANON, CALL)


def test_an_error_of_another_steps_field_is_not_returned() -> None:
    """Stored errors in Advanced do not block When to heat, and the reverse."""
    broken = opts(
        zone={"request_on": 0.5, "request_off": 0.5}, house={"call_on": 2.0, "call_off": 2.0}
    )
    assert all_errors(broken)  # the stored state has errors …
    assert form_errors(broken, Step.WHEN, {"wait_min": moved(ROW["wait_min"])}) == {}
    assert form_errors(broken, STALE, {"stale_cycles": moved(ROW["stale_cycles"])}) == {}
    # … which belong to their own steps
    assert form_errors(broken, REQ, {"zone_persist_s": moved(ROW["zone_persist_s"])}) == {
        "request_off_pct": NOT_BELOW
    }
    assert form_errors(broken, CALL, {"call_persist_s": moved(ROW["call_persist_s"])}) == {
        "call_off": NOT_BELOW
    }


def numeric_bad_values(row: Row) -> dict[str, Any]:
    low, high = bounds(row)
    return {
        "below": low - 0.001,
        "above": high + 0.001,
        "nan": NAN,
        "inf": math.inf,
        "-inf": -math.inf,
        "bool": True,
        "text": "5",
        "none": None,
        "huge": 10**400,
    }


def bad_answers(row: Row, bad: Any) -> dict[str, Any]:
    """The answers of a step with one bad value; a power value comes with its partner so that only
    its own value can be wrong."""
    if row.key == "power_on_w":
        return {"power_on_w": bad, "power_off_w": 1000.0}
    if row.key == "power_off_w":
        return {"power_on_w": 3000.0, "power_off_w": bad}
    return {row.key: bad}


BAD_CASES = [
    (row.key, case)
    for row in NUMERIC
    for case in numeric_bad_values(row)
    if not (row.optional and case == "none")  # an empty power field means "off", not a wrong value
]


@pytest.mark.parametrize(("key", "case"), BAD_CASES, ids=[f"{k}-{c}" for k, c in BAD_CASES])
def test_a_wrong_number_is_out_of_range_on_its_key_and_nothing_else(key: str, case: str) -> None:
    """Negative: just below the minimum, just above the maximum, NaN, infinities, a bool, text,
    nothing, a whole number too large for a float."""
    row = ROW[key]
    bad = numeric_bad_values(row)[case]
    assert form_errors(CANON, row.step, bad_answers(row, bad)) == {key: OOR}


FLAG_CASES = [(key, bad) for key in FLAG_KEYS for bad in ("true", 1, 0, None, [])]


@pytest.mark.parametrize(("key", "bad"), FLAG_CASES, ids=[f"{k}-{b!r}" for k, b in FLAG_CASES])
def test_a_wrong_flag_is_out_of_range_on_its_key(key: str, bad: Any) -> None:
    row = ROW[key]
    assert form_errors(CANON, row.step, {key: bad}) == {key: OOR}


@pytest.mark.parametrize("key", PLAIN_KEYS)
def test_the_ends_of_every_range_are_accepted(key: str) -> None:
    """Positive: the shown range's ends, where no pair rule forbids them, give no error."""
    row = ROW[key]
    if row.flag:
        for value in (True, False):
            assert form_errors(CANON, row.step, {key: value}) == {}
        return
    shown = shown_range(ROW_FIELD[key])
    assert shown is not None
    low, high = bounds(row)
    assert shown == (low, high)
    for end in (low, high):
        errors = form_errors(CANON, row.step, {key: end})
        # an end may be refused by the pair or the grade it sits in, never as out of range
        assert errors.get(key) != OOR, (key, end)


# --- all_errors -----------------------------------------------------------------------------------


def test_all_errors_of_defaults_and_of_valid_options_is_empty() -> None:
    assert all_errors(CANON) == {}
    assert all_errors(rich_options()) == {}
    assert all_errors(opts(house={"power_on_w": 3000.0, "power_off_w": 2100.0})) == {}


def test_a_stored_start_without_a_stop_is_out_of_range_on_the_stop() -> None:
    assert all_errors(opts(house={"power_on_w": 3000.0})) == {"power_off_w": OOR}


def test_a_stored_stop_without_a_start_is_named_on_the_stop() -> None:
    assert all_errors(opts(house={"power_off_w": 2000.0})) == {
        "power_off_w": OptionError.POWER_OFF_WITHOUT_ON.value
    }


@pytest.mark.parametrize(
    ("house", "expected"),
    [
        ({"power_on_w": 3000.0, "power_off_w": 3000.0}, {"power_off_w": NOT_BELOW}),
        ({"power_on_w": 3000.0, "power_off_w": 4000.0}, {"power_off_w": NOT_BELOW}),
        ({"power_on_w": 0.5, "power_off_w": 1.0}, {"power_on_w": OOR}),
        ({"power_on_w": NAN, "power_off_w": 2000.0}, {"power_on_w": OOR}),
        ({"power_on_w": 3000.0, "power_off_w": NAN}, {"power_off_w": OOR}),
        ({"power_on_w": True, "power_off_w": 1.0}, {"power_on_w": OOR}),
        ({"power_on_w": 3000.0, "power_off_w": "2000"}, {"power_off_w": OOR}),
    ],
    ids=["equal", "swapped", "start-low", "start-nan", "stop-nan", "start-bool", "stop-text"],
)
def test_the_power_pair_in_all_errors(house: dict[str, Any], expected: dict[str, str]) -> None:
    assert all_errors({**CANON, "house": house}) == expected


@pytest.mark.parametrize("key", [row.key for row in PLAIN], ids=[row.key for row in PLAIN])
def test_all_errors_names_the_form_key_of_a_wrong_stored_value(key: str) -> None:
    """The key is the form's, not the core's name: ``wait_s`` is ``wait_min`` and the two
    ``persist_s`` are ``zone_persist_s`` and ``call_persist_s``."""
    row = ROW[key]
    wrong: Any = "wrong" if row.flag else NAN
    options = {**CANON, row.group.value: {row.name: wrong}}
    assert all_errors(options) == {key: OOR}


def test_all_errors_ignores_the_values_that_are_not_shown() -> None:
    """A stored weight or grade is not a form field: no key to name it on."""
    options = {
        **CANON,
        "zone": {
            "weight": NAN,
            "level2_shortfall_k": 99.0,
            "level3_shortfall_k": -1.0,
            "level_s": "x",
            "level_release_k": None,
        },
    }
    assert all_errors(options) == {}


@pytest.mark.parametrize("group", ["zone", "house", "reading"])
@pytest.mark.parametrize("bad", [[], None, "x", 5, True], ids=repr)
def test_a_group_that_is_not_a_mapping_makes_every_key_of_it_wrong(group: str, bad: Any) -> None:
    """Negative: nothing raises; each key of the group is out of range."""
    expected = {row.key: OOR for row in ROWS if row.group.value == group}
    assert all_errors({**CANON, group: bad}) == expected


def test_all_errors_does_not_change_its_input() -> None:
    options = {**CANON, "zone": {"request_on": 0.5, "request_off": 0.5}}
    before = copy.deepcopy(options)
    assert all_errors(options)
    assert options == before


def test_all_errors_never_drops_a_value() -> None:
    """Strict: the same stored value is named every time it is asked."""
    options = {**CANON, "zone": {"wait_s": 10.0}}
    assert all_errors(options) == all_errors(options) == {"wait_min": OOR}


# --- first_problem --------------------------------------------------------------------------------


def test_first_problem_is_none_when_nothing_is_wrong() -> None:
    assert first_problem(CANON) is None
    assert first_problem(rich_options()) is None
    assert first_problem(opts(level=LEVEL_ADVANCED)) is None


@pytest.mark.parametrize("level", [LEVEL_SIMPLE, LEVEL_ADVANCED])
def test_a_release_at_or_above_the_cold_shortfall_is_reported_on_when_to_heat(level: str) -> None:
    release = 0.9
    assert release > ZoneParams().wait_on_k
    assert release <= (field_range(ZoneParams, "wait_off_k") or (0.0, 0.0))[1]
    options = opts(level=level, zone={"wait_off_k": release})
    found = first_problem(options)
    assert found is not None
    step, errors = found
    assert step is Step.WHEN
    assert errors["wait_on_k"] == OptionError.WAIT_NOT_ABOVE_RELEASE.value


def test_a_when_error_comes_before_an_advanced_one() -> None:
    options = opts(
        level=LEVEL_ADVANCED, zone={"wait_s": 10.0, "request_on": 0.5, "request_off": 0.5}
    )
    assert first_problem(options) == (Step.WHEN, {"wait_min": OOR})


def test_an_advanced_error_at_the_advanced_level_opens_that_step() -> None:
    options = opts(level=LEVEL_ADVANCED, zone={"request_on": 0.5, "request_off": 0.5})
    assert first_problem(options) == (Step.ADVANCED_REQUESTS, {"request_off_pct": NOT_BELOW})
    options = opts(level=LEVEL_ADVANCED, house={"call_on": 2.0, "call_off": 2.0})
    assert first_problem(options) == (Step.ADVANCED_CALL, {"call_off": NOT_BELOW})
    options = opts(level=LEVEL_ADVANCED, reading={"stale_cycles": 99.0})
    assert first_problem(options) == (Step.ADVANCED_STALE, {"stale_cycles": OOR})


def test_the_advanced_steps_come_in_menu_order() -> None:
    options = opts(
        level=LEVEL_ADVANCED,
        house={"call_on": 2.0, "call_off": 2.0},
        reading={"stale_cycles": 99.0},
    )
    found = first_problem(options)
    assert found is not None
    assert found[0] is Step.ADVANCED_CALL


@pytest.mark.parametrize(
    "bad",
    [
        {"zone": {"request_on": 0.5, "request_off": 0.5}},
        {"house": {"call_on": 2.0, "call_off": 2.0}},
        {"reading": {"stale_cycles": 99.0}},
        {"zone": {"lasting": "true"}},
    ],
    ids=["requests", "call", "stale", "flag"],
)
def test_an_advanced_error_at_the_simple_level_goes_to_general_never_to_a_hidden_step(
    bad: dict[str, Any],
) -> None:
    """The step must be one the current menus offer: at the simple level, General says so."""
    options = {**CANON, **bad}
    assert first_problem(options) == (
        Step.GENERAL,
        {LEVEL: OptionError.HIDDEN_CONFLICT.value},
    )
    advanced = {**options, "level": LEVEL_ADVANCED}
    found = first_problem(advanced)
    assert found is not None
    assert found[0] in ADVANCED_STEPS


def test_a_when_error_at_the_simple_level_stays_on_when_to_heat() -> None:
    options = opts(zone={"wait_s": 10.0})
    assert first_problem(options) == (Step.WHEN, {"wait_min": OOR})


@pytest.mark.parametrize("group", ["zone", "house"])
@pytest.mark.parametrize("bad", [[], None], ids=repr)
def test_a_group_that_is_not_a_mapping_opens_when_to_heat_first(group: str, bad: Any) -> None:
    """Every key of the group is wrong, When to heat's included: it is the first step."""
    found = first_problem({**CANON, group: bad})
    assert found is not None
    assert found[0] is Step.WHEN
    assert set(found[1]) <= {row.key for row in WHEN_ROWS}


def test_the_power_pair_error_is_reported_on_when_to_heat() -> None:
    assert first_problem(opts(house={"power_off_w": 2000.0})) == (
        Step.WHEN,
        {"power_off_w": OptionError.POWER_OFF_WITHOUT_ON.value},
    )


# --- merged ---------------------------------------------------------------------------------------


def test_merged_takes_e2s_keys_from_the_flow_and_every_other_key_as_it_is_now() -> None:
    flow = {
        "level": LEVEL_ADVANCED,
        "alone": ["z1"],
        "zone": {"wait_s": 1500.0},
        "later_key": "the flow's copy",
        "gone": 1,
    }
    current = {
        "level": LEVEL_SIMPLE,
        "alone": ["z9"],
        "house": {"call_on": 2.0},
        "later_key": "as written meanwhile",
        "added": {"x": 2},
    }
    result = merged(flow, current)
    assert result == {
        "level": LEVEL_ADVANCED,
        "alone": ["z1"],
        "zone": {"wait_s": 1500.0},
        "later_key": "as written meanwhile",
        "added": {"x": 2},
    }
    # one the flow's copy has but the current options lost is not resurrected
    assert "gone" not in result
    # a group of E2's that the flow no longer has is not kept from the current options
    assert "house" not in result


def test_merged_does_not_change_its_inputs_and_accepts_a_read_only_mapping() -> None:
    flow = opts(alone=("z1",), later_key="old")
    current = MappingProxyType({"level": "simple", "later_key": "new"})
    before = copy.deepcopy(flow)
    result = merged(flow, current)
    assert flow == before
    assert result["later_key"] == "new"
    assert result["alone"] == ["z1"]


def test_merged_of_equal_options_is_the_same_options() -> None:
    options = rich_options()
    assert merged(options, options) == options


# --- clean_options --------------------------------------------------------------------------------


@pytest.mark.parametrize("raw", [None, [], "x", 5, True, ("level",), {"level"}], ids=repr)
def test_options_that_are_not_a_mapping_read_as_the_defaults(raw: Any) -> None:
    """Negative: wrong type — the defaults, one problem named ``options``, no crash."""
    assert clean_options(raw) == (CANON, ("options",))


def test_a_read_only_mapping_is_a_mapping() -> None:
    """Home Assistant hands over its options as a read-only mapping."""
    raw = MappingProxyType({"level": "advanced", "alone": ["z1"], "zone": MappingProxyType({})})
    assert clean_options(raw) == (opts(level=LEVEL_ADVANCED, alone=("z1",)), ())


@pytest.mark.parametrize(
    "level", ["expert", "Simple", "ADVANCED", "", None, 5, True, [], ["simple"]], ids=repr
)
def test_a_level_that_is_not_one_of_the_two_reads_as_simple(level: Any) -> None:
    assert clean_options({"level": level, "alone": []}) == (CANON, ("level",))


def test_an_absent_level_is_simple_without_a_problem() -> None:
    assert clean_options({"alone": ["z1"]}) == (opts(alone=("z1",)), ())


def test_an_absent_alone_is_empty_without_a_problem() -> None:
    assert clean_options({"level": "advanced"}) == (opts(level=LEVEL_ADVANCED), ())


@pytest.mark.parametrize(
    "alone", ["z1", {"z1": 1}, 5, None, True, {"z1"}, frozenset({"z1"})], ids=repr
)
def test_alone_that_is_not_a_list_reads_as_empty(alone: Any) -> None:
    assert clean_options({"level": "simple", "alone": alone}) == (CANON, ("alone",))


def test_alone_items_that_are_not_names_are_dropped_and_the_rest_sorted_and_merged() -> None:
    raw = {"alone": [1, "", None, "z2", "z1", "z1", ["z3"], 2.5, True]}
    assert clean_options(raw) == (opts(alone=("z1", "z2")), ("alone",))


def test_alone_duplicates_and_order_are_cleaned_without_a_problem() -> None:
    assert clean_options({"alone": ("z2", "z1", "z2")}) == (opts(alone=("z1", "z2")), ())


@pytest.mark.parametrize("group", ["zone", "house", "reading"])
@pytest.mark.parametrize("bad", [[], "x", None, 5, True, ("a",)], ids=repr)
def test_a_group_that_is_not_a_mapping_is_dropped_with_its_name(group: str, bad: Any) -> None:
    assert clean_options({"level": "simple", "alone": [], group: bad}) == (CANON, (group,))


def test_a_group_that_is_empty_is_dropped_without_a_problem() -> None:
    raw = {"level": "simple", "alone": [], "zone": {}, "house": {}, "reading": {}}
    assert clean_options(raw) == (CANON, ())


@pytest.mark.parametrize("name", sorted(name for _, name in NOT_SHOWN_EXPECTED))
def test_a_value_that_is_not_shown_is_dropped_with_its_name(name: str) -> None:
    """Negative: the weight, the grades, the grade's hold and release are not stored by E2 — a
    weight 0 would never count a zone and must never reach the runtime."""
    raw = {**CANON, "zone": {name: 0.0 if name == "weight" else 2.0}}
    assert clean_options(raw) == (CANON, (f"zone.{name}",))


def test_a_weight_of_zero_never_reaches_the_runtime() -> None:
    settings, problems = settings_from_options({"zone": {"weight": 0}})
    assert problems == ("zone.weight",)
    assert settings.zone == ZoneParams()
    assert settings.zone.weight != 0


@pytest.mark.parametrize(
    ("group", "name"),
    [
        ("zone", "nope"),
        ("zone", ""),
        ("zone", "Wait_s"),
        ("zone", "wait_min"),  # a form key stored by mistake
        ("zone", "request_on_pct"),
        ("zone", "zone_persist_s"),
        ("house", "call_persist_s"),
        ("house", "wait_s"),  # a zone name in the house
        ("zone", "call_on"),  # a house name in the zone
        ("reading", "persist_s"),
        ("house", "rogue_share"),  # a check's name: not an option in 0.1
        ("zone", "rogue_share"),
    ],
    ids=lambda value: repr(value),
)
def test_a_name_that_is_not_a_field_of_that_group_is_dropped_with_its_name(
    group: str, name: str
) -> None:
    raw = {**CANON, group: {name: 10}}
    assert clean_options(raw) == (CANON, (f"{group}.{name}",))


def test_a_non_string_key_in_a_group_is_dropped_without_a_crash() -> None:
    cleaned, problems = clean_options({**CANON, "zone": {5: 1.0, None: 2.0}})
    assert cleaned == CANON
    assert len(problems) == 2
    assert all(p.startswith("zone.") for p in problems)


WRONG_NUMBERS = {
    "nan": NAN,
    "true": True,
    "false": False,
    "text": "0.9",
    "huge": 10**400,
    "none": None,
    "list": [1],
}
CLEAN_CASES = [
    (row.key, kind)
    for row in NUMERIC
    for kind in WRONG_NUMBERS
    if not (row.optional and kind == "none")  # None is the empty power value: the default
]


@pytest.mark.parametrize(("key", "kind"), CLEAN_CASES, ids=[f"{k}-{n}" for k, n in CLEAN_CASES])
def test_a_wrong_stored_number_is_dropped_with_its_name(key: str, kind: str) -> None:
    """Negative: NaN, a bool (also where it equals a default: ``True == 1.0``), text, a number too
    large for a float, nothing, a list — back to the default, named ``<group>.<name>``."""
    row = ROW[key]
    raw = {**CANON, row.group.value: {row.name: WRONG_NUMBERS[kind]}}
    assert clean_options(raw) == (CANON, (f"{row.group.value}.{row.name}",))


FLAG_CLEAN_CASES = [(key, bad) for key in FLAG_KEYS for bad in ("true", 1, 0, 1.0, 0.0, None, [])]


@pytest.mark.parametrize(
    ("key", "bad"), FLAG_CLEAN_CASES, ids=[f"{k}-{b!r}" for k, b in FLAG_CLEAN_CASES]
)
def test_a_stored_flag_that_is_not_a_bool_is_dropped_with_its_name(key: str, bad: Any) -> None:
    """Negative: ``1`` is not ``True`` (and ``True == 1``): only a real bool is a flag."""
    row = ROW[key]
    raw = {**CANON, row.group.value: {row.name: bad}}
    assert clean_options(raw) == (CANON, (f"{row.group.value}.{row.name}",))


@pytest.mark.parametrize("key", PLAIN_KEYS)
def test_a_value_equal_to_its_default_is_removed_without_a_problem(key: str) -> None:
    row = ROW[key]
    raw = {**CANON, row.group.value: {row.name: default_of(row)}}
    assert clean_options(raw) == (CANON, ())


@pytest.mark.parametrize("key", PLAIN_KEYS)
def test_a_valid_stored_value_is_kept(key: str) -> None:
    row = ROW[key]
    raw = with_value(row, moved_stored(row))
    assert clean_options(raw) == (raw, ())


def test_a_pair_that_clashes_drops_the_off_value_and_keeps_the_on_value() -> None:
    assert 0.4 != ZoneParams().lasting_on
    assert 0.4 != ZoneParams().lasting_off
    raw = {**CANON, "zone": {"lasting_on": 0.4, "lasting_off": 0.4}}
    cleaned, problems = clean_options(raw)
    assert cleaned == opts(zone={"lasting_on": 0.4})
    assert problems == ("zone.lasting_off",)


def test_a_partner_is_dropped_when_the_core_names_a_value_that_is_not_stored() -> None:
    """``stale_max_s`` at the bottom of its range with the default ``stale_default_s`` above it:
    the check names the default (not stored), so the stored partner goes."""
    low = (field_range(ReadingParams, "stale_max_s") or (0.0, 0.0))[0]
    assert ReadingParams().stale_default_s > low
    other = moved_stored(ROW["stale_cycles"])
    raw = {**CANON, "reading": {"stale_max_s": low, "stale_cycles": other}}
    cleaned, problems = clean_options(raw)
    assert cleaned == opts(reading={"stale_cycles": other})
    assert problems == ("reading.stale_max_s",)


def test_a_stored_stop_without_a_start_is_dropped() -> None:
    assert clean_options({**CANON, "house": {"power_off_w": 2000.0}}) == (
        CANON,
        ("house.power_off_w",),
    )


def test_a_stored_start_without_a_stop_is_dropped() -> None:
    assert clean_options({**CANON, "house": {"power_on_w": 3000.0}}) == (
        CANON,
        ("house.power_on_w",),
    )


def test_a_stored_stop_not_below_its_start_is_dropped_first_and_no_half_pair_remains() -> None:
    raw = {**CANON, "house": {"power_on_w": 3000.0, "power_off_w": 3000.0}}
    cleaned, problems = clean_options(raw)
    assert problems[0] == "house.power_off_w"
    assert set(problems) <= {"house.power_off_w", "house.power_on_w"}
    # both or neither remain, and what remains passes
    assert set(cleaned.get("house", {})) in (set(), {"power_on_w", "power_off_w"})
    assert all_errors(cleaned) == {}


def test_a_stored_hold_of_zero_stands_alone() -> None:
    raw = {**CANON, "house": {"persist_s": 0.0}}
    assert clean_options(raw) == (opts(house={"persist_s": 0.0}), ())


def test_a_clash_drops_the_off_value_only_and_the_rest_of_the_group_stays() -> None:
    raw = {**CANON, "zone": {"request_on": 0.5, "request_off": 0.5, "lasting_on": 0.4}}
    cleaned, problems = clean_options(raw)
    assert problems == ("zone.request_off",)
    assert cleaned == opts(zone={"request_on": 0.5, "lasting_on": 0.4})
    assert all_errors(cleaned) == {}


def test_a_stored_on_value_the_default_off_value_now_reaches_is_dropped_as_the_partner(
    patch_defaults: Callable[..., None],
) -> None:
    """The check names the default (not stored): the stored partner goes, and is named."""
    patch_defaults(zone={"wait_off_k": 0.5})
    low = (field_range(ZoneParams, "wait_on_k") or (0.0, 0.0))[0]
    assert low < 0.5
    raw = {**CANON, "zone": {"wait_on_k": low}}
    assert clean_options(raw) == (CANON, ("zone.wait_on_k",))


def test_an_unknown_top_level_key_is_kept_without_a_problem() -> None:
    raw = {**CANON, "later_key": {"a": [1]}, "boiler": "x"}
    assert clean_options(raw) == (raw, ())


def test_the_problems_come_in_the_plans_order_each_once() -> None:
    raw = {
        "level": "x",
        "alone": "z",
        "zone": {"weight": 0},
        "house": [],
        "reading": {"stale_cycles": NAN},
    }
    cleaned, problems = clean_options(raw)
    assert cleaned == CANON
    assert problems == ("level", "alone", "zone.weight", "house", "reading.stale_cycles")


def test_several_dropped_fields_of_a_group_are_each_named_once() -> None:
    raw = {**CANON, "zone": {"nope": 1, "weight": 0, "wait_min": 3}}
    cleaned, problems = clean_options(raw)
    assert cleaned == CANON
    assert sorted(problems) == ["zone.nope", "zone.wait_min", "zone.weight"]


def test_clean_options_does_not_change_its_input() -> None:
    raw = {"level": "x", "alone": [2, "b", "a"], "zone": {"weight": 0, "wait_s": 10.0}}
    before = copy.deepcopy(raw)
    clean_options(raw)
    assert raw == before


HAND_EDITS: list[Any] = [
    None,
    "x",
    {},
    {"level": "x"},
    {"alone": "z1"},
    {"alone": [1, "", "b", "a", "a"]},
    {"zone": {"weight": 0, "request_off": 0.9}, "level": "x"},
    {"zone": {"request_on": 0.5, "request_off": 0.5}},
    {"zone": {"wait_on_k": 0.4, "wait_off_k": 0.45}},
    {"zone": {"lasting": 1, "partial_shortfall": "yes"}},
    {"zone": {"wait_s": "1200"}, "house": {"call_on": True}},
    {"house": {"power_on_w": 3000.0}},
    {"house": {"power_off_w": 2000.0}},
    {"house": {"persist_s": 0.0, "start_delay_s": 60.0}},
    {"zone": {"settle_max_s": 600.0, "wait_s": 1500.0}, "boiler_entity_id": "switch.a"},
    {"mode": "control"},
    {"mode": "observe"},
    {"mode": "CONTROL", "level": "advanced"},
    {"mode": ["control"], "zone": {"nope": 1}},
    {"house": {"power_on_w": 3000.0, "power_off_w": 5000.0}},
    {"reading": {"stale_max_s": 600.0}},
    {"reading": {"stale_cycles": NAN, "stale_default_s": math.inf}},
    {"zone": [], "house": "x", "reading": None},
    {"zone": {"nope": 1, "wait_min": 10}},
    {"level": "advanced", "alone": ["z1"], "later_key": {"a": 1}},
]
HAND_IDS = [f"hand-{i}" for i in range(len(HAND_EDITS))]


@pytest.mark.parametrize("raw", HAND_EDITS, ids=HAND_IDS)
def test_cleaned_options_are_a_fixed_point_with_no_problem(raw: Any) -> None:
    cleaned, _ = clean_options(raw)
    assert clean_options(cleaned) == (cleaned, ())


@pytest.mark.parametrize("raw", HAND_EDITS, ids=HAND_IDS)
def test_cleaned_options_pass_every_check_and_judge_with_valid_settings(raw: Any) -> None:
    """Whatever was stored, what the runtime gets is valid: nothing wrong is decided on."""
    cleaned, problems = clean_options(raw)
    assert all_errors(cleaned) == {}
    assert first_problem(cleaned) is None
    settings, settings_problems = settings_from_options(raw)
    assert settings_problems == problems
    assert zone_errors(settings.zone) == []
    assert house_errors(settings.house) == []
    assert reading_errors(settings.reading) == []
    assert settings.checks == CheckParams()
    assert settings.zone.weight == ZoneParams().weight


# --- settings_from_options ------------------------------------------------------------------------


def test_settings_from_options_fill_the_right_dataclasses_in_the_cores_units() -> None:
    wait = ZoneParams().wait_s + 60.0
    opening = ZoneParams().opening_s + 30.0
    hold = HouseParams().persist_s + 60.0
    zone_hold = ZoneParams().persist_s + 60.0
    cycles = ReadingParams().stale_cycles + 1.0
    raw = {
        "level": "advanced",
        "alone": ["z2", "z1", "z1"],
        "zone": {"wait_s": wait, "opening_s": opening, "persist_s": zone_hold},
        "house": {"persist_s": hold},
        "reading": {"stale_cycles": cycles},
        "later_key": "x",
    }
    settings, problems = settings_from_options(raw)
    assert problems == ()
    assert settings == Settings(
        zone=replace(ZoneParams(), wait_s=wait, opening_s=opening, persist_s=zone_hold),
        house=replace(HouseParams(), persist_s=hold),
        checks=CheckParams(),
        reading=replace(ReadingParams(), stale_cycles=cycles),
        alone=frozenset({"z1", "z2"}),
    )
    assert isinstance(settings.alone, frozenset)
    # the two persist_s are not mixed up
    assert settings.zone.persist_s == zone_hold
    assert settings.house.persist_s == hold


def test_settings_carry_the_power_pair() -> None:
    settings, problems = settings_from_options(
        opts(house={"power_on_w": 3000.0, "power_off_w": 2100.0})
    )
    assert problems == ()
    assert settings.house.power_on_w == 3000.0
    assert settings.house.power_off_w == 2100.0


def test_settings_of_nothing_are_the_defaults() -> None:
    assert settings_from_options(MappingProxyType({})) == (Settings(), ())


def test_settings_problems_are_passed_through() -> None:
    raw = {"level": "x", "zone": {"weight": 0}, "alone": 5}
    assert (
        settings_from_options(raw)[1] == clean_options(raw)[1] == ("level", "alone", "zone.weight")
    )


# --- advanced_stored, restore_advanced, meaningful ------------------------------------------------


def test_nothing_advanced_is_stored_in_the_defaults() -> None:
    assert advanced_stored(CANON) is False
    assert advanced_stored(opts(alone=("z1",), later_key=1)) is False


@pytest.mark.parametrize("key", [row.key for row in ADVANCED_ROWS])
def test_a_stored_advanced_field_is_advanced_stored(key: str) -> None:
    row = ROW[key]
    assert advanced_stored(with_value(row, moved_stored(row))) is True


@pytest.mark.parametrize("key", [row.key for row in WHEN_ROWS if not row.optional])
def test_a_stored_when_field_is_not_advanced_stored(key: str) -> None:
    row = ROW[key]
    assert advanced_stored(with_value(row, moved_stored(row))) is False


def test_the_power_pair_and_zones_and_the_level_are_not_advanced() -> None:
    options = opts(
        level=LEVEL_ADVANCED, alone=("z1",), house={"power_on_w": 3000.0, "power_off_w": 2100.0}
    )
    assert advanced_stored(options) is False


def test_restore_advanced_removes_exactly_the_advanced_fields() -> None:
    before = rich_options()
    after = restore_advanced(before)
    assert after == opts(
        level=LEVEL_ADVANCED,
        alone=("z1",),
        zone={"wait_s": before["zone"]["wait_s"]},
        house={"power_on_w": 3000.0, "power_off_w": 2100.0},
        later_key="x",
    )
    assert advanced_stored(after) is False


@pytest.mark.parametrize("key", [row.key for row in ADVANCED_ROWS])
def test_restore_advanced_removes_each_advanced_field(key: str) -> None:
    row = ROW[key]
    assert restore_advanced(with_value(row, moved_stored(row))) == CANON


def test_restore_advanced_does_not_change_its_input_and_is_idempotent() -> None:
    before = rich_options()
    snapshot = copy.deepcopy(before)
    once = restore_advanced(before)
    assert before == snapshot
    assert restore_advanced(once) == once
    assert restore_advanced(CANON) == CANON


def test_meaningful_is_gone() -> None:
    """§17.7: the options flow never reloads, so nothing compares what changed any more."""
    assert not hasattr(options_module, "meaningful")


# --- no mode (plan-0.1-g D-7): once set up, the plugin controls ---------------------------------
#
# There is no observing mode and no mode setting. An older or hand-made stored ``mode`` is an
# unknown top-level key like any other: kept as it is, no problem named, no setting changed, never
# a form field, and no crash whatever it holds.

STRAY_MODES: list[Any] = [
    "observe",
    "control",
    "Control",
    "OBSERVE",
    "monitor",
    "",
    None,
    True,
    False,
    0,
    1.5,
    math.nan,
    math.inf,
    ["control"],
    ("observe",),
    {"control"},
    {"mode": "control"},
    b"control",
]
STRAY_MODE_IDS = [f"stray-{index}" for index in range(len(STRAY_MODES))]
OLD_MODE = "mode"
"""The key an earlier draft stored; written out here because the plugin has no name for it."""


def test_there_is_no_mode_in_the_options_module_or_the_settings() -> None:
    for gone in ("MODE", "MODE_OBSERVE", "MODE_CONTROL"):
        assert not hasattr(options_module, gone), gone
    assert OLD_MODE not in E2_KEYS
    assert not hasattr(Settings(), "control")
    assert "control" not in {f.name for f in dataclasses.fields(Settings)}
    assert OLD_MODE not in {item.key for item in FIELDS}
    assert OLD_MODE not in {item.name for item in FIELDS}
    assert OLD_MODE not in {group.value for group in Group}
    assert field_of(OLD_MODE) is None


@pytest.mark.parametrize("stray", STRAY_MODES, ids=STRAY_MODE_IDS)
def test_a_stray_stored_mode_changes_no_setting_and_names_no_problem(stray: Any) -> None:
    """Negative (a hand edit, an old value): the settings are the defaults, nothing is named."""
    raw = {**CANON, OLD_MODE: stray}
    assert settings_from_options(raw) == (Settings(), ())
    assert settings_from_options({OLD_MODE: stray}) == (Settings(), ())
    cleaned, problems = clean_options(raw)
    assert problems == ()
    assert cleaned[LEVEL] == LEVEL_SIMPLE
    assert cleaned[ALONE] == []
    assert clean_options(cleaned) == (cleaned, ())  # a fixed point, whatever the key holds
    assert all_errors(raw) == {}
    assert first_problem(raw) is None


@pytest.mark.parametrize("stray", STRAY_MODES, ids=STRAY_MODE_IDS)
def test_a_stray_stored_mode_does_not_spoil_the_other_settings(stray: Any) -> None:
    raw = opts(
        alone=("z1", "z2"),
        zone={"wait_s": ZoneParams().wait_s + 60.0},
        house={"call_on": HouseParams().call_on + 0.5},
    )
    expected = settings_from_options(raw)
    assert expected[1] == ()
    assert settings_from_options({**raw, OLD_MODE: stray}) == expected
    assert expected[0].alone == frozenset({"z1", "z2"})


def test_a_stray_mode_beside_real_problems_names_only_the_real_ones() -> None:
    raw = {"level": "x", "alone": "z", "zone": {"weight": 0}, OLD_MODE: "control"}
    assert settings_from_options(raw)[1] == ("level", "alone", "zone.weight")


@pytest.mark.parametrize("raw", [None, [], "x", 5, True, ("mode",), {"mode"}], ids=repr)
def test_options_that_are_not_a_mapping_stay_the_defaults(raw: Any) -> None:
    assert settings_from_options(raw) == (Settings(), ("options",))


def test_a_read_only_mapping_with_a_stray_mode_reads_as_the_defaults() -> None:
    """Home Assistant hands over its options as a read-only mapping."""
    raw = MappingProxyType({"level": "simple", "alone": [], OLD_MODE: "control"})
    assert settings_from_options(raw) == (Settings(), ())


@pytest.mark.parametrize("stray", STRAY_MODES, ids=STRAY_MODE_IDS)
def test_no_form_shows_or_changes_a_stray_mode(stray: Any) -> None:
    """The forms neither show the key nor touch it: it stays as stored, like any unknown key."""
    options = {**CANON, OLD_MODE: stray}
    snapshot = copy.deepcopy(options)
    for step in Step:
        assert OLD_MODE not in form_values(options, step)
        assert form_errors(options, step, {}) == {}
    # an answer under that key is no field of any step
    for step in Step:
        assert OLD_MODE not in apply_form(CANON, step, {OLD_MODE: stray})
        assert form_errors(CANON, step, {OLD_MODE: stray}) == {}
    row = ROW["wait_min"]
    after = apply_form(options, row.step, {row.key: moved(row)})
    assert after[OLD_MODE] is options[OLD_MODE] or after[OLD_MODE] == options[OLD_MODE]
    assert apply_form(options, Step.GENERAL, {LEVEL: LEVEL_ADVANCED})[LEVEL] == LEVEL_ADVANCED
    assert OLD_MODE in restore_advanced(options)
    assert OLD_MODE in apply_form(options, Step.GENERAL, {RESTORE: True})
    assert options == snapshot  # nothing changed in place (a NaN is the same object in both)


def test_merged_takes_a_stray_mode_as_it_is_now_not_from_the_flow() -> None:
    """Not an E2 key: like any other key it is kept as stored now, never taken from the flow."""
    flow = {**CANON, OLD_MODE: "control"}
    assert OLD_MODE not in merged(flow, CANON)
    assert merged(flow, {**CANON, OLD_MODE: "observe"})[OLD_MODE] == "observe"
    assert merged(CANON, {**CANON, OLD_MODE: "observe"})[OLD_MODE] == "observe"


# --- the settings that are gone (plan-0.1-g §7.4) -----------------------------------------------
#
# The start delay, the settling maximum and the boiler pick belonged to the old hold-back and to
# the boiler's own state; an older stored value is dropped without a word (it is no problem: the
# owner did nothing wrong), and what remains is judged as if it had never been there.

GONE_STORED: list[tuple[str, dict[str, Any]]] = [
    ("start-delay", {"house": {"start_delay_s": 60.0}}),
    ("start-delay-zero", {"house": {"start_delay_s": 0.0}}),
    ("start-delay-wrong", {"house": {"start_delay_s": "soon"}}),
    ("start-delay-nan", {"house": {"start_delay_s": NAN}}),
    ("settle-max", {"zone": {"settle_max_s": 600.0}}),
    ("settle-max-zero", {"zone": {"settle_max_s": 0.0}}),
    ("settle-max-wrong", {"zone": {"settle_max_s": [1]}}),
    ("settle-max-inf", {"zone": {"settle_max_s": math.inf}}),
    ("both", {"house": {"start_delay_s": 60.0}, "zone": {"settle_max_s": 600.0}}),
    ("pick", {"boiler_entity_id": "switch.a"}),
    ("pick-wrong", {"boiler_entity_id": "light.a"}),
    ("pick-type", {"boiler_entity_id": 5}),
    (
        "all",
        {
            "house": {"start_delay_s": 60.0},
            "zone": {"settle_max_s": 600.0},
            "boiler_entity_id": "switch.a",
        },
    ),
]
GONE_IDS = [name for name, _ in GONE_STORED]


@pytest.mark.parametrize("stored", [item[1] for item in GONE_STORED], ids=GONE_IDS)
def test_a_gone_setting_is_dropped_without_a_problem(stored: dict[str, Any]) -> None:
    raw = {**CANON, **stored}
    cleaned, problems = clean_options(raw)
    assert problems == ()
    assert "start_delay_s" not in cleaned.get("house", {})
    assert "settle_max_s" not in cleaned.get("zone", {})
    settings, settings_problems = settings_from_options(raw)
    assert settings_problems == ()
    assert settings == Settings()
    assert all_errors(cleaned) == {}
    assert first_problem(cleaned) is None
    assert clean_options(cleaned) == (cleaned, ())


@pytest.mark.parametrize("stored", [item[1] for item in GONE_STORED], ids=GONE_IDS)
def test_a_gone_setting_does_not_spoil_the_stored_settings_that_remain(
    stored: dict[str, Any],
) -> None:
    wait = ZoneParams().wait_s + 60.0
    hold = HouseParams().persist_s + 60.0
    clean = opts(
        alone=("z1",),
        zone={"wait_s": wait},
        house={"persist_s": hold},
    )
    raw = copy.deepcopy(clean)
    for group, values in stored.items():
        if isinstance(values, dict):
            raw[group] = {**values, **raw.get(group, {})}  # the real settings win
        else:
            raw[group] = values
    expected, expected_problems = settings_from_options(clean)
    assert expected_problems == ()
    assert expected.alone == frozenset({"z1"})
    assert settings_from_options(raw) == (expected, ())
    cleaned, problems = clean_options(raw)
    assert problems == ()
    assert cleaned["zone"] == {"wait_s": wait}
    assert cleaned["house"] == {"persist_s": hold}
    assert cleaned["alone"] == ["z1"]


def test_a_stored_delay_beside_a_hold_of_zero_leaves_the_hold_alone() -> None:
    """The old rule "a start delay needs a hold" is gone with the delay: the hold stays as it is,
    the delay goes, and neither is a problem."""
    raw = {**CANON, "house": {"persist_s": 0.0, "start_delay_s": 60.0}}
    assert clean_options(raw) == (opts(house={"persist_s": 0.0}), ())
    settings, problems = settings_from_options(raw)
    assert problems == ()
    assert settings.house == replace(HouseParams(), persist_s=0.0)


def test_a_gone_setting_beside_a_real_problem_names_only_the_real_one() -> None:
    raw = {
        **CANON,
        "house": {"start_delay_s": 60.0, "call_on": NAN},
        "zone": {"settle_max_s": 600.0},
        "boiler_entity_id": "switch.a",
        OLD_MODE: "control",
    }
    settings, problems = settings_from_options(raw)
    assert problems == ("house.call_on",)
    assert settings.house == HouseParams()
    assert settings.zone == ZoneParams()


def test_a_gone_group_value_is_not_a_form_field_to_check() -> None:
    """An answer for a gone key is no field of any step: nothing is stored for it."""
    for step in (Step.WHEN, *ADVANCED_STEPS):
        for key in ("start_delay_min", "settle_max_min"):
            assert apply_form(CANON, step, {key: 5}) == CANON
            assert form_errors(CANON, step, {key: 5}) == {}


# --- the zones switched off (plan-0.1-i §5.3): ``joining`` -------------------------------------
#
# The switch of each zone writes the key; no form does. It is not one of E2's keys: a form's save,
# "Restore advanced settings" and every other key's rule leave it as it is. Whatever is stored
# there, the zone counts by itself when in doubt, and nothing crashes.


def test_the_key_is_joining_and_is_not_one_of_e2s() -> None:
    assert JOINING == "joining"
    assert JOINING not in E2_KEYS
    assert all(item.key != JOINING and item.name != JOINING for item in FIELDS)


def test_the_new_setting_is_the_last_field_and_defaults_to_nobody() -> None:
    assert [f.name for f in dataclasses.fields(Settings)][-1] == "joining"
    assert Settings().joining == frozenset()
    assert Settings(joining=frozenset({"z1"})).joining == frozenset({"z1"})
    assert isinstance(Settings().joining, frozenset)


# joining_of ---------------------------------------------------------------------------------------


def test_joining_of_reads_a_list_or_a_tuple_of_ids() -> None:
    assert joining_of({JOINING: ["z2", "z1"]}) == frozenset({"z1", "z2"})
    assert joining_of({JOINING: ("z1",)}) == frozenset({"z1"})
    assert joining_of({JOINING: []}) == frozenset()
    assert joining_of({JOINING: ["z1", "z1", "z1"]}) == frozenset({"z1"})
    assert isinstance(joining_of({JOINING: ["z1"]}), frozenset)


def test_joining_of_reads_a_read_only_mapping_and_does_not_change_it() -> None:
    stored = MappingProxyType({JOINING: ["z1"], "level": "simple"})
    assert joining_of(stored) == frozenset({"z1"})
    assert stored[JOINING] == ["z1"]


@pytest.mark.parametrize(
    "stored",
    [
        "z1",
        "",
        7,
        3.5,
        True,
        None,
        {"z1": True},
        {"z1"},
        frozenset({"z1"}),
        b"z1",
        math.nan,
    ],
    ids=repr,
)
def test_joining_of_anything_but_a_list_or_tuple_holds_nobody_back(stored: object) -> None:
    """Negative: a text, a number, None, a set, a dict, NaN is no list; when in doubt the zone
    counts, and no problem is named (only the switch writes the key)."""
    assert joining_of({JOINING: stored}) == frozenset()
    settings, problems = settings_from_options({**CANON, JOINING: stored})
    assert settings.joining == frozenset()
    assert problems == ()


@pytest.mark.parametrize(
    "options",
    [None, "joining", 7, [("joining", ["z1"])], ["joining"], (), math.nan, object()],
    ids=["none", "text", "number", "pairs", "list", "empty-tuple", "nan", "object"],
)
def test_joining_of_anything_but_a_mapping_holds_nobody_back(options: object) -> None:
    assert joining_of(options) == frozenset()


def test_joining_of_leaves_out_what_is_not_a_non_empty_text() -> None:
    """Negative: ids that are empty, numbers, None, bool, lists or NaN are left out; the good ones
    among them hold their zones back; the same id twice is one."""
    stored = ["z1", "", None, 7, 2.5, True, ["z2"], ("z3",), {"z4"}, math.nan, "z1", "z5"]
    assert joining_of({JOINING: stored}) == frozenset({"z1", "z5"})


def test_joining_of_with_the_key_absent_is_nobody_an_older_versions_options() -> None:
    """An older version's options have no such key: nothing is held back."""
    older = {"level": "simple", "alone": ["z1"], "zone": {"wait_s": 900.0}}
    assert joining_of(older) == frozenset()
    assert joining_of({}) == frozenset()


# with_may_call ------------------------------------------------------------------------------------


def test_switching_off_adds_the_zone_sorted_and_unique() -> None:
    result = with_may_call({JOINING: ["z3"]}, "z1", False, None)
    assert result[JOINING] == ["z1", "z3"]
    assert with_may_call(result, "z1", False, None)[JOINING] == ["z1", "z3"]


def test_switching_on_removes_the_zone_and_the_key_when_the_list_is_empty() -> None:
    assert with_may_call({JOINING: ["z1", "z3"]}, "z1", True, None)[JOINING] == ["z3"]
    assert JOINING not in with_may_call({JOINING: ["z1"]}, "z1", True, None)
    assert JOINING not in with_may_call({}, "z1", True, None)  # nothing to remove: no key added
    assert JOINING not in with_may_call({JOINING: ["z2"], "level": "simple"}, "z2", True, None)


def test_switching_returns_a_new_dict_and_changes_nothing_it_was_given() -> None:
    before = {"level": "simple", "alone": ["z1"], JOINING: ["z2"]}
    snapshot = copy.deepcopy(before)
    result = with_may_call(before, "z3", False, {"z2", "z3"})
    assert before == snapshot
    assert result is not before
    assert result[JOINING] is not before[JOINING]
    read_only = MappingProxyType(before)
    assert with_may_call(read_only, "z3", False, None)[JOINING] == ["z2", "z3"]
    assert before == snapshot


def test_switching_keeps_every_other_key_as_it_was() -> None:
    options = rich_options()
    result = with_may_call(options, "z1", False, None)
    assert {k: v for k, v in result.items() if k != JOINING} == options
    assert with_may_call(result, "z1", True, None) == options


@pytest.mark.parametrize("may_call", [True, False])
def test_ids_that_vt_no_longer_has_are_dropped_except_the_zone_itself(may_call: bool) -> None:
    options = {JOINING: ["gone", "z1", "z2"]}
    result = with_may_call(options, "z2", may_call, {"z1", "z2", "z3"})
    expected = ["z1"] if may_call else ["z1", "z2"]
    assert result[JOINING] == expected


def test_the_zone_itself_is_kept_even_when_it_is_not_in_the_existing_ones() -> None:
    """A thermostat not read in the instant VT's list changes: what the user asked for is stored,
    and the next write drops the id if VT no longer has it."""
    assert with_may_call({}, "z9", False, {"z1"})[JOINING] == ["z9"]
    assert with_may_call({JOINING: ["z8"]}, "z9", False, {"z1"})[JOINING] == ["z9"]


def test_an_existing_of_none_means_unknown_and_every_id_is_kept() -> None:
    options = {JOINING: ["a", "b", "c"]}
    assert with_may_call(options, "d", False, None)[JOINING] == ["a", "b", "c", "d"]
    assert with_may_call(options, "a", True, None)[JOINING] == ["b", "c"]


def test_an_empty_existing_drops_every_id_but_the_zone_itself() -> None:
    """Not None: VT has no thermostat now, so nothing else is held back."""
    assert with_may_call({JOINING: ["a", "b"]}, "c", False, set())[JOINING] == ["c"]
    assert JOINING not in with_may_call({JOINING: ["a", "b"]}, "c", True, set())


def test_existing_may_be_any_collection_of_ids() -> None:
    for existing in (["a"], ("a",), {"a"}, frozenset({"a"}), {"a": 1}.keys()):
        assert with_may_call({JOINING: ["a", "gone"]}, "a", False, existing)[JOINING] == ["a"]


@pytest.mark.parametrize("stored", ["z1", 7, None, {"z1"}, ["z1", "", None, 5, "z2"]], ids=repr)
def test_a_stored_list_that_is_not_usable_is_rewritten_clean_by_the_next_switch(
    stored: object,
) -> None:
    """Negative: whatever was stored, the new list holds only non-empty texts, sorted."""
    result = with_may_call({JOINING: stored}, "z3", False, None)
    assert result[JOINING] == (["z1", "z2", "z3"] if isinstance(stored, list) else ["z3"])
    assert all(isinstance(item, str) and item for item in result[JOINING])


def test_switching_on_a_zone_that_was_never_off_changes_nothing() -> None:
    options = rich_options()
    assert with_may_call(options, "z1", True, None) == options
    assert JOINING not in with_may_call(options, "z1", True, {"z1"})


def test_with_may_call_for_an_empty_id_is_not_stored_as_a_zone() -> None:
    """Negative: the id of a thermostat is never empty; an empty one must not hold nobody back
    by name, nor crash."""
    result = with_may_call({}, "", False, None)
    assert joining_of(result) == frozenset()


def test_the_list_written_is_read_back_by_joining_of_and_the_settings() -> None:
    options = with_may_call(with_may_call(CANON, "z2", False, None), "z1", False, None)
    assert options[JOINING] == ["z1", "z2"]
    assert joining_of(options) == frozenset({"z1", "z2"})
    settings, problems = settings_from_options(options)
    assert settings.joining == frozenset({"z1", "z2"})
    assert problems == ()


# settings_from_options, clean_options -------------------------------------------------------


def test_settings_from_options_fills_joining_and_leaves_the_rest_alone() -> None:
    plain, _ = settings_from_options(CANON)
    with_joining, problems = settings_from_options({**CANON, JOINING: ["z1"]})
    assert problems == ()
    assert with_joining.joining == frozenset({"z1"})
    assert replace(with_joining, joining=frozenset()) == plain
    assert plain.joining == frozenset()


def test_options_without_the_key_are_what_they_were_and_get_no_key() -> None:
    options, problems = clean_options(CANON)
    assert options == CANON
    assert problems == ()
    assert JOINING not in options


def test_clean_options_keeps_the_key_as_stored_and_names_no_problem() -> None:
    """The key is outside E2's: kept as it is, a bad value included (``joining_of`` reads it)."""
    for stored in (["z1"], "z1", 7, None, ["z1", 2]):
        options, problems = clean_options({**CANON, JOINING: stored})
        assert options[JOINING] == stored
        assert problems == ()


def test_the_key_is_no_problem_for_the_checks_of_the_forms() -> None:
    for stored in (["z1"], "z1", 7, None, math.nan):
        options = {**CANON, JOINING: stored}
        assert all_errors(options) == {}
        assert first_problem(options) is None
        assert form_values(options, Step.ZONES) == {ALONE: []}
        assert form_values(options, Step.GENERAL) == {LEVEL: LEVEL_SIMPLE}


# the forms, "Save and finish", restore ----------------------------------------------------


def test_a_forms_answers_leave_joining_as_it_is() -> None:
    options = {**CANON, JOINING: ["z2"], ALONE: ["z1"]}
    for step in (Step.GENERAL, Step.ZONES, Step.WHEN, *ADVANCED_STEPS):
        assert apply_form(options, step, {})[JOINING] == ["z2"], step
        assert apply_form(options, step, {JOINING: ["z9"]})[JOINING] == ["z2"], step  # no answer


def test_restoring_the_advanced_settings_does_not_touch_the_zones_switched_off() -> None:
    options = {**rich_options(), JOINING: ["z2", "z3"]}
    assert restore_advanced(options)[JOINING] == ["z2", "z3"]
    shown = apply_form(options, Step.GENERAL, {LEVEL: LEVEL_ADVANCED, RESTORE: True})
    assert shown[JOINING] == ["z2", "z3"]
    assert advanced_stored(shown) is False
    assert restore_advanced(restore_advanced(options)) == restore_advanced(options)


def test_save_and_finish_keeps_the_key_the_flow_never_had() -> None:
    """The flow's copy of the options was taken before the switch was turned; the save takes the
    key from the entry as it is now."""
    flow = {"level": LEVEL_ADVANCED, "alone": ["z1"]}  # no ``joining`` at all
    current = {"level": LEVEL_SIMPLE, "alone": [], JOINING: ["z2"]}
    assert merged(flow, current) == {"level": LEVEL_ADVANCED, "alone": ["z1"], JOINING: ["z2"]}


def test_save_and_finish_does_not_bring_back_the_flows_old_copy_of_the_key() -> None:
    """A switch turned on while the form is open: the flow still holds the zone as off; the save
    must not switch it off again."""
    flow = {"level": LEVEL_SIMPLE, "alone": [], JOINING: ["z2", "z3"]}
    current = {"level": LEVEL_SIMPLE, "alone": [], JOINING: ["z3"]}
    assert merged(flow, current)[JOINING] == ["z3"]
    assert joining_of(merged(flow, current)) == frozenset({"z3"})


def test_save_and_finish_with_the_key_gone_from_the_entry_does_not_resurrect_it() -> None:
    flow = {"level": LEVEL_SIMPLE, "alone": [], JOINING: ["z2"]}
    current = {"level": LEVEL_SIMPLE, "alone": []}
    assert JOINING not in merged(flow, current)


def test_save_and_finish_keeps_a_stored_key_whatever_it_holds() -> None:
    """Negative: a value that is no list is kept as it is, for the next switch to rewrite."""
    for stored in ("z1", 7, None):
        assert merged({"level": LEVEL_SIMPLE}, {JOINING: stored})[JOINING] == stored


def test_a_switch_turned_while_the_form_is_open_and_the_save_after_it_agree() -> None:
    entry_options = {**CANON, ALONE: ["z1"]}
    flow_copy = copy.deepcopy(entry_options)  # taken when the form opened
    entry_options = with_may_call(entry_options, "z2", False, {"z1", "z2"})  # the switch, meanwhile
    flow_copy[ALONE] = ["z1", "z2"]  # the form's answer
    saved = merged(flow_copy, entry_options)
    assert saved[ALONE] == ["z1", "z2"]
    assert saved[JOINING] == ["z2"]
