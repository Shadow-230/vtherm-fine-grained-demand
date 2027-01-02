"""The house's loop: read every zone, step the core, keep the answer, and have VT follow it.

Every 30 seconds, and — debounced 5 seconds — at a state change of a zone's climate or of the
entity that holds the heating off, at a link created or removed and at the end of a VT control
cycle, the runtime reads that entity and each counted zone, steps it, observes the two checks (the
zone that keeps asking, the zone that can never call), decides, and keeps the result as a snapshot.
Where a hold begins it does not wait for the debounce. A link never evaluates inside VT's calls: it
only schedules an evaluation for the next turn of the event loop.

**The answer** (``core/answer.py``) is that of the last evaluation that could judge the house. One
that raised, that found the plugin's own settings or clock unusable, or that was **blind** — VT
does not take the plugin's links, or no counted zone at all can be read — judges nothing: the last
answer stands until it is too old, then there is none and VT's thresholds decide; but "heat" stands
only while VT says that the boiler runs and nothing else holds the heating off, else it becomes "no
heat". Silent sensors are not blindness: such a zone does not ask. The core is told what VT is told.

**VT follows.** The command VT gets when it asks is the answer at that moment, from memory, its
age measured then. VT asks only when something changes on its side, so after every evaluation,
also a failed one, the runtime asks VT to decide again when the command is not the one VT last
got, when a start is due, when VT's boiler does not follow in time, or when VT was reloaded.
Nothing else is ever sent: VT commands the boiler.

**The boiler** is known from VT's questions alone (``core/heat.py``): each says what VT had sent
before it. From the end of VT's activation delay until VT says "on", whether it runs is not known.
A "heat" is given to a boiler that does not run only once VT has taken a "no heat", so that VT
counts its delay from the opening of the valve.

**Two clocks.** The zones, the house, the answer and VT's questions are timed on one monotonic
clock, so a time of day corrected in between makes no valve look open for longer than it is. The
time of day is for the age of what VT reports, the two checks, the comparison and what is shown.

**Held off.** One entity the user may pick holds the heating off while it is on
(``core/held_off.py``): what would be "heat" is "no heat" then. The time held is not compared and
does not count for the zone that keeps asking. A hold is not kept across a restart or a reload, nor
from one entity to another.

Each evaluation also sets the answer beside what VT's own thresholds would decide
(``core/compare.py``), where VT asks.

An evaluation that raises leaves the snapshot and the zones as they were; the time until the next
success is counted in no comparison total. The two checks' totals and the comparison's totals
are kept across restarts, each part restored on its own; everything else starts afresh.
"""

from __future__ import annotations

import logging
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from enum import StrEnum
from types import MappingProxyType
from typing import TYPE_CHECKING, Final

from homeassistant.const import EVENT_COMPONENT_LOADED, STATE_ON
from homeassistant.core import CALLBACK_TYPE, Event, EventStateChangedData, callback
from homeassistant.helpers.debounce import Debouncer
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .core.answer import (
    ANSWER_MAX_AGE_S,
    FOLLOW_MARGIN_S,
    AnswerState,
    answer_at,
    ask_again,
    judged,
)
from .core.compare import Agreement, CompareState, observe_compare
from .core.heat import HeatState
from .core.heat import asked as after_question
from .core.held_off import HeldOff, Signal, follow, held_for
from .core.house import Decision, HouseInput, HouseState, Outcome, ZoneCall, decide
from .core.never import NeverCall, NeverState, never_reasons, observe_never
from .core.params import ZoneParams, ZoneSettings, usable_power, weights
from .core.reading import Problem, ZoneRaw, ZoneReading, read
from .core.rogue import RogueState, cumulative, is_rogue, observe
from .core.zone import Block, ZoneResult, ZoneState, step_zone
from .held_off import held_off_signal
from .options import Settings as Settings
from .vt_boundary import (
    BoilerDecider,
    DeciderRegistration,
    DeciderStatus,
    Request,
    ToldThreshold,
    VtAsk,
    VtBoiler,
    VtCentral,
    read_central,
    told_threshold,
)
from .zones import (
    NOTIFY_KEY,
    VT_DOMAIN,
    FactoryRegistration,
    Registration,
    climate_entity_id,
    links,
    links_token,
    read_zone,
    set_notify,
    stored_api,
    vt_zones,
)

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant
    from homeassistant.setup import EventComponentLoaded

_LOGGER = logging.getLogger(__name__)

TICK: Final = timedelta(seconds=30)
"""The loop's period."""
DEBOUNCE_S: Final = 5.0
"""Events re-evaluate at once when idle, then at most once per this many seconds."""
STORE_VERSION: Final = 1
STORE_KEY: Final = f"{DOMAIN}.checks"
SAVE_DELAY_S: Final = 600
"""The totals are written at most this often while running, and at stop."""

_TOTALS: Final = ("run_s", "asked_s", "no_rule_s", "unopened_s")
_COMPARE_TOTALS: Final = ("agree_s", "needless_s", "waiting_s", "unjudged_s")
_COMPARE_SPELLS: Final = ("needless_spells", "waiting_spells")
_COMPARE_BASIS: Final = "thresholds"
"""What the stored comparison was made with: VT's thresholds. Totals without it were made with the
state of an entity, and start again."""
_ZONES_NOT_RESTORED: Final = "The zones' check totals could not be restored; they start again"
_COMPARE_NOT_RESTORED: Final = (
    "The comparison with Versatile Thermostat's rule could not be restored; it starts again"
)


