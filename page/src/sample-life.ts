// The sample evening as a source of its own, so that the whole page works without an engine: /?sample, ?sample=setup,
// ?sample=night ...
import { cardOf, make, MAKING } from './sample-make.ts'
import { fetched, clockAt, more, NEXT, picture, sampleState, SETUP } from './sample.ts'
import type { Answer, Live, Source } from './live.ts'
import type { ChosenAI, Do, Event, Picture, Provider, Sketch, State } from './types.ts'

const SPEED = 4200

function begin(kind: string): State {
  const now = Date.now()
  if (kind.startsWith('setup')) return setups(kind, sampleState(now, false))
  const state = sampleState(now)
  const seen = state.picture as Picture
  const change = (what: Partial<Picture>): State => ({ ...state, picture: { ...seen, ...what } })
  switch (kind) {
    case 'night': {
      const dark = picture(now, 23 * 60 + 40)
      return change({
        ...dark,
        night: true,
        people: dark.people.map((one) =>
          one.id === 'tanvi'
            ? { ...one, at: 'home' }
            : { ...one, at: 'home', state: 'asleep', doing: 'asleep until 06:30', feeling: 'tired' },
        ),
      })
    }
    case 'morning':
      return change({ ...picture(now, 6 * 60 + 50), day: 2 })
    case 'noon':
      return change(picture(now, 12 * 60 + 30))
    case 'first':
      return change({
        ...picture(now, 17 * 60 + 45),
        feed: [],
        chats: seen.chats.map((chat) => ({ ...chat, messages: [], last_at: 0 })),
        people: seen.people.map((one) => ({
          ...one,
          thought: '',
          thought_at: null,
          feeling: '',
          earned_today: 0,
          spent_today: 0,
          state: one.id === 'sharda' ? 'thinking' : 'up',
          doing: '',
        })),
        ai: { ...seen.ai, seconds: null, today: { thoughts: 0, tokens: 0, cost: null } },
      })
    case 'paused':
      return change({ paused: 'you' })
    case 'limit':
      return change({ paused: 'limit', ai: { ...seen.ai, today: { ...seen.ai.today, thoughts: 600 } } })
    case 'ai':
      return change({
        paused: 'ai',
        ai: {
          ...seen.ai,
          state: 'gone',
          trouble: "Ollama doesn't answer. Open the Ollama app again, then everybody goes on by themselves.",
        },
      })
    case 'plain': {
      const there = atTheHarbour(seen)
      return change({
        ...there,
        world: {
          id: 'harbour',
          title: 'The Last Harbour',
          line: "Five people and a lighthouse that doesn't need them any more.",
          scene: null,
          money: { sign: '', one: 'shell', many: 'shells' },
        },
        places: [
          { id: 'pub', name: 'The Drowned Bell', private: false },
          { id: 'pier', name: 'the pier', private: false },
          { id: 'light', name: 'the lighthouse', private: false },
          { id: 'shop', name: 'net shop', private: false },
          { id: 'home', name: 'their own room', private: true },
        ],
        people: there.people.map((one, i) => ({
          ...one,
          at: ['pub', 'pub', 'shop', 'pier', 'home'][i] ?? 'pub',
          role: ['cook', 'guard at the lighthouse', 'mends nets, tailor', 'journalist', 'nurse'][i] ?? '',
        })),
      })
    }
    case 'broke':
      return change({
        people: seen.people.map((one) =>
          one.id === 'raju'
            ? {
                ...one,
                purse: 0,
                energy: 6,
                state: 'asleep',
                doing: 'asleep',
                at: 'stall',
                rent: { each_day: 60, unpaid_nights: 2, room: false },
              }
            : one,
        ),
      })
    default:
      return state
  }
}

const RENAMED: Record<string, string> = {
  sharda: 'ada',
  raju: 'olaf',
  meera: 'lina',
  iqbal: 'old_joe',
  tanvi: 'mira',
  Sharda: 'Ada',
  Raju: 'Olaf',
  Meera: 'Lina',
  Iqbal: 'Old Joe',
  Tanvi: 'Mira',
  'chai stall': 'pub',
}

