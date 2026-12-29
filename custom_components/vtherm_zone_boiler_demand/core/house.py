"""The house's decision: does the boiler heat?

**One measure.** Every zone with an open valve fills a part of it, by the zone's way. By
temperature: its shortage as a share of its own limit (``params.own_limit``). By per cent: its power
times its regulator's request, as a share of VT's own power threshold: VT's sum, but only of the
zones that are open and want heat. One zone may fill it alone, a few do together. Nothing is
averaged: another zone never makes the sum smaller. A zone that may not call alone fills at most as
much as all the others together.

**From a request.** By per cent a zone may have a request written in from which it calls alone. At
that request it fills the measure by itself; below it, it only adds its power, as a zone that may
not call alone. A zone without its power, or with no threshold in VT, adds nothing: it is heated
with the others, and starts the boiler only at a request written in.

**The start.** The parts reach 1 and one of the zones with a part is reported open. It must hold for
``lasts_s``. A break that begins with the relay's pause of a zone that made the start does not begin
that time anew while that zone rests, nor for ``break_s`` after; any other break does once it has
lasted ``break_s``, whatever rests come later.

**The call.** It begins with the zones that count and have a value; others join while the valve of a
caller in it is open, or while a start holds. A caller has reached its own limit and may call alone;
the others have joined. Until the boiler has run in it, the call is taken back once no start holds.
From then on it lasts until no zone holds it: each zone is done by itself, at its end by its way, or
once it is unsure, out of use, unread or gone. A zone that may not call alone holds the call while
the valve of another zone in it is open; without one, as its setting says.

**Heat** is given in one place: first the water's way, then the boiler. Only a valve of a zone that
holds the call begins a burn, and VT counts its own delay from there, so that valve must stay open
all the while; where it shuts on the way, the next "heat" waits until VT has taken the "no heat".
While the boiler runs, a valve open long enough carries the burn on, also that of another zone that
may call alone. With all these valves shut there is no heat, at once; the call itself goes on
through a relay's pause.

**What is not known does not ask.** A zone the plugin cannot read adds nothing and holds nobody
back. Only wrong parameters or no usable clock give "defer", with the state cleared: the plugin
itself does not work then, and VT's own thresholds are the safety net the installer sets.

No minimum burn, no minimum rest: the boiler's run times are its own or its controller's. The
defaults and their basis are in ``params``.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum

from .params import (
    HouseParams,
    Keep,
    Way,
    ZoneSettings,
    calls_alone_from,
    house_errors,
    least_value,
    own_limit,
    usable_power,
    usable_threshold,
    written,
)
from .zone import Block, ZoneResult, _reaches, _since, _start

UNREADABLE = frozenset({Block.BAD_PARAMS, Block.NO_CLOCK, Block.STALE, Block.NO_DATA})
"""A zone blocked for these is unknown; any other block says that the zone is out of use."""


class Outcome(StrEnum):
    """The plugin's answer to VT."""

    HEAT = "heat"
    IDLE = "idle"
    DEFER = "defer"
    """The plugin does not work: VT decides on its own thresholds."""


class HouseReason(StrEnum):
    """Why the answer is what it is."""

    ALONE = "alone"
    """A start holds, and a zone at its own limit makes it."""
    TOGETHER = "together"
    """A start holds, made by several zones."""
    LASTING = "lasting"
    """No start holds; the call goes on until its zones are done."""
    RESTING = "resting"
    """The call goes on, but the relays of its zones are in their pause."""
    NOTHING = "nothing"
    """No zone has a value."""
    BELOW_LIMIT = "below_limit"
    """All values together are under the measure, open or not."""
    TOO_SHORT = "too_short"
    """A start holds, but not yet for its time."""
    NOT_OPEN = "not_open"
    """No valve that may take the heat is open yet, or VT has not taken the "no heat" yet."""
    OPENING_UNKNOWN = "opening_unknown"
    NO_ZONE_DATA = "no_zone_data"
    """No zone the plugin can read."""
    ALL_SILENT = "all_silent"
    """Every zone in use is unsure."""
    NO_CLOCK = "no_clock"
    BAD_PARAMS = "bad_params"


