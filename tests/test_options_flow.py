"""The options flow: the same parts as the setup in a menu of their own, "Save and finish" saving
once, the running plugin applying the new settings at once.

Written from plan-0.1 item E2 (§5, §6.3, §8.4) and the control plan (item G, §7.6), not from the
code. The entry is set up through Home Assistant (real setup); the flow is walked as the frontend
would walk it. What is checked is what the user is told (the step, the error key on the field, the
menu's description), what the entry stores, that nothing restarts or reloads (the runtime object is
the same, VT's registration and the boiler's run go on) and what the runtime then judges with;
texts are read from the translations file, never copied. Every default is read from the core's
dataclasses at run time (D7 changes them in ``core/params.py`` only).
"""

from __future__ import annotations

import logging
import math
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from typing import Any
from unittest.mock import PropertyMock, patch

import pytest
from homeassistant.config_entries import (
    ConfigEntries,
    ConfigEntryState,
    OptionsFlow,
    OptionsFlowWithReload,
)
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType, InvalidData
from homeassistant.helpers import entity_registry as er
from homeassistant.util.unit_system import US_CUSTOMARY_SYSTEM
from pytest_homeassistant.common import MockConfigEntry

from custom_components.vtherm_fine_grained_demand import options as options_module
from custom_components.vtherm_fine_grained_demand.config_flow import (
    FineGrainedDemandConfigFlow,
    FineGrainedDemandOptionsFlow,
    MenuState,
    ZonesNote,
)
from custom_components.vtherm_fine_grained_demand.const import DOMAIN
from custom_components.vtherm_fine_grained_demand.core.heat import Pump
from custom_components.vtherm_fine_grained_demand.core.params import (
    PUMP_DOMAINS,
    HeatParams,
    HouseParams,
    ZoneParams,
)
from custom_components.vtherm_fine_grained_demand.heat import HEAT_KEY
from custom_components.vtherm_fine_grained_demand.options import (
    ALONE,
    LEVEL,
    RESTORE,
    Group,
    OptionError,
    Settings,
)
from custom_components.vtherm_fine_grained_demand.runtime import (
    STORE_KEY,
    STORE_VERSION,
    ControlState,
    ControlView,
    FgdRuntime,
)
from custom_components.vtherm_fine_grained_demand.vt_boundary import DeciderStatus, VtAsk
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
    sections_of,
    select_options,
    selector_config,
    selector_text,
    send,
    shown_of,
    suggested_of,
    vt_entries_unreadable,
    vt_house,
)
from tests.vt_fakes import (
    ABSENT,
    VT_DOMAIN,
    FakeApi,
    OtherDecider,
    RecordingApi,
    add_vt_entry,
    central_infos,
    decider_api,
    reset_vtherm_api_class,
    store_api,
)

LOGGER = "custom_components.vtherm_fine_grained_demand"
SETTINGS_WARNING = "Some settings could not be used and are back at their defaults"
NOT_BELOW = OptionError.NOT_BELOW_ON.value
NOT_ABOVE = OptionError.NOT_ABOVE_REACHED.value
SIMPLE_MENU = ["general", "when"]
ADVANCED_PARTS = ["advanced_requests", "advanced_call", "zones", "advanced_heat"]
SUB_MENU = [*ADVANCED_PARTS, "back"]
PUMP = "switch.pump"
"""A pump's entity as the owner would choose it (a generic id: the form never checks that it
exists)."""
CANON: dict[str, Any] = {"level": "simple", "alone": []}
CANON_ADVANCED: dict[str, Any] = {"level": "advanced", "alone": []}
TOTALS = {"run_s": 100.0, "asked_s": 50.0, "no_rule_s": 7.0, "unopened_s": 3.0}


@pytest.fixture(autouse=True)
def _fresh_vt_api_class() -> Any:
    reset_vtherm_api_class()
    yield
    reset_vtherm_api_class()


# --- walking the options --------------------------------------------------------------------------


def manager_of(hass: HomeAssistant) -> Any:
    return hass.config_entries.options


async def set_up(hass: HomeAssistant, options: Any) -> MockConfigEntry:
    """The plugin's entry, with the given stored options, set up through Home Assistant."""
    entry = MockConfigEntry(domain=DOMAIN, data={}, options=options)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    return entry


def runtime_of(entry: MockConfigEntry) -> FgdRuntime:
    runtime = entry.runtime_data
    assert isinstance(runtime, FgdRuntime)
    return runtime


async def open_init(hass: HomeAssistant, entry: MockConfigEntry) -> Any:
    """The options flow's menu."""
    menu = await manager_of(hass).async_init(entry.entry_id)
    assert menu["type"] is FlowResultType.MENU
    assert menu["step_id"] == "init"
    return menu


async def confirm(hass: HomeAssistant, menu: Any, option: str, answers: Any = None) -> Any:
    """Open one part from a menu and submit it; return what comes next (the menu it came from)."""
    form = await pick(manager_of(hass), menu, option)
    assert form["type"] is FlowResultType.FORM, (option, form)
    return await send(manager_of(hass), form, answers or {})


async def confirm_advanced_part(
    hass: HomeAssistant, menu: Any, part: str, answers: Any = None
) -> Any:
    """One Advanced part through the sub-menu; the sub-menu it returns to."""
    sub = await pick(manager_of(hass), menu, "advanced")
    assert sub["type"] is FlowResultType.MENU
    assert sub["step_id"] == "advanced"
    return await confirm(hass, sub, part, answers)


async def save(hass: HomeAssistant, menu: Any) -> Any:
    return await pick(manager_of(hass), menu, "save")


def wait_shown_plus_one() -> float:
    """The cold zone's wait as the form shows it (minutes), one minute longer than the default."""
    return round(ZoneParams().wait_s / 60 + 1, 6)


def wait_stored_plus_one() -> float:
    return ZoneParams().wait_s + 60.0


def item(menu: Any, option: str) -> str:
    """The menu's item for a part: at the simple level with advanced values stored, General reads
    ``general_hidden`` (plan §6.3); every other part is as it is."""
    options = menu["menu_options"]
    if option == "general" and "general" not in options:
        assert "general_hidden" in options, options
        return "general_hidden"
    assert option in options, options
    return option


def state_of(menu: Any) -> str:
    state: str = menu["description_placeholders"]["state"]
    return state


def unchanged_text() -> str:
    return selector_text("menu_state", MenuState.UNCHANGED.value)


def after(state: str, prefix: str) -> str:
    """What the menu's state says after the sentence ``prefix`` (which it must start with)."""
    assert state.startswith(prefix), (state, prefix)
    return state[len(prefix) :]


def vt_entries_data(hass: HomeAssistant) -> dict[str, tuple[dict[str, Any], dict[str, Any]]]:
    return {
        e.entry_id: (dict(e.data), dict(e.options))
        for e in hass.config_entries.async_entries(VT_DOMAIN)
    }


@contextmanager
def count_starts() -> Iterator[list[FgdRuntime]]:
    """The runtimes started while it is open (a reload starts one)."""
    started: list[FgdRuntime] = []
    original = FgdRuntime.async_start

    async def counting(self: FgdRuntime) -> None:
        started.append(self)
        await original(self)

    with patch.object(FgdRuntime, "async_start", counting):
        yield started


def add_counted_zone(hass: HomeAssistant, uid: str) -> None:
    """A VT thermostat the central boiler counts (VT's side of the house is a fake API)."""
    store_api(hass, FakeApi())
    add_vt_entry(hass, uid, counted=True, title=f"Zone {uid}")


def stored_totals(hass_storage: dict[str, Any], zones: dict[str, Any]) -> None:
    hass_storage[STORE_KEY] = {
        "version": STORE_VERSION,
        "minor_version": 1,
        "key": STORE_KEY,
        "data": {"zones": zones},
    }


