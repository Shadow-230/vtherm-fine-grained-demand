"""The plugin's settings: what the options store, what the forms show, and what they refuse.

The options store only what differs from the plugin's defaults, in the core's units, so a value
left alone follows the defaults when an update improves them. Every default and every range is
read at run time from ``core/params.py`` (``defaults()``, ``field_range``), and every check is the
core's own: a change there reaches the forms without a change here.

The layout (``plan-0.1-e2.md`` §6.2.2)::

    {"level": "simple" | "advanced",
     "alone": ["<VT entry id>", ...],          # sorted, unique, non-empty str
     "zone": {"<field>": value, ...},          # only fields that differ from the defaults
     "house": {...}, "reading": {...},         # a group only when non-empty
     "joining": ["<VT entry id>", ...],        # the zones switched off; written by the switch
     <any other top-level key, kept as it was>}

``joining`` is no setting of the forms: the zones' switches write it (``with_may_call``), the forms
never touch it, and "Save and finish" keeps it as it is stored at that moment (``merged``).

A setting the plugin no longer has (the start delay, the settle limit, the picked boiler state) is
dropped when found stored, without a word: it is no problem of the user's.

Pure logic: no Home Assistant import (the config flow builds the forms from these tables). Nothing
here raises, whatever it is given.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass, field, replace
from enum import StrEnum
from typing import Any, Final, cast

from .core.params import (
    CheckParams,
    HouseParams,
    ReadingParams,
    ZoneParams,
    field_range,
    house_errors,
    reading_errors,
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
E2_KEYS: Final = frozenset({"level", "alone", "zone", "house", "reading"})
"""The top-level keys of the options E2 owns; every other key is kept as it is stored."""
GONE_KEYS: Final = frozenset({"boiler_entity_id"})
"""Top-level keys of an older version: dropped without a word when found stored."""


class Group(StrEnum):
    """A group of the options: one of the core's parameter dataclasses."""

    ZONE = "zone"
    HOUSE = "house"
    READING = "reading"


class Step(StrEnum):
    """A part of the menus (a form)."""

    GENERAL = "general"
    ZONES = "zones"
    WHEN = "when"
    ADVANCED_REQUESTS = "advanced_requests"
    ADVANCED_CALL = "advanced_call"
    ADVANCED_STALE = "advanced_stale"


ADVANCED_STEPS: Final = (Step.ADVANCED_REQUESTS, Step.ADVANCED_CALL, Step.ADVANCED_STALE)


class Unit(StrEnum):
    """The unit a field is shown in."""

    PERCENT = "%"
    KELVIN = "K"
    SECONDS = "s"
    MINUTES = "min"
    WATTS = "W"
    COUNT = ""


class OptionError(StrEnum):
    """An error a form shows on a field (``config.error.<code>`` in the translations)."""

    OUT_OF_RANGE = "out_of_range"
    NOT_BELOW_ON = "not_below_on"
    WAIT_ABOVE_GRADE = "wait_above_grade"
    WAIT_NOT_ABOVE_RELEASE = "wait_not_above_release"
    STALE_DEFAULT_ABOVE_MAX = "stale_default_above_max"
    POWER_OFF_WITHOUT_ON = "power_off_without_on"
    POWER_ON_TOO_LOW = "power_on_too_low"
    RESTORE_CONFLICT = "restore_conflict"
    HIDDEN_CONFLICT = "hidden_conflict"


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
    """The selector's step (display only; Home Assistant does not round)."""
    flag: bool = False
    optional: bool = False
    """May be left empty (the power pair)."""


_Z, _H, _R = Group.ZONE, Group.HOUSE, Group.READING
_W, _AR, _AC, _AS = Step.WHEN, Step.ADVANCED_REQUESTS, Step.ADVANCED_CALL, Step.ADVANCED_STALE

