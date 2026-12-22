"""Bilregnskab: the cost model, reading the sources, the job that logs a day, and the API."""
from __future__ import annotations

import json
import time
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

# Recurrent's study, via iNPUT: 78 % of the range at 0 °C and 69 % at -7 °C, and 7 and 6
# points more with a heat pump. The days below are at -5 °C, five sevenths of the way.
PLAIN_AT_MINUS_5 = 0.78 - 0.09 * 5 / 7
HEAT_PUMP_AT_MINUS_5 = 0.85 - 0.10 * 5 / 7


def test_an_electric_car_keeps_the_range_recurrent_measured():
    from app.sections.cars import model
    assert model.range_kept(None, False) == model.range_kept(15, False) == model.range_kept(25, True) == 1.0
    assert model.range_kept(0, False) == pytest.approx(0.78) and model.range_kept(-7, False) == pytest.approx(0.69)
    assert model.range_kept(0, True) == pytest.approx(0.85) and model.range_kept(-7, True) == pytest.approx(0.75)
    assert model.range_kept(7.5, False) == pytest.approx(0.89)                     # halfway from 15 °C to 0 °C
    assert model.range_kept(-5, True) == pytest.approx(HEAT_PUMP_AT_MINUS_5)
    assert model.range_kept(-15, False) == model.range_kept(-30, False) == pytest.approx(0.69 - 0.09 * 8 / 7)
    assert model.range_kept(-15, True) > model.range_kept(-15, False)


def test_cold_counts_below_fifteen_degrees_and_stops_at_minus_fifteen():
    from app.sections.cars import model
    assert model.cold(15, 0.25) == model.cold(25, 0.25) == model.cold(None, 0.25) == 1.0
    assert model.cold(-5, 0.25) == pytest.approx(1.25)
    assert model.cold(5, 0.25) == pytest.approx(1.125)
    assert model.cold(-15, 0.25) == model.cold(-30, 0.25) == pytest.approx(1.375)


def test_an_electric_car_goes_shorter_in_the_cold_and_a_heat_pump_helps():
    from app.sections.cars import model
    cars = dict(model.DEFAULT_PROFILE, evKwh=17.0, evBattery=60.0, evLoss=10.0)
    assert model.range_km(dict(cars, evHeatPump=True), 20) == pytest.approx(60 / 17 * 100)
    assert model.range_km(dict(cars, evHeatPump=False), -5) == pytest.approx(60 / 17 * 100 * PLAIN_AT_MINUS_5)
    assert model.range_km(dict(cars, evHeatPump=True), -5) == pytest.approx(60 / 17 * 100 * HEAT_PUMP_AT_MINUS_5)
    assert model.meter_kwh(dict(cars, evHeatPump=True), -5) == pytest.approx(17 / HEAT_PUMP_AT_MINUS_5 / 0.9)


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
    # 100 km a day, 17 kWh, heat pump, 90 % at home; at 22 kW the cheapest hour is enough
    cars = dict(model.DEFAULT_PROFILE, chargerKw=22.0)
    got = model.day_costs(_day(), cars, 0.0)
    per_100 = 17 / HEAT_PUMP_AT_MINUS_5 / 0.9               # 10 % of the meter's power lost on the way
    smart, arrival = (0.1 + 0.2) * 1.25, (1.5 + 0.6) * 1.25
    assert got["evKwh"] == pytest.approx(per_100)
    assert got["elSmart"] == pytest.approx(smart) and got["elArrival"] == pytest.approx(arrival)
    assert got["ev"] == pytest.approx(per_100 * (0.9 * smart + 0.1 * 3.5))
    assert got["evArrival"] == pytest.approx(per_100 * (0.9 * arrival + 0.1 * 3.5))
    assert got["fuel"] == pytest.approx(100 / 18 * 1.06 * 13.59)                # petrol, 18 km/l
    assert got["fuel2"] == pytest.approx(100 / 22 * 1.06 * 12.29)               # diesel, 22 km/l
    assert got["evCold"] == pytest.approx(1 / HEAT_PUMP_AT_MINUS_5 - 1) and got["fuelCold"] == pytest.approx(0.06)
    nothing = model.day_costs({"day": "2026-12-08"}, cars, 0.0)
    assert [nothing[c] for c in model.CARS] == [None] * len(model.CARS)
    assert model.day_costs(_day(), dict(cars, homeShare=0), 0.0)["ev"] == pytest.approx(per_100 * 3.5)


def test_a_second_electric_car_is_counted_with_its_own_figures_or_not_at_all():
    from app.sections.cars import model
    cars = dict(model.DEFAULT_PROFILE, ev2Kwh=20.0, ev2Battery=80.0, ev2HeatPump=False, chargerKw=22.0)
    got = model.day_costs(_day(), cars, 0.0)
    per_100 = 20 / PLAIN_AT_MINUS_5 / 0.9                                       # no heat pump
    smart = (0.1 + 0.2) * 1.25
    assert got["ev2Kwh"] == pytest.approx(per_100) and got["ev2Cold"] == pytest.approx(1 / PLAIN_AT_MINUS_5 - 1)
    assert got["ev2"] == pytest.approx(per_100 * (0.9 * smart + 0.1 * 3.5))
    assert got["range2Km"] == pytest.approx(80 / 20 * 100 * PLAIN_AT_MINUS_5)
    assert got["ev"] < got["ev2"]                                                # the first has a heat pump and uses less
    alone = model.day_costs(_day(), dict(cars, ev2On=False, fuel2On=False), 0.0)
    assert alone["ev2"] is None and alone["ev2Arrival"] is None and alone["fuel2"] is None and alone["range2Km"] is None
    assert alone["ev"] == pytest.approx(got["ev"])


def test_each_car_is_on_the_page_or_not():
    from app.sections.cars import model
    both = model.day_costs(_day(), dict(model.DEFAULT_PROFILE), 0.0)
    no_ev = model.day_costs(_day(), dict(model.DEFAULT_PROFILE, evOn=False), 0.0)
    assert no_ev["ev"] is None and no_ev["evArrival"] is None and no_ev["elSmart"] is None and no_ev["rangeKm"] is None
    assert no_ev["fuel"] == pytest.approx(both["fuel"]) and no_ev["ev2"] == pytest.approx(both["ev2"])
    no_fuel = model.day_costs(_day(), dict(model.DEFAULT_PROFILE, fuelOn=False), 0.0)
    assert no_fuel["fuel"] is None and no_fuel["ev"] == pytest.approx(both["ev"])


def test_months_and_totals_count_each_group_at_its_km():
    from app.sections.cars import model
    cars = dict(model.DEFAULT_PROFILE, kmDay=100.0, kmDay2=50.0)
    off = {"ev2Arrival": None}
    days = [{"day": "2026-12-07", "ev": 20.0, "evArrival": 50.0, "fuel": 80.0, "ev2": 30.0, "fuel2": None, **off},
            {"day": "2026-12-08", "ev": 30.0, "evArrival": 60.0, "fuel": 90.0, "ev2": 40.0, "fuel2": 60.0, **off},
            {"day": "2027-01-01", "ev": 10.0, "evArrival": 40.0, "fuel": 70.0, "ev2": None, "fuel2": 55.0, **off}]
    months = model.months(days, cars)
    assert [m["month"] for m in months] == ["2027-01", "2026-12"]
    december = months[1]
    assert december["days"] == 2 and december["ev"] == pytest.approx(25.0) and december["fuel2"] == pytest.approx(60.0)
    assert december["fuelMonth"] == pytest.approx(85.0 * 36500 / 12 / 100)
    assert december["ev2Month"] == pytest.approx(35.0 * 18250 / 12 / 100)
    totals = model.totals(days, cars)
    assert totals["ev"] == pytest.approx(100 * (20 + 30 + 10) / 100)          # the primary group: 100 km a day
    assert totals["fuel"] == pytest.approx(100 * (80 + 90 + 70) / 100)
    assert totals["ev2"] == pytest.approx(50 * (30 + 40) / 100)               # the secondary: 50 km a day
    assert totals["fuel2"] == pytest.approx(50 * (60 + 55) / 100)
    assert totals["ev2Arrival"] is None and months[0]["ev2ArrivalMonth"] is None


