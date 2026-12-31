"""The diagnostics download: what a maintainer is given and what is held back.

Written from plan-0.1 item E3 (§6.5, §8.4, E3-14, E3-34) and the control plan (plan-0.1-g §7.5,
§7.7, §9), not from the code. The download holds the versions, the entry's state and options, the
settings, the last snapshot in full, the stored totals and the runtime's part (what VT gets: the
command and the answer with its age, whether the plugin is blind, the control with its state,
whether the last evaluation failed, whether the runtime is stopped); entity ids, zone titles and the
stored pick of an older build are redacted, VT's entry ids stay (so a maintainer can match VT's own
diagnostics). It passes Home Assistant's JSON encoder with a ``frozenset`` in the settings and NaN
in a reading, and an entry that is not running gives what it can and never raises.
"""

from __future__ import annotations

import json
import math
from collections.abc import Iterator, Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any
from unittest.mock import PropertyMock, patch

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.components.diagnostics import REDACTED
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import __version__ as HA_VERSION
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.json import json_bytes
from homeassistant.loader import IntegrationNotFound
from homeassistant.setup import async_setup_component
from homeassistant.util.unit_system import METRIC_SYSTEM, US_CUSTOMARY_SYSTEM
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.components.diagnostics import get_diagnostics_for_config_entry

from custom_components.vtherm_zone_boiler_demand import diagnostics as diagnostics_module
from custom_components.vtherm_zone_boiler_demand import runtime as runtime_module
from custom_components.vtherm_zone_boiler_demand.const import DOMAIN
from custom_components.vtherm_zone_boiler_demand.core.heat import HeatReason, Pump
from custom_components.vtherm_zone_boiler_demand.core.house import Outcome
from custom_components.vtherm_zone_boiler_demand.core.params import HeatParams, HouseParams, Way
from custom_components.vtherm_zone_boiler_demand.core.reading import Problem
from custom_components.vtherm_zone_boiler_demand.diagnostics import (
    async_get_config_entry_diagnostics,
    plain,
)
from custom_components.vtherm_zone_boiler_demand.heat import HeatWatch
from custom_components.vtherm_zone_boiler_demand.runtime import ControlState, ZbdRuntime
from tests.test_entities import (
    NO_ASK,
    POWER_W,
    PUMP_ID,
    SETTLED_S,
    THRESHOLD_W,
    TITLE,
    Site,
    idle_the_zone,
    until_the_boiler_stops,
)
from tests.vt_fakes import (
    VT_DOMAIN,
    OtherDecider,
    climate_entity,
    reset_vtherm_api_class,
    set_state,
)

ROOT = Path(__file__).resolve().parents[1]
PLUGIN_VERSION = json.loads(
    (ROOT / "custom_components/vtherm_zone_boiler_demand/manifest.json").read_text("utf-8")
)["version"]
VT_VERSION = json.loads(
    (ROOT / "vendor/custom_components/versatile_thermostat/manifest.json").read_text("utf-8")
)["version"]
BASE = {"versions", "entry", "temperature_differences"}
"""What every download holds, whether or not the plugin runs."""
TOP = {
    "versions",
    "entry",
    "temperature_differences",
    "settings",
    "settings_problems",
    "runtime",
    "snapshot",
    "totals",
    "issues",  # E3b: the repairs the plugin tracks (§6.5)
    "heat",  # K: the "Heat unavailable" sensor's watch, beside runtime and snapshot
}
HEAT_KEYS = {"unavailable", "reason", "pump", "boiler", "off_for_s"}
SNAPSHOT_KEYS = {
    "at",
    "decision",
    "boiler_on",
    "central",
    "registration",
    "others",
    "threshold_w",
    "zones",
    "compare",
    "held_off",
    "held_for_s",
    "held_off_signal",
}
RUNTIME_KEYS = {
    "command",
    "answer",
    "answer_age_s",
    "blind",
    "clock",
    "control",
    "failed",
    "stopped",
}
CONTROL_KEYS = {"status", "other", "asked", "configured", "left_on", "unanswered", "state"}
ASKED_KEYS = {"thresholds", "boiler_on", "answer", "at"}
COMMAND_IDS = ("script.test_boiler_on", "script.test_boiler_off")
"""What the fake zones carry as VT's two boiler commands: entity ids of the house."""
COMPARE_KEYS = {
    "last",
    "kind",
    "since",
    "judged",
    "counted_since",
    "agree_s",
    "needless_s",
    "waiting_s",
    "unjudged_s",
    "needless_spells",
    "waiting_spells",
}
REDACTED_KEYS = {"title", "entity_id", "boiler_entity_id", "pump_entity_id"}
PICK = "switch.test_picked_boiler"
TITLES = {"z1": "Zone Alpha", "z2": "Zone Beta", "z3": "Zone Gamma"}


@pytest.fixture(autouse=True)
def _fresh_vt_api_class() -> Any:
    reset_vtherm_api_class()
    yield
    reset_vtherm_api_class()


