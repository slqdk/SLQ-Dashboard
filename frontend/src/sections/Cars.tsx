import { Fragment, useEffect, useMemo, useRef, useState } from 'react'
import { api } from '../core/api'
import { cap, dayKey, fullDate, kr, localDate, monthName, one, shortDay, whole } from '../core/format'
import { usePoll } from '../core/usePoll'
import type { Car, CarDay, CarLog, CarMonth, CarProfile, CarSource, EvCatalogue, FuelType } from '../core/types'
import { useWidth } from '../core/useWidth'
import { Dialog, SectionHead } from './common'

const API = '/api/s/cars'
const REFRESH_SECONDS = 300
const ARRIVAL_KEY = 'slq-cars-arrival'
const OPEN_EV_DATA = 'https://github.com/KilowattApp/open-ev-data'
const WINTER_STUDY = 'https://www.inputmag.dk/saa-mange-kilometer-koster-vinterkulden-din-elbil/'
const OIL_BULLETIN = 'https://energy.ec.europa.eu/data-and-analysis/weekly-oil-bulletin_en'
const ADAC_LOSS = 'https://www.adac.de/rund-ums-fahrzeug/elektromobilitaet/laden/ladeverluste-elektroauto-studie/'
const UNKNOWN_FAST = 30         // minutes from 10 to 80 %, for a car whose own charging curve is not known
const SHOWN_DAYS = 31           // the day tables' newest days, until all are asked for
const FUEL_WORD: Record<FuelType, string> = { petrol: 'Benzin', diesel: 'Diesel' }
const FUEL_CAR: Record<FuelType, string> = { petrol: 'Benzinbil', diesel: 'Dieselbil' }

/** The two kinds of car, which keep their colours in both groups: each group's chart compares them. */
export type Colour = 'ev' | 'fuel'

/** A group: an electric car and a fuel car driven the same km a day, so the difference
 *  between the two is what the group shows. Each car is on the page or not. The electric car
 *  can be a plug-in hybrid, which runs on `hybridFuel` once its battery is used. */
export interface Group {
  n: 1 | 2
  title: string
  /** km a day, every day: the year is 365 of them. */
  kmDay: number
  ev: Car
  evArrival: Car
  fuel: Car
  evName: string
  fuelName: string
  fuelType: FuelType
  evOn: boolean
  fuelOn: boolean
  hybrid: boolean
  hybridFuel: FuelType
}

/** The groups with a car on the page: the primary, then the secondary. */
export function groupsOf(p: CarProfile): Group[] {
  const all: Group[] = [
    { n: 1, title: 'Primær bil', kmDay: p.kmDay, ev: 'ev', evArrival: 'evArrival', fuel: 'fuel',
      evName: p.evHybrid ? p.hybridName : p.evName, fuelName: p.fuelName, fuelType: p.fuelType, evOn: p.evOn,
      fuelOn: p.fuelOn, hybrid: p.evHybrid, hybridFuel: p.hybridFuel },
    { n: 2, title: 'Sekundær bil', kmDay: p.kmDay2, ev: 'ev2', evArrival: 'ev2Arrival', fuel: 'fuel2',
      evName: p.ev2Hybrid ? p.hybrid2Name : p.ev2Name, fuelName: p.fuel2Name, fuelType: p.fuel2Type, evOn: p.ev2On,
      fuelOn: p.fuel2On, hybrid: p.ev2Hybrid, hybridFuel: p.hybrid2Fuel },
  ]
  return all.filter((g) => g.evOn || g.fuelOn)
}

/** The group's electric car in a sentence: the electric car, or the plug-in hybrid. */
export const evWord = (g: { hybrid?: boolean }) => (g.hybrid ? 'Plugin-hybriden' : 'Elbilen')

/** km as typed: whole, or with its one decimal (41,1 km a day is 15,000 a year). */
export const kmText = (v: number) => (Number.isInteger(v) ? whole(v) : one(v))

/** The fuels a group's day table has a price for: its fuel car's, and its plug-in hybrid's. */
export function fuelsOf(g: Group): FuelType[] {
  const out: FuelType[] = g.fuelOn ? [g.fuelType] : []
  if (g.evOn && g.hybrid && !out.includes(g.hybridFuel)) out.push(g.hybridFuel)
  return out
}

/** Both of the group's cars are on the page, so there is a difference to show. */
export const compared = (g: Group) => g.evOn && g.fuelOn

export interface Line { car: Car; colour: Colour; arrival: boolean; name: string; short: string }

const shorten = (name: string, most: number) => (name.length > most ? `${name.slice(0, most - 1)}…` : name)

/** A group's lines in the order they are drawn and listed: the electric car, its charging at
 *  once on coming home at five when asked for (dashed, when the grid's tariff is at its
 *  highest), and the fuel car. */
export function linesFor(g: Group, arrival: boolean): Line[] {
  const line = (car: Car, colour: Colour, name: string, late = false): Line => ({
    car, colour, arrival: late, name: late ? `${name}, lader kl. 17` : name,
    short: late ? `${shorten(name, 10)} kl. 17` : shorten(name, 16),
  })
  return [
    ...(g.evOn ? [line(g.ev, 'ev', g.evName), ...(arrival ? [line(g.evArrival, 'ev', g.evName, true)] : [])] : []),
    ...(g.fuelOn ? [line(g.fuel, 'fuel', g.fuelName)] : []),
  ]
}

/** What the driving cost so far in each of the group's lines, at its km a day, over the days
 *  all of them have a price: a car without a price on a day would otherwise be compared on
 *  fewer days than the others. */
export function costSoFar(days: CarDay[], g: Group, lines: Line[]): { count: number; totals: Partial<Record<Car, number>> } {
  const common = days.filter((d) => lines.every((l) => d[l.car] != null))
  const totals: Partial<Record<Car, number>> = {}
  for (const l of lines) totals[l.car] = common.reduce((sum, d) => sum + (d[l.car] as number) * g.kmDay / 100, 0)
  return { count: common.length, totals }
}

/** The months of the log, oldest first, as YYYY-MM. */
export function monthsOf(days: CarDay[]): string[] {
  return [...new Set(days.map((d) => d.day.slice(0, 7)))].sort()
}

/** The first and last day of a month (YYYY-MM). */
export function monthSpan(month: string): [string, string] {
  const [y, m] = month.split('-').map(Number)
  return [`${month}-01`, dayKey(new Date(y, m, 0))]
}

/** Every day from `first` to `last`: the chart's axis, so a month has its whole width also
 *  before its last day has come. */
export function periodDays(first: string, last: string): string[] {
  const out: string[] = []
  const end = localDate(last)
  for (let d = localDate(first); d <= end; d = new Date(d.getFullYear(), d.getMonth(), d.getDate() + 1)) out.push(dayKey(d))
  return out
}

const monthTitle = (month: string) => {
  const date = localDate(`${month}-01`)
  return `${cap(monthName(date))} ${date.getFullYear()}`
}

/** What of the half year back is still missing, and why, for the top of the page; the tariff
 *  not chosen yet has a note of its own there. */
export function stillMissing(sources: CarSource[], tariff: string): CarSource[] {
  return sources.filter((s) => s.part && !s.ok && (s.part !== 'tariff' || !!tariff))
}

/** What the electric car saves on the fuel car: less than nothing when it costs more. */
export const saving = (fuel: number | null | undefined, ev: number | null | undefined) =>
  fuel == null || ev == null ? null : fuel - ev

/** The days where both cars of the group have a price. */
const bothKnown = (days: CarDay[], g: Group) => days.filter((d) => d[g.fuel] != null && d[g.ev] != null)

/** kr the electric car has saved so far at the group's km a day, over the days both are known. */
export function savedSoFar(days: CarDay[], g: Group): number | null {
  const both = bothKnown(days, g)
  if (!both.length) return null
  return both.reduce((sum, d) => sum + ((d[g.fuel] as number) - (d[g.ev] as number)) * g.kmDay / 100, 0)
}

/** kr a whole month saves at the month's average difference per 100 km. */
export function savedInMonth(days: CarDay[], month: string, g: Group): number | null {
  const both = bothKnown(days.filter((d) => d.day.startsWith(month)), g)
  if (!both.length) return null
  const average = both.reduce((sum, d) => sum + (d[g.fuel] as number) - (d[g.ev] as number), 0) / both.length
  return average * g.kmDay * 365 / 12 / 100
}

/** The difference per 100 km in words, from the electric car's side (`who`, the plug-in hybrid's
 *  when it is one); `when` ends it, as " i dag". */
