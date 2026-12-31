"""The configuration flow: a menu of Home and Zones, then "Create" — only when the home page is
confirmed, every zone VT counts has a way of calling chosen, and the whole passes the checks.

Written from the plan, not from the code. VT is dressed in Home Assistant (``tests/vt_fakes.py``,
``tests/flows.py``); the flow is walked as the frontend would walk it. What is checked is what the
user is told (the step, the error on its section or field, the menu's description), what is stored
in the entry, and what the runtime then judges with; texts are read from the translations file,
never copied. Every default is read from the core at run time.
"""

from __future__ import annotations

import math
import re
from contextlib import nullcontext
from dataclasses import replace
from typing import Any
from unittest.mock import AsyncMock, PropertyMock, patch

import pytest
from homeassistant import config_entries
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType, InvalidData, UnknownFlow
from homeassistant.helpers import entity_registry as er
from homeassistant.util.unit_system import METRIC_SYSTEM, US_CUSTOMARY_SYSTEM
from pytest_homeassistant.common import MockConfigEntry

from custom_components.vtherm_zone_boiler_demand import config_flow as config_flow_module
from custom_components.vtherm_zone_boiler_demand.config_flow import (
    TITLE,
    VtCheck,
    ZoneBoilerDemandConfigFlow,
    _Parts,
    async_checks_text,
    error_number,
    field_entry,
    flatten_answers,
    vt_checks,
    zones_offer,
)
from custom_components.vtherm_zone_boiler_demand.const import DOMAIN
from custom_components.vtherm_zone_boiler_demand.core.params import (
    HeatParams,
    HouseParams,
    Way,
)
from custom_components.vtherm_zone_boiler_demand.options import (
    CELSIUS,
    FAHRENHEIT,
    Group,
    OptionError,
    OptionField,
    Settings,
    Step,
    Unit,
    field_of,
    shown_range,
)
from custom_components.vtherm_zone_boiler_demand.runtime import ControlState, ZbdRuntime
from custom_components.vtherm_zone_boiler_demand.vt_boundary import VtBoiler, VtCentral
from custom_components.vtherm_zone_boiler_demand.zones import VtZone
from tests.flows import (
    ERROR_CASES,
    MISSING,
    check_lines,
    conditions,
    default_of,
    error_codes,
    error_text,
    field_label,
    fields,
    main_label,
    no_percent,
    pick,
    relay,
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
    THRESHOLD_ENTITIES,
    VT_DOMAIN,
    FakeApi,
    NumberService,
    OtherDecider,
    add_threshold,
    central_infos,
    decider_api,
    reset_vtherm_api_class,
    set_state,
    store_api,
)

OOR = OptionError.OUT_OF_RANGE.value
HOUSE = HouseParams()
PUMP = "switch.pump"
TOGETHER = {"way": "percent", "start_by": "together"}
HELPS = {"way": "percent", "start_by": "helps"}


def alone_from(watts: object) -> dict[str, Any]:
    """A zone by power that also calls alone from ``watts``."""
    return {"way": "percent", "start_by": "alone_from", "own_w": watts}


MENU = ["home", "zones"]
MANY = "many"
"""The list's entry that leads to the page of many zones."""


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
    return await manager_of(hass).async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})


async def open_menu(hass: HomeAssistant) -> Any:
    menu = await start(hass)
    assert menu["type"] is FlowResultType.MENU
    assert menu["step_id"] == "menu"
    return menu


async def confirm(hass: HomeAssistant, menu: Any, option: str, answers: Any = None) -> Any:
    form = await pick(manager_of(hass), menu, option)
    assert form["type"] is FlowResultType.FORM, (option, form)
    return await send(manager_of(hass), form, answers or {})


async def open_zone(hass: HomeAssistant, menu: Any, uid: str) -> Any:
    zones = await pick(manager_of(hass), menu, "zones")
    form = await send(manager_of(hass), zones, {"zone": uid})
    assert form["step_id"] == "zone", form
    return form


async def back_to_menu(hass: HomeAssistant, zones: Any) -> Any:
    """The list of zones sent as it is shown: "Back to the menu" is chosen at first."""
    menu = await send(manager_of(hass), zones, {})
    assert menu["type"] is FlowResultType.MENU, menu
    return menu


async def set_zone(hass: HomeAssistant, menu: Any, uid: str, **answers: Any) -> Any:
    """One zone saved through its form; the menu again."""
    form = await open_zone(hass, menu, uid)
    zones = await send(manager_of(hass), form, answers or {"way": Way.TEMPERATURE.value})
    assert zones["step_id"] == "zones", zones
    return await back_to_menu(hass, zones)


async def choose_ways(hass: HomeAssistant, menu: Any) -> Any:
    """A way for every zone the list offers."""
    zones = await pick(manager_of(hass), menu, "zones")
    if "data_schema" not in zones or zones["data_schema"] is None:
        return await back_to_menu(hass, zones)
    other = {default_of(zones, "zone"), MANY}
    uids = [value for value, _ in select_options(zones, "zone") if value not in other]
    menu = await back_to_menu(hass, zones)
    for uid in uids:
        menu = await set_zone(hass, menu, uid)
    return menu


async def confirm_basics(hass: HomeAssistant, menu: Any) -> Any:
    """Everything "Create" asks for: the home page and a way for every zone offered."""
    return await choose_ways(hass, await confirm(hass, menu, "home"))


async def finish(hass: HomeAssistant, menu: Any) -> Any:
    return await pick(manager_of(hass), menu, "finish")


def entries(hass: HomeAssistant) -> list[Any]:
    return hass.config_entries.async_entries(DOMAIN)


def handler_of(hass: HomeAssistant, result: Any) -> Any:
    return manager_of(hass)._progress[result["flow_id"]]


def state_of(menu: Any) -> str:
    state: str = menu["description_placeholders"]["state"]
    return state


def repr_type(value: object) -> str:
    return type(value).__name__


def vt_power(hass: HomeAssistant, state: str, unit: str | None = "W") -> None:
    """VT's own power threshold of its central boiler, with the unit VT's number carries."""
    attributes = {} if unit is None else {"unit_of_measurement": unit}
    set_state(hass, THRESHOLD_ENTITIES["power"], state, **attributes)


# --- the path -------------------------------------------------------------------------------------


async def test_the_first_step_is_the_menu_of_home_and_zones(hass: HomeAssistant) -> None:
    vt_house(hass)
    menu = await open_menu(hass)
    assert menu["menu_options"] == [*MENU, "incomplete"]
    assert entries(hass) == []


def test_the_flow_class_is_version_one() -> None:
    assert ZoneBoilerDemandConfigFlow.VERSION == 1


async def test_the_setup_needs_the_home_page_and_a_way_for_every_zone(
    hass: HomeAssistant,
) -> None:
    vt_house(hass)
    menu = await open_menu(hass)
    assert main_label("config", "home") in state_of(menu)
    menu = await confirm(hass, menu, "home")
    assert menu["menu_options"] == [*MENU, "incomplete"]
    assert state_of(menu) == selector_text("menu_state", "zones_left", zones="Zone A, Zone B")
    menu = await set_zone(hass, menu, "za")
    assert menu["menu_options"][-1] == "incomplete"
    assert "Zone B" in state_of(menu)
    assert "Zone A" not in state_of(menu)
    assert "Zone C" not in state_of(menu)  # not counted: never asked
    menu = await set_zone(hass, menu, "zb", **TOGETHER)
    assert menu["menu_options"] == [*MENU, "finish"]
    assert state_of(menu) == selector_text("menu_state", "ready")
    result = await finish(hass, menu)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == TITLE == "Zone Boiler Demand"
    assert result["data"] == {}
    assert result["options"] == {"zones": {"za": {"way": "temperature"}, "zb": TOGETHER}}
    await hass.async_block_till_done()
    [entry] = entries(hass)
    assert entry.state is ConfigEntryState.LOADED
    assert entry.runtime_data.settings.zone_of("za").way is Way.TEMPERATURE
    assert entry.runtime_data.settings.zone_of("zb").way is Way.PERCENT


async def test_zones_alone_without_the_home_page_do_not_complete_the_setup(
    hass: HomeAssistant,
) -> None:
    vt_house(hass)
    menu = await choose_ways(hass, await open_menu(hass))
    assert menu["menu_options"][-1] == "incomplete"
    form = await pick(manager_of(hass), menu, "incomplete")
    assert form["step_id"] == "home"


@pytest.mark.parametrize("house", ["unreadable", "vt_missing", "no_zones", "none_counted"])
async def test_the_setup_can_be_finished_where_no_zone_is_known(
    hass: HomeAssistant, house: str
) -> None:
    vt_house(
        hass,
        loaded=house != "vt_missing",
        zones=() if house == "no_zones" else (("za", "Zone A", house != "none_counted"),),
    )
    context = vt_entries_unreadable(hass) if house == "unreadable" else nullcontext()
    with context:
        menu = await confirm(hass, await open_menu(hass), "home")
        assert menu["menu_options"][-1] == "finish"
        assert state_of(menu) == selector_text("menu_state", "ready_no_zones")
        result = await finish(hass, menu)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["options"] == {}


async def test_incomplete_with_every_part_confirmed_shows_the_menu_again(
    hass: HomeAssistant,
) -> None:
    vt_house(hass)
    menu = await confirm_basics(hass, await open_menu(hass))
    again = await handler_of(hass, menu).async_step_incomplete()
    assert again["step_id"] == "menu"
    assert again["menu_options"][-1] == "finish"


async def test_closing_the_setup_creates_nothing(hass: HomeAssistant) -> None:
    vt_house(hass)
    menu = await confirm_basics(hass, await open_menu(hass))
    manager_of(hass).async_abort(menu["flow_id"])
    await hass.async_block_till_done()
    assert entries(hass) == []


# --- the home page --------------------------------------------------------------------------------


async def home_form(hass: HomeAssistant) -> Any:
    return await pick(manager_of(hass), await open_menu(hass), "home")


async def test_the_home_page_has_three_sections_and_the_cores_defaults(
    hass: HomeAssistant,
) -> None:
    form = await home_form(hass)
    assert sections_of(form) == {
        "temperature": ["limit_k", "end_k", "lasts_min"],
        "power": ["hysteresis_w"],  # no start: that is VT's own threshold
        "held_off": ["held_off_entity"],
        "common": ["overrun_by", "overrun_min", "pump_entity"],
    }
    assert default_of(form, "limit_k") == HOUSE.limit_k
    assert default_of(form, "hysteresis_w") == HOUSE.hysteresis_w
    assert default_of(form, "overrun_min") == HeatParams().overrun_s / 60
    assert default_of(form, "overrun_by") == "minutes"
    assert shown_of(form, "pump_entity") is MISSING
    assert shown_of(form, "held_off_entity") is MISSING
    assert conditions(form, "held_off_entity") == set()


async def test_a_dependent_field_of_the_home_page_carries_its_condition(
    hass: HomeAssistant,
) -> None:
    form = await home_form(hass)
    assert conditions(form, "overrun_min") == {("overrun_by", "minutes")}
    assert conditions(form, "pump_entity") == {("overrun_by", "entity")}
    for key in ("limit_k", "lasts_min", "hysteresis_w", "overrun_by"):
        assert conditions(form, key) == set(), key


