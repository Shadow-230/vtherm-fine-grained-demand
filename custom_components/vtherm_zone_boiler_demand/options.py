"""The plugin's settings: what the options store, what the forms show, and what they refuse.

The options store only what was shown and differs from the plugin's defaults, in the core's units,
so a value left alone follows the defaults when an update improves them. Every default and every
range is read at run time from ``core/params.py`` (``defaults()``, ``field_range``,
``OWN_RANGE``): a change there reaches the forms without a change here.

The layout::

    {"house": {...},        # limit_k, end_k, lasts_s, hysteresis_w
     "heat": {...},         # overrun_s, or pump_entity_id
     "held_off": {...},     # entity_id: what holds the heating off
     "zones": {"<VT entry id>": {"way": "temperature", "may_call", "own_k", "keep"}
                                | {"way": "percent", "start_by", "own_w", "keep"}, ...},
     <any other top-level key, kept as it was>}

A group is there only when non-empty. A zone's ``way`` is stored whenever it was chosen; a zone
without it has not been chosen for. ``own_k`` is its own limit by temperature. By power
(``"percent"``) ``start_by`` says when the zone starts the boiler, and ``own_w`` from how many
watts it does so alone, only with ``alone_from``. A record by power without ``start_by`` (an earlier
version) is read by its ``may_call``. A zone VT no longer counts keeps its record.

A stored name the plugin does not know is skipped without a word; a wrong value of a known name is
named and back at its default; a right value that nothing shows (what is written in for the other
way, the minutes beside a pump) goes without a word.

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
from typing import Any, Final

from .core.params import (
    OWN_RANGE,
    SUGGESTED_SHARE,
    CheckParams,
    HeatParams,
    HeldOffParams,
    HouseParams,
    Keep,
    Way,
    ZoneSettings,
    field_range,
    on_off_entity_ok,
    usable_power,
    usable_threshold,
)

OWNED_KEYS: Final = frozenset({"house", "heat", "held_off", "zones"})
"""The top-level keys the forms own; every other key is kept as it is stored."""
ZONES: Final = "zones"
NO_DRIFT_TOLERANCE: Final = 1e-9
"""An answer this close to the value the form showed is the same value: the stored one stays."""
_MET: Final = 1e-6
"""A limit is met from this far below it."""
_TENS: Final = 10.0
"""What the watts shown first are rounded to."""

HELD_OFF_ENTITY: Final = "held_off_entity"
"""The entity that is on while something else holds the heating off."""
OVERRUN_BY: Final = "overrun_by"
BY_MINUTES: Final = "minutes"
BY_ENTITY: Final = "entity"
WAY: Final = "way"
MAY_CALL: Final = "may_call"
LIMIT_BY: Final = "limit_by"
"""By temperature: where a zone's own limit comes from."""
LIMIT_AUTO: Final = "auto"
LIMIT_VALUE: Final = "value"
START_BY: Final = "start_by"
"""By power: when the zone starts the boiler."""
TOGETHER: Final = "together"
"""When the zones by power reach VT's power threshold, it alone too."""
ALONE_FROM: Final = "alone_from"
"""…and alone from the watts written in."""
HELPS: Final = "helps"
"""Never alone."""
KEEP: Final = "keep"
SET_TO: Final = "set_to"
"""On the page of many zones: how the ticked ones are to call, one choice for them all."""
OWN_KEYS: Final[Mapping[Way, str]] = {Way.TEMPERATURE: "own_k", Way.PERCENT: "own_w"}
"""The key of what is written in for a zone, on the form and in its record, by its way."""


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
    """A group of the options."""

    HOUSE = "house"
    HEAT = "heat"
    HELD_OFF = "held_off"
    ZONES = "zones"
    """One record per zone."""


class Step(StrEnum):
    """A part of the menus (a form)."""

    HOME = "home"
    ZONES = "zones"
    ZONE = "zone"
    MANY = "many"


class Section(StrEnum):
    """A section of a form (``step.<id>.sections.<section>`` in the translations)."""

    TEMPERATURE = "temperature"
    POWER = "power"
    HELD_OFF = "held_off"
    COMMON = "common"


class Unit(StrEnum):
    """The unit a field is shown in."""

    DEGREES = "degrees"
    """A temperature difference: the symbol is the ``Degrees`` value's."""
    WATTS = "W"
    """Whole watts."""
    MINUTES = "min"
    COUNT = ""


class OptionError(StrEnum):
    """An error a form shows on a field (``config.error.<code>`` in the translations)."""

    OUT_OF_RANGE = "out_of_range"
    NOT_CHOSEN = "not_chosen"
    """A choice that has to be made is not."""
    OWN_TOO_HIGH = "own_too_high"
    """The watts written in for a zone are over its power."""
    OWN_NEEDLESS = "own_needless"
    """…or not under VT's power threshold, which the zone reaches by itself."""
    OWN_NO_ROOM = "own_no_room"
    """No watts fit: VT's power threshold is not over the least that can be written in."""
    WRONG_ENTITY = "wrong_entity"
    """Not the id of an entity that is on or off."""
    OWN_ENTITY = "own_entity"
    """One of the plugin's own entities."""
    NOT_GIVEN = "not_given"
    """The watts for many zones are not written in."""
    OWN_NOT_ALL = "own_not_all"
    """The watts written in for many zones do not fit each of them."""
    NO_PERCENT = "no_percent"
    """Some of many zones do not say how much they ask for: they cannot call by power."""


