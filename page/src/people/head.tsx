// A head, drawn around 0/0 between the eyes and the nose, about 32 wide and 40 high.
import type { ReactNode } from 'react'
import { shade, type Extra, type Hair, type Look, type Mood } from './looks.ts'

const FACE = 'M-14.5 -4C-15 -18 15 -18 14.5 -4C14.5 9 8.5 19 0 19S-14.5 9 -14.5 -4Z'

/** What lies behind the head, and what lies on it. */
const HAIR: Record<Hair, (color: string, dark: string) => { behind?: ReactNode; on?: ReactNode }> = {
  bun: (c, d) => ({
    behind: (
      <>
        <circle cx="6" cy="-20" r="8.5" fill={d} />
        <path d="M1 -22c3 -4 8 -4 11 0" stroke={c} fill="none" />
      </>
    ),
    on: (
      <>
        <path
          d="M-16 1C-20 -21 -7 -20.500 0 -19.500C8 -20.500 20 -21 16 1C14.500 -7 9 -12 0 -13.500
              C-9 -12 -14.500 -7 -16 1Z"
          fill={c}
        />
        <path d="M0 -19.500V-13.500" stroke={d} strokeWidth=".8" />
      </>
    ),
  }),
  spikes: (c) => ({
    on: (
      <path
        d="M-15.500 0C-19 -12 -16 -18 -13 -20L-12 -24L-7 -21L-4 -27L0 -21.500L5 -26.500L7 -21L13 -23L12.500 -18
          C17 -13 17 -7 15.500 0
      C14 -5 13 -8 11 -10C7 -8 2 -11 -2 -9.500C-6 -8.500 -9 -11 -11.500 -9C-13.500 -7 -14.500 -4 -15.500 0Z"
        fill={c}
      />
    ),
  }),
  bob: (c, d) => ({
    behind: (
      <path d="M-18.500 15C-22 -26 22 -26 18.500 15C15 18 11 17 10 14L-10 14C-11 17 -15 18 -18.500 15Z" fill={d} />
    ),
    on: (
      <path
        d="M-18 14C-23 -25 23 -25 18 14C16 15 14 14 13.500 12C16 0 13 -7 5 -13C0 -7 -8 -6 -13 -5
          C-14.500 0 -14.500 6 -13.500 12
      C-14 14 -16 15 -18 14Z"
        fill={c}
      />
    ),
  }),
  sides: (c, d) => ({
    on: (
      <>
        <path
          d="M-14.500 5C-18.500 3 -18 -9 -13.500 -12.500C-13.500 -7 -13.500 -1 -14.500 5ZM14.500 5
              C18.500 3 18 -9 13.500 -12.500C13.500 -7 13.500 -1 14.500 5Z"
          fill={c}
        />
        <path
          d="M-13.500 -11C-10 -17.500 -2 -19 5 -17.500C9 -16.500 12 -14 13.500 -11.500C8 -15 2 -15.500 -3 -15
              C-7 -14.500 -11 -13.500 -13.500 -11Z"
          fill={c}
        />
        <path d="M-9 -14.500C-4 -16.500 3 -17 9 -15" stroke={d} strokeWidth=".7" fill="none" />
      </>
    ),
  }),
  messy: (c, d) => ({
    behind: (
      <>
        <path d="M-4 -23c-3 -8 8 -12 12 -7c7 -1 8 8 2 10c-4 4 -13 3 -14 -3z" fill={d} />
        <path d="M-3 -30l-4 -3M10 -30l4 -4M13 -24l5 0" stroke={d} strokeWidth="1.500" strokeLinecap="round" />
      </>
    ),
    on: (
      <path
        d="M-15.500 6C-20 -21 -6 -21 1 -20C10 -21 19 -18 15.500 6C14.500 -1 13.500 -7 9 -11C6 -9 2 -9.500 0 -12
          C-4 -7 -10 -8 -12.500 -4
      C-13.500 -1 -14.500 3 -15.500 6Z"
        fill={c}
      />
    ),
  }),
  short: (c) => ({
    on: (
      <path
        d="M-15.500 -1C-19 -20 -5 -22 1 -21C12 -22 18 -14 15.500 -1C14 -7 12 -10 8 -12C1 -10 -7 -10 -12 -11
            C-14 -8 -14.500 -4 -15.500 -1Z"
        fill={c}
      />
    ),
  }),
  braid: (c, d) => ({
    behind: <path d="M9 4C17 10 18 20 14 27C18 32 16 40 13 46C10 41 9 36 11 31C7 24 8 15 6 8Z" fill={d} />,
    on: <path d="M-16 3C-19 -21 -6 -21 0 -20C7 -21 19 -20 16 4C15 -5 10 -11 -3 -14C-9 -11 -14 -7 -16 3Z" fill={c} />,
  }),
  long: (c, d) => ({
    behind: <path d="M-18 30C-24 -27 24 -27 18 30C12 34 6 32 5 28H-5C-6 32 -12 34 -18 30Z" fill={d} />,
    on: <path d="M-17 12C-21 -23 -4 -21 0 -20C5 -21 21 -23 17 12C15 -2 12 -10 1 -14C-11 -10 -15 -2 -17 12Z" fill={c} />,
  }),
  curls: (c, d) => ({
    behind: (
      <path
        d="M-16 8a7 7 0 0 1 -4 -12a7 7 0 0 1 4 -12a8 8 0 0 1 10 -8a8 8 0 0 1 13 0a8 8 0 0 1 10 9a7 7 0 0 1 3 12
            a7 7 0 0 1 -4 11z"
        fill={d}
      />
    ),
    on: (
      <path
        d="M-15.500 -2a6 6 0 0 1 1 -11a7 7 0 0 1 9 -7a7 7 0 0 1 11 0a7 7 0 0 1 9 7a6 6 0 0 1 1 11
            c-2 -5 -4 -7 -8 -7c-3 2 -6 0 -8 -1c-4 3 -8 1 -10 2c-3 1 -4 3 -5 6z"
        fill={c}
      />
    ),
  }),
  cap: (c, d) => ({
    on: (
      <>
        <path
          d="M-15.500 1C-17 -4 -16 -8 -15 -10H15C16 -8 17 -4 15.500 1C14.500 -3 14 -5 13.500 -7H-13.500
              C-14 -5 -14.500 -3 -15.500 1Z"
          fill={d}
        />
        <path d="M-16 -8.500C-17 -24 17 -24 16 -8.500C8 -11 -8 -11 -16 -8.500Z" fill={shade(c, 0.24)} />
        <path d="M2 -10C10 -11 19 -9 22 -5.500C16 -7 8 -7.500 2 -7Z" fill={d} />
      </>
    ),
  }),
  scarf: (c, d) => ({
    behind: <path d="M-18 22C-25 -26 25 -26 18 22C10 32 -10 32 -18 22Z" fill={shade(d, 0.2)} />,
    on: (
      <path
        d="M-18 20C-24 -25 24 -25 18 20C14 25 8 26 4 24C12 18 16 6 12 -5C8 -13 -8 -13 -12 -5C-16 6 -12 18 -4 24
            C-8 26 -14 25 -18 20Z"
        fill={shade(c, 0.32)}
      />
    ),
  }),
  bald: () => ({}),
}