export function savingWords(v: number | null, when = '', who = 'Elbilen'): string {
  if (v == null) return 'Forskellen kommer, når begge priser er hentet.'
  if (Math.abs(v) < 0.5) return `${who} og brændstofbilen koster det samme pr. 100 km${when}.`
  return v > 0 ? `${who} sparer ${whole(v)} kr pr. 100 km${when}.` : `${who} koster ${whole(-v)} kr mere pr. 100 km${when}.`
}

/** The stretches of the log that were fetched afterwards, each as its first and last day. */
export function fetchedAfterwards(days: CarDay[]): [string, string][] {
  const out: [string, string][] = []
  let first: string | null = null
  let last = ''
  for (const d of days) {
    if (d.backfilled) {
      first ??= d.day
      last = d.day
    } else if (first) {
      out.push([first, last])
      first = null
    }
  }
  if (first) out.push([first, last])
  return out
}

const dayCount = (n: number) => `${n} ${n === 1 ? 'dag' : 'dage'}`

/** How a month's days came: as they happened, fetched afterwards, or some of each. */
export function monthDays(m: CarMonth): string {
  const logged = m.days - m.backfilled
  if (!m.backfilled) return `${dayCount(m.days)} logget`
  if (!logged) return `${dayCount(m.days)} hentet bagud`
  return `${dayCount(logged)} logget, ${m.backfilled} hentet bagud`
}

const keyClass = (colour: Colour, arrival = false) => `car-key car-${colour}${arrival ? ' arrival' : ''}`

export function LineKey({ colour, arrival = false }: { colour: Colour; arrival?: boolean }) {
  return (
    <svg className={keyClass(colour, arrival)} width={22} height={10} aria-hidden="true">
      <line x1={1} x2={21} y1={5} y2={5} />
    </svg>
  )
}

const money = (v: number | null | undefined) => (v == null ? '–' : `${whole(v)} kr`)
const unit = (v: number | null | undefined) => (v == null ? '–' : kr(v))
const degrees = (v: number | null | undefined) => (v == null ? '–' : `${one(v)} °C`)
const percent = (share: number | null | undefined) => `${whole((share ?? 0) * 100)} %`
/** The day's power or fuel alone: the figure less the fixed costs in it. */
const energy = (total: number | null, fixed: number) => (total == null ? null : total - fixed)

/** Each run of known values in a series, as [position, value] pairs. A day without a price
 *  breaks the line rather than joining across it. */
export function runs(days: CarDay[], car: Car, at: (day: string) => number): [number, number][][] {
  const out: [number, number][][] = []
  let run: [number, number][] = []
  for (const d of days) {
    const v = d[car]
    if (v == null) {
      if (run.length) out.push(run)
      run = []
      continue
    }
    run.push([at(d.day), v])
  }
  if (run.length) out.push(run)
  return out
}

const DAY_MS = 86_400_000
const HEIGHT = 250
const LEFT = 44
const RIGHT = 24              // room for the last day's date; the names and figures are under the chart
const TOP = 14
const BOTTOM = 24

/** kr per 100 km, day by day, for one group over a period (a month, or the whole log): one line
 *  per car, from zero, on the axis both groups share in every period, so their charts can be set
 *  side by side and the months compared. */
function CostChart({ days, period, lines, top, title, label }: {
  days: CarDay[]; period: [string, string]; lines: Line[]; top: number; title: string; label: string
}) {
  const { ref, width } = useWidth(560)
  const [hover, setHover] = useState<number | null>(null)
  useEffect(() => setHover(null), [period[0], period[1]])
  const dates = periodDays(period[0], period[1])
  const first = localDate(period[0]).getTime()
  const span = dates.length - 1
  const plot = Math.max(120, width - LEFT - RIGHT)
  const at = (day: string) => Math.round((localDate(day).getTime() - first) / DAY_MS)
  const x = (position: number) => LEFT + (span ? (position / span) * plot : plot / 2)
  const step = top > 150 ? 50 : top > 60 ? 20 : 10
  const ticks = Array.from({ length: Math.floor(top / step) + 1 }, (_, i) => i * step)
  const y = (v: number) => TOP + (1 - v / top) * (HEIGHT - TOP - BOTTOM)
  const day = days[Math.min(hover ?? days.length - 1, days.length - 1)]
  const labelEvery = Math.max(1, Math.ceil(dates.length / Math.max(2, Math.floor(plot / 90))))
  const lastLabelled = (i: number) => i === span && span % labelEvery >= labelEvery / 2
  const halfDay = span ? plot / span / 2 : 0
  const afterwards = fetchedAfterwards(days)

  const move = (e: React.PointerEvent<SVGSVGElement>) => {
    const box = e.currentTarget.getBoundingClientRect()
    const position = ((e.clientX - box.left - LEFT) / plot) * span
    let best = 0
    days.forEach((d, i) => {
      if (Math.abs(at(d.day) - position) < Math.abs(at(days[best].day) - position)) best = i
    })
    setHover(best)
  }

  return (
    <div ref={ref} className="cars-chart">
      <ul className="cars-legend">
        {lines.map((l) => <li key={l.car}><LineKey colour={l.colour} arrival={l.arrival} />{l.name}</li>)}
      </ul>
      <svg width={width} height={HEIGHT} role="img" onPointerMove={move} onPointerLeave={() => setHover(null)}
        aria-label={`${title}: pris pr. 100 km dag for dag ${label}.`
          + afterwards.map(([first, last]) => ` Hentet bagud fra ${fullDate(localDate(first))} til ${fullDate(localDate(last))}.`).join('')
          + ' Tallene står i tabellerne herunder.'}>
        {afterwards.map(([first, last]) => {
          const left = Math.max(LEFT, x(at(first)) - halfDay)
          const right = Math.min(LEFT + plot, x(at(last)) + halfDay)
          return (
            <g key={first}>
              <rect x={left} y={TOP} width={Math.max(0, right - left)} height={HEIGHT - TOP - BOTTOM} className="cars-back" />
              {right - left > 100 && <text x={left + 8} y={HEIGHT - BOTTOM - 8} className="cars-back-label">Hentet bagud</text>}
            </g>
          )
        })}
        {ticks.map((t) => (
          <g key={t}>
            <line x1={LEFT} x2={LEFT + plot} y1={y(t)} y2={y(t)} className="cars-grid" />
            <text x={LEFT - 6} y={y(t) + 4} textAnchor="end" className="cars-tick">{whole(t)}</text>
          </g>
        ))}
        <text x={LEFT - 6} y={TOP - 2} textAnchor="end" className="cars-tick">kr</text>
        {dates.map((d, i) => (i % labelEvery === 0 || lastLabelled(i)) && (
          <text key={d} x={x(i)} y={HEIGHT - 6} textAnchor="middle" className="cars-tick">
            {shortDay(localDate(d)).replace(/^\S+\s/, '')}
          </text>
        ))}
        {hover != null && <line x1={x(at(day.day))} x2={x(at(day.day))} y1={TOP} y2={HEIGHT - BOTTOM} className="cars-cursor" />}
        {lines.map((l) => runs(days, l.car, at).map((run, n) => (
          run.length > 1
            ? <path key={`${l.car}${n}`} className={`cars-line ${keyClass(l.colour, l.arrival)}`}
                d={run.map(([p, v], i) => `${i ? 'L' : 'M'}${x(p).toFixed(1)} ${y(v).toFixed(1)}`).join('')} />
            : <circle key={`${l.car}${n}`} className={`cars-dot ${keyClass(l.colour, l.arrival)}`} cx={x(run[0][0])} cy={y(run[0][1])} r={4} />
        )))}
        {lines.map((l) => day[l.car] != null && (
          <circle key={l.car} className={`cars-dot ${keyClass(l.colour, l.arrival)}`} cx={x(at(day.day))} cy={y(day[l.car] as number)} r={4} />
        ))}
      </svg>
      <div className="cars-tip" aria-live="polite">
        <strong>{cap(shortDay(localDate(day.day)))}</strong>
        <span>{degrees(day.temp)}</span>
        {lines.map((l) => <span key={l.car}><LineKey colour={l.colour} arrival={l.arrival} />{l.short} {money(day[l.car])}</span>)}
        {day.backfilled && <span>Hentet bagud{day.fuelWeek ? ", brændstof som EU's ugepris" : ''}</span>}
      </div>
    </div>
  )
}

/** Hours as people say them: "5 min.", "1 t 19 min.", and whole hours from a hundred. */
export function duration(hours: number): string {
  if (hours >= 100) return `${whole(hours)} t`
  const minutes = Math.round(hours * 60)
  if (minutes < 1) return hours > 0 ? 'under 1 min.' : '0 min.'
  if (minutes < 60) return `${minutes} min.`
  return `${Math.floor(minutes / 60)} t${minutes % 60 ? ` ${minutes % 60} min.` : ''}`
}

