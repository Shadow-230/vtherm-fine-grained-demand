"""One zone's request: demand with hysteresis, the bounded wait, the lasting demand, the moderate
shortfall, the real opening, the power criterion's demand, the shortfall grades (information) and
the zone's hard limits. A zone is one VT thermostat.

Written from plan-0.1 item B (§5, §6.2, §8.2) and item G (§4.7, §7.1: the zone's first reading,
``seen``, replaces the start-up gate's "settled") and plan J (parts E, J.4, M: one shared end,
``reached_k``, for every request; ``demand_rule``), not from the code. The cases run at pinned
values, the plan's draft before D-35 (``P``) with ``reached_k`` 0.1: they judge each rule's
mechanics, not the defaults. Times are in seconds, a step
every 60 s unless a case says otherwise. Where a mean sits exactly at a limit, one interval per
window is read (the demand at the window's start and at its end), because a sum of many float
intervals is not exact.
"""

from __future__ import annotations

import dataclasses
import math
import random
from collections.abc import Callable, Sequence
from dataclasses import replace
from typing import Any

import pytest

from custom_components.vtherm_fine_grained_demand.core import zone as zone_module
from custom_components.vtherm_fine_grained_demand.core.params import ZoneParams
from custom_components.vtherm_fine_grained_demand.core.zone import (
    CYCLE_MAX_S,
    CYCLE_MIN_S,
    HIGHEST_C,
    LOWEST_C,
    Block,
    Reason,
    ZoneInput,
    ZoneResult,
    ZoneState,
    cycle_of,
    step_zone,
)

P = ZoneParams(
    wait_on_k=0.5,
    wait_s=1200.0,
    reached_k=0.1,
    lasting=True,
    lasting_off=0.10,
    partial_on_k=0.3,
    persist_s=300.0,
    opening_s=0.0,
    level2_shortfall_k=1.0,
    level3_shortfall_k=2.0,
    level_s=300.0,
)
"""The values the plan's draft started from (before D-35), pinned: these tests judge each rule's
mechanics in minutes of their own (a wait of 20 minutes, a persistence of 5). The plugin's
defaults are ``ZoneParams()``, fixed in ``test_params.py`` and shown by ``test_chain.py``."""
FULL_ONLY = replace(P, lasting=False, partial_shortfall=False)  # only demand and the wait ask
WAIT = FULL_ONLY  # the bounded wait's cases: demand 0.0, so only the wait can ask
LAST = replace(P, partial_shortfall=False)  # the lasting demand alone (and the full rules)
PART = replace(P, lasting=False)  # the moderate shortfall alone (and the full rules)
SLOW = replace(P, opening_s=180.0)
DEFAULT = replace(
    ZoneParams(),
    request_on=0.95,
    request_off=0.30,
    wait_on_k=0.2,
    wait_s=300.0,
    reached_k=0.05,
    lasting=False,
    partial_on_k=0.15,
)
"""The plugin's defaults (D-35, plan J), for the few cases that judge them, not a rule's mechanics,
with the seven values that may move after a simulation written out (the demand's start and end, the
wait's start and length, the one shared end, the lasting demand off, the half's start):
``test_params.py`` alone pins the defaults."""
LAST_ON = replace(DEFAULT, lasting=True, partial_shortfall=False)
"""The defaults with the lasting demand turned on (0.30 / 0.20) and nothing else asking."""


def reading(**changes: Any) -> ZoneInput:
    """A zone that may heat, fresh, at its setpoint, demand 0, its emitter open, a 10-min cycle."""
    base = ZoneInput(
        heating_allowed=True,
        window_open=False,
        fresh=True,
        demand=0.0,
        current=21.0,
        target=21.0,
        opening=True,
        cycle_s=600.0,
    )
    return replace(base, **changes)


def run(
    steps: Sequence[tuple[float, ZoneInput]],
    params: ZoneParams = P,
    state: ZoneState | None = None,
) -> list[ZoneResult]:
    """Each (time, input) in turn, the state carried over, from a fresh zone unless one is given."""
    state = state if state is not None else ZoneState()
    results = []
    for now, given in steps:
        result = step_zone(state, given, params, now)
        results.append(result)
        state = result.state
    return results


def by_time(
    steps: Sequence[tuple[float, ZoneInput]], params: ZoneParams = P
) -> dict[float, ZoneResult]:
    """As ``run``, keyed by the step's time (the times must differ)."""
    return dict(zip((t for t, _ in steps), run(steps, params), strict=True))


def times(stop: float, step: float = 60.0, start: float = 0.0) -> list[float]:
    """``start``, ``start + step``, … up to and including ``stop``."""
    return [start + step * i for i in range(round((stop - start) / step) + 1)]


def asks(results: Sequence[ZoneResult]) -> list[float]:
    return [result.request for result in results]


def series(
    stop: float, make: Callable[[float], ZoneInput], step: float = 60.0, start: float = 0.0
) -> list[tuple[float, ZoneInput]]:
    return [(t, make(t)) for t in times(stop, step, start)]


# -- the contract's names ----------------------------------------------------------------------


def test_the_blocks_are_exactly_the_six_of_the_contract() -> None:
    assert [block.value for block in Block] == [
        "bad_params",
        "no_clock",
        "zone_off",
        "window_open",
        "stale",
        "no_data",
    ]


def test_the_reasons_are_exactly_the_six_of_the_contract() -> None:
    """Plan I §5.1: ``VERY_COLD`` is new, after ``WAITED``."""
    assert [reason.value for reason in Reason] == [
        "none",
        "demand",
        "waited",
        "very_cold",
        "lasting_demand",
        "partial_shortfall",
    ]
    assert not hasattr(Reason, "SHORTFALL")  # the grades no longer ask


def test_the_input_result_and_state_have_the_contracts_fields_in_order() -> None:
    assert [f.name for f in dataclasses.fields(ZoneInput)] == [
        "heating_allowed",
        "window_open",
        "fresh",
        "demand",
        "current",
        "target",
        "opening",
        "cycle_s",
    ]
    assert [f.name for f in dataclasses.fields(ZoneResult)] == [
        "request",
        "reason",
        "open",
        "opening_known",
        "grade",
        "blocked",
        "demand",
        "shortfall",
        "power_demand",
        "waiting_s",
        "state",
    ]
    names = [f.name for f in dataclasses.fields(ZoneState)]
    assert "seen" in names  # G: where it stands is the contract's choice
    assert names[-2:] == ["counted", "closed_since"]  # plan L: the two new last fields
    assert names[-3] == "very_cold"  # plan I §5.1: the one before them
    assert names[-4] == "opening_unknown_since"  # §16.2: the one before it
    assert [
        name
        for name in names
        if name not in ("seen", "opening_unknown_since", "very_cold", "counted", "closed_since")
    ] == [
        "requesting",
        "cold_since",
        "dip_since",
        "waited",
        "warm_since",
        "lasting",
        "lasting_start",
        "lasting_at",
        "lasting_last",
        "lasting_area",
        "lasting_known_s",
        "partial",
        "partial_since",
        "eligible",
        "open_since",
        "level2_since",
        "level3_since",
        "grade",
        "unknown_since",
        "demand_unknown_since",
        "shortfall_unknown_since",
    ]


def test_a_new_state_holds_nothing() -> None:
    state = ZoneState()
    for field in dataclasses.fields(ZoneState):
        value = getattr(state, field.name)
        assert value in (None, False, 0, 0.0), field.name
    assert state.seen is False
    assert state.counted is False  # plan L
    assert state.closed_since is None
    assert state.lasting_area == 0.0
    assert state.lasting_known_s == 0.0
    assert state.grade == 0


def test_the_cycle_limits_are_vts_one_to_a_thousand_minutes() -> None:
    assert CYCLE_MIN_S == 60.0
    assert CYCLE_MAX_S == 60000.0
    assert (LOWEST_C, HIGHEST_C) == (-40.0, 60.0)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (60.0, 60.0),
        (600, 600.0),
        (3000.0, 3000.0),
        (60000.0, 60000.0),
        (60000, 60000.0),
        (59.99, None),
        (60000.01, None),
        (0, None),
        (-600.0, None),
        (math.nan, None),
        (math.inf, None),
        (-math.inf, None),
        ("600", None),
        (True, None),
        (False, None),
        (None, None),
        ([600], None),
        (10**400, None),
        (-(10**400), None),
    ],
)
def test_a_cycle_is_a_finite_number_within_vts_range(value: object, expected: float | None) -> None:
    """Negative: text, a bool, NaN, infinity, out of VT's 1–1000 min are no cycle."""
    assert cycle_of(value) == expected


# -- demand with hysteresis (G36) ----------------------------------------------------------------


def test_demand_starts_a_request_at_95_percent_and_holds_it_down_to_30() -> None:
    """At the setpoint: held at exactly ``request_off`` (0.30), ended at once under it."""
    demands = [0.6, 0.94, 0.95, 0.6, 0.30, 0.29, 0.6]
    results = run([(60.0 * i, reading(demand=d)) for i, d in enumerate(demands)], FULL_ONLY)
    assert asks(results) == [0.0, 0.0, 1.0, 1.0, 1.0, 0.0, 0.0]
    assert [r.reason for r in results] == [
        Reason.NONE,
        Reason.NONE,
        Reason.DEMAND,
        Reason.DEMAND,
        Reason.DEMAND,
        Reason.NONE,
        Reason.NONE,
    ]


def test_a_zone_at_weight_zero_still_reports_its_request() -> None:
    """The weight acts in the house's sum, not here: the zone's own state stays visible."""
    result = run([(0.0, reading(demand=1.0))], replace(P, weight=0.0))[0]
    assert result.request == 1.0


def test_the_result_reports_what_it_read() -> None:
    result = run([(0.0, reading(demand=0.4, current=20.5, target=21.0))])[0]
    assert result.demand == 0.4
    assert result.shortfall == pytest.approx(0.5)
    assert result.blocked is None


@pytest.mark.parametrize("demand", [0.29, 0.2, 0.1, 0.0])
def test_at_the_defaults_a_demand_under_30_percent_does_not_end_a_cold_zones_request(
    demand: float,
) -> None:
    """Negative: the regulator's own end takes no heat from a cold zone. A request the demand
    began goes on in a zone 0.06 K short however low the demand falls, and with the temperature
    lost it goes on too; at the setpoint it ends at once."""
    asked = replace(DEFAULT, partial_shortfall=False, wait_s=3600.0)
    began = (0.0, reading(demand=0.97, current=20.94))
    cold = [(60.0 * i, reading(demand=demand, current=20.94)) for i in range(1, 50)]
    results = run([began, *cold], asked)
    assert {(r.request, r.reason) for r in results} == {(1.0, Reason.DEMAND)}
    blind = run([began, (60.0, reading(demand=demand, current=None))], asked)
    assert asks(blind) == [1.0, 1.0]
    warm = run([began, (60.0, reading(demand=demand, current=21.0))], asked)
    assert asks(warm) == [1.0, 0.0]


def test_at_the_defaults_a_regulator_that_wants_30_percent_keeps_its_request_at_the_setpoint() -> (
    None
):
    """A zone at its setpoint whose regulator still wants 30 % or more goes on asking."""
    given = [(60.0 * i, reading(demand=0.97 if i == 0 else 0.3)) for i in range(60)]
    assert set(asks(run(given, DEFAULT))) == {1.0}


# -- the bounded wait ----------------------------------------------------------------------------

COLD = {"current": 20.5}  # 0.5 K short (exact in binary)
DIP = {"current": 20.95}  # 0.05 K short, under both the wait's start and the shared end
SHALLOW = {"current": 20.65}  # about 0.35 K short: between reached_k and wait_on_k


def test_a_zone_short_by_half_a_kelvin_for_20_minutes_asks_whatever_its_valve() -> None:
    """VT #2345's lesson: a cold zone held at a low valve opening must still be served."""
    cold = reading(demand=0.17, **COLD)
    results = run([(0.0, cold), (1199.0, cold), (1200.0, cold)], WAIT)
    assert asks(results) == [0.0, 0.0, 1.0]
    assert results[2].reason is Reason.WAITED
    assert results[1].waiting_s == 1199.0
    assert results[2].waiting_s == 1200.0
    assert results[2].shortfall == pytest.approx(0.5)


@pytest.mark.parametrize("current", [20.69, 20.8])
def test_at_the_defaults_a_zone_0_2_k_short_for_5_minutes_asks_fully_whatever_its_valve(
    current: float,
) -> None:
    """Plan J: the wait runs from 0.2 K for 300 s; the half (0.15 K, 120 s) comes first."""
    cold = reading(demand=0.17, current=current)
    results = run(
        [(0.0, cold), (119.0, cold), (120.0, cold), (299.0, cold), (300.0, cold)], DEFAULT
    )
    assert asks(results) == [0.0, 0.0, 0.5, 0.5, 1.0]
    assert results[2].reason is Reason.PARTIAL_SHORTFALL
    assert results[4].reason is Reason.WAITED
    assert results[4].waiting_s == 300.0


def test_the_wait_asks_at_300_seconds_and_not_at_299() -> None:
    """J.4: the five minutes, to the second, from the wait's own length."""
    params = replace(FULL_ONLY, wait_s=300.0, wait_on_k=0.3)
    cold = reading(demand=0.17, current=20.69)
    results = run([(0.0, cold), (299.0, cold), (300.0, cold)], params)
    assert asks(results) == [0.0, 0.0, 1.0]
    assert results[2].reason is Reason.WAITED


def test_a_shortfall_of_0_29_k_never_waits_and_a_120_second_dip_restarts_the_wait() -> None:
    """J.4: 0.29 K (under ``wait_on_k`` 0.3) never asks by the wait; a dip under 0.3 K that has
    held ``persist_s`` (120 s: readings from 150 s to 270 s) restarts the wait, which then asks
    300 s after the first reading back over 0.3 K (300 s): at 600 s; a dip of 90 s restarts
    nothing."""
    params = replace(FULL_ONLY, wait_s=300.0, wait_on_k=0.3, persist_s=120.0, reached_k=0.05)
    never = run(series(3600, lambda t: reading(demand=0.17, current=20.71), step=30.0), params)
    assert all(r.request == 0.0 for r in never)

    def dipping(until: float) -> Callable[[float], ZoneInput]:
        def make(t: float) -> ZoneInput:
            return reading(demand=0.17, current=20.71 if 150.0 <= t <= until else 20.69)

        return make

    held = by_time(series(900, dipping(270.0), step=30.0), params)
    assert all(held[t].request == 0.0 for t in times(570, 30.0))
    assert (held[600.0].request, held[600.0].reason) == (1.0, Reason.WAITED)
    short = by_time(series(900, dipping(240.0), step=30.0), params)
    assert all(short[t].request == 0.0 for t in times(270, 30.0))
    assert (short[300.0].request, short[300.0].reason) == (1.0, Reason.WAITED)


def test_at_the_defaults_a_zone_0_19_k_short_never_asks_more_than_half() -> None:
    """Negative: under the wait's 0.2 K the zone is only ever served by the half request; and
    0.14 K, under the half's 0.15 K, asks nothing — for hours."""
    results = run(series(3 * 3600, lambda t: reading(demand=0.17, current=20.81)), DEFAULT)
    assert {r.request for r in results} == {0.0, 0.5}
    assert not any(r.reason is Reason.WAITED for r in results)
    quiet = run(series(3 * 3600, lambda t: reading(demand=0.17, current=20.86)), DEFAULT)
    assert {r.request for r in quiet} == {0.0}
    assert {r.reason for r in quiet} == {Reason.NONE}


def _requests(shortfalls: Sequence[tuple[float, float]], params: ZoneParams) -> dict[float, float]:
    """The zone at a steady demand of 0, a step every 30 s: its temperature (21 less the
    shortfall) as given by (from-time, shortfall) pairs; the request at each step."""

    def at(t: float) -> float:
        return [s for start, s in shortfalls if start <= t][-1]

    results = by_time(series(3600, lambda t: reading(current=21.0 - at(t)), step=30.0), params)
    return {t: result.request for t, result in results.items()}


NO_WAIT = replace(DEFAULT, wait_s=3600.0)
"""The defaults with the bounded wait out of reach, so that only the half request asks."""


def test_at_the_defaults_a_half_is_released_once_the_zone_has_reached_its_setpoint_for_120_s() -> (
    None
):
    """Positive (plan M): on at 0.18 K (from 120 s), then 0.04 K from 300 s: still half at 390 s,
    none at 420 s (120 s under the 0.05 K shared end)."""
    asked = _requests([(0.0, 0.18), (300.0, 0.04)], NO_WAIT)
    assert asked[120.0] == 0.5
    assert asked[390.0] == 0.5
    assert asked[420.0] == 0.0
    assert asked[3600.0] == 0.0


@pytest.mark.parametrize("shortfall", [0.06, 0.1, 0.14, 0.19])
def test_at_the_defaults_a_half_is_held_while_the_zone_is_short_of_its_setpoint(
    shortfall: float,
) -> None:
    """Negative (plan M): a zone still short by more than the shared end keeps its half for an
    hour, under the half's own start (0.14 K) too."""
    asked = _requests([(0.0, 0.18), (300.0, shortfall)], NO_WAIT)
    assert all(asked[t] == 0.5 for t in times(3600, 30.0, start=120.0))


def test_at_the_defaults_a_dip_under_the_shared_end_shorter_than_120_s_does_not_release_it() -> (
    None
):
    """Negative: 0.04 K for 90 s only, then 0.18 K again: the half is never dropped."""
    asked = _requests([(0.0, 0.18), (300.0, 0.04), (390.0, 0.18)], NO_WAIT)
    assert all(asked[t] == 0.5 for t in times(3600, 30.0, start=120.0))


def test_at_the_defaults_the_waited_request_is_released_at_the_setpoint_held_120_s() -> None:
    """Positive: 0.31 K asks fully at 300 s (the wait); 0.04 K from 900 s: still full at 990 s,
    released at 1020 s (120 s under the 0.05 K shared end). The half is switched off here."""
    wait = replace(DEFAULT, partial_shortfall=False)
    asked = _requests([(0.0, 0.31), (900.0, 0.04)], wait)
    assert asked[300.0] == 1.0
    assert asked[990.0] == 1.0
    assert asked[1020.0] == 0.0
    assert asked[3600.0] == 0.0


