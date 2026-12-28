"""The sensors: the agreement with VT, the minutes the two differed, and each zone's request.

- **Agreement with VT's rule** (an enum): agree, VT's rule says heat and the plugin does not, the
  plugin says heat and VT's rule does not, or not compared — with the time the current state began.
  VT's rule is what its thresholds decide, as VT says at each question; it is compared only where
  VT asks.
- **Two minute counters**: the minutes VT's rule said heat while the plugin did not, and those the
  plugin said heat while VT's rule did not; each with its number of spells and the time counting
  began. A total with ``last_reset`` = that time (E3-21), so Home Assistant's
  statistics give the daily and weekly sums, and a total restored a little lower after a crash is
  not read as a meter reset.
- **One request sensor per counted zone** (diagnostic): none, asks or skipped, and why.
  Added when VT's central boiler starts counting a zone, removed when it stops (its registry
  entry stays, so the same entity comes back when the zone is counted again).

These sensors only show; the answer VT gets is the heat call's.
"""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any, Final

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import EntityCategory, UnitOfTime
from homeassistant.util import dt as dt_util

from .core.compare import Agreement, CompareState
from .entity import (
    ZbdEntity,
    ZbdZoneEntity,
    ZoneEntities,
    ZoneRequest,
    iso,
    zone_attributes,
    zone_request_state,
)

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

    from . import ZbdConfigEntry
    from .runtime import ZbdRuntime, ZoneView

PARALLEL_UPDATES = 0

VT_AGREEMENT: Final = "vt_agreement"
NEEDLESS_CALL_TIME: Final = "needless_call_time"
ZONE_WAITING_TIME: Final = "zone_waiting_time"
ZONE_REQUEST: Final = "zone_request"

_SECONDS_PER_MINUTE: Final = 60


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ZbdConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """The house's sensors, and one request sensor per zone counted now and later."""
    runtime = entry.runtime_data
    async_add_entities(
        [
            AgreementSensor(runtime, entry),
            MinutesSensor(runtime, entry, Agreement.NEEDLESS_CALL),
            MinutesSensor(runtime, entry, Agreement.ZONE_WAITING),
        ]
    )
    zones = ZoneEntities(
        hass,
        runtime,
        entry,
        async_add_entities,
        lambda view: ZoneRequestSensor(runtime, entry, view),
    )
    entry.async_on_unload(runtime.async_add_listener(zones.update))
    zones.update()


class AgreementSensor(ZbdEntity, SensorEntity):
    """The plugin's answer beside VT's rule; not compared while the last evaluation failed."""

    _attr_device_class = SensorDeviceClass.ENUM

    def __init__(self, runtime: ZbdRuntime, entry: ZbdConfigEntry) -> None:
        super().__init__(runtime, entry, VT_AGREEMENT)
        self._attr_options = [kind.value for kind in Agreement]

    @property
    def native_value(self) -> str | None:
        snapshot = self.runtime.snapshot
        if snapshot is None:
            return None
        if self.runtime.failed:
            return Agreement.NOT_COMPARED.value
        return snapshot.compare.kind.value

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        snapshot = self.runtime.snapshot
        if snapshot is None:
            return None
        if self.runtime.failed:
            return {"since": None}
        return {"since": iso(snapshot.compare.since)}


_MINUTES: Final = {
    Agreement.NEEDLESS_CALL: NEEDLESS_CALL_TIME,
    Agreement.ZONE_WAITING: ZONE_WAITING_TIME,
}


def _minutes_of(compare: CompareState, kind: Agreement) -> tuple[float, int]:
    """The total seconds and the spells of one kind of difference."""
    if kind is Agreement.NEEDLESS_CALL:
        return compare.needless_s, compare.needless_spells
    return compare.waiting_s, compare.waiting_spells


class MinutesSensor(ZbdEntity, SensorEntity):
    """The whole minutes of one kind of difference since counting began; a total whose
    ``last_reset`` is that time (E3-21)."""

    _attr_device_class = SensorDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.MINUTES
    _attr_state_class = SensorStateClass.TOTAL
    _attr_suggested_display_precision = 0

    def __init__(self, runtime: ZbdRuntime, entry: ZbdConfigEntry, kind: Agreement) -> None:
        super().__init__(runtime, entry, _MINUTES[kind])
        self._kind = kind

    @property
    def native_value(self) -> int | None:
        snapshot = self.runtime.snapshot
        if snapshot is None:
            return None
        seconds, _spells = _minutes_of(snapshot.compare, self._kind)
        return int(seconds // _SECONDS_PER_MINUTE)

    @property
    def last_reset(self) -> datetime | None:
        snapshot = self.runtime.snapshot
        if snapshot is None or snapshot.compare.counted_since is None:
            return None
        try:
            return dt_util.utc_from_timestamp(snapshot.compare.counted_since)
        except OverflowError, OSError, ValueError:
            return None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        snapshot = self.runtime.snapshot
        if snapshot is None:
            return None
        _seconds, spells = _minutes_of(snapshot.compare, self._kind)
        return {"spells": spells, "counted_since": iso(snapshot.compare.counted_since)}


class ZoneRequestSensor(ZbdZoneEntity, SensorEntity):
    """One counted zone's request to the boiler, and why; available while the zone is counted."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, runtime: ZbdRuntime, entry: ZbdConfigEntry, view: ZoneView) -> None:
        super().__init__(runtime, entry, ZONE_REQUEST, view)
        self._attr_options = [request.value for request in ZoneRequest]

    @property
    def available(self) -> bool:
        return super().available and self._find() is not None

    @property
    def native_value(self) -> str | None:
        found = self._find()
        if found is None:
            return None
        view, share = found
        state = zone_request_state(view, share, self.runtime.failed)
        return None if state is None else state.value

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        found = self._find()
        if found is None:
            return None
        view, share = found
        unit = str(self.hass.config.units.temperature_unit)
        attributes = zone_attributes(view, share, self.runtime.settings, unit)
        if self.runtime.failed:
            # Nothing of the last snapshot is shown as current (E3-25).
            return dict.fromkeys(attributes, None)
        return attributes
