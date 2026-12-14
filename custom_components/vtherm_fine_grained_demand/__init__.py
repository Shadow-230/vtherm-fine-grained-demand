"""VTherm Fine-Grained Demand: decides when the boiler heats, room by room, for Versatile
Thermostat.

The skeleton (plan-0.1, P1): an entry can be set up and unloaded, and does nothing yet. The rooms'
reading, the decision and its entities come in P4 (``docs/en/development/plans/plan-0.1.md``).
Home Assistant is imported for type checking or inside functions only, so the pure logic in
``core`` can be imported and tested on its own.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up the plugin's entry: nothing to start in the skeleton."""
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload the plugin's entry: nothing was started."""
    return True
