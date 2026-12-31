"""The repairs the plugin raises: what each condition is, and how a repair is held and cleared.

Written from plan-0.1 item E3 (§5, §6.8, §8.8, E3-8, E3-9, E3-10, E3-22, E3-27, E3-29, E3-34,
E3-35) and the control plan (item G, §7.6), not from the code. The first part judges
``conditions`` on snapshots (one real snapshot of a small house, changed with
``dataclasses.replace`` one field at a time) and on views of VT's control built by hand; the second
sets the plugin up through Home Assistant with VT's side as fakes (``tests/vt_fakes.py``: the real
``VThermAPI`` with a central boiler that asks the registered decider) and watches Home Assistant's
issue registry as the user would see it: Settings → Repairs.

What is checked: a repair is raised only once its condition has held for its time and cleared once
it has been false for its time; a condition that is not known (VT not readable, an evaluation that
failed, VT's control not readable) neither raises nor clears and its time counts toward neither;
the repairs of zones wait while VT is missing or does not accept the plugin; the repairs about VT's
control (it cannot ask, another plugin holds the place, the boiler left on, the central boiler does
not work with the plugin) stand on the runtime's view of control alone; a reload keeps the repairs
shown (and a user's "ignore"), disabling the plugin removes them; the repairs of the older build
that are gone are deleted at the start; nothing in an issue names an entity id, and none of it is
stored with a zone's title. Times are read from the module's constants (drafts until the owner's
test session) and, once, compared with the plan's.
"""

from __future__ import annotations

import json
import logging
import math
import re
from collections.abc import AsyncIterator, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import replace
from datetime import timedelta
from typing import Any
from unittest.mock import PropertyMock, patch

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntries, ConfigEntryDisabler, ConfigEntryState
from homeassistant.const import EVENT_CALL_SERVICE
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import issue_registry as ir
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from custom_components.vtherm_zone_boiler_demand import async_unload_entry
from custom_components.vtherm_zone_boiler_demand import options as options_module
from custom_components.vtherm_zone_boiler_demand import runtime as runtime_module
from custom_components.vtherm_zone_boiler_demand.const import DOMAIN, VT_REQUIRED
from custom_components.vtherm_zone_boiler_demand.core.held_off import Signal
from custom_components.vtherm_zone_boiler_demand.core.house import Outcome, Role
from custom_components.vtherm_zone_boiler_demand.core.never import NeverCall
from custom_components.vtherm_zone_boiler_demand.core.params import (
    LEAST_POWER_W,
    NO_SAFETY_DELAY_S,
    CheckParams,
    HeldOffParams,
    Way,
    ZoneParams,
)
from custom_components.vtherm_zone_boiler_demand.core.persist import Hold, hold_errors
from custom_components.vtherm_zone_boiler_demand.core.reading import Problem
from custom_components.vtherm_zone_boiler_demand.issues import (
    AT_ONCE,
    COLD_HOLD,
    CONTROL_HOLD,
    DECIDER_MAX,
    FIXABLE,
    HOUSE_KEYS,
    LEFT_ON_HOLD,
    NEVER_HOLD,
    RENEWED,
    ROGUE_HOLD,
    VERY_COLD_K,
    VT_HOLD,
    WATCHER_KEY,
    ZONE_COLD,
    ZONE_HOLD,
    ZONE_NEVER,
    ZONE_NO_PERCENT,
    ZONE_ROGUE,
    ZONE_UNREADABLE,
    Condition,
    IssueKey,
    IssueWatcher,
    conditions,
)
from custom_components.vtherm_zone_boiler_demand.runtime import (
    STORE_KEY,
    STORE_VERSION,
    ControlState,
    ControlView,
    Settings,
    Snapshot,
    ZbdRuntime,
    ZoneSettings,
    ZoneView,
)
from custom_components.vtherm_zone_boiler_demand.vt_boundary import DeciderStatus, VtAsk
from custom_components.vtherm_zone_boiler_demand.zones import Registration, ZoneLinkFactory
from tests.vt_fakes import (
    ABSENT,
    DELAY_KEY,
    THRESHOLD_ENTITIES,
    VT_DOMAIN,
    BareApi,
    DeciderApi,
    FakeRuntime,
    OtherDecider,
    RecordingApi,
    add_threshold,
    add_vt_entry,
    central_infos,
    climate_entity,
    decider_api,
    reset_vtherm_api_class,
    set_state,
    store_api,
)

LOGGER = "custom_components.vtherm_zone_boiler_demand"
ENTRY_ID = "entry-for-the-conditions"
TITLE = "Zone Boiler Demand"
"""The entry's title, hence the device's name."""
NO_ASK = {"on_percent": 0.0, "active": False, "current_temperature": 21.0}
"""A zone that asks nothing: no demand, warm, its valve shut."""
SETTLED_S = 120
"""A few evaluations: there is no start-up gate to wait out."""
HOUSE_IDS = {
    "vt_missing",
    "control_unsupported",
    "control_taken",
    "boiler_left_on",
    "boiler_not_configured",
    "thresholds_zero",
    "no_zones",
    "safety_delay_missing",
    "way_missing",
    "power_missing",
    "power_needed",
    "power_threshold_missing",
    "power_threshold_high",
    "no_valve_time",
    "opening_unknown",
    "all_silent",
    "settings_replaced",
    "held_off_unreadable",
}
ZONE_PREFIXES = (ZONE_UNREADABLE, ZONE_ROGUE, ZONE_NEVER, ZONE_NO_PERCENT, ZONE_COLD)
GONE_IDS = {"boiler_missing", "start_waiting", "vt_unsupported", "delays_add_up"}
"""The older build's repairs that are no longer raised."""
CONTROL_IDS = {"control_unsupported", "control_taken", "boiler_left_on", "boiler_not_configured"}
"""The repairs that stand on the runtime's view of VT's control."""
LONG_STEP = 300
"""A step for the long advances (a repair's hold is minutes or an hour): one evaluation per step."""
ENTITY_ID = re.compile(r"\b[a-z_]+\.[a-z0-9_]+\b")
VALVE_S = 60.0
"""VT's activation delay in the houses here: without one the plugin tells of it."""
POWER_W = 1000.0
"""Each zone's power in VT: without one the plugin tells of it."""
UNIT_KEY = "power_unit"
TYPE_KEY = "thermostat_type"
ASKED = VtAsk(thresholds=True, boiler_on=False, answer=True, at=0.0)


@pytest.fixture(autouse=True)
def _fresh_vt_api_class() -> Any:
    reset_vtherm_api_class()
    yield
    reset_vtherm_api_class()


# --- the names are the plan's ---------------------------------------------------------------------


def test_the_twenty_eight_keys_are_the_plans() -> None:
    assert {key.value for key in IssueKey} == {
        "vt_missing",
        "control_unsupported",
        "control_taken",
        "boiler_left_on",
        "boiler_not_configured",
        "thresholds_zero",
        "no_zones",
        "safety_delay_missing",
        "way_missing",
        "power_missing",
        "power_needed",
        "power_threshold_missing",
        "power_threshold_high",
        "no_valve_time",
        "opening_unknown",
        "all_silent",
        "settings_replaced",
        "zone_unlinked",
        "zone_not_ready",
        "zone_stale",
        "zone_safety",
        "zone_rogue",
        "zone_never_open",
        "zone_no_rule",
        "zone_no_percent",
        "zone_cold",
        "held_off_unreadable",
        "zone_cold_held_off",
    }
    assert len(IssueKey) == 28
    assert [key.value for key in HOUSE_KEYS][-2:] == ["held_off_unreadable", "settings_replaced"]
    assert {key.value for key in HOUSE_KEYS} == HOUSE_IDS
    assert isinstance(IssueKey.VT_MISSING, str)
    assert not GONE_IDS & {key.value for key in IssueKey}


def test_the_repairs_whose_text_is_renewed() -> None:
    assert {key.value for key in RENEWED} == {
        "safety_delay_missing",
        "way_missing",
        "power_missing",
        "power_needed",
        "power_threshold_missing",
        "power_threshold_high",
    }


def test_only_the_thresholds_and_the_rogue_reset_are_fixable() -> None:
    assert frozenset({IssueKey.THRESHOLDS_ZERO, IssueKey.ZONE_ROGUE}) == FIXABLE


def test_the_zone_issue_ids_are_a_prefix_and_the_vt_entry_id() -> None:
    assert ZONE_UNREADABLE == "zone_unreadable_"
    assert ZONE_ROGUE == "zone_rogue_"
    assert ZONE_NEVER == "zone_never_"
    assert ZONE_NO_PERCENT == "zone_no_percent_"
    assert ZONE_COLD == "zone_cold_"


def test_the_holds_are_valid_and_ordered_as_the_plan_says() -> None:
    for hold in (VT_HOLD, CONTROL_HOLD, LEFT_ON_HOLD, ZONE_HOLD, ROGUE_HOLD, NEVER_HOLD, AT_ONCE):
        assert hold_errors(hold) == []
    assert ZONE_HOLD.raise_s > VT_HOLD.raise_s  # a zone's own staleness has waited already
    assert ROGUE_HOLD.raise_s == 0.0  # the core holds G36's hour before it flags
    assert NEVER_HOLD.raise_s == 0.0  # the core holds its own time before it flags
    assert ROGUE_HOLD.clear_s > 0.0
    assert NEVER_HOLD.clear_s > 0.0
    assert AT_ONCE == Hold(0.0, 0.0)
    assert hold_errors(COLD_HOLD) == []
    assert COLD_HOLD == Hold(3600.0, 0.0)  # an hour; one burn that serves the zone clears it
    assert VERY_COLD_K == 2.0
    assert LEAST_POWER_W == 20.0


def test_the_control_holds_are_the_plans() -> None:
    """The plan's table (§7.6): the times are drafts, but these are the ones it names."""
    assert CONTROL_HOLD == Hold(0.0, 300.0)  # control_unsupported (UNSUPPORTED), control_taken
    assert LEFT_ON_HOLD == Hold(300.0, 0.0)  # boiler_left_on
    assert DECIDER_MAX == 100


def test_the_watchers_key_is_the_domains() -> None:
    assert str(WATCHER_KEY) == f"{DOMAIN}_issues"


def test_a_condition_has_empty_placeholders_and_no_data_by_default() -> None:
    condition = Condition("x", IssueKey.VT_MISSING, None, VT_HOLD)
    assert dict(condition.placeholders) == {}
    assert condition.data is None
    with pytest.raises(AttributeError):
        condition.value = True  # type: ignore[misc]


# --- the harness ----------------------------------------------------------------------------------


STALE_AGE = timedelta(days=1)
"""How old a zone's last temperature is made when it goes silent."""


