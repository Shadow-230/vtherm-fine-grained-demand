"""How a zone's raw reading becomes the core's input: modes, window, safety, freshness, demand, the
wish, cooling, opening, power.

Written from plan-0.1 item E1 (§5, §6.1, §6.2, §8.1) and item G (§4.8, §7.2: the room temperature's
clock alone decides freshness; ``NOT_READY`` is a missing room temperature; safety only as "off by
safety"; ``ready``, ``safety_state``, ``preset`` and ``sensor_unavailable`` are gone), not from the
code. A pure function: what ``zones.py`` read goes in (``ZoneRaw``, every field an ``object``), the
core's ``ZoneInput`` and the problem the zone gets come out. Unknown is never a request: wrong,
missing or contradictory input makes the zone unknown or blocked, never "heat". The values are
drafts until the owner's test session (P6).

Plan J, part E (correction 9): VT's own safety delay for the zone is the limit, exactly as it is,
however short or long; without a usable one the limit is ``NO_SAFETY_DELAY_S``. ``read`` takes no
parameters; the cycles' rule, the cap and the settings of it are gone.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import FrozenInstanceError, fields, replace
from typing import Any

import pytest

from custom_components.vtherm_zone_boiler_demand.core.house import (
    Decision,
    HouseInput,
    HouseReason,
    HouseState,
    Outcome,
    Role,
    ZoneCall,
    decide,
)
from custom_components.vtherm_zone_boiler_demand.core.params import (
    NO_SAFETY_DELAY_S,
    HouseParams,
    Way,
    ZoneParams,
    ZoneSettings,
)
from custom_components.vtherm_zone_boiler_demand.core.reading import (
    HEATING_MODES,
    KILOWATT_UNITS,
    SAFETY_OFF_REASON,
    SWITCH_TYPE,
    UNKNOWN_MODES,
    WINDOW_OFF_REASON,
    Problem,
    ZoneRaw,
    ZoneReading,
    mode_of,
    power_of,
    read,
    safety_delay_s,
    wanted_of,
)
from custom_components.vtherm_zone_boiler_demand.core.zone import (
    Block,
    ZoneInput,
    ZoneState,
    step_zone,
)

LIMIT = 3600.0
"""The base zone's stale limit: VT's own safety delay, 60 min."""
HOUR = 3600.0

BASE = ZoneRaw(
    linked=True,
    read_error=False,
    mode="heat",
    requested_mode="heat",
    off_reason=None,
    has_prop=True,
    on_percent=0.4,
    current_c=19.5,
    target_c=21.0,
    temperature_age_s=60.0,
    cycle_min=10,
    device_active=False,
    underlyings_unknown=False,
    safety_delay_min=60,
    thermostat_type="thermostat_over_valve",
    hvac_action="idle",
)
"""A well-formed heating zone: heat, a valve asked for 40 %, 19.5 °C for 21 °C, its room temperature
last moved a minute ago, a 10-minute cycle, its emitter closed and every underlying known."""
BASE_INPUT = ZoneInput(
    True, False, True, 0.4, 19.5, 21.0, False, 600.0, wanted=True, cooling=False, relay=False
)
UNKNOWN = ZoneInput(None, None, None, None, None, None, None, None)
"""What a zone that cannot be read gives the core: every field unknown."""


def raw(**changes: Any) -> ZoneRaw:
    return replace(BASE, **changes)


def given_of(**changes: Any) -> ZoneInput:
    """The base input with some fields changed."""
    return replace(BASE_INPUT, **changes)


def reading_of(**changes: Any) -> ZoneReading:
    return read(raw(**changes))


# --- the module's constants and types ------------------------------------------------------------


def test_the_constants_are_the_plans() -> None:
    assert WINDOW_OFF_REASON == "hvac_off_window_detection"
    assert SAFETY_OFF_REASON == "hvac_off_safety_detection"
    assert frozenset({"heat", "heat_cool", "auto"}) == HEATING_MODES
    assert isinstance(HEATING_MODES, frozenset)
    assert SWITCH_TYPE == "thermostat_over_switch"
    assert frozenset({"kw", "kW"}) == KILOWATT_UNITS
    assert frozenset({"", "unknown", "unavailable", "none"}) == UNKNOWN_MODES


def test_the_problems_are_the_plans_in_the_plans_order() -> None:
    """The first that holds is named, so the order matters."""
    assert [problem.value for problem in Problem] == [
        "unlinked",
        "read_error",
        "not_ready",
        "mode_unknown",
        "safety",
        "no_timestamp",
        "stale",
    ]
    assert Problem.STALE == "stale"


def test_a_raw_reading_knows_nothing_by_default() -> None:
    zero = ZoneRaw()
    assert zero.linked is False
    assert zero.read_error is False
    assert [f.name for f in fields(ZoneRaw)] == [
        "linked",
        "read_error",
        "mode",
        "requested_mode",
        "off_reason",
        "has_prop",
        "on_percent",
        "current_c",
        "target_c",
        "temperature_age_s",
        "cycle_min",
        "device_active",
        "underlyings_unknown",
        "safety_delay_min",
        "config_read",
        "thermostat_type",
        "hvac_action",
    ]
    for f in fields(ZoneRaw)[2:]:
        assert getattr(zero, f.name) is None


@pytest.mark.parametrize("gone", ["ready", "safety_state", "preset", "sensor_unavailable"])
def test_what_the_api_does_not_give_is_not_a_raw_field(gone: str) -> None:
    """G §7.2: no climate attribute, no raw state of any entity; and the outdoor temperature's
    clock is not an input at all (§4.8)."""
    assert gone not in {f.name for f in fields(ZoneRaw)}
    with pytest.raises(TypeError):
        ZoneRaw(**{gone: True})
    assert not any("outdoor" in f.name or "ext" in f.name for f in fields(ZoneRaw))


def test_the_reading_is_frozen() -> None:
    result = reading_of()
    with pytest.raises(FrozenInstanceError):
        result.problem = Problem.STALE  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        BASE.mode = "off"  # type: ignore[misc]
    assert [f.name for f in fields(ZoneReading)] == [
        "given",
        "problem",
        "stale_limit_s",
        "delay_missing",
        "temperature_recent",
    ]


# --- mode_of ------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("heat", "heat"),
        ("HEAT", "heat"),
        (" heat ", "heat"),
        ("\theat\n", "heat"),
        ("Off", "off"),
        ("fan_only", "fan_only"),
        ("sleep", "sleep"),
    ],
)
def test_mode_of_lowers_and_strips_a_text(value: str, expected: str) -> None:
    assert mode_of(value) == expected


@pytest.mark.parametrize(
    "value",
    [
        None,
        "",
        "  ",
        "unknown",
        "UNKNOWN",
        " Unavailable ",
        "none",
        "None",
        7,
        0,
        1.5,
        True,
        False,
        b"heat",
        ["heat"],
        {"heat"},
        math.nan,
    ],
    ids=repr,
)
def test_mode_of_is_none_for_a_non_text_or_an_unknown_text(value: object) -> None:
    """Negative: nothing but a known text is a mode."""
    assert mode_of(value) is None


# --- safety_delay_s (plan E: VT's safety delay is the limit) --------------------------------------


@pytest.mark.parametrize(
    ("minutes", "expected"),
    [
        (60, 3600.0),
        (60.0, 3600.0),
        (1, 60.0),
        (1.5, 90.0),
        (0.5, 30.0),
        (30, 1800.0),
        (180, 10800.0),
        (1440, 86400.0),
        (1440.0, 86400.0),
        (100_000, 6_000_000.0),
        (0.001, 0.06),
    ],
)
def test_vts_safety_delay_in_minutes_is_taken_as_it_is_in_seconds(
    minutes: object, expected: float
) -> None:
    """Any finite number above 0: no lower floor, no upper cap (the owner's correction 9)."""
    assert safety_delay_s(minutes) == pytest.approx(expected)


@pytest.mark.parametrize(
    "minutes",
    [
        0,
        0.0,
        -0.0,
        -1,
        -60,
        -1e-9,
        math.nan,
        math.inf,
        -math.inf,
        True,
        False,
        "60",
        "",
        None,
        [60],
        b"60",
        10**400,
        -(10**400),
        1e307,  # finite in minutes, infinite in seconds
    ],
    ids=repr,
)
def test_a_wrong_safety_delay_is_none(minutes: object) -> None:
    """Negative: 0 or below (taken literally, 0 makes every temperature too old), NaN, infinity, a
    bool, text, nothing, a whole number too large for a float, a number whose seconds overflow:
    VT has no usable delay: never a made-up one here (the reading uses ``NO_SAFETY_DELAY_S``)."""
    assert safety_delay_s(minutes) is None


def test_the_no_safety_delay_default_is_one_hour() -> None:
    assert NO_SAFETY_DELAY_S == 3600.0


# --- power_of -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("power", "unit", "expected"),
    [
        (1500, "w", 1500.0),
        (1500, "W", 1500.0),
        (1500.5, "w", 1500.5),
        (1.5, "kw", 1500.0),
        (1.5, "kW", 1500.0),
        (2, "kw", 2000.0),
        (0, "kw", 0.0),
        (0, "w", 0.0),
        (0, None, 0.0),
        (2, "KW", 2.0),
        (2, "mw", 2.0),
        (2, "MW", 2.0),
        (2, " kw", 2.0),
        (2, "kw ", 2.0),
        (2, "auto", 2.0),
        (2, "", 2.0),
        (2, None, 2.0),
        (2, 3, 2.0),
        (2, True, 2.0),
        (2, ["kw"], 2.0),
    ],
    ids=repr,
)
def test_power_follows_vts_own_unit_rule(power: object, unit: object, expected: float) -> None:
    """VT multiplies by 1000 for ``kw`` / ``kW`` only; every other unit is watts (``KW`` and ``mw``
    included): the same watts VT counts."""
    watts = power_of(power, unit)
    assert watts is not None
    assert watts == pytest.approx(expected)


