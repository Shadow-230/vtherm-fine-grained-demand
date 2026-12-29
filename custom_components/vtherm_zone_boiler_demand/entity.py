"""The base of the plugin's entities, and what they show of a snapshot.

One device per entry (a service). Every entity follows the runtime: it is written after each
evaluation, unavailable before the first one and once the plugin stops. The values are codes —
enum values, whole or rounded numbers, UTC times in ISO 8601 — translated by Home Assistant from
the entity's ``state`` and ``state_attributes`` texts; the zones' titles are VT's own, read at run
time. No value names an entity id.

What these entities show is what the plugin answers Versatile Thermostat (VT) and whether VT
follows; they are not a signal to act on (E3-32). The heat call's state is the answer VT gets, not
the last evaluation's result: while the plugin is blind, its last evaluation failed or it
recovers, the two differ. While the last evaluation failed, the zones are not shown as present
ones: the heat call's lists are empty and each zone's request is unknown (E3-25).
"""

from __future__ import annotations

import logging
import math
from collections.abc import Callable
from datetime import UTC, datetime
from enum import StrEnum
from typing import TYPE_CHECKING, Any, Final

from homeassistant.const import UnitOfTemperature
from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import Entity
from homeassistant.util.unit_conversion import TemperatureDeltaConverter

from .const import DOMAIN
from .core.house import UNREADABLE as UNREADABLE_BLOCKS
from .core.house import HouseReason, Outcome, Role, ZoneShare
from .core.params import Way, ZoneSettings, usable_power, usable_threshold, written
from .core.reading import Problem
from .core.zone import Block
from .options import ALONE_FROM, HELPS, TOGETHER

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

    from .options import Settings
    from .runtime import ControlView, Snapshot, ZbdRuntime, ZoneView

__all__ = [
    "FAILED_REASON",
    "MANUFACTURER",
    "NOT_CHOSEN",
    "NOT_READABLE_REASON",
    "SKIPPED_BLOCKS",
    "UNREADABLE_BLOCKS",
    "ZbdEntity",
    "ZbdZoneEntity",
    "ZoneEntities",
    "ZoneRequest",
    "asked_watts",
    "by_threshold",
    "delta",
    "heat_call_attributes",
    "house_asked",
    "house_judged",
    "iso",
    "limit_up",
    "percent",
    "share_of_start",
    "start_by",
    "watts",
    "watts_up",
    "zone_attributes",
    "zone_request_state",
]

_LOGGER = logging.getLogger(__name__)

SKIPPED_BLOCKS: Final = frozenset({Block.ZONE_OFF, Block.WINDOW_OPEN, Block.COOLING})
"""A zone blocked for these is known not to need heat: its request is "skipped"."""
FAILED_REASON: Final = "evaluation_failed"
"""The heat call's reason while the last evaluation failed."""
NOT_READABLE_REASON: Final = "vt_not_readable"
"""The heat call's reason while the plugin is blind: it can read nothing of VT's zones."""
MANUFACTURER: Final = "Zone Boiler Demand for Versatile Thermostat"
"""The device's manufacturer: the product's proper name, not translated."""
NOT_CHOSEN: Final = "not_chosen"
"""A zone's ``way`` while nobody has chosen one."""

_MET: Final = 1e-6
"""A limit is met from this far below it (as in the core)."""
_NOT_JUDGED: Final = frozenset({Block.BAD_PARAMS, Block.NO_CLOCK})
_NOT_KNOWN: Final = frozenset({Role.UNREADABLE, Role.UNSURE, Role.NO_PERCENT})
"""The roles of a zone whose request cannot be told."""


class ZoneRequest(StrEnum):
    """A zone's request to the boiler, as its sensor shows it."""

    NONE = "none"
    ASKS = "asks"
    SKIPPED = "skipped"
    """Off, its window open or cooling: known not to need heat."""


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


def delta(value: object, unit: str, digits: int) -> float | None:
    """A temperature difference given in kelvin (a difference in kelvin is one in °C), in Home
    Assistant's ``unit`` and rounded to ``digits``; None for anything that is not a finite
    number. °F is × 1.8, without 32: Home Assistant's own converter does it."""
    number = _finite(value)
    if number is None:
        return None
    converted = TemperatureDeltaConverter.convert(number, UnitOfTemperature.CELSIUS, unit)
    return _rounded(converted, digits)


def percent(value: object) -> float | None:
    """VT's demand, 0.125 -> 12.5; down to one decimal."""
    number = _finite(value)
    return None if number is None else math.floor((number + _MET) * 1000) / 10


