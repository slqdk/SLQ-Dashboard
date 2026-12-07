/** The house radio in this browser: "Lyt på denne enhed". One player for the whole
 *  app, outside React, so it keeps playing while the person moves between pages.
 *  The sound comes through the dashboard, behind its login, so it works outside the
 *  house too. */
import { useSyncExternalStore } from 'react'

const STREAM = '/api/s/music/stream'
const RETRIES = 3
const RETRY_MS = 3000

export interface Listening {
  on: boolean
  problem: string
}

let state: Listening = { on: false, problem: '' }
let audio: HTMLAudioElement | null = null
let retries = 0
let retryTimer = 0
let session = 0             // each press counts: an answer to an older press is ignored
const watchers = new Set<() => void>()

function set(next: Listening) {
  state = next
  watchers.forEach((watch) => watch())
}

function drop() {
  window.clearTimeout(retryTimer)
  const player = audio
  audio = null
  if (player) {
    player.onerror = null
    player.onended = null
    player.onplaying = null
    player.pause()
    // Pausing a live broadcast keeps it downloading: only an empty source closes it.
    player.removeAttribute('src')
    player.load()
  }
}

function connect(): Promise<void> {
  drop()
  const player = new Audio()
  player.preload = 'none'
  player.src = `${STREAM}?t=${Date.now()}`     // a new address each time: never from a cache
  const lost = () => {
    if (audio !== player) return
    if (retries < RETRIES) {
      retries += 1
      retryTimer = window.setTimeout(() => { void connect().catch(() => undefined) }, RETRY_MS)
    } else {
      drop()
      set({ on: false, problem: 'Forbindelsen til radioen blev afbrudt.' })
    }
  }
  player.onerror = lost
  player.onended = lost
  player.onplaying = () => { retries = 0 }
  audio = player
  return player.play()
}

export async function listen(on: boolean): Promise<void> {
  session += 1
  const mine = session
  if (!on) {
    drop()
    set({ on: false, problem: '' })
    return
  }
  retries = 0
  set({ on: true, problem: '' })
  try {
    await connect()
  } catch (exc) {
    if (mine !== session) return        // turned off, or on again, while it started
    drop()
    if (exc instanceof DOMException && exc.name === 'NotAllowedError') {
      set({ on: false, problem: 'Browseren tillod ikke lyd. Prøv igen.' })
      return
    }
    set({ on: false, problem: 'Radioen spiller ikke. Undersøger hvorfor.' })
    const reason = await why()
    if (mine === session) set({ on: false, problem: reason })
  }
}

/** What stopped the sound: the dashboard tries the broadcast itself and says what it found. */
async function why(): Promise<string> {
  try {
    const res = await fetch('/api/s/music/stream/check', { credentials: 'same-origin' })
    const found = await res.json() as { ok?: boolean; problem?: string }
    if (found.ok) {
      return 'Musikserveren sender lyd til dashboardet, men den nåede ikke frem til browseren. '
        + 'Det kan være proxyen foran dashboardet, der holder den tilbage.'
    }
    return found.problem || 'Radioen svarer ikke lige nu.'
  } catch {
    return 'Radioen svarer ikke lige nu.'
  }
}

const subscribe = (watch: () => void) => {
  watchers.add(watch)
  return () => { watchers.delete(watch) }
}

export function useListening(): Listening {
  return useSyncExternalStore(subscribe, () => state)
}
