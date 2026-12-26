"""The real VT the tests run against: the newest released one, from ``vendor/``
(``scripts/vendor.sh``), loads beside the plugin with the newest released ``vtherm_api``."""

from __future__ import annotations

import json
from pathlib import Path

from awesomeversion import AwesomeVersion
from homeassistant.core import HomeAssistant
from homeassistant.loader import async_get_integration
from homeassistant.setup import async_setup_component
from pytest_homeassistant.common import MockConfigEntry

from custom_components.vtherm_fine_grained_demand.const import DOMAIN, VT_REQUIRED

ROOT = Path(__file__).resolve().parents[1]
VT_MANIFEST = ROOT / "vendor/custom_components/versatile_thermostat/manifest.json"


def test_vendored_vt_needs_no_newer_home_assistant_than_ours() -> None:
    """VT's own minimum (its hacs.json) is not above the plugin's (``hacs.json``)."""
    vt_hacs = VT_MANIFEST.resolve().parents[2] / "hacs.json"
    ours = json.loads((ROOT / "hacs.json").read_text(encoding="utf-8"))["homeassistant"]
    theirs = json.loads(vt_hacs.read_text(encoding="utf-8"))["homeassistant"]
    as_tuple = lambda version: tuple(int(part) for part in version.split("."))  # noqa: E731
    assert as_tuple(theirs) <= as_tuple(ours)


def test_the_vendored_vt_is_the_one_the_plugin_needs_and_can_ask_a_plugin() -> None:
    """The tests stand on the oldest VT the plugin accepts, or a newer one; its API says that it can
    ask a plugin, the only thing the plugin itself looks at."""
    from custom_components.versatile_thermostat.vtherm_central_api import VersatileThermostatAPI
    from vtherm_api.vtherm_api import VThermAPI

    version = json.loads(VT_MANIFEST.read_text(encoding="utf-8"))["version"]
    assert AwesomeVersion(version) >= AwesomeVersion(VT_REQUIRED)
    method = "_get_central_boiler_runtime"
    assert getattr(VersatileThermostatAPI, method) is not getattr(VThermAPI, method)


async def test_vt_and_the_plugin_load_together(hass: HomeAssistant) -> None:
    integration = await async_get_integration(hass, "versatile_thermostat")
    assert integration.version is not None
    assert await async_setup_component(hass, "versatile_thermostat", {})
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert "versatile_thermostat" in hass.config.components
