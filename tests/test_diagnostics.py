"""The diagnostics download: what a maintainer is given and what is held back.

Written from plan-0.1 item E3 (§6.5, §8.4, E3-14, E3-34), not from the code. The download holds the
versions, the entry's state and options, the settings, the last snapshot in full and the stored
totals; entity ids, zone titles and the stored pick are redacted, VT's entry ids stay (so a
maintainer can match VT's own diagnostics). It passes Home Assistant's JSON encoder with a
``frozenset`` in the settings and NaN in a reading, and an entry that is not running gives what it
can and never raises.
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
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.components.diagnostics import get_diagnostics_for_config_entry

from custom_components.vtherm_fine_grained_demand import diagnostics as diagnostics_module
from custom_components.vtherm_fine_grained_demand import runtime as runtime_module
from custom_components.vtherm_fine_grained_demand.const import DOMAIN
from custom_components.vtherm_fine_grained_demand.core.house import Outcome
from custom_components.vtherm_fine_grained_demand.core.params import HouseParams
from custom_components.vtherm_fine_grained_demand.core.reading import Problem
from custom_components.vtherm_fine_grained_demand.diagnostics import (
    async_get_config_entry_diagnostics,
    plain,
)
from custom_components.vtherm_fine_grained_demand.runtime import FgdRuntime
from tests.test_entities import BOILER, NO_ASK, SETTLED_S, TITLE, Site
from tests.vt_fakes import VT_DOMAIN, climate_entity, reset_vtherm_api_class, set_state

ROOT = Path(__file__).resolve().parents[1]
PLUGIN_VERSION = json.loads(
    (ROOT / "custom_components/vtherm_fine_grained_demand/manifest.json").read_text("utf-8")
)["version"]
VT_VERSION = json.loads(
    (ROOT / "vendor/custom_components/versatile_thermostat/manifest.json").read_text("utf-8")
)["version"]
TOP = {
    "versions",
    "entry",
    "settings",
    "settings_problems",
    "runtime",
    "snapshot",
    "totals",
    "issues",  # E3b: the repairs the plugin tracks (§6.5)
}
SNAPSHOT_KEYS = {"at", "decision", "central", "registration", "others", "zones", "compare"}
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
REDACTED_KEYS = {"title", "entity_id", "boiler_entity_id"}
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
    sensor goes silent; VT's boiler sensor is there."""
    site.vt()
    site.add_boiler("off")
    site.add_zone("z1", title=TITLES["z1"], on_percent=1.0)
    site.add_zone("z2", title=TITLES["z2"], on_percent=1.0, active=False)
    site.add_zone("z3", title=TITLES["z3"], **NO_ASK)
    site.add_zone("z4", title="Zone Delta", counted=False)
    await site.setup(**setup)
    for uid in ("z1", "z2", "z3"):
        site.link(uid)
    await site.advance(SETTLED_S)
    set_state(site.hass, "sensor.test_temp_z3", "unavailable")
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
    assert data["runtime"] == {
        "answer": site.runtime.answer.value,
        "failed": False,
        "stopped": False,
    }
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
    assert data["snapshot"]["central"]["boiler"] == site.snap.central.boiler.value
    assert data["snapshot"]["central"]["boiler_source"] == site.snap.central.boiler_source.value
    assert data["snapshot"]["central"]["boiler_restored"] is site.snap.central.boiler_restored


async def test_the_snapshot_holds_the_zones_readings_results_and_shares(site: Site) -> None:
    site = await house(site)
    snapshot = (await diagnostics(site))["snapshot"]
    zones = snapshot["zones"]
    assert [z["unique_id"] for z in zones] == ["z1", "z2", "z3"]  # VT's entry ids stay
    for zone, live in zip(zones, site.snap.zones, strict=True):
        assert zone["linked"] is live.linked
        assert zone["weight"] == live.weight
        assert zone["reading"]["given"]["demand"] == live.reading.given.demand
        assert zone["result"]["request"] == live.result.request
        assert zone["result"]["reason"] == live.result.reason.value
        assert isinstance(zone["result"]["state"], dict)  # the zone's state, in full
    assert zones[2]["problem"] == "stale"
    assert zones[2]["reading"]["problem"] == "stale"
    assert zones[0]["problem"] is None
    shares = snapshot["decision"]["zones"]
    assert [s["role"] for s in shares] == [s.role.value for s in site.snap.decision.zones]
    assert len(shares) == 3


async def test_the_settings_are_plain_data_with_alone_a_sorted_list(site: Site) -> None:
    site = await house(site, options={"alone": ["z2", "z1"], "boiler_entity_id": PICK})
    data = await diagnostics(site)
    settings = data["settings"]
    assert settings["alone"] == ["z1", "z2"]
    assert isinstance(settings["alone"], list)
    assert settings["house"]["call_on"] == HouseParams().call_on  # read, never a literal
    assert {"zone", "house", "checks", "reading"} <= set(settings)
    assert settings["boiler_entity_id"] in (None, REDACTED)
    assert data["settings_problems"] == []


