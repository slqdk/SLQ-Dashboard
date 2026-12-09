"""Where Bilregnskab's figures come from, and the job that writes them into the day's row.

* Pump prices: OK's public API (no key). Since 1 January 2026 the fuel companies must
  publish their pump prices online as they change, and OK's API is open. OK's price is
  the same at every station, so the day's price is the median over them, looked at once
  an hour and averaged over the day.
* Power: the spot prices the DK live section already has (its job asks Energi Data
  Service once a day), and the grid's and the state's charges from the same service's
  DatahubPricelist: the household tariff chosen in Admin, Energinet's transmission and
  system tariffs and the tax on power. Tariffs change a few times a year, so they are
  asked for once a day, and the list of grid tariffs once a week.
* Temperature: Open-Meteo (no key), the hours of the last week and today at home, every
  three hours. Today's mean holds forecast hours until the day is over.

The half year before the log began is fetched once, afterwards: backfill.py.

A failure is recorded by the kind of error, never its text: httpx puts the address in it.
"""
from __future__ import annotations

import json
import re
import statistics
import time
from datetime import date, datetime, timedelta

import httpx

from ...core import auth, logs, settings
from ..dklive import energy, source
from . import store

OK_FUEL = "https://mobility-prices.ok.dk/api/v1/fuel-prices"
OPEN_METEO = "https://api.open-meteo.com/v1/forecast"
PRICELIST = "https://api.energidataservice.dk/dataset/DatahubPricelist"
ENERGINET = "5790000432752"
STATE_CHARGES = {"40000": "transmission", "41000": "system", "EA-001": "elafgift"}
PETROL, DIESEL = "Blyfri 95", "Svovlfri Diesel"
PLAUSIBLE = (5.0, 40.0)                 # kr/l: anything else is a mistake in the feed
HOUSEHOLD = re.compile(r"nettarif c\b|c-kunde", re.I)
NOT_HOUSEHOLD = re.compile(r"produktion|rabat|indfødning|regional|kollektiv|aftagepligt", re.I)
EVERY = {"fuel": 3600.0, "weather": 3 * 3600.0, "tariff": 24 * 3600.0, "list": 7 * 24 * 3600.0}
AFTER_FAILURE = 600.0
KEPT = {"tariff": "tariff", "list": "tariffs"}     # what store.state keeps each under
FULL_DAY = 20                           # hours of weather a day needs before it counts
WEATHER_BACK = 7                        # days: the logged days of the last week get their final hours
NAMES = {"fuel": "OK's pumpepriser", "weather": "Open-Meteo, temperatur", "tariff": "Netselskabets tarif",
         "list": "Listen over tariffer", "spot": "Spotpriser fra DK live"}

_next: dict[str, float] = {}
_status: dict[str, dict] = {}


def reset() -> None:
    _next.clear()
    _status.clear()


def _done(name: str, text: str) -> None:
    at = int(time.time() * 1000)
    _status[name] = {"name": NAMES[name], "ok": True, "text": text, "at": at, "lastOk": at}
    _next[name] = time.time() + EVERY.get(name, 0.0)


def _failed(name: str, problem: BaseException | str) -> None:
    """Into the log once per episode, not at every failed turn."""
    text = source.why(problem)
    held = _status.get(name, {})
    if held.get("ok", True):
        logs.record_problem("cars", f"{NAMES[name]}: {text}")
    _status[name] = {"name": NAMES[name], "ok": False, "text": text, "at": int(time.time() * 1000),
                     "lastOk": held.get("lastOk")}
    _next[name] = time.time() + AFTER_FAILURE


def danish(number: float, decimals: int) -> str:
    return f"{number:.{decimals}f}".replace(".", ",")


def soon(name: str) -> None:
    """Ask `name` at the next turn: the backfill made days of the last week, which the
    daily job gives their weather."""
    _next.pop(name, None)


def _due(name: str) -> bool:
    """Whether `name` is to be asked again. The tariffs are kept over a restart, and so is
    when they were asked for: an update does not need Energi Data Service to answer."""
    if name not in _next and name in KEPT:
        _next[name] = float((store.state(KEPT[name]) or {}).get("at") or 0.0) + EVERY[name]
    return time.time() >= _next.get(name, 0.0)


def status() -> list[dict]:
    return [dict(s) for s in _status.values()]


# ---- pump prices ----

def pump_prices(data: dict) -> tuple[float | None, float | None]:
    """The median price of petrol and of diesel over OK's stations."""
    found: dict[str, list[float]] = {PETROL: [], DIESEL: []}
    for station in data.get("items") or []:
        for item in station.get("prices") or []:
            name, price = item.get("product_name"), item.get("price")
            if name in found and isinstance(price, (int, float)) and PLAUSIBLE[0] <= price <= PLAUSIBLE[1]:
                found[name].append(float(price))
    return (statistics.median(found[PETROL]) if found[PETROL] else None,
            statistics.median(found[DIESEL]) if found[DIESEL] else None)


