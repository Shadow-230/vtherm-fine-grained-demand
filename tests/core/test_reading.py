"""How a zone's raw reading becomes the core's input: modes, window, safety, freshness, demand,
opening, power.

Written from plan-0.1 item E1 (§5, §6.1, §6.2, §8.1), not from the code. A pure function: what
``zones.py`` read goes in (``ZoneRaw``, every field an ``object``), the core's ``ZoneInput`` and the
problem the zone gets come out. Unknown is never a request: wrong, missing or contradictory input
makes the zone unknown or blocked, never "heat". The values are drafts until the owner's test
session (P6).
"""

from __future__ import annotations

import math
from dataclasses import FrozenInstanceError, fields, replace
from typing import Any

import pytest

from custom_components.vtherm_fine_grained_demand.core.house import (
    Decision,
    HouseInput,
    HouseReason,
    HouseState,
    Outcome,
    call_of,
    decide,
)
from custom_components.vtherm_fine_grained_demand.core.params import (
    HouseParams,
    ReadingParams,
    ZoneParams,
)
from custom_components.vtherm_fine_grained_demand.core.reading import (
    HEAT,
    KILOWATT_UNITS,
    SAFETY_OFF_REASON,
    SAFETY_ON,
    SAFETY_PRESET,
    UNKNOWN_MODES,
    WINDOW_OFF_REASON,
    Problem,
    ZoneRaw,
    ZoneReading,
    mode_of,
    power_of,
    read,
    stale_limit,
)
from custom_components.vtherm_fine_grained_demand.core.zone import (
    Block,
    Reason,
    ZoneInput,
    ZoneState,
    step_zone,
)

PARAMS = ReadingParams()
LIMIT = 3600.0
"""The base zone's stale limit: VT's own safety delay, 60 min."""
HOUR = 3600.0

BASE = ZoneRaw(
    linked=True,
    read_error=False,
    ready=True,
    mode="heat",
    requested_mode="heat",
    off_reason=None,
    safety_state=None,
    preset=None,
    has_prop=True,
    on_percent=0.4,
    current_c=19.5,
    target_c=21.0,
    temperature_age_s=60.0,
    sensor_unavailable=False,
    cycle_min=10,
    device_active=False,
    underlyings_unknown=False,
    device_power=None,
    power_unit=None,
    safety_delay_min=60,
)
"""A well-formed heating zone: ready, heat, proportional at 40 %, 19.5 °C for 21 °C, its sensor
reported a minute ago, a 10-minute cycle, its emitter closed and every underlying known."""
BASE_INPUT = ZoneInput(True, False, True, 0.4, 19.5, 21.0, False, 600.0)
UNKNOWN = ZoneInput(None, None, None, None, None, None, None, None)
"""What a zone that cannot be read gives the core: every field unknown."""


def raw(**changes: Any) -> ZoneRaw:
    return replace(BASE, **changes)


def given_of(**changes: Any) -> ZoneInput:
    """The base input with some fields changed."""
    return replace(BASE_INPUT, **changes)


def reading_of(**changes: Any) -> ZoneReading:
    return read(raw(**changes), PARAMS)


# --- the module's constants and types ------------------------------------------------------------


def test_the_constants_are_the_plans() -> None:
    assert WINDOW_OFF_REASON == "hvac_off_window_detection"
    assert SAFETY_OFF_REASON == "hvac_off_safety_detection"
    assert SAFETY_ON == "on"
    assert SAFETY_PRESET == "safety"
    assert HEAT == "heat"
    assert frozenset({"kw", "kW"}) == KILOWATT_UNITS
    assert frozenset({"", "unknown", "unavailable", "none"}) == UNKNOWN_MODES


def test_the_problems_are_the_plans_in_the_plans_order() -> None:
    """The first that holds is named, so the order matters."""
    assert [problem.value for problem in Problem] == [
        "unlinked",
        "read_error",
        "bad_params",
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
        "ready",
        "mode",
        "requested_mode",
        "off_reason",
        "safety_state",
        "preset",
        "has_prop",
        "on_percent",
        "current_c",
        "target_c",
        "temperature_age_s",
        "sensor_unavailable",
        "cycle_min",
        "device_active",
        "underlyings_unknown",
        "device_power",
        "power_unit",
        "safety_delay_min",
    ]
    for f in fields(ZoneRaw)[2:]:
        assert getattr(zero, f.name) is None


