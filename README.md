# SLQ Dashboard

Min private startside: ét overblik med dato, tid, kalender, elpriser, trafik,
nyheder og resten, og en side til hver sektion. Kører som en Docker-container i
sin egen LXC på Proxmox. Lavet til pc'en; på telefonen virker det bare.

| Sektion | Hvad | Kilde |
|---|---|---|
| **Overblik** | To halvdele: Danmarkskortet til højre med de seneste 6 timer, til at zoome og klikke i. Til venstre dato og tid, Dagsbåndet (kalender, elpris og vejr på én tidsakse), madplanen og noget fra hver sektion, og musikken i bunden | Alle |
| **Kalender** | Din Google-kalender, kun læsning | Google Calendar API, én konto pr. person |
| **DK live** | Elpriser, trafik og opdateringer. Kortets 18 lag slås til og fra i Admin | Direkte fra kilderne: adsb.lol, AISStream, 112-puls, Vejdirektoratet, Rejseplanen, Autobahn, DMI, Energi Data Service, Politi Update og flere. Fire af dem kræver en gratis nøgle |
| **Nyheder** | Overskrifter og korte tekster uden reklamer | RSS, hentet af serveren (DR og TV 2 som standard) |
| **LogMyLife** | Din egen vandrette tidslinje, der husker alt, med billeder og filer, og som kan eksporteres | Dine indlæg, Google, Dagbog, FamilyMap, Strava-eksport |
| **Aktier** | Din beholdning, ugens udvikling, snitkurs, udbytte og resultat pr. år | CSV-udtræk fra Nordnet, som du selv importerer, og kurser fra Yahoo Finance |
| **Bilregnskab** | En primær og en sekundær bil, hver som elbil eller plugin-hybrid og som benzin- eller dieselbil ved de samme km om dagen: hvad 100 km koster dag for dag fra den dag sektionen startede, og op til fem år før den hentet bagud én gang (to år, medmindre andet vælges i Admin), og hvad elbilen sparer. Pumpepriser, strøm time for time med nettarif, ladetab, faste udgifter og kulden, der får elbilerne til at køre kortere. Hver person retter bilerne til sine egne, eller vælger elbilerne fra en liste | OK's pumpepriser (offentligt API), Energi Data Service (spotpriser og tariffer), Open-Meteo og dets arkiv, EU-Kommissionens [Weekly Oil Bulletin](https://energy.ec.europa.eu/data-and-analysis/weekly-oil-bulletin_en) (benzin og diesel bagud), [Open EV Data](https://github.com/KilowattApp/open-ev-data) (listen over elbiler) |
| **FamilyLog** | Madplanen for de næste 7 dage, månedens forbrug og søgning, kun læsning | FamilyLog 0.7.1 med læsenøgle pr. person. Madplanen er familiens og læses med én nøgle |
| **Musik** | Husets radio: hvad der spiller, pause med fade, næste, lydstyrke, en playliste lige nu og dens sange, søgning i alle sange med YouTube Music bagved, cast-højttalere og Lyt på denne enhed. Store knapper til en skærm på væggen | Y2KMusicServer på netværket. YouTube kræver, at det er slået til i musikserveren |
| **Formel 1** | Sæsonens sessioner, ikke noget live | Jolpica |
| **SLQ DL** | Late night-historie, dato for dato, og de nyeste monologer | Egen database med kilder, YouTube |
| **Printere** | Status på printerne: fremskridt, tid tilbage, temperaturer. Kun læsning | Bambu Lab-printere direkte på netværket |
| **Kameraer** | Billeder og live-video bag login. Familien får det kun, hvis du vælger det | Tapo C200 gennem go2rtc |
| **Links** | Dine links i mapper | Egen database |

SLQ DL og LogMyLife er slået fra fra start. Sektioner slås til og fra for alle under
**Admin → Opsætning → Sektioner**. Intet slettes, og hvem der har adgang, huskes.
| **Admin** | Familiens brugere, al opsætning, og loggen med status på hver kilde | |

Øverst til højre står ping-indikatoren: **Her** er svartiden fra din browser til
serveren, **Server** er svartiden fra serveren og ud. Klik for detaljer og
belastning. Ved siden af vælger du tema: Mørk, Windows 7, Windows XP, Windows 2000 eller
Visual Studio 2017 i blå, mørk og lys. Kortet følger med, og hver bruger har sit eget.

- Installation på Proxmox: [docs/PROXMOX.md](docs/PROXMOX.md)
- Beslutninger, status og næste skridt: [docs/PLAN.md](docs/PLAN.md)

## Udvikling

```bash
cd backend && pip install -r requirements-dev.txt && python -m pytest -q
cd frontend && npm ci && npm test && npm run build
python3 tools/mock_upstreams.py 9100 &                 # falske data
python3 tools/mock_printer.py 9101 &                   # en falsk printer, kræver cryptography
cd backend && APP_DATA_DIR=./data APP_LIVE_MOCK=http://127.0.0.1:9100 \
  APP_JOLPICA_URL=http://127.0.0.1:9100/jolpica python -m uvicorn app.main:app --port 8080
cd frontend && npm run dev                             # proxier /api til :8080
```
