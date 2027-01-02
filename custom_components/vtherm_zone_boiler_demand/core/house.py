"""The house's decision: does the boiler heat?

**Two sums, never added.** Every zone with an open valve counts in the sum of its own way. By
temperature it fills a part: its shortage as a share of its own limit (``params.own_limit``). By
power it adds the watts it asks for, however few: its power times its regulator's request, here as
a share of VT's own power threshold: VT's sum, but only of the zones that are open and want heat. A
sum is full at 1. One zone may fill it alone, a few do together. Nothing is averaged: another zone
never makes a sum smaller. A zone that may not call alone fills at most as much as all the others
of its way together.

**From its own watts.** By power a zone may have watts written in from which it calls alone. Asking
for that much it is a start by itself, also with no threshold in VT; below it, it only adds what
it asks for. A zone without its power adds nothing and never starts the boiler: it is heated with
the others. With no threshold in VT only a zone's own watts start it.

**The start.** The sum of either way is full, or a zone by power is at its own watts, and one of
the zones with a part in it is reported open. By power that begins the call at once. By temperature
it must hold for ``lasts_s``, which is that way's alone. A break that begins with the relay's pause
of a zone that made the start does not begin that time anew while that zone rests, nor for
``break_s`` after; any other break does once it has lasted ``break_s``, whatever rests come later.

**The call** is one for the home, whichever way began it. It begins with the zones that count and
have a value; others join while the valve of a caller in it is open, or while a start holds. A
caller has reached its own limit and may call alone; the others have joined. Until the boiler has
run in it, the call is taken back once no start of either way holds. From then on it lasts until
no zone holds it. A zone that is unsure, out of use, unread or gone holds nothing.

**The end by temperature** is each zone's own: it holds the call until it is ``end_k`` above its
setpoint. One that may not call alone does so while the valve of another zone in the call is open;
without one, as its setting says.

**The end by power** is where the start is, less ``hysteresis_w``. The zones by power hold the call
together while their sum is not under VT's threshold less those watts, or one of them is not under
its own watts less them; the sum, and a zone, only once it has reached its start in this call, and
again once it has been under its end. So a sum on the edge does not switch the boiler to and fro.
Where the hysteresis is as large as the start, they hold it until they ask for nothing. As at the
start, only the zones with an open valve count: the watts of a relay in its pause hold nothing,
unless its actuator outlasts that pause and is taken for open (``zone``). The zone keeps its place
in the call and counts again once its relay is on. A zone that may not call alone still fills no
more than the others, unless its setting lets it be heated on alone.

**Heat** is given in one place: first the water's way, then the boiler. Only a valve of a zone that
holds the call begins a burn, and VT counts its own delay from there, so that valve must stay open
all the while; where it shuts on the way, the next "heat" waits until VT has taken the "no heat".
While the boiler runs, a valve open long enough carries the burn on, also that of another zone that
may call alone. With all these valves shut there is no heat, at once; by temperature the call
itself goes on through a relay's pause.

**Held off.** While something else holds the heating off (``HouseInput.held_off``), a "heat"
becomes "no heat"; nothing else changes. The starts, the call, its zones and what holds it are
worked out as without it, so a call the boiler has run in goes on through it, and when it ends a
"heat" is given as any other. The reason says it wherever the zones need heat enough, and for long
enough, for a start or the call goes on, also while no valve is open: a valve would not bring the
heat then, and the reason would flip with each relay's cycle. Where they need too little, not yet
for long enough, or cannot be read, "no heat" keeps its own reason, and "defer" stays.

**What is not known does not ask.** A zone the plugin cannot read adds nothing and holds nobody
back. Only wrong parameters or no usable clock give "defer", with the state cleared: the plugin
itself does not work then, and VT's own thresholds are the safety net the installer sets.

No minimum burn, no minimum rest: the boiler's run times are its own or its controller's. The
defaults and their basis are in ``params``.
"""

