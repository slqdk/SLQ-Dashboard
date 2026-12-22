"""Bilregnskab's tables: one row a day from the first day the section ran, each person's
own cars, and what the job keeps between turns.

A day keeps its raw figures: the pump prices seen through the day, the temperature at home
hour by hour and as the day's mean, and the 24 hours' spot prices and grid charges. The costs are worked out when
asked for, with the asker's cars (model.py), so a person who corrects a car corrects the
whole log. Nothing is deleted: the log is for following the development. The half year
before the log began is fetched afterwards, once (backfill.py), into what is missing only,
and each day says what of it came that way.
"""
from __future__ import annotations

import json
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from ...core import db, settings
from . import model

SCHEMA = """
CREATE TABLE IF NOT EXISTS car_days (
    day         TEXT PRIMARY KEY,           -- the Danish date, YYYY-MM-DD
    temp        REAL,                       -- mean °C at home over the day's hours
    rain        REAL,                       -- mm
    snow        REAL,                       -- cm
    petrol_sum  REAL NOT NULL DEFAULT 0,    -- the day's pump prices, kr/l, as sum and count
    petrol_n    INTEGER NOT NULL DEFAULT 0,
    petrol_low  REAL,
    petrol_high REAL,
    diesel_sum  REAL NOT NULL DEFAULT 0,
    diesel_n    INTEGER NOT NULL DEFAULT 0,
    diesel_low  REAL,
    diesel_high REAL,
    area        TEXT,                       -- DK1 or DK2, of the spot prices
    spot        TEXT,                       -- JSON: 24 hourly spot prices, kr/kWh, Danish hours
    tariff_name TEXT,                       -- the grid tariff the charges are from
    tariff      TEXT,                       -- JSON: 24 hourly grid and state charges, kr/kWh, before VAT
    updated_at  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS car_profiles (
    user_id    INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    profile    TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS car_state (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    at    TEXT NOT NULL
);
"""

CATALOGUE = Path(__file__).with_name("evs.json")
HYBRIDS = Path(__file__).with_name("phevs.json")


def migrate_1(con) -> None:
    con.executescript(SCHEMA)


def migrate_2(con) -> None:
    """Each hour's temperature, so the day's is worked out from the hours the cars drive."""
    con.execute("ALTER TABLE car_days ADD COLUMN temp_hours TEXT")    # JSON: 24 hourly °C at home, Danish hours


def migrate_3(con) -> None:
    """What was fetched afterwards (backfill.py): the rows made then, the figures written
    then, and the Monday of the EU's week price where the fuel price is that."""
    con.execute("ALTER TABLE car_days ADD COLUMN backfilled INTEGER NOT NULL DEFAULT 0")   # 1: the row was made afterwards
    con.execute("ALTER TABLE car_days ADD COLUMN filled TEXT")        # JSON: the figures written afterwards
    con.execute("ALTER TABLE car_days ADD COLUMN fuel_week TEXT")     # the bulletin's Monday, YYYY-MM-DD


# ---- what the job keeps ----

def state(key: str):
    with db.connect() as con:
        r = con.execute("SELECT value FROM car_state WHERE key=?", (key,)).fetchone()
    return json.loads(r["value"]) if r else None


def keep(key: str, value) -> None:
    with db.connect() as con:
        con.execute("INSERT INTO car_state (key, value, at) VALUES (?,?,?)"
                    " ON CONFLICT (key) DO UPDATE SET value=excluded.value, at=excluded.at",
                    (key, json.dumps(value), db.utcnow()))


# ---- the days ----

def start_day(day: str) -> None:
    with db.connect() as con:
        con.execute("INSERT OR IGNORE INTO car_days (day, updated_at) VALUES (?,?)", (day, db.utcnow()))


def has_day(day: str) -> bool:
    with db.connect() as con:
        return con.execute("SELECT 1 FROM car_days WHERE day=?", (day,)).fetchone() is not None


def add_fuel(day: str, petrol: float | None, diesel: float | None) -> None:
    """One look at the pumps: the day's price is the mean of what was seen through it."""
    with db.connect() as con:
        for name, price in (("petrol", petrol), ("diesel", diesel)):
            if price is None:
                continue
            con.execute(f"UPDATE car_days SET {name}_sum={name}_sum+?, {name}_n={name}_n+1,"
                        f" {name}_low=MIN(COALESCE({name}_low, ?), ?), {name}_high=MAX(COALESCE({name}_high, ?), ?),"
                        " updated_at=? WHERE day=?", (price, price, price, price, price, db.utcnow(), day))


