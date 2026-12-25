"""The heat call: the plugin's answer to Versatile Thermostat (VT) about the boiler.

On: heat; off: no heat; unknown: the plugin does not work now and VT's thresholds decide. It is
what VT gets when it asks, not a control signal to act on (E3-32): VT sends the boiler's commands.
Its attributes say why, whether VT follows, what VT's thresholds said at its last question, and
name the zones asking with the rule of each (``entity.heat_call_attributes``).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Final

from homeassistant.components.binary_sensor import BinarySensorEntity

from .core.house import Outcome
from .entity import FgdEntity, heat_call_attributes

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

    from . import FgdConfigEntry
    from .runtime import FgdRuntime

PARALLEL_UPDATES = 0

HEAT_CALL: Final = "heat_call"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FgdConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """The heat call, one per entry."""
    runtime = entry.runtime_data
    async_add_entities([HeatCallSensor(runtime, entry)])


class HeatCallSensor(FgdEntity, BinarySensorEntity):
    """The plugin's answer: unknown while it does not work and VT's thresholds decide."""

    def __init__(self, runtime: FgdRuntime, entry: FgdConfigEntry) -> None:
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
            runtime.settings,
            runtime.control,
            runtime.blind,
        )
