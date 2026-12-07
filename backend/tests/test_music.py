"""Musik: the house radio, Y2KMusicServer, driven from the dashboard.

The music server has no login, so the dashboard is the gate: a fixed set of actions
by fixed paths, and nothing from the browser in an address but a speaker id the
server itself listed. The server is stood in for by a fake httpx in the client.
"""
from __future__ import annotations

import ast
import time
from pathlib import Path

import httpx
import pytest

ADDRESS = "http://music.test:8765"


def _dj(**extra) -> dict:
    """/api/dj/state, as Y2KMusicServer 1.2.1 sends it."""
    return {
        "playing": True, "trackId": 7, "title": "Sang", "artist": "Kunstner", "positionSec": 61.5,
        "durationSec": 200.0, "crossfading": False, "fadePaused": False, "trimPercent": 80,
        "upcoming": [
            {"id": 1, "trackId": 8, "title": "Næste", "artist": "A", "durationSec": 180, "source": 0, "addedBy": None},
            {"id": 2, "trackId": 9, "title": "Valgt", "artist": "B", "durationSec": 180, "source": 1, "addedBy": "Manual"},
            {"id": 3, "trackId": 10, "title": "Ønsket", "artist": "C", "durationSec": 180, "source": 2, "addedBy": "Mor"},
        ],
        "playlists": [
            {"id": 1, "name": "Morgen", "feed": True, "scheduledNow": True, "trackCount": 40},
            {"id": 2, "name": "Fest", "feed": False, "scheduledNow": False, "trackCount": 120},
        ],
        **extra,
    }


def _cast(**extra) -> dict:
    """/api/admin/cast/status."""
    return {
        "enabled": True, "showOnListener": False, "volume": 0.5, "streamUrl": "http://x/stream",
        "devices": [
            {"id": "stue-1", "name": "Stue", "model": "Nest Audio", "host": "10.0.0.5", "port": 8009,
             "allowed": True, "guestAllowed": False, "online": True, "casting": False},
            {"id": "naboen", "name": "Naboens", "model": "", "host": "10.0.0.9", "port": 8009,
             "allowed": False, "guestAllowed": False, "online": True, "casting": False},
        ],
        **extra,
    }


