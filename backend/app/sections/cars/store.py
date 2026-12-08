"""Bilregnskab's tables: one row a day from the first day the section ran, each person's
own cars, and what the job keeps between turns.

A day keeps its raw figures: the pump prices seen through the day, the mean temperature
at home, and the 24 hours' spot prices and grid charges. The costs are worked out when
asked for, with the asker's cars (model.py), so a person who corrects a car corrects the
whole log. Nothing is deleted: the log is for following the development.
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

SHOWN_DAYS = 400
CATALOGUE = Path(__file__).with_name("evs.json")


def migrate_1(con) -> None:
    con.executescript(SCHEMA)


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


def set_weather(day: str, temp: float, rain: float, snow: float) -> None:
    with db.connect() as con:
        con.execute("UPDATE car_days SET temp=?, rain=?, snow=?, updated_at=? WHERE day=?",
                    (round(temp, 2), round(rain, 2), round(snow, 2), db.utcnow(), day))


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
            "petrolSum": r["petrol_sum"], "petrolN": r["petrol_n"], "petrolLow": r["petrol_low"],
            "petrolHigh": r["petrol_high"], "dieselSum": r["diesel_sum"], "dieselN": r["diesel_n"],
            "dieselLow": r["diesel_low"], "dieselHigh": r["diesel_high"], "area": r["area"],
            "spot": json.loads(r["spot"]) if r["spot"] else None, "tariffName": r["tariff_name"],
            "tariff": json.loads(r["tariff"]) if r["tariff"] else None}


def days(limit: int = SHOWN_DAYS) -> list[dict]:
    """The log, oldest first."""
    with db.connect() as con:
        rows = con.execute("SELECT * FROM car_days ORDER BY day DESC LIMIT ?", (limit,)).fetchall()
    return [_day(r) for r in reversed(rows)]


# ---- the people's cars ----

def profile(user_id: int) -> dict:
    with db.connect() as con:
        r = con.execute("SELECT profile FROM car_profiles WHERE user_id=?", (user_id,)).fetchone()
    held = json.loads(r["profile"]) if r else {}
    for old, new in model.OLD_KEYS.items():         # litres per 100 km, as 0.11.0 kept them
        if old in held and new not in held and held[old]:
            held[new] = round(100 / float(held[old]), 1)
    if held.get(model.SHARED_KM):                   # one km a year for all the cars, before 0.13.0
        for key in model.KM_KEYS:
            held.setdefault(key, max(int(model.LIMITS[key][0]), int(held[model.SHARED_KM])))
    return {**model.DEFAULT_PROFILE, **{k: v for k, v in held.items() if k in model.DEFAULT_PROFILE}}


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


def log(user_id: int) -> dict:
    cars = profile(user_id)
    worked = [model.day_costs(d, cars, markup()) for d in days()]
    from . import sources                   # its status, and the tariff's name
    return {"profile": cars, "customised": customised(user_id), "defaults": model.DEFAULT_PROFILE,
            "markup": markup(), "tariff": sources.tariff_name(), "area": settings.load().get("priceArea") or "DK1",
            "days": worked, "months": model.months(worked, cars), "totals": model.totals(worked, cars),
            "fixedPer100": {car: model.fixed_per_100(cars, car) for car in model.CARS},
            "since": worked[0]["day"] if worked else None, "sources": sources.status()}


def today() -> str:
    return datetime.now(settings.tz()).date().isoformat()


def overview(me: dict) -> dict:
    """The newest day, worked out with the person's cars. Only the database: no upstream."""
    cars = profile(me["id"])
    recent = days(2)
    if not recent:
        return {"day": None}
    newest = model.day_costs(recent[-1], cars, markup())
    shown = ("day", "temp", "rangeKm", "range2Km", "ev", "evArrival", "ev2", "ev2Arrival", "petrol", "diesel", "evCold")
    return {**{k: newest[k] for k in shown},
            "names": {car: cars[f"{car}Name"] for car in ("ev", "ev2", "petrol", "diesel")}, "ev2On": cars["ev2On"],
            "fixedPer100": {car: model.fixed_per_100(cars, car) for car in ("ev", "ev2", "petrol", "diesel")},
            "mildRangeKm": model.range_km(cars, None), "mildRange2Km": model.range_km(cars, None, 2)}


@lru_cache(maxsize=1)
def catalogue() -> dict:
    """Open EV Data's electric cars, for the drop-down (tools/ev_catalogue.py makes the file)."""
    return json.loads(CATALOGUE.read_text(encoding="utf-8"))


def setup_status() -> dict:
    from . import sources
    name = sources.tariff_name()
    with db.connect() as con:
        first = con.execute("SELECT MIN(day) AS day FROM car_days").fetchone()["day"]
    started = f" Logger siden {first}." if first else ""
    if not name:
        return {"ok": False, "text": f"Vælg netselskabets tarif under Bilregnskab herunder.{started}"}
    return {"ok": True, "text": f"Tarif: {name}.{started}"}
