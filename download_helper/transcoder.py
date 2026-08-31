"""Transcoding and storage management for DownloadHelper."""

from __future__ import annotations

import logging
import secrets
import time
import urllib.parse
from typing import TYPE_CHECKING

from music_assistant.helpers.ffmpeg import get_ffmpeg_stream
from music_assistant_models.enums import ContentType, MediaType
from music_assistant_models.errors import MediaNotFoundError
from music_assistant_models.media_items import AudioFormat

from .config import CONF_LINK_TTL_MINUTES, CONF_TARGET_FORMAT

if TYPE_CHECKING:
    from . import DownloadHelperPlugin

LOGGER = logging.getLogger(__name__)


def clean_filename(name: str) -> str:
    """Clean filename by replacing invalid characters."""
    for ch in '<>:"/\\|?*':
        name = name.replace(ch, "_")
    return name.strip()


async def prepare_track_download(
    plugin: DownloadHelperPlugin,
    track_id: str,
    source_provider: str,
    track_name: str,
    artist_name: str,
) -> str:
    """Transcode one track, store bytes in memory with TTL, and return download URL."""
    LOGGER.info("Preparing download for: %s - %s", artist_name, track_name)

    track = await plugin.mass.music.tracks.get(track_id, source_provider)
    if not track:
        raise MediaNotFoundError(f"Track {track_id!r} not found on {source_provider!r}")

    target_format = plugin.config.get_value(CONF_TARGET_FORMAT, "mp3")
    file_ext = target_format.lower()

    filename = f"{clean_filename(artist_name)} - {clean_filename(track_name)}.{file_ext}"

    prov_mapping = next(
        (x for x in track.provider_mappings if x.provider_instance == source_provider),
        next(iter(track.provider_mappings)),
    )
    prov = plugin.mass.get_provider(prov_mapping.provider_instance)
    stream_details = await prov.get_stream_details(prov_mapping.item_id, MediaType.TRACK)

    pcm_format = AudioFormat(
        content_type=ContentType.PCM_S16LE,
        sample_rate=44100,
        bit_depth=16,
        channels=2,
    )
    audio_stream = plugin.mass.streams.audio.get_media_stream(stream_details, pcm_format)

    if target_format == "flac":
        out_content_type = ContentType.FLAC
        bit_depth = 24
    else:
        out_content_type = ContentType.MP3
        bit_depth = 16

    out_format = AudioFormat(
        content_type=out_content_type,
        sample_rate=44100,
        bit_depth=bit_depth,
        channels=2,
    )

    import os
    cache_dir = "/tmp/download_helper_cache"
    os.makedirs(cache_dir, exist_ok=True)

    token = secrets.token_urlsafe(16)
    temp_file_path = os.path.join(cache_dir, f"{token}_{clean_filename(filename)}")

    LOGGER.info("Transcoding to disk: %s", filename)
    file_size = 0
    with open(temp_file_path, "wb") as f:
        async for chunk in get_ffmpeg_stream(
            audio_input=audio_stream,
            input_format=pcm_format,
            output_format=out_format,
        ):
            f.write(chunk)
            file_size += len(chunk)

    LOGGER.info("Transcoded %s — %.1f MB", filename, file_size / 1_048_576)

    ttl_minutes = int(plugin.config.get_value(CONF_LINK_TTL_MINUTES, 60))
    expires_at = time.monotonic() + ttl_minutes * 60

    route_path = f"/download_helper/{token}/{urllib.parse.quote(filename)}"
    plugin._store[token] = {
        "filename": filename,
        "file_path": temp_file_path,
        "file_size": file_size,
        "expires_at": expires_at,
        "content_type": "audio/mpeg" if file_ext == "mp3" else "audio/flac",
    }

    base_url = str(plugin.mass.webserver.base_url).rstrip("/")
    download_url = f"{base_url}{route_path}"

    LOGGER.info(
        "Download link for '%s' ready (%d min TTL): %s",
        track_name, ttl_minutes, download_url,
    )

    plugin.mass.call_later(
        ttl_minutes * 60,
        plugin._expire_token,
        token,
        task_id=f"download_helper_expire_{token}",
    )

    return download_url