@pytest.mark.parametrize("units", [METRIC_SYSTEM, US_CUSTOMARY_SYSTEM], ids=["metric", "us"])
async def test_the_hysteresis_is_asked_in_watts_and_stored_as_typed(
    hass: HomeAssistant, units: Any
) -> None:
    hass.config.units = units
    form = await home_form(hass)
    config = selector_config(form, "hysteresis_w")
    assert (config["unit_of_measurement"], config["step"], config["mode"]) == ("W", 10, "box")
    assert not {"min", "max"} & set(config)  # the plugin refuses, and says why
    menu = await send(manager_of(hass), form, {"hysteresis_w": 80})
    assert menu["type"] is FlowResultType.MENU
    assert handler_of(hass, menu)._options == {"house": {"hysteresis_w": 80.0}}
    form = await pick(manager_of(hass), menu, "home")
    assert default_of(form, "hysteresis_w") == 80
    menu = await send(manager_of(hass), form, {"hysteresis_w": HOUSE.hysteresis_w})
    assert handler_of(hass, menu)._options == {}


@pytest.mark.parametrize("watts", [0, 5000])
async def test_both_ends_of_the_hysteresis_are_taken(hass: HomeAssistant, watts: int) -> None:
    menu = await send(manager_of(hass), await home_form(hass), {"hysteresis_w": watts})
    assert menu["type"] is FlowResultType.MENU
    assert handler_of(hass, menu)._options == {"house": {"hysteresis_w": watts}}


@pytest.mark.parametrize("language", ["en", "pl"])
async def test_a_refused_hysteresis_is_named_with_its_range_in_watts(
    hass: HomeAssistant, language: str
) -> None:
    hass.config.language = language
    again = await send(manager_of(hass), await home_form(hass), {"hysteresis_w": 5001})
    placeholders = again["description_placeholders"]
    label = field_label("config", "home", "hysteresis_w", language)
    assert (placeholders["field"], placeholders["low"], placeholders["high"]) == (
        label,
        "0 W",
        "5000 W",
    )
    assert default_of(again, "hysteresis_w") == 5001  # what was typed stays
    assert handler_of(hass, again)._options == {}


async def test_a_hidden_value_is_dropped_also_inside_a_section(hass: HomeAssistant) -> None:
    form = await home_form(hass)
    sent = await send(manager_of(hass), form, {"overrun_by": "minutes", "pump_entity": PUMP})
    assert sent["type"] is FlowResultType.MENU
    assert "heat" not in handler_of(hass, sent)._options


@pytest.mark.parametrize(
    ("typed", "errors"),
    [case[1:] for case in ERROR_CASES],
    ids=[case[0] for case in ERROR_CASES],
)
async def test_a_wrong_answer_stands_on_its_section_and_nothing_is_stored(
    hass: HomeAssistant, typed: dict[str, Any], errors: dict[str, str]
) -> None:
    form = await home_form(hass)
    again = await send(manager_of(hass), form, typed)
    assert again["type"] is FlowResultType.FORM
    assert again["step_id"] == "home"
    assert error_codes(again) == errors
    assert entries(hass) == []


async def test_a_refused_page_keeps_the_choices_just_made(hass: HomeAssistant) -> None:
    form = await home_form(hass)
    again = await send(
        manager_of(hass), form, {"overrun_by": "entity", "limit_k": 0.5, "lasts_min": 3}
    )
    assert error_codes(again) == {"common": "wrong_entity"}
    assert default_of(again, "overrun_by") == "entity"
    assert default_of(again, "limit_k") == 0.5
    assert default_of(again, "lasts_min") == 3


@pytest.mark.parametrize("gone", [{"end_pct": 20}, {"limit_pct": 20}])
async def test_the_home_has_no_setting_by_per_cent(
    hass: HomeAssistant, gone: dict[str, Any]
) -> None:
    """Negative: the former fields are none of the page's; sent all the same, nothing is stored."""
    form = await home_form(hass)
    assert not set(gone) & set(fields(form))
    for answers in (gone, {"percent": gone}):
        with pytest.raises(InvalidData):
            await send(manager_of(hass), form, answers)
        assert handler_of(hass, form)._options == {}


@pytest.mark.parametrize(
    ("state", "unit", "power"),
    [
        ("1500", "W", "1500 W"),
        ("1.5", "kW", "1500 W"),
        ("0.5", "kW", "500 W"),
        ("10000", "W", "10000 W"),
    ],
)
async def test_the_home_page_says_vts_power_threshold_in_watts(
    hass: HomeAssistant, state: str, unit: str, power: str
) -> None:
    vt_house(hass)
    vt_power(hass, state, unit)
    form = await home_form(hass)
    note = form["description_placeholders"]["threshold_note"]
    assert note == selector_text("threshold_note", "set", power=power)


@pytest.mark.parametrize("unit", ["W", "kW"])
async def test_a_power_threshold_that_is_off_is_said_on_the_home_page(
    hass: HomeAssistant, unit: str
) -> None:
    vt_house(hass)
    vt_power(hass, "0", unit)
    form = await home_form(hass)
    note = form["description_placeholders"]["threshold_note"]
    assert note == selector_text("threshold_note", "off")


@pytest.mark.parametrize(
    ("state", "unit"),
    [
        (None, None),
        ("unavailable", "W"),
        ("unknown", "W"),
        ("nan", "W"),
        ("much", "W"),
        ("1500", None),
        ("1500", "MW"),
        ("1500", "%"),
    ],
    ids=["no-entity", "unavailable", "unknown", "nan", "text", "no-unit", "megawatts", "per-cent"],
)
async def test_a_power_threshold_that_cannot_be_read_is_never_said_as_a_number_or_as_off(
    hass: HomeAssistant, state: str | None, unit: str | None
) -> None:
    vt_house(hass, power=None)
    if state is not None:
        add_threshold(hass, "power", None)
        vt_power(hass, state, unit)
    form = await home_form(hass)
    note = form["description_placeholders"]["threshold_note"]
    assert note == selector_text("threshold_note", "unknown")


async def test_the_threshold_said_is_the_one_vt_has_now(hass: HomeAssistant) -> None:
    """VT's number is changed while the setup is open: the page opened again says the new one."""
    vt_house(hass)
    vt_power(hass, "1500")
    menu = await open_menu(hass)
    form = await pick(manager_of(hass), menu, "home")
    menu = await send(manager_of(hass), form, {})
    vt_power(hass, "900")
    form = await pick(manager_of(hass), menu, "home")
    note = form["description_placeholders"]["threshold_note"]
    assert note == selector_text("threshold_note", "set", power="900 W")


@pytest.mark.parametrize("runtime_data", [None, "not a runtime", object()], ids=repr_type)
async def test_without_a_running_plugin_the_threshold_is_the_one_shown(
    hass: HomeAssistant, runtime_data: Any
) -> None:
    """Nothing holds an earlier one: what VT shows is what a start would take."""
    vt_house(hass)
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    if runtime_data is not None:
        entry.runtime_data = runtime_data
    vt_power(hass, "500", "W")
    assert zones_offer(hass).threshold_w == 500.0
    vt_power(hass, "500", "kW")
    assert zones_offer(hass).threshold_w == 500_000.0


async def test_by_temperature_nothing_is_refused(hass: HomeAssistant) -> None:
    form = await home_form(hass)
    result = await send(manager_of(hass), form, {"limit_k": 0, "end_k": 0})
    assert result["type"] is FlowResultType.MENU


async def test_the_pump_of_each_domain_and_own_entities(hass: HomeAssistant) -> None:
    live = register_own(hass, "left_by_an_earlier_setup")
    form = await home_form(hass)
    assert live in selector_config(form, "pump_entity")["exclude_entities"]
    with pytest.raises(InvalidData):
        await send(manager_of(hass), form, {"overrun_by": "entity", "pump_entity": live})
    late = register_own(hass, "registered_late")
    again = await send(manager_of(hass), form, {"overrun_by": "entity", "pump_entity": late})
    assert error_codes(again) == {"common": OptionError.OWN_ENTITY.value}
    done = await send(
        manager_of(hass), again, {"overrun_by": "entity", "pump_entity": "input_boolean.pump"}
    )
    assert done["type"] is FlowResultType.MENU
    assert handler_of(hass, done)._options["heat"] == {"pump_entity_id": "input_boolean.pump"}


@pytest.mark.parametrize(
    "bad", ["sensor.pump", "light.pump", "binary_sensor.", "pump", 5, True, ["switch.a"]], ids=repr
)
async def test_a_pump_that_is_no_switch_like_entity_is_refused(
    hass: HomeAssistant, bad: Any
) -> None:
    form = await home_form(hass)
    try:
        result = await send(manager_of(hass), form, {"overrun_by": "entity", "pump_entity": bad})
    except InvalidData:
        return
    assert result["type"] is FlowResultType.FORM
    assert entries(hass) == []


async def test_the_entity_that_holds_the_heating_off_and_own_entities(
    hass: HomeAssistant,
) -> None:
    live = register_own(hass, "left_by_an_earlier_setup")
    form = await home_form(hass)
    assert live in selector_config(form, "held_off_entity")["exclude_entities"]
    with pytest.raises(InvalidData):
        await send(manager_of(hass), form, {"held_off_entity": live})
    late = register_own(hass, "registered_late")
    again = await send(manager_of(hass), form, {"held_off_entity": late})
    assert error_codes(again) == {"held_off": OptionError.OWN_ENTITY.value}
    done = await send(manager_of(hass), again, {"held_off_entity": "input_boolean.heating_off"})
    assert done["type"] is FlowResultType.MENU
    assert handler_of(hass, done)._options["held_off"] == {"entity_id": "input_boolean.heating_off"}
    # the page opens with it, and an answer without the field removes it
    shown = await pick(manager_of(hass), done, "home")
    assert suggested_of(shown, "held_off_entity") == "input_boolean.heating_off"
    emptied = await send(manager_of(hass), shown, {})
    assert "held_off" not in handler_of(hass, emptied)._options


@pytest.mark.parametrize(
    "bad", ["sensor.hold", "binary_sensor.", "hold", 5, True, ["switch.a"]], ids=repr
)
async def test_an_entity_that_cannot_hold_the_heating_off_is_refused(
    hass: HomeAssistant, bad: Any
) -> None:
    form = await home_form(hass)
    try:
        result = await send(manager_of(hass), form, {"held_off_entity": bad})
    except InvalidData:
        return
    assert result["type"] is FlowResultType.FORM
    assert entries(hass) == []


async def test_fahrenheit_is_shown_without_an_offset_and_stored_in_kelvin(
    hass: HomeAssistant,
) -> None:
    hass.config.units = US_CUSTOMARY_SYSTEM
    form = await home_form(hass)
    assert default_of(form, "limit_k") == pytest.approx(round(HOUSE.limit_k * 1.8, 2))
    assert selector_config(form, "limit_k")["unit_of_measurement"] == "°F"
    menu = await send(manager_of(hass), form, {"limit_k": 0.36})
    assert handler_of(hass, menu)._options == {"house": {"limit_k": pytest.approx(0.2)}}


