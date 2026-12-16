#!/usr/bin/env python3
"""Overlyric companion.

Reads the song playing in Spotify or YouTube Music (app or browser tab),
finds its time-synced lyrics on lrclib.net, and hands the current line, in
the song's own language (nothing is translated), to the screen overlay and
the HUD mod, over http://127.0.0.1:<port>/now.

It also serves the control panel (http://127.0.0.1:<port>/) where the look and
motion are set; every output reads those settings from the same feed.

Run:  py -3 lyrics_companion.py            (Spotify or YouTube Music)
      py -3 lyrics_companion.py --demo     (a fake song, to test without Spotify)
"""
from __future__ import annotations

import argparse
import asyncio
import bisect
import ctypes
import hashlib
import json
import os
import re
import shutil
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import lyrics_settings as look
import view_tracker
import voice_gate

APP = "overlyric"
OLD_APP = "deadlock-lyrics"  # the name before 2026-12-16; its folder is copied over once
VERSION = "1.1"
USER_AGENT = f"{APP}/{VERSION} (lyrics overlay for desktop and games)"
LRCLIB = "https://lrclib.net/api"


def log(*parts: object) -> None:
    print(time.strftime("%H:%M:%S"), *parts, flush=True)


# --------------------------------------------------------------------------
# LRC parsing
# --------------------------------------------------------------------------

_TIME_TAG = re.compile(r"\[(\d{1,3}):(\d{1,2}(?:[.:]\d{1,3})?)\]")
_WORD_TAG = re.compile(r"<(\d{1,3}):(\d{1,2}(?:[.:]\d{1,3})?)>")
_OFFSET_TAG = re.compile(r"\[offset:\s*([+-]?\d+)\s*\]", re.IGNORECASE)


def _stamp_ms(tag: re.Match) -> int:
    return int(tag.group(1)) * 60000 + round(float(tag.group(2).replace(":", ".")) * 1000)


def word_times(body: str, offset: int = 0) -> tuple[str, list[int] | None]:
    """Strip enhanced-LRC word tags (<mm:ss.xx>). Returns the words and, when tagged, when each word starts."""
    marks, plain, last = [], "", 0
    for tag in _WORD_TAG.finditer(body):
        plain += body[last:tag.start()]
        marks.append((len(plain), max(0, _stamp_ms(tag) - offset)))
        last = tag.end()
    plain += body[last:]
    if not marks:
        return plain.strip(), None
    times = []
    for word in re.finditer(r"\S+", plain):
        before = [ms for at, ms in marks if at <= word.start()]
        times.append(before[-1] if before else marks[0][1])
    return " ".join(plain.split()), times


def parse_lrc(text: str) -> list[tuple[int, str, list[int] | None]]:
    """Return [(start_ms, words, word_start_ms or None)], sorted. Empty words mark an instrumental gap."""
    offset = 0
    found = _OFFSET_TAG.search(text)
    if found:
        offset = int(found.group(1))
    lines: list[tuple[int, str, list[int] | None]] = []
    for raw in text.splitlines():
        raw = raw.strip()
        stamps: list[int] = []
        pos = 0
        while True:
            tag = _TIME_TAG.match(raw, pos)
            if not tag:
                break
            stamps.append(_stamp_ms(tag))
            pos = tag.end()
        if not stamps:
            continue
        words, times = word_times(raw[pos:], offset)
        for stamp in stamps:
            lines.append((max(0, stamp - offset), words, times if len(stamps) == 1 else None))
    lines.sort(key=lambda line: line[0])
    return lines


# --------------------------------------------------------------------------
# Lyrics lookup (lrclib.net) with a disk cache
# --------------------------------------------------------------------------

def _clean_title(title: str) -> str:
    title = re.sub(r"\s*[\(\[][^\)\]]*(feat|ft\.|with|remaster|live|version|edit|mix)[^\)\]]*[\)\]]",
                   "", title, flags=re.IGNORECASE)
    title = re.sub(r"\s+-\s+.*(remaster|live|version|edit|mix|mono|stereo).*$", "", title,
                   flags=re.IGNORECASE)
    return title.strip()


