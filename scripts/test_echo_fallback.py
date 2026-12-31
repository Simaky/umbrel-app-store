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
                 "helpers.entity_platform", "helpers.event", "helpers.restore_state", "loader", "util"):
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


def ask(module, *steps: str, spare_fails=False, spare_empty=0):
    """Asks a chain whose first agent does the steps and then fails, or answers if the last step is "done".

    Returns the answer or the error, what the spare was asked, and the text the user heard.
    """
    spoken = []
    log, heard = Log([User("q")], lambda _, delta: spoken.append(delta.get("content") or "")), []

    async def first(request):
        for step in steps:
            if step == "tool":
                log.content.append(Assistant(tool_calls=[NS(id="1")]))
                log.delta_listener(log, {"tool_calls": [1]})
            elif step == "result":
                log.content.append(ToolResult("1"))
                log.delta_listener(log, {"role": "tool_result"})
            elif step == "empty":
                log.content.append(Assistant(""))
                return NS(response=NS(response_type="ok", error_code=None))
            elif step == "done":
                return NS(response=NS(response_type="ok", error_code=None))
            else:
                log.delta_listener(log, {"content": step})
        raise RuntimeError("503")

    async def spare(request):
        heard.append(request.text)
        if len(heard) <= spare_empty:
            log.content += [Assistant(tool_calls=[NS(id="2")]), ToolResult("2"), Assistant("")]
            return NS(response=NS(response_type="ok", error_code=None))
        log.delta_listener(log, {"content": "spare"})
        if spare_fails:
            raise RuntimeError("no model")
        return NS(response=NS(response_type="ok", error_code=None))

    agents = {
        name: NS(available=True, supported_languages="*", async_set_context=lambda _: None, internal_async_process=run)
        for name, run in (("first", first), ("spare", spare))
    }
    engines = [NS(entity_id=n, timeout=5, language=None) for n in agents]
    chain = NS(candidates=lambda: list(engines), engines=engines,
               record_failure=lambda *_: None, record_success=lambda *_: None)

    async def run():
        entity = object.__new__(module.FallbackConversation)
        entity._chain, entity._engine, entity.entity_id = chain, agents.get, "conversation.test"
        entity.hass = NS(async_create_task=lambda coro, *_, **__: asyncio.ensure_future(coro))
        try:
            await entity._async_handle_message(Input("q"), log)
        except RuntimeError as err:
            return str(err), heard, "".join(spoken)
        return "answered", heard, "".join(spoken)

    return asyncio.run(run())


def test_local_only() -> None:
    """With the switch on, only engines of local integrations are asked."""
    chain_module = sys.modules["entity_fallback.chain"]
    platforms = {"conversation.gemini": "google", "conversation.gemma": "ollama"}
    chain_module.er.async_get = lambda _: NS(async_get=lambda entity_id: NS(platform=platforms[entity_id]))
    chain_module.async_get_loaded_integration = lambda _, platform: NS(iot_class={"google": "cloud_polling", "ollama": "local_polling"}[platform])
    chain = object.__new__(chain_module.Chain)
    chain.engines, chain._skip_until = [NS(entity_id=e) for e in platforms], {}
    for switch, expected in (("off", list(platforms)), ("on", ["conversation.gemma"])):
        chain.hass = NS(states=NS(is_state=lambda _, state: state == switch), loop=NS(time=lambda: 1))
        assert [e.entity_id for e in chain.candidates()] == expected


if __name__ == "__main__":
    module = load()
    test_local_only()
    sorry, resume = module._SORRY, module._RESUME
    assert ask(module) == ("answered", ["q"], "spare"), "nothing done: the spare gets the question"
    assert ask(module, "Завтра", " буде") == ("answered", ["q"], "spare"), "a broken answer is not heard"
    assert ask(module, "tool", "result") == ("answered", [resume], "spare"), "tools done: the spare only answers"
    assert ask(module, "tool", "result", "Завтра") == ("answered", [resume], "spare")
    assert ask(module, "Гляну. ", "tool", "result", "Завтра") == ("answered", [resume], "Гляну. spare")
    assert ask(module, "tool") == (sorry, [], ""), "a tool without a result may still have acted"
    assert ask(module, "Завтра", spare_fails=True) == (sorry, ["q"], "spare"), "no English error is spoken"
    assert ask(module, "Завтра", " буде", "done") == ("answered", [], "Завтра буде"), "a whole answer is heard"
    assert ask(module, "tool", "result", "empty") == ("answered", [resume], "spare"), "silence is not an answer"
    assert ask(module, spare_empty=1) == ("answered", ["q", resume], "spare"), "a silent last one is asked again"
    assert ask(module, spare_empty=2) == (sorry, ["q", resume], ""), "but only once"
    print("ok")
