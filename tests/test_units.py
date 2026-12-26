"""The unit temperature differences are shown in (plan-0.1-j, J.1 ``units.py`` and C).

Written from the plan, not from the code: the unit is Home Assistant's, read in one place; a
difference is converted without an offset; the numbers of the "When to heat" example come with their
unit and the decimal mark of the language. No test names a default's number: the gap is the core's
default read at run time, or the default is patched.
"""

from __future__ import annotations

import math
import re
from types import SimpleNamespace
from typing import Any

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.util.unit_system import METRIC_SYSTEM, US_CUSTOMARY_SYSTEM

from custom_components.vtherm_fine_grained_demand import units as units_module
from custom_components.vtherm_fine_grained_demand.core.params import ZoneParams
from custom_components.vtherm_fine_grained_demand.options import CELSIUS, FAHRENHEIT, Degrees
from custom_components.vtherm_fine_grained_demand.units import degrees_of, example, number_text

NUMBER = re.compile(r"-?\d+(?:[.,]\d+)?")


def parse(text: str) -> float:
    """The number in ``"0,3 °C"`` or ``"21 °C"``, whatever the decimal mark."""
    found = NUMBER.match(text)
    assert found is not None, text
    return float(found.group().replace(",", "."))


def fake_hass(unit: Any) -> Any:
    """A stand-in with only what the function may read: the temperature unit of the config."""
    return SimpleNamespace(config=SimpleNamespace(units=SimpleNamespace(temperature_unit=unit)))


# --- the names of the module ----------------------------------------------------------------------


def test_the_module_offers_the_two_units_the_options_define() -> None:
    assert units_module.CELSIUS is CELSIUS
    assert units_module.FAHRENHEIT is FAHRENHEIT
    assert units_module.Degrees is Degrees
    assert set(units_module.__all__) == {
        "CELSIUS",
        "FAHRENHEIT",
        "Degrees",
        "degrees_of",
        "example",
        "number_text",
    }


# --- degrees_of -----------------------------------------------------------------------------------


async def test_a_metric_installation_shows_celsius(hass: HomeAssistant) -> None:
    hass.config.units = METRIC_SYSTEM
    assert degrees_of(hass) is CELSIUS


async def test_a_us_installation_shows_fahrenheit(hass: HomeAssistant) -> None:
    hass.config.units = US_CUSTOMARY_SYSTEM
    assert degrees_of(hass) is FAHRENHEIT


def test_the_unit_is_read_every_time_not_remembered() -> None:
    """The user may change the unit in Home Assistant while the plugin runs."""
    fake = fake_hass("°C")
    assert degrees_of(fake) is CELSIUS
    fake.config.units.temperature_unit = "°F"
    assert degrees_of(fake) is FAHRENHEIT
    fake.config.units.temperature_unit = "°C"
    assert degrees_of(fake) is CELSIUS


@pytest.mark.parametrize(
    "unit",
    ["K", "kelvin", "°f", "F", "fahrenheit", "°C ", "", None, 5, 1.8, True, [], ("°F",), math.nan],
    ids=repr,
)
def test_a_unit_that_is_not_fahrenheit_is_celsius_the_cautious_unit(unit: Any) -> None:
    """Negative: unknown, absent or wrongly typed setting: Celsius, no crash."""
    assert degrees_of(fake_hass(unit)) is CELSIUS


@pytest.mark.parametrize(
    "hass_like",
    [
        SimpleNamespace(),
        SimpleNamespace(config=SimpleNamespace()),
        SimpleNamespace(config=SimpleNamespace(units=SimpleNamespace())),
        SimpleNamespace(config=SimpleNamespace(units=None)),
        SimpleNamespace(config=None),
    ],
    ids=["no-config", "no-units", "no-unit", "units-none", "config-none"],
)
def test_a_home_assistant_without_the_setting_is_celsius(hass_like: Any) -> None:
    assert degrees_of(hass_like) is CELSIUS


