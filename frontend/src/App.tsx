import { useCallback, useEffect, useState } from 'react'
import { Admin } from './admin/Admin'
import { api } from './core/api'
import { clock, longDate } from './core/format'
import { listen, useListening } from './core/listen'
import { Ping } from './core/Ping'
import { readRoute, SECTIONS } from './core/routes'
import { savedTheme, showTheme, THEMES, type Theme } from './core/theme'
import type { User } from './core/types'
import { useNow } from './core/usePoll'
import { Overview } from './overview/Overview'
import { Aktier } from './sections/Aktier'
import { Cameras } from './sections/Cameras'
import { Cars } from './sections/Cars'
import { DkLive } from './sections/DkLive'
import { LateNight } from './sections/LateNight'
import { Links } from './sections/Links'
import { LogMyLife } from './sections/LogMyLife'
import { Music } from './sections/Music'
import { Printers } from './sections/Printers'
import { Calendar, F1, FamilyLog, News, NoAccess } from './sections/Simple'

function useRoute() {
  const [path, setPath] = useState(() => readRoute().path)
  useEffect(() => {
    const onChange = () => {
      setPath(readRoute().path)
      window.scrollTo(0, 0)
    }
    window.addEventListener('hashchange', onChange)
    return () => window.removeEventListener('hashchange', onChange)
  }, [])
  return path
}

function Login({ needsSetup, onDone }: { needsSetup: boolean; onDone: (u: User) => void }) {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [problem, setProblem] = useState('')
  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    try {
      const r = await api<{ user: User }>(needsSetup ? '/api/auth/setup' : '/api/auth/login',
        { method: 'POST', body: { username, password } })
      onDone(r.user)
    } catch (exc) {
      setProblem(exc instanceof Error ? exc.message : 'Det lykkedes ikke.')
    }
  }
  return (
    <main className="login">
      <form onSubmit={submit}>
        <h1>SLQ Dashboard</h1>
        {needsSetup && <p>Første gang: opret administratoren.</p>}
        <label>Brugernavn<input required autoFocus autoComplete="username" value={username} onChange={(e) => setUsername(e.target.value)} /></label>
        <label>Adgangskode<input type="password" required autoComplete={needsSetup ? 'new-password' : 'current-password'} value={password} onChange={(e) => setPassword(e.target.value)} /></label>
        {problem && <p className="problem">{problem}</p>}
        <button type="submit" className="primary">{needsSetup ? 'Opret administrator' : 'Log ind'}</button>
        <a className="note" href="/privacy.html">Privatliv og vilkår</a>
      </form>
    </main>
  )
}

/** While the radio plays in this browser, from any page: one press stops it. */
function Listening() {
  const here = useListening()
  if (!here.on) return null
  return (
    <button className="nav-listen" aria-pressed="true" title="Slå lyden fra på denne enhed" onClick={() => void listen(false)}>
      <span className="nav-listen-bars" aria-hidden="true"><span /><span /><span /></span>Lytter her
    </button>
  )
}

function SmallClock() {
  const now = useNow(1000)
  return (
    <p className="nav-clock">
      <span className="wide">{longDate(now)}</span>
      <span className="short">{now.getDate()}/{now.getMonth() + 1}</span>
      {' '}<time>{clock(now)}</time>
    </p>
  )
}

export function App() {
  const [user, setUser] = useState<User | null>(null)
  const [needsSetup, setNeedsSetup] = useState(false)
  const [ready, setReady] = useState(false)
  const path = useRoute()
  const [theme, setTheme] = useState<Theme>(savedTheme)

  const lost = useCallback(() => setUser(null), [])
  // Admin turned a section on or off: the bar shows what the person may open now.
  const reloadUser = useCallback(async () => {
    try {
      setUser((await api<{ user: User | null }>('/api/auth/status')).user)
    } catch {
      /* the next page load will have it */
    }
  }, [])
  const signedIn = user?.id
  const theirs = user?.theme

  // A person's own choice follows them, whatever this browser showed last.
  useEffect(() => {
    if (signedIn && theirs) setTheme(showTheme(theirs))
  }, [signedIn, theirs])

  const chooseTheme = (id: string) => {
    setTheme(showTheme(id))
    if (user) setUser({ ...user, theme: id })
    void api('/api/me/theme', { method: 'PATCH', body: { theme: id } }).catch(() => undefined)      // this browser has it anyway
  }

  useEffect(() => {
    api<{ needsSetup: boolean; user: User | null }>('/api/auth/status').then((s) => {
      setNeedsSetup(s.needsSetup)
      setUser(s.user)
      setReady(true)
    }, () => setReady(true))
  }, [])

  if (!ready) return null
  if (!user) return <Login needsSetup={needsSetup} onDone={(u) => { setNeedsSetup(false); setUser(u) }} />

  const logout = async () => {
    await api('/api/auth/logout', { method: 'POST' })
    setUser(null)
  }

  const section = SECTIONS.find((s) => s.path === path)
  const allowed = !section || user.sections.includes(section.id)

  return (
    <div className="shell">
      <header className="nav">
        <a className="mark" href="#/" aria-label="Overblik"><img src="/favicon.svg" alt="" width="32" height="32" /></a>
        <nav aria-label="Sektioner">
          <a href="#/" aria-current={path === '' ? 'page' : undefined}>Overblik</a>
          {SECTIONS.filter((s) => user.sections.includes(s.id)).map((s) => (
            <a key={s.id} href={`#/${s.path}`} aria-current={path === s.path ? 'page' : undefined}>{s.title}</a>
          ))}
          {user.role === 'admin' && <a href="#/admin" aria-current={path === 'admin' ? 'page' : undefined}>Admin</a>}
        </nav>
        <div className="nav-right">
          {path !== '' && <SmallClock />}
          <Listening />
          <Ping />
          <select className="nav-theme" aria-label="Tema" value={theme} onChange={(e) => chooseTheme(e.target.value)}>
            {THEMES.map(([id, name]) => <option key={id} value={id}>{name}</option>)}
          </select>
          <button className="nav-user" onClick={() => void logout()} title="Log ud">Log ud <span className="wide">{user.name || user.username}</span></button>
        </div>
      </header>

      {!allowed && <NoAccess />}
      {path === '' && <Overview user={user} theme={theme} onAuthLost={lost} />}
      {allowed && section?.id === 'calendar' && <Calendar onAuthLost={lost} />}
      {allowed && section?.id === 'dklive' && <DkLive onAuthLost={lost} />}
      {allowed && section?.id === 'news' && <News onAuthLost={lost} />}
      {allowed && section?.id === 'logmylife' && <LogMyLife onAuthLost={lost} />}
      {allowed && section?.id === 'aktier' && <Aktier onAuthLost={lost} />}
      {allowed && section?.id === 'cars' && <Cars onAuthLost={lost} />}
      {allowed && section?.id === 'familylog' && <FamilyLog user={user} onAuthLost={lost} />}
      {allowed && section?.id === 'music' && <Music onAuthLost={lost} />}
      {allowed && section?.id === 'f1' && <F1 onAuthLost={lost} />}
      {allowed && section?.id === 'latenight' && <LateNight user={user} onAuthLost={lost} />}
      {allowed && section?.id === 'printers' && <Printers onAuthLost={lost} />}
      {allowed && section?.id === 'cameras' && <Cameras onAuthLost={lost} />}
      {allowed && section?.id === 'links' && <Links onAuthLost={lost} />}
      {path === 'admin' && user.role === 'admin' && <Admin me={user} onAuthLost={lost} onSectionsChanged={() => void reloadUser()} />}
    </div>
  )
}
