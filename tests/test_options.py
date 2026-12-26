"""The options: the table of fields, the conversions, what is stored, the checks of each form.

Written from plan-0.1 item E2 (§5, §6.2, §8.2) and plan-0.1-j (parts A, C, F, J.1, J.4, M), not
from the code. ``options.py`` imports nothing of Home Assistant: these tests judge what the runtime
would run on (``Settings``), what is stored and what the user is told (the error code on the form
key), in the user's temperature unit (a ``Degrees`` value) and at each level of detail.

Independent of the defaults (the simulation changes them in ``core/params.py`` only): no test below
asserts a default's number. Every default is read at run time from the core's dataclasses; a value
meant to differ from its default is the default moved by a step inside its range, or is set here;
a relation between defaults is asserted first, or ``defaults()`` is patched.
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
    PUMP_DOMAINS,
    CheckParams,
    HeatParams,
    HouseParams,
    ZoneParams,
    field_range,
    heat_errors,
    house_errors,
    zone_errors,
)
from custom_components.vtherm_fine_grained_demand.options import (
    ADVANCED_STEPS,
    ALONE,
    CELSIUS,
    E2_KEYS,
    FAHRENHEIT,
    FIELDS,
    GONE,
    GONE_KEYS,
    JOINING,
    LEVEL,
    LEVEL_ADVANCED,
    LEVEL_SIMPLE,
    NO_DRIFT_TOLERANCE,
    NOT_SHOWN,
    POWER_OFF_SHARE,
    RESTORE,
    Degrees,
    Group,
    OptionError,
    OptionField,
    Section,
    Settings,
    Step,
    Unit,
    advanced_stored,
    all_errors,
    alone_from_answer,
    apply_form,
    clean_options,
    defaults,
    error_values,
    field_of,
    first_problem,
    form_errors,
    form_values,
    joining_of,
    merged,
    restore_advanced,
    settings_from_options,
    shown_fields,
    shown_range,
    shown_step,
    to_shown,
    to_stored,
    with_may_call,
)

OOR = OptionError.OUT_OF_RANGE.value
NOT_BELOW = OptionError.NOT_BELOW_ON.value
NOT_ABOVE = OptionError.NOT_ABOVE_REACHED.value
CANON: dict[str, Any] = {"level": "simple", "alone": []}
ADV: dict[str, Any] = {"level": "advanced", "alone": []}
NAN = math.nan

# --- the plan's table (A.2 with part M): the contract, as data ------------------------------------


class Row(NamedTuple):
    step: Step
    key: str
    group: Group
    name: str
    unit: Unit | None  # None: a flag (the plan gives no unit)
    size: float | None
    flag: bool = False
    optional: bool = False
    section: Section | None = None
    advanced: bool = False


WHEN, REQ, CALL = Step.WHEN, Step.ADVANCED_REQUESTS, Step.ADVANCED_CALL
HEATP = Step.ADVANCED_HEAT
Z, H = Group.ZONE, Group.HOUSE
HEAT = Group.HEAT
DEG, S, MIN, W, PCT, V = (
    Unit.DEGREES,
    Unit.SECONDS,
    Unit.MINUTES,
    Unit.WATTS,
    Unit.PERCENT,
    Unit.VOTES,
)
COLD, REACHED, REG, SLIGHT, POWER, DELAYS = (
    Section.COLD,
    Section.REACHED,
    Section.REGULATOR,
    Section.SLIGHTLY_COLD,
    Section.POWER,
    Section.DELAYS,
)

ROWS: tuple[Row, ...] = (
    Row(WHEN, "wait_on_k", Z, "wait_on_k", DEG, 0.05, section=COLD),
    Row(WHEN, "wait_min", Z, "wait_s", MIN, 1, section=COLD),
    Row(WHEN, "reached_k", Z, "reached_k", DEG, 0.05, section=REACHED, advanced=True),
    Row(REQ, "demand_rule", Z, "demand_rule", None, None, True, section=REG, advanced=True),
    Row(REQ, "request_on_pct", Z, "request_on", PCT, 1, section=REG, advanced=True),
    Row(REQ, "request_off_pct", Z, "request_off", PCT, 1, section=REG, advanced=True),
    Row(REQ, "lasting", Z, "lasting", None, None, True, section=REG, advanced=True),
    Row(REQ, "lasting_on_pct", Z, "lasting_on", PCT, 1, section=REG, advanced=True),
    Row(REQ, "lasting_off_pct", Z, "lasting_off", PCT, 1, section=REG, advanced=True),
    Row(
        REQ,
        "partial_shortfall",
        Z,
        "partial_shortfall",
        None,
        None,
        True,
        section=SLIGHT,
        advanced=True,
    ),
    Row(REQ, "partial_on_k", Z, "partial_on_k", DEG, 0.05, section=SLIGHT, advanced=True),
    Row(REQ, "power_on_w", H, "power_on_w", W, 1, optional=True, section=POWER, advanced=True),
    Row(REQ, "power_off_w", H, "power_off_w", W, 1, optional=True, section=POWER, advanced=True),
    Row(REQ, "power_short_on_k", Z, "power_short_on_k", DEG, 0.05, section=POWER, advanced=True),
    Row(REQ, "power_short_off_k", Z, "power_short_off_k", DEG, 0.05, section=POWER, advanced=True),
    Row(REQ, "call_persist_s", H, "persist_s", S, 10, section=POWER, advanced=True),
    Row(REQ, "opening_s", Z, "opening_s", S, 10, section=DELAYS, advanced=True),
    Row(REQ, "zone_persist_s", Z, "persist_s", S, 10, section=DELAYS, advanced=True),
    Row(CALL, "call_on", H, "call_on", V, 0.5, advanced=True),
    Row(CALL, "call_off", H, "call_off", V, 0.5, advanced=True),
)
ROW = {row.key: row for row in ROWS}
KEYS = [row.key for row in ROWS]
PLAIN = [row for row in ROWS if not row.optional]
PLAIN_KEYS = [row.key for row in PLAIN]
NUMERIC = [row for row in ROWS if not row.flag]
NUMERIC_KEYS = [row.key for row in NUMERIC]
FLAG_KEYS = [row.key for row in ROWS if row.flag]
ADVANCED_ROWS = [row for row in ROWS if row.advanced]
SIMPLE_ROWS = [row for row in ROWS if not row.advanced]
DEGREE_ROWS = [row for row in ROWS if row.unit is DEG]
FIELD_STEPS = [WHEN, REQ, CALL]
"""The steps of the table's ROWS; the heat page (plan K) has its own tests below."""
HEAT_KEYS = ["overrun_min", "pump_entity"]

CORE: dict[Group, Any] = {Z: ZoneParams, H: HouseParams, HEAT: HeatParams}
CORE_CHECK: dict[Group, Callable[[Any], list[str]]] = {
    Z: zone_errors,
    H: house_errors,
    HEAT: heat_errors,
}
NOT_SHOWN_EXPECTED = {
    (Z, "weight"),
    (Z, "level2_shortfall_k"),
    (Z, "level3_shortfall_k"),
    (Z, "level_s"),
    (Z, "level_release_k"),
}
UNITS = [
    pytest.param((CELSIUS, 1.0), id="celsius"),
    pytest.param((FAHRENHEIT, 1.8), id="fahrenheit"),
]
"""(the ``Degrees`` value, shown units in one kelvin): the plan's two units (C)."""


# --- helpers: the reference conversions and values, from the core (never a default's number) ------


def ref_stored(unit: Unit | None, shown: float, per_k: float = 1.0) -> float:
    if unit is PCT:
        return shown / 100
    if unit is MIN:
        return shown * 60
    if unit is DEG and per_k != 1.0:
        return round(shown / per_k, 4)
    return shown


def ref_shown(unit: Unit | None, stored: float, per_k: float = 1.0) -> float:
    if unit is PCT:
        return round(stored * 100, 6)
    if unit is MIN:
        return round(stored / 60, 6)
    if unit is DEG and per_k != 1.0:
        return round(stored * per_k, 2)
    return stored


def default_of(row: Row) -> Any:
    """The core's default, in the core's unit (None for an empty power value)."""
    return getattr(CORE[row.group](), row.name)


def default_shown_of(row: Row, per_k: float = 1.0) -> Any:
    default = default_of(row)
    if row.flag or default is None:
        return default
    return ref_shown(row.unit, default, per_k)


def stored_bounds(row: Row) -> tuple[float, float]:
    found = field_range(CORE[row.group], row.name)
    assert found is not None
    return found


def bounds(row: Row, per_k: float = 1.0) -> tuple[float, float]:
    """The shown range: the core's range through the reference conversion."""
    low, high = stored_bounds(row)
    return ref_shown(row.unit, low, per_k), ref_shown(row.unit, high, per_k)


def moved_stored(row: Row) -> Any:
    """A stored value that differs from the default and is valid on its own: the default moved by
    one or more steps inside its range (a flag: the opposite)."""
    default = default_of(row)
    if row.flag:
        return not default
    assert default is not None, row.key
    found = stored_bounds(row)
    base = ref_shown(row.unit, default)
    assert row.size is not None
    for k in (1, -1, 2, -2, 3, -3):
        stored = ref_stored(row.unit, round(base + k * row.size, 6))
        if not found[0] <= stored <= found[1] or stored == default:
            continue
        if CORE_CHECK[row.group](replace(CORE[row.group](), **{row.name: stored})) == []:
            return stored
    raise AssertionError(f"no valid value near the default of {row.key}")


def moved(row: Row, per_k: float = 1.0) -> Any:
    """``moved_stored`` as the form shows it in the unit with ``per_k`` shown units in a kelvin."""
    stored = moved_stored(row)
    return stored if row.flag else ref_shown(row.unit, stored, per_k)


def opts(
    *,
    level: str = LEVEL_SIMPLE,
    alone: tuple[str, ...] = (),
    zone: Mapping[str, Any] | None = None,
    house: Mapping[str, Any] | None = None,
    **extra: Any,
) -> dict[str, Any]:
    """Canonical options: a group only when non-empty, no value equal to its default."""
    out: dict[str, Any] = {"level": level, "alone": sorted(set(alone))}
    for group, values in ((Z, zone), (H, house)):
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
    """Canonical options holding one stored value (in the core's unit), at the advanced level so
    that every field is shown (``level=`` overrides)."""
    level = more.pop("level", LEVEL_ADVANCED)
    return opts(level=level, **{row.group.value: {row.name: stored}}, **more)


ROW_FIELD: dict[str, OptionField] = {field.key: field for field in FIELDS}
"""The module's own fields by form key (a key it lacks fails the test that asks for it)."""


@pytest.fixture
def patch_defaults(monkeypatch: pytest.MonkeyPatch) -> Callable[..., None]:
    """Make ``defaults()`` return the core's defaults with some fields moved (the simulation in
    one place)."""

    def patch(
        zone: Mapping[str, Any] | None = None, house: Mapping[str, Any] | None = None
    ) -> None:
        groups = {
            Z: replace(ZoneParams(), **(zone or {})),
            H: replace(HouseParams(), **(house or {})),
            HEAT: HeatParams(),
        }
        monkeypatch.setattr(options_module, "defaults", lambda: dict(groups))

    return patch


# --- the names of the contract --------------------------------------------------------------------


def test_the_constants_are_the_plans() -> None:
    assert (LEVEL, LEVEL_SIMPLE, LEVEL_ADVANCED) == ("level", "simple", "advanced")
    assert ALONE == "alone"
    assert RESTORE == "restore_defaults"
    assert POWER_OFF_SHARE == 0.7
    assert frozenset({"level", "alone", "zone", "house", "heat"}) == E2_KEYS
    assert frozenset({"boiler_entity_id", "reading"}) == GONE_KEYS
    assert NO_DRIFT_TOLERANCE == 1e-9


def test_the_enums_hold_the_texts_the_translations_key_on() -> None:
    assert {member.value for member in Group} == {"zone", "house", "heat"}
    assert {member.name: member.value for member in Step} == {
        "GENERAL": "general",
        "ZONES": "zones",
        "WHEN": "when",
        "ADVANCED_REQUESTS": "advanced_requests",
        "ADVANCED_CALL": "advanced_call",
        "ADVANCED_HEAT": "advanced_heat",
    }
    assert ADVANCED_STEPS == (
        Step.ADVANCED_REQUESTS,
        Step.ADVANCED_CALL,
        Step.ZONES,
        Step.ADVANCED_HEAT,
    )
    assert {member.name: member.value for member in Section} == {
        "COLD": "cold",
        "REACHED": "reached",
        "REGULATOR": "regulator",
        "SLIGHTLY_COLD": "slightly_cold",
        "POWER": "power",
        "DELAYS": "delays",
    }
    assert {member.name for member in Unit} == {
        "PERCENT",
        "DEGREES",
        "SECONDS",
        "MINUTES",
        "WATTS",
        "VOTES",
        "COUNT",
    }
    assert Unit.PERCENT.value == "%"
    assert Unit.SECONDS.value == "s"
    assert Unit.MINUTES.value == "min"
    assert Unit.WATTS.value == "W"
    assert Unit.COUNT.value == ""
    assert not hasattr(Unit, "KELVIN")  # no unit is fixed in a form (C)
    assert {member.name: member.value for member in OptionError} == {
        "OUT_OF_RANGE": "out_of_range",
        "NOT_BELOW_ON": "not_below_on",
        "WAIT_ABOVE_GRADE": "wait_above_grade",
        "NOT_ABOVE_REACHED": "not_above_reached",
        "POWER_OFF_WITHOUT_ON": "power_off_without_on",
        "POWER_ON_TOO_LOW": "power_on_too_low",
        "RESTORE_CONFLICT": "restore_conflict",
        "HIDDEN_CONFLICT": "hidden_conflict",
        "WRONG_ENTITY": "wrong_entity",
        "OWN_ENTITY": "own_entity",
    }


def test_the_two_units_are_the_plans_and_the_value_is_frozen() -> None:
    assert CELSIUS == Degrees(1.0, "°C", 0.05)
    assert FAHRENHEIT == Degrees(1.8, "°F", 0.01)
    assert {CELSIUS.per_k, FAHRENHEIT.per_k} == {1.0, 1.8}
    with pytest.raises(dataclasses.FrozenInstanceError):
        CELSIUS.per_k = 2.0  # type: ignore[misc]