# --- number_text ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "unit", "language", "text"),
    [
        (0.36, "°F", "pl", "0,36 °F"),
        (0.36, "°F", "en", "0.36 °F"),
        (2, "°C", "en", "2 °C"),
        (2.0, "°C", "en", "2 °C"),
        (2.0, "°C", "pl", "2 °C"),
        (0.3, "°C", "pl", "0,3 °C"),
        (0.3, "°C", "en", "0.3 °C"),
        (-0.9, "°F", "en", "-0.9 °F"),
        (-0.9, "°F", "pl", "-0,9 °F"),
        (3.6, "°F", "pl", "3,6 °F"),
        (70, "°F", "en", "70 °F"),
        (1234.5, "W", "en", "1234.5 W"),
        (0.05, "°C", "en", "0.05 °C"),
    ],
    ids=lambda value: str(value),
)
def test_a_number_with_its_unit_and_the_languages_decimal_mark(
    value: float, unit: str, language: str, text: str
) -> None:
    assert number_text(value, unit, language) == text


@pytest.mark.parametrize("language", ["pl", "PL", "pl-PL", "pl_PL", "Pl-pl", "PL_pl"])
def test_every_spelling_of_polish_writes_a_comma(language: str) -> None:
    assert number_text(0.3, "°C", language) == "0,3 °C"


@pytest.mark.parametrize("language", ["en", "en-GB", "en_US", "de", "fr", "", "plx", "xpl", "p"])
def test_other_languages_write_a_point(language: str) -> None:
    """The plugin's texts are English and Polish: any other language reads as English."""
    assert number_text(0.3, "°C", language) == "0.3 °C"


@pytest.mark.parametrize("language", [None, 5, 1.5, True, [], ("pl",), b"pl"], ids=repr)
def test_a_language_that_is_no_text_writes_a_point_and_does_not_raise(language: Any) -> None:
    assert number_text(0.3, "°C", language) == "0.3 °C"


def test_no_unit_gives_the_bare_number_without_a_trailing_space() -> None:
    assert number_text(2.5, "", "en") == "2.5"
    assert number_text(2.5, "", "pl") == "2,5"
    assert number_text(7, "", "en") == "7"


@pytest.mark.parametrize(
    ("value", "text"),
    [
        (0.0, "0"),
        (-0.0, "0"),
        (10.0, "10"),
        (100.0, "100"),
        (0.1, "0.1"),
        (0.30000000000000004, "0.3"),  # a float's noise is not shown
        (1e-9, "0"),
        (-1e-9, "0"),
        (0.123456789, "0.123457"),
        (1e6, "1000000"),
    ],
    ids=lambda value: str(value),
)
def test_no_trailing_zeros_no_negative_zero_and_no_float_noise(value: float, text: str) -> None:
    assert number_text(value, "", "en") == text
    assert number_text(value, "x", "en") == f"{text} x"


@pytest.mark.parametrize(
    "value",
    [math.nan, math.inf, -math.inf, True, False, "2", "", None, [], (1,), {}, 10**400, -(10**400)],
    ids=repr,
)
def test_a_value_that_is_no_finite_number_gives_an_empty_text(value: Any) -> None:
    """Negative: NaN, infinities, a bool, text, nothing, a whole number too large for a float: an
    empty text, never a crash and never "nan" or "True" in a sentence."""
    assert number_text(value, "°C", "en") == ""
    assert number_text(value, "", "pl") == ""


def test_the_empty_text_has_no_unit_either() -> None:
    """So a sentence is never "°C" alone."""
    assert number_text(math.nan, "°C", "en") == ""
    assert "°" not in number_text(math.inf, "°C", "en")


@pytest.mark.parametrize("value", [1, 2.5, -3, 0])
def test_an_integer_and_a_float_of_the_same_value_read_the_same(value: float) -> None:
    assert number_text(value, "°C", "en") == number_text(float(value), "°C", "en")


# --- example --------------------------------------------------------------------------------------