class _FakeMusicServer:
    """Stands in for httpx in the music client: Y2KMusicServer, in memory."""
    HTTPError = httpx.HTTPError
    Timeout = httpx.Timeout
    AsyncClient = httpx.AsyncClient

    def __init__(self):
        self.calls: list[tuple[str, str, object]] = []
        self.dj = _dj()
        self.selected: list[int] = []
        self.cast = _cast()
        self.down: Exception | None = None
        self.answers: dict[str, httpx.Response] = {}
        self.params: list[tuple[str, dict]] = []
        self.jobs: list[dict] = []

    def request(self, method, url, json=None, params=None, timeout=None):
        assert url.startswith(ADDRESS)
        path = url[len(ADDRESS):]
        self.calls.append((method, path, json))
        self.params.append((path, dict(params or {})))
        if self.down:
            raise self.down
        if path in self.answers:
            return self.answers[path]
        if (method, path) == ("GET", "/api/search"):
            if "playlist" in params:
                return httpx.Response(200, json={"items": [
                    {"id": 20 + n, "title": f"Festsang {n}", "artist": "Bandet", "album": "A", "type": "MP3", "durationSec": 180}
                    for n in range(3)]})
            return httpx.Response(200, json={"items": [{"id": 7, "title": "Sang", "artist": "Kunstner", "album": "Album",
                                                        "type": "FLAC", "durationSec": 200}, {"id": "x"}],
                                             "total": 1, "capped": False, "albums": [], "fallbackQuery": None})
        if method == "POST" and path.startswith(("/api/dj/queue/", "/api/admin/playback/")):
            return httpx.Response(200, json={"ok": True})
        if (method, path) == ("GET", "/api/admin/integrations/youtube/search"):
            return httpx.Response(200, json=[
                {"id": "AbCdEfGhIjK", "title": "Fundet", "artist": "YouTube", "durationSec": 201.5, "url": "https://x"},
                {"id": "../../admin", "title": "Ikke et id", "artist": "", "durationSec": 0, "url": "https://x"}])
        if (method, path) == ("POST", "/api/admin/integrations/youtube/fetch"):
            return httpx.Response(200, json={"ok": True, "trackId": 77, "title": "Fundet", "artist": "YouTube",
                                             "durationSec": 201.5, "alreadyCached": False, "error": None})
        if (method, path) == ("POST", "/api/admin/integrations/youtube/downloads"):
            self.jobs.append({"id": len(self.jobs) + 1, "videoId": json["urls"].rsplit("v=", 1)[1], "title": "Fundet",
                              "artist": "YouTube", "state": "downloading", "percent": 41.6, "message": "41 %",
                              "trackId": None, "filePath": "C:\\Music\\YouTube\\Fundet.mp3"})
            return httpx.Response(200, json={"queued": 1, "warning": None, "jobs": self.jobs})
        if (method, path) == ("GET", "/api/admin/integrations/youtube/downloads"):
            return httpx.Response(200, json={"folder": "C:\\Music", "busy": True, "jobs": self.jobs + [
                {"id": 99, "videoId": "SomebodyEls", "title": "Ikke herfra", "artist": "", "state": "done", "percent": 100,
                 "message": None, "trackId": 5, "filePath": "C:\\x.mp3"}]})
        if (method, path) == ("GET", "/api/dj/state"):
            return httpx.Response(200, json=self.dj)
        if (method, path) == ("GET", "/api/playlists"):
            return httpx.Response(200, json={"playlists": [], "selected": self.selected})
        if (method, path) == ("GET", "/api/admin/cast/status"):
            return httpx.Response(200, json=self.cast)
        if (method, path) == ("POST", "/api/dj/selection"):
            self.selected = list(json["playlistIds"])
            return httpx.Response(200, json={"selected": self.selected, "swapInSec": 5})
        if (method, path) == ("POST", "/api/dj/fade-pause"):
            self.dj["fadePaused"] = json["on"]
            return httpx.Response(200, json={"fadePaused": json["on"]})
        if (method, path) == ("POST", "/api/dj/play"):
            self.dj["playing"] = True
            return httpx.Response(200, json={})
        if (method, path) == ("POST", "/api/dj/next"):
            return httpx.Response(200, json={})
        if (method, path) == ("POST", "/api/dj/trim"):
            self.dj["trimPercent"] = json["percent"]
            return httpx.Response(200, json={"trimPercent": json["percent"]})
        if method == "POST" and path.startswith("/api/admin/cast/"):
            return httpx.Response(200, json={"ok": True})
        if path.startswith("/api/albumart"):
            return httpx.Response(404)
        raise AssertionError(f"{method} {path}")

    def paths(self, method="POST"):
        return [p for m, p, _ in self.calls if m == method]


@pytest.fixture
def music(client, monkeypatch):
    from app.sections.music import client as mc
    fake = _FakeMusicServer()
    monkeypatch.setattr(mc, "httpx", fake)
    assert client.put("/api/admin/setup", json={"musicUrl": ADDRESS}).status_code == 200
    return fake


# ---- the state ---------------------------------------------------------------------

def test_the_state_is_built_from_the_servers_answers():
    from app.sections.music.client import build
    out = build(_dj(fadePaused=True), {"selected": [2, "x"]}, _cast())
    assert out["track"] == {"id": 7, "title": "Sang", "artist": "Kunstner", "position": 61.5, "duration": 200.0}
    assert (out["playing"], out["paused"], out["volume"]) == (True, True, 80)
    assert [(u["title"], u["why"], u["from"]) for u in out["upcoming"]] == [
        ("Næste", "", ""), ("Valgt", "valgt", ""), ("Ønsket", "ønske", "Mor")]
    assert out["playlists"] == [{"id": 1, "name": "Morgen", "count": 40, "on": True, "scheduled": True},
                                {"id": 2, "name": "Fest", "count": 120, "on": False, "scheduled": False}]
    assert out["chosen"] == [2]
    # Only the speakers the server allows are offered; the others are counted.
    assert out["speakers"] == {"enabled": True, "others": 1,
                               "items": [{"id": "stue-1", "name": "Stue", "model": "Nest Audio", "casting": False}]}


