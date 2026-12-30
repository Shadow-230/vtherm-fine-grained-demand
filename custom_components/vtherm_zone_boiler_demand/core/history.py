"""The last 24 hours of the house's decision, for the chart in the dashboard. Nothing decides on it.

A **point** is what held from its time until the next point: the sum of each way — by temperature
as a share of its start, by power in watts, with VT's power threshold, at which it starts the
boiler, and the watts under which it ends a call beside it — the call, who decided and each zone's
state. A sum under its start is never rounded up to it. Only what changed makes a point.

**How many points.** At most one a minute: the minute's last change stands, at its own time, and
one that turned back within the minute leaves none. Beside it every change of the call is kept at
its time, and so are the first point after a gap and the state the record's first change of the
call began from. Never more than ``MAX_POINTS``: the oldest go.

**How long.** ``WINDOW_S``, and the last point before it, which says what held at its start.
Before the first point nothing is known.

**A gap** is a time nobody watched: from the last observation to the next one after any stop, or
after a silence longer than ``GAP_S``. Nothing is claimed about it, whatever the point before it
says. A clock gone back drops what is later than now.

**What is not known** is None, and a zone "unknown", never a zero. A point names only the zones
whose state is known; every other zone is unknown at that time.

Stored (``to_data``), each point is one short JSON text, since Home Assistant writes its files
with one value a line. It names only the zones that changed, by their index in one list of zones.
Damaged data gives what is usable (``from_data``): a stretch with an unreadable point in it is a
gap, and after it a zone is unknown until a later point names it. Nothing here raises on wrong
values.
"""

from __future__ import annotations

import json
import math
from collections.abc import Iterable, Iterator, Mapping, Sized
from dataclasses import dataclass, replace
from enum import StrEnum
from typing import Any, Final, TypeGuard

from .answer import ANSWER_MAX_AGE_S

WINDOW_S: Final = 86400
"""How far back the record goes, seconds."""
MINUTE_S: Final = 60.0
GAP_S: Final = ANSWER_MAX_AGE_S
"""A silence longer than this is a gap: by then the plugin's answer is no longer given either."""
_MET: Final = 1e-6
"""A start is met from this share below it, as the house takes it."""
MAX_POINTS: Final = 3000
MAX_GAPS: Final = 300
MAX_ZONES: Final = 1000
"""How many zones of a stored list are read: far above any house, against a damaged file."""


class DecidedBy(StrEnum):
    """Who decided whether the boiler heats."""

    PLUGIN = "plugin"
    VT = "vt"
    """VT's own thresholds: the plugin was not asked, or gave no answer."""


class ZoneMark(StrEnum):
    """A zone's state in the chart."""

    NONE = "none"
    """Known, and asks for nothing."""
    FULL = "full"
    """Asks, and counts: it fills a part of its way's sum or is in the call."""
    FULL_UNCOUNTED = "full_uncounted"
    """Asks, and does not count now."""
    UNKNOWN = "unknown"


_DECIDERS: Final = (DecidedBy.VT, DecidedBy.PLUGIN)
"""The stored codes are the places here: append only."""
_MARKS: Final = (
    ZoneMark.NONE,
    ZoneMark.FULL,
    ZoneMark.FULL_UNCOUNTED,
    ZoneMark.UNKNOWN,
)
"""The stored codes are the places here: append only."""

type Gap = tuple[float, float]


@dataclass(frozen=True, slots=True)
class HistoryPoint:
    """What held from ``at`` on."""

    at: float
    """UTC seconds."""
    shortage: float | None
    """The sum by temperature, 1 at the start and maybe more; None: no such zone, or not known."""
    asked_w: int | None
    """The watts the zones by power ask for; None: no such zone, or not known."""
    threshold_w: int | None
    """VT's power threshold in watts; None: off, or not known."""
    call: bool | None
    """What VT gets when it asks: heat, no heat, or None for no answer."""
    decided_by: DecidedBy
    zones: tuple[tuple[str, ZoneMark], ...]
    """(zone id, state). In a ``History``: only the known ones, by id."""
    end_w: int | None = None
    """The watts under which the sum by power ends a call, by the setting then: the threshold less
    the hysteresis, 0 for only at nothing; None: no threshold, or not known."""


@dataclass(frozen=True, slots=True)
class History:
    """The record. Made by ``observe`` and ``from_data`` only."""

    points: tuple[HistoryPoint, ...] = ()
    """Oldest first."""
    gaps: tuple[Gap, ...] = ()
    """(from, to), oldest first, none overlapping."""
    zones: tuple[tuple[str, str], ...] = ()
    """(zone id, title) of every zone a point names or the last observation held, by title."""
    last_seen: float | None = None
    """The last observation."""


