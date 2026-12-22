export interface User {
  id: number
  username: string
  role: 'admin' | 'family'
  name: string
  theme: string
  sections: string[]
}

export interface LifeEvent {
  id: number
  uid: string
  source: string
  title: string
  description: string
  category: string
  start: string
  end: string | null
  allDay: boolean
  day: string
  location: string
  shared: boolean
  deletedAtSource: string | null
  mine: boolean
  owner: string | null
}

export interface LifeFile {
  id: number
  name: string
  kind: 'image' | 'video' | 'file'
  mime: string
  bytes: number
  width: number | null
  height: number | null
  taken: string | null
}

export interface CalendarEvent {
  id: string
  title: string
  start: string
  end: string | null
  allDay: boolean
  day: string
  location: string
  color: string
  calendar: string
}

export interface CalendarBlock {
  configured: boolean
  connected: boolean
  status: string
  email: string
  events: CalendarEvent[]
}

export interface PricePoint {
  t: string
  dkk: number
}

export interface Power {
  area: string
  now: number
  nowAt: string
  low: PricePoint
  high: PricePoint
  series: PricePoint[]
  wind: number | null
  solar: number | null
  co2: number | null
  plants: number | null
  exchange: number | null
}

export interface HourWeather {
  t: string
  temp: number | null
  rain: number | null
  code: number | null
}

export interface Weather {
  temp: number | null
  feels: number | null
  wind: number | null
  gusts: number | null
  text: string
  place: string
  hourly: HourWeather[]
  daily: { day: string; max: number; min: number; rain: number; text: string; sunrise: string; sunset: string }[]
}

export interface LiveUpdate {
  kind: '112' | 'politi' | 'trafik'
  id: string
  at: string
  title: string
  detail: string
  km: number | null
  blocking?: boolean
  updates?: number
}

export interface DkLive {
  home: string
  layers: string[]
  ok?: boolean
  error?: string
  updated?: string
  power?: Power | null
  weather?: Weather | null
  feed?: LiveUpdate[]
  traffic?: { total: number; near: number; blocking: number; items: LiveUpdate[] }
}

export interface NewsItem {
  source: string
  title: string
  url: string
  summary: string
  at: string | null
}

export interface NewsFeedState {
  name: string
  ok: boolean
  count: number
  dropped: number
  error: string
}

export interface F1Session {
  season: number
  round: number
  meeting: string
  country: string
  circuit: string
  name: string
  start: string
  end: string
  race: boolean
}

export interface F1Block {
  next: F1Session | null
  meeting?: string
  weekend: F1Session[]
  sessions?: F1Session[]
}

export interface Fact {
  id: number
  date: string
  title: string
  body: string
  kind: string
  hosts: string[]
  story: string
  sourceUrl: string
  yearsAgo: number | null
}

export interface Monologue {
  show: string
  title: string
  url: string
  at: string | null
}

export interface LateNightBlock {
  date: string
  exact: Fact[]
  near: Fact[]
  total: number
  monologues: Monologue[]
}

export interface MadplanDay {
  day: string
  dish: string
  note: string
  minutes: number | null
  category: string
}

/** The family's next 7 days of dinners, read from FamilyLog with one key. */
export interface Madplan {
  days: MadplanDay[]
  checkedAt: string | null
  error: string
}

export interface FamilyLogState {
  address: boolean
  connected: boolean
  madplan?: Madplan
  checkedAt?: string
  error?: string
  added?: number
  month?: {
    from: string
    to: string
    spent: number
    income: number
    count: number
    top: { name: string; spent: number }[]
  } | null
}

export interface LinkItem {
  id: number
  folderId: number | null
  title: string
  url: string
  note: string
  pinned: boolean
}

export interface Folder {
  id: number
  parentId: number | null
  name: string
}

export interface PrinterState {
  id: number
  name: string
  online: boolean
  problem: string
  state: string
  stateText: string
  active: boolean
  percent: number | null
  remainingMin: number | null
  layer: number | null
  totalLayers: number | null
  nozzle: number | null
  nozzleTarget: number | null
  bed: number | null
  bedTarget: number | null
  file: string
  error: string
}

export interface CameraItem {
  id: number
  name: string
}

export interface StockWeek {
  days: string[]
  total: number[]
  value?: number
  change?: number
  changeKr?: number
  items: { name: string; isin: string; points: number[]; close: number; currency: string; value: number; change: number }[]
  missing: string[]
}

export interface MusicTrack {
  id: number
  title: string
  artist: string
  position: number
  duration: number
}

export interface MusicPlaylist {
  id: number
  name: string
  count: number
  on: boolean
  scheduled: boolean
}

export interface MusicSpeaker {
  id: string
  name: string
  model: string
  casting: boolean
}