@dataclass(frozen=True, slots=True)
class OptionField:
    """One setting a form shows."""

    key: str
    """The form's key, unique."""
    group: Group
    name: str
    """The stored name: a core dataclass field, or a name of a zone's record; empty for a choice
    that only says which field stands below it."""
    step: Step
    unit: Unit
    step_size: float
    """The selector's step (display only; Home Assistant does not round). A temperature
    difference takes ``shown_step`` instead, which follows the unit."""
    flag: bool = False
    section: Section | None = None
    """The section of the form the field stands in; None: the form has none."""
    entity: bool = False
    """The value is an entity id, not a number: it has no range, no step and no unit."""
    choices: tuple[str, ...] = ()
    """The values of a choice; empty for any other field."""
    when: tuple[tuple[str, object], ...] = ()
    """The field is shown only when each of these fields of the same page has this value…"""
    or_when: tuple[tuple[str, object], ...] = ()
    """…or when each of these has; empty: there is no other case."""


_H, _HEAT, _ZS = Group.HOUSE, Group.HEAT, Group.ZONES
_HOME, _ZONE = Step.HOME, Step.ZONE
_S = Section
_D = Unit.DEGREES
_BY_TEMPERATURE: Final = (WAY, Way.TEMPERATURE.value)
_BY_POWER: Final = (WAY, Way.PERCENT.value)

FIELDS: Final[tuple[OptionField, ...]] = (
    OptionField("limit_k", _H, "limit_k", _HOME, _D, 0.05, section=_S.TEMPERATURE),
    OptionField("end_k", _H, "end_k", _HOME, _D, 0.05, section=_S.TEMPERATURE),
    OptionField("lasts_min", _H, "lasts_s", _HOME, Unit.MINUTES, 1, section=_S.TEMPERATURE),
    OptionField("hysteresis_w", _H, "hysteresis_w", _HOME, Unit.WATTS, 10, section=_S.POWER),
    OptionField(
        HELD_OFF_ENTITY,
        Group.HELD_OFF,
        "entity_id",
        _HOME,
        Unit.COUNT,
        1,
        section=_S.HELD_OFF,
        entity=True,
    ),
    OptionField(
        OVERRUN_BY,
        _HEAT,
        "",
        _HOME,
        Unit.COUNT,
        1,
        section=_S.COMMON,
        choices=(BY_MINUTES, BY_ENTITY),
    ),
    OptionField(
        "overrun_min",
        _HEAT,
        "overrun_s",
        _HOME,
        Unit.MINUTES,
        1,
        section=_S.COMMON,
        when=((OVERRUN_BY, BY_MINUTES),),
    ),
    OptionField(
        "pump_entity",
        _HEAT,
        "pump_entity_id",
        _HOME,
        Unit.COUNT,
        1,
        section=_S.COMMON,
        entity=True,
        when=((OVERRUN_BY, BY_ENTITY),),
    ),
)
"""Every setting of the page "Home", in the form's order (a page's sections follow each other)."""

ZONE_FIELDS: Final[tuple[OptionField, ...]] = (
    OptionField(WAY, _ZS, WAY, _ZONE, Unit.COUNT, 1, choices=tuple(way.value for way in Way)),
    OptionField(MAY_CALL, _ZS, MAY_CALL, _ZONE, Unit.COUNT, 1, flag=True, when=(_BY_TEMPERATURE,)),
    OptionField(
        LIMIT_BY,
        _ZS,
        "",
        _ZONE,
        Unit.COUNT,
        1,
        choices=(LIMIT_AUTO, LIMIT_VALUE),
        when=(_BY_TEMPERATURE,),
    ),
    OptionField(
        OWN_KEYS[Way.TEMPERATURE],
        _ZS,
        OWN_KEYS[Way.TEMPERATURE],
        _ZONE,
        _D,
        0.05,
        when=(_BY_TEMPERATURE, (LIMIT_BY, LIMIT_VALUE)),
    ),
    OptionField(
        START_BY,
        _ZS,
        START_BY,
        _ZONE,
        Unit.COUNT,
        1,
        choices=(TOGETHER, ALONE_FROM, HELPS),
        when=(_BY_POWER,),
    ),
    OptionField(
        OWN_KEYS[Way.PERCENT],
        _ZS,
        OWN_KEYS[Way.PERCENT],
        _ZONE,
        Unit.WATTS,
        1,
        when=(_BY_POWER, (START_BY, ALONE_FROM)),
    ),
    OptionField(
        KEEP,
        _ZS,
        KEEP,
        _ZONE,
        Unit.COUNT,
        1,
        choices=tuple(keep.value for keep in Keep),
        when=(_BY_TEMPERATURE, (MAY_CALL, False)),
        or_when=(_BY_POWER, (START_BY, HELPS)),
    ),
)
"""Every setting of one zone, in the form's order."""

