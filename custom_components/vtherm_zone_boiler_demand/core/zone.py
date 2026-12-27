"""One zone's request for heat. A zone is one VT thermostat.

**One end for every request.** A zone that has begun to ask goes on until it has **reached its
setpoint**, whichever rule below made it ask: until it is short of it by less than ``reached_k``,
or, with ``reached_k`` 0, until it is exactly at it or above (own rule). Only the power criterion
has an end of its own. ``reached_k`` stands under every start, so a start and an end never hold at
once.

A zone asks **fully** (1) on its demand — the valve opening or the duty, 0–1 — from
``request_on`` (ASHRAE Guideline 36) until its demand is below ``request_off`` while it has reached
its setpoint; then at once. With ``demand_rule`` off the demand neither begins nor holds a full
request, and the other rules stay as they are.

The demand alone is not enough (VT #2345: a cold zone held at a low duty beside warm zones): a
zone short of its setpoint by ``wait_on_k`` for ``wait_s`` asks fully whatever its demand — the
bounded wait (own rule; the literature is silent). Before it has asked, a dip under ``wait_on_k``
restarts the wait only once the dip has held ``persist_s``; once it has asked, it is released only
when the zone has stayed at its setpoint, reached as above, for ``persist_s``.

A **very cold** zone does not wait: ``level2_shortfall_k`` or more below its setpoint for
``level_s`` — the shortfall of grade 2 — it asks fully at once, whatever its demand (own rule, on
Guideline 36's shortfall for two requests). It is released as the wait is, not with the grade.

Otherwise a zone asks **partly** (½) on a lasting demand or a moderate shortfall. The lasting
demand is judged on the time-weighted mean of the demand over a window of max(the zone's cycle,
``persist_s``) — the behaviour definition's "the cycle's mean counts", since VT recomputes the
demand within a cycle: at each window's end it turns on at a mean of ``lasting_on`` or more and
off at a mean below ``lasting_off`` in a zone that has reached its setpoint by then (own rule). The
moderate shortfall turns on once the zone is ``partial_on_k`` short for ``persist_s`` and off once
it has stayed at its setpoint for ``persist_s`` (VT #2367's rule as the variant; G36's zone
shortfall held "for 2 minutes" as the structure).

The request is the zone's own; whether the house counts it is the opening's matter: ``open`` is
True once VT has reported the zone's emitter active for ``opening_s`` (0: the call follows the
relay's ON phase), at once at the zone's first reading (below). An unknown opening is not open.
The opening never changes the request.

**A short OFF phase.** A valve on a thermal actuator closes about as slowly as it opens (assumed),
so a relay that goes off for a moment has not shut it. A zone that counts as open stays so while
its emitter is reported closed, for less than ``opening_s`` and only where the OFF phase to expect,
(1 − demand) × cycle, is shorter than that; the emitter active again, the opening goes on. A cycle
under ``SHORT_OFF_CYCLE_S`` is taken as that long: there every OFF phase is short, however little
the valve opens in between, so the demand alone tells (own rule). Before,
on VT's default 5-minute cycle, each boiler run lasted the ON phase less ``opening_s``, 2 minutes
at most (own rule, the simulator; the owner, 2026-12-26). Where a longer OFF phase is to come, the
demand is 0, or the demand or the cycle is unknown, the zone is closed at once, and so it is where
it had not counted yet; closed for ``opening_s`` or more, the next opening waits the whole delay. A
zone counted at its first reading (below) is held the same way. The zone's input does not tell a
relay from a valve, nor a relay that is off from one VT cannot reach, which VT reports as closed:
all are held alike, for less than ``opening_s``.

The power criterion counts the zone's demand
(``power_demand``) only while it is ``power_short_on_k`` short of its setpoint, until it falls
under ``power_short_off_k`` (VT #2345's 0.1 K); the house counts it only while the zone is open.

The shortfall grades 2 and 3 (``level2_shortfall_k``, ``level3_shortfall_k`` held ``level_s``) are
reported beside the request. Grade 2's shortfall, held, asks as above; the grade itself, kept
until ``level_release_k`` under its threshold, asks nothing, and grade 3 is information only.

A shortfall is the difference of two decimal temperatures, which floating point rounds: 17.4 − 15.4
comes out just under 2. Every limit on the shortfall is therefore met from
``SHORTFALL_TOLERANCE_K`` below it, and every release begins only under that same mark, so a start
and a release never hold at once.

**The first reading.** The first time a zone is known at all — fresh, and either heating with a
demand or a shortfall and a known opening, or off, or with its window open — is remembered
(``seen``) for as long as its state is carried. An emitter VT reports active at that very reading
counts as open at once: nothing says how long it has been open. Every later opening waits
``opening_s``. So a zone first read off, or with its emitter closed, has no such exception left.
An off zone without fresh data does not use it up: VT shows a thermostat it has not started yet
as off.

A zone that is off, has its window open, has wrong parameters or no usable clock asks nothing,
and its timers are cleared. A zone that is stale, has no data, or whose mode or window is unknown
is unknown: it asks nothing at once, but its state is kept for less than ``persist_s``, so a short
gap neither starts nor restarts its timers. The same holds for one signal alone: an unknown demand
or shortfall asks nothing from the rules that use it, whose state is kept for less than
``persist_s``; a whole-zone gap counts as both signals unknown. The two rules on the demand use the
shortfall only for their end: unknown for less than ``persist_s`` it ends neither, and from then on
a low demand ends them by itself. ``seen`` survives all of these. A value of the wrong type, out of
range, NaN or infinite is unknown — never read as a full valve or a cold zone. The defaults and
their basis are in ``params``.

**A gap in the opening.** While the opening is unknown, or the whole zone is, the zone is not
open, but the opening's start is kept as long as the gap, from its first step to now, is shorter
than both ``persist_s`` and ``OPENING_GAP_S`` (own rule): an emitter active again after a short
gap goes on with its delay, the gap's time counted, or is open at once if it had served it. A
longer gap clears the start, and so does an emitter reported closed, unless the zone is known and
stays open through a short OFF phase: the next opening waits the whole delay.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from enum import StrEnum

from .params import ZoneParams, zone_errors

LOWEST_C = -40.0
HIGHEST_C = 60.0
CYCLE_MIN_S = 60.0
"""VT's shortest cycle, 1 min."""
CYCLE_MAX_S = 60000.0
"""VT's longest cycle, 1000 min."""
OPENING_GAP_S = 120.0
"""A gap in the opening this long restarts it, however long ``persist_s`` is; a draft."""
SHORT_OFF_CYCLE_S = 300.0
"""The shortest cycle a short OFF phase is judged on: VT's default, the shortest simulated."""
OFF_TOLERANCE_S = 1e-6
"""An expected OFF phase this little under ``opening_s`` is not shorter: only rounding tells."""
SHORTFALL_TOLERANCE_K = 1e-6
"""How far under a limit a shortfall still meets it: far above the rounding of a subtraction, far
below what a sensor tells apart."""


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
    VERY_COLD = "very_cold"
    """The wait ended, or joined, by the shortfall of grade 2; kept until its release."""
    LASTING_DEMAND = "lasting_demand"
    PARTIAL_SHORTFALL = "partial_shortfall"


