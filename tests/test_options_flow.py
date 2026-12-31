"""The options flow: a menu of Home and Zones, then "Save and finish". A save applies at once,
without a reload.

Written from the plan, not from the code. What is checked is what the user is told (the step, the
menu's state, the error), what is stored in the entry and what the running plugin then judges with;
texts are read from the translations file, never copied. Every default is read from the core.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
from unittest.mock import patch

import pytest
from homeassistant.config_entries import ConfigEntries, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.util.unit_system import US_CUSTOMARY_SYSTEM
from pytest_homeassistant.common import MockConfigEntry

from custom_components.vtherm_zone_boiler_demand.const import DOMAIN
from custom_components.vtherm_zone_boiler_demand.core.params import HouseParams, Way
from custom_components.vtherm_zone_boiler_demand.runtime import ZbdRuntime
from tests.flows import (
    default_of,
    error_codes,
    main_label,
    pick,
    selector_text,
    send,
    suggested_of,
    vt_house,
)
from tests.vt_fakes import reset_vtherm_api_class

LOGGER = "custom_components.vtherm_zone_boiler_demand"
SETTINGS_WARNING = "Some settings could not be used and are back at their defaults"
PUMP = "switch.pump"
MENU = ["home", "zones", "save"]


@pytest.fixture(autouse=True)
def _fresh_vt_api_class() -> Any:
    reset_vtherm_api_class()
    yield
    reset_vtherm_api_class()


TOGETHER = {"way": "percent", "start_by": "together"}
HELPS = {"way": "percent", "start_by": "helps"}


def alone_from(watts: object) -> dict[str, Any]:
    """A zone by power that also calls alone from ``watts``."""
    return {"way": "percent", "start_by": "alone_from", "own_w": watts}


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


def runtime_of(entry: MockConfigEntry) -> ZbdRuntime:
    runtime = entry.runtime_data
    assert isinstance(runtime, ZbdRuntime)
    return runtime


async def open_init(hass: HomeAssistant, entry: MockConfigEntry) -> Any:
    menu = await manager_of(hass).async_init(entry.entry_id)
    assert menu["type"] is FlowResultType.MENU
    assert menu["step_id"] == "init"
    return menu


async def home(hass: HomeAssistant, menu: Any, **answers: Any) -> Any:
    form = await pick(manager_of(hass), menu, "home")
    return await send(manager_of(hass), form, answers)


async def open_zone(hass: HomeAssistant, menu: Any, uid: str) -> Any:
    zones = await pick(manager_of(hass), menu, "zones")
    return await send(manager_of(hass), zones, {"zone": uid})


async def set_zone(hass: HomeAssistant, menu: Any, uid: str, **answers: Any) -> Any:
    zones = await send(manager_of(hass), await open_zone(hass, menu, uid), answers)
    assert zones["step_id"] == "zones", zones
    return await send(manager_of(hass), zones, {})


async def save(hass: HomeAssistant, menu: Any) -> Any:
    result = await pick(manager_of(hass), menu, "save")
    await hass.async_block_till_done()
    return result


def state_of(menu: Any) -> str:
    state: str = menu["description_placeholders"]["state"]
    return state


@contextmanager
def count_starts() -> Iterator[list[ZbdRuntime]]:
    """The runtimes started while it is open (a reload starts one)."""
    started: list[ZbdRuntime] = []
    original = ZbdRuntime.async_start

    async def counting(self: ZbdRuntime) -> None:
        started.append(self)
        await original(self)

    with patch.object(ZbdRuntime, "async_start", counting):
        yield started


def settings_warnings(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [
        r.getMessage()
        for r in caplog.records
        if r.name.startswith(LOGGER) and r.levelno == logging.WARNING
        if SETTINGS_WARNING in r.getMessage()
    ]


# --- the menu and the save ------------------------------------------------------------------------


async def test_the_menu_is_home_zones_and_save(hass: HomeAssistant) -> None:
    vt_house(hass)
    menu = await open_init(hass, await set_up(hass, {}))
    assert menu["menu_options"] == MENU
    assert state_of(menu) == selector_text("menu_state", "unchanged")


async def test_a_changed_part_is_named_in_the_menus_state(hass: HomeAssistant) -> None:
    vt_house(hass)
    menu = await open_init(hass, await set_up(hass, {}))
    menu = await home(hass, menu, lasts_min=2)
    assert state_of(menu).startswith(selector_text("menu_state", "changed"))
    assert main_label("options", "home") in state_of(menu)
    assert main_label("options", "zones") not in state_of(menu)
    menu = await set_zone(hass, menu, "za", **TOGETHER)
    assert main_label("options", "zones") in state_of(menu)


async def test_saving_with_nothing_changed_keeps_the_options_and_does_not_restart(
    hass: HomeAssistant,
) -> None:
    vt_house(hass)
    options = {"house": {"limit_k": 0.3}, "zones": {"za": {"way": "temperature"}}}
    entry = await set_up(hass, options)
    runtime = runtime_of(entry)
    with count_starts() as started:
        result = await save(hass, await open_init(hass, entry))
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == options
    assert runtime_of(entry) is runtime
    assert started == []


async def test_a_change_applies_at_once_without_a_reload(hass: HomeAssistant) -> None:
    vt_house(hass)
    entry = await set_up(hass, {})
    first = runtime_of(entry)
    menu = await home(hass, await open_init(hass, entry), limit_k=0.3)
    menu = await set_zone(hass, menu, "za", **HELPS, keep="never")
    with count_starts() as started, patch.object(ConfigEntries, "async_schedule_reload") as sched:
        await save(hass, menu)
    assert entry.options == {
        "house": {"limit_k": pytest.approx(0.3)},
        "zones": {"za": {**HELPS, "keep": "never"}},
    }
    assert started == []
    sched.assert_not_called()
    assert runtime_of(entry) is first
    assert first.settings.house.limit_k == pytest.approx(0.3)
    assert first.settings.zone_of("za").way is Way.PERCENT
    assert first.settings.zone_of("za").may_call is False


async def test_a_hysteresis_saved_is_stored_and_judged_with_at_once(hass: HomeAssistant) -> None:
    vt_house(hass)
    entry = await set_up(hass, {})
    assert runtime_of(entry).settings.house.hysteresis_w == HouseParams().hysteresis_w
    for watts in (0, 120):
        menu = await home(hass, await open_init(hass, entry), hysteresis_w=watts)
        assert main_label("options", "home") in state_of(menu)
        await save(hass, menu)
        assert entry.options == {"house": {"hysteresis_w": watts}}
        assert runtime_of(entry).settings.house == HouseParams(hysteresis_w=watts)
    default = HouseParams().hysteresis_w
    await save(hass, await home(hass, await open_init(hass, entry), hysteresis_w=default))
    assert entry.options == {}  # the default is followed, not stored
    assert runtime_of(entry).settings.house == HouseParams()


async def test_the_options_can_be_saved_with_a_zone_without_a_way(hass: HomeAssistant) -> None:
    vt_house(hass)
    entry = await set_up(hass, {})
    menu = await set_zone(hass, await open_init(hass, entry), "za", way="temperature")
    result = await save(hass, menu)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {"zones": {"za": {"way": "temperature"}}}


async def test_saving_a_zone_leaves_a_zone_vt_no_longer_counts(hass: HomeAssistant) -> None:
    vt_house(hass)
    gone = alone_from(500)
    entry = await set_up(hass, {"zones": {"gone": gone, "zc": {"way": "temperature"}}})
    menu = await set_zone(hass, await open_init(hass, entry), "za", way="temperature")
    await save(hass, menu)
    assert entry.options["zones"] == {
        "gone": gone,
        "zc": {"way": "temperature"},
        "za": {"way": "temperature"},
    }


async def test_closing_the_flow_saves_nothing(hass: HomeAssistant) -> None:
    vt_house(hass)
    entry = await set_up(hass, {})
    menu = await home(hass, await open_init(hass, entry), limit_k=0.3)
    manager_of(hass).async_abort(menu["flow_id"])
    await hass.async_block_till_done()
    assert dict(entry.options) == {}
    assert state_of(await open_init(hass, entry)) == selector_text("menu_state", "unchanged")


async def test_the_stored_values_are_shown_in_the_unit_of_home_assistant(
    hass: HomeAssistant,
) -> None:
    vt_house(hass)
    hass.config.units = US_CUSTOMARY_SYSTEM
    entry = await set_up(
        hass, {"house": {"limit_k": 0.2}, "zones": {"za": {"way": "temperature", "own_k": 0.5}}}
    )
    menu = await open_init(hass, entry)
    form = await pick(manager_of(hass), menu, "home")
    assert default_of(form, "limit_k") == 0.36
    menu = await send(manager_of(hass), form, {})
    form = await open_zone(hass, menu, "za")
    assert default_of(form, "own_k") == 0.9
    assert default_of(form, "limit_by") == "value"
    assert default_of(form, "way") == "temperature"
    zones = await send(manager_of(hass), form, {"way": "temperature", "limit_by": "value"})
    await save(hass, await send(manager_of(hass), zones, {}))
    assert entry.options["house"] == {"limit_k": 0.2}
    assert entry.options["zones"]["za"] == {"way": "temperature", "own_k": 0.5}


async def test_a_power_changed_in_vt_refuses_nothing_at_the_final_save(
    hass: HomeAssistant,
) -> None:
    vt_house(hass)
    entry = await set_up(hass, {})
    menu = await set_zone(hass, await open_init(hass, entry), "za", **alone_from(900))
    za = hass.config_entries.async_get_entry("za")
    assert za is not None
    hass.config_entries.async_update_entry(
        za, data={**za.data, "device_power": 500, "power_unit": "W"}
    )
    result = await save(hass, menu)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {"zones": {"za": alone_from(900)}}


async def test_a_zone_that_becomes_a_helper_loses_its_watts(hass: HomeAssistant) -> None:
    vt_house(hass)
    entry = await set_up(hass, {"zones": {"za": alone_from(300)}})
    assert runtime_of(entry).settings.zone_of("za").own == 300
    menu = await set_zone(hass, await open_init(hass, entry), "za", start_by="helps")
    await save(hass, menu)
    assert entry.options == {"zones": {"za": HELPS}}
    zone = runtime_of(entry).settings.zone_of("za")
    assert (zone.own, zone.may_call) == (None, False)


# --- the options of an earlier version ------------------------------------------------------------


@pytest.mark.parametrize("value", [0.15, 0.4, 7, "x", None, [0.2]], ids=repr)
@pytest.mark.parametrize("name", ["limit_pct", "end_pct"])
async def test_the_homes_former_settings_by_per_cent_are_skipped_and_go_at_the_next_save(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture, name: str, value: Any
) -> None:
    """A name the plugin no longer knows, whatever it holds: nothing is logged or named in the
    menu, every other setting stands, and the next save drops it."""
    vt_house(hass)
    zones = {"za": alone_from(300), "zb": TOGETHER}
    with caplog.at_level(logging.WARNING, logger=LOGGER):
        entry = await set_up(hass, {"house": {name: value, "limit_k": 0.3}, "zones": zones})
    assert settings_warnings(caplog) == []
    settings = runtime_of(entry).settings
    assert settings.house == HouseParams(limit_k=0.3)
    assert settings.zone_of("za").own == 300
    assert settings.zone_of("zb").own is None
    menu = await open_init(hass, entry)
    assert state_of(menu) == selector_text("menu_state", "unchanged")
    result = await save(hass, menu)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {"house": {"limit_k": 0.3}, "zones": zones}
    assert runtime_of(entry).settings == settings


@pytest.mark.parametrize(
    ("record", "may_call"),
    [
        ({"way": "percent"}, True),
        ({"way": "percent", "own_pct": 0.3}, True),
        ({"way": "percent", "may_call": False, "own_pct": 0.3}, False),
        ({"way": "percent", "may_call": False, "keep": "never"}, False),
    ],
    ids=["plain", "own-per-cent", "may-not-call", "never-keep"],
)
async def test_a_record_by_power_of_an_earlier_version_is_read_by_what_it_said(
    hass: HomeAssistant,
    caplog: pytest.LogCaptureFixture,
    record: dict[str, Any],
    may_call: bool,
) -> None:
    """No migration and no word: the old per cent is an unknown name and no watts are made of it."""
    vt_house(hass)
    with caplog.at_level(logging.WARNING, logger=LOGGER):
        entry = await set_up(hass, {"zones": {"za": record}})
    assert settings_warnings(caplog) == []
    zone = runtime_of(entry).settings.zone_of("za")
    assert (zone.way, zone.may_call, zone.own) == (Way.PERCENT, may_call, None)
    assert state_of(await open_init(hass, entry)) == selector_text("menu_state", "unchanged")


async def test_the_options_of_beta_2_leave_the_defaults_and_no_way_chosen(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    """The update from 0.1.0-beta.2: its zones' settings and the home's call are names the plugin
    no longer knows. Nothing is logged, no zone has a way (the repair asks for it), the overrun
    stands; a way by power chosen then works as on a new entry."""
    vt_house(hass)
    old = {
        "level": "advanced",
        "alone": ["za"],
        "joining": ["zb"],
        "zone": {"wait_on_k": 0.4, "wait_s": 600.0, "persist_s": 60.0},
        "house": {"call_on": 1.5, "call_off": 0.5, "persist_s": 60.0},
        "heat": {"overrun_s": 600.0},
    }
    with caplog.at_level(logging.WARNING, logger=LOGGER):
        entry = await set_up(hass, old)
    assert settings_warnings(caplog) == []
    settings = runtime_of(entry).settings
    assert settings.house == HouseParams()
    assert settings.heat.overrun_s == 600.0
    assert settings.zone_of("za").way is None
    assert settings.zone_of("zb").way is None
    menu = await open_init(hass, entry)
    assert state_of(menu) == selector_text("menu_state", "unchanged")
    menu = await set_zone(hass, menu, "za", **alone_from(300))
    result = await save(hass, menu)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert "house" not in entry.options
    assert entry.options["heat"] == {"overrun_s": 600.0}
    assert entry.options["zones"] == {"za": alone_from(300)}
    assert runtime_of(entry).settings.zone_of("za").own == 300


# --- stored options the core refuses --------------------------------------------------------------


@pytest.mark.parametrize(
    ("options", "named", "page"),
    [
        ({"house": {"limit_k": "x"}}, "house.limit_k", "home"),
        ({"house": {"hysteresis_w": "x"}}, "house.hysteresis_w", "home"),
        ({"house": {"hysteresis_w": -1}}, "house.hysteresis_w", "home"),
        ({"house": {"hysteresis_w": float("nan")}}, "house.hysteresis_w", "home"),
        ({"house": {"hysteresis_w": 5001}}, "house.hysteresis_w", "home"),
        ({"house": {"hysteresis_w": True}}, "house.hysteresis_w", "home"),
        ({"zones": {"za": {"way": "temperature", "own_k": 9}}}, "zones.za.own_k", "zones"),
        ({"zones": {"za": alone_from("x")}}, "zones.za.own_w", "zones"),
        ({"zones": {"za": alone_from(0)}}, "zones.za.own_w", "zones"),
        (
            {"zones": {"za": {"way": "percent", "start_by": "alone_from"}}},
            "zones.za.own_w",
            "zones",
        ),
        (
            {"zones": {"za": {"way": "percent", "start_by": "sometimes"}}},
            "zones.za.start_by",
            "zones",
        ),
        ({"zones": []}, "zones", "zones"),
    ],
)
async def test_a_wrong_stored_value_is_logged_named_in_the_menu_and_saved_clean(
    hass: HomeAssistant,
    caplog: pytest.LogCaptureFixture,
    options: dict[str, Any],
    named: str,
    page: str,
) -> None:
    vt_house(hass)
    with caplog.at_level(logging.WARNING, logger=LOGGER):
        entry = await set_up(hass, options)
    warnings = settings_warnings(caplog)
    assert len(warnings) == 1
    assert named in warnings[0]
    menu = await open_init(hass, entry)
    state = state_of(menu)
    assert state.startswith(selector_text("menu_state", "replaced"))
    assert main_label("options", page) in state
    await save(hass, menu)
    assert entry.options != options
    assert runtime_of(entry).settings.house == HouseParams()


async def test_an_unknown_stored_name_is_ignored_without_a_word(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    vt_house(hass)
    old = {"level": "advanced", "alone": ["za"], "zone": {"wait_on_k": 0.4}, "joining": ["za"]}
    with caplog.at_level(logging.WARNING, logger=LOGGER):
        entry = await set_up(hass, old)
    assert settings_warnings(caplog) == []
    menu = await open_init(hass, entry)
    assert state_of(menu) == selector_text("menu_state", "unchanged")


# --- keys that are not the forms' -----------------------------------------------------------------


async def test_a_key_written_while_the_flow_is_open_is_kept(hass: HomeAssistant) -> None:
    vt_house(hass)
    entry = await set_up(hass, {"later_key": "x"})
    menu = await open_init(hass, entry)
    hass.config_entries.async_update_entry(entry, options={**entry.options, "later_key": "y"})
    menu = await home(hass, menu, limit_k=0.3)
    await save(hass, menu)
    assert entry.options["later_key"] == "y"
    assert entry.options["house"] == {"limit_k": pytest.approx(0.3)}


async def test_settings_changed_elsewhere_end_the_flow_and_store_nothing(
    hass: HomeAssistant,
) -> None:
    vt_house(hass)
    entry = await set_up(hass, {})
    menu = await set_zone(hass, await open_init(hass, entry), "za", **TOGETHER)
    other = {"zones": {"zb": {"way": "temperature"}}}
    hass.config_entries.async_update_entry(entry, options=other)
    result = await save(hass, menu)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "changed_elsewhere"
    assert entry.options == other


# --- the heating held off -------------------------------------------------------------------------


async def test_the_entity_that_holds_the_heating_off_is_saved_and_emptied(
    hass: HomeAssistant,
) -> None:
    vt_house(hass)
    entry = await set_up(hass, {"house": {"limit_k": 0.3}})
    runtime = runtime_of(entry)
    hold = "binary_sensor.boiler_hold"
    menu = await home(hass, await open_init(hass, entry), held_off_entity=hold)
    assert main_label("options", "home") in state_of(menu)
    await save(hass, menu)
    assert entry.options == {"house": {"limit_k": 0.3}, "held_off": {"entity_id": hold}}
    assert runtime_of(entry) is runtime  # applied at once, without a reload
    assert runtime.settings.held_off.entity_id == hold
    form = await pick(manager_of(hass), await open_init(hass, entry), "home")
    assert suggested_of(form, "held_off_entity") == hold
    await save(hass, await send(manager_of(hass), form, {}))
    assert entry.options == {"house": {"limit_k": 0.3}}
    assert runtime.settings.held_off.entity_id is None


# --- the pump -------------------------------------------------------------------------------------


async def test_a_chosen_pump_is_saved_and_cleared_by_choosing_the_minutes(
    hass: HomeAssistant,
) -> None:
    vt_house(hass)
    entry = await set_up(hass, {"heat": {"overrun_s": 120.0}})
    menu = await home(hass, await open_init(hass, entry), overrun_by="entity", pump_entity=PUMP)
    await save(hass, menu)
    assert entry.options == {"heat": {"pump_entity_id": PUMP}}
    assert runtime_of(entry).settings.heat.pump_entity_id == PUMP
    menu = await open_init(hass, entry)
    form = await pick(manager_of(hass), menu, "home")
    assert default_of(form, "overrun_by") == "entity"
    menu = await send(manager_of(hass), form, {"overrun_by": "minutes", "overrun_min": 3})
    await save(hass, menu)
    assert entry.options == {"heat": {"overrun_s": 180.0}}
    assert runtime_of(entry).settings.heat.pump_entity_id is None


async def test_the_pump_chosen_but_not_picked_is_refused_and_the_stored_one_not_used(
    hass: HomeAssistant,
) -> None:
    vt_house(hass)
    options = {"heat": {"pump_entity_id": PUMP}}
    entry = await set_up(hass, options)
    form = await pick(manager_of(hass), await open_init(hass, entry), "home")
    refused = await send(manager_of(hass), form, {"overrun_by": "entity"})
    assert error_codes(refused) == {"common": "wrong_entity"}
    assert dict(entry.options) == options
