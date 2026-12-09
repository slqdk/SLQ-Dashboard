import { describe, expect, it } from 'vitest'
import type { CarDay, CarMonth, CarProfile, CarSource } from '../core/types'
import {
  compared, costSoFar, fetchedAfterwards, groupsOf, linesFor, monthDays, monthSpan, monthsOf, periodDays, runs, savedInMonth,
  savedSoFar, saving, savingWords, stillMissing,
} from './Cars'

const day = (date: string, ev: number | null, fuel: number | null = 80, backfilled = false): CarDay => ({
  day: date, backfilled, filled: backfilled ? ['temp', 'spot', 'fuel'] : [], fuelWeek: backfilled ? '2026-11-30' : null, temp: 0, rain: 0, snow: 0, petrolPrice: 13.5, dieselPrice: 12.3, spot: 0.5, elSmart: 1, elArrival: 3,
  el2Smart: 1, el2Arrival: 3, evKwh: 20, evCold: 0.1, rangeKm: 300, ev2Kwh: 17, ev2Cold: 0.15, range2Km: 280,
  fuelCold: 0.03, ev, evArrival: 50, fuel, ev2: 30, ev2Arrival: 45, fuel2: 60,
})

const profile: CarProfile = {
  km: 36500, evOn: true, evName: 'Volkswagen ID.4 1st', evModel: '', evKwh: 18.8, evBattery: 77, evHeatPump: true, evFixed: 0,
  fuelOn: true, fuelName: 'Volvo CX60 2.0', fuelType: 'diesel', fuelKmL: 18, fuelFixed: 5600,
  km2: 7300, ev2On: true, ev2Name: 'CUPRA Born 170 kW - 77 kWh', ev2Model: '', ev2Kwh: 16.7, ev2Battery: 77,
  ev2HeatPump: false, ev2Fixed: 0, fuel2On: true, fuel2Name: 'Toyota Yaris 1.3', fuel2Type: 'petrol', fuel2KmL: 18, fuel2Fixed: 2000,
  chargerKw: 11, chargeLoss: 10, homeShare: 90, publicPrice: 3.5,
}

describe('the chart of the log', () => {
  it('breaks a line where a day has no price rather than joining across it', () => {
    const days = [day('2026-12-07', 20), day('2026-12-08', null), day('2026-12-09', 22), day('2026-12-10', 24)]
    const at = (d: string) => Number(d.slice(8)) - 7
    expect(runs(days, 'ev', at)).toEqual([[[0, 20]], [[2, 22], [3, 24]]])
    expect(runs(days, 'fuel', at)).toEqual([[[0, 80], [1, 80], [2, 80], [3, 80]]])
  })
})

describe('the two groups', () => {
  it('puts the primary car first and the secondary after it, each an electric and a fuel car at one km', () => {
    const [primary, secondary] = groupsOf(profile)
    expect(primary).toMatchObject({ n: 1, title: 'Primær bil', km: 36500, ev: 'ev', fuel: 'fuel', fuelType: 'diesel' })
    expect(secondary).toMatchObject({ n: 2, title: 'Sekundær bil', km: 7300, ev: 'ev2', fuel: 'fuel2', fuelType: 'petrol' })
    expect(groupsOf({ ...profile, ev2On: false, fuel2On: false })).toHaveLength(1)
  })

  it('leaves out a car that is not on the page, and the difference with it', () => {
    const [primary] = groupsOf({ ...profile, fuelOn: false })
    expect(linesFor(primary, true).map((l) => l.car)).toEqual(['ev', 'evArrival'])
    expect(compared(primary)).toBe(false)
    const [, secondary] = groupsOf({ ...profile, ev2On: false })
    expect(linesFor(secondary, true).map((l) => l.car)).toEqual(['fuel2'])
    expect(compared(groupsOf(profile)[0])).toBe(true)
  })

  it('draws a group as its electric car and its fuel car, the electric car on coming home dashed when asked', () => {
    const [primary, secondary] = groupsOf(profile)
    expect(linesFor(primary, false).map((l) => [l.car, l.colour])).toEqual([['ev', 'ev'], ['fuel', 'fuel']])
    const both = linesFor(secondary, true)
    expect(both.map((l) => l.car)).toEqual(['ev2', 'ev2Arrival', 'fuel2'])
    expect(both[1]).toMatchObject({ colour: 'ev', arrival: true, name: 'CUPRA Born 170 kW - 77 kWh, lader kl. 17' })
    expect(both[0].short.length).toBeLessThanOrEqual(16)
    expect(both[0].short.endsWith('…')).toBe(true)
  })

  it('counts what the electric car saves over the days both cars have a price', () => {
    const [primary] = groupsOf(profile)
    const days = [day('2026-12-07', 50, 80), day('2026-12-08', null, 80), day('2026-12-09', 90, 80)]
    expect(saving(80, 50)).toBe(30)
    expect(saving(null, 50)).toBeNull()
    expect(savedSoFar(days, primary)).toBeCloseTo((30 - 10) * 100 / 100)        // 100 km a day; the day without power left out
    expect(savedInMonth(days, '2026-12', primary)).toBeCloseTo(10 * 36500 / 12 / 100)
    expect(savedSoFar([day('2026-12-08', null, 80)], primary)).toBeNull()
  })

  it('says the difference from the electric car\'s side', () => {
    expect(savingWords(4.2, ' i dag')).toBe('Elbilen sparer 4 kr pr. 100 km i dag.')
    expect(savingWords(-2.4)).toBe('Elbilen koster 2 kr mere pr. 100 km.')
    expect(savingWords(0.2)).toBe('Elbilen og brændstofbilen koster det samme pr. 100 km.')
    expect(savingWords(null)).toBe('Forskellen kommer, når begge priser er hentet.')
  })
})

