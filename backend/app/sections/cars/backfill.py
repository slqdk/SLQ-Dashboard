"""The days before the log began, fetched once, so the development can be followed from further
back. Søren, 9 December 2026: "Kan vi på nogen måde skaffe de data fra tidligere måneder? Et
halvt år tilbage eller sådan? Altså temperaturen og priserne", and the same day "Kan du udvide
til at data hente længere tilbage?": how far is Admin's choice, `carBackMonths` (two years at
first). Asked for further back later, each source goes on from where it reached; asked for
less, nothing is deleted.

The first time the job runs it notes the months before that day and fetches them a source at
a time, each with as few questions as it can:

* The temperature hour by hour: Open-Meteo's archive, up to the week the daily job still
  reaches (sources.WEATHER_BACK), which fills in the rest.
* The spot prices: Energi Data Service's DayAheadPrices quarter by quarter from 1 October 2025,
  when the day-ahead market went to quarters, and its Elspotprices hour by hour before that, one
  question each, made into Danish hours as the daily ones are. History does not change, so it is
  asked once. A 429's wait is kept, over a restart too, and one for DayAheadPrices is shared with
  DK live's question for the same prices (energy.block): asking during the wait may prolong it.
* The grid's and the state's charges: the chosen tariff's rows, which the daily question
  brings from a year before the first day fetched (sources._tariff), so no question of its own. The days without them get them
  every turn, and at once when the daily job has the rows of a tariff Admin just chose.
* Petrol and diesel: OK's API has only the prices of now, and the fuel companies' feeds are
  not licensed for reuse. So it is the European Commission's Weekly Oil Bulletin for
  Denmark: the price in force on each week's Monday, a national average with all taxes, from
  its price history since 2005, one file of about 4.5 MB. Between two Mondays the price goes
  in a straight line, as the pumps change daily (in 0.16.0 a week had its Monday's price,
  which put the duty cut of 1 December 2026 a week late). Days after the newest bulletin wait
  for the next. It is not OK's price, and the page says which days have it; the status says
  how the two compared on the first Monday both have. © European Union, CC BY 4.0, turned
  from euro per 1000 litres into kr per litre at the bulletin's own rate.

Only what is missing is written: a day logged as it happened keeps its figures. A row made
here is marked `backfilled`, each figure written here is named in `filled`, and a fuel price
from the bulletin keeps its Monday in `fuel_week`. Those fuel prices are the backfill's own,
so a newer reading of the bulletin replaces them, or takes back one it no longer bears out.
A failure is recorded by the kind of error, never its text.
"""
from __future__ import annotations

import bisect
import calendar
import io
import json
import threading
import time
import zipfile
from datetime import date, datetime, timedelta
from xml.etree import ElementTree

import httpx

from ...core import logs, settings
from ..dklive import energy, source
from . import sources, store

KEY = "backfill"                        # what store.state keeps it under
CHARGES = "backfillCharges"             # the charges' own, as the daily job writes it too
ARCHIVE = "https://archive-api.open-meteo.com/v1/archive"
DAY_AHEAD = "https://api.energidataservice.dk/dataset/DayAheadPrices"
ELSPOT = "https://api.energidataservice.dk/dataset/Elspotprices"
DAY_AHEAD_FROM = "2025-10-01"           # the day-ahead market by the quarter; Elspotprices has the hours before
BULLETIN = ("https://energy.ec.europa.eu/document/download/906e60ca-8b6a-44e7-8589-652854d2fd3f_en"
            "?filename=Weekly_Oil_Bulletin_Prices_History_maticni_4web.xlsx")
SHEET = "Prices with taxes"
RATE, PETROL, DIESEL = "DK_exchange_rate", "DK_price_with_tax_euro95", "DK_price_with_tax_diesel"
KRONE = (0.05, 0.5)                     # euro per krone: anything else is not the krone's rate
AFTER_FAILURE = 3600.0
AFTER_UNREADABLE = 24 * 3600.0          # a file that is not the bulletin's, or has changed its shape
BULLETIN_DAY, BULLETIN_HOUR = 4, 8       # the bulletin comes on Thursdays: asked again Friday morning
BULLETIN_TRIES = 3
FUEL_METHOD = 2                         # 2: a straight line between Mondays; 1 (0.16.0): the Monday's price all week
LONGEST_LINE = 14                       # days: a line across one missing bulletin, not across more
NAMES = {"temp": "Hentet bagud: temperatur", "spot": "Hentet bagud: spotpriser",
         "fuel": "Hentet bagud: benzin og diesel", "tariff": "Hentet bagud: tariffer"}
