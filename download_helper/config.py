"""Configuration definitions for DownloadHelper."""

from __future__ import annotations

from typing import TYPE_CHECKING

from music_assistant_models.config_entries import (
    ConfigEntry,
    ConfigEntryType,
    ConfigValueOption,
)

if TYPE_CHECKING:
    from music_assistant.mass import MusicAssistant
    from music_assistant_models.config_entries import ConfigValueType

CONF_REQUEST_PLAYLIST = "request_playlist"
CONF_TARGET_FORMAT = "target_format"
CONF_LINK_TTL_MINUTES = "link_ttl_minutes"
CONF_REMOVE_AFTER_PREPARE = "remove_after_prepare"


async def get_config_entries(
    mass: MusicAssistant,
    instance_id: str | None = None,
    action: str | None = None,
    values: dict[str, ConfigValueType] | None = None,
) -> tuple[ConfigEntry, ...]:
    """Return Config entries to setup this provider."""
    return (
        ConfigEntry(
            key=CONF_REQUEST_PLAYLIST,
            type=ConfigEntryType.STRING,
            label="Download Request Playlist Name",
            default_value="Download Request",
            description=(
                "Name of the playlist to monitor. "
                "Add any track here and DownloadHelper will prepare a browser download link for it."
            ),
            required=True,
        ),
        ConfigEntry(
            key=CONF_TARGET_FORMAT,
            type=ConfigEntryType.STRING,
            label="Output Audio Format",
            default_value="mp3",
            options=[
                ConfigValueOption("MP3 (smaller)", "mp3"),
                ConfigValueOption("FLAC (lossless)", "flac"),
            ],
            required=True,
        ),
        ConfigEntry(
            key=CONF_LINK_TTL_MINUTES,
            type=ConfigEntryType.INTEGER,
            label="Download Link Lifetime (minutes)",
            default_value=60,
            description="How long the generated download link stays alive before being deleted.",
            required=True,
        ),
        ConfigEntry(
            key=CONF_REMOVE_AFTER_PREPARE,
            type=ConfigEntryType.BOOLEAN,
            label="Remove from Playlist After Preparing",
            default_value=True,
            description="Remove tracks from the Download Request playlist once the download link is ready.",
            required=True,
        ),
    )
