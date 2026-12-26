"""The metrics of a run (plan-0.1 item D, §5.4, §6.6, §8.5), from hand-made step records.

Every series is built here, step by step, at the simulator's 10-s step, so each boundary of a
definition can be put exactly on its edge: a cold spell of 3600 s against one of 3610 s, a gap of
290 s against one of 300 s, a shortfall of exactly 0.5 K. Temperatures at a boundary are exact in
binary (halves, quarters, eighths, sixteenths of a kelvin). A series starts and ends with quiet
steps, so that no spell touches an edge of the series.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping
from dataclasses import replace
from typing import Any

import pytest

from custom_components.vtherm_fine_grained_demand.core.params import HouseParams, ZoneParams
from sim.metrics import (
    Accumulator,
    RunMetrics,
    StepRecord,
    ZoneMetrics,
    exceeds,
    reaches,
)
from sim.model import Actuator, Device, House

STEP = 10.0
SETPOINT = 21.0
HouseMaker = Callable[..., House]


# --- the comparison of limits ----------------------------------------------------------


def test_exceeds_and_reaches_at_a_limit_and_around_it():
    limit = 0.5
    assert exceeds(0.5, limit) is False
    assert reaches(0.5, limit) is True
    assert exceeds(math.nextafter(0.5, 1.0), limit) is False  # one ulp over: within EPS
    assert reaches(math.nextafter(0.5, 0.0), limit) is True  # one ulp under: within EPS
    assert exceeds(0.5 + 2e-9, limit) is True
    assert reaches(0.5 - 2e-9, limit) is False
    assert exceeds(0.5 - 2e-9, limit) is False
    assert reaches(0.5 + 2e-9, limit) is True


@pytest.mark.parametrize(
    ("x", "limit"),
    [(3600.0, 3600.0), (3610.0, 3600.0), (0.0, 0.0), (-1.0, 0.0), (1e6, 3600.0)],
)
def test_exceeds_and_reaches_agree_with_the_order_away_from_the_limit(x: float, limit: float):
    assert exceeds(x, limit) is (x > limit)
    assert reaches(x, limit) is (x >= limit)


def test_exceeds_and_reaches_are_false_for_nan():
    assert exceeds(math.nan, 1.0) is False
    assert reaches(math.nan, 1.0) is False


# --- a series builder ------------------------------------------------------------------


class Series:
    """Step records appended in runs; ``add(n, …)`` is n steps of 10 s with the same fields.

    ``short`` gives a zone's shortfall in K (its true temperature is the setpoint less that);
    ``demand``, ``asked``, ``requests`` are per zone; anything else is a ``StepRecord`` field.
    """

    def __init__(
        self,
        house: House,
        *,
        zone: ZoneParams | None = None,
        measured_from_s: float = 0.0,
    ) -> None:
        self.house = house
        self.names = [z.name for z in house.zones]
        self.acc = Accumulator(house, zone or ZoneParams(), HouseParams(), measured_from_s)
        self.t = 0.0

    def add(
        self,
        steps: int,
        *,
        short: Mapping[str, float] | None = None,
        true: Mapping[str, float] | None = None,
        demand: Mapping[str, float | None] | None = None,
        asked: Mapping[str, bool] | None = None,
        requests: Mapping[str, float] | None = None,
        emitted: Mapping[str, float] | None = None,
        **fields: Any,
    ) -> Series:
        true_c = dict.fromkeys(self.names, SETPOINT)
        true_c.update({n: SETPOINT - s for n, s in (short or {}).items()})
        true_c.update(true or {})
        demands: dict[str, float | None] = dict.fromkeys(self.names, 0.5)
        demands.update(demand or {})
        asks = dict.fromkeys(self.names, False)
        asks.update(asked or {})
        asks_for = dict.fromkeys(self.names, 0.0)
        asks_for.update(requests or {})
        weights = {z.name: z.weight for z in self.house.zones}
        base: dict[str, Any] = {
            "called": False,
            "source": "fgd",
            "open_zones": frozenset(),
            "burner_w": 0.0,
            "started": False,
            "defer_reason": None,
        }
        base.update(fields)
        for _ in range(steps):
            self.acc.add(
                StepRecord(
                    t_s=self.t,
                    asked=asks,
                    true_c=true_c,
                    demand=demands,
                    requests=asks_for,
                    weights=weights,
                    emitted_w={**dict.fromkeys(self.names, 0.0), **(emitted or {})},
                    **base,
                )
            )
            self.t += STEP
        return self

    def result(
        self, flags: Mapping[str, tuple[tuple[str, float], ...]] | None = None
    ) -> RunMetrics:
        return self.acc.result(flags or {})


def _zone(metrics: RunMetrics, name: str) -> ZoneMetrics:
    return next(z for z in metrics.zones if z.name == name)


@pytest.fixture
def house(house_factory: HouseMaker) -> House:
    """Valves a and b (threshold 0.1, cycle 300 s) and a relay zone s (cycle 600 s)."""
    base = house_factory(("a", "b", "s"))
    relay = replace(base.emitters[2], actuator=Actuator.THERMAL, travel_s=180.0)
    switch = replace(base.zones[2], device=Device.SWITCH, threshold=0.0, cycle_s=600.0)
    emitters = (*base.emitters[:2], relay)
    zones = (*base.zones[:2], switch)
    return replace(base, emitters=emitters, zones=zones)


def quiet(series: Series, steps: int = 10) -> Series:
    return series.add(steps)


# --- shortfalls and cold spells --------------------------------------------------------


@pytest.mark.parametrize(("steps", "seconds"), [(360, 3600.0), (361, 3610.0)])
def test_a_cold_spell_is_measured_to_the_step(house: House, steps: int, seconds: float):
    series = quiet(Series(house)).add(steps, short={"a": 1.0})
    metrics = quiet(series).result()
    zone = _zone(metrics, "a")
    assert zone.longest_cold_s == seconds
    assert zone.short_05_s == seconds
    assert zone.short_01_s == seconds
    assert zone.worst_k == 1.0
    assert _zone(metrics, "b").longest_cold_s == 0.0  # the quiet zone is untouched


def test_the_longest_of_two_cold_spells_is_reported(house: House):
    series = quiet(Series(house)).add(100, short={"a": 1.0})
    quiet(series, 40).add(250, short={"a": 0.75})
    zone = _zone(quiet(series).result(), "a")
    assert zone.longest_cold_s == 2500.0
    assert zone.short_05_s == 3500.0
    assert zone.worst_k == 1.0


def test_exactly_half_a_kelvin_short_does_not_exceed_it(house: House):
    zone = _zone(quiet(quiet(Series(house)).add(50, short={"a": 0.5})).result(), "a")
    assert zone.worst_k == 0.5
    assert zone.short_05_s == 0.0
    assert zone.longest_cold_s == 0.0
    assert zone.short_01_s == 500.0
    assert zone.episodes == 1  # an episode is a shortfall *reaching* half a kelvin


def test_a_hair_over_half_a_kelvin_is_cold(house: House):
    zone = _zone(quiet(quiet(Series(house)).add(50, short={"a": 0.5625})).result(), "a")
    assert zone.short_05_s == 500.0
    assert zone.longest_cold_s == 500.0


@pytest.mark.parametrize(
    ("short", "seconds_01"),
    [(0.125, 100.0), (0.0625, 0.0), (0.0, 0.0), (-0.5, 0.0)],
)
def test_short_01_counts_only_what_exceeds_a_tenth_of_a_kelvin(
    house: House, short: float, seconds_01: float
):
    zone = _zone(quiet(quiet(Series(house)).add(10, short={"a": short})).result(), "a")
    assert zone.short_01_s == seconds_01
    assert zone.short_05_s == 0.0


def test_a_zone_above_its_setpoint_has_no_shortfall(house: House):
    zone = _zone(quiet(quiet(Series(house)).add(100, true={"a": 23.0})).result(), "a")
    assert zone.worst_k == 0.0
    assert zone.short_01_s == 0.0


def test_before_the_measured_days_nothing_counts(house: House):
    series = Series(house, measured_from_s=600.0).add(50, short={"a": 1.0})  # t = 0 … 490 s
    quiet(series, 60)
    zone = _zone(series.result(), "a")
    assert zone.short_05_s == 0.0
    assert zone.longest_cold_s == 0.0
    assert zone.episodes == 0
    assert zone.worst_k == 0.0


def test_from_the_measured_days_on_everything_counts(house: House):
    series = Series(house, measured_from_s=600.0).add(60)  # warm-up: 600 s of quiet
    series.add(50, short={"a": 1.0})
    quiet(series)
    assert _zone(series.result(), "a").short_05_s == 500.0


# --- unservable episodes ---------------------------------------------------------------


def test_a_valve_held_under_its_threshold_cannot_be_served(house: House):
    series = quiet(Series(house)).add(360, short={"a": 1.0}, demand={"a": 0.05})
    zone = _zone(quiet(series).result(), "a")
    assert zone.unservable == 1
    assert zone.served == 0
    assert zone.longest_cold_s == 0.0  # not counted: nothing could have been done
    assert zone.short_05_s == 3600.0  # the shortfall itself is real and still measured


def test_a_valve_at_exactly_its_threshold_can_be_served(house: House):
    series = quiet(Series(house)).add(360, short={"a": 1.0}, demand={"a": 0.1})
    zone = _zone(quiet(series).result(), "a")
    assert zone.unservable == 0
    assert zone.longest_cold_s == 3600.0


def test_one_step_at_the_threshold_makes_an_episode_servable(house: House):
    series = quiet(Series(house)).add(359, short={"a": 1.0}, demand={"a": 0.05})
    series.add(1, short={"a": 1.0}, demand={"a": 0.1})
    zone = _zone(quiet(series).result(), "a")
    assert zone.unservable == 0
    assert zone.longest_cold_s == 3600.0


def test_a_relay_zone_with_no_demand_at_all_cannot_be_served(house: House):
    series = quiet(Series(house)).add(360, short={"s": 1.0}, demand={"s": 0.0})
    zone = _zone(quiet(series).result(), "s")
    assert zone.unservable == 1
    assert zone.longest_cold_s == 0.0


def test_a_relay_zone_with_a_little_demand_can_be_served(house: House):
    series = quiet(Series(house)).add(359, short={"s": 1.0}, demand={"s": 0.0})
    series.add(1, short={"s": 1.0}, demand={"s": 0.02})
    zone = _zone(quiet(series).result(), "s")
    assert zone.unservable == 0
    assert zone.longest_cold_s == 3600.0


# --- episodes --------------------------------------------------------------------------


@pytest.mark.parametrize(("gap_steps", "episodes"), [(29, 1), (30, 2)])
def test_a_gap_under_300_s_is_bridged_and_300_s_splits(house: House, gap_steps: int, episodes: int):
    series = quiet(Series(house)).add(20, short={"a": 0.75})
    series.add(gap_steps)
    series.add(20, short={"a": 0.75})
    assert _zone(quiet(series).result(), "a").episodes == episodes


def test_an_episode_is_counted_once_however_long_it_lasts(house: House):
    series = quiet(Series(house)).add(500, short={"a": 0.75})
    assert _zone(quiet(series).result(), "a").episodes == 1


def test_a_shortfall_under_half_a_kelvin_is_no_episode(house: House):
    series = quiet(Series(house)).add(500, short={"a": 0.4375})
    assert _zone(quiet(series).result(), "a").episodes == 0


# --- served ----------------------------------------------------------------------------


def _served(
    house: House, zone: str, wait_steps: int, **after: Any
) -> tuple[ZoneMetrics, RunMetrics]:
    """A 4000-s episode of ``zone``; the call and the zone's opening only after ``wait_steps``."""
    series = quiet(Series(house)).add(wait_steps, short={zone: 1.0})
    series.add(400 - wait_steps, short={zone: 1.0}, **after)
    metrics = quiet(series).result()
    return _zone(metrics, zone), metrics