def test_a_quiet_server_and_an_older_one_still_make_a_state():
    from app.sections.music.client import build
    out = build({"playing": False, "trackId": None, "playlists": [{"id": "x"}]}, None, None)
    assert out["track"] is None and out["playlists"] == [] and out["chosen"] == []
    assert out["speakers"] is None and out["volume"] == 100


def test_without_an_address_nothing_is_asked(client, monkeypatch):
    from app.sections.music import client as mc
    fake = _FakeMusicServer()
    monkeypatch.setattr(mc, "httpx", fake)
    mc.job()
    block = client.get("/api/overview").json()["blocks"]["music"]
    assert (block["address"], block["connected"]) == (False, False)
    assert client.post("/api/s/music/play").status_code == 502
    assert mc.setup_status() == {"ok": False, "text": "Adresse mangler."}
    assert not fake.calls


def test_the_page_gets_the_state_and_one_ask_serves_many(client, music):
    first = client.get("/api/s/music/state").json()
    assert first["connected"] is True and first["track"]["title"] == "Sang" and first["at"] > 0
    asked = len(music.calls)
    assert asked == 3                   # the state, the hand-picked playlists, the speakers
    client.get("/api/s/music/state")
    assert len(music.calls) == asked    # within a few seconds: what is here already


def test_the_overview_never_asks_the_music_server(client, music):
    from app.sections.music import client as mc
    mc.refresh()
    music.calls.clear()
    block = client.get("/api/overview").json()["blocks"]["music"]
    assert block["connected"] is True and block["playlists"][0]["name"] == "Morgen"
    assert not music.calls


def test_a_server_that_is_down_is_said_by_the_kind_of_error(client, music):
    from app.sections.music import client as mc
    music.down = httpx.ConnectError(f"All connection attempts failed: {ADDRESS}/api/dj/state")
    out = mc.refresh()
    assert out["connected"] is False
    assert out["error"] == "Musikserveren svarer ikke (ConnectError)."
    assert "music.test" not in client.get("/api/s/music/state").text
    assert mc.setup_status() == {"ok": False, "text": "Musikserveren svarer ikke (ConnectError)."}
    assert client.post("/api/s/music/next").status_code == 502


def test_another_web_server_at_the_address_is_said_plainly(client, music):
    from app.sections.music import client as mc
    music.answers["/api/dj/state"] = httpx.Response(200, text="<html>nginx</html>")
    assert mc.refresh()["error"] == "Det svar ligner ikke musikserverens. Er adressen den rigtige?"


def test_setup_says_how_many_playlists_and_speakers(client, music):
    from app.sections.music import client as mc
    mc.refresh()
    assert mc.setup_status() == {"ok": True, "text": "Svarer. 2 playlister, 1 højttalere."}
    music.cast["enabled"] = False
    mc.refresh()
    assert mc.setup_status()["text"] == "Svarer. 2 playlister, cast er slået fra i musikserveren."


# ---- what the page may do ----------------------------------------------------------

def test_a_playlist_chosen_now_crossfades_after_five_seconds(client, music):
    out = client.post("/api/s/music/playlist", json={"ids": [2]}).json()
    assert music.selected == [2] and out["chosen"] == [2] and out["swapInSec"] == 5
    assert "/api/dj/fade-pause" not in music.paths()
    client.post("/api/s/music/playlist", json={"ids": []})          # back to the schedule
    assert music.selected == []


def test_a_paused_radio_is_let_go_before_a_playlist_is_chosen(client, music):
    music.dj["fadePaused"] = True
    client.post("/api/s/music/playlist", json={"ids": [1]})
    posts = [(p, b) for m, p, b in music.calls if m == "POST"]
    assert posts == [("/api/dj/fade-pause", {"on": False}), ("/api/dj/selection", {"playlistIds": [1]})]


@pytest.mark.parametrize("ids", [[99], [1, 99], list(range(51))])
def test_only_the_servers_own_playlists_can_be_chosen(client, music, ids):
    assert client.post("/api/s/music/playlist", json={"ids": ids}).status_code == 400
    assert "/api/dj/selection" not in music.paths()


