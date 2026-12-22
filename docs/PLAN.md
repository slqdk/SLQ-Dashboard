# SLQ Dashboard: plan and status

Last updated 2026-12-22. Read this before changing anything.

## Decided by Søren (2026-11-06, 2026-12-06)

| Topic | Decision |
|---|---|
| Shape | An overview page with info from all sections, then a page per section |
| Overview, from 2026-12-06 | "Kortet med dklive skal fylde hele den ene side (50%)": the map has the right half at full height, to drag, zoom and click. The rest is in the left half, "sektioneret": date, clock and Dagsbåndet on top, then the sections in two columns, which scroll. The music bar at the bottom of the left half. No Kalender or DK live blocks: the band carries the calendar, the map carries DK live. (From 2026-11-06 to 0.9.0 the map was the background with everything on top of it) |
| SLQ DL and LogMyLife | "Fjern David Letterman og LogMyLife for nu": turned off in Admin → Opsætning → Sektioner, not deleted. They come back with a tick |
| Musik | Control of his music server (Y2KMusicServer, "radio knak"): choose a playlist to hear now, and it fades over to it. A popup from a bar at the bottom. Cast speakers chosen from the dashboard, and "Lyt på denne enhed" as a switch among them |
| Musik, 2026-12-07 | On the wall screen: bigger buttons, "det er for nemt at trykke forkert". In the popup the search at the top and the speakers at the bottom, with bigger buttons. The chosen playlist's songs to scroll through, only when a playlist is chosen by hand. Search all songs, and YouTube Music when the library does not have it, to download or play at once. Then "det i de røde felter fylder alt for meget": what plays is one row, and the queue a line per song, three of them. No "Søg efter højttalere": that is the music server's admin. Luk at the top, and the popup closes itself after an hour nobody touched it. The popup never scrolls; its lists do, by finger or wheel (on a phone it scrolls, as there is no room). Every song in a list has its cover |
| Madplan | FamilyLog's dinner plan for the next 7 days, on one of the pages: it is on the FamilyLog page and on the overview |
| FamilyLog on the overview | Only the Madplan. The month's spending went on 2026-12-07 ("Fjern den her fra oversigten") and is on the FamilyLog page |
| Overview, 2026-12-07 | The temperature beside the date and a size larger; the next appointment out of the sentence under it; Nyheder off the overview (its page stays); the Madplan larger. F1, printers, power and links moved under the Madplan, so the cameras have the second column |
| The map | "Modificeret til den her app": built into the dashboard, not dk-live in a frame, with the API keys entered again in Admin. Only things from the last 6 hours, with a toggle for each layer under Admin → Opsætning → DK live og kortet. Only Denmark and Germany down to Hamburg: no further out and no dragging across Europe |
| Aktier | A weekly graph of what he holds |
| Bilregnskab, 2026-12-07 | "Elbil vs benzin vs diesel driftsomkostninger" in its own menu, "taget så mange faktorer i betragtning som vi har adgang til", as "en log dag for dag fra nu af og frem for at følge med i udviklingen". The temperature because "specielt elbiler kører ikke så langt i koldt vejr" |
| Bilregnskab, 2026-12-08 | "2 el forskellige biler på grafen", chosen from a database as a drop-down, "så man har et valg imellem selv og indtaste data, og vælge dem fra dropdown". He pointed to EV Database's consumption cheatsheet; its terms forbid automated collection and private applications, so the list is Open EV Data's (MIT with attribution) |
| Bilregnskab, 2026-12-08 evening | "Kørsel (km) pr bil er individuel", and "hvis jeg ændre bilernes data eller km pr år så skal beregningerne følge med". Asked whether the fixed costs count in the consumption, "pr dag": they do from 0.13.0, spread on each car's own km |
| Bilregnskab, 2026-12-08 late | Two groups replace the four cars: "En Primær bil, og en sekundær bil. begge kategorier har EN elbil, og EN brændstof bil", the fuel chosen in each, primary on the left and secondary on the right. "Primær el og brændstoff bil har samme km om året... samme med sekundær": "Pointen er at sammenligne hvad forskellen er". He writes the cars in again himself |
| Bilregnskab, 2026-12-08, 22:24 | A "Med på siden" switch "ved hver bil", and the cars in a popup, "så den ikke kommer til at ligge langt nede når der kommer mere data" |
| Bilregnskab, 2026-12-09 | Søren sent iNPUT's article on Recurrent's winter study ("Så mange kilometer koster vinterkulden din elbil", 7 December 2026); the electric cars' cold follows it from 0.15.1 |
| Bilregnskab, 2026-12-09, 15:00 | The temperature for the cold is the mean from 6 to 18, not over the whole day and night: "Er det et gennemsnit af temperatur imellem 6 og 18?" ... "Yes. Gør det". And "Kan vi på nogen måde skaffe de data fra tidligere måneder? Et halvt år tilbage", the temperature and the prices: fetched once from 0.16.0, the days marked, the fuel from the EU's Weekly Oil Bulletin as OK keeps no history |
| Bilregnskab, 2026-12-09, 15:50 | On 0.16.0's first run the electric cars had no price for the half year ("Betyder det ikke at det ikke kunne hentes?"), and "så skal man kunne gå baglæns pr måned i grafen (perioden)": the chart a month at a time from 0.16.1 |
| Bilregnskab, 2026-12-09, 16:18 | "Kan du udvide til at data hente længere tilbage?": how far is Admin's choice from 0.17.0, "Hent bagud" (half a year to five years), two years at first |
| Bilregnskab, 2026-12-09, 16:41 | After 0.17.0 the months it added had temperature and fuel but no electric car ("Det virker til at noget mangler"): their spot prices waited, most likely on a 429 for DayAheadPrices, asked several times that day, and Elspotprices waited with it. From 0.17.1 each dataset fetches and waits on its own |
| Bilregnskab, 2026-12-21, 06:01 | "Har vi glemt at tænke over ladetabet, når man overfører energi?": it was in, 10 % for both electric cars on top of the battery's kWh. From 0.18.0 each car has its own, counted as ADAC counts it, a share of the power from the grid. And "en plugin hybrid ind som elbil", charged with "elprisen til hjemmeopladning i de billigste timer efter kl 17 og inden kl 06 næste morgen" |
| Bilregnskab, 2026-12-21, 06:18 | "justere længden en primær bil kører om dagen, og det samme ved sekundær bilen. Sekundær bilen skal standard stå til 50km. primær bil til 100 km". Asked whether it replaces km a year or comes beside it, he chose to replace it: the year is 365 such days, and saved km a year became km a day |
| Bilregnskab, 2026-12-21, 06:57 | "Jeg vil have en dropdown ligesom med elbilerne... Det skal være den samme dropdown som elbilerne... så der ikke er et flueben til hybrid, men hybriderne er en del af den samme dropdown.. så skal programmet selv finde ud af at det er en plugin hybrid". From 0.18.1 the drop-down decides the kind, and the tick box is gone. Open EV Data has no plug-in hybrids, so the list's are to come from the EU's figures for the cars registered in Denmark, which could not be fetched that morning (see Open) |
| Bilregnskab, 2026-12-21, 07:34 | "Det er en BMW 225xe Jeg bl.a ønsker at teste som hybrid": the list's plug-in hybrids begin with it, written in from BMW's own figures (0.18.2), before the EU's figures can be read |
| Bilregnskab, 2026-12-22, 07:33 and 07:40 | How long charging takes against filling a fossil car, "benchmarken skal så være når fosilbilens tank er brugt op". Not the wait: "Det er den mængde tid, ens bil IKKE er tilgænglig fordi den bliver ladet op". So the hours at home count too, from 0.19.0 |
| Target | Desktop PCs. Phones only have to work |
| Platform | A new system of its own, in its own Proxmox container |
| FamilyLog | The new system reads FamilyLog through an API. It can search, never post |
| F1 | Only the calendar of coming practice, qualifying and race. Nothing live |
| DK live | Live on the overview: power prices in the band, the rest on the map |
| LogMyLife | Was never really built, so it is developed here |
| LogMyLife remembers | One calendar, entries from other sections, own entries. Changed on 2026-11-06: at first all calendars, now only the main one, which is Google's primary until the person picks another |
| LogMyLife ↔ Google | Google to the log only. Nothing is written to Google |
| LogMyLife, who | Each person has their own and their own Google connection, and can share entries |
| Admin | Family user control, and all setup of APIs is done there |
| News | A source or two on the overview, no ads |
| SLQ DL | A history database of US late night (Letterman, Kimmel, Colbert, Carson, Conan): what happened on this date, not only guests but the whole news story from the 90s |
| Ping | An indicator from where he is logged on, and one from the server |
| Clock | The date and time are on the dashboard |
| SLQ DL, new | The newest monologues from the shows on air |
| Strava | Into LogMyLife, "maybe import": the export is built, the API is not |
| Printere | Info from his Bambu Lab printers |
| Kameraer | Feed from his TP-Link Tapo C200 cameras |
| Printer and camera details | Set in Admin, never in chat or in the repo |