DEFAULTS = ZoneParams()
MARGIN_STEPS = round((DEFAULTS.wait_s + DEFAULTS.persist_s + 60.0) / STEP)
"""The served margin of a zone, in steps: the defaults' wait and persistence plus 60 s, read from
the defaults themselves (they move after a simulation; ``test_params.py`` pins them)."""
RELAY_MARGIN_STEPS = MARGIN_STEPS + 60  # a relay zone adds its cycle (600 s)


@pytest.mark.parametrize(
    ("zone", "margin_steps"),
    [
        ("a", MARGIN_STEPS),
        ("s", RELAY_MARGIN_STEPS),
    ],
)
def test_served_at_the_margin_and_not_one_step_later(house: House, zone: str, margin_steps: int):
    at_margin, _ = _served(house, zone, margin_steps, called=True, open_zones=frozenset({zone}))
    late, _ = _served(house, zone, margin_steps + 1, called=True, open_zones=frozenset({zone}))
    assert at_margin.episodes == 1
    assert at_margin.served == 1
    assert at_margin.worst_wait_s == pytest.approx(margin_steps * STEP, abs=STEP)
    assert late.episodes == 1
    assert late.served == 0
    assert late.worst_wait_s == pytest.approx((margin_steps + 1) * STEP, abs=STEP)


