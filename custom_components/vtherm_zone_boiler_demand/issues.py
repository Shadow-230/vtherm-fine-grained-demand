"""What the user is told in Settings → Repairs: VT missing or not accepting the plugin, VT unable
to ask the plugin about the boiler (or another plugin holding the one place), VT's central boiler
not working with the plugin, the boiler left on, VT's thresholds both off, a zone that cannot be
read, keeps asking or can never call, a zone VT gives no safety delay, a zone with no way of
calling chosen or one its thermostat cannot serve, zones that call by power with no power threshold
in VT or one out of their reach, a zone without a power, no time for the valves in VT, no valve's
state known, every thermometer silent, the entity that holds the heating off not readable, a zone
far too cold without heat (with a text of its own while the heating has long been held off), stored
settings replaced. None of them changes a decision.

Each repair has a condition, read from the runtime's last snapshot and its view of VT's control
after every evaluation, and a hold (``core/persist.py``): it is raised once its condition has held
for the raise time and cleared once it has been false for the clear time; an unknown condition
neither raises nor clears, and its time counts toward neither. Zone repairs wait (unknown) while
VT itself is not loaded or does not accept the plugin, so a VT outage is one repair. There is no
repair for a boiler that did not follow: what VT does with its commands is VT's.

Across a reload the repairs stay: the next watcher adopts every active repair of the entry —
also one whose zone is gone, which then clears. Disabling the plugin deletes them; removing it
lets Home Assistant delete them. A repair deleted by its fix flow is not raised again until its
condition has cleared and held again. The repairs are not persistent: Home Assistant stores them
without their placeholders, so no zone title is kept in its files (E3-34). A repair of an older
version that the plugin no longer raises is deleted at the start. Nothing here writes to VT; the
one repair with a button (the thresholds) is settled by ``repairs.py``.
"""

from __future__ import annotations

import logging
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import TYPE_CHECKING, Final

from homeassistant.core import callback
from homeassistant.helpers import issue_registry as ir
from homeassistant.util import dt as dt_util
from homeassistant.util.hass_dict import HassKey

from .const import DOMAIN, VT_REQUIRED
from .core.held_off import Signal
from .core.never import NeverCall
from .core.params import NO_SAFETY_DELAY_S, Way, usable_power, usable_threshold
from .core.persist import Hold, HoldState, step_hold
from .core.reading import Problem
from .core.zone import SHORTFALL_TOLERANCE_K
from .entity import SKIPPED_BLOCKS, by_threshold, watts_up
from .options import ZONES, Settings, clean_options
from .runtime import ControlState, valve_time
from .vt_boundary import DeciderStatus, VtCentral, count_threshold_off, power_threshold_off
from .zones import Registration

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant

    from .runtime import ControlView, Snapshot, ZbdRuntime, ZoneView

_LOGGER = logging.getLogger(__name__)


class IssueKey(StrEnum):
    """The repairs' translation keys (``issues.<key>``)."""

    VT_MISSING = "vt_missing"
    CONTROL_UNSUPPORTED = "control_unsupported"
    CONTROL_TAKEN = "control_taken"
    BOILER_LEFT_ON = "boiler_left_on"
    BOILER_NOT_CONFIGURED = "boiler_not_configured"
    THRESHOLDS_ZERO = "thresholds_zero"
    NO_ZONES = "no_zones"
    SAFETY_DELAY_MISSING = "safety_delay_missing"
    WAY_MISSING = "way_missing"
    POWER_THRESHOLD_MISSING = "power_threshold_missing"
    POWER_THRESHOLD_HIGH = "power_threshold_high"
    POWER_NEEDED = "power_needed"
    POWER_MISSING = "power_missing"
    NO_VALVE_TIME = "no_valve_time"
    OPENING_UNKNOWN = "opening_unknown"
    ALL_SILENT = "all_silent"
    HELD_OFF_UNREADABLE = "held_off_unreadable"
    SETTINGS_REPLACED = "settings_replaced"
    ZONE_UNLINKED = "zone_unlinked"
    ZONE_NOT_READY = "zone_not_ready"
    ZONE_STALE = "zone_stale"
    ZONE_SAFETY = "zone_safety"
    ZONE_ROGUE = "zone_rogue"
    ZONE_NEVER_OPEN = "zone_never_open"
    ZONE_NO_RULE = "zone_no_rule"
    ZONE_NO_PERCENT = "zone_no_percent"
    ZONE_COLD = "zone_cold"
    ZONE_COLD_HELD_OFF = "zone_cold_held_off"


