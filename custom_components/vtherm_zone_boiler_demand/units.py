"""The unit temperature differences are shown in: Home Assistant's, at the edges only.

Inside the plugin (the core, the options, the diagnostics, the simulator) a difference of
temperature is kelvin. The forms, the entities and the tiles show it in the unit of the Home
Assistant installation, a difference converted without an offset (1 K is 1.8 °F, no 32). This
module is the one place that reads the unit from Home Assistant and writes numbers for people:

- ``degrees_of(hass)``: the ``Degrees`` value the forms (``options.py``, which stays pure) take;
- ``number_text(value, unit, language)``: a number with its unit, the decimal mark of the language;
- ``example(degrees, language, house)``: the numbers of the examples on the page "Home", in the
  user's unit.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Final

from homeassistant.const import UnitOfTemperature

from .core.params import HouseParams, Way, least_value
from .options import CELSIUS, FAHRENHEIT, Degrees

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

__all__ = ["CELSIUS", "FAHRENHEIT", "Degrees", "degrees_of", "example", "number_text"]

_EXAMPLE_SETPOINT: Final = {CELSIUS.symbol: 21.0, FAHRENHEIT.symbol: 70.0}
"""The setpoint of the example in each unit: a plain room temperature."""
_COMMA_LANGUAGES: Final = ("pl",)
"""The languages of the plugin's texts that write a decimal comma."""


def degrees_of(hass: HomeAssistant) -> Degrees:
    """The unit of the installation: ``FAHRENHEIT`` for °F, ``CELSIUS`` for anything else (the
    cautious unit when the setting is unknown). Never raises."""
    try:
        unit = hass.config.units.temperature_unit
    except AttributeError:
        return CELSIUS
    return FAHRENHEIT if unit == UnitOfTemperature.FAHRENHEIT else CELSIUS


def _comma(language: object) -> bool:
    """Whether texts in ``language`` write a decimal comma (the language's first part: ``pl`` for
    ``pl`` or ``pl-PL``)."""
    if not isinstance(language, str):
        return False
    return language.lower().replace("_", "-").split("-")[0] in _COMMA_LANGUAGES


def number_text(value: float, unit: str, language: str) -> str:
    """A number with its unit, the way a person reads it: no trailing zeros, the decimal mark of
    ``language``, a space before the unit (none when ``unit`` is empty). ``(0.36, "°F", "pl")`` is
    ``"0,36 °F"``, ``(2, "°C", "en")`` is ``"2 °C"``. A value that is no finite number gives an
    empty text. Never raises."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return ""
    try:
        number = float(value)
    except OverflowError:
        return ""
    if not math.isfinite(number):
        return ""
    text = f"{number:.6f}".rstrip("0").rstrip(".")
    if text in ("", "-0"):
        text = "0"
    if _comma(language):
        text = text.replace(".", ",")
    return f"{text} {unit}".strip()


def example(degrees: Degrees, language: str, house: HouseParams | None = None) -> dict[str, str]:
    """The numbers of the examples, each with its unit. From the plugin's defaults: the ``gap``
    below the setpoint (the limit by temperature), ``half`` of it, the ``setpoint``, the
    temperature ``from`` which the gap counts, the distance held ``apart`` and the request a zone
    by per cent is asked for (``ask``). From ``house``, the options on the page (else the
    defaults): the ``least`` shortage that counts. Always the seven keys."""
    defaults = HouseParams()

    def shown(kelvin: float) -> str:
        return number_text(round(kelvin * degrees.per_k, 2), degrees.symbol, language)

    gap = round(defaults.limit_k * degrees.per_k, 2)
    setpoint = _EXAMPLE_SETPOINT.get(degrees.symbol, 21.0 * degrees.per_k)
    start = round(setpoint - gap, 2)
    return {
        "gap": number_text(gap, degrees.symbol, language),
        "setpoint": number_text(setpoint, degrees.symbol, language),
        "from": number_text(start, degrees.symbol, language),
        "half": shown(defaults.limit_k / 2.0),
        "least": shown(least_value(house or defaults, Way.TEMPERATURE)),
        "apart": shown(defaults.apart_k),
        "ask": number_text(round(defaults.limit_pct * 100.0, 1), "%", language),
    }
