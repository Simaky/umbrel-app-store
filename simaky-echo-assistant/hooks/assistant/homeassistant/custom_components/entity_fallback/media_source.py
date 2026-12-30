"""Media source that resolves a speak action's per-speaker URL.

A speaker is handed `media-source://entity_fallback/<token>`, the way
`tts.speak` hands it a text-to-speech media source, so every media player
integration treats it as it treats speech.
"""

from __future__ import annotations

from homeassistant.components.media_source import (
    BrowseMediaSource,
    MediaSource,
    MediaSourceItem,
    PlayMedia,
    Unresolvable,
)
from homeassistant.core import HomeAssistant

from .const import DOMAIN
from .speak import SPEECH_URL, async_get_delivery


async def async_get_media_source(hass: HomeAssistant) -> SpeechMediaSource:
    """Set up the media source."""
    return SpeechMediaSource(hass)


class SpeechMediaSource(MediaSource):
    """Announcements being delivered by the speak action."""

    name = "Entity Fallback"

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialize the source."""
        super().__init__(DOMAIN)
        self.hass = hass

    async def async_resolve_media(self, item: MediaSourceItem) -> PlayMedia:
        """Return the URL of an announcement."""
        delivery = async_get_delivery(self.hass, item.identifier)
        if delivery is None:
            raise Unresolvable("This announcement is no longer available")
        return PlayMedia(
            SPEECH_URL.format(token=item.identifier), delivery.stream.content_type
        )

    async def async_browse_media(self, item: MediaSourceItem) -> BrowseMediaSource:
        """Nothing to browse: announcements exist only while they are delivered."""
        raise Unresolvable("Announcements cannot be browsed")