def test_the_boiler_off_on_its_band_still_serves_an_open_zone(house: House):
    zone, _ = _served(house, "a", 10, called=True, burner_w=0.0, open_zones=frozenset({"a"}))
    assert zone.served == 1
    assert zone.worst_wait_s == pytest.approx(100.0, abs=STEP)


@pytest.mark.parametrize(
    "after",
    [
        {"called": True, "open_zones": frozenset()},  # called, but every valve shut
        {"called": True, "open_zones": frozenset({"b"})},  # called, but another zone is open
        {"called": False, "open_zones": frozenset({"a"})},  # open, but not called
    ],
    ids=["zone shut", "other zone open", "not called"],
)
def test_a_call_with_the_zone_shut_or_an_open_zone_without_a_call_does_not_serve(
    house: House, after: dict[str, Any]
):
    zone, _ = _served(house, "a", 10, **after)
    assert zone.episodes == 1
    assert zone.served == 0


def test_an_episode_over_before_the_margin_counts_as_served(house: House):
    series = quiet(Series(house)).add(MARGIN_STEPS - 5, short={"a": 1.0})  # 50 s under the margin
    zone = _zone(quiet(series).result(), "a")
    assert zone.episodes == 1
    assert zone.served == 1


def test_every_episode_is_judged_on_its_own(house: House):
    series = quiet(Series(house)).add(400, short={"a": 1.0})  # never served
    quiet(series, 100)
    series.add(400, short={"a": 1.0}, called=True, open_zones=frozenset({"a"}))  # served at once
    zone = _zone(quiet(series).result(), "a")
    assert zone.episodes == 2
    assert zone.served == 1
    assert zone.worst_wait_s >= 4000.0  # the worst of the two: the first, never served


# --- the needless call -----------------------------------------------------------------


