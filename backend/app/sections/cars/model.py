"""What 100 km costs in each car on one day, from that day's prices and temperature, with
the car's fixed costs spread on its km a year. The cars come in two groups, primary and
secondary, each an electric car and a fuel car driven the same km a day: the difference
between the two is the point. The year is 365 such days (Søren, 21 December 2026: km a day,
100 for the primary and 50 for the secondary, in place of km a year). Pure functions: the log
keeps the day's raw figures, and the page works out the costs with each person's own cars, so
changing a car, its km or its fixed costs changes every day.

Cold is the reason for the temperature: an electric car goes noticeably shorter on a
charge in winter. It heats the cabin from the battery, a cold battery takes less back
when braking, and winter tyres roll heavier. How much is taken from Recurrent's study of
more than 59,000 electric cars of 39 models, as iNPUT reported it on 7 December 2026
(RANGE_KEPT below). A heat pump heats up to three times as efficiently as a heating
element, so it takes some of that away. A petrol or diesel car loses much less: it heats
with the engine's waste heat, and only cold starts and thicker oil cost it; its 6 % is an
estimate, and the page says so.

Charging loses some of the power on the way to the battery. ADAC counts the loss as the share
of the power taken from the grid that is not there to drive on (6 August 2026: 5.1 to 7.0 %
at an 11 kW charger, 8.0 to 12.8 % at 4.1 kW and 12.7 to 24.2 % at a household socket, the
battery at 20 to 30 °C), so the meter's kWh are the battery's divided by what is left. It
depends on the car and how fast it charges, so each car has its own.

A group's electric car can be a plug-in hybrid instead (Søren, 21 December 2026). It charges
at home every night, in the cheapest hours from 17:00 until 06:00 the next morning, at its
own charger's pace or the charger at home's, whichever is lower, and never anywhere else. It
drives on electricity until the battery is used, then on petrol or diesel: of the group's
km a day, its range on electricity that day, and the rest on fuel. The cold that shortens an
electric car's range shortens its range too. Every day is the same day, so a trip longer than
the others, which would run on fuel for longer, is not in it.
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
HYBRID_NIGHT = list(range(0, 6))      # a plug-in hybrid is charged by 06:00 (Søren)
HYBRID_HOURS = HYBRID_NIGHT + EVENING
HYBRID_ARRIVAL = EVENING + HYBRID_NIGHT
FAST_SHARE = 0.7                      # a stop at a fast charger is from 10 to 80 % of the battery
YEAR_NEEDED = 330                     # days with a temperature before a year is worked out from them
SMALLEST_CHARGE = 0.1                 # kWh: a price even on a day with no driving
FUELS = ("petrol", "diesel")

DEFAULT_PROFILE: dict = {
    # The primary car: an electric car and a fuel car, compared at the same km a day. Each
    # car is on the page or not: the difference is there when both are.
    "kmDay": 100.0,         # km a day, every day: a year is 365 of them
    "evOn": True,
    "evHybrid": False,      # the group's electric car is its plug-in hybrid, below, instead
    "evName": "Elbil",
    "evModel": "",          # Open EV Data's id when chosen from the list
    "evKwh": 17.0,          # kWh/100 km in mild weather, at the battery
    "evBattery": 60.0,      # usable kWh, for the range
    "evHeatPump": True,
    "evLoss": 10.0,         # % of the power from the meter that does not reach the battery
    "evFast": 30.0,         # minutes from 10 to 80 % at a fast charger
    "evFixed": 0.0,         # kr a year: owner tax, insurance, service and tyres
    "hybridModel": "",      # its id on the list (tools/phev_catalogue.py), when chosen from it
    "hybridName": "Plugin-hybrid",
    "hybridKwh": 18.0,      # kWh/100 km on electricity in mild weather, at the battery
    "hybridBattery": 12.0,  # usable kWh
    "hybridHeatPump": False,
    "hybridKw": 3.7,        # its own charger; at home it charges at this or the charger's pace, the lower
    "hybridLoss": 14.0,     # slower charging loses more (ADAC)
    "hybridFuel": "petrol",
    "hybridKmL": 18.0,      # km/l on petrol or diesel once the battery is used, in mild weather
    "hybridFixed": 0.0,
    "fuelOn": True,
    "fuelName": "Benzinbil",
    "fuelType": "petrol",   # or "diesel"
    "fuelKmL": 18.0,        # km/l in mild weather, as Danes give it
    "fuelTank": 50.0,       # litres: how far one tank goes is what the time tied up is counted over
    "fuelFixed": 0.0,
    # The secondary car, the same again.
    "kmDay2": 50.0,
    "ev2On": True,
    "ev2Hybrid": False,
    "ev2Name": "Elbil",
    "ev2Model": "",
    "ev2Kwh": 15.0,
    "ev2Battery": 50.0,
    "ev2HeatPump": False,
    "ev2Loss": 10.0,
    "ev2Fast": 30.0,
    "ev2Fixed": 0.0,
    "hybrid2Model": "",
    "hybrid2Name": "Plugin-hybrid",
    "hybrid2Kwh": 18.0,
    "hybrid2Battery": 12.0,
    "hybrid2HeatPump": False,
    "hybrid2Kw": 3.7,
    "hybrid2Loss": 14.0,
    "hybrid2Fuel": "petrol",
    "hybrid2KmL": 18.0,
    "hybrid2Fixed": 0.0,
    "fuel2On": True,
    "fuel2Name": "Dieselbil",
    "fuel2Type": "diesel",
    "fuel2KmL": 22.0,
    "fuel2Tank": 50.0,
    "fuel2Fixed": 0.0,
    # Charging at home, for every car with a plug; at public chargers, the electric cars only.
    "chargerKw": 11.0,      # the charger at home
    "homeShare": 90.0,      # % an electric car charges at home; the rest at public chargers
    "publicPrice": 3.5,     # kr/kWh at public chargers, VAT included
    "refuelMin": 5.0,       # minutes to fill a tank
}

# key: (smallest, largest, kind); kind is "int", "float", "bool", "text" (a name, by length),
# "id" (Open EV Data's, or none), "pid" (a plug-in hybrid's on the list, or none) or "fuel"
# (petrol or diesel)
LIMITS: dict[str, tuple[float, float, str]] = {
    "chargerKw": (1, 22, "float"),
    "homeShare": (0, 100, "float"),
    "publicPrice": (0, 15, "float"),
    "refuelMin": (1, 60, "float"),
}
# What the person calls each setting, for the messages: the keys are identifiers.
NAMES = {"chargerKw": "Ladeboksen", "homeShare": "Andelen ladet hjemme", "publicPrice": "Prisen ude",
         "refuelMin": "Tiden til en tankning"}
for _suffix, _group in (("", "primære"), ("2", "sekundære")):
    LIMITS[f"kmDay{_suffix}"] = (1, 1000, "float")           # 365 of them: the fixed costs are spread on them
    NAMES[f"kmDay{_suffix}"] = f"Den {_group} bils km om dagen"
    for _car, _what in (("ev", "elbil"), ("fuel", "brændstofbil")):
        LIMITS[f"{_car}{_suffix}On"] = (0, 1, "bool")
        NAMES[f"{_car}{_suffix}On"] = f"Den {_group} {_what}"
    LIMITS[f"ev{_suffix}Hybrid"] = (0, 1, "bool")
    NAMES[f"ev{_suffix}Hybrid"] = f"Den {_group} bils plugin-hybrid"
    for _part, _limit, _what in (("Name", (1, 40, "text"), "navn"), ("Model", (0, 36, "id"), "model"),
                                 ("Kwh", (8, 40, "float"), "forbrug"), ("Battery", (10, 200, "float"), "batteri"),
                                 ("HeatPump", (0, 1, "bool"), "varmepumpe"), ("Loss", (0, 40, "float"), "ladetab"),
                                 ("Fast", (5, 240, "float"), "lynladning"),
                                 ("Fixed", (0, 200_000, "float"), "faste udgifter")):
        LIMITS[f"ev{_suffix}{_part}"] = _limit
        NAMES[f"ev{_suffix}{_part}"] = f"Den {_group} elbils {_what}"
    for _part, _limit, _what in (("Name", (1, 40, "text"), "navn"), ("Model", (0, 80, "pid"), "model"),
                                 ("Kwh", (8, 40, "float"), "forbrug på el"),
                                 ("Battery", (2, 60, "float"), "batteri"), ("HeatPump", (0, 1, "bool"), "varmepumpe"),
                                 ("Kw", (1, 22, "float"), "lader"), ("Loss", (0, 40, "float"), "ladetab"),
                                 ("Fuel", (0, 0, "fuel"), "brændstof"), ("KmL", (4, 50, "float"), "km/l"),
                                 ("Fixed", (0, 200_000, "float"), "faste udgifter")):
        LIMITS[f"hybrid{_suffix}{_part}"] = _limit
        NAMES[f"hybrid{_suffix}{_part}"] = f"Den {_group} plugin-hybrids {_what}"
    for _part, _limit, _what in (("Name", (1, 40, "text"), "navn"), ("Type", (0, 0, "fuel"), "brændstof"),
                                 ("KmL", (4, 50, "float"), "km/l"), ("Tank", (10, 150, "float"), "tank"),
                                 ("Fixed", (0, 200_000, "float"), "faste udgifter")):
        LIMITS[f"fuel{_suffix}{_part}"] = _limit
        NAMES[f"fuel{_suffix}{_part}"] = f"Den {_group} brændstofbils {_what}"
del _suffix, _group, _part, _limit, _what, _car

# Keys of the cars before the two groups (0.11 to 0.13): a page still open from then.
GONE = {"kmPerYear", "evKm", "ev2Km", "petrolName", "petrolKm", "petrolKmL", "petrolFixed",
        "dieselName", "dieselKm", "dieselKmL", "dieselFixed"}
# Keys a page from before 0.18 sends, whose cars are kept: the loss was one for both electric cars,
# and each group had km a year.
MOVED = {"chargeLoss", "km", "km2"}
ELECTRIC = {1: "ev", 2: "ev2"}
HYBRID = {1: "hybrid", 2: "hybrid2"}
DAY_KM = {1: "kmDay", 2: "kmDay2"}
UNSAFE_TEXT = re.compile(r"[\x00-\x1f\x7f<>]")
MODEL_ID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
HYBRID_ID = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")

# The lines: each group's electric car, charged in the cheapest hours and on coming home,
# and its fuel car. The electric car's line is its plug-in hybrid's when the group has one.
CARS = ("ev", "evArrival", "fuel", "ev2", "ev2Arrival", "fuel2")
GROUP = {"ev": 1, "evArrival": 1, "fuel": 1, "ev2": 2, "ev2Arrival": 2, "fuel2": 2}
KM = {car: DAY_KM[group] for car, group in GROUP.items()}


class Invalid(ValueError):
    """A car setting that cannot be stored; the text is shown to the person."""


def clean_profile(patch: dict, held: dict | None = None) -> dict:
    """`held` with what `patch` changes, every value checked."""
    out = {**DEFAULT_PROFILE, **(held or {})}
    patch = dict(patch or {})
    if GONE & set(patch):
        raise Invalid("Siden er fra før en opdatering af Bilregnskab. Genindlæs den, og skriv bilerne ind igen.")
    if MOVED & set(patch):
        raise Invalid("Siden er fra før en opdatering af Bilregnskab. Genindlæs den: bilerne er gemt.")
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
        if kind in ("text", "id", "pid"):
            text = str(value if value is not None else "").strip()
            if kind == "id" and text and not MODEL_ID.match(text) or kind == "pid" and text and (
                    len(text) > high or not HYBRID_ID.match(text)):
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


def electric_car(profile: dict, group: int) -> str:
    """Whose figures the group's electric car has: its electric car's ("ev", "ev2") or its plug-in
    hybrid's ("hybrid", "hybrid2")."""
    return HYBRID[group] if profile[f"{ELECTRIC[group]}Hybrid"] else ELECTRIC[group]


