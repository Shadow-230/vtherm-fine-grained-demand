"""The repairs the plugin raises: what each condition is, and how a repair is held and cleared.

Written from plan-0.1 item E3 (§5, §6.8, §8.8, E3-8, E3-9, E3-10, E3-22, E3-27, E3-29, E3-34,
E3-35), not from the code. The first part judges ``conditions`` on snapshots (one real snapshot of a
small house, changed with ``dataclasses.replace`` one field at a time); the second sets the plugin
up through Home Assistant with VT's side as fakes (``tests/vt_fakes.py``) and watches Home
Assistant's issue registry as the user would see it: Settings → Repairs.

What is checked: a repair is raised only once its condition has held for its time and cleared once
it has been false for its time; a condition that is not known (VT not readable, an evaluation that
failed) neither raises nor clears and its time counts toward neither; the repairs of zones wait
while VT is missing or does not accept the plugin; a reload keeps the repairs shown (and a user's
"ignore"), disabling the plugin removes them; nothing in an issue names an entity id, and none of
it is stored with a zone's title. Times are read from the module's constants (drafts until the
owner's test session), never copied as numbers.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import AsyncIterator, Mapping
from dataclasses import replace
from typing import Any
from unittest.mock import patch

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntries, ConfigEntryDisabler, ConfigEntryState
from homeassistant.const import EVENT_CALL_SERVICE
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant.common import MockConfigEntry

from custom_components.vtherm_fine_grained_demand import async_unload_entry
from custom_components.vtherm_fine_grained_demand import options as options_module
from custom_components.vtherm_fine_grained_demand.const import DOMAIN
from custom_components.vtherm_fine_grained_demand.core.house import HouseReason, Outcome, Role
from custom_components.vtherm_fine_grained_demand.core.never import NeverCall
from custom_components.vtherm_fine_grained_demand.core.params import (
    CheckParams,
    HouseParams,
    ZoneParams,
)
from custom_components.vtherm_fine_grained_demand.core.persist import Hold, hold_errors
from custom_components.vtherm_fine_grained_demand.core.reading import Problem
from custom_components.vtherm_fine_grained_demand.issues import (
    AT_ONCE,
    FIXABLE,
    NEVER_HOLD,
    ROGUE_HOLD,
    START_MARGIN_S,
    VT_HOLD,
    WATCHER_KEY,
    ZONE_HOLD,
    ZONE_NEVER,
    ZONE_ROGUE,
    ZONE_UNREADABLE,
    Condition,
    IssueKey,
    IssueWatcher,
    conditions,
)
from custom_components.vtherm_fine_grained_demand.runtime import (
    STORE_KEY,
    STORE_VERSION,
    Settings,
    Snapshot,
)
from custom_components.vtherm_fine_grained_demand.vt_boundary import BoilerSource, BoilerState
from custom_components.vtherm_fine_grained_demand.zones import Registration
from tests.test_entities import (
    BOILER,
    NO_ASK,
    PICKED,
    SETTLED_S,
    TITLE,
    Site,
    evaluation_fails,
)
from tests.vt_fakes import (
    VT_DOMAIN,
    BareApi,
    add_threshold,
    climate_entity,
    reset_vtherm_api_class,
    set_state,
)

LOGGER = "custom_components.vtherm_fine_grained_demand"
ENTRY_ID = "entry-for-the-conditions"
HOUSE_IDS = {
    "vt_missing",
    "vt_unsupported",
    "boiler_missing",
    "boiler_not_configured",
    "thresholds_zero",
    "no_zones",
    "start_waiting",
    "settings_replaced",
}
LONG_STEP = 300
"""A step for the long advances (a repair's hold is minutes or an hour): one evaluation per step."""
ENTITY_ID = re.compile(r"\b[a-z_]+\.[a-z0-9_]+\b")


@pytest.fixture(autouse=True)
def _fresh_vt_api_class() -> Any:
    reset_vtherm_api_class()
    yield
    reset_vtherm_api_class()


# --- the names are the plan's ---------------------------------------------------------------------


def test_the_fifteen_keys_are_the_plans() -> None:
    assert {key.value for key in IssueKey} == {
        "vt_missing",
        "vt_unsupported",
        "boiler_missing",
        "boiler_not_configured",
        "thresholds_zero",
        "no_zones",
        "start_waiting",
        "settings_replaced",
        "zone_unlinked",
        "zone_not_ready",
        "zone_stale",
        "zone_safety",
        "zone_rogue",
        "zone_never_open",
        "zone_no_rule",
    }
    assert len(IssueKey) == 15
    assert isinstance(IssueKey.VT_MISSING, str)


def test_only_the_boiler_pick_and_the_rogue_reset_are_fixable() -> None:
    assert frozenset({IssueKey.BOILER_MISSING, IssueKey.ZONE_ROGUE}) == FIXABLE


def test_the_zone_issue_ids_are_a_prefix_and_the_vt_entry_id() -> None:
    assert ZONE_UNREADABLE == "zone_unreadable_"
    assert ZONE_ROGUE == "zone_rogue_"
    assert ZONE_NEVER == "zone_never_"


def test_the_holds_are_valid_and_ordered_as_the_plan_says() -> None:
    for hold in (VT_HOLD, ZONE_HOLD, ROGUE_HOLD, NEVER_HOLD, AT_ONCE):
        assert hold_errors(hold) == []
    assert ZONE_HOLD.raise_s > VT_HOLD.raise_s  # a zone's own staleness has waited already
    assert ROGUE_HOLD.raise_s == 0.0  # the core holds G36's hour before it flags
    assert NEVER_HOLD.raise_s == 0.0  # the core holds its own time before it flags
    assert ROGUE_HOLD.clear_s > 0.0
    assert NEVER_HOLD.clear_s > 0.0
    assert AT_ONCE == Hold(0.0, 0.0)
    assert START_MARGIN_S > 0.0


def test_the_watchers_key_is_the_domains() -> None:
    assert str(WATCHER_KEY) == f"{DOMAIN}_issues"


def test_a_condition_has_empty_placeholders_and_no_data_by_default() -> None:
    condition = Condition("x", IssueKey.VT_MISSING, None, VT_HOLD)
    assert dict(condition.placeholders) == {}
    assert condition.data is None
    with pytest.raises(AttributeError):
        condition.value = True  # type: ignore[misc]


# --- the harness ----------------------------------------------------------------------------------


class IssueSite(Site):
    """The plugin set up through Home Assistant; the settings (when given) stay patched for the
    whole test, so a reload of the entry keeps them."""

    def __init__(self, hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
        super().__init__(hass, freezer)
        self._patch: Any = None
        self.events: list[tuple[str, str]] = []
        hass.bus.async_listen(ir.EVENT_REPAIRS_ISSUE_REGISTRY_UPDATED, self._registry_event)

    @callback
    def _registry_event(self, event: Event) -> None:
        if event.data["domain"] == DOMAIN:
            self.events.append((event.data["action"], event.data["issue_id"]))

    async def setup(self, options: Any = None, *, settings: Settings | None = None) -> Any:
        if settings is not None and self._patch is None:
            self._patch = patch.object(
                options_module, "settings_from_options", return_value=(settings, ())
            )
            self._patch.start()
        entry = MockConfigEntry(domain=DOMAIN, data={}, options=options or {}, title=TITLE)
        entry.add_to_hass(self.hass)
        self.entry = entry
        assert await self.hass.config_entries.async_setup(entry.entry_id)
        await self.hass.async_block_till_done()
        assert entry.state is ConfigEntryState.LOADED
        return entry

    def close(self) -> None:
        if self._patch is not None:
            self._patch.stop()
            self._patch = None

    async def long(self, seconds: float) -> None:
        await self.advance(seconds, step=LONG_STEP)

    # the issues, as Home Assistant keeps them

    def issues(self) -> dict[str, ir.IssueEntry]:
        registry = ir.async_get(self.hass)
        return {iid: issue for (domain, iid), issue in registry.issues.items() if domain == DOMAIN}

    def issue(self, issue_id: str) -> ir.IssueEntry:
        found = self.issues().get(issue_id)
        assert found is not None, (issue_id, sorted(self.issues()))
        return found

    @property
    def watcher(self) -> IssueWatcher:
        return self.hass.data[WATCHER_KEY]

    def ignore(self, issue_id: str) -> None:
        ir.async_ignore_issue(self.hass, DOMAIN, issue_id, True)

    # VT's side

    def healthy_vt(self, *, boiler: str = "off", configured: Any = True) -> None:
        """VT with a boiler sensor that is configured and a threshold that is on."""
        self.vt()
        self.add_boiler(boiler)
        set_state(self.hass, BOILER, boiler, is_central_boiler_configured=configured)
        add_threshold(self.hass, "count", "1")
        add_threshold(self.hass, "power", "0")

    def orphan_boiler(self) -> None:
        """VT's boiler sensor as Home Assistant leaves it after VT's central boiler was turned
        off: registered, an unavailable placeholder state."""
        self.add_boiler("unavailable")
        set_state(self.hass, BOILER, "unavailable", restored=True)

    def make_stale(self, uid: str) -> None:
        set_state(self.hass, f"sensor.test_temp_{uid}", "unavailable")


@pytest.fixture
async def site(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> AsyncIterator[IssueSite]:
    freezer.move_to("2026-12-18 12:00:00+00:00")
    harness = IssueSite(hass, freezer)
    yield harness
    harness.close()


async def healthy_house(site: IssueSite, **setup: Any) -> IssueSite:
    """z1 asks and is open, z2 asks nothing; VT's boiler sensor, thresholds and mode known."""
    site.healthy_vt()
    site.add_zone("z1", on_percent=1.0)
    site.add_zone("z2", **NO_ASK)
    await site.setup(**setup)
    site.link("z1")
    site.link("z2")
    await site.advance(SETTLED_S)
    assert site.snap.decision.outcome is Outcome.HEAT
    return site


def entity_ids_in(issue: ir.IssueEntry) -> list[str]:
    """Anything in an issue's placeholders or data that looks like an entity id."""
    found: list[str] = []
    for part in (issue.translation_placeholders, issue.data):
        for value in (part or {}).values():
            found.extend(ENTITY_ID.findall(str(value)))
    return found


# --- conditions: the rows of the table, one field changed at a time -------------------------------


def by_id(items: list[Condition]) -> dict[str, Condition]:
    mapping = {item.issue_id: item for item in items}
    assert len(mapping) == len(items), "issue ids are unique"
    return mapping


def conds(
    snapshot: Snapshot | None,
    settings: Settings,
    *,
    failed: bool = False,
    problems: tuple[str, ...] = (),
) -> dict[str, Condition]:
    return by_id(conditions(snapshot, failed, settings, problems, ENTRY_ID))


def with_central(snapshot: Snapshot, **changes: Any) -> Snapshot:
    return replace(snapshot, central=replace(snapshot.central, **changes))


def with_zone(snapshot: Snapshot, uid: str, **changes: Any) -> Snapshot:
    views = tuple(
        replace(view, **changes) if view.unique_id == uid else view for view in snapshot.zones
    )
    return replace(snapshot, zones=views)


def with_share(snapshot: Snapshot, uid: str, **changes: Any) -> Snapshot:
    ids = [view.unique_id for view in snapshot.zones]
    shares = list(snapshot.decision.zones)
    shares[ids.index(uid)] = replace(shares[ids.index(uid)], **changes)
    return replace(snapshot, decision=replace(snapshot.decision, zones=tuple(shares)))


def with_reason(snapshot: Snapshot, reason: HouseReason) -> Snapshot:
    return replace(snapshot, decision=replace(snapshot.decision, reason=reason))


@pytest.fixture
async def base(site: IssueSite) -> tuple[Snapshot, Settings]:
    """A snapshot of a healthy house (z1 asking and open, z2 quiet) and the settings it ran on."""
    await healthy_house(site)
    return site.snap, site.runtime.settings


def values(found: Mapping[str, Condition], ids: set[str] | None = None) -> dict[str, Any]:
    return {iid: cond.value for iid, cond in found.items() if ids is None or iid in ids}


async def test_a_healthy_house_has_no_condition_true(base: tuple[Snapshot, Settings]) -> None:
    snapshot, settings = base
    found = conds(snapshot, settings)
    assert {iid for iid in found if iid in HOUSE_IDS} == HOUSE_IDS
    for uid in ("z1", "z2"):
        for prefix in (ZONE_UNREADABLE, ZONE_ROGUE, ZONE_NEVER):
            assert prefix + uid in found
    assert not [iid for iid, cond in found.items() if cond.value is True], values(found)
    assert found["vt_missing"].value is False
    assert found["no_zones"].value is False
    assert found["settings_replaced"].value is False


async def test_the_conditions_name_every_zone_of_the_snapshot_and_no_more(
    base: tuple[Snapshot, Settings],
) -> None:
    snapshot, settings = base
    ids = set(conds(snapshot, settings))
    assert ids == HOUSE_IDS | {
        prefix + uid for uid in ("z1", "z2") for prefix in (ZONE_UNREADABLE, ZONE_ROGUE, ZONE_NEVER)
    }
    one = replace(snapshot, zones=snapshot.zones[:1], decision=replace(snapshot.decision, zones=()))
    assert set(conds(one, settings)) == HOUSE_IDS | {
        prefix + "z1" for prefix in (ZONE_UNREADABLE, ZONE_ROGUE, ZONE_NEVER)
    }


async def test_without_a_snapshot_every_condition_but_the_settings_is_unknown(
    base: tuple[Snapshot, Settings],
) -> None:
    _, settings = base
    found = conds(None, settings)
    assert {iid for iid in found if iid in HOUSE_IDS} == HOUSE_IDS
    for iid, cond in found.items():
        if iid != "settings_replaced":
            assert cond.value is None, iid
    assert found["settings_replaced"].value is False


async def test_after_a_failed_evaluation_every_condition_but_the_settings_is_unknown(
    base: tuple[Snapshot, Settings],
) -> None:
    snapshot, settings = base
    found = conds(with_central(snapshot, vt_loaded=False), settings, failed=True)
    for iid, cond in found.items():
        if iid != "settings_replaced":
            assert cond.value is None, iid
    assert found["settings_replaced"].value is False


@pytest.mark.parametrize("failed", [True, False])
async def test_the_settings_condition_is_known_even_without_a_snapshot_or_after_a_failure(
    base: tuple[Snapshot, Settings], failed: bool
) -> None:
    snapshot, settings = base
    for shown in (None, snapshot):
        found = conds(shown, settings, failed=failed, problems=("zone", "house.persist_s"))
        cond = found["settings_replaced"]
        assert cond.value is True
        assert cond.key is IssueKey.SETTINGS_REPLACED
        assert cond.hold == AT_ONCE
        assert "zone" in cond.placeholders["settings"]
        assert "house.persist_s" in cond.placeholders["settings"]
        assert not cond.data


async def test_settings_replaced_is_false_without_problems_and_never_unknown(
    base: tuple[Snapshot, Settings],
) -> None:
    snapshot, settings = base
    assert conds(snapshot, settings)["settings_replaced"].value is False
    assert conds(None, settings)["settings_replaced"].value is False


async def test_vt_missing_follows_whether_vt_is_loaded(base: tuple[Snapshot, Settings]) -> None:
    snapshot, settings = base
    gone = conds(with_central(snapshot, vt_loaded=False), settings)["vt_missing"]
    assert gone.value is True
    assert gone.key is IssueKey.VT_MISSING
    assert gone.hold == VT_HOLD
    assert not gone.data
    assert conds(snapshot, settings)["vt_missing"].value is False
    for registration in Registration:
        loaded = with_central(replace(snapshot, registration=registration), vt_loaded=True)
        assert conds(loaded, settings)["vt_missing"].value is False


async def test_vt_unsupported_needs_vt_loaded_and_an_answer_about_the_interface(
    base: tuple[Snapshot, Settings],
) -> None:
    snapshot, settings = base
    cases = {
        (True, Registration.UNSUPPORTED): True,
        (True, Registration.REGISTERED): False,
        (True, Registration.WAITING): None,
        (False, Registration.UNSUPPORTED): None,
        (False, Registration.REGISTERED): None,
        (False, Registration.WAITING): None,
    }
    for (loaded, registration), expected in cases.items():
        shown = with_central(replace(snapshot, registration=registration), vt_loaded=loaded)
        cond = conds(shown, settings)["vt_unsupported"]
        assert cond.value is expected, (loaded, registration)
        assert cond.key is IssueKey.VT_UNSUPPORTED
        assert cond.hold == VT_HOLD


async def test_boiler_missing_is_true_when_neither_vts_sensor_nor_a_pick_is_read(
    base: tuple[Snapshot, Settings],
) -> None:
    snapshot, settings = base
    missing = with_central(
        snapshot,
        boiler_source=BoilerSource.MISSING,
        boiler=BoilerState.MISSING,
        boiler_entity_id=None,
        boiler_on=None,
        configured=None,
    )
    cond = conds(missing, settings)["boiler_missing"]
    assert cond.value is True
    assert cond.key is IssueKey.BOILER_MISSING
    assert cond.hold == VT_HOLD
    assert dict(cond.data or {}) == {"entry_id": ENTRY_ID}
    # a pick whose entity has no state is still "not found"
    picked = with_central(missing, boiler_source=BoilerSource.PICKED, boiler_entity_id="x.y")
    assert conds(picked, settings)["boiler_missing"].value is True


async def test_boiler_missing_is_false_when_the_boiler_is_read_from_either_source(
    base: tuple[Snapshot, Settings],
) -> None:
    snapshot, settings = base
    assert snapshot.central.boiler_source is BoilerSource.FOUND
    assert conds(snapshot, settings)["boiler_missing"].value is False
    for state in (BoilerState.ON, BoilerState.OFF, BoilerState.UNAVAILABLE, BoilerState.UNKNOWN):
        picked = with_central(snapshot, boiler_source=BoilerSource.PICKED, boiler=state)
        assert conds(picked, settings)["boiler_missing"].value is False, state
    found_without_state = with_central(snapshot, boiler=BoilerState.MISSING)
    assert conds(found_without_state, settings)["boiler_missing"].value is False


async def test_boiler_missing_is_unknown_while_vt_is_not_loaded(
    base: tuple[Snapshot, Settings],
) -> None:
    snapshot, settings = base
    shown = with_central(
        snapshot, vt_loaded=False, boiler_source=BoilerSource.MISSING, boiler=BoilerState.MISSING
    )
    assert conds(shown, settings)["boiler_missing"].value is None


async def test_boiler_not_configured_follows_vts_flag(base: tuple[Snapshot, Settings]) -> None:
    snapshot, settings = base
    cases = {False: True, True: False, None: None}
    for configured, expected in cases.items():
        cond = conds(with_central(snapshot, configured=configured), settings)[
            "boiler_not_configured"
        ]
        assert cond.value is expected, configured
        assert cond.key is IssueKey.BOILER_NOT_CONFIGURED
        assert cond.hold == VT_HOLD
    not_loaded = with_central(snapshot, vt_loaded=False, configured=False)
    assert conds(not_loaded, settings)["boiler_not_configured"].value is None


async def test_thresholds_zero_means_both_off_as_vt_reads_them(
    base: tuple[Snapshot, Settings],
) -> None:
    snapshot, settings = base
    cases: list[tuple[Any, Any, bool | None]] = [
        (0, 0, True),
        (0.0, 0.0, True),
        (0.5, 0, True),  # a count fraction below one is off for VT
        (0.99, 0.0, True),
        (0.99, 0.5, False),  # GT: 0.5 kW is a real power threshold, not off
        (0, 0.5, False),
        (0, 0.1, False),
        (0.5, 0.5, False),
        (0, 0.99, False),
        (1, 0, False),
        (0, 1, False),
        (2.5, 1500.0, False),
        (-1, 0, False),  # below VT's range: not called off
        (None, 0, None),
        (0, None, None),
        (None, None, None),
        (1, None, None),  # one side not known: the plan answers only for both known
        (float("nan"), 0, None),
        (0, float("inf"), None),
        (0, -float("inf"), None),
        (0, "0", None),  # a text is no threshold
        (0, True, None),
        (True, 0, None),
        (-0.5, 0, False),
        (0, -0.5, False),
    ]
    for count, power, expected in cases:
        shown = with_central(snapshot, count_threshold=count, power_threshold=power)
        cond = conds(shown, settings)["thresholds_zero"]
        assert cond.value is expected, (count, power)
        assert cond.key is IssueKey.THRESHOLDS_ZERO
        assert cond.hold == VT_HOLD
    not_loaded = with_central(snapshot, vt_loaded=False, count_threshold=0, power_threshold=0)
    assert conds(not_loaded, settings)["thresholds_zero"].value is None


async def test_no_zones_needs_vt_loaded_and_registered(base: tuple[Snapshot, Settings]) -> None:
    snapshot, settings = base
    empty = replace(snapshot, zones=(), decision=replace(snapshot.decision, zones=()))
    cond = conds(empty, settings)["no_zones"]
    assert cond.value is True
    assert cond.key is IssueKey.NO_ZONES
    assert cond.hold == VT_HOLD
    assert conds(snapshot, settings)["no_zones"].value is False
    for registration in (Registration.WAITING, Registration.UNSUPPORTED):
        assert conds(replace(empty, registration=registration), settings)["no_zones"].value is None
    gone = with_central(empty, vt_loaded=False)
    assert conds(gone, settings)["no_zones"].value is None
    # (zones listed while VT is not readable: the plan's table leaves open whether that is False
    # or unknown; either keeps a repair from being raised, so it is not asserted)


async def test_start_waiting_follows_the_start_up_gate_and_names_the_zones_not_settled(
    base: tuple[Snapshot, Settings],
) -> None:
    snapshot, settings = base
    starting = with_reason(snapshot, HouseReason.STARTING)
    starting = with_share(with_share(starting, "z1", settled=False), "z2", settled=True)
    cond = conds(starting, settings)["start_waiting"]
    assert cond.value is True
    assert cond.key is IssueKey.START_WAITING
    assert cond.placeholders["zones"] == snapshot.zones[0].title
    expected = Hold(settings.zone.settle_max_s + settings.house.start_delay_s + START_MARGIN_S, 0.0)
    assert cond.hold == expected
    both = with_share(starting, "z2", settled=False)
    names = conds(both, settings)["start_waiting"].placeholders["zones"]
    assert snapshot.zones[0].title in names
    assert snapshot.zones[1].title in names
    assert ", " in names
    for reason in HouseReason:
        if reason is HouseReason.STARTING:
            continue
        assert conds(with_reason(snapshot, reason), settings)["start_waiting"].value is False
    assert (
        conds(with_reason(snapshot, HouseReason.STARTING), settings)["start_waiting"].value is True
    )


async def test_the_start_waiting_hold_follows_the_settings_not_a_constant(
    base: tuple[Snapshot, Settings],
) -> None:
    snapshot, settings = base
    moved = replace(
        settings,
        zone=replace(ZoneParams(), settle_max_s=ZoneParams().settle_max_s - 600.0),
        house=replace(HouseParams(), start_delay_s=0.0),
    )
    first = conds(snapshot, settings)["start_waiting"].hold
    second = conds(snapshot, moved)["start_waiting"].hold
    assert first.raise_s - second.raise_s == pytest.approx(
        settings.zone.settle_max_s
        - moved.zone.settle_max_s
        + settings.house.start_delay_s
        - moved.house.start_delay_s
    )
    assert second.clear_s == 0.0


PROBLEM_KEYS = {
    Problem.UNLINKED: IssueKey.ZONE_UNLINKED,
    Problem.READ_ERROR: IssueKey.ZONE_UNLINKED,
    Problem.NOT_READY: IssueKey.ZONE_NOT_READY,
    Problem.MODE_UNKNOWN: IssueKey.ZONE_STALE,
    Problem.NO_TIMESTAMP: IssueKey.ZONE_STALE,
    Problem.STALE: IssueKey.ZONE_STALE,
    Problem.SAFETY: IssueKey.ZONE_SAFETY,
}


async def test_a_zones_problem_names_the_key_of_its_repair(
    base: tuple[Snapshot, Settings],
) -> None:
    snapshot, settings = base
    assert set(Problem) - set(PROBLEM_KEYS) == {Problem.BAD_PARAMS}
    zone = snapshot.zones[0]
    for problem, key in PROBLEM_KEYS.items():
        found = conds(with_zone(snapshot, "z1", problem=problem), settings)
        cond = found[ZONE_UNREADABLE + "z1"]
        assert cond.value is True, problem
        assert cond.key is key, problem
        assert cond.hold == ZONE_HOLD
        assert dict(cond.placeholders) == {"zone": zone.title}
        assert not cond.data
        assert found[ZONE_UNREADABLE + "z2"].value is False  # the other zone, no problem


async def test_a_zone_with_no_problem_or_wrong_parameters_has_no_repair(
    base: tuple[Snapshot, Settings],
) -> None:
    snapshot, settings = base
    for problem in (None, Problem.BAD_PARAMS):
        cond = conds(with_zone(snapshot, "z1", problem=problem), settings)[ZONE_UNREADABLE + "z1"]
        assert cond.value is False, problem


async def test_zone_repairs_wait_while_vt_is_missing_or_does_not_accept_the_plugin(
    base: tuple[Snapshot, Settings],
) -> None:
    """E3-9: one repair for a VT outage, not one for every zone. Unknown, so a repair already
    shown stays and none is raised."""
    snapshot, settings = base
    troubled = with_zone(
        snapshot, "z1", problem=Problem.STALE, rogue=True, never=(NeverCall.NO_RULE,)
    )
    assert conds(troubled, settings)[ZONE_UNREADABLE + "z1"].value is True
    waiting = [
        with_central(troubled, vt_loaded=False),
        replace(troubled, registration=Registration.WAITING),
        replace(troubled, registration=Registration.UNSUPPORTED),
        with_central(replace(troubled, registration=Registration.UNSUPPORTED), vt_loaded=False),
    ]
    for shown in waiting:
        found = conds(shown, settings)
        for prefix in (ZONE_UNREADABLE, ZONE_ROGUE, ZONE_NEVER):
            for uid in ("z1", "z2"):
                assert found[prefix + uid].value is None, (prefix, uid, shown.registration)


async def test_a_rogue_zone_is_a_repair_with_its_numbers_and_its_reset(
    base: tuple[Snapshot, Settings],
) -> None:
    snapshot, settings = base
    shown = with_zone(snapshot, "z1", rogue=True, run_s=200 * 3600.0, asking_share=0.75)
    cond = conds(shown, settings)[ZONE_ROGUE + "z1"]
    assert cond.value is True
    assert cond.key is IssueKey.ZONE_ROGUE
    assert cond.hold == ROGUE_HOLD
    assert dict(cond.placeholders) == {
        "zone": snapshot.zones[0].title,
        "share": "75",
        "hours": "200",
    }
    assert dict(cond.data or {}) == {"entry_id": ENTRY_ID, "zone": "z1"}


async def test_a_zone_not_flagged_and_not_over_the_share_is_false(
    base: tuple[Snapshot, Settings],
) -> None:
    snapshot, settings = base
    checks = settings.checks
    below = [
        {"run_s": 0.0, "asking_share": None},
        {"run_s": checks.rogue_min_run_s + 1.0, "asking_share": None},
        {"run_s": checks.rogue_min_run_s + 1.0, "asking_share": checks.rogue_share},  # not above
        {"run_s": checks.rogue_min_run_s, "asking_share": 1.0},  # not past the minimum
        {"run_s": checks.rogue_min_run_s - 1.0, "asking_share": 1.0},
        {"run_s": checks.rogue_min_run_s + 1.0, "asking_share": checks.rogue_share - 0.1},
    ]
    for changes in below:
        cond = conds(with_zone(snapshot, "z1", rogue=False, **changes), settings)
        assert cond[ZONE_ROGUE + "z1"].value is False, changes


async def test_a_zone_over_the_share_but_not_yet_flagged_is_unknown_not_false(
    base: tuple[Snapshot, Settings],
) -> None:
    """E3-22: after a reload the core has not held its flag yet; a repair already shown must
    neither clear nor be raised again."""
    snapshot, settings = base
    checks = settings.checks
    shown = with_zone(
        snapshot,
        "z1",
        rogue=False,
        run_s=checks.rogue_min_run_s + 1.0,
        asking_share=min(1.0, checks.rogue_share + 0.1),
    )
    assert conds(shown, settings)[ZONE_ROGUE + "z1"].value is None
    flagged = with_zone(shown, "z1", rogue=True)
    assert conds(flagged, settings)[ZONE_ROGUE + "z1"].value is True


async def test_a_zone_that_can_never_call_names_the_first_reason_but_weight_zero(
    base: tuple[Snapshot, Settings],
) -> None:
    snapshot, settings = base
    cases: list[tuple[tuple[NeverCall, ...], IssueKey | None]] = [
        ((), None),
        ((NeverCall.WEIGHT_ZERO,), None),
        ((NeverCall.NO_RULE,), IssueKey.ZONE_NO_RULE),
        ((NeverCall.NEVER_OPEN,), IssueKey.ZONE_NEVER_OPEN),
        ((NeverCall.WEIGHT_ZERO, NeverCall.NO_RULE), IssueKey.ZONE_NO_RULE),
        ((NeverCall.WEIGHT_ZERO, NeverCall.NEVER_OPEN), IssueKey.ZONE_NEVER_OPEN),
        ((NeverCall.NO_RULE, NeverCall.NEVER_OPEN), IssueKey.ZONE_NO_RULE),
    ]
    for reasons, key in cases:
        found = conds(with_zone(snapshot, "z1", never=reasons), settings)
        cond = found[ZONE_NEVER + "z1"]
        assert cond.value is (key is not None), reasons
        if key is not None:
            assert cond.key is key, reasons
        assert cond.hold == NEVER_HOLD
        assert dict(cond.placeholders) == {"zone": snapshot.zones[0].title}
        assert found[ZONE_NEVER + "z2"].value is False


async def test_the_conditions_never_name_an_entity_id_in_their_placeholders_or_data(
    base: tuple[Snapshot, Settings],
) -> None:
    snapshot, settings = base
    shown = with_zone(
        snapshot, "z1", problem=Problem.STALE, rogue=True, run_s=36000.0, asking_share=0.9
    )
    shown = with_central(shown, boiler_source=BoilerSource.PICKED, boiler_entity_id=PICKED)
    for cond in conds(shown, settings, problems=("zone",)).values():
        for part in (cond.placeholders, cond.data):
            for text in (part or {}).values():
                assert not ENTITY_ID.findall(str(text)), (cond.issue_id, text)


async def test_conditions_do_not_change_what_they_are_given(
    base: tuple[Snapshot, Settings],
) -> None:
    snapshot, settings = base
    before = (snapshot, settings)
    conds(snapshot, settings, problems=("zone",))
    assert (snapshot, settings) == before


async def test_a_snapshot_whose_decision_has_no_shares_gives_no_zone_condition_that_crashes(
    base: tuple[Snapshot, Settings],
) -> None:
    """Wrong parameters or no clock: ``decision.zones`` is empty while the zones are listed."""
    snapshot, settings = base
    shown = replace(snapshot, decision=replace(snapshot.decision, zones=()))
    found = conds(shown, settings)
    assert found[ZONE_UNREADABLE + "z1"].value is False
    assert ZONE_NEVER + "z1" in found


# --- raising and clearing: the holds -------------------------------------------------------------


async def test_vt_not_found_is_raised_only_after_its_hold(site: IssueSite) -> None:
    await site.setup()  # no VT at all
    assert site.snap.central.vt_loaded is False
    await site.advance(VT_HOLD.raise_s - 2 * 60)
    assert "vt_missing" not in site.issues()
    await site.advance(2 * 2 * 60)
    issue = site.issue("vt_missing")
    assert issue.config_entry_id == site.entry.entry_id  # type: ignore[union-attr]
    assert issue.severity is ir.IssueSeverity.WARNING
    assert issue.is_persistent is False
    assert issue.is_fixable is False
    assert issue.translation_key == "vt_missing"
    assert issue.domain == DOMAIN
    assert not entity_ids_in(issue)


async def test_vt_back_clears_the_repair_only_after_its_hold(site: IssueSite) -> None:
    await site.setup()
    await site.advance(VT_HOLD.raise_s + 120)
    assert "vt_missing" in site.issues()
    site.vt()
    await site.advance(VT_HOLD.clear_s - 2 * 60)
    assert "vt_missing" in site.issues()
    await site.advance(2 * 2 * 60)
    assert "vt_missing" not in site.issues()
    assert site.watcher.holds["vt_missing"].raised is False


async def test_a_vt_that_comes_and_goes_before_the_hold_raises_nothing(site: IssueSite) -> None:
    await site.setup()
    await site.advance(VT_HOLD.raise_s - 2 * 60)
    site.vt()
    await site.advance(120)
    site.hass.config.components.remove(VT_DOMAIN)
    await site.advance(VT_HOLD.raise_s - 2 * 60)
    assert "vt_missing" not in site.issues()  # the spell started again when VT came back


async def test_a_healthy_house_raises_nothing_over_a_long_time(site: IssueSite) -> None:
    await healthy_house(site)
    await site.long(VT_HOLD.raise_s + ZONE_HOLD.raise_s)
    assert site.issues() == {}
    assert site.snap.decision.outcome is Outcome.HEAT


async def test_the_interface_missing_in_vt_is_raised_and_the_zones_wait(site: IssueSite) -> None:
    site.api = BareApi()  # type: ignore[assignment]
    site.vt()
    site.add_zone("z1")
    await site.setup()
    assert site.snap.registration is Registration.UNSUPPORTED
    await site.long(ZONE_HOLD.raise_s + VT_HOLD.raise_s)
    assert "vt_unsupported" in site.issues()
    zone_issues = [iid for iid in site.issues() if iid.startswith("zone_")]
    assert zone_issues == []  # the unreachable zone has no repair of its own while VT is the cause
    assert "no_zones" not in site.issues()  # nor is "no zone counted" said while VT cannot be read
    assert site.issue("vt_unsupported").is_fixable is False


async def test_the_boiler_sensor_left_in_the_registry_is_missing_and_the_pick_repair_is_offered(
    site: IssueSite,
) -> None:
    site.vt()
    site.orphan_boiler()
    site.add_zone("z1", **NO_ASK)
    await site.setup()
    site.link("z1")
    await site.advance(VT_HOLD.raise_s + 120)
    assert site.snap.central.boiler_source is BoilerSource.MISSING
    issue = site.issue("boiler_missing")
    assert issue.is_fixable is True
    assert dict(issue.data or {}) == {"entry_id": site.entry.entry_id}  # type: ignore[union-attr]
    assert issue.translation_key == "boiler_missing"
    assert not entity_ids_in(issue)


async def test_a_pick_that_is_read_means_no_boiler_repair(site: IssueSite) -> None:
    site.vt()
    site.orphan_boiler()
    set_state(site.hass, PICKED, "off")
    site.add_zone("z1", **NO_ASK)
    await site.setup(settings=Settings(boiler_entity_id=PICKED))
    site.link("z1")
    await site.advance(VT_HOLD.raise_s + 120)
    assert site.snap.central.boiler_source is BoilerSource.PICKED
    assert "boiler_missing" not in site.issues()


async def test_vts_own_sensor_appearing_clears_the_boiler_repair_after_its_hold(
    site: IssueSite,
) -> None:
    site.vt()
    site.orphan_boiler()
    site.add_zone("z1", **NO_ASK)
    await site.setup()
    site.link("z1")
    await site.advance(VT_HOLD.raise_s + 120)
    assert "boiler_missing" in site.issues()
    set_state(site.hass, BOILER, "off", is_central_boiler_configured=True)  # VT provides it again
    await site.advance(VT_HOLD.clear_s + 120)
    assert "boiler_missing" not in site.issues()
    assert site.snap.central.boiler_source is BoilerSource.FOUND


async def test_a_boiler_without_a_command_is_raised_and_clears_when_set(site: IssueSite) -> None:
    site.healthy_vt(configured=False)
    site.add_zone("z1", **NO_ASK)
    await site.setup()
    site.link("z1")
    await site.advance(VT_HOLD.raise_s + 120)
    assert site.issue("boiler_not_configured").is_fixable is False
    assert "boiler_missing" not in site.issues()
    set_state(site.hass, BOILER, "off", is_central_boiler_configured=True)
    await site.advance(VT_HOLD.clear_s + 120)
    assert "boiler_not_configured" not in site.issues()


@pytest.mark.parametrize(
    ("count", "power"),
    [("0", "0"), ("0.5", "0")],
    ids=["zero", "fraction-count"],
)
async def test_both_thresholds_off_are_raised_and_one_on_clears_it(
    site: IssueSite, count: str, power: str
) -> None:
    site.vt()
    site.add_boiler("off")
    set_state(site.hass, BOILER, "off", is_central_boiler_configured=True)
    add_threshold(site.hass, "count", count)
    add_threshold(site.hass, "power", power)
    site.add_zone("z1", **NO_ASK)
    await site.setup()
    site.link("z1")
    await site.advance(VT_HOLD.raise_s - 2 * 60)
    assert "thresholds_zero" not in site.issues()
    await site.advance(2 * 2 * 60)
    assert site.issue("thresholds_zero").is_fixable is False
    add_threshold(site.hass, "count", "1")
    await site.advance(VT_HOLD.clear_s + 120)
    assert "thresholds_zero" not in site.issues()


@pytest.mark.parametrize(
    ("count", "power"),
    [("0", "0.1"), ("0", "0.9"), ("0.5", "0.5"), ("0.5", "1")],
    ids=["power-tenth", "fraction-power", "both-fractions", "power-one"],
)
async def test_a_power_threshold_above_zero_is_on_so_nothing_is_raised(
    site: IssueSite, count: str, power: str
) -> None:
    """GT: VT's power threshold has a step of a tenth of a kW: only 0 is off."""
    site.vt()
    site.add_boiler("off")
    set_state(site.hass, BOILER, "off", is_central_boiler_configured=True)
    add_threshold(site.hass, "count", count)
    add_threshold(site.hass, "power", power)
    site.add_zone("z1", **NO_ASK)
    await site.setup()
    site.link("z1")
    await site.advance(VT_HOLD.raise_s + 2 * 2 * 60)
    assert "thresholds_zero" not in site.issues()


async def test_thresholds_not_known_raise_nothing(site: IssueSite) -> None:
    """Missing, unavailable or unknown thresholds are not "off": nothing is said."""
    site.vt()
    site.add_boiler("off")
    set_state(site.hass, BOILER, "off", is_central_boiler_configured=True)
    add_threshold(site.hass, "count", "unavailable")
    add_threshold(site.hass, "power", None)
    site.add_zone("z1", **NO_ASK)
    await site.setup()
    site.link("z1")
    await site.long(VT_HOLD.raise_s + VT_HOLD.raise_s)
    assert "thresholds_zero" not in site.issues()


async def test_no_zone_counted_is_raised_and_a_ticked_zone_clears_it(site: IssueSite) -> None:
    site.healthy_vt()
    await site.setup()
    assert site.snap.zones == ()
    await site.advance(VT_HOLD.raise_s - 2 * 60)
    assert "no_zones" not in site.issues()
    await site.advance(2 * 2 * 60)
    assert site.issue("no_zones").is_fixable is False
    site.add_zone("z1", **NO_ASK)  # ticked in VT
    site.link("z1")
    await site.advance(VT_HOLD.clear_s + 120)
    assert "no_zones" not in site.issues()


async def test_a_zone_not_readable_for_long_is_raised_after_the_zone_hold(site: IssueSite) -> None:
    await healthy_house(site)
    site.make_stale("z1")
    await site.advance(60)
    assert site.view("z1").problem is Problem.STALE
    await site.long(ZONE_HOLD.raise_s - 2 * LONG_STEP)
    assert not [iid for iid in site.issues() if iid.startswith("zone_")]
    await site.long(4 * LONG_STEP)
    issue = site.issue(ZONE_UNREADABLE + "z1")
    assert issue.translation_key == "zone_stale"
    assert dict(issue.translation_placeholders or {}) == {"zone": site.view("z1").title}
    assert issue.is_fixable is False
    assert issue.severity is ir.IssueSeverity.WARNING
    assert issue.config_entry_id == site.entry.entry_id  # type: ignore[union-attr]
    assert not entity_ids_in(issue)
    assert ZONE_UNREADABLE + "z2" not in site.issues()
    assert set(site.issues()) == {ZONE_UNREADABLE + "z1"}  # nothing else is wrong


async def test_a_zone_whose_problem_changes_keeps_its_issue_with_the_new_key(
    site: IssueSite,
) -> None:
    await healthy_house(site)
    site.make_stale("z1")
    await site.long(ZONE_HOLD.raise_s + 2 * LONG_STEP)
    assert site.issue(ZONE_UNREADABLE + "z1").translation_key == "zone_stale"
    site.events.clear()
    await site.long(2 * LONG_STEP)
    assert site.events == []  # the same key: not created again, not updated
    set_state(site.hass, climate_entity("z1"), "heat", is_ready=False, preset_mode="none")
    await site.advance(60)
    assert site.view("z1").problem is Problem.NOT_READY
    await site.advance(60)
    issue = site.issue(ZONE_UNREADABLE + "z1")
    assert issue.translation_key == "zone_not_ready"
    assert dict(issue.translation_placeholders or {}) == {"zone": site.view("z1").title}
    assert len([iid for iid in site.issues() if iid.startswith(ZONE_UNREADABLE)]) == 1


async def test_a_zone_back_clears_its_repair_after_the_clear_time(site: IssueSite) -> None:
    await healthy_house(site)
    site.make_stale("z1")
    await site.long(ZONE_HOLD.raise_s + 2 * LONG_STEP)
    assert ZONE_UNREADABLE + "z1" in site.issues()
    set_state(site.hass, "sensor.test_temp_z1", "19.5")
    await site.advance(60)
    assert site.view("z1").problem is None
    await site.advance(ZONE_HOLD.clear_s - 2 * 60, step=60)
    assert ZONE_UNREADABLE + "z1" in site.issues()
    await site.advance(2 * 2 * 60, step=60)
    assert ZONE_UNREADABLE + "z1" not in site.issues()


async def test_a_zone_unticked_in_vt_clears_its_repair_and_its_hold_is_dropped(
    site: IssueSite,
) -> None:
    await healthy_house(site)
    site.make_stale("z1")
    await site.long(ZONE_HOLD.raise_s + 2 * LONG_STEP)
    assert ZONE_UNREADABLE + "z1" in site.issues()
    site.set_counted("z1", False)
    await site.advance(60)
    assert "z1" not in {z.unique_id for z in site.snap.zones}
    assert ZONE_UNREADABLE + "z1" in site.issues()  # the clear time has not passed
    await site.advance(ZONE_HOLD.clear_s + 2 * 60, step=60)
    assert ZONE_UNREADABLE + "z1" not in site.issues()
    assert not [hold for hold in site.watcher.holds if hold.endswith("z1")]  # no growth


async def test_the_holds_of_a_zone_that_never_raised_are_dropped_when_it_goes(
    site: IssueSite,
) -> None:
    await healthy_house(site)
    site.set_counted("z2", False)
    await site.advance(ZONE_HOLD.clear_s + 5 * 60, step=60)
    assert "z2" not in {z.unique_id for z in site.snap.zones}
    assert not [hold for hold in site.watcher.holds if hold.endswith("z2")]


async def test_zone_repairs_wait_while_vt_is_missing_and_one_repair_says_so(
    site: IssueSite,
) -> None:
    await healthy_house(site)
    site.make_stale("z1")
    await site.advance(60)
    site.hass.config.components.remove(VT_DOMAIN)
    await site.long(ZONE_HOLD.raise_s + VT_HOLD.raise_s)
    assert "vt_missing" in site.issues()
    assert not [iid for iid in site.issues() if iid.startswith("zone_")]
    site.vt()  # VT back
    await site.long(VT_HOLD.clear_s + 2 * LONG_STEP)
    assert "vt_missing" not in site.issues()


async def test_two_zones_with_the_same_title_have_distinct_repairs_with_no_title_stored(
    site: IssueSite,
) -> None:
    """E3-34: the issue ids carry VT's entry ids, the issues are not persistent: the registry's
    stored data and Home Assistant's own diagnostics list no zone title."""
    title = "Zone Same Title"
    site.healthy_vt()
    site.add_zone("z1", title=title, **NO_ASK)
    site.add_zone("z2", title=title, **NO_ASK)
    site.add_zone("z3", title="", **NO_ASK)
    await site.setup()
    for uid in ("z1", "z2", "z3"):
        site.link(uid)
    await site.advance(SETTLED_S)
    for uid in ("z1", "z2", "z3"):
        site.make_stale(uid)
    await site.long(ZONE_HOLD.raise_s + 2 * LONG_STEP)
    found = {iid: issue for iid, issue in site.issues().items() if iid.startswith(ZONE_UNREADABLE)}
    assert set(found) == {ZONE_UNREADABLE + uid for uid in ("z1", "z2", "z3")}
    for uid in ("z1", "z2"):
        assert found[ZONE_UNREADABLE + uid].translation_placeholders == {"zone": title}
    assert isinstance((found[ZONE_UNREADABLE + "z3"].translation_placeholders or {})["zone"], str)
    registry = ir.async_get(site.hass)
    stored = json.dumps(registry._data_to_save(), default=str)
    assert title not in stored
    listed = json.dumps(
        [issue.to_json() for (domain, _), issue in registry.issues.items() if domain == DOMAIN],
        default=str,
    )
    assert title not in listed
    assert all(issue.is_persistent is False for issue in found.values())


async def test_a_zone_that_keeps_asking_is_a_repair_with_its_numbers_raised_at_once(
    site: IssueSite, hass_storage: dict[str, Any]
) -> None:
    await rogue_house(site, hass_storage)
    issue = site.issue(ZONE_ROGUE + "z1")
    assert issue.translation_key == "zone_rogue"
    assert issue.is_fixable is True
    assert issue.severity is ir.IssueSeverity.WARNING
    assert issue.is_persistent is False
    assert issue.config_entry_id == site.entry.entry_id  # type: ignore[union-attr]
    placeholders = dict(issue.translation_placeholders or {})
    assert set(placeholders) == {"zone", "share", "hours"}
    assert placeholders["zone"] == site.view("z1").title
    assert 89 <= int(placeholders["share"]) <= 91
    assert placeholders["hours"] == "10"
    assert dict(issue.data or {}) == {"entry_id": site.entry.entry_id, "zone": "z1"}  # type: ignore[union-attr]
    assert entity_ids_in(issue) == []
    assert ZONE_ROGUE + "z2" not in site.issues()


async def test_a_zone_that_asks_but_is_never_open_is_raised_and_clears_when_it_opens(
    site: IssueSite,
) -> None:
    quick = Settings(checks=replace(CheckParams(), never_s=600.0))  # the lowest value allowed
    site.healthy_vt()
    site.add_zone("z1", on_percent=1.0, active=False)  # asks, its valve or relay never open
    await site.setup(settings=quick)
    site.link("z1")
    await site.advance(SETTLED_S + 2 * 600)
    assert NeverCall.NEVER_OPEN in site.view("z1").never
    issue = site.issue(ZONE_NEVER + "z1")
    assert issue.translation_key == "zone_never_open"
    assert dict(issue.translation_placeholders or {}) == {"zone": site.view("z1").title}
    assert issue.is_fixable is False
    site.fakes["z1"].is_device_active = True
    set_state(site.hass, "switch.test_heater_z1", "on")
    opening = ZoneParams().opening_s
    # G0: counted open from 180 s on, but the count is reset only once it has stayed open for
    # another 180 s: at 300 s the zone is open for 120 s and is still flagged
    await site.advance(opening + 2 * 60, step=60)
    assert NeverCall.NEVER_OPEN in site.view("z1").never
    assert ZONE_NEVER + "z1" in site.issues()
    await site.advance(NEVER_HOLD.clear_s - 2 * 60 - (opening + 2 * 60), step=60)
    assert site.view("z1").never == ()
    assert ZONE_NEVER + "z1" in site.issues()
    # (a) D-35, G0: the valve counts as open 180 s after VT reports it active, and the count is
    # reset only once it has stayed open for another 180 s, so the issue's clearing hold starts
    # two opening delays after the valve's report: one delay before it is over, it is still there
    await site.advance(2 * 60 + opening, step=60)
    assert ZONE_NEVER + "z1" in site.issues()
    await site.advance(2 * 60 + opening, step=60)
    assert ZONE_NEVER + "z1" not in site.issues()


async def test_a_zone_that_asks_but_is_never_open_clears_when_it_is_warm(
    site: IssueSite,
) -> None:
    """G0: a zone at its setpoint needs no repair: its shortfall known and under 0.2 K for the
    zone's ``persist_s`` resets the count, and the repair clears after its clear time."""
    quick = Settings(checks=replace(CheckParams(), never_s=600.0))
    site.healthy_vt()
    site.add_zone("z1", on_percent=1.0, active=False)  # asks, 1.5 K short, never open
    await site.setup(settings=quick)
    site.link("z1")
    await site.advance(SETTLED_S + 2 * 600)
    assert NeverCall.NEVER_OPEN in site.view("z1").never
    assert ZONE_NEVER + "z1" in site.issues()
    site.fakes["z1"].current_temperature = 21.0  # the setpoint: warm
    await site.advance(60, step=30)  # under persist_s (120 s): still flagged
    assert NeverCall.NEVER_OPEN in site.view("z1").never
    await site.advance(ZoneParams().persist_s + 2 * 30, step=30)
    assert site.view("z1").never == ()
    assert ZONE_NEVER + "z1" in site.issues()  # the clear time has not passed
    await site.advance(NEVER_HOLD.clear_s + 2 * 60, step=60)
    assert ZONE_NEVER + "z1" not in site.issues()


async def test_the_start_up_gate_that_never_opens_is_raised_naming_the_zone_and_clears(
    site: IssueSite,
) -> None:
    quick = Settings(zone=replace(ZoneParams(), settle_max_s=600.0))
    hold = quick.zone.settle_max_s + quick.house.start_delay_s + START_MARGIN_S
    site.healthy_vt()
    site.add_zone(
        "z1", vtherm_hvac_mode="off", hvac_off_reason="hvac_off_central_mode", active=False
    )
    set_state(site.hass, "switch.test_heater_z1", "unavailable")  # its opening is not known
    await site.setup(settings=quick)
    site.link("z1")
    await site.advance(hold - 2 * 60, step=60)
    assert site.snap.decision.reason is HouseReason.STARTING
    assert "start_waiting" not in site.issues()
    await site.advance(2 * 2 * 60, step=60)
    assert site.snap.decision.reason is HouseReason.STARTING
    issue = site.issue("start_waiting")
    assert issue.is_fixable is False
    assert dict(issue.translation_placeholders or {}) == {"zones": site.view("z1").title}
    set_state(site.hass, "switch.test_heater_z1", "off")  # known now
    await site.advance(SETTLED_S + 600, step=60)
    assert site.snap.decision.reason is not HouseReason.STARTING
    assert "start_waiting" not in site.issues()  # no clear time: it goes at once


async def test_stored_settings_replaced_by_defaults_are_a_repair_at_once_and_go_when_clean(
    site: IssueSite,
) -> None:
    site.healthy_vt()
    site.add_zone("z1", **NO_ASK)
    entry = await site.setup(options={"zone": "not a group", "house": []})
    issue = site.issue("settings_replaced")  # at once: no hold
    assert issue.is_fixable is False
    shown = (issue.translation_placeholders or {})["settings"]
    assert "zone" in shown
    assert "house" in shown
    # the options rewritten clean (the options flow's "Save and finish"): gone without a reload
    runtime = site.runtime
    site.hass.config_entries.async_update_entry(entry, options={"level": "simple", "alone": []})
    await site.advance(60)
    assert "settings_replaced" not in site.issues()
    assert site.runtime is runtime  # not reloaded


async def test_settings_replaced_is_raised_even_while_the_evaluation_fails(site: IssueSite) -> None:
    with evaluation_fails():
        await site.setup(options={"zone": "not a group"})
        assert site.runtime.failed is True
        assert "settings_replaced" in site.issues()
        assert "vt_missing" not in site.issues()


# --- a condition that is not known pauses its spell ----------------------------------------------


async def test_a_failing_evaluation_neither_raises_nor_clears_and_its_time_does_not_count(
    site: IssueSite,
) -> None:
    await site.setup()  # VT missing: vt_missing would be raised after its hold
    await site.advance(VT_HOLD.raise_s - 2 * 60, step=60)
    with evaluation_fails():
        await site.long(VT_HOLD.raise_s + VT_HOLD.clear_s)
        assert site.runtime.failed is True
        assert "vt_missing" not in site.issues()  # the failed time raised nothing
    # Known again: the first observation adds nothing, so the spell has had about two minutes
    # less than its hold still to go; had the failed stretch counted, it would be raised now.
    await site.advance(120, step=60)
    assert "vt_missing" not in site.issues()
    await site.advance(VT_HOLD.raise_s, step=60)  # the rest of the spell, and more
    assert "vt_missing" in site.issues()


async def test_a_raised_repair_stays_through_a_failing_evaluation_and_the_clear_time_starts_after(
    site: IssueSite,
) -> None:
    await site.setup()
    await site.advance(VT_HOLD.raise_s + 120)
    assert "vt_missing" in site.issues()
    site.vt()  # VT is back, but the plugin cannot tell while its check fails
    with evaluation_fails():
        await site.long(VT_HOLD.clear_s + 600)
        assert "vt_missing" in site.issues()
    await site.advance(VT_HOLD.clear_s - 2 * 60, step=60)
    assert "vt_missing" in site.issues()  # the failed stretch counted toward nothing
    await site.advance(2 * 2 * 60, step=60)
    assert "vt_missing" not in site.issues()


async def test_nothing_is_raised_from_a_runtime_that_never_had_a_snapshot(site: IssueSite) -> None:
    with evaluation_fails():
        await site.setup()
        assert site.runtime.snapshot is None
        await site.long(VT_HOLD.raise_s * 2)
    assert site.issues() == {}


# --- a repair fixed by its flow is not raised again until its condition cleared and held ----------


async def test_a_repair_deleted_by_its_fix_flow_is_not_created_again_while_its_hold_is_raised(
    site: IssueSite,
) -> None:
    await site.setup()  # VT missing
    await site.advance(VT_HOLD.raise_s + 120)
    ir.async_delete_issue(site.hass, DOMAIN, "vt_missing")
    site.events.clear()
    await site.long(VT_HOLD.raise_s)
    assert "vt_missing" not in site.issues()
    assert [event for event in site.events if event[0] == "create"] == []
    assert site.watcher.holds["vt_missing"].raised is True
    site.vt()  # the condition clears and holds ...
    await site.advance(VT_HOLD.clear_s + 120)
    assert site.watcher.holds["vt_missing"].raised is False
    site.hass.config.components.remove(VT_DOMAIN)  # ... and holds again
    await site.advance(VT_HOLD.raise_s - 2 * 60)
    assert "vt_missing" not in site.issues()
    await site.advance(2 * 2 * 60)
    assert "vt_missing" in site.issues()


# --- the lifetime --------------------------------------------------------------------------------


async def test_a_reload_keeps_the_repairs_shown_and_creates_nothing_again(site: IssueSite) -> None:
    entry = await site.setup()  # VT missing
    await site.advance(VT_HOLD.raise_s + 120)
    before = site.issue("vt_missing")
    site.events.clear()
    assert await site.hass.config_entries.async_reload(entry.entry_id)
    await site.hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    after = site.issue("vt_missing")
    assert after.created == before.created
    assert site.events == []  # not deleted, not created, not updated
    assert site.watcher.holds["vt_missing"].raised is True  # adopted
    await site.advance(120)
    assert "vt_missing" in site.issues()


async def test_a_repair_adopted_after_a_reload_clears_once_its_condition_has_held_false(
    site: IssueSite,
) -> None:
    entry = await site.setup()
    await site.advance(VT_HOLD.raise_s + 120)
    site.vt()
    assert await site.hass.config_entries.async_reload(entry.entry_id)
    await site.hass.async_block_till_done()
    assert "vt_missing" in site.issues()  # not cleared by the reload itself
    await site.advance(VT_HOLD.clear_s + 2 * 60, step=60)
    assert "vt_missing" not in site.issues()


async def test_disabling_the_plugin_removes_its_repairs_and_nothing_of_others(
    site: IssueSite,
) -> None:
    entry = await site.setup()
    await site.advance(VT_HOLD.raise_s + 120)
    other = MockConfigEntry(domain=DOMAIN, data={}, title="another")
    other.add_to_hass(site.hass)
    registry = ir.async_get(site.hass)
    ir.async_create_issue(
        site.hass,
        DOMAIN,
        "vt_missing_of_another_entry",
        config_entry_id=other.entry_id,
        is_fixable=False,
        severity=ir.IssueSeverity.WARNING,
        translation_key="vt_missing",
    )
    ir.async_create_issue(
        site.hass,
        "another_integration",
        "theirs",
        config_entry_id=entry.entry_id,
        is_fixable=False,
        severity=ir.IssueSeverity.WARNING,
        translation_key="x",
    )
    await site.hass.config_entries.async_set_disabled_by(entry.entry_id, ConfigEntryDisabler.USER)
    await site.hass.async_block_till_done()
    assert "vt_missing" not in site.issues()
    assert WATCHER_KEY not in site.hass.data
    assert registry.async_get_issue(DOMAIN, "vt_missing_of_another_entry") is not None
    assert registry.async_get_issue("another_integration", "theirs") is not None


async def test_enabling_again_raises_nothing_until_the_hold_has_passed_again(
    site: IssueSite,
) -> None:
    entry = await site.setup()
    await site.advance(VT_HOLD.raise_s + 120)
    await site.hass.config_entries.async_set_disabled_by(entry.entry_id, ConfigEntryDisabler.USER)
    await site.hass.config_entries.async_set_disabled_by(entry.entry_id, None)
    await site.hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    assert "vt_missing" not in site.issues()
    await site.advance(VT_HOLD.raise_s - 2 * 60)
    assert "vt_missing" not in site.issues()
    await site.advance(2 * 2 * 60)
    assert "vt_missing" in site.issues()


async def test_removing_the_plugin_leaves_no_repair(site: IssueSite) -> None:
    entry = await site.setup()
    await site.advance(VT_HOLD.raise_s + 120)
    assert site.issues()
    await site.hass.config_entries.async_remove(entry.entry_id)
    await site.hass.async_block_till_done()
    assert site.issues() == {}
    assert WATCHER_KEY not in site.hass.data


async def test_the_watcher_exists_while_loaded_and_is_gone_after_a_clean_unload(
    site: IssueSite,
) -> None:
    entry = await site.setup()
    watcher = site.watcher
    assert isinstance(watcher, IssueWatcher)
    assert await site.hass.config_entries.async_unload(entry.entry_id)
    assert WATCHER_KEY not in site.hass.data
    watcher.async_stop(forget=False)  # idempotent
    watcher.async_stop(forget=True)


async def test_a_platform_that_fails_to_unload_leaves_the_watcher_and_the_runtime_running(
    site: IssueSite,
) -> None:
    """E3-35: the watcher and the runtime stop only once the entities are really gone."""
    entry = await site.setup()
    await site.advance(VT_HOLD.raise_s + 120)
    watcher = site.watcher
    runtime = site.runtime
    with patch.object(ConfigEntries, "async_unload_platforms", return_value=False):
        assert await async_unload_entry(site.hass, entry) is False
    assert site.hass.data[WATCHER_KEY] is watcher
    assert runtime.stopped is False
    assert "vt_missing" in site.issues()
    site.vt()  # the watcher still listens: VT back clears the repair
    await site.advance(VT_HOLD.clear_s + 2 * 60, step=60)
    assert "vt_missing" not in site.issues()
    assert runtime.answer is not None


async def test_stopping_the_watcher_without_forgetting_leaves_the_repairs_and_stops_listening(
    site: IssueSite,
) -> None:
    await site.setup()
    await site.advance(VT_HOLD.raise_s + 120)
    watcher = site.watcher
    watcher.async_stop(forget=False)
    site.vt()
    await site.advance(VT_HOLD.clear_s + 5 * 60, step=60)
    assert "vt_missing" in site.issues()  # no one is listening any more
    watcher.async_stop(forget=False)  # twice is harmless
    watcher.async_stop(forget=True)
    assert "vt_missing" not in site.issues()
    assert dict(watcher.holds) == {}
    watcher.async_stop(forget=True)


async def test_forgetting_deletes_only_the_issues_of_the_domain_linked_to_the_entry(
    site: IssueSite,
) -> None:
    entry = await site.setup()
    await site.advance(VT_HOLD.raise_s + 120)
    other = MockConfigEntry(domain=DOMAIN, data={}, title="another")
    other.add_to_hass(site.hass)
    ir.async_create_issue(
        site.hass,
        DOMAIN,
        "belongs_to_another_entry",
        config_entry_id=other.entry_id,
        is_fixable=False,
        severity=ir.IssueSeverity.WARNING,
        translation_key="vt_missing",
    )
    ir.async_create_issue(
        site.hass,
        "another_integration",
        "theirs",
        config_entry_id=entry.entry_id,
        is_fixable=False,
        severity=ir.IssueSeverity.WARNING,
        translation_key="x",
    )
    site.watcher.async_stop(forget=True)
    assert "vt_missing" not in site.issues()
    assert "belongs_to_another_entry" in site.issues()
    assert ir.async_get(site.hass).async_get_issue("another_integration", "theirs") is not None


# --- adoption at start and zones that are gone ---------------------------------------------------


async def stale_zone_issue(site: IssueSite) -> Any:
    await healthy_house(site)
    site.make_stale("z1")
    await site.long(ZONE_HOLD.raise_s + 2 * LONG_STEP)
    assert ZONE_UNREADABLE + "z1" in site.issues()
    return site.entry


async def test_an_issue_whose_zone_vanished_between_two_runs_is_adopted_then_cleared(
    site: IssueSite,
) -> None:
    entry = await stale_zone_issue(site)
    assert await site.hass.config_entries.async_unload(entry.entry_id)
    assert ZONE_UNREADABLE + "z1" in site.issues()  # an unload keeps the repairs
    site.set_counted("z1", False)  # unticked in VT meanwhile
    assert await site.hass.config_entries.async_setup(entry.entry_id)
    await site.hass.async_block_till_done()
    assert ZONE_UNREADABLE + "z1" in site.issues()  # adopted, not cleared at once
    assert site.watcher.holds[ZONE_UNREADABLE + "z1"].raised is True
    site.link("z2")
    await site.advance(ZONE_HOLD.clear_s - 2 * 60, step=60)
    assert ZONE_UNREADABLE + "z1" in site.issues()
    await site.advance(2 * 2 * 60, step=60)
    assert ZONE_UNREADABLE + "z1" not in site.issues()
    assert ZONE_UNREADABLE + "z1" not in site.watcher.holds


async def test_an_adopted_zone_issue_is_kept_while_vt_is_not_loaded_and_cleared_when_vt_is_back(
    site: IssueSite,
) -> None:
    entry = await stale_zone_issue(site)
    assert await site.hass.config_entries.async_unload(entry.entry_id)
    site.set_counted("z1", False)
    site.hass.config.components.remove(VT_DOMAIN)
    assert await site.hass.config_entries.async_setup(entry.entry_id)
    await site.hass.async_block_till_done()
    await site.long(ZONE_HOLD.clear_s + 3 * LONG_STEP)
    assert ZONE_UNREADABLE + "z1" in site.issues()  # unknown while VT is missing
    site.vt()
    await site.advance(ZONE_HOLD.clear_s + 2 * 60, step=60)
    assert ZONE_UNREADABLE + "z1" not in site.issues()


async def test_an_adopted_issue_the_watcher_does_not_know_is_deleted_at_start(
    site: IssueSite,
) -> None:
    entry = await site.setup()
    assert await site.hass.config_entries.async_unload(entry.entry_id)
    for issue_id in ("nothing_of_ours", "zone_unknown_kind_z1", "zone_rogue", ""):
        if not issue_id:
            continue
        ir.async_create_issue(
            site.hass,
            DOMAIN,
            issue_id,
            config_entry_id=entry.entry_id,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key="vt_missing",
        )
    assert await site.hass.config_entries.async_setup(entry.entry_id)
    await site.hass.async_block_till_done()
    assert site.issues() == {}


async def test_an_adopted_house_issue_is_kept_and_followed(site: IssueSite) -> None:
    entry = await site.setup()
    await site.advance(VT_HOLD.raise_s + 120)
    assert await site.hass.config_entries.async_unload(entry.entry_id)
    assert await site.hass.config_entries.async_setup(entry.entry_id)
    await site.hass.async_block_till_done()
    assert "vt_missing" in site.issues()
    assert site.watcher.holds["vt_missing"].raised is True


# --- a zone that keeps asking across a reload (E3-22) --------------------------------------------


KEEPING = {"run_s": 36000.0, "asked_s": 32400.0, "no_rule_s": 0.0, "unopened_s": 0.0}
"""A zone that has run 10 hours and asked for nine tenths of that."""


def quick_checks() -> Settings:
    return Settings(checks=replace(CheckParams(), rogue_min_run_s=100.0, rogue_hold_s=60.0))


async def rogue_house(site: IssueSite, hass_storage: dict[str, Any]) -> IssueSite:
    """z1 asking and open with stored totals over the share: flagged, and the repair raised."""
    hass_storage[STORE_KEY] = {
        "version": STORE_VERSION,
        "minor_version": 1,
        "key": STORE_KEY,
        "data": {"zones": {"z1": dict(KEEPING)}},
    }
    site.healthy_vt()
    site.add_zone("z1", on_percent=1.0)
    site.add_zone("z2", **NO_ASK)
    await site.setup(settings=quick_checks())
    site.link("z1")
    site.link("z2")
    await site.advance(SETTLED_S + 120)
    assert site.view("z1").rogue is True
    assert ZONE_ROGUE + "z1" in site.issues()
    return site


async def test_a_reload_keeps_the_rogue_repair_and_a_users_ignore_before_the_core_flags_again(
    site: IssueSite, hass_storage: dict[str, Any]
) -> None:
    await rogue_house(site, hass_storage)
    issue_id = ZONE_ROGUE + "z1"
    created = site.issue(issue_id).created
    site.ignore(issue_id)
    assert site.issue(issue_id).dismissed_version is not None
    entry = site.entry
    assert entry is not None
    site.events.clear()
    assert await site.hass.config_entries.async_reload(entry.entry_id)
    await site.hass.async_block_till_done()
    site.link("z1")
    site.link("z2")
    await site.advance(30)
    # the new core has not re-held its flag: unknown, so the repair is neither cleared ...
    assert site.view("z1").rogue is False
    assert issue_id in site.issues()
    assert site.issue(issue_id).dismissed_version is not None
    assert [event for event in site.events if event[1] == issue_id] == []
    await site.advance(quick_checks().checks.rogue_hold_s + 2 * 60, step=30)
    # ... nor created again once the core flags it
    assert site.view("z1").rogue is True
    assert site.issue(issue_id).created == created
    assert site.issue(issue_id).dismissed_version is not None
    assert [event for event in site.events if event[1] == issue_id] == []


async def test_a_repair_deleted_by_the_reset_flow_is_not_raised_again_while_the_zone_is_flagged(
    site: IssueSite, hass_storage: dict[str, Any]
) -> None:
    await rogue_house(site, hass_storage)
    ir.async_delete_issue(site.hass, DOMAIN, ZONE_ROGUE + "z1")
    site.events.clear()
    await site.advance(10 * 30)
    assert ZONE_ROGUE + "z1" not in site.issues()
    assert [event for event in site.events if event[0] == "create"] == []
    assert site.watcher.holds[ZONE_ROGUE + "z1"].raised is True


async def test_a_rogue_repair_clears_after_its_clear_time_once_the_zone_is_fixed(
    site: IssueSite, hass_storage: dict[str, Any]
) -> None:
    await rogue_house(site, hass_storage)
    assert site.runtime.reset_rogue("z1") is True  # what the fix flow does
    fake = site.fakes["z1"]
    fake.on_percent = 0.0
    fake.is_device_active = False
    fake.current_temperature = 21.0
    await site.advance(30)
    assert site.view("z1").rogue is False
    assert ZONE_ROGUE + "z1" in site.issues()
    await site.long(ROGUE_HOLD.clear_s - 2 * LONG_STEP)
    assert ZONE_ROGUE + "z1" in site.issues()
    await site.long(4 * LONG_STEP)
    assert ZONE_ROGUE + "z1" not in site.issues()


# --- a failing update never reaches the runtime; nothing is written to VT ------------------------


async def test_an_update_that_raises_is_logged_once_and_the_runtime_goes_on(
    site: IssueSite, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG, logger=LOGGER)
    await site.setup()
    answer = site.runtime.answer
    with patch.object(ir, "async_create_issue", side_effect=RuntimeError("registry broken")):
        await site.advance(VT_HOLD.raise_s + 10 * 60, step=60)
        warned = [
            r
            for r in caplog.records
            if r.levelno == logging.WARNING
            and r.name.startswith(LOGGER)
            and "repairs could not be updated" in r.getMessage()
        ]
        assert len(warned) == 1
        assert site.runtime.failed is False
        assert site.runtime.answer == answer
        assert "vt_missing" not in site.issues()
    at = site.snap.at
    await site.advance(5 * 60, step=60)
    assert site.snap.at > at  # the runtime kept evaluating
    assert "vt_missing" in site.issues()  # the next update succeeded
    # one more failure after a success is logged again, once
    caplog.clear()
    site.vt()
    with patch.object(ir, "async_delete_issue", side_effect=RuntimeError("registry broken")):
        await site.advance(VT_HOLD.clear_s + 10 * 60, step=60)
        warned = [
            r
            for r in caplog.records
            if r.levelno == logging.WARNING
            and r.name.startswith(LOGGER)
            and "repairs could not be updated" in r.getMessage()
        ]
        assert len(warned) == 1
    assert site.runtime.failed is False


async def test_an_update_called_by_hand_never_raises(site: IssueSite) -> None:
    await site.setup()
    with patch.object(ir, "async_get", side_effect=RuntimeError("no registry")):
        site.watcher.update()
    site.watcher.update()


async def test_the_repairs_write_nothing_to_vt(site: IssueSite) -> None:
    await healthy_house(site)
    site.make_stale("z1")
    calls: list[Event] = []

    @callback
    def record(event: Event) -> None:
        calls.append(event)

    site.hass.bus.async_listen(EVENT_CALL_SERVICE, record)
    vt_before = {
        entry.entry_id: (dict(entry.data), dict(entry.options))
        for entry in site.hass.config_entries.async_entries(VT_DOMAIN)
    }
    watched = ("climate.", "binary_sensor.test_", "switch.", "number.", "select.")
    states = {
        state.entity_id: (state.state, dict(state.attributes))
        for state in site.hass.states.async_all()
        if state.entity_id.startswith(watched)
    }
    assert states
    await site.long(ZONE_HOLD.raise_s + 2 * LONG_STEP)
    assert ZONE_UNREADABLE + "z1" in site.issues()
    assert calls == []
    assert vt_before == {
        entry.entry_id: (dict(entry.data), dict(entry.options))
        for entry in site.hass.config_entries.async_entries(VT_DOMAIN)
    }
    for entity_id, (state, attributes) in states.items():
        now = site.hass.states.get(entity_id)
        assert now is not None
        assert (now.state, dict(now.attributes)) == (state, attributes), entity_id


async def test_no_repair_of_the_plugin_names_an_entity_id(site: IssueSite) -> None:
    site.vt()
    site.orphan_boiler()
    add_threshold(site.hass, "count", "0")
    add_threshold(site.hass, "power", "0")
    site.add_zone("z1", on_percent=1.0)
    await site.setup(options={"zone": "x"})
    site.link("z1")
    await site.advance(SETTLED_S)
    site.make_stale("z1")
    await site.long(ZONE_HOLD.raise_s + 2 * LONG_STEP)
    issues = site.issues()
    assert {
        "boiler_missing",
        "thresholds_zero",
        "settings_replaced",
        ZONE_UNREADABLE + "z1",
    } <= set(issues)
    for issue in issues.values():
        assert entity_ids_in(issue) == [], issue.issue_id
        assert BOILER not in json.dumps([issue.translation_placeholders, issue.data], default=str)


async def test_the_watchers_holds_are_the_issue_ids_it_tracks(site: IssueSite) -> None:
    await healthy_house(site)
    holds = dict(site.watcher.holds)
    known = HOUSE_IDS | {
        prefix + uid for uid in ("z1", "z2") for prefix in (ZONE_UNREADABLE, ZONE_ROGUE, ZONE_NEVER)
    }
    assert set(holds) <= known  # only ids of the plan's kinds, none invented
    assert all(hold.raised is False for hold in holds.values())  # a healthy house
    assert site.snap.decision.zones[0].role is Role.COUNTED
    assert site.snap.central.boiler_source is BoilerSource.FOUND


# --- boiler_missing also covers a pick that is not really there (E3b follow-up) -------------------
#
# A stored pick whose entity later has no state, or only Home Assistant's "restored" placeholder,
# reads nothing: the repair is raised again after its hold and its flow replaces the pick. VT's own
# sensor, once really there, wins (no repair). Nothing is decided while VT is not loaded.


async def test_a_pick_without_a_state_or_with_a_placeholder_is_missing_in_the_table(
    base: tuple[Snapshot, Settings],
) -> None:
    snapshot, settings = base
    for changes in (
        {"boiler": BoilerState.MISSING},
        {"boiler": BoilerState.UNAVAILABLE, "boiler_restored": True},
        {"boiler": BoilerState.OFF, "boiler_restored": True},
        {"boiler": BoilerState.ON, "boiler_restored": True},
    ):
        picked = with_central(snapshot, boiler_source=BoilerSource.PICKED, **changes)
        cond = conds(picked, settings)["boiler_missing"]
        assert cond.value is True, changes
        assert cond.key is IssueKey.BOILER_MISSING
        assert cond.hold == VT_HOLD
        assert dict(cond.data or {}) == {"entry_id": ENTRY_ID}


async def test_a_pick_that_is_really_there_is_not_missing_in_the_table(
    base: tuple[Snapshot, Settings],
) -> None:
    snapshot, settings = base
    for state in (BoilerState.ON, BoilerState.OFF, BoilerState.UNAVAILABLE, BoilerState.UNKNOWN):
        picked = with_central(snapshot, boiler_source=BoilerSource.PICKED, boiler=state)
        assert conds(picked, settings)["boiler_missing"].value is False, state


async def test_vts_own_sensor_there_wins_over_a_placeholder_flag_in_the_table(
    base: tuple[Snapshot, Settings],
) -> None:
    snapshot, settings = base
    found = with_central(snapshot, boiler_source=BoilerSource.FOUND, boiler_restored=True)
    assert conds(found, settings)["boiler_missing"].value is False


async def test_an_unusable_pick_waits_while_vt_is_not_loaded_in_the_table(
    base: tuple[Snapshot, Settings],
) -> None:
    snapshot, settings = base
    for changes in ({"boiler": BoilerState.MISSING}, {"boiler_restored": True}):
        waiting = with_central(
            snapshot, vt_loaded=False, boiler_source=BoilerSource.PICKED, **changes
        )
        assert conds(waiting, settings)["boiler_missing"].value is None, changes


async def pick_house(site: IssueSite) -> IssueSite:
    """VT's sensor an orphan, a pick stored (through the options) and really there."""
    site.vt()
    site.orphan_boiler()
    set_state(site.hass, PICKED, "off")
    site.add_zone("z1", **NO_ASK)
    await site.setup(options={"boiler_entity_id": PICKED})
    site.link("z1")
    await site.advance(VT_HOLD.raise_s + 120)
    assert site.snap.central.boiler_source is BoilerSource.PICKED
    assert "boiler_missing" not in site.issues()
    return site


@pytest.mark.parametrize("loss", ["removed", "restored"])
async def test_a_stored_pick_that_is_lost_brings_the_repair_back_after_its_hold(
    site: IssueSite, loss: str
) -> None:
    await pick_house(site)
    if loss == "removed":
        site.hass.states.async_remove(PICKED)
    else:
        set_state(site.hass, PICKED, "unavailable", restored=True)
    await site.advance(VT_HOLD.raise_s - 2 * 60, step=60)
    assert "boiler_missing" not in site.issues()  # held, not yet raised
    await site.advance(2 * 2 * 60, step=60)
    issue = site.issue("boiler_missing")
    assert issue.is_fixable is True
    assert dict(issue.data or {}) == {"entry_id": site.entry.entry_id}  # type: ignore[union-attr]
    assert not entity_ids_in(issue)


async def test_the_repair_of_a_lost_pick_clears_when_the_pick_is_there_again(
    site: IssueSite,
) -> None:
    await pick_house(site)
    site.hass.states.async_remove(PICKED)
    await site.advance(VT_HOLD.raise_s + 120)
    assert "boiler_missing" in site.issues()
    set_state(site.hass, PICKED, "off")  # really there again
    await site.advance(VT_HOLD.clear_s - 2 * 60, step=60)
    assert "boiler_missing" in site.issues()
    await site.advance(2 * 2 * 60, step=60)
    assert "boiler_missing" not in site.issues()


async def test_a_pick_lost_for_less_than_the_hold_raises_nothing(site: IssueSite) -> None:
    await pick_house(site)
    set_state(site.hass, PICKED, "unavailable", restored=True)
    await site.advance(VT_HOLD.raise_s - 2 * 60, step=60)
    set_state(site.hass, PICKED, "on")
    await site.advance(VT_HOLD.raise_s + VT_HOLD.clear_s, step=60)
    assert "boiler_missing" not in site.issues()


@pytest.mark.parametrize("loss", ["removed", "restored"])
async def test_vts_own_sensor_really_there_means_no_repair_whatever_the_pick(
    site: IssueSite, loss: str
) -> None:
    await pick_house(site)
    set_state(site.hass, BOILER, "off", is_central_boiler_configured=True)  # VT provides it
    if loss == "removed":
        site.hass.states.async_remove(PICKED)
    else:
        set_state(site.hass, PICKED, "unavailable", restored=True)
    await site.advance(VT_HOLD.raise_s + VT_HOLD.clear_s + 120, step=60)
    assert site.snap.central.boiler_source is BoilerSource.FOUND
    assert "boiler_missing" not in site.issues()


async def test_a_lost_pick_raises_nothing_while_vt_is_not_loaded(site: IssueSite) -> None:
    await pick_house(site)
    site.hass.config.components.remove(VT_DOMAIN)
    site.hass.states.async_remove(PICKED)
    await site.advance(VT_HOLD.raise_s + 120, step=60)
    assert "boiler_missing" not in site.issues()
    assert "vt_missing" in site.issues()  # the one repair that says why


# --- start-up and VT reloads: a short blind spell is not a repair ---------------------------------


async def quiet_house(site: IssueSite, *, boiler_restored_at_start: bool = False) -> IssueSite:
    site.healthy_vt()
    site.add_zone("z1", on_percent=1.0)
    site.add_zone("z2", **NO_ASK)
    if boiler_restored_at_start:
        set_state(site.hass, BOILER, "unavailable", restored=True)  # VT not up yet
    await site.setup()
    site.link("z1")
    site.link("z2")
    return site


def real_boiler(site: IssueSite) -> None:
    set_state(site.hass, BOILER, "off", is_central_boiler_configured=True)


@pytest.mark.parametrize("blind", [60.0, VT_HOLD.raise_s / 2, VT_HOLD.raise_s - 2 * 60])
async def test_a_boiler_sensor_restored_at_start_and_really_there_before_the_hold_raises_nothing(
    site: IssueSite, blind: float
) -> None:
    await quiet_house(site, boiler_restored_at_start=True)
    await site.advance(blind, step=60)
    assert site.snap.central.boiler_source is BoilerSource.MISSING
    real_boiler(site)
    await site.advance(VT_HOLD.raise_s + VT_HOLD.clear_s + ZONE_HOLD.raise_s, step=300)
    assert site.snap.central.boiler_source is BoilerSource.FOUND
    assert "boiler_missing" not in site.issues()
    assert site.issues() == {}


@pytest.mark.parametrize("glitch", ["removed", "restored", "unregistered", "vt_not_loaded"])
async def test_a_vt_reload_with_its_sensor_briefly_gone_raises_nothing(
    site: IssueSite, glitch: str
) -> None:
    await quiet_house(site)
    await site.advance(SETTLED_S)
    assert site.issues() == {}
    if glitch == "removed":
        site.hass.states.async_remove(BOILER)
    elif glitch == "restored":
        set_state(site.hass, BOILER, "unavailable", restored=True)
    elif glitch == "unregistered":
        er.async_get(site.hass).async_remove(BOILER)
        site.hass.states.async_remove(BOILER)
    else:
        site.hass.config.components.remove(VT_DOMAIN)
        site.hass.states.async_remove(BOILER)
    await site.advance(VT_HOLD.raise_s - 2 * 60, step=60)
    assert "boiler_missing" not in site.issues()
    if glitch == "unregistered":
        site.add_boiler("off")
    if glitch == "vt_not_loaded":
        site.hass.config.components.add(VT_DOMAIN)
    real_boiler(site)
    await site.advance(VT_HOLD.raise_s + VT_HOLD.clear_s + ZONE_HOLD.raise_s, step=300)
    assert site.snap.central.boiler_source is BoilerSource.FOUND
    assert site.issues() == {}


# --- a jump of the clock is not time held (E3b follow-up; core/persist.py's gap rule) ------------


async def test_a_clock_jump_of_hours_does_not_raise_a_pending_boiler_repair(
    site: IssueSite,
) -> None:
    await quiet_house(site, boiler_restored_at_start=True)
    await site.advance(300, step=60)  # pending, far from the hold
    await site.advance(5 * 3600, step=5 * 3600)  # the clock jumps (a suspended machine)
    assert "boiler_missing" not in site.issues()
    real_boiler(site)  # VT's sensor is really there when the plugin looks again
    await site.advance(VT_HOLD.raise_s + VT_HOLD.clear_s, step=60)
    assert "boiler_missing" not in site.issues()


async def test_after_a_clock_jump_the_pending_time_before_it_still_counts(
    site: IssueSite,
) -> None:
    await quiet_house(site, boiler_restored_at_start=True)
    await site.advance(300, step=60)
    await site.advance(5 * 3600, step=5 * 3600)
    assert "boiler_missing" not in site.issues()
    await site.advance(VT_HOLD.raise_s - 300 - 2 * 60, step=60)
    assert "boiler_missing" not in site.issues()
    await site.advance(2 * 2 * 60, step=60)
    assert "boiler_missing" in site.issues()  # 300 s before the jump, the rest after it


async def test_a_clock_jump_does_not_clear_a_raised_repair_either(site: IssueSite) -> None:
    await quiet_house(site, boiler_restored_at_start=True)
    await site.advance(VT_HOLD.raise_s + 120, step=60)
    assert "boiler_missing" in site.issues()
    real_boiler(site)
    await site.advance(VT_HOLD.clear_s - 2 * 60, step=60)
    await site.advance(5 * 3600, step=5 * 3600)
    assert "boiler_missing" in site.issues()  # the jump is not time without the condition
    await site.advance(VT_HOLD.clear_s, step=60)
    assert "boiler_missing" not in site.issues()