const sentence = (text: string) => (text.endsWith('.') ? text : `${text}.`)

/** How long each of a group's cars is tied up charging or being filled, over one tank of its fuel
 *  car. One scale for both groups, as the charts have. */
function TiedUp({ log, groups }: { log: CarLog; groups: Group[] }) {
  const shown = groups.flatMap((g) => { const t = log.tiedUp.find((x) => x.n === g.n); return t ? [{ g, t }] : [] })
  if (!shown.length) return null
  const longest = Math.max(...shown.flatMap(({ t }) => [t.ev, t.fastOnly ?? 0, t.fuel]))
  const p = log.profile
  return (
    <section className="cars-panel cars-tied">
      <h2>Når bilen ikke er til rådighed</h2>
      <div className="cars-groups">
        {shown.map(({ g, t }) => {
          const away = g.hybrid ? 'tankning' : 'lynlader'
          const kw = g.hybrid ? Math.min(p.chargerKw, g.n === 1 ? p.hybridKw : p.hybrid2Kw) : p.chargerKw
          const parts = [t.home > 0 && `${duration(t.home)} hjemme ved ${kmText(kw)} kW`, t.away > 0 && `${duration(t.away)} ${away}`].filter(Boolean).join(' + ')
          const rows: { key: string; colour: Colour; name: string; how: string; hours: number }[] = [
            { key: 'fuel', colour: 'fuel', name: g.fuelName, how: 'en tankning', hours: t.fuel },
            { key: 'ev', colour: 'ev', name: g.evName, how: parts, hours: t.ev },
          ]
          if (t.fastOnly != null) rows.push({ key: 'fast', colour: 'ev', name: g.evName, how: 'hvis alt blev lynladet', hours: t.fastOnly })
          return (
            <section key={g.n} className="cars-group" aria-label={g.title}>
              <h3>{g.title}, én tank rækker {whole(t.km)} km</h3>
              <ul className="cars-bars">
                {rows.map((r) => (
                  <li key={r.key} className={`car-${r.colour}`}>
                    <span><b>{r.name}</b>, {r.how}</span>
                    <span className="cars-bar-time">{duration(r.hours)}</span>
                    <span className="cars-bar" style={{ width: `${r.hours / longest * 100}%` }} aria-hidden="true" />
                  </li>
                ))}
              </ul>
              <p className="meta">
                På {dayCount(Math.max(1, Math.round(t.days)))} er {evWord(g).toLowerCase()} optaget {duration(t.ev)} og brændstofbilen {sentence(duration(t.fuel))}
                {t.year && ` Om året er det ${duration(t.year.ev)} mod ${sentence(duration(t.year.fuel))}`}
                {t.home > 0 && ` Timerne hjemme ligger mellem kl. 17 og ${g.hybrid ? 6 : 7}.`}
              </p>
            </section>
          )
        })}
      </div>
      <p className="note">
        Tiden, hvor bilen lader eller bliver tanket, over de km brændstofbilen kører på én tank i dagens vejr. Kø, vejen til laderen og tiden, hvor bilen står fuldt opladet i stikket, er ikke med.
      </p>
    </section>
  )
}

/** What the car's fixed costs add to 100 km, and where that comes from: 365 days at the group's km a day. */
function FixedLine({ year, kmDay, per100 }: { year: number; kmDay: number; per100: number }) {
  return (
    <p className="meta">
      {year > 0 ? `Faste udgifter ${money(per100)}: ${whole(year)} kr om året på ${whole(kmDay * 365)} km.` : 'Ingen faste udgifter skrevet ind.'}
    </p>
  )
}

/** A plug-in hybrid's day: how much of the day's km it drove on power, charged at home at night,
 *  and the rest on its fuel. */
function HybridTile({ g, day, profile, fixed }: { g: Group; day: CarDay; profile: CarProfile; fixed: Record<Car, number> }) {
  const second = g.n === 2
  const share = second ? day.ev2Share : day.evShare
  const power = second ? day.ev2Power : day.evPower
  const fuel = second ? day.ev2Fuel : day.evFuel
  const smart = second ? day.el2Smart : day.elSmart
  const arrival = second ? day.el2Arrival : day.elArrival
  const range = second ? day.range2Km : day.rangeKm
  const chill = (second ? day.ev2Cold : day.evCold) ?? 0
  const mild = second ? profile.hybrid2Battery / profile.hybrid2Kwh * 100 : profile.hybridBattery / profile.hybridKwh * 100
  const kmL = second ? profile.hybrid2KmL : profile.hybridKmL
  const price = g.hybridFuel === 'petrol' ? day.petrolPrice : day.dieselPrice
  const all = share != null && share >= 1
  const onPower = share == null ? '–' : all ? `Alle dagens ${kmText(g.kmDay)} km` : `${whole(share * g.kmDay)} af dagens ${kmText(g.kmDay)} km`
  return (
    <div className="cars-tile">
      <p className="cars-name"><LineKey colour="ev" />{g.evName}</p>
      <p className="cars-cost">{money(day[g.ev])}</p>
      <p className="meta">
        Strøm {money(power)}: {onPower.charAt(0).toLowerCase() + onPower.slice(1)} på el, ladet hjemme i de billigste timer kl. 17&#8288;–&#8288;6, {unit(smart)} kr/kWh.
      </p>
      {share != null && !all && (
        <p className="meta">
          {FUEL_WORD[g.hybridFuel]} {money(fuel)}: resten, {unit(price)} kr/l, {one(kmL / (1 + day.fuelCold))} km/l i dag.
        </p>
      )}
      <p className="meta"><LineKey colour="ev" arrival />{money(day[g.evArrival])} ved hjemkomst kl. 17, {unit(arrival)} kr/kWh.</p>
      <FixedLine year={second ? profile.hybrid2Fixed : profile.hybridFixed} kmDay={g.kmDay} per100={fixed[g.ev]} />
      {range != null && (
        <p className="meta">
          {chill > 0.005
            ? `Kulden lægger ${percent(chill)} til strømmen: ${whole(range)} km på el, ${whole(mild)} km i mildt vejr.`
            : `${whole(range)} km på el på en opladning.`}
        </p>
      )}
    </div>
  )
}

function ElectricTile({ g, day, profile, fixed }: { g: Group; day: CarDay; profile: CarProfile; fixed: Record<Car, number> }) {
  if (g.hybrid) return <HybridTile g={g} day={day} profile={profile} fixed={fixed} />
  const second = g.n === 2
  const cost = day[g.ev]
  const smart = second ? day.el2Smart : day.elSmart
  const arrival = second ? day.el2Arrival : day.elArrival
  const range = second ? day.range2Km : day.rangeKm
  const chill = (second ? day.ev2Cold : day.evCold) ?? 0
  const mild = second ? profile.ev2Battery / profile.ev2Kwh * 100 : profile.evBattery / profile.evKwh * 100
  const home = profile.homeShare
  return (
    <div className="cars-tile">
      <p className="cars-name"><LineKey colour="ev" />{g.evName}</p>
      <p className="cars-cost">{money(cost)}</p>
      <p className="meta">
        Strøm {money(energy(cost, fixed[g.ev]))}: lader {home < 100 ? `${whole(home)} % hjemme ` : 'hjemme '}i de billigste timer, {unit(smart)} kr/kWh.
      </p>
      <p className="meta"><LineKey colour="ev" arrival />{money(day[g.evArrival])} ved hjemkomst kl. 17, {unit(arrival)} kr/kWh.</p>
      <FixedLine year={second ? profile.ev2Fixed : profile.evFixed} kmDay={g.kmDay} per100={fixed[g.ev]} />
      {range != null && (
        <p className="meta">
          {chill > 0.005
            ? `Kulden lægger ${percent(chill)} til forbruget: ${whole(range)} km på en opladning, ${whole(mild)} km i mildt vejr.`
            : `${whole(range)} km på en opladning.`}
        </p>
      )}
    </div>
  )
}

function FuelTile({ g, day, profile, fixed }: { g: Group; day: CarDay; profile: CarProfile; fixed: Record<Car, number> }) {
  const second = g.n === 2
  const kmL = second ? profile.fuel2KmL : profile.fuelKmL
  const price = g.fuelType === 'petrol' ? day.petrolPrice : day.dieselPrice
  return (
    <div className="cars-tile">
      <p className="cars-name"><LineKey colour="fuel" />{g.fuelName}</p>
      <p className="cars-cost">{money(day[g.fuel])}</p>
      <p className="meta">
        {FUEL_WORD[g.fuelType]} {money(energy(day[g.fuel], fixed[g.fuel]))}: {unit(price)} kr/l, {one(kmL / (1 + day.fuelCold))} km/l i dag.
      </p>
      <FixedLine year={second ? profile.fuel2Fixed : profile.fuelFixed} kmDay={g.kmDay} per100={fixed[g.fuel]} />
    </div>
  )
}

