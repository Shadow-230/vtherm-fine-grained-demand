"""What is compared: VT's own thresholds (a count of 1, or a power threshold), and the plugin with
its full-or-nothing rules or with the partial ones."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from custom_components.vtherm_fine_grained_demand.core.params import (
    CheckParams,
    HouseParams,
    ZoneParams,
)

from .model import House
from .vt import VtSettings

_ZONE = ZoneParams()
_HOUSE = HouseParams()
_CHECK = CheckParams()


class Kind(StrEnum):
    VT_COUNT = "vt_count"
    VT_POWER = "vt_power"
    FGD = "fgd"


@dataclass(frozen=True)
class Variant:
    name: str
    kind: Kind
    vt: VtSettings
    """VT's thresholds: the baseline's own, or the plugin's fall-back when it defers."""
    zone: ZoneParams = _ZONE
    house: HouseParams = _HOUSE
    check: CheckParams = _CHECK


POWER_SHARES = (("vt_power_50", 0.5), ("vt_power_100", 1.0), ("vt_power_150", 1.5))
"""VT's power threshold as a share of the largest zone's device power."""


def variants(house: House) -> tuple[Variant, ...]:
    """The six variants of a house: ``vt_count`` (count 1, power off); ``vt_power_50/100/150``
    (count off, a whole-watt threshold of 0.5, 1.0, 1.5 times the largest device power);
    ``fgd_full`` (no lasting demand, no partial shortfall) and ``fgd_partial`` (the defaults).
    The plugin's fall-back is ``vt_count``'s thresholds with no activation delay."""
    fall_back = VtSettings(count=1, power_w=0.0, activation_delay_s=0.0)
    largest = max(zone.device_power_w for zone in house.zones)
    power = tuple(
        Variant(
            name,
            Kind.VT_POWER,
            VtSettings(count=0, power_w=float(int(share * largest)), activation_delay_s=0.0),
        )
        for name, share in POWER_SHARES
    )
    return (
        Variant("vt_count", Kind.VT_COUNT, fall_back),
        *power,
        Variant(
            "fgd_full",
            Kind.FGD,
            fall_back,
            zone=ZoneParams(lasting=False, partial_shortfall=False),
        ),
        Variant("fgd_partial", Kind.FGD, fall_back),
    )
