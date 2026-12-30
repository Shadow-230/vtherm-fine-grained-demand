"""The 24-hour record behind the dashboard's chart: ``core/history.py``, pure, nothing raises.

Written from the rule, not from the code. The record keeps only what
changed, at most one point a minute (the minute's last state) plus every change of the call, 24
hours and the last point before them, 3,000 points at most. A point holds until the next. A gap (a
time nobody watched) is never drawn as zero and is never claimed to be anything; a value that is
not known is None, a zone that is not known is "unknown", never a zero. The answer's shape is
``{from, to, zones, points: [[t, shortage, asked_w, threshold_w, call, decided_by, [[zone index,
state]], end_w]], gaps}``: ``shortage`` is the sum of the zones by temperature (1.0 is the start),
``asked_w`` what the zones by power ask for, ``threshold_w`` VT's power threshold and ``end_w`` the
watts under which they end a call, in whole watts.

The tests read the record the way the chart does: through ``answer_of`` (and ``to_data`` /
``from_data`` for the store), carrying each zone's state forward from the points that name it.
Negative tests: wrong values in a point (NaN, infinity, text, bool, negative), a clock that is
wrong or runs backwards, zones given wrongly, a damaged, empty, huge or future store, a gap of
zero length.
"""

from __future__ import annotations

import json
import math
import time
from dataclasses import replace
from itertools import pairwise
from typing import Any, NamedTuple

import pytest

from custom_components.vtherm_zone_boiler_demand.core.history import (
    MAX_POINTS,
    WINDOW_S,
    DecidedBy,
    History,
    HistoryPoint,
    ZoneMark,
    answer_of,
    from_data,
    observe,
    to_data,
)

T0 = 1_800_000_000.0
ZONE_A = "zone-a"
ZONE_B = "zone-b"
TITLES = {ZONE_A: "Living room", ZONE_B: "Bedroom"}
DAY = float(WINDOW_S)

FULL = ZoneMark.FULL
NONE = ZoneMark.NONE
UNKNOWN = ZoneMark.UNKNOWN

# What is not a usable number: wrong type, NaN, infinity, a bool, a negative amount.
WRONG_NUMBERS: list[object] = [
    math.nan,
    math.inf,
    -math.inf,
    "1.5",
    "",
    True,
    False,
    -1.0,
    [],
    {},
    10**400,
]
# What is not a usable clock reading.
WRONG_CLOCKS: list[object] = [None, "x", "100", math.nan, math.inf, -math.inf, True, [], 10**400]


def point(
    at: float,
    shortage: float | None = 1.0,
    call: bool | None = True,
    zones: tuple[tuple[str, ZoneMark], ...] = ((ZONE_A, FULL),),
    *,
    asked_w: float | None = 800.0,
    threshold_w: float | None = 1500.0,
    end_w: float | None = 1450.0,
    decided_by: DecidedBy = DecidedBy.PLUGIN,
) -> HistoryPoint:
    return HistoryPoint(
        at=at,
        shortage=shortage,
        asked_w=asked_w,
        threshold_w=threshold_w,
        call=call,
        decided_by=decided_by,
        zones=zones,
        end_w=end_w,
    )


def seen(history: History, at: float, **changes: Any) -> History:
    """The house seen at ``at`` (its own clock)."""
    return observe(history, point(at, **changes), at, TITLES)


class Row(NamedTuple):
    t: int
    shortage: float | None
    asked_w: float | None
    threshold_w: float | None
    call: bool | None
    decided_by: str
    zones: dict[str, str]
    """Every zone's state at this point, the changes carried forward; before a zone's first
    mention it is unknown."""
    end_w: float | None


def decode(answer: dict[str, Any]) -> list[Row]:
    """What the chart draws: each point with every zone's state, carried forward."""
    ids = [zone["id"] for zone in answer["zones"]]
    state: dict[str, str] = {}
    rows: list[Row] = []
    for t, shortage, asked_w, threshold_w, call, decided_by, changes, end_w in answer["points"]:
        for index, mark in changes:
            assert 0 <= index < len(ids)
            state[ids[index]] = mark
        rows.append(
            Row(
                t,
                shortage,
                asked_w,
                threshold_w,
                call,
                decided_by,
                {z: state.get(z, "unknown") for z in ids},
                end_w,
            )
        )
    return rows


def ask(history: History, now: float) -> dict[str, Any]:
    answer = answer_of(history, now)
    json.dumps(answer, allow_nan=False)  # what goes on the wire is plain JSON
    return answer


def times(history: History, now: float | None = None) -> list[int]:
    assert history.last_seen is not None
    answer = ask(history, history.last_seen if now is None else now)
    return [row[0] for row in answer["points"]]


def run(steps: list[tuple[float, dict[str, Any]]], *, fill: bool = True) -> History:
    """The house seen at each time. With ``fill``, also in between, a minute apart as the plugin's
    loop does (the last state held), so that no silence between two steps is a gap."""
    history = History()
    for at, values in steps:
        if fill and history.last_seen is not None:
            last = history.points[-1]
            moment = history.last_seen + 60
            while moment < at:
                held = replace(last, at=moment)
                history = observe(history, held, moment, TITLES)
                moment += 60
        history = seen(history, at, **values)
    return history


# --- the constants and the shape ----------------------------------------------------------------


def test_the_window_and_the_cap_are_the_plans() -> None:
    assert WINDOW_S == 86400
    assert MAX_POINTS == 3000


def test_an_empty_record_answers_with_every_key_and_nothing_in_it() -> None:
    answer = ask(History(), T0)
    assert set(answer) == {"from", "to", "zones", "points", "gaps"}
    assert answer["to"] == int(T0)
    assert answer["from"] == int(T0) - WINDOW_S
    assert answer["zones"] == []
    assert answer["points"] == []
    assert answer["gaps"] == []


def test_a_point_is_t_the_sums_threshold_call_decider_zones_that_changed_and_end() -> None:
    history = seen(History(), T0, shortage=1.5, call=True)
    answer = ask(history, T0 + 10)
    assert answer["zones"] == [{"id": ZONE_A, "title": "Living room"}]
    assert answer["points"] == [[int(T0), 1.5, 800, 1500, True, "plugin", [[0, "full"]], 1450]]
    assert (answer["from"], answer["to"]) == (int(T0 + 10) - WINDOW_S, int(T0 + 10))


