// The newest words as bubbles over the heads: which ones, how they break into lines, and where they don't cover each
// other.
import type { Event, Person } from '../types.ts'
import { short } from '../words.ts'
import type { Spot, View } from './spots.ts'

type Side = 'over' | 'under' | 'left' | 'right' // of the head

export interface Bubble {
  id: number
  who: string
  kind: 'say' | 'text'
  to: string | null
  lines: string[]
  x: number
  y: number
  wide: number
  high: number
  tip: { x: number; y: number }
  side: Side
}

let pen: CanvasRenderingContext2D | null | undefined

/** How wide a text is, in pixels. */
export function widthOf(text: string, size: number): number {
  if (pen === undefined) {
    try {
      pen = document.createElement('canvas').getContext('2d')
    } catch {
      pen = null
    }
  }
  if (!pen) return text.length * size * 0.5
  pen.font = `500 ${size}px Anek, sans-serif`
  return pen.measureText(text).width
}

/** How wide the name under somebody's feet is, with its frame. */
export const labelWidth = (name: string): number => widthOf(short(name), 12.5) + 14

const cutter = new Intl.Segmenter(undefined, { granularity: 'grapheme' })
/** What a reader takes for one sign, a family of four for instance, can be many letters to the computer. */
const signsOf = (text: string): string[] => Array.from(cutter.segment(text), (one) => one.segment)

export function breakLines(text: string, wide: number, most: number, measure: (text: string) => number): string[] {
  const lines: string[] = []
  let line = ''
  const words = text.replace(/\s+/g, ' ').trim().split(' ')
  for (const whole of words) {
    let word = whole
    while (word) {
      const longer = line ? `${line} ${word}` : word
      if (measure(longer) <= wide) {
        line = longer
        break
      }
      if (line) {
        lines.push(line)
        line = ''
        continue
      }
      // One word wider than the bubble, a long link for instance: it's cut where it has to be, but never inside a sign.
      const signs = signsOf(word)
      let cut = Math.max(1, Math.floor((signs.length * wide) / measure(word)))
      while (cut > 1 && measure(signs.slice(0, cut).join('')) > wide) cut -= 1
      lines.push(signs.slice(0, cut).join(''))
      word = signs.slice(cut).join('')
    }
    if (lines.length > most) break
  }
  if (line) lines.push(line)
  if (lines.length <= most) return lines
  const last = signsOf((lines[most - 1] as string).replace(/[\s.,;:!?]+$/, ''))
  return [...lines.slice(0, most - 1), `${last.slice(0, Math.max(1, last.length - 1)).join('')}…`]
}

const FRESH = 4 * 60_000
const SIZE = 14.5
const LINE = 17
const PAD = 11

interface Box {
  x: number
  y: number
  wide: number
  high: number
}

const shared = (a: Box, b: Box, gap: number): number =>
  Math.max(0, Math.min(a.x + a.wide + gap, b.x + b.wide) - Math.max(a.x - gap, b.x)) *
  Math.max(0, Math.min(a.y + a.high + gap, b.y + b.high) - Math.max(a.y - gap, b.y))

/** A point just above somebody's hair, and one below their name, in the units of the picture. */
export interface Head {
  x: number
  y: number
  foot: number
}
export type Heads = Record<string, Head>

const ASIDE = [0, -0.18, 0.18, -0.36, 0.36]
const UP = [0, 1, 2, 3, 4, 5, 6, 7, 8]

