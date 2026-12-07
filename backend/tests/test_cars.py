"""Bilregnskab: the cost model, reading the sources, the job that logs a day, and the API."""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone

import httpx
import pytest

GLN = "5790000000001"
ENERGINET = "5790000432752"
NIGHT, DAY, PEAK = 0.05, 0.15, 0.45


def _hours(night: float, day: float, peak: float) -> dict:
    """Price1 is 00-01: night until six, peak from 17 to 21, as Tarifmodel 3.0 has it."""
    out = {}
    for hour in range(24):
        out[f"Price{hour + 1}"] = night if hour < 6 else peak if 17 <= hour < 21 else day
    return out


def _flat(price: float) -> dict:
    return {"Price1": price, **{f"Price{h}": None for h in range(2, 25)}}


TARIFF_ROWS = [
    {"ChargeOwner": "Net A/S", "GLN_Number": GLN, "ChargeTypeCode": "C", "Note": "Nettarif C",
     "ValidFrom": "2026-04-01T00:00:00", "ValidTo": "2026-10-01T00:00:00", **_hours(0.04, 0.10, 0.30)},
    {"ChargeOwner": "Net A/S", "GLN_Number": GLN, "ChargeTypeCode": "C", "Note": "Nettarif C",
     "ValidFrom": "2026-10-01T00:00:00", "ValidTo": "2027-04-01T00:00:00", **_hours(NIGHT, DAY, PEAK)},
    {"ChargeOwner": None, "GLN_Number": ENERGINET, "ChargeTypeCode": "40000", "Note": "Transmissions nettarif",
     "ValidFrom": "2026-01-01T00:00:00", "ValidTo": "2027-01-01T00:00:00", **_flat(0.043)},
    {"ChargeOwner": None, "GLN_Number": ENERGINET, "ChargeTypeCode": "41000", "Note": "Systemtarif",
     "ValidFrom": "2026-01-01T00:00:00", "ValidTo": "2027-01-01T00:00:00", **_flat(0.072)},
    {"ChargeOwner": None, "GLN_Number": ENERGINET, "ChargeTypeCode": "EA-001", "Note": "Elafgift",
     "ValidFrom": "2026-01-01T00:00:00", "ValidTo": "2028-01-01T00:00:00", **_flat(0.008)},
    {"ChargeOwner": None, "GLN_Number": ENERGINET, "ChargeTypeCode": "45012", "Note": "Balancetarif for produktion",
     "ValidFrom": "2026-01-01T00:00:00", "ValidTo": "2027-01-01T00:00:00", **_flat(0.0053)},
]
STATE = 0.043 + 0.072 + 0.008


# ---------- the model ----------

def test_cold_counts_below_fifteen_degrees_and_stops_at_minus_fifteen():
    from app.sections.cars import model
    assert model.cold(15, 0.25) == model.cold(25, 0.25) == model.cold(None, 0.25) == 1.0
    assert model.cold(-5, 0.25) == pytest.approx(1.25)
    assert model.cold(5, 0.25) == pytest.approx(1.125)
    assert model.cold(-15, 0.25) == model.cold(-30, 0.25) == pytest.approx(1.375)


def test_an_electric_car_goes_shorter_in_the_cold_and_a_heat_pump_helps():
    from app.sections.cars import model
    cars = dict(model.DEFAULT_PROFILE, evKwh=17.0, evBattery=60.0, chargeLoss=10.0)
    assert model.range_km(dict(cars, evHeatPump=True), 20) == pytest.approx(60 / 17 * 100)
    assert model.range_km(dict(cars, evHeatPump=False), -5) == pytest.approx(60 / (17 * 1.25) * 100)
    assert model.range_km(dict(cars, evHeatPump=True), -5) == pytest.approx(60 / (17 * 1.15) * 100)
    assert model.ev_kwh(dict(cars, evHeatPump=True), -5) == pytest.approx(17 * 1.15 * 1.1)