# --- the zones ------------------------------------------------------------------------------------

POWERS = {"za": relay(2000), "zb": relay(500), "zc": relay(1000)}
THREE = (("za", "Zone A", True), ("zb", "Zone B", True), ("zc", "Zone C", True))


async def zones_form(hass: HomeAssistant) -> Any:
    return await pick(manager_of(hass), await open_menu(hass), "zones")


def labels(form: Any) -> dict[str, str]:
    return dict(select_options(form, "zone"))


async def test_the_list_offers_the_counted_zones_and_the_way_back(hass: HomeAssistant) -> None:
    vt_house(hass)
    form = await zones_form(hass)
    back = default_of(form, "zone")
    assert set(labels(form)) == {MANY, "za", "zb", back}
    assert select_options(form, "zone")[0] == (MANY, selector_text("zone_line", "many"))
    assert select_options(form, "zone")[-1] == (back, selector_text("zone_line", "back"))


async def test_the_list_shows_each_zone_in_a_few_words(hass: HomeAssistant) -> None:
    vt_house(hass, zones=THREE, data=POWERS | {"zc": no_percent()})
    vt_power(hass, "600")
    menu = await set_zone(hass, await open_menu(hass), "za", way="temperature")
    menu = await set_zone(hass, menu, "zb", **HELPS)
    form = await pick(manager_of(hass), menu, "zones")
    found = labels(form)
    assert found["zc"] == f"Zone C · {selector_text('zone_line', 'no_way')}"
    assert [value for value, _ in select_options(form, "zone")][:2] == [MANY, "zc"]
    assert found["za"].startswith(f"Zone A · {selector_text('zone_line', 'temperature')} · ")
    assert "°C" in found["za"]
    assert found["zb"] == (
        f"Zone B · {selector_text('zone_line', 'percent')} · {selector_text('zone_line', 'helps')}"
    )


@pytest.mark.parametrize("data", [None, {"za": no_percent()}], ids=["percent", "none"])
async def test_no_way_is_preselected(hass: HomeAssistant, data: Any) -> None:
    vt_house(hass, data=data)
    form = await open_zone(hass, await open_menu(hass), "za")
    assert default_of(form, "way") is MISSING
    assert form["description_placeholders"]["zone"] == "Zone A"
    with pytest.raises(InvalidData):
        await send(manager_of(hass), form, {})
    assert handler_of(hass, form)._options == {}


async def test_a_dependent_field_carries_its_conditions(hass: HomeAssistant) -> None:
    vt_house(hass)
    form = await open_zone(hass, await open_menu(hass), "za")
    assert set(fields(form)) == {
        "way",
        "may_call",
        "limit_by",
        "own_k",
        "start_by",
        "own_w",
        "keep",
    }
    assert conditions(form, "may_call") == {("way", "temperature")}
    assert conditions(form, "limit_by") == {("way", "temperature")}
    assert conditions(form, "own_k") == {("way", "temperature"), ("limit_by", "value")}
    assert conditions(form, "start_by") == {("way", "percent")}
    assert conditions(form, "own_w") == {("way", "percent"), ("start_by", "alone_from")}
    assert conditions(form, "way") == set()
    assert default_of(form, "may_call") is True
    assert default_of(form, "limit_by") == "auto"
    assert default_of(form, "keep") == "while_cold"
    assert [value for value, _ in select_options(form, "limit_by")] == ["auto", "value"]
    assert [value for value, _ in select_options(form, "start_by")] == [
        "together",
        "alone_from",
        "helps",
    ]


def test_a_field_of_two_cases_on_one_choice_is_shown_for_the_answers_of_both() -> None:
    """No setting has two such cases today: one that gets them is not to be shown for the third
    answer too."""
    keep = field_of("keep")
    assert keep is not None
    item = replace(keep, when=(("start_by", "helps"),), or_when=(("start_by", "together"),))
    assert config_flow_module._visible(item) == [
        {"field": "start_by", "operator": "in", "value": ["helps", "together"]}
    ]


async def test_nothing_is_chosen_beforehand_of_when_a_zone_by_power_starts(
    hass: HomeAssistant,
) -> None:
    vt_house(hass)
    form = await open_zone(hass, await open_menu(hass), "za")
    assert shown_of(form, "start_by") is MISSING


@pytest.mark.parametrize("given", [{}, {"start_by": "sometimes"}, {"start_by": None}], ids=repr)
async def test_by_power_a_zone_is_not_saved_without_that_choice(
    hass: HomeAssistant, given: dict[str, Any]
) -> None:
    """Negative: nothing is taken for the user."""
    vt_house(hass)
    form = await open_zone(hass, await open_menu(hass), "za")
    try:
        result = await send(manager_of(hass), form, {"way": "percent", **given})
    except InvalidData:
        assert handler_of(hass, form)._options == {}
        return
    assert result["step_id"] == "zone"
    assert set(error_codes(result)) == {"start_by"}
    assert handler_of(hass, result)._options == {}


@pytest.mark.parametrize(
    ("answers", "stored"),
    [
        (TOGETHER, TOGETHER),
        (HELPS, HELPS),
        (alone_from(300), alone_from(300)),
        (TOGETHER | {"own_w": 300}, TOGETHER),
        (HELPS | {"own_w": 300}, HELPS),
        (HELPS | {"keep": "never"}, HELPS | {"keep": "never"}),
        (TOGETHER | {"limit_by": "value", "own_k": 0.5}, TOGETHER),
        ({"way": "temperature", "start_by": "alone_from", "own_w": 300}, {"way": "temperature"}),
        (
            {"way": "temperature", "limit_by": "value", "own_k": 0.5},
            {"way": "temperature", "own_k": 0.5},
        ),
        ({"way": "temperature", "may_call": False}, {"way": "temperature", "may_call": False}),
    ],
    ids=[
        "together",
        "helps",
        "alone-from",
        "together-has-no-watts",
        "helps-has-no-watts",
        "helps-never-kept",
        "power-has-no-kelvin",
        "temperature-has-no-watts",
        "temperature-own-limit",
        "temperature-not-alone",
    ],
)
async def test_only_what_stands_on_the_page_for_the_choices_made_is_stored(
    hass: HomeAssistant, answers: dict[str, Any], stored: dict[str, Any]
) -> None:
    vt_house(hass)
    form = await open_zone(hass, await open_menu(hass), "za")
    result = await send(manager_of(hass), form, answers)
    assert result["step_id"] == "zones"
    assert handler_of(hass, result)._options == {"zones": {"za": stored}}


async def test_watts_given_are_shown_again_and_go_with_their_choice(hass: HomeAssistant) -> None:
    vt_house(hass)
    menu = await set_zone(hass, await open_menu(hass), "za", **alone_from(300))
    form = await open_zone(hass, menu, "za")
    assert shown_of(form, "start_by") == "alone_from"
    assert shown_of(form, "own_w") == 300
    assert selector_config(form, "own_w")["unit_of_measurement"] == "W"
    zones = await send(manager_of(hass), form, {})  # sent as shown: nothing moves
    assert handler_of(hass, zones)._options == {"zones": {"za": alone_from(300)}}
    form = await open_zone(hass, await back_to_menu(hass, zones), "za")
    zones = await send(manager_of(hass), form, {"start_by": "together"})
    assert handler_of(hass, zones)._options == {"zones": {"za": TOGETHER}}


@pytest.mark.parametrize(
    ("record", "shown"),
    [
        ({"way": "percent"}, "together"),
        ({"way": "percent", "may_call": False}, "helps"),
        ({"way": "percent", "own_pct": 0.3}, "together"),
    ],
    ids=["plain", "may-not-call", "old-per-cent"],
)
async def test_a_record_of_an_earlier_version_is_shown_by_what_it_said(
    hass: HomeAssistant, record: dict[str, Any], shown: str
) -> None:
    vt_house(hass)
    entry = MockConfigEntry(domain=DOMAIN, data={}, options={"zones": {"za": record}})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    manager = hass.config_entries.options
    menu = await manager.async_init(entry.entry_id)
    zones = await manager.async_configure(menu["flow_id"], {"next_step_id": "zones"})
    form = await send(manager, zones, {"zone": "za"})
    assert shown_of(form, "start_by") == shown


async def test_saving_a_zone_returns_to_the_list(hass: HomeAssistant) -> None:
    vt_house(hass)
    form = await open_zone(hass, await open_menu(hass), "za")
    result = await send(manager_of(hass), form, TOGETHER)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "zones"
    assert handler_of(hass, result)._options == {"zones": {"za": TOGETHER}}


@pytest.mark.parametrize(
    ("data", "offered", "note"),
    [
        (relay(), ["temperature", "percent"], None),
        ({}, ["temperature", "percent"], None),
        (no_percent(), ["temperature"], "no_percent"),
    ],
    ids=["has", "unknown", "none"],
)
async def test_by_power_is_offered_only_where_the_thermostat_says_its_request(
    hass: HomeAssistant, data: dict[str, Any], offered: list[str], note: str | None
) -> None:
    vt_house(hass, data={"za": data})
    form = await open_zone(hass, await open_menu(hass), "za")
    assert [value for value, _ in select_options(form, "way")] == offered
    expected = "" if note is None else selector_text("way_note", note)
    assert form["description_placeholders"]["way_note"] == expected


async def test_a_stored_way_by_power_that_vt_no_longer_serves_is_kept_and_said(
    hass: HomeAssistant,
) -> None:
    vt_house(hass)
    menu = await set_zone(hass, await open_menu(hass), "za", **TOGETHER)
    entry = hass.config_entries.async_get_entry("za")
    assert entry is not None
    hass.config_entries.async_update_entry(entry, data={**entry.data, **no_percent()})
    form = await open_zone(hass, menu, "za")
    assert "percent" in [value for value, _ in select_options(form, "way")]
    assert default_of(form, "way") == "percent"
    assert form["description_placeholders"]["way_note"] == selector_text("way_note", "lost")
    zones = await send(manager_of(hass), form, {})
    assert handler_of(hass, zones)._options == {"zones": {"za": TOGETHER}}


async def test_a_zone_gone_meanwhile_writes_nothing(hass: HomeAssistant) -> None:
    vt_house(hass)
    form = await open_zone(hass, await open_menu(hass), "za")
    await hass.config_entries.async_remove("za")
    result = await send(manager_of(hass), form, {"way": "temperature"})
    assert result["step_id"] == "zones"
    assert handler_of(hass, result)._options == {}


@pytest.mark.parametrize(
    ("house", "note"),
    [("vt_missing", "vt_missing"), ("unreadable", "unreadable"), ("none", "none")],
)
async def test_the_list_without_zones_says_why_and_leads_back(
    hass: HomeAssistant, house: str, note: str
) -> None:
    vt_house(hass, loaded=house != "vt_missing", zones=(("za", "Zone A", house != "none"),))
    context = vt_entries_unreadable(hass) if house == "unreadable" else nullcontext()
    with context:
        form = await zones_form(hass)
        assert form["description_placeholders"]["note"] == selector_text("zones_note", note)
        assert form["description_placeholders"]["power_note"] == ""
        assert list(labels(form)) == [default_of(form, "zone")]
        await back_to_menu(hass, form)