def _finite(value: object) -> float | None:
    """The value as a finite number; None for anything else (an int too large for a float too)."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    try:
        number = float(value)
    except OverflowError:
        return None
    return number if math.isfinite(number) else None


def _amount(value: object) -> float | None:
    """A finite number ≥ 0; None for anything else."""
    number = _finite(value)
    return None if number is None or number < 0.0 else number


def _rounded(value: float, digits: int, start: float | None) -> float:
    """The value rounded; one under ``start`` stays under it."""
    number = round(value, digits)
    if start is None or value >= start * (1.0 - _MET):
        return number
    return min(number, round(start, digits) - 10.0**-digits)


def _marks(zones: object) -> dict[str, ZoneMark]:
    """The state of each zone given. A wrong pair is left out; a wrong state, or two different
    ones for the same zone, is unknown."""
    marks: dict[str, ZoneMark] = {}
    if not isinstance(zones, list | tuple):
        return marks
    for pair in zones:
        if not isinstance(pair, list | tuple) or len(pair) != 2 or not isinstance(pair[0], str):
            continue
        uid, value = pair
        mark = ZoneMark(value) if value in _MARKS else ZoneMark.UNKNOWN
        marks[uid] = mark if marks.get(uid, mark) is mark else ZoneMark.UNKNOWN
    return marks


def _known(marks: Mapping[str, ZoneMark]) -> tuple[tuple[str, ZoneMark], ...]:
    """The zones whose state is known, by id."""
    return tuple(sorted((uid, mark) for uid, mark in marks.items() if mark is not ZoneMark.UNKNOWN))


def _clean(point: HistoryPoint, marks: Mapping[str, ZoneMark]) -> HistoryPoint | None:
    """The point with every wrong value left out, its zones those of ``marks``; None without a
    usable time."""
    at = _finite(point.at)
    if at is None or at < 0.0:
        return None
    shortage, asked, threshold = map(_amount, (point.shortage, point.asked_w, point.threshold_w))
    start, end = round(threshold or 0.0) or None, _amount(point.end_w)
    return HistoryPoint(
        at=at,
        shortage=None if shortage is None else _rounded(shortage, 4, 1.0),
        asked_w=None if asked is None else max(int(_rounded(asked, 0, threshold or None)), 0),
        threshold_w=start,
        call=point.call if point.call is True or point.call is False else None,
        decided_by=DecidedBy.PLUGIN if point.decided_by == DecidedBy.PLUGIN else DecidedBy.VT,
        zones=_known(marks),
        end_w=None if start is None or end is None or end > start else round(end),
    )


def _same(one: HistoryPoint, other: HistoryPoint) -> bool:
    """Whether two points say the same, whatever their times."""
    return replace(one, at=other.at) == other


def _until(history: History, now: float) -> History:
    """The record without what is later than ``now``: the clock went back."""
    seen = history.last_seen
    # the last observation is never earlier than a point or a gap's end
    if seen is None or seen <= now:
        return history
    return replace(
        history,
        points=tuple(point for point in history.points if point.at <= now),
        gaps=tuple((start, min(end, now)) for start, end in history.gaps if start < now),
        last_seen=now,
    )


def _trimmed(
    points: tuple[HistoryPoint, ...], gaps: tuple[Gap, ...], now: float
) -> tuple[tuple[HistoryPoint, ...], tuple[Gap, ...]]:
    """The points and gaps of the last ``WINDOW_S``, with the last point before unless a gap
    follows it into the window; and no more than the caps."""
    start = now - WINDOW_S
    first = max((index for index, point in enumerate(points) if point.at <= start), default=0)
    points = points[first:][-MAX_POINTS:]
    gaps = tuple(gap for gap in gaps if gap[1] > start)
    # Known from here on: a gap over the window's start, or one the cap drops, hides what is before.
    since = gaps[-MAX_GAPS - 1][1] if len(gaps) > MAX_GAPS else 0.0
    gaps = gaps[-MAX_GAPS:]
    if gaps and gaps[0][0] <= start:
        since = max(since, gaps[0][1])
    return tuple(point for point in points if point.at >= since), gaps


def _named(points: Iterable[HistoryPoint]) -> set[str]:
    """The zones the points name."""
    return {uid for point in points for uid, _mark in point.zones}


def _titled(uids: Iterable[str], titles: Mapping[str, str]) -> tuple[tuple[str, str], ...]:
    """The zones by title; one without a title by its id."""
    named = ((uid, titles.get(uid) or uid) for uid in uids)
    return tuple(sorted(named, key=lambda zone: (zone[1].casefold(), zone[0])))


def _with_change(
    points: tuple[HistoryPoint, ...], gaps: tuple[Gap, ...], point: HistoryPoint
) -> tuple[HistoryPoint, ...]:
    """The points with a change that is not the call's: it takes the place of the minute's own
    point, if there is one, and makes none where it only turns that one back."""
    minute = point.at // MINUTE_S
    ends = {end for _start, end in gaps}
    for index in range(len(points) - 1, -1, -1):
        old = points[index]
        if old.at // MINUTE_S != minute:
            break
        if old.at in ends or (index > 0 and points[index - 1].call is not old.call):
            continue  # the first after a gap, or a change of the call: kept
        if index == 0 and len(points) > 1 and points[1].call is not old.call:
            break  # the record's first point, alone in saying what the call changed from: kept
        points = points[:index] + points[index + 1 :]
        break
    if points and _same(points[-1], point):
        return points
    return (*points, point)


def observe(
    history: History, point: HistoryPoint, now: object, titles: Mapping[str, str] | None = None
) -> History:
    """The record after the house was seen as ``point`` at ``now`` (UTC seconds); ``titles``: the
    zones' names by id. Wrong values are left out; without a usable time, or with one later than
    ``now`` or earlier than the record's end, the whole point is, and the record stays as it was."""
    clock = _finite(now)
    marks = _marks(point.zones)
    clean = _clean(point, marks)
    if clock is None or clean is None or clean.at > clock:
        return history
    kept = _until(history, clock)
    points, gaps, seen = kept.points, kept.gaps, kept.last_seen
    if (points and clean.at < points[-1].at) or (gaps and clean.at < gaps[-1][1]):
        return history

    resumed = bool(gaps) and (not points or gaps[-1][1] > points[-1].at)
    if resumed:  # nothing was seen since the gap was noted: it lasts until now
        gaps = (*gaps[:-1], (gaps[-1][0], clean.at))
    elif seen is not None and clock - seen > GAP_S and clean.at > seen:
        gaps = (*gaps, (seen, clean.at))
        resumed = True

    if resumed or not points or points[-1].call is not clean.call:
        points = (*points, clean)
    elif not _same(points[-1], clean):
        points = _with_change(points, gaps, clean)
    points, gaps = _trimmed(points, gaps, clock)

    names = dict(kept.zones)
    for uid, title in (titles or {}).items():
        if uid in marks and isinstance(title, str) and title.strip():
            names[uid] = title
    uids = set(marks)
    if not names.keys() <= uids:  # a zone gone from the house stays while a point names it
        uids |= _named(points)
    return History(points, gaps, _titled(uids, names), clock)


