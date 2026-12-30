// The way in: who thinks, which world, how much, and go. The street beside it wakes up with every step.
import { useEffect, useMemo, useRef, useState } from 'react'
import { Icon, Outcome, useAct } from '../bits.tsx'
import { minutesOf } from '../clock.ts'
import { Stage } from '../scene/stage.tsx'
import type { Limits, Person, Picture, Sketch, State, WorldCard } from '../types.ts'
import { LimitFields } from './limits.tsx'
import { Composer, MakeWorld } from './make-world.tsx'
import { WhichWorld, type Clock } from './which-world.tsx'
import { WhoThinks, type Draft } from './who-thinks.tsx'

interface Kept extends Omit<Draft, 'key'> {
  step: number
  world: string
  clock: Clock
  limits: (Limits & { for: string }) | null // what is right for an AI at home would be a bill with a key
  making: boolean // the talk about a world of their own is open
}

const PLACE = 'setup'
const fresh: Kept = {
  step: 1,
  kind: 'ollama',
  model: '',
  company: '',
  world: '',
  clock: 'story',
  limits: null,
  making: false,
}

/** Everything chosen so far survives a reload. Not the key: that is never written down in the browser. */
function remembered(): Partial<Kept> {
  try {
    return JSON.parse(sessionStorage.getItem(PLACE) ?? '{}') as Partial<Kept>
  } catch {
    return {}
  }
}

const zoneHere = () => new Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC'

/** The people of a world that hasn't begun, standing on their street already. */
function preview(card: WorldCard | Sketch | null | undefined): Picture | null {
  if (!card) return null
  const chai = card.id === 'chai-stall'
  const corners = 'places' in card ? card.places : [{ name: card.title }]
  const at: Record<string, string> = { meera: 'tailor', tanvi: 'home' }
  const people: Person[] = card.people.map((one, i) => ({
    ...one,
    age: 0,
    at: chai ? (at[one.id] ?? 'stall') : `place-${i % corners.length}`,
    state: 'up',
    doing: '',
    feeling: '',
    thought: '',
    thought_at: null,
    purse: 0,
    earned_today: 0,
    spent_today: 0,
    energy: 50,
    rent: { each_day: 0, unpaid_nights: 0 },
    knows: [],
    about: '',
  }))
  return {
    world: {
      id: card.id,
      title: card.title,
      line: card.line,
      scene: chai ? 'chai-stall' : null,
      money: { sign: '', one: 'coin', many: 'coins' },
    },
    clock: card.begins,
    clock_ahead: 0,
    zone: 'UTC',
    day: 1,
    night: false,
    paused: null,
    ai: { words: '', state: 'fine', seconds: null, today: { thoughts: 0, tokens: 0, cost: null } },
    people,
    places: chai
      ? [
          { id: 'stall', name: 'the stall', private: false },
          { id: 'tailor', name: 'the shop', private: false },
          { id: 'home', name: 'home', private: true },
        ]
      : corners.map((one, i) => ({ id: `place-${i}`, name: one.name, private: false })),
    feed: [],
    chats: [],
    jobs: [],
    shop: [],
  }
}

const STEPS = ['Who thinks', 'The world', 'Begin']
const TITLES = ['Who thinks for them?', 'Where do they live?', 'How much, and go']
const LEADS = [
  'Everybody in here is played by an AI. You can change it later.',
  'A world is a place and its people. Take one that is there, or make your own by talking.',
  'They live by themselves from now on. You watch, and stir the pot when you like.',
]

