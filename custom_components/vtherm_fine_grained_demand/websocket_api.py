"""What the plugin's widgets in the VTherm Dashboard read: one command, ``dashboard``.

Read only, for any signed-in user, as the plugin's entities are: it says what the entities and the
repairs already show, worked out by the same functions (``entity.heat_call_attributes``,
``zone_request_state``, ``zone_attributes``) and never again from the zones. It reads the runtime's
last snapshot, the settings now in force and the repairs in memory; it never evaluates, never
writes and never calls a service, so no number of questions can reach the heating. Nothing here
names an entity id.

**What is not current is not shown as current.** While the runtime's last evaluation failed, there
is no snapshot, or the snapshot is older than the answer may be (``ANSWER_MAX_AGE_S``, or from the
future), the reason is "evaluation_failed", no zone and no figure of the house is sent, and only
what is known on its own (the thermostats not counted, the repairs, the settings) stays.

The command is registered once per run of Home Assistant (one cannot be taken back) and answers
from the entry that is running; with none, the error ``not_running``. An error inside the answer
is Home Assistant's to catch and report.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any, Final

import probatio
from homeassistant.components.websocket_api import async_register_command
from homeassistant.components.websocket_api.connection import ActiveConnection
from homeassistant.components.websocket_api.decorators import websocket_command
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import UnitOfTemperature
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import issue_registry as ir
from homeassistant.util import dt as dt_util
from homeassistant.util.hass_dict import HassKey
from homeassistant.util.unit_conversion import TemperatureConverter

from .const import DOMAIN
from .core.answer import ANSWER_MAX_AGE_S
from .core.zone import temperature_of
from .entity import FAILED_REASON, delta, heat_call_attributes, zone_attributes, zone_request_state
from .issues import HOUSE_KEYS, known_issue, zone_prefix

if TYPE_CHECKING:
    from .options import Settings
    from .runtime import FgdRuntime, Snapshot, ZoneView

__all__ = ["COMMAND", "NOT_RUNNING", "async_register", "dashboard_view", "running_runtime"]

COMMAND: Final = f"{DOMAIN}/dashboard"
"""The command's name, as the widgets (``frontend/src/poll.ts``) send it."""
NOT_RUNNING: Final = "not_running"
"""The error code while no entry of the plugin is running."""

_REGISTERED: HassKey[bool] = HassKey(f"{DOMAIN}_websocket")
_HOUSE_ORDER: Final = {str(key): index for index, key in enumerate(HOUSE_KEYS)}


def _finite(value: object) -> float | None:
    """The value as a finite number; None for anything else (a bool, text, NaN, infinity, an int
    too large for a float)."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    try:
        number = float(value)
    except OverflowError:
        return None
    return number if math.isfinite(number) else None


def _rounded(value: object, digits: int) -> float | None:
    """A finite number rounded to ``digits`` decimals; None for anything else."""
    number = _finite(value)
    return None if number is None else round(number, digits)


def _whole(value: object) -> int | None:
    """A finite number as a whole number; None for anything else."""
    number = _finite(value)
    return None if number is None else round(number)


def _waiting_min(view: ZoneView, snapshot: Snapshot) -> int | None:
    """Whole minutes from the start of the zone's wait to the snapshot; None while there is none."""
    since = _finite(view.result.state.cold_since)
    at = _finite(snapshot.at)
    if since is None or at is None:
        return None
    return max(0, math.floor((at - since) / 60.0))


def _scaled(value: object, factor: float) -> int | None:
    """A finite number times ``factor`` as a whole number; None for anything else."""
    number = _finite(value)
    return None if number is None else round(number * factor)


def _temperature(value: object, shown: bool, unit: str) -> float | None:
    """A temperature in °C, in Home Assistant's ``unit`` to two decimals; None unless ``shown``, and
    for a value that is no temperature."""
    celsius = temperature_of(value)
    if celsius is None or not shown:
        return None
    return _rounded(TemperatureConverter.convert(celsius, UnitOfTemperature.CELSIUS, unit), 2)


def _zone_order(row: dict[str, Any]) -> tuple[bool, float, str, str]:
    """The largest shortfall first, a zone with none known last, then by title (and id)."""
    shortfall = row["shortfall"]
    if shortfall is None:
        return (True, 0.0, str(row["title"]).casefold(), str(row["id"]))
    return (False, -float(shortfall), str(row["title"]).casefold(), str(row["id"]))


def _zones(snapshot: Snapshot, settings: Settings, unit: str) -> list[dict[str, Any]]:
    """The counted zones as the widgets show them, the largest shortfall first, those with none
    known last, then by title."""
    shares = snapshot.decision.zones
    aligned = len(shares) == len(snapshot.zones)
    rows: list[dict[str, Any]] = []
    for index, view in enumerate(snapshot.zones):
        attributes = zone_attributes(view, shares[index] if aligned else None, settings, unit)
        state = zone_request_state(view, False)
        given = view.reading.given
        # A zone that is off or has its window open is "fresh" at any age: its temperature is shown
        # only while it is recent itself.
        known = given.fresh is True
        recent = known and view.reading.temperature_recent
        rows.append(
            {
                "id": view.unique_id,
                "title": view.title if view.title.strip() else view.unique_id,
                "state": state.value if state is not None else None,
                "role": attributes["role"],
                "rule": attributes["rule"],
                "blocked": attributes["blocked"],
                "problem": attributes["problem"],
                "alone": attributes["alone"],
                "demand": attributes["demand"],
                "temperature": _temperature(given.current, recent, unit),
                "setpoint": _temperature(given.target, known, unit),
                "shortfall": delta(view.result.shortfall, unit, 2),
                "waiting_min": _waiting_min(view, snapshot),
            }
        )
    return sorted(rows, key=_zone_order)


