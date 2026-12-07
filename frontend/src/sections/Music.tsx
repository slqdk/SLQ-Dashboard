/** Musik: the house radio, Søren's Y2KMusicServer, from the dashboard. What plays,
 *  play and pause with a fade, the next song, the volume, a playlist to hear now and its
 *  songs, a search through every song with YouTube Music behind it, and the speakers to
 *  hear it on, this device among them. The server does the fading; everything goes
 *  through the dashboard's own API. Made for a finger on the wall screen as much as for
 *  a mouse, so the buttons are big (December 2026). */
import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../core/api'
import { listen, useListening } from '../core/listen'
import type { MusicFound, MusicPlaylistSongs, MusicSong, MusicState, MusicTube, MusicTubeJobs } from '../core/types'
import { useNow, usePoll } from '../core/usePoll'
import { Dialog, SectionHead } from './common'

const API = '/api/s/music'
const POLL_SECONDS = 4
const VOLUME_WAIT_MS = 400
const SEARCH_WAIT_MS = 300        // after the last key
const TUBE_WAIT_MS = 1000         // YouTube by itself, when the library has nothing for the words
const JOBS_EVERY_MS = 2500
const FOLLOWED = ['queued', 'downloading', 'indexing']
const UPCOMING = 3                // songs shown as next in the queue
const SONG_ART = 48               // a song's cover in a list, in CSS pixels
const CLOSE_AFTER_MS = 60 * 60_000  // the popup closes itself after an hour nobody touched it
const TOUCHES = ['pointerdown', 'keydown', 'wheel'] as const

const newest = (...states: (MusicState | null | undefined)[]) =>
  states.reduce<MusicState | null>((best, s) => (s && (!best || s.at >= best.at) ? s : best), null)

const said = (exc: unknown) => (exc instanceof Error ? exc.message : 'Det lykkedes ikke.')
const lower = (text: string) => text.charAt(0).toLowerCase() + text.slice(1)