class IssueSite:
    """VT's side as fakes — the real ``VThermAPI`` whose central boiler asks the registered decider,
    zones with their entries and runtimes — and the plugin's entry, set up through Home Assistant.
    The settings (when given) stay patched for the whole test, so a reload of the entry keeps
    them."""

    def __init__(self, hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
        self.hass = hass
        self.freezer = freezer
        self.api: Any = None
        """VT's API: None until ``vt`` makes the one with the decider's side; a test may put
        another there first (``BareApi()``, a ``RecordingApi``)."""
        self.fakes: dict[str, FakeRuntime] = {}
        self.vt_entries: dict[str, MockConfigEntry] = {}
        self.entry: MockConfigEntry | None = None
        self.silent: set[str] = set()
        """The zones whose temperature sensor reports no more."""
        self.commands: dict[str, Any] = central_infos()
        self.way: Way | None = Way.TEMPERATURE
        """The way of calling chosen for every zone the options say nothing of; None: nobody has
        chosen one."""
        self.valve_s: Any = VALVE_S
        """VT's activation delay: in every zone's settings, and what VT's boiler waits."""
        self._patch: Any = None
        self.events: list[tuple[str, str]] = []
        hass.bus.async_listen(ir.EVENT_REPAIRS_ISSUE_REGISTRY_UPDATED, self._registry_event)

    # VT's side

    def vt(self) -> None:
        """VT is loaded and has stored its API (with the decider's side, unless a test chose
        another)."""
        if self.api is None:
            self.api = decider_api(self.hass)
        else:
            store_api(self.hass, self.api)
        if hasattr(self.api, "boiler"):
            self.boiler.activation_delay_s = self.valve_s

    @property
    def boiler(self) -> Any:
        assert self.api is not None
        return self.api.boiler

    def set_commands(
        self, activate: Any = "script.test_on", deactivate: Any = "script.test_off"
    ) -> None:
        """What VT's central boiler has for its two commands (``None``: none), in the thermostats'
        merged settings and in the fake boiler."""
        self.commands = central_infos(activate=activate, deactivate=deactivate)
        for fake in self.fakes.values():
            fake.entry_infos = {**fake.entry_infos, **self.commands}
        if self.api is not None and hasattr(self.api, "boiler"):
            self.boiler.has_activate = bool(activate)
            self.boiler.has_deactivate = bool(deactivate)

    def add_zone(
        self,
        uid: str,
        *,
        counted: bool = True,
        title: str | None = None,
        on_percent: float = 1.0,
        active: bool | None = True,
        data: Mapping[str, Any] | None = None,
        **values: Any,
    ) -> FakeRuntime:
        name = f"Zone {uid}" if title is None else title
        given = {"device_power": POWER_W, TYPE_KEY: "thermostat_over_switch", **(data or {})}
        entry = add_vt_entry(self.hass, uid, counted=counted, title=name or "x", data=given)
        if name == "":
            self.hass.config_entries.async_update_entry(entry, title="")
        self.vt_entries[uid] = entry
        values.setdefault("current_temperature", 19.5)
        fake = FakeRuntime(
            self.hass,
            unique_id=uid,
            entity_id=climate_entity(uid),
            entry_infos={**self.commands, "safety_delay_min": 60, DELAY_KEY: self.valve_s},
            on_percent=on_percent,
            is_device_active=active,
            last_temperature_measure=dt_util.utcnow(),
            **values,
        )
        self.fakes[uid] = fake
        set_state(self.hass, climate_entity(uid), "heat")
        return fake

    def link(self, uid: str) -> Any:
        """VT makes the thermostat's link through the factory the plugin registered."""
        return ZoneLinkFactory(self.hass).create(self.fakes[uid])

    def set_valve_time(self, value: Any) -> None:
        """VT's activation delay (``ABSENT``: its field not set)."""
        self.valve_s = 0.0 if value is ABSENT else value
        for fake in self.fakes.values():
            infos = {k: v for k, v in fake.entry_infos.items() if k != DELAY_KEY}
            if value is not ABSENT:
                infos[DELAY_KEY] = value
            fake.entry_infos = infos
        if hasattr(self.api, "boiler"):
            self.boiler.activation_delay_s = self.valve_s

    def set_data(self, uid: str, **changes: Any) -> None:
        """Change what VT's entry of the thermostat holds."""
        entry = self.vt_entries[uid]
        self.hass.config_entries.async_update_entry(entry, data={**entry.data, **changes})

    def ways(self) -> dict[str, Way]:
        """The way chosen for each zone of the tests, those added later included."""
        if self.way is None:
            return {}
        return dict.fromkeys(["z1", "z2", "z3", "z4", *self.fakes], self.way)

    def set_counted(self, uid: str, counted: bool) -> None:
        entry = self.vt_entries[uid]
        data = {**entry.data, "used_by_controls_central_boiler": counted}
        self.hass.config_entries.async_update_entry(entry, data=data)

    # the plugin's side

    async def setup(self, options: Any = None, *, settings: Settings | None = None) -> Any:
        ways = self.ways()
        given = dict(options or {})
        zones = given.get("zones", {})
        if ways and isinstance(zones, dict):
            records = {uid: {"way": way.value} for uid, way in ways.items()}
            given["zones"] = {**records, **zones}
        options = given
        if settings is not None and self._patch is None:
            chosen = {uid: ZoneSettings(way=way) for uid, way in ways.items()}
            settings = replace(settings, zones={**chosen, **settings.zones})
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

    @property
    def runtime(self) -> ZbdRuntime:
        assert self.entry is not None
        runtime = self.entry.runtime_data
        assert isinstance(runtime, ZbdRuntime)
        return runtime

    @property
    def snap(self) -> Snapshot:
        snapshot = self.runtime.snapshot
        assert snapshot is not None
        return snapshot

    def view(self, uid: str) -> ZoneView:
        found = [z for z in self.snap.zones if z.unique_id == uid]
        assert len(found) == 1, [z.unique_id for z in self.snap.zones]
        return found[0]

    # time

    def refresh_sensors(self) -> None:
        """Every temperature sensor that is not silent reports again: VT's clock moves."""
        for uid, fake in self.fakes.items():
            if uid not in self.silent:
                fake.last_temperature_measure = dt_util.utcnow()

    async def advance(self, seconds: float, step: float = 30.0) -> None:
        left = seconds
        while left > 0:
            part = min(step, left)
            self.freezer.tick(timedelta(seconds=part))
            self.refresh_sensors()
            due = getattr(getattr(self.api, "boiler", None), "start_due", None)
            if due is not None and due <= dt_util.utcnow():
                self.boiler.finish_delay()
                await self.hass.async_block_till_done()
            async_fire_time_changed(self.hass, dt_util.utcnow())
            await self.hass.async_block_till_done()
            left -= part

    @callback
    def _registry_event(self, event: Event) -> None:
        if event.data["domain"] == DOMAIN:
            self.events.append((event.data["action"], event.data["issue_id"]))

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

    def healthy_vt(self) -> None:
        """VT with a central boiler that has both commands and a threshold that is on."""
        self.vt()
        add_threshold(self.hass, "count", "1")
        add_threshold(self.hass, "power", "0")

    def set_power_threshold(self, state: str, unit: str | None = "W") -> None:
        """VT's own power threshold of its central boiler, with the unit VT's number carries."""
        attributes = {} if unit is None else {"unit_of_measurement": unit}
        set_state(self.hass, THRESHOLD_ENTITIES["power"], state, **attributes)

    def make_stale(self, uid: str) -> None:
        """The zone's temperature sensor reports no more, and its last report is old."""
        self.silent.add(uid)
        self.fakes[uid].last_temperature_measure = dt_util.utcnow() - STALE_AGE

    def make_fresh(self, uid: str) -> None:
        self.silent.discard(uid)
        self.fakes[uid].last_temperature_measure = dt_util.utcnow()

    # VT's central boiler, as the decider sees it

    def lose_commands(self) -> None:
        """VT's central boiler loses both commands (its central configuration was changed)."""
        self.set_commands(None, None)

    async def ask(self) -> None:
        """VT decides about its boiler now (a change on its side), and the plugin takes it up."""
        self.boiler.decide()
        await self.hass.async_block_till_done()


@pytest.fixture
async def site(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> AsyncIterator[IssueSite]:
    freezer.move_to("2026-12-18 12:00:00+00:00")
    harness = IssueSite(hass, freezer)
    yield harness
    harness.close()
    entry = harness.entry
    if entry is not None and entry.state is ConfigEntryState.LOADED:
        await hass.config_entries.async_unload(entry.entry_id)  # the decider leaves VT cleanly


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


@contextmanager
def evaluation_fails() -> Iterator[None]:
    """The runtime's check of VT fails (it raises), so no evaluation succeeds."""
    with patch.object(runtime_module, "read_central", side_effect=RuntimeError("boom")):
        yield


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
    control: ControlView | None = None,
) -> dict[str, Condition]:
    return by_id(conditions(snapshot, failed, settings, problems, ENTRY_ID, control))


def view_of(
    status: DeciderStatus = DeciderStatus.REGISTERED,
    *,
    other: str | None = None,
    asked: VtAsk | None = ASKED,
    configured: bool | None = True,
    left_on: bool = False,
    unanswered: bool = False,
) -> ControlView:
    """VT's control as the runtime would show it, built by hand: by default VT follows the
    plugin (registered, asked, configured)."""
    return ControlView(status, other, asked, configured, left_on, unanswered)


ACTIVE_VIEW = view_of()
"""VT follows the plugin: nothing about control is wrong."""
VIEWS: dict[ControlState, ControlView] = {
    ControlState.ACTIVE: ACTIVE_VIEW,
    ControlState.WAITING: view_of(DeciderStatus.WAITING, asked=None, configured=None),
    ControlState.UNSUPPORTED: view_of(DeciderStatus.UNSUPPORTED, asked=None, configured=None),
    ControlState.TAKEN: view_of(DeciderStatus.TAKEN, other="other_plugin.Decider", asked=None),
    ControlState.NOT_CONFIGURED: view_of(configured=False, asked=None),
}
"""One view for each state of ``ControlView.state`` (checked in ``test_the_views_are_in_...``)."""


def test_the_views_are_in_the_states_they_stand_for() -> None:
    for state, view in VIEWS.items():
        assert view.state is state


def with_central(snapshot: Snapshot, **changes: Any) -> Snapshot:
    return replace(snapshot, central=replace(snapshot.central, **changes))


def with_zone(snapshot: Snapshot, uid: str, **changes: Any) -> Snapshot:
    views = tuple(
        replace(view, **changes) if view.unique_id == uid else view for view in snapshot.zones
    )
    return replace(snapshot, zones=views)


def with_share(snapshot: Snapshot, uid: str, **changes: Any) -> Snapshot:
    shares = dict(snapshot.decision.zones)
    shares[uid] = replace(shares[uid], **changes)
    return replace(snapshot, decision=replace(snapshot.decision, zones=shares))


@pytest.fixture
async def base(site: IssueSite) -> tuple[Snapshot, Settings]:
    """A snapshot of a healthy house (z1 asking and open, z2 quiet) and the settings it ran on."""
    await healthy_house(site)
    return site.snap, site.runtime.settings


def values(found: Mapping[str, Condition], ids: set[str] | None = None) -> dict[str, Any]:
    return {iid: cond.value for iid, cond in found.items() if ids is None or iid in ids}


async def test_a_healthy_house_has_no_condition_true(base: tuple[Snapshot, Settings]) -> None:
    snapshot, settings = base
    found = conds(snapshot, settings, control=ACTIVE_VIEW)
    assert {iid for iid in found if iid in HOUSE_IDS} == HOUSE_IDS
    assert not set(found) & GONE_IDS
    for uid in ("z1", "z2"):
        for prefix in ZONE_PREFIXES:
            assert prefix + uid in found
    assert not [iid for iid, cond in found.items() if cond.value is True], values(found)
    assert found["vt_missing"].value is False
    assert found["no_zones"].value is False
    assert found["settings_replaced"].value is False
    for iid in CONTROL_IDS:
        assert found[iid].value is False, iid


async def test_the_conditions_name_every_zone_of_the_snapshot_and_no_more(
    base: tuple[Snapshot, Settings],
) -> None:
    snapshot, settings = base
    ids = set(conds(snapshot, settings))
    assert ids == HOUSE_IDS | {prefix + uid for uid in ("z1", "z2") for prefix in ZONE_PREFIXES}
    one = replace(snapshot, zones=snapshot.zones[:1], decision=replace(snapshot.decision, zones={}))
    assert set(conds(one, settings)) == HOUSE_IDS | {prefix + "z1" for prefix in ZONE_PREFIXES}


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


async def test_without_a_snapshot_or_after_a_failure_only_the_control_repairs_stand_on_control(
    base: tuple[Snapshot, Settings],
) -> None:
    """The repairs about VT's control stand on the runtime's view of it alone: the ones that read
    VT's configuration or its zones stay unknown, the ones that do not still know."""
    snapshot, settings = base
    broken = replace(VIEWS[ControlState.UNSUPPORTED], left_on=True)
    for shown, failed in ((None, False), (snapshot, True)):
        found = conds(shown, settings, failed=failed, control=broken)
        assert found["control_unsupported"].value is True
        assert found["control_taken"].value is False
        assert found["boiler_left_on"].value is True
        # what needs VT's configuration or its zones is not known
        for iid in ("vt_missing", "boiler_not_configured", "thresholds_zero"):
            assert found[iid].value is None, iid
        assert found["no_zones"].value is None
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


async def test_one_repair_says_that_vt_and_the_plugin_do_not_work_together(
    base: tuple[Snapshot, Settings],
) -> None:
    """An older VT, or one that refused the plugin, is one cause, seen at the zones' link or at the
    decider: one repair. It clears only when both are known to be good."""
    snapshot, settings = base
    good, asked_not = DeciderStatus.REGISTERED, DeciderStatus.UNSUPPORTED
    refused, waiting = DeciderStatus.REFUSED, DeciderStatus.WAITING
    taken = DeciderStatus.TAKEN
    cases: list[tuple[bool, Registration, DeciderStatus, bool | None, Hold]] = [
        (True, Registration.UNSUPPORTED, good, True, VT_HOLD),
        (True, Registration.UNSUPPORTED, waiting, True, VT_HOLD),
        (True, Registration.UNSUPPORTED, refused, True, VT_HOLD),
        (True, Registration.UNSUPPORTED, asked_not, True, CONTROL_HOLD),
        (True, Registration.REGISTERED, asked_not, True, CONTROL_HOLD),
        (True, Registration.REGISTERED, refused, True, VT_HOLD),
        (True, Registration.REGISTERED, good, False, CONTROL_HOLD),
        (True, Registration.REGISTERED, waiting, None, CONTROL_HOLD),
        (True, Registration.WAITING, good, None, CONTROL_HOLD),
        (True, Registration.UNSUPPORTED, taken, True, VT_HOLD),
        (True, Registration.WAITING, taken, None, CONTROL_HOLD),
        (False, Registration.UNSUPPORTED, waiting, None, CONTROL_HOLD),
        (False, Registration.REGISTERED, waiting, None, CONTROL_HOLD),
        (False, Registration.WAITING, waiting, None, CONTROL_HOLD),
    ]
    for loaded, registration, status, expected, hold in cases:
        shown = with_central(replace(snapshot, registration=registration), vt_loaded=loaded)
        cond = conds(shown, settings, control=view_of(status))["control_unsupported"]
        assert cond.value is expected, (loaded, registration, status)
        assert cond.hold == hold, (loaded, registration, status)
    # nothing read of the zones: the decider alone does not clear it
    assert conds(None, settings, control=view_of(good))["control_unsupported"].value is None
    # nothing read of the decider: the zones alone raise it, and do not clear it
    for registration, expected in (
        (Registration.UNSUPPORTED, True),
        (Registration.REGISTERED, None),
    ):
        shown = replace(snapshot, registration=registration)
        assert conds(shown, settings, control=None)["control_unsupported"].value is expected


@pytest.mark.parametrize(("version", "shown_as"), [("13.0.2", "13.0.2"), (None, "?")])
async def test_the_repair_of_an_older_vt_names_the_version_there_and_the_one_needed(
    base: tuple[Snapshot, Settings], version: str | None, shown_as: str
) -> None:
    snapshot, settings = base
    shown = with_central(snapshot, version=version)
    found = conds(shown, settings, control=view_of(DeciderStatus.UNSUPPORTED))
    needs = {"required": VT_REQUIRED, "version": shown_as}
    assert found["control_unsupported"].placeholders == needs
    assert found["vt_missing"].placeholders == {"required": VT_REQUIRED}
    # with no snapshot the repair about VT's control still stands, its version unknown
    alone = conds(None, settings, control=view_of(DeciderStatus.UNSUPPORTED))["control_unsupported"]
    assert alone.value is True
    assert alone.placeholders == {"required": VT_REQUIRED, "version": "?"}


async def test_the_repairs_of_the_older_build_are_no_longer_conditions(
    base: tuple[Snapshot, Settings],
) -> None:
    snapshot, settings = base
    for control in (None, *VIEWS.values()):
        assert not set(conds(snapshot, settings, control=control)) & GONE_IDS


# --- the control repairs (plan §7.6) --------------------------------------------------------------


async def test_control_unsupported_follows_the_status_with_its_hold(
    base: tuple[Snapshot, Settings],
) -> None:
    snapshot, settings = base
    cases: list[tuple[ControlView | None, bool | None, Hold]] = [
        (view_of(DeciderStatus.UNSUPPORTED), True, CONTROL_HOLD),
        (view_of(DeciderStatus.REFUSED), True, VT_HOLD),
        (view_of(DeciderStatus.REGISTERED), False, CONTROL_HOLD),
        (view_of(DeciderStatus.TAKEN, other="o.D"), False, CONTROL_HOLD),
        (view_of(DeciderStatus.WAITING, asked=None), None, CONTROL_HOLD),
        (view_of(DeciderStatus.OFF, asked=None), None, CONTROL_HOLD),
        (None, None, CONTROL_HOLD),
    ]
    for control, expected, hold in cases:
        cond = conds(snapshot, settings, control=control)["control_unsupported"]
        assert cond.value is expected, control
        assert cond.key is IssueKey.CONTROL_UNSUPPORTED
        assert cond.hold == hold, control
        assert not cond.data
    # the one refused by VT waits as long as VT's own repairs; the one VT cannot ask, not at all
    assert VT_HOLD.raise_s > CONTROL_HOLD.raise_s == 0.0
    assert CONTROL_HOLD.clear_s > 0.0


async def test_control_taken_names_the_other_decider_and_waits_while_the_state_is_waiting(
    base: tuple[Snapshot, Settings],
) -> None:
    snapshot, settings = base
    cases: dict[ControlState, bool | None] = {
        ControlState.TAKEN: True,
        ControlState.ACTIVE: False,
        ControlState.UNSUPPORTED: False,
        ControlState.NOT_CONFIGURED: False,
        ControlState.WAITING: None,
    }
    for state, expected in cases.items():
        cond = conds(snapshot, settings, control=VIEWS[state])["control_taken"]
        assert cond.value is expected, state
        assert cond.key is IssueKey.CONTROL_TAKEN
        assert cond.hold == CONTROL_HOLD
        assert not cond.data
    taken = conds(snapshot, settings, control=VIEWS[ControlState.TAKEN])["control_taken"]
    assert dict(taken.placeholders) == {"decider": "other_plugin.Decider"}
    assert conds(snapshot, settings, control=None)["control_taken"].value is None


@pytest.mark.parametrize(
    ("other", "shown"),
    [
        (None, "?"),
        ("", "?"),
        ("   ", "?"),
        (5, "?"),
        (["a"], "?"),
        ("  mod.Class  ", "mod.Class"),
        ("m" * 250, "m" * DECIDER_MAX),
        ("m" * DECIDER_MAX, "m" * DECIDER_MAX),
        ("m" * (DECIDER_MAX + 1), "m" * DECIDER_MAX),
    ],
    ids=["none", "empty", "blank", "number", "list", "trimmed", "long", "exact", "one-over"],
)
async def test_the_name_of_the_other_decider_is_always_a_short_text(
    base: tuple[Snapshot, Settings], other: Any, shown: str
) -> None:
    """Negative: what VT names as the other decider cannot be trusted to be a name: nothing wrong
    is shown, the text stays short, and the placeholder is never missing."""
    snapshot, settings = base
    taken = view_of(DeciderStatus.TAKEN, other=other, asked=None)
    cond = conds(snapshot, settings, control=taken)["control_taken"]
    assert cond.value is True
    assert dict(cond.placeholders) == {"decider": shown}
    assert len(cond.placeholders["decider"]) <= DECIDER_MAX


async def test_boiler_left_on_follows_the_view_and_waits_when_it_cannot_be_read(
    base: tuple[Snapshot, Settings],
) -> None:
    snapshot, settings = base
    for left_on, expected in ((True, True), (False, False)):
        control = view_of(left_on=left_on)
        cond = conds(snapshot, settings, control=control)["boiler_left_on"]
        assert cond.value is expected
        assert cond.key is IssueKey.BOILER_LEFT_ON
        assert cond.hold == LEFT_ON_HOLD
        assert not cond.data
    assert conds(snapshot, settings, control=None)["boiler_left_on"].value is None


async def test_boiler_left_on_does_not_need_a_snapshot(base: tuple[Snapshot, Settings]) -> None:
    _, settings = base
    assert conds(None, settings, control=view_of(left_on=True))["boiler_left_on"].value is True


async def test_boiler_not_configured_has_three_triggers(base: tuple[Snapshot, Settings]) -> None:
    """VT is loaded and: the state is ``not_configured``, or either command is known to be
    missing, or the decider is registered and VT has not asked (``waiting``)."""
    snapshot, settings = base
    both = snapshot.central.boiler
    assert both.activate is True
    assert both.deactivate is True

    def value(control: ControlView | None, **boiler: Any) -> bool | None:
        shown = with_central(snapshot, boiler=replace(both, **boiler))
        cond = conds(shown, settings, control=control)["boiler_not_configured"]
        assert cond.key is IssueKey.BOILER_NOT_CONFIGURED
        assert cond.hold == VT_HOLD
        assert not cond.data
        return cond.value

    # the first: VT refused a request for want of a command, or does not ask
    assert value(VIEWS[ControlState.NOT_CONFIGURED]) is True
    # the second: a command known to be missing, whatever the plugin's state
    for control in (ACTIVE_VIEW, VIEWS[ControlState.UNSUPPORTED], VIEWS[ControlState.TAKEN], None):
        assert value(control, activate=False) is True, control
        assert value(control, deactivate=False) is True, control
        assert value(control, activate=False, deactivate=False) is True, control
    # the third: registered and nothing asked
    waiting = view_of(asked=None, configured=None)
    assert waiting.state is ControlState.WAITING
    assert value(waiting) is True
    # not registered: waiting is not "VT does not ask", so none of the three holds
    for status in (DeciderStatus.WAITING, DeciderStatus.OFF):
        assert value(view_of(status, asked=None, configured=None)) is False
    # nothing wrong: VT asks, or both commands are there and nothing says otherwise
    assert value(ACTIVE_VIEW) is False
    assert value(VIEWS[ControlState.UNSUPPORTED]) is False
    assert value(VIEWS[ControlState.TAKEN]) is False


async def test_boiler_not_configured_is_unknown_while_the_commands_cannot_be_told(
    base: tuple[Snapshot, Settings],
) -> None:
    """Unknown commands and a plugin state that says nothing: neither raised nor cleared."""
    snapshot, settings = base
    unknown = with_central(snapshot, boiler=replace(snapshot.central.boiler, activate=None))
    for control in (None, view_of(DeciderStatus.WAITING, asked=None, configured=None)):
        assert conds(unknown, settings, control=control)["boiler_not_configured"].value is None
    # one command known missing is enough, the other unknown does not hide it
    half = with_central(
        snapshot, boiler=replace(snapshot.central.boiler, activate=None, deactivate=False)
    )
    assert conds(half, settings, control=None)["boiler_not_configured"].value is True
    # but VT asking settles it: a mistaken "unknown" command does not outweigh the question
    assert conds(unknown, settings, control=ACTIVE_VIEW)["boiler_not_configured"].value is False


async def test_boiler_not_configured_waits_while_vt_is_not_loaded(
    base: tuple[Snapshot, Settings],
) -> None:
    snapshot, settings = base
    gone = with_central(
        snapshot, vt_loaded=False, boiler=replace(snapshot.central.boiler, activate=False)
    )
    for control in (None, ACTIVE_VIEW, *VIEWS.values()):
        assert conds(gone, settings, control=control)["boiler_not_configured"].value is None


async def test_every_control_state_is_one_view_of_the_repairs(
    base: tuple[Snapshot, Settings],
) -> None:
    """Each state, the repairs it raises (and no others): the cases of the plan's table."""
    snapshot, settings = base
    expected: dict[ControlState, set[str]] = {
        ControlState.ACTIVE: set(),
        ControlState.WAITING: set(),
        ControlState.UNSUPPORTED: {"control_unsupported"},
        ControlState.TAKEN: {"control_taken"},
        ControlState.NOT_CONFIGURED: {"boiler_not_configured"},
    }
    for state, view in VIEWS.items():
        found = conds(snapshot, settings, control=view)
        raised = {iid for iid in CONTROL_IDS if found[iid].value is True}
        assert raised == expected[state], state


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
        # the repair has a button: its flow is found through the entry
        assert dict(cond.data or {}) == {"entry_id": ENTRY_ID}
    not_loaded = with_central(snapshot, vt_loaded=False, count_threshold=0, power_threshold=0)
    assert conds(not_loaded, settings)["thresholds_zero"].value is None


async def test_no_zones_needs_vt_loaded_and_registered(base: tuple[Snapshot, Settings]) -> None:
    snapshot, settings = base
    empty = replace(snapshot, zones=(), decision=replace(snapshot.decision, zones={}))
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
    assert set(Problem) == set(PROBLEM_KEYS)  # the reading has no settings of its own to be wrong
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


async def test_a_zone_with_no_problem_has_no_repair(base: tuple[Snapshot, Settings]) -> None:
    snapshot, settings = base
    cond = conds(with_zone(snapshot, "z1", problem=None), settings)[ZONE_UNREADABLE + "z1"]
    assert cond.value is False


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
        for prefix in ZONE_PREFIXES:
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


async def test_a_zone_that_can_never_call_names_the_first_reason(
    base: tuple[Snapshot, Settings],
) -> None:
    snapshot, settings = base
    cases: list[tuple[tuple[NeverCall, ...], IssueKey | None]] = [
        ((), None),
        ((NeverCall.NO_RULE,), IssueKey.ZONE_NO_RULE),
        ((NeverCall.NEVER_OPEN,), IssueKey.ZONE_NEVER_OPEN),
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
    taken = view_of(DeciderStatus.TAKEN, other="other_plugin.Decider", left_on=True)
    for cond in conds(shown, settings, problems=("zone",), control=taken).values():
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
    shown = replace(snapshot, decision=replace(snapshot.decision, zones={}))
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
    assert set(site.issues()) == {"control_unsupported"}  # one repair for the one cause
    zone_issues = [iid for iid in site.issues() if iid.startswith("zone_")]
    assert zone_issues == []  # the unreachable zone has no repair of its own while VT is the cause
    assert "no_zones" not in site.issues()  # nor is "no zone counted" said while VT cannot be read
    assert site.issue("control_unsupported").is_fixable is False


async def test_the_one_repair_stands_until_both_the_decider_and_the_zones_link_are_good(
    site: IssueSite,
) -> None:
    """The zones' link refused waits VT's hold; the decider not asked raises at once, whatever was
    pending; the decider good again does not clear it while the zones' link is still refused."""
    api = decider_api(site.hass, _NoZonesApi)
    site.api = api
    site.vt()
    site.add_zone("z1", **NO_ASK)
    await site.setup()
    await site.advance(2 * 60)
    assert "control_unsupported" not in site.issues()  # pending on VT's hold
    site.hass.data[VT_DOMAIN].pop("vtherm_api")
    older = decider_api(site.hass, _NoZonesApi)
    older.supported = False
    await site.advance(60)
    assert site.runtime.control.status is DeciderStatus.UNSUPPORTED
    assert "control_unsupported" in site.issues()
    site.hass.data[VT_DOMAIN].pop("vtherm_api")
    decider_api(site.hass, _NoZonesApi)
    await site.advance(CONTROL_HOLD.clear_s + 4 * 60)
    assert site.runtime.control.status is DeciderStatus.REGISTERED
    assert site.snap.registration is Registration.UNSUPPORTED
    assert "control_unsupported" in site.issues()
    site.hass.data[VT_DOMAIN].pop("vtherm_api")
    decider_api(site.hass)
    await site.advance(max(VT_HOLD.clear_s, CONTROL_HOLD.clear_s) + 4 * 60)
    assert site.snap.registration is Registration.REGISTERED
    assert "control_unsupported" not in site.issues()


async def test_a_vt_that_asks_the_plugin_but_refuses_its_zones_link_is_a_repair_after_vts_hold(
    site: IssueSite,
) -> None:
    api = decider_api(site.hass, _NoZonesApi)
    site.api = api
    site.vt()
    site.add_zone("z1", **NO_ASK)
    await site.setup()
    await site.advance(VT_HOLD.raise_s - 2 * 60)
    assert site.snap.registration is Registration.UNSUPPORTED
    assert site.runtime.control.status is DeciderStatus.REGISTERED
    assert "control_unsupported" not in site.issues()
    await site.advance(2 * 2 * 60)
    assert "control_unsupported" in site.issues()
    assert "no_zones" not in site.issues()


@pytest.mark.parametrize(
    "missing",
    [
        {"activate": None, "deactivate": None},
        {"activate": None},
        {"deactivate": None},
        {"activate": ""},
        {"deactivate": "   "},
    ],
    ids=["both", "no-on", "no-off", "empty-on", "blank-off"],
)
async def test_a_boiler_without_a_command_is_raised_after_its_hold_and_clears_when_set(
    site: IssueSite, missing: dict[str, Any]
) -> None:
    """Either command missing, or both: VT cannot switch the boiler the way the plugin decides.
    The repair is VT_HOLD's, it has no button, and it names no boiler."""
    site.healthy_vt()
    site.set_commands(**missing)
    site.add_zone("z1", **NO_ASK)
    await site.setup()
    site.link("z1")
    await site.advance(VT_HOLD.raise_s - 2 * 60)
    assert "boiler_not_configured" not in site.issues()
    await site.advance(2 * 2 * 60)
    issue = site.issue("boiler_not_configured")
    assert issue.is_fixable is False
    assert issue.severity is ir.IssueSeverity.WARNING
    assert issue.translation_key == "boiler_not_configured"
    assert not entity_ids_in(issue)
    assert not GONE_IDS & set(site.issues())
    site.set_commands()  # VT's central boiler has both commands again
    await site.ask()
    await site.advance(VT_HOLD.clear_s - 2 * 60)
    assert "boiler_not_configured" in site.issues()
    await site.advance(2 * 2 * 60)
    assert "boiler_not_configured" not in site.issues()


async def test_a_boiler_with_both_commands_raises_no_boiler_repair(site: IssueSite) -> None:
    await healthy_house(site)
    await site.long(VT_HOLD.raise_s + 2 * LONG_STEP)
    assert "boiler_not_configured" not in site.issues()
    assert site.runtime.control.state is ControlState.ACTIVE


async def test_a_decider_registered_that_vt_never_asks_is_a_repair_after_its_hold(
    site: IssueSite,
) -> None:
    """The third trigger: VT takes the requests but never asks (not ready, or its central boiler
    off in a way the plugin cannot see): VT does not work with the plugin."""
    site.healthy_vt()
    site.vt()
    site.boiler.starting = True  # accepts the requests, never asks
    site.add_zone("z1", on_percent=1.0)
    await site.setup()
    site.link("z1")
    await site.advance(VT_HOLD.raise_s - 2 * 60)
    assert site.runtime.control.status is DeciderStatus.REGISTERED
    assert site.runtime.control.state is ControlState.WAITING
    assert "boiler_not_configured" not in site.issues()
    await site.advance(2 * 2 * 60)
    assert "boiler_not_configured" in site.issues()
    assert "control_unsupported" not in site.issues()
    site.boiler.finish_starting()  # VT asks at last
    await site.advance(VT_HOLD.clear_s + 2 * 60)
    assert site.runtime.control.state is ControlState.ACTIVE
    assert "boiler_not_configured" not in site.issues()


@pytest.mark.parametrize(
    ("count", "power"),
    [("0", "0"), ("0.5", "0")],
    ids=["zero", "fraction-count"],
)
async def test_both_thresholds_off_are_raised_with_the_button_and_one_on_clears_it(
    site: IssueSite, count: str, power: str
) -> None:
    site.vt()
    add_threshold(site.hass, "count", count)
    add_threshold(site.hass, "power", power)
    site.add_zone("z1", **NO_ASK)
    await site.setup()
    site.link("z1")
    await site.advance(VT_HOLD.raise_s - 2 * 60)
    assert "thresholds_zero" not in site.issues()
    await site.advance(2 * 2 * 60)
    issue = site.issue("thresholds_zero")
    assert issue.is_fixable is True
    assert dict(issue.data or {}) == {"entry_id": site.entry.entry_id}  # type: ignore[union-attr]
    assert issue.translation_key == "thresholds_zero"
    assert not entity_ids_in(issue)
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
    site.fakes["z1"].current_temperature = None  # VT has no temperature yet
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
    site.make_fresh("z1")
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
    # G0: counted open once VT's activation delay has passed, but the count is reset only once it
    # has stayed open for that long again
    await site.advance(VALVE_S + 30, step=30)
    assert NeverCall.NEVER_OPEN in site.view("z1").never
    assert ZONE_NEVER + "z1" in site.issues()
    await site.advance(VALVE_S + 60, step=30)
    assert site.view("z1").never == ()
    assert ZONE_NEVER + "z1" in site.issues()  # the clear time has not passed
    await site.advance(NEVER_HOLD.clear_s - VALVE_S - 2 * 60, step=60)
    assert ZONE_NEVER + "z1" in site.issues()
    await site.advance(3 * 60, step=60)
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


async def test_a_house_that_waits_for_nothing_raises_no_start_up_repair_whatever_the_zones_do(
    site: IssueSite,
) -> None:
    """There is no start-up gate and no repair for one: a zone that cannot be read for want of
    its opening holds nobody back, and nothing about it is raised."""
    site.healthy_vt()
    site.add_zone("z1", vtherm_hvac_mode="off", hvac_off_reason="hvac_off_central_mode")
    await site.setup()
    site.link("z1")
    await site.long(VT_HOLD.raise_s + 2 * LONG_STEP)
    assert not GONE_IDS & set(site.issues())


async def test_stored_settings_replaced_by_defaults_are_a_repair_at_once_and_go_when_clean(
    site: IssueSite,
) -> None:
    site.healthy_vt()
    site.add_zone("z1", **NO_ASK)
    entry = await site.setup(options={"zones": "not a record", "house": []})
    issue = site.issue("settings_replaced")  # at once: no hold
    assert issue.is_fixable is False
    shown = (issue.translation_placeholders or {})["settings"]
    assert "zones" in shown
    assert "house" in shown
    # the options rewritten clean (the options flow's "Save and finish"): gone without a reload
    runtime = site.runtime
    site.hass.config_entries.async_update_entry(entry, options={})
    await site.advance(60)
    assert "settings_replaced" not in site.issues()
    assert site.runtime is runtime  # not reloaded


async def test_settings_replaced_is_raised_even_while_the_evaluation_fails(site: IssueSite) -> None:
    with evaluation_fails():
        await site.setup(options={"zones": "not a record"})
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
    add_threshold(site.hass, "count", "0")
    add_threshold(site.hass, "power", "0")
    site.add_zone("z1", on_percent=1.0)
    await site.setup(options={"zones": "x"})
    site.link("z1")
    await site.advance(SETTLED_S)
    site.make_stale("z1")
    await site.long(ZONE_HOLD.raise_s + 2 * LONG_STEP)
    issues = site.issues()
    assert {"thresholds_zero", "settings_replaced", ZONE_UNREADABLE + "z1"} <= set(issues)
    for issue in issues.values():
        assert entity_ids_in(issue) == [], issue.issue_id


async def test_the_watchers_holds_are_the_issue_ids_it_tracks(site: IssueSite) -> None:
    await healthy_house(site)
    holds = dict(site.watcher.holds)
    known = HOUSE_IDS | {prefix + uid for uid in ("z1", "z2") for prefix in ZONE_PREFIXES}
    assert set(holds) <= known  # only ids of the plan's kinds, none invented
    assert not set(holds) & GONE_IDS
    assert all(hold.raised is False for hold in holds.values())  # a healthy house
    assert site.snap.decision.zones["z1"].role is Role.CALLS


# --- the repairs about VT's control (plan §7.6) ---------------------------------------------------


class _NoDeciderApi:
    """VT's API of a library with the feature managers but no decider's side."""

    def register_feature_manager(self, factory: Any) -> None:
        pass

    def unregister_feature_manager(self, name: str) -> None:
        pass


class _NoZonesApi(DeciderApi):
    """VT's API that takes the decider and refuses the zones' link."""

    def register_feature_manager(self, factory: Any) -> None:
        raise RuntimeError("no feature managers here")


def named(cls: type) -> str:
    """The module and class of another plugin's decider, as the repair names it."""
    return f"{cls.__module__}.{cls.__qualname__}"


@pytest.mark.parametrize("kind", ["bare", "no-decider-side", "core-does-not-consult"])
async def test_a_vt_that_cannot_ask_a_plugin_is_a_repair_at_once(
    site: IssueSite, kind: str
) -> None:
    """UNSUPPORTED is raised without a hold: it is a state only an update of VT ends. Three ways
    to be one: an API without the feature managers, one without the decider's side, a core that
    does not consult a decider."""
    if kind == "bare":
        site.api = BareApi()
    elif kind == "no-decider-side":
        site.api = _NoDeciderApi()
    else:
        site.vt()
        site.api.supported = False
    site.vt()
    site.add_zone("z1", **NO_ASK)
    await site.setup()
    site.link("z1")
    await site.advance(60)
    assert site.runtime.control.state is ControlState.UNSUPPORTED
    issue = site.issue("control_unsupported")
    assert issue.translation_key == "control_unsupported"
    assert issue.severity is ir.IssueSeverity.WARNING
    assert issue.is_fixable is False
    assert issue.is_persistent is False
    assert issue.config_entry_id == site.entry.entry_id  # type: ignore[union-attr]
    assert not entity_ids_in(issue)
    assert issue.translation_placeholders == {"required": VT_REQUIRED, "version": "?"}
    assert "control_taken" not in site.issues()


async def test_control_unsupported_clears_once_vt_is_updated_and_asks_the_plugin(
    site: IssueSite,
) -> None:
    site.api = BareApi()
    site.vt()
    site.add_zone("z1", **NO_ASK)
    await site.setup()
    site.link("z1")
    await site.advance(60)
    assert "control_unsupported" in site.issues()
    site.hass.data[VT_DOMAIN].pop("vtherm_api", None)  # VT stores a new API, now with the decider
    site.api = decider_api(site.hass)
    await site.advance(30)
    assert site.runtime.control.state is ControlState.ACTIVE
    assert "control_unsupported" in site.issues()  # the clear time has not passed
    await site.advance(CONTROL_HOLD.clear_s - 2 * 60, step=60)
    assert "control_unsupported" in site.issues()
    await site.advance(4 * 60, step=60)
    assert "control_unsupported" not in site.issues()


async def test_a_vt_that_refuses_the_plugin_is_a_repair_after_vts_hold(site: IssueSite) -> None:
    """REFUSED (the registration failed for a reason VT does not name) may be a restart of VT in
    the making: it waits VT's own time before it is raised."""
    api = decider_api(site.hass, RecordingApi)
    api.fail_register = RuntimeError("refused")
    site.api = api
    site.vt()
    site.add_zone("z1", **NO_ASK)
    await site.setup()
    site.link("z1")
    await site.advance(VT_HOLD.raise_s - 2 * 60, step=60)
    assert site.runtime.control.status is DeciderStatus.REFUSED
    assert "control_unsupported" not in site.issues()
    await site.advance(2 * 2 * 60, step=60)
    issue = site.issue("control_unsupported")
    assert issue.translation_key == "control_unsupported"
    api.fail_register = None  # the next check registers
    await site.advance(60, step=30)
    assert site.runtime.control.status is DeciderStatus.REGISTERED
    await site.advance(CONTROL_HOLD.clear_s + 2 * 60, step=60)
    assert "control_unsupported" not in site.issues()


async def test_another_decider_in_vts_one_place_is_a_repair_at_once_naming_it(
    site: IssueSite,
) -> None:
    api = decider_api(site.hass)
    api.register_central_boiler_decider(OtherDecider())
    site.api = api
    site.vt()
    site.add_zone("z1", **NO_ASK)
    await site.setup()
    site.link("z1")
    await site.advance(60)
    assert site.runtime.control.state is ControlState.TAKEN
    issue = site.issue("control_taken")
    assert issue.translation_key == "control_taken"
    assert dict(issue.translation_placeholders or {}) == {"decider": named(OtherDecider)}
    assert issue.severity is ir.IssueSeverity.WARNING
    assert issue.is_fixable is False
    assert "control_unsupported" not in site.issues()
    assert api.get_central_boiler_decider().__class__ is OtherDecider  # the plugin took nothing


async def test_the_taken_repair_stays_after_the_other_has_gone_until_the_plugin_restarts(
    site: IssueSite,
) -> None:
    api = decider_api(site.hass)
    remove = api.register_central_boiler_decider(OtherDecider())
    site.api = api
    site.vt()
    site.add_zone("z1", **NO_ASK)
    entry = await site.setup()
    site.link("z1")
    await site.advance(60)
    assert "control_taken" in site.issues()
    remove()  # the other plugin is gone
    await site.long(CONTROL_HOLD.clear_s + 2 * LONG_STEP)
    assert "control_taken" in site.issues()  # the plugin did not take over by itself
    assert api.get_central_boiler_decider() is None
    assert await site.hass.config_entries.async_reload(entry.entry_id)
    await site.hass.async_block_till_done()
    site.link("z1")
    await site.advance(30)
    assert site.runtime.control.status is DeciderStatus.REGISTERED
    assert "control_taken" in site.issues()  # adopted: not cleared by the restart itself
    await site.advance(CONTROL_HOLD.clear_s - 2 * 60, step=60)
    assert "control_taken" in site.issues()
    await site.advance(4 * 60, step=60)
    assert "control_taken" not in site.issues()


async def test_the_name_of_another_decider_is_cut_in_the_repair(site: IssueSite) -> None:
    class LongNamed(OtherDecider):
        pass

    LongNamed.__qualname__ = "L" * 300
    api = decider_api(site.hass)
    api.register_central_boiler_decider(LongNamed())
    site.api = api
    site.vt()
    site.add_zone("z1", **NO_ASK)
    await site.setup()
    site.link("z1")
    await site.advance(60)
    shown = site.issue("control_taken").translation_placeholders or {}
    assert 0 < len(shown["decider"]) <= DECIDER_MAX


async def left_on_house(site: IssueSite) -> IssueSite:
    """The boiler burns for z1; then VT's central boiler loses both commands and z1 stops asking:
    VT can no longer be told to switch the boiler off."""
    await healthy_house(site)
    await site.ask()  # VT asks again, and says the boiler is on
    assert site.boiler.burning is True
    assert site.runtime.control.asked is not None
    assert site.runtime.control.asked.boiler_on is True
    site.lose_commands()
    fake = site.fakes["z1"]
    fake.on_percent = 0.0
    fake.is_device_active = False
    fake.current_temperature = 21.0
    return site


async def test_a_boiler_left_on_is_a_repair_after_five_minutes_and_clears_at_once(
    site: IssueSite,
) -> None:
    await left_on_house(site)
    await site.advance(LEFT_ON_HOLD.raise_s - 2 * 60, step=30)
    assert site.runtime.control.left_on is True
    assert "boiler_left_on" not in site.issues()
    await site.advance(2 * 2 * 60, step=30)
    issue = site.issue("boiler_left_on")
    assert issue.translation_key == "boiler_left_on"
    assert issue.severity is ir.IssueSeverity.WARNING
    assert issue.is_fixable is False  # nothing the plugin can do: VT's commands are gone
    assert not entity_ids_in(issue)
    site.set_commands()  # the central boiler is turned on again in VT
    await site.ask()
    await site.advance(30)
    assert site.runtime.control.left_on is False
    assert "boiler_left_on" not in site.issues()  # no clear time


async def test_a_boiler_left_on_for_less_than_the_hold_raises_nothing(site: IssueSite) -> None:
    await left_on_house(site)
    await site.advance(LEFT_ON_HOLD.raise_s - 2 * 60, step=30)
    assert site.runtime.control.left_on is True
    site.set_commands()
    await site.ask()
    await site.advance(LEFT_ON_HOLD.raise_s + 120, step=30)
    assert "boiler_left_on" not in site.issues()


async def test_a_normal_stop_then_lost_commands_never_raise_the_left_on_repair(
    site: IssueSite,
) -> None:
    """§17.1: the plugin stops the boiler in the normal way (VT switches it off), and VT's central
    boiler loses its commands within 60 s: the boiler is off, so no repair says it is left on —
    not after the hold, not after twice the hold."""
    await healthy_house(site)
    await site.ask()
    assert site.boiler.burning is True
    fake = site.fakes["z1"]
    fake.on_percent = 0.0
    fake.is_device_active = False
    fake.current_temperature = 21.0
    await site.advance(30)  # the plugin's next evaluation: the stop, VT is asked
    assert site.boiler.burning is False
    site.lose_commands()
    await site.advance(2 * LEFT_ON_HOLD.raise_s + 60, step=30)
    assert site.runtime.control.left_on is False
    assert "boiler_left_on" not in site.issues()
    assert site.boiler.burning is False


async def test_a_healthy_house_never_has_the_boiler_left_on(site: IssueSite) -> None:
    await healthy_house(site)
    await site.long(LEFT_ON_HOLD.raise_s + 2 * LONG_STEP)
    assert site.runtime.control.left_on is False
    assert "boiler_left_on" not in site.issues()


class _StubRuntime:
    """What a watcher needs of a runtime, with VT's control a test can make unreadable."""

    def __init__(self, snapshot: Snapshot, settings: Settings) -> None:
        self.snapshot: Snapshot | None = snapshot
        self.failed = False
        self.settings = settings
        self.view: ControlView | Exception = RuntimeError("unreadable")

    @property
    def control(self) -> ControlView:
        if isinstance(self.view, Exception):
            raise self.view
        return self.view

    def async_add_listener(self, update: Any) -> Any:
        return lambda: None


async def test_the_control_repairs_wait_while_the_view_of_control_cannot_be_read(
    site: IssueSite,
) -> None:
    """Negative: ``runtime.control`` raising holds up only the repairs that stand on it. None is
    raised, one shown stays, the others go on, and nothing crashes."""
    await healthy_house(site)
    zero = with_central(site.snap, count_threshold=0.0, power_threshold=0.0)
    other = MockConfigEntry(domain=DOMAIN, data={}, title="Another")
    other.add_to_hass(site.hass)
    runtime = _StubRuntime(zero, site.runtime.settings)
    watcher = IssueWatcher(site.hass, other, runtime)  # type: ignore[arg-type]
    watcher.async_start()

    def mine() -> set[str]:
        registry = ir.async_get(site.hass)
        return {
            issue.issue_id
            for issue in registry.issues.values()
            if issue.domain == DOMAIN and issue.config_entry_id == other.entry_id
        }

    def tick(seconds: float) -> None:
        for _ in range(int(seconds / LONG_STEP) + 1):
            site.freezer.tick(timedelta(seconds=LONG_STEP))
            watcher.update()

    tick(VT_HOLD.raise_s + LONG_STEP)
    assert "thresholds_zero" in mine()  # what does not stand on control goes on
    assert not CONTROL_IDS & mine()  # not known: not raised
    runtime.view = replace(VIEWS[ControlState.UNSUPPORTED], left_on=True)
    tick(LONG_STEP)
    assert {"control_unsupported", "control_taken"} & mine() == {"control_unsupported"}
    assert "boiler_not_configured" not in mine()
    runtime.view = RuntimeError("unreadable again")
    tick(CONTROL_HOLD.clear_s + 3 * LONG_STEP)
    assert "control_unsupported" in mine()  # not cleared on what is not known
    runtime.view = ACTIVE_VIEW
    tick(CONTROL_HOLD.clear_s + 2 * LONG_STEP)
    assert not CONTROL_IDS & mine()  # known and fine: cleared after its hold
    assert "thresholds_zero" in mine()
    watcher.async_stop(forget=True)


async def test_a_control_repair_shown_stays_while_the_view_cannot_be_read(
    site: IssueSite,
) -> None:
    site.api = BareApi()
    site.vt()
    site.add_zone("z1", **NO_ASK)
    await site.setup()
    site.link("z1")
    await site.advance(60)
    assert "control_unsupported" in site.issues()
    with patch.object(ZbdRuntime, "control", new_callable=PropertyMock) as control:
        control.side_effect = RuntimeError("unreadable")
        for _ in range(int(CONTROL_HOLD.clear_s / LONG_STEP) + 3):
            site.freezer.tick(timedelta(seconds=LONG_STEP))
            site.watcher.update()
        assert "control_unsupported" in site.issues()  # nothing known: nothing cleared


async def test_a_watcher_whose_runtime_has_no_control_still_judges_the_rest(
    site: IssueSite,
) -> None:
    site.vt()
    add_threshold(site.hass, "count", "0")
    add_threshold(site.hass, "power", "0")
    site.add_zone("z1", **NO_ASK)
    await site.setup()
    site.link("z1")
    with patch.object(ZbdRuntime, "control", new_callable=PropertyMock) as control:
        control.side_effect = AttributeError("no control")
        for _ in range(int(VT_HOLD.raise_s / LONG_STEP) + 2):
            site.freezer.tick(timedelta(seconds=LONG_STEP))
            site.watcher.update()
    assert "thresholds_zero" in site.issues()
    assert not CONTROL_IDS & set(site.issues())


# --- the repairs of the older build are deleted at the start -------------------------------------


@pytest.mark.parametrize("old", sorted(GONE_IDS))
async def test_a_repair_of_the_older_build_is_deleted_at_the_start_and_the_others_stay(
    site: IssueSite, old: str
) -> None:
    entry = await site.setup()  # VT missing
    await site.advance(VT_HOLD.raise_s + 120)
    assert "vt_missing" in site.issues()
    assert await site.hass.config_entries.async_unload(entry.entry_id)
    ir.async_create_issue(
        site.hass,
        DOMAIN,
        old,
        config_entry_id=entry.entry_id,
        data={"entry_id": entry.entry_id},
        is_fixable=old == "boiler_missing",
        severity=ir.IssueSeverity.WARNING,
        translation_key=old,
    )
    assert old in site.issues()
    site.events.clear()
    assert await site.hass.config_entries.async_setup(entry.entry_id)
    await site.hass.async_block_till_done()
    assert old not in site.issues()
    assert ("remove", old) in site.events
    assert old not in site.watcher.holds
    assert "vt_missing" in site.issues()  # a repair the plugin still raises is adopted
    await site.long(VT_HOLD.raise_s + 2 * LONG_STEP)
    assert old not in site.issues()  # and it is not raised again


# --- the thresholds repair writes nothing by itself ----------------------------------------------


async def test_the_thresholds_repair_alone_writes_nothing_to_vt(site: IssueSite) -> None:
    """The button is the user's: the repair being raised, shown and left alone never calls VT's
    number, whatever the plugin decides meanwhile."""
    site.vt()
    add_threshold(site.hass, "count", "0")
    add_threshold(site.hass, "power", "0")
    site.add_zone("z1", on_percent=1.0)
    calls: list[Event] = []

    @callback
    def record(event: Event) -> None:
        calls.append(event)

    site.hass.bus.async_listen(EVENT_CALL_SERVICE, record)
    await site.setup()
    site.link("z1")
    await site.long(VT_HOLD.raise_s + 2 * LONG_STEP)
    assert "thresholds_zero" in site.issues()
    assert calls == []
    for entity_id in ("number.test_boiler_count_threshold", "number.test_boiler_power_threshold"):
        state = site.hass.states.get(entity_id)
        assert state is not None
        assert state.state == "0"


# --- a short blind spell is not a repair ---------------------------------------------------------


@pytest.mark.parametrize("blind", [60.0, VT_HOLD.raise_s / 2, VT_HOLD.raise_s - 2 * 60])
async def test_vts_commands_briefly_missing_before_the_hold_raise_no_boiler_repair(
    site: IssueSite, blind: float
) -> None:
    """VT's own reload leaves its central boiler without commands for a moment."""
    await healthy_house(site)
    site.set_commands(None, None)
    await site.advance(blind, step=60)
    site.set_commands()
    await site.ask()
    await site.advance(VT_HOLD.raise_s + VT_HOLD.clear_s + ZONE_HOLD.raise_s, step=300)
    assert "boiler_not_configured" not in site.issues()


@pytest.mark.parametrize("glitch", ["vt_not_loaded", "no_api"])
async def test_a_vt_that_is_briefly_not_there_raises_no_control_repair(
    site: IssueSite, glitch: str
) -> None:
    await healthy_house(site)
    if glitch == "vt_not_loaded":
        site.hass.config.components.remove(VT_DOMAIN)
    else:
        site.hass.data[VT_DOMAIN].pop("vtherm_api")
    await site.advance(CONTROL_HOLD.clear_s + 2 * LONG_STEP, step=60)
    assert not CONTROL_IDS & set(site.issues())  # waiting is not a state to be told about


# --- a jump of the clock is not time held (core/persist.py's gap rule) ---------------------------


async def test_a_clock_jump_of_hours_does_not_raise_a_pending_boiler_repair(
    site: IssueSite,
) -> None:
    await healthy_house(site)
    site.set_commands(None, None)
    await site.advance(300, step=60)  # pending, far from the hold
    await site.advance(5 * 3600, step=5 * 3600)  # the clock jumps (a suspended machine)
    assert "boiler_not_configured" not in site.issues()
    site.set_commands()  # VT's central boiler has its commands when the plugin looks again
    await site.ask()
    await site.advance(VT_HOLD.raise_s + VT_HOLD.clear_s, step=60)
    assert "boiler_not_configured" not in site.issues()


async def test_after_a_clock_jump_the_pending_time_before_it_still_counts(
    site: IssueSite,
) -> None:
    await healthy_house(site)
    site.set_commands(None, None)
    await site.advance(300, step=60)
    await site.advance(5 * 3600, step=5 * 3600)
    assert "boiler_not_configured" not in site.issues()
    await site.advance(VT_HOLD.raise_s - 300 - 2 * 60, step=60)
    assert "boiler_not_configured" not in site.issues()
    await site.advance(2 * 2 * 60, step=60)
    assert "boiler_not_configured" in site.issues()  # 300 s before the jump, the rest after it


async def test_a_clock_jump_does_not_clear_a_raised_repair_either(site: IssueSite) -> None:
    await healthy_house(site)
    site.set_commands(None, None)
    await site.advance(VT_HOLD.raise_s + 120, step=60)
    assert "boiler_not_configured" in site.issues()
    site.set_commands()
    await site.ask()
    await site.advance(VT_HOLD.clear_s - 2 * 60, step=60)
    await site.advance(5 * 3600, step=5 * 3600)
    assert "boiler_not_configured" in site.issues()  # the jump is not time without the condition
    await site.advance(VT_HOLD.clear_s, step=60)
    assert "boiler_not_configured" not in site.issues()


# --- VT gives a zone no safety delay (part E) ------------------------------------------------

MINUTES = str(round(NO_SAFETY_DELAY_S / 60.0))
"""What the repair tells the plugin assumes meanwhile, as the user reads it."""


def delay_missing_of(snapshot: Snapshot, **verdicts: bool | None) -> Snapshot:
    """The snapshot with each named zone's reading saying ``delay_missing`` as given."""
    shown = snapshot
    for uid, verdict in verdicts.items():
        zone = next(view for view in snapshot.zones if view.unique_id == uid)
        shown = with_zone(shown, uid, reading=replace(zone.reading, delay_missing=verdict))
    return shown


def test_the_holds_of_vts_own_repairs_are_fifteen_minutes_and_five() -> None:
    assert VT_HOLD == Hold(15 * 60.0, 5 * 60.0)


@pytest.mark.parametrize(
    ("first", "second", "expected"),
    [
        (True, True, True),
        (True, False, True),
        (False, True, True),
        (True, None, True),  # one missing and one unknown: raised
        (None, True, True),
        (False, False, False),
        (False, None, False),  # one known and one unknown: cleared
        (None, False, False),
        (None, None, None),  # none known: unchanged
    ],
    ids=repr,
)
async def test_the_safety_delay_condition_is_raised_cleared_or_unknown_by_the_zones_verdicts(
    base: tuple[Snapshot, Settings], first: bool | None, second: bool | None, expected: bool | None
) -> None:
    snapshot, settings = base
    shown = delay_missing_of(snapshot, z1=first, z2=second)
    cond = conds(shown, settings)["safety_delay_missing"]
    assert cond.value is expected
    assert cond.key is IssueKey.SAFETY_DELAY_MISSING
    assert cond.hold == VT_HOLD
    assert not cond.data


async def test_the_safety_delay_condition_lists_the_missing_zones_sorted_with_the_minutes_assumed(
    base: tuple[Snapshot, Settings],
) -> None:
    snapshot, settings = base
    shown = with_zone(snapshot, "z1", title="Beta")
    shown = with_zone(shown, "z2", title="Alpha")
    shown = delay_missing_of(shown, z1=True, z2=True)
    cond = conds(shown, settings)["safety_delay_missing"]
    assert dict(cond.placeholders) == {"zones": "Alpha, Beta", "minutes": MINUTES}
    only = conds(delay_missing_of(shown, z2=False), settings)["safety_delay_missing"]
    assert dict(only.placeholders) == {"zones": "Beta", "minutes": MINUTES}
    nobody = conds(delay_missing_of(shown, z1=False, z2=False), settings)["safety_delay_missing"]
    assert nobody.placeholders["zones"] == ""


async def test_a_zone_with_no_title_is_named_by_its_unique_id_in_the_safety_delay_repair(
    base: tuple[Snapshot, Settings],
) -> None:
    snapshot, settings = base
    shown = delay_missing_of(with_zone(snapshot, "z1", title=""), z1=True, z2=False)
    assert conds(shown, settings)["safety_delay_missing"].placeholders["zones"] == "z1"


async def test_a_zone_switched_off_or_in_the_mode_off_counts_for_the_safety_delay_repair(
    base: tuple[Snapshot, Settings],
) -> None:
    """The delay is VT's central setting: a zone that does not heat has it missing all the same."""
    snapshot, settings = base
    zone = snapshot.zones[0]
    off = replace(zone.reading, given=replace(zone.reading.given, heating_allowed=False))
    kept_off = ZoneSettings(way=Way.TEMPERATURE, may_call=False)
    shown = with_zone(snapshot, "z1", reading=off, settings=kept_off)
    shown = delay_missing_of(shown, z1=True, z2=False)
    assert conds(shown, settings)["safety_delay_missing"].value is True


@pytest.mark.parametrize(
    "shown",
    ["no-snapshot", "failed", "vt-gone", "waiting", "unsupported"],
)
async def test_the_safety_delay_condition_waits_while_vt_cannot_be_read(
    base: tuple[Snapshot, Settings], shown: str
) -> None:
    snapshot, settings = base
    missing = delay_missing_of(snapshot, z1=True, z2=True)
    found = {
        "no-snapshot": lambda: conds(None, settings),
        "failed": lambda: conds(missing, settings, failed=True),
        "vt-gone": lambda: conds(with_central(missing, vt_loaded=False), settings),
        "waiting": lambda: conds(replace(missing, registration=Registration.WAITING), settings),
        "unsupported": lambda: conds(
            replace(missing, registration=Registration.UNSUPPORTED), settings
        ),
    }[shown]()
    assert found["safety_delay_missing"].value is None


async def test_a_healthy_house_has_no_safety_delay_repair_and_none_of_the_zone_setup_ones(
    site: IssueSite,
) -> None:
    await healthy_house(site)
    await site.long(VT_HOLD.raise_s + 2 * LONG_STEP)
    assert not set(site.issues()) & {
        "safety_delay_missing",
        "way_missing",
        "power_missing",
        "power_needed",
        "power_threshold_missing",
        "power_threshold_high",
        "no_valve_time",
        "opening_unknown",
        "all_silent",
    }


def set_delay_of(site: IssueSite, uid: str, value: Any) -> None:
    """What VT's merged settings hold as the zone's safety delay (``ABSENT``: no such key)."""
    infos = {k: v for k, v in site.fakes[uid].entry_infos.items() if k != "safety_delay_min"}
    if value is not ABSENT:
        infos["safety_delay_min"] = value
    site.fakes[uid].entry_infos = infos


def decides(site: IssueSite) -> None:
    """No repair touches the decision: the zone that asks still makes the boiler's call, and
    nothing failed."""
    assert site.runtime.failed is False
    assert site.snap.decision.outcome is Outcome.HEAT


async def two_zones(site: IssueSite, **delays: Any) -> None:
    """z1 asks, z2 asks nothing; each zone's safety delay as given (``ABSENT`` for none)."""
    site.healthy_vt()
    site.add_zone("z1", on_percent=1.0, title="Alpha")
    site.add_zone("z2", title="Beta", **NO_ASK)
    for uid, value in delays.items():
        set_delay_of(site, uid, value)
    await site.setup()
    site.link("z1")
    site.link("z2")
    await site.advance(SETTLED_S)


async def test_a_zone_vt_gives_no_delay_is_one_repair_after_fifteen_minutes(
    site: IssueSite,
) -> None:
    await two_zones(site, z2=ABSENT)
    await site.advance(VT_HOLD.raise_s - 2 * 60)
    assert "safety_delay_missing" not in site.issues()
    await site.advance(2 * 2 * 60)
    issue = site.issue("safety_delay_missing")
    assert dict(issue.translation_placeholders or {}) == {"zones": "Beta", "minutes": MINUTES}
    assert issue.severity is ir.IssueSeverity.WARNING
    assert issue.is_fixable is False
    assert issue.is_persistent is False
    assert issue.translation_key == "safety_delay_missing"
    assert not entity_ids_in(issue)
    assert [iid for iid in site.issues() if iid.startswith("zone_")] == []
    decides(site)


async def test_every_zone_without_a_delay_is_listed_sorted_in_the_one_repair(
    site: IssueSite,
) -> None:
    await two_zones(site, z1=ABSENT, z2=ABSENT)
    await site.long(VT_HOLD.raise_s + 2 * LONG_STEP)
    issue = site.issue("safety_delay_missing")
    assert dict(issue.translation_placeholders or {})["zones"] == "Alpha, Beta"
    assert [iid for iid in site.issues() if iid == "safety_delay_missing"] == [
        "safety_delay_missing"
    ]
    decides(site)


@pytest.mark.parametrize(
    "value", [0, 0.0, -1, "60", "soon", None, True, math.nan, math.inf, 10**400], ids=repr
)
async def test_a_delay_vt_holds_wrongly_is_a_missing_one(site: IssueSite, value: Any) -> None:
    """Negative: zero, negative, text, a bool, NaN, infinity, a number too large."""
    await two_zones(site, z2=value)
    await site.long(VT_HOLD.raise_s + 2 * LONG_STEP)
    assert site.issue("safety_delay_missing").translation_placeholders["zones"] == "Beta"  # type: ignore[index]
    decides(site)


@pytest.mark.parametrize("value", [1, 5, 60, 180, 1440, 100_000, 0.5], ids=repr)
async def test_any_finite_delay_above_zero_raises_no_repair(site: IssueSite, value: Any) -> None:
    """Even a very short one: the plugin takes VT's word (the known gap is in the guide)."""
    await two_zones(site, z1=value, z2=value)
    await site.long(VT_HOLD.raise_s + 2 * LONG_STEP)
    assert "safety_delay_missing" not in site.issues()
    decides(site)


async def test_a_delay_set_in_vt_clears_the_repair_after_five_minutes(site: IssueSite) -> None:
    await two_zones(site, z2=ABSENT)
    await site.long(VT_HOLD.raise_s + 2 * LONG_STEP)
    assert "safety_delay_missing" in site.issues()
    set_delay_of(site, "z2", 60)
    await site.advance(VT_HOLD.clear_s - 2 * 60, step=60)
    assert "safety_delay_missing" in site.issues()
    await site.advance(2 * 2 * 60, step=60)
    assert "safety_delay_missing" not in site.issues()
    decides(site)


async def test_a_change_of_the_zone_list_renews_the_text_without_clearing_the_repair(
    site: IssueSite,
) -> None:
    await two_zones(site, z1=ABSENT, z2=ABSENT)
    await site.long(VT_HOLD.raise_s + 2 * LONG_STEP)
    assert site.issue("safety_delay_missing").translation_placeholders["zones"] == "Alpha, Beta"  # type: ignore[index]
    site.events.clear()
    set_delay_of(site, "z2", 60)
    await site.advance(120, step=60)
    assert site.issue("safety_delay_missing").translation_placeholders["zones"] == "Alpha"  # type: ignore[index]
    assert ("remove", "safety_delay_missing") not in site.events
    site.add_zone("z3", title="Gamma", **NO_ASK)
    set_delay_of(site, "z3", ABSENT)
    site.link("z3")
    await site.advance(120, step=60)
    assert site.issue("safety_delay_missing").translation_placeholders["zones"] == "Alpha, Gamma"  # type: ignore[index]
    assert ("remove", "safety_delay_missing") not in site.events


async def test_a_zone_that_is_off_or_in_the_mode_off_counts_in_the_repair(site: IssueSite) -> None:
    site.healthy_vt()
    site.add_zone("z1", on_percent=1.0, title="Alpha")
    site.add_zone("z2", title="Beta", vtherm_hvac_mode="off", requested_hvac_mode="off", **NO_ASK)
    set_delay_of(site, "z2", ABSENT)
    await site.setup()
    site.link("z1")
    site.link("z2")
    await site.long(VT_HOLD.raise_s + 2 * LONG_STEP)
    issue = site.issue("safety_delay_missing")
    assert issue.translation_placeholders["zones"] == "Beta"  # type: ignore[index]
    decides(site)


async def test_a_zone_vt_does_not_count_is_left_out_of_the_repair(site: IssueSite) -> None:
    site.healthy_vt()
    site.add_zone("z1", on_percent=1.0, title="Alpha")
    site.add_zone("z2", title="Beta", counted=False, **NO_ASK)
    set_delay_of(site, "z2", ABSENT)
    await site.setup()
    site.link("z1")
    site.link("z2")
    await site.long(VT_HOLD.raise_s + 2 * LONG_STEP)
    assert "safety_delay_missing" not in site.issues()
    site.set_counted("z2", True)
    await site.long(VT_HOLD.raise_s + 2 * LONG_STEP)
    assert "safety_delay_missing" in site.issues()  # once it is counted, it is
    decides(site)


async def test_a_zone_whose_configuration_cannot_be_read_says_nothing_either_way(
    site: IssueSite,
) -> None:
    """Missing and unknown: raised. Known and unknown: nothing raised. Every zone unknown: a
    repair stays as it was."""
    await two_zones(site, z1=60, z2=60)
    site.fakes["z2"].entry_infos = RuntimeError("broken")
    await site.long(VT_HOLD.raise_s + 2 * LONG_STEP)
    assert "safety_delay_missing" not in site.issues()  # one known, one unknown
    set_delay_of(site, "z1", ABSENT)
    await site.long(VT_HOLD.raise_s + 2 * LONG_STEP)
    assert "safety_delay_missing" in site.issues()  # one missing, one unknown
    site.fakes["z1"].entry_infos = RuntimeError("broken too")
    await site.long(VT_HOLD.clear_s + 2 * LONG_STEP)
    assert "safety_delay_missing" in site.issues()  # none known: unchanged
    assert site.runtime.failed is False


async def test_a_raised_repair_stays_while_vt_is_gone_or_the_check_fails(site: IssueSite) -> None:
    await two_zones(site, z2=ABSENT)
    await site.long(VT_HOLD.raise_s + 2 * LONG_STEP)
    assert "safety_delay_missing" in site.issues()
    with evaluation_fails():
        await site.long(VT_HOLD.clear_s + 2 * LONG_STEP)
    assert "safety_delay_missing" in site.issues()
    site.hass.config.components.remove(VT_DOMAIN)
    await site.long(VT_HOLD.clear_s + 2 * LONG_STEP)
    assert "safety_delay_missing" in site.issues()


async def test_the_safety_delay_repair_is_gone_with_the_disabled_plugin(site: IssueSite) -> None:
    await two_zones(site, z2=ABSENT)
    await site.long(VT_HOLD.raise_s + 2 * LONG_STEP)
    assert "safety_delay_missing" in site.issues()
    assert site.entry is not None
    await site.hass.config_entries.async_set_disabled_by(
        site.entry.entry_id, ConfigEntryDisabler.USER
    )
    await site.hass.async_block_till_done()
    assert "safety_delay_missing" not in site.issues()


async def test_a_two_minute_delay_with_a_ten_minute_sensor_is_no_repair(
    site: IssueSite,
) -> None:
    """The known gap, pinned: VT's value is taken as it is. The sensor is stale between its
    reports and then does not count, so nothing calls the boiler for it, and no repair tells."""
    await two_zones(site, z1=2)
    site.silent.add("z1")
    await site.advance(4 * 60, step=60)  # the first reading has aged past its two minutes
    for _ in range(12):
        site.fakes["z1"].last_temperature_measure = dt_util.utcnow()
        await site.advance(9 * 60, step=60)  # almost the next report: nine minutes old
        assert site.view("z1").problem is Problem.STALE
        assert site.snap.decision.outcome is not Outcome.HEAT
        await site.advance(60, step=60)
    assert "safety_delay_missing" not in site.issues()
    assert not [iid for iid in site.issues() if iid.startswith("zone_")]
    assert site.runtime.failed is False


# --- the repairs' conditions on the zones' set-up ------------------------------------------------


def named_zones(cond: Condition) -> str:
    return cond.placeholders["zones"]


def with_way(snapshot: Snapshot, uid: str, way: Way | None) -> Snapshot:
    return with_zone(snapshot, uid, settings=ZoneSettings(way=way))


def with_result(snapshot: Snapshot, uid: str, **changes: Any) -> Snapshot:
    view = next(view for view in snapshot.zones if view.unique_id == uid)
    return with_zone(snapshot, uid, result=replace(view.result, **changes))


def with_allowed(snapshot: Snapshot, uid: str, allowed: bool | None) -> Snapshot:
    view = next(view for view in snapshot.zones if view.unique_id == uid)
    given = replace(view.reading.given, heating_allowed=allowed)
    return with_zone(snapshot, uid, reading=replace(view.reading, given=given))


def with_boiler(snapshot: Snapshot, **changes: Any) -> Snapshot:
    return with_central(snapshot, boiler=replace(snapshot.central.boiler, **changes))


@pytest.mark.parametrize(
    ("ways", "value", "listed"),
    [
        ((Way.TEMPERATURE, Way.PERCENT), False, ""),
        ((Way.TEMPERATURE, None), True, "Zone z2"),
        ((None, None), True, "Zone z1, Zone z2"),
    ],
)
async def test_way_missing_lists_the_zones_nobody_chose_for(
    base: tuple[Snapshot, Settings], ways: tuple[Way | None, ...], value: bool, listed: str
) -> None:
    snapshot, settings = base
    for uid, way in zip(("z1", "z2"), ways, strict=True):
        snapshot = with_way(snapshot, uid, way)
    cond = conds(snapshot, settings)["way_missing"]
    assert cond.value is value
    assert named_zones(cond) == listed
    assert cond.hold == AT_ONCE
    assert not cond.data


async def test_way_missing_counts_a_zone_that_is_off_and_waits_without_vt(
    base: tuple[Snapshot, Settings],
) -> None:
    snapshot, settings = base
    shown = with_way(with_allowed(snapshot, "z2", False), "z2", None)
    assert conds(shown, settings)["way_missing"].value is True
    for gone in (
        with_central(shown, vt_loaded=False),
        replace(shown, registration=Registration.WAITING),
        None,
    ):
        assert conds(gone, settings)["way_missing"].value is None


@pytest.mark.parametrize(
    ("power", "missing"),
    [
        (1000.0, False),
        (20.0, False),
        (1e7, False),
        (12e6, True),
        (19.9, True),
        (0.0, True),
        (-5.0, True),
        (math.nan, True),
        (None, True),
    ],
    ids=repr,
)
async def test_power_missing_by_the_power_of_one_of_two_zones(
    base: tuple[Snapshot, Settings], power: float | None, missing: bool
) -> None:
    snapshot, settings = base
    cond = conds(with_zone(snapshot, "z2", power_w=power), settings)["power_missing"]
    assert cond.value is missing
    assert named_zones(cond) == ("Zone z2" if missing else "")
    assert cond.hold == VT_HOLD


async def test_power_missing_needs_two_zones_and_does_not_wait_for_vt(
    base: tuple[Snapshot, Settings],
) -> None:
    snapshot, settings = base
    bare = with_zone(with_zone(snapshot, "z1", power_w=None), "z2", power_w=None)
    for shown in (
        bare,
        with_central(bare, vt_loaded=False),
        replace(bare, registration=Registration.WAITING),
        with_allowed(bare, "z2", False),
    ):
        cond = conds(shown, settings)["power_missing"]
        assert cond.value is True
        assert named_zones(cond) == "Zone z1, Zone z2"
    one = replace(bare, zones=bare.zones[:1], decision=replace(bare.decision, zones={}))
    assert conds(one, settings)["power_missing"].value is False
    assert conds(bare, settings, failed=True)["power_missing"].value is None
    assert conds(None, settings)["power_missing"].value is None


@pytest.mark.parametrize(
    ("chosen", "power", "missing"),
    [
        (ZoneSettings(way=Way.PERCENT), None, True),
        (ZoneSettings(way=Way.PERCENT), 19.9, True),
        (ZoneSettings(way=Way.PERCENT), 1000.0, False),
        (ZoneSettings(way=Way.PERCENT, own=300.0), None, True),
        (ZoneSettings(way=Way.PERCENT, own=300.0), 1000.0, False),
        (ZoneSettings(way=Way.PERCENT, may_call=False), None, True),
        (ZoneSettings(way=Way.TEMPERATURE), None, False),
        (ZoneSettings(way=Way.TEMPERATURE, own=0.3), None, False),
        (ZoneSettings(), None, False),
    ],
    ids=[
        "percent",
        "percent-too-small",
        "percent-with-power",
        "percent-from-x",
        "percent-from-x-with-power",
        "percent-helps",
        "temperature",
        "temperature-own-limit",
        "no-way",
    ],
)
async def test_one_zone_alone_needs_a_power_only_by_power(
    base: tuple[Snapshot, Settings], chosen: ZoneSettings, power: float | None, missing: bool
) -> None:
    """Among one zone there is no middle, so by temperature its power says nothing; by power it
    asks for no watts without one, whatever is written in for it."""
    snapshot, settings = base
    one = replace(snapshot, zones=snapshot.zones[:1], decision=replace(snapshot.decision, zones={}))
    found = conds(with_zone(one, "z1", settings=chosen, power_w=power), settings)
    needed = found["power_needed"]
    assert needed.key is IssueKey.POWER_NEEDED
    assert needed.value is missing
    assert named_zones(needed) == ("Zone z1" if missing else "")
    assert needed.hold == VT_HOLD
    assert not needed.data
    assert found["power_missing"].value is False


@pytest.mark.parametrize("power", [None, 19.9, 0.0, math.nan, 12e6], ids=repr)
@pytest.mark.parametrize(
    ("z1", "z2", "needed", "others"),
    [
        (ZoneSettings(way=Way.PERCENT), ZoneSettings(way=Way.TEMPERATURE), "Zone z1", "Zone z2"),
        (ZoneSettings(way=Way.PERCENT), ZoneSettings(way=Way.PERCENT), "Zone z1, Zone z2", ""),
        (
            ZoneSettings(way=Way.PERCENT, own=300.0),
            ZoneSettings(way=Way.PERCENT),
            "Zone z1, Zone z2",
            "",
        ),
        (ZoneSettings(way=Way.PERCENT, may_call=False), ZoneSettings(), "Zone z1", ""),
        (ZoneSettings(way=Way.TEMPERATURE, own=0.3), ZoneSettings(), "", "Zone z1"),
    ],
    ids=["one-of-each", "both-together", "one-from-x", "helps", "no-way-is-neither"],
)
async def test_the_two_repairs_of_the_power_share_the_zones_between_them(
    base: tuple[Snapshot, Settings],
    z1: ZoneSettings,
    z2: ZoneSettings,
    needed: str,
    others: str,
    power: float | None,
) -> None:
    """Each zone without a power is told once: by power, that it starts no boiler; by
    temperature, that it counts for more or less than it should."""
    snapshot, settings = base
    shown = with_zone(snapshot, "z1", settings=z1, power_w=power)
    found = conds(with_zone(shown, "z2", settings=z2, power_w=power), settings)
    for key, listed in (("power_needed", needed), ("power_missing", others)):
        assert found[key].value is bool(listed), key
        assert named_zones(found[key]) == listed


async def test_power_needed_does_not_wait_for_vt(base: tuple[Snapshot, Settings]) -> None:
    """The power is read from VT's entries, whether VT runs or not."""
    snapshot, settings = base
    bare = with_zone(with_way(snapshot, "z1", Way.PERCENT), "z1", power_w=None)
    for shown in (
        with_central(bare, vt_loaded=False),
        replace(bare, registration=Registration.WAITING),
        with_allowed(bare, "z1", False),
    ):
        cond = conds(shown, settings)["power_needed"]
        assert (cond.value, named_zones(cond)) == (True, "Zone z1")
    assert conds(bare, settings, failed=True)["power_needed"].value is None
    assert conds(None, settings)["power_needed"].value is None


async def test_a_lone_zone_by_per_cent_without_a_power_is_a_repair_until_it_has_one(
    site: IssueSite,
) -> None:
    site.way = Way.PERCENT
    site.healthy_vt()
    site.set_power_threshold("500")
    site.add_zone("z1", title="Alpha", data={"device_power": 1})
    await site.setup()
    site.link("z1")
    await site.advance(SETTLED_S)
    assert site.snap.decision.outcome is not Outcome.HEAT  # it asks, but its watts are not known
    assert "power_needed" not in site.issues()  # VT's hold first
    await site.long(VT_HOLD.raise_s + 2 * LONG_STEP)
    assert site.issue("power_needed").translation_placeholders == {"zones": "Alpha"}
    assert "power_missing" not in site.issues()
    site.set_data("z1", device_power=1000)
    await site.long(VT_HOLD.clear_s + 2 * LONG_STEP)
    assert "power_needed" not in site.issues()
    assert site.snap.decision.outcome is Outcome.HEAT


def with_threshold(snapshot: Snapshot, held: float | None, read: float | None) -> Snapshot:
    """VT's power threshold in watts: the last one read (``held``, None: never) and what its
    number says now (``read``, None: not readable)."""
    central = with_central(snapshot, power_threshold=read, power_threshold_w=read)
    return replace(central, threshold_w=held)


@pytest.mark.parametrize(
    ("held", "read", "value"),
    [
        (0.0, 0.0, True),
        (None, None, True),
        (1000.0, 1000.0, False),
        (0.1, 0.1, False),  # only 0 is off
        (1000.0, None, False),  # not readable now: the last one read stands
    ],
    ids=["off", "never-read", "set", "a-tenth", "held"],
)
async def test_power_threshold_missing_by_what_is_known_of_vts_threshold(
    base: tuple[Snapshot, Settings], held: float | None, read: float | None, value: bool
) -> None:
    snapshot, settings = base
    shown = with_threshold(with_way(snapshot, "z1", Way.PERCENT), held, read)
    cond = conds(shown, settings)["power_threshold_missing"]
    assert cond.key is IssueKey.POWER_THRESHOLD_MISSING
    assert cond.value is value
    assert not cond.data
    if value:
        assert named_zones(cond) == "Zone z1"
        # known to be off: told at once; not read yet: a restart of VT is waited out
        assert cond.hold.raise_s == (VT_HOLD.raise_s if held is None else 0.0)


@pytest.mark.parametrize("threshold", [0.0, None], ids=["off", "never-read"])
@pytest.mark.parametrize(
    ("z1", "z2", "listed"),
    [
        (ZoneSettings(way=Way.PERCENT), ZoneSettings(way=Way.TEMPERATURE), "Zone z1"),
        (ZoneSettings(way=Way.PERCENT), ZoneSettings(way=Way.PERCENT), "Zone z1, Zone z2"),
        (ZoneSettings(way=Way.PERCENT, own=300.0), ZoneSettings(way=Way.PERCENT), "Zone z2"),
        (ZoneSettings(way=Way.PERCENT, may_call=False), ZoneSettings(), "Zone z1"),
        (ZoneSettings(way=Way.PERCENT, own=300.0), ZoneSettings(way=Way.TEMPERATURE), ""),
        (ZoneSettings(way=Way.TEMPERATURE), ZoneSettings(way=Way.TEMPERATURE, own=0.3), ""),
        (ZoneSettings(), ZoneSettings(), ""),
    ],
    ids=["one", "both", "x-is-left-out", "may-not-call", "x-alone", "temperature", "no-way"],
)
async def test_power_threshold_missing_lists_the_zones_that_stand_on_it(
    base: tuple[Snapshot, Settings],
    z1: ZoneSettings,
    z2: ZoneSettings,
    listed: str,
    threshold: float | None,
) -> None:
    snapshot, settings = base
    shown = with_zone(with_zone(snapshot, "z1", settings=z1), "z2", settings=z2)
    cond = conds(with_threshold(shown, threshold, threshold), settings)["power_threshold_missing"]
    assert cond.value is bool(listed)
    assert named_zones(cond) == listed


async def test_power_threshold_missing_is_unknown_without_an_evaluation(
    base: tuple[Snapshot, Settings],
) -> None:
    snapshot, settings = base
    shown = with_threshold(with_way(snapshot, "z1", Way.PERCENT), 0.0, 0.0)
    assert conds(None, settings)["power_threshold_missing"].value is None
    assert conds(shown, settings, failed=True)["power_threshold_missing"].value is None


BY_THRESHOLD = ZoneSettings(way=Way.PERCENT)


def high(snapshot: Snapshot, settings: Settings) -> Condition:
    return conds(snapshot, settings)["power_threshold_high"]


@pytest.mark.parametrize(
    ("threshold", "value"),
    [
        (2001.0, True),
        (500_000.0, True),  # 500 W as VT shows it in kW, not converted
        (2000.0, False),  # reached exactly, with both at full power
        (2000.0 * (1 + 0.5e-6), False),  # as near as the core takes for reached
        (2000.0 * (1 + 3e-6), True),
        (1999.0, False),
        (0.0, False),  # off: another repair tells it
        (None, None),  # never read
    ],
)
async def test_power_threshold_high_by_the_watts_of_all_the_zones(
    base: tuple[Snapshot, Settings], threshold: float | None, value: bool | None
) -> None:
    """Both zones have 1000 W and stand on VT's threshold."""
    snapshot, settings = base
    shown = with_way(with_way(snapshot, "z1", Way.PERCENT), "z2", Way.PERCENT)
    cond = high(with_threshold(shown, threshold, threshold), settings)
    assert cond.key is IssueKey.POWER_THRESHOLD_HIGH
    assert cond.value is value
    assert cond.hold == VT_HOLD
    assert not cond.data
    if value:
        assert dict(cond.placeholders) == {
            "zones": "Zone z1, Zone z2",
            "power": "2000",
            "threshold": f"{math.ceil(threshold - 1e-6)}",  # a limit is shown rounded up
        }


@pytest.mark.parametrize(
    ("changes", "value", "listed", "power"),
    [
        ({"settings": BY_THRESHOLD}, True, "Zone z1, Zone z2", "2000"),
        ({"settings": BY_THRESHOLD, "power_w": 1499.0}, True, "Zone z1, Zone z2", "2499"),
        ({"settings": BY_THRESHOLD, "power_w": 1500.0}, True, "Zone z1, Zone z2", "2500"),
        ({"settings": BY_THRESHOLD, "power_w": 2000.0}, False, None, None),
        ({"settings": replace(BY_THRESHOLD, may_call=False)}, True, "Zone z1, Zone z2", "2000"),
        # zones by temperature have no say: the zones by power are judged alone
        ({"settings": ZoneSettings(way=Way.TEMPERATURE)}, True, "Zone z1", "1000"),
        (
            {"settings": ZoneSettings(way=Way.TEMPERATURE), "has_percent": False},
            True,
            "Zone z1",
            "1000",
        ),
        ({"settings": replace(BY_THRESHOLD, own=300.0)}, False, None, None),
        ({"settings": BY_THRESHOLD, "power_w": None}, False, None, None),
        ({"settings": BY_THRESHOLD, "power_w": 19.9}, False, None, None),
        ({"settings": BY_THRESHOLD, "power_w": math.nan}, False, None, None),
        # these never call: neither their way nor their watts are in the sum
        ({"settings": ZoneSettings(), "power_w": 9000.0}, True, "Zone z1", "1000"),
        ({"settings": ZoneSettings(), "power_w": None}, True, "Zone z1", "1000"),
        (
            {"settings": BY_THRESHOLD, "power_w": 9000.0, "has_percent": False},
            True,
            "Zone z1",
            "1000",
        ),
        (
            {"settings": replace(BY_THRESHOLD, own=300.0), "has_percent": False},
            True,
            "Zone z1",
            "1000",
        ),
        # not known whether it says how much it asks for: it may call
        (
            {"settings": BY_THRESHOLD, "power_w": 9000.0, "has_percent": None},
            False,
            None,
            None,
        ),
    ],
    ids=[
        "both",
        "one-short",
        "more-but-not-enough",
        "enough",
        "helps",
        "temperature",
        "temperature-no-percentage",
        "x",
        "no-power",
        "power-too-small",
        "power-nan",
        "no-way",
        "no-way-no-power",
        "no-percentage",
        "x-no-percentage",
        "percentage-unknown",
    ],
)
async def test_power_threshold_high_only_where_nothing_else_can_start_the_boiler(
    base: tuple[Snapshot, Settings],
    changes: dict[str, Any],
    value: bool,
    listed: str | None,
    power: str | None,
) -> None:
    """z1 stands on VT's threshold of 2600 W with its 1000 W; z2 as given."""
    snapshot, settings = base
    shown = with_threshold(with_way(snapshot, "z1", Way.PERCENT), 2600.0, 2600.0)
    cond = high(with_zone(shown, "z2", **changes), settings)
    assert cond.value is value
    if value:
        assert dict(cond.placeholders) == {"zones": listed, "power": power, "threshold": "2600"}


HELPER = ZoneSettings(way=Way.TEMPERATURE, may_call=False)


@pytest.mark.parametrize(
    "other", [HELPER, ZoneSettings(way=Way.TEMPERATURE)], ids=["helps", "calls"]
)
@pytest.mark.parametrize(
    ("threshold", "value"), [(1001.0, True), (9000.0, True), (1000.0, False), (999.0, False)]
)
async def test_power_threshold_high_in_a_home_with_zones_by_temperature_too(
    base: tuple[Snapshot, Settings], threshold: float, value: bool, other: ZoneSettings
) -> None:
    """z1 calls by power with its 1000 W; z2 by temperature adds nothing to that sum."""
    snapshot, settings = base
    shown = with_zone(with_way(snapshot, "z1", Way.PERCENT), "z2", settings=other)
    cond = high(with_threshold(shown, threshold, threshold), settings)
    assert cond.value is value
    if value:
        assert cond.placeholders["zones"] == "Zone z1"
        assert cond.placeholders["power"] == "1000"


HELPS_BY_POWER = replace(BY_THRESHOLD, may_call=False)


@pytest.mark.parametrize(
    ("powers", "helps", "threshold", "value", "most"),
    [
        # a zone that never calls alone counts for no more than the others together
        ((300.0, 2000.0), (False, True), 1500.0, True, "600"),
        ((300.0, 2000.0), (False, True), 601.0, True, "600"),
        ((300.0, 2000.0), (False, True), 600.0, False, None),
        ((300.0, 2000.0), (False, False), 1500.0, False, None),
        ((2000.0, 300.0), (False, True), 1500.0, False, None),
        ((1000.0, 1000.0), (True, True), 2000.0, False, None),
        ((300.0, 2000.0), (True, True), 1500.0, True, "600"),
    ],
)
async def test_power_threshold_high_counts_a_helper_as_the_core_does(
    base: tuple[Snapshot, Settings],
    powers: tuple[float, float],
    helps: tuple[bool, bool],
    threshold: float,
    value: bool,
    most: str | None,
) -> None:
    snapshot, settings = base
    shown = with_threshold(snapshot, threshold, threshold)
    for name, power, helper in zip(("z1", "z2"), powers, helps, strict=True):
        chosen = HELPS_BY_POWER if helper else BY_THRESHOLD
        shown = with_zone(shown, name, settings=chosen, power_w=power)
    cond = high(shown, settings)
    assert cond.value is value
    if value:
        assert cond.placeholders["power"] == most


@pytest.mark.parametrize(
    ("other", "value"),
    [(ZoneSettings(way=Way.TEMPERATURE), False), (HELPER, True), (ZoneSettings(), True)],
    ids=["calls", "helps", "no-way"],
)
async def test_power_threshold_high_leaves_a_helper_alone_where_another_zone_calls(
    base: tuple[Snapshot, Settings], other: ZoneSettings, value: bool
) -> None:
    """The only zone by power is never to call alone: that is what was chosen, unless nothing in
    the home can start the boiler."""
    snapshot, settings = base
    shown = with_zone(snapshot, "z1", settings=HELPS_BY_POWER, power_w=9000.0)
    cond = high(with_threshold(with_zone(shown, "z2", settings=other), 350.0, 350.0), settings)
    assert cond.value is value
    if value:
        assert cond.placeholders["power"] == "0"


async def test_power_threshold_high_needs_a_zone_that_stands_on_it(
    base: tuple[Snapshot, Settings],
) -> None:
    snapshot, settings = base
    shown = with_threshold(snapshot, 1e6, 1e6)
    for way in (None, Way.TEMPERATURE):
        assert high(with_way(with_way(shown, "z1", way), "z2", way), settings).value is False
    empty = replace(shown, zones=(), decision=replace(shown.decision, zones={}))
    assert high(empty, settings).value is False


async def test_power_threshold_high_goes_by_the_threshold_held_and_waits_for_vt(
    base: tuple[Snapshot, Settings],
) -> None:
    snapshot, settings = base
    both = with_way(with_way(snapshot, "z1", Way.PERCENT), "z2", Way.PERCENT)
    shown = with_threshold(both, 2500.0, None)
    assert high(shown, settings).value is True  # not readable now: the last one stands
    assert high(with_threshold(both, 1500.0, 1.5e6), settings).value is False  # its unit alone
    for gone in (
        with_central(shown, vt_loaded=False),
        replace(shown, registration=Registration.WAITING),
        None,
    ):
        assert conds(gone, settings)["power_threshold_high"].value is None
    assert conds(shown, settings, failed=True)["power_threshold_high"].value is None


async def percent_house(site: IssueSite, state: str, unit: str | None = "W") -> None:
    """Two counted zones by per cent, Alpha asking with 1000 W, Beta quiet, and a third by per
    cent that VT does not count; VT's power threshold as given."""
    site.way = Way.PERCENT
    site.healthy_vt()
    site.set_power_threshold(state, unit)
    site.add_zone("z1", title="Alpha")
    site.add_zone("z2", title="Beta", **NO_ASK)
    site.add_zone("z3", title="Gamma", counted=False)
    await site.setup()
    for uid in ("z1", "z2"):
        site.link(uid)
    await site.advance(SETTLED_S)


async def store_zones(site: IssueSite, **records: dict[str, Any]) -> None:
    assert site.entry is not None
    site.hass.config_entries.async_update_entry(site.entry, options={"zones": records})
    await site.hass.async_block_till_done()


async def test_a_power_threshold_that_is_off_is_told_at_once(site: IssueSite) -> None:
    await percent_house(site, "0")
    issue = site.issue("power_threshold_missing")
    assert issue.translation_placeholders == {"zones": "Alpha, Beta"}  # Gamma is not counted
    assert issue.translation_key == "power_threshold_missing"
    assert not issue.is_fixable
    assert not entity_ids_in(issue)
    # Alpha asks for everything with its valve open: without a threshold it starts nothing
    assert site.snap.decision.outcome is not Outcome.HEAT
    assert site.runtime.failed is False


@pytest.mark.parametrize(
    ("state", "unit"),
    [("unavailable", "W"), ("nan", "W"), ("400", None), ("400", "MW")],
    ids=["unavailable", "nan", "no-unit", "megawatts"],
)
async def test_a_power_threshold_never_read_is_told_only_after_the_hold(
    site: IssueSite, state: str, unit: str | None
) -> None:
    await percent_house(site, state, unit)
    await site.advance(VT_HOLD.raise_s - SETTLED_S - 2 * 60)
    assert "power_threshold_missing" not in site.issues()
    await site.advance(2 * 2 * 60)
    assert site.issue("power_threshold_missing").translation_placeholders == {
        "zones": "Alpha, Beta"
    }
    assert site.snap.decision.outcome is not Outcome.HEAT
    site.set_power_threshold("400")
    await site.long(VT_HOLD.clear_s + 2 * LONG_STEP)
    assert "power_threshold_missing" not in site.issues()
    assert site.snap.decision.outcome is Outcome.HEAT


async def test_a_power_threshold_read_once_stands_while_it_cannot_be_read(
    site: IssueSite,
) -> None:
    await percent_house(site, "400")
    assert site.snap.decision.outcome is Outcome.HEAT
    site.set_power_threshold("unavailable")
    await site.long(VT_HOLD.raise_s + 3 * LONG_STEP)
    assert "power_threshold_missing" not in site.issues()
    assert site.snap.decision.outcome is Outcome.HEAT


@pytest.mark.parametrize("change", ["threshold", "kilowatts", "own watts", "way", "not counted"])
async def test_the_repair_of_the_power_threshold_goes_whichever_way_it_is_set_right(
    site: IssueSite, change: str
) -> None:
    await percent_house(site, "0")
    assert "power_threshold_missing" in site.issues()
    if change == "threshold":
        site.set_power_threshold("400")
    elif change == "kilowatts":
        site.set_power_threshold("0.4", "kW")
    elif change == "own watts":
        own = {"way": "percent", "start_by": "alone_from", "own_w": 300.0}
        await store_zones(site, z1=own, z2=own)
    elif change == "way":
        await store_zones(site, z1={"way": "temperature"}, z2={"way": "temperature"})
    else:
        site.set_counted("z1", False)
        site.set_counted("z2", False)
    await site.long(VT_HOLD.clear_s + 2 * LONG_STEP)
    assert "power_threshold_missing" not in site.issues()
    heats = site.snap.decision.outcome is Outcome.HEAT
    assert heats is (change != "not counted")  # Alpha asks, and now it can start the boiler


async def test_the_repair_of_the_power_threshold_renews_its_zones(site: IssueSite) -> None:
    await percent_house(site, "0")
    assert site.issue("power_threshold_missing").translation_placeholders == {
        "zones": "Alpha, Beta"
    }
    own = {"way": "percent", "start_by": "alone_from", "own_w": 300.0}
    await store_zones(site, z1=own, z2={"way": "percent"})
    await site.advance(120, step=60)
    assert site.issue("power_threshold_missing").translation_placeholders == {"zones": "Beta"}
    site.set_counted("z3", True)
    await store_zones(site, z1={"way": "percent"}, z2={"way": "percent"}, z3={"way": "percent"})
    await site.advance(120, step=60)
    assert site.issue("power_threshold_missing").translation_placeholders == {
        "zones": "Alpha, Beta, Gamma"
    }


@pytest.mark.parametrize(
    ("state", "unit", "told"),
    [
        ("2500", "W", "2500"),
        ("2.5", "kW", "2500"),
        ("500", "kW", "500000"),
        ("2000", "W", None),
        ("2", "kW", None),
        ("0", "W", None),
        ("unavailable", "W", None),
    ],
)
async def test_a_power_threshold_out_of_reach_is_told_after_the_hold(
    site: IssueSite, state: str, unit: str, told: str | None
) -> None:
    await percent_house(site, state, unit)  # Alpha and Beta, 1000 W each; Gamma is not counted
    await site.advance(VT_HOLD.raise_s - SETTLED_S - 2 * 60)
    assert "power_threshold_high" not in site.issues()
    await site.advance(2 * 2 * 60)
    assert ("power_threshold_high" in site.issues()) is (told is not None)
    assert site.runtime.failed is False
    if told is None:
        return
    issue = site.issue("power_threshold_high")
    assert issue.translation_key == "power_threshold_high"
    assert issue.translation_placeholders == {
        "zones": "Alpha, Beta",
        "power": "2000",
        "threshold": told,
    }
    assert not issue.is_fixable
    assert not entity_ids_in(issue)
    assert site.snap.decision.outcome is not Outcome.HEAT  # Alpha asks for all of its power


@pytest.mark.parametrize("change", ["threshold", "power", "own watts", "way"])
async def test_the_repair_of_a_threshold_out_of_reach_goes_whichever_way_it_is_set_right(
    site: IssueSite, change: str
) -> None:
    await percent_house(site, "2500")
    await site.long(VT_HOLD.raise_s + 2 * LONG_STEP)
    assert "power_threshold_high" in site.issues()
    if change == "threshold":
        site.set_power_threshold("1000")
    elif change == "power":
        site.set_data("z1", device_power=2600)
    else:
        by_temperature = {"way": "temperature"}
        own = {"way": "percent", "start_by": "alone_from", "own_w": 300.0}
        if change == "own watts":
            await store_zones(site, z1=own, z2={"way": "percent"})
        else:
            await store_zones(site, z1=by_temperature, z2=by_temperature)
    await site.long(VT_HOLD.clear_s + 2 * LONG_STEP)
    assert "power_threshold_high" not in site.issues()
    assert site.snap.decision.outcome is Outcome.HEAT


async def test_a_threshold_out_of_reach_is_told_anew_once_its_numbers_change(
    site: IssueSite,
) -> None:
    await percent_house(site, "2500")
    await site.long(VT_HOLD.raise_s + 2 * LONG_STEP)

    def shown() -> tuple[str, str, str, bool]:
        issue = site.issue("power_threshold_high")
        told = issue.translation_placeholders or {}
        return told["zones"], told["power"], told["threshold"], issue.dismissed_version is not None

    site.ignore("power_threshold_high")
    await site.advance(600, step=60)
    assert shown() == ("Alpha, Beta", "2000", "2500", True)  # nothing changed: it stays ignored
    site.set_power_threshold("3000")
    await site.advance(120, step=60)
    assert shown() == ("Alpha, Beta", "2000", "3000", False)
    site.ignore("power_threshold_high")
    site.set_data("z2", device_power=1200)
    await site.advance(120, step=60)
    assert shown() == ("Alpha, Beta", "2200", "3000", False)
    site.ignore("power_threshold_high")
    site.set_counted("z2", False)
    await site.advance(120, step=60)
    assert shown() == ("Alpha", "1000", "3000", False)


async def test_a_threshold_whose_unit_alone_changes_is_never_told_as_out_of_reach(
    site: IssueSite,
) -> None:
    await percent_house(site, "500")
    assert site.snap.decision.outcome is Outcome.HEAT
    site.set_power_threshold("500", "kW")
    await site.long(VT_HOLD.raise_s + 3 * LONG_STEP)
    assert "power_threshold_high" not in site.issues()
    assert site.snap.decision.outcome is Outcome.HEAT


async def test_a_zone_that_needs_a_power_is_told_anew_when_another_joins_it(
    site: IssueSite,
) -> None:
    await percent_house(site, "1000")
    site.set_data("z1", device_power=1)
    await site.long(VT_HOLD.raise_s + 2 * LONG_STEP)
    assert site.issue("power_needed").translation_placeholders == {"zones": "Alpha"}
    site.ignore("power_needed")
    await site.advance(600, step=60)
    assert site.issue("power_needed").dismissed_version is not None
    site.set_data("z2", device_power=None)
    await site.advance(120, step=60)
    issue = site.issue("power_needed")
    assert issue.translation_placeholders == {"zones": "Alpha, Beta"}
    assert issue.dismissed_version is None
    assert not entity_ids_in(issue)
    assert "power_missing" not in site.issues()


async def test_an_ignored_power_missing_does_not_hide_a_zone_that_can_no_longer_call(
    site: IssueSite,
) -> None:
    """Alpha has no power. By temperature it only counts as a middle zone, and the user has
    ignored that; switched to per cent it starts no boiler, which is told anew."""
    site.healthy_vt()
    site.set_power_threshold("500")
    site.add_zone("z1", title="Alpha", data={"device_power": 1})
    site.add_zone("z2", title="Beta", **NO_ASK)
    await site.setup()
    site.link("z1")
    site.link("z2")
    await site.long(VT_HOLD.raise_s + 2 * LONG_STEP)
    assert site.issue("power_missing").translation_placeholders == {"zones": "Alpha"}
    assert "power_needed" not in site.issues()
    assert site.snap.decision.outcome is Outcome.HEAT
    site.ignore("power_missing")
    await store_zones(site, z1={"way": "percent"}, z2={"way": "temperature"})
    await site.long(VT_HOLD.raise_s + 2 * LONG_STEP)
    issue = site.issue("power_needed")
    assert issue.translation_placeholders == {"zones": "Alpha"}
    assert issue.dismissed_version is None
    assert "power_missing" not in site.issues()


@pytest.mark.parametrize("way", [Way.TEMPERATURE, Way.PERCENT])
@pytest.mark.parametrize(
    ("data", "told"),
    [
        ({"device_power": 1000}, False),
        ({"device_power": 1.5, UNIT_KEY: "kW"}, False),
        ({"device_power": 20}, False),
        ({"device_power": 12000, UNIT_KEY: "kW"}, True),
        ({"device_power": 19.9}, True),
        ({"device_power": 1}, True),
        ({"device_power": 1, UNIT_KEY: "kW"}, True),
        ({"device_power": None}, True),
        ({"device_power": 0}, True),
        ({"device_power": -100}, True),
        ({"device_power": "1000"}, True),
        ({"device_power": math.nan}, True),
    ],
    ids=repr,
)
async def test_a_missing_power_is_read_from_what_vts_entry_holds(
    site: IssueSite, data: dict[str, Any], told: bool, way: Way
) -> None:
    key, other = "power_missing", "power_needed"
    if way is Way.PERCENT:
        key, other = other, key
    site.way = way
    site.healthy_vt()
    site.add_zone("z1", title="Alpha")
    site.add_zone("z2", title="Beta", data=data, **NO_ASK)
    await site.setup()
    site.link("z1")
    site.link("z2")
    await site.long(VT_HOLD.raise_s + 2 * LONG_STEP)
    assert (key in site.issues()) is told
    assert other not in site.issues()
    if told:
        issue = site.issue(key)
        assert dict(issue.translation_placeholders or {}) == {"zones": "Beta"}
        assert not issue.is_fixable
        assert not entity_ids_in(issue)
    assert site.runtime.failed is False


async def test_power_missing_renews_its_names_and_stays_ignored(site: IssueSite) -> None:
    site.healthy_vt()
    site.add_zone("z1", title="Alpha", data={"device_power": None})
    site.add_zone("z2", title="Beta", data={"device_power": None}, **NO_ASK)
    await site.setup()
    site.link("z1")
    site.link("z2")
    await site.long(VT_HOLD.raise_s + 2 * LONG_STEP)
    assert site.issue("power_missing").translation_placeholders == {"zones": "Alpha, Beta"}
    site.ignore("power_missing")
    site.events.clear()
    site.set_data("z2", device_power=800)
    await site.advance(120, step=60)
    issue = site.issue("power_missing")
    assert issue.translation_placeholders == {"zones": "Alpha"}
    assert issue.dismissed_version is not None
    assert ("remove", "power_missing") not in site.events


@pytest.mark.parametrize(
    ("delay", "value"), [(0.0, True), (None, True), (1.0, False), (600.0, False)]
)
async def test_no_valve_time_by_vts_activation_delay(
    base: tuple[Snapshot, Settings], delay: float | None, value: bool
) -> None:
    snapshot, settings = base
    shown = with_boiler(snapshot, delay_s=delay)
    cond = conds(shown, settings, control=ACTIVE_VIEW)["no_valve_time"]
    assert cond.value is value
    assert cond.hold == VT_HOLD


async def test_no_valve_time_waits_for_what_it_does_not_know(
    base: tuple[Snapshot, Settings],
) -> None:
    snapshot, settings = base
    zero = with_boiler(snapshot, delay_s=0.0)
    unread = with_boiler(snapshot, delay_s=None, activate=None, deactivate=None)

    def value(shown: Snapshot | None, control: ControlView | None) -> bool | None:
        return conds(shown, settings, control=control)["no_valve_time"].value

    assert value(unread, ACTIVE_VIEW) is None
    assert value(zero, VIEWS[ControlState.WAITING]) is None
    assert value(zero, None) is None
    assert value(with_central(zero, vt_loaded=False), ACTIVE_VIEW) is None
    for state in (ControlState.TAKEN, ControlState.UNSUPPORTED, ControlState.NOT_CONFIGURED):
        assert value(zero, VIEWS[state]) is False  # VT decides alone: nothing of the plugin's


@pytest.mark.parametrize(("delay", "told"), [(0, True), (ABSENT, True), (1, False), (600, False)])
async def test_no_valve_time_is_a_repair_while_vt_gives_the_valves_no_time(
    site: IssueSite, delay: Any, told: bool
) -> None:
    site.valve_s = 0.0 if delay is ABSENT else delay
    site.healthy_vt()
    site.add_zone("z1")
    site.add_zone("z2", **NO_ASK)
    site.set_valve_time(delay)
    await site.setup()
    site.link("z1")
    site.link("z2")
    await site.long(VT_HOLD.raise_s + 2 * LONG_STEP)
    assert ("no_valve_time" in site.issues()) is told
    if not told:
        return
    site.ignore("no_valve_time")
    await site.long(VT_HOLD.raise_s)
    assert site.issue("no_valve_time").dismissed_version is not None
    site.set_valve_time(60)
    await site.long(VT_HOLD.clear_s + 2 * LONG_STEP)
    assert "no_valve_time" not in site.issues()


@pytest.mark.parametrize(
    ("way", "has_percent", "value"),
    [
        (Way.PERCENT, True, False),
        (Way.PERCENT, False, True),
        (Way.PERCENT, None, None),
        (Way.TEMPERATURE, True, False),
        (Way.TEMPERATURE, False, False),
        (Way.TEMPERATURE, None, False),
        (None, False, False),
    ],
)
async def test_no_percent_by_the_way_and_what_the_thermostat_gives(
    base: tuple[Snapshot, Settings], way: Way | None, has_percent: bool | None, value: bool | None
) -> None:
    snapshot, settings = base
    shown = with_zone(with_way(snapshot, "z1", way), "z1", has_percent=has_percent)
    cond = conds(shown, settings)[ZONE_NO_PERCENT + "z1"]
    assert cond.value is value
    assert cond.key is IssueKey.ZONE_NO_PERCENT
    assert dict(cond.placeholders) == {"zone": "Zone z1"}
    assert cond.hold == VT_HOLD


@pytest.mark.parametrize("changed_in", ["plugin", "vt"])
async def test_a_zone_by_per_cent_without_one_is_a_repair_until_either_side_is_set_right(
    site: IssueSite, changed_in: str
) -> None:
    site.way = Way.PERCENT
    site.healthy_vt()
    site.add_zone("z1", data={TYPE_KEY: "thermostat_over_climate"})
    site.add_zone("z2", **NO_ASK)
    await site.setup()
    site.link("z1")
    site.link("z2")
    await site.long(VT_HOLD.raise_s + 2 * LONG_STEP)
    assert ZONE_NO_PERCENT + "z1" in site.issues()
    assert ZONE_NO_PERCENT + "z2" not in site.issues()
    if changed_in == "plugin":
        assert site.entry is not None
        records = {"z1": {"way": "temperature"}, "z2": {"way": "percent"}}
        site.hass.config_entries.async_update_entry(site.entry, options={"zones": records})
    else:
        site.set_data("z1", auto_regulation_mode="auto_regulation_valve")
    await site.long(VT_HOLD.clear_s + 2 * LONG_STEP)
    assert ZONE_NO_PERCENT + "z1" not in site.issues()


async def test_way_missing_is_told_at_once_and_goes_at_once(site: IssueSite) -> None:
    site.way = None
    site.healthy_vt()
    site.add_zone("z1", title="Alpha")
    site.add_zone("z2", title="Beta", **NO_ASK)
    await site.setup()
    site.link("z1")
    site.link("z2")
    await site.advance(60)
    assert site.issue("way_missing").translation_placeholders == {"zones": "Alpha, Beta"}
    site.ignore("way_missing")
    await site.long(COLD_HOLD.raise_s + 2 * LONG_STEP)
    assert site.issue("way_missing").dismissed_version is not None
    assert ZONE_COLD + "z1" not in site.issues()  # this repair tells of it
    assert site.entry is not None
    chosen = {"z1": {"way": "temperature"}}
    site.hass.config_entries.async_update_entry(site.entry, options={"zones": chosen})
    await site.advance(60)
    issue = site.issue("way_missing")
    assert issue.translation_placeholders == {"zones": "Beta"}
    assert issue.dismissed_version is None  # other names: told anew
    both = {**chosen, "z2": {"way": "percent"}}
    site.hass.config_entries.async_update_entry(site.entry, options={"zones": both})
    await site.advance(60)
    assert "way_missing" not in site.issues()
    site.add_zone("z3", title="Gamma", **NO_ASK)
    site.link("z3")
    await site.advance(60)
    assert site.issue("way_missing").translation_placeholders == {"zones": "Gamma"}


def judged(snapshot: Snapshot, **zones: dict[str, Any]) -> Snapshot:
    for uid, changes in zones.items():
        allowed = changes.pop("allowed", True)
        snapshot = with_result(with_allowed(snapshot, uid, allowed), uid, **changes)
    return snapshot


SHUT = {"opening_known": False, "unsure": False, "blocked": None}
KNOWN = {"opening_known": True, "unsure": False, "blocked": None}
SILENT = {"opening_known": False, "unsure": True, "blocked": None}
OFF = {"allowed": False, "opening_known": False, "unsure": False}
UNREAD = {"allowed": None, "opening_known": False, "unsure": False, "blocked": None}


@pytest.mark.parametrize(
    ("z1", "z2", "value"),
    [
        (SHUT, SHUT, True),
        (SHUT, KNOWN, False),
        (SHUT, OFF, True),
        (OFF, OFF, False),
        (SHUT, SILENT, True),
        (UNREAD, OFF, None),
        (UNREAD, KNOWN, False),
        (SILENT, SILENT, False),
    ],
)
async def test_opening_unknown_by_the_zones_in_use(
    base: tuple[Snapshot, Settings],
    z1: dict[str, Any],
    z2: dict[str, Any],
    value: bool | None,
) -> None:
    snapshot, settings = base
    shown = judged(snapshot, z1=dict(z1), z2=dict(z2))
    cond = conds(shown, settings)["opening_unknown"]
    assert cond.value is value
    assert cond.hold == VT_HOLD


@pytest.mark.parametrize(
    ("z1", "z2", "value"),
    [
        (SILENT, SILENT, True),
        (SILENT, KNOWN, False),
        (SILENT, OFF, True),
        (KNOWN, OFF, False),
        (OFF, OFF, False),
        (SILENT, UNREAD, None),
    ],
)
async def test_all_silent_by_the_zones_in_use(
    base: tuple[Snapshot, Settings],
    z1: dict[str, Any],
    z2: dict[str, Any],
    value: bool | None,
) -> None:
    snapshot, settings = base
    shown = judged(snapshot, z1=dict(z1), z2=dict(z2))
    cond = conds(shown, settings)["all_silent"]
    assert cond.value is value
    assert cond.hold == VT_HOLD


async def test_no_valve_known_is_a_repair_after_fifteen_minutes(site: IssueSite) -> None:
    site.healthy_vt()
    site.add_zone("z1", active=None)
    site.add_zone("z2", active=None, current_temperature=21.0, on_percent=0.0)
    await site.setup()
    site.link("z1")
    site.link("z2")
    await site.advance(VT_HOLD.raise_s - 60, step=60)
    assert "opening_unknown" not in site.issues()
    await site.advance(3 * 60, step=60)
    assert "opening_unknown" in site.issues()
    assert "all_silent" not in site.issues()
    site.fakes["z2"].is_device_active = False
    await site.long(VT_HOLD.clear_s + 2 * LONG_STEP)
    assert "opening_unknown" not in site.issues()


async def test_every_thermometer_silent_is_a_repair_and_goes_once_one_reports(
    site: IssueSite,
) -> None:
    await healthy_house(site)
    site.make_stale("z1")
    site.make_stale("z2")
    await site.advance(VT_HOLD.raise_s - 60, step=60)
    assert "all_silent" not in site.issues()
    await site.advance(5 * 60, step=60)
    assert "all_silent" in site.issues()
    assert "opening_unknown" not in site.issues()
    site.make_fresh("z2")
    await site.advance(VT_HOLD.clear_s + 3 * 60, step=60)
    assert "all_silent" not in site.issues()


# --- a zone far below its setpoint without heat ---------------------------------------------------


@pytest.mark.parametrize(
    ("shortage", "value"),
    [(3.0, True), (2.0, True), (1.9, False), (0.0, False), (-1.0, False), (None, None)],
)
async def test_zone_cold_from_two_kelvin(
    base: tuple[Snapshot, Settings], shortage: float | None, value: bool | None
) -> None:
    snapshot, settings = base
    shown = with_result(replace(snapshot, boiler_on=False), "z1", shortage_k=shortage)
    cond = conds(shown, settings, control=ACTIVE_VIEW)[ZONE_COLD + "z1"]
    assert cond.value is value
    assert cond.key is IssueKey.ZONE_COLD
    assert dict(cond.placeholders) == {"zone": "Zone z1"}
    assert cond.hold == COLD_HOLD


@pytest.mark.parametrize(
    ("on", "boiler_on", "valve", "served"),
    [
        (True, True, True, True),
        (True, True, False, False),
        (True, None, True, False),
        (True, False, True, False),
        (False, True, True, False),
    ],
)
async def test_zone_cold_is_silent_only_while_a_burn_serves_the_zone(
    base: tuple[Snapshot, Settings], on: bool, boiler_on: bool | None, valve: bool, served: bool
) -> None:
    snapshot, settings = base
    shown = with_result(snapshot, "z1", shortage_k=3.0, open=valve)
    decision = replace(shown.decision, state=replace(shown.decision.state, on=on))
    shown = replace(shown, decision=decision, boiler_on=boiler_on)
    cond = conds(shown, settings, control=ACTIVE_VIEW)[ZONE_COLD + "z1"]
    assert cond.value is (not served)


async def test_zone_cold_only_where_the_plugin_decides_and_the_zone_is_in_use(
    base: tuple[Snapshot, Settings],
) -> None:
    snapshot, settings = base
    cold = with_result(replace(snapshot, boiler_on=False), "z1", shortage_k=3.0)

    def value(shown: Snapshot, control: ControlView | None) -> bool | None:
        return conds(shown, settings, control=control)[ZONE_COLD + "z1"].value

    assert value(cold, ACTIVE_VIEW) is True
    assert value(cold, VIEWS[ControlState.TAKEN]) is False
    assert value(cold, VIEWS[ControlState.WAITING]) is None
    assert value(cold, None) is None
    assert value(with_way(cold, "z1", None), ACTIVE_VIEW) is False
    assert value(with_allowed(cold, "z1", False), ACTIVE_VIEW) is False
    assert value(with_allowed(cold, "z1", None), ACTIVE_VIEW) is None
    assert value(with_central(cold, vt_loaded=False), ACTIVE_VIEW) is None


async def test_a_cold_zone_is_told_after_an_hour_and_a_burn_that_serves_it_begins_it_anew(
    site: IssueSite,
) -> None:
    """z1 may not call alone and its valve is shut; z2 has the boiler burning all the while."""
    site.healthy_vt()
    site.add_zone("z1", current_temperature=16.0, active=False)
    site.add_zone("z2")
    alone = {"z1": {"way": "temperature", "may_call": False}}
    await site.setup(options={"zones": alone})
    site.link("z1")
    site.link("z2")
    await site.advance(59 * 60, step=60)
    shortage = site.view("z1").result.shortage_k
    assert shortage is not None
    assert shortage >= VERY_COLD_K
    assert site.snap.boiler_on is True
    assert ZONE_COLD + "z1" not in site.issues()
    await site.advance(3 * 60, step=60)
    assert ZONE_COLD + "z1" in site.issues()
    site.fakes["z1"].is_device_active = True  # its valve opens during the burn
    await site.advance(3 * 60, step=60)
    assert ZONE_COLD + "z1" not in site.issues()
    site.fakes["z1"].is_device_active = False
    await site.advance(58 * 60, step=60)
    assert ZONE_COLD + "z1" not in site.issues()
    await site.advance(5 * 60, step=60)
    assert ZONE_COLD + "z1" in site.issues()


@pytest.mark.parametrize("shown", ["no-snapshot", "failed", "vt-gone", "waiting", "unsupported"])
async def test_every_condition_that_reads_vt_waits_while_vt_cannot_be_read(
    base: tuple[Snapshot, Settings], shown: str
) -> None:
    snapshot, settings = base
    bare = with_zone(with_way(snapshot, "z1", None), "z2", power_w=None)
    snap, failed = {
        "no-snapshot": (None, False),
        "failed": (bare, True),
        "vt-gone": (with_central(bare, vt_loaded=False), False),
        "waiting": (replace(bare, registration=Registration.WAITING), False),
        "unsupported": (replace(bare, registration=Registration.UNSUPPORTED), False),
    }[shown]
    found = conds(snap, settings, failed=failed, control=ACTIVE_VIEW)
    waiting = ["safety_delay_missing", "way_missing", "no_valve_time"]
    waiting += ["opening_unknown", "all_silent"]
    waiting += ["power_threshold_missing", "power_threshold_high"]
    if snap is not None:
        waiting += [prefix + uid for uid in ("z1", "z2") for prefix in ZONE_PREFIXES]
    for iid in waiting:
        assert found[iid].value is None, iid
    # power is read from VT's entries: it waits only where nothing was read at all
    read = snap is not None and not failed
    assert found["power_missing"].value is (True if read else None)
    assert found["power_needed"].value is (False if read else None)


@pytest.mark.parametrize(
    ("problem", "listed"),
    [
        ("zones.z1.own_k", "Zone z1 / own_k"),
        ("zones.z2", "Zone z2"),
        ("zones.gone.own_k", "zones.gone.own_k"),
        ("zones.gone", "zones.gone"),
        ("house.lasts_s", "house.lasts_s"),
    ],
)
async def test_settings_replaced_names_a_zone_by_its_title_where_it_is_known(
    base: tuple[Snapshot, Settings], problem: str, listed: str
) -> None:
    snapshot, settings = base
    cond = conds(snapshot, settings, problems=(problem,))["settings_replaced"]
    assert cond.placeholders["settings"] == listed


# --- the heating held off ------------------------------------------------------------------------

HOLD = "binary_sensor.boiler_hold"
HELD_OPTIONS = {"held_off": {"entity_id": HOLD}}


@pytest.mark.parametrize(
    ("signal", "value"),
    [
        (Signal.UNREADABLE, True),
        (Signal.ON, False),
        (Signal.OFF, False),
        (Signal.NOT_SET, False),
    ],
)
async def test_the_entity_that_cannot_be_read_is_a_condition_of_the_house(
    base: tuple[Snapshot, Settings], signal: Signal, value: bool
) -> None:
    snapshot, settings = base
    picked = replace(settings, held_off=HeldOffParams(entity_id=HOLD))
    cond = conds(replace(snapshot, held_off_signal=signal), picked, control=ACTIVE_VIEW)[
        "held_off_unreadable"
    ]
    assert cond.value is value
    assert cond.hold == Hold(3600.0, 300.0)
    assert not cond.placeholders  # the panel shows the repairs to every user
    assert conds(None, picked)["held_off_unreadable"].value is None


@pytest.mark.parametrize(
    ("held_for_s", "key"),
    [
        (None, IssueKey.ZONE_COLD),
        (0.0, IssueKey.ZONE_COLD),
        (3599.0, IssueKey.ZONE_COLD),
        (3600.0, IssueKey.ZONE_COLD_HELD_OFF),
        (90000.0, IssueKey.ZONE_COLD_HELD_OFF),
    ],
)
async def test_the_cold_zones_text_names_the_hold_after_an_hour_of_it(
    base: tuple[Snapshot, Settings], held_for_s: float | None, key: IssueKey
) -> None:
    snapshot, settings = base
    cold = with_result(replace(snapshot, boiler_on=False), "z1", shortage_k=3.0)
    shown = replace(cold, held_off=held_for_s is not None, held_for_s=held_for_s)
    cond = conds(shown, settings, control=ACTIVE_VIEW)[ZONE_COLD + "z1"]
    assert (cond.value, cond.key, cond.issue_id) == (True, key, ZONE_COLD + "z1")
    assert dict(cond.placeholders) == {"zone": "Zone z1"}
    assert cond.hold == COLD_HOLD


async def test_a_lost_entity_is_told_after_an_hour_and_changes_no_heat(
    site: IssueSite,
) -> None:
    site.healthy_vt()
    site.add_zone("z1")
    await site.setup(options=dict(HELD_OPTIONS))
    site.link("z1")
    await site.advance(59 * 60, step=60)
    assert "held_off_unreadable" not in site.issues()
    assert site.snap.decision.outcome is Outcome.HEAT
    await site.advance(3 * 60, step=60)
    issue = site.issue("held_off_unreadable")
    assert not issue.translation_placeholders
    assert site.snap.decision.outcome is Outcome.HEAT
    set_state(site.hass, HOLD, "off")
    await site.advance(10 * 60, step=60)
    assert "held_off_unreadable" not in site.issues()


async def test_a_zone_cold_through_a_hold_of_an_hour_names_the_hold(site: IssueSite) -> None:
    site.healthy_vt()
    site.add_zone("z1", current_temperature=16.0)
    set_state(site.hass, HOLD, "on")
    await site.setup(options=dict(HELD_OPTIONS))
    site.link("z1")
    await site.advance(63 * 60, step=60)
    issue = site.issue(ZONE_COLD + "z1")
    assert issue.translation_key == "zone_cold_held_off"
    assert issue.translation_placeholders == {"zone": "Zone z1"}
    assert "held_off_unreadable" not in site.issues()


async def test_a_standing_repair_of_a_cold_zone_changes_its_text_with_the_hold(
    site: IssueSite,
) -> None:
    site.healthy_vt()
    site.add_zone("z1", current_temperature=16.0, active=False)
    set_state(site.hass, HOLD, "off")
    await site.setup(options=dict(HELD_OPTIONS))
    site.link("z1")
    await site.advance(63 * 60, step=60)
    assert site.issue(ZONE_COLD + "z1").translation_key == "zone_cold"
    set_state(site.hass, HOLD, "on")
    await site.advance(58 * 60, step=60)
    assert site.issue(ZONE_COLD + "z1").translation_key == "zone_cold"
    await site.advance(4 * 60, step=60)
    assert site.issue(ZONE_COLD + "z1").translation_key == "zone_cold_held_off"
    set_state(site.hass, HOLD, "off")
    await site.advance(60)
    assert site.issue(ZONE_COLD + "z1").translation_key == "zone_cold"