MANY_FIELDS: Final[tuple[OptionField, ...]] = (
    OptionField(
        SET_TO,
        _ZS,
        "",
        Step.MANY,
        Unit.COUNT,
        1,
        choices=(TOGETHER, ALONE_FROM, Way.TEMPERATURE.value),
    ),
    OptionField(
        OWN_KEYS[Way.PERCENT],
        _ZS,
        OWN_KEYS[Way.PERCENT],
        Step.MANY,
        Unit.WATTS,
        1,
        when=((SET_TO, ALONE_FROM),),
    ),
)
"""What is set for many zones at once, beside the zones to tick. The rest of a zone's settings
stand on its own page alone."""

_BY_KEY: Final = {item.key: item for item in (*FIELDS, *ZONE_FIELDS)}
_BY_NAME: Final = {(item.group, item.name): item for item in FIELDS if item.name}
_OWN_WAYS: Final = {key: way for way, key in OWN_KEYS.items()}
type _Params = HouseParams | HeatParams | HeldOffParams

_OWNERS: Final[dict[Group, type[HouseParams] | type[HeatParams] | type[HeldOffParams]]] = {
    Group.HOUSE: HouseParams,
    Group.HEAT: HeatParams,
    Group.HELD_OFF: HeldOffParams,
}


@dataclass(frozen=True, slots=True)
class Settings:
    """What the runtime judges with, from the options."""

    house: HouseParams = field(default_factory=HouseParams)
    checks: CheckParams = field(default_factory=CheckParams)
    zones: Mapping[str, ZoneSettings] = field(default_factory=dict)
    """What is set for each zone that has a record."""
    heat: HeatParams = field(default_factory=HeatParams)
    """The sensor "Heat unavailable"; nothing of the decision."""
    held_off: HeldOffParams = field(default_factory=HeldOffParams)
    """What else may hold the heating off."""

    def zone_of(self, unique_id: str) -> ZoneSettings:
        """What is set for the zone; the defaults, no way chosen, for one without a record."""
        return self.zones.get(unique_id, ZoneSettings())


def defaults() -> dict[Group, _Params]:
    """The home's defaults, fresh instances at each call."""
    return {
        Group.HOUSE: HouseParams(),
        Group.HEAT: HeatParams(),
        Group.HELD_OFF: HeldOffParams(),
    }


def field_of(key: str) -> OptionField | None:
    """The field shown under the form key ``key``; None for any other key."""
    return _BY_KEY.get(key)


def shown_fields(
    fields: tuple[OptionField, ...], chosen: Mapping[str, Any]
) -> tuple[OptionField, ...]:
    """The fields of a page that stand on it, given the page's values, its choices as just
    answered."""

    def held(pairs: tuple[tuple[str, object], ...]) -> bool:
        return all(chosen.get(key) == value for key, value in pairs)

    return tuple(f for f in fields if held(f.when) or (f.or_when and held(f.or_when)))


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


def _limits(item: OptionField) -> tuple[float, float] | None:
    """The field's range in the core's unit; None for a field that is no number."""
    if item.group is Group.ZONES:
        way = _OWN_WAYS.get(item.key)
        return None if way is None else OWN_RANGE[way]
    return field_range(_OWNERS[item.group], item.name)


def _valid(item: OptionField, value: object) -> bool:
    """Whether ``value`` (in the core's unit) is one of the field's choices, a bool for a flag,
    nothing or an entity that is on or off for an entity, or a finite number in the field's
    range."""
    if item.choices:
        return isinstance(value, str) and value in item.choices
    if item.flag:
        return value is True or value is False
    if item.entity:
        return value is None or on_off_entity_ok(value)
    number = _finite(value)
    limits = _limits(item)
    return number is not None and limits is not None and limits[0] <= number <= limits[1]


def _same(item: OptionField, value: object, default: object) -> bool:
    """Whether a stored value equals its default (a flag only by identity: 1 is not True; a number
    never equals a bool)."""
    if item.flag:
        return value is default
    if item.entity or item.choices:
        return value == default
    if value is None or default is None:
        return value is None and default is None
    number, expected = _finite(value), _finite(default)
    return number is not None and expected is not None and number == expected


def _default_of(item: OptionField) -> object:
    if item.group is Group.ZONES:
        return getattr(ZoneSettings(), item.name, None)
    return getattr(defaults()[item.group], item.name)


def _group(options: object, group: Group) -> Mapping[str, Any]:
    """The stored group; empty when missing or not a mapping."""
    value = options.get(group.value) if isinstance(options, Mapping) else None
    return value if isinstance(value, Mapping) else {}


def _record(options: object, unique_id: str) -> Mapping[str, Any]:
    """The stored record of a zone, ``start_by`` always there by power (``_start_by``); empty when
    missing or not a mapping."""
    value = _group(options, Group.ZONES).get(unique_id)
    if not isinstance(value, Mapping):
        return {}
    return {**value, START_BY: _start_by(value)} if value.get(WAY) == Way.PERCENT else value


def _start_by(record: Mapping[str, Any]) -> str:
    """When a zone by power starts the boiler: what is stored, or of a record of an earlier version
    what its ``may_call`` says."""
    stored = record.get(START_BY)
    if _valid(_BY_KEY[START_BY], stored):
        return str(stored)
    return HELPS if record.get(MAY_CALL) is False else TOGETHER