FIXABLE: Final = frozenset({IssueKey.THRESHOLDS_ZERO, IssueKey.ZONE_ROGUE})
"""The repairs with a fix flow (``repairs.py``)."""
ZONE_UNREADABLE: Final = "zone_unreadable_"
"""A zone's issue id prefixes; the zone's VT entry id follows (never its title)."""
ZONE_ROGUE: Final = "zone_rogue_"
ZONE_NEVER: Final = "zone_never_"
ZONE_NO_PERCENT: Final = "zone_no_percent_"
ZONE_COLD: Final = "zone_cold_"
HOUSE_KEYS: Final = (
    IssueKey.VT_MISSING,
    IssueKey.CONTROL_UNSUPPORTED,
    IssueKey.CONTROL_TAKEN,
    IssueKey.BOILER_LEFT_ON,
    IssueKey.BOILER_NOT_CONFIGURED,
    IssueKey.THRESHOLDS_ZERO,
    IssueKey.NO_ZONES,
    IssueKey.SAFETY_DELAY_MISSING,
    IssueKey.WAY_MISSING,
    IssueKey.POWER_THRESHOLD_MISSING,
    IssueKey.POWER_THRESHOLD_HIGH,
    IssueKey.POWER_NEEDED,
    IssueKey.POWER_MISSING,
    IssueKey.NO_VALVE_TIME,
    IssueKey.OPENING_UNKNOWN,
    IssueKey.ALL_SILENT,
    IssueKey.HELD_OFF_UNREADABLE,
    IssueKey.SETTINGS_REPLACED,
)
"""The repairs that are not a zone's: each issue id is its key."""
TOLD_ANEW: Final = frozenset(
    {
        IssueKey.WAY_MISSING,
        IssueKey.POWER_THRESHOLD_MISSING,
        IssueKey.POWER_THRESHOLD_HIGH,
        IssueKey.POWER_NEEDED,
    }
)
"""The repairs whose zones may get cold: other zones are told also to a user who ignored the last
ones."""
RENEWED: Final = TOLD_ANEW | {IssueKey.SAFETY_DELAY_MISSING, IssueKey.POWER_MISSING}
"""The repairs whose raised text is renewed when its placeholders change (the zones listed); the
others keep the text they were raised with until they clear."""
VERY_COLD_K: Final = 2.0
"""A zone this far below its setpoint without heat is told. (Own.)"""

_MET: Final = 1e-6
"""A sum this near its threshold has reached it (as in the core)."""
VT_HOLD: Final = Hold(900.0, 300.0)
"""VT's own repairs: longer than a VT or Home Assistant restart."""
CONTROL_HOLD: Final = Hold(0.0, 300.0)
"""A VT that cannot ask, or another plugin in its one place: raised at once, a state that only
a restart of VT or of the plugin ends."""
LEFT_ON_HOLD: Final = Hold(300.0, 0.0)
"""The boiler left on: raised once the condition has held this long, cleared at once."""
DECIDER_MAX: Final = 100
"""The most characters of the other decider's name in a repair."""
ZONE_HOLD: Final = Hold(3600.0, 600.0)
"""A zone not readable: its own staleness has already waited its limit."""
ROGUE_HOLD: Final = Hold(0.0, 3600.0)
"""The core holds the flag itself (G36's hour); the clear is the plugin's."""
NEVER_HOLD: Final = Hold(0.0, 600.0)
"""The core holds the flag itself; the clear is the plugin's."""
HELD_OFF_HOLD: Final = Hold(3600.0, 300.0)
"""The entity that holds the heating off not readable: its device may be away for a while."""
AT_ONCE: Final = Hold(0.0, 0.0)
COLD_HOLD: Final = Hold(3600.0, 0.0)
"""A cold zone without heat: told after an hour; one burn with its valve open clears it at once,
since short burns would never last out a clearing time."""

WATCHER_KEY: HassKey[IssueWatcher] = HassKey(f"{DOMAIN}_issues")

_UNREADABLE_KEYS: Final[Mapping[Problem, IssueKey]] = MappingProxyType(
    {
        Problem.UNLINKED: IssueKey.ZONE_UNLINKED,
        Problem.READ_ERROR: IssueKey.ZONE_UNLINKED,
        Problem.NOT_READY: IssueKey.ZONE_NOT_READY,
        Problem.MODE_UNKNOWN: IssueKey.ZONE_STALE,
        Problem.NO_TIMESTAMP: IssueKey.ZONE_STALE,
        Problem.STALE: IssueKey.ZONE_STALE,
        Problem.SAFETY: IssueKey.ZONE_SAFETY,
    }
)
"""A zone's problem → its repair; a problem not named here has none of the zone's."""
_NEVER_KEYS: Final[Mapping[NeverCall, IssueKey]] = MappingProxyType(
    {NeverCall.NO_RULE: IssueKey.ZONE_NO_RULE, NeverCall.NEVER_OPEN: IssueKey.ZONE_NEVER_OPEN}
)
"""Why a zone can never call → its repair."""
_PREFIXES: Final[Mapping[str, tuple[Hold, IssueKey]]] = MappingProxyType(
    {
        ZONE_UNREADABLE: (ZONE_HOLD, IssueKey.ZONE_STALE),
        ZONE_ROGUE: (ROGUE_HOLD, IssueKey.ZONE_ROGUE),
        ZONE_NEVER: (NEVER_HOLD, IssueKey.ZONE_NO_RULE),
        ZONE_NO_PERCENT: (VT_HOLD, IssueKey.ZONE_NO_PERCENT),
        ZONE_COLD: (COLD_HOLD, IssueKey.ZONE_COLD),
    }
)
"""A zone issue's hold, and the key it stands under while its zone is gone, by its prefix."""