from __future__ import annotations

import math
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Final

from .params import (
    HouseParams,
    Keep,
    Way,
    ZoneSettings,
    calls_from_own,
    house_errors,
    least_shortage,
    own_limit,
    own_limit_w,
    usable_power,
    usable_threshold,
)
from .zone import SHORTFALL_TOLERANCE_K, Block, ZoneResult, _reaches, _since, _start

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
    HELD_OFF = "held_off"
    """The zones need heat enough, or the call goes on, but something else holds the heating off."""
    NOTHING = "nothing"
    """No zone has a value."""
    BELOW_LIMIT = "below_limit"
    """The values fill the sum of neither way, open or not; or they fill only the one by power, and
    only with zones whose valves are shut, beside an open one that asks for too little."""
    NOT_ALONE = "not_alone"
    """They would fill one, but only with a zone that may not call alone."""
    TOO_SHORT = "too_short"
    """By temperature a start holds, but not yet for its time."""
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
    """By power, and has a request, but without its power or VT's threshold it fills nothing."""
    CLOSED = "closed"
    """Has a value, but its valve is shut."""
    HEAD_OFF = "head_off"
    """Has a value, or is in the call, but its heads are all switched off, whatever their valves
    report."""
    OPENING_UNKNOWN = "opening_unknown"
    """Has a value, its opening unknown."""
    WARM = "warm"
    """By temperature: no shortage."""
    QUIET = "quiet"
    """By power: no request that counts; or out of use."""
    UNSURE = "unsure"
    """Its thermometer is silent."""
    NO_PERCENT = "no_percent"
    """By power, but VT gives no percentage for it."""
    UNREADABLE = "unreadable"
    """Its state unknown."""


@dataclass(frozen=True, slots=True)
class ZoneShare:
    """One zone's part in a decision."""

    role: Role
    value: float | None
    """Its shortage in kelvin or its request, by its way; None: nothing that counts."""
    part: float
    """What it fills of its own way's sum: 0 unless it counts; 1 at least from its own limit on,
    and while its own watts hold the call."""
    own_limit: float | None
    """By temperature the shortage at which it acts, in kelvin; by power the watts from which it
    starts the boiler by itself, None where it never does (``params.own_limit_w``). None while its
    way is not chosen."""
    member: str | None
    """"caller" or "joined" in the call, None outside it."""
    holds: bool
    """It holds the call."""
    weight: float
    asked_w: float | None = None
    """By power: the watts it asks for, counting or not; None without its power or a request."""
    end_w: float | None = None
    """By power, while its own watts hold the call: they do so until it asks for less than this;
    0: until it asks for nothing."""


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
    heads_off: bool = False
    """Its heads are all switched off: only for its role, the decision goes by ``result``."""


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
    held_off: bool = False
    """Whether something else holds the heating off; only True does."""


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
    """Since when a start by temperature holds, when it broke, and the zones that made it; in a
    break only those that have rested since it began."""
    lasted: bool = False
    """That start has held for as long as it must."""
    sum_on: bool = False
    """By power: the sum has reached VT's threshold in this call and has not fallen under its end
    since."""
    own_on: frozenset[str] = frozenset()
    """…and the zones of which the same is true of their own watts."""


@dataclass(frozen=True, slots=True)
class Decision:
    outcome: Outcome
    reason: HouseReason
    state: HouseState
    zones: Mapping[str, ZoneShare]
    """One share per zone given; empty on wrong parameters or no clock."""
    shortage_fill: float | None = None
    """The sum by temperature: 1 is the start. None: no zone by temperature has a say."""
    asked_w: float | None = None
    """The watts all the counting zones by power ask for, nothing held back. None: no such zone in
    the home."""
    end_w: float | None = None
    """While the sum by power holds the call: it does so until the sum is less than this; 0: until
    the zones ask for nothing."""