def set_weather(day: str, temp: float, rain: float, snow: float, hours: list | None = None) -> None:
    """The day's mean, rain and snow, and its hours' temperatures (None where one is missing)."""
    kept = json.dumps([None if h is None else round(h, 2) for h in hours]) if hours else None
    with db.connect() as con:
        con.execute("UPDATE car_days SET temp=?, rain=?, snow=?, temp_hours=COALESCE(?, temp_hours), updated_at=? WHERE day=?",
                    (round(temp, 2), round(rain, 2), round(snow, 2), kept, db.utcnow(), day))


def spot_of(day: str) -> list | None:
    with db.connect() as con:
        r = con.execute("SELECT spot FROM car_days WHERE day=?", (day,)).fetchone()
    return json.loads(r["spot"]) if r and r["spot"] else None


def set_spot(day: str, area: str, hours: list) -> None:
    with db.connect() as con:
        con.execute("UPDATE car_days SET area=?, spot=?, updated_at=? WHERE day=?",
                    (area, json.dumps(hours), db.utcnow(), day))


def set_tariff(day: str, name: str, hours: list) -> None:
    with db.connect() as con:
        con.execute("UPDATE car_days SET tariff_name=?, tariff=?, updated_at=? WHERE day=?",
                    (name, json.dumps(hours), db.utcnow(), day))


def _day(r) -> dict:
    return {"day": r["day"], "temp": r["temp"], "rain": r["rain"], "snow": r["snow"],
            "tempHours": json.loads(r["temp_hours"]) if r["temp_hours"] else None,
            "petrolSum": r["petrol_sum"], "petrolN": r["petrol_n"], "petrolLow": r["petrol_low"],
            "petrolHigh": r["petrol_high"], "dieselSum": r["diesel_sum"], "dieselN": r["diesel_n"],
            "dieselLow": r["diesel_low"], "dieselHigh": r["diesel_high"], "area": r["area"],
            "spot": json.loads(r["spot"]) if r["spot"] else None, "tariffName": r["tariff_name"],
            "tariff": json.loads(r["tariff"]) if r["tariff"] else None,
            "backfilled": bool(r["backfilled"]), "filled": json.loads(r["filled"]) if r["filled"] else [],
            "fuelWeek": r["fuel_week"]}


# ---- what was fetched afterwards (backfill.py): only what is missing is written ----

def _made(con, day: str) -> None:
    """The day's row, made afterwards if the log did not have it."""
    con.execute("INSERT OR IGNORE INTO car_days (day, updated_at, backfilled) VALUES (?,?,1)", (day, db.utcnow()))


def make_day(day: str) -> None:
    """A day made afterwards, for the daily job to finish (yesterday)."""
    with db.connect() as con:
        _made(con, day)


def _noted(filled: str | None, figure: str) -> str:
    said = json.loads(filled) if filled else []
    return json.dumps(said if figure in said else [*said, figure])


def _unnoted(filled: str | None, figure: str) -> str | None:
    said = [f for f in (json.loads(filled) if filled else []) if f != figure]
    return json.dumps(said) if said else None


def fill_weather(found: dict[str, tuple]) -> int:
    """{day: (mean °C, rain, snow, the 24 hours)} into the days without their hours. A day
    that has its mean keeps it; the hours are what was missing."""
    written = 0
    with db.connect() as con:
        for day, (temp, rain, snow, hours) in sorted(found.items()):
            _made(con, day)
            r = con.execute("SELECT temp_hours, filled FROM car_days WHERE day=?", (day,)).fetchone()
            if r["temp_hours"]:
                continue
            kept = json.dumps([None if h is None else round(h, 2) for h in hours])
            con.execute("UPDATE car_days SET temp=COALESCE(temp, ?), rain=COALESCE(rain, ?), snow=COALESCE(snow, ?),"
                        " temp_hours=?, filled=?, updated_at=? WHERE day=?",
                        (round(temp, 2), round(rain, 2), round(snow, 2), kept, _noted(r["filled"], "temp"), db.utcnow(), day))
            written += 1
    return written


