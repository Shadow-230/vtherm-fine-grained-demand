"""VTherm Fine-Grained Demand: decides when the boiler heats, zone by zone, for Versatile
Thermostat.

For now it observes only (plan-0.1, O2): it reads VT's zones — the thermostats VT's central
boiler counts — and VT's own boiler state, and computes its answer every 30 seconds and at the
zones' changes, sending nothing to VT or the boiler (``runtime.py``). Its entities come later in
P4 (``docs/en/development/plans/plan-0.1.md``). Home Assistant is imported for type checking or
inside functions only, so the pure logic in ``core`` can be imported and tested on its own.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant

    from .runtime import FgdRuntime

type FgdConfigEntry = ConfigEntry[FgdRuntime]

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass: HomeAssistant, entry: FgdConfigEntry) -> bool:
    """Start observing with the settings from the options. VT missing is a state the runtime
    shows, not a failure: never "not ready". A stored setting the plugin cannot use is back at
    its default, logged once. No update listener: the options flow reloads the entry itself."""
    from .options import settings_from_options
    from .runtime import FgdRuntime

    settings, problems = settings_from_options(entry.options)
    if problems:
        _LOGGER.warning(
            "Some settings could not be used and are back at their defaults: %s",
            ", ".join(problems),
        )
    runtime = FgdRuntime(hass, entry, settings)
    entry.runtime_data = runtime
    await runtime.async_start()
    return True


async def async_unload_entry(hass: HomeAssistant, entry: FgdConfigEntry) -> bool:
    """Stop observing: the timer, the listeners and the registration with VT end; the totals are
    saved."""
    await entry.runtime_data.async_stop()
    return True
