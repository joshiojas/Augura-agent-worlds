import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { App } from '../src/app.tsx'
import type { Event, State } from '../src/types.ts'
import { fake } from './help.ts'

const button = (name: string | RegExp) => screen.getByRole<HTMLButtonElement>('button', { name })
const press = (name: string | RegExp) => fireEvent.click(button(name))
const field = (name: string | RegExp) => screen.getByLabelText<HTMLInputElement>(name)
const type = (name: string | RegExp, value: string) => fireEvent.change(field(name), { target: { value } })

beforeEach(() => {
  sessionStorage.clear()
  window.history.replaceState(null, '', '/')
})
afterEach(cleanup)

const KINDS = ['', 'night', 'morning', 'noon', 'first', 'paused', 'limit', 'ai', 'plain', 'broke']
const SETUPS = ['setup', 'setup-missing', 'setup-pull', 'setup-bad', 'setup-good']

describe('every state', () => {
  it.each([...KINDS, ...SETUPS])('draws "%s" without a style in the page and with a name on every button', (kind) => {
    fake(kind)
    const { container } = render(<App />)
    expect(container.querySelector('main')).toBeTruthy()
    expect(container.querySelectorAll('[style]')).toHaveLength(0)
    expect(container.querySelectorAll('script, iframe, foreignObject')).toHaveLength(0)
    for (const one of screen.getAllByRole('button')) expect(one.textContent || one.ariaLabel).toBeTruthy()
    expect(screen.queryByText('This page tripped')).toBeNull()
  })
})

const NASTY = '<img src=x onerror="alert(1)"><script>alert(2)</script>'

describe('what people write', () => {
  it('is only ever text, wherever it stands', async () => {
    fake('', (state) => {
      const seen = state.picture as NonNullable<State['picture']>
      const line: Event = {
        id: 9999,
        at: Date.now(),
        clock: '18:42',
        kind: 'say',
        who: 'raju',
        words: `Raju ${NASTY}`,
        said: NASTY,
      }
      return {
        ...state,
        picture: {
          ...seen,
          world: { ...seen.world, title: NASTY },
          feed: [...seen.feed, line, { ...line, id: 10_000, kind: 'note' }],
          jobs: seen.jobs.map((job) => ({ ...job, what: NASTY, work: NASTY })),
          chats: seen.chats.map((chat) => ({
            ...chat,
            name: NASTY,
            messages: chat.messages.map((one) => ({ ...one, say: NASTY })),
          })),
          people: seen.people.map((one) => ({
            ...one,
            role: NASTY,
            doing: NASTY,
            thought: NASTY,
            feeling: NASTY,
            color: '"><script>',
          })),
        },
      }
    })
    const { container } = render(<App />)
    const clean = () => expect(container.querySelectorAll('img, script')).toHaveLength(0)
    clean()
    for (const path of ['#/chats', '#/chats/secret', '#/board', '#/people/raju']) {
      window.location.hash = path
      fireEvent(window, new HashChangeEvent('hashchange'))
      await waitFor(() => expect(container.textContent).toContain('onerror'))
      clean()
    }
  })
  it('survives an address that leads nowhere', () => {
    fake('')
    window.history.replaceState(null, '', '/#/people/%E0%A4%A')
    render(<App />)
    expect(screen.getByRole('region', { name: 'The story' })).toBeTruthy()
  })
})

describe('the setup', () => {
  it('goes through three steps, and going back loses nothing', async () => {
    const { asked } = fake('setup-good')
    render(<App />)
    press(/Next: the world/)
    expect(screen.getByRole('heading', { name: 'Where do they live?' })).toBeTruthy()
    fireEvent.click(screen.getByRole('radio', { name: /like here/ }))
    press(/Next: begin/)
    fireEvent.click(screen.getByRole('radio', { name: /Lively/ }))
    press(/^Back/)
    expect(screen.getByRole<HTMLInputElement>('radio', { name: /like here/ }).checked).toBe(true)
    press(/Next: begin/)
    expect(screen.getByRole<HTMLInputElement>('radio', { name: /Lively/ }).checked).toBe(true)
    expect(screen.getByText(/18 or older/)).toBeTruthy()
    press(/Open The Chai Stall/)
    await waitFor(() => expect(asked).toHaveLength(2))
    expect(asked[0]).toMatchObject({ do: 'limits', limits: { pace: 'lively' } })
    expect(asked[1]).toMatchObject({ do: 'start', world: 'chai-stall', clock: 'now' })
  })
  it('does not go on before somebody has thought', () => {
    fake('setup')
    render(<App />)
    expect(button(/Next: the world/).disabled).toBe(true)
  })
  it('keeps the typed key out of the browser and keeps it when the check fails', async () => {
    const { answers } = fake('setup')
    answers({ ok: false, words: "That isn't a key of Anthropic. It begins with sk-ant." })
    render(<App />)
    fireEvent.click(screen.getByRole('radio', { name: /A key from an AI company/ }))
    type(/Your key from/, 'sk-very-secret')
    press('Check the key')
    await screen.findByText(/It begins with sk-ant/)
    expect(field(/Your key from/).value).toBe('sk-very-secret')
    expect(JSON.stringify({ ...sessionStorage, ...localStorage })).not.toContain('sk-very-secret')
    fireEvent.click(screen.getByRole('radio', { name: /My own Claude Code/ }))
    fireEvent.click(screen.getByRole('radio', { name: /A key from an AI company/ }))
    expect(field(/Your key from/).value).toBe('sk-very-secret')
  })
  it('says what to do when Ollama is not there', () => {
    fake('setup-missing')
    render(<App />)
    press('Mac')
    expect(screen.getByRole<HTMLAnchorElement>('link', { name: /ollama.com\/download/ }).href).toBe(
      'https://ollama.com/download',
    )
  })
  it('asks before somebody uses their own Claude Code', async () => {
    const { asked } = fake('setup')
    render(<App />)
    fireEvent.click(screen.getByRole('radio', { name: /My own Claude Code/ }))
    expect(screen.getByText(/counts against your Claude plan/)).toBeTruthy()
    expect(asked).toHaveLength(0)
    press(/I understand/)
    await waitFor(() => expect(asked).toEqual([{ do: 'use_claude', on: true }]))
  })
})

