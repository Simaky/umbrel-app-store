"""Speech-to-text entity that fails over between other STT entities."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterable
from dataclasses import replace
from typing import Any

from homeassistant.components import stt
from homeassistant.components.stt import (
    AudioBitRates,
    AudioChannels,
    AudioCodecs,
    AudioFormats,
    AudioSampleRates,
    SpeechAudioProcessing,
    SpeechMetadata,
    SpeechResult,
    SpeechResultState,
    SpeechToTextEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import ExtraStoredData
from homeassistant.util import language as language_util

from .chain import (
    Chain,
    EngineConfig,
    EngineFailed,
    ReplayBuffer,
    SourceFailed,
    describe,
    run_with_idle_timeout,
)

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the STT entity of a chain."""
    async_add_entities([FallbackSpeechToText(entry)])


class _PrimaryLanguages(ExtraStoredData):
    """The primary's languages, kept for when its entity does not exist."""

    def __init__(self, data: dict[str, Any]) -> None:
        """Wrap the languages."""
        self.data = data

    def as_dict(self) -> dict[str, Any]:
        """Return the languages."""
        return self.data


class FallbackSpeechToText(SpeechToTextEntity):
    """Transcribes with the first engine of the chain that returns a result.

    The audio is kept while it streams to an engine, so the next engine can be
    given the same audio from the start. Languages are those of the primary,
    remembered across restarts so callers keep using its language codes while
    its entity does not exist. Audio formats are those every engine accepts.
    """

    def __init__(self, entry: ConfigEntry) -> None:
        """Initialize the entity."""
        self._chain: Chain = entry.runtime_data
        self._attr_name = entry.title
        self._attr_unique_id = entry.entry_id
        self._languages: dict[str, Any] | None = None

    async def async_added_to_hass(self) -> None:
        """Restore the languages the primary accepted before the restart."""
        await super().async_added_to_hass()
        if (
            self._languages is None
            and (last := await self.async_get_last_extra_data())
            and last.as_dict().get("primary") == self._chain.primary
        ):
            self._languages = last.as_dict()

    @property
    def extra_restore_state_data(self) -> ExtraStoredData | None:
        """Save the primary's languages."""
        _ = self.supported_languages
        return _PrimaryLanguages(self._languages) if self._languages else None

    def _engine(self, entity_id: str | None) -> SpeechToTextEntity | None:
        if entity_id is None:
            return None
        return stt.async_get_speech_to_text_entity(self.hass, entity_id)

    def _engines(self) -> list[SpeechToTextEntity]:
        return [
            entity
            for engine in self._chain.engines
            if (entity := self._engine(engine.entity_id)) is not None
        ]

    def _common[T](self, attribute: str, default: list[T]) -> list[T]:
        """Return the values of a supported_* list that every engine accepts."""
        engines = self._engines()
        if not engines:
            return default
        primary: list[T] = list(getattr(engines[0], attribute))
        common = primary
        for entity in engines[1:]:
            others = getattr(entity, attribute)
            common = [value for value in common if value in others]
        # Engines with nothing in common: offer what the first one accepts
        # rather than nothing. The others then fail the check of each request.
        return common or primary

    @property
    def supported_languages(self) -> list[str]:
        """Return the primary engine's languages."""
        if primary := self._engine(self._chain.primary):
            self._languages = {
                "primary": primary.entity_id,
                "languages": list(primary.supported_languages),
            }
        if self._languages is not None:
            return list(self._languages["languages"])
        if engines := self._engines():
            return engines[0].supported_languages
        return [self.hass.config.language]

    @property
    def supported_formats(self) -> list[AudioFormats]:
        """Return the formats every engine accepts."""
        return self._common("supported_formats", [AudioFormats.WAV])

    @property
    def supported_codecs(self) -> list[AudioCodecs]:
        """Return the codecs every engine accepts."""
        return self._common("supported_codecs", [AudioCodecs.PCM])

    @property
    def supported_bit_rates(self) -> list[AudioBitRates]:
        """Return the bit rates every engine accepts."""
        return self._common("supported_bit_rates", [AudioBitRates.BITRATE_16])

    @property
    def supported_sample_rates(self) -> list[AudioSampleRates]:
        """Return the sample rates every engine accepts."""
        return self._common(
            "supported_sample_rates", [AudioSampleRates.SAMPLERATE_16000]
        )

    @property
    def supported_channels(self) -> list[AudioChannels]:
        """Return the channel counts every engine accepts."""
        return self._common("supported_channels", [AudioChannels.CHANNEL_MONO])

    @property
    def audio_processing(self) -> SpeechAudioProcessing:
        """Return the primary engine's audio processing needs."""
        if engines := self._engines():
            return engines[0].audio_processing
        return super().audio_processing

    async def async_process_audio_stream(
        self, metadata: SpeechMetadata, stream: AsyncIterable[bytes]
    ) -> SpeechResult:
        """Return the transcription of the first engine that gives one.

        An empty transcription is a result (nobody spoke), not a failure.
        An engine set to pass on empty hands the audio to the next engine
        instead: a closed-vocabulary engine such as speech-to-phrase returns
        nothing when it heard words it does not know. That engine is working,
        so it is not blamed; if no later engine hears more, its empty result
        is the answer.
        """
        chain = self._chain
        audio = ReplayBuffer[bytes](self.hass, stream)
        # The first engine that passed on an empty transcription, and its result.
        empty: tuple[EngineConfig, SpeechResult] | None = None
        try:
            for engine in chain.candidates():
                try:
                    result = await self._async_try_engine(engine, metadata, audio)
                except EngineFailed as err:
                    if isinstance(audio.blame(err), SourceFailed):
                        # The audio broke off: no engine can do better.
                        break
                    chain.record_failure(engine, describe(err))
                    continue
                if engine.pass_on_empty and not (result.text or "").strip():
                    _LOGGER.debug(
                        "%s: %s heard nothing it knows, trying the next engine",
                        chain.name,
                        engine.entity_id,
                    )
                    chain.record_working(engine)
                    empty = empty or (engine, result)
                    continue
                chain.record_success(engine)
                return result
        finally:
            audio.cancel()
        if empty is not None:
            engine, result = empty
            chain.record_success(engine)
            return result
        return SpeechResult(None, SpeechResultState.ERROR)

    async def _async_try_engine(
        self, engine: EngineConfig, metadata: SpeechMetadata, audio: ReplayBuffer[bytes]
    ) -> SpeechResult:
        entity = self._engine(engine.entity_id)
        if entity is None or not entity.available:
            raise EngineFailed("entity is not available")

        metadata = replace(
            metadata, language=self._language(engine, entity, metadata.language)
        )
        if not entity.check_metadata(metadata):
            raise EngineFailed(f"audio not supported: {metadata}")

        try:
            result: SpeechResult = await run_with_idle_timeout(
                self.hass,
                entity.internal_async_process_audio_stream(metadata, audio.reader()),
                audio,
                engine.timeout,
            )
        except EngineFailed:
            raise
        except Exception as err:
            raise EngineFailed(describe(err)) from err

        if result.result != SpeechResultState.SUCCESS:
            raise EngineFailed("engine returned an error")
        return result

    @staticmethod
    def _language(
        engine: EngineConfig, entity: SpeechToTextEntity, requested: str
    ) -> str:
        """Return the language to ask the engine for."""
        supported = entity.supported_languages
        for wanted in (engine.language, requested):
            if wanted is None:
                continue
            if wanted in supported:
                return wanted
            if matches := language_util.matches(wanted, supported):
                return matches[0]
        return requested