def test_runtime_settings_is_the_options_settings() -> None:
    assert runtime_module.Settings is options_module.Settings
    assert Settings is options_module.Settings


def test_settings_keep_the_runtimes_fields_and_are_frozen() -> None:
    names = [field.name for field in dataclasses.fields(Settings)]
    # no reading group any more; plan K: the heat settings, last
    assert names == ["zone", "house", "checks", "alone", "joining", "heat"]
    assert Settings().heat == HeatParams()
    settings = Settings()
    assert settings.alone == frozenset()
    assert settings.joining == frozenset()
    assert not hasattr(settings, "reading")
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


def test_the_reading_group_and_the_two_old_stop_values_are_gone() -> None:
    """J.1 and M: no ``reading`` group, no stale page, no stale error, no ``wait_off_k``, no
    ``partial_off_k`` (and the error that named the first is now ``not_above_reached``)."""
    assert "reading" not in {member.value for member in Group}
    assert not hasattr(Group, "READING")
    assert "advanced_stale" not in {member.value for member in Step}
    assert not hasattr(options_module, "STALE_DEFAULT_ABOVE_MAX")
    assert "stale_default_above_max" not in {member.value for member in OptionError}
    assert "wait_not_above_release" not in {member.value for member in OptionError}
    for key in (
        "stale_cycles",
        "stale_default_min",
        "stale_max_min",
        "wait_off_k",
        "partial_off_k",
    ):
        assert field_of(key) is None, key
    gone_names = {"stale_cycles", "stale_default_s", "stale_max_s", "wait_off_k", "partial_off_k"}
    assert not gone_names & {item.name for item in FIELDS}
    assert {(Z, "wait_off_k"), (Z, "partial_off_k")} <= GONE
    assert (Z, "settle_max_s") in GONE
    assert (H, "start_delay_s") in GONE


# --- completeness ---------------------------------------------------------------------------------


def test_every_core_field_is_in_exactly_one_of_fields_and_not_shown() -> None:
    """A field a later change adds fails here until it is placed."""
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
    assert {group.value for group in Group} == {"zone", "house", "heat"}


def test_the_form_keys_are_unique() -> None:
    keys = [field.key for field in FIELDS]
    assert len(keys) == len(set(keys))


def test_every_numeric_field_has_a_range() -> None:
    for field in FIELDS:
        found = field_range(CORE[field.group], field.name)
        if field.flag or field.entity:
            assert found is None, field.key
            assert shown_range(field) is None, field.key
        else:
            assert found is not None, field.key
            assert shown_range(field) is not None, field.key


def test_every_field_belongs_to_when_or_an_advanced_step() -> None:
    for field in FIELDS:
        assert field.step in [*FIELD_STEPS, HEATP], field.key


def test_the_table_is_the_plans_exactly_in_order() -> None:
    """The table's rows, then the heat page's two fields (plan K §6.2) at the end."""
    rest = [f for f in FIELDS if f.group is not HEAT]
    assert [
        (f.step, f.key, f.group, f.name, f.flag, f.optional, f.section, f.advanced) for f in rest
    ] == [(r.step, r.key, r.group, r.name, r.flag, r.optional, r.section, r.advanced) for r in ROWS]
    assert [f.key for f in FIELDS[-2:]] == HEAT_KEYS
    assert [f.group for f in FIELDS[-2:]] == [HEAT, HEAT]


def test_the_heat_pages_two_fields_are_the_plans() -> None:
    minutes, pump = field_of("overrun_min"), field_of("pump_entity")
    assert minutes is not None
    assert pump is not None
    assert (minutes.step, minutes.group, minutes.name) == (HEATP, HEAT, "overrun_s")
    assert (pump.step, pump.group, pump.name) == (HEATP, HEAT, "pump_entity_id")
    assert minutes.unit is MIN
    assert minutes.step_size == 1
    assert (minutes.flag, minutes.optional, minutes.entity) == (False, False, False)
    assert (pump.flag, pump.optional, pump.entity) == (False, True, True)
    assert minutes.advanced is True
    assert pump.advanced is True
    assert minutes.section is None
    assert pump.section is None
    assert OptionField.__dataclass_fields__["entity"].default is False
    assert [f.key for f in FIELDS if f.entity] == ["pump_entity"]
    assert shown_range(minutes) == (0.0, 60.0)
    assert shown_range(pump) is None


def test_a_section_stands_on_one_step_and_its_fields_follow_each_other() -> None:
    """A form's section is one block of the page: the plan's sections, each on its own step."""
    steps: dict[Section, set[Step]] = {}
    for field in FIELDS:
        if field.section is not None:
            steps.setdefault(field.section, set()).add(field.step)
    assert all(len(found) == 1 for found in steps.values())
    assert set(steps) == set(Section)
    seen: list[Section | None] = []
    for field in FIELDS:
        if not seen or seen[-1] != field.section:
            seen.append(field.section)
    sectioned = [item for item in seen if item is not None]
    assert len(sectioned) == len(set(sectioned)), "a section is split in two"


def test_the_votes_page_has_no_section_and_the_simple_level_has_the_two_cold_fields() -> None:
    assert [f.key for f in FIELDS if f.section is None] == ["call_on", "call_off", *HEAT_KEYS]
    assert [f.key for f in FIELDS if not f.advanced] == ["wait_on_k", "wait_min"]


@pytest.mark.parametrize("key", KEYS)
def test_each_fields_unit_and_step_size_are_the_plans(key: str) -> None:
    row = ROW[key]
    field = ROW_FIELD[key]
    if not row.flag:
        assert field.unit is row.unit
        assert field.step_size == row.size


def test_only_the_power_pair_is_optional_and_only_three_fields_are_flags() -> None:
    assert [f.key for f in FIELDS if f.optional] == ["power_on_w", "power_off_w", "pump_entity"]
    assert [f.key for f in FIELDS if f.flag] == ["demand_rule", "lasting", "partial_shortfall"]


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
        "wait_off_k",
        "partial_off_k",
        "stale_cycles",
    ],
    ids=repr,
)
def test_field_of_is_none_for_what_is_not_a_form_key(key: str) -> None:
    """Negative: a core name that is not a form key, a made-up key, a general key, a wrong case, a
    key the plugin no longer has."""
    assert field_of(key) is None


# --- shown_fields: the level decides --------------------------------------------------------------


def test_the_simple_level_shows_the_two_cold_zone_fields_and_nothing_else() -> None:
    assert [f.key for f in shown_fields(CANON, WHEN)] == ["wait_on_k", "wait_min"]
    assert shown_fields(CANON, REQ) == ()
    assert shown_fields(CANON, CALL) == ()
    assert shown_fields(CANON, Step.GENERAL) == ()
    assert shown_fields(CANON, Step.ZONES) == ()


def test_the_advanced_level_shows_every_field_of_its_step_in_the_tables_order() -> None:
    for step in FIELD_STEPS:
        assert [f.key for f in shown_fields(ADV, step)] == [r.key for r in ROWS if r.step is step]
    assert [f.key for f in shown_fields(ADV, WHEN)] == ["wait_on_k", "wait_min", "reached_k"]


@pytest.mark.parametrize("level", ["expert", None, 5, "", True, ["advanced"]], ids=repr)
def test_a_level_that_is_not_advanced_shows_the_simple_fields(level: Any) -> None:
    """Negative: only exactly "advanced" shows the advanced fields (when in doubt, less)."""
    options = {"level": level, "alone": []}
    assert [f.key for f in shown_fields(options, WHEN)] == ["wait_on_k", "wait_min"]
    assert shown_fields(options, REQ) == ()
    assert [f.key for f in shown_fields({}, WHEN)] == ["wait_on_k", "wait_min"]


# --- defaults at run time (the simulation in one place) -------------------------------------------


def test_defaults_are_fresh_instances_of_the_cores_classes() -> None:
    first, second = defaults(), defaults()
    assert first == second
    assert set(first) == {Z, H, HEAT}
    assert first[Z] == ZoneParams()
    assert first[H] == HouseParams()
    assert first[HEAT] == HeatParams()
    for group in first:
        assert first[group] is not second[group]


def test_empty_options_read_as_the_defaults_without_a_problem() -> None:
    assert settings_from_options({}) == (Settings(), ())


def test_the_forms_show_the_cores_defaults() -> None:
    assert HouseParams().power_on_w is None  # the power criterion is off by default
    values = form_values({}, WHEN)
    assert values["wait_min"] == ref_shown(MIN, ZoneParams().wait_s)
    assert values["wait_on_k"] == ZoneParams().wait_on_k
    assert values["reached_k"] == ZoneParams().reached_k
    values = form_values({}, REQ)
    assert values["power_on_w"] is None
    assert values["power_off_w"] is None
    assert values["demand_rule"] is ZoneParams().demand_rule


def test_a_changed_default_reaches_the_form_and_stores_nothing(
    patch_defaults: Callable[..., None],
) -> None:
    """The simulation changes ``core/params.py`` only: the form follows ``defaults()``, and an
    answer equal to it is stored as nothing, so a later default reaches every entry that did not
    store the value."""
    patched = ZoneParams().wait_s + 60.0
    patch_defaults(zone={"wait_s": patched})
    assert form_values({}, WHEN)["wait_min"] == ref_shown(MIN, patched)
    result = apply_form(CANON, WHEN, {"wait_min": ref_shown(MIN, patched)})
    assert result == CANON
    # the old default is now a change from the default, and is stored
    old = ZoneParams().wait_s
    stored = apply_form(CANON, WHEN, {"wait_min": ref_shown(MIN, old)})
    assert stored["zone"]["wait_s"] == old


@pytest.mark.parametrize("step", FIELD_STEPS, ids=lambda step: step.value)
@pytest.mark.parametrize("options", [CANON, ADV], ids=["simple", "advanced"])
def test_form_values_follow_the_defaults_when_nothing_is_stored(
    step: Step, options: dict[str, Any]
) -> None:
    """Every field of the step has a value, shown or not (``shown_fields`` says which is drawn)."""
    values = form_values(options, step)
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


@pytest.mark.parametrize("key", [row.key for row in DEGREE_ROWS])
def test_a_stored_difference_shows_in_fahrenheit_converted_without_an_offset(key: str) -> None:
    row = ROW[key]
    options = with_value(row, moved_stored(row))
    shown = form_values(options, row.step, FAHRENHEIT)[key]
    assert shown == moved(row, 1.8)
    assert shown == pytest.approx(moved_stored(row) * 1.8, abs=0.005)


def test_the_stored_power_pair_shows_and_an_unstored_one_shows_none() -> None:
    options = opts(level=LEVEL_ADVANCED, house={"power_on_w": 3000.0, "power_off_w": 2100.0})
    assert form_values(options, REQ)["power_on_w"] == 3000.0
    assert form_values(options, REQ)["power_off_w"] == 2100.0
    assert form_values(CANON, REQ)["power_on_w"] is None


@pytest.mark.parametrize("level", [LEVEL_SIMPLE, LEVEL_ADVANCED])
def test_a_flag_shows_as_stored(level: str) -> None:
    stored = opts(level=level, zone={"demand_rule": not ZoneParams().demand_rule})
    assert form_values(stored, REQ)["demand_rule"] is (not ZoneParams().demand_rule)


# --- conversions ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("key", "shown", "stored"),
    [
        ("request_on_pct", 95, 0.95),
        ("request_off_pct", 7, 0.07),
        ("wait_min", 15, 900.0),
        ("wait_min", 7.5, 450.0),
        ("opening_s", 30.0, 30.0),
        ("wait_on_k", 0.55, 0.55),
        ("reached_k", 0.05, 0.05),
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
        ("wait_min", 450.0, 7.5),
        ("wait_min", 1200.0, 20.0),
        ("opening_s", 30.0, 30.0),
        ("wait_on_k", 0.55, 0.55),
        ("call_off", 1.5, 1.5),
    ],
    ids=lambda value: str(value),
)
def test_to_shown_converts_from_the_cores_unit(key: str, stored: float, shown: float) -> None:
    assert to_shown(ROW_FIELD[key], stored) == shown


@pytest.mark.parametrize(
    ("key", "shown", "stored"),
    [
        ("wait_on_k", 0.36, 0.2),
        ("wait_on_k", 3.6, 2.0),
        ("wait_on_k", 0.54, 0.3),
        ("reached_k", 0.09, 0.05),
        ("reached_k", 0.9, 0.5),
        ("reached_k", 0.0, 0.0),
        ("partial_on_k", 0.18, 0.1),
        ("partial_on_k", 0.45, 0.25),
        ("power_short_on_k", 0.0, 0.0),  # 32 is never added
        ("power_short_on_k", 0.18, 0.1),
        ("power_short_off_k", -0.9, -0.5),
        ("power_short_off_k", 0.0, 0.0),
        ("power_short_off_k", 3.6, 2.0),
    ],
    ids=lambda value: str(value),
)
def test_fahrenheit_is_a_difference_times_one_point_eight_and_the_ends_come_back_exact(
    key: str, shown: float, stored: float
) -> None:
    """C: °F × 1.8 and no 32; stored = ``round(shown / 1.8, 4)``; the plan's limits come back as
    the kelvin numbers they are."""
    field = ROW_FIELD[key]
    assert to_stored(field, shown, FAHRENHEIT) == stored
    assert to_shown(field, stored, FAHRENHEIT) == shown
    assert to_shown(field, stored, CELSIUS) == stored
    assert to_stored(field, stored, CELSIUS) == stored


def test_a_temperature_offset_is_never_added() -> None:
    field = ROW_FIELD["power_short_on_k"]
    assert to_stored(field, 0, FAHRENHEIT) == 0.0
    assert to_shown(field, 0.0, FAHRENHEIT) == 0.0
    assert to_shown(ROW_FIELD["power_short_off_k"], -0.5, FAHRENHEIT) == -0.9


def test_only_a_temperature_difference_follows_the_unit() -> None:
    """Minutes, seconds, percent, watts and votes show the same in either unit."""
    stored_values = {
        "wait_min": 900.0,
        "request_on_pct": 0.9,
        "opening_s": 30.0,
        "call_on": 2.5,
        "power_on_w": 3000.0,
    }
    for key, stored in stored_values.items():
        field = ROW_FIELD[key]
        assert to_shown(field, stored, FAHRENHEIT) == to_shown(field, stored, CELSIUS)
        shown = to_shown(field, stored)
        assert to_stored(field, shown, FAHRENHEIT) == to_stored(field, shown, CELSIUS)
        assert shown_range(field, FAHRENHEIT) == shown_range(field, CELSIUS)


