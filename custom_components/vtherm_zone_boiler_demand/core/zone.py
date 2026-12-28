"""One zone as the house needs it: how far it is below its setpoint, what its regulator asks, and
whether its valve is open. A zone is one VT thermostat. Its way of calling plays no part here.

**In use.** A zone that is off, has its window open or is cooling is out of use: nothing is kept of
it. Off without fresh data is a thermostat VT has not started yet: not known, nothing cleared.

**Not known.** While the mode, the window or the temperature is not known, the request counts as
lost and the opening as not known; only an emitter reported shut is believed.

**The request** is the regulator's demand, 0–1; a thermostat without a percentage has none. **The
wish** (``wanted``) says whether the zone wants its valve open. **The shortage** is the setpoint
less the temperature, as read, not rounded, below 0 above the setpoint. A lost reading stands for
less than ``persist_s``; from then on there is none, and a lost request takes the wish with it. A
wrong value is a lost one.

**Unsure.** A zone whose thermometer has been silent too long (``fresh``), or without a temperature
for ``persist_s``, has no shortage and no say.

**The opening.** A zone is *reported open* while VT says its emitter is active and it wants it;
active without a wish it is *held open*, as good as shut. Its *run* is the time it has been reported
open on end. It goes on while the wish is gone for less than ``persist_s`` because the request fell,
and through a gap in the reports shorter than that and than ``OPENING_GAP_S``; an emitter found shut
after a gap has been shut since the gap began. A zone *counts* while in its run and is *open* once
the run has lasted ``opening_s``.

**A relay's pause.** A valve on a thermal actuator closes about as slowly as it opens (assumed). So
a relay that was open stays so while reported shut, for less than ``opening_s`` and only where the
OFF phase to expect, (1 − demand) × cycle, is shorter than that; a cycle under
``SHORT_OFF_CYCLE_S`` is taken as that long. No request, a request of 0 or no usable cycle: no such
phase. A relay that still wants heat *rests* for one cycle after it was last reported open.

**Gone.** For ``persist_s`` the zone has had no wish, or has neither counted nor rested: its
regulator has shut it.

A shortage is the difference of two decimal temperatures, which floating point rounds: 17.4 − 15.4
comes out just under 2. Every limit is therefore met from ``SHORTFALL_TOLERANCE_K`` below it
(``_reaches``), and "under" it is exactly the opposite.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import StrEnum

from .params import ZoneParams, zone_errors

LOWEST_C = -40.0
HIGHEST_C = 60.0
CYCLE_MIN_S = 60.0
"""VT's shortest cycle, 1 min."""
CYCLE_MAX_S = 60000.0
"""VT's longest cycle, 1000 min."""
OPENING_GAP_S = 120.0
"""A gap in the opening this long restarts it, however long ``persist_s`` is."""
SHORT_OFF_CYCLE_S = 300.0
"""The shortest cycle a short OFF phase is judged on: VT's default, the shortest simulated."""
OFF_TOLERANCE_S = 1e-6
"""An expected OFF phase this little under ``opening_s`` is not shorter: only rounding tells."""
SHORTFALL_TOLERANCE_K = 1e-6
"""How far under a limit a shortage, a request or a share still meets it: far above the rounding of
a subtraction, far below what a sensor tells apart."""


class Block(StrEnum):
    """Why nothing is asked of a zone, or nothing is known of what it asks."""

    BAD_PARAMS = "bad_params"
    NO_CLOCK = "no_clock"
    ZONE_OFF = "zone_off"
    WINDOW_OPEN = "window_open"
    COOLING = "cooling"
    STALE = "stale"
    NO_DATA = "no_data"


@dataclass(frozen=True, slots=True)
class ZoneInput:
    """What is known of a zone at one moment, as read from VT."""

    heating_allowed: object
    """True when VT lets the zone heat (a mode that heats, not stopped by VT); False: off; anything
    else is unknown."""
    window_open: object
    """False when the window is shut; True: open; anything else is unknown."""
    fresh: object
    """True when the thermometer has reported recently; anything else makes the zone unsure."""
    demand: object
    """The regulator's request, 0–1; None without a percentage."""
    current: object
    """The zone's temperature, °C."""
    target: object
    """Its setpoint, °C."""
    opening: object
    """VT's verdict on the zone's emitter: True active, False shut, anything else unknown."""
    cycle_s: object
    """The zone's cycle in seconds."""
    wanted: object = None
    """Whether the zone wants its valve open; anything but True or False: no usable request."""
    cooling: object = None
    """True while the zone cools."""
    relay: object = None
    """True for a zone on a relay; None: not known."""


