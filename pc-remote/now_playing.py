"""What this computer is playing, with its album cover, from any player that tells the system about it."""
import asyncio
import json
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

MOST = 8_000_000  # bytes of a cover
KINDS = ((b"\xff\xd8\xff", "image/jpeg"), (b"\x89PNG\r\n\x1a\n", "image/png"), (b"GIF8", "image/gif"))


def image_type(data):
    """Only pictures are passed on, whatever a player claims its cover to be."""
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return next((kind for start, kind in KINDS if data.startswith(start)), None)


def nothing():
    return {"title": "", "artist": "", "album": "", "playing": False, "cover": None, "cover_url": None}


# Linux: every player offers itself on the session bus as "org.mpris.MediaPlayer2.<name>".

def busctl(*args):
    result = subprocess.run(["busctl", "--user", "--json=short", *args], capture_output=True, text=True, timeout=3, check=True)
    return json.loads(result.stdout)


def linux_player(name):
    reply = busctl("call", name, "/org/mpris/MediaPlayer2", "org.freedesktop.DBus.Properties", "GetAll", "s",
                   "org.mpris.MediaPlayer2.Player")["data"][0]
    song = {key: value["data"] for key, value in reply.get("Metadata", {}).get("data", {}).items()}
    found = nothing()
    found.update(title=song.get("xesam:title", ""), artist=", ".join(song.get("xesam:artist", [])),
                 album=song.get("xesam:album", ""), playing=reply.get("PlaybackStatus", {}).get("data") == "Playing")
    address = urlsplit(song.get("mpris:artUrl", ""))
    if address.scheme == "https":
        found["cover_url"] = address.geturl()  # The phone gets it by itself.
    elif address.scheme == "file":
        try:
            with open(Path(unquote(address.path)), "rb") as file:
                found["cover"] = file.read(MOST)
        except OSError:
            pass
    return found


def linux():
    names = [entry["name"] for entry in busctl("list") if entry["name"].startswith("org.mpris.MediaPlayer2.")]
    players = []
    for name in names:
        try:
            players.append(linux_player(name))
        except (subprocess.SubprocessError, ValueError, KeyError, LookupError):
            continue  # It closed in the meantime.
    players.sort(key=lambda player: (not player["playing"], not player["title"]))
    return players[0] if players else nothing()


async def read_stream(reference):
    from winrt.windows.storage.streams import Buffer, InputStreamOptions
    stream = await reference.open_read_async()
    buffer = Buffer(min(stream.size, MOST))
    await stream.read_async(buffer, buffer.capacity, InputStreamOptions.READ_AHEAD)
    return bytes(memoryview(buffer))


async def windows():
    from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as Manager
    from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionPlaybackStatus as Status
    session = (await Manager.request_async()).get_current_session()
    if not session:
        return nothing()
    song = await session.try_get_media_properties_async()
    found = nothing()
    found.update(title=song.title, artist=song.artist, album=song.album_title,
                 playing=session.get_playback_info().playback_status == Status.PLAYING)
    if song.thumbnail:
        found["cover"] = await read_stream(song.thumbnail)
    return found


def now_playing():
    try:
        found = asyncio.run(windows()) if sys.platform == "win32" else linux()
    except (OSError, ImportError, ValueError, subprocess.SubprocessError) as error:
        return {**nothing(), "problem": f"Can't ask what is playing: {error}"}
    if found["cover"] and not image_type(found["cover"]):
        found["cover"] = None
    return found
