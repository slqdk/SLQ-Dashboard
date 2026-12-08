"""What 100 km costs in each car on one day, from that day's prices and temperature, with
the car's fixed costs spread on its own km a year. Pure functions: the log keeps the day's
raw figures, and the page works out the costs with each person's own cars, so changing a
car, its km or its fixed costs changes every day.

Cold is the reason for the temperature: an electric car goes noticeably shorter on a
charge in winter. It heats the cabin from the battery, a cold battery takes less back
when braking, and winter tyres roll heavier. FDM measures 20-30 % more consumption in
winter. A heat pump heats up to three times as efficiently as a heating element, so it
takes some of that away. A petrol or diesel car loses much less: it heats with the
engine's waste heat, and only cold starts and thicker oil cost it. The figures below are
estimates on that basis, not measurements, and the page says so.
"""
from __future__ import annotations

import re

COLD_FROM = 15.0            # °C: no cold factor above this
REFERENCE = -5.0            # °C: where the factors below are reached
COLDEST = -15.0             # °C: colder than this counts as this
EV_COLD = 0.25              # +25 % at -5 °C without a heat pump
EV_COLD_HEAT_PUMP = 0.15    # +15 % with one
FUEL_COLD = 0.06            # +6 % at -5 °C for petrol and diesel
VAT = 1.25
EVENING = list(range(17, 24))
NIGHT = list(range(0, 7))
HOME_HOURS = NIGHT + EVENING          # the car is at home: charged in these hours of the day
ARRIVAL_ORDER = EVENING + NIGHT       # charged at once on coming home at five
SMALLEST_CHARGE = 0.1                 # kWh: a price even on a day with no driving

DEFAULT_PROFILE: dict = {
    "evName": "Elbil 1",
    "evModel": "",          # Open EV Data's id when chosen from the list
    "evKm": 15000,          # km a year: each car is driven its own
    "evKwh": 17.0,          # kWh/100 km in mild weather, at the battery
    "evBattery": 60.0,      # usable kWh, for the range
    "evHeatPump": True,
    "evFixed": 0.0,         # kr a year: owner tax, insurance, service and tyres
    "ev2On": True,          # a second electric car to compare with
    "ev2Name": "Elbil 2",
    "ev2Model": "",
    "ev2Km": 15000,
    "ev2Kwh": 15.0,
    "ev2Battery": 50.0,
    "ev2HeatPump": False,
    "ev2Fixed": 0.0,
    "chargerKw": 11.0,      # the charger at home, shared by both
    "chargeLoss": 10.0,     # % lost between the meter and the battery
    "homeShare": 90.0,      # % charged at home; the rest at public chargers
    "publicPrice": 3.5,     # kr/kWh at public chargers, VAT included
    "petrolName": "Benzinbil",
    "petrolKm": 15000,
    "petrolKmL": 18.0,      # km/l in mild weather, as Danes give it
    "petrolFixed": 0.0,
    "dieselName": "Dieselbil",
    "dieselKm": 15000,
    "dieselKmL": 22.0,
    "dieselFixed": 0.0,
}

# key: (smallest, largest, kind); kind is "int", "float", "bool", "text" (a name, by length)
# or "id" (Open EV Data's, or none)
LIMITS: dict[str, tuple[float, float, str]] = {
    "evName": (1, 40, "text"),
    "evModel": (0, 36, "id"),
    "evKm": (100, 100_000, "int"),          # the fixed costs are spread on it
    "evKwh": (8, 40, "float"),
    "evBattery": (10, 200, "float"),
    "evHeatPump": (0, 1, "bool"),
    "evFixed": (0, 200_000, "float"),
    "ev2On": (0, 1, "bool"),
    "ev2Name": (1, 40, "text"),
    "ev2Model": (0, 36, "id"),
    "ev2Km": (100, 100_000, "int"),
    "ev2Kwh": (8, 40, "float"),
    "ev2Battery": (10, 200, "float"),
    "ev2HeatPump": (0, 1, "bool"),
    "ev2Fixed": (0, 200_000, "float"),
    "chargerKw": (1, 22, "float"),
    "chargeLoss": (0, 30, "float"),
    "homeShare": (0, 100, "float"),
    "publicPrice": (0, 15, "float"),
    "petrolName": (1, 40, "text"),
    "petrolKm": (100, 100_000, "int"),
    "petrolKmL": (4, 50, "float"),
    "petrolFixed": (0, 200_000, "float"),
    "dieselName": (1, 40, "text"),
    "dieselKm": (100, 100_000, "int"),
    "dieselKmL": (4, 50, "float"),
    "dieselFixed": (0, 200_000, "float"),
}