const EYES: Record<Mood, [string, string]> = {
  // the left brow and the mouth
  fine: ['M-9 -6.500Q-6 -8 -3 -7', 'M-4 10.500Q0 12.500 4.500 10'],
  happy: ['M-9 -7.500Q-6 -9.500 -3 -8', 'M-5 9.500Q0 15 5 9.500Q0 11 -5 9.500Z'],
  cross: ['M-9.500 -7.500Q-6 -7.500 -2.500 -5', 'M-4 12Q0 9.500 4 12'],
  worried: ['M-9.500 -5.500Q-6 -8 -3 -8.500', 'M-3.500 12Q-1.500 10.500 0 11.500T3.500 11'],
  tired: ['M-9 -6Q-6 -7 -3 -6.500', 'M-3 11.500H3'],
  sad: ['M-9.500 -5.500Q-6 -7.500 -3 -8.500', 'M-4 12.500Q0 10 4 12.500'],
}
const flip = (path: ReactNode) => <g transform="scale(-1 1)">{path}</g>

function Eyes({ mood, asleep, dark }: { mood: Mood; asleep: boolean; dark: string }) {
  const [brow, mouth] = EYES[mood]
  const eye = asleep ? (
    <path d="M-8.500 -1Q-6 1 -3.500 -1" stroke="#1b1420" strokeWidth="1.300" fill="none" strokeLinecap="round" />
  ) : (
    <>
      <ellipse cx="-6" cy="-1" rx="1.700" ry={mood === 'tired' ? 1.3 : 2.1} fill="#1b1420" />
      {mood === 'tired' && <path d="M-8.500 -2.300H-3.500" stroke={dark} strokeWidth="1.200" />}
      <circle cx="-5.400" cy="-1.700" r=".55" fill="#fff" opacity=".85" />
    </>
  )
  const line = <path d={brow} stroke={dark} strokeWidth="1.500" fill="none" strokeLinecap="round" />
  return (
    <>
      <g className={asleep ? undefined : 'blink'}>
        {eye}
        {flip(eye)}
      </g>
      {!asleep && line}
      {!asleep && flip(line)}
      <path
        d="M.500 1.500q1.800 3.500 -.300 4.500h-1.500"
        stroke={dark}
        strokeWidth=".9"
        fill="none"
        opacity=".75"
        strokeLinecap="round"
      />
      <path
        d={asleep ? 'M-2.500 11.500Q0 12.500 2.500 11.500' : mouth}
        stroke="#5a2622"
        strokeWidth="1.300"
        fill={mood === 'happy' && !asleep ? '#7a2f2a' : 'none'}
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </>
  )
}

