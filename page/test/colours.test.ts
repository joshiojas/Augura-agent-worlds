import { readFileSync } from 'node:fs'
import { expect, it } from 'vitest'
import { lookOf, safeColor } from '../src/people/looks.ts'
import { TINTS, tintsOf } from '../src/people/tints.ts'
import { PEOPLE } from '../src/sample.ts'

const css = readFileSync('src/styles/base.css', 'utf8')
const token = (name: string) => new RegExp(`--${name}: (#[0-9a-f]{6})`).exec(css)?.[1] ?? `no ${name}`

function light(color: string): number {
  const part = (at: number) => {
    const c = parseInt(color.slice(at, at + 2), 16) / 255
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4
  }
  return 0.2126 * part(1) + 0.7152 * part(3) + 0.0722 * part(5)
}
const contrast = (a: string, b: string) => {
  const [high, low] = [light(a), light(b)].sort((x, y) => y - x) as [number, number]
  return (high + 0.05) / (low + 0.05)
}

it('has enough contrast for every text on every dark ground', () => {
  for (const ground of ['night-0', 'night-1', 'night-2', 'night-3']) {
    for (const text of ['cream', 'cloud', 'mist', 'stove', 'shutter', 'rust']) {
      const found = contrast(token(text), token(ground))
      expect(found, `${text} on ${ground}`).toBeGreaterThanOrEqual(4.5)
    }
    for (const tint of TINTS) expect(contrast(tint, token(ground)), `${tint} on ${ground}`).toBeGreaterThanOrEqual(4.5)
  }
  expect(contrast(token('ink'), token('stove'))).toBeGreaterThanOrEqual(4.5)
})

it('has the same tints in the styles and in the code', () => {
  TINTS.forEach((tint, i) => expect(css).toMatch(new RegExp(`\\.tint-${i} \\{\\s*--tint: ${tint};`)))
})

it('gives everybody a tint of their own', () => {
  expect(new Set(Object.values(tintsOf(PEOPLE))).size).toBe(PEOPLE.length)
  const same = Array.from({ length: 12 }, (_, i) => ({ id: `p${i}`, color: '#D9742B' }))
  expect(new Set(Object.values(tintsOf(same))).size).toBe(12)
  expect(Object.keys(tintsOf([...same, { id: 'one_more', color: 'orange' }]))).toHaveLength(13)
})

it('draws everybody, also people nobody drew, and always the same way', () => {
  const stranger = { id: 'mira', role: 'nurse', color: 'red; background: url(x)', age: 71 }
  expect(lookOf(stranger)).toEqual(lookOf({ ...stranger }))
  expect(safeColor(stranger.color)).toMatch(/^#[0-9a-f]{6}$/i)
  expect(lookOf(PEOPLE[0] as never, 'chai-stall')).not.toEqual(lookOf(PEOPLE[0] as never))
})