def _primary_artist(artist: str) -> str:
    return re.split(r",|&| feat\.?| ft\.?| x | and ", artist, maxsplit=1, flags=re.IGNORECASE)[0].strip()


# YouTube / YouTube Music add video tags to titles and " - Topic" / VEVO to artists.
_YT_TAGS = re.compile(
    r"\s*[\(\[\|【][^\)\]\|】]*(official|video|audio|lyric|lyrics|visuali[sz]er|mv|m/v|hd|4k|"
    r"clip|performance|music video)[^\)\]\|】]*[\)\]】]?",
    re.IGNORECASE)


def youtube_clean(title: str, artist: str) -> tuple[str, str]:
    """Turn 'Artist - Song (Official Video)' by 'ArtistVEVO' into ('Song', 'Artist')."""
    artist = re.sub(r"\s*-\s*Topic$", "", artist).strip()
    artist = re.sub(r"(VEVO|\s*Official)$", "", artist, flags=re.IGNORECASE).strip()
    title = _YT_TAGS.sub("", title).strip(" -|")
    if " - " in title:  # most uploads are "Artist - Song"
        left, right = (part.strip() for part in title.split(" - ", 1))
        return right, left
    return title, artist


def _http_json(url: str, timeout: float = 8.0):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        if error.code in (400, 404):  # 400: lrclib refuses odd queries, such as videos over an hour long
            return None
        raise


class LyricsSource:
    def __init__(self, cache_dir: Path):
        self.cache_dir = cache_dir
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def _cache_path(self, title: str, artist: str) -> Path:
        key = hashlib.sha1(f"{title.lower()}\n{artist.lower()}".encode("utf-8")).hexdigest()
        return self.cache_dir / f"{key}.json"

    def find(self, title: str, artist: str, album: str, duration_ms: int) -> str | None:
        """Return synced LRC text, or None when lrclib has none."""
        path = self._cache_path(title, artist)
        if path.exists():
            try:
                cached = json.loads(path.read_text("utf-8"))
                if cached.get("synced"):
                    return cached["synced"]
                if time.time() - cached.get("at", 0) < 86400:  # retry misses after a day
                    return None
            except (OSError, ValueError):
                pass
        synced = self._lookup(title, artist, album, duration_ms)
        try:
            path.write_text(json.dumps({"synced": synced, "at": time.time()}), "utf-8")
        except OSError:
            pass
        return synced

    def _lookup(self, title: str, artist: str, album: str, duration_ms: int) -> str | None:
        seconds = round(duration_ms / 1000) if duration_ms > 0 else 0
        if seconds and title and artist:
            query = {"track_name": title, "artist_name": artist, "duration": seconds}
            if album:
                query["album_name"] = album
            found = _http_json(f"{LRCLIB}/get?{urllib.parse.urlencode(query)}")
            if found and found.get("syncedLyrics"):
                return found["syncedLyrics"]
        yt_title, yt_artist = youtube_clean(title, artist)
        tries = [(title, artist), (_clean_title(title), _primary_artist(artist)),
                 (yt_title, yt_artist), (_clean_title(yt_title), _primary_artist(yt_artist))]
        for track, who in dict.fromkeys(tries):
            if not track:
                continue
            fields = {"track_name": track}
            if who:
                fields["artist_name"] = who
            query = urllib.parse.urlencode(fields)
            results = _http_json(f"{LRCLIB}/search?{query}") or []
            synced = [r for r in results if r.get("syncedLyrics")]
            if not synced:
                continue
            if seconds:
                synced.sort(key=lambda r: abs((r.get("duration") or 0) - seconds))
            return synced[0]["syncedLyrics"]
        return None


# --------------------------------------------------------------------------
# Media sources
# --------------------------------------------------------------------------