/** The house radio as the dashboard last heard it. `at` is when, in ms. */
export interface MusicState {
  address: boolean
  connected: boolean
  error: string
  at: number
  playing?: boolean
  paused?: boolean
  crossfading?: boolean
  track?: MusicTrack | null
  volume?: number
  upcoming?: { id: number | null; title: string; artist: string; why: string; from: string }[]
  playlists?: MusicPlaylist[]
  chosen?: number[]
  speakers?: { enabled: boolean; items: MusicSpeaker[]; others: number } | null
  swapInSec?: number
}

/** A song in the music server's library. */
export interface MusicSong {
  id: number
  title: string
  artist: string
  album: string
  duration: number
}

/** The library's answer to some words; `loose` is set when no song matched them all. */
export interface MusicFound {
  query: string
  items: MusicSong[]
  total: number
  loose: string
}

/** A playlist's songs in its own order. */
export interface MusicPlaylistSongs {
  id: number
  name: string
  items: MusicSong[]
}

/** A song on YouTube Music, by its 11-character id. */
export interface MusicTube {
  id: string
  title: string
  artist: string
  duration: number
}

/** The YouTube songs asked for here: fetched to play now, or downloaded for good. */
export interface MusicTubeJobs {
  fetches: { id: string; state: 'henter' | 'spiller' | 'fejl'; message: string }[]
  downloads: { id: string; title: string; state: string; percent: number; track: number | null }[]
}

/** Bilregnskab: one person's cars, in two groups. The primary and the secondary group each
 *  have an electric car and a fuel car, driven the same km a day, every day: their fixed costs
 *  (kr a year) are spread on 365 of them. A group's electric car can be its plug-in hybrid
 *  instead (`evHybrid`), with figures of its own (`hybrid*`). Each car is on the page or not.
 *  The kWh are per 100 km at the battery, the km per litre, all in mild weather; a loss is the
 *  share of the power from the meter that does not reach the battery. A model id is Open EV
 *  Data's, when the car was chosen from its list. */
export type FuelType = 'petrol' | 'diesel'

export interface CarProfile {
  kmDay: number
  evOn: boolean
  evHybrid: boolean
  evName: string
  evModel: string
  evKwh: number
  evBattery: number
  evHeatPump: boolean
  evLoss: number
  /** Minutes from 10 to 80 % at a fast charger. */
  evFast: number
  evFixed: number
  /** The plug-in hybrid's id on the list, when it was chosen from it. */
  hybridModel: string
  hybridName: string
  hybridKwh: number
  hybridBattery: number
  hybridHeatPump: boolean
  hybridKw: number
  hybridLoss: number
  hybridFuel: FuelType
  hybridKmL: number
  hybridFixed: number
  fuelOn: boolean
  fuelName: string
  fuelType: FuelType
  fuelKmL: number
  /** Litres. */
  fuelTank: number
  fuelFixed: number
  kmDay2: number
  ev2On: boolean
  ev2Hybrid: boolean
  ev2Name: string
  ev2Model: string
  ev2Kwh: number
  ev2Battery: number
  ev2HeatPump: boolean
  ev2Loss: number
  ev2Fast: number
  ev2Fixed: number
  hybrid2Model: string
  hybrid2Name: string
  hybrid2Kwh: number
  hybrid2Battery: number
  hybrid2HeatPump: boolean
  hybrid2Kw: number
  hybrid2Loss: number
  hybrid2Fuel: FuelType
  hybrid2KmL: number
  hybrid2Fixed: number
  fuel2On: boolean
  fuel2Name: string
  fuel2Type: FuelType
  fuel2KmL: number
  fuel2Tank: number
  fuel2Fixed: number
  chargerKw: number
  homeShare: number
  publicPrice: number
  /** Minutes to fill a tank. */
  refuelMin: number
}

/** The lines: each group's electric car, charged in the cheapest hours and on coming home, and its fuel car. */
export type Car = 'ev' | 'evArrival' | 'fuel' | 'ev2' | 'ev2Arrival' | 'fuel2'

/** One day of the log, worked out with the person's cars: kr per 100 km in each, the day's
 *  power or fuel and the car's fixed costs. The secondary group's figures are null when it
 *  is left out. */