def test_a_call_while_one_open_zone_is_clearly_short_is_not_needless(house: House):
    series = quiet(Series(house)).add(
        10, called=True, short={"a": 0.125}, open_zones=frozenset({"a"})
    )
    metrics = quiet(series).result()
    assert metrics.needless_fgd_s == 0.0
    assert metrics.needless_defer_s == 0.0


@pytest.mark.parametrize("source", ["fgd", "vt"])
def test_a_call_while_a_shut_zone_that_is_short_has_demand_is_not_needless(
    house: House, source: str
):
    """Shut but with demand as VT reads it: the call is what it needs to be opened for, and the
    same for every source (not the plugin's own request)."""
    series = quiet(Series(house)).add(
        10, called=True, source=source, short={"a": 0.125}, demand={"a": 0.25}
    )
    metrics = quiet(series).result()
    assert metrics.needless_fgd_s == 0.0
    assert metrics.needless_defer_s == 0.0


@pytest.mark.parametrize("source", ["fgd", "vt"])
def test_the_demand_counts_whatever_the_plugin_asked(house: House, source: str):
    """The plugin's own flags and requests are no part of it: a baseline has none."""
    series = quiet(Series(house)).add(
        10,
        called=True,
        source=source,
        short={"a": 0.125},
        demand={"a": 0.25},
        asked={"a": False},
        requests={"a": 0.0},
    )
    metrics = quiet(series).result()
    assert metrics.needless_fgd_s + metrics.needless_defer_s == 0.0


@pytest.mark.parametrize(("source", "own", "other"), [("fgd", 100.0, 0.0), ("vt", 0.0, 100.0)])
def test_a_call_with_no_zone_open_or_asking_is_needless_for_every_source(
    house: House, source: str, own: float, other: float
):
    """Zone a is short but shut with no demand at all."""
    series = quiet(Series(house)).add(
        10, called=True, source=source, short={"a": 1.0}, demand={"a": 0.0}
    )
    metrics = quiet(series).result()
    assert metrics.needless_fgd_s == own
    assert metrics.needless_defer_s == other


def test_a_zone_without_a_demand_reading_does_not_need_the_call(house: House):
    series = quiet(Series(house)).add(10, called=True, short={"a": 1.0}, demand={"a": None})
    assert quiet(series).result().needless_fgd_s == 100.0


def test_the_need_is_the_short_zones_own_not_another_zones_opening(house: House):
    """Zone a is short but shut and silent; zone b is open and asking but not short."""
    series = quiet(Series(house)).add(
        10,
        called=True,
        short={"a": 1.0},
        demand={"a": 0.0},
        open_zones=frozenset({"b"}),
        asked={"b": True},
    )
    assert quiet(series).result().needless_fgd_s == 100.0


@pytest.fixture
def broken_a(house: House) -> House:
    zones = (replace(house.zones[0], broken=True), *house.zones[1:])
    return replace(house, zones=zones)


def test_a_broken_zone_cold_open_and_asking_does_not_make_a_call_needed(broken_a: House):
    series = quiet(Series(broken_a)).add(
        10,
        called=True,
        short={"a": 2.0},
        demand={"a": 0.8},
        open_zones=frozenset({"a"}),
        asked={"a": True},
        requests={"a": 1.0},
    )
    metrics = quiet(series).result()
    assert metrics.needless_fgd_s == 100.0


def test_a_healthy_zone_short_and_open_still_makes_the_call_needed_beside_a_broken_one(
    broken_a: House,
):
    series = quiet(Series(broken_a)).add(
        10,
        called=True,
        short={"a": 2.0, "b": 0.125},
        open_zones=frozenset({"a", "b"}),
    )
    assert quiet(series).result().needless_fgd_s == 0.0


# --- the reset request: a zone at its setpoint that holds a valve wide open (D-28 1, D-33 1) --
#
# A zone needs heat while it holds a reset request in G36's form on VT's demand: on at 0.95 or
# more, held until the demand is under 0.85 (D-33 1; the first draft held it to 0.10). The values
# below sit exactly on the constants' own decimal literals (0.95 and 0.85) or well clear of them
# (0.94, 0.8499, 0.84): the boundaries are the literal values, not an epsilon's width.

PLANT_ON, PLANT_OFF = 0.95, 0.85


def _phases(
    house: House,
    steps: list[tuple[float | None, bool]],
    *,
    zone: str = "a",
    source: str = "fgd",
    each: int = 5,
    **fields: Any,
) -> RunMetrics:
    """A zone at its setpoint (no shortfall) whose demand follows ``steps`` (demand, called):
    every step lasts ``each`` records of 10 s, and the series ends quiet."""
    series = quiet(Series(house))
    for demand, called in steps:
        series.add(each, called=called, source=source, demand={zone: demand}, **fields)
    return quiet(series).result()


def _needless_s(metrics: RunMetrics) -> float:
    return metrics.needless_fgd_s + metrics.needless_defer_s


@pytest.mark.parametrize("source", ["fgd", "vt"])
def test_a_zone_at_its_setpoint_with_its_valve_wide_open_needs_the_call(house: House, source: str):
    metrics = _phases(house, [(0.95, True)], source=source)
    assert _needless_s(metrics) == 0.0


