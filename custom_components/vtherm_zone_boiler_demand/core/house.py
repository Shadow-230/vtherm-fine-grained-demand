"""The house's decision: does the boiler heat?

The zones' requests (1 full, ½ partial) are weighted and summed (G36's importance multiplier; a
weight of 2 lets a zone start the boiler alone). Not calling, the boiler is called once the sum
reaches ``call_on``; calling, the call goes on while the sum is above ``call_off``. With whole
weights and whole requests, ``call_on`` 1 is G36's "requests > ignores" with ignores 0; a single
partial request does not call.

A request counts only while its zone is really open — VT reports the zone's emitter active, held
the zone's opening delay; through a relay's OFF phase shorter than that delay the zone stays open
(``zone``) — so the boiler is not called with every zone shut. VT's power
criterion is kept: Σ(power × demand) over the zones that are open, not blocked and short of their
setpoint turns it on once it stays at ``power_on_w`` or more for ``persist_s``, and off once it
stays below ``power_off_w`` for ``persist_s``. Whatever holds the call, it is dropped at once
while no open zone adds to the sum or the power; the power criterion's own state is kept through
its persistence, so the call resumes when a zone reopens. A zone whose opening is unknown counts
as not open. Where the call is withheld only for want of an opening and such zones could decide it
— held by the power criterion with such a zone asking, or with their requests counted the sum
would call — the reason is "opening unknown"; where they could not, "no opening". Requests that
would not be enough with every zone open are "too weak"; "no requests" is said only when nothing
is asked.

**A zone held back** — one that may not call the boiler by itself — joins a call and never makes
one. Its request counts only while an open zone that may call asks too, its power only while such
a zone adds power: requests lead requests, power leads power. Alone, or with others held back, it
neither starts nor keeps the boiler, and it takes nothing from the zones that may call. Where the
boiler is not called and only such zones ask, the reason is "only joining"; also when one of them
is "power only", its power led by a zone that may call but asks nothing itself.

**What is not known does not ask.** Every house gets an answer, heat or no heat: a zone the plugin
cannot read adds nothing and holds nobody back; with no zone it can read there is no heat, and a
call under way ends. Nothing waits at a start: each zone counts as soon as it is read.

No minimum burn, no minimum rest, no delay before stopping: the boiler's run times are its own
or its controller's, not this plugin's (D1).

**The shares.** Every decision after the clock check names each zone given, in the order given:
its role (counted, power only, opening, closed, opening unknown, quiet, joins, unreadable), its
rule, its weight × request and what of it counts, its power counted; and whether the power
criterion is on.
Enums and numbers only; the plugin's text is made of them elsewhere. A zone still opening — VT
reports its emitter active, not yet for the zone's opening delay — is told apart from a closed one
only there: neither counts.

Only wrong parameters or no usable clock give "defer", with the state cleared: the plugin itself
does not work then, and VT's own thresholds are the safety net the installer sets. The defaults
and their basis are in ``params``.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from enum import StrEnum

from .params import HouseParams, house_errors
from .zone import Block, Reason, ZoneResult, demand_of

UNREADABLE = frozenset({Block.BAD_PARAMS, Block.NO_CLOCK, Block.STALE, Block.NO_DATA})
"""A zone blocked for these is unknown; a zone that is off or has its window open is known not
to need heat."""


class Outcome(StrEnum):
    """The plugin's answer to VT."""

    HEAT = "heat"
    IDLE = "idle"
    DEFER = "defer"
    """The plugin does not work: VT decides on its own thresholds."""


class HouseReason(StrEnum):
    """Why the answer is what it is."""

    REQUESTS = "requests"
    HELD = "held"
    POWER = "power"
    NO_REQUESTS = "no_requests"
    """Nothing is asked."""
    TOO_WEAK = "too_weak"
    """A zone the plugin can read asks, but all requests together are not enough, open or not."""
    ONLY_JOINING = "only_joining"
    """Only zones held back ask; they do not call the boiler by themselves."""
    NO_OPENING = "no_opening"
    NO_ZONE_DATA = "no_zone_data"
    """No zone the plugin can read."""
    NO_CLOCK = "no_clock"
    BAD_PARAMS = "bad_params"
    OPENING_UNKNOWN = "opening_unknown"
    """No heat only because the opening of a zone that asks is unknown."""


