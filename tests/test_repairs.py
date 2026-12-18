"""The fix flows: the boiler pick and the reset of a zone that keeps asking.

Written from plan-0.1 item E3 (§5, §6.9, §6.10a, §8.9, E3-11, E3-12, E3-20), not from the code. The
flows are started and driven through Home Assistant's repairs flow manager, as the repairs page
does. What is checked: the pick is offered only for the repair that can use it and stored in the
plugin's own options (every other key kept) with one reload; a wrong entity, a missing one or one
of the plugin's own is refused with a clear error and nothing is stored; VT's own sensor, once
really there, wins; the reset sets one zone's totals to zero and nothing else; an abort leaves
everything as it was. Nothing is ever written to VT: no service call, no change of its entries or
states — also when a repair's data names an entry that is not the plugin's.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any
from unittest.mock import patch

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant import data_entry_flow
from homeassistant.components.repairs import ConfirmRepairFlow, repairs_flow_manager
from homeassistant.config_entries import ConfigEntries, ConfigEntryDisabler, ConfigEntryState
from homeassistant.const import EVENT_CALL_SERVICE
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.setup import async_setup_component

from custom_components.vtherm_fine_grained_demand.const import DOMAIN
from custom_components.vtherm_fine_grained_demand.issues import VT_HOLD, ZONE_ROGUE
from custom_components.vtherm_fine_grained_demand.repairs import (
    BoilerPickFlow,
    RogueResetFlow,
    async_create_fix_flow,
)
from custom_components.vtherm_fine_grained_demand.runtime import FgdRuntime
from custom_components.vtherm_fine_grained_demand.vt_boundary import BoilerSource, BoilerState
from tests.test_entities import BOILER, NO_ASK
from tests.test_issues import IssueSite, rogue_house
from tests.vt_fakes import VT_DOMAIN, reset_vtherm_api_class, set_state

PICK = "input_boolean.test_pick"
HEAT_CALL = "heat_call"


@pytest.fixture(autouse=True)
def _fresh_vt_api_class() -> Any:
    reset_vtherm_api_class()
    yield
    reset_vtherm_api_class()


@pytest.fixture
async def site(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> AsyncIterator[IssueSite]:
    freezer.move_to("2026-12-18 12:00:00+00:00")
    harness = IssueSite(hass, freezer)
    yield harness
    harness.close()


# --- the houses and the flows ---------------------------------------------------------------------


async def missing_boiler_house(site: IssueSite, **setup: Any) -> IssueSite:
    """VT's boiler sensor left in the registry as an orphan; the repair raised after its hold."""
    site.vt()
    site.orphan_boiler()
    site.add_zone("z1", **NO_ASK)
    set_state(site.hass, PICK, "off")
    await site.setup(**setup)
    site.link("z1")
    await site.advance(VT_HOLD.raise_s + 120)
    assert "boiler_missing" in site.issues()
    return site


async def start(site: IssueSite, issue_id: str) -> Any:
    assert await async_setup_component(site.hass, "repairs", {})
    return await repairs_flow_manager(site.hass).async_init(DOMAIN, context={"issue_id": issue_id})


async def submit(site: IssueSite, flow_id: str, user_input: Any) -> Any:
    return await repairs_flow_manager(site.hass).async_configure(flow_id, user_input)


async def refused(site: IssueSite, flow_id: str, user_input: Any) -> Any:
    """What a submission that is not accepted gives: the form again with an error, or Home
    Assistant's own refusal of the data. Never a finished flow."""
    try:
        result = await submit(site, flow_id, user_input)
    except data_entry_flow.InvalidData:
        return None
    assert result["type"] is FlowResultType.FORM, result
    return result


def options_of(site: IssueSite) -> dict[str, Any]:
    assert site.entry is not None
    return dict(site.entry.options)


def vt_snapshot(site: IssueSite) -> tuple[dict[str, Any], dict[str, Any]]:
    entries = {
        entry.entry_id: (dict(entry.data), dict(entry.options))
        for entry in site.hass.config_entries.async_entries(VT_DOMAIN)
    }
    states = {
        state.entity_id: (state.state, dict(state.attributes))
        for state in site.hass.states.async_all()
        if state.entity_id.startswith(("climate.", "binary_sensor.test_", "switch.", "number."))
    }
    return entries, states


