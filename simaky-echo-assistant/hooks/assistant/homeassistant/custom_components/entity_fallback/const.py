"""Constants for Entity Fallback."""

from __future__ import annotations

from dataclasses import dataclass

DOMAIN = "entity_fallback"
ISSUE_TRACKER = (
    "https://github.com/miguelangel-nubla/homeassistant-entity-fallback/issues"
)

CONF_KIND = "kind"
CONF_ENGINES = "engines"
CONF_TIMEOUT = "timeout"
CONF_COOLDOWN = "cooldown"
CONF_OVERRIDES = "overrides"

# Per-engine override keys.
CONF_LANGUAGE = "language"
CONF_OPTIONS = "options"
# Speech-to-text: an empty transcription goes on to the next engine.
CONF_PASS_ON_EMPTY = "pass_on_empty"

# Seconds a failed engine is skipped before it is tried again.
DEFAULT_COOLDOWN = 300.0


@dataclass(frozen=True)
class Kind:
    """A kind of entity a chain can be made of.

    The key in KINDS is both the entity domain of the engines and the name of
    the platform module that wraps them (`tts.py` for `tts`).
    """

    timeout: float
    """Default seconds an engine may stay silent once it has its input."""


# To support another domain, see docs/development.md.
# The per-engine form in config_flow.py offers a voice and options for `tts` only.
KINDS: dict[str, Kind] = {
    # Since the last text the engine was given.
    "tts": Kind(timeout=5.0),
    # Since the end of the audio.
    "stt": Kind(timeout=8.0),
    # Until the agent's first sign of life: a piece of its answer or all of it.
    # Generous, because some agents show nothing until the answer is ready.
    "conversation": Kind(timeout=30.0),
}
