"""How the plugin reaches VT's thermostats: the feature-manager registration, the links, the zone
set and the reading of a zone.

Written from plan-0.1 item E1 (§5, §6.4, §8.3), not from the code. Fakes from ``tests/vt_fakes.py``
stand for VT's API and its thermostats' runtimes; the registry, the config entries and the states
are Home Assistant's own, dressed as VT's would be. The plugin never creates VT's API, never
raises into VT, never writes; wrong or missing data is unknown, not a reading.
"""

from __future__ import annotations

import logging
import math
import sys
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta, timezone
from typing import Any
from unittest.mock import patch

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntries, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util.unit_system import METRIC_SYSTEM, US_CUSTOMARY_SYSTEM
from pytest_homeassistant.common import MockConfigEntry

from custom_components.vtherm_fine_grained_demand import zones as zones_module
from custom_components.vtherm_fine_grained_demand.const import DOMAIN
from custom_components.vtherm_fine_grained_demand.core.params import ReadingParams
from custom_components.vtherm_fine_grained_demand.core.reading import Problem, ZoneRaw, read
from custom_components.vtherm_fine_grained_demand.zones import (
    CENTRAL_MODE_KEY,
    CENTRAL_TYPE,
    COUNTED_KEY,
    LAST_SEEN_KEY,
    LINKS_KEY,
    MANAGER_NAME,
    NOTIFY_KEY,
    POWER_KEY,
    SAFETY_DELAY_KEY,
    SENSOR_KEY,
    TYPE_KEY,
    UNDERLYING_KEYS,
    UNIT_KEY,
    FactoryRegistration,
    Registration,
    VtZone,
    ZoneLink,
    climate_entity_id,
    links,
    read_zone,
    set_notify,
    stored_api,
    vt_zones,
)
from tests.vt_fakes import (
    ABSENT,
    API_KEY,
    VT_DOMAIN,
    BareApi,
    Counter,
    FakeApi,
    FakeRuntime,
    FakeUnderlying,
    FakeValve,
    add_vt_entry,
    climate_entity,
    loop_errors,
    reset_vtherm_api_class,
    set_state,
    store_api,
    vt_loaded,
    vtherm_api_hass,
)

NOW = datetime(2026, 12, 18, 12, 0, 0, tzinfo=UTC)
SENSOR = "sensor.test_temp_1"
LAST_SEEN = "sensor.test_last_seen_1"
HEATER = "switch.test_heater_1"
CLIMATE = "climate.test_zone_1"
WARNING_TEXT = "Could not register"


@pytest.fixture(autouse=True)
def _fresh_vt_api_class() -> Any:
    """No test sees another's Home Assistant through VT's class-level ``_hass``."""
    reset_vtherm_api_class()
    yield
    reset_vtherm_api_class()


# --- helpers -------------------------------------------------------------------------------------


def infos(**extra: Any) -> dict[str, Any]:
    """A thermostat's merged settings: a temperature sensor and one switch underlying."""
    base: dict[str, Any] = {
        "temperature_sensor_entity_id": SENSOR,
        "underlying_entity_ids": [HEATER],
    }
    base.update(extra)
    return base


def zone(hass: HomeAssistant, **values: Any) -> tuple[ZoneLink, FakeRuntime]:
    values.setdefault("entry_infos", infos())
    runtime = FakeRuntime(hass, **values)
    return ZoneLink(hass, runtime), runtime


def dress(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    *,
    age: float = 90.0,
    sensor: str | None = "19.5",
    heater: str | None = "off",
    attributes: dict[str, Any] | None = None,
    climate: bool = True,
) -> datetime:
    """The states VT's entities would have: the temperature sensor reported ``age`` seconds before
    the returned "now", the heater known, the climate ready. The clock is left at "now"."""
    freezer.move_to(NOW)
    if sensor is not None:
        set_state(hass, SENSOR, sensor)
    if heater is not None:
        set_state(hass, HEATER, heater)
    if climate:
        shown = {"is_ready": True, "preset_mode": "none"} if attributes is None else attributes
        set_state(hass, CLIMATE, "heat", **shown)
    freezer.move_to(NOW + timedelta(seconds=age))
    return NOW + timedelta(seconds=age)


class Mode:
    """VT's mode object: compared by its string form."""

    def __init__(self, value: str) -> None:
        self._value = value

    def __str__(self) -> str:
        return self._value


async def registered_factory(hass: HomeAssistant, api: FakeApi | None = None) -> Any:
    """Register the plugin's factory with a fake VT API and return the factory VT would hold."""
    api = api or FakeApi()
    store_api(hass, api)
    registration = FactoryRegistration(hass)
    assert registration.check() is True
    assert registration.state is Registration.REGISTERED
    return api.registered[0]


# --- the names are the plan's and VT's -----------------------------------------------------------


def test_the_keys_are_vts_config_keys_and_the_plugins_names() -> None:
    assert MANAGER_NAME == DOMAIN
    assert COUNTED_KEY == "used_by_controls_central_boiler"
    assert CENTRAL_MODE_KEY == "use_central_mode"
    assert TYPE_KEY == "thermostat_type"
    assert CENTRAL_TYPE == "thermostat_central_config"
    assert SENSOR_KEY == "temperature_sensor_entity_id"
    assert LAST_SEEN_KEY == "last_seen_temperature_sensor_entity_id"
    assert UNDERLYING_KEYS == ("underlying_entity_ids", "opening_degree_entity_ids")
    assert SAFETY_DELAY_KEY == "safety_delay_min"
    assert POWER_KEY == "device_power"
    assert UNIT_KEY == "power_unit"
    assert {s.value for s in Registration} == {"waiting", "registered", "unsupported"}


# --- never create VT's API -----------------------------------------------------------------------


async def test_with_vt_not_loaded_the_registration_waits_and_creates_nothing(
    hass: HomeAssistant,
) -> None:
    assert VT_DOMAIN not in hass.data
    registration = FactoryRegistration(hass)
    assert registration.check() is False
    assert registration.state is Registration.WAITING
    assert VT_DOMAIN not in hass.data
    assert vtherm_api_hass() is None


async def test_with_vt_loaded_but_no_stored_api_the_registration_waits_and_creates_nothing(
    hass: HomeAssistant,
) -> None:
    vt_loaded(hass)
    assert VT_DOMAIN not in hass.data
    registration = FactoryRegistration(hass)
    assert registration.check() is False
    assert registration.state is Registration.WAITING
    assert VT_DOMAIN not in hass.data
    assert vtherm_api_hass() is None


async def test_a_vt_domain_without_an_api_is_left_as_it_is(hass: HomeAssistant) -> None:
    """VT's domain data exists but holds no API: the plugin adds nothing to it."""
    vt_loaded(hass)
    hass.data[VT_DOMAIN] = {}
    registration = FactoryRegistration(hass)
    assert registration.check() is False
    assert registration.state is Registration.WAITING
    assert hass.data[VT_DOMAIN] == {}
    assert stored_api(hass) is None
    assert hass.data[VT_DOMAIN] == {}


@pytest.mark.parametrize("value", [None, [], "api", 5, {"vtherm_api": None}], ids=repr)
async def test_wrong_domain_data_makes_the_registration_wait_without_a_crash(
    hass: HomeAssistant, value: Any
) -> None:
    """Negative: whatever is under VT's domain, a registration that cannot find an API waits."""
    vt_loaded(hass)
    hass.data[VT_DOMAIN] = value
    registration = FactoryRegistration(hass)
    assert registration.check() is False
    assert registration.state is Registration.WAITING
    assert stored_api(hass) is None


async def test_a_stored_api_with_vt_not_loaded_is_not_registered_with(hass: HomeAssistant) -> None:
    api = FakeApi()
    hass.data[VT_DOMAIN] = {API_KEY: api}
    registration = FactoryRegistration(hass)
    assert registration.check() is False
    assert registration.state is Registration.WAITING
    assert api.registered == []