@dataclass(frozen=True, slots=True)
class Condition:
    """One repair's condition at one moment: True raises, False clears, None waits."""

    issue_id: str
    key: IssueKey
    value: bool | None
    hold: Hold
    placeholders: Mapping[str, str] = MappingProxyType({})
    data: Mapping[str, str] | None = None


def zone_prefix(issue_id: str) -> str | None:
    """The zone prefix of an issue id with a zone after it; None for any other id."""
    for prefix in _PREFIXES:
        if issue_id.startswith(prefix) and len(issue_id) > len(prefix):
            return prefix
    return None


def known_issue(issue_id: str) -> bool:
    """Whether ``issue_id`` is one the watcher raises."""
    return issue_id in HOUSE_KEYS or zone_prefix(issue_id) is not None


def _name(view: ZoneView) -> str:
    """The zone as the user knows it: VT's title, or its unique id when the title is empty."""
    return view.title or view.unique_id


def _whole(value: float) -> str:
    """A measured number in whole units; empty when it is not a finite number."""
    try:
        return str(round(value))
    except ValueError, OverflowError:
        return ""


def _control_state(control: ControlView | None) -> ControlState | None:
    """The plugin's state toward VT; None when it could not be read."""
    return control.state if control is not None else None


def _decider_name(other: str | None) -> str:
    """The other decider's module and class for the repair's text, cut at ``DECIDER_MAX``
    characters; "?" while VT does not name it."""
    if not isinstance(other, str) or not other.strip():
        return "?"
    return other.strip()[:DECIDER_MAX]


def _unsupported(
    registration: Registration | None, control: ControlView | None
) -> tuple[bool | None, Hold]:
    """VT and the plugin do not work together: one cause, an older VT or one that refused the
    plugin, seen at either of its two places. True: VT cannot ask the plugin (at once), refused
    its decider, or does not let it read the zones (after VT's hold). False only when both places
    are known to be good: the zones' link accepted, and the plugin or another one deciding.
    Else unknown (VT not loaded, not started, or not read)."""
    status = control.status if control is not None else None
    if status is DeciderStatus.UNSUPPORTED:
        return True, CONTROL_HOLD
    if status is DeciderStatus.REFUSED or registration is Registration.UNSUPPORTED:
        return True, VT_HOLD
    if registration is Registration.REGISTERED and status in (
        DeciderStatus.REGISTERED,
        DeciderStatus.TAKEN,
    ):
        return False, CONTROL_HOLD
    return None, CONTROL_HOLD


def _control_taken(control: ControlView | None) -> bool | None:
    """Another decider has VT's one place: True; the plugin's state is any other known one:
    False; waiting (VT not loaded, not started) or unknown: unknown."""
    state = _control_state(control)
    if state is None or state is ControlState.WAITING:
        return None
    return state is ControlState.TAKEN


def _not_configured(control: ControlView | None, central: VtCentral | None) -> bool | None:
    """VT is loaded and does not work with the plugin: its state ``not_configured``, or a command
    known to be missing, or the decider registered and VT still not asking (``waiting``). False
    once VT asks, or both commands are there; else unknown."""
    if central is None or not central.vt_loaded:
        return None
    state = _control_state(control)
    boiler = central.boiler
    if (
        state is ControlState.NOT_CONFIGURED
        or boiler.activate is False
        or boiler.deactivate is False
    ):
        return True
    if (
        control is not None
        and control.status is DeciderStatus.REGISTERED
        and state is ControlState.WAITING
    ):
        return True
    if state is ControlState.ACTIVE or (boiler.activate is True and boiler.deactivate is True):
        return False
    return None


