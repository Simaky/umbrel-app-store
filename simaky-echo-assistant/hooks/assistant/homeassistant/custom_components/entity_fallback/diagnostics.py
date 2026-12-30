"""Diagnostics for a chain."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import REDACTED
from homeassistant.components.tts import ATTR_VOICE
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_component import DATA_INSTANCES

from . import EntityFallbackConfigEntry
from .const import CONF_OPTIONS, CONF_OVERRIDES


def _redact_options(options: dict[str, Any]) -> dict[str, Any]:
    """Return an engine's options with only the voice readable.

    They are free-form, so any value may be a secret. The names stay.
    """
    return {k: v if k == ATTR_VOICE else REDACTED for k, v in options.items()}


def _redact_settings(settings: dict[str, Any]) -> dict[str, Any]:
    """Return the chain's settings with every engine's options redacted."""
    if not (overrides := settings.get(CONF_OVERRIDES)):
        return settings
    return {
        **settings,
        CONF_OVERRIDES: {
            entity_id: (
                {**override, CONF_OPTIONS: _redact_options(options)}
                if (options := override.get(CONF_OPTIONS))
                else override
            )
            for entity_id, override in overrides.items()
        },
    }


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: EntityFallbackConfigEntry
) -> dict[str, Any]:
    """Return the chain's settings and what happened to each engine."""
    chain = entry.runtime_data
    component = hass.data.get(DATA_INSTANCES, {}).get(chain.kind)

    def engine(entity_id: str) -> dict[str, Any]:
        entity = component.get_entity(entity_id) if component else None
        state = hass.states.get(entity_id)
        return {
            "exists": entity is not None,
            "available": entity.available if entity else None,
            "state": state.state if state else None,
            "supported_languages": (
                list(getattr(entity, "supported_languages", None) or [])
                if entity
                else None
            ),
            "skipped": chain.is_skipped(entity_id),
            "failure": chain.failures.get(entity_id),
        }

    return {
        "entry": {
            "title": entry.title,
            "data": dict(entry.data),
            "options": _redact_settings(dict(entry.options)),
        },
        "chain": {
            "kind": chain.kind,
            "primary": chain.primary,
            "problem": chain.problem,
            "cooldown": chain.cooldown,
            "served_by": chain.served_by,
            "served_at": chain.served_at,
            "fallback_count": chain.fallback_count,
        },
        "engines": [
            {
                "entity_id": e.entity_id,
                "timeout": e.timeout,
                "language": e.language,
                "options": _redact_options(e.options),
                **engine(e.entity_id),
            }
            for e in chain.engines
        ],
    }
