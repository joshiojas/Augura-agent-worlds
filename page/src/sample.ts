// A made-up evening at the chai stall, to work on the page without an engine: `npm run dev`, then /?sample.
// Nobody thought any of this. It was written by hand, and it isn't in the built page.
import type { Chat, Event, Job, Person, PersonMore, Picture, Setup, State } from './types.ts'

const MINUTE = 60_000
export const ZONE = 'Asia/Kolkata'

const person = (
  one: Partial<Person> &
    Pick<
      Person,
      | 'id'
      | 'name'
      | 'age'
      | 'role'
      | 'color'
      | 'at'
      | 'doing'
      | 'feeling'
      | 'thought'
      | 'purse'
      | 'energy'
      | 'about'
      | 'knows'
    >,
): Person => ({
  state: 'up',
  thought_at: null,
  earned_today: 0,
  spent_today: 0,
  rent: { each_day: 60, unpaid_nights: 0 },
  ...one,
})

export const PEOPLE: Person[] = [
  person({
    id: 'sharda',
    name: 'Sharda',
    age: 54,
    role: 'runs the chai stall',
    color: '#D9742B',
    at: 'stall',
    state: 'busy',
    doing: 'serving chai until 20:30',
    feeling: 'suspicious',
    thought: 'Four people, and all four look at their shoes. That umbrella did not walk here.',
    purse: 512,
    earned_today: 142,
    spent_today: 60,
    energy: 61,
    about:
      'Twenty-five years behind the same stove. Feeds people first and scolds them second. Knows who ' +
      'owes whom, to the rupee.',
    knows: [
      { id: 'raju', line: 'Carries your chai up to the offices. Good heart, always late, eats for two.' },
      {
        id: 'meera',
        line: 'The tailor next door. Sharp tongue. She fixes things for people and thinks nobody sees it.',
      },
      {
        id: 'iqbal',
        line:
          "Sits at your stall every day with his newspaper. He'd be offended if you worried about him, " +
          'so you scold him.',
      },
      { id: 'tanvi', line: 'The student upstairs. Clever and too thin. Her light is on at two in the night.' },
    ],
  }),
  person({
    id: 'raju',
    name: 'Raju',
    age: 19,
    role: 'carries chai up to the offices',
    color: '#2B7FB8',
    at: 'stall',
    state: 'thinking',
    doing: 'standing around at the stall',
    feeling: 'worried',
    thought:
      "If I say who has the forty rupees I break a promise. If I don't I am a thief. Rani would never do this to me.",
    purse: 47,
    earned_today: 32,
    spent_today: 20,
    energy: 38,
    rent: { each_day: 60, unpaid_nights: 1 },
    about:
      'Eight months in Mumbai, ninety-six stairs up and down, and in love with a blue second-hand ' +
      "scooter. Can't lie and can't say no.",
    knows: [
      { id: 'sharda', line: 'Your boss. She scolds you and then puts food in front of you.' },
      { id: 'meera', line: 'She teases you about your shirt, and then she mends it.' },
      { id: 'iqbal', line: 'You call him uncle. He listens to you as if you were somebody important.' },
      { id: 'tanvi', line: 'The student upstairs. She explains things to you without laughing.' },
    ],
  }),
  person({
    id: 'meera',
    name: 'Meera',
    age: 36,
    role: 'tailor next door',
    color: '#A8326B',
    at: 'tailor',
    state: 'busy',
    doing: 'sewing until 19:30',
    feeling: 'nervous',
    thought: "It is only an umbrella. An umbrella can't talk. Tanvi can.",
    purse: 294,
    earned_today: 102,
    spent_today: 10,
    energy: 49,
    about:
      'One old sewing machine, eleven late blouses and the sharpest eyes in the lane. When somebody ' +
      "can't pay, she has lost the bill.",
    knows: [
      { id: 'sharda', line: 'The best chai and the worst place for a secret.' },
      { id: 'raju', line: 'A sweet boy with one good shirt. You have mended it five times.' },
      { id: 'iqbal', line: 'Brings you the same kurta every month.' },
      { id: 'tanvi', line: 'She sees more from that window than she says.' },
    ],
  }),
  person({
    id: 'iqbal',
    name: 'Iqbal',
    age: 68,
    role: 'retired clerk, fills in forms for people',
    color: '#4E7A62',
    at: 'stall',
    state: 'up',
    doing: 'reading the same page of his newspaper',
    feeling: 'lonely',
    thought: 'One chai. I shall say the doctor told me to drink less of it.',
    purse: 85,
    earned_today: 0,
    spent_today: 10,
    energy: 66,
    about:
      'Thirty-eight years a clerk, now one newspaper and one chai for four hours. Has written down ' +
      'the price of everything since 1987.',
    knows: [
      { id: 'sharda', line: 'She talks too much. You would not know what to do with an evening without it.' },
      { id: 'raju', line: 'The boy. Always late, but he listens, and he calls you uncle.' },
      { id: 'meera', line: 'She mends your kurta and says she has forgotten to write it down.' },
      { id: 'tanvi', line: 'You taught her how one writes a proper letter.' },
    ],
  }),
  person({
    id: 'tanvi',
    name: 'Tanvi',
    age: 22,
    role: 'studies accounts, has the only laptop',
    color: '#6A5ACD',
    at: 'home',
    state: 'up',
    doing: 'at her window with the laptop',
    feeling: 'curious',
    thought: "A red umbrella, no rain for three weeks, and Meera hasn't looked at it once. Interesting.",
    purse: 25,
    earned_today: 15,
    spent_today: 60,
    energy: 44,
    rent: { each_day: 60, unpaid_nights: 0 },
    about:
      'Lives above the stall with an old laptop, a hard exam and a rent that is due. Sees everything ' +
      'from her window and says half of it.',
    knows: [
      { id: 'sharda', line: 'She sends up a chai when your light is on late, and never says it was her.' },
      { id: 'raju', line: 'Cheerful and always broke, like you, only he admits it.' },
      { id: 'meera', line: 'You admire her. She does it all alone and asks nobody.' },
      { id: 'iqbal', line: 'He reads your letters before you send them and puts the commas right.' },
    ],
  }),
]

