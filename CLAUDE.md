# CLAUDE.md — SLQ Dashboard

Søren's private start page: an overview with info from every section, and a page
per section. Desktop first; phones only have to work. Runs as Docker in its own
Proxmox LXC. **Read `docs/PLAN.md` first: decisions, what is built, what is open.**

## Layout
- `backend/app/core/` — FamilyLog's shell (db, migrations, auth, settings, logs)
  plus `jobs` (background threads), `vault` (per-person secrets), `google`
  (read-only OAuth + Calendar), `netwatch` (the server half of the ping indicator).
- `backend/app/sections/<id>/` — one package per section, each exporting `SECTION`
  (see `core/sections.py`). API under `/api/s/<id>/`; access is checked once, in
  the middleware in `main.py`. Registry: `sections/__init__.py`. `sections/dklive/` holds
  one module per live source, each a job that keeps its newest result in memory.
- `frontend/src/` — React + TypeScript + Vite. `overview/` is the front page,
  `map/` the MapLibre map in its right half with one file per layer, `sections/` one component
  per section (`sections/life/` is LogMyLife's timeline, with its placement in `layout.ts`),
  `admin/` users and setup. `sections/Cars.tsx` is Bilregnskab; its cost model is
  `backend/app/sections/cars/model.py`, its list of electric cars `cars/evs.json`, made by
  `tools/ev_catalogue.py` from Open EV Data, its plug-in hybrids `cars/phevs.json`, made by
  `tools/phev_catalogue.py` from makers' figures written into it, and `cars/backfill.py` fetches
  the months before the log began, once (how far is Admin's `carBackMonths`).
- `tools/mock_upstreams.py` — stand-ins for every live source (`APP_LIVE_MOCK`), Jolpica,
  RSS, Google, go2rtc, Yahoo, FamilyLog and the music server.
  `tools/mock_printer.py` — a stand-in Bambu printer, real TLS and MQTT.
  `tools/browser_check.mjs` — a walk through the app in a real browser.
- `sections/music/` drives the music server; `frontend/src/core/listen.ts` is the one audio
  player for "Lyt på denne enhed", outside React so it plays on between pages.

## Rules that must hold
- **Google is read only.** One scope, `calendar.readonly`. Nothing writes to Google.
- **FamilyLog is read only.** `sections/familylog/client.py` only ever uses GET;
  a test parses the file to hold it to that.
- **The map's keys stay on the server.** AISStream, Rejseplanen, TomTom and Windy are
  called from the backend and TomTom's tiles pass through it. A failing source is recorded
  by the kind of error (`source.why`), never its text: httpx puts the address in the text,
  and an address can hold a key. The map shows the last 6 hours, in `client.recent`, and
  a layer that is off is not fetched.
- **The music server has no login, so the dashboard is its gate.** `sections/music/client.py`
  uses a fixed set of paths, and a test parses the file for them. From the browser only these
  reach the server: a speaker id it listed, a track number, a playlist it listed, an
  11-character YouTube id, and search words as a query parameter. Only speakers it allows are
  offered. YouTube goes only through the server's own YouTube feature, when it is switched on
  there. The broadcast passes through the dashboard's login. A picture is passed on only as a
  picture, never SVG.
- **A section can be turned off for everyone** (`sectionsOff`, Admin → Opsætning): it leaves
  the bar, the overview, Admin and the API, and its jobs skip their turns. Nothing is deleted,
  and the grants per person are kept.
- **The Madplan is the family's.** One FamilyLog key reads it for everyone with the section,
  administrators' first; FamilyLog stays read only.
- **Printers are read only.** `sections/printers/watcher.py` publishes one thing,
  `pushall`, and at most every five minutes; a test parses the file to hold it to that.
- **Camera logins stay in memory.** Streams go to go2rtc with PATCH, never PUT, which
  writes them to its config file. go2rtc has no published port, so every picture
  passes the dashboard's login. Pass on an httpx error's type, never its text.
- **LogMyLife remembers.** Nothing from a source is deleted: a row deleted at the
  source gets `deleted_at_source`. Sections add to the log through `store.ingest`,
  which is safe to repeat. One calendar per person feeds it; the rest stay in
  `google_events` for the page. Moving the log to another calendar is the one thing
  that removes rows, and the page asks first.
- **Pictures keep their originals.** A file on an entry lives in `data/logmylife/<user>/`
  untouched; what is shown is a re-encoded copy without EXIF, and the family gets only that
  copy. Those folders are too big for `update.sh`'s backup, so it skips them and the
  export is the way out. From Strava's zip only `activities.csv` and the files its rows
  name are read; the rest is followers and logins.
- **`overview()` never calls an upstream.** It reads the database or a job's cache,
  so the page always answers at once.
- **No secrets to the browser or the log.** Settings secrets go through
  `settings.public()`; per-person tokens through `core/vault.py`. Admin → Log shows the
  log file in the browser, so `logs.clean` masks what looks like a key or a login.
- **Energi Data Service is asked no more than its data changes.** It limits per dataset
  and answers 429. The day-ahead prices come once a day, so `energy.price_job` asks only when
  those in hand run out and keeps them over a restart; a 429's wait is kept. Bilregnskab takes
  its spot prices from there, and asks for the chosen grid tariff once a day and the list of
  tariffs once a week, both kept over a restart. Its months back ask DayAheadPrices (from October
  2025) and Elspotprices (before it) once each for what is still missing, and keep a 429's wait over
  a restart; a 429 for DayAheadPrices to DK live or to the backfill holds both (`energy.block`).
- **Bilregnskab logs raw figures.** A day keeps the prices and the temperature; the costs are
  worked out with each person's own cars when asked for. Nothing in the log is deleted. The months
  before the log began are fetched once into what is missing only, and a shorter choice deletes none, and each day says what came
  that way (`backfilled`, `filled`, `fuel_week`); the page marks it. A fuel price from the bulletin
  is the backfill's own: a newer reading may replace it or take it back. A figure seen as it
  happened is never touched.
- **A plug-in hybrid on the list has its sources.** Its maker's figures are written into
  `tools/phev_catalogue.py` with where they were read, and the page links them; what is worked out
  from them (the km/l once the battery is used) says so. Don't add one from memory.
- **Open EV Data is credited.** Its licence, `cars/EVS_LICENSE.txt`, stays beside `evs.json`, and
  the page that offers the list names it with its address. EV Database's data are not used: its
  terms forbid automated collection.
- **The Weekly Oil Bulletin is credited.** The fuel prices of the months back are the European
  Commission's (© EU, CC BY 4.0), and the page names the bulletin with its address and says they
  are not OK's. The fuel companies' own feeds, as collected by others, are not reused: they are not
  licensed for it.
- **Nordnet rows are a person's own.** Nothing from them reaches a log or an error
  text, only the last four digits of a depot number are kept, and real exports stay
  out of the repo and its tests. Only ISINs go to Yahoo.
- **No ads, images or trackers from news feeds.** Plain text only, paid items dropped.
- Every SLQ DL fact in `seed.json` has a source. Don't add one from memory.
- Migrations only add; never renumber one that has run.

## Conventions
UI text is Danish; identifiers, comments and these docs English. Colour carries
meaning only. Chart colours are checked with the dataviz palette validator, per theme, on
the theme's own surface.

A theme is tokens: `styles.css` has them with the dark theme's values, `themes.css` the
others, and `core/theme.ts` and `THEMES` in `core/auth.py` the list, which a test holds
together. Write a new colour, corner or size as a token, not a value. The map takes its
colours from the `--map-` tokens in `map/theme.ts`, and a live layer's label goes through
`labelPaint`, since its light colour does not read on a light map. Only colours, gradients
and system fonts make a theme: no pictures and no logos.

## Verify a change
```
cd backend && pip install -r requirements-dev.txt && python -m pytest -q
cd frontend && npm ci && npm test && npm run build
# real browser: run the app with the mock upstreams, see tools/browser_check.mjs
```