def settings_warnings(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [
        r.getMessage()
        for r in caplog.records
        if r.name.startswith(LOGGER) and r.levelno == logging.WARNING
        if SETTINGS_WARNING in r.getMessage()
    ]


# --- the menu -------------------------------------------------------------------------------------


async def test_the_menu_at_the_simple_level_has_the_main_parts_and_save(
    hass: HomeAssistant,
) -> None:
    entry = await set_up(hass, CANON)
    menu = await open_init(hass, entry)
    assert menu["menu_options"] == [*SIMPLE_MENU, "save"]
    assert "advanced" not in menu["menu_options"]
    assert state_of(menu) == unchanged_text()
    assert menu["description_placeholders"]["checks"] == check_lines(("vt_missing", {}))


async def test_the_menu_at_the_advanced_level_adds_one_advanced_item(hass: HomeAssistant) -> None:
    entry = await set_up(hass, CANON_ADVANCED)
    menu = await open_init(hass, entry)
    assert menu["menu_options"] == [*SIMPLE_MENU, "advanced", "save"]


async def test_the_advanced_item_opens_a_sub_menu_and_back_returns_to_the_main_menu(
    hass: HomeAssistant,
) -> None:
    entry = await set_up(hass, CANON_ADVANCED)
    menu = await open_init(hass, entry)
    sub = await pick(manager_of(hass), menu, "advanced")
    assert sub["type"] is FlowResultType.MENU
    assert sub["step_id"] == "advanced"
    assert sub["menu_options"] == SUB_MENU
    assert state_of(sub) == unchanged_text()
    for part in ADVANCED_PARTS:
        form = await pick(manager_of(hass), sub, part)
        assert form["type"] is FlowResultType.FORM
        assert form["step_id"] == part
        sub = await send(manager_of(hass), form, {})
        assert sub["step_id"] == "advanced"
        assert state_of(sub) == unchanged_text()
    back = await pick(manager_of(hass), sub, "back")
    assert back["type"] is FlowResultType.MENU
    assert back["step_id"] == "init"
    assert back["menu_options"] == [*SIMPLE_MENU, "advanced", "save"]
    assert state_of(back) == unchanged_text()


async def test_a_part_confirmed_without_a_change_leaves_the_menu_unchanged(
    hass: HomeAssistant,
) -> None:
    entry = await set_up(hass, CANON_ADVANCED)
    menu = await open_init(hass, entry)
    for part in ("general", "when"):
        menu = await confirm(hass, menu, part, {LEVEL: "advanced"} if part == "general" else {})
        assert menu["step_id"] == "init"
        assert state_of(menu) == unchanged_text()
    sub = await pick(manager_of(hass), menu, "advanced")
    for part in ADVANCED_PARTS:
        sub = await confirm(hass, sub, part)
        assert sub["step_id"] == "advanced"
        assert state_of(sub) == unchanged_text()


async def test_a_changed_part_is_named_in_the_menus_state(hass: HomeAssistant) -> None:
    entry = await set_up(hass, CANON)
    menu = await open_init(hass, entry)
    menu = await confirm(hass, menu, "when", {"wait_min": wait_shown_plus_one()})
    assert menu["step_id"] == "init"
    state = state_of(menu)
    named = after(state, selector_text("menu_state", MenuState.CHANGED.value))
    assert main_label("options", "when") in named
    assert main_label("options", "advanced") not in named
    assert main_label("options", "general") not in named
    assert unchanged_text() not in state
    # nothing is stored until "Save and finish"
    assert entry.options == CANON


async def test_a_changed_advanced_part_is_named_in_the_sub_menu_and_in_the_main_menu(
    hass: HomeAssistant,
) -> None:
    entry = await set_up(hass, CANON_ADVANCED)
    menu = await open_init(hass, entry)
    sub = await confirm_advanced_part(
        hass, menu, "advanced_call", {"call_on": HouseParams().call_on + 0.5}
    )
    assert sub["step_id"] == "advanced"
    named = after(state_of(sub), selector_text("menu_state", MenuState.CHANGED.value))
    assert menu_label("options", "advanced", "advanced_call") in named
    assert menu_label("options", "advanced", "advanced_requests") not in named
    assert menu_label("options", "advanced", "zones") not in named
    back = await pick(manager_of(hass), sub, "back")
    named_main = after(state_of(back), selector_text("menu_state", MenuState.CHANGED.value))
    assert main_label("options", "advanced") in named_main
    assert main_label("options", "when") not in named_main


async def test_a_level_change_names_general(hass: HomeAssistant) -> None:
    entry = await set_up(hass, CANON)
    menu = await open_init(hass, entry)
    menu = await confirm(hass, menu, "general", {LEVEL: "advanced"})
    named = after(state_of(menu), selector_text("menu_state", MenuState.CHANGED.value))
    assert main_label("options", "general") in named
    assert menu["menu_options"] == [*SIMPLE_MENU, "advanced", "save"]


async def test_the_simple_level_with_a_stored_advanced_value_says_so_and_opens_general(
    hass: HomeAssistant,
) -> None:
    options = {**CANON, "house": {"call_on": HouseParams().call_on + 0.5}}
    entry = await set_up(hass, options)
    menu = await open_init(hass, entry)
    assert menu["menu_options"] == ["general_hidden", "when", "save"]
    assert "advanced" not in menu["menu_options"]
    form = await pick(manager_of(hass), menu, "general_hidden")
    assert form["type"] is FlowResultType.FORM
    assert form["step_id"] == "general"
    assert default_of(form, LEVEL) == "simple"
    assert default_of(form, RESTORE) is False


@pytest.mark.parametrize(
    "stored",
    [
        {"house": {"power_on_w": 3000.0, "power_off_w": 2100.0}},
        {"zone": {"reached_k": 0.1}},
        {"alone": ["z1"]},
        {"heat": {"overrun_s": 600.0}},
    ],
    ids=["power-pair", "end-of-requests", "small-zone", "heat-minutes"],
)
async def test_every_advanced_value_stored_at_the_simple_level_says_so(
    hass: HomeAssistant, stored: dict[str, Any]
) -> None:
    """J.1: the power pair, the end of the requests and ``alone`` are advanced: stored at the simple
    level they are hidden and still active, so the menu says "General (hidden settings)"."""
    entry = await set_up(hass, {**CANON, **stored})
    menu = await open_init(hass, entry)
    assert menu["menu_options"] == ["general_hidden", "when", "save"]


# --- the forms show what is stored ----------------------------------------------------------------


async def test_the_forms_show_the_stored_values_in_the_forms_units(hass: HomeAssistant) -> None:
    options = {
        "level": "advanced",
        "alone": [],
        "zone": {"wait_s": wait_stored_plus_one()},
        "house": {"call_on": HouseParams().call_on + 0.5},
    }
    entry = await set_up(hass, options)
    menu = await open_init(hass, entry)
    assert menu["menu_options"] == [*SIMPLE_MENU, "advanced", "save"]  # the stored level shows
    when = await pick(manager_of(hass), menu, "when")
    assert default_of(when, "wait_min") == pytest.approx(wait_shown_plus_one())
    assert default_of(when, "wait_on_k") == ZoneParams().wait_on_k
    menu = await send(manager_of(hass), when, {})  # back to the menu: one form at a time
    sub = await pick(manager_of(hass), menu, "advanced")
    call = await pick(manager_of(hass), sub, "advanced_call")
    assert default_of(call, "call_on") == pytest.approx(HouseParams().call_on + 0.5)
    assert default_of(call, "call_off") == HouseParams().call_off
    sub = await send(manager_of(hass), call, {})
    menu = await pick(manager_of(hass), sub, "back")
    general = await pick(manager_of(hass), menu, item(menu, "general"))
    assert default_of(general, LEVEL) == "advanced"
    assert default_of(general, RESTORE) is False
    assert [v for v, _ in select_options(general, LEVEL)] == ["simple", "advanced"]


async def open_requests(hass: HomeAssistant, entry: MockConfigEntry) -> Any:
    """The "Other reasons to heat" form (through the Advanced sub-menu)."""
    sub = await pick(manager_of(hass), await open_init(hass, entry), "advanced")
    return await pick(manager_of(hass), sub, "advanced_requests")


async def test_an_optional_value_not_stored_is_not_suggested(hass: HomeAssistant) -> None:
    entry = await set_up(hass, CANON_ADVANCED)
    requests = await open_requests(hass, entry)
    assert suggested_of(requests, "power_on_w") is MISSING
    assert suggested_of(requests, "power_off_w") is MISSING


async def test_a_stored_power_pair_is_suggested(hass: HomeAssistant) -> None:
    options = {**CANON_ADVANCED, "house": {"power_on_w": 3000.0, "power_off_w": 2100.0}}
    entry = await set_up(hass, options)
    requests = await open_requests(hass, entry)
    assert suggested_of(requests, "power_on_w") == 3000.0
    assert suggested_of(requests, "power_off_w") == 2100.0


async def test_the_forms_show_every_stored_advanced_value_in_its_section(
    hass: HomeAssistant,
) -> None:
    zone = {
        "reached_k": 0.1,
        "demand_rule": False,
        "request_on": 0.9,
        "request_off": 0.2,
        "lasting": True,
        "lasting_on": 0.5,
        "lasting_off": 0.4,
        "partial_shortfall": False,
        "partial_on_k": 0.5,
        "power_short_on_k": 0.4,
        "power_short_off_k": 0.1,
        "opening_s": 60.0,
        "persist_s": 30.0,
    }
    house = {"persist_s": 240.0, "power_on_w": 3000.0, "power_off_w": 2000.0}
    entry = await set_up(hass, {**CANON_ADVANCED, "zone": zone, "house": house})
    runtime = runtime_of(entry)
    assert runtime.settings.zone == replace(ZoneParams(), **zone)
    assert runtime.settings.house == replace(HouseParams(), **house)
    menu = await open_init(hass, entry)
    when = await pick(manager_of(hass), menu, "when")
    assert default_of(when, "reached_k") == 0.1
    menu = await send(manager_of(hass), when, {"reached_k": 0.1})
    sub = await pick(manager_of(hass), menu, "advanced")
    requests = await pick(manager_of(hass), sub, "advanced_requests")
    shown = {
        "demand_rule": False,
        "request_on_pct": 90,
        "request_off_pct": 20,
        "lasting": True,
        "lasting_on_pct": 50,
        "lasting_off_pct": 40,
        "partial_shortfall": False,
        "partial_on_k": 0.5,
        "power_short_on_k": 0.4,
        "power_short_off_k": 0.1,
        "call_persist_s": 240,
        "opening_s": 60,
        "zone_persist_s": 30,
    }
    for key, value in shown.items():
        assert default_of(requests, key) == pytest.approx(value), key
    assert suggested_of(requests, "power_on_w") == 3000.0
    assert suggested_of(requests, "power_off_w") == 2000.0


# --- save and the restart -------------------------------------------------------------------------


async def test_saving_with_nothing_changed_keeps_the_options_and_does_not_restart(
    hass: HomeAssistant,
) -> None:
    entry = await set_up(hass, CANON)
    runtime = runtime_of(entry)
    before = dict(entry.options)
    with count_starts() as started:
        result = await save(hass, await open_init(hass, entry))
        await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert dict(entry.options) == before
    assert runtime_of(entry) is runtime
    assert started == []
    assert entry.state is ConfigEntryState.LOADED


async def test_a_changed_wait_is_saved_in_seconds_and_applies_at_once_without_a_reload(
    hass: HomeAssistant,
) -> None:
    entry = await set_up(hass, CANON)
    first = runtime_of(entry)
    menu = await open_init(hass, entry)
    menu = await confirm(hass, menu, "when", {"wait_min": wait_shown_plus_one()})
    with count_starts() as started, patch.object(ConfigEntries, "async_schedule_reload") as sched:
        result = await save(hass, menu)
        await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {
        "level": "simple",
        "alone": [],
        "zone": {"wait_s": pytest.approx(wait_stored_plus_one())},
    }
    # the same runtime judges with the new settings: nothing restarted, nothing reloaded
    assert started == []
    sched.assert_not_called()
    assert runtime_of(entry) is first
    assert first.stopped is False
    assert entry.state is ConfigEntryState.LOADED
    assert runtime_of(entry).settings.zone.wait_s == pytest.approx(wait_stored_plus_one())
    assert runtime_of(entry).settings == Settings(
        zone=replace(ZoneParams(), wait_s=entry.options["zone"]["wait_s"])
    )


async def test_the_checks_totals_are_kept_through_a_save_and_saved_at_the_unload(
    hass: HomeAssistant, hass_storage: dict[str, Any]
) -> None:
    """E1's store: totals saved for a counted zone before setup are, after a save (which does not
    restart the plugin) and an unload, at least what they were."""
    add_counted_zone(hass, "z1")
    stored_totals(hass_storage, {"z1": dict(TOTALS)})
    entry = await set_up(hass, CANON)
    first = runtime_of(entry)
    menu = await confirm(
        hass, await open_init(hass, entry), "when", {"wait_min": wait_shown_plus_one()}
    )
    await save(hass, menu)
    await hass.async_block_till_done()
    assert runtime_of(entry) is first
    assert await hass.config_entries.async_unload(entry.entry_id)
    saved = hass_storage[STORE_KEY]["data"]["zones"]["z1"]
    for name, total in TOTALS.items():
        assert saved[name] >= total, name


async def test_a_level_only_change_is_saved_without_a_restart(hass: HomeAssistant) -> None:
    entry = await set_up(hass, CANON)
    runtime = runtime_of(entry)
    menu = await confirm(hass, await open_init(hass, entry), "general", {LEVEL: "advanced"})
    with count_starts() as started:
        result = await save(hass, menu)
        await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == CANON_ADVANCED
    assert runtime_of(entry) is runtime
    assert started == []
    # and the next options flow shows the advanced level
    assert (await open_init(hass, entry))["menu_options"] == [*SIMPLE_MENU, "advanced", "save"]


async def test_a_changed_advanced_value_is_saved_in_its_group_and_applies_at_once(
    hass: HomeAssistant,
) -> None:
    entry = await set_up(hass, CANON_ADVANCED)
    first = runtime_of(entry)
    menu = await open_init(hass, entry)
    sub = await confirm_advanced_part(
        hass, menu, "advanced_call", {"call_on": HouseParams().call_on + 0.5}
    )
    menu = await pick(manager_of(hass), sub, "back")
    with count_starts() as started:
        await save(hass, menu)
        await hass.async_block_till_done()
    assert entry.options == {**CANON_ADVANCED, "house": {"call_on": HouseParams().call_on + 0.5}}
    assert started == []
    assert runtime_of(entry) is first
    assert first.stopped is False
    assert runtime_of(entry).settings.house.call_on == HouseParams().call_on + 0.5


async def test_a_value_set_back_to_its_default_is_not_stored(hass: HomeAssistant) -> None:
    options = {**CANON, "zone": {"wait_s": wait_stored_plus_one()}}
    entry = await set_up(hass, options)
    default_minutes = ZoneParams().wait_s / 60
    menu = await confirm(hass, await open_init(hass, entry), "when", {"wait_min": default_minutes})
    await save(hass, menu)
    await hass.async_block_till_done()
    assert entry.options == CANON
    assert runtime_of(entry).settings == Settings()


async def test_the_zones_chosen_are_saved_and_reach_the_runtime(hass: HomeAssistant) -> None:
    vt_house(hass)
    store_api(hass, FakeApi())
    entry = await set_up(hass, CANON_ADVANCED)
    sub = await confirm_advanced_part(
        hass, await open_init(hass, entry), "zones", {ALONE: ["zb", "za"]}
    )
    named = after(state_of(sub), selector_text("menu_state", MenuState.CHANGED.value))
    assert menu_label("options", "advanced", "zones") in named
    menu = await pick(manager_of(hass), sub, "back")
    await save(hass, menu)
    await hass.async_block_till_done()
    assert entry.options == {**CANON_ADVANCED, "alone": ["za", "zb"]}
    assert runtime_of(entry).settings.alone == frozenset({"za", "zb"})


async def test_a_save_writes_nothing_to_vts_entries(hass: HomeAssistant) -> None:
    vt_house(hass)
    store_api(hass, FakeApi())
    entry = await set_up(hass, CANON_ADVANCED)
    before = vt_entries_data(hass)
    assert before
    sub = await confirm_advanced_part(hass, await open_init(hass, entry), "zones", {ALONE: ["za"]})
    menu = await pick(manager_of(hass), sub, "back")
    menu = await confirm(hass, menu, "when", {"wait_min": wait_shown_plus_one()})
    await save(hass, menu)
    await hass.async_block_till_done()
    assert vt_entries_data(hass) == before


# --- restore defaults -----------------------------------------------------------------------------


async def test_restoring_the_defaults_keeps_only_when_to_heat(
    hass: HomeAssistant,
) -> None:
    """J.4: the restore clears every advanced value: the power pair, the small zones and the end
    of the requests among them; the wait stays."""
    options = {
        "level": "advanced",
        "alone": ["za"],
        "zone": {
            "wait_s": wait_stored_plus_one(),
            "opening_s": ZoneParams().opening_s + 30.0,
            "reached_k": 0.1,
        },
        "house": {
            "call_on": HouseParams().call_on + 0.5,
            "power_on_w": 3000.0,
            "power_off_w": 2100.0,
        },
    }
    entry = await set_up(hass, options)
    first = runtime_of(entry)
    menu = await open_init(hass, entry)
    menu = await confirm(hass, menu, "general", {LEVEL: "simple", RESTORE: True})
    assert menu["type"] is FlowResultType.MENU
    assert menu["menu_options"][0] == "general"
    with count_starts() as started:
        await save(hass, menu)
        await hass.async_block_till_done()
    assert entry.options == {
        "level": "simple",
        "alone": [],
        "zone": {"wait_s": pytest.approx(wait_stored_plus_one())},
    }
    assert started == []
    assert runtime_of(entry) is first
    settings = runtime_of(entry).settings
    assert settings.zone.opening_s == ZoneParams().opening_s
    assert settings.zone.reached_k == ZoneParams().reached_k
    assert settings.house == HouseParams()
    assert settings.alone == frozenset()
    assert settings.zone.wait_s == pytest.approx(wait_stored_plus_one())


async def test_restoring_at_the_advanced_level_keeps_the_level_and_empties_the_parts(
    hass: HomeAssistant,
) -> None:
    options = {**CANON_ADVANCED, "house": {"call_on": HouseParams().call_on + 0.5}}
    entry = await set_up(hass, options)
    menu = await confirm(
        hass, await open_init(hass, entry), "general", {LEVEL: "advanced", RESTORE: True}
    )
    await save(hass, menu)
    await hass.async_block_till_done()
    assert entry.options == CANON_ADVANCED


async def test_a_restore_that_clashes_with_when_to_heat_is_refused_on_the_box(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``defaults()`` patched (after the setup) so that restoring would bring back an end of the
    requests (0.45) that the shortfall stored in When to heat (0.4) is not above."""
    options = {
        **CANON_ADVANCED,
        "zone": {"wait_on_k": 0.4, "reached_k": 0.1},
    }
    entry = await set_up(hass, options)
    runtime = runtime_of(entry)
    patched = {
        Group.ZONE: replace(ZoneParams(), reached_k=0.45),
        Group.HOUSE: HouseParams(),
        Group.HEAT: HeatParams(),
    }
    monkeypatch.setattr(options_module, "defaults", lambda: dict(patched))
    menu = await open_init(hass, entry)
    form = await pick(manager_of(hass), menu, "general")
    again = await send(manager_of(hass), form, {LEVEL: "simple", RESTORE: True})
    assert again["type"] is FlowResultType.FORM
    assert again["step_id"] == "general"
    assert again["errors"] == {RESTORE: OptionError.RESTORE_CONFLICT.value}
    # nothing changed: the flow goes on without the tick, and the entry is as it was
    unticked = await send(manager_of(hass), again, {LEVEL: "advanced", RESTORE: False})
    assert unticked["type"] is FlowResultType.MENU
    assert state_of(unticked) == unchanged_text()
    assert dict(entry.options) == options
    assert runtime_of(entry) is runtime


# --- stored options the core refuses --------------------------------------------------------------


INVALID_STORED: dict[str, Any] = {
    "level": "x",
    "zone": {"weight": 0, "wait_on_k": -1.0},
    "house": {"call_on": "x"},
    "alone": "z1",
}
"""A hand edit: one wrong value in each of General, When to heat, Advanced and Zones (and the
plan's own example ``weight`` 0, which E2 never stores)."""


async def test_stored_options_the_core_refuses_are_logged_named_in_the_menu_and_saved_clean(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.WARNING, logger=LOGGER):
        entry = await set_up(hass, INVALID_STORED)
    warnings = settings_warnings(caplog)
    assert len(warnings) == 1
    for name in ("level", "zone.weight", "zone.wait_on_k", "house.call_on", "alone"):
        assert name in warnings[0]
    runtime = runtime_of(entry)
    assert runtime.settings == Settings()

    menu = await open_init(hass, entry)
    assert menu["menu_options"] == [*SIMPLE_MENU, "save"]  # the level reads as simple
    state = state_of(menu)
    named = after(state, selector_text("menu_state", MenuState.REPLACED.value))
    # the simple menu has no Advanced item: the refused advanced values (the call's, the small
    # zones') are named under General, which shows the hidden values
    labels = [main_label("options", "general"), main_label("options", "when")]
    positions = []
    for label in labels:
        assert named.count(label) == 1, (label, named)
        positions.append(named.index(label))
    assert positions == sorted(positions)  # each part once, in menu order
    assert main_label("options", "advanced") not in named
    assert unchanged_text() in state

    # the forms show the defaults, not the refused values
    when = await pick(manager_of(hass), menu, "when")
    assert default_of(when, "wait_on_k") == ZoneParams().wait_on_k
    menu = await send(manager_of(hass), when, {})  # back to the menu: one form at a time
    general = await pick(manager_of(hass), menu, item(menu, "general"))
    assert default_of(general, LEVEL) == "simple"
    menu = await send(manager_of(hass), general, {})

    # "Save and finish" stores the clean options; the plugin already judged with them
    with count_starts() as started:
        result = await save(hass, menu)
        await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == CANON
    assert started == []
    assert runtime_of(entry) is runtime


@pytest.mark.parametrize(
    ("level", "names_advanced"), [("simple", False), ("advanced", True)], ids=["simple", "advanced"]
)
async def test_the_replaced_line_names_advanced_only_where_the_menu_has_it(
    hass: HomeAssistant, level: str, names_advanced: bool
) -> None:
    """One refused advanced value (a clashing pair in Requests and hysteresis): at the simple
    level the menu has no Advanced item, so the line names General, which shows the hidden
    values; at the advanced level it names Advanced."""
    options = {"level": level, "alone": [], "zone": {"request_on": 0.5, "request_off": 0.5}}
    entry = await set_up(hass, options)
    menu = await open_init(hass, entry)
    named = after(state_of(menu), selector_text("menu_state", MenuState.REPLACED.value))
    advanced = main_label("options", "advanced")
    general = main_label("options", "general")
    if names_advanced:
        assert advanced in named
        assert general not in named
        assert "advanced" in menu["menu_options"]
    else:
        assert general in named
        assert advanced not in named
        assert "advanced" not in menu["menu_options"]


async def test_at_the_advanced_level_the_replaced_line_names_every_part_once_advanced_included(
    hass: HomeAssistant,
) -> None:
    entry = await set_up(hass, {**INVALID_STORED, "level": "advanced"})
    menu = await open_init(hass, entry)
    assert menu["menu_options"] == [*SIMPLE_MENU, "advanced", "save"]
    named = after(state_of(menu), selector_text("menu_state", MenuState.REPLACED.value))
    labels = [main_label("options", part) for part in ("general", "when", "advanced")]
    positions = []
    for label in labels:
        assert named.count(label) == 1, (label, named)
        positions.append(named.index(label))
    assert positions == sorted(positions)


@pytest.mark.parametrize(
    ("level", "stored", "part"),
    [
        ("simple", {"zone": {"reached_k": 0.5}}, "general"),
        ("advanced", {"zone": {"reached_k": 0.5}}, "when"),
        ("advanced", {"zone": {"request_off": 9.0}}, "advanced"),
        ("simple", {"zone": {"request_off": 9.0}}, "general"),
        ("advanced", {"alone": "z1"}, "advanced"),
        ("simple", {"alone": "z1"}, "general"),
        ("advanced", {"house": {"power_off_w": 2000.0}}, "advanced"),
        ("simple", {"zone": {"wait_s": 1.0}}, "when"),
        ("advanced", {"heat": {"overrun_s": 4000.0}}, "advanced"),
        ("simple", {"heat": {"overrun_s": 4000.0}}, "general"),
        ("advanced", {"heat": {"pump_entity_id": "sensor.pump"}}, "advanced"),
    ],
    ids=lambda value: str(value) if not isinstance(value, dict) else "-".join(value),
)
async def test_a_refused_value_is_named_under_the_part_the_menu_shows_it_in(
    hass: HomeAssistant, level: str, stored: dict[str, Any], part: str
) -> None:
    """J.1: a refused setting is named under its own part when the level shows it, under General
    (which shows the hidden values) when it does not; the small zones are under Advanced."""
    entry = await set_up(hass, {"level": level, "alone": [], **stored})
    menu = await open_init(hass, entry)
    named = after(state_of(menu), selector_text("menu_state", MenuState.REPLACED.value))
    assert main_label("options", part) in named
    others = {"general", "when", "advanced"} - {part}
    for other in others:
        assert main_label("options", other) not in named, other


async def test_the_forms_show_a_stored_difference_in_fahrenheit_and_a_save_keeps_the_kelvin(
    hass: HomeAssistant,
) -> None:
    """C: shown times 1.8 with no offset; a form confirmed unchanged stores the same kelvin number,
    also one that is not on the form's grid."""
    hass.config.units = US_CUSTOMARY_SYSTEM
    stored = {**CANON, "zone": {"wait_on_k": 0.5, "partial_on_k": 0.333}}
    entry = await set_up(hass, {**stored, "level": "advanced"})
    menu = await open_init(hass, entry)
    when = await pick(manager_of(hass), menu, "when")
    assert default_of(when, "wait_on_k") == 0.9
    assert selector_config(when, "wait_on_k")["unit_of_measurement"] == "°F"
    menu = await send(manager_of(hass), when, {})
    sub = await pick(manager_of(hass), menu, "advanced")
    requests = await pick(manager_of(hass), sub, "advanced_requests")
    assert default_of(requests, "partial_on_k") == 0.6  # two decimals: 0.5994 shown as 0.6
    sub = await send(manager_of(hass), requests, {})
    assert state_of(sub) == unchanged_text()
    await save_from(hass, sub)
    await hass.async_block_till_done()
    assert entry.options["zone"] == {"wait_on_k": 0.5, "partial_on_k": 0.333}


async def test_a_difference_typed_in_fahrenheit_is_saved_in_kelvin(hass: HomeAssistant) -> None:
    hass.config.units = US_CUSTOMARY_SYSTEM
    entry = await set_up(hass, CANON)
    menu = await confirm(hass, await open_init(hass, entry), "when", {"wait_on_k": 0.9})
    await save(hass, menu)
    await hass.async_block_till_done()
    assert entry.options["zone"] == {"wait_on_k": pytest.approx(0.5, abs=1e-4)}
    assert runtime_of(entry).settings.zone.wait_on_k == pytest.approx(0.5, abs=1e-4)


HAND_EDITS: list[Any] = [
    {},
    {"level": "x"},
    {"level": None},
    {"alone": "z1"},
    {"alone": [1, None, "b", "a", "a"]},
    {"zone": {"request_on": 0.5, "request_off": 0.5}},
    {"zone": {"wait_on_k": 0.4, "wait_off_k": 0.45}},
    {"zone": {"wait_on_k": 0.4, "reached_k": 0.45}},
    {"zone": {"reached_k": 0.5}},
    {"zone": {"reached_k": math.nan}},
    {"zone": {"reached_k": 0.2, "partial_on_k": 0.2}},
    {"zone": {"demand_rule": "yes"}},
    {"zone": {"lasting": 1, "partial_shortfall": "yes"}},
    {"zone": {"wait_s": "1200"}, "house": {"call_on": True}},
    {"house": {"power_on_w": 3000.0}},
    {"house": {"power_off_w": 2000.0}},
    {"house": {"persist_s": 0.0, "start_delay_s": 60.0}},
    {"house": {"power_on_w": 3000.0, "power_off_w": 5000.0}},
    {"house": {"call_on": math.nan, "call_off": math.inf}},
    {"reading": {"stale_max_s": 600.0}},
    {"reading": {"stale_cycles": math.nan, "stale_default_s": math.inf}},
    {"zone": [], "house": "x", "reading": None},
    {"zone": {"nope": 1, "wait_min": 10}},
    {"level": "advanced", "zone": {"reached_k": 0.2, "partial_on_k": 0.2}},
    {"level": "advanced", "house": {"power_off_w": 2000.0, "call_on": 2.5}},
    {"heat": "x"},
    {"heat": []},
    {"heat": {"overrun_s": math.nan, "pump_entity_id": 5}},
    {"heat": {"overrun_s": 4000.0, "pump_entity_id": "sensor.pump"}},
    {"heat": {"overrun_s": -1.0, "pump_entity_id": "switch.a switch.b"}},
    {"heat": {"overrun_s": "300", "pump_entity_id": ["switch.pump"]}},
    {"level": "advanced", "heat": {"overrun_s": math.inf, "pump_entity_id": True}},
    {"level": "advanced", "heat": {"pump_entity_id": "switch.pump_", "nope": 1}},
]
HAND_IDS = [f"hand-{i}" for i in range(len(HAND_EDITS))]


@pytest.mark.parametrize("raw", HAND_EDITS, ids=HAND_IDS)
async def test_whatever_is_stored_the_menu_opens_the_forms_show_valid_values_and_save_works(
    hass: HomeAssistant, raw: Any
) -> None:
    """Negative: nothing crashes, the runtime judges with valid settings, and saving leaves
    options that the next options flow finds in order (no replacement named any more)."""
    entry = await set_up(hass, raw)
    settings = runtime_of(entry).settings
    assert settings.zone.weight == ZoneParams().weight
    assert settings.heat == HeatParams()  # every wrong heat value above is dropped, none judged
    menu = await open_init(hass, entry)
    for part in ("general", "when"):
        form = await pick(manager_of(hass), menu, item(menu, part))
        assert form["type"] is FlowResultType.FORM
        menu = await send(manager_of(hass), form, {})
        assert menu["step_id"] == "init"
    if "advanced" in menu["menu_options"]:
        sub = await pick(manager_of(hass), menu, "advanced")
        for part in ADVANCED_PARTS:
            sub = await confirm(hass, sub, part)
            assert sub["step_id"] == "advanced"
        menu = await pick(manager_of(hass), sub, "back")
    result = await save(hass, menu)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    again = await open_init(hass, entry)
    assert selector_text("menu_state", MenuState.REPLACED.value) not in state_of(again)


# --- the heat sensor's page (plan K §6) -----------------------------------------------------------


async def open_heat(hass: HomeAssistant, entry: MockConfigEntry) -> tuple[Any, Any]:
    """The Advanced sub-menu and the heat page's form."""
    sub = await pick(manager_of(hass), await open_init(hass, entry), "advanced")
    return sub, await pick(manager_of(hass), sub, "advanced_heat")


def own_ids(hass: HomeAssistant) -> list[str]:
    """The ids of every registry entry of this plugin (disabled ones too), sorted."""
    return sorted(e.entity_id for e in er.async_get(hass).entities.values() if e.platform == DOMAIN)


def register_own(hass: HomeAssistant, unique_id: str, *, disabled: bool = False) -> str:
    """One more registry entry of this plugin; its entity id."""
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


def domains_of(form: Any) -> set[str]:
    domain = selector_config(form, "pump_entity")["domain"]
    return {domain} if isinstance(domain, str) else set(domain)


async def test_the_heat_page_is_the_last_advanced_part(hass: HomeAssistant) -> None:
    entry = await set_up(hass, CANON_ADVANCED)
    sub, form = await open_heat(hass, entry)
    assert sub["menu_options"] == SUB_MENU
    assert sub["menu_options"][-2:] == ["advanced_heat", "back"]
    assert form["type"] is FlowResultType.FORM
    assert form["step_id"] == "advanced_heat"


async def test_the_simple_level_has_no_way_to_the_heat_page(hass: HomeAssistant) -> None:
    entry = await set_up(hass, CANON)
    menu = await open_init(hass, entry)
    assert "advanced" not in menu["menu_options"]
    assert "advanced_heat" not in menu["menu_options"]


async def test_the_heat_page_shows_two_fields_without_a_section_and_the_defaults(
    hass: HomeAssistant,
) -> None:
    entry = await set_up(hass, CANON_ADVANCED)
    _, form = await open_heat(hass, entry)
    assert set(fields(form)) == {"overrun_min", "pump_entity"}
    assert sections_of(form) == {}
    assert default_of(form, "overrun_min") == HeatParams().overrun_s / 60
    assert suggested_of(form, "pump_entity") is MISSING  # none stored: none suggested
    assert domains_of(form) == set(PUMP_DOMAINS)
    config = selector_config(form, "overrun_min")
    assert config["min"] == 0
    assert config["max"] == 60
    assert config["step"] == 1


async def test_the_heat_page_shows_what_is_stored(hass: HomeAssistant) -> None:
    options = {**CANON_ADVANCED, "heat": {"overrun_s": 600.0, "pump_entity_id": PUMP}}
    entry = await set_up(hass, options)
    _, form = await open_heat(hass, entry)
    assert default_of(form, "overrun_min") == 10.0
    assert shown_of(form, "pump_entity") == PUMP


async def test_the_pump_selector_leaves_out_every_entity_of_the_plugin_disabled_ones_too(
    hass: HomeAssistant,
) -> None:
    entry = await set_up(hass, CANON_ADVANCED)
    disabled = register_own(hass, "extra_disabled", disabled=True)
    live = er.async_get(hass).async_get_entity_id(
        "binary_sensor", DOMAIN, f"{entry.entry_id}_heat_unavailable"
    )
    assert live is not None
    _, form = await open_heat(hass, entry)
    excluded = list(selector_config(form, "pump_entity")["exclude_entities"])
    assert excluded == own_ids(hass)
    assert {live, disabled} <= set(excluded)
    # one of them sent by hand: Home Assistant's own refusal, nothing stored
    with pytest.raises(InvalidData):
        await send(manager_of(hass), form, {"pump_entity": live})
    assert manager_of(hass).async_get(form["flow_id"])["step_id"] == "advanced_heat"
    assert dict(entry.options) == CANON_ADVANCED


async def test_a_minute_count_is_saved_in_seconds_applies_at_once_and_keeps_the_pump(
    hass: HomeAssistant,
) -> None:
    options = {**CANON_ADVANCED, "heat": {"pump_entity_id": PUMP}}
    entry = await set_up(hass, options)
    first = runtime_of(entry)
    sub, form = await open_heat(hass, entry)
    sub = await send(manager_of(hass), form, {"overrun_min": 10, "pump_entity": PUMP})
    named = after(state_of(sub), selector_text("menu_state", MenuState.CHANGED.value))
    assert menu_label("options", "advanced", "advanced_heat") in named
    menu = await pick(manager_of(hass), sub, "back")
    with count_starts() as started:
        await save(hass, menu)
        await hass.async_block_till_done()
    assert entry.options == {**CANON_ADVANCED, "heat": {"overrun_s": 600.0, "pump_entity_id": PUMP}}
    assert started == []
    assert runtime_of(entry) is first
    assert first.settings.heat == HeatParams(overrun_s=600.0, pump_entity_id=PUMP)


async def test_a_chosen_pump_is_saved_and_the_watch_follows_it_at_once(
    hass: HomeAssistant,
) -> None:
    entry = await set_up(hass, CANON_ADVANCED)
    watch = hass.data[HEAT_KEY]
    assert watch.pump is Pump.NOT_SET
    hass.states.async_set(PUMP, "on")
    _, form = await open_heat(hass, entry)
    sub = await send(manager_of(hass), form, {"pump_entity": PUMP})
    menu = await pick(manager_of(hass), sub, "back")
    await save(hass, menu)
    await hass.async_block_till_done()
    assert entry.options == {**CANON_ADVANCED, "heat": {"pump_entity_id": PUMP}}
    assert runtime_of(entry).settings.heat == HeatParams(pump_entity_id=PUMP)
    watch.update()
    assert watch.pump is Pump.RUNNING
    assert hass.data[HEAT_KEY] is watch  # no reload: the same watch


async def test_a_pump_changed_and_then_cleared_is_followed_and_removed(
    hass: HomeAssistant,
) -> None:
    other = "input_boolean.other_pump"
    options = {**CANON_ADVANCED, "heat": {"pump_entity_id": PUMP}}
    entry = await set_up(hass, options)
    watch = hass.data[HEAT_KEY]
    hass.states.async_set(PUMP, "on")
    hass.states.async_set(other, "off")
    _, form = await open_heat(hass, entry)
    sub = await send(manager_of(hass), form, {"pump_entity": other})
    await save(hass, await pick(manager_of(hass), sub, "back"))
    await hass.async_block_till_done()
    assert entry.options["heat"] == {"pump_entity_id": other}
    watch.update()
    assert watch.pump is Pump.STOPPED
    # emptied: the frontend leaves the field out
    _, form = await open_heat(hass, entry)
    assert shown_of(form, "pump_entity") == other
    sub = await send(manager_of(hass), form, {})
    named = after(state_of(sub), selector_text("menu_state", MenuState.CHANGED.value))
    assert menu_label("options", "advanced", "advanced_heat") in named
    await save(hass, await pick(manager_of(hass), sub, "back"))
    await hass.async_block_till_done()
    assert entry.options == CANON_ADVANCED  # the group is left out when empty
    assert runtime_of(entry).settings.heat == HeatParams()
    watch.update()
    assert watch.pump is Pump.NOT_SET


async def test_the_page_confirmed_with_what_it_shows_changes_nothing(hass: HomeAssistant) -> None:
    options = {**CANON_ADVANCED, "heat": {"overrun_s": 600.0, "pump_entity_id": PUMP}}
    entry = await set_up(hass, options)
    _, form = await open_heat(hass, entry)
    sub = await send(manager_of(hass), form, {"overrun_min": 10, "pump_entity": PUMP})
    assert state_of(sub) == unchanged_text()
    await save(hass, await pick(manager_of(hass), sub, "back"))
    await hass.async_block_till_done()
    assert dict(entry.options) == options


async def test_minutes_set_back_to_the_default_are_not_stored(hass: HomeAssistant) -> None:
    options = {**CANON_ADVANCED, "heat": {"overrun_s": 600.0}}
    entry = await set_up(hass, options)
    _, form = await open_heat(hass, entry)
    default_minutes = HeatParams().overrun_s / 60
    sub = await send(manager_of(hass), form, {"overrun_min": default_minutes})
    await save(hass, await pick(manager_of(hass), sub, "back"))
    await hass.async_block_till_done()
    assert entry.options == CANON_ADVANCED


@pytest.mark.parametrize(
    "bad",
    ["sensor.pump", "climate.pump", "light.pump", "binary_sensor.", "pump", 5, True, ["switch.a"]],
    ids=lambda value: f"{type(value).__name__}-{value}",
)
async def test_a_pump_that_is_no_switch_like_entity_is_refused_and_nothing_is_stored(
    hass: HomeAssistant, bad: Any
) -> None:
    entry = await set_up(hass, CANON_ADVANCED)
    runtime = runtime_of(entry)
    _, form = await open_heat(hass, entry)
    with pytest.raises(InvalidData):
        await send(manager_of(hass), form, {"pump_entity": bad})
    assert manager_of(hass).async_get(form["flow_id"])["step_id"] == "advanced_heat"
    assert dict(entry.options) == CANON_ADVANCED
    assert runtime_of(entry) is runtime
    assert runtime.settings.heat == HeatParams()


@pytest.mark.parametrize("domain", PUMP_DOMAINS)
async def test_a_pump_of_each_allowed_domain_is_accepted(hass: HomeAssistant, domain: str) -> None:
    entry = await set_up(hass, CANON_ADVANCED)
    _, form = await open_heat(hass, entry)
    sub = await send(manager_of(hass), form, {"pump_entity": f"{domain}.pump"})
    await save(hass, await pick(manager_of(hass), sub, "back"))
    await hass.async_block_till_done()
    assert entry.options["heat"] == {"pump_entity_id": f"{domain}.pump"}


@pytest.mark.parametrize("bad", [61, -1, 1e9, -1e9, math.inf, -math.inf], ids=repr)
async def test_minutes_beyond_the_selectors_range_are_refused_by_home_assistant(
    hass: HomeAssistant, bad: float
) -> None:
    """The page has no section, so the selector carries the range (as on the votes page)."""
    entry = await set_up(hass, CANON_ADVANCED)
    _, form = await open_heat(hass, entry)
    with pytest.raises(InvalidData):
        await send(manager_of(hass), form, {"overrun_min": bad})
    assert manager_of(hass).async_get(form["flow_id"])["step_id"] == "advanced_heat"
    assert dict(entry.options) == CANON_ADVANCED


@pytest.mark.parametrize("bad", ["x", None, [], {}], ids=repr)
async def test_minutes_of_the_wrong_type_are_refused_by_the_form(
    hass: HomeAssistant, bad: Any
) -> None:
    entry = await set_up(hass, CANON_ADVANCED)
    _, form = await open_heat(hass, entry)
    with pytest.raises(InvalidData):
        await send(manager_of(hass), form, {"overrun_min": bad})
    assert dict(entry.options) == CANON_ADVANCED


async def test_a_pump_that_became_the_plugins_own_after_the_form_was_shown_is_refused(
    hass: HomeAssistant,
) -> None:
    """The selector did not know the entity when the form was drawn: the plugin's own check at the
    submit names it, keeps what was typed and stores nothing."""
    entry = await set_up(hass, CANON_ADVANCED)
    runtime = runtime_of(entry)
    _, form = await open_heat(hass, entry)
    late = register_own(hass, "registered_late")
    assert late not in selector_config(form, "pump_entity")["exclude_entities"]
    again = await send(manager_of(hass), form, {"overrun_min": 12, "pump_entity": late})
    assert again["type"] is FlowResultType.FORM
    assert again["step_id"] == "advanced_heat"
    assert again["errors"] == {"pump_entity": OptionError.OWN_ENTITY.value}
    assert default_of(again, "overrun_min") == 12
    assert shown_of(again, "pump_entity") == late
    assert dict(entry.options) == CANON_ADVANCED
    assert runtime.settings.heat == HeatParams()
    # a corrected answer goes on to the menu it came from
    done = await send(manager_of(hass), again, {"overrun_min": 12, "pump_entity": PUMP})
    assert done["type"] is FlowResultType.MENU
    assert done["step_id"] == "advanced"
    await save(hass, await pick(manager_of(hass), done, "back"))
    await hass.async_block_till_done()
    assert entry.options["heat"] == {"overrun_s": 720.0, "pump_entity_id": PUMP}


async def test_a_wrong_heat_answer_changes_nothing_in_the_entry_or_the_runtime(
    hass: HomeAssistant,
) -> None:
    options = {**CANON_ADVANCED, "heat": {"pump_entity_id": PUMP}}
    entry = await set_up(hass, options)
    runtime = runtime_of(entry)
    _, form = await open_heat(hass, entry)
    again = await send(manager_of(hass), form, {"overrun_min": math.nan, "pump_entity": PUMP})
    assert again["errors"] == {"overrun_min": OptionError.OUT_OF_RANGE.value}
    assert shown_of(again, "pump_entity") == PUMP
    manager_of(hass).async_abort(again["flow_id"])
    assert dict(entry.options) == options
    assert runtime_of(entry) is runtime
    assert runtime.settings.heat == HeatParams(pump_entity_id=PUMP)
    assert state_of(await open_init(hass, entry)) == unchanged_text()


async def test_a_stored_pump_alone_is_no_hidden_setting_at_the_simple_level(
    hass: HomeAssistant,
) -> None:
    entry = await set_up(hass, {**CANON, "heat": {"pump_entity_id": PUMP}})
    menu = await open_init(hass, entry)
    assert menu["menu_options"] == [*SIMPLE_MENU, "save"]  # "General", not "General (hidden)"
    assert runtime_of(entry).settings.heat == HeatParams(pump_entity_id=PUMP)


async def test_restoring_the_defaults_resets_the_minutes_and_keeps_the_pump(
    hass: HomeAssistant,
) -> None:
    options = {**CANON_ADVANCED, "heat": {"overrun_s": 600.0, "pump_entity_id": PUMP}}
    entry = await set_up(hass, options)
    first = runtime_of(entry)
    menu = await confirm(
        hass, await open_init(hass, entry), "general", {LEVEL: "advanced", RESTORE: True}
    )
    with count_starts() as started:
        await save(hass, menu)
        await hass.async_block_till_done()
    assert entry.options == {**CANON_ADVANCED, "heat": {"pump_entity_id": PUMP}}
    assert started == []
    assert runtime_of(entry) is first
    assert first.settings.heat == HeatParams(pump_entity_id=PUMP)


async def test_after_a_restore_at_the_simple_level_the_menu_says_general_not_hidden(
    hass: HomeAssistant,
) -> None:
    """The minutes hide at the simple level; a restore clears them, and the pump it keeps does
    not make the menu name hidden settings."""
    options = {**CANON, "heat": {"overrun_s": 600.0, "pump_entity_id": PUMP}}
    entry = await set_up(hass, options)
    menu = await open_init(hass, entry)
    assert menu["menu_options"][0] == "general_hidden"
    menu = await confirm(hass, menu, "general_hidden", {LEVEL: "simple", RESTORE: True})
    await save(hass, menu)
    await hass.async_block_till_done()
    assert entry.options == {**CANON, "heat": {"pump_entity_id": PUMP}}
    assert (await open_init(hass, entry))["menu_options"][0] == "general"


async def test_a_stored_wrong_heat_value_is_named_and_dropped_the_other_one_kept(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    options = {**CANON_ADVANCED, "heat": {"overrun_s": 4000.0, "pump_entity_id": PUMP}}
    with caplog.at_level(logging.WARNING, logger=LOGGER):
        entry = await set_up(hass, options)
    [warning] = settings_warnings(caplog)
    assert "heat.overrun_s" in warning
    assert "heat.pump_entity_id" not in warning
    assert runtime_of(entry).settings.heat == HeatParams(pump_entity_id=PUMP)
    menu = await open_init(hass, entry)
    await save(hass, menu)
    await hass.async_block_till_done()
    assert entry.options == {**CANON_ADVANCED, "heat": {"pump_entity_id": PUMP}}


async def test_a_stored_wrong_pump_is_named_and_dropped_and_nothing_is_judged_with_it(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    options = {**CANON_ADVANCED, "heat": {"overrun_s": 600.0, "pump_entity_id": "sensor.pump"}}
    with caplog.at_level(logging.WARNING, logger=LOGGER):
        entry = await set_up(hass, options)
    [warning] = settings_warnings(caplog)
    assert "heat.pump_entity_id" in warning
    assert runtime_of(entry).settings.heat == HeatParams(overrun_s=600.0)
    assert hass.data[HEAT_KEY].pump is Pump.NOT_SET
    _, form = await open_heat(hass, entry)
    assert suggested_of(form, "pump_entity") is MISSING
    assert default_of(form, "overrun_min") == 10.0


# --- keys that are not E2's -----------------------------------------------------------------------


async def test_an_unknown_top_level_key_survives_a_save_untouched(hass: HomeAssistant) -> None:
    later = {"a": [1, 2], "b": {"c": "d"}}
    entry = await set_up(hass, {**CANON, "later_key": later})
    menu = await confirm(
        hass, await open_init(hass, entry), "when", {"wait_min": wait_shown_plus_one()}
    )
    await save(hass, menu)
    await hass.async_block_till_done()
    assert entry.options["later_key"] == later
    assert entry.options["zone"] == {"wait_s": pytest.approx(wait_stored_plus_one())}


async def test_a_key_written_while_the_flow_is_open_is_kept(hass: HomeAssistant) -> None:
    """E3's writes are kept: the entry's options as they are at save time, plus this flow's."""
    entry = await set_up(hass, {**CANON, "later_key": "x"})
    menu = await open_init(hass, entry)
    hass.config_entries.async_update_entry(entry, options={**entry.options, "later_key": "y"})
    menu = await confirm(hass, menu, "when", {"wait_min": wait_shown_plus_one()})
    await save(hass, menu)
    await hass.async_block_till_done()
    assert entry.options["later_key"] == "y"
    assert entry.options["zone"] == {"wait_s": pytest.approx(wait_stored_plus_one())}
    assert entry.options["level"] == "simple"


async def test_a_key_removed_while_the_flow_is_open_does_not_come_back(
    hass: HomeAssistant,
) -> None:
    entry = await set_up(hass, {**CANON, "later_key": "x"})
    menu = await open_init(hass, entry)
    hass.config_entries.async_update_entry(entry, options=dict(CANON))
    menu = await confirm(hass, menu, "when", {"wait_min": wait_shown_plus_one()})
    await save(hass, menu)
    await hass.async_block_till_done()
    assert "later_key" not in entry.options
    assert entry.options["zone"] == {"wait_s": pytest.approx(wait_stored_plus_one())}


async def test_a_save_with_only_an_unknown_key_changed_does_not_restart(
    hass: HomeAssistant,
) -> None:
    """A key that is not E2's is not "meaningful": the plugin keeps running."""
    entry = await set_up(hass, {**CANON, "later_key": "x"})
    runtime = runtime_of(entry)
    menu = await open_init(hass, entry)
    hass.config_entries.async_update_entry(entry, options={**entry.options, "later_key": "y"})
    await save(hass, menu)
    await hass.async_block_till_done()
    assert entry.options["later_key"] == "y"
    assert runtime_of(entry) is runtime


# --- the zones switched off (the switch's option, not the forms') ---------------------------------


def switch_of(hass: HomeAssistant, entry: MockConfigEntry, uid: str) -> str:
    found = er.async_get(hass).async_get_entity_id(
        "switch", DOMAIN, f"{entry.entry_id}_zone_may_call_{uid}"
    )
    assert found is not None, uid
    return found


async def turn(hass: HomeAssistant, entity_id: str, on: bool) -> None:
    await hass.services.async_call(
        "switch", "turn_on" if on else "turn_off", {"entity_id": entity_id}, blocking=True
    )
    await hass.async_block_till_done()


async def test_a_switch_turned_while_the_form_is_open_is_kept_by_save_and_finish(
    hass: HomeAssistant,
) -> None:
    """The switch writes ``joining``; a form opened before it must not store the old value."""
    entry, _api = await registered_house(hass)
    runtime = runtime_of(entry)
    menu = await open_init(hass, entry)
    assert "joining" not in entry.options
    await turn(hass, switch_of(hass, entry, "za"), False)
    assert entry.options["joining"] == ["za"]
    menu = await confirm(hass, menu, "when", {"wait_min": wait_shown_plus_one()})
    with count_starts() as started:
        await save(hass, menu)
        await hass.async_block_till_done()
    assert entry.options["joining"] == ["za"]
    assert entry.options["zone"] == {"wait_s": pytest.approx(wait_stored_plus_one())}
    assert runtime.settings.joining == frozenset({"za"})
    assert runtime.settings.zone.wait_s == pytest.approx(wait_stored_plus_one())
    state = hass.states.get(switch_of(hass, entry, "za"))
    assert state is not None
    assert state.state == "off"
    assert started == []
    assert runtime_of(entry) is runtime


async def test_a_switch_turned_on_while_the_form_is_open_does_not_come_back_off(
    hass: HomeAssistant,
) -> None:
    entry, _api = await registered_house(hass, {**CANON, "joining": ["za", "zb"]})
    menu = await open_init(hass, entry)
    await turn(hass, switch_of(hass, entry, "za"), True)
    assert entry.options["joining"] == ["zb"]
    menu = await confirm(hass, menu, "when", {"wait_min": wait_shown_plus_one()})
    await save(hass, menu)
    await hass.async_block_till_done()
    assert entry.options["joining"] == ["zb"]
    assert runtime_of(entry).settings.joining == frozenset({"zb"})
    state = hass.states.get(switch_of(hass, entry, "za"))
    assert state is not None
    assert state.state == "on"


async def test_the_last_switch_turned_on_while_the_form_is_open_leaves_no_key_after_the_save(
    hass: HomeAssistant,
) -> None:
    entry, _api = await registered_house(hass, {**CANON, "joining": ["za"]})
    menu = await open_init(hass, entry)
    await turn(hass, switch_of(hass, entry, "za"), True)
    assert "joining" not in entry.options
    menu = await confirm(hass, menu, "when", {"wait_min": wait_shown_plus_one()})
    await save(hass, menu)
    await hass.async_block_till_done()
    assert "joining" not in entry.options
    assert runtime_of(entry).settings.joining == frozenset()


async def test_restoring_the_defaults_leaves_the_zones_switched_off_as_they_are(
    hass: HomeAssistant,
) -> None:
    options = {
        **CANON_ADVANCED,
        "joining": ["za"],
        "house": {"call_on": HouseParams().call_on + 0.5},
    }
    entry, _api = await registered_house(hass, options)
    menu = await confirm(
        hass, await open_init(hass, entry), "general", {LEVEL: "advanced", RESTORE: True}
    )
    await save(hass, menu)
    await hass.async_block_till_done()
    assert entry.options == {**CANON_ADVANCED, "joining": ["za"]}
    assert runtime_of(entry).settings.joining == frozenset({"za"})
    assert runtime_of(entry).settings.house.call_on == HouseParams().call_on


async def test_a_save_that_changes_only_a_switch_does_not_restart_and_keeps_the_boiler_alone(
    hass: HomeAssistant,
) -> None:
    entry, api = await registered_house(hass, {**CANON, "joining": ["za"]})
    runtime = runtime_of(entry)
    api.boiler.is_on = True
    api.boiler.trace.append(True)
    commands = list(api.boiler.commands)
    registered = api.get_central_boiler_decider()
    menu = await open_init(hass, entry)
    await turn(hass, switch_of(hass, entry, "zb"), False)
    with count_starts() as started:
        await save(hass, menu)
        await hass.async_block_till_done()
    assert entry.options["joining"] == ["za", "zb"]
    assert started == []
    assert runtime_of(entry) is runtime
    assert api.get_central_boiler_decider() is registered
    assert api.boiler.commands == commands
    assert api.boiler.burning is True


async def test_a_switch_does_not_make_the_menu_say_anything_was_replaced(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.WARNING, logger=LOGGER):
        entry, _api = await registered_house(hass, {**CANON, "joining": ["za"]})
        await turn(hass, switch_of(hass, entry, "zb"), False)
        menu = await open_init(hass, entry)
    assert state_of(menu) == unchanged_text()
    assert settings_warnings(caplog) == []
    assert entry.options["joining"] == ["za", "zb"]


@pytest.mark.parametrize(
    "stored",
    [
        pytest.param("za", id="a-text"),
        pytest.param(7, id="a-number"),
        pytest.param(math.nan, id="nan"),
        pytest.param({"za": True}, id="a-mapping"),
        pytest.param([1, None, ""], id="a-list-of-no-texts"),
    ],
)
async def test_a_stored_switch_list_that_is_unusable_is_no_problem_and_every_zone_counts(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture, stored: Any
) -> None:
    with caplog.at_level(logging.WARNING, logger=LOGGER):
        entry, _api = await registered_house(hass, {**CANON, "joining": stored})
    assert settings_warnings(caplog) == []
    runtime = runtime_of(entry)
    assert runtime.settings.joining == frozenset()
    menu = await open_init(hass, entry)
    assert state_of(menu) == unchanged_text()
    await save(hass, menu)
    await hass.async_block_till_done()
    assert runtime_of(entry) is runtime
    for uid in ("za", "zb"):
        state = hass.states.get(switch_of(hass, entry, uid))
        assert state is not None
        assert state.state == "on"


# --- zones ----------------------------------------------------------------------------------------


async def zones_stored(hass: HomeAssistant, alone: list[str]) -> tuple[MockConfigEntry, Any]:
    """VT's three thermostats (the first two counted), the plugin's entry with ``alone`` stored
    (at the advanced level, where the small zones are asked) and the options flow's menu."""
    vt_house(hass)
    store_api(hass, FakeApi())
    entry = await set_up(hass, {**CANON_ADVANCED, "alone": alone})
    return entry, await open_init(hass, entry)


async def zones_form(hass: HomeAssistant, menu: Any) -> tuple[Any, Any]:
    """The Small zones form, through the Advanced sub-menu; the sub-menu and the form."""
    sub = await pick(manager_of(hass), menu, "advanced")
    return sub, await pick(manager_of(hass), sub, "zones")


async def save_from(hass: HomeAssistant, sub: Any) -> Any:
    """ "Save and finish" from the Advanced sub-menu (Back to the main menu first)."""
    return await save(hass, await pick(manager_of(hass), sub, "back"))


def count_zone(hass: HomeAssistant, entry_id: str, counted: bool) -> None:
    """VT's central boiler counts the thermostat (or stops counting it)."""
    vt_entry = hass.config_entries.async_get_entry(entry_id)
    assert vt_entry is not None
    hass.config_entries.async_update_entry(
        vt_entry, data={**vt_entry.data, "used_by_controls_central_boiler": counted}
    )


async def test_a_mark_is_kept_when_the_form_shown_had_no_field_and_the_zone_is_counted_by_submit(
    hass: HomeAssistant,
) -> None:
    """The form is read against what it showed: it offered nothing (zb was not counted), so
    submitting it is no "untick" of zb, though VT counts zb by then."""
    vt_house(hass, (("zb", "Zone B", False),))
    store_api(hass, FakeApi())
    entry = await set_up(hass, {**CANON_ADVANCED, "alone": ["zb"]})
    runtime = runtime_of(entry)
    menu = await open_init(hass, entry)
    _, form = await zones_form(hass, menu)
    assert form.get("data_schema") is None
    count_zone(hass, "zb", True)
    sub = await send(manager_of(hass), form, {})
    assert state_of(sub) == unchanged_text()  # Small zones is not marked as changed
    await save_from(hass, sub)
    await hass.async_block_till_done()
    assert entry.options["alone"] == ["zb"]
    assert runtime_of(entry) is runtime


@pytest.mark.parametrize("how", ["unreadable", "vt-unloaded"])
async def test_a_zone_unticked_on_the_form_shown_is_unticked_though_vt_is_gone_by_submit(
    hass: HomeAssistant, how: str
) -> None:
    """The form offered za and zb (zb ticked); VT cannot be read before the submit. The untick
    of zb was on the shown form, so it applies; zc, never shown, stays; no zone that was not
    shown is ticked; nothing crashes."""
    entry, menu = await zones_stored(hass, ["zb", "zc"])
    _, form = await zones_form(hass, menu)
    assert select_options(form, ALONE) == [("za", "Zone A"), ("zb", "Zone B")]
    if how == "unreadable":
        with vt_entries_unreadable(hass):
            sub = await send(manager_of(hass), form, {ALONE: []})
    else:
        hass.config.components.remove(VT_DOMAIN)
        sub = await send(manager_of(hass), form, {ALONE: []})
    assert sub["type"] is FlowResultType.MENU
    named = after(state_of(sub), selector_text("menu_state", MenuState.CHANGED.value))
    assert menu_label("options", "advanced", "zones") in named
    await save_from(hass, sub)
    await hass.async_block_till_done()
    assert entry.options["alone"] == ["zc"]


async def test_the_zones_form_offers_the_counted_zones_and_marks_the_stored_ones(
    hass: HomeAssistant,
) -> None:
    _, menu = await zones_stored(hass, ["zb", "zc"])
    _, form = await zones_form(hass, menu)
    assert select_options(form, ALONE) == [("za", "Zone A"), ("zb", "Zone B")]
    assert suggested_of(form, ALONE) == ["zb"]
    assert form["description_placeholders"]["note"] == selector_text(
        "zones_note", ZonesNote.SOME.value
    )


async def test_a_stored_zone_vt_does_not_count_now_is_kept_while_its_thermostat_exists(
    hass: HomeAssistant,
) -> None:
    entry, menu = await zones_stored(hass, ["zb", "zc"])
    sub = await confirm_advanced_part(hass, menu, "zones", {ALONE: ["za"]})
    await save_from(hass, sub)
    await hass.async_block_till_done()
    assert entry.options["alone"] == ["za", "zc"]
    assert runtime_of(entry).settings.alone == frozenset({"za", "zc"})


async def test_a_stored_zone_whose_vt_entry_is_removed_is_dropped(hass: HomeAssistant) -> None:
    entry, menu = await zones_stored(hass, ["zb", "zc"])
    hass.config_entries._entries.pop("zc")
    sub = await confirm_advanced_part(hass, menu, "zones", {ALONE: ["zb"]})
    await save_from(hass, sub)
    await hass.async_block_till_done()
    assert entry.options["alone"] == ["zb"]


async def test_when_vts_thermostats_cannot_be_read_the_choice_is_kept_unchanged(
    hass: HomeAssistant,
) -> None:
    entry, menu = await zones_stored(hass, ["zb", "zc"])
    runtime = runtime_of(entry)
    with vt_entries_unreadable(hass):
        _, form = await zones_form(hass, menu)
        assert form.get("data_schema") is None
        assert form["description_placeholders"]["note"] == selector_text(
            "zones_note", ZonesNote.UNREADABLE.value
        )
        sub = await send(manager_of(hass), form, {})
    assert sub["step_id"] == "advanced"
    assert state_of(sub) == unchanged_text()
    await save_from(hass, sub)
    await hass.async_block_till_done()
    assert entry.options["alone"] == ["zb", "zc"]
    assert runtime_of(entry) is runtime


async def test_with_vt_not_loaded_the_zones_form_has_no_field_and_keeps_the_choice(
    hass: HomeAssistant,
) -> None:
    entry = await set_up(hass, {**CANON_ADVANCED, "alone": ["zb"]})
    menu = await open_init(hass, entry)
    _, form = await zones_form(hass, menu)
    assert form.get("data_schema") is None
    assert form["description_placeholders"]["note"] == selector_text(
        "zones_note", ZonesNote.VT_MISSING.value
    )
    sub = await send(manager_of(hass), form, {})
    await save_from(hass, sub)
    await hass.async_block_till_done()
    assert entry.options["alone"] == ["zb"]


async def test_a_zone_that_is_not_offered_is_refused_by_the_selector(
    hass: HomeAssistant,
) -> None:
    entry, menu = await zones_stored(hass, [])
    _, form = await zones_form(hass, menu)
    for bad in (["zc"], ["nowhere"], "za", [1]):
        with pytest.raises(InvalidData):
            await send(manager_of(hass), form, {ALONE: bad})
    assert dict(entry.options) == CANON_ADVANCED


# --- closing --------------------------------------------------------------------------------------


async def test_closing_the_flow_saves_nothing_and_does_not_restart(hass: HomeAssistant) -> None:
    entry = await set_up(hass, CANON)
    runtime = runtime_of(entry)
    menu = await confirm(
        hass, await open_init(hass, entry), "when", {"wait_min": wait_shown_plus_one()}
    )
    with count_starts() as started:
        manager_of(hass).async_abort(menu["flow_id"])
        await hass.async_block_till_done()
    assert dict(entry.options) == CANON
    assert runtime_of(entry) is runtime
    assert started == []
    assert manager_of(hass).async_progress() == []
    # the next flow starts from what is stored
    assert state_of(await open_init(hass, entry)) == unchanged_text()


# --- "Save and finish" checks everything again ----------------------------------------------------


async def test_save_opens_the_advanced_part_that_can_fix_it_at_the_advanced_level(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch
) -> None:
    entry = await set_up(hass, CANON_ADVANCED)
    runtime = runtime_of(entry)
    menu = await open_init(hass, entry)
    active = {"on": True}
    patch_everywhere(
        monkeypatch,
        "all_errors",
        lambda options: {"call_off": NOT_BELOW} if active["on"] else {},
    )
    result = await save(hass, menu)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "advanced_call"
    assert result["errors"] == {"call_off": NOT_BELOW}
    assert dict(entry.options) == CANON_ADVANCED
    active["on"] = False
    done = await send(manager_of(hass), result, {})
    assert done["type"] is FlowResultType.MENU
    assert done["step_id"] == "advanced"
    assert runtime_of(entry) is runtime


async def test_save_never_opens_a_step_the_menus_do_not_offer_at_the_simple_level(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A problem in a hidden advanced value opens General, which says so."""
    entry = await set_up(hass, CANON)
    menu = await open_init(hass, entry)
    patch_everywhere(monkeypatch, "all_errors", lambda options: {"call_off": NOT_BELOW})
    result = await save(hass, menu)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "general"
    assert result["errors"] == {LEVEL: OptionError.HIDDEN_CONFLICT.value}
    assert dict(entry.options) == CANON


async def test_save_shows_general_when_first_problem_names_a_hidden_step(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Plan §8.3, read literally: ``first_problem`` patched to an advanced step at the simple
    level never opens that step."""
    entry = await set_up(hass, CANON)
    menu = await open_init(hass, entry)
    patch_everywhere(
        monkeypatch,
        "first_problem",
        lambda options: (options_module.Step.ADVANCED_CALL, {"call_off": NOT_BELOW}),
    )
    result = await save(hass, menu)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "general"
    assert result["errors"] == {LEVEL: OptionError.HIDDEN_CONFLICT.value}
    assert dict(entry.options) == CANON


async def test_save_remaps_an_end_error_onto_the_cold_zones_shortfall(
    hass: HomeAssistant,
) -> None:
    """The end of the requests is hidden at the simple level: a shortfall that is not above it is
    refused on the cold section, with the end's value as the number the text names."""
    stored = {**CANON, "zone": {"wait_on_k": 0.4, "reached_k": 0.2, "partial_on_k": 0.6}}
    entry = await set_up(hass, stored)
    menu = await open_init(hass, entry)
    flow = manager_of(hass)._progress[menu["flow_id"]]
    flow._options = {**flow._options, "zone": {**flow._options["zone"], "wait_on_k": 0.2}}
    result = await save(hass, menu)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "when"
    assert result["errors"] == {"cold": NOT_ABOVE}
    assert result["description_placeholders"]["low"] == "0.2 °C"
    assert dict(entry.options) == stored


async def test_save_names_the_end_itself_at_the_advanced_level(hass: HomeAssistant) -> None:
    stored = {**CANON_ADVANCED, "zone": {"wait_on_k": 0.4, "reached_k": 0.2, "partial_on_k": 0.6}}
    entry = await set_up(hass, stored)
    menu = await open_init(hass, entry)
    flow = manager_of(hass)._progress[menu["flow_id"]]
    flow._options = {**flow._options, "zone": {**flow._options["zone"], "wait_on_k": 0.2}}
    result = await save(hass, menu)
    assert result["step_id"] == "when"
    assert result["errors"] == {"reached": NOT_BELOW}
    assert dict(entry.options) == stored


async def test_save_with_a_hidden_clash_no_shown_form_can_fix_shows_general(
    hass: HomeAssistant,
) -> None:
    stored = {**CANON, "zone": {"wait_on_k": 0.7, "reached_k": 0.2, "partial_on_k": 0.4}}
    entry = await set_up(hass, stored)
    menu = await open_init(hass, entry)
    flow = manager_of(hass)._progress[menu["flow_id"]]
    flow._options = {**flow._options, "zone": {**flow._options["zone"], "partial_on_k": 0.2}}
    result = await save(hass, menu)
    assert result["step_id"] == "general"
    assert result["errors"] == {LEVEL: OptionError.HIDDEN_CONFLICT.value}
    assert dict(entry.options) == stored


# --- wrong answers --------------------------------------------------------------------------------


async def open_part(hass: HomeAssistant, entry: MockConfigEntry, option: str) -> tuple[Any, Any]:
    """The flow's menu and the form of a part (an advanced part through the sub-menu)."""
    menu = await open_init(hass, entry)
    if option in ADVANCED_PARTS:
        sub = await pick(manager_of(hass), menu, "advanced")
        return sub, await pick(manager_of(hass), sub, option)
    return menu, await pick(manager_of(hass), menu, option)


@pytest.mark.parametrize(
    ("level", "option", "answers", "errors"),
    [case[1:] for case in ERROR_CASES],
    ids=[case[0] for case in ERROR_CASES],
)
async def test_a_wrong_answer_shows_the_step_again_and_changes_nothing(
    hass: HomeAssistant, level: str, option: str, answers: dict[str, Any], errors: dict[str, str]
) -> None:
    entry = await set_up(hass, {"level": level, "alone": []})
    runtime = runtime_of(entry)
    _, form = await open_part(hass, entry, option)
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
    # the refusal changed nothing: the entry, the runtime, what a new menu says
    manager_of(hass).async_abort(again["flow_id"])
    assert dict(entry.options) == {"level": level, "alone": []}
    assert runtime_of(entry) is runtime
    back = await open_init(hass, entry)
    assert state_of(back) == unchanged_text()


async def test_a_wait_above_a_lower_grade_is_refused_on_its_field_and_changes_nothing(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Negative: the default grade (2 K, D-35) is the wait's own top, so no form answer exceeds
    it; ``defaults()`` patched (after the setup) to the draft's 1 K grade, 1.05 K is refused on
    the field and 1 K is taken."""
    entry = await set_up(hass, CANON)
    runtime = runtime_of(entry)
    patched = {
        Group.ZONE: replace(ZoneParams(), level2_shortfall_k=1.0, level3_shortfall_k=2.0),
        Group.HOUSE: HouseParams(),
        Group.HEAT: HeatParams(),
    }
    monkeypatch.setattr(options_module, "defaults", lambda: dict(patched))
    _, form = await open_part(hass, entry, "when")
    again = await send(manager_of(hass), form, {"wait_on_k": 1.05})
    assert again["type"] is FlowResultType.FORM
    assert again["step_id"] == "when"
    assert again["errors"] == {"cold": OptionError.WAIT_ABOVE_GRADE.value}
    assert again["description_placeholders"]["high"] == "1 °C"
    accepted = await send(manager_of(hass), again, {"wait_on_k": 1.0})
    assert accepted["type"] is FlowResultType.MENU
    manager_of(hass).async_abort(accepted["flow_id"])
    assert dict(entry.options) == CANON
    assert runtime_of(entry) is runtime


async def test_a_refused_part_marks_nothing_changed_and_a_later_save_is_a_no_op(
    hass: HomeAssistant,
) -> None:
    entry = await set_up(hass, CANON_ADVANCED)
    runtime = runtime_of(entry)
    sub, form = await open_part(hass, entry, "advanced_requests")
    again = await send(manager_of(hass), form, {"power_off_w": 2000})
    assert again["errors"] == {"power": OptionError.POWER_OFF_WITHOUT_ON.value}
    sub = await send(manager_of(hass), again, {})  # the corrected (empty) answer
    assert sub["step_id"] == "advanced"
    assert state_of(sub) == unchanged_text()
    await save_from(hass, sub)
    await hass.async_block_till_done()
    assert dict(entry.options) == CANON_ADVANCED
    assert runtime_of(entry) is runtime


async def test_a_corrected_answer_goes_back_to_the_menu_it_came_from(hass: HomeAssistant) -> None:
    entry = await set_up(hass, CANON_ADVANCED)
    menu, form = await open_part(hass, entry, "advanced_call")
    again = await send(manager_of(hass), form, {"call_on": 2.0, "call_off": 2.0})
    assert again["errors"] == {"call_off": NOT_BELOW}
    done = await send(manager_of(hass), again, {"call_on": 2.0, "call_off": 1.5})
    assert done["type"] is FlowResultType.MENU
    assert done["step_id"] == "advanced"
    assert done["flow_id"] == menu["flow_id"]


async def test_a_number_beyond_its_selectors_limit_is_refused_by_home_assistant(
    hass: HomeAssistant,
) -> None:
    """On the votes page (no section) the selector carries its range: Home Assistant's own message
    (English), not the plugin's: ``InvalidData``, the flow is still at that step and nothing is
    changed."""
    entry = await set_up(hass, CANON_ADVANCED)
    _, form = await open_part(hass, entry, "advanced_call")
    for bad in (1e9, -1e9, math.inf, -math.inf):
        with pytest.raises(InvalidData):
            await send(manager_of(hass), form, {"call_on": bad})
        assert manager_of(hass).async_get(form["flow_id"])["step_id"] == "advanced_call"
    assert dict(entry.options) == CANON_ADVANCED


@pytest.mark.parametrize("bad", [1e9, -1e9, math.inf, -math.inf], ids=repr)
async def test_a_number_beyond_its_range_inside_a_section_is_refused_by_the_plugin(
    hass: HomeAssistant, bad: float
) -> None:
    """Inside a section the selector has no range: the plugin's own error, on the section."""
    entry = await set_up(hass, CANON)
    _, form = await open_part(hass, entry, "when")
    again = await send(manager_of(hass), form, {"wait_min": bad})
    assert again["errors"] == {"cold": OptionError.OUT_OF_RANGE.value}
    assert dict(entry.options) == CANON


@pytest.mark.parametrize("bad", ["x", None, [], {}], ids=repr)
async def test_a_value_of_the_wrong_type_is_refused_by_the_form(
    hass: HomeAssistant, bad: Any
) -> None:
    entry = await set_up(hass, CANON)
    _, form = await open_part(hass, entry, "when")
    with pytest.raises(InvalidData):
        await send(manager_of(hass), form, {"wait_min": bad})
    assert manager_of(hass).async_get(form["flow_id"])["step_id"] == "when"
    assert dict(entry.options) == CANON


# --- the flow's class -----------------------------------------------------------------------------


def test_the_flow_is_a_plain_options_flow_that_never_reloads_the_entry() -> None:
    assert issubclass(FineGrainedDemandOptionsFlow, OptionsFlow)
    assert not issubclass(FineGrainedDemandOptionsFlow, OptionsFlowWithReload)


def test_the_config_flow_hands_out_the_options_flow() -> None:
    entry = MockConfigEntry(domain=DOMAIN, data={})
    flow = FineGrainedDemandConfigFlow.async_get_options_flow(entry)
    assert isinstance(flow, FineGrainedDemandOptionsFlow)


async def test_the_plugin_has_one_update_listener_and_a_save_adds_none(
    hass: HomeAssistant,
) -> None:
    """The saved options reach the running plugin through the listener, not through a reload."""
    entry = await set_up(hass, CANON)
    assert len(entry.update_listeners) == 1
    menu = await confirm(
        hass, await open_init(hass, entry), "when", {"wait_min": wait_shown_plus_one()}
    )
    await save(hass, menu)
    await hass.async_block_till_done()
    assert len(entry.update_listeners) == 1
    assert entry.state is ConfigEntryState.LOADED


# --- the menu's checks follow the language --------------------------------------------------------


async def test_the_menus_checks_say_what_vt_looks_like_now(hass: HomeAssistant) -> None:
    vt_house(hass, ZONES, count="1", power="0")
    entry = await set_up(hass, CANON)
    menu = await open_init(hass, entry)
    lines = menu["description_placeholders"]["checks"].splitlines()
    assert lines[0] == check_lines(("vt_found", {}))
    assert check_lines(("zones_counted", {"counted": "2", "total": "3"})) in lines


# --- a save while the plugin decides (control plan, item 5) ---------------------------------------


def lines_of(menu: Any) -> list[str]:
    """The menu's check lines."""
    checks: str = menu["description_placeholders"]["checks"]
    return checks.splitlines()


def has_line(menu: Any, code: str) -> bool:
    return check_lines((code, {})) in lines_of(menu)


def decider_lines(menu: Any) -> list[str]:
    """The codes of the decider lines the menu shows."""
    return [
        code
        for code in ("decider_ready", "decider_unsupported", "decider_taken", "decider_waiting")
        if has_line(menu, code)
    ]


def boiler_lines(menu: Any) -> list[str]:
    """The codes of the lines about VT's boiler commands the menu shows."""
    return [
        code
        for code in ("boiler_found", "boiler_not_configured", "boiler_command_missing")
        if has_line(menu, code)
    ]


def view_in(state: ControlState) -> ControlView:
    """A view of VT's control that is in ``state``, built from what the state is defined by."""
    asked = VtAsk(thresholds=True, boiler_on=False, answer=True, at=0.0)
    views = {
        ControlState.ACTIVE: ControlView(DeciderStatus.REGISTERED, None, asked, True, False, False),
        ControlState.UNSUPPORTED: ControlView(
            DeciderStatus.UNSUPPORTED, None, None, None, False, False
        ),
        ControlState.TAKEN: ControlView(
            DeciderStatus.TAKEN, "other_plugin.Decider", None, None, False, False
        ),
        ControlState.WAITING: ControlView(DeciderStatus.WAITING, None, None, None, False, False),
        ControlState.NOT_CONFIGURED: ControlView(
            DeciderStatus.REGISTERED, None, None, False, False, False
        ),
    }
    view = views[state]
    assert view.state is state
    return view


async def registered_house(
    hass: HomeAssistant, options: Any = CANON
) -> tuple[MockConfigEntry, RecordingApi]:
    """VT with its decider side, a house the plugin counts, and the plugin set up in it: its
    decider is registered and VT has asked."""
    api = decider_api(hass, RecordingApi)
    vt_house(hass)
    entry = await set_up(hass, options)
    await hass.async_block_till_done()
    return entry, api


async def test_a_save_applies_at_once_and_leaves_vts_registration_and_the_boiler_alone(
    hass: HomeAssistant,
) -> None:
    entry, api = await registered_house(hass)
    runtime = runtime_of(entry)
    assert runtime.control.status is DeciderStatus.REGISTERED
    registered = api.get_central_boiler_decider()
    assert registered is not None
    api.calls.clear()
    commands = list(api.boiler.commands)
    trace = list(api.boiler.trace)
    menu = await confirm(
        hass, await open_init(hass, entry), "when", {"wait_min": wait_shown_plus_one()}
    )
    result = await save(hass, menu)
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert runtime_of(entry) is runtime
    assert runtime.settings.zone.wait_s == pytest.approx(wait_stored_plus_one())
    # VT's side is as it was: the same decider, no registration, nothing sent to the boiler
    assert api.get_central_boiler_decider() is registered
    assert "register" not in api.calls
    assert api.boiler.commands == commands
    assert api.boiler.trace == trace
    assert runtime.control.status is DeciderStatus.REGISTERED


async def test_a_save_in_mid_burn_does_not_switch_the_boiler_off_by_itself(
    hass: HomeAssistant,
) -> None:
    """The boiler burns; a save that changes nothing the plugin judges with makes VT send no
    command: the save itself never switches the boiler off."""
    entry, api = await registered_house(hass)
    api.boiler.is_on = True
    api.boiler.trace.append(True)
    commands = list(api.boiler.commands)
    menu = await confirm(hass, await open_init(hass, entry), "general", {LEVEL: "advanced"})
    await save(hass, menu)
    await hass.async_block_till_done()
    assert api.boiler.commands == commands
    assert api.boiler.burning is True


async def test_a_save_when_vt_cannot_ask_the_plugin_is_saved_and_applied_all_the_same(
    hass: HomeAssistant,
) -> None:
    """An API with no decider side: the plugin cannot decide; the options are saved, applied, and
    nothing is raised."""
    store_api(hass, FakeApi())
    vt_house(hass)
    entry = await set_up(hass, CANON)
    runtime = runtime_of(entry)
    assert runtime.control.status is DeciderStatus.UNSUPPORTED
    menu = await confirm(
        hass, await open_init(hass, entry), "when", {"wait_min": wait_shown_plus_one()}
    )
    result = await save(hass, menu)
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options["zone"] == {"wait_s": pytest.approx(wait_stored_plus_one())}
    assert runtime_of(entry) is runtime
    assert runtime.settings.zone.wait_s == pytest.approx(wait_stored_plus_one())
    assert entry.state is ConfigEntryState.LOADED


# --- the older build's options (control plan §7.4) ------------------------------------------------

OLDER_CALL_ON = HouseParams().call_on + 0.5
OLDER_BUILD: dict[str, Any] = {
    **CANON_ADVANCED,
    "boiler_entity_id": "switch.test_old_pick",
    "house": {"start_delay_s": 60.0, "call_on": OLDER_CALL_ON},
    "zone": {"settle_max_s": 600.0},
}
"""Stored by the build that had a boiler pick, a start delay and a settling maximum."""


async def test_options_of_the_older_build_open_without_a_problem_and_a_save_drops_what_is_gone(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.WARNING, logger=LOGGER):
        entry = await set_up(hass, OLDER_BUILD)
    assert settings_warnings(caplog) == []
    runtime = runtime_of(entry)
    assert runtime.settings == Settings(house=replace(HouseParams(), call_on=OLDER_CALL_ON))
    menu = await open_init(hass, entry)
    assert state_of(menu) == unchanged_text()  # no "replaced" line: the owner did nothing wrong
    sub = await pick(manager_of(hass), menu, "advanced")
    call = await pick(manager_of(hass), sub, "advanced_call")
    assert not {"start_delay_min", "settle_max_min"} & set(fields(call))
    assert default_of(call, "call_on") == pytest.approx(OLDER_CALL_ON)
    sub = await send(manager_of(hass), call, {})
    menu = await pick(manager_of(hass), sub, "back")
    with count_starts() as started:
        await save(hass, menu)
        await hass.async_block_till_done()
    assert entry.options == {**CANON_ADVANCED, "house": {"call_on": OLDER_CALL_ON}}
    assert started == []
    assert runtime_of(entry) is runtime


async def test_an_older_stored_value_of_the_wrong_kind_is_dropped_all_the_same(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    options = {
        **CANON,
        "boiler_entity_id": 5,
        "house": {"start_delay_s": math.nan},
        "zone": {"settle_max_s": [1]},
    }
    with caplog.at_level(logging.WARNING, logger=LOGGER):
        entry = await set_up(hass, options)
    assert settings_warnings(caplog) == []
    assert runtime_of(entry).settings == Settings()
    menu = await open_init(hass, entry)
    assert state_of(menu) == unchanged_text()
    await save(hass, menu)
    await hass.async_block_till_done()
    assert entry.options == CANON


# --- the menu's lines about VT and the plugin's control -------------------------------------------


async def test_the_options_menu_says_the_decider_is_ready_when_vt_asks(
    hass: HomeAssistant,
) -> None:
    entry, _api = await registered_house(hass)
    assert runtime_of(entry).control.state is ControlState.ACTIVE
    menu = await open_init(hass, entry)
    assert menu["description_placeholders"]["checks"] == check_lines(
        ("vt_found", {}),
        ("boiler_found", {}),
        ("decider_ready", {}),
        ("thresholds_set", {"count": "1", "power": "0"}),
        ("zones_counted", {"counted": "2", "total": "3"}),
    )


async def test_the_options_menu_says_so_when_vt_cannot_ask_the_plugin(hass: HomeAssistant) -> None:
    store_api(hass, FakeApi())
    vt_house(hass)
    entry = await set_up(hass, CANON)
    menu = await open_init(hass, entry)
    assert decider_lines(menu) == ["decider_unsupported"]
    assert boiler_lines(menu) == ["boiler_found"]  # the commands are there; the decider is not


async def test_the_options_menu_says_so_when_another_plugin_holds_the_place(
    hass: HomeAssistant,
) -> None:
    api = decider_api(hass)
    api.register_central_boiler_decider(OtherDecider())
    vt_house(hass)
    entry = await set_up(hass, CANON)
    assert runtime_of(entry).control.status is DeciderStatus.TAKEN
    assert decider_lines(await open_init(hass, entry)) == ["decider_taken"]


@pytest.mark.parametrize(
    ("state", "expected"),
    [
        (ControlState.ACTIVE, ["decider_ready"]),
        (ControlState.UNSUPPORTED, ["decider_unsupported"]),
        (ControlState.TAKEN, ["decider_taken"]),
        (ControlState.WAITING, ["decider_waiting"]),
        (ControlState.NOT_CONFIGURED, []),
    ],
    ids=lambda value: str(getattr(value, "value", value)),
)
async def test_every_control_state_has_its_one_line_in_the_options(
    hass: HomeAssistant, state: ControlState, expected: list[str]
) -> None:
    vt_house(hass)
    entry = await set_up(hass, CANON)
    with patch.object(FgdRuntime, "control", new_callable=PropertyMock) as control:
        control.return_value = view_in(state)
        menu = await open_init(hass, entry)
    assert decider_lines(menu) == expected


async def test_a_boiler_vt_does_not_work_with_is_the_boiler_line_not_a_decider_line(
    hass: HomeAssistant,
) -> None:
    """``not_configured`` (VT does not ask, or cannot switch the boiler): the cautious boiler line
    replaces "found", and the plugin's state has no line of its own."""
    vt_house(hass)
    entry = await set_up(hass, CANON)
    with patch.object(FgdRuntime, "control", new_callable=PropertyMock) as control:
        control.return_value = view_in(ControlState.NOT_CONFIGURED)
        menu = await open_init(hass, entry)
    assert boiler_lines(menu) == ["boiler_not_configured"]
    assert decider_lines(menu) == []


async def test_a_control_state_that_cannot_be_read_leaves_its_line_out_and_does_not_crash(
    hass: HomeAssistant,
) -> None:
    vt_house(hass)
    entry = await set_up(hass, CANON)
    with patch.object(FgdRuntime, "control", new_callable=PropertyMock) as control:
        control.side_effect = RuntimeError("unreadable")
        menu = await open_init(hass, entry)
    assert decider_lines(menu) == []
    assert lines_of(menu)[0] == check_lines(("vt_found", {}))
    assert menu["menu_options"] == [*SIMPLE_MENU, "save"]


@pytest.mark.parametrize(
    ("infos", "expected"),
    [
        (central_infos(), ["boiler_found"]),
        (central_infos(activate=None, deactivate=None), ["boiler_not_configured"]),
        (central_infos(activate=ABSENT, deactivate=ABSENT, unrelated=1), []),
        (central_infos(deactivate=None), ["boiler_command_missing"]),
        (central_infos(activate=""), ["boiler_command_missing"]),
        (central_infos(activate=ABSENT), ["boiler_command_missing"]),
        (central_infos(activate=5), []),
        (central_infos(deactivate=["x"]), []),
    ],
    ids=["both", "none", "no-keys", "no-off", "empty-on", "absent-on", "number-on", "list-off"],
)
async def test_the_boiler_line_follows_the_commands_vt_has_and_says_nothing_when_unsure(
    hass: HomeAssistant, infos: dict[str, Any], expected: list[str]
) -> None:
    vt_house(hass, infos=infos)
    entry = await set_up(hass, CANON)
    menu = await open_init(hass, entry)
    assert boiler_lines(menu) == expected
    assert lines_of(menu)[0] == check_lines(("vt_found", {}))
