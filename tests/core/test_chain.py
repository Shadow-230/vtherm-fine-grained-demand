"""The zones, the house and VT's delay together, over hours: whole homes, from the need of heat to
the boiler.

Written from the rule, not from the code. ``run`` stands in for VT: the boiler starts a whole delay
(180 s) after the answer became "heat" and stops at once at "no heat"; a "no heat" on the way drops
the start. The home's limit by temperature is set here, 0.2 K, so another default changes nothing;
by power VT's power threshold is 150 W, which a zone of 1000 W reaches at 15 %, and the hysteresis
50 W, so a call by power goes on down to 100 W; the two ways have sums of their own. Every run is
watched by ``Marks``, which judges the answers from the inputs and, by temperature, from two numbers
of the core: a zone's own limit and the least shortage that counts. A "never" has a twin that
starts. Times are in seconds.
"""

from __future__ import annotations

import copy
import math
import random
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field, replace
from itertools import pairwise
from typing import Any

import pytest

from custom_components.vtherm_zone_boiler_demand.core.house import (
    Decision,
    HouseInput,
    HouseReason,
    HouseState,
    Outcome,
    Role,
    ZoneCall,
    decide,
)
from custom_components.vtherm_zone_boiler_demand.core.params import (
    HouseParams,
    Keep,
    Way,
    ZoneParams,
    ZoneSettings,
    least_shortage,
    own_limit,
    usable_power,
    usable_threshold,
    weights,
)
from custom_components.vtherm_zone_boiler_demand.core.reading import wanted_of
from custom_components.vtherm_zone_boiler_demand.core.zone import (
    ZoneInput,
    ZoneResult,
    ZoneState,
    step_zone,
)

A, B = Way.TEMPERATURE, Way.PERCENT
HOUSE = HouseParams(limit_k=0.2, end_k=0.1, hysteresis_w=50.0)
THRESHOLD_W = 150.0
MIDDLE_W = 1000.0
LIMIT = {A: 0.2, B: THRESHOLD_W / MIDDLE_W}
LEFT = {A: 0.5, B: 0.7}
"""A share of a zone's own limit that starts nothing and still holds a call: by power 105 W."""
DELAY_S = 180.0
ZONE = ZoneParams(opening_s=DELAY_S)
SETPOINT = 21.0
HOUR, DAY = 60.0, 24 * 60.0

both_ways = pytest.mark.parametrize("way", [A, B], ids=["temperature", "percent"])


def _at(value: Any, now: float) -> Any:
    """A field of a zone at ``now``: a function of time, or the same all along."""
    return value(now) if callable(value) else value


@dataclass
class Zone:
    """A toy zone: what VT reports of it and how it is set, each the same all along or a function of
    time. Its wish follows its request (``heating`` where it has no percentage)."""

    temperature: Any
    target: Any
    demand: Any
    opening: Any = True
    way: Any = A
    cycle_s: Any = 600.0
    relay: Any = False
    cooling: Any = False
    fresh: Any = True
    window_open: Any = False
    allowed: Any = True
    percent: bool = True
    heating: Any = None
    may_call: Any = True
    own: Any = None
    keep: Any = Keep.WHILE_COLD
    power_w: Any = MIDDLE_W
    weight: Any = None
    """The weight itself, in place of the one its power gives it."""
    counted: Any = True
    """Whether VT counts the zone."""
    state: ZoneState = field(default_factory=ZoneState)

    def reading(self, now: float) -> ZoneInput:
        demand = None if self.percent is False else _at(self.demand, now)
        relay = _at(self.relay, now)
        heating = _at(self.heating, now) if self.percent is False else None
        return ZoneInput(
            heating_allowed=_at(self.allowed, now),
            window_open=_at(self.window_open, now),
            fresh=_at(self.fresh, now),
            demand=demand,
            current=_at(self.temperature, now),
            target=_at(self.target, now),
            opening=_at(self.opening, now),
            cycle_s=_at(self.cycle_s, now),
            wanted=wanted_of(demand, relay, heating),
            cooling=_at(self.cooling, now),
            relay=relay,
        )

    def settings(self, now: float) -> ZoneSettings:
        return ZoneSettings(
            way=_at(self.way, now),
            may_call=_at(self.may_call, now),
            own=_at(self.own, now),
            keep=_at(self.keep, now),
        )


@dataclass(frozen=True)
class Step:
    """One evaluation: what the house was given, what it answered, and VT's boiler after it."""

    now: float
    before: HouseState
    given: HouseInput
    results: tuple[ZoneResult, ...]
    decision: Decision
    boiler: bool

    @property
    def heating(self) -> bool:
        return self.decision.outcome is Outcome.HEAT


def run(
    zones: Sequence[Zone],
    minutes: float,
    *,
    step_s: float = 10.0,
    zone_params: ZoneParams = ZONE,
    house_params: HouseParams = HOUSE,
    delay_s: float = DELAY_S,
    asked: bool = True,
    sees: Callable[[float, bool, bool], tuple[object, object]] | None = None,
    threshold_w: Any = THRESHOLD_W,
) -> list[Step]:
    """Each step: every zone, the house's answer, VT's boiler after ``delay_s``. ``asked`` False:
    the plugin has just started and VT has not asked it yet. ``sees`` changes what the house is told
    of the boiler and of VT's last word (a hand on the boiler, a state not known). ``threshold_w``:
    VT's power threshold, the same all along or a function of time."""
    house, steps = HouseState(), []
    since: float | None = None  # since when VT's last word is "heat"
    marks = Marks(zone_params, house_params, by_vt=sees is None)
    for index in range(round(minutes * 60.0 / step_s) + 1):
        now = index * step_s
        weight = weights({n: _at(z.power_w, now) for n, z in enumerate(zones)})
        inputs, calls, results = {}, {}, []
        for number, zone in enumerate(zones):
            given = zone.reading(now)
            result = step_zone(zone.state, given, zone_params, now)
            zone.state = result.state
            results.append(result)
            if _at(zone.counted, now):
                own = _at(zone.weight, now)
                own = weight[number] if own is None else own
                inputs[number] = given
                power_w = _at(zone.power_w, now)
                calls[number] = ZoneCall(result, zone.settings(now), own, zone.percent, power_w)
        boiler_on: object = since is not None and now - since >= delay_s
        off_taken: object = asked and since is None
        if sees is not None:
            boiler_on, off_taken = sees(now, boiler_on is True, off_taken is True)
        house_given = HouseInput(calls, boiler_on, off_taken, _at(threshold_w, now))  # type: ignore[arg-type]
        decision = decide(house, house_given, house_params, now)
        marks.check(now, inputs, house_given, decision)
        heat = decision.outcome is Outcome.HEAT
        since = (now if since is None else since) if heat else None
        boiler = since is not None and now - since >= delay_s
        steps.append(Step(now, house, house_given, tuple(results), decision, boiler))
        house, asked = decision.state, True
    return steps


# -- the marks: judged from the inputs, never from what the core says of its zones -----------------
#
# By temperature two numbers come from the core, a zone's own limit and the least shortage that
# counts (``own_limit``, ``least_shortage``): ``test_params.py`` holds them against the rule. By
# power the watts are worked out here.

SHORT_S = 120.0
type Watts = dict[Any, float]


@dataclass
class Seen:
    """What can be told of one zone from its inputs alone, erring on the core's side."""

    run: float | None = None
    """Since when its emitter is reported open and wanted, short gaps and pauses let through."""
    away: float | None = None
    """Since when it is not."""
    value: float | None = None
    unread: float | None = None
    """Since when its value is lost; the last one stands for less than 2 min."""
    wish: bool = False
    unasked: float | None = None
    """Since when its request is lost; the last wish stands as long."""
    sure: bool = True
    in_use: bool = True
    reported: bool = False

    def see(
        self, now: float, given: ZoneInput, way: object, percent: object, params: ZoneParams
    ) -> None:
        mode = given.heating_allowed is True and given.window_open is False
        readable = mode and given.current is not None
        self.in_use = not (
            (given.heating_allowed is False and given.fresh is True)
            or given.window_open is True
            or given.cooling is True
        )
        if readable:
            self.sure = given.fresh is True
        if readable and given.wanted is not None:
            self.wish, self.unasked = given.wanted, None
        else:
            self.unasked = now if self.unasked is None else self.unasked
            self.wish = self.wish and now - self.unasked < SHORT_S
        self.reported = readable and given.opening is True and self.wish
        if self.reported:
            self.run = now if self.run is None or self._gone(now, given, params) else self.run
            self.away = None
        else:
            self.away = now if self.away is None else self.away
            if not self.in_use or self._gone(now, given, params):
                self.run = None
        read = None
        if way is A and given.current is not None and given.target is not None:
            read = given.target - given.current
        elif way is B and percent is not False and readable:
            read = given.demand
        if read is not None:
            self.value, self.unread = read, None
        else:
            self.unread = now if self.unread is None else self.unread
            if now - self.unread >= SHORT_S or way not in (A, B):
                self.value = None

    def _gone(self, now: float, given: ZoneInput, params: ZoneParams) -> bool:
        if self.away is None:
            return False
        if given.opening is False and given.relay is not True:
            return True
        return now - self.away >= max(SHORT_S, params.opening_s if given.relay is True else 0.0)


