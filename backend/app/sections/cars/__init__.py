"""Bilregnskab: what 100 km costs in an electric car and a petrol or diesel car, in a
primary and a secondary group driven the same km each, day by day from the day the
section first ran, to follow the development and the difference.

Søren, December 2026: "en log dag for dag fra nu af og frem for at følge med i
udviklingen", with "så mange faktorer i betragtning som vi har adgang til": the pump
prices, the power prices hour by hour with the grid's charges, and the temperature,
"specielt elbiler kører ikke så langt i koldt vejr". The day's raw figures are logged;
each person's own cars turn them into costs (model.py). The half year before the log
began is fetched once, afterwards (backfill.py): "Kan vi på nogen måde skaffe de data fra
tidligere måneder?"."""
from __future__ import annotations

from ...core.sections import Section
from . import backfill, sources, store
from .routes import router

SECTION = Section(
    id="cars",
    title="Bilregnskab",
    router=router,
    migrations=[(1, "car days, cars and state", store.migrate_1), (2, "each hour's temperature", store.migrate_2),
                (3, "what was fetched afterwards", store.migrate_3)],
    family_default=True,
    overview=store.overview,
    # The backfill in a thread of its own: its 4.5 MB never holds up the day's prices.
    jobs=[(900.0, sources.job), (900.0, backfill.job)],
    setup=store.setup_status,
    sources=lambda: sources.status() + backfill.status(),
    reset=sources.reset,
)