class ServiceCalls:
    def __init__(self, hass: HomeAssistant) -> None:
        self.calls: list[Event] = []
        hass.bus.async_listen(EVENT_CALL_SERVICE, self._record)

    @callback
    def _record(self, event: Event) -> None:
        self.calls.append(event)


# --- the dispatch ---------------------------------------------------------------------------------


async def test_the_pick_and_the_reset_are_the_flows_of_their_repairs(hass: HomeAssistant) -> None:
    pick = await async_create_fix_flow(hass, "boiler_missing", {"entry_id": "e"})
    assert isinstance(pick, BoilerPickFlow)
    reset = await async_create_fix_flow(hass, ZONE_ROGUE + "z1", {"entry_id": "e", "zone": "z1"})
    assert isinstance(reset, RogueResetFlow)


@pytest.mark.parametrize(
    ("issue_id", "data"),
    [
        ("boiler_missing", None),
        ("boiler_missing", {}),
        ("boiler_missing", {"entry_id": None}),
        ("boiler_missing", {"entry_id": 5}),
        ("boiler_missing", {"entry_id": 1.5}),
        ("boiler_missing", {"zone": "z1"}),
        ("boiler_missing_again", {"entry_id": "e"}),
        ("zone_rogue_z1", None),
        ("zone_rogue_z1", {}),
        ("zone_rogue_z1", {"entry_id": "e"}),
        ("zone_rogue_z1", {"zone": "z1"}),
        ("zone_rogue_z1", {"entry_id": "e", "zone": 5}),
        ("zone_rogue_z1", {"entry_id": 5, "zone": "z1"}),
        ("zone_rogue_z1", {"entry_id": None, "zone": None}),
        ("vt_missing", {"entry_id": "e", "zone": "z1"}),
        ("zone_never_z1", {"entry_id": "e", "zone": "z1"}),
        ("zone_unreadable_z1", {"entry_id": "e", "zone": "z1"}),
        ("zone_rogue", {"entry_id": "e", "zone": "z1"}),  # the key, not an id with a zone
        ("", {"entry_id": "e", "zone": "z1"}),
        ("something_else", None),
    ],
    ids=repr,
)
async def test_anything_else_is_a_plain_confirmation_and_never_a_pick_or_a_reset(
    hass: HomeAssistant, issue_id: str, data: Any
) -> None:
    """Negative: unknown ids, data without the entry or the zone, or with the wrong types: the
    plugin never starts a flow that writes on data it cannot read."""
    flow = await async_create_fix_flow(hass, issue_id, data)
    assert isinstance(flow, ConfirmRepairFlow)


async def test_a_repair_that_is_not_fixable_cannot_be_opened(site: IssueSite) -> None:
    await site.setup()  # VT missing
    await site.advance(VT_HOLD.raise_s + 120)
    assert site.issue("vt_missing").is_fixable is False
    assert await async_setup_component(site.hass, "repairs", {})
    with pytest.raises(data_entry_flow.UnknownStep):
        await repairs_flow_manager(site.hass).async_init(DOMAIN, context={"issue_id": "vt_missing"})


# --- the boiler pick ------------------------------------------------------------------------------


async def test_the_pick_form_asks_for_one_entity(site: IssueSite) -> None:
    await missing_boiler_house(site)
    result = await start(site, "boiler_missing")
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "pick"
    assert [str(key) for key in result["data_schema"].schema] == ["entity_id"]
    assert not result.get("errors")


async def test_a_valid_pick_is_stored_with_every_other_option_kept_and_reloads_once(
    site: IssueSite,
) -> None:
    await missing_boiler_house(site, options={"level": "advanced", "alone": ["z1"], "later": 1})
    entry = site.entry
    assert entry is not None
    data_before = dict(entry.data)
    before = options_of(site)
    runtime = site.runtime
    vt_before = vt_snapshot(site)
    calls = ServiceCalls(site.hass)
    flow = await start(site, "boiler_missing")
    with patch.object(
        FgdRuntime, "async_start", autospec=True, side_effect=FgdRuntime.async_start
    ) as started:
        result = await submit(site, flow["flow_id"], {"entity_id": PICK})
        await site.hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert options_of(site) == {**before, "boiler_entity_id": PICK}
    assert dict(entry.data) == data_before
    assert entry.state is ConfigEntryState.LOADED
    assert started.call_count == 1  # one reload
    assert site.runtime is not runtime
    assert "boiler_missing" not in site.issues()  # Home Assistant deletes a fixed repair
    assert calls.calls == []
    assert vt_snapshot(site) == vt_before  # nothing of VT's touched