def _changes(history: History) -> Iterator[tuple[HistoryPoint, list[tuple[int, ZoneMark]]]]:
    """Each point with the zones that changed since the one before, by their index in
    ``history.zones``; the first names every zone."""
    before: dict[str, ZoneMark] | None = None
    for point in history.points:
        marks = dict(point.zones)
        changed = [
            (index, marks.get(uid, ZoneMark.UNKNOWN))
            for index, (uid, _title) in enumerate(history.zones)
            if before is None or marks.get(uid) is not before.get(uid)
        ]
        before = marks
        yield point, changed


def to_data(history: History) -> dict[str, Any]:
    """What the store keeps, times in whole seconds:
    ``{last_seen, zones: [[id, title]], points: [text], gaps: [[from, to]]}``, each text the JSON
    of ``[t, shortage, asked_w, threshold_w, call, decider, [index, state, index, state, …],
    end_w]`` with the codes of ``_DECIDERS`` and ``_MARKS``."""
    points = [
        json.dumps(
            [
                math.floor(point.at),
                point.shortage,
                point.asked_w,
                point.threshold_w,
                point.call,
                _DECIDERS.index(point.decided_by),
                [code for index, mark in changed for code in (index, _MARKS.index(mark))],
                point.end_w,
            ],
            separators=(",", ":"),
        )
        for point, changed in _changes(history)
    ]
    return {
        "last_seen": None if history.last_seen is None else math.floor(history.last_seen),
        "zones": [[uid, title] for uid, title in history.zones],
        "points": points,
        "gaps": [[math.floor(start), math.floor(end)] for start, end in history.gaps],
    }


def _list(value: object) -> list[Any]:
    """The value where it is a list, else an empty one."""
    return value if isinstance(value, list) else []


def _stored_zones(value: object) -> list[tuple[str, str] | None]:
    """The stored zones at their places; None at the place of a wrong one."""
    zones: list[tuple[str, str] | None] = []
    for item in _list(value)[:MAX_ZONES]:
        if isinstance(item, list) and len(item) == 2 and isinstance(item[0], str):
            zones.append((item[0], item[1] if isinstance(item[1], str) else ""))
        else:
            zones.append(None)
    return zones


def _is_place(index: object, places: Sized) -> TypeGuard[int]:
    """Whether ``index`` is a place in ``places``: a whole number, not a bool, within it."""
    return isinstance(index, int) and not isinstance(index, bool) and 0 <= index < len(places)