def _fuel(today: str) -> None:
    try:
        petrol, diesel = pump_prices(source.fetch(OK_FUEL).json())
    except (httpx.HTTPError, ValueError, AttributeError) as exc:
        _failed("fuel", exc)
        return
    if petrol is None and diesel is None:
        _failed("fuel", "ingen priser på benzin eller diesel i svaret")
        return
    store.add_fuel(today, petrol, diesel)
    shown = ", ".join(f"{label} {danish(price, 2)} kr/l" for label, price in (("benzin", petrol), ("diesel", diesel)) if price)
    _done("fuel", shown)


# ---- temperature ----

def weather_days(data: dict) -> dict[str, tuple[float, float, float, list]]:
    """{day: (mean °C, mm of rain, cm of snow, the 24 hours' °C)} for each day with most of
    its hours; an hour without a temperature is None."""
    hourly = data.get("hourly") or {}
    rains, snows = hourly.get("precipitation") or [], hourly.get("snowfall") or []
    by_day: dict[str, list[tuple]] = {}
    for i, (at, temp) in enumerate(zip(hourly.get("time") or [], hourly.get("temperature_2m") or [])):
        if temp is not None:
            rain = rains[i] if i < len(rains) else None
            snow = snows[i] if i < len(snows) else None
            by_day.setdefault(str(at)[:10], []).append((int(str(at)[11:13] or 0), temp, rain or 0.0, snow or 0.0))
    out = {}
    for day, hours in by_day.items():
        if len(hours) < FULL_DAY:
            continue
        each: list = [None] * 24
        for hour, temp, _, _ in hours:
            if 0 <= hour < 24:
                each[hour] = temp
        out[day] = (sum(h[1] for h in hours) / len(hours), sum(h[2] for h in hours), sum(h[3] for h in hours), each)
    return out


def _weather(today: str) -> None:
    s = settings.load()
    params = {"latitude": f"{float(s['homeLat']):.4f}", "longitude": f"{float(s['homeLon']):.4f}",
              "hourly": "temperature_2m,precipitation,snowfall", "past_days": WEATHER_BACK, "forecast_days": 1,
              "timezone": s.get("timezone") or "Europe/Copenhagen"}
    try:
        found = weather_days(source.fetch(OPEN_METEO, params=params).json())
    except (httpx.HTTPError, ValueError, AttributeError) as exc:
        _failed("weather", exc)
        return
    for day, (temp, rain, snow, hours) in found.items():
        if day == today or (day < today and store.has_day(day)):
            store.set_weather(day, temp, rain, snow, hours)
    if today in found:
        _done("weather", f"{danish(found[today][0], 1)} °C i dag")
    else:
        _failed("weather", "ingen timer for i dag i svaret")


# ---- the grid's and the state's charges ----

def chosen() -> tuple[str, str]:
    """(GLN, charge code) of the household tariff chosen in Admin, or ("", "")."""
    gln, _, code = (settings.load().get("carTariff") or "").partition("|")
    return gln, code


def _valid(row: dict, day: str) -> bool:
    start = str(row.get("ValidFrom") or "")[:10]
    end = str(row.get("ValidTo") or "")[:10]
    return start <= day and (not end or day < end)


def _hours(row: dict) -> list[float]:
    """Price1 to Price24 are the day's hours; a flat charge has only Price1."""
    first = float(row.get("Price1") or 0.0)
    return [float(row[f"Price{h}"]) if row.get(f"Price{h}") is not None else first for h in range(1, 25)]


def tariff_hours(rows: list[dict], day: str, gln: str, code: str) -> list[float] | None:
    """The 24 hours' charges on `day`, before VAT: the grid company's household tariff and
    Energinet's transmission tariff, system tariff and tax on power. None when the
    company's tariff for the day is not among `rows`."""
    def newest(found):
        found = [r for r in found if _valid(r, day)]
        return max(found, key=lambda r: str(r.get("ValidFrom"))) if found else None

    company = newest(r for r in rows if r.get("GLN_Number") == gln and r.get("ChargeTypeCode") == code)
    if company is None:
        return None
    hours = _hours(company)
    for charge in STATE_CHARGES:
        state = newest(r for r in rows if r.get("GLN_Number") == ENERGINET and r.get("ChargeTypeCode") == charge)
        if state is not None:
            hours = [a + b for a, b in zip(hours, _hours(state))]
    return [round(h, 6) for h in hours]


def tariff_name() -> str:
    held = store.state("tariff") or {}
    gln, code = chosen()
    return held.get("name", "") if held.get("key") == f"{gln}|{code}" else ""


def window() -> str:
    """How far back the chosen tariff's rows are asked for: 400 days, and as far before the
    first day fetched afterwards (backfill.py), as a row's ValidFrom can lie that far before a
    day it is valid on."""
    first = date.fromisoformat(store.today()) - timedelta(days=400)
    back = (store.state("backfill") or {}).get("start")
    if back:
        first = min(first, date.fromisoformat(back) - timedelta(days=400))
    return first.isoformat()


