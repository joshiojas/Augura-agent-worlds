// The page while people live: the street on one side, their stories, chats and jobs on the other.
import { useCallback, useEffect, useMemo, useState } from 'react'
import { Icon, useAct, type IconName } from '../bits.tsx'
import { clockOf, partOfDay, useMinute } from '../clock.ts'
import type { Live } from '../live.ts'
import { NamesFrom } from '../names.tsx'
import { hasMoved, useRoute, type Route } from '../route.ts'
import { Stage } from '../scene/stage.tsx'
import type { Picture, State } from '../types.ts'
import { count, short } from '../words.ts'
import { Board } from './board.tsx'
import { ChatList, ChatView } from './chats.tsx'
import { DeedDialog, type Deed } from './deeds.tsx'
import { EngineRoom } from './engine-room.tsx'
import { PersonView } from './person.tsx'
import { Story } from './story.tsx'
import { Strip } from './strip.tsx'

const TABS: { at: 'story' | 'chats' | 'board'; title: string; icon: IconName }[] = [
  { at: 'story', title: 'Story', icon: 'story' },
  { at: 'chats', title: 'Chats', icon: 'chats' },
  { at: 'board', title: 'Jobs', icon: 'board' },
]

function Heading({ picture, minute, onEngine }: { picture: Picture; minute: number; onEngine: () => void }) {
  const { busy, run } = useAct()
  const { paused, ai } = picture
  return (
    <header className="heading">
      <div className="sky-words">
        <h1>{picture.world.title}</h1>
        <p className="clock">
          <time>{clockOf(minute)}</time>
          <span>
            Day {picture.day}, {partOfDay(minute)}
          </span>
        </p>
      </div>
      <div className="heading-buttons">
        <button
          type="button"
          className="glass"
          disabled={busy}
          onClick={() => (paused && paused !== 'you' ? onEngine() : run({ do: paused ? 'go_on' : 'pause' }))}>
          <Icon name={paused ? 'play' : 'pause'} />
          {paused ? 'Go on' : 'Pause'}
        </button>
        <button type="button" className={`glass ai-${ai.state}`} onClick={onEngine} title={ai.words}>
          <Icon name="lamp" />
          {count(ai.today.thoughts)}
          <span className="wide-only"> {ai.today.thoughts === 1 ? 'thought' : 'thoughts'} today</span>
          <span className="hidden">. About the AI, the daily limit and more</span>
        </button>
      </div>
    </header>
  )
}

function Stopped({ state, onEngine }: { state: State; onEngine: () => void }) {
  const picture = state.picture as Picture
  const { busy, answer, run } = useAct()
  if (!picture.paused) return null
  const [title, words] =
    picture.paused === 'you'
      ? ['Everybody holds still', 'You paused the world. Nobody in it notices.']
      : picture.paused === 'limit'
        ? [
            'That was enough for today',
            picture.ai.trouble ||
              `They had ${count(picture.ai.today.thoughts)} thoughts. They go on tomorrow, or now with a higher limit.`,
          ]
        : [
            'Nobody can think right now',
            picture.ai.trouble || "The AI doesn't answer. They go on by themselves as soon as it does.",
          ]
  return (
    <section className={`stopped stopped-${picture.paused}`} role="status">
      <div>
        <h2>{title}</h2>
        <p>{words}</p>
        {answer && !answer.ok && <p className="said-bad">{answer.words}</p>}
      </div>
      {picture.paused === 'you' ? (
        <button type="button" className="button main" disabled={busy} onClick={() => run({ do: 'go_on' })}>
          <Icon name="play" />
          Go on
        </button>
      ) : (
        <button type="button" className="button main" onClick={onEngine}>
          {picture.paused === 'limit' ? 'Change the limit' : 'What can I do?'}
        </button>
      )}
    </section>
  )
}

function useBelow(): number {
  const ask = () => (window.matchMedia?.('(max-width: 820px)').matches ? 0 : 98)
  const [below, set] = useState(ask)
  useEffect(() => {
    const heard = () => set(ask())
    window.addEventListener('resize', heard)
    return () => window.removeEventListener('resize', heard)
  }, [])
  return below
}

