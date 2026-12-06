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
* POST /api/admin/cast/{id}/play and /stop, /api/admin/cast/discover
* GET  /api/albumart?trackId=   the picture in a track's tags
* GET  /stream?format=mp3       the broadcast, for "Lyt på denne enhed": passed through
                                behind the dashboard's login, so a phone outside the
                                house hears it too
"""
from __future__ import annotations

import threading
import time
from typing import AsyncIterator
from urllib.parse import quote

import httpx

from ...core import logs, settings

TIMEOUT = 5.0
CAST_TIMEOUT = 25.0             # starting a speaker connects to it and launches a player
DISCOVER_TIMEOUT = 20.0         # the server listens for speakers for four seconds
FRESH_SECONDS = 2.5             # a page asking within this gets what is already here
STREAM_STALL = 30.0             # seconds without a byte: the broadcast has stopped
MAX_ART_BYTES = 5_000_000
ART_TYPES = {"image/jpeg", "image/jpg", "image/png", "image/gif", "image/webp", "image/bmp"}   # no SVG: it can carry script
MAX_PLAYLISTS = 50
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
    ("Unknown speaker", "Musikserveren kender ikke højttaleren. Søg efter højttalere."),
)


class Unavailable(RuntimeError):
    """The music server could not do it; the text is shown to the person."""


_lock = threading.Lock()
_cache: dict = {"at": 0.0, "state": None, "error": ""}
_failing = False


def reset() -> None:
    global _failing
    _cache.update(at=0.0, state=None, error="")
    _failing = False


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


def _call(method: str, path: str, *, body: dict | None = None, timeout: float = TIMEOUT) -> httpx.Response:
    url = base()
    if not url:
        raise Unavailable("Adressen til musikserveren mangler.")
    try:
        return httpx.request(method, url + path, json=body, timeout=timeout)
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


def discover() -> dict:
    _json("POST", "/api/admin/cast/discover", timeout=DISCOVER_TIMEOUT)
    return refresh()


async def stream() -> AsyncIterator[bytes]:
    """The broadcast as MP3, byte for byte as the server sends it to any player.
    Ends when the page stops listening, or when the server does."""
    url = base()
    if not url:
        raise Unavailable("Adressen til musikserveren mangler.")
    http = httpx.AsyncClient(timeout=httpx.Timeout(TIMEOUT, read=STREAM_STALL))
    request = http.build_request("GET", f"{url}/stream", params={"format": "mp3"})
    try:
        upstream = await http.send(request, stream=True)
    except httpx.HTTPError as exc:
        await http.aclose()
        raise Unavailable(f"Musikserveren svarer ikke ({type(exc).__name__}).") from None
    if upstream.status_code != 200:
        await upstream.aclose()
        await http.aclose()
        raise Unavailable(f"Musikserveren svarede {upstream.status_code} på udsendelsen.")

    async def body() -> AsyncIterator[bytes]:
        try:
            async for chunk in upstream.aiter_raw():
                yield chunk
        except httpx.HTTPError:
            pass
        finally:
            await upstream.aclose()
            await http.aclose()

    return body()


def art(track_id: int) -> tuple[bytes, str] | None:
    """The track's picture, or None when it has none."""
    r = _call("GET", f"/api/albumart?trackId={int(track_id)}")
    if r.status_code != 200:
        return None
    kind = r.headers.get("content-type", "").split(";")[0].strip().lower()
    if kind not in ART_TYPES or len(r.content) > MAX_ART_BYTES:
        return None
    return r.content, kind