class Role(StrEnum):
    """What a zone does in the decision."""

    NO_WAY = "no_way"
    """Nobody has chosen its way of calling."""
    CALLS = "calls"
    """At its own limit and may call alone, or a caller in the call."""
    ADDS = "adds"
    """Has a value that counts, or has joined the call."""
    HELD_OPEN = "held_open"
    """Its valve is open, not at its request."""
    NO_POWER = "no_power"
    """By per cent, and has a request, but without its power or VT's threshold it adds nothing."""
    CLOSED = "closed"
    """Has a value, but its valve is shut."""
    OPENING_UNKNOWN = "opening_unknown"
    """Has a value, its opening unknown."""
    WARM = "warm"
    """By temperature: no shortage."""
    QUIET = "quiet"
    """By per cent: no request that counts; or out of use."""
    UNSURE = "unsure"
    """Its thermometer is silent."""
    NO_PERCENT = "no_percent"
    """By per cent, but VT gives none for it."""
    UNREADABLE = "unreadable"
    """Its state unknown."""


@dataclass(frozen=True, slots=True)
class ZoneShare:
    """One zone's part in a decision."""

    role: Role
    value: float | None
    """Its shortage in kelvin or its request, by its way; None: nothing that counts."""
    part: float
    """What it fills of the measure: 0 unless it counts."""
    own_limit: float | None
    """The value at which it acts; None while its way is not chosen. By per cent the request from
    which it calls alone (``params.calls_alone_from``): over 1 never by itself, None without its
    power or VT's threshold."""
    member: str | None
    """"caller" or "joined" in the call, None outside it."""
    holds: bool
    """It holds the call."""
    weight: float


@dataclass(frozen=True, slots=True)
class ZoneCall:
    """One zone as the house sees it."""

    result: ZoneResult
    settings: ZoneSettings
    weight: float = 1.0
    has_percent: bool = True
    """False: VT gives no percentage for this thermostat."""
    power_w: float | None = None
    """Its emitter's power in watts, as VT gives it."""


@dataclass(frozen=True, slots=True)
class HouseInput:
    """The house at one moment."""

    zones: Mapping[str, ZoneCall]
    boiler_on: bool | None = None
    """Whether the boiler runs, by VT; None: not known."""
    off_taken: bool = True
    """Whether VT's last decision was "no heat", so that a "heat" now begins its delay anew."""
    threshold_w: float | None = None
    """VT's power threshold in watts; 0: off, None: not known."""


@dataclass(frozen=True, slots=True)
class HouseState:
    heating: bool = False
    """Whether VT was last told "heat"."""
    heat_since: float | None = None
    """Since when this "heat" stands."""
    on: bool = False
    """A call runs."""
    ran: bool = False
    """The boiler has run in this call, or may have."""
    members: Mapping[str, bool] = field(default_factory=dict)
    """The zones in the call: True a caller, False one that has joined."""
    start_since: tuple[float, float | None, frozenset[str]] | None = None
    """Since when a start holds, when it broke, and the zones that made it; in a break only those
    that have rested since it began."""


@dataclass(frozen=True, slots=True)
class Decision:
    outcome: Outcome
    reason: HouseReason
    state: HouseState
    zones: Mapping[str, ZoneShare]
    """One share per zone given; empty on wrong parameters or no clock."""
    fill: float
    """The sum of the parts: 1 is the full measure."""


@dataclass(frozen=True, slots=True)
class _Judged:
    """One zone judged by its way."""

    call: ZoneCall
    result: ZoneResult
    way: Way | None
    weight: float
    may: bool
    """It may call alone."""
    alone: bool
    """…and does so at the value it has now."""
    in_use: bool
    read: float | None
    """The shortage or the request, by its way; None: nothing to read."""
    value: float | None
    """``read`` where the zone has a say and it counts."""
    own: float | None
    """Its own limit."""
    part: float | None
    """What it fills of the measure where it counts; None: no value, or it cannot be worked out."""
    at_own: bool
    keeps: bool
    """At its own limit, and its setting lets it hold the call alone where it may not call alone."""
    done: bool


_PLACE = {True: "caller", False: "joined", None: None}
"""A zone's place in the call, as its share says it."""


