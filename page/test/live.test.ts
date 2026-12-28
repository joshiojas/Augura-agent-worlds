import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { engine, takeKey, type Live } from '../src/live.ts'
import { sampleState } from '../src/sample.ts'

const state = sampleState(1_790_000_000_000)
type Reply = { status: number; body: unknown } | 'dead'

class FakeStream {
  static all: FakeStream[] = []
  static CLOSED = 2
  readyState = 1
  onmessage: ((event: { data: string }) => void) | null = null
  onerror: (() => void) | null = null
  constructor(readonly url: string) {
    FakeStream.all.push(this)
  }
  addEventListener() {}
  close() {
    this.readyState = 2
  }
}

let reply: (path: string, body: unknown) => Reply
let calls: { path: string; body: unknown }[]
let hidden = false
let stop = () => {}

function watch() {
  const source = engine()
  const seen: Live['line'][] = []
  stop = source.watch(() => seen.push(source.now().line))
  return { source, seen }
}
const pass = (ms: number) => vi.advanceTimersByTimeAsync(ms)

beforeEach(() => {
  vi.useFakeTimers()
  FakeStream.all = []
  calls = []
  hidden = false
  reply = () => ({ status: 200, body: state })
  window.history.replaceState(null, '', '/')
  vi.stubGlobal('EventSource', FakeStream)
  vi.stubGlobal('fetch', async (path: string, options: { body?: string }) => {
    const body: unknown = options.body ? JSON.parse(options.body) : null
    calls.push({ path, body })
    const got = reply(path, body)
    if (got === 'dead') throw new TypeError('Failed to fetch')
    return { status: got.status, ok: got.status < 400, text: async () => JSON.stringify(got.body) }
  })
  vi.spyOn(document, 'hidden', 'get').mockImplementation(() => hidden)
})
afterEach(() => {
  stop()
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

it('takes the key out of the address and leaves a path of the page alone', () => {
  const at = (hash: string) => {
    window.history.replaceState(null, '', `/${hash}`)
    return [takeKey(window.location, window.history), window.location.hash]
  }
  expect(at('#abc-DEF_1')).toEqual(['abc-DEF_1', ''])
  expect(at('#key=abc')).toEqual(['abc', ''])
  expect(at('#/people/raju')).toEqual([null, '#/people/raju'])
  expect(at('#%E0%A4%A')).toEqual(['%E0%A4%A', ''])
  expect(at('')).toEqual([null, ''])
})

it('enters with the key first and then listens', async () => {
  window.history.replaceState(null, '', '/#secret')
  const { source } = watch()
  await pass(10)
  expect(calls[0]).toEqual({ path: '/api/enter', body: { key: 'secret' } })
  expect(calls[1]?.path).toBe('/api/state')
  expect(window.location.href).not.toContain('secret')
  expect(source.now().line).toBe('live')
  expect(FakeStream.all).toHaveLength(1)
})

it('enters with a link that is pasted into the page while it is open', async () => {
  window.history.replaceState(null, '', '/#old')
  reply = () => ({ status: 401, body: { ok: false, words: 'This link is used up.' } })
  const { source } = watch()
  await pass(10)
  expect(source.now().line).toBe('locked')
  reply = () => ({ status: 200, body: state })
  window.history.replaceState(null, '', '/#new')
  window.dispatchEvent(new HashChangeEvent('hashchange'))
  await pass(10)
  expect(calls.filter((one) => one.path === '/api/enter').at(-1)?.body).toEqual({ key: 'new' })
  expect(source.now().line).toBe('live')
  expect(window.location.href).not.toContain('new')
})

it('shows why the door is locked, and does not knock for ever', async () => {
  window.history.replaceState(null, '', '/#old')
  reply = (path) => ({
    status: 401,
    body: { ok: false, words: path === '/api/enter' ? 'This link is used up.' : 'No.' },
  })
  const { source } = watch()
  await pass(10)
  expect(source.now()).toMatchObject({ line: 'locked', words: 'This link is used up.' })
  const before = calls.length
  await pass(600_000)
  expect(calls.length).toBe(before)
})

it('lets somebody in who presses an old link while the session is still good', async () => {
  window.history.replaceState(null, '', '/#old')
  reply = (path) =>
    path === '/api/enter' ? { status: 401, body: { ok: false, words: 'Used up.' } } : { status: 200, body: state }
  const { source } = watch()
  await pass(10)
  expect(source.now().line).toBe('live')
})

it('keeps the last picture when the engine is gone, says so, and comes back by itself', async () => {
  const { source } = watch()
  await pass(10)
  reply = () => 'dead'
  FakeStream.all[0]?.close()
  FakeStream.all[0]?.onerror?.()
  await pass(6000)
  expect(source.now().line).toBe('lost')
  expect(source.now().state?.picture?.world.title).toBe('The Chai Stall')
  const tries = calls.length
  await pass(60_000)
  expect(calls.length - tries).toBeLessThan(10)
  reply = () => ({ status: 200, body: state })
  await pass(16_000)
  expect(source.now().line).toBe('live')
  expect(FakeStream.all.at(-1)?.readyState).toBe(1)
})

it('asks by hand when the stream is silent for a long time, as after a sleep', async () => {
  watch()
  await pass(10)
  const before = calls.length
  await pass(50_000)
  expect(calls.length).toBe(before + 1)
})

it('hangs up when nobody looks for two minutes, and is back at once', async () => {
  const { source } = watch()
  await pass(10)
  hidden = true
  await pass(125_000)
  expect(FakeStream.all[0]?.readyState).toBe(2)
  hidden = false
  document.dispatchEvent(new Event('visibilitychange'))
  await pass(10)
  expect(FakeStream.all.at(-1)?.readyState).toBe(1)
  expect(source.now().line).toBe('live')
})

it('throws away half a message and an answer that is no JSON', async () => {
  const { source } = watch()
  await pass(10)
  FakeStream.all[0]?.onmessage?.({ data: '{"version":' })
  expect(source.now().state).toEqual(state)
  FakeStream.all[0]?.onmessage?.({ data: JSON.stringify({ ...state, version: '9' }) })
  expect(source.now().state?.version).toBe('9')
})

it('answers in words, whatever goes wrong with a wish', async () => {
  const { source } = watch()
  await pass(10)
  reply = () => ({ status: 409, body: { ok: false, words: 'Raju has moved out.' } })
  expect(await source.act({ do: 'pause' })).toEqual({ ok: false, words: 'Raju has moved out.' })
  reply = () => 'dead'
  const gone = (await source.act({ do: 'pause' })).words
  expect(gone).toMatch(/Docker/)
  expect(gone).not.toMatch(/by itself/) // the page comes back by itself, a note that wasn't sent doesn't
  reply = () => ({ status: 502, body: null })
  const strange = await source.act({ do: 'pause' })
  expect(strange.ok).toBe(false)
  expect(strange.words).toBeTruthy()
  reply = () => ({ status: 401, body: { ok: false, words: 'Open the page with a new link.' } })
  await source.act({ do: 'pause' })
  expect(source.now()).toMatchObject({ line: 'locked', words: 'Open the page with a new link.' })
})