@dataclass(frozen=True, slots=True)
class ZoneInput:
    """What is known of a zone at one moment, as read from VT (P4)."""

    heating_allowed: object
    """True when VT lets the zone heat (a mode that heats, not stopped by VT); False blocks;
    anything else is unknown."""
    window_open: object
    """False when the window is shut; True blocks; anything else is unknown."""
    fresh: object
    """True when the data are recent; anything else makes the zone unknown."""
    demand: object
    """The valve opening or the duty, 0–1."""
    current: object
    """The zone's temperature, °C."""
    target: object
    """Its setpoint, °C."""
    opening: object
    """VT's verdict on the zone's emitter: True open, False closed, anything else unknown (not
    open)."""
    cycle_s: object
    """The zone's cycle in seconds."""


@dataclass(frozen=True, slots=True)
class ZoneState:
    """What a zone carries from one step to the next."""

    requesting: bool = False
    cold_since: float | None = None
    """The bounded wait's start."""
    dip_since: float | None = None
    """A pending dip under ``wait_on_k`` before the wait has asked."""
    waited: bool = False
    """The wait has asked."""
    warm_since: float | None = None
    """The asked wait's pending release."""
    lasting: bool = False
    lasting_start: float | None = None
    """The lasting window's start."""
    lasting_at: float | None = None
    """The last step the window has counted."""
    lasting_last: float | None = None
    """The demand read at that step; None when it was unknown."""
    lasting_area: float = 0.0
    """∫ demand dt over the window's known time, in demand × s."""
    lasting_known_s: float = 0.0
    """The window's known time, s."""
    partial: bool = False
    partial_since: float | None = None
    eligible: bool = False
    """Counted by the power criterion."""
    open_since: float | None = None
    """The opening's start, kept through a short gap."""
    level2_since: float | None = None
    level3_since: float | None = None
    grade: int = 0
    unknown_since: float | None = None
    """The whole zone unknown: stale or no data."""
    demand_unknown_since: float | None = None
    shortfall_unknown_since: float | None = None
    seen: bool = False
    """The zone has been known once: its first reading is past."""
    opening_unknown_since: float | None = None
    """The start of a gap in the opening: the opening, or the whole zone, unknown."""
    very_cold: bool = False
    """The asked wait was ended, or joined, by the shortfall of grade 2."""
    counted: bool = False
    """The zone has counted as open since ``open_since``."""
    closed_since: float | None = None
    """The emitter's OFF phase through which the zone still counts: its start."""