@pytest.mark.parametrize("source", ["fgd", "vt"])
def test_the_request_is_held_while_the_demand_stays_in_the_band(house: House, source: str):
    """0.95 sets it; 0.90, 0.86 and exactly 0.85 do not release it; the call stays needed."""
    steps = [(0.95, True), (0.90, True), (0.86, True), (PLANT_OFF, True)]
    assert _needless_s(_phases(house, steps, source=source)) == 0.0


@pytest.mark.parametrize(("source", "own", "other"), [("fgd", 50.0, 0.0), ("vt", 0.0, 50.0)])
@pytest.mark.parametrize("released_at", [0.8499, 0.84, 0.5, 0.0])
def test_a_demand_under_85_per_cent_releases_it_and_the_call_is_needless_again(
    house: House, source: str, own: float, other: float, released_at: float
):
    steps = [(0.95, True), (0.9, True), (released_at, True)]  # the last phase: 5 records = 50 s
    metrics = _phases(house, steps, source=source)
    assert metrics.needless_fgd_s == own
    assert metrics.needless_defer_s == other


def test_a_demand_falling_from_the_top_to_half_is_needless_from_that_step(house: House):
    """No zone short: the call is needed while the valve is wide open, not on its way down."""
    metrics = _phases(house, [(0.95, True), (0.5, True), (0.5, True)])
    assert _needless_s(metrics) == 100.0


def test_a_demand_of_exactly_85_per_cent_still_holds_it(house: House):
    metrics = _phases(house, [(0.95, True), (PLANT_OFF, True)])
    assert _needless_s(metrics) == 0.0


@pytest.mark.parametrize(
    ("demand", "latched"),
    [(PLANT_ON, True), (0.9500001, True), (1.0, True), (0.9499, False), (0.94, False)],
)
def test_the_request_is_set_at_95_per_cent_and_not_under(
    house: House, demand: float, latched: bool
):
    """The demand then settles at 0.90 (in the band): a latch holds the call needed, no latch
    does not."""
    metrics = _phases(house, [(demand, True), (0.90, True)])
    assert (_needless_s(metrics) == 0.0) is latched


def test_a_demand_that_never_reached_the_top_does_not_latch(house: House):
    """0.94 from cold, then down through the band: nothing was ever set."""
    metrics = _phases(house, [(0.94, True), (0.5, True), (0.11, True)])
    assert _needless_s(metrics) == 150.0  # three phases of 50 s, none of them needed


def test_the_request_is_set_again_by_a_new_peak(house: House):
    steps = [(0.95, True), (0.0, True), (0.95, True), (0.9, True)]
    metrics = _phases(house, steps)
    assert _needless_s(metrics) == 50.0  # only the released stretch between


def test_no_reading_neither_sets_nor_releases_it(house: House):
    """None from cold sets nothing; None while latched holds it."""
    never = _phases(house, [(None, True), (0.5, True)])
    assert _needless_s(never) == 100.0
    held = _phases(house, [(0.95, True), (None, True), (0.9, True), (None, True)])
    assert _needless_s(held) == 0.0


def test_the_request_follows_the_demand_when_the_boiler_is_not_called(house: House):
    """The latch is a state of the demand, whether or not anything is called: set while not
    called, it still holds a later call needed."""
    metrics = _phases(house, [(0.95, False), (0.9, True)])
    assert _needless_s(metrics) == 0.0


def test_the_request_set_before_the_measured_days_still_holds_in_them(house: House):
    series = Series(house, measured_from_s=600.0).add(60, demand={"a": 0.95})  # the warm-up
    series.add(5, called=True, demand={"a": 0.9})
    assert _needless_s(quiet(series).result()) == 0.0


def test_a_broken_zones_request_never_counts(broken_a: House):
    metrics = _phases(broken_a, [(0.95, True), (0.5, True), (0.11, True)])
    assert _needless_s(metrics) == 150.0


def test_one_zones_request_does_not_stand_for_another(house: House):
    """Zone a latched at 0.95; zone b is at its setpoint with 0.5, never set: still, a holds."""
    series = quiet(Series(house))
    series.add(5, called=True, demand={"a": 0.95, "b": 0.5})
    series.add(5, called=True, demand={"a": 0.0999, "b": 0.5})  # a released; b was never set
    metrics = quiet(series).result()
    assert _needless_s(metrics) == 50.0


def test_a_call_with_nothing_latched_and_nothing_short_is_still_needless(house: House):
    """#2345's waste: calls made by maintenance openings or summed halves while nobody is short."""
    metrics = _phases(house, [(0.5, True), (0.3, True), (0.1, True)])
    assert _needless_s(metrics) == 150.0


def test_a_short_zone_needs_the_call_whether_or_not_it_is_latched(house: House):
    """The older rule stays: a zone short by 0.125 K and open needs heat."""
    series = quiet(Series(house)).add(
        10, called=True, short={"a": 0.125}, open_zones=frozenset({"a"}), demand={"a": 0.0999}
    )
    assert _needless_s(quiet(series).result()) == 0.0


