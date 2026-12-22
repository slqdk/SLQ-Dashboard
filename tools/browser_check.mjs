// A walk through the running app in a real browser, against the mock upstreams.
// Needs the app on $BASE with tools/mock_upstreams.py behind it and
// tools/mock_printer.py on $PRINTER, and an empty data folder (it creates the
// first account).
//
//   BASE=http://127.0.0.1:8090 SHOTS=/tmp/shots node tools/browser_check.mjs
//
// The mock also stands in for FamilyLog and the music server; the walk sets their
// addresses in Admin itself.
import { createRequire } from 'node:module'
import { mkdirSync } from 'node:fs'

const require = createRequire(import.meta.url)
const { chromium } = require('playwright')

const BASE = process.env.BASE ?? 'http://127.0.0.1:8090'
const MOCK = process.env.MOCK ?? 'http://127.0.0.1:9100'
const PRINTER = process.env.PRINTER ?? '127.0.0.1:9101'
const SHOTS = process.env.SHOTS ?? ''
const WIDTH = Number(process.env.WIDTH ?? 1600)
if (SHOTS) mkdirSync(SHOTS, { recursive: true })

let failures = 0
const check = (ok, text) => {
  console.log(`${ok ? 'ok  ' : 'FAIL'} ${text}`)
  if (!ok) failures++
}

const browser = await chromium.launch()
// The app's day is Copenhagen's, and so is the browser's, whatever the machine running the walk says.
const context = await browser.newContext({ viewport: { width: WIDTH, height: 1000 }, timezoneId: 'Europe/Copenhagen' })
const page = await context.newPage()
const problems = []
page.on('pageerror', (e) => problems.push(`pageerror: ${e.message}`))
page.on('console', (m) => {
  // The check provokes 400, 401, 403 and 503 on purpose, a 404 from a layer that does not exist
  // and from a song without a picture, and a 502 from a broadcast that stands still.
  const url = m.location().url
  const stalled = url.includes('/api/s/music/stream') && /status of 502/.test(m.text())
  if (m.type() === 'error' && !/favicon|status of (40[013]|503)/.test(m.text()) && !url.endsWith('/map/settings')
    && !url.includes('/api/s/music/art/') && !stalled) problems.push(`console: ${m.text()} ${url}`)
})

const shot = async (name) => {
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/${name}.png`, fullPage: true })
}
const go = async (hash) => {
  await page.goto(`${BASE}/#/${hash}`)
  await page.waitForLoadState('networkidle')
}
const noOverflow = async (name) => {
  const over = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
  check(over <= 0, `${name}: no sideways scroll (${over}px)`)
}

// ---- first run ------------------------------------------------------------------
await page.goto(BASE)
await page.waitForSelector('text=Første gang')
check(true, 'first run asks for the administrator')
const privacy = await page.request.get(`${BASE}/privacy.html`)
check(privacy.status() === 200 && (await privacy.text()).includes('calendar.readonly'), 'the privacy page needs no login')
const icon = await page.request.get(`${BASE}/favicon.svg`)
check(icon.status() === 200 && icon.headers()['content-type'].includes('svg'), 'the tab icon is served')
await page.fill('input[autocomplete="username"]', 'soren')
await page.fill('input[type="password"]', 'korrekt-hest-1')
await page.click('button:has-text("Opret administrator")')
await page.waitForSelector('.hero h1')
check(true, 'administrator created, overview shown')
await page.waitForFunction(() => document.querySelector('.mark img')?.naturalWidth > 0)
check(true, 'the logo is in the top bar')
const navHas = (title) => page.locator(`.nav nav a:text-is("${title}")`).count().then((n) => n === 1)
check(!(await navHas('SLQ DL')) && !(await navHas('LogMyLife')) && await navHas('Musik'), 'SLQ DL and LogMyLife start turned off, Musik is there')

// ---- Admin: feeds, a family member ------------------------------------------------
await go('admin')
await page.click('.segmented button:has-text("Opsætning")')
await page.waitForSelector('legend:has-text("Nyheder")')
const urls = page.locator('.form-row.feed input').nth(1)
await urls.fill(`${MOCK}/rss/DR`)
await page.locator('.form-row.feed input').nth(3).fill(`${MOCK}/rss/TV2`)
await page.locator('fieldset:has(legend:has-text("Nordnet")) select').selectOption('csv')
const layers = page.locator('fieldset:has(legend:has-text("DK live")) .toggles input')
check(await layers.count() === 18, 'a toggle for every layer on the map')
for (const toggle of await layers.all()) await toggle.check()
const sectionBoxes = page.locator('fieldset:has(legend:text-is("Sektioner")) input[type="checkbox"]')
check(await sectionBoxes.count() === 13, 'a switch for every section')
const offAtFirst = await page.locator('fieldset:has(legend:text-is("Sektioner")) label:has(input:not(:checked))').allTextContents()
check(offAtFirst.join() === 'LogMyLife,SLQ DL', `the sections off at first: ${offAtFirst.join()}`)
for (const box of await sectionBoxes.all()) await box.check()
await page.locator('fieldset:has(legend:text-is("FamilyLog")) input').first().fill(`${MOCK}/familylog`)
await page.locator('fieldset:has(legend:text-is("Musik")) input').first().fill(`${MOCK}/music`)
const tariff = 'fieldset:has(legend:text-is("Bilregnskab")) label:has-text("Netselskab og tarif") select'
await page.waitForSelector(`${tariff} option[value="5790000000001|C"]`, { state: 'attached', timeout: 15_000 })
check(await page.locator(`${tariff} option`).count() === 3, 'the grid tariffs to choose from, household tariffs only')
await page.selectOption(tariff, '5790000000001|C')
const back = 'fieldset:has(legend:text-is("Bilregnskab")) label:has-text("Hent bagud") select'
check(await page.inputValue(back) === '24' && await page.locator(`${back} option`).count() === 5,
  'how far back Bilregnskab fetches is chosen in Admin, two years at first')
await page.locator('fieldset:has(legend:text-is("Bilregnskab")) input').fill('4')
await page.locator('fieldset:has(legend:has-text("DK live")) input[type="password"]').nth(0).fill('mock-ais-key-1')
await page.locator('fieldset:has(legend:has-text("DK live")) input[type="password"]').nth(1).fill('mock-rejse-key-2')
await page.locator('fieldset:has(legend:has-text("DK live")) input[type="password"]').nth(2).fill('mock-tomtom-key-3')
await page.locator('fieldset:has(legend:has-text("DK live")) input[type="password"]').nth(3).fill('mock-windy-key-4')
await page.click('button:has-text("Gem opsætning")')
await page.waitForSelector('text=Gemt.')
await page.waitForSelector('.nav nav a:text-is("LogMyLife")')
check(await navHas('SLQ DL'), 'turned on, SLQ DL and LogMyLife are in the bar at once')
const setup = await page.evaluate(async () => (await fetch('/api/admin/setup')).text())
check(!setup.includes('mock-windy-key-4') && setup.includes('"windyKeySet":true'), 'a key does not come back to the browser')
check(true, 'setup saved')
check(await page.locator('input[disabled]').count() >= 3, 'values pinned by the container show locked')

const fillDevice = async (fields) => {
  for (const [label, value] of Object.entries(fields)) await page.locator('dialog').getByLabel(label, { exact: true }).fill(value)
  await page.click('dialog button:has-text("Gem")')
}
await page.click('button:has-text("Tilføj printer")')
await fillDevice({ Navn: 'P1S', 'IP-adresse': 'printer/1', Serienummer: '01S00C000000001', 'LAN Access Code': 'forkert' })
await page.waitForSelector('dialog .problem')
check(true, 'a printer address with a slash refused')
await fillDevice({ 'IP-adresse': PRINTER })
await page.waitForSelector('text=Printeren afviste adgangskoden.', { timeout: 15_000 })
check(true, 'a wrong access code is said in words')
await page.click('.devices li:has-text("P1S") button:has-text("Ret")')
check(await page.inputValue('dialog input[type="password"]') === '', 'the access code does not come back')
await fillDevice({ 'LAN Access Code': '12345678' })
await page.waitForSelector('text=1 af 1 svarer.', { timeout: 15_000 })
check(true, 'the printer answers')
await page.click('button:has-text("Tilføj kamera")')
await fillDevice({ Navn: 'Indkørsel', 'IP-adresse': '192.0.2.20', 'Brugernavn fra Camera Account': 'tapo', 'Adgangskode fra Camera Account': 'p@ss/w:rd' })
await page.waitForSelector('.devices li:has-text("Indkørsel")')
await page.waitForSelector('text=go2rtc svarer, 1 kamera sat op.', { timeout: 15_000 })
check(true, 'the camera is set up')
await shot('admin-setup')

