"""What the user is told in Settings → Repairs: VT missing or not accepting the plugin, VT's
central boiler not usable, a zone that cannot be read, keeps asking or can never call, a start-up
that takes too long, stored settings replaced.

Each repair has a condition, read from the runtime's last snapshot after every evaluation, and a
hold (``core/persist.py``): it is raised once its condition has held for the raise time and
cleared once it has been false for the clear time; an unknown condition neither raises nor
clears, and its time counts toward neither. Zone repairs wait (unknown) while VT itself is not
loaded or does not accept the plugin, so a VT outage is one repair. The times are drafts until the
owner's test session (P6).

Across a reload the repairs stay: the next watcher adopts every active repair of the entry —
also one whose zone is gone, which then clears. Disabling the plugin deletes them; removing it
lets Home Assistant delete them. A repair deleted by its fix flow is not raised again until its
condition has cleared and held again. The repairs are not persistent: Home Assistant stores them
without their placeholders, so no zone title is kept in its files (E3-34). Nothing here writes
to VT.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import TYPE_CHECKING, Final

from homeassistant.core import callback
from homeassistant.helpers import issue_registry as ir
from homeassistant.util import dt as dt_util
from homeassistant.util.hass_dict import HassKey

from .const import DOMAIN
from .core.house import HouseReason
from .core.never import NeverCall
from .core.persist import Hold, HoldState, step_hold
from .core.reading import Problem
from .options import Settings, clean_options
from .vt_boundary import BoilerSource, BoilerState, count_threshold_off, power_threshold_off
from .zones import Registration

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant

    from .runtime import FgdRuntime, Snapshot, ZoneView

_LOGGER = logging.getLogger(__name__)


class IssueKey(StrEnum):
    """The repairs' translation keys (``issues.<key>``)."""

    VT_MISSING = "vt_missing"
    VT_UNSUPPORTED = "vt_unsupported"
    BOILER_MISSING = "boiler_missing"
    BOILER_NOT_CONFIGURED = "boiler_not_configured"
    THRESHOLDS_ZERO = "thresholds_zero"
    NO_ZONES = "no_zones"
    START_WAITING = "start_waiting"
    SETTINGS_REPLACED = "settings_replaced"
    ZONE_UNLINKED = "zone_unlinked"
    ZONE_NOT_READY = "zone_not_ready"
    ZONE_STALE = "zone_stale"
    ZONE_SAFETY = "zone_safety"
    ZONE_ROGUE = "zone_rogue"
    ZONE_NEVER_OPEN = "zone_never_open"
    ZONE_NO_RULE = "zone_no_rule"


FIXABLE: Final = frozenset({IssueKey.BOILER_MISSING, IssueKey.ZONE_ROGUE})
"""The repairs with a fix flow (``repairs.py``)."""
ZONE_UNREADABLE: Final = "zone_unreadable_"
"""A zone's issue id prefixes; the zone's VT entry id follows (never its title)."""
ZONE_ROGUE: Final = "zone_rogue_"
ZONE_NEVER: Final = "zone_never_"
HOUSE_KEYS: Final = (
    IssueKey.VT_MISSING,
    IssueKey.VT_UNSUPPORTED,
    IssueKey.BOILER_MISSING,
    IssueKey.BOILER_NOT_CONFIGURED,
    IssueKey.THRESHOLDS_ZERO,
    IssueKey.NO_ZONES,
    IssueKey.START_WAITING,
    IssueKey.SETTINGS_REPLACED,
)
"""The repairs that are not a zone's: each issue id is its key."""

VT_HOLD: Final = Hold(900.0, 300.0)
"""VT's own repairs: longer than a VT or Home Assistant restart. Draft."""
ZONE_HOLD: Final = Hold(3600.0, 600.0)
"""A zone not readable: its own staleness has already waited its limit. Draft."""
ROGUE_HOLD: Final = Hold(0.0, 3600.0)
"""The core holds the flag itself (G36's hour); the clear is the plugin's. Draft."""
NEVER_HOLD: Final = Hold(0.0, 600.0)
"""The core holds the flag itself; the clear is the plugin's. Draft."""
AT_ONCE: Final = Hold(0.0, 0.0)
START_MARGIN_S: Final = 900.0
"""Beyond the start-up gate's longest legitimate wait, before its repair. Draft."""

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
"""A zone's problem → its repair; a problem not named here (the reading's own wrong settings)
is no repair of the zone's."""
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