@dataclass(frozen=True, slots=True)
class ZoneView:
    """One counted zone at one evaluation."""

    unique_id: str
    title: str
    entity_id: str | None
    linked: bool
    problem: Problem | None
    reading: ZoneReading
    result: ZoneResult
    weight: float
    rogue: bool
    never: tuple[NeverCall, ...]
    asking_share: float | None = None
    """The zone's asking time over its run time since the last reset; None before any run."""
    run_s: float = 0.0
    """The zone's run time since the last reset."""
    settings: ZoneSettings = field(default_factory=ZoneSettings)
    """What is set for the zone."""
    power_w: float | None = None
    """Its emitter's power in watts; None where nobody has given one."""
    has_percent: bool | None = None
    """Whether VT works out a percentage for it; None when its kind is not known."""


@dataclass(frozen=True, slots=True)
class Snapshot:
    """The last successful evaluation."""

    at: float
    """The time of day, UTC seconds; the times in ``decision`` and in the zones' states are on the
    runtime's own clock instead."""
    decision: Decision
    """``decision.zones`` by unique id."""
    zones: tuple[ZoneView, ...]
    others: tuple[str, ...]
    """VT thermostats not counted (unique ids)."""
    central: VtCentral
    registration: Registration
    compare: CompareState = field(default_factory=CompareState)
    """The answer beside VT's own rule, as of this evaluation."""
    boiler_on: bool | None = None
    """Whether the boiler runs, as the house was judged with; None: not known."""
    threshold_w: float | None = None
    """VT's power threshold in watts, as the house was judged with: the last one read. 0: off;
    None: never read."""
    held_off: bool = False
    """Whether something else held the heating off, as the house was judged with."""
    held_for_s: float | None = None
    """For how long it had, without a break; None while it did not."""
    held_off_signal: Signal = Signal.NOT_SET
    """What the entity picked for it said."""


class ControlState(StrEnum):
    """Whether VT follows the plugin, in one word: for the entities, the repairs and the
    diagnostics."""

    ACTIVE = "active"
    """VT asks the plugin."""
    WAITING = "waiting"
    """VT is not there yet, or does not ask."""
    UNSUPPORTED = "unsupported"
    """This VT cannot ask a plugin, or refused this one."""
    TAKEN = "taken"
    """Another decider is registered."""
    NOT_CONFIGURED = "not_configured"
    """VT's central boiler has no command, or its central configuration is not loaded."""


NOT_ASKING: Final = frozenset(
    {ControlState.UNSUPPORTED, ControlState.TAKEN, ControlState.NOT_CONFIGURED}
)
"""VT will not ask: the answer is only shown."""


@dataclass(frozen=True, slots=True)
class ControlView:
    """Whether VT follows the plugin, at one moment."""

    status: DeciderStatus
    other: str | None
    """The other decider's module and class, while there is one and VT names it."""
    asked: VtAsk | None
    """What VT passed, and got, the last time it asked."""
    configured: bool | None
    """VT's central boiler is configured: VT asked, or took a request (True), or refused one for
    want of it (False); None while neither has happened since VT was last reloaded."""
    left_on: bool
    """VT's central boiler was turned off while the boiler was on, as far as VT's commands tell."""
    unanswered: bool
    """VT takes the requests but has asked nothing for ``FOLLOW_MARGIN_S`` since the first."""

    @property
    def state(self) -> ControlState:
        """The first that holds; the only place that names the state."""
        if self.status in (DeciderStatus.OFF, DeciderStatus.WAITING):
            return ControlState.WAITING
        if self.status in (DeciderStatus.UNSUPPORTED, DeciderStatus.REFUSED):
            return ControlState.UNSUPPORTED
        if self.status is DeciderStatus.TAKEN:
            return ControlState.TAKEN
        if self.configured is False:
            return ControlState.NOT_CONFIGURED
        if self.asked is None or self.unanswered:
            return ControlState.WAITING
        return ControlState.ACTIVE


@dataclass(slots=True)
class _Exchange:
    """What passed between VT and the plugin since the decider was registered with VT's API. VT's
    questions are told apart by their ``VtAsk``: each is a new object."""

    links: frozenset[int]
    """The links at the last accepted request; before any, at the registration, which makes VT
    decide by itself."""
    accepted: bool | None = None
    """The command at the last accepted request."""
    accepted_at: float | None = None
    accepted_after: VtAsk | None = None
    """VT's last question before that request."""
    unanswered_since: float | None = None
    """The first request accepted after VT's last question; a repeated one does not move it."""
    refused: bool = False
    """The last request found VT's central boiler not configured."""
    refused_after: VtAsk | None = None
    """VT's last question before that request."""
    configured: bool | None = None
    """What the last request said; None since VT was reloaded."""
    configured_after: VtAsk | None = None
    """VT's last question when ``configured`` was set: any newer one says True."""