@pytest.mark.parametrize(
    "power",
    [
        -1,
        -0.001,
        math.nan,
        math.inf,
        -math.inf,
        True,
        False,
        "1500",
        "",
        None,
        [1500],
        {"w": 1500},
        10**400,
        -(10**400),
    ],
    ids=repr,
)
@pytest.mark.parametrize("unit", ["w", "kw", None], ids=repr)
def test_a_wrong_power_is_none(power: object, unit: object) -> None:
    """Negative: a negative, NaN, infinite, bool, text or missing power is unknown."""
    assert power_of(power, unit) is None


@pytest.mark.parametrize("power", [1e306, 1e308, 10**306], ids=repr)
def test_kilowatts_that_overflow_are_no_power(power: float) -> None:
    """Negative: a number that is finite in kilowatts but not in watts is unknown, not infinite."""
    assert power_of(power, "kw") is None
    assert power_of(power, "w") == float(power)


# --- read: the base ----------------------------------------------------------------------------


def test_a_well_formed_heating_zone_is_known_and_asks_nothing_unusual() -> None:
    result = reading_of()
    assert result.given == BASE_INPUT
    assert result.problem is None
    assert result.stale_limit_s == LIMIT


def test_the_input_is_the_cores_zone_input() -> None:
    assert isinstance(reading_of().given, ZoneInput)


# --- read: not linked, a read error, wrong params ------------------------------------------------


def test_a_zone_without_a_link_is_unknown_and_named() -> None:
    result = read(replace(BASE, linked=False))
    assert result.given == UNKNOWN
    assert result.problem is Problem.UNLINKED
    assert result.stale_limit_s is None


def test_a_zone_with_nothing_read_is_unlinked() -> None:
    result = read(ZoneRaw())
    assert result.given == UNKNOWN
    assert result.problem is Problem.UNLINKED


@pytest.mark.parametrize("linked", [None, 1, "yes", "True", [True], 1.0], ids=repr)
def test_only_true_is_linked(linked: object) -> None:
    """Negative: anything but ``True`` is not a link."""
    result = read(raw(linked=linked, hvac_action="cooling"))
    assert result.given == UNKNOWN
    assert result.problem is Problem.UNLINKED


def test_a_read_error_makes_the_whole_zone_unknown() -> None:
    result = read(raw(read_error=True, hvac_action="cooling"))
    assert result.given == UNKNOWN
    assert result.problem is Problem.READ_ERROR
    assert result.stale_limit_s is None


def test_unlinked_comes_before_a_read_error() -> None:
    assert read(raw(linked=False, read_error=True)).problem is Problem.UNLINKED
    assert read(raw(read_error=True)).problem is Problem.READ_ERROR


def test_the_reading_has_no_settings_and_no_bad_params_problem() -> None:
    """J: ``read(raw)`` alone; the reading's own settings are gone with their problem."""
    assert "BAD_PARAMS" not in Problem.__members__
    with pytest.raises(TypeError):
        read(BASE, object())  # type: ignore[call-arg]


# --- read: VT's safety delay missing (plan E, the repair's input) -------------------------------

DELAY_ROWS = [
    # (what VT holds for the zone, minutes) -> missing
    (60, False),
    (1, False),
    (3, False),
    (180, False),
    (1440, False),
    (100_000, False),
    (0.5, False),
    (60.0, False),
    (0, True),
    (0.0, True),
    (-1, True),
    (-60.0, True),
    (None, True),
    ("60", True),
    ("", True),
    (True, True),
    (False, True),
    (math.nan, True),
    (math.inf, True),
    (-math.inf, True),
    (10**400, True),
    (1e307, True),
    ([60], True),
]


@pytest.mark.parametrize(("delay", "missing"), DELAY_ROWS, ids=repr)
def test_delay_missing_is_judged_when_vts_configuration_was_read(
    delay: object, missing: bool
) -> None:
    """Every row of plan E: a number above 0 is a delay however small or large; anything else is
    missing (None, text, a bool, NaN, infinity, 0, a negative, a number too large)."""
    assert reading_of(config_read=True, safety_delay_min=delay).delay_missing is missing


@pytest.mark.parametrize("config_read", [None, False, 1, "yes", [True], 0], ids=repr)
@pytest.mark.parametrize("delay", [60, None, 0, math.nan], ids=repr)
def test_delay_missing_is_unknown_unless_the_configuration_was_read_for_certain(
    config_read: object, delay: object
) -> None:
    """Negative: nothing is judged of a delay VT's configuration did not give; only ``True`` says
    it was read. Neither "missing" nor "fine" is guessed."""
    assert reading_of(config_read=config_read, safety_delay_min=delay).delay_missing is None


@pytest.mark.parametrize(
    "mode_changes",
    [
        {},
        {"mode": "off", "off_reason": "hvac_off_central_mode"},
        {"mode": "off", "off_reason": WINDOW_OFF_REASON, "requested_mode": "heat"},
        {"mode": "off", "off_reason": SAFETY_OFF_REASON},
        {"mode": "cool"},
        {"mode": None},
        {"current_c": None},
        {"temperature_age_s": None},
        {"temperature_age_s": 10 * HOUR},
    ],
    ids=repr,
)
def test_delay_missing_does_not_depend_on_the_zones_mode_or_age(
    mode_changes: dict[str, Any],
) -> None:
    """The repair counts zones switched off or in mode off too, and a zone not ready."""
    assert reading_of(config_read=True, safety_delay_min=None, **mode_changes).delay_missing is True
    assert reading_of(config_read=True, safety_delay_min=60, **mode_changes).delay_missing is False


@pytest.mark.parametrize(
    "changes",
    [{"linked": False}, {"read_error": True}, {"linked": False, "read_error": True}],
    ids=repr,
)
def test_delay_missing_is_said_for_an_unlinked_zone_and_for_a_read_error_too(
    changes: dict[str, Any],
) -> None:
    """The coder's choice (plan J.1 says "None unless config_read is True; independent of the
    zone's mode"): the configuration was read, so a read error elsewhere does not hide it."""
    missing = reading_of(config_read=True, safety_delay_min=None, **changes)
    assert missing.delay_missing is True
    assert missing.given == UNKNOWN
    present = reading_of(config_read=True, safety_delay_min=60, **changes)
    assert present.delay_missing is False
    unread = reading_of(config_read=None, safety_delay_min=None, **changes)
    assert unread.delay_missing is None


def test_a_zone_without_anything_read_has_no_judgement_of_the_delay() -> None:
    assert read(ZoneRaw()).delay_missing is None


# --- read: whether the temperature itself is recent -----------------------------------------------


@pytest.mark.parametrize(
    "mode",
    [
        {},
        {"mode": "off", "requested_mode": "off"},
        {"mode": "off", "off_reason": WINDOW_OFF_REASON},
    ],
    ids=["heats", "off", "window open"],
)
@pytest.mark.parametrize(
    ("age", "recent"),
    [
        (60.0, True),
        (LIMIT, True),
        (LIMIT + 1, False),
        (-60.0, True),
        (-LIMIT - 1, False),
        (None, False),
        (math.nan, False),
        ("60", False),
    ],
    ids=repr,
)
def test_the_temperatures_own_age_is_judged_whatever_the_mode(
    mode: dict[str, Any], age: object, recent: bool
) -> None:
    result = reading_of(temperature_age_s=age, **mode)
    assert result.temperature_recent is recent
    # what the decision uses stays as it was: a zone known not to heat is fresh at any age
    assert result.given.fresh is (True if mode else recent)


def test_a_temperature_that_is_not_there_is_not_recent() -> None:
    assert reading_of(current_c=None).temperature_recent is False
    assert read(replace(BASE, linked=False)).temperature_recent is False
    assert reading_of(read_error=True).temperature_recent is False


# --- read: not ready is a missing room temperature ------------------------------------------------


def test_a_zone_without_a_room_temperature_is_not_fresh_and_named() -> None:
    """G §7.2: ``NOT_READY`` is ``current_c`` None — no ``ready`` attribute is read any more."""
    result = reading_of(current_c=None)
    assert result.given == given_of(fresh=False, current=None)
    assert result.problem is Problem.NOT_READY
    assert result.stale_limit_s is None


@pytest.mark.parametrize(
    "mode_changes",
    [
        {"mode": "off", "off_reason": "hvac_off_central_mode"},
        {"mode": "off", "off_reason": WINDOW_OFF_REASON},
        {"mode": "cool"},
        {"mode": None},
        {"mode": "unknown"},
        {"mode": "off", "off_reason": SAFETY_OFF_REASON},
    ],
    ids=repr,
)
def test_an_off_or_unknown_zone_is_not_fresh_without_a_room_temperature_either(
    mode_changes: dict[str, Any],
) -> None:
    result = reading_of(current_c=None, **mode_changes)
    assert result.given.fresh is False
    assert result.problem is Problem.NOT_READY


@pytest.mark.parametrize("current", [math.nan, math.inf, "19.5", True, -300.0, 900.0], ids=repr)
def test_a_wrong_room_temperature_is_not_a_missing_one_the_core_judges_it(current: object) -> None:
    """Negative: only ``None`` is "not ready" here; a wrong value is passed on and the core (not
    the reading) makes the zone unknown: no shortage, no way in for its request, never "heat"."""
    result = reading_of(current_c=current, on_percent=1.0, device_active=True)
    assert result.problem is None
    stepped = step_zone(ZoneState(), result.given, ZoneParams(), 0.0)
    assert stepped.shortage_k is None
    assert stepped.counts is False


