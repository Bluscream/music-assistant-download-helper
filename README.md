# Music Assistant — Download Helper Plugin

**DownloadHelper** is the opposite of the [Downloader](../music-assistant-downloader) plugin.

Instead of importing files *into* your library, it lets you take any track
already in your Music Assistant library and **download it to your browser** with
a single click.

---

## How It Works

```
User adds track to "Download Request" playlist
        │
        ▼
Plugin detects the addition via MA event bus
        │
        ▼
Plugin streams + transcodes the track through ffmpeg (MP3 or FLAC)
        │
        ▼
A one-shot download URL is registered on MA's webserver:
    GET http://<ma-host>:8095/download_helper/<token>/<Artist - Title.mp3>
        │
        ▼
URL + filename printed to MA server log
        │
        ▼
Browser opens URL → file downloads, link self-destructs
```

The link expires automatically after the configured TTL (default: 60 minutes).

---

## Installation

### Unraid / NAS (Docker)

```sh
sh -c "$(curl -fsSL https://raw.githubusercontent.com/Bluscream/music-assistant-download-helper/main/scripts/install_provider.sh)"
```

### Home Assistant Add-on

> **Requires the "Advanced SSH & Web Terminal" community add-on** (Protection mode OFF).

```sh
sh -c "$(curl -fsSL https://raw.githubusercontent.com/Bluscream/music-assistant-download-helper/main/scripts/install_provider.sh)"
```

The script will auto-detect the container name and Python version.
If autodetect fails, pass overrides:

```sh
sh install_provider.sh --force --ma-id music_assistant --python-version python3.14
```

### Manual (Persistent via entrypoint hook)

1. Copy `download_helper/` to your NAS at
   `/path/to/ma/data/custom_providers/download_helper/`
2. Your `entrypoint_hook.sh` should handle copying it into the container at startup
   (see the Downloader README for the pattern).

---

## Setup

1. Open **Music Assistant → Settings → Integrations/Plugins → Add Integration**.
2. Search for **Download Helper** and add it.
3. Configure:

| Setting | Default | Description |
|---|---|---|
| **Download Request Playlist Name** | `Download Request` | Playlist to monitor for download requests |
| **Output Audio Format** | `mp3` | `mp3` or `flac` |
| **Download Link Lifetime** | `60` min | How long the link stays alive |
| **Remove from Playlist After Preparing** | ✅ | Clean up the playlist automatically |

---

## Usage

1. Browse your library and add any **track** to the **"Download Request"** playlist.
2. The plugin transcodes it in the background.
3. Check the **MA server log** — a message like this will appear:

   ```
   [download_helper] Download link for 'Song Name' ready (60 min TTL):
   http://192.168.2.11:8095/download_helper/xYz123abc/Artist%20-%20Song%20Name.mp3
   ```

4. Open that URL in your browser to download the file.

### Albums, Playlists & Artists

> At this time, tracks must be added individually to the Download Request playlist.
> The plugin resolves whatever track provider mapping is available (cloud or local).
> Multi-item zip support is planned for a future release.

---

## Persistence (Entrypoint Hook)

Add the following to your `entrypoint_hook.sh` so the provider survives container restarts:

```sh
# Copy download_helper provider
if [ -d /data/custom_providers/download_helper ]; then
  PYTHON_VER=$(ls /app/venv/lib/ | grep -E '^python3\.[0-9]+$' | head -n1)
  DST="/app/venv/lib/$PYTHON_VER/site-packages/music_assistant/providers"
  cp -R /data/custom_providers/download_helper "$DST/"
  echo "[hook] download_helper provider installed to $DST"
fi
```

---

## Upgrading

Re-run the install script with `--force` to overwrite the existing installation.

---

## Support Disclaimer

> [!NOTE]
> This provider is maintained solely for personal use and is actively supported only as long as I personally use [Music Assistant](https://music-assistant.io).
> 
> If you are unhappy with reaction times, issue resolution, or feature prioritization, you are welcome and encouraged to fork this repository and continue development.

---

## License

This project is released into the public domain under [The Unlicense](LICENSE).