class Marks:
    """What no home may ever see, whatever is reported of it."""

    def __init__(self, zone: ZoneParams, house: HouseParams, by_vt: bool) -> None:
        self.zone, self.house, self.by_vt = zone, house, by_vt
        self.seen: dict[Any, Seen] = {}
        self.heat_since: float | None = None
        self.boiler_since: float | None = None
        self.call = False

    def check(
        self, now: float, inputs: dict[Any, ZoneInput], given: HouseInput, decision: Decision
    ) -> None:
        running = given.boiler_on is True
        through = [name for name, seen in self.seen.items() if self._through(seen)]
        for name, zone_input in inputs.items():
            call = given.zones[name]
            self.seen.setdefault(name, Seen()).see(
                now, zone_input, call.settings.way, call.has_percent, self.zone
            )
        zones = {name: self.seen[name] for name in inputs}
        for name in set(self.seen) - set(inputs):
            del self.seen[name]
        heat, call = decision.outcome is Outcome.HEAT, decision.state.on
        started = running and self.boiler_since is None
        self.boiler_since = (self.boiler_since if not started else now) if running else None
        label = (now, given, decision)

        if self.by_vt and started and self.heat_since is not None:
            assert through, ("the boiler started without one valve open for the whole delay", label)
        live = {name for name in zones if self._live(given.zones[name], zones[name])}
        if call:
            assert live, ("a call with every zone done, silent or out of use", label)
            by_temperature = any(given.zones[name].settings.way is A for name in live)
            assert by_temperature or self._power_holds(live, given, zones), (
                "a call by power alone, under its end",
                label,
            )
        if call and not self.call:
            self._begun(given, zones, label)
        if heat:
            assert call, ("heat without a call", label)
            open_ones = {
                n for n, s in zones.items() if (s.run is not None if running else s.reported)
            }
            assert open_ones, ("heat with no valve open", label)
            may = {n for n in zones if given.zones[n].settings.may_call is not False}
            holding = {n for n in live if self._holds(n, live, may, given, zones)}
            allowed = holding & open_ones
            carriers = {
                n
                for n in live & may
                if given.zones[n].settings.way is not B
                or (zones[n].run is not None and self._power_holds(live, given, zones))
            }
            if running and self.heat_since is not None and carriers:
                allowed |= open_ones & may
            assert allowed, ("heat for no zone that may have it", label)
            if self.boiler_since is not None and now - self.boiler_since > self.zone.opening_s:
                runs = [s.run for s in zones.values() if s.run is not None]
                assert min(runs) <= now - self.zone.opening_s, ("no valve open that long", label)
        self.heat_since = (now if self.heat_since is None else self.heat_since) if heat else None
        self.call = call

    def _through(self, seen: Seen) -> bool:
        return (
            self.heat_since is not None
            and seen.run is not None
            and seen.reported
            and seen.run <= self.heat_since
        )

    def _live(self, call: ZoneCall, seen: Seen) -> bool:
        """Sure, in use, and not at its end."""
        if not (seen.in_use and seen.sure) or seen.value is None:
            return False
        if call.settings.way is A:
            return -seen.value < self.house.end_k - 1e-6
        return seen.value > 0.0

    @staticmethod
    def _in_run(names: Iterable[Any], zones: dict[Any, Seen]) -> set[Any]:
        """Those with their emitter open, short gaps and pauses let through."""
        return {name for name in names if zones[name].run is not None}

    def _watts(self, names: Iterable[Any], given: HouseInput, zones: dict[Any, Seen]) -> Watts:
        """What the zones by power among ``names`` ask for; one without a power for 0 W."""
        return {
            name: (zones[name].value or 0.0) * (usable_power(given.zones[name].power_w) or 0.0)
            for name in names
            if given.zones[name].settings.way is B
        }

    def _at_its_watts(self, watts: Watts, given: HouseInput, less_w: float) -> bool:
        """Whether a zone that may call alone asks for the watts written in for it, its power at
        the most, less ``less_w``."""
        for name, asked in watts.items():
            call = given.zones[name]
            own, power = call.settings.own, usable_power(call.power_w)
            if own is None or power is None or call.settings.may_call is False:
                continue
            if asked > 0.0 and asked >= min(own, power) - less_w - 1e-3:
                return True
        return False

    def _sum_holds(self, live: set[Any], given: HouseInput, zones: dict[Any, Seen]) -> bool:
        """The sum of the zones by power in their run is not under its end."""
        threshold = usable_threshold(given.threshold_w)
        total = math.fsum(self._watts(self._in_run(live, zones), given, zones).values())
        if threshold is None or total <= 0.0:
            return False
        return total >= threshold - self.house.hysteresis_w - 1e-3

    def _power_holds(self, live: set[Any], given: HouseInput, zones: dict[Any, Seen]) -> bool:
        watts = self._watts(self._in_run(live, zones), given, zones)
        return self._sum_holds(live, given, zones) or self._at_its_watts(
            watts, given, self.house.hysteresis_w
        )

    def _holds(
        self, name: Any, live: set[Any], may: set[Any], given: HouseInput, zones: dict[Any, Seen]
    ) -> bool:
        call, value = given.zones[name], zones[name].value
        by_power = call.settings.way is B
        if by_power and not self._power_holds(live, given, zones):
            return False
        if name in may or any(zones[other].run is not None for other in live - {name}):
            return True
        if call.settings.keep is Keep.NEVER:  # a wrong one is the default
            return False
        if by_power:
            return self._sum_holds(live, given, zones)
        own = own_limit(self.house, call.settings, call.weight)
        return value is not None and value >= own - 1e-6

    def _begun(self, given: HouseInput, zones: dict[Any, Seen], label: object) -> None:
        with_part = {}
        for name, seen in zones.items():
            call = given.zones[name]
            if call.settings.way is None or not (
                seen.in_use and seen.sure and seen.run is not None
            ):
                continue
            least = least_shortage(self.house) - 1e-6 if call.settings.way is A else 1e-9
            if seen.value is not None and seen.value >= least:
                with_part[name] = seen
        short = {n: s for n, s in with_part.items() if given.zones[n].settings.way is A}
        asks = {n: s for n, s in with_part.items() if given.zones[n].settings.way is B}
        by_temperature = any(seen.reported for seen in short.values()) and (
            len(short) > 1 or all(self._by_itself(n, s, given) for n, s in short.items())
        )
        by_power = any(seen.reported for seen in asks.values()) and self._enough(asks, given)
        assert by_temperature or by_power, ("begun by no way with an open valve and enough", label)

    def _by_itself(self, name: Any, seen: Seen, given: HouseInput) -> bool:
        call = given.zones[name]
        assert seen.value is not None
        own = own_limit(self.house, call.settings, call.weight)
        return call.settings.may_call is not False and seen.value >= own - 1e-6

    def _enough(self, asks: dict[Any, Seen], given: HouseInput) -> bool:
        """The start by power: the watts reach VT's threshold, the largest of them no more than the
        others' together where its zone may not call alone, or a zone is at its own watts."""
        watts = self._watts(asks, given, asks)
        largest = max(watts, key=watts.__getitem__)
        total = math.fsum(watts.values())
        if given.zones[largest].settings.may_call is False:
            total = min(total, 2.0 * (total - watts[largest]))
        threshold = usable_threshold(given.threshold_w)
        reached = threshold is not None and total >= threshold - 1e-3
        return reached or self._at_its_watts(watts, given, 0.0)


# -- small helpers ---------------------------------------------------------------------------------


def parts(decision: Decision, given: HouseInput, way: Way) -> float:
    """What the parts of the zones of ``way`` add up to."""
    return math.fsum(
        share.part
        for name, share in decision.zones.items()
        if given.zones[name].settings.way is way
    )


def sized(way: Way, size: float) -> dict[str, Any]:
    """A zone ``size`` times a middle one: by temperature its weight, by per cent its watts."""
    return {"weight": size} if way is A else {"power_w": MIDDLE_W * size}


def asking(way: Way, share: Any, size: float = 1.0, **changes: Any) -> Zone:
    """A zone that fills ``share`` of its own limit in its way, its valve open unless said
    otherwise. What its way does not read says the opposite: a zone by temperature asks for 2 %,
    one by per cent is 1 K too warm."""
    limit = LIMIT[way] / size
    if way is A:
        own = {"temperature": lambda now: SETPOINT - _at(share, now) * limit, "demand": 0.02}
    else:
        own = {"temperature": SETPOINT + 1.0, "demand": lambda now: _at(share, now) * limit}
    return Zone(**{"target": SETPOINT, "way": way, **own, **sized(way, size), **changes})


def cold(way: Way, **changes: Any) -> Zone:
    """5 K short, or asking for all of its heat."""
    return asking(way, 25.0 if way is A else 1.0 / 0.15, **changes)


def warm(**changes: Any) -> Zone:
    """A room 1 K too warm, its valve open a little."""
    return Zone(SETPOINT + 1.0, SETPOINT, 0.03, **changes)


def before(moment: float, first: Any, then: Any) -> Callable[[float], Any]:
    """``first`` until ``moment``, ``then`` from it on."""
    return lambda now: first if now < moment else then


def between(start: float, stop: float, inside: Any, outside: Any) -> Callable[[float], Any]:
    return lambda now: inside if start <= now < stop else outside


