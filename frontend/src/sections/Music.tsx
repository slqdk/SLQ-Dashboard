/** Musik: the house radio, Søren's Y2KMusicServer, from the dashboard. What plays,
 *  play and pause with a fade, the next song, the volume, a playlist to hear now
 *  and the speakers to hear it on, this device among them. The server does the
 *  fading; everything goes through the dashboard's own API. */
import { useCallback, useRef, useState } from 'react'
import { api } from '../core/api'
import { listen, useListening } from '../core/listen'
import type { MusicState, MusicTrack } from '../core/types'
import { useNow, usePoll } from '../core/usePoll'
import { Dialog, SectionHead } from './common'

const API = '/api/s/music'
const POLL_SECONDS = 4
const VOLUME_WAIT_MS = 400

const newest = (...states: (MusicState | null | undefined)[]) =>
  states.reduce<MusicState | null>((best, s) => (s && (!best || s.at >= best.at) ? s : best), null)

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

export interface Music {
  state: MusicState | null
  busy: string
  problem: string
  swapAt: number
  run: (what: string, path: string, body?: unknown) => Promise<void>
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
    try {
      const next = await api<MusicState>(`${API}/${path}`, { method: 'POST', body })
      setAnswer(next)
      if (next.swapInSec) setSwapAt(Date.now() + next.swapInSec * 1000)
    } catch (exc) {
      setProblem(exc instanceof Error ? exc.message : 'Det lykkedes ikke.')
    }
    setBusy('')
  }, [])
  return { state: newest(start, data, answer), busy, problem, swapAt, run }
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

function Art({ track, size }: { track: MusicTrack | null | undefined; size: number }) {
  const [missing, setMissing] = useState<number | null>(null)
  if (!track || missing === track.id) {
    return <span className="music-art none" style={{ width: size, height: size }}><Icon d={NOTE} size={Math.round(size / 2)} /></span>
  }
  return <img className="music-art" src={`${API}/art/${track.id}`} alt="" width={size} height={size} onError={() => setMissing(track.id)} />
}