@dataclass(frozen=True, slots=True)
class ZoneResult:
    """A zone's request at one moment, with why, and the state for the next step."""

    request: float
    """0.0, 0.5 or 1.0."""
    reason: Reason
    open: bool
    """Counted as open now."""
    opening_known: bool
    """VT's verdict on the opening is True or False."""
    grade: int
    """0, 2 or 3: how far below its setpoint the zone is; the request does not follow it."""
    blocked: Block | None
    demand: float | None
    shortfall: float | None
    power_demand: float
    """The demand the power criterion counts while the zone is open (the house applies the
    opening)."""
    waiting_s: float
    state: ZoneState


def _finite(value: object) -> float | None:
    """The value as a finite number; None for anything else (an int too large for a float too)."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    try:
        number = float(value)
    except OverflowError:
        return None
    return number if math.isfinite(number) else None


def demand_of(value: object) -> float | None:
    """A demand 0–1; None for anything else, a percentage given as 45 included."""
    number = _finite(value)
    return number if number is not None and 0.0 <= number <= 1.0 else None


def temperature_of(value: object) -> float | None:
    """A plausible zone temperature or setpoint in °C; None for anything else."""
    number = _finite(value)
    return number if number is not None and LOWEST_C <= number <= HIGHEST_C else None


def cycle_of(value: object) -> float | None:
    """A zone's cycle in seconds within VT's 1–1000 min; None for anything else."""
    number = _finite(value)
    return number if number is not None and CYCLE_MIN_S <= number <= CYCLE_MAX_S else None


def _start(previous: float | None, now: float) -> float:
    """A timer's start: kept if set and not later than ``now`` (a clock gone back), else now."""
    return previous if previous is not None and previous <= now else now


def _since(previous: float | None, holds: bool, now: float) -> float | None:
    """A timer's start while its condition holds; None once it does not."""
    return _start(previous, now) if holds else None


def _reaches(short: float, limit: float) -> bool:
    """Whether the shortfall is at least ``limit``, its rounding allowed for. A release "under" a
    limit is exactly the opposite: with the start's limit at or above the release's, the two never
    hold at once, however near they are."""
    return short >= limit - SHORTFALL_TOLERANCE_K


def _reached(short: float, params: ZoneParams) -> bool:
    """Whether the zone has reached its setpoint, the one end of every request. The second half
    is for ``reached_k`` 0, where a zone exactly at its setpoint has reached it; every start is
    far above it."""
    return not _reaches(short, params.reached_k) or short <= SHORTFALL_TOLERANCE_K


def _blocked(
    block: Block,
    demand: float | None,
    shortfall: float | None,
    opening_known: bool,
    state: ZoneState,
) -> ZoneResult:
    return ZoneResult(
        0.0, Reason.NONE, False, opening_known, 0, block, demand, shortfall, 0.0, 0.0, state
    )


def _pause(state: ZoneState, now: float) -> ZoneState:
    """The lasting window paused: the interval up to now counted, the demand unknown from now."""
    if state.lasting_start is None:
        return state
    area, known = state.lasting_area, state.lasting_known_s
    at, last = state.lasting_at, state.lasting_last
    if at is not None and last is not None and at <= now:
        area += last * (now - at)
        known += now - at
    return replace(
        state, lasting_at=now, lasting_last=None, lasting_area=area, lasting_known_s=known
    )


def _without_lasting(state: ZoneState) -> ZoneState:
    return replace(
        state,
        lasting=False,
        lasting_start=None,
        lasting_at=None,
        lasting_last=None,
        lasting_area=0.0,
        lasting_known_s=0.0,
    )


