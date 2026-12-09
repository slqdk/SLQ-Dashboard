"""Bilregnskab: what 100 km costs in an electric car and a petrol or diesel car, in a
primary and a secondary group driven the same km each, day by day from the day the
section first ran, to follow the development and the difference.

Søren, December 2026: "en log dag for dag fra nu af og frem for at følge med i
udviklingen", with "så mange faktorer i betragtning som vi har adgang til": the pump
prices, the power prices hour by hour with the grid's charges, and the temperature,
"specielt elbiler kører ikke så langt i koldt vejr". The day's raw figures are logged;
each person's own cars turn them into costs (model.py)."""
from __future__ import annotations

from ...core.sections import Section
from . import sources, store
from .routes import router

SECTION = Section(
    id="cars",
    title="Bilregnskab",
    router=router,
    migrations=[(1, "car days, cars and state", store.migrate_1), (2, "each hour's temperature", store.migrate_2)],
    family_default=True,
    overview=store.overview,
    jobs=[(900.0, sources.job)],
    setup=store.setup_status,
    sources=sources.status,
    reset=sources.reset,
)