def fill_spot(found: dict[str, list], area: str) -> int:
    """{day: the 24 hours' spot prices} into the hours a day is without; known hours stay."""
    written = 0
    with db.connect() as con:
        for day, hours in sorted(found.items()):
            if all(h is None for h in hours):
                continue
            _made(con, day)
            r = con.execute("SELECT spot, filled FROM car_days WHERE day=?", (day,)).fetchone()
            held = json.loads(r["spot"]) if r["spot"] else [None] * 24
            merged = [b if b is not None else h for b, h in zip(held, hours)]
            if merged == held:
                continue
            con.execute("UPDATE car_days SET area=COALESCE(area, ?), spot=?, filled=?, updated_at=? WHERE day=?",
                        (area, json.dumps(merged), _noted(r["filled"], "spot"), db.utcnow(), day))
            written += 1
    return written


def _set_fuel(con, day: str, name: str, price: float | None) -> None:
    if price is None:
        con.execute(f"UPDATE car_days SET {name}_sum=0, {name}_n=0, {name}_low=NULL, {name}_high=NULL WHERE day=?", (day,))
    else:
        con.execute(f"UPDATE car_days SET {name}_sum=?, {name}_n=1, {name}_low=?, {name}_high=? WHERE day=?",
                    (price, price, price, day))


def fill_fuel(found: dict[str, tuple], start: str, end: str) -> tuple[int, int]:
    """{day: (petrol, diesel, the bulletin's Monday)} into the days from `start` to `end` that no
    pump price was seen on. A price from the bulletin is the backfill's own (`fuel_week`): a newer
    reading replaces it, and takes it back from a day it no longer reaches. A price seen at the
    pumps is never touched. Returns (days written, days taken back)."""
    written = taken_back = 0
    with db.connect() as con:
        own = {r["day"]: r for r in con.execute(
            "SELECT day, petrol_sum, petrol_n, diesel_sum, diesel_n, fuel_week, filled FROM car_days"
            " WHERE fuel_week IS NOT NULL AND day BETWEEN ? AND ?", (start, end)).fetchall()}
        for day in sorted(own.keys() - found.keys()):
            for name in ("petrol", "diesel"):
                _set_fuel(con, day, name, None)
            con.execute("UPDATE car_days SET fuel_week=NULL, filled=?, updated_at=? WHERE day=?",
                        (_unnoted(own[day]["filled"], "fuel"), db.utcnow(), day))
            taken_back += 1
        for day, (petrol, diesel, monday) in sorted(found.items()):
            if day in own:
                r = own[day]
                held = tuple(r[f"{n}_sum"] if r[f"{n}_n"] else None for n in ("petrol", "diesel"))
                if held == (petrol, diesel) and r["fuel_week"] == monday:
                    continue
                for name, price in (("petrol", petrol), ("diesel", diesel)):
                    _set_fuel(con, day, name, price)
                some = petrol is not None or diesel is not None
                con.execute("UPDATE car_days SET fuel_week=?, filled=?, updated_at=? WHERE day=?",
                            (monday if some else None, _noted(r["filled"], "fuel") if some else _unnoted(r["filled"], "fuel"),
                             db.utcnow(), day))
                written += 1
                continue
            if petrol is None and diesel is None:
                continue
            _made(con, day)
            r = con.execute("SELECT petrol_n, diesel_n, filled FROM car_days WHERE day=?", (day,)).fetchone()
            wrote = False
            for name, price in (("petrol", petrol), ("diesel", diesel)):
                if price is None or r[f"{name}_n"]:
                    continue
                _set_fuel(con, day, name, price)
                wrote = True
            if wrote:
                con.execute("UPDATE car_days SET fuel_week=?, filled=?, updated_at=? WHERE day=?",
                            (monday, _noted(r["filled"], "fuel"), db.utcnow(), day))
                written += 1
    return written, taken_back


def logged_fuel(days: list[str]) -> dict[str, tuple[float | None, float | None]]:
    """{day: (petrol, diesel)} for those of `days` with prices seen at the pumps, OK's own."""
    if not days:
        return {}
    with db.connect() as con:
        rows = con.execute(f"SELECT day, petrol_sum, petrol_n, diesel_sum, diesel_n FROM car_days WHERE fuel_week IS NULL"
                           f" AND (petrol_n > 0 OR diesel_n > 0) AND day IN ({','.join('?' * len(days))})", days).fetchall()
    return {r["day"]: (r["petrol_sum"] / r["petrol_n"] if r["petrol_n"] else None,
                       r["diesel_sum"] / r["diesel_n"] if r["diesel_n"] else None) for r in rows}