type Line = [ago: number, kind: Event['kind'], who: string | null, words: string, said?: string, to?: string]

/** The last forty minutes, in the order in which they happened. */
const EVENING: Line[] = [
  [57, 'world', null, 'The bulbs over the stall go on. It is a quarter to six.'],
  [
    55,
    'text',
    'sharda',
    'Sharda texted The Lane.',
    'who left a red umbrella at my stall. it has not rained for three weeks.',
    'lane',
  ],
  [54, 'text', 'iqbal', 'Iqbal texted The Lane.', 'It is not mine. I did not see who left it.', 'lane'],
  [
    51,
    'text',
    'raju',
    'Raju texted Without Sharda.',
    '25 years on Sunday!! what do we do for her. I have 35 rupees',
    'secret',
  ],
  [48, 'text', 'sharda', 'Sharda texted Raju.', 'raju. 40 rupees. since Tuesday.', 'raju-sharda'],
  [
    46,
    'text',
    'raju',
    'Raju texted Iqbal.',
    'uncle she asked again about the 40. I said nothing. promise is promise',
    'iqbal-raju',
  ],
  [44, 'text', 'meera', 'Meera texted Tanvi.', 'were you at your window today? around three?', 'meera-tanvi'],
  [41, 'text', 'tanvi', 'Tanvi texted Meera.', 'I am always at my window. why', 'meera-tanvi'],
  [39, 'work', 'raju', 'Raju carried chai up to the offices for an hour and earned ₹32.'],
  [36, 'buy', 'iqbal', 'Iqbal bought a chai for ₹10.'],
  [
    35,
    'say',
    'sharda',
    'Sharda spoke at the chai stall.',
    'One chai, Iqbal? In all these years I have never seen you stop at one.',
  ],
  [34, 'say', 'iqbal', 'Iqbal spoke at the chai stall.', 'The doctor. He is a very young man.'],
  [30, 'note', 'iqbal', 'Iqbal wrote something into prices.md.'],
  [27, 'text', 'tanvi', 'Tanvi texted Raju.', 'did you see anybody with a brown bag today', 'raju-tanvi'],
  [
    26,
    'text',
    'raju',
    'Raju texted Tanvi.',
    'no. maybe. he gave me a toffee. why does everybody ask me things',
    'raju-tanvi',
  ],
  [21, 'go', 'raju', 'Raju walked to the chai stall.'],
  [20, 'buy', 'raju', 'Raju bought a vada pav for ₹20.'],
  [
    19,
    'say',
    'sharda',
    'Sharda spoke at the chai stall.',
    'Eat first. Then you can tell me where my forty rupees went.',
  ],
  [17, 'job', 'tanvi', 'Tanvi took a job from the board: the bill for the offices.'],
  [12, 'job', 'tanvi', 'Tanvi handed in her work: 37 chai a day, for a month and for a year.'],
  [
    9,
    'text',
    'meera',
    'Meera texted Without Sharda.',
    'I can sew a cloth for the counter. nobody tells her. Raju I am looking at you',
    'secret',
  ],
  [
    8,
    'text',
    'raju',
    'Raju texted Without Sharda.',
    'why me!! I can keep a secret. I have two already',
    'secret',
  ],
  [6, 'text', 'meera', 'Meera texted Iqbal.', "he can't. his ears go red", 'iqbal-meera'],
  [
    4,
    'say',
    'raju',
    'Raju spoke at the chai stall.',
    'Aunty, if somebody lost money for a good reason, is it still lost?',
  ],
  [2, 'say', 'sharda', 'Sharda spoke at the chai stall.', 'Hm. And who taught you to ask questions like that?'],
  [1, 'text', 'tanvi', 'Tanvi texted Meera.', 'nice umbrella by the way. suits the bench', 'meera-tanvi'],
]