@pytest.mark.parametrize("key", [row.key for row in DEGREE_ROWS])
def test_every_limit_and_every_005_k_step_goes_to_fahrenheit_and_back_exactly(key: str) -> None:
    """C: every range end and 0.05 K step is a multiple of 0.09 °F, so two decimals show it
    exactly and the way back finds the same number."""
    field = ROW_FIELD[key]
    low, high = stored_bounds(ROW[key])
    steps = round((high - low) / 0.05)
    for index in range(steps + 1):
        stored = round(low + index * 0.05, 4)
        shown = to_shown(field, stored, FAHRENHEIT)
        assert shown == pytest.approx(stored * 1.8, abs=1e-9), (key, stored)
        assert round(shown, 2) == shown, (key, stored)
        assert to_stored(field, shown, FAHRENHEIT) == stored, (key, stored)


@pytest.mark.parametrize("key", [row.key for row in DEGREE_ROWS])
def test_every_default_of_a_difference_is_exact_in_fahrenheit(key: str) -> None:
    """C: "every default is an exact multiple of 0.09 °F"; a default the simulation moves to a
    number that is not fails here, which says the plan's two-decimal rule needs a second look."""
    field = ROW_FIELD[key]
    default = default_of(ROW[key])
    assert to_stored(field, to_shown(field, default, FAHRENHEIT), FAHRENHEIT) == pytest.approx(
        default, abs=1e-9
    )


@pytest.mark.parametrize("key", NUMERIC_KEYS)
def test_the_conversions_round_trip(key: str) -> None:
    field = ROW_FIELD[key]
    for stored in field_range(CORE[ROW[key].group], ROW[key].name) or ():
        assert to_stored(field, to_shown(field, stored)) == pytest.approx(stored, rel=1e-9)
        for degrees in (CELSIUS, FAHRENHEIT):
            back = to_stored(field, to_shown(field, stored, degrees), degrees)
            assert back == pytest.approx(stored, rel=1e-9)


@pytest.mark.parametrize("key", NUMERIC_KEYS)
@pytest.mark.parametrize("unit", UNITS)
def test_shown_range_is_the_cores_range_through_the_conversion(
    key: str, unit: tuple[Degrees, float]
) -> None:
    degrees, per_k = unit
    row = ROW[key]
    low, high = bounds(row, per_k)
    assert shown_range(ROW_FIELD[key], degrees) == (low, high)


def test_shown_range_of_the_plans_fahrenheit_fields() -> None:
    assert shown_range(ROW_FIELD["wait_on_k"], FAHRENHEIT) == (0.36, 3.6)
    assert shown_range(ROW_FIELD["reached_k"], FAHRENHEIT) == (0.0, 0.9)
    assert shown_range(ROW_FIELD["partial_on_k"], FAHRENHEIT) == (0.18, 3.6)
    assert shown_range(ROW_FIELD["power_short_on_k"], FAHRENHEIT) == (0.0, 3.6)
    assert shown_range(ROW_FIELD["power_short_off_k"], FAHRENHEIT) == (-0.9, 3.6)


def test_shown_range_of_the_percent_and_minute_fields() -> None:
    low, high = field_range(ZoneParams, "request_on") or (0.0, 0.0)
    assert shown_range(ROW_FIELD["request_on_pct"]) == (round(low * 100, 6), round(high * 100, 6))
    low, high = field_range(ZoneParams, "wait_s") or (0.0, 0.0)
    assert shown_range(ROW_FIELD["wait_min"]) == (round(low / 60, 6), round(high / 60, 6))
    for flag in FLAG_KEYS:
        assert shown_range(ROW_FIELD[flag]) is None


def test_the_selectors_step_follows_the_unit_for_a_difference_only() -> None:
    for row in DEGREE_ROWS:
        assert shown_step(ROW_FIELD[row.key], CELSIUS) == 0.05
        assert shown_step(ROW_FIELD[row.key], FAHRENHEIT) == 0.01
    assert shown_step(ROW_FIELD["call_on"], FAHRENHEIT) == 0.5
    assert shown_step(ROW_FIELD["wait_min"], FAHRENHEIT) == 1
    assert shown_step(ROW_FIELD["opening_s"]) == 10


@pytest.mark.parametrize("unit", UNITS)
@pytest.mark.parametrize("options", [CANON, ADV], ids=["simple", "advanced"])
@pytest.mark.parametrize("step", FIELD_STEPS, ids=lambda step: step.value)
def test_unchanged_answers_store_nothing(
    step: Step, options: dict[str, Any], unit: tuple[Degrees, float]
) -> None:
    """What the form showed, sent back as it was (an empty field is absent), is canonical without
    groups: nothing equal to a default is stored, in either unit and at either level."""
    degrees, _ = unit
    shown = {
        key: value
        for key, value in form_values(options, step, degrees).items()
        if value is not None
    }
    assert apply_form(options, step, shown, degrees) == options


OFF_GRID = {"wait_on_k": 0.33, "reached_k": 0.07, "partial_on_k": 0.27, "power_short_on_k": 0.13}
"""Stored differences that are not on the form's grid in °F (the form must round what it shows)."""


@pytest.mark.parametrize("unit", UNITS)
@pytest.mark.parametrize("step", FIELD_STEPS, ids=lambda step: step.value)
def test_a_form_saved_unchanged_ten_times_stores_the_same_values(
    step: Step, unit: tuple[Degrees, float]
) -> None:
    """The no-drift rule: an answer equal to the value shown (1e-9) leaves the stored value as it
    is, for every number field and every flag — also a stored value the form had to round."""
    degrees, _ = unit
    zone: dict[str, Any] = {}
    house: dict[str, Any] = {}
    for row in ROWS:
        if row.step is not step or row.optional:
            continue
        target = zone if row.group is Z else house
        target[row.name] = OFF_GRID.get(row.key, moved_stored(row))
    if step is REQ:
        house.update({"power_on_w": 3000.0, "power_off_w": 2100.0})
    options = opts(level=LEVEL_ADVANCED, zone=zone, house=house)
    assert all_errors(options) == {}, "the test's own values must be valid together"
    current = options
    for _ in range(10):
        shown = {
            key: value
            for key, value in form_values(current, step, degrees).items()
            if value is not None
        }
        assert form_errors(current, step, shown, degrees) == {}
        current = apply_form(current, step, shown, degrees)
    assert current == options


@pytest.mark.parametrize("key", [row.key for row in DEGREE_ROWS])
def test_a_stored_value_with_the_unit_changed_later_stays_as_it_was(key: str) -> None:
    """C: the unit changed in Home Assistant after the value was stored (shown in °C, then the form
    is opened in °F and saved unchanged): still the same kelvin number."""
    row = ROW[key]
    options = with_value(row, moved_stored(row))
    in_celsius = {k: v for k, v in form_values(options, row.step).items() if v is not None}
    assert apply_form(options, row.step, in_celsius) == options
    in_fahrenheit = {
        k: v for k, v in form_values(options, row.step, FAHRENHEIT).items() if v is not None
    }
    assert apply_form(options, row.step, in_fahrenheit, FAHRENHEIT) == options
    assert options[row.group.value][row.name] == moved_stored(row)


def test_a_stored_difference_off_the_grid_is_kept_when_the_form_is_saved_unchanged() -> None:
    options = opts(zone={"wait_on_k": 0.333})
    shown = form_values(options, WHEN, FAHRENHEIT)
    assert shown["wait_on_k"] == 0.6  # two decimals: the form rounds what it shows
    assert apply_form(options, WHEN, shown, FAHRENHEIT) == options
    changed = {**shown, "wait_on_k": 0.61}
    stored = apply_form(options, WHEN, changed, FAHRENHEIT)["zone"]["wait_on_k"]
    assert stored == pytest.approx(0.3389)


# --- apply_form -----------------------------------------------------------------------------------


def test_canonical_options_of_nothing() -> None:
    assert clean_options({}) == (CANON, ())


@pytest.mark.parametrize("unit", UNITS)
@pytest.mark.parametrize("key", PLAIN_KEYS)
def test_apply_form_stores_a_moved_value_in_the_cores_unit_in_its_group(
    key: str, unit: tuple[Degrees, float]
) -> None:
    degrees, per_k = unit
    row = ROW[key]
    result = apply_form(ADV, row.step, {key: moved(row, per_k)}, degrees)
    stored = result[row.group.value][row.name]
    if row.flag:
        assert stored is moved(row)
    else:
        assert stored == pytest.approx(moved_stored(row), abs=1e-4)
        assert isinstance(stored, float)
    # nothing else came with it, and no other group
    assert list(result[row.group.value]) == [row.name]
    assert {k for k in result if k not in ("level", "alone")} == {row.group.value}
    assert result["level"] == "advanced"
    assert result["alone"] == []


@pytest.mark.parametrize("key", PLAIN_KEYS)
def test_apply_form_removes_a_value_set_back_to_its_default(key: str) -> None:
    row = ROW[key]
    stored = with_value(row, moved_stored(row))
    assert row.group.value in stored
    result = apply_form(stored, row.step, {key: default_shown_of(row)})
    assert result == ADV


@pytest.mark.parametrize("key", FLAG_KEYS)
def test_a_flag_set_to_not_its_default_is_stored_and_to_its_default_removed(key: str) -> None:
    row = ROW[key]
    default = default_of(row)
    assert isinstance(default, bool)
    stored = apply_form(ADV, row.step, {key: not default})
    assert stored[row.group.value][row.name] is (not default)
    assert apply_form(stored, row.step, {key: default}) == ADV


@pytest.mark.parametrize("key", PLAIN_KEYS)
def test_a_key_absent_from_the_answers_stays_as_stored(key: str) -> None:
    row = ROW[key]
    stored = with_value(row, moved_stored(row))
    other = next(r for r in PLAIN if r.step is row.step and r.key != key)
    result = apply_form(stored, row.step, {other.key: default_shown_of(other)})
    assert result == stored


def test_an_unchanged_form_keeps_the_regulator_rule_off() -> None:
    """J.4: the flag switched off stays off when the form is confirmed as it was shown."""
    stored = opts(level=LEVEL_ADVANCED, zone={"demand_rule": False})
    assert stored["zone"] == {"demand_rule": False}
    shown = {k: v for k, v in form_values(stored, REQ).items() if v is not None}
    assert shown["demand_rule"] is False
    assert apply_form(stored, REQ, shown) == stored
    assert apply_form(stored, REQ, {}) == stored
    assert settings_from_options(apply_form(stored, REQ, shown))[0].zone.demand_rule is False


def test_the_regulator_rule_switched_back_on_is_not_stored() -> None:
    stored = opts(level=LEVEL_ADVANCED, zone={"demand_rule": False})
    assert apply_form(stored, REQ, {"demand_rule": True}) == ADV


def test_apply_form_takes_only_the_steps_own_keys() -> None:
    """Unknown answer keys, and the keys of other steps, are ignored."""
    answers = {
        "wait_min": moved(ROW["wait_min"]),
        "request_on_pct": moved(ROW["request_on_pct"]),
        "nope": 1,
        "level": LEVEL_SIMPLE,
        "alone": ["z1"],
        "restore_defaults": True,
    }
    result = apply_form(ADV, WHEN, answers)
    assert result == with_value(ROW["wait_min"], moved_stored(ROW["wait_min"]))


def test_apply_form_does_not_change_its_inputs() -> None:
    options = opts(
        level=LEVEL_ADVANCED,
        alone=("z1",),
        zone={"wait_s": moved_stored(ROW["wait_min"])},
        house={"power_on_w": 3000.0, "power_off_w": 2100.0},
        later_key={"nested": [1, 2]},
    )
    answers = {"wait_min": moved(ROW["wait_min"]), "power_on_w": 4000.0}
    before_options, before_answers = copy.deepcopy(options), copy.deepcopy(answers)
    for step in (WHEN, REQ):
        apply_form(options, step, answers)
        assert options == before_options
        assert answers == before_answers
    general = {LEVEL: LEVEL_SIMPLE, RESTORE: True}
    before_general = copy.deepcopy(general)
    apply_form(options, Step.GENERAL, general)
    assert options == before_options
    assert general == before_general


def test_apply_form_keeps_an_unknown_top_level_key_and_the_other_groups() -> None:
    options = opts(
        level=LEVEL_ADVANCED,
        alone=("z1",),
        house={"call_on": moved_stored(ROW["call_on"])},
        later_key="x",
    )
    result = apply_form(options, WHEN, {"wait_min": moved(ROW["wait_min"])})
    assert result["later_key"] == "x"
    assert result["alone"] == ["z1"]
    assert result["house"] == options["house"]
    assert "wait_s" in result["zone"]


def test_the_power_start_alone_gives_the_stop_at_the_share_of_it() -> None:
    result = apply_form(ADV, REQ, {"power_on_w": 3000})
    assert result["house"] == {"power_on_w": 3000.0, "power_off_w": 2100.0}
    assert all(isinstance(value, float) for value in result["house"].values())


def test_the_computed_stop_is_at_least_one_watt() -> None:
    result = apply_form(ADV, REQ, {"power_on_w": 1})
    assert result["house"]["power_off_w"] == 1.0
    assert isinstance(result["house"]["power_off_w"], float)


def test_a_start_of_two_watts_alone_stores_two_and_one() -> None:
    """J.4: the smallest start that leaves room for the automatic stop."""
    result = apply_form(ADV, REQ, {"power_on_w": 2})
    assert result["house"] == {"power_on_w": 2.0, "power_off_w": 1.0}
    assert form_errors(ADV, REQ, {"power_on_w": 2}) == {}


def test_the_computed_stop_is_rounded_to_a_whole_watt() -> None:
    start = 1234.0
    result = apply_form(ADV, REQ, {"power_on_w": start})
    assert result["house"]["power_off_w"] == float(max(1.0, round(start * POWER_OFF_SHARE)))


def test_a_given_stop_is_stored_as_given() -> None:
    result = apply_form(ADV, REQ, {"power_on_w": 3000, "power_off_w": 2500})
    assert result["house"] == {"power_on_w": 3000.0, "power_off_w": 2500.0}


