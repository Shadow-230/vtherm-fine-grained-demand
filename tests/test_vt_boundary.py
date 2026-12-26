"""VT's central state as the plugin reads it: the boiler sensor, the thresholds, the central mode.

Written from plan-0.1 item E1 (§5, §6.3, §8.2), not from the code. Home Assistant's registry and
states only: the test makes the registry entries and the states VT would. Wrong, missing or
mixed-up data is never "on" and never "heat allowed": the boiler is unknown or missing, the house's
answer is "VT decides" (None), and nothing is written, none is raised.
"""

from __future__ import annotations

import logging
import math
import sys
from dataclasses import FrozenInstanceError
from typing import Any
from unittest.mock import patch

import pytest
from homeassistant.const import MATCH_ALL
from homeassistant.core import Event, HomeAssistant, StateMachine, callback
from homeassistant.helpers import entity_registry as er

from custom_components.vtherm_fine_grained_demand import vt_boundary as boundary
from custom_components.vtherm_fine_grained_demand.vt_boundary import (
    BOILER_UNIQUE_ID,
    CENTRAL_MODE_UNIQUE_ID,
    COUNT_THRESHOLD_UNIQUE_ID,
    MODES_HEATING,
    MODES_STOPPING,
    POWER_THRESHOLD_UNIQUE_ID,
    VT_DOMAIN,
    BoilerSource,
    BoilerState,
    VtCentral,
    central_mode_entity_id,
    count_threshold_off,
    heating_allowed,
    power_threshold_off,
    read_central,
)

BOILER = "binary_sensor.test_central_boiler"
COUNT = "number.test_count_threshold"
POWER = "number.test_power_threshold"
SELECT = "select.test_central_mode"
PICKED = "binary_sensor.test_picked_boiler"
OTHER = "binary_sensor.test_other_boiler"


def register(
    hass: HomeAssistant,
    domain: str,
    unique_id: str,
    object_id: str,
    platform: str = VT_DOMAIN,
    disabled: bool = False,
) -> str:
    """Register an entity in the entity registry as an integration would; return its entity id."""
    entry = er.async_get(hass).async_get_or_create(
        domain,
        platform,
        unique_id,
        suggested_object_id=object_id,
        disabled_by=er.RegistryEntryDisabler.USER if disabled else None,
    )
    return entry.entity_id


def boiler(hass: HomeAssistant, state: str | None, **attributes: Any) -> str:
    """VT's boiler sensor, registered under its fixed unique id, with a state when one is given."""
    entity_id = register(hass, "binary_sensor", BOILER_UNIQUE_ID, "test_central_boiler")
    assert entity_id == BOILER
    if state is not None:
        hass.states.async_set(entity_id, state, attributes)
    return entity_id


def central_select(hass: HomeAssistant, state: str | None) -> str:
    entity_id = register(hass, "select", CENTRAL_MODE_UNIQUE_ID, "test_central_mode")
    assert entity_id == SELECT
    if state is not None:
        hass.states.async_set(entity_id, state)
    return entity_id


def vt_central(**changes: Any) -> VtCentral:
    """A central state with nothing known, VT loaded; for the pure house gate."""
    values: dict[str, Any] = {
        "vt_loaded": True,
        "boiler_entity_id": None,
        "boiler_source": BoilerSource.MISSING,
        "boiler": BoilerState.MISSING,
        "boiler_on": None,
        "configured": None,
        "count_threshold": None,
        "power_threshold": None,
        "central_mode": None,
        "central_mode_found": False,
    }
    values.update(changes)
    return VtCentral(**values)


# --- the constants and types -------------------------------------------------------------------


def test_the_names_are_the_plans() -> None:
    assert VT_DOMAIN == "versatile_thermostat"
    assert BOILER_UNIQUE_ID == "central_boiler_state"
    assert COUNT_THRESHOLD_UNIQUE_ID == "boiler_activation_threshold"
    assert POWER_THRESHOLD_UNIQUE_ID == "boiler_power_activation_threshold"
    assert CENTRAL_MODE_UNIQUE_ID == "central_mode"
    assert frozenset({"Auto", "Heat only", "Frost protection"}) == MODES_HEATING
    assert frozenset({"Stopped"}) == MODES_STOPPING
    assert {s.value for s in BoilerSource} == {"found", "picked", "missing"}
    assert {s.value for s in BoilerState} == {
        "on",
        "off",
        "unknown",
        "not_ready",
        "unavailable",
        "missing",
    }


# --- the boiler sensor, found by its unique id ---------------------------------------------------


@pytest.mark.parametrize(
    ("state", "expected", "on"),
    [
        ("on", BoilerState.ON, True),
        ("off", BoilerState.OFF, False),
        ("unavailable", BoilerState.UNAVAILABLE, None),
        ("unknown", BoilerState.UNKNOWN, None),
        ("heat", BoilerState.UNKNOWN, None),
        ("ON", BoilerState.UNKNOWN, None),
        ("", BoilerState.UNKNOWN, None),
        ("true", BoilerState.UNKNOWN, None),
        ("1", BoilerState.UNKNOWN, None),
    ],
    ids=repr,
)
async def test_the_boiler_state_is_read_by_its_unique_id(
    hass: HomeAssistant, state: str, expected: BoilerState, on: bool | None
) -> None:
    """Negative: only "on" and "off" are a state; anything else is unknown, never on."""
    boiler(hass, state)
    central = read_central(hass)
    assert central.boiler_entity_id == BOILER
    assert central.boiler_source is BoilerSource.FOUND
    assert central.boiler is expected
    assert central.boiler_on is on


async def test_boiler_on_is_true_only_for_on_and_false_only_for_off(hass: HomeAssistant) -> None:
    boiler(hass, "on")
    assert read_central(hass).boiler_on is True
    boiler(hass, "off")
    assert read_central(hass).boiler_on is False
    boiler(hass, "unknown")
    assert read_central(hass).boiler_on is None
    boiler(hass, "unavailable")
    assert read_central(hass).boiler_on is None


async def test_a_boiler_not_ready_is_not_on_whatever_its_state(hass: HomeAssistant) -> None:
    for state in ("on", "off"):
        boiler(hass, state, is_central_boiler_ready=False)
        central = read_central(hass)
        assert central.boiler is BoilerState.NOT_READY
        assert central.boiler_on is None


@pytest.mark.parametrize("ready", [True, None, "False", 0, 1, "no", [], {}], ids=repr)
async def test_only_a_false_ready_flag_means_not_ready(hass: HomeAssistant, ready: object) -> None:
    # plan §6.3: the attribute "is False" (the bool) → NOT_READY; anything else is ignored.
    boiler(hass, "off", is_central_boiler_ready=ready)
    central = read_central(hass)
    assert central.boiler is BoilerState.OFF
    assert central.boiler_on is False


async def test_a_ready_boiler_with_its_manager_known_is_read_by_its_state(
    hass: HomeAssistant,
) -> None:
    boiler(hass, "on", is_central_boiler_ready=True, central_boiler_manager={"is_on": True})
    assert read_central(hass).boiler is BoilerState.ON


