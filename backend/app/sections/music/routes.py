"""Musik's API, under /api/s/music. Everyone with the section may play, pause,
choose playlists, find songs and play them now or next, fetch a song from YouTube Music
when the server allows it, and turn speakers on and off; the address is set in Admin."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from . import client

router = APIRouter(prefix="/api/s/music", tags=["music"])


class Choice(BaseModel):
    ids: list[int]


class Volume(BaseModel):
    percent: int


def _run(fn, *args):
    try:
        return fn(*args)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    except client.Unavailable as exc:
        raise HTTPException(502, str(exc))


@router.get("/state")
def state():
    return client.current()


@router.post("/play")
def play():
    return _run(client.play)


@router.post("/pause")
def pause():
    return _run(client.pause)


@router.post("/next")
def next_song():
    return _run(client.next_song)


@router.post("/playlist")
def playlist(body: Choice):
    return _run(client.choose, body.ids)


@router.post("/volume")
def volume(body: Volume):
    return _run(client.volume, body.percent)


@router.post("/speakers/{speaker_id}/play")
def speaker_on(speaker_id: str):
    return _run(client.speaker, speaker_id, True)


@router.post("/speakers/{speaker_id}/stop")
def speaker_off(speaker_id: str):
    return _run(client.speaker, speaker_id, False)


@router.get("/search")
def search(q: str = ""):
    return _run(client.search, q)


@router.get("/playlists/{playlist_id}")
def playlist_songs(playlist_id: int):
    return _run(client.playlist_songs, playlist_id)


@router.post("/tracks/{track_id}/play")
def play_track(track_id: int):
    return _run(client.play_track, track_id)


@router.post("/tracks/{track_id}/next")
def queue_track(track_id: int):
    return _run(client.queue_track, track_id)


@router.get("/youtube/search")
def youtube_search(q: str = ""):
    return _run(client.youtube_search, q)


@router.get("/youtube/jobs")
def youtube_jobs():
    return _run(client.youtube_jobs)


@router.post("/youtube/{video_id}/play")
def youtube_play(video_id: str):
    return _run(client.youtube_play, video_id)


@router.post("/youtube/{video_id}/download")
def youtube_download(video_id: str):
    return _run(client.youtube_download, video_id)


@router.get("/stream")
async def stream():
    """The radio in this browser, MP3 or WAV. X-Accel-Buffering keeps a proxy in front
    from holding the sound back in its buffers."""
    try:
        body, kind = await client.stream()
    except client.Unavailable as exc:
        raise HTTPException(502, str(exc))
    return StreamingResponse(body, media_type=kind,
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


@router.get("/stream/check")
async def stream_check():
    """Why this browser hears nothing: whether the broadcast reaches the dashboard."""
    return await client.stream_check()


@router.get("/art/{track_id}")
def art(track_id: int, size: int | None = None):
    try:
        found = client.art(track_id, size)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    except client.Unavailable as exc:
        raise HTTPException(502, str(exc))
    if found is None:
        raise HTTPException(404, "Nummeret har intet billede.")
    content, kind = found
    return Response(content, media_type=kind, headers={"Cache-Control": "private, max-age=86400",
                                                       "X-Content-Type-Options": "nosniff"})