describe('watching and stirring', () => {
  it('sends a note, and keeps the words when it does not arrive', async () => {
    const { asked, answers } = fake('')
    render(<App />)
    answers({ ok: false, words: 'The line is dead.' })
    press('Leave a note')
    const paper = within(screen.getByRole('dialog'))
    fireEvent.click(paper.getByRole('radio', { name: /Meera/ }))
    type('What does it say?', 'I saw you.')
    press('Slip it under the door')
    await paper.findByText('The line is dead.')
    press('Close')
    press('Leave a note')
    expect(field('What does it say?').value).toBe('I saw you.')
    answers(null)
    fireEvent.click(within(screen.getByRole('dialog')).getByRole('radio', { name: /Meera/ }))
    type(/Signed by/, 'A friend')
    press('Slip it under the door')
    await screen.findByText('Done.')
    expect(asked.at(-1)).toEqual({ do: 'note', to: 'meera', words: 'I saw you.', from: 'A friend' })
  })
  it('never sends money that is none', () => {
    fake('')
    render(<App />)
    press('Give money')
    fireEvent.click(within(screen.getByRole('dialog')).getByRole('radio', { name: /Raju/ }))
    for (const wrong of ['', '0', '-5', '0.5']) {
      type(/How much/, wrong)
      expect(button(/^Give($| (?!money))/).disabled || field(/How much/).value === '', wrong).toBe(true)
    }
  })
  it('pays for work and sends it back with a reason', async () => {
    const { asked } = fake('')
    window.history.replaceState(null, '', '/#/board')
    render(<App />)
    press('Send it back')
    type(/What is missing/, 'The year is wrong.')
    press('Send it back')
    await waitFor(() => expect(asked.at(-1)).toMatchObject({ do: 'send_back', why: 'The year is wrong.' }))
  })
  it('says when the engine is gone and still shows the last picture', () => {
    const { set } = fake('')
    render(<App />)
    set({ line: 'lost' })
    expect(screen.getByRole('alert').textContent).toMatch(/line is dead/)
    expect(screen.getByRole('region', { name: 'The story' })).toBeTruthy()
    set({ line: 'live' })
    expect(screen.queryByRole('alert')).toBeNull()
    set({ line: 'locked', words: 'Open the page with a new link.' })
    expect(screen.getByText('Open the page with a new link.')).toBeTruthy()
  })
  it('shows somebody from the inside', async () => {
    fake('')
    window.history.replaceState(null, '', '/#/people/raju')
    render(<App />)
    await screen.findByText('Every coin')
    expect(screen.getByText('Things to remember')).toBeTruthy()
    expect(screen.getByText("What didn't work")).toBeTruthy()
  })
  it('keeps the story while the engine only sends the newest lines', () => {
    const { set, state } = fake('')
    render(<App />)
    const log = screen.getByRole('log').firstElementChild as Element
    const first = log.querySelector('li')?.textContent
    const before = log.children.length
    const seen = state().picture as NonNullable<State['picture']>
    const last = seen.feed.at(-1) as Event
    const next = Array.from({ length: 5 }, (_, i) => ({ ...last, id: last.id + 1 + i, words: `New line ${i}` }))
    set({ state: { ...state(), picture: { ...seen, feed: [...seen.feed.slice(5), ...next] } } })
    expect(log.children.length).toBe(before + 5)
    expect(log.querySelector('li')?.textContent).toBe(first)
  })
})