def test_charging_takes_the_cheapest_hours_at_home_or_starts_on_coming_home():
    from app.sections.cars import model
    prices = [1.0] * 24
    prices[3], prices[4], prices[12], prices[17] = 0.2, 0.4, 0.01, 3.0     # noon is cheap, but the car is away
    order = sorted((h for h in model.HOME_HOURS if prices[h] is not None), key=lambda h: prices[h])
    assert model.charging(prices, order, 5, 11) == pytest.approx(0.2)
    assert model.charging(prices, order, 15, 11) == pytest.approx((11 * 0.2 + 4 * 0.4) / 15)
    assert model.charging(prices, model.ARRIVAL_ORDER, 5, 11) == pytest.approx(3.0)
    assert model.charging(prices, model.ARRIVAL_ORDER, 15, 11) == pytest.approx((11 * 3.0 + 4 * 1.0) / 15)
    assert model.charging([None] * 24, order, 5, 11) is None
    assert model.charging(prices, order, 0, 11) == pytest.approx(0.2)           # no driving still has a price


def test_the_bill_adds_the_charges_the_power_companys_addition_and_vat():
    from app.sections.cars import model
    assert model.hour_prices([0.5] * 24, [0.3] * 24, 4.0)[0] == pytest.approx((0.5 + 0.3 + 0.04) * 1.25)
    assert model.hour_prices([0.5] * 23 + [None], [0.3] * 24, 0)[23] is None
    assert model.hour_prices(None, [0.3] * 24, 0) == [None] * 24


def _day(**extra) -> dict:
    spot = [0.5] * 24
    spot[3], spot[17] = 0.1, 1.5
    tariff = [0.2 if h < 6 else 0.6 if 17 <= h < 21 else 0.3 for h in range(24)]
    return {"day": "2026-12-07", "temp": -5.0, "rain": 1.0, "snow": 0.0, "spot": spot, "tariff": tariff,
            "petrolSum": 13.49 + 13.69, "petrolN": 2, "dieselSum": 12.29, "dieselN": 1, **extra}


def test_a_day_costs_what_its_prices_and_its_cold_say():
    from app.sections.cars import model
    cars = dict(model.DEFAULT_PROFILE)                     # 15,000 km, 17 kWh, heat pump, 90 % at home
    got = model.day_costs(_day(), cars, 0.0)
    per_100 = 17 * 1.15 * 1.1
    smart, arrival = (0.1 + 0.2) * 1.25, (1.5 + 0.6) * 1.25
    assert got["evKwh"] == pytest.approx(per_100)
    assert got["elSmart"] == pytest.approx(smart) and got["elArrival"] == pytest.approx(arrival)
    assert got["ev"] == pytest.approx(per_100 * (0.9 * smart + 0.1 * 3.5))
    assert got["evArrival"] == pytest.approx(per_100 * (0.9 * arrival + 0.1 * 3.5))
    assert got["petrol"] == pytest.approx(100 / 18 * 1.06 * 13.59)              # 18 km/l
    assert got["diesel"] == pytest.approx(100 / 22 * 1.06 * 12.29)              # 22 km/l
    assert got["evCold"] == pytest.approx(0.15) and got["fuelCold"] == pytest.approx(0.06)
    nothing = model.day_costs({"day": "2026-12-08"}, cars, 0.0)
    assert [nothing[c] for c in model.CARS] == [None] * 4
    assert model.day_costs(_day(), dict(cars, homeShare=0), 0.0)["ev"] == pytest.approx(per_100 * 3.5)


