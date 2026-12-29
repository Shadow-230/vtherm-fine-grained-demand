"""What is compared: VT's own thresholds (a count of 1, or a power threshold), and the plugin with
every zone calling by its temperature or every zone by the power it asks for."""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import StrEnum

from custom_components.vtherm_zone_boiler_demand.core.params import (
    CheckParams,
    HouseParams,
    Way,
    ZoneParams,
    ZoneSettings,
)

from .model import House
from .vt import VtSettings

_ZONE = ZoneParams()
_HOUSE = HouseParams()
_CHECK = CheckParams()
_SETTINGS = ZoneSettings()


class Kind(StrEnum):
    VT_COUNT = "vt_count"
    VT_POWER = "vt_power"
    ZBD = "zbd"


@dataclass(frozen=True)
class Variant:
    name: str
    kind: Kind
    vt: VtSettings
    """VT's thresholds: the baseline's own, or the plugin's fall-back when it defers. On the power
    threshold the plugin's zones by power decide too."""
    zone: ZoneParams = _ZONE
    house: HouseParams = _HOUSE
    check: CheckParams = _CHECK
    settings: ZoneSettings = _SETTINGS
    """What is set for every zone of the plugin's variants; a zone by power has its own watts in
    ``own``."""


POWER_SHARES = (("vt_power_50", 0.5), ("vt_power_100", 1.0), ("vt_power_150", 1.5))
"""VT's power threshold as a share of the largest zone's device power."""
PERCENT_SHARE = 0.5
"""…and the one of ``zbd_percent``: that of ``vt_power_50``."""


def variants(house: House) -> tuple[Variant, ...]:
    """The six variants of a house: ``vt_count`` (count 1, power off); ``vt_power_50/100/150``
    (count off, a whole-watt threshold of 0.5, 1.0, 1.5 times the largest device power);
    ``zbd`` (every zone by temperature) and ``zbd_percent`` (every zone by power), both at the
    plugin's defaults.
    The plugin's fall-back is ``vt_count``'s thresholds with no activation delay; ``zbd_percent``
    has a power threshold beside them, ``PERCENT_SHARE`` of the largest device power."""
    fall_back = VtSettings(count=1, power_w=0.0, activation_delay_s=0.0)
    largest = max(zone.device_power_w for zone in house.zones)
    by_power = replace(fall_back, power_w=float(int(PERCENT_SHARE * largest)))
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
        Variant("zbd", Kind.ZBD, fall_back, settings=ZoneSettings(way=Way.TEMPERATURE)),
        Variant("zbd_percent", Kind.ZBD, by_power, settings=ZoneSettings(way=Way.PERCENT)),
    )
