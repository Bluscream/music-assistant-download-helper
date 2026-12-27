"""Processing of the request playlist against a mocked Music Assistant 2.11."""

from __future__ import annotations

import asyncio
import logging
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from download_helper import DownloadHelperPlugin


def _track(name: str) -> SimpleNamespace:
    mapping = SimpleNamespace(item_id=name, provider_instance="source")
    return SimpleNamespace(name=name, provider_mappings=[mapping], artists=[])


def test_prepares_every_track_then_removes_the_finished_ones() -> None:
    """A failed track stays queued; positions are 1-based and the whole playlist is read."""
    plugin = DownloadHelperPlugin.__new__(DownloadHelperPlugin)
    playlists = SimpleNamespace(
        get_library_item=AsyncMock(return_value=SimpleNamespace(name="Download Request")),
        tracks=AsyncMock(return_value=[_track("a"), _track("broken"), _track("c")]),
        _handle_remove_playlist_tracks=AsyncMock(),
    )
    plugin.mass = MagicMock(music=SimpleNamespace(playlists=playlists))
    plugin.config = MagicMock(get_value=lambda _key, default=None: default)
    plugin.logger = logging.getLogger("test")

    async def prepare(*, track_id: str, **_kwargs: object) -> None:
        if track_id == "broken":
            raise RuntimeError(track_id)

    async def run() -> None:
        plugin._prepare_lock = asyncio.Lock()
        with patch("download_helper.prepare_track_download", prepare):
            await plugin._process_request_playlist(7)

    asyncio.run(run())
    playlists.tracks.assert_awaited_once_with("7", "library", force_refresh=True, limit=0)
    playlists._handle_remove_playlist_tracks.assert_awaited_once_with(7, (1, 3), None)