MONTHS = ("januar", "februar", "marts", "april", "maj", "juni", "juli", "august", "september", "oktober",
          "november", "december")
MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
RID = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"

_charging = threading.Lock()


class Unreadable(ValueError):
    """The bulletin's file was not what it has been: not a workbook, or without Denmark."""


def _shift(day: str, days: int) -> str:
    return (date.fromisoformat(day) + timedelta(days=days)).isoformat()


def _months_back(day: str, months: int) -> str:
    """The same day `months` months earlier, or that month's last day."""
    d = date.fromisoformat(day)
    year, month = divmod(d.year * 12 + d.month - 1 - months, 12)
    return date(year, month + 1, min(d.day, calendar.monthrange(year, month + 1)[1])).isoformat()


def _when(day: str) -> str:
    d = date.fromisoformat(day)
    return f"{d.day}. {MONTHS[d.month - 1]} {d.year}"


def _each(start: str, end: str) -> list[str]:
    """Every day from `start` to `end`."""
    first, last = date.fromisoformat(start), date.fromisoformat(end)
    return [(first + timedelta(days=i)).isoformat() for i in range((last - first).days + 1)]


def _at(when: float) -> str:
    """When, in Danish time, as the page says it: "kl. 16:42", "i morgen kl. 07:10"."""
    tz = settings.tz()
    at, today = datetime.fromtimestamp(when, tz), datetime.now(tz).date()
    day = "" if at.date() == today else "i morgen " if at.date() == today + timedelta(days=1) else f"{_when(at.date().isoformat())} "
    return f"{day}kl. {at:%H:%M}"


def _next_bulletin() -> float:
    """The coming Friday morning, when the week's bulletin is out."""
    now = datetime.now(settings.tz())
    ahead = (BULLETIN_DAY - now.weekday()) % 7 or 7
    if now.weekday() == BULLETIN_DAY and now.hour < BULLETIN_HOUR:
        ahead = 0
    return (now + timedelta(days=ahead)).replace(hour=BULLETIN_HOUR, minute=0, second=0, microsecond=0).timestamp()


def _days(n: int) -> str:
    return f"{n} dag" if n == 1 else f"{n} dage"


def _span(days) -> str:
    days = sorted(days)
    return f"fra {_when(days[0])} til {_when(days[-1])}" if days else ""


# ---- what is kept between turns ----

def _held() -> dict:
    """How far back: Admin's months before the day the job first ran. Asked for further back
    later, the temperature and the spot prices go on from where they reached (`since`), and the
    fuel is read again over the whole of it; asked for less, nothing is deleted. Yesterday is
    the daily job's to finish, so its row is made the first time, if the log is without it."""
    months = int(settings.load().get("carBackMonths") or 6)
    held = store.state(KEY) or {}
    if not held.get("first"):
        first = store.today()
        held = {"first": first, "start": _months_back(first, months), "parts": {}}
        store.keep(KEY, held)
        store.make_day(_shift(first, -1))
    held.setdefault("parts", {})
    wanted = _months_back(held["first"], months)
    if wanted < held["start"]:
        for part, p in held["parts"].items():
            if part in ("temp", "spot") and p.get("done"):
                p.setdefault("since", held["start"])
            p.update({"done": False, "next": 0.0, "tries": 0})
        held["start"] = wanted
        store.keep(KEY, held)
    return held


def _due(held: dict, part: str) -> bool:
    p = held["parts"].get(part) or {}
    if part == "fuel" and p.get("method") != FUEL_METHOD:
        return True                         # fuel prices read the old way are read again
    return not p.get("done") and time.time() >= float(p.get("next") or 0.0)


def _record(held: dict, part: str, ok: bool, text: str, done: bool = False, wait: float = 0.0, quiet: bool = False,
            **more) -> None:
    """A part's status, kept over a restart; a failure into the log once per episode, and
    waiting for a source's own time not at all."""
    p = held["parts"].get(part) or {}
    if not ok and not quiet and p.get("ok", True):
        logs.record_problem("cars", f"{NAMES[part]}: {text}")
    at = int(time.time() * 1000)
    held["parts"][part] = {**p, **more, "done": done, "ok": ok, "text": text, "at": at,
                           "lastOk": at if ok else p.get("lastOk"), "next": time.time() + wait}
    store.keep(KEY, held)