def _house(
    snapshot: Snapshot | None, control: ControlView | None, entry_id: str
) -> list[Condition]:
    """The repairs that are not a zone's (but ``settings_replaced``). The ones that read VT wait
    (unknown) without a usable ``snapshot``; the ones about VT's control stand on ``control``,
    but for ``control_unsupported``, which also reads whether the zones' link was accepted."""
    central = snapshot.central if snapshot is not None else None
    loaded = central.vt_loaded if central is not None else None
    registration = snapshot.registration if snapshot is not None else None

    vt_missing: bool | None = None if loaded is None else not loaded
    unsupported, unsupported_hold = _unsupported(registration if loaded else None, control)
    state = _control_state(control)
    left_on: bool | None = control.left_on if control is not None else None

    count_off = count_threshold_off(central.count_threshold) if central is not None else None
    power_off = power_threshold_off(central.power_threshold) if central is not None else None
    thresholds_zero: bool | None = None
    if count_off is not None and power_off is not None:
        if not (count_off and power_off):
            thresholds_zero = False
        elif loaded:
            thresholds_zero = True

    no_zones: bool | None = None
    if snapshot is not None:
        if snapshot.zones:
            no_zones = False
        elif loaded and registration is Registration.REGISTERED:
            no_zones = True

    taken: Mapping[str, str] = MappingProxyType(
        {"decider": _decider_name(control.other if control is not None else None)}
    )
    version = central.version if central is not None else None
    versions: Mapping[str, str] = MappingProxyType(
        {"version": version or "?", "required": VT_REQUIRED}
    )
    required: Mapping[str, str] = MappingProxyType({"required": VT_REQUIRED})
    empty: Mapping[str, str] = MappingProxyType({})
    return [
        Condition(IssueKey.VT_MISSING.value, IssueKey.VT_MISSING, vt_missing, VT_HOLD, required),
        Condition(
            IssueKey.CONTROL_UNSUPPORTED.value,
            IssueKey.CONTROL_UNSUPPORTED,
            unsupported,
            unsupported_hold,
            versions,
        ),
        Condition(
            IssueKey.CONTROL_TAKEN.value,
            IssueKey.CONTROL_TAKEN,
            _control_taken(control),
            CONTROL_HOLD,
            taken if state is ControlState.TAKEN else empty,
        ),
        Condition(IssueKey.BOILER_LEFT_ON.value, IssueKey.BOILER_LEFT_ON, left_on, LEFT_ON_HOLD),
        Condition(
            IssueKey.BOILER_NOT_CONFIGURED.value,
            IssueKey.BOILER_NOT_CONFIGURED,
            _not_configured(control, central),
            VT_HOLD,
        ),
        Condition(
            IssueKey.THRESHOLDS_ZERO.value,
            IssueKey.THRESHOLDS_ZERO,
            thresholds_zero,
            VT_HOLD,
            empty,
            MappingProxyType({"entry_id": entry_id}),
        ),
        Condition(IssueKey.NO_ZONES.value, IssueKey.NO_ZONES, no_zones, VT_HOLD),
    ]


def _safety_delay(snapshot: Snapshot | None) -> Condition:
    """VT gives some counted zone no safety delay (part E): any zone missing, those switched off
    or in the mode off included: raised; none missing and any known: clear; none known, VT not
    loaded or not accepting the plugin, or the last check failed (no usable ``snapshot``):
    unknown. The zones are listed by their titles, sorted, and the delay the plugin assumes
    meanwhile is told in minutes."""
    value: bool | None = None
    missing: list[str] = []
    if (
        snapshot is not None
        and snapshot.central.vt_loaded
        and snapshot.registration is Registration.REGISTERED
    ):
        known = False
        for view in snapshot.zones:
            if view.reading.delay_missing is True:
                missing.append(_name(view))
            elif view.reading.delay_missing is False:
                known = True
        if missing:
            value = True
        elif known:
            value = False
    placeholders = MappingProxyType(
        {"zones": ", ".join(sorted(missing)), "minutes": _whole(NO_SAFETY_DELAY_S / 60.0)}
    )
    return Condition(
        IssueKey.SAFETY_DELAY_MISSING.value,
        IssueKey.SAFETY_DELAY_MISSING,
        value,
        VT_HOLD,
        placeholders,
    )


def _accepted(snapshot: Snapshot | None) -> Snapshot | None:
    """The snapshot where VT is loaded and accepts the plugin; else None."""
    if (
        snapshot is None
        or not snapshot.central.vt_loaded
        or snapshot.registration is not Registration.REGISTERED
    ):
        return None
    return snapshot


def _decides(control: ControlView | None) -> bool | None:
    """Whether the plugin decides about the boiler; None while unknown or waiting for VT."""
    state = _control_state(control)
    if state is None or state is ControlState.WAITING:
        return None
    return state is ControlState.ACTIVE


def _listed(key: IssueKey, names: list[str], value: bool | None, hold: Hold) -> Condition:
    """A house repair that lists zones by their titles, sorted."""
    placeholders = MappingProxyType({"zones": ", ".join(sorted(names))})
    return Condition(key.value, key, value, hold, placeholders)


def _way_missing(snapshot: Snapshot | None) -> Condition:
    """A counted zone, off or not, for which nobody has chosen a way of calling."""
    seen = _accepted(snapshot)
    names = [_name(view) for view in seen.zones if view.settings.way is None] if seen else []
    value = None if seen is None else bool(names)
    return _listed(IssueKey.WAY_MISSING, names, value, AT_ONCE)