class Role(StrEnum):
    """What a zone does in the decision."""

    COUNTED = "counted"
    """Open, adds to the sum."""
    POWER_ONLY = "power_only"
    """Open, adds only to a power criterion that is set."""
    OPENING = "opening"
    """Asks, its emitter active, but not yet for the zone's opening delay."""
    CLOSED = "closed"
    """Asks, known not open."""
    OPENING_UNKNOWN = "opening_unknown"
    """Asks, its opening unknown."""
    QUIET = "quiet"
    """Adds nothing."""
    JOINS = "joins"
    """Asks, but is held back: no open zone that may call asks."""
    UNREADABLE = "unreadable"
    """Its state unknown."""


@dataclass(frozen=True, slots=True)
class ZoneShare:
    """One zone's part in a decision, aligned with the zones given."""

    role: Role
    reason: Reason | None
    """The zone's rule; None when the call carried none."""
    asked: float
    """Its weight × request while readable, held back or not."""
    weighted: float
    """What of it counts: ``asked`` while open; held back, only beside an open zone that may call
    and asks."""
    power_w: float
    """Its power × demand, counted while open; held back, only beside such a zone's power."""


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
    reason: object
    """The zone's rule, a ``Reason``."""
    opening: object = False
    """True when VT reports the zone's emitter active, but not yet for its opening delay. Shown
    only: it never changes the decision."""
    may_call: object = True
    """False holds the zone back: it counts only beside an open zone that may call. Anything else
    lets it call by itself."""


@dataclass(frozen=True, slots=True)
class HouseInput:
    """The house at one moment."""

    zones: Sequence[ZoneCall]


@dataclass(frozen=True, slots=True)
class HouseState:
    heating: bool = False
    """Whether the last answer was "heat": the pair ``call_on`` / ``call_off``."""
    power: bool = False
    """The power criterion's own state."""
    power_since: float | None = None
    """The power criterion's pending change."""


@dataclass(frozen=True, slots=True)
class Decision:
    outcome: Outcome
    reason: HouseReason
    weighted: float
    power_w: float
    state: HouseState
    zones: tuple[ZoneShare, ...]
    """One share per zone given, in their order; empty on wrong parameters or no clock."""
    power_on: bool
    """The power criterion as judged; False on wrong parameters or no clock."""