def _stored_of(options: Mapping[str, Any], item: OptionField) -> object:
    """The value stored for a setting of the home, else its default (the value the plugin works
    with)."""
    group = _group(options, item.group)
    return group[item.name] if item.name in group else _default_of(item)


def _decimals(degrees: Degrees) -> int:
    """Decimals of a temperature difference shown in ``degrees``: none are rounded in kelvin and
    °C; two in °F, which show every limit and default exactly."""
    return 6 if degrees.per_k == 1.0 else 2


def to_stored(field: OptionField, shown: float, degrees: Degrees = CELSIUS) -> float:
    """A value as the form shows it, in the core's unit (kelvin for a temperature difference)."""
    if field.unit is Unit.WATTS:
        return float(round(shown))
    if field.unit is Unit.MINUTES:
        return float(shown) * 60.0
    if field.unit is Unit.DEGREES and degrees.per_k != 1.0:
        return round(float(shown) / degrees.per_k, 6)
    return float(shown)


def to_shown(field: OptionField, stored: float, degrees: Degrees = CELSIUS) -> float:
    """A value in the core's unit, as the form shows it."""
    if field.unit is Unit.MINUTES:
        return round(float(stored) / 60.0, 6)
    if field.unit is Unit.DEGREES and degrees.per_k != 1.0:
        return round(float(stored) * degrees.per_k, _decimals(degrees))
    return float(stored)


def shown_range(field: OptionField, degrees: Degrees = CELSIUS) -> tuple[float, float] | None:
    """The field's range as the form shows it; None for a field that is no number."""
    if field.flag or field.entity or field.choices:
        return None
    limits = _limits(field)
    if limits is None:
        return None
    return to_shown(field, limits[0], degrees), to_shown(field, limits[1], degrees)


def shown_step(field: OptionField, degrees: Degrees = CELSIUS) -> float:
    """The selector's step: the unit's for a temperature difference, else the field's own."""
    return degrees.step if field.unit is Unit.DEGREES else field.step_size


def _copy(options: Mapping[str, Any]) -> dict[str, Any]:
    """A copy whose groups can be changed without touching ``options``; a zone's record is not
    copied: it is only ever replaced."""
    result = dict(options)
    for group in Group:
        value = result.get(group.value)
        if isinstance(value, Mapping):
            result[group.value] = dict(value)
    return result


def _shaped(options: dict[str, Any]) -> dict[str, Any]:
    """Empty groups left out (values are not checked here)."""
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
    """Store a setting of the home (in the core's unit) unless it equals its default."""
    group = _group_of(options, item.group)
    if _same(item, value, _default_of(item)):
        group.pop(item.name, None)
    else:
        group[item.name] = value


def _answer_to_stored(item: OptionField, answer: object, degrees: Degrees = CELSIUS) -> object:
    """A form's answer in the core's unit; given as is when it is no number (a flag, a choice, an
    entity) or not a finite one: the checks name it."""
    if item.flag or item.entity or item.choices:
        return answer
    number = _finite(answer)
    return to_stored(item, number, degrees) if number is not None else answer


def _is_shown_value(current: object, item: OptionField, answer: object, degrees: Degrees) -> bool:
    """Whether ``answer`` equals the value the form showed for the stored (else default) value
    ``current``: then nothing changes, so a form saved unchanged moves no value."""
    if item.flag:
        return answer is current
    if item.entity or item.choices:
        return answer == current
    number, stored = _finite(answer), _finite(current)
    if number is None or stored is None:
        return False
    return abs(number - to_shown(item, stored, degrees)) <= NO_DRIFT_TOLERANCE


def _chosen(
    fields: tuple[OptionField, ...], values: Mapping[str, Any], answers: Mapping[str, Any]
) -> dict[str, Any]:
    """The page's values with the answers on top; an answer that is no value of its choice or flag
    changes nothing."""
    chosen = dict(values)
    for item in fields:
        if item.key in answers and (
            not (item.choices or item.flag) or _valid(item, answers[item.key])
        ):
            chosen[item.key] = answers[item.key]
    return chosen


def apply_form(
    options: Mapping[str, Any],
    step: Step,
    answers: Mapping[str, Any],
    degrees: Degrees = CELSIUS,
) -> dict[str, Any]:
    """New options with the answers of the page "Home" applied (``options`` is not changed). A key
    absent from ``answers`` stays as stored; only the fields that stand on the page for the
    choices just made are stored; an answer equal to the value shown keeps the stored one. The
    way the overrun is told removes what belongs to the other."""
    result = _copy(options)
    if step is not Step.HOME:
        return _shaped(result)
    chosen = _chosen(FIELDS, form_values(options, step, degrees), answers)
    for item in shown_fields(FIELDS, chosen):
        if not item.name or item.key not in answers:
            continue
        answer = answers[item.key]
        if not _is_shown_value(_stored_of(options, item), item, answer, degrees):
            _store(result, item, _answer_to_stored(item, answer, degrees))
    other = "overrun_s" if chosen[OVERRUN_BY] == BY_ENTITY else "pump_entity_id"
    _group_of(result, Group.HEAT).pop(other, None)
    return _shaped(result)


