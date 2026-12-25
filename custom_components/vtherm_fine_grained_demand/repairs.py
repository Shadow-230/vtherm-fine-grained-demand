"""The repairs' fix flows: the user settles what the plugin cannot.

- VT's thresholds both off (``thresholds_zero``): once the user confirms, the plugin sets VT's
  number of active devices to 1 and checks that VT took it. It is the plugin's only write to VT,
  made only while both thresholds are known and off (``vt_boundary.set_count_threshold``): a
  non-zero threshold is never touched, and nothing is written without the confirmation. While a
  threshold cannot be read, and none is known to be on, the form stays and says so.
- A zone that keeps asking: once the user has fixed the cause and confirms, the zone's run and
  asking time start again from zero (G36: "since the last reset").

A flow never changes what the plugin decides; neither can disturb the heating.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from homeassistant.components.repairs import ConfirmRepairFlow, RepairsFlow
from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers import issue_registry as ir

from .const import DOMAIN
from .issues import ZONE_ROGUE, IssueKey
from .runtime import FgdRuntime
from .vt_boundary import ThresholdResult, set_count_threshold

if TYPE_CHECKING:
    from homeassistant.components.repairs.models import RepairsFlowResult
    from homeassistant.core import HomeAssistant

_THRESHOLD_ERRORS = {
    ThresholdResult.NOT_KNOWN: "thresholds_not_known",
    ThresholdResult.NOT_FOUND: "thresholds_not_found",
    ThresholdResult.NOT_TAKEN: "thresholds_not_taken",
}
"""What the form says when VT's number could not be set; the other results close the flow."""


class ThresholdsFlow(RepairsFlow):
    """Issue ``thresholds_zero``: the user confirms, and VT's number of active devices is set to
    1 while both thresholds are off."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> RepairsFlowResult:
        return await self.async_step_confirm()

    async def async_step_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> RepairsFlowResult:
        if user_input is not None:
            result = await set_count_threshold(self.hass)
            error = _THRESHOLD_ERRORS.get(result)
            if error is None:
                # Done, or a threshold is known not to be off any more: nothing is left to set.
                return self.async_create_entry(data={})
            return self.async_show_form(step_id="confirm", errors={"base": error})
        return self.async_show_form(step_id="confirm")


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
    """The fix flow of one of the plugin's repairs. Every fixable repair must be named here: an
    unknown id would get Home Assistant's bare confirmation, which claims the repair solved."""
    entry_id = (data or {}).get("entry_id")
    zone = (data or {}).get("zone")
    if issue_id == IssueKey.THRESHOLDS_ZERO.value:
        return ThresholdsFlow()
    if issue_id.startswith(ZONE_ROGUE) and isinstance(entry_id, str) and isinstance(zone, str):
        return RogueResetFlow(entry_id, zone)
    return ConfirmRepairFlow()