const EXTRAS: Partial<Record<Extra, (look: Look) => ReactNode>> = {
  moustache: ({ hairColor }) => (
    <path
      d="M0 7C-3 5.500 -8 7 -9.500 10C-6 10.500 -2 10 0 8.500C2 10 6 10.500 9.500 10C8 7 3 5.500 0 7Z"
      fill={hairColor}
    />
  ),
  beard: ({ hairColor }) => (
    <path
      d="M-14 1C-14 14 -8 22 0 22S14 14 14 1C12 7 8 6.500 5 7Q0 5.500 -5 7C-8 6.500 -12 7 -14 1ZM-4 10.500
          Q0 13 4 10.500Q0 9.500 -4 10.500Z"
      fill={hairColor}
      fillRule="evenodd"
    />
  ),
  bindi: () => <circle cy="-7" r="1.300" fill="#7c1f2a" />,
  earrings: () => (
    <g fill="#f0c35a">
      <circle cx="-14.500" cy="6" r="1.600" />
      <circle cx="14.500" cy="6" r="1.600" />
    </g>
  ),
  specs: () => (
    <g stroke="#2a2430" strokeWidth=".9" fill="#dfe8ff" fillOpacity=".12">
      <rect x="-10.500" y="-1" width="8.500" height="5.500" rx="2" />
      <rect x="2" y="-1" width="8.500" height="5.500" rx="2" />
      <path d="M-2 .5h4M-10.500 0L-14 -2M10.500 0L14 -2" fill="none" />
    </g>
  ),
  'round-specs': () => (
    <g stroke="#1c1826" strokeWidth="1.300" fill="#dfe8ff" fillOpacity=".16">
      <circle cx="-6" cy="-1" r="5" />
      <circle cx="6" cy="-1" r="5" />
      <path d="M-1 -1.500q1 -.8 2 0M-11 -1.500L-14.500 -2.500M11 -1.500L14.500 -2.500" fill="none" />
    </g>
  ),
  pencil: () => <path d="M-3 -24L16 -17" stroke="#e9c452" strokeWidth="2" strokeLinecap="round" />,
}

export function Head({ look, mood = 'fine', asleep = false }: { look: Look; mood?: Mood; asleep?: boolean }) {
  const dark = shade(look.hairColor, look.hair === 'sides' || look.hairColor === '#c9c5c4' ? -0.25 : -0.35)
  const hair = HAIR[look.hair](look.hairColor, dark)
  const big = look.extras.includes('big-ears')
  const ear = (
    <ellipse cx={big ? -16 : -14.8} cy="1" rx={big ? 5.4 : 3} ry={big ? 7 : 4.4} fill={shade(look.skin, -0.12)} />
  )
  return (
    <g>
      {hair.behind}
      {ear}
      {flip(ear)}
      <path d={FACE} fill={look.skin} />
      <path
        d="M0 19C8.500 19 14.500 9 14.500 -4C14.500 -9 13.500 -12 11 -14C12 0 9 12 -2 18.900Z"
        fill="#1c0f1c"
        opacity=".12"
      />
      <Eyes mood={mood} asleep={asleep} dark={look.hair === 'sides' ? '#a39c95' : shade(look.skin, -0.6)} />
      {hair.on}
      {look.extras.map((extra) => (
        <g key={extra}>{EXTRAS[extra]?.(look)}</g>
      ))}
    </g>
  )
}