def status() -> list[dict]:
    held = store.state(KEY) or {}
    if not held:
        return []
    shown = lambda part, p: {"name": NAMES[part], "part": part, "ok": p["ok"], "text": p["text"], "at": p["at"],  # noqa: E731
                             "lastOk": p.get("lastOk")}
    out = [shown(part, p) for part, p in (held.get("parts") or {}).items() if part in NAMES]
    charged = store.state(CHARGES)
    out.append(shown("tariff", charged) if charged else {
        "name": NAMES["tariff"], "part": "tariff", "ok": False, "at": int(time.time() * 1000), "lastOk": None,
        "text": "venter på, at netselskabets tarif vælges under Admin → Opsætning → Bilregnskab"})
    return out


# ---- the temperature ----

def _upto(held: dict, part: str, end: str) -> str:
    """The last day a part still has to fetch: the end, or the day before where it reached."""
    since = (held["parts"].get(part) or {}).get("since")
    return min(end, _shift(since, -1)) if since else end


def _temp(held: dict) -> None:
    s = settings.load()
    start, end = held["start"], _shift(held["first"], -(sources.WEATHER_BACK + 1))
    upto = _upto(held, "temp", end)
    if upto >= start:
        params = {"latitude": f"{float(s['homeLat']):.4f}", "longitude": f"{float(s['homeLon']):.4f}",
                  "start_date": start, "end_date": upto, "hourly": "temperature_2m,precipitation,snowfall",
                  "timezone": s.get("timezone") or "Europe/Copenhagen"}
        found = sources.weather_days(source.fetch(ARCHIVE, params=params, timeout=120.0).json())
        found = {day: v for day, v in found.items() if start <= day <= upto}
        if not found:
            _record(held, "temp", False, f"ingen hele dage i svaret, prøver igen {_at(time.time() + AFTER_FAILURE)}",
                    wait=AFTER_FAILURE)
            return
        store.fill_weather(found)
    _record(held, "temp", True, f"{_days(store.count_days(start, end, 'temp'))} {_span([start, end])}", done=True,
            since=start)


# ---- the spot prices ----

def spot_prices(records: list[dict]) -> list[dict]:
    """Either dataset's rows as DK live's prices: the instant in UTC and kr/kWh. A row without a
    price is left out rather than counted as free."""
    out = []
    for r in records:
        at, dkk = source.iso_ms(energy.pick(r, "TimeUTC", "HourUTC")), energy.pick(r, "DayAheadPriceDKK", "SpotPriceDKK")
        if at and isinstance(dkk, (int, float)) and not isinstance(dkk, bool):
            out.append({"time": at, "dkk": round(dkk / 1000, 5)})
    return out


def _ask_spot(quarters: bool, first: str, last: str, area: str) -> list[dict]:
    # A day more at each end: the service reads the dates in Danish time, and the days are cut here.
    params = {"start": _shift(first, -1), "end": _shift(last, 2), "sort": "TimeUTC ASC" if quarters else "HourUTC ASC",
              "limit": ((date.fromisoformat(last) - date.fromisoformat(first)).days + 4) * (100 if quarters else 25),
              "filter": json.dumps({"PriceArea": [area]})}
    return spot_prices(source.fetch(DAY_AHEAD if quarters else ELSPOT, params=params, timeout=180.0).json().get("records") or [])


def _segments(start: str, end: str) -> list[tuple[str, str, str]]:
    """The datasets' stretches of `start` to `end`: DayAheadPrices' quarters from 1 October 2025,
    and Elspotprices' hours before it."""
    out = []
    if end >= DAY_AHEAD_FROM:
        out.append(("quarters", max(start, DAY_AHEAD_FROM), end))
    if start < DAY_AHEAD_FROM:
        out.append(("hours", start, min(end, _shift(DAY_AHEAD_FROM, -1))))
    return out


def _since(p: dict, kind: str) -> str | None:
    """How far back a dataset's stretch has been fetched; 0.17.0 kept one day for both."""
    if f"since_{kind}" in p:
        return p[f"since_{kind}"]
    old = p.get("since")
    if not old:
        return None
    return max(old, DAY_AHEAD_FROM) if kind == "quarters" else old if old < DAY_AHEAD_FROM else None