@pytest.mark.parametrize("shortfall", [0.06, 0.16, 0.29])
def test_at_the_defaults_the_waited_request_is_held_between_the_setpoint_and_0_3_k(
    shortfall: float,
) -> None:
    """Negative: a shortfall over the shared end (and under the start) keeps the full request for
    an hour; and 0.04 K for 90 s only changes nothing."""
    wait = replace(DEFAULT, partial_shortfall=False)
    held = _requests([(0.0, 0.31), (900.0, shortfall)], wait)
    assert all(held[t] == 1.0 for t in times(3600, 30.0, start=300.0))
    dip = _requests([(0.0, 0.31), (900.0, 0.04), (990.0, 0.31)], wait)
    assert all(dip[t] == 1.0 for t in times(3600, 30.0, start=300.0))


@pytest.mark.parametrize(
    ("current", "held_s", "grade"),
    [
        (19.0, 120.0, 2),  # 2.0 K held 120 s
        (19.0, 110.0, 0),  # … held 110 s: no grade yet
        (19.1, 3600.0, 0),  # 1.9 K never
        (18.0, 120.0, 3),  # 3.0 K held 120 s
        (18.0, 110.0, 0),
        (18.1, 120.0, 2),  # 2.9 K: grade 2, not 3
    ],
    ids=["2k_120s", "2k_110s", "1_9k", "3k_120s", "3k_110s", "2_9k"],
)
def test_at_the_defaults_a_grade_needs_its_shortfall_held_120_seconds(
    current: float, held_s: float, grade: int
) -> None:
    """The grades 2 and 3 (information only) at 2 K and 3 K, held ``level_s`` 120 s."""
    steps = [(0.0, reading(current=current)), (held_s, reading(current=current))]
    assert run(steps, DEFAULT)[-1].grade == grade


def test_a_zone_short_by_less_than_the_limit_never_waits() -> None:
    results = run(series(3600, lambda t: reading(current=20.51)), WAIT)
    assert all(r.request == 0.0 for r in results)
    assert all(r.reason is Reason.NONE for r in results)


def test_before_asking_a_dip_held_five_minutes_restarts_the_wait() -> None:
    """The dip under ``wait_on_k`` runs from 60 and has held 300 s at 360: the wait restarted, and
    0.35 K never starts it again — ``reached_k`` plays no part before the wait has asked."""
    results = run(series(1200, lambda t: reading(**(COLD if t == 0 else SHALLOW))), WAIT)
    assert all(r.request == 0.0 for r in results)
    assert all(r.reason is Reason.NONE for r in results)


def test_before_asking_a_short_dip_does_not_stop_the_clock() -> None:
    """A dip of 120 s (600 to 720) is under the persistence: the wait still ends at 1200."""
    results = by_time(series(1260, lambda t: reading(**(DIP if 600 <= t <= 720 else COLD))), WAIT)
    assert all(results[t].request == 0.0 for t in times(1140))
    assert results[1200.0].request == 1.0
    assert results[1200.0].reason is Reason.WAITED
    assert results[1260.0].request == 1.0


def test_before_asking_a_dip_held_300_seconds_restarts_the_wait() -> None:
    """The dip from 600 held to 900 (300 s) restarts the wait: it asks 1200 s after the first step
    back over 0.5 K (at 960), not at 1200."""
    results = by_time(series(2400, lambda t: reading(**(DIP if 600 <= t <= 900 else COLD))), WAIT)
    assert all(results[t].request == 0.0 for t in times(2100))
    assert results[2160.0].request == 1.0
    assert results[2160.0].reason is Reason.WAITED
    assert results[2160.0].waiting_s == 1200.0


def test_a_dip_still_running_at_the_waits_end_asks_only_at_a_step_over_the_limit() -> None:
    """0.4 K from 1140 to 1260: no request at 1200 or 1260 (the wait asks only at a step at or over
    ``wait_on_k``), a request at 1320 — the dip, 120 s, did not restart it."""
    results = by_time(
        series(1380, lambda t: reading(current=20.6 if 1140 <= t <= 1260 else 20.5)), WAIT
    )
    assert [results[t].request for t in (1140.0, 1200.0, 1260.0)] == [0.0, 0.0, 0.0]
    assert results[1320.0].request == 1.0
    assert results[1320.0].reason is Reason.WAITED
    assert results[1380.0].request == 1.0


def test_after_asking_the_deadband_holds_the_request() -> None:
    """From ``WAITED``, 0.35 K for an hour (between ``reached_k`` and ``wait_on_k``) still asks."""
    steps = series(1200, lambda t: reading(**COLD)) + series(
        1260 + 3600, lambda t: reading(**SHALLOW), start=1260
    )
    results = run(steps, WAIT)
    assert results[20].request == 1.0
    assert all(r.request == 1.0 and r.reason is Reason.WAITED for r in results[20:])


def test_after_asking_the_release_needs_the_shortfall_under_the_limit_for_five_minutes() -> None:
    steps = [
        *series(1200, lambda t: reading(**COLD)),
        (1260.0, reading(**DIP)),
        (1559.0, reading(**DIP)),
        (1560.0, reading(**DIP)),
        (1620.0, reading(**COLD)),
        (2819.0, reading(**COLD)),
        (2820.0, reading(**COLD)),
    ]
    results = run(steps, WAIT)
    assert asks(results)[-6:] == [1.0, 1.0, 0.0, 0.0, 0.0, 1.0]
    # released at 1560 (300 s under 0.1 K); the wait began afresh at 1620 and asks 1200 s later
    assert results[-4].waiting_s == 0.0
    assert results[-1].waiting_s == 1200.0


def test_after_asking_a_release_dip_that_is_interrupted_starts_over() -> None:
    steps = [
        *series(1200, lambda t: reading(**COLD)),
        (1260.0, reading(**DIP)),
        (1500.0, reading(**DIP)),
        (1560.0, reading(**SHALLOW)),  # back between the limits: the pending release is dropped
        (1620.0, reading(**DIP)),
        (1919.0, reading(**DIP)),
        (1920.0, reading(**DIP)),
    ]
    results = run(steps, WAIT)
    assert asks(results)[-6:] == [1.0, 1.0, 1.0, 1.0, 1.0, 0.0]


def test_the_wait_with_no_persistence_restarts_on_one_dip_and_releases_on_one_step() -> None:
    """``persist_s`` 0: one step under ``wait_on_k`` before asking restarts the wait (with the
    default 300 s the same 60-s dip changes nothing); once asked, the first step under
    ``reached_k`` releases it."""
    dipping = [
        (0.0, reading(**COLD)),
        (60.0, reading(current=20.6)),
        (120.0, reading(**COLD)),
        (1200.0, reading(**COLD)),
        (1320.0, reading(**COLD)),
    ]
    assert asks(run(dipping, WAIT)) == [0.0, 0.0, 0.0, 1.0, 1.0]
    assert asks(run(dipping, replace(WAIT, persist_s=0.0))) == [0.0, 0.0, 0.0, 0.0, 1.0]
    asked = [*series(1200, lambda t: reading(**COLD)), (1260.0, reading(**DIP))]
    assert asks(run(asked, replace(WAIT, persist_s=0.0)))[-2:] == [1.0, 0.0]


# -- the lasting demand --------------------------------------------------------------------------


def lread(demand: object, cycle: object = 3000.0, **more: Any) -> ZoneInput:
    """A warm zone with a 50-min cycle (the lasting demand's window), as ``reading`` otherwise."""
    return reading(demand=demand, cycle_s=cycle, **more)


def lasting(
    demand: Callable[[float], object], stop: float, cycle: object = 3000.0
) -> dict[float, ZoneResult]:
    """The zone warm, a step every minute, the demand as a function of the time."""
    return by_time(series(stop, lambda t: lread(demand(t), cycle)), LAST)


def test_a_demand_of_30_percent_read_over_a_whole_window_asks_half() -> None:
    """One interval per window: the mean is exactly the limit and the limit is inclusive."""
    held = run([(0.0, lread(0.30)), (3000.0, lread(0.30))], LAST)
    assert asks(held) == [0.0, 0.5]
    assert held[1].reason is Reason.LASTING_DEMAND


def test_a_lasting_demand_waits_for_the_windows_end() -> None:
    early = run([(0.0, lread(0.30)), (2999.0, lread(0.30))], LAST)
    assert asks(early) == [0.0, 0.0]


def test_the_lasting_demand_is_the_mean_not_the_minimum() -> None:
    """0.28 and 0.58 alternating at every step: the mean (about 0.43) counts, though half the
    steps are under 0.30."""
    results = lasting(lambda t: 0.28 if int(t / 60) % 2 == 0 else 0.58, 3000)
    assert all(results[t].request == 0.0 for t in times(2940))
    assert results[3000.0].request == 0.5
    assert results[3000.0].reason is Reason.LASTING_DEMAND


def test_a_demand_just_under_the_limit_never_becomes_lasting() -> None:
    results = lasting(lambda t: 0.29, 3 * 3600)
    assert all(r.request == 0.0 for r in results.values())


def _after_a_lasting_window(rest: Callable[[float], float]) -> Callable[[float], float]:
    """0.40 for the first window (to 2940), then ``rest``: lasting from 3000."""
    return lambda t: 0.40 if t <= 2940 else rest(t)


def test_a_lasting_demand_is_released_on_the_mean_of_the_next_window() -> None:
    """0.02 and 0.12 alternating (mean 0.07, under 0.10): asks half until the window's end."""
    results = lasting(
        _after_a_lasting_window(lambda t: 0.02 if int((t - 3000) / 60) % 2 == 0 else 0.12), 6000
    )
    assert results[3000.0].request == 0.5
    assert all(results[t].request == 0.5 for t in times(5940, start=3000))
    assert results[6000.0].request == 0.0
    assert results[6000.0].reason is Reason.NONE


def test_a_constant_low_demand_releases_at_the_windows_end() -> None:
    results = lasting(_after_a_lasting_window(lambda t: 0.05), 6000)
    assert all(results[t].request == 0.5 for t in times(5940, start=3000))
    assert results[6000.0].request == 0.0


def test_a_mean_at_the_release_limit_keeps_the_request() -> None:
    """0.10 read at a window's start and end: the mean is not under ``lasting_off``."""
    steps = [(0.0, lread(0.40)), (3000.0, lread(0.10)), (6000.0, lread(0.10))]
    assert asks(run(steps, LAST)) == [0.0, 0.5, 0.5]


def test_a_brief_low_spell_does_not_release_a_lasting_demand() -> None:
    """0.05 for 600 s inside a window of 0.40: the mean (about 0.33) is over 0.10."""
    results = lasting(_after_a_lasting_window(lambda t: 0.05 if 3300 <= t <= 3840 else 0.40), 6000)
    assert results[3000.0].request == 0.5
    assert results[6000.0].request == 0.5


def test_the_lasting_demand_is_off_by_default() -> None:
    """D-35: with the defaults a steady demand of 0.45 over many windows asks nothing (it is
    under the full request's 0.95), and no lasting state starts."""
    results = by_time(series(3 * 3600, lambda t: lread(0.45)), DEFAULT)
    assert all(r.request == 0.0 for r in results.values())
    assert all(r.reason is Reason.NONE for r in results.values())
    assert all(r.state.lasting is False for r in results.values())


def test_at_the_defaults_with_the_lasting_demand_on_a_mean_of_0_15_after_a_peak_is_released() -> (
    None
):
    """Negative: 0.15 for a whole window after a peak (over the draft's 0.10, under the defaults'
    0.20): the demand is released at the window's end and asks nothing."""
    steps = [(0.0, lread(0.40)), (3000.0, lread(0.15)), (6000.0, lread(0.15))]
    results = run(steps, LAST_ON)
    assert asks(results) == [0.0, 0.5, 0.0]
    assert results[2].reason is Reason.NONE
    assert results[2].state.lasting is False


def test_at_the_defaults_a_mean_at_the_release_limit_keeps_the_request() -> None:
    """0.20 read at a window's start and end: the mean is not under ``lasting_off``; a mean of
    0.19 is, and releases it."""
    held = [(0.0, lread(0.40)), (3000.0, lread(0.20)), (6000.0, lread(0.20))]
    assert asks(run(held, LAST_ON)) == [0.0, 0.5, 0.5]
    freed = [(0.0, lread(0.40)), (3000.0, lread(0.19)), (6000.0, lread(0.19))]
    assert asks(run(freed, LAST_ON)) == [0.0, 0.5, 0.0]


def test_at_the_defaults_a_mean_just_under_0_30_never_becomes_lasting() -> None:
    results = by_time(series(3 * 3600, lambda t: lread(0.29)), LAST_ON)
    assert all(r.request == 0.0 for r in results.values())


@pytest.mark.parametrize(
    ("cycle", "first", "second", "ends"),
    [
        (60.0, 299.0, 300.0, "persist"),  # the window is the persistence, 300 s
        (120.0, 299.0, 300.0, "persist"),
        (60000.0, 59999.0, 60000.0, "cycle"),  # the valid upper end
        (600, 599.0, 600.0, "cycle"),
        (3000, 2999.0, 3000.0, "cycle"),  # a whole number of seconds
    ],
)
def test_the_window_is_the_longer_of_the_cycle_and_the_persistence(
    cycle: float, first: float, second: float, ends: str
) -> None:
    """A 1-min cycle must not make a 1-min "lasting" demand: the window is ``persist_s`` then."""
    early = run([(0.0, lread(0.40, cycle)), (first, lread(0.40, cycle))], LAST)
    assert asks(early) == [0.0, 0.0]
    done = run([(0.0, lread(0.40, cycle)), (second, lread(0.40, cycle))], LAST)
    assert asks(done) == [0.0, 0.5]


def test_a_longer_persistence_lengthens_the_window() -> None:
    long_persist = replace(LAST, persist_s=900.0)
    early = run([(0.0, reading(demand=0.40)), (899.0, reading(demand=0.40))], long_persist)
    done = run([(0.0, reading(demand=0.40)), (900.0, reading(demand=0.40))], long_persist)
    assert asks(early) == [0.0, 0.0]
    assert asks(done) == [0.0, 0.5]


@pytest.mark.parametrize(
    "cycle",
    [None, 0, 59, 59.99, 60001, -600.0, math.nan, math.inf, "3000", True, False, [], 10**400],
)
def test_a_wrong_cycle_gives_no_lasting_demand_but_the_other_rules_work(cycle: object) -> None:
    """Negative: a cycle that is no number, out of VT's range, NaN or a bool — never a lasting
    request, no block, and the full rules still ask."""
    quiet = run(
        [(t, reading(demand=0.40, cycle_s=cycle)) for t in (0.0, 3000.0, 6000.0, 12000.0)], LAST
    )
    assert asks(quiet) == [0.0, 0.0, 0.0, 0.0]
    assert all(r.blocked is None and r.reason is Reason.NONE for r in quiet)
    assert quiet[-1].state.lasting is False
    assert quiet[-1].state.lasting_start is None
    loud = run([(0.0, reading(demand=1.0, cycle_s=cycle))], LAST)[0]
    assert (loud.request, loud.reason) == (1.0, Reason.DEMAND)
    cold = run([(0.0, reading(cycle_s=cycle, **COLD)), (1200.0, reading(cycle_s=cycle, **COLD))])
    assert asks(cold) == [0.0, 1.0]


def test_switching_the_lasting_rule_off_asks_nothing_from_it() -> None:
    off = replace(LAST, lasting=False)
    results = run([(0.0, lread(0.40)), (3000.0, lread(0.40))], off)
    assert asks(results) == [0.0, 0.0]
    assert results[1].state.lasting is False
    assert results[1].state.lasting_start is None
    assert results[1].state.lasting_area == 0.0


def test_a_lasting_demand_is_cleared_when_the_rule_is_switched_off_mid_run() -> None:
    on = run([(0.0, lread(0.40)), (3000.0, lread(0.40))], LAST)
    assert on[1].request == 0.5
    switched_off = replace(LAST, lasting=False)
    off = step_zone(on[1].state, lread(0.40), switched_off, 2760.0)
    assert off.request == 0.0
    assert off.state.lasting is False
    assert off.state.lasting_start is None


# -- one signal unknown (the demand, the shortfall) ------------------------------------------------


def test_a_demand_unknown_for_one_step_neither_asks_nor_restarts_the_window() -> None:
    """A window of 0.40 with the demand unknown at 1320: no request at 1320 and the window's end
    unchanged — a restart at 1380 would give the request at 4380, not at 3000."""
    results = lasting(lambda t: None if t == 1320.0 else 0.40, 3000)
    assert results[1320.0].request == 0.0
    assert results[1320.0].demand is None
    assert results[1320.0].blocked is None
    assert all(results[t].request == 0.0 for t in times(2940))
    assert results[3000.0].request == 0.5


def test_a_lasting_zone_asks_nothing_for_a_step_without_demand_then_asks_again() -> None:
    """Lasting from 3000; the demand unknown at 3300: no request that step, half the next, and the
    window still ends at 6000 (a restart at 3360 would end it at 6360)."""
    results = lasting(lambda t: None if t == 3300.0 else (0.40 if t <= 2940 else 0.05), 6000)
    assert results[3000.0].request == 0.5
    assert results[3240.0].request == 0.5
    assert results[3300.0].request == 0.0
    assert results[3360.0].request == 0.5
    assert results[5940.0].request == 0.5
    assert results[6000.0].request == 0.0


def test_a_demand_unknown_for_less_than_the_persistence_keeps_the_window() -> None:
    results = lasting(lambda t: None if 600 <= t <= 840 else 0.40, 3000)
    assert results[3000.0].request == 0.5


def test_a_demand_unknown_for_the_persistence_restarts_the_window() -> None:
    """Unknown from 600 to 900 (300 s): the lasting window starts afresh at 960 and ends at 3960."""
    results = lasting(lambda t: None if 600 <= t <= 900 else 0.40, 3960)
    assert all(results[t].request == 0.0 for t in times(3900))
    assert results[3960.0].request == 0.5