def test_a_call_while_every_zone_is_barely_short_is_needless(house: House):
    short = {"a": 0.0625, "b": 0.0625, "s": 0.0625}
    series = quiet(Series(house)).add(10, called=True, short=short)
    metrics = quiet(series).result()
    assert metrics.needless_fgd_s == 100.0
    assert metrics.needless_defer_s == 0.0


def test_a_needless_call_is_split_by_who_decided(house: House):
    series = quiet(Series(house)).add(10, called=True, source="fgd")
    series.add(7, called=True, source="vt")
    metrics = quiet(series).result()
    assert metrics.needless_fgd_s == 100.0
    assert metrics.needless_defer_s == 70.0


def test_no_call_is_never_needless(house: House):
    metrics = quiet(Series(house)).add(100, called=False).result()
    assert metrics.needless_fgd_s == 0.0
    assert metrics.needless_defer_s == 0.0


def test_the_warm_call_needs_every_zone_above_setpoint_plus_a_tenth(house: House):
    warm = {"a": 21.125, "b": 21.125, "s": 21.125}
    series = quiet(Series(house)).add(10, called=True, true=warm)
    assert quiet(series).result().warm_call_s == 100.0
    one_short = Series(house).add(10, called=True, true={**warm, "b": 20.875})
    assert quiet(one_short).result().warm_call_s == 0.0
    barely = Series(house).add(10, called=True, true={**warm, "b": 21.0625})
    assert quiet(barely).result().warm_call_s == 0.0  # 0.0625 K over: not yet over 0.1 K


# --- the call into nothing -------------------------------------------------------------


def test_a_burn_with_no_zone_open_is_a_burn_into_the_bypass_split_by_source(house: House):
    series = quiet(Series(house)).add(5, called=True, burner_w=7200.0, source="fgd")
    series.add(3, called=True, burner_w=7200.0, source="vt")
    metrics = quiet(series).result()
    assert metrics.bypass_fire_fgd_s == 50.0
    assert metrics.bypass_fire_defer_s == 30.0
    assert metrics.call_unopen_fgd_s == 50.0
    assert metrics.call_unopen_defer_s == 30.0


def test_with_a_zone_open_neither_counts(house: House):
    series = quiet(Series(house)).add(10, called=True, burner_w=7200.0, open_zones=frozenset({"a"}))
    metrics = quiet(series).result()
    assert metrics.bypass_fire_fgd_s == metrics.bypass_fire_defer_s == 0.0
    assert metrics.call_unopen_fgd_s == metrics.call_unopen_defer_s == 0.0


@pytest.mark.parametrize(
    ("drawn_w", "seconds"),
    [
        (1000.0, 50.0),  # one small zone open: far under the burner's minimum output
        (7199.0, 50.0),
        (7200.0, 0.0),  # as much as the minimum: the burner has somewhere to put its heat
        (9000.0, 0.0),
    ],
)
def test_a_burner_firing_into_open_emitters_that_cannot_take_its_minimum_is_low_flow(
    house: House, drawn_w: float, seconds: float
):
    assert house.boiler.min_w == 7200.0
    series = quiet(Series(house)).add(
        5, called=True, burner_w=7200.0, open_zones=frozenset({"a"}), emitted={"a": drawn_w}
    )
    metrics = quiet(series).result()
    assert metrics.lowflow_fire_s == seconds
    assert metrics.bypass_fire_fgd_s == 0.0  # it is not the bypass: a zone is open


def test_low_flow_adds_up_what_every_open_emitter_gives(house: House):
    """Two small draws that together reach the minimum are not low flow; apart, each is."""
    open_both = frozenset({"a", "b"})
    together = quiet(Series(house)).add(
        5, called=True, burner_w=7200.0, open_zones=open_both, emitted={"a": 3600.0, "b": 3600.0}
    )
    assert quiet(together).result().lowflow_fire_s == 0.0
    apart = quiet(Series(house)).add(
        5, called=True, burner_w=7200.0, open_zones=open_both, emitted={"a": 3000.0, "b": 3000.0}
    )
    assert quiet(apart).result().lowflow_fire_s == 50.0


def test_low_flow_is_not_counted_with_the_burner_off(house: House):
    series = quiet(Series(house)).add(
        5, called=True, burner_w=0.0, open_zones=frozenset({"a"}), emitted={"a": 1000.0}
    )
    assert quiet(series).result().lowflow_fire_s == 0.0


def test_a_burn_with_every_valve_shut_is_the_bypass_and_not_low_flow(house: House):
    series = quiet(Series(house)).add(5, called=True, burner_w=7200.0)
    metrics = quiet(series).result()
    assert metrics.bypass_fire_fgd_s == 50.0
    assert metrics.lowflow_fire_s == 0.0


def test_low_flow_counts_only_the_measured_days(house: House):
    series = Series(house, measured_from_s=600.0).add(
        60, called=True, burner_w=7200.0, open_zones=frozenset({"a"}), emitted={"a": 1000.0}
    )
    series.add(5, called=True, burner_w=7200.0, open_zones=frozenset({"a"}), emitted={"a": 1000.0})
    assert quiet(series).result().lowflow_fire_s == 50.0


