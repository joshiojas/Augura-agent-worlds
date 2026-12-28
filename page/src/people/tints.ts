// A readable colour for every name. The world says what somebody wears; here it's only about telling names apart on a
// dark page. So each person gets the nearest of twelve tints that all have enough contrast, and nobody shares one
// while there are enough.
import type { Person } from '../types.ts'
import { safeColor } from './looks.ts'

export const TINTS = [
  '#f2a35a',
  '#7db8e8',
  '#ec8fba',
  '#8fcaa0',
  '#ab9ff5',
  '#6fcbbf',
  '#e5cc6b',
  '#f5907a',
  '#b3c0d9',
  '#b5cf72',
  '#d79dea',
  '#d9c3a0',
]

type Lab = [number, number, number]

function lab(color: string): Lab {
  const part = (at: number) => {
    const c = parseInt(color.slice(at, at + 2), 16) / 255
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4
  }
  const [r, g, b] = [part(1), part(3), part(5)]
  const l = Math.cbrt(0.4122 * r + 0.5363 * g + 0.0515 * b)
  const m = Math.cbrt(0.2119 * r + 0.6807 * g + 0.1074 * b)
  const s = Math.cbrt(0.0883 * r + 0.2817 * g + 0.63 * b)
  return [
    0.2105 * l + 0.7936 * m - 0.0041 * s,
    1.978 * l - 2.4286 * m + 0.4506 * s,
    0.0259 * l + 0.7828 * m - 0.8087 * s,
  ]
}

/** Only the hue counts, and a little how colourful something is. How dark it is doesn't. */
function apart(one: Lab, two: Lab): number {
  const size = (c: Lab) => Math.hypot(c[1], c[2])
  const strong = Math.min(size(one), size(two))
  const turn = Math.abs(Math.atan2(one[2], one[1]) - Math.atan2(two[2], two[1]))
  return strong * Math.min(turn, 2 * Math.PI - turn) + Math.abs(size(one) - size(two)) * 0.6
}

const LABS = TINTS.map(lab)

export function tintsOf(people: readonly Pick<Person, 'id' | 'color'>[]): Record<string, string> {
  const free = new Set(TINTS.keys())
  const found: Record<string, string> = {}
  for (const { id, color } of people) {
    if (!free.size) for (const i of TINTS.keys()) free.add(i)
    const own = lab(safeColor(color))
    const best = [...free].sort((a, b) => apart(own, LABS[a] as Lab) - apart(own, LABS[b] as Lab))[0] as number
    free.delete(best)
    found[id] = `tint-${best}`
  }
  return found
}