def _spot(held: dict) -> None:
    """Each dataset on its own, newest first within it, so a pause asked for one does not hold
    the other: DayAheadPrices is the one DK live asks every day."""
    area = settings.load().get("priceArea") or "DK1"
    start, end = held["start"], _shift(held["first"], -2)
    p = dict(held["parts"].get("spot") or {})
    waiting: list[tuple[float, str]] = []
    for kind, first, last in _segments(start, end):
        since = _since(p, kind)
        upto = min(last, _shift(since, -1)) if since else last
        if upto < first:
            continue
        quarters = kind == "quarters"
        later = max(float(p.get(f"wait_{kind}") or 0.0), energy.blocked_until() / 1000 if quarters else 0.0)
        if later > time.time():             # asked to wait, or DK live was: so is this
            waiting.append((later, f"{_span([first, upto])}, venter på Energi Data Service til {_at(later)}"))
            continue
        try:
            prices = _ask_spot(quarters, first, upto, area)
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code != 429:
                raise
            until = time.time() + energy.stated_wait(exc) * 60.0
            if quarters:
                energy.block(int(until * 1000))
            p[f"wait_{kind}"] = until
            waiting.append((until, f"{_span([first, upto])}: Energi Data Service har bedt om en pause (HTTP 429), "
                                   f"prøver igen {_at(until)}"))
            continue
        found = {day: hours for day, hours in sources.spot_days(prices).items() if first <= day <= upto}
        if not found:
            p[f"wait_{kind}"] = time.time() + AFTER_FAILURE
            waiting.append((p[f"wait_{kind}"], f"{_span([first, upto])}: ingen priser i svaret, "
                                               f"prøver igen {_at(p[f'wait_{kind}'])}"))
            continue
        store.fill_spot(found, area)
        p[f"since_{kind}"] = first
        p.pop(f"wait_{kind}", None)
        held["parts"]["spot"] = dict(p)     # what came is kept, whatever the other stretch does
        store.keep(KEY, held)
    held["parts"]["spot"] = p
    sources.soon("weather")                 # days of the last week, which the daily job gives their weather
    count = f"{_days(store.count_days(start, end, 'spot'))} i {area}"
    if waiting:
        soonest = min(at for at, _ in waiting)
        _record(held, "spot", False, f"{count}; mangler {'; '.join(text for _, text in waiting)}",
                wait=max(0.0, soonest - time.time()), quiet=True)
        return
    _record(held, "spot", True, f"{count} {_span([start, end])}", done=True, since=start)


# ---- petrol and diesel: the EU's Weekly Oil Bulletin ----

def _column(ref: str) -> int:
    """A cell's column from its reference: "A4" is 0, "BK4" 62."""
    n = 0
    for ch in ref:
        if not ch.isalpha():
            break
        n = n * 26 + ord(ch.upper()) - 64
    return n - 1


def _sheet(book: zipfile.ZipFile, name: str) -> str:
    """The file in the workbook that holds the sheet called `name`."""
    workbook = ElementTree.fromstring(book.read("xl/workbook.xml"))
    rid = next((s.get(RID) for s in workbook.iter(f"{MAIN}sheet") if s.get("name") == name), None)
    rels = ElementTree.fromstring(book.read("xl/_rels/workbook.xml.rels"))
    target = next((r.get("Target") for r in rels if rid and r.get("Id") == rid), None)
    if not target:
        raise Unreadable(f"no sheet called {name!r}")
    return target.lstrip("/") if target.startswith("/") else f"xl/{target}"


def _strings(book: zipfile.ZipFile) -> list[str]:
    try:
        root = ElementTree.fromstring(book.read("xl/sharedStrings.xml"))
    except KeyError:
        return []
    return ["".join(t.text or "" for t in si.iter(f"{MAIN}t")) for si in root.iter(f"{MAIN}si")]


def _epoch(book: zipfile.ZipFile) -> date:
    """Day 0 of the workbook's dates, which are counted in days."""
    found = ElementTree.fromstring(book.read("xl/workbook.xml")).find(f"{MAIN}workbookPr")
    return date(1904, 1, 1) if found is not None and found.get("date1904") in ("1", "true") else date(1899, 12, 30)


