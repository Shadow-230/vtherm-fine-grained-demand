"""The zone switches: "may call the boiler", one per zone VT's central boiler counts.

On (the default), the zone is judged as the settings say. Off, it may not start the boiler alone:
its request counts only while an open zone that may call asks too, however cold it is
(``core/house.py``). The switch is for the user's automations (a room nobody uses, guests coming);
it is a configuration entity, so "turn everything off" aimed at an area or a floor leaves the
rooms' heating alone, and only a service naming the entity (or ``all``) reaches it.

Its state is an option (``options.JOINING``, the ids of the zones switched off), not a restored
state: the setting is there when the first evaluation after a restart is made, it applies in the
running loop without a reload, and an options form open at the time does not overwrite it. The
house is judged again a second later, once for all the switches turned meanwhile
(``runtime.JOINING_EVALUATE_S``): a script handing over from one zone to another does not stop the
boiler in between.
Switching touches nothing else: not VT's registration, not a timer, not another zone. Added when
VT's central boiler starts counting a zone, removed when it stops (its registry entry stays, so the
same entity comes back with its setting).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Final

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory

from .entity import FgdZoneEntity, ZoneEntities
from .options import joining_of, settings_from_options, with_may_call
from .zones import ZonesUnreadable, vt_zones

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

    from . import FgdConfigEntry
    from .runtime import FgdRuntime, ZoneView

PARALLEL_UPDATES = 0

ZONE_MAY_CALL: Final = "zone_may_call"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FgdConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """One switch per zone counted now and later."""
    runtime = entry.runtime_data
    zones = ZoneEntities(
        hass,
        runtime,
        entry,
        async_add_entities,
        lambda view: ZoneMayCallSwitch(runtime, entry, view),
    )
    entry.async_on_unload(runtime.async_add_listener(zones.update))
    zones.update()


class ZoneMayCallSwitch(FgdZoneEntity, SwitchEntity):
    """Whether one zone may call the boiler alone. Available from the first evaluation until the
    plugin stops, also when an evaluation failed: it shows a setting, not the last snapshot."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, runtime: FgdRuntime, entry: FgdConfigEntry, view: ZoneView) -> None:
        super().__init__(runtime, entry, ZONE_MAY_CALL, view)
        self._entry = entry

    @property
    def is_on(self) -> bool:
        """On unless the settings the loop judges with hold the zone back."""
        return self.zone not in self.runtime.settings.joining

    async def async_turn_on(self, **kwargs: Any) -> None:
        self._switch(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        self._switch(False)

    def _switch(self, may_call: bool) -> None:
        """Write the zone's setting into the options, unless it is there already; the update
        listener applies it in the running loop. Should the loop still judge with another one, it
        is applied here. The switch is then shown as it is now: the evaluation that writes the
        other entities comes later."""
        if (self.zone not in joining_of(self._entry.options)) != may_call:
            self._store(may_call)
        if self.is_on != may_call:
            settings, _problems = settings_from_options(self._entry.options)
            self.runtime.apply_settings(settings)
        self.async_write_ha_state()

    def _store(self, may_call: bool) -> None:
        """Write the zone's setting into the options. Nothing is awaited between reading the
        options and writing them, so two switches turned at once lose nothing."""
        entry = self._entry
        try:
            existing: frozenset[str] | None = frozenset(
                zone.unique_id for zone in vt_zones(self.hass)
            )
        except ZonesUnreadable:
            existing = None  # unknown: nothing is dropped
        options = with_may_call(entry.options, self.zone, may_call, existing)
        self.hass.config_entries.async_update_entry(entry, options=options)