def test_months_and_totals_count_at_the_persons_km_and_fixed_costs():
    from app.sections.cars import model
    cars = dict(model.DEFAULT_PROFILE, kmPerYear=36500, petrolFixed=3650.0)
    days = [{"day": "2026-12-07", "ev": 20.0, "evArrival": 50.0, "petrol": 80.0, "diesel": None},
            {"day": "2026-12-08", "ev": 30.0, "evArrival": 60.0, "petrol": 90.0, "diesel": 60.0},
            {"day": "2027-01-01", "ev": 10.0, "evArrival": 40.0, "petrol": 70.0, "diesel": 55.0}]
    months = model.months(days, cars)
    assert [m["month"] for m in months] == ["2027-01", "2026-12"]
    december = months[1]
    assert december["days"] == 2 and december["ev"] == pytest.approx(25.0) and december["diesel"] == pytest.approx(60.0)
    assert december["petrolMonth"] == pytest.approx(85.0 * 100 / 12 * 365 / 100 + 3650 / 12)
    totals = model.totals(days, cars)
    assert totals["ev"] == pytest.approx(100 * (20 + 30 + 10) / 100)          # 100 km a day
    assert totals["petrol"] == pytest.approx(80 + 90 + 70 + 3 * 10)            # 10 kr a day fixed
    assert totals["diesel"] == pytest.approx(60 + 55)


@pytest.mark.parametrize("patch,problem", [
    ({"wheels": 4}, "Ukendt indstilling: wheels."),
    ({"evKwh": 2}, "Elbilens forbrug skal være mellem 8 og 40."),
    ({"evKwh": "mange"}, "Elbilens forbrug skal være et tal."),
    ({"evHeatPump": "ja"}, "Varmepumpe skal være ja eller nej."),
    ({"kmPerYear": True}, "Km om året skal være et tal."),
    ({"petrolKmL": 99}, "Benzinbilens km/l skal være mellem 4 og 50."),
])
def test_a_car_setting_out_of_bounds_is_refused(patch, problem):
    from app.sections.cars import model
    with pytest.raises(model.Invalid, match=problem):
        model.clean_profile(patch)


# ---------- reading the sources ----------

OK_ANSWER = {"items": [
    {"prices": [{"product_name": "Blyfri 95", "price": 13.49}, {"product_name": "Svovlfri Diesel", "price": 12.29},
                {"product_name": "Oktan 100", "price": 14.49}]},
    {"prices": [{"product_name": "Blyfri 95", "price": 13.59}, {"product_name": "Blyfri 95", "price": 99.0}]},
    {"prices": [{"product_name": "Blyfri 95", "price": None}]},
]}


def test_the_pump_price_is_the_median_over_the_stations():
    from app.sections.cars import sources
    assert sources.pump_prices(OK_ANSWER) == (pytest.approx(13.54), pytest.approx(12.29))
    assert sources.pump_prices({}) == (None, None)


def _weather(days: list[str], temps: list[float], hours: int = 24) -> dict:
    times, temp, rain, snow = [], [], [], []
    for day, t in zip(days, temps):
        for hour in range(hours):
            times.append(f"{day}T{hour:02d}:00")
            temp.append(t + (1 if hour % 2 else -1))
            rain.append(0.5)
            snow.append(0.0 if t > 0 else 0.1)
    return {"hourly": {"time": times, "temperature_2m": temp, "precipitation": rain, "snowfall": snow}}


def test_the_days_temperature_is_the_mean_of_its_hours():
    from app.sections.cars import sources
    got = sources.weather_days(_weather(["2026-12-06", "2026-12-07"], [2.0, -3.0]))
    assert got["2026-12-06"] == (pytest.approx(2.0), pytest.approx(12.0), pytest.approx(0.0))
    assert got["2026-12-07"][0] == pytest.approx(-3.0) and got["2026-12-07"][2] == pytest.approx(2.4)
    assert sources.weather_days(_weather(["2026-12-07"], [1.0], hours=10)) == {}      # too few hours


def test_the_charges_are_the_household_tariff_valid_that_day_and_the_states():
    from app.sections.cars import sources
    winter = sources.tariff_hours(TARIFF_ROWS, "2026-12-07", GLN, "C")
    assert winter[0] == pytest.approx(NIGHT + STATE) and winter[12] == pytest.approx(DAY + STATE)
    assert winter[17] == pytest.approx(PEAK + STATE) and winter[21] == pytest.approx(DAY + STATE)
    summer = sources.tariff_hours(TARIFF_ROWS, "2026-06-01", GLN, "C")
    assert summer[18] == pytest.approx(0.30 + STATE)
    assert sources.tariff_hours(TARIFF_ROWS, "2026-12-07", GLN, "X") is None
    assert sources.tariff_hours(TARIFF_ROWS, "2027-05-01", GLN, "C") is None          # no tariff known yet


