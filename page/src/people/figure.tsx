// A whole person, drawn from the feet at 0/0 upwards, about 150 high. Standing or sitting on something 44 high.
import { memo, type ReactNode } from 'react'
import { Head } from './head.tsx'
import { shade, type Body, type Carry, type Look, type Mood } from './looks.ts'

export type Pose = 'stand' | 'sit'

const line = (d: string, color: string, width: number) => (
  <path d={d} stroke={color} strokeWidth={width} fill="none" strokeLinecap="round" strokeLinejoin="round" />
)

interface Clothes {
  below: (look: Look) => ReactNode
  torso: (look: Look) => ReactNode
  long: boolean
}

const trousers = (color: string) => (
  <>
    <path d="M-14 -68H14L12.500 -6H3L0 -48L-3 -6H-12.500Z" fill={color} />
    <path d="M3 -6L0 -48L1 -68H14L12.500 -6Z" fill="#000" opacity=".14" />
  </>
)
const TOP = 'M-20 -96C-18 -104 -8 -106 0 -106S18 -104 20 -96'

const CLOTHES: Record<Body, Clothes> = {
  saree: {
    below: ({ color }) => (
      <>
        <path d="M-17 -72H17C22 -50 24 -22 25 -5Q0 1 -25 -5C-24 -22 -22 -50 -17 -72Z" fill={color} />
        <path
          d="M-4 -70C0 -45 -2 -20 -6 -3M5 -70C10 -45 11 -22 10 -3"
          stroke={shade(color, -0.25)}
          strokeWidth="1.500"
          fill="none"
        />
        <path d="M-25 -9Q0 -3 25 -9V-5Q0 1 -25 -5Z" fill={shade(color, 0.42)} />
      </>
    ),
    torso: ({ color, second, skin }) => (
      <>
        <path d={`${TOP}L18 -70H-18Z`} fill={shade(color, -0.42)} />
        <path d="M-17.500 -76H17.500L18 -70H-18Z" fill={skin} opacity=".9" />
        <path d="M-19 -99C-8 -104 -3 -103 1 -99C8 -88 15 -76 19 -66L-18 -64C-19 -74 -20 -88 -19 -99Z" fill={color} />
        <path d="M-3 -103C6 -92 15 -78 19 -66" stroke={shade(second, 0.05)} strokeWidth="2.600" fill="none" />
        <path d="M-18 -72L19 -66L18 -61L-18 -65Z" fill={shade(color, -0.18)} />
      </>
    ),
    long: true,
  },
  shirt: {
    below: ({ legs }) => trousers(legs),
    torso: ({ color, second }) => (
      <>
        <path d={`${TOP}L22 -58Q0 -53 -22 -58Z`} fill={color} />
        <path d="M0 -104V-56" stroke={shade(color, -0.3)} strokeWidth="1.200" />
        <path d="M-7 -105L0 -96L7 -105L3 -107H-3Z" fill={shade(color, 0.3)} />
        <path d="M20 -96L22 -58Q12 -55 8 -55.500L11 -103Z" fill="#000" opacity=".13" />
        <g fill={second}>
          <circle cy="-88" r="1" />
          <circle cy="-77" r="1" />
          <circle cy="-66" r="1" />
        </g>
      </>
    ),
    long: false,
  },
  kurta: {
    below: ({ legs, color }) => (
      <>
        {trousers(legs)}
        <path d="M-16 -72H16C19 -55 20 -42 20 -30H8L4 -44L3 -30H-20C-20 -42 -19 -55 -16 -72Z" fill={color} />
        <path d="M-20 -34H3.300V-30H-20ZM8 -30L7 -34H20V-30Z" fill={shade(color, 0.4)} opacity=".8" />
      </>
    ),
    torso: ({ color }) => (
      <>
        <path d={`${TOP}L16 -68H-16Z`} fill={color} />
        <path d="M-5 -106Q0 -92 5 -106Z" fill={shade(color, 0.45)} />
        <path d="M0 -98V-80" stroke={shade(color, 0.4)} strokeWidth="1.200" />
        <path d="M20 -96L16 -68H9L11 -103Z" fill="#000" opacity=".13" />
      </>
    ),
    long: true,
  },
  sweater: {
    below: ({ legs, second }) => (
      <>
        {trousers(legs)}
        <path d="M-16 -70H16L18 -40Q0 -36 -18 -40Z" fill={second} />
      </>
    ),
    torso: ({ color, second }) => (
      <>
        <path d={`${TOP}L18 -66H-18Z`} fill={second} />
        <path
          d="M-15 -103C-13 -90 -14 -80 -18 -63Q0 -58 18 -63C14 -80 13 -90 15 -103L7 -105L0 -86L-7 -105Z"
          fill={color}
        />
        <path d="M-17.500 -66Q0 -61 17.500 -66L18 -62Q0 -57 -18 -62Z" fill={shade(color, -0.25)} />
        <path d="M-7 -105L0 -98L7 -105L4 -107H-4Z" fill={shade(second, 0.4)} />
      </>
    ),
    long: false,
  },
  hoodie: {
    below: ({ legs }) => trousers(legs),
    torso: ({ color, second }) => (
      <>
        <path d={`${TOP}L20 -60Q0 -55 -20 -60Z`} fill={second} />
        <path d="M-13 -106C-15 -96 -6 -94 0 -94S15 -96 13 -106C8 -101 -8 -101 -13 -106Z" fill={shade(second, -0.22)} />
        <path d="M-3 -95V-84M3 -95V-86" stroke={shade(color, 0.55)} strokeWidth="1.400" strokeLinecap="round" />
        <path d="M-11 -74H11L14 -61H-14Z" fill={shade(second, -0.16)} />
      </>
    ),
    long: false,
  },
  dress: {
    below: ({ color, legs }) => (
      <>
        <path d="M-9 -30H-3V-4H-9ZM3 -30H9V-4H3Z" fill={shade(legs, 0.1)} />
        <path d="M-14 -72H14C18 -54 23 -38 25 -24Q0 -17 -25 -24C-23 -38 -18 -54 -14 -72Z" fill={color} />
        <path
          d="M-5 -68Q-9 -44 -11 -23M6 -68Q10 -44 12 -23"
          stroke={shade(color, -0.24)}
          strokeWidth="1.400"
          fill="none"
        />
      </>
    ),
    torso: ({ color, second }) => (
      <>
        <path d={`${TOP}L14 -70H-14Z`} fill={color} />
        <path d="M-8 -106Q0 -95 8 -106Z" fill={shade(second, 0.1)} />
        <path d="M-14.500 -74H14.500L14 -69H-14Z" fill={shade(color, -0.3)} />
      </>
    ),
    long: true,
  },
  coat: {
    below: ({ color, legs }) => (
      <>
        {trousers(legs)}
        <path d="M-18 -72H18L22 -30H4L0 -68L-4 -30H-22Z" fill={color} />
      </>
    ),
    torso: ({ color, second }) => (
      <>
        <path d={`${TOP}L18 -68H-18Z`} fill={color} />
        <path d="M-8 -106L0 -78L8 -106Z" fill={second} />
        <path
          d="M-8 -106L-13 -94L-1 -76M8 -106L13 -94L1 -76"
          stroke={shade(color, -0.35)}
          strokeWidth="2.400"
          fill="none"
        />
      </>
    ),
    long: true,
  },
}

