"""The plugin's cards for a user's own dashboards: how the frontend is told to load them.

Written from the plan "cards" (its contract, "The plugin"), not from the code. ``CardsModule(hass)``
with ``async_start()`` and ``stop()`` serves the folder of the built modules (once per run of Home
Assistant, shared with ``dashboard.py``), adds one address
``/<static>/vtherm-zone-boiler-demand-cards.js?v=<12 hex of its SHA-256>`` to the frontend's extra
modules, registers the websocket commands, and takes exactly that address back at ``stop()``. It
starts in a background task of the entry, on its own: with no VTherm Dashboard, and with the
dashboard's part failing, the cards still work; and the heating's setup is never held up by it.

Home Assistant's frontend and HTTP server are stand-ins here (the tests have no frontend package):
the frontend's list of extra modules is a small recording object (strict, as the oldest Home
Assistant's was: taking back an address that is not there raises), the HTTP server a mock that
records what is served, and the folder of the modules a temporary one with files of known content.

Negative tests: the frontend absent, the HTTP server absent or missing, the file missing (or a
folder in its place), the frontend's list that raises when added to or taken from or is not there at
all, the folder that cannot be served (and is tried again), a start cancelled, a stop before the
start ended (while the folder is served and while the file is read), a stop twice, a stop that never
had a start, a start after the stop, a reload, the VTherm Dashboard absent, failing in any way, or
loaded after, and every failure of the cards' own part against the heating: the setup returns True,
the decider stays, VT's requests and the boiler are what they are.
"""

from __future__ import annotations

import asyncio
import hashlib
import inspect
import logging
import os
import re
import sys
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import EVENT_CALL_SERVICE, EVENT_COMPONENT_LOADED
from homeassistant.core import Event, HomeAssistant, callback

from custom_components.vtherm_zone_boiler_demand import cards as cards_module
from custom_components.vtherm_zone_boiler_demand import dashboard as dashboard_module
from custom_components.vtherm_zone_boiler_demand import websocket_api
from custom_components.vtherm_zone_boiler_demand.const import DOMAIN
from tests.test_dashboard import (
    EXPECTED_HEATING,
    PLUGIN_ID,
    dashboard_loaded,
    declared,
    heating,
    never,
    settle,
)
from tests.test_runtime import Home, set_up_entry
from tests.test_websocket_api import ASKING, Asker, build
from tests.vt_fakes import reset_vtherm_api_class

STATIC_URL = f"/{DOMAIN}_frontend"
"""Where the folder is served: the one address both modules live under."""
CARDS_MODULE = "vtherm-zone-boiler-demand-cards.js"
DASHBOARD_MODULE = "vtherm-zone-boiler-demand-dashboard.js"
CARDS_CONTENT = b"export const cards = 'the cards module as built';\n"
DASHBOARD_CONTENT = b"export const widgets = 'the dashboard module as built';\n"
MODULE_URLS = "frontend_extra_module_url"
"""Where Home Assistant's frontend keeps the extra modules it loads (an interface fact)."""
ES5_URLS = "frontend_extra_js_url_es5"
LOGGER = "custom_components.vtherm_zone_boiler_demand.cards"
ADDRESS = re.compile(rf"^{re.escape(STATIC_URL)}/{re.escape(CARDS_MODULE)}\?v=[0-9a-f]{{12}}$")
OTHER_URL = "/somebody_elses_static/their-card.js?v=1"
"""An address somebody else's integration added: never touched by the cards."""


@pytest.fixture(autouse=True)
def _fresh_vt_api_class() -> Any:
    reset_vtherm_api_class()
    yield
    reset_vtherm_api_class()


class Urls:
    """Home Assistant's ``UrlManager`` for the extra modules, recording, and strict as an older one
    was: taking back an address that is not there raises."""

    def __init__(self) -> None:
        self.urls: frozenset[str] = frozenset()
        self.added: list[str] = []
        self.removed: list[str] = []
        self.add_fails: Exception | None = None
        self.remove_fails: Exception | None = None

    def add(self, url: str) -> None:
        self.added.append(url)
        if self.add_fails is not None:
            raise self.add_fails
        self.urls = self.urls | {url}

    def remove(self, url: str) -> None:
        self.removed.append(url)
        if self.remove_fails is not None:
            raise self.remove_fails
        if url not in self.urls:
            raise KeyError(url)
        self.urls = self.urls - {url}