FIELDS: Final[tuple[OptionField, ...]] = (
    OptionField("wait_on_k", _Z, "wait_on_k", _W, Unit.KELVIN, 0.05),
    OptionField("wait_min", _Z, "wait_s", _W, Unit.MINUTES, 1),
    OptionField("power_on_w", _H, "power_on_w", _W, Unit.WATTS, 1, optional=True),
    OptionField("power_off_w", _H, "power_off_w", _W, Unit.WATTS, 1, optional=True),
    OptionField("request_on_pct", _Z, "request_on", _AR, Unit.PERCENT, 1),
    OptionField("request_off_pct", _Z, "request_off", _AR, Unit.PERCENT, 1),
    OptionField("wait_off_k", _Z, "wait_off_k", _AR, Unit.KELVIN, 0.05),
    OptionField("lasting", _Z, "lasting", _AR, Unit.COUNT, 1, flag=True),
    OptionField("lasting_on_pct", _Z, "lasting_on", _AR, Unit.PERCENT, 1),
    OptionField("lasting_off_pct", _Z, "lasting_off", _AR, Unit.PERCENT, 1),
    OptionField("partial_shortfall", _Z, "partial_shortfall", _AR, Unit.COUNT, 1, flag=True),
    OptionField("partial_on_k", _Z, "partial_on_k", _AR, Unit.KELVIN, 0.05),
    OptionField("partial_off_k", _Z, "partial_off_k", _AR, Unit.KELVIN, 0.05),
    OptionField("power_short_on_k", _Z, "power_short_on_k", _AR, Unit.KELVIN, 0.05),
    OptionField("power_short_off_k", _Z, "power_short_off_k", _AR, Unit.KELVIN, 0.05),
    OptionField("zone_persist_s", _Z, "persist_s", _AR, Unit.SECONDS, 10),
    OptionField("opening_s", _Z, "opening_s", _AR, Unit.SECONDS, 10),
    OptionField("call_on", _H, "call_on", _AC, Unit.COUNT, 0.5),
    OptionField("call_off", _H, "call_off", _AC, Unit.COUNT, 0.5),
    OptionField("call_persist_s", _H, "persist_s", _AC, Unit.SECONDS, 10),
    OptionField("stale_cycles", _R, "stale_cycles", _AS, Unit.COUNT, 0.5),
    OptionField("stale_default_min", _R, "stale_default_s", _AS, Unit.MINUTES, 5),
    OptionField("stale_max_min", _R, "stale_max_s", _AS, Unit.MINUTES, 10),
)
"""Every setting the forms show, in the forms' order."""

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
grade 2's shortfall and its time make a very cold zone ask at once and let a zone switched off
count, grade 3 is information only). ``CheckParams`` has no options group at all."""

GONE: Final[frozenset[tuple[Group, str]]] = frozenset(
    {(Group.ZONE, "settle_max_s"), (Group.HOUSE, "start_delay_s")}
)
"""Stored settings of an older version the core no longer has: dropped without a word."""

_BY_KEY: Final = {item.key: item for item in FIELDS}
_BY_NAME: Final = {(item.group, item.name): item for item in FIELDS}
_OWNERS: Final[dict[Group, type[ZoneParams] | type[HouseParams] | type[ReadingParams]]] = {
    Group.ZONE: ZoneParams,
    Group.HOUSE: HouseParams,
    Group.READING: ReadingParams,
}
_POWER_ON: Final = "power_on_w"
_POWER_OFF: Final = "power_off_w"
_OFF_NAMES: Final = frozenset(
    {
        (Group.ZONE, "request_off"),
        (Group.ZONE, "wait_off_k"),
        (Group.ZONE, "lasting_off"),
        (Group.ZONE, "partial_off_k"),
        (Group.ZONE, "power_short_off_k"),
        (Group.HOUSE, "call_off"),
        (Group.HOUSE, "power_off_w"),
    }
)
"""The "off" field of each pair: wrong when not below its "on"."""
_PARTNERS: Final[dict[Group, dict[str, str]]] = {
    Group.ZONE: {
        "request_on": "request_off",
        "wait_on_k": "wait_off_k",
        "lasting_on": "lasting_off",
        "partial_on_k": "partial_off_k",
        "power_short_on_k": "power_short_off_k",
    },
    Group.HOUSE: {
        "call_on": "call_off",
        "power_on_w": "power_off_w",
    },
    Group.READING: {"stale_default_s": "stale_max_s"},
}
"""Fields checked together: a check that names one of them may be caused by the other."""


@dataclass(frozen=True, slots=True)
class Settings:
    """What the runtime judges with; E2 fills it from the options."""

    zone: ZoneParams = field(default_factory=ZoneParams)
    house: HouseParams = field(default_factory=HouseParams)
    checks: CheckParams = field(default_factory=CheckParams)
    reading: ReadingParams = field(default_factory=ReadingParams)
    alone: frozenset[str] = frozenset()
    """Zone unique ids that may start the boiler alone (weight 2)."""
    joining: frozenset[str] = frozenset()
    """Zone unique ids switched off ("may call the boiler" off): they may not start the boiler
    alone; their request counts only beside an open zone that may call."""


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


def defaults() -> dict[Group, ZoneParams | HouseParams | ReadingParams]:
    """The plugin's defaults, fresh instances at each call: the only place E2 reads a default."""
    return {Group.ZONE: ZoneParams(), Group.HOUSE: HouseParams(), Group.READING: ReadingParams()}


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
    """Whether ``value`` (in the core's unit) is a bool for a flag, or a finite number in the
    field's range."""
    if item.flag:
        return value is True or value is False
    number = _finite(value)
    limits = field_range(_OWNERS[item.group], item.name)
    return number is not None and limits is not None and limits[0] <= number <= limits[1]


