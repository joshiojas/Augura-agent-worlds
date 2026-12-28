// The small pieces everything is made of.
import { useEffect, useId, useRef, useState, type ReactNode } from 'react'
import { act, type Answer } from './live.ts'
import type { Do } from './types.ts'

const ICONS = {
  story: 'M4 5.5C7 4 10 4.5 12 6c2-1.500 5-2 8-.5v13c-3-1.500-6-1-8 .5c-2-1.500-5-2-8-.5zM12 6v13',
  chats:
    'M7 4h10a2 2 0 0 1 2 2v7a2 2 0 0 1-2 2h-5l-4.500 4v-4H7a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2zM8.500 8.500h7' +
    'M8.500 11.500h4.500',
  board: 'M4 5h16v11H4zM8 9h8M8 12h5M8 16l-2 4M16 16l2 4',
  pen: 'M5 19l1-4L16.500 4.500l3 3L9 18zM14 7l3 3',
  coin: 'M12 4a8 8 0 1 0 0 16a8 8 0 0 0 0-16zM9 8.500h6M9 11.300h6M9.500 8.500c5 0 5 5.500 0 5.500l4.500 3.500',
  pin: 'M8 4h8l-1.500 6l3 3.500h-11l3-3.500zM12 13.500V20',
  back: 'M14.500 5l-7 7l7 7',
  next: 'M9.500 5l7 7l-7 7',
  close: 'M6 6l12 12M18 6L6 18',
  check: 'M5 12.500l4.500 4.500L19 7',
  pause: 'M8.500 5.500v13M15.500 5.500v13',
  play: 'M8 5.500v13l10.500-6.500z',
  gear: 'M5 7h9M18 7h1M5 12h2M11 12h8M5 17h7M16 17h3M16 5v4M9 10v4M14 15v4',
  steps:
    'M8 4.500c2 0 2.500 2.500 2 5.500H6.500C5.500 7 6 4.500 8 4.500zM7 12h3c0 2.500-3 2.500-3 0zM16 8' +
    'c2 0 2.500 2.500 1.500 5.500H14C13.500 10.500 14 8 16 8zM14 15.500h3c0 2.500-3 2.500-3 0z',
  cup: 'M6 8h10v6a4 4 0 0 1-4 4h-2a4 4 0 0 1-4-4zM16 9.500h2.500v4H16M9 3.500v2M13 3.500v2',
  work: 'M4 8.500h16v10H4zM9 8.500V6h6v2.500M4 13h16',
  moon: 'M18.500 14.500A7.500 7.500 0 1 1 10 5a6 6 0 0 0 8.500 9.500z',
  sun:
    'M12 8a4 4 0 1 0 0 8a4 4 0 0 0 0-8zM12 3v2M12 19v2M3 12h2M19 12h2M5.500 5.500L7 7M17 17l1.500 1.500' +
    'M18.500 5.500L17 7M7 17l-1.500 1.500',
  room: 'M5 20V9.500L12 4l7 5.500V20zM10 20v-6h4v6',
  file: 'M7 4h7l4 4v12H7zM14 4v4h4',
  computer: 'M5 5h14v10H5zM3.500 19h17M8 9l2 1.500L8 12M12 12h3',
  people:
    'M9 11a3 3 0 1 0 0-6a3 3 0 0 0 0 6zM3.500 19c0-7 11-7 11 0M16 11a2.500 2.500 0 1 0-1-4.800M17 13.500' +
    'c2.500.3 3.500 2.500 3.500 5',
  lamp: 'M12 3v4M7 13c0-8 10-8 10 0zM10 13a2 2 0 0 0 4 0M12 18v2.500M7 17l-1.500 1.500M17 17l1.500 1.500',
  copy: 'M8 8h11v12H8zM5 16V4h11',
  out: 'M10 5H5v14h14v-5M13 5h6v6M19 5l-8.500 8.500',
  bolt: 'M13 3L6 13.500h5L10 21l8-11h-5z',
  warn: 'M12 4l9 16H3zM12 10v4.500M12 17v.5',
} as const
export type IconName = keyof typeof ICONS

export const Icon = ({ name }: { name: IconName }) => (
  <svg className="icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false">
    <path d={ICONS[name]} />
  </svg>
)

