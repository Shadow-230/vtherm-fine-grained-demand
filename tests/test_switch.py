"""The zones' switch "may call the boiler": the entity, its option, and what the boiler gets.

Written from plan-0.1 item I (§4, §5.3–5.6, §6 "Options", "Runtime and switch", "Layout,
translations"), not from the code. VT is stood in for by ``tests/vt_fakes.py`` (the real
``vtherm_api`` API with a fake central boiler that asks the registered decider, ``RecordingApi``);
the plugin's entry is set up through Home Assistant, so the platform really adds the switches and
the service calls are real. The clock is frozen and moved by the test. Generic titles only.

Each test is at control's level: what the fake VT's boiler gets (it burns, or it does not, and what
VT was told), not what the core computes inside. A zone switched off may not start the boiler
alone, however cold it is (the owner's decision of 2026-12-25: no exception): its request counts
only while an open zone that may call asks too. Switching reloads nothing, keeps VT's registration
and every zone's timers.

The zones, at the standard settings and a setpoint of 21: ``full`` asks fully (demand 1, 1.5 K
short), ``half`` asks half (0.26 K short, demand low), ``closed`` asks but its emitter is not
active, ``cold`` is 2.5 K short with a low demand, ``very_cold`` 5 K short, ``edge`` exactly 2 K
short, ``quiet`` asks nothing, ``power_only`` asks nothing but adds to the power criterion.
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import AsyncIterator
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryDisabler, ConfigEntryState
from homeassistant.const import EVENT_STATE_CHANGED, EntityCategory
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import async_fire_time_changed

from custom_components.vtherm_fine_grained_demand import options as options_module
from custom_components.vtherm_fine_grained_demand import switch as switch_module
from custom_components.vtherm_fine_grained_demand.const import DOMAIN
from custom_components.vtherm_fine_grained_demand.core.house import HouseReason, Outcome, Role
from custom_components.vtherm_fine_grained_demand.core.params import CheckParams, ZoneParams
from custom_components.vtherm_fine_grained_demand.core.zone import Reason
from custom_components.vtherm_fine_grained_demand.issues import ZONE_ROGUE
from custom_components.vtherm_fine_grained_demand.runtime import (
    JOINING_EVALUATE_S,
    STORE_KEY,
    STORE_VERSION,
)
from custom_components.vtherm_fine_grained_demand.zones import ZonesUnreadable
from tests.test_entities import NO_ASK, SETTLED_S, TEXTS, TITLE, Site, evaluation_fails
from tests.test_issues import KEEPING, IssueSite
from tests.test_options_flow import open_init, save
from tests.vt_fakes import RecordingApi, reset_vtherm_api_class

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "custom_components/vtherm_fine_grained_demand"
LOGGER = "custom_components.vtherm_fine_grained_demand"
SETTINGS_WARNING = "Some settings could not be used and are back at their defaults"
SETPOINT = 21.0
"""What the fake zones aim at (``FakeRuntime``'s own default)."""

KINDS: dict[str, dict[str, Any]] = {
    "full": {"on_percent": 1.0},
    "half": {"on_percent": 0.1, "current_temperature": 20.74},
    "closed": {"on_percent": 1.0, "active": False},
    "cold": {"on_percent": 0.1, "current_temperature": 18.5},
    "short_1_9": {"on_percent": 0.1, "current_temperature": 19.1},
    "very_cold": {"on_percent": 0.1, "current_temperature": 16.0},
    "edge": {"on_percent": 0.1, "current_temperature": 19.0},
    "quiet": dict(NO_ASK),
    "power_only": {"on_percent": 0.5, "current_temperature": 20.85},
}


@pytest.fixture(autouse=True)
def _fresh_vt_api_class() -> Any:
    reset_vtherm_api_class()
    yield
    reset_vtherm_api_class()


@pytest.fixture
async def site(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> Site:
    freezer.move_to("2026-12-18 12:00:00+00:00")
    return Site(hass, freezer)


# --- the house the tests stand up -----------------------------------------------------------------


async def build(
    site: Site,
    zones: dict[str, str | dict[str, Any]],
    *,
    off: tuple[str, ...] = (),
    options: dict[str, Any] | None = None,
    thresholds: bool = False,
    link_first: bool = False,
) -> Site:
    """VT with its decider side and its thresholds saying ``thresholds``; the zones (a kind of
    ``KINDS``, or the fake's values), those in ``off`` switched off from the start; the plugin set
    up and every zone linked (before the set-up with ``link_first``, as VT keeps them over the
    plugin's restart). Nothing has run yet."""
    site.vt(RecordingApi)
    site.boiler.threshold_decision = thresholds
    for uid, kind in zones.items():
        site.add_zone(uid, **(KINDS[kind] if isinstance(kind, str) else kind))
    stored: dict[str, Any] = dict(options or {})
    if off:
        stored["joining"] = sorted(off)
    if link_first:
        for uid in zones:
            site.link(uid)
    await site.setup(options=stored)
    if not link_first:
        for uid in zones:
            site.link(uid)
    return site


def switch_id(site: Site, uid: str) -> str:
    return site.entity_id("switch", "zone_may_call", uid)


def switch_state(site: Site, uid: str) -> str:
    state = site.hass.states.get(switch_id(site, uid))
    assert state is not None, uid
    return state.state


async def turn(site: Site, uid: str, on: bool) -> None:
    """The switch turned by a service call, as an automation does."""
    await site.hass.services.async_call(
        "switch",
        "turn_on" if on else "turn_off",
        {"entity_id": switch_id(site, uid)},
        blocking=True,
    )
    await site.hass.async_block_till_done()


def stored(site: Site) -> Any:
    assert site.entry is not None
    return site.entry.options.get("joining")


def heating(site: Site) -> bool:
    """What VT's boiler is doing, by what VT sent to it."""
    return site.boiler.burning


def burns(site: Site) -> list[bool]:
    """The boiler's effective commands as changes of state: VT's first "off" (it does not know the
    boiler yet) and repeats are left out, so ``[]`` is a boiler that never started, ``[True,
    False]`` one that burned once and went off."""
    changes: list[bool] = []
    for state in site.boiler.trace:
        if (changes[-1] if changes else False) != state:
            changes.append(state)
    return changes


def messages(caplog: pytest.LogCaptureFixture, level: int) -> list[str]:
    return [
        r.getMessage()
        for r in caplog.records
        if r.name.startswith(LOGGER) and r.levelno >= level and SETTINGS_WARNING in r.getMessage()
    ]


# --- the entity -----------------------------------------------------------------------------------


async def test_every_counted_zone_has_a_configuration_switch_that_is_on_by_default(
    site: Site,
) -> None:
    site.vt(RecordingApi)
    site.add_zone("z1", title="Zone A", **KINDS["quiet"])
    site.add_zone("z2", title="Zone B", **KINDS["quiet"])
    site.add_zone("z3", counted=False, **KINDS["quiet"])  # VT does not count it
    entry = await site.setup()
    for uid in ("z1", "z2"):
        site.link(uid)
    await site.advance(60)
    registry = er.async_get(site.hass)
    switches = {e.unique_id for e in site.plugin_entries() if e.domain == "switch"}
    assert switches == {
        f"{entry.entry_id}_zone_may_call_z1",
        f"{entry.entry_id}_zone_may_call_z2",
    }
    for uid, title in (("z1", "Zone A"), ("z2", "Zone B")):
        found = registry.async_get(switch_id(site, uid))
        assert found is not None
        assert found.entity_category is EntityCategory.CONFIG
        assert found.translation_key == "zone_may_call"
        assert found.device_id is not None
        assert switch_state(site, uid) == "on"
        name = TEXTS["switch"]["zone_may_call"]["name"].format(zone=title)
        shown = site.hass.states.get(switch_id(site, uid))
        assert shown is not None
        assert shown.attributes["friendly_name"] == f"{TITLE} {name}"
    assert stored(site) is None  # on is the default: nothing stored


async def test_the_switch_icons_are_a_boiler_and_a_boiler_off() -> None:
    icons = json.loads((PLUGIN / "icons.json").read_text(encoding="utf-8"))["entity"]["switch"]
    assert icons["zone_may_call"]["default"] == "mdi:water-boiler"
    assert icons["zone_may_call"]["state"] == {"off": "mdi:water-boiler-off"}


async def test_a_zone_with_no_title_is_named_by_its_id_not_by_an_empty_name(site: Site) -> None:
    site.vt(RecordingApi)
    site.add_zone("z1", title="", **KINDS["quiet"])
    await site.setup()
    site.link("z1")
    await site.advance(60)
    state = site.hass.states.get(switch_id(site, "z1"))
    assert state is not None
    assert "z1" in state.attributes["friendly_name"]


async def test_two_zones_with_one_name_are_two_switches_with_their_own_setting(
    site: Site,
) -> None:
    await build(
        site,
        {"z1": {**KINDS["quiet"], "title": "Same"}, "z2": {**KINDS["quiet"], "title": "Same"}},
    )
    await site.advance(60)
    assert switch_id(site, "z1") != switch_id(site, "z2")
    await turn(site, "z1", False)
    assert switch_state(site, "z1") == "off"
    assert switch_state(site, "z2") == "on"
    assert stored(site) == ["z1"]


async def test_renaming_a_zone_keeps_its_switch_and_the_name_follows_at_the_next_start(
    site: Site,
) -> None:
    await build(site, {"z1": "quiet"}, off=("z1",))
    await site.advance(60)
    before = switch_id(site, "z1")
    site.hass.config_entries.async_update_entry(site.vt_entries["z1"], title="Kitchen")
    await site.advance(60)
    assert switch_id(site, "z1") == before
    assert switch_state(site, "z1") == "off"
    assert site.entry is not None
    assert await site.hass.config_entries.async_reload(site.entry.entry_id)
    await site.hass.async_block_till_done()
    site.link("z1")
    await site.advance(60)
    assert switch_id(site, "z1") == before
    state = site.hass.states.get(before)
    assert state is not None
    assert "Kitchen" in state.attributes["friendly_name"]
    assert state.state == "off"


async def test_a_zone_unticked_loses_its_switch_and_ticked_again_has_it_back_with_its_setting(
    site: Site,
) -> None:
    await build(site, {"z1": "quiet", "z2": "quiet"}, off=("z1",))
    await site.advance(60)
    before = switch_id(site, "z1")
    site.set_counted("z1", False)
    await site.advance(60)
    gone = site.hass.states.get(before)
    assert gone is not None
    assert gone.state == "unavailable"  # the registry entry stays, the plugin no longer provides it
    # another switch is turned meanwhile: the unticked zone's setting is kept (VT still has it)
    await turn(site, "z2", False)
    assert stored(site) == ["z1", "z2"]
    site.set_counted("z1", True)
    await site.advance(60)
    assert switch_id(site, "z1") == before
    assert switch_state(site, "z1") == "off"


async def test_a_zone_ticked_in_vt_later_gets_its_switch_on(site: Site) -> None:
    await build(site, {"z1": "quiet"})
    site.add_zone("z2", counted=False, **KINDS["quiet"])
    site.link("z2")
    await site.advance(60)
    assert (
        er.async_get(site.hass).async_get_entity_id(
            "switch", DOMAIN, site.unique_id("zone_may_call", "z2")
        )
        is None
    )
    site.set_counted("z2", True)
    await site.advance(60)
    assert switch_state(site, "z2") == "on"


async def test_the_switch_is_available_and_shows_its_setting_when_an_evaluation_failed(
    site: Site,
) -> None:
    await build(site, {"z1": "full", "z2": "quiet"}, off=("z1",))
    await site.advance(SETTLED_S)
    with evaluation_fails():
        site.runtime.async_evaluate()
        await site.hass.async_block_till_done()
        assert site.runtime.failed is True
        assert switch_state(site, "z1") == "off"
        assert switch_state(site, "z2") == "on"
        await turn(site, "z2", False)  # and it still works
        assert switch_state(site, "z2") == "off"
    await site.advance(30)
    assert site.runtime.failed is False
    assert (switch_state(site, "z1"), switch_state(site, "z2")) == ("off", "off")


async def test_unloading_the_plugin_makes_the_switches_unavailable_and_keeps_the_setting(
    site: Site,
) -> None:
    await build(site, {"z1": "quiet"}, off=("z1",))
    await site.advance(60)
    assert site.entry is not None
    assert await site.hass.config_entries.async_unload(site.entry.entry_id)
    await site.hass.async_block_till_done()
    assert switch_state(site, "z1") == "unavailable"
    assert site.entry.options["joining"] == ["z1"]


async def test_a_reload_gives_the_switches_back_with_their_setting(
    site: Site,
) -> None:
    await build(site, {"z1": "quiet", "z2": "quiet"}, off=("z2",))
    assert switch_state(site, "z1") == "on"
    assert switch_state(site, "z2") == "off"
    assert site.entry is not None
    assert await site.hass.config_entries.async_reload(site.entry.entry_id)
    await site.hass.async_block_till_done()
    assert switch_state(site, "z1") == "on"
    assert switch_state(site, "z2") == "off"


# --- turning it: the option -----------------------------------------------------------------------


async def test_turning_a_switch_off_stores_the_zone_and_on_removes_it_and_changes_nothing_else(
    site: Site,
) -> None:
    other = {"alone": ["z1"], "zone": {"wait_s": 700.0}, "later_key": {"a": [1]}}
    await build(site, {"z1": "quiet", "z2": "quiet", "z3": "quiet"}, options=other)
    await site.advance(60)
    await turn(site, "z3", False)
    await turn(site, "z1", False)
    assert stored(site) == ["z1", "z3"]  # sorted
    assert site.runtime.settings.joining == frozenset({"z1", "z3"})
    assert site.entry is not None
    assert {k: v for k, v in site.entry.options.items() if k != "joining"} == other
    await turn(site, "z3", True)
    assert stored(site) == ["z1"]
    await turn(site, "z1", True)
    assert site.entry.options == other  # the key is left out when empty
    assert site.runtime.settings.joining == frozenset()


async def test_the_same_value_again_writes_nothing(site: Site) -> None:
    await build(site, {"z1": "quiet"})
    await site.advance(60)
    assert site.entry is not None
    writes: list[int] = []

    async def listener(*_args: Any) -> None:
        writes.append(1)

    site.entry.add_update_listener(listener)
    await turn(site, "z1", True)  # already on
    assert writes == []
    await turn(site, "z1", False)
    assert len(writes) == 1
    await turn(site, "z1", False)  # already off
    await turn(site, "z1", False)
    assert len(writes) == 1
    await turn(site, "z1", True)
    assert len(writes) == 2
    await turn(site, "z1", True)
    assert len(writes) == 2


async def test_two_switches_turned_in_one_script_both_stay_off(site: Site) -> None:
    await build(site, {"z1": "quiet", "z2": "quiet", "z3": "quiet"})
    await site.advance(60)
    sequence = [
        {"service": "switch.turn_off", "target": {"entity_id": switch_id(site, uid)}}
        for uid in ("z1", "z3")
    ]
    assert await async_setup_component(
        site.hass, "script", {"script": {"both_off": {"sequence": sequence}}}
    )
    await site.hass.services.async_call("script", "both_off", {}, blocking=True)
    await site.hass.async_block_till_done()
    assert stored(site) == ["z1", "z3"]
    assert [switch_state(site, uid) for uid in ("z1", "z2", "z3")] == ["off", "on", "off"]
    assert site.runtime.settings.joining == frozenset({"z1", "z3"})


async def test_two_switches_turned_at_the_same_moment_lose_nothing(site: Site) -> None:
    await build(site, {"z1": "quiet", "z2": "quiet", "z3": "quiet"})
    await site.advance(60)
    await asyncio.gather(*(turn(site, uid, False) for uid in ("z3", "z1", "z2")))
    assert stored(site) == ["z1", "z2", "z3"]
    await site.hass.services.async_call(
        "switch",
        "turn_on",
        {"entity_id": [switch_id(site, "z1"), switch_id(site, "z3")]},
        blocking=True,
    )
    await site.hass.async_block_till_done()
    assert stored(site) == ["z2"]


async def test_turning_everything_off_by_entity_id_all_reaches_the_switches(site: Site) -> None:
    await build(site, {"z1": "quiet", "z2": "quiet"})
    await site.advance(60)
    await site.hass.services.async_call("switch", "turn_off", {"entity_id": "all"}, blocking=True)
    await site.hass.async_block_till_done()
    assert stored(site) == ["z1", "z2"]


async def test_turning_everything_off_in_an_area_leaves_the_switches_alone(site: Site) -> None:
    """A configuration entity is left out of a service aimed at an area, so a room's heating does
    not stop when someone turns "everything off" there."""
    await build(site, {"z1": "quiet", "z2": "quiet"})
    await site.advance(60)
    area = ar.async_get(site.hass).async_create("Test area")
    devices = dr.async_get(site.hass)
    assert site.entry is not None
    for device in dr.async_entries_for_config_entry(devices, site.entry.entry_id):
        devices.async_update_device(device.id, area_id=area.id)
    await site.hass.services.async_call("switch", "turn_off", {"area_id": area.id}, blocking=True)
    await site.hass.async_block_till_done()
    assert stored(site) is None
    assert switch_state(site, "z1") == switch_state(site, "z2") == "on"


async def test_an_id_of_a_thermostat_vt_no_longer_has_is_dropped_at_the_next_write(
    site: Site,
) -> None:
    await build(site, {"z1": "quiet", "z2": "quiet"}, options={"joining": ["gone", "z1"]})
    await site.advance(60)
    assert site.runtime.settings.joining == frozenset({"gone", "z1"})  # read as stored
    await turn(site, "z2", False)
    assert stored(site) == ["z1", "z2"]
    # the zone itself is never dropped by its own write, and a VT entry that is still there stays
    site.set_counted("z1", False)
    await turn(site, "z2", True)
    assert stored(site) == ["z1"]


async def test_nothing_is_dropped_while_vts_thermostats_cannot_be_read(site: Site) -> None:
    await build(site, {"z1": "quiet", "z2": "quiet"}, options={"joining": ["gone", "z1"]})
    await site.advance(60)
    with patch.object(switch_module, "vt_zones", side_effect=ZonesUnreadable("unreadable")):
        await turn(site, "z2", False)
    assert stored(site) == ["gone", "z1", "z2"]
    assert switch_state(site, "z2") == "off"


async def test_a_loop_that_judges_with_another_setting_takes_the_stored_one(site: Site) -> None:
    """The option already says "off", the running loop does not: turning the zone off writes
    nothing and the loop judges with what is stored, so the zone alone does not start the boiler."""
    await build(site, {"z1": "full"}, off=("z1",))
    site.runtime.apply_settings(replace(site.runtime.settings, joining=frozenset()))
    assert site.runtime.settings.joining == frozenset()
    await turn(site, "z1", False)
    assert stored(site) == ["z1"]
    assert site.runtime.settings.joining == frozenset({"z1"})
    assert switch_state(site, "z1") == "off"
    await site.advance(SETTLED_S)
    assert not site.boiler.is_on


@pytest.mark.parametrize(
    "value",
    [
        pytest.param("z1", id="a-text"),
        pytest.param(5, id="a-number"),
        pytest.param(True, id="a-bool"),
        pytest.param({"z1": True}, id="a-mapping"),
        pytest.param(None, id="none"),
        pytest.param([], id="an-empty-list"),
        pytest.param([1, None, "", ["z1"]], id="a-list-of-no-texts"),
    ],
)
async def test_an_unusable_stored_list_holds_nobody_back_and_the_next_switch_writes_it_clean(
    site: Site, caplog: pytest.LogCaptureFixture, value: Any
) -> None:
    """Wrong stored data, not the switch's own: when in doubt the zone counts. No problem is
    named (only the switch writes the key)."""
    with caplog.at_level(logging.WARNING, logger=LOGGER):
        await build(site, {"z1": "full", "z2": "quiet"}, options={"joining": value})
        await site.advance(SETTLED_S)
    assert messages(caplog, logging.WARNING) == []
    assert site.runtime.settings.joining == frozenset()
    assert switch_state(site, "z1") == "on"
    assert site.runtime.answer is Outcome.HEAT
    assert heating(site) is True
    await turn(site, "z2", False)
    assert stored(site) == ["z2"]


async def test_a_list_with_some_good_ids_among_bad_ones_holds_back_the_good_ones(
    site: Site,
) -> None:
    await build(site, {"z1": "full"}, options={"joining": [3, "z1", "", None]})
    await site.advance(SETTLED_S)
    assert site.runtime.settings.joining == frozenset({"z1"})
    assert switch_state(site, "z1") == "off"
    assert heating(site) is False


async def test_a_tuple_in_the_options_is_read_like_a_list(site: Site) -> None:
    site.vt(RecordingApi)
    site.add_zone("z1", **KINDS["full"])
    entry = await site.setup()
    site.link("z1")
    site.hass.config_entries.async_update_entry(entry, options={"joining": ("z1",)})
    await site.hass.async_block_till_done()
    assert site.runtime.settings.joining == frozenset({"z1"})


async def test_ten_switchings_name_an_unusable_setting_once_and_a_new_problem_again(
    site: Site, caplog: pytest.LogCaptureFixture
) -> None:
    """Every switching writes the options and the plugin reads them again; the warning about what
    could not be used is logged at the start, and later only when the list differs."""
    bad = {"house": {"call_on": True}}
    with caplog.at_level(logging.WARNING, logger=LOGGER):
        await build(site, {"z1": "quiet", "z2": "quiet"}, options=bad)
        await site.advance(60)
        assert len(messages(caplog, logging.WARNING)) == 1
        for index in range(10):
            await turn(site, "z1" if index % 2 == 0 else "z2", index % 4 < 2)
        assert len(messages(caplog, logging.WARNING)) == 1
        assert site.entry is not None
        site.hass.config_entries.async_update_entry(
            site.entry, options={**site.entry.options, "zone": {"reached_k": "x"}}
        )
        await site.hass.async_block_till_done()
        warnings = messages(caplog, logging.WARNING)
        assert len(warnings) == 2
        assert "zone.reached_k" in warnings[1]
        await turn(site, "z1", False)
        await turn(site, "z1", True)
        assert len(messages(caplog, logging.WARNING)) == 2


async def test_switching_keeps_the_other_settings_the_demand_rule_off_included(
    site: Site,
) -> None:
    """The switch writes one list into the options and nothing else: a rule switched off, a wait
    the owner chose and the level stay, and the loop goes on judging with them."""
    chosen = {
        "level": "advanced",
        "zone": {"demand_rule": False, "wait_s": ZoneParams().wait_s + 600.0},
    }
    await build(site, {"z1": "quiet", "z2": "quiet"}, options=chosen)
    await turn(site, "z1", False)
    await turn(site, "z1", True)
    await turn(site, "z2", False)
    assert site.entry is not None
    assert site.entry.options["level"] == "advanced"
    assert site.entry.options["zone"] == chosen["zone"]
    assert site.entry.options["joining"] == ["z2"]
    settings = site.runtime.settings
    assert settings.zone.demand_rule is False
    assert settings.zone.wait_s == ZoneParams().wait_s + 600.0
    assert settings.joining == frozenset({"z2"})


async def test_a_clean_list_of_problems_is_never_logged(
    site: Site, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.DEBUG, logger=LOGGER):
        await build(site, {"z1": "quiet"})
        await turn(site, "z1", False)
        await turn(site, "z1", True)
    assert messages(caplog, logging.DEBUG) == []


# --- control: a zone held back alone --------------------------------------------------------------

CALL_ON_2 = {"house": {"call_on": 2.0}}

CASES = [
    pytest.param({"z1": "full"}, ("z1",), {}, False, HouseReason.ONLY_JOINING, id="off-alone"),
    pytest.param(
        {"z1": "full", "z2": "full"},
        ("z1", "z2"),
        {},
        False,
        HouseReason.ONLY_JOINING,
        id="two-off",
    ),
    pytest.param(
        {"z1": "full"}, ("z1",), {"alone": ["z1"]}, False, HouseReason.ONLY_JOINING, id="off-ticked"
    ),
    pytest.param(
        {"z1": "half", "z2": "half"},
        ("z1", "z2"),
        {},
        False,
        HouseReason.ONLY_JOINING,
        id="two-off-half",
    ),
    pytest.param(
        {"z1": "half", "z2": "full"}, ("z2",), {}, True, HouseReason.REQUESTS, id="on-half-off-full"
    ),
    pytest.param(
        {"z1": "half", "z2": "half"}, ("z2",), {}, True, HouseReason.REQUESTS, id="on-half-off-half"
    ),
    pytest.param({"z1": "half"}, (), {}, False, HouseReason.TOO_WEAK, id="on-half-alone"),
    pytest.param(
        {"z1": "full", "z2": "full"}, ("z2",), CALL_ON_2, True, HouseReason.REQUESTS, id="call-on-2"
    ),
    pytest.param(
        {"z1": "closed", "z2": "full"},
        ("z2",),
        {},
        False,
        HouseReason.NO_OPENING,
        id="the-free-zone-asks-but-is-closed",
    ),
    pytest.param({"z1": "cold"}, ("z1",), {}, False, HouseReason.ONLY_JOINING, id="off-cold-alone"),
    pytest.param(
        {"z1": "very_cold"},
        ("z1",),
        {},
        False,
        HouseReason.ONLY_JOINING,
        id="off-very-cold-alone",
    ),
    pytest.param(
        {"z1": "cold"},
        ("z1",),
        CALL_ON_2,
        False,
        HouseReason.ONLY_JOINING,
        id="off-cold-call-on-2",
    ),
    pytest.param(
        {"z1": "cold"},
        ("z1",),
        {**CALL_ON_2, "alone": ["z1"]},
        False,
        HouseReason.ONLY_JOINING,
        id="off-cold-ticked-call-on-2",
    ),
    pytest.param(
        {"z1": "very_cold"},
        ("z1",),
        {"alone": ["z1"]},
        False,
        HouseReason.ONLY_JOINING,
        id="off-very-cold-ticked",
    ),
    pytest.param(
        {"z1": "short_1_9"}, ("z1",), {}, False, HouseReason.ONLY_JOINING, id="off-1-9-k-short"
    ),
    pytest.param(
        {"z1": "half", "z2": "full"},
        ("z2",),
        {**CALL_ON_2, "alone": ["z2"]},
        True,
        HouseReason.REQUESTS,
        id="off-ticked-beside-a-free-zone-counts-double",
    ),
    pytest.param(
        {"z1": "half", "z2": "full"},
        ("z2",),
        CALL_ON_2,
        False,
        HouseReason.TOO_WEAK,
        id="off-unticked-beside-a-free-zone-counts-once",
    ),
]


@pytest.mark.parametrize(("zones", "off", "extra", "heat", "reason"), CASES)
async def test_the_table_of_the_switch_at_the_boiler(
    site: Site,
    zones: dict[str, str],
    off: tuple[str, ...],
    extra: dict[str, Any],
    heat: bool,
    reason: HouseReason,
) -> None:
    await build(site, zones, off=off, options=extra)
    await site.advance(300)
    assert (site.runtime.answer is Outcome.HEAT) is heat
    assert heating(site) is heat
    assert site.heat().state == ("on" if heat else "off")
    if heat:
        assert burns(site)[:1] == [True]
    else:
        assert burns(site) == []  # it never started
        assert True not in site.boiler.commands
    assert site.snap.decision.reason is reason


async def test_a_zone_held_back_never_starts_the_boiler_even_when_vts_thresholds_say_heat(
    site: Site,
) -> None:
    """The plugin decides (VT asks it): VT's own rule is not followed for a zone held back."""
    await build(site, {"z1": "full"}, off=("z1",), thresholds=True)
    await site.advance(600)
    assert site.boiler.asks  # VT did ask
    assert all(d.answer is not True for d in site.boiler.asks)
    assert heating(site) is False
    assert site.heat().attributes["reason"] == HouseReason.ONLY_JOINING.value


async def test_a_zone_held_back_is_listed_with_its_role_and_the_heat_calls_why(
    site: Site,
) -> None:
    await build(site, {"z1": "full", "z2": "closed", "z3": "quiet"}, off=("z1", "z2"))
    await site.advance(SETTLED_S)
    attrs = site.heat().attributes
    assert attrs["reason"] == HouseReason.ONLY_JOINING.value
    assert attrs["zones_joining"] == ["Zone z1", "Zone z2"]  # open or not: it asks, it is held
    assert attrs["zones_calling"] == []
    assert site.share("z1").role is Role.JOINS
    assert site.share("z2").role is Role.JOINS
    assert site.zone_request("z1").attributes["role"] == Role.JOINS.value
    assert site.zone_request("z1").attributes["may_call"] is False
    assert site.zone_request("z3").attributes["may_call"] is True
    assert site.zone_request("z1").state == "full"  # its own request is not changed


async def test_a_zone_that_joins_a_free_one_is_counted_and_is_not_listed_as_held(
    site: Site,
) -> None:
    await build(site, {"z1": "half", "z2": "full"}, off=("z2",))
    await site.advance(300)
    attrs = site.heat().attributes
    assert attrs["zones_joining"] == []
    assert sorted(z["zone"] for z in attrs["zones_calling"]) == ["Zone z1", "Zone z2"]
    assert attrs["requests"] == 1.5
    assert site.share("z2").role is Role.COUNTED


async def test_a_held_zone_that_is_closed_beside_an_open_free_one_adds_nothing(
    site: Site,
) -> None:
    await build(site, {"z1": "half", "z2": "closed"}, off=("z2",))
    await site.advance(300)
    assert site.share("z2").role is Role.CLOSED
    assert site.heat().attributes["requests"] == 0.5
    assert heating(site) is False  # the free zone's half is all that counts
    assert site.heat().attributes["zones_joining"] == []


async def test_the_free_zone_ends_while_two_held_ones_ask_and_the_boiler_goes_off(
    site: Site,
) -> None:
    await build(site, {"z1": "half", "z2": "full", "z3": "full"}, off=("z2", "z3"))
    await site.advance(300)
    assert heating(site) is True
    site.fakes["z1"].current_temperature = SETPOINT  # warm: its request ends after its hold
    await site.advance(30)
    assert heating(site) is True  # the hold has not ended: no break
    await site.advance(180)
    assert heating(site) is False
    assert burns(site) == [True, False]
    assert site.heat().attributes["reason"] == HouseReason.ONLY_JOINING.value


async def test_a_held_zone_keeps_the_call_with_a_free_one_and_the_free_one_alone_ends_it(
    site: Site,
) -> None:
    """``call_off`` 0.5: a free half and a held half keep the call; the free half alone ends it."""
    options = {"house": {"call_on": 1.0, "call_off": 0.5}}
    await build(site, {"z1": "half", "z2": "half"}, off=("z2",), options=options)
    await site.advance(300)
    assert heating(site) is True
    await site.advance(300)
    assert heating(site) is True  # the held half keeps it beside the free half
    site.fakes["z2"].current_temperature = SETPOINT
    await site.advance(300)
    assert heating(site) is False
    assert burns(site) == [True, False]


# --- control: a zone switched off, however cold it is ---------------------------------------------


@pytest.mark.parametrize(
    "extra",
    [
        pytest.param({}, id="plain"),
        pytest.param({"alone": ["z1"]}, id="ticked-alone-weight-2"),
    ],
)
@pytest.mark.parametrize(
    "kind",
    [
        pytest.param("cold", id="2.5-k-short"),
        pytest.param("very_cold", id="5-k-short"),
        pytest.param("edge", id="2.0-k-held-120-s"),
    ],
)
async def test_a_zone_switched_off_never_starts_the_boiler_alone_however_cold_for_an_hour(
    site: Site, kind: str, extra: dict[str, Any]
) -> None:
    await build(site, {"z1": kind}, off=("z1",), options=extra)
    for _ in range(12):  # an hour, looked at every five minutes
        await site.advance(300)
        assert heating(site) is False
        assert site.runtime.answer is not Outcome.HEAT
    assert burns(site) == []
    assert True not in site.boiler.commands
    assert site.snap.decision.reason is HouseReason.ONLY_JOINING
    assert site.heat().attributes["reason"] == HouseReason.ONLY_JOINING.value
    assert site.share("z1").role is Role.JOINS


async def test_a_zone_switched_off_and_1_99_k_short_does_not_count_however_long(
    site: Site,
) -> None:
    await build(site, {"z1": {"on_percent": 0.1, "current_temperature": 19.01}}, off=("z1",))
    await site.advance(500)
    assert heating(site) is False
    assert burns(site) == []


async def test_the_zone_switched_on_and_very_cold_asks_as_ever(site: Site) -> None:
    await build(site, {"z1": "cold"})
    await site.advance(90)
    assert heating(site) is False
    await site.advance(60)
    assert heating(site) is True
    assert site.zone_request("z1").attributes["rule"] == Reason.VERY_COLD.value
    assert site.zone_request("z1").attributes["may_call"] is True


async def test_a_very_cold_zone_switched_off_still_shows_its_grade_and_is_listed_as_held(
    site: Site,
) -> None:
    await build(site, {"z1": "cold", "z2": "quiet"}, off=("z1",))
    await site.advance(300)
    assert site.zone_request("z1").attributes["may_call"] is False
    assert site.zone_request("z1").attributes["rule"] == Reason.VERY_COLD.value
    assert site.share("z1").role is Role.JOINS
    assert site.heat().attributes["zones_joining"] == ["Zone z1"]
    assert site.heat().attributes["zones_calling"] == []
    assert heating(site) is False


async def test_two_zones_switched_off_and_both_very_cold_give_no_heat_beside_a_quiet_one(
    site: Site,
) -> None:
    await build(site, {"z1": "very_cold", "z2": "cold", "z3": "quiet"}, off=("z1", "z2"))
    await site.advance(1800)
    assert heating(site) is False
    assert burns(site) == []
    assert site.heat().attributes["reason"] == HouseReason.ONLY_JOINING.value
    assert site.share("z1").role is Role.JOINS
    assert site.share("z2").role is Role.JOINS


async def test_all_zones_switched_off_and_very_cold_give_no_heat(site: Site) -> None:
    await build(site, {"z1": "very_cold", "z2": "cold"}, off=("z1", "z2"))
    await site.advance(1800)
    assert heating(site) is False
    assert burns(site) == []
    assert site.heat().attributes["reason"] == HouseReason.ONLY_JOINING.value
    assert sorted(site.heat().attributes["zones_joining"]) == ["Zone z1", "Zone z2"]


async def test_a_very_cold_zone_switched_off_beside_an_open_free_one_counts_with_its_full_weight(
    site: Site,
) -> None:
    await build(site, {"z1": "half", "z2": "very_cold"}, off=("z2",))
    await site.advance(300)
    assert heating(site) is True
    assert site.share("z2").role is Role.COUNTED
    assert site.heat().attributes["requests"] == 1.5  # a half and a whole
    assert site.heat().attributes["zones_joining"] == []


async def test_the_free_zone_ends_while_a_very_cold_one_switched_off_asks_and_the_heat_stops(
    site: Site,
) -> None:
    await build(site, {"z1": "half", "z2": "very_cold"}, off=("z2",))
    await site.advance(300)
    assert heating(site) is True
    site.fakes["z1"].current_temperature = SETPOINT  # warm: its request ends after its hold
    await site.advance(30)
    assert heating(site) is True  # the hold has not ended: no break
    await site.advance(180)
    assert heating(site) is False  # the cold zone is held back alone: it does not keep the boiler
    assert burns(site) == [True, False]
    assert site.heat().attributes["reason"] == HouseReason.ONLY_JOINING.value


async def test_switched_off_in_mid_burn_3_k_short_alone_the_boiler_goes_off_at_that_evaluation(
    site: Site,
) -> None:
    await build(site, {"z1": {"on_percent": 0.1, "current_temperature": 18.0}})
    await site.advance(SETTLED_S)
    assert heating(site) is True
    await turn(site, "z1", False)
    await site.advance(JOINING_EVALUATE_S)  # the house is judged a second after the turn
    assert heating(site) is False
    assert burns(site) == [True, False]
    assert site.heat().attributes["reason"] == HouseReason.ONLY_JOINING.value
    await site.advance(1800)
    assert heating(site) is False
    assert burns(site) == [True, False]


async def test_switched_on_again_while_very_cold_the_zone_calls_at_the_next_evaluation_with_no_wait(
    site: Site,
) -> None:
    await build(site, {"z1": "very_cold"}, off=("z1",))
    await site.advance(1800)
    assert heating(site) is False
    await turn(site, "z1", True)  # it had asked all along: no wait, only the second
    await site.advance(JOINING_EVALUATE_S)
    assert heating(site) is True
    assert burns(site) == [True]


async def test_a_restart_with_the_zone_off_and_very_cold_gives_no_heat_from_the_first_evaluation(
    site: Site,
) -> None:
    await build(site, {"z1": "very_cold"})
    await site.advance(SETTLED_S)
    assert heating(site) is True
    await turn(site, "z1", False)
    await site.advance(JOINING_EVALUATE_S)
    assert heating(site) is False
    asked = len(site.boiler.asks)
    assert site.entry is not None
    assert await site.hass.config_entries.async_reload(site.entry.entry_id)
    await site.hass.async_block_till_done()
    assert site.view("z1").may_call is False  # at the very first evaluation
    assert site.runtime.command is not True
    site.link("z1")
    await site.advance(1800)
    assert heating(site) is False
    assert burns(site) == [True, False]
    assert all(d.answer is not True for d in site.boiler.asks[asked:])
    assert site.heat().attributes["reason"] == HouseReason.ONLY_JOINING.value


async def test_a_start_with_the_zone_off_and_very_cold_never_heats_from_the_first_evaluation(
    site: Site,
) -> None:
    """VT keeps its links over the plugin's restart: the zone is readable at the first run."""
    await build(site, {"z1": "very_cold", "z2": "quiet"}, off=("z1",), link_first=True)
    assert site.snap.decision.outcome is not Outcome.HEAT
    await site.advance(1800)
    assert burns(site) == []
    assert all(d.answer is not True for d in site.boiler.asks)


# --- control: switching in a running house --------------------------------------------------------


async def test_switched_off_in_mid_burn_alone_the_boiler_goes_off_at_that_evaluation(
    site: Site,
) -> None:
    await build(site, {"z1": "full"})
    await site.advance(SETTLED_S)
    assert heating(site) is True
    runtime = site.runtime
    decider = site.api.get_central_boiler_decider()
    registrations = site.api.calls.count("register")
    snapshots = site.snap
    await turn(site, "z1", False)
    assert heating(site) is True  # the house is judged a second after the turn, not at once
    await site.advance(JOINING_EVALUATE_S)
    assert heating(site) is False
    assert burns(site) == [True, False]
    assert site.snap is not snapshots  # evaluated
    assert site.heat().attributes["reason"] == HouseReason.ONLY_JOINING.value
    # nothing was reloaded: the same runtime, the same registration, no second registration
    assert site.runtime is runtime
    assert site.entry is not None
    assert site.entry.state is ConfigEntryState.LOADED
    assert site.api.get_central_boiler_decider() is decider
    assert site.api.calls.count("register") == registrations == 1


async def test_switched_off_in_mid_burn_beside_another_caller_the_boiler_never_goes_off(
    site: Site,
) -> None:
    await build(site, {"z1": "full", "z2": "full"})
    await site.advance(SETTLED_S)
    assert heating(site) is True
    await turn(site, "z1", False)
    assert heating(site) is True
    await site.advance(600)
    assert heating(site) is True
    assert burns(site) == [True]
    assert site.boiler.commands.count(True) == 1


async def test_switched_on_again_the_zone_that_asks_calls_at_the_next_evaluation_with_no_new_delay(
    site: Site,
) -> None:
    await build(site, {"z1": "full"})
    await site.advance(SETTLED_S)
    await turn(site, "z1", False)
    await site.advance(600)
    assert heating(site) is False
    await turn(site, "z1", True)  # it had asked all along: no new delay, only the second
    await site.advance(JOINING_EVALUATE_S)
    assert heating(site) is True
    assert burns(site) == [True, False, True]


async def test_a_zone_that_began_to_ask_while_off_counts_at_once_when_switched_on(
    site: Site,
) -> None:
    await build(site, {"z1": {"on_percent": 0.0, "current_temperature": SETPOINT}}, off=("z1",))
    await site.advance(SETTLED_S)
    site.fakes["z1"].on_percent = 1.0
    site.fakes["z1"].current_temperature = 19.5
    await site.advance(120)
    assert heating(site) is False
    assert site.heat().attributes["reason"] == HouseReason.ONLY_JOINING.value
    await turn(site, "z1", True)
    await site.advance(JOINING_EVALUATE_S)
    assert heating(site) is True


async def test_switching_touches_no_timer_of_another_zone_nor_the_registration(
    site: Site,
) -> None:
    """z2 waits (0.5 K short, a low demand: the bounded wait runs); z1's switch is turned several
    times: z2's wait started once and keeps its start."""
    await build(
        site,
        {"z1": "full", "z2": {"on_percent": 0.1, "current_temperature": 20.5}},
    )
    await site.advance(SETTLED_S)
    started = site.zone_request("z2").attributes["waiting_since"]
    assert started is not None
    decider = site.api.get_central_boiler_decider()
    for on in (False, True, False, True):
        await turn(site, "z1", on)
        await site.advance(30)
        assert site.zone_request("z2").attributes["waiting_since"] == started
    assert site.api.get_central_boiler_decider() is decider
    assert site.api.calls.count("register") == 1
    assert site.entry is not None
    assert len(site.entry.update_listeners) == 1


async def test_a_restart_holds_the_zone_back_at_the_first_evaluation(site: Site) -> None:
    """The setting is an option, read before the first evaluation: no moment in which the zone
    counts, and no start of the boiler for it. VT keeps its links over the plugin's restart, so
    the zones are readable at that first evaluation."""
    await build(site, {"z1": "full", "z2": "quiet"}, off=("z1",), link_first=True)
    assert site.view("z1").may_call is False  # the first snapshot already
    assert site.snap.decision.outcome is not Outcome.HEAT
    await site.advance(SETTLED_S)
    assert site.boiler.asks
    assert all(d.answer is not True for d in site.boiler.asks)
    assert burns(site) == []


async def test_the_setting_survives_a_restart_in_a_burn_and_the_zone_stays_held_back(
    site: Site,
) -> None:
    await build(site, {"z1": "full"})
    await site.advance(SETTLED_S)
    await turn(site, "z1", False)
    assert site.entry is not None
    assert await site.hass.config_entries.async_reload(site.entry.entry_id)
    await site.hass.async_block_till_done()
    assert site.view("z1").may_call is False  # at the very first evaluation
    site.link("z1")
    await site.advance(600)
    assert heating(site) is False
    assert switch_state(site, "z1") == "off"


async def test_a_save_of_another_option_with_a_switch_off_keeps_it_off_and_the_burn_going(
    site: Site,
) -> None:
    await build(site, {"z1": "full", "z2": "full"}, off=("z1",))
    await site.advance(SETTLED_S)
    assert heating(site) is True
    assert site.entry is not None
    runtime = site.runtime
    site.hass.config_entries.async_update_entry(
        site.entry, options={**site.entry.options, "zone": {"wait_s": 700.0}}
    )
    await site.hass.async_block_till_done()
    await site.advance(120)
    assert stored(site) == ["z1"]
    assert switch_state(site, "z1") == "off"
    assert heating(site) is True
    assert burns(site) == [True]
    assert site.runtime is runtime


async def test_the_disabled_switch_entity_of_a_zone_that_is_off_still_holds_it_back(
    site: Site,
) -> None:
    await build(site, {"z1": "full"}, off=("z1",))
    await site.advance(SETTLED_S)
    entity_id = switch_id(site, "z1")
    er.async_get(site.hass).async_update_entity(
        entity_id, disabled_by=er.RegistryEntryDisabler.USER
    )
    assert site.entry is not None
    assert await site.hass.config_entries.async_reload(site.entry.entry_id)
    await site.hass.async_block_till_done()
    site.link("z1")
    await site.advance(600)
    assert site.hass.states.get(entity_id) is None  # disabled: no state
    assert site.view("z1").may_call is False
    assert site.zone_request("z1").attributes["may_call"] is False
    assert heating(site) is False


# --- control: the second between a turn and the judgement ----------------------------------------


async def tick(site: Site, seconds: float) -> None:
    """The clock moved on and only the timers fire: no sensor reports, so the evaluations that
    come are the ones the plugin schedules itself."""
    site.freezer.tick(timedelta(seconds=seconds))
    async_fire_time_changed(site.hass, dt_util.utcnow())
    await site.hass.async_block_till_done()


async def script(site: Site, *steps: tuple[str, bool]) -> None:
    """Switches turned one after another as one script does: no time passes and nothing is waited
    for between the calls."""
    for uid, on in steps:
        await site.hass.services.async_call(
            "switch",
            "turn_on" if on else "turn_off",
            {"entity_id": switch_id(site, uid)},
            blocking=True,
        )
    await site.hass.async_block_till_done()


def agree(site: Site, uid: str, on: bool) -> None:
    """The switch as shown, the stored option and the settings the loop judges with say the same."""
    assert site.entry is not None
    assert switch_state(site, uid) == ("on" if on else "off")
    assert (uid in options_module.joining_of(site.entry.options)) is (not on)
    assert (uid in site.runtime.settings.joining) is (not on)
    assert site.view(uid).may_call is on


@pytest.mark.parametrize("link_first", [False, True])
@pytest.mark.parametrize("turning_off", [True, False], ids=["turned-off", "turned-on"])
async def test_a_switch_turned_while_the_plugin_is_being_set_up_is_shown_stored_and_judged_alike(
    site: Site, turning_off: bool, link_first: bool
) -> None:
    """An automation on the switch becoming available turns it before the set-up is over."""
    fired: list[str] = []

    @callback
    def automation(event: Event[Any]) -> None:
        entity_id = event.data["entity_id"]
        found = er.async_get(site.hass).async_get(entity_id)
        if (
            found is None
            or found.platform != DOMAIN
            or "_zone_may_call_" not in found.unique_id
            or entity_id in fired
        ):
            return
        fired.append(entity_id)
        site.hass.async_create_task(
            site.hass.services.async_call(
                "switch",
                "turn_off" if turning_off else "turn_on",
                {"entity_id": entity_id},
                blocking=True,
            )
        )

    unsubscribe = site.hass.bus.async_listen(EVENT_STATE_CHANGED, automation)
    try:
        await build(site, {"z1": "full"}, off=() if turning_off else ("z1",), link_first=link_first)
    finally:
        unsubscribe()
    assert len(fired) == 1  # the automation did run, while the set-up was going on
    await site.advance(SETTLED_S)
    agree(site, "z1", not turning_off)
    assert site.zone_request("z1").attributes["may_call"] is (not turning_off)
    assert heating(site) is (not turning_off)
    if turning_off:
        assert burns(site) == []
        assert site.heat().attributes["reason"] == HouseReason.ONLY_JOINING.value
    else:
        assert burns(site) == [True]


@pytest.mark.parametrize(
    "steps",
    [
        pytest.param((("z1", False), ("z2", True)), id="off-then-on"),
        pytest.param((("z2", True), ("z1", False)), id="on-then-off"),
    ],
)
async def test_a_script_handing_over_from_one_zone_to_another_never_stops_the_boiler(
    site: Site, steps: tuple[tuple[str, bool], ...]
) -> None:
    """z1 and z2 both ask and the boiler burns for z1; the script switches z1 off and z2 on."""
    await build(site, {"z1": "full", "z2": "full"}, off=("z2",))
    await site.advance(SETTLED_S)
    assert heating(site) is True
    sent = len(site.boiler.commands)
    await script(site, *steps)
    assert heating(site) is True
    await site.advance(JOINING_EVALUATE_S)
    assert heating(site) is True
    await site.advance(600)
    assert heating(site) is True
    assert site.boiler.commands[sent:] == []  # never False, True: nothing sent at all
    assert burns(site) == [True]
    agree(site, "z1", False)
    agree(site, "z2", True)
    assert stored(site) == ["z1"]
    assert site.share("z2").role is Role.COUNTED
    assert site.share("z1").role is Role.COUNTED  # held back, but it joins an open free zone


async def test_two_zones_turned_in_opposite_directions_twice_within_the_second_never_stop_it(
    site: Site,
) -> None:
    await build(site, {"z1": "full", "z2": "full"}, off=("z2",))
    await site.advance(SETTLED_S)
    sent = len(site.boiler.commands)
    await script(site, ("z1", False), ("z2", True), ("z1", True), ("z2", False))
    assert heating(site) is True
    await site.advance(JOINING_EVALUATE_S)
    await site.advance(600)
    assert heating(site) is True
    assert site.boiler.commands[sent:] == []
    assert burns(site) == [True]
    agree(site, "z1", True)
    agree(site, "z2", False)
    assert stored(site) == ["z2"]


async def test_a_turn_and_another_evaluation_within_the_second_decide_with_the_new_setting_once(
    site: Site,
) -> None:
    await build(site, {"z1": "full"})
    await site.advance(SETTLED_S)
    assert heating(site) is True
    await turn(site, "z1", False)
    assert heating(site) is True  # not judged yet
    site.runtime.async_evaluate()  # another evaluation within the second takes the new setting
    await site.hass.async_block_till_done()
    assert heating(site) is False
    assert site.heat().attributes["reason"] == HouseReason.ONLY_JOINING.value
    sent = len(site.boiler.commands)
    await tick(site, 2 * JOINING_EVALUATE_S)  # the second is over: nothing from an old setting
    assert site.boiler.commands[sent:] == []
    assert heating(site) is False
    assert burns(site) == [True, False]
    agree(site, "z1", False)


async def test_a_second_turn_within_the_second_does_not_put_the_judgement_off(site: Site) -> None:
    """The evaluation comes a second after the first turn, for all the turns until then; a turn at
    half a second does not move it to a second and a half."""
    await build(site, {"z1": "full", "z2": "quiet"})
    await site.advance(SETTLED_S)
    await turn(site, "z1", False)
    await tick(site, 0.5)
    await turn(site, "z2", False)
    await tick(site, 0.6)  # 1.1 s after the first turn: z1 is judged by now
    assert heating(site) is False
    assert burns(site) == [True, False]
    agree(site, "z1", False)
    await tick(site, JOINING_EVALUATE_S)  # a second after the last turn: z2 is judged too
    agree(site, "z2", False)
    assert burns(site) == [True, False]


@pytest.mark.parametrize("on", [False, True], ids=["turned-off", "turned-on"])
async def test_the_switch_shows_its_new_state_at_once_and_the_boiler_a_second_later(
    site: Site, on: bool
) -> None:
    await build(site, {"z1": "full"}, off=("z1",) if on else ())  # turned the other way round
    await site.advance(SETTLED_S)
    assert heating(site) is (not on)
    await turn(site, "z1", on)
    assert switch_state(site, "z1") == ("on" if on else "off")  # no clock moved
    assert site.runtime.settings.joining == (frozenset() if on else frozenset({"z1"}))
    await site.advance(JOINING_EVALUATE_S)
    agree(site, "z1", on)
    assert heating(site) is on


@pytest.mark.parametrize("how", ["unloaded", "disabled"])
async def test_a_turn_and_then_the_plugin_stopped_within_the_second_leaves_nothing_running(
    site: Site, how: str, caplog: pytest.LogCaptureFixture
) -> None:
    await build(site, {"z1": "full"})
    await site.advance(SETTLED_S)
    assert heating(site) is True
    assert site.entry is not None
    runtime = site.runtime
    await turn(site, "z1", False)  # the judgement is due in a second
    assert heating(site) is True
    if how == "unloaded":
        assert await site.hass.config_entries.async_unload(site.entry.entry_id)
    else:
        await site.hass.config_entries.async_set_disabled_by(
            site.entry.entry_id, ConfigEntryDisabler.USER
        )
    await site.hass.async_block_till_done()
    assert runtime.stopped is True
    assert runtime.command is None
    snapshot = runtime.snapshot
    commands = list(site.boiler.commands)
    decisions = len(site.boiler.decisions)
    await tick(site, 5 * JOINING_EVALUATE_S)
    assert runtime.snapshot is snapshot  # no evaluation after the stop
    assert site.boiler.commands == commands  # no command after it
    assert len(site.boiler.decisions) == decisions
    assert [r for r in caplog.records if r.levelno >= logging.ERROR] == []


@pytest.mark.parametrize("turn_off", [True, False], ids=["turned-off", "turned-on"])
async def test_a_switch_turned_while_the_options_form_is_open_and_saved_within_the_second_holds(
    site: Site, turn_off: bool
) -> None:
    await build(site, {"z1": "full"}, off=() if turn_off else ("z1",))
    await site.advance(SETTLED_S)
    assert site.entry is not None
    menu = await open_init(site.hass, site.entry)
    await turn(site, "z1", not turn_off)
    result = await save(site.hass, menu)  # no clock moved
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await site.hass.async_block_till_done()
    await site.advance(JOINING_EVALUATE_S)
    await site.advance(120)
    agree(site, "z1", not turn_off)
    assert heating(site) is (not turn_off)
    assert burns(site) == ([True, False] if turn_off else [True])


# --- control: the power criterion with a zone held back -------------------------------------------

POWER = {"house": {"power_on_w": 1500.0, "power_off_w": 800.0}}
"""Each zone of ``power_only`` adds 1000 W (2000 W at half its demand) and asks nothing: one of
them is under the start value, two are over it."""


def give_power(site: Site, *uids: str) -> None:
    for uid in uids:
        site.fakes[uid].entry_infos["device_power"] = 2000.0


@pytest.mark.parametrize(
    ("zones", "off", "heat"),
    [
        pytest.param(("f",), (), False, id="a-free-zone-alone-is-under-the-start-value"),
        pytest.param(("h",), ("h",), False, id="held-back-power-alone-gives-no-heat"),
        pytest.param(("h", "i"), ("h", "i"), False, id="two-held-back-zones-give-no-heat"),
        pytest.param(("f", "h"), ("h",), True, id="beside-a-free-zones-power-it-counts"),
        pytest.param(("f", "h"), (), True, id="both-free"),
    ],
)
async def test_the_power_criterion_counts_a_held_back_zones_power_only_beside_a_free_ones(
    site: Site, zones: tuple[str, ...], off: tuple[str, ...], heat: bool
) -> None:
    await build(site, dict.fromkeys(zones, "power_only"), off=off, options=POWER)
    give_power(site, *zones)
    await site.advance(900)
    assert site.heat().attributes["requests"] == 0.0  # no zone asks: the power decides
    assert site.snap.decision.power_on is heat
    assert heating(site) is heat
    assert site.heat().state == ("on" if heat else "off")
    assert burns(site)[:1] == ([True] if heat else [])


async def test_the_free_zones_power_gone_the_held_back_zones_power_ends_the_call_at_that_step(
    site: Site,
) -> None:
    await build(site, {"f": "power_only", "h": "power_only"}, off=("h",), options=POWER)
    give_power(site, "f", "h")
    await site.advance(900)
    assert heating(site) is True
    site.fakes["f"].on_percent = 0.0  # the free zone's power is gone; h still adds 1000 W
    await site.advance(30)
    assert heating(site) is False
    assert burns(site) == [True, False]
    await site.advance(900)
    assert heating(site) is False
    assert burns(site) == [True, False]


# --- control: the plugin stopped, VT not asking ---------------------------------------------------


@pytest.mark.parametrize("off", [pytest.param(True, id="switch-off"), pytest.param(False, id="on")])
async def test_with_the_plugin_stopped_the_command_is_none_and_vts_thresholds_decide(
    site: Site, off: bool
) -> None:
    await build(site, {"z1": "full"}, off=("z1",) if off else (), thresholds=True)
    await site.advance(SETTLED_S)
    runtime = site.runtime
    assert site.entry is not None
    assert await site.hass.config_entries.async_unload(site.entry.entry_id)
    await site.hass.async_block_till_done()
    assert runtime.stopped is True
    assert runtime.command is None  # whatever the switch
    assert runtime.answer is Outcome.DEFER
    assert site.api.get_central_boiler_decider() is None
    site.boiler.decide()  # VT decides, by its own thresholds, which say heat
    assert site.boiler.decisions[-1].asked is False
    assert heating(site) is True


async def test_with_vt_unable_to_ask_the_switch_is_still_kept_and_changes_nothing_sent(
    site: Site,
) -> None:
    site.vt_without_decider()
    site.add_zone("z1", **KINDS["full"])
    entry = await site.setup()
    site.link("z1")
    await site.advance(SETTLED_S)
    assert site.runtime.control.state.value == "unsupported"
    assert site.heat().attributes["control"] == "unsupported"
    assert site.runtime.answer is Outcome.HEAT  # its own answer, for the entities
    await turn(site, "z1", False)
    await site.advance(JOINING_EVALUATE_S)
    assert entry.options["joining"] == ["z1"]
    assert switch_state(site, "z1") == "off"
    assert site.runtime.failed is False
    assert site.heat().attributes["reason"] == HouseReason.ONLY_JOINING.value
    assert site.heat().attributes["control"] == "unsupported"


# --- the checks: "keeps asking" and the repair ----------------------------------------------------


@pytest.mark.parametrize(
    "zone",
    [
        pytest.param({"on_percent": 1.0}, id="1-5-k-short"),
        pytest.param({"on_percent": 1.0, "current_temperature": 18.5}, id="very-cold"),
    ],
)
async def test_a_zone_switched_off_adds_no_asking_time_and_the_count_goes_on_when_on(
    site: Site, zone: dict[str, Any]
) -> None:
    await build(site, {"z1": zone, "z2": "quiet"})
    await site.advance(300)
    before = site.view("z1").run_s
    assert before > 0
    await turn(site, "z1", False)
    await site.advance(JOINING_EVALUATE_S)
    held = (site.view("z1").run_s, site.view("z1").asking_share)
    await site.advance(600)
    assert (site.view("z1").run_s, site.view("z1").asking_share) == held
    assert site.view("z1").rogue is False
    await turn(site, "z1", True)
    assert site.view("z1").run_s == held[0]  # right after switching on: nothing added yet
    await site.advance(JOINING_EVALUATE_S)
    assert site.view("z1").run_s == held[0]  # the time off is not counted
    await site.advance(300)
    grown = site.view("z1").run_s - held[0]
    assert 270 <= grown <= 301  # the time since switching on, not the 600 s it was off


@pytest.fixture
async def issue_site(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> AsyncIterator[IssueSite]:
    freezer.move_to("2026-12-18 12:00:00+00:00")
    harness = IssueSite(hass, freezer)
    yield harness
    harness.close()
    entry = harness.entry
    if entry is not None and entry.state is ConfigEntryState.LOADED:
        await hass.config_entries.async_unload(entry.entry_id)


def quick_checks(real: Any) -> Any:
    """The real settings from the options, with the checks' times made short for the test."""

    def settings_from_options(raw: Any) -> Any:
        settings, problems = real(raw)
        return replace(
            settings, checks=replace(CheckParams(), rogue_min_run_s=100.0, rogue_hold_s=60.0)
        ), problems

    return settings_from_options


async def test_the_keeps_asking_repair_clears_with_the_switch_off_and_needs_its_time_again(
    issue_site: IssueSite, hass_storage: dict[str, Any]
) -> None:
    site = issue_site
    hass_storage[STORE_KEY] = {
        "version": STORE_VERSION,
        "minor_version": 1,
        "key": STORE_KEY,
        "data": {"zones": {"z1": dict(KEEPING)}},
    }
    site.healthy_vt()
    site.add_zone("z1", on_percent=1.0)
    site.add_zone("z2", **NO_ASK)
    real = options_module.settings_from_options
    with patch.object(options_module, "settings_from_options", side_effect=quick_checks(real)):
        await site.setup()
        site.link("z1")
        site.link("z2")
        await site.advance(SETTLED_S + 120)
        assert site.view("z1").rogue is True
        assert ZONE_ROGUE + "z1" in site.issues()
        assert site.entry is not None
        switch = er.async_get(site.hass).async_get_entity_id(
            "switch", DOMAIN, f"{site.entry.entry_id}_zone_may_call_z1"
        )
        assert switch is not None
        await site.hass.services.async_call(
            "switch", "turn_off", {"entity_id": switch}, blocking=True
        )
        await site.hass.async_block_till_done()
        await site.advance(JOINING_EVALUATE_S)
        assert ZONE_ROGUE + "z1" not in site.issues()  # cleared at the first evaluation
        await site.advance(600)
        assert site.view("z1").rogue is False
        assert ZONE_ROGUE + "z1" not in site.issues()
        await site.hass.services.async_call(
            "switch", "turn_on", {"entity_id": switch}, blocking=True
        )
        await site.hass.async_block_till_done()
        await site.advance(30)
        assert ZONE_ROGUE + "z1" not in site.issues()  # it needs its time over the share again
        await site.advance(150)
        assert site.view("z1").rogue is True
        assert ZONE_ROGUE + "z1" in site.issues()


# --- layout and texts -----------------------------------------------------------------------------


def test_the_switch_module_calls_no_service_and_writes_no_state() -> None:
    source = (PLUGIN / "switch.py").read_text(encoding="utf-8")
    for forbidden in ("async_call(", "async_set(", "async_fire(", "vt_boundary", "versatile"):
        assert forbidden not in source, forbidden


def test_the_switch_platform_is_forwarded_beside_the_two_others() -> None:
    from custom_components.vtherm_fine_grained_demand import PLATFORMS

    assert PLATFORMS == ("binary_sensor", "sensor", "switch")


def test_the_new_texts_are_in_both_languages_with_the_same_placeholders() -> None:
    en = json.loads((PLUGIN / "translations/en.json").read_text(encoding="utf-8"))["entity"]
    pl = json.loads((PLUGIN / "translations/pl.json").read_text(encoding="utf-8"))["entity"]
    paths = [
        ("switch", "zone_may_call", "name"),
        ("sensor", "zone_request", "state_attributes", "rule", "state", "very_cold"),
        ("sensor", "zone_request", "state_attributes", "role", "state", "joins"),
        ("sensor", "zone_request", "state_attributes", "may_call", "name"),
        ("binary_sensor", "heat_call", "state_attributes", "reason", "state", "only_joining"),
        ("binary_sensor", "heat_call", "state_attributes", "zones_joining", "name"),
    ]
    for path in paths:
        texts = []
        for language in (en, pl):
            node: Any = language
            for key in path:
                assert key in node, (path, key)
                node = node[key]
            assert isinstance(node, str)
            assert node.strip() != ""
            texts.append(node)
        assert ("{zone}" in texts[0]) == ("{zone}" in texts[1]), path
        assert texts[0] != texts[1], path  # the Polish one is translated


def test_the_switch_name_names_the_zone() -> None:
    for language in ("en", "pl"):
        data = json.loads((PLUGIN / f"translations/{language}.json").read_text(encoding="utf-8"))
        assert "{zone}" in data["entity"]["switch"]["zone_may_call"]["name"]


async def test_a_switch_of_the_plugin_is_on_the_entrys_one_device(site: Site) -> None:
    await build(site, {"z1": "quiet"})
    await site.advance(60)
    assert site.entry is not None
    assert len({e.device_id for e in site.plugin_entries()}) == 1
    registry_entry = er.async_get(site.hass).async_get(switch_id(site, "z1"))
    assert registry_entry is not None
    assert registry_entry.config_entry_id == site.entry.entry_id