def test_play_starts_a_quiet_radio_and_lifts_a_pause(client, music):
    music.dj["playing"] = False
    client.post("/api/s/music/play")
    assert music.paths() == ["/api/dj/play"]
    music.calls.clear()
    music.dj.update(playing=True, fadePaused=True)
    assert client.post("/api/s/music/play").json()["paused"] is False
    assert [(p, b) for m, p, b in music.calls if m == "POST"] == [("/api/dj/fade-pause", {"on": False})]
    music.calls.clear()
    client.post("/api/s/music/pause")
    assert [(p, b) for m, p, b in music.calls if m == "POST"] == [("/api/dj/fade-pause", {"on": True})]


@pytest.mark.parametrize("asked,sent", [(3, 10), (55, 55), (250, 100)])
def test_the_volume_stays_between_10_and_100(client, music, asked, sent):
    assert client.post("/api/s/music/volume", json={"percent": asked}).json()["volume"] == sent


def test_a_speaker_the_server_allows_can_be_turned_on_and_off(client, music):
    assert client.post("/api/s/music/speakers/stue-1/play").status_code == 200
    assert client.post("/api/s/music/speakers/stue-1/stop").status_code == 200
    assert music.paths() == ["/api/admin/cast/stue-1/play", "/api/admin/cast/stue-1/stop"]


@pytest.mark.parametrize("speaker", ["naboen", "ukendt", "stue-1%2F..%2Fdiscover"])
def test_no_other_speaker_reaches_the_server(client, music, speaker):
    # Refused, or no such address at all (405 when the built page's catch-all answers it).
    assert client.post(f"/api/s/music/speakers/{speaker}/play").status_code in (400, 404, 405)
    assert not music.paths()


def test_a_refusal_is_said_in_danish(client, music):
    music.answers["/api/admin/cast/stue-1/play"] = httpx.Response(
        422, json={"ok": False, "error": "Speaker 'Stue' was not reachable: timeout", "streamUrl": "http://x"})
    r = client.post("/api/s/music/speakers/stue-1/play")
    assert r.status_code == 502 and r.json()["detail"] == "Højttaleren svarer ikke lige nu."
    music.answers["/api/dj/next"] = httpx.Response(500)
    assert client.post("/api/s/music/next").json()["detail"] == "Musikserveren svarede 500."


def test_new_speakers_are_found_in_the_music_servers_admin_not_here(client, music):
    assert client.post("/api/s/music/speakers/discover").status_code in (404, 405)
    assert not music.paths()


def test_the_music_client_uses_a_fixed_set_of_paths():
    """The music server has no login: the dashboard passes on these and nothing else."""
    from app.sections.music import client as mc
    tree = ast.parse(Path(mc.__file__).read_text(encoding="utf-8"))
    paths = {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)
             and n.value.startswith(("/api", "/stream"))}
    assert paths == {"/api/dj/state", "/api/playlists", "/api/admin/cast/status", "/api/dj/fade-pause",
                     "/api/dj/play", "/api/dj/next", "/api/dj/selection", "/api/dj/trim", "/api/admin/cast/",
                     "/api/albumart?trackId=", "/stream", "/api/search", "/api/dj/queue/",
                     "/api/admin/playback/cue-b", "/api/admin/playback/crossfade", "/api/admin/playback/load",
                     "/api/admin/playback/play", "/api/admin/integrations/youtube/search",
                     "/api/admin/integrations/youtube/fetch", "/api/admin/integrations/youtube/downloads"}


# ---- the sound and the pictures ----------------------------------------------------

def _broadcast(monkeypatch, handler):
    from app.sections.music import client as mc
    real = httpx.AsyncClient
    monkeypatch.setattr(mc.httpx, "AsyncClient", lambda timeout: real(transport=httpx.MockTransport(handler), timeout=timeout))


def test_the_broadcast_passes_through_the_dashboard(client, music, monkeypatch):
    asked = {}

    async def sound():
        for part in (b"ID3", b"\xff\xfb", b"mp3"):
            yield part

    def handler(request):
        asked.update(url=str(request.url))
        return httpx.Response(200, headers={"content-type": "audio/mpeg"}, content=sound())

    _broadcast(monkeypatch, handler)
    r = client.get("/api/s/music/stream?t=123")
    assert (r.status_code, r.content) == (200, b"ID3\xff\xfbmp3")
    assert r.headers["content-type"] == "audio/mpeg"
    assert r.headers["x-accel-buffering"] == "no" and r.headers["cache-control"] == "no-store"
    assert asked["url"] == f"{ADDRESS}/stream?format=mp3"         # the page's own parameters stay here


