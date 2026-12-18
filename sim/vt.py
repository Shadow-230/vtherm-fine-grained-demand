"""Versatile Thermostat's central-boiler decision, modelled from its documented behaviour (the
plan's §3). Nothing here is VT's code.

The boiler is called when the count of active devices reaches the count threshold **or** the power
reaches the power threshold (each ``>=``, a threshold of 0 switches it off, the power threshold
read as a whole number). VT does not recompute while its demand is unknown (its thermostats
starting): the boiler keeps its state. There is no hysteresis. An activation delay, if any, holds
a start back until the condition has lasted that long; a stop is at once.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class VtSettings:
    count: int = 1
    """The count threshold; 0 switches the criterion off."""
    power_w: float = 0.0
    """The power threshold, W; read as a whole number; 0 switches the criterion off."""
    activation_delay_s: float = 0.0


def vt_valve_active(
    reported_pct: float | None,
    max_closing_pct: float = 100.0,
    min_open_pct: float = 0.0,
    regulation: bool = False,
) -> bool:
    """Whether VT counts a valve as an active device, from the opening it reports (%): above
    max(100 − max closing, minimum opening); a valve regulation underlying (a climate) above
    100 − max closing. An unknown opening is not active."""
    if reported_pct is None:
        return False
    threshold = 100.0 - max_closing_pct
    if not regulation:
        threshold = max(threshold, min_open_pct)
    return reported_pct > threshold


@dataclass(frozen=True, slots=True)
class ZoneView:
    """What the deciders read of one zone at a step."""

    name: str
    demand: float | None
    """VT's on_percent or opening demand, 0–1; None when unknown."""
    devices_active: int
    fresh: bool
    sensor_c: float | None
    setpoint_c: float
    cycle_s: float
    power_w: float
    weight: float
    opening: bool | None
    """VT's verdict on the zone's emitter: any device active; None when unknown."""


def _counted(views: Sequence[ZoneView]) -> list[ZoneView]:
    """The zones in VT's central boiler: a weight of 0 is a zone left out of it."""
    return [view for view in views if view.weight > 0.0]


def vt_count(views: Sequence[ZoneView]) -> int:
    """The devices active, over the zones counted (a zone with two devices counts two)."""
    return sum(view.devices_active for view in _counted(views))


def vt_power_w(views: Sequence[ZoneView]) -> float:
    """Σ device power × demand, each rounded to 0.01, over the zones counted with a demand over 0 —
    closed valves and a relay's OFF phase included."""
    total = 0.0
    for view in _counted(views):
        if view.demand is not None and view.demand > 0.0:
            total += round(view.power_w * view.demand, 2)
    return total


def vt_calls(settings: VtSettings, views: Sequence[ZoneView]) -> bool:
    """Whether the thresholds call the boiler, now, with no delay."""
    if settings.count > 0 and vt_count(views) >= settings.count:
        return True
    threshold = int(settings.power_w)
    return threshold > 0 and vt_power_w(views) >= threshold


@dataclass(slots=True)
class VtState:
    on: bool = False
    pending_since: float | None = None
    starting: bool = False
    """VT's thermostats are starting: its demand is unknown, the boiler keeps its state."""


def vt_step(settings: VtSettings, state: VtState, views: Sequence[ZoneView], t_s: float) -> bool:
    """VT's decision at ``t_s`` (mutates ``state``): kept while the demand is unknown; a stop at
    once; a start after the activation delay, the condition holding throughout."""
    if state.starting or any(view.demand is None for view in views):
        return state.on
    if not vt_calls(settings, views):
        state.on = False
        state.pending_since = None
        return False
    if state.on:
        return True
    if settings.activation_delay_s <= 0.0:
        state.on = True
        state.pending_since = None
        return True
    if state.pending_since is None:
        state.pending_since = t_s
    if t_s - state.pending_since >= settings.activation_delay_s:
        state.on = True
        state.pending_since = None
    return state.on