def test_admin_chooses_among_the_household_tariffs_valid_now():
    from app.sections.cars import sources
    rows = TARIFF_ROWS + [
        {"ChargeOwner": "Net A/S", "GLN_Number": GLN, "ChargeTypeCode": "CP", "Note": "Nettarif C Produktion",
         "ValidFrom": "2026-10-01T00:00:00", "ValidTo": None},
        {"ChargeOwner": "Andet Net A/S", "GLN_Number": "5790000000002", "ChargeTypeCode": "C-Tarif",
         "Note": "C-Kunde Nettarif", "ValidFrom": "2025-01-01T00:00:00", "ValidTo": None},
        {"ChargeOwner": "Andet Net A/S", "GLN_Number": "5790000000002", "ChargeTypeCode": "B", "Note": "Nettarif B høj",
         "ValidFrom": "2025-01-01T00:00:00", "ValidTo": None},
    ]
    assert sources.tariff_choices(rows, "2026-12-07") == [
        {"key": "5790000000002|C-Tarif", "owner": "Andet Net A/S", "note": "C-Kunde Nettarif"},
        {"key": f"{GLN}|C", "owner": "Net A/S", "note": "Nettarif C"},
    ]


def _ms(at: datetime) -> int:
    return int(at.timestamp() * 1000)


def test_the_spot_price_of_an_hour_is_the_mean_of_its_quarters_in_danish_hours():
    from app.sections.cars import sources
    start = datetime(2026, 12, 6, 23, 0, tzinfo=timezone.utc)               # midnight in Denmark
    prices = [{"time": _ms(start + timedelta(minutes=15 * q)), "dkk": 0.1 * (q % 4)} for q in range(96)]
    hours = sources.spot_hours(prices, "2026-12-07")
    assert hours[0] == pytest.approx(0.15) and hours[23] == pytest.approx(0.15)
    assert sources.spot_hours(prices, "2026-12-08") == [None] * 24


def test_on_the_day_the_clocks_go_back_the_hour_that_comes_twice_is_the_mean_of_both():
    from app.sections.cars import sources
    start = datetime(2026, 10, 24, 22, 0, tzinfo=timezone.utc)              # midnight, summer time
    prices = [{"time": _ms(start + timedelta(hours=h)), "dkk": float(h)} for h in range(25)]
    hours = sources.spot_hours(prices, "2026-10-25")
    assert hours[1] == 1.0 and hours[2] == pytest.approx((2.0 + 3.0) / 2) and hours[3] == 4.0


# ---------- the job ----------

class _Answer:
    def __init__(self, data):
        self._data = data

    def json(self):
        return self._data


def _today() -> str:
    from app.sections.cars import store
    return store.today()


def _spot_for(day: str) -> list[dict]:
    from app.core import settings
    start = datetime.combine(date.fromisoformat(day), datetime.min.time(), settings.tz())
    return [{"time": _ms(start + timedelta(minutes=15 * q)), "dkk": 0.5} for q in range(96)]


@pytest.fixture
def upstream(fresh_db, monkeypatch):
    """Every source the job asks, standing in, with what each was asked."""
    from app.sections.cars import sources
    from app.sections.dklive import energy
    asked: list[tuple[str, dict]] = []
    today = _today()
    yesterday = (date.fromisoformat(today) - timedelta(days=1)).isoformat()
    answers = {"fail": set()}

    def fetch(url, params=None, headers=None, timeout=None):
        params = params or {}
        name = ("ok" if url == sources.OK_FUEL else "weather" if url == sources.OPEN_METEO
                else "list" if "columns" in params else "tariff")
        asked.append((name, params))
        if name in answers["fail"]:
            raise httpx.ConnectError("no route to http://example.invalid?key=secret")
        if name == "ok":
            return _Answer(OK_ANSWER)
        if name == "weather":
            return _Answer(_weather([yesterday, today], [1.0, -2.0]))
        return _Answer({"records": TARIFF_ROWS})

    monkeypatch.setattr(sources.source, "fetch", fetch)
    energy._cache = {**energy._cache, "area": "DK1", "prices": _spot_for(yesterday) + _spot_for(today)}
    return {"asked": asked, "answers": answers, "today": today, "yesterday": yesterday}