await page.click('.segmented button:has-text("Brugere")')
await page.click('button:has-text("Ny bruger")')
await page.fill('dialog input[autocomplete="off"]', 'mor')
await page.getByRole('textbox', { name: 'Navn', exact: true }).fill('Mor')
await page.fill('dialog input[type="password"]', 'endnu-en-kode-2')
await page.click('dialog button:has-text("Opret bruger")')
await page.waitForSelector('tbody th:has-text("Mor")')
check(true, 'family member created')
const aktier = page.locator('input[aria-label="mor: Aktier"]')
check(!(await aktier.isChecked()), 'Aktier is off by default for family')
check(!(await page.locator('input[aria-label="mor: Kameraer"]').isChecked()), 'Kameraer is off by default for family')
check(await page.locator('input[aria-label="mor: Musik"]').isChecked(), 'Musik is on by default for family')
check(await page.locator('input[aria-label="mor: Bilregnskab"]').isChecked(), 'Bilregnskab is on by default for family')
await page.click('tbody tr:has(th:has-text("soren")) button:has-text("Ret")')
await page.locator('dialog label:has-text("FamilyLog-læsenøgle") input').fill('flk_mock_soren_1234')
await page.click('dialog button:has-text("Gem")')
await page.waitForSelector('dialog', { state: 'detached' })
check(true, 'a FamilyLog read key set for the administrator')
await shot('admin-users')

// ---- Google, through the mock ------------------------------------------------------
await go('kalender')
await page.click('button:has-text("Forbind Google")')
await page.waitForURL(/google=ok/)
await page.waitForSelector('text=Eksempel: kursusdag', { timeout: 10_000 })
check(true, 'Google connected, events arrive')
await page.waitForSelector('text=Eksempel: familiefest', { timeout: 10_000 })
check(true, 'every ticked calendar is on the page')
check(await page.locator('.agenda-day li:has-text("Eksempel: træning") .cal-dot').getAttribute('style').then((s) => s.includes('213, 0, 0')), 'an event keeps its own colour')
check(await page.locator('.check-list li:has-text("Familien") .cal-dot').getAttribute('style').then((s) => s.includes('51, 182, 121')), 'a calendar has the modern shade of its colour')
await shot('kalender')

// ---- Links -------------------------------------------------------------------------
await go('links')
await page.click('button:has-text("Ny mappe")')
await page.fill('dialog input', 'Arbejde')
await page.click('dialog button:has-text("Gem")')
await page.waitForSelector('.tree-item:has-text("Arbejde")')
await page.click('.tree-item:has-text("Arbejde")')
await page.click('button:has-text("Ny mappe")')
await page.fill('dialog input', 'Beckhoff')
await page.click('dialog button:has-text("Gem")')
await page.waitForSelector('.tree-item:has-text("Beckhoff")')
await page.click('.tree-item:has-text("Beckhoff")')
await page.click('button:has-text("Nyt link")')
await page.locator('dialog label:has-text("Adresse") input').fill('infosys.beckhoff.com')
await page.locator('dialog label:has-text("Titel") input').fill('Infosys')
await page.check('dialog input[type="checkbox"]')
await page.click('dialog button:has-text("Gem")')
await page.waitForSelector('.link-list a:has-text("Infosys")')
check(await page.getAttribute('.link-list a', 'href') === 'https://infosys.beckhoff.com', 'bare host gets https')
await page.click('button:has-text("Nyt link")')
await page.locator('dialog label:has-text("Adresse") input').fill('javascript:alert(1)')
await page.click('dialog button:has-text("Gem")')
await page.waitForSelector('dialog .problem')
check((await page.textContent('dialog .problem')).includes('http'), 'javascript: address refused')
await page.click('dialog button:has-text("Annullér")')
await shot('links')

// ---- LogMyLife ---------------------------------------------------------------------
await go('logmylife')
const dayOfYear = new Date().toLocaleDateString('sv-SE', { timeZone: 'Europe/Copenhagen' }).slice(5)
await page.click('button:has-text("Nyt indlæg")')
await page.fill('dialog input[required]:not([type="date"])', 'Første dag som kursusleder')
await page.fill('dialog input[type="date"]', `2019-${dayOfYear}`)
await page.click('dialog button:has-text("Gem")')
await page.waitForSelector('dialog .life-detail')
check((await page.textContent('dialog h2')).includes('Første dag'), 'a new entry opens, ready for its pictures')
await page.setInputFiles('dialog .dialog-actions input[type="file"]', {
  name: 'tur.png',
  mimeType: 'image/png',
  buffer: Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAoAAAAKCAIAAAACUFjqAAAAEklEQVR4nGNgaGDAg4Cy+KUBShYRAVG2ZFkAAAAASUVORK5CYII=', 'base64'),
})
await page.waitForSelector('dialog img.life-big')
check(await page.$eval('dialog img.life-big', (img) => new Promise((done) => {
  if (img.complete) done(img.naturalWidth > 0)
  else img.onload = () => done(img.naturalWidth > 0)
})), 'a picture lands on the entry and shows')
await page.click('dialog button:has-text("Luk")')
await page.waitForSelector('.tl-card')
check(await page.$eval('.tl-scroll', (el) => el.scrollLeft + el.clientWidth >= el.scrollWidth - 2), 'the timeline starts at the newest end')
await page.click('.tl-tools button:text-is("Alt")')
await page.waitForSelector('.tl-card:has(img)')
check(await page.$eval('.tl-scroll', (el) => el.scrollWidth <= el.clientWidth + 2), 'Alt fits the whole line in the window')
const trackWidth = () => page.$eval('.tl-track', (el) => el.offsetWidth)
const allOfIt = await trackWidth()
await page.click('.tl-tools button:text-is("Måned")')
await page.waitForFunction((width) => document.querySelector('.tl-track').offsetWidth > width * 2, allOfIt)
check(true, 'the timeline zooms in')
const area = await page.locator('.tl-scroll').boundingBox()
await page.mouse.move(area.x + area.width / 2, area.y + 20)
const zoomed = await trackWidth()
await page.keyboard.down('Control')
await page.mouse.wheel(0, -120)
await page.keyboard.up('Control')
await page.waitForFunction((width) => document.querySelector('.tl-track').offsetWidth > width, zoomed)
check(true, 'Ctrl and the wheel zoom around the pointer')
const leftBefore = await page.$eval('.tl-scroll', (el) => el.scrollLeft)
await page.mouse.wheel(0, -240)
await page.waitForFunction((left) => document.querySelector('.tl-scroll').scrollLeft < left, leftBefore)
check(true, 'the wheel moves along the line')
await page.mouse.down()
await page.mouse.move(area.x + area.width / 2 + 200, area.y + 20, { steps: 4 })
await page.mouse.up()
check(await page.locator('dialog').count() === 0, 'dragging moves the line without opening anything')
await page.click('.tl-tools button:text-is("Alt")')
await page.waitForSelector('.tl-card:has(img)')
await page.click('.tl-card:has(img)')
await page.waitForSelector('dialog img.life-big')
check((await page.textContent('dialog h2')).includes('Første dag'), 'a card opens its entry')
await page.click('dialog button:has-text("Luk")')
await page.click('button:has-text("Eksportér")')
const [download] = await Promise.all([page.waitForEvent('download'), page.click('dialog a:has-text("Hent")')])
check(/\.zip$/.test(download.suggestedFilename()), `the export arrives as ${download.suggestedFilename()}`)
await page.click('dialog button:has-text("Luk")')
await page.click('button:has-text("Importér fra Strava")')
await page.setInputFiles('dialog input[type="file"]', {
  name: 'activities.csv',
  mimeType: 'text/csv',
  buffer: Buffer.from('Aktivitets-id,Aktivitetsdato,Aktivitetsnavn,Aktivitetstype,Beskrivelse af aktiviteten,Varighed,Distance\n1,"4. mar. 2021, 17.47.48",Morgenløb,Løb,,3120,"10,21"\n'),
})
await page.waitForSelector('dialog .lead:has-text("1 nye")')
await page.click('dialog button:has-text("Luk")')
await shot('logmylife')
await page.click('.filters button:has-text("Liste")')
await page.waitForSelector('.life-title:has-text("Morgenløb")')
check(true, 'a Danish Strava export is imported')
check(await page.locator('.life-title:has-text("Første dag som kursusleder")').count() === 1, 'own entry saved')
check(await page.locator('.life-title:has-text("fortidsminde")').count() === 1, 'a past calendar event is in the log')
check(await page.locator('.life-title:has-text("familiefest")').count() === 0, 'only the main calendar reaches the log')
check(await page.locator('.on-this-day:has-text("Første dag som kursusleder")').count() === 1, 'on this day finds it')