def test_fixed_costs_are_spread_on_each_cars_own_km_and_counted_once():
    from app.sections.cars import model
    plain = dict(model.DEFAULT_PROFILE, kmDay=100.0, kmDay2=20.0)               # 36,500 and 7,300 km a year
    cars = dict(plain, fuelFixed=3650.0, fuel2Fixed=3650.0)
    before, got = model.day_costs(_day(), plain, 0.0), model.day_costs(_day(), cars, 0.0)
    assert got["fuel"] == pytest.approx(before["fuel"] + 10.0)        # 3,650 kr over 36,500 km: 10 kr per 100 km
    assert got["fuel2"] == pytest.approx(before["fuel2"] + 50.0)      # the same over 7,300 km: 50 kr
    assert got["ev"] == pytest.approx(before["ev"]) and got["evArrival"] == pytest.approx(before["evArrival"])
    assert model.fixed_per_100(cars, "fuel2") == pytest.approx(50.0)
    year = model.kroner(got["fuel"], cars, "fuel", 365)                # a year: its fuel, and its fixed costs once
    assert year == pytest.approx(36500 * before["fuel"] / 100 + 3650)
    more = model.day_costs(_day(), dict(cars, kmDay2=40.0), 0.0)       # twice the km: half the fixed costs per km
    assert more["fuel2"] == pytest.approx(before["fuel2"] + 25.0)


def test_a_fuel_car_runs_on_petrol_or_diesel_as_chosen():
    from app.sections.cars import model
    petrol = model.day_costs(_day(), dict(model.DEFAULT_PROFILE, fuelType="petrol", fuelKmL=20.0), 0.0)
    diesel = model.day_costs(_day(), dict(model.DEFAULT_PROFILE, fuelType="diesel", fuelKmL=20.0), 0.0)
    assert petrol["fuel"] == pytest.approx(100 / 20 * 1.06 * 13.59)
    assert diesel["fuel"] == pytest.approx(100 / 20 * 1.06 * 12.29)
    assert petrol["petrolPrice"] == diesel["petrolPrice"] == pytest.approx(13.59)      # the pumps' prices, both


def test_each_electric_car_charges_for_its_own_km():
    from app.sections.cars import model
    cars = dict(model.DEFAULT_PROFILE, chargerKw=1.0, kmDay=10.0, kmDay2=100.0, ev2Kwh=17.0, ev2HeatPump=True)
    got = model.day_costs(_day(), cars, 0.0)
    assert got["evKwh"] == pytest.approx(got["ev2Kwh"])                  # the same car otherwise
    assert got["elSmart"] < got["el2Smart"]           # 10 km a day fits the cheapest hour; 100 km takes dearer ones too


def test_the_charging_loss_is_a_share_of_the_power_from_the_meter_and_each_cars_own():
    """ADAC: the loss is the power taken from the grid that does not reach the battery."""
    from app.sections.cars import model
    cars = dict(model.DEFAULT_PROFILE, evKwh=18.0, evLoss=10.0, ev2Kwh=18.0, ev2Loss=25.0, ev2HeatPump=True)
    assert model.meter_kwh(cars, 20, "ev") == pytest.approx(20.0)              # 18 kWh are 90 % of 20
    assert model.meter_kwh(cars, 20, "ev2") == pytest.approx(24.0)             # 18 are 75 % of 24
    assert model.meter_kwh(dict(cars, evLoss=0.0), 20, "ev") == pytest.approx(18.0)


HYBRID = {"ev2Hybrid": True, "hybrid2Kwh": 18.0, "hybrid2Battery": 12.0, "hybrid2HeatPump": False, "hybrid2Kw": 3.7,
          "hybrid2Loss": 10.0, "hybrid2Fuel": "petrol", "hybrid2KmL": 18.0, "hybrid2Fixed": 0.0, "hybrid2Name": "Kuga PHEV"}


def test_a_plug_in_hybrid_drives_its_range_on_power_and_the_rest_on_its_fuel():
    from app.sections.cars import model
    cars = dict(model.DEFAULT_PROFILE, kmDay2=100.0, chargerKw=11.0, **HYBRID)
    got = model.day_costs(_day(), cars, 0.0)                                   # -5 °C, no heat pump
    reach = 12 / 18 * 100 * PLAIN_AT_MINUS_5                                   # 47.7 km of the 100
    per_100 = 18 / PLAIN_AT_MINUS_5 / 0.9
    smart = (0.1 + 0.2) * 1.25                  # 10.6 kWh: three hours at 3.7 kW, all at night's 0.2 tariff
    night = sorted([0.5 + 0.2] * 5 + [0.1 + 0.2])                              # 00 to 06, the cheapest first
    need = 100 * reach / 100 * per_100 / 100
    paid = (3.7 * night[0] + 3.7 * night[1] + (need - 7.4) * night[2]) * 1.25 / need
    assert got["range2Km"] == pytest.approx(reach) and got["ev2Share"] == pytest.approx(reach / 100)
    assert got["el2Smart"] == pytest.approx(paid) and got["el2Smart"] > smart
    assert got["ev2Power"] == pytest.approx(reach / 100 * per_100 * paid)
    assert got["ev2Fuel"] == pytest.approx((1 - reach / 100) * 100 / 18 * 1.06 * 13.59)
    assert got["ev2"] == pytest.approx(got["ev2Power"] + got["ev2Fuel"])
    assert got["ev2Kwh"] == pytest.approx(per_100) and got["ev2Cold"] == pytest.approx(1 / PLAIN_AT_MINUS_5 - 1)
    assert got["evShare"] is None and got["ev"] is not None                      # the primary is an electric car
    on_diesel = model.day_costs(_day(), dict(cars, hybrid2Fuel="diesel"), 0.0)
    assert on_diesel["ev2Fuel"] == pytest.approx((1 - reach / 100) * 100 / 18 * 1.06 * 12.29)


def test_a_plug_in_hybrid_whose_battery_covers_the_day_needs_no_fuel_price():
    from app.sections.cars import model
    cars = dict(model.DEFAULT_PROFILE, kmDay2=30.0, **HYBRID)
    mild = _day(temp=20.0, petrolSum=0.0, petrolN=0)                           # no petrol price that day
    got = model.day_costs(mild, cars, 0.0)
    assert got["ev2Share"] == 1.0 and got["ev2Fuel"] is None                    # 30 km fit the battery's 66.7
    need = 30 * 18 / 0.9 / 100                                                   # 6 kWh: 3.7 in the cheapest hour
    paid = (3.7 * (0.1 + 0.2) + (need - 3.7) * (0.5 + 0.2)) * 1.25 / need
    assert got["el2Smart"] == pytest.approx(paid) and got["ev2"] == pytest.approx(18 / 0.9 * paid)
    longer = model.day_costs(mild, dict(cars, kmDay2=100.0), 0.0)
    assert longer["ev2Share"] == pytest.approx(66.66667 / 100) and longer["ev2"] is None       # fuel needed, no price


def test_a_plug_in_hybrid_charges_from_17_until_06_at_its_own_pace():
    from app.sections.cars import model
    prices = [1.0] * 24
    prices[6] = 0.1                       # six in the morning: an electric car can take it, the hybrid is leaving
    prices[2], prices[20] = 0.3, 0.5
    cars = dict(model.DEFAULT_PROFILE, kmDay2=20.0, **HYBRID)
    order = model._cheapest(prices, model.HYBRID_HOURS)
    assert 6 not in model.HYBRID_HOURS and 17 in model.HYBRID_HOURS and 5 in model.HYBRID_HOURS
    assert order[:2] == [2, 20] and model._cheapest(prices, model.HOME_HOURS)[0] == 6
    assert model.charging(prices, order, 5.0, 3.7) == pytest.approx((3.7 * 0.3 + 1.3 * 0.5) / 5.0)
    slow = model._hybrid(prices, dict(cars, chargerKw=2.0), 20.0, 2, {"petrol": 13.0, "diesel": 12.0}, 1.0)
    fast = model._hybrid(prices, cars, 20.0, 2, {"petrol": 13.0, "diesel": 12.0}, 1.0)
    assert fast["smart"] == pytest.approx((3.7 * 0.3 + 0.3 * 0.5) / 4)     # 4 kWh at 3.7 kW: most in the cheapest hour
    assert slow["smart"] > fast["smart"]                  # the charger at home is slower than the car's own