@dataclass(frozen=True, slots=True)
class _Judged:
    """One zone judged by its way."""

    call: ZoneCall
    result: ZoneResult
    way: Way | None
    weight: float
    may: bool
    """It may call alone."""
    in_use: bool
    read: float | None
    """The shortage or the request, by its way; None: nothing to read."""
    value: float | None
    """``read`` where the zone has a say and it counts."""
    own: float | None
    """Its own limit, in kelvin or in watts."""
    part: float | None
    """What it adds to its way's sum where it counts; None: no value, or it cannot be worked
    out."""
    asked_w: float | None
    written_w: float | None
    """By power: the watts written in for it, its power at the most."""
    at_own: bool
    """At its own limit: enough for a start of its own."""
    alone: bool
    """By power: at the watts written in for it, or not yet under their end: it starts or holds
    the call whatever the sum is."""
    stays: bool
    """Its setting lets it be heated on alone where it may not call alone."""
    done: bool

    @property
    def has_say(self) -> bool:
        return self.in_use and not self.result.unsure and self.read is not None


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


def _asks(request: float) -> bool:
    """Whether a request is one at all: over 0, its rounding allowed for."""
    return request > SHORTFALL_TOLERANCE_K


def _judge(call: ZoneCall, params: HouseParams, threshold_w: float | None, own_on: bool) -> _Judged:
    """The zone by its way: what is read of it, its own limit, its part, and whether it is done.
    ``own_on``: by power it has reached its own watts in this call."""
    result, settings = call.result, call.settings
    weight = _finite(call.weight)
    if weight is None or not params.weight_min <= weight <= params.weight_max:
        weight = 1.0
    way = settings.way if isinstance(settings.way, Way) else None
    in_use = result.blocked is None or result.blocked in UNREADABLE
    may = settings.may_call is not False
    read = value = part = own = asked = written_w = None
    over = at_own = alone = False
    if way is Way.TEMPERATURE:
        read, own = result.shortage_k, own_limit(params, settings, weight)
        over = read is not None and _reaches(-read, params.end_k)
    elif way is Way.PERCENT:
        read = result.demand if call.has_percent is not False else None
        own = own_limit_w(settings, call.power_w, threshold_w)
        over = read is not None and not _asks(read)
    if read is not None and in_use and not result.unsure:
        counts = _asks(read) if way is Way.PERCENT else _reaches(read, least_shortage(params))
        value = read if counts else None
    if way is Way.TEMPERATURE and value is not None and own is not None:
        at_own = _reaches(value, own)
        part = max(value / own, 1.0) if at_own else value / own
    elif way is Way.PERCENT:
        power, threshold = usable_power(call.power_w), usable_threshold(threshold_w)
        asked = None if power is None or read is None else read * power
        if value is not None and power is not None:
            part = None if threshold is None else value * power / threshold
            level = calls_from_own(settings, power)
            written_w = None if level is None else level * power
            at_own = (level is not None and _reaches(value, level)) or (
                part is not None and _reaches(part, 1.0)
            )
            if level is not None:
                level -= params.hysteresis_w / power if own_on else 0.0
                alone = _reaches(value, level)
    return _Judged(
        call=call,
        result=result,
        way=way,
        weight=weight,
        may=may,
        in_use=in_use,
        read=read,
        value=value,
        own=own,
        part=part,
        asked_w=asked,
        written_w=written_w,
        at_own=at_own,
        alone=alone,
        stays=settings.keep is not Keep.NEVER,
        done=not in_use or result.unsure or read is None or over or result.gone,
    )


def _parts(
    zones: Mapping[str, _Judged], way: Way, *, held: Collection[str] = ()
) -> dict[str, float]:
    """What each of these zones that calls by ``way`` fills of that way's sum. The largest part,
    where its zone may not call alone, is held to the sum of the others; not where the zone has its
    place in the call already (``held``) and its setting lets it be heated on alone."""
    parts = {
        zone: judged.part
        for zone, judged in zones.items()
        if judged.way is way and judged.part is not None
    }
    if parts:
        largest = max(parts, key=parts.__getitem__)
        judged = zones[largest]
        if not (judged.may or (judged.stays and largest in held)):
            others = math.fsum(part for zone, part in parts.items() if zone != largest)
            parts[largest] = min(parts[largest], others)
    return parts