@pytest.mark.parametrize(
    ("power", "unit", "named"),
    [
        (1, "W", True),
        (1, "kW", True),
        (19.9, "W", True),
        (20, "W", False),
        (1.5, "kW", False),
        (10_000, "kW", False),
        (12_000, "kW", True),
    ],
)
async def test_the_zones_without_a_power_are_named(
    hass: HomeAssistant, power: float, unit: str, named: bool
) -> None:
    vt_house(hass, data={"za": relay(power, unit=unit), "zb": relay(1000)})
    form = await zones_form(hass)
    note = form["description_placeholders"]["power_note"]
    assert note == (selector_text("power_note", "no_power", zones="Zone A") if named else "")


async def test_with_one_counted_zone_there_is_no_note_on_power(hass: HomeAssistant) -> None:
    vt_house(hass, zones=(("za", "Zone A", True),), data={"za": relay(1)})
    form = await zones_form(hass)
    assert form["description_placeholders"]["power_note"] == ""


@pytest.mark.parametrize(
    ("uid", "kelvin", "weight"),
    [("za", "0.05 °C", "2 ×"), ("zb", "0.2 °C", "0.5 ×"), ("zc", "0.1 °C", "1 ×")],
)
async def test_the_automatic_figures_are_the_cores(
    hass: HomeAssistant, uid: str, kelvin: str, weight: str
) -> None:
    vt_house(hass, zones=THREE, data=POWERS)
    form = await open_zone(hass, await open_menu(hass), uid)
    auto = form["description_placeholders"]["auto"]
    assert selector_text("auto_note", "temperature", own_k=kelvin) in auto
    assert selector_text("auto_note", "weight", weight=weight) in auto
    assert "%" not in auto


async def test_an_automatic_figure_is_rounded_up(hass: HomeAssistant) -> None:
    data = {"za": relay(1350), "zb": relay(1000), "zc": relay(1000)}
    vt_house(hass, zones=THREE, data=data)
    form = await open_zone(hass, await open_menu(hass), "za")
    auto = form["description_placeholders"]["auto"]
    assert selector_text("auto_note", "temperature", own_k="0.08 °C") in auto


@pytest.mark.parametrize("chosen", [False, True], ids=["no-way-yet", "by-power"])
@pytest.mark.parametrize(
    ("power", "unit", "state", "state_unit", "said"),
    [
        (1000, "W", "400", "W", ("1000 W", "400 W")),
        (1.5, "kW", "1", "kW", ("1500 W", "1000 W")),
        (1000, "W", "1000", "W", ("1000 W", "1000 W")),  # exactly: only at full power
        (10000, "W", "100", "W", ("10000 W", "100 W")),
    ],
)
async def test_a_zone_that_can_reach_vts_threshold_is_told_so(
    hass: HomeAssistant,
    power: object,
    unit: str,
    state: str,
    state_unit: str,
    said: tuple[str, str],
    chosen: bool,
) -> None:
    """The line stands already before a way is chosen: the page shows its field the moment "by
    power" is picked, without asking the plugin again."""
    vt_house(hass, data={"za": relay(power, unit=unit)})
    vt_power(hass, state, state_unit)
    menu = await open_menu(hass)
    if chosen:
        menu = await set_zone(hass, menu, "za", **TOGETHER)
    form = await open_zone(hass, menu, "za")
    named = dict(zip(("power", "threshold"), said, strict=True))
    assert form["description_placeholders"]["alone"] == selector_text("alone", "reaches", **named)


@pytest.mark.parametrize(("power", "state"), [(500, "1000"), (999, "1000"), (20, "10000")])
async def test_a_zone_that_never_reaches_vts_threshold_is_told_so(
    hass: HomeAssistant, power: int, state: str
) -> None:
    vt_house(hass, data={"za": relay(power)})
    vt_power(hass, state)
    menu = await set_zone(hass, await open_menu(hass), "za", **TOGETHER)
    form = await open_zone(hass, menu, "za")
    assert form["description_placeholders"]["alone"] == selector_text(
        "alone", "never", power=f"{power} W", threshold=f"{state} W"
    )


async def test_with_vts_threshold_off_it_is_said(hass: HomeAssistant) -> None:
    vt_house(hass, data={"za": relay(1000)})
    vt_power(hass, "0")
    menu = await set_zone(hass, await open_menu(hass), "za", **TOGETHER)
    form = await open_zone(hass, menu, "za")
    assert form["description_placeholders"]["alone"] == selector_text("alone", "off")


@pytest.mark.parametrize("data", [relay(1), relay(19.9), relay(1, unit="kW"), relay("much"), {}])
async def test_a_zone_without_a_power_is_told_it_starts_nothing(
    hass: HomeAssistant, data: dict[str, Any]
) -> None:
    """Negative: exactly 1 is VT's own default, whatever the unit, so it is no power."""
    vt_house(hass, data={"za": data})
    vt_power(hass, "1000")
    menu = await set_zone(hass, await open_menu(hass), "za", **TOGETHER)
    form = await open_zone(hass, menu, "za")
    assert form["description_placeholders"]["alone"] == selector_text("alone", "no_power")


@pytest.mark.parametrize(
    ("state", "unit"),
    [("unavailable", "W"), ("nan", "W"), ("400", None), ("400", "MW")],
    ids=["unavailable", "nan", "no-unit", "megawatts"],
)
async def test_with_vts_threshold_unreadable_nothing_is_made_up(
    hass: HomeAssistant, state: str, unit: str | None
) -> None:
    """Negative: nor is it said to be off, which would send the user to set what is set."""
    vt_house(hass, data={"za": relay(1000)})
    vt_power(hass, state, unit)
    menu = await set_zone(hass, await open_menu(hass), "za", **TOGETHER)
    form = await open_zone(hass, menu, "za")
    line = form["description_placeholders"]["alone"]
    assert line == selector_text("alone", "unknown") != selector_text("alone", "off")
    assert form["description_placeholders"]["threshold_note"] == selector_text(
        "threshold_note", "unknown"
    )
    assert "400" not in line
    assert not re.search(r"[{}]", line)


def listed(last: str, limit: str = "") -> str:
    """The list's line of Zone A by power."""
    end = selector_text("zone_line", last, "pl").replace("{limit}", limit)
    return f"Zone A · {selector_text('zone_line', 'percent', 'pl')} · {end}"


@pytest.mark.parametrize(
    ("data", "threshold", "answers", "last", "limit"),
    [
        (relay(500), "1000", TOGETHER, "together", ""),
        (relay(1000), "0", TOGETHER, "no_percent", ""),
        (relay(1000), "unavailable", TOGETHER, "no_percent", ""),
        (relay(1), "1000", TOGETHER, "no_percent", ""),
        (relay(1000), "400", alone_from(150), "alone_from", "150 W"),
        (relay(1000), "400", alone_from(1), "alone_from", "1 W"),
        (relay(1000), "0", alone_from(300), "alone_from", "300 W"),
        (relay(500), "1000", HELPS, "helps", ""),
        (relay(500), "0", HELPS, "no_percent", ""),
        (relay(1), "0", alone_from(300), "no_percent", ""),
    ],
    ids=[
        "together",
        "together-off",
        "together-unreadable",
        "together-no-power",
        "from-x",
        "from-1-w",
        "from-x-off",
        "helps",
        "helps-off",
        "from-x-no-power",
    ],
)
async def test_the_list_says_when_a_zone_by_power_starts_the_boiler(
    hass: HomeAssistant,
    data: dict[str, Any],
    threshold: str,
    answers: dict[str, Any],
    last: str,
    limit: str,
) -> None:
    hass.config.language = "pl"
    vt_house(hass, data={"za": data})
    vt_power(hass, threshold)
    menu = await set_zone(hass, await open_menu(hass), "za", **answers)
    form = await pick(manager_of(hass), menu, "zones")
    line = labels(form)["za"]
    assert line == listed(last, limit)
    assert "%" not in line


@pytest.mark.parametrize(
    ("power", "threshold", "value"),
    [
        (1000, "0", 300),  # 30 % of the power
        (1000, "unavailable", 300),
        (1234, "0", 370),  # to 10 W
        (2000, "1000", 600),
    ],
)
async def test_the_watts_open_at_a_share_of_the_zones_power(
    hass: HomeAssistant, power: int, threshold: str, value: int
) -> None:
    vt_house(hass, data={"za": relay(power)})
    vt_power(hass, threshold)
    form = await open_zone(hass, await open_menu(hass), "za")
    assert shown_of(form, "own_w") == value
    zones = await send(manager_of(hass), form, TOGETHER)
    # what the field opens at is only a proposal: not chosen, it is not stored
    assert handler_of(hass, zones)._options == {"zones": {"za": TOGETHER}}


@pytest.mark.parametrize(
    ("power", "threshold"), [(2000, "400"), (1000, "300"), (1000, "75"), (2000, "10"), (2000, "2")]
)
async def test_the_watts_never_open_at_or_over_vts_threshold_nor_under_the_least(
    hass: HomeAssistant, power: int, threshold: str
) -> None:
    vt_house(hass, data={"za": relay(power)})
    vt_power(hass, threshold)
    form = await open_zone(hass, await open_menu(hass), "za")
    shown = shown_of(form, "own_w")
    assert 1 <= shown < float(threshold)


@pytest.mark.parametrize("data", [relay(1), {}])
async def test_without_a_power_the_watts_open_empty(
    hass: HomeAssistant, data: dict[str, Any]
) -> None:
    vt_house(hass, data={"za": data})
    vt_power(hass, "1000")
    form = await open_zone(hass, await open_menu(hass), "za")
    assert shown_of(form, "own_w") is MISSING


@pytest.mark.parametrize("unit", ["celsius", "fahrenheit"])
@pytest.mark.parametrize(
    ("data", "uid", "kelvin"),
    [
        (POWERS, "za", 0.05),
        (POWERS, "zb", 0.2),
        (POWERS, "zc", 0.1),
        ({"za": relay(1350), "zb": relay(1000), "zc": relay(1000)}, "za", 0.075),
    ],
)
async def test_an_own_limits_field_opens_at_the_automatic_figure_never_under_it(
    hass: HomeAssistant, unit: str, data: Any, uid: str, kelvin: float
) -> None:
    if unit == "fahrenheit":
        hass.config.units = US_CUSTOMARY_SYSTEM
    vt_house(hass, zones=THREE, data=data)
    vt_power(hass, "300")
    form = await open_zone(hass, await open_menu(hass), uid)
    figure = kelvin * (1.8 if unit == "fahrenheit" else 1.0)
    item = field_of("own_k")
    assert item is not None
    limits = shown_range(item, FAHRENHEIT if unit == "fahrenheit" else CELSIUS)
    assert limits is not None
    step = selector_config(form, "own_k")["step"]
    shown = default_of(form, "own_k")
    assert figure - 0.001 <= shown < max(figure, limits[0]) + step + 0.001, shown
    assert limits[0] <= shown <= limits[1], shown