def test_no_start_removes_both_even_when_stored_before() -> None:
    stored = opts(level=LEVEL_ADVANCED, house={"power_on_w": 3000.0, "power_off_w": 2100.0})
    result = apply_form(stored, REQ, {"opening_s": moved(ROW["opening_s"])})
    assert "house" not in result
    # a stop with no start is not kept either
    result = apply_form(stored, REQ, {"power_off_w": 2000})
    assert "house" not in result


def test_a_new_start_replaces_a_stored_pair() -> None:
    stored = opts(level=LEVEL_ADVANCED, house={"power_on_w": 3000.0, "power_off_w": 2100.0})
    result = apply_form(stored, REQ, {"power_on_w": 5000})
    assert result["house"] == {"power_on_w": 5000.0, "power_off_w": 3500.0}


def test_other_steps_leave_the_power_pair_alone() -> None:
    stored = opts(level=LEVEL_ADVANCED, house={"power_on_w": 3000.0, "power_off_w": 2100.0})
    for step, key in ((CALL, "call_on"), (WHEN, "wait_min")):
        result = apply_form(stored, step, {key: moved(ROW[key])})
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
    result = apply_form(ADV, row.step, {key: bad})
    stored = result[row.group.value][row.name]
    assert type(stored) is type(bad)
    assert stored is bad or stored == bad or (isinstance(bad, float) and math.isnan(stored))


@pytest.mark.parametrize("bad", ["true", 1, 0, 1.0, None, []], ids=repr)
@pytest.mark.parametrize("key", FLAG_KEYS)
def test_a_wrong_flag_is_stored_as_given(key: str, bad: Any) -> None:
    row = ROW[key]
    result = apply_form(ADV, row.step, {key: bad})
    stored = result[row.group.value][row.name]
    assert stored is bad or stored == bad
    assert type(stored) is type(bad)


# --- apply_form: the level ------------------------------------------------------------------------


def hidden_answer(row: Row) -> Any:
    """A valid answer for ``row`` (a power value is given in whole watts)."""
    if row.key == "power_on_w":
        return 3000.0
    if row.key == "power_off_w":
        return 2000.0
    return moved(row)


@pytest.mark.parametrize("key", [row.key for row in ADVANCED_ROWS])
def test_at_the_simple_level_an_answer_naming_an_advanced_field_changes_nothing(key: str) -> None:
    """J.4 "per level": the form does not show it, so an answer for it (a stale or made-up one) is
    ignored, with nothing stored and no error."""
    row = ROW[key]
    assert apply_form(CANON, row.step, {key: hidden_answer(row)}) == CANON
    garbage = {key: "yes" if row.flag else NAN}
    assert apply_form(CANON, row.step, garbage) == CANON
    assert form_errors(CANON, row.step, garbage) == {}
    if not row.optional:
        stored = with_value(row, moved_stored(row), level=LEVEL_SIMPLE)
        assert apply_form(stored, row.step, {key: default_shown_of(row)}) == stored


def test_a_simple_answer_naming_the_power_pair_changes_nothing_stored_or_not() -> None:
    answers = {"power_on_w": 4000, "power_off_w": 3000}
    assert apply_form(CANON, REQ, answers) == CANON
    stored = opts(house={"power_on_w": 3000.0, "power_off_w": 2100.0})
    assert apply_form(stored, REQ, answers) == stored
    assert apply_form(stored, REQ, {}) == stored


def test_when_to_heat_confirmed_at_the_simple_level_keeps_every_hidden_value() -> None:
    """J.4: the pair of the power, the end of the requests and the regulator's switch stay."""
    stored = opts(
        zone={
            "reached_k": moved_stored(ROW["reached_k"]),
            "demand_rule": False,
            "lasting": True,
        },
        house={"power_on_w": 3000.0, "power_off_w": 2100.0},
        alone=("z1",),
    )
    shown = {k: v for k, v in form_values(stored, WHEN).items() if v is not None}
    assert set(shown) == {"wait_on_k", "wait_min", "reached_k"}  # form_values has them all
    assert apply_form(stored, WHEN, shown) == stored
    answers = {"wait_min": moved(ROW["wait_min"]), "wait_on_k": moved(ROW["wait_on_k"])}
    result = apply_form(stored, WHEN, answers)
    assert result["house"] == stored["house"]
    assert result["alone"] == ["z1"]
    assert result["zone"]["reached_k"] == stored["zone"]["reached_k"]
    assert result["zone"]["demand_rule"] is False
    assert result["zone"]["lasting"] is True


def test_a_hidden_end_of_the_requests_is_not_changed_by_an_answer_at_the_simple_level() -> None:
    stored = opts(zone={"reached_k": moved_stored(ROW["reached_k"])})
    result = apply_form(stored, WHEN, {"reached_k": 0.0, "wait_min": moved(ROW["wait_min"])})
    assert result["zone"]["reached_k"] == stored["zone"]["reached_k"]


# --- apply_form: General --------------------------------------------------------------------------


def rich_options() -> dict[str, Any]:
    """Options with a When-to-heat value, the power pair, a zone, and advanced values in every
    advanced step, and a key of E3's."""
    return opts(
        level=LEVEL_ADVANCED,
        alone=("z1",),
        zone={
            "wait_s": moved_stored(ROW["wait_min"]),
            "reached_k": moved_stored(ROW["reached_k"]),
            "demand_rule": False,
            "request_off": moved_stored(ROW["request_off_pct"]),
            "opening_s": moved_stored(ROW["opening_s"]),
        },
        house={
            "power_on_w": 3000.0,
            "power_off_w": 2100.0,
            "call_on": moved_stored(ROW["call_on"]),
            "persist_s": moved_stored(ROW["call_persist_s"]),
        },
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


def test_restore_removes_every_advanced_value_and_keeps_the_wait() -> None:
    """J.4: it clears the power pair, ``alone``, the end of the requests, the regulator's switch
    and every other advanced value; it keeps the wait (and the cold zone's shortfall)."""
    before = rich_options()
    result = apply_form(before, Step.GENERAL, {LEVEL: LEVEL_SIMPLE, RESTORE: True})
    assert result["level"] == LEVEL_SIMPLE
    assert result["alone"] == []
    assert result["later_key"] == "x"
    assert result["zone"] == {"wait_s": before["zone"]["wait_s"]}
    assert "house" not in result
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
    """The restore would bring back an end of the requests (``reached_k``) that the stored
    shortfall (``wait_on_k``) no longer exceeds: refused, naming the box. With the real ranges this
    cannot happen (the shortfall's smallest value is above the end's largest default), so the
    defaults are patched."""
    patch_defaults(zone={"reached_k": 0.45})
    # canonical against the patched defaults: both values differ from them
    options = {**ADV, "zone": {"wait_on_k": 0.4, "reached_k": 0.1}}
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
    assert options["zone"] == {"wait_on_k": 0.4, "reached_k": 0.1}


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
    "power_short": Pair(REQ, "power_short_on_k", "power_short_off_k", 0.5, 0.5, 0.45, (0.2, 0.9)),
    "power": Pair(REQ, "power_on_w", "power_off_w", 3000.0, 3000.0, 2999.0, (3000.0, 3500.0)),
    "call": Pair(CALL, "call_on", "call_off", 2.0, 2.0, 1.5, (2.0, 3.0)),
}
HIGH_START = opts(level=LEVEL_ADVANCED, zone={"partial_on_k": 1.0})
"""The slightly cold start high, so that only the cold zone's start decides about the end."""


@pytest.mark.parametrize("unit", UNITS)
@pytest.mark.parametrize("pair", list(PAIRS))
def test_an_off_value_equal_to_its_on_value_is_named_on_the_off_key(
    pair: str, unit: tuple[Degrees, float]
) -> None:
    degrees, per_k = unit
    p = PAIRS[pair]
    scale = per_k if ROW[p.on_key].unit is DEG else 1.0
    answers = {p.on_key: round(p.on * scale, 2), p.off_key: round(p.equal * scale, 2)}
    assert form_errors(ADV, p.step, answers, degrees) == {p.off_key: NOT_BELOW}


@pytest.mark.parametrize("unit", UNITS)
@pytest.mark.parametrize("pair", list(PAIRS))
def test_an_off_value_just_below_its_on_value_is_fine(
    pair: str, unit: tuple[Degrees, float]
) -> None:
    degrees, per_k = unit
    p = PAIRS[pair]
    scale = per_k if ROW[p.on_key].unit is DEG else 1.0
    answers = {p.on_key: round(p.on * scale, 2), p.off_key: round(p.below * scale, 2)}
    assert form_errors(ADV, p.step, answers, degrees) == {}


@pytest.mark.parametrize("pair", [name for name, p in PAIRS.items() if p.swapped is not None])
def test_swapped_on_and_off_values_name_the_off_key(pair: str) -> None:
    """Contradictory: the values the wrong way round."""
    p = PAIRS[pair]
    assert p.swapped is not None
    answers = {p.on_key: p.swapped[0], p.off_key: p.swapped[1]}
    assert form_errors(ADV, p.step, answers) == {p.off_key: NOT_BELOW}


@pytest.mark.parametrize("unit", UNITS)
def test_the_end_of_the_requests_against_the_cold_start_equal_below_and_swapped(
    unit: tuple[Degrees, float],
) -> None:
    """M.4: ``reached_k`` equal to ``wait_on_k`` is refused, just under is fine, swapped refused."""
    degrees, per_k = unit

    def shown(value: float) -> float:
        return round(value * per_k, 2)

    for wait, reached, expected in (
        (0.5, 0.5, {"reached_k": NOT_BELOW}),
        (0.5, 0.45, {}),
        (0.3, 0.45, {"reached_k": NOT_BELOW}),
        (0.5, 0.0, {}),
    ):
        answers = {"wait_on_k": shown(wait), "reached_k": shown(reached)}
        assert form_errors(HIGH_START, WHEN, answers, degrees) == expected, (wait, reached)


def test_an_off_value_typed_alone_is_judged_against_the_stored_on_value() -> None:
    row_off = ROW["call_off"]
    assert form_errors(ADV, CALL, {"call_off": 5.0}) == {"call_off": NOT_BELOW}
    # the on value typed alone, over a stored off value above it: the off key is named
    stored = with_value(row_off, 2.5)
    assert form_errors(stored, CALL, {"call_on": 2.0}) == {"call_off": NOT_BELOW}


def test_the_cold_zones_shortfall_may_equal_the_grade_and_not_exceed_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With the real ranges the default grade is the wait's own top, so the form takes nothing
    above it; the refusal is judged against a lower grade (1 K) that ``defaults()`` is patched to
    give — the grade is not a field the form shows."""
    grade = ZoneParams().level2_shortfall_k
    low, high = field_range(ZoneParams, "wait_on_k") or (0.0, 0.0)
    assert low <= grade <= high
    assert form_errors(CANON, WHEN, {"wait_on_k": grade}) == {}
    assert grade == high  # nothing the form takes is above the default grade
    lower = {
        **options_module.defaults(),
        Z: replace(ZoneParams(), level2_shortfall_k=1.0, level3_shortfall_k=2.0),
    }
    monkeypatch.setattr(options_module, "defaults", lambda: dict(lower))
    assert form_errors(CANON, WHEN, {"wait_on_k": 1.0}) == {}
    above = round(1.0 + 0.05, 6)
    assert above <= high
    assert form_errors(CANON, WHEN, {"wait_on_k": above}) == {
        "wait_on_k": OptionError.WAIT_ABOVE_GRADE.value
    }


@pytest.mark.parametrize("unit", UNITS)
def test_a_wait_above_a_lower_grade_is_named_in_either_unit(
    monkeypatch: pytest.MonkeyPatch, unit: tuple[Degrees, float]
) -> None:
    degrees, per_k = unit
    lower = {
        **options_module.defaults(),
        Z: replace(ZoneParams(), level2_shortfall_k=1.0, level3_shortfall_k=2.0),
    }
    monkeypatch.setattr(options_module, "defaults", lambda: dict(lower))
    assert form_errors(CANON, WHEN, {"wait_on_k": round(1.0 * per_k, 2)}, degrees) == {}
    assert form_errors(CANON, WHEN, {"wait_on_k": round(1.05 * per_k, 2)}, degrees) == {
        "wait_on_k": OptionError.WAIT_ABOVE_GRADE.value
    }


def test_the_end_of_the_requests_must_stay_below_the_cold_zones_shortfall() -> None:
    """M.2 at the advanced level: ``reached_k`` stored, When to heat answers a ``wait_on_k`` that
    does not leave room for it: the error is on ``reached_k`` itself (shown on that page)."""
    reached, partial = 0.2, 0.3
    assert reached != ZoneParams().reached_k
    assert partial != ZoneParams().partial_on_k
    stored = opts(level=LEVEL_ADVANCED, zone={"reached_k": reached, "partial_on_k": partial})
    assert stored["zone"] == {"reached_k": reached, "partial_on_k": partial}
    assert form_errors(stored, WHEN, {"wait_on_k": reached}) == {"reached_k": NOT_BELOW}
    assert form_errors(stored, WHEN, {"wait_on_k": reached + 0.05}) == {}


def test_the_end_not_below_the_slightly_cold_start_names_that_start_on_its_page() -> None:
    """M.2 on "Other reasons to heat" (advanced level): the end is hidden there, so
    ``partial_on_k`` gets ``not_above_reached``."""
    stored = opts(level=LEVEL_ADVANCED, zone={"reached_k": 0.2})
    assert form_errors(stored, REQ, {"partial_on_k": 0.2}) == {"partial_on_k": NOT_ABOVE}
    assert form_errors(stored, REQ, {"partial_on_k": 0.25}) == {}


def test_at_the_simple_level_the_hidden_end_blames_the_cold_zones_shortfall() -> None:
    """M.2: ``reached_k`` is hidden, so ``wait_on_k`` gets ``not_above_reached`` and ``low`` is
    the hidden value (see ``error_values``)."""
    stored = opts(zone={"reached_k": 0.2})
    assert form_errors(stored, WHEN, {"wait_on_k": 0.2}) == {"wait_on_k": NOT_ABOVE}
    assert form_errors(stored, WHEN, {"wait_on_k": 0.25}) == {}


def test_a_hidden_end_that_fails_by_another_value_does_not_blame_the_shortfall() -> None:
    """The remap is for a ``reached_k`` that fails as ``not_below_on`` only: an out-of-range end
    stored is not blamed on the cold zone's field."""
    for bad in (NAN, 5.0, "x", True, -1.0):
        stored = opts(zone={"reached_k": bad})
        errors = form_errors(stored, WHEN, {"wait_on_k": 0.55})
        assert NOT_ABOVE not in errors.values(), bad
        assert errors == {}, bad