def share_of_start(value: object, digits: int = 3) -> float | None:
    """What zones by temperature fill of their start, 1.0, rounded; never shown as reached while it
    is not. Not capped."""
    number = _finite(value)
    if number is None:
        return None
    if number < 1.0 - _MET:
        return min(round(number, digits), round(1.0 - 10.0**-digits, digits))
    return round(max(number, 1.0), digits)


def watts(value: object) -> int | None:
    """A power, or what a zone asks for, in whole watts."""
    number = _finite(value)
    return None if number is None else round(number)


def watts_up(value: object) -> int | None:
    """A limit in whole watts, up: at the figure shown it is reached."""
    number = _finite(value)
    return None if number is None else math.ceil(number - _MET)


def asked_watts(value: object, threshold: object) -> int | None:
    """What the zones by power ask for together, in whole watts, on the side of VT's power
    threshold (as ``watts_up`` shows it) where it is."""
    shown, start = watts(value), usable_threshold(threshold)
    number, limit = _finite(value), watts_up(start)
    if shown is None or number is None or start is None or limit is None:
        return shown
    reached = number >= start * (1.0 - _MET)
    return max(shown, limit) if reached else min(shown, limit - 1)


def limit_up(value: object, digits: int) -> float | None:
    """A limit in the unit it is shown in, up; never shown lower than it is."""
    number = _finite(value)
    if number is None:
        return None
    scale = 10.0**digits
    return math.ceil((number - _MET) * scale) / scale


def _whole_percent(value: object) -> int | None:
    """A share 0–1 as a whole percentage; None for anything that is not a finite number."""
    number = _finite(value)
    return None if number is None else round(number * 100)


def _pairs(snapshot: Snapshot) -> list[tuple[ZoneView, ZoneShare]]:
    """Each zone with its share in the decision, by its id; none when the decision names no zone
    (wrong parameters, no clock) or misses one."""
    shares = snapshot.decision.zones
    if any(view.unique_id not in shares for view in snapshot.zones):
        return []
    return [(view, shares[view.unique_id]) for view in snapshot.zones]


def by_threshold(settings: ZoneSettings) -> bool:
    """Whether the zone starts the boiler only through VT's power threshold: it calls by power,
    with no power of its own written in."""
    return settings.way is Way.PERCENT and written(settings) is None


def start_by(settings: ZoneSettings) -> str | None:
    """When a zone by power starts the boiler, as the choice on its page; None for any other."""
    if settings.way is not Way.PERCENT:
        return None
    if settings.may_call is False:
        return HELPS
    return TOGETHER if written(settings) is None else ALONE_FROM


def house_judged(snapshot: Snapshot) -> bool:
    """Whether the evaluation could judge the house: only then its sums and its call are known."""
    decision = snapshot.decision
    return decision.outcome is not Outcome.DEFER and decision.reason is not HouseReason.NO_ZONE_DATA


def house_asked(snapshot: Snapshot) -> float | None:
    """The watts the zones by power ask for together; None where the house could not be judged, no
    zone calls by power, or of none of them it is known how much it asks for."""
    shares = [share for view, share in _pairs(snapshot) if view.settings.way is Way.PERCENT]
    known = [
        share
        for share in shares
        if share.role not in _NOT_KNOWN and (share.value is None or share.asked_w is not None)
    ]
    return snapshot.decision.asked_w if known and house_judged(snapshot) else None


def _on_off(value: bool | None) -> str | None:
    """A yes/no VT passed or sent as "on" or "off"; None when VT has not said."""
    if value is None:
        return None
    return "on" if value else "off"


def _reason(decision_reason: str, failed: bool, blind: bool) -> str:
    """Why the answer is what it is. A failed evaluation is named before blindness: it says the
    snapshot is not current, which is the more basic fact."""
    if failed:
        return FAILED_REASON
    if blind:
        return NOT_READABLE_REASON
    return decision_reason


