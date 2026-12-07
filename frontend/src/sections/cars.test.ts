import { describe, expect, it } from 'vitest'
import type { CarDay } from '../core/types'
import { LINES, runs, spread } from './Cars'

const day = (date: string, ev: number | null): CarDay => ({
  day: date, temp: 0, rain: 0, snow: 0, petrolPrice: 13.5, dieselPrice: 12.3, spot: 0.5, elSmart: 1, elArrival: 3,
  evKwh: 20, evCold: 0.1, fuelCold: 0.03, rangeKm: 300, ev, evArrival: 50, petrol: 80, diesel: 60,
})

describe('the chart of the log', () => {
  it('breaks a line where a day has no price rather than joining across it', () => {
    const days = [day('2026-12-07', 20), day('2026-12-08', null), day('2026-12-09', 22), day('2026-12-10', 24)]
    const at = (d: string) => Number(d.slice(8)) - 7
    expect(runs(days, 'ev', at)).toEqual([[[0, 20]], [[2, 22], [3, 24]]])
    expect(runs(days, 'petrol', at)).toEqual([[[0, 80], [1, 80], [2, 80], [3, 80]]])
  })

  it('moves the end labels apart until none overlaps, keeping their order', () => {
    expect(spread([100, 104, 50], 15)).toEqual([100, 115, 50])
    expect(spread([10, 10, 10], 12)).toEqual([10, 22, 34])
  })

  it('draws the electric car twice, the cheap hours and the hour of coming home', () => {
    expect(LINES.map((l) => l.car)).toEqual(['ev', 'evArrival', 'petrol', 'diesel'])
  })
})
