// A talk about a world of one's own, written by hand: ?sample=setup-make, setup-making, setup-made, setup-stuck.
import type { Do, Making, Sketch, WorldCard } from './types.ts'

const TRAIN: Sketch = {
  id: 'night-train-3f2a',
  title: 'The Night Train',
  line: 'Six carriages, one kettle, and a cook who counts the knives twice.',
  begins: '18:00',
  places: [
    { name: 'the dining car', line: 'Four tables, one lamp that swings, and a hatch to the kitchen.' },
    { name: 'the long corridor', line: 'Everybody has to squeeze past everybody.' },
    { name: "the guard's van", line: 'Bicycles, a trunk without a label, and a stove.' },
  ],
  people: [
    { id: 'nadia', name: 'Nadia', role: 'cooks in the dining car', color: '#C8553D' },
    { id: 'pavel', name: 'Pavel', role: 'checks the tickets', color: '#2B7FB8' },
    { id: 'old-ida', name: 'Old Ida', role: 'has ridden along for eleven years', color: '#5B8E55' },
    { id: 'tomas', name: 'Tomas', role: 'mends what falls off', color: '#8E5BA6' },
  ],
}

type Say = Making['talk'][number]
const talk = (...said: [Say['who'], string][]): Say[] => said.map(([who, say], i) => ({ id: i + 1, who, say }))

const HELLO: [Say['who'], string] = [
  'maker',
  'What kind of place should it be? One sentence is enough, like: a night train where the cook is hiding something. ' +
    'I ask back once or twice, and then I write it.',
]
const EMPTY: Making = {
  talk: talk(HELLO),
  state: 'waiting',
  words: '',
  done: 0,
  of: 0,
  draft: null,
  begun: false,
  ready: false,
  undo: false,
  saved: false,
}
const BEGUN = talk(
  HELLO,
  ['you', 'a night train where the cook is hiding something'],
  ['maker', 'Ooh, a cook with a secret. Is it something she took, or somebody she is hiding from?'],
  ['you', 'something she took!! and an old lady who never gets off'],
  [
    'maker',
    'This is The Night Train, and these people live there. Nadia, 38: cooks in the dining car. Pavel, 45: checks the ' +
      'tickets. Old Ida, 71: has ridden along for eleven years. Tomas, 29: mends what falls off. I write them one by ' +
      "one now. You can say at any time what you'd like to be different.",
  ],
)

export const MAKING: Record<string, Making> = {
  'setup-make': {
    ...EMPTY,
    hint:
      'A small AI writes simple worlds and mixes things up now and then. A larger model, or a key from an AI company, ' +
      'writes much better ones. The world then works with any AI.',
  },
  'setup-making': {
    ...EMPTY,
    talk: BEGUN,
    state: 'busy',
    words: 'Writing Old Ida',
    done: 4,
    of: 10,
    draft: TRAIN,
    begun: true,
  },
  'setup-made': {
    ...EMPTY,
    talk: [
      ...BEGUN,
      {
        id: 6,
        who: 'maker',
        say:
          'The Night Train is ready. Nadia, Pavel, Old Ida and Tomas each have something to hide. Tell me what ' +
          "you'd like to be different, or keep it.",
      },
      { id: 7, who: 'you', say: 'make the cook meaner' },
      { id: 8, who: 'maker', say: 'Nadia is different now.' },
    ],
    draft: TRAIN,
    begun: true,
    ready: true,
    undo: true,
  },
  'setup-stuck': {
    ...EMPTY,
    talk: BEGUN,
    state: 'stuck',
    words: "Ollama doesn't answer. If it was closed, open it again.",
    done: 4,
    of: 10,
    draft: TRAIN,
    begun: true,
  },
}

export const cardOf = ({ places: _, ...card }: Sketch): WorldCard => ({
  ...card,
  problems: [],
  mine: true,
  can_change: true,
})

/** What the engine and an AI would do with it, in a few seconds and always the same. */
export async function make(
  what: Do,
  now: () => Making | null,
  put: (making: Making | null, card?: WorldCard) => void,
  wait: (ms: number) => Promise<unknown>,
): Promise<string | undefined> {
  const change = (more: Partial<Making>) => {
    const making = now()
    if (making) put({ ...making, ...more })
  }
  const say = (who: Say['who'], words: string) => {
    const said = now()?.talk ?? []
    change({ talk: [...said, { id: (said.at(-1)?.id ?? 0) + 1, who, say: words }] })
  }
  const write = async () => {
    const steps = ['Making up the place', 'Thinking about who lives there', ...TRAIN.people.map((one) => `Writing ${one.name}`)]
    change({ begun: true, of: steps.length })
    for (const [done, words] of steps.entries()) {
      const people = TRAIN.people.slice(0, Math.max(0, done - 1))
      change({ state: 'busy', words, done, draft: done ? { ...TRAIN, people } : null })
      await wait(1500)
      if (!now()) return
    }
    change({ state: 'waiting', words: '', done: 0, of: 0, draft: TRAIN, ready: true })
    say('maker', "The Night Train is ready. Tell me what you'd like to be different, or keep it.")
  }
  switch (what.do) {
    case 'make_world':
      if (!now()) put(what.world ? { ...(MAKING['setup-made'] as Making), undo: false, saved: true } : EMPTY)
      return
    case 'make_say':
      say('you', what.words)
      change({ state: 'busy', words: 'Reading what you wrote', ready: false })
      void wait(1300).then(async () => {
        if (!now()) return
        const { begun, talk: said } = now() as Making
        const asked = said.filter((one) => one.who === 'you').length > 1
        say('maker', begun ? 'Good, I change that.' : asked ? 'Then I begin now.' : 'Nice. And what went wrong last week?')
        if (!begun && asked) return write()
        change({ state: 'waiting', words: '', ready: begun, undo: begun })
      })
      return
    case 'make_write':
      say('maker', "Then I'll begin. It takes a while, and you see everybody as soon as I have them.")
      void write()
      return
    case 'make_again':
      change({ state: 'busy', words: 'Writing Old Ida' })
      return
    case 'make_undo':
      say('maker', 'Fine, it is as it was before. Undo once more brings the change back.')
      return 'Taken back.'
    case 'make_keep':
      put(null, cardOf(TRAIN))
      return 'The Night Train is on the list.'
    default:
      put(null)
      return
  }
}