def test_a_car_is_tied_up_while_it_charges_over_the_km_of_one_tank():
    from app.sections.cars import model
    cars = dict(model.DEFAULT_PROFILE, kmDay=100.0, evKwh=18.0, evBattery=60.0, evLoss=10.0, evFast=28.0, chargerKw=10.0,
                homeShare=90.0, fuelKmL=20.0, fuelTank=50.0, refuelMin=6.0)
    got = model.tied_up(cars, 20.0, 1)                                     # 1,000 km: 180 kWh, 200 from the meter
    assert (got["km"], got["days"], got["fuel"]) == (1000.0, 10.0, pytest.approx(0.1))
    assert got["home"] == pytest.approx(200 * 0.9 / 10)                    # 18 hours at the charger at home
    assert got["fastOnly"] == pytest.approx(180 / 42 * 28 / 60)            # 42 kWh a stop, from 10 to 80 %
    assert got["away"] == pytest.approx(got["fastOnly"] * 0.1) and got["ev"] == pytest.approx(got["home"] + got["away"])
    cold = model.tied_up(cars, 0.0, 1)
    assert cold["km"] < got["km"] and cold["ev"] / cold["km"] > got["ev"] / got["km"]
    assert model.tied_up(dict(cars, fuelOn=False), 20.0, 1) is None and model.tied_up(dict(cars, evOn=False), 20.0, 1) is None
    days = [{"temp": 20.0}] * 365
    year = model.tied_up_year(days, cars, 1)
    assert year["ev"] == pytest.approx(got["ev"] * 36.5) and year["fuel"] == pytest.approx(3.65)
    assert model.tied_up_year(days[:100], cars, 1) is None


def test_a_plug_in_hybrid_is_tied_up_at_home_and_while_it_fills_the_rest():
    from app.sections.cars import model
    cars = dict(model.DEFAULT_PROFILE, kmDay2=100.0, fuel2KmL=20.0, fuel2Tank=50.0, refuelMin=6.0, **HYBRID)
    got = model.tied_up(cars, 20.0, 2)                                     # 66.7 of each 100 km on power
    assert got["home"] == pytest.approx(1000 * 2 / 3 / 100 * 18 / 0.9 / 3.7)
    assert got["away"] == pytest.approx(1000 / 3 / 18 / 50 * 0.1) and got["fastOnly"] is None


def test_the_minutes_at_a_fast_charger_come_only_from_a_curve_of_the_cars_own():
    tool = _catalogue_tool()
    def car(points, battery=60.0, default=False):
        return {"usable_battery_size": battery, "dc_charger": {"is_default_charging_curve": default, "charging_curve": [
            {"percentage": p, "power": kw} for p, kw in points]}}
    assert tool.fast_minutes(car([(0, 126), (100, 126)])) == 20            # 42 kWh at 126 kW
    assert tool.fast_minutes(car([(0, 126), (100, 126)], default=True)) is None
    assert tool.fast_minutes(car([(0, 60), (50, 60), (100, 11)])) is None  # the battery's kWh as kW: a stand-in
    assert tool.fast_minutes({"usable_battery_size": 60.0, "dc_charger": None}) is None


def test_saved_cars_from_the_list_get_its_minutes_at_a_fast_charger(client):
    import json as _json
    from app.core import db
    from app.sections.cars import store
    listed = next(c for c in store.catalogue()["cars"] if c["fast"] and c["fast"] != 30)
    me = client.get("/api/auth/status").json()["user"]["id"]
    with db.connect() as con:
        con.execute("INSERT INTO car_profiles (user_id, profile, updated_at) VALUES (?,?,?)",
                    (me, _json.dumps({"evModel": listed["id"], "ev2Name": "Volkswagen ID.4 1st", "ev2Kwh": 19.0}), db.utcnow()))
    cars = store.profile(me)
    assert cars["evFast"] == listed["fast"] and cars["ev2Fast"] == 25      # by its id, and by the list's name
    saved = client.put("/api/s/cars/profile", json={"ev2Fast": 33, "fuelTank": 45}).json()
    assert (saved["profile"]["ev2Fast"], saved["profile"]["fuelTank"]) == (33, 45)
    assert [t["n"] for t in saved["tiedUp"]] in ([], [1, 2])


def test_a_plug_in_hybrid_has_its_own_fixed_costs_and_keeps_the_electric_cars():
    from app.sections.cars import model
    cars = dict(model.DEFAULT_PROFILE, ev2Fixed=18250.0, **dict(HYBRID, hybrid2Fixed=3650.0))
    assert model.fixed_per_100(cars, "ev2") == pytest.approx(20.0)            # 3,650 kr over 18,250 km
    assert model.fixed_per_100(dict(cars, ev2Hybrid=False), "ev2") == pytest.approx(100.0)
    assert model.electric_car(cars, 2) == "hybrid2" and model.electric_car(cars, 1) == "ev"


def test_saved_cars_keep_their_loss_and_their_km_as_km_a_day(client):
    """Until 0.18 one charging loss for both electric cars, and km a year."""
    import json as _json
    from app.core import db
    from app.sections.cars import store
    me = client.get("/api/auth/status").json()["user"]["id"]
    with db.connect() as con:
        con.execute("INSERT INTO car_profiles (user_id, profile, updated_at) VALUES (?,?,?)",
                    (me, _json.dumps({"chargeLoss": 15.0, "km": 18250, "km2": 40}), db.utcnow()))
    cars = store.profile(me)
    assert (cars["evLoss"], cars["ev2Loss"], cars["kmDay"], cars["kmDay2"]) == (15.0, 15.0, 50.0, 1.0)
    assert not {"chargeLoss", "km", "km2"} & set(cars)
    assert client.put("/api/s/cars/profile", json={"ev2Hybrid": True}).json()["profile"]["kmDay"] == 50.0


def test_a_plug_in_hybrid_from_the_list_keeps_its_id_and_no_tick_box_is_needed():
    from app.sections.cars import model
    cars = model.clean_profile({"ev2Hybrid": True, "hybrid2Model": "ford-kuga-phev", "hybrid2Kwh": 19.5})
    assert (cars["ev2Hybrid"], cars["hybrid2Model"], cars["hybrid2Kwh"]) == (True, "ford-kuga-phev", 19.5)
    assert model.clean_profile({"hybrid2Model": ""})["hybrid2Model"] == ""


@pytest.mark.parametrize("patch", [{"chargeLoss": 10.0}, {"km": 15000}, {"km2": 10000, "evName": "Elbil"}])
def test_a_page_from_before_0_18_is_asked_to_reload_and_the_cars_are_kept(patch):
    from app.sections.cars import model
    with pytest.raises(model.Invalid, match="Genindlæs den: bilerne er gemt."):
        model.clean_profile(patch)


@pytest.mark.parametrize("patch,problem", [
    ({"wheels": 4}, "Ukendt indstilling: wheels."),
    ({"evKwh": 2}, "Den primære elbils forbrug skal være mellem 8 og 40."),
    ({"evKwh": "mange"}, "Den primære elbils forbrug skal være et tal."),
    ({"ev2Battery": 5}, "Den sekundære elbils batteri skal være mellem 10 og 200."),
    ({"evName": ""}, "Den primære elbils navn skal være 1 til 40 tegn, uden < og >."),
    ({"fuel2Name": "<b>Golf</b>"}, "Den sekundære brændstofbils navn skal være 1 til 40 tegn, uden < og >."),
    ({"evModel": "../../etc/passwd"}, "Den primære elbils model findes ikke på listen."),
    ({"fuel2On": 1}, "Den sekundære brændstofbil skal være ja eller nej."),
    ({"fuelType": "gas"}, "Den primære brændstofbils brændstof skal være benzin eller diesel."),
    ({"evHeatPump": "ja"}, "Den primære elbils varmepumpe skal være ja eller nej."),
    ({"kmDay": True}, "Den primære bils km om dagen skal være et tal."),
    ({"kmDay2": ""}, "Den sekundære bils km om dagen skal være et tal."),     # an empty field on the form
    ({"kmDay2": 0.5}, "Den sekundære bils km om dagen skal være mellem 1 og 1000."),
    ({"evFast": 2}, "Den primære elbils lynladning skal være mellem 5 og 240."),
    ({"fuel2Tank": 0}, "Den sekundære brændstofbils tank skal være mellem 10 og 150."),
    ({"refuelMin": 0}, "Tiden til en tankning skal være mellem 1 og 60."),
    ({"evLoss": 45}, "Den primære elbils ladetab skal være mellem 0 og 40."),
    ({"ev2Hybrid": "ja"}, "Den sekundære bils plugin-hybrid skal være ja eller nej."),
    ({"hybridBattery": 1}, "Den primære plugin-hybrids batteri skal være mellem 2 og 60."),
    ({"hybrid2Fuel": "el"}, "Den sekundære plugin-hybrids brændstof skal være benzin eller diesel."),
    ({"hybrid2Kw": 0}, "Den sekundære plugin-hybrids lader skal være mellem 1 og 22."),
    ({"hybridName": ""}, "Den primære plugin-hybrids navn skal være 1 til 40 tegn, uden < og >."),
    ({"hybridModel": "../../etc"}, "Den primære plugin-hybrids model findes ikke på listen."),
    ({"hybrid2Model": "Kuga PHEV"}, "Den sekundære plugin-hybrids model findes ikke på listen."),
    ({"evBattery": None}, "Den primære elbils batteri skal være et tal."),     # what the browser makes of letters
    ({"fuelKmL": 99}, "Den primære brændstofbils km/l skal være mellem 4 og 50."),
])
def test_a_car_setting_out_of_bounds_is_refused(patch, problem):
    from app.sections.cars import model
    with pytest.raises(model.Invalid, match=problem):
        model.clean_profile(patch)