def test_a_point_names_only_the_zones_that_changed() -> None:
    both = ((ZONE_A, FULL), (ZONE_B, NONE))
    history = run(
        [
            (T0, {"zones": both}),
            (T0 + 120, {"zones": ((ZONE_A, NONE), (ZONE_B, NONE)), "shortage": 0.0, "call": False}),
        ]
    )
    answer = ask(history, T0 + 130)
    ids = [zone["id"] for zone in answer["zones"]]
    first, second = answer["points"]
    assert sorted(ids[i] for i, _ in first[6]) == [ZONE_A, ZONE_B]  # the first names every zone
    assert [(ids[i], mark) for i, mark in second[6]] == [(ZONE_A, "none")]
    assert [row.zones for row in decode(answer)] == [
        {ZONE_A: "full", ZONE_B: "none"},
        {ZONE_A: "none", ZONE_B: "none"},
    ]


def test_times_in_the_answer_are_whole_seconds() -> None:
    history = seen(History(), T0 + 0.75)
    answer = ask(history, T0 + 100.9)
    assert answer["points"][0][0] == int(T0)
    assert isinstance(answer["to"], int)
    assert isinstance(answer["from"], int)


def test_observing_never_changes_the_record_it_is_given() -> None:
    before = seen(History(), T0)
    snapshot = (before.points, before.gaps, before.zones, before.last_seen)
    after = seen(before, T0 + 300, shortage=2.0)
    assert after is not before
    assert (before.points, before.gaps, before.zones, before.last_seen) == snapshot


# --- recording on change only ---------------------------------------------------------------------


def test_the_same_state_seen_again_makes_no_new_point() -> None:
    history = History()
    for k in range(0, 600, 30):
        history = seen(history, T0 + k)
    assert times(history) == [int(T0)]
    assert history.last_seen == T0 + 570
    assert ask(history, T0 + 580)["gaps"] == []


def test_a_change_makes_a_point_and_the_point_before_holds_until_it() -> None:
    history = run(
        [
            (T0, {"shortage": 1.0}),
            (T0 + 120, {"shortage": 2.0}),
            (T0 + 240, {"shortage": 0.5, "call": False}),
        ]
    )
    rows = decode(ask(history, T0 + 250))
    assert [(row.t, row.shortage, row.call) for row in rows] == [
        (int(T0), 1.0, True),
        (int(T0 + 120), 2.0, True),
        (int(T0 + 240), 0.5, False),
    ]


@pytest.mark.parametrize(
    "change",
    [
        {"shortage": 1.5},
        {"asked_w": 900.0},
        {"threshold_w": 1600.0},
        {"end_w": 1400.0},
        {"decided_by": DecidedBy.VT},
        {"zones": ((ZONE_A, ZoneMark.FULL_UNCOUNTED),)},
        {"zones": ((ZONE_A, FULL), (ZONE_B, ZoneMark.FULL_UNCOUNTED))},
        {"shortage": None},
        {"threshold_w": None},
        {"end_w": None},
    ],
    ids=lambda change: next(iter(change)),
)
def test_a_change_of_any_part_of_the_state_is_a_point(change: dict[str, Any]) -> None:
    history = run([(T0, {}), (T0 + 120, change)])
    assert times(history) == [int(T0), int(T0 + 120)]


def test_a_new_limit_is_recorded_as_it_was_then() -> None:
    """The threshold and the end as they were then: not today's for yesterday's point."""
    history = run(
        [
            (T0, {"asked_w": 700.0, "threshold_w": 1500.0, "end_w": 1450.0}),
            (T0 + 300, {"asked_w": 900.0, "threshold_w": 2000.0, "end_w": 1950.0}),
            (T0 + 600, {"asked_w": 900.0, "threshold_w": 2000.0, "end_w": 0.0}),
        ]
    )
    history = from_data(json.loads(json.dumps(to_data(history))), T0 + 610)
    rows = decode(ask(history, T0 + 610))
    said = [(row.asked_w, row.threshold_w, row.end_w) for row in rows]
    assert said == [(700, 1500, 1450), (900, 2000, 1950), (900, 2000, 0)]


def test_who_decided_is_recorded_as_it_was_then() -> None:
    history = run(
        [
            (T0, {"decided_by": DecidedBy.PLUGIN}),
            (T0 + 300, {"decided_by": DecidedBy.VT, "call": None, "shortage": None}),
            (T0 + 600, {"decided_by": DecidedBy.PLUGIN}),
        ]
    )
    rows = decode(ask(history, T0 + 610))
    assert [row.decided_by for row in rows] == ["plugin", "vt", "plugin"]


# --- at most one point a minute -------------------------------------------------------------------


