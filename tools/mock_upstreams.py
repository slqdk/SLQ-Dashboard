#!/usr/bin/env python3
"""Stand-ins for everything the dashboard reads, for development and the
browser check: the live sources behind the map, Jolpica, RSS, Google, go2rtc, Yahoo
Finance, FamilyLog and the music server. Everything it serves is made up. Standard
library only. The printers have their own stand-in, tools/mock_printer.py.

    python3 tools/mock_upstreams.py 9100

Then start the backend with (see tools/dev.sh):

    APP_LIVE_MOCK=http://127.0.0.1:9100
    APP_JOLPICA_URL=http://127.0.0.1:9100/jolpica
    APP_GOOGLE_AUTH_URL=http://127.0.0.1:9100/google/auth
    APP_GOOGLE_TOKEN_URL=http://127.0.0.1:9100/google/token
    APP_GOOGLE_API_BASE=http://127.0.0.1:9100/google/api
    APP_YOUTUBE_FEED_URL=http://127.0.0.1:9100/youtube
    APP_GO2RTC_URL=http://127.0.0.1:9100/go2rtc
    APP_YAHOO_SEARCH_URL=http://127.0.0.1:9100/yahoo/search
    APP_YAHOO_CHART_URL=http://127.0.0.1:9100/yahoo/chart

and in Admin → Opsætning the addresses http://127.0.0.1:9100/familylog (any read key
that starts with flk_) and http://127.0.0.1:9100/music.
"""
from __future__ import annotations

import base64
import hashlib
import json
import math
import select
import socket
import struct
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlencode, urlparse
from zoneinfo import ZoneInfo

CPH = ZoneInfo("Europe/Copenhagen")


def now() -> datetime:
    return datetime.now(timezone.utc)


def ms(dt: datetime) -> int:
    return int(dt.timestamp() * 1000)


# ---- go2rtc ----------------------------------------------------------------------

CAMERA_PICTURE = base64.b64decode(
    "/9j/4AAQSkZJRgABAgAAAQABAAD//gAQTGF2YzYwLjMxLjEwMgD/2wBDAAgYGBwYHCEhISEhISckJygoKCcnJyco"
    "KCgrKyszMzMrKysoKCsrMDAzMzc5NzQ0MzQ5OTw8PEhIRUVUVFdnZ3z/xABWAAEBAQEBAQAAAAAAAAAAAAADAAEE"
    "AgcBAQEBAQEBAQAAAAAAAAAAAAIAAQMFBgQQAQEAAAAAAAAAAAAAAAAAAAABEQEAAAAAAAAAAAAAAAAAAAAA/8AA"
    "EQgANgBgAwESAAISAAMSAP/aAAwDAQACEQMRAD8A+TwkfrJ+QTwsNoiaFhkLDQsMgYaFhkImhYZCJ4SGQieEhtET"
    "R6Nosakkkkkkkkny2Ej5snuieEhkInhIZCw8JDIGHhYZCJoWGQiaFhEImj2ZCx6STEkkkkkkkkk+awsfPk9oTwkM"
    "hE8JDIWHhIZAw8JDaDDwkMhE8JDIRe01MSSSSSSSSSSSST59Gx4aeunVGx1TmnVGx1TmnVGx1TmnVGx0a5p1RsdG"
    "gx0NNAkkkkkkkkkkkkkkkn//2Q==")
STREAMS: dict[str, str] = {}
RADAR_TILE = base64.b64decode(        # one see-through pixel
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII=")


# ---- Yahoo Finance ---------------------------------------------------------------

LISTINGS = {"DK0000000001": ("EKS.CO", "DKK", 300.0), "IE0000000001": ("FOND.DE", "EUR", 40.0)}


def yahoo_chart(symbol: str) -> dict:
    """A month of closes, wandering a little, as Yahoo's chart answers."""
    listing = next((v for v in LISTINGS.values() if v[0] == symbol), (symbol, "DKK", 7.46))
    start = now().replace(hour=12, minute=0, second=0, microsecond=0) - timedelta(days=30)
    days = [start + timedelta(days=i) for i in range(31)]
    closes = [round(listing[2] * (1 + .02 * math.sin(i / 3)), 3) for i in range(31)]
    return {"chart": {"result": [{"meta": {"currency": listing[1], "gmtoffset": 3600},
                                  "timestamp": [int(d.timestamp()) for d in days],
                                  "indicators": {"quote": [{"close": closes}]}}]}}


# ---- FamilyLog: what the dashboard reads with a read key ---------------------------

DINNERS = {0: ("Lasagne", 45, "Pasta"), 1: ("Fiskefrikadeller", 30, "Fisk"), 3: ("Boller i karry", 40, "Kød"),
           4: ("Pizza", 60, "Bagt"), 6: ("Suppe med brød", 35, "Suppe")}


def madplan_week(start: str) -> dict:
    """The week around `start`, Monday to Sunday, as FamilyLog 0.7.1 sends it. The
    dinners follow the weekday; a Wednesday has only a note, a Saturday nothing."""
    first = datetime.strptime(start, "%Y-%m-%d").date()
    monday = first - timedelta(days=first.weekday())
    days = []
    for i in range(7):
        dinner = DINNERS.get(i)
        days.append({"day": (monday + timedelta(days=i)).isoformat(), "weekday": i, "by": "Mor" if dinner else None,
                     "dish": {"id": i + 1, "name": dinner[0], "minutes": dinner[1], "category": dinner[2]} if dinner else None,
                     "text": "Rester fra i går" if i == 2 else "", "note": "Mormor kommer" if i == 4 else ""})
    return {"start": monday.isoformat(), "end": (monday + timedelta(days=6)).isoformat(),
            "today": now().astimezone(CPH).date().isoformat(), "days": days, "persons": 4, "frida": False}


def familylog(path: str, query: dict) -> tuple[object, int]:
    if path == "/api/read/me":
        return {"id": 1, "username": "soren", "name": "Søren"}, 200
    if path == "/api/okonomi/state":
        return {"access": True}, 200
    if path == "/api/okonomi/overview":
        return {"spent": 4321.5, "income": 0, "count": 12, "categories": [
            {"name": "Dagligvarer", "spent": 2100.0}, {"name": "Transport", "spent": 900.0}]}, 200
    if path == "/api/fm/me/reviews":
        return [], 200
    if path == "/api/dagbog/person":
        return {"entries": [], "more": False}, 200
    if path == "/api/madplan/week":
        return madplan_week(query.get("start", [now().astimezone(CPH).date().isoformat()])[0]), 200
    return {"error": "not found"}, 404


# ---- Y2KMusicServer: the house radio --------------------------------------------------

SONGS = [(101, "Eksempelsang", "Eksempelbandet", 214.0), (102, "En anden sang", "Nogen", 187.0),
         (103, "Den tredje", "Andre", 201.0), (104, "Ønsket af Mor", "Hvem som helst", 176.0)]
MUSIC_LISTS = [(1, "Morgenradio", 4), (2, "Fest", 30), (3, "Rolig aften", 10)]
SPEAKERS = [("stue-1", "Stue", "Nest Audio", True), ("kokken-1", "Køkken", "Nest Mini", True),
            ("naboen-1", "Naboens", "Chromecast", False)]
RADIO = {"started": time.time(), "playing": True, "paused": False, "trim": 80, "selected": [], "casting": set(),
         "now": None, "cued": None, "queued": [], "youtube": True,
         "mp3": True,                           # False: a server without libmp3lame, which answers 503
         "stalled": False}                      # True: its broadcast stands still, the WAV's header alone
# The WAV the server sends the speakers: a header of unknown length, then PCM, 44.1 kHz stereo.
WAV_HEAD = (b"RIFF" + struct.pack("<I", 0xFFFFFFFF) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 2, 44100, 176400, 4, 16)
            + b"data" + struct.pack("<I", 0xFFFFFFFF))