/** The point of a group: what the electric car saves on the fuel car, today and on average. */
function Difference({ g, day, days, since }: { g: Group; day: CarDay; days: CarDay[]; since: string | null }) {
  const both = bothKnown(days, g)
  const average = both.length > 1
    ? both.reduce((sum, d) => sum + (d[g.fuel] as number) - (d[g.ev] as number), 0) / both.length
    : null
  const today = saving(day[g.fuel], day[g.ev])
  return (
    <div className="cars-diff">
      <p className="cars-diff-today">{savingWords(today, ' i dag', evWord(g))}</p>
      {average != null && since && (
        <p className="meta">
          {Math.abs(average) < 0.5
            ? `I snit siden ${fullDate(localDate(since))} koster de det samme.`
            : `I snit siden ${fullDate(localDate(since))} ${average > 0 ? 'sparer' : 'koster'} ${evWord(g).toLowerCase()} ${whole(Math.abs(average))} kr`
              + `${average > 0 ? '' : ' mere'} pr. 100 km: ${whole(Math.abs(average) * g.kmDay * 365 / 100)} kr om året ved ${kmText(g.kmDay)} km om dagen.`}
        </p>
      )}
    </div>
  )
}

function Today({ log, day, groups }: { log: CarLog; day: CarDay; groups: Group[] }) {
  const fuels = groups.filter((g) => g.fuelOn).length
  const cold = day.temp == null
    ? 'Temperaturen er ikke hentet endnu.'
    : day.fuelCold > 0.005
      ? `${degrees(day.temp)} mellem kl. 6 og 18.${fuels ? ` ${fuels > 1 ? 'Brændstofbilerne' : 'Brændstofbilen'} bruger ${percent(day.fuelCold)} mere i kulden.` : ''}`
      : `${degrees(day.temp)} mellem kl. 6 og 18. Ingen kulde, der koster ekstra i dag.`
  return (
    <section className="cars-panel cars-today">
      <h2>{cap(shortDay(localDate(day.day)))}: pr. 100 km</h2>
      <div className="cars-groups">
        {groups.map((g) => (
          <section key={g.n} className="cars-group" aria-label={g.title}>
            <h3>{g.title}, {kmText(g.kmDay)} km om dagen</h3>
            <div className="cars-tiles">
              {g.evOn && <ElectricTile g={g} day={day} profile={log.profile} fixed={log.fixedPer100} />}
              {g.fuelOn && <FuelTile g={g} day={day} profile={log.profile} fixed={log.fixedPer100} />}
            </div>
            {compared(g) && <Difference g={g} day={day} days={log.days} since={log.since} />}
          </section>
        ))}
      </div>
      <p className="cars-cold">{cold}</p>
    </section>
  )
}

/** A group's columns in a table: each car, then what the electric car saved. */
function CarHeads({ g, arrival }: { g: Group; arrival: boolean }) {
  return (
    <>
      {linesFor(g, arrival).map((l) => <th key={l.car} scope="col"><LineKey colour={l.colour} arrival={l.arrival} />{l.short}</th>)}
      {compared(g) && <th scope="col" className="cars-saved">{g.hybrid ? 'Hybriden' : 'Elbilen'} sparer</th>}
    </>
  )
}

/** Each group's table in its own half of the page, under its tiles and its chart. */
function GroupTables({ groups, table }: { groups: Group[]; table: (g: Group) => React.ReactNode }) {
  return (
    <div className="cars-groups">
      {groups.map((g) => (
        <section key={g.n} className="cars-group" aria-label={g.title}>
          <h3>{g.title}, {kmText(g.kmDay)} km om dagen</h3>
          <div className="cars-scroll">{table(g)}</div>
        </section>
      ))}
    </div>
  )
}

function Totals({ log, groups, arrival }: { log: CarLog; groups: Group[]; arrival: boolean }) {
  return (
    <section className="cars-panel">
      <h2>Hvad kørslen har kostet</h2>
      <GroupTables groups={groups} table={(g) => (
        <table className="holdings cars-table">
          <thead>
            <tr>
              <th scope="col">Siden {log.since ? fullDate(localDate(log.since)) : ''}</th>
              <CarHeads g={g} arrival={arrival} />
            </tr>
          </thead>
          <tbody>
            {(() => {
              const lines = linesFor(g, arrival)
              const { count, totals } = costSoFar(log.days, g, lines)
              return (
                <tr>
                  <th scope="row">Indtil nu, {dayCount(count)} med alle priser</th>
                  {lines.map((l) => <td key={l.car}>{money(count ? totals[l.car] : null)}</td>)}
                  {compared(g) && <td className="cars-saved">{money(savedSoFar(log.days, g))}</td>}
                </tr>
              )
            })()}
            {log.months.map((m) => (
              <tr key={m.month}>
                <th scope="row">{cap(monthName(localDate(`${m.month}-01`)))}, en hel måned ({monthDays(m)})</th>
                {linesFor(g, arrival).map((l) => <td key={l.car}>{money(m[`${l.car}Month` as keyof typeof m] as number | null)}</td>)}
                {compared(g) && <td className="cars-saved">{money(savedInMonth(log.days, m.month, g))}</td>}
              </tr>
            ))}
          </tbody>
        </table>
      )} />
      <p className="note">
        Hver gruppe ved sine km om dagen, faste udgifter med. Indtil nu tæller de dage, hvor alle gruppens biler har en pris,
        så de sammenlignes på de samme dage. En hel måned er månedens gennemsnit pr. 100 km.
        Elbilen sparer er brændstofbilens pris minus elbilens, og hybriden sparer det samme for en plugin-hybrid, over de dage
        begge har en pris: et minus betyder, at elbilen eller hybriden koster mere.
      </p>
    </section>
  )
}

function DayTable({ days, groups, arrival }: { days: CarDay[]; groups: Group[]; arrival: boolean }) {
  const [all, setAll] = useState(false)
  const newest = [...days].reverse()
  const rows = all ? newest : newest.slice(0, SHOWN_DAYS)
  return (
    <section className="cars-panel">
      <h2>Dag for dag</h2>
      <GroupTables groups={groups} table={(g) => {
        const second = g.n === 2
        const fuels = fuelsOf(g)
        const share = g.evOn && g.hybrid
        const columns = 2 + fuels.length + Number(g.evOn) + Number(g.evOn && arrival) + Number(share)
          + linesFor(g, arrival).length + Number(compared(g))
        return (
          <table className="holdings cars-table cars-days">
            <thead>
              <tr>
                <th scope="col">Dag</th>
                <th scope="col">Temp. kl.&nbsp;6&#8288;–&#8288;18</th>
                {fuels.map((f) => <th key={f} scope="col">{FUEL_WORD[f]} kr/l</th>)}
                {g.evOn && <th scope="col">Strøm kr/kWh</th>}
                {g.evOn && arrival && <th scope="col">Kl. 17 kr/kWh</th>}
                {share && <th scope="col">På el</th>}
                <CarHeads g={g} arrival={arrival} />
              </tr>
            </thead>
            <tbody>
              {rows.map((d, i) => (
                <Fragment key={d.day}>
                  {d.backfilled && !rows[i - 1]?.backfilled && (
                    <tr className="cars-split">
                      <th colSpan={columns} scope="rowgroup">
                        Hentet bagud{fuels.length ? `: ${fuels.map((f) => FUEL_WORD[f].toLowerCase()).join(' og ')} er EU's ugepris, ikke OK's` : ''}
                      </th>
                    </tr>
                  )}
                  <tr>
                    <th scope="row">{cap(shortDay(localDate(d.day)))}</th>
                    <td>{degrees(d.temp)}</td>
                    {fuels.map((f) => <td key={f}>{unit(f === 'petrol' ? d.petrolPrice : d.dieselPrice)}</td>)}
                    {g.evOn && <td>{unit(second ? d.el2Smart : d.elSmart)}</td>}
                    {g.evOn && arrival && <td>{unit(second ? d.el2Arrival : d.elArrival)}</td>}
                    {share && <td>{(second ? d.ev2Share : d.evShare) == null ? '–' : percent(second ? d.ev2Share : d.evShare)}</td>}
                    {linesFor(g, arrival).map((l) => <td key={l.car}>{money(d[l.car])}</td>)}
                    {compared(g) && <td className="cars-saved">{money(saving(d[g.fuel], d[g.ev]))}</td>}
                  </tr>
                </Fragment>
              ))}
            </tbody>
          </table>
        )
      }} />
      {newest.length > SHOWN_DAYS && (
        <button type="button" className="cars-more" onClick={() => setAll(!all)}>
          {all ? `Vis kun de sidste ${SHOWN_DAYS} dage` : `Vis alle ${newest.length} dage`}
        </button>
      )}
      <p className="note">
        Kr. pr. 100 km med faste udgifter. Strøm er hvad en kWh kostede at lade gruppens elbil hjemme, med tariffer, afgift og moms.
        {groups.some((g) => g.evOn && g.hybrid) && ' På el er den del af dagens km, en plugin-hybrid kørte på el.'}
      </p>
    </section>
  )
}

