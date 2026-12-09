"""What 100 km costs in each car on one day, from that day's prices and temperature, with
the car's fixed costs spread on its km a year. The cars come in two groups, primary and
secondary, each an electric car and a fuel car driven the same km: the difference between
the two is the point. Pure functions: the log keeps the day's raw figures, and the page
works out the costs with each person's own cars, so changing a car, its km or its fixed
costs changes every day.

Cold is the reason for the temperature: an electric car goes noticeably shorter on a
charge in winter. It heats the cabin from the battery, a cold battery takes less back
when braking, and winter tyres roll heavier. How much is taken from Recurrent's study of
more than 59,000 electric cars of 39 models, as iNPUT reported it on 7 December 2026
(RANGE_KEPT below). A heat pump heats up to three times as efficiently as a heating
element, so it takes some of that away. A petrol or diesel car loses much less: it heats
with the engine's waste heat, and only cold starts and thicker oil cost it; its 6 % is an
estimate, and the page says so.
"""
from __future__ import annotations

import re

COLD_FROM = 15.0            # °C: no cold factor above this
REFERENCE = -5.0            # °C: where FUEL_COLD is reached
COLDEST = -15.0             # °C: colder than this counts as this
FUEL_COLD = 0.06            # +6 % at -5 °C for petrol and diesel
DRIVING_HOURS = range(6, 19)          # 06:00 to 18:00: the day's temperature is these hours' mean
DRIVING_HOURS_NEEDED = 10             # of the 13, or the day's mean counts instead
# The share of its mild-weather range an electric car keeps in the cold: on average 78 % at
# 0 °C and 69 % at -7 °C in Recurrent's study. A heat pump keeps up to about 8 points more:
# the same Tesla Model S kept 7 points more with one at 0 °C, and 6 at -7 °C, so a car with
# a heat pump keeps those points more than the average. Straight lines between the points,
# from all of it at COLD_FROM, and on below -7 °C as from 0 °C to -7 °C, down to COLDEST.
# The car then uses as much more per km as the range it lost: 1 / the share.
RANGE_KEPT: dict[bool, tuple[tuple[float, float], ...]] = {
    False: ((COLD_FROM, 1.0), (0.0, 0.78), (-7.0, 0.69)),
    True: ((COLD_FROM, 1.0), (0.0, 0.85), (-7.0, 0.75)),
}
VAT = 1.25
EVENING = list(range(17, 24))
NIGHT = list(range(0, 7))
HOME_HOURS = NIGHT + EVENING          # the car is at home: charged in these hours of the day
ARRIVAL_ORDER = EVENING + NIGHT       # charged at once on coming home at five
SMALLEST_CHARGE = 0.1                 # kWh: a price even on a day with no driving
FUELS = ("petrol", "diesel")

DEFAULT_PROFILE: dict = {
    # The primary car: an electric car and a fuel car, compared at the same km a year. Each
    # car is on the page or not: the difference is there when both are.
    "km": 15000,
    "evOn": True,
    "evName": "Elbil",
    "evModel": "",          # Open EV Data's id when chosen from the list
    "evKwh": 17.0,          # kWh/100 km in mild weather, at the battery
    "evBattery": 60.0,      # usable kWh, for the range
    "evHeatPump": True,
    "evFixed": 0.0,         # kr a year: owner tax, insurance, service and tyres
    "fuelOn": True,
    "fuelName": "Benzinbil",
    "fuelType": "petrol",   # or "diesel"
    "fuelKmL": 18.0,        # km/l in mild weather, as Danes give it
    "fuelFixed": 0.0,
    # The secondary car, the same again.
    "km2": 10000,
    "ev2On": True,
    "ev2Name": "Elbil",
    "ev2Model": "",
    "ev2Kwh": 15.0,
    "ev2Battery": 50.0,
    "ev2HeatPump": False,
    "ev2Fixed": 0.0,
    "fuel2On": True,
    "fuel2Name": "Dieselbil",
    "fuel2Type": "diesel",
    "fuel2KmL": 22.0,
    "fuel2Fixed": 0.0,
    # Charging, for both electric cars.
    "chargerKw": 11.0,      # the charger at home
    "chargeLoss": 10.0,     # % lost between the meter and the battery
    "homeShare": 90.0,      # % charged at home; the rest at public chargers
    "publicPrice": 3.5,     # kr/kWh at public chargers, VAT included
}

