// What somebody looks like. The people of the chai stall are drawn from life. Everybody else gets a look from their id
// and their work, always the same one.

export type Body = 'saree' | 'shirt' | 'kurta' | 'sweater' | 'hoodie' | 'dress' | 'coat'
export type Hair =
  'bun' | 'spikes' | 'bob' | 'sides' | 'messy' | 'short' | 'braid' | 'long' | 'curls' | 'cap' | 'scarf' | 'bald'
export type Carry =
  | 'ladle'
  | 'carrier'
  | 'scissors'
  | 'newspaper'
  | 'laptop'
  | 'book'
  | 'bag'
  | 'broom'
  | 'cup'
  | 'phone'
  | 'basket'
  | 'spanner'
  | 'brush'
  | 'lantern'
  | 'flowers'
export type Extra =
  'specs' | 'round-specs' | 'moustache' | 'beard' | 'bindi' | 'earrings' | 'big-ears' | 'headphones' | 'tape' | 'pencil'

export interface Look {
  body: Body
  hair: Hair
  hairColor: string
  skin: string
  color: string // the main piece of clothing
  second: string
  legs: string
  carries: Carry
  extras: readonly Extra[]
  tall: number // 1 is ordinary
  wide: number
}

type Drawn = Omit<Look, 'color'>

const CHAI_STALL: Record<string, Drawn> = {
  sharda: {
    body: 'saree',
    hair: 'bun',
    hairColor: '#8f8b93',
    skin: '#a5683f',
    second: '#f3c169',
    legs: '#7d3a17',
    carries: 'ladle',
    extras: ['bindi', 'earrings', 'pencil', 'specs'],
    tall: 0.97,
    wide: 1.17,
  },
  raju: {
    body: 'shirt',
    hair: 'spikes',
    hairColor: '#1d1a20',
    skin: '#8d5533',
    second: '#e9dfc9',
    legs: '#4a4238',
    carries: 'carrier',
    extras: ['big-ears'],
    tall: 1.02,
    wide: 0.9,
  },
  meera: {
    body: 'kurta',
    hair: 'bob',
    hairColor: '#241b22',
    skin: '#b67c51',
    second: '#f0c987',
    legs: '#3b2136',
    carries: 'scissors',
    extras: ['tape', 'earrings'],
    tall: 1.03,
    wide: 0.96,
  },
  iqbal: {
    body: 'sweater',
    hair: 'sides',
    hairColor: '#e8e4dc',
    skin: '#b98a63',
    second: '#ece2cc',
    legs: '#d8ccb3',
    carries: 'newspaper',
    extras: ['moustache', 'specs'],
    tall: 1.07,
    wide: 0.97,
  },
  tanvi: {
    body: 'hoodie',
    hair: 'messy',
    hairColor: '#2a1d1c',
    skin: '#a66d49',
    second: '#7f8597',
    legs: '#2f3a57',
    carries: 'laptop',
    extras: ['round-specs', 'headphones'],
    tall: 0.96,
    wide: 0.94,
  },
}

const BODIES: Body[] = ['shirt', 'kurta', 'dress', 'hoodie', 'coat', 'sweater', 'shirt', 'dress']
const HAIRS: Hair[] = [
  'short',
  'long',
  'curls',
  'braid',
  'cap',
  'bob',
  'bald',
  'messy',
  'scarf',
  'spikes',
  'bun',
  'sides',
]
const SKINS = ['#e8bd98', '#8d5533', '#c98f68', '#6b4129', '#f0cdb0', '#a66d49', '#b98a63', '#543322']
const HAIR_COLORS = ['#241b22', '#5b3a25', '#1d1a20', '#8c5a2b', '#3c2a24', '#b98d4f']
const LEGS = ['#2f3a57', '#4a4238', '#3a3345', '#33453f', '#544536']
const SECONDS = ['#ece2cc', '#cfd6e6', '#f0c987', '#7f8597', '#d9b8c4']