@pytest.fixture
async def site(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> Site:
    freezer.move_to("2026-12-18 12:00:00+00:00")
    return Site(hass, freezer)


async def house(site: Site, **setup: Any) -> Site:
    """Three zones with titles of their own: z1 asks and is open, z2 asks but is closed, z3's
    temperature goes silent; VT asks the plugin."""
    site.vt()
    site.add_zone("z1", title=TITLES["z1"], on_percent=1.0)
    site.add_zone("z2", title=TITLES["z2"], on_percent=1.0, active=False)
    site.add_zone("z3", title=TITLES["z3"], **NO_ASK)
    site.add_zone("z4", title="Zone Delta", counted=False)
    await site.setup(**setup)
    for uid in ("z1", "z2", "z3"):
        site.link(uid)
    await site.advance(SETTLED_S)
    site.go_silent("z3")
    await site.advance(60)
    assert site.view("z3").problem is Problem.STALE
    assert site.snap.decision.outcome is Outcome.HEAT
    return site


async def diagnostics(site: Site) -> dict[str, Any]:
    assert site.entry is not None
    return await async_get_config_entry_diagnostics(site.hass, site.entry)


def unwrap(node: Any) -> Any:
    """Read-only views (the runtime hands out ``mappingproxy`` at every level) as plain dicts."""
    if isinstance(node, Mapping):
        return {key: unwrap(value) for key, value in node.items()}
    return node


def walk(node: Any) -> Iterator[tuple[str, Any]]:
    """Every (key, value) pair of nested mappings and lists."""
    if isinstance(node, dict):
        for key, value in node.items():
            yield key, value
            yield from walk(value)
    elif isinstance(node, list | tuple):
        for item in node:
            yield from walk(item)


# --- a running entry ------------------------------------------------------------------------------


async def test_a_running_entry_gives_every_section_of_the_plan(site: Site) -> None:
    site = await house(site)
    data = await diagnostics(site)
    assert set(data) == TOP
    assert data["versions"] == {
        "plugin": PLUGIN_VERSION,
        "home_assistant": HA_VERSION,
        "versatile_thermostat": VT_VERSION,
    }
    assert data["entry"]["state"] == "loaded"
    assert set(data["runtime"]) == RUNTIME_KEYS
    assert set(data["snapshot"]) == SNAPSHOT_KEYS
    compare = data["snapshot"]["compare"]
    assert set(compare) == COMPARE_KEYS  # the comparison with VT, as the plan's "in full"
    live = site.snap.compare
    assert compare["kind"] == live.kind.value
    assert compare["since"] == live.since
    assert compare["needless_spells"] == live.needless_spells
    assert compare["waiting_spells"] == live.waiting_spells
    assert compare["counted_since"] == live.counted_since
    assert data["snapshot"]["at"] == site.snap.at
    assert data["snapshot"]["registration"] == site.snap.registration.value
    assert data["snapshot"]["others"] == len(site.snap.others) == 1  # a count (§5), not the ids
    assert data["snapshot"]["decision"]["outcome"] == site.snap.decision.outcome.value
    assert data["snapshot"]["boiler_on"] is site.snap.boiler_on
    central = data["snapshot"]["central"]
    assert central["vt_loaded"] is site.snap.central.vt_loaded is True
    assert central["boiler"] == {"activate": True, "deactivate": True, "delay_s": 0.0}
    assert central["power_threshold_w"] == site.snap.central.power_threshold_w == THRESHOLD_W
    assert data["snapshot"]["threshold_w"] == site.snap.threshold_w == THRESHOLD_W
    for gone in ("boiler_source", "boiler_restored", "boiler_entity_id"):
        assert gone not in central


async def test_the_snapshot_holds_the_zones_readings_results_and_shares(site: Site) -> None:
    site = await house(site)
    snapshot = (await diagnostics(site))["snapshot"]
    zones = snapshot["zones"]
    assert [z["unique_id"] for z in zones] == ["z1", "z2", "z3"]  # VT's entry ids stay
    for zone, live in zip(zones, site.snap.zones, strict=True):
        assert zone["linked"] is live.linked
        assert zone["weight"] == live.weight
        assert zone["reading"]["given"]["demand"] == live.reading.given.demand
        assert zone["result"]["demand"] == live.result.demand
        assert zone["result"]["shortage_k"] == live.result.shortage_k
        assert zone["has_percent"] is live.has_percent
        assert zone["power_w"] == live.power_w
        assert zone["settings"]["way"] == "temperature"
        assert isinstance(zone["result"]["state"], dict)  # the zone's state, in full
    assert zones[2]["problem"] == "stale"
    assert zones[2]["reading"]["problem"] == "stale"
    assert zones[0]["problem"] is None
    shares = snapshot["decision"]["zones"]
    assert set(shares) == {"z1", "z2", "z3"}  # by VT's entry id
    for uid, share in site.snap.decision.zones.items():
        assert shares[uid]["role"] == share.role.value
        assert shares[uid]["part"] == share.part
        assert shares[uid]["asked_w"] is None  # by temperature
    assert snapshot["decision"]["shortage_fill"] == site.snap.decision.shortage_fill
    assert snapshot["decision"]["asked_w"] is None
    assert "fill" not in snapshot["decision"]


async def test_the_power_threshold_as_read_now_stands_beside_the_one_decided_with(
    site: Site,
) -> None:
    """While VT's threshold cannot be read the last one stands: the file shows both."""
    site.way = Way.PERCENT
    site = await house(site)
    site.vt_power("0.3", "kW")
    await site.advance(60)
    snapshot = (await diagnostics(site))["snapshot"]
    assert (snapshot["central"]["power_threshold_w"], snapshot["threshold_w"]) == (300, 300)
    assert snapshot["zones"][0]["power_w"] == POWER_W
    share = snapshot["decision"]["zones"]["z1"]
    assert share["part"] == pytest.approx(POWER_W / 300)
    assert share["own_limit"] == 300  # watts
    assert share["asked_w"] == pytest.approx(POWER_W)
    assert snapshot["decision"]["asked_w"] == pytest.approx(POWER_W)
    assert snapshot["decision"]["shortage_fill"] is None
    # why the call goes on: the sum holds it, to its start less the hysteresis; no watts of its own
    assert snapshot["decision"]["end_w"] == 300 - HouseParams().hysteresis_w
    assert share["end_w"] is None
    state = snapshot["decision"]["state"]
    assert (state["sum_on"], state["own_on"]) == (True, [])
    site.vt_power("unavailable")
    await site.advance(60)
    snapshot = (await diagnostics(site))["snapshot"]
    assert (snapshot["central"]["power_threshold_w"], snapshot["threshold_w"]) == (None, 300)
    assert snapshot["decision"]["outcome"] == "heat"


async def test_a_zone_by_power_without_a_threshold_has_its_watts_in_the_file(site: Site) -> None:
    site.way = Way.PERCENT
    site.vt()
    site.vt_power("0")
    site.add_zone("z1", title=TITLES["z1"], on_percent=1.0)
    await site.setup()
    site.link("z1")
    await site.advance(SETTLED_S)
    data = await diagnostics(site)
    share = data["snapshot"]["decision"]["zones"]["z1"]
    assert (share["asked_w"], share["own_limit"]) == (POWER_W, None)
    assert data["snapshot"]["central"]["power_threshold_w"] == 0.0  # off, told from "not read"
    assert not data["snapshot"]["threshold_w"]
    assert data["snapshot"]["decision"]["outcome"] == "idle"
    json_bytes(data)


async def test_the_snapshot_names_the_role_and_reason_in_plain_words(site: Site) -> None:
    """A zone that needs heat with its valve shut: the role and the reason come out as the enums'
    texts, in plain JSON."""
    site.vt()
    site.add_zone("z1", title=TITLES["z1"], on_percent=1.0, active=False)
    site.add_zone("z2", title=TITLES["z2"], **NO_ASK)
    await site.setup()
    site.link("z1")
    site.link("z2")
    await site.advance(SETTLED_S)
    snapshot = (await diagnostics(site))["snapshot"]
    assert snapshot["decision"]["zones"]["z1"]["role"] == "closed"
    assert snapshot["decision"]["zones"]["z2"]["role"] == "warm"
    assert snapshot["decision"]["reason"] == "not_open"
    json_bytes(snapshot)  # plain data, whatever the enums are


async def test_the_settings_are_plain_data_with_each_zones_record(site: Site) -> None:
    record = {"way": "percent", "start_by": "helps", "keep": "never"}
    site = await house(site, options={"zones": {"z2": record}})
    data = await diagnostics(site)
    settings = data["settings"]
    assert set(settings) == {"house", "checks", "zones", "heat", "held_off"}
    assert settings["house"]["limit_k"] == HouseParams().limit_k  # read, never a literal
    assert "limit_pct" not in settings["house"]
    assert settings["house"]["hysteresis_w"] == HouseParams().hysteresis_w
    assert settings["heat"] == {"overrun_s": HeatParams().overrun_s, "pump_entity_id": None}
    assert set(settings["zones"]) == {"z1", "z2", "z3", "z4"}
    assert settings["zones"]["z2"] == {
        "way": "percent",
        "may_call": False,
        "keep": "never",
        "own": None,
    }
    assert "end_pct" not in data["entry"]["options"].get("house", {})
    assert settings["zones"]["z1"]["way"] == "temperature"
    assert data["settings_problems"] == []
    json_bytes(data)


@pytest.mark.parametrize(
    "stored",
    [
        pytest.param("z1", id="a-text"),
        pytest.param(5, id="a-number"),
        pytest.param(None, id="none"),
        pytest.param(["z1"], id="a-list"),
    ],
)
async def test_zone_records_that_are_unusable_are_named_and_no_zone_has_a_way(
    site: Site, stored: Any
) -> None:
    site.vt()
    site.add_zone("z1", title=TITLES["z1"], on_percent=1.0)
    await site.setup(options={"zones": stored})
    site.link("z1")
    await site.advance(SETTLED_S)
    data = await diagnostics(site)
    assert data["settings"]["zones"] == {}
    assert data["settings_problems"] == ["zones"]
    assert data["snapshot"]["zones"][0]["settings"]["way"] is None
    assert data["snapshot"]["decision"]["zones"]["z1"]["role"] == "no_way"
    assert site.snap.decision.outcome is not Outcome.HEAT
    json_bytes(data)


async def test_one_zones_unusable_record_is_named_and_the_others_still_call(site: Site) -> None:
    site = await house(site, options={"zones": {"z2": True}})
    data = await diagnostics(site)
    assert data["settings_problems"] == ["zones.z2"]
    assert "z2" not in data["settings"]["zones"]
    assert data["snapshot"]["decision"]["zones"]["z2"]["role"] == "no_way"
    assert site.snap.decision.outcome is Outcome.HEAT


async def test_the_options_of_the_older_build_are_dropped_silently_and_the_pick_is_redacted(
    site: Site,
) -> None:
    """Stored options of older builds (the boiler pick, the start delay, the zones' group and the
    lists of zones) are not settings any more and are no problem: they are kept as stored in the
    entry's options, the pick redacted, and nothing of them reaches the settings."""
    options = {
        "boiler_entity_id": PICK,
        "house": {"start_delay_s": 300.0},
        "zone": {"settle_max_s": 600.0},
        "alone": ["z1"],
        "joining": ["z2"],
    }
    site = await house(site, options=options)
    data = await diagnostics(site)
    assert data["settings_problems"] == []
    assert data["entry"]["options"]["boiler_entity_id"] == REDACTED
    assert data["entry"]["options"]["house"] == {"start_delay_s": 300.0}  # as stored
    assert set(data["settings"]) == {"house", "checks", "zones", "heat", "held_off"}
    for name in ("start_delay_s", "settle_max_s", "boiler_entity_id", "alone", "joining"):
        assert name not in json.dumps(data["settings"])
    assert PICK not in json.dumps(data)


async def test_the_entity_that_holds_the_heating_off_is_redacted_and_the_hold_is_told(
    site: Site,
) -> None:
    held = "input_boolean.heating_off"
    set_state(site.hass, held, "off")
    site = await house(site, options={"held_off": {"entity_id": held}})
    set_state(site.hass, held, "on")
    await site.advance(120)
    data = await diagnostics(site)
    snapshot = data["snapshot"]
    assert (snapshot["held_off"], snapshot["held_off_signal"]) == (True, "on")
    assert snapshot["held_for_s"] == pytest.approx(site.snap.held_for_s)
    assert data["settings"]["held_off"] == {"entity_id": REDACTED}
    assert data["entry"]["options"]["held_off"] == {"entity_id": REDACTED}
    assert held not in json.dumps(data)


async def test_stored_settings_that_cannot_be_used_are_named(site: Site) -> None:
    site = await house(site, options={"house": []})
    data = await diagnostics(site)
    assert data["settings_problems"] == ["house"]
    assert data["entry"]["options"]["house"] == []  # the options as stored


async def test_the_totals_are_the_runtimes(site: Site) -> None:
    site = await house(site)
    data = await diagnostics(site)
    live = json.loads(json.dumps(unwrap(site.runtime.totals)))
    assert data["totals"] == live
    assert set(data["totals"]) == {"zones", "compare"}
    assert set(data["totals"]["zones"]) == {"z1", "z2", "z3"}


# --- the runtime's part: what VT gets and whether it follows --------------------------------------


def data_times_are_on(clock: float, snapshot: dict[str, Any]) -> bool:
    """The core's times lie on the runtime's clock, not on the time of day of ``at``."""
    since = [zone["result"]["open_since"] for zone in snapshot["zones"]]
    return all(start is None or start <= clock for start in since)


async def test_a_clock_that_fails_is_none_in_the_download_and_nothing_else_is_lost(
    site: Site,
) -> None:
    site = await house(site)
    with patch.object(site.runtime, "_clock", side_effect=RuntimeError("no clock")):
        data = await diagnostics(site)
    assert data["runtime"]["clock"] is None
    assert set(data["runtime"]) == RUNTIME_KEYS
    assert data["snapshot"] is not None
    json_bytes(data)


async def test_the_runtime_part_holds_what_vt_gets_and_whether_it_follows(site: Site) -> None:
    site = await house(site)
    runtime = site.runtime
    part = (await diagnostics(site))["runtime"]
    assert set(part) == RUNTIME_KEYS
    assert part["command"] is runtime.command is True
    assert part["answer"] == runtime.answer.value == Outcome.HEAT.value
    assert isinstance(part["answer_age_s"], float)
    assert 0.0 <= part["answer_age_s"] <= 60.0  # the last judged evaluation is a tick old
    assert part["blind"] is False
    assert part["failed"] is False
    assert part["stopped"] is False
    assert part["clock"] == runtime.now()  # what the core's times are measured on
    assert data_times_are_on(part["clock"], (await diagnostics(site))["snapshot"])
    control = part["control"]
    assert set(control) == CONTROL_KEYS
    assert control["status"] == "registered"
    assert control["other"] is None
    assert control["configured"] is True
    assert control["left_on"] is False
    assert control["unanswered"] is False
    assert control["state"] == runtime.control.state.value == ControlState.ACTIVE.value
    asked = control["asked"]
    assert set(asked) == ASKED_KEYS
    assert asked["thresholds"] is False  # what VT's own rule said
    assert asked["boiler_on"] in (True, False, None)
    assert asked["answer"] is True
    assert isinstance(asked["at"], float)


async def test_the_command_and_the_answer_are_the_same_fact(site: Site) -> None:
    """The answer is the command as a word: heat, idle, or defer where there is none."""
    site = await house(site)
    for command, answer in ((True, "heat"), (False, "idle"), (None, "defer")):
        with patch.object(ZbdRuntime, "command", new_callable=PropertyMock, return_value=command):
            part = (await diagnostics(site))["runtime"]
        assert part["command"] is command
        assert part["answer"] == answer


async def test_the_answer_age_is_how_long_ago_the_house_was_last_judged(site: Site) -> None:
    site = await house(site)
    first = (await diagnostics(site))["runtime"]["answer_age_s"]
    site.break_read("z1")
    site.break_read("z2")
    site.break_read("z3")
    await site.advance(90)  # nothing is judged now: the age grows with the clock
    later = (await diagnostics(site))["runtime"]["answer_age_s"]
    assert later - first >= 60.0
    assert (await diagnostics(site))["runtime"]["command"] is True  # 120 s are not over


async def test_a_blind_plugin_says_so_and_its_answer_stands_then_goes(site: Site) -> None:
    site = await house(site)
    for uid in ("z1", "z2", "z3"):
        site.break_read(uid)
    await site.advance(60)
    part = (await diagnostics(site))["runtime"]
    assert part["blind"] is True
    assert part["command"] is True  # the last answer still stands for 120 s
    assert part["failed"] is False  # blind is not a failed evaluation
    await site.advance(90)
    part = (await diagnostics(site))["runtime"]
    assert part["blind"] is True
    assert part["command"] is None
    assert part["answer"] == "defer"
    assert part["answer_age_s"] > 120.0


async def test_a_recovering_plugin_has_an_age_but_no_command(site: Site) -> None:
    """After a gap the answer comes back only after 180 s of judged evaluations: the age is small
    (it was judged just now) and the command is none."""
    site = await house(site)
    for uid in ("z1", "z2", "z3"):
        site.break_read(uid)
    await site.advance(150)
    for uid in ("z1", "z2"):
        site.fix_read(uid)
    await site.advance(60)
    part = (await diagnostics(site))["runtime"]
    assert part["blind"] is False
    assert part["command"] is None
    assert part["answer"] == "defer"
    assert part["answer_age_s"] <= 60.0


async def test_the_control_of_a_vt_that_cannot_ask_is_unsupported(site: Site) -> None:
    site.vt_without_decider()
    site.add_zone("z1", on_percent=1.0)
    await site.setup()
    site.link("z1")
    await site.advance(SETTLED_S)
    part = (await diagnostics(site))["runtime"]
    assert part["control"]["status"] == "unsupported"
    assert part["control"]["state"] == "unsupported"
    assert part["control"]["asked"] is None
    assert part["control"]["configured"] is None
    assert part["command"] is True  # the plugin judges all the same


async def test_the_control_of_a_taken_place_names_the_other_decider_and_nothing_of_the_house(
    site: Site,
) -> None:
    api = site.vt()
    api.register_central_boiler_decider(OtherDecider(answer=None))
    site.add_zone("z1", title=TITLES["z1"], on_percent=1.0)
    await site.setup()
    site.link("z1")
    await site.advance(SETTLED_S)
    data = await diagnostics(site)
    control = data["runtime"]["control"]
    assert control["status"] == "taken"
    assert control["state"] == "taken"
    assert isinstance(control["other"], str)
    assert "OtherDecider" in control["other"]  # the module and class: a maintainer's fact
    assert control["asked"] is None  # VT asks the other, not the plugin
    text = json.dumps(data, default=str)
    assert TITLES["z1"] not in text
    assert climate_entity("z1") not in text
    json_bytes(data)


async def test_the_control_of_a_boiler_without_commands_is_not_configured(site: Site) -> None:
    site.vt()
    site.boiler.has_activate = False
    site.boiler.has_deactivate = False
    site.add_zone("z1", on_percent=1.0, commands=False)
    await site.setup()
    site.link("z1")
    await site.advance(SETTLED_S)
    data = await diagnostics(site)
    assert data["runtime"]["control"]["state"] == "not_configured"
    assert data["runtime"]["control"]["configured"] is False
    assert data["snapshot"]["central"]["boiler"] == {
        "activate": False,
        "deactivate": False,
        "delay_s": 0.0,
    }


async def test_commands_that_are_not_in_vts_settings_are_unknown_not_missing(site: Site) -> None:
    """Missing: where VT's settings carry no command key at all the plugin cannot tell, and says
    so (None), not "missing" (False)."""
    site.vt()
    site.add_zone("z1", on_percent=1.0, commands=None)
    await site.setup()
    site.link("z1")
    await site.advance(SETTLED_S)
    data = await diagnostics(site)
    assert data["snapshot"]["central"]["boiler"]["activate"] is None
    assert data["snapshot"]["central"]["boiler"]["deactivate"] is None
    assert data["runtime"]["command"] is True  # the plugin decides all the same
    json.dumps(data, allow_nan=False)


async def test_the_control_of_a_vt_that_never_asks_is_waiting(site: Site) -> None:
    site.vt()
    site.boiler.starting = True
    site.add_zone("z1", on_percent=1.0)
    await site.setup()
    site.link("z1")
    await site.advance(SETTLED_S)
    control = (await diagnostics(site))["runtime"]["control"]
    assert control["status"] == "registered"
    assert control["asked"] is None
    assert control["state"] == "waiting"
    assert control["unanswered"] is True  # accepted requests, no question for 90 s


async def test_without_vt_the_runtime_part_is_blind_and_waiting(site: Site) -> None:
    await site.setup()
    data = await diagnostics(site)
    part = data["runtime"]
    assert part["blind"] is True
    assert part["command"] is None
    assert part["answer"] == "defer"
    assert part["control"]["status"] == "waiting"
    assert part["control"]["state"] == "waiting"
    assert data["snapshot"]["zones"] == []
    json.dumps(data, allow_nan=False)


async def test_a_stopped_runtime_has_no_command_and_no_registration(site: Site) -> None:
    site = await house(site)
    runtime = site.runtime
    await runtime.async_stop()
    part = (await diagnostics(site))["runtime"]
    assert part["stopped"] is True
    assert part["command"] is None
    assert part["answer"] == "defer"
    assert part["control"]["status"] == "off"
    assert part["control"]["state"] == "waiting"


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf], ids=repr)
async def test_a_number_that_is_not_finite_in_the_runtime_part_is_none_not_a_crash(
    site: Site, bad: float
) -> None:
    """Wrong: a time or an age that is NaN or infinite is shown as nothing, and the download stays
    plain JSON a strict encoder takes."""
    site = await house(site)
    real = site.runtime.control
    assert real.asked is not None
    odd = replace(real, asked=replace(real.asked, at=bad))
    with (
        patch.object(ZbdRuntime, "control", new_callable=PropertyMock, return_value=odd),
        patch.object(ZbdRuntime, "answer_age_s", new_callable=PropertyMock, return_value=bad),
    ):
        data = await diagnostics(site)
    assert data["runtime"]["answer_age_s"] is None
    assert data["runtime"]["control"]["asked"]["at"] is None
    json.dumps(data, allow_nan=False)
    json_bytes(data)