/** The same evening with other people, for a world nobody drew. */
const atTheHarbour = (seen: Picture): Picture =>
  JSON.parse(
    JSON.stringify(seen).replace(new RegExp(Object.keys(RENAMED).join('|'), 'g'), (name) => RENAMED[name] ?? name),
  ) as Picture

function setups(kind: string, state: State): State {
  const setup = state.setup
  if (kind === 'setup-missing') {
    return {
      ...state,
      setup: {
        ...setup,
        ollama: {
          state: 'missing',
          models: [],
          pull: null,
          words: 'Nothing answers at the place where Ollama usually is.',
        },
        advice: { ...setup.advice, models: setup.advice.models.map((one) => ({ ...one, here: false })) },
      },
    }
  }
  if (kind === 'setup-pull')
    return {
      ...state,
      setup: {
        ...setup,
        ollama: {
          ...setup.ollama,
          pull: { model: 'gemma4:12b', percent: 38, words: '2.9 of 7.6 GB, about 4 minutes left' },
        },
      },
    }
  if (kind === 'setup-bad')
    return {
      ...state,
      setup: {
        ...fetched(setup),
        ai: AI,
        trial: {
          state: 'bad',
          words:
            'Ollama took longer than two minutes. Choose a smaller model, or close other big programs and try again.',
        },
      },
    }
  const making = MAKING[kind]
  if (making) return { ...state, setup: { ...fetched(setup), ai: AI, trial: GOOD, making } }
  if (kind === 'setup-mine') {
    const card = cardOf(MAKING['setup-made']?.draft as Sketch)
    return { ...state, setup: { ...fetched(setup), ai: AI, trial: GOOD, worlds: [...setup.worlds, card] } }
  }
  if (kind === 'setup-good') return { ...state, setup: { ...fetched(setup), ai: AI, trial: GOOD } }
  return state
}

const AI: ChosenAI = { kind: 'ollama', model: 'gemma4:12b', words: 'gemma4:12b on this computer' }
const GOOD = {
  state: 'good' as const,
  seconds: 6.4,
  words: 'A thought takes 6 seconds, so each of the five looks up about every 5 minutes.',
  said: 'Sit. Eat something. Then we talk about the umbrella.',
}

