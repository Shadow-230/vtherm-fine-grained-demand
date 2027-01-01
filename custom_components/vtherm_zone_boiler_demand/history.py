"""Keeps the last 24 hours for the chart in the VTherm Dashboard, and answers its one question.

A listener of the runtime, beside the decision and after it: it is called once the answer was
given and VT was asked, reads what the runtime then holds, and writes nothing but its own record
(``core/history.py``) in its own store. Whatever fails here is caught here: a fault or a damaged
file can only empty the chart.

What is recorded is what VT gets (``runtime.command``), not the last evaluation's result; while
the evaluation failed or the plugin is blind, both sums and every zone are "not known". VT's power
threshold is recorded as it was then, for the chart draws the power as a share of it, and so are
the watts under which the zones by power end a call.
The store is written at most every ``SAVE_DELAY_S`` and at stop; a crash loses the time since the
last write, which is then a gap.

The command ``history`` is read only, for any signed-in user, like ``dashboard``
(``websocket_api.py``): it answers from memory and never evaluates.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import TYPE_CHECKING, Any, Final

import probatio
from homeassistant.components.websocket_api import async_register_command
from homeassistant.components.websocket_api.connection import ActiveConnection
from homeassistant.components.websocket_api.decorators import websocket_command
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util
from homeassistant.util.hass_dict import HassKey

from .const import DOMAIN
from .core.history import (
    DecidedBy,
    History,
    HistoryPoint,
    ZoneMark,
    answer_of,
    from_data,
    observe,
    to_data,
)
from .core.house import Outcome, Role, ZoneShare
from .core.params import usable_threshold
from .entity import (
    ZoneRequest,
    asked_watts,
    house_asked,
    house_judged,
    share_of_start,
    watts_up,
    zone_request_state,
)
from .runtime import ControlState
from .websocket_api import NOT_RUNNING, running_runtime

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry

    from .runtime import ZbdRuntime, ZoneView

__all__ = [
    "COMMAND",
    "HISTORY_KEY",
    "HistoryRecorder",
    "async_register",
    "async_remove_history",
    "history_view",
    "house_point",
    "store_key",
]

_LOGGER = logging.getLogger(__name__)

COMMAND: Final = f"{DOMAIN}/history"
"""The command's name, as the chart sends it."""
STORE_VERSION: Final = 3
SAVE_DELAY_S: Final = 600
"""The record is written at most this often while running, and at stop."""
HISTORY_KEY: HassKey[HistoryRecorder] = HassKey(f"{DOMAIN}_history")
"""The running entry's record."""

_REGISTERED: HassKey[bool] = HassKey(f"{DOMAIN}_history_command")


def store_key(entry_id: str) -> str:
    """The name of the entry's file in Home Assistant's storage."""
    return f"{DOMAIN}.{entry_id}.history"


class _RecordStore(Store[dict[str, Any]]):
    """The record's file."""

    async def _async_migrate_func(
        self, old_major_version: int, old_minor_version: int, old_data: Any
    ) -> dict[str, Any]:
        """A file of an older version holds one measure for all the zones, which the chart does not
        have: the record starts again, and that is no fault."""
        if not 0 < old_major_version < STORE_VERSION:
            raise NotImplementedError
        _LOGGER.info("The history for the dashboard starts again: the old one has another measure")
        return to_data(History())


def _store(hass: HomeAssistant, entry_id: str) -> _RecordStore:
    # Atomic: a write cut short would leave a damaged file, for which Home Assistant raises a
    # critical repair of its own.
    return _RecordStore(hass, STORE_VERSION, store_key(entry_id), atomic_writes=True)


def _mark(view: ZoneView, share: ZoneShare | None) -> ZoneMark:
    """The zone's state for the chart; ``share`` None: the house did not judge it."""
    request = zone_request_state(view, share, False)
    if share is None or request is None:
        return ZoneMark.UNKNOWN
    if request is ZoneRequest.ASKS:
        # as the dashboard's list: a zone in the call counts, unless its role says that it is shut
        shut = share.role in (Role.CLOSED, Role.HEAD_OFF, Role.OPENING_UNKNOWN)
        counted = share.part > 0.0 or (share.member is not None and not shut)
        return ZoneMark.FULL if counted else ZoneMark.FULL_UNCOUNTED
    return ZoneMark.NONE


def house_point(runtime: ZbdRuntime, now: float) -> tuple[HistoryPoint, dict[str, str]]:
    """What the runtime holds at ``now`` (UTC seconds) as a point of the record, and the zones'
    titles by id."""
    command = runtime.command
    followed = command is not None and runtime.control.state is ControlState.ACTIVE
    shortage: float | None = None
    asked_w: int | None = None
    threshold_w: float | None = None
    end_w: float | None = None
    marks: list[tuple[str, ZoneMark]] = []
    titles: dict[str, str] = {}
    snapshot = runtime.snapshot
    if snapshot is not None:
        decision = snapshot.decision
        if not runtime.failed:
            threshold_w = usable_threshold(snapshot.threshold_w)
        if threshold_w is not None:
            end_w = max(threshold_w - runtime.settings.house.hysteresis_w, 0.0)
        judged = not runtime.failed and not runtime.blind and decision.outcome is not Outcome.DEFER
        for view in snapshot.zones:
            titles[view.unique_id] = view.title
            share = decision.zones.get(view.unique_id) if judged else None
            marks.append((view.unique_id, _mark(view, share)))
        if judged and house_judged(snapshot):
            shortage = share_of_start(decision.shortage_fill, 4)
            asked_w = asked_watts(house_asked(snapshot), threshold_w)
    point = HistoryPoint(
        at=now,
        shortage=shortage,
        asked_w=asked_w,
        threshold_w=watts_up(threshold_w),
        call=command,
        decided_by=DecidedBy.PLUGIN if followed else DecidedBy.VT,
        zones=tuple(marks),
        end_w=watts_up(end_w),
    )
    return point, titles