/** One thing asked of the engine: busy while it runs, and its words afterwards. */
export function useAct(): {
  busy: boolean
  answer: Answer | null
  run: (what: Do) => Promise<Answer>
  clear: () => void
} {
  const [busy, setBusy] = useState(false)
  const [answer, setAnswer] = useState<Answer | null>(null)
  const alive = useRef(true)
  useEffect(() => {
    alive.current = true
    return () => {
      alive.current = false
    }
  }, [])
  const run = async (what: Do) => {
    setBusy(true)
    setAnswer(null)
    const got = await act(what)
    if (alive.current) {
      setBusy(false)
      setAnswer(got)
    }
    return got
  }
  return { busy, answer, run, clear: () => setAnswer(null) }
}

/** What came of it. Read out by a screen reader as soon as it's there. */
export const Outcome = ({ answer, good = true }: { answer: Answer | null; good?: boolean }) => (
  <div role="status" className="outcome">
    {answer?.words && (!answer.ok || good) && (
      <p className={answer.ok ? 'said-good' : 'said-bad'}>
        {!answer.ok && <Icon name="warn" />}
        {answer.words}
      </p>
    )}
    {answer && !answer.ok && !answer.words && (
      <p className="said-bad">
        <Icon name="warn" />
        That didn't work. Try it once more.
      </p>
    )}
  </div>
)

export function Dialog({
  title,
  onClose,
  children,
  wide = false,
}: {
  title: string
  onClose: () => void
  children: ReactNode
  wide?: boolean
}) {
  const ref = useRef<HTMLDialogElement>(null)
  const id = useId()
  const close = useRef(onClose)
  close.current = onClose
  useEffect(() => {
    const box = ref.current
    if (!box) return
    const before = document.activeElement
    if (!box.open) box.showModal()
    return () => {
      box.close()
      if (before instanceof HTMLElement && before.isConnected) before.focus()
    }
  }, [])
  return (
    <dialog
      ref={ref}
      aria-labelledby={id}
      className={wide ? 'dialog dialog-wide' : 'dialog'}
      onCancel={(event) => {
        event.preventDefault()
        close.current()
      }}
      onMouseDown={(event) => {
        if (event.target === ref.current) close.current()
      }}>
      <div className="dialog-in">
        <header>
          <h2 id={id}>{title}</h2>
          <button type="button" className="round" onClick={onClose} aria-label="Close">
            <Icon name="close" />
          </button>
        </header>
        {children}
      </div>
    </dialog>
  )
}

export function Copy({ text }: { text: string }) {
  const [done, set] = useState<'' | 'copied' | 'marked'>('')
  const ref = useRef<HTMLElement>(null)
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text)
      set('copied')
    } catch {
      const range = document.createRange()
      if (ref.current) range.selectNodeContents(ref.current)
      getSelection()?.removeAllRanges()
      getSelection()?.addRange(range)
      set('marked')
    }
    setTimeout(() => set(''), 2500)
  }
  return (
    <div className="command">
      <code ref={ref} tabIndex={0}>
        {text}
      </code>
      <button type="button" className="button small" onClick={copy}>
        <Icon name={done === 'copied' ? 'check' : 'copy'} />
        {done === 'copied' ? 'Copied' : done === 'marked' ? 'Marked, copy it' : 'Copy'}
      </button>
    </div>
  )
}

export const Out = ({ to, children }: { to: string; children: ReactNode }) => (
  <a href={safeLink(to)} target="_blank" rel="noopener noreferrer">
    {children}
    <Icon name="out" />
    <span className="hidden"> (opens another page)</span>
  </a>
)

/** Only real web addresses. Everything else, "javascript:" for instance, leads nowhere. */
export const safeLink = (to: string): string | undefined => (/^https:\/\/[^\s]+$/i.test(to) ? to : undefined)

export const Dots = () => (
  <span className="dots" aria-hidden="true">
    <i />
    <i />
    <i />
  </span>
)

/** A row of buttons of which one is chosen, with the keys of a radio group. */
export function Choice<T extends string>({
  name,
  label,
  value,
  options,
  onChange,
}: {
  name: string
  label: string
  value: T
  options: { id: T; title: string; words?: string }[]
  onChange: (id: T) => void
}) {
  return (
    <fieldset className="choice">
      <legend>{label}</legend>
      <div className="choice-row">
        {options.map((one) => (
          <label key={one.id} className="chip">
            <input
              type="radio"
              name={name}
              value={one.id}
              checked={value === one.id}
              onChange={() => onChange(one.id)}
            />
            <span>
              <b>{one.title}</b>
              {one.words && <small>{one.words}</small>}
            </span>
          </label>
        ))}
      </div>
    </fieldset>
  )
}