async def test_after_the_pick_the_plugin_reads_that_entity_though_vts_sensor_is_still_an_orphan(
    site: IssueSite,
) -> None:
    await missing_boiler_house(site)
    flow = await start(site, "boiler_missing")
    result = await submit(site, flow["flow_id"], {"entity_id": PICK})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await site.hass.async_block_till_done()
    site.link("z1")
    await site.advance(60)
    central = site.snap.central
    assert central.boiler_source is BoilerSource.PICKED
    assert central.boiler_entity_id == PICK
    assert central.boiler is BoilerState.OFF
    heat = site.heat().attributes
    assert heat["vt_boiler_source"] == BoilerSource.PICKED.value
    assert heat["vt_boiler"] == BoilerState.OFF.value
    set_state(site.hass, PICK, "on")
    await site.advance(60)
    assert site.snap.central.boiler is BoilerState.ON
    await site.advance(VT_HOLD.raise_s + 120)
    assert "boiler_missing" not in site.issues()  # not raised again: the boiler is read


async def test_vts_own_sensor_wins_over_the_pick_once_it_is_really_there(
    site: IssueSite,
) -> None:
    await missing_boiler_house(site)
    flow = await start(site, "boiler_missing")
    await submit(site, flow["flow_id"], {"entity_id": PICK})
    await site.hass.async_block_till_done()
    site.link("z1")
    set_state(site.hass, BOILER, "on", is_central_boiler_configured=True)  # VT provides it again
    await site.advance(60)
    central = site.snap.central
    assert central.boiler_source is BoilerSource.FOUND
    assert central.boiler_entity_id == BOILER
    assert central.boiler is BoilerState.ON
    assert options_of(site)["boiler_entity_id"] == PICK  # kept: in 0.1 nothing clears it


async def test_a_registered_entity_without_a_state_is_refused_as_not_there(
    site: IssueSite,
) -> None:
    """A registry entry alone is not a sensor: nothing would ever show the boiler's state."""
    await missing_boiler_house(site)
    er.async_get(site.hass).async_get_or_create(
        "switch", "another_integration", "unique-1", suggested_object_id="test_registered_only"
    )
    before = options_of(site)
    flow = await start(site, "boiler_missing")
    result = await refused(site, flow["flow_id"], {"entity_id": "switch.test_registered_only"})
    assert result is not None
    assert result["step_id"] == "pick"
    assert result["errors"] == {"entity_id": "not_there"}
    assert options_of(site) == before
    assert "boiler_missing" in site.issues()


@pytest.mark.parametrize(
    "state", ["unavailable", "on", "off", "unknown"], ids=["unavailable", "on", "off", "unknown"]
)
async def test_an_entity_with_only_the_restored_placeholder_is_refused_as_not_there(
    site: IssueSite, state: str
) -> None:
    await missing_boiler_house(site)
    er.async_get(site.hass).async_get_or_create(
        "switch", "another_integration", "unique-2", suggested_object_id="test_gone_switch"
    )
    set_state(site.hass, "switch.test_gone_switch", state, restored=True)
    before = options_of(site)
    flow = await start(site, "boiler_missing")
    result = await refused(site, flow["flow_id"], {"entity_id": "switch.test_gone_switch"})
    assert result is not None
    assert result["errors"] == {"entity_id": "not_there"}
    assert options_of(site) == before
    assert "boiler_missing" in site.issues()


async def test_vts_own_leftover_sensor_is_refused_with_its_own_error(site: IssueSite) -> None:
    """After VT's central boiler is turned off its sensor stays in the registry, "unavailable"
    and "restored"; picking it would silence the repair for ever."""
    await missing_boiler_house(site)
    before = options_of(site)
    vt_before = vt_snapshot(site)
    flow = await start(site, "boiler_missing")
    result = await refused(site, flow["flow_id"], {"entity_id": BOILER})
    assert result is not None
    assert result["step_id"] == "pick"
    errors = result["errors"]
    assert list(errors) == ["entity_id"]
    assert errors["entity_id"] == "vt_sensor"
    assert errors["entity_id"] not in ("not_found", "own_entity", "not_there")
    assert options_of(site) == before  # nothing stored
    assert "boiler_missing" in site.issues()
    assert vt_snapshot(site) == vt_before
    done = await submit(site, flow["flow_id"], {"entity_id": PICK})  # the same flow goes on
    assert done["type"] is FlowResultType.CREATE_ENTRY
    assert options_of(site)["boiler_entity_id"] == PICK