const WORK: [RegExp, Carry][] = [
  [/cook|chef|baker|stall|kitchen|soup|tea|coffee|bar\b|barista|inn/i, 'ladle'],
  [/tailor|hair|barber|sew/i, 'scissors'],
  [/teach|student|librar|writer|poet|priest|monk|scholar/i, 'book'],
  [/program|develop|engineer|account|data|hacker|office/i, 'laptop'],
  [/doctor|nurse|post|courier|deliver|sales|merchant|trade/i, 'bag'],
  [/clean|sweep|janitor|caretaker/i, 'broom'],
  [/farm|market|fruit|grocer|shop|fish/i, 'basket'],
  [/mechanic|plumb|repair|smith|build|carpent/i, 'spanner'],
  [/paint|art|design|draw/i, 'brush'],
  [/guard|night|watch|sailor|miner|keeper/i, 'lantern'],
  [/garden|flor|flower/i, 'flowers'],
  [/news|journal|retired|clerk/i, 'newspaper'],
]
const ANYTHING: Carry[] = ['book', 'cup', 'bag', 'phone', 'newspaper', 'basket', 'flowers']

/** A number from a text that is spread well and always the same. */
export function hash(text: string): number {
  let h = 2166136261
  for (let i = 0; i < text.length; i++) h = Math.imul(h ^ text.charCodeAt(i), 16777619)
  h ^= h >>> 15
  h = Math.imul(h, 2246822519)
  return (h ^ (h >>> 13)) >>> 0
}

export const safeColor = (color: string, instead = '#6f86b8'): string =>
  /^#[0-9a-f]{6}$/i.test(color) ? color : instead

export function lookOf(person: { id: string; role: string; color: string; age?: number }, world?: string): Look {
  const color = safeColor(person.color)
  const known = world === 'chai-stall' ? CHAI_STALL[person.id] : undefined
  if (known) return { ...known, color }
  const h = hash(person.id)
  const pick = <T>(from: readonly T[], turn: number): T => from[(h >>> turn) % from.length] as T
  const old = (person.age ?? 35) >= 60
  const extras: Extra[] = []
  if (h % 3 === 0) extras.push(h % 2 ? 'specs' : 'round-specs')
  if (h % 5 === 1) extras.push('earrings')
  const hair = pick(HAIRS, 4)
  if (['short', 'bald', 'sides', 'cap'].includes(hair) && h % 4 === 2) extras.push(h % 8 === 2 ? 'beard' : 'moustache')
  return {
    body: pick(BODIES, 2),
    hair,
    hairColor: old ? '#c9c5c4' : pick(HAIR_COLORS, 7),
    skin: pick(SKINS, 9),
    color,
    second: pick(SECONDS, 11),
    legs: pick(LEGS, 13),
    extras,
    carries: WORK.find(([work]) => work.test(person.role))?.[1] ?? pick(ANYTHING, 15),
    tall: 0.95 + ((h >>> 5) % 12) / 100,
    wide: 0.9 + ((h >>> 8) % 25) / 100,
  }
}

export type Mood = 'fine' | 'happy' | 'cross' | 'worried' | 'tired' | 'sad'

const MOODS: [RegExp, Mood][] = [
  [/annoy|angry|cross|irritat|furious|grumpy|offended|jealous|impatient|fed up|stubborn|suspicious/i, 'cross'],
  [/worr|afraid|anxious|nervous|scared|guilty|asham|embarrass|uneasy|torn|stress|tense/i, 'worried'],
  [/tired|sleepy|exhaust|bored|weary|hungry|worn/i, 'tired'],
  [/sad|lonely|hurt|low|down|miss|heavy|homesick|disappointed/i, 'sad'],
  [
    /good|happy|proud|excited|cheer|hopeful|glad|warm|amused|content|curious|relieved|playful|pleased|delight|touched/i,
    'happy',
  ],
]

/** A face for a feeling. Feelings are free words, so this only looks for the common ones. */
export const moodOf = (feeling: string): Mood => MOODS.find(([words]) => words.test(feeling))?.[1] ?? 'fine'

/** A little lighter (above 0) or darker (below 0). */
export function shade(color: string, by: number): string {
  const hex = safeColor(color).slice(1)
  const to = by > 0 ? 255 : 0
  const part = (at: number) => {
    const value = parseInt(hex.slice(at, at + 2), 16)
    return Math.round(value + (to - value) * Math.abs(by))
      .toString(16)
      .padStart(2, '0')
  }
  return `#${part(0)}${part(2)}${part(4)}`
}