def test_not_ready_names_the_zones_mode_as_far_as_it_is_known() -> None:
    result = reading_of(current_c=None, mode="off")
    assert result.given.heating_allowed is False
    assert result.given.window_open is False
    assert result.given.fresh is False
    result = reading_of(current_c=None, mode=None)
    assert result.given.heating_allowed is None
    assert result.given.window_open is None
    assert result.given.fresh is False


# --- read: the mode -----------------------------------------------------------------------------


@pytest.mark.parametrize("mode", ["HEAT", " heat ", "Heat"], ids=repr)
def test_the_heat_mode_is_read_lower_cased_and_stripped(mode: str) -> None:
    result = reading_of(mode=mode)
    assert result.given == BASE_INPUT
    assert result.problem is None


@pytest.mark.parametrize("mode", [None, "unknown", "unavailable", "", 7, "none", b"heat"], ids=repr)
def test_an_unknown_mode_makes_the_zone_unknown(mode: object) -> None:
    """Negative: no mode is not "off" and not "heat": unknown, and named."""
    result = reading_of(mode=mode)
    assert result.given == given_of(heating_allowed=None, window_open=None, fresh=None)
    assert result.problem is Problem.MODE_UNKNOWN
    assert result.stale_limit_s is None


@pytest.mark.parametrize(
    "mode", ["off", "cool", "fan_only", "sleep", "dry", "OFF", " Cool ", "heating", "automatic"]
)
def test_any_other_known_mode_is_not_allowed_and_fresh(mode: str) -> None:
    """The user, VT's central mode, inhibition, sleep, cool: a known zone that needs no heat."""
    result = reading_of(mode=mode)
    assert result.given == given_of(heating_allowed=False, window_open=False, fresh=True)
    assert result.problem is None
    assert result.stale_limit_s is None


HEATING = ["heat", "heat_cool", "auto"]


@pytest.mark.parametrize("mode", HEATING)
def test_each_heating_mode_lets_the_zone_heat(mode: str) -> None:
    """Plan §16.1: ``auto`` and ``heat_cool`` (a thermostat over a climate that passes them on)
    heat like ``heat``; the reading is the base zone's."""
    result = reading_of(mode=mode)
    assert result.given == BASE_INPUT
    assert result.problem is None
    assert result.stale_limit_s == LIMIT


@pytest.mark.parametrize("mode", ["AUTO", " auto ", "Heat_Cool", "\tHEAT_COOL\n"], ids=repr)
def test_a_heating_mode_is_read_lower_cased_and_stripped(mode: str) -> None:
    result = reading_of(mode=mode)
    assert result.given == BASE_INPUT
    assert result.problem is None


@pytest.mark.parametrize("mode", HEATING)
def test_a_heating_mode_is_judged_for_age_as_heat_is(mode: str) -> None:
    """Freshness is judged for each heating mode, not only for ``heat``."""
    assert reading_of(mode=mode, temperature_age_s=LIMIT).given.fresh is True
    stale = reading_of(mode=mode, temperature_age_s=LIMIT + 1)
    assert stale.given.fresh is False
    assert stale.problem is Problem.STALE
    assert stale.stale_limit_s == LIMIT
    future = reading_of(mode=mode, temperature_age_s=-(LIMIT + 1))
    assert future.given.fresh is False
    assert future.problem is Problem.STALE


@pytest.mark.parametrize("mode", HEATING)
@pytest.mark.parametrize("age", [None, math.nan, "60", True], ids=repr)
def test_a_heating_mode_without_a_usable_age_is_not_fresh(mode: str, age: object) -> None:
    """Negative: no timestamp, no heat from any heating mode."""
    result = reading_of(mode=mode, temperature_age_s=age)
    assert result.given.fresh is False
    assert result.problem is Problem.NO_TIMESTAMP


@pytest.mark.parametrize("mode", HEATING)
def test_a_heating_mode_without_a_room_temperature_is_not_ready(mode: str) -> None:
    result = reading_of(mode=mode, current_c=None)
    assert result.given.fresh is False
    assert result.problem is Problem.NOT_READY


@pytest.mark.parametrize("requested", HEATING)
def test_off_by_the_window_with_a_heating_mode_requested_is_a_window_open_zone(
    requested: str,
) -> None:
    """VT's window detection turned the zone off while the user's mode was ``auto`` or
    ``heat_cool``: its window is open, as for ``heat``."""
    result = reading_of(mode="off", off_reason=WINDOW_OFF_REASON, requested_mode=requested)
    assert result.given == given_of(heating_allowed=True, window_open=True, fresh=True)
    assert result.problem is None


@pytest.mark.parametrize("requested", ["cool", "dry", "fan_only", "sleep", "automatic", "unknown"])
def test_off_by_the_window_with_another_mode_requested_is_just_off(requested: str) -> None:
    """Negative: only a heating mode asked for gives a window; every other known or unknown mode
    is just off."""
    result = reading_of(mode="off", off_reason=WINDOW_OFF_REASON, requested_mode=requested)
    assert result.given == given_of(heating_allowed=False, window_open=False, fresh=True)


@pytest.mark.parametrize("mode", HEATING)
def test_the_window_reason_in_a_heating_mode_is_a_stale_reason(mode: str) -> None:
    """Contradictory: the mode already heats, so the window is shut now."""
    result = reading_of(mode=mode, off_reason=WINDOW_OFF_REASON, requested_mode=mode)
    assert result.given == BASE_INPUT


@pytest.mark.parametrize("mode", HEATING)
def test_a_safety_reason_in_a_heating_mode_is_not_looked_for(mode: str) -> None:
    result = reading_of(mode=mode, off_reason=SAFETY_OFF_REASON)
    assert result.given == BASE_INPUT
    assert result.problem is None


@pytest.mark.parametrize("mode", [None, "unknown", "unavailable", "", 7, "none"], ids=repr)
@pytest.mark.parametrize("requested", HEATING)
def test_an_unknown_mode_stays_unknown_whatever_is_requested(mode: object, requested: str) -> None:
    """Negative: a heating mode requested does not make an unknown mode known."""
    result = reading_of(mode=mode, requested_mode=requested, off_reason=WINDOW_OFF_REASON)
    assert result.given.heating_allowed is None
    assert result.given.window_open is None
    assert result.problem is Problem.MODE_UNKNOWN


def test_a_known_off_mode_stays_known_whatever_the_rest() -> None:
    """The rest of an off zone's reading is passed on, even when it is wrong: the core checks it."""
    result = reading_of(mode="off", on_percent="x", current_c=math.nan, target_c=None)
    assert result.given.heating_allowed is False
    assert result.given.fresh is True
    assert result.problem is None


# --- read: the window ---------------------------------------------------------------------------


def test_off_by_the_window_with_heat_requested_is_a_window_open_zone() -> None:
    result = reading_of(mode="off", off_reason=WINDOW_OFF_REASON, requested_mode="heat")
    assert result.given == given_of(heating_allowed=True, window_open=True, fresh=True)
    assert result.problem is None


def test_a_window_open_zone_is_fresh_with_a_ten_hour_old_temperature_too() -> None:
    """An off zone's freshness does not depend on its temperature (C §13)."""
    for age in (None, 10 * HOUR, -10 * HOUR, math.nan):
        result = reading_of(
            mode="off", off_reason=WINDOW_OFF_REASON, requested_mode="heat", temperature_age_s=age
        )
        assert result.given.fresh is True
        assert result.given.window_open is True
        assert result.problem is None


@pytest.mark.parametrize("requested", ["off", None, "cool", "unknown", 5, "", True], ids=repr)
def test_off_by_the_window_without_heat_requested_is_just_off(requested: object) -> None:
    """Negative: what the user asked is not heat: the window has nothing to block."""
    result = reading_of(mode="off", off_reason=WINDOW_OFF_REASON, requested_mode=requested)
    assert result.given == given_of(heating_allowed=False, window_open=False, fresh=True)
    assert result.problem is None


def test_the_requested_mode_is_read_lower_cased_and_stripped() -> None:
    result = reading_of(mode="off", off_reason=WINDOW_OFF_REASON, requested_mode=" HEAT ")
    assert result.given.window_open is True


@pytest.mark.parametrize("reason", [None, 5, ["window"], "hvac_off_manual", "", True], ids=repr)
def test_off_with_heat_requested_but_not_for_the_window_is_just_off(reason: object) -> None:
    """Negative: only VT's window reason makes a window; a wrong reason makes none."""
    result = reading_of(mode="off", off_reason=reason, requested_mode="heat")
    assert result.given == given_of(heating_allowed=False, window_open=False, fresh=True)


def test_the_window_reason_with_the_heat_mode_is_a_stale_reason() -> None:
    """Contradictory: the mode is heat, so the window is shut now."""
    result = reading_of(mode="heat", off_reason=WINDOW_OFF_REASON, requested_mode="heat")
    assert result.given == BASE_INPUT
    assert result.problem is None


# --- read: VT's safety --------------------------------------------------------------------------


def test_off_by_safety_is_a_known_off_zone_with_the_problem_named() -> None:
    """G §7.2: VT's safety turned the zone off: ``heating_allowed`` False, the window shut, fresh
    — and ``problem = SAFETY``, so that the safety repair stays."""
    result = reading_of(mode="off", off_reason=SAFETY_OFF_REASON)
    assert result.given == given_of(heating_allowed=False, window_open=False, fresh=True)
    assert result.problem is Problem.SAFETY