class Snapshot:
    __slots__ = ("app", "title", "artist", "album", "playing", "position_ms", "duration_ms")

    def __init__(self, app, title, artist, album, playing, position_ms, duration_ms):
        self.app, self.title, self.artist, self.album = app, title, artist, album
        self.playing, self.position_ms, self.duration_ms = playing, position_ms, duration_ms


class WindowsMedia:
    """Reads Windows' media session (the same info as the volume flyout)."""

    def __init__(self, prefer: str):
        self.prefer = prefer
        self.manager = None
        self._props_at = 0.0
        self._props = ("", "", "")
        self._session_id = ""
        self._anchor = None  # (track_key, reported_ms, est_ms, monotonic) for apps with no update time
        try:
            from winrt.windows.media.control import (  # type: ignore
                GlobalSystemMediaTransportControlsSessionManager as Manager,
                GlobalSystemMediaTransportControlsSessionPlaybackStatus as Status,
            )
        except ImportError:
            try:
                from winsdk.windows.media.control import (  # type: ignore
                    GlobalSystemMediaTransportControlsSessionManager as Manager,
                    GlobalSystemMediaTransportControlsSessionPlaybackStatus as Status,
                )
            except ImportError:
                sys.exit("Windows media packages are missing. Run start.bat, or:\n"
                         "  py -3 -m pip install -r requirements.txt")
        self.Manager, self.Status = Manager, Status

    # Where songs come from: Spotify, YouTube Music (desktop app or a browser tab), browsers.
    SPOTIFY = ("spotify",)
    YOUTUBE = ("youtube", "ytmusic", "th-ch")
    BROWSERS = ("chrome", "msedge", "edge", "firefox", "308046b0af4a39cb", "opera", "brave", "vivaldi")

    def _rank(self, session) -> int | None:
        app = (session.source_app_user_model_id or "").lower()
        if self.prefer == "any":
            return 0
        if self.prefer not in ("auto", "spotify", "youtube"):
            return 0 if self.prefer in app else None
        groups = {"spotify": [self.SPOTIFY], "youtube": [self.YOUTUBE, self.BROWSERS],
                  "auto": [self.SPOTIFY, self.YOUTUBE, self.BROWSERS]}[self.prefer]
        for rank, names in enumerate(groups):
            if any(name in app for name in names):
                return rank
        return None

    def _pick(self):
        """The playing music session, best source first; else a paused one."""
        candidates = []
        for session in self.manager.get_sessions():
            rank = self._rank(session)
            if rank is None:
                continue
            try:
                playing = session.get_playback_info().playback_status == self.Status.PLAYING
            except Exception:
                playing = False
            candidates.append((0 if playing else 1, rank, session))
        if candidates:
            candidates.sort(key=lambda item: (item[0], item[1]))
            return candidates[0][2]
        return self.manager.get_current_session() if self.prefer == "any" else None

    async def read(self) -> Snapshot | None:
        if self.manager is None:
            self.manager = await self.Manager.request_async()
        session = self._pick()
        if session is None:
            return None
        app = session.source_app_user_model_id or ""
        if app != self._session_id or time.monotonic() - self._props_at > 0.5:
            props = await session.try_get_media_properties_async()
            self._props = (props.title or "", props.artist or "", props.album_title or "")
            self._session_id, self._props_at = app, time.monotonic()
        title, artist, album = self._props
        if not title:
            return None
        playing = session.get_playback_info().playback_status == self.Status.PLAYING
        timeline = session.get_timeline_properties()
        reported = timeline.position.total_seconds() * 1000
        duration = timeline.end_time.total_seconds() * 1000
        position = self._estimate(f"{title}\n{artist}", reported, timeline.last_updated_time, playing)
        if duration > 0:
            position = min(position, duration)
        return Snapshot(app, title, artist, album, playing, int(position), int(duration))

    def _estimate(self, key: str, reported: float, updated, playing: bool) -> float:
        now = time.monotonic()
        if playing and updated is not None:
            try:
                age = (datetime.now(timezone.utc) - updated).total_seconds() * 1000
                if 0 <= age < 3_600_000:
                    self._anchor = None
                    return reported + age
            except (TypeError, ValueError, OverflowError):
                pass
        # No usable update time: keep our own clock from the last reported jump.
        anchor = self._anchor
        if anchor is None or anchor[0] != key or abs(anchor[1] - reported) > 1:
            self._anchor = anchor = (key, reported, reported, now)
        if not playing:
            self._anchor = (key, reported, reported, now)
            return reported
        return anchor[2] + (now - anchor[3]) * 1000


