"""Names shared by the plugin's Home Assistant side."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "vtherm_zone_boiler_demand"
"""The integration's domain, as in ``manifest.json``."""
VT_REQUIRED: Final = "14.0.0"
"""The first regular release of Versatile Thermostat that can ask a plugin about the boiler. For the texts and the log
only: whether the running one can is asked of it (``vt_boundary``), never read from its number, so
a pre-release of it is as good as the release."""