def _without_demand(state: ZoneState) -> ZoneState:
    """The demand rules' state at its defaults."""
    return replace(_without_lasting(state), requesting=False)


def _without_shortfall(state: ZoneState) -> ZoneState:
    """The shortfall rules' state at its defaults."""
    return replace(
        state,
        cold_since=None,
        dip_since=None,
        waited=False,
        warm_since=None,
        partial=False,
        partial_since=None,
        eligible=False,
        level2_since=None,
        level3_since=None,
        grade=0,
        very_cold=False,
    )


def _opening_gap(state: ZoneState, params: ZoneParams, now: float) -> tuple[float | None, float]:
    """In a gap of the opening, or at its end: the opening's start (None once the gap has been
    too long) and the gap's start."""
    since = _start(state.opening_unknown_since, now)
    short = now - since < min(params.persist_s, OPENING_GAP_S)
    return state.open_since if short else None, since


def _stays_open(
    since: float, demand: float | None, cycle: float | None, params: ZoneParams, now: float
) -> bool:
    """Whether a zone that counted stays open with its emitter closed ``since``: for less than
    ``opening_s``, and only in an OFF phase to be shorter than that."""
    if demand is None or cycle is None or demand <= 0.0:
        return False
    expected = (1.0 - demand) * max(cycle, SHORT_OFF_CYCLE_S)
    return now - since < params.opening_s and expected < params.opening_s - OFF_TOLERANCE_S


def _unknown(state: ZoneState, closed: bool, params: ZoneParams, now: float) -> ZoneState:
    """A stale zone or one without data: its state kept under ``persist_s``, cleared from it.

    The spell counts as both signals unknown: each signal keeps its own unknown clock if it has
    one, else starts it with the spell's, and a signal unknown for ``persist_s`` loses its rules'
    state (its clock kept). The spell is a gap in the opening too; an emitter reported ``closed``
    during it ends the opening at once.
    """
    since = _start(state.unknown_since, now)
    open_since, gap_since = _opening_gap(state, params, now)
    if now - since >= params.persist_s:
        return ZoneState(unknown_since=since, seen=state.seen, opening_unknown_since=gap_since)
    open_since = None if closed else open_since
    kept = replace(
        _pause(state, now),
        requesting=state.requesting and params.demand_rule,
        unknown_since=since,
        open_since=open_since,
        opening_unknown_since=gap_since,
        counted=state.counted and open_since is not None,
        closed_since=None if open_since is None else state.closed_since,
    )
    demand_since = _signal_since(state.demand_unknown_since, since, now)
    if now - demand_since >= params.persist_s:
        kept = _without_demand(kept)
    shortfall_since = _signal_since(state.shortfall_unknown_since, since, now)
    if now - shortfall_since >= params.persist_s:
        kept = _without_shortfall(kept)
    return replace(kept, demand_unknown_since=demand_since, shortfall_unknown_since=shortfall_since)


def _signal_since(previous: float | None, since: float, now: float) -> float:
    """A signal's unknown clock in a whole-zone spell: kept if set and not later than ``now``,
    else the spell's start."""
    return previous if previous is not None and previous <= now else since


def _new_window(state: ZoneState, demand: float, now: float) -> ZoneState:
    return replace(
        state,
        lasting_start=now,
        lasting_at=now,
        lasting_last=demand,
        lasting_area=0.0,
        lasting_known_s=0.0,
    )


def _demanding(state: ZoneState, demand: float, may_end: bool, params: ZoneParams) -> bool:
    """The full request by demand: on at ``request_on``; off under ``request_off`` where the
    shortfall lets it end (``may_end``); never with ``demand_rule`` off."""
    if not params.demand_rule:
        return False
    if state.requesting:
        return demand >= params.request_off or not may_end
    return demand >= params.request_on


def _lasting(
    state: ZoneState, demand: float, may_end: bool, hold: float, params: ZoneParams, now: float
) -> ZoneState:
    """The lasting demand, on the time-weighted mean over a tumbling window of ``hold``: on at
    ``lasting_on``; off under ``lasting_off`` where the shortfall at the window's end lets it end
    (``may_end``)."""
    start, at = state.lasting_start, state.lasting_at
    if start is None or at is None or start > now or at > now:
        return _new_window(state, demand, now)
    area, known = state.lasting_area, state.lasting_known_s
    if state.lasting_last is not None:
        area += state.lasting_last * (now - at)
        known += now - at
    if now - start < hold:
        return replace(
            state, lasting_at=now, lasting_last=demand, lasting_area=area, lasting_known_s=known
        )
    lasting = state.lasting
    if known > 0.0:
        mean = area / known
        if lasting:
            lasting = mean >= params.lasting_off or not may_end
        else:
            lasting = mean >= params.lasting_on
    return _new_window(replace(state, lasting=lasting), demand, now)


