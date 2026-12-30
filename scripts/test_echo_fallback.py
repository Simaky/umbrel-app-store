#!/usr/bin/env python3
"""The spare agent takes over, and never repeats what the first one has done. Needs no Home Assistant."""
import asyncio
import importlib.util
import sys
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType, SimpleNamespace as NS
from unittest.mock import MagicMock

SOURCE = Path(__file__).parent.parent / "simaky-echo-assistant/hooks/assistant/homeassistant/custom_components/entity_fallback"


@dataclass
class User:
    content: str


@dataclass
class Assistant:
    content: str | None = None
    tool_calls: list | None = None


@dataclass
class ToolResult:
    tool_call_id: str


@dataclass
class Input:
    text: str
    agent_id: str = ""
    conversation_id: str = "c"
    language: str = "uk"
    context: object = None


@dataclass
class Log:
    content: list = field(default_factory=list)
    delta_listener: object = None
    conversation_id: str = "c"


def load():
    for name in ("components", "components.conversation.const", "config_entries", "core", "exceptions", "helpers",
                 "helpers.entity_platform", "helpers.event", "helpers.restore_state", "util"):
        sys.modules[f"homeassistant.{name}"] = MagicMock()
    sys.modules["homeassistant"] = MagicMock()
    sys.modules["homeassistant.exceptions"].HomeAssistantError = RuntimeError
    sys.modules["homeassistant.helpers.restore_state"].ExtraStoredData = object
    sys.modules["homeassistant.components.conversation"] = NS(
        AssistantContent=Assistant, ToolResultContent=ToolResult, ChatLog=Log, ConversationEntity=object,
        ConversationEntityFeature=int, ConversationInput=Input, ConversationResult=object)
    package = sys.modules["entity_fallback"] = ModuleType("entity_fallback")
    package.__path__ = [str(SOURCE)]
    spec = importlib.util.spec_from_file_location("entity_fallback.conversation", SOURCE / "conversation.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def ask(module, *steps: str):
    """Returns the answer, or the error, of a chain whose first agent does the steps and then fails."""
    log, heard = Log([User("q")]), []

    async def first(request):
        for step in steps:
            if step == "tool":
                log.content.append(Assistant(tool_calls=[NS(id="1")]))
                log.delta_listener(log, {"tool_calls": [1]})
            elif step == "result":
                log.content.append(ToolResult("1"))
                log.delta_listener(log, {"role": "tool_result"})
            else:
                log.delta_listener(log, {"content": step})
        raise RuntimeError("503")

    async def spare(request):
        heard.append(request.text)
        return NS(response=NS(response_type="ok", error_code=None))

    agents = {
        name: NS(available=True, supported_languages="*", async_set_context=lambda _: None, internal_async_process=run)
        for name, run in (("first", first), ("spare", spare))
    }
    chain = NS(candidates=lambda: [NS(entity_id=n, timeout=5, language=None) for n in agents],
               record_failure=lambda *_: None, record_success=lambda *_: None)

    async def run():
        entity = object.__new__(module.FallbackConversation)
        entity._chain, entity._engine = chain, agents.get
        entity.hass = NS(async_create_task=lambda coro, *_, **__: asyncio.ensure_future(coro))
        try:
            await entity._async_handle_message(Input("q"), log)
        except RuntimeError as err:
            return str(err), heard
        return "answered", heard

    return asyncio.run(run())


if __name__ == "__main__":
    module = load()
    assert ask(module) == ("answered", ["q"]), "nothing done: the spare gets the question"
    assert ask(module, "tool", "result") == ("answered", [module._RESUME]), "tools done: the spare only answers"
    assert ask(module, "Зараз гляну", "tool", "result") == ("answered", [module._RESUME])
    assert ask(module, "tool") == ("503", []), "a tool without a result may still have acted"
    assert ask(module, "tool", "result", "Завтра") == ("503", []), "an answer has begun"
    assert ask(module, "Завтра") == ("503", [])
    print("ok")
