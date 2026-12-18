"""Simulator tests: plain pytest, no Home Assistant (as ``tests/core``).

Written from plan-0.1 item D (§5 the model, §6 the contract, §8 the tests), not from the code. The
fixtures here build small houses and views of their own — generic numbers, nothing of any real
installation — so that each test controls what it asserts. The simulator's own houses
(``sim.houses``) are checked in ``test_houses.py`` only.

The helpers are fixtures (factories), not an importable module, so that the tests also run from
another checkout's root.
"""

from __future__ import annotations

import sys
from collections.abc import Callable, Iterator
from typing import Any

import pytest

from sim.model import (
    Actuator,
    Algorithm,
    Coupling,
    Device,
    Emitter,
    EmitterKind,
    House,
    Space,
    Zone,
)
from sim.vt import ZoneView


@pytest.fixture(autouse=True, scope="session")
def _no_home_assistant(pytestconfig: pytest.Config) -> Iterator[None]:
    """Run on their own, the simulator tests import nothing of Home Assistant — neither the code
    under test nor the tests themselves. In one run with the other tests, Home Assistant's plugin
    has loaded it first, and there is nothing to check."""
    yield
    if pytestconfig.pluginmanager.has_plugin("homeassistant"):
        return
    loaded = sorted(name for name in sys.modules if name.split(".")[0] == "homeassistant")
    assert not loaded, f"the simulator tests imported Home Assistant: {loaded[:5]}"


HouseFactory = Callable[..., House]
ViewFactory = Callable[..., ZoneView]


@pytest.fixture
def house_factory() -> HouseFactory:
    """A small valid house: one space, one radiator emitter and one zone per name.

    Per zone: 10 m² worth of capacity (3e5 J/K) and loss (20 W/K), a 1000 W radiator at ΔT 50 K
    (exponent 1.3, flow conductance 200 W/K, capacity 1e5 J/K) on a TRV (60 s), a TPI valve zone
    with a 300 s cycle, threshold 0.1, setpoint 21 °C. Everything can be changed by keyword.
    """

    def build(
        names: tuple[str, ...] = ("a",),
        *,
        name: str = "test",
        device: Device = Device.VALVE,
        algorithm: Algorithm = Algorithm.TPI,
        actuator: Actuator = Actuator.TRV,
        travel_s: float = 60.0,
        threshold: float = 0.1,
        weight: float = 1.0,
        cycle_s: float = 300.0,
        capacity_j_k: float = 3.0e5,
        loss_w_k: float = 20.0,
        gains_w: float = 0.0,
        nominal_w: float = 1000.0,
        emitter_capacity_j_k: float = 1.0e5,
        couplings: tuple[Coupling, ...] = (),
        groups: tuple[tuple[str, ...], ...] = (),
        broken: bool = False,
    ) -> House:
        spaces = tuple(
            Space(
                name=n,
                area_m2=10.0,
                capacity_j_k=capacity_j_k,
                loss_w_k=loss_w_k,
                gains_w=gains_w,
            )
            for n in names
        )
        emitters = tuple(
            Emitter(
                name=f"{n}_em",
                space=n,
                kind=EmitterKind.RADIATOR,
                nominal_w=nominal_w,
                nominal_dt_k=50.0,
                exponent=1.3,
                capacity_j_k=emitter_capacity_j_k,
                flow_w_k=nominal_w / 5.0,
                actuator=actuator,
                travel_s=travel_s,
            )
            for n in names
        )
        zones = tuple(
            Zone(
                name=n,
                space=n,
                emitters=(f"{n}_em",),
                device=device,
                algorithm=algorithm,
                cycle_s=cycle_s,
                device_power_w=nominal_w,
                setpoint_c=21.0,
                threshold=threshold,
                weight=weight,
                broken=broken,
            )
            for n in names
        )
        return House(
            name=name,
            description="a test house",
            spaces=spaces,
            couplings=couplings,
            emitters=emitters,
            zones=zones,
            groups=groups,
        )

    return build


@pytest.fixture
def view_factory() -> ViewFactory:
    """A zone's view as VT's side of the simulator hands it over (all fields by keyword)."""

    def build(**given: Any) -> ZoneView:
        fields: dict[str, Any] = {
            "name": "a",
            "demand": 0.5,
            "devices_active": 0,
            "fresh": True,
            "sensor_c": 20.0,
            "setpoint_c": 21.0,
            "cycle_s": 300.0,
            "power_w": 1000.0,
            "weight": 1.0,
            "opening": None,
        }
        unknown = set(given) - set(fields)
        assert not unknown, f"unknown ZoneView fields {sorted(unknown)}"
        fields.update(given)
        return ZoneView(**fields)

    return build
