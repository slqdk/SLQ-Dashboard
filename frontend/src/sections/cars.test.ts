import { describe, expect, it } from 'vitest'
import type { CarDay, CarProfile } from '../core/types'
import { linesFor, runs, spread } from './Cars'

const day = (date: string, ev: number | null): CarDay => ({
  day: date, temp: 0, rain: 0, snow: 0, petrolPrice: 13.5, dieselPrice: 12.3, spot: 0.5, elSmart: 1, elArrival: 3,
  el2Smart: 1, el2Arrival: 3, evKwh: 20, evCold: 0.1, rangeKm: 300, ev2Kwh: 17, ev2Cold: 0.15, range2Km: 280,
  fuelCold: 0.03, ev, evArrival: 50, ev2: 30, ev2Arrival: 45, petrol: 80, diesel: 60,
})

const profile: CarProfile = {
  evName: 'Skoda Enyaq 85', evModel: '', evKm: 15000, evKwh: 17, evBattery: 77, evHeatPump: true, evFixed: 0,
  ev2On: true, ev2Name: 'Volkswagen ID.3 Pro S Performance', ev2Model: '', ev2Km: 15000, ev2Kwh: 15, ev2Battery: 77,
  ev2HeatPump: false, ev2Fixed: 0, chargerKw: 11, chargeLoss: 10, homeShare: 90, publicPrice: 3.5, petrolName: 'Benzinbil',
  petrolKm: 15000, petrolKmL: 18, petrolFixed: 0, dieselName: 'Dieselbil', dieselKm: 15000, dieselKmL: 22, dieselFixed: 0,
}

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

  it('draws each car once in its own colour, in the palette order', () => {
    const lines = linesFor(profile, false)
    expect(lines.map((l) => l.car)).toEqual(['ev', 'ev2', 'petrol', 'diesel'])
    expect(lines.map((l) => l.colour)).toEqual(['ev', 'ev2', 'petrol', 'diesel'])
    expect(lines.map((l) => l.name)).toEqual(['Skoda Enyaq 85', 'Volkswagen ID.3 Pro S Performance', 'Benzinbil', 'Dieselbil'])
  })

  it('adds the charging on coming home as a dashed line in the same colour, right after its car', () => {
    const lines = linesFor(profile, true)
    expect(lines.map((l) => l.car)).toEqual(['ev', 'evArrival', 'ev2', 'ev2Arrival', 'petrol', 'diesel'])
    expect(lines[1]).toMatchObject({ colour: 'ev', arrival: true, name: 'Skoda Enyaq 85, lader kl. 17' })
    expect(lines[3]).toMatchObject({ colour: 'ev2', arrival: true })
  })

  it('leaves the second electric car out when it is switched off, without moving the others\' colours', () => {
    const lines = linesFor({ ...profile, ev2On: false }, true)
    expect(lines.map((l) => l.car)).toEqual(['ev', 'evArrival', 'petrol', 'diesel'])
    expect(lines.map((l) => l.colour)).toEqual(['ev', 'ev', 'petrol', 'diesel'])
  })

  it('shortens a long name at the line\'s end, never the legend\'s', () => {
    const second = linesFor(profile, false)[1]
    expect(second.short.length).toBeLessThanOrEqual(16)
    expect(second.short.endsWith('…')).toBe(true)
    expect(second.name).toBe(profile.ev2Name)
  })
})