The September design doc "Google Calendar Export" (LogMyLife → Google, one-way out,
with review) is superseded by "Google to the log only". Its safety notes that still
apply are in: no secrets in the clear, one day off on Google's all-day end date
(unit tested), `invalid_grant` asks to reconnect.

## Built (0.2.0)

Stack: FastAPI + SQLite + React/Vite, FamilyLog's shell (auth, migrations, settings,
section registry, `update.sh`), same as SLQ Hub and FamilyLog.

| Section | State |
|---|---|
| Overview | Works. Two halves since 0.9.0: the map on the right; on the left date, clock, a sentence built from the data and Dagsbåndet, then the sections in two columns that scroll, and the music bar at the foot |
| Ping indicator | Works. Browser → server round trip, page load; server → Cloudflare, Google, FamilyLog by TCP connect; load average |
| Admin | Works. Users, roles, sections per user, passwords, sign out, setup of everything, lists of printers and cameras |
| Kalender | Works, run against real Google. Every ticked calendar in Google's colours, the main one also goes to LogMyLife |
| DK live | Works. Every source lives here now, and those without a key ran against the real thing and matched dk-live's own counts. Prices, weather, traffic, 112 and police need no setup |
| Nyheder | Works, run against real DR and TV 2 feeds |
| LogMyLife | Timeline, own entries, sharing, on this day, Google and FamilyLog ingest, Strava export import. No photos yet |
| Formel 1 | Works, run against real Jolpica |
| SLQ DL | Works. 95 facts, each with a source; admin can add and edit. Newest monologues from YouTube |
| Links | Works. Folder tree per person, pinned links on the overview, drag to move |
| FamilyLog | Works, run against a real FamilyLog on its `read-keys` branch. Month's spending, search, Dagbog and FamilyMap into LogMyLife. The Madplan's next 7 days (0.9.0) need FamilyLog 0.7.1, and ran against tests and a stand-in only |
| Musik | Built (0.9.0) against Y2KMusicServer 1.2.1's own code, run against a stand-in: what plays, play, pause with a fade, next, volume, a playlist now, cast speakers, and the sound in the browser |
| Printere | Built. One MQTT connection per printer, read only. Run against `tools/mock_printer.py`, never a real printer |
| Kameraer | Built. Pictures every 5 seconds, live video in H.264 through the login, go2rtc behind it. Run in Chrome against real go2rtc and an RTSP test source, never a real C200 |
| Bilregnskab | Built (0.11.0): a row a day from the first day, the costs worked out with each person's cars. Two electric cars since 0.12.0, picked from Open EV Data's list or typed in. Fixed costs in the price per 100 km since 0.13.0. Since 0.14.0 two groups, primary and secondary, each an electric car against a petrol or diesel car at one km a year, and what the electric car saves. Since 0.16.0 the months before the log began are fetched once, two years by default since 0.17.0 (Admin: half a year to five). Since 0.18.0 km a day in place of km a year (100 and 50 at first), a charging loss per car as ADAC counts it, and a plug-in hybrid can take a group's electric car's place. Run against stand-ins; the sources' answers were read from the real services when it was built |
| Aktier | Works from Nordnet's CSV export, run on a real one: holdings, average cost, dividends and results per year, and the week as one line for all holdings with a sparkline for each. Prices from Yahoo, run on the real holdings: 10 of 11 found |

### How Printere and Kameraer work
- **Printere:** TLS on 8883, user `bblp`, the LAN access code as password. Models
  report only what changed, so reports are merged. `pushall` is sent after connecting,
  at most every 5 minutes, and is the only thing ever published. A test holds it to that.
- **Kameraer:** go2rtc 1.9.15 is a second compose service with no published port and
  RTSP and WebRTC off. Streams go in with `PATCH`, not `PUT`: `PUT` also writes the login
  to go2rtc's config file in plain text. The job sends them again if go2rtc restarts.
  go2rtc masks logins in its own log and API. Family accounts do not get the section
  unless the admin ticks it.
- A live view ends when the page closes it, or after 30 minutes, because a login is
  checked once, when the stream starts. A video removed from the page goes on
  downloading unless told to stop, so the page tells it to.