def _finite(value: object) -> float | None:
    """The value as a finite number; None for anything else (an int too large for a float too)."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    try:
        number = float(value)
    except OverflowError:
        return None
    return number if math.isfinite(number) else None


def _total(value: object) -> float:
    """A stored total: a finite number ≥ 0, else 0."""
    number = _finite(value)
    return number if number is not None and number >= 0.0 else 0.0


_SPELLS_MAX: Final = 2**53
"""A stored spell count above this is not a count (and would not be written back as JSON)."""


def _spells(value: object) -> int:
    """A stored spell count: an int (not a bool) from 0 to ``_SPELLS_MAX``, else 0."""
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= _SPELLS_MAX:
        return 0
    return value


def _restore_zones(
    zones: object,
) -> tuple[dict[str, RogueState], dict[str, NeverState]] | None:
    """The checks' totals from the stored ``"zones"`` part; None when it is not a mapping. A
    zone entry that is not a mapping is skipped; the asking time never exceeds the run time."""
    if not isinstance(zones, Mapping):
        return None
    rogue: dict[str, RogueState] = {}
    never: dict[str, NeverState] = {}
    for unique_id, totals in zones.items():
        if not isinstance(unique_id, str) or not isinstance(totals, Mapping):
            continue
        run_s = _total(totals.get("run_s"))
        asked_s = min(_total(totals.get("asked_s")), run_s)
        rogue[unique_id] = RogueState(run_s=run_s, asked_s=asked_s)
        never[unique_id] = NeverState(
            no_rule_s=_total(totals.get("no_rule_s")),
            unopened_s=_total(totals.get("unopened_s")),
        )
    return rogue, never


def _restore_compare(data: Mapping[str, object]) -> CompareState:
    """The comparison's totals from the stored data's ``"compare"`` part. Absent, or not made with
    VT's thresholds (``"basis"``): a fresh start, silently; not a mapping: a fresh start and a
    WARNING. Each total a finite number ≥ 0, else 0; each spell count an int ≥ 0, else 0; the time
    counting began a finite number, else None. The current kind and its start are never restored:
    a spell does not continue across a restart."""
    if "compare" not in data:
        return CompareState()
    part = data["compare"]
    if not isinstance(part, Mapping):
        _LOGGER.warning(_COMPARE_NOT_RESTORED)
        return CompareState()
    if part.get("basis") != _COMPARE_BASIS:
        return CompareState()
    return CompareState(
        counted_since=_finite(part.get("counted_since")),
        agree_s=_total(part.get("agree_s")),
        needless_s=_total(part.get("needless_s")),
        waiting_s=_total(part.get("waiting_s")),
        unjudged_s=_total(part.get("unjudged_s")),
        needless_spells=_spells(part.get("needless_spells")),
        waiting_spells=_spells(part.get("waiting_spells")),
    )


def _restore(
    data: object,
) -> tuple[dict[str, RogueState], dict[str, NeverState], CompareState] | None:
    """Every stored part, each on its own (E3-31); None when the data is not a mapping. A
    ``"zones"`` part absent starts empty, silently; one that is not a mapping starts empty with a
    WARNING, and never keeps ``"compare"`` from being restored, nor the reverse."""
    if not isinstance(data, Mapping):
        return None
    rogue: dict[str, RogueState] = {}
    never: dict[str, NeverState] = {}
    if "zones" in data:
        zones = _restore_zones(data["zones"])
        if zones is None:
            _LOGGER.warning(_ZONES_NOT_RESTORED)
        else:
            rogue, never = zones
    return rogue, never, _restore_compare(data)


def _compare_data(compare: CompareState) -> dict[str, object]:
    """What the store keeps of the comparison."""
    data: dict[str, object] = {
        "basis": _COMPARE_BASIS,
        "counted_since": compare.counted_since,
    }
    for name in _COMPARE_TOTALS:
        data[name] = getattr(compare, name)
    for name in _COMPARE_SPELLS:
        data[name] = getattr(compare, name)
    return data


def _read_only(value: object) -> object:
    """A read-only view of stored data: every mapping in it a ``MappingProxyType``."""
    if isinstance(value, Mapping):
        return MappingProxyType({key: _read_only(item) for key, item in value.items()})
    return value


def _totals_data(
    rogue: Mapping[str, RogueState],
    never: Mapping[str, NeverState],
    compare: CompareState,
) -> dict[str, object]:
    zones: dict[str, dict[str, float]] = {}
    for unique_id in sorted(rogue.keys() | never.keys()):
        checked = rogue.get(unique_id, RogueState())
        unopened = never.get(unique_id, NeverState())
        zones[unique_id] = dict(
            zip(
                _TOTALS,
                (checked.run_s, checked.asked_s, unopened.no_rule_s, unopened.unopened_s),
                strict=True,
            )
        )
    return {"zones": zones, "compare": _compare_data(compare)}


def _zone_line(view: ZoneView) -> tuple[object, ...]:
    """What the zone's log line shows, without its title."""
    result, given = view.result, view.reading.given
    return (
        view.problem if view.problem is not None else "none",
        result.blocked if result.blocked is not None else "none",
        given.wanted,
        result.unsure,
        given.opening,
    )


def valve_time(boiler: VtBoiler) -> float | None:
    """How long a valve takes to open, seconds: VT's activation delay of its central boiler. 0 where
    VT's boiler was read without it, as VT takes it; None where it was not read."""
    if boiler.delay_s is not None:
        return boiler.delay_s
    return None if boiler.activate is None and boiler.deactivate is None else 0.0


def _is_blind(registered: bool, views: Sequence[ZoneView]) -> bool:
    """Whether the plugin sees nothing of VT: VT does not take its links, or there are counted
    zones and none of them can be read. A zone without current data is not blindness."""
    return not registered or (
        bool(views)
        and all(view.problem in (Problem.UNLINKED, Problem.READ_ERROR) for view in views)
    )


def _at_fault(decision: Decision, views: Sequence[ZoneView]) -> bool:
    """Whether the core could not judge for the plugin's own reasons: wrong settings — the
    house's or the zones' — or no usable clock."""
    return decision.outcome is Outcome.DEFER or any(
        view.result.blocked in (Block.BAD_PARAMS, Block.NO_CLOCK) for view in views
    )


def _outcome_of(heat: bool | None) -> Outcome:
    if heat is None:
        return Outcome.DEFER
    return Outcome.HEAT if heat else Outcome.IDLE


