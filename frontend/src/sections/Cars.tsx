import { useEffect, useMemo, useRef, useState } from 'react'
import { api } from '../core/api'
import { cap, fullDate, kr, localDate, monthName, one, shortDay, whole } from '../core/format'
import { usePoll } from '../core/usePoll'
import type { Car, CarDay, CarLog, CarProfile, EvCatalogue } from '../core/types'
import { useWidth } from '../core/useWidth'
import { SectionHead } from './common'

const API = '/api/s/cars'
const REFRESH_SECONDS = 300
const ARRIVAL_KEY = 'slq-cars-arrival'
const CARS_FORM = 'dine-biler'
const OPEN_EV_DATA = 'https://github.com/KilowattApp/open-ev-data'

/** The cars' colours, in the palette's order: the first electric car, the second, petrol, diesel. */
export type Colour = 'ev' | 'ev2' | 'petrol' | 'diesel'

export interface Line { car: Car; colour: Colour; arrival: boolean; name: string; short: string }

const shorten = (name: string, most: number) => (name.length > most ? `${name.slice(0, most - 1)}…` : name)

/** The lines in the order they are drawn and listed. An electric car charged at once on
 *  coming home at five, when the grid's tariff is at its highest, is its dashed line,
 *  shown when asked for. The second electric car only when it is switched on. */