def test_the_reading_is_frozen() -> None:
    result = reading_of()
    with pytest.raises(FrozenInstanceError):
        result.problem = Problem.STALE  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        BASE.mode = "off"  # type: ignore[misc]
    assert [f.name for f in fields(ZoneReading)] == [
        "given",
        "power_w",
        "problem",
        "stale_limit_s",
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


# --- stale_limit --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("safety", "expected"),
    [
        (60, 3600.0),
        (60.0, 3600.0),
        (1, 60.0),
        (1.5, 90.0),
        (30, 1800.0),
        (119, 7140.0),
        (120, 7200.0),
        (1440, 7200.0),
        (1440.0, 7200.0),
    ],
)
def test_the_limit_is_vts_own_safety_delay_capped(safety: object, expected: float) -> None:
    """VT's safety delay in minutes × 60, never above ``stale_max_s``; even below the default."""
    assert stale_limit(10, safety, PARAMS) == expected
    assert stale_limit(None, safety, PARAMS) == expected


@pytest.mark.parametrize(
    "safety",
    [0, 0.99, 1441, 1440.001, -5, math.nan, math.inf, -math.inf, True, False, "60", None, [60]],
    ids=repr,
)
def test_a_wrong_safety_delay_falls_back_to_the_cycle_rule(safety: object) -> None:
    """Negative: out of range, NaN, infinity, a bool, text, nothing — VT's delay is not used."""
    assert stale_limit(10, safety, PARAMS) == 3600.0
    assert stale_limit(50, safety, PARAMS) == 6000.0
    assert stale_limit(None, safety, PARAMS) == 3600.0


def test_a_whole_number_too_large_for_a_float_is_not_a_safety_delay() -> None:
    assert stale_limit(50, 10**400, PARAMS) == 6000.0
    assert stale_limit(50, -(10**400), PARAMS) == 6000.0


@pytest.mark.parametrize(
    ("cycle", "expected"),
    [
        (1, 3600.0),
        (5, 3600.0),
        (10, 3600.0),
        (30, 3600.0),
        (31, 3720.0),
        (50, 6000.0),
        (50.0, 6000.0),
        (59, 7080.0),
        (60, 7200.0),
        (100, 7200.0),
        (1000, 7200.0),
    ],
)
def test_without_vts_delay_the_limit_is_two_cycles_at_least_an_hour_at_most_two(
    cycle: object, expected: float
) -> None:
    assert stale_limit(cycle, None, PARAMS) == expected


@pytest.mark.parametrize(
    "cycle",
    [0, 0.5, 1001, 1000.001, -10, math.nan, math.inf, -math.inf, True, False, "10", None, [10]],
    ids=repr,
)
def test_a_wrong_cycle_gives_the_default(cycle: object) -> None:
    """Negative: without VT's delay and without a usable cycle: ``stale_default_s``."""
    assert stale_limit(cycle, None, PARAMS) == 3600.0


def test_a_whole_number_too_large_for_a_float_is_not_a_cycle() -> None:
    assert stale_limit(10**400, None, PARAMS) == 3600.0


def test_a_valid_safety_delay_beats_the_cycle() -> None:
    assert stale_limit(100, 5, PARAMS) == 300.0
    assert stale_limit(1, 90, PARAMS) == 5400.0


def test_the_limit_follows_the_params() -> None:
    params = ReadingParams(stale_cycles=4.0, stale_default_s=600.0, stale_max_s=86400.0)
    assert stale_limit(None, None, params) == 600.0
    assert stale_limit(5, None, params) == 1200.0
    assert stale_limit(100, None, params) == 24000.0
    assert stale_limit(100, 1440, params) == 86400.0
    capped = ReadingParams(stale_cycles=10.0, stale_default_s=300.0, stale_max_s=600.0)
    assert stale_limit(50, None, capped) == 600.0
    assert stale_limit(5, 1, capped) == 60.0


