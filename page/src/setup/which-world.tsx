// Step 2: which place, and at which hour it begins.
import { Choice } from '../bits.tsx'
import { Face } from '../people/face.tsx'
import type { WorldCard } from '../types.ts'

export type Clock = 'story' | 'now'

const Card = ({ card, chosen, onChoose }: { card: WorldCard; chosen: boolean; onChoose: () => void }) => {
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
    </li>
  )
}

export function WhichWorld({
  worlds,
  chosen,
  clock,
  onWorld,
  onClock,
}: {
  worlds: WorldCard[]
  chosen: string
  clock: Clock
  onWorld: (id: string) => void
  onClock: (clock: Clock) => void
}) {
  const card = worlds.find((one) => one.id === chosen)
  const here = new Intl.DateTimeFormat('en-GB', { hour: '2-digit', minute: '2-digit' }).format(Date.now())
  const ready = worlds.filter((one) => !one.problems.length)
  const broken = worlds.filter((one) => one.problems.length)
  const list = (some: WorldCard[]) => (
    <ul>
      {some.map((one) => (
        <Card key={one.id} card={one} chosen={one.id === chosen} onChoose={() => onWorld(one.id)} />
      ))}
    </ul>
  )
  return (
    <div className="stack">
      <fieldset className="worlds">
        <legend className="hidden">Which world?</legend>
        {list(ready)}
      </fieldset>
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
          { id: 'now', title: `${here}, like here`, words: 'They sleep when you sleep.' },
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