async def test_vts_leftover_sensor_is_refused_whatever_state_it_shows(site: IssueSite) -> None:
    await missing_boiler_house(site)
    before = options_of(site)
    flow = await start(site, "boiler_missing")
    for shown in ("on", "off", "unavailable"):
        set_state(site.hass, BOILER, shown, restored=True)
        result = await refused(site, flow["flow_id"], {"entity_id": BOILER})
        assert result is not None
        assert result["errors"] == {"entity_id": "vt_sensor"}, shown
        assert options_of(site) == before


@pytest.mark.parametrize(
    "entity_id",
    ["binary_sensor.test_real_sensor", "switch.test_real_switch", "input_boolean.test_real_flag"],
)
async def test_a_real_binary_sensor_switch_or_input_boolean_is_accepted(
    site: IssueSite, entity_id: str
) -> None:
    await missing_boiler_house(site)
    set_state(site.hass, entity_id, "off")
    flow = await start(site, "boiler_missing")
    result = await submit(site, flow["flow_id"], {"entity_id": entity_id})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert options_of(site)["boiler_entity_id"] == entity_id


async def test_a_pick_that_is_really_unavailable_is_still_a_real_entity(site: IssueSite) -> None:
    """Unavailable is a state (its integration is there, the device is not): only the
    "restored" placeholder or no state at all is "not there"."""
    await missing_boiler_house(site)
    set_state(site.hass, "switch.test_offline", "unavailable")
    flow = await start(site, "boiler_missing")
    result = await submit(site, flow["flow_id"], {"entity_id": "switch.test_offline"})
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_a_state_with_restored_false_is_a_real_one(site: IssueSite) -> None:
    await missing_boiler_house(site)
    set_state(site.hass, "switch.test_flagged", "off", restored=False)
    flow = await start(site, "boiler_missing")
    result = await submit(site, flow["flow_id"], {"entity_id": "switch.test_flagged"})
    assert result["type"] is FlowResultType.CREATE_ENTRY


# --- a stored pick that is no longer there: the repair comes back and the flow replaces it --------


async def picked_house(site: IssueSite) -> IssueSite:
    """VT's sensor an orphan, a pick stored and read: no repair."""
    site.vt()
    site.orphan_boiler()
    site.add_zone("z1", **NO_ASK)
    set_state(site.hass, PICK, "off")
    await site.setup(options={"boiler_entity_id": PICK})
    site.link("z1")
    await site.advance(VT_HOLD.raise_s + 120)
    assert site.snap.central.boiler_source is BoilerSource.PICKED
    assert "boiler_missing" not in site.issues()
    return site


async def test_the_fix_flow_with_a_pick_already_stored_replaces_it_with_one_reload(
    site: IssueSite,
) -> None:
    await picked_house(site)
    site.hass.states.async_remove(PICK)  # the pick lost its state
    await site.advance(VT_HOLD.raise_s + 120)
    assert "boiler_missing" in site.issues()
    assert site.issue("boiler_missing").is_fixable is True
    before = options_of(site)
    assert before["boiler_entity_id"] == PICK
    runtime = site.runtime
    set_state(site.hass, "switch.test_new_boiler", "off")
    flow = await start(site, "boiler_missing")
    assert flow["type"] is FlowResultType.FORM
    with patch.object(
        FgdRuntime, "async_start", autospec=True, side_effect=FgdRuntime.async_start
    ) as started:
        result = await submit(site, flow["flow_id"], {"entity_id": "switch.test_new_boiler"})
        await site.hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert options_of(site) == {**before, "boiler_entity_id": "switch.test_new_boiler"}
    assert started.call_count == 1
    assert site.runtime is not runtime
    assert "boiler_missing" not in site.issues()


async def test_picking_the_same_lost_entity_again_is_refused(site: IssueSite) -> None:
    await picked_house(site)
    site.hass.states.async_remove(PICK)
    await site.advance(VT_HOLD.raise_s + 120)
    before = options_of(site)
    flow = await start(site, "boiler_missing")
    result = await refused(site, flow["flow_id"], {"entity_id": PICK})
    assert result is not None
    assert result["errors"] == {"entity_id": "not_found"}
    assert options_of(site) == before
    assert "boiler_missing" in site.issues()


