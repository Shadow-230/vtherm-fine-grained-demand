"""One zone's request for heat. A zone is one VT thermostat.

A zone asks (level 1) once its demand — the valve opening or the duty, 0–1 — reaches
``request_on``, and keeps asking until it falls below ``request_off`` (ASHRAE Guideline 36). The
valve alone is not enough (VT #2345: a cold zone held at 19 % beside warm zones at 23 %): a zone
short of its setpoint by ``wait_shortfall_k`` for ``wait_s`` asks whatever its valve — the bounded
wait. A larger shortfall held ``level_s`` asks twice or three times (G36's grades), released below
its threshold less ``level_release_k``.

Hard limits end a request at once and clear every timer: the zone off, its window open, its data
stale, nothing known of it, no usable clock, wrong parameters. A value of the wrong type, out of
range, NaN or infinite is unknown — never read as a full valve or a cold zone.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from enum import StrEnum

from .params import ZoneParams, zone_errors

LOWEST_C = -40.0
HIGHEST_C = 60.0


class Block(StrEnum):
    """Why a zone cannot ask at all."""

    BAD_PARAMS = "bad_params"
    NO_CLOCK = "no_clock"
    ZONE_OFF = "zone_off"
    WINDOW_OPEN = "window_open"
    STALE = "stale"
    NO_DATA = "no_data"


class Reason(StrEnum):
    """Why a zone asks."""

    NONE = "none"
    DEMAND = "demand"
    WAITED = "waited"
    SHORTFALL = "shortfall"


@dataclass(frozen=True, slots=True)
class ZoneInput:
    """What is known of a zone at one moment, as read from VT (P4)."""

    heating_allowed: object
    """True when VT lets the zone heat (heat mode, not stopped by VT); anything else blocks."""
    window_open: object
    """False when the window is shut; anything else blocks."""
    fresh: object
    """True when the data are recent; anything else blocks."""
    demand: object
    """The valve opening or the duty, 0–1."""
    current: object
    """The zone's temperature, °C."""
    target: object
    """Its setpoint, °C."""


@dataclass(frozen=True, slots=True)
class ZoneState:
    """What a zone carries from one step to the next."""

    requesting: bool = False
    wait_since: float | None = None
    level2_since: float | None = None
    level3_since: float | None = None
    level: int = 0


@dataclass(frozen=True, slots=True)
class ZoneResult:
    """A zone's request at one moment, with why, and the state for the next step."""

    level: int
    reason: Reason
    blocked: Block | None
    demand: float | None
    shortfall: float | None
    waiting_s: float
    state: ZoneState


def _finite(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def demand_of(value: object) -> float | None:
    """A demand 0–1; None for anything else, a percentage given as 45 included."""
    number = _finite(value)
    return number if number is not None and 0.0 <= number <= 1.0 else None


def temperature_of(value: object) -> float | None:
    """A plausible zone temperature or setpoint in °C; None for anything else."""
    number = _finite(value)
    return number if number is not None and LOWEST_C <= number <= HIGHEST_C else None


def _since(previous: float | None, holds: bool, now: float) -> float | None:
    """A timer's start: kept while its condition holds, restarted if the clock went back."""
    if not holds:
        return None
    if previous is None or previous > now:
        return now
    return previous


def _blocked(block: Block, demand: float | None, shortfall: float | None) -> ZoneResult:
    return ZoneResult(0, Reason.NONE, block, demand, shortfall, 0.0, ZoneState())


def step_zone(state: ZoneState, given: ZoneInput, params: ZoneParams, now: object) -> ZoneResult:
    """The zone's request at ``now`` (seconds, any monotonic origin), from its previous state."""
    demand = demand_of(given.demand)
    current, target = temperature_of(given.current), temperature_of(given.target)
    shortfall = target - current if current is not None and target is not None else None
    if zone_errors(params):
        return _blocked(Block.BAD_PARAMS, demand, shortfall)
    clock = _finite(now)
    if clock is None:
        return _blocked(Block.NO_CLOCK, demand, shortfall)
    if given.heating_allowed is not True:
        return _blocked(Block.ZONE_OFF, demand, shortfall)
    if given.window_open is not False:
        return _blocked(Block.WINDOW_OPEN, demand, shortfall)
    if given.fresh is not True:
        return _blocked(Block.STALE, demand, shortfall)
    if demand is None and shortfall is None:
        return _blocked(Block.NO_DATA, demand, shortfall)

    if demand is None:
        requesting = False
    elif state.requesting:
        requesting = demand >= params.request_off
    else:
        requesting = demand >= params.request_on

    short = shortfall if shortfall is not None else -math.inf
    wait_since = _since(state.wait_since, short >= params.wait_shortfall_k, clock)
    waiting_s = clock - wait_since if wait_since is not None else 0.0
    waited = waiting_s >= params.wait_s

    level2_since = _since(state.level2_since, short >= params.level2_shortfall_k, clock)
    level3_since = _since(state.level3_since, short >= params.level3_shortfall_k, clock)

    def held(level: int, threshold: float, since: float | None) -> bool:
        reached = since is not None and clock - since >= params.level_s
        kept = state.level >= level and short >= threshold - params.level_release_k
        return reached or kept

    if held(3, params.level3_shortfall_k, level3_since):
        level, reason = 3, Reason.SHORTFALL
    elif held(2, params.level2_shortfall_k, level2_since):
        level, reason = 2, Reason.SHORTFALL
    elif requesting:
        level, reason = 1, Reason.DEMAND
    elif waited:
        level, reason = 1, Reason.WAITED
    else:
        level, reason = 0, Reason.NONE

    new_state = replace(
        state,
        requesting=requesting,
        wait_since=wait_since,
        level2_since=level2_since,
        level3_since=level3_since,
        level=level,
    )
    return ZoneResult(level, reason, None, demand, shortfall, waiting_s, new_state)
