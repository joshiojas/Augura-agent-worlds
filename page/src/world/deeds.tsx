// What you can do to them: a note, some money, a job.
import { useState, type FormEvent } from 'react'
import { Dialog, Icon, Outcome, useAct } from '../bits.tsx'
import { useNames } from '../names.tsx'
import { Face } from '../people/face.tsx'
import type { Do, Person } from '../types.ts'
import { money } from '../words.ts'

export type Deed = { kind: 'note' | 'gift'; to?: string } | { kind: 'job' }

function Whom({ value, onChange }: { value: string; onChange: (id: string) => void }) {
  const { people, world, tint } = useNames()
  return (
    <fieldset className="whom">
      <legend>For whom?</legend>
      <div>
        {people.map((one) => (
            <label key={one.id} className={tint(one.id)}>
              <input
                type="radio"
                name="whom"
                value={one.id}
                checked={value === one.id}
                onChange={() => onChange(one.id)}
                required
              />
              <span>
                <Face who={one} world={world} />
                <b>{one.name}</b>
              </span>
            </label>
          ))}
      </div>
    </fieldset>
  )
}

// What was typed stays until it's sent, also when the window is closed in between.
const draft: Record<string, string> = {}

function useDraft(name: string, first = ''): [string, (text: string) => void] {
  const [text, set] = useState(draft[name] ?? first)
  return [
    text,
    (next) => {
      draft[name] = next
      set(next)
    },
  ]
}

function useSend(clears: string[]) {
  const { busy, answer, run } = useAct()
  const [sent, setSent] = useState('')
  const send = async (what: Do, done: string) => {
    const got = await run(what)
    if (!got.ok) return
    for (const name of clears) delete draft[name]
    setSent(got.words || done)
  }
  return { busy, answer, sent, send }
}

const Done = ({ words, onClose }: { words: string; onClose: () => void }) => (
  <div className="stack" role="status">
    <p className="done">
      <Icon name="check" />
      {words}
    </p>
    <div className="buttons">
      <button type="button" className="button main" onClick={onClose} autoFocus>
        Back to them
      </button>
    </div>
  </div>
)

function Note({ to: first, onClose }: { to?: string; onClose: () => void }) {
  const { name } = useNames()
  const [to, setTo] = useState(first ?? '')
  const [words, setWords] = useDraft('note')
  const [from, setFrom] = useDraft('note-from')
  const { busy, answer, sent, send } = useSend(['note'])
  if (sent) return <Done words={sent} onClose={onClose} />
  const submit = (event: FormEvent) => {
    event.preventDefault()
    void send({ do: 'note', to, words: words.trim(), from: from.trim() }, `${name(to)} finds it at the next look up.`)
  }
  return (
    <form className="stack" onSubmit={submit}>
      <Whom value={to} onChange={setTo} />
      <label className="field paper">
        <span>What does it say?</span>
        <textarea
          rows={4}
          maxLength={500}
          value={words}
          onChange={(event) => setWords(event.target.value)}
          required
          placeholder="I know what you did on Tuesday."
        />
      </label>
      <label className="field">
        <span>Signed by</span>
        <input
          value={from}
          maxLength={40}
          onChange={(event) => setFrom(event.target.value)}
          placeholder="nobody"
          autoComplete="off"
        />
        <small>Any name you like. Leave it empty, and they will wonder.</small>
      </label>
      <Outcome answer={answer} />
      <div className="buttons">
        <button className="button main" disabled={busy}>
          {busy ? 'One moment...' : 'Slip it under the door'}
        </button>
      </div>
    </form>
  )
}