type Form = Record<keyof CarProfile, string | boolean>
type Field = { key: keyof CarProfile; label: string; step?: string; text?: boolean }

const TEXT: (keyof CarProfile)[] = ['evName', 'evModel', 'fuelName', 'fuelType', 'ev2Name', 'ev2Model', 'fuel2Name', 'fuel2Type',
  'hybridName', 'hybridModel', 'hybridFuel', 'hybrid2Name', 'hybrid2Model', 'hybrid2Fuel']
const HOME: Field[] = [{ key: 'chargerKw', label: 'Ladeboks hjemme, kW', step: '0.1' }]
const REFUEL: Field[] = [{ key: 'refuelMin', label: 'En tankning, minutter', step: '1' }]
const AWAY: Field[] = [
  { key: 'homeShare', label: 'Elbilerne ladet hjemme, %', step: '5' },
  { key: 'publicPrice', label: 'Pris ude, kr/kWh med moms', step: '0.05' },
]
const NAME = 'Navn, fx mærke og model'
const LOSS = 'Ladetab, % af strømmen fra måleren'
const electric = (n: 'ev' | 'ev2'): Field[] => [
  { key: `${n}Name`, label: NAME, text: true },
  { key: `${n}Kwh`, label: 'Forbrug, kWh pr. 100 km i mildt vejr', step: '0.1' },
  { key: `${n}Battery`, label: 'Batteri, kWh man kan bruge', step: '1' },
  { key: `${n}Loss`, label: LOSS, step: '1' },
  { key: `${n}Fast`, label: 'Lynladning fra 10 til 80 %, minutter', step: '1' },
  { key: `${n}Fixed`, label: 'Faste udgifter, kr om året', step: '100' },
]
const hybridPower = (n: 'hybrid' | 'hybrid2'): Field[] => [
  { key: `${n}Name`, label: NAME, text: true },
  { key: `${n}Kwh`, label: 'Forbrug på el, kWh pr. 100 km i mildt vejr', step: '0.1' },
  { key: `${n}Battery`, label: 'Batteri, kWh man kan bruge', step: '0.5' },
  { key: `${n}Kw`, label: 'Bilens egen lader, kW', step: '0.1' },
  { key: `${n}Loss`, label: LOSS, step: '1' },
]
const hybridFuel = (n: 'hybrid' | 'hybrid2'): Field[] => [
  { key: `${n}KmL`, label: 'Kører, km/l når batteriet er brugt, i mildt vejr', step: '0.1' },
  { key: `${n}Fixed`, label: 'Faste udgifter, kr om året', step: '100' },
]
const fuelFigures = (n: 'fuel' | 'fuel2'): Field[] => [
  { key: `${n}KmL`, label: 'Kører, km/l i mildt vejr', step: '0.1' },
  { key: `${n}Tank`, label: 'Tank, liter', step: '1' },
  { key: `${n}Fixed`, label: 'Faste udgifter, kr om året', step: '100' },
]

const asForm = (p: CarProfile): Form =>
  Object.fromEntries(Object.entries(p).map(([k, v]) => [k, typeof v === 'boolean' ? v : String(v)])) as Form

const byName = (a: string, b: string) => a.localeCompare(b, 'da')

type ListedEv = EvCatalogue['cars'][number]
type ListedHybrid = EvCatalogue['hybrids'][number]
/** The drop-down's choices for a car that is not on the list, which say what kind it is. */
const OWN_EV = 'own:ev'
const OWN_HYBRID = 'own:hybrid'

/** Brand, then model, from one list of electric cars and plug-in hybrids: what is chosen decides
 *  which the group's electric car is (Søren: no tick box, the drop-down knows), and fills in its
 *  figures, which stay the person's to correct. A car not on the list is "Elbil, egne tal" or
 *  "Plugin-hybrid, egne tal", at the end of the brands. */
function EvPicker({ prefix, form, catalogue, onPick, onOwn }: {
  prefix: 'ev' | 'ev2'; form: Form; catalogue: EvCatalogue | null
  onPick: (car: ListedEv | ListedHybrid, hybrid: boolean) => void
  onOwn: (hybrid: boolean) => void
}) {
  const hybrid = Boolean(form[`${prefix}Hybrid`])
  const modelKey: keyof CarProfile = hybrid ? (prefix === 'ev' ? 'hybridModel' : 'hybrid2Model') : prefix === 'ev' ? 'evModel' : 'ev2Model'
  const id = String(form[modelKey])
  const chosen: ListedEv | ListedHybrid | undefined = hybrid
    ? catalogue?.hybrids.find((c) => c.id === id)
    : catalogue?.cars.find((c) => c.id === id)
  // The brand being looked through; until one is, the chosen car's, or what kind of car it is.
  const [browsing, setBrowsing] = useState<string | null>(null)
  useEffect(() => setBrowsing(null), [id, hybrid])
  const own = hybrid ? OWN_HYBRID : OWN_EV
  const brand = browsing ?? chosen?.brand ?? own
  const listed = !brand.startsWith('own:')
  const brands = useMemo(() => [...new Set([...(catalogue?.cars ?? []), ...(catalogue?.hybrids ?? [])].map((c) => c.brand))].sort(byName),
    [catalogue])
  const evs = listed ? (catalogue?.cars ?? []).filter((c) => c.brand === brand) : []
  const hybrids = listed ? (catalogue?.hybrids ?? []).filter((c) => c.brand === brand) : []
  const year = (c: { year: number | null; years?: string }) => (c.years ? ` (${c.years.replace('-', '–')})` : c.year ? ` (${c.year})` : '')
  const choose = (value: string) => {
    if (value === OWN_EV || value === OWN_HYBRID) {
      setBrowsing(null)
      onOwn(value === OWN_HYBRID)
    } else setBrowsing(value)
  }
  const pickModel = (value: string) => {
    const ev = evs.find((c) => c.id === value)
    if (ev) return onPick(ev, false)
    const plugIn = hybrids.find((c) => c.id === value)
    if (plugIn) onPick(plugIn, true)
  }
  return (
    <div className="cars-picker">
      <label>Mærke fra listen
        <select value={brand} onChange={(e) => choose(e.target.value)}>
          {!catalogue && <option value="" disabled>Listen hentes</option>}
          {brands.map((b) => <option key={b} value={b}>{b}</option>)}
          <optgroup label="Ikke på listen">
            <option value={OWN_EV}>Elbil, egne tal</option>
            <option value={OWN_HYBRID}>Plugin-hybrid, egne tal</option>
          </optgroup>
        </select>
      </label>
      <label>Model
        <select value={chosen?.brand === brand ? chosen.id : ''} disabled={!listed} onChange={(e) => pickModel(e.target.value)}>
          <option value="">{listed ? 'Vælg model' : 'Egne tal herunder'}</option>
          {!!evs.length && (
            <optgroup label="Elbiler">
              {evs.map((c) => <option key={c.id} value={c.id}>{c.model}{year(c)}, {one(c.battery)} kWh, {one(c.kwh)} kWh/100 km</option>)}
            </optgroup>
          )}
          {!!hybrids.length && (
            <optgroup label="Plugin-hybrider">
              {hybrids.map((c) => <option key={c.id} value={c.id}>{c.model}{year(c)}, {one(c.battery)} kWh, {one(c.kmL)} km/l</option>)}
            </optgroup>
          )}
        </select>
      </label>
      <p className="meta">
        {!chosen
          ? `Skriv ${hybrid ? 'plugin-hybridens' : 'elbilens'} egne tal herunder, eller vælg den på listen.`
          : 'note' in chosen && chosen.note
            ? `${chosen.note} Ret tallene, hvis du kender bilens egne.`
            : hybrid
              ? 'Fra producentens WLTP-tal, regnet om. Ret tallene, hvis du kender bilens egne.'
              : `Fra Open EV Data: forbruget er et gennemsnit fra virkelig kørsel.${'fast' in chosen && chosen.fast == null
                ? ` Bilens egen ladekurve kendes ikke, så lynladningen er sat til ${UNKNOWN_FAST} minutter.` : ''} Ret tallene, hvis du kender bilens egne.`}
      </p>
    </div>
  )
}

