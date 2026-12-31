"""Sensors with today's requests and tokens of Gemini and Ollama."""

from __future__ import annotations

from copy import deepcopy
from typing import Any
from zoneinfo import ZoneInfo

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.config_entries import SIGNAL_CONFIG_ENTRY_CHANGED, ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.storage import Store
from homeassistant.helpers.typing import ConfigType, DiscoveryInfoType
from homeassistant.util import dt as dt_util

from .counter import Counter, watch_gemini, watch_ollama


async def async_setup_platform(
    hass: HomeAssistant, config: ConfigType, async_add_entities: AddEntitiesCallback, discovery_info: DiscoveryInfoType | None = None
) -> None:
    """Set up the sensors and start counting."""
    store: Store[dict[str, Any]] = Store(hass, 1, "echo_usage")
    sensors: list[UsageSensor] = []

    @callback
    def show() -> None:
        for sensor in sensors:
            sensor.async_write_ha_state()

    @callback
    def changed() -> None:
        store.async_delay_save(lambda: {key: counter.data for key, counter in counters.items()}, 10)
        show()

    # Google starts a new day at midnight in California
    pacific = await dt_util.async_get_time_zone("America/Los_Angeles") or ZoneInfo("UTC")
    counters = {"gemini": Counter(lambda: dt_util.now(pacific), changed), "ollama": Counter(dt_util.now, changed)}
    for key, data in (await store.async_load() or {}).items():
        counters[key].restore(data)
    async_add_entities(
        sensors := [
            UsageSensor(key, name, kind, counters[key])
            for key, name in (("gemini", "Gemini"), ("ollama", "Ollama"))
            for kind in ("requests", "tokens")
        ]
    )

    watched = {"google_generative_ai_conversation": (watch_gemini, "gemini"), "ollama": (watch_ollama, "ollama")}

    @callback
    def watch(_change: Any, entry: ConfigEntry) -> None:
        """Watch the client of an integration, which is a new one after every reload."""
        if entry.domain not in watched or entry.state is not ConfigEntryState.LOADED:
            return
        client = entry.runtime_data
        if not getattr(client, "echo_usage", False):
            client.echo_usage = True
            start, key = watched[entry.domain]
            start(client, counters[key])

    async_dispatcher_connect(hass, SIGNAL_CONFIG_ENTRY_CHANGED, watch)
    for entry in hass.config_entries.async_entries():
        watch(None, entry)

    @callback
    def every_minute(_now: Any) -> None:
        if any([counter.new_day() for counter in counters.values()]):
            changed()

    async_track_time_change(hass, every_minute, second=0)


class UsageSensor(SensorEntity):
    """Requests or tokens of one provider since its last midnight."""

    _attr_should_poll = False
    _attr_state_class = SensorStateClass.TOTAL_INCREASING

    def __init__(self, key: str, name: str, kind: str, counter: Counter) -> None:
        """Initialize the sensor."""
        self._counter = counter
        self._kind = kind
        self.entity_id = f"sensor.echo_{key}_{kind}"
        self._attr_unique_id = f"echo_{key}_{kind}"
        self._attr_name = f"{name}: {'запити' if kind == 'requests' else 'токени'} сьогодні"
        self._attr_icon = "mdi:message-processing-outline" if kind == "requests" else "mdi:counter"

    @property
    def native_value(self) -> int:
        """Return today's sum."""
        counter = self._counter
        return counter.total("requests") if self._kind == "requests" else counter.total("input_tokens") + counter.total("output_tokens")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the numbers behind the sum."""
        counter = self._counter
        if self._kind == "tokens":
            return {"input_tokens": counter.total("input_tokens"), "output_tokens": counter.total("output_tokens")}
        return {
            "failed": counter.total("failed"),
            # Copies: Home Assistant would compare the changed dicts with themselves and see no change
            **deepcopy({key: counter.data[key] for key in ("models", "limits", "last")}),
            "resets_at": counter.resets_at.isoformat(),
        }
