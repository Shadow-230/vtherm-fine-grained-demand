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
Boiler's or the boiler's own, not this plugin's (D1).

**The start-up gate** (D6). The plugin starts closed: until every zone it is given is readable and
settled — known for one of its cycles (the zone's ``settled``) — and ``start_delay_s`` has passed
since the gate was armed, it answers "defer" (starting): VT decides. An opening under way can hold
it a little longer (see the hand-over). Once open it stays open; it is armed again only with a
fresh state — a restart, wrong parameters, no usable clock, or a defer of ``persist_s`` or more,
whatever step follows it (VT stopped included: a reload of VT passing through "stopped").
Otherwise VT stopped leaves the gate as it was.

**The resume delay.** After any defer for want of data — VT's state unknown, no readable zone, an
unknown opening that would decide the call — the plugin judges again at once but answers "defer"
(resuming) until it has judged without a defer for ``persist_s``; its state runs on meanwhile. An
input that flaps with known spells shorter than ``persist_s`` thus gives one steady "VT decides"
instead of heat, defer, heat; a slower flap is not damped. Its analogue is an alarm's delay before
it clears, against chattering (ISA-18.2). It is not a boiler timer: it delays only the plugin's
own answer, never a command to the boiler (D1).

**The hand-over from "VT decides".** When the gate is ready to open, or after a defer, a zone VT
may already be heating can still be in its opening delay. Where the answer would be "no heat" for
want of an opening ("no opening"), the plugin goes on answering "defer" while an opening that had
already begun would, once complete, make it call. Only openings begun by the hand-over's nominal
end count — the gate having nothing else to wait for, or the resume delay's end — so the extra
time is at most the zone's opening delay and one evaluation. It never delays a call and never
makes one: "heat" still needs an open zone that asks.

**The shares.** Every decision after the clock check names each zone given, in the order given:
its role (counted, power only, closed, opening unknown, quiet, unreadable), its rule, its weight ×
request and what of it counts, its power counted, whether it is settled; and whether the power
criterion is on. Enums and numbers only; the plugin's text is made of them elsewhere.

Hard limits: VT stopped ends the call at once and clears the state but the gate's (after a defer
of ``persist_s`` or more, the gate's too). When the plugin cannot judge — VT's own state unknown,
no zone it can read, an unknown opening that would decide the call — it answers "defer": VT's own
thresholds decide, the safety net the installer sets. A defer shorter than ``persist_s`` keeps the
plugin's state; a longer one starts it afresh. No usable clock or wrong parameters: "defer", state
cleared. The defaults and their basis are in ``params``.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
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
    STARTING = "starting"
    """The start-up gate is closed: a zone not readable or not settled, the delay running, or an
    opening under way that would call."""
    RESUMING = "resuming"
    """The resume delay after a defer for want of data, or an opening under way begun by its end
    that would call."""


class Role(StrEnum):
    """What a zone does in the decision."""

    COUNTED = "counted"
    """Open, adds to the sum."""
    POWER_ONLY = "power_only"
    """Open, adds only to a power criterion that is set."""
    CLOSED = "closed"
    """Asks, known not open."""
    OPENING_UNKNOWN = "opening_unknown"
    """Asks, its opening unknown."""
    QUIET = "quiet"
    """Adds nothing."""
    UNREADABLE = "unreadable"
    """Its state unknown."""


@dataclass(frozen=True, slots=True)
class ZoneShare:
    """One zone's part in a decision, aligned with the zones given."""

    role: Role
    reason: Reason | None
    """The zone's rule; None when the call carried none."""
    asked: float
    """Its weight × request while readable."""
    weighted: float
    """What of it counts: ``asked`` while open."""
    power_w: float
    """Its power × demand, counted while open."""
    settled: bool
    """Known for one of its cycles (the start-up gate)."""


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
    settled: object
    """True when the zone is settled (the start-up gate)."""
    opening_since: object = None
    """When the zone's opening under way began; None when none is."""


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
    started: bool = False
    """The start-up gate is open."""
    armed_since: float | None = None
    """When the gate was armed, for ``start_delay_s``."""
    resume_since: float | None = None
    """The start of the resume delay."""
    ready_since: float | None = None
    """When the gate had nothing more to wait for but an opening under way."""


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
    """The power criterion as judged; False when nothing was judged."""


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
        reason=result.reason,
        settled=result.settled,
        opening_since=result.opening_since,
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


def _asks(call: ZoneCall, params: HouseParams) -> bool:
    """Whether the call would add to the sum, or to a power criterion that is set."""
    return _weighted(call) > 0.0 or (params.power_on_w is not None and _power(call) > 0.0)


def _share(call: ZoneCall, params: HouseParams) -> ZoneShare:
    """The call's part in the decision."""
    readable = call.readable is True
    opened = readable and call.open is True
    asked = _weighted(call) if readable else 0.0
    weighted = asked if opened else 0.0
    power_w = _power(call) if opened else 0.0
    if not readable:
        role = Role.UNREADABLE
    elif opened and weighted > 0.0:
        role = Role.COUNTED
    elif opened and params.power_on_w is not None and power_w > 0.0:
        role = Role.POWER_ONLY
    elif not opened and _asks(call, params):
        role = Role.CLOSED if call.opening_known is True else Role.OPENING_UNKNOWN
    else:
        role = Role.QUIET
    reason = call.reason if isinstance(call.reason, Reason) else None
    return ZoneShare(role, reason, asked, weighted, power_w, call.settled is True)


def _under_way(call: ZoneCall, by: float, now: float) -> bool:
    """Whether the call's zone is known to be opening at ``now``, since no later than ``by``."""
    if call.readable is not True or call.opening_known is not True or call.open is True:
        return False
    since = _finite(call.opening_since)
    return since is not None and since <= now and since <= by


def _start(previous: float | None, now: float) -> float:
    """A timer's start: kept if set and not later than ``now`` (a clock gone back), else now."""
    return previous if previous is not None and previous <= now else now


def _deferred(state: HouseState, now: float) -> HouseState:
    """The input state with the defer's start, kept if set and not later than ``now``; the resume
    delay cleared (it starts again at the next judged step)."""
    return replace(state, deferred_since=_start(state.deferred_since, now), resume_since=None)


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


def _long_defer(state: HouseState, params: HouseParams, now: float) -> bool:
    """Whether the input state ends a defer of ``persist_s`` or more, or one whose start is later
    than now (a clock gone back): a fresh start."""
    since = state.deferred_since
    return since is not None and not 0.0 <= now - since < params.persist_s


def _resume_from(state: HouseState, now: float) -> float | None:
    """The resume delay's start: now right after a defer, else the running one's (now if it is
    later than now), else None."""
    if state.deferred_since is not None:
        return now
    if state.resume_since is not None:
        return _start(state.resume_since, now)
    return None


def decide(state: HouseState, given: HouseInput, params: HouseParams, now: object) -> Decision:
    """The plugin's answer at ``now`` (seconds, any monotonic origin), from its previous state."""
    if house_errors(params):
        return Decision(Outcome.DEFER, HouseReason.BAD_PARAMS, 0.0, 0.0, HouseState(), (), False)
    clock = _finite(now)
    if clock is None:
        return Decision(Outcome.DEFER, HouseReason.NO_CLOCK, 0.0, 0.0, HouseState(), (), False)

    shares = tuple(_share(call, params) for call in given.zones)
    readable = [call for call in given.zones if call.readable is True]
    opened = [call for call in readable if call.open is True]
    weighted = sum((share.weighted for share in shares), 0.0)
    asked = sum((share.asked for share in shares), 0.0)
    power = sum((share.power_w for share in shares), 0.0)

    def answer(outcome: Outcome, why: HouseReason, new: HouseState, power_on: bool) -> Decision:
        return Decision(outcome, why, weighted, power, new, shares, power_on)

    long_defer = _long_defer(state, params, clock)
    if given.heating_allowed is False:
        if long_defer:
            stopped = HouseState()
        else:
            stopped = HouseState(started=state.started, armed_since=state.armed_since)
        return answer(Outcome.IDLE, HouseReason.VT_STOPPED, stopped, False)
    if given.heating_allowed is not True:
        return answer(Outcome.DEFER, HouseReason.VT_UNKNOWN, _deferred(state, clock), False)
    if not readable:
        return answer(Outcome.DEFER, HouseReason.NO_ZONE_DATA, _deferred(state, clock), False)

    base = HouseState() if long_defer else replace(state, deferred_since=None)

    armed: float | None = None
    gate_ready: float | None = None
    if not base.started:
        armed = _start(base.armed_since, clock)
        ready = all(call.readable is True and call.settled is True for call in given.zones)
        if not ready or clock - armed < params.start_delay_s:
            closed_gate = HouseState(armed_since=armed)
            return answer(Outcome.DEFER, HouseReason.STARTING, closed_gate, False)
        gate_ready = _start(base.ready_since, clock)
        base = replace(base, started=True, armed_since=None, ready_since=None)

    judged = _power_on(base, power, params, clock)
    if base.heating:
        heating = weighted > params.call_off or judged.power
        would = asked > params.call_off or judged.power
    else:
        heating = weighted >= params.call_on or judged.power
        would = asked >= params.call_on or judged.power

    def would_call(by: float) -> bool:
        """Whether the openings under way, begun by ``by``, would once complete make the call."""
        opening = [call for call in readable if _under_way(call, by, clock)]
        if not opening:
            return False
        total = weighted + sum(_weighted(call) for call in opening)
        enough = total > params.call_off if base.heating else total >= params.call_on
        return enough or (judged.power and any(_asks(call, params) for call in opening))

    resume = _resume_from(state, clock)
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
            deferred = replace(_deferred(state, clock), ready_since=None)
            return answer(Outcome.DEFER, HouseReason.OPENING_UNKNOWN, deferred, judged.power)
        waiting = HouseState(
            heating=base.heating,
            power=judged.power,
            power_since=judged.power_since,
            resume_since=resume,
        )
        if gate_ready is not None and would_call(gate_ready):
            held_gate = replace(waiting, armed_since=armed, ready_since=gate_ready)
            return answer(Outcome.DEFER, HouseReason.STARTING, held_gate, judged.power)
        if resume is not None and would_call(resume + params.persist_s):
            resuming = replace(waiting, started=True)
            return answer(Outcome.DEFER, HouseReason.RESUMING, resuming, judged.power)
        heating = False
        outcome, why = Outcome.IDLE, HouseReason.NO_OPENING
    elif not heating:
        outcome, why = Outcome.IDLE, HouseReason.NO_REQUESTS
    elif weighted >= params.call_on:
        outcome, why = Outcome.HEAT, HouseReason.REQUESTS
    elif judged.power:
        outcome, why = Outcome.HEAT, HouseReason.POWER
    else:
        outcome, why = Outcome.HEAT, HouseReason.HELD
    new_state = HouseState(
        heating=heating, power=judged.power, power_since=judged.power_since, started=True
    )

    if resume is not None and clock - resume < params.persist_s:
        resuming = replace(new_state, resume_since=resume)
        return answer(Outcome.DEFER, HouseReason.RESUMING, resuming, judged.power)
    return answer(outcome, why, new_state, judged.power)