def _row(day: str) -> dict:
    from app.sections.cars import store
    return next(d for d in store.days() if d["day"] == day)


def test_the_job_logs_the_day_from_every_source(upstream):
    from app.core import settings
    from app.sections.cars import sources, store
    settings.save({"carTariff": f"{GLN}|C", "carMarkup": 5})
    sources.job()
    day = _row(upstream["today"])
    assert (day["petrolN"], day["petrolSum"], day["dieselSum"]) == (1, pytest.approx(13.54), pytest.approx(12.29))
    assert day["temp"] == pytest.approx(-2.0)
    assert day["spot"] == [0.5] * 24 and day["area"] == "DK1"
    assert day["tariffName"] == "Net A/S, Nettarif C"
    assert len(day["tariff"]) == 24 and day["tariff"][18] > day["tariff"][3]
    names = [name for name, _ in upstream["asked"]]
    assert sorted(names) == ["list", "ok", "tariff", "weather"]
    assert [d["day"] for d in store.days()] == [upstream["today"]]      # the log starts the day it first ran


def test_each_source_is_asked_no_more_often_than_it_changes(upstream):
    from app.core import settings
    from app.sections.cars import sources
    settings.save({"carTariff": f"{GLN}|C"})
    sources.job()
    sources.job()
    assert sorted(name for name, _ in upstream["asked"]) == ["list", "ok", "tariff", "weather"]
    settings.save({"carTariff": "5790000000002|C-Tarif"})             # another tariff: asked at once
    sources.job()
    assert [name for name, _ in upstream["asked"]].count("tariff") == 2
    sources.reset()                                                     # a restart: the tariffs are kept
    settings.save({"carTariff": f"{GLN}|C"})
    upstream["asked"].clear()
    sources.job()
    assert "list" not in [name for name, _ in upstream["asked"]]


def test_a_source_that_fails_is_said_by_the_kind_of_error_never_its_text(upstream):
    from app.core import logs
    from app.sections.cars import sources
    upstream["answers"]["fail"] = {"ok", "weather"}
    sources.job()
    failing = {s["name"]: s for s in sources.status() if not s["ok"]}
    assert failing["OK's pumpepriser"]["text"] == "ConnectError"
    assert "secret" not in json.dumps(sources.status())
    assert "secret" not in json.dumps(logs.recent(50)) and "secret" not in logs.tail()


def test_with_dk_live_off_the_job_asks_for_the_spot_prices_itself(upstream, monkeypatch):
    from app.core import settings
    from app.sections.cars import sources
    from app.sections.dklive import energy
    asked = []
    monkeypatch.setattr(energy, "price_job", lambda: asked.append("prices"))
    sources.job()
    assert asked == []                                                  # DK live's own job does it
    settings.save({"sectionsOff": ["dklive"]})
    sources.job()
    assert asked == ["prices"]


def test_yesterday_is_finished_only_if_the_log_had_it(upstream):
    from app.sections.cars import sources, store
    store.start_day(upstream["yesterday"])
    sources.job()
    yesterday = _row(upstream["yesterday"])
    assert yesterday["temp"] == pytest.approx(1.0) and yesterday["spot"] == [0.5] * 24
    assert yesterday["petrolN"] == 0                                    # the pumps are looked at today only


# ---------- the API ----------

def _seed(day: str | None = None):
    from app.sections.cars import store
    day = day or _today()
    store.start_day(day)
    store.add_fuel(day, 13.49, 12.29)
    store.set_weather(day, -5.0, 0.0, 0.0)
    store.set_spot(day, "DK1", _day()["spot"])
    store.set_tariff(day, "Net A/S, Nettarif C", _day()["tariff"])
    return day