def _stored_point(
    text: object, zones: list[tuple[str, str] | None], marks: Mapping[str, ZoneMark]
) -> tuple[HistoryPoint, dict[str, ZoneMark]] | None:
    """A stored point and every zone's state from it on, ``marks`` before it; None when it is
    damaged. A code that cannot be read damages the whole point: which zone changed, or to what,
    is then not known. A zone whose own entry in the list is wrong is only left out."""
    if not isinstance(text, str):
        return None
    try:
        row = json.loads(text)
    except ValueError, RecursionError:
        return None
    if not isinstance(row, list) or len(row) not in (7, 8):
        return None
    at, shortage, asked_w, threshold_w, call, decider, codes, *rest = row
    end_w = rest[0] if rest else None  # a row of before the end was recorded has none
    if not _is_place(decider, _DECIDERS) or not isinstance(codes, list) or len(codes) % 2:
        return None
    if call is not None and not isinstance(call, bool):
        return None  # not a row of this record: an earlier one had another value in this place
    after = dict(marks)
    for index, code in zip(codes[::2], codes[1::2], strict=True):
        if not zones:
            break  # the list itself is lost: no zone is known, the sums and the call still are
        if not _is_place(index, zones) or not _is_place(code, _MARKS):
            return None
        zone = zones[index]
        if zone is not None:
            after[zone[0]] = _MARKS[code]
    # every other value of the row is checked there
    point = _clean(
        HistoryPoint(at, shortage, asked_w, threshold_w, call, _DECIDERS[decider], (), end_w), after
    )
    return None if point is None else (point, after)


def _merged(gaps: Iterable[Gap]) -> tuple[Gap, ...]:
    """The gaps in order, those that overlap made one, those of no length left out."""
    merged: list[Gap] = []
    for start, end in sorted(gaps):
        if end <= start:
            continue
        if merged and start < merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    return tuple(merged)


def from_data(data: object, now: object) -> History:
    """The record from what the store kept, whatever that is, as of ``now`` (UTC seconds): the
    time since the last observation is a gap. Where that time is not known, or is later than
    ``now``, the gap begins at the last usable point. Without a usable point: an empty record."""
    clock = _finite(now)
    if clock is None or not isinstance(data, Mapping):
        return History()
    zones = _stored_zones(data.get("zones"))
    points: list[HistoryPoint] = []
    gaps: list[Gap] = []
    marks: dict[str, ZoneMark] = {}
    damaged = False
    for text in _list(data.get("points"))[-MAX_POINTS:]:
        found = _stored_point(text, zones, marks)
        if found is None or found[0].at > clock or (points and found[0].at < points[-1].at):
            damaged, marks = True, {}
            continue
        point, marks = found
        if damaged and points:
            gaps.append((points[-1].at, point.at))
        damaged = False
        points.append(point)
    if not points:
        return History()

    last = points[-1].at
    seen = _finite(data.get("last_seen"))
    if damaged or seen is None or not last <= seen <= clock:
        seen = last
    gaps.append((seen, clock))
    for item in _list(data.get("gaps"))[-MAX_GAPS:]:
        if isinstance(item, list) and len(item) == 2:
            start, end = _finite(item[0]), _finite(item[1])
            if start is not None and end is not None:
                gaps.append((start, min(end, clock)))
    kept, holes = _trimmed(tuple(points), _merged(gaps), clock)
    titles = {zone[0]: zone[1] for zone in zones if zone is not None and zone[1].strip()}
    return History(kept, holes, _titled(_named(kept), titles), clock)


def answer_of(history: History, now: float) -> dict[str, Any]:
    """The record as the dashboard's command sends it at ``now``, times in whole UTC seconds:
    ``{from, to, zones: [{id, title}], points: [[t, shortage, asked_w, threshold_w, call,
    decided_by, [[zone_index, state]], end_w]], gaps: [[from, to]]}``."""
    kept = _until(history, now)
    gaps = kept.gaps
    if kept.last_seen is not None and now - kept.last_seen > GAP_S:
        gaps = _merged((*gaps, (kept.last_seen, now)))
    points, gaps = _trimmed(kept.points, gaps, now)
    end = math.floor(now)
    start = end - WINDOW_S
    spans = [[max(start, math.floor(first)), math.floor(last)] for first, last in gaps]
    return {
        "from": start,
        "to": end,
        "zones": [{"id": uid, "title": title} for uid, title in kept.zones],
        "points": [
            [
                math.floor(point.at),
                point.shortage,
                point.asked_w,
                point.threshold_w,
                point.call,
                point.decided_by.value,
                [[index, mark.value] for index, mark in changed],
                point.end_w,
            ]
            for point, changed in _changes(replace(kept, points=points))
        ],
        "gaps": [span for span in spans if span[0] < span[1]],
    }
