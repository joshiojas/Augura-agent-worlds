// The line to the engine: one stream with whole states, and a question by hand whenever the stream is doubtful.
import { useSyncExternalStore } from 'react'
import { keep } from './keep.ts'
import type { Do, Message, PersonMore, State } from './types.ts'

export type Line = 'connecting' | 'live' | 'lost' | 'locked'
export interface Live {
  state: State | null
  line: Line
  heard: number // when the state arrived, by this computer's clock
  words?: string // why the door is locked
}
export interface Answer {
  ok: boolean
  words?: string
}

export interface Source {
  watch(changed: () => void): () => void
  now(): Live
  act(what: Do): Promise<Answer>
  person(who: string): Promise<PersonMore>
  file(who: string, name: string): Promise<string>
  older(chat: string, before: number): Promise<Message[]>
}

const GONE = "The program behind this page doesn't answer. Is Docker still running? Try again when it is back."
const LATE = 'That took too long. Look whether it was done before you try again.'
const PATIENCE = 10_000 // how long a question may take
const QUIET = 45_000 // so long without a word, and it asks by hand
const HIDDEN = 120_000 // so long out of sight, and the stream is closed. A browser has only six of them for one address

class Locked extends Error {}

/** The key of the one-time link stands behind the #, where it is never sent to a server by itself. */
export function takeKey(place: Location, history: History): string | null {
  const hash = place.hash.slice(1)
  if (!hash || hash.startsWith('/')) return null
  const key = /^(?:key|k)=/.test(hash) ? hash.slice(hash.indexOf('=') + 1) : hash
  history.replaceState(null, '', place.pathname + place.search)
  try {
    return decodeURIComponent(key)
  } catch {
    return key
  }
}

const wordsOf = (body: unknown): string =>
  body && typeof body === 'object' && 'words' in body && typeof body.words === 'string' ? body.words : ''

async function ask(path: string, options: RequestInit = {}, patience = PATIENCE): Promise<unknown> {
  const answer = await fetch(path, {
    credentials: 'same-origin',
    cache: 'no-store',
    signal: AbortSignal.timeout(patience),
    ...options,
  })
  const text = await answer.text()
  let body: unknown = null
  try {
    body = JSON.parse(text)
  } catch {
    /* said below */
  }
  if (answer.status === 401) throw new Locked(wordsOf(body))
  if (!answer.ok && !(body && typeof body === 'object' && 'ok' in body)) {
    throw new Error(wordsOf(body) || `The program answered with an error (${answer.status}).`)
  }
  if (body === null) throw new Error("The program answered with something this page can't read.")
  return body
}

const post = (path: string, body: unknown, patience?: number) =>
  ask(path, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) }, patience)