@pytest.mark.parametrize(
    "params",
    [
        ReadingParams(stale_cycles=0.5),
        ReadingParams(stale_cycles=math.nan),
        ReadingParams(stale_default_s=100.0),
        ReadingParams(stale_default_s=7200.0, stale_max_s=3600.0),
        ReadingParams(stale_max_s=-math.inf),
        ReadingParams(stale_max_s=True),  # type: ignore[arg-type]
        ReadingParams(stale_cycles="2"),  # type: ignore[arg-type]
        ReadingParams(stale_default_s=None),  # type: ignore[arg-type]
    ],
    ids=repr,
)
def test_a_wrong_params_gives_no_limit(params: ReadingParams) -> None:
    """Negative: the limit is None — never a made-up one."""
    assert stale_limit(10, 60, params) is None
    assert stale_limit(None, None, params) is None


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


def test_kilowatts_that_overflow_count_for_nothing_at_the_house() -> None:
    """Negative: a huge power in kW (watts beyond a float) is never counted by the house, whatever
    the reading makes of it (an unknown or an infinite number): the sum stays finite."""
    watts = power_of(1e308, "kw")
    zone = step_zone(ZoneState(), reading_of(on_percent=1.0).given, ZoneParams(), 0.0)
    call = call_of(zone, 1.0, watts)
    decision = decide(HouseState(started=True), HouseInput([call], True), HouseParams(), 0.0)
    assert math.isfinite(decision.power_w)


# --- read: the base ----------------------------------------------------------------------------


def test_a_well_formed_heating_zone_is_known_and_asks_nothing_unusual() -> None:
    result = reading_of()
    assert result.given == BASE_INPUT
    assert result.problem is None
    assert result.stale_limit_s == LIMIT
    assert result.power_w is None


def test_the_input_is_the_cores_zone_input() -> None:
    assert isinstance(reading_of().given, ZoneInput)


def test_power_is_read_with_the_zone() -> None:
    assert reading_of(device_power=1.5, power_unit="kW").power_w == pytest.approx(1500.0)
    assert reading_of(device_power=800, power_unit="w").power_w == 800.0
    assert reading_of(device_power="800", power_unit="w").power_w is None
    assert reading_of(device_power=-800, power_unit="w").power_w is None
    assert reading_of(device_power=math.nan, power_unit="w").power_w is None


# --- read: not linked, a read error, wrong params ------------------------------------------------


def test_a_zone_without_a_link_is_unknown_and_named() -> None:
    result = read(replace(BASE, linked=False), PARAMS)
    assert result.given == UNKNOWN
    assert result.problem is Problem.UNLINKED
    assert result.power_w is None
    assert result.stale_limit_s is None


def test_a_zone_with_nothing_read_is_unlinked() -> None:
    result = read(ZoneRaw(), PARAMS)
    assert result.given == UNKNOWN
    assert result.problem is Problem.UNLINKED


@pytest.mark.parametrize("linked", [None, 1, "yes", "True", [True], 1.0], ids=repr)
def test_only_true_is_linked(linked: object) -> None:
    """Negative: anything but ``True`` is not a link."""
    result = read(raw(linked=linked, device_power=1000, power_unit="w"), PARAMS)
    assert result.given == UNKNOWN
    assert result.problem is Problem.UNLINKED
    assert result.power_w is None


def test_a_read_error_makes_the_whole_zone_unknown() -> None:
    result = read(raw(read_error=True, device_power=1000, power_unit="w"), PARAMS)
    assert result.given == UNKNOWN
    assert result.problem is Problem.READ_ERROR
    assert result.power_w is None
    assert result.stale_limit_s is None


def test_unlinked_comes_before_a_read_error_and_wrong_params() -> None:
    bad = ReadingParams(stale_cycles=math.nan)
    assert read(raw(linked=False, read_error=True), bad).problem is Problem.UNLINKED
    assert read(raw(read_error=True), bad).problem is Problem.READ_ERROR


@pytest.mark.parametrize(
    "params",
    [
        ReadingParams(stale_cycles=math.nan),
        ReadingParams(stale_default_s=0.0),
        ReadingParams(stale_max_s=math.inf),
        ReadingParams(stale_default_s=7200.0, stale_max_s=600.0),
        ReadingParams(stale_cycles=True),  # type: ignore[arg-type]
    ],
    ids=repr,
)
def test_wrong_params_make_every_zone_unknown_even_an_off_one(params: ReadingParams) -> None:
    """Negative: wrong settings never decide; an off zone is no exception."""
    for zone in (BASE, raw(mode="off", off_reason="hvac_off_central_mode"), raw(device_power=5)):
        result = read(zone, params)
        assert result.given == UNKNOWN
        assert result.problem is Problem.BAD_PARAMS
        assert result.power_w is None
        assert result.stale_limit_s is None