async def test_a_manager_whose_is_on_is_unknown_makes_the_boiler_unknown(
    hass: HomeAssistant,
) -> None:
    """VT folds its unknown into "off" in the state: the manager's own attribute tells."""
    for state in ("on", "off"):
        boiler(hass, state, is_central_boiler_ready=True, central_boiler_manager={"is_on": None})
        central = read_central(hass)
        assert central.boiler is BoilerState.UNKNOWN
        assert central.boiler_on is None


async def test_a_manager_whose_is_on_is_false_leaves_off_off(hass: HomeAssistant) -> None:
    boiler(hass, "off", central_boiler_manager={"is_on": False})
    central = read_central(hass)
    assert central.boiler is BoilerState.OFF
    assert central.boiler_on is False


@pytest.mark.parametrize(
    "manager",
    [[], ["is_on", None], "is_on: None", "", 5, None, True, {"is_on": "x"}],
    ids=["list", "list_pair", "text", "empty_text", "int", "none", "true", "is_on_text"],
)
async def test_a_manager_attribute_that_is_not_a_dict_with_a_null_is_on_is_ignored(
    hass: HomeAssistant, manager: object
) -> None:
    """Negative: a list or text where a dict is expected: ignored, the state decides."""
    boiler(hass, "off", central_boiler_manager=manager)
    central = read_central(hass)
    assert central.boiler is BoilerState.OFF
    assert central.boiler_on is False


@pytest.mark.parametrize("manager", [{}, {"other": None}], ids=["empty", "other_key"])
async def test_a_manager_dict_without_an_is_on_key_is_unknown(
    hass: HomeAssistant, manager: dict[str, object]
) -> None:
    """VT publishes ``is_on`` whenever the manager is there: a dict without it is not VT's known
    format, so the state is not trusted (taken by the main session: the cautious reading)."""
    boiler(hass, "off", central_boiler_manager=manager)
    central = read_central(hass)
    assert central.boiler is BoilerState.UNKNOWN
    assert central.boiler_on is None


async def test_the_states_unavailable_and_unknown_come_before_the_attributes(
    hass: HomeAssistant,
) -> None:
    boiler(
        hass, "unavailable", is_central_boiler_ready=False, central_boiler_manager={"is_on": None}
    )
    assert read_central(hass).boiler is BoilerState.UNAVAILABLE
    boiler(hass, "unknown", is_central_boiler_ready=False)
    assert read_central(hass).boiler is BoilerState.UNKNOWN


async def test_a_boiler_whose_state_says_on_but_manager_off_is_judged_by_the_plans_order(
    hass: HomeAssistant,
) -> None:
    # plan §6.3: only a null `is_on` matters; the state decides otherwise (contradiction pinned).
    boiler(hass, "off", central_boiler_manager={"is_on": True})
    assert read_central(hass).boiler is BoilerState.OFF


async def test_the_configured_flag_is_the_attribute_when_a_bool(hass: HomeAssistant) -> None:
    boiler(hass, "off", is_central_boiler_configured=True)
    assert read_central(hass).configured is True
    boiler(hass, "off", is_central_boiler_configured=False)
    assert read_central(hass).configured is False


@pytest.mark.parametrize("value", [None, 1, 0, "True", "yes", [True], {}], ids=repr)
async def test_a_configured_flag_that_is_not_a_bool_is_unknown(
    hass: HomeAssistant, value: object
) -> None:
    """Negative: 1 and "True" are not a bool: unknown, never "configured"."""
    boiler(hass, "off", is_central_boiler_configured=value)
    assert read_central(hass).configured is None


async def test_no_configured_flag_is_unknown(hass: HomeAssistant) -> None:
    boiler(hass, "off")
    assert read_central(hass).configured is None


async def test_the_registered_boiler_without_a_state_is_not_found_but_missing(
    hass: HomeAssistant,
) -> None:
    """E3-20 (E1 held it FOUND by the registry alone): a registry entry with no state is not a
    sensor that is really there."""
    boiler(hass, None)
    central = read_central(hass)
    assert central.boiler_entity_id is None
    assert central.boiler_source is BoilerSource.MISSING
    assert central.boiler is BoilerState.MISSING
    assert central.boiler_on is None
    assert central.configured is None


async def test_a_boiler_removed_from_the_states_is_missing_again(hass: HomeAssistant) -> None:
    boiler(hass, "on")
    assert read_central(hass).boiler is BoilerState.ON
    hass.states.async_remove(BOILER)
    assert read_central(hass).boiler is BoilerState.MISSING
    assert read_central(hass).boiler_on is None


# --- the boiler sensor, not found ---------------------------------------------------------------


async def test_nothing_registered_and_nothing_picked_is_missing(hass: HomeAssistant) -> None:
    central = read_central(hass)
    assert central.boiler_entity_id is None
    assert central.boiler_source is BoilerSource.MISSING
    assert central.boiler is BoilerState.MISSING
    assert central.boiler_on is None
    assert central.configured is None


@pytest.mark.parametrize("state", ["on", "off"])
async def test_a_picked_entity_is_read_by_its_state(hass: HomeAssistant, state: str) -> None:
    hass.states.async_set(PICKED, state)
    central = read_central(hass, PICKED)
    assert central.boiler_entity_id == PICKED
    assert central.boiler_source is BoilerSource.PICKED
    assert central.boiler is (BoilerState.ON if state == "on" else BoilerState.OFF)
    assert central.boiler_on is (state == "on")


@pytest.mark.parametrize(
    ("state", "expected"),
    [
        ("unavailable", BoilerState.UNAVAILABLE),
        ("unknown", BoilerState.UNKNOWN),
        ("heat", BoilerState.UNKNOWN),
        ("", BoilerState.UNKNOWN),
        ("home", BoilerState.UNKNOWN),
    ],
)
async def test_a_picked_entity_in_another_state_is_never_on(
    hass: HomeAssistant, state: str, expected: BoilerState
) -> None:
    hass.states.async_set(PICKED, state)
    central = read_central(hass, PICKED)
    assert central.boiler is expected
    assert central.boiler_on is None


async def test_a_picked_entity_without_a_state_is_missing_but_picked(hass: HomeAssistant) -> None:
    central = read_central(hass, PICKED)
    assert central.boiler_entity_id == PICKED
    assert central.boiler_source is BoilerSource.PICKED
    assert central.boiler is BoilerState.MISSING
    assert central.boiler_on is None


async def test_only_the_state_of_a_picked_entity_is_read(hass: HomeAssistant) -> None:
    # plan §6.3: "For PICKED only the state is read": the attributes of VT's sensor mean nothing.
    hass.states.async_set(
        PICKED,
        "on",
        {"is_central_boiler_ready": False, "central_boiler_manager": {"is_on": None}},
    )
    central = read_central(hass, PICKED)
    assert central.boiler is BoilerState.ON
    assert central.boiler_on is True


