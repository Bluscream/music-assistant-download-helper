"""
DownloadHelper Plugin Provider for Music Assistant.

Lets users download any track/album/playlist/artist from any MA library
to their browser by adding items to a "Download Request" playlist.
"""

from __future__ import annotations

import asyncio
import time
from typing import TYPE_CHECKING, Any

from music_assistant.helpers.api import api_command
from music_assistant.models.plugin import PluginProvider
from music_assistant_models.enums import EventType

from .config import (
    CONF_REMOVE_AFTER_PREPARE,
    CONF_REQUEST_PLAYLIST,
)
from .config import (
    get_config_entries as get_config_entries,
)
from .routes import serve_download
from .transcoder import prepare_track_download

if TYPE_CHECKING:
    from music_assistant.mass import MusicAssistant
    from music_assistant.models import ProviderInstanceType
    from music_assistant_models.config_entries import ProviderConfig
    from music_assistant_models.provider import ProviderManifest

SUPPORTED_FEATURES = set()


async def setup(
    mass: MusicAssistant, manifest: ProviderManifest, config: ProviderConfig
) -> ProviderInstanceType:
    """Initialize provider(instance) with given configuration."""
    return DownloadHelperPlugin(mass, manifest, config, SUPPORTED_FEATURES)


class DownloadHelperPlugin(PluginProvider):
    """DownloadHelper plugin provider."""

    _store: dict[str, dict[str, Any]]
    _request_playlist_id: int | str | None
    _prepare_lock: asyncio.Lock
    _unregister_route: Any

    async def loaded_in_mass(self) -> None:
        """Call after the provider has been loaded."""
        self._store = {}
        self._request_playlist_id = None
        self._prepare_lock = asyncio.Lock()
        self._unregister_route = None

        # Register wildcard download route
        route_path = "/download_helper/*"
        self._unregister_route = self.mass.webserver.register_dynamic_route(
            route_path, lambda req: serve_download(self, req), "GET"
        )
        self.logger.info("Registered download route: GET %s", route_path)

        # Subscribe to library events to detect playlist additions
        self.mass.subscribe(
            self._on_mass_event,
            (EventType.MEDIA_ITEM_ADDED, EventType.MEDIA_ITEM_UPDATED),
        )

        # Scheduled hourly cleanup
        from music_assistant_models.background_task import TaskSchedule
        self.mass.tasks.register_scheduled_task(
            task_id=f"download_helper_cleanup_{self.instance_id}",
            name="Download Helper: clean up expired links",
            handler=self._cleanup_expired,
            schedule=TaskSchedule.hourly(every=1),
        )

        self.mass.loop.create_task(self._ensure_request_playlist())

    async def unload(self, is_removed: bool = False) -> None:
        """Handle unload/close of the provider."""
        if self._unregister_route:
            self._unregister_route()
            self._unregister_route = None

        try:
            self.mass.tasks.unregister_scheduled_task(
                f"download_helper_cleanup_{self.instance_id}",
                clear_persisted_state=is_removed,
            )
        except Exception:
            pass

    async def _ensure_request_playlist(self) -> None:
        """Create (or resolve) the Download Request playlist on boot."""
        await asyncio.sleep(5)
        playlist_name = self.config.get_value(CONF_REQUEST_PLAYLIST, "Download Request")
        try:
            playlists = await self.mass.music.playlists.library_items()
            for pl in playlists:
                if pl.name.lower() == playlist_name.lower():
                    self.logger.info("Download Request playlist '%s' already exists.", pl.name)
                    try:
                        self._request_playlist_id = int(pl.item_id)
                    except ValueError:
                        self._request_playlist_id = pl.item_id
                    self.mass.loop.create_task(
                        self._process_request_playlist(self._request_playlist_id)
                    )
                    return

            self.logger.info("Creating Download Request playlist: %s", playlist_name)
            pl = await self.mass.music.playlists.create_playlist(
                name=playlist_name,
                provider_instance_or_domain="builtin",
            )
            try:
                self._request_playlist_id = int(pl.item_id)
            except ValueError:
                self._request_playlist_id = pl.item_id
        except Exception as exc:
            self.logger.warning("Failed to ensure Download Request playlist: %s", exc)

    async def _on_mass_event(self, event: Any) -> None:
        """React to library events — detect additions to the request playlist."""
        if not event.object_id or not event.object_id.startswith("library://playlist/"):
            return
        try:
            db_id = int(event.object_id.split("/")[-1])
        except Exception:
            return

        pl = await self.mass.music.playlists.get_library_item(db_id)
        if not pl:
            return
        playlist_name = self.config.get_value(CONF_REQUEST_PLAYLIST, "Download Request")
        if pl.name.lower() != playlist_name.lower():
            return

        self._request_playlist_id = db_id
        await self._process_request_playlist(db_id)

    async def _process_request_playlist(self, db_playlist_id: int | str) -> None:
        """Prepare download links for every track in the request playlist."""
        pl = await self.mass.music.playlists.get_library_item(db_playlist_id)
        if not pl:
            return

        async with self._prepare_lock:
            # limit 0 returns the whole playlist, the default is the first 500 items
            tracks = await self.mass.music.playlists.tracks(
                str(db_playlist_id), "library", force_refresh=True, limit=0
            )

            if not tracks:
                return

            self.logger.info(
                "Found %d track(s) in Download Request playlist '%s'",
                len(tracks), pl.name,
            )

            positions_to_remove: list[int] = []
            for idx, track in enumerate(tracks):
                try:
                    prov_mapping = next(iter(track.provider_mappings), None)
                    if not prov_mapping:
                        self.logger.warning("No provider mapping for track: %s", track.name)
                        continue

                    await prepare_track_download(
                        plugin=self,
                        track_id=prov_mapping.item_id,
                        source_provider=prov_mapping.provider_instance,
                        track_name=track.name,
                        artist_name=track.artists[0].name if track.artists else "Unknown Artist",
                    )
                    positions_to_remove.append(idx + 1)
                except Exception:
                    self.logger.exception("Failed to prepare download for: %s", track.name)

            if positions_to_remove and self.config.get_value(CONF_REMOVE_AFTER_PREPARE, True):
                try:
                    # Without a user, as Music Assistant's own tasks do. The handler replaces
                    # the current user in its context, hence a task (and context) of its own.
                    await asyncio.create_task(
                        self.mass.music.playlists._handle_remove_playlist_tracks(
                            db_playlist_id, tuple(positions_to_remove), None
                        )
                    )
                    self.logger.info(
                        "Removed %d track(s) from Download Request playlist.",
                        len(positions_to_remove),
                    )
                except Exception as exc:
                    self.logger.warning("Could not remove tracks from request playlist: %s", exc)

    async def _cleanup_expired(self) -> None:
        """Remove all expired slots and delete temporary files (scheduled hourly)."""
        import os
        now = time.monotonic()
        expired = [t for t, s in self._store.items() if now > s["expires_at"]]
        for token in expired:
            slot = self._store.pop(token, None)
            if slot and "file_path" in slot:
                try:
                    if os.path.exists(slot["file_path"]):
                        os.remove(slot["file_path"])
                except Exception:
                    pass
        if expired:
            self.logger.info("Cleaned up %d expired download slot(s).", len(expired))

    def _expire_token(self, token: str) -> None:
        """Synchronous TTL expiry callback (called via call_later)."""
        import os
        if token in self._store:
            slot = self._store.pop(token, {})
            filename = slot.get("filename", token)
            file_path = slot.get("file_path")
            if file_path:
                try:
                    if os.path.exists(file_path):
                        os.remove(file_path)
                except Exception:
                    pass
            self.logger.info("Download link expired: %s", filename)

    @api_command("plugin/download_helper/prepare")
    async def prepare(
        self,
        track_id: str,
        source_provider: str,
        artist_name: str = "Unknown Artist",
        track_name: str = "Unknown Track",
    ) -> dict[str, Any]:
        """API command: prepare a download link for a single track."""
        try:
            url = await prepare_track_download(self, track_id, source_provider, track_name, artist_name)
            filename = url.split("/")[-1]
            return {"success": True, "url": url, "filename": filename}
        except Exception as exc:
            self.logger.exception("prepare() failed: %s", exc)
            return {"success": False, "message": str(exc)}