# What the person calls each setting, for the messages: the keys are identifiers.
NAMES = {
    "evKm": "Elbil 1's km om året", "ev2Km": "Elbil 2's km om året", "petrolKm": "Benzinbilens km om året",
    "dieselKm": "Dieselbilens km om året", "evName": "Elbil 1's navn", "evModel": "Elbil 1's model", "evKwh": "Elbil 1's forbrug",
    "evBattery": "Elbil 1's batteri", "evHeatPump": "Varmepumpe", "evFixed": "Elbil 1's faste udgifter",
    "ev2On": "Elbil 2", "ev2Name": "Elbil 2's navn", "ev2Model": "Elbil 2's model", "ev2Kwh": "Elbil 2's forbrug",
    "ev2Battery": "Elbil 2's batteri", "ev2HeatPump": "Varmepumpe", "ev2Fixed": "Elbil 2's faste udgifter",
    "chargerKw": "Ladeboksen", "chargeLoss": "Ladetabet", "homeShare": "Andelen ladet hjemme", "publicPrice": "Prisen ude",
    "petrolName": "Benzinbilens navn", "petrolKmL": "Benzinbilens km/l", "petrolFixed": "Benzinbilens faste udgifter",
    "dieselName": "Dieselbilens navn", "dieselKmL": "Dieselbilens km/l", "dieselFixed": "Dieselbilens faste udgifter",
}
OLD_KEYS = {"petrolL": "petrolKmL", "dieselL": "dieselKmL"}     # 0.11.0 kept l/100 km
SHARED_KM = "kmPerYear"                 # one km a year for all the cars, as 0.11 and 0.12 kept it
EV_KEYS = {1: ("evKwh", "evBattery", "evHeatPump"), 2: ("ev2Kwh", "ev2Battery", "ev2HeatPump")}
EV_KM = {1: "evKm", 2: "ev2Km"}
UNSAFE_TEXT = re.compile(r"[\x00-\x1f\x7f<>]")
MODEL_ID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")

CARS = ("ev", "evArrival", "ev2", "ev2Arrival", "petrol", "diesel")
FIXED = {"ev": "evFixed", "evArrival": "evFixed", "ev2": "ev2Fixed", "ev2Arrival": "ev2Fixed",
         "petrol": "petrolFixed", "diesel": "dieselFixed"}
KM = {"ev": "evKm", "evArrival": "evKm", "ev2": "ev2Km", "ev2Arrival": "ev2Km", "petrol": "petrolKm", "diesel": "dieselKm"}
KM_KEYS = ("evKm", "ev2Km", "petrolKm", "dieselKm")


class Invalid(ValueError):
    """A car setting that cannot be stored; the text is shown to the person."""


def clean_profile(patch: dict, held: dict | None = None) -> dict:
    """`held` with what `patch` changes, every value checked."""
    out = {**DEFAULT_PROFILE, **(held or {})}
    patch = dict(patch or {})
    if SHARED_KM in patch:                  # a page from before the update: every car its km
        shared = patch.pop(SHARED_KM)
        patch = {**{key: shared for key in KM_KEYS}, **patch}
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