## LogMyLife as a timeline (0.7.0)
The log is a horizontal line now: past to the left, today at the right, from the whole log
down to a week. `GET /timeline` sends every entry as a short list, so thousands of them stay
small, and `sections/life/layout.ts` works out where they go: lanes above and below the
axis, pictures first, then own entries, then the rest, and what has no room is counted in
the bars on the axis. Only what is in view is drawn. The old list is still there as Liste.

Søren said "just like the original app", which I have not seen: `slqdk/LogMyLife` could not
be reached from here. This one is my own reading until there is a screenshot or a repo.

Entries take pictures, film and other files (`files.py`), up to 1 GB each. Originals are kept
as they came, and the page shows a copy of 1800 px and a thumbnail of 480 px without EXIF.
`GET /export` gives a zip with everything (a page to read offline, JSON, CSV, a calendar
file and the originals), or the JSON, CSV or calendar file alone, by period and search.

Strava's zip goes in whole. Its columns and dates follow the account's language, and a real
export turned out to be Danish, which the first version refused; English and Danish work
now. Dates are UTC: a real export's tracks start on the second their rows say. The second
Distance column is the one to read, always metres. Every filled column stays in `raw`.

## Themes (0.8.0)
Søren is not fond of the dark look and named what he likes: Windows 7, XP and 2000, dark mode
and Visual Studio 2017. So there are seven themes, chosen in the top bar: Mørk, the three
Windows looks and VS 2017's Blue, Dark and Light. A person's choice is stored on the account
(`users.theme`, migration 2), and the browser remembers it for the login page.

A theme is a set of tokens on `:root[data-theme]`, with a few rules for what makes it look
like itself: title bars on panels, bevels, the menu bar, Windows 2000's desktop blue as the
sea. Only colours, gradients and system fonts, so Segoe UI and Tahoma come from his own
Windows, and here they fell back to another face: sizes and the top bar's width were
checked with that one. `--fit` scales what was set in the narrow Sofia face.

The map has all its colours from tokens, so it is light in the light themes. `map/theme.ts`
sets every layer of the style, since a light map shows any dark one left over, and a live
layer's label turns to plain ink there. Choosing a theme builds the map anew. Markers keep
their colours and their dark outline, which reads on both.

## The log, and why the prices went away (0.8.1)
Admin → Log shows every source with its status and when it last worked, and the end of the
log file, newest first, with search. It reads what is already there, so it asks no one.
`logs.clean` masks keys and logins going into the file and again coming out of it.

The power prices were gone after the update to 0.8.0 while the source answered fine from
here. What fits: the job asked DayAheadPrices every two minutes, a dataset that changes
once a day, dk-live asked the same from the same address, and Energi Data Service has
limits per dataset since 2026, answering 429 and possibly going on doing so while one keeps
asking. Prices in memory hid the failures until a restart emptied it. This is the likely
cause, not a seen one: the log will show the answer, and if it is 403 the address is
blocked and only asking them helps. Either way the job now asks only when the prices run
out, keeps them over a restart, and leaves the snapshot alone while no layer shows it.

## Musik, the Madplan and the section switch (0.9.0)
**Musik.** Y2KMusicServer has no login: anyone on the LAN may drive it. So the dashboard is
the gate, and `sections/music/client.py` passes on a fixed set of actions by fixed paths, the
ones its own phone page and cast panel use; a test parses the file for them. Nothing from the
browser goes into an address but a speaker id the server itself listed, and only speakers
the music server allows are offered: that list is the music server's own, under Cast in its
admin. The page asks `/api/s/music/state` every 4 seconds and gets what the dashboard heard
within 2.5 seconds, so many pages cost the server one question. The overview reads the
job's copy, as always.

Choosing a playlist posts the selection; the server waits 5 seconds for more changes, sweeps
the queue, refills it and crossfades into the first new song, or starts the music if it was
quiet. A fading pause holds the music at silence, so it is lifted first, or the new song
would start silent. "Tilbage til planen" sends an empty selection: the server's timeslots
decide again. The volume is the server's trim, 10 to 100 % of its master, on every speaker
at once.

"Lyt på denne enhed" plays the server's `/stream?format=mp3` through the dashboard, behind its
login: the page is https and the server plain http, and a phone outside the house cannot
reach the server anyway. `X-Accel-Buffering: no` keeps Nginx Proxy Manager from holding the
sound in its buffers. One player for the whole app (`core/listen.ts`), so it plays on while
the person moves between pages, and "Lytter her" in the top bar turns it off from anywhere.
It tries again three times when the stream breaks. Pausing a live stream would go on
downloading it, so turning it off empties the source.

Søren's server is the Linux version, `y2k-music-streamer` on git.slq.dk. Its MP3 comes from
the system's libmp3lame, and without it `/stream?format=mp3` answers 503 at once. The
dashboard asks for MP3 and takes `/stream`, the WAV the speakers get (about 1.4 Mbit/s),
when MP3 is refused or brings no sound within 3 seconds, saying so once in the log. The
server writes its headers with its first bytes, and the WAV's 44-byte header before the
sound, so a broadcast that stands still gives MP3 no answer at all and WAV its header alone:
the dashboard says that plainly. Otherwise it sends silence every 20 ms, even when nothing
plays, so 10 seconds without a byte means the broadcast has stopped.

That is what happened on 2026-12-07 (0.10.5 to 0.10.7). The server's distribute loop counts
microseconds as `ElapsedTicks * 1_000_000 / Stopwatch.Frequency`, and on Linux the Stopwatch
counts nanoseconds, so the product overflows a long 2 h 33 min 43 s after the server starts.
The loop then sleeps for 5.1 hours and spins after that: no sound for anyone, the speakers
included, until a restart. The fix belongs in the music server. Before it was found, the
dashboard took the silence for missing MP3 (0.10.5, 0.10.6); the stand-in now does both: a
503 for MP3, and a broadcast that stands still.

When a browser still hears nothing, it asks `/stream/check`, which tries the broadcast
itself: if the bytes reach the dashboard, what stands between the dashboard and the browser
holds them back, and the page says that. A broadcast lost three times over is explained the
same way, and the music bar shows the reason when the popup is closed.

**Songs and YouTube (0.10.0).** The search is the server's own `/api/search`: every word must
match title, artist or album, and when none does the server loosens the words and says which
it used, which the page shows. A playlist chosen by hand shows its songs in its own order
(`/api/search?playlist=`), to scroll through; the schedule's playlists change with the hour,
so they do not. "Spil nu" does what the server's own admin calls Play now: cue the song on
deck B and crossfade while the music plays, or load it and start when it is quiet, a fading
pause lifted first. "Som næste" puts it in the queue before the schedule's next song.

Every song in a list shows its cover. A cover in a file's tags can be a few MB, so the
dashboard asks the server for it once, makes it as small as the page shows it (96, 128 or
256 px) and keeps it in memory for a day, a song without a cover too: a list of fifty songs
costs the server fifty questions a day, and the wall screen a few kB a song.