def _same(item: OptionField, value: object, default: object) -> bool:
    """Whether a stored value equals its default (a flag only by identity: 1 is not True; a number
    never equals a bool)."""
    if item.flag:
        return value is default
    if value is None or default is None:
        return value is None and default is None
    number, expected = _finite(value), _finite(default)
    return number is not None and expected is not None and number == expected


def _default_of(item: OptionField) -> object:
    return getattr(defaults()[item.group], item.name)


def to_stored(field: OptionField, shown: float) -> float:
    """A value as the form shows it, in the core's unit."""
    if field.unit is Unit.PERCENT:
        return float(shown) / 100.0
    if field.unit is Unit.MINUTES:
        return float(shown) * 60.0
    return float(shown)


def to_shown(field: OptionField, stored: float) -> float:
    """A value in the core's unit, as the form shows it."""
    if field.unit is Unit.PERCENT:
        return round(float(stored) * 100.0, 6)
    if field.unit is Unit.MINUTES:
        return round(float(stored) / 60.0, 6)
    return float(stored)


def shown_range(field: OptionField) -> tuple[float, float] | None:
    """The field's range as the form shows it (the selector's min and max); None for a flag."""
    if field.flag:
        return None
    limits = field_range(_OWNERS[field.group], field.name)
    if limits is None:
        return None
    return to_shown(field, limits[0]), to_shown(field, limits[1])


def _step_fields(step: Step) -> tuple[OptionField, ...]:
    return tuple(item for item in FIELDS if item.step is step)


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


def _answer_to_stored(item: OptionField, answer: object) -> object:
    """A form's answer in the core's unit; given as is when it is not a finite number (or not a
    bool for a flag): the checks name it."""
    if item.flag:
        return answer
    number = _finite(answer)
    return to_stored(item, number) if number is not None else answer


def _automatic_stop(start: float) -> float:
    """The power criterion's stop left empty."""
    return float(max(1.0, round(start * POWER_OFF_SHARE)))