function NowPlaying({ state, now }: { state: MusicState | null; now: number }) {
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
      <p className="music-artist">{t.artist}{state.paused ? <span className="meta">, på pause</span> : null}</p>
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
        <Icon d={sounding ? PAUSE : PLAY} size={22} />
      </button>
      <button aria-label="Næste nummer" title="Næste nummer, med crossfade" disabled={off} onClick={() => void music.run('next', 'next')}>
        <Icon d={NEXT} />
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

function Switch({ on, label, busy, disabled, onChange }: {
  on: boolean; label: string; busy?: boolean; disabled?: boolean; onChange: () => void
}) {
  return (
    <button type="button" className="switch" aria-pressed={on} aria-label={label} disabled={disabled} onClick={onChange}>
      <span className="switch-track" aria-hidden="true"><span className="switch-knob" /></span>
      <span className="switch-text">{busy ? 'Vent' : on ? 'Til' : 'Fra'}</span>
    </button>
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

function Speakers({ music }: { music: Music }) {
  const here = useListening()
  const speakers = music.state?.speakers
  const busy = music.busy
  return (
    <section className="music-part" aria-label="Højttalere">
      <h3>Højttalere</h3>
      <ul className="music-speakers">
        <li>
          <span>Lyt på denne enhed</span>
          <Switch on={here.on} label="Lyt på denne enhed" disabled={!music.state?.connected && !here.on} onChange={() => void listen(!here.on)} />
        </li>
        {speakers?.enabled && speakers.items.map((sp) => (
          <li key={sp.id}>
            <span>{sp.name}{sp.model && <span className="meta"> {sp.model}</span>}</span>
            <Switch on={sp.casting} label={sp.name} busy={busy === `speaker:${sp.id}`} disabled={!!busy}
              onChange={() => void music.run(`speaker:${sp.id}`, `speakers/${encodeURIComponent(sp.id)}/${sp.casting ? 'stop' : 'play'}`)} />
          </li>
        ))}
      </ul>
      {here.problem && <p className="problem">{here.problem}</p>}
      {speakers && !speakers.enabled && <p className="note">Cast er slået fra i musikserveren. Det slås til i dens admin under Cast.</p>}
      {speakers?.enabled && !speakers.items.length && <p className="note">Ingen højttalere er tilladt endnu.</p>}
      {!!speakers?.others && <p className="note">{speakers.others} højttalere mere er fundet, men ikke tilladt. Det vælges i musikserverens admin under Cast.</p>}
      {speakers?.enabled && (
        <button disabled={!!busy} onClick={() => void music.run('discover', 'speakers/discover')}>
          {busy === 'discover' ? 'Søger efter højttalere' : 'Søg efter højttalere'}
        </button>
      )}
    </section>
  )
}

function Upcoming({ state }: { state: MusicState | null }) {
  const next = state?.upcoming ?? []
  if (!next.length) return null
  return (
    <section className="music-part" aria-label="Næste i køen">
      <h3>Næste</h3>
      <ol className="music-queue">
        {next.map((e, i) => (
          <li key={`${e.id}-${i}`}>
            <span>{e.title || 'Uden titel'}</span>
            <span className="meta">{e.artist}{e.why ? `, ${e.why}` : ''}{e.from ? ` fra ${e.from}` : ''}</span>
          </li>
        ))}
      </ol>
    </section>
  )
}

/** Everything: on the Musik page, and in the popup from the bar. */
export function MusicPanel({ music }: { music: Music }) {
  const now = useNow(1000).getTime()
  const here = useListening()
  const s = music.state
  return (
    <div className="music-panel">
      <div className="music-head">
        <Art track={s?.track} size={96} />
        <div className="music-head-text">
          <NowPlaying state={s} now={now} />
          <p className="meta">{[s ? playingFrom(s) : '', heardOn(s, here.on)].filter(Boolean).join('. ')}</p>
          <div className="music-controls">
            <Transport music={music} />
            <Volume music={music} />
          </div>
        </div>
      </div>
      {music.problem && <p className="problem">{music.problem}</p>}
      <div className="music-parts">
        <Playlists music={music} now={now} />
        <Speakers music={music} />
        <Upcoming state={s} />
      </div>
    </div>
  )
}

/** The bar at the bottom of the overview, and the popup behind it. */
export function MusicBar({ start, onAuthLost }: { start: MusicState | undefined; onAuthLost: () => void }) {
  const music = useMusic(start, onAuthLost)
  const [open, setOpen] = useState(false)
  const now = useNow(1000).getTime()
  const here = useListening()
  const s = music.state
  const where = heardOn(s, here.on)
  return (
    <section className="music-bar" aria-label="Musik">
      <Art track={s?.track} size={46} />
      <NowPlaying state={s} now={now} />
      <Transport music={music} />
      {music.problem && !open
        ? <p className="problem music-bar-problem" role="alert">{music.problem}</p>
        : <p className="music-where meta">{where || (s?.connected ? 'Ingen højttalere tændt' : '')}</p>}
      <button className="music-open" aria-label="Playlister og højttalere" onClick={() => setOpen(true)} disabled={!s?.address}>
        <Icon d={LIST} /><span className="music-open-text">Playlister og højttalere</span>
      </button>
      {open && (
        <Dialog title="Musik" wide onClose={() => setOpen(false)}>
          <MusicPanel music={music} />
          <div className="dialog-actions">
            <button className="primary" onClick={() => setOpen(false)}>Luk</button>
          </div>
        </Dialog>
      )}
    </section>
  )
}

export function Music({ onAuthLost }: { onAuthLost: () => void }) {
  const music = useMusic(undefined, onAuthLost)
  return (
    <main className="page">
      <SectionHead title="Musik" text="Husets radio. Vælg en playliste, så fader musikserveren over til den." />
      <MusicPanel music={music} />
    </main>
  )
}
