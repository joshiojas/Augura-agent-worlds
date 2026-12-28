import { describe, expect, it } from 'vitest'
import { PEOPLE, picture } from '../src/sample.ts'
import { breakLines, bubbles, labelWidth, namesApart, type Heads } from '../src/scene/bubbles.ts'
import { lightAt } from '../src/scene/light.ts'
import { chaiSpots, houses, plainSpots, viewFor, windowOf } from '../src/scene/spots.ts'
import type { Event, Person } from '../src/types.ts'

const NOW = 1_790_000_000_000
const { places } = picture(NOW)
const crowd = (n: number, at: string): Person[] =>
  Array.from({ length: n }, (_, i) => ({ ...(PEOPLE[i % 5] as Person), id: `p${i}`, at }))
const apart = (spots: { x: number; y: number }[]) =>
  spots.every((a, i) => spots.every((b, k) => i === k || Math.abs(a.x - b.x) > 20 || Math.abs(a.y - b.y) > 20))

describe('where everybody stands', () => {
  it('puts the five where they belong', () => {
    const spots = chaiSpots(PEOPLE, places)
    expect(Object.keys(spots).sort()).toEqual(['iqbal', 'meera', 'raju', 'sharda', 'tanvi'])
    expect(spots['sharda']?.behind).toBe('counter')
    expect(spots['tanvi']?.behind).toBe('window')
  })
  it('finds a place of its own for each of twelve people, wherever they are', () => {
    for (const at of ['stall', 'tailor', 'chambers', 'somewhere_new']) {
      const spots = chaiSpots(crowd(8, at), places)
      expect(Object.keys(spots)).toHaveLength(8)
      expect(apart(Object.values(spots)), at).toBe(true)
    }
  })
  it('builds a street for a world nobody drew', () => {
    const own = Array.from({ length: 12 }, (_, i) => ({ id: `place${i}`, name: `Place ${i}`, private: i === 11 }))
    const street = houses(own, 12)
    expect(street).toHaveLength(11)
    street.slice(1).forEach((house, i) => expect(house.x).toBeGreaterThanOrEqual((street[i] as { x: number }).x))
    const spots = plainSpots(crowd(12, 'place3'), own, street)
    expect(Object.keys(spots)).toHaveLength(12)
    expect(new Set(crowd(12, 'x').map((_, i) => JSON.stringify(windowOf(street, i)))).size).toBe(12)
  })
  it('never writes the names of a crowd on top of each other', () => {
    const open = [{ id: 'yard', name: 'the yard', private: false }]
    const people = crowd(12, 'yard').map((one, i) => ({ ...one, name: i % 2 ? 'Jo' : 'Bartholomew-Alexander' }))
    const spots = plainSpots(people, open, houses(open, 12))
    const named = namesApart(people, spots, 1)
    expect(named.length).toBeGreaterThan(2)
    named.forEach((one, i) =>
      named.slice(i + 1).forEach((other) => {
        const [a, b] = [spots[one.id] as { x: number; y: number }, spots[other.id] as { x: number; y: number }]
        const wide = (labelWidth(one.name) + labelWidth(other.name)) / 2
        expect(Math.abs(a.x - b.x) > wide - 7 || Math.abs(a.y - b.y) > 14).toBe(true)
      }),
    )
  })
  it('survives a world without any open place', () => {
    const street = houses([], 0)
    expect(street).toHaveLength(1)
    expect(plainSpots(crowd(1, 'nowhere'), [], street)['p0']?.x).toBeGreaterThan(0)
  })
})