def _without_power(snapshot: Snapshot | None, way: Way) -> Condition:
    """Counted zones without a usable power, those off too, that call by ``way``. By power they
    never start the boiler; by temperature they only count for more or less than they should (one
    zone alone in a home needs none). Two repairs, so that ignoring the second does not hide the
    first. It is read from VT's entries, so it does not wait for VT itself."""
    needed = way is Way.PERCENT
    key = IssueKey.POWER_NEEDED if needed else IssueKey.POWER_MISSING
    names: list[str] = []
    value: bool | None = None
    if snapshot is not None:
        names = [
            _name(view)
            for view in snapshot.zones
            if view.settings.way is way and usable_power(view.power_w) is None
        ]
        value = bool(names) and (needed or len(snapshot.zones) > 1)
    return _listed(key, names, value, VT_HOLD)


def _power_threshold_high(snapshot: Snapshot | None) -> Condition:
    """The zones by power never start the boiler: none has a power of its own written in, and all
    of them at full power stay under VT's threshold, the largest of those that never call alone
    counted for no more than the others together. Zones by temperature do not help them. (Also
    what VT's number shows after a change of its unit that VT did not convert.) Where all of them
    are never to call alone and a zone by temperature may, that is what was chosen."""
    seen = _accepted(snapshot)
    zones: list[ZoneView] = []
    value: bool | None = None
    most, threshold = 0.0, None
    if seen is not None and seen.threshold_w is not None:
        threshold = usable_threshold(seen.threshold_w)
        zones = [
            view
            for view in seen.zones
            if view.settings.way is Way.PERCENT and view.has_percent is not False
        ]
        powers = [usable_power(view.power_w) for view in zones]
        total = sum(power for power in powers if power is not None)
        helpers = [
            power or 0.0
            for power, view in zip(powers, zones, strict=True)
            if view.settings.may_call is False
        ]
        most = min(total, 2.0 * (total - max(helpers, default=0.0)))
        only_help = len(helpers) == len(zones) and any(
            view.settings.way is Way.TEMPERATURE and view.settings.may_call is not False
            for view in seen.zones
        )
        value = (
            threshold is not None
            and bool(zones)
            and not only_help
            and all(by_threshold(view.settings) for view in zones)
            and None not in powers  # a power that is missing has its own repair, and comes first
            and most < threshold * (1.0 - _MET)
        )
    placeholders = {
        "zones": ", ".join(sorted(_name(view) for view in zones)),
        "power": str(math.floor(most + _MET)),
        "threshold": "" if threshold is None else str(watts_up(threshold)),
    }
    key = IssueKey.POWER_THRESHOLD_HIGH
    return Condition(key.value, key, value, VT_HOLD, MappingProxyType(placeholders))


def _power_threshold_missing(snapshot: Snapshot | None) -> Condition:
    """Counted zones, those off too, that start the boiler only through VT's power threshold, while
    it is off (told at once) or was never read (after VT's hold)."""
    seen = _accepted(snapshot)
    names: list[str] = []
    value: bool | None = None
    hold = AT_ONCE
    if seen is not None:
        names = [_name(view) for view in seen.zones if by_threshold(view.settings)]
        value = bool(names) and usable_threshold(seen.threshold_w) is None
        if value and seen.threshold_w is None:
            hold = VT_HOLD
    return _listed(IssueKey.POWER_THRESHOLD_MISSING, names, value, hold)


def _no_valve_time(snapshot: Snapshot | None, control: ControlView | None) -> Condition:
    """VT gives the valves no time while the plugin decides: its activation delay is 0 or its
    field is not set."""
    seen = _accepted(snapshot)
    value: bool | None = None
    if seen is not None:
        decides = _decides(control)
        if decides is False:
            value = False
        elif decides:
            seconds = valve_time(seen.central.boiler)
            value = None if seconds is None else seconds <= 0.0
    return Condition(IssueKey.NO_VALVE_TIME.value, IssueKey.NO_VALVE_TIME, value, VT_HOLD)


def _in_use(view: ZoneView) -> bool | None:
    """Whether VT has the zone in a heating mode, not held back by being off, its window or
    cooling; None where its mode is not read."""
    allowed = view.reading.given.heating_allowed
    if view.result.blocked in SKIPPED_BLOCKS or allowed is False:
        return False
    return True if allowed is True else None


def _opening_unknown(snapshot: Snapshot | None) -> Condition:
    """No zone in use with a say tells whether its valve is open."""
    seen = _accepted(snapshot)
    value: bool | None = None
    if seen is not None:
        used = [(view, _in_use(view)) for view in seen.zones]
        judged = [view for view, use in used if use and not view.result.unsure]
        if any(view.result.opening_known for view in judged):
            value = False
        elif judged:
            value = True
        elif all(use is not None for _view, use in used):
            value = False
    return Condition(IssueKey.OPENING_UNKNOWN.value, IssueKey.OPENING_UNKNOWN, value, VT_HOLD)


