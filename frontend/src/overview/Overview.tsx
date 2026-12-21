import { lazy, Suspense, useRef } from 'react'
import { clock, dayKey, dayName, kr, longDate, one, since, until, whole } from '../core/format'
import { hrefOf } from '../core/routes'
import { useNow, usePoll } from '../core/usePoll'
import type { Overview as Data, User } from '../core/types'
import { DayBand } from './DayBand'
import { CameraFrame } from '../sections/Cameras'
import { evWord, kmText, LineKey, saving, savingWords } from '../sections/Cars'
import { factWhen, MonologueList } from '../sections/LateNight'
import { MadplanDays } from '../sections/Madplan'
import { MusicBar } from '../sections/Music'
import { finishesAt, PrinterLines } from '../sections/Printers'
import { StockWeek } from '../sections/StockWeek'

const LIVE_SECONDS = 30
const CAMERA_SECONDS = 30

function Block({ id, title, className, children }: {
  id: string; title: string; className?: string; children: React.ReactNode
}) {
  return (
    <section className={`block ${className ?? ''}`}>
      <h2><a href={hrefOf(id)}>{title}</a></h2>
      {children}
    </section>
  )
}

function digest(data: Data | null, now: Date): string {
  if (!data) return ''
  const b = data.blocks
  const parts: string[] = []
  const dinner = b.familylog?.madplan?.days.find((d) => d.day === dayKey(now))?.dish
  if (dinner) parts.push(`Til aftensmad: ${dinner}.`)
  const p = b.dklive?.layers.includes('energy') ? b.dklive.power : null
  if (p) parts.push(`Strømmen koster ${kr(p.now)} kr og er billigst kl. ${clock(p.low.t)}.`)
  const f = b.f1?.next
  if (f && new Date(f.start).getTime() - now.getTime() < 48 * 3_600_000) {
    parts.push(`${f.name} til ${f.meeting.replace(' Grand Prix', ' GP')} ${dayName(f.start.slice(0, 10), now).toLowerCase()} kl. ${clock(f.start)}.`)
  }
  for (const printer of b.printers?.printers ?? []) {
    const done = finishesAt(printer, now)
    if (done) parts.push(`${printer.name} er færdig kl. ${clock(done)}.`)
  }
  return parts.join(' ')
}

// MapLibre is big, and only the overview uses it. A tab left open across an update asks
// for a file that is gone: the panels work without the map until it is reloaded.
// The map has the right half to itself (Søren, December 2026: "kortet med dklive skal
// fylde hele den ene side"), so all of it can be dragged, zoomed and clicked.
const LiveMap = lazy(() => import('../map/LiveMap').catch(() => ({ default: () => null })))

const megawatt = (value: number | null | undefined) => (value != null ? `${whole(value)} MW` : '–')
const carKr = (value: number | null | undefined) => (value != null ? `${whole(value)} kr` : '–')

