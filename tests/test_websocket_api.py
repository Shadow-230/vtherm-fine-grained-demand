"""The command the plugin's widgets in the VTherm Dashboard ask (``.../dashboard``).

Written from plan-0.1 item H (§6.1, §6.2, §8 "The command", §15.2, §15.4), not from the code. The
shared answers in ``frontend/tests/fixtures/`` are the contract between this side and the widgets:
each file is one whole answer for one house, the README there says which. The houses are built here
with the same fakes the runtime's tests use (``tests/vt_fakes.py``, ``Home`` of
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

from custom_components.vtherm_fine_grained_demand import runtime as runtime_module
from custom_components.vtherm_fine_grained_demand import websocket_api
from custom_components.vtherm_fine_grained_demand.const import DOMAIN
from custom_components.vtherm_fine_grained_demand.core.answer import ANSWER_MAX_AGE_S
from custom_components.vtherm_fine_grained_demand.runtime import FgdRuntime
from tests.test_runtime import Home, set_up_entry
from tests.vt_fakes import (
    VT_DOMAIN,
    FakeRuntime,
    FakeValve,
    OtherDecider,
    add_vt_entry,
    central_infos,
    reset_vtherm_api_class,
    set_state,
)

FIXTURES = Path(__file__).resolve().parents[1] / "frontend/tests/fixtures"
"""The shared answers: written by the widgets' tests, read here and by them."""
COMMAND = "vtherm_fine_grained_demand/dashboard"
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
    "limits",
}
ZONE_KEYS = {
    "id",
    "title",
    "state",
    "role",
    "rule",
    "blocked",
    "problem",
    "alone",
    "demand",
    "temperature",
    "setpoint",
    "shortfall",
    "waiting_min",
}
LIMIT_KEYS = {
    "call_on",
    "call_off",
    "power_on_w",
    "power_off_w",
    "demand_on",
    "demand_off",
    "demand_rule",
    "wait_on",
    "wait_min",
    "very_cold_on",
    "partial_on",
}
LIMITS_ZONE: dict[str, Any] = {
    "wait_on_k": 0.3,
    "wait_s": 300.0,
    "request_on": 0.95,
    "request_off": 0.10,
    "partial_on_k": 0.25,
    "reached_k": 0.05,
}
"""The zone limits every house sets for itself, so that a shared answer does not move when a
default does (a simulation may move them): the files say what these are."""
LIMITS_HOUSE: dict[str, Any] = {"call_on": 1.0, "call_off": 0.0}


def with_limits(options: dict[str, Any] | None) -> dict[str, Any]:
    """The stored options of a house: its own, over the limits set above."""
    given = options or {}
    return {
        **given,
        "zone": {**LIMITS_ZONE, **given.get("zone", {})},
        "house": {**LIMITS_HOUSE, **given.get("house", {})},
    }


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
    yield house
    await house.stop()


# --- the houses of the shared answers ---------------------------------------------------------


@dataclass(frozen=True)
class Z:
    """One VT thermostat of a house, as its fake runtime and its entry would be."""

    uid: str
    title: str
    lack: float = 0.0
    """How far below its setpoint, in kelvin (negative: above)."""
    demand: float = 0.0
    """VT's on-percent, 0 to 1."""
    cold_min: int | None = None
    """The lack begins this many whole minutes before the question; None: from the start."""
    valve: str = "open"
    """``"open"``, ``"closed"`` or ``"unknown"``: what VT reports of the emitter."""
    opens_s: int | None = None
    """VT reports the emitter active only this many seconds before the question (the valve was
    closed before): the zone is still opening if that is under the opening delay."""
    counted: bool = True
    """Ticked as heating from VT's central boiler."""
    mode: str = "heat"
    """``"heat"``, ``"off"`` or ``"window"`` (off because its window is open)."""
    problem: str | None = None
    """``"stale"``, ``"not_ready"`` or ``"unlinked"``: why VT's data cannot be read."""
    power_w: float | None = None
    """The emitters' power as VT's merged settings carry it."""
    later: tuple[tuple[int, float, float], ...] = ()
    """``(minutes before the question, lack, demand)``: the zone changes then, in turn."""
    infos: dict[str, Any] = field(default_factory=dict)
    """Anything else in the thermostat's merged settings."""
    values: dict[str, Any] = field(default_factory=dict)
    """Anything else in its fake runtime (wrong figures, for the negative tests)."""


