"""The plugin's declaration to the VTherm Dashboard; the heating comes first.

Written from plan-0.1 item H (§4, §6.2, §8 "Python": "Heating untouched" and "Declared"), not from
the code. The plugin's entry is set up through Home Assistant with VT's side as fakes
(``tests/vt_fakes.py``, ``Home`` of ``tests/test_runtime.py``). VT's API is the real ``vtherm_api``
one the decider's tests use (it has the dashboard's registry, ``register_ui_plugin``); Home
Assistant's frontend and HTTP server are stand-ins here, as the tests have no frontend package, and
the module's folder is a temporary one with a module of known content.

**The heating comes first.** Whatever fails in the dashboard part — its import, its constructor,
registering the command, declaring, serving the folder, a missing module, the view, a task that
waits for ever — the setup returns True, the decider stays registered, and the command, VT's
requests and the boiler are the same as without the dashboard.

**Declared.** The dashboard loaded before the plugin, or set up after it; a reload; the unload
withdraws; a start stopped halfway declares nothing. Negative: no dashboard (and not a line in the
log), no frontend, the dashboard loaded but VT's API not there (nothing, and none created, then
declared at the entry's next start), no method, one that raises or is not a method, an id that is
taken (one warning, never withdrawn), a withdrawal that raises.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import re
import sys
import threading
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import EVENT_CALL_SERVICE, EVENT_COMPONENT_LOADED
from homeassistant.core import Event, HomeAssistant, callback
from vtherm_api.vtherm_api import VThermAPI

from custom_components.vtherm_zone_boiler_demand import dashboard as dashboard_module
from custom_components.vtherm_zone_boiler_demand import websocket_api
from custom_components.vtherm_zone_boiler_demand.const import DOMAIN
from custom_components.vtherm_zone_boiler_demand.runtime import ZbdRuntime
from tests.test_runtime import Home, set_up_entry
from tests.test_websocket_api import ASKING, Asker, build
from tests.vt_fakes import (
    VT_DOMAIN,
    BareApi,
    reset_vtherm_api_class,
    store_api,
    vtherm_api_hass,
)

DASHBOARD = "vtherm_dashboard"
"""The VTherm Dashboard's domain: what Home Assistant's components list when it is loaded."""
PLUGIN_ID = "vtherm_zone_boiler_demand"
MODULE = "vtherm-zone-boiler-demand-dashboard.js"
STATIC_URL = "/vtherm_zone_boiler_demand_frontend"
VERSIONS = ">=0.5.2,<1.0"
LOAD_AFTER = ("core", "core_central_boiler")
"""The dashboard's own plugins whose tiles the widgets replace: loaded before the plugin."""
LOGGER = "custom_components.vtherm_zone_boiler_demand.dashboard"
CONTENT = b"export const widgets = 'the module as built';\n"


@pytest.fixture(autouse=True)
def _fresh_vt_api_class() -> Any:
    reset_vtherm_api_class()
    yield
    reset_vtherm_api_class()


