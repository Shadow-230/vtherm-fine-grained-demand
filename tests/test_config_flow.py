"""The configuration flow: General, then a menu of parts (When to heat, and at the advanced level
Advanced with its sub-menu: other reasons to heat, how many votes start the boiler, small zones),
then "Create" — only when every shown part is confirmed and the whole passes the checks.

Written from plan-0.1 item E2 (§5, §6.3, §8.3) and plan-0.1-j (J.4 "Flow", part M), not from the
code. VT is dressed in Home Assistant (``tests/vt_fakes.py``, ``tests/flows.py``); the flow is
walked as the frontend would walk it. What is checked is what the user is told (the step, the error
on its section or field, the menu's description), what is stored in the entry, and what the runtime
then judges with; texts are read from the translations file, never copied. Every default is read
from the core's dataclasses at run time (the simulation changes them in ``core/params.py`` only).
"""

from __future__ import annotations

import math
import re
from dataclasses import replace
from typing import Any
from unittest.mock import AsyncMock, PropertyMock, patch

import pytest
from homeassistant import config_entries
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType, InvalidData, UnknownFlow
from homeassistant.helpers import entity_registry as er
from homeassistant.util.unit_system import US_CUSTOMARY_SYSTEM
from pytest_homeassistant.common import MockConfigEntry

from custom_components.vtherm_zone_boiler_demand import config_flow as config_flow_module
from custom_components.vtherm_zone_boiler_demand import options as options_module
from custom_components.vtherm_zone_boiler_demand.config_flow import (
    TITLE,
    MenuState,
    VtCheck,
    ZoneBoilerDemandConfigFlow,
    ZonesNote,
    async_checks_text,
    flatten_answers,
    form_schema,
    vt_checks,
    zone_choices,
)
from custom_components.vtherm_zone_boiler_demand.const import DOMAIN
from custom_components.vtherm_zone_boiler_demand.core.params import (
    PUMP_DOMAINS,
    HeatParams,
    HouseParams,
    ZoneParams,
)
from custom_components.vtherm_zone_boiler_demand.options import (
    ALONE,
    CELSIUS,
    FAHRENHEIT,
    FIELDS,
    LEVEL,
    RESTORE,
    OptionError,
    Section,
    Settings,
    Step,
    Unit,
    form_values,
    shown_fields,
    shown_range,
)
from custom_components.vtherm_zone_boiler_demand.runtime import ControlState, ZbdRuntime
from custom_components.vtherm_zone_boiler_demand.vt_boundary import VtBoiler, VtCentral
from custom_components.vtherm_zone_boiler_demand.zones import VtZone
from tests.flows import (
    ERROR_CASES,
    MISSING,
    ZONES,
    check_lines,
    default_of,
    error_text,
    field_label,
    fields,
    main_label,
    menu_label,
    patch_everywhere,
    pick,
    section_options,
    sections_of,
    select_options,
    selector_config,
    selector_text,
    send,
    shown_of,
    suggested_of,
    translations,
    vt_entries_unreadable,
    vt_house,
)
from tests.vt_fakes import (
    ABSENT,
    VT_DOMAIN,
    FakeApi,
    NumberService,
    OtherDecider,
    central_infos,
    decider_api,
    reset_vtherm_api_class,
    store_api,
)

OOR = OptionError.OUT_OF_RANGE.value
NOT_BELOW = OptionError.NOT_BELOW_ON.value
NOT_ABOVE = OptionError.NOT_ABOVE_REACHED.value
SIMPLE_MENU = ["general", "when"]
ADVANCED_PARTS = ["advanced_requests", "advanced_call", "zones", "advanced_heat"]
SUB_MENU = [*ADVANCED_PARTS, "back"]
GRADE = ZoneParams().level2_shortfall_k
FORM_PARTS = ("when", "advanced_requests", "advanced_call")
"""The parts that are forms of settings with the temperature examples (``zones`` is a choice of
zones; the heat page has its own placeholder test)."""


@pytest.fixture(autouse=True)
def _fresh_vt_api_class() -> Any:
    """Each test starts and ends with no Home Assistant remembered by VT's API class."""
    reset_vtherm_api_class()
    yield
    reset_vtherm_api_class()


# --- walking the setup ----------------------------------------------------------------------------


def manager_of(hass: HomeAssistant) -> Any:
    return hass.config_entries.flow


async def start(hass: HomeAssistant) -> Any:
    """The first form (General) of a new setup."""
    return await manager_of(hass).async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})


async def open_menu(hass: HomeAssistant, level: str = "simple") -> Any:
    """Start the setup and confirm General at the given level: the main menu."""
    general = await start(hass)
    menu = await send(manager_of(hass), general, {LEVEL: level})
    assert menu["type"] is FlowResultType.MENU
    assert menu["step_id"] == "menu"
    return menu


async def confirm(hass: HomeAssistant, menu: Any, option: str, answers: Any = None) -> Any:
    """Open one part from a menu and submit it; return what comes next (the menu it came from)."""
    form = await pick(manager_of(hass), menu, option)
    assert form["type"] is FlowResultType.FORM, (option, form)
    return await send(manager_of(hass), form, answers or {})


async def confirm_basics(hass: HomeAssistant, menu: Any) -> Any:
    """When to heat confirmed with what it shows (General was confirmed to get the menu)."""
    return await confirm(hass, menu, "when")


async def confirm_advanced(
    hass: HomeAssistant, menu: Any, answers: dict[str, dict[str, Any]] | None = None
) -> Any:
    """The three Advanced parts (the two forms and the small zones) confirmed through the
    sub-menu; back to the main menu."""
    answers = answers or {}
    sub = await pick(manager_of(hass), menu, "advanced")
    for part in ADVANCED_PARTS:
        sub = await confirm(hass, sub, part, answers.get(part))
        assert sub["type"] is FlowResultType.MENU
        assert sub["step_id"] == "advanced"
    return await pick(manager_of(hass), sub, "back")


async def finish(hass: HomeAssistant, menu: Any) -> Any:
    return await pick(manager_of(hass), menu, "finish")


def entries(hass: HomeAssistant) -> list[Any]:
    return hass.config_entries.async_entries(DOMAIN)


def shown_percent(stored: float) -> float:
    return round(stored * 100, 6)


# --- the path -------------------------------------------------------------------------------------