def _rows(book: zipfile.ZipFile, path: str, strings: list[str], keep: set[int]):
    """The sheet's rows one at a time as {column: number or text}, read as they come so the
    whole sheet is never in memory. Once `keep` has columns, only those are read."""
    with book.open(path) as raw:
        for _, row in ElementTree.iterparse(raw):
            if row.tag != f"{MAIN}row":
                continue
            cells: dict[int, float | str] = {}
            at = -1
            for c in row.iter(f"{MAIN}c"):
                at = _column(c.get("r")) if c.get("r") else at + 1
                if keep and at not in keep:
                    continue
                kind, v = c.get("t"), c.find(f"{MAIN}v")
                if kind == "inlineStr":
                    cells[at] = "".join(t.text or "" for t in c.iter(f"{MAIN}t"))
                elif v is None or v.text is None:
                    continue
                elif kind == "s":
                    cells[at] = strings[int(v.text)]
                elif kind in ("str", "e", "b"):
                    cells[at] = v.text
                else:
                    cells[at] = float(v.text)
            row.clear()
            yield cells


def _litre(eur_per_1000, rate: float) -> float | None:
    if not isinstance(eur_per_1000, float):
        return None
    price = eur_per_1000 / 1000 / rate
    return round(price, 3) if sources.PLAUSIBLE[0] <= price <= sources.PLAUSIBLE[1] else None


def weekly_fuel(data: bytes) -> dict[str, tuple[float | None, float | None]]:
    """{Monday: (petrol, diesel)} in kr per litre for Denmark, from the bulletin's price
    history: a row a week, newest first, in euro per 1000 litres with all taxes, and the
    krone's rate in euro beside them. Raises Unreadable when the file is not that."""
    try:
        book = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise Unreadable("not a workbook") from None
    with book:
        try:
            strings, epoch, path = _strings(book), _epoch(book), _sheet(book, SHEET)
        except (KeyError, ElementTree.ParseError):
            raise Unreadable("not a workbook") from None
        columns: dict[str, int] = {}
        keep: set[int] = set()
        out: dict[str, tuple[float | None, float | None]] = {}
        try:
            for cells in _rows(book, path, strings, keep):
                if not columns:
                    named = {text: at for at, text in cells.items() if isinstance(text, str)}
                    if all(name in named for name in (RATE, PETROL, DIESEL)):
                        columns = {name: named[name] for name in (RATE, PETROL, DIESEL)}
                        keep.update({0, *columns.values()})
                    continue
                when, rate = cells.get(0), cells.get(columns[RATE])
                if not isinstance(when, float) or not isinstance(rate, float) or not KRONE[0] <= rate <= KRONE[1]:
                    continue
                prices = (_litre(cells.get(columns[PETROL]), rate), _litre(cells.get(columns[DIESEL]), rate))
                if prices != (None, None):
                    out[(epoch + timedelta(days=int(when))).isoformat()] = prices
        except (ElementTree.ParseError, IndexError, ValueError) as exc:
            raise Unreadable(type(exc).__name__) from None
    if not columns:
        raise Unreadable("Denmark is not in the sheet")
    return out


def fuel_days(weeks: dict[str, tuple], start: str, end: str) -> dict[str, tuple]:
    """{day: (petrol, diesel, the Monday before)}: a Monday has its own price, and between two
    Mondays the price goes in a straight line from the one to the next, also across a week the
    bulletin skipped (Christmas, Easter), not across more. Days after the newest bulletin have
    none yet: they wait for the next."""
    mondays = sorted(weeks)
    out = {}
    for day in _each(start, end):
        i = bisect.bisect_right(mondays, day)
        if not i:
            continue
        before = mondays[i - 1]
        if before == day:
            out[day] = (*weeks[day], day)
            continue
        if i == len(mondays):
            continue
        after = mondays[i]
        span = (date.fromisoformat(after) - date.fromisoformat(before)).days
        if span > LONGEST_LINE:
            continue
        share = (date.fromisoformat(day) - date.fromisoformat(before)).days / span
        line = lambda a, b: None if a is None or b is None else round(a + (b - a) * share, 3)  # noqa: E731
        out[day] = (line(weeks[before][0], weeks[after][0]), line(weeks[before][1], weeks[after][1]), before)
    return out


def _compared(weeks: dict[str, tuple]) -> str:
    """How the bulletin and OK's own price compared on the newest Monday both have."""
    logged = store.logged_fuel(sorted(weeks)[-6:])
    if not logged:
        return ""
    monday = max(logged)
    eu, ok = weeks[monday], logged[monday]
    said = [f"{sources.danish(a, 2)} og {sources.danish(b, 2)} kr/l for {what}"
            for what, a, b in (("benzin", eu[0], ok[0]), ("diesel", eu[1], ok[1])) if a is not None and b is not None]
    return f"; mandag {_when(monday)} var EU's og OK's pris {', '.join(said)}" if said else ""