YouTube Music is the server's own feature (yt-dlp on the server, switched on in its Settings
under Integrations); the dashboard only passes the words on and the chosen video id back.
The page asks YouTube by itself when the library has nothing for the words, and behind a
button otherwise, since a YouTube search takes seconds. "Spil nu" fetches the song into the
server's cache, which its own caps keep in bounds, and plays it: that can take minutes, so it
runs in a thread and the page follows it. "Download" puts it in the server's download queue,
into its YouTube folder for good. The page follows only the songs asked for through the
dashboard, and never sees where the server keeps its files. One fetch at a time, as on the
server's own page.

The deployed server is the Linux version on git.slq.dk, in a container on Proxmox; the code
on GitHub is the Windows service. The dashboard was built against v1.2.1 there, and Admin
says what the real one answers.

**The Madplan.** FamilyLog 0.7.1 lets a read key read `/api/madplan/week`, the week around a
date, Monday to Sunday, and nothing else of the Madplan (its branch `madplan-read`, with
tests that a key can change nothing there). The dinner plan is the family's, so one key
reads it for everyone with the FamilyLog section: administrators' keys first, the next if
one is refused, and the days already here stay while FamilyLog cannot be reached. Seven
days can run into next week, so up to two weeks are read, every 10 minutes and when a key
is set.

**The section switch.** `sectionsOff` in the settings: a section turned off is gone for
everyone, administrators too, from the bar, the overview, Admin and the API, and its jobs
skip their turns. Nothing is deleted, and who was given it is kept for when it comes back.
Kalender and FamilyLog still write to LogMyLife while it is off, so it has everything when
it is turned on. A new install starts with SLQ DL and LogMyLife off.

## Bilregnskab (0.11.0, two groups since 0.14.0, half a year back since 0.16.0, km a day and plug-in hybrids since 0.18.0)
What 100 km costs in an electric car and a fuel car, for a primary and a secondary car, day by
day from the day the section first ran, and the half year before it fetched afterwards. A row a day (`car_days`) keeps the raw figures: the pump
prices seen through the day, the mean temperature at home, and the 24 hours' spot prices and
charges. The costs are worked out when asked for, with the asker's own cars (`model.py`), so a
corrected car corrects the whole log. Each person has their own cars.