@pytest.mark.parametrize("bad", [NAN, math.inf, -0.01, 0.51, "0.1", True, None, [], 10**400])
def test_the_end_of_the_requests_out_of_range_is_named_on_itself(bad: Any) -> None:
    """M.4: NaN, text, bool, negative, 0.51 (and the rest)."""
    assert form_errors(ADV, WHEN, {"reached_k": bad}) == {"reached_k": OOR}


@pytest.mark.parametrize("which", ["wait_on_k", "partial_on_k"])
def test_the_end_of_the_requests_equal_to_either_start_is_named(which: str) -> None:
    """M.4: equal to ``wait_on_k`` or ``partial_on_k``."""
    starts = {"wait_on_k": 0.4, "partial_on_k": 0.5}
    if which == "partial_on_k":
        starts = {"wait_on_k": 0.5, "partial_on_k": 0.4}
    stored = opts(level=LEVEL_ADVANCED, zone=starts)
    assert form_errors(stored, WHEN, {"reached_k": 0.4}) == {"reached_k": NOT_BELOW}
    assert form_errors(stored, WHEN, {"reached_k": 0.35}) == {}


def test_the_end_of_the_requests_at_zero_is_allowed() -> None:
    """M.1: 0 is allowed (the vote ends exactly at the setpoint)."""
    assert form_errors(ADV, WHEN, {"reached_k": 0.0}) == {}
    assert apply_form(ADV, WHEN, {"reached_k": 0.0})["zone"]["reached_k"] == 0.0


def test_a_stop_without_a_start_is_named_with_the_other_errors_of_the_form() -> None:
    errors = form_errors(ADV, REQ, {"power_off_w": 2000})
    assert errors == {"power_off_w": OptionError.POWER_OFF_WITHOUT_ON.value}
    # J.1: the power pair's errors are collected with the others, not returned alone
    answers = {"power_off_w": 2000, "opening_s": -5, "request_on_pct": 50, "request_off_pct": 50}
    found = form_errors(ADV, REQ, answers)
    assert found == {
        "request_off_pct": NOT_BELOW,
        "power_off_w": OptionError.POWER_OFF_WITHOUT_ON.value,
        "opening_s": OOR,
    }
    assert list(found) == ["request_off_pct", "power_off_w", "opening_s"]


def test_a_power_error_and_another_sections_error_are_both_collected() -> None:
    """J.4: two sections wrong together, both named, in the form's order."""
    found = form_errors(ADV, REQ, {"power_on_w": 1, "zone_persist_s": 99999})
    assert found == {
        "power_on_w": OptionError.POWER_ON_TOO_LOW.value,
        "zone_persist_s": OOR,
    }
    assert list(found) == ["power_on_w", "zone_persist_s"]


def test_a_stop_equal_to_the_start_is_named() -> None:
    assert form_errors(ADV, REQ, {"power_on_w": 3000, "power_off_w": 3000}) == {
        "power_off_w": NOT_BELOW
    }
    assert form_errors(ADV, REQ, {"power_on_w": 3000, "power_off_w": 3500}) == {
        "power_off_w": NOT_BELOW
    }
    assert form_errors(ADV, REQ, {"power_on_w": 3000, "power_off_w": 2999}) == {}


def test_a_start_of_one_watt_alone_leaves_no_room_for_the_stop() -> None:
    assert form_errors(ADV, REQ, {"power_on_w": 1}) == {
        "power_on_w": OptionError.POWER_ON_TOO_LOW.value
    }
    # two watts leave room for the automatic stop of one
    assert form_errors(ADV, REQ, {"power_on_w": 2}) == {}


def test_a_start_alone_is_fine_when_the_computed_stop_is_below_it() -> None:
    assert form_errors(ADV, REQ, {"power_on_w": 3000}) == {}
    assert form_errors(ADV, REQ, {"opening_s": moved(ROW["opening_s"])}) == {}


def test_a_start_below_the_range_is_out_of_range() -> None:
    assert form_errors(ADV, REQ, {"power_on_w": 0.5, "power_off_w": 1.0}) == {"power_on_w": OOR}
    # a start of half a watt with no stop is named on the start, one way or the other
    named = form_errors(ADV, REQ, {"power_on_w": 0.5})
    assert list(named) == ["power_on_w"]
    assert named["power_on_w"] in (OOR, OptionError.POWER_ON_TOO_LOW.value)


def test_the_power_range_ends_are_accepted() -> None:
    low, high = field_range(HouseParams, "power_on_w") or (0.0, 0.0)
    assert form_errors(ADV, REQ, {"power_on_w": high, "power_off_w": low}) == {}
    assert form_errors(ADV, REQ, {"power_on_w": high + 1, "power_off_w": low}) == {
        "power_on_w": OOR
    }
    assert form_errors(ADV, REQ, {"power_on_w": 3000, "power_off_w": high + 1}) == {
        "power_off_w": OOR
    }


def test_a_house_hold_of_zero_is_fine_now_that_the_start_delay_is_gone() -> None:
    """The rule "a start delay needs a hold" went with the delay: the hold (the power criterion's)
    stands alone, and an answer for the gone key is not a form key."""
    assert form_errors(ADV, REQ, {"call_persist_s": 0}) == {}
    stored = with_value(ROW["call_persist_s"], 0.0)
    assert stored["house"] == {"persist_s": 0.0}
    assert all_errors(stored) == {}
    assert first_problem(stored) is None
    assert form_errors(ADV, REQ, {"call_persist_s": 0, "start_delay_min": 1}) == {}
    assert "start_delay_min" not in form_values(ADV, REQ)
    assert "settle_max_min" not in form_values(ADV, REQ)


def test_an_error_of_another_steps_field_is_not_returned() -> None:
    """Stored errors in one step do not block another, and the reverse."""
    broken = opts(
        level=LEVEL_ADVANCED,
        zone={"request_on": 0.5, "request_off": 0.5},
        house={"call_on": 2.0, "call_off": 2.0},
    )
    assert all_errors(broken)  # the stored state has errors …
    assert form_errors(broken, WHEN, {"wait_min": moved(ROW["wait_min"])}) == {}
    # … which belong to their own steps
    assert form_errors(broken, REQ, {"zone_persist_s": moved(ROW["zone_persist_s"])}) == {
        "request_off_pct": NOT_BELOW
    }
    assert form_errors(broken, CALL, {"call_persist_s": moved(ROW["call_persist_s"])}) == {
        "call_off": NOT_BELOW
    }


def test_an_advanced_error_is_not_named_by_a_form_that_does_not_show_it() -> None:
    """J.1: ``form_errors`` names only shown fields: at the simple level the advanced steps show
    nothing, so a stored clash there is no form's error (``first_problem`` sends it to General)."""
    broken = opts(
        zone={"request_on": 0.5, "request_off": 0.5}, house={"call_on": 2.0, "call_off": 2.0}
    )
    assert all_errors(broken)
    for step in (WHEN, REQ, CALL):
        assert form_errors(broken, step, {}) == {}


def numeric_bad_values(row: Row, per_k: float = 1.0) -> dict[str, Any]:
    low, high = bounds(row, per_k)
    return {
        "below": round(low - 0.001, 6),
        "above": round(high + 0.001, 6),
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
    (row.key, case, label)
    for row in NUMERIC
    for case in numeric_bad_values(row)
    for label in ("c", "f")
    if not (row.optional and case == "none")  # an empty power field means "off", not a wrong value
    if not (row.unit is not DEG and label == "f")  # only a difference follows the unit
]


@pytest.mark.parametrize(
    ("key", "case", "label"), BAD_CASES, ids=[f"{k}-{c}-{u}" for k, c, u in BAD_CASES]
)
def test_a_wrong_number_is_out_of_range_on_its_key_and_nothing_else(
    key: str, case: str, label: str
) -> None:
    """Negative: just below the minimum, just above the maximum, NaN, infinities, a bool, text,
    nothing, a whole number too large for a float — in °C and °F."""
    row = ROW[key]
    degrees = CELSIUS if label == "c" else FAHRENHEIT
    bad = numeric_bad_values(row, degrees.per_k)[case]
    assert form_errors(ADV, row.step, bad_answers(row, bad), degrees) == {key: OOR}


FLAG_CASES = [(key, bad) for key in FLAG_KEYS for bad in ("true", 1, 0, None, [])]


@pytest.mark.parametrize(("key", "bad"), FLAG_CASES, ids=[f"{k}-{b!r}" for k, b in FLAG_CASES])
def test_a_wrong_flag_is_out_of_range_on_its_key(key: str, bad: Any) -> None:
    row = ROW[key]
    assert form_errors(ADV, row.step, {key: bad}) == {key: OOR}


@pytest.mark.parametrize("unit", UNITS)
@pytest.mark.parametrize("key", PLAIN_KEYS)
def test_the_ends_of_every_range_are_accepted(key: str, unit: tuple[Degrees, float]) -> None:
    """Positive: the shown range's ends, where no pair rule forbids them, give no error."""
    degrees, per_k = unit
    row = ROW[key]
    if row.flag:
        for value in (True, False):
            assert form_errors(ADV, row.step, {key: value}, degrees) == {}
        return
    shown = shown_range(ROW_FIELD[key], degrees)
    assert shown is not None
    low, high = bounds(row, per_k)
    assert shown == (low, high)
    for end in (low, high):
        errors = form_errors(ADV, row.step, {key: end}, degrees)
        # an end may be refused by the pair or the grade it sits in, never as out of range
        assert errors.get(key) != OOR, (key, end)


@pytest.mark.parametrize("unit", UNITS)
def test_the_end_of_the_requests_range_ends_are_stored_exactly(
    unit: tuple[Degrees, float],
) -> None:
    degrees, per_k = unit
    low, high = bounds(ROW["reached_k"], per_k)
    assert apply_form(ADV, WHEN, {"reached_k": low}, degrees)["zone"]["reached_k"] == 0.0
    # the highest value is not below the starts: stored as asked, refused by the pair
    stored = apply_form(ADV, WHEN, {"reached_k": high}, degrees)["zone"]["reached_k"]
    assert stored == 0.5
    assert form_errors(ADV, WHEN, {"reached_k": high}, degrees) == {"reached_k": NOT_BELOW}


# --- error_values ---------------------------------------------------------------------------------


def test_error_values_of_an_out_of_range_field_are_its_shown_limits() -> None:
    low_s, high_s = stored_bounds(ROW["wait_min"])
    assert error_values(ADV, WHEN, "wait_min", OOR) == {
        "low": ref_shown(MIN, low_s),
        "high": ref_shown(MIN, high_s),
    }
    for degrees in (CELSIUS, FAHRENHEIT):
        low, high = shown_range(ROW_FIELD["wait_on_k"], degrees) or (0.0, 0.0)
        assert error_values(ADV, WHEN, "wait_on_k", OOR, degrees) == {"low": low, "high": high}
    assert error_values(ADV, WHEN, "wait_on_k", OOR, FAHRENHEIT) == {"low": 0.36, "high": 3.6}


def test_error_values_name_the_partner_of_a_pair() -> None:
    assert error_values(ADV, CALL, "call_off", NOT_BELOW) == {"other": "call_on"}
    assert error_values(ADV, REQ, "request_off_pct", NOT_BELOW) == {"other": "request_on_pct"}
    assert error_values(ADV, REQ, "lasting_off_pct", NOT_BELOW) == {"other": "lasting_on_pct"}
    assert error_values(ADV, REQ, "power_short_off_k", NOT_BELOW) == {"other": "power_short_on_k"}
    assert error_values(ADV, REQ, "power_off_w", NOT_BELOW) == {"other": "power_on_w"}


def test_the_end_of_the_requests_names_the_start_it_is_not_below() -> None:
    """M.2: ``wait_on_k``, or ``partial_on_k`` when that is the one it is not below."""
    both = opts(
        level=LEVEL_ADVANCED, zone={"reached_k": 0.4, "wait_on_k": 0.35, "partial_on_k": 0.3}
    )
    assert error_values(both, WHEN, "reached_k", NOT_BELOW) == {"other": "wait_on_k"}
    only_partial = opts(
        level=LEVEL_ADVANCED, zone={"reached_k": 0.28, "wait_on_k": 0.6, "partial_on_k": 0.25}
    )
    assert error_values(only_partial, WHEN, "reached_k", NOT_BELOW) == {"other": "partial_on_k"}


@pytest.mark.parametrize("unit", UNITS)
def test_not_above_reached_gives_the_hidden_value_as_low_in_the_shown_unit(
    unit: tuple[Degrees, float],
) -> None:
    degrees, per_k = unit
    stored = opts(zone={"reached_k": 0.2})
    assert error_values(stored, WHEN, "wait_on_k", NOT_ABOVE, degrees) == {
        "low": round(0.2 * per_k, 2)
    }


def test_not_above_reached_of_a_damaged_end_gives_the_default_not_the_damage() -> None:
    for bad in (NAN, 5.0, "x", None, True):
        stored = opts(zone={"reached_k": bad})
        found = error_values(stored, WHEN, "wait_on_k", NOT_ABOVE)
        assert found == {"low": ZoneParams().reached_k}, bad


def test_the_wait_above_the_grade_gives_the_grade_as_high() -> None:
    grade = ZoneParams().level2_shortfall_k
    code = OptionError.WAIT_ABOVE_GRADE.value
    assert error_values(CANON, WHEN, "wait_on_k", code) == {"high": grade}
    assert error_values(CANON, WHEN, "wait_on_k", code, FAHRENHEIT) == {
        "high": round(grade * 1.8, 2)
    }


def test_power_on_too_low_gives_two_watts_as_the_smallest_start() -> None:
    """J.1: the smallest whole start whose automatic stop fits (1 gives 1, 2 gives 1)."""
    code = OptionError.POWER_ON_TOO_LOW.value
    assert error_values(ADV, REQ, "power_on_w", code) == {"low": 2}
    assert error_values(ADV, REQ, "power_on_w", code, FAHRENHEIT) == {"low": 2}


