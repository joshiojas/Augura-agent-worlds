// Everybody's name, colour and face by id, for all parts of the page.
import { createContext, useContext, useMemo, type ReactNode } from 'react'
import { tintsOf } from './people/tints.ts'
import type { Chat, Person, Picture } from './types.ts'
import { listed, type Money } from './words.ts'

export interface Names {
  person: (id: string | null | undefined) => Person | undefined
  name: (id: string | null | undefined) => string // of a person or a chat
  tint: (id: string | null | undefined) => string
  chat: (id: string | null | undefined) => Chat | undefined
  place: (id: string | null | undefined) => string
  people: readonly Person[]
  chats: readonly Chat[]
  money: Money
  world: string | undefined
  open: (id: string) => void // somebody's own view
  openChat: (id: string) => void
}

const Shared = createContext<Names | null>(null)

export const chatName = (chat: Chat, person: (id: string) => Person | undefined): string =>
  chat.name ?? listed(chat.who.map((id) => person(id)?.name ?? id))

export function NamesFrom({
  picture,
  open,
  openChat,
  children,
}: {
  picture: Picture
  open: (id: string) => void
  openChat: (id: string) => void
  children: ReactNode
}) {
  const { people, chats, places, world } = picture
  const names = useMemo<Names>(() => {
    const byId = new Map(people.map((one) => [one.id, one]))
    const chatById = new Map(chats.map((one) => [one.id, one]))
    const tints = tintsOf(people)
    const person = (id: string | null | undefined) => (id == null ? undefined : byId.get(id))
    const chat = (id: string | null | undefined) => (id == null ? undefined : chatById.get(id))
    return {
      person,
      chat,
      people,
      chats,
      open,
      openChat,
      money: world.money,
      world: world.scene ?? undefined,
      tint: (id) => (id != null && Object.hasOwn(tints, id) ? (tints[id] as string) : 'tint-none'),
      place: (id) => places.find((one) => one.id === id)?.name ?? id ?? '',
      name: (id) => person(id)?.name ?? (chat(id) ? chatName(chat(id) as Chat, person) : (id ?? '')),
    }
  }, [people, chats, places, world, open, openChat])
  return <Shared.Provider value={names}>{children}</Shared.Provider>
}

export function useNames(): Names {
  const names = useContext(Shared)
  if (!names) throw new Error('no world here')
  return names
}

/** A sentence of the engine, in which every name can be pressed. Always as text, whatever it holds. */
export function Sentence({ text }: { text: string }) {
  const { people, chats, tint, open, openChat } = useNames()
  const parts = useMemo(() => split(text, people, chats), [text, people, chats])
  return (
    <>
      {parts.map((part, i) => {
        if (part.who)
          return (
            <button type="button" key={i} className={`name ${tint(part.who)}`} onClick={() => open(part.who as string)}>
              {part.text}
            </button>
          )
        if (part.chat)
          return (
            <button type="button" key={i} className="chat-link" onClick={() => openChat(part.chat as string)}>
              {part.text}
            </button>
          )
        return <span key={i}>{part.text}</span>
      })}
    </>
  )
}

interface Part {
  text: string
  who?: string
  chat?: string
}

export function split(
  text: string,
  people: readonly Pick<Person, 'id' | 'name'>[],
  chats: readonly Pick<Chat, 'id' | 'name'>[] = [],
): Part[] {
  const known = new Map<string, Omit<Part, 'text'>>()
  for (const { id, name } of chats) if (name && name.length > 1) known.set(name, { chat: id })
  for (const { id, name } of people) if (name.length > 1) known.set(name, { who: id })
  if (!known.size) return [{ text }]
  const escape = (name: string) => name.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
  const longest = [...known.keys()].sort((a, b) => b.length - a.length)
  const found = new RegExp(`(?<![\\p{L}\\p{N}])(${longest.map(escape).join('|')})(?![\\p{L}\\p{N}])`, 'gu')
  const parts: Part[] = []
  let at = 0
  for (const hit of text.matchAll(found)) {
    if (hit.index > at) parts.push({ text: text.slice(at, hit.index) })
    parts.push({ text: hit[0], ...known.get(hit[0]) })
    at = hit.index + hit[0].length
  }
  if (at < text.length) parts.push({ text: text.slice(at) })
  return parts
}