# --- read: ready --------------------------------------------------------------------------------


@pytest.mark.parametrize("ready", [False, None, "true", "True", 1, 1.0, [True], "ready"], ids=repr)
def test_a_zone_is_not_fresh_before_vt_says_ready(ready: object) -> None:
    """Negative: only ``True`` is ready — not text, not 1, not missing."""
    result = reading_of(ready=ready)
    assert result.given == given_of(fresh=False)
    assert result.problem is Problem.NOT_READY
    assert result.stale_limit_s is None


@pytest.mark.parametrize("ready", [False, None, "true", 1], ids=repr)
@pytest.mark.parametrize(
    "mode_changes",
    [
        {"mode": "off", "off_reason": "hvac_off_central_mode"},
        {"mode": "off", "off_reason": WINDOW_OFF_REASON},
        {"mode": "cool"},
        {"mode": None},
        {"mode": "unknown"},
        {"mode": "heat", "safety_state": "on"},
        {"mode": "off", "off_reason": SAFETY_OFF_REASON},
    ],
    ids=repr,
)
def test_an_off_or_unknown_zone_is_not_fresh_before_vt_is_ready_either(
    ready: object, mode_changes: dict[str, Any]
) -> None:
    result = reading_of(ready=ready, **mode_changes)
    assert result.given.fresh is False
    assert result.problem is Problem.NOT_READY


def test_not_ready_names_the_zones_mode_as_far_as_it_is_known() -> None:
    result = reading_of(ready=False, mode="off")
    assert result.given.heating_allowed is False
    assert result.given.window_open is False
    assert result.given.fresh is False
    result = reading_of(ready=False, mode=None)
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
    "mode", ["off", "cool", "fan_only", "sleep", "heat_cool", "auto", "dry", "OFF", " Cool "]
)
def test_any_other_known_mode_is_not_allowed_and_fresh(mode: str) -> None:
    """The user, VT's central mode, inhibition, sleep, cool: a known zone that needs no heat."""
    result = reading_of(mode=mode)
    assert result.given == given_of(heating_allowed=False, window_open=False, fresh=True)
    assert result.problem is None
    assert result.stale_limit_s is None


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
    result = reading_of(
        mode="off",
        off_reason=WINDOW_OFF_REASON,
        requested_mode="heat",
        sensor_unavailable=True,
        temperature_age_s=None,
    )
    assert result.given.fresh is True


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


@pytest.mark.parametrize("mode", ["off", "cool", "heat", "sleep"])
def test_the_safety_off_reason_makes_the_zone_unknown_in_any_mode(mode: str) -> None:
    result = reading_of(mode=mode, off_reason=SAFETY_OFF_REASON)
    assert result.given == given_of(heating_allowed=None, window_open=None, fresh=False)
    assert result.problem is Problem.SAFETY
    assert result.stale_limit_s is None


def test_the_safety_reason_with_a_requested_heat_is_still_safety_not_a_window() -> None:
    result = reading_of(mode="off", off_reason=SAFETY_OFF_REASON, requested_mode="heat")
    assert result.problem is Problem.SAFETY
    assert result.given.window_open is None


@pytest.mark.parametrize("state", ["on", " ON ", "On"], ids=repr)
def test_vts_safety_state_on_with_the_heat_mode_is_unknown(state: str) -> None:
    result = reading_of(mode="heat", safety_state=state)
    assert result.given == given_of(heating_allowed=None, window_open=None, fresh=False)
    assert result.problem is Problem.SAFETY


@pytest.mark.parametrize("preset", ["safety", "SAFETY", " Safety "], ids=repr)
def test_the_safety_preset_with_the_heat_mode_is_unknown(preset: str) -> None:
    result = reading_of(mode="heat", preset=preset)
    assert result.given == given_of(heating_allowed=None, window_open=None, fresh=False)
    assert result.problem is Problem.SAFETY


@pytest.mark.parametrize(
    "state", ["off", "unknown", "unavailable", "", "on?", None, True, 1, {}, ["on"], 0], ids=repr
)
def test_another_safety_state_is_not_safety(state: object) -> None:
    """Negative: only the text "on" is VT's safety; ``True``, 1 and a dict are not."""
    result = reading_of(mode="heat", safety_state=state)
    assert result.given == BASE_INPUT
    assert result.problem is None