function Fields({ fields, form, set }: { fields: Field[]; form: Form; set: (key: keyof CarProfile, value: string) => void }) {
  return (
    <>
      {fields.map((f) => (
        <label key={f.key}>{f.label}
          {f.text
            ? <input type="text" maxLength={40} value={String(form[f.key])} onChange={(e) => set(f.key, e.target.value)} />
            : <input type="number" inputMode="decimal" step={f.step} min="0" value={String(form[f.key])}
                onChange={(e) => set(f.key, e.target.value)} />}
        </label>
      ))}
    </>
  )
}

function HeatPump({ name, form, set }: { name: keyof CarProfile; form: Form; set: (key: keyof CarProfile, value: boolean) => void }) {
  return (
    <label className="check">
      <input type="checkbox" checked={Boolean(form[name])} onChange={(e) => set(name, e.target.checked)} />
      Varmepumpe
    </label>
  )
}

/** A car on the page or not. Off, its figures are kept, and only left out. */
function OnPage({ name, form, set }: { name: keyof CarProfile; form: Form; set: (key: keyof CarProfile, value: boolean) => void }) {
  return (
    <label className="check">
      <input type="checkbox" checked={Boolean(form[name])} onChange={(e) => set(name, e.target.checked)} />
      Med på siden
    </label>
  )
}

/** One group in the form: its km a day, its electric car or plug-in hybrid, and its fuel car. */
function GroupFields({ n, form, set, catalogue, onPick, onOwn }: {
  n: 1 | 2; form: Form; catalogue: EvCatalogue | null
  set: (key: keyof CarProfile, value: string | boolean) => void
  onPick: (prefix: 'ev' | 'ev2') => (car: ListedEv | ListedHybrid, hybrid: boolean) => void
  onOwn: (prefix: 'ev' | 'ev2') => (hybrid: boolean) => void
}) {
  const ev = n === 1 ? 'ev' : 'ev2'
  const hybrid = n === 1 ? 'hybrid' : 'hybrid2'
  const fuel = n === 1 ? 'fuel' : 'fuel2'
  const km = n === 1 ? 'kmDay' : 'kmDay2'
  const evOn = Boolean(form[`${ev}On`])
  const isHybrid = Boolean(form[`${ev}Hybrid`])
  const fuelOn = Boolean(form[`${fuel}On`])
  const perDay = Number(String(form[km]).trim().replace(',', '.'))
  return (
    <section className="cars-group">
      <h3>{n === 1 ? 'Primær bil' : 'Sekundær bil'}</h3>
      <div className="cars-pair">
        <fieldset className="cars-km">
          <legend>Kørsel</legend>
          <Fields fields={[{ key: km, label: evOn && fuelOn ? 'Km om dagen, for begge biler' : 'Km om dagen', step: '1' }]} form={form} set={set} />
          <p className="meta">{perDay > 0 ? `Hver dag året rundt: ${whole(perDay * 365)} km om året.` : 'Hver dag året rundt.'}</p>
        </fieldset>
        <fieldset>
          <legend>{isHybrid ? 'Plugin-hybrid' : 'Elbil'}</legend>
          <OnPage name={`${ev}On`} form={form} set={set} />
          {evOn && (
            <>
              <EvPicker prefix={ev} form={form} catalogue={catalogue} onPick={onPick(ev)} onOwn={onOwn(ev)} />
              {isHybrid ? (
                <>
                  <Fields fields={hybridPower(hybrid)} form={form} set={set} />
                  <HeatPump name={`${hybrid}HeatPump`} form={form} set={set} />
                  <label>Brændstof, når batteriet er brugt
                    <select value={String(form[`${hybrid}Fuel`])} onChange={(e) => set(`${hybrid}Fuel`, e.target.value)}>
                      <option value="petrol">Benzin</option>
                      <option value="diesel">Diesel</option>
                    </select>
                  </label>
                  <Fields fields={hybridFuel(hybrid)} form={form} set={set} />
                </>
              ) : (
                <>
                  <Fields fields={electric(ev)} form={form} set={set} />
                  <HeatPump name={`${ev}HeatPump`} form={form} set={set} />
                </>
              )}
            </>
          )}
        </fieldset>
        <fieldset>
          <legend>Brændstofbil</legend>
          <OnPage name={`${fuel}On`} form={form} set={set} />
          {fuelOn && (
            <>
              <Fields fields={[{ key: `${fuel}Name`, label: NAME, text: true }]} form={form} set={set} />
              <label>Brændstof
                <select value={String(form[`${fuel}Type`])} onChange={(e) => set(`${fuel}Type`, e.target.value)}>
                  <option value="petrol">Benzin</option>
                  <option value="diesel">Diesel</option>
                </select>
              </label>
              <Fields fields={fuelFigures(fuel)} form={form} set={set} />
            </>
          )}
        </fieldset>
      </div>
    </section>
  )
}

/** The cars in a popup, so they are one click away however long the log grows. */
function CarDialog({ log, catalogue, onSaved, onClose }: {
  log: CarLog; catalogue: EvCatalogue | null; onSaved: (next: CarLog, said: string) => void; onClose: () => void
}) {
  const [form, setForm] = useState<Form>(() => asForm(log.profile))
  const [problem, setProblem] = useState('')
  // The page asks again every five minutes and when the tab comes back. The form takes the
  // saved cars only when they changed, so a name or a figure being typed is not lost.
  const shown = useRef(JSON.stringify(log.profile))
  useEffect(() => {
    const next = JSON.stringify(log.profile)
    if (next === shown.current) return
    shown.current = next
    setForm(asForm(log.profile))
  }, [log.profile])

  /** A changed consumption or battery is the person's own figure, not the list's. A fuel car
   *  still called after its fuel is called after the new one. */
  const set = (key: keyof CarProfile, value: string | boolean) => {
    const next = { ...form, [key]: value }
    for (const prefix of ['ev', 'ev2', 'hybrid', 'hybrid2'] as const) {
      if (key === `${prefix}Kwh` || key === `${prefix}Battery`) next[`${prefix}Model`] = ''
    }
    for (const prefix of ['fuel', 'fuel2'] as const) {
      const before = form[`${prefix}Type`] as FuelType
      if (key === `${prefix}Type` && form[`${prefix}Name`] === FUEL_CAR[before]) next[`${prefix}Name`] = FUEL_CAR[value as FuelType]
    }
    setForm(next)
  }
  /** A car chosen from the list: an electric car's figures, or a plug-in hybrid's, which makes
   *  the group's electric car its plug-in hybrid. The other kind's figures are kept. */
  const pick = (prefix: 'ev' | 'ev2') => (car: ListedEv | ListedHybrid, hybrid: boolean) => {
    const into = hybrid ? (prefix === 'ev' ? 'hybrid' : 'hybrid2') : prefix
    const extra = 'fuel' in car
      ? { [`${into}Fuel`]: car.fuel, [`${into}KmL`]: String(car.kmL), ...(car.kw ? { [`${into}Kw`]: String(car.kw) } : {}) }
      : { [`${into}Fast`]: String(car.fast ?? UNKNOWN_FAST) }
    setForm({ ...form, [`${prefix}Hybrid`]: hybrid, [`${into}Model`]: car.id, [`${into}Name`]: shorten(`${car.brand} ${car.model}`, 40),
      [`${into}Kwh`]: String(car.kwh), [`${into}Battery`]: String(car.battery), ...extra })
  }
  /** A car not on the list: its kind, with the figures it had. */
  const own = (prefix: 'ev' | 'ev2') => (hybrid: boolean) =>
    setForm({ ...form, [`${prefix}Hybrid`]: hybrid, [hybrid ? (prefix === 'ev' ? 'hybridModel' : 'hybrid2Model') : `${prefix}Model`]: '' })

  const save = async (e: React.FormEvent) => {
    e.preventDefault()
    // An empty field goes as it is, so the answer says what is missing rather than taking 0.
    const body: Record<string, number | boolean | string> = {}
    for (const [key, value] of Object.entries(form)) {
      const text = String(value).trim().replace(',', '.')
      body[key] = typeof value === 'boolean' || TEXT.includes(key as keyof CarProfile) || text === '' ? value : Number(text)
    }
    try {
      onSaved(await api<CarLog>(`${API}/profile`, { method: 'PUT', body }), 'Gemt. Hele loggen er regnet om.')
      onClose()
    } catch (exc) {
      setProblem(exc instanceof Error ? exc.message : 'Kunne ikke gemme.')
    }
  }
  const typical = async () => {
    onSaved(await api<CarLog>(`${API}/profile`, { method: 'DELETE' }), 'Tilbage til typiske biler.')
    onClose()
  }

  const anyEv = (['ev', 'ev2'] as const).some((e) => form[`${e}On`] && !form[`${e}Hybrid`])
  const anyHybrid = (['ev', 'ev2'] as const).some((e) => form[`${e}On`] && form[`${e}Hybrid`])
  return (
    <Dialog title="Dine biler" wide className="cars-dialog" onClose={onClose}>
      <p className="note">
        {log.customised ? 'Dine egne tal. ' : 'Typiske biler, til du retter dem til jeres egne. '}
        Hver person har sine egne. I hver gruppe kører elbilen og brændstofbilen de samme km om dagen, så forskellen er bilernes egen.
        Faste udgifter er ejerafgift, forsikring, service og dæk om året: de fordeles på gruppens km og ligger i prisen pr. 100 km.
        Forbruget af strøm er fra batteriet, som bilens computer viser det. Et WLTP-tal er målt fra stikkontakten og har ladetabet
        med, så sæt ladetabet til 0, hvis du skriver det ind.
      </p>
      {/* The steps are for the arrows only: 72.5 kWh or 4350 kr are fine, and the server says what is not. */}
      <form className="cars-form" onSubmit={save} noValidate>
        <div className="cars-groups">
          {([1, 2] as const).map((n) => (
            <GroupFields key={n} n={n} form={form} set={set} catalogue={catalogue} onPick={pick} onOwn={own} />
          ))}
        </div>
        <fieldset>
          <legend>Opladning og tankning</legend>
          <div className="cars-charging">
            <Fields fields={[...HOME, ...(anyEv ? AWAY : []), ...REFUEL]} form={form} set={set} />
          </div>
          {anyHybrid && (
            <p className="meta">
              En plugin-hybrid lader kun hjemme, i de billigste timer fra kl. 17 til 6, med sin egen lader eller ladeboksen,
              hvis den er langsommere.
            </p>
          )}
        </fieldset>
        <div className="dialog-actions">
          {log.customised && <button type="button" className="danger" onClick={() => void typical()}>Brug typiske biler</button>}
          {problem && <span className="problem">{problem}</span>}
          <button type="button" onClick={onClose}>Annullér</button>
          <button type="submit" className="primary">Gem bilerne</button>
        </div>
      </form>
    </Dialog>
  )
}