def test_a_held_demand_request_survives_a_demand_unknown_for_one_step() -> None:
    steps = [
        (0.0, reading(demand=0.95)),
        (60.0, reading(demand=None)),
        (120.0, reading(demand=0.5)),
    ]
    results = run(steps, FULL_ONLY)
    assert asks(results) == [1.0, 0.0, 1.0]
    assert [r.reason for r in results] == [Reason.DEMAND, Reason.NONE, Reason.DEMAND]


def test_a_held_demand_request_is_kept_under_five_minutes_and_cleared_from_five() -> None:
    def case(last_unknown: float) -> list[float]:
        unknown = [(t, reading(demand=None)) for t in (60.0, last_unknown)]
        return asks(
            run(
                [(0.0, reading(demand=0.95)), *unknown, (last_unknown + 1.0, reading(demand=0.5))],
                FULL_ONLY,
            )
        )

    assert case(359.0) == [1.0, 0.0, 0.0, 1.0]  # unknown for 299 s: kept
    assert case(360.0) == [1.0, 0.0, 0.0, 0.0]  # unknown for 300 s: cleared


@pytest.mark.parametrize("value", [None, math.nan, math.inf, 45.0, "0.9", True])
def test_a_wrong_demand_is_an_unknown_demand_for_the_rules_that_hold_state(value: object) -> None:
    steps = [
        (0.0, reading(demand=0.95)),
        (60.0, reading(demand=value)),
        (120.0, reading(demand=0.5)),
    ]
    assert asks(run(steps, FULL_ONLY)) == [1.0, 0.0, 1.0]


def test_a_shortfall_unknown_for_one_step_keeps_the_wait() -> None:
    """Inside a 0.5 K wait the zone's temperature is unknown at 600: no request that step, the
    wait still ends at 1200 (``cold_since`` kept)."""
    results = by_time(series(1260, lambda t: reading(current=None if t == 600 else 20.5)), WAIT)
    assert results[600.0].request == 0.0
    assert results[600.0].shortfall is None
    assert results[600.0].waiting_s == 0.0
    assert results[1140.0].request == 0.0
    assert (results[1200.0].request, results[1200.0].reason) == (1.0, Reason.WAITED)


def test_a_waited_request_survives_a_shortfall_unknown_for_one_step() -> None:
    results = by_time(series(1380, lambda t: reading(current=None if t == 1260 else 20.5)), WAIT)
    assert results[1200.0].request == 1.0
    assert results[1260.0].request == 0.0
    assert results[1320.0].request == 1.0
    assert results[1320.0].reason is Reason.WAITED


def test_a_shortfall_unknown_for_five_minutes_starts_the_wait_afresh() -> None:
    results = by_time(
        series(2160, lambda t: reading(current=None if 600 <= t <= 900 else 20.5)), WAIT
    )
    assert all(results[t].request == 0.0 for t in times(2100))
    assert (results[2160.0].request, results[2160.0].reason) == (1.0, Reason.WAITED)


def test_a_shortfall_unknown_for_a_step_keeps_a_moderate_shortfall() -> None:
    results = by_time(series(480, lambda t: reading(current=None if t == 360 else 20.6)), PART)
    assert results[300.0].request == 0.5
    assert results[360.0].request == 0.0
    assert results[420.0].request == 0.5
    assert results[420.0].reason is Reason.PARTIAL_SHORTFALL


def test_the_grade_reads_zero_while_the_shortfall_is_unknown() -> None:
    steps = [
        (0.0, reading(current=19.9)),
        (300.0, reading(current=19.9)),
        (360.0, reading(current=None)),
        (420.0, reading(current=19.9)),
    ]
    results = run(steps)
    assert [r.grade for r in results] == [0, 2, 0, 2]
    assert results[2].power_demand == 0.0
    assert results[2].waiting_s == 0.0


def test_with_no_persistence_one_unknown_step_clears_that_signals_rules() -> None:
    no_wait = replace(FULL_ONLY, persist_s=0.0)
    demand_steps = [
        (0.0, reading(demand=0.95)),
        (60.0, reading(demand=None)),
        (120.0, reading(demand=0.5)),
    ]
    assert asks(run(demand_steps, no_wait)) == [1.0, 0.0, 0.0]
    results = by_time(series(1860, lambda t: reading(current=None if t == 600 else 20.5)), no_wait)
    assert results[1200.0].request == 0.0
    assert results[1800.0].request == 0.0
    assert results[1860.0].request == 1.0


# -- contradictory input ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("changes", "block"),
    [
        ({"heating_allowed": False}, Block.ZONE_OFF),
        ({"window_open": True}, Block.WINDOW_OPEN),
    ],
)
def test_a_zone_off_or_with_its_window_open_counts_nothing_whatever_its_emitter_says(
    changes: dict[str, Any], block: Block
) -> None:
    """Negative: the emitter reads open and the demand is 0.9, yet the zone is off or its window
    is open: no request, not open, no power demand."""
    result = step_zone(
        ZoneState(), reading(demand=0.9, current=20.0, opening=True, **changes), P, 0.0
    )
    assert result.blocked is block
    assert result.request == 0.0
    assert result.reason is Reason.NONE
    assert result.open is False
    assert result.opening_known is True
    assert result.power_demand == 0.0
    assert result.grade == 0


def test_an_open_emitter_in_a_warm_zone_asks_and_adds_nothing() -> None:
    """Contradictory: the emitter is open, the demand 0, the zone 0.2 K above its setpoint."""
    result = step_zone(ZoneState(), reading(demand=0.0, current=21.2, opening=True), P, 0.0)
    assert result.request == 0.0
    assert result.reason is Reason.NONE
    assert result.power_demand == 0.0
    assert result.open is True
    assert result.shortfall == pytest.approx(-0.2)


# -- the moderate shortfall -----------------------------------------------------------------------


def current_reading(current: Callable[[float], float]) -> Callable[[float], ZoneInput]:
    return lambda t: reading(current=current(t))


# 0.31 K short, clear of the 0.3 K limit on both sides (21.0 − 20.7 is 0.30000000000000071 in
# floats: a case "at" the limit written so passes only by float error, C-17).
MODERATE = {"current": 20.69}
# The exact boundary, in binary: the limit 0.25 K (its pair 0.125 K) and 21.0 − 20.75 = 0.25.
BINARY = replace(PART, partial_on_k=0.25, reached_k=0.125)


def test_a_moderate_shortfall_held_five_minutes_asks_half() -> None:
    held = by_time(series(300, lambda t: reading(**MODERATE)), PART)
    assert all(held[t].request == 0.0 for t in times(240))
    assert (held[300.0].request, held[300.0].reason) == (0.5, Reason.PARTIAL_SHORTFALL)
    early = run([(0.0, reading(**MODERATE)), (299.0, reading(**MODERATE))], PART)
    assert asks(early) == [0.0, 0.0]


def test_a_shortfall_exactly_at_the_limit_asks_and_one_just_under_does_not() -> None:
    """Values exact in binary: 0.25 K short with ``partial_on_k`` 0.25 is on the limit (inclusive);
    a zone 0.2 K short is under it."""
    at = run([(0.0, reading(current=20.75)), (300.0, reading(current=20.75))], BINARY)
    assert asks(at) == [0.0, 0.5]
    assert at[1].shortfall == 0.25
    assert at[1].reason is Reason.PARTIAL_SHORTFALL
    under = run(series(1200, lambda t: reading(current=20.8)), BINARY)
    assert all(r.request == 0.0 for r in under)


def test_a_moderate_shortfall_exactly_at_its_off_limit_stays_and_under_it_is_released() -> None:
    """Values exact in binary: ``reached_k`` 0.125 and a zone 0.125 K short (20.875) is not
    under it; 0.0625 K short (20.9375) is, held five minutes."""

    def current(t: float) -> float:
        if t <= 300:
            return 20.75
        return 20.875 if t < 1000 else 20.9375

    results = by_time(series(1500, current_reading(current)), BINARY)
    assert results[300.0].request == 0.5
    assert all(results[t].request == 0.5 for t in times(960, start=300))
    assert results[1260.0].request == 0.5  # under the off limit since 1020: 240 s
    assert results[1320.0].request == 0.0  # 300 s


def test_a_shortfall_under_the_limit_asks_nothing_however_long() -> None:
    results = run(series(1100, lambda t: reading(current=20.71)), PART)
    assert all(r.request == 0.0 for r in results)


def test_a_moderate_shortfall_interrupted_starts_its_five_minutes_again() -> None:
    results = by_time(series(600, lambda t: reading(current=20.8 if t == 240 else 20.69)), PART)
    assert all(results[t].request == 0.0 for t in times(540))
    assert results[600.0].request == 0.5


def test_a_moderate_shortfall_is_released_only_under_its_off_limit_held_five_minutes() -> None:
    def current(t: float) -> float:
        if t <= 300:
            return 20.69  # 0.31 K: asks from 300
        if t < 3000:
            return 20.8  # 0.2 K: between the limits, still asks
        return 20.95  # 0.05 K: under the off limit

    results = by_time(series(3600, current_reading(current)), PART)
    assert results[300.0].request == 0.5
    assert all(results[t].request == 0.5 for t in times(2940, start=300))
    assert all(results[t].request == 0.5 for t in times(3240, start=3000))
    assert results[3300.0].request == 0.0
    assert results[3300.0].reason is Reason.NONE


def test_a_pending_release_is_dropped_when_the_shortfall_comes_back() -> None:
    def current(t: float) -> float:
        if t <= 300:
            return 20.69
        return 20.8 if t == 480 else 20.95

    results = by_time(series(900, current_reading(current)), PART)
    assert results[300.0].request == 0.5
    assert results[780.0].request == 0.5  # the pending release restarted at 540
    assert results[840.0].request == 0.0


def test_the_moderate_shortfall_can_be_switched_off() -> None:
    off = replace(P, lasting=False, partial_shortfall=False)
    results = run(series(1100, lambda t: reading(**MODERATE)), off)
    assert all(r.request == 0.0 for r in results)
    assert results[-1].state.partial is False
    assert results[-1].state.partial_since is None


# -- precedence ----------------------------------------------------------------------------------


def test_the_demand_wins_over_the_wait() -> None:
    results = run(series(1200, lambda t: reading(demand=1.0, current=20.4)))
    assert all(r.request == 1.0 and r.reason is Reason.DEMAND for r in results)


def test_the_lasting_demand_wins_over_the_moderate_shortfall() -> None:
    """Demand 0.4 and 0.4 K short: the shortfall asks first (300 s), the lasting demand at the
    window's end (3000 s) and takes the reason."""
    results = by_time(series(3000, lambda t: reading(demand=0.4, current=20.6, cycle_s=3000.0)))
    assert results[240.0].request == 0.0
    assert results[300.0].reason is Reason.PARTIAL_SHORTFALL
    assert results[2940.0].reason is Reason.PARTIAL_SHORTFALL
    assert results[3000.0].reason is Reason.LASTING_DEMAND
    assert results[3000.0].request == 0.5


def test_a_full_rule_beats_a_partial_one() -> None:
    """Demand 0.4 and 0.5 K short, cycle 600 s: half from 300, lasting from 600, full (the
    wait) at 1200."""
    results = by_time(series(1260, lambda t: reading(demand=0.4, **COLD)))
    assert results[300.0].reason is Reason.PARTIAL_SHORTFALL
    assert results[600.0].reason is Reason.LASTING_DEMAND
    assert results[1140.0].reason is Reason.LASTING_DEMAND
    assert (results[1200.0].request, results[1200.0].reason) == (1.0, Reason.WAITED)
    assert max(r.request for r in results.values()) == 1.0


# -- the real opening -----------------------------------------------------------------------------


def test_with_no_delay_a_zone_is_open_with_its_emitter_and_closed_at_once() -> None:
    steps = [
        (0.0, reading(demand=0.5, cycle_s=300.0, opening=True)),
        (60.0, reading(demand=0.5, cycle_s=300.0, opening=False)),
        (120.0, reading(demand=0.5, cycle_s=300.0, opening=True)),
    ]
    results = run(steps)
    assert [r.open for r in results] == [True, False, True]
    assert [r.opening_known for r in results] == [True, True, True]


def test_with_a_delay_the_emitter_must_stay_open_for_it() -> None:
    """A zone seen before (SEEN): the first-reading exception is used up, the delay applies."""
    steps = [
        (0.0, reading(opening=True)),
        (179.0, reading(opening=True)),
        (180.0, reading(opening=True)),
        (200.0, reading(opening=False)),  # closed at once
        (260.0, reading(opening=True)),
        (439.0, reading(opening=True)),
        (440.0, reading(opening=True)),  # 180 s after the new start
    ]
    results = run(steps, SLOW, SEEN)
    assert [r.open for r in results] == [False, False, True, False, False, False, True]


def test_at_the_defaults_the_emitter_is_open_after_180_seconds_and_not_before() -> None:
    """D-35: the opening is 180 s by default (a thermal actuator's full stroke): the boundary is
    read at 179 s and at 180 s, and the request is the zone's own, whether open or not. A zone
    that opens after a closed first reading (closed at 0, then open from 60)."""
    steps = [
        (0.0, reading(demand=1.0, opening=False)),
        (60.0, reading(demand=1.0, opening=True)),
        (239.0, reading(demand=1.0, opening=True)),
        (240.0, reading(demand=1.0, opening=True)),
    ]
    results = run(steps, DEFAULT)
    assert [r.open for r in results] == [False, False, False, True]
    assert asks(results) == [1.0, 1.0, 1.0, 1.0]


def test_at_the_defaults_a_valve_open_at_the_first_reading_counts_at_once() -> None:
    """D-2, at the shipped delay: open at the first reading, open at once; the request is the
    same."""
    result = run([(0.0, reading(demand=1.0, opening=True))], DEFAULT)[0]
    assert (result.open, result.request) == (True, 1.0)


def test_at_the_defaults_pulses_shorter_than_180_seconds_never_open_the_zone() -> None:
    """Negative: a relay on for 120 s of each 300 s (a short cycle) never reaches 180 s: the zone
    asks (its demand is full) and is never counted. The first reading is a closed one (at 150 s of
    the cycle), so no pulse is read as a first reading."""
    results = run(
        series(
            3000,
            lambda t: reading(demand=1.0, cycle_s=300.0, opening=t % 300.0 < 120.0),
            start=150.0,
        ),
        DEFAULT,
    )
    assert results[0].opening_known is True
    assert results[0].state.seen is True
    assert not any(r.open for r in results)
    assert all(r.request == 1.0 for r in results)
    assert all(r.opening_known for r in results)


def test_a_relay_whose_first_reading_is_in_its_on_phase_is_counted_once_then_not() -> None:
    """The accepted price (§4.7): one pulse read as the first reading counts at once; the pulses
    after it, shorter than the delay, do not. The relay's OFF phase is long (a demand of 30 % on a
    300-s cycle: 210 s, over the delay), so the zone is not held through it (plan L)."""
    results = run(
        series(1800, lambda t: reading(demand=0.3, cycle_s=300.0, opening=t % 300.0 < 90.0)),
        DEFAULT,
    )
    assert [r.open for r in results[:3]] == [True, True, False]  # the on phase of the first cycle
    assert not any(r.open for r in results[3:])


@pytest.mark.parametrize("unknown", [None, "on", 1, 1.0, "true", 0, "", [True]])
def test_an_unknown_opening_is_not_open_and_is_not_known(unknown: object) -> None:
    """Negative: anything but ``True`` or ``False`` — None, text, a number — is unknown, which
    is never read as open."""
    result = run([(0.0, reading(opening=unknown, demand=1.0))])[0]
    assert result.open is False
    assert result.opening_known is False
    assert result.blocked is None


def test_an_unknown_opening_that_lasts_the_limit_restarts_the_delay() -> None:
    """§16.2: a gap of ``min(persist_s, OPENING_GAP_S)`` (here 120 s) clears the opening; it is
    judged at the first good reading too."""
    steps = [
        (0.0, reading(opening=True)),
        (60.0, reading(opening=None)),
        (180.0, reading(opening=True)),  # the gap lasted 120 s: the delay starts again
        (359.0, reading(opening=True)),
        (360.0, reading(opening=True)),
    ]
    assert [r.open for r in run(steps, SLOW, SEEN)] == [False, False, False, False, True]


def test_an_unknown_opening_shorter_than_the_limit_keeps_the_delay() -> None:
    """§16.2: the gap's time counts: the opening goes on from the kept start."""
    steps = [
        (0.0, reading(opening=True)),
        (60.0, reading(opening=None)),
        (119.0, reading(opening=True)),  # 59 s: kept, the start is still 0
        (179.0, reading(opening=True)),
        (180.0, reading(opening=True)),
    ]
    results = run(steps, SLOW, SEEN)
    assert [r.open for r in results] == [False, False, False, False, True]
    assert results[2].state.open_since == 0.0


# -- a short gap does not restart the opening (plan §16.2) -------------------------------------
#
# ``SLOW`` has a 180-s delay and a 300-s persistence: the gap limit is min(300, OPENING_GAP_S) =
# 120 s. A gap is an unknown opening or a whole zone unknown (stale, no data); its length is
# judged at every step of it and at the first good reading. ``SEEN`` carries a zone whose first
# reading is past, so that every opening waits.

OPEN = reading(opening=True)
NO_VERDICT = reading(opening=None)


def opened(
    steps: Sequence[tuple[float, ZoneInput]],
    params: ZoneParams = SLOW,
) -> list[bool]:
    return [result.open for result in run(steps, params, SEEN)]


def test_the_gap_limit_is_a_module_constant_of_two_minutes() -> None:
    assert zone_module.OPENING_GAP_S == 120.0


