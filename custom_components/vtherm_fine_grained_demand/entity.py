"""The base of the plugin's entities, and what they show of a snapshot.

One device per entry (a service). Every entity follows the runtime: it is written after each
evaluation, unavailable before the first one and once the plugin stops. The values are codes —
enum values, whole or rounded numbers, UTC times in ISO 8601 — translated by Home Assistant from
the entity's ``state`` and ``state_attributes`` texts; the zones' titles are VT's own, read at run
time. No value names an entity id.

The plugin observes only (plan-0.1, O2): what these entities show is what the plugin would do,
not a signal to act on (E3-32). While the last evaluation failed, the zones are not shown as
present ones: the heat call's lists are empty and each zone's request is unknown (E3-25).
"""

from __future__ import annotations

import math
from datetime import UTC, datetime
from enum import StrEnum
from typing import TYPE_CHECKING, Any, Final

from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import DOMAIN
from .core.house import UNREADABLE as UNREADABLE_BLOCKS
from .core.house import Outcome, Role, ZoneShare
from .core.zone import Block

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry

    from .options import Settings
    from .runtime import FgdRuntime, Snapshot, ZoneView

__all__ = [
    "FAILED_REASON",
    "MANUFACTURER",
    "MODE_OBSERVE",
    "SKIPPED_BLOCKS",
    "UNREADABLE_BLOCKS",
    "FgdEntity",
    "PowerCriterion",
    "ZoneRequest",
    "heat_call_attributes",
    "iso",
    "zone_attributes",
    "zone_request_state",
]

SKIPPED_BLOCKS: Final = frozenset({Block.ZONE_OFF, Block.WINDOW_OPEN})
"""A zone blocked for these is known not to need heat: its request is "skipped"."""
MODE_OBSERVE: Final = "observe"
"""The plugin's mode in 0.1: it observes only."""
FAILED_REASON: Final = "evaluation_failed"
"""The heat call's reason while the last evaluation failed."""
MANUFACTURER: Final = "VTherm Fine-Grained Demand"
"""The device's manufacturer: the product's proper name, not translated."""

_FULL: Final = 1.0
_PARTIAL: Final = 0.5


class ZoneRequest(StrEnum):
    """A zone's request to the boiler, as its sensor shows it."""

    NONE = "none"
    PARTIAL = "partial"
    FULL = "full"
    SKIPPED = "skipped"
    """Off, or its window open: known not to need heat."""


class PowerCriterion(StrEnum):
    """VT's power criterion as the plugin judges it."""

    ON = "on"
    OFF = "off"
    NOT_SET = "not_set"
    """No start value in the settings: the criterion is not used."""