@pytest.mark.parametrize(
    "preset", ["eco", "none", "comfort", "", None, 5, ["safety"], True], ids=repr
)
def test_another_preset_is_not_safety(preset: object) -> None:
    result = reading_of(mode="heat", preset=preset)
    assert result.given == BASE_INPUT
    assert result.problem is None


@pytest.mark.parametrize(
    "leftover",
    [{"safety_state": "on"}, {"preset": "safety"}, {"safety_state": "on", "preset": "safety"}],
    ids=repr,
)
def test_an_off_zone_with_a_leftover_safety_state_stays_known_off(leftover: dict[str, Any]) -> None:
    """C §13: safety counts only while the mode is heat — an off zone with a leftover state is
    known, off, fresh."""
    result = reading_of(mode="off", off_reason="hvac_off_central_mode", **leftover)
    assert result.given == given_of(heating_allowed=False, window_open=False, fresh=True)
    assert result.problem is None


@pytest.mark.parametrize(
    "leftover",
    [{"safety_state": "on"}, {"preset": "safety"}, {"safety_state": "on", "preset": "safety"}],
    ids=repr,
)
def test_a_window_zone_with_a_leftover_safety_state_stays_a_window_zone(
    leftover: dict[str, Any],
) -> None:
    result = reading_of(mode="off", off_reason=WINDOW_OFF_REASON, requested_mode="heat", **leftover)
    assert result.given == given_of(heating_allowed=True, window_open=True, fresh=True)
    assert result.problem is None


@pytest.mark.parametrize("mode", ["cool", "sleep", "fan_only"])
def test_a_leftover_safety_state_in_another_mode_is_not_safety(mode: str) -> None:
    result = reading_of(mode=mode, safety_state="on", preset="safety")
    assert result.given == given_of(heating_allowed=False, window_open=False, fresh=True)
    assert result.problem is None


def test_safety_does_not_hide_an_unknown_mode() -> None:
    """With no mode, VT's safety state cannot say more: the mode is what is unknown."""
    result = reading_of(mode=None, safety_state="on", preset="safety")
    assert result.given.heating_allowed is None
    assert result.given.fresh is None
    assert result.problem is Problem.MODE_UNKNOWN


def test_not_ready_comes_before_safety() -> None:
    result = reading_of(ready=False, mode="heat", safety_state="on")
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


def test_an_off_zone_is_fresh_though_its_sensor_is_unavailable() -> None:
    result = reading_of(
        mode="off",
        off_reason="hvac_off_central_mode",
        sensor_unavailable=True,
        temperature_age_s=None,
    )
    assert result.given.fresh is True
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


@pytest.mark.parametrize("age", [0.0, 60.0, None, LIMIT + 1])
def test_an_unavailable_sensor_is_stale_whatever_the_age(age: float | None) -> None:
    result = reading_of(sensor_unavailable=True, temperature_age_s=age)
    assert result.given.fresh is False
    assert result.problem is Problem.STALE


@pytest.mark.parametrize("flag", [False, None], ids=repr)
def test_a_sensor_not_unavailable_is_judged_by_the_age(flag: object) -> None:
    assert reading_of(sensor_unavailable=flag, temperature_age_s=60.0).problem is None
    assert reading_of(sensor_unavailable=flag, temperature_age_s=None).problem is (
        Problem.NO_TIMESTAMP
    )
    assert reading_of(sensor_unavailable=flag, temperature_age_s=LIMIT + 1).problem is Problem.STALE


@pytest.mark.parametrize("flag", [1, "true", "True", ["x"]], ids=repr)
def test_only_true_marks_the_sensor_unavailable(flag: object) -> None:
    # plan §6.2: `raw.sensor_unavailable is True`; any other value is judged by the age.
    assert reading_of(sensor_unavailable=flag, temperature_age_s=60.0).problem is None