DEMO_LRC = """[00:01.00]Overlyric — demo song
[00:04.50]The city hums beneath a brass-gold moon
[00:09.00]Every alley sings a different tune
[00:13.50]Walk the lane, the words will follow you
[00:18.00]
[00:21.00]Neon on the walls and sparks along the street
[00:25.50]Every word I sing lands right beneath my feet
[00:30.00]Hold the line until the chorus breaks
[00:34.50]One more verse for every step it takes
[00:39.00]"""


class DemoMedia:
    """A fake 42 second song that loops, for testing without Spotify."""

    def __init__(self):
        self.start = time.monotonic()

    async def read(self) -> Snapshot:
        elapsed = (time.monotonic() - self.start) * 1000 % 42000
        return Snapshot("demo", "Demo Song", "Overlyric", "Demo", True, int(elapsed), 42000)


# --------------------------------------------------------------------------
# State engine
# --------------------------------------------------------------------------

class Engine:
    def __init__(self, source: LyricsSource | None, offset_ms: int, demo: bool, store: look.Store):
        self.source = source
        self.store = store
        self.focus = False  # Deadlock is the window in front
        self.gate = None  # guesses whether the singer is singing right now
        self.menu = None  # guesses whether Deadlock's Esc menu is open
        self.offset_ms = offset_ms
        self.demo = demo
        self.lock = threading.Lock()
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.track_key = ""
        self.lines: list[tuple[int, str, list[int] | None]] = []
        self.times: list[int] = []
        self.lyrics_status = "no_media"
        self.rev = 0
        self._last_sig = None
        self.state = self._blank("no_media")

    def _blank(self, status: str) -> dict:
        return {"v": 1, "rev": 0, "t": 0, "status": status,
                "playing": False, "title": "", "artist": "", "index": -1, "line": "", "next": "",
                "line_ms": 0, "next_ms": 0, "position_ms": 0, "duration_ms": 0, "progress": 0.0}

    def _load_lyrics(self, key: str, snap: Snapshot) -> None:
        try:
            if self.demo:
                text = DEMO_LRC
            else:
                text = self.source.find(snap.title, snap.artist, snap.album, snap.duration_ms)
            lines = parse_lrc(text) if text else []
            status = "ok" if lines else "no_lyrics"
        except Exception as error:  # network trouble: show the song, retry on next track
            log("! lyrics lookup failed:", error)
            lines, status = [], "error"
        with self.lock:
            if key == self.track_key:
                self.lines, self.times = lines, [line[0] for line in lines]
                self.lyrics_status = status
                log(f"lyrics {status}: {snap.artist} — {snap.title} ({len(lines)} lines)")

    def update(self, snap: Snapshot | None) -> None:
        with self.lock:
            if snap is None:
                state = self._blank("no_media")
            else:
                key = f"{snap.title}\n{snap.artist}"
                if key != self.track_key:
                    self.track_key, self.lines, self.times = key, [], []
                    self.lyrics_status = "searching"
                    log(f"now playing: {snap.artist} — {snap.title}")
                    self.pool.submit(self._load_lyrics, key, snap)
                offset = self.offset_ms + self.store.values["sync"]  # start option + the panel's timing slider
                index = bisect.bisect_right(self.times, snap.position_ms + offset) - 1
                line = self.lines[index][1] if 0 <= index < len(self.lines) else ""
                upcoming = next((words for _, words, _ in self.lines[index + 1:] if words), "")
                tagged = self.lines[index][2] if 0 <= index < len(self.lines) else None
                # Same clock as position_ms, so the HUD can guess the word being sung.
                line_ms = self.times[index] - offset if index >= 0 else 0
                next_ms = (self.times[index + 1] - offset if index + 1 < len(self.times)
                           else snap.duration_ms)
                state = self._blank(self.lyrics_status)
                state.update({
                    "playing": snap.playing, "title": snap.title, "artist": snap.artist,
                    "index": index, "line": line, "next": upcoming,
                    "line_ms": line_ms, "next_ms": next_ms,
                    # Real word start times when the lyrics have them (enhanced LRC), on the same clock.
                    "word_ms": [t - offset for t in tagged] if tagged else None,
                    "position_ms": snap.position_ms, "duration_ms": snap.duration_ms,
                    "progress": round(snap.position_ms / snap.duration_ms, 4) if snap.duration_ms else 0.0,
                })
            signature = (state["status"], state["playing"], state["title"], state["artist"], state["index"])
            if signature != self._last_sig:
                self._last_sig = signature
                self.rev += 1
            state["rev"] = self.rev
            state["t"] = int(time.monotonic() * 1000)
            self.state = state

    def snapshot(self) -> dict:
        with self.lock:
            return {**self.state, **self.store.feed(), "focus": self.focus,
                    "voice": self.gate.voice if self.gate else None,
                    "menu": bool(self.menu and self.menu.open)}