const GLASS = (x: number, y: number) => (
  <g key={`${x}/${y}`} transform={`translate(${x} ${y})`}>
    <path d="M-3 -8H3L2.200 0H-2.200Z" fill="#c9793a" />
    <path d="M-3 -8H3L2.800 -5.500H-2.800Z" fill="#f4e3c4" />
  </g>
)

/** Where the right hand is, and what it holds there. */
const CARRY: Record<
  Carry,
  { hand: [number, number]; elbow: [number, number]; thing: ReactNode; both?: [number, number] }
> = {
  ladle: {
    hand: [30, -80],
    elbow: [31, -90],
    thing: (
      <>
        {line('M28 -72L38 -112', '#cfd3dc', 2.4)}
        <path d="M33 -116a6.500 6.500 0 0 0 12.500 2.600z" fill="#e4e7ee" />
      </>
    ),
  },
  carrier: {
    hand: [30, -58],
    elbow: [29, -80],
    thing: (
      <>
        <path
          d="M30 -58V-50M18 -36C18 -52 42 -52 42 -36M15 -36H45M16 -30H44M15 -36V-26H45V-36M30 -50V-26"
          stroke="#c5cad6"
          strokeWidth="1.500"
          fill="none"
        />
        {[20, 30, 40].map((x) => GLASS(x, -27))}
      </>
    ),
  },
  scissors: {
    hand: [27, -68],
    elbow: [29, -84],
    thing: (
      <>
        <path d="M27 -66L37 -86M31 -64L31 -87" stroke="#dfe4ee" strokeWidth="2.200" strokeLinecap="round" />
        <circle cx="25" cy="-62" r="3.400" fill="none" stroke="#e0a23e" strokeWidth="2" />
        <circle cx="32" cy="-60" r="3.400" fill="none" stroke="#e0a23e" strokeWidth="2" />
      </>
    ),
  },
  newspaper: {
    hand: [25, -72],
    elbow: [28, -86],
    thing: (
      <g transform="rotate(12 26 -72)">
        <rect x="18" y="-92" width="13" height="34" rx="1.500" fill="#e8e0cd" />
        <path
          d="M20.500 -88H28.500M20.500 -84H28.500M20.500 -80H26M20.500 -70H28.500M20.500 -66H27"
          stroke="#5e5a60"
          strokeWidth="1.300"
        />
      </g>
    ),
  },
  laptop: {
    hand: [13, -72],
    elbow: [25, -80],
    both: [-13, -72],
    thing: (
      <>
        <rect x="-19" y="-91" width="38" height="24" rx="2.500" fill="#4c5367" />
        <rect x="-19" y="-91" width="38" height="24" rx="2.500" fill="none" stroke="#6f7892" />
        <path d="M9 -91L19 -82" stroke="#cbb98a" strokeWidth="4" />
        <circle cx="-2" cy="-79" r="2.600" fill="#8f98b4" />
      </>
    ),
  },
  book: {
    hand: [14, -74],
    elbow: [25, -84],
    both: [-14, -74],
    thing: (
      <>
        <path d="M-17 -90Q-8 -94 0 -89Q8 -94 17 -90V-70Q8 -74 0 -69Q-8 -74 -17 -70Z" fill="#8c3f35" />
        <path d="M-14 -88Q-7 -91 0 -87V-71Q-7 -75 -14 -72ZM14 -88Q7 -91 0 -87V-71Q7 -75 14 -72Z" fill="#efe5cf" />
      </>
    ),
  },
  bag: {
    hand: [27, -58],
    elbow: [28, -80],
    thing: (
      <>
        <path d="M21 -54C21 -62 33 -62 33 -54" stroke="#6b4a2f" strokeWidth="2.200" fill="none" />
        <rect x="14" y="-54" width="27" height="21" rx="3" fill="#8a5a35" />
        <path d="M14 -46H41" stroke="#5e3d24" strokeWidth="1.500" />
      </>
    ),
  },
  broom: {
    hand: [28, -80],
    elbow: [30, -90],
    thing: (
      <>
        {line('M28 -112V-22', '#b98d5c', 3)}
        <path d="M20 -24H36L40 -2H16Z" fill="#d9b768" />
        <path d="M23 -22L21 -3M28 -22V-3M33 -22L35 -3" stroke="#a5823c" />
      </>
    ),
  },
  cup: {
    hand: [23, -78],
    elbow: [28, -84],
    thing: (
      <>
        <path d="M18 -90H30L28.500 -76H19.500Z" fill="#e9e3d6" />
        <path d="M30 -87q6 1 4 5q-1 3 -5 3" stroke="#e9e3d6" strokeWidth="2" fill="none" />
      </>
    ),
  },
  phone: {
    hand: [22, -80],
    elbow: [28, -84],
    thing: (
      <>
        <rect x="17" y="-97" width="11" height="19" rx="2" fill="#1b2136" />
        <rect x="18.300" y="-95.500" width="8.400" height="15" rx="1" fill="#a9c8f2" />
      </>
    ),
  },
  basket: {
    hand: [27, -56],
    elbow: [28, -78],
    thing: (
      <>
        <path d="M15 -44C15 -62 41 -62 41 -44" stroke="#a57a42" strokeWidth="2.200" fill="none" />
        <g fill="#d97b4a">
          <circle cx="21" cy="-46" r="4.500" />
          <circle cx="29" cy="-48" r="5" fill="#d9b13f" />
          <circle cx="36" cy="-46" r="4.500" fill="#7fa858" />
        </g>
        <path d="M13 -45H43L39 -29H17Z" fill="#b98a4e" />
        <path d="M15 -39H41M16 -34H40" stroke="#8a6330" />
      </>
    ),
  },
  spanner: {
    hand: [27, -68],
    elbow: [29, -84],
    thing: (
      <>
        <path d="M27 -62L33 -88" stroke="#aeb6c6" strokeWidth="4" strokeLinecap="round" />
        <path
          d="M29.500 -96L31 -89H36L38.500 -95"
          stroke="#aeb6c6"
          strokeWidth="3.500"
          fill="none"
          strokeLinecap="round"
        />
      </>
    ),
  },
  brush: {
    hand: [27, -72],
    elbow: [29, -86],
    thing: (
      <>
        {line('M26 -66L33 -92', '#c59a5f', 2.6)}
        <path d="M31.500 -92L36 -91L36.500 -102Q33 -99 31.500 -92Z" fill="#6cc2b3" />
      </>
    ),
  },
  lantern: {
    hand: [29, -66],
    elbow: [29, -84],
    thing: (
      <>
        <circle cx="29" cy="-49" r="17" fill="#ffc46b" opacity=".2" />
        <path d="M23 -56C23 -65 35 -65 35 -56" stroke="#70747f" strokeWidth="1.800" fill="none" />
        <rect x="22" y="-57" width="14" height="19" rx="3" fill="#ffd489" />
        <path d="M21 -57H37M21 -38H37" stroke="#4d5160" strokeWidth="3" strokeLinecap="round" />
      </>
    ),
  },
  flowers: {
    hand: [24, -74],
    elbow: [28, -86],
    thing: (
      <>
        <path d="M24 -72L20 -92M24 -72L26 -95M24 -72L32 -90" stroke="#5e8a55" strokeWidth="1.800" />
        <circle cx="20" cy="-94" r="4.500" fill="#e58bb0" />
        <circle cx="27" cy="-98" r="4.500" fill="#f0c35a" />
        <circle cx="33" cy="-92" r="4.500" fill="#b6a2ee" />
      </>
    ),
  },
}