@pytest.mark.parametrize(
    ("gap_s", "kept"),
    [
        (1.0, True),
        (60.0, True),
        (119.0, True),
        (119.999, True),
        (120.0, False),
        (120.001, False),
        (121.0, False),
        (600.0, False),
    ],
    ids=["1s", "60s", "119s", "119_999s", "120s", "120_001s", "121s", "600s"],
)
def test_an_unknown_opening_keeps_the_delay_under_the_limit_and_clears_it_at_it(
    gap_s: float, kept: bool
) -> None:
    """A zone that served its delay and loses the verdict for ``gap_s``: under the limit it counts
    again at the first good reading; from the limit on it proves its opening again."""
    back = 250.0 + gap_s
    steps = [
        (0.0, OPEN),
        (200.0, OPEN),
        (250.0, NO_VERDICT),
        (back, OPEN),
        (back + 179.0, OPEN),
        (back + 180.0, OPEN),
    ]
    results = run(steps, SLOW, SEEN)
    assert results[1].open is True
    assert results[2].open is False  # during the gap the zone does not count
    expected = [True, True, True] if kept else [False, False, True]
    assert [r.open for r in results[3:]] == expected


def test_a_gap_is_judged_while_it_goes_on_not_only_when_it_ends() -> None:
    """Still unknown at the limit: the opening is already gone, whatever comes after."""
    steps = [
        (0.0, OPEN),
        (250.0, NO_VERDICT),
        (369.0, NO_VERDICT),  # 119 s
        (370.0, NO_VERDICT),  # 120 s
    ]
    results = run(steps, SLOW, SEEN)
    assert results[2].state.open_since == 0.0
    assert results[3].state.open_since is None
    assert all(r.open is False for r in results[1:])


def test_during_a_gap_the_request_goes_on_and_only_the_opening_is_missing() -> None:
    """The opening never changes the request: a full demand still asks, the zone just is not
    open, so the house will not count it."""
    steps = [(0.0, reading(demand=1.0)), (200.0, reading(demand=1.0))]
    steps += [(t, reading(demand=1.0, opening=None)) for t in (250.0, 300.0, 340.0)]
    results = run(steps, SLOW, SEEN)
    assert results[1].open is True
    for result in results[2:]:
        assert (result.request, result.reason) == (1.0, Reason.DEMAND)
        assert (result.open, result.opening_known) == (False, False)


def test_a_gap_that_ends_closed_does_not_count() -> None:
    """After a gap an emitter reported closed clears the opening at once, as it always did: the
    gap's kept start is worth nothing then."""
    steps = [
        (0.0, OPEN),
        (200.0, OPEN),
        (250.0, NO_VERDICT),
        (300.0, reading(opening=False)),
        (310.0, OPEN),
        (489.0, OPEN),
        (490.0, OPEN),
    ]
    results = run(steps, SLOW, SEEN)
    assert results[3].open is False
    assert results[3].state.open_since is None
    assert results[3].state.opening_unknown_since is None
    assert [r.open for r in results[4:]] == [False, False, True]  # 180 s after 310


def test_a_closed_emitter_without_a_gap_clears_the_opening_as_before() -> None:
    steps = [(0.0, OPEN), (200.0, OPEN), (210.0, reading(opening=False)), (220.0, OPEN)]
    results = run(steps, SLOW, SEEN)
    assert results[2].state.open_since is None
    assert results[3].open is False


def test_the_gap_field_is_set_kept_and_cleared_by_a_known_opening() -> None:
    assert ZoneState().opening_unknown_since is None
    steps = [
        (0.0, OPEN),
        (250.0, NO_VERDICT),
        (300.0, NO_VERDICT),
        (330.0, OPEN),
        (340.0, reading(opening=False)),
    ]
    results = run(steps, SLOW, SEEN)
    assert [r.state.opening_unknown_since for r in results] == [None, 250.0, 250.0, None, None]


def test_an_unknown_opening_then_a_stale_zone_is_one_gap() -> None:
    steps = [
        (0.0, OPEN),
        (200.0, OPEN),
        (250.0, NO_VERDICT),
        (300.0, reading(fresh=False)),
        (369.0, OPEN),  # 119 s since 250
    ]
    results = run(steps, SLOW, SEEN)
    assert results[3].state.opening_unknown_since == 250.0  # kept through both kinds
    assert results[3].open is False
    assert results[4].open is True
    late = run([*steps[:4], (370.0, OPEN)], SLOW, SEEN)
    assert late[4].open is False  # 120 s: one unbroken gap, not two short ones


def test_a_stale_zone_then_an_unknown_opening_is_one_gap() -> None:
    steps = [
        (0.0, OPEN),
        (200.0, OPEN),
        (250.0, reading(fresh=False)),
        (300.0, NO_VERDICT),
        (369.0, OPEN),
    ]
    results = run(steps, SLOW, SEEN)
    assert results[2].state.opening_unknown_since == 250.0
    assert results[3].state.opening_unknown_since == 250.0
    assert results[4].open is True
    late = run([*steps[:4], (370.0, OPEN)], SLOW, SEEN)
    assert late[4].open is False


def test_a_stale_zone_that_reports_its_emitter_closed_loses_the_opening_at_once() -> None:
    steps = [
        (0.0, OPEN),
        (200.0, OPEN),
        (250.0, reading(fresh=False, opening=False)),
        (260.0, OPEN),
        (439.0, OPEN),
        (440.0, OPEN),
    ]
    results = run(steps, SLOW, SEEN)
    assert results[2].state.open_since is None
    assert [r.open for r in results[3:]] == [False, False, True]


def test_a_stale_zone_that_reports_its_emitter_open_keeps_the_opening_for_a_short_gap() -> None:
    steps = [(0.0, OPEN), (200.0, OPEN), (250.0, reading(fresh=False)), (300.0, OPEN)]
    results = run(steps, SLOW, SEEN)
    assert results[2].state.open_since == 0.0
    assert results[2].open is False
    assert results[3].open is True


@pytest.mark.parametrize(
    ("persist_s", "limit_s"),
    [(0.0, 0.0), (60.0, 60.0), (100.0, 100.0), (120.0, 120.0), (300.0, 120.0), (1800.0, 120.0)],
    ids=["persist_0", "persist_60", "persist_100", "persist_120", "persist_300", "persist_1800"],
)
def test_the_gap_limit_is_the_smaller_of_the_persistence_and_two_minutes(
    persist_s: float, limit_s: float
) -> None:
    params = replace(SLOW, persist_s=persist_s)
    for gap_s, kept in ((limit_s - 1.0, True), (limit_s, False), (limit_s + 1.0, False)):
        if gap_s < 1.0 and kept:
            continue  # nothing shorter than a step to keep
        back = 250.0 + max(gap_s, 1.0)
        steps = [(0.0, OPEN), (200.0, OPEN), (250.0, NO_VERDICT), (back, OPEN)]
        assert opened(steps, params)[3] is kept, (persist_s, gap_s)


def test_with_no_persistence_every_gap_clears_the_opening() -> None:
    """As before: ``persist_s`` 0 — one unknown step is a gap of the limit."""
    params = replace(SLOW, persist_s=0.0)
    steps = [(0.0, OPEN), (200.0, OPEN), (250.0, NO_VERDICT), (251.0, OPEN), (430.0, OPEN)]
    results = run(steps, params, SEEN)
    assert results[2].state.open_since is None
    assert [r.open for r in results[3:]] == [False, False]
    assert run([*steps, (431.0, OPEN)], params, SEEN)[-1].open is True


def test_two_gaps_with_a_good_reading_between_them_are_two_short_gaps() -> None:
    """The limit is of one gap: 220 s of unknown opening in all, in two pieces of 110 s, keep it."""
    steps = [
        (0.0, OPEN),
        (200.0, OPEN),
        (250.0, NO_VERDICT),
        (360.0, OPEN),  # 110 s
        (370.0, NO_VERDICT),
        (480.0, OPEN),  # 110 s
    ]
    results = run(steps, SLOW, SEEN)
    assert [r.open for r in results] == [False, True, False, True, False, True]
    assert results[3].state.opening_unknown_since is None
    assert results[4].state.opening_unknown_since == 370.0  # its own start


def test_a_second_gap_that_reaches_the_limit_clears_what_the_first_kept() -> None:
    steps = [
        (0.0, OPEN),
        (200.0, OPEN),
        (250.0, NO_VERDICT),
        (300.0, OPEN),
        (310.0, NO_VERDICT),
        (430.0, OPEN),  # 120 s since 310
    ]
    results = run(steps, SLOW, SEEN)
    assert results[3].open is True
    assert results[5].open is False
    assert results[5].state.open_since == 430.0


def test_a_gap_before_the_delay_is_served_keeps_the_time_counted() -> None:
    """The gap's time counts: 100 s open, 60 s of gap, then the 20 s left make 180."""
    steps = [
        (0.0, OPEN),
        (100.0, OPEN),
        (110.0, NO_VERDICT),
        (170.0, OPEN),
        (179.0, OPEN),
        (180.0, OPEN),
    ]
    assert opened(steps) == [False, False, False, False, False, True]


@pytest.mark.parametrize(
    "wrong",
    [None, "on", "true", 1, 1.0, 0, "", [True], math.nan, math.inf],
    ids=["none", "on", "true", "one", "one_float", "zero", "empty", "list", "nan", "inf"],
)
def test_a_wrong_verdict_is_a_gap_and_never_an_opening(wrong: object) -> None:
    """Negative: anything but True or False is unknown, and a lasting one clears the opening."""
    short = [
        (0.0, OPEN),
        (200.0, OPEN),
        (250.0, reading(opening=wrong)),
        (300.0, reading(opening=wrong)),
        (340.0, OPEN),
    ]
    results = run(short, SLOW, SEEN)
    assert [r.open for r in results] == [False, True, False, False, True]
    assert all(r.opening_known is False for r in results[2:4])
    long = [*short[:4], (370.0, reading(opening=wrong)), (380.0, OPEN)]
    results = run(long, SLOW, SEEN)
    assert results[4].state.open_since is None
    assert results[5].open is False


def test_a_zone_that_never_gets_a_verdict_is_never_open() -> None:
    steps = series(3600, lambda t: reading(demand=1.0, opening=None))
    for result in run(steps, SLOW, SEEN):
        assert result.open is False
        assert result.request == 1.0


def test_an_opening_unknown_at_the_first_known_reading_has_nothing_to_keep() -> None:
    result = run([(0.0, NO_VERDICT)])[0]
    assert result.state.open_since is None
    assert result.state.seen is False
    assert result.open is False


@pytest.mark.parametrize(
    "block",
    [
        {"heating_allowed": False},
        {"window_open": True},
    ],
    ids=["zone_off", "window_open"],
)
def test_a_zone_off_or_with_its_window_open_in_a_gap_loses_the_opening_at_once(
    block: dict[str, Any],
) -> None:
    steps = [
        (0.0, OPEN),
        (200.0, OPEN),
        (250.0, NO_VERDICT),
        (260.0, replace(OPEN, **block)),
        (270.0, OPEN),
        (449.0, OPEN),
        (450.0, OPEN),
    ]
    results = run(steps, SLOW, SEEN)
    assert results[3].state.open_since is None
    assert results[3].state.opening_unknown_since is None
    assert [r.open for r in results[4:]] == [False, False, True]


def test_bad_parameters_or_no_clock_in_a_gap_lose_the_opening_at_once() -> None:
    state = run([(0.0, OPEN), (200.0, OPEN), (250.0, NO_VERDICT)], SLOW, SEEN)[-1].state
    assert state.open_since == 0.0
    bad = step_zone(state, OPEN, replace(SLOW, opening_s=math.nan), 260.0)
    assert bad.blocked is Block.BAD_PARAMS
    assert (bad.state.open_since, bad.state.opening_unknown_since) == (None, None)
    for now in (math.nan, math.inf, None, "0"):
        broken = step_zone(state, OPEN, SLOW, now)
        assert broken.blocked is Block.NO_CLOCK
        assert (broken.state.open_since, broken.state.opening_unknown_since) == (None, None)
        assert broken.state.seen is True


def test_a_clock_that_goes_back_in_a_gap_restarts_the_gap() -> None:
    steps = [
        (5000.0, OPEN),
        (5100.0, NO_VERDICT),
        (100.0, NO_VERDICT),  # the clock went back
    ]
    results = run(steps, SLOW, SEEN)
    assert results[2].state.opening_unknown_since == 100.0
    assert results[2].open is False
    cleared = run([*steps, (219.0, NO_VERDICT), (220.0, NO_VERDICT), (230.0, OPEN)], SLOW, SEEN)
    assert cleared[4].state.open_since is None  # 120 s from the new start
    assert cleared[5].open is False
    assert run([*steps, (230.0, OPEN), (409.0, OPEN)], SLOW, SEEN)[-1].open is False
    assert run([*steps, (230.0, OPEN), (410.0, OPEN)], SLOW, SEEN)[-1].open is True


def test_a_clock_that_goes_back_after_a_gap_never_leaves_a_start_in_the_future() -> None:
    steps = [(5000.0, OPEN), (5100.0, NO_VERDICT), (5110.0, OPEN), (100.0, OPEN)]
    results = run(steps, SLOW, SEEN)
    state = results[3].state
    assert state.open_since is None or state.open_since <= 100.0
    assert state.opening_unknown_since is None


def test_the_closed_emitter_is_known_and_not_open() -> None:
    result = run([(0.0, reading(opening=False))])[0]
    assert (result.open, result.opening_known) == (False, True)


def test_the_opening_does_not_change_the_request() -> None:
    """A zone asking through a closed or unknown phase still reports its request."""
    for opening in (False, None, "on"):
        full = run([(0.0, reading(demand=1.0, opening=opening))])[0]
        assert (full.request, full.reason, full.open) == (1.0, Reason.DEMAND, False)
    for opening in (False, None):
        half = run(
            [
                (0.0, reading(demand=0.4, opening=opening, cycle_s=600.0)),
                (600.0, reading(demand=0.4, opening=opening)),
            ],
            LAST,
        )[1]
        assert (half.request, half.reason, half.open) == (0.5, Reason.LASTING_DEMAND, False)


# -- the power criterion's demand ----------------------------------------------------------------


def power_of(*readings: ZoneInput, params: ZoneParams = P) -> list[float]:
    return [r.power_demand for r in run([(60.0 * i, g) for i, g in enumerate(readings)], params)]


# 0.125 K short, clear of the 0.1 K margin (21.0 − 20.9 is 0.10000000000000142 in floats: a case
# "at" that margin written so passes only by float error, C-17).
MARGIN = {"current": 20.875}


def test_a_zone_short_of_its_setpoint_by_the_margin_counts_its_demand() -> None:
    assert power_of(reading(demand=0.6, **MARGIN)) == [0.6]  # 0.125 K short
    assert power_of(reading(demand=0.6, current=20.91)) == [0.0]  # 0.09 K short
    assert power_of(reading(demand=0.6, current=21.0)) == [0.0]  # at its setpoint
    assert power_of(reading(demand=0.6, current=21.5)) == [0.0]  # warmer than its setpoint


def test_a_zone_exactly_at_the_power_margin_counts_its_demand() -> None:
    """Values exact in binary: the margin 0.125 K and a zone 0.125 K short — inclusive."""
    exact = replace(P, power_short_on_k=0.125)
    assert power_of(reading(demand=0.6, current=20.875), params=exact) == [0.6]
    assert power_of(reading(demand=0.6, current=20.9375), params=exact) == [0.0]  # 0.0625 K


def test_a_zone_counted_stays_counted_until_it_is_above_its_setpoint() -> None:
    results = power_of(
        reading(demand=0.6, **MARGIN),
        reading(demand=0.6, current=21.0),  # 0.0 K: still counted
        reading(demand=0.6, current=21.02),  # above: not counted
        reading(demand=0.6, current=20.95),  # 0.05 K: under the "on" margin, not counted again
        reading(demand=0.6, **MARGIN),
    )
    assert results == [0.6, 0.6, 0.0, 0.0, 0.6]


def test_the_power_margin_follows_its_parameters() -> None:
    wide = replace(P, power_short_on_k=0.5, power_short_off_k=0.2)
    results = power_of(
        reading(demand=0.6, current=20.7),  # 0.3 K: under the "on" margin
        reading(demand=0.6, current=20.5),  # 0.5 K: counted
        reading(demand=0.6, current=20.75),  # 0.25 K: held
        reading(demand=0.6, current=20.85),  # 0.15 K: under the "off" margin
        params=wide,
    )
    assert results == [0.0, 0.6, 0.6, 0.0]


def test_the_power_demand_does_not_depend_on_the_opening() -> None:
    """The house applies the opening; the zone reports the demand it would count."""
    assert power_of(reading(demand=0.6, opening=False, **MARGIN)) == [0.6]
    assert power_of(reading(demand=0.6, opening=None, **MARGIN)) == [0.6]


def test_an_unknown_shortfall_or_demand_counts_nothing() -> None:
    assert power_of(reading(demand=0.6, current=None)) == [0.0]
    assert power_of(reading(demand=0.6, target="21")) == [0.0]
    assert power_of(reading(demand=None, **MARGIN)) == [0.0]
    assert power_of(reading(demand=math.nan, **MARGIN)) == [0.0]
    results = power_of(
        reading(demand=0.6, **MARGIN),
        reading(demand=None, **MARGIN),
        reading(demand=0.6, **MARGIN),
    )
    assert results == [0.6, 0.0, 0.6]


@pytest.mark.parametrize(
    "changes",
    [
        {"heating_allowed": False},
        {"heating_allowed": None},
        {"window_open": True},
        {"window_open": None},
        {"fresh": False},
        {"fresh": None},
        {"demand": None, "current": None},
    ],
)
def test_a_blocked_zone_adds_no_power(changes: dict[str, Any]) -> None:
    """A zone that is off, has its window open, is stale or unknown counts nothing — though
    it may still be readable at the house (A's §13)."""
    given = reading(**{"demand": 0.6, "current": 20.5, **changes})
    result = step_zone(ZoneState(), given, P, 0.0)
    assert result.blocked is not None
    assert result.power_demand == 0.0


def test_wrong_parameters_or_clock_add_no_power() -> None:
    given = reading(demand=0.6, current=20.5)
    assert step_zone(ZoneState(), given, replace(P, weight=-1.0), 0.0).power_demand == 0.0
    assert step_zone(ZoneState(), given, P, math.nan).power_demand == 0.0