# --------------------------------------------------------------------------
# Output: loopback HTTP for the overlay, the panel and the HUD bridge
# --------------------------------------------------------------------------

STATUS_PAGE = """<!doctype html><meta charset=utf-8><title>Overlyric</title>
<style>
 :root{color-scheme:light dark;--bg:#f4efe4;--ink:#1d1a14;--brass:#9a6b16;--mute:#6b6253}
 @media (prefers-color-scheme:dark){:root{--bg:#121414;--ink:#efe5cf;--brass:#d9b26a;--mute:#9b9384}}
 body{margin:0;min-height:100vh;display:grid;place-items:center;background:var(--bg);color:var(--ink);
      font:16px/1.5 Georgia,serif}
 main{max-width:640px;padding:32px;text-align:center}
 #line{font-size:34px;min-height:1.6em} #next{color:var(--mute);min-height:1.5em}
 #song{color:var(--brass);margin-top:28px} pre{text-align:left;color:var(--mute);font-size:12px;overflow:auto}
</style>
<main><div id=line></div><div id=next></div><div id=song></div><pre id=raw></pre></main>
<script>
async function tick(){try{const s=await (await fetch('/now',{cache:'no-store'})).json();
 line.textContent=s.line||(s.status==='ok'?'♪':s.status);next.textContent=s.next||'';
 song.textContent=s.title?s.artist+' — '+s.title+(s.playing?'':' (paused)'):'Nothing playing';
 raw.textContent=JSON.stringify(s,null,1)}catch(e){line.textContent='companion offline'}}
setInterval(tick,200);tick();
</script>"""


WEB_DIR = Path(__file__).resolve().parent / "web"
WEB_FILES = {  # path -> (file in web/, content type)
    "/": ("panel.html", "text/html"), "/panel": ("panel.html", "text/html"),
    "/overlay": ("overlay.html", "text/html"), "/stage.js": ("stage.js", "text/javascript"),
    "/stage.css": ("stage.css", "text/css"), "/looks.js": ("looks.js", "text/javascript"),
}