# key: (smallest, largest, kind); kind is "int", "float", "bool", "text" (a name, by length),
# "id" (Open EV Data's, or none) or "fuel" (petrol or diesel)
LIMITS: dict[str, tuple[float, float, str]] = {
    "chargerKw": (1, 22, "float"),
    "chargeLoss": (0, 30, "float"),
    "homeShare": (0, 100, "float"),
    "publicPrice": (0, 15, "float"),
}
# What the person calls each setting, for the messages: the keys are identifiers.
NAMES = {"chargerKw": "Ladeboksen", "chargeLoss": "Ladetabet", "homeShare": "Andelen ladet hjemme",
         "publicPrice": "Prisen ude"}
for _suffix, _group in (("", "primære"), ("2", "sekundære")):
    LIMITS[f"km{_suffix}"] = (100, 100_000, "int")          # the fixed costs are spread on it
    NAMES[f"km{_suffix}"] = f"Den {_group} bils km om året"
    for _car, _what in (("ev", "elbil"), ("fuel", "brændstofbil")):
        LIMITS[f"{_car}{_suffix}On"] = (0, 1, "bool")
        NAMES[f"{_car}{_suffix}On"] = f"Den {_group} {_what}"
    for _part, _limit, _what in (("Name", (1, 40, "text"), "navn"), ("Model", (0, 36, "id"), "model"),
                                 ("Kwh", (8, 40, "float"), "forbrug"), ("Battery", (10, 200, "float"), "batteri"),
                                 ("HeatPump", (0, 1, "bool"), "varmepumpe"), ("Fixed", (0, 200_000, "float"), "faste udgifter")):
        LIMITS[f"ev{_suffix}{_part}"] = _limit
        NAMES[f"ev{_suffix}{_part}"] = f"Den {_group} elbils {_what}"
    for _part, _limit, _what in (("Name", (1, 40, "text"), "navn"), ("Type", (0, 0, "fuel"), "brændstof"),
                                 ("KmL", (4, 50, "float"), "km/l"), ("Fixed", (0, 200_000, "float"), "faste udgifter")):
        LIMITS[f"fuel{_suffix}{_part}"] = _limit
        NAMES[f"fuel{_suffix}{_part}"] = f"Den {_group} brændstofbils {_what}"
del _suffix, _group, _part, _limit, _what, _car

# Keys of the cars before the two groups (0.11 to 0.13): a page still open from then.
GONE = {"kmPerYear", "evKm", "ev2Km", "petrolName", "petrolKm", "petrolKmL", "petrolFixed",
        "dieselName", "dieselKm", "dieselKmL", "dieselFixed"}
EV_KEYS = {1: ("evKwh", "evBattery", "evHeatPump"), 2: ("ev2Kwh", "ev2Battery", "ev2HeatPump")}
EV_KM = {1: "km", 2: "km2"}
UNSAFE_TEXT = re.compile(r"[\x00-\x1f\x7f<>]")
MODEL_ID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")

# The lines: each group's electric car, charged in the cheapest hours and on coming home,
# and its fuel car.
CARS = ("ev", "evArrival", "fuel", "ev2", "ev2Arrival", "fuel2")
FIXED = {"ev": "evFixed", "evArrival": "evFixed", "fuel": "fuelFixed",
         "ev2": "ev2Fixed", "ev2Arrival": "ev2Fixed", "fuel2": "fuel2Fixed"}
KM = {"ev": "km", "evArrival": "km", "fuel": "km", "ev2": "km2", "ev2Arrival": "km2", "fuel2": "km2"}


class Invalid(ValueError):
    """A car setting that cannot be stored; the text is shown to the person."""


def clean_profile(patch: dict, held: dict | None = None) -> dict:
    """`held` with what `patch` changes, every value checked."""
    out = {**DEFAULT_PROFILE, **(held or {})}
    patch = dict(patch or {})
    if GONE & set(patch):
        raise Invalid("Siden er fra før en opdatering af Bilregnskab. Genindlæs den, og skriv bilerne ind igen.")
    for key, value in patch.items():
        if key not in LIMITS:
            raise Invalid(f"Ukendt indstilling: {key}.")
        low, high, kind = LIMITS[key]
        name = NAMES[key]
        if kind == "bool":
            if not isinstance(value, bool):
                raise Invalid(f"{name} skal være ja eller nej.")
            out[key] = value
            continue
        if kind == "fuel":
            if value not in FUELS:
                raise Invalid(f"{name} skal være benzin eller diesel.")
            out[key] = value
            continue
        if kind in ("text", "id"):
            text = str(value if value is not None else "").strip()
            if kind == "id" and text and not MODEL_ID.match(text):
                raise Invalid(f"{name} findes ikke på listen.")
            if kind == "text" and (not low <= len(text) <= high or UNSAFE_TEXT.search(text)):
                raise Invalid(f"{name} skal være 1 til {high:g} tegn, uden < og >.")
            out[key] = text
            continue
        if isinstance(value, bool):
            raise Invalid(f"{name} skal være et tal.")
        try:
            number = float(value)
        except (TypeError, ValueError):
            raise Invalid(f"{name} skal være et tal.") from None
        if not low <= number <= high:
            raise Invalid(f"{name} skal være mellem {low:g} og {high:g}.")
        out[key] = int(round(number)) if kind == "int" else number
    return out