async def _wav():
    yield b"RIFF\xff\xff\xff\xffWAVEfmt "
    yield b"\x00" * 64


async def _no_answer(_request):
    """The real server on Linux: it writes its headers with the first MP3 bytes, and its
    LAME is Windows only, so not even a status comes."""
    import asyncio
    await asyncio.sleep(10)
    return httpx.Response(200)


async def _silence(_request):
    """A status and then nothing."""
    import asyncio

    async def nothing():
        await asyncio.sleep(2)
        yield b""
    return httpx.Response(200, headers={"content-type": "audio/mpeg"}, content=nothing())


@pytest.mark.parametrize("mp3", [_no_answer, _silence])
def test_a_server_that_sends_no_mp3_is_heard_in_wav(client, music, monkeypatch, mp3):
    """The WAV the speakers get comes instead, and nobody waits for the MP3 again."""
    import time
    from app.sections.music import client as mc
    monkeypatch.setattr(mc, "FIRST_SOUND", 0.2)
    asked = []

    async def handler(request):
        asked.append(request.url.params.get("format", "wav"))
        if request.url.params.get("format") == "mp3":
            return await mp3(request)
        return httpx.Response(200, headers={"content-type": "audio/wav"}, content=_wav())

    _broadcast(monkeypatch, handler)
    started = time.monotonic()
    r = client.get("/api/s/music/stream")
    assert r.status_code == 200 and r.headers["content-type"] == "audio/wav" and r.content.startswith(b"RIFF")
    assert time.monotonic() - started < 1.5                 # FIRST_SOUND, not the server's silence
    assert asked == ["mp3", "wav"]
    client.get("/api/s/music/stream")
    assert asked == ["mp3", "wav", "wav"]


def test_mp3_is_asked_for_again_an_hour_later_beside_the_wav(client, music, monkeypatch):
    """An update may give the server its MP3: an hour on, a listener still gets the WAV at
    once, the MP3 is asked for beside it, and the next listener gets it."""
    import time
    from app.sections.music import client as mc
    monkeypatch.setattr(mc, "FIRST_SOUND", 0.2)
    asked, server = [], {"mp3": False}

    async def sound():
        yield b"\xff\xfb" * 10

    async def handler(request):
        asked.append(request.url.params.get("format", "wav"))
        if request.url.params.get("format") != "mp3":
            return httpx.Response(200, headers={"content-type": "audio/wav"}, content=_wav())
        if not server["mp3"]:
            return await _no_answer(request)
        return httpx.Response(200, headers={"content-type": "audio/mpeg"}, content=sound())

    def answered():
        assert mc._mp3_asking.acquire(timeout=5)
        mc._mp3_asking.release()

    _broadcast(monkeypatch, handler)
    mc._mp3_failed = time.time() - 60                      # the server sent no MP3 a minute ago
    assert client.get("/api/s/music/stream").headers["content-type"] == "audio/wav"
    assert asked == ["wav"]                                 # not asked again yet
    mc._mp3_failed = time.time() - mc.MP3_AGAIN - 1
    assert client.get("/api/s/music/stream").headers["content-type"] == "audio/wav"
    answered()
    assert asked == ["wav", "wav", "mp3"] and mc._mp3_failed > 0      # still none: an hour more
    server["mp3"] = True
    mc._mp3_failed = time.time() - mc.MP3_AGAIN - 1
    assert client.get("/api/s/music/stream").headers["content-type"] == "audio/wav"
    answered()
    assert mc._mp3_failed == 0
    assert client.get("/api/s/music/stream").headers["content-type"] == "audio/mpeg"