@dataclass(frozen=True)
class H:
    """A house: its zones, the plugin's stored options and what VT does."""

    zones: tuple[Z, ...] = ()
    options: dict[str, Any] = field(default_factory=dict)
    unit: str = "°C"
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


NO_FIGURES: dict[str, Any] = {"has_prop": False, "target_temperature": None}
"""A thermostat whose VT gives no demand and no setpoint: the zone shows neither figure."""
REPAIR_ZERO: tuple[str, str, dict[str, str]] = ("thresholds_zero", "thresholds_zero", {})


def unreadable_repair(uid: str, key: str, title: str) -> tuple[str, str, dict[str, str]]:
    return (f"zone_unreadable_{uid}", key, {"zone": title})


HOUSES: dict[str, H] = {
    "heat-requests": H(
        zones=(
            Z("entry-living", "Living room", lack=1.2, demand=0.97, cold_min=3),
            Z("entry-bedroom", "Bedroom", lack=0.6, demand=0.40, cold_min=12),
            Z("entry-hallway", "Hallway", lack=0.4, demand=0.30, cold_min=4),
            Z("entry-kitchen", "Kitchen", lack=0.2, demand=1.0, valve="closed"),
            Z("entry-study", "Study", problem="stale", values=NO_FIGURES),
        ),
        others=("entry-garage",),
        repairs=(REPAIR_ZERO, unreadable_repair("entry-study", "zone_stale", "Study")),
    ),
    "heat-held": H(
        zones=(
            Z("entry-hallway", "Hallway", lack=0.4, demand=0.30, cold_min=4),
            # it asked fully (so the house was calling), then its demand fell under the release
            # with the room at its setpoint (a request ends only then), then came back to a
            # middling one: quiet, and the house holds on to Hallway's half
            Z(
                "entry-living",
                "Living room",
                lack=1.2,
                demand=0.97,
                later=((4, 0.0, 0.05), (1, 0.1, 0.20)),
            ),
        ),
    ),
    "heat-power": H(
        zones=(
            Z("entry-floor", "Floor", lack=0.2, demand=0.60, power_w=3000),
            Z("entry-annex", "Annex", lack=0.2, demand=0.70, valve="closed", power_w=2000),
            Z("entry-guest", "Guest room", lack=0.5, mode="window"),
        ),
        options={"house": {"power_on_w": 1500.0, "power_off_w": 1000.0}},
    ),
    "heat-alone": H(
        zones=(
            Z("entry-attic", "Attic", lack=0.8, demand=0.40, cold_min=14),
            Z("entry-living", "Living room", lack=0.0, demand=0.10),
        ),
        options={"alone": ["entry-attic"]},
    ),
    "heat-empty-title": H(
        zones=(Z("entry-loft", "", lack=0.7, demand=0.99, cold_min=3),),
    ),
    "heat-control-taken": H(
        zones=(Z("entry-living", "Living room", lack=1.2, demand=0.97, cold_min=3),),
        taken=True,
        repairs=(("control_taken", "control_taken", {"decider": "Other plugin"}),),
    ),
    "heat-fahrenheit": H(
        zones=(
            Z("entry-living", "Living room", lack=1.0, demand=0.97, cold_min=3),
            Z("entry-bedroom", "Bedroom", lack=0.5, demand=0.30, cold_min=4),
        ),
        unit="°F",
    ),
    "heat-failed": H(
        zones=(Z("entry-living", "Living room", lack=1.2, demand=0.97, cold_min=3),),
        others=("entry-garage",),
        repairs=(REPAIR_ZERO,),
        fail_for_s=60,
    ),
    "defer-failed": H(
        zones=(Z("entry-living", "Living room", lack=1.2, demand=0.97, cold_min=3),),
        others=("entry-garage",),
        repairs=(REPAIR_ZERO,),
        fail_for_s=180,
    ),
    "defer-active-full-zone": H(
        # the plugin judged, then failed for 150 s (longer than its answer lives), then judged again
        # for 60 s: not trusted yet (180 s), so the answer is defer while its zone asks in full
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
    "idle-no-requests": H(
        zones=(
            Z("entry-bedroom", "Bedroom", lack=0.3, demand=0.15, cold_min=1),
            Z("entry-living", "Living room", lack=0.0, demand=0.12),
            Z("entry-pantry", "Pantry", lack=-0.4, demand=0.0),
            Z("entry-cellar", "Cellar", mode="off", values=NO_FIGURES),
            Z("entry-guest", "Guest room", mode="window", values={"target_temperature": None}),
        ),
        asked=False,
        horizon_s=840,  # VT has not asked for under 15 minutes: no repair about that yet
    ),
    "idle-too-little": H(
        zones=(
            Z("entry-hallway", "Hallway", lack=0.4, demand=0.30, cold_min=4),
            Z("entry-living", "Living room", lack=0.0, demand=0.12),
            Z("entry-bedroom", "Bedroom", lack=-0.3, demand=0.0),
        ),
    ),
    "idle-no-opening": H(
        zones=(
            Z("entry-living", "Living room", lack=1.2, demand=0.98, cold_min=3, valve="closed"),
            Z("entry-bedroom", "Bedroom", lack=0.6, demand=0.40, cold_min=12, valve="closed"),
        ),
    ),
    "idle-opening": H(
        zones=(
            Z(
                "entry-living",
                "Living room",
                lack=1.2,
                demand=0.98,
                cold_min=3,
                valve="closed",
                opens_s=90,
            ),
            Z("entry-bedroom", "Bedroom", lack=0.6, demand=0.40, cold_min=12, valve="closed"),
            Z("entry-hallway", "Hallway", lack=-0.1, demand=0.05),
        ),
    ),
    "idle-too-weak": H(
        zones=(
            Z("entry-living", "Living room", lack=1.2, demand=0.97, cold_min=3),
            Z("entry-bedroom", "Bedroom", lack=0.6, demand=0.40, cold_min=12),
            Z("entry-hallway", "Hallway", lack=0.4, demand=0.30, cold_min=4),
        ),
        options={"level": "advanced", "house": {"call_on": 3.0, "call_off": 1.0}},
    ),
    "idle-opening-unknown": H(
        zones=(
            Z("entry-living", "Living room", lack=1.2, demand=0.98, cold_min=3, valve="unknown"),
            Z("entry-kitchen", "Kitchen", lack=0.0, demand=0.10),
        ),
    ),
    "idle-no-zone-data": H(
        zones=(
            Z("entry-loft", "Loft", problem="not_ready", values={"has_prop": False}),
            Z("entry-study", "Study", problem="stale", values=NO_FIGURES),
        ),
        repairs=(
            unreadable_repair("entry-loft", "zone_not_ready", "Loft"),
            unreadable_repair("entry-study", "zone_stale", "Study"),
        ),
    ),
    "idle-no-zones": H(
        others=("entry-cellar", "entry-garage"),
        repairs=(("no_zones", "no_zones", {}),),
    ),
    "idle-only-joining": H(
        zones=(
            Z("entry-study", "Study", lack=1.2, demand=0.97, cold_min=3),
            Z("entry-attic", "Attic", lack=0.8, demand=0.40, cold_min=14),
            Z("entry-living", "Living room", lack=0.0, demand=0.10),
        ),
        options={"joining": ["entry-attic", "entry-study"]},
    ),
    "idle-custom-limits": H(
        zones=(
            Z("entry-living", "Living room", lack=1.2, demand=0.92, cold_min=7, power_w=1000),
            Z("entry-bedroom", "Bedroom", lack=0.8, demand=0.40, cold_min=16, power_w=1000),
        ),
        options={
            "level": "advanced",
            "zone": {
                "wait_on_k": 0.5,
                "wait_s": 900.0,
                "request_on": 0.9,
                "request_off": 0.15,
                "partial_shortfall": False,
            },
            "house": {
                "call_on": 2.5,
                "call_off": 1.0,
                "power_on_w": 2000.0,
                "power_off_w": 1500.0,
            },
        },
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
    )
    entity_id = f"climate.test_{zone.uid.replace('-', '_')}"
    er.async_get(home.hass).async_get_or_create(
        "climate", VT_DOMAIN, zone.uid, suggested_object_id=entity_id.split(".")[1]
    )
    values: dict[str, Any] = {
        "unique_id": zone.uid,
        "entity_id": entity_id,
        "entry_infos": central_infos(delay=0, safety_delay_min=SAFETY_DELAY_MIN),
        "on_percent": zone.demand,
        "is_device_active": zone.valve == "open",
        "current_temperature": None if lack is None else degrees(SETPOINT - lack, unit),
        "target_temperature": degrees(SETPOINT, unit),
        "last_temperature_measure": dt_util.utcnow(),
        **zone.values,
    }
    fake = FakeRuntime(home.hass, **values)
    home.fakes[zone.uid] = fake
    set_state(home.hass, entity_id, "heat")
    return fake


async def build(home: Home, house: H, *, ask: bool = True) -> FgdRuntime:
    """Stand the house up and set the plugin's entry up through Home Assistant; the zones change
    as their specification says, the time runs ``house.horizon_s`` on 30-second ticks, and VT asks
    the plugin at the end."""
    hass = home.hass
    if house.unit == "°F":
        hass.config.units = US_CUSTOMARY_SYSTEM
    api = home.vt()
    if house.taken:
        api.register_central_boiler_decider(OtherDecider(False))
    if not house.asked:
        home.boiler.starting = True
    for uid in house.others:
        add_vt_entry(hass, uid, counted=False, title=f"Other {uid}")
    changes: dict[int, list[tuple[str, float, float]]] = {}
    openings: dict[int, list[str]] = {}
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
        if zone.power_w is not None:
            fake.entry_infos = {
                **fake.entry_infos,
                "device_power": zone.power_w,
                "power_unit": "W",
            }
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
        if zone.opens_s is not None:
            openings.setdefault(house.horizon_s - zone.opens_s, []).append(zone.uid)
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
    runtime = await set_up_entry(home, with_limits(house.options))
    failing = patch.object(runtime_module, "read_central", side_effect=RuntimeError("boom"))
    elapsed = 0
    while elapsed < house.horizon_s:
        for uid, lack, demand in changes.get(elapsed, []):
            fake = home.fakes[uid]
            fake.current_temperature = degrees(SETPOINT - lack, house.unit)
            fake.on_percent = demand
        for uid in openings.get(elapsed, []):
            home.fakes[uid].is_device_active = True
        if elapsed == house.horizon_s - house.fail_for_s - 2 * TICK_S and house.asked and ask:
            home.boiler.decide()  # VT asks once, as it does at every change on its side
        if house.fail_for_s and elapsed == house.horizon_s - house.fail_for_s:
            failing.start()
            home.cleanups.append(failing.stop)
        if house.recover_s and elapsed == house.horizon_s - house.recover_s:
            failing.stop()
        await home.advance(TICK_S)
        elapsed += TICK_S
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


def assert_whole_answer(answer: dict[str, Any]) -> None:
    """Every key always present, every number finite or null, as the widgets require."""
    assert set(answer) == ANSWER_KEYS
    assert set(answer["limits"]) == LIMIT_KEYS
    assert isinstance(answer["limits"]["demand_rule"], bool)
    assert all(
        finite_or_none(value) for key, value in answer["limits"].items() if key != "demand_rule"
    )
    for zone in answer["zones"]:
        assert set(zone) == ZONE_KEYS
        assert all(
            finite_or_none(zone[key])
            for key in ("demand", "temperature", "setpoint", "shortfall", "waiting_min")
        )
    if answer["house"] is not None:
        assert set(answer["house"]) == {"requests", "power_w"}
        assert all(finite_or_none(value) for value in answer["house"].values())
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
    requests = None if expected["house"] is None else expected["house"]["requests"]
    assert state.attributes["requests"] == requests
    for zone in expected["zones"]:
        sensor = zone_sensor(home.hass, entry.entry_id, zone["id"])
        assert sensor.state == (zone["state"] if zone["state"] is not None else "unknown")
        for key in ("role", "rule", "blocked", "problem", "alone", "demand"):
            assert sensor.attributes[key] == zone[key], (zone["id"], key)
        # the entity names its unit and gives the shortfall in it, to one decimal: the answer's two
        # decimals, rounded again, may differ by a tenth at most
        assert sensor.attributes["temperature_unit"] == expected["unit"]
        if zone["shortfall"] is None:
            assert sensor.attributes["shortfall"] is None
        else:
            assert sensor.attributes["shortfall"] == pytest.approx(zone["shortfall"], abs=0.051)
            assert sensor.attributes["shortfall"] == round(sensor.attributes["shortfall"], 1)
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
    zones=(Z("entry-living", "Living room", lack=1.2, demand=0.97, cold_min=3),),
    horizon_s=600,
)
"""One zone that asks, built quickly."""
QUIET = H(zones=(Z("entry-living", "Living room", lack=0.0, demand=0.10),), horizon_s=600)


async def test_the_function_and_the_command_give_the_same_answer(home: Home, ask: Asker) -> None:
    runtime = await build(home, HOUSES["heat-requests"])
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
        patch.object(FgdRuntime, "async_evaluate", side_effect=AssertionError("evaluated")) as one,
        patch.object(FgdRuntime, "_evaluate", side_effect=AssertionError("evaluated")) as two,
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


async def test_the_limits_are_the_options_just_saved_without_a_reload(
    home: Home, ask: Asker
) -> None:
    runtime = await build(home, ASKING)
    before = (await ask())["limits"]
    assert before == {
        "call_on": LIMITS_HOUSE["call_on"],
        "call_off": LIMITS_HOUSE["call_off"],
        "power_on_w": None,
        "power_off_w": None,
        "demand_on": round(LIMITS_ZONE["request_on"] * 100),
        "demand_off": round(LIMITS_ZONE["request_off"] * 100),
        "demand_rule": True,
        "wait_on": LIMITS_ZONE["wait_on_k"],
        "wait_min": round(LIMITS_ZONE["wait_s"] / 60),
        "very_cold_on": 2.0,
        "partial_on": LIMITS_ZONE["partial_on_k"],
    }
    home.hass.config_entries.async_update_entry(
        home.entry,
        options=with_limits(
            {
                "level": "advanced",
                "zone": {"wait_on_k": 0.45, "wait_s": 1200.0, "partial_shortfall": False},
                "house": {
                    "call_on": 1.5,
                    "call_off": 0.5,
                    "power_on_w": 2000.0,
                    "power_off_w": 1400.0,
                },
            }
        ),
    )
    await home.hass.async_block_till_done()
    assert home.entry.runtime_data is runtime  # not reloaded
    after = (await ask())["limits"]
    assert after["call_on"] == 1.5
    assert after["call_off"] == 0.5
    assert after["power_on_w"] == 2000
    assert after["power_off_w"] == 1400
    assert after["wait_on"] == 0.45
    assert after["wait_min"] == 20
    assert after["partial_on"] is None  # partial requests are off
    assert (after["demand_on"], after["demand_off"]) == (95, 10)  # untouched
    assert after["demand_rule"] is True


async def test_the_demand_rule_switched_off_shows_in_the_limits_and_keeps_the_demand_limits(
    home: Home, ask: Asker
) -> None:
    """The limits say the rule is off; its two thresholds stay what they were (a tile that says
    "not reacting to the demand" still names them)."""
    runtime = await build(home, ASKING)
    home.hass.config_entries.async_update_entry(
        home.entry, options=with_limits({"zone": {"demand_rule": False}})
    )
    await home.hass.async_block_till_done()
    assert home.entry.runtime_data is runtime  # not reloaded
    limits = (await ask())["limits"]
    assert limits["demand_rule"] is False
    assert limits["demand_on"] == round(LIMITS_ZONE["request_on"] * 100)
    assert limits["demand_off"] == round(LIMITS_ZONE["request_off"] * 100)
    assert set(limits) == LIMIT_KEYS


@pytest.mark.parametrize("bad", ["no", 0, None, [False]], ids=repr)
async def test_a_demand_rule_that_is_no_bool_in_the_options_is_not_taken(
    home: Home, ask: Asker, bad: Any
) -> None:
    """Negative: stored settings with a wrong flag are replaced by the defaults, so the answer
    still holds a bool, and the rule that is on by default stays on."""
    runtime = await build(home, ASKING)
    home.hass.config_entries.async_update_entry(
        home.entry, options=with_limits({"zone": {"demand_rule": bad}})
    )
    await home.hass.async_block_till_done()
    assert home.entry.runtime_data is runtime
    limits = (await ask())["limits"]
    assert limits["demand_rule"] is True


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("heat-requests", 2.0),
        ("idle-custom-limits", 2.0),  # no setting of the forms moves the very cold level
        ("heat-fahrenheit", 3.6),
    ],
)
async def test_the_very_cold_level_is_a_difference_in_the_users_unit(
    home: Home, ask: Asker, name: str, expected: float
) -> None:
    """Plan I §3 and §5.7: 2.0 K is the fixed level; a difference is only scaled, never offset."""
    await build(home, HOUSES[name])
    limits = (await ask())["limits"]
    assert limits["very_cold_on"] == expected
    assert isinstance(limits["very_cold_on"], float)
    assert limits["very_cold_on"] > limits["wait_on"]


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
    """Plan H §15.8 item 6: the shortfall is converted by Home Assistant's delta converter from the
    value as it is, and rounded once, to two decimals, as the limits are — so a shortfall at its
    limit reads the same as the limit, and a small one is not a rounded zero."""
    house = H(
        zones=(Z("entry-living", "Living room", lack=lack, demand=0.30),), unit=unit, horizon_s=600
    )
    await build(home, house)
    answer = await ask()
    assert_whole_answer(answer)
    assert answer["unit"] == unit
    assert [zone["shortfall"] for zone in answer["zones"]] == [expected]
    assert isinstance(answer["zones"][0]["shortfall"], float)


