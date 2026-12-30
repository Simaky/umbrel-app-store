"""Text-to-speech entity that fails over between other TTS entities."""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import logging
import os
from collections.abc import AsyncGenerator, Mapping
from typing import Any

from homeassistant.components import tts
from homeassistant.components.tts import (
    TextToSpeechEntity,
    TTSAudioRequest,
    TTSAudioResponse,
    Voice,
)
from homeassistant.components.tts.const import DATA_COMPONENT, DATA_TTS_MANAGER
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import __version__ as HA_VERSION
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import ExtraStoredData
from homeassistant.util import language as language_util
from homeassistant.util.hass_dict import HassKey

from .chain import (
    Chain,
    EngineConfig,
    EngineFailed,
    ReplayBuffer,
    SourceFailed,
    describe,
    run_with_idle_timeout,
)
from .const import DOMAIN, ISSUE_TRACKER

_LOGGER = logging.getLogger(__name__)

# Options the caller may send that say how the audio should be delivered. They
# are left to Home Assistant, which converts whatever the serving engine
# returns, so every engine in the chain can satisfy them.
_DELIVERY_OPTIONS = {
    tts.ATTR_AUDIO_OUTPUT,
    tts.ATTR_PREFERRED_FORMAT,
    tts.ATTR_PREFERRED_SAMPLE_RATE,
    tts.ATTR_PREFERRED_SAMPLE_CHANNELS,
    tts.ATTR_PREFERRED_SAMPLE_BYTES,
    tts.ATTR_PREFERRED_BITRATE,
}

# How long to wait for Home Assistant to finish writing a fallback result to
# its file cache before giving up on removing it.
_EVICT_ATTEMPTS = 20
_EVICT_INTERVAL = 0.5