function HowItIsCounted({ log, catalogue }: { log: CarLog; catalogue: EvCatalogue | null }) {
  const markup = log.markup ? `, ${one(log.markup)} øre i tillæg til elselskabet` : ''
  const listed = catalogue?.updatedAt ? new Date(catalogue.updatedAt) : null
  const hybrids = groupsOf(log.profile).some((g) => g.evOn && g.hybrid)
  return (
    <section className="cars-panel cars-how">
      <h2>Sådan regnes det</h2>
      <ul>
        <li>
          Hver gruppe sammenligner en elbil og en brændstofbil, der kører de samme km om dagen, hver dag året rundt: den primære
          bil og, hvis den er med, den sekundære. Elbilen sparer er brændstofbilens pris minus elbilens. Gruppens elbil kan også
          være en plugin-hybrid.
        </li>
        <li>Benzin og diesel: OK&apos;s pumpepris, som er den samme på alle deres stationer, set hver time og regnet som dagens gennemsnit.</li>
        <li>
          Strøm: spotprisen time for time i {log.area}, plus {log.tariff || 'netselskabets tarif (vælges under Admin → Opsætning → Bilregnskab)'},
          Energinets net- og systemtarif og elafgiften{markup}, med moms. Smart opladning lader i de billigste timer mellem kl. 17 og 7,
          en plugin-hybrid mellem kl. 17 og 6. Ved hjemkomst lader bilen fra kl. 17, hvor nettariffen er højest. Hver bil lader til
          sine egne km om dagen.
        </li>
        <li>
          Ladetab: den del af strømmen fra måleren, der ikke når frem til batteriet, som{' '}
          <a href={ADAC_LOSS} target="_blank" rel="noopener noreferrer">ADAC</a> regner det. ADAC målte i august 2026 5,1–7,0 % ved en
          ladeboks på 11 kW, 8,0–12,8 % ved 4,1 kW og 12,7–24,2 % i en almindelig stikkontakt, med batteriet på 20–30 °C; i kulde går
          mere til at varme det. Hver bil har sit eget, som standard 10 % for en elbil og 14 % for en plugin-hybrid, der lader
          langsommere. Forbruget er fra batteriet: et WLTP-tal er målt fra stikkontakten og har tabet med.
        </li>
        {hybrids && (
          <li>
            Plugin-hybrid: den lader hjemme hver nat i de billigste timer fra kl. 17 til 6, med sin egen lader eller ladeboksen,
            hvis den er langsommere, og kører på el, til batteriet er brugt. Af gruppens km om dagen kører den sin rækkevidde på el
            og resten på benzin eller diesel, som bruger 6 % mere ved −5 °C som brændstofbilernes. Kulden giver den kortere rækkevidde
            på el, som en elbil. Hver dag er ens, så en lang tur, hvor den kører længere på brændstof, er ikke med.
          </li>
        )}
        <li>
          Kulde: en elbil kører kortere i koldt vejr, fordi den varmer kabinen op med batteriet, og et koldt batteri tager mindre strøm tilbage.
          Her følger den Recurrents undersøgelse af over 59.000 elbiler af 39 modeller
          (<a href={WINTER_STUDY} target="_blank" rel="noopener noreferrer">iNPUT, 7. december 2026</a>): i snit er 78 % af
          rækkevidden tilbage ved 0 °C og 69 % ved −7 °C. Med varmepumpe regnes 7 og 6 procentpoint mere, som for den samme
          Tesla Model S med og uden. Imellem og under går det i lige linjer, fra hele rækkevidden ved 15 °C og ned til −15 °C,
          og bilen bruger lige så meget mere strøm pr. km, som den mister af rækkevidden. Det er et gennemsnit: ved 0 °C havde
          en Tesla Model S med varmepumpe 90 % tilbage og den oprindelige Toyota bZ4X 70 %. Benzin og diesel varmer med
          motorens spildvarme og bruger 6 % mere ved −5 °C; det er et skøn.
        </li>
        <li>
          Når bilen ikke er til rådighed: hjemme er det strømmen fra måleren, ladetabet med, delt med ladeboksens kW; kan bilen
          ikke tage så meget, så skriv bilens egen effekt ved ladeboksen. Resten, som ikke lades hjemme, regnes lynladet fra 10 til
          80 % ad gangen. Minutterne til det er regnet ud fra bilens ladekurve i Open EV Data, ved en lader, der kan give alt, hvad
          bilen kan tage. Omkring halvdelen af bilerne har ingen kurve af deres egen dér og får {UNKNOWN_FAST} minutter, til de rettes. Et koldt
          batteri lader langsommere, og det er ikke med; kulden tæller kun som det større forbrug. En tankning på 5 minutter er et skøn.
          {hybrids && ' En plugin-hybrid lader hjemme og tanker resten, i samme tid pr. liter som brændstofbilen.'}
          {' '}Om året er regnet med temperaturerne for loggens seneste 365 dage.
        </li>
        <li>
          Faste udgifter fordeles på gruppens km om året, 365 dage med dens km om dagen, og ligger i prisen pr. 100 km hver dag:
          10.000 kr om året ved 100 km om dagen, 36.500 km, er 27 kr pr. 100 km. Jo flere km, jo mindre pr. km. I hvad kørslen har
          kostet tæller de én gang.
        </li>
        <li>
          Temperaturen er middel af timerne fra kl. 6 til 18 hjemme, når bilerne kører, fra Open-Meteo. For i dag er resten af
          dagen prognose; dagen efter er tallet endeligt.
        </li>
        {log.loggedSince && log.since && log.since < log.loggedSince && (
          <li>
            Dagene før {fullDate(localDate(log.loggedSince))} er hentet bagud, én gang: temperaturen time for time fra
            Open-Meteos arkiv, spotprisen fra Energi Data Service og tarifferne fra de samme tal som ellers. OK&apos;s pumpepriser
            findes kun for i dag, så benzin og diesel er dér EU-Kommissionens ugepris for Danmark fra
            {' '}<a href={OIL_BULLETIN} target="_blank" rel="noopener noreferrer">Weekly Oil Bulletin</a>: prisen om mandagen i
            hver uge, et landsgennemsnit med alle afgifter, regnet om fra euro med bulletinens kurs. Mellem to mandage går prisen i
            lige linje fra den ene til den næste, og dagene efter den nyeste bulletin venter på den næste. Det er ikke OK&apos;s
            egen pris: under kilderne herunder står, hvordan de to passede sammen den første mandag, begge har en pris.
            © Den Europæiske Union, CC BY 4.0.
          </li>
        )}
        <li>
          Listen over elbiler er fra <a href={OPEN_EV_DATA} target="_blank" rel="noopener noreferrer">Open EV Data ({OPEN_EV_DATA})</a>
          {listed && `, med data fra ${monthName(listed)} ${listed.getFullYear()}`}.
          Dens forbrug er et gennemsnit fra virkelig kørsel, så det kan ligge lidt over forbruget i mildt vejr. Den siger ikke, om
          det er målt fra batteriet eller stikkontakten; her regnes det fra batteriet. Den har ingen plugin-hybrider.
        </li>
        {!!catalogue?.hybrids.length && (
          <li>
            Plugin-hybriderne på listen er skrevet ind fra producenternes egne tal:{' '}
            {catalogue.hybrids.map((c, i) => (
              <Fragment key={c.id}>
                {i > 0 && ', '}
                {c.brand} {c.model}{c.years ? ` (${c.years.replace('-', '–')})` : ''}
                {(c.sources ?? []).map((url, n) => (
                  <Fragment key={url}> <a href={url} target="_blank" rel="noopener noreferrer">[{n + 1}]</a></Fragment>
                ))}
              </Fragment>
            ))}. Forbruget på el er batteriet, man kan bruge, over rækkevidden efter WLTP. Benzinen med tomt batteri er sjældent
            opgivet: den er regnet ud fra WLTP&apos;s vægtede CO2 og rækkevidden med WLTP&apos;s utility factor
            (EU-forordning 2017/1151) og EU-Kommissionens 22,78 og 26,31 hundrede gram CO2 pr. liter benzin og diesel.
          </li>
        )}
      </ul>
      {!!log.sources.length && (
        <ul className="cars-sources">
          {log.sources.map((s) => (
            <li key={s.name}><span className={`dot dot-${s.ok ? 'good' : 'slow'}`} aria-hidden="true" />{s.name}: {s.text}</li>
          ))}
        </ul>
      )}
    </section>
  )
}