function Arm({
  from,
  elbow,
  hand,
  look,
  bare,
}: {
  from: number
  elbow: [number, number]
  hand: [number, number]
  look: Look
  bare: boolean
}) {
  const sleeve = look.body === 'sweater' ? look.second : look.body === 'saree' ? shade(look.color, -0.42) : look.color
  const fore = line(`M${elbow[0]} ${elbow[1]}L${hand[0]} ${hand[1]}`, bare ? look.skin : sleeve, bare ? 6.6 : 8.6)
  return (
    <>
      {fore}
      {line(`M${from} -98L${elbow[0]} ${elbow[1]}`, shade(sleeve, -0.08), 9.6)}
      <circle cx={hand[0]} cy={hand[1]} r="4.300" fill={look.skin} />
    </>
  )
}

const legsSitting = (look: Look, long: boolean) => {
  if (long && look.body !== 'kurta' && look.body !== 'coat') {
    return (
      <>
        <path d="M-20 -50C-26 -40 -23 -20 -22 -6Q0 0 22 -6C23 -20 26 -40 20 -50Q0 -58 -20 -50Z" fill={look.color} />
        <path
          d="M-8 -40Q-11 -20 -9 -4M8 -40Q11 -20 9 -4"
          stroke={shade(look.color, -0.25)}
          strokeWidth="1.500"
          fill="none"
        />
        <path d="M-22.300 -10Q0 -4 22.300 -10L22 -6Q0 0 -22 -6Z" fill={shade(look.color, 0.42)} />
      </>
    )
  }
  return (
    <>
      {line('M-9 -44L-12 -8', look.legs, 12)}
      {line('M9 -44L12 -8', shade(look.legs, -0.12), 12)}
      <path d="M-19 -52H19V-40Q0 -34 -19 -40Z" fill={long ? look.color : look.legs} />
    </>
  )
}
const feet = (look: Look, sit: boolean) => {
  const x = sit ? 13 : 8.5
  const color = look.body === 'saree' || look.body === 'shirt' ? look.skin : '#2a2024'
  return (
    <>
      <ellipse cx={-x} cy="-3" rx="7" ry="3.600" fill={color} />
      <ellipse cx={x} cy="-3" rx="7" ry="3.600" fill={color} />
      <path d={`M${-x - 7} -.6h14M${x - 7} -.6h14`} stroke="#15101c" strokeWidth="1.600" strokeLinecap="round" />
    </>
  )
}