def ev_cold(profile: dict, temp: float | None, car: int = 1) -> float:
    return cold(temp, EV_COLD_HEAT_PUMP if profile[EV_KEYS[car][2]] else EV_COLD)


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
    """The car's fixed costs spread on its own km a year, in kr per 100 km: 10,000 kr a
    year over 15,000 km is 67 kr. More km make each one cheaper."""
    return profile[FIXED[car]] / profile[KM[car]] * 100


def day_costs(day: dict, profile: dict, markup_ore: float) -> dict:
    """One day of the log with what 100 km cost in each car, in kr: the day's power or fuel
    and the car's fixed costs per 100 km. None where a price is missing: the day was not
    watched, or the source did not answer. The second electric car is None throughout when
    it is switched off."""
    temp = day.get("temp")
    prices = hour_prices(day.get("spot"), day.get("tariff"), markup_ore)
    first = _electric(prices, profile, temp, 1)
    second = _electric(prices, profile, temp, 2) if profile["ev2On"] else None
    petrol = _mean(day.get("petrolSum") or 0.0, day.get("petrolN") or 0)
    diesel = _mean(day.get("dieselSum") or 0.0, day.get("dieselN") or 0)
    fuel_cold = cold(temp, FUEL_COLD)
    spot_known = [s for s in (day.get("spot") or []) if s is not None]

    def per_100(car: str, energy: float | None) -> float | None:
        return None if energy is None else energy + fixed_per_100(profile, car)

    return {
        "day": day["day"],
        "temp": temp, "rain": day.get("rain"), "snow": day.get("snow"),
        "petrolPrice": petrol, "dieselPrice": diesel,
        "spot": sum(spot_known) / len(spot_known) if spot_known else None,
        "elSmart": first["smart"], "elArrival": first["arrival"],
        "evKwh": first["kwh"], "evCold": first["cold"], "rangeKm": first["range"],
        "ev2Kwh": second and second["kwh"], "ev2Cold": second and second["cold"], "range2Km": second and second["range"],
        "el2Smart": second and second["smart"], "el2Arrival": second and second["arrival"],
        "fuelCold": fuel_cold - 1,
        "ev": per_100("ev", first["cost"]), "evArrival": per_100("evArrival", first["costArrival"]),
        "ev2": second and per_100("ev2", second["cost"]), "ev2Arrival": second and per_100("ev2Arrival", second["costArrival"]),
        "petrol": per_100("petrol", None if petrol is None else 100 / profile["petrolKmL"] * fuel_cold * petrol),
        "diesel": per_100("diesel", None if diesel is None else 100 / profile["dieselKmL"] * fuel_cold * diesel),
    }


def kroner(per_100: float | None, profile: dict, car: str, days: float = 1.0) -> float | None:
    """kr for `days` days of driving at the car's own km a year. `per_100` has the fixed
    costs in already, spread on the same km, so they count once."""
    if per_100 is None:
        return None
    return profile[KM[car]] / 365 * days * per_100 / 100


def months(days: list[dict], profile: dict) -> list[dict]:
    """Each month of the log, newest first: the average cost of 100 km, and a whole month
    at each car's own km a year, fixed costs included."""
    by_month: dict[str, list[dict]] = {}
    for d in days:
        by_month.setdefault(d["day"][:7], []).append(d)
    out = []
    for month in sorted(by_month, reverse=True):
        rows = by_month[month]
        entry: dict = {"month": month, "days": len(rows)}
        for car in CARS:
            known = [r[car] for r in rows if r[car] is not None]
            average = sum(known) / len(known) if known else None
            entry[car] = average
            entry[f"{car}Month"] = kroner(average, profile, car, 365 / 12)
        out.append(entry)
    return out


def totals(days: list[dict], profile: dict) -> dict:
    """What the days of the log cost so far in each car, at its own km a year."""
    out = {}
    for car in CARS:
        known = [kroner(d[car], profile, car) for d in days if d[car] is not None]
        out[car] = sum(known) if known else None
    return out