def _house(snapshot: Snapshot) -> list[tuple[IssueKey, bool | None, Mapping[str, str]]]:
    """The repairs that are not a zone's (but ``settings_replaced``), from a usable snapshot."""
    central = snapshot.central
    loaded = central.vt_loaded
    registration = snapshot.registration

    vt_unsupported: bool | None = None
    if loaded and registration is Registration.UNSUPPORTED:
        vt_unsupported = True
    elif loaded and registration is Registration.REGISTERED:
        vt_unsupported = False

    # VT's boiler state read from nowhere, or from a pick that is not really there (no state, or
    # Home Assistant's "restored" placeholder): the repair, whose flow then replaces the pick.
    boiler_missing: bool | None = None
    if loaded:
        boiler_missing = central.boiler_source is BoilerSource.MISSING or (
            central.boiler_source is BoilerSource.PICKED
            and (central.boiler is BoilerState.MISSING or central.boiler_restored)
        )

    not_configured: bool | None = None
    if loaded and central.configured is False:
        not_configured = True
    elif central.configured is True:
        not_configured = False

    count_off = count_threshold_off(central.count_threshold)
    power_off = power_threshold_off(central.power_threshold)
    thresholds_zero: bool | None = None
    if count_off is not None and power_off is not None:
        if not (count_off and power_off):
            thresholds_zero = False
        elif loaded:
            thresholds_zero = True

    no_zones: bool | None = None
    if snapshot.zones:
        no_zones = False
    elif loaded and registration is Registration.REGISTERED:
        no_zones = True

    waiting: list[str] = []
    if len(snapshot.decision.zones) == len(snapshot.zones):
        waiting = [
            _name(view)
            for view, share in zip(snapshot.zones, snapshot.decision.zones, strict=True)
            if not share.settled
        ]
    starting = snapshot.decision.reason is HouseReason.STARTING

    empty: Mapping[str, str] = MappingProxyType({})
    return [
        (IssueKey.VT_MISSING, not loaded, empty),
        (IssueKey.VT_UNSUPPORTED, vt_unsupported, empty),
        (IssueKey.BOILER_MISSING, boiler_missing, empty),
        (IssueKey.BOILER_NOT_CONFIGURED, not_configured, empty),
        (IssueKey.THRESHOLDS_ZERO, thresholds_zero, empty),
        (IssueKey.NO_ZONES, no_zones, empty),
        (IssueKey.START_WAITING, starting, MappingProxyType({"zones": ", ".join(waiting)})),
    ]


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
    if unknown:
        rogue = None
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
            ROGUE_HOLD,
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
) -> list[Condition]:
    """Every repair's condition from the runtime's last snapshot: the house's, then each counted
    zone's. Without a snapshot, or after a failed check, every condition is unknown but
    ``settings_replaced``, which ``problems`` (the options' own cleaning) decides."""
    start_hold = Hold(
        settings.zone.settle_max_s + settings.house.start_delay_s + START_MARGIN_S, 0.0
    )
    boiler_data: Mapping[str, str] = MappingProxyType({"entry_id": entry_id})
    usable = snapshot is not None and not failed
    house: list[tuple[IssueKey, bool | None, Mapping[str, str]]]
    if snapshot is not None and usable:
        house = _house(snapshot)
    else:
        empty: Mapping[str, str] = MappingProxyType({})
        house = [(key, None, empty) for key in HOUSE_KEYS if key is not IssueKey.SETTINGS_REPLACED]
    result = [
        Condition(
            key.value,
            key,
            value,
            start_hold if key is IssueKey.START_WAITING else VT_HOLD,
            placeholders,
            boiler_data if key is IssueKey.BOILER_MISSING else None,
        )
        for key, value, placeholders in house
    ]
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

    def _update(self) -> None:
        now = dt_util.utcnow().timestamp()
        runtime = self._runtime
        snapshot, failed = runtime.snapshot, runtime.failed
        _options, problems = clean_options(self._entry.options)
        found = conditions(snapshot, failed, runtime.settings, problems, self._entry.entry_id)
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
                    and issue.translation_key != condition.key.value
                ):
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
