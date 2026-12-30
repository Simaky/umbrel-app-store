"""The speak action: an announcement that says whether it was delivered.

`tts.speak` hands the speakers a URL and returns. Home Assistant makes the
speech in the background and only logs it when that fails, and nothing tells
the caller whether a speaker ever came for the audio.

This action waits for the first audio before it involves any speaker, so an
engine that produces nothing is an error here. It then gives every speaker a
URL of its own for that same audio, served by this integration, and waits
until each one has been sent the start of it.
"""

from __future__ import annotations

import asyncio
import logging
import secrets
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from http import HTTPStatus

import probatio
from aiohttp import web
from homeassistant.components import tts
from homeassistant.components.http import KEY_HASS, HomeAssistantView
from homeassistant.components.media_player import (
    ATTR_MEDIA_ANNOUNCE,
    ATTR_MEDIA_CONTENT_ID,
    ATTR_MEDIA_CONTENT_TYPE,
    ATTR_MEDIA_EXTRA,
    SERVICE_PLAY_MEDIA,
    MediaType,
)
from homeassistant.components.media_player import DOMAIN as MEDIA_PLAYER_DOMAIN
from homeassistant.components.media_source import generate_media_source_id
from homeassistant.components.tts.const import DATA_TTS_MANAGER
from homeassistant.const import ATTR_ENTITY_ID
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.util import dt as dt_util
from homeassistant.util.hass_dict import HassKey
from homeassistant.util.json import JsonValueType

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

SERVICE_SPEAK = "speak"

ATTR_MEDIA_PLAYER = "media_player_entity_id"
ATTR_MESSAGE = "message"
ATTR_LANGUAGE = "language"
ATTR_OPTIONS = "options"
ATTR_CACHE = "cache"
ATTR_REQUIRE = "require"
ATTR_FETCH_TIMEOUT = "fetch_timeout"
ATTR_PRE_ANNOUNCE = "pre_announce"
# The key Music Assistant reads from a play request's extra data. Without it,
# Music Assistant only plays its chime for addresses that look like Home
# Assistant's own speech URL, which the addresses given here do not.
EXTRA_USE_PRE_ANNOUNCE = "use_pre_announce"

REQUIRE_ALL = "all"
REQUIRE_ANY = "any"

DELIVERED = "delivered"
NOT_FETCHED = "not_fetched"
REJECTED = "rejected"

SPEECH_URL = "/api/entity_fallback/speech/{token}"

# Seconds the engine gets to produce its first audio. A chain gives up on its
# engines long before this; it is for an engine that is used directly and hangs.
FIRST_AUDIO_TIMEOUT = 60.0
DEFAULT_FETCH_TIMEOUT = 10.0
# Seconds a speaker's URL stays valid, for one that plays it late or again.
URL_LIFETIME = 300.0

SPEAK_SCHEMA = probatio.Schema(
    {
        probatio.Required(ATTR_ENTITY_ID): cv.entity_domain(tts.DOMAIN),
        probatio.Required(ATTR_MEDIA_PLAYER): probatio.All(
            cv.entity_ids, probatio.Length(min=1)
        ),
        probatio.Required(ATTR_MESSAGE): cv.string,
        probatio.Optional(ATTR_LANGUAGE): cv.string,
        probatio.Optional(ATTR_OPTIONS): dict,
        probatio.Optional(ATTR_CACHE, default=True): cv.boolean,
        probatio.Optional(ATTR_REQUIRE, default=REQUIRE_ALL): probatio.In(
            [REQUIRE_ALL, REQUIRE_ANY]
        ),
        probatio.Optional(
            ATTR_FETCH_TIMEOUT, default=DEFAULT_FETCH_TIMEOUT
        ): probatio.All(probatio.Coerce(float), probatio.Range(min=0.5, max=120)),
        probatio.Optional(ATTR_PRE_ANNOUNCE): cv.boolean,
    }
)


@dataclass
class Delivery:
    """The audio of one announcement, as offered to one speaker."""

    stream: tts.ResultStream
    player: str
    # The last part of the URL this speaker is given.
    token: str
    # When that URL stops working.
    expires: datetime
    # Set once the start of the audio has been sent to whoever asked for it.
    started: asyncio.Event = field(default_factory=asyncio.Event)
    requests: int = 0
    bytes_sent: int = 0
    complete: bool = False


