"""The house radio: Y2KMusicServer on the LAN, Søren's own.

The music server has no login: anyone on the LAN may drive it. The dashboard is
the gate. It passes on a fixed set of actions, by fixed paths, to the address
set in Admin, and nothing from the browser becomes part of an address except a
speaker id the server itself listed. The browser never talks to the server: the
dashboard is HTTPS and the server plain HTTP, and the server stays off the net.

What is used, all of it from the server's own phone page (/DJAdmin) and cast panel:

* GET  /api/dj/state            what plays and comes next, the playlists, the volume
* GET  /api/playlists           the playlists chosen by hand right now
* POST /api/dj/selection        choose playlists; five seconds later the server sweeps
                                the queue, refills it and crossfades into the first
                                new song, or starts the music if it was quiet
* POST /api/dj/play, /api/dj/fade-pause, /api/dj/next, /api/dj/trim
* GET  /api/admin/cast/status   the speakers it remembers, without touching the net
* POST /api/admin/cast/{id}/play and /stop. Looking for new speakers and allowing them is
                                the server's own admin's, under Cast
* GET  /api/albumart?trackId=   the picture in a track's tags; made small here and kept
* GET  /stream?format=mp3       the broadcast, for "Lyt på denne enhed": passed through
                                behind the dashboard's login, so a phone outside the
                                house hears it too. A server on Linux sends no MP3 (its
                                LAME is Windows only), not even its headers: then GET
                                /stream, the WAV the speakers get
* GET  /api/search              the library: words, or a playlist's songs in its order
* POST /api/dj/queue/{trackId}  a song next, before the schedule's next one
* POST /api/admin/playback/cue-b and /crossfade, or /load and /play: a song now, the
                                way the server's own admin does "Play now"
* GET  /api/admin/integrations/youtube/search, POST .../youtube/fetch and
  .../youtube/downloads, GET .../youtube/downloads: YouTube Music, when the server
                                has it switched on. Fetch puts a song in its cache to play
                                now; a download puts it in its library for good

From the browser only these reach an address: a speaker id the server listed, a track
id (a number), a playlist id the server listed, an 11-character YouTube id, and search
words, which go as a query parameter.
"""
from __future__ import annotations

import asyncio
import io
import re
import threading
import time
from collections import OrderedDict
from typing import AsyncIterator
from urllib.parse import quote

import httpx

from ...core import logs, settings

TIMEOUT = 5.0
CAST_TIMEOUT = 25.0             # starting a speaker connects to it and launches a player
FRESH_SECONDS = 2.5             # a page asking within this gets what is already here
STREAM_STALL = 30.0             # seconds without a byte: the broadcast has stopped
FIRST_SOUND = 6.0               # seconds the broadcast may take to start, headers and all
MP3_AGAIN = 3600.0              # after an MP3 broadcast that never came: asked again an hour later,
                                # beside a WAV broadcast, so nobody waits for it
MAX_ART_BYTES = 5_000_000
ART_SIZES = (96, 128, 256)      # the page asks for one: a song's line, the bar and the head, larger
ART_KEEP = 800                  # small pictures kept in memory, a few kB each
ART_SECONDS = 24 * 3600
ART_TYPES = {"image/jpeg", "image/jpg", "image/png", "image/gif", "image/webp", "image/bmp"}   # no SVG: it can carry script
MAX_PLAYLISTS = 50
SEARCH_TAKE = 40                # songs per search; more means more words
PLAYLIST_TAKE = 500             # a playlist's songs, to scroll through
MAX_WORDS = 120                 # characters in a search
YOUTUBE_LIMIT = 8
YOUTUBE_SEARCH_TIMEOUT = 45.0   # the server asks yt-dlp, which takes seconds
YOUTUBE_FETCH_TIMEOUT = 200.0   # the server gives yt-dlp three minutes for a song
KEEP_SECONDS = 6 * 3600         # how long a YouTube song asked for here is followed
VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}")
# PlaylistSource on the server, sent as its number: Auto, Manual, Request, Schedule.
WHY = {1: "valgt", 2: "ønske"}
# Who added a song is a name on a wish, and otherwise the kind of source by its name.
NOBODY = {"", "Auto", "Manual", "Request", "Schedule"}

