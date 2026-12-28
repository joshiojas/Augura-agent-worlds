// The light of an hour: the colours of the sky, how dark the houses are, how strong the lamps burn.

export interface Light {
  top: string
  middle: string
  low: string // the sky from above to the roofs
  dark: number // 0 at noon, about 0.6 in the deepest night
  lamps: number // 0 to 1
  stars: number // 0 to 1
}

type Moment = [hour: number, top: string, middle: string, low: string, dark: number, lamps: number, stars: number]

const DAY: Moment[] = [
  [0, '#060a18', '#0b1330', '#17234c', 0.62, 1, 1],
  [4.5, '#081024', '#121c42', '#2c2f5c', 0.58, 1, 0.8],
  [5.7, '#16244d', '#4a4678', '#b0718a', 0.44, 0.8, 0.25],
  [6.8, '#2c4a78', '#7b7fa6', '#e2a88c', 0.26, 0.2, 0],
  [9, '#33597f', '#5f8aa5', '#a9bdb6', 0.1, 0, 0],
  [13, '#2e5a80', '#5a8aa3', '#a7bcb0', 0.04, 0, 0],
  [16, '#34557f', '#7787a0', '#d3ae8e', 0.1, 0.1, 0],
  [17.7, '#332c5f', '#8a5080', '#f3a271', 0.27, 0.75, 0],
  [18.5, '#1f2050', '#5d3e77', '#d0706c', 0.38, 1, 0.2],
  [19.5, '#111840', '#2c2c60', '#6d4672', 0.5, 1, 0.6],
  [21, '#0a1130', '#161f49', '#2f3264', 0.58, 1, 0.9],
  [24, '#060a18', '#0b1330', '#17234c', 0.62, 1, 1],
]

const between = (from: number, to: number, part: number): number => from + (to - from) * part

function mix(from: string, to: string, part: number): string {
  const at = (color: string, i: number) => parseInt(color.slice(i, i + 2), 16)
  return `#${[1, 3, 5]
    .map((i) =>
      Math.round(between(at(from, i), at(to, i), part))
        .toString(16)
        .padStart(2, '0'),
    )
    .join('')}`
}

export function lightAt(minute: number): Light {
  const hour = (((minute / 60) % 24) + 24) % 24
  const next = DAY.findIndex(([at]) => at > hour)
  const [a, b] = [DAY[next - 1] as Moment, DAY[next] as Moment]
  const part = (hour - a[0]) / (b[0] - a[0])
  return {
    top: mix(a[1], b[1], part),
    middle: mix(a[2], b[2], part),
    low: mix(a[3], b[3], part),
    dark: between(a[4], b[4], part),
    lamps: between(a[5], b[5], part),
    stars: between(a[6], b[6], part),
  }
}