def _suggested_w(power_w: object, threshold_w: object) -> float | None:
    """The watts shown first for a zone that is to call alone from some: a share of its power in
    whole tens, under VT's power threshold, never under the least that can be written in; None
    without its power, and where no watts fit."""
    power, threshold = usable_power(power_w), usable_threshold(threshold_w)
    if power is None or _no_room(threshold):
        return None
    watts = math.floor(SUGGESTED_SHARE * power / _TENS + 0.5) * _TENS
    if threshold is not None:
        watts = min(watts, (math.ceil(threshold / _TENS - _MET) - 1) * _TENS)
    low, high = OWN_RANGE[Way.PERCENT]
    return max(min(watts, high), low)


def _no_room(threshold: float | None) -> bool:
    """Whether no watts that can be written in are under VT's power threshold, so that a zone's own
    would change nothing."""
    return threshold is not None and OWN_RANGE[Way.PERCENT][0] >= threshold - _MET


def zone_values(
    options: Mapping[str, Any],
    unique_id: str,
    own_limits: Mapping[Way, float | None],
    degrees: Degrees = CELSIUS,
    *,
    power_w: object = None,
    threshold_w: object = None,
) -> dict[str, Any]:
    """The values of one zone's form, the hidden fields' too. ``way`` None: nobody has chosen, and
    so ``start_by``. An own limit by temperature that is not stored is the automatic one
    (``own_limits``, in kelvin), up to the next step, inside the field's range: never below the
    figure in force. Watts that are not stored are an example from the zone's power and VT's power
    threshold as VT gives them now (``power_w``, ``threshold_w``); None without that power."""
    record = _record(options, unique_id)
    way = record.get(WAY)
    way = way if _valid(_BY_KEY[WAY], way) else None
    keep = record.get(KEEP)
    own_k, own_w = OWN_KEYS[Way.TEMPERATURE], OWN_KEYS[Way.PERCENT]
    by_value = way == Way.TEMPERATURE and own_k in record
    values: dict[str, Any] = {
        WAY: way,
        MAY_CALL: record.get(MAY_CALL) is not False,
        LIMIT_BY: LIMIT_VALUE if by_value else LIMIT_AUTO,
        START_BY: record.get(START_BY) if way == Way.PERCENT else None,
        KEEP: keep if _valid(_BY_KEY[KEEP], keep) else Keep.WHILE_COLD.value,
    }
    item = _BY_KEY[own_k]
    stored = _finite(record.get(own_k))
    automatic = _finite(own_limits.get(Way.TEMPERATURE))
    limits = shown_range(item, degrees)
    if stored is not None:
        values[own_k] = to_shown(item, stored, degrees)
    elif automatic is not None and limits is not None:
        size = shown_step(item, degrees)
        up = math.ceil((automatic * degrees.per_k - _MET) / size) * size
        values[own_k] = round(min(max(up, limits[0]), limits[1]), 6)
    else:
        values[own_k] = None
    stored = _finite(record.get(own_w))
    values[own_w] = stored if stored is not None else _suggested_w(power_w, threshold_w)
    return values


def apply_zone(
    options: Mapping[str, Any],
    unique_id: str,
    answers: Mapping[str, Any],
    degrees: Degrees = CELSIUS,
) -> dict[str, Any]:
    """New options with one zone's answers applied (``options`` is not changed, nor is any other
    zone's record). The record is made anew from the fields that stand on the page for the
    choices just made and differ from their defaults; the way, when a zone by power starts the
    boiler and what is written in are always kept. A key absent from ``answers`` stays as stored.
    No record left empty."""
    record = _record(options, unique_id)
    chosen = _chosen(ZONE_FIELDS, zone_values(options, unique_id, {}, degrees), answers)
    new: dict[str, Any] = {}
    for item in shown_fields(ZONE_FIELDS, chosen):
        if not item.name:
            continue
        value = record.get(item.name)
        if item.key in answers and (
            not (item.choices or item.flag) or _valid(item, answers[item.key])
        ):
            answer = answers[item.key]
            if not _is_shown_value(value, item, answer, degrees):
                value = _answer_to_stored(item, answer, degrees)
        if value is None:
            continue
        if item.name == WAY or item.name in _OWN_WAYS or not _same(item, value, _default_of(item)):
            new[item.name] = value
    result = _copy(options)
    zones = _group_of(result, Group.ZONES)
    if new:
        zones[unique_id] = new
    else:
        zones.pop(unique_id, None)
    return _shaped(result)


def all_errors(options: Mapping[str, Any]) -> dict[str, str]:
    """Every setting of the home that is wrong, by form key, in the form's order; empty when the
    options may be saved."""
    found: dict[str, str] = {}
    for item in FIELDS:
        if not item.name:
            continue
        raw = options.get(item.group.value, {})
        if not isinstance(raw, Mapping) or (item.name in raw and not _valid(item, raw[item.name])):
            error = OptionError.WRONG_ENTITY if item.entity else OptionError.OUT_OF_RANGE
            found[item.key] = error.value
    return found


def _house(options: Mapping[str, Any]) -> HouseParams:
    """The home's parameters as the options give them; a wrong value is left at its default."""
    values = {
        name: float(value)
        for name, value in _group(options, Group.HOUSE).items()
        if (item := _BY_NAME.get((Group.HOUSE, name))) is not None and _valid(item, value)
    }
    return replace(HouseParams(), **values)