def test_a_page_from_before_the_two_groups_is_asked_to_reload():
    from app.sections.cars import model
    with pytest.raises(model.Invalid, match="Genindlæs den, og skriv bilerne ind igen."):
        model.clean_profile({"evName": "Elbil", "petrolKmL": 18.0, "evKm": 15000})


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


def test_the_days_weather_keeps_each_hour_and_the_mean():
    from app.sections.cars import sources
    got = sources.weather_days(_weather(["2026-12-06", "2026-12-07"], [2.0, -3.0]))
    assert got["2026-12-06"][:3] == (pytest.approx(2.0), pytest.approx(12.0), pytest.approx(0.0))
    assert got["2026-12-07"][0] == pytest.approx(-3.0) and got["2026-12-07"][2] == pytest.approx(2.4)
    assert got["2026-12-07"][3] == [-4.0, -2.0] * 12                                 # hour by hour, from midnight
    assert sources.weather_days(_weather(["2026-12-07"], [1.0], hours=10)) == {}      # too few hours


def test_the_cold_goes_by_the_hours_from_six_to_eighteen():
    from app.sections.cars import model
    hours = [-10.0] * 6 + [5.0] * 13 + [-10.0] * 5                # a cold night, a mild day
    assert model.driving_temp({"temp": -3.75, "tempHours": hours}) == pytest.approx(5.0)
    assert model.driving_temp({"temp": -3.75}) == pytest.approx(-3.75)          # logged without hours: the day's mean
    assert model.driving_temp({"temp": -3.75, "tempHours": [None] * 24}) == pytest.approx(-3.75)
    got = model.day_costs(_day(tempHours=hours), dict(model.DEFAULT_PROFILE), 0.0)
    assert got["temp"] == pytest.approx(5.0)
    assert got["evCold"] == pytest.approx(1 / model.range_kept(5.0, True) - 1)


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
    assert day["temp"] == pytest.approx(-2.0) and day["tempHours"] == [-3.0, -1.0] * 12
    assert next(p for name, p in upstream["asked"] if name == "weather")["past_days"] == 7     # a week's final hours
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
    assert first["ev"] < first["evArrival"] and first["ev"] < first["fuel2"] < first["fuel"]
    r = client.put("/api/s/cars/profile", json={"fuelKmL": 14.0, "evHeatPump": False})
    assert r.status_code == 200 and r.json()["customised"] is True
    assert r.json()["days"][-1]["fuel"] == pytest.approx(100 / 14 * 1.06 * 13.49)
    diesel = client.put("/api/s/cars/profile", json={"fuelType": "diesel"}).json()
    assert diesel["days"][-1]["fuel"] == pytest.approx(100 / 14 * 1.06 * 12.29)       # the same car on diesel
    other = family.get("/api/s/cars/log").json()
    assert other["profile"]["fuelKmL"] == 18 and other["customised"] is False     # the family has its own cars
    bad = client.put("/api/s/cars/profile", json={"evKwh": 100})
    assert bad.status_code == 400 and bad.json()["detail"] == "Den primære elbils forbrug skal være mellem 8 og 40."
    fixed = client.put("/api/s/cars/profile", json={"fuel2Fixed": 7300, "kmDay2": 20}).json()
    assert fixed["fixedPer100"]["fuel2"] == pytest.approx(100.0)               # 7,300 kr over 20 km a day, 7,300 km
    assert fixed["days"][-1]["fuel2"] == pytest.approx(100 / 22 * 1.06 * 12.29 + 100.0)
    assert fixed["totals"]["fuel2"] == pytest.approx(20 * (100 / 22 * 1.06 * 12.29) / 100 + 7300 / 365)
    assert client.delete("/api/s/cars/profile").json()["profile"]["fuelKmL"] == 18


def test_cars_saved_before_the_two_groups_keep_the_electric_cars(client):
    """0.11 to 0.13 had two electric cars, a petrol and a diesel car, each on its own."""
    import json as _json
    from app.core import db
    from app.sections.cars import store
    me = client.get("/api/auth/status").json()["user"]["id"]
    old = {"evName": "Volkswagen ID.4 1st", "evKwh": 18.8, "evKm": 30000, "ev2On": False, "ev2Name": "CUPRA Born",
           "petrolName": "Toyota Yaris 1.3", "petrolKmL": 18.0, "dieselFixed": 10000.0, "kmPerYear": 20000}
    with db.connect() as con:
        con.execute("INSERT INTO car_profiles (user_id, profile, updated_at) VALUES (?,?,?)",
                    (me, _json.dumps(old), db.utcnow()))
    cars = store.profile(me)
    assert (cars["evName"], cars["evKwh"], cars["ev2Name"]) == ("Volkswagen ID.4 1st", 18.8, "CUPRA Born")
    assert (cars["fuelName"], cars["kmDay"], cars["ev2On"], cars["fuel2On"]) == ("Benzinbil", 100.0, False, True)
    assert not set(old) - {"evName", "evKwh", "ev2Name", "ev2On"} & set(cars)       # the rest: written in again
    assert client.get("/api/s/cars/log").status_code == 200


def test_a_secondary_group_left_out_in_0_14_has_both_its_cars_off(client):
    import json as _json
    from app.core import db
    from app.sections.cars import store
    me = client.get("/api/auth/status").json()["user"]["id"]
    with db.connect() as con:
        con.execute("INSERT INTO car_profiles (user_id, profile, updated_at) VALUES (?,?,?)",
                    (me, _json.dumps({"secondOn": False, "km2": 8000}), db.utcnow()))
    cars = store.profile(me)
    assert (cars["ev2On"], cars["fuel2On"], cars["kmDay2"]) == (False, False, 21.9) and "secondOn" not in cars
    assert "km2" not in cars                                       # 8,000 km a year came to 21.9 km a day


def test_the_overview_shows_the_newest_day_and_asks_no_one(client, monkeypatch):
    from app.sections.dklive import source
    _seed()

    def nobody(*args, **kwargs):
        raise AssertionError("the overview asked an upstream")

    monkeypatch.setattr(source, "fetch", nobody)
    block = client.get("/api/overview").json()["blocks"]["cars"]
    assert block["day"] == _today() and block["temp"] == -5.0
    assert block["rangeKm"] < block["mildRangeKm"] and block["range2Km"] < block["mildRange2Km"]
    assert {"ev", "evArrival", "fuel", "ev2", "fuel2"} <= set(block)
    assert block["names"] == {"ev": "Elbil", "fuel": "Benzinbil", "ev2": "Elbil", "fuel2": "Dieselbil"}
    assert (block["on"], block["kmDay"], block["kmDay2"]) == ({"ev": True, "fuel": True, "ev2": True, "fuel2": True}, 100, 50)
    assert block["hybrid"] == {"ev": False, "ev2": False}
    assert client.put("/api/s/cars/profile", json=HYBRID).status_code == 200
    block = client.get("/api/overview").json()["blocks"]["cars"]
    assert block["names"]["ev2"] == "Kuga PHEV" and block["hybrid"] == {"ev": False, "ev2": True}
    assert block["mildRange2Km"] == pytest.approx(12 / 18 * 100) and block["ev2"] is not None
    assert block["fixedPer100"] == {"ev": 0.0, "fuel": 0.0, "ev2": 0.0, "fuel2": 0.0}


