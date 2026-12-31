"""Conversation agent that fails over between other conversation entities."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import replace
from typing import Any, Literal

from homeassistant.components.conversation import (
    AssistantContent,
    ChatLog,
    ConversationEntity,
    ConversationEntityFeature,
    ConversationInput,
    ConversationResult,
    ToolResultContent,
)
from homeassistant.components.conversation.const import DATA_COMPONENT
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import intent
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import ExtraStoredData
from homeassistant.util import language as language_util

from .chain import Chain, EngineConfig, describe

_LOGGER = logging.getLogger(__name__)

# How long a timed-out agent gets to stop before the next one is started.
_CANCEL_GRACE = 1.0

# Changed for Echo Assistant, not in Entity Fallback 0.5.0: what the next agent is
# told when the one before it failed after its tools had finished.
_RESUME = (
    "The tools for my previous request have already run, their results are above. "
    "Do not call the same tools again. Answer my previous request from these results."
)

# Also changed: this is spoken instead of the agent's own error, which is in English.
_SORRY = "Вибач, не вдалося завершити відповідь."


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the conversation entity of a chain."""
    async_add_entities([FallbackConversation(entry)])


class _PrimaryFacts(ExtraStoredData):
    """What the primary offers, kept for when its entity does not exist."""

    def __init__(self, data: dict[str, Any]) -> None:
        """Wrap the facts."""
        self.data = data

    def as_dict(self) -> dict[str, Any]:
        """Return the facts."""
        return self.data


class _Failed(Exception):
    """An agent did not answer.

    `safe` says whether it failed before doing anything: only then may the
    next agent be given the same request. `resume` says that its tools finished
    and only the answer is missing, which the next agent can give from their
    results. `empty` says that it answered without a word.
    """

    def __init__(
        self, reason: str, safe: bool, *, resume: bool = False, empty: bool = False
    ) -> None:
        """Describe the failure."""
        super().__init__(reason)
        self.safe = safe
        self.resume = resume
        self.empty = empty