def ev_cold(profile: dict, temp: float | None, car: str = "ev") -> float:
    """The factor on a car's consumption of power: as much more per km as the range it lost.
    `car` is "ev", "ev2", "hybrid" or "hybrid2"."""
    return 1.0 / range_kept(temp, bool(profile[f"{car}HeatPump"]))


def meter_kwh(profile: dict, temp: float | None, car: str = "ev") -> float:
    """kWh from the meter per 100 km on power: the battery's, the cold included, divided by the
    share that reaches it (ADAC's charging loss is a share of the power from the grid)."""
    return profile[f"{car}Kwh"] * ev_cold(profile, temp, car) / (1 - profile[f"{car}Loss"] / 100)


def range_km(profile: dict, temp: float | None, car: str = "ev") -> float:
    """km on a full battery at `temp`."""
    return profile[f"{car}Battery"] / (profile[f"{car}Kwh"] * ev_cold(profile, temp, car)) * 100


def on_power(reach_km: float, day_km: float) -> float:
    """The share of a plug-in hybrid's km on power: a full battery's range of the day's km."""
    return min(1.0, reach_km / day_km)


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


def _cheapest(prices: list, hours: list[int]) -> list[int]:
    return sorted((h for h in hours if prices[h] is not None), key=lambda h: prices[h])


