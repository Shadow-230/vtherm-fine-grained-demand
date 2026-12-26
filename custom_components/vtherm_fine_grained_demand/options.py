"""The plugin's settings: what the options store, what the forms show, and what they refuse.

The options store only what differs from the plugin's defaults, in the core's units, so a value
left alone follows the defaults when an update improves them. Every default and every range is
read at run time from ``core/params.py`` (``defaults()``, ``field_range``), and every check is the
core's own: a change there reaches the forms without a change here.

The layout (``plan-0.1-e2.md`` §6.2.2)::

    {"level": "simple" | "advanced",
     "alone": ["<VT entry id>", ...],          # sorted, unique, non-empty str
     "zone": {"<field>": value, ...},          # only fields that differ from the defaults
     "house": {...},                           # a group only when non-empty
     "heat": {...},
     "joining": ["<VT entry id>", ...],        # the zones switched off; written by the switch
     <any other top-level key, kept as it was>}

``joining`` is no setting of the forms: the zones' switches write it (``with_may_call``), the forms
never touch it, and "Save and finish" keeps it as it is stored at that moment (``merged``).

The boiler's pump (``heat.pump_entity_id``) is the one setting that is an entity, not a number: a
chosen device, so "Restore advanced settings" keeps it, and a stored one is no hidden setting.

A setting the plugin no longer has (the start delay, the settle limit, the picked boiler state, the
reading group, the two old stop values of the cold and the slightly cold rule) is dropped when
found stored, without a word: it is no problem of the user's.

Temperature differences are stored in kelvin. The forms show them in the user's unit through a
``Degrees`` value that the caller makes (``units.py``, the Home Assistant side): this module only
multiplies, and never adds an offset.

Pure logic: no Home Assistant import (the config flow builds the forms from these tables). Nothing
here raises, whatever it is given.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass, field, replace
from enum import StrEnum
from typing import Any, Final, cast

from .core.params import (
    CheckParams,
    HeatParams,
    HouseParams,
    ZoneParams,
    field_range,
    heat_errors,
    house_errors,
    pump_entity_ok,
    zone_errors,
)

LEVEL: Final = "level"
LEVEL_SIMPLE: Final = "simple"
LEVEL_ADVANCED: Final = "advanced"
LEVELS: Final = (LEVEL_SIMPLE, LEVEL_ADVANCED)
ALONE: Final = "alone"
JOINING: Final = "joining"
"""The key of the zones switched off ("may call the boiler" off): not in ``E2_KEYS``, so the forms,
"Restore advanced settings" and "Save and finish" leave it as it is stored."""
RESTORE: Final = "restore_defaults"
"""A form key of General (both flows): restore every advanced setting to its default."""
POWER_OFF_SHARE: Final = 0.7
"""The power criterion's stop left empty: this share of the start (definition §14.3, B-9);
draft."""
E2_KEYS: Final = frozenset({"level", "alone", "zone", "house", "heat"})
"""The top-level keys of the options E2 owns; every other key is kept as it is stored."""
GONE_KEYS: Final = frozenset({"boiler_entity_id", "reading"})
"""Top-level keys of an older version: dropped without a word when found stored."""
NO_DRIFT_TOLERANCE: Final = 1e-9
"""An answer this close to the value the form showed is the same value: the stored one stays."""


@dataclass(frozen=True, slots=True)
class Degrees:
    """How a temperature difference is shown: the user's unit of Home Assistant."""

    per_k: float
    """Shown units in one kelvin of difference: 1.0 or 1.8 (no 32: it is a difference)."""
    symbol: str
    """The unit's symbol: ``°C`` or ``°F``."""
    step: float
    """The number selector's step: 0.05 or 0.01."""


CELSIUS: Final = Degrees(1.0, "°C", 0.05)
FAHRENHEIT: Final = Degrees(1.8, "°F", 0.01)
"""Every limit, default and 0.05 K step is an exact multiple of 0.09 °F, so two decimals show
every one of them exactly."""


class Group(StrEnum):
    """A group of the options: one of the core's parameter dataclasses."""

    ZONE = "zone"
    HOUSE = "house"
    HEAT = "heat"


class Step(StrEnum):
    """A part of the menus (a form)."""

    GENERAL = "general"
    ZONES = "zones"
    WHEN = "when"
    ADVANCED_REQUESTS = "advanced_requests"
    ADVANCED_CALL = "advanced_call"
    ADVANCED_HEAT = "advanced_heat"


ADVANCED_STEPS: Final = (
    Step.ADVANCED_REQUESTS,
    Step.ADVANCED_CALL,
    Step.ZONES,
    Step.ADVANCED_HEAT,
)


class Section(StrEnum):
    """A section of a form (``step.<id>.sections.<section>`` in the translations)."""

    COLD = "cold"
    REACHED = "reached"
    REGULATOR = "regulator"
    SLIGHTLY_COLD = "slightly_cold"
    POWER = "power"
    DELAYS = "delays"


class Unit(StrEnum):
    """The unit a field is shown in."""

    PERCENT = "%"
    DEGREES = "degrees"
    """A temperature difference: the symbol is the ``Degrees`` value's."""
    SECONDS = "s"
    MINUTES = "min"
    WATTS = "W"
    VOTES = "votes"
    """The number selector's translated unit (``selector.votes.unit_of_measurement``)."""
    COUNT = ""