def without_tariff(start: str, end: str) -> list[str]:
    with db.connect() as con:
        rows = con.execute("SELECT day FROM car_days WHERE tariff IS NULL AND day BETWEEN ? AND ? ORDER BY day",
                           (start, end)).fetchall()
    return [r["day"] for r in rows]


def fill_tariff(day: str, name: str, hours: list) -> None:
    """The charges into a day the log has without them: no row is made for them."""
    with db.connect() as con:
        r = con.execute("SELECT tariff, filled FROM car_days WHERE day=?", (day,)).fetchone()
        if r is None or r["tariff"]:
            return
        con.execute("UPDATE car_days SET tariff_name=?, tariff=?, filled=?, updated_at=? WHERE day=?",
                    (name, json.dumps(hours), _noted(r["filled"], "tariff"), db.utcnow(), day))


def days(limit: int | None = None) -> list[dict]:
    """The log, oldest first: all of it, or the newest `limit` days."""
    with db.connect() as con:
        rows = con.execute("SELECT * FROM car_days ORDER BY day DESC LIMIT ?", (-1 if limit is None else limit,)).fetchall()
    return [_day(r) for r in reversed(rows)]


HAVING = {"temp": "temp_hours IS NOT NULL", "spot": "spot IS NOT NULL", "tariff": "tariff IS NOT NULL",
          "fuel": "(petrol_n > 0 OR diesel_n > 0)"}


def count_days(start: str, end: str, figure: str) -> int:
    """How many days from `start` to `end` have `figure` (a key of HAVING)."""
    with db.connect() as con:
        return con.execute(f"SELECT COUNT(*) AS n FROM car_days WHERE {HAVING[figure]} AND day BETWEEN ? AND ?",
                           (start, end)).fetchone()["n"]


# ---- the people's cars ----

def profile(user_id: int) -> dict:
    with db.connect() as con:
        r = con.execute("SELECT profile FROM car_profiles WHERE user_id=?", (user_id,)).fetchone()
    held = json.loads(r["profile"]) if r else {}
    # Cars saved before the two groups (0.14.0) keep what still has a place, the electric
    # cars; the rest starts as the typical cars, and is written in again. In 0.14 the
    # secondary group was on or off as one.
    if held.get("secondOn") is False:
        held.setdefault("ev2On", False)
        held.setdefault("fuel2On", False)
    # Until 0.18 both electric cars had one charging loss: now each has its own, from it. And
    # each group had km a year: now km a day, the year 365 of them.
    if "chargeLoss" in held:
        held.setdefault("evLoss", held["chargeLoss"])
        held.setdefault("ev2Loss", held["chargeLoss"])
    for year, day in (("km", "kmDay"), ("km2", "kmDay2")):
        if isinstance(held.get(year), (int, float)) and not isinstance(held[year], bool):
            held.setdefault(day, max(1.0, round(held[year] / 365, 1)))
    # Until 0.19 a car had no time at a fast charger: one from the list has the list's.
    for car in ("ev", "ev2"):
        if held and f"{car}Fast" not in held:
            fast = listed_fast(held.get(f"{car}Model"), held.get(f"{car}Name"))
            if fast:
                held[f"{car}Fast"] = float(fast)
    return {**model.DEFAULT_PROFILE, **{k: v for k, v in held.items() if k in model.DEFAULT_PROFILE}}


def listed_fast(model_id: str | None, name: str | None) -> int | None:
    """The list's minutes from 10 to 80 % for a car chosen from it: by its id, or by the name the
    list gave it, which stays when a figure of the person's own lets go of the id."""
    cars = catalogue()["cars"]
    for car in cars:
        if model_id and car["id"] == model_id:
            return car["fast"]
    for car in cars:
        full = f"{car['brand']} {car['model']}"
        if name and name == (full if len(full) <= 40 else f"{full[:39]}…"):
            return car["fast"]
    return None


def save_profile(user_id: int, patch: dict) -> dict:
    """Raises model.Invalid."""
    cars = model.clean_profile(patch, profile(user_id))
    with db.connect() as con:
        con.execute("INSERT INTO car_profiles (user_id, profile, updated_at) VALUES (?,?,?)"
                    " ON CONFLICT (user_id) DO UPDATE SET profile=excluded.profile, updated_at=excluded.updated_at",
                    (user_id, json.dumps(cars), db.utcnow()))
    return cars


def clear_profile(user_id: int) -> None:
    with db.connect() as con:
        con.execute("DELETE FROM car_profiles WHERE user_id=?", (user_id,))