const CHATS: [id: string, name: string | null, who: string[]][] = [
  ['lane', 'The Lane', ['sharda', 'raju', 'meera', 'iqbal', 'tanvi']],
  ['secret', 'Without Sharda', ['raju', 'meera', 'iqbal', 'tanvi']],
  ['raju-sharda', null, ['raju', 'sharda']],
  ['iqbal-raju', null, ['iqbal', 'raju']],
  ['meera-tanvi', null, ['meera', 'tanvi']],
  ['raju-tanvi', null, ['raju', 'tanvi']],
  ['iqbal-meera', null, ['iqbal', 'meera']],
]

const JOBS: Job[] = [
  {
    id: 'J5',
    what:
      'Sunrise Chambers takes 37 chai a day at 10 rupees, on 26 days a month. Work out the bill for a ' +
      'month and for a year',
    pay: 55,
    from: null,
    state: 'handed_in',
    who: 'tanvi',
    waits_for_you: true,
    work:
      '37 chai x 10 rupees = 370 rupees a day.\n26 days = 9,620 rupees a month.\n12 months = 115,440 ' +
      'rupees a year.\n\nThey could buy the lift a new motor for that.',
  },
  {
    id: 'J1',
    what: 'Find out who left the red umbrella at the stall. Hand in the name, and how you know it',
    pay: 50,
    from: null,
    state: 'open',
    who: null,
    waits_for_you: false,
  },
  {
    id: 'J2',
    what: 'Write a new price board for the stall, four short and funny lines',
    pay: 60,
    from: null,
    state: 'taken',
    who: 'raju',
    waits_for_you: false,
  },
  {
    id: 'J3',
    what: 'The paan seller has his birthday tomorrow. Write four rhyming lines he can hang up',
    pay: 45,
    from: null,
    state: 'open',
    who: null,
    waits_for_you: false,
  },
  {
    id: 'J6',
    what: 'Mend my grey shirt before Friday, two buttons',
    pay: 15,
    from: 'raju',
    state: 'open',
    who: null,
    waits_for_you: false,
  },
  {
    id: 'J4',
    what: 'Write a polite notice for the broken lift in Sunrise Chambers that makes people laugh on the stairs',
    pay: 50,
    from: null,
    state: 'paid',
    who: 'iqbal',
    waits_for_you: false,
    work:
      'Kindly note: the lift is resting. So may you, on the second floor, where a chair has been ' +
      'provided. The Management regrets the stairs, all ninety-six of them.',
  },
]

