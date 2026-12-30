"""Sensor naming the engine that served a chain's last request."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .chain import Chain


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the diagnostic sensor of a chain."""
    async_add_entities([ServedBySensor(entry)])


class ServedBySensor(SensorEntity):
    """The engine that served the last request, and why others did not."""

    _attr_should_poll = False
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:swap-vertical"

    def __init__(self, entry: ConfigEntry) -> None:
        """Initialize the sensor."""
        self._chain: Chain = entry.runtime_data
        self._attr_name = f"{entry.title} served by"
        self._attr_unique_id = f"{entry.entry_id}_served_by"

    async def async_added_to_hass(self) -> None:
        """Follow the chain."""
        self.async_on_remove(self._chain.async_add_listener(self.async_write_ha_state))

    @property
    def native_value(self) -> str | None:
        """Return the entity_id of the engine that served the last request."""
        return self._chain.served_by

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the state of every engine in the chain."""
        chain = self._chain
        return {
            "served_at": chain.served_at,
            "primary": chain.primary,
            "fallback_count": chain.fallback_count,
            "engines": [
                {
                    "entity_id": engine.entity_id,
                    "skipped": chain.is_skipped(engine.entity_id),
                    **chain.failures.get(engine.entity_id, {}),
                }
                for engine in chain.engines
            ],
        }