def make_handler(engine: Engine, port: int, allowed_origin: str | None, tracker=None):
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
    own_origins = {f"http://{h}" for h in hosts}

    class Handler(BaseHTTPRequestHandler):
        server_version = f"{APP}/{VERSION}"

        def log_message(self, *_):  # keep the console quiet
            pass

        def _admit(self) -> bool:
            if self.headers.get("Host", "") not in hosts:  # blocks DNS rebinding
                self.send_error(403)
                return False
            return True

        def _cors(self) -> None:
            # Only the HUD mod's bridge page may read the feed from another site.
            origin = self.headers.get("Origin")
            if origin and origin == allowed_origin:
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Access-Control-Allow-Private-Network", "true")
                self.send_header("Vary", "Origin")

        def _send(self, body: bytes, kind: str) -> None:
            self.send_response(200)
            self._cors()
            self.send_header("Content-Type", f"{kind}; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_OPTIONS(self):
            if not self._admit():
                return
            self.send_response(204)
            self._cors()
            self.send_header("Access-Control-Allow-Methods", "GET")
            self.send_header("Access-Control-Max-Age", "600")
            self.end_headers()

        def do_GET(self):
            if not self._admit():
                return
            path = self.path.split("?", 1)[0]
            if path == "/now":
                self._send(json.dumps(engine.snapshot(), ensure_ascii=False).encode("utf-8"), "application/json")
            elif path == "/settings":
                body = {**look.schema(), "values": engine.store.values, "srev": engine.store.rev}
                self._send(json.dumps(body).encode("utf-8"), "application/json")
            elif path == "/view" and tracker:
                self._stream_view()
            elif path == "/status":
                self._send(STATUS_PAGE.encode("utf-8"), "text/html")
            elif path in WEB_FILES:
                name, kind = WEB_FILES[path]
                self._send((WEB_DIR / name).read_bytes(), kind)
            else:
                self.send_error(404)

        def _stream_view(self):
            # The guessed camera for the overlay's 3D mode, 120 times a second, until the page closes.
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            try:
                while True:
                    self.wfile.write(b"data: " + json.dumps(tracker.snapshot()).encode() + b"\n\n")
                    self.wfile.flush()
                    time.sleep(1 / 120)
            except OSError:
                pass

        def do_POST(self):
            # Only the panel itself may change settings: same origin, JSON, small.
            if not self._admit():
                return
            if self.path.split("?", 1)[0] != "/settings":
                return self.send_error(404)
            origin = self.headers.get("Origin")
            length = int(self.headers.get("Content-Length") or 0)
            foreign = origin is not None and origin not in own_origins
            if foreign or not self.headers.get("Content-Type", "").startswith("application/json") or length > 65536:
                return self.send_error(403)
            try:
                raw = json.loads(self.rfile.read(length) or b"{}")
                values = engine.store.update(raw.get("values", {}), reset=bool(raw.get("reset")))
            except (ValueError, AttributeError, OSError) as error:
                return self.send_error(400, str(error))
            self._send(json.dumps({"values": values, "srev": engine.store.rev}).encode("utf-8"), "application/json")

    return Handler


class GameFocus:
    """Is Deadlock the window in front? Reads only the foreground window's process name."""

    def __init__(self):
        self.hwnd = None
        self.result = False

    def check(self) -> bool:
        try:
            user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
        except AttributeError:  # not Windows
            return False
        hwnd = user32.GetForegroundWindow()
        if hwnd == self.hwnd:
            return self.result
        self.hwnd, self.result = hwnd, False
        pid = ctypes.c_ulong()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        handle = kernel32.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
        if handle:
            try:
                size = ctypes.c_ulong(1024)
                name = ctypes.create_unicode_buffer(size.value)
                if kernel32.QueryFullProcessImageNameW(handle, 0, name, ctypes.byref(size)):
                    self.result = Path(name.value).name.lower() == "deadlock.exe"
            finally:
                kernel32.CloseHandle(handle)
        return self.result


def bridge_origin(config: Path) -> str | None:
    """The site of the HUD bridge page saved by build_hud_mod.py, if any."""
    try:
        url = urllib.parse.urlsplit(json.loads(config.read_text("utf-8"))["bridge_url"])
        return f"{url.scheme}://{url.netloc}" if url.scheme == "https" and url.netloc else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def default_cache_dir() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA") or os.path.join(Path.home(), ".cache"))
    if (base / OLD_APP).is_dir() and not (base / APP).exists():
        shutil.copytree(base / OLD_APP, base / APP)  # keep settings and cached lyrics from before the rename
    return base / APP / "lyrics-cache"


async def media_loop(media, engine: Engine) -> None:
    failures = 0
    focus = GameFocus()
    while True:
        engine.focus = focus.check()
        try:
            engine.update(await media.read())
            failures = 0
        except Exception as error:
            failures += 1
            if failures in (1, 50):
                log("! media read failed:", error)
            engine.update(None)
            if hasattr(media, "manager"):
                media.manager = None  # reconnect on the next tick
        await asyncio.sleep(0.1)


def main() -> None:
    parser = argparse.ArgumentParser(description="Synced lyrics for Deadlock (screen overlay + HUD mod)")
    parser.add_argument("--port", type=int, default=8765, help="loopback port for the HUD bridge (8765)")
    parser.add_argument("--player", default="auto",
                        help="auto (default: Spotify or YouTube Music, whichever is playing), "
                             "spotify, youtube, any, or part of an app id")
    parser.add_argument("--offset-ms", type=int, default=0,
                        help="show lyrics this many ms earlier (negative = later)")
    parser.add_argument("--origin", default=None,
                        help="the HUD bridge page's site, e.g. https://my-site.netlify.app "
                             "(default: read from hud-mod/config.json)")
    parser.add_argument("--demo", action="store_true", help="play a fake song instead of reading Spotify / YouTube Music")
    args = parser.parse_args()
    if args.origin is None:
        args.origin = bridge_origin(Path(__file__).resolve().parent.parent / "hud-mod" / "config.json")
    sys.stdout.reconfigure(errors="replace")  # song titles must never crash logging to a redirected console

    source = None if args.demo else LyricsSource(default_cache_dir())
    store = look.Store(default_cache_dir().parent / "settings.json")
    engine = Engine(source, args.offset_ms, args.demo, store)
    media = DemoMedia() if args.demo else WindowsMedia(args.player.lower())

    # The overlay's 3D mode follows your mouse and W/A/S/D, only while lyrics are on, in 3D, with Deadlock in front.
    tracker = view_tracker.Tracker(
        focus=lambda: engine.focus and store.values["on"] and store.values["space"] == "world",
        tune=lambda: (store.values["walk_speed"], store.values["turn_match"] / 100))
    tracker.start()
    # The overlay's SONG LYRICS entry shows while Deadlock's Esc menu is open.
    engine.menu = view_tracker.MenuWatch(focus=lambda: engine.focus)
    engine.menu.start()
    # Listens to the speakers only while lyrics are on, "Wait for the singer" is on and music is playing.
    engine.gate = voice_gate.VoiceGate(
        enabled=lambda: store.values["on"] and store.values["voice_gate"] and bool(engine.state.get("playing")))
    engine.gate.start()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(engine, args.port, args.origin, tracker))
    threading.Thread(target=server.serve_forever, daemon=True).start()

    log(f"Overlyric companion {VERSION}")
    log(f"control panel: http://127.0.0.1:{args.port}/")
    who = {"auto": "Spotify / YouTube Music"}.get(args.player, args.player)
    log("following:", "demo song" if args.demo else who, "| Ctrl+C to stop")
    try:
        asyncio.run(media_loop(media, engine))
    except KeyboardInterrupt:
        pass
    finally:
        server.shutdown()


def _self_check() -> None:
    assert parse_lrc("[00:01.00]Hello there") == [(1000, "Hello there", None)]
    tagged = parse_lrc("[00:12.00]<00:12.00>Hold <00:12.50>me <00:13.20>clo<00:13.40>ser")
    assert tagged == [(12000, "Hold me closer", [12000, 12500, 13200])], tagged
    assert parse_lrc("[offset:+500]\n[00:02.00]<00:02.00>a <00:03.00>b")[0][2] == [1500, 2500]
    assert parse_lrc("[00:01.00][00:05.00]<00:01.00>la la")[0][2] is None
    print("lyrics parse ok")


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-check"]:
        _self_check()
    else:
        main()