class Served:
    """Home Assistant's frontend and HTTP server as running, and the folder of the built modules."""

    def __init__(self, hass: HomeAssistant, folder: Path) -> None:
        self.hass = hass
        self.folder = folder
        self.register = AsyncMock()
        """Home Assistant's ``async_register_static_paths``."""
        self.modules = Urls()
        self.es5 = Urls()
        hass.config.components.add("frontend")
        hass.http = MagicMock()
        hass.http.async_register_static_paths = self.register
        hass.data[MODULE_URLS] = self.modules
        hass.data[ES5_URLS] = self.es5

    @property
    def module(self) -> Path:
        return self.folder / CARDS_MODULE

    @property
    def digest(self) -> str:
        return hashlib.sha256(self.module.read_bytes()).hexdigest()[:12]

    @property
    def url(self) -> str:
        return f"{STATIC_URL}/{CARDS_MODULE}?v={self.digest}"

    @property
    def urls(self) -> frozenset[str]:
        return self.modules.urls


@pytest.fixture
def served(hass: HomeAssistant, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Served:
    folder = tmp_path / "frontend"
    folder.mkdir()
    (folder / CARDS_MODULE).write_bytes(CARDS_CONTENT)
    (folder / DASHBOARD_MODULE).write_bytes(DASHBOARD_CONTENT)
    # Whichever of the two modules names the folder, it is this one.
    monkeypatch.setattr(dashboard_module, "FRONTEND_DIR", folder)
    monkeypatch.setattr(cards_module, "FRONTEND_DIR", folder, raising=False)
    return Served(hass, folder)


@pytest.fixture
async def home(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> Any:
    freezer.move_to("2026-12-18 12:00:00+00:00")
    house = Home(hass, freezer)
    yield house
    await house.stop()


@pytest.fixture
def ask(hass: HomeAssistant, hass_ws_client: Any) -> Asker:
    return Asker(hass, hass_ws_client)


def own_logs(
    caplog: pytest.LogCaptureFixture, level: int = logging.NOTSET
) -> list[logging.LogRecord]:
    return [r for r in caplog.records if r.name == LOGGER and r.levelno >= level]


async def start(home: Home, **options: Any) -> Any:
    runtime = await set_up_entry(home, options or None)
    await settle(home.hass)
    return runtime


def registered_commands(hass: HomeAssistant) -> set[str]:
    return set(hass.data.get("websocket_api", {}))


# --- started ------------------------------------------------------------------------------------


async def test_the_start_adds_one_address_with_a_digest_of_the_module_and_serves_the_folder(
    hass: HomeAssistant, served: Served
) -> None:
    module = cards_module.CardsModule(hass)
    await module.async_start()
    assert served.urls == {served.url}
    assert ADDRESS.match(served.url)
    assert served.modules.added == [served.url]
    assert served.es5.added == []  # a module, not a script of the old kind
    served.register.assert_awaited_once()
    [config] = served.register.await_args.args[0]
    assert config.url_path == STATIC_URL
    assert Path(config.path) == served.folder


async def test_the_digest_is_twelve_hex_digits_of_the_cards_module_not_the_dashboards(
    hass: HomeAssistant, served: Served
) -> None:
    await cards_module.CardsModule(hass).async_start()
    [url] = served.urls
    assert url.endswith(f"?v={hashlib.sha256(CARDS_CONTENT).hexdigest()[:12]}")
    assert hashlib.sha256(DASHBOARD_CONTENT).hexdigest()[:12] not in url
    assert url.split("?")[0] == f"{STATIC_URL}/{CARDS_MODULE}"


async def test_the_address_changes_with_the_content_of_the_module(
    hass: HomeAssistant, served: Served
) -> None:
    first = cards_module.CardsModule(hass)
    await first.async_start()
    [before] = served.urls
    first.stop()
    served.module.write_bytes(CARDS_CONTENT + b"// another build\n")
    second = cards_module.CardsModule(hass)
    await second.async_start()
    [after] = served.urls
    assert before != after
    assert after == served.url
    assert before.split("?v=")[0] == after.split("?v=")[0]
    assert served.urls == {after}


async def test_a_start_twice_leaves_one_address_and_the_stop_takes_it_back(
    hass: HomeAssistant, served: Served
) -> None:
    """Started twice: the address is there once (the frontend's list is a set), and the stop takes
    back what was added, whichever of the starts did it."""
    module = cards_module.CardsModule(hass)
    await module.async_start()
    await module.async_start()
    assert served.urls == {served.url}
    module.stop()
    assert served.urls == frozenset()


async def test_the_start_registers_the_dashboard_command(
    hass: HomeAssistant, served: Served
) -> None:
    assert websocket_api.COMMAND not in registered_commands(hass)
    await cards_module.CardsModule(hass).async_start()
    assert websocket_api.COMMAND in registered_commands(hass)


async def test_the_start_registers_the_history_command_the_chart_card_asks(
    hass: HomeAssistant, served: Served
) -> None:
    """The plan says "the websocket commands": the chart card asks the record, and the record's
    command is registered by the history's own start as well, which runs in its own task.
    Registering twice is harmless."""
    from custom_components.vtherm_zone_boiler_demand import history

    await cards_module.CardsModule(hass).async_start()
    assert history.COMMAND in registered_commands(hass)


async def test_the_commands_are_registered_once_whoever_starts_first(
    hass: HomeAssistant, served: Served
) -> None:
    dashboard_loaded(hass)
    with patch.object(
        websocket_api, "async_register_command", wraps=websocket_api.async_register_command
    ) as register:
        await cards_module.CardsModule(hass).async_start()
        await dashboard_module.DashboardPlugin(hass).async_start()
        await cards_module.CardsModule(hass).async_start()
    ours = [c for c in register.call_args_list if websocket_api.ws_dashboard in c.args]
    assert len(ours) <= 1
    assert websocket_api.COMMAND in registered_commands(hass)


# --- the folder is served once, whoever starts ---------------------------------------------


async def test_the_folder_is_served_once_when_the_cards_and_the_dashboard_both_start(
    hass: HomeAssistant, served: Served
) -> None:
    await cards_module.CardsModule(hass).async_start()
    await dashboard_module.DashboardPlugin(hass).async_start()
    served.register.assert_awaited_once()


async def test_the_folder_is_served_once_when_the_dashboard_started_first(
    hass: HomeAssistant, served: Served
) -> None:
    await dashboard_module.DashboardPlugin(hass).async_start()
    await cards_module.CardsModule(hass).async_start()
    served.register.assert_awaited_once()
    assert served.urls == {served.url}


async def test_the_folder_is_served_once_when_both_start_at_the_same_time(
    hass: HomeAssistant, served: Served
) -> None:
    release: asyncio.Future[None] = asyncio.get_running_loop().create_future()

    async def slow(_configs: Any) -> None:
        await release

    served.register.side_effect = slow
    cards = hass.async_create_task(cards_module.CardsModule(hass).async_start())
    dash = hass.async_create_task(dashboard_module.DashboardPlugin(hass).async_start())
    await asyncio.sleep(0)
    await asyncio.sleep(0)
    release.set_result(None)
    await asyncio.gather(cards, dash)
    assert served.register.await_count == 1
    assert served.urls == {served.url}


async def test_the_folder_is_served_once_for_cards_started_again(
    hass: HomeAssistant, served: Served
) -> None:
    for _ in range(3):
        module = cards_module.CardsModule(hass)
        await module.async_start()
        module.stop()
    served.register.assert_awaited_once()


async def test_a_folder_that_cannot_be_served_gives_no_address_and_is_tried_again(
    hass: HomeAssistant, served: Served, caplog: pytest.LogCaptureFixture
) -> None:
    served.register.side_effect = OSError("the folder cannot be served")
    await cards_module.CardsModule(hass).async_start()
    assert served.urls == frozenset()
    assert served.modules.added == []
    assert own_logs(caplog, logging.WARNING)  # said
    served.register.side_effect = None
    again = cards_module.CardsModule(hass)
    await again.async_start()
    assert served.urls == {served.url}
    assert served.register.await_count == 2  # the failure did not mark the folder as served


async def test_a_folder_the_dashboard_could_not_serve_is_not_marked_for_the_cards(
    hass: HomeAssistant, served: Served
) -> None:
    served.register.side_effect = OSError("the folder cannot be served")
    await dashboard_module.DashboardPlugin(hass).async_start()
    served.register.side_effect = None
    await cards_module.CardsModule(hass).async_start()
    assert served.urls == {served.url}


# --- the cards stand on their own -----------------------------------------------------------


async def test_the_cards_need_no_vt_dashboard_and_no_vt_api(
    hass: HomeAssistant, served: Served, caplog: pytest.LogCaptureFixture
) -> None:
    """Nothing of VT is there at all (no API stored, no dashboard): the cards are still served."""
    caplog.set_level(logging.DEBUG)
    assert "vtherm_dashboard" not in hass.config.components
    module = cards_module.CardsModule(hass)
    await module.async_start()
    assert served.urls == {served.url}
    module.stop()
    assert served.urls == frozenset()
    assert own_logs(caplog, logging.WARNING) == []


async def test_a_dashboard_that_loads_later_changes_nothing_for_the_cards(
    hass: HomeAssistant, served: Served
) -> None:
    module = cards_module.CardsModule(hass)
    await module.async_start()
    before = (served.modules.added[:], served.modules.removed[:])
    dashboard_loaded(hass)
    hass.bus.async_fire(EVENT_COMPONENT_LOADED, {"component": dashboard_module.DASHBOARD_DOMAIN})
    await hass.async_block_till_done()
    assert (served.modules.added, served.modules.removed) == before
    assert served.urls == {served.url}


# --- stopped -------------------------------------------------------------------------------


async def test_the_stop_takes_back_exactly_the_address_it_added_and_no_other(
    hass: HomeAssistant, served: Served
) -> None:
    served.modules.urls = frozenset({OTHER_URL})
    module = cards_module.CardsModule(hass)
    await module.async_start()
    assert served.urls == {OTHER_URL, served.url}
    module.stop()
    assert served.urls == {OTHER_URL}
    assert served.modules.removed == [served.url]
    assert served.es5.removed == []


async def test_a_stop_twice_takes_back_once_and_raises_nothing(
    hass: HomeAssistant, served: Served
) -> None:
    module = cards_module.CardsModule(hass)
    await module.async_start()
    module.stop()
    module.stop()
    assert served.modules.removed == [served.url]
    assert served.urls == frozenset()


async def test_a_module_never_started_or_stopped_first_raises_and_adds_nothing(
    hass: HomeAssistant, served: Served
) -> None:
    module = cards_module.CardsModule(hass)
    module.stop()
    module.stop()
    await module.async_start()  # started after its stop: nothing
    assert served.modules.added == []
    assert served.urls == frozenset()
    served.register.assert_not_awaited()
    assert served.modules.removed == []
    again = cards_module.CardsModule(hass)
    await again.async_start()
    assert served.urls == {served.url}


async def test_stopped_while_the_folder_is_being_served_nothing_is_added(
    hass: HomeAssistant, served: Served
) -> None:
    release: asyncio.Future[None] = asyncio.get_running_loop().create_future()

    async def slow(_configs: Any) -> None:
        await release

    served.register.side_effect = slow
    module = cards_module.CardsModule(hass)
    task = hass.async_create_task(module.async_start())
    await asyncio.sleep(0)
    assert not task.done()
    module.stop()
    release.set_result(None)
    await task
    await hass.async_block_till_done()
    assert served.modules.added == []
    assert served.urls == frozenset()
    module.stop()  # and a stop after it is as quiet
    assert served.modules.removed == []


async def test_stopped_while_the_module_is_being_read_nothing_is_added(
    hass: HomeAssistant, served: Served, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The module's digest is read off the event loop; a stop meanwhile adds nothing."""
    reached = threading.Event()
    release: asyncio.Future[None] = asyncio.get_running_loop().create_future()
    real = hass.async_add_executor_job

    async def slow_job(func: Callable[..., Any], *args: Any) -> Any:
        reached.set()
        await release
        return await real(func, *args)

    monkeypatch.setattr(hass, "async_add_executor_job", slow_job)
    module = cards_module.CardsModule(hass)
    task = hass.async_create_task(module.async_start())
    for _ in range(5):
        await asyncio.sleep(0)
    assert reached.is_set(), "the digest is expected to be read through hass.async_add_executor_job"
    module.stop()
    release.set_result(None)
    await task
    await hass.async_block_till_done()
    assert served.modules.added == []
    assert served.urls == frozenset()


async def test_a_start_cancelled_while_serving_raises_only_the_cancellation(
    hass: HomeAssistant, served: Served
) -> None:
    gate: asyncio.Future[None] = asyncio.get_running_loop().create_future()

    async def stuck(_configs: Any) -> None:
        await gate

    served.register.side_effect = stuck
    task = hass.async_create_task(cards_module.CardsModule(hass).async_start())
    await asyncio.sleep(0)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert served.urls == frozenset()
    served.register.side_effect = None
    again = cards_module.CardsModule(hass)
    await again.async_start()
    assert served.urls == {
        served.url
    }  # the cancelled serving did not leave the folder marked as served


async def test_a_stop_that_raises_inside_the_frontend_is_no_error_for_the_caller(
    hass: HomeAssistant, served: Served, caplog: pytest.LogCaptureFixture
) -> None:
    module = cards_module.CardsModule(hass)
    await module.async_start()
    served.modules.remove_fails = RuntimeError("the frontend's list is broken")
    module.stop()  # nothing raised
    module.stop()
    assert list(own_logs(caplog, logging.WARNING)) == []  # the debug level at most


async def test_a_stop_after_the_frontend_forgot_the_address_raises_nothing(
    hass: HomeAssistant, served: Served
) -> None:
    module = cards_module.CardsModule(hass)
    await module.async_start()
    served.modules.urls = frozenset()  # somebody cleared the list: a strict remove raises KeyError
    module.stop()


async def test_a_stop_after_the_frontend_lost_its_list_raises_nothing(
    hass: HomeAssistant, served: Served
) -> None:
    module = cards_module.CardsModule(hass)
    await module.async_start()
    del hass.data[MODULE_URLS]
    module.stop()


# --- nothing to serve it with --------------------------------------------------------------


async def test_nothing_without_the_frontend_and_not_a_line_in_the_log(
    hass: HomeAssistant, served: Served, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    hass.config.components.remove("frontend")
    module = cards_module.CardsModule(hass)
    await module.async_start()
    module.stop()
    assert served.modules.added == []
    assert served.modules.removed == []
    served.register.assert_not_awaited()
    assert own_logs(caplog, logging.WARNING) == []


@pytest.mark.parametrize("http", [None, "missing"])
async def test_nothing_with_the_frontend_but_no_http_server(
    hass: HomeAssistant, served: Served, http: str | None
) -> None:
    if http is None:
        hass.http = None  # type: ignore[assignment]
    else:
        del hass.http
    module = cards_module.CardsModule(hass)
    await module.async_start()
    module.stop()
    assert served.modules.added == []
    served.register.assert_not_awaited()


@pytest.mark.parametrize("how", ["absent", "a_folder", "unreadable"])
async def test_no_file_no_address(
    hass: HomeAssistant, served: Served, caplog: pytest.LogCaptureFixture, how: str
) -> None:
    """A module that is not there, a folder where it should be, or one that cannot be read:
    nothing is told to the frontend (an address that leads nowhere would be a failed load in every
    browser)."""
    if how == "unreadable" and os.geteuid() == 0:
        pytest.skip("a superuser reads any file")
    if how == "unreadable":
        served.module.chmod(0)
    else:
        served.module.unlink()
    if how == "a_folder":
        served.module.mkdir()
    module = cards_module.CardsModule(hass)
    try:
        await module.async_start()
    finally:
        if how == "unreadable":
            served.module.chmod(0o644)
    assert served.modules.added == []
    assert served.urls == frozenset()
    module.stop()
    assert served.modules.removed == []
    assert list(own_logs(caplog, logging.ERROR)) == []


async def test_the_missing_file_is_noticed_at_each_start_not_remembered(
    hass: HomeAssistant, served: Served
) -> None:
    content = served.module.read_bytes()
    served.module.unlink()
    await cards_module.CardsModule(hass).async_start()
    assert served.urls == frozenset()
    served.module.write_bytes(content)
    await cards_module.CardsModule(hass).async_start()
    assert served.urls == {served.url}


async def test_a_frontend_that_refuses_the_address_leaves_nothing_to_take_back(
    hass: HomeAssistant, served: Served, caplog: pytest.LogCaptureFixture
) -> None:
    served.modules.add_fails = RuntimeError("the frontend's list is broken")
    module = cards_module.CardsModule(hass)
    await module.async_start()  # raises nothing
    assert served.urls == frozenset()
    assert own_logs(caplog, logging.WARNING)  # something it was meant to do is not done: said
    module.stop()
    assert served.modules.removed == []  # nothing was added, nothing is taken back


async def test_a_frontend_that_has_no_list_of_extra_modules_is_no_crash(
    hass: HomeAssistant, served: Served
) -> None:
    del hass.data[
        MODULE_URLS
    ]  # the frontend is listed among the components but its setup did not finish
    module = cards_module.CardsModule(hass)
    await module.async_start()
    module.stop()
    assert MODULE_URLS not in hass.data


# --- through the entry ---------------------------------------------------------------------


async def test_the_entry_adds_the_address_without_the_dashboard_and_the_unload_takes_it_back(
    home: Home, served: Served
) -> None:
    home.vt()
    await start(home)
    assert served.urls == {served.url}
    assert declared(home) == {}  # no dashboard: nothing declared to it
    assert await home.hass.config_entries.async_unload(home.entry.entry_id)
    await home.hass.async_block_till_done()
    assert served.urls == frozenset()
    assert served.modules.removed == [served.url]


async def test_the_entry_serves_the_folder_once_for_both_and_adds_both(
    home: Home, served: Served
) -> None:
    home.vt()
    dashboard_loaded(home.hass)
    await start(home)
    assert served.urls == {served.url}
    assert PLUGIN_ID in declared(home)
    served.register.assert_awaited_once()


async def test_a_reload_leaves_exactly_one_address(home: Home, served: Served) -> None:
    home.vt()
    await start(home)
    for _ in range(3):
        assert await home.hass.config_entries.async_reload(home.entry.entry_id)
        await settle(home.hass)
        assert served.urls == {served.url}
    served.register.assert_awaited_once()  # a folder is served once per run of Home Assistant
    assert served.modules.added.count(served.url) == 4
    assert served.modules.removed.count(served.url) == 3


async def test_a_reload_after_a_new_build_leaves_only_the_new_address(
    home: Home, served: Served
) -> None:
    home.vt()
    await start(home)
    old = served.url
    served.module.write_bytes(CARDS_CONTENT + b"// a newer build\n")
    assert await home.hass.config_entries.async_reload(home.entry.entry_id)
    await settle(home.hass)
    assert served.url != old
    assert served.urls == {served.url}


async def test_the_unload_leaves_other_integrations_addresses_alone(
    home: Home, served: Served
) -> None:
    home.vt()
    served.modules.urls = frozenset({OTHER_URL})
    await start(home)
    assert served.urls == {OTHER_URL, served.url}
    assert await home.hass.config_entries.async_unload(home.entry.entry_id)
    await home.hass.async_block_till_done()
    assert served.urls == {OTHER_URL}


async def test_the_command_still_answers_where_the_dashboards_part_failed(
    home: Home, served: Served, ask: Asker
) -> None:
    """Nothing else registers the dashboard command but the dashboard's part and the cards': with
    the first failed, the cards' part has done it."""
    with patch.object(dashboard_module.DashboardPlugin, "__init__", side_effect=RuntimeError("no")):
        runtime = await build(home, ASKING)
        await settle(home.hass)
        assert (await ask())["answer"] == "heat"
    assert runtime.failed is False
    assert websocket_api.COMMAND in registered_commands(home.hass)


# --- the heating comes first ---------------------------------------------------------------

FAULTS: dict[str, str] = {
    "no_fault": "the cards' part works: the baseline of all the others",
    "import_fails": "the module cards cannot be imported",
    "constructor_raises": "CardsModule's constructor raises",
    "command_registration_raises": "registering the command raises",
    "command_registration_in_home_assistant_raises": "Home Assistant refuses the command",
    "serving_raises": "the folder cannot be served",
    "module_missing": "the cards' file is not there",
    "adding_raises": "the frontend's list refuses the address",
    "removing_raises": "the frontend's list refuses to take it back (checked at the unload)",
    "no_extra_module_list": "the frontend has no list of extra modules",
    "task_waits": "the task is still waiting, for ever",
    "no_frontend": "Home Assistant has no frontend",
    "no_http": "Home Assistant has no HTTP server",
    "dashboard_absent": "VT's dashboard is not installed",
}

PRESENT: dict[str, bool] = {
    "no_fault": True,
    "import_fails": False,
    "constructor_raises": False,
    "command_registration_raises": False,
    "command_registration_in_home_assistant_raises": False,
    "serving_raises": False,
    "module_missing": False,
    "adding_raises": False,
    "removing_raises": True,
    "no_extra_module_list": False,
    "task_waits": False,
    "no_frontend": False,
    "no_http": False,
    "dashboard_absent": True,
}
"""Whether the cards' address is among the frontend's, once the setup has settled, in each case. (A
registration of the command that fails is the start's own failure; whether the address is then still
added is the plan's silence, so the case is not listed here: see ``UNKNOWN``.)"""
UNKNOWN = {"command_registration_raises", "command_registration_in_home_assistant_raises"}
LOGGED = {"import_fails", "constructor_raises", "serving_raises", "adding_raises"}
"""The faults the plugin says a warning about: something it was meant to do is not done."""
LOGGED_AS_CARDS = {"import_fails", "constructor_raises"}
"""Those whose warning is the entry's own (the part could not be set up) and must name the cards."""


@pytest.mark.parametrize("fault", sorted(FAULTS))
async def test_whatever_fails_in_the_cards_part_the_heating_is_the_same(
    home: Home,
    served: Served,
    ask: Asker,
    fault: str,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The first rule: the setup returns True, the decider stays registered, VT's requests and the
    boiler are what they are without the cards."""
    hass = home.hass
    service_calls: list[Event] = []

    @callback
    def record(event: Event) -> None:
        service_calls.append(event)

    hass.bus.async_listen(EVENT_CALL_SERVICE, record)
    patches: list[Any] = []
    if fault != "dashboard_absent":
        dashboard_loaded(hass)
    if fault == "no_frontend":
        hass.config.components.remove("frontend")
    elif fault == "no_http":
        del hass.http
    elif fault == "import_fails":
        monkeypatch.setitem(sys.modules, cards_module.__name__, None)
    elif fault == "constructor_raises":
        patches.append(
            patch.object(cards_module.CardsModule, "__init__", side_effect=RuntimeError("no"))
        )
    elif fault == "command_registration_raises":
        patches.append(
            patch.object(websocket_api, "async_register", side_effect=RuntimeError("no"))
        )
    elif fault == "command_registration_in_home_assistant_raises":
        patches.append(
            patch.object(websocket_api, "async_register_command", side_effect=ValueError("no"))
        )
    elif fault == "serving_raises":
        served.register.side_effect = OSError("the folder cannot be served")
    elif fault == "module_missing":
        served.module.unlink()
    elif fault == "adding_raises":
        served.modules.add_fails = RuntimeError("the list is broken")
    elif fault == "removing_raises":
        served.modules.remove_fails = RuntimeError("the list is broken")
    elif fault == "no_extra_module_list":
        del hass.data[MODULE_URLS]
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
        if fault in ("no_fault", "serving_raises", "task_waits", "adding_raises", "module_missing"):
            assert (await ask())["answer"] == "heat"  # the command works beside the failure
        assert heating(home, runtime, service_calls) == outcome == EXPECTED_HEATING, fault
        assert runtime.failed is False
        if fault not in UNKNOWN:
            present = served.module.exists() and served.url in served.urls
            assert present is PRESENT[fault], fault
        said = [
            r
            for r in caplog.records
            if r.levelno >= logging.WARNING
            and r.name.startswith("custom_components.vtherm_zone_boiler_demand")
        ]
        if fault in LOGGED_AS_CARDS:  # the setup says so, in words that name the cards
            assert any("card" in r.getMessage().lower() for r in said), fault
        if fault in LOGGED:  # a warning at least: something it was meant to do is not done
            assert said, fault
        # the unload ends cleanly whatever the cards' part was doing, and VT decides again
        assert await hass.config_entries.async_unload(home.entry.entry_id)
        await hass.async_block_till_done()
        assert home.entry.state is ConfigEntryState.NOT_LOADED
        assert home.api is not None
        assert home.api.get_central_boiler_decider() is None
        assert runtime.stopped is True
        if fault in ("no_fault", "dashboard_absent"):
            assert served.urls == frozenset()
    finally:
        for one in patches:
            one.stop()
    assert fault in FAULTS
    assert [r for r in caplog.records if r.levelno >= logging.ERROR and "cards" in r.name] == []


async def test_a_setup_that_is_waiting_for_the_cards_part_is_not_held_up(
    home: Home, served: Served
) -> None:
    """The cards' part runs in a task of its own: a step of it that never ends does not hold the
    setup (the entry is loaded at once, the decider registered), and the unload cancels it."""
    served.register.side_effect = never
    home.vt()
    home.add_zone("z1")
    home.link("z1")
    async with asyncio.timeout(10):
        runtime = await set_up_entry(home)
    assert home.entry.state is ConfigEntryState.LOADED
    assert runtime.control.status.value == "registered"
    assert served.urls == frozenset()  # not added yet: its start is still serving the folder
    async with asyncio.timeout(10):
        assert await home.hass.config_entries.async_unload(home.entry.entry_id)
        await home.hass.async_block_till_done(wait_background_tasks=True)
    assert served.urls == frozenset()


# --- the two parts do not hold each other up -----------------------------------------------

DASHBOARD_FAULTS = ["import_fails", "constructor_raises", "start_raises"]


@pytest.mark.parametrize("fault", DASHBOARD_FAULTS)
async def test_the_cards_work_whatever_the_dashboards_part_does(
    home: Home,
    served: Served,
    ask: Asker,
    fault: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    home.vt()
    dashboard_loaded(home.hass)
    patches: list[Any] = []
    if fault == "import_fails":
        monkeypatch.setitem(sys.modules, dashboard_module.__name__, None)
    elif fault == "constructor_raises":
        patches.append(
            patch.object(
                dashboard_module.DashboardPlugin, "__init__", side_effect=RuntimeError("no")
            )
        )
    elif fault == "start_raises":
        patches.append(
            patch.object(
                dashboard_module.DashboardPlugin,
                "async_start",
                new=MagicMock(side_effect=RuntimeError("no")),
            )
        )
    for one in patches:
        one.start()
    try:
        await start(home)
        assert home.entry.state is ConfigEntryState.LOADED
        assert served.urls == {served.url}, fault
        assert declared(home) == {}
    finally:
        for one in patches:
            one.stop()
    assert await home.hass.config_entries.async_unload(home.entry.entry_id)


async def test_the_dashboard_works_whatever_the_cards_part_does(
    home: Home,
    served: Served,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The cards' module cannot even be imported: the dashboard is declared all the same."""
    home.vt()
    dashboard_loaded(home.hass)
    monkeypatch.setitem(sys.modules, cards_module.__name__, None)
    await start(home)
    assert home.entry.state is ConfigEntryState.LOADED
    assert PLUGIN_ID in declared(home)
    assert served.urls == frozenset()


@pytest.mark.parametrize("name", ["async_start", "_start"])
async def test_the_dashboard_is_declared_whenever_the_cards_start_raises(
    home: Home, served: Served, name: str
) -> None:
    home.vt()
    dashboard_loaded(home.hass)
    # raised by the call itself, and inside the background task
    broken = MagicMock(side_effect=RuntimeError("no"))
    with patch.object(cards_module.CardsModule, name, new=broken):
        await start(home)
    broken.assert_called_once()
    assert home.entry.state is ConfigEntryState.LOADED
    assert PLUGIN_ID in declared(home)


async def test_a_dashboard_loaded_after_the_plugin_is_declared_and_the_cards_stand_beside_it(
    home: Home, served: Served
) -> None:
    home.vt()
    await start(home)
    assert declared(home) == {}
    assert served.urls == {served.url}
    dashboard_loaded(home.hass)
    home.hass.bus.async_fire(
        EVENT_COMPONENT_LOADED, {"component": dashboard_module.DASHBOARD_DOMAIN}
    )
    await home.hass.async_block_till_done()
    assert PLUGIN_ID in declared(home)
    assert served.urls == {served.url}
    assert await home.hass.config_entries.async_unload(home.entry.entry_id)
    await home.hass.async_block_till_done()
    assert declared(home) == {}
    assert served.urls == frozenset()


async def test_the_dashboard_part_stopped_leaves_the_cards_part_running_and_the_other_way_round(
    hass: HomeAssistant, served: Served
) -> None:
    dashboard_loaded(hass)
    cards = cards_module.CardsModule(hass)
    dash = dashboard_module.DashboardPlugin(hass)
    await cards.async_start()
    await dash.async_start()
    dash.stop()
    assert served.urls == {served.url}
    cards.stop()
    assert served.urls == frozenset()
    cards2 = cards_module.CardsModule(hass)
    dash2 = dashboard_module.DashboardPlugin(hass)
    await dash2.async_start()
    await cards2.async_start()
    cards2.stop()
    assert dash2.stopped is False
    dash2.stop()


# --- the names the plan fixes --------------------------------------------------------------


def test_the_module_and_the_static_address_are_the_plans() -> None:
    assert dashboard_module.STATIC_URL == STATIC_URL
    assert hasattr(cards_module, "CardsModule")
    module = cards_module.CardsModule
    assert callable(getattr(module, "async_start", None))
    assert callable(getattr(module, "stop", None))
    assert inspect.iscoroutinefunction(module.async_start)
    assert not inspect.iscoroutinefunction(module.stop)


async def test_the_module_serves_no_other_folder_than_the_built_one(
    hass: HomeAssistant, served: Served
) -> None:
    """Only the one folder of the built files is served, under the one address; never a path of the
    plugin's code or of the repository."""
    await cards_module.CardsModule(hass).async_start()
    [config] = served.register.await_args.args[0]
    assert Path(config.path) == served.folder
    assert not re.search(r"\.\.|custom_components|\.py$", config.url_path)


async def test_the_second_part_waits_until_the_folder_is_served_and_tries_itself(
    hass: HomeAssistant,
) -> None:
    """The dashboard's part is serving the folder when the cards' asks: not served yet is not
    served, and where the first failed the second serves it, once."""
    going, calls = asyncio.Event(), 0

    async def register(_configs: Any) -> None:
        nonlocal calls
        calls += 1
        if calls == 1:
            await going.wait()
            raise OSError("no")

    with patch.object(hass, "http", MagicMock(async_register_static_paths=register), create=True):
        first = asyncio.create_task(dashboard_module.async_serve(hass))
        second = asyncio.create_task(dashboard_module.async_serve(hass))
        await asyncio.sleep(0)
        assert not second.done()
        going.set()
        with pytest.raises(OSError, match="no"):
            await first
        await second
        assert calls == 2
        await dashboard_module.async_serve(hass)
        assert calls == 2