async def test_an_answer_the_plugin_does_not_know_is_given_as_its_text(site: Site) -> None:
    """Mixed up: whatever the runtime hands over that is not a known kind is its text, never the
    object (which the encoder could not write)."""
    site = await house(site)
    real = site.runtime.control
    assert real.asked is not None
    odd: Any = replace(real, other=Unknown(), asked=replace(real.asked, thresholds=Unknown()))
    with patch.object(ZbdRuntime, "control", new_callable=PropertyMock, return_value=odd):
        data = await diagnostics(site)
    assert data["runtime"]["control"]["other"] == "an unknown thing"
    assert data["runtime"]["control"]["asked"]["thresholds"] == "an unknown thing"
    json_bytes(data)


async def test_the_comparison_holds_no_title_and_no_entity_id(site: Site) -> None:
    """The comparison is numbers and a kind: nothing in it is redacted, and nothing needs to be."""
    site = await house(site, options={"boiler_entity_id": PICK})
    compare = (await diagnostics(site))["snapshot"]["compare"]
    assert not {key for key, _ in walk(compare)} & REDACTED_KEYS
    text = json.dumps(compare)
    for title in (*TITLES.values(), "Zone Delta"):
        assert title not in text
    for entity_id in (*COMMAND_IDS, PICK, *(climate_entity(uid) for uid in TITLES)):
        assert entity_id not in text
    json_bytes(compare)


