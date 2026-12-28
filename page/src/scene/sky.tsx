import { memo } from 'react'
import { hash } from '../people/looks.ts'
import type { Light } from './light.ts'

const STARS = Array.from({ length: 70 }, (_, i) => ({
  x: (hash(`x${i}`) % 2400) - 600,
  y: (hash(`y${i}`) % 900) - 520,
  r: 0.7 + (hash(`r${i}`) % 10) / 9,
  slow: hash(`s${i}`) % 3,
}))
const FAR =
  'M-1400 640V390h170v-70h90v60h160v-90h120v100h140v-60h90v-50h70v140h90v-90h80v-60h20v-20h14v20h26v120h90' +
  'v-60h60v-90h70v60h54v-90h40' +
  'v-34h12v34h40v150h70v-130h64v60h60v-110h52v-26h14v26h34v170h60v-70h56v-80h70v120h60v-150h18v-30h12v30h40' +
  'v90h60v80h90v-120h90v60h120v-90h140v300z'
const FAR_LIGHTS = Array.from({ length: 46 }, (_, i) => ({
  x: (hash(`w${i}`) % 2200) - 560,
  y: 300 + (hash(`v${i}`) % 260),
}))

/** Where the sun or the moon stands. Both cross from left to right, the moon at night. */
function heavens(minute: number): { sun: boolean; x: number; y: number } {
  const hour = minute / 60
  const sun = hour >= 6 && hour < 18.6
  const way = sun ? (hour - 6) / 12.6 : ((hour < 6 ? hour + 24 : hour) - 18.6) / 11.4
  return { sun, x: 160 + way * 900, y: 520 - Math.sin(way * Math.PI) * 420 }
}

export const Sky = memo(function Sky({ light, minute }: { light: Light; minute: number }) {
  const { sun, x, y } = heavens(minute)
  return (
    <g>
      <defs>
        <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor={light.top} />
          <stop offset=".55" stopColor={light.middle} />
          <stop offset="1" stopColor={light.low} />
        </linearGradient>
        <radialGradient id="halo">
          <stop offset="0" stopColor={sun ? '#ffd9a0' : '#dfe6ff'} stopOpacity=".5" />
          <stop offset="1" stopColor={sun ? '#ffb070' : '#aab8ff'} stopOpacity="0" />
        </radialGradient>
      </defs>
      <rect x="-1400" y="-900" width="4000" height="600" fill={light.top} />
      <rect x="-1400" y="-301" width="4000" height="951" fill="url(#sky)" />
      <g fill="#fff6e0" opacity={light.stars * 0.85}>
        {STARS.map((star, i) => (
          <circle key={i} cx={star.x} cy={star.y} r={star.r} className={`star star-${star.slow}`} />
        ))}
      </g>
      <circle cx={x} cy={y} r="120" fill="url(#halo)" />
      {sun ? (
        <circle cx={x} cy={y} r="26" fill="#ffdcaa" />
      ) : (
        <path d={`M${x + 7} ${y - 24}a24 24 0 1 0 14 34a20 20 0 0 1 -14 -34z`} fill="#f3ecd9" />
      )}
      <g className="clouds" fill={light.low} opacity=".3">
        <path d="M90 88C220 70 330 84 470 74C560 70 620 80 700 78C600 96 470 90 360 97C260 102 160 96 90 88Z" />
        <path
          d="M640 196C760 176 850 190 980 180C1060 176 1130 186 1230 184C1120 204 1000 198 900 206
              C800 212 700 206 640 196Z"
          opacity=".8"
        />
        <path
          d="M-160 210C-60 196 60 208 180 200C120 220 -40 222 -160 210ZM330 -96C470 -118 600 -100 760 -112
          C880 -118 960 -106 1060 -108
        C920 -86 780 -92 640 -84C520 -78 410 -84 330 -96Z"
          opacity=".7"
        />
      </g>
      <path d={FAR} fill={light.middle} />
      <path d={FAR} fill="#0b1030" opacity={0.25 + light.dark * 0.7} />
      <g fill="#ffcf87" opacity={light.lamps * 0.75}>
        {FAR_LIGHTS.map((one, i) => (
          <rect key={i} x={one.x} y={one.y} width="5" height="7" />
        ))}
      </g>
    </g>
  )
})