class ZbdRuntime:
    """The plugin's loop for one entry, and its answer to VT."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        settings: Settings | None = None,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self._hass = hass
        self._entry = entry
        self._settings = settings if settings is not None else Settings()
        self.settings_problems: tuple[str, ...] = ()
        """What the stored options could not give at the last read (set by ``__init__.py``): the
        warning about it is logged again only when this list differs."""
        self._clock: Callable[[], float] = clock if clock is not None else hass.loop.time
        """The runtime's clock, seconds: monotonic. The zones, the house and the answer are judged
        on it."""
        self._answered = AnswerState()
        self._blind = False
        self._ask_listeners: list[Callable[[VtAsk], None]] = []
        self._decider = BoilerDecider(lambda: self.command, self._clock, self._on_asked)
        self._decider_registration = DeciderRegistration(hass, self._decider)
        self._api: object | None = None
        """The API the decider was last found registered with."""
        self._exchange: _Exchange | None = None
        """None until the decider is registered."""
        self._links: frozenset[int] = frozenset()
        """The links at the last look: others mean that VT was reloaded."""
        self._debouncer: Debouncer[None] = Debouncer(
            hass, _LOGGER, cooldown=DEBOUNCE_S, immediate=True, function=self.async_evaluate
        )
        self._notify: Callable[[], None] = self.async_request_evaluation
        self._registration = FactoryRegistration(hass)
        self._store: Store[dict[str, object]] = Store(hass, STORE_VERSION, STORE_KEY)
        self._zones: dict[str, ZoneState] = {}
        self._rogue: dict[str, RogueState] = {}
        self._never: dict[str, NeverState] = {}
        self._house = HouseState()
        self._valve_s: float | None = None
        """VT's activation delay as last read: how long a valve takes to open."""
        self._threshold: ToldThreshold | None = None
        """VT's power threshold as last told."""
        self._total_w = 0.0
        """The power of all counted zones, as last read."""
        self._held_off = HeldOff()
        """Whether something else holds the heating off, as last judged."""
        self._held_off_id: str | None = None
        """The entity that was judged by."""
        self._boiler = HeatState()
        """VT's last command to the boiler, from its questions."""
        self._start_seen: float | None = None
        """The start of the boiler that has already brought its evaluation."""
        self._compare = CompareState()
        self._totals: dict[str, object] = _totals_data({}, {}, self._compare)
        """The totals as of the last evaluation: what a save writes."""
        self._save_pending = False
        """A delayed write is scheduled and has not taken its data yet."""
        self._snapshot: Snapshot | None = None
        self._failed = False
        self._failure_logged = False
        self._follow_failure_logged = False
        self._started = False
        self._stopped = False
        self._listeners: list[Callable[[], None]] = []
        self._unsubs: list[CALLBACK_TYPE] = []
        self._unsub_states: CALLBACK_TYPE | None = None
        self._tracked: frozenset[str] = frozenset()
        self._house_line: tuple[object, ...] | None = None
        self._zone_lines: dict[str, tuple[object, ...]] = {}

    @property
    def snapshot(self) -> Snapshot | None:
        """The last successful evaluation."""
        return self._snapshot

    def threshold_of(self, central: VtCentral) -> ToldThreshold | None:
        """VT's power threshold in ``central`` as an evaluation now would take it."""
        return told_threshold(central, self._threshold, self._total_w)

    @property
    def settings(self) -> Settings:
        """What the runtime judges with."""
        return self._settings

    @property
    def failed(self) -> bool:
        """Whether the last evaluation raised."""
        return self._failed

    @property
    def stopped(self) -> bool:
        """Whether ``async_stop`` has been called."""
        return self._stopped

    @property
    def totals(self) -> Mapping[str, object]:
        """The totals as of the last evaluation (what a save writes), read-only."""
        return MappingProxyType({key: _read_only(item) for key, item in self._totals.items()})

    @property
    def command(self) -> bool | None:
        """What VT gets when it asks, measured now: heat, no heat, or None — the plugin does not
        work, or is stopped, and VT's thresholds decide."""
        return None if self._stopped else answer_at(self._answered, self._now())

    @property
    def answer(self) -> Outcome:
        """The command as an outcome: "defer" when there is none."""
        return _outcome_of(self.command)

    @property
    def answer_age_s(self) -> float | None:
        """How long ago the plugin last judged the house, seconds, also when that is too long ago
        to answer; None before the first time."""
        at, now = self._answered.at, self._now()
        return None if at is None or now is None else now - at

    @property
    def blind(self) -> bool:
        """Whether the last evaluation that did not fail could read nothing of VT."""
        return self._blind

    @property
    def control(self) -> ControlView:
        """Whether VT follows the plugin."""
        registration, exchange, asked = (
            self._decider_registration,
            self._exchange,
            self._decider.asked,
        )
        configured: bool | None = None
        if exchange is not None and registration.status is DeciderStatus.REGISTERED:
            newer = asked is not None and asked is not exchange.configured_after
            configured = True if newer else exchange.configured
        return ControlView(
            status=registration.status,
            other=registration.other,
            asked=asked,
            configured=configured,
            left_on=self._left_on(),
            unanswered=self._unanswered(),
        )

    def now(self) -> float | None:
        """The runtime's clock, which VT's questions are timed on (``VtAsk.at``); None when it
        fails."""
        return self._now()

    @property
    def vt_delay_s(self) -> float | None:
        """VT's activation delay as last read, seconds; None when unknown."""
        return self._delay_s()

    def _now(self) -> float | None:
        """The runtime's clock; None when it fails, and then there is no answer."""
        try:
            return self._clock()
        except Exception:
            _LOGGER.debug("The plugin's clock failed", exc_info=True)
            return None

    def _delay_s(self) -> float | None:
        """VT's activation delay as last read; None when unknown."""
        return valve_time(self._snapshot.central.boiler) if self._snapshot is not None else None

    def _start_due(self, now: float | None) -> bool:
        """Whether VT's delay for a start is over and VT has not said yet that it was sent: the
        boiler may run or not."""
        due = self._boiler.start_at
        return due is not None and now is not None and now >= due

    def _boiler_on(self) -> bool | None:
        """Whether the boiler runs, as far as VT's questions tell; None where that is not known:
        VT does not ask, a start is due or did not go out."""
        now = self._now()
        if self.control.state in NOT_ASKING or now is None:
            return None
        if self._boiler.start_lost or self._start_due(now):
            return None
        if self._boiler.boiler is None and self._decider.asked is None:
            return False  # VT is still to ask: nothing of a call begun now can have run
        return self._boiler.boiler

    def _off_taken(self) -> bool:
        """Whether a "heat" now begins VT's delay anew: VT's last decision was "no heat", or this VT
        does not ask this plugin at all."""
        control, asked = self.control.state, self._decider.asked
        if asked is not None:
            decided = asked.answer if asked.answer is not None else asked.thresholds
            if decided is False:
                return True
        # recheck: VT 13.1.0 (a start it holds outlives its own reload and this plugin's, and waits
        # for the boiler's entity as long as that is away: only a "no heat" ends it, which VT cannot
        # be told while it has no central boiler)
        return control in (ControlState.UNSUPPORTED, ControlState.TAKEN)

    def _unjudged(self, answered: AnswerState, held_off: bool) -> AnswerState:
        """The answer after an evaluation that could judge nothing: a "heat" stands only while VT
        says that the boiler runs and the heating is not ``held_off``, and no longer than any other
        answer."""
        if answered.heat is True and (held_off or self._boiler.boiler is not True):
            return replace(answered, heat=False)
        return answered

    def _is_held_off(self) -> bool:
        """Whether the heating is held off where an evaluation failed: as last judged, or by what
        the entity says now."""
        picked = self._settings.held_off.entity_id
        return self._held_off.on or held_off_signal(self._hass, picked) is Signal.ON

    def _unanswered(self) -> bool:
        """Whether VT has taken requests and asked nothing since, for ``FOLLOW_MARGIN_S``. VT's
        activation delay plays no part: it delays the command, not the question."""
        exchange, now = self._exchange, self._now()
        if exchange is None or exchange.unanswered_since is None or now is None:
            return False
        if self._decider.asked is not exchange.accepted_after:  # VT has asked since
            return False
        # recheck: VT 88cda8f, M6 (the question follows an accepted request without delay)
        return now - exchange.unanswered_since >= FOLLOW_MARGIN_S

    def _left_on(self) -> bool:
        """Whether VT refused the last request for want of a central boiler while the boiler was
        on: it was on before VT's last question and VT did not decide then to stop it, or VT
        decided to heat then, long enough ago to have started it. VT does not say when it stops
        commanding."""
        # recheck: VT 88cda8f, M9 (VT's central boiler turned off leaves the boiler as it is)
        exchange, asked = self._exchange, self._decider.asked
        if exchange is None or not exchange.refused or asked is None:
            return False
        if asked is not exchange.refused_after:  # VT has asked since: it commands the boiler again
            return False
        decided = asked.answer if asked.answer is not None else asked.thresholds
        if asked.boiler_on is True:  # before that question: a stop decided then has followed
            return decided is not False
        # ``ask_again`` with an unknown boiler state: has the time VT may take for a start passed?
        return decided is True and ask_again(True, None, asked.at, self._delay_s(), self._now())

    async def async_start(self) -> None:
        """Restore the totals, register with VT, follow the events and the timer, evaluate."""
        if self._started or self._stopped:
            return
        self._started = True
        await self._async_load_totals()
        if self.stopped:  # stopped while the totals were loading
            return
        set_notify(self._hass, self._notify)
        self._registration.check()
        self._unsubs.append(
            self._hass.bus.async_listen(EVENT_COMPONENT_LOADED, self._on_component_loaded)
        )
        self._unsubs.append(
            async_track_time_interval(
                self._hass, self._on_tick, TICK, name=f"{DOMAIN} loop", cancel_on_shutdown=True
            )
        )
        self.async_evaluate()

    @callback
    def start_decider(self) -> None:
        """Let VT ask the plugin from now on. The last step of the setup, after the first
        evaluation: registering makes VT decide at once."""
        if self._stopped:
            return
        self._decider_registration.start()
        self._check_decider()
        self._call_listeners()

    @callback
    def stop_decider(self) -> None:
        """Take the plugin back from VT, whose thresholds then decide at once. Idempotent."""
        self._decider_registration.stop()
        self._api, self._exchange = None, None

    @callback
    def apply_settings(self, settings: Settings) -> None:
        """Judge with ``settings`` from now on, and evaluate at once: nothing is reloaded, every
        zone's timers, the call and the registration with VT stay."""
        if self._stopped:
            return
        self._settings = settings
        self.async_evaluate()

    async def async_stop(self) -> None:
        """Stop for good: VT's thresholds decide at once, no evaluation from now on, the answer
        "defer", the totals saved."""
        if self._stopped:
            return
        self._stopped = True
        self.stop_decider()
        for unsub in self._unsubs:
            try:
                unsub()
            except Exception:
                _LOGGER.debug("Could not cancel a listener", exc_info=True)
        self._unsubs.clear()
        self._untrack()
        self._debouncer.async_shutdown()
        if self._hass.data.get(NOTIFY_KEY) is self._notify:
            set_notify(self._hass, None)
        self._registration.stop()
        try:
            await self._store.async_save(self._totals)
        except Exception:
            _LOGGER.warning("The zones' check totals could not be saved", exc_info=True)

    @callback
    def async_request_evaluation(self) -> None:
        """Evaluate soon: at once when idle, else at the end of the debounce."""
        if self._stopped:
            return
        self._debouncer.async_schedule_call()

    @callback
    def async_add_listener(self, update: Callable[[], None]) -> Callable[[], None]:
        """Call ``update`` after each evaluation; returns its removal."""
        self._listeners.append(update)

        @callback
        def remove() -> None:
            if update in self._listeners:
                self._listeners.remove(update)

        return remove

    @callback
    def async_add_ask_listener(self, listener: Callable[[VtAsk], None]) -> Callable[[], None]:
        """Call ``listener`` with each question of VT, in their order, in the event loop's next
        turn: never inside VT's question, and none once the runtime has stopped. Returns its
        removal."""
        self._ask_listeners.append(listener)

        @callback
        def remove() -> None:
            if listener in self._ask_listeners:
                self._ask_listeners.remove(listener)

        return remove

    def _on_asked(self, ask: VtAsk) -> None:
        """VT has just asked, and is still waiting for the answer: keep what the question says of
        the boiler, and only schedule."""
        if self._stopped:
            return
        before = self._boiler
        if ask.boiler_on is None:
            # VT itself knows nothing of the boiler: only the start it waits for still counts, or
            # its question at the delay's end would be taken for a new one; without a proof in
            # time that start is lost.
            proof = before.proof_at
            if before.start_lost or (proof is not None and ask.at >= proof):
                before = HeatState(start_lost=True)
            else:
                before = HeatState(start_at=before.start_at, proof_at=proof)
        self._boiler = after_question(
            before, ask.answer, ask.thresholds, ask.boiler_on, self._delay_s(), ask.at
        )
        # VT asks once more as its delay ends, and starts the boiler: evaluate then, not at the
        # next tick, and once for each start, or a command that fails would bring one every time.
        due = before.start_at
        if due is not None and due != self._start_seen and self._start_due(ask.at):
            self._start_seen = due
            self._hass.loop.call_soon(self.async_request_evaluation)
        for listener in self._ask_listeners:
            self._hass.loop.call_soon(self._tell_asked, listener, ask)

    @callback
    def _tell_asked(self, listener: Callable[[VtAsk], None], ask: VtAsk) -> None:
        """Tell one listener, unless it was removed or the runtime stopped meanwhile."""
        if not self._stopped and listener in self._ask_listeners:
            listener(ask)

    @callback
    def reset_rogue(self, unique_id: str) -> bool:
        """Start a zone's count of run and asking time again, as the user confirmed in the
        repair of a zone that keeps asking (G36: "since the last reset"), then evaluate. False
        when stopped, the zone has no count or VT does not count it now. The totals follow through
        the usual delayed save (never ``Store.async_save``: it would cancel a pending delayed
        write)."""
        if self._stopped:
            return False
        state = self._rogue.get(unique_id)
        views = self._snapshot.zones if self._snapshot is not None else ()
        view = next((view for view in views if view.unique_id == unique_id), None)
        if state is None or (view is None and self._snapshot is not None):
            return False
        # ``last`` cleared too: the time before the confirmation is not counted after it.
        self._rogue[unique_id] = replace(state, run_s=0.0, asked_s=0.0, over_since=None, last=None)
        # What a save writes follows at once, so the reset is kept even if the evaluation fails.
        self._totals = _totals_data(self._rogue, self._never, self._compare)
        _LOGGER.info(
            "The count of zone %s that keeps asking starts again, as the user confirmed",
            view.title if view is not None else unique_id,
        )
        self.async_evaluate()
        return True

    @callback
    def async_evaluate(self) -> None:
        """One pass of the loop: judge the house, then — also when that failed — see that VT
        follows. Never raises, never does I/O."""
        if self._stopped:
            return
        try:
            self._evaluate()
        except Exception:
            self._answered = self._unjudged(self._answered, self._is_held_off())
            heating = answer_at(self._answered, self._now()) is True
            self._house = replace(self._house, heating=heating)
            self._failed = True
            # The time until the next success is counted in no comparison total, and the kind
            # found before the failure does not run on: "not compared", its start unknown until
            # the next success; the last judged kind and the totals stay (E3-24).
            self._compare = replace(
                self._compare, last=None, kind=Agreement.NOT_COMPARED, since=None
            )
            if self._failure_logged:
                _LOGGER.debug("The evaluation failed again", exc_info=True)
            else:
                _LOGGER.error(
                    "The evaluation failed; the last answer stands for %d seconds at most, then "
                    "Versatile Thermostat's thresholds decide",
                    ANSWER_MAX_AGE_S,
                    exc_info=True,
                )
                self._failure_logged = True
        else:
            self._failed = False
            self._failure_logged = False
            self._schedule_save()
        self._follow_up()
        self._call_listeners()

    def _follow_up(self) -> None:
        """Register the decider where it is not yet, and ask VT to decide again if needed; never
        raises. Should this fail, VT is asked all the same: it must not keep an old answer."""
        try:
            if self._check_decider():
                self._ask_vt()
        except Exception:
            log = _LOGGER.debug if self._follow_failure_logged else _LOGGER.warning
            self._follow_failure_logged = True
            log("Could not check whether Versatile Thermostat follows", exc_info=True)
            self._decider_registration.request()

    def _check_decider(self) -> bool:
        """Whether the decider is registered with the API VT stored now. Other links mean that VT
        was reloaded: whether its boiler is configured is unknown again."""
        status = self._decider_registration.check()
        token = links_token(self._hass)
        if token != self._links:
            self._links = token
            if self._exchange is not None:
                self._exchange.configured = None
                self._exchange.configured_after = self._decider.asked
        if status is not DeciderStatus.REGISTERED:
            return False
        api = stored_api(self._hass)
        if self._exchange is None or api is not self._api:
            self._api, self._exchange = api, _Exchange(links=token)
        return True

    def _ask_vt(self) -> None:
        """Ask VT to decide again, once, if it does not have the command, may have started the
        boiler, does not follow in time, or was reloaded. A request VT does not accept is tried
        again at each evaluation."""
        exchange = self._exchange
        if exchange is None:
            return
        # Read before the request: any later question came after it.
        command, now, asked = self.command, self._now(), self._decider.asked
        got: bool | None
        since: float | None
        if asked is not None and asked is not exchange.accepted_after:
            got, since, start_due = asked.answer, asked.at, self._start_due(now)
        else:  # VT is still to ask for the last request: that question will tell of a start too
            got, since, start_due = exchange.accepted, exchange.accepted_at, False
        boiler_on = asked.boiler_on if asked is not None else None
        # recheck: VT 88cda8f, M7 (VT repeats a command it could not send only at its next
        # decision) and M13 (a repeated decision with the same result sends nothing). After a start
        # its next question says whether the boiler runs: without one that stays unknown.
        if (
            command is got
            and self._links == exchange.links
            and not start_due
            and not ask_again(command, boiler_on, since, self._delay_s(), now)
        ):
            return
        result = self._decider_registration.request()
        _LOGGER.debug("Asked Versatile Thermostat to decide again (%s): %s", command, result)
        if result is Request.ACCEPTED:
            exchange.links = self._links
            if exchange.unanswered_since is None or asked is not exchange.accepted_after:
                exchange.unanswered_since = now
            exchange.accepted, exchange.accepted_at = command, now
            exchange.accepted_after = asked
            exchange.refused, exchange.refused_after = False, None
            exchange.configured, exchange.configured_after = True, asked
        elif result is Request.NOT_CONFIGURED:
            exchange.refused, exchange.refused_after = True, asked
            exchange.configured, exchange.configured_after = False, asked

    def _evaluate(self) -> None:
        """Compute everything first; commit only once nothing can fail."""
        hass, settings = self._hass, self._settings
        now = dt_util.utcnow()
        t, clock = now.timestamp(), self._now()
        registered = self._registration.check()
        central = read_central(hass)
        every = vt_zones(hass)
        others = tuple(zone.unique_id for zone in every if not zone.counted)
        link_of = links(hass)
        read_s = valve_time(central.boiler)
        valve_s = read_s if read_s is not None else self._valve_s
        params = ZoneParams() if valve_s is None else ZoneParams(opening_s=valve_s)
        powers = [usable_power(zone.power_w) for zone in every if zone.counted]
        total_w = sum(power for power in powers if power is not None)
        threshold = told_threshold(central, self._threshold, total_w)
        threshold_w = threshold.watts if threshold is not None else None
        weight_of = weights({zone.unique_id: zone.power_w for zone in every if zone.counted})
        boiler_on = self._boiler_on()
        picked = settings.held_off.entity_id
        signal = held_off_signal(hass, picked)
        held_off = follow(
            self._held_off if picked == self._held_off_id else HeldOff(), signal, clock
        )

        states: dict[str, ZoneState] = {}
        rogue: dict[str, RogueState] = {}
        never: dict[str, NeverState] = {}
        calls: dict[str, ZoneCall] = {}
        views: list[ZoneView] = []
        for zone in every:
            uid = zone.unique_id
            before = self._zones.get(uid, ZoneState())
            if not zone.counted:
                # Not watched now, so unknown: no opening is remembered for when it is counted
                # again.
                unwatched = read(ZoneRaw()).given
                states[uid] = step_zone(before, unwatched, params, clock).state
                # Its totals stay, and go on once it is counted again; no spell runs meanwhile.
                if (kept := self._rogue.get(uid)) is not None:
                    rogue[uid] = replace(kept, last=None, over_since=None)
                if (seen := self._never.get(uid)) is not None:
                    never[uid] = replace(seen, last=None, opened_since=None, warm_since=None)
                continue
            link = link_of.get(uid)
            reading = read(read_zone(hass, link, now))
            result = step_zone(before, reading.given, params, clock)
            chosen = settings.zone_of(uid)
            calls[uid] = ZoneCall(
                result,
                chosen,
                weight_of[uid],
                has_percent=zone.has_percent is not False,
                power_w=zone.power_w,
                heads_off=reading.heads_off,
            )
            checked = self._rogue.get(uid, RogueState())
            if chosen.may_call:
                rogue[uid] = observe(checked, result, t, settings.checks, counts=not held_off.on)
            else:
                # Not observed while it may not call alone: the totals stay, the count goes on
                # once it may again, and no hour over the share runs.
                rogue[uid] = replace(checked, last=None, over_since=None)
            never[uid] = observe_never(self._never.get(uid, NeverState()), result, params, t)
            states[uid] = result.state
            views.append(
                ZoneView(
                    unique_id=uid,
                    title=zone.title,
                    entity_id=climate_entity_id(hass, uid),
                    linked=link is not None,
                    problem=reading.problem,
                    reading=reading,
                    result=result,
                    weight=weight_of[uid],
                    rogue=is_rogue(rogue[uid], t, settings.checks),
                    never=never_reasons(never[uid], settings.checks),
                    asking_share=cumulative(rogue[uid]),
                    run_s=rogue[uid].run_s,
                    settings=chosen,
                    power_w=zone.power_w,
                    has_percent=zone.has_percent,
                )
            )
        house = HouseInput(calls, boiler_on, self._off_taken(), threshold_w, held_off.on)
        decision = decide(self._house, house, settings.house, clock)
        blind = _is_blind(registered, views)
        answered = self._answered
        if not blind and not _at_fault(decision, views):
            answered = judged(answered, decision.outcome is Outcome.HEAT, clock)
        else:
            answered = self._unjudged(answered, held_off.on)
        answer = _outcome_of(answer_at(answered, clock))
        compared = None if held_off.on else answer
        compare = observe_compare(self._compare, compared, self._thresholds(), t)
        snapshot = Snapshot(
            at=t,
            decision=decision,
            zones=tuple(views),
            others=others,
            central=central,
            registration=self._registration.state,
            compare=compare,
            boiler_on=boiler_on,
            threshold_w=threshold_w,
            held_off=held_off.on,
            held_for_s=held_for(held_off, clock),
            held_off_signal=signal,
        )
        climates = frozenset(view.entity_id for view in views if view.entity_id is not None)
        totals = _totals_data(rogue, never, compare)
        house_line, zone_lines, log = self._log_lines(snapshot, answer, len(every))
        if held_off.on is not self._held_off.on:
            log.append(("The heating is held off by the entity chosen: %s", (held_off.on,)))
        self._track(climates if picked is None else climates | {picked})

        # The commit: nothing below can fail.
        self._zones, self._rogue, self._never = states, rogue, never
        self._house = replace(decision.state, heating=answer is Outcome.HEAT)
        self._valve_s, self._threshold, self._total_w = valve_s, threshold, total_w
        self._held_off, self._held_off_id = held_off, picked
        self._answered, self._blind = answered, blind
        self._compare = compare
        self._snapshot = snapshot
        self._totals = totals
        self._house_line, self._zone_lines = house_line, zone_lines
        for message, args in log:
            _LOGGER.debug(message, *args)

    def _thresholds(self) -> bool | None:
        """What VT's thresholds would decide, as VT said at its last question; None while VT does
        not ask."""
        asked = self._decider.asked
        if asked is None or self._decider_registration.status is not DeciderStatus.REGISTERED:
            return None
        return asked.thresholds

    def _log_lines(
        self, snapshot: Snapshot, answer: Outcome, total: int
    ) -> tuple[
        tuple[object, ...], dict[str, tuple[object, ...]], list[tuple[str, tuple[object, ...]]]
    ]:
        """The house's line and each zone's, with the messages for those that changed."""
        decision = snapshot.decision
        problems = tuple(
            (view.unique_id, view.problem) for view in snapshot.zones if view.problem is not None
        )
        house_line: tuple[object, ...] = (
            decision.outcome,
            decision.reason,
            answer,
            problems,
        )
        log: list[tuple[str, tuple[object, ...]]] = []
        if house_line != self._house_line:
            unreadable = ", ".join(
                view.title for view in snapshot.zones if view.problem is not None
            )
            log.append(
                (
                    "House: %s (%s); answer: %s; zones counted %d of %d; not readable: %s",
                    (
                        decision.outcome,
                        decision.reason,
                        answer,
                        len(snapshot.zones),
                        total,
                        unreadable or "none",
                    ),
                )
            )
        zone_lines: dict[str, tuple[object, ...]] = {}
        for view in snapshot.zones:
            line = _zone_line(view)
            zone_lines[view.unique_id] = line
            if self._zone_lines.get(view.unique_id) != line:
                log.append(
                    (
                        "Zone %s: problem %s, blocked %s, wanted %s, unsure %s, opening %s",
                        (view.title, *line),
                    )
                )
        return house_line, zone_lines, log

    def _track(self, tracked: frozenset[str]) -> None:
        """Follow the state changes of ``tracked``, subscribing again only when it changed."""
        if tracked == self._tracked and (self._unsub_states is not None or not tracked):
            return
        unsub = (
            async_track_state_change_event(self._hass, sorted(tracked), self._on_state_change)
            if tracked
            else None
        )
        self._untrack()
        self._unsub_states = unsub
        self._tracked = tracked

    def _untrack(self) -> None:
        unsub, self._unsub_states = self._unsub_states, None
        self._tracked = frozenset()
        if unsub is not None:
            try:
                unsub()
            except Exception:
                _LOGGER.debug("Could not stop following the entities' states", exc_info=True)

    def _call_listeners(self) -> None:
        for update in list(self._listeners):
            try:
                update()
            except Exception:
                _LOGGER.warning("A listener of the evaluation failed", exc_info=True)

    def _schedule_save(self) -> None:
        """Write the totals ``SAVE_DELAY_S`` after the first evaluation since the last write.

        Home Assistant's ``Store.async_delay_save`` pushes a pending write back on every call, so
        calling it after each evaluation would never write while running: it is called only when
        no write is pending, and the write takes the totals of the evaluation just before it."""
        if self._stopped or self._save_pending:
            return
        self._save_pending = True
        try:
            self._store.async_delay_save(self._saved, SAVE_DELAY_S)
        except Exception:
            self._save_pending = False
            _LOGGER.warning("The zones' check totals could not be saved", exc_info=True)

    def _saved(self) -> dict[str, object]:
        """The data a delayed write takes (called by the store when it writes, in the event
        loop): the copy made at the last evaluation, never the live states. Never raises."""
        self._save_pending = False
        return self._totals

    async def _async_load_totals(self) -> None:
        """Restore the stored totals, ``"zones"`` and ``"compare"`` each on its own (E3-31):
        one that cannot be read starts again without the other's being lost."""
        try:
            data = await self._store.async_load()
        except Exception:
            _LOGGER.warning(_ZONES_NOT_RESTORED, exc_info=True)
            return
        if data is None:
            return
        restored = _restore(data)
        if restored is None:
            _LOGGER.warning(_ZONES_NOT_RESTORED)
            return
        self._rogue, self._never, self._compare = restored
        self._totals = _totals_data(*restored)

    @callback
    def _on_component_loaded(self, event: Event[EventComponentLoaded]) -> None:
        if self._stopped or event.data.get("component") != VT_DOMAIN:
            return
        self._registration.check()
        self.async_evaluate()

    @callback
    def _on_tick(self, _now: datetime) -> None:
        self.async_evaluate()

    @callback
    def _on_state_change(self, event: Event[EventStateChangedData]) -> None:
        """Home Assistant calls this inside the state write (VT's, for a zone's climate): the
        evaluation is only requested for the next turn of the event loop, never run inline. A
        call that comes after stop does nothing (``async_request_evaluation``). Of the entity that
        holds the heating off a change of attributes alone asks for nothing, and no debounce lets
        a "heat" stand once it is on."""
        if event.data["entity_id"] == self._held_off_id:
            old, new = event.data["old_state"], event.data["new_state"]
            if old is not None and new is not None and old.state == new.state:
                return
            if new is not None and new.state == STATE_ON and self._answered.heat is True:
                self._hass.loop.call_soon(self.async_evaluate)
                return
        self._hass.loop.call_soon(self.async_request_evaluation)