export const SETUP: Setup = {
  ai: null,
  trial: null,
  ollama: {
    state: 'found',
    version: '0.40.26',
    models: [{ name: 'qwen3.5:2b-q4_K_M', gb: 1.9, fits: true }],
    pull: null,
  },
  advice: {
    memory_gb: 24,
    models: [
      {
        name: 'gemma4:12b',
        gb: 8,
        needs_gb: 10,
        words: "Larger, for a computer with 24 GB. We haven't tried it yet.",
        here: false,
        fits: true,
        best: false,
      },
      {
        name: 'qwen3.5:4b',
        gb: 3.3,
        needs_gb: 4.5,
        words: 'Small. In our tries people listened to each other, joked, and remembered who owes whom.',
        here: false,
        fits: true,
        best: true,
      },
      {
        name: 'qwen3.5:2b-q4_K_M',
        gb: 1.9,
        needs_gb: 3,
        words: 'For small computers. In our tries people were quick and funny, and often mixed up who did what.',
        here: true,
        fits: true,
        best: false,
      },
    ],
  },
  providers: [
    {
      id: 'anthropic',
      name: 'Anthropic',
      key_page: 'https://platform.claude.com/settings/keys',
      has_key: false,
      models: [],
    },
    { id: 'openai', name: 'OpenAI', key_page: 'https://platform.openai.com/api-keys', has_key: false, models: [] },
    { id: 'gemini', name: 'Google Gemini', key_page: 'https://aistudio.google.com/apikey', has_key: false, models: [] },
    { id: 'openrouter', name: 'OpenRouter', key_page: 'https://openrouter.ai/keys', has_key: false, models: [] },
    {
      id: 'bedrock',
      name: 'Amazon Bedrock',
      key_page: 'https://console.aws.amazon.com/bedrock/home#/api-keys',
      has_key: false,
      models: [],
      regions: [
        { id: 'us-east-1', name: 'US East (N. Virginia)' },
        { id: 'ap-south-1', name: 'Asia Pacific (Mumbai)' },
      ],
      region: 'us-east-1',
    },
  ],
  claude: { state: 'off', command: '~/.augura-worlds/bin/worlds claude' },
  worlds: [
    {
      id: 'chai-stall',
      title: 'The Chai Stall',
      line: "Five people, one stall, a red umbrella nobody owns up to, and everybody knows everybody's business.",
      begins: '17:45',
      problems: [],
      people: PEOPLE.map(({ id, name, role, color }) => ({ id, name, role, color })),
    },
    {
      id: 'my-world',
      title: 'My first world',
      line: 'A copy of the chai stall that somebody is changing.',
      begins: '08:00',
      problems: ['people/ben/person.yaml has no name. Add a line like "name: Ben".'],
      people: [{ id: 'ben', name: 'ben', role: '', color: '#8c6' }],
    },
  ],
  limits: { thoughts_a_day: 600, tokens_a_day: null, pace: 'calm' },
}

const minutesIn = (now: number): number => {
  const parts = new Intl.DateTimeFormat('en-GB', {
    timeZone: ZONE,
    hourCycle: 'h23',
    hour: '2-digit',
    minute: '2-digit',
  }).formatToParts(now)
  return (
    Number(parts.find((one) => one.type === 'hour')?.value) * 60 +
    Number(parts.find((one) => one.type === 'minute')?.value)
  )
}

export function clockAt(at: number, ahead: number): string {
  const m = minutesIn(at + ahead)
  return `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`
}