DATA_DELIVERIES: HassKey[dict[str, Delivery]] = HassKey(f"{DOMAIN}_deliveries")


@callback
def async_setup_speak(hass: HomeAssistant) -> None:
    """Register the action and the URL its speakers fetch."""
    hass.data[DATA_DELIVERIES] = {}
    hass.http.register_view(SpeechView())

    async def speak(call: ServiceCall) -> ServiceResponse:
        return await _async_speak(hass, call)

    hass.services.async_register(
        DOMAIN,
        SERVICE_SPEAK,
        speak,
        schema=SPEAK_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )


def media_source_id(token: str) -> str:
    """Return the media source id a speaker is given for its URL."""
    return generate_media_source_id(DOMAIN, token)


async def _async_speak(hass: HomeAssistant, call: ServiceCall) -> ServiceResponse:
    engine: str = call.data[ATTR_ENTITY_ID]
    players: list[str] = list(dict.fromkeys(call.data[ATTR_MEDIA_PLAYER]))

    if DATA_TTS_MANAGER not in hass.data:
        raise ServiceValidationError("Text-to-speech is not set up")
    # Raises for an engine that does not exist and for a language or an
    # option it does not support.
    stream = hass.data[DATA_TTS_MANAGER].async_create_result_stream(
        engine,
        use_file_cache=call.data[ATTR_CACHE],
        language=call.data.get(ATTR_LANGUAGE),
        options=call.data.get(ATTR_OPTIONS),
    )
    stream.async_set_message(call.data[ATTR_MESSAGE])
    await _async_wait_for_audio(stream, engine)

    deliveries = {player: _async_offer(hass, stream, player) for player in players}
    rejected = await _async_play(hass, call, deliveries)
    await _async_wait_for_fetches(
        [d for d in deliveries.values() if d.player not in rejected],
        call.data[ATTR_FETCH_TIMEOUT],
    )

    outcome: dict[str, JsonValueType] = {}
    for player, delivery in deliveries.items():
        if player in rejected:
            outcome[player] = REJECTED
        elif delivery.started.is_set():
            outcome[player] = DELIVERED
        else:
            outcome[player] = NOT_FETCHED
    delivered: list[JsonValueType] = [
        p for p, state in outcome.items() if state == DELIVERED
    ]
    missing: list[JsonValueType] = [p for p in players if p not in delivered]

    enough = bool(delivered) if call.data[ATTR_REQUIRE] == REQUIRE_ANY else not missing
    if not enough:
        reasons = ", ".join(
            f"{player} ({rejected[player]})"
            if player in rejected
            else f"{player} (did not fetch the audio)"
            for player in players
            if player not in delivered
        )
        raise HomeAssistantError(f"The announcement was not delivered to: {reasons}")
    return {"players": outcome, "delivered": delivered, "missing": missing}


async def _async_wait_for_audio(stream: tts.ResultStream, engine: str) -> None:
    """Return once the engine has produced audio; raise if it does not."""
    audio = stream.async_stream_result()
    try:
        async with asyncio.timeout(FIRST_AUDIO_TIMEOUT):
            async for chunk in audio:
                if chunk:
                    return
    except TimeoutError as err:
        raise HomeAssistantError(
            f"{engine} produced no audio within {FIRST_AUDIO_TIMEOUT:g} s"
        ) from err
    except HomeAssistantError:
        raise
    except Exception as err:
        raise HomeAssistantError(f"{engine} produced no audio: {err}") from err
    finally:
        await audio.aclose()
    raise HomeAssistantError(f"{engine} produced no audio")


@callback
def _async_offer(
    hass: HomeAssistant, stream: tts.ResultStream, player: str
) -> Delivery:
    """Give the speaker a URL of its own for the audio, for a while."""
    deliveries = hass.data[DATA_DELIVERIES]
    now = dt_util.utcnow()
    for token in [t for t, d in deliveries.items() if d.expires <= now]:
        del deliveries[token]
    token = f"{secrets.token_urlsafe(16)}.{stream.extension}"
    delivery = deliveries[token] = Delivery(
        stream, player, token, now + timedelta(seconds=URL_LIFETIME)
    )
    return delivery


