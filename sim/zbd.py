"""The plugin's core, driven as the plugin will drive it: each zone's request, the house's decision,
the two flags. A thin adapter: what the zones' views say goes into the core's inputs one to one,
and nothing of the core is changed. The age limit on the plugin's answers and its recovery time
(``core/answer.py``) are not modelled: once blind it stops answering at once, and once not, it
answers again at once.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from custom_components.vtherm_zone_boiler_demand.core.house import (
    Decision,
    HouseInput,
    HouseState,
    ZoneCall,
    decide,
)
from custom_components.vtherm_zone_boiler_demand.core.never import NeverState, observe_never
from custom_components.vtherm_zone_boiler_demand.core.params import (
    CheckParams,
    HouseParams,
    ZoneParams,
    ZoneSettings,
    weights,
)
from custom_components.vtherm_zone_boiler_demand.core.reading import wanted_of
from custom_components.vtherm_zone_boiler_demand.core.rogue import RogueState, observe
from custom_components.vtherm_zone_boiler_demand.core.zone import (
    ZoneInput,
    ZoneResult,
    ZoneState,
    step_zone,
)

from .model import Device, House
from .vt import ZoneView

UNKNOWN = ZoneInput(
    heating_allowed=None,
    window_open=None,
    fresh=None,
    demand=None,
    current=None,
    target=None,
    opening=None,
    cycle_s=None,
)
"""A zone of which nothing is known."""


@dataclass(slots=True)
class Zbd:
    zone_params: ZoneParams
    settings: dict[str, ZoneSettings]
    relays: frozenset[str]
    house_params: HouseParams
    check_params: CheckParams
    threshold_w: float
    """VT's power threshold, W; 0: off."""
    zones: dict[str, ZoneState]
    house: HouseState
    rogue: dict[str, RogueState]
    never: dict[str, NeverState]
    results: dict[str, ZoneResult]
    last: Decision | None
    """What the last evaluation answered; None before the first and while blind."""


def new_zbd(
    house: House,
    zone: ZoneParams,
    house_params: HouseParams,
    check: CheckParams,
    settings: Mapping[str, ZoneSettings],
    threshold_w: float = 0.0,
) -> Zbd:
    """The core's states afresh for a house; ``settings``: what is set for each zone (a zone not
    named has nothing set); ``threshold_w``: VT's power threshold, on which the zones by per cent
    decide."""
    return Zbd(
        zone,
        {z.name: settings.get(z.name, ZoneSettings()) for z in house.zones},
        frozenset(z.name for z in house.zones if z.device is Device.SWITCH),
        house_params,
        check,
        threshold_w,
        {z.name: ZoneState() for z in house.zones},
        HouseState(),
        {z.name: RogueState() for z in house.zones},
        {z.name: NeverState() for z in house.zones},
        {},
        None,
    )


def zone_input(view: ZoneView, relay: bool) -> ZoneInput:
    """A zone's view as the core's input: VT lets it heat, its window is shut, it does not cool."""
    return ZoneInput(
        heating_allowed=True,
        window_open=False,
        fresh=view.fresh,
        demand=view.demand,
        current=view.sensor_c,
        target=view.setpoint_c,
        opening=view.opening,
        cycle_s=view.cycle_s,
        wanted=wanted_of(view.demand, relay, None),
        cooling=False,
        relay=relay,
    )


def zbd_step(
    zbd: Zbd,
    views: Sequence[ZoneView],
    vt_known: bool,
    t_s: float,
    boiler_on: bool | None,
    off_taken: bool,
) -> Decision | None:
    """One evaluation at ``t_s``: every zone, the house, the flags' observations. ``boiler_on``:
    whether the boiler runs, by VT; ``off_taken``: whether VT's last decision was "no heat". None
    while VT is not known: the plugin is blind and answers nothing, its zones and house stepped as
    unknown."""
    weight = weights({view.name: view.power_w for view in views if view.weight > 0.0})
    calls: dict[str, ZoneCall] = {}
    for view in views:
        given = zone_input(view, view.name in zbd.relays) if vt_known else UNKNOWN
        result = step_zone(zbd.zones[view.name], given, zbd.zone_params, t_s)
        zbd.zones[view.name] = result.state
        zbd.results[view.name] = result
        zbd.rogue[view.name] = observe(zbd.rogue[view.name], result, t_s, zbd.check_params)
        zbd.never[view.name] = observe_never(zbd.never[view.name], result, zbd.zone_params, t_s)
        if view.name in weight:
            calls[view.name] = ZoneCall(
                result, zbd.settings[view.name], weight[view.name], power_w=view.power_w
            )
    home = HouseInput(calls, boiler_on, off_taken, zbd.threshold_w)
    decision = decide(zbd.house, home, zbd.house_params, t_s)
    zbd.house = decision.state
    zbd.last = decision if vt_known else None
    return zbd.last


def restart(zbd: Zbd) -> None:
    """A restart: the zones' and the house's states afresh; the flags' totals kept (plan C §13)."""
    zbd.zones = {name: ZoneState() for name in zbd.zones}
    zbd.house = HouseState()
    zbd.results = {}
    zbd.last = None
