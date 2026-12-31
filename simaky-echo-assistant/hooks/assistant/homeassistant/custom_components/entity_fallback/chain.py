"""Ordered failover chain with a circuit breaker, shared by every kind."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncGenerator, AsyncIterable, Callable
from dataclasses import dataclass, field
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_call_later
from homeassistant.loader import IntegrationNotLoaded, async_get_loaded_integration
from homeassistant.util import dt as dt_util

from .const import (
    CONF_COOLDOWN,
    CONF_ENGINES,
    CONF_KIND,
    CONF_LANGUAGE,
    CONF_OPTIONS,
    CONF_OVERRIDES,
    CONF_PASS_ON_EMPTY,
    CONF_TIMEOUT,
    DEFAULT_COOLDOWN,
    KINDS,
)

_LOGGER = logging.getLogger(__name__)

# Changed for Echo Assistant, not in Entity Fallback 0.5.0: while this switch is on,
# engines of cloud integrations are not asked at all.
LOCAL_ONLY = "input_boolean.echo_local_only"


class EngineFailed(Exception):
    """An engine could not serve the request; the next one should be tried."""


class SourceFailed(Exception):
    """The request's own input broke, so no engine can serve it.

    Raised in place of EngineFailed so the engine that happened to be reading
    is not blamed and the others are not tried with the same broken input.
    """


@dataclass
class EngineConfig:
    """One engine of a chain."""

    entity_id: str
    timeout: float
    language: str | None = None
    options: dict[str, Any] = field(default_factory=dict)
    pass_on_empty: bool = False
    """Speech-to-text: an empty transcription goes on to the next engine."""


class Chain:
    """Engines in order of preference, and what happened to each of them.

    A failed engine is skipped for `cooldown` seconds, so a hung primary costs
    one timeout and not one per request. It is still tried as a last resort
    when every healthy engine has failed too.
    """

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Read the chain from a config entry."""
        self.hass = hass
        self.kind: str = entry.data[CONF_KIND]
        self.name = entry.title
        conf = {**entry.data, **entry.options}
        default_timeout = float(conf.get(CONF_TIMEOUT, KINDS[self.kind].timeout))
        overrides: dict[str, dict[str, Any]] = conf.get(CONF_OVERRIDES) or {}
        self.engines = [
            EngineConfig(
                entity_id=entity_id,
                timeout=float(
                    overrides.get(entity_id, {}).get(CONF_TIMEOUT, default_timeout)
                ),
                language=overrides.get(entity_id, {}).get(CONF_LANGUAGE),
                options=dict(overrides.get(entity_id, {}).get(CONF_OPTIONS) or {}),
                pass_on_empty=bool(
                    overrides.get(entity_id, {}).get(CONF_PASS_ON_EMPTY, False)
                ),
            )
            for entity_id in conf.get(CONF_ENGINES, [])
        ]
        self.cooldown = float(conf.get(CONF_COOLDOWN, DEFAULT_COOLDOWN))

        self.served_by: str | None = None
        self.served_at: str | None = None
        self.fallback_count = 0
        # entity_id -> {"error", "at"} of the engine's last attempt, if it failed.
        self.failures: dict[str, dict[str, str]] = {}
        self._skip_until: dict[str, float] = {}
        # entity_id -> timer that tells the listeners when its skip ends.
        self._skip_timers: dict[str, CALLBACK_TYPE] = {}
        self._listeners: list[Callable[[], None]] = []

    @property
    def primary(self) -> str | None:
        """Return the preferred engine."""
        return self.engines[0].entity_id if self.engines else None

    @property
    def problem(self) -> bool:
        """Return True while the primary's most recent attempt has failed."""
        return self.primary in self.failures

    def is_primary(self, engine: EngineConfig) -> bool:
        """Return True if the engine is the preferred one."""
        return engine.entity_id == self.primary

    def is_skipped(self, entity_id: str) -> bool:
        """Return True while the engine's circuit breaker is open."""
        return self._skip_until.get(entity_id, 0) > self.hass.loop.time()

    def candidates(self) -> list[EngineConfig]:
        """Return the engines to try: healthy ones first, skipped ones last."""
        engines = self.engines
        if self.hass.states.is_state(LOCAL_ONLY, "on"):
            engines = [e for e in engines if not self._is_cloud(e.entity_id)]
        healthy = [e for e in engines if not self.is_skipped(e.entity_id)]
        skipped = [e for e in engines if self.is_skipped(e.entity_id)]
        return healthy + skipped

    def _is_cloud(self, entity_id: str) -> bool:
        """Return True if the engine sends requests to the internet."""
        entry = er.async_get(self.hass).async_get(entity_id)
        if entry is None:
            return False
        try:
            integration = async_get_loaded_integration(self.hass, entry.platform)
        except IntegrationNotLoaded:
            return False
        return (integration.iot_class or "").startswith("cloud")

    @callback
    def record_failure(self, engine: EngineConfig, error: str) -> None:
        """Open the engine's breaker and remember why."""
        # A warning for the first failure of an outage; the retries after each
        # cooldown would only repeat it.
        _LOGGER.log(
            logging.DEBUG if engine.entity_id in self.failures else logging.WARNING,
            "%s (%s): %s failed, skipping it for %.0f s: %s",
            self.name,
            self.kind,
            engine.entity_id,
            self.cooldown,
            error,
        )
        self._skip_until[engine.entity_id] = self.hass.loop.time() + self.cooldown
        self._async_watch_skip(engine.entity_id)
        self.failures[engine.entity_id] = {
            "error": error,
            "at": dt_util.utcnow().isoformat(),
        }
        self._notify()

    @callback
    def record_working(self, engine: EngineConfig) -> None:
        """Close the engine's breaker: it answered, whoever serves the request."""
        self._skip_until.pop(engine.entity_id, None)
        self._async_cancel_skip_timer(engine.entity_id)
        if self.failures.pop(engine.entity_id, None):
            _LOGGER.info(
                "%s (%s): %s is working again", self.name, self.kind, engine.entity_id
            )
            self._notify()

    @callback
    def record_success(self, engine: EngineConfig) -> None:
        """Close the engine's breaker and note that it served the request."""
        self.record_working(engine)
        self.served_by = engine.entity_id
        self.served_at = dt_util.utcnow().isoformat()
        if not self.is_primary(engine):
            self.fallback_count += 1
        self._notify()

    def _async_watch_skip(self, entity_id: str) -> None:
        """Tell the listeners when the engine stops being skipped.

        Nothing else happens at that moment, so without this the sensors would
        keep showing the engine as skipped until the next request.
        """
        self._async_cancel_skip_timer(entity_id)

        @callback
        def skip_ended(_now: Any) -> None:
            self._skip_timers.pop(entity_id, None)
            self._notify()

        # A little late, so the skip is over by the clock is_skipped reads.
        self._skip_timers[entity_id] = async_call_later(
            self.hass, self.cooldown + 0.05, skip_ended
        )

    def _async_cancel_skip_timer(self, entity_id: str) -> None:
        if cancel := self._skip_timers.pop(entity_id, None):
            cancel()

    @callback
    def async_close(self) -> None:
        """Cancel the timers of an unloaded chain."""
        for entity_id in list(self._skip_timers):
            self._async_cancel_skip_timer(entity_id)

    @callback
    def async_add_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        """Call listener whenever the chain's status changes."""
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    def _notify(self) -> None:
        for listener in list(self._listeners):
            listener()


