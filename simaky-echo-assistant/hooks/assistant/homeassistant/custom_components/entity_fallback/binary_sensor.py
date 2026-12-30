"""Problem sensor that is on while a chain's primary engine is failing."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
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
    """Set up the problem sensor of a chain."""
    async_add_entities([PrimaryProblemSensor(entry)])


class PrimaryProblemSensor(BinarySensorEntity):
    """On from the primary's first failure until it serves a request again.

    Failover hides an outage from whoever is listening, so this is what an
    alert should watch.
    """

    _attr_should_poll = False
    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, entry: ConfigEntry) -> None:
        """Initialize the sensor."""
        self._chain: Chain = entry.runtime_data
        self._attr_name = f"{entry.title} problem"
        self._attr_unique_id = f"{entry.entry_id}_problem"

    async def async_added_to_hass(self) -> None:
        """Follow the chain."""
        self.async_on_remove(self._chain.async_add_listener(self.async_write_ha_state))

    @property
    def is_on(self) -> bool:
        """Return True while the primary's last attempt has failed."""
        return self._chain.problem

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the primary and why it failed."""
        chain = self._chain
        return {
            "primary": chain.primary,
            **chain.failures.get(chain.primary or "", {}),
        }