def test_the_list_of_electric_cars_comes_from_open_ev_data(client):
    found = client.get("/api/s/cars/evs").json()
    assert found["source"].startswith("Open EV Data") and len(found["cars"]) > 700
    from app.sections.cars import model
    assert found["hybridsSource"] and found["hybrids"]                               # the plug-in hybrids beside them
    bmw = [c for c in found["hybrids"] if c["brand"] == "BMW" and c["model"].startswith("225xe")]
    assert [c["years"] for c in bmw] == ["2019-2021", "2016-2019"]
    assert all(2 <= c["battery"] <= 60 and 8 <= c["kwh"] <= 40 and 4 <= c["kmL"] <= 50 and 1 <= c["kw"] <= 22
               and c["fuel"] in ("petrol", "diesel") and c["sources"] and model.HYBRID_ID.match(c["id"])
               for c in found["hybrids"])
    assert all(8 <= c["kwh"] <= 40 and 10 <= c["battery"] <= 200 and c["brand"] and c["model"] for c in found["cars"])
    skoda = {c["model"] for c in found["cars"] if c["brand"] == "Skoda"}
    assert "Enyaq 85x" in skoda, "a common car in Denmark is on the list"
    assert not {"85x", "coupe 60"} & skoda, "and not again under a trim that lost its name"
    enyaq = [c for c in found["cars"] if c["brand"] == "Skoda" and c["model"].startswith("Enyaq")]
    r = client.put("/api/s/cars/profile", json={"ev2Model": enyaq[0]["id"], "ev2Name": f"Skoda {enyaq[0]['model']}",
                                                "ev2Kwh": enyaq[0]["kwh"], "ev2Battery": enyaq[0]["battery"]})
    assert r.status_code == 200 and r.json()["profile"]["ev2Model"] == enyaq[0]["id"]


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
    assert log["days"][-1]["el2Smart"] == pytest.approx((0.1 + 0.2 + 0.045) * 1.25)    # 50 km a day: the cheapest hour


def test_a_section_turned_off_takes_its_api_and_block_with_it(client):
    _seed()
    client.put("/api/admin/setup", json={"sectionsOff": ["cars"]})
    assert client.get("/api/s/cars/log").status_code in (403, 404)
    assert "cars" not in client.get("/api/overview").json()["blocks"]


