// The picture: the street at this hour, everybody where they are, and the newest words over their heads.
import { memo, useEffect, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { Figure } from '../people/figure.tsx'
import { lookOf, moodOf } from '../people/looks.ts'
import type { Person, Picture } from '../types.ts'
import { short } from '../words.ts'
import { namesApart, BUBBLE, bubbles, labelWidth, type Bubble, type Heads } from './bubbles.ts'
import { Counter, Front, Glow, Houses, Lit, WINDOWS } from './lane.tsx'
import { lightAt } from './light.ts'
import { Sky } from './sky.tsx'
import { chaiSpots, houses, plainSpots, viewFor, windowOf, type Spot, type View } from './spots.ts'
import { Street } from './street.tsx'

const HEAD = 158 // from the feet to just above the hair

export function useStill(): boolean {
  const ask = () => window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false
  const [still, set] = useState(ask)
  useEffect(() => {
    const wish = window.matchMedia?.('(prefers-reduced-motion: reduce)')
    const heard = () => set(ask())
    wish?.addEventListener('change', heard)
    return () => wish?.removeEventListener('change', heard)
  }, [])
  return still
}

/** The window is the one somebody works in. Next to other work the small movements rest, they would eat the battery. */
function useLookedAt(): boolean {
  const [looked, set] = useState(() => document.hasFocus())
  useEffect(() => {
    const here = () => set(true)
    const away = () => set(false)
    window.addEventListener('focus', here)
    window.addEventListener('blur', away)
    return () => {
      window.removeEventListener('focus', here)
      window.removeEventListener('blur', away)
    }
  }, [])
  return looked
}

function useSize() {
  const ref = useRef<HTMLDivElement>(null)
  const [size, set] = useState({ wide: 980, high: 900 })
  useLayoutEffect(() => {
    const box = ref.current
    if (!box) return
    const read = () => {
      const { width, height } = box.getBoundingClientRect()
      if (width > 0 && height > 0)
        set((old) => (old.wide === width && old.high === height ? old : { wide: width, high: height }))
    }
    read()
    const eye = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(read)
    eye?.observe(box)
    return () => eye?.disconnect()
  }, [])
  return [ref, size] as const
}

/** Walks to a new place on the same street instead of jumping there. */
function Walker({ x, y, still, children }: { x: number; y: number; still: boolean; children: ReactNode }) {
  const ref = useRef<SVGGElement>(null)
  const at = useRef({ x, y })
  useLayoutEffect(() => {
    const from = { ...at.current }
    const way = Math.hypot(x - from.x, y - from.y)
    const put = (nx: number, ny: number, hop = 0) => {
      at.current = { x: nx, y: ny }
      ref.current?.setAttribute('transform', `translate(${nx.toFixed(1)} ${(ny - hop).toFixed(1)})`)
    }
    if (still || way < 1 || document.hidden) return put(x, y)
    const time = Math.min(4200, 500 + way * 7)
    let begun = 0
    let frame = requestAnimationFrame(function step(now) {
      begun ||= now
      const part = Math.min(1, (now - begun) / time)
      const eased = part < 0.5 ? 2 * part * part : 1 - (2 - 2 * part) ** 2 / 2
      put(
        from.x + (x - from.x) * eased,
        from.y + (y - from.y) * eased,
        part < 1 ? Math.abs(Math.sin((way * eased) / 11)) * 3 : 0,
      )
      if (part < 1) frame = requestAnimationFrame(step)
    })
    return () => cancelAnimationFrame(frame)
  }, [x, y, still])
  return (
    <g ref={ref} transform={`translate(${at.current.x} ${at.current.y})`}>
      {children}
    </g>
  )
}

function Mark({ state }: { state: Person['state'] }) {
  if (state === 'thinking') {
    return (
      <g className="thinks">
        <path
          d="M14 -176a10 10 0 0 1 9 -14a13 13 0 0 1 23 -1a10 10 0 0 1 7 15a8 8 0 0 1 -8 6h-24a8 8 0 0 1 -7 -6z"
          fill="#f5e9d3"
        />
        <circle cx="15" cy="-163" r="3.500" fill="#f5e9d3" />
        <circle cx="10" cy="-156" r="2" fill="#f5e9d3" />
        <g fill="#2a2140">
          <circle className="dot dot-1" cx="25" cy="-179" r="2.500" />
          <circle className="dot dot-2" cx="34" cy="-179" r="2.500" />
          <circle className="dot dot-3" cx="43" cy="-179" r="2.500" />
        </g>
      </g>
    )
  }
  if (state === 'asleep')
    return (
      <g className="sleeps" fill="#dfe6ff" fontWeight="700" fontStyle="italic">
        <text x="18" y="-146" fontSize="17">
          z
        </text>
        <text x="28" y="-160" fontSize="22">
          z
        </text>
        <text x="42" y="-176" fontSize="28">
          z
        </text>
      </g>
    )
  return null
}

function Label({ x, y, name, scale }: { x: number; y: number; name: string; scale: number }) {
  const px = 1 / scale
  const wide = labelWidth(name) * px
  return (
    <g transform={`translate(${x} ${y})`} className="label">
      <rect x={-wide / 2} y="0" width={wide} height={18 * px} rx={9 * px} fill="#0b1122" opacity=".78" />
      <text x="0" y={13 * px} textAnchor="middle" fontSize={12.5 * px} fill="#f5e9d3">
        {short(name)}
      </text>
    </g>
  )
}

/**
 * The little tail of a bubble, from its edge to whoever says it. It begins inside the bubble, so no line crosses it.
 */
function stem({ x, y, wide, high, tip, side }: Bubble, px: number): string {
  const half = 7 * px
  if (side === 'left' || side === 'right') {
    const edge = side === 'left' ? x + wide - 2 * px : x + 2 * px
    const at = Math.min(Math.max(tip.y, y + 20 * px), y + high - 20 * px)
    return `M${edge} ${at - half}L${tip.x} ${tip.y}L${edge} ${at + half}Z`
  }
  const edge = side === 'under' ? y + 2 * px : y + high - 2 * px
  const at = Math.min(Math.max(tip.x, x + 18 * px), x + wide - 18 * px)
  return `M${at - half} ${edge}L${tip.x} ${tip.y}L${at + half} ${edge}Z`
}

const Balloon = memo(function Balloon({ bubble, scale }: { bubble: Bubble; scale: number }) {
  const { x, y, wide, high, lines, to, kind } = bubble
  const px = 1 / scale
  const text = kind === 'text'
  const paper = text ? '#24345e' : '#f5e9d3'
  const ink = text ? '#eef2ff' : '#21172b'
  const line = text ? '#5571b8' : 'none'
  const top = y + (BUBBLE.PAD + 10) * px
  return (
    <g className="balloon">
      <path d={stem(bubble, px)} fill={paper} stroke={line} strokeWidth={px} />
      <rect x={x} y={y} width={wide} height={high} rx={13 * px} fill={paper} stroke={line} strokeWidth={px} />
      <path d={stem(bubble, px)} fill={paper} />
      {to && (
        <g fill="#a9c1f5">
          <rect
            x={x + BUBBLE.PAD * px}
            y={y + 8 * px}
            width={8 * px}
            height={12 * px}
            rx={2 * px}
            fill="none"
            stroke="#a9c1f5"
            strokeWidth={1.3 * px}
          />
          <text x={x + (BUBBLE.PAD + 14) * px} y={y + 18.5 * px} fontSize={12 * px}>
            {to}
          </text>
        </g>
      )}
      {lines.map((words, i) => (
        <text
          key={i}
          x={x + BUBBLE.PAD * px}
          y={top + ((to ? 16 : 0) + i * BUBBLE.LINE) * px}
          fontSize={BUBBLE.SIZE * px}
          fill={ink}
          className="words">
          {words}
        </text>
      ))}
    </g>
  )
})

interface Frame {
  x: number
  y: number
  wide: number
  high: number
}

/** Somebody at home, seen through their window. */
function AtHome({ who, world, frame, clip }: { who: Person | null; world: string; frame: Frame; clip: string }) {
  const asleep = who?.state === 'asleep'
  const small = frame.high / 112
  const middle = frame.x + frame.wide / 2
  return (
    <g>
      <clipPath id={clip}>
        <rect x={frame.x} y={frame.y} width={frame.wide} height={frame.high} />
      </clipPath>
      <rect
        x={frame.x}
        y={frame.y}
        width={frame.wide}
        height={frame.high}
        fill={!who ? '#2b2538' : asleep ? '#28305a' : '#e9a24f'}
      />
      {who && !asleep && (
        <rect
          x={frame.x}
          y={frame.y + frame.high * 0.62}
          width={frame.wide}
          height={frame.high * 0.4}
          fill="#b8702f"
          opacity=".6"
        />
      )}
      {who && (
        <g clipPath={`url(#${clip})`}>
          <g transform={`translate(${frame.x + frame.wide / 2} ${frame.y + frame.high + 58 * small}) scale(${small})`}>
            <Figure look={lookOf(who, world)} mood={moodOf(who.feeling)} asleep={asleep} empty={asleep} />
          </g>
          {asleep && (
            <rect x={frame.x} y={frame.y} width={frame.wide} height={frame.high} fill="#1c2450" opacity=".45" />
          )}
        </g>
      )}
      <path
        d={`M${middle} ${frame.y}v${frame.high * (who ? 0.16 : 1)}M${frame.x} ${frame.y + 1}h${frame.wide}`}
        stroke="#5b3c28"
        strokeWidth="3"
      />
    </g>
  )
}

export interface StageProps {
  picture: Picture | null
  minute: number
  below?: number // pixels at the bottom that something else covers
  open?: boolean // the stall is open
  bubblesAtMost?: number
  onPerson?: (id: string) => void
  nameOf?: (id: string) => string
}

export function Stage({
  picture,
  minute,
  below = 0,
  open = true,
  bubblesAtMost,
  onPerson,
  nameOf = (id) => id,
}: StageProps) {
  const [box, { wide, high }] = useSize()
  const still = useStill()
  const looked = useLookedAt()
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 5000)
    return () => clearInterval(timer)
  }, [])
  const quarter = Math.floor(minute / 5) * 5
  const light = useMemo(() => lightAt(quarter), [quarter])
  const people = picture?.people ?? []
  const places = picture?.places ?? []
  const world = picture ? (picture.world.scene ?? '') : 'chai-stall'
  const drawn = world === 'chai-stall'
  const street = useMemo(() => (drawn ? [] : houses(places, people.length)), [drawn, places, people.length])
  const spots = useMemo(
    () => (drawn ? chaiSpots(people, places) : plainSpots(people, places, street)),
    [drawn, people, places, street],
  )
  const last = street[street.length - 1]
  const needs = Math.max(1130, last && street[0] ? last.x + last.wide - street[0].x + 40 : 0)
  const view = useMemo(() => viewFor(wide, high, below, needs), [wide, high, below, needs])

  const frameOf = (spot: Spot): Frame => {
    if (drawn) return WINDOWS[spot.window ?? 0] as Frame
    return { ...windowOf(street, spot.window ?? 0), wide: 52, high: 66 }
  }
  const heads: Heads = {}
  for (const [id, spot] of Object.entries(spots)) {
    const frame = frameOf(spot)
    heads[id] =
      spot.behind === 'window'
        ? { x: frame.x + frame.wide / 2, y: frame.y + 4, foot: frame.y + frame.high + 8 + 18 / view.scale }
        : { x: spot.x, y: spot.y - HEAD + (spot.pose === 'sit' ? 22 : 0), foot: spot.y + 9 + 18 / view.scale }
  }
  const most = bubblesAtMost ?? (high < 420 ? 1 : wide < 700 ? 2 : 3)
  const asleep = new Set(people.filter((one) => one.state === 'asleep').map((one) => one.id))
  const speaks: Heads = Object.fromEntries(Object.entries(heads).filter(([id]) => !asleep.has(id)))
  // On a phone the clock and the buttons lie over the top of the street. Nothing to read may stand under them.
  const roof = high < 420 ? 58 : 4
  const words = picture ? bubbles(picture.feed, view, { speaks, heads, now, most, roof, nameOf }) : []
  usePan(box, view, words[0])

  const awake = people.some((one) => one.at === 'stall' && one.state !== 'asleep')
  const shop = people.some((one) => one.at === 'tailor' && one.state !== 'asleep')
  const outside = people
    .filter((one) => spots[one.id] && spots[one.id]?.behind === null)
    .sort((a, b) => (spots[a.id]?.y ?? 0) - (spots[b.id]?.y ?? 0))
  const walk = (one: Person) => {
    const spot = spots[one.id] as Spot
    return (
      <Walker key={one.id} x={spot.x} y={spot.y} still={still}>
        <g className={onPerson ? 'figure' : undefined} onClick={onPerson && (() => onPerson(one.id))}>
          <ellipse cx="0" cy="0" rx="26" ry="5" fill="#0a0818" opacity=".35" />
          <Figure
            look={lookOf(one, world)}
            mood={moodOf(one.feeling)}
            pose={spot.pose}
            asleep={one.state === 'asleep'}
            reads={spot.reads === true}
          />
          <Mark state={one.state} />
        </g>
      </Walker>
    )
  }
  /** The names come after everybody, so that nobody stands in front of one. */
  const label = (one: Person) => {
    const spot = spots[one.id] as Spot
    return (
      <Walker key={one.id} x={spot.x} y={spot.y} still={still}>
        <g className={onPerson ? 'figure' : undefined} onClick={onPerson && (() => onPerson(one.id))}>
          <Label x={0} y={9} name={one.name} scale={view.scale} />
        </g>
      </Walker>
    )
  }
  const behind = people.filter((one) => spots[one.id]?.behind === 'counter')
  const windows = drawn ? WINDOWS.map((_, i) => i) : people.map((_, i) => i)
  const atWindow = (i: number) =>
    people.find((one) => spots[one.id]?.behind === 'window' && spots[one.id]?.window === i) ?? null

  return (
    <div className="stage" ref={box} tabIndex={view.pans ? 0 : undefined}>
      <svg
        viewBox={`${view.x} ${view.y} ${view.wide} ${view.high}`}
        width={Math.round(view.wide * view.scale)}
        height={Math.round(high)}
        className={picture?.paused || !looked ? 'scene still' : 'scene'}
        role="img"
        aria-label={describe(picture, people)}
        focusable="false">
        <Sky light={light} minute={quarter} />
        {drawn ? (
          <>
            <Houses dark={light.dark} shop={shop} />
            <Lit lamps={light.lamps} open={open} shop={shop} quiet={!awake} />
          </>
        ) : (
          <Street houses={street} light={light} busy={[...new Set(people.map((one) => one.at))].join(' ')} />
        )}
        {windows.map((i) => {
          const who = atWindow(i)
          const frame = drawn ? (WINDOWS[i] as Frame) : { ...windowOf(street, i), wide: 52, high: 66 }
          return (
            <g
              key={i}
              className={who && onPerson ? 'figure' : undefined}
              onClick={who && onPerson ? () => onPerson(who.id) : undefined}>
              <AtHome who={who} world={world} frame={frame} clip={`home-${i}`} />
              {who && (
                <g transform={`translate(${frame.x + frame.wide / 2 + 4} ${frame.y + 122})`}>
                  <Mark state={who.state} />
                </g>
              )}
              {who && frame.y + frame.high + 8 > view.y + roof / view.scale && (
                <Label x={frame.x + frame.wide / 2} y={frame.y + frame.high + 8} name={who.name} scale={view.scale} />
              )}
            </g>
          )
        })}
        {behind.map(walk)}
        {drawn && (
          <>
            <Counter awake={awake} />
            <Front open={open} lamps={light.lamps} shop={shop} quiet={!awake} />
          </>
        )}
        {outside.map(walk)}
        {drawn && open && behind[0] && <Label x={552} y={722} name={behind[0].name} scale={view.scale} />}
        {(drawn ? outside : namesApart([...outside].reverse(), spots, view.scale)).map(label)}
        {drawn && <Glow open={open && awake} lamps={light.lamps} />}
        <g pointerEvents="none">
          {[...words].reverse().map((bubble) => (
            <Balloon key={bubble.id} bubble={bubble} scale={view.scale} />
          ))}
        </g>
      </svg>
    </div>
  )
}

