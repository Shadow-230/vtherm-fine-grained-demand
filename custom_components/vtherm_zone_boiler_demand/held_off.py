"""The reading of the entity that holds the heating off, as ``core/held_off.py`` takes it."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from homeassistant.const import STATE_OFF, STATE_ON

from .core.held_off import Signal

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)


def held_off_signal(hass: HomeAssistant, entity_id: str | None) -> Signal:
    """What the entity says now: "on" or "off", anything else cannot be read. Never raises."""
    if entity_id is None:
        return Signal.NOT_SET
    try:
        state = hass.states.get(entity_id)
        value = state.state if state is not None else None
    except Exception:
        _LOGGER.debug("The entity that holds the heating off could not be read", exc_info=True)
        return Signal.UNREADABLE
    if value == STATE_ON:
        return Signal.ON
    if value == STATE_OFF:
        return Signal.OFF
    return Signal.UNREADABLE
