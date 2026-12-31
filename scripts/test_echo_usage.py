#!/usr/bin/env python3
"""Requests and tokens are counted, and the answers pass through unchanged. Needs no Home Assistant."""
import asyncio
import importlib.util
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace as NS

SOURCE = Path(__file__).parent.parent / "simaky-echo-assistant/hooks/assistant/homeassistant/custom_components/echo_usage/counter.py"
spec = importlib.util.spec_from_file_location("counter", SOURCE)
usage = importlib.util.module_from_spec(spec)
spec.loader.exec_module(usage)

clock = NS(now=datetime(2026, 12, 31, 23, 50, tzinfo=timezone.utc))


def new_counter():
    return usage.Counter(lambda: clock.now)


def tokens(read, written, thoughts=None):
    return NS(usage_metadata=NS(prompt_token_count=read, candidates_token_count=written, thoughts_token_count=thoughts))


async def stream_of(parts, error=None):
    for part in parts:
        yield part
    if error:
        raise error


class Refused(Exception):
    details = {"error": {"code": 429, "details": [
        {"@type": "type.googleapis.com/google.rpc.Help"},
        {"@type": "type.googleapis.com/google.rpc.QuotaFailure", "violations": [
            {"quotaId": "GenerateRequestsPerMinutePerProjectPerModel-FreeTier", "quotaValue": "15"},
            {"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier", "quotaValue": "500"}]}]}}


async def test_gemini() -> None:
    answers = [stream_of([tokens(100, 5), tokens(100, 20, 7), NS(usage_metadata=None)]), stream_of([tokens(50, 1)], RuntimeError("503")), Refused()]

    async def generate_content(*, model, contents):
        return tokens(30, 4)

    async def generate_content_stream(*, model, contents):
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    models = NS(generate_content=generate_content, generate_content_stream=generate_content_stream)
    counter = new_counter()
    usage.watch_gemini(NS(aio=NS(models=models)), counter)

    chunks = [chunk async for chunk in await models.generate_content_stream(model="chat", contents="?")]
    assert len(chunks) == 3
    assert counter.data["models"]["chat"] == {"requests": 1, "failed": 0, "input_tokens": 100, "output_tokens": 27}
    assert (await models.generate_content(model="speech", contents="?")).usage_metadata.prompt_token_count == 30
    assert counter.total("requests") == 2 and counter.total("input_tokens") == 130

    try:
        [chunk async for chunk in await models.generate_content_stream(model="chat", contents="?")]
        raise AssertionError("the error was swallowed")
    except RuntimeError:
        pass
    try:
        await models.generate_content_stream(model="chat", contents="?")
        raise AssertionError("the refusal was swallowed")
    except Refused:
        pass
    assert counter.data["models"]["chat"]["failed"] == 2
    assert counter.data["limits"] == {"chat": 500}
    assert counter.data["last"]["model"] == "speech" and counter.data["last"]["error"].startswith("Refused")


async def test_ollama() -> None:
    done = {"done": True, "prompt_eval_count": 400, "eval_count": 30, "eval_duration": 2_000_000_000, "total_duration": 3_000_000_000}

    async def chat(**kwargs):
        return stream_of([{"message": "a"}, done]) if kwargs.get("stream") else done

    client = NS(chat=chat)
    counter = new_counter()
    usage.watch_ollama(client, counter)
    assert len([part async for part in await client.chat(model="gemma", stream=True)]) == 2
    assert await client.chat(model="gemma") is done
    assert counter.data["models"]["gemma"] == {"requests": 2, "failed": 0, "input_tokens": 800, "output_tokens": 60}
    assert counter.data["last"]["tokens_per_second"] == 15 and counter.data["last"]["seconds"] == 3


def test_new_day() -> None:
    counter = new_counter()
    counter.add("chat", 1, 1)
    counter.data["limits"]["chat"] = 500
    assert not counter.new_day()
    assert counter.resets_at == datetime(2027, 1, 1, tzinfo=timezone.utc)
    saved = dict(counter.data)
    clock.now += timedelta(minutes=20)
    later = new_counter()
    later.restore(saved)
    assert later.total("requests") == 0 and later.data["limits"] == {"chat": 500}


asyncio.run(test_gemini())
asyncio.run(test_ollama())
test_new_day()
print("ok")