class OptionError(StrEnum):
    """An error a form shows on a field (``config.error.<code>`` in the translations)."""

    OUT_OF_RANGE = "out_of_range"
    NOT_BELOW_ON = "not_below_on"
    WAIT_ABOVE_GRADE = "wait_above_grade"
    NOT_ABOVE_REACHED = "not_above_reached"
    POWER_OFF_WITHOUT_ON = "power_off_without_on"
    POWER_ON_TOO_LOW = "power_on_too_low"
    RESTORE_CONFLICT = "restore_conflict"
    HIDDEN_CONFLICT = "hidden_conflict"
    WRONG_ENTITY = "wrong_entity"
    """Not the id of an entity the pump may be."""
    OWN_ENTITY = "own_entity"
    """One of the plugin's own entities."""


@dataclass(frozen=True, slots=True)
class OptionField:
    """One setting a form shows."""

    key: str
    """The form's key, unique."""
    group: Group
    name: str
    """The core dataclass field."""
    step: Step
    unit: Unit
    step_size: float
    """The selector's step (display only; Home Assistant does not round). A temperature
    difference takes ``shown_step`` instead, which follows the unit."""
    flag: bool = False
    optional: bool = False
    """May be left empty (the power pair, the pump)."""
    section: Section | None = None
    """The section of the form the field stands in; None: the form has none."""
    advanced: bool = False
    """Shown at the advanced level only."""
    entity: bool = False
    """The value is an entity id, not a number: it has no range, no step and no unit."""


_Z, _H = Group.ZONE, Group.HOUSE
_W, _AR, _AC, _AH = (
    Step.WHEN,
    Step.ADVANCED_REQUESTS,
    Step.ADVANCED_CALL,
    Step.ADVANCED_HEAT,
)
_S = Section

FIELDS: Final[tuple[OptionField, ...]] = (
    OptionField("wait_on_k", _Z, "wait_on_k", _W, Unit.DEGREES, 0.05, section=_S.COLD),
    OptionField("wait_min", _Z, "wait_s", _W, Unit.MINUTES, 1, section=_S.COLD),
    OptionField(
        "reached_k", _Z, "reached_k", _W, Unit.DEGREES, 0.05, section=_S.REACHED, advanced=True
    ),
    OptionField(
        "demand_rule",
        _Z,
        "demand_rule",
        _AR,
        Unit.COUNT,
        1,
        flag=True,
        section=_S.REGULATOR,
        advanced=True,
    ),
    OptionField(
        "request_on_pct",
        _Z,
        "request_on",
        _AR,
        Unit.PERCENT,
        1,
        section=_S.REGULATOR,
        advanced=True,
    ),
    OptionField(
        "request_off_pct",
        _Z,
        "request_off",
        _AR,
        Unit.PERCENT,
        1,
        section=_S.REGULATOR,
        advanced=True,
    ),
    OptionField(
        "lasting", _Z, "lasting", _AR, Unit.COUNT, 1, flag=True, section=_S.REGULATOR, advanced=True
    ),
    OptionField(
        "lasting_on_pct",
        _Z,
        "lasting_on",
        _AR,
        Unit.PERCENT,
        1,
        section=_S.REGULATOR,
        advanced=True,
    ),
    OptionField(
        "lasting_off_pct",
        _Z,
        "lasting_off",
        _AR,
        Unit.PERCENT,
        1,
        section=_S.REGULATOR,
        advanced=True,
    ),
    OptionField(
        "partial_shortfall",
        _Z,
        "partial_shortfall",
        _AR,
        Unit.COUNT,
        1,
        flag=True,
        section=_S.SLIGHTLY_COLD,
        advanced=True,
    ),
    OptionField(
        "partial_on_k",
        _Z,
        "partial_on_k",
        _AR,
        Unit.DEGREES,
        0.05,
        section=_S.SLIGHTLY_COLD,
        advanced=True,
    ),
    OptionField(
        "power_on_w",
        _H,
        "power_on_w",
        _AR,
        Unit.WATTS,
        1,
        optional=True,
        section=_S.POWER,
        advanced=True,
    ),
    OptionField(
        "power_off_w",
        _H,
        "power_off_w",
        _AR,
        Unit.WATTS,
        1,
        optional=True,
        section=_S.POWER,
        advanced=True,
    ),
    OptionField(
        "power_short_on_k",
        _Z,
        "power_short_on_k",
        _AR,
        Unit.DEGREES,
        0.05,
        section=_S.POWER,
        advanced=True,
    ),
    OptionField(
        "power_short_off_k",
        _Z,
        "power_short_off_k",
        _AR,
        Unit.DEGREES,
        0.05,
        section=_S.POWER,
        advanced=True,
    ),
    OptionField(
        "call_persist_s", _H, "persist_s", _AR, Unit.SECONDS, 10, section=_S.POWER, advanced=True
    ),
    OptionField(
        "opening_s", _Z, "opening_s", _AR, Unit.SECONDS, 10, section=_S.DELAYS, advanced=True
    ),
    OptionField(
        "zone_persist_s", _Z, "persist_s", _AR, Unit.SECONDS, 10, section=_S.DELAYS, advanced=True
    ),
    OptionField("call_on", _H, "call_on", _AC, Unit.VOTES, 0.5, advanced=True),
    OptionField("call_off", _H, "call_off", _AC, Unit.VOTES, 0.5, advanced=True),
    OptionField("overrun_min", Group.HEAT, "overrun_s", _AH, Unit.MINUTES, 1, advanced=True),
    OptionField(
        "pump_entity",
        Group.HEAT,
        "pump_entity_id",
        _AH,
        Unit.COUNT,
        1,
        optional=True,
        advanced=True,
        entity=True,
    ),
)
"""Every setting the forms show, in the forms' order (a page's sections follow each other). The
zones page's ``alone`` is no field of this table: its form is a list of the zones offered."""