@pytest.mark.parametrize("unit", ["°C", "°F"])
@pytest.mark.parametrize(("lack", "limit"), [(0.3, "wait_on"), (0.25, "partial_on")])
async def test_a_shortfall_at_a_limit_reads_the_same_as_the_limit(
    home: Home, ask: Asker, unit: str, lack: float, limit: str
) -> None:
    house = H(
        zones=(Z("entry-living", "Living room", lack=lack, demand=0.30),), unit=unit, horizon_s=600
    )
    await build(home, house)
    answer = await ask()
    assert answer["zones"][0]["shortfall"] == pytest.approx(answer["limits"][limit], abs=1e-9)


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
    house = H(zones=(Z("entry-living", "Living room", lack=lack, demand=0.0),), horizon_s=600)
    await build(home, house)
    assert (await ask())["zones"][0]["shortfall"] == lack


async def test_defer_with_control_active_and_a_full_zone_is_what_the_plugin_really_sends(
    home: Home, ask: Asker
) -> None:
    """The shared answer ``defer-active-full-zone``: the plugin judged the zones again after a gap
    but is not trusted yet; VT is asking it (``active``), the zone asks in full. The widgets say
    "Versatile Thermostat decides" for the house and the thermostat alike."""
    await build(home, HOUSES["defer-active-full-zone"])
    answer = await ask()
    assert answer["answer"] == "defer"
    assert answer["control"] == "active"
    assert answer["reason"] != "evaluation_failed"
    assert [(zone["id"], zone["state"], zone["role"]) for zone in answer["zones"]] == [
        ("entry-living", "full", "counted")
    ]
    assert answer["house"] is not None
    assert answer == shared("defer-active-full-zone")