async def test_a_restored_pick_cannot_be_picked_again_either(site: IssueSite) -> None:
    await picked_house(site)
    set_state(site.hass, PICK, "unavailable", restored=True)
    await site.advance(VT_HOLD.raise_s + 120)
    assert "boiler_missing" in site.issues()
    before = options_of(site)
    flow = await start(site, "boiler_missing")
    result = await refused(site, flow["flow_id"], {"entity_id": PICK})
    assert result is not None
    assert result["errors"] == {"entity_id": "not_there"}
    assert options_of(site) == before


@pytest.mark.parametrize(
    "missing", ["switch.test_nowhere", "binary_sensor.test_nowhere", "input_boolean.test_nowhere"]
)
async def test_an_entity_that_does_not_exist_is_refused_and_nothing_is_stored(
    site: IssueSite, missing: str
) -> None:
    await missing_boiler_house(site)
    before = options_of(site)
    flow = await start(site, "boiler_missing")
    result = await refused(site, flow["flow_id"], {"entity_id": missing})
    assert result is not None
    assert result["step_id"] == "pick"
    assert result["errors"] == {"entity_id": "not_found"}
    assert options_of(site) == before
    assert "boiler_missing" in site.issues()
    # the same flow goes on: a right pick then finishes it
    done = await submit(site, flow["flow_id"], {"entity_id": PICK})
    assert done["type"] is FlowResultType.CREATE_ENTRY
    assert options_of(site)["boiler_entity_id"] == PICK


@pytest.mark.parametrize(
    "wrong",
    [
        "light.test_lamp",
        "sensor.test_temp_z1",
        "climate.test_z1",
        "number.test_boiler_count_threshold",
        "switch.",
        "switch.A",
        "not an entity id",
        "",
        None,
        5,
        ["switch.a"],
        {"entity_id": PICK},
    ],
    ids=repr,
)
async def test_an_entity_of_another_domain_or_a_wrong_value_stores_nothing_and_finishes_nothing(
    site: IssueSite, wrong: Any
) -> None:
    """Negative: refused by the selector's filter or by the plugin's own check — which of the two
    is not fixed; what is: nothing stored, the repair kept, the flow not finished."""
    await missing_boiler_house(site)
    set_state(site.hass, "light.test_lamp", "on")
    before = options_of(site)
    vt_before = vt_snapshot(site)
    flow = await start(site, "boiler_missing")
    await refused(site, flow["flow_id"], {"entity_id": wrong})
    assert options_of(site) == before
    assert "boiler_missing" in site.issues()
    assert vt_snapshot(site) == vt_before
    assert repairs_flow_manager(site.hass).async_get(flow["flow_id"]) is not None  # still open


async def test_a_submission_without_the_field_stores_nothing(site: IssueSite) -> None:
    await missing_boiler_house(site)
    before = options_of(site)
    flow = await start(site, "boiler_missing")
    await refused(site, flow["flow_id"], {})
    assert options_of(site) == before
    assert "boiler_missing" in site.issues()


async def test_one_of_the_plugins_own_entities_cannot_be_the_boiler(site: IssueSite) -> None:
    await missing_boiler_house(site)
    own = site.entity_id("binary_sensor", HEAT_CALL)
    before = options_of(site)
    flow = await start(site, "boiler_missing")
    result = await refused(site, flow["flow_id"], {"entity_id": own})
    assert result is not None
    assert result["errors"] == {"entity_id": "own_entity"}
    assert options_of(site) == before
    assert "boiler_missing" in site.issues()


async def test_vts_sensor_appearing_before_the_submit_aborts_and_keeps_the_repair(
    site: IssueSite,
) -> None:
    await missing_boiler_house(site)
    before = options_of(site)
    runtime = site.runtime
    flow = await start(site, "boiler_missing")
    set_state(site.hass, BOILER, "off", is_central_boiler_configured=True)  # really there now
    result = await submit(site, flow["flow_id"], {"entity_id": PICK})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "boiler_found"
    await site.hass.async_block_till_done()
    assert options_of(site) == before
    assert site.runtime is runtime  # no reload
    assert "boiler_missing" in site.issues()  # an abort keeps the issue


async def test_the_entry_removed_before_the_submit_aborts(site: IssueSite) -> None:
    await missing_boiler_house(site)
    entry = site.entry
    assert entry is not None
    flow = await start(site, "boiler_missing")
    await site.hass.config_entries.async_remove(entry.entry_id)
    await site.hass.async_block_till_done()
    result = await submit(site, flow["flow_id"], {"entity_id": PICK})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "entry_missing"
    assert site.hass.config_entries.async_get_entry(entry.entry_id) is None