# Some of the server's refusals, said in Danish. Anything else is shown as it came.
REFUSALS = (
    ("nothing to play", "Der er intet at spille. Vælg en playliste."),
    ("could not load the track", "Musikserveren kunne ikke åbne nummeret."),
    ("Casting is switched off", "Cast er slået fra i musikserveren."),
    ("is not allowed to be used", "Højttaleren er ikke tilladt i musikserveren."),
    ("was not reachable", "Højttaleren svarer ikke lige nu."),
    ("Unknown speaker", "Musikserveren kender ikke højttaleren. Den findes i musikserverens admin under Cast."),
    ("YouTube integration is off", "YouTube er slået fra i musikserveren. Det slås til i dens Settings under Integrations."),
    ("track not found", "Sangen findes ikke længere i musikserverens bibliotek."),
    ("NotFound", "Sangen findes ikke længere i musikserverens bibliotek."),
    ("file not found on disk", "Sangens fil mangler på musikserveren."),
    ("nothing playing to mix from", "Der spiller intet at fade fra."),
)


class Unavailable(RuntimeError):
    """The music server could not do it; the text is shown to the person."""


_lock = threading.Lock()
_cache: dict = {"at": 0.0, "state": None, "error": ""}
_failing = False
_mp3_failed = 0.0               # when the server last sent no MP3, or was asked again; 0: it does
_mp3_asking = threading.Lock()  # one question at a time whether it sends MP3 again


def reset() -> None:
    global _failing, _mp3_failed
    _cache.update(at=0.0, state=None, error="")
    _failing = False
    _mp3_failed = 0.0
    _fetches.clear()
    _asked.clear()
    _art.clear()


def base() -> str:
    return (settings.load().get("musicUrl") or "").rstrip("/")


def _refusal(r: httpx.Response) -> str:
    try:
        said = str((r.json() or {}).get("error") or "")
    except (ValueError, AttributeError):
        said = ""
    for english, danish in REFUSALS:
        if english.lower() in said.lower():
            return danish
    if said:
        return f"Musikserveren: {said[:200]}"
    return f"Musikserveren svarede {r.status_code}."


def _call(method: str, path: str, *, body: dict | None = None, params: dict | None = None,
          timeout: float = TIMEOUT) -> httpx.Response:
    url = base()
    if not url:
        raise Unavailable("Adressen til musikserveren mangler.")
    try:
        return httpx.request(method, url + path, json=body, params=params, timeout=timeout)
    except httpx.HTTPError as exc:
        raise Unavailable(f"Musikserveren svarer ikke ({type(exc).__name__}).") from None


def _json(method: str, path: str, **kwargs) -> dict:
    r = _call(method, path, **kwargs)
    if r.status_code >= 400:
        raise Unavailable(_refusal(r))
    try:
        data = r.json()
    except ValueError:
        raise Unavailable("Det svar ligner ikke musikserverens. Er adressen den rigtige?") from None
    if not isinstance(data, dict):
        raise Unavailable("Det svar ligner ikke musikserverens. Er adressen den rigtige?")
    return data


def _optional(path: str) -> dict | None:
    """A part the page can do without, as an older server may not have it."""
    try:
        return _json("GET", path)
    except Unavailable:
        return None


# ---- the state (pure; tested without a network) -------------------------------