@pytest.mark.parametrize("degrees", [CELSIUS, FAHRENHEIT], ids=["celsius", "fahrenheit"])
@pytest.mark.parametrize("language", ["en", "pl"])
def test_the_example_has_the_three_numbers_each_with_its_unit(
    degrees: Degrees, language: str
) -> None:
    found = example(degrees, language)
    assert set(found) == {"gap", "setpoint", "from"}
    for value in found.values():
        assert isinstance(value, str)
        assert value.endswith(f" {degrees.symbol}"), value
        assert NUMBER.match(value)


def test_the_example_setpoint_is_a_plain_room_temperature_in_each_unit() -> None:
    assert example(CELSIUS, "en")["setpoint"] == "21 °C"
    assert example(FAHRENHEIT, "en")["setpoint"] == "70 °F"


@pytest.mark.parametrize("degrees", [CELSIUS, FAHRENHEIT], ids=["celsius", "fahrenheit"])
def test_the_gap_is_the_default_cold_zone_shortfall_in_the_shown_unit(degrees: Degrees) -> None:
    gap = parse(example(degrees, "en")["gap"])
    assert gap == pytest.approx(ZoneParams().wait_on_k * degrees.per_k, abs=0.005)


@pytest.mark.parametrize("degrees", [CELSIUS, FAHRENHEIT], ids=["celsius", "fahrenheit"])
def test_the_example_counts_from_the_setpoint_less_the_gap(degrees: Degrees) -> None:
    found = example(degrees, "en")
    assert parse(found["from"]) == pytest.approx(
        parse(found["setpoint"]) - parse(found["gap"]), abs=0.005
    )


@pytest.mark.parametrize("degrees", [CELSIUS, FAHRENHEIT], ids=["celsius", "fahrenheit"])
def test_the_example_shows_at_most_two_decimals(degrees: Degrees) -> None:
    for value in example(degrees, "en").values():
        digits = NUMBER.match(value)
        assert digits is not None
        assert len(digits.group().partition(".")[2]) <= 2, value


def test_the_example_follows_the_decimal_mark_of_the_language() -> None:
    english = example(FAHRENHEIT, "en")
    polish = example(FAHRENHEIT, "pl")
    assert {key: value.replace(".", ",") for key, value in english.items()} == polish
    assert "," not in "".join(english.values())
    # the gap is not a whole number in either unit, so the comma shows
    assert "," in polish["gap"] or "," in polish["from"]


def test_the_example_in_fahrenheit_is_the_celsius_example_times_one_point_eight() -> None:
    celsius = example(CELSIUS, "en")
    fahrenheit = example(FAHRENHEIT, "en")
    assert parse(fahrenheit["gap"]) == pytest.approx(parse(celsius["gap"]) * 1.8, abs=0.01)


def test_the_example_follows_a_changed_default(monkeypatch: pytest.MonkeyPatch) -> None:
    """The simulation changes the default in ``core/params.py`` only: the example follows."""
    patched = ZoneParams().wait_on_k + 0.2
    monkeypatch.setattr(units_module, "ZoneParams", lambda: SimpleNamespace(wait_on_k=patched))
    assert parse(example(CELSIUS, "en")["gap"]) == pytest.approx(patched, abs=0.005)
    assert parse(example(FAHRENHEIT, "en")["gap"]) == pytest.approx(patched * 1.8, abs=0.005)


def test_an_unknown_unit_gets_a_plain_setpoint_in_it_and_the_three_keys() -> None:
    """A unit the plugin does not know (a future one): no crash, three keys, the unit's symbol."""
    odd = Degrees(per_k=2.0, symbol="°X", step=0.1)
    found = example(odd, "en")
    assert set(found) == {"gap", "setpoint", "from"}
    assert all(value.endswith(" °X") for value in found.values())
    assert parse(found["setpoint"]) == pytest.approx(21.0 * 2.0)
    assert parse(found["gap"]) == pytest.approx(ZoneParams().wait_on_k * 2.0, abs=0.005)


@pytest.mark.parametrize("language", [None, 5, "", "xx"], ids=repr)
def test_the_example_with_a_strange_language_is_english_and_does_not_raise(language: Any) -> None:
    assert example(CELSIUS, language) == example(CELSIUS, "en")