async def test_the_stored_api_is_read_never_created(hass: HomeAssistant) -> None:
    assert stored_api(hass) is None
    assert VT_DOMAIN not in hass.data
    api = FakeApi()
    hass.data[VT_DOMAIN] = {API_KEY: api}
    assert stored_api(hass) is api


async def test_reading_the_zones_never_adds_vts_domain_to_the_data(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    assert VT_DOMAIN not in hass.data
    stored_api(hass)
    vt_zones(hass)
    links(hass)
    climate_entity_id(hass, "z1")
    read_zone(hass, None, NOW)
    link, _runtime = zone(hass)
    read_zone(hass, link, NOW)
    assert VT_DOMAIN not in hass.data
    assert vtherm_api_hass() is None


# --- registration -------------------------------------------------------------------------------


async def test_a_stored_api_gets_the_factory_once(hass: HomeAssistant) -> None:
    api = FakeApi()
    store_api(hass, api)
    registration = FactoryRegistration(hass)
    assert registration.check() is True
    assert registration.state is Registration.REGISTERED
    assert len(api.registered) == 1
    factory = api.registered[0]
    assert factory.name == MANAGER_NAME
    assert registration.check() is True
    assert registration.check() is True
    assert len(api.registered) == 1


async def test_a_new_api_object_is_registered_with(hass: HomeAssistant) -> None:
    """VT stored a new API (it reloaded): the factory goes to it; the old one is not asked again."""
    first, second = FakeApi(), FakeApi()
    store_api(hass, first)
    registration = FactoryRegistration(hass)
    assert registration.check() is True
    hass.data[VT_DOMAIN][API_KEY] = second
    assert registration.check() is True
    assert registration.state is Registration.REGISTERED
    assert len(first.registered) == 1
    assert len(second.registered) == 1
    assert registration.check() is True
    assert len(second.registered) == 1


@pytest.mark.parametrize(
    "api", [BareApi(), object(), "text", 5], ids=["bare", "object", "str", "int"]
)
async def test_an_api_without_register_feature_manager_is_unsupported(
    hass: HomeAssistant, api: Any
) -> None:
    """Negative: an older VT: the zones cannot be read, said once, no crash."""
    store_api(hass, api)
    registration = FactoryRegistration(hass)
    assert registration.check() is False
    assert registration.state is Registration.UNSUPPORTED


async def test_an_api_whose_register_is_not_callable_is_unsupported(hass: HomeAssistant) -> None:
    api = BareApi()
    api.register_feature_manager = 5  # type: ignore[attr-defined]
    store_api(hass, api)
    registration = FactoryRegistration(hass)
    assert registration.check() is False
    assert registration.state is Registration.UNSUPPORTED


async def test_an_api_that_raises_is_unsupported_warned_once_and_not_asked_again(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    api = FakeApi(fail_register=RuntimeError("refused"))
    store_api(hass, api)
    registration = FactoryRegistration(hass)
    caplog.set_level(logging.DEBUG)
    assert registration.check() is False
    assert registration.state is Registration.UNSUPPORTED
    assert registration.check() is False
    assert registration.check() is False
    assert len(api.registered) == 1
    warnings = [
        r for r in caplog.records if r.levelno == logging.WARNING and WARNING_TEXT in r.getMessage()
    ]
    assert len(warnings) == 1


async def test_after_a_refusal_a_new_api_is_tried(hass: HomeAssistant) -> None:
    refusing, good = FakeApi(fail_register=RuntimeError("refused")), FakeApi()
    store_api(hass, refusing)
    registration = FactoryRegistration(hass)
    assert registration.check() is False
    hass.data[VT_DOMAIN][API_KEY] = good
    assert registration.check() is True
    assert registration.state is Registration.REGISTERED
    assert len(refusing.registered) == 1
    assert len(good.registered) == 1


async def test_a_second_refusing_api_does_not_warn_again(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    # plan §6.4: WARNING the first time, DEBUG after (across the APIs of one registration).
    first = FakeApi(fail_register=RuntimeError("refused"))
    second = FakeApi(fail_register=RuntimeError("refused again"))
    store_api(hass, first)
    registration = FactoryRegistration(hass)
    caplog.set_level(logging.DEBUG)
    registration.check()
    hass.data[VT_DOMAIN][API_KEY] = second
    registration.check()
    warnings = [
        r for r in caplog.records if r.levelno == logging.WARNING and WARNING_TEXT in r.getMessage()
    ]
    assert len(warnings) == 1
    assert len(second.registered) == 1


async def test_stop_unregisters_on_the_api_it_registered_with(hass: HomeAssistant) -> None:
    first, newer = FakeApi(), FakeApi()
    store_api(hass, first)
    registration = FactoryRegistration(hass)
    registration.check()
    hass.data[VT_DOMAIN][API_KEY] = newer
    registration.stop()
    assert first.unregistered == [MANAGER_NAME]
    assert newer.unregistered == []


async def test_stop_twice_is_no_error(hass: HomeAssistant) -> None:
    api = FakeApi()
    store_api(hass, api)
    registration = FactoryRegistration(hass)
    registration.check()
    registration.stop()
    registration.stop()
    assert api.unregistered[0] == MANAGER_NAME


async def test_stop_without_a_registration_does_nothing(hass: HomeAssistant) -> None:
    api = FakeApi()
    store_api(hass, api)
    registration = FactoryRegistration(hass)
    registration.stop()
    assert api.unregistered == []
    assert api.registered == []


async def test_stop_never_raises_when_the_api_does(hass: HomeAssistant) -> None:
    api = FakeApi(fail_unregister=RuntimeError("gone"))
    store_api(hass, api)
    registration = FactoryRegistration(hass)
    registration.check()
    registration.stop()
    assert api.unregistered == [MANAGER_NAME]


async def test_check_never_raises_on_a_hostile_api(hass: HomeAssistant) -> None:
    class Hostile:
        def __getattr__(self, name: str) -> Any:
            raise RuntimeError("no attributes")

    store_api(hass, Hostile())
    registration = FactoryRegistration(hass)
    assert registration.check() is False
    assert registration.state in (Registration.UNSUPPORTED, Registration.WAITING)


async def test_registering_again_after_stop_works_on_a_new_registration(
    hass: HomeAssistant,
) -> None:
    """The plugin's reload: a fresh registration registers again on the same API."""
    api = FakeApi()
    store_api(hass, api)
    first = FactoryRegistration(hass)
    first.check()
    first.stop()
    second = FactoryRegistration(hass)
    assert second.check() is True
    assert len(api.registered) == 2


# --- links --------------------------------------------------------------------------------------


async def test_creating_a_link_stores_it_by_the_unique_id_and_notifies_on_the_next_turn(
    hass: HomeAssistant,
) -> None:
    factory = await registered_factory(hass)
    notify = Counter()
    set_notify(hass, notify)
    runtime = FakeRuntime(hass, unique_id="z1")
    link = factory.create(runtime)
    assert isinstance(link, ZoneLink)
    assert links(hass)["z1"] is link
    assert link.unique_id == "z1"
    assert link.runtime is runtime
    assert notify.calls == 0
    await hass.async_block_till_done()
    assert notify.calls == 1


async def test_the_factory_supports_every_thermostat(hass: HomeAssistant) -> None:
    factory = await registered_factory(hass)
    assert factory.supports(FakeRuntime(hass)) is True
    assert factory.supports(object()) is True
    assert factory.supports(None) is True
    assert factory.name == MANAGER_NAME


async def test_a_second_link_for_the_same_id_replaces_the_first(hass: HomeAssistant) -> None:
    factory = await registered_factory(hass)
    old = factory.create(FakeRuntime(hass, unique_id="z1"))
    new = factory.create(FakeRuntime(hass, unique_id="z1"))
    assert old is not new
    assert links(hass)["z1"] is new
    assert len(links(hass)) == 1


async def test_stopping_the_old_link_leaves_the_new_one(hass: HomeAssistant) -> None:
    factory = await registered_factory(hass)
    old = factory.create(FakeRuntime(hass, unique_id="z1"))
    new = factory.create(FakeRuntime(hass, unique_id="z1"))
    assert old.stop_listening() is None
    assert links(hass)["z1"] is new
    assert new.stop_listening() is None
    assert "z1" not in links(hass)


async def test_stopping_a_link_notifies_on_the_next_turn(hass: HomeAssistant) -> None:
    factory = await registered_factory(hass)
    link = factory.create(FakeRuntime(hass, unique_id="z1"))
    await hass.async_block_till_done()
    notify = Counter()
    set_notify(hass, notify)
    link.stop_listening()
    assert notify.calls == 0
    await hass.async_block_till_done()
    assert notify.calls == 1


async def test_refreshing_returns_false_and_notifies_on_the_next_turn(hass: HomeAssistant) -> None:
    """VT's cycle end: "no change" to VT, an evaluation asked for later — never inside VT's call."""
    link = ZoneLink(hass, FakeRuntime(hass))
    notify = Counter()
    set_notify(hass, notify)
    assert await link.refresh_state() is False
    assert notify.calls == 0
    await hass.async_block_till_done()
    assert notify.calls == 1
    assert await link.refresh_state() is False
    assert await link.refresh_state() is False
    await hass.async_block_till_done()
    assert notify.calls >= 2


async def test_with_no_notify_set_every_method_still_returns_its_default(
    hass: HomeAssistant,
) -> None:
    factory = await registered_factory(hass)
    assert NOTIFY_KEY not in hass.data
    link = factory.create(FakeRuntime(hass, unique_id="z1"))
    assert await link.refresh_state() is False
    assert link.stop_listening() is None
    await hass.async_block_till_done()


async def test_a_notify_that_raises_never_breaks_a_manager_call(hass: HomeAssistant) -> None:
    def broken() -> None:
        raise RuntimeError("notify broken")

    factory = await registered_factory(hass)
    set_notify(hass, broken)
    with loop_errors(hass):
        link = factory.create(FakeRuntime(hass, unique_id="z1"))
        assert isinstance(link, ZoneLink)
        assert await link.refresh_state() is False
        assert link.stop_listening() is None
        await hass.async_block_till_done()


async def test_the_other_manager_methods_return_their_defaults(hass: HomeAssistant) -> None:
    link = ZoneLink(hass, FakeRuntime(hass))
    assert link.post_init({"anything": 1}) is None
    assert link.post_init(None) is None  # type: ignore[arg-type]
    assert link.restore_state("garbage") is None
    assert link.restore_state(None) is None
    assert link.add_listener(lambda: None) is None
    assert link.add_listener(5) is None  # type: ignore[arg-type]
    assert await link.start_listening() is None
    assert await link.start_listening(force=True) is None
    assert link.is_configured is False
    assert link.is_detected is False
    assert link.name == MANAGER_NAME
    assert link.hass is hass


async def test_a_link_with_a_unique_id_that_raises_is_returned_unregistered(
    hass: HomeAssistant,
) -> None:
    factory = await registered_factory(hass)
    runtime = FakeRuntime(hass, unique_id=RuntimeError("no id"))
    link = factory.create(runtime)
    assert isinstance(link, ZoneLink)
    assert link.unique_id is None
    assert len(links(hass)) == 0
    assert link.stop_listening() is None
    assert await link.refresh_state() is False


@pytest.mark.parametrize(
    "unique_id",
    [5, None, 1.5, ["z1"], b"z1", pytest.param(object(), id="object")],
    ids=repr,
)
async def test_a_link_with_a_unique_id_that_is_not_a_text_is_not_registered(
    hass: HomeAssistant, unique_id: Any
) -> None:
    """Negative: a wrong-typed id never becomes a key in the registry of links."""
    factory = await registered_factory(hass)
    link = factory.create(FakeRuntime(hass, unique_id=unique_id))
    assert isinstance(link, ZoneLink)
    assert link.unique_id is None
    assert len(links(hass)) == 0


async def test_a_thermostat_that_is_not_a_runtime_still_gets_a_link(hass: HomeAssistant) -> None:
    factory = await registered_factory(hass)
    link = factory.create(object())
    assert isinstance(link, ZoneLink)
    assert len(links(hass)) == 0
    assert link.unique_id is None


async def test_the_links_view_is_read_only_and_survives_a_new_registration(
    hass: HomeAssistant,
) -> None:
    factory = await registered_factory(hass)
    link = factory.create(FakeRuntime(hass, unique_id="z1"))
    view = links(hass)
    assert isinstance(view, Mapping)
    with pytest.raises(TypeError):
        view["z2"] = link  # type: ignore[index]
    assert "z2" not in links(hass)
    assert LINKS_KEY in hass.data
    # the plugin's reload: a new registration, the links stay (VT keeps the manager objects)
    FactoryRegistration(hass).check()
    assert links(hass)["z1"] is link


async def test_without_links_the_view_is_empty(hass: HomeAssistant) -> None:
    assert len(links(hass)) == 0


async def test_the_notify_is_set_and_cleared(hass: HomeAssistant) -> None:
    notify = Counter()
    set_notify(hass, notify)
    assert hass.data[NOTIFY_KEY] is notify
    set_notify(hass, None)
    assert hass.data.get(NOTIFY_KEY) is None
    set_notify(hass, None)


async def test_a_cleared_notify_is_not_called(hass: HomeAssistant) -> None:
    factory = await registered_factory(hass)
    notify = Counter()
    set_notify(hass, notify)
    set_notify(hass, None)
    factory.create(FakeRuntime(hass, unique_id="z1"))
    await hass.async_block_till_done()
    assert notify.calls == 0


async def test_climate_entity_id_is_found_in_the_registry(hass: HomeAssistant) -> None:
    add_vt_entry(hass, "z1")
    assert climate_entity_id(hass, "z1") == climate_entity("z1")
    assert climate_entity_id(hass, "nothing") is None
    assert climate_entity_id(hass, "") is None


async def test_a_climate_of_another_platform_is_not_vts(hass: HomeAssistant) -> None:
    er.async_get(hass).async_get_or_create(
        "climate", "other_platform", "z9", suggested_object_id="test_other"
    )
    assert climate_entity_id(hass, "z9") is None


# --- the zone set -------------------------------------------------------------------------------


def counted_by_id(hass: HomeAssistant) -> dict[str, bool]:
    return {z.unique_id: z.counted for z in vt_zones(hass)}


async def test_without_entries_there_are_no_zones(hass: HomeAssistant) -> None:
    assert vt_zones(hass) == ()


@pytest.mark.parametrize(
    ("flag", "counted"),
    [
        (True, True),
        (False, False),
        (None, False),
        (..., False),
        ("true", False),
        ("True", False),
        (1, False),
        (1.0, False),
        ([True], False),
        ({}, False),
    ],
    ids=repr,
)
async def test_only_a_true_flag_counts(hass: HomeAssistant, flag: Any, counted: bool) -> None:
    """Negative: text, 1 and a list are not VT's flag: the zone is "other", never counted."""
    add_vt_entry(hass, "z1", counted=flag)
    zones = vt_zones(hass)
    assert [z.unique_id for z in zones] == ["z1"]
    assert zones[0].counted is counted


async def test_a_zone_carries_its_entry_id_and_title(hass: HomeAssistant) -> None:
    add_vt_entry(hass, "z1", title="Zone one")
    (found,) = vt_zones(hass)
    assert isinstance(found, VtZone)
    assert found.unique_id == "z1"
    assert found.title == "Zone one"
    assert found.counted is True
    assert found.obeys_central_mode is True


async def test_the_central_configuration_is_not_a_zone(hass: HomeAssistant) -> None:
    add_vt_entry(hass, "central", counted=True, central=True, climate=None)
    add_vt_entry(hass, "z1", counted=True)
    assert counted_by_id(hass) == {"z1": True}


async def test_an_entry_without_a_thermostat_type_is_not_the_central_one(
    hass: HomeAssistant,
) -> None:
    add_vt_entry(hass, "z1", counted=True)
    add_vt_entry(hass, "z2", counted=True, data={"thermostat_type": "thermostat_over_switch"})
    add_vt_entry(hass, "z3", counted=True, data={"thermostat_type": None})
    assert counted_by_id(hass) == {"z1": True, "z2": True, "z3": True}


async def test_the_central_type_with_another_flag_is_still_skipped(hass: HomeAssistant) -> None:
    add_vt_entry(hass, "central", counted=False, central=True, climate=None)
    assert vt_zones(hass) == ()


async def test_entries_of_other_integrations_are_not_zones(hass: HomeAssistant) -> None:
    MockConfigEntry(
        domain=DOMAIN, entry_id="own", data={"used_by_controls_central_boiler": True}
    ).add_to_hass(hass)
    MockConfigEntry(
        domain="other_integration", entry_id="alien", data={"used_by_controls_central_boiler": True}
    ).add_to_hass(hass)
    add_vt_entry(hass, "z1")
    assert counted_by_id(hass) == {"z1": True}


async def test_a_disabled_entry_is_listed_but_not_counted(hass: HomeAssistant) -> None:
    add_vt_entry(hass, "z1", counted=True, disabled=True)
    add_vt_entry(hass, "z2", counted=True)
    assert counted_by_id(hass) == {"z1": False, "z2": True}


async def test_a_zone_whose_climate_is_disabled_is_not_counted(hass: HomeAssistant) -> None:
    add_vt_entry(hass, "z1", counted=True, climate="disabled")
    add_vt_entry(hass, "z2", counted=True, climate="enabled")
    assert counted_by_id(hass) == {"z1": False, "z2": True}


async def test_a_climate_not_in_the_registry_yet_is_not_disabled(hass: HomeAssistant) -> None:
    add_vt_entry(hass, "z1", counted=True, climate=None)
    assert counted_by_id(hass) == {"z1": True}


@pytest.mark.parametrize(
    "state",
    [
        ConfigEntryState.SETUP_ERROR,
        ConfigEntryState.NOT_LOADED,
        ConfigEntryState.SETUP_RETRY,
        ConfigEntryState.MIGRATION_ERROR,
    ],
)
async def test_an_entry_that_is_not_loaded_is_counted_and_unlinked(
    hass: HomeAssistant, state: ConfigEntryState
) -> None:
    """A failed or not-yet loaded entry stays a zone: no link, so the zone is unreadable."""
    add_vt_entry(hass, "z1", counted=True, state=state)
    assert counted_by_id(hass) == {"z1": True}
    assert "z1" not in links(hass)
    raw = read_zone(hass, links(hass).get("z1"), NOW)
    assert raw.linked is False
    assert read(raw, ReadingParams()).problem is Problem.UNLINKED


@pytest.mark.parametrize(
    ("value", "obeys"),
    [(False, False), (True, True), (None, True), (..., True)],
    ids=repr,
)
async def test_use_central_mode_false_is_the_only_way_to_ignore_it(
    hass: HomeAssistant, value: Any, obeys: bool
) -> None:
    data = {} if value is ... else {"use_central_mode": value}
    add_vt_entry(hass, "z1", counted=True, data=data)
    (found,) = vt_zones(hass)
    assert found.obeys_central_mode is obeys


async def test_the_zones_are_sorted_by_unique_id(hass: HomeAssistant) -> None:
    for entry_id in ("c3", "a1", "b2", "a0"):
        add_vt_entry(hass, entry_id)
    assert [z.unique_id for z in vt_zones(hass)] == ["a0", "a1", "b2", "c3"]


async def test_the_zone_set_is_a_tuple_of_vt_zones(hass: HomeAssistant) -> None:
    add_vt_entry(hass, "z1")
    found = vt_zones(hass)
    assert isinstance(found, tuple)
    assert all(isinstance(z, VtZone) for z in found)


async def test_the_zone_set_is_read_without_vt_being_set_up(hass: HomeAssistant) -> None:
    add_vt_entry(hass, "z1")
    assert VT_DOMAIN not in hass.config.components
    assert counted_by_id(hass) == {"z1": True}
    assert VT_DOMAIN not in hass.data


# --- read_zone: the plain fields ------------------------------------------------------------------


def assert_baseline(raw: ZoneRaw) -> None:
    assert raw.linked is True
    assert raw.read_error is False
    assert raw.ready is True
    assert raw.mode == "heat"
    assert raw.requested_mode == "heat"
    assert raw.off_reason is None
    assert raw.safety_state is None
    assert raw.preset == "none"
    assert raw.has_prop is True
    assert raw.on_percent == 0.4
    assert raw.current_c == 19.5
    assert raw.target_c == 21.0
    assert raw.temperature_age_s == 90.0
    assert raw.sensor_unavailable is False
    assert raw.cycle_min == 10
    assert raw.device_active is False
    assert raw.underlyings_unknown is False
    assert raw.device_power is None
    assert raw.power_unit is None
    assert raw.safety_delay_min is None


async def test_no_link_is_a_raw_that_is_not_linked(hass: HomeAssistant) -> None:
    assert read_zone(hass, None, NOW) == ZoneRaw()
    assert read_zone(hass, None, NOW).linked is False


async def test_a_linked_zone_is_read_field_by_field(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, _runtime = zone(hass)
    now = dress(hass, freezer)
    assert_baseline(read_zone(hass, link, now))


async def test_the_settings_come_from_the_entry_infos(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, _runtime = zone(
        hass, entry_infos=infos(device_power=1.5, power_unit="kW", safety_delay_min=45)
    )
    now = dress(hass, freezer)
    raw = read_zone(hass, link, now)
    assert raw.device_power == 1.5
    assert raw.power_unit == "kW"
    assert raw.safety_delay_min == 45


async def test_wrong_settings_are_passed_on_as_they_are(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """The reading judges them (``power_of``, ``stale_limit``); the zone's reader does not."""
    link, _runtime = zone(
        hass, entry_infos=infos(device_power="1500", power_unit=3, safety_delay_min="soon")
    )
    now = dress(hass, freezer)
    raw = read_zone(hass, link, now)
    assert raw.device_power == "1500"
    assert raw.power_unit == 3
    assert raw.safety_delay_min == "soon"


async def test_the_modes_are_their_string_form(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, _runtime = zone(
        hass,
        vtherm_hvac_mode=Mode("off"),
        requested_hvac_mode=Mode("heat"),
        hvac_off_reason="hvac_off_window_detection",
    )
    now = dress(hass, freezer)
    raw = read_zone(hass, link, now)
    assert raw.mode == "off"
    assert raw.requested_mode == "heat"
    assert raw.off_reason == "hvac_off_window_detection"


async def test_a_missing_mode_is_none_not_the_text_none(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, _runtime = zone(hass, vtherm_hvac_mode=None, requested_hvac_mode=None)
    now = dress(hass, freezer)
    raw = read_zone(hass, link, now)
    assert raw.mode is None
    assert raw.requested_mode is None
    assert raw.read_error is False


async def test_the_off_reason_the_demand_and_the_cycle_are_as_given(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, _runtime = zone(
        hass,
        hvac_off_reason=5,
        has_prop=False,
        on_percent=45,
        cycle_min="ten",
        is_device_active=True,
    )
    now = dress(hass, freezer)
    raw = read_zone(hass, link, now)
    assert raw.off_reason == 5
    assert raw.has_prop is False
    assert raw.on_percent == 45
    assert raw.cycle_min == "ten"
    assert raw.device_active is True


# --- read_zone: a property that raises ------------------------------------------------------------

RAISING = {
    "vtherm_hvac_mode": "mode",
    "requested_hvac_mode": "requested_mode",
    "hvac_off_reason": "off_reason",
    "has_prop": "has_prop",
    "on_percent": "on_percent",
    "current_temperature": "current_c",
    "target_temperature": "target_c",
    "cycle_min": "cycle_min",
}


@pytest.mark.parametrize("prop", RAISING)
async def test_a_property_that_raises_is_a_read_error_and_the_rest_is_still_read(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, prop: str
) -> None:
    link, runtime = zone(hass)
    now = dress(hass, freezer)
    baseline = read_zone(hass, link, now)
    setattr(runtime, prop, RuntimeError(f"{prop} broke"))
    raw = read_zone(hass, link, now)
    assert raw.linked is True
    assert raw.read_error is True
    assert getattr(raw, RAISING[prop]) is None
    for name in ZoneRaw.__dataclass_fields__:
        if name not in ("read_error", RAISING[prop]):
            assert getattr(raw, name) == getattr(baseline, name), name
    assert read(raw, ReadingParams()).problem is Problem.READ_ERROR


async def test_several_raising_properties_are_one_read_error(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, runtime = zone(hass)
    now = dress(hass, freezer)
    for prop in RAISING:
        setattr(runtime, prop, ValueError("broken"))
    raw = read_zone(hass, link, now)
    assert raw.read_error is True
    assert raw.linked is True
    assert raw.ready is True


async def test_a_device_state_that_raises_is_not_read_as_active(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, _runtime = zone(hass, is_device_active=RuntimeError("broken"))
    now = dress(hass, freezer)
    raw = read_zone(hass, link, now)
    assert raw.device_active is not True


async def test_an_entity_id_that_raises_is_not_ready_and_no_crash(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, _runtime = zone(hass, entity_id=RuntimeError("broken"))
    now = dress(hass, freezer)
    raw = read_zone(hass, link, now)
    assert raw.ready is not True
    assert raw.safety_state is None


@pytest.mark.parametrize("entity_id", [None, ""], ids=["none", "empty"])
async def test_a_linked_runtime_without_an_entity_id_yet_is_not_ready_not_a_read_error(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, entity_id: Any
) -> None:
    """VT's runtime before its entity is added has no entity id: that is "not ready" (the zone is
    NOT_READY, the gate waits), not a failure of reading (the decision's check on read errors)."""
    link, _runtime = zone(hass, entity_id=entity_id)
    now = dress(hass, freezer)
    raw = read_zone(hass, link, now)
    assert raw.linked is True
    assert raw.ready is None
    assert raw.read_error is False
    reading = read(raw, ReadingParams())
    assert reading.problem is Problem.NOT_READY


@pytest.mark.parametrize("entity_id", [5, 1.5, ["climate.x"], True], ids=repr)
async def test_an_entity_id_of_another_type_is_a_read_error(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, entity_id: Any
) -> None:
    link, _runtime = zone(hass, entity_id=entity_id)
    now = dress(hass, freezer)
    raw = read_zone(hass, link, now)
    assert raw.read_error is True
    assert raw.ready is None
    assert read(raw, ReadingParams()).problem is Problem.READ_ERROR


@pytest.mark.parametrize("infos_value", [None, 5, "text", [1, 2], RuntimeError("broken")], ids=repr)
async def test_unreadable_entry_infos_leave_the_settings_unknown(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, infos_value: Any
) -> None:
    """Negative: no dict where the settings are: those fields are None, no exception."""
    link, _runtime = zone(hass, entry_infos=infos_value)
    now = dress(hass, freezer)
    raw = read_zone(hass, link, now)
    assert raw.device_power is None
    assert raw.power_unit is None
    assert raw.safety_delay_min is None
    assert raw.sensor_unavailable is not False


# --- read_zone: Home Assistant's unit system ------------------------------------------------------


async def test_a_unit_system_that_cannot_be_read_makes_the_temperatures_unknown(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """Negative: without the unit the numbers cannot be told as °C: not guessed, a read error."""

    class BrokenUnits:
        @property
        def temperature_unit(self) -> str:
            raise RuntimeError("units broken")

    link, _runtime = zone(hass, current_temperature=68, target_temperature=70.0)
    now = dress(hass, freezer)
    hass.config.units = BrokenUnits()  # type: ignore[assignment]
    raw = read_zone(hass, link, now)
    assert raw.read_error is True
    assert raw.current_c is None
    assert raw.target_c is None
    assert read(raw, ReadingParams()).problem is Problem.READ_ERROR


async def test_temperatures_in_celsius_are_unchanged(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    hass.config.units = METRIC_SYSTEM
    link, _runtime = zone(hass, current_temperature=18.25, target_temperature=22.5)
    now = dress(hass, freezer)
    raw = read_zone(hass, link, now)
    assert raw.current_c == 18.25
    assert raw.target_c == 22.5


async def test_temperatures_in_fahrenheit_become_celsius(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    hass.config.units = US_CUSTOMARY_SYSTEM
    link, _runtime = zone(hass, current_temperature=68, target_temperature=70.0)
    now = dress(hass, freezer)
    raw = read_zone(hass, link, now)
    assert raw.current_c == pytest.approx(20.0)
    assert raw.target_c == pytest.approx(21.1111, abs=1e-3)


@pytest.mark.parametrize("value", [True, False, "68", None, [68], {"t": 68}], ids=repr)
async def test_a_temperature_that_is_not_a_number_is_passed_through_unconverted(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, value: Any
) -> None:
    """Negative: a bool, text or nothing is never made a number by the conversion."""
    hass.config.units = US_CUSTOMARY_SYSTEM
    link, _runtime = zone(hass, current_temperature=value, target_temperature=value)
    now = dress(hass, freezer)
    raw = read_zone(hass, link, now)
    assert raw.current_c == value
    assert type(raw.current_c) is type(value)
    assert raw.target_c == value
    assert raw.read_error is False


async def test_a_nan_temperature_stays_nan_for_the_core_to_reject(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    hass.config.units = US_CUSTOMARY_SYSTEM
    link, _runtime = zone(hass, current_temperature=math.nan, target_temperature=math.inf)
    now = dress(hass, freezer)
    raw = read_zone(hass, link, now)
    assert isinstance(raw.current_c, float)
    assert not math.isfinite(raw.current_c)
    assert isinstance(raw.target_c, float)
    assert not math.isfinite(raw.target_c)
    assert raw.read_error is False


# --- read_zone: the age of the temperature --------------------------------------------------------


async def test_the_age_is_since_the_sensors_last_report(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, _runtime = zone(hass)
    now = dress(hass, freezer, age=90.0)
    raw = read_zone(hass, link, now)
    assert raw.temperature_age_s == pytest.approx(90.0)
    assert raw.sensor_unavailable is False


async def test_a_sensor_that_repeats_its_value_moves_only_its_last_report(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """Home Assistant moves ``last_reported`` alone when a sensor repeats state and attributes."""
    link, _runtime = zone(hass)
    dress(hass, freezer, age=80.0)
    set_state(hass, SENSOR, "19.5")
    now = NOW + timedelta(seconds=90)
    freezer.move_to(now)
    raw = read_zone(hass, link, now)
    assert raw.temperature_age_s == pytest.approx(10.0)


async def test_a_sensor_that_changed_is_aged_from_its_change(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, _runtime = zone(hass)
    dress(hass, freezer, age=80.0)
    set_state(hass, SENSOR, "19.7")
    now = NOW + timedelta(seconds=95)
    freezer.move_to(now)
    raw = read_zone(hass, link, now)
    assert raw.temperature_age_s == pytest.approx(15.0)


@pytest.mark.parametrize("state", ["unknown", "unavailable"])
async def test_an_unknown_or_unavailable_sensor_is_marked_and_has_no_age(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, state: str
) -> None:
    link, runtime = zone(hass)
    runtime.last_temperature_measure = NOW - timedelta(seconds=5)
    now = dress(hass, freezer, sensor=state)
    raw = read_zone(hass, link, now)
    assert raw.sensor_unavailable is True
    assert raw.temperature_age_s is None


async def test_a_sensor_with_a_text_state_is_present_and_aged(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, _runtime = zone(hass)
    now = dress(hass, freezer, sensor="abc", age=30.0)
    raw = read_zone(hass, link, now)
    assert raw.sensor_unavailable is False
    assert raw.temperature_age_s == pytest.approx(30.0)


async def test_a_missing_sensor_state_falls_back_to_vts_timestamp(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, runtime = zone(hass)
    now = dress(hass, freezer, sensor=None)
    runtime.last_temperature_measure = now - timedelta(seconds=90)
    raw = read_zone(hass, link, now)
    assert raw.sensor_unavailable is None
    assert raw.temperature_age_s == pytest.approx(90.0)


@pytest.mark.parametrize("sensor_key", [..., None, "", 5, ["sensor.x"], {"a": 1}], ids=repr)
async def test_no_sensor_entity_falls_back_to_vts_timestamp(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, sensor_key: Any
) -> None:
    entry_infos = {"underlying_entity_ids": [HEATER]}
    if sensor_key is not ...:
        entry_infos["temperature_sensor_entity_id"] = sensor_key
    link, runtime = zone(hass, entry_infos=entry_infos)
    now = dress(hass, freezer)
    runtime.last_temperature_measure = now - timedelta(seconds=90)
    raw = read_zone(hass, link, now)
    assert raw.sensor_unavailable is None
    assert raw.temperature_age_s == pytest.approx(90.0)


async def test_vts_timestamp_in_another_time_zone_is_the_same_instant(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, runtime = zone(hass)
    now = dress(hass, freezer, sensor=None)
    plus_two = timezone(timedelta(hours=2))
    runtime.last_temperature_measure = (now - timedelta(seconds=90)).astimezone(plus_two)
    assert read_zone(hass, link, now).temperature_age_s == pytest.approx(90.0)


async def test_a_vt_timestamp_in_the_future_is_a_negative_age(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, runtime = zone(hass)
    now = dress(hass, freezer, sensor=None)
    runtime.last_temperature_measure = now + timedelta(seconds=60)
    assert read_zone(hass, link, now).temperature_age_s == pytest.approx(-60.0)


@pytest.mark.parametrize(
    "measure",
    [
        datetime(2026, 12, 18, 11, 58, 30),  # naive
        "2026-12-18T11:58:30+00:00",
        1766059110.0,
        None,
        ABSENT,
        RuntimeError("broken"),
        True,
        [NOW],
    ],
    ids=repr,
)
async def test_a_vt_timestamp_that_is_not_an_aware_datetime_gives_no_age(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, measure: Any
) -> None:
    """Negative: naive, text, a number, nothing, absent, raising: no age — never a made-up one."""
    link, runtime = zone(hass)
    now = dress(hass, freezer, sensor=None)
    runtime.last_temperature_measure = measure
    raw = read_zone(hass, link, now)
    assert raw.temperature_age_s is None
    assert raw.sensor_unavailable is None
    assert raw.read_error is False


async def test_vts_timestamp_is_ignored_when_the_sensor_state_is_there(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """VT resets its own timestamp at a preset change: the sensor's report is the truth."""
    link, runtime = zone(hass)
    now = dress(hass, freezer, age=90.0)
    runtime.last_temperature_measure = now - timedelta(seconds=5)
    assert read_zone(hass, link, now).temperature_age_s == pytest.approx(90.0)


# --- read_zone: VT's "last seen" sensor (E1-25) --------------------------------------------------


def with_last_seen(hass: HomeAssistant, value: Any = LAST_SEEN) -> tuple[ZoneLink, FakeRuntime]:
    return zone(
        hass,
        entry_infos=infos(last_seen_temperature_sensor_entity_id=value),
    )


async def test_a_younger_last_seen_sensor_gives_its_age(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, _runtime = with_last_seen(hass)
    freezer.move_to(NOW)
    set_state(hass, SENSOR, "19.5")
    set_state(hass, HEATER, "off")
    set_state(hass, CLIMATE, "heat", is_ready=True, preset_mode="none")
    freezer.move_to(NOW + timedelta(hours=2) - timedelta(seconds=30))
    set_state(hass, LAST_SEEN, "seen")
    now = NOW + timedelta(hours=2)
    freezer.move_to(now)
    raw = read_zone(hass, link, now)
    assert raw.temperature_age_s == pytest.approx(30.0)
    assert raw.sensor_unavailable is False


async def test_an_older_last_seen_sensor_does_not_age_the_zone(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, _runtime = with_last_seen(hass)
    freezer.move_to(NOW - timedelta(hours=1))
    set_state(hass, LAST_SEEN, "yesterday")
    dress(hass, freezer, age=90.0)
    raw = read_zone(hass, link, NOW + timedelta(seconds=90))
    assert raw.temperature_age_s == pytest.approx(90.0)


@pytest.mark.parametrize("last_seen_state", ["unknown", "unavailable"])
async def test_an_unknown_last_seen_sensor_is_ignored(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, last_seen_state: str
) -> None:
    link, _runtime = with_last_seen(hass)
    now = dress(hass, freezer, age=7000.0)
    set_state(hass, LAST_SEEN, last_seen_state)
    assert read_zone(hass, link, now).temperature_age_s == pytest.approx(7000.0)


async def test_a_last_seen_sensor_without_a_state_is_ignored(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, _runtime = with_last_seen(hass)
    now = dress(hass, freezer, age=7000.0)
    assert read_zone(hass, link, now).temperature_age_s == pytest.approx(7000.0)


@pytest.mark.parametrize("value", [None, "", 5, ["sensor.x"], {"a": 1}, True], ids=repr)
async def test_a_last_seen_entity_that_is_not_a_text_is_ignored(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, value: Any
) -> None:
    """Negative: nothing, empty or wrong-typed: the temperature sensor alone decides."""
    link, _runtime = with_last_seen(hass, value)
    now = dress(hass, freezer, age=7000.0)
    set_state(hass, LAST_SEEN, "now")
    assert read_zone(hass, link, now).temperature_age_s == pytest.approx(7000.0)


async def test_an_unavailable_temperature_sensor_stays_stale_with_a_fresh_last_seen(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, _runtime = with_last_seen(hass)
    now = dress(hass, freezer, sensor="unavailable", age=7000.0)
    freezer.move_to(now)
    set_state(hass, LAST_SEEN, "seen")
    raw = read_zone(hass, link, now)
    assert raw.sensor_unavailable is True
    assert raw.temperature_age_s is None
    assert read(raw, ReadingParams()).problem is Problem.STALE


async def test_a_last_seen_sensor_alone_does_not_make_a_zone_without_a_sensor_fresh(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """With no age at all (no sensor state, no VT timestamp), a last-seen report gives none."""
    link, _runtime = with_last_seen(hass)
    now = dress(hass, freezer, sensor=None)
    set_state(hass, LAST_SEEN, "seen")
    raw = read_zone(hass, link, now)
    assert raw.temperature_age_s is None


async def test_the_last_seen_sensor_also_ages_a_vt_timestamp(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, runtime = with_last_seen(hass)
    now = dress(hass, freezer, sensor=None, age=0.0)
    runtime.last_temperature_measure = now - timedelta(hours=2)
    freezer.move_to(now - timedelta(seconds=30))
    set_state(hass, LAST_SEEN, "seen")
    freezer.move_to(now)
    assert read_zone(hass, link, now).temperature_age_s == pytest.approx(30.0)


# --- read_zone: the climate's published attributes ------------------------------------------------


@pytest.mark.parametrize(
    ("shown", "expected"),
    [
        ({"is_ready": True}, True),
        ({"is_ready": False}, False),
        ({}, None),
        ({"is_ready": "True"}, "True"),
        ({"is_ready": 1}, 1),
    ],
    ids=repr,
)
async def test_ready_is_the_climates_attribute_as_given(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, shown: dict[str, Any], expected: Any
) -> None:
    link, _runtime = zone(hass)
    now = dress(hass, freezer, attributes=shown)
    raw = read_zone(hass, link, now)
    assert raw.ready == expected
    assert type(raw.ready) is type(expected)


async def test_without_a_climate_state_nothing_of_it_is_known(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, _runtime = zone(hass)
    now = dress(hass, freezer, climate=False)
    raw = read_zone(hass, link, now)
    assert raw.ready is None
    assert raw.safety_state is None
    assert raw.preset is None
    assert raw.mode == "heat"


async def test_an_unavailable_climate_is_not_ready(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, _runtime = zone(hass)
    now = dress(hass, freezer, climate=False)
    set_state(hass, CLIMATE, "unavailable")
    raw = read_zone(hass, link, now)
    assert raw.ready is not True


async def test_the_safety_state_is_the_managers_state_when_a_dict(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, _runtime = zone(hass)
    now = dress(
        hass,
        freezer,
        attributes={"is_ready": True, "safety_manager": {"safety_state": "on"}},
    )
    assert read_zone(hass, link, now).safety_state == "on"


@pytest.mark.parametrize(
    "manager",
    [["safety_state", "on"], "on", 5, None, {}, {"other": "on"}, {"safety_state": None}],
    ids=repr,
)
async def test_a_safety_manager_that_is_not_a_dict_with_a_state_gives_none(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, manager: Any
) -> None:
    """Negative: a list or text where a dict is expected, a dict without the key: no safety state
    (VT publishes it only when safety is configured)."""
    link, _runtime = zone(hass)
    now = dress(hass, freezer, attributes={"is_ready": True, "safety_manager": manager})
    assert read_zone(hass, link, now).safety_state is None


async def test_a_missing_safety_manager_gives_none(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, _runtime = zone(hass)
    now = dress(hass, freezer, attributes={"is_ready": True})
    assert read_zone(hass, link, now).safety_state is None


@pytest.mark.parametrize("preset", ["eco", "safety", "none", 5, None, ""], ids=repr)
async def test_the_preset_is_the_attribute_as_given(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, preset: Any
) -> None:
    link, _runtime = zone(hass)
    now = dress(hass, freezer, attributes={"is_ready": True, "preset_mode": preset})
    raw = read_zone(hass, link, now)
    assert raw.preset == preset


async def test_a_missing_preset_is_none(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, _runtime = zone(hass)
    now = dress(hass, freezer, attributes={"is_ready": True})
    assert read_zone(hass, link, now).preset is None


# --- read_zone: the underlyings -------------------------------------------------------------------


async def test_every_underlying_known_is_not_unknown(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, _runtime = zone(hass)
    now = dress(hass, freezer)
    assert read_zone(hass, link, now).underlyings_unknown is False


@pytest.mark.parametrize("state", ["unavailable", "unknown", None], ids=repr)
async def test_an_underlying_entity_that_is_unknown_makes_them_unknown(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, state: str | None
) -> None:
    """Negative: unavailable, unknown or with no state at all: VT folds it into "not active"; the
    plugin says it does not know."""
    link, _runtime = zone(hass)
    now = dress(hass, freezer, heater=state)
    assert read_zone(hass, link, now).underlyings_unknown is True


@pytest.mark.parametrize("key", ["underlying_entity_ids", "opening_degree_entity_ids"])
async def test_both_lists_of_underlyings_are_read(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, key: str
) -> None:
    other = {"underlying_entity_ids": [HEATER]}
    other[key] = [HEATER, "number.test_valve_1"]
    link, _runtime = zone(hass, entry_infos=infos(**other))
    now = dress(hass, freezer)
    assert read_zone(hass, link, now).underlyings_unknown is True
    set_state(hass, "number.test_valve_1", "50")
    assert read_zone(hass, link, now).underlyings_unknown is False
    set_state(hass, "number.test_valve_1", "unavailable")
    assert read_zone(hass, link, now).underlyings_unknown is True


@pytest.mark.parametrize(
    "value", ["switch.test_missing", None, 5, {"a": "switch.test_missing"}, 1.5, True], ids=repr
)
async def test_underlyings_that_are_not_a_list_are_ignored(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, value: Any
) -> None:
    link, _runtime = zone(hass, entry_infos=infos(underlying_entity_ids=value))
    now = dress(hass, freezer)
    assert read_zone(hass, link, now).underlyings_unknown is False


async def test_underlying_items_that_are_not_texts_are_ignored(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, _runtime = zone(
        hass, entry_infos=infos(underlying_entity_ids=[5, None, ["x"], HEATER, {"a": 1}])
    )
    now = dress(hass, freezer)
    assert read_zone(hass, link, now).underlyings_unknown is False
    set_state(hass, HEATER, "unavailable")
    assert read_zone(hass, link, now).underlyings_unknown is True


async def test_a_valve_whose_opening_is_unknown_makes_them_unknown(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, runtime = zone(hass)
    now = dress(hass, freezer)
    runtime.valve_diagnostics = (FakeValve(is_active=True), FakeValve(is_active=False))
    assert read_zone(hass, link, now).underlyings_unknown is False
    runtime.valve_diagnostics = (FakeValve(is_active=True), FakeValve(is_active=None))
    assert read_zone(hass, link, now).underlyings_unknown is True


async def test_valve_diagnostics_that_raise_leave_the_underlyings_unknown_to_none(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, runtime = zone(hass, valve_diagnostics=RuntimeError("broken"))
    now = dress(hass, freezer)
    raw = read_zone(hass, link, now)
    assert raw.underlyings_unknown is None
    assert read(raw, ReadingParams()).given.opening is None
    runtime.valve_diagnostics = ()
    assert read_zone(hass, link, now).underlyings_unknown is False


async def test_an_underlying_not_available_or_not_initialized_makes_them_unknown(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, runtime = zone(hass)
    now = dress(hass, freezer)
    runtime.underlying_diagnostics = (FakeUnderlying(),)
    assert read_zone(hass, link, now).underlyings_unknown is False
    runtime.underlying_diagnostics = (FakeUnderlying(), FakeUnderlying(is_available=False))
    assert read_zone(hass, link, now).underlyings_unknown is True
    runtime.underlying_diagnostics = (FakeUnderlying(is_initialized=False),)
    assert read_zone(hass, link, now).underlyings_unknown is True


async def test_an_empty_underlying_diagnostic_is_nothing_unknown(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, runtime = zone(hass)
    now = dress(hass, freezer)
    runtime.underlying_diagnostics = ()
    assert read_zone(hass, link, now).underlyings_unknown is False


@pytest.mark.parametrize("value", [ABSENT, RuntimeError("broken"), None, 5, "text"], ids=repr)
async def test_an_underlying_diagnostic_that_is_absent_or_wrong_is_skipped(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, value: Any
) -> None:
    """Negative: an older VT without it, raising, or of a wrong type: that part is skipped — the
    entity states still count — and nothing is raised."""
    link, runtime = zone(hass)
    runtime.underlying_diagnostics = value
    now = dress(hass, freezer)
    raw = read_zone(hass, link, now)
    assert raw.underlyings_unknown is False
    assert raw.read_error is False
    set_state(hass, HEATER, "unavailable")
    assert read_zone(hass, link, now).underlyings_unknown is True


async def test_a_switch_in_a_custom_state_is_read_as_closed_and_known(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    # plan §6.4 / E1-23: pinned as VT folds it ("not active"); a rule for it comes later.
    link, _runtime = zone(hass, is_device_active=False)
    now = dress(hass, freezer, heater="standby")
    raw = read_zone(hass, link, now)
    assert raw.device_active is False
    assert raw.underlyings_unknown is False
    assert read(raw, ReadingParams()).given.opening is False


async def test_an_active_emitter_with_an_unknown_underlying_is_still_open(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, _runtime = zone(hass, is_device_active=True)
    now = dress(hass, freezer, heater="unavailable")
    raw = read_zone(hass, link, now)
    assert raw.underlyings_unknown is True
    assert read(raw, ReadingParams()).given.opening is True


# --- read_zone: the whole reading as the core's input ---------------------------------------------


async def test_a_well_formed_zone_reads_as_a_known_heating_zone(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, _runtime = zone(hass, entry_infos=infos(safety_delay_min=60))
    now = dress(hass, freezer)
    result = read(read_zone(hass, link, now), ReadingParams())
    assert result.problem is None
    assert result.given.heating_allowed is True
    assert result.given.window_open is False
    assert result.given.fresh is True
    assert result.given.demand == 0.4
    assert result.given.cycle_s == 600.0
    assert result.given.opening is False


async def test_a_zone_before_vt_is_ready_is_not_ready(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, _runtime = zone(hass)
    now = dress(hass, freezer, attributes={"is_ready": False})
    result = read(read_zone(hass, link, now), ReadingParams())
    assert result.problem is Problem.NOT_READY


async def test_a_zone_in_vts_safety_is_unknown(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, _runtime = zone(hass)
    now = dress(
        hass,
        freezer,
        attributes={"is_ready": True, "safety_manager": {"safety_state": "on"}},
    )
    result = read(read_zone(hass, link, now), ReadingParams())
    assert result.problem is Problem.SAFETY
    assert result.given.heating_allowed is None


async def test_a_zone_whose_sensor_went_silent_is_stale(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, _runtime = zone(hass, entry_infos=infos(safety_delay_min=60))
    now = dress(hass, freezer, age=3601.0)
    result = read(read_zone(hass, link, now), ReadingParams())
    assert result.problem is Problem.STALE
    now = dress(hass, freezer, age=3500.0)
    assert read(read_zone(hass, link, now), ReadingParams()).problem is None


# --- nothing is written ---------------------------------------------------------------------------


async def test_reading_writes_nothing(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    add_vt_entry(hass, "z1")
    link, _runtime = zone(hass, entry_infos=infos(last_seen_temperature_sensor_entity_id=LAST_SEEN))
    now = dress(hass, freezer)
    set_state(hass, LAST_SEEN, "seen")
    before = {s.entity_id: (s.state, dict(s.attributes)) for s in hass.states.async_all()}
    own = {LINKS_KEY, NOTIFY_KEY}
    data_before = set(hass.data) - own
    for _ in range(3):
        vt_zones(hass)
        read_zone(hass, link, now)
        read_zone(hass, None, now)
        links(hass)
        climate_entity_id(hass, "z1")
    await hass.async_block_till_done()
    assert {s.entity_id: (s.state, dict(s.attributes)) for s in hass.states.async_all()} == before
    assert set(hass.data) - own == data_before
    assert VT_DOMAIN not in hass.data


# --- what cannot be read: VT's entries, the registry, the components, the loop --------------------


async def test_entries_that_cannot_be_read_are_unreadable_not_an_empty_house(
    hass: HomeAssistant,
) -> None:
    """An empty answer would read as "VT has no counted zone": the caller must know it could not
    read (plan: ``ZonesUnreadable``)."""
    add_vt_entry(hass, "z1")
    assert issubclass(zones_module.ZonesUnreadable, Exception)
    with (
        patch.object(ConfigEntries, "async_entries", side_effect=RuntimeError("entries broken")),
        pytest.raises(zones_module.ZonesUnreadable),
    ):
        vt_zones(hass)
    assert counted_by_id(hass) == {"z1": True}  # the next read is as before


def _registry_failure(kind: str) -> Any:
    if kind == "registry":
        return patch.object(er, "async_get", side_effect=RuntimeError("no registry"))
    if kind == "lookup":
        return patch.object(
            er.EntityRegistry, "async_get_entity_id", side_effect=RuntimeError("lookup broken")
        )
    return patch.object(er.EntityRegistry, "async_get", side_effect=RuntimeError("entry broken"))


@pytest.mark.parametrize("kind", ["registry", "lookup", "entry"])
async def test_a_registry_that_cannot_be_read_leaves_the_zones_counted(
    hass: HomeAssistant, kind: str
) -> None:
    """Negative: a climate cannot be proven disabled: the zone stays counted (the gate then waits
    on it, as for any zone that cannot be read)."""
    add_vt_entry(hass, "z1")
    add_vt_entry(hass, "z2", climate="disabled")
    with _registry_failure(kind):
        assert counted_by_id(hass) == {"z1": True, "z2": True}


@pytest.mark.parametrize("kind", ["registry", "lookup"])
async def test_a_registry_that_cannot_be_read_finds_no_climate(
    hass: HomeAssistant, kind: str
) -> None:
    add_vt_entry(hass, "z1")
    with _registry_failure(kind):
        assert climate_entity_id(hass, "z1") is None


async def test_a_loop_that_cannot_schedule_never_breaks_a_manager_call(
    hass: HomeAssistant,
) -> None:
    factory = await registered_factory(hass)
    set_notify(hass, Counter())
    with patch.object(hass.loop, "call_soon", side_effect=RuntimeError("loop broken")):
        link = factory.create(FakeRuntime(hass, unique_id="z1"))
        assert isinstance(link, ZoneLink)
        assert await link.refresh_state() is False
        assert link.stop_listening() is None


async def test_a_links_registry_that_cannot_be_reached_still_gives_a_link(
    hass: HomeAssistant,
) -> None:
    factory = await registered_factory(hass)
    with patch.object(zones_module, "_links", side_effect=RuntimeError("registry broken")):
        link = factory.create(FakeRuntime(hass, unique_id="z1"))
        assert isinstance(link, ZoneLink)
        assert link.stop_listening() is None


class _RaisingComponents:
    def __contains__(self, item: object) -> bool:
        raise RuntimeError("components broken")


async def test_components_that_cannot_be_read_mean_vt_is_not_loaded(hass: HomeAssistant) -> None:
    store_api(hass, FakeApi())
    registration = FactoryRegistration(hass)
    original = hass.config.components
    hass.config.components = _RaisingComponents()  # type: ignore[assignment]
    try:
        assert registration.check() is False
    finally:
        hass.config.components = original
    assert registration.state is Registration.WAITING


class _BrokenData(dict[str, Any]):
    def get(self, key: str, default: Any = None) -> Any:
        raise RuntimeError("data broken")


async def test_vts_data_that_cannot_be_read_has_no_api(hass: HomeAssistant) -> None:
    hass.data[VT_DOMAIN] = _BrokenData()
    assert stored_api(hass) is None


async def test_a_check_that_fails_inside_is_waiting_and_never_raises(hass: HomeAssistant) -> None:
    registration = FactoryRegistration(hass)
    with patch.object(FactoryRegistration, "_check", side_effect=RuntimeError("check broken")):
        assert registration.check() is False
    assert registration.state is Registration.WAITING


async def test_an_api_that_cannot_unregister_is_left_alone_at_stop(hass: HomeAssistant) -> None:
    class RegisterOnly:
        def __init__(self) -> None:
            self.registered: list[Any] = []

        def register_feature_manager(self, factory: Any) -> None:
            self.registered.append(factory)

    api = RegisterOnly()
    store_api(hass, api)
    registration = FactoryRegistration(hass)
    assert registration.check() is True
    registration.stop()
    assert registration.state is Registration.WAITING
    assert len(api.registered) == 1


def test_vts_names_fall_back_to_their_known_values_without_the_library() -> None:
    with patch.dict(sys.modules, {"vtherm_api.const": None}):
        assert zones_module._vt_domain() == "versatile_thermostat"
        assert zones_module._api_name() == "vtherm_api"
    assert zones_module._vt_domain() == VT_DOMAIN
    assert zones_module._api_name() == API_KEY
