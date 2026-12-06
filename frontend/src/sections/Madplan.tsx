/** The family's dinners for the next 7 days, from FamilyLog's Madplan. Read only. */
import { dayKey, dayName } from '../core/format'
import type { FamilyLogState } from '../core/types'

export function MadplanDays({ state, now, full }: { state: FamilyLogState | undefined; now: Date; full?: boolean }) {
  const madplan = state?.madplan
  const today = dayKey(now)
  const days = (madplan?.days ?? []).filter((d) => d.day >= today)
  if (!days.length) {
    const why = !state ? '' : !state.address ? 'FamilyLog er ikke sat op.'
      : madplan?.error ? '' : madplan?.checkedAt ? 'Ingen læsenøgle til FamilyLog endnu.' : 'Henter madplanen.'
    return (
      <>
        {why && <p className="empty">{why}</p>}
        {madplan?.error && <p className="problem">{madplan.error}</p>}
      </>
    )
  }
  return (
    <>
      <ul className={full ? 'madplan full' : 'madplan'}>
        {days.map((d) => (
          <li key={d.day} className={d.day === today ? 'today' : undefined}>
            <span className="madplan-day">{d.day === today ? 'I aften' : dayName(d.day, now)}</span>
            <span className="madplan-dish">
              {d.dish || <span className="faint">Ikke planlagt</span>}
              {d.note && <span className="meta"> {d.note}</span>}
            </span>
            {full && <span className="meta">{[d.category, d.minutes ? `${d.minutes} min` : ''].filter(Boolean).join(', ')}</span>}
          </li>
        ))}
      </ul>
      {madplan?.error && <p className="problem">{madplan.error}</p>}
    </>
  )
}