export interface FigureProps {
  look: Look
  mood?: Mood
  pose?: Pose
  asleep?: boolean
  empty?: boolean
  reads?: boolean
}

/** `empty`: nothing in the hands. `reads`: the newspaper is open in front of the chest. */
export const Figure = memo(function Figure({
  look,
  mood = 'fine',
  pose = 'stand',
  asleep = false,
  empty = false,
  reads = false,
}: FigureProps) {
  const clothes = CLOTHES[look.body]
  const sit = pose === 'sit'
  const open = reads && look.carries === 'newspaper'
  const carry = CARRY[look.carries]
  const bare = look.body !== 'hoodie' && look.body !== 'coat' && look.body !== 'sweater' && look.body !== 'kurta'
  const left: [[number, number], [number, number]] = open
    ? [
        [-29, -82],
        [-20, -78],
      ]
    : carry.both && !empty
      ? [[-carry.elbow[0], carry.elbow[1]], carry.both]
      : look.body === 'saree'
        ? [
            [-34, -84],
            [-19, -68],
          ]
        : [
            [-26, -82],
            [-24, -64],
          ]
  const right: [[number, number], [number, number]] = open
    ? [
        [29, -82],
        [20, -78],
      ]
    : empty
      ? [
          [26, -82],
          [24, -64],
        ]
      : [carry.elbow, carry.hand]
  const behind = !empty && !carry.both
  return (
    <g transform={`scale(${look.wide} ${look.tall})`}>
      {feet(look, sit)}
      {sit ? legsSitting(look, clothes.long) : clothes.below(look)}
      <g transform={sit ? 'translate(0 22)' : undefined}>
        <Arm from={-17} elbow={left[0]} hand={left[1]} look={look} bare={bare} />
        {behind && !open && carry.thing}
        <Arm from={17} elbow={right[0]} hand={right[1]} look={look} bare={bare} />
        <path d="M-5.500 -116H5.500V-102Q0 -97 -5.500 -102Z" fill={shade(look.skin, -0.18)} />
        {clothes.torso(look)}
        {look.extras.includes('tape') && (
          <path
            d="M-8 -106C-12 -92 -10 -84 -11 -74M8 -106C12 -92 10 -88 11 -80"
            stroke="#f0d264"
            strokeWidth="3"
            fill="none"
            strokeLinecap="round"
          />
        )}
        {look.extras.includes('headphones') && (
          <path
            d="M-11 -103C-9 -92 9 -92 11 -103"
            stroke="#23263a"
            strokeWidth="4.500"
            fill="none"
            strokeLinecap="round"
          />
        )}
        {!empty && carry.both && (
          <>
            {carry.thing}
            <circle cx={-13} cy={-69} r="4" fill={look.skin} />
            <circle cx={13} cy={-69} r="4" fill={look.skin} />
          </>
        )}
        {open && (
          <>
            <path d="M-24 -98L0 -94L24 -98V-68L0 -64L-24 -68Z" fill="#e8e0cd" />
            <path d="M0 -94V-64" stroke="#b9b09b" />
            <path
              d="M-20 -92L-4 -89.500M-20 -87L-4 -84.500M-20 -82L-4 -79.500M-20 -77L-9 -75.300M4 -89.500L20 -92
                  M4 -84.500L20 -87M4 -76L20 -78.500M4 -71L14 -72.500"
              stroke="#6b665f"
              strokeWidth="1.300"
            />
            <circle cx="-22" cy="-80" r="4" fill={look.skin} />
            <circle cx="22" cy="-80" r="4" fill={look.skin} />
          </>
        )}
        <g transform={asleep ? 'translate(1 -121) rotate(9)' : 'translate(0 -125)'}>
          <Head look={look} mood={mood} asleep={asleep} />
        </g>
      </g>
    </g>
  )
})
