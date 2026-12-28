// Everybody's phones. One can read along in all of them, and nobody in there knows it.
import { memo, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { Icon } from '../bits.tsx'
import { dayOf } from '../clock.ts'
import { askOlder } from '../live.ts'
import { chatName, useNames } from '../names.tsx'
import { Face } from '../people/face.tsx'
import type { Chat, Message, Person, Picture } from '../types.ts'
import { listed } from '../words.ts'

const read = new Map<string, number>() // the newest message somebody has seen in a chat, as long as the page is open

const Faces = ({ who }: { who: readonly string[] }) => {
  const { person, world } = useNames()
  const people = who
    .map(person)
    .filter((one): one is Person => Boolean(one))
    .slice(0, 3)
  return (
    <span className={`faces faces-${people.length}`}>
      {people.map((one) => (
        <Face key={one.id} who={one} world={world} size="s" />
      ))}
    </span>
  )
}

export function ChatList({ picture }: { picture: Picture }) {
  const { openChat, person, name, tint } = useNames()
  const chats = [...picture.chats].sort((a, b) => b.last_at - a.last_at)
  const quiet = chats.filter((one) => !one.messages.length)
  const loud = chats.filter((one) => one.messages.length)
  return (
    <div className="scroll" tabIndex={0} role="region" aria-label="Chats">
      <p className="quiet intro">You can read along everywhere. They don't know.</p>
      {!loud.length && <p className="empty">No texts yet. The first one never takes long.</p>}
      <ul className="chat-list">
        {loud.map((chat) => {
          const newest = chat.messages.at(-1) as Message
          const fresh = newest.id > (read.get(chat.id) ?? 0)
          return (
            <li key={chat.id}>
              <button type="button" onClick={() => openChat(chat.id)} className={fresh ? 'fresh' : undefined}>
                <Faces who={chat.who} />
                <span className="chat-name">{chatName(chat, person)}</span>
                <time>{newest.clock}</time>
                <span className="chat-last">
                  <b className={`name ${tint(newest.who)}`}>{name(newest.who)}:</b> {newest.say}
                </span>
                {fresh && (
                  <span className="new-dot">
                    <span className="hidden">new</span>
                  </span>
                )}
              </button>
            </li>
          )
        })}
      </ul>
      {quiet.length > 0 && (
        <p className="quiet intro">Still silent: {quiet.map((chat) => chatName(chat, person)).join('; ')}.</p>
      )}
    </div>
  )
}

const Bubble = memo(function Bubble({
  message,
  right,
  first,
  group,
}: {
  message: Message
  right: boolean
  first: boolean
  group: boolean
}) {
  const { person, tint, name, open, world } = useNames()
  const who = person(message.who)
  return (
    <li className={`bubble-row ${right ? 'right' : ''} ${first ? 'first' : ''} ${tint(message.who)}`}>
      {group &&
        (first && who ? (
          <button type="button" className="face-button" onClick={() => open(who.id)} aria-label={`About ${who.name}`}>
            <Face who={who} world={world} size="s" />
          </button>
        ) : (
          <span className="face-gap" />
        ))}
      <div className="bubble">
        {first ? <b className="name">{name(message.who)}</b> : <span className="hidden">{name(message.who)}: </span>}
        <p>{message.say}</p>
        <time>{message.clock}</time>
      </div>
    </li>
  )
})

export function ChatView({
  chat,
  picture,
  heard,
  onBack,
}: {
  chat: Chat
  picture: Picture
  heard: number
  onBack: () => void
}) {
  const { person, open, tint } = useNames()
  const [older, setOlder] = useState<Message[]>([])
  const [reach, setReach] = useState<'more' | 'asking' | 'all' | 'failed'>(chat.messages.length >= 40 ? 'more' : 'all')
  const box = useRef<HTMLDivElement>(null)
  const low = useRef(true)
  const shown = new Set(chat.messages.map((one) => one.id))
  const messages = [...older.filter((one) => !shown.has(one.id)), ...chat.messages]
  const newest = chat.messages.at(-1)?.id ?? 0
  // Lines that leave the last forty while somebody reads must not fall out of the chat.
  const before = useRef(chat.messages)
  useEffect(() => {
    const gone = before.current.filter((one) => !shown.has(one.id))
    before.current = chat.messages
    if (gone.length)
      setOlder((old) =>
        [...old, ...gone.filter((one) => !old.some((other) => other.id === one.id))].sort((a, b) => a.id - b.id),
      )
    read.set(chat.id, newest)
  }, [chat.messages, chat.id, newest])
  useLayoutEffect(() => {
    if (low.current) box.current?.scrollTo?.({ top: box.current.scrollHeight })
  }, [newest])

  const more = async () => {
    const first = messages[0]
    if (!first) return
    setReach('asking')
    try {
      const got = await askOlder(chat.id, first.id)
      const room = box.current
      const from = room ? room.scrollHeight - room.scrollTop : 0
      setOlder((old) => [...got.filter((one) => !old.some((other) => other.id === one.id)), ...old])
      setReach(got.length ? 'more' : 'all')
      requestAnimationFrame(() => {
        if (room) room.scrollTop = room.scrollHeight - from
      })
    } catch {
      setReach('failed')
    }
  }
  const pair = chat.who.length === 2
  const members = chat.who.map(person).filter((one): one is Person => Boolean(one))
  let day = 0
  return (
    <div className="pane">
      <header className="pane-head">
        <button type="button" className="round" onClick={onBack} aria-label="Back to all chats">
          <Icon name="back" />
        </button>
        <Faces who={chat.who} />
        <div>
          <h2>{chatName(chat, person)}</h2>
          {chat.name && (
            <p className="quiet">
              {members.map((one, i) => (
                <span key={one.id}>
                  {i > 0 && ', '}
                  <button type="button" className={`name ${tint(one.id)}`} onClick={() => open(one.id)}>
                    {one.name}
                  </button>
                </span>
              ))}
            </p>
          )}
          {pair && <p className="quiet">Only {listed(members.map((one) => one.name))} read this. And you.</p>}
        </div>
      </header>
      <div
        className="scroll phone"
        ref={box}
        tabIndex={0}
        role="region"
        aria-label="Messages"
        onScroll={() => {
          const room = box.current
          if (room) low.current = room.scrollHeight - room.scrollTop - room.clientHeight < 80
        }}>
        {reach !== 'all' && (
          <button type="button" className="button small earlier" disabled={reach === 'asking'} onClick={more}>
            {reach === 'asking' ? 'Looking...' : reach === 'failed' ? "That didn't work, try again" : 'Earlier texts'}
          </button>
        )}
        {!messages.length && <p className="empty">Nothing in here yet.</p>}
        <ol className="bubbles">
          {messages.map((message, i) => {
            const its = dayOf(message.at, picture, heard)
            const turned = its !== day
            day = its
            return [
              turned && (i > 0 || its > 1) && (
                <li key={`day-${its}`} className="day">
                  <span>Day {its}</span>
                </li>
              ),
              <Bubble
                key={message.id}
                message={message}
                group={!pair}
                right={pair && message.who === chat.who[1]}
                first={turned || messages[i - 1]?.who !== message.who}
              />,
            ]
          })}
        </ol>
      </div>
    </div>
  )
}