describe('the days fetched afterwards', () => {
  it('finds each stretch of them, for the band behind the chart', () => {
    const days = [day('2026-12-01', 20, 80, true), day('2026-12-02', 20, 80, true), day('2026-12-03', 20),
      day('2026-12-04', 20, 80, true), day('2026-12-05', 20)]
    expect(fetchedAfterwards(days)).toEqual([['2026-12-01', '2026-12-02'], ['2026-12-04', '2026-12-04']])
    expect(fetchedAfterwards([day('2026-12-01', 20, 80, true)])).toEqual([['2026-12-01', '2026-12-01']])
    expect(fetchedAfterwards([day('2026-12-01', 20)])).toEqual([])
  })

  it('says how a month\'s days came', () => {
    const month = (days: number, backfilled: number) => ({ month: '2026-12', days, backfilled }) as CarMonth
    expect(monthDays(month(9, 0))).toBe('9 dage logget')
    expect(monthDays(month(1, 0))).toBe('1 dag logget')
    expect(monthDays(month(30, 30))).toBe('30 dage hentet bagud')
    expect(monthDays(month(9, 6))).toBe('3 dage logget, 6 hentet bagud')
  })
})

describe('the chart a month at a time', () => {
  it('knows the log\'s months and each month\'s days, the whole month also before it is over', () => {
    const days = [day('2026-11-29', 20), day('2026-11-30', 20), day('2026-12-01', 21), day('2026-12-09', 22)]
    expect(monthsOf(days)).toEqual(['2026-11', '2026-12'])
    expect(monthSpan('2026-12')).toEqual(['2026-12-01', '2026-12-31'])
    expect(monthSpan('2028-02')).toEqual(['2028-02-01', '2028-02-29'])
    const december = periodDays(...monthSpan('2026-12'))
    expect(december).toHaveLength(31)
    expect([december[0], december[30]]).toEqual(['2026-12-01', '2026-12-31'])
    expect(periodDays('2026-10-24', '2026-10-26')).toEqual(['2026-10-24', '2026-10-25', '2026-10-26'])     // the clocks go back
  })
})

describe('what the driving cost so far', () => {
  it('compares the cars over the days all of them have a price', () => {
    const [primary] = groupsOf(profile)
    const lines = linesFor(primary, false)
    const days = [day('2026-12-01', null, 80), day('2026-12-02', null, 80), day('2026-12-08', 20, 80), day('2026-12-09', 30, 90)]
    const { count, totals } = costSoFar(days, primary, lines)
    expect(count).toBe(2)
    expect(totals.ev).toBeCloseTo((20 + 30) * 36500 / 365 / 100)
    expect(totals.fuel).toBeCloseTo((80 + 90) * 36500 / 365 / 100)
    expect(costSoFar([day('2026-12-01', null)], primary, lines).count).toBe(0)
  })
})

describe('what of the half year back is missing', () => {
  it('names the parts not in yet, but not a tariff that is not chosen, which has its own note', () => {
    const source = (part: string | undefined, ok: boolean): CarSource => ({ name: `x ${part}`, part, ok, text: 't', at: 0, lastOk: null })
    const sources = [source('spot', false), source('fuel', true), source('tariff', false), source(undefined, false)]
    expect(stillMissing(sources, '').map((s) => s.part)).toEqual(['spot'])
    expect(stillMissing(sources, 'Net A/S, Nettarif C').map((s) => s.part)).toEqual(['spot', 'tariff'])
  })
})
