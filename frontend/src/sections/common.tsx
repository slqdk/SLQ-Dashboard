import { useEffect, useRef, useState } from 'react'

export function SectionHead({ title, text, children }: {
  title: string; text?: string; children?: React.ReactNode
}) {
  return (
    <header className="section-head">
      <div>
        <h1>{title}</h1>
        {text && <p>{text}</p>}
      </div>
      {children && <div className="section-actions">{children}</div>}
    </header>
  )
}

/** The colour of a calendar, as in Google's own. */
export function CalendarDot({ color, name }: { color: string; name?: string }) {
  return <span className="cal-dot" style={color ? { background: color } : undefined} title={name} aria-hidden="true" />
}

/** A native <dialog>: focus, Esc and the backdrop come with it. */
export function Dialog({ title, wide, className, onClose, children }: {
  title: string; wide?: boolean; className?: string; onClose: () => void; children: React.ReactNode
}) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const node = ref.current
    if (!node || node.open) return
    node.showModal()
    // On a touch screen a text box with the focus opens the keyboard over half the screen,
    // as on the wall screen: there the dialog keeps the focus until a box is tapped.
    const box = document.activeElement
    if ((box instanceof HTMLInputElement || box instanceof HTMLTextAreaElement) && window.matchMedia?.('(pointer: coarse)').matches) {
      node.focus()
    }
  }, [])
  return (
    <dialog ref={ref} className={[wide ? 'wide' : '', className ?? ''].join(' ').trim() || undefined} tabIndex={-1}
      onClose={onClose} onCancel={onClose}>
      <h2>{title}</h2>
      {children}
    </dialog>
  )
}

/** A file sent as the request body to an import that answers how it went. */
export function FileImport({ title, url, label, accept, onClose, onDone, children }: {
  title: string; url: string; label: string; accept: string; onClose: () => void; onDone: () => void
  children: React.ReactNode
}) {
  const [problem, setProblem] = useState('')
  const [result, setResult] = useState('')
  const [busy, setBusy] = useState(false)

  const send = async (file: File | undefined) => {
    if (!file) return
    setBusy(true)
    setProblem('')
    setResult('')
    try {
      const res = await fetch(url, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/octet-stream' }, body: file })
      const data = await res.json().catch(() => ({}))         // a proxy in front answers in HTML
      if (!res.ok) throw new Error(typeof data.detail === 'string' ? data.detail : res.status === 413 ? 'Filen er for stor.' : 'Importen lykkedes ikke.')
      setResult(`${data.added} nye, ${data.updated} opdaterede, ${data.same} havde du allerede.${data.files ? ` ${data.files} billeder og ruter kom med.` : ''}${data.skipped ? ` ${data.skipped} rækker kunne ikke læses.` : ''}`)
      onDone()
    } catch (exc) {
      setProblem(exc instanceof Error ? exc.message : 'Importen lykkedes ikke.')
    }
    setBusy(false)
  }

  return (
    <Dialog title={title} onClose={onClose}>
      {children}
      <label>{label}
        <input type="file" accept={accept} disabled={busy} onChange={(e) => void send(e.target.files?.[0])} />
      </label>
      {busy && <p className="note">Importerer.</p>}
      {result && <p className="lead">{result}</p>}
      {problem && <p className="problem">{problem}</p>}
      <div className="dialog-actions">
        <button onClick={onClose}>Luk</button>
      </div>
    </Dialog>
  )
}
