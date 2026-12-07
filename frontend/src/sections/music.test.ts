import { describe, expect, it } from 'vitest'
import type { MusicFound, MusicState, MusicTubeJobs } from '../core/types'
import { exact, heardOn, minutes, playingFrom, position, tubeState } from './Music'

const AT = Date.UTC(2026, 11, 6, 20, 0, 0)

const radio = (extra: Partial<MusicState> = {}): MusicState => ({
  address: true, connected: true, error: '', at: AT, playing: true, paused: false,
  track: { id: 7, title: 'Sang', artist: 'Kunstner', position: 60, duration: 200 },
  playlists: [
    { id: 1, name: 'Morgen', count: 40, on: true, scheduled: true },
    { id: 2, name: 'Fest', count: 120, on: false, scheduled: false },
  ],
  chosen: [],
  speakers: { enabled: true, others: 0, items: [
    { id: 'stue', name: 'Stue', model: '', casting: true },
    { id: 'kokken', name: 'Køkken', model: '', casting: false },
  ] },
  ...extra,
})

describe('minutes', () => {
  it('reads like a player', () => {
    expect(minutes(0)).toBe('0:00')
    expect(minutes(61.9)).toBe('1:01')
    expect(minutes(-4)).toBe('0:00')
    expect(minutes(3600)).toBe('60:00')
  })
})

describe('position', () => {
  it('moves on from what the server said while the music plays', () => {
    expect(position(radio(), AT + 5_500)).toBe(65.5)
  })
  it('stops at the end of the song', () => {
    expect(position(radio(), AT + 600_000)).toBe(200)
  })
  it('stands still on pause and when nothing plays', () => {
    expect(position(radio({ paused: true }), AT + 5_000)).toBe(60)
    expect(position(radio({ playing: false }), AT + 5_000)).toBe(60)
    expect(position(radio({ track: null }), AT + 5_000)).toBe(0)
  })
})

describe('playingFrom', () => {
  it('names the playlists the music comes from, and whether the schedule chose them', () => {
    expect(playingFrom(radio())).toBe('Fra Morgen, efter planen')
    expect(playingFrom(radio({ chosen: [1] }))).toBe('Fra Morgen')
  })
  it('keeps a long list short', () => {
    const many = ['A', 'B', 'C', 'D'].map((name, i) => ({ id: i, name, count: 1, on: true, scheduled: false }))
    expect(playingFrom(radio({ playlists: many, chosen: [0, 1, 2, 3] }))).toBe('Fra A, B og 2 til')
  })
  it('says nothing when no playlist is on', () => {
    expect(playingFrom(radio({ playlists: [] }))).toBe('')
  })
})

describe('heardOn', () => {
  it('lists the speakers that play, and this device', () => {
    expect(heardOn(radio(), false)).toBe('Spiller på Stue')
    expect(heardOn(radio(), true)).toBe('Spiller på Stue, denne enhed')
    expect(heardOn(radio({ speakers: null }), true)).toBe('Spiller på denne enhed')
    expect(heardOn(null, false)).toBe('')
  })
})

describe('exact', () => {
  const found = (extra: Partial<MusicFound>): MusicFound => ({ query: 'x', items: [], total: 0, loose: '', ...extra })
  const song = { id: 1, title: 'Sang', artist: 'A', album: '', duration: 1 }
  it('is a library answer to the words themselves', () => {
    expect(exact(found({ items: [song], total: 1 }))).toBe(true)
  })
  it('is not when nothing came back, or the server loosened the words', () => {
    expect(exact(null)).toBe(false)
    expect(exact(found({}))).toBe(false)
    expect(exact(found({ items: [song], total: 1, loose: 'metallica' }))).toBe(false)
  })
})

describe('tubeState', () => {
  const jobs = (extra: Partial<MusicTubeJobs>): MusicTubeJobs => ({ fetches: [], downloads: [], ...extra })
  it('says nothing about a song nobody asked for', () => {
    expect(tubeState('AbCdEfGhIjK', null)).toBe('')
    expect(tubeState('AbCdEfGhIjK', jobs({}))).toBe('')
  })
  it('follows a song fetched to play now', () => {
    expect(tubeState('a', jobs({ fetches: [{ id: 'a', state: 'henter', message: '' }] }))).toBe('Henter fra YouTube')
    expect(tubeState('a', jobs({ fetches: [{ id: 'a', state: 'spiller', message: '' }] }))).toBe('Spiller nu')
    expect(tubeState('a', jobs({ fetches: [{ id: 'a', state: 'fejl', message: 'Det gik galt.' }] }))).toBe('Det gik galt.')
  })
  it('follows a download into the library', () => {
    const download = (state: string, percent = 0) => jobs({ downloads: [{ id: 'a', title: 'S', state, percent, track: null }] })
    expect(tubeState('a', download('queued'))).toBe('I kø til download')
    expect(tubeState('a', download('downloading', 41.6))).toBe('Downloader, 42 %')
    expect(tubeState('a', download('done'))).toBe('I biblioteket')
    expect(tubeState('a', download('failed'))).toBe('Download fejlede')
  })
})