async def test_stored_settings_that_cannot_be_used_are_named(site: Site) -> None:
    site = await house(site, options={"zone": []})
    data = await diagnostics(site)
    assert data["settings_problems"] == ["zone"]
    assert data["entry"]["options"]["zone"] == []  # the options as stored


async def test_the_totals_are_the_runtimes(site: Site) -> None:
    site = await house(site)
    data = await diagnostics(site)
    live = json.loads(json.dumps(unwrap(site.runtime.totals)))
    assert data["totals"] == live
    assert set(data["totals"]) == {"zones", "compare"}
    assert set(data["totals"]["zones"]) == {"z1", "z2", "z3"}


async def test_the_comparison_holds_no_title_and_no_entity_id(site: Site) -> None:
    """The comparison is numbers and a kind: nothing in it is redacted, and nothing needs to be."""
    site = await house(site, options={"boiler_entity_id": PICK})
    compare = (await diagnostics(site))["snapshot"]["compare"]
    assert not {key for key, _ in walk(compare)} & REDACTED_KEYS
    text = json.dumps(compare)
    for title in (*TITLES.values(), "Zone Delta"):
        assert title not in text
    for entity_id in (BOILER, PICK, *(climate_entity(uid) for uid in TITLES)):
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
    site = await house(site)
    with patch.object(runtime_module, "read_central", side_effect=RuntimeError("boom")):
        site.runtime.async_evaluate()
    data = await diagnostics(site)
    assert data["runtime"]["failed"] is True
    assert data["runtime"]["answer"] == "defer"
    assert data["snapshot"] is not None
    assert [z["unique_id"] for z in data["snapshot"]["zones"]] == ["z1", "z2", "z3"]


# --- what is held back ----------------------------------------------------------------------------


async def test_no_zone_title_and_no_entity_id_is_in_the_download(site: Site) -> None:
    site = await house(site, options={"alone": ["z1"], "boiler_entity_id": PICK})
    data = await diagnostics(site)
    text = json.dumps(data, default=str)
    for title in (*TITLES.values(), "Zone Delta"):
        assert title not in text, title
    for entity_id in (*(climate_entity(uid) for uid in TITLES), BOILER, PICK):
        assert entity_id not in text, entity_id
    assert "sensor.test_temp" not in text
    assert "switch.test_heater" not in text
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
    assert seen["boiler_entity_id"] >= 2  # VT's sensor in the snapshot, the stored pick
    assert data["entry"]["options"]["boiler_entity_id"] == REDACTED
    assert data["snapshot"]["zones"][0]["title"] == REDACTED
    assert data["snapshot"]["zones"][0]["entity_id"] == REDACTED
    assert data["snapshot"]["central"]["boiler_entity_id"] == REDACTED


async def test_a_zone_with_an_empty_title_leaks_nothing_and_crashes_nothing(site: Site) -> None:
    site.vt()
    site.add_boiler("off")
    site.add_zone("z1", title="", on_percent=1.0)
    await site.setup()
    site.link("z1")
    await site.advance(SETTLED_S)
    data = await diagnostics(site)
    assert data["snapshot"]["zones"][0]["title"] in (REDACTED, "")
    json_bytes(data)


async def test_a_title_that_looks_like_an_entity_id_is_still_not_shown(site: Site) -> None:
    site.vt()
    site.add_boiler("off")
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
    site = await house(site, options={"alone": ["z1", "z2"]})
    assert isinstance(site.runtime.settings.alone, frozenset)
    snapshot = site.snap
    zones = list(snapshot.zones)
    reading = zones[0].reading
    zones[0] = replace(
        zones[0],
        asking_share=math.inf,
        reading=replace(
            reading,
            given=replace(reading.given, current=math.nan, target=-math.inf),
            power_w=math.inf,
        ),
        result=replace(zones[0].result, demand=math.nan, shortfall=math.inf),
    )
    bad = replace(
        snapshot,
        zones=tuple(zones),
        decision=replace(snapshot.decision, weighted=math.inf, power_w=math.nan),
        central=replace(snapshot.central, count_threshold=math.nan, power_threshold=math.inf),
    )
    totals = {"zones": {"z1": {"run_s": math.nan, "asked_s": math.inf}}, "compare": {}}
    with (
        patch.object(FgdRuntime, "snapshot", new_callable=PropertyMock, return_value=bad),
        patch.object(FgdRuntime, "totals", new_callable=PropertyMock, return_value=totals),
    ):
        data = await diagnostics(site)
    json_bytes(data)  # Home Assistant's own encoder
    json.dumps(data, allow_nan=False)  # and a strict one: no NaN, no infinity
    zone = data["snapshot"]["zones"][0]
    assert zone["reading"]["given"]["current"] is None
    assert zone["reading"]["given"]["target"] is None
    assert zone["reading"]["power_w"] is None
    assert zone["result"]["demand"] is None
    assert zone["result"]["shortfall"] is None
    assert zone["asking_share"] is None
    assert data["snapshot"]["decision"]["weighted"] is None
    assert data["snapshot"]["decision"]["power_w"] is None
    assert data["snapshot"]["central"]["count_threshold"] is None
    assert data["snapshot"]["central"]["power_threshold"] is None
    assert data["totals"]["zones"]["z1"] == {"run_s": None, "asked_s": None}
    assert data["settings"]["alone"] == ["z1", "z2"]


