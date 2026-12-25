"""The plugin's core, driven as the plugin will drive it: each zone's request, the house's decision,
the two flags. A thin adapter: what the zones' views say goes into the core's inputs one to one,
and nothing of the core is changed. The age limit on the plugin's answers and its recovery time
(``core/answer.py``) are not modelled: once blind it stops answering at once, and once not, it
answers again at once.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace

from custom_components.vtherm_fine_grained_demand.core.house import (
    Decision,
    HouseInput,
    HouseState,
    ZoneCall,
    call_of,
    decide,
)
from custom_components.vtherm_fine_grained_demand.core.never import NeverState, observe_never
from custom_components.vtherm_fine_grained_demand.core.params import (
    CheckParams,
    HouseParams,
    ZoneParams,
)
from custom_components.vtherm_fine_grained_demand.core.rogue import RogueState, observe
from custom_components.vtherm_fine_grained_demand.core.zone import (
    ZoneInput,
    ZoneResult,
    ZoneState,
    step_zone,
)

from .model import House
from .vt import ZoneView


UNKNOWN = ZoneInput(None, None, None, None, None, None, None, None)
"""A zone of which nothing is known."""


@dataclass(slots=True)
class Fgd:
    zone_params: dict[str, ZoneParams]
    house_params: HouseParams
    check_params: CheckParams
    zones: dict[str, ZoneState]
    house: HouseState
    rogue: dict[str, RogueState]
    never: dict[str, NeverState]
    results: dict[str, ZoneResult]
    last: Decision | None
    """What the last evaluation answered; None before the first and while blind."""


def new_fgd(house: House, zone: ZoneParams, house_params: HouseParams, check: CheckParams) -> Fgd:
    """The core's states afresh for a house; each zone's parameters are the run's, with the weight
    of the house's zone."""
    return Fgd(
        {z.name: replace(zone, weight=z.weight) for z in house.zones},
        house_params,
        check,
        {z.name: ZoneState() for z in house.zones},
        HouseState(),
        {z.name: RogueState() for z in house.zones},
        {z.name: NeverState() for z in house.zones},
        {},
        None,
    )


def zone_input(view: ZoneView) -> ZoneInput:
    """A zone's view as the core's input: VT lets it heat, its window is shut."""
    return ZoneInput(
        heating_allowed=True,
        window_open=False,
        fresh=view.fresh,
        demand=view.demand,
        current=view.sensor_c,
        target=view.setpoint_c,
        opening=view.opening,
        cycle_s=view.cycle_s,
    )


def fgd_step(fgd: Fgd, views: Sequence[ZoneView], vt_known: bool, t_s: float) -> Decision | None:
    """One evaluation at ``t_s``: every zone, the house, the flags' observations. None while VT is
    not known: the plugin is blind and answers nothing, its zones and house stepped as unknown."""
    calls: list[ZoneCall] = []
    for view in views:
        given = zone_input(view) if vt_known else UNKNOWN
        params = fgd.zone_params[view.name]
        result = step_zone(fgd.zones[view.name], given, params, t_s)
        fgd.zones[view.name] = result.state
        fgd.results[view.name] = result
        fgd.rogue[view.name] = observe(fgd.rogue[view.name], result, t_s, fgd.check_params)
        fgd.never[view.name] = observe_never(fgd.never[view.name], given, result, params, t_s)
        calls.append(call_of(result, params.weight, view.power_w))
    decision = decide(fgd.house, HouseInput(calls), fgd.house_params, t_s)
    fgd.house = decision.state
    fgd.last = decision if vt_known else None
    return fgd.last


def restart(fgd: Fgd) -> None:
    """A restart: the zones' and the house's states afresh; the flags' totals kept (plan C §13)."""
    fgd.zones = {name: ZoneState() for name in fgd.zones}
    fgd.house = HouseState()
    fgd.results = {}
    fgd.last = None