function Gift({
  to: first,
  purses,
  onClose,
}: {
  to?: string
  purses: readonly Pick<Person, 'id' | 'purse'>[]
  onClose: () => void
}) {
  const names = useNames()
  const [to, setTo] = useState(first ?? '')
  const [much, setMuch] = useDraft('gift', '50')
  const [words, setWords] = useDraft('gift-words')
  const { busy, answer, sent, send } = useSend(['gift', 'gift-words'])
  if (sent) return <Done words={sent} onClose={onClose} />
  const amount = Math.floor(Number(much))
  const purse = purses.find((one) => one.id === to)?.purse
  const submit = (event: FormEvent) => {
    event.preventDefault()
    void send(
      { do: 'gift', to, much: amount, ...(words.trim() ? { words: words.trim() } : {}) },
      `${names.name(to)} has it in the purse.`,
    )
  }
  return (
    <form className="stack" onSubmit={submit}>
      <Whom value={to} onChange={setTo} />
      <label className="field short">
        <span>How much?</span>
        <input
          type="number"
          inputMode="numeric"
          min={1}
          max={100000}
          step={1}
          value={much}
          onChange={(event) => setMuch(event.target.value)}
          required
        />
        <small>
          {purse != null && `${names.name(to)} has ${money(purse, names.money)} now. `}It's play money, of course.
        </small>
      </label>
      <label className="field">
        <span>A few words with it, if you like</span>
        <input
          value={words}
          maxLength={200}
          onChange={(event) => setWords(event.target.value)}
          placeholder="for the scooter"
          autoComplete="off"
        />
      </label>
      <Outcome answer={answer} />
      <div className="buttons">
        <button className="button main" disabled={busy}>
          {busy ? 'One moment...' : amount > 0 ? `Give ${money(amount, names.money)}` : 'Give'}
        </button>
      </div>
    </form>
  )
}

const IDEAS = [
  'Write a love letter for somebody who is too shy',
  'Make a list of the ten best excuses for being late',
  'Invent a name and a slogan for a new kind of snack',
  'Find out who around here is unhappy, and why',
]

function NewJob({ onClose }: { onClose: () => void }) {
  const [what, setWhat] = useDraft('job')
  const [pay, setPay] = useDraft('job-pay', '50')
  const { busy, answer, sent, send } = useSend(['job', 'job-pay'])
  if (sent) return <Done words={sent} onClose={onClose} />
  const amount = Math.floor(Number(pay))
  return (
    <form
      className="stack"
      onSubmit={(event) => {
        event.preventDefault()
        void send({ do: 'job', what: what.trim(), pay: amount }, 'It hangs on the board now.')
      }}>
      <label className="field">
        <span>What should somebody do?</span>
        <textarea
          rows={3}
          maxLength={200}
          value={what}
          onChange={(event) => setWhat(event.target.value)}
          required
          placeholder={IDEAS[0]}
        />
      </label>
      <div className="ideas">
        <span className="quiet">Ideas:</span>
        {IDEAS.slice(1).map((idea) => (
          <button type="button" key={idea} className="link" onClick={() => setWhat(idea)}>
            {idea}
          </button>
        ))}
      </div>
      <label className="field short">
        <span>What does it pay?</span>
        <input
          type="number"
          inputMode="numeric"
          min={1}
          max={100000}
          step={1}
          value={pay}
          onChange={(event) => setPay(event.target.value)}
          required
        />
        <small>
          When the work is handed in, you read it, and then you pay or send it back. What you leave for a day is paid.
        </small>
      </label>
      <Outcome answer={answer} />
      <div className="buttons">
        <button className="button main" disabled={busy}>
          {busy ? 'One moment...' : 'Put it on the board'}
        </button>
      </div>
    </form>
  )
}

export function DeedDialog({
  deed,
  people,
  onClose,
}: {
  deed: Deed
  people: readonly Person[]
  onClose: () => void
}) {
  if (deed.kind === 'job')
    return (
      <Dialog title="Put up a job" onClose={onClose}>
        <NewJob onClose={onClose} />
      </Dialog>
    )
  if (deed.kind === 'gift')
    return (
      <Dialog title="Give money" onClose={onClose}>
        <Gift to={deed.to} purses={people} onClose={onClose} />
      </Dialog>
    )
  return (
    <Dialog title="Leave a note" onClose={onClose}>
      <Note to={deed.to} onClose={onClose} />
    </Dialog>
  )
}
