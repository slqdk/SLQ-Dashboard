import { useEffect, useState } from 'react'
import { api } from '../core/api'
import { cap, fullDate, kr, localDate, monthName, one, shortDay, whole } from '../core/format'
import { usePoll } from '../core/usePoll'
import type { Car, CarDay, CarLog, CarProfile } from '../core/types'
import { useWidth } from '../core/useWidth'
import { SectionHead } from './common'

const API = '/api/s/cars'
const REFRESH_SECONDS = 300

/** The cars in the order they are drawn and listed. The electric car is drawn twice:
 *  charged in the cheapest hours, and charged at once on coming home at five, when the
 *  grid's tariff is at its highest. The second is its dashed line, in its colour. */
export const LINES: { car: Car; name: string; short: string }[] = [
  { car: 'ev', name: 'Elbil, smart opladning', short: 'Elbil' },
  { car: 'evArrival', name: 'Elbil, lader ved hjemkomst', short: 'Elbil kl. 17' },
  { car: 'petrol', name: 'Benzinbil', short: 'Benzin' },
  { car: 'diesel', name: 'Dieselbil', short: 'Diesel' },
]

const keyClass = (car: Car) => `car-key car-${car === 'evArrival' ? 'ev arrival' : car}`

export function LineKey({ car }: { car: Car }) {
  return (
    <svg className={keyClass(car)} width={22} height={10} aria-hidden="true">
      <line x1={1} x2={21} y1={5} y2={5} />
    </svg>
  )
}

const money = (v: number | null | undefined) => (v == null ? '–' : `${whole(v)} kr`)
const unit = (v: number | null | undefined) => (v == null ? '–' : kr(v))
const degrees = (v: number | null | undefined) => (v == null ? '–' : `${one(v)} °C`)
const percent = (share: number) => `${whole(share * 100)} %`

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

/** Labels at the lines' ends, moved apart until none overlaps: [index, y]. */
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
const HEIGHT = 240
const LEFT = 44
const RIGHT = 118
const TOP = 14
const BOTTOM = 24