def apply_form(
    options: Mapping[str, Any], step: Step, answers: Mapping[str, Any]
) -> dict[str, Any]:
    """New options with ``step``'s answers applied (``options`` is not changed). A key absent from
    ``answers`` stays as stored, except the power pair: its start absent turns the criterion off,
    its stop absent is the start's ``POWER_OFF_SHARE``."""
    result = _copy(options)
    if step is Step.GENERAL:
        level = answers.get(LEVEL)
        if isinstance(level, str) and level in LEVELS:
            result[LEVEL] = str(level)
        if answers.get(RESTORE) is True:
            return restore_advanced(_shaped(result))
        return _shaped(result)
    for item in _step_fields(step):
        if item.optional or item.key not in answers:
            continue
        _store(result, item, _answer_to_stored(item, answers[item.key]))
    if step is Step.WHEN:
        on_item, off_item = _BY_KEY[_POWER_ON], _BY_KEY[_POWER_OFF]
        start, stop = answers.get(_POWER_ON), answers.get(_POWER_OFF)
        house = _group_of(result, Group.HOUSE)
        if start is None:
            house.pop(_POWER_ON, None)
            house.pop(_POWER_OFF, None)
        else:
            stored_start = _answer_to_stored(on_item, start)
            _store(result, on_item, stored_start)
            if stop is not None:
                _store(result, off_item, _answer_to_stored(off_item, stop))
            else:
                number = _finite(stored_start)
                if number is not None:
                    _store(result, off_item, _automatic_stop(number))
                else:
                    house.pop(_POWER_OFF, None)
    return _shaped(result)


def _candidate(group: Group, values: Mapping[str, Any]) -> ZoneParams | HouseParams | ReadingParams:
    """The group's defaults with ``values`` (only names of the group's shown fields) in place."""
    return replace(defaults()[group], **values)


def _named(group: Group, candidate: ZoneParams | HouseParams | ReadingParams) -> list[str]:
    """The core's check of a group."""
    if group is Group.ZONE:
        return zone_errors(cast(ZoneParams, candidate))
    if group is Group.READING:
        return reading_errors(cast(ReadingParams, candidate))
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
                    found[item.key] = OptionError.OUT_OF_RANGE.value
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
    if not _valid(item, value):
        return OptionError.OUT_OF_RANGE
    if (item.group, item.name) in _OFF_NAMES:
        return OptionError.NOT_BELOW_ON
    if (item.group, item.name) == (Group.ZONE, "wait_on_k"):
        return OptionError.WAIT_ABOVE_GRADE
    if (item.group, item.name) == (Group.READING, "stale_default_s"):
        return OptionError.STALE_DEFAULT_ABOVE_MAX
    return OptionError.OUT_OF_RANGE


def _with_release_remap(errors: Mapping[str, str], kept: dict[str, str]) -> dict[str, str]:
    """The cold zone's release refused (an advanced value, possibly hidden) is also reported on the
    cold zone's shortfall, which When to heat shows."""
    if errors.get("wait_off_k") == OptionError.NOT_BELOW_ON and "wait_on_k" not in kept:
        kept["wait_on_k"] = OptionError.WAIT_NOT_ABOVE_RELEASE.value
    return kept


def form_errors(
    options: Mapping[str, Any], step: Step, answers: Mapping[str, Any]
) -> dict[str, str]:
    """The errors to show on ``step``'s form for ``answers``, by form key; empty when the step may
    be confirmed."""
    if step is Step.GENERAL:
        # Only a restore can bring a conflict here: When to heat, which stays, may no longer fit
        # the advanced defaults. Without the box ticked nothing General changes can clash.
        if answers.get(RESTORE) is True and all_errors(apply_form(options, step, answers)):
            return {RESTORE: OptionError.RESTORE_CONFLICT.value}
        return {}
    if step is Step.ZONES:
        return {}
    if step is Step.WHEN:
        start, stop = answers.get(_POWER_ON), answers.get(_POWER_OFF)
        if start is None and stop is not None:
            return {_POWER_OFF: OptionError.POWER_OFF_WITHOUT_ON.value}
        if start is not None and stop is None:
            on_item = _BY_KEY[_POWER_ON]
            stored_start = _answer_to_stored(on_item, start)
            if not _valid(on_item, stored_start):
                return {_POWER_ON: OptionError.OUT_OF_RANGE.value}
            number = cast(float, stored_start)
            if _automatic_stop(number) >= number:
                return {_POWER_ON: OptionError.POWER_ON_TOO_LOW.value}
    errors = all_errors(apply_form(options, step, answers))
    kept = {key: code for key, code in errors.items() if _BY_KEY[key].step is step}
    if step is Step.WHEN:
        kept = _with_release_remap(errors, kept)
    return kept


