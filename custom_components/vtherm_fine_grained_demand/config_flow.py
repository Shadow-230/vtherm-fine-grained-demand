"""The plugin's configuration form.

The skeleton asks only for a confirmation; the settings (``plan-0.1.md`` §8) come in P4.
"""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult

from .const import DOMAIN


class FineGrainedDemandConfigFlow(ConfigFlow, domain=DOMAIN):
    """One entry per Home Assistant (``single_config_entry`` in the manifest)."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Confirm, then create the entry."""
        if user_input is not None:
            return self.async_create_entry(title="VTherm Fine-Grained Demand", data={})
        return self.async_show_form(step_id="user")
