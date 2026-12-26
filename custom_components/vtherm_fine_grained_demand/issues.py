"""What the user is told in Settings → Repairs: VT missing or not accepting the plugin, VT unable
to ask the plugin about the boiler (or another plugin holding the one place), VT's central boiler
not working with the plugin, the boiler left on, VT's thresholds both off, a zone that cannot be
read, keeps asking or can never call, a zone VT gives no safety delay, the plugin's wait for the
valves added to VT's activation delay, stored settings replaced. None of them changes a decision.

Each repair has a condition, read from the runtime's last snapshot and its view of VT's control
after every evaluation, and a hold (``core/persist.py``): it is raised once its condition has held
for the raise time and cleared once it has been false for the clear time; an unknown condition
neither raises nor clears, and its time counts toward neither. Zone repairs wait (unknown) while
VT itself is not loaded or does not accept the plugin, so a VT outage is one repair. There is no
repair for a boiler that did not follow: what VT does with its commands is VT's. The times are
drafts until the owner's test session (P6).

Across a reload the repairs stay: the next watcher adopts every active repair of the entry —
also one whose zone is gone, which then clears. Disabling the plugin deletes them; removing it
lets Home Assistant delete them. A repair deleted by its fix flow is not raised again until its
condition has cleared and held again. The repairs are not persistent: Home Assistant stores them
without their placeholders, so no zone title is kept in its files (E3-34). A repair of an older
version that the plugin no longer raises is deleted at the start. Nothing here writes to VT; the
one repair with a button (the thresholds) is settled by ``repairs.py``.
"""

from __future__ import annotations

import asyncio
import logging
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import TYPE_CHECKING, Final

from homeassistant.core import callback
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.translation import async_get_translations
from homeassistant.util import dt as dt_util
from homeassistant.util.hass_dict import HassKey

from .const import DOMAIN, VT_REQUIRED
from .core.never import NeverCall
from .core.params import NO_SAFETY_DELAY_S
from .core.persist import Hold, HoldState, step_hold
from .core.reading import Problem
from .options import Settings, clean_options
from .runtime import ControlState
from .vt_boundary import (
    DELAY_KEY,
    DeciderStatus,
    VtCentral,
    count_threshold_off,
    power_threshold_off,
)
from .zones import VT_DOMAIN, Registration

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant

    from .runtime import ControlView, FgdRuntime, Snapshot, ZoneView

_LOGGER = logging.getLogger(__name__)


class IssueKey(StrEnum):
    """The repairs' translation keys (``issues.<key>``)."""

    VT_MISSING = "vt_missing"
    VT_UNSUPPORTED = "vt_unsupported"
    CONTROL_UNSUPPORTED = "control_unsupported"
    CONTROL_TAKEN = "control_taken"
    BOILER_LEFT_ON = "boiler_left_on"
    BOILER_NOT_CONFIGURED = "boiler_not_configured"
    THRESHOLDS_ZERO = "thresholds_zero"
    NO_ZONES = "no_zones"
    SAFETY_DELAY_MISSING = "safety_delay_missing"
    DELAYS_ADD_UP = "delays_add_up"
    SETTINGS_REPLACED = "settings_replaced"
    ZONE_UNLINKED = "zone_unlinked"
    ZONE_NOT_READY = "zone_not_ready"
    ZONE_STALE = "zone_stale"
    ZONE_SAFETY = "zone_safety"
    ZONE_ROGUE = "zone_rogue"
    ZONE_NEVER_OPEN = "zone_never_open"
    ZONE_NO_RULE = "zone_no_rule"


FIXABLE: Final = frozenset({IssueKey.THRESHOLDS_ZERO, IssueKey.ZONE_ROGUE})
"""The repairs with a fix flow (``repairs.py``)."""
ZONE_UNREADABLE: Final = "zone_unreadable_"
"""A zone's issue id prefixes; the zone's VT entry id follows (never its title)."""
ZONE_ROGUE: Final = "zone_rogue_"
ZONE_NEVER: Final = "zone_never_"
HOUSE_KEYS: Final = (
    IssueKey.VT_MISSING,
    IssueKey.VT_UNSUPPORTED,
    IssueKey.CONTROL_UNSUPPORTED,
    IssueKey.CONTROL_TAKEN,
    IssueKey.BOILER_LEFT_ON,
    IssueKey.BOILER_NOT_CONFIGURED,
    IssueKey.THRESHOLDS_ZERO,
    IssueKey.NO_ZONES,
    IssueKey.SAFETY_DELAY_MISSING,
    IssueKey.DELAYS_ADD_UP,
    IssueKey.SETTINGS_REPLACED,
)
"""The repairs that are not a zone's: each issue id is its key."""
RENEWED: Final = frozenset(
    {
        IssueKey.VT_UNSUPPORTED,
        IssueKey.CONTROL_UNSUPPORTED,
        IssueKey.SAFETY_DELAY_MISSING,
        IssueKey.DELAYS_ADD_UP,
    }
)
"""The repairs whose raised text is renewed when its placeholders change (VT's version, the zones
listed, the delays' numbers); the others keep the text they were raised with until they clear."""

