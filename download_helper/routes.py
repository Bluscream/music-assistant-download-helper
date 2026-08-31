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

    import os
    file_path = slot.get("file_path")
    filename = slot["filename"]
    content_type = slot["content_type"]

    # Self-destruct slot entry
    plugin._store.pop(token, None)

    if not file_path or not os.path.exists(file_path):
        return web.Response(status=404, text="Download file not found on disk.")

    LOGGER.info("Serving download: %s from %s — link consumed.", filename, file_path)

    encoded_filename = urllib.parse.quote(filename)
    headers = {
        "Content-Disposition": (
            f'attachment; filename="{filename}"; '
            f"filename*=UTF-8''{encoded_filename}"
        ),
        "Cache-Control": "no-store",
    }

    resp = web.FileResponse(file_path, headers=headers)
    resp.content_type = content_type

    # Delete temp file after delay
    def _cleanup():
        try:
            if os.path.exists(file_path):
                os.remove(file_path)
        except Exception:
            pass

    plugin.mass.loop.call_later(60, _cleanup)
    return resp
