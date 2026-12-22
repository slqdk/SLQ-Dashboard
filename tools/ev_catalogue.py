"""Bilregnskab's list of electric cars, from Open EV Data.

Open EV Data (https://github.com/KilowattApp/open-ev-data) is MIT-licensed with an
attribution requirement. Its `data/ev-data.json` has each car's usable battery and its
average consumption from real driving. This keeps the cars (not motorbikes or microcars)
with both, as a small file the dashboard serves for the page's drop-down, and the minutes
from 10 to 80 % at a fast charger where the car has a charging curve of its own:

    python tools/ev_catalogue.py path/to/open-ev-data/data/ev-data.json

and writes `backend/app/sections/cars/evs.json`. The licence it came with is beside it,
in `EVS_LICENSE.txt`, as the licence asks of every copy.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "backend" / "app" / "sections" / "cars" / "evs.json"
KWH = (8.0, 40.0)           # kWh/100 km: anything else is a mistake in the data
BATTERY = (10.0, 200.0)     # usable kWh
BODY = ("hatchback", "sedan", "suv", "estate", "coupe", "van")
BATTERY_NAME = re.compile(r"^\d+(?:[.,]|\s*kwh?-?)(?:\s|$)", re.I)    # "44. 9kwh", "150kw-", "54kwh"


FAST = (10, 80)             # % of the battery: how fast charging is measured


def fast_minutes(car: dict) -> int | None:
    """Minutes from 10 to 80 % at a fast charger that gives all the car can take, from its
    charging curve. None when the curve is not the car's own: about half are Open EV Data's
    template (`is_default_charging_curve`), or a stand-in whose peak is the battery's kWh as kW
    (a 2019 Model 3 at 73.5 kW), and either can be far off: 7 minutes for a smart that cannot
    fast charge at all."""
    dc = car.get("dc_charger") or {}
    battery = car["usable_battery_size"]
    curve = sorted(dc.get("charging_curve") or [], key=lambda point: point["percentage"])
    if len(curve) < 2 or dc.get("is_default_charging_curve") or any(point["power"] <= 0 for point in curve):
        return None
    if abs(max(point["power"] for point in curve) - battery) <= 0.02 * battery:
        return None

    def power(at: float) -> float:
        if at <= curve[0]["percentage"]:
            return curve[0]["power"]
        for a, b in zip(curve, curve[1:]):
            if at <= b["percentage"]:
                width = b["percentage"] - a["percentage"]
                return b["power"] if not width else a["power"] + (b["power"] - a["power"]) * (at - a["percentage"]) / width
        return curve[-1]["power"]

    return round(sum(battery / 100 / power(at + 0.5) * 60 for at in range(*FAST)))


def squashed(name: str) -> str:
    return "".join(ch for ch in name.lower() if ch.isalnum())


def lost_name(car: dict, brand: list[dict]) -> bool:
    """Some rows lost the model's name and kept only the trim: "pro performance", "85x",
    "coupe 60", "54kwh", "sportbacketron 35". The name is plainly not one, or the same car
    is there in full beside it: same brand, a name ending in the trim, and the same year
    and battery. Only the broken rows are all in small letters, so such a trim goes when
    any row of the brand with capitals ends in it: as a word, or, for four letters or more,
    letters and digits compared, spaces and dashes not."""
    model = car["model"].lower()
    if BATTERY_NAME.match(model) or model.split()[0] in BODY:
        return True
    if any(other is not car and other["year"] == car["year"] and other["battery"] == car["battery"]
           and other["model"].lower().endswith(" " + model) for other in brand):
        return True
    if car["model"] != model:
        return False
    trim = squashed(model)
    return any(other["model"] != other["model"].lower() and (
        other["model"].lower().endswith(" " + model)
        or len(trim) >= 4 and len(squashed(other["model"])) > len(trim) and squashed(other["model"]).endswith(trim))
        for other in brand)


def convert(data: dict) -> dict:
    cars = []
    for car in data.get("data") or []:
        if car.get("vehicle_type") != "car":
            continue
        kwh = (car.get("energy_consumption") or {}).get("average_consumption")
        battery = car.get("usable_battery_size")
        if not isinstance(kwh, (int, float)) or not isinstance(battery, (int, float)):
            continue
        if not (KWH[0] <= kwh <= KWH[1] and BATTERY[0] <= battery <= BATTERY[1]):
            continue
        model = " ".join(str(part).strip() for part in (car.get("model"), car.get("variant")) if part and str(part).strip()
                         and str(part).strip().lower() not in BODY)
        if not model:                       # a body style where the model should be: not to be told apart
            continue
        cars.append({"id": car["id"], "brand": " ".join(str(car.get("brand") or "").split()), "model": " ".join(model.split()),
                     "year": car.get("release_year"), "battery": float(battery), "kwh": float(kwh),
                     "fast": fast_minutes(car)})
    by_brand: dict[str, list[dict]] = {}
    for car in cars:
        by_brand.setdefault(car["brand"], []).append(car)
    seen: set[tuple] = set()
    kept = []
    for car in cars:
        same = (car["brand"], car["model"].lower(), car["year"], car["battery"])
        if same in seen or lost_name(car, by_brand[car["brand"]]):
            continue
        seen.add(same)
        kept.append(car)
    cars = sorted(kept, key=lambda c: (c["brand"].lower(), c["model"].lower(), -(c["year"] or 0)))
    meta = data.get("meta") or {}
    return {"source": "Open EV Data (https://github.com/KilowattApp/open-ev-data)", "licence": "MIT with attribution",
            "updatedAt": meta.get("updated_at"), "cars": cars}


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    catalogue = convert(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))
    OUT.write_text(json.dumps(catalogue, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"{len(catalogue['cars'])} cars, data from {catalogue['updatedAt']}, written to {OUT}")


if __name__ == "__main__":
    main()