@pytest.mark.parametrize("picked", ["", None, 5, 1.5, True, [PICKED], {"id": PICKED}], ids=repr)
async def test_a_pick_that_is_not_a_text_is_no_pick(hass: HomeAssistant, picked: Any) -> None:
    """Negative: an empty, missing or wrong-typed pick: the boiler is missing, nothing is read."""
    hass.states.async_set(PICKED, "on")
    central = read_central(hass, picked)
    assert central.boiler_entity_id is None
    assert central.boiler_source is BoilerSource.MISSING
    assert central.boiler is BoilerState.MISSING
    assert central.boiler_on is None


async def test_the_registered_boiler_wins_over_a_pick(hass: HomeAssistant) -> None:
    boiler(hass, "off")
    hass.states.async_set(PICKED, "on")
    central = read_central(hass, PICKED)
    assert central.boiler_entity_id == BOILER
    assert central.boiler_source is BoilerSource.FOUND
    assert central.boiler is BoilerState.OFF


async def test_an_entity_of_another_platform_with_the_same_unique_id_is_not_the_boiler(
    hass: HomeAssistant,
) -> None:
    other = register(
        hass, "binary_sensor", BOILER_UNIQUE_ID, "test_other_boiler", platform="other_platform"
    )
    hass.states.async_set(other, "on")
    central = read_central(hass)
    assert central.boiler_entity_id is None
    assert central.boiler_source is BoilerSource.MISSING
    assert central.boiler_on is None


async def test_an_entity_of_another_domain_with_the_same_unique_id_is_not_the_boiler(
    hass: HomeAssistant,
) -> None:
    other = register(hass, "sensor", BOILER_UNIQUE_ID, "test_other_boiler")
    hass.states.async_set(other, "on")
    central = read_central(hass)
    assert central.boiler_entity_id is None
    assert central.boiler_on is None


async def test_the_other_platforms_sensor_does_not_hide_the_pick(hass: HomeAssistant) -> None:
    other = register(
        hass, "binary_sensor", BOILER_UNIQUE_ID, "test_other_boiler", platform="other_platform"
    )
    hass.states.async_set(other, "off")
    hass.states.async_set(PICKED, "on")
    central = read_central(hass, PICKED)
    assert central.boiler_source is BoilerSource.PICKED
    assert central.boiler_on is True


# --- the thresholds ----------------------------------------------------------------------------


def thresholds(hass: HomeAssistant, count: str | None, power: str | None) -> None:
    count_id = register(hass, "number", COUNT_THRESHOLD_UNIQUE_ID, "test_count_threshold")
    power_id = register(hass, "number", POWER_THRESHOLD_UNIQUE_ID, "test_power_threshold")
    assert (count_id, power_id) == (COUNT, POWER)
    if count is not None:
        hass.states.async_set(COUNT, count)
    if power is not None:
        hass.states.async_set(POWER, power)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("2", 2.0),
        ("0", 0.0),
        ("2.5", 2.5),
        ("1500.5", 1500.5),
        ("-1", -1.0),
        ("abc", None),
        ("", None),
        ("nan", None),
        ("NaN", None),
        ("inf", None),
        ("-inf", None),
        ("Infinity", None),
        ("1e999", None),
        ("unknown", None),
        ("unavailable", None),
        ("two", None),
        ("2,5", None),
    ],
    ids=repr,
)
async def test_the_thresholds_are_finite_numbers_or_nothing(
    hass: HomeAssistant, text: str, expected: float | None
) -> None:
    """Negative: text, NaN and infinity are no threshold — never read as 0 or as a limit."""
    thresholds(hass, text, text)
    central = read_central(hass)
    assert central.count_threshold == expected
    assert central.power_threshold == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, None),
        (0, True),
        (0.0, True),
        (0.1, True),
        (0.5, True),
        (0.99, True),
        (0.999999, True),
        (1, False),
        (1.0, False),
        (1.01, False),
        (2.5, False),
        (1500.5, False),
        (10000.0, False),
        (-1, False),
        (-0.5, False),
        (-1e-9, False),
    ],
    ids=repr,
)
def test_the_count_threshold_is_off_for_vt_when_it_is_below_one(
    value: float | None, expected: bool | None
) -> None:
    """E3-26, GT: VT truncates the count threshold to an integer and treats 0 as off, so 0 up to
    but not including 1 is off; a value below 0 is outside VT's range and is not called off; no
    threshold is no verdict."""
    assert count_threshold_off(value) is expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, None),
        (0, True),
        (0.0, True),
        (-0.0, True),
        (0.1, False),
        (0.5, False),
        (0.99, False),
        (0.999999, False),
        (1e-9, False),
        (1, False),
        (1.0, False),
        (2.5, False),
        (1500.5, False),
        (10000.0, False),
        (-1, False),
        (-0.5, False),
        (-1e-9, False),
    ],
    ids=repr,
)
def test_the_power_threshold_is_off_for_vt_only_at_zero(
    value: float | None, expected: bool | None
) -> None:
    """GT: the power threshold is in kW with a step of a tenth, so 0.1 and 0.5 kW are real
    thresholds: only 0 is off. A value below 0 is outside VT's range and is not called off; no
    threshold is no verdict."""
    assert power_threshold_off(value) is expected


@pytest.mark.parametrize("off", [count_threshold_off, power_threshold_off])
@pytest.mark.parametrize(
    "value",
    [
        math.nan,
        math.inf,
        -math.inf,
        "0",
        "0.5",
        "",
        "unknown",
        "unavailable",
        [],
        (0,),
        {},
        object(),
        False,
        True,
        1j,
        10**400,
        -(10**400),
    ],
    ids=lambda value: "object" if type(value) is object else repr(value)[:24],  # stable for xdist
)
def test_a_threshold_that_is_not_a_finite_number_is_never_called_off(off: Any, value: Any) -> None:
    """Negative: wrong type or not finite — a text, a bool, NaN, infinity, a huge int — is no
    ground for saying VT's boiler is off, nor on: no verdict (None); nothing raises."""
    assert off(value) is None


@pytest.mark.parametrize(
    ("state", "count_off", "power_off"),
    [("0", True, True), ("0.5", True, False), ("0.9", True, False), ("1", False, False)],
)
async def test_vts_own_fractional_threshold_is_read_whole_and_off_by_its_own_rule(
    hass: HomeAssistant, state: str, count_off: bool, power_off: bool
) -> None:
    """VT's power threshold has a step of a tenth: a 0.5 set in its UI is read as 0.5 (never
    rounded up) and is a real threshold for the power criterion, while the count threshold
    truncates it to 0 (off)."""
    thresholds(hass, state, state)
    central = read_central(hass)
    assert central.power_threshold == float(state)
    assert count_threshold_off(central.count_threshold) is count_off
    assert power_threshold_off(central.power_threshold) is power_off


