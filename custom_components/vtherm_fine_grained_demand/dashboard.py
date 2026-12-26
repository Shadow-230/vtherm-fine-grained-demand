"""The plugin in the VTherm Dashboard: it tells VT's API where the module of its widgets is served.

The dashboard VT's supervision moved to shows the plugin's two widgets (``frontend/``): on its
Overview what the zones ask of the boiler, and on each thermostat whether that zone asks. They only
show what the entities and the repairs already say (``websocket_api.py``); nothing here reaches
the heating, and nothing here is needed for it.

**The heating comes first.** The whole part starts after the decider is registered, in a background
task of the entry (``__init__.py``), and ``async_start`` raises nothing but the task's own
cancellation: a module missing, the dashboard absent, VT's API absent or raising, a folder that
cannot be served are logged once at most and leave control as it was. The dashboard is not an
after-dependency: a display plugin that hangs at its start would hold control up.

Where Home Assistant's frontend and HTTP server run, the module's folder is served (once per run of
Home Assistant) and the plugin is declared once in the entry's run, under its own domain, with the
dashboard versions it was built for. A dashboard set up after the plugin gets the declaration as it
loads (``EVENT_COMPONENT_LOADED``). VT's API is only the one VT stored (``zones.stored_api``): never
created here. The unload withdraws the declaration, from the API it was made to.

The API's registry takes the same declaration again as a no-op and refuses the same id declared
otherwise with a ``ValueError``: a refusal, or any error of the API, is logged once per run of Home
Assistant and never raised; a declaration this plugin did not make is never withdrawn. Without the
dashboard nothing happens and nothing is logged.

The module's address carries a digest of its content, so a browser never keeps an old copy. The
folder is served by ``async_serve``, which the cards' module (``cards.py``) uses too: whichever
starts first serves it, once.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final

from homeassistant.const import EVENT_COMPONENT_LOADED
from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant, callback

from . import websocket_api
from .const import DOMAIN
from .zones import stored_api

_LOGGER = logging.getLogger(__name__)

PLUGIN_ID: Final = DOMAIN
"""The plugin's id in the dashboard: its domain, which its widgets' ids start with."""
DASHBOARD_DOMAIN: Final = "vtherm_dashboard"
DASHBOARD_VERSIONS: Final = ">=0.5.2,<1.0"
"""The dashboard version the widgets were tested with is 0.5.2. The range stays open up to the
next major version; a newer one is not tested here."""
LOAD_AFTER: Final = ("core", "core_central_boiler")
"""The dashboard's own plugins whose tiles the widgets replace (``core``: the summary of the
thermostats; ``core_central_boiler``: the boiler's and the thermostat's): they are loaded first."""
FRONTEND_DIR: Final = Path(__file__).parent / "frontend"
MODULE: Final = "vtherm-fine-grained-demand-dashboard.js"
STATIC_URL: Final = f"/{DOMAIN}_frontend"
"""Where ``FRONTEND_DIR`` is served."""
_DATA: Final = f"{DOMAIN}_dashboard"
"""Where ``_Shared`` is kept."""


@dataclass(slots=True)
class _Shared:
    """What lasts the whole run of Home Assistant."""

    served: bool = False
    """The folder is served."""
    logged: bool = False
    """A refusal is logged."""
    serving: asyncio.Lock = field(default_factory=asyncio.Lock)
    """Held while the folder is being served."""


def _shared(hass: HomeAssistant) -> _Shared:
    shared: _Shared = hass.data.setdefault(_DATA, _Shared())
    return shared


def module_version(module: str = MODULE) -> str:
    """The first 12 hex digits of a built module's SHA-256 (the dashboard's by default; the cards'
    module is read the same way), "missing" where it cannot be read. Reads the file: run it in the
    executor."""
    try:
        return hashlib.sha256((FRONTEND_DIR / module).read_bytes()).hexdigest()[:12]
    except OSError:
        return "missing"


def frontend_running(hass: HomeAssistant) -> bool:
    """Whether Home Assistant's frontend and HTTP server are up to serve the module."""
    return "frontend" in hass.config.components and getattr(hass, "http", None) is not None


async def async_serve(hass: HomeAssistant) -> None:
    """Serve the folder of the built modules, once per run of Home Assistant: it cannot be undone.
    The dashboard's declaration and the cards' module share it, whichever starts first: the second
    waits until the folder is served, and tries itself if the first could not."""
    shared = _shared(hass)
    # Defined there; Home Assistant's package does not re-export it in every release.
    from homeassistant.components.http.server import StaticPathConfig

    async with shared.serving:
        if shared.served:
            return
        await hass.http.async_register_static_paths(
            [StaticPathConfig(STATIC_URL, str(FRONTEND_DIR), cache_headers=True)]
        )
        shared.served = True