def call_of(
    result: ZoneResult, weight: float, power_w: object = None, may_call: bool = True
) -> ZoneCall:
    """The house's view of a zone's request."""
    return ZoneCall(
        request=result.request,
        weight=weight,
        readable=result.blocked not in UNREADABLE,
        open=result.open,
        opening_known=result.opening_known,
        power_demand=result.power_demand,
        power_w=power_w,
        reason=result.reason,
        opening=(result.opening_known and not result.open and result.state.open_since is not None),
        may_call=may_call,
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
    """The call's weight × request; 0 for a wrong value (never −0.0)."""
    request, weight = _finite(call.request), _finite(call.weight)
    if request is None or not 0.0 <= request <= 1.0:
        return 0.0
    if weight is None or not 0.0 <= weight <= 3.0:
        return 0.0
    return weight * request + 0.0


def _power(call: ZoneCall) -> float:
    """The call's power × demand; 0 for a wrong value."""
    demand, power = demand_of(call.power_demand), _finite(call.power_w)
    if demand is None or power is None or power < 0.0:
        return 0.0
    return power * demand


def _free(call: ZoneCall) -> bool:
    """Whether the zone may call by itself: only an exact False holds it back."""
    return call.may_call is not False


def _led(amounts: Iterable[tuple[float, bool]]) -> float:
    """The sum of (amount, free) pairs; the amounts held back only beside a free one above 0."""
    free_sum = held_sum = 0.0
    for amount, free in amounts:
        if free:
            free_sum += amount
        else:
            held_sum += amount
    return free_sum + held_sum if free_sum > 0.0 else 0.0


def requests_of(calls: Iterable[ZoneCall]) -> float:
    """Σ weight × request of the calls; those held back only beside a free one that asks."""
    return _led((_weighted(call), _free(call)) for call in calls)


def power_of(calls: Iterable[ZoneCall]) -> float:
    """Σ power × demand of the calls; those held back only beside a free one that adds power."""
    return _led((_power(call), _free(call)) for call in calls)


def _asks(call: ZoneCall, params: HouseParams) -> bool:
    """Whether the call would add to the sum, or to a power criterion that is set."""
    return _weighted(call) > 0.0 or (params.power_on_w is not None and _power(call) > 0.0)


def _joins(call: ZoneCall, params: HouseParams, requests_led: bool, power_led: bool) -> bool:
    """Whether the call asks, but is held back with no open free zone leading for what it asks."""
    if _free(call) or not _asks(call, params):
        return False
    by_request = requests_led and _weighted(call) > 0.0
    by_power = power_led and params.power_on_w is not None and _power(call) > 0.0
    return not (by_request or by_power)


def _share(call: ZoneCall, params: HouseParams, requests_led: bool, power_led: bool) -> ZoneShare:
    """The call's part in the decision; led: an open free zone asks, or adds power."""
    readable = call.readable is True
    opened = readable and call.open is True
    asked = _weighted(call) if readable else 0.0
    weighted = asked if opened and (requests_led or _free(call)) else 0.0
    power_w = _power(call) if opened and (power_led or _free(call)) else 0.0
    if not readable:
        role = Role.UNREADABLE
    elif opened and weighted > 0.0:
        role = Role.COUNTED
    elif opened and params.power_on_w is not None and power_w > 0.0:
        role = Role.POWER_ONLY
    elif _joins(call, params, requests_led, power_led):
        role = Role.JOINS
    elif not opened and _asks(call, params):
        if call.opening_known is not True:
            role = Role.OPENING_UNKNOWN
        else:
            role = Role.OPENING if call.opening is True else Role.CLOSED
    else:
        role = Role.QUIET
    reason = call.reason if isinstance(call.reason, Reason) else None
    return ZoneShare(role, reason, asked, weighted, power_w)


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
        return Decision(Outcome.DEFER, HouseReason.BAD_PARAMS, 0.0, 0.0, HouseState(), (), False)
    clock = _finite(now)
    if clock is None:
        return Decision(Outcome.DEFER, HouseReason.NO_CLOCK, 0.0, 0.0, HouseState(), (), False)

    readable = [call for call in given.zones if call.readable is True]
    opened = [call for call in readable if call.open is True]
    weighted, power = requests_of(opened), power_of(opened)
    asked = requests_of(readable)
    # each sum is above 0 only with an open free zone in it: that zone leads those held back
    shares = tuple(_share(call, params, weighted > 0.0, power > 0.0) for call in given.zones)
    joining = any(share.role is Role.JOINS for share in shares)
    # a zone held back asks whatever its role: led by power alone, it is "power only"
    held_asks = any(not _free(call) and _weighted(call) > 0.0 for call in readable)

    judged = _power_on(state, power, params, clock)
    if state.heating:
        heating = weighted > params.call_off or judged.power
        would = asked > params.call_off or judged.power
    else:
        heating = weighted >= params.call_on or judged.power
        would = asked >= params.call_on or judged.power

    adds = weighted > 0.0 or power > 0.0
    held_up = heating and not adds
    if not readable:
        heating = False
        outcome, why = Outcome.IDLE, HouseReason.NO_ZONE_DATA
    elif held_up or (not heating and would):
        free_asks = [call for call in readable if _free(call) and _asks(call, params)]
        if held_up:
            decisive = any(call.opening_known is not True for call in free_asks)
        else:
            if_open = requests_of(
                call for call in readable if call.open is True or call.opening_known is not True
            )
            decisive = if_open > params.call_off if state.heating else if_open >= params.call_on
        outcome = Outcome.IDLE
        if held_up and joining and not free_asks:
            why = HouseReason.ONLY_JOINING
        else:
            why = HouseReason.OPENING_UNKNOWN if decisive else HouseReason.NO_OPENING
        heating = False
    elif not heating:
        outcome = Outcome.IDLE
        if asked > 0.0:
            why = HouseReason.TOO_WEAK
        elif joining or held_asks:
            why = HouseReason.ONLY_JOINING
        else:
            why = HouseReason.NO_REQUESTS
    elif weighted >= params.call_on:
        outcome, why = Outcome.HEAT, HouseReason.REQUESTS
    elif judged.power:
        outcome, why = Outcome.HEAT, HouseReason.POWER
    else:
        outcome, why = Outcome.HEAT, HouseReason.HELD
    new_state = replace(judged, heating=heating)
    return Decision(outcome, why, weighted, power, new_state, shares, judged.power)