/** The nearest place over a head, or beside it, that covers no other bubble and as few faces as possible. */
function room(
  head: Head,
  wide: number,
  high: number,
  others: readonly Bubble[],
  heads: Heads,
  view: View,
  roof: number,
) {
  const px = 1 / view.scale
  const inside = (left: number) => Math.min(Math.max(left, view.x + 8 * px), view.x + view.wide - wide - 8 * px)
  const faces = Object.values(heads)
    .filter((one) => one.x !== head.x || one.y !== head.y)
    .map((one) => ({ x: one.x - 24, y: one.y, wide: 48, high: 52 }))
  const ceiling = view.y + roof * px
  let best: { left: number; top: number; side: Side } = {
    left: inside(head.x - wide / 2),
    top: head.foot + 12 * px,
    side: 'under',
  }
  let least = Infinity
  const look = (left: number, top: number, side: Side, far: number) => {
    if (top < ceiling) return
    const box = { x: left, y: top, wide, high }
    const covers =
      others.reduce((sum, other) => sum + shared(box, other, 12 * px) * 100, 0) +
      faces.reduce((sum, face) => sum + shared(box, face, 0) * 4, 0)
    const cost = covers + wide * high * far
    if (cost < least) [best, least] = [{ left, top, side }, cost]
  }
  for (const aside of ASIDE) {
    for (const up of UP) {
      const left = inside(head.x - wide / 2 + aside * wide)
      look(left, head.y - high - (12 + up * 22) * px, 'over', up * 0.35 + Math.abs(aside) * 0.4)
    }
  }
  if (least < Infinity) return best
  for (const down of [0, 1, 2, 3]) {
    const top = Math.max(head.y, ceiling) + down * 16 * px
    if (head.x + 44 + wide < view.x + view.wide) look(head.x + 44, top, 'right', down * 0.1)
    if (head.x - 44 - wide > view.x) look(head.x - 44 - wide, top, 'left', down * 0.1)
  }
  for (const aside of ASIDE)
    look(inside(head.x - wide / 2 + aside * wide), head.foot + 12 * px, 'under', 0.2 + Math.abs(aside))
  return best
}

interface Wishes {
  speaks: Heads // whoever may have a bubble
  heads: Heads // everybody whose face should stay free
  now: number
  most: number
  roof: number // pixels at the top that belong to the clock
  nameOf: (id: string) => string
}

export function bubbles(
  feed: readonly Event[],
  view: View,
  { speaks, heads, now, most, roof, nameOf }: Wishes,
): Bubble[] {
  const found: Bubble[] = []
  const seen = new Set<string>()
  const px = 1 / view.scale
  for (let i = feed.length - 1; i >= 0 && found.length < most; i--) {
    const event = feed[i] as Event
    if (now - event.at > FRESH && found.length) break
    if ((event.kind !== 'say' && event.kind !== 'text') || !event.who || !event.said || seen.has(event.who)) continue
    const head = speaks[event.who]
    if (!head) continue
    seen.add(event.who)
    const lines = breakLines(event.said, 178, most === 1 ? 3 : 4, (text) => widthOf(text, SIZE))
    const to = event.kind === 'text' && event.to ? `to ${nameOf(event.to)}` : null
    const inner = Math.max(34, ...lines.map((line) => widthOf(line, SIZE)), to ? widthOf(to, 12) + 18 : 0)
    const wide = (inner + 2 * PAD) * px
    const high = (lines.length * LINE + (to ? 16 : 0) + 2 * PAD - 5) * px
    const { left, top, side } = room(head, wide, high, found, heads, view, roof)
    const tip = {
      over: { x: head.x, y: Math.min(head.y - 2 * px, top + high + 30 * px) },
      under: { x: head.x, y: Math.max(head.foot, top - 30 * px) },
      left: { x: head.x - 30, y: head.y + 24 },
      right: { x: head.x + 30, y: head.y + 24 },
    }[side]
    found.push({ id: event.id, who: event.who, kind: event.kind, to, lines, x: left, y: top, wide, high, tip, side })
  }
  return found
}

export const BUBBLE = { SIZE, LINE, PAD }

/** Names in a crowd would lie on top of each other. Whoever comes first in the list keeps theirs. */
export function namesApart(people: readonly Person[], spots: Record<string, Spot>, scale: number): Person[] {
  const kept: { x: number; y: number; wide: number }[] = []
  return people.filter((one) => {
    const { x, y } = spots[one.id] as Spot
    const wide = labelWidth(one.name)
    const free = kept.every(
      (other) => Math.abs(other.x - x) * scale > (other.wide + wide) / 2 - 6 || Math.abs(other.y - y) * scale > 15,
    )
    if (free) kept.push({ x, y, wide })
    return free
  })
}