/** kr per 100 km, day by day: one line per car, one axis, from zero. */
function CostChart({ days }: { days: CarDay[] }) {
  const { ref, width } = useWidth(720)
  const [hover, setHover] = useState<number | null>(null)
  const first = localDate(days[0].day).getTime()
  const span = Math.max(1, Math.round((localDate(days[days.length - 1].day).getTime() - first) / DAY_MS))
  const plot = Math.max(120, width - LEFT - RIGHT)
  const at = (day: string) => Math.round((localDate(day).getTime() - first) / DAY_MS)
  const x = (position: number) => LEFT + (days.length === 1 ? plot / 2 : (position / span) * plot)
  const values = days.flatMap((d) => LINES.map((l) => d[l.car]).filter((v): v is number => v != null))
  const top = Math.max(10, ...values) * 1.1
  const step = top > 150 ? 50 : top > 60 ? 20 : 10
  const ticks = Array.from({ length: Math.floor(top / step) + 1 }, (_, i) => i * step)
  const y = (v: number) => TOP + (1 - v / top) * (HEIGHT - TOP - BOTTOM)
  const shown = hover ?? days.length - 1
  const day = days[shown]
  const ends = LINES.map((l) => {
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
        {LINES.map((l) => <li key={l.car}><LineKey car={l.car} />{l.name}</li>)}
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
        {LINES.map((l) => runs(days, l.car, at).map((run, n) => (
          run.length > 1
            ? <path key={`${l.car}${n}`} className={`cars-line ${keyClass(l.car)}`}
                d={run.map(([p, v], i) => `${i ? 'L' : 'M'}${x(p).toFixed(1)} ${y(v).toFixed(1)}`).join('')} />
            : <circle key={`${l.car}${n}`} className={`cars-dot ${keyClass(l.car)}`} cx={x(run[0][0])} cy={y(run[0][1])} r={4} />
        )))}
        {LINES.map((l) => day[l.car] != null && (
          <circle key={l.car} className={`cars-dot ${keyClass(l.car)}`} cx={x(at(day.day))} cy={y(day[l.car] as number)} r={4} />
        ))}
        {ends.map((e, i) => (
          <text key={e.car} x={e.x + 8} y={labelled[i] + 4} className="cars-end">{e.short} {whole(e.value as number)}</text>
        ))}
      </svg>
      <div className="cars-tip" aria-live="polite">
        <strong>{cap(shortDay(localDate(day.day)))}</strong>
        <span>{degrees(day.temp)}</span>
        {LINES.map((l) => <span key={l.car}><LineKey car={l.car} />{l.short} {money(day[l.car])}</span>)}
      </div>
    </div>
  )
}

function Today({ day, profile, mild }: { day: CarDay; profile: CarProfile; mild: number }) {
  const home = profile.homeShare
  return (
    <section className="cars-panel cars-today">
      <h2>{cap(shortDay(localDate(day.day)))}: pr. 100 km</h2>
      <div className="cars-tiles">
        <div className="cars-tile">
          <p className="cars-name"><LineKey car="ev" />Elbil</p>
          <p className="cars-cost">{money(day.ev)}</p>
          <p className="meta">Lader {home < 100 ? `${whole(home)} % hjemme ` : 'hjemme '}i de billigste timer, {unit(day.elSmart)} kr/kWh.</p>
          <p className="meta"><LineKey car="evArrival" />{money(day.evArrival)}, hvis den lader ved hjemkomst kl. 17: {unit(day.elArrival)} kr/kWh.</p>
        </div>
        <div className="cars-tile">
          <p className="cars-name"><LineKey car="petrol" />Benzin</p>
          <p className="cars-cost">{money(day.petrol)}</p>
          <p className="meta">{unit(day.petrolPrice)} kr/l, {one(profile.petrolL * (1 + day.fuelCold))} l pr. 100 km i dag.</p>
        </div>
        <div className="cars-tile">
          <p className="cars-name"><LineKey car="diesel" />Diesel</p>
          <p className="cars-cost">{money(day.diesel)}</p>
          <p className="meta">{unit(day.dieselPrice)} kr/l, {one(profile.dieselL * (1 + day.fuelCold))} l pr. 100 km i dag.</p>
        </div>
      </div>
      <p className="cars-cold">
        {day.temp == null ? 'Temperaturen er ikke hentet endnu. ' : `${degrees(day.temp)}. `}
        {day.evCold > 0.005
          ? `Kulden får elbilen til at bruge ${percent(day.evCold)} mere og køre ${whole(day.rangeKm)} km på en opladning, mod ${whole(mild)} km i mildt vejr. Benzin og diesel bruger ${percent(day.fuelCold)} mere.`
          : `Elbilen kører ${whole(day.rangeKm)} km på en opladning.`}
      </p>
    </section>
  )
}

function Totals({ log }: { log: CarLog }) {
  const months = log.months
  return (
    <section className="cars-panel">
      <h2>Hvad kørslen har kostet</h2>
      <div className="cars-scroll">
      <table className="holdings cars-table">
        <thead>
          <tr>
            <th scope="col">Siden {log.since ? fullDate(localDate(log.since)) : ''}</th>
            {LINES.map((l) => <th key={l.car} scope="col"><LineKey car={l.car} />{l.short}</th>)}
          </tr>
        </thead>
        <tbody>
          <tr>
            <th scope="row">Indtil nu, ved {whole(log.profile.kmPerYear)} km om året</th>
            {LINES.map((l) => <td key={l.car}>{money(log.totals[l.car])}</td>)}
          </tr>
          {months.map((m) => (
            <tr key={m.month}>
              <th scope="row">{cap(monthName(localDate(`${m.month}-01`)))}, en hel måned ({m.days} {m.days === 1 ? 'dag' : 'dage'} logget)</th>
              {LINES.map((l) => <td key={l.car}>{money(m[`${l.car}Month` as keyof typeof m] as number | null)}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
      </div>
      <p className="note">En hel måned regnes med månedens gennemsnit pr. 100 km og dine faste udgifter.</p>
    </section>
  )
}

function DayTable({ days }: { days: CarDay[] }) {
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
              {LINES.map((l) => <th key={l.car} scope="col"><LineKey car={l.car} />{l.short}</th>)}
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
                {LINES.map((l) => <td key={l.car}>{money(d[l.car])}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="note">Kr. pr. 100 km. Strøm er hvad en kWh kostede at lade hjemme, med tariffer, afgift og moms.</p>
    </section>
  )
}

type Form = Record<keyof CarProfile, string | boolean>

const FIELDS: { group: string; fields: { key: keyof CarProfile; label: string; step: string }[] }[] = [
  { group: 'Kørsel', fields: [{ key: 'kmPerYear', label: 'Km om året', step: '500' }] },
  {
    group: 'Elbil', fields: [
      { key: 'evKwh', label: 'Forbrug, kWh pr. 100 km i mildt vejr', step: '0.1' },
      { key: 'evBattery', label: 'Batteri, kWh man kan bruge', step: '1' },
      { key: 'chargerKw', label: 'Ladeboks, kW', step: '0.1' },
      { key: 'chargeLoss', label: 'Ladetab, %', step: '1' },
      { key: 'homeShare', label: 'Ladet hjemme, %', step: '5' },
      { key: 'publicPrice', label: 'Pris ude, kr/kWh med moms', step: '0.05' },
      { key: 'evFixed', label: 'Faste udgifter, kr om året', step: '100' },
    ],
  },
  {
    group: 'Benzinbil', fields: [
      { key: 'petrolL', label: 'Forbrug, l pr. 100 km i mildt vejr', step: '0.1' },
      { key: 'petrolFixed', label: 'Faste udgifter, kr om året', step: '100' },
    ],
  },
  {
    group: 'Dieselbil', fields: [
      { key: 'dieselL', label: 'Forbrug, l pr. 100 km i mildt vejr', step: '0.1' },
      { key: 'dieselFixed', label: 'Faste udgifter, kr om året', step: '100' },
    ],
  },
]

const asForm = (p: CarProfile): Form =>
  Object.fromEntries(Object.entries(p).map(([k, v]) => [k, typeof v === 'boolean' ? v : String(v)])) as Form

function CarForm({ log, onSaved }: { log: CarLog; onSaved: (next: CarLog) => void }) {
  const [form, setForm] = useState<Form>(() => asForm(log.profile))
  const [problem, setProblem] = useState('')
  const [saved, setSaved] = useState('')
  useEffect(() => setForm(asForm(log.profile)), [log.profile])

  const save = async (e: React.FormEvent) => {
    e.preventDefault()
    const body: Record<string, number | boolean> = {}
    for (const [key, value] of Object.entries(form)) body[key] = typeof value === 'boolean' ? value : Number(String(value).replace(',', '.'))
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
    <section className="cars-setup">
      <h2>Dine biler</h2>
      <p className="note">
        {log.customised ? 'Dine egne tal. ' : 'Typiske biler, til du retter dem til jeres egne. '}
        Hver person har sine egne. Faste udgifter er ejerafgift, forsikring, service og dæk: de ændrer sig ikke fra dag til dag, men tæller med i måneden.
      </p>
      <form className="setup cars-form" onSubmit={save}>
        {FIELDS.map((g) => (
          <fieldset key={g.group}>
            <legend>{g.group}</legend>
            {g.fields.map((f) => (
              <label key={f.key}>{f.label}
                <input type="number" inputMode="decimal" step={f.step} min="0" value={String(form[f.key])}
                  onChange={(e) => setForm({ ...form, [f.key]: e.target.value })} />
              </label>
            ))}
            {g.group === 'Elbil' && (
              <label className="check">
                <input type="checkbox" checked={Boolean(form.evHeatPump)} onChange={(e) => setForm({ ...form, evHeatPump: e.target.checked })} />
                Varmepumpe
              </label>
            )}
          </fieldset>
        ))}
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

function HowItIsCounted({ log }: { log: CarLog }) {
  const markup = log.markup ? `, ${one(log.markup)} øre i tillæg til elselskabet` : ''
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
        <li>Temperaturen er døgnets middel hjemme, fra Open-Meteo.</li>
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

export function Cars({ onAuthLost }: { onAuthLost: () => void }) {
  const { data, error } = usePoll<CarLog>(`${API}/log`, REFRESH_SECONDS, onAuthLost)
  const [log, setLog] = useState<CarLog | null>(null)
  useEffect(() => { if (data) setLog(data) }, [data])

  if (!log) return <main className="page">{error && <p className="problem">{error}</p>}</main>
  const newest = log.days[log.days.length - 1]
  const mild = log.profile.evBattery / log.profile.evKwh * 100
  const text = log.since
    ? `Hvad 100 km koster i en elbil, en benzinbil og en dieselbil, dag for dag siden ${fullDate(localDate(log.since))}.`
    : 'Hvad 100 km koster i en elbil, en benzinbil og en dieselbil, dag for dag.'

  return (
    <main className="page cars-page">
      <SectionHead title="Bilregnskab" text={text} />
      {error && <p className="problem">{error}</p>}
      {!log.tariff && <p className="note">Strømprisen mangler netselskabets tarif. Den vælges under Admin → Opsætning → Bilregnskab.</p>}
      {newest ? (
        <>
          <Today day={newest} profile={log.profile} mild={mild} />
          <section className="cars-panel">
            <h2>Pr. 100 km, dag for dag</h2>
            <CostChart days={log.days} />
            {log.days.length < 2 && <p className="note">Grafen vokser med en dag ad gangen.</p>}
          </section>
          <Totals log={log} />
          <DayTable days={log.days} />
        </>
      ) : <p className="empty">Loggen starter i dag. Den første dag kommer, når priserne er hentet.</p>}
      <CarForm log={log} onSaved={setLog} />
      <HowItIsCounted log={log} />
    </main>
  )
}
