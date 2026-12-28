// What happens, as it happens, in whole sentences, the newest at the bottom.
import { memo, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { Dots, Icon, type IconName } from '../bits.tsx'
import { Sentence, useNames } from '../names.tsx'
import { Face } from '../people/face.tsx'
import type { Event, Person, Picture } from '../types.ts'
import { listed, seconds } from '../words.ts'

const SMALL: Partial<Record<Event['kind'], IconName>> = {
  go: 'steps',
  work: 'work',
  buy: 'cup',
  give: 'coin',
  job: 'board',
  rent: 'room',
  sleep: 'moon',
  wake: 'sun',
  chat: 'people',
  note: 'file',
  computer: 'computer',
  world: 'lamp',
  you: 'pen',
}
const MOST = 300
const TOO_MANY = 450 // not one by one: every line that goes at the top moves what somebody reads further down

/** The engine only sends the last 120. Whoever leaves the page open keeps more of the evening. */
export function useStory(feed: Event[], world: string): Event[] {
  const [kept, set] = useState({ world, feed })
  let now = kept
  if (kept.world !== world) now = { world, feed }
  else if (kept.feed.at(-1) !== feed.at(-1) || kept.feed.length < feed.length) {
    const first = feed[0]?.id ?? Infinity
    const older = (kept.feed.at(-1)?.id ?? 0) > (feed.at(-1)?.id ?? 0) ? [] : kept.feed.filter((one) => one.id < first)
    const all = [...older, ...feed]
    now = { world, feed: all.length > TOO_MANY ? all.slice(-MOST) : all }
  }
  if (now !== kept) set(now)
  return now.feed
}

const Said = memo(function Said({ event }: { event: Event }) {
  const { person, tint, open, world, openChat, chat } = useNames()
  const who = person(event.who)
  const text = event.kind === 'text'
  return (
    <li className={`line said ${text ? 'said-text' : 'said-loud'} ${tint(event.who)}`}>
      {who ? (
        <button type="button" className="face-button" onClick={() => open(who.id)} aria-label={`About ${who.name}`}>
          <Face who={who} world={world} />
        </button>
      ) : (
        <span className="face-button" />
      )}
      <div>
        <p className="how">
          <Sentence text={event.words} />
          <time>{event.clock}</time>
        </p>
        {event.said &&
          (text && chat(event.to) ? (
            <blockquote>
              <button
                type="button"
                className="to-chat"
                onClick={() => openChat(event.to as string)}
                title="Open this chat">
                {event.said}
              </button>
            </blockquote>
          ) : (
            <blockquote>{event.said}</blockquote>
          ))}
      </div>
    </li>
  )
})

const Small = memo(function Small({ event }: { event: Event }) {
  const own =
    event.kind === 'you' ? 'line small mine' : event.kind === 'world' ? 'line small stage-direction' : 'line small'
  return (
    <li className={own}>
      <Icon name={SMALL[event.kind] ?? 'story'} />
      <div>
        <p>
          <Sentence text={event.words} /> <time>{event.clock}</time>
        </p>
        {event.said && (
          <blockquote className={event.kind === 'computer' ? 'mono' : event.kind === 'you' ? 'by-hand' : undefined}>
            {event.said}
          </blockquote>
        )}
      </div>
    </li>
  )
})

/** Who lives here, for the first minute, before anybody has said a word. */
const Beginning = memo(function Beginning({ picture }: { picture: Picture }) {
  const { open, tint, world, place } = useNames()
  return (
    <section className="beginning" aria-label="Who lives here">
      <h2>{picture.world.title}</h2>
      <p className="lead">{picture.world.line}</p>
      <ul>
        {picture.people.map((one) => (
          <li key={one.id}>
            <button type="button" onClick={() => open(one.id)} className={tint(one.id)}>
              <Face who={{ ...one, feeling: '', state: 'up' }} world={world} size="l" />
              <span>
                <b className="name">{one.name}</b>, {one.age}, {one.role}
                <small>{one.about}</small>
              </span>
            </button>
          </li>
        ))}
      </ul>
      <p className="quiet">
        You are only watching. They live by themselves, at {place(picture.places.find((one) => !one.private)?.id)} and
        around it. Press on anybody to look into their head and their purse.
      </p>
    </section>
  )
})

const IDLE: Record<string, { day: string[]; night: string[] }> = {
  'chai-stall': {
    day: [
      'The kettle hisses.',
      'Somewhere a pressure cooker whistles three times.',
      'The cat on the roof turns over.',
      'A train leaves the station, and the glasses tremble a little.',
      'Nobody looks at the red umbrella.',
    ],
    night: [
      'A tap drips somewhere.',
      'The cat walks along the roof.',
      'The last train is gone.',
      'One bulb is still on.',
    ],
  },
}
const ANYWHERE = {
  day: ['For a moment nobody says anything.', 'A door falls shut somewhere.', 'It is quiet.'],
  night: ['It is quiet.', 'Somebody turns over in bed.'],
}

/**
 * The last line: who is thinking right now. A small AI needs its time, and one should see that something is going on.
 */
function Now({ picture }: { picture: Picture }) {
  const thinking = picture.people.filter((one) => one.state === 'thinking')
  const [turn, set] = useState(0)
  useEffect(() => {
    const timer = setInterval(() => set((old) => old + 1), 21_000)
    return () => clearInterval(timer)
  }, [])
  if (picture.paused) return <p className="now quiet">Everybody holds still.</p>
  if (thinking.length) {
    const long = (picture.ai.seconds ?? 0) >= 8 ? ` A thought takes ${seconds(picture.ai.seconds)} here.` : ''
    return (
      <p className="now">
        <Sentence text={`${listed(thinking.map((one) => one.name))} ${thinking.length === 1 ? 'looks' : 'look'} up`} />
        <Dots />
        <span className="quiet">{long}</span>
      </p>
    )
  }
  if (picture.people.length && picture.people.every((one) => one.state === 'asleep'))
    return <p className="now quiet">Everybody is asleep. The street belongs to the cats.</p>
  const part =
    picture.night || picture.people.filter((one) => one.state === 'asleep').length > picture.people.length / 2
      ? 'night'
      : 'day'
  const lines = [...(IDLE[picture.world.scene ?? '']?.[part] ?? []), ...ANYWHERE[part]]
  return <p className="now quiet">{lines[turn % lines.length]}</p>
}

const last = (people: readonly Person[]) =>
  people.filter((one) => one.thought && one.thought_at).sort((a, b) => (b.thought_at ?? 0) - (a.thought_at ?? 0))[0]

export function Story({ picture }: { picture: Picture }) {
  const feed = useStory(picture.feed, picture.world.id)
  const box = useRef<HTMLDivElement>(null)
  // The reader is at the bottom, so new lines pull the page along. A new story begins at the top.
  const low = useRef(feed.length > 8)
  const seen = useRef(feed.at(-1)?.id ?? 0)
  const [missed, setMissed] = useState(0)
  const newest = feed.at(-1)?.id ?? 0
  const thought = last(picture.people)

  useLayoutEffect(() => {
    const room = box.current
    if (!room) return
    if (low.current || room.scrollHeight <= room.clientHeight + 4) {
      const first = seen.current === newest
      room.scrollTo?.({ top: room.scrollHeight, behavior: first ? 'instant' : 'smooth' })
      seen.current = newest
      setMissed(0)
    } else setMissed(feed.filter((one) => one.id > seen.current).length)
  }, [newest, feed.length, picture.paused, thought?.thought_at])

  // Only somebody who scrolls up lets go of the bottom. On the way down, also while more lines come, it holds.
  const was = useRef({ top: 0, high: 0 })
  const scrolled = () => {
    const room = box.current
    if (!room) return
    const { scrollTop: top, scrollHeight: high } = room
    if (high - top - room.clientHeight < 90) low.current = true
    else if (top < was.current.top && high === was.current.high) low.current = false
    was.current = { top, high }
    if (low.current) {
      seen.current = newest
      setMissed(0)
    }
  }
  const down = () => {
    low.current = true
    box.current?.scrollTo?.({ top: box.current.scrollHeight, behavior: 'smooth' })
  }
  // The first event repeats the title, which stands above it already.
  const lines = feed[0]?.kind === 'world' && feed[0].words.startsWith(picture.world.title) ? feed.slice(1) : feed
  let day = 0
  return (
    <div className="story-box">
      <div className="scroll story" ref={box} onScroll={scrolled} tabIndex={0} role="region" aria-label="The story">
        {(feed[0]?.id ?? 0) <= 1 || feed.length < 60 ? (
          <Beginning picture={picture} />
        ) : (
          <p className="quiet begin-note">Older lines are gone from here. The chats remember more.</p>
        )}
        <div role="log" aria-label="What happens">
          <ol className="lines">
            {lines.map((event) => {
              const its = event.day
              const fresh = its !== day && (day !== 0 || its > 1)
              day = its
              return [
                fresh && (
                  <li key={`day-${its}`} className="day">
                    <span>Day {its}</span>
                  </li>
                ),
                event.said && event.who && (event.kind === 'say' || event.kind === 'text') ? (
                  <Said key={event.id} event={event} />
                ) : (
                  <Small key={event.id} event={event} />
                ),
              ]
            })}
          </ol>
        </div>
        <Now picture={picture} />
      </div>
      {missed > 0 && (
        <button type="button" className="missed" onClick={down}>
          {missed === 1 ? 'One new line' : `${missed} new lines`}
        </button>
      )}
    </div>
  )
}