def _electric(prices: list, profile: dict, temp: float | None, group: int) -> dict:
    """One electric car's day: kr per 100 km charged in the cheapest hours and charged on
    coming home, and the kWh prices it paid at home."""
    car = ELECTRIC[group]
    per_100 = meter_kwh(profile, temp, car)
    share = profile["homeShare"] / 100
    need = profile[DAY_KM[group]] * per_100 / 100 * share
    smart = charging(prices, _cheapest(prices, HOME_HOURS), need, profile["chargerKw"])
    arrival = charging(prices, ARRIVAL_ORDER, need, profile["chargerKw"])

    def cost(home: float | None) -> float | None:
        if home is None and share > 0:
            return None
        return per_100 * (share * (home or 0.0) + (1 - share) * profile["publicPrice"])

    return {"smart": smart, "arrival": arrival, "kwh": per_100, "cold": ev_cold(profile, temp, car) - 1,
            "range": range_km(profile, temp, car), "cost": cost(smart), "costArrival": cost(arrival)}


def _hybrid(prices: list, profile: dict, temp: float | None, group: int, pump: dict, fuel_cold: float) -> dict:
    """One plug-in hybrid's day: its share of the km on power, charged at home in the cheapest
    hours from 17:00 until 06:00 or at once on coming home, and the rest on its fuel."""
    car = HYBRID[group]
    per_100 = meter_kwh(profile, temp, car)
    reach = range_km(profile, temp, car)
    day_km = profile[DAY_KM[group]]
    share = on_power(reach, day_km)
    need = day_km * share * per_100 / 100
    pace = min(profile["chargerKw"], profile[f"{car}Kw"])
    smart = charging(prices, _cheapest(prices, HYBRID_HOURS), need, pace)
    arrival = charging(prices, HYBRID_ARRIVAL, need, pace)
    price = pump[profile[f"{car}Fuel"]]
    fuel = None if price is None else (1 - share) * 100 / profile[f"{car}KmL"] * fuel_cold * price

    def power(home: float | None) -> float | None:
        return None if home is None else share * per_100 * home

    def cost(home: float | None) -> float | None:
        if power(home) is None or fuel is None and share < 1:
            return None
        return power(home) + (fuel or 0.0)

    return {"smart": smart, "arrival": arrival, "kwh": per_100, "cold": ev_cold(profile, temp, car) - 1,
            "range": reach, "share": share, "power": power(smart), "fuel": fuel,
            "cost": cost(smart), "costArrival": cost(arrival)}