export function World({ live }: { live: Live & { state: State & { picture: Picture } } }) {
  const { state, heard } = live
  const { picture } = state
  const [route, go] = useRoute()
  const [deed, setDeed] = useState<Deed | null>(null)
  const [engine, setEngine] = useState(false)
  const minute = useMinute(picture, heard)
  const below = useBelow()
  const open = useCallback((id: string) => go({ at: 'people', id }), [go])
  const openChat = useCallback((id: string) => go({ at: 'chats', id }), [go])
  const names = useMemo(
    () =>
      new Map([
        ...picture.people.map((one) => [one.id, one.name] as const),
        ...picture.chats.map((one) => [one.id, one.name ?? ''] as const),
      ]),
    [picture.people, picture.chats],
  )
  /** Over somebody's head: the group's name, or whoever else is in the chat. */
  const nameOf = useCallback((id: string) => names.get(id) || id, [names])
  const feed = useMemo(
    () =>
      picture.feed.map((event) => {
        const chat = event.kind === 'text' ? picture.chats.find((one) => one.id === event.to) : undefined
        return chat && !chat.name && chat.who.length === 2
          ? { ...event, to: chat.who.find((id) => id !== event.who) ?? event.to }
          : event
      }),
    [picture.feed, picture.chats],
  )
  const scene = useMemo(() => ({ ...picture, feed }), [picture, feed])

  const person = route.at === 'people' ? picture.people.find((one) => one.id === route.id) : undefined
  const chat = route.at === 'chats' && route.id ? picture.chats.find((one) => one.id === route.id) : undefined
  const tab = route.at === 'chats' || route.at === 'board' ? route.at : 'story'
  const waiting = picture.jobs.filter((one) => one.waits_for_you).length
  const back = (to: Route) => () => (hasMoved() ? window.history.back() : go(to))
  useEffect(() => {
    document.title = `${clockOf(minute)} ${picture.world.title}`
  }, [minute, picture.world.title])

  return (
    <NamesFrom picture={picture} open={open} openChat={openChat}>
      <div className={person || chat ? 'world reading' : 'world'}>
        <div className="view">
          <Stage picture={scene} minute={minute} below={below} onPerson={open} nameOf={nameOf} />
          <Heading picture={picture} minute={minute} onEngine={() => setEngine(true)} />
          <Strip picture={picture} chosen={person?.id ?? null} />
        </div>
        <main className="column">
          <div className="awning" aria-hidden="true" />
          <Stopped state={state} onEngine={() => setEngine(true)} />
          {person ? (
            <PersonView key={person.id} person={person} picture={picture} onBack={back({ at: 'story' })} />
          ) : chat ? (
            <ChatView key={chat.id} chat={chat} onBack={() => go({ at: 'chats' })} />
          ) : (
            <>
              <nav className="tabs" aria-label="Views">
                {TABS.map((one) => (
                  <a key={one.at} href={`#/${one.at}`} aria-current={tab === one.at ? 'page' : undefined}>
                    <Icon name={one.icon} />
                    {one.title}
                    {one.at === 'board' && waiting > 0 && (
                      <span className="badge">
                        {waiting}
                        <span className="hidden"> waiting for you</span>
                      </span>
                    )}
                  </a>
                ))}
              </nav>
              {tab === 'story' && <Story picture={picture} />}
              {tab === 'chats' && <ChatList picture={picture} />}
              {tab === 'board' && <Board jobs={picture.jobs} onNew={() => setDeed({ kind: 'job' })} />}
            </>
          )}
          <div className="deeds" role="group" aria-label="What you can do">
            <button type="button" onClick={() => setDeed({ kind: 'note', to: person?.id })}>
              <Icon name="pen" />
              {person ? `Note for ${short(person.name)}` : 'Leave a note'}
            </button>
            <button type="button" onClick={() => setDeed({ kind: 'gift', to: person?.id })}>
              <Icon name="coin" />
              {person ? `Money for ${short(person.name)}` : 'Give money'}
            </button>
            <button type="button" onClick={() => setDeed({ kind: 'job' })}>
              <Icon name="pin" />
              Put up a job
            </button>
          </div>
        </main>
      </div>
      {deed && <DeedDialog deed={deed} people={picture.people} onClose={() => setDeed(null)} />}
      {engine && (
        <EngineRoom
          key={state.setup.ai?.kind}
          state={state}
          onClose={() => setEngine(false)}
          onChange={() => {
            setEngine(false)
            go({ at: 'settings' })
          }}
        />
      )}
    </NamesFrom>
  )
}
