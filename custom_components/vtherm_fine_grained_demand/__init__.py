"""VTherm Fine-Grained Demand: decides when the boiler heats, zone by zone, for Versatile
Thermostat.

For now it observes only (plan-0.1, O2): it reads VT's zones — the thermostats VT's central
boiler counts — and VT's own boiler state, and computes its answer every 30 seconds and at the
zones' changes, sending nothing to VT or the boiler (``runtime.py``). Its entities show that
answer beside VT's boiler: the heat call (``binary_sensor.py``), the agreement with VT and the
minutes they differed, and each zone's request (``sensor.py``). Home Assistant is imported for
type checking or inside functions only, so the pure logic in ``core`` can be imported and tested
on its own.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant

    from .runtime import FgdRuntime

type FgdConfigEntry = ConfigEntry[FgdRuntime]

_LOGGER = logging.getLogger(__name__)

PLATFORMS: Final = ("binary_sensor", "sensor")
"""The entity platforms, by Home Assistant's platform names (``Platform``'s values: no Home
Assistant import at the package's top)."""


async def async_setup_entry(hass: HomeAssistant, entry: FgdConfigEntry) -> bool:
    """Start observing with the settings from the options, then set up the entities. VT missing
    is a state the runtime shows, not a failure: never "not ready". A stored setting the plugin
    cannot use is back at its default, logged once. No update listener: the options flow reloads
    the entry itself. Should the entities' setup fail, the runtime is stopped before the error
    reaches Home Assistant (E3-28)."""
    from .options import settings_from_options
    from .runtime import FgdRuntime

    settings, problems = settings_from_options(entry.options)
    if problems:
        _LOGGER.warning(
            "Some settings could not be used and are back at their defaults: %s",
            ", ".join(problems),
        )
    from .issues import WATCHER_KEY, IssueWatcher

    runtime = FgdRuntime(hass, entry, settings)
    entry.runtime_data = runtime
    await runtime.async_start()
    try:
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    except BaseException:
        await runtime.async_stop()
        raise
    watcher = IssueWatcher(hass, entry, runtime)
    hass.data[WATCHER_KEY] = watcher
    watcher.async_start()
    return True


async def async_unload_entry(hass: HomeAssistant, entry: FgdConfigEntry) -> bool:
    """Remove the entities, then stop the repairs and observing: the timer, the listeners and
    the registration with VT end; the totals are saved. The repairs stay for the next start to
    adopt, but a disabled plugin's are deleted (E3-10). Should the entities not unload, the
    repairs and the runtime keep running (E3-35)."""
    from .issues import WATCHER_KEY

    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        watcher = hass.data.pop(WATCHER_KEY, None)
        if watcher is not None:
            watcher.async_stop(forget=entry.disabled_by is not None)
        await entry.runtime_data.async_stop()
    return unloaded