class Unknown:
    def __str__(self) -> str:
        return "an unknown thing"


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (Unknown(), "an unknown thing"),
        (Path("some/where"), "some/where"),
        (b"bytes", "b'bytes'"),
        (1 + 2j, "(1+2j)"),
    ],
    ids=["object", "path", "bytes", "complex"],
)
def test_a_value_of_a_kind_the_plugin_does_not_know_is_given_as_its_text(
    value: object, expected: str
) -> None:
    """Never a crash and never the object itself, which the JSON encoder could not write."""
    assert plain(value) == expected
    assert plain({"a": [value]}) == {"a": [expected]}
    json_bytes(plain({"a": [value]}))


async def test_a_failed_evaluation_is_said_and_the_last_snapshot_kept(site: Site) -> None:
    """The last answer stands for a while (VT still gets it), so the runtime's part says it
    beside ``failed``; later there is none."""
    site = await house(site)
    with patch.object(runtime_module, "read_central", side_effect=RuntimeError("boom")):
        site.runtime.async_evaluate()
        data = await diagnostics(site)
        assert data["runtime"]["failed"] is True
        assert data["runtime"]["answer"] == "heat"  # what VT gets: it is 30 s old
        assert data["runtime"]["command"] is True
        assert data["snapshot"] is not None
        assert [z["unique_id"] for z in data["snapshot"]["zones"]] == ["z1", "z2", "z3"]
        await site.advance(150)
        data = await diagnostics(site)
    assert data["runtime"]["failed"] is True
    assert data["runtime"]["command"] is None  # too old: VT's thresholds decide
    assert data["runtime"]["answer"] == "defer"
    assert data["runtime"]["answer_age_s"] > 120
    assert data["snapshot"] is not None