/** `minute`: the hour of the world, 18:42 at first. */
export function picture(now: number, minute = 18 * 60 + 42): Picture {
  const clock_ahead = (minute - minutesIn(now)) * MINUTE
  const feed: Event[] = EVENING.map(([ago, kind, who, words, said, to], i) => {
    const at = now - ago * MINUTE + i * 700
    return {
      id: i + 1,
      at,
      clock: clockAt(at, clock_ahead),
      day: 1,
      kind,
      who,
      words,
      ...(said ? { said } : {}),
      ...(to ? { to } : {}),
    }
  })
  const chats: Chat[] = CHATS.map(([id, name, who]) => {
    const messages = feed
      .filter((one) => one.kind === 'text' && one.to === id)
      .map((one) => ({ id: one.id, at: one.at, clock: one.clock, day: one.day, who: one.who ?? '', say: one.said ?? '' }))
    return { id, name, who, last_at: messages.at(-1)?.at ?? 0, messages }
  })
  return {
    world: {
      id: 'chai-stall',
      title: 'The Chai Stall',
      line: SETUP.worlds[0]?.line ?? '',
      scene: 'chai-stall',
      money: { sign: '₹', one: 'rupee', many: 'rupees' },
    },
    clock: clockAt(now, clock_ahead),
    clock_ahead,
    zone: ZONE,
    day: 1,
    night: false,
    paused: null,
    ai: {
      words: 'gemma4:12b on this computer',
      state: 'fine',
      seconds: 6.4,
      today: { thoughts: 84, tokens: 171_400, cost: null },
    },
    people: PEOPLE.map((one, i) => ({ ...one, thought_at: now - (i * 4 + 1) * MINUTE })),
    places: [
      {
        id: 'stall',
        name: 'the chai stall',
        line: 'One stove, two benches, a green stool. The whole lane passes by.',
        private: false,
      },
      {
        id: 'tailor',
        name: "Meera's shop",
        line: 'One sewing machine, a rail full of blouses, the door always open.',
        private: false,
      },
      {
        id: 'chambers',
        name: 'Sunrise Chambers',
        line: 'Three floors of offices. The lift is broken.',
        private: false,
      },
      { id: 'home', name: 'their own room', private: true },
    ],
    feed,
    chats,
    jobs: JOBS,
    shop: [
      { id: 'chai', name: 'a chai', price: 10, energy: 8, at: 'stall' },
      { id: 'vada_pav', name: 'a vada pav', price: 20, energy: 18, at: 'stall' },
    ],
  }
}

/** How the evening goes on while somebody watches. Every line comes a few seconds after the one before. */
export const NEXT: {
  think?: string
  line?: Line
  at?: [who: string, place: string]
  feel?: [who: string, feeling: string, thought: string]
}[] = [
  { think: 'raju' },
  {
    line: [0, 'say', 'raju', 'Raju spoke at the chai stall.', 'Nobody taught me. Ninety-six stairs, I think there.'],
    feel: ['raju', 'embarrassed', 'My ears. I can feel my ears.'],
  },
  { think: 'meera' },
  {
    line: [0, 'text', 'meera', 'Meera texted Tanvi.', 'some people should study for their exam', 'meera-tanvi'],
    feel: ['meera', 'annoyed', 'She knows. Now I have to be nice to her, and she will notice that too.'],
  },
  { think: 'iqbal' },
  {
    line: [
      0,
      'say',
      'iqbal',
      'Iqbal spoke at the chai stall.',
      'In 1987 an umbrella cost forty-five rupees. A good one was never forgotten anywhere.',
    ],
    feel: ['iqbal', 'content', 'That was a good sentence. Nobody asked what I did at three.'],
  },
  { think: 'tanvi' },
  {
    at: ['tanvi', 'stall'],
    line: [0, 'go', 'tanvi', 'Tanvi came down to the chai stall.'],
    feel: ['tanvi', 'amused', 'I should study. I will study after this.'],
  },
  { line: [0, 'say', 'tanvi', 'Tanvi spoke at the chai stall.', 'Has anybody asked the umbrella?'] },
  { think: 'sharda' },
  {
    line: [0, 'say', 'sharda', 'Sharda spoke at the chai stall.', 'Sit. Eat something. You look like a pencil.'],
    feel: ['sharda', 'warm', 'She has not eaten. She will say she has.'],
  },
  { line: [0, 'buy', 'tanvi', 'Tanvi bought a chai for ₹10.'] },
  { think: 'raju' },
  { at: ['raju', 'chambers'], line: [0, 'go', 'raju', 'Raju went to Sunrise Chambers with six chai.'] },
]