@callback
def async_get_delivery(hass: HomeAssistant, token: str) -> Delivery | None:
    """Return the delivery a URL stands for, while that URL is valid."""
    delivery = hass.data.get(DATA_DELIVERIES, {}).get(token)
    if delivery is None or delivery.expires <= dt_util.utcnow():
        return None
    return delivery


async def _async_play(
    hass: HomeAssistant,
    call: ServiceCall,
    deliveries: dict[str, Delivery],
) -> dict[str, str]:
    """Tell every speaker to play its URL. Return the ones that refused, and why."""
    request: dict[str, object] = {
        ATTR_MEDIA_CONTENT_TYPE: MediaType.MUSIC,
        ATTR_MEDIA_ANNOUNCE: True,
    }
    if ATTR_PRE_ANNOUNCE in call.data:
        request[ATTR_MEDIA_EXTRA] = {
            EXTRA_USE_PRE_ANNOUNCE: call.data[ATTR_PRE_ANNOUNCE]
        }

    async def play(player: str, token: str) -> None:
        await hass.services.async_call(
            MEDIA_PLAYER_DOMAIN,
            SERVICE_PLAY_MEDIA,
            {
                **request,
                ATTR_ENTITY_ID: player,
                ATTR_MEDIA_CONTENT_ID: media_source_id(token),
            },
            blocking=True,
            context=call.context,
        )

    results = await asyncio.gather(
        *(play(player, delivery.token) for player, delivery in deliveries.items()),
        return_exceptions=True,
    )
    rejected: dict[str, str] = {}
    for player, result in zip(deliveries, results, strict=True):
        if isinstance(result, asyncio.CancelledError):
            raise result
        if isinstance(result, BaseException):
            rejected[player] = str(result) or type(result).__name__
    return rejected


async def _async_wait_for_fetches(deliveries: list[Delivery], seconds: float) -> None:
    """Wait until every speaker was sent the start of the audio, or time is up."""
    waiting = [
        asyncio.ensure_future(delivery.started.wait())
        for delivery in deliveries
        if not delivery.started.is_set()
    ]
    if not waiting:
        return
    try:
        await asyncio.wait(waiting, timeout=seconds)
    finally:
        for task in waiting:
            task.cancel()


class SpeechView(HomeAssistantView):
    """Serves an announcement to one speaker and notes that it came for it.

    Like Home Assistant's own speech URL it needs no login: the address holds
    a random token and speakers cannot log in.
    """

    requires_auth = False
    url = SPEECH_URL
    name = "api:entity_fallback:speech"

    async def head(self, request: web.Request, token: str) -> web.StreamResponse:
        """Answer the probe some speakers send before they fetch."""
        delivery = async_get_delivery(request.app[KEY_HASS], token)
        if delivery is None:
            return web.Response(status=HTTPStatus.NOT_FOUND)
        return web.Response(content_type=delivery.stream.content_type)

    async def get(self, request: web.Request, token: str) -> web.StreamResponse:
        """Send the audio, from its start, as it is produced."""
        delivery = async_get_delivery(request.app[KEY_HASS], token)
        if delivery is None:
            return web.Response(status=HTTPStatus.NOT_FOUND)

        delivery.requests += 1
        response: web.StreamResponse | None = None
        try:
            async for data in delivery.stream.async_stream_result():
                if response is None:
                    response = web.StreamResponse()
                    response.content_type = delivery.stream.content_type
                    await response.prepare(request)
                await response.write(data)
                delivery.bytes_sent += len(data)
                delivery.started.set()
        except ConnectionError:
            # The speaker hung up; what it was sent still counts.
            return response or web.Response(status=HTTPStatus.BAD_GATEWAY)
        except Exception as err:  # noqa: BLE001 - the engine's error, already logged
            _LOGGER.debug("Speech for %s broke off: %s", delivery.player, err)

        if response is None:
            return web.Response(status=HTTPStatus.INTERNAL_SERVER_ERROR)
        await response.write_eof()
        delivery.complete = True
        return response