SILENCE = b"\xff\xfb\x90\x64" + bytes(413)        # one MPEG-1 Layer III frame of silence: 26 ms
# The library: the radio's own four, a party playlist to scroll through, and a quiet one.
LIBRARY = SONGS + [(200 + n, f"Festsang {n}", "Festbandet", 180.0 + n) for n in range(1, 31)] \
    + [(300 + n, f"Rolig sang {n}", "Stille Stemmer", 200.0 + n) for n in range(1, 11)]
PLAYLIST_SONGS = {1: [101, 102, 103, 104], 2: [200 + n for n in range(1, 31)], 3: [300 + n for n in range(1, 11)]}
TUBE: dict[str, tuple] = {}             # what YouTube search found: id -> (title, artist, seconds)
DOWNLOADS: list[dict] = []


def song(track_id: int):
    return next((s for s in LIBRARY if s[0] == track_id), None)


def song_item(s: tuple) -> dict:
    return {"id": s[0], "title": s[1], "artist": s[2], "album": "Eksempelalbum", "type": "MP3", "durationSec": s[3]}


def music_search(query: dict) -> dict:
    take = int(query.get("take", ["6"])[0])
    if "playlist" in query:
        found = [song(i) for i in PLAYLIST_SONGS.get(int(query["playlist"][0]), [])]
        return {"items": [song_item(s) for s in found if s][:take]}
    words = query.get("q", [""])[0].lower().split()
    text = lambda s: f"{s[1]} {s[2]}".lower()        # noqa: E731
    hits = [s for s in LIBRARY if all(w in text(s) for w in words)]
    loose = None
    if not hits and words:                        # the server's own fallback: the word with most hits
        best = max(words, key=lambda w: sum(w in text(s) for s in LIBRARY))
        hits = [s for s in LIBRARY if best in text(s)]
        loose = best if hits else None
    return {"items": [song_item(s) for s in hits[:take]], "total": len(hits), "capped": len(hits) > take,
            "albums": [], "fallbackQuery": loose}


def tube_search(query: dict) -> tuple[object, int]:
    if not RADIO["youtube"]:
        return {"error": "YouTube integration is off. Enable it in Settings."}, 403
    time.sleep(0.8)                               # yt-dlp takes a moment
    words = query.get("q", [""])[0].strip() or "Ukendt"
    found = []
    for n in range(1, 4):
        vid = f"MockTube{n:03d}"
        TUBE[vid] = (f"{words.title()} {n}", "YouTube-kunstner", 190.0 + n)
        found.append({"id": vid, "title": TUBE[vid][0], "artist": TUBE[vid][1], "durationSec": TUBE[vid][2],
                      "url": f"https://www.youtube.com/watch?v={vid}"})
    return found, 200


def tube_track(vid: str, base: int) -> int:
    """A YouTube song in the library from now on, under an id of its own."""
    title, artist, seconds = TUBE.get(vid, ("YouTube-sang", "YouTube-kunstner", 200.0))
    track_id = base + int(vid[-3:])
    if not song(track_id):
        LIBRARY.append((track_id, title, artist, seconds))
    return track_id


def download_jobs() -> list:
    """The download queue, as it gets on: a few seconds per song."""
    jobs = []
    for job in DOWNLOADS:
        age = time.time() - job["at"]
        state = "queued" if age < 1 else "downloading" if age < 4 else "indexing" if age < 5 else "done"
        track = tube_track(job["videoId"], 600) if state == "done" else None
        jobs.append({"id": job["id"], "videoId": job["videoId"], "title": job["title"], "artist": "YouTube-kunstner",
                     "state": state, "percent": min(100.0, max(0.0, (age - 1) / 3 * 100)), "message": None,
                     "trackId": track, "filePath": f"C:\\Music\\YouTube\\{job['title']}.mp3" if track else None})
    return list(reversed(jobs))


def radio_now() -> tuple[int, float]:
    """Which song plays, and how far into it: the list over and over from the start."""
    total = sum(song[3] for song in SONGS)
    at = (time.time() - RADIO["started"]) % total
    for index, song in enumerate(SONGS):
        if at < song[3]:
            return index, at
        at -= song[3]
    return 0, 0.0


def music_state() -> dict:
    index, at = radio_now()
    playing = SONGS[index]
    picked = RADIO["now"]                       # a song played now from the dashboard, until it ends
    if picked and time.time() - picked[1] < picked[0][3]:
        playing, at = picked[0], time.time() - picked[1]
    scheduled = {1}
    feed = set(RADIO["selected"]) or scheduled
    upcoming = [SONGS[(index + i) % len(SONGS)] for i in (1, 2, 3)]
    return {
        "playing": RADIO["playing"], "trackId": playing[0], "title": playing[1], "artist": playing[2], "positionSec": round(at, 1),
        "durationSec": playing[3], "crossfading": False, "duckGain": 1.0, "ducked": False, "fadePaused": RADIO["paused"],
        "duckLevelPercent": 30, "trimPercent": RADIO["trim"], "fadeSeconds": 3.0,
        "upcoming": [{"id": n, "trackId": s[0], "title": s[1], "artist": s[2], "durationSec": s[3],
                      "source": 2 if s[0] == 104 else 1 if RADIO["selected"] else 0, "addedBy": "Mor" if s[0] == 104 else None}
                     for n, s in enumerate(upcoming)],
        "playlists": [{"id": i, "name": name, "feed": i in feed, "scheduledNow": i in scheduled, "trackCount": count}
                      for i, name, count in MUSIC_LISTS],
    }


def cast_devices() -> list:
    return [{"id": i, "name": name, "model": model, "host": "192.0.2.50", "port": 8009, "allowed": allowed,
             "guestAllowed": False, "online": True, "casting": i in RADIO["casting"]} for i, name, model, allowed in SPEAKERS]