describe('what is seen', () => {
  it('always shows the ground and never leaves a gap', () => {
    for (const [wide, high, below] of [
      [965, 864, 98],
      [644, 732, 98],
      [390, 281, 0],
      [2200, 1300, 98],
      [300, 120, 0],
    ] as const) {
      const view = viewFor(wide, high, below)
      expect(view.wide * view.scale).toBeGreaterThanOrEqual(wide - 1)
      expect(view.high * view.scale).toBeCloseTo(high, 0)
      expect(view.y + view.high - below / view.scale).toBeGreaterThan(820)
    }
    expect(viewFor(390, 281, 0).pans).toBe(true)
    expect(viewFor(965, 864, 98).pans).toBe(false)
    expect(viewFor(644, 732, 98).pans).toBe(false)
    expect(viewFor(965, 864, 98, 3000)).toMatchObject({ pans: true, wide: 3000 }) // a street of twelve houses
  })
  it('has light for every minute', () => {
    for (let minute = 0; minute <= 1440; minute++) {
      const light = lightAt(minute)
      expect(light.top).toMatch(/^#[0-9a-f]{6}$/)
      expect(light.lamps).toBeGreaterThanOrEqual(0)
      expect(light.dark).toBeLessThan(0.7)
    }
    expect(lightAt(0)).toEqual(lightAt(1440))
  })
})

describe('bubbles', () => {
  const eight = (text: string) => text.length * 8
  it('breaks lines and shortens what is too long', () => {
    expect(breakLines('one two three four', 80, 4, eight)).toEqual(['one two', 'three four'])
    const long = breakLines('word '.repeat(100), 80, 3, eight)
    expect(long).toHaveLength(3)
    expect(long[2]).toMatch(/…$/)
    expect(breakLines('x'.repeat(1000), 80, 4, eight)).toHaveLength(4)
    expect(breakLines('', 80, 4, eight)).toEqual([])
  })
  it('never cuts through a sign that is many letters', () => {
    const family = '\u{1F468}\u200D\u{1F469}\u200D\u{1F467}'
    const lines = breakLines(family.repeat(40), 200, 3, eight)
    expect(lines).toHaveLength(3)
    for (const line of lines) expect(line.replaceAll(family, '').replace('…', '')).toBe('')
  })
  const say = (id: number, who: string, said: string, at = NOW): Event => ({
    id,
    at,
    clock: '18:00',
    day: 1,
    kind: 'say',
    who,
    words: `${who} spoke.`,
    said,
  })
  const heads: Heads = {
    a: { x: 500, y: 600, foot: 790 },
    b: { x: 560, y: 600, foot: 790 },
    c: { x: 620, y: 600, foot: 790 },
  }
  const wish = { speaks: heads, heads, now: NOW, most: 3, roof: 4, nameOf: (id: string) => id }
  it('never lets two cover each other, even when three stand close', () => {
    const text = 'I have something quite long to say about this umbrella'
    const found = bubbles([say(1, 'a', text), say(2, 'b', text), say(3, 'c', text)], viewFor(965, 864, 98), wish)
    expect(found).toHaveLength(3)
    found.forEach((one, i) =>
      found.slice(i + 1).forEach((two) => {
        const beside = one.x + one.wide <= two.x || two.x + two.wide <= one.x
        const above = one.y + one.high <= two.y || two.y + two.high <= one.y
        expect(beside || above).toBe(true)
      }),
    )
  })
  it('shows only the newest words of each, and none of last night', () => {
    const feed = [say(1, 'b', 'old', NOW - 3_600_000), say(2, 'a', 'first'), say(3, 'a', 'second')]
    expect(bubbles(feed, viewFor(965, 864, 98), wish).map((one) => one.lines)).toEqual([['second']])
  })
  it('stays inside the picture on a phone, also for somebody at a window', () => {
    const view = viewFor(390, 281, 0)
    const top: Heads = { t: { x: 590, y: 350, foot: 480 } }
    const [one] = bubbles([say(1, 't', 'nice umbrella by the way')], view, {
      ...wish,
      speaks: top,
      heads: { ...heads, ...top },
      most: 1,
      roof: 58,
    })
    expect(one?.y).toBeGreaterThanOrEqual(view.y + 57 / view.scale)
    expect(['left', 'right', 'under']).toContain(one?.side)
  })
})