export function SetupPage({ state, again, onLeave }: { state: State; again: boolean; onLeave: () => void }) {
  const { setup } = state
  const [kept, setKept] = useState<Kept>(() => {
    const old = remembered()
    return {
      ...fresh,
      ...old,
      kind: old.kind ?? setup.ai?.kind ?? 'ollama',
      model: old.model || (setup.ai?.kind === 'ollama' ? setup.ai.model : ''),
      company: old.company || setup.ai?.provider || '',
      step: again ? 1 : (old.step ?? 1),
    }
  })
  const [key, setKey] = useState('')
  const change = (what: Partial<Kept>) => setKept((old) => ({ ...old, ...what }))
  useEffect(() => {
    try {
      sessionStorage.setItem(PLACE, JSON.stringify(kept))
    } catch {
      /* private window: then a reload begins again */
    }
  }, [kept])

  const good = setup.worlds.filter((one) => !one.problems.length)
  const world = good.find((one) => one.id === kept.world) ?? good[0]
  const own = kept.limits?.for === setup.ai?.kind ? kept.limits : null
  const { for: _, ...limits } = { for: '', ...setup.limits, ...own }
  const ready = Boolean(setup.ai && setup.trial && (setup.trial.state === 'good' || setup.trial.state === 'slow'))
  const step = again ? 1 : Math.min(kept.step, ready ? 3 : kept.step === 3 ? 1 : kept.step)
  const { busy, answer, run, clear } = useAct()
  const making = step === 2 && kept.making ? setup.making : null
  const sketch = making?.draft
  const title = useRef<HTMLHeadingElement>(null)
  const moved = useRef(false)
  const go = (to: number) => {
    moved.current = true
    change({ step: to })
  }
  useEffect(() => {
    if (moved.current) title.current?.focus({ preventScroll: Boolean(making) }) // a talk is open at its end
  }, [step, Boolean(making)])
  useEffect(() => {
    document.title = again ? 'Another AI' : 'Welcome to Augura Agent Worlds'
  }, [again])

  const start = async () => {
    if (!world) return
    if (own && !(await run({ do: 'limits', limits })).ok) return
    if ((await run({ do: 'start', world: world.id, clock: kept.clock, zone: zoneHere() })).ok)
      sessionStorage.removeItem(PLACE)
  }
  const talkAbout = async (id?: string) => {
    if (!(await run({ do: 'make_world', ...(id ? { world: id } : {}) })).ok) return
    moved.current = true
    change({ making: true })
  }
  const leaveTalk = () => {
    clear()
    moved.current = true
    change({ making: false })
  }
  const keep = async () => {
    const id = sketch?.id
    if (!id || !(await run({ do: 'make_keep' })).ok) return
    moved.current = true
    change({ making: false, world: id })
  }
  const shown = useMemo(
    () => (making ? preview(sketch) : step > 1 ? preview(world) : null),
    [world, step, Boolean(making), sketch],
  )
  const opens = making ? sketch?.begins : world?.begins
  const minute = (step > 1 && opens && minutesOf(opens)) || 17 * 60 + 40

  return (
    <div className="world setup">
      <div className="view">
        <Stage picture={again ? state.picture : shown} minute={minute} open={again} bubblesAtMost={0} />
        <header className="heading">
          <div className="sky-words">
            <h1>Augura Agent Worlds</h1>
            <p className="lead">
              Small worlds of AI people. They have a purse, a phone and a bad day, and nobody writes their story.
            </p>
          </div>
        </header>
      </div>
      <main className="column">
        <div className="awning" aria-hidden="true" />
        {!again && (
          <ol className="stairs" aria-label="Steps">
            {STEPS.map((name, i) => (
              <li
                key={name}
                aria-current={step === i + 1 ? 'step' : undefined}
                className={i + 1 < step ? 'passed' : undefined}>
                <button type="button" disabled={i + 1 > step} onClick={() => go(i + 1)}>
                  <i>{i + 1 < step ? <Icon name="check" /> : i + 1}</i>
                  {name}
                </button>
              </li>
            ))}
          </ol>
        )}
        <div className="scroll setup-in" tabIndex={-1}>
          <h2 ref={title} tabIndex={-1}>
            {again
              ? 'Another AI for them'
              : making
                ? making.saved
                  ? 'Change your world'
                  : 'Make your own world'
                : TITLES[step - 1]}
          </h2>
          <p className="lead">
            {again
              ? 'They keep everything: their money, their chats, their grudges. Only the thinking changes.'
              : making
                ? 'Say what you have in mind. An AI writes the place and its people, and they come to the street as you talk.'
                : LEADS[step - 1]}
          </p>
          {step === 1 && (
            <WhoThinks
              setup={setup}
              draft={{ ...kept, key }}
              onDraft={({ key: typed, ...rest }) => {
                if (typed !== undefined) setKey(typed)
                change(rest)
              }}
            />
          )}
          {making && <MakeWorld making={making} onGone={leaveTalk} />}
          {step === 2 && !making && (
            <WhichWorld
              making={setup.making}
              busy={busy}
              onTalk={(id) => void talkAbout(id)}
              worlds={setup.worlds}
              chosen={world?.id ?? ''}
              clock={kept.clock}
              onWorld={(id) => change({ world: id })}
              onClock={(clock) => change({ clock })}
            />
          )}
          {step === 3 && (
            <>
              <div className="fair">
                <p>
                  <b>Everybody in here is made up and played by an AI.</b> They can be wrong, rude or odd. The money is
                  play money, and nothing they say is advice. This is for adults: by starting you say that you are 18 or
                  older.
                </p>
                <p>
                  {setup.ai?.kind === 'ollama'
                    ? 'What they think and write goes to your own Ollama and to nobody else.'
                    : 'What they think and write goes to the company whose AI you chose.'}{' '}
                  You can pause or end everything at any time.
                </p>
              </div>
              <LimitFields
                limits={limits}
                people={world?.people.length ?? 5}
                paid={setup.ai?.kind !== 'ollama'}
                onChange={(next) => change({ limits: { ...next, for: setup.ai?.kind ?? '' } })}
              />
            </>
          )}
        </div>
        <footer className="setup-foot">
          {making && <Composer first={!making.talk.some((one) => one.who === 'you')} />}
          <Outcome answer={answer} good={false} />
          {again ? (
            <button type="button" className="button main" onClick={onLeave}>
              {ready ? 'Back to them' : 'Back'}
            </button>
          ) : (
            <>
              {making && (
                <>
                  <button type="button" className="button" onClick={leaveTalk} disabled={busy}>
                    <Icon name="back" />
                    All worlds
                  </button>
                  <button type="button" className="button main" onClick={keep} disabled={busy || !making.ready}>
                    <Icon name="check" />
                    {making.saved ? 'Keep it like this' : 'Keep this world'}
                  </button>
                </>
              )}
              {step > 1 && !making && (
                <button type="button" className="button" onClick={() => go(step - 1)} disabled={busy}>
                  <Icon name="back" />
                  Back
                </button>
              )}
              {step === 1 && (
                <button
                  type="button"
                  className="button main"
                  disabled={!ready}
                  onClick={() => go(2)}
                  aria-describedby={ready ? undefined : 'not-yet'}>
                  Next: the world
                  <Icon name="next" />
                </button>
              )}
              {step === 1 && !ready && (
                <p className="quiet" id="not-yet">
                  {setup.trial?.state === 'running'
                    ? 'One moment, somebody is thinking.'
                    : 'First somebody has to think one thought.'}
                </p>
              )}
              {step === 2 && !making && (
                <button type="button" className="button main" disabled={!world} onClick={() => go(3)}>
                  Next: begin
                  <Icon name="next" />
                </button>
              )}
              {step === 3 && (
                <button type="button" className="button main big" disabled={busy || !world} onClick={start}>
                  {busy ? 'Lighting the stove...' : `Open ${world?.title ?? 'the world'}`}
                </button>
              )}
            </>
          )}
        </footer>
      </main>
    </div>
  )
}