def test_a_burner_still_firing_after_the_call_ends_is_a_bypass_burn_not_an_unopen_call(
    house: House,
):
    series = quiet(Series(house)).add(4, called=False, burner_w=7200.0)
    metrics = quiet(series).result()
    assert metrics.bypass_fire_fgd_s == 40.0
    assert metrics.call_unopen_fgd_s == 0.0


def test_a_call_with_the_burner_off_on_its_band_is_an_unopen_call_not_a_burn(house: House):
    series = quiet(Series(house)).add(4, called=True, burner_w=0.0)
    metrics = quiet(series).result()
    assert metrics.bypass_fire_fgd_s == 0.0
    assert metrics.call_unopen_fgd_s == 40.0


# --- calls, flips, chatter, spells -----------------------------------------------------


def test_call_starts_count_each_rise_of_the_call(house: House):
    series = quiet(Series(house)).add(10, called=True)
    series.add(10).add(10, called=True).add(10).add(10, called=True)
    metrics = quiet(series).result()
    assert metrics.call_starts == 3


def test_flips_per_hour_have_a_maximum_and_a_mean(house: House):
    series = Series(house)
    for asking in (False, True, False, True, False, True):  # 5 changes in the first hour
        series.add(60, asked={"a": asking})
    for asking in (True, False, True):  # 2 changes in the second (the first hour ended asking)
        series.add(120, asked={"a": asking})
    metrics = series.result()
    assert _zone(metrics, "a").flips_max_h == 5
    assert _zone(metrics, "a").flips_mean_h == pytest.approx(3.5)
    assert _zone(metrics, "b").flips_max_h == 0


@pytest.mark.parametrize(
    ("spells", "chatter"),
    [([5], 1), ([6], 0), ([5, 6], 1), ([5, 5], 2), ([12, 60], 0)],
)
def test_asking_spells_under_a_minute_are_chatter(house: House, spells: list[int], chatter: int):
    series = Series(house).add(100)
    for steps in spells:
        series.add(steps, asked={"a": True}).add(100)
    assert _zone(series.result(), "a").chatter == chatter


def test_call_spells_under_a_minute_are_counted_by_who_decided(house: House):
    series = Series(house).add(100)
    series.add(5, called=True, source="fgd").add(100)
    series.add(6, called=True, source="fgd").add(100)  # a minute: not under it
    series.add(5, called=True, source="vt").add(100)
    series.add(4, called=True, source="vt").add(100)
    metrics = series.result()
    assert metrics.short_spells_fgd == 1
    assert metrics.short_spells_defer == 2


# --- the demand's windows --------------------------------------------------------------


def test_window_means_are_taken_while_the_zone_is_near_its_setpoint(house: House):
    series = Series(house)
    for mean in (0.2, 0.2, 0.2, 0.2, 0.2, 0.2, 0.2, 0.2, 0.2, 0.8):  # 10 windows of 300 s
        series.add(30, demand={"a": mean}, short={"b": 1.0})
    metrics = series.result()
    p50, p90, highest = _zone(metrics, "a").window_means or (math.nan,) * 3
    assert p50 == pytest.approx(0.2)
    assert highest == pytest.approx(0.8)
    assert 0.2 <= p90 <= 0.8
    assert _zone(metrics, "b").window_means is None  # never within ±0.1 K: no window


def test_window_means_of_a_steady_demand(house: House):
    series = Series(house).add(300, demand={"a": 0.25})
    assert _zone(series.result(), "a").window_means == pytest.approx((0.25, 0.25, 0.25))


# --- zone groups -----------------------------------------------------------------------


def test_halves_of_one_group_call_only_by_the_double_count(house: House):
    grouped = replace(house, groups=(("a", "b"),))
    both = frozenset({"a", "b"})  # the house counts a request only while its zone is open
    series = quiet(Series(grouped)).add(
        10, called=True, open_zones=both, requests={"a": 0.5, "b": 0.5}
    )
    assert quiet(series).result().group_only_s == 100.0  # ½ + ½ = 1 calls; the group's max ½ not


def test_a_group_whose_largest_request_calls_alone_is_not_counted(house: House):
    grouped = replace(house, groups=(("a", "b"),))
    both = frozenset({"a", "b"})
    series = quiet(Series(grouped)).add(
        10, called=True, open_zones=both, requests={"a": 1.0, "b": 0.0}
    )
    assert quiet(series).result().group_only_s == 0.0


def test_a_group_with_a_zone_outside_it_calls_by_the_sum_of_the_largest(house: House):
    grouped = replace(house, groups=(("a", "b"),))
    requests = {"a": 0.5, "b": 0.5, "s": 0.5}  # the group's ½ + s's ½ = 1: still calls
    series = quiet(Series(grouped)).add(
        10, called=True, open_zones=frozenset({"a", "b", "s"}), requests=requests
    )
    assert quiet(series).result().group_only_s == 0.0


