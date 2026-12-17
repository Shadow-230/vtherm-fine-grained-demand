"""The house's decision: does the boiler heat?

The zones' requests (1 full, ½ partial) are weighted and summed (G36's importance multiplier; a
weight of 2 lets a zone start the boiler alone). Not calling, the boiler is called once the sum
reaches ``call_on``; calling, the call goes on while the sum is above ``call_off``. With whole
weights and whole requests, ``call_on`` 1 is G36's "requests > ignores" with ignores 0; a single
partial request does not call.

A request counts only while its zone is really open — VT reports the zone's emitter active, held
the zone's opening delay — so the boiler is never called with every zone shut. VT's power
criterion is kept: Σ(power × demand) over the zones that are open, not blocked and short of their
setpoint turns it on once it stays at ``power_on_w`` or more for ``persist_s``, and off once it
stays below ``power_off_w`` for ``persist_s``. Whatever holds the call, it is dropped at once
while no open zone adds to the sum or the power; the power criterion's own state is kept through
its persistence, so the call resumes when a zone reopens. Where the call is withheld only for want
of an opening and the zones whose opening is unknown could decide it — held by the power
criterion with such a zone asking, or with their requests counted the sum would call — the plugin
cannot judge: "defer". Where they could not, "no opening" stands.

No minimum burn, no minimum rest, no delay before stopping: the boiler's run times are Smart
Boiler's or the boiler's own, not this plugin's.

Hard limits: VT stopped ends the call at once and clears the state. When the plugin cannot judge —
VT's own state unknown, no zone it can read, an unknown opening that would decide the call — it
answers "defer": VT's own thresholds decide, the safety net the installer sets. A defer shorter
than ``persist_s`` keeps the plugin's state; a longer one starts it afresh. No usable clock or
wrong parameters: "defer", state cleared. Every value is a draft until the simulator (P3).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, replace
from enum import StrEnum

from .params import HouseParams, house_errors
from .zone import Block, ZoneResult, demand_of

UNREADABLE = frozenset({Block.BAD_PARAMS, Block.NO_CLOCK, Block.STALE, Block.NO_DATA})
"""A zone blocked for these is unknown; a zone that is off or has its window open is known not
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
    HELD = "held"
    POWER = "power"
    NO_REQUESTS = "no_requests"
    NO_OPENING = "no_opening"
    VT_STOPPED = "vt_stopped"
    VT_UNKNOWN = "vt_unknown"
    NO_ZONE_DATA = "no_zone_data"
    NO_CLOCK = "no_clock"
    BAD_PARAMS = "bad_params"
    OPENING_UNKNOWN = "opening_unknown"


@dataclass(frozen=True, slots=True)
class ZoneCall:
    """One zone as the house sees it."""

    request: object
    """0, 0.5 or 1, from the zone's request."""
    weight: object
    """The zone's weight, 0–3."""
    readable: object
    """True when the plugin knows the zone's state."""
    open: object
    """True when the zone counts as open now."""
    opening_known: object
    """True when VT's verdict on the zone's opening is known."""
    power_demand: object
    """The zone's demand 0–1 for the power criterion, counted only while the zone is open."""
    power_w: object
    """The zone's emitter power in watts, for the power criterion."""


@dataclass(frozen=True, slots=True)
class HouseInput:
    zones: Sequence[ZoneCall]
    heating_allowed: object
    """True when VT lets the house heat (not stopped, central mode not off); False when it does
    not; anything else is unknown."""


@dataclass(frozen=True, slots=True)
class HouseState:
    heating: bool = False
    """Whether the last heat-or-idle answer was "heat": the pair ``call_on`` / ``call_off``."""
    power: bool = False
    """The power criterion's own state."""
    power_since: float | None = None
    """The power criterion's pending change."""
    deferred_since: float | None = None
    """The start of the current defer."""


@dataclass(frozen=True, slots=True)
class Decision:
    outcome: Outcome
    reason: HouseReason
    weighted: float
    power_w: float
    state: HouseState


def call_of(result: ZoneResult, weight: float, power_w: object = None) -> ZoneCall:
    """The house's view of a zone's request."""
    return ZoneCall(
        request=result.request,
        weight=weight,
        readable=result.blocked not in UNREADABLE,
        open=result.open,
        opening_known=result.opening_known,
        power_demand=result.power_demand,
        power_w=power_w,
    )