def _all_silent(snapshot: Snapshot | None) -> Condition:
    """Every zone in use is unsure: nothing calls the boiler."""
    seen = _accepted(snapshot)
    value: bool | None = None
    if seen is not None:
        used = [(view, _in_use(view)) for view in seen.zones]
        unsure = [view.result.unsure for view, use in used if use]
        unread = any(use is None for _view, use in used)
        if not all(unsure):
            value = False
        elif not unread:
            value = bool(unsure)
    return Condition(IssueKey.ALL_SILENT.value, IssueKey.ALL_SILENT, value, VT_HOLD)


def _held_off_unreadable(snapshot: Snapshot | None) -> Condition:
    """The entity that holds the heating off is picked and cannot be read. The text does not name
    it: the panel shows the repairs to every user."""
    value: bool | None = None
    if snapshot is not None:
        value = snapshot.held_off_signal is Signal.UNREADABLE
    key = IssueKey.HELD_OFF_UNREADABLE
    return Condition(key.value, key, value, HELD_OFF_HOLD)


def _served(snapshot: Snapshot, view: ZoneView) -> bool:
    """Whether the boiler runs for a call now with this zone's valve open."""
    return snapshot.decision.state.on and snapshot.boiler_on is True and view.result.open


def _cold(snapshot: Snapshot, view: ZoneView, control: ControlView | None) -> bool | None:
    """A zone far below its setpoint while the plugin decides and no burn serves it. A zone with no
    way chosen has its own repair."""
    decides = _decides(control)
    if decides is None:
        return None
    use = _in_use(view)
    if not decides or view.settings.way is None or use is False:
        return False
    shortage = view.result.shortage_k
    if use is None or shortage is None:
        return None
    return shortage >= VERY_COLD_K - SHORTFALL_TOLERANCE_K and not _served(snapshot, view)


def _cold_key(snapshot: Snapshot) -> IssueKey:
    """Which text a cold zone's repair has: that of a heating held off once it has been for as long
    as the zone has to be cold."""
    held_for_s = snapshot.held_for_s
    if held_for_s is not None and held_for_s >= COLD_HOLD.raise_s:
        return IssueKey.ZONE_COLD_HELD_OFF
    return IssueKey.ZONE_COLD


def _no_percent(view: ZoneView) -> bool | None:
    """A zone set to call by power whose thermostat does not say how much it asks for."""
    if view.settings.way is Way.TEMPERATURE or view.has_percent is True:
        return False
    if view.has_percent is None:
        return None
    return view.settings.way is Way.PERCENT


def _zone(
    view: ZoneView,
    snapshot: Snapshot,
    unknown: bool,
    settings: Settings,
    entry_id: str,
    control: ControlView | None,
) -> list[Condition]:
    """A zone's repairs; each unknown while ``unknown`` (VT not loaded, not accepting the plugin,
    or the plugin's last check failed)."""
    uid = view.unique_id
    zone: Mapping[str, str] = MappingProxyType({"zone": _name(view)})

    problem_key = _UNREADABLE_KEYS.get(view.problem) if view.problem is not None else None
    unreadable: bool | None = None if unknown else problem_key is not None

    checks = settings.checks
    share = view.asking_share
    rogue: bool | None
    rogue_hold = ROGUE_HOLD
    if unknown:
        rogue = None
    elif not view.settings.may_call:
        # May not call alone: its asking time is not judged, so a repair shown clears at this
        # evaluation, and a share still over 70 % does not leave the condition unknown below.
        # Allowed again, the hour over the share runs anew.
        rogue = False
        rogue_hold = AT_ONCE
    elif view.rogue:
        rogue = True
    elif share is not None and view.run_s > checks.rogue_min_run_s and share > checks.rogue_share:
        # Over G36's share past the minimum run time, not flagged yet: the core has not re-held
        # its flag (after a reload its start is not stored) — neither raised nor cleared (E3-22).
        rogue = None
    else:
        rogue = False
    rogue_placeholders = MappingProxyType(
        {
            "zone": _name(view),
            "share": _whole(share * 100.0) if share is not None else "",
            "hours": _whole(view.run_s / 3600.0),
        }
    )

    never_key = next(
        (
            _NEVER_KEYS[reason]
            for reason in NeverCall
            if reason in _NEVER_KEYS and reason in view.never
        ),
        None,
    )
    never: bool | None = None if unknown else never_key is not None

    return [
        Condition(
            f"{ZONE_UNREADABLE}{uid}",
            problem_key if problem_key is not None else IssueKey.ZONE_STALE,
            unreadable,
            ZONE_HOLD,
            zone,
        ),
        Condition(
            f"{ZONE_ROGUE}{uid}",
            IssueKey.ZONE_ROGUE,
            rogue,
            rogue_hold,
            rogue_placeholders,
            MappingProxyType({"entry_id": entry_id, "zone": uid}),
        ),
        Condition(
            f"{ZONE_NEVER}{uid}",
            never_key if never_key is not None else IssueKey.ZONE_NO_RULE,
            never,
            NEVER_HOLD,
            zone,
        ),
        Condition(
            f"{ZONE_NO_PERCENT}{uid}",
            IssueKey.ZONE_NO_PERCENT,
            None if unknown else _no_percent(view),
            VT_HOLD,
            zone,
        ),
        Condition(
            f"{ZONE_COLD}{uid}",
            _cold_key(snapshot),
            None if unknown else _cold(snapshot, view, control),
            COLD_HOLD,
            zone,
        ),
    ]


