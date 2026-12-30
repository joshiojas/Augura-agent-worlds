// Step 2: which place, and at which hour it begins. The last card leads to a world of your own.
import { useState } from 'react'
import { Choice, Dialog, Icon, Outcome, useAct } from '../bits.tsx'
import { clockOf } from '../clock.ts'
import { Face } from '../people/face.tsx'
import type { Making, WorldCard } from '../types.ts'

export type Clock = 'story' | 'now'

const Card = ({
  card,
  chosen,
  onChoose,
  onChange,
  onDelete,
}: {
  card: WorldCard
  chosen: boolean
  onChoose: () => void
  onChange: () => void
  onDelete: () => void
}) => {
  const broken = card.problems.length > 0
  return (
    <li className={broken ? 'world-card broken' : 'world-card'}>
      <label>
        <input type="radio" name="world" value={card.id} checked={chosen} disabled={broken} onChange={onChoose} />
        <span>
          <b className="sign">{card.title}</b>
          <span className="world-line">{card.line}</span>
          <span className="cast">
            {card.people.map((one) => (
              <span key={one.id}>
                <Face who={one} world={card.id} />
                <small>{one.name}</small>
              </span>
            ))}
          </span>
          {!broken && <small className="quiet">The story opens at {card.begins}.</small>}
        </span>
      </label>
      {broken && (
        <div className="said-bad">
          <p>This world can't start yet:</p>
          <ul>
            {card.problems.map((problem, i) => (
              <li key={i}>{problem}</li>
            ))}
          </ul>
        </div>
      )}
      {card.mine && (
        <div className="buttons mine">
          <small className="quiet">Made by you</small>
          {card.can_change && (
            <button type="button" className="button small" onClick={onChange} aria-label={`Change ${card.title}`}>
              <Icon name="pen" />
              Change it
            </button>
          )}
          <button type="button" className="button small" onClick={onDelete} aria-label={`Delete ${card.title}`}>
            Delete
          </button>
        </div>
      )}
    </li>
  )
}

const howFar = (making: Making) =>
  making.state === 'busy'
    ? 'It is still being written.'
    : making.state === 'stuck'
      ? 'It got stuck. Have a look why.'
      : making.ready
        ? 'It is finished, but not kept yet.'
        : making.begun
          ? "It isn't a whole world yet. Have a look what is missing."
          : 'You have only just begun to talk about it.'

/** The way to a world of your own, or back to the one that is half finished. */
function MakeCard({ making, busy, onTalk }: { making: Making | null; busy: boolean; onTalk: () => void }) {
  const called = making?.draft?.title
  return (
    <button type="button" className="make-card" onClick={onTalk} disabled={busy}>
      <Icon name="pen" />
      <span>
        <b className="sign">{making ? `Go on with ${called ?? 'your own world'}` : 'Make your own world'}</b>
        <span>
          {making
            ? howFar(making)
            : 'Tell an AI what you have in mind, like "a night train where the cook is hiding something". It asks back and writes the people, and you change what you don\'t like.'}
        </span>
      </span>
    </button>
  )
}

function Delete({ card, onClose }: { card: WorldCard; onClose: () => void }) {
  const { busy, answer, run } = useAct()
  const go = async () => {
    if ((await run({ do: 'delete_world', world: card.id, sure: true })).ok) onClose()
  }
  return (
    <Dialog title={`Delete ${card.title}?`} onClose={onClose}>
      <p>The place and everybody in it are gone for good. There is no copy.</p>
      <Outcome answer={answer} good={false} />
      <div className="buttons">
        <button type="button" className="button danger" disabled={busy} onClick={go}>
          Delete it
        </button>
        <button type="button" className="button" onClick={onClose}>
          Leave it here
        </button>
      </div>
    </Dialog>
  )
}

export function WhichWorld({
  worlds,
  chosen,
  clock,
  making,
  busy,
  onWorld,
  onClock,
  onTalk,
}: {
  worlds: WorldCard[]
  chosen: string
  clock: Clock
  making: Making | null
  busy: boolean
  onWorld: (id: string) => void
  onClock: (clock: Clock) => void
  onTalk: (id?: string) => void
}) {
  const [leaving, setLeaving] = useState<WorldCard | null>(null)
  const card = worlds.find((one) => one.id === chosen)
  const now = new Date()
  const here = clockOf(now.getHours() * 60 + now.getMinutes())
  const late = now.getHours() >= 22 || now.getHours() < 6
  const ready = worlds.filter((one) => !one.problems.length)
  const broken = worlds.filter((one) => one.problems.length)
  const list = (some: WorldCard[]) => (
    <ul>
      {some.map((one) => (
        <Card
          key={one.id}
          card={one}
          chosen={one.id === chosen}
          onChoose={() => onWorld(one.id)}
          onChange={() => onTalk(one.id)}
          onDelete={() => setLeaving(one)}
        />
      ))}
    </ul>
  )
  return (
    <div className="stack">
      <fieldset className="worlds">
        <legend className="hidden">Which world?</legend>
        {list(ready)}
      </fieldset>
      <MakeCard making={making} busy={busy} onTalk={() => onTalk()} />
      {leaving && <Delete card={leaving} onClose={() => setLeaving(null)} />}
      {!worlds.length && (
        <p className="said-bad">There is no world on this computer. Start the program again, it brings one along.</p>
      )}
      <Choice
        name="clock"
        label="What time is it there?"
        value={clock}
        onChange={onClock}
        options={[
          {
            id: 'story',
            title: card ? `${card.begins}, when the story opens` : 'When the story opens',
            words: 'Everybody is up, and it has just begun.',
          },
          {
            id: 'now',
            title: `${here}, like here`,
            words: late ? 'It is late. They soon go to bed, and little happens until morning.' : 'They sleep at night, like you.',
          },
        ]}
      />
      {broken.length > 0 && (
        <section className="worlds stack">
          <h3>Not ready yet</h3>
          {list(broken)}
        </section>
      )}
    </div>
  )
}