def heat_call_attributes(
    snapshot: Snapshot,
    answer: Outcome,
    failed: bool,
    control: ControlView | None = None,
    blind: bool = False,
    unit: str = UnitOfTemperature.CELSIUS,
) -> dict[str, Any]:
    """The heat call's attributes: the answer VT gets, why, whether VT follows (``control``) and
    what VT said at its last question, and the zones. The answer is the runtime's, not the
    decision's: they differ while the plugin is blind, failed or recovering.

    While the last evaluation failed or the plugin is blind, nothing of the zones is shown as
    current: what they ask for is None, the zone lists empty. The control and VT's last question
    are not of the snapshot (they are as VT last said), so they stay; without a ``control`` they
    are None. VT's power threshold is the one the plugin works with, also while it is blind; None:
    off, or never read. ``asked_w`` as in ``house_asked``. Shortfalls are in Home Assistant's
    temperature ``unit``."""
    decision = snapshot.decision
    current = not failed and not blind
    pairs = _pairs(snapshot) if current else []
    asked = control.asked if control is not None else None
    valued = [(view, share) for view, share in pairs if share.value is not None]
    threshold = None if failed else usable_threshold(snapshot.threshold_w)
    return {
        "answer": answer.value,
        "reason": _reason(decision.reason.value, failed, blind),
        "control": control.state.value if control is not None else None,
        "vt_thresholds": _on_off(asked.thresholds) if asked is not None else None,
        "vt_boiler": _on_off(asked.boiler_on) if asked is not None else None,
        "asked_w": asked_watts(house_asked(snapshot), threshold) if current else None,
        "vt_power_threshold": watts_up(threshold),
        "temperature_unit": unit,
        "zones_calling": [_calling(view, share, unit) for view, share in pairs if share.part > 0],
        "zones_in_call": [view.title for view, share in pairs if share.holds],
        "zones_joining": [
            view.title for view, share in valued if view.result.counts and share.part <= 0
        ],
        "zones_not_open": [
            view.title
            for view, share in valued
            if not view.result.counts and share.role is not Role.HELD_OPEN
        ],
        "zones_unreadable": [
            view.title for view, share in pairs if share.role in (Role.UNREADABLE, Role.UNSURE)
        ],
        "zones_counted": len(snapshot.zones),
    }


def _calling(view: ZoneView, share: ZoneShare, unit: str) -> dict[str, Any]:
    """A zone that counts, with what it lacks or asks for."""
    row: dict[str, Any] = {"zone": view.title, "way": _way(view)}
    if view.settings.way is Way.PERCENT:
        return {**row, "asked_w": watts(share.asked_w)}
    return {**row, "shortfall": delta(view.result.shortage_k, unit, 2)}


def _way(view: ZoneView) -> str:
    way = view.settings.way
    return NOT_CHOSEN if way is None else way.value


def _figure(view: ZoneView) -> float | None:
    """What the zone's way reads of it: its shortage in kelvin or its request; None without a way
    or without the reading."""
    way = view.settings.way
    if way is Way.TEMPERATURE:
        return view.result.shortage_k
    if way is Way.PERCENT:
        return view.result.demand
    return None


def zone_request_state(view: ZoneView, share: ZoneShare | None, failed: bool) -> ZoneRequest | None:
    """A zone's request; None (unknown) while it cannot be told or the last evaluation failed. A
    zone the running call still heats asks, also above its setpoint."""
    blocked = view.result.blocked
    if failed or share is None or blocked in _NOT_JUDGED:
        return None
    if share.role in _NOT_KNOWN or view.problem is Problem.SAFETY:
        return None
    if blocked in SKIPPED_BLOCKS:
        return ZoneRequest.SKIPPED
    if _figure(view) is None:
        return None
    if share.value is not None or share.member:
        return ZoneRequest.ASKS
    return ZoneRequest.NONE


def _by_temperature(
    view: ZoneView, share: ZoneShare, settings: Settings, unit: str
) -> dict[str, Any]:
    """The own limit of a zone by temperature, and how far it is from its end in a call."""
    shortage, to_end = _finite(view.result.shortage_k), None
    if share.member and shortage is not None:
        to_end = max(shortage + settings.house.end_k, 0.0)
    return {
        "own_limit": limit_up(delta(share.own_limit, unit, 9), 2),
        "to_end": delta(to_end, unit, 2),
    }


def _by_power(view: ZoneView, share: ZoneShare, settings: Settings) -> dict[str, Any]:
    """What a zone by power asks for, from where it starts the boiler by itself (None: never), and
    how far it is from its end in a call."""
    power, asked = usable_power(view.power_w), _finite(share.asked_w)
    to_end = None
    if share.member and asked is not None and power is not None:
        to_end = max(asked - settings.house.end_pct * power, 0.0)
    alone = view.settings.may_call is not False
    return {
        "asked_w": watts(asked),
        "own_limit_w": watts_up(share.own_limit) if alone else None,
        "to_end_w": watts(to_end),
    }