def test_off_by_safety_with_heat_requested_is_still_safety_not_a_window() -> None:
    result = reading_of(mode="off", off_reason=SAFETY_OFF_REASON, requested_mode="heat")
    assert result.problem is Problem.SAFETY
    assert result.given.window_open is False
    assert result.given.heating_allowed is False


@pytest.mark.parametrize("age", [None, 10 * HOUR, -10 * HOUR, math.nan, "old", True], ids=repr)
def test_off_by_safety_is_fresh_whatever_the_room_clock(age: object) -> None:
    """The zone is off: its clock is of no concern (it is probably why VT switched it off)."""
    result = reading_of(mode="off", off_reason=SAFETY_OFF_REASON, temperature_age_s=age)
    assert result.given.fresh is True
    assert result.given.heating_allowed is False
    assert result.problem is Problem.SAFETY


@pytest.mark.parametrize("requested", ["heat", "off", None, "cool"], ids=repr)
def test_off_by_safety_never_asks_for_heat_through_the_core(requested: object) -> None:
    """At control's level: the zone is off with the problem named — no request, no heat."""
    zone = _asking(
        mode="off", off_reason=SAFETY_OFF_REASON, requested_mode=requested, current_c=10.0
    )
    given = read(zone).given
    result = step_zone(ZoneState(), given, ZoneParams(), 0.0)
    assert result.blocked is Block.ZONE_OFF
    assert result.counts is False
    for way in Way:
        for _, decision in _run([zone], 3600.0, way):
            assert decision.outcome is Outcome.IDLE
            assert decision.reason is HouseReason.NOTHING


@pytest.mark.parametrize("mode", ["cool", "sleep", "fan_only"])
def test_the_safety_reason_in_another_mode_is_never_heat(mode: str) -> None:
    """A mixed-up reading (a safety reason in a mode that is not off): either known off or unknown,
    never allowed to heat."""
    result = reading_of(mode=mode, off_reason=SAFETY_OFF_REASON)
    assert result.given.heating_allowed is not True


def test_safety_in_the_heat_mode_is_not_looked_for() -> None:
    """G §7.2: with the heat mode and a fresh room clock the zone is known and heats, whatever a
    leftover off reason says: the safety mode's small opening is the zone's own demand."""
    result = reading_of(mode="heat", off_reason=SAFETY_OFF_REASON)
    assert result.given == BASE_INPUT
    assert result.problem is None
    assert result.stale_limit_s == LIMIT


def test_heat_in_vts_safety_with_a_fresh_room_clock_is_known_and_asks_by_its_demand() -> None:
    """VT's safety mode keeps the heat mode and a small default opening: the zone is known, asks by
    its demand, and the plugin cannot see (and does not look for) the safety state."""
    result = reading_of(off_reason=SAFETY_OFF_REASON, on_percent=0.3, current_c=19.0)
    assert result.problem is None
    assert result.given.fresh is True
    assert result.given.demand == 0.3


@pytest.mark.parametrize(
    "leftover", [None, "", "hvac_off_central_mode", "hvac_off_manual", 5], ids=repr
)
def test_another_off_reason_in_the_heat_mode_changes_nothing(leftover: object) -> None:
    result = reading_of(mode="heat", off_reason=leftover)
    assert result.given == BASE_INPUT
    assert result.problem is None


def test_safety_does_not_hide_an_unknown_mode() -> None:
    """With no mode, the safety reason cannot say more: the mode is what is unknown."""
    result = reading_of(mode=None, off_reason=SAFETY_OFF_REASON)
    assert result.given.heating_allowed is None
    assert result.given.fresh is None
    assert result.problem is Problem.MODE_UNKNOWN


def test_not_ready_comes_before_safety() -> None:
    result = reading_of(current_c=None, mode="off", off_reason=SAFETY_OFF_REASON)
    assert result.problem is Problem.NOT_READY
    assert result.given.fresh is False


# --- read: an off zone's freshness --------------------------------------------------------------


@pytest.mark.parametrize(
    "reason", ["hvac_off_central_mode", "hvac_off_inhibition", "hvac_off_manual", None, "", 5]
)
@pytest.mark.parametrize("age", [None, 10 * HOUR, 60.0, math.nan, "old"], ids=repr)
def test_an_off_zone_is_fresh_with_no_timestamp_and_with_an_old_one(
    reason: object, age: object
) -> None:
    result = reading_of(mode="off", off_reason=reason, temperature_age_s=age)
    assert result.given == given_of(heating_allowed=False, window_open=False, fresh=True)
    assert result.problem is None


# --- read: the age of a heating zone's temperature ----------------------------------------------


@pytest.mark.parametrize("age", [0.0, 60.0, LIMIT, LIMIT - 0.001, -30.0, -LIMIT, 0, 3600], ids=repr)
def test_a_temperature_within_the_limit_is_fresh(age: float) -> None:
    """The limit itself is fresh; a slightly future timestamp is fresh (clocks differ)."""
    result = reading_of(temperature_age_s=age)
    assert result.given.fresh is True
    assert result.problem is None
    assert result.stale_limit_s == LIMIT


@pytest.mark.parametrize("age", [LIMIT + 0.001, LIMIT + 1, 10 * HOUR, 1e12], ids=repr)
def test_a_temperature_older_than_the_limit_is_stale(age: float) -> None:
    result = reading_of(temperature_age_s=age)
    assert result.given == given_of(fresh=False)
    assert result.problem is Problem.STALE
    assert result.stale_limit_s == LIMIT


@pytest.mark.parametrize("age", [-LIMIT - 0.001, -2 * LIMIT, -1e12], ids=repr)
def test_a_timestamp_too_far_in_the_future_is_stale(age: float) -> None:
    """Negative: a clock far ahead is not a recent report."""
    result = reading_of(temperature_age_s=age)
    assert result.given.fresh is False
    assert result.problem is Problem.STALE


@pytest.mark.parametrize(
    "age", [None, math.nan, math.inf, -math.inf, True, False, "60", "", [60], 10**400], ids=repr
)
def test_no_usable_timestamp_is_named_and_not_fresh(age: object) -> None:
    """Negative: nothing, NaN, infinity, a bool, text: no timestamp — never "fresh"."""
    result = reading_of(temperature_age_s=age)
    assert result.given == given_of(fresh=False)
    assert result.problem is Problem.NO_TIMESTAMP
    assert result.stale_limit_s == LIMIT


def test_the_room_clock_alone_decides_a_zones_freshness() -> None:
    """G §4.8, §7.2: an unavailable sensor is not a reading of its own: VT keeps the last value and
    its clock runs on, so only ``temperature_age_s`` (now minus VT's own clock) is judged. A fresh
    clock is fresh, a missing one is named, an old one is stale — nothing else enters."""
    assert reading_of(temperature_age_s=60.0).problem is None
    assert reading_of(temperature_age_s=None).problem is Problem.NO_TIMESTAMP
    assert reading_of(temperature_age_s=LIMIT + 1).problem is Problem.STALE
    assert reading_of(temperature_age_s=LIMIT).problem is None


@pytest.mark.parametrize("age", [LIMIT + 1, 10 * HOUR, 1e12], ids=repr)
@pytest.mark.parametrize("cycle", [1, 10, 100], ids=repr)
def test_an_old_room_clock_makes_the_zone_unknown_whatever_else_is_known(
    age: float, cycle: int
) -> None:
    """Negative: an old clock — its zone asks nothing, however full its demand and cold its room."""
    zone = _asking(temperature_age_s=age, cycle_min=cycle, current_c=10.0)
    given = read(zone).given
    assert given.fresh is False
    result = step_zone(ZoneState(), given, ZoneParams(), 0.0)
    assert result.unsure is True
    assert result.shortage_k is None


@pytest.mark.parametrize(
    ("delay", "limit"),
    [
        (1, 60.0),
        (3, 180.0),
        (10, 600.0),
        (30, 1800.0),
        (60, 3600.0),
        (180, 10800.0),
        (1440, 86400.0),
    ],
    ids=repr,
)
def test_the_limit_is_vts_delay_exactly_both_sides_of_it(delay: float, limit: float) -> None:
    """Plan E: VT's value as it is, however short or long — the age at the limit is fresh, a
    moment over it is stale; the limit applied is reported."""
    at = reading_of(safety_delay_min=delay, temperature_age_s=limit)
    assert at.stale_limit_s == limit
    assert at.problem is None
    assert at.given.fresh is True
    over = reading_of(safety_delay_min=delay, temperature_age_s=limit + 0.001)
    assert over.stale_limit_s == limit
    assert over.problem is Problem.STALE
    assert over.given.fresh is False


def test_a_delay_of_a_day_and_one_of_a_hundred_thousand_minutes_are_not_cut() -> None:
    """Correction 9: no upper limit (the old two-hour cap is gone)."""
    day = reading_of(safety_delay_min=1440, temperature_age_s=86_000.0)
    assert day.problem is None
    assert day.stale_limit_s == 86_400.0
    assert reading_of(safety_delay_min=1440, temperature_age_s=86_401.0).problem is Problem.STALE
    huge = reading_of(safety_delay_min=100_000, temperature_age_s=5_999_999.0)
    assert huge.problem is None
    assert huge.stale_limit_s == 6_000_000.0
    assert reading_of(safety_delay_min=100_000, temperature_age_s=6_000_001.0).problem is (
        Problem.STALE
    )