# -- the shortfall grades (information only) -----------------------------------------------------


def test_a_large_shortfall_held_five_minutes_is_grade_two_then_three_and_grade_two_asks() -> None:
    """Plan I §3: grade 2 (1 K held 300 s at the pinned draft) asks fully, as "very cold"; grade 3
    adds nothing to the request."""
    results = run(
        [
            (0.0, reading(current=19.9)),
            (300.0, reading(current=19.9)),
            (310.0, reading(current=18.9)),
            (610.0, reading(current=18.9)),
        ]
    )
    assert [r.grade for r in results] == [0, 2, 2, 3]
    assert asks(results) == [0.0, 1.0, 1.0, 1.0]
    assert [r.reason for r in results] == [
        Reason.NONE,
        Reason.VERY_COLD,
        Reason.VERY_COLD,
        Reason.VERY_COLD,
    ]


def test_grade_three_is_never_a_request_by_itself() -> None:
    """Grade 3 stays information (plan I §5.1): with it out of reach, every request and reason
    is the same; the full request comes from grade 2's shortfall, at its own 300 s."""
    results = run(series(1500, lambda t: reading(current=18.5)))
    assert all(r.grade in (0, 2, 3) for r in results)
    assert results[5].grade == 3
    assert all(r.request in (0.0, 0.5, 1.0) for r in results)
    assert results[4].request == 0.0
    assert results[4].grade == 0
    assert (results[5].request, results[5].reason) == (1.0, Reason.VERY_COLD)
    assert (results[20].request, results[20].reason) == (1.0, Reason.VERY_COLD)
    without_three = run(
        series(1500, lambda t: reading(current=18.5)), replace(P, level3_shortfall_k=5.0)
    )
    assert all(r.grade in (0, 2) for r in without_three)
    assert asks(without_three) == asks(results)
    assert [r.reason for r in without_three] == [r.reason for r in results]


def test_a_shortfall_of_half_a_kelvin_is_no_grade() -> None:
    results = run(series(1500, lambda t: reading(**COLD)))
    assert all(r.grade == 0 for r in results)


def test_a_grade_is_released_only_below_its_threshold_less_the_release() -> None:
    results = run(
        [
            (0.0, reading(current=19.9)),
            (300.0, reading(current=19.9)),
            (400.0, reading(current=20.25)),  # 0.75 K: within the release of 0.3 K, still 2
            (500.0, reading(current=20.35)),  # 0.65 K: released
        ]
    )
    assert [r.grade for r in results] == [0, 2, 2, 0]


def test_grade_three_falls_back_to_two_when_released() -> None:
    results = run(
        [
            (0.0, reading(current=18.9)),
            (300.0, reading(current=18.9)),
            (400.0, reading(current=19.5)),  # 1.5 K: under 2.0 less 0.3, over level 2
        ]
    )
    assert [r.grade for r in results] == [0, 3, 2]


def test_a_brief_dip_does_not_raise_the_grade() -> None:
    results = run(
        [
            (0.0, reading(current=19.5)),
            (299.0, reading(current=19.5)),
            (300.0, reading(current=21.0)),
        ]
    )
    assert [r.grade for r in results] == [0, 0, 0]


# -- the zone's known hard limits ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("changes", "block"),
    [
        ({"heating_allowed": False}, Block.ZONE_OFF),
        ({"window_open": True}, Block.WINDOW_OPEN),
        # a known limit wins over an unknown flag beside it (B-20)
        ({"heating_allowed": False, "window_open": None}, Block.ZONE_OFF),
        ({"heating_allowed": None, "window_open": True}, Block.WINDOW_OPEN),
        ({"heating_allowed": "off", "window_open": True}, Block.WINDOW_OPEN),
    ],
)
def test_a_known_limit_ends_the_request_at_once_and_clears_every_timer(
    changes: dict[str, Any], block: Block
) -> None:
    """Only ``heating_allowed is False`` is a zone that is off, only ``window_open is True`` a
    window that is open: never a request, the state cleared, and no wait carried over when the
    limit lifts."""
    short = reading(demand=1.0, current=18.0)
    results = run(
        [
            (0.0, short),
            (400.0, short),
            (500.0, replace(short, **changes)),
            (600.0, reading(demand=0.5, current=20.4)),
        ]
    )
    assert results[1].request == 1.0
    assert results[1].grade == 3
    assert results[2].request == 0.0
    assert results[2].blocked is block
    # the zone is known (fresh): every timer is cleared; only the first reading's mark is kept
    assert results[2].state == ZoneState(seen=True)
    assert results[3].request == 0.0
    assert results[3].waiting_s == 0.0
    assert results[3].blocked is None


UNKNOWN_FLAGS = [
    {"heating_allowed": None},
    {"heating_allowed": 1},
    {"heating_allowed": "heat"},
    {"window_open": None},
    {"window_open": "off"},
    {"window_open": 0},
    {"heating_allowed": None, "window_open": None},
]


@pytest.mark.parametrize("changes", UNKNOWN_FLAGS, ids=repr)
def test_an_unknown_mode_or_window_is_an_unknown_zone_not_a_zone_that_is_off(
    changes: dict[str, Any],
) -> None:
    """B-20: a mode or a window that is None or of the wrong type is as unknown as stale data:
    ``STALE``, nothing asked, not open, the state kept for less than ``persist_s``."""
    short = reading(demand=1.0, current=18.0)
    results = run(
        [(0.0, short), (400.0, short), (500.0, replace(short, **changes)), (560.0, short)]
    )
    gap = results[2]
    assert gap.blocked is Block.STALE
    assert (gap.request, gap.reason, gap.open, gap.grade) == (0.0, Reason.NONE, False, 0)
    assert gap.opening_known is True
    assert gap.state != ZoneState()
    assert gap.state.unknown_since == 500.0
    assert results[3].blocked is None
    assert (results[3].request, results[3].grade) == (1.0, 3)  # nothing was forgotten


@pytest.mark.parametrize("changes", UNKNOWN_FLAGS, ids=repr)
def test_an_unknown_flag_for_one_step_does_not_restart_the_bounded_wait(
    changes: dict[str, Any],
) -> None:
    """A window sensor reading None at 15 minutes: the zone still asks at 20."""
    results = by_time(
        series(1260, lambda t: reading(**{**COLD, **(changes if t == 900 else {})})), WAIT
    )
    assert results[900.0].blocked is Block.STALE
    assert all(results[t].request == 0.0 for t in times(1140))
    assert (results[1200.0].request, results[1200.0].reason) == (1.0, Reason.WAITED)


@pytest.mark.parametrize("changes", UNKNOWN_FLAGS, ids=repr)
def test_an_unknown_flag_for_the_persistence_starts_the_wait_afresh(
    changes: dict[str, Any],
) -> None:
    results = by_time(
        series(2160, lambda t: reading(**{**COLD, **(changes if 600 <= t <= 900 else {})})), WAIT
    )
    # cleared but for the clocks: the spell's start and the opening gap's start
    assert results[900.0].state == ZoneState(
        unknown_since=600.0, seen=True, opening_unknown_since=600.0
    )
    assert all(results[t].request == 0.0 for t in times(2100))
    assert results[2160.0].request == 1.0


@pytest.mark.parametrize("changes", UNKNOWN_FLAGS, ids=repr)
def test_an_unknown_flag_asks_nothing_and_adds_no_power(changes: dict[str, Any]) -> None:
    given = reading(**{"demand": 0.6, "current": 20.5, "opening": True, **changes})
    result = step_zone(ZoneState(), given, P, 0.0)
    assert result.blocked is Block.STALE
    assert (result.request, result.power_demand, result.open) == (0.0, 0.0, False)


@pytest.mark.parametrize(
    ("changes", "block"),
    [
        ({"heating_allowed": False}, Block.ZONE_OFF),
        ({"window_open": True}, Block.WINDOW_OPEN),
    ],
)
def test_a_blocked_zone_reports_nothing_asked_nothing_open(
    changes: dict[str, Any], block: Block
) -> None:
    for opening in (True, False, None):
        result = step_zone(
            ZoneState(waited=True, requesting=True),
            reading(demand=0.9, current=20.0, opening=opening, **changes),
            P,
            100.0,
        )
        assert result.blocked is block
        assert result.request == 0.0
        assert result.reason is Reason.NONE
        assert result.open is False
        assert result.opening_known is (opening is not None)
        assert (result.grade, result.power_demand, result.waiting_s) == (0, 0.0, 0.0)
        # every timer cleared; only the first reading's mark may be kept (set for an off zone)
        assert replace(result.state, seen=False) == ZoneState()
        if opening is not None:
            assert result.state == ZoneState(seen=True)


def test_wrong_parameters_end_the_request_and_clear_the_state() -> None:
    """Negative: a zone whose parameters are wrong asks for nothing and says so."""
    full = run([(0.0, reading(demand=1.0, current=15.0))], replace(P, request_off=0.99))[0]
    assert full.request == 0.0
    assert full.blocked is Block.BAD_PARAMS
    assert full.state == ZoneState()
    for bad in (
        replace(P, lasting="yes"),
        replace(P, persist_s=-1.0),
        replace(P, opening_s=math.nan),
    ):
        result = run([(0.0, reading(demand=1.0))], bad)[0]
        assert (result.request, result.blocked) == (0.0, Block.BAD_PARAMS)


@pytest.mark.parametrize("now", [math.nan, math.inf, -math.inf, "0", None, True, 10**400])
def test_a_wrong_clock_ends_the_request(now: Any) -> None:
    """Negative: without a usable time no timer can be trusted."""
    state = run([(0.0, reading(demand=1.0))])[0].state
    result = step_zone(state, reading(demand=1.0), P, now)
    assert result.request == 0.0
    assert result.blocked is Block.NO_CLOCK
    assert result.open is False
    assert result.state == ZoneState(seen=True)  # everything cleared but the first reading


def test_the_blocks_are_checked_in_the_contracts_order() -> None:
    """Mixed-up: every limit at once — the first of the list is the one reported."""
    everything = reading(
        heating_allowed=False, window_open=True, fresh=False, demand=None, current=None
    )
    bad = replace(P, weight=-1.0)
    assert step_zone(ZoneState(), everything, bad, math.nan).blocked is Block.BAD_PARAMS
    assert step_zone(ZoneState(), everything, P, math.nan).blocked is Block.NO_CLOCK
    assert step_zone(ZoneState(), everything, P, 0.0).blocked is Block.ZONE_OFF
    allowed = replace(everything, heating_allowed=True)
    assert step_zone(ZoneState(), allowed, P, 0.0).blocked is Block.WINDOW_OPEN
    shut = replace(allowed, window_open=False)
    assert step_zone(ZoneState(), shut, P, 0.0).blocked is Block.STALE
    assert step_zone(ZoneState(), replace(shut, fresh=True), P, 0.0).blocked is Block.NO_DATA


# -- unknown: stale, no data -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("changes", "block"),
    [
        ({"fresh": False}, Block.STALE),
        ({"fresh": 1}, Block.STALE),
        ({"fresh": None}, Block.STALE),
        ({"fresh": "yes"}, Block.STALE),
        ({"demand": None, "current": None}, Block.NO_DATA),
        ({"demand": None, "target": None}, Block.NO_DATA),
        ({"demand": math.nan, "current": "20"}, Block.NO_DATA),
        ({"demand": 45.0, "target": math.inf}, Block.NO_DATA),
        ({"demand": True, "current": None, "target": None}, Block.NO_DATA),
    ],
)
def test_an_unknown_zone_asks_nothing_at_once_and_is_not_open(
    changes: dict[str, Any], block: Block
) -> None:
    given = reading(**{"demand": 1.0, "current": 18.0, "opening": True, **changes})
    result = step_zone(ZoneState(), given, P, 0.0)
    assert result.blocked is block
    assert result.request == 0.0
    assert result.reason is Reason.NONE
    assert result.open is False
    assert result.opening_known is True
    assert (result.grade, result.power_demand, result.waiting_s) == (0, 0.0, 0.0)


def test_an_unknown_zone_reports_what_it_could_read() -> None:
    result = step_zone(ZoneState(), reading(fresh=False, demand=0.4, **COLD), P, 0.0)
    assert result.blocked is Block.STALE
    assert result.demand == 0.4
    assert result.shortfall == pytest.approx(0.5)


def test_a_short_stale_gap_keeps_the_wait() -> None:
    """A 60-s gap at 600 inside a 0.5 K wait: the zone asks nothing that step and still asks at
    1200 (the timer kept)."""
    results = by_time(series(1200, lambda t: reading(fresh=t != 600, **COLD)), WAIT)
    assert results[600.0].blocked is Block.STALE
    assert results[600.0].request == 0.0
    assert results[600.0].state.cold_since == 0.0
    assert results[600.0].state.unknown_since == 600.0
    assert results[660.0].state.unknown_since is None
    assert all(results[t].request == 0.0 for t in times(1140))
    assert (results[1200.0].request, results[1200.0].reason) == (1.0, Reason.WAITED)


def test_a_stale_step_inside_a_lasting_window_does_not_restart_it() -> None:
    results = by_time(
        series(3000, lambda t: reading(fresh=t != 1320, demand=0.40, cycle_s=3000.0)), LAST
    )
    assert results[1320.0].blocked is Block.STALE
    assert all(results[t].request == 0.0 for t in times(2940))
    assert results[3000.0].request == 0.5


def test_a_stale_spell_of_five_minutes_starts_the_wait_again() -> None:
    results = by_time(series(2160, lambda t: reading(fresh=not 600 <= t <= 900, **COLD)), WAIT)
    assert results[900.0].state == ZoneState(
        unknown_since=600.0, seen=True, opening_unknown_since=600.0
    )
    assert all(results[t].request == 0.0 for t in times(2100))
    assert results[2160.0].request == 1.0


def test_a_stale_spell_just_under_the_persistence_keeps_the_wait() -> None:
    steps = [
        *series(840, lambda t: reading(fresh=not 600 <= t <= 840, **COLD)),
        (1200.0, reading(**COLD)),
    ]
    results = run(steps, WAIT)
    assert results[-1].request == 1.0  # unknown for 240 s: the wait kept


def test_with_a_delay_a_short_gap_keeps_the_opening_and_a_long_one_restarts_it() -> None:
    """§16.2: a 60-s gap keeps the opening, so the zone that had served its delay counts again at
    the first good reading; one that lasts 120 s restarts it (with a zero delay it costs
    nothing)."""
    short = by_time(series(540, lambda t: reading(fresh=t != 240, opening=True)), SLOW)
    assert short[0.0].open is True  # the first reading (G), used up at once
    assert short[180.0].open is True
    assert short[240.0].open is False  # during the gap the zone does not count
    assert [short[t].open for t in (300.0, 360.0, 420.0)] == [True, True, True]
    long = by_time(series(600, lambda t: reading(fresh=not 240 <= t <= 300, opening=True)), SLOW)
    assert [long[t].open for t in (240.0, 300.0)] == [False, False]
    assert [long[t].open for t in (360.0, 420.0, 480.0)] == [False, False, False]
    assert long[540.0].open is True  # 180 s after the first good reading
    free = by_time(series(540, lambda t: reading(fresh=not 240 <= t <= 300, opening=True)), P)
    assert free[360.0].open is True


def test_with_no_persistence_every_gap_clears_the_zone() -> None:
    no_wait = replace(WAIT, persist_s=0.0)
    results = by_time(series(1860, lambda t: reading(fresh=t != 600, **COLD)), no_wait)
    assert results[600.0].state == ZoneState(
        unknown_since=600.0, seen=True, opening_unknown_since=600.0
    )
    assert results[1200.0].request == 0.0
    assert results[1800.0].request == 0.0
    assert results[1860.0].request == 1.0


# -- a stale spell, then one signal unknown: one clock per signal (B-22) ---------------------------


def test_a_stale_spell_then_a_demand_gap_is_one_unknown_spell_for_the_demand() -> None:
    """A request held (``requesting``), stale from 0 to 290 (under the persistence), fresh with the
    demand unknown from 300 to 590: the demand has been unknown since 0, so its rules were reset
    at 300 — a demand of 0.5 at 600 is not a held request."""
    held = ZoneState(requesting=True)
    state = held
    asked = {}
    steps = [
        *((t, reading(fresh=False, demand=0.95)) for t in (0.0, 100.0, 200.0, 290.0)),
        *((t, reading(demand=None)) for t in (300.0, 400.0, 500.0, 590.0)),
        (600.0, reading(demand=0.5)),
    ]
    for now, given in steps:
        result = step_zone(state, given, FULL_ONLY, now)
        state = result.state
        asked[now] = result
    assert asked[290.0].state.requesting is True  # kept through the spell
    assert asked[290.0].blocked is Block.STALE
    assert asked[300.0].request == 0.0
    assert asked[300.0].state.requesting is False  # reset: 300 s of unknown demand since 0
    assert asked[600.0].request == 0.0
    assert asked[600.0].reason is Reason.NONE


def test_a_demand_gap_alone_is_kept_under_the_persistence_the_stale_spell_not_adding() -> None:
    """Control: the same without the stale spell — demand unknown from 300 to 590 only: still
    kept at 590 and the held request survives (a demand of 0.5 at 600 is ``DEMAND``)."""
    state = ZoneState(requesting=True)
    for now in (300.0, 400.0, 500.0, 590.0):
        state = step_zone(state, reading(demand=None), FULL_ONLY, now).state
    result = step_zone(state, reading(demand=0.5), FULL_ONLY, 600.0)
    assert (result.request, result.reason) == (1.0, Reason.DEMAND)


def test_a_stale_spell_then_a_long_shortfall_gap_restarts_the_wait() -> None:
    """Stale from 60 to 240, the temperature unknown from 300 to 420 (fresh): the temperature has
    been unknown since 60, so at 360 the wait's state is reset and it starts afresh at 480 — it
    asks at 1680 and not at 1200."""

    def make(t: float) -> ZoneInput:
        return reading(fresh=not 60 <= t <= 240, current=None if 300 <= t <= 420 else 20.5)

    results = by_time(series(1680, make), WAIT)
    assert results[240.0].blocked is Block.STALE
    assert all(results[t].request == 0.0 for t in times(1620))
    assert results[1200.0].request == 0.0
    assert (results[1680.0].request, results[1680.0].reason) == (1.0, Reason.WAITED)