function remembered(): boolean {
  try {
    return localStorage.getItem(ARRIVAL_KEY) === '1'
  } catch {
    return false
  }
}

export function Cars({ onAuthLost }: { onAuthLost: () => void }) {
  const { data, error } = usePoll<CarLog>(`${API}/log`, REFRESH_SECONDS, onAuthLost)
  const [log, setLog] = useState<CarLog | null>(null)
  const [arrival, setArrival] = useState(remembered)
  const [catalogue, setCatalogue] = useState<EvCatalogue | null>(null)
  const [editing, setEditing] = useState(false)
  const [notice, setNotice] = useState('')
  const [period, setPeriod] = useState<string | null>(null)      // a month, 'all', or null for the newest month
  useEffect(() => { if (data) setLog(data) }, [data])
  useEffect(() => {
    if (!notice) return undefined
    const gone = setTimeout(() => setNotice(''), 6000)
    return () => clearTimeout(gone)
  }, [notice])
  useEffect(() => { api<EvCatalogue>(`${API}/evs`).then(setCatalogue).catch(() => setCatalogue(null)) }, [])

  if (!log) return <main className="page">{error && <p className="problem">{error}</p>}</main>
  const newest = log.days[log.days.length - 1]
  const groups = groupsOf(log.profile)
  const showArrival = (on: boolean) => {
    setArrival(on)
    try { localStorage.setItem(ARRIVAL_KEY, on ? '1' : '0') } catch { /* the choice lasts this visit */ }
  }
  // One axis for both groups, so the two charts can be read against each other.
  const values = log.days.flatMap((d) => groups.flatMap((g) => linesFor(g, arrival).map((l) => d[l.car])))
  const top = Math.max(10, ...values.filter((v): v is number => v != null)) * 1.1
  const what = groups.length > 1 ? 'den primære og den sekundære bil' : groups[0]?.n === 2 ? 'den sekundære bil' : 'den primære bil'
  const electricWord = groups.some((g) => g.evOn && g.hybrid) ? 'en elbil eller plugin-hybrid' : 'en elbil'
  const text = `Hvad 100 km koster i ${electricWord} og en brændstofbil, for ${what}, dag for dag`
    + (log.since ? ` siden ${fullDate(localDate(log.since))}.` : '.')
    + (log.since && log.loggedSince && log.since < log.loggedSince
      ? ` Logget fra ${fullDate(localDate(log.loggedSince))}, dagene før er hentet bagud.` : '')
  // The chart's period: a month at a time, the newest at first, or the whole log.
  const months = monthsOf(log.days)
  const shown = period === 'all' ? 'all' : period && months.includes(period) ? period : months[months.length - 1]
  const at = months.indexOf(shown)
  const chartDays = shown === 'all' ? log.days : log.days.filter((d) => d.day.startsWith(shown))
  const span: [string, string] = shown === 'all' || !shown ? [log.days[0]?.day, log.days[log.days.length - 1]?.day] : monthSpan(shown)
  const spanText = shown === 'all' ? `siden ${log.since ? fullDate(localDate(log.since)) : ''}` : `i ${shown ? monthTitle(shown).toLowerCase() : ''}`
  const missing = stillMissing(log.sources, log.tariff)

  return (
    <main className="page cars-page">
      <SectionHead title="Bilregnskab" text={text}>
        {notice && <span className="status ok">{notice}</span>}
        <button type="button" onClick={() => setEditing(true)}>Ret bilerne</button>
      </SectionHead>
      {error && <p className="problem">{error}</p>}
      {!log.tariff && <p className="note">Strømprisen mangler netselskabets tarif. Den vælges under Admin → Opsætning → Bilregnskab.</p>}
      {!!missing.length && (
        <p className="note cars-missing">
          Det sidste halve år er ikke hentet helt endnu. {missing.map((s) => `${cap(s.name.replace(/^Hentet bagud: /, ''))}: ${s.text}.`).join(' ')}
          {missing.some((s) => s.part === 'spot') && ' Indtil da har elbilerne ingen pris de dage.'}
        </p>
      )}
      {!groups.length && <p className="empty">Ingen biler er med på siden. Vælg dem under Ret bilerne.</p>}
      {newest && groups.length ? (
        <>
          <Today log={log} day={newest} groups={groups} />
          <section className="cars-panel">
            <div className="cars-head">
              <h2>Pr. 100 km, dag for dag</h2>
              <div className="cars-period">
                <button type="button" aria-label="Forrige måned" disabled={shown === 'all' || at <= 0}
                  onClick={() => setPeriod(months[at - 1])}>‹</button>
                <select aria-label="Periode" value={shown} onChange={(e) => setPeriod(e.target.value)}>
                  {[...months].reverse().map((m) => <option key={m} value={m}>{monthTitle(m)}</option>)}
                  <option value="all">Hele perioden</option>
                </select>
                <button type="button" aria-label="Næste måned" disabled={shown === 'all' || at >= months.length - 1}
                  onClick={() => setPeriod(months[at + 1])}>›</button>
              </div>
              <label className="check cars-toggle">
                <input type="checkbox" checked={arrival} onChange={(e) => showArrival(e.target.checked)} />
                Vis også opladning ved hjemkomst kl. 17
              </label>
            </div>
            <div className="cars-groups">
              {groups.map((g) => (
                <section key={g.n} className="cars-group" aria-label={g.title}>
                  <h3>{g.title}</h3>
                  <CostChart days={chartDays} period={span} lines={linesFor(g, arrival)} top={top} title={g.title} label={spanText} />
                </section>
              ))}
            </div>
            {log.days.length < 2 && <p className="note">Graferne vokser med en dag ad gangen.</p>}
          </section>
          <TiedUp log={log} groups={groups} />
          <Totals log={log} groups={groups} arrival={arrival} />
          <DayTable days={log.days} groups={groups} arrival={arrival} />
        </>
      ) : !newest && <p className="empty">Loggen starter i dag. Den første dag kommer, når priserne er hentet.</p>}
      {editing && (
        <CarDialog log={log} catalogue={catalogue} onClose={() => setEditing(false)}
          onSaved={(next, said) => { setLog(next); setNotice(said) }} />
      )}
      <HowItIsCounted log={log} catalogue={catalogue} />
    </main>
  )
}