def _wait(
    state: ZoneState, short: float, params: ZoneParams, now: float, very_cold: bool
) -> ZoneState:
    """The bounded wait: runs at ``wait_on_k``, ended at once in a ``very_cold`` zone; once asked,
    released once the zone has stayed at its setpoint."""
    cold = state.cold_since
    if cold is not None and cold > now:
        cold = now
    if very_cold:
        return replace(
            state,
            cold_since=_start(cold, now),
            dip_since=None,
            waited=True,
            warm_since=None,
            very_cold=True,
        )
    if state.waited:
        warm = _since(state.warm_since, _reached(short, params), now)
        if warm is not None and now - warm >= params.persist_s:
            return replace(
                state,
                waited=False,
                cold_since=None,
                dip_since=None,
                warm_since=None,
                very_cold=False,
            )
        return replace(state, cold_since=cold, dip_since=None, warm_since=warm)
    if _reaches(short, params.wait_on_k):
        cold = _start(cold, now)
        waited = now - cold >= params.wait_s
        return replace(state, cold_since=cold, dip_since=None, waited=waited, warm_since=None)
    if cold is None:
        return replace(state, dip_since=None, warm_since=None)
    dip = _start(state.dip_since, now)
    if now - dip >= params.persist_s:
        return replace(state, cold_since=None, dip_since=None, warm_since=None)
    return replace(state, cold_since=cold, dip_since=dip, warm_since=None)


def _partial(state: ZoneState, short: float, params: ZoneParams, now: float) -> ZoneState:
    """The moderate shortfall: on at ``partial_on_k``, off at the setpoint, each held."""
    if not params.partial_shortfall:
        return replace(state, partial=False, partial_since=None)
    changing = _reached(short, params) if state.partial else _reaches(short, params.partial_on_k)
    since = _since(state.partial_since, changing, now)
    if since is not None and now - since >= params.persist_s:
        return replace(state, partial=not state.partial, partial_since=None)
    return replace(state, partial_since=since)


def _grade(state: ZoneState, short: float, params: ZoneParams, now: float) -> ZoneState:
    """The shortfall grade, 2 or 3 held ``level_s``."""
    level2_since = _since(state.level2_since, _reaches(short, params.level2_shortfall_k), now)
    level3_since = _since(state.level3_since, _reaches(short, params.level3_shortfall_k), now)

    def held(grade: int, threshold: float, since: float | None) -> bool:
        reached = since is not None and now - since >= params.level_s
        kept = state.grade >= grade and _reaches(short, threshold - params.level_release_k)
        return reached or kept

    if held(3, params.level3_shortfall_k, level3_since):
        grade = 3
    elif held(2, params.level2_shortfall_k, level2_since):
        grade = 2
    else:
        grade = 0
    return replace(state, level2_since=level2_since, level3_since=level3_since, grade=grade)