class ReplayBuffer[T]:
    """Reads a one-shot stream once and lets any number of readers replay it.

    A reader gets everything received so far and then follows the live stream,
    which is what lets a second engine take over from a failed one.
    """

    def __init__(self, hass: HomeAssistant, source: AsyncIterable[T]) -> None:
        """Start reading the source."""
        self.chunks: list[T] = []
        self.done = False
        self.error: Exception | None = None
        self._loop = hass.loop
        # Time of the last chunk or of the end of the stream; None before either.
        self.last_activity: float | None = None
        self._changed = asyncio.Event()
        self._task = hass.async_create_background_task(
            self._pump(source), "entity_fallback_replay_buffer"
        )

    async def _pump(self, source: AsyncIterable[T]) -> None:
        try:
            async for chunk in source:
                self.chunks.append(chunk)
                self._wake()
        except Exception as err:  # noqa: BLE001 - handed to the readers
            self.error = err
        finally:
            self.done = True
            self._wake()

    def _wake(self) -> None:
        self.last_activity = self._loop.time()
        changed, self._changed = self._changed, asyncio.Event()
        changed.set()

    async def reader(self) -> AsyncGenerator[T]:
        """Yield the stream from its start."""
        index = 0
        while True:
            while index < len(self.chunks):
                yield self.chunks[index]
                index += 1
            if self.done:
                if self.error is not None:
                    raise self.error
                return
            await self._changed.wait()

    async def wait_changed(self) -> None:
        """Wait for the next chunk or the end of the stream."""
        await self._changed.wait()

    async def wait_done(self) -> list[T]:
        """Wait for the end of the stream and return all of it."""
        while not self.done:
            await self._changed.wait()
        if self.error is not None:
            raise self.error
        return self.chunks

    def blame(self, err: EngineFailed) -> EngineFailed | SourceFailed:
        """Return err, or SourceFailed if it was the input that failed."""
        if self.error is not None:
            failure = SourceFailed(describe(self.error))
            failure.__cause__ = self.error
            return failure
        return err

    def cancel(self) -> None:
        """Stop reading the source."""
        self._task.cancel()


async def run_with_idle_timeout[R](
    hass: HomeAssistant,
    coro: Any,
    buffer: ReplayBuffer[Any],
    timeout: float,  # noqa: ASYNC109 - an idle timeout, not a total one
) -> R:
    """Run coro; fail it once `timeout` seconds pass with no new input.

    The clock starts with the first chunk the buffer receives and restarts
    with every later one, so a slow source (an LLM still thinking or writing,
    a person still talking) is never held against the engine. It never starts
    before this engine does: input that was complete before it was tried
    leaves it the whole timeout, however long earlier engines took to fail.
    """
    started = hass.loop.time()
    task = hass.async_create_task(coro, "entity_fallback_engine", eager_start=True)
    try:
        while not task.done():
            if buffer.last_activity is None:
                waiter = asyncio.ensure_future(buffer.wait_changed())
                try:
                    await asyncio.wait(
                        {task, waiter}, return_when=asyncio.FIRST_COMPLETED
                    )
                finally:
                    waiter.cancel()
                continue
            last = max(buffer.last_activity, started)
            remaining = last + timeout - hass.loop.time()
            if remaining <= 0:
                raise EngineFailed(f"no result within {timeout:g} s")
            await asyncio.wait({task}, timeout=remaining)
        result: R = task.result()
        return result
    finally:
        if not task.done():
            task.cancel()


def describe(err: BaseException) -> str:
    """Return a short description of an error."""
    return str(err) or type(err).__name__
