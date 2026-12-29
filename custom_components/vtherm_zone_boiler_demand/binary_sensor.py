"""The heat call, the plugin's answer to Versatile Thermostat (VT) about the boiler; and "Heat
unavailable", whether the radiators get no heat from it.

The heat call. On: heat; off: no heat; unknown: the plugin does not work now and VT's thresholds
decide. It is what VT gets when it asks, not a control signal to act on (E3-32): VT sends the
boiler's commands. Its attributes say why, whether VT follows, what VT's thresholds said at its
last question, and name the zones that count with what each lacks or asks for
(``entity.heat_call_attributes``).

Heat unavailable. On: the boiler is off and its water no longer heats; off: heat available;
unknown: VT does not ask the plugin, or the boiler's state is not known. It follows VT's last
command, not the boiler, and changes nothing in the heating (``heat.py``).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Final

from homeassistant.components.binary_sensor import BinarySensorEntity

from .core.house import Outcome
from .entity import ZbdEntity, heat_call_attributes
from .heat import HEAT_KEY

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

    from . import ZbdConfigEntry
    from .heat import HeatWatch
    from .runtime import ZbdRuntime

PARALLEL_UPDATES = 0

HEAT_CALL: Final = "heat_call"
HEAT_UNAVAILABLE: Final = "heat_unavailable"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ZbdConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """The heat call and "Heat unavailable", one of each per entry; the second only when what it
    shows could be started."""
    runtime = entry.runtime_data
    entities: list[ZbdEntity] = [HeatCallSensor(runtime, entry)]
    watch = hass.data.get(HEAT_KEY)
    if watch is not None:
        entities.append(HeatUnavailableSensor(runtime, entry, watch))
    async_add_entities(entities)


class HeatCallSensor(ZbdEntity, BinarySensorEntity):
    """The plugin's answer: unknown while it does not work and VT's thresholds decide."""

    def __init__(self, runtime: ZbdRuntime, entry: ZbdConfigEntry) -> None:
        super().__init__(runtime, entry, HEAT_CALL)

    @property
    def is_on(self) -> bool | None:
        answer = self.runtime.answer
        if answer is Outcome.HEAT:
            return True
        if answer is Outcome.IDLE:
            return False
        return None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        snapshot = self.runtime.snapshot
        if snapshot is None:
            return None
        runtime = self.runtime
        return heat_call_attributes(
            snapshot,
            runtime.answer,
            runtime.failed,
            runtime.control,
            runtime.blind,
            str(self.hass.config.units.temperature_unit),
        )


class HeatUnavailableSensor(ZbdEntity, BinarySensorEntity):
    """On while the radiators get no heat from the boiler. No device class: "problem" would show a
    fault at every rest of the boiler, "heat" and "running" say the opposite."""

    def __init__(self, runtime: ZbdRuntime, entry: ZbdConfigEntry, watch: HeatWatch) -> None:
        super().__init__(runtime, entry, HEAT_UNAVAILABLE)
        self._watch = watch

    async def async_added_to_hass(self) -> None:
        """Written also at once when the watch changes, between two evaluations."""
        await super().async_added_to_hass()
        self.async_on_remove(self._watch.async_add_listener(self._handle_update))

    @property
    def is_on(self) -> bool | None:
        return self._watch.unavailable

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"reason": self._watch.reason.value, "pump": self._watch.pump.value}