def phases(on_s: float, cycle_s: float, start: float = 0.0) -> Callable[[float], bool]:
    """A relay: on for the first ``on_s`` of each cycle from ``start``, off before it."""
    return lambda now: now >= start and (now - start) % cycle_s < on_s


def floor(
    way: Way, demand: float = 0.2, short: Any = 1.0, start: float = 0.0, **changes: Any
) -> Zone:
    """A floor on a relay with a 30-min cycle, 1 K short, asking for 20 %: on for 6 min in 30."""
    given: dict[str, Any] = {
        "temperature": lambda now: SETPOINT - _at(short, now),
        "target": SETPOINT,
        "demand": demand,
        "opening": None if "opening" in changes else phases(demand * 1800.0, 1800.0, start),
        "cycle_s": 1800.0,
        "relay": True,
        "way": way,
        **changes,
    }
    return Zone(**given)


def spans(steps: Sequence[Step], holds: Callable[[Step], bool]) -> list[tuple[float, float | None]]:
    """When ``holds`` is true: from the first evaluation to the first without (None: to the end)."""
    found: list[tuple[float, float | None]] = []
    since: float | None = None
    for step in steps:
        if holds(step) and since is None:
            since = step.now
        elif not holds(step) and since is not None:
            found.append((since, step.now))
            since = None
    return [*found, (since, None)] if since is not None else found


def heat(steps: Sequence[Step]) -> list[tuple[float, float | None]]:
    return spans(steps, lambda step: step.heating)


def boiler(steps: Sequence[Step]) -> list[tuple[float, float | None]]:
    return spans(steps, lambda step: step.boiler)


def call(steps: Sequence[Step]) -> list[tuple[float, float | None]]:
    return spans(steps, lambda step: step.decision.state.on)


def at(steps: Sequence[Step], now: float) -> Step:
    return next(step for step in steps if step.now == now)


# -- the start -------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("way", "small", "enough", "threshold_w", "own"),
    [
        (A, 0.19, 0.2, THRESHOLD_W, None),
        (B, 0.14, 0.15, THRESHOLD_W, None),
        (B, 0.34, 0.35, 350.0, None),
        (B, 0.99, 1.0, 1000.0, None),
        (B, 0.29, 0.3, 350.0, 300.0),
        (B, 0.29, 0.3, 1200.0, 300.0),
        (B, 0.29, 0.3, None, 300.0),
    ],
    ids=[
        "0.19 K",
        "14 % of 1000 W, 150 W needed",
        "34 %, 350 W needed",
        "99 %, 1000 W needed",
        "290 W, 300 W written in",
        "290 W, 300 W written in, 1200 W needed",
        "290 W, 300 W written in, no threshold",
    ],
)
def test_a_small_need_never_starts(
    way: Way, small: float, enough: float, threshold_w: float | None, own: float | None
) -> None:
    def zone(value: float) -> Zone:
        if way is A:
            return Zone(SETPOINT - value, SETPOINT, 1.0)
        return Zone(SETPOINT - 5.0, SETPOINT, value, way=B, own=own)

    assert call(run([zone(small)], DAY, step_s=60.0, threshold_w=threshold_w)) == []
    steps = run([zone(enough)], HOUR, threshold_w=threshold_w)
    assert (heat(steps), boiler(steps)) == ([(0.0, None)], [(180.0, None)])


