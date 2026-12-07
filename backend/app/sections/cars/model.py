"""What 100 km costs in an electric, a petrol and a diesel car on one day, from that day's
prices and temperature. Pure functions: the log keeps the day's raw figures, and the page
works out the costs with each person's own cars, so changing a car changes every day.

Cold is the reason for the temperature: an electric car goes noticeably shorter on a
charge in winter. It heats the cabin from the battery, a cold battery takes less back
when braking, and winter tyres roll heavier. FDM measures 20-30 % more consumption in
winter. A heat pump heats up to three times as efficiently as a heating element, so it
takes some of that away. A petrol or diesel car loses much less: it heats with the
engine's waste heat, and only cold starts and thicker oil cost it. The figures below are
estimates on that basis, not measurements, and the page says so.
"""
from __future__ import annotations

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
    "kmPerYear": 15000,
    "evKwh": 17.0,          # kWh/100 km in mild weather, at the battery
    "evBattery": 60.0,      # usable kWh, for the range
    "evHeatPump": True,
    "chargerKw": 11.0,      # the charger at home
    "chargeLoss": 10.0,     # % lost between the meter and the battery
    "homeShare": 90.0,      # % charged at home; the rest at public chargers
    "publicPrice": 3.5,     # kr/kWh at public chargers, VAT included
    "petrolKmL": 18.0,      # km/l in mild weather, as Danes give it
    "dieselKmL": 22.0,
    "evFixed": 0.0,         # kr a year: owner tax, insurance, service and tyres
    "petrolFixed": 0.0,
    "dieselFixed": 0.0,
}

# key: (smallest, largest, kind); kind is "int", "float" or "bool"
LIMITS: dict[str, tuple[float, float, str]] = {
    "kmPerYear": (0, 100_000, "int"),
    "evKwh": (8, 40, "float"),
    "evBattery": (10, 200, "float"),
    "evHeatPump": (0, 1, "bool"),
    "chargerKw": (1, 22, "float"),
    "chargeLoss": (0, 30, "float"),
    "homeShare": (0, 100, "float"),
    "publicPrice": (0, 15, "float"),
    "petrolKmL": (4, 50, "float"),
    "dieselKmL": (4, 50, "float"),
    "evFixed": (0, 200_000, "float"),
    "petrolFixed": (0, 200_000, "float"),
    "dieselFixed": (0, 200_000, "float"),
}

# What the person calls each setting, for the messages: the keys are identifiers.
NAMES = {
    "kmPerYear": "Km om året", "evKwh": "Elbilens forbrug", "evBattery": "Batteriet", "evHeatPump": "Varmepumpe",
    "chargerKw": "Ladeboksen", "chargeLoss": "Ladetabet", "homeShare": "Andelen ladet hjemme", "publicPrice": "Prisen ude",
    "petrolKmL": "Benzinbilens km/l", "dieselKmL": "Dieselbilens km/l", "evFixed": "Elbilens faste udgifter",
    "petrolFixed": "Benzinbilens faste udgifter", "dieselFixed": "Dieselbilens faste udgifter",
}
OLD_KEYS = {"petrolL": "petrolKmL", "dieselL": "dieselKmL"}     # 0.11.0 kept l/100 km

CARS = ("ev", "evArrival", "petrol", "diesel")
FIXED = {"ev": "evFixed", "evArrival": "evFixed", "petrol": "petrolFixed", "diesel": "dieselFixed"}


class Invalid(ValueError):
    """A car setting that cannot be stored; the text is shown to the person."""


def clean_profile(patch: dict, held: dict | None = None) -> dict:
    """`held` with what `patch` changes, every value checked."""
    out = {**DEFAULT_PROFILE, **(held or {})}
    for key, value in (patch or {}).items():
        if key not in LIMITS:
            raise Invalid(f"Ukendt indstilling: {key}.")
        low, high, kind = LIMITS[key]
        name = NAMES[key]
        if kind == "bool":
            if not isinstance(value, bool):
                raise Invalid(f"{name} skal være ja eller nej.")
            out[key] = value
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


def ev_cold(profile: dict, temp: float | None) -> float:
    return cold(temp, EV_COLD_HEAT_PUMP if profile["evHeatPump"] else EV_COLD)


def ev_kwh(profile: dict, temp: float | None) -> float:
    """kWh from the meter per 100 km: the battery's share, cold and charging loss included."""
    return profile["evKwh"] * ev_cold(profile, temp) * (1 + profile["chargeLoss"] / 100)


def range_km(profile: dict, temp: float | None) -> float:
    return profile["evBattery"] / (profile["evKwh"] * ev_cold(profile, temp)) * 100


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


def day_costs(day: dict, profile: dict, markup_ore: float) -> dict:
    """One day of the log with what 100 km cost in each car, in kr. None where a price
    is missing: the day was not watched, or the source did not answer."""
    temp = day.get("temp")
    prices = hour_prices(day.get("spot"), day.get("tariff"), markup_ore)
    per_100 = ev_kwh(profile, temp)
    share = profile["homeShare"] / 100
    need = profile["kmPerYear"] / 365 * per_100 / 100 * share
    smart_order = sorted((h for h in HOME_HOURS if prices[h] is not None), key=lambda h: prices[h])
    smart = charging(prices, smart_order, need, profile["chargerKw"])
    arrival = charging(prices, ARRIVAL_ORDER, need, profile["chargerKw"])
    petrol = _mean(day.get("petrolSum") or 0.0, day.get("petrolN") or 0)
    diesel = _mean(day.get("dieselSum") or 0.0, day.get("dieselN") or 0)

    def electric(home: float | None) -> float | None:
        if home is None and share > 0:
            return None
        return per_100 * (share * (home or 0.0) + (1 - share) * profile["publicPrice"])

    fuel_cold = cold(temp, FUEL_COLD)
    spot_known = [s for s in (day.get("spot") or []) if s is not None]
    return {
        "day": day["day"],
        "temp": temp, "rain": day.get("rain"), "snow": day.get("snow"),
        "petrolPrice": petrol, "dieselPrice": diesel,
        "spot": sum(spot_known) / len(spot_known) if spot_known else None,
        "elSmart": smart, "elArrival": arrival,
        "evKwh": per_100, "evCold": ev_cold(profile, temp) - 1, "fuelCold": fuel_cold - 1,
        "rangeKm": range_km(profile, temp),
        "ev": electric(smart), "evArrival": electric(arrival),
        "petrol": None if petrol is None else 100 / profile["petrolKmL"] * fuel_cold * petrol,
        "diesel": None if diesel is None else 100 / profile["dieselKmL"] * fuel_cold * diesel,
    }


def kroner(per_100: float | None, profile: dict, car: str, days: float = 1.0) -> float | None:
    """kr for `days` days of driving at the person's km a year, fixed costs included."""
    if per_100 is None:
        return None
    return profile["kmPerYear"] / 365 * days * per_100 / 100 + profile[FIXED[car]] / 365 * days


def months(days: list[dict], profile: dict) -> list[dict]:
    """Each month of the log, newest first: the average cost of 100 km, and a whole month
    at the person's km a year, fixed costs included."""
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
    """What the days of the log cost so far in each car, at the person's km a year."""
    out = {}
    for car in CARS:
        known = [kroner(d[car], profile, car) for d in days if d[car] is not None]
        out[car] = sum(known) if known else None
    return out