export const minutes = (seconds: number) => {
  const s = Math.max(0, Math.floor(seconds))
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`
}

/** Where the song is now: what the server said, plus the time since it said it. */
export function position(state: MusicState, now: number): number {
  const t = state.track
  if (!t) return 0
  const since = state.playing && !state.paused ? Math.max(0, (now - state.at) / 1000) : 0
  return t.duration > 0 ? Math.min(t.duration, t.position + since) : t.position + since
}

/** The playlists the music comes from now, by name. */
export function playingFrom(state: MusicState): string {
  const names = (state.playlists ?? []).filter((p) => p.on).map((p) => p.name)
  if (!names.length) return ''
  const list = names.length > 2 ? `${names.slice(0, 2).join(', ')} og ${names.length - 2} til` : names.join(' og ')
  return `Fra ${list}${state.chosen?.length ? '' : ', efter planen'}`
}

/** Where it can be heard: the speakers that play it, and this device. */
export function heardOn(state: MusicState | null, here: boolean): string {
  const names = (state?.speakers?.items ?? []).filter((s) => s.casting).map((s) => s.name)
  if (here) names.push('denne enhed')
  return names.length ? `Spiller på ${names.join(', ')}` : ''
}

/** Whether the library found the words themselves, and not a loosened version of them. */
export const exact = (found: MusicFound | null) => !!found && found.items.length > 0 && !found.loose

const DOWNLOADS: Record<string, string> = {
  queued: 'I kø til download', indexing: 'Lægges i biblioteket', done: 'I biblioteket',
  failed: 'Download fejlede', cancelled: 'Download annulleret',
}

/** What is happening to a YouTube song asked for here, in words. */
export function tubeState(id: string, jobs: MusicTubeJobs | null): string {
  const fetch = jobs?.fetches.find((f) => f.id === id)
  if (fetch?.state === 'henter') return 'Henter fra YouTube'
  if (fetch?.state === 'fejl') return fetch.message || 'Det lykkedes ikke.'
  const download = jobs?.downloads.find((d) => d.id === id)
  if (download) {
    return download.state === 'downloading' ? `Downloader, ${Math.round(download.percent)} %` : DOWNLOADS[download.state] ?? download.state
  }
  return fetch?.state === 'spiller' ? 'Spiller nu' : ''
}

export interface Music {
  state: MusicState | null
  busy: string
  problem: string
  swapAt: number
  /** True when the server did it. */
  run: (what: string, path: string, body?: unknown) => Promise<boolean>
}

export function useMusic(start: MusicState | undefined, onAuthLost: () => void): Music {
  const { data } = usePoll<MusicState>(`${API}/state`, POLL_SECONDS, onAuthLost)
  const [answer, setAnswer] = useState<MusicState | null>(null)
  const [busy, setBusy] = useState('')
  const [problem, setProblem] = useState('')
  const [swapAt, setSwapAt] = useState(0)
  const run = useCallback(async (what: string, path: string, body?: unknown) => {
    setBusy(what)
    setProblem('')
    let done = false
    try {
      const next = await api<MusicState>(`${API}/${path}`, { method: 'POST', body })
      setAnswer(next)
      if (next.swapInSec) setSwapAt(Date.now() + next.swapInSec * 1000)
      done = true
    } catch (exc) {
      setProblem(said(exc))
    }
    setBusy('')
    return done
  }, [])
  return { state: newest(start, data, answer), busy, problem, swapAt, run }
}

// ---- the search: the library first, YouTube Music behind it ------------------------

interface Search {
  q: string
  setQ: (q: string) => void
  words: string
  active: boolean
  found: MusicFound | null
  problem: string
  tube: { query: string; items: MusicTube[] } | null
  tubeBusy: boolean
  tubeProblem: string
  jobs: MusicTubeJobs | null
  searchTube: () => void
  playTube: (t: MusicTube) => void
  download: (t: MusicTube) => void
}

function useSearch(music: Music): Search {
  const [q, setQ] = useState('')
  const words = q.trim().replace(/\s+/g, ' ')
  const latest = useRef(words)
  latest.current = words
  const active = words.length >= 2
  const [found, setFound] = useState<MusicFound | null>(null)
  const [problem, setProblem] = useState('')
  const [tube, setTube] = useState<{ query: string; items: MusicTube[] } | null>(null)
  const [tubeBusy, setTubeBusy] = useState(false)
  const [tubeProblem, setTubeProblem] = useState('')
  const [jobs, setJobs] = useState<MusicTubeJobs | null>(null)

  useEffect(() => {
    setTube(null)
    setTubeProblem('')
    if (words.length < 2) {
      setFound(null)
      setProblem('')
      return
    }
    const timer = window.setTimeout(() => {
      api<MusicFound>(`${API}/search?q=${encodeURIComponent(words)}`)
        .then((f) => { if (f.query === latest.current) { setFound(f); setProblem('') } })
        .catch((exc) => { if (words === latest.current) setProblem(said(exc)) })
    }, SEARCH_WAIT_MS)
    return () => window.clearTimeout(timer)
  }, [words])

  const searchTube = useCallback(() => {
    const asked = latest.current
    if (asked.length < 2) return
    setTubeBusy(true)
    setTubeProblem('')
    api<{ query: string; items: MusicTube[] }>(`${API}/youtube/search?q=${encodeURIComponent(asked)}`)
      .then((t) => { if (t.query === latest.current) setTube(t) })
      .catch((exc) => { if (asked === latest.current) setTubeProblem(said(exc)) })
      .finally(() => setTubeBusy(false))
  }, [])

  // YouTube Music by itself when the library has nothing for the words themselves.
  useEffect(() => {
    if (!found || found.query !== words || exact(found) || tube) return
    const timer = window.setTimeout(searchTube, TUBE_WAIT_MS)
    return () => window.clearTimeout(timer)
  }, [found, words, tube, searchTube])

  // What became of the YouTube songs asked for, followed while any is under way.
  useEffect(() => {
    if (active && !jobs) api<MusicTubeJobs>(`${API}/youtube/jobs`).then(setJobs).catch(() => undefined)
  }, [active, jobs])
  const following = !!jobs && (jobs.fetches.some((f) => f.state === 'henter') || jobs.downloads.some((d) => FOLLOWED.includes(d.state)))
  useEffect(() => {
    if (!following) return
    const timer = window.setInterval(() => {
      api<MusicTubeJobs>(`${API}/youtube/jobs`).then(setJobs).catch(() => undefined)
    }, JOBS_EVERY_MS)
    return () => window.clearInterval(timer)
  }, [following])

  const ask = useCallback(async (path: string) => {
    try {
      setJobs(await api<MusicTubeJobs>(`${API}/${path}`, { method: 'POST' }))
      setTubeProblem('')
    } catch (exc) {
      setTubeProblem(said(exc))
    }
  }, [])
  const playTube = (t: MusicTube) => {
    // Downloaded already: it is in the library, so it plays at once.
    const track = jobs?.downloads.find((d) => d.id === t.id && d.state === 'done')?.track
    if (track) void music.run(`song:${track}`, `tracks/${track}/play`)
    else void ask(`youtube/${t.id}/play`)
  }
  const download = (t: MusicTube) => void ask(`youtube/${t.id}/download`)

  return { q, setQ, words, active, found, problem, tube, tubeBusy, tubeProblem, jobs, searchTube, playTube, download }
}

// ---- the pieces --------------------------------------------------------------------

const PLAY = 'M8 5.5v13l10.5-6.5z'
const PAUSE = 'M7 5h3.8v14H7zm6.2 0H17v14h-3.8z'
const NEXT = 'M5.5 6l9 6-9 6zM16 6h2.5v12H16z'
const NOTE = 'M10 4v10.3a3.5 3.5 0 1 0 2 3.2V8h5V4z'
const LIST = 'M4 6h16v2H4zm0 5h16v2H4zm0 5h10v2H4z'

const Icon = ({ d, size = 20 }: { d: string; size?: number }) => (
  <svg viewBox="0 0 24 24" width={size} height={size} aria-hidden="true"><path d={d} fill="currentColor" /></svg>
)

/** A song's cover, made small on the dashboard (`ask` is the pixels it is made at, twice the
 *  size shown for a sharp screen), or a note when the song has none. */
function Art({ id, size, ask, lazy }: { id: number | null | undefined; size: number; ask: 96 | 128 | 256; lazy?: boolean }) {
  const [missing, setMissing] = useState<number | null>(null)
  if (id == null || missing === id) {
    return <span className="music-art none" style={{ width: size, height: size }}><Icon d={NOTE} size={Math.round(size / 2)} /></span>
  }
  return (
    <img className="music-art" src={`${API}/art/${id}?size=${ask}`} alt="" width={size} height={size}
      loading={lazy ? 'lazy' : undefined} decoding="async" onError={() => setMissing(id)} />
  )
}

function NowPlaying({ state, now, from }: { state: MusicState | null; now: number; from?: string }) {
  const t = state?.track
  if (!state || !t) {
    const text = !state ? 'Henter musikken.' : !state.address ? 'Musikserveren er ikke sat op.'
      : !state.connected ? state.error || 'Musikserveren svarer ikke.' : 'Intet spiller lige nu.'
    return <div className="music-now"><p className="music-title quiet">{text}</p></div>
  }
  const at = position(state, now)
  const share = t.duration > 0 ? Math.min(100, (at / t.duration) * 100) : 0
  return (
    <div className="music-now">
      <p className="music-title">{t.title || 'Uden titel'}</p>
      <p className="music-artist">
        {t.artist}{from ? <span className="meta">, {from}</span> : null}{state.paused ? <span className="meta">, på pause</span> : null}
      </p>
      {t.duration > 0 && (
        <div className="music-time">
          <span className="music-progress" role="progressbar" aria-label="Hvor langt nummeret er" aria-valuemin={0}
            aria-valuemax={Math.round(t.duration)} aria-valuenow={Math.round(at)} aria-valuetext={`${minutes(at)} af ${minutes(t.duration)}`}>
            <span style={{ width: `${share}%` }} />
          </span>
          <span className="meta">{minutes(at)} / {minutes(t.duration)}</span>
        </div>
      )}
    </div>
  )
}

function Transport({ music }: { music: Music }) {
  const s = music.state
  const sounding = !!s?.playing && !s?.paused
  const off = !s?.connected || !!music.busy
  return (
    <div className="music-transport">
      <button className="music-play" aria-label={sounding ? 'Pause' : 'Afspil'} title={sounding ? 'Pause, med fade' : 'Afspil'}
        disabled={off} onClick={() => void music.run(sounding ? 'pause' : 'play', sounding ? 'pause' : 'play')}>
        <Icon d={sounding ? PAUSE : PLAY} size={28} />
      </button>
      <button aria-label="Næste nummer" title="Næste nummer, med crossfade" disabled={off} onClick={() => void music.run('next', 'next')}>
        <Icon d={NEXT} size={24} />
      </button>
    </div>
  )
}

function Volume({ music }: { music: Music }) {
  const [value, setValue] = useState<number | null>(null)
  const timer = useRef(0)
  const shown = value ?? music.state?.volume ?? 100
  const change = (percent: number) => {
    setValue(percent)
    window.clearTimeout(timer.current)
    timer.current = window.setTimeout(() => {
      void music.run('volume', 'volume', { percent }).then(() => setValue(null))
    }, VOLUME_WAIT_MS)
  }
  return (
    <label className="music-volume">
      <span>Lydstyrke</span>
      <input type="range" min={10} max={100} step={5} value={shown} disabled={!music.state?.connected}
        aria-valuetext={`${shown} procent`} onChange={(e) => change(Number(e.target.value))} />
      <span className="meta">{shown} %</span>
    </label>
  )
}

/** One song: play it now, or put it next in the queue. */
function SongRow({ song, music, queued, onNext }: { song: MusicSong; music: Music; queued: boolean; onNext: () => void }) {
  const playing = music.state?.track?.id === song.id
  return (
    <li className={playing ? 'music-song playing' : 'music-song'}>
      <Art id={song.id} size={SONG_ART} ask={96} lazy />
      <span className="music-song-text">
        <span className="music-song-title">{song.title || 'Uden titel'}</span>
        <span className="meta">{[song.artist, song.duration ? minutes(song.duration) : '', playing ? 'spiller nu' : ''].filter(Boolean).join(', ')}</span>
      </span>
      <span className="music-song-actions">
        <button disabled={!!music.busy || queued} onClick={onNext}>{queued ? 'I køen' : 'Som næste'}</button>
        <button className="primary" disabled={!!music.busy} onClick={() => void music.run(`song:${song.id}`, `tracks/${song.id}/play`)}>
          {music.busy === `song:${song.id}` ? 'Vent' : 'Spil nu'}
        </button>
      </span>
    </li>
  )
}

function Songs({ songs, music }: { songs: MusicSong[]; music: Music }) {
  const [queued, setQueued] = useState<number[]>([])
  return (
    <ul className="music-songs">
      {songs.map((song) => (
        <SongRow key={song.id} song={song} music={music} queued={queued.includes(song.id)}
          onNext={() => void music.run(`next:${song.id}`, `tracks/${song.id}/next`).then((done) => {
            if (done) setQueued((q) => [...q, song.id])
          })} />
      ))}
    </ul>
  )
}

function TubeRow({ tube, search, music }: { tube: MusicTube; search: Search; music: Music }) {
  const state = tubeState(tube.id, search.jobs)
  const failed = search.jobs?.fetches.some((f) => f.id === tube.id && f.state === 'fejl')
  const fetching = !!search.jobs?.fetches.some((f) => f.state === 'henter')
  const download = search.jobs?.downloads.find((d) => d.id === tube.id)
  const downloading = !!download && download.state !== 'failed' && download.state !== 'cancelled'
  return (
    <li className="music-song">
      <Art id={null} size={SONG_ART} ask={96} />
      <span className="music-song-text">
        <span className="music-song-title">{tube.title || 'Uden titel'}</span>
        <span className="meta">{[tube.artist, tube.duration ? minutes(tube.duration) : ''].filter(Boolean).join(', ')}</span>
        {state && <span className={failed ? 'problem' : 'music-song-state'}>{state}</span>}
      </span>
      <span className="music-song-actions">
        <button disabled={downloading} onClick={() => search.download(tube)}>Download</button>
        <button className="primary" disabled={fetching || !!music.busy} onClick={() => search.playTube(tube)}>Spil nu</button>
      </span>
    </li>
  )
}

function SearchBox({ search }: { search: Search }) {
  return (
    <div className="music-search" role="search">
      <input type="search" value={search.q} placeholder="Søg i alle sange" aria-label="Søg i alle sange"
        enterKeyHint="search" autoComplete="off" spellCheck={false} onChange={(e) => search.setQ(e.target.value)}
        onKeyDown={(e) => { if (e.key === 'Enter' && !exact(search.found)) search.searchTube() }} />
      {search.q && <button type="button" onClick={() => search.setQ('')}>Ryd</button>}
    </div>
  )
}

function SearchResults({ search, music }: { search: Search; music: Music }) {
  const f = search.found?.query === search.words ? search.found : null
  const tube = search.tube?.query === search.words ? search.tube : null
  return (
    <section className="music-results" aria-label="Fundne sange">
      <h3>I biblioteket</h3>
      {search.problem && <p className="problem">{search.problem}</p>}
      {!f && !search.problem && <p className="note">Søger.</p>}
      {f?.loose && <p className="note">Ingen sange passer på alle ordene. Her er dem med »{f.loose}«.</p>}
      {f && !f.items.length && <p className="note">Ingen sange i biblioteket passer.</p>}
      {f && <Songs key={f.query} songs={f.items} music={music} />}
      {f && f.total > f.items.length && <p className="note">{f.total - f.items.length} sange mere passer. Skriv flere ord.</p>}

      <h3>YouTube Music</h3>
      {search.tubeProblem && <p className="problem">{search.tubeProblem}</p>}
      {tube ? (
        tube.items.length ? (
          <ul className="music-songs">{tube.items.map((t) => <TubeRow key={t.id} tube={t} search={search} music={music} />)}</ul>
        ) : <p className="note">YouTube Music fandt intet.</p>
      ) : search.tubeBusy ? <p className="note">Søger på YouTube Music. Det tager et øjeblik.</p>
        : <button onClick={search.searchTube}>Søg på YouTube Music</button>}
      {tube && !!tube.items.length && (
        <p className="note">Spil nu henter sangen til musikserveren og spiller den med det samme. Download lægger den i biblioteket for altid.</p>
      )}
    </section>
  )
}

function Playlists({ music, now }: { music: Music; now: number }) {
  const s = music.state
  const lists = s?.playlists ?? []
  const chosen = s?.chosen ?? []
  const left = Math.ceil((music.swapAt - now) / 1000)
  if (!s?.connected) return null
  return (
    <section className="music-part" aria-label="Playlister">
      <h3>Playlister</h3>
      <p className="note" aria-live="polite">
        {left > 0 ? `Skifter om ${left} sekunder, med crossfade.`
          : chosen.length ? 'Valgt her. Tilbage til planen giver musikken tilbage til tidsplanen.'
            : 'Tidsplanen bestemmer. Tryk en playliste for at høre den nu.'}
      </p>
      {lists.length ? (
        <ul className="music-lists">
          {lists.map((p) => (
            <li key={p.id}>
              <button aria-pressed={p.on} disabled={!!music.busy} onClick={() => void music.run('playlist', 'playlist', { ids: [p.id] })}>
                <span className="music-list-name">{p.name}</span>
                <span className="meta">{p.on ? 'spiller nu' : p.scheduled ? 'i tidsplanen nu' : `${p.count} numre`}</span>
              </button>
            </li>
          ))}
        </ul>
      ) : <p className="empty">Musikserveren har ingen playlister.</p>}
      {chosen.length > 0 && (
        <button disabled={!!music.busy} onClick={() => void music.run('playlist', 'playlist', { ids: [] })}>Tilbage til planen</button>
      )}
    </section>
  )
}

/** The songs of the playlists chosen by hand, to scroll through. Not for the schedule's
 *  own: those change with the hour. */
function ChosenSongs({ music }: { music: Music }) {
  const key = (music.state?.chosen ?? []).join()
  const [lists, setLists] = useState<MusicPlaylistSongs[]>([])
  const [problem, setProblem] = useState('')
  useEffect(() => {
    setLists([])
    setProblem('')
    if (!key) return
    let gone = false
    Promise.all(key.split(',').map((id) => api<MusicPlaylistSongs>(`${API}/playlists/${id}`)))
      .then((got) => { if (!gone) setLists(got) })
      .catch((exc) => { if (!gone) setProblem(said(exc)) })
    return () => { gone = true }
  }, [key])
  if (!key) return null
  return (
    <section className="music-part music-picked" aria-label="Sangene i den valgte playliste">
      {lists.map((l) => (
        <div key={l.id} className="music-chosen">
          <h3>I {l.name}</h3>
          <p className="note">{l.items.length} sange. Spil en nu, eller læg den som næste i køen.</p>
          <Songs songs={l.items} music={music} />
        </div>
      ))}
      {!lists.length && !problem && <p className="note">Henter sangene.</p>}
      {problem && <p className="problem">{problem}</p>}
    </section>
  )
}

/** The next few songs, a line each: the songs to pick from get the room. */
function Upcoming({ state }: { state: MusicState | null }) {
  const next = (state?.upcoming ?? []).slice(0, UPCOMING)
  if (!next.length) return null
  return (
    <section className="music-part" aria-label="Næste i køen">
      <h3>Næste</h3>
      <ol className="music-queue">
        {next.map((e, i) => (
          <li key={`${e.id}-${i}`}>
            <span className="music-queue-title">{e.title || 'Uden titel'}</span>
            <span className="meta">{e.artist}{e.why ? `, ${e.why}` : ''}{e.from ? ` fra ${e.from}` : ''}</span>
          </li>
        ))}
      </ol>
    </section>
  )
}

/** A speaker as one big button: the whole tile turns it on and off. */
function SpeakerTile({ name, model, on, busy, disabled, onClick }: {
  name: string; model?: string; on: boolean; busy?: boolean; disabled?: boolean; onClick: () => void
}) {
  return (
    <button type="button" className="speaker-tile" aria-pressed={on} disabled={disabled} onClick={onClick}>
      <span className="speaker-name">{name}{model ? <span className="meta">{model}</span> : null}</span>
      <span className="switch-track" aria-hidden="true"><span className="switch-knob" /></span>
      <span className="switch-text">{busy ? 'Vent' : on ? 'Til' : 'Fra'}</span>
    </button>
  )
}

function Speakers({ music }: { music: Music }) {
  const here = useListening()
  const speakers = music.state?.speakers
  const busy = music.busy
  return (
    <section className="music-speakers" aria-label="Højttalere">
      <h3>Højttalere</h3>
      <div className="speaker-tiles">
        <SpeakerTile name="Lyt på denne enhed" on={here.on} disabled={!music.state?.connected && !here.on} onClick={() => void listen(!here.on)} />
        {speakers?.enabled && speakers.items.map((sp) => (
          <SpeakerTile key={sp.id} name={sp.name} model={sp.model} on={sp.casting} busy={busy === `speaker:${sp.id}`} disabled={!!busy}
            onClick={() => void music.run(`speaker:${sp.id}`, `speakers/${encodeURIComponent(sp.id)}/${sp.casting ? 'stop' : 'play'}`)} />
        ))}
      </div>
      {here.problem && <p className="problem">{here.problem}</p>}
      {speakers && !speakers.enabled && <p className="note">Cast er slået fra i musikserveren. Det slås til i dens admin under Cast.</p>}
      {speakers?.enabled && !speakers.items.length && <p className="note">Ingen højttalere er tilladt endnu.</p>}
      {!!speakers?.others && <p className="note">{speakers.others} højttalere mere er fundet, men ikke tilladt. Det vælges i musikserverens admin under Cast.</p>}
    </section>
  )
}

/** Everything: on the Musik page, and in the popup from the bar. The search at the top,
 *  the speakers at the bottom (Søren, December 2026). */
export function MusicPanel({ music, onClose }: { music: Music; onClose?: () => void }) {
  const now = useNow(1000).getTime()
  const search = useSearch(music)
  const s = music.state
  return (
    <div className="music-panel">
      {(s?.connected || onClose) && (
        <div className="music-top">
          {s?.connected && <SearchBox search={search} />}
          {/* At the top, by the search: after it in the order, so the search box gets the focus */}
          {onClose && <button className="primary music-close" onClick={onClose}>Luk</button>}
        </div>
      )}
      {/* One row: the speakers below say where it plays, so the head need not (Søren: the
          head and the queue took too much room) */}
      <div className="music-head">
        <Art id={s?.track?.id} size={64} ask={128} />
        <NowPlaying state={s} now={now} from={s ? lower(playingFrom(s)) : ''} />
        <Transport music={music} />
        <Volume music={music} />
      </div>
      {music.problem && <p className="problem">{music.problem}</p>}
      {search.active ? <SearchResults search={search} music={music} /> : (
        <div className="music-parts">
          <Playlists music={music} now={now} />
          <div className="music-side">
            <Upcoming state={s} />
            <ChosenSongs music={music} />
          </div>
        </div>
      )}
      <Speakers music={music} />
    </div>
  )
}

/** The bar at the bottom of the overview, and the popup behind it. */
export function MusicBar({ start, onAuthLost }: { start: MusicState | undefined; onAuthLost: () => void }) {
  const music = useMusic(start, onAuthLost)
  const [open, setOpen] = useState(false)
  // Left open on the wall screen, the popup closes itself after an hour without a touch.
  useEffect(() => {
    if (!open) return
    let timer = window.setTimeout(() => setOpen(false), CLOSE_AFTER_MS)
    const touched = () => {
      window.clearTimeout(timer)
      timer = window.setTimeout(() => setOpen(false), CLOSE_AFTER_MS)
    }
    TOUCHES.forEach((kind) => document.addEventListener(kind, touched, { passive: true }))
    return () => {
      window.clearTimeout(timer)
      TOUCHES.forEach((kind) => document.removeEventListener(kind, touched))
    }
  }, [open])
  const now = useNow(1000).getTime()
  const here = useListening()
  const s = music.state
  const where = heardOn(s, here.on)
  return (
    <section className="music-bar" aria-label="Musik">
      <Art id={s?.track?.id} size={56} ask={128} />
      <NowPlaying state={s} now={now} />
      <Transport music={music} />
      {(music.problem || here.problem) && !open
        ? <p className="problem music-bar-problem" role="alert">{music.problem || here.problem}</p>
        : <p className="music-where meta">{where || (s?.connected ? 'Ingen højttalere tændt' : '')}</p>}
      <button className="music-open" aria-label="Playlister og højttalere" onClick={() => setOpen(true)} disabled={!s?.address}>
        <Icon d={LIST} size={24} /><span className="music-open-text">Playlister og højttalere</span>
      </button>
      {open && (
        <Dialog title="Musik" wide className="music-dialog" onClose={() => setOpen(false)}>
          <MusicPanel music={music} onClose={() => setOpen(false)} />
        </Dialog>
      )}
    </section>
  )
}

export function Music({ onAuthLost }: { onAuthLost: () => void }) {
  const music = useMusic(undefined, onAuthLost)
  return (
    <main className="page">
      <SectionHead title="Musik" text="Husets radio. Vælg en playliste, så fader musikserveren over til den. Søg i alle sange, og find det på YouTube Music, når biblioteket ikke har det." />
      <MusicPanel music={music} />
    </main>
  )
}