def own_problem(
    options: Mapping[str, Any], unique_id: str, power_w: object, threshold_w: object
) -> tuple[OptionError, dict[str, float]] | None:
    """Whether the watts written in for a zone fit its power and VT's power threshold as VT gives
    them now: the error and its numbers in whole watts; None when they do, when no number is
    written in (unless none fits), or without the zone's power."""
    record = _record(options, unique_id)
    own, power = _finite(record.get(OWN_KEYS[Way.PERCENT])), usable_power(power_w)
    if record.get(START_BY) != ALONE_FROM or power is None:
        return None
    threshold = usable_threshold(threshold_w)
    if threshold is not None and _no_room(threshold):
        return OptionError.OWN_NO_ROOM, {"threshold": float(math.ceil(threshold - _MET))}
    if own is None:
        return None
    if own > power + _MET:
        return OptionError.OWN_TOO_HIGH, {"high": float(math.floor(power + _MET))}
    if threshold is not None and own >= threshold - _MET:
        return OptionError.OWN_NEEDLESS, {"threshold": float(math.ceil(threshold - _MET))}
    return None


@dataclass(frozen=True, slots=True)
class ManyZone:
    """One of the zones ticked, as VT gives it now."""

    unique_id: str
    power_w: object = None
    has_percent: bool | None = None
    """Whether VT says how much it asks for; None when its kind is not known."""


@dataclass(frozen=True, slots=True)
class ManyProblem:
    """Why the zones ticked cannot all be set as asked."""

    key: str
    """The form key the error stands on."""
    code: OptionError
    values: Mapping[str, float] = field(default_factory=dict)
    """The numbers the error's text names."""
    zones: tuple[tuple[str, OptionError, Mapping[str, float]], ...] = ()
    """Each zone that does not fit: its id, why, and the numbers of that."""


def many_answers(answers: Mapping[str, Any]) -> dict[str, Any]:
    """What the page of many zones says, as the answers of a zone's own page; empty while nothing
    is chosen."""
    choice = answers.get(SET_TO)
    if choice == Way.TEMPERATURE.value:
        return {WAY: Way.TEMPERATURE.value}
    if choice not in (TOGETHER, ALONE_FROM):
        return {}
    found: dict[str, Any] = {WAY: Way.PERCENT.value, START_BY: choice}
    if choice == ALONE_FROM:
        own = OWN_KEYS[Way.PERCENT]
        found[own] = answers.get(own)
    return found


def many_problem(
    options: Mapping[str, Any],
    zones: Collection[ManyZone],
    answers: Mapping[str, Any],
    threshold_w: object = None,
) -> ManyProblem | None:
    """Why ``answers`` of the page of many zones cannot be applied to every one of ``zones``; None
    when they can. The watts have to be under VT's threshold, and are judged for each zone by the
    rule of its own page (``own_problem``): one with less power refuses them for all."""
    given = many_answers(answers)
    if not given:
        return ManyProblem(SET_TO, OptionError.NOT_CHOSEN)
    if given[WAY] != Way.PERCENT.value:
        return None
    misfits: list[tuple[str, OptionError, Mapping[str, float]]] = [
        (zone.unique_id, OptionError.NO_PERCENT, {}) for zone in zones if zone.has_percent is False
    ]
    if misfits:
        return ManyProblem(SET_TO, OptionError.NO_PERCENT, zones=tuple(misfits))
    if given[START_BY] != ALONE_FROM:
        return None
    key = OWN_KEYS[Way.PERCENT]
    if given[key] is None:
        return ManyProblem(key, OptionError.NOT_GIVEN)
    item = _BY_KEY[key]
    own = _finite(_answer_to_stored(item, given[key]))
    low, high = OWN_RANGE[Way.PERCENT]
    if own is None or not low <= own <= high:
        return ManyProblem(key, OptionError.OUT_OF_RANGE, {"low": low, "high": high})
    threshold = usable_threshold(threshold_w)
    if threshold is not None and own >= threshold - _MET:
        needless = {"threshold": float(math.ceil(threshold - _MET))}
        return ManyProblem(key, OptionError.OWN_NEEDLESS, needless)
    applied = apply_many(options, [zone.unique_id for zone in zones], answers)
    for zone in zones:
        problem = own_problem(applied, zone.unique_id, zone.power_w, threshold_w)
        if problem is not None:
            misfits.append((zone.unique_id, *problem))
    return ManyProblem(key, OptionError.OWN_NOT_ALL, zones=tuple(misfits)) if misfits else None


def apply_many(
    options: Mapping[str, Any], unique_ids: Collection[str], answers: Mapping[str, Any]
) -> dict[str, Any]:
    """New options with the page of many zones applied to each of ``unique_ids``, as if the same
    had been answered on its own page (``apply_zone``): what the page of many does not show stays
    as stored where it still belongs. Nothing chosen changes nothing."""
    result = dict(options)
    given = many_answers(answers)
    if given:
        for unique_id in unique_ids:
            result = apply_zone(result, unique_id, given)
    return result