@pytest.mark.parametrize(
    ("way", "by", "chosen", "key"),
    [
        ("temperature", "limit_by", "value", "own_k"),
        ("percent", "start_by", "alone_from", "own_w"),
    ],
)
async def test_an_own_limit_with_no_number_is_refused_at_its_field(
    hass: HomeAssistant, way: str, by: str, chosen: str, key: str
) -> None:
    """The step is given the answer itself: Home Assistant's own check of the form stands before
    it, which refuses a null and puts the field's default where an answer is left out."""
    vt_house(hass)
    for extra in ({}, {key: None}):
        form = await open_zone(hass, await open_menu(hass), "za")
        flow = handler_of(hass, form)
        refused = await flow.async_step_zone({"way": way, by: chosen, **extra})
        assert refused["step_id"] == "zone", extra
        assert error_codes(refused) == {key: "out_of_range"}, extra
        assert flow._options == {}


@pytest.mark.parametrize(
    ("delay", "cycle", "share", "watts"),
    [
        (180, 5, "60 %", "600 W"),
        (180, 30, "10 %", "100 W"),
        (180, 3, "100 %", "1000 W"),
        (180, 2, "100 %", "1000 W"),
    ],
)
async def test_the_lines_on_a_relay(
    hass: HomeAssistant, delay: int, cycle: int, share: str, watts: str
) -> None:
    """By temperature in the share of the cycle, by power in watts."""
    vt_house(hass, infos=central_infos(delay=delay), data={"za": relay(cycle_min=cycle)})
    form = await open_zone(hass, await open_menu(hass), "za")
    notes = form["description_placeholders"]
    assert notes["relay_note"] == selector_text("relay_note", "on_time", n=share)
    assert notes["relay_note_w"] == selector_text("relay_note", "from", n=watts)


async def test_the_line_on_a_relay_names_no_watts_without_a_power(hass: HomeAssistant) -> None:
    vt_house(hass, infos=central_infos(delay=180), data={"za": relay(1, cycle_min=5)})
    form = await open_zone(hass, await open_menu(hass), "za")
    notes = form["description_placeholders"]
    assert notes["relay_note"] == selector_text("relay_note", "on_time", n="60 %")
    assert notes["relay_note_w"] == ""


@pytest.mark.parametrize(
    ("delay", "data"), [(0, relay()), (180, {}), (180, no_percent())], ids=["0", "?", "valve"]
)
async def test_no_line_on_a_relay_without_a_delay_or_a_relay(
    hass: HomeAssistant, delay: int, data: dict[str, Any]
) -> None:
    vt_house(hass, infos=central_infos(delay=delay), data={"za": data})
    form = await open_zone(hass, await open_menu(hass), "za")
    notes = form["description_placeholders"]
    assert (notes["relay_note"], notes["relay_note_w"]) == ("", "")


# --- a zone's own watts ---------------------------------------------------------------------------


async def saved_watts(hass: HomeAssistant, power: object, threshold: str, watts: object) -> Any:
    vt_house(hass, data={"za": relay(power)})
    vt_power(hass, threshold)
    form = await open_zone(hass, await open_menu(hass), "za")
    return await send(manager_of(hass), form, alone_from(watts))


@pytest.mark.parametrize(
    ("power", "threshold", "watts"),
    [
        (1000, "0", 1),  # however small a part of its power
        (1000, "400", 1),
        (2000, "100", 99),
        (1000, "0", 1000),  # the whole power
        (1000, "400", 399),
        (1000, "1500", 1000),  # a threshold the zone never reaches needs nothing to be under
        (1000, "unavailable", 1000),
        (1, "400", 5000),  # without a power nothing is judged
    ],
)
async def test_watts_that_make_sense_are_taken(
    hass: HomeAssistant, power: int, threshold: str, watts: int
) -> None:
    result = await saved_watts(hass, power, threshold, watts)
    assert result["step_id"] == "zones", result.get("errors")
    assert handler_of(hass, result)._options == {"zones": {"za": alone_from(watts)}}


@pytest.mark.parametrize(
    ("power", "threshold", "watts", "code", "named"),
    [
        (1000, "0", 0, "out_of_range", ("low", "1 W")),
        (1000, "400", 0, "out_of_range", ("low", "1 W")),
        (1000, "0", 1001, "own_too_high", ("high", "1000")),
        (1000, "1500", 1200, "own_too_high", ("high", "1000")),
        (1000, "400", 400, "own_needless", ("threshold", "400")),
        (1000, "400", 900, "own_needless", ("threshold", "400")),
        (1000, "1000", 1000, "own_needless", ("threshold", "1000")),
        (2000, "100", 100, "own_needless", ("threshold", "100")),
        (2000, "1", 1, "own_no_room", ("threshold", "1 W")),
        (2000, "1", 99, "own_no_room", ("threshold", "1 W")),
    ],
)
async def test_watts_that_make_no_sense_are_refused_with_the_figure(
    hass: HomeAssistant,
    power: int,
    threshold: str,
    watts: int,
    code: str,
    named: tuple[str, str],
) -> None:
    result = await saved_watts(hass, power, threshold, watts)
    assert result["step_id"] == "zone"
    assert error_codes(result) == {"own_w": code}
    name, figure = named
    assert result["description_placeholders"][name].startswith(figure)
    assert shown_of(result, "start_by") == "alone_from"
    assert handler_of(hass, result)._options == {}


@pytest.mark.parametrize(
    ("power", "watts", "code"),
    [
        (1000, 0, "out_of_range"),
        (1000, -30, "out_of_range"),
        (1000, 2e7, "own_too_high"),
        (1000, math.nan, "out_of_range"),
        (1000, math.inf, "out_of_range"),
        (1, 0, "out_of_range"),
        (1, 100_001, "out_of_range"),
    ],
    ids=repr,
)
async def test_watts_off_the_range_are_refused(
    hass: HomeAssistant, power: int, watts: float, code: str
) -> None:
    result = await saved_watts(hass, power, "0", watts)
    assert result["step_id"] == "zone"
    assert error_codes(result) == {"own_w": code}
    assert handler_of(hass, result)._options == {}


async def test_stored_watts_that_became_odd_do_not_block_another_page(
    hass: HomeAssistant,
) -> None:
    """VT's power and threshold changed after the zone was saved: its watts are left as they are,
    and the home page and another zone are saved all the same."""
    vt_house(hass, data={"za": relay(1000), "zb": relay(1000)})
    vt_power(hass, "0")
    menu = await set_zone(hass, await open_menu(hass), "za", **alone_from(900))
    entry = hass.config_entries.async_get_entry("za")
    assert entry is not None
    hass.config_entries.async_update_entry(entry, data={**entry.data, "device_power": 500})
    vt_power(hass, "400")
    menu = await set_zone(hass, menu, "zb", **TOGETHER)
    menu = await confirm(hass, menu, "home")
    assert menu["menu_options"][-1] == "finish"
    assert handler_of(hass, menu)._options["zones"]["za"] == alone_from(900)


async def test_the_errors_name_their_numbers(hass: HomeAssistant) -> None:
    form = await home_form(hass)
    again = await send(manager_of(hass), form, {"limit_k": 9})
    placeholders = again["description_placeholders"]
    text = error_text(
        "config", "out_of_range", **{key: placeholders[key] for key in ("field", "low", "high")}
    )
    assert "2 °C" in text
    assert "0 °C" in text


@pytest.mark.parametrize("language", ["en", "pl"])
@pytest.mark.parametrize("threshold", ["1500", "500", "0", "unavailable"])
async def test_no_page_shows_a_raw_placeholder(
    hass: HomeAssistant, language: str, threshold: str
) -> None:
    hass.config.language = language
    vt_house(hass, data={"za": relay()})
    vt_power(hass, threshold)
    menu = await open_menu(hass)
    pages = [await pick(manager_of(hass), menu, "home")]
    pages.append(await open_zone(hass, await open_menu(hass), "za"))
    pages.append(await zones_form(hass))
    pages.append(await send(manager_of(hass), pages[-1], {"zone": MANY}))
    assert pages[-1]["step_id"] == "many"
    for page in pages:
        step = translations(language)["config"]["step"][page["step_id"]]
        texts = str(step)
        missing = set(re.findall(r"\{(\w+)\}", texts)) - set(page["description_placeholders"])
        assert missing == set(), page["step_id"]
        for value in page["description_placeholders"].values():
            assert not re.search(r"\{\w+\}", value), value


async def test_a_folder_that_cannot_be_served_does_not_break_the_page(
    hass: HomeAssistant,
) -> None:
    with patch(
        "custom_components.vtherm_zone_boiler_demand.dashboard.async_serve",
        side_effect=RuntimeError("no web server"),
    ):
        form = await home_form(hass)
    assert form["type"] is FlowResultType.FORM
    assert form["step_id"] == "home"


# --- language -------------------------------------------------------------------------------------


async def test_the_generated_lines_follow_the_system_language(hass: HomeAssistant) -> None:
    vt_house(hass)
    hass.config.language = "pl"
    menu = await open_menu(hass)
    lines = (VT_FOUND, BOILER_FOUND, SET_1_0, COUNTED_OF_THREE)
    assert menu["description_placeholders"]["checks"] == check_lines(*lines, language="pl")
    assert main_label("config", "home", "pl") in state_of(menu)
    form = await pick(manager_of(hass), menu, "zones")
    assert labels(form)["za"].endswith(selector_text("zone_line", "no_way", "pl"))