def first_problem(options: Mapping[str, Any]) -> tuple[Step, dict[str, str]] | None:
    """Where "Create" or "Save and finish" sends the user, with the errors to show there; None when
    everything may be saved. Never a step the current menus do not offer."""
    errors = all_errors(options)
    if not errors:
        return None
    errors = _with_release_remap(errors, dict(errors))
    steps: tuple[Step, ...] = (Step.WHEN,)
    if options.get(LEVEL) == LEVEL_ADVANCED:
        steps += ADVANCED_STEPS
    for step in steps:
        here = {
            key: code
            for key, code in errors.items()
            if (item := _BY_KEY.get(key)) is not None and item.step is step
        }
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
        named = _named(group, _candidate(group, kept))
        if not named:
            break
        stored = [name for name in named if name in kept]
        if not stored:
            partners = _PARTNERS[group]
            pairs = {**partners, **{off: on for on, off in partners.items()}}
            stored = [pairs[name] for name in named if pairs.get(name) in kept]
        if not stored:
            note(group.value)
            return {}
        for name in stored:
            if name in kept:
                del kept[name]
                note(f"{group.value}.{name}")
    return {
        name: value if _BY_NAME[(group, name)].flag else float(value)
        for name, value in kept.items()
    }


def settings_from_options(raw: object) -> tuple[Settings, tuple[str, ...]]:
    """What the runtime judges with, from the stored options, and what could not be used."""
    options, problems = clean_options(raw)
    zone = cast(ZoneParams, _candidate(Group.ZONE, options.get(Group.ZONE.value, {})))
    house = cast(HouseParams, _candidate(Group.HOUSE, options.get(Group.HOUSE.value, {})))
    reading = cast(ReadingParams, _candidate(Group.READING, options.get(Group.READING.value, {})))
    settings = Settings(
        zone=zone,
        house=house,
        checks=CheckParams(),
        reading=reading,
        alone=frozenset(options[ALONE]),
        joining=joining_of(options),
    )
    return settings, problems


def form_values(options: Mapping[str, Any], step: Step) -> dict[str, Any]:
    """The values a form shows: the stored one, else the default, as the form shows it; the power
    pair None when not stored."""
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
        if stored is None and not item.optional:
            stored = _default_of(item)
        number = _finite(stored)
        if item.flag or stored is None or number is None:
            values[item.key] = stored
        else:
            values[item.key] = to_shown(item, number)
    return values


def merged(e2: Mapping[str, Any], current: Mapping[str, Any]) -> dict[str, Any]:
    """What "Save and finish" stores: E2's keys from the flow, every other key as it is stored now
    (a key E3 wrote while the flow was open is kept; a key of ``GONE_KEYS`` is not)."""
    result = {
        key: value for key, value in current.items() if key not in E2_KEYS and key not in GONE_KEYS
    }
    result.update({key: value for key, value in e2.items() if key in E2_KEYS})
    return result


def advanced_stored(options: Mapping[str, Any]) -> bool:
    """Whether any advanced setting is stored (differs from its default)."""
    for item in FIELDS:
        if item.step not in ADVANCED_STEPS:
            continue
        group = options.get(item.group.value)
        if isinstance(group, Mapping) and item.name in group:
            return True
    return False


def restore_advanced(options: Mapping[str, Any]) -> dict[str, Any]:
    """The options without any advanced setting (each back at its default)."""
    result = _copy(options)
    for item in FIELDS:
        if item.step in ADVANCED_STEPS:
            group = result.get(item.group.value)
            if isinstance(group, dict):
                group.pop(item.name, None)
    return _shaped(result)