def zone_attributes(
    view: ZoneView, share: ZoneShare | None, settings: Settings, unit: str
) -> dict[str, Any]:
    """A zone request sensor's attributes: why, rounded so they change with a new reading or
    request. Temperature differences are in Home Assistant's temperature ``unit``, which
    ``temperature_unit`` names; the core and the diagnostics keep kelvin. ``own_limit`` and
    ``to_end`` are a zone's by temperature, the figures in whole watts a zone's by power; each is
    None for the other."""
    result = view.result
    way = view.settings.way
    own: dict[str, Any] = dict.fromkeys(
        ("own_limit", "to_end", "asked_w", "power_w", "own_limit_w", "to_end_w")
    )
    if way is Way.PERCENT:
        own["power_w"] = watts(usable_power(view.power_w))
    if share is not None and way is Way.TEMPERATURE:
        own.update(_by_temperature(view, share, settings, unit))
    elif share is not None and way is Way.PERCENT:
        own.update(_by_power(view, share, settings))
    return {
        "way": _way(view),
        "role": share.role.value if share is not None else None,
        "blocked": result.blocked.value if result.blocked is not None else None,
        "problem": view.problem.value if view.problem is not None else None,
        "may_call": view.settings.may_call,
        "member": share.member if share is not None else None,
        "holds": share.holds if share is not None else None,
        "open": result.open,
        "demand": percent(result.demand),
        "shortfall": delta(result.shortage_k, unit, 2),
        "temperature_unit": unit,
        **own,
        "asking_share": _whole_percent(view.asking_share),
        "rogue": view.rogue,
        "never": [reason.value for reason in view.never],
    }


class ZbdEntity(Entity):
    """An entity of the plugin, on the entry's one device, written after each evaluation."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(
        self,
        runtime: ZbdRuntime,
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


class ZbdZoneEntity(ZbdEntity):
    """An entity of one counted zone: named with the zone's title, found in each snapshot by the
    zone's VT entry id. Its unique id is the entry's, the entity's key and that id, so renaming a
    zone changes nothing; the name follows at the plugin's next start."""

    def __init__(
        self,
        runtime: ZbdRuntime,
        entry: ConfigEntry,
        key: str,
        view: ZoneView,
    ) -> None:
        super().__init__(runtime, entry, key, unique_suffix=view.unique_id)
        self.zone = view.unique_id
        # A zone without a title is named by VT's entry id rather than an empty name.
        self._attr_translation_placeholders = {"zone": view.title or view.unique_id}

    def _find(self) -> tuple[ZoneView, ZoneShare | None] | None:
        """The zone in the last snapshot, with its share when the decision names it."""
        snapshot = self.runtime.snapshot
        if snapshot is None:
            return None
        for view in snapshot.zones:
            if view.unique_id == self.zone:
                return view, snapshot.decision.zones.get(self.zone)
        return None


async def _async_remove(entity: ZbdZoneEntity) -> None:
    """Remove a zone's entity; a failure is logged, never left in an unawaited task."""
    try:
        await entity.async_remove()
    except Exception:
        _LOGGER.debug("The entity of zone %s could not be removed", entity.zone, exc_info=True)


class ZoneEntities:
    """Keeps one entity per zone VT's central boiler counts, made by ``make``: after each
    evaluation, adds the zones newly counted and removes those no longer counted (their registry
    entries stay, so the same entity comes back when the zone is counted again). A failed
    evaluation changes nothing. Never raises."""

    def __init__(
        self,
        hass: HomeAssistant,
        runtime: ZbdRuntime,
        entry: ConfigEntry,
        async_add_entities: AddConfigEntryEntitiesCallback,
        make: Callable[[ZoneView], ZbdZoneEntity],
    ) -> None:
        self._hass = hass
        self._runtime = runtime
        self._entry = entry
        self._add = async_add_entities
        self._make = make
        self._entities: dict[str, ZbdZoneEntity] = {}
        self._warned = False

    @callback
    def update(self) -> None:
        try:
            self._update()
        except Exception:
            if self._warned:
                _LOGGER.debug("The zones' entities could not be updated", exc_info=True)
            else:
                _LOGGER.warning("The zones' entities could not be updated", exc_info=True)
                self._warned = True
            return
        self._warned = False

    def _update(self) -> None:
        runtime = self._runtime
        snapshot = runtime.snapshot
        if snapshot is None or runtime.failed or runtime.stopped:
            return
        counted = {view.unique_id: view for view in snapshot.zones}
        for unique_id in [uid for uid in self._entities if uid not in counted]:
            entity = self._entities.pop(unique_id)
            # One whose adding Home Assistant aborted (disabled in the registry, or failed) has
            # nothing to remove: it is only dropped from the map.
            if entity.hass is not None and entity.platform is not None:
                self._hass.async_create_task(_async_remove(entity))
        added: list[ZbdZoneEntity] = []
        for unique_id, view in counted.items():
            if unique_id not in self._entities:
                entity = self._make(view)
                self._entities[unique_id] = entity
                added.append(entity)
        if added:
            self._add(added)
