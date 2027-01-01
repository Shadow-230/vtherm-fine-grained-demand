"""How the plugin reaches VT's thermostats: the feature-manager registration, the links, the zone
set and the reading of a zone.

Written from plan-0.1 items E1 (§5, §6.4, §8.3) and G (§4.8, §7.2), not from the code. Fakes from
``tests/vt_fakes.py`` stand for VT's API and its thermostats' runtimes; the registry and the config
entries are Home Assistant's own, dressed as VT's would be. The plugin never creates VT's API, never
raises into VT, never writes; wrong or missing data is unknown, not a reading. A zone is read from
VT's API alone: the age of its temperature is VT's own clock, and no state of any entity (the
temperature sensor, the climate, the underlyings) is looked at.
"""

from __future__ import annotations

import logging
import math
from collections.abc import Mapping
from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone
from typing import Any
from unittest.mock import patch

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.components.climate import HVACAction
from homeassistant.config_entries import ConfigEntries, ConfigEntryState
from homeassistant.core import HomeAssistant, StateMachine
from homeassistant.helpers import entity_registry as er
from homeassistant.util.unit_system import METRIC_SYSTEM, US_CUSTOMARY_SYSTEM
from pytest_homeassistant.common import MockConfigEntry

from custom_components.vtherm_zone_boiler_demand import zones as zones_module
from custom_components.vtherm_zone_boiler_demand.const import DOMAIN
from custom_components.vtherm_zone_boiler_demand.core.params import NO_SAFETY_DELAY_S
from custom_components.vtherm_zone_boiler_demand.core.reading import Problem, ZoneRaw, read
from custom_components.vtherm_zone_boiler_demand.zones import (
    CENTRAL_TYPE,
    COUNTED_KEY,
    LINKS_KEY,
    MANAGER_NAME,
    NOTIFY_KEY,
    TYPE_KEY,
    FactoryRegistration,
    Registration,
    VtZone,
    ZoneLink,
    climate_entity_id,
    links,
    links_token,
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
    add_link,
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
    """A thermostat's merged settings: a temperature sensor and one switch underlying (which the
    plugin must not look at: they are there to prove it)."""
    base: dict[str, Any] = {
        "temperature_sensor_entity_id": SENSOR,
        "underlying_entity_ids": [HEATER],
    }
    base.update(extra)
    return base


def zone(hass: HomeAssistant, **values: Any) -> tuple[ZoneLink, FakeRuntime]:
    """A link over a fake runtime whose temperature was measured 90 s before ``NOW``."""
    values.setdefault("entry_infos", infos())
    values.setdefault("last_temperature_measure", NOW - timedelta(seconds=90))
    runtime = FakeRuntime(hass, **values)
    return ZoneLink(hass, runtime), runtime


def now_is(freezer: FrozenDateTimeFactory) -> datetime:
    """The clock at ``NOW``, which is returned."""
    freezer.move_to(NOW)
    return NOW


class Mode:
    """VT's mode object: compared by its string form."""

    def __init__(self, value: str) -> None:
        self._value = value

    def __str__(self) -> str:
        return self._value

    def __repr__(self) -> str:
        return f"Mode({self._value!r})"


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
    assert TYPE_KEY == "thermostat_type"
    assert CENTRAL_TYPE == "thermostat_central_config"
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
    links_token(hass)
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


# --- the links' token: a reload of VT is a change of objects -----------------------


async def test_without_links_the_token_is_empty(hass: HomeAssistant) -> None:
    token = links_token(hass)
    assert isinstance(token, frozenset)
    assert token == frozenset()


async def test_the_token_is_one_never_reused_number_for_each_link_object(
    hass: HomeAssistant,
) -> None:
    """Built from serial numbers, not ``id()`` (which Python may reuse): two links, two numbers,
    the same links the same token."""
    factory = await registered_factory(hass)
    first = factory.create(FakeRuntime(hass, unique_id="z1"))
    second = factory.create(FakeRuntime(hass, unique_id="z2"))
    token = links_token(hass)
    assert len(token) == 2
    assert all(isinstance(item, int) for item in token)
    assert links_token(hass) == token
    assert first is not second
    assert links_token(hass) == token  # asking changes nothing


async def test_a_reload_of_vt_changes_the_token(hass: HomeAssistant) -> None:
    """VT builds new link objects at its reload (the old ones are stopped): same unique ids, other
    objects — the token changes, so the plugin asks VT again until VT accepts."""
    factory = await registered_factory(hass)
    old = factory.create(FakeRuntime(hass, unique_id="z1"))
    before = links_token(hass)
    old.stop_listening()
    assert links_token(hass) == frozenset()
    factory.create(FakeRuntime(hass, unique_id="z1"))
    after = links_token(hass)
    assert len(after) == 1
    assert after != before
    assert after.isdisjoint(before)  # a new object never takes the number of an old one


async def test_a_new_link_for_the_same_id_changes_the_token_without_a_stop(
    hass: HomeAssistant,
) -> None:
    factory = await registered_factory(hass)
    old = factory.create(FakeRuntime(hass, unique_id="z1"))
    before = links_token(hass)
    new = factory.create(FakeRuntime(hass, unique_id="z1"))
    assert old is not new
    assert len(links_token(hass)) == 1
    assert links_token(hass) != before
    assert links_token(hass).isdisjoint(before)


async def test_numbers_are_not_reused_when_python_reuses_an_address(hass: HomeAssistant) -> None:
    """Many links made and dropped: no token ever holds a number an earlier one held."""
    factory = await registered_factory(hass)
    seen: set[int] = set()
    for _ in range(50):
        link = factory.create(FakeRuntime(hass, unique_id="z1"))
        token = links_token(hass)
        assert len(token) == 1
        assert token.isdisjoint(seen)
        seen |= token
        link.stop_listening()
        del link


async def test_a_reload_of_the_plugin_leaves_the_token_alone(hass: HomeAssistant) -> None:
    """The links outlive the plugin's reloads (VT keeps its managers): the token is the same."""
    factory = await registered_factory(hass)
    factory.create(FakeRuntime(hass, unique_id="z1"))
    before = links_token(hass)
    FactoryRegistration(hass).check()
    assert links_token(hass) == before


@pytest.mark.parametrize("registry", [None, 5, "text", [1]], ids=repr)
async def test_a_links_registry_that_is_not_one_gives_an_empty_token(
    hass: HomeAssistant, registry: Any
) -> None:
    """Negative: whatever sits where the registry should be: no links, no crash."""
    hass.data[LINKS_KEY] = registry
    assert links_token(hass) == frozenset()


# --- the climate's entity id: for following its changes, never for reading it -------------------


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


async def test_the_links_entity_id_answers_first(hass: HomeAssistant) -> None:
    add_vt_entry(hass, "z1")
    add_link(hass, "z1", entity_id="climate.test_from_the_link")
    assert climate_entity_id(hass, "z1") == "climate.test_from_the_link"


async def test_a_link_alone_answers_without_a_registry_entry(hass: HomeAssistant) -> None:
    add_link(hass, "z1", entity_id="climate.test_from_the_link")
    assert climate_entity_id(hass, "z1") == "climate.test_from_the_link"


@pytest.mark.parametrize(
    "entity_id",
    [None, "", 5, 1.5, True, ["climate.x"], RuntimeError("broken"), ABSENT],
    ids=repr,
)
async def test_a_link_that_cannot_give_an_entity_id_falls_back_to_the_registry(
    hass: HomeAssistant, entity_id: Any
) -> None:
    """Negative: VT builds the link before Home Assistant names the climate (no id yet), or the id
    is of a wrong type, or raises: the registry answers; never an exception, never a wrong id."""
    add_vt_entry(hass, "z1")
    add_link(hass, "z1", entity_id=entity_id)
    assert climate_entity_id(hass, "z1") == climate_entity("z1")


@pytest.mark.parametrize(
    "entity_id", [None, "", 5, ["climate.x"], RuntimeError("broken")], ids=repr
)
async def test_without_a_usable_link_or_registry_entry_there_is_no_climate(
    hass: HomeAssistant, entity_id: Any
) -> None:
    add_link(hass, "z1", entity_id=entity_id)
    assert climate_entity_id(hass, "z1") is None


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


async def test_a_zone_no_longer_says_whether_it_obeys_the_central_mode(
    hass: HomeAssistant,
) -> None:
    """The central mode is not read (D-4), so no zone carries what it would be read for."""
    assert "obeys_central_mode" not in VtZone.__dataclass_fields__
    add_vt_entry(hass, "z1", data={"use_central_mode": False})
    (found,) = vt_zones(hass)
    assert not hasattr(found, "obeys_central_mode")
    assert found.counted is True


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
    """A failed or not-yet loaded entry stays a zone: no link, so the zone is unreadable (and the
    plugin, seeing only unlinked zones, is blind — §4.3)."""
    add_vt_entry(hass, "z1", counted=True, state=state)
    assert counted_by_id(hass) == {"z1": True}
    assert "z1" not in links(hass)
    raw = read_zone(hass, links(hass).get("z1"), NOW)
    assert raw.linked is False
    assert read(raw).problem is Problem.UNLINKED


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


async def test_a_zone_with_a_link_and_one_without_are_both_listed(hass: HomeAssistant) -> None:
    """The API has no list of thermostats (F9): the entries are the list, the links are what can
    be read, so an unlinked zone is visible as counted with no link."""
    add_vt_entry(hass, "z1")
    add_vt_entry(hass, "z2")
    add_link(hass, "z1")
    assert counted_by_id(hass) == {"z1": True, "z2": True}
    assert set(links(hass)) == {"z1"}


# --- what a thermostat's entry says by itself: power, percentage, a relay's cycle -----------------

SWITCH, VALVE, HEAD = (
    "thermostat_over_switch",
    "thermostat_over_valve",
    "thermostat_over_climate",
)
"""VT's kinds of a thermostat, as its entries hold them."""


def of_entry(hass: HomeAssistant, **data: Any) -> VtZone:
    """The one zone of an entry that holds ``data`` (``ABSENT``: not there), read twice: before
    VT has loaded it and with its link. Both must say the same."""
    held = {key: value for key, value in data.items() if value is not ABSENT}
    entry = add_vt_entry(hass, "z1", data=held, state=ConfigEntryState.NOT_LOADED)
    assert "z1" not in links(hass)
    (unlinked,) = vt_zones(hass)
    entry.mock_state(hass, ConfigEntryState.LOADED)
    add_link(hass, "z1")
    (linked,) = vt_zones(hass)
    assert linked == unlinked
    return linked


async def test_an_entry_that_says_nothing_leaves_all_three_unknown(hass: HomeAssistant) -> None:
    found = of_entry(hass)
    assert (found.power_w, found.has_percent, found.relay_cycle_s) == (None, None, None)
    bare = VtZone("z1", "Zone", True)
    assert (bare.power_w, bare.has_percent, bare.relay_cycle_s) == (None, None, None)


@pytest.mark.parametrize(
    ("power", "unit", "watts"),
    [
        (1000, "W", 1000.0),
        (1000.0, "w", 1000.0),
        (1000, ABSENT, 1000.0),
        (1000, None, 1000.0),
        (1000, "KW", 1000.0),  # not one of VT's kilowatts
        (1.5, "kW", 1500.0),
        (1.5, "kw", 1500.0),
        (1.5, "W", 1.5),
        (0.99, "kW", 990.0),
        (0, "W", 0.0),
        (0, "kW", 0.0),
        # exactly 1 is what VT fills in by itself, whatever its unit
        (1, "W", None),
        (1.0, "W", None),
        (1, "kW", None),
        (1.0, "kw", None),
        (1, ABSENT, None),
        (1, None, None),
        # no power at all, or none that can be used
        (ABSENT, "W", None),
        (ABSENT, ABSENT, None),
        (None, "kW", None),
        ("1000", "W", None),
        ("", "W", None),
        (True, "W", None),
        (False, "kW", None),
        ([1000], "W", None),
        (math.nan, "W", None),
        (math.inf, "W", None),
        (-1, "W", None),
        (-1000.0, "kW", None),
        (1e308, "kW", None),
        (10**400, "W", None),
    ],
    ids=repr,
)
async def test_a_zones_power_comes_from_its_entry(
    hass: HomeAssistant, power: Any, unit: Any, watts: float | None
) -> None:
    """Negative: a power nobody has given is none, never a figure that would weigh the zone."""
    found = of_entry(hass, device_power=power, power_unit=unit)
    assert found.power_w == (None if watts is None else pytest.approx(watts))
    assert found.counted is True


async def test_the_power_a_running_thermostat_shows_is_not_looked_at(hass: HomeAssistant) -> None:
    """The entry alone says it: the same whatever VT's merged settings hold, or cannot give."""
    add_vt_entry(hass, "z1", data={"device_power": 800, "power_unit": "W"})
    runtime = add_link(hass, "z1", entry_infos=infos(device_power=2000, power_unit="kW"))
    assert vt_zones(hass)[0].power_w == 800.0
    runtime.entry_infos = RuntimeError("broken")
    assert vt_zones(hass)[0].power_w == 800.0


@pytest.mark.parametrize(
    ("kind", "regulation", "expected"),
    [
        (SWITCH, ABSENT, True),
        (VALVE, ABSENT, True),
        (SWITCH, "auto_regulation_none", True),  # a field left over from another kind
        (HEAD, "auto_regulation_valve", True),
        (HEAD, "auto_regulation_none", False),
        (HEAD, "auto_regulation_light", False),
        (HEAD, "auto_regulation_expert", False),
        (HEAD, "AUTO_REGULATION_VALVE", False),
        (HEAD, None, False),
        (HEAD, ABSENT, False),
        (HEAD, True, False),
        (HEAD, ["auto_regulation_valve"], False),
        (ABSENT, "auto_regulation_valve", None),
        (None, "auto_regulation_valve", None),
        ("", ABSENT, None),
        ("thermostat_over_something", ABSENT, None),
        (5, ABSENT, None),
        (True, ABSENT, None),
        ([SWITCH], ABSENT, None),
    ],
    ids=repr,
)
async def test_whether_a_zone_has_a_percentage(
    hass: HomeAssistant, kind: Any, regulation: Any, expected: bool | None
) -> None:
    """VT works out a percentage for relays and valves, and for heads whose valves it opens itself.
    Negative: a kind that is missing or not known says nothing, neither yes nor no."""
    found = of_entry(hass, thermostat_type=kind, auto_regulation_mode=regulation)
    assert found.has_percent is expected
    assert found.counted is True


@pytest.mark.parametrize(
    ("cycle", "seconds"),
    [
        (5, 300.0),
        (30, 1800.0),
        (30.0, 1800.0),
        (1, 60.0),
        (0.5, 60.0),  # VT takes no shorter one
        (1000, 60000.0),
        (ABSENT, None),
        (None, None),
        (0, None),
        (0.0, None),
        (-5, None),
        ("30", None),
        (True, None),
        (False, None),
        ([30], None),
        (math.nan, None),
        (math.inf, None),
        (10**400, None),
    ],
    ids=repr,
)
async def test_the_cycle_of_a_relay_zone(
    hass: HomeAssistant, cycle: Any, seconds: float | None
) -> None:
    """Negative: no cycle that can be used is none, never a made-up one."""
    found = of_entry(hass, thermostat_type=SWITCH, cycle_min=cycle)
    assert found.relay_cycle_s == seconds
    assert found.has_percent is True


@pytest.mark.parametrize(
    "kind", [VALVE, HEAD, ABSENT, None, "thermostat_over_something", 5], ids=repr
)
async def test_only_a_relay_zone_has_a_relays_cycle(hass: HomeAssistant, kind: Any) -> None:
    found = of_entry(
        hass, thermostat_type=kind, auto_regulation_mode="auto_regulation_valve", cycle_min=30
    )
    assert found.relay_cycle_s is None


# --- read_zone: the plain fields ------------------------------------------------------------------


REMOVED_FIELDS = {"ready", "safety_state", "preset", "sensor_unavailable"}
"""What the plan took out of ``ZoneRaw``: VT's own climate attributes and a sensor's state."""


def test_a_raw_zone_has_exactly_the_planned_fields() -> None:
    assert set(ZoneRaw.__dataclass_fields__) == {
        "linked",
        "read_error",
        "mode",
        "requested_mode",
        "off_reason",
        "has_prop",
        "on_percent",
        "current_c",
        "target_c",
        "temperature_age_s",
        "cycle_min",
        "device_active",
        "underlyings_unknown",
        "climates_off",
        "safety_delay_min",
        "config_read",
        "thermostat_type",
        "hvac_action",
    }
    assert REMOVED_FIELDS.isdisjoint(ZoneRaw.__dataclass_fields__)


def assert_baseline(raw: ZoneRaw) -> None:
    assert raw.linked is True
    assert raw.read_error is False
    assert raw.mode == "heat"
    assert raw.requested_mode == "heat"
    assert raw.off_reason is None
    assert raw.has_prop is True
    assert raw.on_percent == 0.4
    assert raw.current_c == 19.5
    assert raw.target_c == 21.0
    assert raw.temperature_age_s == 90.0
    assert raw.cycle_min == 10
    assert raw.device_active is False
    assert raw.underlyings_unknown is False
    assert raw.safety_delay_min is None
    assert raw.config_read is True
    assert raw.thermostat_type is None
    assert raw.hvac_action is None


async def test_no_link_is_a_raw_that_is_not_linked(hass: HomeAssistant) -> None:
    assert read_zone(hass, None, NOW) == ZoneRaw()
    assert read_zone(hass, None, NOW).linked is False


async def test_a_linked_zone_is_read_field_by_field(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, _runtime = zone(hass)
    now = now_is(freezer)
    assert_baseline(read_zone(hass, link, now))


async def test_the_settings_come_from_the_entry_infos(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, _runtime = zone(
        hass, entry_infos=infos(thermostat_type="thermostat_over_switch", safety_delay_min=45)
    )
    now = now_is(freezer)
    raw = read_zone(hass, link, now)
    assert raw.thermostat_type == "thermostat_over_switch"
    assert raw.safety_delay_min == 45


async def test_wrong_settings_are_passed_on_as_they_are(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """The reading judges them (``mode_of``, ``safety_delay_s``); the zone's reader does not."""
    link, _runtime = zone(hass, entry_infos=infos(thermostat_type=3, safety_delay_min="soon"))
    now = now_is(freezer)
    raw = read_zone(hass, link, now)
    assert raw.thermostat_type == 3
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
    now = now_is(freezer)
    raw = read_zone(hass, link, now)
    assert raw.mode == "off"
    assert raw.requested_mode == "heat"
    assert raw.off_reason == "hvac_off_window_detection"


@pytest.mark.parametrize(
    "mode",
    ["auto", "heat_cool", Mode("auto"), Mode("heat_cool")],
    ids=["auto", "heat_cool", "auto_object", "heat_cool_object"],
)
async def test_a_thermostat_in_auto_or_heat_cool_is_read_as_heating(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, mode: Any
) -> None:
    """§16.1: a thermostat over a climate that passes ``auto`` on counts when VT counts it: the
    zone may heat and is judged for the age of its room temperature, like ``heat``."""
    link, _runtime = zone(hass, vtherm_hvac_mode=mode, requested_hvac_mode=mode)
    raw = read_zone(hass, link, now_is(freezer))
    given = read(raw).given
    assert (given.heating_allowed, given.window_open, given.fresh) == (True, False, True)


@pytest.mark.parametrize("mode", ["auto", "heat_cool"])
async def test_a_stale_thermostat_in_auto_is_not_fresh_and_not_heating_anything(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, mode: str
) -> None:
    """Negative: the room temperature's clock decides for ``auto`` as for ``heat``."""
    link, _runtime = zone(
        hass,
        vtherm_hvac_mode=mode,
        requested_hvac_mode=mode,
        last_temperature_measure=NOW - timedelta(hours=5),
    )
    raw = read_zone(hass, link, now_is(freezer))
    reading = read(raw)
    assert reading.given.fresh is False
    assert reading.problem is Problem.STALE


@pytest.mark.parametrize(
    "requested",
    ["auto", "heat_cool", Mode("auto")],
    ids=["auto", "heat_cool", "auto_object"],
)
async def test_off_by_the_window_with_auto_requested_is_a_window_open_zone(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, requested: Any
) -> None:
    link, _runtime = zone(
        hass,
        vtherm_hvac_mode="off",
        requested_hvac_mode=requested,
        hvac_off_reason="hvac_off_window_detection",
    )
    raw = read_zone(hass, link, now_is(freezer))
    given = read(raw).given
    assert (given.heating_allowed, given.window_open) == (True, True)


@pytest.mark.parametrize("mode", ["cool", "dry", "fan_only", "off"])
async def test_a_thermostat_in_another_mode_is_not_read_as_heating(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, mode: str
) -> None:
    link, _runtime = zone(hass, vtherm_hvac_mode=mode, requested_hvac_mode=mode)
    raw = read_zone(hass, link, now_is(freezer))
    assert read(raw).given.heating_allowed is False


async def test_a_missing_mode_is_none_not_the_text_none(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, _runtime = zone(hass, vtherm_hvac_mode=None, requested_hvac_mode=None)
    now = now_is(freezer)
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
    now = now_is(freezer)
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
    now = now_is(freezer)
    baseline = read_zone(hass, link, now)
    setattr(runtime, prop, RuntimeError(f"{prop} broke"))
    raw = read_zone(hass, link, now)
    assert raw.linked is True
    assert raw.read_error is True
    assert getattr(raw, RAISING[prop]) is None
    for name in ZoneRaw.__dataclass_fields__:
        if name not in ("read_error", RAISING[prop]):
            assert getattr(raw, name) == getattr(baseline, name), name
    assert read(raw).problem is Problem.READ_ERROR


async def test_several_raising_properties_are_one_read_error(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, runtime = zone(hass)
    now = now_is(freezer)
    for prop in RAISING:
        setattr(runtime, prop, ValueError("broken"))
    raw = read_zone(hass, link, now)
    assert raw.read_error is True
    assert raw.linked is True
    assert raw.temperature_age_s == 90.0


async def test_a_device_state_that_raises_is_not_read_as_active(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, _runtime = zone(hass, is_device_active=RuntimeError("broken"))
    now = now_is(freezer)
    raw = read_zone(hass, link, now)
    assert raw.device_active is not True


@pytest.mark.parametrize(
    "entity_id",
    [RuntimeError("broken"), None, "", 5, ["climate.x"], True, ABSENT],
    ids=repr,
)
async def test_the_climates_entity_id_is_not_needed_to_read_a_zone(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, entity_id: Any
) -> None:
    """The climate's own attributes are no longer read: a zone is read the same with whatever
    its runtime says its entity id is."""
    link, _runtime = zone(hass, entity_id=entity_id)
    now = now_is(freezer)
    assert_baseline(read_zone(hass, link, now))


@pytest.mark.parametrize("infos_value", [None, 5, "text", [1, 2], RuntimeError("broken")], ids=repr)
async def test_unreadable_entry_infos_leave_the_settings_unknown(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, infos_value: Any
) -> None:
    """Negative: no dict where the settings are: those fields are None, no exception."""
    link, _runtime = zone(hass, entry_infos=infos_value)
    now = now_is(freezer)
    raw = read_zone(hass, link, now)
    assert raw.thermostat_type is None
    assert raw.safety_delay_min is None
    assert raw.config_read is False
    assert raw.read_error is False
    assert raw.temperature_age_s == 90.0


# --- read_zone: what the zone is doing, and its kind ----------------------------------------------


@pytest.mark.parametrize(
    ("action", "expected"),
    [
        ("heating", "heating"),
        (HVACAction.HEATING, "heating"),
        (HVACAction.IDLE, "idle"),
        (Mode("cooling"), "cooling"),
        (5, "5"),
        (None, None),
        (ABSENT, None),
        (RuntimeError("broken"), None),
    ],
    ids=repr,
)
@pytest.mark.parametrize(
    ("kind", "read_kind"),
    [
        ("thermostat_over_switch", "thermostat_over_switch"),
        (None, None),
        (5, 5),
        (ABSENT, None),
    ],
    ids=repr,
)
async def test_the_action_and_the_kind_are_never_a_read_error(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    action: Any,
    expected: str | None,
    kind: Any,
    read_kind: Any,
) -> None:
    """Negative: an action VT does not offer, or cannot give, and a kind that is missing or wrong
    take nothing else of the zone away: it is read as before."""
    settings = infos() if kind is ABSENT else infos(thermostat_type=kind)
    link, _runtime = zone(hass, entry_infos=settings, hvac_action=action)
    raw = read_zone(hass, link, now_is(freezer))
    assert raw.hvac_action == expected
    assert type(raw.hvac_action) in (str, type(None))
    assert raw.thermostat_type == read_kind
    assert raw.read_error is False
    assert replace(raw, hvac_action=None, thermostat_type=None) == read_zone(
        hass, zone(hass)[0], NOW
    )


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
    now = now_is(freezer)
    hass.config.units = BrokenUnits()  # type: ignore[assignment]
    raw = read_zone(hass, link, now)
    assert raw.read_error is True
    assert raw.current_c is None
    assert raw.target_c is None
    assert read(raw).problem is Problem.READ_ERROR


async def test_temperatures_in_celsius_are_unchanged(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    hass.config.units = METRIC_SYSTEM
    link, _runtime = zone(hass, current_temperature=18.25, target_temperature=22.5)
    now = now_is(freezer)
    raw = read_zone(hass, link, now)
    assert raw.current_c == 18.25
    assert raw.target_c == 22.5


async def test_temperatures_in_fahrenheit_become_celsius(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    hass.config.units = US_CUSTOMARY_SYSTEM
    link, _runtime = zone(hass, current_temperature=68, target_temperature=70.0)
    now = now_is(freezer)
    raw = read_zone(hass, link, now)
    assert raw.current_c == pytest.approx(20.0)
    assert raw.target_c == pytest.approx(21.1111, abs=1e-3)


async def test_a_shortage_in_fahrenheit_is_the_same(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """70 °F asked and 69.64 °F read are 0.2 K short, no more and no less than in °C, so the zone
    acts at the same limit in either unit."""
    now = now_is(freezer)
    hass.config.units = US_CUSTOMARY_SYSTEM
    link, _runtime = zone(hass, current_temperature=69.64, target_temperature=70)
    given = read(read_zone(hass, link, now)).given
    assert given.target - given.current == pytest.approx(0.2, abs=1e-7)
    hass.config.units = METRIC_SYSTEM
    link, _runtime = zone(hass, current_temperature=20.8, target_temperature=21)
    given = read(read_zone(hass, link, now)).given
    assert given.target - given.current == pytest.approx(0.2, abs=1e-7)


@pytest.mark.parametrize("value", [True, False, "68", None, [68], {"t": 68}], ids=repr)
async def test_a_temperature_that_is_not_a_number_is_passed_through_unconverted(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, value: Any
) -> None:
    """Negative: a bool, text or nothing is never made a number by the conversion."""
    hass.config.units = US_CUSTOMARY_SYSTEM
    link, _runtime = zone(hass, current_temperature=value, target_temperature=value)
    now = now_is(freezer)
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
    now = now_is(freezer)
    raw = read_zone(hass, link, now)
    assert isinstance(raw.current_c, float)
    assert not math.isfinite(raw.current_c)
    assert isinstance(raw.target_c, float)
    assert not math.isfinite(raw.target_c)
    assert raw.read_error is False


# --- read_zone: the age of the temperature --------------------------------------------------------


async def test_the_age_is_now_minus_vts_last_temperature_measure(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, runtime = zone(hass)
    now = now_is(freezer)
    runtime.last_temperature_measure = now - timedelta(seconds=90)
    assert read_zone(hass, link, now).temperature_age_s == pytest.approx(90.0)
    runtime.last_temperature_measure = now - timedelta(seconds=7200)
    assert read_zone(hass, link, now).temperature_age_s == pytest.approx(7200.0)
    runtime.last_temperature_measure = now
    assert read_zone(hass, link, now).temperature_age_s == pytest.approx(0.0)


async def test_the_age_follows_the_given_now_not_the_wall_clock(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, runtime = zone(hass)
    now_is(freezer)
    runtime.last_temperature_measure = NOW
    later = NOW + timedelta(minutes=5)
    assert read_zone(hass, link, later).temperature_age_s == pytest.approx(300.0)


async def test_vts_timestamp_in_another_time_zone_is_the_same_instant(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, runtime = zone(hass)
    now = now_is(freezer)
    plus_two = timezone(timedelta(hours=2))
    runtime.last_temperature_measure = (now - timedelta(seconds=90)).astimezone(plus_two)
    assert read_zone(hass, link, now).temperature_age_s == pytest.approx(90.0)


async def test_a_vt_timestamp_in_the_future_is_a_negative_age(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, runtime = zone(hass)
    now = now_is(freezer)
    runtime.last_temperature_measure = now + timedelta(seconds=60)
    assert read_zone(hass, link, now).temperature_age_s == pytest.approx(-60.0)


@pytest.mark.parametrize(
    "measure",
    [
        datetime(2026, 12, 18, 11, 58, 30),  # naive
        "2026-12-18T11:58:30+00:00",
        1766059110.0,
        None,
        True,
        [NOW],
    ],
    ids=repr,
)
async def test_a_vt_timestamp_that_is_not_an_aware_datetime_gives_no_age(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, measure: Any
) -> None:
    """Negative: naive, text, a number, nothing: no age — never a made-up one — and so never a
    fresh zone."""
    link, runtime = zone(hass)
    now = now_is(freezer)
    runtime.last_temperature_measure = measure
    raw = read_zone(hass, link, now)
    assert raw.temperature_age_s is None
    assert raw.read_error is False
    assert read(raw).problem is Problem.NO_TIMESTAMP


@pytest.mark.parametrize("measure", [ABSENT, RuntimeError("broken")], ids=repr)
async def test_a_vt_timestamp_that_is_absent_or_raises_is_a_read_error(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, measure: Any
) -> None:
    """Negative: a VT without the property (it does not offer what the plugin needs), or one that
    raises: no age, no crash, a read error — exactly, never a missing time stamp — and the zone is
    unknown (§4.2, §7.2)."""
    link, runtime = zone(hass)
    now = now_is(freezer)
    runtime.last_temperature_measure = measure
    raw = read_zone(hass, link, now)
    assert raw.temperature_age_s is None
    assert raw.read_error is True
    reading = read(raw)
    assert reading.problem is Problem.READ_ERROR
    assert reading.given.fresh is None


@pytest.mark.parametrize("sensor_state", ["unknown", "unavailable", "19.5", "abc", None], ids=repr)
async def test_the_temperature_sensors_state_is_not_read(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, sensor_state: str | None
) -> None:
    """VT's own clock is the age: a sensor that is unavailable or repeats its value (which moves
    only its ``last_reported``) changes nothing in what is read."""
    link, _runtime = zone(hass)
    now = now_is(freezer)
    if sensor_state is not None:
        set_state(hass, SENSOR, sensor_state)
    assert_baseline(read_zone(hass, link, now))


async def test_vts_last_seen_sensor_is_not_read_either(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """VT folds its "last seen" sensor into its own clock; the plugin reads that clock only."""
    link, _runtime = zone(hass, entry_infos=infos(last_seen_temperature_sensor_entity_id=LAST_SEEN))
    now = now_is(freezer)
    set_state(hass, LAST_SEEN, "seen")
    assert read_zone(hass, link, now).temperature_age_s == pytest.approx(90.0)


async def test_no_state_of_any_entity_is_read_at_all(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """Everything of a zone comes from VT's API: a state machine that cannot be read changes
    nothing, and not one state is looked up."""
    link, runtime = zone(hass)
    runtime.valve_diagnostics = (FakeValve(),)
    runtime.underlying_diagnostics = (FakeUnderlying(),)
    now = now_is(freezer)
    expected = read_zone(hass, link, now)
    looked_up: list[str] = []

    def refuse(self: StateMachine, entity_id: str) -> Any:
        looked_up.append(entity_id)
        raise RuntimeError("states broken")

    with patch.object(StateMachine, "get", refuse):
        raw = read_zone(hass, link, now)
    assert raw == expected
    assert looked_up == []
    assert raw.read_error is False


@pytest.mark.parametrize(
    "attributes",
    [
        {"is_ready": False},
        {"is_ready": True, "preset_mode": "safety"},
        {"is_ready": True, "safety_manager": {"safety_state": "on"}},
        {},
    ],
    ids=repr,
)
async def test_the_climates_published_attributes_are_not_read(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, attributes: dict[str, Any]
) -> None:
    """VT's readiness, safety state and preset, as the climate shows them, are no input: a zone
    whose climate says "not ready" or "safety" is read as the runtime says it."""
    link, _runtime = zone(hass)
    now = now_is(freezer)
    set_state(hass, CLIMATE, "heat", **attributes)
    assert_baseline(read_zone(hass, link, now))
    set_state(hass, CLIMATE, "unavailable")
    assert_baseline(read_zone(hass, link, now))


# --- read_zone: the underlyings -------------------------------------------------------------------


async def test_every_underlying_known_is_not_unknown(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, _runtime = zone(hass)
    now = now_is(freezer)
    assert read_zone(hass, link, now).underlyings_unknown is False


@pytest.mark.parametrize("state", ["unavailable", "unknown", None], ids=repr)
async def test_the_entity_states_of_the_underlyings_are_not_read(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, state: str | None
) -> None:
    """Only VT's own diagnostics say an underlying is unknown; a heater or valve entity listed in
    the settings, whatever its state, is not looked at."""
    link, _runtime = zone(
        hass,
        entry_infos=infos(
            underlying_entity_ids=[HEATER], opening_degree_entity_ids=["number.test_valve_1"]
        ),
    )
    now = now_is(freezer)
    if state is not None:
        set_state(hass, HEATER, state)
        set_state(hass, "number.test_valve_1", state)
    assert read_zone(hass, link, now).underlyings_unknown is False


async def test_a_valve_whose_opening_is_unknown_makes_them_unknown(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, runtime = zone(hass)
    now = now_is(freezer)
    runtime.valve_diagnostics = (FakeValve(is_active=True), FakeValve(is_active=False))
    assert read_zone(hass, link, now).underlyings_unknown is False
    runtime.valve_diagnostics = (FakeValve(is_active=True), FakeValve(is_active=None))
    assert read_zone(hass, link, now).underlyings_unknown is True


async def test_valve_diagnostics_that_raise_leave_the_underlyings_unknown_to_none(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, runtime = zone(hass, valve_diagnostics=RuntimeError("broken"))
    now = now_is(freezer)
    raw = read_zone(hass, link, now)
    assert raw.underlyings_unknown is None
    assert read(raw).given.opening is None
    runtime.valve_diagnostics = ()
    assert read_zone(hass, link, now).underlyings_unknown is False


async def test_an_underlying_not_available_or_not_initialized_makes_them_unknown(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, runtime = zone(hass)
    now = now_is(freezer)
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
    now = now_is(freezer)
    runtime.underlying_diagnostics = ()
    assert read_zone(hass, link, now).underlyings_unknown is False


@pytest.mark.parametrize("value", [ABSENT, None, 5, "text"], ids=repr)
async def test_an_underlying_diagnostic_that_is_absent_or_wrong_is_skipped(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, value: Any
) -> None:
    """Negative: an older VT without it, or a wrong type: that part is skipped and nothing is
    raised (VT's valve diagnostics still count)."""
    link, runtime = zone(hass)
    runtime.underlying_diagnostics = value
    now = now_is(freezer)
    raw = read_zone(hass, link, now)
    assert raw.underlyings_unknown is False
    assert raw.read_error is False
    runtime.valve_diagnostics = (FakeValve(is_active=None),)
    assert read_zone(hass, link, now).underlyings_unknown is True


async def test_an_underlying_diagnostic_that_raises_is_never_a_crash_or_a_known_all_clear(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, runtime = zone(hass)
    runtime.underlying_diagnostics = RuntimeError("broken")
    now = now_is(freezer)
    raw = read_zone(hass, link, now)
    assert raw.underlyings_unknown in (False, None)
    runtime.valve_diagnostics = (FakeValve(is_active=None),)
    assert read_zone(hass, link, now).underlyings_unknown is True


async def test_a_switch_in_a_custom_state_is_read_as_closed_and_known(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    # plan §6.4 / E1-23: pinned as VT folds it ("not active"); a rule for it comes later.
    link, _runtime = zone(hass, is_device_active=False)
    now = now_is(freezer)
    set_state(hass, HEATER, "standby")
    raw = read_zone(hass, link, now)
    assert raw.device_active is False
    assert raw.underlyings_unknown is False
    assert read(raw).given.opening is False


async def test_an_active_emitter_with_an_unknown_underlying_is_still_open(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, _runtime = zone(
        hass, is_device_active=True, valve_diagnostics=(FakeValve(is_active=None),)
    )
    now = now_is(freezer)
    raw = read_zone(hass, link, now)
    assert raw.underlyings_unknown is True
    assert read(raw).given.opening is True


# --- a thermostat over climates whose valve VT drives (VT's issue 2322) ------------------------
#
# VT 13.0.2: where it regulates the climates' valves, ``is_device_active`` also asks each climate to
# report heating, and a climate that reports idle with its valve held open makes it False, with no
# valve diagnostics. VT's own ``hvac_action`` follows the valve there. The zone is open when
# ``is_device_active`` is False, there are no valve diagnostics, a climate is neither off nor
# unknown, and ``hvac_action`` is "heating". Everything else is as before. The names are invented.
#
# VT 14.0.0-beta1: ``is_device_active`` is there the valves' reported opening alone, so it is True
# also where every climate is off and a valve still reports open. Such a zone is closed, and with
# an unavailable climate it is unknown, as with VT 13.1.0.


def trv_zone(hass: HomeAssistant, **changes: Any) -> tuple[ZoneLink, FakeRuntime]:
    """A thermostat over two climates, one heating by its valve though it reports idle."""
    values: dict[str, Any] = {
        "is_device_active": False,
        "valve_diagnostics": (),
        "underlying_diagnostics": (
            FakeUnderlying(entity_id="climate.test_trv_a", observed_hvac_mode="heat"),
            FakeUnderlying(entity_id="climate.test_trv_b", observed_hvac_mode="off"),
        ),
        "hvac_action": "heating",
    }
    values.update(changes)
    return zone(hass, **values)


def opening_of(raw: ZoneRaw) -> bool | None:
    return read(raw).given.opening


async def test_a_trv_whose_valve_vt_holds_open_makes_the_zone_open(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, _runtime = trv_zone(hass)
    raw = read_zone(hass, link, now_is(freezer))
    assert raw.read_error is False
    assert raw.device_active is True
    assert raw.underlyings_unknown is False
    assert opening_of(raw) is True


@pytest.mark.parametrize("mode", ["heat", "auto", "heat_cool", "cool", Mode("heat")], ids=str)
async def test_any_climate_mode_that_is_not_off_counts_as_a_running_climate(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, mode: Any
) -> None:
    link, _runtime = trv_zone(
        hass, underlying_diagnostics=(FakeUnderlying(observed_hvac_mode=mode),)
    )
    assert read_zone(hass, link, now_is(freezer)).device_active is True


async def test_one_running_climate_among_several_is_enough(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, _runtime = trv_zone(
        hass,
        underlying_diagnostics=(
            FakeUnderlying(observed_hvac_mode="off"),
            FakeUnderlying(observed_hvac_mode=None),
            FakeUnderlying(observed_hvac_mode="heat"),
        ),
    )
    assert read_zone(hass, link, now_is(freezer)).device_active is True


async def test_the_valve_closed_the_trv_zone_is_closed(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """VT's ``hvac_action`` follows the valve's own opening: closed, it is not "heating"."""
    link, runtime = trv_zone(hass, hvac_action="idle")
    now = now_is(freezer)
    raw = read_zone(hass, link, now)
    assert raw.device_active is False
    assert opening_of(raw) is False
    runtime.hvac_action = "heating"  # VT opens the valve again
    assert opening_of(read_zone(hass, link, now)) is True


@pytest.mark.parametrize(
    "action",
    ["idle", "off", "cooling", "drying", "fan", "", "HEAT", None, 5, True, ["heating"]],
    ids=repr,
)
async def test_an_action_that_is_not_heating_is_closed(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, action: Any
) -> None:
    link, _runtime = trv_zone(hass, hvac_action=action)
    raw = read_zone(hass, link, now_is(freezer))
    assert raw.device_active is False
    assert opening_of(raw) is False


@pytest.mark.parametrize("action", [ABSENT, RuntimeError("broken")], ids=repr)
async def test_an_action_that_is_absent_or_raises_is_not_an_open_zone(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, action: Any
) -> None:
    """Negative: no action to read is no heat; the zone is never taken for open, and nothing is
    raised into VT."""
    link, _runtime = trv_zone(hass, hvac_action=action)
    raw = read_zone(hass, link, now_is(freezer))
    assert raw.device_active is False
    assert opening_of(raw) is False


@pytest.mark.parametrize(
    "diagnostics",
    [
        (),
        (FakeUnderlying(observed_hvac_mode="off"),),
        (FakeUnderlying(observed_hvac_mode=None),),
        (FakeUnderlying(observed_hvac_mode="off"), FakeUnderlying(observed_hvac_mode=None)),
    ],
    ids=repr,
)
async def test_without_a_climate_that_is_running_the_action_is_not_believed(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, diagnostics: Any
) -> None:
    """Every climate off, or its mode unknown, or none at all: the "heating" is not a valve."""
    link, _runtime = trv_zone(hass, underlying_diagnostics=diagnostics)
    raw = read_zone(hass, link, now_is(freezer))
    assert raw.device_active is False
    assert opening_of(raw) is False


@pytest.mark.parametrize(
    "diagnostics",
    [ABSENT, None, [FakeUnderlying(observed_hvac_mode="heat")], "text", 5, RuntimeError("broken")],
    ids=repr,
)
async def test_diagnostics_that_are_absent_raise_or_are_no_tuple_leave_the_zone_closed(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, diagnostics: Any
) -> None:
    """Negative: an older VT without them, a wrong type, a failing read: nothing proves a climate
    runs, so the zone stays as VT's ``is_device_active`` said, closed."""
    link, _runtime = trv_zone(hass, underlying_diagnostics=diagnostics)
    raw = read_zone(hass, link, now_is(freezer))
    assert raw.device_active is False
    assert opening_of(raw) is False


@pytest.mark.parametrize(
    "valves",
    [
        (FakeValve(is_active=True),),
        (FakeValve(is_active=False),),
        (FakeValve(is_active=True), FakeValve(is_active=False)),
    ],
    ids=repr,
)
async def test_a_relay_or_valve_of_the_thermostats_own_is_left_to_vt(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, valves: Any
) -> None:
    """A thermostat with valves of its own: ``is_device_active`` is what VT says, whatever its
    climates and its action say."""
    link, _runtime = trv_zone(hass, valve_diagnostics=valves)
    raw = read_zone(hass, link, now_is(freezer))
    assert raw.device_active is False
    assert opening_of(raw) is False


async def test_a_valve_of_unknown_opening_beside_a_trv_is_unknown_not_open(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, _runtime = trv_zone(hass, valve_diagnostics=(FakeValve(is_active=None),))
    raw = read_zone(hass, link, now_is(freezer))
    assert raw.device_active is False
    assert raw.underlyings_unknown is True
    assert opening_of(raw) is None


async def test_what_is_active_for_vt_is_not_second_guessed(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """An active emitter is open whatever the action says, as long as one of its climates is on."""
    link, runtime = trv_zone(hass, is_device_active=True, hvac_action="idle")
    now = now_is(freezer)
    assert read_zone(hass, link, now).device_active is True
    runtime.underlying_diagnostics = ABSENT
    runtime.hvac_action = RuntimeError("broken")
    assert read_zone(hass, link, now).device_active is True


@pytest.mark.parametrize("action", ["heating", "idle", "off", None, ABSENT], ids=repr)
@pytest.mark.parametrize(
    "modes", [("off",), (Mode("off"),), ("off", "off")], ids=["one", "vts-own-type", "two"]
)
async def test_every_head_off_the_zone_is_closed_though_a_valve_reports_open(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, modes: tuple[Any, ...], action: Any
) -> None:
    """VT 14: active by the valve's report alone. Closed and known to be, not unknown."""
    link, runtime = trv_zone(
        hass,
        is_device_active=True,
        hvac_action=action,
        underlying_diagnostics=tuple(FakeUnderlying(observed_hvac_mode=m) for m in modes),
    )
    now = now_is(freezer)
    raw = read_zone(hass, link, now)
    assert raw.read_error is False
    assert raw.device_active is False
    assert raw.underlyings_unknown is False
    assert opening_of(raw) is False
    assert read(raw).heads_off is True
    runtime.is_device_active = False  # as VT 13 says it: the same words
    assert read(read_zone(hass, link, now)).heads_off is True
    # the head is on again: the zone is open at the next reading
    runtime.is_device_active = True
    runtime.underlying_diagnostics = (FakeUnderlying(observed_hvac_mode="heat"),)
    assert opening_of(read_zone(hass, link, now)) is True
    assert read(read_zone(hass, link, now)).heads_off is False


@pytest.mark.parametrize(
    "changes",
    [
        {"underlying_diagnostics": (FakeUnderlying(observed_hvac_mode="heat"),)},
        {"underlying_diagnostics": (FakeUnderlying(observed_hvac_mode=None),)},
        {
            "underlying_diagnostics": (
                FakeUnderlying(observed_hvac_mode="off"),
                FakeUnderlying(observed_hvac_mode="heat"),
            )
        },
        {"underlying_diagnostics": (FakeUnderlying(observed_hvac_mode=None, is_available=False),)},
        {"underlying_diagnostics": ()},
        {"underlying_diagnostics": ABSENT},
        {"underlying_diagnostics": RuntimeError("broken")},
        {"underlying_diagnostics": "off"},
        {
            "valve_diagnostics": (FakeValve(is_active=False),),
            "underlying_diagnostics": (FakeUnderlying(observed_hvac_mode="off"),),
        },
    ],
    ids=["on", "no-mode", "one-of-two", "gone", "none", "absent", "raises", "text", "own-valve"],
)
async def test_a_shut_zone_whose_heads_are_not_known_to_be_all_off_is_not_said_to_be_so(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, changes: dict[str, Any]
) -> None:
    """Negative: its valve is shut, and no word is said of a switched-off head."""
    values = {"is_device_active": False, "hvac_action": "idle", **changes}
    link, _runtime = trv_zone(hass, **values)
    raw = read_zone(hass, link, now_is(freezer))
    assert opening_of(raw) is not True
    assert read(raw).heads_off is False


async def test_heads_that_cannot_be_asked_change_nothing_else_of_a_reading(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Negative: asked only for the words; a failure there is no read error."""
    link, _runtime = trv_zone(
        hass,
        is_device_active=False,
        hvac_action="idle",
        underlying_diagnostics=(FakeUnderlying(observed_hvac_mode="off"),),
    )
    now = now_is(freezer)
    plain = read_zone(hass, link, now)

    def broken(_runtime: object) -> bool:
        raise RuntimeError("broken")

    monkeypatch.setattr(zones_module, "_no_climate_on", broken)
    assert read_zone(hass, link, now) == replace(plain, climates_off=False)


@pytest.mark.parametrize("other", ["heat", "auto", "heat_cool", None, 5, "OFF "], ids=repr)
async def test_a_head_that_is_off_beside_one_that_is_not_or_is_unknown_leaves_vts_word(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, other: Any
) -> None:
    """A mode that is not known proves nothing: a cold house is the worse mistake."""
    link, _runtime = trv_zone(
        hass,
        is_device_active=True,
        underlying_diagnostics=(
            FakeUnderlying(observed_hvac_mode="off"),
            FakeUnderlying(observed_hvac_mode=other),
        ),
    )
    raw = read_zone(hass, link, now_is(freezer))
    assert raw.device_active is True
    assert opening_of(raw) is True


@pytest.mark.parametrize(
    "diagnostics",
    [
        ABSENT,
        None,
        (),
        [FakeUnderlying(observed_hvac_mode="off")],
        (object(),),
        "off",
        5,
        RuntimeError("broken"),
    ],
    ids=["absent", "none", "empty", "a-list", "no-mode", "text", "number", "raises"],
)
async def test_an_active_zone_whose_heads_cannot_be_read_stays_as_vt_says(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, diagnostics: Any
) -> None:
    """Negative: an older VT, a wrong type, a failing read; a relay's thermostat has no climates."""
    link, _runtime = trv_zone(hass, is_device_active=True, underlying_diagnostics=diagnostics)
    raw = read_zone(hass, link, now_is(freezer))
    assert raw.device_active is True
    assert opening_of(raw) is True


@pytest.mark.parametrize("active", [True, False, None], ids=repr)
async def test_an_active_zone_with_a_valve_of_its_own_is_vts_whatever_its_climates_say(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, active: bool | None
) -> None:
    link, _runtime = trv_zone(
        hass,
        is_device_active=True,
        valve_diagnostics=(FakeValve(is_active=active),),
        underlying_diagnostics=(FakeUnderlying(observed_hvac_mode="off"),),
    )
    raw = read_zone(hass, link, now_is(freezer))
    assert raw.device_active is True
    assert opening_of(raw) is True


@pytest.mark.parametrize(
    "diagnostics",
    [
        (FakeUnderlying(observed_hvac_mode=None, is_available=False),),
        (
            FakeUnderlying(observed_hvac_mode="off"),
            FakeUnderlying(observed_hvac_mode=None, is_available=False),
        ),
    ],
    ids=["alone", "beside-one-that-is-off"],
)
async def test_an_unavailable_head_with_its_valve_reported_open_is_unknown_not_open(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, diagnostics: Any
) -> None:
    """VT 14: active by the valve's report alone, though nothing says that the head heats."""
    link, _runtime = trv_zone(hass, is_device_active=True, underlying_diagnostics=diagnostics)
    raw = read_zone(hass, link, now_is(freezer))
    assert raw.device_active is False
    assert raw.underlyings_unknown is True
    assert opening_of(raw) is None


async def test_an_unavailable_head_beside_one_that_is_on_leaves_the_zone_open(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, _runtime = trv_zone(
        hass,
        is_device_active=True,
        underlying_diagnostics=(
            FakeUnderlying(observed_hvac_mode="heat"),
            FakeUnderlying(observed_hvac_mode=None, is_available=False),
        ),
    )
    raw = read_zone(hass, link, now_is(freezer))
    assert raw.device_active is True
    assert opening_of(raw) is True


@pytest.mark.parametrize("active", [None, RuntimeError("broken"), ABSENT], ids=repr)
async def test_an_emitter_state_that_is_unknown_stays_unknown_beside_a_heating_action(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, active: Any
) -> None:
    """Negative: VT says nothing certain about the emitter: it is not read as open because the
    action says heating (and not as closed either)."""
    link, _runtime = trv_zone(hass, is_device_active=active)
    raw = read_zone(hass, link, now_is(freezer))
    assert raw.device_active is None
    assert raw.read_error is False
    assert opening_of(raw) is None


@pytest.mark.parametrize("active", ["off", 0, "false", "yes"], ids=repr)
async def test_an_emitter_state_that_is_not_a_boolean_is_not_turned_into_an_open_zone(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, active: Any
) -> None:
    link, _runtime = trv_zone(hass, is_device_active=active)
    raw = read_zone(hass, link, now_is(freezer))
    assert raw.device_active is not True
    assert opening_of(raw) is not True


async def test_an_open_trv_zone_with_an_unavailable_climate_stays_open_but_unknown_underlyings(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """The rule is only for the opening: unknown underlyings are reported as before, and the
    core decides on them only where the zone is not open."""
    link, _runtime = trv_zone(
        hass,
        underlying_diagnostics=(
            FakeUnderlying(observed_hvac_mode="heat"),
            FakeUnderlying(observed_hvac_mode="heat", is_available=False),
        ),
    )
    raw = read_zone(hass, link, now_is(freezer))
    assert raw.device_active is True
    assert raw.underlyings_unknown is True
    assert opening_of(raw) is True


async def test_a_closed_trv_zone_with_an_unavailable_climate_is_unknown(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, _runtime = trv_zone(
        hass,
        hvac_action="idle",
        underlying_diagnostics=(FakeUnderlying(observed_hvac_mode="heat", is_available=False),),
    )
    raw = read_zone(hass, link, now_is(freezer))
    assert raw.device_active is False
    assert raw.underlyings_unknown is True
    assert opening_of(raw) is None


async def test_the_trv_rule_reads_nothing_but_vts_api(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, _runtime = trv_zone(hass)
    now = now_is(freezer)
    looked_up: list[str] = []

    def refuse(self: StateMachine, entity_id: str) -> Any:
        looked_up.append(entity_id)
        raise RuntimeError("states broken")

    with patch.object(StateMachine, "get", refuse):
        raw = read_zone(hass, link, now)
    assert looked_up == []
    assert raw.device_active is True


# --- read_zone: the whole reading as the core's input ---------------------------------------------


async def test_a_well_formed_zone_reads_as_a_known_heating_zone(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, _runtime = zone(hass, entry_infos=infos(safety_delay_min=60))
    now = now_is(freezer)
    result = read(read_zone(hass, link, now))
    assert result.problem is None
    assert result.given.heating_allowed is True
    assert result.given.window_open is False
    assert result.given.fresh is True
    assert result.given.demand == 0.4
    assert result.given.cycle_s == 600.0
    assert result.given.opening is False


@pytest.mark.parametrize("current", [None, ABSENT], ids=repr)
async def test_a_zone_without_a_temperature_yet_is_not_ready(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, current: Any
) -> None:
    """VT's readiness is the temperature being known: no current temperature, not ready."""
    link, _runtime = zone(hass, current_temperature=current)
    now = now_is(freezer)
    result = read(read_zone(hass, link, now))
    assert result.problem in (Problem.NOT_READY, Problem.READ_ERROR)
    assert result.given.fresh is not True


async def test_a_zone_whose_sensor_went_silent_is_stale(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    link, runtime = zone(hass, entry_infos=infos(safety_delay_min=60))
    now = now_is(freezer)
    runtime.last_temperature_measure = now - timedelta(seconds=3601)
    result = read(read_zone(hass, link, now))
    assert result.problem is Problem.STALE
    runtime.last_temperature_measure = now - timedelta(seconds=3500)
    assert read(read_zone(hass, link, now)).problem is None


def aged(hass: HomeAssistant, freezer: FrozenDateTimeFactory, delay: Any, age_s: float) -> Any:
    """What the core makes of a zone whose VT safety delay is ``delay`` (minutes, as VT's
    configuration holds it) and whose temperature is ``age_s`` seconds old (negative: from the
    future), read through VT's runtime."""
    link, runtime = zone(hass, entry_infos=infos(safety_delay_min=delay))
    now = now_is(freezer)
    runtime.last_temperature_measure = now - timedelta(seconds=age_s)
    return read(read_zone(hass, link, now))


@pytest.mark.parametrize("minutes", [1, 5, 60, 180, 1440, 100_000], ids=lambda m: f"{m}min")
async def test_vts_safety_delay_for_the_zone_is_the_limit_exactly_and_uncut(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, minutes: int
) -> None:
    """Whatever finite size VT's delay has — a minute, a day, a hundred thousand minutes — a
    temperature is fresh up to it and stale just beyond it: no cap, no floor."""
    limit = minutes * 60.0
    fresh = aged(hass, freezer, minutes, limit)
    assert fresh.given.fresh is True
    assert fresh.problem is None
    assert fresh.stale_limit_s == limit
    assert fresh.delay_missing is False
    stale = aged(hass, freezer, minutes, limit + 1.0)
    assert stale.given.fresh is False
    assert stale.problem is Problem.STALE


@pytest.mark.parametrize(
    "delay",
    [
        ABSENT,
        None,
        0,
        0.0,
        -1,
        -60.0,
        "60",
        "soon",
        True,
        False,
        math.nan,
        math.inf,
        -math.inf,
        10**400,
        1e307,
        [60],
        {"minutes": 60},
    ],
    ids=repr,
)
async def test_a_safety_delay_vt_does_not_give_is_the_plugins_own_limit_and_is_told_missing(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, delay: Any
) -> None:
    """Negative: none, zero, negative, text, a bool, NaN, infinity, a number too large — the limit
    is the plugin's own (``NO_SAFETY_DELAY_S``), never the wrong value, and the reading says the
    delay is missing so the one repair for the house can be raised."""
    values = {} if delay is ABSENT else {"safety_delay_min": delay}
    link, runtime = zone(hass, entry_infos=infos(**values))
    now = now_is(freezer)
    runtime.last_temperature_measure = now - timedelta(seconds=NO_SAFETY_DELAY_S - 1.0)
    inside = read(read_zone(hass, link, now))
    assert inside.delay_missing is True
    assert inside.stale_limit_s == NO_SAFETY_DELAY_S
    assert inside.given.fresh is True
    runtime.last_temperature_measure = now - timedelta(seconds=NO_SAFETY_DELAY_S + 1.0)
    outside = read(read_zone(hass, link, now))
    assert outside.delay_missing is True
    assert outside.given.fresh is False
    assert outside.problem is Problem.STALE


@pytest.mark.parametrize("infos_value", [None, 5, "text", [1, 2], RuntimeError("broken")], ids=repr)
async def test_a_configuration_that_cannot_be_read_says_nothing_of_the_delay(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, infos_value: Any
) -> None:
    """Negative: VT's configuration unreadable is not "no delay": the delay is unknown (no repair
    from it), while the zone is judged by the plugin's own limit."""
    link, runtime = zone(hass, entry_infos=infos_value)
    now = now_is(freezer)
    runtime.last_temperature_measure = now - timedelta(seconds=30)
    result = read(read_zone(hass, link, now))
    assert result.delay_missing is None
    assert result.stale_limit_s == NO_SAFETY_DELAY_S
    assert result.given.fresh is True


@pytest.mark.parametrize("mode", ["off", "sleep", "cool"])
@pytest.mark.parametrize("delay", [60, None], ids=["given", "missing"])
async def test_a_zone_that_does_not_heat_still_tells_whether_its_delay_is_missing(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, mode: str, delay: Any
) -> None:
    """The repair counts the zones switched off too: the value comes from VT's central settings."""
    link, _runtime = zone(
        hass,
        vtherm_hvac_mode=mode,
        requested_hvac_mode=mode,
        entry_infos=infos(safety_delay_min=delay),
    )
    result = read(read_zone(hass, link, now_is(freezer)))
    assert result.given.heating_allowed is False
    assert result.delay_missing is (delay is None)


async def test_an_unlinked_zone_whose_configuration_was_not_read_has_no_delay_verdict(
    hass: HomeAssistant,
) -> None:
    assert read(read_zone(hass, None, NOW)).delay_missing is None


@pytest.mark.parametrize(
    ("minutes", "ahead_min", "fresh"),
    [(180, 30, True), (180, 61, False), (10, 9, True), (10, 11, False)],
    ids=["180+30", "180+61", "10+9", "10+11"],
)
async def test_a_temperature_dated_in_the_future_is_trusted_no_further_than_the_limit_or_an_hour(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    minutes: int,
    ahead_min: int,
    fresh: bool,
) -> None:
    """Negative: clocks out of step. Fresh up to the smaller of the limit and one hour ahead, so a
    long delay does not also trust a wrong clock for a day."""
    result = aged(hass, freezer, minutes, -ahead_min * 60.0)
    assert result.given.fresh is fresh
    assert result.problem is (None if fresh else Problem.STALE)


async def test_a_zone_in_vts_safety_off_is_off_with_its_problem_kept(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """VT switched the zone off by its safety: it asks for nothing (off), and the repair for
    safety stays (the problem)."""
    link, _runtime = zone(
        hass,
        vtherm_hvac_mode="off",
        requested_hvac_mode="heat",
        hvac_off_reason="hvac_off_safety_detection",
    )
    now = now_is(freezer)
    result = read(read_zone(hass, link, now))
    assert result.problem is Problem.SAFETY
    assert result.given.heating_allowed is False
    assert result.given.window_open is False
    assert result.given.fresh is True


async def test_an_old_outdoor_temperature_is_no_input_at_all(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """VT's outdoor reading is not a property the plugin asks for: a runtime that cannot give it
    reads the same, with no problem."""

    class NoOutdoor(FakeRuntime):
        @property
        def current_outdoor_temperature(self) -> float | None:
            raise AssertionError("the outdoor temperature must not be read")

        @property
        def last_ext_temperature_measure(self) -> datetime | None:
            raise AssertionError("the outdoor temperature's clock must not be read")

    runtime = NoOutdoor(
        hass, entry_infos=infos(), last_temperature_measure=NOW - timedelta(seconds=90)
    )
    link = ZoneLink(hass, runtime)
    now = now_is(freezer)
    raw = read_zone(hass, link, now)
    assert_baseline(raw)
    assert read(raw).problem is None


# --- nothing is written ---------------------------------------------------------------------------


async def test_reading_writes_nothing(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    add_vt_entry(hass, "z1")
    link, _runtime = zone(hass, entry_infos=infos(last_seen_temperature_sensor_entity_id=LAST_SEEN))
    now = now_is(freezer)
    set_state(hass, LAST_SEEN, "seen")
    before = {s.entity_id: (s.state, dict(s.attributes)) for s in hass.states.async_all()}
    own = {LINKS_KEY, NOTIFY_KEY}
    data_before = set(hass.data) - own
    for _ in range(3):
        vt_zones(hass)
        read_zone(hass, link, now)
        read_zone(hass, None, now)
        links(hass)
        links_token(hass)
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


async def test_a_registry_that_cannot_be_read_still_gives_the_links_climate(
    hass: HomeAssistant,
) -> None:
    add_link(hass, "z1", entity_id="climate.test_from_the_link")
    with _registry_failure("registry"):
        assert climate_entity_id(hass, "z1") == "climate.test_from_the_link"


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