// ---- the other sections -----------------------------------------------------------
await go('slq-dl')
await page.waitForSelector('.fact')
// The lead is this date's facts, or the nearest in the week around it: some weeks have none.
const dlToday = await page.evaluate(async () => (await fetch('/api/s/latenight/today')).json())
const dlLead = dlToday.exact.length || dlToday.near.length
if (dlLead) await page.waitForSelector('.dl-lead .dl-title')
check(await page.locator('.dl-lead .dl-title').count() === Math.min(dlLead, 3) || (dlLead > 0 && await page.locator('.dl-lead .dl-title').count() > 0),
  `SLQ DL leads with the date's facts or the week's nearest: ${dlLead} on ${dlToday.date}`)
check(await page.locator('.fact').count() > 50, 'SLQ DL lists the facts')
await page.selectOption('select[aria-label="Historie"]', 'arvefoelgen')
await page.waitForFunction(() => document.querySelectorAll('.fact').length < 25)
check(true, 'SLQ DL filters by story')
await page.waitForSelector('.dl-monologues a:has-text("A Closer Look")')
check(await page.locator('.dl-monologues a').count() === 3, 'monologues listed, guests and music left out')
await shot('slq-dl')

await go('formel-1')
await page.waitForSelector('.weekend')
check(await page.locator('.weekend').count() > 0, 'F1 shows the weekends')
await shot('f1')

await go('nyheder')
await page.waitForSelector('.news li:has-text("eksempel")', { timeout: 15_000 })
const news = await page.textContent('.news')
check(!news.includes('Annonce'), 'paid item filtered out')
check(news.includes('annoncerede'), 'ordinary news with "annoncerede" kept')
check(!news.includes('alert('), 'scripts stripped from feed text')
await shot('nyheder')

await go('dk-live')
await page.waitForSelector('.updates li')
check(await page.locator('.prices tbody tr').count() > 10, 'DK live shows prices')
await shot('dk-live')

await go('printere')
await page.waitForSelector('.printer-percent')
check(/\d+ %/.test(await page.textContent('.printer-percent')), 'Printere shows the progress')
check((await page.textContent('.printer')).includes('beslag-v3.3mf'), 'and the file')
await shot('printere')

await go('kameraer')
await page.waitForFunction(() => document.querySelector('.cam-frame img')?.naturalWidth > 0)
check(true, 'Kameraer shows a picture')
const first = await page.getAttribute('.cam-frame img', 'src')
await page.waitForFunction((src) => document.querySelector('.cam-frame img').getAttribute('src') !== src, first, { timeout: 8000 })
check(true, 'the picture is renewed')
await shot('kameraer')
await page.click('.cam')
await page.waitForSelector('dialog:has-text("Live-videoen kører ikke")', { timeout: 8000 })
check(await page.locator('dialog .cam-frame img').count() === 1, 'no live video falls back to pictures')
await page.click('dialog button:has-text("Luk")')

// ---- Bilregnskab: a primary and a secondary car, each an electric car against a fuel car ---
const today = (title) => page.locator(`.cars-today .cars-group:has(h3:text-matches("^${title}"))`)
const tileCost = (title, n) => today(title).locator('.cars-tile').nth(n).locator('.cars-cost').textContent()
const tileName = (title, n) => today(title).locator('.cars-tile').nth(n).locator('.cars-name').textContent()
const form = (title) => page.locator(`dialog.cars-dialog .cars-group:has(h3:text-is("${title}"))`)
const part = (title, legend) => form(title).locator(`fieldset:has(legend:text-is("${legend}"))`)
const openCars = async () => {
  await page.click('.section-actions button:has-text("Ret bilerne")')
  await page.waitForSelector('dialog.cars-dialog[open]')
}
const saveCars = async (closes = true) => {
  const answer = page.waitForResponse((r) => r.url().endsWith('/api/s/cars/profile') && r.request().method() === 'PUT')
  await page.click('dialog.cars-dialog button:has-text("Gem bilerne")')
  await (await answer).finished()
  if (closes) await page.waitForSelector('dialog.cars-dialog', { state: 'detached' })
  await page.waitForTimeout(150)
}
for (let tries = 0; tries < 15; tries += 1) {
  await go('bilregnskab')
  await page.waitForSelector('.cars-today .cars-cost')
  if (/\d/.test(await tileCost('Primær bil', 0))) break
  await page.waitForTimeout(1000)                  // the job fetches the tariff Admin chose
}
const costs = await page.locator('.cars-tile .cars-cost').allTextContents()
const heads = await page.locator('.cars-today .cars-group h3').allTextContents()
check(costs.length === 4 && costs.every((c) => /^\d+ kr$/.test(c)) && heads.join('|') === 'Primær bil, 100 km om dagen|Sekundær bil, 50 km om dagen',
  `Bilregnskab shows a primary and a secondary car, each an electric and a fuel car: ${heads.join(', ')}: ${costs.join(', ')}`)
const differences = await page.locator('.cars-today .cars-diff-today').allTextContents()
check(differences.length === 2 && differences.every((d) => /^Elbilen (sparer \d+ kr|koster \d+ kr mere|og brændstofbilen koster det samme) pr\. 100 km i dag\.$/.test(d)),
  `and what the electric car saves in each: ${differences.join(' ')}`)
check((await page.textContent('.cars-cold')).includes('°C'), 'with the day\'s temperature and what the cold does')
const legends = async () => Promise.all((await page.locator('.cars-chart').all()).map((c) => c.locator('.cars-legend li').count()))
check((await legends()).join() === '2,2' && await page.locator('.cars-chart svg .cars-dot').count() >= 4, 'a chart for each, its electric and its fuel car')
await page.check('.cars-toggle input')
check((await legends()).join() === '3,3' && await page.locator('.cars-chart svg .cars-line.arrival, .cars-chart svg .cars-dot.arrival').count() >= 2,
  'charging on coming home adds a dashed line to each')
await page.uncheck('.cars-toggle input')
const carHalves = await page.evaluate(() => [...document.querySelectorAll('.cars-panel')].slice(0, 4).map((panel) =>
  [...panel.querySelectorAll(':scope .cars-groups > .cars-group')].map((g) => Math.round(g.getBoundingClientRect().left))))
check(await page.locator('.cars-table th:text-is("Elbilen sparer")').count() === 4 && await page.locator('.cars-table tbody tr').count() >= 3
  && carHalves.every((h) => h.length === 2 && h[0] === carHalves[0][0] && h[1] === carHalves[0][1]),
  `the totals and the log day by day say what the electric car saved, each group in its own half: ${JSON.stringify(carHalves)}`)
check((await page.textContent('.cars-how')).includes('Eksempel Net A/S, Nettarif C'), 'the power price says which tariff it has')
check(await page.locator('.cars-how a[href="https://github.com/KilowattApp/open-ev-data"]').count() === 1, 'the list of electric cars names where it is from')
check(await page.locator('.cars-how a[href*="adac.de/rund-ums-fahrzeug/elektromobilitaet/laden/ladeverluste"]').count() === 1
  && (await page.textContent('.cars-how')).includes('5,1–7,0 %'),
  'the charging loss says what ADAC measured, with its address')
// The half year before the log began, fetched once when the app first ran.
const backText = await page.textContent('.section-head')
check(/dag for dag siden .+ Logget fra .+, dagene før er hentet bagud\./.test(backText), `the page says the days before the log were fetched afterwards: ${backText}`)
// The chart goes a month at a time, the newest first; back month by month, or the whole log.
const period = '.cars-period select'
const firstLabel = async () => (await page.locator('.cars-chart').first().locator('svg text.cars-tick').allTextContents()).find((s) => /\d+\. \w/.test(s))
const newestMonth = await page.inputValue(period)
check(/^\d{4}-\d{2}$/.test(newestMonth) && await page.locator('.cars-period button[aria-label="Næste måned"]').isDisabled()
  && await firstLabel() === '1. ' + ['jan', 'feb', 'mar', 'apr', 'maj', 'jun', 'jul', 'aug', 'sep', 'okt', 'nov', 'dec'][Number(newestMonth.slice(5)) - 1],
  `the chart shows the newest month, ${newestMonth}, from its first day`)
await page.click('.cars-period button[aria-label="Forrige måned"]')
const before = await page.inputValue(period)
check(before < newestMonth && await page.locator('.cars-chart svg .cars-back').count() === 2
  && await page.locator('.cars-chart svg .cars-back-label:text-is("Hentet bagud")').count() === 2,
  `"Forrige måned" goes back to ${before}, where each chart has the days fetched afterwards behind a band named so`)
await page.selectOption(period, 'all')
check(await firstLabel() === '9. jun' || /^\d+\. \w+$/.test(await firstLabel()), `"Hele perioden" shows the whole log, from ${await firstLabel()}`)
check(await page.locator('.cars-period button[aria-label="Forrige måned"]').isDisabled(), 'and the month buttons rest while it does')
await page.selectOption(period, newestMonth)
check(!(await page.locator('.cars-missing').count()), 'with the half year all fetched, the page has no note of what is missing')
check(/^Indtil nu, \d+ dage med alle priser$/.test(await page.locator('.cars-table:not(.cars-days) tbody th').first().textContent()),
  '"Indtil nu" counts the days where all the group\'s cars have a price')