def test_a_broadcast_with_no_sound_at_all_is_said_plainly(client, music, monkeypatch):
    import asyncio
    from app.sections.music import client as mc
    monkeypatch.setattr(mc, "FIRST_SOUND", 0.1)

    async def nothing():
        await asyncio.sleep(1)
        yield b""

    _broadcast(monkeypatch, lambda _request: httpx.Response(200, content=nothing()))
    r = client.get("/api/s/music/stream")
    assert r.status_code == 502 and r.json()["detail"] == "Musikserveren sender ingen lyd lige nu, hverken MP3 eller WAV."


def test_the_check_says_whether_the_broadcast_reaches_the_dashboard(client, music, monkeypatch):
    async def sound():
        yield b"\xff\xfb" * 100

    _broadcast(monkeypatch, lambda _request: httpx.Response(200, headers={"content-type": "audio/mpeg"}, content=sound()))
    assert client.get("/api/s/music/stream/check").json() == {"ok": True, "kind": "audio/mpeg"}
    _broadcast(monkeypatch, lambda _request: httpx.Response(503))
    assert client.get("/api/s/music/stream/check").json() == {"ok": False, "problem": "Musikserveren svarede 503 på udsendelsen."}


def test_a_broadcast_that_cannot_start_is_said_plainly(client, music, monkeypatch):
    _broadcast(monkeypatch, lambda _request: httpx.Response(503))
    r = client.get("/api/s/music/stream")
    assert r.status_code == 502 and r.json()["detail"] == "Musikserveren svarede 503 på udsendelsen."


@pytest.mark.parametrize("answer,shown", [
    (httpx.Response(200, headers={"content-type": "image/jpeg"}, content=b"\xff\xd8jpeg"), True),
    (httpx.Response(200, headers={"content-type": "image/svg+xml"}, content=b"<svg onload=x>"), False),
    (httpx.Response(200, headers={"content-type": "text/html"}, content=b"<html>"), False),
    (httpx.Response(200, headers={"content-type": "image/png"}, content=b"x" * 5_000_001), False),
    (httpx.Response(404), False),
])
def test_a_tracks_picture_is_passed_on_only_as_a_picture(client, music, answer, shown):
    music.answers["/api/albumart?trackId=7"] = answer
    r = client.get("/api/s/music/art/7")
    if shown:
        assert (r.status_code, r.content) == (200, b"\xff\xd8jpeg")
        assert r.headers["x-content-type-options"] == "nosniff"
    else:
        assert r.status_code == 404


# ---- who may ----------------------------------------------------------------------

def test_family_hears_the_music_only_when_given_it(client, family, music):
    me = family.get("/api/auth/status").json()["user"]
    assert "music" in me["sections"]                   # a new family account gets it
    assert family.post("/api/s/music/playlist", json={"ids": [2]}).status_code == 200
    client.patch(f"/api/admin/users/{me['id']}", json={"sections": [s for s in me["sections"] if s != "music"]})
    assert family.get("/api/s/music/state").status_code == 403
    assert family.post("/api/s/music/play").status_code == 403
    assert family.get("/api/s/music/stream").status_code == 403
    assert "music" not in family.get("/api/overview").json()["blocks"]


# ---- songs: search, a playlist's songs, now or next ------------------------------

def test_a_search_finds_songs_in_the_library(client, music):
    out = client.get("/api/s/music/search", params={"q": "  sang\x00  kunstner "}).json()
    assert out == {"query": "sang kunstner", "total": 1, "loose": "",
                   "items": [{"id": 7, "title": "Sang", "artist": "Kunstner", "album": "Album", "duration": 200.0}]}
    assert ("/api/search", {"q": "sang kunstner", "take": 40}) in music.params


def test_the_server_saying_it_loosened_the_words_is_passed_on(client, music):
    music.answers["/api/search"] = httpx.Response(200, json={"items": [], "total": 0, "fallbackQuery": "metallica"})
    assert client.get("/api/s/music/search", params={"q": "metallica den sorte"}).json()["loose"] == "metallica"


def test_a_search_of_one_letter_asks_nothing(client, music):
    assert client.get("/api/s/music/search", params={"q": "a"}).json()["items"] == []
    assert client.get("/api/s/music/youtube/search", params={"q": " "}).json()["items"] == []
    assert not music.calls


