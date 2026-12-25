"""The configuration flow: General, then a menu of parts (Zones, When to heat, Advanced with its
sub-menu), then "Create" — only when every part is confirmed and the whole passes the checks.

Written from plan-0.1 item E2 (§5, §6.3, §8.3), not from the code. VT is dressed in Home Assistant
(``tests/vt_fakes.py``, ``tests/flows.py``); the flow is walked as the frontend would walk it. What
is checked is what the user is told (the step, the error key on the field, the menu's description),
what is stored in the entry, and what the runtime then judges with; texts are read from the
translations file, never copied. Every default is read from the core's dataclasses at run time
(D7 changes them in ``core/params.py`` only).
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
from pytest_homeassistant.common import MockConfigEntry

from custom_components.vtherm_fine_grained_demand import config_flow as config_flow_module
from custom_components.vtherm_fine_grained_demand import options as options_module
from custom_components.vtherm_fine_grained_demand.config_flow import (
    TITLE,
    FineGrainedDemandConfigFlow,
    MenuState,
    VtCheck,
    ZonesNote,
    async_checks_text,
    form_schema,
    kept_alone,
    vt_checks,
    zone_choices,
)
from custom_components.vtherm_fine_grained_demand.const import DOMAIN
from custom_components.vtherm_fine_grained_demand.core.params import (
    HouseParams,
    ReadingParams,
    ZoneParams,
)
from custom_components.vtherm_fine_grained_demand.options import (
    ALONE,
    FIELDS,
    LEVEL,
    RESTORE,
    Group,
    OptionError,
    Settings,
    Step,
    form_values,
    shown_range,
)
from custom_components.vtherm_fine_grained_demand.runtime import ControlState, FgdRuntime
from custom_components.vtherm_fine_grained_demand.vt_boundary import VtBoiler, VtCentral
from custom_components.vtherm_fine_grained_demand.zones import VtZone
from tests.flows import (
    ERROR_CASES,
    MISSING,
    ZONES,
    check_lines,
    default_of,
    fields,
    main_label,
    menu_label,
    patch_everywhere,
    pick,
    select_options,
    selector_config,
    selector_text,
    send,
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
SIMPLE_MENU = ["general", "zones", "when"]
ADVANCED_PARTS = ["advanced_requests", "advanced_call", "advanced_stale"]
SUB_MENU = [*ADVANCED_PARTS, "back"]
GRADE = ZoneParams().level2_shortfall_k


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
    """Zones and When to heat confirmed with what they show."""
    menu = await confirm(hass, menu, "zones")
    return await confirm(hass, menu, "when")


async def confirm_advanced(
    hass: HomeAssistant, menu: Any, answers: dict[str, dict[str, Any]] | None = None
) -> Any:
    """The three Advanced parts confirmed through the sub-menu; back to the main menu."""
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
    menu = await confirm(hass, menu, "zones")
    assert menu["type"] is FlowResultType.MENU
    assert menu["step_id"] == "menu"
    assert menu["menu_options"] == [*SIMPLE_MENU, "incomplete"]
    menu = await confirm(hass, menu, "when")
    assert menu["step_id"] == "menu"
    assert menu["menu_options"] == [*SIMPLE_MENU, "finish"]
    assert entries(hass) == []  # nothing is created before "Create"
    result = await finish(hass, menu)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == TITLE == "VTherm Fine-Grained Demand"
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
    assert FineGrainedDemandConfigFlow.VERSION == 1


async def test_incomplete_opens_the_first_part_not_confirmed(hass: HomeAssistant) -> None:
    menu = await open_menu(hass)
    form = await pick(manager_of(hass), menu, "incomplete")
    assert form["type"] is FlowResultType.FORM
    assert form["step_id"] == "zones"
    menu = await send(manager_of(hass), form, {})
    assert menu["menu_options"][-1] == "incomplete"
    form = await pick(manager_of(hass), menu, "incomplete")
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
    monkeypatch.setattr(config_flow_module, "shown_range", lambda field: None)
    values = form_values({"level": "simple", "alone": []}, Step.WHEN)
    form = {"data_schema": form_schema(Step.WHEN, values)}
    for field in FIELDS:
        if field.step is Step.WHEN and not field.flag:
            config = selector_config(form, field.key)
            assert "min" not in config, field.key
            assert "max" not in config, field.key
            assert config["step"] == field.step_size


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
    assert main_label("config", "zones") in state
    assert main_label("config", "when") in state
    assert main_label("config", "general") not in state  # General was just confirmed
    menu = await confirm(hass, menu, "zones")
    state = menu["description_placeholders"]["state"]
    assert main_label("config", "zones") not in state
    assert main_label("config", "when") in state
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
    menu = await confirm(hass, await open_menu(hass), "zones")
    wait_shown = round(ZoneParams().wait_s / 60 + 1, 6)
    menu = await confirm(
        hass,
        menu,
        "when",
        {"wait_min": wait_shown, "wait_on_k": ZoneParams().wait_on_k, "power_on_w": 3000},
    )
    result = await finish(hass, menu)
    assert result["options"] == {
        "level": "simple",
        "alone": [],
        "zone": {"wait_s": pytest.approx(ZoneParams().wait_s + 60)},
        "house": {"power_on_w": 3000.0, "power_off_w": 2100.0},
    }
    await hass.async_block_till_done()
    [entry] = entries(hass)
    assert entry.runtime_data.settings.zone.wait_s == pytest.approx(ZoneParams().wait_s + 60)
    assert entry.runtime_data.settings.house.power_on_w == 3000.0
    assert entry.runtime_data.settings.house.power_off_w == 2100.0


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


async def test_finish_is_offered_only_when_the_three_advanced_parts_are_confirmed(
    hass: HomeAssistant,
) -> None:
    menu = await confirm_basics(hass, await open_menu(hass, "advanced"))
    assert menu["menu_options"] == [*SIMPLE_MENU, "advanced", "incomplete"]
    sub = await pick(manager_of(hass), menu, "advanced")
    for part in ADVANCED_PARTS[:2]:
        sub = await confirm(hass, sub, part)
    menu = await pick(manager_of(hass), sub, "back")
    assert menu["menu_options"][-1] == "incomplete"
    sub = await pick(manager_of(hass), menu, "advanced")
    sub = await confirm(hass, sub, ADVANCED_PARTS[2])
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
    for part in ADVANCED_PARTS[:2]:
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
    cycles = ReadingParams().stale_cycles + 1
    menu = await confirm_basics(hass, await open_menu(hass, "advanced"))
    menu = await confirm_advanced(
        hass,
        menu,
        {
            "advanced_requests": {"request_on_pct": request_on},
            "advanced_call": {"call_on": call_on},
            "advanced_stale": {"stale_cycles": cycles},
        },
    )
    result = await finish(hass, menu)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["options"] == {
        "level": "advanced",
        "alone": [],
        "zone": {"request_on": pytest.approx(request_on / 100)},
        "house": {"call_on": call_on},
        "reading": {"stale_cycles": cycles},
    }
    await hass.async_block_till_done()
    [entry] = entries(hass)
    assert entry.runtime_data.settings.house.call_on == call_on
    assert entry.runtime_data.settings.reading.stale_cycles == cycles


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
    assert menu["menu_options"] == ["general_hidden", "zones", "when", "finish"]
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


async def test_the_release_must_stay_below_the_cold_zones_shortfall_across_the_parts(
    hass: HomeAssistant,
) -> None:
    """The release (an advanced value) confirmed first; When to heat then answers a shortfall that
    does not leave room for it: the error is on the cold zone's shortfall, naming the release."""
    shortfall, release = GRADE, round(GRADE - 0.1, 6)
    assert release > ZoneParams().wait_off_k
    menu = await open_menu(hass, "advanced")
    menu = await confirm(hass, menu, "when", {"wait_on_k": shortfall})
    sub = await pick(manager_of(hass), menu, "advanced")
    sub = await confirm(hass, sub, "advanced_requests", {"wait_off_k": release})
    assert sub["type"] is FlowResultType.MENU
    menu = await pick(manager_of(hass), sub, "back")
    form = await pick(manager_of(hass), menu, "when")
    again = await send(manager_of(hass), form, {"wait_on_k": release})
    assert again["type"] is FlowResultType.FORM
    assert again["step_id"] == "when"
    assert again["errors"] == {"wait_on_k": OptionError.WAIT_NOT_ABOVE_RELEASE.value}


