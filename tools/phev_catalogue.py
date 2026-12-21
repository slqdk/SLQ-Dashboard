"""Bilregnskab's list of plug-in hybrids, beside Open EV Data's electric cars in the drop-down.

Open EV Data has no plug-in hybrids. Until the EU's figures for the cars registered in Denmark
can be read (PLAN.md, "Plug-in hybrids on the list"), the list is the cars written in below
from their makers' official figures, each with where they were read:

    python tools/phev_catalogue.py

writes `backend/app/sections/cars/phevs.json`.

The model wants a plug-in hybrid's usable battery, its kWh per 100 km on power at the battery,
and its km/l once the battery is used. The maker gives the usable battery and WLTP's electric
range, so the kWh are the one over the other. WLTP's fuel consumption and CO2 for a plug-in
hybrid are weighted by its utility factor (the share of the km WLTP counts on power, from the
range), and the fuel once the battery is used is seldom given. It is the weighted CO2 over the
share not on power, turned into litres with the Commission's factors for WLTP's reference fuels.
That counts no fuel while on power, so it can be a little high for a car whose engine helps then.
"""
from __future__ import annotations

import json
import math
import re
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "backend" / "app" / "sections" / "cars" / "phevs.json"
# WLTP's utility factor, Regulation (EU) 2017/1151, Annex XXI, Sub-Annex 8, Appendix 5, as it
# was for the types approved before Euro 6e-bis: 1 - exp(-sum(C_i (d / d_n)^i)), d the range.
UF_NORMAL = 800.0
UF_C = (26.25, -38.94, -631.05, 5964.83, -25095.0, 60380.2, -87517.0, 75513.8, -35749.0, 7154.94)
# 100 g CO2 per litre of WLTP's reference fuels: the Commission's report on the real-world data,
# COM(2024) 122, Annex B.
EMISSION = {"petrol": 22.78, "diesel": 26.31}

BMW_2019 = "https://press.bmwgroup.com/global/article/attachment/T0299792EN/436732"
BMW_2016 = "https://www.press.bmwgroup.com/asia/article/attachment/T0274617EN/394439"
ADAC_225XE = ("https://www.adac.de/rund-ums-fahrzeug/autokatalog/marken-modelle/bmw/"
              "2er-reihe-active-gran-tourer/f45-f46-facelift/315811/")

# The makers' figures: the usable battery in kWh, WLTP's electric range in km and weighted CO2 in
# g/km, the fuel, and the car's own charger in kW. A car with "like" has the consumption of the
# car it names (the same car with another battery), as its maker gave no WLTP figures for it.
CARS: list[dict] = [
    {"id": "bmw-225xe-active-tourer-2019", "brand": "BMW", "model": "225xe Active Tourer", "years": (2019, 2021),
     "battery": 8.8, "range": 54, "co2": 35, "fuel": "petrol", "kw": 3.7,
     "note": "BMW's tal for 2019–2021 med 10,0 kWh-batteriet (8,8 kWh at bruge): 54 km på el efter WLTP og "
             "35 g CO2/km vægtet; benzinen med tomt batteri er regnet ud fra dem.",
     "sources": [BMW_2019, ADAC_225XE]},
    {"id": "bmw-225xe-active-tourer-2016", "brand": "BMW", "model": "225xe Active Tourer", "years": (2016, 2019),
     "battery": 5.8, "like": "bmw-225xe-active-tourer-2019", "fuel": "petrol", "kw": 3.7,
     "note": "BMW's tal for 2016–2019 med 7,6 kWh-batteriet (5,8 kWh at bruge); forbruget er 2019-udgavens, "
             "samme bil og motor, da BMW kun gav NEDC-tal for denne.",
     "sources": [BMW_2016]},
]
ID = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def utility_factor(reach_km: float) -> float:
    x = min(max(reach_km, 0.0), UF_NORMAL) / UF_NORMAL
    return 1.0 - math.exp(-sum(c * x ** (i + 1) for i, c in enumerate(UF_C)))


def km_per_litre(co2_weighted: float, reach_km: float, fuel: str) -> float:
    """km/l once the battery is used, from WLTP's weighted CO2 and electric range."""
    litres = co2_weighted / (EMISSION[fuel] * (1.0 - utility_factor(reach_km)))
    return 100.0 / litres


def convert(cars: list[dict]) -> dict:
    by_id = {c["id"]: c for c in cars}
    out = []
    for car in cars:
        if not ID.match(car["id"]):
            raise ValueError(f"bad id: {car['id']}")
        figures = by_id[car["like"]] if "like" in car else car
        kwh = figures["battery"] / figures["range"] * 100
        first, last = car["years"]
        out.append({"id": car["id"], "brand": car["brand"], "model": car["model"], "year": last,
                    "years": f"{first}-{last}", "battery": car["battery"], "kwh": round(kwh, 1),
                    "fuel": car["fuel"], "kmL": round(km_per_litre(figures["co2"], figures["range"], car["fuel"]), 1),
                    "kw": car["kw"], "note": car["note"], "sources": car["sources"]})
    out.sort(key=lambda c: (c["brand"].lower(), c["model"].lower(), -c["year"]))
    return {"source": "Producenternes egne tal, skrevet ind i tools/phev_catalogue.py", "cars": out}


def main() -> None:
    catalogue = convert(CARS)
    OUT.write_text(json.dumps(catalogue, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{len(catalogue['cars'])} plug-in hybrids written to {OUT}")


if __name__ == "__main__":
    main()