export function sample(kind: string): Source {
  let live: Live = { state: begin(kind), line: 'live', heard: Date.now() }
  const listeners = new Set<() => void>()
  const set = (change: (state: State) => State) => {
    live = { ...live, state: change(live.state as State), heard: Date.now() }
    for (const listener of listeners) listener()
  }
  const setup = (change: Partial<State['setup']>) =>
    set((state) => ({ ...state, setup: { ...state.setup, ...change } }))
  const world = (change: (seen: Picture) => Picture) =>
    set((state) => (state.picture ? { ...state, picture: change(state.picture) } : state))
  const happen = (event: Omit<Event, 'id' | 'at' | 'clock' | 'day'>) =>
    world((seen) => {
      const at = Date.now()
      const id = (seen.feed.at(-1)?.id ?? 0) + 1
      const clock = clockAt(at, seen.clock_ahead)
      const whole = { ...event, id, at, clock, day: 1 }
      const chats =
        event.kind !== 'text'
          ? seen.chats
          : seen.chats.map((chat) =>
              chat.id === event.to
                ? {
                    ...chat,
                    last_at: at,
                    messages: [...chat.messages, { id, at, clock, day: 1, who: event.who ?? '', say: event.said ?? '' }],
                  }
                : chat,
            )
      return { ...seen, clock, chats, feed: [...seen.feed, whole].slice(-120) }
    })
  const wait = (ms: number) => new Promise((done) => setTimeout(done, ms))

  let step = 0
  let timer: ReturnType<typeof setInterval> | undefined
  const goOn = () => {
    const next = NEXT[step]
    if (!next || !live.state?.picture || live.state.picture.paused || kind === 'still') return
    step += 1
    world((seen) => ({
      ...seen,
      ai: next.think
        ? {
            ...seen.ai,
            today: { ...seen.ai.today, thoughts: seen.ai.today.thoughts + 1, tokens: seen.ai.today.tokens + 1930 },
          }
        : seen.ai,
      people: seen.people.map((one) => {
        if (next.think) return one.id === next.think ? { ...one, state: 'thinking' } : one
        const changed = one.id === next.at?.[0] ? { ...one, at: next.at[1] } : one
        const felt =
          one.id === next.feel?.[0]
            ? { ...changed, feeling: next.feel[1], thought: next.feel[2], thought_at: Date.now() }
            : changed
        return one.id === next.line?.[2] && felt.state === 'thinking' ? { ...felt, state: 'up' } : felt
      }),
    }))
    if (next.line)
      happen({
        kind: next.line[1],
        who: next.line[2],
        words: next.line[3],
        ...(next.line[4] ? { said: next.line[4] } : {}),
        ...(next.line[5] ? { to: next.line[5] } : {}),
      })
  }

  async function trial(ai: ChosenAI) {
    setup({
      ai,
      trial: { state: 'running', words: 'Asking somebody how they are. The first thought takes the longest.' },
    })
    await wait(2600)
    if (live.state?.setup.ai?.model === ai.model) setup({ trial: GOOD })
  }
  async function pull(model: string) {
    for (let percent = 0; percent <= 100; percent += 4) {
      setup({
        ollama: {
          ...(live.state as State).setup.ollama,
          pull: { model, percent, words: `${(percent * 0.076).toFixed(1)} of 7.6 GB` },
        },
      })
      await wait(220)
      if (!live.state?.setup.ollama.pull) return
    }
    const now = (live.state as State).setup
    setup({
      ollama: { ...now.ollama, pull: null, models: [...now.ollama.models, { name: model, gb: 7.6, fits: true }] },
      advice: {
        ...now.advice,
        models: now.advice.models.map((one) => (one.name === model ? { ...one, here: true } : one)),
      },
    })
    await trial({ kind: 'ollama', model, words: `${model} on this computer` })
  }

  async function act(what: Do): Promise<Answer> {
    await wait(260)
    const now = (live.state as State).setup
    const name = (id: string) => live.state?.picture?.people.find((one) => one.id === id)?.name ?? id
    switch (what.do) {
      case 'use_ollama':
        void trial({ kind: 'ollama', model: what.model, words: `${what.model} on this computer` })
        return { ok: true }
      case 'pull':
        void pull(what.model)
        return { ok: true }
      case 'stop_pull':
        setup({ ollama: { ...now.ollama, pull: null } })
        return { ok: true, words: 'Stopped. What is here already stays.' }
      case 'look_for_ollama':
        if (kind === 'setup-missing')
          return {
            ok: false,
            words: 'Still nothing. Is the Ollama app open? On a Mac its small llama sits in the bar at the top.',
          }
        return { ok: true, words: 'Ollama is there, with one model.' }
      case 'use_key': {
        if (what.key && what.key.length < 12)
          return { ok: false, words: "That isn't a whole key. Copy it once more from the company's page." }
        const models: Provider['models'] = [
          { id: 'small-one', name: 'The small one', suggested: true },
          { id: 'big-one', name: 'The big one' },
        ]
        setup({
          providers: now.providers.map((one) => (one.id === what.provider ? { ...one, has_key: true, models } : one)),
        })
        if (what.model)
          void trial({
            kind: 'key',
            provider: what.provider,
            model: what.model,
            words: `${what.model} at ${what.provider}`,
          })
        return { ok: true, words: 'The key works.' }
      }
      case 'forget_key':
        setup({
          providers: now.providers.map((one) =>
            one.id === what.provider ? { ...one, has_key: false, models: [] } : one,
          ),
        })
        return { ok: true }
      case 'use_claude': {
        setup({ claude: { ...now.claude, state: what.on ? 'signed_out' : 'off' } })
        return { ok: true }
      }
      case 'try_ai':
        if (now.ai) void trial(now.ai)
        return { ok: true }
      case 'limits':
        setup({ limits: what.limits })
        return { ok: true, words: 'Saved.' }
      case 'start':
        set((state) => ({ ...sampleState(Date.now()), setup: { ...state.setup } }))
        return { ok: true }
      case 'make_world':
      case 'make_say':
      case 'make_write':
      case 'make_again':
      case 'make_undo':
      case 'make_keep':
      case 'make_drop': {
        const words = await make(
          what,
          () => live.state?.setup.making ?? null,
          (making, card) => setup({ making, ...(card ? { worlds: [...now.worlds, card] } : {}) }),
          wait,
        )
        return { ok: true, ...(words ? { words } : {}) }
      }
      case 'delete_world':
        setup({ worlds: now.worlds.filter((one) => one.id !== what.world) })
        return { ok: true }
      case 'pause':
        world((seen) => ({ ...seen, paused: 'you' }))
        return { ok: true }
      case 'go_on':
        world((seen) => ({ ...seen, paused: null }))
        return { ok: true }
      case 'start_over':
        set(() => ({ ...sampleState(Date.now(), false), setup: { ...SETUP, ai: now.ai, trial: now.trial } }))
        return { ok: true }
      case 'note':
        happen({
          kind: 'you',
          who: null,
          to: what.to,
          words: `You left a note for ${name(what.to)}${what.from ? `, signed ${what.from}` : ', without a name'}.`,
          said: what.words,
        })
        return { ok: true, words: `${name(what.to)} finds it at the next look up.` }
      case 'gift':
        world((seen) => ({
          ...seen,
          people: seen.people.map((one) => (one.id === what.to ? { ...one, purse: one.purse + what.much } : one)),
        }))
        happen({
          kind: 'you',
          who: null,
          to: what.to,
          words: `You gave ${name(what.to)} ₹${what.much}.`,
          ...(what.words ? { said: what.words } : {}),
        })
        return { ok: true, words: `${name(what.to)} has it in the purse.` }
      case 'job':
        world((seen) => ({
          ...seen,
          jobs: [
            {
              id: `J${Date.now()}`,
              what: what.what,
              pay: what.pay,
              from: null,
              state: 'open',
              who: null,
              waits_for_you: false,
            },
            ...seen.jobs,
          ],
        }))
        happen({ kind: 'you', who: null, words: `You put a job on the board for ₹${what.pay}.`, said: what.what })
        return { ok: true, words: 'It is on the board.' }
      case 'pay_job':
        world((seen) => ({
          ...seen,
          jobs: seen.jobs.map((one) => (one.id === what.id ? { ...one, state: 'paid', waits_for_you: false } : one)),
        }))
        return { ok: true, words: 'Paid.' }
      case 'send_back':
        world((seen) => ({
          ...seen,
          jobs: seen.jobs.map((one) => (one.id === what.id ? { ...one, state: 'taken', waits_for_you: false } : one)),
        }))
        return { ok: true, words: 'It is back with them.' }
      case 'take_down':
        world((seen) => ({
          ...seen,
          jobs: seen.jobs.map((one) => (one.id === what.id ? { ...one, state: 'taken_down' } : one)),
        }))
        return { ok: true }
    }
  }

  return {
    now: () => live,
    watch(changed) {
      listeners.add(changed)
      timer ??= setInterval(goOn, SPEED)
      return () => {
        listeners.delete(changed)
        if (!listeners.size) {
          clearInterval(timer)
          timer = undefined
        }
      }
    },
    act,
    person: async (who) => more(who, Date.now(), live.state?.picture?.clock_ahead ?? 0),
    file: async (_, name) =>
      name === 'scooter.md'
        ? 'RANI\n\nprice 28,000\nhave 47\n\nif I save 40 a day: 699 days\nif I save 40 a day and eat ' +
          "only at Sharda's: less\n"
        : 'Chai 10. Same as last week, stop asking.\nVada pav 20. It has feelings and a ' +
          'potato.\nCredit: tomorrow.\nAdvice: free, and you get it anyway.\n',
    older: async () => [],
  }
}
