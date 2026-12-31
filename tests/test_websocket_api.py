"""The command the plugin's widgets in the VTherm Dashboard ask (``.../dashboard``).

The shared answers in ``frontend/tests/fixtures/`` are the contract between this side and the
widgets: each file is one whole answer for one house, the README there says which. The houses are
built here with the same fakes the runtime's tests use (``tests/vt_fakes.py``, ``Home`` of
``tests/test_runtime.py``), the plugin's entry is set up through Home Assistant, and the command is
asked through a real websocket connection; the answer must equal the file, key for key. The
entities of the same moment say the same thing as the answer.

The repairs are raised in Home Assistant's registry before the plugin starts, as it finds them
after a restart (the plugin adopts them): that they are raised by the right holds is the repairs'
own tests' (``tests/test_issues.py``); here only what the command makes of them is tested.

Negative tests: no entry, one not loaded or unloaded, a runtime that has stopped, an extra argument,
a failed evaluation, no snapshot, a snapshot of 119 s, 121 s and −1 s, ignored, foreign and unknown
repairs, wrong figures in the zones' data. Every one asserts what the widget would read: a clear
error, no zone shown as current, no "heat" from data that cannot be read, never a crash, and never
an evaluation, a request to VT or a service call from asking.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field, replace
from datetime import timedelta
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import EVENT_CALL_SERVICE
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_system import US_CUSTOMARY_SYSTEM

from custom_components.vtherm_zone_boiler_demand import runtime as runtime_module
from custom_components.vtherm_zone_boiler_demand import websocket_api
from custom_components.vtherm_zone_boiler_demand.const import DOMAIN
from custom_components.vtherm_zone_boiler_demand.core.answer import ANSWER_MAX_AGE_S
from custom_components.vtherm_zone_boiler_demand.runtime import ZbdRuntime
from tests.test_runtime import Home, set_up_entry
from tests.vt_fakes import (
    THRESHOLD_ENTITIES,
    VT_DOMAIN,
    FakeRuntime,
    FakeValve,
    OtherDecider,
    add_threshold,
    add_vt_entry,
    central_infos,
    reset_vtherm_api_class,
    set_state,
)

FIXTURES = Path(__file__).resolve().parents[1] / "frontend/tests/fixtures"
"""The shared answers: written by the widgets' tests, read here and by them."""
COMMAND = "vtherm_zone_boiler_demand/dashboard"
"""The command's name as the plan states it (§6.1); the widgets send exactly this."""
SETPOINT = 21.0
HORIZON_S = 1800
"""The house is built over this long, then asked: long enough for every wait and every opening."""
TICK_S = 30
SAFETY_DELAY_MIN = 60
"""The safety delay the fake zones carry: a temperature older than this is stale."""
ANSWER_KEYS = {
    "answer",
    "reason",
    "control",
    "unit",
    "zones",
    "others",
    "issues",
    "house",
}
ZONE_KEYS = {
    "id",
    "title",
    "state",
    "role",
    "way",
    "blocked",
    "problem",
    "may_call",
    "member",
    "holds",
    "demand",
    "shortfall",
    "fill",
    "asked_w",
    "power_w",
    "own_limit",
    "own_limit_w",
    "to_end",
    "end_w",
    "temperature",
    "setpoint",
}
HOUSE_KEYS = {"shortage_fill", "asked_w", "threshold_w", "hysteresis_w", "end_w", "ran"}
FIGURE_KEYS = (
    "demand",
    "shortfall",
    "fill",
    "asked_w",
    "power_w",
    "own_limit",
    "own_limit_w",
    "to_end",
    "end_w",
    "temperature",
    "setpoint",
)
VALVE_S = 600
"""VT's activation delay in the fake houses, the longest there is: a start asked in the last minutes
has not reached the boiler yet."""
POWER_W = 1000.0
"""The emitters' power of every zone: all weigh 1, and no repair asks for a power."""
THRESHOLD_W = "150"
"""VT's own power threshold in the houses, watts: a zone of 1000 W by power reaches it by itself
when it asks for 150 W."""
BOILER_HOME: dict[str, Any] = {
    "limit_k": 0.1,
    "end_k": 0.1,
    "lasts_s": 0.0,
    "hysteresis_w": 50.0,
}
"""The home's settings every house sets for itself, so that a shared answer does not move when a
default does."""


@pytest.fixture(autouse=True)
def _fresh_vt_api_class() -> Any:
    reset_vtherm_api_class()
    yield
    reset_vtherm_api_class()