def test_a_very_short_delay_is_taken_as_it_is_a_slow_sensor_is_stale_between_reports() -> None:
    """The known gap, pinned (plan E, J.4): a 2-minute delay with a sensor that reports every 10
    minutes is stale between its reports — the zone has no say then, and nothing is repaired
    here."""
    between = reading_of(safety_delay_min=2, temperature_age_s=600.0, on_percent=1.0)
    assert between.stale_limit_s == 120.0
    assert between.problem is Problem.STALE
    assert between.given.fresh is False
    result = step_zone(ZoneState(), between.given, ZoneParams(), 0.0)
    assert result.unsure is True
    assert result.shortage_k is None
    just_reported = reading_of(safety_delay_min=2, temperature_age_s=5.0)
    assert just_reported.problem is None


@pytest.mark.parametrize(
    "delay",
    [
        None,
        0,
        0.0,
        -1,
        -1440,
        math.nan,
        math.inf,
        -math.inf,
        "60",
        "",
        True,
        False,
        [60],
        10**400,
        -(10**400),
        1e307,
    ],
    ids=repr,
)
def test_without_a_usable_safety_delay_the_limit_is_one_hour(delay: object) -> None:
    """Every "missing" row of plan E (0, which would make every temperature too old, and an int
    too large for a float included): ``NO_SAFETY_DELAY_S``, never "no limit", never a longer one."""
    fresh = reading_of(safety_delay_min=delay, temperature_age_s=NO_SAFETY_DELAY_S)
    assert fresh.problem is None
    assert fresh.stale_limit_s == NO_SAFETY_DELAY_S
    stale = reading_of(safety_delay_min=delay, temperature_age_s=NO_SAFETY_DELAY_S + 1)
    assert stale.problem is Problem.STALE
    assert stale.given.fresh is False
    assert stale.stale_limit_s == NO_SAFETY_DELAY_S


@pytest.mark.parametrize("cycle", [1, 10, 50, 100, None, math.nan], ids=repr)
def test_the_cycle_no_longer_changes_the_limit(cycle: object) -> None:
    """The cycles' rule is gone (plan E): a long cycle does not lengthen the limit."""
    result = reading_of(safety_delay_min=None, cycle_min=cycle, temperature_age_s=LIMIT + 1)
    assert result.problem is Problem.STALE
    assert result.stale_limit_s == NO_SAFETY_DELAY_S
    short = reading_of(safety_delay_min=30, cycle_min=cycle, temperature_age_s=1801.0)
    assert short.problem is Problem.STALE
    assert short.stale_limit_s == 1800.0


@pytest.mark.parametrize(
    ("delay", "fresh_ahead", "stale_ahead"),
    [
        (180, 30 * 60.0, 61 * 60.0),  # a long delay trusts a wrong clock only an hour ahead
        (10, 9 * 60.0, 11 * 60.0),  # a short one only as far as its own delay
        (60, 59 * 60.0, 61 * 60.0),
        (1440, 59 * 60.0, 61 * 60.0),
    ],
)
def test_a_timestamp_in_the_future_is_trusted_by_the_smaller_of_the_delay_and_an_hour(
    delay: float, fresh_ahead: float, stale_ahead: float
) -> None:
    """Plan E: fresh up to the smaller of the limit and 60 min ahead, stale beyond."""
    assert reading_of(safety_delay_min=delay, temperature_age_s=-fresh_ahead).problem is None
    ahead = reading_of(safety_delay_min=delay, temperature_age_s=-stale_ahead)
    assert ahead.problem is Problem.STALE
    assert ahead.given.fresh is False


@pytest.mark.parametrize(
    ("delay", "edge"), [(180, 3600.0), (10, 600.0), (60, 3600.0), (1, 60.0), (None, 3600.0)]
)
def test_the_future_edge_is_exactly_the_smaller_of_the_two(delay: object, edge: float) -> None:
    assert reading_of(safety_delay_min=delay, temperature_age_s=-edge).given.fresh is True
    assert reading_of(safety_delay_min=delay, temperature_age_s=-edge - 0.001).given.fresh is False


@pytest.mark.parametrize("way", Way)
@pytest.mark.parametrize(
    ("delay", "age"), [(180, 181 * 60.0), (2, 600.0), (None, 3601.0)], ids=repr
)
def test_a_stale_zone_has_no_say_however_long_its_delay(
    way: Way, delay: object, age: float
) -> None:
    """At control's level: a temperature older than VT's delay is stale — the zone starts nothing,
    full demand and cold room alike."""
    zone = _asking(safety_delay_min=delay, temperature_age_s=age, current_c=10.0)
    assert read(zone).problem is Problem.STALE
    for _, decision in _run([zone], 3600.0, way):
        assert decision.outcome is Outcome.IDLE
        assert decision.reason is HouseReason.ALL_SILENT
        assert decision.zones["z0"].role is Role.UNSURE
        assert decision.fill == 0.0


@pytest.mark.parametrize("way", Way)
def test_a_zone_inside_a_long_delay_is_trusted_and_asks(way: Way) -> None:
    """Correction 9: delay 180 and a sensor silent for 2 hours: still fresh, the zone asks (the
    risk the guide names)."""
    zone = _asking(safety_delay_min=180, temperature_age_s=7200.0, current_c=10.0)
    reading = read(zone)
    assert reading.problem is None
    assert reading.given.fresh is True
    answers = _run([zone], 1200.0, way)
    assert all(d.outcome is Outcome.HEAT for _, d in answers)


# --- read: demand ------------------------------------------------------------------------------


def test_the_demand_is_the_proportional_zones_on_percent() -> None:
    assert reading_of(on_percent=0.0).given.demand == 0.0
    assert reading_of(on_percent=1.0).given.demand == 1.0
    assert reading_of(on_percent=0.73).given.demand == 0.73


@pytest.mark.parametrize("has_prop", [False, None, 1, "True", "yes", 1.0, [True]], ids=repr)
def test_without_a_proportional_algorithm_there_is_no_demand(has_prop: object) -> None:
    """Negative: only ``True`` is a proportional zone: its on_percent, even a valid one, is not read
    otherwise. Its action is its wish only where VT says for certain that it has none."""
    result = reading_of(has_prop=has_prop, on_percent=1.0, hvac_action="heating")
    wanted = True if has_prop is False else None
    assert result.given == given_of(demand=None, wanted=wanted)
    assert result.problem is None


@pytest.mark.parametrize("value", [45, 45.0, -0.5, 1.5, math.nan, math.inf, "0.4", True, None])
def test_a_wrong_on_percent_is_passed_on_for_the_core_to_judge(value: object) -> None:
    """Negative: the reading passes it as read; the core treats it as unknown demand — a
    percentage given as 45 is never a full valve."""
    result = reading_of(on_percent=value)
    passed = result.given.demand
    if isinstance(value, float) and math.isnan(value):
        assert isinstance(passed, float)
        assert math.isnan(passed)
    else:
        assert passed == value
        assert type(passed) is type(value)


@pytest.mark.parametrize("way", Way)
@pytest.mark.parametrize("value", [45, -0.5, 1.5, math.nan, math.inf, "0.4", True, None], ids=repr)
def test_a_wrong_on_percent_asks_nothing_through_the_core(value: object, way: Way) -> None:
    """Negative: a percentage given as 45 is never a full valve, and never a wish: a cold zone with
    an open valve starts nothing by it, in either way and at no time."""
    zone = _asking(on_percent=value)
    result = step_zone(ZoneState(), read(zone).given, ZoneParams(), 0.0)
    assert result.demand is None
    assert result.counts is False
    assert result.held_open is True
    for _, decision in _run([zone], 3600.0, way):
        assert decision.outcome is Outcome.IDLE


@pytest.mark.parametrize(
    ("current", "target", "by_percent"),
    [
        # the setpoint is no part of a request: by per cent the zone goes on
        (19.5, math.inf, True),
        (19.5, None, True),
        (19.5, 900.0, True),
        (19.5, "21", True),
        # without a temperature nothing is known of the zone
        (math.nan, 21.0, False),
        ("19.5", 21.0, False),
        (None, 21.0, False),
        (True, 21.0, False),
        (-300.0, 21.0, False),
    ],
    ids=repr,
)
def test_wrong_temperatures_are_passed_on_and_make_no_shortage_in_the_core(
    current: object, target: object, by_percent: bool
) -> None:
    """Negative: the reading does not judge the temperatures; the core never makes a cold zone
    of a wrong value, however long it lasts."""
    zone = _asking(current_c=current, target_c=target)
    result = read(zone)
    assert result.given.current is current or (isinstance(current, float) and math.isnan(current))
    assert step_zone(ZoneState(), result.given, ZoneParams(), 0.0).shortage_k is None
    for _, decision in _run([zone], 3600.0, Way.TEMPERATURE):
        assert decision.outcome is Outcome.IDLE
    outcomes = {decision.outcome for _, decision in _run([zone], 3600.0, Way.PERCENT)}
    assert outcomes == {Outcome.HEAT if by_percent else Outcome.IDLE}


# --- read: the wish, cooling, the kind ------------------------------------------------------------

UNUSABLE_DEMANDS = [None, math.nan, math.inf, -0.1, 1.1, 45, "0.4", "", True, False, [0.4]]


@pytest.mark.parametrize(("demand", "wanted"), [(0, False), (0.0, False), (0.001, True), (1, True)])
def test_a_relay_wants_from_any_demand_above_zero(demand: float, wanted: bool) -> None:
    assert wanted_of(demand, True, None) is wanted
    given = reading_of(on_percent=demand, thermostat_type=SWITCH_TYPE).given
    assert given.relay is True
    assert given.wanted is wanted