def test_a_playlists_songs_only_for_one_the_server_has(client, music):
    out = client.get("/api/s/music/playlists/2").json()
    assert out["name"] == "Fest" and [s["title"] for s in out["items"]] == ["Festsang 0", "Festsang 1", "Festsang 2"]
    assert ("/api/search", {"playlist": 2, "take": 500}) in music.params
    music.calls.clear()
    assert client.get("/api/s/music/playlists/99").status_code == 400
    assert "/api/search" not in [p for _m, p, _b in music.calls]


def test_a_song_now_crossfades_while_the_music_plays(client, music):
    assert client.post("/api/s/music/tracks/9/play").status_code == 200
    assert music.paths() == ["/api/admin/playback/cue-b", "/api/admin/playback/crossfade"]
    assert ("/api/admin/playback/cue-b", {"trackId": 9}) in music.params


def test_a_song_now_starts_the_music_when_it_is_quiet(client, music):
    music.dj.update(playing=False, trackId=None)
    client.post("/api/s/music/tracks/9/play")
    assert music.paths() == ["/api/admin/playback/load", "/api/admin/playback/play"]


def test_a_paused_radio_is_let_go_before_a_song_now(client, music):
    music.dj["fadePaused"] = True
    client.post("/api/s/music/tracks/9/play")
    assert music.paths()[0] == "/api/dj/fade-pause" and music.paths()[1:] == ["/api/admin/playback/cue-b",
                                                                                 "/api/admin/playback/crossfade"]


def test_a_song_next_goes_in_the_queue_before_the_schedules_next(client, music):
    assert client.post("/api/s/music/tracks/9/next").status_code == 200
    assert music.paths() == ["/api/dj/queue/9"]


def test_a_song_the_library_lost_is_said_plainly(client, music):
    music.answers["/api/dj/queue/9"] = httpx.Response(422, json={"ok": False, "error": "NotFound"})
    r = client.post("/api/s/music/tracks/9/next")
    assert r.status_code == 502 and r.json()["detail"] == "Sangen findes ikke længere i musikserverens bibliotek."


@pytest.mark.parametrize("track", ["abc", "0", "-3", "99999999999"])
def test_a_song_is_a_number_the_server_can_have(client, music, track):
    assert client.post(f"/api/s/music/tracks/{track}/play").status_code in (400, 422)
    assert not music.paths()


# ---- YouTube Music -------------------------------------------------------------

def test_youtube_search_passes_on_only_what_the_server_found(client, music):
    out = client.get("/api/s/music/youtube/search", params={"q": "en sang"}).json()
    assert out == {"query": "en sang", "items": [{"id": "AbCdEfGhIjK", "title": "Fundet", "artist": "YouTube", "duration": 201.5}]}
    assert ("/api/admin/integrations/youtube/search", {"q": "en sang", "limit": 8}) in music.params


def test_youtube_switched_off_in_the_music_server_is_said_in_danish(client, music):
    music.answers["/api/admin/integrations/youtube/search"] = httpx.Response(
        403, json={"error": "YouTube integration is off. Enable it in Settings."})
    r = client.get("/api/s/music/youtube/search", params={"q": "en sang"})
    assert r.status_code == 502 and r.json()["detail"].startswith("YouTube er slået fra i musikserveren.")


def _until(check, seconds=5.0):
    end = time.time() + seconds
    while time.time() < end:
        if check():
            return True
        time.sleep(0.02)
    return False


def test_a_youtube_song_now_is_fetched_and_played_on_its_own(client, music):
    from app.sections.music import client as mc
    out = client.post("/api/s/music/youtube/AbCdEfGhIjK/play").json()
    assert out["fetches"][0]["id"] == "AbCdEfGhIjK"
    assert _until(lambda: mc._fetches["AbCdEfGhIjK"]["state"] != "henter")
    assert client.get("/api/s/music/youtube/jobs").json()["fetches"] == [{"id": "AbCdEfGhIjK", "state": "spiller", "message": ""}]
    posts = [(p, b) for m, p, b in music.calls if m == "POST"]
    assert posts[0] == ("/api/admin/integrations/youtube/fetch", {"videoId": "AbCdEfGhIjK"})
    assert [p for p, _b in posts[1:]] == ["/api/admin/playback/cue-b", "/api/admin/playback/crossfade"]
    assert ("/api/admin/playback/cue-b", {"trackId": 77}) in music.params


