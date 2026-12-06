import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import type { FamilyLogState, MadplanDay } from '../core/types'
import { MadplanDays } from './Madplan'

const now = new Date(2026, 11, 6, 18, 30) // Sunday 6 December, evening

const day = (n: number, dish = '', extra: Partial<MadplanDay> = {}): MadplanDay =>
  ({ day: `2026-12-${String(n).padStart(2, '0')}`, dish, note: '', minutes: null, category: '', ...extra })

const state = (days: MadplanDay[], extra: Partial<FamilyLogState> = {}): FamilyLogState =>
  ({ address: true, connected: true, madplan: { days, checkedAt: '2026-12-06T17:00:00+00:00', error: '' }, ...extra })

const text = (html: string) => html.replace(/<[^>]+>/g, '|').replace(/\|+/g, '|')

describe('MadplanDays', () => {
  it('starts with tonight and leaves the days that are over', () => {
    const html = renderToStaticMarkup(<MadplanDays now={now} state={state([day(5, 'Pizza'), day(6, 'Lasagne'), day(7), day(8, 'Suppe')])} />)
    expect(text(html)).toBe('|I aften|Lasagne|I morgen|Ikke planlagt|Tirsdag|Suppe|')
    expect(html).toContain('class="today"')
  })

  it('shows the kind of dish and the time it takes on the FamilyLog page', () => {
    const html = renderToStaticMarkup(<MadplanDays now={now} full
      state={state([day(6, 'Lasagne', { category: 'Pasta', minutes: 45, note: 'dobbelt portion' })])} />)
    expect(text(html)).toBe('|I aften|Lasagne| dobbelt portion|Pasta, 45 min|')
  })

  it('says why there is nothing', () => {
    const empty = (s: FamilyLogState | undefined) => text(renderToStaticMarkup(<MadplanDays now={now} state={s} />))
    expect(empty(undefined)).toBe('')
    expect(empty({ address: false, connected: false })).toBe('|FamilyLog er ikke sat op.|')
    expect(empty({ address: true, connected: false })).toBe('|Henter madplanen.|')
    expect(empty(state([]))).toBe('|Ingen læsenøgle til FamilyLog endnu.|')
    expect(empty(state([], { madplan: { days: [], checkedAt: 'x', error: 'FamilyLog svarer ikke.' } }))).toBe('|FamilyLog svarer ikke.|')
  })

  it('keeps the days it has when FamilyLog cannot be read, and says so', () => {
    const s = state([day(6, 'Lasagne')], { madplan: { days: [day(6, 'Lasagne')], checkedAt: 'x', error: 'FamilyLog svarer ikke.' } })
    expect(text(renderToStaticMarkup(<MadplanDays now={now} state={s} />))).toBe('|I aften|Lasagne|FamilyLog svarer ikke.|')
  })
})
