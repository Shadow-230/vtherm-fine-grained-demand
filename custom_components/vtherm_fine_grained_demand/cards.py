"""The plugin's cards for the user's own dashboards in Home Assistant.

The plugin's views also come as three Lovelace cards (``frontend/src/cards.ts``, built to its own
module): the boiler, the chart and the zones. While the plugin runs, Home Assistant's frontend
loads that module on every page (``frontend.add_extra_js_url``), so the cards are in the card
picker and the user adds them to a dashboard by hand, with no step beforehand. They only show what
the plugin already says (``websocket_api.py``, ``history.py``); nothing here reaches the heating,
and nothing here is needed for it. They need neither the VTherm Dashboard nor its module
(``dashboard.py``): each works without the other.

**The heating comes first.** The whole part starts after the decider is registered, in a background
task of the entry (``__init__.py``), and ``async_start`` raises nothing but the task's own
cancellation: a folder that cannot be served, a module that is not built, a frontend that refuses
the address are logged and leave control as it was. ``stop`` raises nothing at all.

Where Home Assistant's frontend and HTTP server run, the folder is served (the same, once per run
of Home Assistant, as the dashboard's module: ``dashboard.async_serve``) and the module's address
is added; ``stop`` takes back exactly the address this run added. The address carries a digest of
the module's content, so a browser never keeps an old copy, and a reload leaves exactly one.
"""

from __future__ import annotations

import logging
from typing import Final

from homeassistant.core import HomeAssistant, callback

from . import dashboard, history, websocket_api

_LOGGER = logging.getLogger(__name__)

MODULE: Final = "vtherm-fine-grained-demand-cards.js"
"""The cards' module, built beside the dashboard's in ``dashboard.FRONTEND_DIR``."""


def module_version() -> str:
    """The first 12 hex digits of the cards' module's SHA-256, "missing" where it cannot be read.
    Reads the file: run it in the executor."""
    return dashboard.module_version(MODULE)


class CardsModule:
    """The cards' module in Home Assistant's frontend for one run of the entry."""

    def __init__(self, hass: HomeAssistant) -> None:
        self._hass = hass
        self._url: str | None = None
        """The address this run added; None before, and after it was taken back."""
        self._stopped = False

    @property
    def stopped(self) -> bool:
        """Whether ``stop`` has been called."""
        return self._stopped

    @property
    def url(self) -> str | None:
        """The address this run added and has not taken back."""
        return self._url

    async def async_start(self) -> None:
        """Register the commands the cards ask and load the module on every page. Raises nothing
        but ``CancelledError``: whatever fails is logged, and the heating goes on."""
        try:
            await self._start()
        except Exception:
            _LOGGER.warning("The plugin's cards could not be set up", exc_info=True)

    async def _start(self) -> None:
        hass = self._hass
        if self._stopped:
            return
        websocket_api.async_register(hass)
        history.async_register(hass)
        if not dashboard.frontend_running(hass):
            return
        await dashboard.async_serve(hass)
        version = await hass.async_add_executor_job(module_version)
        # Stopped while the folder was served or the digest read: nothing is added.
        if self.stopped:
            return
        if version == "missing":
            _LOGGER.warning(
                "The plugin's cards are not available: the module %s is not built", MODULE
            )
            return
        from homeassistant.components import frontend

        url = f"{dashboard.STATIC_URL}/{MODULE}?v={version}"
        frontend.add_extra_js_url(hass, url)
        self._url = url

    @callback
    def stop(self) -> None:
        """The entry unloads: a start under way adds nothing, and the address this run added is
        taken back; never one it did not add. Idempotent; never raises."""
        self._stopped = True
        url, self._url = self._url, None
        if url is None:
            return
        try:
            from homeassistant.components import frontend

            frontend.remove_extra_js_url(self._hass, url)
        except Exception:
            _LOGGER.debug("Could not take back the cards' module's address", exc_info=True)
