"""The fix flows: the thresholds' button and the reset of a zone that keeps asking.

Written from plan-0.1 item E3 (§5, §6.9, §6.10a, §8.9, E3-11, E3-12, E3-20) and the control plan
(item G, §7.6, F21), not from the code. The flows are started and driven through Home Assistant's
repairs flow manager, as the repairs page does. What is checked: the button of the thresholds'
repair writes only after the user's confirmation, only while both of VT's thresholds are known and
off, only VT's number of active devices and only the value one, reads the result back, closes when
there is nothing left to set and shows the form again with its error when the number could not be
set; a non-zero threshold is never touched; the repair is never given Home Assistant's bare
confirmation, which would claim it solved; the reset sets one zone's totals to zero and nothing
else; an abort leaves everything as it was. The plugin writes to VT nowhere else: no service call,
no change of its entries or states — also when a repair's data names an entry that is not the
plugin's.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from datetime import timedelta
from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant import data_entry_flow
from homeassistant.components.repairs import ConfirmRepairFlow, repairs_flow_manager
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import EVENT_CALL_SERVICE
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.setup import async_setup_component

from custom_components.vtherm_fine_grained_demand import repairs as repairs_module
from custom_components.vtherm_fine_grained_demand import vt_boundary as boundary_module
from custom_components.vtherm_fine_grained_demand.const import DOMAIN
from custom_components.vtherm_fine_grained_demand.issues import VT_HOLD, ZONE_ROGUE
from custom_components.vtherm_fine_grained_demand.repairs import (
    RogueResetFlow,
    ThresholdsFlow,
    async_create_fix_flow,
)
from tests.flows import translations
from tests.test_issues import NO_ASK, IssueSite, rogue_house
from tests.vt_fakes import (
    THRESHOLD_ENTITIES,
    VT_DOMAIN,
    NumberService,
    add_threshold,
    reset_vtherm_api_class,
)

COUNT = THRESHOLD_ENTITIES["count"]
POWER = THRESHOLD_ENTITIES["power"]
THRESHOLDS_ZERO = "thresholds_zero"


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
    entry = harness.entry
    if entry is not None and entry.state is ConfigEntryState.LOADED:
        await hass.config_entries.async_unload(entry.entry_id)  # the decider leaves VT cleanly


# --- the houses and the flows ---------------------------------------------------------------------


async def zero_house(site: IssueSite, **setup: Any) -> NumberService:
    """VT's two thresholds both off, the repair raised after its hold; VT's number takes a value."""
    site.vt()
    add_threshold(site.hass, "count", "0")
    add_threshold(site.hass, "power", "0")
    service = NumberService(site.hass).register()
    site.add_zone("z1", **NO_ASK)
    await site.setup(**setup)
    site.link("z1")
    await site.advance(VT_HOLD.raise_s + 120)
    assert THRESHOLDS_ZERO in site.issues()
    return service


async def start(site: IssueSite, issue_id: str) -> Any:
    assert await async_setup_component(site.hass, "repairs", {})
    return await repairs_flow_manager(site.hass).async_init(DOMAIN, context={"issue_id": issue_id})


async def submit(site: IssueSite, flow_id: str, user_input: Any) -> Any:
    return await repairs_flow_manager(site.hass).async_configure(flow_id, user_input)


async def submit_and_wait_out(site: IssueSite, flow_id: str, user_input: Any) -> Any:
    """Submit while the clock is frozen, then let the number's wait run out (the loop's time
    follows the frozen clock, so a wait never ends by itself)."""
    task = asyncio.create_task(submit(site, flow_id, user_input))
    for _ in range(20):
        await asyncio.sleep(0)
    site.freezer.tick(timedelta(seconds=30))
    async with asyncio.timeout(20):
        return await task


def state_of(site: IssueSite, entity_id: str) -> str:
    state = site.hass.states.get(entity_id)
    assert state is not None, entity_id
    return state.state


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


async def test_the_thresholds_and_the_reset_are_the_flows_of_their_repairs(
    hass: HomeAssistant,
) -> None:
    button = await async_create_fix_flow(hass, THRESHOLDS_ZERO, {"entry_id": "e"})
    assert isinstance(button, ThresholdsFlow)
    reset = await async_create_fix_flow(hass, ZONE_ROGUE + "z1", {"entry_id": "e", "zone": "z1"})
    assert isinstance(reset, RogueResetFlow)


def test_the_boiler_pick_is_gone() -> None:
    assert not hasattr(repairs_module, "BoilerPickFlow")


@pytest.mark.parametrize(
    "data",
    [
        None,
        {},
        {"entry_id": None},
        {"entry_id": 5},
        {"entry_id": 1.5},
        {"entry_id": "e"},
        {"zone": "z1"},
        {"entry_id": "e", "zone": "z1"},
        {"entry_id": ["e"], "zone": {"a": 1}},
    ],
    ids=repr,
)
async def test_the_thresholds_repair_never_falls_to_the_bare_confirmation(
    hass: HomeAssistant, data: Any
) -> None:
    """Negative: whatever its data, ``thresholds_zero`` gets its own flow: Home Assistant's bare
    confirmation would claim the repair solved while nothing was set."""
    flow = await async_create_fix_flow(hass, THRESHOLDS_ZERO, data)
    assert isinstance(flow, ThresholdsFlow)
    assert not isinstance(flow, ConfirmRepairFlow)


@pytest.mark.parametrize(
    ("issue_id", "data"),
    [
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
        ("thresholds_zero_again", {"entry_id": "e"}),
        ("Thresholds_Zero", {"entry_id": "e"}),
        (" thresholds_zero", {"entry_id": "e"}),
        ("thresholds", None),
        ("control_unsupported", {"entry_id": "e"}),
        ("boiler_left_on", {"entry_id": "e"}),
        ("", {"entry_id": "e", "zone": "z1"}),
        ("something_else", None),
    ],
    ids=repr,
)
async def test_anything_else_is_a_plain_confirmation_and_never_a_button_or_a_reset(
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


def test_the_errors_of_the_thresholds_form_have_their_texts() -> None:
    """The form's errors are keys of the translation: no raw key reaches the user."""
    fix_flow = translations()["issues"][THRESHOLDS_ZERO]["fix_flow"]
    assert set(fix_flow["error"]) == {
        "thresholds_not_found",
        "thresholds_not_known",
        "thresholds_not_taken",
    }
    assert "confirm" in fix_flow["step"]