def test_the_minutes_last_state_stands_and_makes_one_point() -> None:
    history = run(
        [
            (T0 + 600, {"shortage": 1.0}),
            (T0 + 660, {"shortage": 2.0}),
            (T0 + 670, {"shortage": 3.0}),
            (T0 + 690, {"shortage": 4.0}),
            (T0 + 710, {"shortage": 5.0}),
        ]
    )
    rows = decode(ask(history, T0 + 720))
    minutes = [row.t // 60 for row in rows]
    assert len(minutes) == len(set(minutes))  # not two in a minute
    assert rows[-1].shortage == 5.0  # the last state of the minute 660..719 stands
    assert 2.0 not in [row.shortage for row in rows]
    assert 3.0 not in [row.shortage for row in rows]


def test_a_state_that_turned_back_within_the_minute_leaves_no_point() -> None:
    history = run(
        [
            (T0, {"shortage": 1.0}),
            (T0 + 70, {"shortage": 2.0}),
            (T0 + 80, {"shortage": 1.0}),
        ]
    )
    rows = decode(ask(history, T0 + 90))
    assert [(row.t, row.shortage) for row in rows] == [(int(T0), 1.0)]


def test_every_change_of_the_call_is_kept_even_within_a_minute() -> None:
    history = run(
        [
            (T0, {"call": True}),
            (T0 + 300, {"call": False}),
            (T0 + 310, {"call": True}),
            (T0 + 320, {"call": False}),
            (T0 + 330, {"call": True}),
        ]
    )
    rows = decode(ask(history, T0 + 340))
    assert [(row.t, row.call) for row in rows] == [
        (int(T0), True),
        (int(T0 + 300), False),
        (int(T0 + 310), True),
        (int(T0 + 320), False),
        (int(T0 + 330), True),
    ]


def test_a_change_after_a_change_of_the_call_in_its_minute_does_not_lose_the_call() -> None:
    """The call went to false, then the sum changed within the same minute: the call's own
    change stays, and what the call was before it is not lost either."""
    history = run(
        [
            (T0, {"call": True, "shortage": 2.0}),
            (T0 + 300, {"call": True, "shortage": 3.0}),
            (T0 + 320, {"call": False, "shortage": 0.5}),
            (T0 + 330, {"call": False, "shortage": 0.25}),
        ]
    )
    rows = decode(ask(history, T0 + 340))
    calls = [row.call for row in rows]
    assert calls[0] is True
    assert False in calls
    # the call only ever went true then false: nothing else was recorded
    assert [call for n, call in enumerate(calls) if n == 0 or call is not calls[n - 1]] == [
        True,
        False,
    ]
    assert rows[-1].shortage == 0.25


def test_the_first_state_ever_seen_keeps_its_call_when_the_call_changes_in_its_minute() -> None:
    history = run(
        [
            (T0, {"call": True, "shortage": 2.0}),
            (T0 + 20, {"call": False, "shortage": 0.5}),
            (T0 + 30, {"call": False, "shortage": 0.25}),
        ]
    )
    rows = decode(ask(history, T0 + 40))
    assert rows[0].call is True  # the call held from T0 to T0 + 20


def test_ten_relay_zones_switching_twice_a_minute_for_a_day_stay_within_the_size() -> None:
    """The worst case: one point a minute, 1,440 points a day, about 150 kB."""
    ids = [f"zone-{n}" for n in range(10)]
    titles = {uid: f"Zone {n}" for n, uid in enumerate(ids)}
    history = History()
    end = T0 + DAY + 3600
    now = T0
    flip = False
    while now <= end:
        mark = FULL if flip else NONE
        history = observe(history, point(now, zones=tuple((uid, mark) for uid in ids)), now, titles)
        flip = not flip
        now += 30
    answer = ask(history, end)
    minutes = [row[0] // 60 for row in answer["points"]]
    assert len(minutes) == len(set(minutes))  # not two in a minute: the call never changed
    assert len(answer["points"]) <= WINDOW_S // 60 + 1
    size = len(json.dumps(to_data(history), separators=(",", ":")))
    assert size < 250_000
    assert len(answer["zones"]) == 10


def test_an_ordinary_day_stays_small() -> None:
    """Ten zones, about 300 changes: about 15 kB."""
    ids = [f"zone-{n}" for n in range(10)]
    history = History()
    for n in range(300):
        at = T0 + n * 280
        marks = tuple((uid, FULL if (n + i) % 3 == 0 else NONE) for i, uid in enumerate(ids))
        history = observe(history, point(at, shortage=float(n % 7), zones=marks), at)
    assert len(history.points) <= 300
    assert len(json.dumps(to_data(history), separators=(",", ":"))) < 60_000


def test_the_oldest_points_go_when_the_cap_is_reached() -> None:
    """Changes of the call are not thinned: 4,000 of them in under a day hit the cap."""
    history = History()
    step = 20.0
    count = 4000
    for n in range(count):
        at = T0 + n * step
        history = observe(history, point(at, call=n % 2 == 0, shortage=float(n % 5)), at)
    now = T0 + (count - 1) * step
    answer = ask(history, now)
    assert len(answer["points"]) <= MAX_POINTS
    assert len(history.points) <= MAX_POINTS
    assert answer["points"][-1][0] == int(now)  # the newest stands
    assert answer["points"][0][0] > int(T0)  # the oldest went


# --- the 24-hour window ---------------------------------------------------------------------------


def test_what_is_older_than_a_day_goes_but_the_last_point_before_the_window_stays() -> None:
    history = run(
        [
            (T0, {"shortage": 1.0}),
            (T0 + 1000, {"shortage": 2.0}),
            (T0 + 2000, {"shortage": 3.0}),
        ]
    )
    now = T0 + DAY + 1500  # the window starts at T0 + 1500, between the second and the third
    history = observe(history, point(now, shortage=4.0), now)
    rows = decode(ask(history, now))
    assert [row.shortage for row in rows] == [2.0, 3.0, 4.0]
    assert rows[0].t < int(now) - WINDOW_S  # the point before says what held at the start


def test_a_point_inside_the_window_is_never_dropped() -> None:
    history = run([(T0, {"shortage": 1.0}), (T0 + 600, {"shortage": 2.0})])
    now = T0 + DAY - 10
    history = observe(history, point(now, shortage=3.0), now)
    assert [row.shortage for row in decode(ask(history, now))] == [1.0, 2.0, 3.0]


def test_the_answer_leaves_out_what_the_window_has_left_since_the_last_observation() -> None:
    """Nobody observes for a day and a half (the plugin was not running): the answer is asked
    later than the record was written."""
    history = run([(T0, {"shortage": 1.0}), (T0 + 600, {"shortage": 2.0})])
    now = T0 + 3 * DAY
    answer = ask(history, now)
    assert answer["points"] == []  # nothing is known of this window
    assert answer["gaps"] == [[int(now) - WINDOW_S, int(now)]]


# --- the clock: backwards, wrong ---------------------------------------------------------------


def test_a_clock_gone_back_drops_what_is_later_than_it() -> None:
    history = run(
        [
            (T0, {"shortage": 1.0}),
            (T0 + 600, {"shortage": 2.0}),
            (T0 + 1200, {"shortage": 3.0}),
        ]
    )
    later = observe(history, point(T0 + 700, shortage=9.0), T0 + 700, TITLES)
    rows = decode(ask(later, T0 + 710))
    assert [(row.t, row.shortage) for row in rows] == [
        (int(T0), 1.0),
        (int(T0 + 600), 2.0),
        (int(T0 + 700), 9.0),
    ]
    assert later.last_seen == T0 + 700
    assert all(point_.at <= T0 + 700 for point_ in later.points)


def test_a_clock_gone_back_leaves_no_gap_or_point_in_the_future() -> None:
    history = run([(T0, {}), (T0 + 600, {"shortage": 2.0})])
    history = observe(history, point(T0 + 5000, shortage=3.0), T0 + 5000)  # a gap before it
    assert ask(history, T0 + 5000)["gaps"] != []
    back = observe(history, point(T0 + 300, shortage=7.0), T0 + 300)
    answer = ask(back, T0 + 310)
    assert all(row[0] <= int(T0 + 300) for row in answer["points"])
    assert all(end <= int(T0 + 310) for _start, end in answer["gaps"])


def test_a_point_from_the_future_of_its_own_clock_is_left_out() -> None:
    before = seen(History(), T0)
    after = observe(before, point(T0 + 500), T0 + 100)
    assert after.points == before.points
    assert after.last_seen == before.last_seen


def test_a_point_older_than_the_end_of_the_record_is_left_out() -> None:
    before = run([(T0, {}), (T0 + 600, {"shortage": 2.0})])
    after = observe(before, point(T0 + 300, shortage=8.0), T0 + 700)
    assert after.points == before.points


@pytest.mark.parametrize("clock", WRONG_CLOCKS, ids=repr)
def test_a_clock_that_fails_changes_nothing(clock: object) -> None:
    before = seen(History(), T0)
    after = observe(before, point(T0 + 120, shortage=5.0), clock, TITLES)
    assert after.points == before.points
    assert after.gaps == before.gaps
    assert after.last_seen == before.last_seen


@pytest.mark.parametrize("at", [math.nan, math.inf, -math.inf, -5.0, "x", None, True, 10**400])
def test_a_point_without_a_usable_time_is_left_out(at: Any) -> None:
    before = seen(History(), T0)
    after = observe(before, point(at), T0 + 120, TITLES)
    assert after.points == before.points


def test_a_failing_clock_on_an_empty_record_leaves_it_empty() -> None:
    assert observe(History(), point(T0), math.nan) == History()
    assert ask(observe(History(), point(T0), None), T0)["points"] == []


# --- wrong values in a point ----------------------------------------------------------------------


@pytest.mark.parametrize("wrong", WRONG_NUMBERS, ids=repr)
@pytest.mark.parametrize("field", ["shortage", "asked_w", "threshold_w", "end_w"])
def test_a_wrong_number_is_not_known_never_a_zero(field: str, wrong: Any) -> None:
    history = observe(History(), point(T0, **{field: wrong}), T0)
    assert len(history.points) == 1
    assert getattr(history.points[0], field) is None
    index = {"shortage": 1, "asked_w": 2, "threshold_w": 3, "end_w": 7}[field]
    assert ask(history, T0)["points"][0][index] is None


@pytest.mark.parametrize(
    ("field", "given", "kept"),
    [
        ("shortage", 0.123449, 0.1234),
        ("shortage", 0.999951, 0.9999),  # under the start it never reads as the start
        ("shortage", 1.0, 1.0),
        ("shortage", 0.0, 0.0),
        ("asked_w", 1234.4, 1234),
        ("asked_w", 1234.6, 1235),
        ("asked_w", 0.0, 0),
        ("threshold_w", 1499.7, 1500),
        ("threshold_w", 1e7, 10_000_000),
        ("end_w", 1449.7, 1450),
        ("end_w", 1500.0, 1500),  # no hysteresis: it ends where it starts
        ("end_w", 0.0, 0),  # only at nothing: a figure, not "not known"
    ],
)
def test_the_sum_is_kept_to_four_places_and_the_watts_whole(
    field: str, given: float, kept: float
) -> None:
    history = observe(History(), point(T0, **{field: given}), T0)
    assert getattr(history.points[0], field) == kept
    index = {"shortage": 1, "asked_w": 2, "threshold_w": 3, "end_w": 7}[field]
    assert ask(history, T0)["points"][0][index] == kept


@pytest.mark.parametrize("wrong", [None, "yes", "true", 1, 0, 1.0, [], math.nan])
def test_a_call_that_is_not_true_or_false_is_no_answer(wrong: Any) -> None:
    history = observe(History(), point(T0, call=wrong), T0)
    assert history.points[0].call is None
    assert ask(history, T0)["points"][0][4] is None


@pytest.mark.parametrize("wrong", [None, "other", "", 1, True, [], "PLUGIN "])
def test_a_decider_that_is_not_named_is_vt_where_the_plugin_cannot_judge(wrong: Any) -> None:
    history = observe(History(), point(T0, decided_by=wrong), T0)
    assert history.points[0].decided_by is DecidedBy.VT
    assert ask(history, T0)["points"][0][5] == "vt"


def test_the_decider_is_the_plugin_or_vt_nothing_else() -> None:
    history = run(
        [
            (T0, {"decided_by": DecidedBy.PLUGIN}),
            (T0 + 120, {"decided_by": DecidedBy.VT}),
        ]
    )
    assert {row[5] for row in ask(history, T0 + 130)["points"]} == {"plugin", "vt"}


def test_a_sum_that_is_not_known_stays_null_and_is_a_change_from_a_known_one() -> None:
    history = run([(T0, {"shortage": 0.0}), (T0 + 120, {"shortage": None, "call": None})])
    rows = decode(ask(history, T0 + 130))
    assert [row.shortage for row in rows] == [0.0, None]
    assert [row.call for row in rows] == [True, None]


def test_a_sum_of_zero_is_a_known_zero_and_not_null() -> None:
    history = seen(History(), T0, shortage=0.0)
    assert ask(history, T0)["points"][0][1] == 0.0
    assert ask(history, T0)["points"][0][1] is not None


def test_a_vt_decision_with_no_answer_of_the_plugin_is_drawn_so() -> None:
    history = seen(
        History(),
        T0,
        shortage=None,
        call=None,
        decided_by=DecidedBy.VT,
        zones=((ZONE_A, UNKNOWN), (ZONE_B, UNKNOWN)),
    )
    (row,) = decode(ask(history, T0))
    assert (row.shortage, row.call, row.decided_by) == (None, None, "vt")
    assert row.zones == {ZONE_A: "unknown", ZONE_B: "unknown"}


# --- zones --------------------------------------------------------------------------------------


def test_a_zone_that_is_not_known_is_unknown_never_none() -> None:
    history = seen(History(), T0, zones=((ZONE_A, UNKNOWN), (ZONE_B, NONE)))
    (row,) = decode(ask(history, T0))
    assert row.zones == {ZONE_A: "unknown", ZONE_B: "none"}


def test_every_state_of_a_zone_comes_back_as_it_went_in() -> None:
    for mark in ZoneMark:
        history = seen(History(), T0, zones=((ZONE_A, mark),))
        (row,) = decode(ask(history, T0))
        assert row.zones == {ZONE_A: mark.value}


def test_a_zone_added_later_is_unknown_before_its_first_point() -> None:
    history = run(
        [
            (T0, {"zones": ((ZONE_A, FULL),)}),
            (T0 + 300, {"zones": ((ZONE_A, FULL), (ZONE_B, FULL))}),
        ]
    )
    answer = ask(history, T0 + 310)
    assert sorted(zone["id"] for zone in answer["zones"]) == [ZONE_A, ZONE_B]
    rows = decode(answer)
    assert rows[0].zones == {ZONE_A: "full", ZONE_B: "unknown"}
    assert rows[1].zones == {ZONE_A: "full", ZONE_B: "full"}


def test_a_zone_removed_is_unknown_after_it_not_none_and_stays_listed_while_a_point_names_it() -> (
    None
):
    history = run(
        [
            (T0, {"zones": ((ZONE_A, FULL), (ZONE_B, FULL))}),
            (T0 + 300, {"zones": ((ZONE_A, FULL),)}),
        ]
    )
    answer = ask(history, T0 + 310)
    assert sorted(zone["id"] for zone in answer["zones"]) == [ZONE_A, ZONE_B]
    rows = decode(answer)
    assert rows[0].zones[ZONE_B] == "full"
    assert rows[1].zones[ZONE_B] == "unknown"


def test_a_zone_removed_leaves_the_list_once_no_point_in_the_window_names_it() -> None:
    history = run([(T0, {"zones": ((ZONE_A, FULL), (ZONE_B, FULL))})])
    now = T0 + DAY + 600
    history = observe(history, point(now, zones=((ZONE_A, FULL),)), now, TITLES)
    answer = ask(history, now)
    assert [zone["id"] for zone in answer["zones"]] == [ZONE_A]
    assert all(row.zones.keys() == {ZONE_A} for row in decode(answer))


def test_a_zone_renamed_has_its_new_title_at_all_its_points() -> None:
    history = seen(History(), T0)
    history = observe(history, point(T0 + 300, shortage=2.0), T0 + 300, {ZONE_A: "Study"})
    answer = ask(history, T0 + 310)
    assert answer["zones"] == [{"id": ZONE_A, "title": "Study"}]
    assert [row.zones for row in decode(answer)] == [{ZONE_A: "full"}, {ZONE_A: "full"}]


def test_two_zones_with_their_titles_swapped_keep_their_own_states() -> None:
    history = observe(
        History(),
        point(T0, zones=((ZONE_A, FULL), (ZONE_B, NONE))),
        T0,
        {ZONE_A: "Living room", ZONE_B: "Bedroom"},
    )
    history = observe(
        history,
        point(T0 + 300, zones=((ZONE_A, FULL), (ZONE_B, NONE)), shortage=2.0),
        T0 + 300,
        {ZONE_A: "Bedroom", ZONE_B: "Living room"},
    )
    answer = ask(history, T0 + 310)
    assert {zone["id"]: zone["title"] for zone in answer["zones"]} == {
        ZONE_A: "Bedroom",
        ZONE_B: "Living room",
    }
    assert decode(answer)[-1].zones == {ZONE_A: "full", ZONE_B: "none"}


def test_two_zones_with_the_same_title_stay_two_zones() -> None:
    history = observe(
        History(),
        point(T0, zones=((ZONE_A, FULL), (ZONE_B, NONE))),
        T0,
        {ZONE_A: "Room", ZONE_B: "Room"},
    )
    answer = ask(history, T0)
    assert sorted(zone["id"] for zone in answer["zones"]) == [ZONE_A, ZONE_B]
    assert decode(answer)[0].zones == {ZONE_A: "full", ZONE_B: "none"}


def test_a_zone_without_a_title_is_listed_by_its_id() -> None:
    history = observe(History(), point(T0), T0, {})
    assert ask(history, T0)["zones"] == [{"id": ZONE_A, "title": ZONE_A}]
    history = observe(History(), point(T0), T0, None)
    assert ask(history, T0)["zones"] == [{"id": ZONE_A, "title": ZONE_A}]


@pytest.mark.parametrize("title", [None, "", "   ", 5, [], math.nan, True])
def test_a_wrong_title_never_replaces_a_title_that_is_known(title: Any) -> None:
    history = observe(History(), point(T0), T0, {ZONE_A: "Study"})
    history = observe(history, point(T0 + 300, shortage=2.0), T0 + 300, {ZONE_A: title})
    assert ask(history, T0 + 310)["zones"] == [{"id": ZONE_A, "title": "Study"}]


def test_a_title_with_markup_is_kept_as_text() -> None:
    title = "<img src=x onerror=alert(1)>"
    history = observe(History(), point(T0), T0, {ZONE_A: title})
    assert ask(history, T0)["zones"] == [{"id": ZONE_A, "title": title}]


@pytest.mark.parametrize(
    "zones",
    [None, "ab", 5, {ZONE_A: FULL}, [("a",)], [(1, FULL)], [(None, FULL)], [("a", "b", "c")], [5]],
    ids=repr,
)
def test_zones_given_wrongly_are_left_out_and_nothing_raises(zones: Any) -> None:
    history = observe(History(), point(T0, zones=zones), T0)
    assert len(history.points) == 1
    assert history.points[0].zones == ()
    assert ask(history, T0)["zones"] == []


def test_a_zone_in_a_state_nobody_knows_is_unknown() -> None:
    history = observe(History(), point(T0, zones=((ZONE_A, "warm"), (ZONE_B, FULL))), T0)  # type: ignore[arg-type]
    (row,) = decode(ask(history, T0))
    assert row.zones == {ZONE_A: "unknown", ZONE_B: "full"}


def test_a_zone_given_twice_with_different_states_is_unknown() -> None:
    history = observe(
        History(), point(T0, zones=((ZONE_A, FULL), (ZONE_A, NONE), (ZONE_B, FULL))), T0
    )
    (row,) = decode(ask(history, T0))
    assert row.zones == {ZONE_A: "unknown", ZONE_B: "full"}


def test_a_zone_given_twice_with_the_same_state_is_that_state() -> None:
    history = observe(History(), point(T0, zones=((ZONE_A, FULL), (ZONE_A, FULL))), T0)
    (row,) = decode(ask(history, T0))
    assert row.zones == {ZONE_A: "full"}


# --- gaps ---------------------------------------------------------------------------------------


def test_a_silence_of_minutes_is_a_gap_and_the_first_point_after_it_is_kept() -> None:
    history = run([(T0, {}), (T0 + 900, {})], fill=False)  # the same state, 15 minutes apart
    answer = ask(history, T0 + 910)
    assert answer["gaps"] == [[int(T0), int(T0 + 900)]]
    assert [row[0] for row in answer["points"]] == [int(T0), int(T0 + 900)]


def test_a_pause_of_the_usual_tick_is_no_gap() -> None:
    history = run([(T0, {}), (T0 + 30, {}), (T0 + 90, {})])
    assert ask(history, T0 + 100)["gaps"] == []


def test_the_answer_shows_the_time_since_the_last_observation_as_a_gap() -> None:
    """The plugin is not running: nobody observes, the chart is asked."""
    history = seen(History(), T0)
    answer = ask(history, T0 + 3600)
    assert answer["gaps"] == [[int(T0), int(T0 + 3600)]]
    assert [row[0] for row in answer["points"]] == [int(T0)]  # what held until then


def test_the_answer_a_moment_after_the_last_observation_has_no_gap() -> None:
    history = seen(History(), T0)
    assert ask(history, T0 + 20)["gaps"] == []


def test_a_gap_is_never_a_zero() -> None:
    """What the point before a gap says does not become what was seen inside it: the chart draws
    the gap from the answer's ``gaps`` and every point is a real observation."""
    history = run([(T0, {"shortage": 3.0}), (T0 + 3600, {"shortage": 3.0})], fill=False)
    answer = ask(history, T0 + 3610)
    assert answer["gaps"] == [[int(T0), int(T0 + 3600)]]
    assert all(row[1] == 3.0 for row in answer["points"])
    assert all(row[1] != 0 for row in answer["points"])
    assert [row[0] for row in answer["points"]] == [int(T0), int(T0 + 3600)]


def test_a_gap_of_no_length_is_not_in_the_answer() -> None:
    history = seen(History(), T0)
    restored = from_data(to_data(history), T0)  # restarted at the very second it was seen
    assert ask(restored, T0)["gaps"] == []


def test_gaps_are_in_order_and_do_not_overlap() -> None:
    history = History()
    for at in (T0, T0 + 900, T0 + 1800, T0 + 3600):
        history = seen(history, at)
    gaps = ask(history, T0 + 3610)["gaps"]
    assert gaps == [
        [int(T0), int(T0 + 900)],
        [int(T0 + 900), int(T0 + 1800)],
        [int(T0 + 1800), int(T0 + 3600)],
    ]
    assert all(a[1] <= b[0] for a, b in pairwise(gaps))


def test_a_gap_over_the_start_of_the_window_begins_at_the_start() -> None:
    history = run([(T0, {}), (T0 + 3600, {})], fill=False)  # a gap of an hour
    now = T0 + DAY + 1800  # the window starts in the middle of it
    answer = ask(history, now)
    assert answer["gaps"][0][0] == answer["from"]
    assert answer["gaps"][0][1] == int(T0 + 3600)


# --- the store: stop and restart, damage --------------------------------------------------------


def stored_house() -> History:
    """Five minutes of changes, a restart's worth of zones."""
    waiting = ((ZONE_A, ZoneMark.FULL_UNCOUNTED), (ZONE_B, NONE))
    both = ((ZONE_A, FULL), (ZONE_B, ZoneMark.FULL_UNCOUNTED))
    return run(
        [
            (T0, {"shortage": 0.0, "call": False, "zones": ((ZONE_A, NONE), (ZONE_B, NONE))}),
            (T0 + 300, {"shortage": 1.0, "call": False, "zones": waiting}),
            (T0 + 600, {"shortage": 1.5, "call": True, "zones": ((ZONE_A, FULL), (ZONE_B, NONE))}),
            (T0 + 900, {"shortage": 2.5, "call": True, "zones": both}),
            (
                T0 + 1200,
                {"shortage": 0.0, "call": False, "zones": ((ZONE_A, NONE), (ZONE_B, NONE))},
            ),
        ]
    )


def through_the_file(history: History, now: float) -> History:
    """Written as Home Assistant's store writes and read back by the next start."""
    data = json.loads(json.dumps(to_data(history), allow_nan=False))
    return from_data(data, now)


def test_what_is_stored_is_plain_json() -> None:
    data = to_data(stored_house())
    assert json.loads(json.dumps(data, allow_nan=False)) == data
    assert set(data) >= {"last_seen", "zones", "points", "gaps"}


def test_a_stored_record_comes_back_as_it_was() -> None:
    history = stored_house()
    now = float(history.last_seen or 0)
    back = through_the_file(history, now)
    assert ask(back, now) == ask(history, now)
    assert decode(ask(back, now)) == decode(ask(history, now))


def test_a_restart_after_a_stop_keeps_the_record_and_the_stop_is_a_gap() -> None:
    history = stored_house()
    stopped_at = float(history.last_seen or 0)
    back = through_the_file(history, stopped_at + 3600)
    answer = ask(back, stopped_at + 3600)
    assert [row.shortage for row in decode(answer)] == [0.0, 1.0, 1.5, 2.5, 0.0]
    assert answer["gaps"] == [[int(stopped_at), int(stopped_at + 3600)]]


def test_the_first_observation_after_a_restart_is_a_point_even_when_nothing_changed() -> None:
    history = stored_house()
    stopped_at = float(history.last_seen or 0)
    back = through_the_file(history, stopped_at + 3600)
    now = stopped_at + 3605
    back = observe(back, history_point_of(history, now), now, TITLES)
    answer = ask(back, now)
    assert answer["gaps"] == [[int(stopped_at), int(now)]]
    assert answer["points"][-1][0] == int(now)


def history_point_of(history: History, at: float) -> HistoryPoint:
    last = history.points[-1]
    return replace(last, at=at)


def test_a_crash_is_a_gap_from_the_last_write() -> None:
    """Without a clean stop the file holds the last write; what happened after it is not there:
    the gap begins at what the file knows, not later."""
    history = stored_house()
    written = to_data(history)
    later = float(history.last_seen or 0) + 600  # ten minutes of life the file never saw
    back = from_data(json.loads(json.dumps(written)), later + 120)
    assert ask(back, later + 120)["gaps"] == [[int(history.last_seen or 0), int(later + 120)]]


def test_a_restored_record_goes_on_where_it_was() -> None:
    history = stored_house()
    now = float(history.last_seen or 0) + 3600
    back = through_the_file(history, now)
    back = observe(back, point(now + 30, shortage=5.0), now + 30, TITLES)
    assert [row.shortage for row in decode(ask(back, now + 40))][-1] == 5.0
    assert len(back.points) == len(history.points) + 1


@pytest.mark.parametrize(
    "data",
    [
        None,
        5,
        "x",
        [],
        {},
        {"points": None},
        {"points": 5},
        {"points": "abc"},
        {"points": {"a": 1}},
        {"points": [None, 5, "x", [], {}, "[]", "null", "[1,2]", "{}"]},
        {"points": ["not json", "[", "[[[[[[[[[[[[[[[[[[[["]},
        {"points": [json.dumps([T0, 1.0, 800, 1500, True, 9, []])]},
        {"last_seen": "x", "zones": "y", "points": "z", "gaps": "w"},
    ],
    ids=lambda data: json.dumps(data, default=repr)[:60],
)
def test_a_damaged_store_gives_an_empty_record_and_nothing_raises(data: Any) -> None:
    back = from_data(data, T0 + 100)
    assert back.points == ()
    answer = ask(back, T0 + 100)
    assert answer["points"] == []
    assert answer["gaps"] == []


@pytest.mark.parametrize(
    "zones", [7, "y", None, {}, [None], [5, 6], [["only-one"]], [[1, "t"]]], ids=repr
)
def test_a_damaged_list_of_zones_leaves_no_zone_state_claimed(zones: Any) -> None:
    history = stored_house()
    data = to_data(history)
    data["zones"] = zones
    now = float(history.last_seen or 0)
    answer = ask(from_data(data, now), now)
    assert answer["points"] != []  # the votes and the call are still readable
    assert all(row.zones.get(ZONE_A, "unknown") == "unknown" for row in decode(answer))
    assert all(zone["id"] != ZONE_A for zone in answer["zones"]) or answer["zones"] == []


def test_a_deeply_nested_point_text_is_damage_and_not_a_crash() -> None:
    text = "[" * 100_000
    assert from_data({"points": [text]}, T0).points == ()


@pytest.mark.parametrize("now", WRONG_CLOCKS, ids=repr)
def test_a_store_read_with_a_clock_that_fails_gives_an_empty_record(now: Any) -> None:
    assert from_data(to_data(stored_house()), now) == History()


def test_a_store_with_a_damaged_point_keeps_what_is_usable() -> None:
    history = stored_house()
    data = to_data(history)
    assert len(data["points"]) == 5
    data["points"][2] = "garbage"
    now = float(history.last_seen or 0)
    back = from_data(json.loads(json.dumps(data)), now)
    answer = ask(back, now)
    assert [row[0] for row in answer["points"]] == [
        int(T0),
        int(T0 + 300),
        int(T0 + 900),
        int(T0 + 1200),
    ]


def test_a_stretch_with_an_unreadable_point_is_a_gap_not_a_known_state() -> None:
    history = stored_house()
    data = to_data(history)
    data["points"][2] = "garbage"
    now = float(history.last_seen or 0)
    answer = ask(from_data(data, now), now)
    (start, end) = answer["gaps"][0]
    assert start <= int(T0 + 300)
    assert end >= int(T0 + 900)


def test_a_zone_after_an_unreadable_point_is_unknown_until_a_point_names_it() -> None:
    history = stored_house()
    data = to_data(history)
    data["points"][2] = "garbage"
    now = float(history.last_seen or 0)
    rows = decode(ask(from_data(data, now), now))
    by_time = {row.t: row for row in rows}
    assert by_time[int(T0 + 300)].zones[ZONE_A] == "full_uncounted"
    assert by_time[int(T0 + 900)].zones[ZONE_A] in {
        "full",
        "unknown",
    }  # never a state it did not have
    assert by_time[int(T0 + 900)].zones[ZONE_B] == "full_uncounted"


@pytest.mark.parametrize(
    "damage",
    [
        lambda row: row[:-2],  # a field short
        lambda row: [*row[:4], 0.5, *row[5:]],  # no call at the call's place
        lambda row: [*row, 1],  # a field too many
        lambda row: ["x", *row[1:]],  # no time
        lambda row: [None, *row[1:]],
        lambda row: [float("nan"), *row[1:]],
        lambda row: [-5, *row[1:]],
        lambda row: [*row[:5], 7, *row[6:]],  # a decider that is not on the list
        lambda row: [*row[:5], True, *row[6:]],
        lambda row: [*row[:5], "plugin", *row[6:]],
        lambda row: [*row[:6], "x"],  # zone codes that are not a list
        lambda row: [*row[:6], [0]],  # an odd number of codes
        lambda row: [*row[:6], [99, 1]],  # a zone that is not in the list
        lambda row: [*row[:6], [-1, 1]],
        lambda row: [*row[:6], [True, 1]],
        lambda row: [*row[:6], [0, 99]],  # a state that does not exist
    ],
    ids=range(16),
)
def test_every_kind_of_a_damaged_point_is_left_out_or_made_unknown_never_a_wrong_state(
    damage: Any,
) -> None:
    history = stored_house()
    data = to_data(history)
    row = json.loads(data["points"][1])
    data["points"][1] = json.dumps(damage(row), allow_nan=True)
    now = float(history.last_seen or 0)
    back = from_data(json.loads(json.dumps(data)), now)
    answer = ask(back, now)
    rows = decode(answer)
    assert len(rows) >= 4  # the other points are not lost
    assert all(r.zones.get(ZONE_A) != "none" for r in rows if r.t == int(T0 + 300))
    assert all(r.decided_by in {"plugin", "vt"} for r in rows)


def test_a_wrong_number_in_a_stored_point_is_not_known_never_a_zero() -> None:
    history = stored_house()
    data = to_data(history)
    row = json.loads(data["points"][1])
    row[1] = "lots"  # the sum by temperature
    row[2] = None  # the watts asked for
    row[3] = "big"  # the threshold
    data["points"][1] = json.dumps(row)
    now = float(history.last_seen or 0)
    rows = decode(ask(from_data(data, now), now))
    changed = next(r for r in rows if r.t == int(T0 + 300))
    assert (changed.shortage, changed.asked_w, changed.threshold_w) == (None, None, None)


def test_a_stored_point_from_the_future_is_dropped() -> None:
    history = stored_house()
    now = T0 + 700  # the file holds points up to T0 + 1200: the clock is behind
    answer = ask(from_data(to_data(history), now), now)
    assert all(row[0] <= int(now) for row in answer["points"])
    assert all(end <= int(now) for _start, end in answer["gaps"])
    assert [row[0] for row in answer["points"]] == [int(T0), int(T0 + 300), int(T0 + 600)]


def test_a_last_seen_in_the_future_or_wrong_does_not_make_a_gap_in_the_future() -> None:
    history = stored_house()
    now = float(history.last_seen or 0) + 600
    for wrong in (now + 5000, "x", None, math.nan, -1, True):
        data = to_data(history)
        data["last_seen"] = wrong
        answer = ask(from_data(data, now), now)
        assert all(end <= int(now) for _start, end in answer["gaps"])
        assert all(start < end for start, end in answer["gaps"])
        assert answer["points"][0][0] == int(T0)


def test_stored_points_out_of_order_are_not_trusted() -> None:
    history = stored_house()
    data = to_data(history)
    data["points"][1], data["points"][3] = data["points"][3], data["points"][1]
    now = float(history.last_seen or 0)
    answer = ask(from_data(data, now), now)
    stamps = [row[0] for row in answer["points"]]
    assert stamps == sorted(stamps)
    assert len(stamps) == len(set(stamps))


def test_a_huge_store_is_read_within_the_caps() -> None:
    history = stored_house()
    data = to_data(history)
    rows = []
    for n in range(20_000):
        rows.append(json.dumps([int(T0) + n * 3, 1.0, 800, 1500, n % 2 == 0, 1, []]))
    data["points"] = rows
    data["zones"] = [[f"zone-{n}", "title"] for n in range(100_000)]
    data["gaps"] = [[int(T0) + n * 3, int(T0) + n * 3 + 1] for n in range(20_000)]
    now = T0 + 20_000 * 3 + 10
    started = time.monotonic()
    back = from_data(data, now)
    assert time.monotonic() - started < 10
    answer = ask(back, now)
    assert len(answer["points"]) <= MAX_POINTS
    assert len(answer["gaps"]) <= 300 + 1
    assert len(answer["zones"]) <= 10


def test_a_store_older_than_a_day_gives_a_window_that_is_all_a_gap() -> None:
    history = stored_house()
    now = float(history.last_seen or 0) + 5 * DAY
    answer = ask(through_the_file(history, now), now)
    assert answer["points"] == []
    assert answer["gaps"] == [[answer["from"], answer["to"]]]


def test_a_store_written_without_points_is_an_empty_record_not_a_gap() -> None:
    data = to_data(History())
    back = from_data(data, T0)
    assert back.points == ()
    assert ask(back, T0)["gaps"] == []


# --- the stored row ------------------------------------------------------------------------------


def test_a_stored_row_is_the_time_the_sums_the_threshold_the_call_decider_codes_and_end() -> None:
    history = seen(History(), T0, shortage=0.5, asked_w=600.0, call=False)
    (row,) = [json.loads(text) for text in to_data(history)["points"]]
    assert row[:6] == [int(T0), 0.5, 600, 1500, False, 1]
    assert row[7:] == [1450]


def test_a_row_of_before_the_end_was_recorded_is_read_without_one() -> None:
    """The record of the version before goes on: only its end is not known."""
    history = run([(T0, {}), (T0 + 300, {"asked_w": 900.0, "call": False})])
    data = to_data(history)
    data["points"] = [json.dumps(json.loads(text)[:7]) for text in data["points"]]
    before, after = decode(ask(history, T0 + 310)), decode(ask(from_data(data, T0 + 310), T0 + 310))
    assert [row.end_w for row in before] == [1450, 1450]
    assert after == [row._replace(end_w=None) for row in before]


@pytest.mark.parametrize("end", [1500.6, 2000.0, 1e9])
def test_an_end_over_the_start_is_not_known(end: float) -> None:
    history = observe(History(), point(T0, end_w=end), T0)
    assert history.points[0].end_w is None


@pytest.mark.parametrize("threshold", [None, 0.0, math.nan])
def test_without_a_threshold_there_is_no_end(threshold: Any) -> None:
    history = observe(History(), point(T0, threshold_w=threshold, end_w=0.0), T0)
    assert (history.points[0].threshold_w, history.points[0].end_w) == (None, None)


@pytest.mark.parametrize(
    "row",
    [
        [T0, 1.0, True, 1.0, 0.5, 1, [], None],  # the eight fields of the earlier record
        [T0, 1.0, True, 1.0, 0.5, 1, [0, 4], 800.0],
    ],
    ids=["no zones", "with a zone"],
)
def test_a_record_of_the_earlier_shape_is_not_read(row: list[Any]) -> None:
    data = {"last_seen": T0, "zones": [[ZONE_A, "Room"]], "points": [json.dumps(row)], "gaps": []}
    back = from_data(data, T0 + 60)
    assert back.points == ()
    assert ask(back, T0 + 60)["points"] == []