def cold(temp: float | None, extra: float) -> float:
    """The factor on consumption at `temp`: 1 at COLD_FROM and above, 1 + `extra` at
    REFERENCE, rising evenly in between and on to COLDEST."""
    if temp is None:
        return 1.0
    below = min(max(COLD_FROM - temp, 0.0), COLD_FROM - COLDEST)
    return 1.0 + extra * below / (COLD_FROM - REFERENCE)


def range_kept(temp: float | None, heat_pump: bool) -> float:
    """The share of its mild-weather range an electric car keeps at `temp` (RANGE_KEPT)."""
    if temp is None:
        return 1.0
    points = RANGE_KEPT[heat_pump]
    temp = max(temp, COLDEST)
    if temp >= points[0][0]:
        return 1.0
    for (warm, kept_warm), (colder, kept_colder) in zip(points, points[1:]):
        if temp >= colder:
            return kept_warm + (kept_colder - kept_warm) * (warm - temp) / (warm - colder)
    (warm, kept_warm), (colder, kept_colder) = points[-2], points[-1]
    return kept_colder + (kept_colder - kept_warm) * (colder - temp) / (warm - colder)


def ev_cold(profile: dict, temp: float | None, car: int = 1) -> float:
    """The factor on the electric car's consumption: as much more per km as the range it lost."""
    return 1.0 / range_kept(temp, bool(profile[EV_KEYS[car][2]]))


def ev_kwh(profile: dict, temp: float | None, car: int = 1) -> float:
    """kWh from the meter per 100 km: the battery's share, cold and charging loss included."""
    return profile[EV_KEYS[car][0]] * ev_cold(profile, temp, car) * (1 + profile["chargeLoss"] / 100)


def range_km(profile: dict, temp: float | None, car: int = 1) -> float:
    kwh, battery, _ = EV_KEYS[car]
    return profile[battery] / (profile[kwh] * ev_cold(profile, temp, car)) * 100


def hour_prices(spot: list | None, tariff: list | None, markup_ore: float) -> list[float | None]:
    """kr/kWh in each hour of the day as the bill has it: the spot price, the grid's and
    the state's charges, the power company's own addition and VAT."""
    spot = spot or [None] * 24
    tariff = tariff or [None] * 24
    return [None if s is None or t is None else (s + t + markup_ore / 100) * VAT for s, t in zip(spot, tariff)]


def charging(prices: list[float | None], order: list[int], kwh: float, charger_kw: float) -> float | None:
    """The average kr/kWh when `kwh` is charged at `charger_kw`, hour by hour in `order`.
    Hours without a price are skipped."""
    left, cost = max(kwh, SMALLEST_CHARGE), 0.0
    wanted = left
    for hour in order:
        price = prices[hour]
        if price is None:
            continue
        take = min(left, charger_kw)
        cost += take * price
        left -= take
        if left <= 1e-9:
            break
    done = wanted - left
    return cost / done if done > 0 else None


def _mean(total: float, count: int) -> float | None:
    return total / count if count else None


def _electric(prices: list, profile: dict, temp: float | None, car: int) -> dict:
    """One electric car's day: kr per 100 km charged in the cheapest hours and charged on
    coming home, and the kWh prices it paid at home."""
    per_100 = ev_kwh(profile, temp, car)
    share = profile["homeShare"] / 100
    need = profile[EV_KM[car]] / 365 * per_100 / 100 * share
    smart_order = sorted((h for h in HOME_HOURS if prices[h] is not None), key=lambda h: prices[h])
    smart = charging(prices, smart_order, need, profile["chargerKw"])
    arrival = charging(prices, ARRIVAL_ORDER, need, profile["chargerKw"])

    def cost(home: float | None) -> float | None:
        if home is None and share > 0:
            return None
        return per_100 * (share * (home or 0.0) + (1 - share) * profile["publicPrice"])

    return {"smart": smart, "arrival": arrival, "kwh": per_100, "cold": ev_cold(profile, temp, car) - 1,
            "range": range_km(profile, temp, car), "cost": cost(smart), "costArrival": cost(arrival)}


def fixed_per_100(profile: dict, car: str) -> float:
    """The car's fixed costs spread on its group's km a year, in kr per 100 km: 10,000 kr a
    year over 15,000 km is 67 kr. More km make each one cheaper."""
    return profile[FIXED[car]] / profile[KM[car]] * 100