def test_the_limit_comes_from_vts_delay_else_the_cycle() -> None:
    result = reading_of(safety_delay_min=30, temperature_age_s=1799.0)
    assert result.stale_limit_s == 1800.0
    assert result.problem is None
    result = reading_of(safety_delay_min=30, temperature_age_s=1801.0)
    assert result.problem is Problem.STALE
    result = reading_of(safety_delay_min=None, cycle_min=50, temperature_age_s=5999.0)
    assert result.stale_limit_s == 6000.0
    assert result.problem is None
    result = reading_of(safety_delay_min=None, cycle_min=50, temperature_age_s=6001.0)
    assert result.problem is Problem.STALE
    result = reading_of(safety_delay_min=None, cycle_min=None, temperature_age_s=3601.0)
    assert result.stale_limit_s == 3600.0
    assert result.problem is Problem.STALE


def test_the_limit_is_never_above_two_hours() -> None:
    result = reading_of(safety_delay_min=1440, temperature_age_s=7300.0)
    assert result.stale_limit_s == 7200.0
    assert result.problem is Problem.STALE


def test_a_wrong_safety_delay_does_not_make_a_zone_fresh_for_longer() -> None:
    """Negative: nonsense in VT's delay falls to the cycle rule, never to "no limit"."""
    for delay in (math.nan, math.inf, -1, 0, 100000, "60", True):
        result = reading_of(safety_delay_min=delay, cycle_min=10, temperature_age_s=LIMIT + 1)
        assert result.problem is Problem.STALE
        assert result.stale_limit_s == 3600.0


def test_the_age_is_judged_with_the_given_params() -> None:
    params = ReadingParams(stale_max_s=600.0, stale_default_s=300.0)
    result = read(raw(temperature_age_s=601.0), params)
    assert result.stale_limit_s == 600.0
    assert result.problem is Problem.STALE
    assert read(raw(temperature_age_s=599.0), params).problem is None


# --- read: demand ------------------------------------------------------------------------------


def test_the_demand_is_the_proportional_zones_on_percent() -> None:
    assert reading_of(on_percent=0.0).given.demand == 0.0
    assert reading_of(on_percent=1.0).given.demand == 1.0
    assert reading_of(on_percent=0.73).given.demand == 0.73


@pytest.mark.parametrize("has_prop", [False, None, 1, "True", "yes", 1.0, [True]], ids=repr)
def test_without_a_proportional_algorithm_there_is_no_demand(has_prop: object) -> None:
    """Negative: only ``True`` is a proportional zone: its on_percent, even a valid one, is not read
    otherwise."""
    result = reading_of(has_prop=has_prop, on_percent=1.0)
    assert result.given == given_of(demand=None)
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


@pytest.mark.parametrize("value", [45, -0.5, 1.5, math.nan, math.inf, "0.4", True, None], ids=repr)
def test_a_wrong_on_percent_asks_nothing_through_the_core(value: object) -> None:
    given = reading_of(on_percent=value, current_c=21.0, target_c=21.0).given
    result = step_zone(ZoneState(), given, ZoneParams(), 0.0)
    assert result.demand is None
    assert result.reason is not Reason.DEMAND
    assert result.request == 0.0


def test_a_percentage_does_not_become_a_full_request_over_time() -> None:
    given = reading_of(on_percent=45, current_c=21.0, target_c=21.0).given
    state = ZoneState()
    for tick in range(0, 7200, 30):
        result = step_zone(state, given, ZoneParams(), float(tick))
        state = result.state
        assert result.reason is not Reason.DEMAND
        assert result.request == 0.0


@pytest.mark.parametrize(
    ("current", "target"),
    [
        (math.nan, 21.0),
        (19.5, math.inf),
        ("19.5", 21.0),
        (None, 21.0),
        (19.5, None),
        (True, 21.0),
        (-300.0, 21.0),
        (19.5, 900.0),
    ],
    ids=repr,
)
def test_wrong_temperatures_are_passed_on_and_ask_nothing_through_the_core(
    current: object, target: object
) -> None:
    """Negative: the reading does not judge the temperatures; the core never makes a cold zone
    of a wrong value: with the demand low, nothing is asked."""
    result = reading_of(on_percent=0.0, current_c=current, target_c=target)
    assert result.given.current is current or (isinstance(current, float) and math.isnan(current))
    stepped = step_zone(ZoneState(), result.given, ZoneParams(), 0.0)
    assert stepped.shortfall is None
    assert stepped.request == 0.0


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