@pytest.mark.parametrize(
    "code",
    [
        OptionError.POWER_OFF_WITHOUT_ON.value,
        OptionError.RESTORE_CONFLICT.value,
        OptionError.HIDDEN_CONFLICT.value,
    ],
)
def test_the_errors_with_no_number_in_their_text_have_no_values(code: str) -> None:
    assert error_values(ADV, REQ, "power_off_w", code) == {}


@pytest.mark.parametrize("code", ["nope", "", None, 5, [], math.nan])
def test_an_unknown_code_gives_nothing_and_does_not_raise(code: Any) -> None:
    assert error_values(ADV, WHEN, "wait_on_k", code) == {}


@pytest.mark.parametrize("key", ["nope", "", "level", "alone", "restore_defaults", None, 5])
def test_an_unknown_key_gives_nothing_for_the_errors_that_need_a_field(key: Any) -> None:
    for code in (OOR, NOT_BELOW):
        assert error_values(ADV, WHEN, key, code) == {}


def test_error_values_do_not_change_their_input() -> None:
    options = opts(level=LEVEL_ADVANCED, zone={"reached_k": 0.4})
    before = copy.deepcopy(options)
    for code in OptionError:
        error_values(options, WHEN, "reached_k", code.value)
    assert options == before


# --- alone_from_answer ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("stored", "offered", "ticked", "existing", "expected"),
    [
        (["a", "b"], ["a", "b"], ["a"], ["a", "b"], ["a"]),
        ([], ["a", "b"], ["b", "a"], ["a", "b"], ["a", "b"]),
        (["a"], ["a", "b"], [], ["a", "b"], []),
        # an id never offered is not taken from the answer
        ([], ["a"], ["a", "x"], ["a", "x"], ["a"]),
        # stored and not offered stays while VT still has it
        (["gone", "z"], ["a"], ["a"], ["a", "z"], ["a", "z"]),
        # ... and is dropped once deleted from VT
        (["gone", "z"], ["a"], ["a"], ["a"], ["a"]),
        # VT unreadable: everything stored and not offered stays
        (["gone", "z"], ["a"], ["a"], None, ["a", "gone", "z"]),
        (["gone"], [], [], None, ["gone"]),
        (["gone"], [], [], [], []),
        # sorted and unique
        (["b"], ["a", "c"], ["c", "a", "c"], None, ["a", "b", "c"]),
        # an id offered and stored but not ticked is unticked
        (["a", "z"], ["a"], [], None, ["z"]),
    ],
    ids=[
        "tick-one",
        "tick-both-sorted",
        "untick",
        "never-offered-or-counted-meanwhile",
        "stored-not-offered-exists",
        "stored-not-offered-deleted",
        "vt-unreadable-keeps",
        "vt-unreadable-nothing-offered",
        "nothing-offered-nothing-exists",
        "sorted-unique",
        "offered-and-stored-unticked",
    ],
)
def test_alone_from_answer(
    stored: list[str],
    offered: list[str],
    ticked: list[str],
    existing: list[str] | None,
    expected: list[str],
) -> None:
    assert alone_from_answer(stored, offered, ticked, existing) == expected


@pytest.mark.parametrize(
    "ticked", ["za", 5, None, {"za": True}, {"za"}, b"za", math.nan, True], ids=repr
)
def test_a_choice_that_is_no_list_counts_as_nothing_ticked(ticked: Any) -> None:
    """Negative: only a list or a tuple is an answer; the stored ids not offered still stay."""
    assert alone_from_answer(["za", "keep"], ["za"], ticked, ["za", "keep"]) == ["keep"]
    assert alone_from_answer([], ["za"], ticked, None) == []


def test_a_tuple_is_an_answer_too() -> None:
    assert alone_from_answer([], ["a", "b"], ("b",), None) == ["b"]
    assert alone_from_answer(("a", "z"), ("a",), ("a",), ("a", "z")) == ["a", "z"]


def test_entries_of_an_answer_that_are_no_text_are_left_out() -> None:
    ticked = ["a", 1, None, "", ["a"], 2.5, True, ("b",)]
    assert alone_from_answer([], ["a", "b", ""], ticked, None) == ["a"]


@pytest.mark.parametrize("stored", ["za", 5, None, {"za": 1}, math.nan, True], ids=repr)
def test_a_stored_value_that_is_no_list_keeps_nothing(stored: Any) -> None:
    assert alone_from_answer(stored, ["a"], ["a"], None) == ["a"]
    assert alone_from_answer(stored, [], [], None) == []


def test_stored_entries_that_are_no_text_are_not_kept() -> None:
    assert alone_from_answer(["z", 1, None, "", True, ["y"]], [], [], None) == ["z"]


def test_offered_entries_that_are_no_text_are_not_ids() -> None:
    assert alone_from_answer([], ["a", 1, None, ""], ["a", 1, None, ""], None) == ["a"]
    assert alone_from_answer(["x"], [], ["x"], None) == ["x"]  # stored, never offered: kept


def test_alone_from_answer_does_not_change_its_inputs() -> None:
    stored, offered, ticked = ["b", "a"], ["a", "c"], ["c"]
    existing = {"a", "b", "c"}
    snapshot = copy.deepcopy((stored, offered, ticked, existing))
    alone_from_answer(stored, offered, ticked, existing)
    assert (stored, offered, ticked, existing) == snapshot


def test_alone_from_answer_takes_any_collection_for_offered_and_existing() -> None:
    for offered in (["a"], ("a",), {"a"}, frozenset({"a"}), {"a": 1}.keys()):
        for existing in (["z"], ("z",), {"z"}, frozenset({"z"}), {"z": 1}.keys(), None):
            assert alone_from_answer(["z"], offered, ["a"], existing) == ["a", "z"]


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


@pytest.mark.parametrize("group", ["zone", "house"])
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


def test_all_errors_is_in_the_tables_order() -> None:
    options = {
        **CANON,
        "zone": {"opening_s": NAN, "wait_s": NAN, "reached_k": NAN},
        "house": {"call_on": NAN},
    }
    assert list(all_errors(options)) == ["wait_min", "reached_k", "opening_s", "call_on"]


def test_a_stored_end_not_below_a_start_is_named_on_the_end() -> None:
    """M.1 pairs: ``reached_k`` must be under ``wait_on_k`` and under ``partial_on_k``."""
    assert all_errors(opts(zone={"reached_k": 0.5})) == {"reached_k": NOT_BELOW}
    assert all_errors(opts(zone={"reached_k": 0.3, "wait_on_k": 0.4, "partial_on_k": 0.25})) == {
        "reached_k": NOT_BELOW
    }
    assert all_errors(opts(zone={"reached_k": 0.3, "wait_on_k": 0.4, "partial_on_k": 0.35})) == {}


# --- first_problem --------------------------------------------------------------------------------


def test_first_problem_is_none_when_nothing_is_wrong() -> None:
    assert first_problem(CANON) is None
    assert first_problem(rich_options()) is None
    assert first_problem(opts(level=LEVEL_ADVANCED)) is None


def test_a_hidden_end_not_below_the_cold_start_is_reported_on_the_start_when_simple() -> None:
    options = opts(zone={"reached_k": 0.45, "wait_on_k": 0.4, "partial_on_k": 0.5})
    assert first_problem(options) == (WHEN, {"wait_on_k": NOT_ABOVE})


def test_the_end_not_below_the_cold_start_is_reported_on_the_end_when_advanced() -> None:
    options = opts(level=LEVEL_ADVANCED, zone={"reached_k": 0.45, "wait_on_k": 0.4})
    assert first_problem(options) == (WHEN, {"reached_k": NOT_BELOW})


def test_a_clash_with_the_slightly_cold_start_opens_when_to_heat_when_advanced() -> None:
    """The end is shown on "When to heat" and is the field to change there."""
    options = opts(level=LEVEL_ADVANCED, zone={"reached_k": 0.2, "partial_on_k": 0.2})
    assert first_problem(options) == (WHEN, {"reached_k": NOT_BELOW})


def test_a_hidden_end_clashing_with_a_hidden_start_goes_to_general_when_simple() -> None:
    """The coders' choice: neither field is shown at the simple level, so no form can fix it —
    the "General" hidden-conflict error says so."""
    options = opts(zone={"wait_on_k": 0.5, "reached_k": 0.2, "partial_on_k": 0.2})
    assert all_errors(options) == {"reached_k": NOT_BELOW}
    assert first_problem(options) == (Step.GENERAL, {LEVEL: OptionError.HIDDEN_CONFLICT.value})
    # the same values at the advanced level lead to a form
    found = first_problem({**options, "level": LEVEL_ADVANCED})
    assert found is not None
    assert found[0] is WHEN


def test_a_when_error_comes_before_an_advanced_one() -> None:
    options = opts(
        level=LEVEL_ADVANCED, zone={"wait_s": 10.0, "request_on": 0.5, "request_off": 0.5}
    )
    assert first_problem(options) == (WHEN, {"wait_min": OOR})


def test_an_advanced_error_at_the_advanced_level_opens_that_step() -> None:
    options = opts(level=LEVEL_ADVANCED, zone={"request_on": 0.5, "request_off": 0.5})
    assert first_problem(options) == (REQ, {"request_off_pct": NOT_BELOW})
    options = opts(level=LEVEL_ADVANCED, house={"call_on": 2.0, "call_off": 2.0})
    assert first_problem(options) == (CALL, {"call_off": NOT_BELOW})
    options = opts(level=LEVEL_ADVANCED, house={"power_off_w": 2000.0})
    assert first_problem(options) == (
        REQ,
        {"power_off_w": OptionError.POWER_OFF_WITHOUT_ON.value},
    )


def test_the_advanced_steps_come_in_menu_order() -> None:
    options = opts(
        level=LEVEL_ADVANCED,
        zone={"request_on": 0.5, "request_off": 0.5},
        house={"call_on": 2.0, "call_off": 2.0},
    )
    found = first_problem(options)
    assert found is not None
    assert found[0] is REQ


@pytest.mark.parametrize(
    "bad",
    [
        {"zone": {"request_on": 0.5, "request_off": 0.5}},
        {"house": {"call_on": 2.0, "call_off": 2.0}},
        {"zone": {"lasting": "true"}},
        {"zone": {"demand_rule": "yes"}},
        {"house": {"power_off_w": 2000.0}},
        {"house": {"power_on_w": 3000.0}},
    ],
    ids=["requests", "call", "flag", "demand-rule", "power-stop", "power-start"],
)
def test_an_advanced_error_at_the_simple_level_goes_to_general_never_to_a_hidden_step(
    bad: dict[str, Any],
) -> None:
    """The step must be one the current menus offer: at the simple level, General says so (the
    power pair is advanced now, like every other field of the advanced steps)."""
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
    assert first_problem(options) == (WHEN, {"wait_min": OOR})


@pytest.mark.parametrize("bad", [[], None], ids=repr)
def test_a_zone_group_that_is_not_a_mapping_opens_what_the_level_shows(bad: Any) -> None:
    found = first_problem({**CANON, "zone": bad})
    assert found is not None
    assert found[0] is WHEN
    assert set(found[1]) == {"wait_on_k", "wait_min"}


@pytest.mark.parametrize("bad", [[], None], ids=repr)
def test_a_house_group_that_is_not_a_mapping_goes_to_general_when_simple(bad: Any) -> None:
    """The house group's fields are all advanced: at the simple level no step shows one."""
    assert first_problem({**CANON, "house": bad}) == (
        Step.GENERAL,
        {LEVEL: OptionError.HIDDEN_CONFLICT.value},
    )
    advanced = first_problem({**ADV, "house": bad})
    assert advanced is not None
    assert advanced[0] is REQ
    assert set(advanced[1]) == {"power_on_w", "power_off_w", "call_persist_s"}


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


def test_merged_does_not_bring_back_the_reading_group_of_an_older_version() -> None:
    """``reading`` went to ``GONE_KEYS``: neither the flow's nor the entry's copy is kept."""
    flow = {"level": LEVEL_SIMPLE, "alone": []}
    current = {"level": LEVEL_SIMPLE, "alone": [], "reading": {"stale_cycles": 3.0}}
    assert "reading" not in merged(flow, current)
    assert "reading" not in merged({**flow, "reading": {"x": 1}}, current)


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


@pytest.mark.parametrize("group", ["zone", "house"])
@pytest.mark.parametrize("bad", [[], "x", None, 5, True, ("a",)], ids=repr)
def test_a_group_that_is_not_a_mapping_is_dropped_with_its_name(group: str, bad: Any) -> None:
    assert clean_options({"level": "simple", "alone": [], group: bad}) == (CANON, (group,))


def test_a_group_that_is_empty_is_dropped_without_a_problem() -> None:
    raw = {"level": "simple", "alone": [], "zone": {}, "house": {}}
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
        ("house", "rogue_share"),  # a check's name: not an option in 0.1
        ("zone", "rogue_share"),
        ("zone", "reached"),
        ("zone", "demand"),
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


def test_a_stored_wait_equal_to_the_default_is_dropped_and_another_is_kept() -> None:
    """F: a wait the user stored that equals the (new) default is dropped silently, one that
    differs stays; a wait never touched follows the default."""
    default = ZoneParams().wait_s
    assert clean_options({**CANON, "zone": {"wait_s": default}}) == (CANON, ())
    other = default + 300.0
    assert clean_options({**CANON, "zone": {"wait_s": other}}) == (
        {**CANON, "zone": {"wait_s": other}},
        (),
    )
    assert settings_from_options({})[0].zone.wait_s == default
    assert settings_from_options({**CANON, "zone": {"wait_s": other}})[0].zone.wait_s == other


def test_a_pair_that_clashes_drops_the_off_value_and_keeps_the_on_value() -> None:
    assert 0.4 != ZoneParams().lasting_on
    assert 0.4 != ZoneParams().lasting_off
    raw = {**CANON, "zone": {"lasting_on": 0.4, "lasting_off": 0.4}}
    cleaned, problems = clean_options(raw)
    assert cleaned == opts(zone={"lasting_on": 0.4})
    assert problems == ("zone.lasting_off",)


def test_a_stored_end_that_clashes_with_a_stored_start_drops_the_end_and_keeps_the_start() -> None:
    assert 0.4 != ZoneParams().wait_on_k
    raw = {**CANON, "zone": {"wait_on_k": 0.4, "reached_k": 0.4}}
    cleaned, problems = clean_options(raw)
    assert cleaned == opts(zone={"wait_on_k": 0.4})
    assert problems == ("zone.reached_k",)
    assert all_errors(cleaned) == {}