def build(dj: dict, chosen: dict | None, cast: dict | None) -> dict:
    """The server's answers → what the page shows."""
    track = None
    if dj.get("trackId") is not None:
        track = {"id": dj["trackId"], "title": str(dj.get("title") or ""), "artist": str(dj.get("artist") or ""),
                 "position": float(dj.get("positionSec") or 0), "duration": float(dj.get("durationSec") or 0)}
    upcoming = [{"id": e.get("trackId"), "title": str(e.get("title") or ""), "artist": str(e.get("artist") or ""),
                 "why": WHY.get(e.get("source"), ""),
                 "from": "" if str(e.get("addedBy") or "") in NOBODY else str(e.get("addedBy"))[:60]}
                for e in dj.get("upcoming") or [] if isinstance(e, dict)]
    playlists = [{"id": p["id"], "name": str(p.get("name") or ""), "count": int(p.get("trackCount") or 0),
                  "on": bool(p.get("feed")), "scheduled": bool(p.get("scheduledNow"))}
                 for p in dj.get("playlists") or [] if isinstance(p, dict) and isinstance(p.get("id"), int)]
    speakers = None
    if cast is not None:
        devices = [d for d in cast.get("devices") or [] if isinstance(d, dict) and d.get("id")]
        speakers = {"enabled": bool(cast.get("enabled")),
                    "items": [{"id": str(d["id"]), "name": str(d.get("name") or d["id"]), "model": str(d.get("model") or ""),
                               "casting": bool(d.get("casting"))} for d in devices if d.get("allowed")],
                    "others": sum(1 for d in devices if not d.get("allowed"))}
    return {
        "playing": bool(dj.get("playing")),
        "paused": bool(dj.get("fadePaused")),
        "crossfading": bool(dj.get("crossfading")),
        "track": track,
        "volume": int(dj.get("trimPercent") or 100),
        "upcoming": upcoming,
        "playlists": playlists,
        # Chosen by hand on the dashboard or the server's pages; empty: the schedule decides.
        "chosen": sorted(i for i in (chosen or {}).get("selected") or [] if isinstance(i, int)),
        "speakers": speakers,
    }


def view() -> dict:
    """What is here now, for a page. Never asks the server."""
    state = _cache["state"]
    return {"address": bool(base()), "connected": state is not None, "error": _cache["error"],
            "at": int(_cache["at"] * 1000), **(state or {})}


def _refresh_locked() -> None:
    global _failing
    try:
        dj = _json("GET", "/api/dj/state")
        state = build(dj, _optional("/api/playlists"), _optional("/api/admin/cast/status"))
    except Unavailable as exc:
        _cache.update(at=time.time(), state=None, error=str(exc))
        if not _failing and base():
            logs.record_problem("music", str(exc))
        _failing = True
        return
    _cache.update(at=time.time(), state=state, error="")
    _failing = False


def refresh() -> dict:
    with _lock:
        _refresh_locked()
    return view()


def current(max_age: float = FRESH_SECONDS) -> dict:
    """Fresh enough for a page that shows a song's progress. One caller asks the
    server at a time; the others get what it brought back."""
    if time.time() - _cache["at"] <= max_age:
        return view()
    with _lock:
        if time.time() - _cache["at"] > max_age:
            _refresh_locked()
    return view()


def job() -> None:
    if base():
        refresh()


def overview(me: dict) -> dict:
    return view()


def setup_status() -> dict:
    if not base():
        return {"ok": False, "text": "Adresse mangler."}
    if _cache["error"]:
        return {"ok": False, "text": _cache["error"]}
    state = _cache["state"]
    if state is None:
        return {"ok": False, "text": "Venter på første svar."}
    speakers = state.get("speakers")
    cast = ("cast er slået fra i musikserveren" if speakers and not speakers["enabled"]
            else f"{len(speakers['items'])} højttalere" if speakers else "ingen cast")
    return {"ok": True, "text": f"Svarer. {len(state['playlists'])} playlister, {cast}."}


# ---- what the page may do ------------------------------------------------------

def _fresh() -> dict:
    """The server's state right now, for an action that depends on it."""
    with _lock:
        _refresh_locked()
    if _cache["state"] is None:
        raise Unavailable(_cache["error"] or "Musikserveren svarer ikke.")
    return _cache["state"]


def play() -> dict:
    state = _fresh()
    if state["paused"]:
        _json("POST", "/api/dj/fade-pause", body={"on": False})
    elif not state["playing"]:
        _json("POST", "/api/dj/play")
    return refresh()