# --- what is held back ----------------------------------------------------------------------------


async def test_no_zone_title_and_no_entity_id_is_in_the_download(site: Site) -> None:
    site = await house(site, options={"alone": ["z1"], "boiler_entity_id": PICK})
    data = await diagnostics(site)
    text = json.dumps(data, default=str)
    for title in (*TITLES.values(), "Zone Delta"):
        assert title not in text, title
    for entity_id in (*(climate_entity(uid) for uid in TITLES), *COMMAND_IDS, PICK):
        assert entity_id not in text, entity_id
    assert "script." not in text  # VT's boiler commands are shown as present or missing only
    assert PICK not in json.dumps(data["entry"])


async def test_the_titles_the_entity_ids_and_the_pick_are_redacted_wherever_they_occur(
    site: Site,
) -> None:
    site = await house(site, options={"boiler_entity_id": PICK})
    data = await diagnostics(site)
    seen: dict[str, int] = dict.fromkeys(REDACTED_KEYS, 0)
    for key, value in walk(data):
        if key in REDACTED_KEYS:
            assert value in (REDACTED, None, ""), (key, value)
            seen[key] += value == REDACTED
    assert seen["title"] >= 3  # each counted zone's
    assert seen["entity_id"] >= 3
    assert seen["boiler_entity_id"] == 1  # the stored pick of the older build, and nowhere else
    assert data["entry"]["options"]["boiler_entity_id"] == REDACTED
    assert data["snapshot"]["zones"][0]["title"] == REDACTED
    assert data["snapshot"]["zones"][0]["entity_id"] == REDACTED


async def test_a_zone_with_an_empty_title_leaks_nothing_and_crashes_nothing(site: Site) -> None:
    site.vt()
    site.add_zone("z1", title="", on_percent=1.0)
    await site.setup()
    site.link("z1")
    await site.advance(SETTLED_S)
    data = await diagnostics(site)
    assert data["snapshot"]["zones"][0]["title"] in (REDACTED, "")
    json_bytes(data)


async def test_a_title_that_looks_like_an_entity_id_is_still_not_shown(site: Site) -> None:
    site.vt()
    site.add_zone("z1", title="climate.living_room", on_percent=1.0)
    await site.setup()
    site.link("z1")
    await site.advance(SETTLED_S)
    text = json.dumps(await diagnostics(site), default=str)
    assert "living_room" not in text


# --- JSON -----------------------------------------------------------------------------------------