def _issues(hass: HomeAssistant) -> list[dict[str, Any]]:
    """This plugin's repairs that are active and not ignored: the house's in the order of
    ``HOUSE_KEYS``, then the zones' by id. The key is the repair's text in the plugin's own
    translations."""
    registry = ir.async_get(hass)
    found = [
        issue
        for issue in list(registry.issues.values())
        if issue.domain == DOMAIN
        and issue.active
        and issue.dismissed_version is None
        and known_issue(issue.issue_id)
    ]
    found.sort(
        key=lambda issue: (
            zone_prefix(issue.issue_id) is not None,
            _HOUSE_ORDER.get(issue.issue_id, len(_HOUSE_ORDER)),
            issue.issue_id,
        )
    )
    rows: list[dict[str, Any]] = []
    for issue in found:
        placeholders = {
            str(name): value
            for name, value in (issue.translation_placeholders or {}).items()
            if isinstance(value, str)
        }
        rows.append(
            {
                "id": issue.issue_id,
                "key": issue.translation_key if isinstance(issue.translation_key, str) else "",
                "placeholders": placeholders,
            }
        )
    return rows


def _limits(runtime: FgdRuntime, unit: str) -> dict[str, Any]:
    """The settings now in force that the shown rules use: those of the options just saved."""
    zone, house = runtime.settings.zone, runtime.settings.house
    return {
        "call_on": _rounded(house.call_on, 2),
        "call_off": _rounded(house.call_off, 2),
        "power_on_w": _whole(house.power_on_w),
        "power_off_w": _whole(house.power_off_w),
        "demand_on": _scaled(zone.request_on, 100.0),
        "demand_off": _scaled(zone.request_off, 100.0),
        "demand_rule": zone.demand_rule,
        "wait_on": delta(zone.wait_on_k, unit, 2),
        "wait_min": _scaled(zone.wait_s, 1.0 / 60.0),
        "very_cold_on": delta(zone.level2_shortfall_k, unit, 2),
        "partial_on": delta(zone.partial_on_k, unit, 2) if zone.partial_shortfall else None,
    }


def dashboard_view(hass: HomeAssistant, runtime: FgdRuntime) -> dict[str, Any]:
    """The answer of the command, every key always present. Reads only; see the module."""
    settings = runtime.settings
    snapshot = runtime.snapshot
    unit = str(hass.config.units.temperature_unit)
    answer = runtime.answer
    control = runtime.control
    failed = runtime.failed or snapshot is None
    if snapshot is not None and not failed:
        age = dt_util.utcnow().timestamp() - snapshot.at
        failed = not 0.0 <= age <= ANSWER_MAX_AGE_S

    reason = FAILED_REASON
    others: list[str] = []
    zones: list[dict[str, Any]] = []
    house: dict[str, Any] | None = None
    if snapshot is not None:
        attributes = heat_call_attributes(
            snapshot, answer, failed, settings, control, runtime.blind
        )
        reason = str(attributes["reason"])
        others = list(snapshot.others)
        if not failed:
            zones = _zones(snapshot, settings, unit)
            house = {
                "requests": attributes["requests"],
                "power_w": (
                    None if settings.house.power_on_w is None else _whole(snapshot.decision.power_w)
                ),
            }
    return {
        "answer": answer.value,
        "reason": reason,
        "control": control.state.value,
        "unit": unit,
        "zones": zones,
        "others": others,
        "issues": _issues(hass),
        "house": house,
        "limits": _limits(runtime, unit),
    }


def running_runtime(hass: HomeAssistant) -> FgdRuntime | None:
    """The loaded entry's runtime, if it has not stopped; there is at most one entry."""
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.state is not ConfigEntryState.LOADED:
            continue
        runtime: FgdRuntime | None = getattr(entry, "runtime_data", None)
        if runtime is not None and not runtime.stopped:
            return runtime
    return None


@websocket_command({probatio.Required("type"): COMMAND})
@callback
def ws_dashboard(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """The widgets' question: the plugin's answer as it stands, from memory."""
    runtime = running_runtime(hass)
    if runtime is None:
        connection.send_error(msg["id"], NOT_RUNNING, "The plugin is not running")
        return
    connection.send_result(msg["id"], dashboard_view(hass, runtime))


@callback
def async_register(hass: HomeAssistant) -> None:
    """Register the command, once per run of Home Assistant."""
    if hass.data.get(_REGISTERED):
        return
    async_register_command(hass, ws_dashboard)
    hass.data[_REGISTERED] = True