def customised(user_id: int) -> bool:
    with db.connect() as con:
        return con.execute("SELECT 1 FROM car_profiles WHERE user_id=?", (user_id,)).fetchone() is not None


# ---- what the page and the overview get ----

def markup() -> float:
    return float(settings.load().get("carMarkup") or 0.0)


def _compact(day: dict) -> dict:
    """A worked-out day as the page gets it: figures to six decimals, which no one reads past,
    so two years of days stay a few hundred kB. The months and totals are worked out first."""
    return {k: round(v, 6) if isinstance(v, float) else v for k, v in day.items()}


def log(user_id: int) -> dict:
    cars = profile(user_id)
    raw = days()
    worked = [model.day_costs(d, cars, markup()) for d in raw]
    temp = model.driving_temp(raw[-1]) if raw else None
    tied = [{"n": n, **one, "year": model.tied_up_year(raw, cars, n)}
            for n in (1, 2) if (one := model.tied_up(cars, temp, n))]
    from . import backfill, sources         # their status, and the tariff's name
    logged = [d["day"] for d in worked if not d["backfilled"]]
    return {"profile": cars, "customised": customised(user_id), "defaults": model.DEFAULT_PROFILE,
            "markup": markup(), "tariff": sources.tariff_name(), "area": settings.load().get("priceArea") or "DK1",
            "days": [_compact(d) for d in worked], "months": model.months(worked, cars), "totals": model.totals(worked, cars),
            "fixedPer100": {car: model.fixed_per_100(cars, car) for car in model.CARS},
            "tiedUp": tied,
            "since": worked[0]["day"] if worked else None, "loggedSince": logged[0] if logged else None,
            "sources": sources.status() + backfill.status()}


def today() -> str:
    return datetime.now(settings.tz()).date().isoformat()


def overview(me: dict) -> dict:
    """The newest day, worked out with the person's cars. Only the database: no upstream."""
    cars = profile(me["id"])
    recent = days(2)
    if not recent:
        return {"day": None}
    newest = model.day_costs(recent[-1], cars, markup())
    shown = ("day", "temp", "rangeKm", "range2Km", "ev", "evArrival", "fuel", "ev2", "ev2Arrival", "fuel2", "evCold")
    first, second = model.electric_car(cars, 1), model.electric_car(cars, 2)
    return {**{k: newest[k] for k in shown},
            "names": {"ev": cars[f"{first}Name"], "fuel": cars["fuelName"], "ev2": cars[f"{second}Name"],
                      "fuel2": cars["fuel2Name"]},
            "on": {car: cars[f"{car}On"] for car in ("ev", "fuel", "ev2", "fuel2")},
            "kmDay": cars["kmDay"], "kmDay2": cars["kmDay2"],
            "hybrid": {"ev": cars["evHybrid"], "ev2": cars["ev2Hybrid"]},
            "fixedPer100": {car: model.fixed_per_100(cars, car) for car in ("ev", "fuel", "ev2", "fuel2")},
            "mildRangeKm": model.range_km(cars, None, first), "mildRange2Km": model.range_km(cars, None, second)}


@lru_cache(maxsize=1)
def catalogue() -> dict:
    """The drop-down's cars: Open EV Data's electric cars (tools/ev_catalogue.py makes the file),
    and the plug-in hybrids from the EU's figures for the cars registered in Denmark
    (tools/phev_catalogue.py), none until that file is there."""
    cars = json.loads(CATALOGUE.read_text(encoding="utf-8"))
    hybrids = json.loads(HYBRIDS.read_text(encoding="utf-8")) if HYBRIDS.exists() else {}
    return {**cars, "hybrids": hybrids.get("cars", []), "hybridsSource": hybrids.get("source")}


def setup_status() -> dict:
    from . import sources
    name = sources.tariff_name()
    with db.connect() as con:
        first = con.execute("SELECT MIN(day) AS day FROM car_days WHERE backfilled=0").fetchone()["day"]
        back = con.execute("SELECT MIN(day) AS day FROM car_days WHERE backfilled=1").fetchone()["day"]
    started = (f" Logger siden {first}, hentet bagud fra {back}." if first and back else f" Logger siden {first}." if first
               else f" Hentet bagud fra {back}." if back else "")
    if not name:
        return {"ok": False, "text": f"Vælg netselskabets tarif under Bilregnskab herunder.{started}"}
    return {"ok": True, "text": f"Tarif: {name}.{started}"}
