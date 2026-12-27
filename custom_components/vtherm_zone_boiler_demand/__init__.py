"""Zone Boiler Demand for Versatile Thermostat: decides when the boiler heats, zone by zone, for Versatile
Thermostat.

It reads VT's zones — the thermostats VT's central boiler counts — and computes its answer every
30 seconds and at the zones' changes (``runtime.py``). VT asks for it through its extension point
for the central boiler (``vt_boundary.py``) and commands the boiler itself: it gets heat or no
heat, and its own thresholds decide only while the plugin does not work or VT cannot ask. The
entities show the answer beside VT's own rule: the heat call (``binary_sensor.py``), the agreement
with VT and the minutes they differed, and each zone's request (``sensor.py``). Another one says
whether the radiators get no heat from the boiler (``heat.py``). Each zone also has a switch, "may
call the boiler" (``switch.py``): off, the zone does not start the boiler alone.
Home Assistant is imported for type checking or inside functions only, so the pure logic in
``core`` can be imported and tested on its own.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant

    from .options import Settings
    from .runtime import ZbdRuntime

type ZbdConfigEntry = ConfigEntry[ZbdRuntime]

_LOGGER = logging.getLogger(__name__)

PLATFORMS: Final = ("binary_sensor", "sensor", "switch")
"""The entity platforms, by Home Assistant's platform names (``Platform``'s values: no Home
Assistant import at the package's top)."""


def _settings_of(
    entry: ZbdConfigEntry, last: tuple[str, ...] | None = None
) -> tuple[Settings, tuple[str, ...]]:
    """The settings from the entry's options, and what could not be used. A stored setting the
    plugin cannot use is back at its default, and named in a warning: at a start (``last`` None),
    and later only when the list differs from ``last``, since every zone's switch writes the
    options and the same problem would be named at each. An empty list is not logged."""
    from .options import settings_from_options

    settings, problems = settings_from_options(entry.options)
    if problems and problems != last:
        _LOGGER.warning(
            "Some settings could not be used and are back at their defaults: %s",
            ", ".join(problems),
        )
    return settings, problems


async def async_setup_entry(hass: HomeAssistant, entry: ZbdConfigEntry) -> bool:
    """Start the loop with the settings from the options, then the entities and the repairs, and
    last let VT ask: registering makes VT decide at once. VT missing is a state the runtime shows,
    not a failure: never "not ready". Should a step before the last fail, the runtime is stopped
    before the error reaches Home Assistant (E3-28), and nothing was registered as the decider.
    Saved settings apply while running, nothing is reloaded; they are followed from before the
    entities exist, so a switch turned while the rest is still being set up applies too."""
    from .issues import WATCHER_KEY, IssueWatcher
    from .runtime import ZbdRuntime

    settings, problems = _settings_of(entry)
    runtime = ZbdRuntime(hass, entry, settings)
    runtime.settings_problems = problems
    entry.runtime_data = runtime
    try:
        await runtime.async_start()
        entry.async_on_unload(entry.add_update_listener(_async_apply_options))
        _start_heat_watch(hass, entry, runtime)
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
        watcher = IssueWatcher(hass, entry, runtime)
        hass.data[WATCHER_KEY] = watcher
        watcher.async_start()
    except BaseException:
        await runtime.async_stop()
        raise
    entry.async_on_unload(runtime.stop_decider)
    runtime.start_decider()
    # The widgets in the VTherm Dashboard come last, apart and in the background: nothing here may
    # delay, cancel or break the control above, whatever fails.
    try:
        from .const import DOMAIN
        from .dashboard import DashboardPlugin

        plugin = DashboardPlugin(hass)
        entry.async_on_unload(plugin.stop)
        entry.async_create_background_task(hass, plugin.async_start(), f"{DOMAIN} dashboard")
    except Exception:
        _LOGGER.warning(
            "The plugin's widgets in the VTherm Dashboard could not be set up", exc_info=True
        )
    # The cards for the user's own dashboards likewise: on their own, with no need of the dashboard
    # above, and the one failing leaves the other as it is.
    try:
        from .cards import CardsModule
        from .const import DOMAIN

        cards = CardsModule(hass)
        entry.async_on_unload(cards.stop)
        entry.async_create_background_task(hass, cards.async_start(), f"{DOMAIN} cards")
    except Exception:
        _LOGGER.warning("The plugin's cards could not be set up", exc_info=True)
    # The record of the last 24 hours for their chart comes the same way; it is written at the
    # unload, after the runtime has stopped.
    try:
        from .history import HISTORY_KEY, HistoryRecorder

        recorder = HistoryRecorder(hass, entry, runtime)
        hass.data[HISTORY_KEY] = recorder
        entry.async_on_unload(recorder.async_stop)
        entry.async_create_background_task(hass, recorder.async_start(), "history")
    except Exception:
        _LOGGER.warning("The history for the dashboard could not be set up", exc_info=True)
    # The settings page of the dashboard's tab: two commands for administrators, registered once.
    try:
        from .settings_api import async_register

        async_register(hass)
    except Exception:
        _LOGGER.warning("The settings page for the dashboard could not be set up", exc_info=True)
    return True


def _start_heat_watch(hass: HomeAssistant, entry: ZbdConfigEntry, runtime: ZbdRuntime) -> None:
    """Start what the sensor "Heat unavailable" shows, before the platforms (which add the sensor
    when it is there). A failure leaves the plugin without that sensor, and nothing else."""
    try:
        from .heat import HEAT_KEY, HeatWatch

        watch = HeatWatch(hass, runtime)
        entry.async_on_unload(watch.async_stop)
        try:
            watch.async_start()
        except Exception:
            watch.async_stop()  # nothing half started is left behind
            raise
        hass.data[HEAT_KEY] = watch
    except Exception:
        _LOGGER.warning('The sensor "Heat unavailable" could not be set up', exc_info=True)


async def _async_apply_options(_hass: HomeAssistant, entry: ZbdConfigEntry) -> None:
    """The entry was changed: its settings apply in the running loop, without a reload."""
    runtime = entry.runtime_data
    settings, problems = _settings_of(entry, runtime.settings_problems)
    runtime.settings_problems = problems
    runtime.apply_settings(settings)


async def async_unload_entry(hass: HomeAssistant, entry: ZbdConfigEntry) -> bool:
    """Remove the entities, then stop the repairs and the loop: VT's thresholds decide at once,
    the timer, the listeners and the registrations with VT end; the totals are saved. The repairs
    stay for the next start to adopt, but a disabled plugin's are deleted (E3-10). Should the
    entities not unload, the repairs and the runtime keep running and VT keeps asking (E3-35) —
    but not a disabled plugin: it is taken back from VT first, whatever its entities do."""
    from .issues import WATCHER_KEY

    if entry.disabled_by is not None:
        entry.runtime_data.stop_decider()
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        watcher = hass.data.pop(WATCHER_KEY, None)
        if watcher is not None:
            watcher.async_stop(forget=entry.disabled_by is not None)
        await entry.runtime_data.async_stop()
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: ZbdConfigEntry) -> None:
    """The plugin was removed. Home Assistant calls this also when the entities did not unload:
    then the runtime is still there and is taken back from VT, whose thresholds decide at once.
    Then the record of the last 24 hours is deleted. Never raises."""
    runtime: ZbdRuntime | None = getattr(entry, "runtime_data", None)
    if runtime is not None:
        runtime.stop_decider()
    try:
        from .history import async_remove_history

        await async_remove_history(hass, entry.entry_id)
    except Exception:
        _LOGGER.warning("The history for the dashboard could not be deleted", exc_info=True)