def _full(parts: Iterable[float], level: float = 1.0) -> bool:
    """Whether the sum reaches ``level``; nothing at all never does."""
    total = math.fsum(parts)
    return total > 0.0 and _reaches(total, level)


def _any_open_now(zones: Mapping[str, _Judged], parts: Mapping[str, float]) -> bool:
    """Whether one of the zones with a part in the sum is reported open."""
    return any(part > 0.0 and zones[zone].result.open_now for zone, part in parts.items())


def _end_level(state: HouseState, params: HouseParams, threshold_w: float | None) -> float:
    """By power: the sum from which a call goes on, as a share of VT's threshold: 1 until the sum
    has reached it in this call, then less by the hysteresis."""
    threshold = usable_threshold(threshold_w)
    if not state.sum_on or threshold is None:
        return 1.0
    return 1.0 - params.hysteresis_w / threshold


def _end_w(start_w: float | None, params: HouseParams) -> float | None:
    """The watts under which what began at ``start_w`` ends."""
    return None if start_w is None else max(start_w - params.hysteresis_w, 0.0)


def _heat(
    state: HouseState,
    given: HouseInput,
    zones: Mapping[str, _Judged],
    full: set[str],
    holders: set[str],
) -> bool:
    """Whether the water has its way: the only place that gives heat. ``full``: the zones in the
    call whose way still holds one."""

    def ready(valve: ZoneResult) -> bool:
        """Open long enough, or in its run since before this "heat"."""
        since, heat_since = valve.open_since, state.heat_since
        return valve.open or (since is not None and heat_since is not None and since <= heat_since)

    held = [zones[zone].result for zone in holders]
    if given.boiler_on is True and state.heating:
        # a burn that runs may be carried by any zone that may call alone, if one is in the call
        if any(zones[zone].may for zone in full):
            held += [zone.result for zone in zones.values() if zone.may]
        return any(ready(valve) for valve in held)
    if given.boiler_on is True:  # VT could not stop it, or it began by itself
        return any(valve.open for valve in held)
    if state.heating:
        return any(valve.open_now and ready(valve) for valve in held)
    return given.off_taken is True and any(valve.open_now for valve in held)


def _why_heat(counting: Collection[_Judged], starts: Collection[Way], asked: float) -> HouseReason:
    """``starts``: the ways whose start holds; ``asked``: the sum by power. By power a sum or a
    zone that is under its start, but not yet under its end, only goes on."""
    alone = {zone.way for zone in counting if zone.may and zone.at_own}
    if any(way in alone for way in starts):
        return HouseReason.ALONE
    if Way.TEMPERATURE in starts or (Way.PERCENT in starts and _reaches(asked, 1.0)):
        return HouseReason.TOGETHER
    return HouseReason.LASTING


def _ways_filled(zones: Mapping[str, _Judged]) -> list[Way]:
    """The ways these zones would start the boiler by, were their valves all open."""
    return [
        way
        for way in Way
        if _full(_parts(zones, way).values())
        or any(zone.at_own and zone.may for zone in zones.values() if zone.way is way)
    ]


_AWAITS_A_VALVE: Final = frozenset(
    {HouseReason.RESTING, HouseReason.NOT_OPEN, HouseReason.OPENING_UNKNOWN}
)
"""The reasons for no heat that say that the zones need enough of it."""