def _run(
    zones: list[ZoneRaw], seconds: float, tick: float = 30.0, allowed: object = True
) -> list[tuple[float, Decision]]:
    """The zones through the core, every ``tick`` seconds, with the plan's default values."""
    states = [ZoneState() for _ in zones]
    house = HouseState()
    answers: list[tuple[float, Decision]] = []
    now = 0.0
    while now <= seconds:
        calls = []
        for index, zone in enumerate(zones):
            zone_reading = read(zone, PARAMS)
            result = step_zone(states[index], zone_reading.given, ZoneParams(), now)
            states[index] = result.state
            calls.append(call_of(result, 1.0, zone_reading.power_w))
        decision = decide(house, HouseInput(calls, allowed), HouseParams(), now)
        house = decision.state
        answers.append((now, decision))
        now += tick
    return answers


def _asking(**changes: Any) -> ZoneRaw:
    """A zone that asks fully (the demand is full) and is open."""
    return raw(on_percent=1.0, device_active=True, **changes)


def test_a_healthy_asking_zone_makes_heat_once_it_has_settled() -> None:
    answers = _run([_asking()], 1200.0)
    before = [d for t, d in answers if t < 600.0]
    after = [d for t, d in answers if t >= 600.0]
    assert before
    assert all(d.outcome is Outcome.DEFER and d.reason is HouseReason.STARTING for d in before)
    assert all(d.outcome is Outcome.HEAT and d.reason is HouseReason.REQUESTS for d in after)


@pytest.mark.parametrize("age", [LIMIT + 1, 10 * HOUR, None, math.nan, "60", True], ids=repr)
def test_a_stale_zone_never_asks(age: object) -> None:
    """Negative: a temperature too old, or with no usable timestamp: no request, ever."""
    zone = _asking(temperature_age_s=age, current_c=15.0, target_c=21.0)
    given = read(zone, PARAMS).given
    assert given.fresh is False
    state = ZoneState()
    for tick in range(0, 7200, 30):
        result = step_zone(state, given, ZoneParams(), float(tick))
        state = result.state
        assert result.request == 0.0
        assert result.blocked is Block.STALE
    for _, decision in _run([zone], 7200.0):
        assert decision.outcome is Outcome.DEFER
        assert decision.reason is HouseReason.NO_ZONE_DATA


def test_an_unavailable_sensor_never_asks_either() -> None:
    zone = _asking(sensor_unavailable=True, temperature_age_s=0.0, current_c=15.0, target_c=21.0)
    for _, decision in _run([zone], 3600.0):
        assert decision.outcome is Outcome.DEFER
        assert decision.reason is HouseReason.NO_ZONE_DATA


@pytest.mark.parametrize(
    "changes",
    [
        {"mode": None},
        {"mode": "unavailable"},
        {"ready": False},
        {"ready": None},
        {"read_error": True},
        {"linked": False},
        {"mode": "heat", "safety_state": "on"},
        {"mode": "heat", "preset": "safety"},
        {"mode": "heat", "off_reason": SAFETY_OFF_REASON},
        {"temperature_age_s": None},
    ],
    ids=repr,
)
def test_a_zone_that_cannot_be_judged_is_never_a_request(changes: dict[str, Any]) -> None:
    """Negative: unknown, not ready, in VT's safety, unread, unlinked: full demand, cold zone —
    still no request, no "heat"."""
    zone = _asking(current_c=10.0, target_c=21.0, **changes)
    state = ZoneState()
    given = read(zone, PARAMS).given
    for tick in range(0, 7200, 30):
        result = step_zone(state, given, ZoneParams(), float(tick))
        state = result.state
        assert result.request == 0.0
    for _, decision in _run([zone], 7200.0):
        assert decision.outcome is Outcome.DEFER


@pytest.mark.parametrize("changes", [{"linked": False}, {"ready": False}], ids=repr)
def test_an_unlinked_or_not_ready_counted_zone_keeps_the_gate_closed(
    changes: dict[str, Any],
) -> None:
    """With a healthy asking zone beside it, the house stays "VT decides (starting)" for hours."""
    answers = _run([_asking(), raw(**changes)], 3 * 3600.0)
    assert answers
    for _, decision in answers:
        assert decision.outcome is Outcome.DEFER
        assert decision.reason is HouseReason.STARTING


def test_a_lone_unlinked_zone_leaves_no_zone_data() -> None:
    for _, decision in _run([ZoneRaw()], 3600.0):
        assert decision.outcome is Outcome.DEFER
        assert decision.reason is HouseReason.NO_ZONE_DATA