def test_a_stored_end_the_default_start_does_not_leave_room_for_is_dropped() -> None:
    """The end against a start left at its default: the check names the stored end."""
    start = ZoneParams().partial_on_k
    raw = {**CANON, "zone": {"reached_k": start}}
    assert clean_options(raw) == (CANON, ("zone.reached_k",))
    assert all_errors(raw) != {}


def test_a_start_the_default_end_now_reaches_is_dropped_as_the_partner(
    patch_defaults: Callable[..., None],
) -> None:
    """The check names the default end (not stored): only the stored start that really clashes
    goes, and is named; the other stored start stays."""
    patch_defaults(zone={"reached_k": 0.12})
    raw = {**CANON, "zone": {"wait_on_k": 0.5, "partial_on_k": 0.1}}
    cleaned, problems = clean_options(raw)
    assert problems == ("zone.partial_on_k",)
    assert cleaned == {**CANON, "zone": {"wait_on_k": 0.5}}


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


@pytest.mark.parametrize(
    "half", [{"power_off_w": 2000.0}, {"power_on_w": 3000.0}], ids=["stop-only", "start-only"]
)
def test_half_a_stored_power_pair_does_not_take_the_other_house_values_with_it(
    half: dict[str, float],
) -> None:
    """Only the half pair goes; the hold and the votes the user set stay (F: each value is judged
    on its own)."""
    keep = {"persist_s": HouseParams().persist_s + 60.0, "call_on": HouseParams().call_on + 0.5}
    cleaned, _ = clean_options({**CANON, "house": {**keep, **half}})
    assert cleaned.get("house") == keep


def test_a_stored_hold_of_zero_stands_alone() -> None:
    raw = {**CANON, "house": {"persist_s": 0.0}}
    assert clean_options(raw) == (opts(house={"persist_s": 0.0}), ())


def test_a_clash_drops_the_off_value_only_and_the_rest_of_the_group_stays() -> None:
    raw = {**CANON, "zone": {"lasting_on": 0.4, "lasting_off": 0.4, "request_on": 0.6}}
    cleaned, problems = clean_options(raw)
    assert problems == ("zone.lasting_off",)
    assert cleaned == opts(zone={"lasting_on": 0.4, "request_on": 0.6})
    assert all_errors(cleaned) == {}


@pytest.mark.parametrize(
    ("zone", "dropped"),
    [
        # stored before the start "slightly cold" came down to 0.15 K
        ({"reached_k": 0.15}, "zone.reached_k"),
        ({"reached_k": 0.2, "wait_on_k": 0.5}, "zone.reached_k"),
        # stored before the demand's end went up to 0.5
        ({"request_on": 0.5}, "zone.request_on"),
    ],
)
def test_a_stored_value_the_new_defaults_overtake_is_named_and_back_at_its_default(
    zone: dict[str, Any], dropped: str
) -> None:
    """An installation that chose a value the new defaults contradict: that value alone goes, it is
    named (a repair tells the user), and what stays is valid."""
    cleaned, problems = clean_options({**CANON, "zone": zone})
    assert problems == (dropped,)
    kept = {key: value for key, value in zone.items() if f"zone.{key}" != dropped}
    assert cleaned == ({**CANON, "zone": kept} if kept else CANON)
    assert all_errors(cleaned) == {}


@pytest.mark.parametrize("zone", [{"wait_on_k": 0.5}, {"request_off": 0.1}, {"partial_on_k": 0.25}])
def test_a_stored_value_the_user_chose_stays_when_the_defaults_move(zone: dict[str, Any]) -> None:
    """The former defaults, chosen again after the change, are kept like any other value."""
    assert clean_options({**CANON, "zone": zone}) == ({**CANON, "zone": zone}, ())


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
    assert problems == ("level", "alone", "zone.weight", "house")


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


# --- the older versions' settings: gone without a word (F) ----------------------------------------

OLD_SETTINGS: list[tuple[str, dict[str, Any]]] = [
    ("wait-off", {"zone": {"wait_off_k": 0.1}}),
    ("partial-off", {"zone": {"partial_off_k": 0.1}}),
    ("both-stops", {"zone": {"wait_off_k": 0.1, "partial_off_k": 0.15}}),
    ("wrong-wait-off", {"zone": {"wait_off_k": NAN}}),
    ("wrong-partial-off", {"zone": {"partial_off_k": "x"}}),
    ("out-of-range", {"zone": {"wait_off_k": 99.0, "partial_off_k": -3.0}}),
    ("default-valued", {"zone": {"wait_off_k": 0.15, "partial_off_k": 0.2}}),
    (
        "reading",
        {"reading": {"stale_cycles": 3.0, "stale_default_s": 600.0, "stale_max_s": 3600.0}},
    ),
    ("reading-damaged", {"reading": {"stale_cycles": NAN, "stale_max_s": "x"}}),
    ("reading-empty", {"reading": {}}),
    ("reading-list", {"reading": [1, 2]}),
    ("reading-none", {"reading": None}),
    ("reading-text", {"reading": "stale"}),
    ("reading-number", {"reading": 5}),
]


@pytest.mark.parametrize(
    "stored", [item[1] for item in OLD_SETTINGS], ids=[item[0] for item in OLD_SETTINGS]
)
def test_a_setting_an_older_version_had_is_dropped_without_a_problem(
    stored: dict[str, Any],
) -> None:
    """J.1/F/M: ``reading`` (whole, damaged or empty), ``wait_off_k`` and ``partial_off_k``: dropped
    without a word — no problem named, so no repair; the rest is judged as if they never were."""
    raw = {**CANON, **stored}
    cleaned, problems = clean_options(raw)
    assert problems == ()
    assert "reading" not in cleaned
    assert not {"wait_off_k", "partial_off_k"} & set(cleaned.get("zone", {}))
    settings, settings_problems = settings_from_options(raw)
    assert settings_problems == ()
    assert settings == Settings()
    assert all_errors(cleaned) == {}
    assert first_problem(cleaned) is None
    assert clean_options(cleaned) == (cleaned, ())


def test_an_older_setting_does_not_spoil_the_stored_ones_that_remain() -> None:
    wait = ZoneParams().wait_s + 300.0
    raw = {
        **CANON,
        "zone": {"wait_s": wait, "wait_off_k": 0.1, "partial_off_k": 0.1},
        "reading": {"stale_cycles": 3.0},
    }
    assert clean_options(raw) == (opts(zone={"wait_s": wait}), ())
    settings, problems = settings_from_options(raw)
    assert problems == ()
    assert settings.zone.wait_s == wait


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
    {"zone": {"wait_on_k": 0.4, "reached_k": 0.45}},
    {"zone": {"reached_k": 0.5}},
    {"zone": {"reached_k": 0.0}},
    {"zone": {"reached_k": NAN}},
    {"zone": {"reached_k": True}},
    {"zone": {"reached_k": "0.1"}},
    {"zone": {"reached_k": -0.01}},
    {"zone": {"reached_k": 0.2, "partial_on_k": 0.2}},
    {"zone": {"demand_rule": "yes"}},
    {"zone": {"demand_rule": False}},
    {"zone": {"demand_rule": 0}},
    {"zone": {"lasting": 1, "partial_shortfall": "yes"}},
    {"zone": {"wait_s": "1200"}, "house": {"call_on": True}},
    {"zone": {"wait_s": 299.0}},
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
    assert settings.checks == CheckParams()
    assert settings.zone.weight == ZoneParams().weight


# --- settings_from_options ------------------------------------------------------------------------