@pytest.fixture
async def home(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> Any:
    """The runtime tests' house (``Home``), on the same frozen day."""
    freezer.move_to("2026-12-18 12:00:00+00:00")
    house = Home(hass, freezer)
    yield house
    await house.stop()


@pytest.fixture
def ask(hass: HomeAssistant, hass_ws_client: Any) -> Asker:
    return Asker(hass, hass_ws_client)


class Served:
    """Home Assistant's frontend and HTTP server as running, and the folder the plugin serves."""

    def __init__(self, hass: HomeAssistant, folder: Path) -> None:
        self.folder = folder
        self.register = AsyncMock()
        """Home Assistant's ``async_register_static_paths``."""
        hass.config.components.add("frontend")
        hass.http = MagicMock()
        hass.http.async_register_static_paths = self.register

    @property
    def module(self) -> Path:
        return self.folder / MODULE

    @property
    def digest(self) -> str:
        return hashlib.sha256(self.module.read_bytes()).hexdigest()[:12]

    @property
    def url(self) -> str:
        return f"{STATIC_URL}/{MODULE}?v={self.digest}"


@pytest.fixture
def served(hass: HomeAssistant, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Served:
    folder = tmp_path / "frontend"
    folder.mkdir()
    (folder / MODULE).write_bytes(CONTENT)
    monkeypatch.setattr(dashboard_module, "FRONTEND_DIR", folder)
    return Served(hass, folder)


def dashboard_loaded(hass: HomeAssistant) -> None:
    hass.config.components.add(DASHBOARD)


def declared(home: Home) -> dict[str, tuple[str, str]]:
    """What VT's API holds of the dashboard's plugins: id → (module address, dashboard versions)."""
    assert home.api is not None
    return {p.id: (p.js_url, p.dashboard_version) for p in home.api.get_ui_plugins()}


async def settle(hass: HomeAssistant) -> None:
    """Everything the entry started in the background has run to its end."""
    await hass.async_block_till_done(wait_background_tasks=True)


async def start(home: Home, **options: Any) -> ZbdRuntime:
    runtime = await set_up_entry(home, options or None)
    await settle(home.hass)
    return runtime


def own_logs(
    caplog: pytest.LogCaptureFixture, level: int = logging.NOTSET
) -> list[logging.LogRecord]:
    return [r for r in caplog.records if r.name == LOGGER and r.levelno >= level]


class Spy:
    """The registry's two calls, recorded and still done."""

    def __init__(self, api: Any) -> None:
        self.calls: list[tuple[str, str]] = []
        register, unregister = api.register_ui_plugin, api.unregister_ui_plugin

        def spy_register(plugin_id: str, *args: Any, **kwargs: Any) -> None:
            self.calls.append(("register", plugin_id))
            register(plugin_id, *args, **kwargs)

        def spy_unregister(plugin_id: str) -> None:
            self.calls.append(("unregister", plugin_id))
            unregister(plugin_id)

        api.register_ui_plugin = spy_register
        api.unregister_ui_plugin = spy_unregister


# --- the heating comes first --------------------------------------------------------------------


EXPECTED_HEATING = {
    "state": ConfigEntryState.LOADED,
    "decider": True,
    "command": True,
    "boiler_on": True,
    "commands": [False, True],
    "trace": [False, True],
    "last_answer": True,
    "registrations": 1,
    "service_calls": 0,
}
"""One zone that asks, VT's thresholds saying no: VT follows the plugin and starts the boiler once
(a start comes one evaluation later, so VT's first decision, before it, switches the boiler off),
with the same one registration of the decider, whatever the dashboard part does."""


def heating(home: Home, runtime: ZbdRuntime, service_calls: list[Event]) -> dict[str, Any]:
    api = home.api
    assert api is not None
    return {
        "state": home.entry.state,
        "decider": api.get_central_boiler_decider() is not None,
        "command": runtime.command,
        "boiler_on": home.boiler.is_on,
        "commands": list(home.boiler.commands),
        "trace": list(home.boiler.trace),
        "last_answer": [a.answer for a in home.boiler.asks][-1],
        "registrations": api.calls.count("register"),
        "service_calls": len(service_calls),
    }


async def never() -> None:
    """A step of the dashboard part that does not end: it waits for ever."""
    await asyncio.Future()


FAULTS: dict[str, str] = {
    "no_fault": "the dashboard part works: the baseline of all the others",
    "import_fails": "the module dashboard cannot be imported",
    "constructor_raises": "DashboardPlugin's constructor raises",
    "command_registration_raises": "registering the command raises",
    "command_registration_in_home_assistant_raises": "Home Assistant refuses the command",
    "declaring_raises": "the API's register_ui_plugin raises",
    "id_taken": "the id is taken by another declaration (ValueError)",
    "serving_raises": "the folder cannot be served",
    "module_missing": "the module's file is not there",
    "view_raises": "the command's view raises when asked",
    "task_waits": "the task is still waiting, for ever",
    "no_dashboard": "VT's dashboard is not installed",
    "no_frontend": "Home Assistant has no frontend",
}


DECLARED: dict[str, bool | None] = {
    "no_fault": True,
    "import_fails": False,
    "constructor_raises": False,
    "command_registration_raises": False,
    "command_registration_in_home_assistant_raises": False,
    "declaring_raises": False,
    "id_taken": False,
    "serving_raises": False,
    "module_missing": None,  # a module that is not there may be declared (the page says why not)
    "view_raises": True,
    "task_waits": False,
    "no_dashboard": False,
    "no_frontend": False,
}
"""Whether the widgets end up declared to VT's API in each case."""
LOGGED = {
    "import_fails",
    "constructor_raises",
    "command_registration_raises",
    "command_registration_in_home_assistant_raises",
    "serving_raises",
}
"""The faults the plugin says a warning about: something it was meant to do is not done."""


@pytest.mark.parametrize("fault", sorted(FAULTS))
async def test_whatever_fails_in_the_dashboard_part_the_heating_is_the_same(
    home: Home,
    served: Served,
    ask: Asker,
    fault: str,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The first rule: the setup returns True, the decider stays registered, VT's requests and the
    boiler are what they are without a dashboard."""
    hass = home.hass
    service_calls: list[Event] = []

    @callback
    def record(event: Event) -> None:
        service_calls.append(event)

    hass.bus.async_listen(EVENT_CALL_SERVICE, record)
    patches: list[Any] = []
    if fault != "no_dashboard":
        dashboard_loaded(hass)
    if fault == "no_frontend":
        hass.config.components.remove("frontend")
    elif fault == "import_fails":
        monkeypatch.setitem(sys.modules, dashboard_module.__name__, None)
    elif fault == "constructor_raises":
        patches.append(
            patch.object(
                dashboard_module.DashboardPlugin, "__init__", side_effect=RuntimeError("no")
            )
        )
    elif fault == "command_registration_raises":
        patches.append(
            patch.object(websocket_api, "async_register", side_effect=RuntimeError("no"))
        )
    elif fault == "command_registration_in_home_assistant_raises":
        patches.append(
            patch.object(websocket_api, "async_register_command", side_effect=ValueError("no"))
        )
    elif fault == "declaring_raises":
        patches.append(
            patch.object(VThermAPI, "register_ui_plugin", side_effect=RuntimeError("broken"))
        )
    elif fault == "id_taken":
        patches.append(
            patch.object(
                VThermAPI, "register_ui_plugin", side_effect=ValueError("already registered")
            )
        )
    elif fault == "serving_raises":
        served.register.side_effect = OSError("the folder cannot be served")
    elif fault == "module_missing":
        served.module.unlink()
    elif fault == "view_raises":
        patches.append(patch.object(websocket_api, "dashboard_view", side_effect=RuntimeError("x")))
    elif fault == "task_waits":
        served.register.side_effect = never
    for one in patches:
        one.start()
    try:
        runtime = await build(home, ASKING)
        # VT's thresholds say no, the zone asks: VT follows the plugin
        assert home.boiler.is_on is True
        outcome = heating(home, runtime, service_calls)
        if fault == "task_waits":
            await home.advance(60)  # time passes with the task still waiting
        if fault == "view_raises":
            for _ in range(100):  # a hundred questions that fail change nothing either
                reply = await ask.message()
                assert reply["success"] is False
                assert reply["error"]["code"] == "unknown_error"
        elif fault in ("no_fault", "declaring_raises", "id_taken", "serving_raises", "task_waits"):
            assert (await ask())["answer"] == "heat"  # the command works beside the failure
        assert heating(home, runtime, service_calls) == outcome == EXPECTED_HEATING, fault
        assert runtime.failed is False
        # the fault was one: the widgets are declared only where nothing failed
        if DECLARED[fault] is not None:
            assert bool(declared(home)) is DECLARED[fault], fault
        if fault in LOGGED:  # the setup says so, once, at the warning level
            said = [r for r in caplog.records if r.levelno == logging.WARNING]
            assert any("widgets" in r.getMessage() for r in said), fault
        # the unload ends cleanly whatever the dashboard part was doing, and VT decides again
        assert await hass.config_entries.async_unload(home.entry.entry_id)
        await hass.async_block_till_done()
        assert home.entry.state is ConfigEntryState.NOT_LOADED
        assert home.api is not None
        assert home.api.get_central_boiler_decider() is None
        assert runtime.stopped is True
    finally:
        for one in patches:
            one.stop()
    assert fault in FAULTS
    assert [r for r in caplog.records if r.levelno >= logging.ERROR and "dashboard" in r.name] == []


async def test_a_setup_that_is_waiting_for_the_dashboard_part_is_not_held_up(
    home: Home, served: Served
) -> None:
    """The dashboard part runs in a task of its own: a step of it that never ends does not hold the
    setup (the entry is loaded at once, the decider registered), and the unload cancels it."""
    dashboard_loaded(home.hass)
    served.register.side_effect = never
    home.vt()
    home.add_zone("z1")
    home.link("z1")
    async with asyncio.timeout(10):
        runtime = await set_up_entry(home)
    assert home.entry.state is ConfigEntryState.LOADED
    assert runtime.control.status.value == "registered"
    assert declared(home) == {}  # not declared yet: its start is still serving the folder
    async with asyncio.timeout(10):
        assert await home.hass.config_entries.async_unload(home.entry.entry_id)
        await home.hass.async_block_till_done(wait_background_tasks=True)
    assert declared(home) == {}


# --- declared ------------------------------------------------------------------------------------


async def test_declared_with_the_dashboard_loaded_before(home: Home, served: Served) -> None:
    """On the plugin's own folder, with a digest of the module in the address, the dashboard
    versions it was built and tested for, once; the folder is served once."""
    home.vt()
    dashboard_loaded(home.hass)
    spy = Spy(home.api)
    await start(home)
    assert declared(home) == {PLUGIN_ID: (served.url, VERSIONS)}
    assert re.fullmatch(r"[0-9a-f]{12}", served.digest)
    assert spy.calls == [("register", PLUGIN_ID)]
    assert home.api is not None
    [plugin] = home.api.get_ui_plugins()
    # after the dashboard's own plugins whose tiles it takes the places of: the thermostats'
    # summary (core) and the boiler's tiles (core_central_boiler)
    assert plugin.load_after == LOAD_AFTER
    assert plugin.requires == ()
    assert plugin.load_before == ()
    served.register.assert_awaited_once()
    assert served.register.await_args is not None
    [config] = served.register.await_args.args[0]
    assert config.url_path == STATIC_URL
    assert Path(config.path) == served.folder


async def test_the_address_changes_with_the_content_of_the_module(
    home: Home, served: Served
) -> None:
    home.vt()
    dashboard_loaded(home.hass)
    await start(home)
    first = declared(home)[PLUGIN_ID][0]
    served.module.write_bytes(CONTENT + b"// another build\n")
    assert await home.hass.config_entries.async_reload(home.entry.entry_id)
    await settle(home.hass)
    second = declared(home)[PLUGIN_ID][0]
    assert first != second
    assert second == served.url
    assert first.split("?v=")[0] == second.split("?v=")[0]


async def test_a_dashboard_set_up_after_the_plugin_gets_it_as_it_loads(
    home: Home, served: Served
) -> None:
    home.vt()
    spy = Spy(home.api)
    await start(home)
    assert spy.calls == []
    served.register.assert_awaited_once()  # served already: only the declaring waits
    home.hass.bus.async_fire(EVENT_COMPONENT_LOADED, {"component": "weather"})
    await home.hass.async_block_till_done()
    assert spy.calls == []  # another component loading changes nothing
    dashboard_loaded(home.hass)
    home.hass.bus.async_fire(EVENT_COMPONENT_LOADED, {"component": DASHBOARD})
    await home.hass.async_block_till_done()
    assert declared(home) == {PLUGIN_ID: (served.url, VERSIONS)}
    home.hass.bus.async_fire(EVENT_COMPONENT_LOADED, {"component": DASHBOARD})
    await home.hass.async_block_till_done()
    assert spy.calls == [("register", PLUGIN_ID)]  # once per run
    assert await home.hass.config_entries.async_unload(home.entry.entry_id)
    assert declared(home) == {}


async def test_the_event_of_a_dashboard_that_is_not_in_the_components_declares_nothing(
    home: Home, served: Served
) -> None:
    home.vt()
    spy = Spy(home.api)
    await start(home)
    home.hass.bus.async_fire(EVENT_COMPONENT_LOADED, {"component": DASHBOARD})
    await home.hass.async_block_till_done()
    assert spy.calls == []  # said to be loaded, not among the components: wait on
    dashboard_loaded(home.hass)
    home.hass.bus.async_fire(EVENT_COMPONENT_LOADED, {"component": DASHBOARD})
    await home.hass.async_block_till_done()
    assert spy.calls == [("register", PLUGIN_ID)]


async def test_a_reload_withdraws_and_declares_again_and_serves_once(
    home: Home, served: Served
) -> None:
    home.vt()
    dashboard_loaded(home.hass)
    spy = Spy(home.api)
    await start(home)
    before = declared(home)
    assert await home.hass.config_entries.async_reload(home.entry.entry_id)
    await settle(home.hass)
    assert spy.calls == [
        ("register", PLUGIN_ID),
        ("unregister", PLUGIN_ID),
        ("register", PLUGIN_ID),
    ]
    assert declared(home) == before
    served.register.assert_awaited_once()  # a folder is served once per run of Home Assistant


async def test_the_unload_withdraws_and_a_dashboard_loading_later_gets_nothing(
    home: Home, served: Served
) -> None:
    home.vt()
    spy = Spy(home.api)
    await start(home)  # the dashboard not loaded: the declaring waits for it
    assert await home.hass.config_entries.async_unload(home.entry.entry_id)
    await home.hass.async_block_till_done()
    dashboard_loaded(home.hass)
    home.hass.bus.async_fire(EVENT_COMPONENT_LOADED, {"component": DASHBOARD})
    await home.hass.async_block_till_done()
    assert spy.calls == []
    assert declared(home) == {}
    # and the same with it declared first
    assert await home.hass.config_entries.async_setup(home.entry.entry_id)
    await settle(home.hass)
    assert declared(home) == {PLUGIN_ID: (served.url, VERSIONS)}
    assert await home.hass.config_entries.async_unload(home.entry.entry_id)
    await home.hass.async_block_till_done()
    assert declared(home) == {}
    assert spy.calls == [("register", PLUGIN_ID), ("unregister", PLUGIN_ID)]


async def test_stopped_while_the_folder_is_being_served_nothing_is_declared(
    home: Home, served: Served
) -> None:
    home.vt()
    dashboard_loaded(home.hass)
    spy = Spy(home.api)
    release: asyncio.Future[None] = asyncio.get_running_loop().create_future()

    async def slow(_configs: Any) -> None:
        await release

    served.register.side_effect = slow
    plugin = dashboard_module.DashboardPlugin(home.hass)
    task = home.hass.async_create_task(plugin.async_start())
    await asyncio.sleep(0)
    assert not task.done()
    plugin.stop()
    release.set_result(None)
    await task
    await home.hass.async_block_till_done()
    assert spy.calls == []
    assert declared(home) == {}


async def test_stopped_while_the_version_is_being_read_nothing_is_declared(
    home: Home, served: Served
) -> None:
    """The module's digest is read in the executor; a stop meanwhile declares nothing, and a
    dashboard loading afterwards gets nothing either."""
    home.vt()
    dashboard_loaded(home.hass)
    spy = Spy(home.api)
    reading, go = threading.Event(), threading.Event()

    def slow_version() -> str:
        reading.set()
        go.wait(10)
        return "0123456789ab"

    plugin = dashboard_module.DashboardPlugin(home.hass)
    try:
        with patch.object(dashboard_module, "module_version", slow_version):
            task = home.hass.async_create_task(plugin.async_start())
            # the clock is frozen here, so wait in a thread of the real one
            assert await home.hass.async_add_executor_job(reading.wait, 10)
            plugin.stop()
            go.set()
            await task
    finally:
        go.set()
    await home.hass.async_block_till_done()
    assert spy.calls == []
    home.hass.bus.async_fire(EVENT_COMPONENT_LOADED, {"component": DASHBOARD})
    await home.hass.async_block_till_done()
    assert spy.calls == []


async def test_stopped_while_waiting_for_the_dashboard_it_never_declares(
    home: Home, served: Served
) -> None:
    home.vt()
    spy = Spy(home.api)
    plugin = dashboard_module.DashboardPlugin(home.hass)
    await plugin.async_start()  # the dashboard is not loaded: waits for its event
    plugin.stop()
    dashboard_loaded(home.hass)
    home.hass.bus.async_fire(EVENT_COMPONENT_LOADED, {"component": DASHBOARD})
    await home.hass.async_block_till_done()
    assert spy.calls == []


async def test_a_plugin_that_never_started_or_is_stopped_twice_raises_nothing(
    home: Home, served: Served
) -> None:
    home.vt()
    dashboard_loaded(home.hass)
    plugin = dashboard_module.DashboardPlugin(home.hass)
    plugin.stop()
    plugin.stop()
    await plugin.async_start()  # started after its stop: nothing
    assert declared(home) == {}
    again = dashboard_module.DashboardPlugin(home.hass)
    await again.async_start()
    assert PLUGIN_ID in declared(home)
    again.stop()
    again.stop()
    assert declared(home) == {}


# --- declared, negative -------------------------------------------------------------------------


async def test_nothing_and_not_a_line_of_log_without_the_dashboard(
    home: Home, served: Served, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    home.vt()
    spy = Spy(home.api)
    await start(home)
    assert home.entry.state is ConfigEntryState.LOADED
    assert await home.hass.config_entries.async_unload(home.entry.entry_id)
    assert spy.calls == []
    assert own_logs(caplog) == []


async def test_nothing_without_the_frontend(home: Home) -> None:
    """A minimal Home Assistant: nothing serves the module, so nothing is declared and nothing
    is served."""
    home.vt()
    dashboard_loaded(home.hass)
    spy = Spy(home.api)
    await start(home)
    assert home.entry.state is ConfigEntryState.LOADED
    assert spy.calls == []
    assert declared(home) == {}


@pytest.mark.parametrize("http", [None, "missing"])
async def test_nothing_with_the_frontend_but_no_http_server(
    home: Home, served: Served, http: str | None
) -> None:
    home.vt()
    dashboard_loaded(home.hass)
    spy = Spy(home.api)
    if http is None:
        home.hass.http = None  # type: ignore[assignment]
    else:
        del home.hass.http
    await start(home)
    assert home.entry.state is ConfigEntryState.LOADED
    assert spy.calls == []
    served.register.assert_not_awaited()


async def test_the_dashboard_loaded_but_no_api_declares_nothing_and_the_next_start_does(
    home: Home, served: Served
) -> None:
    """VT stores its API in its own setup. Where it is not there, the plugin does not create one
    (that would leave VT a bare one): nothing now; at the entry's next start, declared."""
    dashboard_loaded(home.hass)
    assert VT_DOMAIN not in home.hass.data
    await start(home)
    assert home.entry.state is ConfigEntryState.LOADED
    assert VT_DOMAIN not in home.hass.data
    assert vtherm_api_hass() is None  # nobody asked ``vtherm_api`` for an API
    api = home.vt()  # VT has its API at last
    assert api.get_ui_plugins() == []
    assert await home.hass.config_entries.async_reload(home.entry.entry_id)
    await settle(home.hass)
    assert declared(home) == {PLUGIN_ID: (served.url, VERSIONS)}


@pytest.mark.parametrize(
    "how", ["no_method", "raises", "value_error", "not_callable", "unreadable"]
)
async def test_an_api_that_cannot_take_the_plugin_stops_nothing_and_is_logged_once_at_most(
    home: Home,
    served: Served,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
    how: str,
) -> None:
    """VT's API is input too: no method (an older ``vtherm_api``), a method that raises, one that
    refuses the declaration, one that is not a method, an API that cannot even be asked. The entry
    runs through a reload and the unload, nothing is raised, there is one warning at most in the
    whole run, and the heating is as without it."""
    if how == "no_method":
        api: Any = BareApi()
        store_api(home.hass, api)
        home.api = api
    else:
        api = home.vt()
    dashboard_loaded(home.hass)
    calls: list[str] = []
    if how == "raises":

        def register(*_args: Any, **_kwargs: Any) -> None:
            calls.append("register")
            raise RuntimeError("the registry is broken")

        api.register_ui_plugin = register
    elif how == "value_error":

        def refuse(*_args: Any, **_kwargs: Any) -> None:
            calls.append("register")
            raise ValueError("a UI plugin with the identifier is already registered")

        api.register_ui_plugin = refuse
    elif how == "not_callable":
        api.register_ui_plugin = "not a method"
    elif how == "unreadable":

        def unreadable(self: Any, name: str) -> Any:
            if name == "register_ui_plugin":
                raise RuntimeError("cannot be asked")
            return object.__getattribute__(self, name)

        monkeypatch.setattr(type(api), "__getattribute__", unreadable)
    caplog.set_level(logging.DEBUG)
    await start(home)
    assert home.entry.state is ConfigEntryState.LOADED
    assert await home.hass.config_entries.async_reload(home.entry.entry_id)
    await settle(home.hass)
    assert home.entry.state is ConfigEntryState.LOADED
    assert await home.hass.config_entries.async_unload(home.entry.entry_id)
    await home.hass.async_block_till_done()
    warnings = own_logs(caplog, logging.WARNING)
    assert len(warnings) <= 1, [r.getMessage() for r in warnings]
    if how in ("raises", "value_error"):
        assert len(warnings) == 1  # once per run, though it was tried at two starts
        assert calls == ["register", "register"]
    if how in ("no_method", "not_callable", "unreadable"):
        assert warnings == []  # an API that takes no plugin is not a fault of the user's


async def test_the_id_taken_is_one_warning_and_the_other_declaration_is_never_withdrawn(
    home: Home, served: Served, caplog: pytest.LogCaptureFixture
) -> None:
    api = home.vt()
    dashboard_loaded(home.hass)
    api.register_ui_plugin(PLUGIN_ID, "/elsewhere.js", ">=0.1")
    spy = Spy(api)
    await start(home)
    assert await home.hass.config_entries.async_reload(home.entry.entry_id)
    await settle(home.hass)
    assert await home.hass.config_entries.async_unload(home.entry.entry_id)
    await home.hass.async_block_till_done()
    warnings = own_logs(caplog, logging.WARNING)
    assert len(warnings) == 1
    assert PLUGIN_ID in warnings[0].getMessage()
    assert declared(home) == {PLUGIN_ID: ("/elsewhere.js", ">=0.1")}
    assert ("unregister", PLUGIN_ID) not in spy.calls


async def test_a_withdrawal_that_raises_stops_nothing(
    home: Home, served: Served, caplog: pytest.LogCaptureFixture
) -> None:
    api: Any = home.vt()
    dashboard_loaded(home.hass)

    def broken(_plugin_id: str) -> None:
        raise RuntimeError("the registry is broken")

    api.unregister_ui_plugin = broken
    await start(home)
    assert PLUGIN_ID in declared(home)
    assert await home.hass.config_entries.async_unload(home.entry.entry_id)
    await home.hass.async_block_till_done()
    assert home.entry.state is ConfigEntryState.NOT_LOADED
    assert own_logs(caplog, logging.WARNING) == []  # at the debug level at most


async def test_a_withdrawal_that_is_missing_stops_nothing(home: Home, served: Served) -> None:
    api: Any = home.vt()
    dashboard_loaded(home.hass)
    await start(home)
    api.unregister_ui_plugin = None
    assert await home.hass.config_entries.async_unload(home.entry.entry_id)
    await home.hass.async_block_till_done()
    assert home.entry.state is ConfigEntryState.NOT_LOADED


async def test_the_declaration_is_withdrawn_from_the_api_it_was_made_to(
    home: Home, served: Served
) -> None:
    """VT stores a new API object meanwhile (its integration restarted): the old one is withdrawn
    from, the new one is not touched."""
    first = home.vt()
    dashboard_loaded(home.hass)
    await start(home)
    assert PLUGIN_ID in {p.id for p in first.get_ui_plugins()}
    second = VThermAPI()
    second.register_ui_plugin("another_plugin", "/other.js", ">=1")
    store_api(home.hass, second)
    assert await home.hass.config_entries.async_unload(home.entry.entry_id)
    await home.hass.async_block_till_done()
    assert first.get_ui_plugins() == []
    assert [p.id for p in second.get_ui_plugins()] == ["another_plugin"]


async def test_the_folder_that_cannot_be_served_is_tried_again_at_the_next_start(
    home: Home, served: Served, caplog: pytest.LogCaptureFixture
) -> None:
    home.vt()
    dashboard_loaded(home.hass)
    served.register.side_effect = OSError("the folder cannot be served")
    await start(home)
    assert declared(home) == {}
    assert own_logs(caplog, logging.WARNING)  # said
    served.register.side_effect = None
    assert await home.hass.config_entries.async_reload(home.entry.entry_id)
    await settle(home.hass)
    assert declared(home) == {PLUGIN_ID: (served.url, VERSIONS)}


# --- the module's digest ------------------------------------------------------------------------


async def test_the_digest_is_twelve_hex_digits_of_the_modules_sha256(served: Served) -> None:
    assert dashboard_module.module_version() == hashlib.sha256(CONTENT).hexdigest()[:12]
    served.module.write_bytes(b"")
    assert dashboard_module.module_version() == hashlib.sha256(b"").hexdigest()[:12]


@pytest.mark.parametrize("how", ["absent", "a_folder"])
async def test_a_module_that_cannot_be_read_has_the_version_missing(
    served: Served, how: str
) -> None:
    served.module.unlink()
    if how == "a_folder":
        served.module.mkdir()
    assert dashboard_module.module_version() == "missing"


def test_the_names_the_plan_fixes() -> None:
    assert dashboard_module.PLUGIN_ID == PLUGIN_ID == DOMAIN
    assert dashboard_module.DASHBOARD_DOMAIN == DASHBOARD
    assert dashboard_module.DASHBOARD_VERSIONS == VERSIONS
    assert dashboard_module.MODULE == MODULE
    assert dashboard_module.STATIC_URL == STATIC_URL
    assert dashboard_module.LOAD_AFTER == LOAD_AFTER
    assert websocket_api.COMMAND == f"{DOMAIN}/dashboard"
    assert websocket_api.NOT_RUNNING == "not_running"
