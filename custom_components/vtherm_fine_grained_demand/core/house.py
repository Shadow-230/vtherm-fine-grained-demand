"""The house's decision: does the boiler heat?

The rooms' requests are weighted and summed (G36's importance multiplier); the boiler starts once
the sum exceeds ``ignores`` (G36), or once Σ(power × demand) reaches ``power_on_w`` (VT's power
criterion, kept, with ``power_off_w`` below it). It stops only after ``off_debounce_s`` without
either (G36), and never before ``min_burn_s``; once stopped it rests ``min_off_s``.

Hard limits: VT stopped ends the burn at once, minimum burn or not. When the plugin cannot judge —
VT's own state unknown, no room it can read, no usable clock, wrong parameters — it answers
"defer": VT's own thresholds decide, the safety net the installer sets.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from .params import HouseParams, house_errors
from .room import Block, RoomResult, demand_of

UNREADABLE = frozenset({Block.BAD_PARAMS, Block.NO_CLOCK, Block.STALE, Block.NO_DATA})
"""A room blocked for these is unknown; a room that is off or has its window open is known not
to need heat."""


class Outcome(StrEnum):
    """The plugin's answer to VT."""

    HEAT = "heat"
    IDLE = "idle"
    DEFER = "defer"
    """VT decides on its own thresholds."""


class HouseReason(StrEnum):
    """Why the answer is what it is."""

    REQUESTS = "requests"
    POWER = "power"
    DEBOUNCE = "debounce"
    MIN_BURN = "min_burn"
    MIN_OFF = "min_off"
    NO_REQUESTS = "no_requests"
    VT_STOPPED = "vt_stopped"
    VT_UNKNOWN = "vt_unknown"
    NO_ROOM_DATA = "no_room_data"
    NO_CLOCK = "no_clock"
    BAD_PARAMS = "bad_params"


@dataclass(frozen=True, slots=True)
class RoomCall:
    """One room as the house sees it."""

    level: object
    """0–3, from the room's request."""
    weight: object
    """The room's weight, 0–3."""
    readable: object
    """True when the plugin knows the room's state."""
    demand: object
    """The room's demand 0–1, for the power criterion."""
    power_w: object
    """The room's emitter power in watts, for the power criterion."""


@dataclass(frozen=True, slots=True)
class HouseInput:
    rooms: Sequence[RoomCall]
    heating_allowed: object
    """True when VT lets the house heat (not stopped, central mode not off); False when it does
    not; anything else is unknown."""


@dataclass(frozen=True, slots=True)
class HouseState:
    heating: bool = False
    since: float | None = None
    """When the boiler last started or stopped; None: unknown, no minimum time owed."""
    quiet_since: float | None = None
    """While heating: since when nothing asks for it."""


@dataclass(frozen=True, slots=True)
class Decision:
    outcome: Outcome
    reason: HouseReason
    weighted: float
    power_w: float
    state: HouseState


def call_of(result: RoomResult, weight: float, power_w: object = None) -> RoomCall:
    """The house's view of a room's request."""
    return RoomCall(
        level=result.level,
        weight=weight,
        readable=result.blocked not in UNREADABLE,
        demand=result.demand,
        power_w=power_w,
    )


def _finite(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def _weighted(call: RoomCall) -> float:
    level, weight = call.level, _finite(call.weight)
    if isinstance(level, bool) or not isinstance(level, int) or not 0 <= level <= 3:
        return 0.0
    if weight is None or not 0.0 <= weight <= 3.0:
        return 0.0
    return weight * level


def _power(call: RoomCall) -> float:
    demand, power = demand_of(call.demand), _finite(call.power_w)
    if demand is None or power is None or power < 0.0:
        return 0.0
    return power * demand


def _elapsed(since: float | None, now: float, at_least: float) -> bool:
    """Whether ``at_least`` seconds have passed since ``since``; True when nothing is known."""
    return since is None or now - since >= at_least


def decide(state: HouseState, given: HouseInput, params: HouseParams, now: object) -> Decision:
    """The plugin's answer at ``now`` (seconds, any monotonic origin), from its previous state."""
    if house_errors(params):
        return Decision(Outcome.DEFER, HouseReason.BAD_PARAMS, 0.0, 0.0, state)
    clock = _finite(now)
    if clock is None:
        return Decision(Outcome.DEFER, HouseReason.NO_CLOCK, 0.0, 0.0, state)

    # A clock that went back restarts the timers: never a negative time, never one owed forever.
    since = state.since if state.since is None or state.since <= clock else clock
    quiet = state.quiet_since if state.quiet_since is None or state.quiet_since <= clock else clock

    readable = [call for call in given.rooms if call.readable is True]
    weighted = sum(_weighted(call) for call in readable)
    power = sum(_power(call) for call in readable)

    if given.heating_allowed is False:
        stopped = HouseState(False, clock if state.heating else since, None)
        return Decision(Outcome.IDLE, HouseReason.VT_STOPPED, weighted, power, stopped)
    if given.heating_allowed is not True:
        kept = HouseState(state.heating, since, None)
        return Decision(Outcome.DEFER, HouseReason.VT_UNKNOWN, weighted, power, kept)
    if not readable:
        kept = HouseState(state.heating, since, None)
        return Decision(Outcome.DEFER, HouseReason.NO_ROOM_DATA, weighted, power, kept)

    asked = weighted > params.ignores
    on_power = params.power_on_w is not None and power >= params.power_on_w
    keep_power = params.power_off_w is not None and power >= params.power_off_w
    why = HouseReason.REQUESTS if asked else HouseReason.POWER

    if not state.heating:
        if not (asked or on_power):
            return Decision(
                Outcome.IDLE,
                HouseReason.NO_REQUESTS,
                weighted,
                power,
                HouseState(False, since, None),
            )
        if not _elapsed(since, clock, params.min_off_s):
            return Decision(
                Outcome.IDLE, HouseReason.MIN_OFF, weighted, power, HouseState(False, since, None)
            )
        return Decision(Outcome.HEAT, why, weighted, power, HouseState(True, clock, None))

    if asked or keep_power:
        return Decision(Outcome.HEAT, why, weighted, power, HouseState(True, since, None))
    quiet = clock if quiet is None else quiet
    if not _elapsed(quiet, clock, params.off_debounce_s):
        return Decision(
            Outcome.HEAT, HouseReason.DEBOUNCE, weighted, power, HouseState(True, since, quiet)
        )
    if not _elapsed(since, clock, params.min_burn_s):
        return Decision(
            Outcome.HEAT, HouseReason.MIN_BURN, weighted, power, HouseState(True, since, quiet)
        )
    return Decision(
        Outcome.IDLE, HouseReason.NO_REQUESTS, weighted, power, HouseState(False, clock, None)
    )