async def test_a_threshold_state_that_is_not_known_is_no_verdict(hass: HomeAssistant) -> None:
    thresholds(hass, "unavailable", "banana")
    central = read_central(hass)
    assert count_threshold_off(central.count_threshold) is None
    assert power_threshold_off(central.power_threshold) is None
    hass.states.async_set(COUNT, "unknown")
    hass.states.async_set(POWER, "unknown")
    central = read_central(hass)
    assert count_threshold_off(central.count_threshold) is None
    assert power_threshold_off(central.power_threshold) is None


async def test_the_two_thresholds_are_read_apart(hass: HomeAssistant) -> None:
    thresholds(hass, "2", "1500")
    central = read_central(hass)
    assert central.count_threshold == 2.0
    assert central.power_threshold == 1500.0


async def test_a_missing_threshold_state_or_entity_is_none(hass: HomeAssistant) -> None:
    thresholds(hass, None, None)
    central = read_central(hass)
    assert central.count_threshold is None
    assert central.power_threshold is None
    hass.states.async_set(COUNT, "1")
    central = read_central(hass)
    assert central.count_threshold == 1.0
    assert central.power_threshold is None


async def test_thresholds_not_registered_at_all_are_none(hass: HomeAssistant) -> None:
    hass.states.async_set(COUNT, "2")
    hass.states.async_set(POWER, "500")
    central = read_central(hass)
    assert central.count_threshold is None
    assert central.power_threshold is None


async def test_a_threshold_of_another_platform_is_not_vts(hass: HomeAssistant) -> None:
    other = register(
        hass,
        "number",
        COUNT_THRESHOLD_UNIQUE_ID,
        "test_other_count",
        platform="other_platform",
    )
    hass.states.async_set(other, "9")
    assert read_central(hass).count_threshold is None


# --- VT loaded ----------------------------------------------------------------------------------


async def test_vt_loaded_follows_the_components(hass: HomeAssistant) -> None:
    assert VT_DOMAIN not in hass.config.components
    assert read_central(hass).vt_loaded is False
    hass.config.components.add(VT_DOMAIN)
    assert read_central(hass).vt_loaded is True
    hass.config.components.remove(VT_DOMAIN)
    assert read_central(hass).vt_loaded is False


# --- the central mode, read ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "mode",
    ["Auto", "Heat only", "Frost protection", "Stopped", "Cool only", "unknown", "unavailable", ""],
)
async def test_the_central_mode_is_the_selects_state_as_read(
    hass: HomeAssistant, mode: str
) -> None:
    central_select(hass, mode)
    central = read_central(hass)
    assert central.central_mode_found is True
    assert central.central_mode == mode


@pytest.mark.parametrize("mode", ["auto", "Off", " Stopped ", "STOPPED", "Cooling", "x" * 200])
async def test_any_text_is_kept_as_read(hass: HomeAssistant, mode: str) -> None:
    central_select(hass, mode)
    central = read_central(hass)
    assert central.central_mode == mode


async def test_a_registered_select_without_a_state_is_found_with_no_mode(
    hass: HomeAssistant,
) -> None:
    central_select(hass, None)
    central = read_central(hass)
    assert central.central_mode_found is True
    assert central.central_mode is None


async def test_no_select_is_not_found(hass: HomeAssistant) -> None:
    hass.states.async_set(SELECT, "Stopped")
    central = read_central(hass)
    assert central.central_mode_found is False
    assert central.central_mode is None


async def test_a_disabled_select_counts_as_not_found(hass: HomeAssistant) -> None:
    register(hass, "select", CENTRAL_MODE_UNIQUE_ID, "test_central_mode", disabled=True)
    hass.states.async_set(SELECT, "Stopped")
    central = read_central(hass)
    assert central.central_mode_found is False
    assert central.central_mode is None


async def test_a_select_of_another_platform_with_that_unique_id_is_not_found(
    hass: HomeAssistant,
) -> None:
    other = register(
        hass, "select", CENTRAL_MODE_UNIQUE_ID, "test_other_select", platform="other_platform"
    )
    hass.states.async_set(other, "Stopped")
    central = read_central(hass)
    assert central.central_mode_found is False
    assert central.central_mode is None


async def test_a_select_of_another_domain_with_that_unique_id_is_not_found(
    hass: HomeAssistant,
) -> None:
    other = register(hass, "sensor", CENTRAL_MODE_UNIQUE_ID, "test_other_select")
    hass.states.async_set(other, "Stopped")
    central = read_central(hass)
    assert central.central_mode_found is False
    assert central.central_mode is None


# --- the house's gate, pure ---------------------------------------------------------------------


@pytest.mark.parametrize("mode", ["Auto", "Heat only", "Frost protection"])
@pytest.mark.parametrize("all_obey", [True, False])
def test_the_heating_modes_allow_heat(mode: str, all_obey: bool) -> None:
    central = vt_central(central_mode=mode, central_mode_found=True)
    assert heating_allowed(central, all_obey) is True


def test_stopped_is_no_heat_when_every_counted_zone_obeys_it() -> None:
    central = vt_central(central_mode="Stopped", central_mode_found=True)
    assert heating_allowed(central, True) is False


def test_stopped_is_vt_decides_when_a_zone_ignores_it() -> None:
    """VT still heats the zones that ignore the central mode: "no heat" would be wrong."""
    central = vt_central(central_mode="Stopped", central_mode_found=True)
    assert heating_allowed(central, False) is None


@pytest.mark.parametrize("all_obey", [None, 0, "", []], ids=repr)
def test_stopped_is_never_no_heat_on_a_wrong_all_obey(all_obey: Any) -> None:
    """Negative: a missing or falsy "every zone obeys" is not "yes": VT decides."""
    central = vt_central(central_mode="Stopped", central_mode_found=True)
    assert heating_allowed(central, all_obey) is None


@pytest.mark.parametrize("all_obey", [True, False])
def test_cool_only_is_always_vt_decides(all_obey: bool) -> None:
    """VT's boiler counts a cooling zone's active device too: "no heat" could hold off a source VT
    runs for cooling, and "heat" is not known either."""
    central = vt_central(central_mode="Cool only", central_mode_found=True)
    assert heating_allowed(central, all_obey) is None


@pytest.mark.parametrize(
    "mode",
    [
        None,
        "unknown",
        "unavailable",
        "auto",
        "AUTO",
        "stopped",
        "Off",
        "off",
        "",
        " ",
        " Auto",
        "Auto ",
        "Cooling",
        "Heat",
        "Frost",
        "Eco",
        "none",
        "None",
        "stopped ",
    ],
    ids=repr,
)
@pytest.mark.parametrize("all_obey", [True, False])
def test_an_unknown_or_other_mode_is_vt_decides(mode: str | None, all_obey: bool) -> None:
    """Negative: the select unknown, unavailable, a different case or an unlisted text: never
    "heat" and never "no heat"."""
    central = vt_central(central_mode=mode, central_mode_found=True)
    assert heating_allowed(central, all_obey) is None


@pytest.mark.parametrize("all_obey", [True, False])
def test_without_a_select_nothing_stops_the_zones(all_obey: bool) -> None:
    central = vt_central(central_mode=None, central_mode_found=False)
    assert heating_allowed(central, all_obey) is True