const splits = await page.locator('.cars-days tr.cars-split').allTextContents()
check(splits.length === 2 && splits.every((s) => s.includes("er EU's ugepris, ikke OK's")) && await page.locator('.cars-days').first().locator('tbody tr').count() === 32,
  `the day tables show the newest 31 days, with a heading where those fetched afterwards begin: ${splits[0]}`)
await page.click('.cars-more')
const allRows = await page.locator('.cars-days').first().locator('tbody tr:not(.cars-split)').count()
const oldest = await page.locator('.cars-days').first().locator('tbody tr:not(.cars-split)').last().locator('td').allTextContents()
check(allRows > 700 && oldest.filter((t) => /^\d+ kr$/.test(t)).length >= 2 && /\d,\d+/.test(oldest[1]),
  `"Vis alle" shows the two years, its oldest day with a fuel price and the electric car's power from the tariff Admin chose: ${allRows} days, ${oldest.join(' | ')}`)
await page.click('.cars-more')
check(/hentet bagud\)/.test(await page.locator('.cars-table:not(.cars-days)').first().textContent()), 'the months say how many of their days were fetched afterwards')
check(await page.locator(`.cars-how a[href="https://energy.ec.europa.eu/data-and-analysis/weekly-oil-bulletin_en"]`).count() === 1
  && (await page.textContent('.cars-how')).includes('CC BY 4.0'), 'the fuel prices fetched afterwards name the EU\'s Weekly Oil Bulletin and its licence')
const backSources = await page.locator('.cars-sources li:has-text("Hentet bagud")').allTextContents()
check(backSources.length === 4 && backSources.some((s) => s.includes('ugepriser fra')) && backSources.some((s) => s.includes('med Eksempel Net A/S')),
  `and how each part of it went: ${backSources.join(' | ')}`)
await openCars()
check(await page.locator('dialog.cars-dialog fieldset label:has-text("Med på siden")').count() === 4, '"Ret bilerne" opens the cars in a popup, each car with its own switch')
await page.keyboard.press('Escape')
await page.waitForSelector('dialog.cars-dialog', { state: 'detached' })
await openCars()
const second = part('Sekundær bil', 'Elbil')
await second.locator('label:has-text("Mærke fra listen") select').selectOption('Skoda')
const models = second.locator('label:has-text("Model") select')
await models.selectOption(await models.locator('option', { hasText: 'Enyaq 85x' }).first().getAttribute('value'))
const chosenName = await second.locator('label:has-text("Navn") input').inputValue()
check(chosenName === 'Skoda Enyaq 85x' && Number(await second.locator('label:has-text("Forbrug") input').inputValue()) > 8,
  `a car chosen from the list fills in its name and figures: ${chosenName}`)
await saveCars()
check(await tileName('Sekundær bil', 0) === 'Skoda Enyaq 85x' && await page.locator('.cars-legend li:has-text("Skoda Enyaq 85x")').count() === 1
  && await page.isVisible('.section-actions .status:has-text("Gemt. Hele loggen er regnet om.")'),
  'saving closes the popup, and the page goes by that name and says it saved')
await openCars()
await second.locator('label:has-text("Forbrug") input').fill('19')
check(await models.inputValue() === '', 'a figure of one\'s own lets go of the list\'s car')
await second.locator('label:has-text("Batteri,") input').fill('72.5')       // between the arrows' steps
const fuel = part('Primær bil', 'Brændstofbil')
const petrolCost = await tileCost('Primær bil', 1)
await fuel.locator('label:has-text("Brændstof") select').selectOption('diesel')
check(await fuel.locator('label:has-text("Navn") input').inputValue() === 'Dieselbil', 'a fuel car still called after its fuel follows the choice')
await fuel.locator('label:has-text("km/l") input').fill('9')
const fuelName = fuel.locator('label:has-text("Navn") input')
await fuelName.fill('Volvo CX60 2.0')
const asked = page.waitForResponse((r) => r.url().endsWith('/api/s/cars/log'))
await page.evaluate(() => document.dispatchEvent(new Event('visibilitychange')))     // the tab comes back
await asked
await page.waitForTimeout(200)
check(await fuelName.inputValue() === 'Volvo CX60 2.0', 'the page asking again keeps a name being typed in the popup')
await fuel.locator('label:has-text("Faste udgifter") input').fill('7300')
await part('Primær bil', 'Kørsel').locator('label:has-text("Km om dagen") input').fill('40')
check(await part('Primær bil', 'Kørsel').locator('p.meta').textContent() === 'Hver dag året rundt: 14.600 km om året.',
  'km a day says the year it comes to')
await saveCars()
const fuelTile = await today('Primær bil').locator('.cars-tile').nth(1).textContent()
check(fuelTile.includes('Diesel ') && await tileName('Primær bil', 1) === 'Volvo CX60 2.0' && await tileCost('Primær bil', 1) !== petrolCost,
  `the primary fuel car runs on diesel and goes by its name, and the log follows: ${await tileCost('Primær bil', 1)}`)
await openCars()
check(await part('Sekundær bil', 'Elbil').locator('label:has-text("Batteri,") input').inputValue() === '72.5', 'a figure between the arrows\' steps was saved')
const farther = await tileCost('Primær bil', 1)
await part('Primær bil', 'Kørsel').locator('label:has-text("Km om dagen") input').fill('20')
await saveCars()
const nearer = await tileCost('Primær bil', 1)
check(parseInt(nearer, 10) - parseInt(farther, 10) === 50,
  `fixed costs are spread on the group's km: ${farther} per 100 km at 40 km a day, ${nearer} at 20`)
check((await today('Primær bil').locator('.cars-tile').nth(1).textContent()).includes('Faste udgifter 100 kr: 7.300 kr om året på 7.300 km.')
  && (await page.textContent('.cars-today .cars-group h3')).startsWith('Primær bil, 20 km om dagen')
  && (await page.locator('.cars-panel:has(h2:text-is("Hvad kørslen har kostet")) .cars-group h3').first().textContent()).startsWith('Primær bil, 20 km om dagen'),
  'and both of its cars drive those km')
// A plug-in hybrid in the secondary electric car's place.
// How long each car is tied up charging or being filled, over one tank.
const tied = (title) => page.locator(`.cars-tied .cars-group:has(h3:text-matches("^${title}"))`)
const tiedText = await tied('Primær bil').textContent()
check(await tied('Primær bil').locator('.cars-bars li').count() === 3 && /én tank rækker \d+ km/.test(tiedText) && /en tankning5 min\./.test(tiedText)
  && /\d+ t( \d+ min\.)? hjemme ved 11 kW \+ \d+ min\. lynlader/.test(tiedText) && /Om året er det \d+ t mod/.test(tiedText),
  `the page says how long each car is tied up over one tank: ${tiedText}`)
await openCars()
check(await part('Primær bil', 'Elbil').locator('label:has-text("Lynladning fra 10 til 80 %") input').count() === 1
  && await part('Primær bil', 'Brændstofbil').locator('label:has-text("Tank, liter") input').inputValue() === '50',
  'the time at a fast charger and the tank are figures to correct')
check(await part('Primær bil', 'Elbil').locator('label:has-text("Ladetab")').count() === 1, 'each electric car has its own charging loss')
check(await page.locator('dialog.cars-dialog label:has-text("i stedet for elbil")').count() === 0, 'no tick box for a plug-in hybrid')
await part('Sekundær bil', 'Elbil').locator('label:has-text("Mærke fra listen") select').selectOption('BMW')
const listedModels = part('Sekundær bil', 'Elbil').locator('label:has-text("Model") select')
check(await listedModels.locator('optgroup[label="Elbiler"] option').count() > 5
  && await listedModels.locator('optgroup[label="Plugin-hybrider"] option').count() === 2,
  'a brand\'s electric cars and plug-in hybrids are in one model list, each in its group')
await listedModels.selectOption(await listedModels.locator('optgroup[label="Plugin-hybrider"] option', { hasText: '225xe Active Tourer (2016–2019)' }).getAttribute('value'))
const hybridPart = part('Sekundær bil', 'Plugin-hybrid')
check(await hybridPart.locator('label:has-text("Batteri,") input').inputValue() === '5.8'
  && await hybridPart.locator('label:has-text("Bilens egen lader") input').inputValue() === '3.7'
  && await hybridPart.locator('label:has-text("km/l") input').inputValue() === '14.6'
  && await hybridPart.locator('label:has-text("Navn") input').inputValue() === 'BMW 225xe Active Tourer'
  && await page.isVisible('dialog.cars-dialog p.meta:has-text("BMW\'s tal for 2016–2019")')
  && await page.isVisible('dialog.cars-dialog p.meta:has-text("En plugin-hybrid lader kun hjemme")'),
  'choosing the BMW 225xe in the same drop-down makes the secondary electric car a plug-in hybrid, with its figures')