@pytest.mark.parametrize(
    ("demand", "wanted"),
    [(0, False), (0.004, False), (0.006, True), (0.01, True), (0.4, True), (1.0, True)],
)
@pytest.mark.parametrize(
    "kind", ["thermostat_over_valve", "thermostat_over_climate", "something", None, 5], ids=repr
)
def test_a_valve_wants_from_one_per_cent_rounded(demand: float, wanted: bool, kind: object) -> None:
    """Whole per cent, as VT gives a valve its opening; a kind not known is taken as a valve, the
    more careful of the two."""
    assert wanted_of(demand, False, None) is wanted
    assert wanted_of(demand, None, None) is wanted
    assert reading_of(on_percent=demand, thermostat_type=kind).given.wanted is wanted


@pytest.mark.parametrize("demand", UNUSABLE_DEMANDS, ids=repr)
@pytest.mark.parametrize("kind", [SWITCH_TYPE, "thermostat_over_valve", None], ids=repr)
def test_without_a_usable_demand_the_wish_is_unknown(demand: object, kind: object) -> None:
    """Negative: no request where there should be one is no "no", and never a yes, whatever the
    zone is doing."""
    for relay in (True, False, None):
        assert wanted_of(demand, relay, None) is None
    given = reading_of(on_percent=demand, thermostat_type=kind, hvac_action="heating").given
    assert given.wanted is None


@pytest.mark.parametrize(
    ("mode", "action", "wanted"),
    [
        ("heat", "heating", True),
        ("heat", "preheating", True),
        ("heat", " Heating ", True),
        ("auto", "heating", True),
        ("heat_cool", "heating", True),
        ("heat", "idle", False),
        ("heat", "fan", False),
        ("heat", "off", False),
        ("heat", "defrosting", False),
        ("heat_cool", "cooling", False),
        ("cool", "heating", False),  # contradictory: only a mode that heats
        ("off", "heating", False),
        ("sleep", "preheating", False),
        ("heat", None, None),
        ("heat", "", None),
        ("heat", "unknown", None),
        ("heat", "unavailable", None),
        ("heat", 5, None),
        ("heat", True, None),
        ("heat", ["heating"], None),
        (None, "heating", None),
        ("unavailable", "heating", None),
        (None, "idle", None),
    ],
    ids=repr,
)
@pytest.mark.parametrize("kind", ["thermostat_over_climate", SWITCH_TYPE, None], ids=repr)
def test_without_a_percentage_the_action_is_the_wish(
    mode: object, action: object, wanted: bool | None, kind: object
) -> None:
    """A thermostat for which VT works out no percentage wants heat while VT says that it heats, in
    a mode that heats. Negative: no action, a wrong one or an unknown mode: the wish is unknown."""
    given = reading_of(
        has_prop=False, on_percent=1.0, mode=mode, hvac_action=action, thermostat_type=kind
    ).given
    assert given.demand is None
    assert given.wanted is wanted


@pytest.mark.parametrize("heating", [True, False])
def test_the_action_decides_whatever_a_left_over_percentage_says(heating: bool) -> None:
    for demand in (0.0, 1.0, None, math.nan):
        assert wanted_of(demand, True, heating) is heating
        assert wanted_of(demand, None, heating) is heating


@pytest.mark.parametrize("action", ["heating", "idle", "cooling", None, 5], ids=repr)
def test_with_a_percentage_the_action_is_not_the_wish(action: object) -> None:
    """A relay in its pause reports idle and still wants its heat; a valve at 0 % does not."""
    assert reading_of(on_percent=0.4, hvac_action=action).given.wanted is True
    assert reading_of(on_percent=0.0, hvac_action=action).given.wanted is False


@pytest.mark.parametrize(
    ("kind", "relay"),
    [
        (SWITCH_TYPE, True),
        (" Thermostat_Over_Switch ", True),
        ("thermostat_over_valve", False),
        ("thermostat_over_climate", False),
        ("something", False),
        (None, None),
        ("", None),
        ("unknown", None),
        (5, None),
        (True, None),
        ([SWITCH_TYPE], None),
    ],
    ids=repr,
)
def test_only_a_switch_thermostat_is_a_relay(kind: object, relay: bool | None) -> None:
    result = reading_of(thermostat_type=kind)
    assert result.given.relay is relay
    assert result.problem is None


@pytest.mark.parametrize(
    ("action", "cooling"),
    [
        ("cooling", True),
        (" COOLING ", True),
        ("heating", False),
        ("idle", False),
        ("cool", False),
        ("drying", False),
        ("", False),
        (None, False),
        (True, False),
        (5, False),
        (["cooling"], False),
    ],
    ids=repr,
)
@pytest.mark.parametrize("mode", ["auto", "heat_cool", "heat"])
def test_only_the_action_cooling_is_cooling(mode: str, action: object, cooling: bool) -> None:
    result = reading_of(mode=mode, hvac_action=action)
    assert result.given.cooling is cooling
    assert result.problem is None


# --- read: the opening --------------------------------------------------------------------------


@pytest.mark.parametrize("unknown", [True, False, None, 1, "yes"], ids=repr)
def test_an_active_emitter_is_open_whatever_the_underlyings(unknown: object) -> None:
    assert reading_of(device_active=True, underlyings_unknown=unknown).given.opening is True


def test_a_closed_emitter_with_every_underlying_known_is_closed() -> None:
    assert reading_of(device_active=False, underlyings_unknown=False).given.opening is False


@pytest.mark.parametrize("unknown", [True, None, 1, "no", 0, ""], ids=repr)
def test_a_closed_emitter_with_an_unknown_underlying_is_unknown(unknown: object) -> None:
    """Negative: VT folds an unknown into "not active"; the opening is then not known to be closed,
    and only ``False`` for "unknown underlyings" says it is."""
    assert reading_of(device_active=False, underlyings_unknown=unknown).given.opening is None


@pytest.mark.parametrize("active", [None, "on", 1, 0, "True", [True], 1.0], ids=repr)
def test_a_wrong_device_state_is_an_unknown_opening(active: object) -> None:
    """Negative: only ``True`` and ``False`` are VT's verdict."""
    assert reading_of(device_active=active, underlyings_unknown=False).given.opening is None


@pytest.mark.parametrize("mode", ["off", "sleep", "cool"])
@pytest.mark.parametrize("reason", [None, "hvac_off_central_mode", SAFETY_OFF_REASON], ids=repr)
def test_a_zone_vt_has_not_started_yet_has_no_known_opening(mode: str, reason: object) -> None:
    """VT shows a thermostat it has not started as off, without a temperature, its emitter "not
    active": that is no report of a shut valve."""
    waiting = reading_of(mode=mode, off_reason=reason, current_c=None).given
    assert waiting.opening is None
    assert waiting.fresh is False
    assert waiting.heating_allowed is False
    # once it has a temperature the zone is known off, and its shut valve too
    assert reading_of(mode=mode, off_reason=reason).given.opening is False
    # an emitter reported active is believed even then
    active = reading_of(mode=mode, off_reason=reason, current_c=None, device_active=True)
    assert active.given.opening is True


@pytest.mark.parametrize(
    "changes",
    [
        {"mode": "heat"},
        {"mode": None},
        {"mode": "off", "off_reason": WINDOW_OFF_REASON, "requested_mode": "heat"},
    ],
    ids=repr,
)
def test_only_a_zone_that_is_off_is_taken_for_one_not_started(changes: dict[str, Any]) -> None:
    assert reading_of(current_c=None, **changes).given.opening is False


# --- read: the cycle ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("cycle", "expected"),
    [(10, 600.0), (5, 300.0), (1, 60.0), (1000, 60000.0), (7.5, 450.0), (0, 0.0)],
)
def test_the_cycle_is_in_seconds(cycle: float, expected: float) -> None:
    assert reading_of(cycle_min=cycle).given.cycle_s == expected


@pytest.mark.parametrize(
    "cycle", [True, False, "10", None, math.nan, math.inf, -math.inf, [10], 10**400], ids=repr
)
def test_a_wrong_cycle_is_unknown(cycle: object) -> None:
    """Negative: a bool, text, NaN, infinity, nothing — no cycle."""
    result = reading_of(cycle_min=cycle)
    assert result.given.cycle_s is None
    assert result.given.fresh is True


def test_a_cycle_out_of_vts_range_is_passed_on_for_the_core_to_reject() -> None:
    # plan §6.2 step 7: "cycle_min × 60 when a finite number (not bool)": no range check here.
    assert reading_of(cycle_min=0).given.cycle_s == 0.0
    assert reading_of(cycle_min=-5).given.cycle_s == -300.0
    assert reading_of(cycle_min=2000).given.cycle_s == 120000.0


# --- control level: the core's answers to what the reading gives ---------------------------------

type House = Callable[[float], list[ZoneRaw]]


def _run(
    zones: list[ZoneRaw] | House, seconds: float, way: Way = Way.TEMPERATURE, tick: float = 30.0
) -> list[tuple[float, Decision]]:
    """The zones through the core, every ``tick`` seconds, with the plan's default values, all in
    one way of calling. VT has taken every "no heat", and its boiler runs once a "heat" has stood
    for the valve's time."""
    states: dict[str, ZoneState] = {}
    house = HouseState()
    heat_since: float | None = None
    answers: list[tuple[float, Decision]] = []
    now = 0.0
    while now <= seconds:
        calls = {}
        for index, zone in enumerate(zones(now) if callable(zones) else zones):
            name = f"z{index}"
            result = step_zone(states.get(name, ZoneState()), read(zone).given, ZoneParams(), now)
            states[name] = result.state
            settings = ZoneSettings(way=way)
            calls[name] = ZoneCall(result, settings, has_percent=zone.has_prop is not False)
        burning = heat_since is not None and now - heat_since >= ZoneParams().opening_s
        decision = decide(house, HouseInput(calls, burning, off_taken=True), HouseParams(), now)
        house = decision.state
        if decision.outcome is not Outcome.HEAT:
            heat_since = None
        elif heat_since is None:
            heat_since = now
        answers.append((now, decision))
        now += tick
    return answers


