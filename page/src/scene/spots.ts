// Where in the picture somebody stands. Only places and numbers here, so it can be tested without a browser.
import { hash } from '../people/looks.ts'
import type { Person, Picture } from '../types.ts'

export interface Spot {
  x: number
  y: number // the feet
  pose: 'stand' | 'sit'
  behind: 'window' | 'counter' | null // what stands in front of them
  window?: number
  reads?: boolean
}
type Place = Picture['places'][number]

const stand = (x: number, y: number): Spot => ({ x, y, pose: 'stand', behind: null })
const sit = (x: number, y = 782): Spot => ({ x, y, pose: 'sit', behind: null })

/**
 * The usual place of the people the lane was drawn for, and then the free places in the order in which they fill up.
 */
const USUAL: Record<string, Record<string, Spot>> = {
  stall: {
    sharda: { x: 552, y: 748, pose: 'stand', behind: 'counter' },
    iqbal: { ...sit(806), reads: true },
    raju: stand(692, 802),
    meera: stand(392, 802),
    tanvi: sit(490),
  },
  tailor: { meera: stand(300, 762) },
}
const FREE: Record<string, Spot[]> = {
  stall: [
    sit(756),
    stand(692, 802),
    sit(806),
    stand(392, 802),
    sit(490),
    stand(560, 812),
    stand(856, 806),
    stand(626, 818),
  ],
  tailor: [stand(396, 800), stand(262, 794), stand(330, 808), stand(300, 762)],
  chambers: [stand(118, 764), stand(178, 792), stand(66, 794), stand(224, 802)],
  lane: [stand(934, 806), stand(872, 812), stand(988, 814), stand(1132, 802), stand(230, 812)],
}
const WINDOW_OF: Record<string, number> = { meera: 0, sharda: 1, tanvi: 2, iqbal: 3, raju: 4 }
export const CHAI_PLACES = Object.keys(FREE)

const near = (a: Spot, b: Spot) => Math.abs(a.x - b.x) < 34 && Math.abs(a.y - b.y) < 40

export function chaiSpots(people: readonly Person[], places: readonly Place[]): Record<string, Spot> {
  const spots: Record<string, Spot> = {}
  const taken: Spot[] = []
  const settle = (id: string, spot: Spot) => {
    spots[id] = spot
    taken.push(spot)
  }
  const isPrivate = (at: string) => places.find((place) => place.id === at)?.private ?? at === 'home'
  const known = (at: string) => (at in FREE ? at : 'lane')
  for (const one of people) if (USUAL[one.at]?.[one.id]) settle(one.id, USUAL[one.at]?.[one.id] as Spot)
  people.forEach((one, i) => {
    if (spots[one.id]) return
    if (isPrivate(one.at)) {
      const window = WINDOW_OF[one.id] ?? i % 5
      spots[one.id] = { x: 0, y: 0, pose: 'stand', behind: 'window', window }
      return
    }
    const free = FREE[known(one.at)] as Spot[]
    const found = free.find((spot) => !taken.some((other) => near(spot, other)))
    const last = free[free.length - 1] as Spot
    settle(one.id, found ?? { ...last, x: last.x + 26 * (i + 1) })
  })
  return spots
}

// == A world nobody drew: one house for each place, everybody's own room in the windows above ==

export interface House {
  id: string
  name: string
  x: number
  wide: number
  high: number
  kind: number
  windows: { x: number; y: number }[]
}

export function houses(places: readonly Place[], rooms: number): House[] {
  const open = places.filter((place) => !place.private)
  const shown = open.length ? open : [{ id: 'lane', name: 'the street', private: false }]
  const wide = Math.max(176, Math.min(300, 1100 / shown.length))
  const start = 577 - (wide * shown.length) / 2
  const each = Math.ceil(rooms / shown.length)
  return shown.map((place, i) => {
    const h = hash(place.id)
    const rows = Math.max(1, Math.ceil(each / 2))
    const high = 250 + rows * 104 + (h % 4) * 16
    const x = start + i * wide
    const windows = Array.from({ length: rows * 2 }, (_, k) => ({
      x: x + wide * (k % 2 ? 0.7 : 0.3) - 26,
      y: 760 - 300 - Math.floor(k / 2) * 104,
    }))
    return { id: place.id, name: place.name, x, wide, high, kind: h % 5, windows }
  })
}

export function plainSpots(
  people: readonly Person[],
  places: readonly Place[],
  street: readonly House[],
): Record<string, Spot> {
  const spots: Record<string, Spot> = {}
  const count = new Map<string, number>()
  people.forEach((one, i) => {
    const place = places.find((other) => other.id === one.at)
    if (place?.private) {
      spots[one.id] = { x: 0, y: 0, pose: 'stand', behind: 'window', window: i }
      return
    }
    const house = street.find((other) => other.id === one.at) ?? (street[0] as House)
    const n = count.get(house.id) ?? 0
    count.set(house.id, n + 1)
    // Five in a row, and the next row in the gaps, so that every face and every name can be seen.
    const row = Math.floor(n / 5)
    const order = ([0, 1, -1, 2, -2][n % 5] as number) + (row % 2) / 2
    const step = Math.min(62, Math.max(50, house.wide / 4))
    spots[one.id] = stand(house.x + house.wide / 2 + order * step, 772 + row * 20)
  })
  return spots
}

/** Which window of the street belongs to the person with this number. */
export function windowOf(street: readonly House[], i: number): { x: number; y: number } {
  const house = street[i % street.length] as House
  return house.windows[Math.floor(i / street.length) % house.windows.length] as { x: number; y: number }
}

// == What is seen ==

export interface View {
  scale: number
  x: number
  y: number
  wide: number
  high: number
  pans: boolean // the street is wider than the glass
}

const LEFT = 6
const WIDE = 1130
const FLOOR = 842

/** The part of the picture that is seen in a window of this size, when `below` pixels at the bottom are covered. */
export function viewFor(wide: number, high: number, below: number, needs = WIDE): View {
  const small = wide < 600 && high - below < 520 // a phone: the street is wider than the glass, and one pushes it
  const fit = wide / needs
  const narrow = Math.max(fit, high / 1180) // never more than a third of sky: rather lose a little at both sides
  const scale = small ? Math.max(fit, (high - below) / 620) : Math.min(narrow, Math.max(0.3, (high - below) / 890))
  const seen = wide / scale
  const w = small || seen < needs * 0.7 ? Math.max(needs, seen) : seen // a little less at both sides, or it pans
  const h = high / scale
  const floor = small ? FLOOR + 12 : FLOOR
  return {
    scale,
    x: LEFT + WIDE / 2 - w / 2,
    y: floor + below / scale - h,
    wide: w,
    high: h,
    pans: w * scale > wide + 2,
  }
}