@dataclass(frozen=True, slots=True)
class ZoneState:
    """What a zone carries from one step to the next."""

    open_since: float | None = None
    """The run's start."""
    opening_unknown_since: float | None = None
    """The start of a gap in the reports of the opening."""
    counted: bool = False
    """The run had lasted ``opening_s``."""
    closed_since: float | None = None
    """A relay's OFF phase through which the zone is still open: its start."""
    kept_demand: float | None = None
    kept_wish: bool | None = None
    """The last request and wish that stood; None: nothing kept."""
    lost_since: float | None = None
    """The request lost since."""
    wish_lost_since: float | None = None
    """No wish since."""
    kept_short: float | None = None
    """The last shortage that stood."""
    short_lost_since: float | None = None
    temp_lost_since: float | None = None
    """No temperature since, the mode and the window known."""
    relay_s: float = 0.0
    """A relay's usable cycle; 0: no relay, or none usable."""
    reported_at: float | None = None
    """When the zone was last reported open."""
    away_since: float | None = None
    """Neither counting nor resting since."""
    unsure: bool = False


@dataclass(frozen=True, slots=True)
class ZoneResult:
    """A zone at one moment, and the state for the next step."""

    blocked: Block | None
    demand: float | None
    """The request that stands."""
    shortage_k: float | None
    """The setpoint less the temperature; None when unsure or not read."""
    open: bool
    """Its run has lasted ``opening_s``."""
    open_now: bool
    """Reported open in this evaluation."""
    open_since: float | None
    """The run's start."""
    opening_known: bool
    """VT's verdict on the opening is True or False, and can be believed."""
    opening: bool
    """In its run, not open yet."""
    held_open: bool
    """Active without a wish."""
    counts: bool
    """In its run."""
    resting: bool
    """A relay in its pause that still wants heat."""
    gone: bool
    """For ``persist_s`` no wish, or neither counting nor resting."""
    unsure: bool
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


def _reaches(value: float, limit: float) -> bool:
    """Whether a shortage, a request or a share is at least ``limit``, its rounding allowed for;
    "under" a limit is exactly the opposite."""
    return value >= limit - SHORTFALL_TOLERANCE_K