def _asking(**changes: Any) -> ZoneRaw:
    """A zone 1.5 K short that asks for everything (the demand is full) and is open."""
    return raw(**{"on_percent": 1.0, "device_active": True, "hvac_action": "heating"} | changes)


OFF = {"mode": "off", "requested_mode": "off"}
WINDOW = {"mode": "off", "off_reason": WINDOW_OFF_REASON}
NOTHING_KNOWN = dict.fromkeys(
    (
        "heating_allowed",
        "window_open",
        "fresh",
        "demand",
        "opening",
        "wanted",
        "cooling",
    )
)
IN_USE = {
    "heating_allowed": True,
    "window_open": False,
    "fresh": True,
    "demand": 1.0,
    "opening": True,
    "wanted": True,
    "cooling": False,
}

VT_STATES = {
    # what VT holds: (what it changes of an open valve asked for 100 % in a room 1.5 K short,
    #                 what is read otherwise than of that zone,
    #                 whether it heats by temperature, whether by per cent)
    "heating": ({}, {}, True, True),
    "off by the user": (OFF, {"heating_allowed": False}, False, False),
    "off by the central mode": (
        OFF | {"off_reason": "hvac_off_central_mode"},
        {"heating_allowed": False},
        False,
        False,
    ),
    "off by the auto stop": (
        {"mode": "off", "off_reason": "hvac_off_auto_start_stop"},
        {"heating_allowed": False},
        False,
        False,
    ),
    "cool": ({"mode": "cool"}, {"heating_allowed": False}, False, False),
    "dry": ({"mode": "dry"}, {"heating_allowed": False}, False, False),
    "fan only": ({"mode": "fan_only"}, {"heating_allowed": False}, False, False),
    "asleep, its valve left open": ({"mode": "sleep"}, {"heating_allowed": False}, False, False),
    "window, turned off": (WINDOW, {"window_open": True}, False, False),
    "window, eco: a lower setpoint": (
        {"target_c": 17.0, "on_percent": 0.0},
        {"demand": 0.0, "wanted": False},
        False,
        False,
    ),
    "frost protection, room warmer": (
        {"target_c": 7.0, "on_percent": 0.0},
        {"demand": 0.0, "wanted": False},
        False,
        False,
    ),
    "frost protection, room colder": ({"current_c": 5.0, "target_c": 7.0}, {}, True, True),
    "cooling in auto": (
        {"mode": "auto", "hvac_action": "cooling"},
        {"cooling": True},
        False,
        False,
    ),
    "an algorithm without a percentage yet": (
        {"on_percent": None},
        {"demand": None, "wanted": None},
        False,
        False,
    ),
    "no algorithm, heating": ({"has_prop": False}, {"demand": None}, True, False),
    "no algorithm, heating up": (
        {"has_prop": False, "hvac_action": "preheating"},
        {"demand": None},
        True,
        False,
    ),
    "no algorithm, its fan on": (
        {"has_prop": False, "hvac_action": "fan"},
        {"demand": None, "wanted": False},
        False,
        False,
    ),
    "a silent thermometer": ({"temperature_age_s": LIMIT + 1}, {"fresh": False}, False, False),
    "no temperature": ({"current_c": None}, {"fresh": False}, False, False),
    "safety for a silent outdoor sensor": (
        {"off_reason": SAFETY_OFF_REASON, "on_percent": 0.1},
        {"demand": 0.1},
        True,
        False,
    ),
    "safety with 0 per cent": (
        {"mode": "off", "off_reason": SAFETY_OFF_REASON, "on_percent": 0.0},
        {"heating_allowed": False, "demand": 0.0, "wanted": False},
        False,
        False,
    ),
    "not started yet": (
        OFF | {"current_c": None, "device_active": False, "on_percent": None, "hvac_action": None},
        {
            "heating_allowed": False,
            "fresh": False,
            "demand": None,
            "opening": None,
            "wanted": None,
        },
        False,
        False,
    ),
    "an unknown mode": (
        {"mode": None},
        {"heating_allowed": None, "window_open": None, "fresh": None},
        False,
        False,
    ),
    "not linked": ({"linked": False}, NOTHING_KNOWN, False, False),
    "a read error": ({"read_error": True}, NOTHING_KNOWN, False, False),
}
OUT_OF_USE = {
    "off by the user": Block.ZONE_OFF,
    "off by the central mode": Block.ZONE_OFF,
    "off by the auto stop": Block.ZONE_OFF,
    "cool": Block.ZONE_OFF,
    "dry": Block.ZONE_OFF,
    "fan only": Block.ZONE_OFF,
    "asleep, its valve left open": Block.ZONE_OFF,
    "window, turned off": Block.WINDOW_OPEN,
    "cooling in auto": Block.COOLING,
    "safety with 0 per cent": Block.ZONE_OFF,
}
"""The states in which a zone has no say and nothing is remembered of it; every other is in use."""


@pytest.mark.parametrize("state", VT_STATES)
def test_each_state_of_vt(state: str) -> None:
    """What each state VT knows is read as, and what the rule makes of it in either way."""
    changes, differs, by_temperature, by_percent = VT_STATES[state]
    zone = _asking(**changes)
    given = read(zone).given
    assert {name: getattr(given, name) for name in IN_USE} == IN_USE | differs
    result = step_zone(ZoneState(), given, ZoneParams(), 0.0)
    out_of_use = {Block.ZONE_OFF, Block.WINDOW_OPEN, Block.COOLING}
    if state in OUT_OF_USE:
        assert result.blocked is OUT_OF_USE[state]
        assert result.state == ZoneState()
    else:
        assert result.blocked not in out_of_use
    for way, heats in ((Way.TEMPERATURE, by_temperature), (Way.PERCENT, by_percent)):
        outcomes = {decision.outcome for _, decision in _run([zone], 3600.0, way)}
        assert outcomes == {Outcome.HEAT if heats else Outcome.IDLE}


@pytest.mark.parametrize("way", Way)
def test_a_healthy_asking_zone_makes_heat_at_once_with_its_valve_open(way: Way) -> None:
    """G (D-2): no gate, no waiting for a cycle: the first reading with the valve open counts at
    once, so the plugin says heat at the very first step and keeps saying it."""
    answers = _run([_asking()], 1200.0, way)
    assert answers
    assert all(d.outcome is Outcome.HEAT and d.reason is HouseReason.ALONE for _, d in answers)


@pytest.mark.parametrize("way", Way)
def test_an_asking_zone_with_a_closed_first_valve_heats_from_its_first_open_report(
    way: Way,
) -> None:
    """The valve opens at 120 s: "heat" from that report on. The time the valve still needs is
    VT's to wait, before it switches the boiler on; the plugin does not count it again."""
    answers = _run(lambda now: [_asking(device_active=now >= 120.0)], 720.0, way)
    for now, decision in answers:
        if now < 120.0:
            assert decision.outcome is Outcome.IDLE
            assert decision.reason is HouseReason.NOT_OPEN
        else:
            assert decision.outcome is Outcome.HEAT
            assert decision.reason is HouseReason.ALONE


@pytest.mark.parametrize("way", Way)
@pytest.mark.parametrize("age", [LIMIT + 1, 10 * HOUR, None, math.nan, "60", True], ids=repr)
def test_a_stale_zone_never_asks(age: object, way: Way) -> None:
    """Negative: a temperature too old, or with no usable timestamp: the zone is unsure, and starts
    nothing, ever. The only zone of the house: all are silent, and that is "no heat"."""
    zone = _asking(temperature_age_s=age, current_c=15.0, target_c=21.0)
    given = read(zone).given
    assert given.fresh is False
    state = ZoneState()
    for tick in range(0, 7200, 30):
        result = step_zone(state, given, ZoneParams(), float(tick))
        state = result.state
        assert result.unsure is True
        assert result.shortage_k is None
    for _, decision in _run([zone], 7200.0, way):
        assert decision.outcome is Outcome.IDLE  # G: no data is "no heat", not "VT decides"
        assert decision.reason is HouseReason.ALL_SILENT


@pytest.mark.parametrize("way", Way)
@pytest.mark.parametrize(
    ("changes", "reason", "shown"),
    [
        ({"mode": None}, HouseReason.NO_ZONE_DATA, HouseReason.OPENING_UNKNOWN),
        ({"mode": "unavailable"}, HouseReason.NO_ZONE_DATA, HouseReason.OPENING_UNKNOWN),
        ({"read_error": True}, HouseReason.NO_ZONE_DATA, HouseReason.NO_ZONE_DATA),
        ({"linked": False}, HouseReason.NO_ZONE_DATA, HouseReason.NO_ZONE_DATA),
        ({"current_c": None}, HouseReason.ALL_SILENT, HouseReason.ALL_SILENT),
        ({"temperature_age_s": None}, HouseReason.ALL_SILENT, HouseReason.ALL_SILENT),
    ],
    ids=repr,
)
def test_a_zone_that_cannot_be_judged_is_never_a_call(
    changes: dict[str, Any], reason: HouseReason, shown: HouseReason, way: Way
) -> None:
    """Negative: unknown, not ready, unread, unlinked: full demand, cold zone — still no "heat":
    the house, with nothing else to read, says "no heat" from the first step, and names what is
    missing. A zone without a temperature counts as a silent one after two minutes. By
    temperature (``shown``) the shortage is still read while the mode is unknown: what is missing
    then is the opening."""
    zone = replace(_asking(current_c=10.0, target_c=21.0), **changes)
    for now, decision in _run([zone], 7200.0, way):
        assert decision.outcome is Outcome.IDLE
        if now >= 120.0:
            assert decision.reason is (shown if way is Way.TEMPERATURE else reason)