def _finite(value: object) -> float | None:
    """The value as a finite number; None for anything else (an int too large for a float too)."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    try:
        number = float(value)
    except OverflowError:
        return None
    return number if math.isfinite(number) else None


def iso(seconds: float | None) -> str | None:
    """A time in UTC seconds as ISO 8601; None for None or a value that is not a usable time."""
    number = _finite(seconds)
    if number is None:
        return None
    try:
        return datetime.fromtimestamp(number, tz=UTC).isoformat()
    except OverflowError, OSError, ValueError:
        return None


def _rounded(value: object, digits: int) -> float | None:
    """A finite number rounded to ``digits``; None for anything else."""
    number = _finite(value)
    return None if number is None else round(number, digits)


def _percent(value: object) -> int | None:
    """A share 0–1 as a whole percentage; None for anything that is not a finite number."""
    number = _finite(value)
    return None if number is None else round(number * 100)


def _pairs(snapshot: Snapshot) -> list[tuple[ZoneView, ZoneShare]]:
    """Each zone with its share in the decision; none when the decision names no zone (wrong
    parameters, no clock) or does not match the zones."""
    shares = snapshot.decision.zones
    if len(shares) != len(snapshot.zones):
        return []
    return list(zip(snapshot.zones, shares, strict=True))


def heat_call_attributes(
    snapshot: Snapshot, answer: Outcome, failed: bool, settings: Settings
) -> dict[str, Any]:
    """The heat call's attributes: the answer, why, VT's boiler beside it, and the zones. While
    the last evaluation failed, nothing of the last snapshot is shown as current: VT's boiler,
    its source, the requests and the power criterion are None, the zone lists empty."""
    decision, central = snapshot.decision, snapshot.central
    pairs = [] if failed else _pairs(snapshot)
    if settings.house.power_on_w is None:
        power = PowerCriterion.NOT_SET
    else:
        power = PowerCriterion.ON if decision.power_on else PowerCriterion.OFF
    return {
        "answer": answer.value,
        "reason": FAILED_REASON if failed else decision.reason.value,
        "mode": MODE_OBSERVE,
        "vt_boiler": None if failed else central.boiler.value,
        "vt_boiler_source": None if failed else central.boiler_source.value,
        "requests": None if failed else _rounded(decision.weighted, 2),
        "power_criterion": None if failed else power.value,
        "zones_calling": [
            {
                "zone": view.title,
                "rule": share.reason.value if share.reason is not None else "none",
                "request": "full" if view.result.request >= _FULL else "partial",
            }
            for view, share in pairs
            if share.role is Role.COUNTED and share.weighted > 0
        ],
        "zones_not_open": [
            view.title for view, share in pairs if share.role in (Role.CLOSED, Role.OPENING_UNKNOWN)
        ],
        "zones_unreadable": [view.title for view, share in pairs if share.role is Role.UNREADABLE],
        "zones_counted": len(snapshot.zones),
    }


def zone_request_state(view: ZoneView, failed: bool) -> ZoneRequest | None:
    """A zone's request; None (unknown) while it cannot be read or the last evaluation failed."""
    result = view.result
    if failed or view.problem is not None or result.blocked in UNREADABLE_BLOCKS:
        return None
    if result.blocked in SKIPPED_BLOCKS:
        return ZoneRequest.SKIPPED
    if result.request >= _FULL:
        return ZoneRequest.FULL
    if result.request >= _PARTIAL:
        return ZoneRequest.PARTIAL
    return ZoneRequest.NONE


def zone_attributes(view: ZoneView, share: ZoneShare | None, settings: Settings) -> dict[str, Any]:
    """A zone request sensor's attributes: why, rounded so they change at whole units only."""
    result = view.result
    return {
        "rule": result.reason.value,
        "role": share.role.value if share is not None else None,
        "blocked": result.blocked.value if result.blocked is not None else None,
        "problem": view.problem.value if view.problem is not None else None,
        "alone": view.unique_id in settings.alone,
        "open": result.open,
        "demand": _percent(result.demand),
        "shortfall": _rounded(result.shortfall, 1),
        "waiting_since": iso(result.state.cold_since),
        "settled": result.settled,
        "asking_share": _percent(view.asking_share),
        "rogue": view.rogue,
        "never": [reason.value for reason in view.never],
    }


class FgdEntity(Entity):
    """An entity of the plugin, on the entry's one device, written after each evaluation."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(
        self,
        runtime: FgdRuntime,
        entry: ConfigEntry,
        key: str,
        *,
        unique_suffix: str | None = None,
    ) -> None:
        self.runtime = runtime
        unique_id = f"{entry.entry_id}_{key}"
        if unique_suffix is not None:
            unique_id = f"{unique_id}_{unique_suffix}"
        self._attr_unique_id = unique_id
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer=MANUFACTURER,
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def available(self) -> bool:
        """Available once the plugin has evaluated, until it stops."""
        return not self.runtime.stopped and self.runtime.snapshot is not None

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self.runtime.async_add_listener(self._handle_update))

    @callback
    def _handle_update(self) -> None:
        self.async_write_ha_state()
