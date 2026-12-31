"""Counts what one provider is asked in a day. Google has no API for that, and Home Assistant drops the numbers.

The two watch_* functions replace methods of the client that Home Assistant made, so every request passes through
them: conversation, speech recognition and AI tasks. They only look, and change neither requests nor answers.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any


class Counter:
    """Today's requests and tokens of one provider, by model."""

    def __init__(self, now: Callable[[], datetime], changed: Callable[[], None] = lambda: None) -> None:
        """`now` gives the time in the zone whose midnight starts a new day."""
        self._now = now
        self._changed = changed
        self.data: dict[str, Any] = {"day": self._today(), "models": {}, "limits": {}, "last": {}}

    def _today(self) -> str:
        return self._now().date().isoformat()

    def restore(self, data: dict[str, Any]) -> None:
        """Continue from what was saved before a restart."""
        self.data |= data
        self.new_day()

    def new_day(self) -> bool:
        """Start from zero if the day is over. The limits and the last answer stay."""
        if self.data["day"] == self._today():
            return False
        self.data |= {"day": self._today(), "models": {}}
        return True

    @property
    def resets_at(self) -> datetime:
        """Return the next midnight."""
        return (self._now() + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)

    def total(self, key: str) -> int:
        """Return the sum of all models."""
        return sum(model[key] for model in self.data["models"].values())

    def add(self, model: str, read: int | None, written: int | None, *, error: Exception | None = None, **last: Any) -> None:
        """Count one request. `last` describes its answer."""
        self.new_day()
        zero = {"requests": 0, "failed": 0, "input_tokens": 0, "output_tokens": 0}
        count = self.data["models"].setdefault(model, zero)
        count["requests"] += 1
        count["input_tokens"] += read or 0
        count["output_tokens"] += written or 0
        at = self._now().isoformat()
        if error is None:
            self.data["last"] |= {"model": model, "at": at, **last}
        else:
            count["failed"] += 1
            self.data["last"] |= {"error": f"{type(error).__name__}: {error}"[:200], "error_at": at}
            if limit := daily_limit(error):
                self.data["limits"][model] = limit
        self._changed()


def daily_limit(error: Exception) -> int | None:
    """Return the requests a day that Google allows. It names the number only when refusing a request."""
    body = getattr(error, "details", None)
    if not isinstance(body, dict):
        return None
    for detail in body.get("error", body).get("details", []):
        for violation in detail.get("violations", []):
            if "RequestsPerDay" in violation.get("quotaId", ""):
                return int(violation.get("quotaValue", 0)) or None
    return None


def watch_gemini(client: Any, counter: Counter) -> None:
    """Count the requests of a google.genai client."""
    # shortcut: models that only the Interactions API serves are not counted, wrap it too when one is used here
    models = client.aio.models
    answer, stream = models.generate_content, models.generate_content_stream

    def count(model: str, usage: Any, started: float, error: Exception | None) -> None:
        read = usage and usage.prompt_token_count
        written = usage and (usage.candidates_token_count or 0) + (usage.thoughts_token_count or 0)
        counter.add(model, read, written, error=error, seconds=round(time.monotonic() - started, 1))

    async def counted(*, model: str, **kwargs: Any) -> Any:
        started = time.monotonic()
        try:
            response = await answer(model=model, **kwargs)
        except Exception as err:
            count(model, None, started, err)
            raise
        count(model, response.usage_metadata, started, None)
        return response

    async def counted_stream(*, model: str, **kwargs: Any) -> Any:
        started = time.monotonic()
        try:
            chunks = await stream(model=model, **kwargs)
        except Exception as err:
            count(model, None, started, err)
            raise

        async def read() -> Any:
            usage = error = None
            try:
                async for chunk in chunks:
                    # Every chunk repeats the count so far
                    usage = chunk.usage_metadata or usage
                    yield chunk
            except Exception as err:
                error = err
                raise
            finally:
                count(model, usage, started, error)

        return read()

    models.generate_content, models.generate_content_stream = counted, counted_stream


def watch_ollama(client: Any, counter: Counter) -> None:
    """Count the requests of an ollama.AsyncClient."""
    chat = client.chat

    async def counted(*args: Any, **kwargs: Any) -> Any:
        model = kwargs.get("model") or (args[0] if args else "")
        try:
            answer = await chat(*args, **kwargs)
        except Exception as err:
            counter.add(model, 0, 0, error=err)
            raise
        if not kwargs.get("stream"):
            count(model, answer)
            return answer

        async def read() -> Any:
            try:
                async for part in answer:
                    if part.get("done"):
                        count(model, part)
                    yield part
            except Exception as err:
                counter.add(model, 0, 0, error=err)
                raise

        return read()

    def count(model: str, part: Any) -> None:
        # Durations are in nanoseconds
        written, spent = part.get("eval_count") or 0, part.get("eval_duration") or 0
        counter.add(
            model,
            part.get("prompt_eval_count"),
            written,
            seconds=round((part.get("total_duration") or 0) / 1e9, 1),
            tokens_per_second=round(written * 1e9 / spent, 1) if spent else None,
        )

    client.chat = counted