def fixed_key(profile: dict, car: str) -> str:
    """The key of a line's car's fixed costs: the plug-in hybrid's when it is the group's electric car."""
    if car.startswith("fuel"):
        return f"{car}Fixed"
    return f"{electric_car(profile, GROUP[car])}Fixed"


def year_km(profile: dict, car: str) -> float:
    """The km a year of a line's group: 365 days of its km a day."""
    return profile[KM[car]] * 365


def fixed_per_100(profile: dict, car: str) -> float:
    """The car's fixed costs spread on its group's km a year, in kr per 100 km: 10,000 kr a
    year over 100 km a day, 36,500 km, is 27 kr. More km make each one cheaper."""
    return profile[fixed_key(profile, car)] / year_km(profile, car) * 100


def tied_up(profile: dict, temp: float | None, group: int) -> dict | None:
    """The hours each of a group's cars cannot be used because it is charging or being filled,
    over the km its fuel car goes on one tank at `temp` (Søren, 22 December 2026: not the wait,
    "den mængde tid, ens bil IKKE er tilgænglig fordi den bliver ladet op"). None unless both
    cars are on the page.

    At home the power from the meter runs at the charger's pace, so the loss takes time too. What
    is not charged at home is charged at fast chargers from 10 to 80 %, time after time, at the
    car's own pace there. `fastOnly` is all of it at fast chargers. A plug-in hybrid charges
    its share at home and fills the rest, by the litre at the fuel car's pace. Queues, the way to
    a charger and the time a full car stays plugged in are not in it."""
    slot = "fuel" if group == 1 else "fuel2"
    if not (profile[f"{ELECTRIC[group]}On"] and profile[f"{slot}On"]):
        return None
    fuel_cold = cold(temp, FUEL_COLD)
    tank, fill = profile[f"{slot}Tank"], profile["refuelMin"] / 60
    km = tank * profile[f"{slot}KmL"] / fuel_cold
    car = electric_car(profile, group)
    meter = km / 100 * meter_kwh(profile, temp, car)
    out = {"km": km, "days": km / profile[DAY_KM[group]], "fuel": fill}
    if profile[f"{ELECTRIC[group]}Hybrid"]:
        share = on_power(range_km(profile, temp, car), profile[DAY_KM[group]])
        litres = km * (1 - share) / profile[f"{car}KmL"] * fuel_cold
        home, away, fast_only = meter * share / min(profile["chargerKw"], profile[f"{car}Kw"]), litres / tank * fill, None
    else:
        share = profile["homeShare"] / 100
        battery_kwh = km / 100 * profile[f"{car}Kwh"] * ev_cold(profile, temp, car)
        fast_only = battery_kwh / (FAST_SHARE * profile[f"{car}Battery"]) * profile[f"{car}Fast"] / 60
        home, away = meter * share / profile["chargerKw"], fast_only * (1 - share)
    return {**out, "home": home, "away": away, "ev": home + away, "fastOnly": fast_only}