export function linesFor(p: CarProfile, arrival: boolean): Line[] {
  const out: Line[] = []
  const add = (car: Car, colour: Colour, name: string, late = false) =>
    out.push({ car, colour, arrival: late, name: late ? `${name}, lader kl. 17` : name,
      short: late ? `${shorten(name, 10)} kl. 17` : shorten(name, 16) })
  add('ev', 'ev', p.evName)
  if (arrival) add('evArrival', 'ev', p.evName, true)
  if (p.ev2On) {
    add('ev2', 'ev2', p.ev2Name)
    if (arrival) add('ev2Arrival', 'ev2', p.ev2Name, true)
  }
  add('petrol', 'petrol', p.petrolName)
  add('diesel', 'diesel', p.dieselName)
  return out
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

const KM: Record<Car, keyof CarProfile> = {
  ev: 'evKm', evArrival: 'evKm', ev2: 'ev2Km', ev2Arrival: 'ev2Km', petrol: 'petrolKm', diesel: 'dieselKm',
}
const FIXED: Record<Car, keyof CarProfile> = {
  ev: 'evFixed', evArrival: 'evFixed', ev2: 'ev2Fixed', ev2Arrival: 'ev2Fixed', petrol: 'petrolFixed', diesel: 'dieselFixed',
}

/** What the car's fixed costs add to 100 km, and where that comes from. */
function FixedLine({ car, profile, per100 }: { car: Car; profile: CarProfile; per100: number }) {
  const year = Number(profile[FIXED[car]])
  return (
    <p className="meta">
      {year > 0
        ? `Faste udgifter ${money(per100)}: ${whole(year)} kr om året på ${whole(Number(profile[KM[car]]))} km.`
        : 'Ingen faste udgifter skrevet ind.'}
    </p>
  )
}

/** The day's power or fuel alone: the figure less the fixed costs in it. */
const energy = (total: number | null, fixed: number) => (total == null ? null : total - fixed)
const unit = (v: number | null | undefined) => (v == null ? '–' : kr(v))
const degrees = (v: number | null | undefined) => (v == null ? '–' : `${one(v)} °C`)
const percent = (share: number | null | undefined) => `${whole((share ?? 0) * 100)} %`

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

/** Labels at the lines' ends, moved apart until none overlaps. */
export function spread(ys: number[], gap: number): number[] {
  const order = ys.map((y, i) => [y, i]).sort((a, b) => a[0] - b[0])
  const placed: number[] = new Array(ys.length)
  let last = -Infinity
  for (const [y, i] of order) {
    const at = Math.max(y, last + gap)
    placed[i] = at
    last = at
  }
  return placed
}

const DAY_MS = 86_400_000
const HEIGHT = 250
const LEFT = 44
const RIGHT = 150
const TOP = 14
const BOTTOM = 24

/** kr per 100 km, day by day: one line per car, one axis, from zero. */
function CostChart({ days, lines }: { days: CarDay[]; lines: Line[] }) {
  const { ref, width } = useWidth(720)
  const [hover, setHover] = useState<number | null>(null)
  const first = localDate(days[0].day).getTime()
  const span = Math.max(1, Math.round((localDate(days[days.length - 1].day).getTime() - first) / DAY_MS))
  const plot = Math.max(120, width - LEFT - RIGHT)
  const at = (day: string) => Math.round((localDate(day).getTime() - first) / DAY_MS)
  const x = (position: number) => LEFT + (days.length === 1 ? plot / 2 : (position / span) * plot)
  const values = days.flatMap((d) => lines.map((l) => d[l.car]).filter((v): v is number => v != null))
  const top = Math.max(10, ...values) * 1.1
  const step = top > 150 ? 50 : top > 60 ? 20 : 10
  const ticks = Array.from({ length: Math.floor(top / step) + 1 }, (_, i) => i * step)
  const y = (v: number) => TOP + (1 - v / top) * (HEIGHT - TOP - BOTTOM)
  const day = days[hover ?? days.length - 1]
  const ends = lines.map((l) => {
    const last = [...days].reverse().find((d) => d[l.car] != null)
    return { ...l, value: last?.[l.car] ?? null, x: last ? x(at(last.day)) : 0 }
  }).filter((e) => e.value != null)
  const labelled = spread(ends.map((e) => y(e.value as number)), 15)
  const labelEvery = Math.max(1, Math.ceil(days.length / Math.max(2, Math.floor(plot / 90))))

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
        aria-label={`Pris pr. 100 km dag for dag siden ${fullDate(localDate(days[0].day))}. Tallene står i tabellen herunder.`}>
        {ticks.map((t) => (
          <g key={t}>
            <line x1={LEFT} x2={LEFT + plot} y1={y(t)} y2={y(t)} className="cars-grid" />
            <text x={LEFT - 6} y={y(t) + 4} textAnchor="end" className="cars-tick">{whole(t)}</text>
          </g>
        ))}
        <text x={LEFT - 6} y={TOP - 2} textAnchor="end" className="cars-tick">kr</text>
        {days.map((d, i) => (i % labelEvery === 0 || i === days.length - 1) && (
          <text key={d.day} x={x(at(d.day))} y={HEIGHT - 6} textAnchor="middle" className="cars-tick">
            {shortDay(localDate(d.day)).replace(/^\S+\s/, '')}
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
        {ends.map((e, i) => (
          <text key={e.car} x={e.x + 8} y={labelled[i] + 4} className="cars-end">{e.short} {whole(e.value as number)}</text>
        ))}
      </svg>
      <div className="cars-tip" aria-live="polite">
        <strong>{cap(shortDay(localDate(day.day)))}</strong>
        <span>{degrees(day.temp)}</span>
        {lines.map((l) => <span key={l.car}><LineKey colour={l.colour} arrival={l.arrival} />{l.short} {money(day[l.car])}</span>)}
      </div>
    </div>
  )
}

function ElectricTile({ day, profile, fixed, second }: { day: CarDay; profile: CarProfile; fixed: Record<Car, number>; second: boolean }) {
  const name = second ? profile.ev2Name : profile.evName
  const cost = second ? day.ev2 : day.ev
  const late = second ? day.ev2Arrival : day.evArrival
  const smart = second ? day.el2Smart : day.elSmart
  const arrival = second ? day.el2Arrival : day.elArrival
  const range = second ? day.range2Km : day.rangeKm
  const mild = second ? profile.ev2Battery / profile.ev2Kwh * 100 : profile.evBattery / profile.evKwh * 100
  const home = profile.homeShare
  const colour: Colour = second ? 'ev2' : 'ev'
  return (
    <div className="cars-tile">
      <p className="cars-name"><LineKey colour={colour} />{name}</p>
      <p className="cars-cost">{money(cost)}</p>
      <p className="meta">
        Strøm {money(energy(cost, fixed[colour]))}: lader {home < 100 ? `${whole(home)} % hjemme ` : 'hjemme '}i de billigste timer, {unit(smart)} kr/kWh.
      </p>
      <p className="meta"><LineKey colour={colour} arrival />{money(late)} ved hjemkomst kl. 17, {unit(arrival)} kr/kWh.</p>
      <FixedLine car={colour} profile={profile} per100={fixed[colour]} />
      {range != null && <p className="meta">Kører {whole(range)} km på en opladning, {whole(mild)} km i mildt vejr.</p>}
    </div>
  )
}

/** To the cars' names and figures, which sit under the log and move down a row a day.
 *  An address after # would be taken for a page, so it scrolls instead. */
function toCars() {
  const form = document.getElementById(CARS_FORM)
  if (!form) return
  const still = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  form.scrollIntoView({ behavior: still ? 'auto' : 'smooth', block: 'start' })
  form.focus({ preventScroll: true })
}

function Today({ day, profile, fixed }: { day: CarDay; profile: CarProfile; fixed: Record<Car, number> }) {
  const cold = day.temp == null
    ? 'Temperaturen er ikke hentet endnu.'
    : day.evCold > 0.005
      ? `${degrees(day.temp)}. Kulden får ${profile.evName} til at bruge ${percent(day.evCold)} mere`
        + (profile.ev2On ? ` og ${profile.ev2Name} til at bruge ${percent(day.ev2Cold)} mere` : '')
        + `. Benzin og diesel bruger ${percent(day.fuelCold)} mere.`
      : `${degrees(day.temp)}. Ingen kulde, der koster ekstra i dag.`
  return (
    <section className="cars-panel cars-today">
      <div className="cars-head">
        <h2>{cap(shortDay(localDate(day.day)))}: pr. 100 km</h2>
        <button type="button" className="link" onClick={toCars}>Ret navne og tal</button>
      </div>
      <div className="cars-tiles">
        <ElectricTile day={day} profile={profile} fixed={fixed} second={false} />
        {profile.ev2On && <ElectricTile day={day} profile={profile} fixed={fixed} second />}
        <div className="cars-tile">
          <p className="cars-name"><LineKey colour="petrol" />{profile.petrolName}</p>
          <p className="cars-cost">{money(day.petrol)}</p>
          <p className="meta">
            Benzin {money(energy(day.petrol, fixed.petrol))}: {unit(day.petrolPrice)} kr/l, {one(profile.petrolKmL / (1 + day.fuelCold))} km/l i dag.
          </p>
          <FixedLine car="petrol" profile={profile} per100={fixed.petrol} />
        </div>
        <div className="cars-tile">
          <p className="cars-name"><LineKey colour="diesel" />{profile.dieselName}</p>
          <p className="cars-cost">{money(day.diesel)}</p>
          <p className="meta">
            Diesel {money(energy(day.diesel, fixed.diesel))}: {unit(day.dieselPrice)} kr/l, {one(profile.dieselKmL / (1 + day.fuelCold))} km/l i dag.
          </p>
          <FixedLine car="diesel" profile={profile} per100={fixed.diesel} />
        </div>
      </div>
      <p className="cars-cold">{cold}</p>
    </section>
  )
}

function Totals({ log, lines }: { log: CarLog; lines: Line[] }) {
  return (
    <section className="cars-panel">
      <h2>Hvad kørslen har kostet</h2>
      <div className="cars-scroll">
        <table className="holdings cars-table">
          <thead>
            <tr>
              <th scope="col">Siden {log.since ? fullDate(localDate(log.since)) : ''}</th>
              {lines.map((l) => <th key={l.car} scope="col"><LineKey colour={l.colour} arrival={l.arrival} />{l.short}</th>)}
            </tr>
          </thead>
          <tbody>
            <tr>
              <th scope="row">Km om året</th>
              {lines.map((l) => <td key={l.car}>{whole(Number(log.profile[KM[l.car]]))}</td>)}
            </tr>
            <tr>
              <th scope="row">Indtil nu</th>
              {lines.map((l) => <td key={l.car}>{money(log.totals[l.car])}</td>)}
            </tr>
            {log.months.map((m) => (
              <tr key={m.month}>
                <th scope="row">{cap(monthName(localDate(`${m.month}-01`)))}, en hel måned ({m.days} {m.days === 1 ? 'dag' : 'dage'} logget)</th>
                {lines.map((l) => <td key={l.car}>{money(m[`${l.car}Month` as keyof typeof m] as number | null)}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="note">Hver bil ved sine egne km om året. En hel måned er månedens gennemsnit pr. 100 km, faste udgifter med.</p>
    </section>
  )
}

function DayTable({ days, lines }: { days: CarDay[]; lines: Line[] }) {
  return (
    <section className="cars-panel">
      <h2>Dag for dag</h2>
      <div className="cars-scroll">
        <table className="holdings cars-table">
          <thead>
            <tr>
              <th scope="col">Dag</th>
              <th scope="col">Temp.</th>
              <th scope="col">Benzin kr/l</th>
              <th scope="col">Diesel kr/l</th>
              <th scope="col">Strøm kr/kWh</th>
              <th scope="col">Kl. 17 kr/kWh</th>
              {lines.map((l) => <th key={l.car} scope="col"><LineKey colour={l.colour} arrival={l.arrival} />{l.short}</th>)}
            </tr>
          </thead>
          <tbody>
            {[...days].reverse().map((d) => (
              <tr key={d.day}>
                <th scope="row">{cap(shortDay(localDate(d.day)))}</th>
                <td>{degrees(d.temp)}</td>
                <td>{unit(d.petrolPrice)}</td>
                <td>{unit(d.dieselPrice)}</td>
                <td>{unit(d.elSmart)}</td>
                <td>{unit(d.elArrival)}</td>
                {lines.map((l) => <td key={l.car}>{money(d[l.car])}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="note">Kr. pr. 100 km med faste udgifter. Strøm er hvad en kWh kostede at lade hjemme, med tariffer, afgift og moms.</p>
    </section>
  )
}

type Form = Record<keyof CarProfile, string | boolean>
type Field = { key: keyof CarProfile; label: string; step?: string; text?: boolean }

const TEXT: (keyof CarProfile)[] = ['evName', 'evModel', 'ev2Name', 'ev2Model', 'petrolName', 'dieselName']
const CHARGING: Field[] = [
  { key: 'chargerKw', label: 'Ladeboks, kW', step: '0.1' },
  { key: 'chargeLoss', label: 'Ladetab, %', step: '1' },
  { key: 'homeShare', label: 'Ladet hjemme, %', step: '5' },
  { key: 'publicPrice', label: 'Pris ude, kr/kWh med moms', step: '0.05' },
]
const electric = (n: 'ev' | 'ev2'): Field[] => [
  { key: `${n}Name` as keyof CarProfile, label: 'Navn, fx mærke og model', text: true },
  { key: `${n}Km` as keyof CarProfile, label: 'Km om året', step: '500' },
  { key: `${n}Kwh` as keyof CarProfile, label: 'Forbrug, kWh pr. 100 km i mildt vejr', step: '0.1' },
  { key: `${n}Battery` as keyof CarProfile, label: 'Batteri, kWh man kan bruge', step: '1' },
  { key: `${n}Fixed` as keyof CarProfile, label: 'Faste udgifter, kr om året', step: '100' },
]
const FUEL = (n: 'petrol' | 'diesel'): Field[] => [
  { key: `${n}Name` as keyof CarProfile, label: 'Navn, fx mærke og model', text: true },
  { key: `${n}Km` as keyof CarProfile, label: 'Km om året', step: '500' },
  { key: `${n}KmL` as keyof CarProfile, label: 'Kører, km/l i mildt vejr', step: '0.1' },
  { key: `${n}Fixed` as keyof CarProfile, label: 'Faste udgifter, kr om året', step: '100' },
]

const asForm = (p: CarProfile): Form =>
  Object.fromEntries(Object.entries(p).map(([k, v]) => [k, typeof v === 'boolean' ? v : String(v)])) as Form

const byName = (a: string, b: string) => a.localeCompare(b, 'da')

/** Brand, then model, from Open EV Data's list: choosing one fills in the car's name, its
 *  consumption and its battery, which stay the person's to correct. */
function EvPicker({ prefix, form, catalogue, onPick }: {
  prefix: 'ev' | 'ev2'; form: Form; catalogue: EvCatalogue | null
  onPick: (car: EvCatalogue['cars'][number]) => void
}) {
  const id = String(form[`${prefix}Model`])
  const chosen = catalogue?.cars.find((c) => c.id === id)
  // The brand being looked through; until one is, the chosen car's.
  const [browsing, setBrowsing] = useState<string | null>(null)
  useEffect(() => setBrowsing(null), [id])
  const brand = browsing ?? chosen?.brand ?? ''
  const brands = useMemo(() => [...new Set((catalogue?.cars ?? []).map((c) => c.brand))].sort(byName), [catalogue])
  const models = (catalogue?.cars ?? []).filter((c) => c.brand === brand)
  return (
    <div className="cars-picker">
      <label>Mærke fra listen
        <select value={brand} disabled={!catalogue} onChange={(e) => setBrowsing(e.target.value)}>
          <option value="">{catalogue ? 'Vælg mærke' : 'Listen hentes'}</option>
          {brands.map((b) => <option key={b} value={b}>{b}</option>)}
        </select>
      </label>
      <label>Model
        <select value={chosen?.brand === brand ? chosen.id : ''} disabled={!brand}
          onChange={(e) => { const car = models.find((c) => c.id === e.target.value); if (car) onPick(car) }}>
          <option value="">{brand ? 'Vælg model' : 'Vælg et mærke først'}</option>
          {models.map((c) => (
            <option key={c.id} value={c.id}>{c.model}{c.year ? ` (${c.year})` : ''}, {one(c.battery)} kWh, {one(c.kwh)} kWh/100 km</option>
          ))}
        </select>
      </label>
      <p className="meta">
        {chosen
          ? 'Fra Open EV Data: forbruget er et gennemsnit fra virkelig kørsel. Ret tallene, hvis du kender bilens egne.'
          : 'Eller skriv bilens egne tal herunder.'}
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

function CarForm({ log, catalogue, onSaved }: { log: CarLog; catalogue: EvCatalogue | null; onSaved: (next: CarLog) => void }) {
  const [form, setForm] = useState<Form>(() => asForm(log.profile))
  const [problem, setProblem] = useState('')
  const [saved, setSaved] = useState('')
  // The page asks again every five minutes and when the tab comes back. The form takes the
  // saved cars only when they changed, so a name or a figure being typed is not lost.
  const shown = useRef(JSON.stringify(log.profile))
  useEffect(() => {
    const next = JSON.stringify(log.profile)
    if (next === shown.current) return
    shown.current = next
    setForm(asForm(log.profile))
  }, [log.profile])

  /** A changed consumption or battery is the person's own figure, not the list's. */
  const set = (key: keyof CarProfile, value: string | boolean) => {
    const next = { ...form, [key]: value }
    for (const prefix of ['ev', 'ev2'] as const) {
      if (key === `${prefix}Kwh` || key === `${prefix}Battery`) next[`${prefix}Model`] = ''
    }
    setForm(next)
  }
  const pick = (prefix: 'ev' | 'ev2') => (car: EvCatalogue['cars'][number]) =>
    setForm({ ...form, [`${prefix}Model`]: car.id, [`${prefix}Name`]: shorten(`${car.brand} ${car.model}`, 40),
      [`${prefix}Kwh`]: String(car.kwh), [`${prefix}Battery`]: String(car.battery) })

  const save = async (e: React.FormEvent) => {
    e.preventDefault()
    // An empty field goes as it is, so the answer says what is missing rather than taking 0.
    const body: Record<string, number | boolean | string> = {}
    for (const [key, value] of Object.entries(form)) {
      const text = String(value).trim().replace(',', '.')
      body[key] = typeof value === 'boolean' || TEXT.includes(key as keyof CarProfile) || text === '' ? value : Number(text)
    }
    try {
      onSaved(await api<CarLog>(`${API}/profile`, { method: 'PUT', body }))
      setProblem('')
      setSaved('Gemt. Hele loggen er regnet om.')
    } catch (exc) {
      setSaved('')
      setProblem(exc instanceof Error ? exc.message : 'Kunne ikke gemme.')
    }
  }
  const typical = async () => {
    onSaved(await api<CarLog>(`${API}/profile`, { method: 'DELETE' }))
    setProblem('')
    setSaved('Tilbage til typiske biler.')
  }

  return (
    <section className="cars-setup" id={CARS_FORM} tabIndex={-1}>
      <h2>Dine biler</h2>
      <p className="note">
        {log.customised ? 'Dine egne tal. ' : 'Typiske biler, til du retter dem til jeres egne. '}
        Hver person har sine egne. Faste udgifter er ejerafgift, forsikring, service og dæk om året: de fordeles på bilens egne km og ligger i prisen pr. 100 km.
      </p>
      {/* The steps are for the arrows only: 72.5 kWh or 4350 kr are fine, and the server says what is not. */}
      <form className="setup cars-form" onSubmit={save} noValidate>
        <fieldset>
          <legend>Opladning</legend>
          <Fields fields={CHARGING} form={form} set={set} />
        </fieldset>
        {(['ev', 'ev2'] as const).map((prefix) => (
          <fieldset key={prefix}>
            <legend>{prefix === 'ev' ? 'Elbil 1' : 'Elbil 2'}</legend>
            {prefix === 'ev2' && (
              <label className="check">
                <input type="checkbox" checked={Boolean(form.ev2On)} onChange={(e) => set('ev2On', e.target.checked)} />
                Med på grafen
              </label>
            )}
            {(prefix === 'ev' || form.ev2On) && (
              <>
                <EvPicker prefix={prefix} form={form} catalogue={catalogue} onPick={pick(prefix)} />
                <Fields fields={electric(prefix)} form={form} set={set} />
                <label className="check">
                  <input type="checkbox" checked={Boolean(form[`${prefix}HeatPump`])}
                    onChange={(e) => set(`${prefix}HeatPump`, e.target.checked)} />
                  Varmepumpe
                </label>
              </>
            )}
          </fieldset>
        ))}
        <div className="cars-fuel">
          <fieldset>
            <legend>Benzinbil</legend>
            <Fields fields={FUEL('petrol')} form={form} set={set} />
          </fieldset>
          <fieldset>
            <legend>Dieselbil</legend>
            <Fields fields={FUEL('diesel')} form={form} set={set} />
          </fieldset>
        </div>
        <div className="setup-actions">
          <button type="submit" className="primary">Gem bilerne</button>
          {log.customised && <button type="button" onClick={() => void typical()}>Brug typiske biler</button>}
          {saved && <span className="status ok">{saved}</span>}
          {problem && <span className="problem">{problem}</span>}
        </div>
      </form>
    </section>
  )
}

function HowItIsCounted({ log, catalogue }: { log: CarLog; catalogue: EvCatalogue | null }) {
  const markup = log.markup ? `, ${one(log.markup)} øre i tillæg til elselskabet` : ''
  const listed = catalogue?.updatedAt ? new Date(catalogue.updatedAt) : null
  return (
    <section className="cars-panel cars-how">
      <h2>Sådan regnes det</h2>
      <ul>
        <li>Benzin og diesel: OK&apos;s pumpepris, som er den samme på alle deres stationer, set hver time og regnet som dagens gennemsnit.</li>
        <li>
          Strøm: spotprisen time for time i {log.area}, plus {log.tariff || 'netselskabets tarif (vælges under Admin → Opsætning → Bilregnskab)'},
          Energinets net- og systemtarif og elafgiften{markup}, med moms. Smart opladning lader i de billigste timer mellem kl. 17 og 7.
          Ved hjemkomst lader bilen fra kl. 17, hvor nettariffen er højest.
        </li>
        <li>
          Kulde: en elbil kører kortere i koldt vejr, fordi den varmer kabinen op med batteriet, og et koldt batteri tager mindre strøm tilbage.
          Her bruger den op til 25 % mere ved −5 °C, 15 % med varmepumpe, regnet fra 15 °C og ned. FDM måler 20–30 % om vinteren.
          Benzin og diesel varmer med motorens spildvarme og bruger 6 % mere. Det er skøn, ikke målinger.
        </li>
        <li>
          Faste udgifter fordeles på bilens egne km om året og ligger i prisen pr. 100 km hver dag: 10.000 kr om året
          på 15.000 km er 67 kr pr. 100 km. Jo flere km, jo mindre pr. km. I hvad kørslen har kostet tæller de én gang.
        </li>
        <li>Temperaturen er døgnets middel hjemme, fra Open-Meteo.</li>
        <li>
          Listen over elbiler er fra <a href={OPEN_EV_DATA} target="_blank" rel="noopener noreferrer">Open EV Data ({OPEN_EV_DATA})</a>
          {listed && `, med data fra ${monthName(listed)} ${listed.getFullYear()}`}.
          Dens forbrug er et gennemsnit fra virkelig kørsel, så det kan ligge lidt over forbruget i mildt vejr.
        </li>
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
  useEffect(() => { if (data) setLog(data) }, [data])
  useEffect(() => { api<EvCatalogue>(`${API}/evs`).then(setCatalogue).catch(() => setCatalogue(null)) }, [])

  if (!log) return <main className="page">{error && <p className="problem">{error}</p>}</main>
  const newest = log.days[log.days.length - 1]
  const lines = linesFor(log.profile, arrival)
  const showArrival = (on: boolean) => {
    setArrival(on)
    try { localStorage.setItem(ARRIVAL_KEY, on ? '1' : '0') } catch { /* the choice lasts this visit */ }
  }
  const text = log.since
    ? `Hvad 100 km koster i elbilerne, en benzinbil og en dieselbil, dag for dag siden ${fullDate(localDate(log.since))}.`
    : 'Hvad 100 km koster i elbilerne, en benzinbil og en dieselbil, dag for dag.'

  return (
    <main className="page cars-page">
      <SectionHead title="Bilregnskab" text={text} />
      {error && <p className="problem">{error}</p>}
      {!log.tariff && <p className="note">Strømprisen mangler netselskabets tarif. Den vælges under Admin → Opsætning → Bilregnskab.</p>}
      {newest ? (
        <>
          <Today day={newest} profile={log.profile} fixed={log.fixedPer100} />
          <section className="cars-panel">
            <div className="cars-head">
              <h2>Pr. 100 km, dag for dag</h2>
              <label className="check cars-toggle">
                <input type="checkbox" checked={arrival} onChange={(e) => showArrival(e.target.checked)} />
                Vis også opladning ved hjemkomst kl. 17
              </label>
            </div>
            <CostChart days={log.days} lines={lines} />
            {log.days.length < 2 && <p className="note">Grafen vokser med en dag ad gangen.</p>}
          </section>
          <Totals log={log} lines={lines} />
          <DayTable days={log.days} lines={lines} />
        </>
      ) : <p className="empty">Loggen starter i dag. Den første dag kommer, når priserne er hentet.</p>}
      <CarForm log={log} catalogue={catalogue} onSaved={setLog} />
      <HowItIsCounted log={log} catalogue={catalogue} />
    </main>
  )
}