@pytest.mark.parametrize("failure", ["raises", "nothing"])
async def test_without_translations_the_menu_is_still_shown_with_the_codes_as_text(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    mock = AsyncMock(side_effect=RuntimeError("no translations"))
    if failure == "nothing":
        mock = AsyncMock(return_value={})
    monkeypatch.setattr("homeassistant.helpers.translation.async_get_translations", mock)
    if hasattr(config_flow_module, "async_get_translations"):
        monkeypatch.setattr(config_flow_module, "async_get_translations", mock)
    menu = await open_menu(hass)
    assert menu["description_placeholders"]["checks"] == "- vt_missing"
    assert menu["menu_options"] == [*MENU, "incomplete"]
    menu = await confirm(hass, menu, "home")
    result = await finish(hass, menu)
    assert result["type"] is FlowResultType.CREATE_ENTRY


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


# --- the checks of VT in the menu -----------------------------------------------------------------

COUNTED_OF_THREE = ("zones_counted", {"counted": "2", "total": "3"})
VT_FOUND = ("vt_found", {})
BOILER_FOUND = ("boiler_found", {})
SET_1_0 = ("thresholds_set", {"count": "1", "power": "0 W"})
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
        "power-fraction",  # GT: only 0 is off
        {"count": "0", "power": "0.5"},
        [
            VT_FOUND,
            BOILER_FOUND,
            ("thresholds_set", {"count": "0", "power": "0.5 W"}),
            COUNTED_OF_THREE,
        ],
    ),
    (
        "both-fractions",
        {"count": "0.5", "power": "0.9"},
        [
            VT_FOUND,
            BOILER_FOUND,
            ("thresholds_set", {"count": "0.5", "power": "0.9 W"}),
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
            ("thresholds_set", {"count": "0", "power": "1 W"}),
            COUNTED_OF_THREE,
        ],
    ),
    (
        "count-one-power-fraction",
        {"count": "1", "power": "0.5"},
        [
            VT_FOUND,
            BOILER_FOUND,
            ("thresholds_set", {"count": "1", "power": "0.5 W"}),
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
            ("thresholds_set", {"count": "2", "power": "1500 W"}),
            COUNTED_OF_THREE,
        ],
    ),
    (
        "power-in-kilowatts",  # as VT shows it: the user compares it with VT's own number
        {"count": "0", "power": "1.5", "power_unit": "kW"},
        [
            VT_FOUND,
            BOILER_FOUND,
            ("thresholds_set", {"count": "0", "power": "1.5 kW"}),
            COUNTED_OF_THREE,
        ],
    ),
    (
        "power-without-a-unit",
        {"count": "0", "power": "1500", "power_unit": ABSENT},
        [
            VT_FOUND,
            BOILER_FOUND,
            ("thresholds_set", {"count": "0", "power": "1500"}),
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
    assert menu["description_placeholders"]["state"] == selector_text("menu_state", "ready")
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
        "power_threshold_w": 0.0,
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


@pytest.mark.parametrize(
    ("power", "watts", "unit", "shown"),
    [
        (1.5, 1500.0, "kW", "1.5 kW"),
        (1500.0, 1500.0, "W", "1500 W"),
        (10000.0, 10000.0, "W", "10000 W"),
        (0.0, 0.0, "kW", "0 kW"),
        (1500.0, None, None, "1500"),
    ],
)
def test_the_thresholds_line_has_vts_own_unit(
    power: float, watts: float | None, unit: str | None, shown: str
) -> None:
    given = central(power_threshold=power, power_threshold_w=watts, power_threshold_unit=unit)
    assert line(vt_checks(given, ()), 2) == ("thresholds_set", {"count": "1", "power": shown})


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


# --- flatten_answers ------------------------------------------------------------------------------


def test_the_fields_of_each_section_are_brought_beside_the_others() -> None:
    answers = {
        "temperature": {"limit_k": 0.5, "end_k": 0.1},
        "power": {"hysteresis_w": 80},
        "common": {"overrun_min": 20},
        "way": "percent",
    }
    assert flatten_answers(answers) == {
        "limit_k": 0.5,
        "end_k": 0.1,
        "hysteresis_w": 80,
        "overrun_min": 20,
        "way": "percent",
    }
    assert flatten_answers({}) == {}
    assert flatten_answers({"may_call": False}) == {"may_call": False}


@pytest.mark.parametrize("name", ["temperature", "power", "common"])
def test_every_sections_id_is_flattened(name: str) -> None:
    assert flatten_answers({name: {"x": 1}}) == {"x": 1}


@pytest.mark.parametrize("bad", [None, 5, "text", [1, 2], True, math.nan], ids=repr)
def test_a_section_that_is_no_mapping_is_kept_as_it_came(bad: Any) -> None:
    """Negative: a section answered with something else is no answer for its fields; it stays under
    its own key, and the checks then find no value for them."""
    flat = flatten_answers({"common": bad, "limit_k": 0.5})
    assert "lasts_min" not in flat
    assert flat["limit_k"] == 0.5
    assert "common" in flat


def test_an_entry_of_a_section_that_is_not_a_name_is_left_out() -> None:
    assert flatten_answers({"common": {5: 1, "lasts_min": 10, None: 2}}) == {"lasts_min": 10}


def test_a_key_that_is_no_section_with_a_mapping_stays_as_it_came() -> None:
    assert flatten_answers({"nope": {"a": 1}}) == {"nope": {"a": 1}}


def test_flatten_does_not_change_its_input() -> None:
    answers = {"common": {"lasts_min": 10}}
    flatten_answers(answers)
    assert answers == {"common": {"lasts_min": 10}}


# --- paths no walk through the forms reaches ----------------------------------------------------

OUT_OF_RANGE = {"house": {"limit_k": 9.0}}


def test_a_number_without_a_unit_has_none_in_its_selector() -> None:
    item = OptionField("some_count", Group.HOUSE, "some", Step.HOME, Unit.COUNT, 1)
    _marker, selector = field_entry(item, 2, CELSIUS)
    assert "unit_of_measurement" not in selector.config


@pytest.mark.parametrize("value", [None, "text"])
def test_an_error_names_what_is_no_number_as_it_is(value: object) -> None:
    assert error_number(value, "°C", "en") == str(value)


async def test_an_answer_refused_after_the_unit_changed_is_shown_in_the_new_unit(
    hass: HomeAssistant,
) -> None:
    form = await home_form(hass)
    hass.config.units = US_CUSTOMARY_SYSTEM
    again = await send(manager_of(hass), form, {"limit_k": 9})
    assert again["errors"]
    assert default_of(again, "limit_k") == pytest.approx(16.2)


async def test_an_own_limit_under_the_least_that_counts_says_what_is_in_force(
    hass: HomeAssistant,
) -> None:
    vt_house(hass)
    menu = await set_zone(
        hass, await open_menu(hass), "za", way="temperature", limit_by="value", own_k=0.02
    )
    form = await open_zone(hass, menu, "za")
    auto = form["description_placeholders"]["auto"]
    assert selector_text("auto_note", "in_force", own="0.05 °C") in auto


async def test_the_line_on_vts_threshold_is_the_same_whatever_the_zone_chose(
    hass: HomeAssistant,
) -> None:
    vt_house(hass, data={"za": relay(1000)})
    vt_power(hass, "500")
    line = selector_text("alone", "reaches", power="1000 W", threshold="500 W")
    menu = await open_menu(hass)
    for answers in (
        {"way": "temperature", "limit_by": "value", "own_k": 0.02},
        HELPS,
        alone_from(200),
        TOGETHER,
    ):
        menu = await set_zone(hass, menu, "za", **answers)
        form = await open_zone(hass, menu, "za")
        assert form["description_placeholders"]["alone"] == line, answers
        menu = await back_to_menu(hass, await send(manager_of(hass), form, answers))


async def test_pictures_that_cannot_be_served_leave_the_page_without_them(
    hass: HomeAssistant,
) -> None:
    package = "custom_components.vtherm_zone_boiler_demand.dashboard"
    with (
        patch(f"{package}.frontend_running", return_value=True),
        patch(f"{package}.async_serve", side_effect=RuntimeError("no web server")),
    ):
        form = await home_form(hass)
    assert form["type"] is FlowResultType.FORM
    assert form["description_placeholders"]["pictures"] == ""


async def test_the_parts_have_no_main_menu_of_their_own(hass: HomeAssistant) -> None:
    vt_house(hass)
    flow = handler_of(hass, await open_menu(hass))
    with pytest.raises(NotImplementedError):
        await _Parts._async_main_menu(flow)


async def test_a_pick_that_is_no_zone_shows_the_list_again(hass: HomeAssistant) -> None:
    vt_house(hass)
    form = await zones_form(hass)
    again = await handler_of(hass, form).async_step_zones({"zone": "nowhere"})
    assert again["step_id"] == "zones"


async def test_the_setup_leads_to_what_is_still_missing(hass: HomeAssistant) -> None:
    vt_house(hass)
    menu = await confirm(hass, await open_menu(hass), "home")
    flow = handler_of(hass, menu)
    for step in (flow.async_step_incomplete, flow.async_step_finish):
        result = await step()
        assert result["step_id"] == "zones"
    assert entries(hass) == []


async def test_create_with_settings_that_cannot_be_used_opens_the_home_page(
    hass: HomeAssistant,
) -> None:
    vt_house(hass)
    flow = handler_of(hass, await open_menu(hass))
    flow._options = dict(OUT_OF_RANGE)
    result = await flow.async_step_finish()
    assert result["step_id"] == "home"
    assert error_codes(result) == {"temperature": "out_of_range"}
    assert entries(hass) == []


async def test_save_with_settings_that_cannot_be_used_opens_the_home_page(
    hass: HomeAssistant,
) -> None:
    vt_house(hass)
    entry = MockConfigEntry(domain=DOMAIN, data={}, options={})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    manager = hass.config_entries.options
    menu = await manager.async_init(entry.entry_id)
    flow = manager._progress[menu["flow_id"]]
    flow._options = dict(OUT_OF_RANGE)
    result = await manager.async_configure(menu["flow_id"], {"next_step_id": "save"})
    assert result["step_id"] == "home"
    assert error_codes(result) == {"temperature": "out_of_range"}
    assert dict(entry.options) == {}


# --- many zones at once ---------------------------------------------------------------------------

KINDS = ["config", "options"]
NINE = tuple((f"z{n}", f"Zone {name}", True) for n, name in enumerate("ABCDEFGHI", 1))
TEMPERATURE = {"way": "temperature"}


async def opened(hass: HomeAssistant, kind: str, options: Any = None) -> tuple[Any, Any]:
    """Either flow at its menu: its manager and the menu. ``options``: what is stored already
    (the setup has none: it is put into the flow)."""
    if kind == "config":
        menu = await open_menu(hass)
        handler_of(hass, menu)._options = dict(options or {})
        return manager_of(hass), menu
    entry = MockConfigEntry(domain=DOMAIN, data={}, options=options or {})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    manager = hass.config_entries.options
    return manager, await manager.async_init(entry.entry_id)


def flow_of(manager: Any, result: Any) -> Any:
    return manager._progress[result["flow_id"]]


async def open_many(manager: Any, menu: Any) -> Any:
    zones = await pick(manager, menu, "zones")
    page = await send(manager, zones, {"zone": MANY})
    assert page["step_id"] == "many", page
    return page


async def apply(manager: Any, page: Any, ticked: list[str], **answers: Any) -> Any:
    """ "Apply" on the page of many with these zones ticked."""
    return await send(manager, page, {"zones": ticked, **answers})


def ticked_of(page: Any) -> Any:
    """The zones the page shows ticked."""
    return suggested_of(page, "zones")


def zone_labels(page: Any) -> dict[str, str]:
    return dict(select_options(page, "zones"))


def many_label(title: str, power: str | None, *said: str, language: str = "en") -> str:
    """A zone's label on the page of many: ``said`` are codes of ``selector.zone_line``."""
    shown = power or selector_text("zone_line", "power_missing", language)
    lines = [selector_text("zone_line", code, language) for code in said or ("not_set",)]
    return " · ".join([f"{title} ({shown})", *lines])


def assert_clean(page: Any, done: int, total: int) -> None:
    """The page with nothing ticked, nothing chosen, no number suggested and no error."""
    assert page["step_id"] == "many", page
    assert error_codes(page) == {}
    assert ticked_of(page) == default_of(page, "zones") == []
    for key in ("set_to", "own_w"):
        assert shown_of(page, key) is MISSING, key
    notes = page["description_placeholders"]
    assert (notes["done"], notes["all"]) == (str(done), str(total))


@pytest.mark.parametrize(
    ("zones", "offered"),
    [
        ((), False),
        ((("za", "Zone A", True),), False),
        ((("za", "Zone A", True), ("zc", "Zone C", False)), False),
        ((("za", "Zone A", True), ("zb", "Zone B", True)), True),
        (NINE, True),
    ],
    ids=["none", "one", "one-counted", "two", "nine"],
)
@pytest.mark.parametrize("kind", KINDS)
async def test_the_list_starts_with_many_zones_only_where_two_are_counted(
    hass: HomeAssistant, kind: str, zones: Any, offered: bool
) -> None:
    vt_house(hass, zones=zones)
    manager, menu = await opened(hass, kind)
    form = await pick(manager, menu, "zones")
    values = [value for value, _ in select_options(form, "zone")] if zones else []
    assert (MANY in values) is offered
    if offered:
        assert values[0] == MANY


@pytest.mark.parametrize("kind", KINDS)
async def test_the_page_of_many_opens_with_nothing_ticked_chosen_or_suggested(
    hass: HomeAssistant, kind: str
) -> None:
    vt_house(hass, zones=THREE, data=POWERS)
    vt_power(hass, "1500")
    manager, menu = await opened(hass, kind)
    page = await open_many(manager, menu)
    assert_clean(page, 0, 3)
    assert set(fields(page)) == {"zones", "set_to", "own_w"}
    assert [value for value, _ in select_options(page, "zones")] == ["za", "zb", "zc"]
    assert selector_config(page, "zones")["multiple"] is True
    assert selector_config(page, "zones")["mode"] == "list"
    assert [value for value, _ in select_options(page, "set_to")] == [
        "together",
        "alone_from",
        "temperature",
    ]
    assert conditions(page, "own_w") == {("set_to", "alone_from")}
    assert conditions(page, "set_to") == conditions(page, "zones") == set()
    assert selector_config(page, "own_w")["unit_of_measurement"] == "W"
    # sent as shown, the page is left: no field is required
    menu = await send(manager, page, {})
    assert menu["type"] is FlowResultType.MENU
    assert flow_of(manager, menu)._options == {}


@pytest.mark.parametrize("language", ["en", "pl"])
async def test_a_zones_label_has_its_power_and_what_is_set_for_it(
    hass: HomeAssistant, language: str
) -> None:
    hass.config.language = language
    data = {"za": relay(2000), "zb": relay(1.5, unit="kW"), "zc": relay(1)}
    vt_house(hass, zones=THREE, data=data)
    vt_power(hass, "2000")
    manager, menu = await opened(hass, "config", {"zones": {"zb": HELPS, "zc": TEMPERATURE}})
    found = zone_labels(await open_many(manager, menu))
    assert found["za"] == many_label("Zone A", "2000 W", language=language)
    assert found["zb"] == many_label("Zone B", "1500 W", "percent", "helps", language=language)
    start = many_label("Zone C", None, "temperature", language=language)
    assert found["zc"].startswith(f"{start} · ")


@pytest.mark.parametrize("kind", KINDS)
async def test_nine_zones_are_set_in_three_groups(hass: HomeAssistant, kind: str) -> None:
    """Five by power together, then two by temperature, then two by power also alone from X W."""
    ids = [uid for uid, _, _ in NINE]
    titles = {uid: title for uid, title, _ in NINE}
    vt_house(hass, zones=NINE, data={uid: relay(1000) for uid in ids})
    vt_power(hass, "1500")
    manager, menu = await opened(hass, kind)
    if kind == "config":
        menu = await send(manager, await pick(manager, menu, "home"), {})
    page = await open_many(manager, menu)
    expected = {uid: many_label(titles[uid], "1000 W") for uid in ids}
    assert_clean(page, 0, 9)
    assert zone_labels(page) == expected

    page = await apply(manager, page, ids[:5], set_to="together")
    expected |= {uid: many_label(titles[uid], "1000 W", "percent", "together") for uid in ids[:5]}
    assert_clean(page, 5, 9)
    assert zone_labels(page) == expected

    page = await apply(manager, page, ids[5:7], set_to="temperature")
    assert_clean(page, 7, 9)
    for uid in ids[5:7]:
        start = many_label(titles[uid], "1000 W", "temperature")
        assert zone_labels(page)[uid].startswith(f"{start} · "), uid
        expected[uid] = zone_labels(page)[uid]
    assert zone_labels(page) | expected == zone_labels(page)

    page = await apply(manager, page, ids[7:], set_to="alone_from", own_w=400)
    assert_clean(page, 9, 9)
    last = selector_text("zone_line", "alone_from", limit="400 W")
    for uid in ids[7:]:
        start = many_label(titles[uid], "1000 W", "percent")
        assert zone_labels(page)[uid] == f"{start} · {last}"

    menu = await apply(manager, page, [])
    assert menu["type"] is FlowResultType.MENU, menu
    stored = {
        **dict.fromkeys(ids[:5], TOGETHER),
        **dict.fromkeys(ids[5:7], TEMPERATURE),
        **dict.fromkeys(ids[7:], alone_from(400)),
    }
    assert flow_of(manager, menu)._options["zones"] == stored
    result = await pick(manager, menu, "finish" if kind == "config" else "save")
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    [entry] = entries(hass)
    assert entry.options == {"zones": stored}


Refusal = tuple[list[str], dict[str, Any], str, str]
"""The zones ticked, the answers, the field the error stands on, its code."""
EVERY = ["za", "zb", "zc"]


def misfit(code: str, zone: str, **limits: str) -> str:
    return selector_text("misfit", code, zone=zone, **limits)


@pytest.mark.parametrize(
    ("threshold", "ticked", "answers", "key", "code", "named", "figures"),
    [
        ("0", EVERY, {}, "set_to", "not_chosen", [], {}),
        ("0", EVERY, {"set_to": "alone_from"}, "own_w", "not_given", [], {}),
        (
            "0",
            EVERY,
            {"set_to": "alone_from", "own_w": math.nan},
            "own_w",
            "out_of_range",
            [],
            {"low": "1", "high": "100"},
        ),
        (
            "0",
            EVERY,
            {"set_to": "alone_from", "own_w": 0},
            "own_w",
            "out_of_range",
            [],
            {"low": "1", "high": "100"},
        ),
        (
            "0",
            EVERY,
            {"set_to": "alone_from", "own_w": 100_001},
            "own_w",
            "out_of_range",
            [],
            {"low": "1", "high": "100"},
        ),
        (
            "400",
            EVERY,
            {"set_to": "alone_from", "own_w": 400},
            "own_w",
            "own_needless",
            [],
            {"threshold": "400"},
        ),
        (
            "400",
            EVERY,
            {"set_to": "alone_from", "own_w": 900},
            "own_w",
            "own_needless",
            [],
            {"threshold": "400"},
        ),
        (
            "0",
            EVERY,
            {"set_to": "alone_from", "own_w": 600},
            "own_w",
            "own_not_all",
            [("own_too_high", "Zone B", {"high": "500 W"})],
            {},
        ),
        (
            "0",
            ["zc", "za", "zb"],  # named in the list's order, whatever was ticked first
            {"set_to": "alone_from", "own_w": 1500},
            "own_w",
            "own_not_all",
            [
                ("own_too_high", "Zone B", {"high": "500 W"}),
                ("own_too_high", "Zone C", {"high": "1000 W"}),
            ],
            {},
        ),
        (
            "1",  # no watts are under it
            EVERY,
            {"set_to": "alone_from", "own_w": 1},
            "own_w",
            "own_needless",
            [],
            {"threshold": "1"},
        ),
    ],
    ids=[
        "nothing-chosen",
        "no-watts",
        "nan",
        "zero",
        "over-the-range",
        "at-the-threshold",
        "over-the-threshold",
        "over-one-zones-power",
        "two-zones",
        "no-room",
    ],
)
@pytest.mark.parametrize("kind", KINDS)
async def test_a_refusal_sets_no_zone_and_keeps_what_was_answered(
    hass: HomeAssistant,
    kind: str,
    threshold: str,
    ticked: list[str],
    answers: dict[str, Any],
    key: str,
    code: str,
    named: list[tuple[str, str, dict[str, str]]],
    figures: dict[str, str],
) -> None:
    vt_house(hass, zones=THREE, data=POWERS)  # 2000 W, 500 W, 1000 W
    vt_power(hass, threshold)
    before = {"zones": {"zb": TEMPERATURE}}
    manager, menu = await opened(hass, kind, before)
    page = await apply(manager, await open_many(manager, menu), ticked, **answers)

    assert page["step_id"] == "many"
    assert error_codes(page) == {key: code}
    assert flow_of(manager, page)._options == before  # not even the zones that fit
    assert sorted(ticked_of(page)) == sorted(ticked)
    assert shown_of(page, "set_to") == answers.get("set_to", MISSING)
    own = answers.get("own_w", MISSING)
    if isinstance(own, float) and math.isnan(own):
        assert math.isnan(shown_of(page, "own_w"))
    else:
        assert shown_of(page, "own_w") == own

    notes = page["description_placeholders"]
    assert notes["field"] == field_label(kind, "many", key)
    assert notes["zones"] == ", ".join(misfit(c, zone, **limits) for c, zone, limits in named)
    for name, figure in figures.items():
        assert notes[name].startswith(figure), name
    assert not re.search(r"\{\w+\}", error_text(kind, code, **notes))
    assert (notes["done"], notes["all"]) == ("1", "3")

    menu = await apply(manager, page, [])  # ... and the page can still be left
    assert menu["type"] is FlowResultType.MENU
    assert flow_of(manager, menu)._options == before


@pytest.mark.parametrize(
    "answers",
    [
        {"set_to": "together"},
        {"set_to": "alone_from", "own_w": 300},
        {"set_to": "alone_from"},  # the way is named before the watts
    ],
    ids=["together", "alone-from", "alone-from-no-watts"],
)
@pytest.mark.parametrize("kind", KINDS)
async def test_by_power_a_zone_without_a_request_refuses_them_all(
    hass: HomeAssistant, kind: str, answers: dict[str, Any]
) -> None:
    vt_house(hass, zones=THREE, data={"za": no_percent(), "zb": relay(), "zc": no_percent()})
    vt_power(hass, "0")
    manager, menu = await opened(hass, kind)
    page = await apply(manager, await open_many(manager, menu), EVERY, **answers)
    assert error_codes(page) == {"set_to": "no_percent"}
    named = [misfit("no_percent", title) for title in ("Zone A", "Zone C")]
    assert page["description_placeholders"]["zones"] == ", ".join(named)
    assert flow_of(manager, page)._options == {}
    # unticked as the error says, the rest is set
    page = await apply(manager, page, ["zb"], **answers | {"own_w": 300})
    assert_clean(page, 1, 3)
    assert set(flow_of(manager, page)._options["zones"]) == {"zb"}


async def test_by_temperature_a_zone_without_a_request_or_a_power_is_set_too(
    hass: HomeAssistant,
) -> None:
    vt_house(hass, zones=THREE, data={"za": no_percent(), "zb": relay(1), "zc": relay()})
    manager, menu = await opened(hass, "config")
    page = await apply(manager, await open_many(manager, menu), EVERY, set_to="temperature")
    assert_clean(page, 3, 3)
    assert flow_of(manager, page)._options == {"zones": dict.fromkeys(EVERY, TEMPERATURE)}


async def test_a_zone_without_a_power_is_not_refused_own_watts(hass: HomeAssistant) -> None:
    """As on its own page: there is nothing to judge the watts by."""
    vt_house(hass, zones=THREE, data={"za": relay(1), "zb": relay(1000), "zc": relay()})
    vt_power(hass, "0")
    manager, menu = await opened(hass, "config")
    page = await open_many(manager, menu)
    page = await apply(manager, page, ["za", "zb"], set_to="alone_from", own_w=900)
    assert_clean(page, 2, 3)
    stored = dict.fromkeys(("za", "zb"), alone_from(900))
    assert flow_of(manager, page)._options == {"zones": stored}


@pytest.mark.parametrize("bad", ["300", True, [300]], ids=repr)
async def test_watts_that_are_no_number_are_refused_by_the_page_itself(
    hass: HomeAssistant, bad: Any
) -> None:
    """The step is given the answer itself: Home Assistant's own check of the form stands before
    it."""
    vt_house(hass, zones=THREE, data=POWERS)
    manager, menu = await opened(hass, "config")
    flow = flow_of(manager, await open_many(manager, menu))
    page = await flow.async_step_many({"zones": EVERY, "set_to": "alone_from", "own_w": bad})
    assert error_codes(page) == {"own_w": "out_of_range"}
    assert flow._options == {}


async def test_an_answer_without_the_ticks_after_a_refusal_ticks_none(
    hass: HomeAssistant,
) -> None:
    """The ticks shown again are no answer: left out of the next one, they set nothing."""
    vt_house(hass, zones=THREE, data=POWERS)
    manager, menu = await opened(hass, "options")
    page = await apply(manager, await open_many(manager, menu), EVERY, set_to="alone_from")
    assert error_codes(page) == {"own_w": "not_given"}
    menu = await send(manager, page, {"set_to": "temperature"})
    assert menu["type"] is FlowResultType.MENU
    assert flow_of(manager, menu)._options == {}


@pytest.mark.parametrize(
    ("threshold", "code", "names", "weak"),
    [
        ("1500", "set", {"power": "1500 W"}, "Zone B, Zone C"),
        ("1000", "set", {"power": "1000 W"}, "Zone B"),
        ("500", "set", {"power": "500 W"}, None),
        ("0", "off", {}, None),
        ("unavailable", "unknown", {}, None),
    ],
    ids=["two-too-small", "one-at-the-threshold", "none-too-small", "off", "not-readable"],
)
@pytest.mark.parametrize("language", ["en", "pl"])
async def test_the_page_of_many_says_the_threshold_and_who_cannot_reach_it_alone(
    hass: HomeAssistant,
    language: str,
    threshold: str,
    code: str,
    names: dict[str, str],
    weak: str | None,
) -> None:
    """The risk of "together", told before anything is chosen."""
    hass.config.language = language
    vt_house(hass, zones=THREE, data=POWERS)  # 2000 W, 500 W, 1000 W
    vt_power(hass, threshold)
    manager, menu = await opened(hass, "config")
    notes = (await open_many(manager, menu))["description_placeholders"]
    assert notes["threshold_note"] == selector_text("threshold_note", code, language, **names)
    said = "" if weak is None else selector_text("alone", "never_many", language, zones=weak)
    assert notes["weak_note"] == said
    assert notes["power_note"] == ""


async def test_the_page_of_many_names_the_zones_without_a_power(hass: HomeAssistant) -> None:
    """They are not among those too small, nor is a zone that cannot call by power at all."""
    data = {"za": relay(1), "zb": no_percent(500), "zc": relay(1000)}
    vt_house(hass, zones=THREE, data=data)
    vt_power(hass, "1500")
    manager, menu = await opened(hass, "config")
    notes = (await open_many(manager, menu))["description_placeholders"]
    assert notes["power_note"] == selector_text("power_note", "no_power", zones="Zone A")
    assert notes["weak_note"] == selector_text("alone", "never_many", zones="Zone C")


async def test_the_page_of_many_shows_limits_in_home_assistants_unit(hass: HomeAssistant) -> None:
    hass.config.units = US_CUSTOMARY_SYSTEM
    vt_house(hass, zones=THREE, data=dict.fromkeys(EVERY, relay()))
    manager, menu = await opened(hass, "config")
    page = await apply(manager, await open_many(manager, menu), EVERY, set_to="temperature")
    for label in zone_labels(page).values():
        assert "°F" in label
        assert "°C" not in label


async def test_a_title_with_braces_is_named_as_it_stands(hass: HomeAssistant) -> None:
    zones = (("za", "Zone {low}", True), ("zb", "Zone {zone}", True))
    vt_house(hass, zones=zones, data={"za": relay(600), "zb": relay(500)})
    manager, menu = await opened(hass, "config")
    page = await open_many(manager, menu)
    page = await apply(manager, page, ["za", "zb"], set_to="alone_from", own_w=700)
    named = [selector_text("misfit", "own_too_high", high=high) for high in ("600 W", "500 W")]
    titles = ("Zone {low}", "Zone {zone}")
    expected = [text.replace("{zone}", title) for text, title in zip(named, titles, strict=True)]
    assert page["description_placeholders"]["zones"] == ", ".join(expected)


@pytest.mark.parametrize(
    "answers",
    [
        {},
        {"set_to": "temperature"},
        {"set_to": "together"},
        {"set_to": "alone_from"},
        {"set_to": "alone_from", "own_w": 0},
        {"set_to": "alone_from", "own_w": 300},
    ],
    ids=repr,
)
@pytest.mark.parametrize("kind", KINDS)
async def test_apply_with_nothing_ticked_leads_to_the_menu_and_changes_nothing(
    hass: HomeAssistant, kind: str, answers: dict[str, Any]
) -> None:
    vt_house(hass, zones=THREE, data={"za": no_percent(), "zb": relay()})
    manager, menu = await opened(hass, kind, {"zones": {"za": TEMPERATURE}})
    # the menu as drawn with what is stored
    menu = await send(manager, await pick(manager, menu, "zones"), {})
    state = state_of(menu)
    menu = await apply(manager, await open_many(manager, menu), [], **answers)
    assert menu["type"] is FlowResultType.MENU, menu
    assert menu["step_id"] == ("menu" if kind == "config" else "init")
    assert flow_of(manager, menu)._options == {"zones": {"za": TEMPERATURE}}
    assert state_of(menu) == state


@pytest.mark.parametrize(
    ("record", "answers", "stored", "changed"),
    [
        (
            {"way": "temperature", "own_k": 0.5, "may_call": False, "keep": "never"},
            {"set_to": "temperature"},
            {"way": "temperature", "own_k": 0.5, "may_call": False, "keep": "never"},
            False,
        ),
        (HELPS | {"keep": "never"}, {"set_to": "together"}, TOGETHER, True),
        (alone_from(300), {"set_to": "together"}, TOGETHER, True),
        (TOGETHER, {"set_to": "together"}, TOGETHER, False),
    ],
    ids=["never-alone-and-limit-stay", "never-alone-replaced", "watts-dropped", "the-same-again"],
)
async def test_what_the_page_does_not_show_stays_and_only_a_change_is_told(
    hass: HomeAssistant,
    record: dict[str, Any],
    answers: dict[str, Any],
    stored: dict[str, Any],
    changed: bool,
) -> None:
    vt_house(hass, zones=THREE, data=POWERS)
    other = {"way": "temperature", "may_call": False, "keep": "never"}
    manager, menu = await opened(hass, "options", {"zones": {"za": record, "zc": other}})
    page = await apply(manager, await open_many(manager, menu), ["za"], **answers)
    assert flow_of(manager, page)._options == {"zones": {"za": stored, "zc": other}}
    menu = await apply(manager, page, [])
    assert (main_label("options", "zones") in state_of(menu)) is changed


@pytest.mark.parametrize("kind", KINDS)
async def test_a_group_applied_is_not_stored_when_the_flow_is_closed(
    hass: HomeAssistant, kind: str
) -> None:
    vt_house(hass, zones=THREE, data=POWERS)
    manager, menu = await opened(hass, kind)
    page = await apply(manager, await open_many(manager, menu), EVERY, set_to="temperature")
    assert_clean(page, 3, 3)
    manager.async_abort(page["flow_id"])
    await hass.async_block_till_done()
    assert [dict(entry.options) for entry in entries(hass)] == ([] if kind == "config" else [{}])


def uncount(hass: HomeAssistant, *uids: str) -> None:
    """VT no longer counts these zones."""
    for uid in uids:
        entry = hass.config_entries.async_get_entry(uid)
        assert entry is not None
        data = {**entry.data, "used_by_controls_central_boiler": False}
        hass.config_entries.async_update_entry(entry, data=data)


@pytest.mark.parametrize("kind", KINDS)
async def test_a_zone_vt_no_longer_counts_is_left_out(hass: HomeAssistant, kind: str) -> None:
    vt_house(hass, zones=THREE, data=POWERS)
    manager, menu = await opened(hass, kind)
    page = await open_many(manager, menu)
    uncount(hass, "za")
    # its own limit would refuse these watts: it is gone, so it does not
    page = await apply(manager, page, EVERY, set_to="alone_from", own_w=100)
    assert_clean(page, 2, 2)
    assert set(zone_labels(page)) == {"zb", "zc"}
    assert flow_of(manager, page)._options == {
        "zones": dict.fromkeys(("zb", "zc"), alone_from(100))
    }


async def test_when_every_ticked_zone_is_gone_nothing_is_written(hass: HomeAssistant) -> None:
    vt_house(hass, zones=THREE, data=POWERS)
    manager, menu = await opened(hass, "options")
    page = await open_many(manager, menu)
    uncount(hass, "za")
    page = await apply(manager, page, ["za"], set_to="temperature")
    assert page["step_id"] == "many"
    assert error_codes(page) == {}
    assert ticked_of(page) == []
    assert flow_of(manager, page)._options == {}
    menu = await apply(manager, page, [])
    assert state_of(menu) == selector_text("menu_state", "unchanged")


@pytest.mark.parametrize("ticked", [EVERY, []], ids=["ticked", "none-ticked"])
@pytest.mark.parametrize("kind", KINDS)
async def test_with_fewer_than_two_zones_left_there_is_only_the_list(
    hass: HomeAssistant, kind: str, ticked: list[str]
) -> None:
    vt_house(hass, zones=THREE, data=POWERS)
    manager, menu = await opened(hass, kind)
    page = await open_many(manager, menu)
    uncount(hass, "za", "zb")
    form = await apply(manager, page, ticked, set_to="temperature")
    assert form["step_id"] == "zones"
    assert MANY not in [value for value, _ in select_options(form, "zone")]
    assert flow_of(manager, form)._options == {}