export function more(who: string, now: number, ahead: number): PersonMore {
  const one = PEOPLE.find((other) => other.id === who) ?? (PEOPLE[0] as Person)
  const at = (ago: number) => ({ at: now - ago * MINUTE, clock: clockAt(now - ago * MINUTE, ahead), day: 1 })
  return {
    id: who,
    soul:
      `You are ${one.name}. ${one.about}\nYou are always "two minutes away", also when you are still ` +
      `in bed.\nA promise is a promise. You would rather be scolded for a week than break one.\nYou ` +
      `would never say that this city feels too big on some evenings. You say you're hungry.`,
    diary: [
      { ...at(2), feeling: one.feeling, thought: one.thought },
      {
        ...at(20),
        feeling: 'hungry',
        thought: 'Everything smells of vada pav. I have forty-seven rupees and a plan. The plan is vada pav.',
      },
      {
        ...at(46),
        feeling: 'worried',
        thought: 'She asked in front of the kettle. She never asks in front of the kettle unless it is serious.',
      },
      { ...at(55), feeling: 'happy', thought: 'Twenty-five years! She was behind that stove before I was born.' },
    ],
    money: [
      { ...at(20), words: 'a vada pav', much: -20, left: one.purse },
      { ...at(39), words: 'carried chai up to the offices, one hour', much: 32, left: one.purse + 20 },
      { ...at(52), words: 'from Meera, for a small errand', much: 5, left: one.purse - 12 },
      { ...at(760), words: 'the room, one night', much: -60, left: one.purse - 17 },
      { ...at(900), words: 'what was in the purse', much: 95, left: 95 },
    ],
    remembers: [
      { about: 'Iqbal', note: 'He has the 40 rupees. Bus to the port. I promised.', at: now - 50 * MINUTE },
      { about: 'Meera', note: 'mended the shirt again, said she lost the bill', at: now - 300 * MINUTE },
      { about: 'Sharda', note: '25 years on Sunday. she must not hear about it from me!!', at: now - 49 * MINUTE },
    ],
    files:
      who === 'sharda'
        ? []
        : [
            { name: 'price-board.md', bytes: 214, changed: now - 9 * MINUTE },
            { name: 'scooter.md', bytes: 1310, changed: now - 200 * MINUTE },
          ],
    trouble:
      who === 'raju'
        ? [
            {
              at: now - 33 * MINUTE,
              clock: clockAt(now - 33 * MINUTE, ahead),
              words: 'You wanted to buy a vada pav at Sunrise Chambers. It is only sold at the chai stall.',
            },
          ]
        : [],
  }
}

/** The same computer after the best model has arrived. */
export const fetched = (setup: State['setup']): State['setup'] => ({
  ...setup,
  advice: { ...setup.advice, models: setup.advice.models.map((one) => ({ ...one, here: one.here || one.best })) },
})

export const sampleState = (now: number, living = true): State => ({
  version: '0.1.0',
  stage: living ? 'living' : 'setup',
  setup: living
    ? {
        ...fetched(SETUP),
        ai: { kind: 'ollama', model: 'gemma4:12b', words: 'gemma4:12b on this computer' },
        trial: {
          state: 'good',
          seconds: 6.4,
          words: 'It works.',
          said: 'Sit. Eat something. Then we talk about the umbrella.',
        },
      }
    : SETUP,
  picture: living ? picture(now) : null,
})