# --- the thresholds' button -----------------------------------------------------------------------


async def test_the_form_asks_only_for_the_confirmation_and_writes_nothing(
    site: IssueSite,
) -> None:
    service = await zero_house(site)
    issue = site.issue(THRESHOLDS_ZERO)
    assert issue.is_fixable is True
    calls = ServiceCalls(site.hass)
    vt_before = vt_snapshot(site)
    result = await start(site, THRESHOLDS_ZERO)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "confirm"
    assert result.get("data_schema") is None or not result["data_schema"].schema  # no field
    assert not result.get("errors")
    # nothing is written before the confirmation: the form is all that was done
    assert service.calls == []
    assert calls.calls == []
    assert vt_snapshot(site) == vt_before
    assert state_of(site, COUNT) == "0"
    assert state_of(site, POWER) == "0"


async def test_confirming_sets_the_number_of_active_devices_to_one_and_nothing_else(
    site: IssueSite,
) -> None:
    service = await zero_house(site)
    flow = await start(site, THRESHOLDS_ZERO)
    result = await submit(site, flow["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY  # done: the flow closes
    assert len(service.calls) == 1
    assert service.calls[0]["entity_id"] == COUNT
    assert float(service.calls[0]["value"]) == 1.0
    assert state_of(site, COUNT) == "1"
    assert state_of(site, POWER) == "0"  # the power threshold is never touched
    assert THRESHOLDS_ZERO not in site.issues()  # Home Assistant deletes a fixed repair
    # and it is not raised again: the thresholds are not both off any more
    await site.long(VT_HOLD.raise_s + VT_HOLD.clear_s + 2 * 300)
    assert THRESHOLDS_ZERO not in site.issues()
    assert len(service.calls) == 1


async def test_a_fraction_below_one_is_off_for_vt_and_is_set_too(site: IssueSite) -> None:
    """VT truncates the number of active devices: 0.5 is "off" for it, the button sets it to one."""
    site.vt()
    add_threshold(site.hass, "count", "0.5")
    add_threshold(site.hass, "power", "0")
    service = NumberService(site.hass).register()
    site.add_zone("z1", **NO_ASK)
    await site.setup()
    site.link("z1")
    await site.advance(VT_HOLD.raise_s + 120)
    assert THRESHOLDS_ZERO in site.issues()
    flow = await start(site, THRESHOLDS_ZERO)
    result = await submit(site, flow["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert len(service.calls) == 1
    assert state_of(site, COUNT) == "1"


async def test_the_button_works_for_a_repair_without_data_and_never_for_the_bare_flow(
    site: IssueSite,
) -> None:
    """F21: a ``thresholds_zero`` issue whose data is lost still gets the plugin's own flow, which
    sets the number: a bare confirmation would have closed with nothing done."""
    service = await zero_house(site)
    ir.async_delete_issue(site.hass, DOMAIN, THRESHOLDS_ZERO)
    ir.async_create_issue(
        site.hass,
        DOMAIN,
        THRESHOLDS_ZERO,
        config_entry_id=site.entry.entry_id,  # type: ignore[union-attr]
        is_fixable=True,
        severity=ir.IssueSeverity.WARNING,
        translation_key=THRESHOLDS_ZERO,
    )
    flow = await start(site, THRESHOLDS_ZERO)
    result = await submit(site, flow["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert len(service.calls) == 1
    assert state_of(site, COUNT) == "1"


@pytest.mark.parametrize(
    ("count", "power"),
    [
        ("1", "0"),
        ("2", "0"),
        ("0", "0.5"),
        ("0", "1500"),
        ("1", "1500"),
        ("0.5", "0.5"),
    ],
    ids=["count-one", "count-two", "half-a-kilowatt", "power-set", "both-set", "both-fractions"],
)
async def test_a_threshold_that_is_on_by_the_time_of_the_confirmation_is_never_touched(
    site: IssueSite, count: str, power: str
) -> None:
    """The user (or VT) set a threshold between the repair being shown and the confirmation: there
    is nothing left to set, the flow closes, and nothing is written."""
    service = await zero_house(site)
    flow = await start(site, THRESHOLDS_ZERO)
    add_threshold(site.hass, "count", count)
    add_threshold(site.hass, "power", power)
    vt_before = vt_snapshot(site)
    result = await submit(site, flow["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY  # closes: nothing left to set
    assert service.calls == []
    assert vt_snapshot(site) == vt_before
    assert state_of(site, COUNT) == count
    assert state_of(site, POWER) == power


@pytest.mark.parametrize(
    ("count", "power"),
    [
        ("unavailable", "0"),
        ("unknown", "0"),
        ("0", "unavailable"),
        ("0", "unknown"),
        ("abc", "0"),
        ("0", "nan"),
        ("inf", "0"),
        ("0", "-inf"),
    ],
    ids=repr,
)
async def test_a_threshold_that_is_not_known_by_the_confirmation_is_not_taken_for_off(
    site: IssueSite, count: str, power: str
) -> None:
    """Negative (§17.2): unavailable, unknown, text, NaN or infinity is no "off", and with the
    other off nothing is known to be on either: nothing is written, the form stays with its error
    and the repair is still shown; once VT shows both off again a second confirmation sets 1."""
    service = await zero_house(site)
    flow = await start(site, THRESHOLDS_ZERO)
    add_threshold(site.hass, "count", count)
    add_threshold(site.hass, "power", power)
    result = await submit(site, flow["flow_id"], {})
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "confirm"
    assert result["errors"] == {"base": "thresholds_not_known"}
    assert service.calls == []
    assert state_of(site, COUNT) == count
    assert state_of(site, POWER) == power
    assert THRESHOLDS_ZERO in site.issues()  # nothing was solved
    site.hass.states.async_set(COUNT, "0")  # VT is running again, both off
    site.hass.states.async_set(POWER, "0")
    result = await submit(site, flow["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert len(service.calls) == 1
    assert state_of(site, COUNT) == "1"
    assert state_of(site, POWER) == "0"


@pytest.mark.parametrize(
    ("count", "power"),
    [("unavailable", "2"), ("unknown", "1500"), ("3", "unavailable"), ("1", "nan"), ("-1", "5")],
    ids=repr,
)
async def test_one_threshold_that_is_on_closes_the_flow_though_the_other_is_unknown(
    site: IssueSite, count: str, power: str
) -> None:
    """§17.2: ``NOT_ZERO`` closes: the user has set one threshold, whatever the other shows."""
    service = await zero_house(site)
    flow = await start(site, THRESHOLDS_ZERO)
    add_threshold(site.hass, "count", count)
    add_threshold(site.hass, "power", power)
    result = await submit(site, flow["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert service.calls == []
    assert state_of(site, COUNT) == count
    assert state_of(site, POWER) == power


@pytest.mark.parametrize("how", ["disabled", "removed"])
async def test_a_number_that_is_not_found_shows_the_form_again_with_its_error(
    site: IssueSite, how: str
) -> None:
    service = await zero_house(site)
    registry = er.async_get(site.hass)
    if how == "disabled":
        registry.async_update_entity(COUNT, disabled_by=er.RegistryEntryDisabler.USER)
    else:
        registry.async_remove(COUNT)
    flow = await start(site, THRESHOLDS_ZERO)
    result = await submit(site, flow["flow_id"], {})
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "confirm"
    assert result["errors"] == {"base": "thresholds_not_found"}
    assert service.calls == []
    # the form is still open: once the number is back the same flow can finish
    if how == "disabled":
        registry.async_update_entity(COUNT, disabled_by=None)
        site.hass.states.async_set(COUNT, "0")
        result = await submit(site, flow["flow_id"], {})
        assert result["type"] is FlowResultType.CREATE_ENTRY
        assert state_of(site, COUNT) == "1"


async def test_a_number_that_refuses_the_value_shows_the_form_again_with_its_error(
    site: IssueSite,
) -> None:
    service = await zero_house(site)
    service.mode = "refuse"
    flow = await start(site, THRESHOLDS_ZERO)
    result = await submit(site, flow["flow_id"], {})
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "confirm"
    assert result["errors"] == {"base": "thresholds_not_taken"}
    assert len(service.calls) == 1
    assert state_of(site, COUNT) == "0"
    assert state_of(site, POWER) == "0"
    assert THRESHOLDS_ZERO in site.issues()  # nothing was solved
    service.mode = "take"  # VT lets it through at the next try
    result = await submit(site, flow["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert state_of(site, COUNT) == "1"


@pytest.mark.parametrize("mode", ["ignore", "other-value"])
async def test_a_number_that_does_not_show_the_value_is_not_taken_and_the_form_stays(
    site: IssueSite, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    """Read back, not assumed: a call that is accepted but leaves the number as it was, or sets
    another value, is not "done"."""
    monkeypatch.setattr(boundary_module, "THRESHOLD_WAIT_S", 0.05)
    service = await zero_house(site)
    if mode == "ignore":
        service.mode = "ignore"
    else:
        service.shown = "2"
    flow = await start(site, THRESHOLDS_ZERO)
    result = await submit_and_wait_out(site, flow["flow_id"], {})
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "thresholds_not_taken"}
    assert len(service.calls) == 1
    assert THRESHOLDS_ZERO in site.issues()


async def test_a_missing_service_is_not_taken_and_the_flow_does_not_crash(
    site: IssueSite,
) -> None:
    service = await zero_house(site)
    site.hass.services.async_remove("number", "set_value")
    flow = await start(site, THRESHOLDS_ZERO)
    result = await submit(site, flow["flow_id"], {})
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "thresholds_not_taken"}
    assert service.calls == []
    assert state_of(site, COUNT) == "0"


async def test_the_button_does_not_need_the_plugins_own_entry_to_be_running(
    site: IssueSite,
) -> None:
    """The flow writes VT's number only: it is not tied to the plugin's runtime."""
    service = await zero_house(site)
    flow = await start(site, THRESHOLDS_ZERO)
    assert site.entry is not None
    assert await site.hass.config_entries.async_unload(site.entry.entry_id)
    result = await submit(site, flow["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert len(service.calls) == 1
    assert state_of(site, COUNT) == "1"


async def test_the_button_writes_only_what_the_flow_is_for(site: IssueSite) -> None:
    """Of everything VT has, only its count threshold changes — no entry, no other state."""
    await zero_house(site)
    flow = await start(site, THRESHOLDS_ZERO)
    entries_before, states_before = vt_snapshot(site)
    result = await submit(site, flow["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    entries_after, states_after = vt_snapshot(site)
    assert entries_after == entries_before
    changed = {
        entity_id
        for entity_id in states_before
        if states_after.get(entity_id) != states_before[entity_id]
    }
    assert changed == {COUNT}
    assert set(states_after) == set(states_before)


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