def test_a_stale_spell_then_a_short_shortfall_gap_keeps_the_wait() -> None:
    """Control: stale from 60 to 240, the temperature unknown at 300 only: 240 s since 60, under
    the persistence — the wait is kept and asks at 1200."""

    def make(t: float) -> ZoneInput:
        return reading(fresh=not 60 <= t <= 240, current=None if t == 300 else 20.5)

    results = by_time(series(1260, make), WAIT)
    assert results[1200.0].request == 1.0


def test_the_signal_clocks_are_set_by_a_whole_zone_spell() -> None:
    stale = run([(0.0, reading(fresh=False)), (60.0, reading(fresh=False))], WAIT)[-1].state
    assert stale.unknown_since == 0.0
    assert stale.demand_unknown_since == 0.0
    assert stale.shortfall_unknown_since == 0.0


def _from(state: ZoneState, steps: Sequence[tuple[float, ZoneInput]]) -> dict[float, ZoneResult]:
    """The steps in turn from a given state, keyed by time."""
    out = {}
    for now, given in steps:
        result = step_zone(state, given, WAIT, now)
        state = result.state
        out[now] = result
    return out


def test_a_signal_unknown_before_a_stale_spell_is_reset_when_its_own_clock_runs_out() -> None:
    """The temperature unknown from 0 (fresh, the demand known), the zone stale from 200: at 300
    the zone's spell is 100 s but the temperature has been unknown for 300 s, so the wait that was
    running (``waited``, begun long ago) is reset. At 360, 0.6 K short, it does not ask at once —
    kept, it would."""
    state = ZoneState(waited=True, cold_since=-5000.0)
    unknown_first = _from(
        state,
        [
            (0.0, reading(current=None)),
            (100.0, reading(current=None)),
            (200.0, reading(fresh=False, current=None)),
            (300.0, reading(fresh=False, current=None)),
            (360.0, reading(current=20.4)),
        ],
    )
    assert unknown_first[200.0].state.waited is True  # kept: 200 s of unknown temperature
    assert unknown_first[300.0].blocked is Block.STALE
    assert unknown_first[300.0].state.waited is False
    assert unknown_first[300.0].state.cold_since is None
    assert unknown_first[360.0].request == 0.0
    assert unknown_first[360.0].state.waited is False
    assert unknown_first[360.0].waiting_s == 0.0  # the wait starts afresh at 360


def test_the_same_stale_spell_after_a_known_temperature_keeps_the_wait() -> None:
    """Control: the temperature known up to the stale spell — 100 s of spell, 100 s of unknown
    temperature in all — the wait is kept and the zone asks at once at 360."""
    state = ZoneState(waited=True, cold_since=-5000.0)
    known_first = _from(
        state,
        [
            (0.0, reading(current=20.4)),
            (100.0, reading(current=20.4)),
            (200.0, reading(fresh=False, current=20.4)),
            (300.0, reading(fresh=False, current=20.4)),
            (360.0, reading(current=20.4)),
        ],
    )
    assert known_first[300.0].state.waited is True
    assert (known_first[360.0].request, known_first[360.0].reason) == (1.0, Reason.WAITED)


def test_a_demand_unknown_before_a_stale_spell_is_reset_when_its_own_clock_runs_out() -> None:
    """The demand side of the same: a held demand request (``requesting``), the demand unknown
    from 0, the zone stale from 200; at 300 the demand has been unknown for 300 s and its rules are
    reset — a demand of 0.5 at 360 is not a held request."""
    state = ZoneState(requesting=True)
    unknown_first = _from(
        state,
        [
            (0.0, reading(demand=None)),
            (100.0, reading(demand=None)),
            (200.0, reading(fresh=False, demand=None)),
            (300.0, reading(fresh=False, demand=None)),
            (360.0, reading(demand=0.5)),
        ],
    )
    assert unknown_first[200.0].state.requesting is True
    assert unknown_first[300.0].state.requesting is False
    assert unknown_first[360.0].request == 0.0
    known_first = _from(
        state,
        [
            (0.0, reading(demand=0.5)),
            (200.0, reading(fresh=False, demand=0.5)),
            (300.0, reading(fresh=False, demand=0.5)),
            (360.0, reading(demand=0.5)),
        ],
    )
    assert (known_first[360.0].request, known_first[360.0].reason) == (1.0, Reason.DEMAND)


# -- the lasting demand with no known time ---------------------------------------------------------


def test_a_window_with_no_known_time_keeps_the_lasting_state() -> None:
    """Demand 0.4 opens the window at 0, the demand is unknown at 0 again (nothing counted), a
    known demand at the window's end: no known time, so ``lasting`` is kept — on stays on, off
    stays off — and a new window starts."""
    for lasting_before, expected in ((True, 0.5), (False, 0.0)):
        state = ZoneState(lasting=lasting_before)
        first = step_zone(state, lread(0.4), LAST, 0.0)
        assert first.request == (0.5 if lasting_before else 0.0)
        second = step_zone(first.state, lread(None), LAST, 0.0)
        assert second.request == 0.0  # the unknown demand asks nothing
        third = step_zone(second.state, lread(0.4), LAST, 3000.0)
        assert third.request == expected
        assert third.state.lasting is lasting_before


def test_without_the_gap_the_same_window_turns_the_lasting_demand_on() -> None:
    first = step_zone(ZoneState(), lread(0.4), LAST, 0.0)
    second = step_zone(first.state, lread(0.4), LAST, 3000.0)
    assert (second.request, second.reason) == (0.5, Reason.LASTING_DEMAND)


# -- wrong input ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "demand", [math.nan, math.inf, -math.inf, -0.01, 1.01, 45.0, "0.9", True, False, 10**400]
)
def test_a_wrong_demand_is_unknown_never_a_full_valve(demand: object) -> None:
    """Negative: a percentage passed as 45 (not 0.45) must not read as a wide-open valve; and no
    lasting demand builds on it."""
    results = run(series(3000, lambda t: reading(demand=demand, cycle_s=3000.0)), LAST)
    assert all(r.demand is None for r in results)
    assert all(r.request == 0.0 for r in results)
    assert all(r.blocked is None for r in results)  # the temperatures still serve the wait


@pytest.mark.parametrize(
    "value", [math.nan, -math.inf, math.inf, -60.0, 75.0, "20", None, False, True, 10**400]
)
def test_a_wrong_temperature_gives_no_shortfall(value: object) -> None:
    for field in ("current", "target"):
        results = run(series(1500, lambda t, f=field: reading(**{f: value}, demand=1.0)))
        assert all(r.shortfall is None for r in results)
        assert all(r.request == 1.0 and r.reason is Reason.DEMAND for r in results)  # valve asks
        assert all(r.power_demand == 0.0 for r in results)
        assert all(r.grade == 0 for r in results)


@pytest.mark.parametrize("value", [math.nan, -60.0, 75.0, "20", None, False, 10**400])
def test_a_wrong_temperature_starts_no_wait_and_no_partial_request(value: object) -> None:
    for field in ("current", "target"):
        results = run(series(1500, lambda t, f=field: reading(**{f: value})))
        assert all(r.request == 0.0 and r.blocked is None for r in results)


def test_swapped_temperatures_are_no_shortfall() -> None:
    """Negative: the setpoint below the zone's temperature is a warm zone, not a cold one."""
    result = run([(0.0, reading(current=23.0, target=19.0))])[0]
    assert result.shortfall == pytest.approx(-4.0)
    assert result.request == 0.0
    assert result.power_demand == 0.0


def test_the_temperature_limits_are_inclusive() -> None:
    assert run([(0.0, reading(current=LOWEST_C, target=21.0))])[0].shortfall == pytest.approx(61.0)
    assert run([(0.0, reading(current=20.0, target=HIGHEST_C))])[0].shortfall == pytest.approx(40.0)
    assert run([(0.0, reading(current=LOWEST_C - 0.1, target=21.0))])[0].shortfall is None
    assert run([(0.0, reading(current=20.0, target=HIGHEST_C + 0.1))])[0].shortfall is None


# -- the clock goes back ---------------------------------------------------------------------------


def test_a_clock_that_goes_back_restarts_the_wait() -> None:
    """Never a negative wait and never an instant request."""
    results = run(
        [
            (5000.0, reading(**COLD)),
            (100.0, reading(**COLD)),
            (1299.0, reading(**COLD)),
            (1300.0, reading(**COLD)),
        ],
        WAIT,
    )
    assert asks(results) == [0.0, 0.0, 0.0, 1.0]
    assert results[1].waiting_s == 0.0


def test_a_clock_that_goes_back_restarts_the_dip() -> None:
    """The dip begun at 5000 restarts at 100 and holds 300 s at 400, restarting the wait: it does
    not ask at 1200 (the first wait's end) but 1200 s after 460."""
    steps = [
        (0.0, reading(**COLD)),
        (5000.0, reading(current=20.6)),
        *series(400, lambda t: reading(current=20.6), start=100),
        *series(1660, lambda t: reading(**COLD), start=460),
    ]
    results = run(steps, WAIT)
    asked = [(now, r.request) for (now, _), r in zip(steps, results, strict=True) if now >= 460]
    assert all(request == 0.0 for now, request in asked if now < 1660)
    assert asked[-1] == (1660.0, 1.0)


def test_a_clock_that_goes_back_restarts_the_release() -> None:
    steps = [
        *series(1200, lambda t: reading(**COLD)),
        (5000.0, reading(**DIP)),
        *series(400, lambda t: reading(**DIP), start=100),
    ]
    results = run(steps, WAIT)
    assert results[20].request == 1.0
    assert results[21].request == 1.0  # at 5000 the release only begins
    after = {now: r.request for (now, _), r in zip(steps[22:], results[22:], strict=True)}
    assert after[340.0] == 1.0
    assert after[400.0] == 0.0  # 300 s after the restart at 100


def test_a_clock_that_goes_back_restarts_the_lasting_window() -> None:
    steps = [
        (5000.0, reading(demand=0.4, cycle_s=3000.0)),
        *series(3100, lambda t: reading(demand=0.4, cycle_s=3000.0), start=100),
    ]
    results = run(steps, LAST)
    by_now = {now: r for (now, _), r in zip(steps[1:], results[1:], strict=True)}
    assert results[0].request == 0.0
    assert by_now[3040.0].request == 0.0
    assert (by_now[3100.0].request, by_now[3100.0].reason) == (0.5, Reason.LASTING_DEMAND)


def test_a_clock_that_goes_back_restarts_the_moderate_shortfall() -> None:
    steps = [
        (5000.0, reading(**MODERATE)),
        *series(400, lambda t: reading(**MODERATE), start=100),
    ]
    results = run(steps, PART)
    by_now = {now: r for (now, _), r in zip(steps[1:], results[1:], strict=True)}
    assert by_now[340.0].request == 0.0
    assert by_now[400.0].request == 0.5


def test_a_clock_that_goes_back_restarts_the_delay_of_the_opening() -> None:
    steps = [
        (5000.0, reading(opening=True)),
        *series(280, lambda t: reading(opening=True), start=100),
    ]
    results = run(steps, SLOW, SEEN)
    assert [r.open for r in results] == [False, False, False, False, True]


def test_a_clock_that_goes_back_restarts_an_unknown_spell() -> None:
    steps = [
        (5000.0, reading(fresh=False)),
        *series(400, lambda t: reading(fresh=False), start=100),
    ]
    results = run(steps, WAIT)
    assert results[1].state.unknown_since == 100.0
    # a whole-zone spell counts for both signals (B-22): their clocks restart with it
    assert results[1].state.demand_unknown_since == 100.0
    assert results[1].state.shortfall_unknown_since == 100.0
    assert results[1].state.opening_unknown_since == 100.0  # the gap's start follows the clock
    assert results[-1].state == ZoneState(
        unknown_since=100.0, opening_unknown_since=100.0
    )  # 300 s at 400: cleared, the starts kept
    assert all(r.request == 0.0 for r in results)


def test_a_clock_that_goes_back_restarts_a_signals_unknown_spell() -> None:
    demand = run([(5000.0, reading(demand=None)), (100.0, reading(demand=None))], WAIT)
    assert demand[1].state.demand_unknown_since == 100.0
    short = run([(5000.0, reading(current=None)), (100.0, reading(current=None))], WAIT)
    assert short[1].state.shortfall_unknown_since == 100.0


def test_a_clock_that_goes_back_never_gives_a_negative_wait() -> None:
    results = run(
        [(500.0, reading(**COLD)), (400.0, reading(**COLD)), (300.0, reading(**COLD))], WAIT
    )
    assert all(r.waiting_s >= 0.0 for r in results)
    assert all(r.request == 0.0 for r in results)


# -- never crashes, never decides wrong ----------------------------------------------------------

ODD = {
    "heating_allowed": [True, False, None, 1, "yes"],
    "window_open": [False, True, None, 0, "off"],
    "fresh": [True, False, None, 1],
    "demand": [0.0, 0.3, 0.95, 1.0, None, math.nan, math.inf, -1.0, 45.0, "0.5", True, 10**400],
    "current": [21.0, 20.0, 20.5, None, math.nan, -math.inf, 75.0, "20", False, -(10**400)],
    "target": [21.0, 22.0, None, math.nan, "21", True],
    "opening": [True, False, None, 1, "on", 0.5],
    "cycle_s": [600.0, 3000.0, None, 0, math.nan, "x", True, 59, 1e9, 10**400],
}


def test_whatever_it_is_given_a_zone_decides_nothing_wrong() -> None:
    """A seeded sample of odd inputs through six steps each, with the state carried over and the
    clock now and then going back: no crash, and the request obeys the contract's invariants."""
    rng = random.Random(20261217)
    for _ in range(1500):
        state = ZoneState()
        now = 1000.0
        for _step in range(6):
            given = ZoneInput(**{name: rng.choice(values) for name, values in ODD.items()})
            now += rng.choice([60.0, 60.0, 300.0, 1500.0, -600.0])
            previous = state
            result = step_zone(state, given, P, now)
            state = result.state
            assert result.request in (0.0, 0.5, 1.0)
            assert isinstance(result.reason, Reason)
            assert (result.request == 0.0) is (result.reason is Reason.NONE)
            assert result.waiting_s >= 0.0
            assert 0.0 <= result.power_demand <= 1.0
            assert result.grade in (0, 2, 3)
            assert result.opening_known is (given.opening is True or given.opening is False)
            # G: the first reading's mark only ever goes up, through every kind of step
            assert isinstance(result.state.seen, bool)
            assert result.state.seen or not previous.seen
            if result.state.seen and not previous.seen:
                # it is set by a known zone: heating with data, or off, or with its window open
                assert result.blocked in (None, Block.ZONE_OFF, Block.WINDOW_OPEN)
                if result.blocked is None:
                    assert given.fresh is True
                    assert result.opening_known is True
            if result.blocked in (Block.STALE, Block.NO_DATA, Block.BAD_PARAMS, Block.NO_CLOCK):
                assert result.state.seen is previous.seen
            if given.opening is not True:
                assert result.open is False
            if result.blocked is not None:
                assert result.request == 0.0
                assert result.open is False
                assert result.power_demand == 0.0
                assert result.grade == 0
            if result.request > 0.0:
                assert given.heating_allowed is True
                assert given.window_open is False
                assert given.fresh is True
            if result.power_demand > 0.0:
                assert result.demand is not None
                assert result.shortfall is not None
            if result.reason is Reason.DEMAND:
                assert result.demand is not None
            if result.reason in (Reason.WAITED, Reason.PARTIAL_SHORTFALL):
                assert result.shortfall is not None
            if result.reason in (Reason.LASTING_DEMAND, Reason.PARTIAL_SHORTFALL):
                assert result.request == 0.5
            if result.reason in (Reason.DEMAND, Reason.WAITED):
                assert result.request == 1.0


# -- purity ----------------------------------------------------------------------------------------


def test_the_input_and_the_state_are_never_changed() -> None:
    given = reading(demand=1.0, current=19.9)
    state = run([(0.0, given), (300.0, given)])[-1].state
    before = (replace(given), replace(state))
    step_zone(state, given, P, 360.0)
    step_zone(state, given, P, 360.0)
    assert (given, state) == before


def test_the_same_step_gives_the_same_result() -> None:
    given = reading(demand=0.4, current=20.6, cycle_s=3000.0)
    state = run(series(1200, lambda t: given), P)[-1].state
    assert step_zone(state, given, P, 1260.0) == step_zone(state, given, P, 1260.0)


# -- G: the zone's first reading ("seen") ------------------------------------------------------
#
# The first time a zone is KNOWN since the plugin started — heating with a demand or a shortfall and
# a known opening, or off, or its window open — an open valve counts as open at once (D-2); later
# openings wait ``opening_s``. Once per zone: it survives a gap, off, the window, bad parameters and
# no clock; only a fresh ``ZoneState()`` (the plugin's own start) forgets it. A zone that is off or
# has its window open only sets ``seen``. ``reading()`` has the emitter open and a 600-s cycle.

SEEN = ZoneState(seen=True)
"""A zone that has been known once: its valve has to open for ``opening_s`` like any later one."""
FIRST = replace(P, opening_s=180.0)
"""A long delay, so that "at once" cannot be read as "after the delay"."""


def test_the_state_carries_seen_and_no_settling() -> None:
    names = [f.name for f in dataclasses.fields(ZoneState)]
    assert "seen" in names
    assert "settled_since" not in names
    assert ZoneState().seen is False
    assert not any(hasattr(ZoneState(), gone) for gone in ("settled", "settled_since"))
    assert "settled" not in [f.name for f in dataclasses.fields(ZoneResult)]
    for gone in ("settle_hold",):
        assert not hasattr(zone_module, gone)
    assert not hasattr(zone_module, "_settled")


def test_a_zone_first_known_with_its_valve_open_is_open_at_once() -> None:
    result = run([(0.0, reading(demand=1.0, opening=True))], FIRST)[0]
    assert (result.open, result.opening_known) == (True, True)
    assert result.request == 1.0
    assert result.state.seen is True


