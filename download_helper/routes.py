"""HTTP route handlers for DownloadHelper."""

from __future__ import annotations

import logging
import time
import urllib.parse
from typing import TYPE_CHECKING

from aiohttp import web

if TYPE_CHECKING:
    from . import DownloadHelperPlugin

LOGGER = logging.getLogger(__name__)


async def serve_download(plugin: DownloadHelperPlugin, request: web.Request) -> web.Response | web.StreamResponse:
    """Serve a prepared audio file as a browser download."""
    parts = request.path.split("/")
    if len(parts) < 4:
        return web.Response(status=400, text="Invalid download URL.")

    token = parts[2]
    slot = plugin._store.get(token)
    if slot is None:
        return web.Response(status=404, text="Download link not found or expired.")

    if time.monotonic() > slot["expires_at"]:
        plugin._store.pop(token, None)
        return web.Response(status=410, text="Download link has expired.")

    filename = slot["filename"]
    data: bytes = slot["data"]
    content_type: str = slot["content_type"]

    # Self-destruct after first successful download
    plugin._store.pop(token, None)
    LOGGER.info("Serving download: %s (%d bytes) — link consumed.", filename, len(data))

    encoded_filename = urllib.parse.quote(filename)
    return web.Response(
        body=data,
        content_type=content_type,
        headers={
            "Content-Disposition": (
                f'attachment; filename="{filename}"; '
                f"filename*=UTF-8''{encoded_filename}"
            ),
            "Content-Length": str(len(data)),
            "Cache-Control": "no-store",
        },
    )