class HistoryRecorder:
    """The record of one entry, from its start until its stop."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, runtime: ZbdRuntime) -> None:
        self._hass = hass
        self._runtime = runtime
        self._store = _store(hass, entry.entry_id)
        self._history = History()
        self._loaded = False
        """The store was read: writing loses nothing that could still be restored."""
        self._save_pending = False
        """A delayed write is scheduled and has not taken its data yet."""
        self._stopped = False
        self._failure_logged = False
        self._unsub: Callable[[], None] | None = None

    @property
    def history(self) -> History:
        """The record as it stands."""
        return self._history

    @property
    def stopped(self) -> bool:
        """Whether the record is no longer kept."""
        return self._stopped

    async def async_start(self) -> None:
        """Register the command, restore the record, then follow the runtime. Raises nothing but
        ``CancelledError``."""
        if self._stopped:
            return
        try:
            async_register(self._hass)
            await self._async_load()
            if self.stopped:  # stopped while the store was read
                return
            self._unsub = self._runtime.async_add_listener(self._on_evaluated)
        except Exception:
            _LOGGER.warning("The history for the dashboard could not be started", exc_info=True)
            return
        self._on_evaluated()

    async def _async_load(self) -> None:
        """Restore the record; one that cannot be read starts again."""
        try:
            data = await self._store.async_load()
            if data is not None:
                self._history = from_data(data, dt_util.utcnow().timestamp())
        except Exception:
            _LOGGER.warning(
                "The history for the dashboard could not be restored; it starts again",
                exc_info=True,
            )
        self._loaded = True

    @callback
    def _on_evaluated(self) -> None:
        """The runtime has evaluated and answered. Never raises."""
        if self._stopped or self._runtime.stopped:
            return
        try:
            now = dt_util.utcnow().timestamp()
            point, titles = house_point(self._runtime, now)
            self._history = observe(self._history, point, now, titles)
            self._schedule_save()
        except Exception:
            log = _LOGGER.debug if self._failure_logged else _LOGGER.warning
            self._failure_logged = True
            log("The history for the dashboard could not be kept", exc_info=True)
        else:
            self._failure_logged = False

    def _schedule_save(self) -> None:
        """Write the record ``SAVE_DELAY_S`` after the first observation since the last write:
        only when no write is pending, since every call of ``async_delay_save`` puts it off."""
        if self._save_pending:
            return
        self._save_pending = True
        try:
            self._store.async_delay_save(self._saved, SAVE_DELAY_S)
        except BaseException:
            self._save_pending = False
            raise

    def _saved(self) -> dict[str, Any]:
        """The data a delayed write takes, called by the store when it writes."""
        self._save_pending = False
        return to_data(self._history)

    def _end(self) -> None:
        """Nothing is recorded or answered from now on."""
        self._stopped = True
        unsub, self._unsub = self._unsub, None
        if unsub is not None:
            unsub()
        if self._hass.data.get(HISTORY_KEY) is self:
            del self._hass.data[HISTORY_KEY]

    async def async_stop(self) -> None:
        """The entry was unloaded: stop, and write the record; one stopped before the store was
        read is not written over it. Idempotent; raises nothing but ``CancelledError``."""
        if self._stopped:
            return
        self._end()
        if not self._loaded:
            return
        try:
            await self._store.async_save(to_data(self._history))
        except Exception:
            _LOGGER.warning("The history for the dashboard could not be saved", exc_info=True)

    async def async_forget(self) -> None:
        """The entry was removed: stop, drop a pending write and delete the file."""
        self._end()
        await self._store.async_remove()


async def async_remove_history(hass: HomeAssistant, entry_id: str) -> None:
    """Delete the removed entry's file, also when its record still runs because the entities did
    not unload. Raises nothing but ``CancelledError``."""
    try:
        recorder = hass.data.get(HISTORY_KEY)
        if recorder is not None:
            await recorder.async_forget()
        else:
            await _store(hass, entry_id).async_remove()
    except Exception:
        _LOGGER.warning("The history for the dashboard could not be deleted", exc_info=True)


def history_view(hass: HomeAssistant, runtime: ZbdRuntime) -> dict[str, Any]:
    """The answer of the command, every key always present (``core.history.answer_of``); an empty
    record while none is kept."""
    recorder = hass.data.get(HISTORY_KEY)
    return answer_of(
        recorder.history if recorder is not None else History(),
        dt_util.utcnow().timestamp(),
    )


@websocket_command({probatio.Required("type"): COMMAND})
@callback
def ws_history(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """The chart's question: the last 24 hours, from memory."""
    runtime = running_runtime(hass)
    if runtime is None:
        connection.send_error(msg["id"], NOT_RUNNING, "The plugin is not running")
        return
    connection.send_result(msg["id"], history_view(hass, runtime))


@callback
def async_register(hass: HomeAssistant) -> None:
    """Register the command, once per run of Home Assistant."""
    if hass.data.get(_REGISTERED):
        return
    async_register_command(hass, ws_history)
    hass.data[_REGISTERED] = True