def _blocked(
    block: Block, demand: float | None, shortage: float | None, opening_known: bool
) -> ZoneResult:
    """A zone out of use, or one that cannot be judged: nothing is kept of it."""
    return ZoneResult(
        blocked=block,
        demand=demand,
        shortage_k=shortage,
        open=False,
        open_now=False,
        open_since=None,
        opening_known=opening_known,
        opening=False,
        held_open=False,
        counts=False,
        resting=False,
        gone=False,
        unsure=False,
        state=ZoneState(),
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
    """Whether a relay that was open stays so with its emitter shut ``since``: for less than
    ``opening_s``, and only in an OFF phase to be shorter than that."""
    if demand is None or cycle is None or demand <= 0.0:
        return False
    expected = (1.0 - demand) * max(cycle, SHORT_OFF_CYCLE_S)
    return now - since < params.opening_s and expected < params.opening_s - OFF_TOLERANCE_S


def step_zone(state: ZoneState, given: ZoneInput, params: ZoneParams, now: object) -> ZoneResult:
    """The zone at ``now`` (seconds, any monotonic origin), from its previous state."""
    demand = demand_of(given.demand)
    current, target = temperature_of(given.current), temperature_of(given.target)
    shortage = target - current if current is not None and target is not None else None
    active = given.opening if isinstance(given.opening, bool) else None

    if zone_errors(params):
        return _blocked(Block.BAD_PARAMS, None, None, active is not None)
    clock = _finite(now)
    if clock is None:
        return _blocked(Block.NO_CLOCK, None, None, active is not None)
    if given.heating_allowed is False and given.fresh is True:
        return _blocked(Block.ZONE_OFF, demand, shortage, active is not None)
    if given.window_open is True:
        return _blocked(Block.WINDOW_OPEN, demand, shortage, active is not None)
    if given.cooling is True:
        return _blocked(Block.COOLING, demand, shortage, active is not None)
    mode_known = given.heating_allowed is True and given.window_open is False
    known = mode_known and current is not None

    # the request and the wish
    wish = given.wanted if isinstance(given.wanted, bool) else None
    read = known and wish is not None and (given.demand is None or demand is not None)
    lost_since = _since(state.lost_since, not read, clock)
    if lost_since is not None:
        stands = clock - lost_since < params.persist_s
        demand, wish = (state.kept_demand, state.kept_wish) if stands else (None, None)
    wish_lost_since = _since(state.wish_lost_since, wish is not True, clock)
    wish_gone = wish_lost_since is not None and clock - wish_lost_since >= params.persist_s

    # the thermometer and the shortage
    temp_lost_since = _since(state.temp_lost_since, mode_known and current is None, clock)
    if known:
        unsure = given.fresh is not True
    else:
        silent = temp_lost_since is not None and clock - temp_lost_since >= params.persist_s
        unsure = state.unsure or silent
    short_lost_since = _since(state.short_lost_since, shortage is None, clock)
    if unsure:
        shortage = None
    elif short_lost_since is not None and clock - short_lost_since < params.persist_s:
        shortage = state.kept_short

    # the opening
    relay_s = state.relay_s
    if known and given.relay is not None:
        relay_s = (cycle_of(given.cycle_s) or 0.0) if given.relay is True else 0.0
    if not known and active is True:
        active = None  # only a "shut" is believed
    open_since, gap_since = state.open_since, state.opening_unknown_since
    if gap_since is not None or active is None:
        open_since, gap_since = _opening_gap(state, params, clock)
    if wish is None or wish_gone:
        open_since = None
    closed_since = state.closed_since if open_since is not None else None
    if active is True:
        if closed_since is not None and clock - closed_since >= params.opening_s:
            open_since = None  # shut too long between two readings: a new opening
        closed_since = None
        if wish or open_since is not None:
            open_since = _start(open_since, clock)
    elif active is False:
        # shut since the gap before it at the latest
        closed_since = _start(gap_since if closed_since is None else closed_since, clock)
    if closed_since is not None:
        served = (
            state.counted
            and open_since is not None
            and closed_since - open_since >= params.opening_s
        )
        if not (served and _stays_open(closed_since, demand, relay_s or None, params, clock)):
            open_since = closed_since = None
    counts = open_since is not None
    is_open = open_since is not None and (
        closed_since is not None or clock - open_since >= params.opening_s
    )

    # a relay's pause, and whether the zone is gone
    open_now = active is True and wish is True
    reported_at = clock if open_now else state.reported_at
    if reported_at is not None:
        reported_at = min(reported_at, clock)
    resting = (
        relay_s > 0.0
        and wish is True
        and not open_now
        and reported_at is not None
        and clock - reported_at <= max(relay_s, SHORT_OFF_CYCLE_S)
    )
    away_since = _since(state.away_since, not (counts or resting), clock)
    away = away_since is not None and clock - away_since >= params.persist_s

    blocked = None
    if wish is None:
        blocked = Block.NO_DATA if known and not unsure else Block.STALE
    return ZoneResult(
        blocked=blocked,
        demand=demand,
        shortage_k=shortage,
        open=is_open,
        open_now=open_now,
        open_since=open_since,
        opening_known=active is not None,
        opening=counts and not is_open,
        held_open=active is True and not counts,
        counts=counts,
        resting=resting,
        gone=wish_gone or away,
        unsure=unsure,
        state=ZoneState(
            open_since=open_since,
            opening_unknown_since=gap_since if active is None else None,
            counted=is_open,
            closed_since=closed_since,
            kept_demand=demand,
            kept_wish=wish,
            lost_since=lost_since,
            wish_lost_since=wish_lost_since,
            kept_short=shortage,
            short_lost_since=short_lost_since,
            temp_lost_since=temp_lost_since,
            relay_s=relay_s,
            reported_at=reported_at,
            away_since=away_since,
            unsure=unsure,
        ),
    )