def _catalogue_tool():
    import importlib.util
    from pathlib import Path
    path = Path(__file__).resolve().parents[2] / "tools" / "ev_catalogue.py"
    spec = importlib.util.spec_from_file_location("ev_catalogue", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _hybrid_tool():
    import importlib.util
    from pathlib import Path
    path = Path(__file__).resolve().parents[2] / "tools" / "phev_catalogue.py"
    spec = importlib.util.spec_from_file_location("phev_catalogue", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_a_plug_in_hybrids_figures_are_worked_out_from_its_makers_wltp_figures():
    """BMW 225xe, 2019-2021: 8.8 kWh to use, 54 km on power and 35 g CO2/km weighted."""
    tool = _hybrid_tool()
    assert tool.utility_factor(50) == pytest.approx(0.7546, abs=1e-4)            # WLTP's 75 % at 50 km
    assert tool.utility_factor(54) == pytest.approx(0.7756, abs=1e-4)
    litres = 35 / (22.78 * (1 - tool.utility_factor(54)))
    assert tool.km_per_litre(35, 54, "petrol") == pytest.approx(100 / litres) and litres == pytest.approx(6.85, abs=0.01)
    assert tool.km_per_litre(35, 54, "diesel") > tool.km_per_litre(35, 54, "petrol")   # more CO2 in a litre of diesel
    out = {c["id"]: c for c in tool.convert(tool.CARS)["cars"]}
    newer, older = out["bmw-225xe-active-tourer-2019"], out["bmw-225xe-active-tourer-2016"]
    assert (newer["battery"], newer["kwh"], newer["kmL"], newer["kw"]) == (8.8, 16.3, 14.6, 3.7)
    assert (older["battery"], older["kwh"], older["kmL"]) == (5.8, 16.3, 14.6)        # the same car, a smaller battery
    import json as _json
    from app.sections.cars import store
    assert _json.loads(store.HYBRIDS.read_text(encoding="utf-8")) == tool.convert(tool.CARS), "phevs.json is the tool's"


def test_the_catalogue_keeps_cars_with_both_figures_and_drops_names_that_were_lost():
    def car(n, model, variant="", year=2023, battery=77, kwh=17.0, kind="car"):
        return {"id": f"00000000-0000-0000-0000-{n:012d}", "brand": "Mærke", "model": model, "variant": variant,
                "release_year": year, "usable_battery_size": battery, "vehicle_type": kind,
                "energy_consumption": {"average_consumption": kwh}}
    rows = [
        car(1, "Enyaq", "85x"),
        car(2, "85x"),                                 # the same car, its name lost
        car(3, "Enyaq Coupe", "60", battery=58),
        car(4, "coupe 60", battery=58),                # a body style where the name was
        car(5, "54kwh", battery=50.8),                 # the battery where the name was
        car(6, "ID.3 Pro Performance", year=2022, battery=58),
        car(7, "pro performance", year=2021, battery=58),  # small letters: a trim that lost its name
        car(8, "Q4 Sportback e-tron 35", battery=52),
        car(9, "sportbacketron 35", year=2021, battery=52),
        car(10, "e-208", battery=46.3),                # small letters, and a name of its own
        car(11, "Enyaq", "85x"),                       # twice in the data
        car(12, "Roadster", kwh=55.0),                 # not a real consumption
        car(13, "Scooter", kind="motorbike"),
        car(14, "Mystery", battery=None),
        car(15, "SUV"),                                # only a body style: nothing to tell it by
    ]
    out = _catalogue_tool().convert({"data": rows, "meta": {"updated_at": "2025-04-12T15:03:50Z"}})
    assert [c["model"] for c in out["cars"]] == ["e-208", "Enyaq 85x", "Enyaq Coupe 60", "ID.3 Pro Performance",
                                                  "Q4 Sportback e-tron 35"]
    assert out["updatedAt"] == "2025-04-12T15:03:50Z" and out["source"].startswith("Open EV Data")
    assert out["cars"][1] == {"id": "00000000-0000-0000-0000-000000000001", "brand": "Mærke", "model": "Enyaq 85x",
                              "year": 2023, "battery": 77.0, "kwh": 17.0, "fast": None}


def test_the_catalogue_comes_with_its_licence():
    from pathlib import Path
    folder = Path(__file__).resolve().parents[1] / "app" / "sections" / "cars"
    licence = (folder / "EVS_LICENSE.txt").read_text(encoding="utf-8")
    assert "Open EV Data (https://github.com/KilowattApp/open-ev-data)" in licence and "MIT" in licence


# ---------- half a year back ----------

def _shift(day: str, days: int) -> str:
    return (date.fromisoformat(day) + timedelta(days=days)).isoformat()


KRONE = 0.13377568493150685              # euro per krone, as the bulletin has it


def _workbook(weeks: list[tuple[str, float | None, float | None]], sheet: str = "Prices with taxes",
              country: str = "DK") -> bytes:
    """The Weekly Oil Bulletin's price history, in as much of its shape as is read: another
    sheet first, a row a week newest first, dates as day numbers, the krone's rate and the
    prices in euro per 1000 litres among another country's columns, and notes under it."""
    import io
    import zipfile
    heads = ["Consumer prices of petroleum products", "CTR", "EU_price_with_tax_euro95", "CTR",
             f"{country}_exchange_rate", f"{country}_price_with_tax_euro95", f"{country}_price_with_tax_diesel"]
    strings = [*heads, "EU_", f"{country}_"]
    s = {text: i for i, text in enumerate(strings)}
    text = lambda ref, value: f'<c r="{ref}" t="s"><v>{s[value]}</v></c>'           # noqa: E731
    number = lambda ref, value: f'<c r="{ref}" s="7"><v>{value}</v></c>'           # noqa: E731
    rows = [f'<row r="1">{"".join(text(f"{chr(65 + i)}1", h) for i, h in enumerate(heads))}</row>',
            '<row r="2"><c r="F2" t="inlineStr"><is><t>Euro-super 95  (I)</t></is></c></row>', '<row r="3"/>']
    for n, (monday, petrol, diesel) in enumerate(weeks, start=4):
        cells = [number(f"A{n}", (date.fromisoformat(monday) - date(1899, 12, 30)).days), text(f"B{n}", "EU_"),
                 number(f"C{n}", 1829.37), text(f"D{n}", f"{country}_"), number(f"E{n}", KRONE)]
        cells += [number(f"{col}{n}", price * KRONE * 1000) for col, price in (("F", petrol), ("G", diesel)) if price is not None]
        rows.append(f'<row r="{n}">{"".join(cells)}</row>')
    rows.append(f'<row r="{len(weeks) + 6}"><c r="A{len(weeks) + 6}" t="inlineStr"><is><t>Notes:</t></is></c></row>')
    main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as book:
        book.writestr("xl/workbook.xml", f'<workbook xmlns="{main}" xmlns:r="{rel}"><sheets>'
                      f'<sheet name="Consumption" sheetId="1" r:id="rId2"/><sheet name="{sheet}" sheetId="2" r:id="rId1"/>'
                      '</sheets></workbook>')
        book.writestr("xl/_rels/workbook.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                      f'<Relationship Id="rId2" Target="worksheets/sheet2.xml"/><Relationship Id="rId1" Target="/xl/worksheets/sheet1.xml"/>'
                      '</Relationships>')
        book.writestr("xl/sharedStrings.xml", f'<sst xmlns="{main}">{"".join(f"<si><t>{t}</t></si>" for t in strings)}</sst>')
        book.writestr("xl/worksheets/sheet1.xml", f'<worksheet xmlns="{main}"><sheetData>{"".join(rows)}</sheetData></worksheet>')
        book.writestr("xl/worksheets/sheet2.xml", f'<worksheet xmlns="{main}"><sheetData><row r="1"/></sheetData></worksheet>')
    return out.getvalue()


WEEKS = [("2026-11-30", 17.37, 17.20), ("2026-11-23", 17.67, 17.50), ("2026-11-09", 17.87, None)]   # no bulletin on 16 November


def test_the_bulletin_gives_denmarks_price_each_week_in_kr_per_litre():
    from app.sections.cars import backfill
    assert backfill.weekly_fuel(_workbook(WEEKS)) == {"2026-11-30": (17.37, 17.2), "2026-11-23": (17.67, 17.5),
                                                      "2026-11-09": (17.87, None)}


@pytest.mark.parametrize("data", [b"<html>Just a moment...</html>", _workbook(WEEKS, country="SE"),
                                  _workbook(WEEKS, sheet="Prices wo taxes")])
def test_a_file_that_is_not_the_bulletins_is_said_to_be_so(data):
    from app.sections.cars import backfill
    with pytest.raises(backfill.Unreadable):
        backfill.weekly_fuel(data)


def test_between_two_mondays_the_fuel_price_goes_in_a_straight_line():
    from app.sections.cars import backfill
    days = backfill.fuel_days(backfill.weekly_fuel(_workbook(WEEKS)), "2026-11-08", "2026-12-08")
    assert "2026-11-08" not in days                                     # before the first Monday in the file
    assert days["2026-11-09"] == (17.87, None, "2026-11-09")
    assert days["2026-11-16"] == (pytest.approx(17.77), None, "2026-11-09")     # halfway across the week without one
    assert days["2026-11-26"] == (pytest.approx(17.541), pytest.approx(17.371), "2026-11-23")
    assert days["2026-11-30"] == (17.37, 17.2, "2026-11-30")
    assert "2026-12-01" not in days and "2026-12-07" not in days       # after the newest bulletin: the next one's
    apart = {"2026-11-02": (17.0, 16.0), "2026-11-23": (18.0, 17.0)}    # two bulletins missing: no line across
    assert backfill.fuel_days(apart, "2026-11-03", "2026-11-22") == {}


class _File:
    def __init__(self, content: bytes):
        self.content = content


def _mondays(first: str, last: str) -> list[str]:
    day = date.fromisoformat(first)
    day -= timedelta(days=day.weekday())
    out = []
    while day.isoformat() <= last:
        out.append(day.isoformat())
        day += timedelta(days=7)
    return out[::-1]


def _rows_around(today: str) -> list[dict]:
    """The chosen tariff's rows as the daily question brings them, valid all the half year."""
    since, until = f"{_shift(today, -400)}T00:00:00", f"{_shift(today, 400)}T00:00:00"
    return [{**r, "ValidFrom": since, "ValidTo": until} for r in (TARIFF_ROWS[1], *TARIFF_ROWS[2:5])]


@pytest.fixture
def history(fresh_db, monkeypatch):
    """The sources of the months back, standing in, with what each was asked. Half a year back,
    unless a test asks for more."""
    from app.core import settings
    from app.sections.cars import backfill
    today = _today()
    asked: list[tuple[str, dict]] = []
    answers = {"fail": set(), "busy": False, "until": today}
    settings.save({"carBackMonths": 6})

    def fetch(url, params=None, headers=None, timeout=None):
        params = dict(params or {})
        name = {backfill.ARCHIVE: "archive", backfill.DAY_AHEAD: "spot", backfill.ELSPOT: "elspot",
                backfill.BULLETIN: "bulletin"}[url]
        asked.append((name, params))
        if name in answers["fail"]:
            raise httpx.ConnectError("no route to http://example.invalid?key=secret")
        if name == "archive":
            first, last = date.fromisoformat(params["start_date"]), date.fromisoformat(params["end_date"])
            days = [(first + timedelta(days=i)).isoformat() for i in range((last - first).days + 1)]
            return _Answer(_weather(days, [5.0] * len(days)))
        if name == "elspot":                                            # by the hour, and some hours without a price
            tz = settings.tz()
            at = datetime.combine(date.fromisoformat(params["start"]), datetime.min.time(), tz).astimezone(timezone.utc)
            stop = datetime.combine(date.fromisoformat(params["end"]), datetime.min.time(), tz).astimezone(timezone.utc)
            records = []
            while at < stop:
                records.append({"HourUTC": at.strftime("%Y-%m-%dT%H:%M:%S"), "PriceArea": "DK1",
                                 "SpotPriceDKK": None if at.hour == 3 else 900.0})
                at += timedelta(hours=1)
            return _Answer({"records": records})
        if name == "spot":
            if answers["busy"]:
                request = httpx.Request("GET", url)
                response = httpx.Response(429, text="Too many requests. Try again in 1200 seconds.", request=request)
                raise httpx.HTTPStatusError("429", request=request, response=response)
            tz = settings.tz()
            at = datetime.combine(date.fromisoformat(params["start"]), datetime.min.time(), tz).astimezone(timezone.utc)
            stop = datetime.combine(date.fromisoformat(params["end"]), datetime.min.time(), tz).astimezone(timezone.utc)
            records = []
            while at < stop:
                records.append({"TimeUTC": at.strftime("%Y-%m-%dT%H:%M:%S"), "PriceArea": "DK1", "DayAheadPriceDKK": 600.0})
                at += timedelta(minutes=15)
            return _Answer({"records": records})
        return _File(_workbook([(m, 14.0, 13.0) for m in _mondays(_shift(today, -200), answers["until"])]))

    monkeypatch.setattr(backfill.source, "fetch", fetch)
    return {"asked": asked, "answers": answers, "today": today}


def _named(statuses: list[dict]) -> dict:
    return {s["name"]: s for s in statuses}


def test_the_half_year_before_the_log_is_fetched_once_a_source_at_a_time(history):
    from app.sections.cars import backfill, store
    today = _seed()                                                     # the log's own first day
    backfill.job()
    asked = dict(history["asked"])
    assert sorted(asked) == ["archive", "bulletin", "spot"]
    start = backfill._months_back(today, 6)
    assert (asked["archive"]["start_date"], asked["archive"]["end_date"]) == (start, _shift(today, -8))
    assert (asked["spot"]["start"], asked["spot"]["end"]) == (_shift(start, -1), today)
    assert json.loads(asked["spot"]["filter"]) == {"PriceArea": ["DK1"]}
    days = {d["day"]: d for d in store.days()}
    oldest = days[start]
    assert oldest["backfilled"] is True and oldest["filled"] == ["temp", "spot", "fuel"]
    assert oldest["tempHours"] == [4.0, 6.0] * 12 and oldest["spot"] == [0.6] * 24 and oldest["area"] == "DK1"
    assert (oldest["petrolSum"], oldest["petrolN"], oldest["dieselSum"]) == (14.0, 1, 13.0)
    assert oldest["fuelWeek"] == _mondays(start, start)[0]
    assert days[_shift(today, -8)]["tempHours"] and days[_shift(today, -7)]["temp"] is None   # the daily job's week
    assert days[_shift(today, -2)]["spot"] and days[_shift(today, -1)]["spot"] is None         # and its yesterday
    assert days[today]["backfilled"] is False and days[today]["filled"] == []
    assert all(s["ok"] for s in backfill.status() if s["name"] != "Hentet bagud: tariffer")
    history["asked"].clear()
    backfill.job()
    assert history["asked"] == []                                       # once


def test_a_day_logged_as_it_happened_keeps_its_figures(history):
    from app.sections.cars import backfill
    day = _seed(_shift(_today(), -30))
    backfill.job()
    kept = _row(day)
    assert kept["backfilled"] is False and kept["fuelWeek"] is None
    assert (kept["petrolSum"], kept["petrolN"], kept["temp"], kept["spot"]) == (13.49, 1, -5.0, _day()["spot"])
    assert kept["filled"] == ["temp"] and kept["tempHours"]             # only its hours were missing


def test_a_429_holds_the_half_year_and_dk_live_alike_even_over_a_restart(history):
    from app.sections.cars import backfill, sources, store
    from app.sections.dklive import energy
    history["answers"]["busy"] = True
    backfill.job()
    said = _named(backfill.status())["Hentet bagud: spotpriser"]
    assert said["part"] == "spot" and said["ok"] is False
    assert "Energi Data Service har bedt om en pause (HTTP 429), prøver igen kl. " in said["text"]
    assert energy.blocked_until() > (time.time() + 20 * 60) * 1000      # DK live's question waits as well
    history["answers"]["busy"] = False
    history["asked"].clear()
    energy.reset()                                                      # a restart
    sources.reset()
    backfill.job()
    assert history["asked"] == [] and energy.blocked_until() > time.time() * 1000
    energy.price_job()                                                  # DK live, right after the restart
    assert history["asked"] == []
    held = store.state("backfill")
    held["parts"]["spot"].update({"next": 0, "wait_quarters": 0})      # the wait is over
    store.keep("backfill", held)
    energy.reset()
    backfill.job()
    assert [name for name, _ in history["asked"]] == ["spot"]
    assert _named(backfill.status())["Hentet bagud: spotpriser"]["ok"] is True


def test_the_half_year_waits_while_dk_live_is_told_to(history):
    from app.sections.cars import backfill
    from app.sections.dklive import energy
    energy.block(int((time.time() + 600) * 1000))
    backfill.job()
    assert "spot" not in [name for name, _ in history["asked"]]
    assert "venter på Energi Data Service til kl. " in _named(backfill.status())["Hentet bagud: spotpriser"]["text"]


def test_a_time_to_try_again_is_said_in_danish_time():
    from app.core import settings
    from app.sections.cars import backfill
    now = datetime.now(settings.tz())
    assert backfill._at(now.replace(hour=16, minute=42).timestamp()) == "kl. 16:42"
    assert backfill._at((now + timedelta(days=1)).replace(hour=7, minute=10).timestamp()) == "i morgen kl. 07:10"
    friday = datetime.fromtimestamp(backfill._next_bulletin(), settings.tz())
    assert friday.weekday() == 4 and friday.hour == 8 and 0 < friday.timestamp() - time.time() <= 7 * 24 * 3600


def test_a_part_that_fails_is_said_by_the_kind_of_error_and_tried_an_hour_later(history):
    from app.core import logs
    from app.sections.cars import backfill
    history["answers"]["fail"] = {"archive"}
    backfill.job()
    assert sorted(name for name, _ in history["asked"]) == ["archive", "bulletin", "spot"]    # the others go on
    assert _named(backfill.status())["Hentet bagud: temperatur"]["text"].startswith("ConnectError, prøver igen kl. ")
    assert "secret" not in json.dumps(backfill.status()) and "secret" not in logs.tail()
    history["answers"]["fail"] = set()
    history["asked"].clear()
    backfill.job()
    assert history["asked"] == []


def test_the_last_days_wait_for_the_next_bulletin(history):
    from app.sections.cars import backfill, store
    today = history["today"]
    history["answers"]["until"] = _shift(today, -20)                     # the newest bulletin is a few weeks old
    backfill.job()
    status = _named(backfill.status())["Hentet bagud: benzin og diesel"]
    assert status["ok"] is True and "mere kommer med næste bulletin" in status["text"]
    held = store.state("backfill")["parts"]["fuel"]
    assert held["done"] is False and time.time() < held["next"] <= time.time() + 7 * 24 * 3600
    assert _row(_shift(today, -30))["fuelWeek"] and _row(_shift(today, -2))["petrolN"] == 0


def test_the_charges_come_from_the_chosen_tariff_without_a_question(history):
    from app.core import settings
    from app.sections.cars import backfill, store
    today = _seed()
    backfill.job()
    waiting = _named(backfill.status())["Hentet bagud: tariffer"]
    assert waiting["ok"] is False and "Admin" in waiting["text"]
    old = _shift(today, -100)
    assert _row(old)["tariff"] is None
    settings.save({"carTariff": f"{GLN}|C"})
    store.keep("tariff", {"key": f"{GLN}|C", "name": "Net A/S, Nettarif C", "rows": _rows_around(today), "at": time.time()})
    history["asked"].clear()
    backfill.job()
    assert history["asked"] == []
    filled = _row(old)
    assert filled["tariffName"] == "Net A/S, Nettarif C" and filled["tariff"][18] == pytest.approx(PEAK + STATE)
    assert "tariff" in filled["filled"] and _row(_shift(today, -1))["tariff"] is None     # yesterday is the daily job's
    assert _named(backfill.status())["Hentet bagud: tariffer"]["ok"] is True


def test_the_page_is_told_which_days_were_fetched_afterwards(client, history):
    from app.sections.cars import backfill
    today = _seed()
    backfill.job()
    log = client.get("/api/s/cars/log").json()
    assert log["since"] == backfill._months_back(today, 6) and log["loggedSince"] == today
    oldest = log["days"][0]
    assert oldest["backfilled"] is True and oldest["fuelWeek"]
    assert oldest["fuel"] == pytest.approx(100 / 18 * (1 + oldest["fuelCold"]) * 14.0)
    assert log["days"][-1]["backfilled"] is False
    month = next(m for m in log["months"] if m["month"] == oldest["day"][:7])
    assert month["backfilled"] == month["days"]
    assert "Hentet bagud: benzin og diesel" in [s["name"] for s in log["sources"]]
    assert "hentet bagud fra" in client.get("/api/admin/setup").json()["status"]["cars"]["text"]


def test_a_tariff_just_chosen_reaches_the_days_before_at_once(upstream):
    from app.core import settings
    from app.sections.cars import backfill, sources, store
    store.keep("backfill", {"first": upstream["today"], "start": "2026-10-01", "parts": {}})
    store.make_day("2026-11-01")
    settings.save({"carTariff": f"{GLN}|C"})
    sources.job()                                                       # the daily job brings the tariff's rows
    day = _row("2026-11-01")
    assert day["tariff"][0] == pytest.approx(NIGHT + STATE) and day["filled"] == ["tariff"] and day["backfilled"]
    assert _named(backfill.status())["Hentet bagud: tariffer"]["text"] == "1 dag med Net A/S, Nettarif C"


def test_the_backfill_can_have_the_weather_asked_at_the_daily_jobs_next_turn(upstream):
    from app.sections.cars import sources
    sources.job()
    sources.job()
    assert [name for name, _ in upstream["asked"]].count("weather") == 1
    sources.soon("weather")                                             # days of the last week were made
    sources.job()
    assert [name for name, _ in upstream["asked"]].count("weather") == 2


def test_days_the_log_has_its_own_pump_prices_for_wait_for_no_bulletin(history):
    from app.sections.cars import backfill, store
    today = history["today"]
    newest = _mondays(_shift(today, -10), _shift(today, -10))[0]       # the bulletin has reached the week before last
    history["answers"]["until"] = newest
    for n in range(1, (date.fromisoformat(today) - date.fromisoformat(newest)).days):
        _seed(_shift(newest, n))                                        # the days after it, logged with OK's prices
    backfill.job()
    held = store.state("backfill")["parts"]["fuel"]
    assert held["done"] is True and "bulletin" not in held["text"]


def test_fuel_prices_read_the_old_way_are_read_again_and_those_seen_at_the_pumps_kept(history):
    from app.core import db
    from app.sections.cars import backfill, store
    today = history["today"]
    newest = _mondays(_shift(today, -10), _shift(today, -10))[0]
    history["answers"]["until"] = newest
    backfill.job()
    after = [_shift(newest, n) for n in (1, 2, 3)]                      # as 0.16.0 left them: the Monday's price all week
    with db.connect() as con:
        for day in after:
            con.execute("UPDATE car_days SET petrol_sum=17.37, petrol_n=1, diesel_sum=17.2, diesel_n=1, fuel_week=?,"
                        " filled='[\"spot\", \"fuel\"]' WHERE day=?", (newest, day))
    held = store.state("backfill")
    held["parts"]["fuel"] = {"done": True, "ok": True, "text": "read the old way", "at": 0}
    store.keep("backfill", held)
    seen = _seed(_shift(today, -1))
    history["asked"].clear()
    backfill.job()
    assert [name for name, _ in history["asked"]] == ["bulletin"]
    for day in after:                                                   # beyond the newest bulletin: taken back
        row = _row(day)
        assert (row["petrolN"], row["dieselN"], row["fuelWeek"], row["filled"]) == (0, 0, None, ["spot"])
    assert _row(seen)["petrolSum"] == 13.49 and _row(seen)["fuelWeek"] is None
    assert store.state("backfill")["parts"]["fuel"]["method"] == backfill.FUEL_METHOD


def test_the_status_says_how_the_bulletin_and_ok_compared_on_a_monday_both_have(history):
    from app.sections.cars import backfill
    today = history["today"]
    monday = _mondays(_shift(today, -10), _shift(today, -10))[0]
    history["answers"]["until"] = monday
    _seed(monday)                                                       # OK's own price that Monday
    backfill.job()
    text = _named(backfill.status())["Hentet bagud: benzin og diesel"]["text"]
    assert (f"mandag {backfill._when(monday)} var EU's og OK's pris 14,00 og 13,49 kr/l for benzin,"
            " 13,00 og 12,29 kr/l for diesel") in text


def test_a_month_back_is_the_same_day_or_the_months_last():
    from app.sections.cars import backfill
    assert backfill._months_back("2026-12-09", 24) == "2024-12-09"
    assert backfill._months_back("2026-05-31", 3) == "2026-02-28" and backfill._months_back("2028-03-31", 1) == "2028-02-29"


def test_the_hours_before_the_quarters_come_from_elspotprices_and_a_missing_price_is_left_out():
    from app.sections.cars import backfill, sources
    rows = [{"HourUTC": "2025-06-01T22:00:00", "SpotPriceDKK": 500.0}, {"HourUTC": "2025-06-01T23:00:00", "SpotPriceDKK": None},
            {"TimeUTC": "2025-10-01T10:00:00", "DayAheadPriceDKK": 1234.5}, {"HourUTC": "2025-06-02T00:00:00", "SpotPriceDKK": True}]
    prices = backfill.spot_prices(rows)
    assert [p["dkk"] for p in prices] == [0.5, 1.2345]
    assert sources.spot_days(prices)["2025-06-02"][0] == 0.5                 # midnight in Denmark


def test_further_back_goes_on_from_where_each_part_reached(history):
    from app.core import settings
    from app.sections.cars import backfill, store
    store.keep("backfill", {"first": "2026-12-09", "start": "2026-06-09", "parts": {
        "temp": {"done": True, "ok": True, "text": "", "at": 0}, "spot": {"done": True, "ok": True, "text": "", "at": 0},
        "fuel": {"done": True, "ok": True, "text": "", "at": 0, "method": backfill.FUEL_METHOD}}})
    settings.save({"carBackMonths": 24})
    backfill.job()
    asked = [(name, params) for name, params in history["asked"]]
    archive = next(p for name, p in asked if name == "archive")
    assert (archive["start_date"], archive["end_date"]) == ("2024-12-09", "2026-06-08")
    quarters, hours = next(p for name, p in asked if name == "spot"), next(p for name, p in asked if name == "elspot")
    assert (quarters["start"], quarters["end"]) == ("2025-09-30", "2026-06-10")     # from DayAheadPrices' first day
    assert (hours["start"], hours["end"]) == ("2024-12-08", "2025-10-02")           # and the hours before it
    assert [name for name, _ in asked].count("bulletin") == 1
    held = store.state("backfill")
    assert held["start"] == "2024-12-09" and all(held["parts"][p]["done"] for p in ("temp", "spot"))
    assert held["parts"]["fuel"]["ok"] and held["parts"]["fuel"]["method"] == backfill.FUEL_METHOD
    oldest = _row("2024-12-09")
    assert oldest["backfilled"] and oldest["tempHours"] and oldest["spot"][4] is None and oldest["spot"][5] == 0.9   # 03 UTC: 04 here
    assert _row("2025-10-01")["spot"] == [0.6] * 24
    history["asked"].clear()
    settings.save({"carBackMonths": 6})                                 # less: nothing asked, nothing deleted
    backfill.job()
    assert history["asked"] == [] and store.state("backfill")["start"] == "2024-12-09" and _row("2024-12-09")["spot"]


def test_the_tariffs_rows_reach_a_year_before_the_first_day_fetched(upstream):
    from app.core import settings
    from app.sections.cars import sources, store
    store.keep("backfill", {"first": upstream["today"], "start": "2024-12-09", "parts": {}})
    settings.save({"carTariff": f"{GLN}|C"})
    sources.job()
    asked = [p for name, p in upstream["asked"] if name == "tariff"]
    assert len(asked) == 1 and asked[0]["start"] == "2023-11-05"         # 400 days before
    sources.job()
    assert len([p for name, p in upstream["asked"] if name == "tariff"]) == 1
    store.keep("backfill", {"first": upstream["today"], "start": "2023-12-09", "parts": {}})     # further back
    sources.job()
    asked = [p for name, p in upstream["asked"] if name == "tariff"]
    assert len(asked) == 2 and asked[1]["start"] == "2022-11-04"


def test_a_pause_for_the_quarters_does_not_hold_the_hours_before_them(history):
    from app.core import settings
    from app.sections.cars import backfill, store
    store.keep("backfill", {"first": "2026-12-09", "start": "2026-06-09", "parts": {
        "spot": {"done": True, "ok": True, "text": "", "at": 0, "since": "2026-06-09"}}})
    settings.save({"carBackMonths": 24})
    history["answers"]["busy"] = True                                   # DayAheadPrices answers 429
    backfill.job()
    assert _row("2024-12-09")["spot"] and _row("2025-09-30")["spot"]    # Elspotprices' hours came all the same
    assert _row("2025-10-01")["spot"] is None and _row("2026-06-08")["spot"] is None
    said = _named(backfill.status())["Hentet bagud: spotpriser"]
    assert said["ok"] is False and "mangler fra 1. oktober 2025 til 8. juni 2026: Energi Data Service har bedt om en pause" in said["text"]
    history["answers"]["busy"] = False
    history["asked"].clear()
    held = store.state("backfill")
    held["parts"]["spot"].update({"next": 0, "wait_quarters": 0})      # the pause is over
    store.keep("backfill", held)
    from app.sections.dklive import energy
    energy.reset()
    backfill.job()
    assert [name for name, _ in history["asked"] if name in ("spot", "elspot")] == ["spot"]    # only what was missing
    assert _row("2025-10-01")["spot"] == [0.6] * 24 and store.state("backfill")["parts"]["spot"]["done"]


def test_days_the_tariff_has_no_prices_for_are_said(history):
    from app.core import settings
    from app.sections.cars import backfill, sources, store
    today = _today()
    backfill.job()
    settings.save({"carTariff": f"{GLN}|C"})
    rows = [{**r, "ValidFrom": f"{_shift(today, -60)}T00:00:00"} for r in _rows_around(today)]     # the code is two months old
    store.keep("tariff", {"key": f"{GLN}|C", "name": "Net A/S, Nettarif C", "rows": rows, "at": time.time(), "from": sources.window()})
    backfill.charges()
    said = _named(backfill.status())["Hentet bagud: tariffer"]
    assert said["ok"] is False and "uden, da tariffen ikke har priser fra " in said["text"]
    assert _row(_shift(today, -30))["tariff"] and _row(_shift(today, -90))["tariff"] is None