async def test_the_download_passes_the_json_encoder_with_a_frozenset_and_nan(site: Site) -> None:
    """The trap: Home Assistant's encoder turns a set into a list but not a frozenset, and a bare
    NaN is not JSON. Both are in the data, and neither reaches the output."""
    site = await house(site)
    snapshot = site.snap
    zones = list(snapshot.zones)
    reading = zones[0].reading
    zones[0] = replace(
        zones[0],
        asking_share=math.inf,
        reading=replace(
            reading,
            given=replace(reading.given, current=math.nan, target=-math.inf),
        ),
        power_w=math.inf,
        result=replace(zones[0].result, demand=math.nan, shortage_k=math.inf),
    )
    bad = replace(
        snapshot,
        zones=tuple(zones),
        decision=replace(
            snapshot.decision, shortage_fill=math.inf, asked_w=math.nan, end_w=math.nan
        ),
        central=replace(
            snapshot.central,
            count_threshold=math.nan,
            power_threshold=math.inf,
            power_threshold_w=math.inf,
        ),
        threshold_w=math.nan,
    )
    totals = {
        "zones": {"z1": {"run_s": math.nan, "asked_s": math.inf}},
        "compare": {},
        "seen": frozenset({"z2", "z1"}),
    }
    with (
        patch.object(ZbdRuntime, "snapshot", new_callable=PropertyMock, return_value=bad),
        patch.object(ZbdRuntime, "totals", new_callable=PropertyMock, return_value=totals),
    ):
        data = await diagnostics(site)
    json_bytes(data)  # Home Assistant's own encoder
    json.dumps(data, allow_nan=False)  # and a strict one: no NaN, no infinity
    zone = data["snapshot"]["zones"][0]
    assert zone["reading"]["given"]["current"] is None
    assert zone["reading"]["given"]["target"] is None
    assert zone["power_w"] is None
    assert zone["result"]["demand"] is None
    assert zone["result"]["shortage_k"] is None
    assert zone["asking_share"] is None
    assert data["snapshot"]["decision"]["shortage_fill"] is None
    assert data["snapshot"]["decision"]["asked_w"] is None
    assert data["snapshot"]["decision"]["end_w"] is None
    assert data["snapshot"]["central"]["count_threshold"] is None
    assert data["snapshot"]["central"]["power_threshold"] is None
    assert data["snapshot"]["central"]["power_threshold_w"] is None
    assert data["snapshot"]["threshold_w"] is None
    assert data["totals"]["zones"]["z1"] == {"run_s": None, "asked_s": None}
    assert data["totals"]["seen"] == ["z1", "z2"]


async def test_every_value_of_a_normal_download_is_plain_json(site: Site) -> None:
    site = await house(site, options={"zones": {"z2": {"way": "percent", "start_by": "helps"}}})
    data = await diagnostics(site)
    assert json.loads(json.dumps(data, allow_nan=False)) == data  # nothing a round trip changes
    json_bytes(data)


# --- the versions ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "error",
    [IntegrationNotFound(VT_DOMAIN), RuntimeError("boom"), ValueError("x")],
    ids=["not-found", "runtime-error", "value-error"],
)
async def test_vt_not_installed_or_unreadable_is_a_none_version_never_a_crash(
    site: Site, error: Exception
) -> None:
    site = await house(site)
    real = diagnostics_module.async_get_integration

    async def fake(hass: HomeAssistant, domain: str) -> Any:
        if domain == VT_DOMAIN:
            raise error
        return await real(hass, domain)

    with patch.object(diagnostics_module, "async_get_integration", fake):
        data = await diagnostics(site)
    assert data["versions"]["versatile_thermostat"] is None
    assert data["versions"]["plugin"] == PLUGIN_VERSION
    assert data["versions"]["home_assistant"] == HA_VERSION
    assert set(data) == TOP


@pytest.mark.parametrize(
    "system", [METRIC_SYSTEM, US_CUSTOMARY_SYSTEM], ids=["celsius", "fahrenheit"]
)
async def test_every_temperature_difference_is_said_to_be_in_kelvin_whatever_homes_unit(
    site: Site, system: Any
) -> None:
    """The settings, the options and the snapshot hold differences in kelvin; one line says so, in
    a Celsius home and in a Fahrenheit one alike."""
    site.hass.config.units = system
    data = await diagnostics(await house(site, options={"house": {"limit_k": 0.4}}))
    assert data["temperature_differences"] == "kelvin"
    assert data["settings"]["house"]["limit_k"] == 0.4  # kelvin, never converted
    assert data["entry"]["options"]["house"] == {"limit_k": 0.4}
    json.dumps(data, allow_nan=False)


async def test_a_download_of_an_entry_not_running_says_the_unit_of_its_options_too(
    hass: HomeAssistant,
) -> None:
    hass.config.units = US_CUSTOMARY_SYSTEM
    entry = MockConfigEntry(
        domain=DOMAIN, data={}, options={"house": {"limit_k": 0.4}}, title=TITLE
    )
    entry.add_to_hass(hass)
    data = await async_get_config_entry_diagnostics(hass, entry)
    assert data["temperature_differences"] == "kelvin"
    assert data["entry"]["options"]["house"] == {"limit_k": 0.4}  # as stored, in kelvin


# --- an entry that is not running -----------------------------------------------------------------


async def test_an_entry_that_was_never_set_up_gives_the_versions_and_the_entry(
    hass: HomeAssistant,
) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN, data={}, options={"boiler_entity_id": PICK, "alone": ["z1"]}, title=TITLE
    )
    entry.add_to_hass(hass)
    data = await async_get_config_entry_diagnostics(hass, entry)
    assert set(data) == BASE
    assert data["temperature_differences"] == "kelvin"
    assert data["entry"]["state"] == ConfigEntryState.NOT_LOADED.value
    assert data["entry"]["options"]["boiler_entity_id"] == REDACTED
    assert data["entry"]["options"]["alone"] == ["z1"]
    assert data["versions"]["plugin"] == PLUGIN_VERSION
    json_bytes(data)