def pause() -> dict:
    _json("POST", "/api/dj/fade-pause", body={"on": True})
    return refresh()


def next_song() -> dict:
    _json("POST", "/api/dj/next")
    return refresh()


def choose(playlist_ids: list[int]) -> dict:
    """Play these now. An empty list hands the music back to the schedule."""
    if len(playlist_ids) > MAX_PLAYLISTS or any(not isinstance(i, int) or isinstance(i, bool) for i in playlist_ids):
        raise ValueError("Ukendt playliste.")
    state = _fresh()
    if any(i not in {p["id"] for p in state["playlists"]} for i in playlist_ids):
        raise ValueError("Ukendt playliste.")
    if state["paused"]:
        # A fading pause holds the music at silence: lift it, or the new song starts silent.
        _json("POST", "/api/dj/fade-pause", body={"on": False})
    answer = _json("POST", "/api/dj/selection", body={"playlistIds": list(dict.fromkeys(playlist_ids))})
    return {**refresh(), "swapInSec": int(answer.get("swapInSec") or 5)}


def volume(percent: int) -> dict:
    """The server's trim: 10 to 100 % of its master, on every speaker at once."""
    _json("POST", "/api/dj/trim", body={"percent": max(10, min(100, int(percent)))})
    return refresh()


def speaker(speaker_id: str, on: bool) -> dict:
    speakers = _fresh().get("speakers") or {"items": []}
    if speaker_id not in {s["id"] for s in speakers["items"]}:
        raise ValueError("Ukendt højttaler.")
    path = f"/api/admin/cast/{quote(speaker_id, safe='')}/{'play' if on else 'stop'}"
    _json("POST", path, timeout=CAST_TIMEOUT)
    return refresh()


async def _tune_in(url: str, mp3: bool):
    """The broadcast in one format once its first bytes are here; None when none came within
    FIRST_SOUND. The server writes its headers with the first bytes, so a format it cannot
    make, MP3 on Linux, leaves the request with no answer at all, not even a status."""
    http = httpx.AsyncClient(timeout=httpx.Timeout(TIMEOUT, read=STREAM_STALL))
    request = http.build_request("GET", f"{url}/stream", params={"format": "mp3"} if mp3 else None)

    async def first_bytes():
        try:
            upstream = await http.send(request, stream=True)
        except httpx.HTTPError as exc:          # within FIRST_SOUND: the server is not there
            raise Unavailable(f"Musikserveren svarer ikke ({type(exc).__name__}).") from None
        if upstream.status_code != 200:
            await upstream.aclose()
            raise Unavailable(f"Musikserveren svarede {upstream.status_code} på udsendelsen.")
        chunks = upstream.aiter_raw()
        try:
            return upstream, chunks, await chunks.__anext__()
        except (StopAsyncIteration, httpx.HTTPError):
            await upstream.aclose()
            return None
        except asyncio.CancelledError:
            await upstream.aclose()
            raise

    try:
        tuned = await asyncio.wait_for(first_bytes(), FIRST_SOUND)
    except asyncio.TimeoutError:
        tuned = None
    except BaseException:
        await http.aclose()
        raise
    if tuned is None:
        await http.aclose()
        return None
    return (http, *tuned)


async def _sends_mp3(url: str) -> bool:
    tuned = await _tune_in(url, mp3=True)
    if tuned is None:
        return False
    http, upstream, _chunks, _first = tuned
    await upstream.aclose()
    await http.aclose()
    return True


def _mp3_again(url: str) -> None:
    global _mp3_failed
    try:
        if asyncio.run(_sends_mp3(url)):
            _mp3_failed = 0.0
    except Unavailable:
        pass
    finally:
        _mp3_asking.release()


