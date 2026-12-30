"""Entity Fallback: ordered failover between entities of the same domain.

Each config entry is one chain of one kind (see KINDS). It adds an entity of
that domain that wraps the chain's engines, plus a sensor naming the engine
that served the last request and a problem binary sensor that is on while the
primary is failing.
"""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.start import async_at_started
from homeassistant.helpers.typing import ConfigType

from .chain import Chain
from .const import CONF_ENGINES, CONF_KIND, CONF_OVERRIDES, DOMAIN
from .speak import async_setup_speak

type EntityFallbackConfigEntry = ConfigEntry[Chain]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

_DIAGNOSTICS = [Platform.BINARY_SENSOR, Platform.SENSOR]


def _platforms(entry: ConfigEntry) -> list[Platform]:
    return [Platform(entry.data[CONF_KIND]), *_DIAGNOSTICS]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the speak action, which belongs to no chain."""
    async_setup_speak(hass)
    return True


async def async_setup_entry(
    hass: HomeAssistant, entry: EntityFallbackConfigEntry
) -> bool:
    """Set up one chain."""
    entry.runtime_data = chain = Chain(hass, entry)
    entry.async_on_unload(chain.async_close)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    await hass.config_entries.async_forward_entry_setups(entry, _platforms(entry))
    _async_follow_engines(hass, entry)
    return True


async def async_unload_entry(
    hass: HomeAssistant, entry: EntityFallbackConfigEntry
) -> bool:
    """Unload one chain."""
    ir.async_delete_issue(hass, DOMAIN, _missing_issue_id(entry))
    return await hass.config_entries.async_unload_platforms(entry, _platforms(entry))


async def _async_reload(hass: HomeAssistant, entry: EntityFallbackConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


def _missing_issue_id(entry: ConfigEntry) -> str:
    return f"missing_engines_{entry.entry_id}"


@callback
def _async_follow_engines(
    hass: HomeAssistant, entry: EntityFallbackConfigEntry
) -> None:
    """Keep the chain pointing at its engines, and say when one is gone.

    An engine whose entity id is changed is followed. One that no longer
    exists is skipped on every request without anyone being told why, so it
    is raised as a repair. An engine that is merely off still has its entity
    registered and is not reported here: that is what the problem sensor and
    the failover are for.
    """
    engines: list[str] = list(entry.options.get(CONF_ENGINES, []))

    @callback
    def check(_hass: HomeAssistant | None = None) -> None:
        registry = er.async_get(hass)
        missing = [
            entity_id
            for entity_id in engines
            if registry.async_get(entity_id) is None
            and hass.states.get(entity_id) is None
        ]
        if not missing:
            ir.async_delete_issue(hass, DOMAIN, _missing_issue_id(entry))
            return
        ir.async_create_issue(
            hass,
            DOMAIN,
            _missing_issue_id(entry),
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key="missing_engines",
            translation_placeholders={
                "chain": entry.title,
                "engines": ", ".join(missing),
            },
        )

    @callback
    def registry_updated(event: Event[er.EventEntityRegistryUpdatedData]) -> None:
        data = event.data
        old = data.get("old_entity_id") if data["action"] == "update" else None
        if old in engines:
            new = data["entity_id"]
            overrides = entry.options.get(CONF_OVERRIDES) or {}
            # The update listener reloads the chain with the new id.
            hass.config_entries.async_update_entry(
                entry,
                options={
                    **entry.options,
                    CONF_ENGINES: [new if e == old else e for e in engines],
                    CONF_OVERRIDES: {
                        (new if e == old else e): o for e, o in overrides.items()
                    },
                },
            )
        elif data["entity_id"] in engines:
            check()

    @callback
    def about_an_engine(data: er.EventEntityRegistryUpdatedData) -> bool:
        return data["entity_id"] in engines or data.get("old_entity_id") in engines

    entry.async_on_unload(
        hass.bus.async_listen(
            er.EVENT_ENTITY_REGISTRY_UPDATED,
            registry_updated,
            event_filter=about_an_engine,
        )
    )
    # Not before startup has finished: until then an engine without a
    # registry entry may simply not have been set up yet.
    entry.async_on_unload(async_at_started(hass, check))