export function Overview({ user, theme, onAuthLost }: { user: User; theme: string; onAuthLost: () => void }) {
  const now = useNow(1000)
  const pane = useRef<HTMLDivElement>(null)
  const { data, error } = usePoll<Data>('/api/overview', LIVE_SECONDS, onAuthLost)
  const b = data?.blocks ?? {}
  const today = b.latenight?.exact ?? []
  const dlFacts = today.length ? today : b.latenight?.near ?? []
  const power = b.dklive?.layers.includes('energy') ? b.dklive.power : null
  const weather = b.dklive?.weather

  return (
    <main className={b.dklive ? 'overview' : 'overview solo'}>
      <div className="panels">
        <div className="panels-scroll">
          <header className="hero">
            <div className="hero-date">
              <div className="hero-title">
                <h1>{longDate(now)}</h1>
                {weather?.temp != null && (
                  <p className="hero-weather">
                    <span className="hero-temp">{whole(weather.temp)}°</span>
                    {' '}og {weather.text || 'ukendt vejr'}{b.dklive?.home ? ` i ${b.dklive.home}` : ''}
                  </p>
                )}
              </div>
              <p className="digest">{digest(data, now) || `Velkommen, ${user.name || user.username}.`}</p>
              {error && <p className="problem">{error}</p>}
            </div>
            <p className="hero-clock">
              <time>{clock(now)}</time>
              <span>{String(now.getSeconds()).padStart(2, '0')}</span>
            </p>
            <DayBand now={now} dk={b.dklive} calendar={b.calendar} f1={b.f1} />
          </header>

          <div className="tiles">
            <div className="tile-column">
              {b.familylog && (
                <Block id="familylog" title="Madplan" className="madplan-block">
                  <MadplanDays state={b.familylog} now={now} />
                </Block>
              )}

              {b.latenight && (
                <Block id="latenight" title="SLQ DL" className="dl">
                  {dlFacts.slice(0, 2).map((f) => (
                    <article key={f.id}>
                      <p className="dl-when">{factWhen(f, b.latenight?.date ?? '')}</p>
                      <p className="dl-title">{f.title}</p>
                      {f.body && <p className="dl-body">{f.body}</p>}
                    </article>
                  ))}
                  {!!b.latenight.monologues?.length && (
                    <div className="monologues">
                      <h3>Nyeste monologer</h3>
                      <MonologueList items={b.latenight.monologues} now={now} />
                    </div>
                  )}
                </Block>
              )}

              {b.logmylife && (
                <Block id="logmylife" title="LogMyLife">
                  {b.logmylife.onThisDay.length > 0 ? (
                    <ul className="life">
                      {b.logmylife.onThisDay.map((e) => (
                        <li key={e.id}>
                          <span className="meta">{now.getFullYear() - Number(e.day.slice(0, 4))} år siden</span>
                          <span>{e.title}</span>
                        </li>
                      ))}
                    </ul>
                  ) : b.logmylife.latest.length > 0 ? (
                    <ul className="life">
                      {b.logmylife.latest.map((e) => (
                        <li key={e.id}><span className="meta">{e.day}</span><span>{e.title}</span></li>
                      ))}
                    </ul>
                  ) : <p className="empty">Tidslinjen er tom. <a href={hrefOf('logmylife')}>Skriv det første indlæg</a>.</p>}
                  {b.logmylife.total > 0 && <p className="note">{whole(b.logmylife.total)} begivenheder i alt</p>}
                </Block>
              )}

              {b.f1 && (
                <Block id="f1" title="Formel 1">
                  {b.f1.next ? (
                    <>
                      <p className="f1-meeting">{b.f1.meeting}</p>
                      <p className="f1-next">{b.f1.next.name} {until(b.f1.next.start, now.getTime())}</p>
                      <ul className="sessions">
                        {b.f1.weekend.map((s) => (
                          <li key={s.start} className={s.race ? 'race' : ''}>
                            <span>{s.name}</span>
                            <span className="meta">{dayName(s.start.slice(0, 10), now)} {clock(s.start)}</span>
                          </li>
                        ))}
                      </ul>
                    </>
                  ) : <p className="empty">Sæsonplanen er ikke hentet endnu.</p>}
                </Block>
              )}

              {!!b.printers?.printers.length && (
                <Block id="printers" title="Printere">
                  <PrinterLines printers={b.printers.printers} now={now} />
                </Block>
              )}

              {power && (
                <Block id="dklive" title={`Strøm ${power.area}`}>
                  <dl className="mix">
                    <dt>Spotpris</dt><dd>{kr(power.now)} kr/kWh</dd>
                    <dt>Vind</dt><dd>{megawatt(power.wind)}</dd>
                    <dt>Sol</dt><dd>{megawatt(power.solar)}</dd>
                    <dt>Kraftværker</dt><dd>{megawatt(power.plants)}</dd>
                    <dt>CO₂</dt><dd>{power.co2 != null ? `${whole(power.co2)} g/kWh` : '–'}</dd>
                    <dt>{(power.exchange ?? 0) > 0 ? 'Import' : 'Eksport'}</dt><dd>{megawatt(Math.abs(power.exchange ?? 0))}</dd>
                  </dl>
                </Block>
              )}

              {!!b.links?.pinned.length && (
                <Block id="links" title="Links">
                  <ul className="pinned">
                    {b.links.pinned.map((l) => (
                      <li key={l.id}><a href={l.url} target="_blank" rel="noreferrer noopener">{l.title}</a></li>
                    ))}
                  </ul>
                </Block>
              )}
            </div>

            <div className="tile-column">
              {!!b.cameras?.cameras.length && (
                <Block id="cameras" title="Kameraer">
                  <div className="cameras small">
                    {b.cameras.cameras.map((c) => (
                      <a key={c.id} className="cam" href={hrefOf('cameras')}>
                        <CameraFrame camera={c} seconds={CAMERA_SECONDS} />
                        <span>{c.name}</span>
                      </a>
                    ))}
                  </div>
                </Block>
              )}

              {b.cars && (
                <Block id="cars" title="Bilregnskab">
                  {b.cars.day ? (
                    <>
                      {([
                        { title: 'Primær bil', kmDay: b.cars.kmDay, ev: b.cars.ev, fuel: b.cars.fuel, evOn: b.cars.on?.ev ?? true,
                          fuelOn: b.cars.on?.fuel ?? true, evName: b.cars.names?.ev ?? 'Elbil', fuelName: b.cars.names?.fuel ?? 'Brændstofbil',
                          hybrid: b.cars.hybrid?.ev ?? false },
                        { title: 'Sekundær bil', kmDay: b.cars.kmDay2, ev: b.cars.ev2, fuel: b.cars.fuel2, evOn: b.cars.on?.ev2 ?? true,
                          fuelOn: b.cars.on?.fuel2 ?? true, evName: b.cars.names?.ev2 ?? 'Elbil', fuelName: b.cars.names?.fuel2 ?? 'Brændstofbil',
                          hybrid: b.cars.hybrid?.ev2 ?? false },
                      ]).filter((g) => g.evOn || g.fuelOn).map((g) => (
                        <div key={g.title} className="cars-mini">
                          <p className="cars-mini-head">{g.title}{g.kmDay ? `, ${kmText(g.kmDay)} km om dagen` : ''}</p>
                          <dl className="mix cars-mix">
                            {g.evOn && <><dt><LineKey colour="ev" />{g.evName}</dt><dd>{carKr(g.ev)}</dd></>}
                            {g.fuelOn && <><dt><LineKey colour="fuel" />{g.fuelName}</dt><dd>{carKr(g.fuel)}</dd></>}
                          </dl>
                          {g.evOn && g.fuelOn && <p className="cars-mini-diff">{savingWords(saving(g.fuel, g.ev), '', evWord(g))}</p>}
                        </div>
                      ))}
                      <p className="note">
                        Pr. 100 km {Object.values(b.cars.fixedPer100 ?? {}).some((v) => v > 0) && 'med faste udgifter '}
                        {dayName(b.cars.day, now).toLowerCase()}
                        {b.cars.temp != null && `, ${one(b.cars.temp)} °C kl. 6–18`}
                        {(b.cars.on?.ev ?? true) || (b.cars.on?.ev2 ?? true) ? ', elbilerne ladet i de billigste timer.' : '.'}
                      </p>
                    </>
                  ) : <p className="empty">Loggen starter, når priserne er hentet.</p>}
                </Block>
              )}
            </div>

            {b.aktier && (
              <Block id="aktier" title="Aktier" className="wide">
                {b.aktier.week ? <StockWeek week={b.aktier.week} /> : (
                  <p className="empty">{b.aktier.mode === 'csv' ? 'Intet importeret endnu.' : 'Nordnet er ikke forbundet.'}</p>
                )}
                {b.aktier.importedAt && <p className="note">Beholdning importeret {since(b.aktier.importedAt, now.getTime())}</p>}
              </Block>
            )}
          </div>
        </div>

        {b.music && <MusicBar start={b.music} onAuthLost={onAuthLost} />}
      </div>

      {b.dklive && (
        <div className="map-pane" ref={pane}>
          <Suspense fallback={null}><LiveMap key={theme} layers={b.dklive.layers} free={pane} /></Suspense>
        </div>
      )}
    </main>
  )
}