async def test_a_pick_on_a_disabled_entry_is_stored_without_a_reload(site: IssueSite) -> None:
    """Disabling deletes the repairs, so a flow opened before is the only way here: the pick is
    kept for when the entry is enabled, and nothing is reloaded into a disabled entry."""
    await missing_boiler_house(site)
    entry = site.entry
    assert entry is not None
    flow = await start(site, "boiler_missing")
    await site.hass.config_entries.async_set_disabled_by(entry.entry_id, ConfigEntryDisabler.USER)
    await site.hass.async_block_till_done()
    with patch.object(ConfigEntries, "async_schedule_reload") as scheduled:
        result = await submit(site, flow["flow_id"], {"entity_id": PICK})
        await site.hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options["boiler_entity_id"] == PICK
    assert scheduled.call_count == 0
    assert entry.state is ConfigEntryState.NOT_LOADED


async def test_an_entry_id_in_the_repair_that_is_not_the_plugins_is_never_written_to(
    site: IssueSite,
) -> None:
    """Negative (mixed up): the repair's data names one of VT's own config entries. The plugin
    writes only to its own entry: the flow aborts and VT's entry is untouched."""
    site.healthy_vt()
    site.add_zone("z1", **NO_ASK)
    set_state(site.hass, PICK, "off")
    await site.setup()
    site.link("z1")
    await site.advance(60)
    vt_entry = site.vt_entries["z1"]
    ir.async_create_issue(
        site.hass,
        DOMAIN,
        "boiler_missing",
        config_entry_id=site.entry.entry_id,  # type: ignore[union-attr]
        data={"entry_id": vt_entry.entry_id},
        is_fixable=True,
        severity=ir.IssueSeverity.WARNING,
        translation_key="boiler_missing",
    )
    vt_before = vt_snapshot(site)
    calls = ServiceCalls(site.hass)
    flow = await start(site, "boiler_missing")
    result = await submit(site, flow["flow_id"], {"entity_id": PICK})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "entry_missing"
    await site.hass.async_block_till_done()
    assert "boiler_entity_id" not in dict(vt_entry.options)
    assert "boiler_entity_id" not in dict(vt_entry.data)
    assert vt_snapshot(site) == vt_before
    assert "boiler_entity_id" not in options_of(site)
    assert calls.calls == []


async def test_an_entry_id_that_does_not_exist_aborts_the_pick(site: IssueSite) -> None:
    site.healthy_vt()
    site.add_zone("z1", **NO_ASK)
    set_state(site.hass, PICK, "off")
    await site.setup()
    ir.async_create_issue(
        site.hass,
        DOMAIN,
        "boiler_missing",
        config_entry_id=site.entry.entry_id,  # type: ignore[union-attr]
        data={"entry_id": "no-such-entry"},
        is_fixable=True,
        severity=ir.IssueSeverity.WARNING,
        translation_key="boiler_missing",
    )
    flow = await start(site, "boiler_missing")
    result = await submit(site, flow["flow_id"], {"entity_id": PICK})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "entry_missing"
    assert "boiler_entity_id" not in options_of(site)


# --- the reset of a zone that keeps asking -------------------------------------------------------


async def test_the_reset_form_names_the_zone_and_asks_for_nothing(
    site: IssueSite, hass_storage: dict[str, Any]
) -> None:
    await rogue_house(site, hass_storage)
    result = await start(site, ZONE_ROGUE + "z1")
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "confirm"
    assert result.get("data_schema") is None or not result["data_schema"].schema  # no field
    assert result["description_placeholders"]["zone"] == site.view("z1").title