def _taking_api(hass: HomeAssistant) -> Any | None:
    """VT's stored API where it can take a dashboard plugin, else None. Never raises."""
    api = stored_api(hass)
    if api is None:
        return None
    try:
        able = callable(getattr(api, "register_ui_plugin", None))
    except Exception:  # an API that cannot even say: as without the method
        _LOGGER.debug("VT's API could not be asked for the dashboard's plugins", exc_info=True)
        return None
    if not able:
        _LOGGER.debug("VT's API takes no dashboard plugin")
        return None
    return api


class DashboardPlugin:
    """The plugin's declaration to the dashboard for one run of the entry."""

    def __init__(self, hass: HomeAssistant) -> None:
        self._hass = hass
        self._url: str | None = None
        self._api: Any | None = None
        """The API the plugin was declared to by this run; None before, and after the withdrawal."""
        self._unsub: CALLBACK_TYPE | None = None
        self._stopped = False
        self._shared = _shared(hass)

    @property
    def stopped(self) -> bool:
        """Whether ``stop`` has been called."""
        return self._stopped

    async def async_start(self) -> None:
        """Register the command and declare the plugin, or await the dashboard's loading. Raises
        nothing but ``CancelledError``: whatever fails is logged, and the heating goes on."""
        try:
            await self._start()
        except Exception:
            _LOGGER.warning(
                "The plugin's widgets in the VTherm Dashboard could not be set up", exc_info=True
            )

    async def _start(self) -> None:
        hass = self._hass
        if self._stopped:
            return
        websocket_api.async_register(hass)
        if not frontend_running(hass):
            return
        await self._serve()
        version = await hass.async_add_executor_job(module_version)
        if self.stopped:  # stopped while the version was read: nothing is declared
            return
        self._url = f"{STATIC_URL}/{MODULE}?v={version}"
        if not self._declare():
            self._unsub = hass.bus.async_listen(EVENT_COMPONENT_LOADED, self._on_loaded)

    async def _serve(self) -> None:
        """Serve the folder, once per run of Home Assistant (``async_serve``, which the cards'
        module shares)."""
        await async_serve(self._hass)

    @callback
    def _on_loaded(self, event: Event[Any]) -> None:
        if event.data.get("component") != DASHBOARD_DOMAIN:
            return
        if self._declare() and self._unsub is not None:
            self._unsub()
            self._unsub = None

    def _declare(self) -> bool:
        """Declare the plugin where the dashboard is loaded; False only while it is not, and its
        loading is to be awaited. Where VT's API is not there or takes no plugin, nothing is
        declared: it is tried again at the entry's next start. Never raises."""
        hass, url = self._hass, self._url
        if self._stopped or url is None:
            return True
        if DASHBOARD_DOMAIN not in hass.config.components:
            return False
        api = _taking_api(hass)
        if api is None:
            return True
        try:
            api.register_ui_plugin(PLUGIN_ID, url, DASHBOARD_VERSIONS, load_after=LOAD_AFTER)
        except Exception as err:
            self._refused(err)
            return True
        self._api = api
        return True

    def _refused(self, err: Exception) -> None:
        """A refusal of the API: one warning per run of Home Assistant, then only in the debug
        log."""
        if self._shared.logged:
            _LOGGER.debug("The VTherm Dashboard's plugin was refused again: %s", err)
            return
        self._shared.logged = True
        if isinstance(err, ValueError):
            _LOGGER.warning(
                "The plugin's widgets are not shown in the VTherm Dashboard: VT's API already "
                "has another plugin named %s (%s)",
                PLUGIN_ID,
                err,
            )
        else:
            _LOGGER.warning(
                "Could not declare the plugin's widgets to the VTherm Dashboard", exc_info=err
            )

    @callback
    def stop(self) -> None:
        """The entry unloads: nothing awaited any more, a start under way declares nothing, and
        the declaration is withdrawn from the API it was made to; never one the plugin did not
        make. Idempotent; never raises."""
        self._stopped = True
        unsub, self._unsub = self._unsub, None
        if unsub is not None:
            try:
                unsub()
            except Exception:
                _LOGGER.debug("Could not stop waiting for the VTherm Dashboard", exc_info=True)
        api, self._api = self._api, None
        if api is None:
            return
        try:
            unregister = getattr(api, "unregister_ui_plugin", None)
            if callable(unregister):
                unregister(PLUGIN_ID)
        except Exception:
            _LOGGER.debug("Could not withdraw the plugin from the VTherm Dashboard", exc_info=True)