def test_without_groups_or_without_a_call_nothing_is_group_only(house: House):
    both = frozenset({"a", "b"})
    series = quiet(Series(house)).add(
        10, called=True, open_zones=both, requests={"a": 0.5, "b": 0.5}
    )
    assert quiet(series).result().group_only_s == 0.0
    grouped = replace(house, groups=(("a", "b"),))
    idle = quiet(Series(grouped)).add(
        10, called=False, open_zones=both, requests={"a": 0.5, "b": 0.5}
    )
    assert quiet(idle).result().group_only_s == 0.0


# --- gas, starts, burns ----------------------------------------------------------------


def test_gas_is_the_output_over_the_efficiency(house: House):
    series = quiet(Series(house)).add(360, called=True, burner_w=12000.0)  # 12 kW for an hour
    metrics = quiet(series).result()
    assert metrics.starts == 0
    assert metrics.gas_kwh == pytest.approx(12.0 / 0.9, rel=1e-9)


def test_a_start_costs_a_little_gas_more(house: House):
    plain = quiet(Series(house)).add(360, called=True, burner_w=12000.0)
    started = quiet(Series(house)).add(1, called=True, burner_w=12000.0, started=True)
    started.add(359, called=True, burner_w=12000.0)
    plain_metrics, started_metrics = quiet(plain).result(), quiet(started).result()
    extra = started_metrics.gas_kwh - plain_metrics.gas_kwh
    assert started_metrics.starts == 1
    # 2.5 s of the burner's output: between 7.2 kW and 24 kW (and over the efficiency)
    assert 2.5 * 7200.0 / 3.6e6 <= extra <= 2.5 * 24000.0 / 3.6e6 / 0.9


def test_burns_are_measured_from_start_to_stop(house: House):
    series = quiet(Series(house))
    for steps in (10, 20, 30):
        series.add(1, called=True, burner_w=7200.0, started=True)
        series.add(steps - 1, called=True, burner_w=7200.0)
        series.add(10)
    metrics = series.result()
    assert metrics.starts == 3
    assert metrics.burn_min_s == 100.0
    assert metrics.burn_median_s == 200.0


def test_the_heat_into_a_zone_is_its_emitters_output_over_time(house: House):
    # 1 kW for an hour; the plan's StepRecord leaves the key open: here the zone's name, as every
    # other per-zone mapping of the record
    series = quiet(Series(house)).add(360, emitted={"a": 1000.0})
    metrics = quiet(series).result()
    assert _zone(metrics, "a").heat_kwh == pytest.approx(1.0)
    assert _zone(metrics, "b").heat_kwh == 0.0


@pytest.mark.parametrize(("room", "warm_kwh"), [(21.125, 1.0), (21.0625, 0.0), (20.0, 0.0)])
def test_heat_into_a_zone_above_its_setpoint_plus_a_tenth_is_warm_heat(
    house: House, room: float, warm_kwh: float
):
    series = quiet(Series(house)).add(360, true={"a": room}, emitted={"a": 1000.0})
    assert quiet(series).result().warm_heat_kwh == pytest.approx(warm_kwh)


# --- defers and flags ------------------------------------------------------------------


def test_defer_time_is_summed_by_reason(house: House):
    series = quiet(Series(house))
    # the reasons the simulator gives now: the plugin blind (VT's thresholds decide), and the
    # core's own two (wrong parameters, no clock); the start-up gate's reasons are gone
    series.add(10, source="vt", defer_reason="blind")
    series.add(5, source="vt", defer_reason="bad_params")
    series.add(10)
    series.add(3, source="vt", defer_reason="no_clock")
    series.add(4, source="vt", defer_reason="blind")
    defers = quiet(series).result().defer_s
    assert defers["blind"] == 140.0
    assert defers["bad_params"] == 50.0
    assert defers["no_clock"] == 30.0
    assert sum(defers.values()) == 220.0  # the steps with no reason are not defers
    assert not {"starting", "resuming", "vt_unknown"} & set(defers)


def test_a_run_with_no_defer_has_none_to_report(house: House):
    defers = quiet(Series(house)).add(50).result().defer_s
    assert sum(defers.values()) == 0.0


def test_the_flags_are_handed_on_and_a_zone_can_hold_two(house: House):
    flags = {
        "a": (("rogue", 7200.0), ("never_open", 9000.0)),
        "b": (("rogue", 3600.0),),
    }
    metrics = quiet(Series(house)).add(10).result(flags)
    assert dict(metrics.flags) == flags
    assert len(metrics.flags["a"]) == 2


def test_a_run_with_no_flags_has_none(house: House):
    assert not quiet(Series(house)).add(10).result().flags


def test_the_metrics_of_a_series_are_the_same_whatever_the_order_of_its_zones(house: House):
    first = quiet(quiet(Series(house)).add(100, short={"a": 1.0})).result()
    flipped = replace(house, zones=tuple(reversed(house.zones)))
    second = quiet(quiet(Series(flipped)).add(100, short={"a": 1.0})).result()
    assert {z.name: z for z in first.zones} == {z.name: z for z in second.zones}