async def test_confirming_resets_that_zones_totals_only_and_the_repair_goes(
    site: IssueSite, hass_storage: dict[str, Any]
) -> None:
    await rogue_house(site, hass_storage)
    other_before = dict(site.runtime.totals["zones"]["z2"])  # type: ignore[call-overload]
    calls = ServiceCalls(site.hass)
    vt_before = vt_snapshot(site)
    flow = await start(site, ZONE_ROGUE + "z1")
    result = await submit(site, flow["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    zone = site.view("z1")
    assert zone.run_s == 0.0
    assert zone.asking_share is None
    assert zone.rogue is False
    totals = site.runtime.totals["zones"]["z1"]  # type: ignore[index]
    assert (totals["run_s"], totals["asked_s"]) == (0.0, 0.0)  # type: ignore[index]
    assert dict(site.runtime.totals["zones"]["z2"]) == other_before  # type: ignore[call-overload]
    assert ZONE_ROGUE + "z1" not in site.issues()
    assert calls.calls == []
    assert vt_snapshot(site) == vt_before


async def test_a_fixed_repair_is_not_raised_again_while_its_hold_is_raised(
    site: IssueSite, hass_storage: dict[str, Any]
) -> None:
    await rogue_house(site, hass_storage)
    flow = await start(site, ZONE_ROGUE + "z1")
    await submit(site, flow["flow_id"], {})
    site.events.clear()
    await site.advance(10 * 60, step=60)
    assert ZONE_ROGUE + "z1" not in site.issues()
    assert [event for event in site.events if event[0] == "create"] == []


async def test_a_reset_with_the_entry_unloaded_aborts_and_keeps_everything(
    site: IssueSite, hass_storage: dict[str, Any]
) -> None:
    await rogue_house(site, hass_storage)
    entry = site.entry
    assert entry is not None
    flow = await start(site, ZONE_ROGUE + "z1")
    assert await site.hass.config_entries.async_unload(entry.entry_id)
    result = await submit(site, flow["flow_id"], {})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "entry_missing"
    assert site.issue(ZONE_ROGUE + "z1")  # kept: an unload keeps the repairs, an abort the issue


async def test_a_zone_no_longer_counted_aborts_the_reset_and_keeps_the_repair(
    site: IssueSite, hass_storage: dict[str, Any]
) -> None:
    await rogue_house(site, hass_storage)
    flow = await start(site, ZONE_ROGUE + "z1")
    site.set_counted("z1", False)
    await site.advance(60)
    totals = dict(site.runtime.totals["zones"])  # type: ignore[call-overload]
    result = await submit(site, flow["flow_id"], {})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "zone_gone"
    assert dict(site.runtime.totals["zones"]) == totals  # type: ignore[call-overload]
    assert ZONE_ROGUE + "z1" in site.issues()


async def test_a_reset_naming_an_entry_that_is_not_the_plugins_aborts_and_touches_nothing(
    site: IssueSite, hass_storage: dict[str, Any]
) -> None:
    await rogue_house(site, hass_storage)
    vt_entry = site.vt_entries["z1"]
    for entry_id in (vt_entry.entry_id, "no-such-entry"):
        issue_id = ZONE_ROGUE + "ghost_" + entry_id
        ir.async_create_issue(
            site.hass,
            DOMAIN,
            issue_id,
            config_entry_id=site.entry.entry_id,  # type: ignore[union-attr]
            data={"entry_id": entry_id, "zone": "z1"},
            is_fixable=True,
            severity=ir.IssueSeverity.WARNING,
            translation_key="zone_rogue",
        )
        before = dict(site.runtime.totals["zones"])  # type: ignore[call-overload]
        vt_before = vt_snapshot(site)
        flow = await start(site, issue_id)
        result = await submit(site, flow["flow_id"], {})
        assert result["type"] is FlowResultType.ABORT, entry_id
        assert result["reason"] == "entry_missing"
        assert dict(site.runtime.totals["zones"]) == before  # type: ignore[call-overload]
        assert vt_snapshot(site) == vt_before


async def test_a_reset_for_a_zone_that_is_not_known_aborts(
    site: IssueSite, hass_storage: dict[str, Any]
) -> None:
    await rogue_house(site, hass_storage)
    issue_id = ZONE_ROGUE + "ghost"
    ir.async_create_issue(
        site.hass,
        DOMAIN,
        issue_id,
        config_entry_id=site.entry.entry_id,  # type: ignore[union-attr]
        data={"entry_id": site.entry.entry_id, "zone": "ghost"},  # type: ignore[union-attr]
        is_fixable=True,
        severity=ir.IssueSeverity.WARNING,
        translation_key="zone_rogue",
    )
    before = dict(site.runtime.totals["zones"])  # type: ignore[call-overload]
    flow = await start(site, issue_id)
    result = await submit(site, flow["flow_id"], {})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "zone_gone"
    assert dict(site.runtime.totals["zones"]) == before  # type: ignore[call-overload]
    assert site.issue(issue_id)  # the abort keeps it
