import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { App } from '../src/app.tsx'
import { often } from '../src/setup/limits.tsx'
import { cardOf, MAKING } from '../src/sample-make.ts'
import type { Event, Making, Sketch, State } from '../src/types.ts'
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
const MAKERS = ['setup-make', 'setup-making', 'setup-made', 'setup-stuck', 'setup-mine']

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
  it.each(MAKERS)('draws the talk about a world of your own as well, "%s"', async (kind) => {
    fake(kind)
    const { container } = render(<App />)
    press(/Next: the world/)
    if (kind !== 'setup-mine') press(/^Go on with/)
    await waitFor(() => expect(container.querySelector(kind === 'setup-mine' ? '.mine' : '.composer')).toBeTruthy())
    expect(container.querySelectorAll('[style]')).toHaveLength(0)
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
        day: 1,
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
    const names = () => [...document.querySelectorAll('.scene .label')].map((one) => one.textContent)
    expect(names()).not.toContain('Sharda') // she stands behind the shutter
    fireEvent.click(screen.getByRole('radio', { name: /like here/ }))
    press(/Next: begin/)
    fireEvent.click(screen.getByRole('radio', { name: /Lively/ }))
    press(/^Back/)
    expect(screen.getByRole<HTMLInputElement>('radio', { name: /like here/ }).checked).toBe(true)
    press(/Next: begin/)
    expect(screen.getByRole<HTMLInputElement>('radio', { name: /Lively/ }).checked).toBe(true)
    const [fair, lively] = [screen.getByText(/18 or older/), screen.getByText('How lively?')]
    expect(fair.compareDocumentPosition(lively) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy() // seen before "Open"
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
  it('is through with a model as soon as it is here', () => {
    fake('setup-good', ({ setup, ...state }) => ({
      ...state,
      setup: {
        ...setup,
        ollama: { ...setup.ollama, pull: { model: 'qwen3.5:4b', percent: 100, words: 'qwen3.5:4b is here' } },
      },
    }))
    render(<App />)
    expect(screen.queryByRole('button', { name: 'Stop' })).toBeNull()
    expect(screen.queryByText(/Fetching/)).toBeNull()
  })
  it('never sends the limits of a free AI for one that costs money', async () => {
    const { asked, set, state } = fake('setup-good')
    render(<App />)
    press(/Next: the world/)
    press(/Next: begin/)
    fireEvent.change(screen.getByRole('slider'), { target: { value: '10' } })
    expect(screen.getByRole('slider').ariaValueText ?? screen.getByRole('slider').getAttribute('aria-valuetext')).toBe(
      '12,000 thoughts',
    )
    const { setup } = state()
    const key = { ...(setup.ai as NonNullable<typeof setup.ai>), kind: 'key' as const }
    const limits = { thoughts_a_day: 1000, tokens_a_day: 3_000_000, pace: 'lively' as const }
    set({ state: { ...state(), setup: { ...setup, ai: key, limits } } })
    expect(screen.getByRole('slider').getAttribute('aria-valuetext')).toBe('1,000 thoughts')
    press(/Open The Chai Stall/)
    await waitFor(() => expect(asked.map((one) => one.do)).toEqual(['start']))
  })
  it('says how often somebody thinks the way the engine spreads it', () => {
    const lively = { thoughts_a_day: 3000, tokens_a_day: null, pace: 'lively' as const }
    expect(often({ ...lively, thoughts_a_day: 1000 }, 5)).toContain('about every 7 minutes')
    expect(often({ ...lively, thoughts_a_day: 100 }, 5)).toContain('about every 71 minutes')
    expect(often({ ...lively, thoughts_a_day: 100 }, 12)).toContain('about every 3 hours')
    expect(often({ ...lively, tokens_a_day: 1_000_000 }, 5)).toContain('about every 18 minutes')
    expect(often({ ...lively, thoughts_a_day: 12_000 }, 5)).toBe('That is plenty for a whole day.')
  })
  it('does not call the memory enough when no model fits', () => {
    fake('setup', ({ setup, ...state }) => {
      const smallest = { ...setup.advice.models.at(-1)!, here: false, fits: false, best: false } // the engine always sends one
      return {
        ...state,
        setup: { ...setup, ollama: { ...setup.ollama, models: [] }, advice: { memory_gb: 8, models: [smallest] } },
      }
    })
    render(<App />)
    expect(screen.getByText(/has 8 GB of memory\.$/)).toBeTruthy()
    expect(screen.getByText('too big')).toBeTruthy()
    expect(screen.getByText(/No model fits/)).toBeTruthy()
  })
  it('does not send somebody to get Ollama who has it already', () => {
    fake('setup-missing', ({ setup, ...state }) => {
      const words = "Ollama is on this computer but isn't running. Open it, this page notices by itself."
      return { ...state, setup: { ...setup, ollama: { ...setup.ollama, words } } }
    })
    render(<App />)
    expect(screen.getByText(/isn't running/)).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'Mac' })).toBeNull()
    expect(button('Look again now')).toBeTruthy()
  })
  it('says of a key that nobody could check it', () => {
    const words = "Anthropic can't be reached. The key is kept, but nobody checked it yet."
    const models = [{ id: 'small-2', name: 'Small 2', suggested: true }]
    fake('setup', (state) => ({
      ...state,
      setup: {
        ...state.setup,
        providers: state.setup.providers.map((one, i) => (i ? one : { ...one, has_key: true, models, words })),
      },
    }))
    render(<App />)
    fireEvent.click(screen.getByRole('radio', { name: /A key from an AI company/ }))
    expect(button(/Let them think with it/)).toBeTruthy()
    expect(screen.getByText(words)).toBeTruthy()
  })
  it('asks before somebody uses their own Claude Code', async () => {
    const { asked } = fake('setup')
    render(<App />)
    fireEvent.click(screen.getByRole('radio', { name: /My own Claude Code/ }))
    expect(screen.getByText(/counts against your Claude plan/)).toBeTruthy()
    expect(screen.getByText(/What they think and write goes to Anthropic/)).toBeTruthy()
    expect(asked).toHaveLength(0)
    press(/I understand/)
    await waitFor(() => expect(asked).toEqual([{ do: 'use_claude', on: true }]))
  })
})

describe('a world of your own', () => {
  const talk = async (kind: string, change?: (making: Making) => Making) => {
    const page = fake(kind, ({ setup, ...state }) => ({
      ...state,
      setup: { ...setup, making: setup.making && change ? change(setup.making) : setup.making },
    }))
    render(<App />)
    press(/Next: the world/)
    press(/Make your own world|Go on with/)
    await screen.findByRole('log')
    return page
  }
  it('begins with a talk from the list of worlds, and goes back to the list', async () => {
    const { asked, set, state } = fake('setup-good')
    render(<App />)
    press(/Next: the world/)
    press(/Make your own world/)
    await waitFor(() => expect(asked).toEqual([{ do: 'make_world' }]))
    set({ state: { ...state(), setup: { ...state().setup, making: MAKING['setup-make'] as Making } } })
    expect(screen.getByRole('heading', { name: 'Make your own world' })).toBeTruthy()
    expect(button('Keep this world').disabled).toBe(true)
    press('All worlds')
    expect(screen.getByRole('heading', { name: 'Where do they live?' })).toBeTruthy()
    expect(button(/Go on with your own world/)).toBeTruthy()
  })
  it('says what somebody typed with Enter, and keeps the words when they do not arrive', async () => {
    const { asked, answers } = await talk('setup-make')
    const box = screen.getByRole<HTMLTextAreaElement>('textbox', { name: 'What you want to say' })
    fireEvent.change(box, { target: { value: ' a lighthouse with two keepers ' } })
    fireEvent.keyDown(box, { key: 'Enter', shiftKey: true })
    answers({ ok: false, words: 'One moment, please.' })
    fireEvent.keyDown(box, { key: 'Enter' })
    await screen.findByText('One moment, please.')
    expect(box.value).toBe(' a lighthouse with two keepers ')
    answers(null)
    fireEvent.keyDown(box, { key: 'Enter' })
    await waitFor(() => expect(box.value).toBe(''))
    const said = { do: 'make_say', words: 'a lighthouse with two keepers' }
    expect(asked.filter((one) => one.do === 'make_say')).toEqual([said, said])
  })
  it('shows who lives there while it is written, and what is being written', async () => {
    await talk('setup-making')
    expect(screen.getByText('Writing Old Ida')).toBeTruthy()
    expect(screen.getByRole<HTMLProgressElement>('progressbar').value).toBe(4)
    const names = () => [...document.querySelectorAll('.scene .label')].map((one) => one.textContent)
    expect(names()).toContain('Nadia')
    expect(button('Keep this world').disabled).toBe(true)
    expect(screen.queryByRole('button', { name: /write it/ })).toBeNull()
  })
  it('keeps the world and has it chosen on the list', async () => {
    const { asked, set, state } = await talk('setup-made')
    press('Keep this world')
    await waitFor(() => expect(asked.at(-1)).toEqual({ do: 'make_keep' }))
    const { making, ...setup } = state().setup
    const card = cardOf(making?.draft as Sketch)
    set({ state: { ...state(), setup: { ...setup, making: null, worlds: [...setup.worlds, card] } } })
    expect(screen.getByRole<HTMLInputElement>('radio', { name: /The Night Train/ }).checked).toBe(true)
  })
  it('opens a talk at its end, and says on the list how far it is', async () => {
    const focus = vi.spyOn(HTMLElement.prototype, 'focus')
    const { set, state } = await talk('setup-stuck')
    await waitFor(() => expect(focus.mock.calls.at(-1)).toEqual([{ preventScroll: true }]))
    focus.mockRestore()
    press('All worlds')
    expect(button(/Go on with The Night Train/).textContent).toContain('It got stuck. Have a look why.')
    const making = { ...(state().setup.making as Making), state: 'waiting' as const, words: '' }
    set({ state: { ...state(), setup: { ...state().setup, making } } })
    expect(button(/Go on with The Night Train/).textContent).toContain("isn't a whole world yet")
  })
  it('keeps the place of somebody with a keyboard when the button goes away', async () => {
    const { set, state } = await talk('setup-make')
    await waitFor(() => expect(document.activeElement).toBe(screen.getByRole('heading', { name: 'Make your own world' })))
    const idea = button(/A small hotel in the mountains/)
    idea.focus()
    fireEvent.click(idea)
    set({ state: { ...state(), setup: { ...state().setup, making: MAKING['setup-making'] as Making } } })
    expect(document.activeElement).toBe(screen.getByRole('log'))
  })
  it('says why it got stuck and tries again', async () => {
    const { asked } = await talk('setup-stuck')
    expect(screen.getByRole('alert').textContent).toContain("Ollama doesn't answer")
    press('Try again')
    await waitFor(() => expect(asked.at(-1)).toEqual({ do: 'make_again' }))
  })
  it('asks before anything is thrown away or deleted', async () => {
    const { asked } = await talk('setup-made')
    press('Throw it away')
    expect(asked.map((one) => one.do)).not.toContain('make_drop')
    fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Throw it away' }))
    await waitFor(() => expect(asked.at(-1)).toEqual({ do: 'make_drop', sure: true }))
    cleanup()
    sessionStorage.clear()
    const list = fake('setup-mine')
    render(<App />)
    press(/Next: the world/)
    expect(screen.queryByRole('button', { name: 'Delete The Chai Stall' })).toBeNull() // only one's own
    press('Delete The Night Train')
    expect(list.asked).toEqual([])
    press('Delete it')
    await waitFor(() => expect(list.asked).toEqual([{ do: 'delete_world', world: 'night-train-3f2a', sure: true }]))
    press('Change The Night Train')
    await waitFor(() => expect(list.asked.at(-1)).toEqual({ do: 'make_world', world: 'night-train-3f2a' }))
  })
  it('shows what an AI has written as text and nothing else', async () => {
    await talk('setup-made', (making) => ({
      ...making,
      talk: [...making.talk, { id: 99, who: 'maker', say: NASTY }],
      draft: { ...(making.draft as Sketch), title: NASTY, line: NASTY, places: [{ name: NASTY, line: NASTY }] },
    }))
    expect(document.body.textContent).toContain('onerror')
    expect(document.querySelectorAll('img, script')).toHaveLength(0)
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
    const { asked } = fake('')
    render(<App />)
    press('Give money')
    fireEvent.click(within(screen.getByRole('dialog')).getByRole('radio', { name: /Raju/ }))
    for (const wrong of ['', '0', '-5', '0.5']) {
      type(/How much/, wrong)
      press(/^Give($| (?!money))/)
    }
    expect(asked).toHaveLength(0)
  })
  it('lets the browser say that nobody was chosen, and does not only keep the button grey', () => {
    const { asked } = fake('')
    render(<App />)
    press('Leave a note')
    type('What does it say?', 'I saw you.')
    press('Slip it under the door')
    expect(asked).toHaveLength(0)
    const [first] = within(screen.getByRole('dialog')).getAllByRole<HTMLInputElement>('radio')
    expect(first?.validity.valueMissing).toBe(true)
    expect(button('Slip it under the door').disabled).toBe(false)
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
  it('says what can be done when nobody can think, and tries again', async () => {
    const { asked } = fake('ai')
    render(<App />)
    press('Go on')
    const window = within(screen.getByRole('dialog'))
    expect(window.getByText(/tries again by itself/)).toBeTruthy()
    fireEvent.click(window.getByRole('button', { name: 'Try again now' }))
    await window.findByText('Somebody is trying it.')
    expect(asked).toEqual([{ do: 'go_on' }])
  })
  it('shows the line for the terminal when only the sign-in is missing', () => {
    fake('ai', (state) => {
      const ai = { ...(state.setup.ai as NonNullable<typeof state.setup.ai>), kind: 'claude' as const }
      const claude = { state: 'signed_out' as const, command: '~/.augura-worlds/bin/worlds claude' }
      return { ...state, setup: { ...state.setup, ai, claude } }
    })
    render(<App />)
    press('Go on')
    expect(within(screen.getByRole('dialog')).getByText('~/.augura-worlds/bin/worlds claude')).toBeTruthy()
  })
  it('leads back to the chat with one step, however many people somebody looked at', async () => {
    fake('')
    window.history.replaceState(null, '', '/#/story')
    render(<App />)
    const person = (name: RegExp) => within(screen.getByRole('navigation', { name: 'People' })).getByRole('button', { name })
    const long = window.history.length
    for (const name of [/Raju/, /Meera/, /Iqbal/]) {
      fireEvent.click(person(name))
      await waitFor(() => expect(person(name).getAttribute('aria-current')).toBe('true'))
    }
    expect(window.history.length).toBe(long + 1)
  })
  it('opens the limit when the limit is reached, and offers nothing that does nothing', () => {
    const words = "That was today's limit of 3,000,000 tokens."
    const { asked } = fake('limit', (state) => {
      const seen = state.picture as NonNullable<State['picture']>
      return { ...state, picture: { ...seen, ai: { ...seen.ai, trouble: words } } }
    })
    render(<App />)
    expect(screen.getAllByText(words)).toHaveLength(1) // which of the two limits it was
    press('Go on')
    const window = within(screen.getByRole('dialog'))
    expect(window.getByText('Change the daily limit').closest('details')?.open).toBe(true)
    expect(window.queryByRole('button', { name: 'Go on' })).toBeNull()
    expect(asked).toHaveLength(0)
  })
  it('starts from the limits of the new AI when another one is chosen', () => {
    const { set, state } = fake('')
    render(<App />)
    press(/thoughts today/)
    const { setup } = state()
    const ai = { ...(setup.ai as NonNullable<typeof setup.ai>), kind: 'key' as const }
    const limits = { thoughts_a_day: 200, tokens_a_day: 500_000, pace: 'calm' as const }
    set({ state: { ...state(), setup: { ...setup, ai, limits } } })
    expect(screen.getByRole('slider', { hidden: true }).getAttribute('aria-valuetext')).toBe('200 thoughts')
  })
  it('takes the day from the engine, also after a pause', () => {
    fake('', (state) => {
      const seen = state.picture as NonNullable<State['picture']>
      const feed = seen.feed.map((one, i) => ({ ...one, day: i < 10 ? 1 : 2 }))
      return { ...state, picture: { ...seen, day: 3, feed } }
    })
    render(<App />)
    const days = within(screen.getByRole('log')).getAllByText(/^Day \d+$/)
    expect(days.map((one) => one.textContent)).toEqual(['Day 2'])
  })
  it('says of somebody who lost the room what brings it back', () => {
    fake('broke')
    window.history.replaceState(null, '', '/#/people/raju')
    render(<App />)
    expect(screen.getByText('lost the room, gets it back for ₹120')).toBeTruthy()
  })
  it('says in the picture what is going on', () => {
    fake('', (state) => {
      const seen = state.picture as NonNullable<State['picture']>
      const people = seen.people.map((one) => (one.id === 'meera' ? { ...one, state: 'asleep' as const, at: 'home' } : one))
      return { ...state, picture: { ...seen, people } }
    })
    const { container } = render(<App />)
    const scene = container.querySelector('.scene') as Element
    expect(scene.getAttribute('aria-label')).toContain('Meera is in their own room, asleep.')
    expect(scene.textContent).toContain('tailor, closed')
    const last = [...scene.children].findLastIndex((one) => one.querySelector('.label'))
    const body = [...scene.children].findLastIndex((one) => one.querySelector('ellipse[rx="26"]'))
    expect(last).toBeGreaterThan(body) // nobody stands in front of a name
  })
  it('holds the picture still while the window is not the one in front', () => {
    fake('')
    const { container } = render(<App />)
    fireEvent.focus(window)
    expect(container.querySelector('.scene.still')).toBeNull()
    fireEvent.blur(window)
    expect(container.querySelector('.scene.still')).toBeTruthy()
  })
  it('stays at the newest line on the way down, and lets go only when somebody scrolls up', () => {
    const { set, state } = fake('')
    render(<App />)
    const room = screen.getByRole('region', { name: 'The story' })
    let high = 3000
    Object.defineProperty(room, 'scrollHeight', { get: () => high })
    Object.defineProperty(room, 'clientHeight', { value: 600 })
    const at = (top: number) => {
      room.scrollTop = top
      fireEvent.scroll(room)
    }
    const more = () => {
      high += 200
      const seen = state().picture as NonNullable<State['picture']>
      const last = seen.feed.at(-1) as Event
      set({ state: { ...state(), picture: { ...seen, feed: [...seen.feed, { ...last, id: last.id + 1 }] } } })
    }
    at(2400)
    more()
    at(2450) // still on the way to 2600
    more()
    expect(screen.queryByRole('button', { name: /new line/ })).toBeNull()
    at(2800)
    at(1000)
    more()
    expect(screen.getByRole('button', { name: 'One new line' })).toBeTruthy()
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