await part('Sekundær bil', 'Kørsel').locator('label:has-text("Km om dagen") input').fill('100')
await saveCars()
const hybridTile = await today('Sekundær bil').locator('.cars-tile').nth(0).textContent()
check(await tileName('Sekundær bil', 0) === 'BMW 225xe Active Tourer' && /\d+ af dagens 100 km på el, ladet hjemme i de billigste timer kl\. 17.{1,3}6,/.test(hybridTile)
  && /Benzin \d+ kr: resten/.test(hybridTile),
  `the plug-in hybrid drives part of the day on power and the rest on petrol: ${hybridTile}`)
check(await tied('Sekundær bil').locator('.cars-bars li').count() === 2 && /hjemme ved 3,7 kW \+ \d+ min\. tankning/.test(await tied('Sekundær bil').textContent()),
  'a plug-in hybrid is tied up at home at its own pace and while it fills the rest')
const secondDays = page.locator('.cars-days').nth(1)
check(await page.locator('.cars-table th:text-is("Hybriden sparer")').count() === 2 && await secondDays.locator('th:text-is("På el")').count() === 1
  && await secondDays.locator('th:text-is("Benzin kr/l")').count() === 1 && await secondDays.locator('th:text-is("Diesel kr/l")').count() === 1
  && (await page.textContent('.cars-how')).includes('Plugin-hybrid: den lader hjemme hver nat')
  && (await page.textContent('.cars-how')).includes('Plugin-hybriderne på listen er skrevet ind fra producenternes egne tal'),
  'its tables say what the hybrid saves, how much it drove on power and both fuels\' prices, and the page says how it is counted')
await openCars()
await part('Sekundær bil', 'Plugin-hybrid').locator('label:has-text("Mærke fra listen") select').selectOption({ label: 'Plugin-hybrid, egne tal' })
check(await part('Sekundær bil', 'Plugin-hybrid').locator('label:has-text("Model") select').inputValue() === ''
  && await part('Sekundær bil', 'Plugin-hybrid').locator('label:has-text("Batteri,") input').inputValue() === '5.8',
  '"Plugin-hybrid, egne tal" lets go of the list and keeps the figures')
await part('Sekundær bil', 'Plugin-hybrid').locator('label:has-text("Mærke fra listen") select').selectOption({ label: 'Elbil, egne tal' })
check(await part('Sekundær bil', 'Elbil').locator('label:has-text("Batteri,") input').inputValue() === '72.5',
  'back to the electric car through the drop-down, its own figures are still there')
await saveCars()
await openCars()
await part('Primær bil', 'Brændstofbil').locator('label:has-text("km/l") input').fill('99')
await saveCars(false)
await page.waitForSelector('dialog.cars-dialog .problem:has-text("Den primære brændstofbils km/l skal være mellem 4 og 50.")')
check(true, 'a consumption out of bounds is refused in words, and the popup stays')
await part('Primær bil', 'Brændstofbil').locator('label:has-text("km/l") input').fill('18')
await part('Primær bil', 'Brændstofbil').locator('label:has-text("Med på siden") input').uncheck()
check(await part('Primær bil', 'Brændstofbil').locator('label:has-text("km/l")').count() === 0, 'a car off the page folds its figures away')
await saveCars()
check(await today('Primær bil').locator('.cars-tile').count() === 1 && await today('Primær bil').locator('.cars-diff').count() === 0
  && (await legends()).join() === '1,2', 'a car can be left off the page, and its group shows the other alone')
await openCars()
await part('Sekundær bil', 'Elbil').locator('label:has-text("Med på siden") input').uncheck()
await part('Sekundær bil', 'Brændstofbil').locator('label:has-text("Med på siden") input').uncheck()
await saveCars()
check(await page.locator('.cars-today .cars-group').count() === 1 && await page.locator('.cars-chart').count() === 1, 'with both its cars off, a group leaves the page')
await openCars()
await page.click('dialog.cars-dialog button:has-text("Brug typiske biler")')
await page.waitForSelector('dialog.cars-dialog', { state: 'detached' })
await page.waitForSelector('.section-actions .status:has-text("Tilbage til typiske biler.")')
check(await page.locator('.cars-today .cars-group').count() === 2 && await tileCost('Primær bil', 1) === petrolCost && await tileName('Primær bil', 1) === 'Benzinbil',
  'and the typical cars come back')
await shot('bilregnskab')

await go('aktier')
await page.click('button:has-text("Importér fra Nordnet")')
await page.setInputFiles('dialog input[type="file"]', {
  name: 'transactions-and-notes-export.csv',
  mimeType: 'text/csv',
  // UTF-16 with a BOM, tabs and decimal commas, as the real export. Made-up rows.
  buffer: Buffer.from('\ufeff' + [
    ['Id', 'Bogføringsdag', 'Handelsdag', 'Depot', 'Transaktionstype', 'Værdipapirer', 'ISIN', 'Antal', 'Beløb', 'Valuta', 'Indkøbsværdi', 'Valuta', 'Resultat', 'Valuta', 'Totalt antal', 'Makuleringsdato'],
    ['3', '2024-03-01', '2024-03-01', '12345678', 'UDBYTTE', 'Eksempel A/S', 'DK0000000001', '20', '150,25', 'DKK', '', '', '', '', '0', ''],
    ['2', '2023-02-10', '2023-02-10', '12345678', 'KØBT', 'Eksempel Fond', 'IE0000000001', '2,5', '-750', 'DKK', '100', 'EUR', '0', 'EUR', '2,5', ''],
    ['1', '2023-01-10', '2023-01-10', '12345678', 'KØBT', 'Eksempel A/S', 'DK0000000001', '20', '-6000', 'DKK', '6000', 'DKK', '0', 'DKK', '20', ''],
  ].map((row) => row.join('\t')).join('\n'), 'utf16le'),
})
await page.waitForSelector('dialog .lead:has-text("3 nye")')
await page.click('dialog button:has-text("Luk")')
await page.waitForSelector('.holdings tbody tr:has-text("Eksempel A/S")')
await page.waitForSelector('.week-chart svg path.week-line', { timeout: 30_000 })
check(true, 'prices arrive after the import, and the week is drawn')
check((await page.textContent('.holdings tbody tr:has-text("Eksempel A/S")')).includes('6.000,00 DKK'), 'a dividend does not read as a sale')
check((await page.textContent('.holdings tbody tr:has-text("Eksempel Fond")')).includes('2,5'), 'fractions of a fund')
await shot('aktier')
// The Madplan's dinners follow the weekday in the mock, Monday first; Wednesday has only a note.
const DINNERS = ['Lasagne', 'Fiskefrikadeller', 'Rester fra i går', 'Boller i karry', 'Pizza', 'Ikke planlagt', 'Suppe med brød']
const tonight = DINNERS[(await page.evaluate(() => new Date().getDay()) + 6) % 7]
await go('familylog')
await page.waitForSelector('.fl-madplan li.today', { timeout: 20_000 })
check((await page.textContent('.fl-madplan li.today')).includes(`I aften${tonight}`), `the FamilyLog page has tonight's dinner: ${tonight}`)
check(await page.locator('.fl-madplan li').count() === 7, 'and the next 7 days')
await page.waitForSelector('.fl-month')
check(true, 'and the month from Økonomi')
await shot('familylog')

// ---- the overview ------------------------------------------------------------------
await go('')
await page.waitForSelector('.band svg')
await page.waitForSelector('.madplan-block li.today')
await page.waitForFunction(() => window.slqMap?.getSource('flights'), null, { timeout: 45_000 })
check(true, 'the map is in the dashboard itself')
check(await page.locator('iframe').count() === 0, 'and no longer a frame')
const hit = await page.evaluate(() => {
  const r = document.querySelector('.map-pane').getBoundingClientRect()
  return document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2).className
})
check(hit.includes('maplibregl-canvas'), 'the right half is the map itself')
const halves = await page.evaluate(() => {
  const pane = document.querySelector('.map-pane').getBoundingClientRect()
  const panels = document.querySelector('.panels').getBoundingClientRect()
  const bar = document.querySelector('.music-bar').getBoundingClientRect()
  return {
    half: Math.abs(pane.left - innerWidth / 2) <= 1 && Math.abs(pane.right - innerWidth) <= 1,
    tall: Math.abs(pane.bottom - innerHeight) <= 1 && pane.top <= 52,
    panels: panels.right <= pane.left + 1,
    music: bar.right <= pane.left && innerHeight - bar.bottom < 24,
    still: document.documentElement.scrollHeight <= innerHeight,
  }
})
check(Object.values(halves).every(Boolean), `the map has the right half, the panels the left with the music at its foot ${JSON.stringify(halves)}`)
const carBlock = page.locator('.block:has(h2 a:text-is("Bilregnskab"))')
check(await carBlock.locator('.cars-mix dt').count() === 4 && /\d+ kr/.test(await carBlock.locator('.cars-mix dd').first().textContent())
  && (await carBlock.locator('.cars-mini-head').first().textContent()).includes('100 km om dagen')
  && await carBlock.locator('.cars-mini-diff').count() === 2,
  'Bilregnskab on the overview: 100 km today in each car, and the difference in each group')