def _fuel(held: dict) -> None:
    start, end = held["start"], _shift(held["first"], -1)
    held_before = held["parts"].get("fuel") or {}
    tries = (int(held_before.get("tries") or 0) if held_before.get("method") == FUEL_METHOD else 0) + 1
    try:
        weeks = weekly_fuel(source.fetch(BULLETIN, timeout=120.0).content)
    except Unreadable:
        _record(held, "fuel", False, "svaret var ikke bulletinens regneark", wait=AFTER_UNREADABLE, tries=tries,
                method=FUEL_METHOD)
        return
    found = fuel_days(weeks, start, end)
    if not found:
        _record(held, "fuel", False, "ingen uger i halvåret", wait=AFTER_UNREADABLE, tries=tries, method=FUEL_METHOD)
        return
    written, taken_back = store.fill_fuel(found, start, end)
    sources.soon("weather")
    text = (f"{_days(store.count_days(start, end, 'fuel'))} med pris, ugepriser "
            f"{_span(sorted({monday for _, _, monday in found.values()}))}{_compared(weeks)}")
    # Days after the newest bulletin that the log has no pump price of its own for come with
    # the next bulletin: asked again Friday morning, a few times at most.
    newest, logged = max(weeks), store.logged_fuel(_each(start, end))
    waiting = [day for day in _each(_shift(newest, 1), end) if day not in logged]
    if waiting and tries < BULLETIN_TRIES:
        _record(held, "fuel", True, f"{text}; {_days(len(waiting))} mere kommer med næste bulletin, {_at(_next_bulletin())}",
                wait=_next_bulletin() - time.time(), tries=tries, method=FUEL_METHOD, takenBack=taken_back)
    else:
        _record(held, "fuel", True, text, done=True, tries=tries, method=FUEL_METHOD, takenBack=taken_back)


# ---- the grid's and the state's charges: no question of their own ----

def charges() -> None:
    """The chosen tariff's charges into the days without them, from the half year's first day
    to the day before yesterday (the daily job does yesterday and today): every turn, and
    from the daily job at once when it has the rows of a tariff just chosen."""
    held = store.state(KEY) or {}
    gln, code = sources.chosen()
    tariff = store.state("tariff") or {}
    if not held.get("start") or not gln or tariff.get("key") != f"{gln}|{code}":
        return
    with _charging:
        start, end, name = held["start"], _shift(store.today(), -2), tariff.get("name", "")
        for day in store.without_tariff(start, end):
            hours = sources.tariff_hours(tariff.get("rows") or [], day, gln, code)
            if hours:
                store.fill_tariff(day, name, hours)
        # Days still without charges: the rows have not come from as far back yet, or the tariff
        # had no prices then (a company can have changed its tariff's code).
        lacking, said = store.without_tariff(start, end), f"{_days(store.count_days(start, end, 'tariff'))} med {name}"
        if lacking and (tariff.get("from") or "9999") <= sources.window():
            ok, text = False, f"{said}; {_days(len(lacking))} uden, da tariffen ikke har priser {_span(lacking)}"
        else:
            ok, text = True, f"{said}; henter tariffen længere tilbage" if lacking else said
        before = store.state(CHARGES) or {}
        if (before.get("ok"), before.get("text")) != (ok, text):
            at = int(time.time() * 1000)
            store.keep(CHARGES, {"ok": ok, "text": text, "at": at, "lastOk": at if ok else before.get("lastOk")})


def job() -> None:
    held = _held()
    spot = held["parts"].get("spot") or {}
    until = float(spot.get("wait_quarters") or 0.0)
    if spot.get("blocked"):                 # as 0.16.1 and 0.17.0 kept it
        until = max(until, float(spot.get("next") or 0.0))
    if not spot.get("done") and until > time.time():
        energy.block(int(until * 1000))     # a 429's wait for the quarters, kept over a restart, holds DK live too
    for part, run in (("temp", _temp), ("spot", _spot), ("fuel", _fuel)):
        if not _due(held, part):
            continue
        try:
            run(held)
        except Exception as exc:            # one part's trouble never stops the others
            if not isinstance(exc, (httpx.HTTPError, ValueError)):
                logs.record_exception(exc, f"cars backfill {part}")
            _record(held, part, False, f"{source.why(exc)}, prøver igen {_at(time.time() + AFTER_FAILURE)}",
                    wait=AFTER_FAILURE)
    charges()