def _named(problems: Sequence[str], snapshot: Snapshot | None) -> list[str]:
    """The settings of ``clean_options``' problems as the repair lists them: a zone by its title
    in place of its entry's id, where the title is known."""
    named = list(problems)
    for view in snapshot.zones if snapshot is not None else ():
        where = f"{ZONES}.{view.unique_id}"
        for index, problem in enumerate(problems):
            if problem == where:
                named[index] = _name(view)
            elif problem.startswith(f"{where}."):
                named[index] = f"{_name(view)} / {problem[len(where) + 1 :]}"
    return named


def conditions(
    snapshot: Snapshot | None,
    failed: bool,
    settings: Settings,
    problems: Sequence[str],
    entry_id: str,
    control: ControlView | None = None,
) -> list[Condition]:
    """Every repair's condition from the runtime's last snapshot and its ``control`` view of VT:
    the house's, then each counted zone's. Without a snapshot, or after a failed check, every
    condition that reads VT is unknown; the ones about VT's control stand on ``control`` (None:
    unknown). ``settings_replaced`` is ``problems``' (the options' own cleaning)."""
    usable = snapshot is not None and not failed
    seen = snapshot if usable else None
    result = _house(seen, control, entry_id)
    result.append(_safety_delay(seen))
    result.append(_way_missing(seen))
    result.append(_power_threshold_missing(seen))
    result.append(_power_threshold_high(seen))
    result.append(_without_power(seen, Way.PERCENT))
    result.append(_without_power(seen, Way.TEMPERATURE))
    result.append(_no_valve_time(seen, control))
    result.append(_opening_unknown(seen))
    result.append(_all_silent(seen))
    result.append(_held_off_unreadable(seen))
    result.append(
        Condition(
            IssueKey.SETTINGS_REPLACED.value,
            IssueKey.SETTINGS_REPLACED,
            bool(problems),
            AT_ONCE,
            MappingProxyType({"settings": ", ".join(_named(problems, snapshot))}),
        )
    )
    if snapshot is not None:
        unknown = (
            not usable
            or not snapshot.central.vt_loaded
            or snapshot.registration is not Registration.REGISTERED
        )
        for view in snapshot.zones:
            result.extend(_zone(view, snapshot, unknown, settings, entry_id, control))
    return result