@pytest.mark.parametrize("way", Way)
@pytest.mark.parametrize(
    ("changes", "role"),
    [({"linked": False}, Role.UNREADABLE), ({"current_c": None}, Role.UNSURE)],
    ids=repr,
)
def test_an_unlinked_or_not_ready_zone_holds_nobody_back(
    changes: dict[str, Any], role: Role, way: Way
) -> None:
    """G: one silent zone beside a healthy asking one changes nothing — the house says heat from the
    first step to the last."""
    answers = _run([_asking(), raw(**changes)], 3 * 3600.0, way)
    assert answers
    for now, decision in answers:
        assert decision.outcome is Outcome.HEAT
        assert decision.reason is HouseReason.ALONE
        assert decision.zones["z0"].role is Role.CALLS
        if now >= 120.0:
            assert decision.zones["z1"].role is role


def test_a_lone_unlinked_zone_is_no_heat() -> None:
    for _, decision in _run([ZoneRaw()], 3600.0):
        assert decision.outcome is Outcome.IDLE
        assert decision.reason is HouseReason.NO_ZONE_DATA


@pytest.mark.parametrize("way", Way)
def test_a_zone_linked_later_counts_from_its_first_reading(way: Way) -> None:
    """VT was reloaded and the zone's link came back after 30 minutes: with its valve open it counts
    at once, and the other zone's heat never waited for it."""
    answers = _run(lambda now: [_asking(), _asking(linked=now >= 1800.0)], 7200.0, way)
    for now, decision in answers:
        assert decision.outcome is Outcome.HEAT
        expected = Role.CALLS if now >= 1800.0 else Role.UNREADABLE
        assert decision.zones["z1"].role is expected


def test_an_off_zone_with_an_old_temperature_is_known_and_idle_at_once() -> None:
    """C §13: its temperature is of no concern while it is off; G: nothing to wait for either."""
    zone = raw(mode="off", off_reason="hvac_off_central_mode", temperature_age_s=10 * HOUR)
    answers = _run([zone], 1200.0)
    assert answers
    for _, decision in answers:
        assert decision.outcome is Outcome.IDLE
        assert decision.reason is HouseReason.NOTHING


@pytest.mark.parametrize("way", Way)
def test_an_off_zone_with_no_room_temperature_is_no_heat(way: Way) -> None:
    zone = _asking(mode="off", off_reason="hvac_off_central_mode", current_c=None)
    for _, decision in _run([zone], 7200.0, way):
        assert decision.outcome is Outcome.IDLE


def test_a_window_open_zone_is_blocked_by_its_window() -> None:
    zone = _asking(mode="off", off_reason=WINDOW_OFF_REASON)
    given = read(zone).given
    result = step_zone(ZoneState(), given, ZoneParams(), 0.0)
    assert result.blocked is Block.WINDOW_OPEN
    assert result.counts is False
    answers = _run([zone], 1200.0)
    assert answers[-1][1].outcome is Outcome.IDLE


@pytest.mark.parametrize("way", Way)
def test_a_window_open_zone_is_idle_though_its_temperature_is_old(way: Way) -> None:
    zone = _asking(mode="off", off_reason=WINDOW_OFF_REASON, temperature_age_s=10 * HOUR)
    answers = _run([zone], 1200.0, way)
    assert all(decision.outcome is Outcome.IDLE for _, decision in answers)
    assert all(decision.reason is HouseReason.NOTHING for _, decision in answers)


@pytest.mark.parametrize("way", Way)
def test_a_zone_in_vts_safety_with_the_heat_mode_asks_by_its_own_demand(way: Way) -> None:
    """G §4.8: VT's safety mode keeps "heat" at a small default opening, and the plugin does not
    look for it: with a fresh room clock the zone is known and asks as its room and its demand say
    — a small default opening in a room that is nearly warm does not."""
    cold = _asking(off_reason=SAFETY_OFF_REASON, current_c=10.0, target_c=21.0)
    assert read(cold).given.heating_allowed is True
    heat = _run([cold], 600.0, way)
    assert all(d.outcome is Outcome.HEAT for _, d in heat)
    small = replace(cold, on_percent=0.1, current_c=20.95)
    quiet = _run([small], 3600.0, way)
    assert all(d.outcome is Outcome.IDLE for _, d in quiet)
    assert all(d.reason is HouseReason.BELOW_LIMIT for _, d in quiet)


def test_an_old_outdoor_clock_does_not_make_a_zone_unknown() -> None:
    """G §4.8: there is no outdoor input; VT's safety mode for an old outdoor temperature runs the
    emitter at its small opening and the zone asks by its own demand (here a full one)."""
    zone = _asking(off_reason=SAFETY_OFF_REASON, current_c=19.0)
    result = read(zone)
    assert result.problem is None
    assert result.given.fresh is True
    assert _run([zone], 600.0)[-1][1].outcome is Outcome.HEAT


def test_an_off_zone_with_an_unknown_underlying_is_known_off_and_never_heats() -> None:
    """VT says "not active" while an underlying is unknown, so the opening is unknown: for an off
    zone that changes nothing — it is known off and asks nothing."""
    zone = raw(
        mode="off",
        off_reason="hvac_off_central_mode",
        device_active=False,
        underlyings_unknown=True,
    )
    result = read(zone)
    assert result.given.opening is None
    assert result.problem is None
    answers = _run([zone], 2 * 3600.0)
    assert len(answers) == 241
    for _, decision in answers:
        assert decision.outcome is Outcome.IDLE
        assert decision.reason is HouseReason.NOTHING


def test_an_off_zone_with_an_unknown_opening_holds_nobody_back() -> None:
    """Beside an asking zone with its valve open, which heats from the first step."""
    unknown_off = raw(
        mode="off",
        off_reason="hvac_off_central_mode",
        device_active=False,
        underlyings_unknown=True,
    )
    for _, decision in _run([_asking(), unknown_off], 2 * 3600.0):
        assert decision.outcome is Outcome.HEAT
        assert decision.reason is HouseReason.ALONE


# --- control level: the heating modes (plan §16.1) -----------------------------------------------


@pytest.mark.parametrize("way", Way)
@pytest.mark.parametrize("mode", HEATING)
def test_a_cold_zone_in_a_heating_mode_with_its_valve_open_heats(mode: str, way: Way) -> None:
    """A thermostat in ``auto`` or ``heat_cool`` that VT counts when active is read as heating: the
    boiler is told to heat, as for ``heat``."""
    zone = _asking(mode=mode, requested_mode=mode, current_c=18.0)
    answers = _run([zone], 600.0, way)
    assert all(d.outcome is Outcome.HEAT and d.reason is HouseReason.ALONE for _, d in answers)


@pytest.mark.parametrize("way", Way)
@pytest.mark.parametrize("mode", ["auto", "heat_cool"])
def test_a_zone_in_a_heating_mode_at_its_setpoint_asks_nothing(mode: str, way: Way) -> None:
    """A warm room asked for nothing, its emitter still active: no call, no heat."""
    zone = raw(mode=mode, requested_mode=mode, on_percent=0.0, device_active=True, current_c=22.0)
    for _, decision in _run([zone], 1800.0, way):
        assert decision.outcome is Outcome.IDLE
        assert decision.reason is HouseReason.NOTHING


@pytest.mark.parametrize("way", Way)
@pytest.mark.parametrize("mode", ["auto", "heat_cool"])
def test_a_zone_that_cools_never_heats_however_much_it_asks(mode: str, way: Way) -> None:
    """Negative: the percentage of a zone that cools is cooling power; mixed-up temperatures do not
    make it a cold room either."""
    zone = _asking(mode=mode, requested_mode=mode, hvac_action="cooling", current_c=15.0)
    for _, decision in _run([zone], 1800.0, way):
        assert decision.outcome is Outcome.IDLE
        assert decision.reason is HouseReason.NOTHING


@pytest.mark.parametrize("way", Way)
@pytest.mark.parametrize("mode", ["auto", "heat_cool"])
@pytest.mark.parametrize("age", [LIMIT + 1, 10 * HOUR, None, math.nan], ids=repr)
def test_a_stale_zone_in_a_heating_mode_never_asks(mode: str, age: object, way: Way) -> None:
    """Negative: old or missing data in ``auto`` or ``heat_cool`` is no heat, as in ``heat``."""
    zone = _asking(mode=mode, requested_mode=mode, temperature_age_s=age, current_c=15.0)
    given = read(zone).given
    assert given.fresh is False
    for _, decision in _run([zone], 3600.0, way):
        assert decision.outcome is Outcome.IDLE
        assert decision.reason is HouseReason.ALL_SILENT


@pytest.mark.parametrize("way", Way)
@pytest.mark.parametrize("mode", ["cool", "dry", "fan_only", "sleep"])
def test_a_zone_in_another_mode_never_heats(mode: str, way: Way) -> None:
    """Negative: only the heating modes let a cold zone ask."""
    zone = _asking(mode=mode, requested_mode=mode, current_c=15.0)
    for _, decision in _run([zone], 1800.0, way):
        assert decision.outcome is Outcome.IDLE


@pytest.mark.parametrize("requested", HEATING)
def test_a_window_open_zone_requested_in_a_heating_mode_asks_nothing(requested: str) -> None:
    zone = _asking(mode="off", off_reason=WINDOW_OFF_REASON, requested_mode=requested)
    result = step_zone(ZoneState(), read(zone).given, ZoneParams(), 0.0)
    assert result.blocked is Block.WINDOW_OPEN
    for _, decision in _run([zone], 1800.0):
        assert decision.outcome is Outcome.IDLE
