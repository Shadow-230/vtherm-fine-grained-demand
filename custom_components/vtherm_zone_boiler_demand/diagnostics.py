"""The diagnostics download: the versions, the entry, and — while the plugin runs — its settings,
its last snapshot in full, its stored totals and its repairs (each one's hold, key, and whether
Home Assistant shows it or the user ignored it; no placeholder, so no zone title). Every
temperature difference is in kelvin, and a line says so (``temperature_differences``).

Besides the snapshot, the runtime's part holds what VT gets and whether it follows: the command,
the answer and its age, whether the plugin is blind, and the control with its state.

``heat`` is what the sensor "Heat unavailable" shows, with the boiler's command as worked out and
how long it has been off; None while it is not kept.

Redacted (E3-14): the zones' titles (they may name people), every entity id (VT's climates, the
boiler's pump, the one that holds the heating off) and a boiler pick stored by an older build. VT's
entry ids stay: they are random, and let a maintainer match VT's own diagnostics. Everything is
plain data — enums as their values, sets as sorted lists, a number that is not finite as None — so
Home Assistant's JSON encoder takes it. An entry that is not running gives what it can; nothing here
needs a snapshot.
No import of VT or of its API library: VT's version comes from Home Assistant's integration
loader.
"""

from __future__ import annotations

import dataclasses
import logging
import math
from collections.abc import Mapping
from enum import Enum
from typing import TYPE_CHECKING, Any, Final

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import __version__ as HA_VERSION
from homeassistant.helpers import issue_registry as ir
from homeassistant.loader import async_get_integration

from .const import DOMAIN
from .heat import HEAT_KEY
from .issues import WATCHER_KEY
from .options import settings_from_options
from .runtime import ZbdRuntime
from .zones import VT_DOMAIN

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant

    from .runtime import Snapshot

_LOGGER = logging.getLogger(__name__)

TO_REDACT: Final = frozenset({"title", "entity_id", "boiler_entity_id", "pump_entity_id"})
"""The keys redacted wherever they occur."""

TEMPERATURE_DIFFERENCES: Final = "kelvin"
"""The unit of every temperature difference in the diagnostics (options, settings, snapshot),
whatever Home Assistant's unit: the plugin keeps kelvin inside and converts at its edges only."""

_INT_MAX: Final = 2**63 - 1
"""Home Assistant's JSON encoder takes no integer beyond 64 bits."""


def plain(value: object) -> Any:
    """``value`` as JSON-safe data: dataclasses as mappings, enums as their values, sets as
    sorted lists, a number that is not finite (or an integer too large) as None, anything else
    unknown as its text."""
    if value is None or isinstance(value, bool | str):
        return value
    if isinstance(value, Enum):
        return plain(value.value)
    if isinstance(value, int):
        return value if -_INT_MAX - 1 <= value <= _INT_MAX else None
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {item.name: plain(getattr(value, item.name)) for item in dataclasses.fields(value)}
    if isinstance(value, Mapping):
        return {str(key): plain(item) for key, item in value.items()}
    if isinstance(value, set | frozenset):
        return sorted((plain(item) for item in value), key=str)
    if isinstance(value, list | tuple):
        return [plain(item) for item in value]
    return str(value)


async def _version(hass: HomeAssistant, domain: str) -> str | None:
    """An integration's version as Home Assistant's loader knows it; None when it is not
    installed or has none."""
    try:
        integration = await async_get_integration(hass, domain)
    except Exception:
        _LOGGER.debug("No version of %s", domain, exc_info=True)
        return None
    version = integration.version
    return None if version is None else str(version)


def _snapshot(snapshot: Snapshot | None) -> dict[str, Any] | None:
    if snapshot is None:
        return None
    return {
        "at": plain(snapshot.at),
        "decision": plain(snapshot.decision),
        "boiler_on": snapshot.boiler_on,
        "central": plain(snapshot.central),
        "threshold_w": plain(snapshot.threshold_w),
        "registration": plain(snapshot.registration),
        "others": len(snapshot.others),
        "compare": plain(snapshot.compare),
        "zones": [plain(view) for view in snapshot.zones],
        "held_off": snapshot.held_off,
        "held_for_s": plain(snapshot.held_for_s),
        "held_off_signal": plain(snapshot.held_off_signal),
    }


def _heat(hass: HomeAssistant) -> dict[str, Any] | None:
    """What "Heat unavailable" shows, and why; None without its watch, or when it cannot be read."""
    watch = hass.data.get(HEAT_KEY)
    if watch is None:
        return None
    try:
        return {
            "unavailable": watch.unavailable,
            "reason": watch.reason.value,
            "pump": watch.pump.value,
            "boiler": watch.boiler,
            "off_for_s": plain(watch.off_for_s),
        }
    except Exception:
        _LOGGER.debug("The heat from the boiler could not be read", exc_info=True)
        return None


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    """The plugin's diagnostics, redacted."""
    data: dict[str, Any] = {
        "versions": {
            "plugin": await _version(hass, DOMAIN),
            "home_assistant": HA_VERSION,
            "versatile_thermostat": await _version(hass, VT_DOMAIN),
        },
        "entry": {"state": plain(entry.state), "options": plain(dict(entry.options))},
        "temperature_differences": TEMPERATURE_DIFFERENCES,
    }
    runtime = getattr(entry, "runtime_data", None)
    if isinstance(runtime, ZbdRuntime):
        _settings, problems = settings_from_options(entry.options)
        data["settings"] = plain(runtime.settings)
        data["settings_problems"] = list(problems)
        control = runtime.control
        data["runtime"] = {
            "command": runtime.command,
            "answer": plain(runtime.answer),
            "answer_age_s": plain(runtime.answer_age_s),
            "blind": runtime.blind,
            "clock": plain(runtime.now()),
            "control": {**plain(control), "state": control.state.value},
            "failed": runtime.failed,
            "stopped": runtime.stopped,
        }
        data["heat"] = _heat(hass)
        data["snapshot"] = _snapshot(runtime.snapshot)
        data["totals"] = plain(runtime.totals)
        data["issues"] = _issues(hass, entry)
    return async_redact_data(data, TO_REDACT)


def _issues(hass: HomeAssistant, entry: ConfigEntry) -> dict[str, Any]:
    """The repairs as the watcher holds them and as Home Assistant shows them, by issue id (VT's
    entry ids in the zones' ids, never a title); no placeholders."""
    watcher = hass.data.get(WATCHER_KEY)
    holds = watcher.holds if watcher is not None else {}
    keys = watcher.keys if watcher is not None else {}
    registry = ir.async_get(hass)
    shown = {
        issue.issue_id: issue
        for issue in list(registry.issues.values())
        if issue.domain == DOMAIN and issue.config_entry_id == entry.entry_id
    }
    result: dict[str, Any] = {}
    for issue_id in sorted(holds.keys() | shown.keys()):
        hold = holds.get(issue_id)
        issue = shown.get(issue_id)
        key = keys.get(issue_id)
        if key is None and issue is not None:
            key = issue.translation_key
        result[issue_id] = {
            "raised": hold.raised if hold is not None else None,
            "pending_s": plain(hold.pending_s) if hold is not None else None,
            "key": key,
            "shown": issue is not None and issue.active,
            "ignored": issue is not None and issue.dismissed_version is not None,
        }
    return result