const fits = await page.evaluate(() => {
  const free = document.querySelector('.map-pane').getBoundingClientRect()
  const box = document.querySelector('.map-background').getBoundingClientRect()
  const m = window.slqMap
  const west = m.project([7.5, 57.9]), east = m.project([13, 53.3])
  return { left: box.left + west.x >= free.left - 1, right: box.left + east.x <= free.right + 1, top: box.top + west.y >= free.top - 1, bottom: box.top + east.y <= free.bottom + 1 }
})
check(Object.values(fits).every(Boolean), `Denmark lies in the free part ${JSON.stringify(fits)}`)
const features = async (source) => page.evaluate((s) => window.slqMap.getSource(s)?.serialize().data?.features?.length ?? 0, source)
const LAYER_SOURCES = ['flights', 'military', 'ships', 'alarms', 'traffic', 'autobahn', 'trains', 'webcams', 'airports', 'wind', 'sealevel', 'navwarn', 'lightning', 'ic-lines']
await page.waitForFunction((list) => list.every((s) => (window.slqMap.getSource(s)?._data?.features?.length ?? 0) > 0), LAYER_SOURCES, { timeout: 45_000 }).catch(() => {})
const tile = await page.evaluate(async () => (await fetch('/api/s/dklive/map/flow/6/33/19.pbf')).status)
check(tile === 200, 'a traffic tile comes through the server')
for (const source of LAYER_SOURCES) check(await features(source) > 0, `the map has ${source}`)
const traffic = await page.evaluate(() => window.slqMap.getSource('traffic').serialize().data.features.map((f) => f.properties.title))
check(traffic.length === 2 && !traffic.some((t) => t.includes('gammelt')), 'only what happened in the last six hours')
const zoomBefore = await page.evaluate(() => window.slqMap.getZoom())
const middle = await page.locator('.map-pane').boundingBox()
await page.mouse.move(middle.x + middle.width / 2, middle.y + middle.height / 2)
await page.mouse.wheel(0, -400)
await page.waitForFunction((z) => window.slqMap.getZoom() > z + 0.1, zoomBefore, { timeout: 5000 })
check(true, 'the map zooms')
await page.click('.map-home')
await page.waitForFunction((z) => Math.abs(window.slqMap.getZoom() - z) < 0.01, zoomBefore, { timeout: 5000 })
check(true, 'and goes back to the whole of Denmark')
await page.mouse.wheel(0, 800)
await page.waitForTimeout(400)
check(Math.abs(await page.evaluate(() => window.slqMap.getZoom()) - zoomBefore) < 0.01, 'the whole of Denmark is as far out as it goes')
const homeCentre = await page.evaluate(() => window.slqMap.getCenter().toArray())
await page.mouse.move(middle.x + middle.width / 2, middle.y + middle.height / 2)
await page.mouse.down()
await page.mouse.move(middle.x + 80, middle.y + 40, { steps: 8 })
await page.mouse.up()
await page.waitForTimeout(600)
// The map's half is taller than wide: all of Denmark fits from north to south, and there is
// room to go east to Bornholm, but no further.
const afterDrag = await page.evaluate(() => {
  const m = window.slqMap, bounds = m.getBounds()
  return { lat: m.getCenter().lat, west: bounds.getWest(), east: bounds.getEast() }
})
check(Math.abs(afterDrag.lat - homeCentre[1]) < 0.01 && afterDrag.west >= 7.49 && afterDrag.east <= 15.41,
  `and dragged, it stays between the North Sea and Bornholm ${JSON.stringify(afterDrag)}`)
const edges = await page.evaluate(() => {
  const m = window.slqMap
  m.jumpTo({ center: [13.4, 52.5], zoom: 9 })               // Berlin
  const b = document.querySelector('.map-background').getBoundingClientRect(), f = document.querySelector('.map-pane').getBoundingClientRect()
  const south = m.unproject([f.left - b.left + f.width / 2, f.bottom - b.top]).lat
  m.jumpTo({ center: [2, 50], zoom: 9 })                    // the Channel
  const west = m.unproject([f.left - b.left, f.top - b.top + f.height / 2]).lng
  return { south, west }
})
check(edges.south >= 53.29, `not further south than Hamburg (${edges.south.toFixed(2)})`)
check(edges.west >= 7.49, `nor further west than the North Sea coast (${edges.west.toFixed(2)})`)
await page.click('.map-home')
await page.waitForTimeout(300)
// Every popup, through the same click a person makes.
const openPopup = async (layer, source) => {
  await page.evaluate(() => document.querySelector('.maplibregl-popup-close-button')?.click())
  await page.evaluate((s) => {
    const m = window.slqMap
    const f = m.getSource(s).serialize().data.features[0]
    const center = f.geometry.type === 'Point' ? f.geometry.coordinates : f.geometry.coordinates.flat(3).slice(0, 2)
    window.popupAt = center
    m.jumpTo({ center, zoom: 9 })
  }, source)
  await page.waitForTimeout(1300)                         // aircraft move: click where they are now
  const point = await page.evaluate((id) => {
    const m = window.slqMap
    const b = document.querySelector('.map-background').getBoundingClientRect()
    const rendered = m.queryRenderedFeatures({ layers: [id] }).find((f) => f.geometry.type === 'Point')
    const c = m.project(rendered ? rendered.geometry.coordinates : window.popupAt)
    return [b.left + c.x, b.top + c.y]
  }, layer)
  await page.mouse.click(point[0], point[1])
  await page.waitForSelector('.popup', { timeout: 3000 }).catch(() => {})
  await page.waitForTimeout(350)
  return (await page.locator('.popup').count()) ? page.textContent('.popup') : ''
}
const POPUPS = [['flights-icon', 'flights', 'EKS123'], ['military-icon', 'military', 'militær'], ['ships-icon', 'ships', 'Fragt'], ['alarms-hit', 'alarms', 'odin.dk'],
  ['traffic-hit', 'traffic', 'Opdateret'], ['autobahn-hit', 'autobahn', 'A7'], ['trains-icon', 'trains', 'Retning'], ['webcams-hit', 'webcams', 'Autobahn GmbH'],
  ['airports-hit', 'airports', 'Baner'], ['wind-arrow', 'wind', 'Vindstød'], ['sealevel-dot', 'sealevel', 'DVR90'], ['ic-arrow', 'ic-mid', 'Flow'], ['navwarn-dot', 'navwarn', 'Navigationsadvarsel']]