VT_HOLD: Final = Hold(900.0, 300.0)
"""VT's own repairs: longer than a VT or Home Assistant restart. Draft."""
CONTROL_HOLD: Final = Hold(0.0, 300.0)
"""A VT that cannot ask, or another plugin in its one place: raised at once, a state that only
a restart of VT or of the plugin ends. Draft."""
LEFT_ON_HOLD: Final = Hold(300.0, 0.0)
"""The boiler left on: raised once the condition has held this long, cleared at once. Draft."""
DECIDER_MAX: Final = 100
"""The most characters of the other decider's name in a repair."""
ZONE_HOLD: Final = Hold(3600.0, 600.0)
"""A zone not readable: its own staleness has already waited its limit. Draft."""
ROGUE_HOLD: Final = Hold(0.0, 3600.0)
"""The core holds the flag itself (G36's hour); the clear is the plugin's. Draft."""
NEVER_HOLD: Final = Hold(0.0, 600.0)
"""The core holds the flag itself; the clear is the plugin's. Draft."""
AT_ONCE: Final = Hold(0.0, 0.0)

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
"""Why a zone can never call → its repair; a zero weight has none (not a form field, E3-29)."""
_PREFIXES: Final[Mapping[str, tuple[Hold, IssueKey]]] = MappingProxyType(
    {
        ZONE_UNREADABLE: (ZONE_HOLD, IssueKey.ZONE_STALE),
        ZONE_ROGUE: (ROGUE_HOLD, IssueKey.ZONE_ROGUE),
        ZONE_NEVER: (NEVER_HOLD, IssueKey.ZONE_NO_RULE),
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


def _control_unsupported(control: ControlView | None) -> tuple[bool | None, Hold]:
    """VT cannot ask the plugin (at once), or refused it (after VT's hold): True; registered or
    another decider there: False; not decided yet (VT not loaded, not started): unknown."""
    if control is None:
        return None, CONTROL_HOLD
    status = control.status
    if status is DeciderStatus.UNSUPPORTED:
        return True, CONTROL_HOLD
    if status is DeciderStatus.REFUSED:
        return True, VT_HOLD
    if status in (DeciderStatus.REGISTERED, DeciderStatus.TAKEN):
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
    (unknown) without a usable ``snapshot``; the ones about VT's control stand on ``control``
    alone, unknown only when it could not be read."""
    central = snapshot.central if snapshot is not None else None
    loaded = central.vt_loaded if central is not None else None
    registration = snapshot.registration if snapshot is not None else None

    vt_missing: bool | None = None if loaded is None else not loaded
    vt_unsupported: bool | None = None
    if loaded and registration is Registration.UNSUPPORTED:
        vt_unsupported = True
    elif loaded and registration is Registration.REGISTERED:
        vt_unsupported = False

    unsupported, unsupported_hold = _control_unsupported(control)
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
            IssueKey.VT_UNSUPPORTED.value,
            IssueKey.VT_UNSUPPORTED,
            vt_unsupported,
            VT_HOLD,
            versions,
        ),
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


def _delays_add_up(
    snapshot: Snapshot | None, settings: Settings, control: ControlView | None, vt_field: str
) -> Condition:
    """The plugin's own wait for the valves and VT's activation delay both run: raised while VT
    follows the plugin and both are above 0; cleared when either is 0, or when VT does not follow
    the plugin (then only VT's delay runs, and it must stay). Waiting for VT, or VT's delay
    missing, unreadable or outside what its form accepts (or no usable ``snapshot``): unknown,
    nothing guessed. The repair changes no decision."""
    state = _control_state(control)
    opening = settings.zone.opening_s
    delay = snapshot.central.boiler.delay_s if snapshot is not None else None
    value: bool | None = None
    if not math.isfinite(opening) or opening <= 0.0:
        value = False
    elif state is None or state is ControlState.WAITING:
        value = None
    elif state is not ControlState.ACTIVE:
        value = False
    elif delay is not None and math.isfinite(delay):
        value = delay > 0.0
    delay_s = delay if delay is not None and math.isfinite(delay) else 0.0
    placeholders = MappingProxyType(
        {
            "opening": _whole(opening),
            "vt_delay": _whole(delay_s),
            "total": _whole(opening + delay_s),
            "vt_field": vt_field,
        }
    )
    return Condition(
        IssueKey.DELAYS_ADD_UP.value, IssueKey.DELAYS_ADD_UP, value, VT_HOLD, placeholders
    )


def _zone(view: ZoneView, unknown: bool, settings: Settings, entry_id: str) -> list[Condition]:
    """A zone's three repairs; each unknown while ``unknown`` (VT not loaded, not accepting the
    plugin, or the plugin's last check failed)."""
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
    elif not view.may_call:
        # Switched off: its asking time is not judged, so a repair shown clears at this
        # evaluation, and a share still over 70 % does not leave the condition unknown below.
        # Switched on, the hour over the share runs again.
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
    ]


def conditions(
    snapshot: Snapshot | None,
    failed: bool,
    settings: Settings,
    problems: Sequence[str],
    entry_id: str,
    control: ControlView | None = None,
    vt_field: str = DELAY_KEY,
) -> list[Condition]:
    """Every repair's condition from the runtime's last snapshot and its ``control`` view of VT:
    the house's, then each counted zone's. Without a snapshot, or after a failed check, every
    condition that reads VT is unknown; the ones about VT's control stand on ``control`` (None:
    unknown). ``settings_replaced`` is ``problems``' (the options' own cleaning). ``vt_field`` is
    VT's own name of its activation delay field, for the repair that tells the delays add up."""
    usable = snapshot is not None and not failed
    seen = snapshot if usable else None
    result = _house(seen, control, entry_id)
    result.append(_safety_delay(seen))
    result.append(_delays_add_up(seen, settings, control, vt_field))
    result.append(
        Condition(
            IssueKey.SETTINGS_REPLACED.value,
            IssueKey.SETTINGS_REPLACED,
            bool(problems),
            AT_ONCE,
            MappingProxyType({"settings": ", ".join(problems)}),
        )
    )
    if snapshot is not None:
        unknown = (
            not usable
            or not snapshot.central.vt_loaded
            or snapshot.registration is not Registration.REGISTERED
        )
        for view in snapshot.zones:
            result.extend(_zone(view, unknown, settings, entry_id))
    return result


class IssueWatcher:
    """Raises and clears the entry's repairs after each of the runtime's evaluations."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, runtime: FgdRuntime) -> None:
        self._hass = hass
        self._entry = entry
        self._runtime = runtime
        self._holds: dict[str, HoldState] = {}
        self._keys: dict[str, str] = {}
        """The key of every tracked hold, pending or raised; dropped with its hold."""
        self._unsub: Callable[[], None] | None = None
        self._vt_field = DELAY_KEY
        """VT's name of its activation delay field; its key until the translation is read."""
        self._vt_field_task: asyncio.Task[None] | None = None
        self._vt_field_asked = False
        """Set before the load task is created: a task may run at once (eagerly) and update
        before ``_vt_field_task`` is assigned, so the task itself cannot tell it was started."""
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

    async def _async_load_vt_field(self) -> None:
        """VT's own name of its activation delay field, in Home Assistant's language, from VT's
        translations; the field's key stays when they cannot be read. Once per start: the
        repair's text is renewed when the name arrives (``RENEWED``)."""
        try:
            texts = await async_get_translations(
                self._hass, self._hass.config.language, "config", [VT_DOMAIN]
            )
        except Exception:
            _LOGGER.debug("Could not read Versatile Thermostat's translations", exc_info=True)
            return
        suffix = f".data.{DELAY_KEY}"
        for key in sorted(texts):
            text = texts[key]
            if (
                key.startswith(f"component.{VT_DOMAIN}.config.")
                and key.endswith(suffix)
                and text.strip()
            ):
                self._vt_field = text.strip()
                self.update()
                return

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
            self._vt_field,
        )
        wants_field = not self._vt_field_asked and any(
            condition.key is IssueKey.DELAYS_ADD_UP and condition.value is True
            for condition in found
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

        # Last, once this evaluation is fully applied: a task that runs at once (eagerly) updates
        # again inside the call, and must find the holds and the repairs as this one left them.
        # The flag is set first, so that update does not ask again, and stays set when the load
        # fails: the repair stands with the field's key, the load is not repeated.
        if wants_field:
            self._vt_field_asked = True
            self._vt_field_task = self._entry.async_create_background_task(
                self._hass, self._async_load_vt_field(), f"{DOMAIN} VT's field name"
            )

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