@pytest.fixture
async def home(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> Any:
    """The runtime tests' house (``Home``), on the same frozen day."""
    freezer.move_to("2026-12-18 12:00:00+00:00")
    house = Home(hass, freezer)
    house.way = None  # every house here says itself which way each of its zones has
    yield house
    await house.stop()


# --- the houses of the shared answers ---------------------------------------------------------


@dataclass(frozen=True)
class Z:
    """One VT thermostat of a house, as its fake runtime, its entry and the plugin's record of it
    would be."""

    uid: str
    title: str
    lack: float = 0.0
    """How far below its setpoint, in kelvin (negative: above)."""
    demand: float = 0.1
    """VT's on-percent, 0 to 1."""
    cold_min: int | None = None
    """The lack begins this many whole minutes before the question; None: from the start."""
    valve: str = "open"
    """``"open"``, ``"closed"`` or ``"unknown"``: what VT reports of the emitter."""
    shuts_s: int | None = None
    """VT reports the emitter inactive from this many seconds before the question (open before)."""
    counted: bool = True
    """Ticked as heating from VT's central boiler."""
    mode: str = "heat"
    """``"heat"``, ``"off"`` or ``"window"`` (off because its window is open)."""
    problem: str | None = None
    """``"stale"``, ``"not_ready"`` or ``"unlinked"``: why VT's data cannot be read."""
    way: str | None = "temperature"
    """The zone's way of calling in the plugin's options; None: nobody has chosen one."""
    may_call: bool = True
    own: float | None = None
    """Its own limit written in: kelvin, or watts, as ``way`` says."""
    keep: str | None = None
    power: float = POWER_W
    """Its "Device power" in VT, watts (1: VT's own default, so none is given)."""
    kind: str | None = None
    """``"relay"`` (a thermostat over switches, cycle 20 min) or ``"climate"`` (a thermostat over a
    climate without valve regulation: no percentage, VT reports it heating)."""
    later: tuple[tuple[int, float, float], ...] = ()
    """``(minutes before the question, lack, demand)``: the zone changes then, in turn."""
    infos: dict[str, Any] = field(default_factory=dict)
    """Anything else in the thermostat's merged settings."""
    values: dict[str, Any] = field(default_factory=dict)
    """Anything else in its fake runtime (wrong figures, for the negative tests)."""

    def data(self) -> dict[str, Any]:
        """What the thermostat's config entry says."""
        data: dict[str, Any] = {"device_power": self.power, "power_unit": "W"}
        if self.kind == "relay":
            data |= {"thermostat_type": "thermostat_over_switch", "cycle_min": 20}
        elif self.kind == "climate":
            data["thermostat_type"] = "thermostat_over_climate"
        return data

    def record(self) -> dict[str, Any]:
        """The plugin's stored record of the zone."""
        record: dict[str, Any] = {}
        if self.way is not None:
            record["way"] = self.way
        if self.way == "percent":
            if not self.may_call:
                record["start_by"] = "helps"
            elif self.own is None:
                record["start_by"] = "together"
            else:
                record["start_by"] = "alone_from"
                record["own_w"] = self.own
        else:
            if not self.may_call:
                record["may_call"] = False
            if self.own is not None:
                record["own_k"] = self.own
        if self.keep is not None:
            record["keep"] = self.keep
        return record


@dataclass(frozen=True)
class H:
    """A house: its zones, the plugin's stored options and what VT does."""

    zones: tuple[Z, ...] = ()
    options: dict[str, Any] = field(default_factory=dict)
    """Over the home's settings above and the zones' records."""
    unit: str = "°C"
    threshold: str = THRESHOLD_W
    """The state of VT's own power threshold; ``"0"`` is off."""
    threshold_unit: str = "W"
    taken: bool = False
    """Another decider has VT's one place."""
    asked: bool = True
    """VT asks the plugin (it does not while it is starting)."""
    repairs: tuple[tuple[str, str, dict[str, str]], ...] = ()
    """The repairs raised before the start: ``(issue id, translation key, placeholders)``."""
    fail_for_s: int = 0
    """The evaluation fails for this long at the end (the last answer stands for a while)."""
    recover_s: int = 0
    """With ``fail_for_s``: the evaluation works again this long before the question, so the plugin
    judges again but is not trusted yet (its answer is ``defer``) while the zones can be read."""
    others: tuple[str, ...] = ()
    """VT thermostats not ticked for the central boiler, by entry id."""
    horizon_s: int = HORIZON_S
    runs: bool = False
    """VT asks early and its activation delay ends, so that the boiler has run."""
    held: str | None = None
    """The entity that holds the heating off: off at first, on from half of the time on."""


def options_of(house: H) -> dict[str, Any]:
    """The stored options of a house: the home's settings, the zones' records, then its own."""
    records = {zone.uid: zone.record() for zone in house.zones if zone.record()}
    given = house.options
    return {
        **given,
        "house": {**BOILER_HOME, **given.get("house", {})},
        "zones": {**records, **given.get("zones", {})},
    }


NO_FIGURES: dict[str, Any] = {"has_prop": False, "target_temperature": None}
"""A thermostat whose VT gives no demand and no setpoint: the zone shows neither figure."""
REPAIR_ZERO: tuple[str, str, dict[str, str]] = ("thresholds_zero", "thresholds_zero", {})


def unreadable_repair(uid: str, key: str, title: str) -> tuple[str, str, dict[str, str]]:
    return (f"zone_unreadable_{uid}", key, {"zone": title})


HEATED = H(
    zones=(Z("entry-living", "Living room", lack=1.2, demand=0.97),),
    others=("entry-garage",),
    repairs=(REPAIR_ZERO,),
    runs=True,
)
"""A house whose boiler runs, for the failures."""

HOUSES: dict[str, H] = {
    "heat-together": H(
        zones=(
            Z("entry-living", "Living room", lack=0.06, demand=0.10, cold_min=3),
            Z("entry-bedroom", "Bedroom", lack=0.2, demand=0.09, way="percent"),
            Z("entry-kitchen", "Kitchen", lack=0.2, demand=0.09, way="percent"),
        ),
        horizon_s=300,
    ),
    "heat-alone": H(
        zones=(
            Z("entry-attic", "Attic", lack=0.8, demand=0.40, cold_min=3),
            Z("entry-living", "Living room", lack=0.0),
        ),
    ),
    "heat-lasting": H(
        zones=(
            Z(
                "entry-living",
                "Living room",
                lack=0.8,
                demand=0.40,
                later=((4, -0.05, 0.40),),
            ),
            Z(
                "entry-bedroom",
                "Bedroom",
                lack=0.3,
                demand=0.30,
                way="percent",
                later=((4, 0.3, 0.10),),
            ),
        ),
        runs=True,
    ),
    "heat-roles": H(
        zones=(
            Z("entry-attic", "Attic", lack=0.8, demand=0.40, cold_min=3),
            Z("entry-bedroom", "Bedroom", lack=0.25, demand=0.09, way="percent"),
            Z("entry-kitchen", "Kitchen", lack=0.2, demand=1.0, way="percent", valve="closed"),
            Z("entry-nursery", "Nursery", lack=0.15, demand=0.40, way="percent", valve="unknown"),
            Z("entry-hallway", "Hallway", lack=0.3, demand=0.0),
            Z("entry-pantry", "Pantry", lack=-0.4, valve="closed"),
            Z("entry-cellar", "Cellar", lack=1.0, demand=0.0, mode="off", valve="closed"),
            Z("entry-loft", "Loft", lack=0.5, demand=0.40, way=None),
            Z(
                "entry-garden",
                "Garden room",
                lack=0.35,
                way="percent",
                kind="climate",
                values={"has_prop": False, "hvac_action": "heating"},
            ),
            Z("entry-porch", "Porch", problem="unlinked"),
            Z("entry-study", "Study", problem="stale", values=NO_FIGURES),
        ),
        others=("entry-garage",),
        repairs=(unreadable_repair("entry-study", "zone_stale", "Study"),),
        horizon_s=840,  # before the repairs that wait 15 minutes
    ),
    "heat-control-taken": H(
        zones=(Z("entry-living", "Living room", lack=1.2, demand=0.97, cold_min=3),),
        taken=True,
        repairs=(("control_taken", "control_taken", {"decider": "Other plugin"}),),
    ),
    "heat-empty-title": H(
        zones=(Z("entry-loft", "", lack=0.7, demand=0.99, way="percent"),),
        horizon_s=300,  # by power the call is from the start: asked before VT's delay ends
    ),
    "heat-fahrenheit": H(
        zones=(
            Z("entry-living", "Living room", lack=1.0, demand=0.97, cold_min=3),
            Z("entry-bedroom", "Bedroom", lack=0.06, demand=0.30, cold_min=3),
        ),
        unit="°F",
    ),
    "heat-failed": replace(HEATED, fail_for_s=60),
    "defer-failed": replace(HEATED, fail_for_s=180),
    "defer-active-full-zone": H(
        # the plugin judged, then failed for 150 s (longer than its answer lives), then judged again
        # for 60 s: not trusted yet (180 s), so the answer is defer while its zone calls
        zones=(Z("entry-living", "Living room", lack=1.2, demand=0.97, cold_min=4),),
        fail_for_s=210,
        recover_s=60,
    ),
    "defer-not-readable": H(
        zones=(
            Z("entry-bedroom", "Bedroom", problem="unlinked"),
            Z("entry-living", "Living room", problem="unlinked"),
        ),
        repairs=(
            unreadable_repair("entry-bedroom", "zone_unlinked", "Bedroom"),
            unreadable_repair("entry-living", "zone_unlinked", "Living room"),
        ),
    ),
    "idle-nothing": H(
        zones=(
            Z("entry-bedroom", "Bedroom", lack=0.3, demand=0.0, way="percent", valve="closed"),
            Z("entry-living", "Living room", lack=0.0),
            Z("entry-pantry", "Pantry", lack=-0.4, demand=0.0, valve="closed"),
        ),
    ),
    "idle-all-off": H(
        zones=(
            Z("entry-cellar", "Cellar", mode="off", values=NO_FIGURES, valve="closed"),
            Z("entry-guest", "Guest room", lack=0.5, demand=0.0, mode="window", valve="closed"),
            Z(
                "entry-office",
                "Office",
                lack=-0.5,
                demand=0.0,
                way="percent",
                valve="closed",
                values={"hvac_action": "cooling"},
            ),
        ),
    ),
    "idle-below-limit": H(
        zones=(
            Z("entry-hallway", "Hallway", lack=0.4, demand=0.09, way="percent"),
            Z("entry-living", "Living room", lack=0.0, demand=0.12),
            Z("entry-bedroom", "Bedroom", lack=-0.3, demand=0.0, way="percent", valve="closed"),
        ),
    ),
    "idle-no-power": H(
        zones=(
            Z("entry-bathroom", "Bathroom", lack=0.4, demand=0.20, way="percent", own=300.0),
            Z("entry-bedroom", "Bedroom", lack=0.3, demand=0.60, way="percent"),
            Z("entry-hallway", "Hallway", lack=0.06, demand=0.10),
        ),
        threshold="0",  # VT's power threshold is off: only a zone with watts of its own could start
    ),
    "idle-too-short": H(
        zones=(Z("entry-living", "Living room", lack=1.2, demand=0.97, cold_min=3),),
        options={"house": {"lasts_s": 1800.0}},
    ),
    "idle-resting": H(
        zones=(
            Z(
                "entry-living",
                "Living room",
                lack=0.8,
                demand=0.40,
                kind="relay",
                shuts_s=300,
            ),
            Z(
                "entry-bedroom",
                "Bedroom",
                lack=0.3,
                demand=0.20,
                may_call=False,
                keep="never",
            ),
        ),
        runs=True,
    ),
    "idle-held-off": H(
        zones=(
            Z("entry-living", "Living room", lack=0.8, demand=0.40),
            Z("entry-bedroom", "Bedroom", lack=0.3, demand=0.30, way="percent"),
        ),
        options={"held_off": {"entity_id": "input_boolean.heating_off"}},
        runs=True,
        held="input_boolean.heating_off",
    ),
    "idle-not-open": H(
        zones=(
            Z("entry-living", "Living room", lack=1.2, demand=0.98, way="percent", valve="closed"),
            Z("entry-bedroom", "Bedroom", lack=0.6, demand=0.40, valve="closed"),
        ),
    ),
    "idle-opening-unknown": H(
        zones=(
            Z(
                "entry-living",
                "Living room",
                lack=1.2,
                demand=0.98,
                way="percent",
                valve="unknown",
            ),
            Z("entry-kitchen", "Kitchen", lack=0.0),
        ),
    ),
    "idle-all-silent": H(
        zones=(
            Z("entry-loft", "Loft", problem="stale", values=NO_FIGURES),
            Z("entry-study", "Study", problem="stale", values=NO_FIGURES),
        ),
        repairs=(
            unreadable_repair("entry-loft", "zone_stale", "Loft"),
            unreadable_repair("entry-study", "zone_stale", "Study"),
        ),
    ),
    "idle-not-alone": H(
        zones=(
            Z("entry-attic", "Attic", lack=0.8, demand=0.40, may_call=False),
            Z("entry-living", "Living room", lack=0.0),
        ),
    ),
    "idle-no-zone-data": H(
        zones=(
            Z("entry-loft", "Loft", values=NO_FIGURES),
            Z("entry-study", "Study", problem="stale", values=NO_FIGURES),
        ),
        repairs=(unreadable_repair("entry-study", "zone_stale", "Study"),),
    ),
    "idle-no-zones": H(
        others=("entry-cellar", "entry-garage"),
        repairs=(("no_zones", "no_zones", {}),),
    ),
    "idle-custom-limits": H(
        zones=(
            Z("entry-living", "Living room", lack=0.2, demand=0.90, own=0.5),
            Z("entry-bedroom", "Bedroom", lack=0.8, demand=0.30, way="percent", own=600.0),
        ),
        threshold="1500",
    ),
}
"""Each shared answer's house, by the file's name (the README in the fixtures' folder)."""


def shared(name: str) -> dict[str, Any]:
    answer: dict[str, Any] = json.loads((FIXTURES / f"{name}.json").read_text("utf-8"))
    return answer


def degrees(celsius: float | None, unit: str) -> float | None:
    """A temperature as VT gives it: in Home Assistant's unit."""
    if celsius is None or unit != "°F":
        return celsius
    return celsius * 1.8 + 32.0


def add_zone(home: Home, zone: Z, *, lack: float | None, unit: str) -> FakeRuntime:
    """What ``Home.add_zone`` does, but for entry ids that are not valid in an entity id (the
    shared answers' ids have a hyphen): the climate's entity id is the id with underscores. The
    temperatures are in Home Assistant's unit; ``lack`` None: the room's temperature is unknown."""
    add_vt_entry(
        home.hass,
        zone.uid,
        counted=zone.counted,
        title=zone.title or "x",
        climate=None,
        data=zone.data(),
    )
    entity_id = f"climate.test_{zone.uid.replace('-', '_')}"
    er.async_get(home.hass).async_get_or_create(
        "climate", VT_DOMAIN, zone.uid, suggested_object_id=entity_id.split(".")[1]
    )
    values: dict[str, Any] = {
        "unique_id": zone.uid,
        "entity_id": entity_id,
        "entry_infos": {
            **central_infos(delay=VALVE_S, safety_delay_min=SAFETY_DELAY_MIN),
            **zone.data(),
        },
        "on_percent": zone.demand,
        "is_device_active": zone.valve == "open",
        "current_temperature": None if lack is None else degrees(SETPOINT - lack, unit),
        "target_temperature": degrees(SETPOINT, unit),
        "last_temperature_measure": dt_util.utcnow(),
        **({"cycle_min": 20} if zone.kind == "relay" else {}),
        **zone.values,
    }
    fake = FakeRuntime(home.hass, **values)
    home.fakes[zone.uid] = fake
    set_state(home.hass, entity_id, "heat")
    return fake


def set_threshold(home: Home, state: str, unit: str = "W") -> None:
    """VT's own power threshold of its central boiler."""
    add_threshold(home.hass, "power", None)
    set_state(home.hass, THRESHOLD_ENTITIES["power"], state, unit_of_measurement=unit)


async def build(home: Home, house: H, *, ask: bool = True) -> ZbdRuntime:
    """Stand the house up and set the plugin's entry up through Home Assistant; the zones change
    as their specification says, the time runs ``house.horizon_s`` on 30-second ticks, and VT asks
    the plugin at the end."""
    hass = home.hass
    if house.unit == "°F":
        hass.config.units = US_CUSTOMARY_SYSTEM
    api = home.vt()
    home.boiler.activation_delay_s = float(VALVE_S)
    set_threshold(home, house.threshold, house.threshold_unit)
    if house.taken:
        api.register_central_boiler_decider(OtherDecider(False))
    if not house.asked:
        home.boiler.starting = True
    for uid in house.others:
        add_vt_entry(hass, uid, counted=False, title=f"Other {uid}")
    changes: dict[int, list[tuple[str, float, float]]] = {}
    shuts: dict[int, list[str]] = {}
    for zone in house.zones:
        start_lack = 0.0 if zone.cold_min is not None else zone.lack
        fake = add_zone(
            home,
            zone,
            lack=None if zone.problem == "not_ready" else start_lack,
            unit=house.unit,
        )
        if zone.title == "":
            entry = hass.config_entries.async_get_entry(zone.uid)
            assert entry is not None
            hass.config_entries.async_update_entry(entry, title="")
        if zone.valve == "unknown":
            fake.valve_diagnostics = (FakeValve(is_active=None),)
        if zone.mode == "off":
            fake.vtherm_hvac_mode = "off"
            fake.requested_hvac_mode = "off"
        elif zone.mode == "window":
            fake.vtherm_hvac_mode = "off"
            fake.requested_hvac_mode = "heat"
            fake.hvac_off_reason = "hvac_off_window_detection"
        if zone.valve == "closed":
            fake.is_device_active = False
        if zone.infos:
            fake.entry_infos = {**fake.entry_infos, **zone.infos}
        if zone.problem == "stale":
            home.silent.add(zone.uid)
            fake.last_temperature_measure = dt_util.utcnow() - timedelta(hours=3)
        if zone.problem != "unlinked":
            home.link(zone.uid)
        if zone.cold_min is not None:
            at = house.horizon_s - zone.cold_min * 60 - TICK_S
            changes.setdefault(at, []).append((zone.uid, zone.lack, zone.demand))
        if zone.shuts_s is not None:
            shuts.setdefault(house.horizon_s - zone.shuts_s, []).append(zone.uid)
        for minutes, lack, demand in zone.later:
            changes.setdefault(house.horizon_s - minutes * 60 - TICK_S, []).append(
                (zone.uid, lack, demand)
            )
    for issue_id, key, placeholders in house.repairs:
        ir.async_create_issue(
            hass,
            DOMAIN,
            issue_id,
            config_entry_id=home.entry.entry_id,
            is_fixable=False,
            is_persistent=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=key,
            translation_placeholders=placeholders or None,
        )
    if house.held is not None:
        set_state(hass, house.held, "off")
    runtime = await set_up_entry(home, options_of(house))
    failing = patch.object(runtime_module, "read_central", side_effect=RuntimeError("boom"))
    elapsed = 0
    pending_s = 0
    while elapsed < house.horizon_s:
        for uid, lack, demand in changes.get(elapsed, []):
            fake = home.fakes[uid]
            fake.current_temperature = degrees(SETPOINT - lack, house.unit)
            fake.on_percent = demand
        for uid in shuts.get(elapsed, []):
            home.fakes[uid].is_device_active = False
        if house.held is not None and elapsed == house.horizon_s // 2:
            set_state(hass, house.held, "on")
        if house.runs and elapsed == 2 * TICK_S:
            home.boiler.decide()
        if house.runs and pending_s >= VALVE_S:
            home.boiler.finish_delay()
            await hass.async_block_till_done()
        if elapsed == house.horizon_s - house.fail_for_s - 2 * TICK_S and house.asked and ask:
            home.boiler.decide()  # VT asks once, as it does at every change on its side
        if house.fail_for_s and elapsed == house.horizon_s - house.fail_for_s:
            failing.start()
            home.cleanups.append(failing.stop)
        if house.recover_s and elapsed == house.horizon_s - house.recover_s:
            failing.stop()
        await home.advance(TICK_S)
        elapsed += TICK_S
        pending_s = pending_s + TICK_S if home.boiler.pending_start else 0
    if ask and house.asked and (not house.fail_for_s or house.recover_s):
        home.boiler.decide()
        await hass.async_block_till_done()
    return runtime


# --- asking ---------------------------------------------------------------------------------


class Asker:
    """A websocket connection of a signed-in user, and the command asked through it."""

    def __init__(self, hass: HomeAssistant, connect: Any) -> None:
        self.hass = hass
        self._connect = connect
        self.client: Any = None
        self.token: str | None = None
        """The access token of another user than the default (administrator) one."""

    async def reconnect(self) -> None:
        """A new connection: one opened before the clock moved a long way may be closed by the
        server's own timers."""
        if self.token is None:
            self.client = await self._connect(self.hass)
        else:
            self.client = await self._connect(self.hass, access_token=self.token)

    async def message(self, **extra: Any) -> dict[str, Any]:
        """The whole reply to one question (result or error). The connection is opened at the
        first question, so the house is built first."""
        if self.client is None:
            await self.reconnect()
        await self.client.send_json_auto_id({"type": COMMAND, **extra})
        reply: dict[str, Any] = await self.client.receive_json()
        return reply

    async def __call__(self, **extra: Any) -> dict[str, Any]:
        """The answer; the command must have succeeded."""
        reply = await self.message(**extra)
        assert reply["success"] is True, reply
        result: dict[str, Any] = reply["result"]
        return result


@pytest.fixture
def ask(hass: HomeAssistant, hass_ws_client: Any) -> Asker:
    return Asker(hass, hass_ws_client)


def finite_or_none(value: Any) -> bool:
    return value is None or (
        isinstance(value, int | float) and not isinstance(value, bool) and math.isfinite(value)
    )


def whole(value: Any) -> bool:
    """Watts are whole numbers, never below none."""
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def assert_whole_answer(answer: dict[str, Any]) -> None:
    """Every key always present, every number finite or null, as the widgets require."""
    assert set(answer) == ANSWER_KEYS
    for zone in answer["zones"]:
        assert set(zone) == ZONE_KEYS
        assert all(finite_or_none(zone[key]) for key in FIGURE_KEYS)
        assert zone["asked_w"] is None or whole(zone["asked_w"])
        if zone["way"] == "percent":
            assert zone["fill"] is None
            assert (zone["own_limit"], zone["to_end"]) == (None, None)
        else:
            assert (zone["asked_w"], zone["own_limit_w"], zone["end_w"]) == (None, None, None)
        assert zone["way"] in ("temperature", "percent", None)
        assert zone["member"] in ("caller", "joined", None)
        assert zone["may_call"] in (True, False)
        assert zone["holds"] in (True, False)
    if answer["house"] is not None:
        assert set(answer["house"]) == HOUSE_KEYS
        assert whole(answer["house"]["hysteresis_w"])
        assert answer["house"]["end_w"] is None or whole(answer["house"]["end_w"])
        assert finite_or_none(answer["house"]["shortage_fill"])
        assert answer["house"]["asked_w"] is None or whole(answer["house"]["asked_w"])
        assert finite_or_none(answer["house"]["threshold_w"])
        assert answer["house"]["ran"] in (True, False)
    json.dumps(answer, allow_nan=False)  # what goes on the wire is plain JSON


def zone_sensor(hass: HomeAssistant, entry_id: str, uid: str) -> Any:
    """The state of a zone's request sensor."""
    registry = er.async_get(hass)
    found = registry.async_get_entity_id("sensor", DOMAIN, f"{entry_id}_zone_request_{uid}")
    assert found is not None, uid
    state = hass.states.get(found)
    assert state is not None
    return state


def differences(got: Any, want: Any, path: str = "") -> list[str]:
    """Where two answers differ, one line each (a plain ``==`` of two big answers says little)."""
    if isinstance(got, dict) and isinstance(want, dict):
        lines: list[str] = []
        for key in sorted(set(got) | set(want)):
            if key not in got or key not in want:
                lines.append(f"{path}/{key}: {'missing' if key not in got else 'unexpected'}")
            else:
                lines.extend(differences(got[key], want[key], f"{path}/{key}"))
        return lines
    if isinstance(got, list) and isinstance(want, list) and len(got) == len(want):
        lines = []
        for index, (one, other) in enumerate(zip(got, want, strict=True)):
            label = one.get("id", index) if isinstance(one, dict) else index
            lines.extend(differences(one, other, f"{path}[{label}]"))
        return lines
    if got != want or type(got) is not type(want):
        return [f"{path}: got {got!r}, the file says {want!r}"]
    return []


def issue_ids(hass: HomeAssistant) -> list[str]:
    return sorted(
        issue.issue_id
        for issue in ir.async_get(hass).issues.values()
        if issue.domain == DOMAIN and issue.active
    )


# --- the answer for each state is the shared file ------------------------------------------------


def test_every_shared_answer_has_its_house_and_none_is_left_over() -> None:
    names = {path.stem for path in FIXTURES.glob("*.json")}
    assert names == set(HOUSES), "a shared answer without a house here, or the reverse"


@pytest.mark.parametrize("name", sorted(HOUSES))
async def test_the_answer_is_the_shared_file_and_the_entities_say_the_same(
    home: Home, ask: Asker, name: str
) -> None:
    expected = shared(name)
    house = HOUSES[name]
    await build(home, house)
    entry = home.entry
    answer = await ask()
    assert_whole_answer(answer)
    found = differences(answer, expected)
    assert not found, "\n" + "\n".join(found)
    assert answer == expected
    # the entities of the same moment
    heat = er.async_get(home.hass).async_get_entity_id(
        "binary_sensor", DOMAIN, f"{entry.entry_id}_heat_call"
    )
    assert heat is not None
    state = home.hass.states.get(heat)
    assert state is not None
    assert state.attributes["answer"] == expected["answer"]
    assert state.attributes["reason"] == expected["reason"]
    assert state.attributes["control"] == expected["control"]
    asked_w = None if expected["house"] is None else expected["house"]["asked_w"]
    assert state.attributes["asked_w"] == asked_w
    assert state.attributes["end_w"] == (expected["house"] or {}).get("end_w")
    assert "points" not in state.attributes
    if expected["house"] is not None:
        assert state.attributes["vt_power_threshold"] == expected["house"]["threshold_w"]
    for zone in expected["zones"]:
        sensor = zone_sensor(home.hass, entry.entry_id, zone["id"])
        assert sensor.state == (zone["state"] if zone["state"] is not None else "unknown")
        elsewhere = {"id", "title", "state", "way", "fill", "power_w", "temperature", "setpoint"}
        for key in sorted(ZONE_KEYS - elsewhere):
            assert sensor.attributes[key] == zone[key], (zone["id"], key)
        assert sensor.attributes["way"] == (zone["way"] or "not_chosen")
        assert sensor.attributes["temperature_unit"] == expected["unit"]
    strings = list(walk_strings(answer))
    entity_ids = set(home.hass.states.async_entity_ids())
    assert not entity_ids & set(strings), "an entity id is in the answer"


def walk_strings(value: Any) -> Any:
    """Every text in an answer, keys and values."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield str(key)
            yield from walk_strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from walk_strings(item)


# --- the same houses, other ways ----------------------------------------------------------------

ASKING = H(
    zones=(Z("entry-living", "Living room", lack=1.2, demand=0.97),),
    horizon_s=720,  # past the valves' time
    runs=True,
)
"""One zone that asks, its boiler running."""
QUIET = H(zones=(Z("entry-living", "Living room", lack=0.0, demand=0.10),), horizon_s=600)


async def test_the_function_and_the_command_give_the_same_answer(home: Home, ask: Asker) -> None:
    runtime = await build(home, HOUSES["heat-together"])
    from_function = websocket_api.dashboard_view(home.hass, runtime)
    assert json.loads(json.dumps(from_function, allow_nan=False)) == await ask()


async def test_the_command_is_read_only_a_hundred_questions_change_nothing(
    home: Home, ask: Asker
) -> None:
    runtime = await build(home, ASKING)
    assert home.api is not None
    snapshot = runtime.snapshot
    requests = list(home.api.asked_at)
    decisions = len(home.boiler.decisions)
    commands = list(home.boiler.commands)
    states = {s.entity_id: (s.state, dict(s.attributes)) for s in home.hass.states.async_all()}
    services = {d: set(s) for d, s in home.hass.services.async_services().items()}
    calls: list[Event] = []

    @callback
    def record(event: Event) -> None:
        calls.append(event)

    home.hass.bus.async_listen(EVENT_CALL_SERVICE, record)
    with (
        patch.object(ZbdRuntime, "async_evaluate", side_effect=AssertionError("evaluated")) as one,
        patch.object(ZbdRuntime, "_evaluate", side_effect=AssertionError("evaluated")) as two,
    ):
        first = await ask()
        for _ in range(99):
            assert await ask() == first
        await home.hass.async_block_till_done()
    assert one.call_count == 0
    assert two.call_count == 0
    assert runtime.snapshot is snapshot  # no new evaluation
    assert home.api.asked_at == requests  # nothing asked of VT
    assert len(home.boiler.decisions) == decisions
    assert home.boiler.commands == commands
    assert calls == []  # no service
    assert {d: set(s) for d, s in home.hass.services.async_services().items()} == services
    assert {
        s.entity_id: (s.state, dict(s.attributes)) for s in home.hass.states.async_all()
    } == states


async def test_a_signed_in_user_who_is_not_an_administrator_may_ask(
    home: Home, ask: Asker, hass_read_only_access_token: str
) -> None:
    await build(home, ASKING)
    ask.token = hass_read_only_access_token
    answer = await ask()
    assert answer["answer"] == "heat"
    assert [zone["id"] for zone in answer["zones"]] == ["entry-living"]


async def test_the_settings_just_saved_show_without_a_reload(home: Home, ask: Asker) -> None:
    runtime = await build(home, ASKING)
    [before] = (await ask())["zones"]
    assert (before["way"], before["own_limit"], before["may_call"]) == ("temperature", 0.1, True)
    assert before["own_limit_w"] is None
    home.hass.config_entries.async_update_entry(
        home.entry,
        options=options_of(H(zones=(replace(ASKING.zones[0], way="percent", own=100.0),))),
    )
    await home.hass.async_block_till_done()
    assert home.entry.runtime_data is runtime  # not reloaded
    [after] = (await ask())["zones"]
    assert (after["way"], after["own_limit_w"], after["may_call"]) == ("percent", 100, True)
    assert after["own_limit"] is None
    home.hass.config_entries.async_update_entry(
        home.entry,
        options=options_of(H(zones=(replace(ASKING.zones[0], way="percent", may_call=False),))),
    )
    await home.hass.async_block_till_done()
    [after] = (await ask())["zones"]
    assert (after["way"], after["may_call"]) == ("percent", False)


@pytest.mark.parametrize(
    ("name", "kelvin", "watts"),
    [
        (
            "idle-custom-limits",
            {"entry-living": 0.5, "entry-bedroom": None},
            {"entry-living": None},
        ),
        ("heat-fahrenheit", {"entry-living": 0.18, "entry-bedroom": 0.18}, {}),
    ],
)
async def test_the_own_limit_is_in_the_zones_way_and_the_users_unit(
    home: Home,
    ask: Asker,
    name: str,
    kelvin: dict[str, float | None],
    watts: dict[str, int | None],
) -> None:
    """A difference is only scaled, never offset; watts stay watts in either unit."""
    await build(home, HOUSES[name])
    rows = {row["id"]: row for row in (await ask())["zones"]}
    assert {uid: row["own_limit"] for uid, row in rows.items()} == kelvin
    for uid, figure in watts.items():
        assert rows[uid]["own_limit_w"] == figure
    if name == "idle-custom-limits":
        assert rows["entry-bedroom"]["own_limit_w"] is not None


# --- watts, and VT's own power threshold --------------------------------------------------------


def by_power(demand: float, **changes: Any) -> Z:
    """One zone of 1000 W by power, its valve open."""
    return replace(
        Z("entry-living", "Living room", lack=0.5, demand=demand, way="percent"), **changes
    )


@pytest.mark.parametrize(
    ("demand", "power", "threshold", "unit", "asked_w", "answer"),
    [
        (0.75, 1000.0, "1000", "W", 750, "idle"),
        (0.999, 1000.0, "1000", "W", 999, "idle"),  # one watt under
        (1.0, 1000.0, "1000", "W", 1000, "heat"),  # exactly
        (1.0, 1000.0, "1", "kW", 1000, "heat"),
        (0.3, 1000.0, "300", "W", 300, "heat"),
        (0.3, 1000.0, "0.3", "kW", 300, "heat"),
        (1.0, 1000.0, "300", "W", 1000, "heat"),  # nothing cut at the threshold
        (0.5, 3000.0, "500", "W", 1500, "heat"),  # its own watts, no weight held to twice
        (1.0, 500.0, "1000", "W", 500, "idle"),
    ],
)
async def test_a_zone_by_power_asks_for_its_watts_against_vts_threshold(
    home: Home,
    ask: Asker,
    demand: float,
    power: float,
    threshold: str,
    unit: str,
    asked_w: int,
    answer: str,
) -> None:
    house = H(
        zones=(by_power(demand, power=power),),
        threshold=threshold,
        threshold_unit=unit,
        horizon_s=600,
    )
    await build(home, house)
    got = await ask()
    assert_whole_answer(got)
    [row] = got["zones"]
    assert (row["asked_w"], got["house"]["asked_w"], got["answer"]) == (asked_w, asked_w, answer)
    assert row["power_w"] == power
    assert got["house"]["shortage_fill"] is None  # no zone by temperature
    watts = float(threshold) * (1000.0 if unit == "kW" else 1.0)
    assert got["house"]["threshold_w"] == watts
    assert row["own_limit_w"] == (watts if watts <= power else None)
    assert row["own_limit"] is None


async def test_two_zones_by_power_reach_vts_threshold_together(home: Home, ask: Asker) -> None:
    zones = (
        by_power(0.6),
        by_power(0.4, uid="entry-bedroom", title="Bedroom"),
    )
    await build(home, H(zones=zones, threshold="1000", horizon_s=300))
    answer = await ask()
    assert {row["id"]: row["asked_w"] for row in answer["zones"]} == {
        "entry-living": 600,
        "entry-bedroom": 400,
    }
    assert (answer["house"]["asked_w"], answer["answer"]) == (1000, "heat")
    assert answer["reason"] == "together"


@pytest.mark.parametrize("valve", ["closed", "unknown"])
async def test_a_zone_whose_valve_is_not_known_to_be_open_adds_no_watts(
    home: Home, ask: Asker, valve: str
) -> None:
    """Negative: VT's own threshold is passed many times over by its watts, yet its valve is shut
    or tells nothing: nothing in the sum, no call."""
    await build(home, H(zones=(by_power(1.0, valve=valve),), horizon_s=600))
    answer = await ask()
    [row] = answer["zones"]
    assert answer["house"]["asked_w"] == 0
    assert row["role"] == ("closed" if valve == "closed" else "opening_unknown")
    assert answer["answer"] == "idle"


@pytest.mark.parametrize(
    ("threshold", "power"),
    [
        ("0", POWER_W),
        ("unavailable", POWER_W),
        ("nan", POWER_W),
        (THRESHOLD_W, 1.0),
        (THRESHOLD_W, 15.0),
        (THRESHOLD_W, 2e7),
        (THRESHOLD_W, -500.0),
    ],
    ids=["off", "unavailable", "nan", "no-power", "too-small", "too-large", "below-0"],
)
async def test_without_a_threshold_or_a_power_a_zone_by_power_starts_nothing(
    home: Home, ask: Asker, threshold: str, power: float
) -> None:
    house = H(zones=(by_power(1.0, power=power),), threshold=threshold, horizon_s=600)
    await build(home, house)
    answer = await ask()
    assert_whole_answer(answer)
    [row] = answer["zones"]
    used = power == POWER_W
    assert row["own_limit_w"] is None
    assert row["power_w"] == (power if used else None)  # a figure not used: none
    assert answer["answer"] == "idle"
    # nothing is known of what a zone without a usable power asks for: no sum, not nought
    assert answer["house"]["asked_w"] == (POWER_W if used else None)
    known = answer["house"]["threshold_w"]
    assert known == (float(threshold) if threshold == THRESHOLD_W else None)
    if not used:
        assert row["role"] == "no_power"


@pytest.mark.parametrize("threshold", ["0", "unavailable"])
@pytest.mark.parametrize(
    ("demand", "calls"), [(0.3, True), (0.299, False)], ids=["at-its-watts", "one-watt-under"]
)
async def test_from_its_own_watts_a_zone_calls_without_vts_threshold(
    home: Home, ask: Asker, threshold: str, demand: float, calls: bool
) -> None:
    house = H(zones=(by_power(demand, own=300.0),), threshold=threshold, horizon_s=600)
    await build(home, house)
    answer = await ask()
    [row] = answer["zones"]
    assert row["own_limit_w"] == 300
    assert answer["answer"] == ("heat" if calls else "idle")


@pytest.mark.parametrize("power", [1.0, 15.0, 2e7])
async def test_own_watts_do_not_help_a_zone_without_a_power(
    home: Home, ask: Asker, power: float
) -> None:
    """Negative: it asks for no watts, so no figure of its own is ever reached."""
    house = H(zones=(by_power(1.0, power=power, own=300.0),), threshold="0", horizon_s=600)
    await build(home, house)
    answer = await ask()
    [row] = answer["zones"]
    assert (answer["answer"], row["own_limit_w"], row["role"]) == ("idle", None, "no_power")


@pytest.mark.parametrize(("demand", "answer"), [(1.0, "heat"), (0.999, "idle")])
async def test_own_watts_over_a_power_lowered_in_vt_act_from_the_power(
    home: Home, ask: Asker, demand: float, answer: str
) -> None:
    house = H(zones=(by_power(demand, own=1500.0),), threshold="0", horizon_s=600)
    await build(home, house)
    got = await ask()
    assert (got["answer"], got["zones"][0]["own_limit_w"]) == (answer, 1000)


@pytest.mark.parametrize(("demand", "answer"), [(0.02, "heat"), (0.019, "idle")])
async def test_own_watts_however_few_are_the_zones_start(
    home: Home, ask: Asker, demand: float, answer: str
) -> None:
    house = H(zones=(by_power(demand, own=20.0),), threshold="0", horizon_s=600)
    await build(home, house)
    got = await ask()
    assert (got["answer"], got["zones"][0]["own_limit_w"]) == (answer, 20)


async def test_under_its_own_watts_nothing_of_a_zone_is_held_back(home: Home, ask: Asker) -> None:
    """200 W of a zone "also alone from 250 W" and 160 W of another reach a threshold of 350 W."""
    zones = (
        by_power(0.2, own=250.0),
        by_power(0.16, uid="entry-bedroom", title="Bedroom"),
    )
    await build(home, H(zones=zones, threshold="350", horizon_s=300))
    answer = await ask()
    assert (answer["house"]["asked_w"], answer["answer"]) == (360, "heat")


@pytest.mark.parametrize(
    ("threshold", "own_limit_w"), [("400", 400), ("1000", 1000), ("1001", None), ("50", 50)]
)
async def test_from_which_watts_a_zone_calls_is_vts_threshold(
    home: Home, ask: Asker, threshold: str, own_limit_w: int | None
) -> None:
    """None where the zone never reaches the threshold by itself."""
    await build(home, H(zones=(by_power(0.0),), threshold=threshold, horizon_s=300))
    [row] = (await ask())["zones"]
    assert row["own_limit_w"] == own_limit_w


@pytest.mark.parametrize(
    ("hysteresis", "end_w", "own_end_w"),
    [(50.0, 450, 150), (0.0, 500, 200), (200.0, 300, 0), (500.0, 0, 0), (5000.0, 0, 0)],
)
async def test_where_a_call_by_power_ends_together_and_by_a_zones_own_watts(
    home: Home, ask: Asker, hysteresis: float, end_w: int, own_end_w: int
) -> None:
    """600 W reach the threshold of 500 W, and 400 W of them the zone's own 200 W: each end is
    its start less the hysteresis, never under nothing."""
    zones = (by_power(0.4, own=200.0), by_power(0.2, uid="entry-bedroom", title="Bedroom"))
    options = {"house": {"hysteresis_w": hysteresis}}
    await build(home, H(zones=zones, options=options, threshold="500", horizon_s=300))
    answer = await ask()
    assert_whole_answer(answer)
    assert (answer["house"]["hysteresis_w"], answer["house"]["end_w"]) == (hysteresis, end_w)
    rows = {row["id"]: row for row in answer["zones"]}
    assert rows["entry-living"]["end_w"] == own_end_w
    assert rows["entry-living"]["to_end"] is None
    # with the others it is only in the sum
    assert (rows["entry-bedroom"]["holds"], rows["entry-bedroom"]["end_w"]) == (True, None)


async def test_outside_a_call_there_is_no_end_and_the_hysteresis_is_told(
    home: Home, ask: Asker
) -> None:
    """One watt under the threshold no call begins, though it is over the end of one."""
    await build(home, H(zones=(by_power(0.499),), threshold="500", horizon_s=300))
    answer = await ask()
    assert (answer["answer"], answer["house"]["asked_w"]) == ("idle", 499)
    assert (answer["house"]["hysteresis_w"], answer["house"]["end_w"]) == (50, None)
    assert answer["zones"][0]["end_w"] is None


@pytest.mark.parametrize(
    ("demand", "answer", "asked_w", "end_w"),
    [(0.45, "heat", 450, 450), (0.449, "idle", 449, None)],
    ids=["at-the-end", "one-watt-under"],
)
async def test_the_sum_holds_the_call_to_its_end(
    home: Home, ask: Asker, demand: float, answer: str, asked_w: int, end_w: int | None
) -> None:
    zone = by_power(0.6, later=((4, 0.5, demand),))
    await build(home, H(zones=(zone,), threshold="500", runs=True))
    got = await ask()
    assert (got["answer"], got["house"]["asked_w"], got["house"]["end_w"]) == (
        answer,
        asked_w,
        end_w,
    )
    assert got["house"]["ran"] is (answer == "heat")


async def test_vts_threshold_changed_shows_without_a_reload_and_stands_while_unreadable(
    home: Home, ask: Asker
) -> None:
    runtime = await build(home, H(zones=(by_power(0.5),), threshold="1000", horizon_s=300))
    before = await ask()
    assert (before["house"]["asked_w"], before["answer"]) == (500, "idle")
    set_threshold(home, "500")
    await home.advance(2 * TICK_S)
    after = await ask()
    assert (after["answer"], after["house"]["threshold_w"]) == ("heat", 500)
    set_threshold(home, "unavailable")
    await home.advance(2 * TICK_S)
    held = await ask()
    assert (held["answer"], held["house"]["threshold_w"]) == ("heat", 500)
    assert held["zones"][0]["role"] == "calls"
    assert home.entry.runtime_data is runtime


# --- two sums, never added ----------------------------------------------------------------------


def by_shortage(lack: float, **changes: Any) -> Z:
    """One zone of 1000 W by temperature; the home's limit is 0.1 K."""
    return replace(Z("entry-attic", "Attic", lack=lack, demand=0.3), **changes)


@pytest.mark.parametrize(
    ("lack", "demand", "answer"),
    [
        (0.06, 0.6, "idle"),  # 0.6 of each start: never added up
        (0.1, 0.0, "heat"),  # by temperature alone
        (0.0, 1.0, "heat"),  # by power alone
        (0.09, 0.999, "idle"),
    ],
)
async def test_the_two_ways_are_summed_apart(
    home: Home, ask: Asker, lack: float, demand: float, answer: str
) -> None:
    zones = (by_shortage(lack), by_power(demand))
    await build(home, H(zones=zones, threshold="1000", horizon_s=600))
    got = await ask()
    assert_whole_answer(got)
    assert got["answer"] == answer
    assert got["house"]["asked_w"] == round(demand * 1000)
    assert got["house"]["shortage_fill"] == pytest.approx(lack / 0.1, abs=1e-3)
    rows = {row["id"]: row for row in got["zones"]}
    assert rows["entry-attic"]["fill"] == pytest.approx(lack / 0.1, abs=1e-3)


async def test_a_zone_that_only_helps_beside_zones_by_temperature_never_starts(
    home: Home, ask: Asker
) -> None:
    zones = (by_shortage(0.06), by_power(1.0, may_call=False))
    await build(home, H(zones=zones, threshold="500", horizon_s=600))
    got = await ask()
    assert (got["answer"], got["reason"]) == ("idle", "not_alone")


async def test_a_call_by_one_way_is_joined_by_a_zone_of_the_other(home: Home, ask: Asker) -> None:
    zones = (by_shortage(0.5), by_power(0.2))
    await build(home, H(zones=zones, threshold="1000", horizon_s=600))
    got = await ask()
    rows = {row["id"]: row for row in got["zones"]}
    assert got["answer"] == "heat"
    assert rows["entry-attic"]["member"] == "caller"
    assert rows["entry-living"]["member"] == "joined"


@pytest.mark.parametrize(
    ("zones", "answer"),
    [
        ((by_shortage(0.5),), "idle"),  # by temperature the shortage has to last
        ((by_power(1.0),), "heat"),  # by power it starts at once
        ((by_shortage(0.5), by_power(1.0)), "heat"),
    ],
    ids=["temperature", "power", "both"],
)
async def test_only_a_start_by_temperature_waits_for_the_shortage_to_last(
    home: Home, ask: Asker, zones: tuple[Z, ...], answer: str
) -> None:
    house = H(zones=zones, threshold="1000", options={"house": {"lasts_s": 1800.0}}, horizon_s=600)
    await build(home, house)
    got = await ask()
    assert got["answer"] == answer
    if answer == "idle":
        assert got["reason"] == "too_short"


@pytest.mark.parametrize(
    ("lack", "unit", "expected"),
    [
        (0.3, "°C", 0.3),
        (0.25, "°C", 0.25),
        (0.04, "°C", 0.04),
        (0.3, "°F", 0.54),  # the wait's limit, as a difference: 0.3 K = 0.54 °F, not 0.5
        (0.25, "°F", 0.45),  # the partial request's limit: 0.45 °F, not 0.4 or 0.5
        (0.04, "°F", 0.07),  # 0.072: not rounded to 0.0 on the way
        (1.2, "°F", 2.16),
    ],
)
async def test_the_shortfall_is_converted_from_the_unrounded_value_with_two_decimals(
    home: Home, ask: Asker, lack: float, unit: str, expected: float
) -> None:
    """The shortfall is converted by Home Assistant's delta converter from the value as it is, and
    rounded once, to two decimals, so a small one is not a rounded zero."""
    house = H(
        zones=(Z("entry-living", "Living room", lack=lack, demand=0.30),), unit=unit, horizon_s=600
    )
    await build(home, house)
    answer = await ask()
    assert_whole_answer(answer)
    assert answer["unit"] == unit
    assert [zone["shortfall"] for zone in answer["zones"]] == [expected]
    assert isinstance(answer["zones"][0]["shortfall"], float)


@pytest.mark.parametrize(
    ("unit", "temperature", "setpoint"), [("°C", 19.77, 21.0), ("°F", 67.59, 69.8)]
)
async def test_a_zones_temperature_and_setpoint_are_in_the_users_unit(
    home: Home, ask: Asker, unit: str, temperature: float, setpoint: float
) -> None:
    """As temperatures, with the zero of their scale: a difference's converter would say 35.6 °F."""
    house = H(
        zones=(Z("entry-living", "Living room", lack=1.23, demand=0.30),), unit=unit, horizon_s=600
    )
    await build(home, house)
    [row] = (await ask())["zones"]
    assert row["temperature"] == pytest.approx(temperature, abs=1e-9)
    assert row["setpoint"] == pytest.approx(setpoint, abs=1e-9)


@pytest.mark.parametrize("mode", ["off", "window"])
async def test_an_old_temperature_of_a_zone_that_does_not_heat_is_not_shown_as_now(
    home: Home, ask: Asker, mode: str
) -> None:
    """Such a zone is known whatever its temperature's age; the temperature itself is not."""
    zones = (
        Z("entry-old", "Old", lack=1.0, mode=mode, problem="stale"),
        Z("entry-recent", "Recent", lack=1.0, mode=mode),
    )
    await build(home, H(zones=zones, horizon_s=600))
    rows = {row["id"]: row for row in (await ask())["zones"]}
    assert rows["entry-old"]["temperature"] is None
    assert rows["entry-old"]["setpoint"] == 21.0
    assert rows["entry-recent"]["temperature"] == 20.0


@pytest.mark.parametrize("lack", [-0.04, -0.3])
async def test_a_shortfall_above_the_setpoint_is_negative_with_its_decimals(
    home: Home, ask: Asker, lack: float
) -> None:
    house = H(
        zones=(Z("entry-living", "Living room", lack=lack, demand=0.0, valve="closed"),),
        horizon_s=600,
    )
    await build(home, house)
    [row] = (await ask())["zones"]
    assert (row["shortfall"], row["role"], row["fill"]) == (lack, "warm", 0.0)


async def test_defer_with_control_active_and_a_calling_zone_is_what_the_plugin_really_sends(
    home: Home, ask: Asker
) -> None:
    """The shared answer ``defer-active-full-zone``: the plugin judged the zones again after a gap
    but is not trusted yet; VT is asking it (``active``), the zone calls. The widgets say
    "Versatile Thermostat decides" for the house and the thermostat alike."""
    await build(home, HOUSES["defer-active-full-zone"])
    answer = await ask()
    assert answer["answer"] == "defer"
    assert answer["control"] == "active"
    assert answer["reason"] != "evaluation_failed"
    assert [(zone["id"], zone["state"], zone["role"]) for zone in answer["zones"]] == [
        ("entry-living", "asks", "calls")
    ]
    assert answer["house"] is not None
    assert answer == shared("defer-active-full-zone")


async def test_a_zone_that_may_not_call_alone_with_no_title_is_still_named_by_its_id(
    home: Home, ask: Asker
) -> None:
    house = replace(ASKING, zones=(replace(ASKING.zones[0], title="", may_call=False),))
    await build(home, house)
    answer = await ask()
    assert (answer["answer"], answer["reason"]) == ("idle", "not_alone")
    assert [(zone["id"], zone["title"], zone["role"]) for zone in answer["zones"]] == [
        ("entry-living", "entry-living", "adds")
    ]


async def test_a_zone_nobody_has_chosen_a_way_for_has_no_figure_of_the_measure(
    home: Home, ask: Asker
) -> None:
    await build(home, replace(ASKING, zones=(replace(ASKING.zones[0], way=None),)))
    answer = await ask()
    assert_whole_answer(answer)
    [row] = answer["zones"]
    assert (row["way"], row["role"], row["state"]) == (None, "no_way", None)
    for key in ("own_limit", "own_limit_w", "to_end", "end_w", "fill", "asked_w"):
        assert row[key] is None, key
    assert (row["member"], row["holds"]) == (None, False)
    assert row["shortfall"] == 1.2  # what is read is shown all the same
    assert answer["answer"] == "idle"
    assert zone_sensor(home.hass, home.entry.entry_id, "entry-living").attributes["way"] == (
        "not_chosen"
    )


async def test_ran_is_true_only_in_a_call_that_has_run(home: Home, ask: Asker) -> None:
    await build(home, HEATED)
    assert (await ask())["house"]["ran"] is True
    fake = home.fakes["entry-living"]
    fake.current_temperature = SETPOINT + 0.5
    fake.on_percent = 0.0
    await home.advance(2 * TICK_S)
    answer = await ask()
    assert (answer["house"]["shortage_fill"], answer["house"]["ran"]) == (0.0, False)
    assert [(z["member"], z["holds"], z["to_end"]) for z in answer["zones"]] == [
        (None, False, None)
    ]


async def test_a_start_the_boiler_has_not_followed_has_not_run(home: Home, ask: Asker) -> None:
    await build(home, replace(ASKING, horizon_s=300, runs=False))  # VT's delay still runs
    answer = await ask()
    assert answer["answer"] == "heat"
    assert answer["house"]["ran"] is False


async def test_a_reload_of_the_entry_gives_the_same_command_again(home: Home, ask: Asker) -> None:
    await build(home, ASKING)
    assert (await ask())["answer"] == "heat"
    assert await home.hass.config_entries.async_reload(home.entry.entry_id)
    await home.hass.async_block_till_done(wait_background_tasks=True)
    await ask.reconnect()
    answer = await ask()
    assert_whole_answer(answer)
    assert [zone["way"] for zone in answer["zones"]] == ["temperature"]


# --- titles, order, the repairs ----------------------------------------------------------------


@pytest.mark.parametrize("title", ["", "   ", "\n\t"])
async def test_a_zone_without_a_title_is_shown_by_its_id(
    home: Home, ask: Asker, title: str
) -> None:
    await build(home, ASKING)
    entry = home.hass.config_entries.async_get_entry("entry-living")
    assert entry is not None
    home.hass.config_entries.async_update_entry(entry, title=title)
    await home.advance(TICK_S)
    zones = (await ask())["zones"]
    assert [(zone["id"], zone["title"]) for zone in zones] == [("entry-living", "entry-living")]


@pytest.mark.parametrize(
    "title",
    ["<img src=x onerror=alert(1)>", '<b>Living</b> & "room"', "A" * 300, "Wohnzimmer ä ö ü 🔥"],
)
async def test_a_title_is_sent_as_it_is_never_changed_or_cut(
    home: Home, ask: Asker, title: str
) -> None:
    """The widgets draw a title as text, never as HTML: here it is the zone's own, untouched."""
    house = replace(ASKING, zones=(replace(ASKING.zones[0], title=title),))
    await build(home, house)
    zones = (await ask())["zones"]
    assert [zone["title"] for zone in zones] == [title]


async def test_the_zones_are_ordered_by_shortfall_then_unknown_last_then_title_then_id(
    home: Home, ask: Asker
) -> None:
    quiet = Z("x", "x", demand=0.1)
    house = H(
        zones=(
            replace(quiet, uid="entry-g", title="banana", lack=0.5),
            replace(quiet, uid="entry-f", title="Apple", lack=0.5),
            replace(quiet, uid="entry-e", title="Cherry", lack=1.0),
            replace(quiet, uid="entry-d", title="Dup", lack=0.0),
            replace(quiet, uid="entry-c", title="Dup", lack=0.0),
            replace(quiet, uid="entry-b", title="Zeta", values=NO_FIGURES),
            replace(quiet, uid="entry-a", title="alpha", values=NO_FIGURES),
            replace(quiet, uid="entry-h", title="Water", lack=-1.0),
        ),
        horizon_s=300,
    )
    await build(home, house)
    zones = (await ask())["zones"]
    assert [zone["id"] for zone in zones] == [
        "entry-e",  # 1.0
        "entry-f",  # 0.5, "Apple" before "banana" whatever the case
        "entry-g",
        "entry-c",  # 0.0, the same title: by id
        "entry-d",
        "entry-h",  # -1.0, above its setpoint
        "entry-a",  # no shortfall known: last, by title
        "entry-b",
    ]


def raise_issue(
    home: Home,
    issue_id: str,
    key: str | None = None,
    placeholders: dict[str, str] | None = None,
    domain: str = DOMAIN,
) -> None:
    ir.async_create_issue(
        home.hass,
        domain,
        issue_id,
        config_entry_id=home.entry.entry_id if domain == DOMAIN else None,
        is_fixable=False,
        is_persistent=False,
        severity=ir.IssueSeverity.WARNING,
        translation_key=key or issue_id,
        translation_placeholders=placeholders,
    )


async def test_the_repairs_are_this_domains_active_and_not_ignored_in_the_plugins_order(
    home: Home, ask: Asker
) -> None:
    """Foreign repairs, ignored ones and ids the plugin does not know are not the widgets'."""
    await build(home, QUIET)
    for issue_id in (  # created in no order at all
        "zone_unreadable_entry-b",
        "no_zones",
        "zone_never_entry-a",
        "thresholds_zero",
        "zone_rogue_entry-a",
        "control_taken",
        "zone_unreadable_entry-a",
        "zone_no_percent_entry-a",
        "zone_cold_entry-a",
        "vt_missing",
    ):
        key = {
            "zone_unreadable_entry-a": "zone_stale",
            "zone_unreadable_entry-b": "zone_not_ready",
            "zone_never_entry-a": "zone_never_open",
            "zone_rogue_entry-a": "zone_rogue",
            "zone_no_percent_entry-a": "zone_no_percent",
            "zone_cold_entry-a": "zone_cold",
        }.get(issue_id)
        raise_issue(home, issue_id, key, {"zone": "A zone"} if key else None)
    # the same id of a foreign integration
    raise_issue(home, "thresholds_zero", domain="some_other_integration")
    raise_issue(home, "boiler_left_on")  # ignored below
    raise_issue(home, "control_unsupported")  # ignored, then deleted: inactive
    raise_issue(home, "something_the_plugin_does_not_have")
    raise_issue(home, "zone_unreadable_", "zone_stale")  # a zone prefix with no zone
    raise_issue(home, "other_domain_only", domain="some_other_integration")
    ir.async_ignore_issue(home.hass, DOMAIN, "boiler_left_on", True)
    ir.async_ignore_issue(home.hass, DOMAIN, "control_unsupported", True)
    ir.async_delete_issue(home.hass, DOMAIN, "control_unsupported")
    answer = await ask()
    assert [issue["id"] for issue in answer["issues"]] == [
        "vt_missing",
        "control_taken",
        "thresholds_zero",
        "no_zones",
        "zone_cold_entry-a",
        "zone_never_entry-a",
        "zone_no_percent_entry-a",
        "zone_rogue_entry-a",
        "zone_unreadable_entry-a",
        "zone_unreadable_entry-b",
    ]
    assert (answer["issues"][-1]["key"], answer["issues"][-1]["placeholders"]) == (
        "zone_not_ready",
        {"zone": "A zone"},
    )
    ir.async_ignore_issue(home.hass, DOMAIN, "boiler_left_on", False)  # the user un-ignores it
    again = await ask()
    # the house's keys in their own order: after control_taken, before thresholds_zero
    assert [issue["id"] for issue in again["issues"]][:4] == [
        "vt_missing",
        "control_taken",
        "boiler_left_on",
        "thresholds_zero",
    ]


async def test_a_repair_with_no_usable_key_or_placeholders_is_still_answered_clearly(
    home: Home, ask: Asker
) -> None:
    await build(home, QUIET)
    ir.async_create_issue(
        home.hass,
        DOMAIN,
        "thresholds_zero",
        is_fixable=False,
        severity=ir.IssueSeverity.WARNING,
        translation_key=None,  # type: ignore[arg-type]
        translation_placeholders={"zone": "ok", "n": 5},  # type: ignore[dict-item]
    )
    answer = await ask()
    assert_whole_answer(answer)
    row = next(i for i in answer["issues"] if i["id"] == "thresholds_zero")
    assert isinstance(row["key"], str)
    assert all(isinstance(v, str) for v in row["placeholders"].values())


# --- not running -------------------------------------------------------------------------------


async def error_of(ask: Asker, **extra: Any) -> dict[str, Any]:
    reply = await ask.message(**extra)
    assert reply["success"] is False, reply
    error: dict[str, Any] = reply["error"]
    assert isinstance(error["message"], str)
    assert error["message"]
    return error


async def test_with_no_entry_at_all_the_answer_is_not_running(home: Home, ask: Asker) -> None:
    await home.hass.config_entries.async_remove(home.entry.entry_id)
    assert home.hass.config_entries.async_entries(DOMAIN) == []
    websocket_api.async_register(home.hass)
    assert (await error_of(ask))["code"] == "not_running"


async def test_an_entry_that_is_not_loaded_is_not_running(home: Home, ask: Asker) -> None:
    websocket_api.async_register(home.hass)
    assert home.entry.state is ConfigEntryState.NOT_LOADED
    assert (await error_of(ask))["code"] == "not_running"


async def test_an_entry_that_failed_to_set_up_is_not_running(home: Home, ask: Asker) -> None:
    home.vt()
    websocket_api.async_register(home.hass)
    with patch(
        "custom_components.vtherm_zone_boiler_demand.issues.IssueWatcher.async_start",
        side_effect=RuntimeError("the watcher broke"),
    ):
        assert not await home.hass.config_entries.async_setup(home.entry.entry_id)
        await home.hass.async_block_till_done()
    assert home.entry.state is ConfigEntryState.SETUP_ERROR
    assert (await error_of(ask))["code"] == "not_running"


async def test_an_unloaded_entry_is_not_running_and_the_next_setup_answers_again(
    home: Home, ask: Asker
) -> None:
    await build(home, ASKING)
    assert (await ask())["answer"] == "heat"
    assert await home.hass.config_entries.async_unload(home.entry.entry_id)
    await home.hass.async_block_till_done()
    error = await error_of(ask)
    assert error["code"] == "not_running"
    assert await home.hass.config_entries.async_setup(home.entry.entry_id)
    await home.hass.async_block_till_done(wait_background_tasks=True)
    assert_whole_answer(await ask())


async def test_a_loaded_entry_whose_runtime_has_stopped_is_not_running(
    home: Home, ask: Asker
) -> None:
    runtime = await build(home, ASKING)
    await runtime.async_stop()
    assert home.entry.state is ConfigEntryState.LOADED
    assert (await error_of(ask))["code"] == "not_running"


# --- the command takes no argument --------------------------------------------------------------


@pytest.mark.parametrize(
    "extra", [{"zone": "entry-living"}, {"limit": 5}, {"entity_id": "climate.x"}, {"id2": None}]
)
async def test_an_extra_argument_is_refused_and_nothing_is_decided_by_it(
    home: Home, ask: Asker, extra: dict[str, Any]
) -> None:
    runtime = await build(home, ASKING)
    snapshot = runtime.snapshot
    error = await error_of(ask, **extra)
    assert error["code"] == "invalid_format"
    assert runtime.snapshot is snapshot
    assert_whole_answer(await ask())  # the next, plain question is answered as before


# --- a failed evaluation, no snapshot, a snapshot too old or from the future ---------------------


async def test_with_no_snapshot_at_all_nothing_is_shown_as_current(home: Home, ask: Asker) -> None:
    home.vt()
    home.add_zone("z1")
    home.link("z1")
    with patch.object(runtime_module, "read_central", side_effect=RuntimeError("boom")):
        runtime = await set_up_entry(home)
        await home.advance(120)
        assert runtime.snapshot is None
        answer = await ask()
    assert_whole_answer(answer)
    assert answer["reason"] == "evaluation_failed"
    assert answer["zones"] == []
    assert answer["house"] is None
    assert answer["others"] == []  # nothing is known of them either
    assert answer["answer"] in ("idle", "defer")  # never "heat" without a judged evaluation


async def test_a_failure_then_a_recovery_shows_the_zones_again(home: Home, ask: Asker) -> None:
    await build(home, ASKING)
    failing = patch.object(runtime_module, "read_central", side_effect=RuntimeError("boom"))
    with failing:
        await home.advance(60)
        failed = await ask()
    assert failed["reason"] == "evaluation_failed"
    assert failed["zones"] == []
    assert failed["house"] is None
    await home.advance(60)
    recovered = await ask()
    assert recovered["reason"] != "evaluation_failed"
    assert [zone["id"] for zone in recovered["zones"]] == ["entry-living"]
    assert recovered["house"] is not None


@pytest.mark.parametrize(
    ("seconds", "current"),
    [
        (0, True),
        (60, True),
        (int(ANSWER_MAX_AGE_S) - 1, True),
        (int(ANSWER_MAX_AGE_S) + 1, False),
        (int(ANSWER_MAX_AGE_S) + 600, False),
        (-1, False),
        (-3600, False),
    ],
    ids=lambda v: f"{v}",
)
async def test_a_snapshot_is_current_only_within_zero_and_the_answers_limit(
    home: Home, freezer: FrozenDateTimeFactory, seconds: int, current: bool
) -> None:
    """119 s old is shown, 121 s old and one from the future (−1 s) are not: the widgets never see
    a zone as it was long ago, or as it will be. Asked as the command does, without the loop
    running (so no tick re-evaluates meanwhile)."""
    runtime = await build(home, ASKING)
    assert runtime.snapshot is not None
    at = dt_util.utc_from_timestamp(runtime.snapshot.at)
    freezer.move_to(at + timedelta(seconds=seconds))
    answer = websocket_api.dashboard_view(home.hass, runtime)
    assert_whole_answer(json.loads(json.dumps(answer)))
    if current:
        assert answer["reason"] != "evaluation_failed"
        assert [zone["id"] for zone in answer["zones"]] == ["entry-living"]
        assert answer["house"] is not None
    else:
        assert answer["reason"] == "evaluation_failed"
        assert answer["zones"] == []
        assert answer["house"] is None
        assert answer["others"] == []  # known on its own, here none
    assert answer["answer"] == runtime.answer.value  # the answer is the runtime's, whatever its age


async def test_an_old_snapshot_keeps_only_what_is_known_on_its_own(
    home: Home, freezer: FrozenDateTimeFactory
) -> None:
    house = replace(HEATED, horizon_s=900)
    runtime = await build(home, house)
    assert runtime.snapshot is not None
    freezer.move_to(dt_util.utc_from_timestamp(runtime.snapshot.at) + timedelta(seconds=121))
    answer = websocket_api.dashboard_view(home.hass, runtime)
    assert answer["reason"] == "evaluation_failed"
    assert answer["zones"] == []
    assert answer["house"] is None
    assert answer["others"] == ["entry-garage"]  # the thermostats not counted, as last known
    assert {issue["id"] for issue in answer["issues"]} >= {"thresholds_zero"}


# --- wrong data: nothing wrong decided, nothing crashes ------------------------------------------

NAN = float("nan")
INF = float("inf")


WRONG_TEMPERATURES: list[dict[str, Any]] = [
    {"current_temperature": NAN},
    {"current_temperature": INF},
    {"current_temperature": -INF},
    {"current_temperature": "warm"},
    {"current_temperature": True},
    {"current_temperature": [20.0]},
    {"target_temperature": NAN},
    {"target_temperature": INF},
    {"target_temperature": "21"},
    {"target_temperature": None},
]
WRONG_DEMANDS: list[dict[str, Any]] = [
    {"on_percent": NAN},
    {"on_percent": INF},
    {"on_percent": "full"},
    {"on_percent": None},
    {"on_percent": 45},  # a percentage given where a fraction is meant
    {"on_percent": -0.5},
    {"on_percent": 7.0},
]


async def asked_with(home: Home, ask: Asker, zone: Z) -> dict[str, Any]:
    await build(home, H(zones=(zone,), horizon_s=1500))
    answer = await ask()
    assert_whole_answer(answer)
    return answer


async def test_the_zone_of_the_wrong_figures_asks_when_its_data_are_right(
    home: Home, ask: Asker
) -> None:
    """The control of the two tests below: with right data this very zone calls, so that no wrong
    figure leaves it quiet by being quiet anyway."""
    answer = await asked_with(home, ask, Z("entry-living", "Living room", lack=1.2, demand=0.97))
    assert answer["answer"] == "heat"
    assert answer["zones"][0]["state"] == "asks"


@pytest.mark.parametrize("values", WRONG_TEMPERATURES, ids=repr)
async def test_a_wrong_temperature_is_no_shortfall_and_so_no_call(
    home: Home, ask: Asker, values: dict[str, Any]
) -> None:
    """Whatever VT's temperatures hold, the answer is whole JSON, every figure finite or null; a
    value that is not a temperature is no shortfall, and a zone that calls by temperature does not
    call without one."""
    zone = Z("entry-living", "Living room", lack=1.2, demand=0.97, values=values)
    answer = await asked_with(home, ask, zone)
    [row] = answer["zones"]
    assert row["shortfall"] is None
    wrong, right = "temperature", "setpoint"
    if "target_temperature" in values:
        wrong, right = right, wrong
    assert row[wrong] is None
    assert row[right] is not None
    assert not row["fill"]
    assert row["to_end"] is None
    assert answer["answer"] != "heat"
    assert row["state"] is None


@pytest.mark.parametrize("values", WRONG_DEMANDS, ids=repr)
async def test_a_wrong_demand_is_no_demand_and_so_no_call(
    home: Home, ask: Asker, values: dict[str, Any]
) -> None:
    """A demand that is not a fraction between 0 and 1 (a percentage, a negative, text, NaN) is
    none: a zone that would call on its demand does not."""
    zone = Z("entry-living", "Living room", lack=0.1, demand=0.97, way="percent", values=values)
    answer = await asked_with(home, ask, zone)
    [row] = answer["zones"]
    assert (row["demand"], row["asked_w"], row["end_w"]) == (None, None, None)
    assert answer["answer"] != "heat"
    assert row["state"] is None


async def test_a_thermostat_unticked_in_vt_moves_to_the_other_thermostats(
    home: Home, ask: Asker
) -> None:
    """The user unticks a zone in VT's own settings: it leaves ``zones`` and is listed in
    ``others`` (the plugin shows it, never counts it)."""
    house = H(
        zones=(
            Z("entry-living", "Living room", lack=1.2, demand=0.97, cold_min=3),
            Z("entry-bedroom", "Bedroom", lack=0.0, demand=0.1),
        ),
        horizon_s=600,
    )
    await build(home, house)
    entry = home.hass.config_entries.async_get_entry("entry-bedroom")
    assert entry is not None
    home.hass.config_entries.async_update_entry(
        entry, data={**entry.data, "used_by_controls_central_boiler": False}
    )
    await home.advance(2 * TICK_S)
    answer = await ask()
    assert [zone["id"] for zone in answer["zones"]] == ["entry-living"]
    assert answer["others"] == ["entry-bedroom"]
    assert set(answer["others"]).isdisjoint(zone["id"] for zone in answer["zones"])


async def test_a_zone_that_cannot_be_read_does_not_hide_the_ones_that_can(
    home: Home, ask: Asker
) -> None:
    house = H(
        zones=(
            Z("entry-living", "Living room", lack=1.2, demand=0.97, cold_min=3),
            Z("entry-study", "Study", problem="not_ready", values={"has_prop": False}),
            Z("entry-loft", "Loft", problem="unlinked"),
        ),
        horizon_s=600,
    )
    await build(home, house)
    answer = await ask()
    assert_whole_answer(answer)
    rows = {zone["id"]: zone for zone in answer["zones"]}
    assert rows["entry-living"]["state"] == "asks"
    assert rows["entry-study"]["role"] == "unsure"
    assert rows["entry-loft"]["role"] == "unreadable"
    for uid in ("entry-study", "entry-loft"):
        assert rows[uid]["state"] is None
        assert rows[uid]["shortfall"] is None
        assert rows[uid]["temperature"] is None
        assert rows[uid]["setpoint"] is None
    assert answer["answer"] == "heat"  # the readable zone decides; an unreadable one calls nothing