# Set once the TTS cache turns out not to be laid out the way this code
# expects, so the problem is reported once and not on every fallback.
_CACHE_UNSUPPORTED: HassKey[bool] = HassKey(f"{DOMAIN}_tts_cache_unsupported")


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the TTS entity of a chain."""
    async_add_entities([FallbackTextToSpeech(entry)])


class _PrimaryFacts(ExtraStoredData):
    """What the primary accepts, kept for when its entity does not exist."""

    def __init__(self, data: dict[str, Any]) -> None:
        """Wrap the facts."""
        self.data = data

    def as_dict(self) -> dict[str, Any]:
        """Return the facts."""
        return self.data


class FallbackTextToSpeech(TextToSpeechEntity):
    """Speaks with the first engine of the chain that produces audio.

    Languages, voices and options are those of the primary engine, so the
    entity can stand in for it. They are remembered across restarts: callers
    keep using the primary's language codes while its entity does not exist
    (its integration failed to load because the server is off). A request's
    options go to the primary only; each fallback engine uses the language and
    options configured for it.
    """

    def __init__(self, entry: ConfigEntry) -> None:
        """Initialize the entity."""
        self._chain: Chain = entry.runtime_data
        # Home Assistant's TTS manager refuses an engine without a name.
        self._attr_name = entry.title
        self._attr_unique_id = entry.entry_id
        self._facts: dict[str, Any] | None = None

    async def async_added_to_hass(self) -> None:
        """Restore what the primary accepted before the restart."""
        await super().async_added_to_hass()
        if (
            self._facts is None
            and (last := await self.async_get_last_extra_data())
            and last.as_dict().get("primary") == self._chain.primary
        ):
            self._facts = last.as_dict()

    @property
    def extra_restore_state_data(self) -> ExtraStoredData | None:
        """Save what the primary accepts."""
        facts = self._primary_facts()
        return _PrimaryFacts(facts) if facts else None

    def _engine(self, entity_id: str | None) -> TextToSpeechEntity | None:
        if entity_id is None:
            return None
        return self.hass.data[DATA_COMPONENT].get_entity(entity_id)

    def _primary_facts(self) -> dict[str, Any] | None:
        """Return the primary's languages and options, live or remembered.

        While the primary has never been seen, the next engine that exists
        stands in for it.
        """
        if primary := self._engine(self._chain.primary):
            self._facts = {
                "primary": primary.entity_id,
                "languages": list(primary.supported_languages),
                "default_language": primary.default_language,
                "options": list(primary.supported_options or []),
            }
        if self._facts is not None:
            return self._facts
        for engine in self._chain.engines:
            if entity := self._engine(engine.entity_id):
                return {
                    "languages": list(entity.supported_languages),
                    "default_language": entity.default_language,
                    "options": list(entity.supported_options or []),
                }
        return None

    @property
    def supported_languages(self) -> list[str]:
        """Return the primary engine's languages."""
        if facts := self._primary_facts():
            return list(facts["languages"])
        return [self.default_language]

    @property
    def default_language(self) -> str:
        """Return the primary engine's default language."""
        if facts := self._primary_facts():
            return str(facts["default_language"])
        if self._chain.engines and (language := self._chain.engines[0].language):
            return language
        return self.hass.config.language

    @property
    def supported_options(self) -> list[str]:
        """Return the primary engine's options, without the delivery ones."""
        if facts := self._primary_facts():
            return [o for o in facts["options"] if o not in _DELIVERY_OPTIONS]
        return []

    @property
    def default_options(self) -> Mapping[str, Any] | None:
        """Return no defaults: each engine applies its own."""
        return None

    @callback
    def async_get_supported_voices(self, language: str) -> list[Voice] | None:
        """Return the primary engine's voices."""
        if primary := self._engine(self._chain.primary):
            return primary.async_get_supported_voices(language)
        return None

    async def async_get_tts_audio(
        self, message: str, language: str, options: dict[str, Any]
    ) -> tts.TtsAudioType:
        """Return the whole audio for a message.

        Home Assistant asks through async_stream_tts_audio; this is for a
        caller that uses the entity directly.
        """

        async def text() -> AsyncGenerator[str]:
            yield message

        response = await self.async_stream_tts_audio(
            TTSAudioRequest(language, options, text())
        )
        return response.extension, b"".join(
            [chunk async for chunk in response.data_gen]
        )

    async def async_stream_tts_audio(
        self, request: TTSAudioRequest
    ) -> TTSAudioResponse:
        """Return audio from the first engine that produces any.

        Failover happens up to the first audio chunk. After that the listener
        has already heard part of the answer, so a failure is passed on.
        """
        chain = self._chain
        text = ReplayBuffer[str](self.hass, request.message_gen)
        errors: list[str] = []
        try:
            for engine in chain.candidates():
                try:
                    extension, first, rest = await self._async_try_engine(
                        engine, request, text
                    )
                except EngineFailed as err:
                    if isinstance(failure := text.blame(err), SourceFailed):
                        raise HomeAssistantError(
                            f"The text for {self.entity_id} broke off: {failure}"
                        ) from failure
                    chain.record_failure(engine, describe(err))
                    errors.append(f"{engine.entity_id}: {describe(err)}")
                    continue
                chain.record_success(engine)
                return TTSAudioResponse(
                    extension, self._async_serve(engine, text, first, rest)
                )
        except BaseException:
            text.cancel()
            raise
        text.cancel()
        raise HomeAssistantError(
            f"No TTS engine of {self.entity_id} produced audio ({'; '.join(errors)})"
        )

    async def _async_try_engine(
        self, engine: EngineConfig, request: TTSAudioRequest, text: ReplayBuffer[str]
    ) -> tuple[str, bytes, AsyncGenerator[bytes] | None]:
        """Return the extension, first audio chunk and remaining audio."""
        entity = self._engine(engine.entity_id)
        if entity is None or not entity.available:
            raise EngineFailed("entity is not available")

        language = self._language(engine, entity, request.language)
        options = dict(entity.default_options or {})
        options.update(engine.options)
        if self._chain.is_primary(engine):
            supported = entity.supported_options or []
            options.update({k: v for k, v in request.options.items() if k in supported})

        async def first_audio() -> tuple[str, bytes, AsyncGenerator[bytes] | None]:
            if not entity.async_supports_streaming_input():
                message = "".join(await text.wait_done())
                extension, data = await entity.async_internal_get_tts_audio(
                    message, language, options
                )
                if not extension or not data:
                    raise EngineFailed("no audio returned")
                return extension, data, None

            response = await entity.internal_async_stream_tts_audio(
                TTSAudioRequest(language, options, text.reader())
            )
            try:
                async for chunk in response.data_gen:
                    if chunk:
                        return response.extension, chunk, response.data_gen
            except BaseException:
                await response.data_gen.aclose()
                raise
            raise EngineFailed("no audio returned")

        try:
            return await run_with_idle_timeout(
                self.hass, first_audio(), text, engine.timeout
            )
        except EngineFailed:
            raise
        except Exception as err:
            raise EngineFailed(describe(err)) from err

    @staticmethod
    def _language(
        engine: EngineConfig, entity: TextToSpeechEntity, requested: str
    ) -> str:
        """Return the language to ask the engine for."""
        supported = entity.supported_languages or []
        for wanted in (engine.language, requested):
            if wanted is None:
                continue
            if wanted in supported:
                return wanted
            if matches := language_util.matches(wanted, supported):
                return matches[0]
        return entity.default_language

    async def _async_serve(
        self,
        engine: EngineConfig,
        text: ReplayBuffer[str],
        first: bytes,
        rest: AsyncGenerator[bytes] | None,
    ) -> AsyncGenerator[bytes]:
        """Yield the serving engine's audio."""
        chain = self._chain
        try:
            yield first
            if rest is not None:
                try:
                    async for chunk in rest:
                        yield chunk
                except Exception as err:
                    if text.error is None:
                        chain.record_failure(
                            engine, f"failed mid-stream: {describe(err)}"
                        )
                    raise
        finally:
            if rest is not None:
                await rest.aclose()
            if not chain.is_primary(engine) and text.done and text.error is None:
                self.hass.async_create_background_task(
                    self._async_evict_cached("".join(text.chunks)),
                    "entity_fallback_evict_tts_cache",
                )
            text.cancel()

    async def _async_evict_cached(self, message: str) -> None:
        """Remove a fallback engine's audio from Home Assistant's TTS cache.

        The cache is keyed by this entity, not by the engine that spoke, so a
        phrase rendered by a fallback would otherwise keep its voice after the
        primary is back.
        """
        if self.hass.data.get(_CACHE_UNSUPPORTED):
            return
        try:
            manager = self.hass.data[DATA_TTS_MANAGER]
            mem_cache, file_cache = manager.mem_cache, manager.file_cache
            cache_dir = manager.cache_dir
            if not (
                isinstance(mem_cache, dict)
                and isinstance(file_cache, dict)
                and isinstance(cache_dir, str)
            ):
                raise TypeError("the TTS cache is not laid out as expected")
            prefix = f"{hashlib.sha1(message.encode()).hexdigest()}_"
            suffix = f"_{self.entity_id}"

            def keys(cache: dict[str, Any]) -> list[str]:
                return [
                    key
                    for key in cache
                    if key.startswith(prefix) and key.endswith(suffix)
                ]

            for key in keys(mem_cache):
                mem_cache.pop(key, None)

            # The file is written once the audio has been fully generated,
            # which is shortly after this runs.
            for _ in range(_EVICT_ATTEMPTS):
                if found := keys(file_cache):
                    for key in found:
                        filename = file_cache.pop(key)
                        path = os.path.join(cache_dir, filename)
                        await self.hass.async_add_executor_job(_remove, path)
                    return
                await asyncio.sleep(_EVICT_INTERVAL)
        except Exception:
            # Failover itself is not affected: the only loss is that a phrase
            # spoken by a fallback keeps that voice while it stays cached.
            self.hass.data[_CACHE_UNSUPPORTED] = True
            _LOGGER.exception(
                "Could not remove the fallback audio of %s from the TTS cache; "
                "not trying again until Home Assistant restarts",
                self.entity_id,
            )
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                "tts_cache_unsupported",
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                learn_more_url=ISSUE_TRACKER,
                translation_key="tts_cache_unsupported",
                translation_placeholders={"version": HA_VERSION},
            )


def _remove(path: str) -> None:
    with contextlib.suppress(FileNotFoundError):
        os.remove(path)