def test_a_zone_first_known_late_is_open_at_once_too() -> None:
    """Hours after the start: still its first reading (§4.7, accepted), and a whole number of
    seconds so that the opening is exact."""
    result = run([(7200.0, reading(demand=1.0, opening=True))], FIRST)[0]
    assert result.open is True
    assert result.state.seen is True


def test_a_first_reading_with_a_closed_valve_waits_the_delay_when_it_opens() -> None:
    steps = [
        (0.0, reading(opening=False)),
        (60.0, reading(opening=True)),
        (239.0, reading(opening=True)),
        (240.0, reading(opening=True)),
    ]
    results = run(steps, FIRST)
    assert [r.open for r in results] == [False, False, False, True]
    assert results[0].state.seen is True


def test_the_first_reading_is_used_once_per_zone() -> None:
    """Open at once, closed, open again: the second opening waits ``opening_s``."""
    steps = [
        (0.0, reading(opening=True)),
        (60.0, reading(opening=False)),
        (120.0, reading(opening=True)),
        (299.0, reading(opening=True)),
        (300.0, reading(opening=True)),
    ]
    assert [r.open for r in run(steps, FIRST)] == [True, False, False, False, True]


def test_an_off_zone_uses_the_first_reading_up() -> None:
    """§4.7: an off zone's reading counts as the first one; switched on later its valve really has
    to open first."""
    steps = [
        (0.0, reading(heating_allowed=False, opening=False)),
        (60.0, reading(opening=True)),
        (239.0, reading(opening=True)),
        (240.0, reading(opening=True)),
    ]
    results = run(steps, FIRST)
    assert results[0].blocked is Block.ZONE_OFF
    assert results[0].state.seen is True
    assert [r.open for r in results[1:]] == [False, False, True]


def test_a_zone_with_its_window_open_uses_the_first_reading_up_too() -> None:
    steps = [
        (0.0, reading(window_open=True, opening=False)),
        (60.0, reading(opening=True)),
        (239.0, reading(opening=True)),
        (240.0, reading(opening=True)),
    ]
    results = run(steps, FIRST)
    assert results[0].blocked is Block.WINDOW_OPEN
    assert results[0].state.seen is True
    assert [r.open for r in results[1:]] == [False, False, True]


@pytest.mark.parametrize("opening", [None, "on", 1, 0, 1.0, []], ids=repr)
def test_a_first_reading_with_an_unknown_opening_is_not_a_first_reading(opening: object) -> None:
    """An asking zone whose opening is unknown leaves ``seen`` False; once the valve is read open,
    that is the first reading and counts at once."""
    steps = [
        (0.0, reading(demand=1.0, opening=opening)),
        (60.0, reading(demand=1.0, opening=opening)),
        (120.0, reading(demand=1.0, opening=True)),
    ]
    results = run(steps, FIRST)
    assert [r.open for r in results] == [False, False, True]
    assert [r.opening_known for r in results] == [False, False, True]
    assert [r.state.seen for r in results] == [False, False, True]


@pytest.mark.parametrize(
    "gap",
    [
        {"fresh": False},
        {"fresh": None},
        {"heating_allowed": None},
        {"window_open": None},
        {"demand": None, "current": None},
        {"demand": math.nan, "target": None},
    ],
    ids=repr,
)
def test_a_zone_that_is_not_known_has_not_been_seen(gap: dict[str, Any]) -> None:
    """Negative: stale, no data, an unknown mode or window: nothing is used up. The step after
    that, valve open, is the first reading."""
    steps = [
        (0.0, reading(**gap)),
        (60.0, reading(**gap)),
        (120.0, reading(opening=True)),
    ]
    results = run(steps, FIRST)
    assert [r.state.seen for r in results] == [False, False, True]
    assert results[2].open is True


@pytest.mark.parametrize("seconds", [60.0, 120.0, 299.0, 300.0, 301.0, 3600.0])
def test_seen_is_kept_through_a_gap_of_any_length(seconds: float) -> None:
    """A gap of ``OPENING_GAP_S`` or more clears the opening — and in every case the zone has been
    seen: its next opening waits ``opening_s``. (Shorter gaps keep the opening: see the gap
    tests.)"""
    steps = [
        (0.0, reading(opening=True)),
        (60.0, reading(fresh=False)),
        (61.0 + seconds, reading(fresh=False)),
        (120.0 + seconds, reading(opening=True)),
        (299.0 + seconds, reading(opening=True)),
        (300.0 + seconds, reading(opening=True)),
    ]
    results = run(steps, FIRST)
    assert results[0].open is True
    assert results[1].state.seen is True
    assert results[2].state.seen is True
    assert [r.open for r in results[3:]] == [False, False, True]


@pytest.mark.parametrize(
    "changes", [{"heating_allowed": False}, {"window_open": True}], ids=["off", "window"]
)
def test_seen_is_kept_through_off_and_window(changes: dict[str, Any]) -> None:
    steps = [
        (0.0, reading(opening=True)),
        (60.0, reading(opening=True, **changes)),
        (120.0, reading(opening=True)),
        (299.0, reading(opening=True)),
        (300.0, reading(opening=True)),
    ]
    results = run(steps, FIRST)
    assert results[1].state.seen is True
    assert results[1].blocked in (Block.ZONE_OFF, Block.WINDOW_OPEN)
    assert [r.open for r in results[2:]] == [False, False, True]


def test_seen_is_kept_through_bad_parameters() -> None:
    bad = replace(FIRST, request_off=0.99)
    state = run([(0.0, reading(opening=True))], FIRST)[0].state
    assert state.seen is True
    blocked = step_zone(state, reading(opening=True), bad, 60.0)
    assert blocked.blocked is Block.BAD_PARAMS
    assert blocked.state.seen is True
    assert blocked.open is False
    again = step_zone(blocked.state, reading(opening=True), FIRST, 120.0)
    assert again.open is False  # waits opening_s: the first reading is gone
    assert step_zone(again.state, reading(opening=True), FIRST, 299.0).open is False
    assert step_zone(again.state, reading(opening=True), FIRST, 300.0).open is True


@pytest.mark.parametrize("now", [math.nan, math.inf, -math.inf, "0", None, True, 10**400])
def test_seen_is_kept_through_no_clock(now: Any) -> None:
    state = run([(0.0, reading(opening=True))], FIRST)[0].state
    blocked = step_zone(state, reading(opening=True), FIRST, now)
    assert blocked.blocked is Block.NO_CLOCK
    assert blocked.state.seen is True
    assert blocked.open is False


def test_bad_parameters_or_no_clock_before_the_first_reading_do_not_use_it_up() -> None:
    bad = replace(FIRST, request_off=0.99)
    blocked = step_zone(ZoneState(), reading(opening=True), bad, 0.0)
    assert blocked.state.seen is False
    no_clock = step_zone(ZoneState(), reading(opening=True), FIRST, math.nan)
    assert no_clock.state.seen is False
    first = step_zone(no_clock.state, reading(opening=True), FIRST, 60.0)
    assert first.open is True


def test_a_fresh_state_is_a_new_plugin_start_and_forgets_it() -> None:
    state = run([(0.0, reading(opening=True))], FIRST)[0].state
    assert state.seen is True
    restart = step_zone(ZoneState(), reading(opening=True), FIRST, 60.0)
    assert restart.open is True


def test_a_long_stale_spell_keeps_seen_though_it_clears_the_rest() -> None:
    steps = [(t, reading(fresh=not 300 <= t <= 900, demand=1.0)) for t in times(960)]
    results = by_time(steps, FIRST)
    assert results[900.0].state == ZoneState(
        unknown_since=300.0, seen=True, opening_unknown_since=300.0
    )
    assert results[960.0].open is False  # opening again: waits opening_s
    assert results[960.0].state.seen is True


def test_the_state_of_an_off_zone_holds_only_seen() -> None:
    """Every timer cleared by a zone that is off, only what the first reading needs kept."""
    state = ZoneState(waited=True, requesting=True, cold_since=0.0, open_since=0.0)
    for changes in ({"heating_allowed": False}, {"window_open": True}):
        result = step_zone(
            state, reading(demand=0.9, current=20.0, opening=True, **changes), P, 100.0
        )
        assert result.state == ZoneState(seen=True)


def test_the_first_reading_does_not_change_the_request_or_the_reason() -> None:
    """Seen or not, a zone asks the same: the exception moves the opening only."""
    steps = series(
        1800, lambda t: reading(demand=1.0 if t < 900 else 0.4, current=20.0, opening=True)
    )
    fresh = run(steps, FIRST)
    seen = run(steps, FIRST, SEEN)
    assert [(r.request, r.reason, r.grade) for r in fresh] == [
        (r.request, r.reason, r.grade) for r in seen
    ]


def test_a_seen_zone_waits_the_delay_from_its_first_step() -> None:
    steps = [
        (0.0, reading(opening=True)),
        (179.0, reading(opening=True)),
        (180.0, reading(opening=True)),
    ]
    assert [r.open for r in run(steps, FIRST, SEEN)] == [False, False, True]


@pytest.mark.parametrize("now", [1000.1, 123456.789, 86400.5, 0.3, 2**40 + 0.123])
def test_the_first_reading_is_open_at_once_for_any_clock_value(now: float) -> None:
    """The opening's start is "now minus the delay": for a clock that is not a whole number of
    seconds (a loop's monotonic time is a float) the subtraction must not leave the zone a hair
    short of its delay."""
    for opening_s in (180.0, 90.0, 0.1):
        result = run([(now, reading(opening=True))], replace(P, opening_s=opening_s))[0]
        assert result.open is True, (now, opening_s)


def test_a_zone_with_one_signal_unknown_is_known_with_data_and_is_seen() -> None:
    """Only a zone with no data at all is unknown: a missing demand or a missing temperature
    alone leaves the zone known, as for the rest of the rules."""
    only_shortfall = run([(0.0, reading(demand=None, opening=True, **COLD))], FIRST)[0]
    only_demand = run([(0.0, reading(current=None, opening=True))], FIRST)[0]
    for result in (only_shortfall, only_demand):
        assert result.blocked is None
        assert result.state.seen is True
        assert result.open is True


@pytest.mark.parametrize("opening", [True, False, None])
def test_an_asking_zone_asks_whatever_its_first_reading(opening: object) -> None:
    result = run([(0.0, reading(demand=1.0, opening=opening))])[0]
    assert (result.request, result.reason) == (1.0, Reason.DEMAND)


# -- a short OFF phase of the relay: the zone stays open (plan L) ----------------------------------
#
# Written from plan L, not from the code. A zone counted open whose emitter VT then reports closed
# stays open while (1) it had counted as open in this opening, (2) the emitter has been closed for
# less than ``opening_s`` (at exactly ``opening_s`` it is closed), (3) the OFF phase to expect,
# ``(1 - demand) * max(cycle_s, 300)`` (a cycle under 5 minutes counts as 5 minutes), is shorter
# than ``opening_s`` (equal up to 1e-6 s is not shorter); a demand of 0 or an unknown demand or
# cycle: no hold. (4) The emitter active again once ``opening_s`` or more has passed since it was
# first reported closed starts a new opening, the whole delay waited. ``SLOW`` has a delay of
# 180 s and a persistence of 300 s (its gap limit is 120 s). Every zone below has been seen before
# (``SEEN``) unless a case says otherwise, so the first-reading exception is used up; one step
# every 10 s, so every boundary is read exactly.
# The default relay below: demand 0.8 on a 300-s cycle (60 s off per cycle to expect).


def relay_on(on_s: float, cycle_s: float, start_s: float = 0.0) -> Callable[[float], bool]:
    """The relay's ON phase: on for the first ``on_s`` of each ``cycle_s`` from ``start_s``, off
    before it."""
    return lambda t: t >= start_s and (t - start_s) % cycle_s < on_s


def trace(
    on: Callable[[float], object],
    stop: float,
    step_s: float = 10.0,
    params: ZoneParams = SLOW,
    state: ZoneState | None = SEEN,
    extra: Callable[[float], dict[str, Any]] | None = None,
    **changes: Any,
) -> dict[float, ZoneResult]:
    """The zone's result at each step from 0 to ``stop``: VT reports the emitter as ``on`` says,
    the demand 0.8 and the cycle 300 s unless ``changes`` say otherwise; ``extra`` adds to one
    step's reading."""
    base: dict[str, Any] = {"demand": 0.8, "cycle_s": 300.0, **changes}

    def make(t: float) -> ZoneInput:
        given = reading(**{**base, "opening": on(t)})
        return replace(given, **extra(t)) if extra is not None else given

    steps = series(stop, make, step_s)
    return dict(zip((t for t, _ in steps), run(steps, params, state), strict=True))


def open_at(results: dict[float, ZoneResult]) -> list[float]:
    """The times at which the zone counts as open."""
    return [t for t, result in results.items() if result.open]


def test_a_counted_zone_whose_relay_goes_off_stays_open_for_less_than_opening_s() -> None:
    """80 % on 300 s, the relay on until 230 s: counted from 180 s, closed from 240 s; held until
    the emitter has been closed 180 s — open at 419 s (here 410 s), closed at 420 s."""
    results = trace(lambda t: t < 240.0, 500.0)
    assert open_at(results) == times(410.0, 10.0, 180.0)
    assert all(result.opening_known for result in results.values())  # the hold knows the verdict
    assert all(result.blocked is None for result in results.values())


@pytest.mark.parametrize(
    ("opening_s", "demand", "cycle_s"),
    [
        (60.0, 0.9, 300.0),
        (180.0, 0.8, 300.0),
        (180.0, 1.0, 600.0),
        (600.0, 0.5, 1000.0),
    ],
    ids=["60 s", "180 s", "180 s at a demand of 1", "600 s"],
)
def test_the_hold_lasts_opening_s_from_the_first_closed_reading(
    opening_s: float, demand: float, cycle_s: float
) -> None:
    off_at = opening_s + 50.0
    results = trace(
        lambda t: t < off_at,
        off_at + opening_s + 40.0,
        params=replace(SLOW, opening_s=opening_s),
        demand=demand,
        cycle_s=cycle_s,
    )
    assert open_at(results) == times(off_at + opening_s - 10.0, 10.0, opening_s)


def test_with_opening_s_0_the_call_follows_the_relay_exactly() -> None:
    """No delay, no hold: a demand of 1 on a 10-minute cycle expects no OFF phase at all, and the
    zone closes with its relay."""
    results = trace(
        lambda t: t < 240.0,
        500.0,
        params=replace(SLOW, opening_s=0.0),
        demand=1.0,
        cycle_s=600.0,
    )
    assert open_at(results) == times(230.0, 10.0, 0.0)


def test_the_steps_every_30_seconds_hold_the_same_way() -> None:
    results = trace(lambda t: t < 240.0, 500.0, step_s=30.0)
    assert open_at(results) == times(390.0, 30.0, 180.0)  # 420 s is closed (exactly 180 s)


def test_an_on_phase_under_opening_s_never_counts_and_nothing_is_held() -> None:
    """A relay on for 170 s: never counted, so its OFF phase is no break — the zone is not open at
    any step, a demand of 1 and a short cycle notwithstanding."""
    results = trace(lambda t: t < 170.0, 600.0, demand=1.0, cycle_s=300.0)
    assert open_at(results) == []
    assert not any(result.state.counted for result in results.values())


@pytest.mark.parametrize(
    ("on_s", "cycle_s", "demand"),
    [(150.0, 300.0, 0.5), (170.0, 300.0, 0.4), (100.0, 120.0, 0.8), (20.0, 60.0, 0.5)],
    ids=["50 % on 300 s", "57 % on 300 s", "chatter 100/20", "chatter 20/40"],
)
def test_an_on_phase_under_opening_s_never_counts_however_often_it_returns(
    on_s: float, cycle_s: float, demand: float
) -> None:
    results = trace(relay_on(on_s, cycle_s), 3000.0, demand=demand, cycle_s=cycle_s)
    assert open_at(results) == []


def test_the_emitter_active_again_within_the_hold_is_open_all_along_and_its_start_is_kept() -> None:
    """Off from 240 s, active again at 290 s: open at once and all along, no new delay; the
    opening's start (0 s) is the same before, in and after the break. Off again at 480 s: a new
    hold of 180 s."""
    results = trace(lambda t: t < 240.0 or 290.0 <= t < 480.0, 700.0)
    assert open_at(results) == times(650.0, 10.0, 180.0)
    assert {results[t].state.open_since for t in times(650.0, 10.0, 180.0)} == {0.0}


def test_a_relay_that_chatters_after_the_delay_is_served_stays_open_all_along() -> None:
    results = trace(lambda t: t < 200.0 or (t - 200.0) % 40.0 < 20.0, 3000.0)
    assert open_at(results) == times(3000.0, 10.0, 180.0)


def test_a_hold_that_is_over_closes_the_zone_and_the_next_opening_waits_the_whole_delay() -> None:
    results = trace(lambda t: t < 240.0 or t >= 500.0, 900.0)
    assert open_at(results) == [*times(410.0, 10.0, 180.0), *times(900.0, 10.0, 680.0)]


def test_a_hold_never_starts_again_without_a_new_served_opening() -> None:
    """The relay on again from 500 s to 590 s (under the delay): its break after is no hold."""
    results = trace(lambda t: t < 240.0 or 500.0 <= t < 600.0, 900.0)
    assert open_at(results) == times(410.0, 10.0, 180.0)