def _finite(value: object) -> float | None:
    """The value as a finite number; None for anything else (an int too large for a float too)."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    try:
        number = float(value)
    except OverflowError:
        return None
    return number if math.isfinite(number) else None


def _judge(call: ZoneCall, params: HouseParams, threshold_w: float | None) -> _Judged:
    """The zone by its way: what is read of it, its own limit, its part, and whether it is done."""
    result, settings = call.result, call.settings
    weight = _finite(call.weight)
    if weight is None or not params.weight_min <= weight <= params.weight_max:
        weight = 1.0
    way = settings.way if isinstance(settings.way, Way) else None
    read, over = None, False
    if way is Way.TEMPERATURE and result.shortage_k is not None:
        read = result.shortage_k
        over = _reaches(-read, params.end_k)
    elif way is Way.PERCENT and call.has_percent is not False and result.demand is not None:
        read = result.demand
        over = not _reaches(read, params.end_pct)
    in_use = result.blocked is None or result.blocked in UNREADABLE
    may = settings.may_call is not False
    own: float | None = None
    full: float | None = None  # the value that fills the measure
    request = None  # the one written in
    if way is Way.TEMPERATURE:
        own = full = own_limit(params, settings, weight)
    elif way is Way.PERCENT:
        request = written(settings)
        own = calls_alone_from(params, settings, call.power_w, threshold_w)
        power, threshold = usable_power(call.power_w), usable_threshold(threshold_w)
        full = None if power is None or threshold is None else threshold / power
    value = None
    if way is not None and read is not None and in_use and not result.unsure:
        value = read if _reaches(read, least_value(params, way)) else None
    part = None if value is None or full is None else value / full
    if way is Way.PERCENT and may and request is None:  # its power alone decides, as in VT's sum
        at_own = part is not None and _reaches(part, 1.0)
    else:
        at_own = value is not None and own is not None and _reaches(value, own)
        if at_own and (may or way is Way.TEMPERATURE):
            part = max(part or 0.0, 1.0)
    return _Judged(
        call=call,
        result=result,
        way=way,
        weight=weight,
        may=may,
        alone=may and (request is None or at_own),
        in_use=in_use,
        read=read,
        value=value,
        own=own,
        part=part,
        at_own=at_own,
        keeps=at_own and settings.keep is not Keep.NEVER,
        done=not in_use or result.unsure or read is None or over or result.gone,
    )


def _parts(zones: Mapping[str, _Judged]) -> dict[str, float]:
    """What each of these zones fills of the measure. The largest part, where its zone does not
    call alone, is held to the sum of the others."""
    parts = {zone: judged.part for zone, judged in zones.items() if judged.part is not None}
    if parts:
        largest = max(parts, key=parts.__getitem__)
        if not zones[largest].alone:
            others = math.fsum(part for zone, part in parts.items() if zone != largest)
            parts[largest] = min(parts[largest], others)
    return parts


def _heat(
    state: HouseState,
    given: HouseInput,
    zones: Mapping[str, _Judged],
    members: Mapping[str, bool],
    holders: set[str],
) -> bool:
    """Whether the water has its way: the only place that gives heat."""

    def ready(valve: ZoneResult) -> bool:
        """Open long enough, or in its run since before this "heat"."""
        since, heat_since = valve.open_since, state.heat_since
        return valve.open or (since is not None and heat_since is not None and since <= heat_since)

    held = [zones[zone].result for zone in holders]
    if given.boiler_on is True and state.heating:
        # a burn that runs may be carried by any zone that may call alone, if one is in the call
        if any(zones[zone].may for zone in members):
            held += [zone.result for zone in zones.values() if zone.may]
        return any(ready(valve) for valve in held)
    if given.boiler_on is True:  # VT could not stop it, or it began by itself
        return any(valve.open for valve in held)
    if state.heating:
        return any(valve.open_now and ready(valve) for valve in held)
    return given.off_taken is True and any(valve.open_now for valve in held)


def _why_heat(zones: Iterable[_Judged], holds: bool) -> HouseReason:
    if not holds:
        return HouseReason.LASTING
    alone = any(zone.result.counts and zone.may and zone.at_own for zone in zones)
    return HouseReason.ALONE if alone else HouseReason.TOGETHER


def _why_idle(zones: Mapping[str, _Judged], holders: set[str], holds: bool) -> HouseReason:
    in_use = [zone for zone in zones.values() if zone.in_use]
    if in_use and all(zone.result.unsure for zone in in_use):
        return HouseReason.ALL_SILENT
    if not zones or (in_use and all(zone.result.unsure or zone.read is None for zone in in_use)):
        return HouseReason.NO_ZONE_DATA
    if holders:
        held = [zones[zone].result for zone in holders]
        if any(not valve.opening_known for valve in held):
            return HouseReason.OPENING_UNKNOWN
        if any(valve.resting for valve in held) and not any(valve.open_now for valve in held):
            return HouseReason.RESTING
        return HouseReason.NOT_OPEN
    asking = {zone: judged for zone, judged in zones.items() if judged.value is not None}
    if not asking:
        return HouseReason.NOTHING
    if not _reaches(math.fsum(_parts(asking).values()), 1.0):
        return HouseReason.BELOW_LIMIT
    if holds:
        return HouseReason.TOO_SHORT
    if any(not judged.result.opening_known for judged in asking.values()):
        return HouseReason.OPENING_UNKNOWN
    return HouseReason.NOT_OPEN


def _role(zone: _Judged, caller: bool | None) -> Role:
    """What the zone does; ``caller``: its place in the call, None outside it."""
    result, by_temperature = zone.result, zone.way is Way.TEMPERATURE
    counts = result.counts and zone.value is not None
    if not zone.in_use:
        return Role.QUIET
    if zone.way is None:
        return Role.NO_WAY
    if result.unsure:
        return Role.UNSURE
    if result.blocked is not None or (by_temperature and zone.read is None):
        return Role.UNREADABLE
    if not by_temperature and zone.call.has_percent is False:
        return Role.NO_PERCENT
    if result.held_open:
        return Role.HELD_OPEN
    if caller is None and zone.value is not None and zone.part is None:
        return Role.NO_POWER
    if caller is True or (counts and zone.may and zone.at_own):
        return Role.CALLS
    if caller is False or counts:
        return Role.ADDS
    if zone.value is None:
        return Role.WARM if by_temperature else Role.QUIET
    return Role.CLOSED if result.opening_known else Role.OPENING_UNKNOWN


def _defer(reason: HouseReason) -> Decision:
    return Decision(outcome=Outcome.DEFER, reason=reason, state=HouseState(), zones={}, fill=0.0)


def decide(state: HouseState, given: HouseInput, params: HouseParams, now: object) -> Decision:
    """The plugin's answer at ``now`` (seconds, any monotonic origin), from its previous state."""
    if house_errors(params):
        return _defer(HouseReason.BAD_PARAMS)
    clock = _finite(now)
    if clock is None:
        return _defer(HouseReason.NO_CLOCK)

    zones = {zone: _judge(call, params, given.threshold_w) for zone, call in given.zones.items()}
    parts = _parts({zone: judged for zone, judged in zones.items() if judged.result.counts})
    fill = math.fsum(parts.values())

    # the start: since when it holds, when it broke, who made it
    adding = frozenset(zone for zone, part in parts.items() if part > 0.0)
    holds = _reaches(fill, 1.0) and any(zones[zone].result.open_now for zone in adding)
    since, broke, makers = state.start_since or (None, None, frozenset())
    if broke is not None and clock - broke >= params.break_s:
        since = None
    if holds:
        since, makers = _start(since, clock), adding
    else:  # only a rest that began the break bridges it, and only once
        makers = frozenset(z for z in makers if z in zones and zones[z].result.resting)
    broke = _since(broke, not holds and not makers, clock)
    start = holds and since is not None and clock - since >= params.lasts_s

    # the call: who is in it, and for whom it goes on
    on, ran, before = state.on, state.ran, state.members
    if on:
        ran = ran or given.boiler_on is not False
        on = ran or holds  # else taken back
    elif start:
        on, ran, before = True, given.boiler_on is not False, {}
    members: dict[str, bool] = {}
    holders: set[str] = set()
    if on:
        members = {
            zone: zones[zone].may and (caller or zones[zone].at_own)
            for zone, caller in before.items()
            if zone in zones and not zones[zone].done
        }
        if holds or any(caller and zones[zone].result.counts for zone, caller in members.items()):
            for zone, judged in zones.items():
                joins = judged.result.counts and judged.value is not None and not judged.done
                if zone not in members and joins:
                    members[zone] = judged.may and judged.at_own
        open_ones = {zone for zone in members if zones[zone].result.counts}
        holders = {
            zone for zone in members if zones[zone].may or zones[zone].keeps or open_ones - {zone}
        }
        on = bool(holders)
    if not on:
        ran, members = False, {}

    heat = on and _heat(state, given, zones, members, holders)
    heat_since = _start(state.heat_since if state.heating else None, clock) if heat else None
    return Decision(
        outcome=Outcome.HEAT if heat else Outcome.IDLE,
        reason=_why_heat(zones.values(), holds) if heat else _why_idle(zones, holders, holds),
        state=HouseState(
            heating=heat,
            heat_since=heat_since,
            on=on,
            ran=ran,
            members=members,
            start_since=None if since is None else (since, broke, makers),
        ),
        zones={
            zone: ZoneShare(
                role=_role(judged, members.get(zone)),
                value=judged.value,
                part=parts.get(zone, 0.0),
                own_limit=judged.own,
                member=_PLACE[members.get(zone)],
                holds=zone in holders,
                weight=judged.weight,
            )
            for zone, judged in zones.items()
        },
        fill=fill,
    )