def driving_temp(day: dict) -> float | None:
    """The day's temperature for the costs: the mean from 06:00 to 18:00, when the cars are
    driven, rather than over the night too (Søren). A day logged without its hours, as
    before 0.15.2, has its mean over the whole day."""
    hours = day.get("tempHours") or []
    known = [hours[h] for h in DRIVING_HOURS if h < len(hours) and hours[h] is not None]
    if len(known) >= DRIVING_HOURS_NEEDED:
        return sum(known) / len(known)
    return day.get("temp")


def day_costs(day: dict, profile: dict, markup_ore: float) -> dict:
    """One day of the log with what 100 km cost in each car, in kr: the day's power or fuel
    and the car's fixed costs per 100 km. None where a price is missing: the day was not
    watched, or the source did not answer. A car that is not on the page is None throughout.
    `temp` is the day's temperature from 06:00 to 18:00, which the cold is worked out from."""
    temp = driving_temp(day)
    prices = hour_prices(day.get("spot"), day.get("tariff"), markup_ore)
    first = _electric(prices, profile, temp, 1) if profile["evOn"] else None
    second = _electric(prices, profile, temp, 2) if profile["ev2On"] else None
    pump = {"petrol": _mean(day.get("petrolSum") or 0.0, day.get("petrolN") or 0),
            "diesel": _mean(day.get("dieselSum") or 0.0, day.get("dieselN") or 0)}
    fuel_cold = cold(temp, FUEL_COLD)
    spot_known = [s for s in (day.get("spot") or []) if s is not None]

    def per_100(car: str, energy: float | None) -> float | None:
        return None if energy is None else energy + fixed_per_100(profile, car)

    def fuel(slot: str) -> float | None:
        """The fuel car's petrol or diesel per 100 km, as its type says."""
        price = pump[profile[f"{slot}Type"]]
        return None if price is None else 100 / profile[f"{slot}KmL"] * fuel_cold * price

    return {
        "day": day["day"],
        "backfilled": bool(day.get("backfilled")), "filled": day.get("filled") or [], "fuelWeek": day.get("fuelWeek"),
        "temp": temp, "rain": day.get("rain"), "snow": day.get("snow"),
        "petrolPrice": pump["petrol"], "dieselPrice": pump["diesel"],
        "spot": sum(spot_known) / len(spot_known) if spot_known else None,
        "elSmart": first and first["smart"], "elArrival": first and first["arrival"],
        "evKwh": first and first["kwh"], "evCold": first and first["cold"], "rangeKm": first and first["range"],
        "ev2Kwh": second and second["kwh"], "ev2Cold": second and second["cold"], "range2Km": second and second["range"],
        "el2Smart": second and second["smart"], "el2Arrival": second and second["arrival"],
        "fuelCold": fuel_cold - 1,
        "ev": first and per_100("ev", first["cost"]), "evArrival": first and per_100("evArrival", first["costArrival"]),
        "fuel": per_100("fuel", fuel("fuel")) if profile["fuelOn"] else None,
        "ev2": second and per_100("ev2", second["cost"]), "ev2Arrival": second and per_100("ev2Arrival", second["costArrival"]),
        "fuel2": per_100("fuel2", fuel("fuel2")) if profile["fuel2On"] else None,
    }


def kroner(per_100: float | None, profile: dict, car: str, days: float = 1.0) -> float | None:
    """kr for `days` days of driving at the car's group's km a year. `per_100` has the fixed
    costs in already, spread on the same km, so they count once."""
    if per_100 is None:
        return None
    return profile[KM[car]] / 365 * days * per_100 / 100


def months(days: list[dict], profile: dict) -> list[dict]:
    """Each month of the log, newest first: the average cost of 100 km, and a whole month
    at each group's km a year, fixed costs included."""
    by_month: dict[str, list[dict]] = {}
    for d in days:
        by_month.setdefault(d["day"][:7], []).append(d)
    out = []
    for month in sorted(by_month, reverse=True):
        rows = by_month[month]
        entry: dict = {"month": month, "days": len(rows), "backfilled": sum(1 for r in rows if r.get("backfilled"))}
        for car in CARS:
            known = [r[car] for r in rows if r[car] is not None]
            average = sum(known) / len(known) if known else None
            entry[car] = average
            entry[f"{car}Month"] = kroner(average, profile, car, 365 / 12)
        out.append(entry)
    return out


def totals(days: list[dict], profile: dict) -> dict:
    """What the days of the log cost so far in each car, at its group's km a year."""
    out = {}
    for car in CARS:
        known = [kroner(d[car], profile, car) for d in days if d[car] is not None]
        out[car] = sum(known) if known else None
    return out
