// The street of a world that brought no drawing: a small house for each of its places.
import { memo } from 'react'
import type { Light } from './light.ts'
import type { House } from './spots.ts'
import { breakLines, widthOf } from './bubbles.ts'

const WALLS = ['#9c7a5c', '#5f7d80', '#8a6a7c', '#76805f', '#7a7596']
const TRIMS = ['#c99a68', '#86a6a8', '#b48a9e', '#9ba87c', '#a09bbd']
const DOORS = ['#3f8a86', '#a14b3b', '#4f6aa0', '#8c5a35', '#6d7f45']

function roof(kind: number, x: number, y: number, wide: number, trim: string) {
  if (kind === 1) return <path d={`M${x - 8} ${y}L${x + wide / 2} ${y - 58}L${x + wide + 8} ${y}Z`} fill="#5f4a5c" />
  if (kind === 2) return <path d={`M${x} ${y}q${wide / 2} -56 ${wide} 0z`} fill="#5a5f7c" />
  if (kind === 3)
    return (
      <>
        <path d={`M${x + wide * 0.6} ${y}v-46h26v46z`} fill="#6a5560" />
        <path d={`M${x - 6} ${y}l14 -30h${wide - 16}l14 30z`} fill="#77504a" />
      </>
    )
  return (
    <>
      <path d={`M${x - 6} ${y - 14}h${wide + 12}v16h-${wide + 12}z`} fill={trim} />
      <path d={`M${x + 22} ${y - 14}v-34h44v34z`} fill="#4b5168" />
    </>
  )
}

function One({ house, busy, lamps, dark }: { house: House; busy: boolean; lamps: number; dark: number }) {
  const { x, wide, high, kind } = house
  const top = 760 - high
  const wall = WALLS[kind] as string
  const trim = TRIMS[kind] as string
  const inner = wide - 44
  const name = house.name.replace(/^the /i, '')
  const size = Math.max(12, Math.min(19, (19 * (inner - 14)) / (widthOf(name, 19) * 1.04)))
  const sign = breakLines(name, inner - 12, 1, (text) => widthOf(text, size) * 1.04)[0] ?? ''
  return (
    <g>
      {roof(kind, x, top, wide, trim)}
      <path d={`M${x} ${top}h${wide}V760h-${wide}z`} fill={wall} />
      <path d={`M${x + wide - 16} ${top}h16V760h-16z`} fill="#1a1430" opacity=".2" />
      <path d={`M${x} 540h${wide}v10h-${wide}z`} fill={trim} />
      {house.windows.map((w, i) => (
        <path key={i} d={`M${w.x - 5} ${w.y - 5}h62v76h-62z`} fill={trim} />
      ))}
      <path d={`M${x} ${top}h${wide}V760h-${wide}z`} fill="#0a0f2c" opacity={dark} />
      <rect x={x + 22} y="592" width={inner} height="168" fill="#4a2f2c" />
      <rect x={x + 22} y="592" width={inner} height="168" fill="url(#room)" opacity={busy ? 1 : 0.35} />
      <path
        d={`M${x + 38} 640h${inner * 0.36}M${x + 38} 676h${inner * 0.36}`}
        stroke="#2c1c22"
        strokeWidth="5"
        opacity=".7"
      />
      <path
        transform={`translate(${x} 0)`}
        d="M42 640v-14h9v14zM56 640v-20h8v20zM70 640v-11h11v11zM44 676v-17h12v17zM62 676v-10h9v10z"
        fill={trim}
        opacity=".85"
      />
      <path d={`M${x + wide - 74} 706h40v54h-40z`} fill={DOORS[kind]} opacity=".9" />
      <path d={`M${x + wide - 82} 700h56v8h-56z`} fill={trim} />
      <path d={`M${x + 12} 592l12 -22h${wide - 48}l12 22z`} fill={DOORS[kind]} />
      <rect x={x + 22} y="552" width={inner} height="30" rx="3" fill="#241c33" />
      <text x={x + wide / 2} y="573" textAnchor="middle" className="sign" fontSize={size} fill="#f3ddb0">
        {sign}
      </text>
      <circle cx={x + 14} cy="604" r="34" fill="url(#warm)" opacity={lamps} />
      <path d={`M${x + 8} 598h12l-2 12h-8z`} fill={lamps > 0.3 ? '#ffe2a6' : '#6b6478'} />
    </g>
  )
}

export const Street = memo(function Street({ houses, busy, light }: { houses: House[]; busy: string; light: Light }) {
  return (
    <g>
      <defs>
        <radialGradient id="room" cx=".4" cy=".35" r=".8">
          <stop offset="0" stopColor="#ffc271" stopOpacity=".95" />
          <stop offset=".65" stopColor="#e8873c" stopOpacity=".45" />
          <stop offset="1" stopColor="#3a1c1c" stopOpacity=".5" />
        </radialGradient>
        <radialGradient id="warm">
          <stop offset="0" stopColor="#ffb45e" stopOpacity=".55" />
          <stop offset="1" stopColor="#ff9440" stopOpacity="0" />
        </radialGradient>
      </defs>
      <path d="M-1400 760V430H-900V360H-560V420H-260V330H1420V400H1700V350H2200V420H2600V760Z" fill="#4c4868" />
      <path
        d="M-1400 760V430H-900V360H-560V420H-260V330H1420V400H1700V350H2200V420H2600V760Z"
        fill="#0a0f2c"
        opacity={0.2 + light.dark}
      />
      <path d="M-1400 760H2600V788H-1400Z" fill="#7d7470" />
      <path d="M-1400 784H2600V792H-1400Z" fill="#5a5358" />
      <path d="M-1400 792H2600V1300H-1400Z" fill="#4a4654" />
      <path d="M-1400 760H2600V1300H-1400Z" fill="#0a0f2c" opacity={light.dark} />
      {houses.map((house) => (
        <One
          key={house.id}
          house={house}
          busy={busy.split(' ').includes(house.id)}
          lamps={light.lamps}
          dark={light.dark}
        />
      ))}
    </g>
  )
})