def _ask_for_mp3(url: str) -> None:
    """Asks, beside a WAV broadcast, whether the server sends MP3 again (an update may have
    given it an encoder), so the person listening never waits for the answer."""
    global _mp3_failed
    if not _mp3_asking.acquire(blocking=False):
        return
    _mp3_failed = time.time()                   # asked again in an hour, whatever it answers
    try:
        threading.Thread(target=_mp3_again, args=(url,), name="music-mp3", daemon=True).start()
    except RuntimeError:
        _mp3_asking.release()


async def stream() -> tuple[AsyncIterator[bytes], str]:
    """The broadcast and its type, byte for byte as the server sends it to any player:
    MP3, or the WAV the speakers get when the server sends no MP3. Ends when the page stops
    listening, or when the server does."""
    global _mp3_failed
    url = base()
    if not url:
        raise Unavailable("Adressen til musikserveren mangler.")
    tuned, kind = None, "audio/mpeg"
    if not _mp3_failed:
        tuned = await _tune_in(url, mp3=True)
        if tuned is None:
            _mp3_failed = time.time()
            logs.record_problem("music", "Musikserveren sender ingen MP3. Lyt på denne enhed får WAV i stedet, "
                                         "omkring 1,4 Mbit/s.")
    if tuned is None:
        tuned, kind = await _tune_in(url, mp3=False), "audio/wav"
        if tuned is None:
            raise Unavailable("Musikserveren sender ingen lyd lige nu, hverken MP3 eller WAV.")
        if time.time() - _mp3_failed > MP3_AGAIN:
            _ask_for_mp3(url)
    http, upstream, chunks, first = tuned

    async def body() -> AsyncIterator[bytes]:
        try:
            yield first
            async for chunk in chunks:
                yield chunk
        except httpx.HTTPError:
            pass
        finally:
            await upstream.aclose()
            await http.aclose()

    return body(), kind


async def stream_check() -> dict:
    """Whether the broadcast reaches the dashboard: its first bytes, then hung up. When it
    does and a browser still hears nothing, what stands between them holds it back."""
    try:
        body, kind = await stream()
    except Unavailable as exc:
        return {"ok": False, "problem": str(exc)}
    await body.__anext__()
    await body.aclose()
    return {"ok": True, "kind": kind}


# ---- songs: search, a playlist's songs, now or next ------------------------------

def _words(q: str) -> str:
    return " ".join("".join(c for c in str(q or "") if c.isprintable()).split())[:MAX_WORDS]


def _track_id(value) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 0 < value < 2**31:
        raise ValueError("Ukendt sang.")
    return value


def _songs(rows) -> list[dict]:
    return [{"id": t["id"], "title": str(t.get("title") or ""), "artist": str(t.get("artist") or ""),
             "album": str(t.get("album") or ""), "duration": float(t.get("durationSec") or 0)}
            for t in rows or [] if isinstance(t, dict) and isinstance(t.get("id"), int)]


def search(q: str) -> dict:
    """Every song in the server's library that matches all the words. When none does,
    the server loosens the words and says which it used (`loose`)."""
    words = _words(q)
    if len(words) < 2:
        return {"query": words, "items": [], "total": 0, "loose": ""}
    data = _json("GET", "/api/search", params={"q": words, "take": SEARCH_TAKE})
    items = _songs(data.get("items"))
    return {"query": words, "items": items, "total": int(data.get("total") or len(items)),
            "loose": str(data.get("fallbackQuery") or "")}


def playlist_songs(playlist_id: int) -> dict:
    """A playlist's songs in its own order, to scroll through and pick from."""
    state = current()
    known = {p["id"]: p["name"] for p in state.get("playlists") or []}
    if not state.get("connected"):
        raise Unavailable(state.get("error") or "Musikserveren svarer ikke.")
    if playlist_id not in known:
        raise ValueError("Ukendt playliste.")
    data = _json("GET", "/api/search", params={"playlist": playlist_id, "take": PLAYLIST_TAKE})
    return {"id": playlist_id, "name": known[playlist_id], "items": _songs(data.get("items"))}