NOT_SHOWN: Final[frozenset[tuple[Group, str]]] = frozenset(
    {
        (Group.ZONE, "weight"),
        (Group.ZONE, "level2_shortfall_k"),
        (Group.ZONE, "level3_shortfall_k"),
        (Group.ZONE, "level_s"),
        (Group.ZONE, "level_release_k"),
    }
)
"""The core's fields no form shows: they stay at their defaults (the weight is Zones' "alone";
grade 2's shortfall and its time make a very cold zone ask at once, grade 3 is information
only). ``CheckParams`` has no options group at all."""

GONE: Final[frozenset[tuple[Group, str]]] = frozenset(
    {
        (Group.ZONE, "settle_max_s"),
        (Group.ZONE, "wait_off_k"),
        (Group.ZONE, "partial_off_k"),
        (Group.HOUSE, "start_delay_s"),
    }
)
"""Stored settings of an older version the core no longer has: dropped without a word."""

_BY_KEY: Final = {item.key: item for item in FIELDS}
_BY_NAME: Final = {(item.group, item.name): item for item in FIELDS}
type _Params = ZoneParams | HouseParams | HeatParams

_OWNERS: Final[dict[Group, type[ZoneParams] | type[HouseParams] | type[HeatParams]]] = {
    Group.ZONE: ZoneParams,
    Group.HOUSE: HouseParams,
    Group.HEAT: HeatParams,
}
_POWER_ON: Final = "power_on_w"
_POWER_OFF: Final = "power_off_w"
_REACHED: Final = "reached_k"
_PAIRS: Final[tuple[tuple[Group, str, str], ...]] = (
    (Group.ZONE, "request_on", "request_off"),
    (Group.ZONE, "wait_on_k", "reached_k"),
    (Group.ZONE, "partial_on_k", "reached_k"),
    (Group.ZONE, "lasting_on", "lasting_off"),
    (Group.ZONE, "power_short_on_k", "power_short_off_k"),
    (Group.HOUSE, "call_on", "call_off"),
    (Group.HOUSE, "power_on_w", "power_off_w"),
)
"""Each (group, "on" name, "off" name): the "off" field is wrong when not below its "on". One end
may be shared: ``reached_k`` is the end of both the cold and the slightly cold start."""
_OFF_NAMES: Final = frozenset((group, off) for group, _on, off in _PAIRS)
_REACHED_STARTS: Final = ("wait_on_k", "partial_on_k")
"""The form keys of the starts ``reached_k`` must stay below, in the order a message names them."""


@dataclass(frozen=True, slots=True)
class Settings:
    """What the runtime judges with; E2 fills it from the options."""

    zone: ZoneParams = field(default_factory=ZoneParams)
    house: HouseParams = field(default_factory=HouseParams)
    checks: CheckParams = field(default_factory=CheckParams)
    alone: frozenset[str] = frozenset()
    """Zone unique ids that may start the boiler alone (weight 2)."""
    joining: frozenset[str] = frozenset()
    """Zone unique ids switched off ("may call the boiler" off): they may not start the boiler
    alone; their request counts only beside an open zone that may call."""
    heat: HeatParams = field(default_factory=HeatParams)
    """The sensor "Heat unavailable"; nothing of the decision."""


def joining_of(options: object) -> frozenset[str]:
    """The zones switched off, from the stored options. Anything but a list or tuple of non-empty
    texts is left out, without a problem named (only the switch writes it): when in doubt the zone
    counts. Never raises."""
    if not isinstance(options, Mapping):
        return frozenset()
    stored = options.get(JOINING)
    if not isinstance(stored, list | tuple):
        return frozenset()
    return frozenset(item for item in stored if isinstance(item, str) and item)


def with_may_call(
    options: Mapping[str, Any],
    unique_id: str,
    may_call: bool,
    existing: Collection[str] | None,
) -> dict[str, Any]:
    """New options (``options`` is not changed) with the zone ``unique_id`` switched on
    (``may_call``) or off. The list is sorted and unique, the key left out when empty; an id not in
    ``existing`` (VT's thermostats now) is dropped, except ``unique_id`` itself; ``existing`` None
    means unknown, and every id is kept. Every other key stays as it was. Never raises."""
    joining = set(joining_of(options))
    if may_call:
        joining.discard(unique_id)
    else:
        joining.add(unique_id)
    if existing is not None:
        joining = {item for item in joining if item == unique_id or item in existing}
    result = dict(options)
    if joining:
        result[JOINING] = sorted(joining)
    else:
        result.pop(JOINING, None)
    return result


def defaults() -> dict[Group, _Params]:
    """The plugin's defaults, fresh instances at each call: the only place E2 reads a default."""
    return {Group.ZONE: ZoneParams(), Group.HOUSE: HouseParams(), Group.HEAT: HeatParams()}


def field_of(key: str) -> OptionField | None:
    """The field shown under the form key ``key``; None for any other key."""
    return _BY_KEY.get(key)