def test_the_log_is_worked_out_with_the_persons_own_cars(client, family):
    day = _seed()
    log = client.get("/api/s/cars/log").json()
    assert log["since"] == day and log["customised"] is False
    first = log["days"][-1]
    assert first["ev"] < first["evArrival"] and first["ev"] < first["diesel"] < first["petrol"]
    r = client.put("/api/s/cars/profile", json={"petrolKmL": 14.0, "evHeatPump": False})
    assert r.status_code == 200 and r.json()["customised"] is True
    assert r.json()["days"][-1]["petrol"] == pytest.approx(100 / 14 * 1.06 * 13.49)
    other = family.get("/api/s/cars/log").json()
    assert other["profile"]["petrolKmL"] == 18 and other["customised"] is False   # the family has its own cars
    bad = client.put("/api/s/cars/profile", json={"evKwh": 100})
    assert bad.status_code == 400 and bad.json()["detail"] == "Elbilens forbrug skal være mellem 8 og 40."
    assert client.delete("/api/s/cars/profile").json()["profile"]["petrolKmL"] == 18


def test_cars_saved_in_litres_per_100_km_are_read_as_km_per_litre(client):
    """0.11.0 kept petrol and diesel in l/100 km."""
    import json as _json
    from app.core import db
    from app.sections.cars import store
    me = client.get("/api/auth/status").json()["user"]["id"]
    with db.connect() as con:
        con.execute("INSERT INTO car_profiles (user_id, profile, updated_at) VALUES (?,?,?)",
                    (me, _json.dumps({"petrolL": 5.0, "dieselL": 4.0, "kmPerYear": 20000}), db.utcnow()))
    cars = store.profile(me)
    assert (cars["petrolKmL"], cars["dieselKmL"], cars["kmPerYear"]) == (20.0, 25.0, 20000)
    assert "petrolL" not in cars


def test_the_overview_shows_the_newest_day_and_asks_no_one(client, monkeypatch):
    from app.sections.dklive import source
    _seed()

    def nobody(*args, **kwargs):
        raise AssertionError("the overview asked an upstream")

    monkeypatch.setattr(source, "fetch", nobody)
    block = client.get("/api/overview").json()["blocks"]["cars"]
    assert block["day"] == _today() and block["temp"] == -5.0
    assert block["rangeKm"] < block["mildRangeKm"]
    assert {"ev", "evArrival", "petrol", "diesel"} <= set(block)


def test_an_empty_log_says_so(client):
    assert client.get("/api/overview").json()["blocks"]["cars"] == {"day": None}
    assert client.get("/api/s/cars/log").json()["days"] == []


def test_admin_chooses_the_tariff_and_the_power_companys_addition(client):
    from app.sections.cars import store
    store.keep("tariffs", {"choices": [{"key": f"{GLN}|C", "owner": "Net A/S", "note": "Nettarif C"}], "at": 0})
    assert client.get("/api/s/cars/tariffs").json()["tariffs"][0]["owner"] == "Net A/S"
    assert client.put("/api/admin/setup", json={"carTariff": "nonsens"}).status_code == 400
    assert client.put("/api/admin/setup", json={"carMarkup": 500}).status_code == 400
    r = client.put("/api/admin/setup", json={"carTariff": f"{GLN}|C", "carMarkup": 4.5})
    assert r.status_code == 200 and r.json()["settings"]["carTariff"] == f"{GLN}|C"
    assert r.json()["status"]["cars"]["ok"] is False                    # chosen, but not fetched yet
    _seed()
    log = client.get("/api/s/cars/log").json()
    assert log["markup"] == 4.5
    assert log["days"][-1]["elSmart"] == pytest.approx((0.1 + 0.2 + 0.045) * 1.25)


def test_a_section_turned_off_takes_its_api_and_block_with_it(client):
    _seed()
    client.put("/api/admin/setup", json={"sectionsOff": ["cars"]})
    assert client.get("/api/s/cars/log").status_code in (403, 404)
    assert "cars" not in client.get("/api/overview").json()["blocks"]