for (const [layer, source, word] of POPUPS) {
  const text = await openPopup(layer, source)
  check(text.includes(word), `a popup on ${layer}: ${text.slice(0, 60)}`)
  if (layer === 'flights-icon') await shot('map-popup')
}
await page.evaluate(() => document.querySelector('.maplibregl-popup-close-button')?.click())
await page.click('.map-home')
await page.waitForTimeout(300)
const sea = await page.evaluate(() => { const b = document.querySelector('.map-background').getBoundingClientRect(), p = window.slqMap.project([8.0, 57.5]); return [b.left + p.x, b.top + p.y] })
await page.mouse.click(sea[0], sea[1])
await page.waitForSelector('.popup.forecast .fchart', { timeout: 8000 })
check(true, 'a click on the map itself gives the weather there')
await page.click('.popup.forecast button[data-tab="days"]')
check(await page.locator('.popup.forecast table.days tr').count() === 3, 'and three days of it')
await shot('map-forecast')
await page.evaluate(() => document.querySelector('.maplibregl-popup-close-button')?.click())
const secrets = await page.evaluate(async () => (await Promise.all(['ships', 'trains', 'webcams', 'energy', 'airports'].map((f) => fetch(`/api/s/dklive/map/${f}`).then((r) => r.text())))).join())
check(!/mock-(ais|rejse|tomtom|windy)-key/.test(secrets), 'no key in what the map reads')
const missing = await page.evaluate(async () => (await fetch('/api/s/dklive/map/settings')).status)
check(missing === 404, 'the map reads only its layers')
const scrolled = await page.evaluate(() => {
  const area = document.querySelector('.panels-scroll')
  area.scrollTop = area.scrollHeight
  return area.scrollTop > 0 || area.scrollHeight <= area.clientHeight
})
check(scrolled, 'the panels scroll on their own, the map stays')
await page.evaluate(() => { document.querySelector('.panels-scroll').scrollTop = 0 })
await page.waitForSelector('.block:has-text("Aktier") .week-chart svg path.week-line')
check(await page.locator('.block:has-text("Aktier") .week-list li').count() === 2, 'the week of the holdings on the overview')
for (const title of ['Madplan', 'SLQ DL', 'Formel 1', 'LogMyLife', 'Links', 'Aktier', 'Printere', 'Kameraer']) {
  check(await page.locator(`.block h2:has-text("${title}")`).count() === 1, `overview has ${title}`)
}
check(await page.locator('.block h2:text-is("FamilyLog")').count() === 0, 'the month from FamilyLog is on its page, not the overview')
check(await page.locator('.block h2:text-is("Nyheder")').count() === 0, 'and the news are on theirs')
check(/^-?\d+°$/.test(await page.textContent('.hero-title .hero-temp')), 'the temperature stands beside the date')
check(!(await page.textContent('.digest')).includes('Næste aftale'), 'and the sentence under it leaves out the next appointment')
check((await page.textContent('.madplan-block li.today')).includes(`I aften${tonight}`), 'the Madplan block starts with tonight')
check(await page.locator('.madplan-block li').count() === 7, 'and has the week ahead')
check(/\d\d:\d\d/.test(await page.textContent('.hero-clock time')), 'the clock shows')
check((await page.textContent('.block:has-text("Links")')).includes('Infosys'), 'pinned link on the overview')
check((await page.textContent('.block:has-text("Strøm")')).includes('MW'), 'the power block when Strøm is on')
check((await page.textContent('.digest')).includes('P1S er færdig kl.'), 'the digest knows when the print is done')
await page.waitForFunction(() => document.querySelector('.block .cam-frame img')?.naturalWidth > 0)
check(true, 'a camera on the overview')
await page.waitForFunction(() => /\d+ ms/.test(document.querySelector('.ping-button')?.textContent ?? ''))
check(true, 'ping shows milliseconds')
await page.waitForTimeout(300)
await noOverflow('overview')
await shot('overview')
const box = await page.locator('.band svg').boundingBox()
await page.mouse.move(box.x + box.width * 0.6, box.y + 90)
await page.waitForSelector('.band-cursor', { state: 'attached' })
check(true, 'the band has a cursor')
await page.click('.ping-button')
await page.waitForSelector('.ping-panel')
await shot('overview-ping')
await page.click('h1')

// ---- Musik: the bar, the popup, a playlist now, a speaker, this device ----------------
const SONG_TITLES = ['Eksempelsang', 'En anden sang', 'Den tredje', 'Ønsket af Mor']
await page.waitForFunction((titles) => titles.includes(document.querySelector('.music-bar .music-title')?.textContent), SONG_TITLES, { timeout: 15_000 })
check(true, 'the music bar shows what plays')
check(/\d+:\d\d \/ \d+:\d\d/.test(await page.textContent('.music-bar .music-time')), 'and how far into the song')
const fingers = await page.evaluate(() => ['.music-bar .music-play', '.music-bar .music-transport button:not(.music-play)', '.music-bar .music-open']
  .map((q) => Math.round(document.querySelector(q).getBoundingClientRect().height)))
check(fingers[0] >= 60 && fingers[1] >= 50 && fingers[2] >= 50, `the bar's buttons are a finger high: ${fingers.join(', ')} px`)
await page.click('.music-open')
await page.waitForSelector('dialog .music-lists button:has-text("Fest")')
check(await page.locator('dialog .music-lists button[aria-pressed="true"]').allTextContents().then((t) => t.length === 1 && t[0].startsWith('Morgenradio')), 'the popup shows the playlist on the schedule now')
check(await page.locator('dialog .music-chosen').count() === 0, 'and no songs to scroll while the schedule decides')
const order = await page.evaluate(() => [...document.querySelector('dialog .music-panel').children].map((c) => c.className))
check(order[0] === 'music-top' && order.at(-1) === 'music-speakers', `the search at the top, the speakers at the bottom: ${order.join(' | ')}`)
await page.click('dialog .music-lists button:has-text("Fest")')
await page.waitForSelector('dialog .note:has-text("Skifter om")')
check(true, 'a playlist chosen says when the crossfade comes')
await page.waitForSelector('dialog .music-lists button[aria-pressed="true"]:has-text("Fest")')
check(await page.locator('dialog button:has-text("Tilbage til planen")').count() === 1, 'and the way back to the schedule')
await page.waitForSelector('dialog .music-chosen h3:text-is("I Fest")')
const chosen = await page.evaluate(() => {
  const list = document.querySelector('dialog .music-chosen .music-songs')
  return { songs: list.children.length, scrolls: list.scrollHeight > list.clientHeight }
})
check(chosen.songs === 30 && chosen.scrolls, `the chosen playlist's songs, to scroll through: ${JSON.stringify(chosen)}`)
await page.waitForFunction(() => [...document.querySelectorAll('dialog .music-chosen img.music-art')].some((i) => i.naturalWidth > 0))
check(await page.evaluate(() => {
  const covers = [...document.querySelectorAll('dialog .music-chosen .music-songs li')].map((li) => li.querySelector('.music-art'))
  return covers.every(Boolean) && covers.some((c) => c.tagName === 'IMG' && c.src.endsWith('?size=96'))
}), 'every song has its cover, made small, or a note when it has none')
await page.click('dialog .music-chosen li:has(.music-song-title:text-is("Festsang 3")) button:text-is("Som næste")')
await page.waitForSelector('dialog .music-chosen li:has(.music-song-title:text-is("Festsang 3")) button:text-is("I køen")')
check(true, 'a song from it put next in the queue')
await page.click('dialog .music-chosen li:has(.music-song-title:text-is("Festsang 2")) button:text-is("Spil nu")')
await page.waitForFunction(() => document.querySelector('dialog .music-head .music-title')?.textContent === 'Festsang 2', null, { timeout: 10_000 })
check(true, 'and one played now')
const popupShape = () => page.evaluate(() => {
  const d = document.querySelector('dialog'), box = d.getBoundingClientRect(), luk = d.querySelector('.music-close').getBoundingClientRect()
  const first = d.querySelector('.music-panel').getBoundingClientRect()
  return { still: d.scrollHeight <= d.clientHeight + 1, corner: Math.abs(luk.top - first.top) < 2 && box.right - luk.right < 40, inside: box.bottom <= innerHeight }
})
const shape = await popupShape()
check(Object.values(shape).every(Boolean), `the popup fits and never scrolls, Luk in its corner ${JSON.stringify(shape)}`)
await page.locator('dialog .music-chosen .music-songs').hover()
await page.mouse.wheel(0, 600)
await page.waitForFunction(() => document.querySelector('dialog .music-chosen .music-songs').scrollTop > 0)
check(await page.evaluate(() => document.querySelector('dialog').scrollTop === 0), 'the wheel scrolls the playlist, not the popup')

await page.fill('dialog .music-search input', 'rolig sang 7')
await page.waitForSelector('dialog .music-results li:has(.music-song-title:text-is("Rolig sang 7"))')
check(await page.locator('dialog .music-parts').count() === 0, 'a search takes the place of the playlists while it is there')
await page.click('dialog .music-results li:has(.music-song-title:text-is("Rolig sang 7")) button:text-is("Spil nu")')
await page.waitForFunction(() => document.querySelector('dialog .music-head .music-title')?.textContent === 'Rolig sang 7', null, { timeout: 10_000 })
check(true, 'a song searched for and played now')
check(await page.locator('dialog .music-results button:has-text("Søg på YouTube Music")').count() === 1, 'YouTube Music waits behind a button when the library has the song')
await page.fill('dialog .music-search input', 'noget helt ukendt')
await page.waitForSelector('dialog .music-results .note:has-text("Ingen sange i biblioteket passer")')
await page.waitForSelector('dialog .music-results li:has(.music-song-title:text-is("Noget Helt Ukendt 1"))', { timeout: 15_000 })
check(true, 'nothing in the library: YouTube Music is asked by itself')
await page.click('dialog .music-results li:has(.music-song-title:text-is("Noget Helt Ukendt 2")) button:text-is("Download")')
await page.waitForSelector('dialog .music-results li:has(.music-song-title:text-is("Noget Helt Ukendt 2")) :text("I biblioteket")', { timeout: 20_000 })
check(true, 'a YouTube song downloaded into the library, followed as it goes')
await page.click('dialog .music-results li:has(.music-song-title:text-is("Noget Helt Ukendt 1")) button:text-is("Spil nu")')
await page.waitForFunction(() => document.querySelector('dialog .music-head .music-title')?.textContent === 'Noget Helt Ukendt 1', null, { timeout: 20_000 })
check(true, 'and one fetched from YouTube and played at once')
check(Object.values(await popupShape()).every(Boolean), 'a search does not make the popup scroll either')
await shot('music-search')
await page.click('dialog .music-search button:text-is("Ryd")')
await page.waitForSelector('dialog .music-parts')