def music_post(path: str, body: dict, query: dict) -> tuple[object, int]:
    track_id = int(query.get("trackId", ["0"])[0] or 0)
    if path == "/__mock":                       # the walk plays a server on Linux with this
        RADIO["mp3"] = bool(body.get("mp3", True))
        RADIO["stalled"] = bool(body.get("stalled", False))
        return {"mp3": RADIO["mp3"], "stalled": RADIO["stalled"]}, 200
    if path.startswith("/api/dj/queue/"):
        picked = song(int(path.rsplit("/", 1)[1]))
        if not picked:
            return {"ok": False, "error": "NotFound"}, 422
        RADIO["queued"].append(picked[0])
        return {"ok": True}, 200
    if path in ("/api/admin/playback/cue-b", "/api/admin/playback/load"):
        if not song(track_id):
            return {"error": "track not found", "trackId": track_id}, 404
        RADIO["cued"] = track_id
        return {"state": 1}, 200
    if path in ("/api/admin/playback/crossfade", "/api/admin/playback/play"):
        if RADIO["cued"]:
            RADIO["now"] = (song(RADIO["cued"]), time.time())
            RADIO["cued"] = None
        RADIO["playing"], RADIO["paused"] = True, False
        return {"state": 1}, 200
    if path == "/api/admin/integrations/youtube/fetch":
        if not RADIO["youtube"]:
            return {"error": "YouTube integration is off. Enable it in Settings."}, 403
        vid = str(body.get("videoId") or "")
        time.sleep(1.5)                           # the download
        title, artist, seconds = TUBE.get(vid, ("YouTube-sang", "YouTube-kunstner", 200.0))
        return {"ok": True, "trackId": tube_track(vid, 500), "title": title, "artist": artist, "durationSec": seconds,
                "alreadyCached": False, "error": None}, 200
    if path == "/api/admin/integrations/youtube/downloads":
        vid = str(body.get("urls") or "").rsplit("v=", 1)[-1]
        DOWNLOADS.append({"id": len(DOWNLOADS) + 1, "videoId": vid, "title": TUBE.get(vid, ("YouTube-sang",))[0], "at": time.time()})
        return {"queued": 1, "warning": None, "jobs": download_jobs()}, 200
    if path == "/api/dj/selection":
        RADIO["selected"] = [i for i in body.get("playlistIds") or [] if isinstance(i, int)]
        return {"selected": RADIO["selected"], "swapInSec": 5}, 200
    if path == "/api/dj/play":
        RADIO["playing"] = True
        return {"state": "Playing"}, 200
    if path == "/api/dj/fade-pause":
        RADIO["paused"] = bool(body.get("on"))
        return {"fadePaused": RADIO["paused"]}, 200
    if path == "/api/dj/next":
        index, at = radio_now()
        RADIO["started"] -= SONGS[index][3] - at
        return {"ok": True}, 200
    if path == "/api/dj/trim":
        RADIO["trim"] = int(body.get("percent") or 100)
        return {"trimPercent": RADIO["trim"]}, 200
    if path == "/api/admin/cast/discover":
        return {"devices": cast_devices()}, 200
    if path.startswith("/api/admin/cast/"):
        speaker, _, action = path.removeprefix("/api/admin/cast/").partition("/")
        known = {i: allowed for i, _n, _m, allowed in SPEAKERS}
        if speaker not in known:
            return {"error": "Unknown speaker."}, 404
        if not known[speaker]:
            return {"ok": False, "error": f"Speaker '{speaker}' is not allowed to be used."}, 422
        (RADIO["casting"].add if action == "play" else RADIO["casting"].discard)(speaker)
        return {"ok": True, "message": "ok", "devices": cast_devices()}, 200
    return {"error": "not found"}, 404


# ---- the live sources, each in its own shape --------------------------------------