def _finite(value: object) -> float | None:
    """The value as a finite number; None for anything else (bool, text, NaN, infinity, an int
    too large for a float)."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    try:
        number = float(value)
    except OverflowError:
        return None
    return number if math.isfinite(number) else None


def _valid(item: OptionField, value: object) -> bool:
    """Whether ``value`` (in the core's unit) is a bool for a flag, nothing or an entity the pump
    may be for an entity, or a finite number in the field's range."""
    if item.flag:
        return value is True or value is False
    if item.entity:
        return value is None or pump_entity_ok(value)
    number = _finite(value)
    limits = field_range(_OWNERS[item.group], item.name)
    return number is not None and limits is not None and limits[0] <= number <= limits[1]


def _same(item: OptionField, value: object, default: object) -> bool:
    """Whether a stored value equals its default (a flag only by identity: 1 is not True; a number
    never equals a bool)."""
    if item.flag:
        return value is default
    if item.entity:
        return value == default
    if value is None or default is None:
        return value is None and default is None
    number, expected = _finite(value), _finite(default)
    return number is not None and expected is not None and number == expected


def _default_of(item: OptionField) -> object:
    return getattr(defaults()[item.group], item.name)


def _stored_of(options: Mapping[str, Any], item: OptionField) -> object:
    """The value stored for ``item``, else its default (the value the plugin works with)."""
    group = options.get(item.group.value)
    if isinstance(group, Mapping) and item.name in group:
        return group[item.name]
    return _default_of(item)


def _decimals(degrees: Degrees) -> int:
    """Decimals of a temperature difference shown in ``degrees``: none are rounded in kelvin and
    °C; two in °F, which show every limit and default exactly."""
    return 6 if degrees.per_k == 1.0 else 2


def to_stored(field: OptionField, shown: float, degrees: Degrees = CELSIUS) -> float:
    """A value as the form shows it, in the core's unit (kelvin for a temperature difference)."""
    if field.unit is Unit.PERCENT:
        return float(shown) / 100.0
    if field.unit is Unit.MINUTES:
        return float(shown) * 60.0
    if field.unit is Unit.DEGREES and degrees.per_k != 1.0:
        return round(float(shown) / degrees.per_k, 4)
    return float(shown)


def to_shown(field: OptionField, stored: float, degrees: Degrees = CELSIUS) -> float:
    """A value in the core's unit, as the form shows it."""
    if field.unit is Unit.PERCENT:
        return round(float(stored) * 100.0, 6)
    if field.unit is Unit.MINUTES:
        return round(float(stored) / 60.0, 6)
    if field.unit is Unit.DEGREES and degrees.per_k != 1.0:
        return round(float(stored) * degrees.per_k, _decimals(degrees))
    return float(stored)


def shown_range(field: OptionField, degrees: Degrees = CELSIUS) -> tuple[float, float] | None:
    """The field's range as the form shows it (the selector's min and max); None for a flag or an
    entity."""
    if field.flag or field.entity:
        return None
    limits = field_range(_OWNERS[field.group], field.name)
    if limits is None:
        return None
    return to_shown(field, limits[0], degrees), to_shown(field, limits[1], degrees)


def shown_step(field: OptionField, degrees: Degrees = CELSIUS) -> float:
    """The selector's step: the unit's for a temperature difference, else the field's own."""
    return degrees.step if field.unit is Unit.DEGREES else field.step_size


def _step_fields(step: Step) -> tuple[OptionField, ...]:
    return tuple(item for item in FIELDS if item.step is step)


def _is_advanced(options: Mapping[str, Any]) -> bool:
    return options.get(LEVEL) == LEVEL_ADVANCED


def shown_fields(options: Mapping[str, Any], step: Step) -> tuple[OptionField, ...]:
    """The fields ``step``'s form shows at the level the options hold, in the form's order. An
    answer for any other field is ignored, and no error names one."""
    advanced = _is_advanced(options)
    return tuple(item for item in _step_fields(step) if advanced or not item.advanced)


def _copy(options: Mapping[str, Any]) -> dict[str, Any]:
    """A copy whose groups and ``alone`` can be changed without touching ``options``."""
    result = dict(options)
    for group in Group:
        value = result.get(group.value)
        if isinstance(value, Mapping):
            result[group.value] = dict(value)
    alone = result.get(ALONE)
    if isinstance(alone, list | tuple):
        result[ALONE] = list(alone)
    return result


def _shaped(options: dict[str, Any]) -> dict[str, Any]:
    """``level`` and ``alone`` present, empty groups left out (values are not checked here)."""
    options.setdefault(LEVEL, LEVEL_SIMPLE)
    options.setdefault(ALONE, [])
    for group in Group:
        value = options.get(group.value)
        if isinstance(value, Mapping) and not value:
            del options[group.value]
    return options


def _group_of(options: dict[str, Any], group: Group) -> dict[str, Any]:
    """The group's dict in ``options`` (a copy made by ``_copy``), created when missing or not a
    mapping."""
    value = options.get(group.value)
    if not isinstance(value, dict):
        value = {}
        options[group.value] = value
    return value


def _store(options: dict[str, Any], item: OptionField, value: object) -> None:
    """Store ``value`` (in the core's unit) unless it equals its default."""
    group = _group_of(options, item.group)
    if _same(item, value, _default_of(item)):
        group.pop(item.name, None)
    else:
        group[item.name] = value


def _answer_to_stored(item: OptionField, answer: object, degrees: Degrees = CELSIUS) -> object:
    """A form's answer in the core's unit; given as is when it is not a finite number (or not a
    bool for a flag), and always for an entity: the checks name it."""
    if item.flag or item.entity:
        return answer
    number = _finite(answer)
    return to_stored(item, number, degrees) if number is not None else answer


def _is_shown_value(
    options: Mapping[str, Any], item: OptionField, answer: object, degrees: Degrees
) -> bool:
    """Whether ``answer`` equals the value the form showed for ``item`` (the stored value, else
    the default, as shown): then nothing is stored, so a form saved unchanged moves no value."""
    current = _stored_of(options, item)
    if item.flag:
        return answer is current
    if item.entity:
        return answer == current
    number, stored = _finite(answer), _finite(current)
    if number is None or stored is None:
        return False
    return abs(number - to_shown(item, stored, degrees)) <= NO_DRIFT_TOLERANCE


def _apply_answer(
    options: dict[str, Any], item: OptionField, answer: object, degrees: Degrees
) -> None:
    """Apply one answer: left as stored when it is the value shown, else stored in the core's
    unit (dropped when it equals the default)."""
    if _is_shown_value(options, item, answer, degrees):
        return
    _store(options, item, _answer_to_stored(item, answer, degrees))


def _automatic_stop(start: float) -> float:
    """The power criterion's stop left empty."""
    return float(max(1.0, round(start * POWER_OFF_SHARE)))


def _lowest_power_start() -> float:
    """The smallest whole start (in watts) whose automatic stop fits under it."""
    start = 1.0
    limits = field_range(HouseParams, _POWER_ON)
    if limits is not None:
        start = float(math.ceil(limits[0]))
    while _automatic_stop(start) >= start and start < 1e9:
        start += 1.0
    return start


def apply_form(
    options: Mapping[str, Any],
    step: Step,
    answers: Mapping[str, Any],
    degrees: Degrees = CELSIUS,
) -> dict[str, Any]:
    """New options with ``step``'s answers applied (``options`` is not changed). A key absent from
    ``answers`` stays as stored, except the power pair: its start absent turns the criterion off,
    its stop absent is the start's ``POWER_OFF_SHARE``. The pump: absent as stored, None removed.
    An answer for a field the options' level does not show is ignored; an answer equal to the
    value shown keeps the stored one."""
    result = _copy(options)
    if step is Step.GENERAL:
        level = answers.get(LEVEL)
        if isinstance(level, str) and level in LEVELS:
            result[LEVEL] = str(level)
        if answers.get(RESTORE) is True:
            return restore_advanced(_shaped(result))
        return _shaped(result)
    shown = shown_fields(options, step)
    for item in shown:
        if item.key not in answers or (item.optional and not item.entity):
            continue  # absent: as stored; the power pair follows below
        _apply_answer(result, item, answers[item.key], degrees)
    if any(item.key == _POWER_ON for item in shown):
        on_item, off_item = _BY_KEY[_POWER_ON], _BY_KEY[_POWER_OFF]
        start, stop = answers.get(_POWER_ON), answers.get(_POWER_OFF)
        house = _group_of(result, Group.HOUSE)
        if start is None:
            house.pop(_POWER_ON, None)
            house.pop(_POWER_OFF, None)
        else:
            _apply_answer(result, on_item, start, degrees)
            if stop is not None:
                _apply_answer(result, off_item, stop, degrees)
            else:
                number = _finite(house.get(_POWER_ON))
                if number is not None:
                    _store(result, off_item, _automatic_stop(number))
                else:
                    house.pop(_POWER_OFF, None)
    return _shaped(result)


def _candidate(group: Group, values: Mapping[str, Any]) -> _Params:
    """The group's defaults with ``values`` (only names of the group's shown fields) in place."""
    return replace(defaults()[group], **values)


def _named(group: Group, candidate: _Params) -> list[str]:
    """The core's check of a group."""
    if group is Group.ZONE:
        return zone_errors(cast(ZoneParams, candidate))
    if group is Group.HEAT:
        return heat_errors(cast(HeatParams, candidate))
    return house_errors(cast(HouseParams, candidate))


def all_errors(options: Mapping[str, Any]) -> dict[str, str]:
    """Every shown field the checks name, by form key, with its error; nothing is dropped. Empty
    when the options may be saved."""
    found: dict[str, str] = {}
    for group in Group:
        raw = options.get(group.value, {})
        if not isinstance(raw, Mapping):
            for item in FIELDS:
                if item.group is group:
                    error = OptionError.WRONG_ENTITY if item.entity else OptionError.OUT_OF_RANGE
                    found[item.key] = error.value
            continue
        values = {
            name: value
            for name, value in raw.items()
            if isinstance(name, str) and (group, name) in _BY_NAME
        }
        candidate = _candidate(group, values)
        named = _named(group, candidate)
        if group is Group.HOUSE:
            start, stop = values.get(_POWER_ON), values.get(_POWER_OFF)
            if start is None and stop is not None:
                found[_POWER_OFF] = OptionError.POWER_OFF_WITHOUT_ON.value
                named = [name for name in named if name not in (_POWER_ON, _POWER_OFF)]
            elif start is not None and stop is None:
                found[_POWER_OFF] = OptionError.OUT_OF_RANGE.value
        for name in named:
            shown = _BY_NAME.get((group, name))
            if shown is None or shown.key in found:
                continue  # a name not shown (its default), or the power pair already judged
            found[shown.key] = _error_of(shown, getattr(candidate, name)).value
    return {item.key: found[item.key] for item in FIELDS if item.key in found}


def _error_of(item: OptionField, value: object) -> OptionError:
    """Why the check names a shown field, the first rule that holds."""
    if item.entity:
        return OptionError.WRONG_ENTITY
    if not _valid(item, value):
        return OptionError.OUT_OF_RANGE
    if (item.group, item.name) in _OFF_NAMES:
        return OptionError.NOT_BELOW_ON
    if (item.group, item.name) == (Group.ZONE, "wait_on_k"):
        return OptionError.WAIT_ABOVE_GRADE
    return OptionError.OUT_OF_RANGE


def _number_of(options: Mapping[str, Any], key: str) -> float | None:
    """The value of the numeric field ``key`` the options give (stored, else the default) when it
    is within its range; None otherwise."""
    item = _BY_KEY[key]
    value = _stored_of(options, item)
    return _finite(value) if _valid(item, value) else None


def _reached_blockers(options: Mapping[str, Any]) -> list[str]:
    """The form keys of the starts ``reached_k`` is not below, in ``_REACHED_STARTS`` order."""
    reached = _number_of(options, _REACHED)
    if reached is None:
        return []
    blockers = []
    for key in _REACHED_STARTS:
        start = _number_of(options, key)
        if start is not None and reached >= start:
            blockers.append(key)
    return blockers


def _on_step(options: Mapping[str, Any], step: Step, errors: Mapping[str, str]) -> dict[str, str]:
    """The errors a form of ``step`` shows, by form key, in the form's order: those of its shown
    fields. ``reached_k`` stands in "When to heat" at the advanced level only, so where it is not
    shown, the start that is shown (the cold zone's at the simple level, the slightly cold zone's on
    "Other reasons to heat") takes the error ``not_above_reached``: it is the field the user can
    change."""
    shown = shown_fields(options, step)
    keys = {item.key for item in shown}
    kept = {key: code for key, code in errors.items() if key in keys}
    if errors.get(_REACHED) == OptionError.NOT_BELOW_ON.value and _REACHED not in keys:
        for key in _reached_blockers(options):
            if key in keys:
                kept[key] = OptionError.NOT_ABOVE_REACHED.value
    return {item.key: kept[item.key] for item in shown if item.key in kept}


def _power_answer_errors(answers: Mapping[str, Any], degrees: Degrees) -> dict[str, str]:
    """The power pair's errors that only the answers show: a stop without a start, a start too low
    for an automatic stop to fit under it, a start out of range. Empty when none."""
    start, stop = answers.get(_POWER_ON), answers.get(_POWER_OFF)
    if start is None and stop is not None:
        return {_POWER_OFF: OptionError.POWER_OFF_WITHOUT_ON.value}
    if start is not None and stop is None:
        on_item = _BY_KEY[_POWER_ON]
        stored_start = _answer_to_stored(on_item, start, degrees)
        if not _valid(on_item, stored_start):
            return {_POWER_ON: OptionError.OUT_OF_RANGE.value}
        if _automatic_stop(cast(float, stored_start)) >= cast(float, stored_start):
            return {_POWER_ON: OptionError.POWER_ON_TOO_LOW.value}
    return {}


def form_errors(
    options: Mapping[str, Any],
    step: Step,
    answers: Mapping[str, Any],
    degrees: Degrees = CELSIUS,
    own_entities: Collection[str] = (),
) -> dict[str, str]:
    """The errors to show on ``step``'s form for ``answers``, by form key, only on the fields the
    form shows at the options' level; empty when the step may be confirmed. Every error of the
    form is collected, the power pair's among them. ``own_entities``: the plugin's own, none of
    which may be the pump."""
    if step is Step.GENERAL:
        # Only a restore can bring a conflict here: When to heat, which stays, may no longer fit
        # the advanced defaults. Without the box ticked nothing General changes can clash.
        restored = answers.get(RESTORE) is True
        if restored and all_errors(apply_form(options, step, answers, degrees)):
            return {RESTORE: OptionError.RESTORE_CONFLICT.value}
        return {}
    if step is Step.ZONES:
        return {}
    applied = apply_form(options, step, answers, degrees)
    errors = all_errors(applied)
    if any(item.key == _POWER_ON for item in shown_fields(options, step)):
        power = _power_answer_errors(answers, degrees)
        if power:
            pair = (_POWER_ON, _POWER_OFF)
            errors = {key: code for key, code in errors.items() if key not in pair}
            errors.update(power)
    for item in shown_fields(options, step):
        answer = answers.get(item.key) if item.entity else None
        if isinstance(answer, str) and answer in own_entities:
            errors.setdefault(item.key, OptionError.OWN_ENTITY.value)
    return _on_step(applied, step, errors)


def _start_of(item: OptionField, options: Mapping[str, Any]) -> str | None:
    """The form key of the "on" field an "off" field must stay below; for ``reached_k`` the start
    it is not below, the cold zone's first. None for a field that is no "off"."""
    if item.key == _REACHED:
        blockers = _reached_blockers(options)
        return blockers[0] if blockers else _REACHED_STARTS[0]
    for group, on, off in _PAIRS:
        if (group, off) == (item.group, item.name):
            start = _BY_NAME.get((group, on))
            return start.key if start is not None else None
    return None


def error_values(
    options: Mapping[str, Any],
    step: Step,
    key: str,
    code: str,
    degrees: Degrees = CELSIUS,
) -> dict[str, float | str]:
    """The numbers and the field an error's text names, no text: ``low`` and ``high`` (numbers, in
    the shown unit) and ``other`` (a form key), only those the error has. ``options`` are the ones
    the error was found in (the answers applied, as ``apply_form`` returns them); ``key`` the form
    key the error stands on. Unknown input gives nothing. Never raises."""
    del step  # no error's numbers depend on the form: kept so every caller passes where it is
    item = _BY_KEY.get(key)
    try:
        error = OptionError(code)
    except ValueError:
        return {}
    values: dict[str, float | str] = {}
    if error is OptionError.OUT_OF_RANGE and item is not None:
        limits = shown_range(item, degrees)
        if limits is not None:
            values["low"], values["high"] = limits
    elif error is OptionError.NOT_BELOW_ON and item is not None:
        other = _start_of(item, options)
        if other is not None:
            values["other"] = other
    elif error is OptionError.WAIT_ABOVE_GRADE:
        grade = cast(ZoneParams, defaults()[Group.ZONE]).level2_shortfall_k
        values["high"] = to_shown(_BY_KEY["wait_on_k"], grade, degrees)
    elif error is OptionError.NOT_ABOVE_REACHED:
        reached = _BY_KEY[_REACHED]
        number = _number_of(options, _REACHED)
        if number is None:
            number = _finite(_default_of(reached))
        if number is not None:
            values["low"] = to_shown(reached, number, degrees)
    elif error is OptionError.POWER_ON_TOO_LOW:
        values["low"] = _lowest_power_start()
    return values


def first_problem(options: Mapping[str, Any]) -> tuple[Step, dict[str, str]] | None:
    """Where "Create" or "Save and finish" sends the user, with the errors to show there; None when
    everything may be saved. Never a step the current menus do not offer."""
    errors = all_errors(options)
    if not errors:
        return None
    steps: tuple[Step, ...] = (Step.WHEN,)
    if _is_advanced(options):
        steps += ADVANCED_STEPS
    for step in steps:
        here = _on_step(options, step, errors)
        if here:
            return step, here
    return Step.GENERAL, {LEVEL: OptionError.HIDDEN_CONFLICT.value}


def clean_options(raw: object) -> tuple[dict[str, Any], tuple[str, ...]]:
    """The stored options made canonical, and what could not be used (back at its default), each
    once: ``"options"``, ``"level"``, ``"alone"``, a group's name or ``"<group>.<name>"``."""
    if not isinstance(raw, Mapping):
        return {LEVEL: LEVEL_SIMPLE, ALONE: []}, ("options",)
    problems: list[str] = []

    def note(problem: str) -> None:
        if problem not in problems:
            problems.append(problem)

    result: dict[str, Any] = {
        key: value for key, value in raw.items() if key not in E2_KEYS and key not in GONE_KEYS
    }
    level = raw.get(LEVEL, LEVEL_SIMPLE)
    if isinstance(level, str) and level in LEVELS:
        result[LEVEL] = str(level)
    else:
        result[LEVEL] = LEVEL_SIMPLE
        note(LEVEL)
    result[ALONE] = _clean_alone(raw, note)
    for group in Group:
        if group.value not in raw:
            continue
        values = _clean_group(group, raw[group.value], note)
        if values:
            result[group.value] = values
    return result, tuple(problems)


def _clean_alone(raw: Mapping[str, Any], note: Callable[[str], None]) -> list[str]:
    if ALONE not in raw:
        return []
    alone = raw[ALONE]
    if not isinstance(alone, list | tuple):
        note(ALONE)
        return []
    kept = [item for item in alone if isinstance(item, str) and item]
    if len(kept) != len(alone):
        note(ALONE)
    return sorted(set(kept))


def _culprits(
    group: Group, candidate: _Params, kept: Mapping[str, Any], named: list[str]
) -> list[str]:
    """The stored fields that make a default field wrong, each once: a stored "on" the named "off"
    field is not below (a pair's end may be shared, two starts and one end: only a start that
    really clashes is named), or the one stored value of a pair that needs both (the power pair,
    whose default is neither: the lone value is the one to put back)."""
    found: list[str] = []
    for pair_group, on, off in _PAIRS:
        if pair_group is not group or (on not in named and off not in named):
            continue
        start, end = getattr(candidate, on), getattr(candidate, off)
        if (start is None) != (end is None):
            lone = on if end is None else off
            if lone in kept and lone not in found:
                found.append(lone)
            continue
        low, high = _finite(start), _finite(end)
        if (
            off in named
            and on in kept
            and on not in found
            and low is not None
            and high is not None
            and high >= low
        ):
            found.append(on)
    return found


def _clean_group(group: Group, raw: object, note: Callable[[str], None]) -> dict[str, Any]:
    """The group's stored values the core accepts, the others dropped (each named)."""
    if not isinstance(raw, Mapping):
        note(group.value)
        return {}
    kept: dict[str, Any] = {}
    for name, value in raw.items():
        item = _BY_NAME.get((group, name)) if isinstance(name, str) else None
        if (group, name) in GONE:
            continue
        if item is None:
            note(f"{group.value}.{name}")
        elif not _same(item, value, _default_of(item)):
            kept[name] = value
    while kept:
        candidate = _candidate(group, kept)
        named = _named(group, candidate)
        if not named:
            break
        stored = [name for name in named if name in kept]
        if not stored:
            stored = _culprits(group, candidate, kept, named)
        if not stored:
            note(group.value)
            return {}
        for name in stored:
            if name in kept:
                del kept[name]
                note(f"{group.value}.{name}")
    return {
        name: value if _as_it_is(_BY_NAME[(group, name)]) else float(value)
        for name, value in kept.items()
    }


def _as_it_is(item: OptionField) -> bool:
    """Whether the field's value is no number: a flag or an entity."""
    return item.flag or item.entity


def settings_from_options(raw: object) -> tuple[Settings, tuple[str, ...]]:
    """What the runtime judges with, from the stored options, and what could not be used."""
    options, problems = clean_options(raw)
    zone = cast(ZoneParams, _candidate(Group.ZONE, options.get(Group.ZONE.value, {})))
    house = cast(HouseParams, _candidate(Group.HOUSE, options.get(Group.HOUSE.value, {})))
    heat = cast(HeatParams, _candidate(Group.HEAT, options.get(Group.HEAT.value, {})))
    settings = Settings(
        zone=zone,
        house=house,
        checks=CheckParams(),
        alone=frozenset(options[ALONE]),
        joining=joining_of(options),
        heat=heat,
    )
    return settings, problems


def form_values(
    options: Mapping[str, Any], step: Step, degrees: Degrees = CELSIUS
) -> dict[str, Any]:
    """The values a form shows: the stored one, else the default, as the form shows it (a
    temperature difference in ``degrees``); the power pair and the pump None when not stored. Every
    field of the step has a value: ``shown_fields`` says which the form draws."""
    if step is Step.GENERAL:
        level = options.get(LEVEL)
        return {LEVEL: level if isinstance(level, str) and level in LEVELS else LEVEL_SIMPLE}
    if step is Step.ZONES:
        alone = options.get(ALONE)
        return {ALONE: list(alone) if isinstance(alone, list | tuple) else []}
    values: dict[str, Any] = {}
    for item in _step_fields(step):
        group = options.get(item.group.value)
        stored = group.get(item.name) if isinstance(group, Mapping) else None
        if item.entity:
            values[item.key] = stored if isinstance(stored, str) else None
            continue
        if stored is None and not item.optional:
            stored = _default_of(item)
        number = _finite(stored)
        if item.flag or stored is None or number is None:
            values[item.key] = stored
        else:
            values[item.key] = to_shown(item, number, degrees)
    return values


def alone_from_answer(
    stored: object, offered: Collection[str], ticked: object, existing: Collection[str] | None
) -> list[str]:
    """The zones that may start the boiler alone after the zones form's answer, sorted and unique:
    the ticked ids that the shown form offered, plus the stored ids it did not offer that still
    exist (``existing`` None: unknown, so every one stays). An id the form never offered is not
    taken from the answer. Anything but a list or tuple of texts counts as nothing ticked (a
    non-text entry of a list is left out); a stored value that is no list keeps nothing. Never
    raises."""
    offered_ids = {item for item in offered if isinstance(item, str) and item}
    chosen: set[str] = set()
    if isinstance(ticked, list | tuple):
        chosen = {item for item in ticked if isinstance(item, str) and item in offered_ids}
    kept: set[str] = set()
    if isinstance(stored, list | tuple):
        kept = {
            item
            for item in stored
            if isinstance(item, str)
            and item
            and item not in offered_ids
            and (existing is None or item in existing)
        }
    return sorted(chosen | kept)


def merged(e2: Mapping[str, Any], current: Mapping[str, Any]) -> dict[str, Any]:
    """What "Save and finish" stores: E2's keys from the flow, every other key as it is stored now
    (a key E3 wrote while the flow was open is kept; a key of ``GONE_KEYS`` is not)."""
    result = {
        key: value for key, value in current.items() if key not in E2_KEYS and key not in GONE_KEYS
    }
    result.update({key: value for key, value in e2.items() if key in E2_KEYS})
    return result


def revision(options: object) -> str:
    """A digest of the settings the forms own (the keys of ``E2_KEYS``, cleaned as ``clean_options``
    makes them): the same for the same settings, another once one of them changes. Whoever edits
    keeps the revision it read; a save with an older one means the settings changed meanwhile.
    ``joining`` (the zones' switches) and every other key are outside it. Never raises."""
    cleaned, _problems = clean_options(options)
    owned = {key: cleaned[key] for key in sorted(E2_KEYS) if key in cleaned}
    text = json.dumps(owned, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def advanced_stored(options: Mapping[str, Any]) -> bool:
    """Whether any advanced setting is stored (differs from its default), the zones ticked in
    "Small zones" among them. A stored pump does not count: "Restore advanced settings" keeps it,
    so the menu would go on naming hidden settings that no restore removes."""
    alone = options.get(ALONE)
    if isinstance(alone, list | tuple) and alone:
        return True
    for item in FIELDS:
        if not item.advanced or item.entity:
            continue
        group = options.get(item.group.value)
        if isinstance(group, Mapping) and item.name in group:
            return True
    return False


def restore_advanced(options: Mapping[str, Any]) -> dict[str, Any]:
    """The options without any advanced setting (each back at its default), the zones ticked in
    "Small zones" and the end of the requests (``reached_k``) included; the settings the simple
    level shows stay, and so does the pump: a chosen device, not a tuned value."""
    result = _copy(options)
    for item in FIELDS:
        if item.advanced and not item.entity:
            group = result.get(item.group.value)
            if isinstance(group, dict):
                group.pop(item.name, None)
    result[ALONE] = []
    return _shaped(result)