def play_track(track_id: int) -> dict:
    """This song now, as the server's own admin does it: crossfade into it while the
    music plays, or load it and start when nothing does."""
    tid = _track_id(track_id)
    state = _fresh()
    if state["paused"]:
        _json("POST", "/api/dj/fade-pause", body={"on": False})
        state = _fresh()
    if state["playing"] and state["track"] and not state["crossfading"]:
        _json("POST", "/api/admin/playback/cue-b", params={"trackId": tid})
        _json("POST", "/api/admin/playback/crossfade")
    else:
        _json("POST", "/api/admin/playback/load", params={"trackId": tid})
        _json("POST", "/api/admin/playback/play")
    return refresh()


def queue_track(track_id: int) -> dict:
    """This song next: before the schedule's next one, after the song playing now."""
    _json("POST", f"/api/dj/queue/{_track_id(track_id)}")
    return refresh()


# ---- YouTube Music, when the server has it switched on ---------------------------

_tube_lock = threading.Lock()
_fetches: dict[str, dict] = {}          # video id -> {"state": henter|spiller|fejl, "message", "at"}
_asked: dict[str, float] = {}           # video ids downloaded from here -> when


def _video_id(value) -> str:
    vid = str(value or "")
    if not VIDEO_ID.fullmatch(vid):
        raise ValueError("Ukendt YouTube-sang.")
    return vid


def _forget_old(now: float) -> None:
    for vid in [v for v, f in _fetches.items() if now - f["at"] > KEEP_SECONDS]:
        _fetches.pop(vid, None)
    for vid in [v for v, at in _asked.items() if now - at > KEEP_SECONDS]:
        _asked.pop(vid, None)


def youtube_search(q: str) -> dict:
    """YouTube Music for what the library does not have. Only what the server found:
    the id, the title, the artist and the length."""
    words = _words(q)
    if len(words) < 2:
        return {"query": words, "items": []}
    r = _call("GET", "/api/admin/integrations/youtube/search", params={"q": words, "limit": YOUTUBE_LIMIT},
              timeout=YOUTUBE_SEARCH_TIMEOUT)
    if r.status_code >= 400:
        raise Unavailable(_refusal(r))
    try:
        found = r.json()
    except ValueError:
        raise Unavailable("Det svar ligner ikke musikserverens. Er adressen den rigtige?") from None
    items = [{"id": i["id"], "title": str(i.get("title") or ""), "artist": str(i.get("artist") or ""),
              "duration": float(i.get("durationSec") or 0)}
             for i in found if isinstance(i, dict) and VIDEO_ID.fullmatch(str(i.get("id") or ""))] \
        if isinstance(found, list) else []
    return {"query": words, "items": items}


def _fetch_and_play(vid: str) -> None:
    def said(state: str, message: str = "") -> None:
        with _tube_lock:
            _fetches[vid] = {"state": state, "message": message, "at": time.time()}

    try:
        r = _call("POST", "/api/admin/integrations/youtube/fetch", body={"videoId": vid},
                  timeout=YOUTUBE_FETCH_TIMEOUT)
        try:
            got = r.json() if r.content else {}
        except ValueError:
            got = {}
        track = got.get("trackId") if isinstance(got, dict) else None
        if r.status_code == 403:
            return said("fejl", _refusal(r))
        if r.status_code >= 400 or not isinstance(got, dict) or not got.get("ok") or not isinstance(track, int):
            logs.record_problem("music", "YouTube: musikserveren kunne ikke hente en sang.")
            return said("fejl", "Musikserveren kunne ikke hente sangen fra YouTube. Dens log siger hvorfor.")
        said("spiller")
        play_track(track)
    except Unavailable as exc:
        said("fejl", str(exc))
    except Exception as exc:                   # a thread must say what happened, never die silently
        logs.record_exception(exc, "music: YouTube")
        said("fejl", "Det lykkedes ikke.")