def test_a_youtube_song_that_cannot_be_fetched_is_said_plainly(client, music):
    from app.sections.music import client as mc
    music.answers["/api/admin/integrations/youtube/fetch"] = httpx.Response(
        502, json={"ok": False, "error": "ERROR: [youtube] AbCdEfGhIjK: Sign in to confirm you're not a bot"})
    client.post("/api/s/music/youtube/AbCdEfGhIjK/play")
    assert _until(lambda: mc._fetches["AbCdEfGhIjK"]["state"] == "fejl")
    assert mc._fetches["AbCdEfGhIjK"]["message"].startswith("Musikserveren kunne ikke hente sangen fra YouTube.")
    assert "/api/admin/playback/cue-b" not in music.paths()


def test_one_youtube_song_is_fetched_at_a_time(client, music):
    from app.sections.music import client as mc
    mc._fetches["ZZZZZZZZZZZ"] = {"state": "henter", "message": "", "at": time.time()}
    r = client.post("/api/s/music/youtube/AbCdEfGhIjK/play")
    assert r.status_code == 400 and "henter allerede" in r.json()["detail"]
    assert not music.paths()


def test_a_youtube_download_goes_to_the_servers_queue_and_is_followed(client, music):
    out = client.post("/api/s/music/youtube/AbCdEfGhIjK/download").json()
    posts = [(p, b) for m, p, b in music.calls if m == "POST"]
    assert posts == [("/api/admin/integrations/youtube/downloads", {"urls": "https://www.youtube.com/watch?v=AbCdEfGhIjK"})]
    # Only what was asked for here, and nothing of where the server keeps its files.
    assert out["downloads"] == [{"id": "AbCdEfGhIjK", "title": "Fundet", "state": "downloading", "percent": 41.6, "track": None}]
    assert "Music" not in client.get("/api/s/music/youtube/jobs").text


@pytest.mark.parametrize("video", ["kort", "AbCdEfGhIj!", "AbCdEfGhIjKL", "..%2F..%2Fadmin"])
def test_no_other_youtube_id_reaches_the_server(client, music, video):
    assert client.post(f"/api/s/music/youtube/{video}/play").status_code in (400, 404, 405)
    assert client.post(f"/api/s/music/youtube/{video}/download").status_code in (400, 404, 405)
    assert not music.paths()


# ---- the songs' pictures ---------------------------------------------------------

def _cover(px=600) -> bytes:
    import io
    from PIL import Image
    out = io.BytesIO()
    Image.new("RGB", (px, px), (200, 40, 40)).save(out, "JPEG")
    return out.getvalue()


def test_a_songs_picture_is_made_small_and_kept(client, music):
    import io
    from PIL import Image
    music.answers["/api/albumart?trackId=7"] = httpx.Response(200, headers={"content-type": "image/jpeg"}, content=_cover())
    r = client.get("/api/s/music/art/7", params={"size": 96})
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
    assert Image.open(io.BytesIO(r.content)).size == (96, 96) and len(r.content) < 10_000
    assert client.get("/api/s/music/art/7", params={"size": 96}).content == r.content
    assert [p for _m, p, _b in music.calls].count("/api/albumart?trackId=7") == 1


def test_a_song_without_a_picture_is_asked_about_once(client, music):
    for _ in range(3):
        assert client.get("/api/s/music/art/8", params={"size": 96}).status_code == 404
    assert [p for _m, p, _b in music.calls].count("/api/albumart?trackId=8") == 1


@pytest.mark.parametrize("size", ["55", "4000", "abc"])
def test_a_picture_comes_only_in_the_pages_sizes(client, music, size):
    assert client.get("/api/s/music/art/7", params={"size": size}).status_code in (400, 422)
    assert not music.calls


def test_a_broken_picture_is_none(client, music):
    music.answers["/api/albumart?trackId=7"] = httpx.Response(200, headers={"content-type": "image/jpeg"}, content=b"\xff\xd8 not a jpeg")
    assert client.get("/api/s/music/art/7", params={"size": 128}).status_code == 404