def _finite(value: object) -> float | None:
    """The value as a finite number; None for anything else (an int too large for a float too)."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    try:
        number = float(value)
    except OverflowError:
        return None
    return number if math.isfinite(number) else None


def _weighted(call: ZoneCall) -> float:
    """The call's weight × request; 0 for a wrong value."""
    request, weight = _finite(call.request), _finite(call.weight)
    if request is None or not 0.0 <= request <= 1.0:
        return 0.0
    if weight is None or not 0.0 <= weight <= 3.0:
        return 0.0
    return weight * request


def _power(call: ZoneCall) -> float:
    """The call's power × demand; 0 for a wrong value."""
    demand, power = demand_of(call.power_demand), _finite(call.power_w)
    if demand is None or power is None or power < 0.0:
        return 0.0
    return power * demand


def _asks(call: ZoneCall, params: HouseParams) -> bool:
    """Whether the call would add to the sum, or to a power criterion that is set."""
    return _weighted(call) > 0.0 or (params.power_on_w is not None and _power(call) > 0.0)


def _deferred(state: HouseState, now: float) -> HouseState:
    """The input state with the defer's start, kept if set and not later than ``now``."""
    since = state.deferred_since
    return replace(state, deferred_since=since if since is not None and since <= now else now)


def _power_on(base: HouseState, power: float, params: HouseParams, now: float) -> HouseState:
    """The power criterion: on once held at ``power_on_w``, off once held under ``power_off_w``."""
    on_w, off_w = params.power_on_w, params.power_off_w
    if on_w is None or off_w is None:
        return replace(base, power=False, power_since=None)
    changing = power < off_w if base.power else power >= on_w
    since = base.power_since if base.power_since is not None and base.power_since <= now else now
    if not changing:
        return replace(base, power_since=None)
    if now - since >= params.persist_s:
        return replace(base, power=not base.power, power_since=None)
    return replace(base, power_since=since)


def decide(state: HouseState, given: HouseInput, params: HouseParams, now: object) -> Decision:
    """The plugin's answer at ``now`` (seconds, any monotonic origin), from its previous state."""
    if house_errors(params):
        return Decision(Outcome.DEFER, HouseReason.BAD_PARAMS, 0.0, 0.0, HouseState())
    clock = _finite(now)
    if clock is None:
        return Decision(Outcome.DEFER, HouseReason.NO_CLOCK, 0.0, 0.0, HouseState())

    readable = [call for call in given.zones if call.readable is True]
    opened = [call for call in readable if call.open is True]
    weighted = sum(_weighted(call) for call in opened)
    asked = sum(_weighted(call) for call in readable)
    power = sum(_power(call) for call in opened)

    if given.heating_allowed is False:
        return Decision(Outcome.IDLE, HouseReason.VT_STOPPED, weighted, power, HouseState())
    if given.heating_allowed is not True:
        deferred = _deferred(state, clock)
        return Decision(Outcome.DEFER, HouseReason.VT_UNKNOWN, weighted, power, deferred)
    if not readable:
        deferred = _deferred(state, clock)
        return Decision(Outcome.DEFER, HouseReason.NO_ZONE_DATA, weighted, power, deferred)

    since = state.deferred_since
    if since is None or 0.0 <= clock - since < params.persist_s:
        base = replace(state, deferred_since=None)
    else:
        base = HouseState()

    judged = _power_on(base, power, params, clock)
    if base.heating:
        heating = weighted > params.call_off or judged.power
        would = asked > params.call_off or judged.power
    else:
        heating = weighted >= params.call_on or judged.power
        would = asked >= params.call_on or judged.power

    adds = any(_weighted(call) > 0.0 or _power(call) > 0.0 for call in opened)
    held_up = heating and not adds
    if held_up or (not heating and would):
        unknown = [call for call in readable if call.opening_known is not True]
        if held_up:
            decisive = any(_asks(call, params) for call in unknown)
        else:
            closed = [call for call in unknown if call.open is not True]
            if_open = weighted + sum(_weighted(call) for call in closed)
            decisive = if_open > params.call_off if base.heating else if_open >= params.call_on
        if decisive:
            deferred = _deferred(state, clock)
            return Decision(Outcome.DEFER, HouseReason.OPENING_UNKNOWN, weighted, power, deferred)
        held = HouseState(False, judged.power, judged.power_since, None)
        return Decision(Outcome.IDLE, HouseReason.NO_OPENING, weighted, power, held)

    new_state = HouseState(heating, judged.power, judged.power_since, None)
    if not heating:
        return Decision(Outcome.IDLE, HouseReason.NO_REQUESTS, weighted, power, new_state)
    if weighted >= params.call_on:
        why = HouseReason.REQUESTS
    elif judged.power:
        why = HouseReason.POWER
    else:
        why = HouseReason.HELD
    return Decision(Outcome.HEAT, why, weighted, power, new_state)