def form_errors(
    options: Mapping[str, Any],
    step: Step,
    answers: Mapping[str, Any],
    degrees: Degrees = CELSIUS,
    own_entities: Collection[str] = (),
    unique_id: str = "",
    *,
    power_w: object = None,
    threshold_w: object = None,
) -> dict[str, str]:
    """The errors to show on the page "Home" or on the page of the zone ``unique_id`` for
    ``answers``, by form key, only on fields that stand on the page; empty when the step may be
    confirmed. ``own_entities``: the plugin's own, none of which may be chosen. ``power_w`` and
    ``threshold_w``: that zone's power and VT's power threshold in watts, as VT gives them now;
    what is not known judges nothing."""
    if step is Step.HOME:
        fields = FIELDS
        values = form_values(options, step, degrees)
        applied = apply_form(options, step, answers, degrees)
    elif step is Step.ZONE:
        fields = ZONE_FIELDS
        values = zone_values(options, unique_id, {}, degrees)
        applied = apply_zone(options, unique_id, answers, degrees)
    else:
        return {}
    chosen = _chosen(fields, values, answers)
    shown = shown_fields(fields, chosen)
    errors: dict[str, str] = {}
    for item in shown:
        answer = answers.get(item.key)
        if item.key == START_BY and answer is None and chosen.get(START_BY) is None:
            errors[item.key] = OptionError.NOT_CHOSEN.value
        elif item.key in answers and (item.choices or item.flag) and not _valid(item, answer):
            errors[item.key] = OptionError.OUT_OF_RANGE.value
        elif item.entity and isinstance(answer, str) and answer in own_entities:
            errors[item.key] = OptionError.OWN_ENTITY.value
        elif (  # only the pump is needed once it stands on the page
            item.entity
            and item.group is Group.HEAT
            and chosen.get(OVERRUN_BY) == BY_ENTITY
            and not on_off_entity_ok(_group(applied, Group.HEAT).get(item.name))
        ):
            errors[item.key] = OptionError.WRONG_ENTITY.value
    if step is Step.HOME:
        for key, code in all_errors(applied).items():
            errors.setdefault(key, code)
    else:
        record = _record(applied, unique_id)
        for item in shown:
            if item.key in _OWN_WAYS and not _valid(item, record.get(item.name)):
                errors[item.key] = OptionError.OUT_OF_RANGE.value
        problem = own_problem(applied, unique_id, power_w, threshold_w)
        if problem is not None:
            errors[OWN_KEYS[Way.PERCENT]] = problem[0].value
    keys = [item.key for item in shown]
    return {key: errors[key] for key in keys if key in errors}


def error_values(
    options: Mapping[str, Any],
    step: Step,
    key: str,
    code: str,
    degrees: Degrees = CELSIUS,
    unique_id: str = "",
    *,
    power_w: object = None,
    threshold_w: object = None,
) -> dict[str, float]:
    """The numbers an error's text names, no text, in the shown unit: ``low``, ``high`` or
    ``threshold``; only those the error has. ``options`` are the ones the error was found in (the
    answers applied); ``key`` the form key the error stands on; ``power_w`` and ``threshold_w`` as
    ``form_errors`` had them. Unknown input gives nothing. Never raises."""
    item = _BY_KEY.get(key)
    if item is None:
        return {}
    if code == OptionError.OUT_OF_RANGE.value:
        limits = shown_range(item, degrees)
        return {} if limits is None else {"low": limits[0], "high": limits[1]}
    if step is Step.ZONE and key == OWN_KEYS[Way.PERCENT]:
        problem = own_problem(options, unique_id, power_w, threshold_w)
        if problem is not None and problem[0].value == code:
            return problem[1]
    return {}


def first_problem(options: Mapping[str, Any]) -> tuple[Step, dict[str, str]] | None:
    """Where "Create" or "Save and finish" sends the user, with the errors to show there; None when
    everything may be saved."""
    errors = all_errors(options)
    return (Step.HOME, errors) if errors else None


def clean_options(raw: object) -> tuple[dict[str, Any], tuple[str, ...]]:
    """The stored options made canonical, and what could not be used (back at its default), each
    once: ``"options"``, a group's name, ``"<group>.<name>"``, ``"zones.<id>"`` or
    ``"zones.<id>.<name>"``."""
    if not isinstance(raw, Mapping):
        return {}, ("options",)
    problems: list[str] = []

    def note(problem: str) -> None:
        if problem not in problems:
            problems.append(problem)

    result: dict[str, Any] = {key: value for key, value in raw.items() if key not in OWNED_KEYS}
    for group in (Group.HOUSE, Group.HEAT, Group.HELD_OFF):
        if group.value in raw:
            values = _clean_group(group, raw[group.value], note)
            if values:
                result[group.value] = values
    if ZONES in raw:
        zones = _clean_zones(raw[ZONES], note)
        if zones:
            result[ZONES] = zones
    return result, tuple(problems)


def _clean_group(group: Group, raw: object, note: Callable[[str], None]) -> dict[str, Any]:
    """The home's stored values the plugin can use, the others dropped."""
    if not isinstance(raw, Mapping):
        note(group.value)
        return {}
    kept: dict[str, Any] = {}
    for name, value in raw.items():
        item = _BY_NAME.get((group, name)) if isinstance(name, str) else None
        if item is None:
            continue
        if not _valid(item, value):
            note(f"{group.value}.{name}")
        elif not _same(item, value, _default_of(item)):
            kept[item.name] = value if item.entity else float(value)
    if "pump_entity_id" in kept:
        kept.pop("overrun_s", None)
    return kept