async def test_the_first_form_is_general_with_the_simple_level_and_a_restore_box(
    hass: HomeAssistant,
) -> None:
    result = await start(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "general"
    assert set(fields(result)) == {LEVEL, RESTORE}
    assert default_of(result, LEVEL) == "simple"
    assert default_of(result, RESTORE) is False
    assert [value for value, _ in select_options(result, LEVEL)] == ["simple", "advanced"]
    # the form fills its defaults for what the frontend leaves out
    assert result["data_schema"]({}) == {LEVEL: "simple", RESTORE: False}
    assert entries(hass) == []


async def test_the_setup_path_creates_the_entry_with_the_settings_in_its_options(
    hass: HomeAssistant,
) -> None:
    menu = await open_menu(hass)
    assert menu["menu_options"] == [*SIMPLE_MENU, "incomplete"]
    menu = await confirm(hass, menu, "when")
    assert menu["type"] is FlowResultType.MENU
    assert menu["step_id"] == "menu"
    assert menu["menu_options"] == [*SIMPLE_MENU, "finish"]
    assert entries(hass) == []  # nothing is created before "Create"
    result = await finish(hass, menu)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == TITLE == "Zone Boiler Demand for Versatile Thermostat"
    assert result["data"] == {}
    assert result["options"] == {"level": "simple", "alone": []}
    await hass.async_block_till_done()
    [entry] = entries(hass)
    assert entry.state is ConfigEntryState.LOADED
    assert entry.data == {}
    assert entry.options == {"level": "simple", "alone": []}
    assert entry.runtime_data.settings == Settings()
    assert manager_of(hass).async_progress() == []


def test_the_flow_class_is_version_one() -> None:
    assert ZoneBoilerDemandConfigFlow.VERSION == 1


async def test_incomplete_opens_the_first_part_not_confirmed(hass: HomeAssistant) -> None:
    menu = await open_menu(hass)
    form = await pick(manager_of(hass), menu, "incomplete")
    assert form["type"] is FlowResultType.FORM
    assert form["step_id"] == "when"
    menu = await send(manager_of(hass), form, {})
    assert menu["menu_options"][-1] == "finish"


def handler_of(hass: HomeAssistant, result: Any) -> Any:
    """The flow object behind an open flow: for steps the flow manager's schema would stop."""
    return manager_of(hass)._progress[result["flow_id"]]


async def test_incomplete_with_every_part_confirmed_shows_the_menu_again(
    hass: HomeAssistant,
) -> None:
    """Not offered by the menu then (it offers "Create"), but a stale click lands on the menu."""
    menu = await confirm_basics(hass, await open_menu(hass))
    assert menu["menu_options"][-1] == "finish"
    again = await handler_of(hass, menu).async_step_incomplete()
    assert again["type"] is FlowResultType.MENU
    assert again["step_id"] == "menu"
    assert again["menu_options"][-1] == "finish"


async def test_the_base_flow_has_no_main_menu_of_its_own() -> None:
    """The main menu is each flow's own; the shared base never shows one."""
    with pytest.raises(NotImplementedError):
        await config_flow_module._Parts._async_main_menu(object())  # type: ignore[arg-type]


def test_a_numeric_field_without_a_range_has_a_selector_without_limits(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A votes field stands outside a section, where the selector carries its range; with no range
    to give it carries none."""
    monkeypatch.setattr(config_flow_module, "shown_range", lambda field, degrees=None: None)
    values = form_values({"level": "advanced", "alone": []}, Step.ADVANCED_CALL)
    form = {"data_schema": form_schema(Step.ADVANCED_CALL, values)}
    for field in FIELDS:
        if field.step is Step.ADVANCED_CALL:
            config = selector_config(form, field.key)
            assert "min" not in config, field.key
            assert "max" not in config, field.key
            assert config["step"] == field.step_size


def test_a_plain_count_has_a_number_selector_without_a_unit() -> None:
    """No field of the table is a bare count today; the form's builder still gives such a number
    no unit text, rather than an empty one."""
    item = next(field for field in FIELDS if field.key == "wait_min")
    bare = replace(item, unit=Unit.COUNT)
    _marker, selector = config_flow_module.field_entry(bare, 5, CELSIUS, ranged=True)
    assert "unit_of_measurement" not in selector.config
    assert "translation_key" not in selector.config
    _marker, minutes = config_flow_module.field_entry(item, 5, CELSIUS, ranged=True)
    assert minutes.config["unit_of_measurement"] == Unit.MINUTES.value


@pytest.mark.parametrize("value", [None, "abc", math.nan, math.inf, True])
def test_an_error_value_that_is_no_finite_number_is_told_as_it_is_and_nothing_crashes(
    value: object,
) -> None:
    """A placeholder the options module gives that is not a finite number (not a bool) is not
    formatted as a number: it is written as text, with no unit, and never raises."""
    text = config_flow_module.error_number(value, "°C", "en")
    assert text == str(value)
    assert "°C" not in text


async def test_an_answer_whose_choice_is_not_a_list_ticks_nothing_and_keeps_the_marks_not_shown(
    hass: HomeAssistant,
) -> None:
    """Home Assistant's schema stops it first; the step itself must still read it as no tick."""
    vt_house(hass)
    _, form = await zones_form(hass)
    menu = await send(manager_of(hass), form, {ALONE: ["zb"]})
    zb = hass.config_entries.async_get_entry("zb")
    assert zb is not None
    hass.config_entries.async_update_entry(
        zb, data={**zb.data, "used_by_controls_central_boiler": False}
    )
    form = await pick(manager_of(hass), menu, "zones")
    assert select_options(form, ALONE) == [("za", "Zone A")]
    flow = handler_of(hass, form)
    for bad in ("za", 5, None, {"za": True}):
        result = await flow.async_step_zones({ALONE: bad})
        assert result["type"] is FlowResultType.MENU
        assert flow._options["alone"] == ["zb"]  # za is not ticked; zb, not shown, stays
        flow._zones_shown = ["za"]  # the form is shown again for the next try


async def test_the_menu_says_what_is_still_to_confirm_and_when_every_part_is(
    hass: HomeAssistant,
) -> None:
    menu = await open_menu(hass)
    state = menu["description_placeholders"]["state"]
    assert state.startswith(selector_text("menu_state", MenuState.LEFT.value))
    assert main_label("config", "when") in state
    assert main_label("config", "general") not in state  # General was just confirmed
    assert "zones" not in menu["menu_options"]  # small zones are an advanced part now
    menu = await confirm(hass, menu, "when")
    assert menu["description_placeholders"]["state"] == selector_text(
        "menu_state", MenuState.READY.value
    )


async def test_going_back_to_a_part_keeps_the_menu_complete(hass: HomeAssistant) -> None:
    menu = await confirm_basics(hass, await open_menu(hass))
    assert menu["menu_options"][-1] == "finish"
    menu = await confirm(hass, menu, "general", {LEVEL: "simple"})
    assert menu["menu_options"][-1] == "finish"


async def test_closing_the_setup_creates_nothing(hass: HomeAssistant) -> None:
    menu = await confirm_basics(hass, await open_menu(hass))
    manager_of(hass).async_abort(menu["flow_id"])
    await hass.async_block_till_done()
    assert entries(hass) == []
    assert manager_of(hass).async_progress() == []


async def test_what_is_typed_in_a_part_is_stored_only_when_it_differs_from_the_default(
    hass: HomeAssistant,
) -> None:
    wait_shown = round(ZoneParams().wait_s / 60 + 1, 6)
    menu = await confirm(
        hass,
        await open_menu(hass),
        "when",
        {"wait_min": wait_shown, "wait_on_k": ZoneParams().wait_on_k},
    )
    result = await finish(hass, menu)
    assert result["options"] == {
        "level": "simple",
        "alone": [],
        "zone": {"wait_s": pytest.approx(ZoneParams().wait_s + 60)},
    }
    await hass.async_block_till_done()
    [entry] = entries(hass)
    assert entry.runtime_data.settings.zone.wait_s == pytest.approx(ZoneParams().wait_s + 60)
    assert entry.runtime_data.settings.zone.wait_on_k == ZoneParams().wait_on_k


# --- advanced -------------------------------------------------------------------------------------


async def test_the_simple_level_has_no_advanced_item(hass: HomeAssistant) -> None:
    menu = await open_menu(hass, "simple")
    assert "advanced" not in menu["menu_options"]


async def test_the_advanced_level_has_one_advanced_item_that_opens_a_sub_menu(
    hass: HomeAssistant,
) -> None:
    menu = await open_menu(hass, "advanced")
    assert menu["menu_options"] == [*SIMPLE_MENU, "advanced", "incomplete"]
    sub = await pick(manager_of(hass), menu, "advanced")
    assert sub["type"] is FlowResultType.MENU
    assert sub["step_id"] == "advanced"
    assert sub["menu_options"] == SUB_MENU
    state = sub["description_placeholders"]["state"]
    assert state.startswith(selector_text("menu_state", MenuState.LEFT.value))
    for part in ADVANCED_PARTS:
        assert menu_label("config", "advanced", part) in state


async def test_each_advanced_part_returns_to_the_sub_menu_and_back_returns_to_the_main_menu(
    hass: HomeAssistant,
) -> None:
    menu = await open_menu(hass, "advanced")
    sub = await pick(manager_of(hass), menu, "advanced")
    for index, part in enumerate(ADVANCED_PARTS):
        form = await pick(manager_of(hass), sub, part)
        assert form["type"] is FlowResultType.FORM
        assert form["step_id"] == part
        sub = await send(manager_of(hass), form, {})
        assert sub["type"] is FlowResultType.MENU
        assert sub["step_id"] == "advanced"
        state = sub["description_placeholders"]["state"]
        if index < len(ADVANCED_PARTS) - 1:
            assert state.startswith(selector_text("menu_state", MenuState.LEFT.value))
            assert menu_label("config", "advanced", part) not in state
            assert menu_label("config", "advanced", ADVANCED_PARTS[-1]) in state
        else:
            assert state == selector_text("menu_state", MenuState.PARTS_DONE.value)
    back = await pick(manager_of(hass), sub, "back")
    assert back["type"] is FlowResultType.MENU
    assert back["step_id"] == "menu"
    assert back["menu_options"] == [*SIMPLE_MENU, "advanced", "incomplete"]


async def test_back_from_the_sub_menu_leaves_the_parts_unconfirmed(hass: HomeAssistant) -> None:
    menu = await confirm_basics(hass, await open_menu(hass, "advanced"))
    assert menu["menu_options"][-1] == "incomplete"
    sub = await pick(manager_of(hass), menu, "advanced")
    back = await pick(manager_of(hass), sub, "back")
    assert back["step_id"] == "menu"
    assert back["menu_options"][-1] == "incomplete"


async def test_finish_is_offered_only_when_every_advanced_part_is_confirmed(
    hass: HomeAssistant,
) -> None:
    menu = await confirm_basics(hass, await open_menu(hass, "advanced"))
    assert menu["menu_options"] == [*SIMPLE_MENU, "advanced", "incomplete"]
    sub = await pick(manager_of(hass), menu, "advanced")
    for part in ADVANCED_PARTS[:-1]:
        sub = await confirm(hass, sub, part)
    menu = await pick(manager_of(hass), sub, "back")
    assert menu["menu_options"][-1] == "incomplete"
    sub = await pick(manager_of(hass), menu, "advanced")
    sub = await confirm(hass, sub, ADVANCED_PARTS[-1])
    menu = await pick(manager_of(hass), sub, "back")
    assert menu["menu_options"] == [*SIMPLE_MENU, "advanced", "finish"]
    assert menu["description_placeholders"]["state"] == selector_text(
        "menu_state", MenuState.READY.value
    )


async def test_incomplete_with_only_an_advanced_part_missing_opens_the_sub_menu(
    hass: HomeAssistant,
) -> None:
    menu = await confirm_basics(hass, await open_menu(hass, "advanced"))
    sub = await pick(manager_of(hass), menu, "advanced")
    for part in ADVANCED_PARTS[:-1]:
        sub = await confirm(hass, sub, part)
    menu = await pick(manager_of(hass), sub, "back")
    opened = await pick(manager_of(hass), menu, "incomplete")
    assert opened["type"] is FlowResultType.MENU
    assert opened["step_id"] == "advanced"
    assert opened["menu_options"] == SUB_MENU


async def test_the_advanced_values_are_stored_in_their_groups_in_the_cores_units(
    hass: HomeAssistant,
) -> None:
    request_on = shown_percent(ZoneParams().request_on) - 1
    call_on = HouseParams().call_on + 0.5
    reached = round(ZoneParams().reached_k / 2, 6)
    assert reached != ZoneParams().reached_k
    menu = await confirm(hass, await open_menu(hass, "advanced"), "when", {"reached_k": reached})
    menu = await confirm_advanced(
        hass,
        menu,
        {
            "advanced_requests": {"request_on_pct": request_on},
            "advanced_call": {"call_on": call_on},
        },
    )
    result = await finish(hass, menu)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["options"] == {
        "level": "advanced",
        "alone": [],
        "zone": {"request_on": pytest.approx(request_on / 100), "reached_k": reached},
        "house": {"call_on": call_on},
    }
    await hass.async_block_till_done()
    [entry] = entries(hass)
    assert entry.runtime_data.settings.house.call_on == call_on
    assert entry.runtime_data.settings.zone.reached_k == reached


async def test_the_power_pair_is_asked_on_the_advanced_requests_page_and_stored_in_the_house(
    hass: HomeAssistant,
) -> None:
    """J.4: the power criterion's pair is advanced now; the stop left empty is the start's share."""
    menu = await confirm_basics(hass, await open_menu(hass, "advanced"))
    menu = await confirm_advanced(hass, menu, {"advanced_requests": {"power_on_w": 3000}})
    result = await finish(hass, menu)
    assert result["options"]["house"] == {"power_on_w": 3000.0, "power_off_w": 2100.0}
    await hass.async_block_till_done()
    [entry] = entries(hass)
    assert entry.runtime_data.settings.house.power_on_w == 3000.0
    assert entry.runtime_data.settings.house.power_off_w == 2100.0


async def test_the_simple_level_asks_only_for_the_cold_zones_shortfall_and_wait(
    hass: HomeAssistant,
) -> None:
    menu = await open_menu(hass, "simple")
    form = await pick(manager_of(hass), menu, "when")
    assert sections_of(form) == {"cold": ["wait_on_k", "wait_min"]}
    assert set(fields(form)) == {"wait_on_k", "wait_min"}


async def test_the_advanced_level_adds_the_end_of_the_requests_in_its_own_section(
    hass: HomeAssistant,
) -> None:
    menu = await open_menu(hass, "advanced")
    form = await pick(manager_of(hass), menu, "when")
    assert sections_of(form) == {"cold": ["wait_on_k", "wait_min"], "reached": ["reached_k"]}


async def test_the_other_reasons_page_has_its_four_sections_in_the_plans_order(
    hass: HomeAssistant,
) -> None:
    menu = await open_menu(hass, "advanced")
    sub = await pick(manager_of(hass), menu, "advanced")
    form = await pick(manager_of(hass), sub, "advanced_requests")
    found = sections_of(form)
    assert list(found) == ["regulator", "slightly_cold", "power", "delays"]
    assert found["regulator"] == [
        "demand_rule",
        "request_on_pct",
        "request_off_pct",
        "lasting",
        "lasting_on_pct",
        "lasting_off_pct",
    ]
    assert found["slightly_cold"] == ["partial_shortfall", "partial_on_k"]
    assert found["power"] == [
        "power_on_w",
        "power_off_w",
        "power_short_on_k",
        "power_short_off_k",
        "call_persist_s",
    ]
    assert found["delays"] == ["opening_s", "zone_persist_s"]
    for name in found:
        assert section_options(form, name) == {"collapsed": False}


async def test_the_votes_page_has_no_sections_and_its_numbers_are_in_votes(
    hass: HomeAssistant,
) -> None:
    menu = await open_menu(hass, "advanced")
    sub = await pick(manager_of(hass), menu, "advanced")
    form = await pick(manager_of(hass), sub, "advanced_call")
    assert sections_of(form) == {}
    assert set(fields(form)) == {"call_on", "call_off"}
    for key in ("call_on", "call_off"):
        config = selector_config(form, key)
        assert config["unit_of_measurement"] == "votes"
        assert config["translation_key"] == "votes"
        assert (config["min"], config["max"]) == shown_range(
            next(f for f in FIELDS if f.key == key)
        )


# --- general_hidden in the setup too --------------------------------------------------------------


async def advanced_value_then_simple(hass: HomeAssistant) -> Any:
    """Advanced level, one advanced value changed, then General back to simple: the main menu."""
    menu = await confirm_basics(hass, await open_menu(hass, "advanced"))
    menu = await confirm_advanced(
        hass, menu, {"advanced_call": {"call_on": HouseParams().call_on + 0.5}}
    )
    return await confirm(hass, menu, "general", {LEVEL: "simple"})


async def test_hidden_advanced_values_are_marked_in_the_menu_and_stay_active(
    hass: HomeAssistant,
) -> None:
    menu = await advanced_value_then_simple(hass)
    assert menu["menu_options"] == ["general_hidden", "when", "finish"]
    assert "advanced" not in menu["menu_options"]
    result = await finish(hass, menu)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["options"]["level"] == "simple"
    assert result["options"]["house"] == {"call_on": HouseParams().call_on + 0.5}


async def test_general_hidden_opens_general_and_its_restore_box_empties_the_advanced_values(
    hass: HomeAssistant,
) -> None:
    menu = await advanced_value_then_simple(hass)
    form = await pick(manager_of(hass), menu, "general_hidden")
    assert form["type"] is FlowResultType.FORM
    assert form["step_id"] == "general"
    menu = await send(manager_of(hass), form, {LEVEL: "simple", RESTORE: True})
    assert menu["menu_options"][0] == "general"
    result = await finish(hass, menu)
    assert result["options"] == {"level": "simple", "alone": []}


async def test_without_hidden_values_the_menu_says_general(hass: HomeAssistant) -> None:
    menu = await open_menu(hass, "simple")
    assert menu["menu_options"][0] == "general"
    assert "general_hidden" not in menu["menu_options"]


async def test_a_ticked_small_zone_hidden_by_the_simple_level_is_marked_in_the_menu(
    hass: HomeAssistant,
) -> None:
    """J.1: ``advanced_stored`` includes ``alone``: the zones' double vote stays active at the
    simple level, so the menu says "General (hidden settings)" and Create still works."""
    vt_house(hass)
    menu = await open_menu(hass, "advanced")
    sub = await pick(manager_of(hass), menu, "advanced")
    sub = await confirm(hass, sub, "zones", {ALONE: ["zb"]})
    menu = await pick(manager_of(hass), sub, "back")
    menu = await confirm(hass, menu, "general", {LEVEL: "simple"})
    assert menu["menu_options"][0] == "general_hidden"
    result = await finish(hass, await confirm(hass, menu, "when"))
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["options"]["alone"] == ["zb"]
    assert result["options"]["level"] == "simple"


async def test_restoring_at_the_simple_level_clears_the_power_pair_and_the_small_zones(
    hass: HomeAssistant,
) -> None:
    vt_house(hass)
    menu = await confirm_basics(hass, await open_menu(hass, "advanced"))
    sub = await pick(manager_of(hass), menu, "advanced")
    sub = await confirm(hass, sub, "zones", {ALONE: ["zb"]})
    sub = await confirm(hass, sub, "advanced_requests", {"power_on_w": 3000})
    sub = await confirm(hass, sub, "advanced_call")
    sub = await confirm(hass, sub, "advanced_heat", {"overrun_min": 10})
    menu = await pick(manager_of(hass), sub, "back")
    menu = await confirm(hass, menu, "general", {LEVEL: "simple", RESTORE: True})
    result = await finish(hass, menu)
    assert result["options"] == {"level": "simple", "alone": []}


# --- every error reached through the flow ---------------------------------------------------------


async def open_part(hass: HomeAssistant, level: str, option: str) -> tuple[Any, Any]:
    """The menu at ``level`` and the form of a part (an advanced part through the sub-menu)."""
    menu = await open_menu(hass, level)
    if option in ADVANCED_PARTS:
        sub = await pick(manager_of(hass), menu, "advanced")
        return sub, await pick(manager_of(hass), sub, option)
    return menu, await pick(manager_of(hass), menu, option)


async def assert_refused(
    hass: HomeAssistant, level: str, option: str, answers: dict[str, Any], errors: dict[str, str]
) -> None:
    """The part, answered wrongly: the same step again with the error on its field, the typed
    values kept as the form's defaults, and nothing created."""
    _, form = await open_part(hass, level, option)
    again = await send(manager_of(hass), form, answers)
    assert again["type"] is FlowResultType.FORM
    assert again["step_id"] == option
    assert again["errors"] == errors
    for key, typed in answers.items():
        shown = default_of(again, key)
        if shown is MISSING:
            shown = suggested_of(again, key)
        if isinstance(typed, float) and math.isnan(typed):
            assert math.isnan(shown), key
        else:
            assert shown == typed, key
    assert entries(hass) == []


@pytest.mark.parametrize(
    ("level", "option", "answers", "errors"),
    [case[1:] for case in ERROR_CASES],
    ids=[case[0] for case in ERROR_CASES],
)
async def test_a_wrong_answer_shows_the_step_again_with_the_error_on_its_field(
    hass: HomeAssistant, level: str, option: str, answers: dict[str, Any], errors: dict[str, str]
) -> None:
    await assert_refused(hass, level, option, answers, errors)


async def test_a_corrected_answer_goes_back_to_the_menu_it_came_from(hass: HomeAssistant) -> None:
    menu, form = await open_part(hass, "advanced", "advanced_call")
    again = await send(manager_of(hass), form, {"call_on": 2.0, "call_off": 2.0})
    assert again["errors"] == {"call_off": NOT_BELOW}
    done = await send(manager_of(hass), again, {"call_on": 2.0, "call_off": 1.5})
    assert done["type"] is FlowResultType.MENU
    assert done["step_id"] == "advanced"
    assert menu["flow_id"] == done["flow_id"]


async def test_the_end_must_stay_below_the_slightly_cold_start_across_the_parts(
    hass: HomeAssistant,
) -> None:
    """M.2: the slightly cold start (an advanced value) confirmed first; When to heat then answers
    an end of the requests that is not below it: the error stands on the end's section, naming the
    start it is not below."""
    menu = await open_menu(hass, "advanced")
    menu = await confirm(hass, menu, "when", {"wait_on_k": 0.7})
    sub = await pick(manager_of(hass), menu, "advanced")
    sub = await confirm(hass, sub, "advanced_requests", {"partial_on_k": 0.4})
    assert sub["type"] is FlowResultType.MENU
    menu = await pick(manager_of(hass), sub, "back")
    form = await pick(manager_of(hass), menu, "when")
    again = await send(manager_of(hass), form, {"wait_on_k": 0.7, "reached_k": 0.4})
    assert again["type"] is FlowResultType.FORM
    assert again["step_id"] == "when"
    assert again["errors"] == {"reached": NOT_BELOW}
    placeholders = again["description_placeholders"]
    assert placeholders["field"] == field_label("config", "when", "reached_k")
    assert placeholders["other"] == field_label("config", "advanced_requests", "partial_on_k")
    # a smaller end goes through
    done = await send(manager_of(hass), again, {"wait_on_k": 0.7, "reached_k": 0.35})
    assert done["type"] is FlowResultType.MENU


async def with_a_later_half(hass: HomeAssistant, menu: Any) -> Any:
    """The main menu once "Slightly cold from" is 0.6 K, over an end of the requests of 0.2 K (its
    default, 0.15 K, is under that end, and the end would be refused)."""
    sub = await pick(manager_of(hass), menu, "advanced")
    sub = await confirm(hass, sub, "advanced_requests", {"partial_on_k": 0.6})
    return await pick(manager_of(hass), sub, "back")


async def test_a_hidden_end_blames_the_cold_zones_shortfall_with_its_value_at_the_simple_level(
    hass: HomeAssistant,
) -> None:
    """M.2: at the simple level the end of the requests is not on the form: a shortfall not above
    it is refused on the cold section, and the text says what the shortfall must exceed."""
    menu = await with_a_later_half(hass, await open_menu(hass, "advanced"))
    menu = await confirm(hass, menu, "when", {"wait_on_k": 0.7, "reached_k": 0.2})
    menu = await confirm(hass, menu, "general", {LEVEL: "simple"})
    form = await pick(manager_of(hass), menu, "when")
    assert set(fields(form)) == {"wait_on_k", "wait_min"}
    again = await send(manager_of(hass), form, {"wait_on_k": 0.2})
    assert again["type"] is FlowResultType.FORM
    assert again["errors"] == {"cold": NOT_ABOVE}
    placeholders = again["description_placeholders"]
    assert placeholders["field"] == field_label("config", "when", "wait_on_k")
    assert placeholders["low"] == "0.2 °C"
    text = error_text("config", NOT_ABOVE, **placeholders)
    assert "{" not in text
    assert "0.2 °C" in text
    assert shown_of(again, "wait_on_k") == 0.2  # what was typed stays
    done = await send(manager_of(hass), again, {"wait_on_k": 0.5})
    assert done["type"] is FlowResultType.MENU


async def test_a_restore_that_clashes_with_when_to_heat_is_refused_on_the_box(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``defaults()`` patched so that restoring would bring back an end of the requests (0.45)
    that the shortfall the user chose (0.4) is not above: refused, naming the box."""
    patched = {
        options_module.Group.ZONE: replace(ZoneParams(), reached_k=0.45),
        options_module.Group.HOUSE: HouseParams(),
        options_module.Group.HEAT: HeatParams(),
    }
    monkeypatch.setattr(options_module, "defaults", lambda: dict(patched))
    menu = await open_menu(hass, "advanced")
    menu = await confirm(hass, menu, "when", {"wait_on_k": 0.4, "reached_k": 0.1})
    assert menu["type"] is FlowResultType.MENU
    form = await pick(manager_of(hass), menu, "general")
    assert form["step_id"] == "general"
    again = await send(manager_of(hass), form, {LEVEL: "simple", RESTORE: True})
    assert again["type"] is FlowResultType.FORM
    assert again["step_id"] == "general"
    assert again["errors"] == {RESTORE: OptionError.RESTORE_CONFLICT.value}
    # nothing was changed by the refusal: without the tick the flow goes on
    unticked = await send(manager_of(hass), again, {LEVEL: "advanced", RESTORE: False})
    assert unticked["type"] is FlowResultType.MENU
    assert entries(hass) == []


async def test_a_number_beyond_its_selectors_limit_is_refused_by_home_assistant(
    hass: HomeAssistant,
) -> None:
    """Outside a section (the votes page) the selector carries its range: Home Assistant's own
    message (English), not the plugin's: ``InvalidData``, and the flow is still at that step."""
    _, form = await open_part(hass, "advanced", "advanced_call")
    votes = shown_range(next(f for f in FIELDS if f.key == "call_on"))
    assert votes is not None
    for bad in (votes[1] + 1, votes[0] - 1, math.inf, -math.inf):
        with pytest.raises(InvalidData):
            await send(manager_of(hass), form, {"call_on": bad})
        assert manager_of(hass).async_get(form["flow_id"])["step_id"] == "advanced_call"
    assert entries(hass) == []
    # a value inside the limits still goes through
    done = await send(manager_of(hass), form, {"call_on": votes[0]})
    assert done["type"] is FlowResultType.MENU


@pytest.mark.parametrize("which", ["above", "below", "inf", "-inf"])
async def test_a_number_beyond_its_range_inside_a_section_is_refused_by_the_plugin(
    hass: HomeAssistant, which: str
) -> None:
    """J.1: inside a section the selector has no range, so the plugin's own error stands on the
    section, in the user's words; no ``InvalidData``."""
    _, form = await open_part(hass, "simple", "when")
    wait = shown_range(next(f for f in FIELDS if f.key == "wait_min"))
    assert wait is not None
    bad = {"above": wait[1] + 1, "below": wait[0] - 1, "inf": math.inf, "-inf": -math.inf}[which]
    again = await send(manager_of(hass), form, {"wait_min": bad})
    assert again["type"] is FlowResultType.FORM
    assert again["errors"] == {"cold": OOR}
    assert again["description_placeholders"]["low"] == f"{wait[0]:g} min"
    assert again["description_placeholders"]["high"] == f"{wait[1]:g} min"
    assert entries(hass) == []


async def test_a_refused_part_does_not_unconfirm_the_others(hass: HomeAssistant) -> None:
    menu = await confirm(hass, await open_menu(hass, "advanced"), "when")
    sub = await pick(manager_of(hass), menu, "advanced")
    sub = await confirm(hass, sub, "advanced_call")
    form = await pick(manager_of(hass), sub, "advanced_requests")
    again = await send(manager_of(hass), form, {"power_off_w": 2000})
    assert again["errors"] == {"power": OptionError.POWER_OFF_WITHOUT_ON.value}
    sub = await send(manager_of(hass), again, {})  # the stop is left empty: nothing asked
    assert sub["type"] is FlowResultType.MENU
    assert sub["step_id"] == "advanced"
    sub = await confirm(hass, sub, "advanced_heat")
    sub = await confirm(hass, sub, "zones")
    menu = await pick(manager_of(hass), sub, "back")
    assert menu["menu_options"][-1] == "finish"  # When to heat stayed confirmed throughout


# --- "Create" checks everything again -------------------------------------------------------------


async def test_create_never_opens_a_step_the_menus_do_not_offer(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch
) -> None:
    """At the simple level an error in a hidden advanced value opens General, which says so."""
    menu = await confirm_basics(hass, await open_menu(hass, "simple"))
    patch_everywhere(monkeypatch, "all_errors", lambda options: {"call_off": NOT_BELOW})
    result = await finish(hass, menu)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "general"
    assert result["errors"] == {LEVEL: OptionError.HIDDEN_CONFLICT.value}
    assert entries(hass) == []


async def test_create_opens_the_advanced_part_that_can_fix_it_at_the_advanced_level(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch
) -> None:
    menu = await confirm_basics(hass, await open_menu(hass, "advanced"))
    menu = await confirm_advanced(hass, menu)
    active = {"on": True}
    patch_everywhere(
        monkeypatch,
        "all_errors",
        lambda options: {"call_off": NOT_BELOW} if active["on"] else {},
    )
    result = await finish(hass, menu)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "advanced_call"
    assert result["errors"] == {"call_off": NOT_BELOW}
    assert entries(hass) == []
    active["on"] = False
    done = await send(manager_of(hass), result, {})
    assert done["type"] is FlowResultType.MENU
    assert done["step_id"] == "advanced"


async def test_create_opens_small_zones_when_the_problem_is_there_at_the_advanced_level(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Small zones is an advanced part (under Advanced): at the advanced level a problem named
    there opens that form, with its error, and the entry is not created."""
    menu = await confirm_advanced(
        hass, await confirm_basics(hass, await open_menu(hass, "advanced"))
    )
    patch_everywhere(
        monkeypatch,
        "first_problem",
        lambda options: (Step.ZONES, {ALONE: OptionError.OUT_OF_RANGE.value}),
    )
    result = await finish(hass, menu)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "zones"  # the form itself has no field an error could stand on
    assert entries(hass) == []


async def test_create_shows_general_when_first_problem_names_a_hidden_step(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Plan §8.3, read literally: ``first_problem`` patched to an advanced step at the simple
    level never opens that step; the General form with ``HIDDEN_CONFLICT`` is shown."""
    menu = await confirm_basics(hass, await open_menu(hass, "simple"))
    patch_everywhere(
        monkeypatch,
        "first_problem",
        lambda options: (Step.ADVANCED_CALL, {"call_off": NOT_BELOW}),
    )
    result = await finish(hass, menu)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "general"
    assert result["errors"] == {LEVEL: OptionError.HIDDEN_CONFLICT.value}
    assert entries(hass) == []


async def test_create_remaps_an_end_error_onto_the_cold_zones_shortfall_at_the_simple_level(
    hass: HomeAssistant,
) -> None:
    """A hidden end the cold zone's shortfall is not above: the shortfall is the one the user can
    change, so the error stands on it (on the cold section)."""
    menu = await with_a_later_half(hass, await open_menu(hass, "advanced"))
    menu = await confirm(hass, menu, "when", {"wait_on_k": 0.7, "reached_k": 0.2})
    sub = await pick(manager_of(hass), menu, "advanced")
    for part in ADVANCED_PARTS:
        sub = await confirm(hass, sub, part)
    menu = await pick(manager_of(hass), sub, "back")
    menu = await confirm(hass, menu, "general", {LEVEL: "simple"})
    flow = handler_of(hass, menu)
    flow._options = {**flow._options, "zone": {**flow._options["zone"], "wait_on_k": 0.2}}
    result = await finish(hass, menu)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "when"
    assert result["errors"] == {"cold": NOT_ABOVE}
    assert result["description_placeholders"]["low"] == "0.2 °C"
    assert entries(hass) == []


async def test_create_names_the_end_itself_at_the_advanced_level(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch
) -> None:
    menu = await confirm_advanced(
        hass, await confirm_basics(hass, await open_menu(hass, "advanced"))
    )
    patch_everywhere(monkeypatch, "all_errors", lambda options: {"reached_k": NOT_BELOW})
    result = await finish(hass, menu)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "when"
    assert result["errors"] == {"reached": NOT_BELOW}


async def test_create_with_a_hidden_clash_the_flow_cannot_fix_shows_general(
    hass: HomeAssistant,
) -> None:
    """The real checks, no patching: at the simple level a hidden end and a hidden start clash,
    and no shown form can fix them; General says so."""
    menu = await with_a_later_half(hass, await open_menu(hass, "advanced"))
    menu = await confirm(hass, menu, "when", {"wait_on_k": 0.7, "reached_k": 0.2})
    sub = await pick(manager_of(hass), menu, "advanced")
    sub = await confirm(hass, sub, "advanced_requests", {"partial_on_k": 0.4})
    sub = await confirm(hass, sub, "advanced_call")
    sub = await confirm(hass, sub, "advanced_heat")
    sub = await confirm(hass, sub, "zones")
    menu = await pick(manager_of(hass), sub, "back")
    menu = await confirm(hass, menu, "general", {LEVEL: "simple"})
    flow = handler_of(hass, menu)
    flow._options = {
        **flow._options,
        "zone": {**flow._options["zone"], "partial_on_k": 0.2},
    }
    result = await finish(hass, menu)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "general"
    assert result["errors"] == {LEVEL: OptionError.HIDDEN_CONFLICT.value}
    assert entries(hass) == []


# --- the units, the sections and the errors' placeholders -----------------------------------------


def used_placeholders(step: str) -> set[str]:
    """The ``{names}`` the translated texts of a config step use (its description, and those of
    its sections and fields)."""
    node = translations()["config"]["step"][step]
    texts = [node.get("description", ""), *node.get("data_description", {}).values()]
    for part in node.get("sections", {}).values():
        texts += [part.get("description", ""), *part.get("data_description", {}).values()]
    return {name for text in texts for name in placeholders_of(text)}


@pytest.mark.parametrize("part", FORM_PARTS)
async def test_a_form_of_settings_hands_over_every_placeholder_its_texts_use(
    hass: HomeAssistant, part: str
) -> None:
    """Without an error the four error placeholders are empty texts, never missing; the others are
    filled, never left as ``{name}``."""
    _, form = await open_part(hass, "advanced", part)
    given = form["description_placeholders"]
    assert used_placeholders(part) <= set(given)
    assert {"field", "other", "low", "high"} <= set(given)
    assert [given[name] for name in ("field", "other", "low", "high")] == ["", "", "", ""]
    for name, value in given.items():
        assert isinstance(value, str), name
        assert "{" not in value, name
    for name in ("gap", "setpoint", "from", "very_cold"):
        assert given[name], name


async def test_the_examples_are_in_celsius_for_a_metric_installation(hass: HomeAssistant) -> None:
    form = await pick(manager_of(hass), await open_menu(hass), "when")
    given = form["description_placeholders"]
    assert given["setpoint"] == "21 °C"
    assert given["gap"] == f"{ZoneParams().wait_on_k:g} °C"
    assert given["very_cold"] == f"{GRADE:g} °C"
    assert given["from"].endswith(" °C")
    assert given["very_cold_min"] == f"{ZoneParams().level_s / 60:g}"


async def test_the_examples_are_in_fahrenheit_for_a_us_installation(hass: HomeAssistant) -> None:
    hass.config.units = US_CUSTOMARY_SYSTEM
    form = await pick(manager_of(hass), await open_menu(hass), "when")
    given = form["description_placeholders"]
    assert given["setpoint"] == "70 °F"
    assert float(given["gap"].split()[0]) == pytest.approx(ZoneParams().wait_on_k * 1.8, abs=0.005)
    assert float(given["very_cold"].split()[0]) == pytest.approx(GRADE * 1.8, abs=0.005)
    for name in ("gap", "from", "very_cold"):
        assert given[name].endswith(" °F"), name
    assert "°C" not in "".join(given.values())


async def test_the_examples_use_the_decimal_comma_in_polish(hass: HomeAssistant) -> None:
    hass.config.language = "pl"
    hass.config.units = US_CUSTOMARY_SYSTEM
    form = await pick(manager_of(hass), await open_menu(hass), "when")
    given = form["description_placeholders"]
    assert "." not in given["gap"] + given["very_cold"] + given["from"]
    assert "," in given["very_cold"]


async def test_a_form_is_shown_in_fahrenheit_and_an_answer_is_stored_in_kelvin(
    hass: HomeAssistant,
) -> None:
    """C: a difference is shown times 1.8 with no offset, stored as the kelvin number."""
    hass.config.units = US_CUSTOMARY_SYSTEM
    menu = await open_menu(hass)
    form = await pick(manager_of(hass), menu, "when")
    assert shown_of(form, "wait_on_k") == round(ZoneParams().wait_on_k * 1.8, 2)
    config = selector_config(form, "wait_on_k")
    assert config["unit_of_measurement"] == "°F"
    assert config["step"] == 0.01
    menu = await send(manager_of(hass), form, {"wait_on_k": 0.9})
    result = await finish(hass, menu)
    assert result["options"]["zone"]["wait_on_k"] == pytest.approx(0.5, abs=1e-4)


async def test_a_form_saved_unchanged_in_fahrenheit_stores_nothing_new(
    hass: HomeAssistant,
) -> None:
    hass.config.units = US_CUSTOMARY_SYSTEM
    form = await pick(manager_of(hass), await open_menu(hass), "when")
    menu = await send(manager_of(hass), form, {})
    result = await finish(hass, menu)
    assert result["options"] == {"level": "simple", "alone": []}


async def test_an_answer_is_read_in_the_unit_of_the_form_that_was_shown(
    hass: HomeAssistant,
) -> None:
    """Home Assistant's unit changes between showing the form and its submit: the typed number is
    still in the unit the form showed."""
    form = await pick(manager_of(hass), await open_menu(hass), "when")  # shown in °C
    hass.config.units = US_CUSTOMARY_SYSTEM
    menu = await send(manager_of(hass), form, {"wait_on_k": 0.5})
    result = await finish(hass, menu)
    assert result["options"]["zone"]["wait_on_k"] == 0.5


async def test_after_an_error_the_typed_values_are_shown_again_in_the_current_unit(
    hass: HomeAssistant,
) -> None:
    form = await pick(manager_of(hass), await open_menu(hass), "when")  # shown in °C
    hass.config.units = US_CUSTOMARY_SYSTEM
    again = await send(manager_of(hass), form, {"wait_on_k": 0.5, "wait_min": math.nan})
    assert again["errors"] == {"cold": OOR}
    assert shown_of(again, "wait_on_k") == 0.9  # 0.5 K, typed in °C, shown in °F now
    assert math.isnan(shown_of(again, "wait_min"))
    assert selector_config(again, "wait_on_k")["unit_of_measurement"] == "°F"
    # the next answer is read in °F
    done = await send(manager_of(hass), again, {"wait_on_k": 0.9, "wait_min": 10})
    assert done["type"] is FlowResultType.MENU
    result = await finish(hass, done)
    assert result["options"]["zone"]["wait_on_k"] == pytest.approx(0.5, abs=1e-4)


@pytest.mark.parametrize("unit", ["metric", "us"])
async def test_an_error_names_its_numbers_in_the_users_unit(hass: HomeAssistant, unit: str) -> None:
    if unit == "us":
        hass.config.units = US_CUSTOMARY_SYSTEM
    _, form = await open_part(hass, "advanced", "when")
    again = await send(manager_of(hass), form, {"wait_on_k": math.nan})
    assert again["errors"] == {"cold": OOR}
    given = again["description_placeholders"]
    symbol = "°F" if unit == "us" else "°C"
    field = next(f for f in FIELDS if f.key == "wait_on_k")
    low, high = shown_range(field, degrees=FAHRENHEIT if unit == "us" else CELSIUS) or (0, 0)
    assert given["field"] == field_label("config", "when", "wait_on_k")
    assert given["low"] == f"{low:g} {symbol}"
    assert given["high"] == f"{high:g} {symbol}"
    text = error_text("config", OOR, **given)
    assert "{" not in text
    assert given["low"] in text
    assert given["high"] in text


async def test_an_error_names_its_numbers_with_the_decimal_comma_in_polish(
    hass: HomeAssistant,
) -> None:
    hass.config.language = "pl"
    hass.config.units = US_CUSTOMARY_SYSTEM
    _, form = await open_part(hass, "advanced", "when")
    again = await send(manager_of(hass), form, {"wait_on_k": math.nan})
    assert again["description_placeholders"]["low"] == "0,36 °F"
    assert again["description_placeholders"]["high"] == "3,6 °F"
    assert again["description_placeholders"]["field"] == field_label(
        "config", "when", "wait_on_k", "pl"
    )


async def test_a_pair_error_names_the_partner_by_its_label(hass: HomeAssistant) -> None:
    _, form = await open_part(hass, "advanced", "advanced_call")
    again = await send(manager_of(hass), form, {"call_on": 2.0, "call_off": 2.0})
    given = again["description_placeholders"]
    assert given["field"] == field_label("config", "advanced_call", "call_off")
    assert given["other"] == field_label("config", "advanced_call", "call_on")
    assert error_text("config", NOT_BELOW, **given) == (
        f"“{given['field']}” must be less than “{given['other']}”."
    )


async def test_the_power_start_error_gives_its_smallest_value_in_watts(
    hass: HomeAssistant,
) -> None:
    _, form = await open_part(hass, "advanced", "advanced_requests")
    again = await send(manager_of(hass), form, {"power_on_w": 1})
    assert again["errors"] == {"power": OptionError.POWER_ON_TOO_LOW.value}
    given = again["description_placeholders"]
    assert given["low"] == "2 W"
    assert given["field"] == field_label("config", "advanced_requests", "power_on_w")


async def test_only_the_first_error_in_page_order_is_shown_under_its_section(
    hass: HomeAssistant,
) -> None:
    """J.1: two sections wrong at once: the one first on the page is shown, then the other once
    the first is put right (a form has one set of placeholders)."""
    _, form = await open_part(hass, "advanced", "advanced_requests")
    wrong = {"power_on_w": 1, "opening_s": math.nan, "request_on_pct": 50, "request_off_pct": 50}
    first = await send(manager_of(hass), form, wrong)
    assert first["errors"] == {"regulator": NOT_BELOW}  # the regulator is first on the page
    second = await send(manager_of(hass), first, {**wrong, "request_off_pct": 40})
    assert second["errors"] == {"power": OptionError.POWER_ON_TOO_LOW.value}
    third = await send(
        manager_of(hass), second, {**wrong, "request_off_pct": 40, "power_on_w": 3000}
    )
    assert third["errors"] == {"delays": OOR}
    assert third["description_placeholders"]["field"] == field_label(
        "config", "advanced_requests", "opening_s"
    )
    # nothing was stored on the way
    assert entries(hass) == []


async def test_a_field_outside_a_section_has_its_error_on_the_field(hass: HomeAssistant) -> None:
    _, form = await open_part(hass, "advanced", "advanced_call")
    again = await send(manager_of(hass), form, {"call_on": 2.0, "call_off": 2.0})
    assert list(again["errors"]) == ["call_off"]  # the votes page has no section


async def test_the_typed_values_of_every_section_are_kept_after_an_error(
    hass: HomeAssistant,
) -> None:
    _, form = await open_part(hass, "advanced", "advanced_requests")
    typed = {
        "request_on_pct": 50,
        "request_off_pct": 50,
        "partial_on_k": 0.6,
        "power_short_on_k": 0.4,
        "opening_s": 60,
        "zone_persist_s": 30,
    }
    again = await send(manager_of(hass), form, typed)
    assert again["errors"] == {"regulator": NOT_BELOW}
    for key, value in typed.items():
        assert shown_of(again, key) == value, key
    # the flags typed are kept as typed
    flags = {"demand_rule": False, "lasting": True, "partial_shortfall": False}
    again = await send(manager_of(hass), again, {**typed, **flags})
    for key, value in flags.items():
        assert shown_of(again, key) is value, key


async def test_the_power_pair_left_empty_stays_empty_after_an_error(hass: HomeAssistant) -> None:
    _, form = await open_part(hass, "advanced", "advanced_requests")
    again = await send(manager_of(hass), form, {"request_on_pct": 50, "request_off_pct": 50})
    assert suggested_of(again, "power_on_w") is MISSING
    assert suggested_of(again, "power_off_w") is MISSING


async def test_an_answer_for_a_field_the_level_hides_changes_nothing_and_is_no_error(
    hass: HomeAssistant,
) -> None:
    """J.4 "per level", through the step itself (the schema would stop a field the form lacks):
    an answer naming ``reached_k`` at the simple level is ignored."""
    menu = await open_menu(hass, "simple")
    form = await pick(manager_of(hass), menu, "when")
    flow = handler_of(hass, form)
    result = await flow.async_step_when(
        {"cold": {"wait_on_k": 0.5, "wait_min": 10}, "reached": {"reached_k": math.nan}}
    )
    assert result["type"] is FlowResultType.MENU
    assert "reached_k" not in flow._options.get("zone", {})
    assert flow._options["zone"]["wait_on_k"] == 0.5


async def test_the_advanced_pages_at_the_simple_level_store_nothing_whatever_is_sent(
    hass: HomeAssistant,
) -> None:
    menu = await confirm_basics(hass, await open_menu(hass, "simple"))
    flow = handler_of(hass, menu)
    before = dict(flow._options)
    for step, answers in (
        ("advanced_requests", {"power": {"power_on_w": 3000}, "regulator": {"lasting": True}}),
        ("advanced_call", {"call_on": 5.0, "call_off": 5.0}),
    ):
        result = await getattr(flow, f"async_step_{step}")(answers)
        assert result["type"] is FlowResultType.MENU, step
    assert flow._options == before


async def test_an_error_on_a_key_the_form_does_not_show_is_shown_as_it_is(
    hass: HomeAssistant,
) -> None:
    """Defensive: errors "Create" hands over for a key the form lacks are not lost."""
    menu = await open_menu(hass, "simple")
    flow = handler_of(hass, menu)
    flow._pending[Step.WHEN] = {"nonsense": OOR}
    result = await flow.async_step_when()
    assert result["errors"] == {"nonsense": OOR}
    assert result["description_placeholders"]["field"] == ""


# --- zones ----------------------------------------------------------------------------------------


async def zones_form(hass: HomeAssistant) -> tuple[Any, Any]:
    """The Small zones form (an advanced part: through the Advanced sub-menu); the sub-menu."""
    menu = await open_menu(hass, "advanced")
    sub = await pick(manager_of(hass), menu, "advanced")
    return sub, await pick(manager_of(hass), sub, "zones")


async def finish_from_zones(hass: HomeAssistant, sub: Any) -> Any:
    """From the sub-menu the Small zones form returned to: the other advanced parts and When to
    heat confirmed with what they show, then "Create"."""
    for part in ("advanced_requests", "advanced_call", "advanced_heat"):
        sub = await confirm(hass, sub, part)
    menu = await pick(manager_of(hass), sub, "back")
    return await finish(hass, await confirm(hass, menu, "when"))


async def test_zones_offers_the_counted_zones_by_title_not_the_others(hass: HomeAssistant) -> None:
    """Two counted (titled out of order), one not counted, the central configuration: the offer is
    the two, by label, their values the entries' ids."""
    vt_house(hass, (("zb", "Zone B", True), ("za", "Zone A", True), ("zc", "Zone C", False)))
    _, form = await zones_form(hass)
    assert form["type"] is FlowResultType.FORM
    assert form["step_id"] == "zones"
    assert set(fields(form)) == {ALONE}
    assert select_options(form, ALONE) == [("za", "Zone A"), ("zb", "Zone B")]
    assert selector_config(form, ALONE)["multiple"] is True
    assert form["description_placeholders"]["note"] == selector_text(
        "zones_note", ZonesNote.SOME.value
    )
    assert suggested_of(form, ALONE) == []


async def test_zones_are_sorted_by_title_whatever_the_case_and_the_ids(hass: HomeAssistant) -> None:
    vt_house(hass, (("a1", "zone b", True), ("z9", "Zone A", True), ("m5", "zone c", True)))
    _, form = await zones_form(hass)
    assert [label for _, label in select_options(form, ALONE)] == ["Zone A", "zone b", "zone c"]


async def test_a_ticked_zone_is_stored_as_alone_and_reaches_the_runtime(
    hass: HomeAssistant,
) -> None:
    vt_house(hass)
    _, form = await zones_form(hass)
    menu = await send(manager_of(hass), form, {ALONE: ["zb"]})
    assert menu["type"] is FlowResultType.MENU
    assert menu["step_id"] == "advanced"  # back to the sub-menu it came from
    # reopened, the choice is shown as ticked
    again = await pick(manager_of(hass), menu, "zones")
    assert suggested_of(again, ALONE) == ["zb"]
    menu = await send(manager_of(hass), again, {ALONE: ["zb"]})
    result = await finish_from_zones(hass, menu)
    assert result["options"]["alone"] == ["zb"]
    await hass.async_block_till_done()
    [entry] = entries(hass)
    assert entry.runtime_data.settings.alone == frozenset({"zb"})


async def test_unticking_everything_leaves_the_key_out_and_stores_an_empty_choice(
    hass: HomeAssistant,
) -> None:
    vt_house(hass)
    _, form = await zones_form(hass)
    menu = await send(manager_of(hass), form, {ALONE: ["za", "zb"]})
    again = await pick(manager_of(hass), menu, "zones")
    menu = await send(manager_of(hass), again, {})  # the frontend leaves a cleared field out
    result = await finish_from_zones(hass, menu)
    assert result["options"]["alone"] == []


async def test_both_ticked_zones_are_stored_sorted(hass: HomeAssistant) -> None:
    vt_house(hass)
    _, form = await zones_form(hass)
    menu = await send(manager_of(hass), form, {ALONE: ["zb", "za"]})
    result = await finish_from_zones(hass, menu)
    assert result["options"]["alone"] == ["za", "zb"]


@pytest.mark.parametrize("bad", ["zc", "central", "nope", ""], ids=repr)
async def test_a_zone_that_is_not_offered_is_refused_by_the_selector(
    hass: HomeAssistant, bad: str
) -> None:
    """Negative: a zone VT does not count, VT's central configuration, an id nobody has."""
    vt_house(hass)
    _, form = await zones_form(hass)
    with pytest.raises(InvalidData):
        await send(manager_of(hass), form, {ALONE: [bad]})
    assert manager_of(hass).async_get(form["flow_id"])["step_id"] == "zones"
    assert entries(hass) == []


@pytest.mark.parametrize("bad", ["za", 5, None, {"za": 1}], ids=repr)
async def test_a_choice_that_is_not_a_list_is_refused_by_the_selector(
    hass: HomeAssistant, bad: Any
) -> None:
    vt_house(hass)
    _, form = await zones_form(hass)
    with pytest.raises(InvalidData):
        await send(manager_of(hass), form, {ALONE: bad})


async def test_with_no_counted_zone_the_form_has_no_field_and_says_why(
    hass: HomeAssistant,
) -> None:
    vt_house(hass, (("zc", "Zone C", False),))
    _, form = await zones_form(hass)
    assert form["type"] is FlowResultType.FORM
    assert form["step_id"] == "zones"
    assert form.get("data_schema") is None
    assert form["description_placeholders"]["note"] == selector_text(
        "zones_note", ZonesNote.NONE.value
    )
    menu = await send(manager_of(hass), form, {})
    assert menu["type"] is FlowResultType.MENU
    result = await finish_from_zones(hass, menu)
    assert result["options"]["alone"] == []


async def test_with_no_thermostat_at_all_the_form_has_no_field(hass: HomeAssistant) -> None:
    vt_house(hass, ())
    _, form = await zones_form(hass)
    assert form.get("data_schema") is None
    assert form["description_placeholders"]["note"] == selector_text(
        "zones_note", ZonesNote.NONE.value
    )


async def test_when_vts_thermostats_cannot_be_read_the_form_has_no_field_and_says_so(
    hass: HomeAssistant,
) -> None:
    vt_house(hass)
    sub = await pick(manager_of(hass), await open_menu(hass, "advanced"), "advanced")
    with vt_entries_unreadable(hass):
        form = await pick(manager_of(hass), sub, "zones")
        assert form.get("data_schema") is None
        assert form["description_placeholders"]["note"] == selector_text(
            "zones_note", ZonesNote.UNREADABLE.value
        )
        menu = await send(manager_of(hass), form, {})
    assert menu["type"] is FlowResultType.MENU


@pytest.mark.parametrize("with_entries", [True, False], ids=["vt-entries", "no-entries"])
async def test_with_vt_not_loaded_the_form_has_no_field_and_the_checks_are_one_line(
    hass: HomeAssistant, with_entries: bool
) -> None:
    vt_house(hass, ZONES if with_entries else (), loaded=False)
    menu = await open_menu(hass, "advanced")
    assert menu["description_placeholders"]["checks"] == check_lines(("vt_missing", {}))
    sub = await pick(manager_of(hass), menu, "advanced")
    form = await pick(manager_of(hass), sub, "zones")
    assert form.get("data_schema") is None
    assert form["description_placeholders"]["note"] == selector_text(
        "zones_note", ZonesNote.VT_MISSING.value
    )
    menu = await send(manager_of(hass), form, {})
    assert menu["type"] is FlowResultType.MENU


async def test_a_choice_survives_a_form_with_nothing_to_offer(hass: HomeAssistant) -> None:
    """Confirming a form that has no field keeps the earlier choice: no zone counted any more
    while the thermostat is still there, VT's entries unreadable, VT not loaded."""
    vt_house(hass)
    _, form = await zones_form(hass)
    menu = await send(manager_of(hass), form, {ALONE: ["zb"]})
    for entry_id in ("za", "zb"):
        entry = hass.config_entries.async_get_entry(entry_id)
        assert entry is not None
        hass.config_entries.async_update_entry(
            entry, data={**entry.data, "used_by_controls_central_boiler": False}
        )
    form = await pick(manager_of(hass), menu, "zones")
    assert form.get("data_schema") is None
    menu = await send(manager_of(hass), form, {})
    with vt_entries_unreadable(hass):
        form = await pick(manager_of(hass), menu, "zones")
        menu = await send(manager_of(hass), form, {})
    if VT_DOMAIN in hass.config.components:
        hass.config.components.remove(VT_DOMAIN)
    form = await pick(manager_of(hass), menu, "zones")
    assert form.get("data_schema") is None
    menu = await send(manager_of(hass), form, {})
    result = await finish_from_zones(hass, menu)
    assert result["options"]["alone"] == ["zb"]


async def test_a_zone_vt_no_longer_counts_stays_ticked_and_comes_back_when_counted_again(
    hass: HomeAssistant,
) -> None:
    vt_house(hass)
    _, form = await zones_form(hass)
    menu = await send(manager_of(hass), form, {ALONE: ["zb"]})
    entry = hass.config_entries.async_get_entry("zb")
    assert entry is not None
    original = dict(entry.data)
    hass.config_entries.async_update_entry(
        entry, data={**original, "used_by_controls_central_boiler": False}
    )
    form = await pick(manager_of(hass), menu, "zones")
    assert select_options(form, ALONE) == [("za", "Zone A")]  # zb left the list …
    menu = await send(manager_of(hass), form, {ALONE: ["za"]})
    hass.config_entries.async_update_entry(entry, data=original)
    back = await pick(manager_of(hass), menu, "zones")
    assert ("zb", "Zone B") in select_options(back, ALONE)
    assert sorted(suggested_of(back, ALONE)) == ["za", "zb"]  # … and is still marked
    menu = await send(manager_of(hass), back, {ALONE: ["za", "zb"]})
    result = await finish_from_zones(hass, menu)
    assert result["options"]["alone"] == ["za", "zb"]


async def test_a_mark_is_kept_when_the_form_shown_had_no_field_and_the_zone_is_counted_by_submit(
    hass: HomeAssistant,
) -> None:
    """The form is read against what it showed: it offered nothing (zb no longer counted), so
    submitting it is no "untick" of zb even though VT counts zb again by then."""
    vt_house(hass, (("zb", "Zone B", True),))
    _, form = await zones_form(hass)
    menu = await send(manager_of(hass), form, {ALONE: ["zb"]})
    zb = hass.config_entries.async_get_entry("zb")
    assert zb is not None
    original = dict(zb.data)
    hass.config_entries.async_update_entry(
        zb, data={**original, "used_by_controls_central_boiler": False}
    )
    form = await pick(manager_of(hass), menu, "zones")
    assert form.get("data_schema") is None
    hass.config_entries.async_update_entry(zb, data=original)
    menu = await send(manager_of(hass), form, {})
    result = await finish_from_zones(hass, menu)
    assert result["options"]["alone"] == ["zb"]


async def test_a_zone_unticked_on_the_form_shown_is_unticked_though_vt_is_gone_by_submit(
    hass: HomeAssistant,
) -> None:
    vt_house(hass)
    _, form = await zones_form(hass)
    menu = await send(manager_of(hass), form, {ALONE: ["zb"]})
    form = await pick(manager_of(hass), menu, "zones")
    assert select_options(form, ALONE) == [("za", "Zone A"), ("zb", "Zone B")]
    with vt_entries_unreadable(hass):
        menu = await send(manager_of(hass), form, {ALONE: ["za"]})
    assert menu["type"] is FlowResultType.MENU
    result = await finish_from_zones(hass, menu)
    assert result["options"]["alone"] == ["za"]


async def test_a_zone_whose_thermostat_is_gone_is_dropped(hass: HomeAssistant) -> None:
    vt_house(hass)
    _, form = await zones_form(hass)
    menu = await send(manager_of(hass), form, {ALONE: ["zb"]})
    hass.config_entries._entries.pop("zb")
    form = await pick(manager_of(hass), menu, "zones")
    assert select_options(form, ALONE) == [("za", "Zone A")]
    menu = await send(manager_of(hass), form, {})
    result = await finish_from_zones(hass, menu)
    assert result["options"]["alone"] == []


# --- the checks of VT in the menu -----------------------------------------------------------------

COUNTED_OF_THREE = ("zones_counted", {"counted": "2", "total": "3"})
VT_FOUND = ("vt_found", {})
BOILER_FOUND = ("boiler_found", {})
SET_1_0 = ("thresholds_set", {"count": "1", "power": "0"})
UNKNOWN = ("thresholds_unknown", {})
CHECK_CASES: list[tuple[str, dict[str, Any], list[tuple[str, dict[str, str]]]]] = [
    ("vt-missing", {"loaded": False}, [("vt_missing", {})]),
    # before VT has made any link there is nothing to tell the commands from: no line, no verdict
    ("no-link-no-boiler-line", {"boiler": False}, [VT_FOUND, SET_1_0, COUNTED_OF_THREE]),
    (
        "no-command-at-all",
        {"infos": central_infos(activate=None, deactivate=None)},
        [VT_FOUND, ("boiler_not_configured", {}), SET_1_0, COUNTED_OF_THREE],
    ),
    (
        "no-keys-at-all",
        {"infos": central_infos(activate=ABSENT, deactivate=ABSENT)},
        [VT_FOUND, SET_1_0, COUNTED_OF_THREE],
    ),
    (
        "no-switch-off",
        {"infos": central_infos(deactivate=None)},
        [VT_FOUND, ("boiler_command_missing", {}), SET_1_0, COUNTED_OF_THREE],
    ),
    (
        "no-switch-on",
        {"infos": central_infos(activate="  ")},
        [VT_FOUND, ("boiler_command_missing", {}), SET_1_0, COUNTED_OF_THREE],
    ),
    (
        "commands-not-readable",
        {"infos": central_infos(activate=7, deactivate=["x"])},
        [VT_FOUND, SET_1_0, COUNTED_OF_THREE],
    ),
    (
        "one-command-missing-one-not-readable",
        {"infos": central_infos(activate=None, deactivate=7)},
        [VT_FOUND, ("boiler_command_missing", {}), SET_1_0, COUNTED_OF_THREE],
    ),
    (
        "both-zero",
        {"count": "0", "power": "0"},
        [VT_FOUND, BOILER_FOUND, ("thresholds_zero", {}), COUNTED_OF_THREE],
    ),
    (
        "power-fraction",  # GT: 0.5 kW is a real power threshold, not off
        {"count": "0", "power": "0.5"},
        [
            VT_FOUND,
            BOILER_FOUND,
            ("thresholds_set", {"count": "0", "power": "0.5"}),
            COUNTED_OF_THREE,
        ],
    ),
    (
        "both-fractions",
        {"count": "0.5", "power": "0.9"},
        [
            VT_FOUND,
            BOILER_FOUND,
            ("thresholds_set", {"count": "0.5", "power": "0.9"}),
            COUNTED_OF_THREE,
        ],
    ),
    (
        "count-fraction-power-zero",
        {"count": "0.5", "power": "0"},
        [VT_FOUND, BOILER_FOUND, ("thresholds_zero", {}), COUNTED_OF_THREE],
    ),
    (
        "power-one-count-zero",
        {"count": "0", "power": "1"},
        [
            VT_FOUND,
            BOILER_FOUND,
            ("thresholds_set", {"count": "0", "power": "1"}),
            COUNTED_OF_THREE,
        ],
    ),
    (
        "count-one-power-fraction",
        {"count": "1", "power": "0.5"},
        [
            VT_FOUND,
            BOILER_FOUND,
            ("thresholds_set", {"count": "1", "power": "0.5"}),
            COUNTED_OF_THREE,
        ],
    ),
    ("set", {"count": "1", "power": "0"}, [VT_FOUND, BOILER_FOUND, SET_1_0, COUNTED_OF_THREE]),
    (
        "set-both",
        {"count": "2", "power": "1500"},
        [
            VT_FOUND,
            BOILER_FOUND,
            ("thresholds_set", {"count": "2", "power": "1500"}),
            COUNTED_OF_THREE,
        ],
    ),
    ("count-missing", {"count": None}, [VT_FOUND, BOILER_FOUND, UNKNOWN, COUNTED_OF_THREE]),
    ("power-missing", {"power": None}, [VT_FOUND, BOILER_FOUND, UNKNOWN, COUNTED_OF_THREE]),
    ("text", {"count": "abc"}, [VT_FOUND, BOILER_FOUND, UNKNOWN, COUNTED_OF_THREE]),
    ("nan", {"power": "nan"}, [VT_FOUND, BOILER_FOUND, UNKNOWN, COUNTED_OF_THREE]),
    (
        "unavailable",
        {"count": "unavailable"},
        [VT_FOUND, BOILER_FOUND, UNKNOWN, COUNTED_OF_THREE],
    ),
    (
        "none-counted",
        {"zones": (("zc", "Zone C", False),)},
        [VT_FOUND, BOILER_FOUND, SET_1_0, ("zones_none", {"total": "1"})],
    ),
    (
        "no-thermostat",
        {"zones": ()},
        [VT_FOUND, BOILER_FOUND, SET_1_0, ("zones_none", {"total": "0"})],
    ),
]


@pytest.mark.parametrize(
    ("arguments", "lines"),
    [case[1:] for case in CHECK_CASES],
    ids=[case[0] for case in CHECK_CASES],
)
async def test_the_menu_lists_what_the_plugin_finds_in_vt_and_never_blocks_create(
    hass: HomeAssistant, arguments: dict[str, Any], lines: list[tuple[str, dict[str, str]]]
) -> None:
    vt_house(hass, **arguments)
    menu = await open_menu(hass)
    assert menu["description_placeholders"]["checks"] == check_lines(*lines)
    menu = await confirm_basics(hass, menu)
    assert menu["description_placeholders"]["checks"] == check_lines(*lines)
    result = await finish(hass, menu)  # the checks of VT never block "Create"
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_unreadable_thermostats_are_one_line_and_never_block_create(
    hass: HomeAssistant,
) -> None:
    vt_house(hass)
    with vt_entries_unreadable(hass):
        menu = await open_menu(hass)
        expected = check_lines(VT_FOUND, BOILER_FOUND, SET_1_0, ("zones_unreadable", {}))
        assert menu["description_placeholders"]["checks"] == expected
        menu = await confirm_basics(hass, menu)
        result = await finish(hass, menu)
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_async_checks_text_is_the_menus_checks_and_never_raises(hass: HomeAssistant) -> None:
    vt_house(hass)
    assert await async_checks_text(hass) == check_lines(
        VT_FOUND, BOILER_FOUND, SET_1_0, COUNTED_OF_THREE
    )
    with vt_entries_unreadable(hass):
        text = await async_checks_text(hass)
    assert text.splitlines()[-1] == check_lines(("zones_unreadable", {}))


@pytest.mark.parametrize(
    "runtime_data",
    [None, "not a runtime", 5, object(), {"control": "active"}],
    ids=["none", "text", "number", "object", "mapping"],
)
async def test_an_entry_without_a_running_plugin_gives_no_line_about_the_decider(
    hass: HomeAssistant, runtime_data: Any
) -> None:
    """Negative: an entry that is not set up, or whose runtime is anything but the plugin's: the
    plugin's state toward VT cannot be told, so no line is made up for it."""
    vt_house(hass)
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    if runtime_data is not None:
        entry.runtime_data = runtime_data
    without = check_lines(VT_FOUND, BOILER_FOUND, SET_1_0, COUNTED_OF_THREE)
    assert await async_checks_text(hass, entry) == without
    assert await async_checks_text(hass, None) == without
    assert await async_checks_text(hass) == without


async def test_a_running_plugin_adds_the_line_about_the_decider(hass: HomeAssistant) -> None:
    store_api(hass, FakeApi())  # an API with no decider side: VT cannot ask the plugin
    vt_house(hass)
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert await async_checks_text(hass, entry) == check_lines(
        VT_FOUND, BOILER_FOUND, ("decider_unsupported", {}), SET_1_0, COUNTED_OF_THREE
    )
    # the setup's call, without the entry, says nothing about it
    assert await async_checks_text(hass) == check_lines(
        VT_FOUND, BOILER_FOUND, SET_1_0, COUNTED_OF_THREE
    )


async def test_the_decider_line_is_never_in_the_setup_menu(hass: HomeAssistant) -> None:
    """The setup has no plugin running yet: even where another plugin holds VT's one place, the
    menu says nothing about the decider."""
    api = decider_api(hass)
    api.register_central_boiler_decider(OtherDecider())
    vt_house(hass)
    menu = await open_menu(hass)
    checks = menu["description_placeholders"]["checks"]
    assert checks == check_lines(VT_FOUND, BOILER_FOUND, SET_1_0, COUNTED_OF_THREE)
    for code in ("decider_ready", "decider_unsupported", "decider_taken", "decider_waiting"):
        assert selector_text("vt_check", code) not in checks


async def test_the_runtime_that_raises_when_asked_for_its_state_does_not_break_the_checks(
    hass: HomeAssistant,
) -> None:
    vt_house(hass)
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    with patch.object(ZbdRuntime, "control", new_callable=PropertyMock) as control:
        control.side_effect = RuntimeError("unreadable")
        text = await async_checks_text(hass, entry)
    assert text == check_lines(VT_FOUND, BOILER_FOUND, SET_1_0, COUNTED_OF_THREE)


# --- the setup's notice and what "Create" does ---------------------------------------------------


def placeholders_of(text: str) -> set[str]:
    """The ``{name}`` placeholders a translated text uses."""
    return set(re.findall(r"\{(\w+)\}", text))


async def test_the_menu_that_offers_create_carries_the_notice_with_every_placeholder_filled(
    hass: HomeAssistant,
) -> None:
    """The notice is the description of the menu's own step (the page with "Create"): the text is
    there, and the flow hands it every placeholder it uses."""
    vt_house(hass)
    menu = await confirm_basics(hass, await open_menu(hass))
    assert menu["step_id"] == "menu"
    assert menu["menu_options"][-1] == "finish"
    description = translations()["config"]["step"]["menu"]["description"]
    assert placeholders_of(description) == {"checks", "state"}
    assert set(menu["description_placeholders"]) == placeholders_of(description)
    assert menu["description_placeholders"]["state"] == selector_text(
        "menu_state", MenuState.READY.value
    )
    # the same page offers "Create" and shows the checks: nothing blocks it
    assert menu["description_placeholders"]["checks"]


async def test_create_in_a_house_where_vt_asks_makes_the_plugin_decide_and_writes_nothing_to_vt(
    hass: HomeAssistant,
) -> None:
    api = decider_api(hass)
    vt_house(hass)
    number = NumberService(hass).register()
    vt_before = {
        e.entry_id: (dict(e.data), dict(e.options))
        for e in hass.config_entries.async_entries(VT_DOMAIN)
    }
    menu = await confirm_basics(hass, await open_menu(hass))
    assert api.get_central_boiler_decider() is None  # nothing before "Create"
    result = await finish(hass, menu)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    [entry] = entries(hass)
    assert entry.state is ConfigEntryState.LOADED
    assert api.get_central_boiler_decider() is not None  # the plugin decides at once
    assert number.calls == []  # the flow, the setup and the decider never write to VT's numbers
    assert {
        e.entry_id: (dict(e.data), dict(e.options))
        for e in hass.config_entries.async_entries(VT_DOMAIN)
    } == vt_before


async def test_create_with_vt_unable_to_ask_the_plugin_still_creates_the_entry(
    hass: HomeAssistant,
) -> None:
    """The checks never block, and a VT that cannot ask is a state the plugin shows, not a refusal
    to be added."""
    store_api(hass, FakeApi())
    vt_house(hass)
    menu = await confirm_basics(hass, await open_menu(hass))
    result = await finish(hass, menu)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    [entry] = entries(hass)
    assert entry.state is ConfigEntryState.LOADED


# --- language -------------------------------------------------------------------------------------


async def test_the_generated_lines_follow_the_system_language(hass: HomeAssistant) -> None:
    vt_house(hass)
    hass.config.language = "pl"
    menu = await open_menu(hass, "advanced")
    lines = (VT_FOUND, BOILER_FOUND, SET_1_0, COUNTED_OF_THREE)
    expected = check_lines(*lines, language="pl")
    assert menu["description_placeholders"]["checks"] == expected
    assert expected != check_lines(*lines)
    state = menu["description_placeholders"]["state"]
    assert state.startswith(selector_text("menu_state", MenuState.LEFT.value, "pl"))
    assert main_label("config", "when", "pl") in state
    sub = await pick(manager_of(hass), menu, "advanced")
    assert (
        menu_label("config", "advanced", "zones", "pl") in sub["description_placeholders"]["state"]
    )
    form = await pick(manager_of(hass), sub, "zones")
    assert form["description_placeholders"]["note"] == selector_text(
        "zones_note", ZonesNote.SOME.value, "pl"
    )


@pytest.mark.parametrize("failure", ["raises", "nothing"])
async def test_without_translations_the_menu_is_still_shown_with_the_codes_as_text(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    """Negative: ``async_get_translations`` raising, or giving nothing: no crash, the code of each
    line is its text."""
    mock = AsyncMock(side_effect=RuntimeError("no translations"))
    if failure == "nothing":
        mock = AsyncMock(return_value={})
    monkeypatch.setattr("homeassistant.helpers.translation.async_get_translations", mock)
    if hasattr(config_flow_module, "async_get_translations"):
        monkeypatch.setattr(config_flow_module, "async_get_translations", mock)
    menu = await open_menu(hass, "advanced")
    assert menu["type"] is FlowResultType.MENU
    assert menu["description_placeholders"]["checks"] == "- vt_missing"
    assert menu["menu_options"] == [*SIMPLE_MENU, "advanced", "incomplete"]
    sub = await pick(manager_of(hass), menu, "advanced")
    for part in ADVANCED_PARTS:  # the labels are missing: the parts are named by their ids
        assert part in sub["description_placeholders"]["state"]
    form = await pick(manager_of(hass), sub, "zones")
    assert form["type"] is FlowResultType.FORM
    sub = await send(manager_of(hass), form, {})
    sub = await confirm(hass, sub, "advanced_requests")
    sub = await confirm(hass, sub, "advanced_call")
    sub = await confirm(hass, sub, "advanced_heat")
    menu = await pick(manager_of(hass), sub, "back")
    menu = await confirm(hass, menu, "when")
    result = await finish(hass, menu)
    assert result["type"] is FlowResultType.CREATE_ENTRY


# --- the heat sensor's page (plan K §6) -----------------------------------------------------------

PUMP = "switch.pump"
"""A pump's entity as the owner would choose it (a generic id: the form never checks that it
exists)."""


def register_own(hass: HomeAssistant, unique_id: str, *, disabled: bool = False) -> str:
    """One registry entry of this plugin (as left by an earlier setup); its entity id."""
    return (
        er.async_get(hass)
        .async_get_or_create(
            "binary_sensor",
            DOMAIN,
            unique_id,
            suggested_object_id=unique_id,
            disabled_by=er.RegistryEntryDisabler.USER if disabled else None,
        )
        .entity_id
    )


async def heat_form(hass: HomeAssistant) -> tuple[Any, Any]:
    """The Advanced sub-menu and the heat page's form (the advanced level)."""
    return await open_part(hass, "advanced", "advanced_heat")


async def test_the_heat_page_is_the_last_advanced_part_and_not_offered_at_the_simple_level(
    hass: HomeAssistant,
) -> None:
    simple = await open_menu(hass, "simple")
    assert "advanced" not in simple["menu_options"]
    assert "advanced_heat" not in simple["menu_options"]
    sub, form = await heat_form(hass)
    assert sub["menu_options"][-2:] == ["advanced_heat", "back"]
    assert form["type"] is FlowResultType.FORM
    assert form["step_id"] == "advanced_heat"


async def test_the_heat_page_has_two_fields_without_a_section_and_the_defaults(
    hass: HomeAssistant,
) -> None:
    _, form = await heat_form(hass)
    assert set(fields(form)) == {"overrun_min", "pump_entity"}
    assert sections_of(form) == {}
    assert default_of(form, "overrun_min") == HeatParams().overrun_s / 60
    assert suggested_of(form, "pump_entity") is MISSING
    domain = selector_config(form, "pump_entity")["domain"]
    assert set([domain] if isinstance(domain, str) else domain) == set(PUMP_DOMAINS)
    config = selector_config(form, "overrun_min")
    assert (config["min"], config["max"], config["step"]) == (0, 60, 1)


async def test_the_heat_pages_texts_use_only_placeholders_the_flow_hands_over(
    hass: HomeAssistant,
) -> None:
    _, form = await heat_form(hass)
    assert used_placeholders("advanced_heat") <= set(form["description_placeholders"])
    for name, value in form["description_placeholders"].items():
        assert isinstance(value, str), name
        assert "{" not in value, name


async def test_a_confirmed_heat_page_without_answers_stores_nothing(hass: HomeAssistant) -> None:
    menu = await confirm_basics(hass, await open_menu(hass, "advanced"))
    menu = await confirm_advanced(hass, menu)
    result = await finish(hass, menu)
    assert result["options"] == {"level": "advanced", "alone": []}


async def test_the_chosen_pump_and_minutes_are_stored_and_the_runtime_judges_with_them(
    hass: HomeAssistant,
) -> None:
    menu = await confirm_basics(hass, await open_menu(hass, "advanced"))
    menu = await confirm_advanced(
        hass, menu, {"advanced_heat": {"overrun_min": 10, "pump_entity": PUMP}}
    )
    result = await finish(hass, menu)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["options"]["heat"] == {"overrun_s": 600.0, "pump_entity_id": PUMP}
    await hass.async_block_till_done()
    [entry] = entries(hass)
    assert entry.runtime_data.settings.heat == HeatParams(overrun_s=600.0, pump_entity_id=PUMP)


async def test_a_pump_emptied_on_the_form_is_not_stored(hass: HomeAssistant) -> None:
    """The frontend leaves an emptied optional field out: the flow reads it as "no pump"."""
    menu = await confirm_basics(hass, await open_menu(hass, "advanced"))
    sub = await pick(manager_of(hass), menu, "advanced")
    sub = await confirm(hass, sub, "advanced_heat", {"pump_entity": PUMP})
    form = await pick(manager_of(hass), sub, "advanced_heat")
    assert shown_of(form, "pump_entity") == PUMP  # shown again as it was chosen
    sub = await send(manager_of(hass), form, {})
    for part in ("advanced_requests", "advanced_call", "zones"):
        sub = await confirm(hass, sub, part)
    menu = await pick(manager_of(hass), sub, "back")
    result = await finish(hass, menu)
    assert "heat" not in result["options"]


async def test_the_pump_selector_leaves_out_the_plugins_own_entities_disabled_ones_too(
    hass: HomeAssistant,
) -> None:
    live = register_own(hass, "left_by_an_earlier_setup")
    disabled = register_own(hass, "left_disabled", disabled=True)
    _, form = await heat_form(hass)
    excluded = list(selector_config(form, "pump_entity")["exclude_entities"])
    assert excluded == sorted([live, disabled])
    with pytest.raises(InvalidData):
        await send(manager_of(hass), form, {"pump_entity": disabled})
    assert manager_of(hass).async_get(form["flow_id"])["step_id"] == "advanced_heat"
    assert entries(hass) == []


async def test_a_pump_that_became_the_plugins_own_after_the_form_was_shown_is_refused(
    hass: HomeAssistant,
) -> None:
    _, form = await heat_form(hass)
    late = register_own(hass, "registered_late")
    assert late not in selector_config(form, "pump_entity")["exclude_entities"]
    again = await send(manager_of(hass), form, {"overrun_min": 12, "pump_entity": late})
    assert again["type"] is FlowResultType.FORM
    assert again["step_id"] == "advanced_heat"
    assert again["errors"] == {"pump_entity": OptionError.OWN_ENTITY.value}
    assert default_of(again, "overrun_min") == 12
    assert shown_of(again, "pump_entity") == late
    assert entries(hass) == []
    done = await send(manager_of(hass), again, {"overrun_min": 12, "pump_entity": PUMP})
    assert done["type"] is FlowResultType.MENU
    assert done["step_id"] == "advanced"


@pytest.mark.parametrize(
    "bad",
    ["sensor.pump", "climate.pump", "light.pump", "binary_sensor.", "pump", 5, True, ["switch.a"]],
    ids=lambda value: f"{type(value).__name__}-{value}",
)
async def test_a_pump_that_is_no_switch_like_entity_is_refused_and_nothing_is_created(
    hass: HomeAssistant, bad: Any
) -> None:
    _, form = await heat_form(hass)
    with pytest.raises(InvalidData):
        await send(manager_of(hass), form, {"pump_entity": bad})
    assert manager_of(hass).async_get(form["flow_id"])["step_id"] == "advanced_heat"
    assert entries(hass) == []


@pytest.mark.parametrize("domain", PUMP_DOMAINS)
async def test_a_pump_of_each_allowed_domain_is_accepted(hass: HomeAssistant, domain: str) -> None:
    menu = await confirm_basics(hass, await open_menu(hass, "advanced"))
    menu = await confirm_advanced(hass, menu, {"advanced_heat": {"pump_entity": f"{domain}.pump"}})
    result = await finish(hass, menu)
    assert result["options"]["heat"] == {"pump_entity_id": f"{domain}.pump"}


@pytest.mark.parametrize("bad", [61, -1, 1e9, -1e9, math.inf, -math.inf], ids=repr)
async def test_minutes_beyond_the_selectors_range_are_refused_by_home_assistant(
    hass: HomeAssistant, bad: float
) -> None:
    _, form = await heat_form(hass)
    with pytest.raises(InvalidData):
        await send(manager_of(hass), form, {"overrun_min": bad})
    assert manager_of(hass).async_get(form["flow_id"])["step_id"] == "advanced_heat"
    assert entries(hass) == []


@pytest.mark.parametrize("bad", ["x", None, [], {}], ids=repr)
async def test_minutes_of_the_wrong_type_are_refused_by_the_form(
    hass: HomeAssistant, bad: Any
) -> None:
    _, form = await heat_form(hass)
    with pytest.raises(InvalidData):
        await send(manager_of(hass), form, {"overrun_min": bad})
    assert entries(hass) == []


async def test_a_refused_heat_page_does_not_unconfirm_the_other_parts(
    hass: HomeAssistant,
) -> None:
    menu = await confirm_basics(hass, await open_menu(hass, "advanced"))
    sub = await pick(manager_of(hass), menu, "advanced")
    for part in ("advanced_requests", "advanced_call", "zones"):
        sub = await confirm(hass, sub, part)
    form = await pick(manager_of(hass), sub, "advanced_heat")
    again = await send(manager_of(hass), form, {"overrun_min": math.nan})
    assert again["errors"] == {"overrun_min": OOR}
    sub = await send(manager_of(hass), again, {"overrun_min": 7})
    assert sub["type"] is FlowResultType.MENU
    menu = await pick(manager_of(hass), sub, "back")
    assert menu["menu_options"][-1] == "finish"
    result = await finish(hass, menu)
    assert result["options"]["heat"] == {"overrun_s": 420.0}


async def test_restoring_resets_the_minutes_and_keeps_the_pump_and_the_menu_says_general(
    hass: HomeAssistant,
) -> None:
    menu = await confirm_basics(hass, await open_menu(hass, "advanced"))
    menu = await confirm_advanced(
        hass, menu, {"advanced_heat": {"overrun_min": 10, "pump_entity": PUMP}}
    )
    menu = await confirm(hass, menu, "general", {LEVEL: "simple", RESTORE: True})
    assert menu["menu_options"][0] == "general"  # the pump the restore keeps is no hidden setting
    result = await finish(hass, menu)
    assert result["options"] == {"level": "simple", "alone": [], "heat": {"pump_entity_id": PUMP}}


async def test_minutes_hidden_by_the_simple_level_are_marked_in_the_menu(
    hass: HomeAssistant,
) -> None:
    menu = await confirm_basics(hass, await open_menu(hass, "advanced"))
    menu = await confirm_advanced(hass, menu, {"advanced_heat": {"overrun_min": 10}})
    menu = await confirm(hass, menu, "general", {LEVEL: "simple"})
    assert menu["menu_options"][0] == "general_hidden"
    result = await finish(hass, menu)
    assert result["options"]["heat"] == {"overrun_s": 600.0}


async def test_a_pump_alone_hidden_by_the_simple_level_is_no_hidden_setting(
    hass: HomeAssistant,
) -> None:
    menu = await confirm_basics(hass, await open_menu(hass, "advanced"))
    menu = await confirm_advanced(hass, menu, {"advanced_heat": {"pump_entity": PUMP}})
    menu = await confirm(hass, menu, "general", {LEVEL: "simple"})
    assert menu["menu_options"][0] == "general"
    result = await finish(hass, menu)
    assert result["options"]["heat"] == {"pump_entity_id": PUMP}


# --- one entry ------------------------------------------------------------------------------------


async def test_a_second_entry_is_refused(hass: HomeAssistant) -> None:
    """Negative: one entry serves the whole house."""
    MockConfigEntry(domain=DOMAIN, data={}).add_to_hass(hass)
    result = await start(hass)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "single_instance_allowed"


async def test_a_flow_still_open_when_another_creates_the_entry_is_gone(
    hass: HomeAssistant,
) -> None:
    manager = manager_of(hass)
    first = await open_menu(hass)
    second = await open_menu(hass)
    assert len(manager.async_progress()) == 2
    result = await finish(hass, await confirm_basics(hass, first))
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert second["flow_id"] not in [flow["flow_id"] for flow in manager.async_progress()]
    with pytest.raises(UnknownFlow):
        await send(manager, second, {})
    assert len(entries(hass)) == 1


async def test_the_entry_unloads(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED


async def test_an_entry_with_empty_options_reads_as_all_defaults(hass: HomeAssistant) -> None:
    """No migration: the skeleton's entries (no options at all) still load, with the defaults."""
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data.settings == Settings()


# --- the pure parts of the flow module ------------------------------------------------------------


def central(**changes: Any) -> VtCentral:
    base: dict[str, Any] = {
        "vt_loaded": True,
        "boiler": VtBoiler(activate=True, deactivate=True),
        "count_threshold": 1.0,
        "power_threshold": 0.0,
    }
    base.update(changes)
    return VtCentral(**base)


def zone(uid: str, title: str, counted: bool = True) -> VtZone:
    return VtZone(unique_id=uid, title=title, counted=counted)


def codes(checks: tuple[tuple[VtCheck, dict[str, str]], ...]) -> list[str]:
    return [code.value for code, _ in checks]


def line(
    checks: tuple[tuple[VtCheck, dict[str, str]], ...], index: int
) -> tuple[str, dict[str, str]]:
    return checks[index][0].value, checks[index][1]


def test_vt_not_loaded_is_the_only_line() -> None:
    checks = vt_checks(central(vt_loaded=False), (zone("a", "A"),))
    assert checks == ((VtCheck.VT_MISSING, {}),)


@pytest.mark.parametrize(
    ("activate", "deactivate", "expected"),
    [
        (True, True, "boiler_found"),
        (False, False, "boiler_not_configured"),
        (False, True, "boiler_command_missing"),
        (True, False, "boiler_command_missing"),
        (False, None, "boiler_command_missing"),
        (None, False, "boiler_command_missing"),
        (None, None, None),
        (True, None, None),
        (None, True, None),
    ],
    ids=["both", "none", "no-on", "no-off", "no-on-other-unknown", "no-off-other-unknown",
         "unknown", "on-other-unknown", "off-other-unknown"],
)  # fmt: skip
def test_the_boiler_line_follows_the_commands_and_is_absent_when_they_cannot_be_told(
    activate: bool | None, deactivate: bool | None, expected: str | None
) -> None:
    boiler = VtBoiler(activate=activate, deactivate=deactivate)
    result = codes(vt_checks(central(boiler=boiler), ()))
    assert result[0] == "vt_found"
    found = [code for code in result if code.startswith("boiler_")]
    assert found == ([] if expected is None else [expected])


def test_no_check_names_a_missing_boiler_sensor_any_more() -> None:
    """The boiler's own sensor is not read at all: no line can say it is missing."""
    assert "boiler_missing" not in {check.value for check in VtCheck}
    assert "boiler_missing" not in translations()["selector"]["vt_check"]["options"]


def test_vt_check_has_the_four_decider_lines_and_the_command_line() -> None:
    assert {
        "boiler_command_missing",
        "decider_ready",
        "decider_unsupported",
        "decider_taken",
        "decider_waiting",
    } <= {check.value for check in VtCheck}


@pytest.mark.parametrize(
    ("control", "expected"),
    [
        (ControlState.ACTIVE, "decider_ready"),
        (ControlState.UNSUPPORTED, "decider_unsupported"),
        (ControlState.TAKEN, "decider_taken"),
        (ControlState.WAITING, "decider_waiting"),
    ],
    ids=lambda value: str(getattr(value, "value", value)),
)
def test_the_control_state_adds_its_line_after_the_boiler_line(
    control: ControlState, expected: str
) -> None:
    result = codes(vt_checks(central(), (zone("a", "A"),), control))
    assert result == [
        "vt_found",
        "boiler_found",
        expected,
        "thresholds_set",
        "zones_counted",
    ]


def test_without_a_control_state_there_is_no_line_about_it() -> None:
    """The setup has none: the plugin is not running yet."""
    result = codes(vt_checks(central(), (zone("a", "A"),)))
    assert result == ["vt_found", "boiler_found", "thresholds_set", "zones_counted"]
    assert vt_checks(central(), (), None) == vt_checks(central(), ())


@pytest.mark.parametrize(
    ("boiler", "expected"),
    [
        (VtBoiler(True, True), ["boiler_not_configured"]),
        (VtBoiler(None, None), ["boiler_not_configured"]),
        (VtBoiler(False, False), ["boiler_not_configured"]),
        (VtBoiler(False, True), ["boiler_command_missing"]),
        (VtBoiler(True, None), ["boiler_not_configured"]),
    ],
    ids=["both-there", "unknown", "none", "one-missing", "one-unknown"],
)
def test_a_vt_that_does_not_work_with_the_plugin_is_never_called_found(
    boiler: VtBoiler, expected: list[str]
) -> None:
    """``not_configured``: VT took no request or does not ask. Whatever the commands look like,
    the line is the cautious one, never "found"; and the state has no decider line of its own."""
    result = codes(vt_checks(central(boiler=boiler), (), ControlState.NOT_CONFIGURED))
    assert [code for code in result if code.startswith("boiler_")] == expected
    assert not [code for code in result if code.startswith("decider_")]


def test_the_control_state_adds_nothing_while_vt_is_missing() -> None:
    checks = vt_checks(central(vt_loaded=False), (), ControlState.ACTIVE)
    assert checks == ((VtCheck.VT_MISSING, {}),)


@pytest.mark.parametrize(
    ("count", "power", "expected"),
    [
        (0.0, 0.0, ("thresholds_zero", {})),
        (1.0, 0.0, ("thresholds_set", {"count": "1", "power": "0"})),
        (0.0, 2500.0, ("thresholds_set", {"count": "0", "power": "2500"})),
        (2.5, 1500.5, ("thresholds_set", {"count": "2.5", "power": "1500.5"})),
        (None, 0.0, ("thresholds_unknown", {})),
        (1.0, None, ("thresholds_unknown", {})),
        (None, None, ("thresholds_unknown", {})),
        # E3-26, GT: VT truncates the count threshold to an integer, so below one is off; the
        # power threshold is in tenths of a kW, so only 0 is off
        (0.5, 0.9, ("thresholds_set", {"count": "0.5", "power": "0.9"})),
        (0.99, 0.0, ("thresholds_zero", {})),
        (0.5, 0.0, ("thresholds_zero", {})),
        (0.0, 0.5, ("thresholds_set", {"count": "0", "power": "0.5"})),
        (0.0, 0.1, ("thresholds_set", {"count": "0", "power": "0.1"})),
        (0.0, 0.99, ("thresholds_set", {"count": "0", "power": "0.99"})),
        (0.0, 1.0, ("thresholds_set", {"count": "0", "power": "1"})),
        (1.0, 0.5, ("thresholds_set", {"count": "1", "power": "0.5"})),
        (0.5, 1.0, ("thresholds_set", {"count": "0.5", "power": "1"})),
        (-1.0, 0.0, ("thresholds_set", {"count": "-1", "power": "0"})),
        (None, 0.5, ("thresholds_unknown", {})),
        (0.5, None, ("thresholds_unknown", {})),
    ],
    ids=[
        "zero",
        "count-only",
        "power-only",
        "decimals",
        "no-count",
        "no-power",
        "neither",
        "both-fractions-power-is-set",
        "count-just-below-one",
        "count-fraction-power-zero",
        "power-fraction-is-set",
        "power-tenth-is-set",
        "power-just-below-one-is-set",
        "power-one-count-zero",
        "count-one-power-fraction",
        "count-fraction-power-one",
        "below-zero-is-not-off",
        "unknown-count-fraction-power",
        "fraction-count-unknown-power",
    ],
)
def test_the_thresholds_line(
    count: float | None, power: float | None, expected: tuple[str, dict[str, str]]
) -> None:
    checks = vt_checks(central(count_threshold=count, power_threshold=power), ())
    assert line(checks, 2) == expected


def test_the_zones_lines() -> None:
    three = (zone("a", "A"), zone("b", "B"), zone("c", "C", counted=False))
    assert line(vt_checks(central(), three), -1) == (
        "zones_counted",
        {"counted": "2", "total": "3"},
    )
    assert line(vt_checks(central(), (zone("c", "C", counted=False),)), -1) == (
        "zones_none",
        {"total": "1"},
    )
    assert line(vt_checks(central(), ()), -1) == ("zones_none", {"total": "0"})
    assert line(vt_checks(central(), None), -1) == ("zones_unreadable", {})


def test_unreadable_zones_do_not_hide_the_boiler_lines() -> None:
    assert codes(vt_checks(central(), None)) == [
        "vt_found",
        "boiler_found",
        "thresholds_set",
        "zones_unreadable",
    ]


def test_every_check_code_has_a_text_in_the_translations() -> None:
    texts = translations()["selector"]["vt_check"]["options"]
    assert {check.value for check in VtCheck} == set(texts)


def test_zone_choices_are_the_counted_zones_sorted_by_title_then_id() -> None:
    zones = (
        zone("z3", "Zone B"),
        zone("z1", "zone b"),
        zone("z2", "Zone A"),
        zone("z4", "Zone Z", counted=False),
        zone("a9", "Zone B"),
    )
    assert zone_choices(zones) == [
        {"value": "z2", "label": "Zone A"},
        {"value": "a9", "label": "Zone B"},
        {"value": "z1", "label": "zone b"},
        {"value": "z3", "label": "Zone B"},
    ]


def test_zone_choices_of_nothing_or_of_no_counted_zone_are_empty() -> None:
    assert zone_choices(()) == []
    assert zone_choices((zone("a", "A", counted=False),)) == []


# --- the schemas --------------------------------------------------------------------------------


def test_the_general_schema_has_the_level_and_the_restore_box_only_when_asked() -> None:
    plain = {"data_schema": form_schema(Step.GENERAL, {LEVEL: "advanced"})}
    assert set(fields(plain)) == {LEVEL}
    assert default_of(plain, LEVEL) == "advanced"
    with_box = {"data_schema": form_schema(Step.GENERAL, {LEVEL: "simple"}, restore=True)}
    assert set(fields(with_box)) == {LEVEL, RESTORE}
    assert default_of(with_box, RESTORE) is False
    assert [value for value, _ in select_options(with_box, LEVEL)] == ["simple", "advanced"]
    assert selector_config(with_box, LEVEL)["translation_key"] == "level"
    # a box ticked in the values given stays ticked; anything but True is not ticked
    ticked = {
        "data_schema": form_schema(Step.GENERAL, {LEVEL: "simple", RESTORE: True}, restore=True)
    }
    assert default_of(ticked, RESTORE) is True
    for odd in (1, "true", None, 0):
        odd_form = {
            "data_schema": form_schema(Step.GENERAL, {LEVEL: "simple", RESTORE: odd}, restore=True)
        }
        assert default_of(odd_form, RESTORE) is False


ADVANCED_OPTIONS = {"level": "advanced", "alone": []}
FORM_STEPS = [Step.WHEN, Step.ADVANCED_REQUESTS, Step.ADVANCED_CALL]


@pytest.mark.parametrize("step", FORM_STEPS, ids=lambda step: step.value)
@pytest.mark.parametrize("degrees", [CELSIUS, FAHRENHEIT], ids=["celsius", "fahrenheit"])
def test_a_field_schema_has_every_key_of_its_step_with_the_shown_values(
    step: Step, degrees: Any
) -> None:
    values = form_values(ADVANCED_OPTIONS, step, degrees)
    form = {"data_schema": form_schema(step, values, degrees=degrees)}
    assert set(fields(form)) == {field.key for field in FIELDS if field.step is step}
    for field in FIELDS:
        if field.step is not step:
            continue
        if field.optional:
            assert default_of(form, field.key) is MISSING  # an empty field means "off"
            continue
        assert default_of(form, field.key) == values[field.key], field.key
        if field.flag:
            continue
        config = selector_config(form, field.key)
        assert config["step"] == (degrees.step if field.unit is Unit.DEGREES else field.step_size)
        assert config["mode"] == "box"
        if field.unit is Unit.DEGREES:
            assert config["unit_of_measurement"] == degrees.symbol
        elif field.unit is Unit.VOTES:
            assert config["unit_of_measurement"] == "votes"
        elif field.unit.value:
            assert config["unit_of_measurement"] == field.unit.value
        else:
            assert "unit_of_measurement" not in config


@pytest.mark.parametrize("step", FORM_STEPS, ids=lambda step: step.value)
def test_a_number_inside_a_section_carries_no_range_and_outside_one_it_does(step: Step) -> None:
    """J.1: Home Assistant would put its raw English message under a section's field: so inside a
    section ``options.py`` refuses, and the selector has no min and max."""
    values = form_values(ADVANCED_OPTIONS, step)
    form = {"data_schema": form_schema(step, values)}
    for field in FIELDS:
        if field.step is not step or field.flag:
            continue
        config = selector_config(form, field.key)
        if field.section is None:
            assert (config["min"], config["max"]) == shown_range(field), field.key
        else:
            assert "min" not in config, field.key
            assert "max" not in config, field.key


@pytest.mark.parametrize("step", FORM_STEPS, ids=lambda step: step.value)
def test_the_sections_hold_the_fields_the_options_say_all_open(step: Step) -> None:
    values = form_values(ADVANCED_OPTIONS, step)
    form = {"data_schema": form_schema(step, values)}
    expected: dict[str, list[str]] = {}
    for field in FIELDS:
        if field.step is step and field.section is not None:
            expected.setdefault(field.section.value, []).append(field.key)
    assert sections_of(form) == expected
    for name in expected:
        assert section_options(form, name) == {"collapsed": False}


def test_the_fields_given_decide_what_the_form_shows() -> None:
    """The simple level shows the two cold-zone fields: the section holds only those."""
    values = form_values({"level": "simple", "alone": []}, Step.WHEN)
    shown = shown_fields({"level": "simple", "alone": []}, Step.WHEN)
    form = {"data_schema": form_schema(Step.WHEN, values, fields=shown)}
    assert sections_of(form) == {"cold": ["wait_on_k", "wait_min"]}
    assert set(fields(form)) == {"wait_on_k", "wait_min"}
    assert set(fields({"data_schema": form_schema(Step.WHEN, values)})) == {
        "wait_on_k",
        "wait_min",
        "reached_k",
    }


def test_a_flag_is_a_required_boolean_with_its_value_as_the_default() -> None:
    values = form_values(ADVANCED_OPTIONS, Step.ADVANCED_REQUESTS)
    form = {"data_schema": form_schema(Step.ADVANCED_REQUESTS, values)}
    for key in ("demand_rule", "lasting", "partial_shortfall"):
        marker = fields(form)[key][0]
        assert type(marker).__name__ == "Required"
        assert default_of(form, key) is values[key]


def test_an_optional_field_suggests_its_value_only_when_it_has_one() -> None:
    empty = {
        "data_schema": form_schema(Step.ADVANCED_REQUESTS, form_values({}, Step.ADVANCED_REQUESTS))
    }
    assert suggested_of(empty, "power_on_w") is MISSING
    assert suggested_of(empty, "power_off_w") is MISSING
    values = {
        **form_values({}, Step.ADVANCED_REQUESTS),
        "power_on_w": 3000.0,
        "power_off_w": 2100.0,
    }
    given = {"data_schema": form_schema(Step.ADVANCED_REQUESTS, values)}
    assert suggested_of(given, "power_on_w") == 3000.0
    assert suggested_of(given, "power_off_w") == 2100.0
    # the form accepts both left empty
    answered = given["data_schema"](
        {"regulator": {}, "slightly_cold": {}, "power": {}, "delays": {}}
    )
    assert "power_on_w" not in answered["power"]
    assert "power_off_w" not in answered["power"]


def test_the_field_forms_take_their_defaults_from_the_cores_dataclasses() -> None:
    values = form_values({"level": "simple", "alone": []}, Step.WHEN)
    form = {"data_schema": form_schema(Step.WHEN, values)}
    assert default_of(form, "wait_on_k") == ZoneParams().wait_on_k
    assert default_of(form, "wait_min") == round(ZoneParams().wait_s / 60, 6)
    assert default_of(form, "reached_k") == ZoneParams().reached_k


def test_the_selectors_follow_the_unit_given() -> None:
    values = form_values(ADVANCED_OPTIONS, Step.WHEN, FAHRENHEIT)
    form = {"data_schema": form_schema(Step.WHEN, values, degrees=FAHRENHEIT)}
    for key in ("wait_on_k", "reached_k"):
        config = selector_config(form, key)
        assert config["unit_of_measurement"] == "°F"
        assert config["step"] == 0.01
    assert default_of(form, "wait_on_k") == round(ZoneParams().wait_on_k * 1.8, 2)
    config = selector_config(form, "wait_min")
    assert config["unit_of_measurement"] == "min"  # only a temperature difference follows the unit


# --- flatten_answers ------------------------------------------------------------------------------


def test_the_fields_of_each_section_are_brought_beside_the_others() -> None:
    answers = {
        "cold": {"wait_on_k": 0.5, "wait_min": 10},
        "reached": {"reached_k": 0.1},
        "level": "advanced",
    }
    assert flatten_answers(answers) == {
        "wait_on_k": 0.5,
        "wait_min": 10,
        "reached_k": 0.1,
        "level": "advanced",
    }
    assert flatten_answers({}) == {}
    assert flatten_answers({"call_on": 2.0}) == {"call_on": 2.0}


@pytest.mark.parametrize("name", [section.value for section in Section])
def test_every_sections_id_is_flattened(name: str) -> None:
    assert flatten_answers({name: {"x": 1}}) == {"x": 1}


@pytest.mark.parametrize("bad", [None, 5, "text", [1, 2], True, math.nan], ids=repr)
def test_a_section_that_is_no_mapping_is_kept_as_it_came(bad: Any) -> None:
    """Negative: a section answered with something else is no answer for its fields; it stays under
    its own key, and the checks then find no value for them."""
    flat = flatten_answers({"cold": bad, "wait_min": 10})
    assert "wait_on_k" not in flat
    assert flat["wait_min"] == 10
    assert "cold" in flat


def test_an_entry_of_a_section_that_is_not_a_name_is_left_out() -> None:
    assert flatten_answers({"cold": {5: 1, "wait_min": 10, None: 2}}) == {"wait_min": 10}


def test_a_key_that_is_no_section_with_a_mapping_stays_as_it_came() -> None:
    assert flatten_answers({"nope": {"a": 1}}) == {"nope": {"a": 1}}


def test_flatten_does_not_change_its_input() -> None:
    answers = {"cold": {"wait_min": 10}}
    flatten_answers(answers)
    assert answers == {"cold": {"wait_min": 10}}