class IssueWatcher:
    """Raises and clears the entry's repairs after each of the runtime's evaluations."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, runtime: ZbdRuntime) -> None:
        self._hass = hass
        self._entry = entry
        self._runtime = runtime
        self._holds: dict[str, HoldState] = {}
        self._keys: dict[str, str] = {}
        """The key of every tracked hold, pending or raised; dropped with its hold."""
        self._unsub: Callable[[], None] | None = None
        self._started = False
        self._failure_logged = False

    @property
    def holds(self) -> Mapping[str, HoldState]:
        """Each repair's hold, by issue id (read-only)."""
        return MappingProxyType(dict(self._holds))

    @property
    def keys(self) -> Mapping[str, str]:
        """The key each tracked repair stands under, pending or raised, by issue id
        (read-only)."""
        return MappingProxyType(dict(self._keys))

    @callback
    def async_start(self) -> None:
        """Adopt the entry's active repairs (a reload keeps them shown), follow the runtime's
        evaluations, update once."""
        if self._started:
            return
        self._started = True
        try:
            self._adopt()
        except Exception:
            _LOGGER.warning("The repairs could not be updated", exc_info=True)
            self._failure_logged = True
        self._unsub = self._runtime.async_add_listener(self.update)
        self.update()

    @callback
    def async_stop(self, *, forget: bool) -> None:
        """Stop following the runtime. ``forget``: delete every repair of the entry (the plugin
        disabled) and the holds; else leave them for the next start to adopt. Idempotent."""
        if self._unsub is not None:
            self._unsub()
            self._unsub = None
        if not forget:
            return
        self._holds.clear()
        self._keys.clear()
        try:
            for issue_id in self._entry_issues(active_only=False):
                ir.async_delete_issue(self._hass, DOMAIN, issue_id)
        except Exception:
            _LOGGER.warning("The repairs could not be removed", exc_info=True)

    @callback
    def update(self) -> None:
        """Raise and clear the repairs from the runtime's last evaluation; never raises."""
        if self._unsub is None:
            return
        try:
            self._update()
        except Exception:
            if self._failure_logged:
                _LOGGER.debug("The repairs could not be updated", exc_info=True)
            else:
                _LOGGER.warning("The repairs could not be updated", exc_info=True)
                self._failure_logged = True
            return
        self._failure_logged = False

    def _entry_issues(self, *, active_only: bool) -> list[str]:
        """The ids of this domain's repairs linked to this entry."""
        registry = ir.async_get(self._hass)
        return [
            issue.issue_id
            for issue in list(registry.issues.values())
            if issue.domain == DOMAIN
            and issue.config_entry_id == self._entry.entry_id
            and (issue.active or not active_only)
        ]

    def _adopt(self) -> None:
        """Every active repair of the entry counts as raised; one this watcher does not raise is
        deleted (E3-27)."""
        registry = ir.async_get(self._hass)
        for issue_id in self._entry_issues(active_only=True):
            if not known_issue(issue_id):
                ir.async_delete_issue(self._hass, DOMAIN, issue_id)
                continue
            issue = registry.async_get_issue(DOMAIN, issue_id)
            self._holds[issue_id] = HoldState(raised=True)
            key = issue.translation_key if issue is not None else None
            if isinstance(key, str):
                self._keys[issue_id] = key

    def _control(self) -> ControlView | None:
        """The runtime's view of VT's control; None when it cannot be read, so that only the
        repairs about it wait."""
        try:
            return self._runtime.control
        except Exception:
            _LOGGER.debug("VT's control could not be read for the repairs", exc_info=True)
            return None

    def _update(self) -> None:
        now = dt_util.utcnow().timestamp()
        runtime = self._runtime
        snapshot, failed = runtime.snapshot, runtime.failed
        _options, problems = clean_options(self._entry.options)
        found = conditions(
            snapshot,
            failed,
            runtime.settings,
            problems,
            self._entry.entry_id,
            self._control(),
        )
        listed = {condition.issue_id for condition in found}

        # A zone held (or adopted) that is no longer counted: unknown while VT is not loaded,
        # does not accept the plugin or the last check failed, else false (E3-27).
        gone_value: bool | None = None
        if (
            snapshot is not None
            and not failed
            and snapshot.central.vt_loaded
            and snapshot.registration is Registration.REGISTERED
        ):
            gone_value = False
        gone: set[str] = set()
        for issue_id in list(self._holds):
            prefix = zone_prefix(issue_id)
            if issue_id in listed or prefix is None:
                continue
            hold, key = _PREFIXES[prefix]
            gone.add(issue_id)
            found.append(Condition(issue_id, key, gone_value, hold))

        registry = ir.async_get(self._hass)
        for condition in found:
            issue_id = condition.issue_id
            before = self._holds.get(issue_id, HoldState())
            after = step_hold(before, condition.value, now, condition.hold)
            if after.raised and not before.raised:
                self._create(condition)
            elif after.raised and condition.value is True:
                # A zone's problem changed kind: the same repair, its new text. One a fix flow
                # deleted stays deleted until its condition has cleared and held again.
                issue = registry.async_get_issue(DOMAIN, issue_id)
                if (
                    issue is not None
                    and issue.active
                    and (
                        issue.translation_key != condition.key.value
                        or (
                            condition.key in RENEWED
                            and dict(issue.translation_placeholders or {})
                            != dict(condition.placeholders)
                        )
                    )
                ):
                    # Created again in place: Home Assistant keeps an "ignore" the user gave.
                    # Ignoring one zone that may get cold is not ignoring the next.
                    if condition.key in TOLD_ANEW:
                        ir.async_delete_issue(self._hass, DOMAIN, issue_id)
                    self._create(condition)
            elif before.raised and not after.raised:
                ir.async_delete_issue(self._hass, DOMAIN, issue_id)
            if issue_id in gone and not after.raised:
                self._holds.pop(issue_id, None)
                self._keys.pop(issue_id, None)
                continue
            self._holds[issue_id] = after
            # The key a tracked repair stands under: the condition's current one, but a raised
            # repair whose condition is not true (or whose zone is gone) keeps the key it shows.
            shown_kept = (after.raised and condition.value is not True) or issue_id in gone
            if not (shown_kept and issue_id in self._keys):
                self._keys[issue_id] = condition.key.value

    def _create(self, condition: Condition) -> None:
        ir.async_create_issue(
            self._hass,
            DOMAIN,
            condition.issue_id,
            config_entry_id=self._entry.entry_id,
            data=dict(condition.data) if condition.data else None,
            is_fixable=condition.key in FIXABLE,
            is_persistent=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=condition.key.value,
            translation_placeholders=dict(condition.placeholders) or None,
        )
        self._keys[condition.issue_id] = condition.key.value