/**
 * In a narrow window the street is wider than the glass. It follows whoever speaks, unless somebody moved it by hand
 * just now.
 */
function usePan(box: { current: HTMLDivElement | null }, view: View, newest: Bubble | undefined) {
  const touched = useRef(0)
  const first = useRef(true)
  useEffect(() => {
    const glass = box.current
    if (!glass) return
    const touch = () => {
      touched.current = Date.now()
    }
    for (const kind of ['pointerdown', 'wheel', 'touchstart']) glass.addEventListener(kind, touch, { passive: true })
    return () => {
      for (const kind of ['pointerdown', 'wheel', 'touchstart']) glass.removeEventListener(kind, touch)
    }
  }, [box])
  const x = newest ? newest.tip.x * 0.4 + (newest.x + newest.wide / 2) * 0.6 : 620
  useEffect(() => {
    const glass = box.current
    if (!glass || !view.pans || Date.now() - touched.current < 12_000) return
    const left = (x - view.x) * view.scale - glass.clientWidth / 2
    glass.scrollTo?.({ left, behavior: first.current ? 'instant' : 'smooth' })
    first.current = false
  }, [box, x, view])
}

function describe(picture: Picture | null, people: readonly Person[]): string {
  if (!picture) return 'A small street at dusk. The stall is still closed.'
  const where = (one: Person) => {
    const place = picture.places.find((other) => other.id === one.at)
    return place?.private ? `in ${place.name}` : `at ${place?.name ?? 'some other place'}`
  }
  const lines = people
    .map((one) => `${one.name} is ${where(one)}${one.state === 'asleep' ? ', asleep' : ''}.`)
  return `${picture.world.title}. ${lines.join(' ')}`
}