def _tariff() -> None:
    """The chosen tariff's rows: once a day, at once when Admin chose another, and when the
    days fetched afterwards reach further back than the rows."""
    gln, code = chosen()
    if not gln:
        _status.pop("tariff", None)
        return
    held = store.state("tariff") or {}
    wanted = window()
    if held.get("key") == f"{gln}|{code}" and not _due("tariff") and (held.get("from") or "9999") <= wanted:
        return
    params = {"filter": json.dumps({"ChargeType": ["D03"], "GLN_Number": [gln, ENERGINET],
                                    "ChargeTypeCode": [code, *STATE_CHARGES]}),
              "start": wanted, "end": "now+P400D", "limit": 5000}
    try:
        rows = source.fetch(PRICELIST, params=params).json().get("records") or []
    except (httpx.HTTPError, ValueError, AttributeError) as exc:
        _failed("tariff", exc)
        return
    company = [r for r in rows if r.get("GLN_Number") == gln and r.get("ChargeTypeCode") == code]
    if not company:
        _failed("tariff", "netselskabet har ingen tarif med den kode")
        return
    newest = max(company, key=lambda r: str(r.get("ValidFrom")))
    name = f"{newest.get('ChargeOwner') or gln}, {newest.get('Note') or code}"
    store.keep("tariff", {"key": f"{gln}|{code}", "name": name, "rows": rows, "at": time.time(), "from": wanted})
    _done("tariff", name)
    from . import backfill                  # the days before get the rows at once
    backfill.charges()


def tariff_choices(records: list[dict], day: str) -> list[dict]:
    """The household tariffs valid on `day`, one per company and code, for Admin to choose from."""
    seen: dict[str, dict] = {}
    for r in records:
        note = str(r.get("Note") or "")
        if not r.get("ChargeOwner") or not HOUSEHOLD.search(note) or NOT_HOUSEHOLD.search(note) or not _valid(r, day):
            continue
        key = f"{r.get('GLN_Number')}|{r.get('ChargeTypeCode')}"
        seen[key] = {"key": key, "owner": str(r["ChargeOwner"]).strip(), "note": note.strip()}
    return sorted(seen.values(), key=lambda c: (c["owner"].lower(), c["note"].lower()))


def _tariff_list(today: str) -> None:
    params = {"filter": json.dumps({"ChargeType": ["D03"]}), "start": "now-P400D", "end": "now+P1D",
              "columns": "ChargeOwner,GLN_Number,ChargeTypeCode,Note,ValidFrom,ValidTo", "limit": 100000}
    try:
        records = source.fetch(PRICELIST, params=params, timeout=60.0).json().get("records") or []
    except (httpx.HTTPError, ValueError, AttributeError) as exc:
        _failed("list", exc)
        return
    choices = tariff_choices(records, today)
    if not choices:
        _failed("list", "ingen husstandstariffer i svaret")
        return
    store.keep("tariffs", {"choices": choices, "at": time.time()})
    _done("list", f"{len(choices)} tariffer")


def tariff_list() -> list[dict]:
    return (store.state("tariffs") or {}).get("choices") or []


# ---- the spot prices, from DK live ----

def spot_days(prices: list[dict]) -> dict[str, list[float | None]]:
    """Each day's 24 Danish hours, each the mean of its quarters. On the day the clocks go
    back, the hour that comes twice is the mean of both."""
    tz = settings.tz()
    buckets: dict[str, list[list[float]]] = {}
    for p in prices:
        at = datetime.fromtimestamp(p["time"] / 1000, tz)
        buckets.setdefault(at.date().isoformat(), [[] for _ in range(24)])[at.hour].append(float(p["dkk"]))
    return {day: [round(sum(b) / len(b), 5) if b else None for b in hours] for day, hours in buckets.items()}


def spot_hours(prices: list[dict], day: str) -> list[float | None]:
    return spot_days(prices).get(day) or [None] * 24


def _fill(day: str) -> None:
    """The day's spot prices and charges, from what is already here: no upstream."""
    held = energy.get()
    hours = spot_hours(held.get("prices") or [], day)
    if any(h is not None for h in hours):
        before = store.spot_of(day) or [None] * 24
        merged = [h if h is not None else b for h, b in zip(hours, before)]
        store.set_spot(day, held.get("area") or settings.load().get("priceArea") or "DK1", merged)
        if day == store.today():
            _status["spot"] = {"name": NAMES["spot"], "ok": True, "text": f"{sum(h is not None for h in merged)} af 24 timer",
                               "at": int(time.time() * 1000), "lastOk": int(time.time() * 1000)}
    tariff = store.state("tariff") or {}
    gln, code = chosen()
    if gln and tariff.get("key") == f"{gln}|{code}":
        found = tariff_hours(tariff.get("rows") or [], day, gln, code)
        if found:
            store.set_tariff(day, tariff.get("name", ""), found)


def job() -> None:
    today = store.today()
    yesterday = (date.fromisoformat(today) - timedelta(days=1)).isoformat()
    store.start_day(today)
    if not auth.section_on("dklive"):
        energy.price_job()                      # DK live is off: its job asks for the prices here
    if _due("fuel"):
        _fuel(today)
    if _due("weather"):
        _weather(today)
    _tariff()
    if _due("list"):
        _tariff_list(today)
    for day in (yesterday, today):
        if store.has_day(day):
            _fill(day)