def step_zone(state: ZoneState, given: ZoneInput, params: ZoneParams, now: object) -> ZoneResult:
    """The zone's request at ``now`` (seconds, any monotonic origin), from its previous state."""
    demand = demand_of(given.demand)
    current, target = temperature_of(given.current), temperature_of(given.target)
    shortfall = target - current if current is not None and target is not None else None
    opening_known = given.opening is True or given.opening is False

    cleared = ZoneState(seen=state.seen)
    if zone_errors(params):
        return _blocked(Block.BAD_PARAMS, demand, shortfall, opening_known, cleared)
    clock = _finite(now)
    if clock is None:
        return _blocked(Block.NO_CLOCK, demand, shortfall, opening_known, cleared)
    if given.heating_allowed is False or given.window_open is True:
        block = Block.ZONE_OFF if given.heating_allowed is False else Block.WINDOW_OPEN
        off = ZoneState(seen=state.seen or given.fresh is True)
        return _blocked(block, demand, shortfall, opening_known, off)
    known = given.heating_allowed is True and given.window_open is False
    if given.fresh is not True or not known:
        kept = _unknown(state, given.opening is False, params, clock)
        return _blocked(Block.STALE, demand, shortfall, opening_known, kept)
    if demand is None and shortfall is None:
        kept = _unknown(state, given.opening is False, params, clock)
        return _blocked(Block.NO_DATA, demand, shortfall, opening_known, kept)

    first_open = not state.seen and given.opening is True
    open_since, gap_since = state.open_since, state.opening_unknown_since
    if gap_since is not None or not opening_known:
        open_since, gap_since = _opening_gap(state, params, clock)
    cycle = cycle_of(given.cycle_s)
    closed_since = state.closed_since if open_since is not None else None
    if first_open:
        open_since, closed_since = clock - params.opening_s, None
    elif given.opening is True:
        if closed_since is not None and clock - closed_since >= params.opening_s:
            open_since = None  # closed too long between two readings: a new opening
        open_since, closed_since = _start(open_since, clock), None
    elif given.opening is False:
        # closed since the gap before it at the latest
        closed_since = _start(gap_since if closed_since is None else closed_since, clock)
        counted = open_since is not None and state.counted
        if not (counted and _stays_open(closed_since, demand, cycle, params, clock)):
            open_since = closed_since = None
    served = open_since is not None and clock - open_since >= params.opening_s
    # the first subtraction may round just under opening_s; in a gap the kept start is not open
    if given.opening is True:
        is_open = first_open or served
    else:
        is_open = given.opening is False and closed_since is not None
    zone = replace(
        state,
        unknown_since=None,
        open_since=open_since,
        seen=state.seen or opening_known,
        opening_unknown_since=None if opening_known else gap_since,
        counted=is_open if opening_known else state.counted and open_since is not None,
        closed_since=closed_since,
    )

    # whether the shortfall lets the demand rules end; unknown, only once its gap has expired
    shortfall_since: float | None = None
    if shortfall is None:
        # a whole-zone gap that has outlasted persist_s keeps only its own start
        previous = state.shortfall_unknown_since
        shortfall_since = _start(state.unknown_since if previous is None else previous, clock)
        may_end = clock - shortfall_since >= params.persist_s
    else:
        may_end = _reached(shortfall, params)

    if demand is None:
        since = _start(state.demand_unknown_since, clock)
        expired = clock - since >= params.persist_s
        zone = _without_demand(zone) if expired else _pause(zone, clock)
        requesting = zone.requesting and params.demand_rule
        zone = replace(zone, demand_unknown_since=since, requesting=requesting)
    else:
        requesting = _demanding(zone, demand, may_end, params)
        zone = replace(zone, demand_unknown_since=None, requesting=requesting)

    if not params.lasting or cycle is None:
        zone = _without_lasting(zone)
    elif demand is not None:
        zone = _lasting(zone, demand, may_end, max(cycle, params.persist_s), params, clock)

    grade, waiting_s = 0, 0.0
    if shortfall is None:
        if may_end:  # the gap has expired
            zone = _without_shortfall(zone)
        zone = replace(zone, shortfall_unknown_since=shortfall_since)
    else:
        zone = _grade(replace(zone, shortfall_unknown_since=None), shortfall, params, clock)
        grade = zone.grade
        level2 = zone.level2_since
        # the shortfall now, never the grade: kept under its threshold, it would ask again right
        # after a release
        very_cold = level2 is not None and clock - level2 >= params.level_s
        zone = _wait(zone, shortfall, params, clock, very_cold)
        if zone.cold_since is not None:
            waiting_s = clock - zone.cold_since
        zone = _partial(zone, shortfall, params, clock)
        limit = params.power_short_off_k if zone.eligible else params.power_short_on_k
        zone = replace(zone, eligible=_reaches(shortfall, limit))

    demand_known, shortfall_known = demand is not None, shortfall is not None
    if demand_known and zone.requesting:
        request, reason = 1.0, Reason.DEMAND
    elif shortfall_known and zone.waited:
        request, reason = 1.0, Reason.VERY_COLD if zone.very_cold else Reason.WAITED
    elif demand_known and zone.lasting:
        request, reason = 0.5, Reason.LASTING_DEMAND
    elif shortfall_known and zone.partial:
        request, reason = 0.5, Reason.PARTIAL_SHORTFALL
    else:
        request, reason = 0.0, Reason.NONE

    power_demand = demand if demand is not None and shortfall_known and zone.eligible else 0.0
    return ZoneResult(
        request,
        reason,
        is_open,
        opening_known,
        grade,
        None,
        demand,
        shortfall,
        power_demand,
        waiting_s,
        zone,
    )