class FallbackConversation(ConversationEntity):
    """Answers with the first agent of the chain that can.

    An agent is replaced by the next one while it has done nothing: no tool
    called and no text passed on. If its tools have finished but it has not begun
    to answer, the next one answers from their results. Otherwise a second agent
    would repeat an action or talk over the first, so the user hears an apology.

    An agent's text is held back until its message is complete, so an answer
    that breaks off is never heard and the next agent can give a whole one.
    The last agent has no next one, so its text is passed on at once.

    Languages, streaming and features are those of the primary, remembered
    across restarts like the other kinds.
    """

    def __init__(self, entry: ConfigEntry) -> None:
        """Initialize the entity."""
        self._chain: Chain = entry.runtime_data
        self._attr_name = entry.title
        self._attr_unique_id = entry.entry_id
        self._facts: dict[str, Any] | None = None

    async def async_added_to_hass(self) -> None:
        """Restore what the primary offered before the restart."""
        await super().async_added_to_hass()
        if (
            self._facts is None
            and (last := await self.async_get_last_extra_data())
            and last.as_dict().get("primary") == self._chain.primary
        ):
            self._facts = last.as_dict()

    @property
    def extra_restore_state_data(self) -> ExtraStoredData | None:
        """Save what the primary offers."""
        facts = self._primary_facts()
        return _PrimaryFacts(facts) if facts else None

    def _engine(self, entity_id: str | None) -> ConversationEntity | None:
        if entity_id is None:
            return None
        return self.hass.data[DATA_COMPONENT].get_entity(entity_id)

    @staticmethod
    def _facts_of(entity: ConversationEntity) -> dict[str, Any]:
        languages = entity.supported_languages
        return {
            "languages": languages if languages == "*" else list(languages),
            "streaming": entity.supports_streaming,
            "features": int(entity.supported_features or 0),
        }

    def _primary_facts(self) -> dict[str, Any] | None:
        """Return what the primary offers, live or remembered.

        While the primary has never been seen, the next agent that exists
        stands in for it.
        """
        if primary := self._engine(self._chain.primary):
            self._facts = {"primary": primary.entity_id, **self._facts_of(primary)}
        if self._facts is not None:
            return self._facts
        for engine in self._chain.engines:
            if entity := self._engine(engine.entity_id):
                return self._facts_of(entity)
        return None

    @property
    def supported_languages(self) -> list[str] | Literal["*"]:
        """Return the primary agent's languages."""
        if facts := self._primary_facts():
            languages = facts["languages"]
            return "*" if languages == "*" else list(languages)
        return "*"

    @property
    def supports_streaming(self) -> bool:
        """Return whether the primary agent streams its answer.

        An agent that does not stream is fine behind one that does: its
        answer is then spoken once it is complete.
        """
        if facts := self._primary_facts():
            return bool(facts["streaming"])
        return False

    @property
    def supported_features(self) -> ConversationEntityFeature:
        """Return the primary agent's features."""
        if facts := self._primary_facts():
            return ConversationEntityFeature(facts["features"])
        return ConversationEntityFeature(0)

    async def async_prepare(self, language: str | None = None) -> None:
        """Let every agent prepare."""
        for engine in self._chain.engines:
            if entity := self._engine(engine.entity_id):
                await entity.async_prepare(language)

    async def _async_handle_message(
        self, user_input: ConversationInput, chat_log: ChatLog
    ) -> ConversationResult:
        """Return the answer of the first agent that gives one."""
        chain = self._chain
        errors: list[str] = []
        request = user_input
        engines = chain.candidates()
        for engine in engines:
            try:
                result = await self._async_try_engine(engine, request, chat_log)
            except _Failed as err:
                chain.record_failure(engine, describe(err))
                errors.append(f"{engine.entity_id}: {describe(err)}")
                if err.resume:
                    request = replace(user_input, text=_RESUME)
                elif not err.safe:
                    break
                # Changed for Echo Assistant: a small model at times says nothing
                # after a tool found nothing useful. The last one is asked once more.
                if err.empty and engine is engines[-1] and engines.count(engine) == 1:
                    engines.append(engine)
                continue
            chain.record_success(engine)
            return result

        # This sentence is spoken to the user. The reasons are in the log and
        # on the "served by" sensor.
        _LOGGER.error("No agent of %s answered: %s", self.entity_id, "; ".join(errors))
        raise HomeAssistantError(_SORRY)

    async def _async_try_engine(
        self, engine: EngineConfig, user_input: ConversationInput, chat_log: ChatLog
    ) -> ConversationResult:
        entity = self._engine(engine.entity_id)
        if entity is None or not entity.available:
            raise _Failed("entity is not available", safe=True)

        # The agent opens the conversation again and is handed this same
        # chat log, so what it does can be seen here as it happens.
        start = len(chat_log.content)
        alive = asyncio.Event()
        spoke = False
        answering = False
        outer = chat_log.delta_listener
        # Not the last one's: it is a slow local model, so waiting for its whole
        # answer would be a noticeable pause.
        hold = engine.entity_id != self._chain.engines[-1].entity_id
        held: list[dict[str, Any]] = []

        def listener(log: ChatLog, delta: dict[str, Any]) -> None:
            alive.set()
            held.append(delta)
            if (
                not hold
                or delta.get("tool_calls")
                or delta.get("role") == "tool_result"
            ):
                pass_on()

        def pass_on() -> None:
            nonlocal spoke, answering
            for delta in held:
                if delta.get("role") == "tool_result":
                    answering = False
                elif delta.get("content"):
                    answering = True
                if (
                    delta.get("content")
                    or delta.get("tool_calls")
                    or delta.get("role") == "tool_result"
                ):
                    spoke = True
                if outer is not None:
                    outer(chat_log, delta)
            held.clear()

        def untouched() -> bool:
            """Return True if the agent called no tool and passed on no text."""
            if spoke:
                return False
            for content in chat_log.content[start:]:
                if isinstance(content, ToolResultContent):
                    return False
                if isinstance(content, AssistantContent) and (
                    content.content or content.tool_calls
                ):
                    return False
            return True

        def tools_finished() -> bool:
            """Return True if every tool has a result and no answer has begun."""
            added = chat_log.content[start:]
            calls = {
                call.id
                for content in added
                if isinstance(content, AssistantContent)
                for call in content.tool_calls or ()
            }
            results = {
                content.tool_call_id
                for content in added
                if isinstance(content, ToolResultContent)
            }
            return (
                not answering
                and bool(calls)
                and calls <= results
                and isinstance(added[-1], ToolResultContent)
            )

        def failed(
            reason: str, *, stopped: bool = True, empty: bool = False
        ) -> _Failed:
            # An agent that is still running could yet call a tool.
            safe = stopped and untouched()
            if safe:
                # Leave no trace of the failed agent for the next one to read.
                del chat_log.content[start:]
            resume = stopped and not safe and tools_finished()
            return _Failed(reason, safe, resume=resume, empty=empty)

        entity.async_set_context(user_input.context)
        request = replace(
            user_input,
            agent_id=engine.entity_id,
            conversation_id=chat_log.conversation_id,
            language=self._language(engine, entity, user_input.language),
        )
        chat_log.delta_listener = listener
        task = self.hass.async_create_task(
            entity.internal_async_process(request),
            "entity_fallback_agent",
            eager_start=True,
        )
        waiter = asyncio.ensure_future(alive.wait())
        try:
            # The timeout is for the first sign of life. After that the agent
            # may take as long as its tools and its answer need.
            await asyncio.wait(
                {task, waiter},
                timeout=engine.timeout,
                return_when=asyncio.FIRST_COMPLETED,
            )
            if not task.done() and not alive.is_set():
                task.cancel()
                await asyncio.wait({task}, timeout=_CANCEL_GRACE)
                raise failed(
                    f"no sign of life within {engine.timeout:g} s",
                    stopped=task.done(),
                )
            try:
                result = await task
            except Exception as err:
                raise failed(describe(err)) from err
        finally:
            waiter.cancel()
            if not task.done():
                task.cancel()
            chat_log.delta_listener = outer

        response = result.response
        if (
            response.response_type is intent.IntentResponseType.ERROR
            and response.error_code is intent.IntentResponseErrorCode.UNKNOWN
        ):
            # How an agent reports that it could not work at all. Its other
            # errors (nothing matched, no such device) are answers.
            speech = response.speech.get("plain", {}).get("speech")
            raise failed(speech or "agent returned an error")
        added = chat_log.content[start:]
        if (
            added
            and isinstance(added[-1], AssistantContent)
            and not (added[-1].content or "").strip()
            and not added[-1].tool_calls
        ):
            del chat_log.content[-1]
            raise failed("empty answer", empty=True)
        pass_on()
        return result

    @staticmethod
    def _language(
        engine: EngineConfig, entity: ConversationEntity, requested: str
    ) -> str:
        """Return the language to ask the agent in."""
        supported = entity.supported_languages
        if supported == "*":
            return engine.language or requested
        for wanted in (engine.language, requested):
            if wanted is None:
                continue
            if wanted in supported:
                return wanted
            if matches := language_util.matches(wanted, supported):
                return matches[0]
        return requested
