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
- **One request sensor per counted zone** (diagnostic): none, partial, full or skipped, and why.
  Added when VT's central boiler starts counting a zone, removed when it stops (its registry
  entry stays, so the same entity comes back when the zone is counted again).

These sensors only show; the answer VT gets is the heat call's.
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import TYPE_CHECKING, Any, Final

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import EntityCategory, UnitOfTime
from homeassistant.core import callback
from homeassistant.util import dt as dt_util

from .core.compare import Agreement, CompareState
from .core.house import ZoneShare
from .entity import FgdEntity, ZoneRequest, iso, zone_attributes, zone_request_state

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

    from . import FgdConfigEntry
    from .runtime import FgdRuntime, ZoneView

_LOGGER = logging.getLogger(__name__)

PARALLEL_UPDATES = 0

VT_AGREEMENT: Final = "vt_agreement"
NEEDLESS_CALL_TIME: Final = "needless_call_time"
ZONE_WAITING_TIME: Final = "zone_waiting_time"
ZONE_REQUEST: Final = "zone_request"

_SECONDS_PER_MINUTE: Final = 60


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FgdConfigEntry,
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
    zones = ZoneRequests(hass, runtime, entry, async_add_entities)
    entry.async_on_unload(runtime.async_add_listener(zones.update))
    zones.update()


class AgreementSensor(FgdEntity, SensorEntity):
    """The plugin's answer beside VT's rule; not compared while the last evaluation failed."""

    _attr_device_class = SensorDeviceClass.ENUM

    def __init__(self, runtime: FgdRuntime, entry: FgdConfigEntry) -> None:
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


class MinutesSensor(FgdEntity, SensorEntity):
    """The whole minutes of one kind of difference since counting began; a total whose
    ``last_reset`` is that time (E3-21)."""

    _attr_device_class = SensorDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.MINUTES
    _attr_state_class = SensorStateClass.TOTAL
    _attr_suggested_display_precision = 0

    def __init__(self, runtime: FgdRuntime, entry: FgdConfigEntry, kind: Agreement) -> None:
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


class ZoneRequestSensor(FgdEntity, SensorEntity):
    """One counted zone's request to the boiler, and why; available while the zone is counted."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, runtime: FgdRuntime, entry: FgdConfigEntry, view: ZoneView) -> None:
        super().__init__(runtime, entry, ZONE_REQUEST, unique_suffix=view.unique_id)
        self._attr_options = [request.value for request in ZoneRequest]
        self.zone = view.unique_id
        # A zone without a title is named by VT's entry id rather than " request".
        self._attr_translation_placeholders = {"zone": view.title or view.unique_id}

    def _find(self) -> tuple[ZoneView, ZoneShare | None] | None:
        """The zone in the last snapshot, with its share when the decision names the zones."""
        snapshot = self.runtime.snapshot
        if snapshot is None:
            return None
        shares = snapshot.decision.zones
        aligned = len(shares) == len(snapshot.zones)
        for index, view in enumerate(snapshot.zones):
            if view.unique_id == self.zone:
                return view, shares[index] if aligned else None
        return None

    @property
    def available(self) -> bool:
        return super().available and self._find() is not None

    @property
    def native_value(self) -> str | None:
        found = self._find()
        if found is None:
            return None
        state = zone_request_state(found[0], self.runtime.failed)
        return None if state is None else state.value

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        found = self._find()
        if found is None:
            return None
        view, share = found
        attributes = zone_attributes(view, share, self.runtime.settings)
        if self.runtime.failed:
            # Nothing of the last snapshot is shown as current (E3-25).
            return dict.fromkeys(attributes, None)
        return attributes


async def _async_remove(sensor: ZoneRequestSensor) -> None:
    """Remove a zone's sensor; a failure is logged, never left in an unawaited task."""
    try:
        await sensor.async_remove()
    except Exception:
        _LOGGER.debug(
            "The request sensor of zone %s could not be removed", sensor.zone, exc_info=True
        )


class ZoneRequests:
    """Keeps one request sensor per zone VT's central boiler counts: after each evaluation, adds
    the zones newly counted and removes those no longer counted. A failed evaluation changes
    nothing. Never raises."""

    def __init__(
        self,
        hass: HomeAssistant,
        runtime: FgdRuntime,
        entry: FgdConfigEntry,
        async_add_entities: AddConfigEntryEntitiesCallback,
    ) -> None:
        self._hass = hass
        self._runtime = runtime
        self._entry = entry
        self._add = async_add_entities
        self._sensors: dict[str, ZoneRequestSensor] = {}
        self._warned = False

    @callback
    def update(self) -> None:
        try:
            self._update()
        except Exception:
            if self._warned:
                _LOGGER.debug("The zones' request sensors could not be updated", exc_info=True)
            else:
                _LOGGER.warning("The zones' request sensors could not be updated", exc_info=True)
                self._warned = True
            return
        self._warned = False

    def _update(self) -> None:
        runtime = self._runtime
        snapshot = runtime.snapshot
        if snapshot is None or runtime.failed or runtime.stopped:
            return
        counted = {view.unique_id: view for view in snapshot.zones}
        for unique_id in [uid for uid in self._sensors if uid not in counted]:
            sensor = self._sensors.pop(unique_id)
            # One whose adding Home Assistant aborted (disabled in the registry, or failed) has
            # nothing to remove: it is only dropped from the map.
            if sensor.hass is not None and sensor.platform is not None:
                self._hass.async_create_task(_async_remove(sensor))
        added: list[ZoneRequestSensor] = []
        for unique_id, view in counted.items():
            if unique_id not in self._sensors:
                sensor = ZoneRequestSensor(runtime, self._entry, view)
                self._sensors[unique_id] = sensor
                added.append(sensor)
        if added:
            self._add(added)