- **Groups (0.14.0).** The primary and the secondary group (`kmDay`, `ev*`, `hybrid*`, `fuel*`;
  `kmDay2`, `ev2*`, `hybrid2*`, `fuel2*`; `km` and `km2`, a year's, until 0.18) each have an
  electric car or a plug-in hybrid and a fuel car, running on petrol or diesel as chosen
  (`fuelType`), driven the same km a day: so the difference is the cars' own, and the page shows
  it as what the electric car saves (the fuel car's price less the electric car's; less than
  nothing when the electric car costs more), today, on average since the log began and as kr a
  year, so far, and per month. Each car is on the page or not (`evOn`, `fuelOn`, `ev2On`,
  `fuel2On`, since 0.15.0; in 0.14 the secondary group as one, `secondOn`, which a saved profile
  still gives to both its cars): a group with neither car on leaves the page, one with a single car
  shows it alone, and the difference is there when both are. On the page the
  primary is on the left and the secondary on the right all the way down, one under the other on a
  phone ("så det passer med venstre / højre"): each has its tiles, its chart on an axis both
  share, and its own table of what the driving cost and of the days, with a line between the
  columns and the figures centred. Both groups' electric
  cars share the charger at home. Until they are changed, typical cars: 17 and 15 kWh per 100 km
  (the first with a heat pump), petrol at 18 and diesel at 22 km/l in mild weather, 100 and 50 km
  a day (15,000 and 10,000 km a year until 0.18). Petrol and diesel are given in km/l, as Danes give them (Søren: "Lav
  indstilling om til km/L"). The cars of 0.11 to 0.13 were two electric cars, a petrol and a
  diesel car each on its own: of a saved profile the electric cars are kept, as their keys did not
  change, and the rest starts as the typical cars, as Søren writes his in again; a page still
  open from before is asked to reload.

- **The list of electric cars.** `evs.json`, made by `tools/ev_catalogue.py` from Open EV Data
  (github.com/KilowattApp/open-ev-data, data of 2025-04-12): the cars with a usable battery and an
  average consumption from real driving, about 830 of them. EV Database, which Søren pointed to, was
  not used: its data are for registered companies and its terms forbid automated collection. Open EV
  Data is MIT with an attribution requirement: its licence is beside the file (`EVS_LICENSE.txt`) and
  the page names it with a link. Some of its rows lost the model's name and kept only the trim
  ("85x", "coupe 60", "54kwh"), beside the same car in full; the converter leaves those out. The
  form picks brand, then model, which fills in the name, consumption and battery; a figure typed
  over it lets go of the model, and the figures are always the person's to correct. The list's
  consumption is an average over the year, so it can sit a little above the mild weather's, and the
  page says so. The form leaves the arrows' steps to the arrows: 72.5 kWh is fine, and the server
  says in words what is not.
- **Names (0.12.1).** Søren asked for "at navngive benzin og diesel bilerne", which 0.12.0 had
  under Dine biler. Two things stood in the way: the page asks for the log every five minutes and
  whenever the tab comes back, and every answer reset the form, so a name typed and not yet saved
  was lost on looking something up in another tab; and the form sits under the log, which grows a
  row a day. Now the form takes the saved cars only when they changed, and the name fields say
  "fx mærke og model". Since 0.15.0 the cars are in a popup, "Ret bilerne" at the top of the page,
  so they are one click away however long the log grows: saving closes it and the page says it
  saved, a refusal keeps it open with the reason, a car switched off folds its figures away (they
  are kept), and its buttons stay in view while it scrolls.
- **Km and fixed costs (0.13.0).** A car's fixed costs, kr a year, are spread on its group's km
  (since 0.18.0 a year of its km a day) and are in its price per 100 km every day: 10,000 kr over
  15,000 km is 67 kr per 100 km, so
  more km make each one cheaper, and a change of km or fixed costs moves the whole log. Until 0.12
  the price per 100 km was the power or fuel alone, and the fixed costs counted only in what the
  driving cost, which is why the chart did not move when they changed. What the driving cost
  counts the fixed costs once: per 100 km at the car's km a year, they come to the same kr a day.
  Each electric car charges for its own km, so one driven more takes more hours and pays more of
  the dearer ones. The tiles show the power or fuel and the fixed costs side by side; "Ingen
  faste udgifter skrevet ind" says when a car has none, as a comparison without them is uneven.
  (In 0.13 each of four cars had its own km; the groups made it one km per group.)

- **Pump prices.** Since 1 January 2026 the fuel companies must publish their pump prices
  online as they change (the price-marking order; KFST's guidance recommends a JSON API).
  OK's is open without a key, `mobility-prices.ok.dk/api/v1/fuel-prices`, and its price is
  the same at all its stations: the median is taken once an hour and averaged over the day.
  Other companies' APIs can come in when it is known which of them need no key.
- **Power.** The spot prices are DK live's, so Energi Data Service is not asked again. The
  charges come from its DatahubPricelist: the household tariff chosen in Admin (the list
  is every grid company's "Nettarif C" valid now, fetched once a week), Energinet's
  transmission and system tariffs and the tax on power, 0.8 øre/kWh in 2026–27. The chosen
  tariff's rows are asked for once a day and kept over a restart. The power company's own
  addition is a number in Admin. All with 25 % VAT. Two ways to charge, side by side: in
  the cheapest hours the car is at home (17–07; a plug-in hybrid 17–06), and at once on coming home at 17, when
  Tarifmodel 3.0's peak tariff is on: a dashed line per electric car, shown when
  asked for (the choice is the browser's). Both electric cars share the charger at home, and each
  pays for its own kWh. Fixed fees per month do not depend on the kWh and are left out.
- **Cold.** An electric car goes shorter in winter. Since 0.15.1 the share of the range it
  keeps follows Recurrent's study of more than 59,000 electric cars of 39 models, as iNPUT
  reported it (7 December 2026): 78 % at 0 °C and 69 % at −7 °C on average. With a heat pump 7
  and 6 points more, as the same Tesla Model S kept with one (Recurrent: up to about 8). Straight
  lines between the points, from all of it at 15 °C, and on below −7 °C as from 0 °C to −7 °C,
  down to −15 °C (`model.RANGE_KEPT`); the car uses as much more per km as the range it lost.
  It is an average: at 0 °C a Model S with a heat pump kept 90 % and the original Toyota bZ4X
  70 %. Until 0.15.0 the model added 25 % at −5 °C (15 % with a heat pump), on FDM's 20–30 %,
  which kept 84 % at 0 °C against the study's 78. Petrol and diesel use 6 % more at −5 °C, an
  estimate. The page says where the figures come from, and each electric car's tile says what
  the cold adds today.
- **Charging loss (0.18.0).** Søren asked whether the loss on the way from the meter to the battery
  had been forgotten. It had not: 10 %, one for both electric cars, put on top of the battery's kWh
  (x 1.10). ADAC counts it as the share of the power taken from the grid that is not there to drive
  on ("jede Energie, die dem Stromnetz entnommen wird, aber nicht zum Fahren zur Verfügung steht";
  6 August 2026: 5.1–7.0 % at an 11 kW charger, 8.0–12.8 % at 4.1 kW, 12.7–24.2 % at a household
  socket, the battery at 20–30 °C to begin with; heating a cold battery took 2–8 % more in its DC
  test). So the meter's kWh are now the battery's divided by what is left: 10 % is x 1.111, and an
  electric car costs about 1 % more than in 0.17. It depends on the car and how fast it charges, so
  each car has its own (`evLoss`, `ev2Loss`, `hybridLoss`, `hybrid2Loss`; a saved `chargeLoss` goes
  to both electric cars): 10 % for an electric car and 14 % for a plug-in hybrid at first, above
  ADAC's warm-battery figures for 11 and 4.1 kW. The consumption is the battery's, as the car's
  computer shows it. A WLTP figure is measured from the socket and has the loss in it (WLTP's
  consumption is the energy recharged from the mains), so with one the loss is 0, as the form says.
  Open EV Data does not say which its figures are; the page says so and takes them as the battery's.
- **Plug-in hybrid (0.18.0).** "Jeg vil også have muligheden for at sætte en plugin hybrid ind som
  elbil", charged at home "i de billigste timer efter kl 17 og inden kl 06 næste morgen". Each
  group's electric car can be its plug-in hybrid instead (`evHybrid`, `ev2Hybrid`), with figures of
  its own (`hybrid*`: name, kWh per 100 km on power at the battery, usable battery, heat pump, its own
  charger in kW, loss, petrol or diesel, km/l once the battery is used, fixed costs), so switching
  back finds the electric car's figures as they were. Since 0.18.1 the kind is chosen in the same
  drop-down as the electric cars, with no tick box: a model from the list says which it is, and
  "Ikke på listen" at the end of the brands has "Elbil, egne tal" and "Plugin-hybrid, egne tal" for a
  car that is not there. The model list groups a brand's cars as Elbiler and Plugin-hybrider; a
  plug-in hybrid chosen from it is kept by its id (`hybridModel`, `hybrid2Model`), and a figure typed
  over it lets go of it, as for an electric car. Open EV Data has no plug-in hybrids; the list's are
  `phevs.json`, made by `tools/phev_catalogue.py` from the makers' figures written into it, each car
  with where they were read, which the page links (since 0.18.2: the BMW 225xe Active Tourer of
  2016–2019 and of 2019–2021, which Søren wants to try). Choosing one fills in its usable battery,
  its kWh per 100 km (that battery over WLTP's electric range), petrol or diesel, its km/l once the
  battery is used and its own charger. For the 225xe of 2019–2021 BMW gives 8.8 kWh to use, 54 km
  WLTP, 35 g CO2/km and 14.5 kWh/100 km weighted, and 3.7 kW: 16.3 kWh/100 km at the battery, and
  the weighted 14.5 over WLTP's utility factor at 54 km (0.776) is 18.7 from the mains, 16.1 at the
  battery with 14 % lost, so the two agree; 6.85 l/100 km, 14.6 km/l, once the battery is used.
  BMW gave the 225xe of 2016–2019 (7.6 kWh, 5.8 to use, 2.2 hours at 3.7 kW) only NEDC figures, so
  it has the later car's consumption: the same car and motor, a smaller battery. It charges only at home, every night, in the cheapest hours from 17:00 to 06:00 (an
  electric car until 07:00, as before), at its own charger's pace or the charger at home's,
  whichever is lower: most charge at 3.3 to 3.7 kW, so they take more hours and more of the dearer
  ones. Of the group's km a day it drives its range on power that day and the rest on its fuel, at
  the fuel cars' cold; the cold shortens its range as an electric car's (`RANGE_KEPT`), so its share
  falls in winter. Every day is the same day, so a trip longer than the others, which would run on
  fuel for longer, is not in it. Before km a day came, WLTP's utility factor was considered
  (Regulation (EU) 2017/1151, Annex XXI, Sub-Annex 8, Appendix 5: 75 % on power at 50 km of range for
  a car charged every day, from Europeans' trips); with the person's own km a day, the range against
  that day is the plain reading of their figures. Studies of real use find less than the curve, as
  many are not charged every day (ICCT and Fraunhofer ISI, June 2022: 45–49 % for private cars). Its
  line is the group's electric car's. The page says "Plugin-hybriden" and "Hybriden sparer" where it
  says "Elbilen" of an electric car, its tile splits the power from the fuel, and the day table has
  its share on power and the price of each fuel in the group.
- **Km a day (0.18.0).** "Lav desuden også en mulighed for hvor man kan justere længden en primær
  bil kører om dagen, og det samme ved sekundær bilen. Sekundær bilen skal standard stå til 50km.
  primær bil til 100 km." Asked, he chose it in place of km a year: `kmDay` and `kmDay2`, 1 to 1000,
  every day of the year (100 km a day is 36,500 km a year, which the form says under the field). The
  fixed costs are spread on the year, what the driving cost counts the day's km, and each car charges
  for them every night. Saved km a year became km a day (15,000 is 41.1), and a page open from before
  is asked to reload; the cars are kept.
- **When the car cannot be used (0.19.0).** "Når bilen ikke er til rådighed": the hours each of a
  group's cars charges or is filled, over the km its fuel car goes on one tank in the day's weather
  (`model.tied_up`), and over a year at the temperatures of the log's newest 365 days
  (`tied_up_year`). At home it is the meter's kWh over the charger's kW. What is not charged at home
  (`homeShare`) is taken to be at fast chargers from 10 to 80 %, at the car's minutes for that
  (`evFast`, `ev2Fast`), and a line of its own says how long it would be if all of it were. A plug-in
  hybrid charges its share at home and fills the rest, by the litre at the fuel car's pace. New
  figures: the tank (`fuelTank`, `fuel2Tank`, 50 l) and a filling (`refuelMin`, 5 minutes, an
  estimate). The minutes come from Open EV Data's charging curves, worked out by
  `tools/ev_catalogue.py` into `fast`, only where the curve is the car's own: 424 of 827, from 10 to
  79 minutes, 25 in the middle. The rest are its template (`is_default_charging_curve`) or peak at the
  battery's kWh as kW, and are left out, as they give 7 minutes for a smart that cannot fast charge
  and 61 for a 2019 Model 3; those cars get 30, and the picker says so. Saved cars from the list got
  its minutes. Not in it: a cold battery's slower charging, queues, the way to a charger, the time a
  full car stays plugged in, and a car that takes less at home than the charger gives.
- **Temperature.** Open-Meteo, the hours of the last week and today at home, every three hours;
  the logged days of the last week get their final hours. Each hour is kept (`temp_hours`, since
  0.15.2) with the day's mean, and the cold is worked out from the mean from 06:00 to 18:00, when
  the cars are driven (`model.driving_temp`). Today's later hours are a forecast until the next
  day. A day logged before 0.15.2 without its hours uses its mean over the whole day.
- **The months back (0.16.0, `backfill.py`; how far is Admin's since 0.17.0).** Søren: "Kan vi
  på nogen måde skaffe de data fra tidligere måneder? Et halvt år tilbage eller sådan? Altså
  temperaturen og priserne", and then "Kan du udvide til at data hente længere tilbage?". Admin →
  Opsætning → Bilregnskab → Hent bagud says how far before the day the job first ran (`carBackMonths`:
  6, 12, 24, 36 or 60 months; 24 at first, as 0.16 fetched 183 days). Chosen further back later,
  the temperature and the spot prices go on from where they reached (`since`) and the fuel is read
  again over the whole of it; chosen shorter, nothing is deleted. The sources reach that far:
  Open-Meteo's archive from 1940, Elspotprices hour by hour until 30 September 2025, the grid
  tariffs and Energinet's charges in DatahubPricelist from 2020–2021, the bulletin from 2005. It
  fetches each once, a source at a time, in a thread of its own: Open-Meteo's archive for the hours'
  temperature, up to the week the daily job still reaches; Energi Data Service's DayAheadPrices
  from 1 October 2025, when the day-ahead market went to quarters, and its Elspotprices by the hour
  before that, one question each (DayAheadPrices for the first half year was about 17,700 quarters),
  each dataset on its own since 0.17.1, so a pause asked for DayAheadPrices, which DK live asks every
  day, does not hold the older hours (in 0.17.0 one waited for the other), made into Danish hours as
  the daily ones are, a row without a price left out, a 429's wait
  kept over a restart and shared with DK live's question for the same prices (`energy.block`),
  as either asking during the other's wait may prolong it; and the charges from the chosen tariff's
  rows, which the daily question brings from 400 days before the first day fetched (a row's
  ValidFrom can lie that far before a day it holds for), asked again at once when that reaches
  further back: the days without charges get them every turn, and whenever the daily job has new
  rows; days the tariff has no prices for are said in its status and at the top of the page (a
  company can have changed its tariff's code: Konstant Net's 245 C tariff has its code since
  March 2026, the one before was another). The elafgift then was not 2026's 0.8 øre: 76.1 øre per kWh in 2024 and 72 in 2025, before VAT. Only
  what is missing is written, so a day logged as it happened keeps its figures (a logged day
  without its hours gets them). Yesterday's row is made for the daily job to finish, and the
  days of the last week it made get their weather at the daily job's next turn.
  Petrol and diesel have no history at OK: its API has the prices of now only (its own
  documentation), and the fuel companies' feeds that sites such as fuel-prices.eu collect are
  not licensed for reuse. So they are the European Commission's Weekly Oil Bulletin for Denmark,
  the price in force on each week's Monday, a national average with all taxes, from its price
  history since 2005 (one xlsx of about 4.5 MB, read with the standard library): euro per 1000
  litres and the krone's rate beside them, turned into kr per litre. Between two Mondays the price
  goes in a straight line, also across a week the bulletin skipped (Christmas, Easter), and days
  after the newest bulletin wait for the next one (asked again Friday morning, a few times at
  most) unless the log has OK's price for them. In 0.16.0 a day had its week's Monday price, which
  gave 1 to 6 December 2026 the price of 30 November, before the duty cut of 1 December (L 104:
  2 kr per litre including VAT, to the end of 2027); 0.16.1 reads the bulletin again and takes those
  back until the next bulletin. A bulletin price is the backfill's own, so a newer reading may
  replace it; a price seen at the pumps is never touched. It is not OK's price, and the page says
  so: © EU, CC BY 4.0, credited with the bulletin's address, and the fuel status says how the EU's
  price and OK's compared on the first Monday both have. Each row says what came afterwards
  (migration 3: `backfilled` for a row made then, `filled` naming its figures, `fuel_week` the
  Monday before). The page names the stretch "Hentet bagud" behind a band in the charts and above
  it in the day tables, which show the newest 31 days until all are asked for; the months count
  their days logged and fetched; each part's status is among the sources, and a part not in yet
  is named at the top of the page with when it is tried again ("prøver igen kl. 16:42").
- **Two years and more on the page (0.17.0).** The log is no longer cut at 400 days, and the page
  gets its figures to six decimals: two years are about 390 kB, five about a megabyte, asked for
  every five minutes. The day tables still show the newest 31 days until all are asked for.
- **The chart by month (0.16.1).** The chart shows a month at a time, the newest first, with
  ‹ and › to go back and forth and "Hele perioden" for the whole log; the axis is the whole month
  also before it is over, and the same in every month, so months can be compared. "Indtil nu"
  counts only the days where all of a group's cars have a price, so the cars are compared on the
  same days (in 0.16.0 an electric car without spot prices was summed over 3 days and the fuel
  car over 183).

The page shows, per group, today's cost per 100 km in each car, each electric car's range on a
charge and what the electric car saves; a chart day by day; what the logged days cost at the
group's km a day and a whole month by month's average; the log as a table; the cars; and how it
is counted with each source's status. The colours are by kind, the same in both groups: the
electric car the dataviz palette's first slot and the fuel car its second, checked per theme on
its panel. The fuel car's sits below 3:1 on the light panels, so the legend names each line, the
day's figures are under the chart and every value is in the tables. The lines carry no labels at
their ends (Søren: "Det er nok at den står nedenunder"). The overview has each group's two cars today and what the
electric car saves.

## Not verified

- The Docker image, `proxmox/create-lxc.sh` and the go2rtc image have never run: no
  Docker daemon and no Proxmox where this was built. `tools/container.py` is
  FamilyLog's, renamed. Søren made CT 109 himself (2 cores, 2 GB, about 60 GB), and
  `docs/PROXMOX.md` has the steps for a container that already exists.
- Google's app is External and published, which needs home, privacy and terms links on
  Branding (`frontend/public/privacy.html`, public, serves for both) and no logo: a
  logo would mean verification. The API answers in Google's classic palette, so
  `core/google.py` maps to the modern one. Someone who chose classic in Google's own
  settings sees other shades than here.
- The four sources with a key have not run against the real thing: AISStream, Rejseplanen,
  TomTom and Windy. Their shapes are dk-live's, run against stand-ins, and ships over a real
  local websocket. In 0.6.1 Trafiktæthed drew nothing with a real key, reason unknown: 0.6.2
  sends the tags as dk-live does and tells Admin why a tile failed. Overpass does not answer from where this was built, so the fire stations
  ran against a stand-in; 112 alarms were placed through Nominatim meanwhile, which works.
- Real Bambu printers. Field names and the 5-minute rule are from OpenBambuAPI. Firmware
  since early 2025 restricts third-party control; monitoring is reported to work, and
  some setups may need LAN mode or Developer Mode.
- Real C200 cameras: RTSP paths and the Camera Account are from TP-Link's FAQ. The C200's
  audio is left out on purpose, and how fast a frame arrives is unmeasured.
- YouTube: the RSS feed answered 404 from where this was built, and neither it nor the
  Data API has run against the real thing. The keep rules ran on real titles.
- The music server: built from Y2KMusicServer 1.2.1's controllers and run against a
  stand-in made from them. Casting to real speakers, and the real broadcast in a browser,
  have not run; the stand-in sends silent MP3 frames, which Chromium played. The deployed
  server is the Linux version on git.slq.dk, the code on GitHub the Windows service: the
  broadcast's code was read in both.
- The Madplan against a real FamilyLog: FamilyLog's own tests on the branch, and a stand-in.
- Bilregnskab's job against the real sources: OK's API, DatahubPricelist and Open-Meteo answered as the stand-ins do when it was built, but the job itself ran only against those. Which grid company the home has is Søren's to choose in Admin.
- 0.18.0 (km a day, a loss per car, plug-in hybrids) ran against the stand-ins only. On CT 109 the
  saved cars' km a year became km a day (15,000 a year is 41.1 a day): the page shows them so until
  they are changed to 100 and 50, or what the cars drive.
- Why 0.16.0's first run on CT 109 gave the half year no spot prices was not seen from here. The
  likely reason is a 429: Energi Data Service's guide says "1 request per Update Frequency", one a
  day for DayAheadPrices, which DK live had used. The page now says what is missing and when it is
  tried again. The tariffs were not the cause: the rows the daily question keeps cover all 182 days
  for every grid company tried (Cerius, Dinel, Konstant, N1, Radius, TREFOR, Vores Elnet).
- The bulletin against the pumps: Denmark's bulletin price rose from April 2026 as Danmarks
  Statistik's consumer price index for fuel did (PRIS01: diesel 143 and petrol 130 in October 2026,
  2025 = about 100); anchored on 2025, diesel matches and petrol runs a few per cent above. On
  9 December the national average at the pumps was 13.51 kr for 95 and 14.53 for diesel
  (fuel-prices.eu, live), as OK's 13.49 and 14.49, against the bulletin's 17.37 and 17.20 on
  30 November: the duty cut explains 2 kr of that, falling prices the rest, if the bulletin's
  level holds; the fuel status shows the two side by side once a bulletin Monday has OK's price.
- Further back (0.17.0) ran against stand-ins too. On the real service, Elspotprices answered by
  the hour for 1 January 2023 and up to 30 September 2025, and DayAheadPrices from 1 October 2025,
  read with the backfill's own code; DatahubPricelist had TREFOR's, Radius's and N1's C tariffs
  and Energinet's charges from 2020–2021 on, so five years back has charges for those.
- The half year back ran against stand-ins. Its readers ran on the real answers on 2026-12-09:
  Open-Meteo's archive (176 whole days, no hour missing), DayAheadPrices (17,668 quarters in one
  answer, all 182 days whole, the clocks going back included) and the bulletin's real file (all
  1,095 weeks as openpyxl reads them; 17.37 and 17.20 kr/l for the week of 30 November 2026). The
  bulletin's address holds the Commission's document id, which has stayed while the file was
  updated week by week; if it changes, the status says HTTP 404 and `BULLETIN` needs the new one.
- Search, Spil nu and YouTube against the real music server: built from its controllers and its
  own admin's calls, run against a stand-in. YouTube can ask for a sign-in from a server's
  address; the music server's own settings have the workarounds (cookies, player clients).
- SLQ DL's dates were read from the linked pages, not checked against a second
  source one by one. One is inferred: NBC naming Leno, 6 June 1991. The source says
  "two weeks later" than 23 May and cites a New York Times article of 7 June.

## Open

### How the map works
dk-live's sources moved into `sections/dklive/`, one module per source, and its 18 layers
into `frontend/src/map/`, so the dashboard needs no other container. dk-live goes on
running on its own; its `embed-map` branch was overtaken by this and does not need merging.
The keys are `aisstreamKey`, `rejseplanenKey`, `tomtomKey` and `windyKey`, in Admin. The
rest needs no key. A layer that is off is not fetched, and `jobs.kick()` starts one that
is switched on.

Since 0.9.0 the map has the right half to itself. `LiveMap` is still told which part of it
is free (`free`, now the whole pane): `setPadding` keeps Denmark, the buttons, the zoom and
the popups there, and it refits until someone moves the map. `DK` goes back to the whole
map. On a phone the map comes after the panels, as a block of its own.

How far it goes is in `map/limit.ts`. `LiveMap` wraps `transform.getConstrained` and limits
the free part, and the zoom that fits the area in it is the minimum zoom. The half is taller
than wide, so at that zoom all of Denmark fits from north to south, and there is room to
go east as far as Bornholm. That method is not public API: the browser check fails if
an update of MapLibre changes it. MapLibre 5 and later have an option for this. 4.7.1 is
kept for now.

Weight, as dragging felt heavy in 0.6.0: the panels had `backdrop-filter`, which redraws a
blur of everything behind each panel on every frame of a moving map, so it is gone. Pixels
are capped at 1.25, aircraft are not redrawn while the map moves and only every 4 seconds
at country zoom, and the pointer looks once per move, not once per layer. It could not be
measured on a real graphics card where this was built: the software renderer here spends
its time compositing and hardly moved.

Time limits, in `client.recent`: alarms and lightning by their time, traffic by when it
last changed, Autobahn and navigation warnings by their start. Things with a position right
now (planes, ships, trains) and things that are simply there (webcams, airports) are not
filtered. The DK live page keeps all of it.

Left behind in dk-live: the 112 statistics and CSV, the police panel's full texts, the radar
player (the map shows the newest picture), "Min position", and the sliders for icon sizes.
The two own webcams from `webcams-dk.json` are in `webcams.py`.

### Strava API (needs Søren)
The export needs no subscription and works now. The API has needed a paid Strava
subscription since June 2026. If he has one: `activity:read_all`, and entries must stay
that person's own (Strava's Section 2.3) and never go to any AI (5.3).

### Nordnet and prices
The API stays closed: Nordnet's docs say it is not onboarding new customers, its FAQ
offers a waiting list and lists a price from 1,290 SEK a month, and Søren has no key.
A key also gives full trading access, with no read-only mode. So the way in is the
"transactions and notes" export, which each person uploads on the Aktier page.

What the real file taught, and `aktier/nordnet.py` and `store.py` rely on: UTF-16 with a
BOM, tabs, decimal commas, ISO dates. `Antal` has no sign. `Totalt antal` is 0 on
UDBYTTE and UDBYTTESKAT rows, so those must not move a position. `Beløb` is mostly DKK,
while `Indkøbsværdi` and `Resultat` are in the security's own currency, EUR and NOK
included. Fractions are rounded, so totals are compared with a tolerance of 0.001.
The cost is `Indkøbsværdi`, which excludes fees on most purchases, so it should match
Nordnet's own average price, not what left the account.

Prices come from Yahoo Finance (`aktier/prices.py`): no key, but not an official API, so
it can stop working. The last prices stay in the database. Only ISINs are sent. Most of
what Søren holds is funds, with one price a day, so the day is the resolution, and they
are asked for by the hour because Yahoo's daily series is nearly empty for some ETFs.
One of his 11 holdings is unknown to Yahoo and shows as "uden kurs". Holdings are as
fresh as the last import.

### More plug-in hybrids on the list (needs EEA's data service)
`tools/phev_catalogue.py` has the makers' figures written in, car by car, and works out the rest
(the utility factor and the Commission's factors are in it, tested). For the other plug-in hybrids
Danes drive, the EEA's data are to be read into the same tool, keeping the cars written in. The
source is the EU's CO2 monitoring of new cars (Regulation (EU) 2019/631), as the EEA
publishes it: every new car registered in each country, with make, commercial name, fuel type
and fuel mode (`Fm` = P for a plug-in hybrid), WLTP electric range, electric energy consumption
and CO2. CC BY 4.0, copyright DG CLIMA (the 2023 final data's record). For Denmark, 2021 to 2024,
it has the plug-in hybrids Danes bought, so `tools/phev_catalogue.py` is to read `MS = 'DK'` and
`Fm = 'P'` from its SQL endpoint (discodata, e.g. `[CO2Emission].[latest].[co2cars_2023Fv28]`),
group by make and commercial name, and add them to `phevs.json`, credited on the page.
- The certificate of conformity has one electric energy consumption for a plug-in hybrid,
  EC_AC,weighted: weighted by WLTP's utility factor, from the mains (the Commission's report on the
  OBFCM data, COM(2024) 122, Annex C). So the kWh per 100 km on power is that divided by the utility
  factor at its range (Regulation (EU) 2017/1151, Annex XXI, Sub-Annex 8, Appendix 5; d_n 800 km for
  types approved before Euro 6e-bis, so registrations to 2024), the km/l once the battery is used
  comes from the weighted CO2 over the share not on power, with the Commission's factors of 22.78
  (petrol) and 26.31 (diesel) 100 g CO2 per litre (the same report, Annex B), and the battery is the
  range times the kWh. These are worked out, not measured, and the page is to say so. Its own
  charger is not in the data: 3.7 kW stays until the person writes it.
- On 21 December 2026 EEA's data services (discodata, the sdi downloads and catalogue) answered
  503 "Temporary disruption to European Environment Agency online services"; its main website
  answered. The US government's lists (fueleconomy.gov, AFDC) have measured batteries and
  chargers, but only cars sold in the US (no Passat GTE, Octavia iV, Formentor e-Hybrid or 3008
  Hybrid), and were not reachable from here either.

### Next, roughly in order
1. Merge FamilyLog's `madplan-read` and update FamilyLog, set the music server's address in
   Admin, give the family Musik, and allow the speakers in the music server's admin
1. Finish the deploy on CT 109, then the real Google connect
2. Enter the map's keys in Admin, and set the FamilyLog keys
3. Add the real printers and cameras in Admin, and fix what they turn up
4. Whatever real use of the new overview turns up
5. Photos on LogMyLife entries (FamilyLog's `_process`: resized, EXIF stripped)
6. More SLQ DL facts, above all the 90s story and guests
7. Bookmark import for Links
8. Bilregnskab: choose the grid tariff and the power company's addition in Admin (the half year back gets the tariff at once), and correct the cars