def test_zones_that_ask_for_little_start_by_their_watts_together() -> None:
    """Three at 5 % of 1000 W are at the 150 W; at 4.9 %, or by turns at 145 W, never."""

    def by_turns(number: int) -> Callable[[float], float]:
        return lambda now: 0.055 if (now // 300.0 + number) % 3 else 0.035

    def zones(demand: Callable[[int], Any]) -> list[Zone]:
        return [Zone(SETPOINT, SETPOINT, demand(number), way=B) for number in range(3)]

    assert call(run(zones(by_turns), 6 * HOUR, step_s=60.0)) == []
    assert call(run(zones(lambda _: 0.049), 6 * HOUR, step_s=60.0)) == []
    assert heat(run(zones(lambda _: 0.05), HOUR)) == [(0.0, None)]


@both_ways
@pytest.mark.parametrize(
    ("delay_s", "opening_s"),
    [(0.0, 0.0), (60.0, 60.0), (180.0, 180.0), (600.0, 600.0), (60.0, 180.0), (0.0, 180.0)],
    ids=["0 or not set", "60 s", "180 s", "600 s", "60 s, never read", "0, never read"],
)
def test_every_start_waits_the_whole_delay(way: Way, delay_s: float, opening_s: float) -> None:
    timing: dict[str, Any] = {"delay_s": delay_s, "zone_params": ZoneParams(opening_s=opening_s)}
    steps = run([asking(way, 1.0)], 30.0, **timing)
    assert (heat(steps), boiler(steps)) == ([(0.0, None)], [(delay_s, None)])
    unknown = run([asking(way, 1.0)], 30.0, sees=lambda now, on, off: (None, off), **timing)
    assert (heat(unknown), boiler(unknown)) == ([(0.0, None)], [(delay_s, None)])
    begun = run([asking(way, 1.0)], 30.0, asked=False, **timing)  # VT has not asked yet
    assert (heat(begun), boiler(begun)) == ([(10.0, None)], [(10.0 + delay_s, None)])
    opened = run([asking(way, 1.0, opening=before(300.0, False, True))], 30.0, **timing)
    assert (heat(opened), boiler(opened)) == ([(300.0, None)], [(300.0 + delay_s, None)])


@both_ways
@pytest.mark.parametrize("other", [False, None, "open", 1], ids=repr)
def test_only_open_valves_count(way: Way, other: object) -> None:
    half = asking(way, 0.5)
    assert call(run([half, asking(way, 0.5, opening=other)], HOUR)) == []
    assert heat(run([asking(way, 0.5), asking(way, 0.5)], HOUR)) == [(0.0, None)]


def test_a_valve_held_open_by_a_hand_does_not_count() -> None:
    assert call(run([asking(A, 0.5), asking(A, 0.5, demand=0.0)], HOUR)) == []
    assert call(run([cold(A, demand=0.0)], HOUR)) == []
    assert heat(run([asking(A, 0.5), asking(A, 0.5, demand=0.01)], HOUR)) == [(0.0, None)]


@pytest.mark.parametrize(
    ("zones", "starts"),
    [
        (lambda: [asking(A, 0.5), asking(A, 0.5)], True),
        (lambda: [asking(B, 0.5), asking(B, 0.5)], True),
        (lambda: [asking(A, 0.5), asking(B, 0.5)], False),
        (lambda: [asking(A, 0.5), asking(B, 0.074 / 0.15)], False),
        (lambda: [Zone(20.95, 21.0, 0.5, power_w=2000.0), *powers(20.9, 22.0)], True),
        (lambda: [Zone(22.0, 21.0, 0.5, power_w=2000.0), *powers(20.9, 20.8)], True),
        (lambda: [Zone(22.0, 21.0, 0.5, power_w=2000.0), *powers(20.9, 20.82)], False),
        (lambda: [Zone(20.95, 21.0, 0.5, power_w=2000.0), *powers(20.92, 22.0)], False),
    ],
    ids=[
        "0.1 K twice",
        "7.5 % twice",
        "0.1 K and 7.5 %: not added",
        "0.1 K and 7.4 %",
        "2000 W 0.05 K, 1000 W 0.1 K",
        "1000 W 0.1 K, 500 W 0.2 K",
        "1000 W 0.1 K, 500 W 0.18 K",
        "2000 W 0.05 K, 1000 W 0.08 K",
    ],
)
def test_two_halves_start(zones: Callable[[], list[Zone]], starts: bool) -> None:
    assert heat(run(zones(), HOUR)) == ([(0.0, None)] if starts else [])


def powers(middle: float, small: float) -> list[Zone]:
    """A room of 1000 W and one of 500 W at these temperatures."""
    return [
        Zone(middle, SETPOINT, 0.5, power_w=1000.0),
        Zone(small, SETPOINT, 0.5, power_w=500.0),
    ]


def test_by_temperature_a_written_limit_is_the_zones_own_measure() -> None:
    def short(value: float) -> Zone:
        return Zone(SETPOINT - value, SETPOINT, 0.5, own=0.5)

    assert call(run([short(0.49)], DAY, step_s=60.0)) == []
    assert heat(run([short(0.5)], HOUR)) == [(0.0, None)]
    assert call(run([short(0.3), asking(A, 0.35)], HOUR)) == []
    assert heat(run([short(0.3), asking(A, 0.4)], HOUR)) == [(0.0, None)]


@pytest.mark.parametrize(
    ("own", "first", "second", "starts"),
    [
        (None, 0.11, 0.07, True),  # 180 W of 150
        (120.0, 0.11, 0.07, True),  # under its own watts nothing is held back
        (120.0, 0.11, 0.0, False),
        (120.0, 0.12, 0.0, True),  # its own watts
        (120.0, 0.11, 0.04, True),
        (120.0, 0.11, 0.039, False),  # 149 W
        (120.0, 0.119, 0.03, False),
        (120.0, 0.119, 0.031, True),
        (140.0, 0.075, 0.074, False),  # 149 W
        (140.0, 0.08, 0.07, True),
    ],
)
def test_by_power_a_zone_under_its_own_watts_adds_them_all(
    own: float | None, first: float, second: float, starts: bool
) -> None:
    zones = [
        Zone(SETPOINT, SETPOINT, first, way=B, own=own),
        Zone(SETPOINT, SETPOINT, second, way=B),
    ]
    assert heat(run(zones, HOUR)) == ([(0.0, None)] if starts else [])


@pytest.mark.parametrize(
    ("short", "request_", "starts"),
    [(0.12, 0.09, False), (0.19, 0.14, False), (0.2, 0.09, True), (0.12, 0.15, True)],
    ids=["0.6 and 0.6", "both just under", "temperature alone", "power alone"],
)
def test_the_two_sums_are_never_added(short: float, request_: float, starts: bool) -> None:
    zones = [Zone(SETPOINT - short, SETPOINT, 0.5), Zone(SETPOINT, SETPOINT, request_, way=B)]
    steps = run(zones, 2 * HOUR)
    assert (heat(steps), call(steps)) == (([(0.0, None)], [(0.0, None)]) if starts else ([], []))


@both_ways
def test_not_alone(way: Way) -> None:
    far = {"may_call": False}
    assert call(run([cold(way, **far)], DAY, step_s=60.0)) == []
    assert call(run([cold(way, **far), asking(way, 0.4, size=0.5)], HOUR)) == []
    steps = run([cold(way, **far), asking(way, 0.5, size=0.5)], HOUR)
    assert (heat(steps), boiler(steps)) == ([(0.0, None)], [(180.0, None)])


@both_ways
def test_taken_back(way: Way) -> None:
    steps = run([asking(way, before(90.0, 1.0, 0.5))], HOUR)
    assert (heat(steps), boiler(steps), call(steps)) == ([(0.0, 90.0)], [], [(0.0, 90.0)])
    steps = run([asking(way, before(190.0, 1.0, LEFT[way]))], HOUR)
    assert (heat(steps), boiler(steps)) == ([(0.0, None)], [(180.0, None)])
    within = run([asking(way, before(90.0, 1.0, LEFT[way]))], HOUR)  # by power not on the edge
    assert boiler(within) == ([] if way is A else [(180.0, None)])


# -- to the end ------------------------------------------------------------------------------------


def falling(way: Way, end_s: float) -> Callable[[float], float]:
    """A share of the limit that falls from 1.5 to the end at ``end_s`` and on, by power to a
    request of 0."""
    last, least = (-0.5, -math.inf) if way is A else (100.0 / THRESHOLD_W, 0.0)
    return lambda now: max(1.5 + (last - 1.5) * now / end_s, least)


@both_ways
def test_a_call_goes_on_to_the_end(way: Way) -> None:
    """Long under the measure: by temperature to 0.1 K above the setpoint, by power until it asks
    for less than 100 W (at 100 W it goes on)."""
    over = 3000.0 if way is A else 3010.0
    steps = run([asking(way, falling(way, 3000.0))], 2 * HOUR)
    assert (heat(steps), call(steps)) == ([(0.0, over)], [(0.0, over)])
    assert parts(at(steps, 2000.0).decision, at(steps, 2000.0).given, way) < 1.0


def test_by_temperature_each_zone_has_its_own_end() -> None:
    each = run([asking(A, falling(A, 3000.0)), asking(A, falling(A, 6000.0))], 2 * HOUR)
    assert at(each, 2990.0).decision.zones[0].member == "caller"
    assert at(each, 3000.0).decision.zones[0].member is None
    assert call(each) == [(0.0, 6000.0)]


def test_by_power_the_zones_have_one_end_together() -> None:
    """The hall called and asks for 30 W from 1000 s on, with the bath's 75 W for 105 W: both stay.
    At 2000 s the bath asks for 67.5 W, 97.5 W in all: the call is over."""
    zones = [
        asking(B, before(1000.0, 1.0, 0.2)),
        asking(B, before(2000.0, 0.5, 0.45)),
    ]
    steps = run(zones, HOUR)
    assert (heat(steps), call(steps)) == ([(0.0, 2000.0)], [(0.0, 2000.0)])
    shares = at(steps, 1990.0).decision.zones
    assert [share.member for share in shares.values()] == ["caller", "joined"]
    assert at(steps, 2000.0).decision.reason is HouseReason.BELOW_LIMIT


@pytest.mark.parametrize(
    ("hysteresis_w", "calls"),
    [
        (50.0, [(0.0, None)]),
        (1.0, [(0.0, None)]),
        (0.0, [(n * 600.0, n * 600.0 + 300.0) for n in range(12)]),
    ],
)
def test_a_request_that_swings_about_the_threshold(
    hysteresis_w: float, calls: list[tuple[float, float | None]]
) -> None:
    """150 W and 149 W by turns of 5 min for two hours less a turn: with a hysteresis one burn,
    without one every swing stops the boiler."""
    params = replace(HOUSE, hysteresis_w=hysteresis_w)
    room = Zone(SETPOINT, SETPOINT, lambda now: 0.149 if now // 300.0 % 2 else 0.15, way=B)
    steps = run([room], 115.0, step_s=30.0, house_params=params)
    assert call(steps) == calls
    assert len(boiler(steps)) == len(calls)


def test_the_smallest_requests_count_to_the_watt() -> None:
    """A relay at 0.4 % of 1000 W wants heat and asks for 4 W while it is on; a valve does from 1 %
    on, and at 0.4 % it is held open: nothing."""

    def home(hall: Any, demand: float, relay: Any) -> list[tuple[float, float | None]]:
        given = {"opening": relay or True, "relay": relay is not None, "cycle_s": 1800.0}
        small = Zone(SETPOINT, SETPOINT, demand, way=B, **given)
        return call(run([Zone(SETPOINT, SETPOINT, hall, way=B), small], 25.0))

    on, for_10_min = phases(1800.0, 1800.0), phases(600.0, 1800.0)
    assert home(before(10.0, 0.146, 0.15), 0.004, on) == [(0.0, None)]
    assert home(0.145, 0.004, on) == []
    assert home(before(600.0, 0.15, 0.096), 0.004, on) == [(0.0, None)]
    assert home(before(600.0, 0.15, 0.095), 0.004, on) == [(0.0, 600.0)]
    assert home(before(300.0, 0.15, 0.096), 0.004, for_10_min) == [(0.0, 600.0)]  # its pause
    assert home(before(600.0, 0.14, 0.09), 0.01, None) == [(0.0, None)]
    assert home(before(600.0, 0.14, 0.089), 0.01, None) == [(0.0, 600.0)]
    assert home(0.146, 0.004, None) == []
    assert home(before(600.0, 0.15, 0.096), 0.004, None) == [(0.0, 600.0)]


@both_ways
def test_a_new_zone_joins_a_caller_and_stays_to_its_own_end(way: Way) -> None:
    late = asking(way, before(6000.0, LEFT[way], -1.0 if way is A else 0.0))
    late.opening = before(600.0, False, True)
    steps = run([asking(way, falling(way, 3000.0)), late], 3 * HOUR)
    assert at(steps, 590.0).decision.zones[1].member is None
    assert {step.decision.zones[1].member for step in steps if 600.0 <= step.now < 6000.0} == {
        "joined"
    }
    assert (heat(steps), call(steps)) == ([(0.0, 6000.0)], [(0.0, 6000.0)])


@both_ways
@pytest.mark.parametrize("count", [3, 4])
def test_a_call_is_not_handed_on_for_ever(way: Way, count: int) -> None:
    """Rooms that swing between a little short and done, out of step, after one start: the call is
    over once those in it are done, by power once their sum is under its end. While one stays a
    caller the others may join."""
    high, low, least = (0.06, -0.11, -1.0) if way is A else (0.04, -0.01, 0.0)

    def swing(number: int) -> Callable[[float], float]:
        def value(now: float) -> float:
            phase = (now / 3600.0 + number / count) % 1.0
            return max(low + (high - low) * abs(2.0 * phase - 1.0), least) / LIMIT[way]

        return value

    def home(first: Any) -> list[Step]:
        rooms = [asking(way, swing(number)) for number in range(count)]
        return run([asking(way, first), *rooms], 8 * HOUR, step_s=30.0)

    ends = -1.0 if way is A else 0.0
    ((began, ended),) = call(home(before(600.0, 1.0, ends)))
    assert began == 0.0
    assert ended is not None
    assert ended <= 3600.0
    steps = home(1.0)
    assert call(steps) == [(0.0, None)]
    for number in range(1, count + 1):
        member = [step.decision.zones[number].member for step in steps]
        assert member[-120:].count("joined") > 0, number
        assert member.count(None) > 0, number


# -- a zone its regulator has shut, a relay's pause ------------------------------------------------


def test_by_power_a_shut_valves_watts_hold_the_call_no_longer() -> None:
    """Shut from 600 s on: over at once, though a warm room's open valve could carry the burn. Open
    again it needs the whole start: 150 W, not the 105 W that would have held the call."""

    def spans_of(opening: Any, then: float) -> list[tuple[float, float | None]]:
        room = asking(B, before(600.0, 1.0, then), opening=opening)
        steps = run([room, warm()], HOUR)
        assert heat(steps) == call(steps)
        return call(steps)

    assert spans_of(before(600.0, True, False), 1.0) == [(0.0, 600.0)]
    assert spans_of(between(600.0, 610.0, False, True), 1.0) == [(0.0, 600.0), (610.0, None)]
    assert spans_of(between(600.0, 610.0, False, True), LEFT[B]) == [(0.0, 600.0)]
    assert spans_of(between(600.0, 700.0, None, True), LEFT[B]) == [(0.0, None)]  # a gap


@pytest.mark.parametrize("way", [A], ids=["temperature"])
def test_a_zone_its_regulator_shut_is_done(way: Way) -> None:
    """Its valve shut from 600 s on: done 2 min later. Another room's open valve carries the burn
    until then; with none open the boiler is off at once."""

    def room(opening: Any) -> Zone:
        return asking(way, before(600.0, 1.0, 0.5), opening=opening)

    steps = run([room(before(600.0, True, False)), warm()], HOUR)
    assert (heat(steps), call(steps)) == ([(0.0, 720.0)], [(0.0, 720.0)])
    alone = run([room(before(600.0, True, False))], HOUR)
    assert (heat(alone), call(alone)) == ([(0.0, 600.0)], [(0.0, 720.0)])
    back = run([room(between(600.0, 719.0, False, True)), warm()], 20.0, step_s=1.0)
    assert (heat(back), call(back)) == ([(0.0, None)], [(0.0, None)])
    late = run([room(between(600.0, 721.0, False, True)), warm()], 20.0, step_s=1.0)
    assert (heat(late), call(late)) == ([(0.0, 720.0)], [(0.0, 720.0)])


@both_ways
def test_a_floor_in_its_pause_starts_nothing(way: Way) -> None:
    """Beside a small open room that may not call alone: nothing until the floor's ON phase."""
    small = cold(way, may_call=False, size=0.5)
    steps = run([floor(way, start=1500.0), small], HOUR)
    assert heat(steps)[0][0] == 1500.0
    assert boiler(steps)[0][0] == 1680.0


def test_a_call_through_a_relays_pause() -> None:
    """The floor alone: the boiler stands still in the pause and heats on in the next ON phase, the
    floor by then under its limit."""
    steps = run([floor(A, short=before(900.0, 1.0, 0.1))], 40.0, step_s=12.0)
    assert heat(steps) == [(0.0, 360.0), (1800.0, 2160.0)]
    assert boiler(steps) == [(180.0, 360.0), (1980.0, 2160.0)]
    assert call(steps) == [(0.0, None)]
    assert at(steps, 1200.0).decision.reason is HouseReason.RESTING
    assert parts(at(steps, 1896.0).decision, at(steps, 1896.0).given, A) < 1.0


def test_by_power_a_relays_pause_ends_the_call() -> None:
    """The floor alone, 200 W of the 150 needed: each ON phase is a call of its own. At 120 W, over
    the end but under the start, its next ON phase begins none."""
    steps = run([floor(B)], 40.0, step_s=12.0)
    assert heat(steps) == call(steps) == [(0.0, 360.0), (1800.0, 2160.0)]
    assert boiler(steps) == [(180.0, 360.0), (1980.0, 2160.0)]
    assert at(steps, 1200.0).decision.reason is HouseReason.NOT_OPEN
    assert at(steps, 1200.0).decision.asked_w == 0.0
    steps = run([floor(B, before(900.0, 0.2, 0.12), opening=phases(360.0, 1800.0))], 40.0)
    assert heat(steps) == call(steps) == [(0.0, 360.0)]


def test_two_floors_hold_the_call_together_only_while_both_are_on() -> None:
    """On for 6 min of 30, the second 100 s after the first. At 80 W each the start needs both, and
    the first one's pause ends the call: 80 W are left. At 120 W each the start needs both too, but
    either holds the call alone, until its own pause."""

    def floors(demand: float) -> list[Zone]:
        return [
            floor(B, demand, power_w=400.0, opening=phases(360.0, 1800.0, start))
            for start in (0.0, 100.0)
        ]

    steps = run(floors(0.2), HOUR)
    assert heat(steps) == call(steps) == [(100.0, 360.0), (1900.0, 2160.0)]
    held = at(steps, 200.0).decision
    assert (held.asked_w, held.end_w) == (pytest.approx(160.0), pytest.approx(100.0))
    asleep = at(steps, 1000.0).decision
    assert (asleep.asked_w, asleep.end_w) == (0.0, None)
    steps = run(floors(0.3), HOUR)
    assert heat(steps) == call(steps) == [(100.0, 460.0), (1900.0, 2260.0)]
    assert at(steps, 400.0).decision.asked_w == pytest.approx(120.0)
    assert call(run(floors(0.2)[:1], HOUR)) == []


def test_a_request_of_0_for_two_minutes_in_the_pause_ends_the_call() -> None:
    given = {"demand": between(600.0, 730.0, 0.0, 0.2), "opening": phases(360.0, 1800.0)}
    steps = run([floor(A, short=before(900.0, 1.0, 0.1), **given)], 40.0)
    assert call(steps)[0] == (0.0, 720.0)
    assert heat(steps) == [(0.0, 360.0)]


# -- who holds the call ----------------------------------------------------------------------------


@both_ways
def test_who_holds_the_call(way: Way) -> None:
    """The others are done at 600 s; the cellar goes under its own limit at 1200 s and is done at
    1800 s. By power the end is the sum's for either kind: 100 W, not the 90 W from 1200 s on."""
    ends = -1.0 if way is A else 0.0

    def left(**changes: Any) -> list[tuple[float, float | None]]:
        cellar = asking(way, lambda now: 5.0 if now < 1200.0 else 0.6 if now < 1800.0 else ends)
        hall = asking(way, before(600.0, 1.0, ends))
        steps = run([hall, replace(cellar, **changes)], HOUR)
        assert heat(steps) == call(steps)
        return call(steps)

    assert left(may_call=False, keep=Keep.NEVER) == [(0.0, 600.0)]
    assert left(may_call=False, keep=Keep.WHILE_COLD) == [(0.0, 1200.0)]
    assert left(may_call=True) == [(0.0, 1800.0 if way is A else 1200.0)]


@both_ways
def test_a_zone_that_may_not_call_alone_is_left_by_the_others_in_its_relays_pause(
    way: Way,
) -> None:
    """By temperature the call stands and heats in its next ON phases; by power it is over, and the
    floor begins none."""
    ends = -1.0 if way is A else 0.0
    hall = asking(way, before(600.0, 1.0, ends))
    steps = run([hall, floor(way, may_call=False)], HOUR)
    if way is A:
        assert call(steps) == [(0.0, None)]
        assert heat(steps) == [(0.0, 600.0), (1800.0, 2160.0), (3600.0, None)]
    else:
        assert heat(steps) == call(steps) == [(0.0, 600.0)]


@pytest.mark.parametrize(
    ("way", "limit_k", "values"),
    [(A, 0.2, (0.1, 0.099)), (B, 0.2, (0.075, 0.074)), (A, 0.1, (0.05, 0.049))],
    ids=["0.1 and 0.099 K", "7.5 and 7.4 %", "0.05 and 0.049 K, the least that counts"],
)
def test_none_may_call_alone_and_no_flicker(
    way: Way, limit_k: float, values: tuple[float, float]
) -> None:
    params = replace(HOUSE, limit_k=limit_k)

    def room(ends_at: float) -> Zone:
        def share(now: float) -> float:
            if now >= ends_at:
                return -1.0 if way is A else 0.0
            return values[int(now // 300.0) % 2] / LIMIT[way]

        return asking(way, share, may_call=False, keep=Keep.NEVER)

    never_ends = 2 * DAY * 60.0
    steps = run([room(never_ends), room(never_ends)], DAY, step_s=30.0, house_params=params)
    assert (call(steps), boiler(steps)) == ([(0.0, None)], [(180.0, None)])
    steps = run([room(never_ends), room(3600.0)], 2 * HOUR, step_s=30.0, house_params=params)
    assert call(steps) == [(0.0, 3600.0)]


# -- the heat --------------------------------------------------------------------------------------


@both_ways
@pytest.mark.parametrize(
    ("room", "carries"),
    [
        (lambda: warm(), True),
        (lambda: warm(opening=before(180.0, False, True)), True),
        (lambda: warm(fresh=False), True),
        (lambda: warm(way=None), True),
        (lambda: warm(way=B), True),
        (lambda: warm(opening=False), False),
        (lambda: warm(opening=before(181.0, False, True)), False),
        (lambda: warm(opening=before(600.0, False, True)), False),
        (lambda: replace(warm(), demand=0.0), False),
        (lambda: warm(may_call=False), False),
    ],
    ids=[
        "open all along",
        "open for 180 s",
        "silent",
        "no way chosen",
        "by per cent",
        "shut",
        "open for 179 s",
        "opened in the pause",
        "held by a hand",
        "may not call alone",
    ],
)
def test_another_rooms_valve_carries_the_burn(
    way: Way, room: Callable[[], Zone], carries: bool
) -> None:
    """The floor's pause begins at 360 s, the boiler burning since 180 s. What does not carry the
    burn does not begin one either: the next is the floor's, at 1800 s. By power the floor's pause
    ends the call, so nothing carries it."""
    steps = run([floor(way), room()], 40.0, step_s=1.0)
    if way is B:
        assert heat(steps) == call(steps) == [(0.0, 360.0), (1800.0, 2160.0)]
        return
    if carries:
        assert (heat(steps), boiler(steps)) == ([(0.0, None)], [(180.0, None)])
    else:
        assert heat(steps)[:2] == [(0.0, 360.0), (1800.0, heat(steps)[1][1])]
        assert boiler(steps)[0] == (180.0, 360.0)
        assert boiler(steps)[1][0] == 1980.0
    assert call(steps) == [(0.0, None)]


@both_ways
@pytest.mark.parametrize("alone", [False, True])
def test_no_burn_is_carried_for_a_room_that_may_not_call_alone(way: Way, alone: bool) -> None:
    """A small floor left alone in the call from the 15th minute on, beside a warm living room's
    open valve: the boiler burns in its ON phases only, less the delay, until minute 240. By power
    no other valve carries its burn, whether it may call alone or not; where it may not, its first
    pause ends the call for good."""
    demand = 0.2 if way is A else 0.35
    kitchen = asking(way, before(900.0, 1.0, -1.0 if way is A else 0.0))
    small = floor(way, demand, may_call=alone, **sized(way, 0.5))
    steps = run([kitchen, small, warm()], 240.0)
    burned = sum(10.0 for step in steps if 900.0 <= step.now < 14400.0 and step.boiler)
    in_phases = 7 * (demand * 1800.0 - DELAY_S)
    assert in_phases == pytest.approx(21 * 60.0 if way is A else 52.5 * 60.0)
    if way is A:
        assert burned == (13500.0 if alone else in_phases)
        assert call(steps) == [(0.0, None)]
    else:
        assert burned == (in_phases if alone else 0.0)
        assert call(steps)[0] == (0.0, 900.0)
        assert len(call(steps)) == (9 if alone else 1)


@both_ways
@pytest.mark.parametrize("shut_at", [10.0, 90.0, 179.0])
def test_the_last_valve_shuts_in_the_delay(way: Way, shut_at: float) -> None:
    """Another has just opened: the delay is counted from the beginning."""
    hall = asking(way, 1.0, opening=before(shut_at, True, False))
    study = asking(way, 1.0, opening=before(shut_at - 5.0, False, True))
    steps = run([hall, study], 15.0, step_s=1.0)
    assert heat(steps) == [(0.0, shut_at), (shut_at + 1.0, None)]
    assert boiler(steps) == [(shut_at + 181.0, None)]


@both_ways
def test_a_report_missing_in_the_delay_counts_it_anew(way: Way) -> None:
    steps = run([asking(way, 1.0, opening=between(90.0, 120.0, None, True))], 15.0)
    assert (heat(steps), boiler(steps)) == ([(0.0, 90.0), (120.0, None)], [(300.0, None)])
    hall = asking(way, 1.0, opening=before(90.0, True, False))
    steps = run([hall, asking(way, 1.0, opening=None)], 15.0)
    assert (heat(steps), boiler(steps)) == ([(0.0, 90.0)], [])


@both_ways
def test_every_valve_shut_is_no_heat_at_once(way: Way) -> None:
    steps = run([asking(way, 1.0, opening=before(1000.0, True, False))], HOUR)
    assert (heat(steps), boiler(steps)) == ([(0.0, 1000.0)], [(180.0, 1000.0)])

    def relay(start: float) -> Zone:  # on for 240 s of each 300 s
        on = {"opening": lambda now: (now + start) % 300.0 < 240.0, "relay": True}
        given = {"cycle_s": 300.0, **on}
        return Zone(SETPOINT - 1.0, SETPOINT, 0.8, way=way, **given)

    steps = run([relay(0.0)], HOUR)
    assert (heat(steps), boiler(steps)) == ([(0.0, None)], [(180.0, None)])
    steps = run([relay(150.0)], HOUR)  # its pause falls into the delay
    assert heat(steps) == [(0.0, 90.0), (150.0, None)]
    assert boiler(steps) == [(330.0, None)]


@both_ways
def test_a_valve_that_has_only_begun_to_open_does_not_take_over(way: Way) -> None:
    def home(opened: float) -> list[Step]:
        hall = asking(way, 1.0, opening=before(1000.0, True, False))
        return run([hall, asking(way, 1.0, opening=before(opened, False, True))], HOUR)

    steps = home(900.0)
    assert heat(steps) == [(0.0, 1000.0), (1010.0, None)]
    assert boiler(steps) == [(180.0, 1000.0), (1190.0, None)]
    for opened in (0.0, 820.0):  # since before the "heat", or for 180 s
        assert boiler(home(opened)) == [(180.0, None)]


@both_ways
@pytest.mark.parametrize("delay_s", [0.0, 60.0])
def test_the_boiler_starts_before_the_valves_time_is_over(way: Way, delay_s: float) -> None:
    """The heat stays without a break, as the valve's run began with it; a valve that opened after
    the "heat" holds nothing."""
    steps = run([asking(way, 1.0)], HOUR, delay_s=delay_s)
    assert (heat(steps), boiler(steps)) == ([(0.0, None)], [(delay_s, None)])
    hall = asking(way, 1.0, opening=before(100.0, True, False))
    study = asking(way, 1.0, opening=before(50.0, False, True))
    assert heat(run([hall, study], HOUR, delay_s=delay_s))[0] == (0.0, 100.0)


@both_ways
@pytest.mark.parametrize("off_taken", [True, False])
def test_a_boiler_that_runs_with_no_heat_standing(way: Way, off_taken: bool) -> None:
    """VT could not stop it, or it began by itself: heat once a zone that holds the call has been
    open for 180 s, whatever VT's last word; valves open for a minute by turns give none."""

    def sees(now: float, on: bool, off: bool) -> tuple[object, object]:
        return True, off_taken

    steps = run([asking(way, 1.0), warm()], 20.0, sees=sees)
    assert heat(steps) == [(180.0, None)]
    turns = [asking(way, 1.0, opening=phases(60.0, 120.0, start)) for start in (0.0, 60.0)]
    assert heat(run([*turns, warm()], HOUR, sees=sees)) == []


# -- how long it must last -------------------------------------------------------------------------

TEN = replace(HOUSE, lasts_s=600.0)
waiting = pytest.mark.parametrize("way", [A], ids=["temperature"])


def test_by_power_nothing_waits() -> None:
    late = asking(B, 1.0, opening=before(300.0, False, True))
    assert heat(run([late], 20.0, house_params=TEN)) == [(300.0, None)]
    zones = [asking(A, 1.0), floor(B, start=300.0)]
    assert heat(run(zones, 20.0, house_params=TEN))[0][0] == 300.0


@waiting
def test_how_long_it_must_last(way: Way) -> None:
    def begins(*zones: Zone, minutes: float = HOUR, step_s: float = 1.0) -> float | None:
        steps = run(zones, minutes, step_s=step_s, house_params=TEN)
        return heat(steps)[0][0] if heat(steps) else None

    late = asking(way, 1.0, opening=before(300.0, False, True))
    assert begins(late, minutes=20.0) == 900.0  # from the valve's report
    for break_s, begun in ((119.0, 600.0), (120.0, 1020.0)):
        opening = between(300.0, 300.0 + break_s, False, True)
        assert begins(asking(way, 1.0, opening=opening), minutes=20.0) == begun
    assert begins(floor(way), step_s=10.0) == 1800.0  # in its next ON phase
    shut = asking(way, 1.0, opening=between(300.0, 480.0, False, True))
    other = floor(A, short=-1.0)  # a warm floor in its pause: it did not make the start
    assert begins(shut, other, minutes=20.0) == 1080.0


@waiting
def test_how_long_it_must_last_with_a_relay_of_ten_minutes(way: Way) -> None:
    """At 32 % it is on for 192 s: due after 10 min, it starts in the ON phase that begins then, and
    12 s are left after the delay. Its request at 0 for 2 min in the pause begins the time anew."""

    def relay(demand: Any) -> Zone:
        given = {"opening": phases(192.0, 600.0), "cycle_s": 600.0, "relay": True, "way": way}
        return Zone(SETPOINT - 1.0, SETPOINT, demand, **given)

    steps = run([relay(0.32)], 25.0, step_s=1.0, house_params=TEN)
    assert heat(steps) == [(600.0, 792.0), (1200.0, 1392.0)]
    assert boiler(steps) == [(780.0, 792.0), (1380.0, 1392.0)]
    steps = run([relay(between(200.0, 320.0, 0.0, 0.32))], 25.0, step_s=1.0, house_params=TEN)
    assert heat(steps) == [(1200.0, 1392.0)]


# -- readings lost, thermometers silent ------------------------------------------------------------

LOST: dict[str, tuple[str, dict[Way, tuple[float, float] | None]]] = {
    "request": ("demand", {A: (120.0, 240.0), B: (120.0, 120.0)}),
    "temperature": ("temperature", {A: (120.0, 120.0), B: (120.0, 120.0)}),
    "setpoint": ("target", {A: (120.0, 120.0), B: None}),
    "mode": ("allowed", {A: (120.0, 240.0), B: (120.0, 120.0)}),
    "window": ("window_open", {A: (120.0, 240.0), B: (120.0, 120.0)}),
}
"""For each reading: how long after its loss the heat ends, and the call."""


@both_ways
@pytest.mark.parametrize("what", list(LOST))
def test_readings_lost_in_a_call(way: Way, what: str) -> None:
    name, ends = LOST[what]

    def zone(lasting: float) -> Zone:
        given = asking(way, 1.0)
        good = getattr(given, name)
        lost = between(600.0, 600.0 + lasting, True, False)
        setattr(given, name, lambda now: None if lost(now) else _at(good, now))
        return given

    kept = run([zone(119.0)], 20.0, step_s=1.0)
    assert (heat(kept), call(kept)) == ([(0.0, None)], [(0.0, None)])
    steps = run([zone(3600.0)], 20.0, step_s=1.0)
    after = ends[way]
    if after is None:  # by per cent the setpoint is not read
        assert (heat(steps), call(steps)) == ([(0.0, None)], [(0.0, None)])
    else:
        assert heat(steps) == [(0.0, 600.0 + after[0])]
        assert call(steps) == [(0.0, 600.0 + after[1])]


@both_ways
def test_silent_thermometers(way: Way) -> None:
    silent = {"fresh": before(600.0, True, False)}
    assert call(run([cold(way, fresh=False), warm()], HOUR)) == []
    steps = run([cold(way, **silent)], HOUR)
    assert (heat(steps), call(steps)) == ([(0.0, 600.0)], [(0.0, 600.0)])
    assert at(steps, 600.0).decision.reason is HouseReason.ALL_SILENT
    steps = run([floor(way), cold(way, fresh=False)], HOUR)
    if way is A:
        assert heat(steps) == [(0.0, None)]  # its open valve carries the floor's burn
    else:  # by power nothing carries it: the floor's pause ends the call
        assert heat(steps) == call(steps) == [(0.0, 360.0), (1800.0, 2160.0), (3600.0, None)]
    assert {step.decision.zones[1].role for step in steps} == {Role.UNSURE}
    assert call(run([cold(way, **silent), cold(way, **silent)], HOUR)) == [(0.0, 600.0)]


# -- changes in a call -----------------------------------------------------------------------------


@both_ways
def test_changes_in_a_call(way: Way) -> None:
    def ends(*zones: Zone, **changes: Any) -> float | None:
        steps = run(zones, 30.0, **changes)
        ((began, ended),) = call(steps)
        assert began == 0.0
        return ended

    def changed(name: str, first: object, then: object, share: float = 1.0) -> Zone:
        zone = asking(way, share)
        setattr(zone, name, before(600.0, first, then))
        return zone

    other = B if way is A else A  # by it the zone is over: it asks for 2 %, or is 1 K too warm
    assert ends(changed("way", way, other)) == 600.0
    assert ends(changed("way", way, None)) == 600.0
    assert ends(changed("own", None, 1.0)) is None
    ((size, middle),), ((_, half),) = (sized(way, by).items() for by in (1.0, 0.5))
    assert ends(changed(size, middle, half)) == (None if way is A else 600.0)  # 75 W
    ((_, less),) = sized(way, LEFT[way]).items()
    assert ends(changed(size, middle, less)) is None
    assert ends(changed("may_call", True, False)) is None  # cold: "while it is still cold"
    barred = changed("may_call", True, False)
    barred.keep = Keep.NEVER
    assert ends(barred) == 600.0
    assert ends(changed("counted", True, False), asking(way, LEFT[way])) is None
    assert ends(changed("counted", True, False), asking(way, 0.5, opening=False)) == 600.0


def test_vts_power_threshold_changed_in_a_call() -> None:
    """The new one at once, the boiler running or not yet. Higher by no more than the hysteresis:
    the call goes on, and only the next start asks for more. Higher still, off or none: over. (One
    VT does not tell for a while is no "none": the last one read is given then.)"""

    def room(ends_at: float) -> Zone:
        return Zone(SETPOINT, SETPOINT, between(ends_at, ends_at + 600.0, 0.04, 0.35), way=B)

    for then in (351.0, 400.0):
        for changed_at in (90.0, 600.0):
            steps = run([room(1200.0)], HOUR, threshold_w=before(changed_at, 350.0, then))
            assert (heat(steps), boiler(steps)) == ([(0.0, 1200.0)], [(180.0, 1200.0)])
    for then in (401.0, 0.0, None):
        steps = run([room(1200.0)], HOUR, threshold_w=before(600.0, 350.0, then))
        assert (heat(steps), boiler(steps)) == ([(0.0, 600.0)], [(180.0, 600.0)])
        steps = run([room(1200.0)], HOUR, threshold_w=before(90.0, 350.0, then))
        assert (heat(steps), boiler(steps)) == ([(0.0, 90.0)], [])
    steps = run([room(1200.0)], HOUR, threshold_w=before(600.0, None, 350.0))
    assert heat(steps) == [(600.0, 1200.0), (1800.0, None)]


@both_ways
def test_a_boiler_switched_off_by_a_hand_ends_no_call(way: Way) -> None:
    def sees(now: float, on: bool, off: bool) -> tuple[object, object]:
        return on and now < 600.0, off

    steps = run([asking(way, before(300.0, 1.0, LEFT[way]))], 30.0, sees=sees)
    assert (heat(steps), call(steps)) == ([(0.0, None)], [(0.0, None)])


# -- the edges of the settings ---------------------------------------------------------------------


def test_limit_zero() -> None:
    zero = replace(HOUSE, limit_k=0.0)

    def short(first: float) -> Zone:
        rise = 0.15 / 2700.0  # from 300 s on, to 0.1 K above at 3000 s
        return Zone(lambda now: SETPOINT - first + rise * max(0.0, now - 300.0), SETPOINT, 0.5)

    assert call(run([short(0.049)], 2 * HOUR, house_params=zero)) == []
    assert call(run([short(0.05)], 2 * HOUR, house_params=zero)) == [(0.0, 3000.0)]


def test_no_percentage() -> None:
    """A thermostat of its own: by temperature it works, by per cent it has no say."""

    def head(way: Way) -> Zone:
        return Zone(20.0, SETPOINT, None, way=way, percent=False, heating=True, cycle_s=None)

    assert heat(run([head(A)], HOUR)) == [(0.0, None)]
    steps = run([head(B)], DAY, step_s=60.0)
    assert call(steps) == []
    assert steps[-1].decision.zones[0].role is Role.NO_PERCENT


@pytest.mark.parametrize(
    ("power_w", "threshold_w"),
    [(None, 350.0), (1.0, 350.0), (1000.0, None), (1000.0, 0.0)],
    ids=["no power", "the 1 W of VT's form", "no threshold", "threshold off"],
)
def test_no_power_or_no_threshold(power_w: float | None, threshold_w: float | None) -> None:
    """A zone by power asks for everything all day: it starts nothing, alone or with its like.
    Where a room calls, it is heated with it, and no longer. Watts written in start it only where
    it has a power."""

    def far(**changes: Any) -> Zone:
        return Zone(SETPOINT - 5.0, SETPOINT, 1.0, way=B, power_w=power_w, **changes)

    steps = run([far(), far(may_call=False), far()], DAY, step_s=60.0, threshold_w=threshold_w)
    assert call(steps) == []
    assert {share.role for step in steps for share in step.decision.zones.values()} == {
        Role.NO_POWER
    }
    room = asking(A, between(600.0, 1200.0, 1.0, -1.0))
    steps = run([far(), room], 2 * HOUR, threshold_w=threshold_w)
    assert (heat(steps), call(steps)) == ([(600.0, 1200.0)], [(600.0, 1200.0)])
    assert at(steps, 900.0).decision.zones[0].member == "joined"
    written = run([far(own=300.0)], HOUR, threshold_w=threshold_w)
    assert heat(written) == ([(0.0, None)] if power_w == 1000.0 else [])


def test_no_way_chosen() -> None:
    def far(way: Way | None) -> Zone:
        return Zone(SETPOINT - 5.0, SETPOINT, 1.0, way=way)

    steps = run([far(None)], DAY, step_s=60.0)
    assert call(steps) == []
    assert {step.decision.zones[0].role for step in steps} == {Role.NO_WAY}
    for way in Way:
        assert heat(run([far(way)], HOUR)) == [(0.0, None)]


# -- random homes ----------------------------------------------------------------------------------

STEP_S = 30.0
STEPS = 160


def random_zone(rng: random.Random) -> Zone:
    """A zone that wanders about its limits: a valve, a relay or a thermostat without a percentage,
    with readings lost, blocks and silences now and then, any settings. Half of the valves open and
    shut every few minutes, and a brief relay is off for up to 2 min of each 5 while its room is
    cold by turns: so between the answer and the boiler one valve often shuts while another is open,
    or a relay pauses."""
    count = STEPS + 1

    def walk(low: float, high: float, pace: float) -> list[float]:
        values, value = [], rng.uniform(low, high)
        for _ in range(count):
            value = min(high, max(low, value + rng.uniform(-pace, pace)))
            values.append(value)
        return values

    kind = rng.choice(["valve", "relay", "brief relay", "head"])
    short = walk(-0.3, 0.5, 0.03)
    if kind == "brief relay" or rng.random() < 0.5:
        short, cold = [], rng.random() < 0.5
        while len(short) < count:
            value = rng.uniform(0.1, 0.5) if cold else rng.uniform(-0.3, -0.1)
            short += [value] * rng.randint(4, 25)
            cold = not cold
    if rng.random() < 0.5:
        short = [round(value, 1) for value in short]
    demand: list[Any] = walk(0.0, 0.4, 0.03)
    cycle, level = rng.choice([300.0, 600.0, 1800.0]), rng.uniform(0.05, 1.0)
    if kind == "brief relay":
        cycle, level = 300.0, rng.uniform(0.6, 0.95)
    if kind in ("relay", "brief relay"):
        offset = rng.uniform(0.0, cycle)
        demand = [level] * count
        opening: list[Any] = [(n * STEP_S + offset) % cycle < level * cycle for n in range(count)]
    else:
        opening = [value >= 0.03 for value in demand]
        shuts = rng.randint(3, 20) if rng.random() < 0.5 else count
        while shuts < count:
            for index in range(shuts, min(count, shuts + rng.randint(1, 8))):
                opening[index] = False
            shuts += rng.randint(3, 20)
    lines: dict[str, list[Any]] = {
        "temperature": [SETPOINT - value for value in short],
        "target": [SETPOINT] * count,
        "demand": demand,
        "opening": opening,
        "fresh": [True] * count,
        "window_open": [False] * count,
        "allowed": [True] * count,
    }
    wrong = {"fresh": [False], "window_open": [None, True], "allowed": [None, False]}
    for _ in range(rng.choice([0, 1, 2, 4])):
        name = rng.choice(list(lines))
        value = rng.choice(wrong.get(name, [None]))
        start, length = rng.randrange(count), rng.choice([1, 2, 3, 4, 5, 20])
        for index in range(start, min(count, start + length)):
            lines[name][index] = value
    given = {
        name: (lambda now, values=values: values[round(now / STEP_S)])
        for name, values in lines.items()
    }
    zone = Zone(
        **given,
        relay=kind in ("relay", "brief relay"),
        cycle_s=cycle,
        percent=kind != "head",
        heating=given["opening"],
        way=rng.choice([A, A, B, B, B, None]) if kind in ("valve", "relay") else A,
        may_call=rng.random() < 0.6,
        keep=rng.choice(list(Keep)),
        own=rng.choice([None, None, None, 0.1, 0.5]),
        power_w=rng.choice([None, 500.0, 1000.0, 2000.0]),
    )
    if zone.way is B and zone.own is not None:
        zone.own *= 1000.0  # watts
    return zone


def on_the_way(last: Step, step: Step) -> str | None:
    """What became of a "heat" between two evaluations, the boiler not on yet, when a valve it went
    through is no longer reported open; None where nothing of the kind happened."""
    if not last.heating or step.given.boiler_on is True:
        return None
    shut = [
        call.result
        for name, call in step.given.zones.items()
        if last.decision.zones[name].holds
        and last.given.zones[name].result.open_now
        and not call.result.open_now
    ]
    if step.heating:
        return "taken over by another valve" if shut else None
    if any(valve.open and valve.resting for valve in shut):
        return "stopped by a relay's pause"
    return None


def test_random_homes_keep_the_marks_and_the_properties() -> None:
    """200 homes for 80 min each, every step watched by ``Marks``. Beside them: another zone never
    lowers a way's sum, a start is a call at once, the same input gives the same answer, and nothing
    given is changed. ``met`` counts what the homes went through, so that no mark is kept for want
    of a case."""
    rng = random.Random(28)
    met = {
        "heat": 0,
        "burns": 0,
        "calls": 0,
        "carried on": 0,
        "stopped on the way": 0,
        "taken over by another valve": 0,
        "stopped by a relay's pause": 0,
        "burning through a relay's pause": 0,
        "no power": 0,
    }
    for home in range(200):
        zones = [random_zone(rng) for _ in range(rng.choice([1, 1, 2, 2, 3, 3, 4, 7]))]
        delay = rng.choice([0.0, 60.0, 180.0, 180.0, 600.0])
        params = replace(
            HOUSE,
            limit_k=rng.choice([0.0, 0.1, 0.2]),
            lasts_s=rng.choice([0.0, 0.0, 0.0, 300.0]),
            hysteresis_w=rng.choice([0.0, 50.0, 50.0, 200.0, 5000.0]),
        )
        thresholds = [rng.choice([70.0, 150.0, 150.0, 300.0, 350.0, 0.0, None]) for _ in range(2)]
        changed_at = rng.choice([0.0, 0.0, rng.uniform(0.0, STEPS * STEP_S)])
        steps = run(
            zones,
            STEPS * STEP_S / 60.0,
            step_s=STEP_S,
            zone_params=ZoneParams(opening_s=delay),
            house_params=params,
            delay_s=delay,
            asked=rng.random() < 0.5,
            threshold_w=before(changed_at, *thresholds),
        )
        met["calls"] += len(call(steps))
        met["burns"] += len(boiler(steps))
        met["stopped on the way"] += len(heat(steps)) > len(boiler(steps))
        for last, step in pairwise(steps):
            became = on_the_way(last, step)
            if became is not None:
                met[became] += 1
        for step in steps:
            shares = step.decision.zones
            valves = [call.result for call in step.given.zones.values()]
            if step.heating and not any(valve.open_now for valve in valves):
                met["burning through a relay's pause"] += any(valve.resting for valve in valves)
            met["heat"] += step.heating
            met["carried on"] += step.heating and step.decision.reason is HouseReason.LASTING
            met["no power"] += any(share.role is Role.NO_POWER for share in shares.values())
            sums = [parts(step.decision, step.given, way) for way in Way]
            opens = any(
                any(
                    s.part and step.given.zones[n].result.open_now
                    for n, s in shares.items()
                    if step.given.zones[n].settings.way is way
                )
                and total >= 1.0
                for way, total in zip(Way, sums, strict=True)
            )
            if params.lasts_s == 0.0 and opens:
                assert step.decision.state.on or step.before.on, (home, step)
        for step in rng.sample(steps, 6):
            given = copy.deepcopy((step.before, step.given))
            assert decide(step.before, step.given, params, step.now) == step.decision, home
            assert (step.before, step.given) == given, home
            for name in step.given.zones:
                fewer = {n: c for n, c in step.given.zones.items() if n != name}
                without = decide(step.before, replace(step.given, zones=fewer), params, step.now)
                for total in ("shortage_fill", "asked_w"):
                    less = getattr(without, total) or 0.0
                    assert less <= (getattr(step.decision, total) or 0.0) + 1e-9, (home, step, name)
    assert min(met.values()) >= 20, met


WRONG: list[Any] = [None, float("nan"), float("inf"), -1.0, 5.0, "1", "yes", 1, True, 10**400, []]


@pytest.mark.parametrize(
    ("name", "way", "settings"),
    [
        ("way", A, {}),
        ("may_call", A, {}),
        ("own", A, {}),
        ("keep", A, {"may_call": False}),
        ("weight", A, {}),
        ("percent", B, {}),
        ("power_w", B, {}),
    ],
)
def test_a_wrong_field_of_a_zone_gives_no_heat_of_its_own(
    name: str, way: Way, settings: dict[str, Any]
) -> None:
    """Two zones of one way just short of its start, a wrong value in a field that one of them
    reads: no heat, no crash; where that zone is cold the home stays under the marks. A little
    more, and the same home starts."""

    def home(share: float, **wrong: Any) -> list[Zone]:
        zone = asking(way, share, **settings)
        for field_name, value in wrong.items():
            setattr(zone, field_name, value)
        return [zone, asking(way, 0.5)]

    for value in WRONG:
        assert call(run(home(0.45, **{name: value}), 10.0)) == [], value
        run(home(5.0, **{name: value}), 10.0)
    assert heat(run(home(0.5), 10.0)) == [(0.0, None)]


@both_ways
def test_a_wrong_keep_holds_no_call_under_the_zones_own_limit(way: Way) -> None:
    """A hall is done at 300 s; a cellar that may not call alone is left in the call, by power at
    99 W or at 105 W."""
    under, enough = (0.95, 1.0) if way is A else (0.66, LEFT[B])

    def home(share: float, value: Any) -> list[Zone]:
        hall = asking(B, before(300.0, 1.0, 0.0))
        return [hall, asking(way, share, may_call=False, keep=value)]

    for value in WRONG:
        assert call(run(home(under, value), 20.0)) == [(0.0, 300.0)], value
        assert call(run(home(enough, value), 20.0)) == [(0.0, None)], value
    assert call(run(home(1.0, Keep.NEVER), 20.0)) == [(0.0, 300.0)]


@pytest.mark.parametrize("value", WRONG, ids=repr)
def test_a_wrong_word_of_the_boiler_gives_no_heat_of_its_own(value: object) -> None:
    """A wrong state of the boiler, alone or with a wrong last word of VT: nothing starts under the
    limit, and a valve that shuts ends the heat. At its limit the zone starts, once VT's last word
    is a clear "no heat"; a boiler said to run without a "heat" (True) has it only through a valve
    that has been open long enough."""

    def state(now: float, on: bool, off: bool) -> tuple[object, object]:
        return value, off

    def both(now: float, on: bool, off: bool) -> tuple[object, object]:
        return value, value

    since = 180.0 if value is True else 0.0
    for sees, starts in ((state, True), (both, value is True)):
        assert call(run([asking(A, 0.95)], 10.0, sees=sees)) == []
        assert heat(run([asking(A, 1.0)], 10.0, sees=sees)) == ([(since, None)] if starts else [])
        shut = asking(A, 1.0, opening=before(300.0, True, False))
        assert heat(run([shut], 10.0, sees=sees)) == ([(since, 300.0)] if starts else [])
