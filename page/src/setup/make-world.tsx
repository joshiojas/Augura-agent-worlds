// A world of your own, made by talking. What the AI writes comes back in the state: the talk, who lives there so far, and
// what it is writing right now.
import { useEffect, useRef, useState, type KeyboardEvent } from 'react'
import { Dialog, Dots, Icon, Outcome, useAct } from '../bits.tsx'
import { Face } from '../people/face.tsx'
import type { Do, Making, Sketch } from '../types.ts'
import { listed } from '../words.ts'

const IDEAS = [
  'A night train where the cook is hiding something',
  'A small hotel in the mountains, snowed in for a week',
  'Four neighbours who share one garden and one secret',
]

function SoFar({ sketch }: { sketch: Sketch }) {
  return (
    <section className="sketch" aria-label="The world so far">
      <b className="sign">{sketch.title}</b>
      <p>{sketch.line}</p>
      {sketch.people.length > 0 && (
        <ul className="cast">
          {sketch.people.map((one) => (
            <li key={one.id}>
              <Face who={one} world={sketch.id} />
              <span>
                <b>{one.name}</b>
                <small>{one.role}</small>
              </span>
            </li>
          ))}
        </ul>
      )}
      <small className="quiet">
        They run into each other at {listed(sketch.places.map((one) => one.name))}. The story opens at {sketch.begins}.
      </small>
    </section>
  )
}

/** What is being written right now, and how much of it is done. */
const Writing = ({ making }: { making: Making }) => (
  <li className="bubble-row first">
    <div className="bubble writing">
      <p>
        {making.words}
        <Dots />
      </p>
      {making.of > 1 && (
        <progress value={making.done} max={making.of} aria-label={`${making.done} of ${making.of} things are written`} />
      )}
    </div>
  </li>
)

export function MakeWorld({ making, onGone }: { making: Making; onGone: () => void }) {
  const { busy, answer, run } = useAct()
  const [sure, setSure] = useState(false)
  const end = useRef<HTMLDivElement>(null)
  const log = useRef<HTMLOListElement>(null)
  const { talk, state } = making
  const newest = talk.at(-1)?.id ?? 0
  const silent = !talk.some((one) => one.who === 'you')
  useEffect(() => {
    end.current?.scrollIntoView({ block: 'end' })
  }, [newest, state])
  // The button is gone in a moment, and with it the place of whoever uses a keyboard or a screen reader
  const press = (what: Do) => {
    log.current?.focus({ preventScroll: true })
    void run(what)
  }
  const drop = async () => {
    if ((await run({ do: 'make_drop', sure: true })).ok) onGone()
  }
  return (
    <div className="stack making">
      {making.hint && <p className="fair">{making.hint}</p>}
      {making.draft && <SoFar sketch={making.draft} />}
      <ol className="bubbles" role="log" aria-label="What was said" tabIndex={-1} ref={log}>
        {talk.map((one, i) => {
          const first = talk[i - 1]?.who !== one.who
          const who = one.who === 'you' ? 'You' : 'The writer'
          return (
            <li key={one.id} className={`bubble-row ${one.who === 'you' ? 'right' : ''} ${first ? 'first' : ''}`}>
              <div className="bubble">
                {first ? <b className="name">{who}</b> : <span className="hidden">{who}: </span>}
                <p>{one.say}</p>
              </div>
            </li>
          )
        })}
        {state === 'busy' && <Writing making={making} />}
      </ol>
      {state === 'stuck' && (
        <div className="said-bad stuck" role="alert">
          <Icon name="warn" />
          <div className="stack">
            <p>{making.words}</p>
            <button
              type="button"
              className="button small"
              disabled={busy}
              onClick={() => press({ do: 'make_again' })}>
              Try again
            </button>
          </div>
        </div>
      )}
      {silent && !making.begun && (
        <div className="ideas" role="group" aria-label="Ideas to begin with">
          {IDEAS.map((idea) => (
            <button
              key={idea}
              type="button"
              className="button small"
              disabled={busy}
              onClick={() => press({ do: 'make_say', words: idea })}>
              {idea}
            </button>
          ))}
        </div>
      )}
      <Outcome answer={answer} good={false} />
      <div className="buttons">
        {!making.begun && (
          <button type="button" className="button small" disabled={busy} onClick={() => press({ do: 'make_write' })}>
            {silent ? 'Surprise me' : 'No more questions, write it'}
          </button>
        )}
        {making.undo && (
          <button type="button" className="button small" disabled={busy} onClick={() => press({ do: 'make_undo' })}>
            Undo the last change
          </button>
        )}
        <button type="button" className="button small plain" disabled={busy} onClick={() => setSure(true)}>
          {making.saved ? 'Forget these changes' : 'Throw it away'}
        </button>
      </div>
      {!making.begun && (
        <small className="quiet">
          Writing a world takes about fifteen thoughts of the AI. They count towards the limit for a day.
        </small>
      )}
      <div ref={end} />
      {sure && (
        <Dialog
          title={making.saved ? 'Forget these changes?' : 'Throw this world away?'}
          onClose={() => setSure(false)}>
          <p>
            {making.saved
              ? 'The world on your list stays as it was before this talk.'
              : 'What was said and written here is gone for good.'}
          </p>
          <Outcome answer={answer} good={false} />
          <div className="buttons">
            <button type="button" className="button danger" disabled={busy} onClick={drop}>
              {making.saved ? 'Forget them' : 'Throw it away'}
            </button>
            <button type="button" className="button" onClick={() => setSure(false)}>
              Go on with it
            </button>
          </div>
        </Dialog>
      )}
    </div>
  )
}

/** Where you type. The words stay when they couldn't be sent. */
export function Composer({ first }: { first: boolean }) {
  const { busy, answer, run } = useAct()
  const [words, setWords] = useState('')
  const send = async () => {
    const said = words.trim()
    if (!said || busy) return
    if ((await run({ do: 'make_say', words: said })).ok) setWords((now) => (now.trim() === said ? '' : now))
  }
  const typed = (event: KeyboardEvent) => {
    if (event.key !== 'Enter' || event.shiftKey || event.nativeEvent.isComposing) return
    event.preventDefault()
    void send()
  }
  return (
    <form
      className="composer"
      onSubmit={(event) => {
        event.preventDefault()
        void send()
      }}>
      <Outcome answer={answer} good={false} />
      <textarea
        aria-label="What you want to say"
        rows={2}
        maxLength={1000}
        value={words}
        placeholder={first ? 'A place, and what is wrong with it' : 'Make the cook meaner. Add somebody who snores.'}
        onChange={(event) => setWords(event.target.value)}
        onKeyDown={typed}
      />
      <button type="submit" className="button" disabled={busy || !words.trim()}>
        Send
      </button>
    </form>
  )
}