def tied_up_year(days: list[dict], profile: dict, group: int) -> dict | None:
    """The same hours over a year of the group's km a day, at the temperatures of the log's newest
    365 days; None until it has nearly a year of them."""
    temps = [t for t in (driving_temp(d) for d in days[-365:]) if t is not None]
    if len(temps) < YEAR_NEEDED or tied_up(profile, None, group) is None:
        return None
    ev = fuel = 0.0
    for temp in temps:
        one = tied_up(profile, temp, group)
        ev += one["ev"] / one["days"]
        fuel += one["fuel"] / one["days"]
    return {"ev": ev / len(temps) * 365, "fuel": fuel / len(temps) * 365}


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
    `temp` is the day's temperature from 06:00 to 18:00, which the cold is worked out from.
    A group's electric car is its plug-in hybrid when it has one: power and fuel together."""
    temp = driving_temp(day)
    prices = hour_prices(day.get("spot"), day.get("tariff"), markup_ore)
    pump = {"petrol": _mean(day.get("petrolSum") or 0.0, day.get("petrolN") or 0),
            "diesel": _mean(day.get("dieselSum") or 0.0, day.get("dieselN") or 0)}
    fuel_cold = cold(temp, FUEL_COLD)

    def electric(group: int) -> dict | None:
        if not profile[f"{ELECTRIC[group]}On"]:
            return None
        if profile[f"{ELECTRIC[group]}Hybrid"]:
            return _hybrid(prices, profile, temp, group, pump, fuel_cold)
        return _electric(prices, profile, temp, group)

    first, second = electric(1), electric(2)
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
        # A plug-in hybrid's share of the km on power, and what its power and its fuel cost per
        # 100 km when it charges in the cheapest hours; None for an electric car.
        "evShare": first and first.get("share"), "evPower": first and first.get("power"),
        "evFuel": first and first.get("fuel"),
        "ev2Share": second and second.get("share"), "ev2Power": second and second.get("power"),
        "ev2Fuel": second and second.get("fuel"),
        "fuelCold": fuel_cold - 1,
        "ev": first and per_100("ev", first["cost"]), "evArrival": first and per_100("evArrival", first["costArrival"]),
        "fuel": per_100("fuel", fuel("fuel")) if profile["fuelOn"] else None,
        "ev2": second and per_100("ev2", second["cost"]), "ev2Arrival": second and per_100("ev2Arrival", second["costArrival"]),
        "fuel2": per_100("fuel2", fuel("fuel2")) if profile["fuel2On"] else None,
    }


def kroner(per_100: float | None, profile: dict, car: str, days: float = 1.0) -> float | None:
    """kr for `days` days of driving at the car's group's km a day. `per_100` has the fixed
    costs in already, spread on the same km, so they count once."""
    if per_100 is None:
        return None
    return profile[KM[car]] * days * per_100 / 100


def months(days: list[dict], profile: dict) -> list[dict]:
    """Each month of the log, newest first: the average cost of 100 km, and a whole month
    at each group's km a day, fixed costs included."""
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
    """What the days of the log cost so far in each car, at its group's km a day."""
    out = {}
    for car in CARS:
        known = [kroner(d[car], profile, car) for d in days if d[car] is not None]
        out[car] = sum(known) if known else None
    return out