async def test_a_restore_that_clashes_with_when_to_heat_is_refused_on_the_box(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``defaults()`` patched so that restoring would bring back a release (0.5) that the
    shortfall the user chose (0.4) does not leave room for."""
    patched = {
        Group.ZONE: replace(ZoneParams(), wait_on_k=0.7, wait_off_k=0.5),
        Group.HOUSE: HouseParams(),
        Group.READING: ReadingParams(),
    }
    monkeypatch.setattr(options_module, "defaults", lambda: dict(patched))
    menu = await open_menu(hass, "advanced")
    sub = await pick(manager_of(hass), menu, "advanced")
    sub = await confirm(hass, sub, "advanced_requests", {"wait_off_k": 0.3})
    assert sub["type"] is FlowResultType.MENU
    menu = await pick(manager_of(hass), sub, "back")
    menu = await confirm(hass, menu, "when", {"wait_on_k": 0.4})
    assert menu["type"] is FlowResultType.MENU
    form = await pick(manager_of(hass), menu, "general")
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
    """Home Assistant's own message (English), not the plugin's: ``InvalidData``, and the flow is
    still at that step."""
    _, form = await open_part(hass, "simple", "when")
    wait = shown_range(next(f for f in FIELDS if f.key == "wait_min"))
    assert wait is not None
    for bad in (wait[1] + 1, wait[0] - 1, math.inf, -math.inf):
        with pytest.raises(InvalidData):
            await send(manager_of(hass), form, {"wait_min": bad})
        assert manager_of(hass).async_get(form["flow_id"])["step_id"] == "when"
    assert entries(hass) == []
    # a value inside the limits still goes through
    done = await send(manager_of(hass), form, {"wait_min": wait[0]})
    assert done["type"] is FlowResultType.MENU


async def test_a_refused_part_does_not_unconfirm_the_others(hass: HomeAssistant) -> None:
    menu = await confirm(hass, await open_menu(hass), "zones")
    form = await pick(manager_of(hass), menu, "when")
    again = await send(manager_of(hass), form, {"power_off_w": 2000})
    assert again["errors"] == {"power_off_w": OptionError.POWER_OFF_WITHOUT_ON.value}
    menu = await send(manager_of(hass), again, {})
    assert menu["type"] is FlowResultType.MENU
    assert menu["menu_options"][-1] == "finish"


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


async def test_create_remaps_a_release_error_onto_the_cold_zones_shortfall(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch
) -> None:
    menu = await confirm_basics(hass, await open_menu(hass, "simple"))
    patch_everywhere(monkeypatch, "all_errors", lambda options: {"wait_off_k": NOT_BELOW})
    result = await finish(hass, menu)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "when"
    assert result["errors"] == {"wait_on_k": OptionError.WAIT_NOT_ABOVE_RELEASE.value}


# --- zones ----------------------------------------------------------------------------------------


async def zones_form(hass: HomeAssistant) -> tuple[Any, Any]:
    menu = await open_menu(hass)
    return menu, await pick(manager_of(hass), menu, "zones")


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
    assert menu["step_id"] == "menu"
    # reopened, the choice is shown as ticked
    again = await pick(manager_of(hass), menu, "zones")
    assert suggested_of(again, ALONE) == ["zb"]
    menu = await send(manager_of(hass), again, {ALONE: ["zb"]})
    result = await finish(hass, await confirm(hass, menu, "when"))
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
    result = await finish(hass, await confirm(hass, menu, "when"))
    assert result["options"]["alone"] == []


async def test_both_ticked_zones_are_stored_sorted(hass: HomeAssistant) -> None:
    vt_house(hass)
    _, form = await zones_form(hass)
    menu = await send(manager_of(hass), form, {ALONE: ["zb", "za"]})
    result = await finish(hass, await confirm(hass, menu, "when"))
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
    result = await finish(hass, await confirm(hass, menu, "when"))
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
    menu = await open_menu(hass)
    with vt_entries_unreadable(hass):
        form = await pick(manager_of(hass), menu, "zones")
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
    menu = await open_menu(hass)
    assert menu["description_placeholders"]["checks"] == check_lines(("vt_missing", {}))
    form = await pick(manager_of(hass), menu, "zones")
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
    result = await finish(hass, await confirm(hass, menu, "when"))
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
    result = await finish(hass, await confirm(hass, menu, "when"))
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
    result = await finish(hass, await confirm(hass, menu, "when"))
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
    result = await finish(hass, await confirm(hass, menu, "when"))
    assert result["options"]["alone"] == ["za"]


async def test_a_zone_whose_thermostat_is_gone_is_dropped(hass: HomeAssistant) -> None:
    vt_house(hass)
    _, form = await zones_form(hass)
    menu = await send(manager_of(hass), form, {ALONE: ["zb"]})
    hass.config_entries._entries.pop("zb")
    form = await pick(manager_of(hass), menu, "zones")
    assert select_options(form, ALONE) == [("za", "Zone A")]
    menu = await send(manager_of(hass), form, {})
    result = await finish(hass, await confirm(hass, menu, "when"))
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
    with patch.object(FgdRuntime, "control", new_callable=PropertyMock) as control:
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
    menu = await open_menu(hass)
    lines = (VT_FOUND, BOILER_FOUND, SET_1_0, COUNTED_OF_THREE)
    expected = check_lines(*lines, language="pl")
    assert menu["description_placeholders"]["checks"] == expected
    assert expected != check_lines(*lines)
    state = menu["description_placeholders"]["state"]
    assert state.startswith(selector_text("menu_state", MenuState.LEFT.value, "pl"))
    assert main_label("config", "zones", "pl") in state
    form = await pick(manager_of(hass), menu, "zones")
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
    menu = await open_menu(hass)
    assert menu["type"] is FlowResultType.MENU
    assert menu["description_placeholders"]["checks"] == "- vt_missing"
    assert menu["menu_options"] == [*SIMPLE_MENU, "incomplete"]
    form = await pick(manager_of(hass), menu, "zones")
    assert form["type"] is FlowResultType.FORM
    menu = await send(manager_of(hass), form, {})
    menu = await confirm(hass, menu, "when")
    result = await finish(hass, menu)
    assert result["type"] is FlowResultType.CREATE_ENTRY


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


@pytest.mark.parametrize(
    ("stored", "offered", "existing", "expected"),
    [
        (["a", "b"], ["a", "b"], ["a", "b"], []),
        (["a", "b"], ["a"], ["a", "b"], ["b"]),
        (["a", "b"], ["a"], ["a"], []),
        (["a", "b"], ["a"], None, ["b"]),
        (["a", "b"], [], None, ["a", "b"]),
        (["a", "b"], [], ["a", "b", "c"], ["a", "b"]),
        (["a", "b"], [], [], []),
        ([], ["a"], ["a"], []),
        (["gone"], ["a"], ["a"], []),
    ],
    ids=[
        "all-offered",
        "one-not-offered-exists",
        "one-not-offered-gone",
        "unreadable-keeps",
        "unreadable-keeps-all",
        "nothing-offered-exists",
        "nothing-offered-gone",
        "nothing-stored",
        "stored-gone",
    ],
)
def test_kept_alone(
    stored: list[str], offered: list[str], existing: list[str] | None, expected: list[str]
) -> None:
    """Zones not offered now: kept while VT's thermostat exists (or its entries cannot be read),
    dropped once it is gone. The offered ones are the form's to answer, never kept here."""
    assert sorted(kept_alone(stored, offered, existing)) == expected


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


@pytest.mark.parametrize(
    "step",
    [Step.WHEN, Step.ADVANCED_REQUESTS, Step.ADVANCED_CALL, Step.ADVANCED_STALE],
    ids=lambda step: step.value,
)
def test_a_field_schema_has_every_key_of_its_step_with_the_shown_values(step: Step) -> None:
    values = form_values({"level": "simple", "alone": []}, step)
    form = {"data_schema": form_schema(step, values)}
    assert set(fields(form)) == {field.key for field in FIELDS if field.step is step}
    for field in FIELDS:
        if field.step is not step:
            continue
        if field.optional:
            assert default_of(form, field.key) is MISSING  # an empty field means "off"
            continue
        assert default_of(form, field.key) == values[field.key], field.key
        if not field.flag:
            config = selector_config(form, field.key)
            assert (config["min"], config["max"]) == shown_range(field)
            assert config["step"] == field.step_size
            assert config["mode"] == "box"
            if field.unit.value:
                assert config["unit_of_measurement"] == field.unit.value
            else:
                assert "unit_of_measurement" not in config


def test_an_optional_field_suggests_its_value_only_when_it_has_one() -> None:
    empty = {"data_schema": form_schema(Step.WHEN, form_values({}, Step.WHEN))}
    assert suggested_of(empty, "power_on_w") is MISSING
    assert suggested_of(empty, "power_off_w") is MISSING
    values = {**form_values({}, Step.WHEN), "power_on_w": 3000.0, "power_off_w": 2100.0}
    given = {"data_schema": form_schema(Step.WHEN, values)}
    assert suggested_of(given, "power_on_w") == 3000.0
    assert suggested_of(given, "power_off_w") == 2100.0
    # the form accepts both left empty
    assert "power_on_w" not in given["data_schema"]({"wait_on_k": 0.5, "wait_min": 20})


def test_the_field_forms_take_their_defaults_from_the_cores_dataclasses() -> None:
    values = form_values({"level": "simple", "alone": []}, Step.WHEN)
    form = {"data_schema": form_schema(Step.WHEN, values)}
    assert default_of(form, "wait_on_k") == ZoneParams().wait_on_k
    assert default_of(form, "wait_min") == round(ZoneParams().wait_s / 60, 6)