def _clean_zones(raw: object, note: Callable[[str], None]) -> dict[str, dict[str, Any]]:
    if not isinstance(raw, Mapping):
        note(ZONES)
        return {}
    kept: dict[str, dict[str, Any]] = {}
    for unique_id, record in raw.items():
        if not isinstance(unique_id, str) or not unique_id:
            note(ZONES)
        elif not isinstance(record, Mapping):
            note(f"{ZONES}.{unique_id}")
        elif values := _clean_record(record, f"{ZONES}.{unique_id}", note):
            kept[unique_id] = values
    return kept


def _clean_record(
    raw: Mapping[str, Any], where: str, note: Callable[[str], None]
) -> dict[str, Any]:
    """A zone's stored record made canonical: the values the plugin can use and would show."""
    right: dict[str, Any] = {}
    for item in ZONE_FIELDS:
        if not item.name or item.name not in raw:
            continue
        value = raw[item.name]
        if not _valid(item, value):
            note(f"{where}.{item.name}")
        elif item.choices:
            right[item.name] = str(value)
        elif item.flag:
            right[item.name] = value
        else:
            right[item.name] = float(value)
    way = right.get(WAY)
    for of_way, key in OWN_KEYS.items():
        if of_way.value != way:
            right.pop(key, None)
    if way == Way.PERCENT:
        start_by = _start_by(right)
        if start_by != ALONE_FROM:
            right.pop(OWN_KEYS[Way.PERCENT], None)
        elif OWN_KEYS[Way.PERCENT] not in right:  # from no watts it does not call alone
            note(f"{where}.{OWN_KEYS[Way.PERCENT]}")
            start_by = TOGETHER
        right[START_BY] = start_by
        right.pop(MAY_CALL, None)
        alone = start_by != HELPS
    else:
        right.pop(START_BY, None)
        alone = right.get(MAY_CALL) is not False
        if alone:
            right.pop(MAY_CALL, None)
    if alone or right.get(KEEP) == Keep.WHILE_COLD.value:
        right.pop(KEEP, None)
    return right


def zone_settings(options: object, unique_id: str) -> ZoneSettings:
    """What is set for a zone: the only reader of a record. A wrong value is left at its default,
    a wrong or missing way is none."""
    record = _clean_record(_record(options, unique_id), "", lambda _problem: None)
    way = Way(record[WAY]) if WAY in record else None
    return ZoneSettings(
        way=way,
        may_call=record.get(START_BY) != HELPS and record.get(MAY_CALL) is not False,
        own=None if way is None else record.get(OWN_KEYS[way]),
        keep=Keep(record.get(KEEP, Keep.WHILE_COLD)),
    )


def settings_from_options(raw: object) -> tuple[Settings, tuple[str, ...]]:
    """What the runtime judges with, from the stored options, and what could not be used."""
    options, problems = clean_options(raw)
    settings = Settings(
        house=_house(options),
        checks=CheckParams(),
        zones={zone: zone_settings(options, zone) for zone in options.get(ZONES, {})},
        heat=replace(HeatParams(), **options.get(Group.HEAT.value, {})),
        held_off=replace(HeldOffParams(), **options.get(Group.HELD_OFF.value, {})),
    )
    return settings, problems


def form_values(
    options: Mapping[str, Any], step: Step, degrees: Degrees = CELSIUS
) -> dict[str, Any]:
    """The values of the page "Home": the stored one, else the default, as the form shows it (a
    temperature difference in ``degrees``); an entity None when not stored. Every field has a
    value, shown or not."""
    if step is not Step.HOME:
        return {}
    values: dict[str, Any] = {}
    for item in FIELDS:
        if not item.name:
            continue
        stored = _group(options, item.group).get(item.name)
        if item.entity:
            values[item.key] = stored if isinstance(stored, str) else None
            continue
        number = _finite(_default_of(item) if stored is None else stored)
        values[item.key] = stored if number is None else to_shown(item, number, degrees)
    pump = _group(options, Group.HEAT).get("pump_entity_id")
    values[OVERRUN_BY] = BY_ENTITY if isinstance(pump, str) else BY_MINUTES
    return values


def merged(forms: Mapping[str, Any], current: Mapping[str, Any]) -> dict[str, Any]:
    """What "Save and finish" stores: the forms' keys from the flow, every other key as it is
    stored now."""
    result = {key: value for key, value in current.items() if key not in OWNED_KEYS}
    result.update({key: value for key, value in forms.items() if key in OWNED_KEYS})
    return result


def revision(options: object) -> str:
    """A digest of the settings the forms own (the keys of ``OWNED_KEYS``, cleaned as
    ``clean_options`` makes them): the same for the same settings, another once one of them
    changes. Whoever edits keeps the revision it read; a save with an older one means the settings
    changed meanwhile. Every other key is outside it. Never raises."""
    cleaned, _problems = clean_options(options)
    owned = {key: cleaned[key] for key in sorted(OWNED_KEYS) if key in cleaned}
    text = json.dumps(owned, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]