export function engine(): Source {
  let live: Live = { state: null, line: 'connecting', heard: 0 }
  let stream: EventSource | null = null
  let last = 0 // the last sign of life
  let tries = 0
  let nextTry = 0
  let asking = false
  let hiddenSince = 0
  let why = ''
  const listeners = new Set<() => void>()

  const tell = (next: Partial<Live>) => {
    live = { ...live, ...next }
    for (const listener of listeners) listener()
  }
  const hear = (state: State) => {
    last = Date.now()
    tries = 0
    tell({ state: live.state ? keep(live.state, state) : state, line: 'live', heard: last })
  }
  const listen = (event: MessageEvent<string>) => {
    try {
      hear(JSON.parse(event.data) as State)
    } catch {
      /* half a message: the next one is whole again */
    }
  }
  const hangUp = () => {
    stream?.close()
    stream = null
  }
  const open = () => {
    hangUp()
    stream = new EventSource('/api/live')
    stream.onmessage = listen
    stream.addEventListener('state', listen as (event: Event) => void)
    stream.onerror = () => {
      nextTry = Math.min(nextTry || Infinity, Date.now() + 500)
    }
  }
  /** Asks for the state by hand. It says whether the engine is there, and whether the door is open. */
  const check = async () => {
    if (asking) return
    asking = true
    try {
      hear((await ask('/api/state')) as State)
      nextTry = 0
      if (!stream || stream.readyState === EventSource.CLOSED) open()
    } catch (error) {
      if (error instanceof Locked) {
        hangUp()
        nextTry = 0
        tell({ line: 'locked', words: why || error.message })
      } else {
        tries += 1
        nextTry = Date.now() + Math.min(15_000, 1000 * 2 ** Math.min(tries, 4))
        if (tries > 1 || !live.state) tell({ line: live.state || tries > 2 ? 'lost' : 'connecting' })
      }
    } finally {
      asking = false
    }
  }
  const lookAfter = () => {
    const now = Date.now()
    if (live.line === 'locked') return
    if (document.hidden) {
      hiddenSince ||= now
      if (now - hiddenSince > HIDDEN) hangUp()
      return
    }
    hiddenSince = 0
    const quiet = now - last > QUIET
    if ((nextTry && now >= nextTry) || (!nextTry && (quiet || !stream))) void check()
  }
  const wake = () => {
    if (!document.hidden && live.line !== 'locked') void check()
  }
  const begin = async () => {
    const key = takeKey(window.location, window.history)
    if (key) {
      why = ''
      try {
        await post('/api/enter', { key })
      } catch (error) {
        // An old link next to a good session is no harm: the state decides. Without one these words say more.
        if (error instanceof Locked) why = error.message
      }
    }
    await check()
  }

  /** A new link in the address bar of an open page changes only what stands behind the #, and nothing is loaded. */
  const turned = () => {
    if (/^#[^/]/.test(window.location.hash)) void begin()
  }

  return {
    now: () => live,
    watch(changed) {
      listeners.add(changed)
      if (listeners.size > 1) return () => listeners.delete(changed)
      void begin()
      const timer = setInterval(lookAfter, 500)
      document.addEventListener('visibilitychange', wake)
      window.addEventListener('online', wake)
      window.addEventListener('focus', wake)
      window.addEventListener('pageshow', wake)
      window.addEventListener('hashchange', turned)
      return () => {
        listeners.delete(changed)
        if (listeners.size) return
        clearInterval(timer)
        hangUp()
        document.removeEventListener('visibilitychange', wake)
        window.removeEventListener('online', wake)
        window.removeEventListener('focus', wake)
        window.removeEventListener('pageshow', wake)
        window.removeEventListener('hashchange', turned)
      }
    },
    async act(what) {
      try {
        const answer = (await post('/api/do', what, 120_000)) as Answer
        void check()
        return { ok: answer.ok === true, words: typeof answer.words === 'string' ? answer.words : undefined }
      } catch (error) {
        if (error instanceof Locked) {
          tell({ line: 'locked', words: error.message })
          return { ok: false, words: error.message || 'The door is locked. Start the world again from the terminal.' }
        }
        void check()
        return { ok: false, words: isTimeout(error) ? LATE : error instanceof TypeError ? GONE : (error as Error).message }
      }
    },
    async person(who) {
      return (await ask(`/api/person?who=${encodeURIComponent(who)}`)) as PersonMore
    },
    async file(who, name) {
      const found = (await ask(`/api/file?who=${encodeURIComponent(who)}&name=${encodeURIComponent(name)}`)) as {
        text?: string
      }
      return found.text ?? ''
    },
    async older(chat, before) {
      const found = (await ask(`/api/chat?id=${encodeURIComponent(chat)}&before=${before}`)) as
        Message[] | { messages?: Message[] }
      return Array.isArray(found) ? found : (found.messages ?? [])
    },
  }
}

const isTimeout = (error: unknown): boolean =>
  error instanceof DOMException && ['TimeoutError', 'AbortError'].includes(error.name)

let source: Source = engine()
export const use = (other: Source) => {
  source = other
}
export const act = (what: Do): Promise<Answer> => source.act(what)
export const askPerson = (who: string) => source.person(who)
export const askFile = (who: string, name: string) => source.file(who, name)
export const askOlder = (chat: string, before: number) => source.older(chat, before)

const watch = (changed: () => void) => source.watch(changed)
export const useLive = (): Live => useSyncExternalStore(watch, () => source.now())