def test_the_gate_opens_once_the_unlinked_zone_is_linked_and_settled() -> None:
    """The same house a little later: the zone came back (VT reloaded it), the gate opens when it
    has been known for a cycle."""
    states = [ZoneState(), ZoneState()]
    house = HouseState()
    outcomes: list[tuple[float, Outcome]] = []
    for step in range(0, 241):
        now = step * 30.0
        zones = [_asking(), raw(linked=now >= 1800.0)]
        calls = []
        for index, zone in enumerate(zones):
            zone_reading = read(zone, PARAMS)
            result = step_zone(states[index], zone_reading.given, ZoneParams(), now)
            states[index] = result.state
            calls.append(call_of(result, 1.0, None))
        decision = decide(house, HouseInput(calls, True), HouseParams(), now)
        house = decision.state
        outcomes.append((now, decision.outcome))
    assert all(outcome is Outcome.DEFER for now, outcome in outcomes if now < 2400.0)
    assert outcomes[-1][1] is Outcome.HEAT


def test_an_off_zone_that_is_ready_settles_with_an_old_temperature() -> None:
    """C §13: its temperature is of no concern while it is off — else the gate never opens."""
    zone = raw(
        mode="off",
        off_reason="hvac_off_central_mode",
        temperature_age_s=10 * HOUR,
        sensor_unavailable=True,
    )
    answers = _run([zone], 1200.0)
    for now, decision in answers:
        if now < 600.0:
            assert decision.outcome is Outcome.DEFER
            assert decision.reason is HouseReason.STARTING
        else:
            assert decision.outcome is Outcome.IDLE
            assert decision.reason is HouseReason.NO_REQUESTS


def test_an_off_zone_before_vt_is_ready_keeps_the_gate_closed() -> None:
    zone = raw(mode="off", off_reason="hvac_off_central_mode", ready=False)
    for _, decision in _run([zone], 7200.0):
        assert decision.outcome is Outcome.DEFER


def test_a_window_open_zone_is_blocked_by_its_window() -> None:
    zone = _asking(mode="off", off_reason=WINDOW_OFF_REASON)
    given = read(zone, PARAMS).given
    result = step_zone(ZoneState(), given, ZoneParams(), 0.0)
    assert result.blocked is Block.WINDOW_OPEN
    assert result.request == 0.0
    answers = _run([zone], 1200.0)
    assert answers[-1][1].outcome is Outcome.IDLE


def test_a_window_open_zone_settles_though_its_temperature_is_old() -> None:
    zone = _asking(mode="off", off_reason=WINDOW_OFF_REASON, temperature_age_s=10 * HOUR)
    assert _run([zone], 1200.0)[-1][1].outcome is Outcome.IDLE


def test_a_zone_in_safety_with_the_heat_mode_never_asks() -> None:
    """VT's safety keeps "heat" with a default power: unknown, not a request."""
    zone = _asking(safety_state="on", current_c=10.0, target_c=21.0)
    given = read(zone, PARAMS).given
    assert given.heating_allowed is None
    for _, decision in _run([zone], 7200.0):
        assert decision.outcome is Outcome.DEFER


def test_an_off_zone_with_an_unknown_underlying_never_settles() -> None:
    """Pinned (plan E1-22): the zone is off, VT says "not active" while an underlying is unknown, so
    its opening is unknown; the gate stays closed for hours, "VT decides"; E3 names it."""
    zone = raw(
        mode="off",
        off_reason="hvac_off_central_mode",
        device_active=False,
        underlyings_unknown=True,
    )
    result = read(zone, PARAMS)
    assert result.given.opening is None
    assert result.problem is None
    answers = _run([zone], 2 * 3600.0)
    assert len(answers) == 241
    for _, decision in answers:
        assert decision.outcome is Outcome.DEFER
        assert decision.reason is HouseReason.STARTING


def test_a_zone_with_a_known_opening_beside_it_does_not_open_the_gate_for_it() -> None:
    """The unknown-opening off zone holds the whole house's gate, even beside an asking zone."""
    unknown_off = raw(
        mode="off",
        off_reason="hvac_off_central_mode",
        device_active=False,
        underlyings_unknown=True,
    )
    for _, decision in _run([_asking(), unknown_off], 2 * 3600.0):
        assert decision.outcome is Outcome.DEFER
        assert decision.reason is HouseReason.STARTING