def test_settings_from_options_fill_the_right_dataclasses_in_the_cores_units() -> None:
    wait = ZoneParams().wait_s + 60.0
    opening = ZoneParams().opening_s + 30.0
    hold = HouseParams().persist_s + 60.0
    zone_hold = ZoneParams().persist_s + 60.0
    raw = {
        "level": "advanced",
        "alone": ["z2", "z1", "z1"],
        "zone": {
            "wait_s": wait,
            "opening_s": opening,
            "persist_s": zone_hold,
            "demand_rule": False,
            "reached_k": 0.1,
        },
        "house": {"persist_s": hold},
        "later_key": "x",
    }
    settings, problems = settings_from_options(raw)
    assert problems == ()
    assert settings == Settings(
        zone=replace(
            ZoneParams(),
            wait_s=wait,
            opening_s=opening,
            persist_s=zone_hold,
            demand_rule=False,
            reached_k=0.1,
        ),
        house=replace(HouseParams(), persist_s=hold),
        checks=CheckParams(),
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
    assert advanced_stored(opts(later_key=1)) is False


@pytest.mark.parametrize("key", [row.key for row in ADVANCED_ROWS if not row.optional])
def test_a_stored_advanced_field_is_advanced_stored(key: str) -> None:
    row = ROW[key]
    assert advanced_stored(with_value(row, moved_stored(row))) is True
    assert advanced_stored(with_value(row, moved_stored(row), level=LEVEL_SIMPLE)) is True


@pytest.mark.parametrize("key", [row.key for row in SIMPLE_ROWS])
def test_a_stored_cold_zone_field_is_not_advanced_stored(key: str) -> None:
    row = ROW[key]
    assert advanced_stored(with_value(row, moved_stored(row))) is False


def test_the_power_pair_and_the_small_zones_are_advanced_now() -> None:
    """J.1: ``advanced_stored`` goes by the field's own mark and includes ``alone``."""
    pair = opts(house={"power_on_w": 3000.0, "power_off_w": 2100.0})
    assert advanced_stored(pair) is True
    assert advanced_stored(opts(alone=("z1",))) is True
    assert advanced_stored(opts(level=LEVEL_ADVANCED)) is False  # the level is no setting


@pytest.mark.parametrize("alone", ["z1", 5, None, {"z1": 1}, math.nan, []], ids=repr)
def test_a_stored_alone_that_is_no_usable_list_is_not_advanced_stored(alone: Any) -> None:
    assert advanced_stored({**CANON, "alone": alone}) is False


def test_restore_advanced_removes_exactly_the_advanced_fields() -> None:
    before = rich_options()
    after = restore_advanced(before)
    assert after == opts(
        level=LEVEL_ADVANCED,
        zone={"wait_s": before["zone"]["wait_s"]},
        later_key="x",
    )
    assert after["alone"] == []
    assert advanced_stored(after) is False


@pytest.mark.parametrize("key", [row.key for row in ADVANCED_ROWS if not row.optional])
def test_restore_advanced_removes_each_advanced_field(key: str) -> None:
    row = ROW[key]
    assert restore_advanced(with_value(row, moved_stored(row))) == ADV


def test_restore_advanced_removes_the_power_pair_and_the_small_zones() -> None:
    stored = opts(
        level=LEVEL_ADVANCED, alone=("z1",), house={"power_on_w": 3000.0, "power_off_w": 2100.0}
    )
    assert restore_advanced(stored) == ADV


def test_restore_advanced_keeps_the_waits_and_the_cold_zones_shortfall() -> None:
    stored = opts(
        level=LEVEL_ADVANCED,
        zone={"wait_s": moved_stored(ROW["wait_min"]), "wait_on_k": moved_stored(ROW["wait_on_k"])},
    )
    assert restore_advanced(stored) == stored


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
        for key in ("start_delay_min", "settle_max_min", "wait_off_k", "partial_off_k"):
            for options in (CANON, ADV):
                assert apply_form(options, step, {key: 5}) == options
                assert form_errors(options, step, {key: 5}) == {}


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
    names = [f.name for f in dataclasses.fields(Settings)]
    assert names[names.index("joining") :] == ["joining", "heat"]  # plan K: heat after it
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


# --- the heat sensor's page (plan K §6.2): the minutes and the pump ---------------------------
#
# Two fields on their own advanced page: ``overrun_min`` (minutes, stored as ``heat.overrun_s``)
# and ``pump_entity`` (an entity id, stored as ``heat.pump_entity_id``). The pump is an entity,
# not a number: an absent answer keeps what is stored, None removes it, a text is stored as given
# and checked (``wrong_entity``, ``own_entity``).

WRONG = OptionError.WRONG_ENTITY.value
OWN = OptionError.OWN_ENTITY.value
PUMP_ID = "binary_sensor.test_pump"
OTHER_PUMP_ID = "switch.test_other_pump"
MINUTES_SHOWN = ref_shown(MIN, HeatParams().overrun_s)
"""The default minutes as the form shows them (read from the core, never a number here)."""


def heat_opts(level: str = LEVEL_ADVANCED, **heat: Any) -> dict[str, Any]:
    out: dict[str, Any] = {"level": level, "alone": []}
    if heat:
        out["heat"] = dict(heat)
    return out


def a_valid_minutes_value() -> float:
    """Shown minutes that differ from the default and are inside the range."""
    low, high = shown_range(ROW_FIELD_HEAT["overrun_min"]) or (0.0, 0.0)
    return low if MINUTES_SHOWN != low else high


ROW_FIELD_HEAT: dict[str, OptionField] = {item.key: item for item in FIELDS if item.group is HEAT}


def test_the_heat_form_shows_the_defaults_and_no_pump() -> None:
    assert form_values(ADV, HEATP) == {"overrun_min": MINUTES_SHOWN, "pump_entity": None}
    assert form_values(CANON, HEATP) == {"overrun_min": MINUTES_SHOWN, "pump_entity": None}
    assert [f.key for f in shown_fields(ADV, HEATP)] == HEAT_KEYS


def test_a_stored_minutes_value_and_pump_show_as_stored() -> None:
    options = heat_opts(overrun_s=600.0, pump_entity_id=PUMP_ID)
    assert form_values(options, HEATP) == {"overrun_min": 10.0, "pump_entity": PUMP_ID}


@pytest.mark.parametrize("level", [LEVEL_SIMPLE, "expert", None, 5], ids=repr)
def test_the_heat_page_is_for_the_advanced_level_only(level: Any) -> None:
    options = {"level": level, "alone": []}
    assert shown_fields(options, HEATP) == ()
    answers = {"overrun_min": 10, "pump_entity": PUMP_ID}
    assert apply_form(options, HEATP, answers) == options
    assert form_errors(options, HEATP, {"overrun_min": -5, "pump_entity": "sensor.x"}) == {}


def test_a_minutes_answer_is_stored_in_seconds_and_nothing_else_with_it() -> None:
    result = apply_form(ADV, HEATP, {"overrun_min": 10})
    assert result == {**ADV, "heat": {"overrun_s": 600.0}}
    assert "pump_entity_id" not in result["heat"]


@pytest.mark.parametrize("shown", [0, 60, 0.5, 59.5], ids=repr)
def test_the_ends_of_the_minutes_range_are_accepted(shown: float) -> None:
    answers = {"overrun_min": shown}
    assert form_errors(ADV, HEATP, answers) == {}
    stored = apply_form(ADV, HEATP, answers)["heat"]["overrun_s"]
    assert stored == shown * 60
    assert heat_errors(HeatParams(overrun_s=stored)) == []


@pytest.mark.parametrize(
    "bad",
    [-1, -0.01, 61, 60.01, NAN, math.inf, -math.inf, "10", True, False, None, [], 10**400],
    ids=[
        "minus-1",
        "minus-0.01",
        "61",
        "60.01",
        "nan",
        "inf",
        "minus-inf",
        "text",
        "true",
        "false",
        "none",
        "list",
        "huge",
    ],
)
def test_a_wrong_minutes_answer_is_out_of_range_and_nothing_crashes(bad: Any) -> None:
    errors = form_errors(ADV, HEATP, {"overrun_min": bad})
    assert errors == {"overrun_min": OOR}
    assert error_values(ADV, HEATP, "overrun_min", OOR) == {"low": 0.0, "high": 60.0}


def test_a_wrong_stored_minutes_value_is_named_by_all_errors() -> None:
    for bad in (-1.0, 3601.0, NAN, "x", True):
        assert all_errors({**ADV, "heat": {"overrun_s": bad}}) == {"overrun_min": OOR}


@pytest.mark.parametrize("domain", PUMP_DOMAINS)
def test_a_pump_of_each_domain_is_stored_as_given(domain: str) -> None:
    pump = f"{domain}.test_pump"
    assert form_errors(ADV, HEATP, {"pump_entity": pump}) == {}
    assert apply_form(ADV, HEATP, {"pump_entity": pump}) == {
        **ADV,
        "heat": {"pump_entity_id": pump},
    }


@pytest.mark.parametrize(
    "bad",
    [
        "sensor.x",
        "climate.x",
        "binary_sensor.",
        "0a1b2c3d4e5f60718293a4b5c6d7e8f9",
        "",
        ["switch.pump"],
        5,
        True,
        False,
        1.5,
        NAN,
        "switch.a switch.b",
        "switch.a,switch.b",
        "Switch.pump",
        "switch.pump\n",
        {"entity_id": "switch.pump"},
    ],
    ids=[
        "sensor",
        "climate",
        "no-object",
        "uuid",
        "empty-text",
        "list",
        "number",
        "true",
        "false",
        "float",
        "nan",
        "two-ids-space",
        "two-ids-comma",
        "upper-case",
        "trailing-newline",
        "dict",
    ],
)
def test_a_wrong_pump_answer_is_wrong_entity_and_nothing_crashes(bad: Any) -> None:
    errors = form_errors(ADV, HEATP, {"pump_entity": bad})
    assert errors == {"pump_entity": WRONG}
    assert error_values(ADV, HEATP, "pump_entity", WRONG) == {}


def test_a_pump_that_is_one_of_the_plugins_own_entities_is_own_entity() -> None:
    errors = form_errors(ADV, HEATP, {"pump_entity": PUMP_ID}, own_entities={PUMP_ID})
    assert errors == {"pump_entity": OWN}
    assert error_values(ADV, HEATP, "pump_entity", OWN) == {}
    # not in the plugin's own: fine; and with no list given, nothing is own
    assert form_errors(ADV, HEATP, {"pump_entity": OTHER_PUMP_ID}, own_entities={PUMP_ID}) == {}
    assert form_errors(ADV, HEATP, {"pump_entity": PUMP_ID}) == {}


def test_a_wrong_pump_beats_the_own_check_and_only_the_form_finds_own() -> None:
    both = {"pump_entity": "sensor.x"}
    assert form_errors(ADV, HEATP, both, own_entities={"sensor.x"}) == {"pump_entity": WRONG}
    stored = heat_opts(pump_entity_id=PUMP_ID)
    assert all_errors(stored) == {}  # no other check knows the plugin's entities
    assert first_problem(stored) is None


def test_a_pump_and_wrong_minutes_are_both_named() -> None:
    answers = {"overrun_min": -1, "pump_entity": "sensor.x"}
    assert form_errors(ADV, HEATP, answers) == {"overrun_min": OOR, "pump_entity": WRONG}


def test_an_unchanged_heat_form_stores_nothing() -> None:
    shown = form_values(ADV, HEATP)
    answers = {key: value for key, value in shown.items() if value is not None}
    assert apply_form(ADV, HEATP, answers) == ADV
    assert apply_form(ADV, HEATP, {**answers, "pump_entity": None}) == ADV
    assert apply_form(ADV, HEATP, {}) == ADV


def test_a_minutes_answer_equal_to_the_default_removes_the_stored_one() -> None:
    stored = heat_opts(overrun_s=a_valid_minutes_value() * 60)
    assert apply_form(stored, HEATP, {"overrun_min": MINUTES_SHOWN}) == ADV


def test_the_pump_answer_absent_keeps_none_removes_and_a_text_stores() -> None:
    stored = heat_opts(overrun_s=600.0, pump_entity_id=PUMP_ID)
    kept = apply_form(stored, HEATP, {"overrun_min": 10})
    assert kept["heat"] == {"overrun_s": 600.0, "pump_entity_id": PUMP_ID}
    kept = apply_form(stored, HEATP, {})
    assert kept["heat"] == {"overrun_s": 600.0, "pump_entity_id": PUMP_ID}
    removed = apply_form(stored, HEATP, {"overrun_min": 10, "pump_entity": None})
    assert removed["heat"] == {"overrun_s": 600.0}
    only = apply_form(heat_opts(pump_entity_id=PUMP_ID), HEATP, {"pump_entity": None})
    assert only == ADV  # the group goes when it is empty
    changed = apply_form(stored, HEATP, {"pump_entity": OTHER_PUMP_ID})
    assert changed["heat"] == {"overrun_s": 600.0, "pump_entity_id": OTHER_PUMP_ID}


def test_a_wrong_pump_is_stored_as_given_for_the_checks_to_name_never_converted() -> None:
    for bad in (5, ["x"], True, "sensor.x"):
        result = apply_form(ADV, HEATP, {"pump_entity": bad})
        assert result["heat"]["pump_entity_id"] == bad
        assert type(result["heat"]["pump_entity_id"]) is type(bad)


def test_the_heat_form_leaves_every_other_key_alone() -> None:
    options = {**rich_options(), JOINING: ["z2"]}
    result = apply_form(options, HEATP, {"overrun_min": 10, "pump_entity": PUMP_ID})
    assert result[JOINING] == ["z2"]
    assert result["later_key"] == "x"
    assert result["zone"] == options["zone"]
    assert result["house"] == options["house"]
    assert result[ALONE] == options[ALONE]


def test_stored_wrong_heat_values_are_dropped_and_named_the_other_kept() -> None:
    raw = heat_opts(overrun_s=NAN, pump_entity_id=PUMP_ID)
    cleaned, problems = clean_options(raw)
    assert cleaned == heat_opts(pump_entity_id=PUMP_ID)
    assert problems == ("heat.overrun_s",)
    raw = heat_opts(overrun_s=600.0, pump_entity_id="sensor.x")
    cleaned, problems = clean_options(raw)
    assert cleaned == heat_opts(overrun_s=600.0)
    assert problems == ("heat.pump_entity_id",)
    raw = heat_opts(overrun_s=-5.0, pump_entity_id=5)
    cleaned, problems = clean_options(raw)
    assert cleaned == ADV
    assert set(problems) == {"heat.overrun_s", "heat.pump_entity_id"}


@pytest.mark.parametrize("bad", [[], "x", None, 5, True, ("a",)], ids=repr)
def test_a_heat_group_that_is_not_a_mapping_is_dropped_with_its_name(bad: Any) -> None:
    assert clean_options({"level": "simple", "alone": [], "heat": bad}) == (CANON, ("heat",))
    settings, problems = settings_from_options({"level": "simple", "alone": [], "heat": bad})
    assert settings.heat == HeatParams()
    assert problems == ("heat",)


@pytest.mark.parametrize("bad", [[], "x", None, 5, True], ids=repr)
def test_a_heat_group_that_is_not_a_mapping_makes_both_keys_wrong(bad: Any) -> None:
    assert all_errors({**CANON, "heat": bad}) == {"overrun_min": OOR, "pump_entity": WRONG}


def test_a_heat_value_equal_to_its_default_is_removed_without_a_problem() -> None:
    raw = heat_opts(level=LEVEL_SIMPLE, overrun_s=HeatParams().overrun_s)
    assert clean_options(raw) == (CANON, ())
    assert clean_options({**CANON, "heat": {}}) == (CANON, ())


def test_a_stored_pump_of_every_domain_is_kept() -> None:
    for domain in PUMP_DOMAINS:
        raw = heat_opts(pump_entity_id=f"{domain}.pump")
        assert clean_options(raw) == (raw, ())


def test_the_settings_carry_the_heat_values_the_runtime_runs_on() -> None:
    settings, problems = settings_from_options(heat_opts(overrun_s=600.0, pump_entity_id=PUMP_ID))
    assert problems == ()
    assert settings.heat == HeatParams(overrun_s=600.0, pump_entity_id=PUMP_ID)
    settings, problems = settings_from_options(heat_opts(overrun_s=NAN, pump_entity_id=PUMP_ID))
    assert problems == ("heat.overrun_s",)
    assert settings.heat == HeatParams(pump_entity_id=PUMP_ID)
    settings, problems = settings_from_options(heat_opts(overrun_s=600.0, pump_entity_id="x.y"))
    assert problems == ("heat.pump_entity_id",)
    assert settings.heat == HeatParams(overrun_s=600.0)
    assert settings_from_options({}) == (Settings(), ())


def test_an_error_on_the_heat_page_opens_that_page_at_the_advanced_level() -> None:
    assert first_problem(heat_opts(overrun_s=NAN)) == (HEATP, {"overrun_min": OOR})
    assert first_problem(heat_opts(pump_entity_id="sensor.x")) == (HEATP, {"pump_entity": WRONG})


def test_a_heat_error_at_the_simple_level_goes_to_general_never_to_a_hidden_step() -> None:
    options = {**CANON, "heat": {"overrun_s": NAN}}
    assert first_problem(options) == (Step.GENERAL, {LEVEL: OptionError.HIDDEN_CONFLICT.value})


def test_restoring_resets_the_minutes_and_keeps_the_pump() -> None:
    options = {**rich_options(), "heat": {"overrun_s": 600.0, "pump_entity_id": PUMP_ID}}
    for restored in (
        restore_advanced(options),
        apply_form(options, Step.GENERAL, {LEVEL: LEVEL_ADVANCED, RESTORE: True}),
    ):
        assert restored["heat"] == {"pump_entity_id": PUMP_ID}
        assert restored[ALONE] == []
        assert "zone" not in restored or "opening_s" not in restored["zone"]
    only_minutes = heat_opts(overrun_s=600.0)
    assert "heat" not in restore_advanced(only_minutes)
    assert restore_advanced(restore_advanced(options)) == restore_advanced(options)


def test_a_stored_pump_alone_is_no_hidden_setting_but_stored_minutes_are() -> None:
    assert advanced_stored(heat_opts(pump_entity_id=PUMP_ID)) is False
    assert advanced_stored(heat_opts(overrun_s=600.0)) is True
    assert advanced_stored(heat_opts(overrun_s=600.0, pump_entity_id=PUMP_ID)) is True
    restored = restore_advanced(heat_opts(overrun_s=600.0, pump_entity_id=PUMP_ID))
    assert advanced_stored(restored) is False  # the menu never names what a restore cannot remove
    assert restored["heat"] == {"pump_entity_id": PUMP_ID}


def test_restoring_a_pump_alone_changes_nothing_and_the_simple_level_hides_it_not() -> None:
    options = heat_opts(pump_entity_id=PUMP_ID)
    assert restore_advanced(options) == options
    simple = heat_opts(level=LEVEL_SIMPLE, pump_entity_id=PUMP_ID)
    assert simple["heat"] == {"pump_entity_id": PUMP_ID}
    assert settings_from_options(simple)[0].heat.pump_entity_id == PUMP_ID


def test_the_revision_changes_with_each_heat_value() -> None:
    from custom_components.vtherm_fine_grained_demand.options import revision

    base = revision(ADV)
    minutes = revision(heat_opts(overrun_s=600.0))
    pump = revision(heat_opts(pump_entity_id=PUMP_ID))
    other_pump = revision(heat_opts(pump_entity_id=OTHER_PUMP_ID))
    both = revision(heat_opts(overrun_s=600.0, pump_entity_id=PUMP_ID))
    assert len({base, minutes, pump, other_pump, both}) == 5
    assert revision(heat_opts(overrun_s=600.0)) == minutes  # the same settings, the same revision
    assert revision({**ADV, "heat": {}}) == base  # an empty group is none
    assert revision(heat_opts(overrun_s=HeatParams().overrun_s)) == base


def test_save_and_finish_takes_the_heat_group_from_the_flow_like_zone_and_house() -> None:
    flow = {"level": LEVEL_ADVANCED, "alone": [], "heat": {"pump_entity_id": PUMP_ID}}
    current = {"level": LEVEL_ADVANCED, "alone": [], "heat": {"overrun_s": 600.0}, JOINING: ["z2"]}
    result = merged(flow, current)
    assert result["heat"] == {"pump_entity_id": PUMP_ID}
    assert result[JOINING] == ["z2"]
    assert "heat" not in merged({"level": LEVEL_ADVANCED, "alone": []}, current)


def test_the_heat_form_never_touches_the_zones_switched_off() -> None:
    options = {**CANON, JOINING: ["z2"]}
    adv = {**options, "level": LEVEL_ADVANCED}
    assert apply_form(adv, HEATP, {"overrun_min": 10})[JOINING] == ["z2"]
    assert apply_form(adv, HEATP, {JOINING: ["z9"]})[JOINING] == ["z2"]
    assert joining_of(apply_form(adv, HEATP, {"pump_entity": PUMP_ID})) == frozenset({"z2"})