async def test_every_value_of_a_normal_download_is_plain_json(site: Site) -> None:
    site = await house(site, options={"alone": ["z1"]})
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


# --- an entry that is not running -----------------------------------------------------------------


async def test_an_entry_that_was_never_set_up_gives_the_versions_and_the_entry(
    hass: HomeAssistant,
) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN, data={}, options={"boiler_entity_id": PICK, "alone": ["z1"]}, title=TITLE
    )
    entry.add_to_hass(hass)
    data = await async_get_config_entry_diagnostics(hass, entry)
    assert set(data) == {"versions", "entry"}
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
    with patch.object(runtime_module, "FgdRuntime", side_effect=RuntimeError("boom")):
        assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_ERROR
    data = await async_get_config_entry_diagnostics(hass, entry)
    assert set(data) == {"versions", "entry"}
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
        assert set(data) == {"versions", "entry"}


async def test_a_runtime_without_a_snapshot_gives_none_and_does_not_raise(
    hass: HomeAssistant,
) -> None:
    entry = MockConfigEntry(domain=DOMAIN, data={}, title=TITLE)
    entry.add_to_hass(hass)
    entry.runtime_data = FgdRuntime(hass, entry)  # created, never started: nothing evaluated
    data = await async_get_config_entry_diagnostics(hass, entry)
    assert set(data) == TOP
    assert data["snapshot"] is None
    assert data["runtime"]["answer"] == "defer"
    assert data["runtime"]["stopped"] is False
    assert data["issues"] == {}  # no watcher: no repair tracked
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
        assert data["runtime"]["answer"] == "defer"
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
    for entity_id in (BOILER, PICK, *(climate_entity(uid) for uid in TITLES)):
        assert entity_id not in body


# --- the issues section (E3b, §6.5, E3-34) --------------------------------------------------------
#
# The repairs as the plugin tracks them and Home Assistant shows them, by issue id: whether raised,
# the time pending, the key, whether shown, whether the user ignored it. No placeholders, so no
# zone title; the ids carry VT's entry ids.

ISSUE_FIELDS = {"raised", "pending_s", "key", "shown", "ignored"}


@pytest.fixture
async def issue_site(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> Any:
    from tests.test_issues import IssueSite

    freezer.move_to("2026-12-18 12:00:00+00:00")
    harness = IssueSite(hass, freezer)
    yield harness
    harness.close()


async def test_a_running_entry_lists_its_repairs_with_their_state(issue_site: Any) -> None:
    from custom_components.vtherm_fine_grained_demand.issues import VT_HOLD

    site = issue_site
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
    site.ignore("vt_missing")
    data = await diagnostics(site)
    assert data["issues"]["vt_missing"]["ignored"] is True
    assert data["issues"]["vt_missing"]["shown"] is True
    json_bytes(data)


async def test_a_healthy_house_lists_no_repair_as_raised(issue_site: Any) -> None:
    from tests.test_issues import healthy_house

    site = await healthy_house(issue_site)
    data = await diagnostics(site)
    for issue_id, issue in data["issues"].items():
        assert set(issue) == ISSUE_FIELDS, issue_id
        assert issue["raised"] is not True, issue_id
        assert issue["shown"] is False, issue_id


async def test_the_issues_section_names_no_zone_title_and_no_entity_id(
    issue_site: Any, hass_storage: dict[str, Any]
) -> None:
    from custom_components.vtherm_fine_grained_demand.issues import ZONE_ROGUE
    from tests.test_issues import rogue_house

    site = await rogue_house(issue_site, hass_storage)
    title = site.view("z1").title
    data = await diagnostics(site)
    issue = data["issues"][ZONE_ROGUE + "z1"]  # VT's entry id in the id, as the plan says
    assert issue["raised"] is True
    assert issue["shown"] is True
    assert issue["key"] == "zone_rogue"
    text = json.dumps(data["issues"], default=str)
    assert title not in text
    for entity_id in (BOILER, climate_entity("z1"), "sensor.test_temp_z1"):
        assert entity_id not in text
    json_bytes(data)