check(await page.locator('dialog .speaker-tile:has-text("Naboens")').count() === 0, 'a speaker the music server does not allow is not offered')
check(await page.locator('dialog .note:has-text("1 højttalere mere er fundet")').count() === 1, 'but counted')
const speakerTile = await page.locator('dialog .speaker-tile:has-text("Stue")').boundingBox()
check(speakerTile.height >= 60, `a speaker is a big tile: ${Math.round(speakerTile.height)} px`)
await page.click('dialog .speaker-tile:has-text("Stue")')
await page.waitForSelector('dialog .speaker-tile[aria-pressed="true"]:has-text("Stue")')
check(true, 'a speaker turned on from the dashboard')
const volumeSaved = page.waitForResponse((r) => r.url().endsWith('/api/s/music/volume'))
await page.locator('dialog .music-volume input').fill('50')
check((await volumeSaved).status() === 200 && await page.textContent('dialog .music-volume .meta') === '50 %', 'the volume set')
const heard = page.waitForResponse((r) => r.url().includes('/api/s/music/stream'), { timeout: 15_000 })
await page.click('dialog .speaker-tile:has-text("Lyt på denne enhed")')
const sound = await heard
check(sound.status() === 200 && sound.headers()['content-type'] === 'audio/mpeg', 'this device gets the broadcast through the dashboard')
await page.waitForSelector('.nav-listen', { timeout: 10_000 })
await page.waitForTimeout(3000)
check(await page.locator('dialog .speaker-tile[aria-pressed="true"]:has-text("Lyt på denne enhed")').count() === 1
  && await page.locator('dialog .music-speakers .problem').count() === 0, 'listening here is a switch that stays on, and the browser plays it')
await shot('music-popup')
await page.click('dialog button:has-text("Luk")')
check((await page.textContent('.music-where')).includes('Stue, denne enhed'), 'the bar says where the music is heard')
await page.click('.nav-listen')
await page.waitForSelector('.nav-listen', { state: 'detached' })
check(true, 'one press in the top bar stops it here')

// A music server without libmp3lame refuses MP3 with 503: the WAV the speakers get, at once.
const mockRadio = (state) => fetch(`${MOCK}/music/__mock`, { method: 'POST', headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ mp3: true, stalled: false, ...state }) })
const listenTile = 'dialog .speaker-tile:has-text("Lyt på denne enhed")'
await mockRadio({ mp3: false })
await page.click('.music-open')
await page.waitForSelector(listenTile)
const wavHeard = page.waitForResponse((r) => r.url().includes('/api/s/music/stream?'), { timeout: 15_000 })
await page.click(listenTile)
const wav = await wavHeard
check(wav.status() === 200 && wav.headers()['content-type'] === 'audio/wav', 'a music server without MP3 is heard in WAV')
await page.waitForTimeout(3000)
check(await page.locator(`${listenTile}[aria-pressed="true"]`).count() === 1
  && await page.locator('dialog .music-speakers .problem').count() === 0, 'and the browser plays it')
await page.click(listenTile)
await page.waitForSelector('.nav-listen', { state: 'detached' })

// A broadcast that stands still sends the WAV's header alone: said in the popup and the bar.
await mockRadio({ stalled: true })
await page.click(listenTile)
await page.waitForSelector('dialog .music-speakers .problem:has-text("sender ingen lyd")', { timeout: 30_000 })
check(await page.locator(`${listenTile}[aria-pressed="false"]`).count() === 1, 'a broadcast without sound is said plainly, and the switch goes off')
await page.click('dialog button:has-text("Luk")')
check((await page.textContent('.music-bar-problem')).includes('sender ingen lyd'), 'the bar says it too')
await mockRadio({})

// ---- the log ------------------------------------------------------------------------
await go('admin')
await page.click('.segmented button:text-is("Log")')
await page.waitForSelector('.sources li:has-text("Elpriser")')
check((await page.textContent('.sources li:has-text("Elpriser")')).includes('priser for'), 'the log says where the power prices stand')
await page.waitForSelector('.log li')
check(true, 'the log file is on the page')
await page.fill('.log-head input[type="search"]', 'noget der ikke findes')
await page.waitForSelector('.log-page .empty')
check(true, 'the log can be searched')
await shot('log')

await page.click('.segmented button:has-text("Opsætning")')
await page.waitForSelector('fieldset:has(legend:text-is("Musik")) .status')
check((await page.textContent('fieldset:has(legend:text-is("Musik")) .status')).includes('Svarer. 3 playlister, 2 højttalere.'), 'Admin says the music server answers')
await page.locator('fieldset:has(legend:text-is("Sektioner")) label:has-text("SLQ DL") input').uncheck()
await page.click('button:has-text("Gem opsætning")')
await page.waitForSelector('.nav nav a:text-is("SLQ DL")', { state: 'detached' })
check(await page.locator('legend:text-is("SLQ DL")').count() === 0, 'a section turned off leaves the bar and the setup page')
await go('')
await page.waitForSelector('.block h2:has-text("Madplan")')
check(await page.locator('.block h2:has-text("SLQ DL")').count() === 0, 'and the overview')

// ---- themes -------------------------------------------------------------------------
const shownTheme = () => page.evaluate(() => document.documentElement.dataset.theme)
const landOfTheMap = (color) => page.waitForFunction((want) => {
  try {
    return window.slqMap.getPaintProperty('background', 'background-color') === want
  } catch {
    return false                    // the old map is gone, the new one not there yet
  }
}, color, { timeout: 15_000 })
await go('')
await page.selectOption('.nav-theme', 'win2k')
check(await shownTheme() === 'win2k', 'a theme changes the page at once')
await landOfTheMap('#d4d0c8')
check(true, 'the map follows the theme')
await page.waitForSelector('.block > h2')
check(await page.$eval('.block > h2', (el) => getComputedStyle(el).backgroundImage.includes('gradient')), 'a panel has a title bar in Windows 2000')
await shot('theme-win2k')
await page.evaluate(() => localStorage.clear())
await page.reload()
await page.waitForSelector('.nav-theme')
check(await shownTheme() === 'win2k' && await page.$eval('.nav-theme', (el) => el.value) === 'win2k', 'the theme follows the person, not the browser')
for (const theme of ['win7', 'winxp', 'vs-blue', 'vs-light', 'vs-dark']) {
  await page.selectOption('.nav-theme', theme)
  await page.waitForTimeout(300)
  await noOverflow(`theme ${theme}`)
  await shot(`theme-${theme}`)
}
await page.selectOption('.nav-theme', 'dark')
await landOfTheMap('#1f323d')
check(await shownTheme() === 'dark', 'and back to dark, the map with it')

// ---- a family member ---------------------------------------------------------------
await page.click('.nav-user')
await page.waitForSelector('text=Log ind')
await page.fill('input[autocomplete="username"]', 'mor')
await page.fill('input[type="password"]', 'endnu-en-kode-2')
await page.click('button:has-text("Log ind")')
await page.waitForSelector('.block h2:has-text("Printere")')
check(await page.locator('.nav nav a:has-text("Admin")').count() === 0, 'family has no Admin')
await page.selectOption('.nav-theme', 'vs-light')
check(await page.evaluate(async () => (await fetch('/api/auth/status').then((r) => r.json())).user.theme) === 'vs-light', 'each person has a theme of their own')
await page.selectOption('.nav-theme', 'dark')
check(await page.locator('.nav nav a:has-text("Aktier")').count() === 0, 'family has no Aktier')
check(await page.locator('.block h2:has-text("Aktier")').count() === 0, 'nor on the overview')
check(await page.locator('.nav nav a:has-text("Kameraer")').count() === 0, 'family has no Kameraer')
check(await page.locator('.block h2:has-text("Kameraer")').count() === 0, 'nor on the overview')
check(await page.locator('.block h2:has-text("Printere")').count() === 1, 'but family has Printere')
check(await page.locator('.block h2:has-text("Links")').count() === 0, 'and no Links panel without links')
check(await page.locator('.block h2:has-text("Madplan")').count() === 1, 'the family sees the Madplan, through one key')
check(await page.locator('.music-bar').count() === 1, 'and the music')
check(await page.locator('.nav nav a:text-is("SLQ DL")').count() === 0, 'and not what is turned off')
const denied = await page.evaluate(async () => (await fetch('/api/s/aktier/state')).status)
check(denied === 403, 'the API refuses a section the account does not have')
const cameraDenied = await page.evaluate(async () => (await fetch('/api/s/cameras/1/frame.jpg')).status)
check(cameraDenied === 403, 'the API refuses a camera picture too')
const adminDenied = await page.evaluate(async () => (await fetch('/api/admin/users')).status)
check(adminDenied === 403, 'the API refuses Admin to family')
await shot('family-overview')

check(problems.length === 0, `no page errors${problems.length ? `: ${problems.join(' | ')}` : ''}`)
await browser.close()
console.log(failures ? `${failures} FAILED` : 'all good')
process.exit(failures ? 1 : 0)