def youtube_play(video_id: str) -> dict:
    """Fetch the song into the server's cache and play it now. That takes a while, so
    it runs on its own, and the page follows it in youtube_jobs()."""
    vid = _video_id(video_id)
    if not base():
        raise Unavailable("Adressen til musikserveren mangler.")
    with _tube_lock:
        if any(f["state"] == "henter" for f in _fetches.values()):
            raise ValueError("Musikserveren henter allerede en sang. Vent på den.")
        _fetches[vid] = {"state": "henter", "message": "", "at": time.time()}
    threading.Thread(target=_fetch_and_play, args=(vid,), name="music-youtube", daemon=True).start()
    return youtube_jobs()


def youtube_download(video_id: str) -> dict:
    """The song into the server's library for good, by its own download queue."""
    vid = _video_id(video_id)
    _json("POST", "/api/admin/integrations/youtube/downloads",
          body={"urls": f"https://www.youtube.com/watch?v={vid}"}, timeout=TIMEOUT * 3)
    with _tube_lock:
        _asked[vid] = time.time()
    return youtube_jobs()


def youtube_jobs() -> dict:
    """How the YouTube songs asked for here are getting on."""
    now = time.time()
    with _tube_lock:
        _forget_old(now)
        fetches = [{"id": vid, "state": f["state"], "message": f["message"]} for vid, f in _fetches.items()]
        asked = set(_asked)
    downloads = []
    if asked:
        try:
            data = _json("GET", "/api/admin/integrations/youtube/downloads")
        except Unavailable:
            data = {}
        for j in data.get("jobs") or []:
            if isinstance(j, dict) and j.get("videoId") in asked:
                downloads.append({"id": j["videoId"], "title": str(j.get("title") or ""),
                                  "state": str(j.get("state") or ""), "percent": float(j.get("percent") or 0),
                                  "track": j.get("trackId") if isinstance(j.get("trackId"), int) else None})
    return {"fetches": fetches, "downloads": downloads}


# ---- pictures --------------------------------------------------------------------

_art_lock = threading.Lock()
_art: OrderedDict = OrderedDict()       # (track id, size) -> (when, (bytes, type) | None)


def _picture(track_id: int) -> tuple[bytes, str] | None:
    """The picture in the track's tags, as the server has it, or None."""
    r = _call("GET", f"/api/albumart?trackId={int(track_id)}")
    if r.status_code != 200:
        return None
    kind = r.headers.get("content-type", "").split(";")[0].strip().lower()
    if kind not in ART_TYPES or len(r.content) > MAX_ART_BYTES:
        return None
    return r.content, kind


def _shrink(content: bytes, px: int) -> bytes | None:
    """A cover of some hundred kB as a JPEG of a few kB, the size the page shows it."""
    from PIL import Image, ImageOps, UnidentifiedImageError
    try:
        with Image.open(io.BytesIO(content)) as img:
            img.draft("RGB", (px * 2, px * 2))          # a JPEG is decoded at a smaller scale
            pic = ImageOps.exif_transpose(img).convert("RGB")
            pic.thumbnail((px, px), Image.LANCZOS)
            out = io.BytesIO()
            pic.save(out, "JPEG", quality=85, optimize=True)
            return out.getvalue()
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return None


def art(track_id: int, size: int | None = None) -> tuple[bytes, str] | None:
    """The track's picture, or None when it has none. With a size it is made that small and
    kept, a song without a picture too, so a list of songs asks the server once a day."""
    tid = _track_id(track_id)
    if size is None:
        return _picture(tid)
    if size not in ART_SIZES:
        raise ValueError("Ukendt billedstørrelse.")
    key = (tid, size)
    with _art_lock:
        hit = _art.get(key)
        if hit and time.time() - hit[0] < ART_SECONDS:
            _art.move_to_end(key)
            return hit[1]
    found = _picture(tid)
    if found:
        small = _shrink(found[0], size)
        found = (small, "image/jpeg") if small else None
    with _art_lock:
        _art[key] = (time.time(), found)
        _art.move_to_end(key)
        while len(_art) > ART_KEEP:
            _art.popitem(last=False)
    return found
