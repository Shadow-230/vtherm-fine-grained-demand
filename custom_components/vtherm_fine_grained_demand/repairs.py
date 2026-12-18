"""The repairs' fix flows: the user settles what the plugin cannot.

- VT's boiler sensor not found: the user picks the entity that shows when the boiler heats. It
  is stored in the plugin's own options under its own key, then the plugin reloads once; VT's
  own sensor, once really there, wins over it (``vt_boundary.read_central``). The only write is
  to the plugin's own config entry: nothing of VT — its entries, states or entities — is touched.
- A zone that keeps asking: once the user has fixed the cause and confirms, the zone's run and
  asking time start again from zero (G36: "since the last reset").
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Final

import probatio
from homeassistant.components.repairs import ConfirmRepairFlow, RepairsFlow
from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.selector import EntitySelector, EntitySelectorConfig

from .const import DOMAIN
from .issues import ZONE_ROGUE, IssueKey
from .options import BOILER, BOILER_DOMAINS, valid_boiler_pick
from .runtime import FgdRuntime
from .vt_boundary import BoilerSource, is_vt_boiler, read_central, really_there

if TYPE_CHECKING:
    from homeassistant.components.repairs.models import RepairsFlowResult
    from homeassistant.core import HomeAssistant

ENTITY_ID: Final = "entity_id"
"""The pick form's field."""


class BoilerPickFlow(RepairsFlow):
    """Issue ``boiler_missing``: pick the entity that shows the boiler's state."""

    def __init__(self, entry_id: str) -> None:
        self._entry_id = entry_id

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> RepairsFlowResult:
        return await self.async_step_pick()

    async def async_step_pick(self, user_input: dict[str, Any] | None = None) -> RepairsFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            entry = self.hass.config_entries.async_get_entry(self._entry_id)
            if entry is None or entry.domain != DOMAIN:
                return self.async_abort(reason="entry_missing")
            if read_central(self.hass).boiler_source is BoilerSource.FOUND:
                return self.async_abort(reason="boiler_found")
            value = user_input.get(ENTITY_ID)
            error = self._refused(value)
            if error is None and isinstance(value, str):
                self.hass.config_entries.async_update_entry(
                    entry, options={**entry.options, BOILER: value}
                )
                if entry.disabled_by is None:
                    self.hass.config_entries.async_schedule_reload(entry.entry_id)
                return self.async_create_entry(data={})
            errors[ENTITY_ID] = error or "not_found"
        schema = probatio.Schema(
            {
                probatio.Required(ENTITY_ID): EntitySelector(
                    EntitySelectorConfig(filter=[{"domain": list(BOILER_DOMAINS)}])
                )
            }
        )
        return self.async_show_form(step_id="pick", data_schema=schema, errors=errors)

    def _refused(self, value: object) -> str | None:
        """Why the picked value cannot be the boiler's state; None when it can."""
        if not isinstance(value, str) or not valid_boiler_pick(value):
            return "not_found"
        registered = er.async_get(self.hass).async_get(value)
        if registered is None and self.hass.states.get(value) is None:
            return "not_found"
        if is_vt_boiler(self.hass, value):
            return "vt_sensor"
        if registered is not None and registered.platform == DOMAIN:
            return "own_entity"
        if not really_there(self.hass, value):
            return "not_there"
        return None


class RogueResetFlow(RepairsFlow):
    """Issues ``zone_rogue_<uid>``: the user has fixed the cause; the zone's count starts
    again."""

    def __init__(self, entry_id: str, zone: str) -> None:
        self._entry_id = entry_id
        self._zone = zone

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> RepairsFlowResult:
        return await self.async_step_confirm()

    async def async_step_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> RepairsFlowResult:
        if user_input is not None:
            entry = self.hass.config_entries.async_get_entry(self._entry_id)
            runtime = getattr(entry, "runtime_data", None) if entry is not None else None
            if (
                entry is None
                or entry.domain != DOMAIN
                or entry.state is not ConfigEntryState.LOADED
                or not isinstance(runtime, FgdRuntime)
            ):
                return self.async_abort(reason="entry_missing")
            if not runtime.reset_rogue(self._zone):
                return self.async_abort(reason="zone_gone")
            return self.async_create_entry(data={})
        return self.async_show_form(
            step_id="confirm", description_placeholders=self._placeholders()
        )

    def _placeholders(self) -> dict[str, str]:
        """The repair's own placeholders (the zone, its share, its hours, as when it was
        raised); the zone's id and empty numbers when they cannot be read."""
        issue = ir.async_get(self.hass).async_get_issue(DOMAIN, f"{ZONE_ROGUE}{self._zone}")
        placeholders = dict(issue.translation_placeholders or {}) if issue is not None else {}
        return {"zone": self._zone, "share": "", "hours": ""} | placeholders


async def async_create_fix_flow(
    hass: HomeAssistant, issue_id: str, data: dict[str, str | int | float | None] | None
) -> RepairsFlow:
    """The fix flow of one of the plugin's repairs."""
    entry_id = (data or {}).get("entry_id")
    zone = (data or {}).get("zone")
    if issue_id == IssueKey.BOILER_MISSING.value and isinstance(entry_id, str):
        return BoilerPickFlow(entry_id)
    if issue_id.startswith(ZONE_ROGUE) and isinstance(entry_id, str) and isinstance(zone, str):
        return RogueResetFlow(entry_id, zone)
    return ConfirmRepairFlow()