def _why_idle(
    zones: Mapping[str, _Judged], holders: set[str], starts: Collection[Way]
) -> HouseReason:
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
    enough = _ways_filled(asking)
    if not enough:
        for way in Way:
            if _full(z.part for z in asking.values() if z.way is way and z.part is not None):
                return HouseReason.NOT_ALONE
        return HouseReason.BELOW_LIMIT
    if Way.TEMPERATURE in starts:
        return HouseReason.TOO_SHORT
    if any(not zone.result.opening_known for zone in asking.values() if zone.way in enough):
        return HouseReason.OPENING_UNKNOWN
    if enough == [Way.PERCENT]:
        counting = {zone: judged for zone, judged in asking.items() if judged.result.counts}
        by_power = [judged for judged in counting.values() if judged.way is Way.PERCENT]
        if by_power and Way.PERCENT not in _ways_filled(counting):
            if _full(judged.part for judged in by_power if judged.part is not None):
                return HouseReason.NOT_ALONE
            return HouseReason.BELOW_LIMIT
    return HouseReason.NOT_OPEN


def _role(zone: _Judged, caller: bool | None) -> Role:
    """What the zone does; ``caller``: the place in the call it fills now, None outside it."""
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
    if caller is None and zone.value is not None and zone.part is None and not zone.alone:
        return Role.NO_POWER
    wants = caller is not None or zone.value is not None
    if zone.call.heads_off is True and wants and result.opening_known and not result.counts:
        return Role.HEAD_OFF
    if caller is True or (counts and zone.may and zone.at_own):
        return Role.CALLS
    if caller is False or counts:
        return Role.ADDS
    if zone.value is None:
        return Role.WARM if by_temperature else Role.QUIET
    if not result.opening_known:
        return Role.OPENING_UNKNOWN
    return Role.CLOSED


def _defer(reason: HouseReason) -> Decision:
    return Decision(outcome=Outcome.DEFER, reason=reason, state=HouseState(), zones={})