@pytest.mark.parametrize("mode", [None, "Auto", "Heat only", "Stopped", "Cool only", "unknown"])
@pytest.mark.parametrize("found", [True, False])
@pytest.mark.parametrize("all_obey", [True, False])
def test_vt_not_loaded_is_vt_decides_in_every_mode(
    mode: str | None, found: bool, all_obey: bool
) -> None:
    central = vt_central(vt_loaded=False, central_mode=mode, central_mode_found=found)
    assert heating_allowed(central, all_obey) is None


# --- the house's gate, through the registry -----------------------------------------------------


@pytest.mark.parametrize(
    ("mode", "all_obey", "expected"),
    [
        ("Auto", True, True),
        ("Heat only", True, True),
        ("Frost protection", True, True),
        ("Stopped", True, False),
        ("Cool only", True, None),
        ("unknown", True, None),
        ("unavailable", True, None),
        ("auto", True, None),
        ("Off", True, None),
        ("", True, None),
        ("Stopped", False, None),
        ("Cool only", False, None),
        ("Auto", False, True),
    ],
    ids=repr,
)
async def test_the_gate_from_a_registered_select(
    hass: HomeAssistant, mode: str, all_obey: bool, expected: bool | None
) -> None:
    hass.config.components.add(VT_DOMAIN)
    central_select(hass, mode)
    assert heating_allowed(read_central(hass), all_obey) is expected


async def test_the_gate_without_a_select_is_allowed_while_vt_is_loaded(
    hass: HomeAssistant,
) -> None:
    hass.config.components.add(VT_DOMAIN)
    assert heating_allowed(read_central(hass), True) is True
    assert heating_allowed(read_central(hass), False) is True


async def test_the_gate_with_a_disabled_select_is_allowed_while_vt_is_loaded(
    hass: HomeAssistant,
) -> None:
    hass.config.components.add(VT_DOMAIN)
    register(hass, "select", CENTRAL_MODE_UNIQUE_ID, "test_central_mode", disabled=True)
    hass.states.async_set(SELECT, "Stopped")
    assert heating_allowed(read_central(hass), True) is True


async def test_the_gate_with_vt_not_loaded_is_vt_decides(hass: HomeAssistant) -> None:
    central_select(hass, "Auto")
    assert heating_allowed(read_central(hass), True) is None


async def test_the_gate_with_a_select_without_a_state_is_vt_decides(hass: HomeAssistant) -> None:
    hass.config.components.add(VT_DOMAIN)
    central_select(hass, None)
    assert heating_allowed(read_central(hass), True) is None


async def test_the_gate_with_another_platforms_select_is_not_vts(hass: HomeAssistant) -> None:
    """A select of another platform with that unique id is not found: nothing stops the zones —
    it must not make "Stopped" a stop."""
    hass.config.components.add(VT_DOMAIN)
    other = register(
        hass, "select", CENTRAL_MODE_UNIQUE_ID, "test_other_select", platform="other_platform"
    )
    hass.states.async_set(other, "Stopped")
    assert heating_allowed(read_central(hass), True) is True


# --- a registry or a state machine that fails -----------------------------------------------------


def _quiet(caplog: pytest.LogCaptureFixture) -> None:
    """No warning or error from the plugin: a failing read is logged at DEBUG only."""
    loud = [
        record
        for record in caplog.records
        if record.levelno >= logging.WARNING
        and record.name.startswith("custom_components.vtherm_fine_grained_demand")
    ]
    assert loud == []


