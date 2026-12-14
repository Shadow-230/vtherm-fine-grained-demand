"""The parameters of a room and of the house, with their cautious defaults and their checks.

The defaults are the draft values of plan-0.1, to be settled in the simulator (P3, O4, O5).
Times are in seconds, temperatures in kelvin of difference, demand as a fraction 0–1, power in
watts. A check names every field that is wrong; it never raises, whatever it is given.
"""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class RoomParams:
    """How one room asks for heat."""

    weight: float = 1.0
    """0: never asks; 1: a normal room; above 1: counts as more than one room."""
    request_on: float = 0.95
    """A room starts asking once its demand reaches this (ASHRAE Guideline 36)."""
    request_off: float = 0.10
    """…and stops once its demand falls below this."""
    wait_shortfall_k: float = 0.5
    """A room this far below its setpoint…"""
    wait_s: float = 1200.0
    """…for this long asks whatever its demand: the bounded wait."""
    level2_shortfall_k: float = 1.0
    """This far below its setpoint for ``level_s``: the room asks twice (G36's grades)."""
    level3_shortfall_k: float = 2.0
    """This far below for ``level_s``: three times."""
    level_s: float = 300.0
    level_release_k: float = 0.3
    """A level held is released once the shortfall falls this far below its threshold."""


@dataclass(frozen=True, slots=True)
class HouseParams:
    """How the rooms' requests become the boiler's call."""

    ignores: float = 0.0
    """The weighted requests must exceed this to start the boiler (G36's "ignores")."""
    off_debounce_s: float = 180.0
    """The boiler stops only after this long without requests (G36)."""
    min_burn_s: float = 120.0
    """Once lit, the boiler burns at least this long."""
    min_off_s: float = 180.0
    """Once stopped, the boiler rests at least this long."""
    power_on_w: float | None = None
    """VT's power criterion, kept: the boiler starts once Σ(power × demand) reaches this…"""
    power_off_w: float | None = None
    """…and may stop once it falls below this. Both None: the criterion is off."""
    rogue_share: float = 0.7
    """A room asking more than this share of ``rogue_window_s`` is flagged (G36)."""
    rogue_window_s: float = 3600.0


def _number(value: object) -> float | None:
    """The value as a finite number; None for anything else (bool, text, NaN, infinity)."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def _within(value: object, low: float, high: float) -> float | None:
    number = _number(value)
    return number if number is not None and low <= number <= high else None


def room_errors(params: RoomParams) -> list[str]:
    """The fields of ``params`` that are wrong, in their order; empty when all are right."""
    checks = {
        "weight": (0.0, 3.0),
        "request_on": (0.5, 1.0),
        "request_off": (0.0, 0.5),
        "wait_shortfall_k": (0.2, 2.0),
        "wait_s": (300.0, 3600.0),
        "level2_shortfall_k": (0.2, 5.0),
        "level3_shortfall_k": (0.2, 5.0),
        "level_s": (0.0, 3600.0),
        "level_release_k": (0.0, 2.0),
    }
    good = {name: _within(getattr(params, name), *limits) for name, limits in checks.items()}
    errors = [name for name, value in good.items() if value is None]
    on, off = good["request_on"], good["request_off"]
    if on is not None and off is not None and off >= on:
        errors.append("request_off")
    level2, level3 = good["level2_shortfall_k"], good["level3_shortfall_k"]
    if level2 is not None and level3 is not None and level3 <= level2:
        errors.append("level3_shortfall_k")
    release = good["level_release_k"]
    if level2 is not None and release is not None and release >= level2:
        errors.append("level_release_k")
    wait = good["wait_shortfall_k"]
    if wait is not None and level2 is not None and wait > level2:
        errors.append("wait_shortfall_k")
    return _ordered(errors)


def house_errors(params: HouseParams) -> list[str]:
    """The fields of ``params`` that are wrong, in their order; empty when all are right."""
    checks = {
        "ignores": (0.0, 5.0),
        "off_debounce_s": (0.0, 600.0),
        "min_burn_s": (0.0, 600.0),
        "min_off_s": (0.0, 1800.0),
        "rogue_share": (0.01, 1.0),
        "rogue_window_s": (60.0, 86400.0),
    }
    errors = [
        name for name, limits in checks.items() if _within(getattr(params, name), *limits) is None
    ]
    on, off = params.power_on_w, params.power_off_w
    if on is not None or off is not None:
        on_w = _within(on, 0.0, 1e6) if on is not None else None
        off_w = _within(off, 0.0, 1e6) if off is not None else None
        if on_w is None:
            errors.append("power_on_w")
        if off_w is None or (on_w is not None and off_w >= on_w):
            errors.append("power_off_w")
    return _ordered(errors)


def _ordered(errors: list[str]) -> list[str]:
    """Each field once, in the order the parameters list them."""
    order = list(RoomParams.__dataclass_fields__) + list(HouseParams.__dataclass_fields__)
    return sorted(set(errors), key=order.index)