export interface CarDay extends Record<Car, number | null> {
  day: string
  /** The row was made afterwards: the half year before the log began, fetched once. */
  backfilled: boolean
  /** The figures written afterwards: 'temp', 'spot', 'tariff', 'fuel'. */
  filled: string[]
  /** The Monday of the EU's week price, when the day's fuel price is that and not OK's. */
  fuelWeek: string | null
  temp: number | null
  rain: number | null
  snow: number | null
  petrolPrice: number | null
  dieselPrice: number | null
  spot: number | null
  elSmart: number | null
  elArrival: number | null
  el2Smart: number | null
  el2Arrival: number | null
  evKwh: number | null
  evCold: number | null
  rangeKm: number | null
  ev2Kwh: number | null
  ev2Cold: number | null
  range2Km: number | null
  /** A plug-in hybrid's share of the km on power, and its power and its fuel in kr per 100 km,
   *  charged in the cheapest hours; null for an electric car. */
  evShare: number | null
  evPower: number | null
  evFuel: number | null
  ev2Share: number | null
  ev2Power: number | null
  ev2Fuel: number | null
  fuelCold: number
}

export interface CarMonth extends Record<Car, number | null> {
  month: string
  days: number
  /** Of them, the days fetched afterwards. */
  backfilled: number
  evMonth: number | null
  evArrivalMonth: number | null
  fuelMonth: number | null
  ev2Month: number | null
  ev2ArrivalMonth: number | null
  fuel2Month: number | null
}

export interface CarSource {
  name: string
  ok: boolean
  text: string
  at: number
  lastOk: number | null
  /** A part of the half year back: 'temp', 'spot', 'fuel' or 'tariff'. */
  part?: string
}

/** The hours a group's cars cannot be used because they charge or are filled, over the km its fuel
 *  car goes on one tank in today's weather. `away` is at fast chargers, or a plug-in hybrid's filling;
 *  `fastOnly` is all of it at fast chargers. */
export interface CarTiedUp {
  n: 1 | 2
  km: number
  days: number
  fuel: number
  home: number
  away: number
  ev: number
  fastOnly: number | null
  /** A year of the group's km a day, when the log has nearly a year of temperatures. */
  year: { ev: number; fuel: number } | null
}

export interface CarLog {
  profile: CarProfile
  defaults: CarProfile
  customised: boolean
  markup: number
  tariff: string
  area: string
  days: CarDay[]
  months: CarMonth[]
  totals: Record<Car, number | null>
  /** Each car's fixed costs on its group's km, in kr per 100 km: already in the days' figures. */
  fixedPer100: Record<Car, number>
  tiedUp: CarTiedUp[]
  since: string | null
  /** The first day logged as it happened; the days before it were fetched afterwards. */
  loggedSince: string | null
  sources: CarSource[]
}

/** The drop-down's cars: Open EV Data's electric cars, and plug-in hybrids from the EU's figures
 *  for the cars registered in Denmark (none until they are fetched). */
export interface EvCatalogue {
  source: string
  updatedAt: string | null
  /** `fast` is minutes from 10 to 80 % at a fast charger, null when the car has no charging curve of its own. */
  cars: { id: string; brand: string; model: string; year: number | null; battery: number; kwh: number; fast: number | null }[]
  /** Each with its model years ("2019-2021"), its own charger in kW, where its figures are from in words and links. */
  hybrids: {
    id: string; brand: string; model: string; year: number | null; battery: number; kwh: number; fuel: FuelType; kmL: number
    years?: string; kw?: number; note?: string; sources?: string[]
  }[]
  hybridsSource: string | null
}

export interface CarOverview {
  day: string | null
  temp?: number | null
  names?: { ev: string; fuel: string; ev2: string; fuel2: string }
  fixedPer100?: { ev: number; fuel: number; ev2: number; fuel2: number }
  on?: { ev: boolean; fuel: boolean; ev2: boolean; fuel2: boolean }
  hybrid?: { ev: boolean; ev2: boolean }
  kmDay?: number
  kmDay2?: number
  rangeKm?: number
  mildRangeKm?: number
  range2Km?: number | null
  mildRange2Km?: number
  evCold?: number
  ev?: number | null
  evArrival?: number | null
  fuel?: number | null
  ev2?: number | null
  ev2Arrival?: number | null
  fuel2?: number | null
}

export interface Overview {
  serverTime: string
  blocks: {
    music?: MusicState
    calendar?: CalendarBlock
    dklive?: DkLive
    news?: { items: NewsItem[]; feeds: NewsFeedState[] }
    logmylife?: { onThisDay: LifeEvent[]; latest: LifeEvent[]; total: number }
    aktier?: { mode: string; positions: number; importedAt: string | null; week: StockWeek | null }
    cars?: CarOverview
    familylog?: FamilyLogState
    f1?: F1Block
    latenight?: LateNightBlock
    links?: { pinned: LinkItem[]; total: number }
    printers?: { printers: PrinterState[] }
    cameras?: { cameras: CameraItem[] }
  }
}

export interface NetStatus {
  targets: { name: string; ms: number | null; ok: boolean }[]
  internetMs: number | null
  history: (number | null)[]
  load: { load1: number | null; load5: number | null; load15: number | null; cpus: number }
}