def decide(state: HouseState, given: HouseInput, params: HouseParams, now: object) -> Decision:
    """The plugin's answer at ``now`` (seconds, any monotonic origin), from its previous state."""
    if house_errors(params):
        return _defer(HouseReason.BAD_PARAMS)
    clock = _finite(now)
    if clock is None:
        return _defer(HouseReason.NO_CLOCK)

    zones = {
        zone: _judge(call, params, given.threshold_w, zone in state.own_on)
        for zone, call in given.zones.items()
    }
    counting = {zone: judged for zone, judged in zones.items() if judged.result.counts}
    short, asking = _parts(counting, Way.TEMPERATURE), _parts(counting, Way.PERCENT)
    alone = {zone for zone, judged in counting.items() if judged.alone}
    level = _end_level(state, params, given.threshold_w)
    starts: set[Way] = set()
    if _full(short.values()) and _any_open_now(zones, short):
        starts.add(Way.TEMPERATURE)
    if (alone or _full(asking.values(), level)) and _any_open_now(
        zones, asking | dict.fromkeys(alone, 1.0)
    ):
        starts.add(Way.PERCENT)

    # by power, what holds a call: as for a start, only the zones that count. A relay in its pause
    # keeps its place in the call, but its watts hold nothing
    own_on = frozenset(alone)
    sum_on = _full(_parts(counting, Way.PERCENT, held=state.members).values(), level)

    # by temperature: since when the start holds, when it broke, who made it
    holds = Way.TEMPERATURE in starts
    since, broke, makers = state.start_since or (None, None, frozenset())
    if broke is not None and clock - broke >= params.break_s:
        since = None
    served = state.lasted and since is not None
    if holds:
        since = _start(since, clock)
        makers = frozenset(zone for zone, part in short.items() if part > 0.0)
    else:  # only a rest that began the break bridges it, and only once
        makers = frozenset(z for z in makers if z in zones and zones[z].result.resting)
    broke = _since(broke, not holds and not makers, clock)
    lasted = holds and since is not None and clock - since >= params.lasts_s
    served = served or lasted

    # the call: who is in it, and for whom it goes on
    on, ran, before = state.on, state.ran, state.members
    if on:
        ran = ran or given.boiler_on is not False
        on = ran or Way.PERCENT in starts or (holds and served)  # else taken back
    elif lasted or Way.PERCENT in starts:
        on, ran, before = True, given.boiler_on is not False, {}
    members: dict[str, bool] = {}
    full: set[str] = set()  # those in it whose way still holds a call
    holders: set[str] = set()

    def in_full(zone: str) -> bool:
        """By power a zone is only heated along while its valve is shut, and once neither the sum
        nor a zone holds the call."""
        judged = zones[zone]
        return judged.way is not Way.PERCENT or (judged.result.counts and (sum_on or bool(own_on)))

    if on:
        members = {
            zone: zones[zone].may and (caller or zones[zone].at_own)
            for zone, caller in before.items()
            if zone in zones and not zones[zone].done
        }
        if starts or any(
            caller and zones[zone].result.counts and in_full(zone)
            for zone, caller in members.items()
        ):
            for zone, judged in zones.items():
                joins = judged.result.counts and judged.value is not None and not judged.done
                if zone not in members and joins:
                    members[zone] = judged.may and judged.at_own
        own_on = own_on.intersection(members)
        full = {zone for zone in members if in_full(zone)}
        open_ones = {zone for zone in full if zones[zone].result.counts}
        for zone in full:
            judged = zones[zone]
            alone_too = judged.stays and (sum_on if judged.way is Way.PERCENT else judged.at_own)
            if judged.may or alone_too or open_ones - {zone}:
                holders.add(zone)
        on = bool(holders)
    if not on:
        ran, members, full, sum_on, own_on = False, {}, set(), False, frozenset()

    def filling(zone: str) -> bool | None:
        """Its place in the call, as it fills it now. By power: only while its watts are in the sum,
        and as a caller only while the sum or a zone holds the call."""
        if zone not in members or (zones[zone].way is Way.PERCENT and zone not in counting):
            return None
        return members[zone] and zone in full

    ready = on and _heat(state, given, zones, full, holders)
    held_off = given.held_off is True
    heat = ready and not held_off
    heat_since = _start(state.heat_since if state.heating else None, clock) if heat else None
    if heat:
        reason = _why_heat(counting.values(), starts, math.fsum(asking.values()))
    else:
        reason = _why_idle(zones, holders, starts)
        if held_off and (ready or reason in _AWAITS_A_VALVE):
            reason = HouseReason.HELD_OFF
    return Decision(
        outcome=Outcome.HEAT if heat else Outcome.IDLE,
        reason=reason,
        state=HouseState(
            heating=heat,
            heat_since=heat_since,
            on=on,
            ran=ran,
            members=members,
            start_since=None if since is None else (since, broke, makers),
            lasted=served,
            sum_on=sum_on,
            own_on=own_on,
        ),
        zones={
            zone: ZoneShare(
                role=_role(judged, filling(zone)),
                value=judged.value,
                part=max(short.get(zone, asking.get(zone, 0.0)), 1.0 if zone in alone else 0.0),
                own_limit=judged.own,
                member=_PLACE[members.get(zone)],
                holds=zone in holders,
                weight=judged.weight,
                asked_w=judged.asked_w,
                end_w=_end_w(judged.written_w, params) if zone in own_on else None,
            )
            for zone, judged in zones.items()
        },
        shortage_fill=(
            math.fsum(short.values())
            if any(zone.way is Way.TEMPERATURE and zone.has_say for zone in zones.values())
            else None
        ),
        asked_w=(
            math.fsum(
                zone.asked_w or 0.0
                for zone in counting.values()
                if zone.way is Way.PERCENT and zone.value is not None
            )
            if any(zone.way is Way.PERCENT for zone in zones.values())
            else None
        ),
        end_w=_end_w(usable_threshold(given.threshold_w), params) if sum_on else None,
    )