@pytest.mark.parametrize(
    ("demand", "cycle_s"),
    [
        (0.5, 360.0),  # the OFF phase to expect is exactly 180 s: closed
        (0.5, 600.0),
        (0.3, 1800.0),  # 30 % on 30 minutes: the call ends with the relay
        (0.0, 300.0),
        (0.0, 60.0),
        # exactly opening_s up to rounding (1 - 0.8 is not exact in binary): not shorter
        (0.8, 900.0),
        (0.9, 1800.0),
        (0.4, 300.0),
        (0.7, 600.0),
        (0.85, 1200.0),
        # a cycle under 5 minutes counts as 5 minutes: 285 s and 240 s are over the delay
        (0.05, 60.0),
        (0.05, 120.0),
        (0.2, 60.0),
        (0.2, 120.0),
    ],
    ids=[
        "exactly opening_s",
        "300 s off",
        "30 % on 1800 s",
        "demand 0",
        "demand 0, short cycle",
        "0.8 on 900 s",
        "0.9 on 1800 s",
        "0.4 on 300 s",
        "0.7 on 600 s",
        "0.85 on 1200 s",
        "0.05 on 60 s",
        "0.05 on 120 s",
        "0.2 on 60 s",
        "0.2 on 120 s",
    ],
)
def test_an_off_phase_to_expect_of_opening_s_or_more_closes_the_zone_with_its_relay(
    demand: float, cycle_s: float
) -> None:
    results = trace(lambda t: t < 240.0, 500.0, demand=demand, cycle_s=cycle_s)
    assert open_at(results) == times(230.0, 10.0, 180.0)


@pytest.mark.parametrize(
    ("demand", "cycle_s"),
    [
        (0.5, 359.0),  # 179.5 s: held
        (0.8, 300.0),
        (0.8, CYCLE_MIN_S),
        (1.0, CYCLE_MAX_S),
        (0.9999, 600.0),
        (0.9, 60.0),  # a short cycle counts as 300 s: 30 s
        (0.9, 120.0),
        (0.41, 300.0),  # just over 0.4 on 300 s: 177 s
        (0.5, 300.0),
    ],
)
def test_an_off_phase_to_expect_under_opening_s_is_held_through(
    demand: float, cycle_s: float
) -> None:
    results = trace(lambda t: t < 240.0, 500.0, demand=demand, cycle_s=cycle_s)
    assert open_at(results) == times(410.0, 10.0, 180.0)


def test_the_emitter_active_again_after_opening_s_of_closed_time_starts_a_new_opening() -> None:
    """Closed from 200 s, held until 380 s, the verdict unknown from 371 s (a gap of 109 s keeps
    the opening's start), active again at 480 s: 280 s since it was first reported closed, so a
    new opening, the whole delay waited — open from 660 s, not before."""
    steps: list[tuple[float, ZoneInput]] = [
        *((t, reading(demand=0.8, opening=t < 200.0)) for t in times(370.0, 10.0)),
        (371.0, reading(demand=0.8, opening=None)),
        *((t, reading(demand=0.8, opening=True)) for t in times(800.0, 10.0, 480.0)),
    ]
    results = dict(zip((t for t, _ in steps), run(steps, SLOW, SEEN), strict=True))
    assert [t for t, r in results.items() if r.open] == [
        *times(370.0, 10.0, 180.0),
        *times(800.0, 10.0, 660.0),
    ]


def test_the_emitter_active_again_at_a_late_evaluation_starts_a_new_opening() -> None:
    """Closed at 200 s and the next evaluation at 385 s with the relay on: 185 s since it was
    first reported closed, so a new opening — open from 565 s, not before."""
    steps: list[tuple[float, ZoneInput]] = [
        *((t, reading(demand=0.8, opening=t < 200.0)) for t in times(200.0, 10.0)),
        *((t, reading(demand=0.8, opening=True)) for t in times(800.0, 10.0, 385.0)),
    ]
    results = dict(zip((t for t, _ in steps), run(steps, SLOW, SEEN), strict=True))
    assert [t for t, r in results.items() if r.open] == [
        *times(200.0, 10.0, 180.0),
        *times(800.0, 10.0, 565.0),
    ]


@pytest.mark.parametrize("back_at", [370.0, 379.0])
def test_the_emitter_active_again_within_opening_s_of_closed_time_is_open_all_along(
    back_at: float,
) -> None:
    """The edge of the same rule: active again 170 s or 179 s after it was first reported closed,
    the zone is still held, so it is open at once and goes on."""
    steps: list[tuple[float, ZoneInput]] = [
        *((t, reading(demand=0.8, opening=t < 200.0)) for t in times(190.0, 10.0)),
        (200.0, reading(demand=0.8, opening=False)),
        (back_at, reading(demand=0.8, opening=True)),
        (back_at + 10.0, reading(demand=0.8, opening=True)),
    ]
    results = run(steps, SLOW, SEEN)
    assert [r.open for r in results[-2:]] == [True, True]


def test_a_zone_counted_at_its_first_reading_at_a_demand_of_half_on_300_s_goes_on_counting() -> (
    None
):
    """The plan accepts it: found on at the first reading, 0.5 on 300 s expects a 150 s break, under
    the delay, so the zone is held through every break and counts all along."""
    results = trace(relay_on(150.0, 300.0), 3000.0, demand=0.5, cycle_s=300.0, state=ZoneState())
    assert open_at(results) == times(3000.0, 10.0, 0.0)


BAD_DEMANDS: list[object] = [
    None,
    math.nan,
    math.inf,
    -math.inf,
    "0.8",
    45,
    -0.1,
    1.5,
    True,
    False,
    [],
    0.0,
    0,
]
BAD_CYCLES: list[object] = [
    None,
    0.0,
    0,
    math.nan,
    math.inf,
    -math.inf,
    "300",
    59.0,
    59.99,
    60001.0,
    -300.0,
    True,
    [],
]


@pytest.mark.parametrize("demand", BAD_DEMANDS, ids=repr)
@pytest.mark.parametrize("when", [240.0, 260.0], ids=["at the first OFF step", "in the hold"])
def test_a_demand_that_is_zero_or_unknown_ends_the_hold_at_once_for_good(
    demand: object, when: float
) -> None:
    """The demand falling to 0 during a hold ends it at once; a demand that is not 0–1 (a
    percentage, negative, NaN, text, None) is unknown, which never holds. The demand coming back
    does not bring the hold back."""
    results = trace(
        lambda t: t < 240.0,
        500.0,
        extra=lambda t: {"demand": demand} if t == when else {},
    )
    assert open_at(results) == times(when - 10.0, 10.0, 180.0)
    assert all(result.blocked is None for result in results.values())  # no crash, nothing blocked


@pytest.mark.parametrize("cycle_s", BAD_CYCLES, ids=repr)
@pytest.mark.parametrize("when", [240.0, 260.0], ids=["at the first OFF step", "in the hold"])
def test_a_cycle_that_is_unknown_or_out_of_range_ends_the_hold_at_once_for_good(
    cycle_s: object, when: float
) -> None:
    results = trace(
        lambda t: t < 240.0,
        500.0,
        extra=lambda t: {"cycle_s": cycle_s} if t == when else {},
    )
    assert open_at(results) == times(when - 10.0, 10.0, 180.0)


@pytest.mark.parametrize("cycle_s", BAD_CYCLES, ids=repr)
def test_with_no_usable_cycle_the_call_follows_the_relay_all_along(cycle_s: object) -> None:
    results = trace(lambda t: t < 240.0, 500.0, cycle_s=cycle_s)
    assert open_at(results) == times(230.0, 10.0, 180.0)


@pytest.mark.parametrize("demand", BAD_DEMANDS, ids=repr)
def test_with_no_usable_demand_the_call_follows_the_relay_all_along(demand: object) -> None:
    results = trace(lambda t: t < 240.0, 500.0, demand=demand, current=20.0)
    assert open_at(results) == times(230.0, 10.0, 180.0)


def test_the_hold_changes_neither_the_request_nor_its_reason_nor_the_rest_of_the_result() -> None:
    """The same readings with and without the hold (``opening_s`` 0 follows the relay): a zone 0.6 K
    short at a demand of 0.97 asks the same, with the same demand for the power criterion, and
    only ``open`` differs."""
    held = trace(lambda t: t < 240.0, 500.0, demand=0.97, cycle_s=600.0, current=20.4)
    plain = trace(
        lambda t: t < 240.0,
        500.0,
        params=replace(SLOW, opening_s=0.0),
        demand=0.97,
        cycle_s=600.0,
        current=20.4,
    )
    for t in times(500.0, 10.0):
        a, b = held[t], plain[t]
        assert (a.request, a.reason, a.grade, a.demand, a.shortfall) == (
            b.request,
            b.reason,
            b.grade,
            b.demand,
            b.shortfall,
        ), t
        assert (a.power_demand, a.waiting_s, a.blocked) == (b.power_demand, b.waiting_s, b.blocked)
    assert held[300.0].open is True
    assert plain[300.0].open is False
    assert held[300.0].request == 1.0
    assert held[300.0].reason is Reason.DEMAND


def test_the_power_criterion_counts_the_held_zones_demand() -> None:
    """A zone 0.6 K short passes its demand to the power criterion while it is held, as when it is
    open; the house applies the opening."""
    results = trace(lambda t: t < 240.0, 500.0, demand=0.9, cycle_s=600.0, current=20.4)
    assert results[200.0].power_demand == results[300.0].power_demand == 0.9
    assert results[300.0].open is True


# -- a gap in the opening, a stale zone and the blocks do not carry the hold ---------------------


@pytest.mark.parametrize("unknown", [None, "off", "on", 1, 0, "", "false", [False], 0.0], ids=repr)
def test_an_unknown_opening_in_a_hold_is_not_open_and_the_closed_time_counts_from_the_gap(
    unknown: object,
) -> None:
    """Counted until 230 s; the verdict unknown from 240 s (two steps), reported closed at 260 s:
    the closed time counts from the gap's start, 240 s — open from 260 s until 419 s."""
    results = trace(lambda t: unknown if 240.0 <= t < 260.0 else t < 240.0, 500.0)
    assert open_at(results) == [*times(230.0, 10.0, 180.0), *times(410.0, 10.0, 260.0)]
    for t in (240.0, 250.0):
        assert results[t].open is False
        assert results[t].opening_known is False
        assert results[t].blocked is None


def test_an_emitter_already_closed_before_a_gap_counts_its_closed_time_from_then() -> None:
    """Off from 240 s (held), the verdict unknown at 250–260 s, closed again at 270 s: the closed
    time counts from 240 s, so the hold ends at 420 s."""
    results = trace(lambda t: None if 250.0 <= t < 270.0 else t < 240.0, 500.0)
    expected = [t for t in times(410.0, 10.0, 180.0) if t not in (250.0, 260.0)]
    assert open_at(results) == expected


def test_a_gap_as_long_as_the_limit_loses_the_opening_and_the_closed_emitter_is_closed() -> None:
    """The gap's rules as before: 120 s of unknown opening clears the opening's start (the limit is
    ``min(persist_s, OPENING_GAP_S)``); the emitter then reported closed is closed at once."""
    results = trace(lambda t: None if 240.0 <= t < 360.0 else t < 240.0, 600.0)
    assert open_at(results) == times(230.0, 10.0, 180.0)


def test_an_unknown_opening_after_a_counted_zone_goes_on_unknown_is_never_open() -> None:
    results = trace(lambda t: None if t >= 240.0 else True, 700.0)
    assert open_at(results) == times(230.0, 10.0, 180.0)


@pytest.mark.parametrize("unknown", [None, "off", 1, 0], ids=repr)
def test_a_zone_with_an_unknown_opening_from_its_start_is_never_open_or_held(
    unknown: object,
) -> None:
    results = trace(lambda t: unknown, 1000.0, demand=1.0)
    assert open_at(results) == []
    assert not any(result.opening_known for result in results.values())


def test_a_stale_zone_whose_emitter_is_reported_closed_loses_its_opening_as_before() -> None:
    """Off from 240 s (held); stale at 250 s with the emitter reported closed: the opening is lost
    and the zone is closed at its next fresh reading."""
    results = trace(
        lambda t: t < 240.0, 500.0, extra=lambda t: {"fresh": False} if t == 250.0 else {}
    )
    assert results[250.0].blocked is Block.STALE
    assert results[250.0].open is False
    assert open_at(results) == times(240.0, 10.0, 180.0)


def test_a_stale_zone_that_reports_its_emitter_active_is_a_gap_and_the_hold_follows_it() -> None:
    """Stale at 250 s with the emitter reported active, closed again at 260 s: the closed time
    counts from the gap's start (250 s), so the hold ends at 430 s."""
    results = trace(
        lambda t: t <= 250.0, 600.0, extra=lambda t: {"fresh": False} if t == 250.0 else {}
    )
    assert open_at(results) == [*times(240.0, 10.0, 180.0), *times(420.0, 10.0, 260.0)]


@pytest.mark.parametrize(
    "changes",
    [{"heating_allowed": False}, {"window_open": True}],
    ids=["the zone off", "its window open"],
)
def test_a_zone_off_or_with_its_window_open_is_not_open_and_the_hold_is_gone_after(
    changes: dict[str, Any],
) -> None:
    results = trace(lambda t: t < 240.0, 500.0, extra=lambda t: changes if t == 250.0 else {})
    assert results[250.0].open is False
    assert results[250.0].blocked in (Block.ZONE_OFF, Block.WINDOW_OPEN)
    assert open_at(results) == times(240.0, 10.0, 180.0)


def test_wrong_parameters_in_a_hold_close_the_zone_and_the_hold_is_gone_after() -> None:
    bad = replace(SLOW, wait_s=-1.0)
    state, opened = SEEN, []
    for t in times(500.0, 10.0):
        params = bad if t == 250.0 else SLOW
        result = step_zone(state, reading(demand=0.8, opening=t < 240.0), params, t)
        state = result.state
        if t == 250.0:
            assert result.blocked is Block.BAD_PARAMS
            assert result.open is False
        if result.open:
            opened.append(t)
    assert opened == times(240.0, 10.0, 180.0)


@pytest.mark.parametrize("clock", [math.nan, math.inf, "250", None], ids=repr)
def test_no_clock_in_a_hold_closes_the_zone_and_the_hold_is_gone_after(clock: object) -> None:
    state, opened = SEEN, []
    for t in times(500.0, 10.0):
        now = clock if t == 250.0 else t
        result = step_zone(state, reading(demand=0.8, opening=t < 240.0), SLOW, now)
        state = result.state
        if t == 250.0:
            assert result.blocked is Block.NO_CLOCK
            assert result.open is False
        if result.open:
            opened.append(t)
    assert opened == times(240.0, 10.0, 180.0)


def test_a_clock_gone_back_never_lengthens_the_hold_beyond_opening_s_from_the_new_time() -> None:
    """Off from 240 s, the clock back to 100 s at the step after 300 s: from there the hold is
    at most 180 s, whatever the closed time stored."""
    before = [(t, reading(demand=0.8, opening=t < 240.0)) for t in times(300.0, 10.0)]
    after = [(t, reading(demand=0.8, opening=False)) for t in times(500.0, 10.0, 100.0)]
    results = run(before + after, SLOW, SEEN)[len(before) :]
    for (t, _), result in zip(after, results, strict=True):
        if t >= 100.0 + 180.0:
            assert result.open is False, t
        assert result.blocked is None


def test_the_hold_starts_from_the_first_closed_reading_and_the_state_records_it() -> None:
    results = trace(lambda t: t < 240.0, 500.0)
    assert [results[t].state.counted for t in (170.0, 180.0, 230.0)] == [False, True, True]
    for t in (240.0, 300.0, 410.0):
        held = results[t]
        assert held.open is True
        assert held.opening_known is True
        assert held.state.counted is True
        assert held.state.closed_since == 240.0
    assert results[420.0].open is False
    assert results[420.0].state.counted is False


def test_the_state_stays_frozen_in_a_hold() -> None:
    state = trace(lambda t: t < 240.0, 300.0)[300.0].state
    with pytest.raises(dataclasses.FrozenInstanceError):
        state.counted = False  # type: ignore[misc]
    with pytest.raises(dataclasses.FrozenInstanceError):
        state.closed_since = 1.0  # type: ignore[misc]
    with pytest.raises(dataclasses.FrozenInstanceError):
        ZoneState().counted = True  # type: ignore[misc]


def test_a_zone_counted_at_its_first_reading_is_held_through_a_short_off_phase() -> None:
    """Plan L, rule 1, read literally: "it had counted as open (``ZoneResult.open`` True)": the
    first reading's exception counts (the plan accepts it, point 4 of its changes). Relay on
    0–110 s, then off: open until 299 s."""
    results = trace(lambda t: t < 120.0, 500.0, state=ZoneState())
    assert open_at(results) == times(290.0, 10.0, 0.0)


def test_a_zone_first_read_closed_was_never_counted_so_it_is_never_held() -> None:
    results = trace(lambda t: False, 500.0, state=ZoneState())
    assert open_at(results) == []


@pytest.mark.parametrize("seed", range(20))
def test_wrong_readings_never_raise_and_nothing_is_held_that_the_rule_does_not_allow(
    seed: int,
) -> None:
    """A random walk over wrong and right readings: nothing raises; a zone open with its emitter
    not reported active has a known closed emitter, a delay, a demand above 0 and a cycle whose
    OFF phase to expect is shorter than the delay."""
    rng = random.Random(seed)
    demands = [0.0, 0.3, 0.8, 1.0, None, math.nan, 45, -0.1, "0.8", True]
    cycles = [60.0, 300.0, 1800.0, None, 0.0, math.nan, 59.0, 60001.0, "300"]
    openings: list[object] = [True, True, False, False, None, "off", 1, 0]
    state = ZoneState(seen=rng.random() < 0.5)
    for now in times(6000.0, 30.0):
        given = reading(
            demand=rng.choice(demands),
            cycle_s=rng.choice(cycles),
            opening=rng.choice(openings),
            fresh=rng.random() < 0.9,
            heating_allowed=rng.random() < 0.95,
            window_open=rng.random() > 0.95,
        )
        params = replace(SLOW, opening_s=rng.choice([0.0, 60.0, 180.0, 600.0]))
        result = step_zone(state, given, params, now)
        state = result.state
        assert isinstance(result.open, bool)
        assert isinstance(state.counted, bool)
        if result.open:
            assert result.blocked is None
            assert result.opening_known
        if result.open and given.opening is not True:
            demand = given.demand
            assert given.opening is False
            assert isinstance(demand, float)
            assert 0.0 < demand <= 1.0
            cycle = cycle_of(given.cycle_s)
            assert cycle is not None
            assert (1.0 - demand) * max(cycle, 300.0) < params.opening_s