async def test_a_registry_that_raises_leaves_everything_unknown(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    boiler(hass, "on")
    central_select(hass, "Stopped")
    thresholds(hass, "2", "1500")
    hass.config.components.add(VT_DOMAIN)
    caplog.set_level(logging.DEBUG)
    with patch.object(
        er.EntityRegistry, "async_get_entity_id", side_effect=RuntimeError("registry broken")
    ):
        central = read_central(hass)
    assert central.boiler is BoilerState.MISSING
    assert central.boiler_on is None
    assert central.boiler_entity_id is None
    assert central.central_mode is None
    assert central.count_threshold is None
    assert central.power_threshold is None
    _quiet(caplog)


async def test_a_registry_that_raises_never_says_heat_is_allowed_or_stopped(
    hass: HomeAssistant,
) -> None:
    hass.config.components.add(VT_DOMAIN)
    central_select(hass, "Stopped")
    with patch.object(
        er.EntityRegistry, "async_get_entity_id", side_effect=RuntimeError("registry broken")
    ):
        central = read_central(hass)
    # an unreadable registry does not prove the select absent: found, mode unknown, VT decides
    assert central.central_mode_found is True
    assert central.central_mode is None
    assert heating_allowed(central, True) is None
    assert heating_allowed(central, False) is None


async def test_no_entity_registry_at_all_leaves_the_decision_to_vt(hass: HomeAssistant) -> None:
    hass.config.components.add(VT_DOMAIN)
    boiler(hass, "on")
    central_select(hass, "Stopped")
    with patch.object(er, "async_get", side_effect=RuntimeError("no registry")):
        central = read_central(hass)
    assert central.central_mode_found is True
    assert central.central_mode is None
    assert central.boiler_entity_id is None
    assert central.boiler_on is None
    assert heating_allowed(central, True) is None


async def test_a_registry_entry_that_cannot_be_read_leaves_the_decision_to_vt(
    hass: HomeAssistant,
) -> None:
    hass.config.components.add(VT_DOMAIN)
    central_select(hass, "Stopped")
    with patch.object(er.EntityRegistry, "async_get", side_effect=RuntimeError("entry broken")):
        central = read_central(hass)
    assert central.central_mode_found is True
    assert central.central_mode is None
    assert heating_allowed(central, True) is None
    assert heating_allowed(central, False) is None


async def test_the_central_mode_entity_id_is_none_when_the_registry_cannot_be_read(
    hass: HomeAssistant,
) -> None:
    central_select(hass, "Auto")
    with patch.object(er, "async_get", side_effect=RuntimeError("no registry")):
        assert central_mode_entity_id(hass) is None
    with patch.object(er.EntityRegistry, "async_get_entity_id", side_effect=RuntimeError("broken")):
        assert central_mode_entity_id(hass) is None


@pytest.mark.parametrize("error", [RuntimeError("x"), KeyError("x"), ValueError("x"), TypeError()])
async def test_any_exception_in_the_registry_is_swallowed(
    hass: HomeAssistant, error: Exception
) -> None:
    boiler(hass, "on")
    with patch.object(er.EntityRegistry, "async_get_entity_id", side_effect=error):
        central = read_central(hass)
    assert central.boiler_on is None


def test_vts_domain_falls_back_to_its_known_value_without_the_library() -> None:
    with patch.dict(sys.modules, {"vtherm_api.const": None}):
        assert boundary._vt_domain() == "versatile_thermostat"
    assert boundary._vt_domain() == VT_DOMAIN == "versatile_thermostat"


class _BrokenAttributes:
    """Attributes that raise when read."""

    def get(self, key: str, default: Any = None) -> Any:
        raise RuntimeError("attributes broken")


class _RaisingComponents:
    def __contains__(self, item: object) -> bool:
        raise RuntimeError("components broken")


async def test_a_boiler_whose_attributes_cannot_be_read_is_unknown_not_on(
    hass: HomeAssistant,
) -> None:
    boiler(hass, "on")
    real_get = StateMachine.get

    class Fake:
        state = "on"
        attributes = _BrokenAttributes()

    def get(self: StateMachine, entity_id: str) -> Any:
        return Fake() if entity_id == BOILER else real_get(self, entity_id)

    with patch.object(StateMachine, "get", get):
        central = read_central(hass)
    assert central.boiler is BoilerState.UNKNOWN
    assert central.boiler_on is None
    assert central.configured is None


async def test_loaded_components_that_cannot_be_read_are_vt_not_loaded(
    hass: HomeAssistant,
) -> None:
    original = hass.config.components
    hass.config.components = _RaisingComponents()  # type: ignore[assignment]
    try:
        central = read_central(hass)
    finally:
        hass.config.components = original
    assert central.vt_loaded is False
    assert heating_allowed(central, True) is None


async def test_a_state_machine_that_raises_never_reads_as_on(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    boiler(hass, "on")
    central_select(hass, "Stopped")
    thresholds(hass, "2", "1500")
    caplog.set_level(logging.DEBUG)
    with patch.object(StateMachine, "get", side_effect=RuntimeError("states broken")):
        central = read_central(hass)
    assert central.boiler_on is None
    assert central.boiler in (BoilerState.UNKNOWN, BoilerState.MISSING)
    assert central.central_mode is None
    assert central.count_threshold is None
    assert central.power_threshold is None
    _quiet(caplog)


# --- nothing written, nothing created -----------------------------------------------------------


async def test_reading_writes_nothing_and_creates_nothing(hass: HomeAssistant) -> None:
    boiler(hass, "on", is_central_boiler_ready=True)
    central_select(hass, "Auto")
    thresholds(hass, "2", "1500")
    hass.config.components.add(VT_DOMAIN)
    events: list[Event] = []

    @callback
    def record(event: Event) -> None:
        events.append(event)

    hass.bus.async_listen(MATCH_ALL, record)
    await hass.async_block_till_done()
    states_before = {s.entity_id: (s.state, dict(s.attributes)) for s in hass.states.async_all()}
    data_before = set(hass.data)
    registry_before = {e.entity_id for e in er.async_get(hass).entities.values()}
    events.clear()

    for _ in range(3):
        central = read_central(hass, PICKED)
        heating_allowed(central, True)
    await hass.async_block_till_done()

    assert events == []
    assert {
        s.entity_id: (s.state, dict(s.attributes)) for s in hass.states.async_all()
    } == states_before
    assert set(hass.data) == data_before
    assert VT_DOMAIN not in hass.data
    assert {e.entity_id for e in er.async_get(hass).entities.values()} == registry_before


async def test_reading_never_creates_vts_api(hass: HomeAssistant) -> None:
    hass.config.components.add(VT_DOMAIN)
    boiler(hass, "on")
    read_central(hass)
    assert VT_DOMAIN not in hass.data
    assert "vtherm_api" not in hass.data.get(VT_DOMAIN, {})


def test_the_central_state_is_frozen() -> None:
    central = vt_central()
    with pytest.raises(FrozenInstanceError):
        central.boiler_on = True  # type: ignore[misc]


# --- VT's sensor found only when it is really there (E3b; E3-20) ----------------------------------
#
# VT's registry entry survives its central boiler being turned off: Home Assistant then writes an
# "unavailable" state with the attribute ``restored: True`` for it. That placeholder is not a
# sensor; the pick (or nothing) is read instead. Written from plan-0.1 item E3 (§6.10a, §8.7).


def orphan(hass: HomeAssistant, state: str = "unavailable", **attributes: Any) -> str:
    """VT's boiler sensor as Home Assistant leaves it after VT stopped providing it."""
    return boiler(hass, state, restored=True, **attributes)


def disabled_boiler(hass: HomeAssistant, state: str | None = None) -> str:
    entity_id = register(
        hass, "binary_sensor", BOILER_UNIQUE_ID, "test_central_boiler", disabled=True
    )
    if state is not None:
        hass.states.async_set(entity_id, state)
    return entity_id


async def test_a_normal_sensor_is_found_even_with_a_pick(hass: HomeAssistant) -> None:
    boiler(hass, "off", is_central_boiler_configured=True)
    hass.states.async_set(PICKED, "on")
    central = read_central(hass, PICKED)
    assert central.boiler_source is BoilerSource.FOUND
    assert central.boiler_entity_id == BOILER
    assert central.boiler is BoilerState.OFF
    assert central.boiler_on is False
    assert central.configured is True


async def test_an_orphaned_sensor_with_a_pick_is_the_pick(hass: HomeAssistant) -> None:
    orphan(hass)
    hass.states.async_set(PICKED, "on")
    central = read_central(hass, PICKED)
    assert central.boiler_source is BoilerSource.PICKED
    assert central.boiler_entity_id == PICKED
    assert central.boiler is BoilerState.ON
    assert central.boiler_on is True


async def test_an_orphaned_sensor_without_a_pick_is_missing(hass: HomeAssistant) -> None:
    orphan(hass)
    central = read_central(hass)
    assert central.boiler_source is BoilerSource.MISSING
    assert central.boiler_entity_id is None
    assert central.boiler is BoilerState.MISSING
    assert central.boiler_on is None
    assert central.configured is None


@pytest.mark.parametrize("picked", ["", None, 5, True, [PICKED], {"id": PICKED}], ids=repr)
async def test_an_orphaned_sensor_with_a_pick_that_is_not_a_text_is_missing(
    hass: HomeAssistant, picked: Any
) -> None:
    """Negative: no usable pick, no real sensor: nothing is read, never on."""
    orphan(hass)
    hass.states.async_set(PICKED, "on")
    central = read_central(hass, picked)
    assert central.boiler_source is BoilerSource.MISSING
    assert central.boiler_entity_id is None
    assert central.boiler_on is None


async def test_an_orphaned_sensor_never_reads_as_on_even_when_it_says_so(
    hass: HomeAssistant,
) -> None:
    """Negative: a placeholder that carries "on" (a state restored from before) is still a
    placeholder: the state of an entity nothing provides is not VT's boiler."""
    orphan(hass, "on", is_central_boiler_configured=True)
    central = read_central(hass)
    assert central.boiler_source is BoilerSource.MISSING
    assert central.boiler_on is None
    assert central.configured is None
    with_pick = read_central(hass, PICKED)
    assert with_pick.boiler_source is BoilerSource.PICKED
    assert with_pick.boiler_on is None  # the pick has no state: missing, not VT's "on"
    assert with_pick.boiler is BoilerState.MISSING


async def test_the_configured_flag_is_not_read_from_what_is_not_found(
    hass: HomeAssistant,
) -> None:
    orphan(hass, is_central_boiler_configured=False)
    hass.states.async_set(PICKED, "off", {"is_central_boiler_configured": True})
    assert read_central(hass).configured is None
    assert read_central(hass, PICKED).configured is None


@pytest.mark.parametrize("state", [None, "off", "on", "unavailable"], ids=repr)
async def test_a_disabled_entry_is_not_the_boiler(hass: HomeAssistant, state: str | None) -> None:
    disabled_boiler(hass, state)
    hass.states.async_set(PICKED, "on")
    central = read_central(hass, PICKED)
    assert central.boiler_source is BoilerSource.PICKED
    assert central.boiler_entity_id == PICKED
    assert central.boiler_on is True
    without = read_central(hass)
    assert without.boiler_source is BoilerSource.MISSING
    assert without.boiler_entity_id is None
    assert without.boiler_on is None
    assert without.configured is None


async def test_an_entry_with_no_state_is_not_the_boiler(hass: HomeAssistant) -> None:
    boiler(hass, None)
    hass.states.async_set(PICKED, "off")
    with_pick = read_central(hass, PICKED)
    assert with_pick.boiler_source is BoilerSource.PICKED
    assert with_pick.boiler_entity_id == PICKED
    assert with_pick.boiler is BoilerState.OFF
    without = read_central(hass)
    assert without.boiler_source is BoilerSource.MISSING
    assert without.boiler_entity_id is None
    assert without.boiler is BoilerState.MISSING


async def test_vts_own_unavailable_is_found_and_unavailable(hass: HomeAssistant) -> None:
    """VT's sensor, unavailable without the placeholder attribute: it is there, it says so."""
    boiler(hass, "unavailable")
    hass.states.async_set(PICKED, "on")
    central = read_central(hass, PICKED)
    assert central.boiler_source is BoilerSource.FOUND
    assert central.boiler_entity_id == BOILER
    assert central.boiler is BoilerState.UNAVAILABLE
    assert central.boiler_on is None


@pytest.mark.parametrize("restored", [False, None, 0], ids=repr)
async def test_a_restored_attribute_that_is_not_true_is_a_real_sensor(
    hass: HomeAssistant, restored: Any
) -> None:
    boiler(hass, "off", restored=restored)
    central = read_central(hass)
    assert central.boiler_source is BoilerSource.FOUND
    assert central.boiler is BoilerState.OFF


async def test_vts_own_sensor_wins_again_as_soon_as_it_is_really_there(
    hass: HomeAssistant,
) -> None:
    orphan(hass)
    hass.states.async_set(PICKED, "on")
    assert read_central(hass, PICKED).boiler_source is BoilerSource.PICKED
    hass.states.async_set(BOILER, "off", {"is_central_boiler_configured": True})  # VT provides it
    central = read_central(hass, PICKED)
    assert central.boiler_source is BoilerSource.FOUND
    assert central.boiler_entity_id == BOILER
    assert central.boiler_on is False
    assert central.configured is True


async def test_an_enabled_sensor_turned_orphan_again_goes_back_to_the_pick(
    hass: HomeAssistant,
) -> None:
    boiler(hass, "on")
    hass.states.async_set(PICKED, "off")
    assert read_central(hass, PICKED).boiler_source is BoilerSource.FOUND
    hass.states.async_set(BOILER, "unavailable", {"restored": True})
    central = read_central(hass, PICKED)
    assert central.boiler_source is BoilerSource.PICKED
    assert central.boiler_on is False


async def test_a_sensor_of_another_platform_is_still_not_the_boiler_with_an_orphan_beside_it(
    hass: HomeAssistant,
) -> None:
    orphan(hass)
    other = register(
        hass, "binary_sensor", BOILER_UNIQUE_ID, "test_other_boiler", platform="other_platform"
    )
    hass.states.async_set(other, "on")
    central = read_central(hass)
    assert central.boiler_source is BoilerSource.MISSING
    assert central.boiler_on is None


async def test_a_registry_entry_that_cannot_be_read_never_reads_as_on(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    boiler(hass, "on")
    caplog.set_level(logging.DEBUG)
    with patch.object(er.EntityRegistry, "async_get", side_effect=RuntimeError("entry broken")):
        central = read_central(hass)
    assert central.boiler_on is None
    assert central.boiler is not BoilerState.ON
    assert central.configured is None
    _quiet(caplog)


async def test_an_id_the_registry_gives_without_an_entry_is_not_the_boiler(
    hass: HomeAssistant,
) -> None:
    boiler(hass, "on")
    hass.states.async_set(PICKED, "off")
    with patch.object(er.EntityRegistry, "async_get", return_value=None):
        central = read_central(hass, PICKED)
    assert central.boiler_source is BoilerSource.PICKED
    assert central.boiler_on is False


async def test_a_state_that_cannot_be_read_never_reads_as_on_for_the_pick_either(
    hass: HomeAssistant,
) -> None:
    orphan(hass)
    hass.states.async_set(PICKED, "on")
    with patch.object(StateMachine, "get", side_effect=RuntimeError("states broken")):
        central = read_central(hass, PICKED)
    assert central.boiler_on is None


async def test_reading_an_orphan_writes_nothing_and_creates_nothing(hass: HomeAssistant) -> None:
    orphan(hass)
    hass.states.async_set(PICKED, "on")
    events: list[Event] = []

    @callback
    def record(event: Event) -> None:
        events.append(event)

    hass.bus.async_listen(MATCH_ALL, record)
    await hass.async_block_till_done()
    states_before = {s.entity_id: (s.state, dict(s.attributes)) for s in hass.states.async_all()}
    registry_before = {e.entity_id for e in er.async_get(hass).entities.values()}
    events.clear()
    for _ in range(3):
        read_central(hass, PICKED)
        read_central(hass)
    await hass.async_block_till_done()
    assert events == []
    assert {
        s.entity_id: (s.state, dict(s.attributes)) for s in hass.states.async_all()
    } == states_before
    assert {e.entity_id for e in er.async_get(hass).entities.values()} == registry_before


# --- a pick that is not really there; VT's own leftover sensor (E3b follow-up) --------------------
#
# A pick whose entity lost its state, or whose state is Home Assistant's placeholder
# (``restored: True``), is not a boiler sensor either: it is flagged ``boiler_restored`` or read as
# missing, never as on. ``is_vt_boiler`` says whether an entity id is the one VT's fixed unique id
# resolves to, there or left behind; ``really_there`` whether an entity has a real state.


async def test_a_pick_that_lost_its_state_is_missing_not_on(hass: HomeAssistant) -> None:
    orphan(hass)
    hass.states.async_set(PICKED, "on")
    assert read_central(hass, PICKED).boiler_on is True
    hass.states.async_remove(PICKED)
    central = read_central(hass, PICKED)
    assert central.boiler is BoilerState.MISSING
    assert central.boiler_on is None
    assert central.boiler_source is not BoilerSource.FOUND


async def test_a_pick_that_became_a_restored_placeholder_is_flagged_and_not_vts_sensor(
    hass: HomeAssistant,
) -> None:
    orphan(hass)
    hass.states.async_set(PICKED, "unavailable", {"restored": True})
    central = read_central(hass, PICKED)
    assert central.boiler_restored is True
    assert central.boiler_source is not BoilerSource.FOUND
    assert central.boiler_on is None


@pytest.mark.parametrize("state", ["on", "off"])
async def test_a_restored_placeholder_that_says_on_or_off_is_never_read_as_on(
    hass: HomeAssistant, state: str
) -> None:
    """Home Assistant's placeholder is "unavailable"; a state that says more is wrong data."""
    orphan(hass)
    hass.states.async_set(PICKED, state, {"restored": True})
    central = read_central(hass, PICKED)
    assert central.boiler_restored is True
    assert central.boiler_on is not True


async def test_a_real_pick_is_not_flagged_restored(hass: HomeAssistant) -> None:
    orphan(hass)
    for value in (False, None, 0, "no"):
        hass.states.async_set(PICKED, "off", {"restored": value})
        assert read_central(hass, PICKED).boiler_restored is False, value
    hass.states.async_remove(PICKED)
    assert read_central(hass, PICKED).boiler_restored is False  # no state: missing, not restored
    assert read_central(hass).boiler_restored is False  # no pick


async def test_vts_real_sensor_wins_over_an_unusable_pick(hass: HomeAssistant) -> None:
    boiler(hass, "off", is_central_boiler_configured=True)
    hass.states.async_set(PICKED, "on", {"restored": True})
    central = read_central(hass, PICKED)
    assert central.boiler_source is BoilerSource.FOUND
    assert central.boiler_on is False
    assert central.boiler_restored is False


async def test_the_vt_boiler_is_the_entity_vts_unique_id_resolves_to(hass: HomeAssistant) -> None:
    orphan(hass)
    assert boundary.is_vt_boiler(hass, BOILER) is True


async def test_the_vt_boiler_is_so_whether_or_not_it_is_really_there(hass: HomeAssistant) -> None:
    boiler(hass, "off", is_central_boiler_configured=True)
    assert boundary.is_vt_boiler(hass, BOILER) is True
    hass.states.async_remove(BOILER)
    assert boundary.is_vt_boiler(hass, BOILER) is True


async def test_a_disabled_vt_boiler_is_still_the_vt_boiler(hass: HomeAssistant) -> None:
    entity_id = disabled_boiler(hass)
    assert boundary.is_vt_boiler(hass, entity_id) is True


async def test_no_other_entity_is_the_vt_boiler(hass: HomeAssistant) -> None:
    orphan(hass)
    hass.states.async_set(PICKED, "on")
    other = register(hass, "binary_sensor", "another_unique_id", "test_other_vt_sensor")
    foreign = register(
        hass, "binary_sensor", BOILER_UNIQUE_ID, "test_foreign_boiler", platform="other_platform"
    )
    for entity_id in (PICKED, OTHER, other, foreign, SELECT, COUNT):
        assert boundary.is_vt_boiler(hass, entity_id) is False, entity_id


WRONG_ENTITY_IDS = [
    None,
    5,
    1.5,
    True,
    [],
    {},
    ("binary_sensor.x",),
    b"binary_sensor.x",
    "",
    " ",
    "nonsense",
    BOILER + "\n",
    BOILER.upper(),
    object(),
]


def wrong_id(value: object) -> str:
    return "object" if type(value) is object else repr(value)


@pytest.mark.parametrize("wrong", WRONG_ENTITY_IDS, ids=wrong_id)
@pytest.mark.parametrize("registered", [True, False], ids=["vt-sensor-registered", "no-vt-sensor"])
async def test_a_wrong_value_is_not_the_vt_boiler_and_never_raises(
    hass: HomeAssistant, wrong: Any, registered: bool
) -> None:
    """Also with no VT sensor in the registry: nothing equals "no entity"."""
    if registered:
        orphan(hass)
    assert boundary.is_vt_boiler(hass, wrong) is False


async def test_without_a_registry_entry_nothing_is_the_vt_boiler(hass: HomeAssistant) -> None:
    hass.states.async_set(BOILER, "on")
    assert boundary.is_vt_boiler(hass, BOILER) is False


async def test_a_registry_that_cannot_be_read_is_not_the_vt_boiler(hass: HomeAssistant) -> None:
    orphan(hass)
    with patch.object(er, "async_get", side_effect=RuntimeError("registry broken")):
        assert boundary.is_vt_boiler(hass, BOILER) is False
        assert boundary.is_vt_boiler(hass, None) is False  # type: ignore[arg-type]
    with patch.object(
        er.EntityRegistry, "async_get_entity_id", side_effect=RuntimeError("lookup broken")
    ):
        assert boundary.is_vt_boiler(hass, BOILER) is False
        assert boundary.is_vt_boiler(hass, None) is False  # type: ignore[arg-type]


async def test_really_there_is_a_real_state_and_no_placeholder(hass: HomeAssistant) -> None:
    hass.states.async_set(PICKED, "off")
    assert boundary.really_there(hass, PICKED) is True
    hass.states.async_set(PICKED, "unavailable")  # really unavailable: a state
    assert boundary.really_there(hass, PICKED) is True
    hass.states.async_set(PICKED, "unavailable", {"restored": True})
    assert boundary.really_there(hass, PICKED) is False
    hass.states.async_set(PICKED, "off", {"restored": False})
    assert boundary.really_there(hass, PICKED) is True
    hass.states.async_remove(PICKED)
    assert boundary.really_there(hass, PICKED) is False
    assert boundary.really_there(hass, OTHER) is False


@pytest.mark.parametrize("wrong", WRONG_ENTITY_IDS, ids=wrong_id)
async def test_really_there_of_a_wrong_value_is_false_and_never_raises(
    hass: HomeAssistant, wrong: Any
) -> None:
    assert boundary.really_there(hass, wrong) is False


async def test_asking_about_an_entity_writes_nothing(hass: HomeAssistant) -> None:
    orphan(hass)
    events: list[Event] = []

    @callback
    def record(event: Event) -> None:
        events.append(event)

    hass.bus.async_listen(MATCH_ALL, record)
    await hass.async_block_till_done()
    states_before = {s.entity_id: (s.state, dict(s.attributes)) for s in hass.states.async_all()}
    registry_before = {e.entity_id for e in er.async_get(hass).entities.values()}
    events.clear()
    for value in (BOILER, PICKED, None, 5):
        boundary.is_vt_boiler(hass, value)  # type: ignore[arg-type]
        boundary.really_there(hass, value)  # type: ignore[arg-type]
    await hass.async_block_till_done()
    assert events == []
    assert {
        s.entity_id: (s.state, dict(s.attributes)) for s in hass.states.async_all()
    } == states_before
    assert {e.entity_id for e in er.async_get(hass).entities.values()} == registry_before