def stamp(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%S")


def danish(dt: datetime, fmt: str) -> str:
    return dt.astimezone(CPH).strftime(fmt)


def energy_now() -> dict:
    return {"records": [{"Minutes1UTC": stamp(now()), "OffshoreWindPower": 1240.5, "OnshoreWindPower": 900.2, "SolarPower": 12.0,
                         "ProductionGe100MW": 610.0, "ProductionLt100MW": 220.0, "CO2Emission": 118.0, "Exchange_Sum": -310.0,
                         "Exchange_DK1_DE": -410.0, "Exchange_DK1_NO": 320.0, "Exchange_DK1_SE": 150.0, "Exchange_DK1_NL": -220.0,
                         "Exchange_DK1_GB": 0.0, "Exchange_GreatBelt": 200.0, "Exchange_DK2_DE": -180.0, "Exchange_DK2_SE": 90.0}]}


def day_ahead(query: dict | None = None) -> dict:
    """The day-ahead prices quarter by quarter: around now, or between two dates when asked
    for a stretch of the past (Bilregnskab's half year back), a little dearer in winter."""
    asked = (query or {}).get("start", ["now"])[0]
    if asked[:1].isdigit():
        start = datetime.fromisoformat(asked).replace(tzinfo=CPH)
        count = 4 * 24 * (datetime.fromisoformat(query["end"][0]).replace(tzinfo=CPH) - start).days
    else:
        start, count = now().astimezone(CPH).replace(minute=0, second=0, microsecond=0) - timedelta(hours=2), 4 * 42
    records = []
    for i in range(count):
        at = (start.astimezone(timezone.utc) + timedelta(minutes=15 * i)).astimezone(CPH)
        hour = at.hour + at.minute / 60
        season = .12 * math.cos((at.timetuple().tm_yday - 15) / 365 * 2 * math.pi) + .05 * math.sin(at.toordinal() / 3)
        value = .62 + season + .44 * math.sin((hour - 12) / 24 * 2 * math.pi) ** 2 + .34 * math.exp(-((hour - 18) ** 2) / 6)
        records.append({"TimeUTC": stamp(at.astimezone(timezone.utc)), "TimeDK": stamp(at.replace(tzinfo=None)), "PriceArea": "DK1",
                        "DayAheadPriceDKK": round(value * 1000, 1)})
    return {"records": records}


def elspot_prices(query: dict) -> dict:
    """Energi Data Service's Elspotprices, by the hour, as it has them until 30 September 2025."""
    start = datetime.fromisoformat(query["start"][0]).replace(tzinfo=CPH)
    stop = min(datetime.fromisoformat(query["end"][0]).replace(tzinfo=CPH), datetime(2025, 10, 1, tzinfo=CPH))
    records, at = [], start.astimezone(timezone.utc)
    while at < stop:
        local = at.astimezone(CPH)
        value = .55 + .1 * math.cos((local.timetuple().tm_yday - 15) / 365 * 2 * math.pi) + .35 * math.exp(-((local.hour - 18) ** 2) / 6)
        records.append({"HourUTC": stamp(at), "HourDK": stamp(local.replace(tzinfo=None)), "PriceArea": "DK1",
                        "SpotPriceDKK": round(value * 1000, 2), "SpotPriceEUR": round(value * 134, 2)})
        at += timedelta(hours=1)
    return {"total": len(records), "records": records}


def open_meteo_archive(query: dict) -> dict:
    """Open-Meteo's archive: the hours from one date to another, with the seasons."""
    first = datetime.fromisoformat(query["start_date"][0])
    count = 24 * ((datetime.fromisoformat(query["end_date"][0]) - first).days + 1)
    hours = [first + timedelta(hours=i) for i in range(count)]
    temp = [round(9 + 7.5 * math.cos((h.timetuple().tm_yday - 205) / 365 * 2 * math.pi) + 3.5 * math.sin((h.hour - 9) / 24 * 2 * math.pi)
                  + 2.5 * math.sin(h.toordinal() / 2.3), 1) for h in hours]
    rain = [max(0.0, round(1.2 * math.sin(i / 7) - .6, 1)) for i in range(count)]
    return {"latitude": 56.0, "longitude": 10.0, "timezone": "Europe/Copenhagen",
            "hourly": {"time": [h.strftime("%Y-%m-%dT%H:%M") for h in hours], "temperature_2m": temp, "precipitation": rain,
                       "snowfall": [round(r * .7, 1) if t < 0 else 0.0 for r, t in zip(rain, temp)]}}


def bulletin_xlsx() -> bytes:
    """The European Commission's Weekly Oil Bulletin's price history, as much of its shape
    as Bilregnskab reads: the sheet "Prices with taxes" among others, a row a week newest
    first from the Monday last published (on Thursdays), dates as day numbers, Denmark's
    krone rate in euro and its prices in euro per 1000 litres between other countries'."""
    import io
    import zipfile
    rate = 0.13405
    newest = (now().astimezone(CPH) - timedelta(days=3)).date()
    newest -= timedelta(days=newest.weekday())
    heads = ["Consumer prices of petroleum products inclusive of duties and taxes", "CTR", "EU_price_with_tax_euro95",
             "EU_price_with_tax_diesel", "CTR", "DK_exchange_rate", "DK_price_with_tax_euro95", "DK_price_with_tax_diesel",
             "DK_price_with_tax_heating_oil", "CTR", "SE_exchange_rate", "SE_price_with_tax_euro95"]
    strings = [*heads, "Euro-super 95  (I)", "1000 l", "Date", "EU_", "DK_", "SE_", "Notes:"]
    s = {text: i for i, text in enumerate(dict.fromkeys(strings))}
    letters = [chr(65 + i) for i in range(len(heads))]

    def text(ref: str, value: str) -> str:
        return f'<c r="{ref}" t="s"><v>{s[value]}</v></c>'

    def number(ref: str, value: float) -> str:
        return f'<c r="{ref}" s="1"><v>{value}</v></c>'

    rows = [f'<row r="1">{"".join(text(f"{c}1", h) for c, h in zip(letters, heads))}</row>',
            f'<row r="2">{text("G2", "Euro-super 95  (I)")}</row>',
            f'<row r="3">{text("A3", "Date")}{text("G3", "1000 l")}{text("H3", "1000 l")}</row>']
    for week in range(320):
        monday = newest - timedelta(days=7 * week)
        petrol = 14.2 + .6 * math.sin(week / 4) - week * .01
        diesel = 13.1 + .5 * math.sin(week / 5 + 1)
        r = 4 + week
        rows.append(f'<row r="{r}">{number(f"A{r}", (monday - datetime(1899, 12, 30).date()).days)}{text(f"B{r}", "EU_")}'
                    f'{number(f"C{r}", 1810.5)}{text(f"E{r}", "DK_")}{number(f"F{r}", rate)}'
                    f'{number(f"G{r}", round(petrol * rate * 1000, 4))}{number(f"H{r}", round(diesel * rate * 1000, 4))}'
                    f'{text(f"J{r}", "SE_")}{number(f"K{r}", 0.0903)}{number(f"L{r}", 1408.2)}</row>')
    rows.append(f'<row r="{4 + 322}">{text(f"A{4 + 322}", "Notes:")}</row>')
    main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    sheet = '<worksheet xmlns="{}"><sheetData>{}</sheetData></worksheet>'
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as book:
        book.writestr("[Content_Types].xml", '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                      '<Default Extension="xml" ContentType="application/xml"/></Types>')
        book.writestr("xl/workbook.xml", f'<workbook xmlns="{main}" xmlns:r="{rel}"><sheets>'
                      '<sheet name="Consumption" sheetId="1" r:id="rId3"/><sheet name="Prices with taxes" sheetId="2" r:id="rId1"/>'
                      '</sheets></workbook>')
        book.writestr("xl/_rels/workbook.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                      f'<Relationship Id="rId3" Type="{rel}/worksheet" Target="worksheets/sheet3.xml"/>'
                      f'<Relationship Id="rId1" Type="{rel}/worksheet" Target="worksheets/sheet1.xml"/></Relationships>')
        book.writestr("xl/sharedStrings.xml", f'<sst xmlns="{main}">{"".join(f"<si><t>{t}</t></si>" for t in s)}</sst>')
        book.writestr("xl/worksheets/sheet1.xml", sheet.format(main, "".join(rows)))
        book.writestr("xl/worksheets/sheet3.xml", sheet.format(main, f'<row r="1">{text("A1", "Date")}</row>'))
    return out.getvalue()


def open_meteo(query: dict | None = None) -> dict:
    past = int((query or {}).get("past_days", ["0"])[0])
    ahead = int((query or {}).get("forecast_days", ["3"])[0])
    base = now().astimezone(CPH).replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=past)
    count = 24 * max(1, past + ahead) if past else 72
    hours = [base + timedelta(hours=i) for i in range(count)]
    temp = [round(7.5 + 3.2 * math.sin((h.hour - 9) / 24 * 2 * math.pi) - i * .03, 1) for i, h in enumerate(hours)]
    rain = [max(0.0, round(1.4 * math.sin(i / 5) - .55, 1)) for i in range(count)]
    quarter = now().astimezone(CPH).replace(minute=0, second=0, microsecond=0)
    quarters = [quarter + timedelta(minutes=15 * i) for i in range(24)]
    days = [base + timedelta(days=i) for i in range(3)]
    return {"latitude": 56.0, "longitude": 10.0, "elevation": 30,
            "current": {"temperature_2m": 8.4, "apparent_temperature": 5.9, "weather_code": 61, "cloud_cover": 80, "pressure_msl": 1012,
                        "wind_speed_10m": 6.2, "wind_gusts_10m": 11.4, "wind_direction_10m": 250, "is_day": 1},
            "minutely_15": {"time": [q.strftime("%Y-%m-%dT%H:%M") for q in quarters], "precipitation": [0.1 * (i % 5) for i in range(24)],
                            "weather_code": [61] * 24},
            "hourly": {"time": [h.strftime("%Y-%m-%dT%H:%M") for h in hours], "temperature_2m": temp, "precipitation": rain,
                       "snowfall": [0.0] * count, "precipitation_probability": [40] * count, "weather_code": [61 if r else 3 for r in rain]},
            "daily": {"time": [d.strftime("%Y-%m-%d") for d in days], "weather_code": [61] * 3, "temperature_2m_max": [10.2, 9.2, 8.2],
                      "temperature_2m_min": [4.1, 3.1, 2.1], "precipitation_sum": [3.2, 4.2, 5.2], "precipitation_probability_max": [60] * 3,
                      "sunrise": [(d + timedelta(hours=7, minutes=38)).strftime("%Y-%m-%dT%H:%M") for d in days],
                      "sunset": [(d + timedelta(hours=16, minutes=24)).strftime("%Y-%m-%dT%H:%M") for d in days]}}


# ---- Bilregnskab: OK's pump prices and the grid's tariffs ----

def ok_fuel() -> dict:
    stations = [("Eksempelvej", "1", "6000", "Eksempelby", 55.49, 9.47), ("Prøvegade", "12", "7000", "Prøveby", 55.57, 9.75)]
    return {"items": [{"facility_number": 1000 + i, "street": street, "house_number": number, "postal_code": code, "city": city,
                       "coordinates": {"latitude": lat, "longitude": lon}, "last_updated_time": stamp(now()),
                       "prices": [{"product_name": "Blyfri 95", "price": 13.49}, {"product_name": "Svovlfri Diesel", "price": 12.29},
                                  {"product_name": "Oktan 100", "price": 14.49}]}
                      for i, (street, number, code, city, lat, lon) in enumerate(stations)]}


MOCK_GRID = [("Eksempel Net A/S", "5790000000001", "C", "Nettarif C", (0.09, 0.26, 0.79)),
             ("Andet Eksempel Net A/S", "5790000000002", "NT-C", "Nettarif C time", (0.04, 0.13, 0.39))]


def pricelist(query: dict) -> dict:
    """DatahubPricelist: the list of household tariffs when asked for columns, otherwise the
    tariffs' prices hour by hour and Energinet's charges."""
    year = now().astimezone(CPH).year
    since, until = f"{year - 6}-01-01T00:00:00", f"{year + 1}-04-01T00:00:00"     # far enough back for any backfill
    rows = []
    for owner, gln, code, note, (night, day, peak) in MOCK_GRID:
        hours = {f"Price{h + 1}": night if h < 6 else peak if 17 <= h < 21 else day for h in range(24)}
        rows.append({"ChargeOwner": owner, "GLN_Number": gln, "ChargeType": "D03", "ChargeTypeCode": code, "Note": note,
                     "ValidFrom": since, "ValidTo": until, **hours})
        rows.append({"ChargeOwner": owner, "GLN_Number": gln, "ChargeType": "D03", "ChargeTypeCode": f"{code}-P",
                     "Note": "Nettarif C Produktion", "ValidFrom": since, "ValidTo": until, "Price1": 0.01})
    for back in range(7):                     # a row a year, as Energinet has them; the tax on power was high until 2026
        first = year - back
        for code, note, price in (("40000", "Transmissions nettarif", 0.043), ("41000", "Systemtarif", 0.072),
                                  ("EA-001", "Elafgift", 0.008 if first >= 2026 else 0.72)):
            rows.append({"ChargeOwner": None, "GLN_Number": "5790000432752", "ChargeType": "D03", "ChargeTypeCode": code, "Note": note,
                         "ValidFrom": f"{first}-01-01T00:00:00", "ValidTo": f"{first + 1}-01-01T00:00:00", "Price1": price})
    if "columns" in query:
        keep = query["columns"][0].split(",")
        rows = [{k: r.get(k) for k in keep} for r in rows]
    return {"total": len(rows), "records": rows}


def alarms_page(page: int) -> str:
    rows = [(6, "Eksempel Brand", "Eksempelby", "Eksempel: ild i container"), (41, "Eksempel Brand", "Fjernby", "Eksempel: automatisk brandalarm")]
    cells = "".join(f"<tr><td>{danish(now() - timedelta(minutes=age), '%d-%m-%Y %H:%M')}</td><td>{who}     Station  {station}</td><td>{message}</td></tr>"
                    for age, who, station, message in rows)
    return f"<html><body><table><tr><th>Tidspunkt</th></tr>{cells if page == 1 else ''}</table></body></html>"


def politi() -> str:
    t = now() - timedelta(minutes=18)
    return ('<?xml version="1.0"?><rss version="2.0"><channel>'
            f"<item><title>Eksempel: færdselsuheld på motorvejen</title><link>https://via.ritzau.dk/pressemeddelelse/1?x=1</link>"
            f"<pubDate>{t.strftime('%a, %d %b %Y %H:%M:%S +0000')}</pubDate></item></channel></rss>")


def traffic_events() -> list:
    def event(id_, kind, title, header, lat, lon, modified, begin, subtype=""):
        return {"type": "Feature", "geometry": {"type": "Point", "coordinates": [lon, lat]},
                "properties": {"featureId": id_, "title": title, "header": header, "description": "<p>Eksempel på en tekst.</p>",
                               "TrafficMan2_Type": f"x.{kind}", "subtype": subtype, "kommune": "Eksempel", "duplicate": "false",
                               "suspended": "false", "future": "false", "visible": "true", "lastModifiedString": stamp(modified),
                               "beginPeriod": danish(begin, "%d-%m-%Y kl. %H:%M"), "lastModified": danish(modified, "%d-%m-%Y kl. %H:%M")}}
    t = now()
    return [{"layerName": "events", "features": [
        event("t1", "Accident", "Eksempel: uheld på E45", "E45 sydgående - Eksempel: uheld mellem to frakørsler", 56.1, 9.95,
              t - timedelta(minutes=11), t - timedelta(minutes=30), "blocking"),
        event("t2", "Roadworks", "Eksempel: vejarbejde ved Kolding", "Eksempel: vejarbejde", 55.5, 9.45, t - timedelta(hours=2), t - timedelta(days=2)),
        event("t3", "Roadworks", "Eksempel: gammelt vejarbejde", "Eksempel: for gammelt til kortet", 56.2, 9.75, t - timedelta(hours=9), t - timedelta(days=2)),
    ]}]


def aircraft() -> dict:
    return {"ac": [
        {"hex": "aaa001", "flight": "EKS123  ", "r": "OY-EKS", "t": "B738", "desc": "BOEING 737-800", "ownOp": "Eksempel Air", "category": "A3",
         "lat": 55.4, "lon": 10.4, "alt_baro": 35000, "gs": 440, "track": 90, "baro_rate": 0, "squawk": "1234", "seen_pos": 1.2, "dbFlags": 0},
        {"hex": "aaa002", "flight": "HRN77", "r": "ZZ000", "t": "F16", "desc": "LOCKHEED MARTIN F-16C", "category": "A6",
         "lat": 56.6, "lon": 9.1, "alt_baro": 21000, "gs": 410, "track": 300, "seen_pos": 0.4, "dbFlags": 1},
        {"hex": "aaa003", "flight": "EKS9", "t": "A20N", "lat": 55.595, "lon": 12.665, "alt_baro": "ground", "gs": 0, "track": 10, "dbFlags": 0},
        {"hex": "bbb001", "t": "TWR", "lat": 55.0, "lon": 10.0, "alt_baro": "ground", "dbFlags": 0},
    ]}


def ships_messages() -> list:
    return [
        {"MessageType": "ShipStaticData", "MetaData": {"MMSI": 219000001},
         "Message": {"ShipStaticData": {"Name": "EKSEMPEL      ", "Type": 70, "Destination": "AARHUS", "ImoNumber": 9000001, "CallSign": "OXEK",
                                        "Dimension": {"A": 90, "B": 20, "C": 10, "D": 8}, "MaximumStaticDraught": 6.2,
                                        "Eta": {"Month": 11, "Day": 7, "Hour": 8, "Minute": 30}}}},
        {"MessageType": "PositionReport", "MetaData": {"MMSI": 219000001, "ShipName": "EKSEMPEL", "latitude": 56.3, "longitude": 11.2},
         "Message": {"PositionReport": {"Cog": 120.0, "Sog": 11.5, "TrueHeading": 118, "NavigationalStatus": 0, "RateOfTurn": 0}}},
        {"MessageType": "PositionReport", "MetaData": {"MMSI": 111219001, "ShipName": "RESCUE 1", "latitude": 55.0, "longitude": 8.2},
         "Message": {"PositionReport": {"Cog": 10.0, "Sog": 90.0, "TrueHeading": 511, "NavigationalStatus": 15, "RateOfTurn": -128}}},
    ]


def trains() -> dict:
    return {"JourneyPosList": {"Journey": [
        {"id": "tog1", "name": "IC 123", "lat": 55.4, "lon": 9.6, "dirTxt": "Eksempelby", "delay": 3, "Product": {"catOutS": "IC", "operator": "DSB"}},
        {"id": "tog2", "name": "S-tog A", "lat": 55.7, "lon": 12.5, "dirTxt": "Hundested", "Product": [{"catOutS": "S", "operator": "DSB"}]},
    ]}}


def autobahn(service: str) -> dict:
    if service == "warning":
        return {"warning": [{"identifier": "ab1", "title": "A7 | Eksempel", "subtitle": "Flensburg -> Hamburg", "description": ["Eksempel:", "stau"],
                             "isBlocked": "false", "future": False, "startTimestamp": stamp(now() - timedelta(hours=1)) + "+0100",
                             "coordinate": {"lat": "54.40", "long": "9.60"}}]}
    if service == "webcam":
        return {"webcam": [{"identifier": "cam1", "title": "A7 | Kamera", "subtitle": "Rader", "imageurl": "http://127.0.0.1:9100/picture.jpg",
                            "linkurl": "https://example.com/cam", "coordinate": {"lat": "54.30", "long": "9.70"}}]}
    return {service: []}


def windy_list() -> dict:
    return {"total": 1, "webcams": [{"webcamId": 1000, "title": "Eksempel havn", "status": "active", "location": {"latitude": 57.04, "longitude": 9.92, "city": "Eksempelby", "country": "Danmark"},
                                     "urls": {"detail": "https://example.com/windy"}, "player": {}}]}


def rainviewer() -> dict:
    t = int(now().timestamp()) // 600 * 600
    return {"host": "http://127.0.0.1:9100/rainviewer", "radar": {"past": [{"time": t - 600, "path": "/v2/radar/eks1"}, {"time": t, "path": "/v2/radar/eks2"}], "nowcast": []}}


def lightning_data() -> dict:
    t = stamp(now() - timedelta(minutes=9)) + "Z"
    return {"features": [{"geometry": {"type": "Point", "coordinates": [8.9, 55.2]}, "properties": {"observed": t, "type": "0", "amp": -12.5}}]}


def dmi(api: str, collection: str, query: dict) -> dict:
    if collection == "station":
        names = {"metObs": ("06060", "Eksempel Flyveplads"), "oceanObs": ("20002", "Eksempel Havn")}[api]
        return {"features": [{"properties": {"stationId": names[0], "name": names[1]}}]}
    t = stamp(now() - timedelta(minutes=5)) + "Z"
    if api == "oceanObs":
        return {"features": [{"geometry": {"coordinates": [8.45, 55.47]}, "properties": {"stationId": "20002", "observed": t, "value": 104.0}}]}
    value = {"wind_speed": 9.4, "wind_dir": 250, "wind_max": 14.1, "temp_dry": 7.2}[query["parameterId"][0]]
    return {"features": [{"geometry": {"coordinates": [9.1, 56.3]}, "properties": {"stationId": "06060", "observed": t, "value": value}}]}


def niord() -> list:
    return [{"id": "n1", "shortId": "NW-1-26", "messageSeries": {"seriesId": "dma-nw"}, "publishDateFrom": ms(now() - timedelta(hours=1)),
             "descs": [{"lang": "da", "title": "Eksempel: lystønde slukket"}], "areas": [{"descs": [{"lang": "da", "name": "Østersøen"}]}],
             "parts": [{"descs": [{"lang": "da", "details": "<p>Eksempel på en advarsel.</p>"}],
                        "geometry": {"features": [{"geometry": {"type": "Point", "coordinates": [11.8, 54.8]}}]}}]},
            {"id": "n2", "shortId": "FE-2-26", "messageSeries": {"seriesId": "dma-fe"}, "publishDateFrom": ms(now() - timedelta(hours=2)),
             "descs": [{"lang": "da", "title": "Eksempel: skydeøvelse"}],
             "parts": [{"geometry": {"features": [{"geometry": {"type": "Polygon", "coordinates": [[[8.3, 56.4], [8.0, 56.4], [8.0, 56.2], [8.3, 56.2], [8.3, 56.4]]]}}]}}]}]


AIRPORTS = ("id,ident,type,name,latitude_deg,longitude_deg,elevation_ft,iso_country,municipality,scheduled_service,gps_code,iata_code,home_link,wikipedia_link\n"
            "1,EKXX,large_airport,Eksempel Lufthavn,55.62,12.65,17,DK,Eksempelby,yes,EKXX,EKS,https://example.com/,\n"
            "2,EK99,small_airport,Lille Flyveplads,56.0,9.5,100,DK,,no,EK99,,,\n"
            "3,EGXX,large_airport,Udenfor,51.0,0.0,10,GB,,yes,EGXX,,,\n")
RUNWAYS = "airport_ref,le_ident,he_ident,length_ft,width_ft,surface,lighted,closed\n1,04,22,11000,150,ASP,1,0\n"
FREQUENCIES = "airport_ref,type,description,frequency_mhz\n1,TWR,Tower,118.1\n"


def metar() -> list:
    return [{"icaoId": "EKXX", "rawOb": "METAR EKXX 061020Z 25009KT 9999 FEW030 08/05 Q1012", "reportTime": stamp(now() - timedelta(minutes=20)) + ".000Z",
             "temp": 8, "dewp": 5, "wdir": 250, "wspd": 9, "visib": "6+", "altim": 1012.0, "clouds": [{"cover": "FEW", "base": 3000}], "fltCat": "VFR"}]


# ---- Jolpica ---------------------------------------------------------------------

def jolpica(year: int) -> dict:
    start = now().replace(hour=12, minute=0, second=0, microsecond=0)
    start += timedelta(days=(4 - start.weekday()) % 7)
    if start.year != year:
        return {"MRData": {"RaceTable": {"Races": []}}}
    races = []
    for rnd, name in enumerate(("Eksempel Grand Prix", "Prøve Grand Prix", "Sæsonfinale Grand Prix"), 1):
        f = start + timedelta(days=7 * (rnd - 1))
        s = f + timedelta(days=1)
        r = f + timedelta(days=2)
        iso = lambda d, h: {"date": d.strftime("%Y-%m-%d"), "time": f"{h:02d}:30:00Z"}
        race = {"season": str(year), "round": str(rnd), "raceName": name,
                "Circuit": {"circuitName": f"Testbane {rnd}", "Location": {"country": "Eksempel"}},
                "date": r.strftime("%Y-%m-%d"), "time": "15:00:00Z",
                "FirstPractice": iso(f, 12), "SecondPractice": iso(f, 16), "ThirdPractice": iso(s, 11),
                "Qualifying": iso(s, 15)}
        races.append(race)
    return {"MRData": {"RaceTable": {"Races": races}}}


# ---- RSS -------------------------------------------------------------------------

def rss(name: str) -> str:
    items = [
        ("Eksempel: overskrift om noget vigtigt", "Kort tekst fra kilden uden billeder.", 12, "Indland"),
        ("Annonce: Køb den nye bil", "Betalt indhold, som skal sorteres fra.", 20, "Annonce"),
        (f"{name} eksempel: regeringen annoncerede i dag en ny plan", "Almindelig nyhed med ordet annoncerede.", 33, "Politik"),
        (f"{name} eksempel: stærk vind i Sønderjylland", "<p>Tekst med <b>tags</b> og &amp; tegn.</p><script>alert(1)</script>", 64, "Vejr"),
        (f"{name} eksempel: nyt om tog", "Tekst.", 120, "Indland"),
    ]
    out = ['<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>Mock</title>']
    for i, (title, text, age, cat) in enumerate(items):
        when = (now() - timedelta(minutes=age)).strftime("%a, %d %b %Y %H:%M:%S +0000")
        out.append(f"<item><title>{title}</title><link>https://example.com/{name}/{i}</link>"
                   f"<description><![CDATA[{text}]]></description><category>{cat}</category>"
                   f"<pubDate>{when}</pubDate></item>")
    out.append("</channel></rss>")
    return "".join(out)


# ---- YouTube ---------------------------------------------------------------------

def youtube(channel: str) -> str:
    rows = {
        "UCa6vGFO9ty8v5KZJXQxdhaw": ["Eksempel: Jimmy Kimmel on the news of the day", "Gæst Navn on His New Movie", "Band Navn – Song"],
        "UC8-Th83bH_thdKZDJCrn88g": ["Eksempel: Tonight-monolog | The Tonight Show", "Game with Gæst | The Tonight Show Starring Jimmy Fallon"],
        "UCVTyTA7-g9nopHeHbeuvpRA": ["Eksempel: politik i dag: A Closer Look", "Gæst Navn Talks Her Film"],
    }.get(channel, [])
    out = ['<?xml version="1.0" encoding="UTF-8"?><feed xmlns:yt="http://www.youtube.com/xml/schemas/2015" '
           'xmlns="http://www.w3.org/2005/Atom"><title>Mock</title>']
    for i, title in enumerate(rows):
        when = (now() - timedelta(hours=3 + i * 5)).isoformat()
        out.append(f"<entry><id>yt:video:{channel[-4:]}{i}</id><yt:videoId>{channel[-4:]}{i}</yt:videoId>"
                   f"<title>{title.replace('&', '&amp;')}</title><published>{when}</published></entry>")
    out.append("</feed>")
    return "".join(out)


# ---- Google ----------------------------------------------------------------------

def google_events(query: dict) -> dict:
    token = (query.get("syncToken") or [""])[0]
    if token == "gone":
        return {"__status": 410}
    base = now().astimezone(CPH).replace(hour=0, minute=0, second=0, microsecond=0)
    if token:
        return {"items": [], "nextSyncToken": "sync-2"}

    def at(day: int, h: int, m: int = 0) -> str:
        return (base + timedelta(days=day, hours=h, minutes=m)).isoformat()

    items = [
        {"id": "e1", "summary": "Eksempel: kursusdag", "start": {"dateTime": at(0, 9)}, "end": {"dateTime": at(0, 23, 50)}},
        {"id": "e2", "summary": "Eksempel: træning", "start": {"dateTime": at(0, 18)}, "end": {"dateTime": at(0, 23, 55)}, "location": "Hallen", "colorId": "11"},
        {"id": "e3", "summary": "Eksempel: hele dagen", "start": {"date": (base + timedelta(days=1)).strftime("%Y-%m-%d")},
         "end": {"date": (base + timedelta(days=2)).strftime("%Y-%m-%d")}},
        {"id": "e4", "summary": "Eksempel: tandlæge", "start": {"dateTime": at(1, 10)}, "end": {"dateTime": at(1, 11)}},
        {"id": "e5", "summary": "Eksempel: fortidsminde", "start": {"dateTime": at(-400, 12)}, "end": {"dateTime": at(-400, 13)}},
        {"id": "e6", "status": "cancelled"},
    ]
    return {"items": items, "nextSyncToken": "sync-1"}


def family_events(query: dict) -> dict:
    tomorrow = now().astimezone(CPH).replace(hour=12, minute=0, second=0, microsecond=0) + timedelta(days=1)
    item = {"id": "f1", "summary": "Eksempel: familiefest", "start": {"dateTime": tomorrow.isoformat()},
            "end": {"dateTime": (tomorrow + timedelta(hours=2)).isoformat()}}
    return {"items": [] if query.get("syncToken") else [item], "nextSyncToken": "sync-1"}


LIVE_HOSTS = {"api.adsb.lol", "api.adsbdb.com", "www.beredskabsinfo.dk", "nominatim.openstreetmap.org", "storage.googleapis.com",
              "www.rejseplanen.dk", "verkehr.autobahn.de", "api.windy.com", "api.rainviewer.com", "opendataapi.dmi.dk", "api.open-meteo.com",
              "niord.dma.dk", "api.energidataservice.dk", "via.ritzau.dk", "davidmegginson.github.io", "aviationweather.gov", "api.tomtom.com",
              "stream.aisstream.io", "api.planespotters.net", "commons.wikimedia.org", "mobility-prices.ok.dk",
              "archive-api.open-meteo.com", "energy.ec.europa.eu"}
SOCKET_MAGIC = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        pass

    def _send(self, body: bytes, kind: str, status: int = 200) -> None:
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _json(self, data, status: int = 200) -> None:
        self._send(json.dumps(data).encode(), "application/json", status)

    def _text(self, text: str, kind: str = "text/plain; charset=utf-8") -> None:
        self._send(text.encode(), kind)

    def _live(self, host: str, rest: str, query: dict) -> None:
        if host == "api.adsb.lol":
            return self._json(aircraft())
        if host == "api.adsbdb.com":
            return self._json({"response": {"flightroute": {"origin": {"iata_code": "CPH", "municipality": "København"},
                                                            "destination": {"iata_code": "AAL", "municipality": "Aalborg"}}}})
        if host == "www.beredskabsinfo.dk":
            return self._text(alarms_page(int(query.get("puls_page", ["1"])[0])), "text/html; charset=utf-8")
        if host == "nominatim.openstreetmap.org":
            if rest == "reverse":
                return self._json({"address": {"town": "Eksempelby", "municipality": "Eksempel Kommune"}})
            return self._json([{"lat": "56.04", "lon": "9.93", "display_name": "Eksempelby, Danmark"}] if "Fjernby" not in query["q"][0]
                              else [{"lat": "57.05", "lon": "9.92", "display_name": "Fjernby, Danmark"}])
        if host == "storage.googleapis.com":
            return self._json(traffic_events())
        if host == "www.rejseplanen.dk":
            return self._json(trains())
        if host == "verkehr.autobahn.de":
            return self._json(autobahn(rest.rsplit("/", 1)[1]))
        if host == "api.windy.com":
            if rest.endswith("/webcams"):
                return self._json(windy_list())
            return self._json({"images": {"current": {"preview": "http://127.0.0.1:9100/picture.jpg"}}, "player": {"day": "https://example.com/day"}})
        if host == "api.rainviewer.com":
            return self._json(rainviewer())
        if host == "opendataapi.dmi.dk":
            parts = rest.split("/")
            if parts[1] == "lightningdata":
                return self._json(lightning_data())
            return self._json(dmi(parts[1], parts[3], query))
        if host == "api.open-meteo.com":
            return self._json(open_meteo(query))
        if host == "archive-api.open-meteo.com":
            return self._json(open_meteo_archive(query))
        if host == "energy.ec.europa.eu":
            return self._send(bulletin_xlsx(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        if host == "mobility-prices.ok.dk":
            return self._json(ok_fuel())
        if host == "niord.dma.dk":
            return self._json(niord())
        if host == "api.energidataservice.dk":
            if rest.endswith("DatahubPricelist"):
                return self._json(pricelist(query))
            if rest.endswith("Elspotprices"):
                return self._json(elspot_prices(query))
            return self._json(energy_now() if rest.endswith("PowerSystemRightNow") else day_ahead(query))
        if host == "via.ritzau.dk":
            return self._text(politi(), "application/rss+xml")
        if host == "davidmegginson.github.io":
            return self._text({"airports.csv": AIRPORTS, "runways.csv": RUNWAYS}.get(rest.rsplit("/", 1)[1], FREQUENCIES))
        if host == "aviationweather.gov":
            return self._json(metar())
        if host == "api.tomtom.com":
            return self._send(b"", "application/x-protobuf")
        if host == "stream.aisstream.io":
            return self._ais()
        return self._json({"photos": [], "query": {"pages": {}}})

    # AISStream is a websocket, and this is just enough of one to stand in for it.
    def _frame(self, opcode: int, payload: bytes) -> None:
        size = len(payload)
        head = bytes([0x80 | opcode]) + (bytes([size]) if size < 126 else bytes([126]) + struct.pack(">H", size))
        with self.writing:
            self.wfile.write(head + payload)
            self.wfile.flush()

    def _read_frames(self) -> None:
        while True:
            first = self.rfile.read(2)
            if len(first) < 2:
                return
            size = first[1] & 0x7f
            if size == 126:
                size = struct.unpack(">H", self.rfile.read(2))[0]
            mask = self.rfile.read(4)
            payload = bytes(b ^ mask[i % 4] for i, b in enumerate(self.rfile.read(size)))
            if first[0] & 0x0f == 9:
                self._frame(10, payload)
            elif first[0] & 0x0f == 8:
                return

    def _ais(self) -> None:
        accept = base64.b64encode(hashlib.sha1((self.headers["Sec-WebSocket-Key"] + SOCKET_MAGIC).encode()).digest()).decode()
        self.wfile.write(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                          f"Sec-WebSocket-Accept: {accept}\r\n\r\n").encode())
        self.writing = threading.Lock()
        threading.Thread(target=self._read_frames, daemon=True).start()
        try:
            while True:
                for message in ships_messages():
                    self._frame(1, json.dumps(message).encode())
                time.sleep(5)
        except OSError:
            return

    def _gone(self, seconds: float) -> bool:
        """Whether the listener hung up, waiting at most this long to see."""
        ready, _, _ = select.select([self.connection], [], [], seconds)
        return bool(ready) and not self.connection.recv(1, socket.MSG_PEEK)

    def _until_gone(self) -> None:
        try:
            while not self._gone(1.0):
                pass
        except OSError:
            pass

    def _broadcast(self, mp3: bool) -> None:
        """The radio live, silence in real time, until the listener goes: MP3, or the WAV
        the speakers get. Like the real server it refuses MP3 with 503 when it has no
        libmp3lame, and writes its headers with the first bytes and the WAV's header before
        the sound: with its broadcast standing still, an MP3 listener gets nothing, not even
        a status, and a WAV listener the header alone."""
        if mp3 and not RADIO["mp3"]:
            return self._json({"error": "MP3 streaming needs libmp3lame, which is not installed"}, 503)
        silent = RADIO["stalled"]
        if mp3 and silent:
            self._until_gone()
            self.close_connection = True
            return
        self.send_response(200)
        self.send_header("Content-Type", "audio/mpeg" if mp3 else "audio/wav")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        try:
            if not mp3:
                self.wfile.write(WAV_HEAD)
                self.wfile.flush()
            if silent:
                self._until_gone()
                return
            while True:
                self.wfile.write(SILENCE * 38 if mp3 else bytes(176400))
                self.wfile.flush()
                time.sleep(1)
        except OSError:
            return

    def do_GET(self):  # noqa: N802
        url = urlparse(self.path)
        path, query = url.path, parse_qs(url.query)
        host, _, rest = path.lstrip("/").partition("/")
        if host in LIVE_HOSTS:
            return self._live(host, rest, query)
        if path.startswith("/familylog/"):
            if not (self.headers.get("Authorization") or "").startswith("Bearer flk_"):
                return self._json({"error": "unauthorised"}, 401)
            return self._json(*familylog(path.removeprefix("/familylog"), query))
        if path == "/music/api/dj/state":
            return self._json(music_state())
        if path == "/music/api/playlists":
            return self._json({"playlists": [], "selected": RADIO["selected"]})
        if path == "/music/api/admin/cast/status":
            return self._json({"enabled": True, "showOnListener": False, "volume": 0.5, "streamUrl": "http://192.0.2.10:8765/stream",
                               "streamUrlOverride": None, "detectedIp": "192.0.2.10", "devices": cast_devices()})
        if path == "/music/api/albumart":
            if int(query.get("trackId", ["0"])[0] or 0) % 2:      # every other song has a cover
                return self._send(CAMERA_PICTURE, "image/jpeg")
            return self._json({"error": "no art"}, 404)
        if path == "/music/stream":
            return self._broadcast(query.get("format") == ["mp3"])
        if path == "/music/api/search":
            return self._json(music_search(query))
        if path == "/music/api/admin/integrations/youtube/search":
            return self._json(*tube_search(query))
        if path == "/music/api/admin/integrations/youtube/downloads":
            return self._json({"folder": "C:\\Music\\YouTube", "busy": False, "jobs": download_jobs()})
        if path.startswith("/rainviewer/"):
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Content-Length", str(len(RADAR_TILE)))
            self.end_headers()
            self.wfile.write(RADAR_TILE)
            return None
        if path.startswith("/jolpica/"):
            return self._json(jolpica(int(path.rsplit("/", 1)[1].split(".")[0])))
        if path.startswith("/rss/"):
            body = rss(path.rsplit("/", 1)[1]).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/rss+xml")
            self.end_headers()
            self.wfile.write(body)
            return None
        if path == "/youtube":
            body = youtube(query["channel_id"][0]).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/atom+xml")
            self.end_headers()
            self.wfile.write(body)
            return None
        if path == "/yahoo/search":
            listing = LISTINGS.get(query["q"][0])
            return self._json({"quotes": [{"symbol": listing[0]}] if listing else []})
        if path.startswith("/yahoo/chart/"):
            return self._json(yahoo_chart(unquote(path.removeprefix("/yahoo/chart/"))))
        if path == "/picture.jpg":
            return self._send(CAMERA_PICTURE, "image/jpeg")
        if path == "/go2rtc/api/streams":
            return self._json({name: {"producers": [{"url": "rtsp://***@"}]} for name in STREAMS})
        if path == "/go2rtc/api/frame.jpeg":
            if query["src"][0] not in STREAMS:
                return self._json({"error": "stream not found"}, 404)
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.end_headers()
            self.wfile.write(CAMERA_PICTURE)
            return None
        if path == "/google/auth":
            target = query["redirect_uri"][0] + "?" + urlencode({"code": "mock-code", "state": query["state"][0]})
            self.send_response(302)
            self.send_header("Location", target)
            self.end_headers()
            return None
        if path == "/google/api/users/me/calendarList":
            return self._json({"items": [
                {"id": "mig@example.com", "summary": "Min kalender", "primary": True, "colorId": "15", "backgroundColor": "#9fc6e7"},
                {"id": "familie@example.com", "summary": "Familien", "colorId": "13", "backgroundColor": "#92e1c0"}]})
        if path.startswith("/google/api/calendars/"):
            data = google_events(query) if "mig" in path else family_events(query)
            status = data.pop("__status", 200)
            return self._json(data, status)
        return self._json({"error": "not found"}, 404)

    def do_PATCH(self):  # noqa: N802
        query = parse_qs(urlparse(self.path).query)
        STREAMS[query["name"][0]] = query["src"][0]
        return self._json({})

    def do_DELETE(self):  # noqa: N802
        STREAMS.pop(parse_qs(urlparse(self.path).query)["src"][0], None)
        return self._json({"error": "config file disabled"}, 400)

    def do_POST(self):  # noqa: N802
        url = urlparse(self.path)
        path = url.path
        if path.startswith("/music/"):
            size = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(size) or b"{}") if size else {}
            return self._json(*music_post(path.removeprefix("/music"), body if isinstance(body, dict) else {}, parse_qs(url.query)))
        if urlparse(self.path).path.startswith("/overpass"):
            return self._json({"elements": [{"lat": 56.04, "lon": 9.93, "tags": {"name": "Eksempelby Brandstation"}}]})
        if urlparse(self.path).path == "/google/token":
            return self._json({"access_token": "mock-access", "refresh_token": "mock-refresh", "expires_in": 3600})
        return self._json({"error": "not found"}, 404)


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 9100
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