async def test_a_setup_that_failed_gives_the_versions_and_the_entry(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to("2026-12-18 12:00:00+00:00")
    entry = MockConfigEntry(domain=DOMAIN, data={}, title=TITLE)
    entry.add_to_hass(hass)
    with patch.object(runtime_module, "ZbdRuntime", side_effect=RuntimeError("boom")):
        assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_ERROR
    data = await async_get_config_entry_diagnostics(hass, entry)
    assert set(data) == BASE
    assert data["entry"]["state"] == ConfigEntryState.SETUP_ERROR.value


async def test_a_runtime_data_that_is_not_the_plugins_runtime_is_not_running(
    hass: HomeAssistant,
) -> None:
    """Mixed up: whatever else sits in ``runtime_data`` is not read."""
    entry = MockConfigEntry(domain=DOMAIN, data={}, title=TITLE)
    entry.add_to_hass(hass)
    for wrong in ("text", 5, {"snapshot": 1}, object()):
        entry.runtime_data = wrong
        data = await async_get_config_entry_diagnostics(hass, entry)
        assert set(data) == BASE


async def test_a_runtime_without_a_snapshot_gives_none_and_does_not_raise(
    hass: HomeAssistant,
) -> None:
    entry = MockConfigEntry(domain=DOMAIN, data={}, title=TITLE)
    entry.add_to_hass(hass)
    entry.runtime_data = ZbdRuntime(hass, entry)  # created, never started: nothing evaluated
    data = await async_get_config_entry_diagnostics(hass, entry)
    assert set(data) == TOP
    assert data["snapshot"] is None
    assert data["heat"] is None  # no watch was made for this runtime
    assert data["runtime"]["answer"] == "defer"
    assert data["runtime"]["stopped"] is False
    assert isinstance(data["runtime"].pop("clock"), float)
    assert data["issues"] == {}  # no watcher: no repair tracked
    # nothing was judged, nothing registered, nothing asked: every part says so and none is wrong
    assert data["runtime"] == {
        "command": None,
        "answer": "defer",
        "answer_age_s": None,
        "blind": False,
        "control": {
            "status": "off",
            "other": None,
            "asked": None,
            "configured": None,
            "left_on": False,
            "unanswered": False,
            "state": "waiting",
        },
        "failed": False,
        "stopped": False,
    }
    json.dumps(data, allow_nan=False)
    json_bytes(data)


async def test_an_entry_unloaded_gives_what_it_can(site: Site) -> None:
    site = await house(site)
    assert site.entry is not None
    assert await site.hass.config_entries.async_unload(site.entry.entry_id)
    await site.hass.async_block_till_done()
    data = await diagnostics(site)
    assert data["entry"]["state"] == ConfigEntryState.NOT_LOADED.value
    assert {"versions", "entry"} <= set(data)
    if "runtime" in data:  # a stopped runtime still held by the entry
        assert data["runtime"]["stopped"] is True
        assert data["runtime"]["answer"] == "defer"  # stopped: VT's thresholds decide
        assert data["runtime"]["command"] is None
        assert data["runtime"]["control"]["status"] == "off"
        assert data["runtime"]["control"]["state"] == "waiting"
    json_bytes(data)


async def test_the_diagnostics_write_nothing(site: Site) -> None:
    site = await house(site)
    before = {s.entity_id: s for s in site.hass.states.async_all()}
    await diagnostics(site)
    after = {s.entity_id: s for s in site.hass.states.async_all()}
    assert after == before


# --- through Home Assistant's own download --------------------------------------------------------


async def test_home_assistants_download_holds_the_plugins_data_and_no_zone_title(
    site: Site, hass_client: Any
) -> None:
    """E3-34: Home Assistant adds the domain's issues to the download; the plugin's are not
    persistent, so what it stores of them carries no placeholder, hence no zone title."""
    site = await house(site, options={"boiler_entity_id": PICK})
    assert site.entry is not None
    ir.async_create_issue(
        site.hass,
        DOMAIN,
        "zone_unreadable_z3",
        config_entry_id=site.entry.entry_id,
        is_fixable=False,
        is_persistent=False,
        severity=ir.IssueSeverity.WARNING,
        translation_key="zone_stale",
        translation_placeholders={"zone": TITLES["z3"]},
    )
    data = await get_diagnostics_for_config_entry(site.hass, hass_client, site.entry)
    assert set(data) == TOP
    assert data["snapshot"]["zones"][0]["title"] == REDACTED
    assert await async_setup_component(site.hass, "diagnostics", {})
    client = await hass_client()
    response = await client.get(f"/api/diagnostics/config_entry/{site.entry.entry_id}")
    body = await response.text()
    payload = json.loads(body)
    assert payload["issues"]  # Home Assistant lists the issue ...
    for title in (*TITLES.values(), "Zone Delta"):
        assert title not in body  # ... and nothing of the whole download names a zone
    for entity_id in (*COMMAND_IDS, PICK, *(climate_entity(uid) for uid in TITLES)):
        assert entity_id not in body


# --- the issues section (E3b, §6.5, E3-34) --------------------------------------------------------
#
# The repairs as the plugin tracks them and Home Assistant shows them, by issue id: whether raised,
# the time pending, the key, whether shown, whether the user ignored it. No placeholders, so no
# zone title; the ids carry VT's entry ids.

ISSUE_FIELDS = {"raised", "pending_s", "key", "shown", "ignored"}


def ignore(site: Site, issue_id: str) -> None:
    """The user ignores the repair in Settings."""
    ir.async_ignore_issue(site.hass, DOMAIN, issue_id, True)


async def test_a_running_entry_lists_its_repairs_with_their_state(site: Site) -> None:
    from custom_components.vtherm_zone_boiler_demand.issues import VT_HOLD

    await site.setup()  # no VT
    await site.advance(5 * 60, step=60)
    data = await diagnostics(site)
    assert set(data) == TOP
    pending = data["issues"]["vt_missing"]
    assert set(pending) == ISSUE_FIELDS
    assert pending["raised"] is False
    assert 0.0 < pending["pending_s"] < VT_HOLD.raise_s
    assert pending["key"] == "vt_missing"
    assert pending["shown"] is False
    assert pending["ignored"] is False
    await site.advance(VT_HOLD.raise_s, step=60)
    data = await diagnostics(site)
    raised = data["issues"]["vt_missing"]
    assert set(raised) == ISSUE_FIELDS
    assert raised["raised"] is True
    assert raised["shown"] is True
    assert raised["ignored"] is False
    assert raised["pending_s"] == 0.0
    ignore(site, "vt_missing")
    data = await diagnostics(site)
    assert data["issues"]["vt_missing"]["ignored"] is True
    assert data["issues"]["vt_missing"]["shown"] is True
    json_bytes(data)


async def test_a_healthy_house_lists_no_repair_as_raised(site: Site) -> None:
    """VT asks the plugin, both commands are there: nothing is raised."""
    site = await house(site)
    await site.advance(300)
    data = await diagnostics(site)
    assert data["runtime"]["control"]["state"] == "active"
    for issue_id, issue in data["issues"].items():
        assert set(issue) == ISSUE_FIELDS, issue_id
        assert issue["raised"] is not True, issue_id
        assert issue["shown"] is False, issue_id


async def test_a_vt_that_cannot_ask_has_its_repair_raised_at_once_in_the_download(
    site: Site,
) -> None:
    from custom_components.vtherm_zone_boiler_demand.issues import CONTROL_HOLD

    site.vt_without_decider()
    site.add_zone("z1", on_percent=1.0)
    await site.setup()
    site.link("z1")
    await site.advance(SETTLED_S)
    data = await diagnostics(site)
    issue = data["issues"]["control_unsupported"]
    assert set(issue) == ISSUE_FIELDS
    assert issue["raised"] is True
    assert issue["shown"] is True
    assert issue["key"] == "control_unsupported"
    assert CONTROL_HOLD.raise_s == 0.0
    assert data["runtime"]["control"]["state"] == "unsupported"


async def test_another_decider_has_its_repair_and_no_name_in_the_issues_section(site: Site) -> None:
    """The placeholder of the repair is the other decider's name; the download holds no
    placeholder, so the issues section names it nowhere."""
    api = site.vt()
    api.register_central_boiler_decider(OtherDecider(answer=None))
    site.add_zone("z1", on_percent=1.0)
    await site.setup()
    site.link("z1")
    await site.advance(SETTLED_S)
    data = await diagnostics(site)
    issue = data["issues"]["control_taken"]
    assert issue["raised"] is True
    assert issue["shown"] is True
    assert issue["key"] == "control_taken"
    assert "OtherDecider" not in json.dumps(data["issues"])
    assert "decider" not in {key for key, _ in walk(data["issues"])}


async def test_the_issues_section_names_no_zone_title_and_no_entity_id(site: Site) -> None:
    from custom_components.vtherm_zone_boiler_demand.issues import ZONE_HOLD, ZONE_UNREADABLE

    site = await house(site)
    await site.advance(ZONE_HOLD.raise_s + 600, step=600)  # z3 has been silent for an hour
    data = await diagnostics(site)
    issue = data["issues"][ZONE_UNREADABLE + "z3"]  # VT's entry id in the id, as the plan says
    assert issue["raised"] is True
    assert issue["shown"] is True
    assert issue["key"] == "zone_stale"
    text = json.dumps(data["issues"], default=str)
    for title in (*TITLES.values(), "Zone Delta"):
        assert title not in text
    for entity_id in (*COMMAND_IDS, *(climate_entity(uid) for uid in TITLES)):
        assert entity_id not in text
    json_bytes(data)


# --- the "Heat unavailable" sensor's section (plan K §5) -----------------------------------------


def test_the_pumps_entity_id_is_redacted_wherever_it_occurs() -> None:
    assert "pump_entity_id" in diagnostics_module.TO_REDACT
    assert {"title", "entity_id", "boiler_entity_id"} <= diagnostics_module.TO_REDACT


async def test_the_heat_section_stands_beside_the_runtime_and_the_snapshot(site: Site) -> None:
    site = await house(site)
    data = await diagnostics(site)
    assert set(data) == TOP
    assert set(data["heat"]) == HEAT_KEYS
    assert data["heat"] == {
        "unavailable": False,
        "reason": HeatReason.BOILER_ON.value,
        "pump": Pump.NOT_SET.value,
        "boiler": True,
        "off_for_s": None,
    }
    json_bytes(data)
    json.dumps(data, allow_nan=False)


async def test_the_heat_section_counts_the_seconds_since_the_boiler_stopped(site: Site) -> None:
    site = await house(site)
    idle_the_zone(site)
    await until_the_boiler_stops(site)
    await site.advance(60)
    heat = (await diagnostics(site))["heat"]
    assert heat["boiler"] is False
    assert heat["unavailable"] is False
    assert heat["reason"] == HeatReason.OVERRUN.value
    assert isinstance(heat["off_for_s"], float)
    assert 59.0 <= heat["off_for_s"] <= 61.0
    await site.advance(HeatParams().overrun_s)
    heat = (await diagnostics(site))["heat"]
    assert heat["unavailable"] is True
    assert heat["reason"] == HeatReason.MINUTES_OVER.value


async def test_a_chosen_pump_is_shown_by_its_state_and_its_id_is_nowhere(site: Site) -> None:
    site.hass.states.async_set(PUMP_ID, "on")
    site = await house(site, options={"heat": {"pump_entity_id": PUMP_ID, "overrun_s": 600.0}})
    data = await diagnostics(site)
    assert data["heat"]["pump"] == Pump.RUNNING.value
    # with a pump chosen the minutes are not used: the settings hold the default, never the stored
    default = HeatParams().overrun_s
    assert data["settings"]["heat"] == {"overrun_s": default, "pump_entity_id": REDACTED}
    assert data["entry"]["options"]["heat"] == {"overrun_s": 600.0, "pump_entity_id": REDACTED}
    text = json.dumps(data, default=str)
    assert PUMP_ID not in text
    assert "test_pump" not in text
    assert "pump_entity_id" in {key for key, _ in walk(data)}  # the key is there, the value not


async def test_a_stored_pump_that_cannot_be_used_is_named_and_not_shown(site: Site) -> None:
    site = await house(site, options={"heat": {"pump_entity_id": "sensor.not_a_pump"}})
    data = await diagnostics(site)
    assert "heat.pump_entity_id" in data["settings_problems"]
    assert data["settings"]["heat"]["pump_entity_id"] is None
    assert data["heat"]["pump"] == Pump.NOT_SET.value
    assert "not_a_pump" not in json.dumps(data, default=str)


async def test_without_a_watch_the_heat_section_is_none_and_the_rest_is_there(
    site: Site,
) -> None:
    with patch.object(HeatWatch, "async_start", side_effect=RuntimeError("cannot start")):
        site = await house(site)
    data = await diagnostics(site)
    assert set(data) == TOP
    assert data["heat"] is None
    assert data["runtime"]["answer"] == Outcome.HEAT.value
    json_bytes(data)


@pytest.mark.parametrize(
    "bad",
    [math.nan, math.inf, -math.inf, 10**400],
    ids=["nan", "inf", "minus-inf", "beyond-a-float"],
)
async def test_a_number_of_the_watch_that_is_no_finite_number_is_none_not_a_crash(
    site: Site, bad: Any
) -> None:
    site = await house(site)
    with patch.object(HeatWatch, "off_for_s", new_callable=PropertyMock, return_value=bad):
        data = await diagnostics(site)
    json_bytes(data)
    json.dumps(data, allow_nan=False)
    assert data["heat"]["off_for_s"] is None
    assert set(data["heat"]) == HEAT_KEYS


@pytest.mark.parametrize("name", ["unavailable", "reason", "pump", "boiler", "off_for_s"])
async def test_a_watch_that_raises_leaves_the_download_whole(site: Site, name: str) -> None:
    """Missing or wrong: whatever the watch does, the download is still made, JSON, with the other
    sections as they are."""
    site = await house(site)
    with patch.object(
        HeatWatch, name, new_callable=PropertyMock, side_effect=RuntimeError("broken")
    ):
        data = await diagnostics(site)
    json_bytes(data)
    assert data["heat"] is None or set(data["heat"]) == HEAT_KEYS
    assert data["runtime"]["answer"] == Outcome.HEAT.value
    assert set(data["snapshot"]) == SNAPSHOT_KEYS


async def test_the_heat_section_of_an_entry_that_is_not_running_is_not_there(
    hass: HomeAssistant,
) -> None:
    entry = MockConfigEntry(domain=DOMAIN, data={}, options={"heat": {"overrun_s": 600.0}})
    entry.add_to_hass(hass)
    data = await async_get_config_entry_diagnostics(hass, entry)
    assert set(data) == BASE
    assert "heat" not in data


async def test_the_diagnostics_do_not_move_the_watch(site: Site) -> None:
    site = await house(site)
    idle_the_zone(site)
    await until_the_boiler_stops(site)
    await site.hass.async_block_till_done()  # the watch hears VT's question a turn later
    first = (await diagnostics(site))["heat"]
    again = (await diagnostics(site))["heat"]
    assert again == first  # nothing moves with the clock: reading is not stepping
    assert {key: first[key] for key in ("unavailable", "reason", "pump", "boiler")} == {
        "unavailable": False,
        "reason": HeatReason.OVERRUN.value,
        "pump": Pump.NOT_SET.value,
        "boiler": False,
    }