async def test_a_zone_held_back_with_no_title_is_still_named_by_its_id(
    home: Home, ask: Asker
) -> None:
    """Its switch is off and it asks: role ``joins``, the house idle ``only_joining``, one name."""
    house = replace(
        ASKING,
        zones=(replace(ASKING.zones[0], title=""),),
        options={"joining": ["entry-living"]},
    )
    await build(home, house)
    answer = await ask()
    assert (answer["answer"], answer["reason"]) == ("idle", "only_joining")
    assert [(zone["id"], zone["title"], zone["role"]) for zone in answer["zones"]] == [
        ("entry-living", "entry-living", "joins")
    ]


async def test_a_reload_of_the_entry_gives_the_same_command_again(home: Home, ask: Asker) -> None:
    await build(home, ASKING)
    assert (await ask())["answer"] == "heat"
    assert await home.hass.config_entries.async_reload(home.entry.entry_id)
    await home.hass.async_block_till_done(wait_background_tasks=True)
    await ask.reconnect()
    answer = await ask()
    assert_whole_answer(answer)
    assert answer["limits"]["call_on"] == 1.0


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
        "vt_missing",
    ):
        key = {
            "zone_unreadable_entry-a": "zone_stale",
            "zone_unreadable_entry-b": "zone_not_ready",
            "zone_never_entry-a": "zone_never_open",
            "zone_rogue_entry-a": "zone_rogue",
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
        "zone_never_entry-a",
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
        "custom_components.vtherm_fine_grained_demand.issues.IssueWatcher.async_start",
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
    assert set(answer["limits"]) == LIMIT_KEYS  # the settings are known whatever happened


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
        assert set(answer["limits"]) == LIMIT_KEYS
    assert answer["answer"] == runtime.answer.value  # the answer is the runtime's, whatever its age


async def test_an_old_snapshot_keeps_only_what_is_known_on_its_own(
    home: Home, freezer: FrozenDateTimeFactory
) -> None:
    house = replace(HOUSES["heat-requests"], horizon_s=900)
    runtime = await build(home, house)
    assert runtime.snapshot is not None
    freezer.move_to(dt_util.utc_from_timestamp(runtime.snapshot.at) + timedelta(seconds=121))
    answer = websocket_api.dashboard_view(home.hass, runtime)
    assert answer["reason"] == "evaluation_failed"
    assert answer["zones"] == []
    assert answer["house"] is None
    assert answer["others"] == ["entry-garage"]  # the thermostats not counted, as last known
    assert {issue["id"] for issue in answer["issues"]} >= {"thresholds_zero"}
    assert answer["limits"]["call_on"] == 1.0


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
    """The control of the two tests below: with right data this very zone asks, so that no wrong
    figure leaves it quiet by being quiet anyway."""
    by_wait = await asked_with(home, ask, Z("entry-living", "Living room", lack=1.2, demand=0.0))
    assert by_wait["answer"] == "heat"
    assert by_wait["zones"][0]["state"] == "full"


@pytest.mark.parametrize("values", WRONG_TEMPERATURES, ids=repr)
async def test_a_wrong_temperature_is_no_shortfall_and_so_no_request(
    home: Home, ask: Asker, values: dict[str, Any]
) -> None:
    """Whatever VT's temperatures hold, the answer is whole JSON, every figure finite or null; a
    value that is not a temperature is no shortfall, and what only a shortfall would have asked
    for (here the long wait of a cold zone) is not asked."""
    zone = Z("entry-living", "Living room", lack=1.2, demand=0.0, values=values)
    answer = await asked_with(home, ask, zone)
    [row] = answer["zones"]
    assert row["shortfall"] is None
    wrong, right = "temperature", "setpoint"
    if "target_temperature" in values:
        wrong, right = right, wrong
    assert row[wrong] is None
    assert row[right] is not None
    assert row["waiting_min"] is None
    assert answer["answer"] != "heat"
    assert row["state"] != "full"


@pytest.mark.parametrize("values", WRONG_DEMANDS, ids=repr)
async def test_a_wrong_demand_is_no_demand_and_so_no_request(
    home: Home, ask: Asker, values: dict[str, Any]
) -> None:
    """A demand that is not a fraction between 0 and 1 (a percentage, a negative, text, NaN) is
    none: a zone that would ask on its demand does not."""
    zone = Z("entry-living", "Living room", lack=0.1, demand=0.97, values=values)
    answer = await asked_with(home, ask, zone)
    [row] = answer["zones"]
    assert row["demand"] is None
    assert answer["answer"] != "heat"
    assert row["state"] != "full"


@pytest.mark.parametrize(
    "info",
    [
        {"device_power": NAN, "power_unit": "W"},
        {"device_power": -500, "power_unit": "W"},
        {"device_power": "lots", "power_unit": "W"},
        {"device_power": 1500, "power_unit": "furlongs"},
        {"device_power": 1.5, "power_unit": None},
    ],
    ids=repr,
)
async def test_wrong_power_data_with_the_power_criterion_on_never_gives_a_wrong_figure(
    home: Home, ask: Asker, info: dict[str, Any]
) -> None:
    zone = Z("entry-living", "Living room", lack=0.5, demand=0.6, infos=info, cold_min=2)
    house = H(
        zones=(zone,),
        options={"house": {"power_on_w": 1500.0, "power_off_w": 1000.0}},
        horizon_s=600,
    )
    await build(home, house)
    answer = await ask()
    assert_whole_answer(answer)
    house_part = answer["house"]
    assert house_part is not None
    assert house_part["power_w"] is not None  # the criterion is on: a number, never null here
    assert 0 <= house_part["power_w"] <= 2_000_000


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
    assert rows["entry-living"]["state"] == "full"
    for uid in ("entry-study", "entry-loft"):
        assert rows[uid]["state"] is None
        assert rows[uid]["role"] == "unreadable"
        assert rows[uid]["shortfall"] is None
        assert rows[uid]["temperature"] is None
        assert rows[uid]["setpoint"] is None
    assert answer["answer"] == "heat"  # the readable zone decides; an unreadable one asks nothing
