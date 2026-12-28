// The world's clock. The engine says how far it is ahead of ours, so the page can go on counting by itself.
import { useEffect, useState } from 'react'
import type { Picture } from './types.ts'

const DAY = 24 * 60

const formats = new Map<string, Intl.DateTimeFormat | null>()

function format(zone: string): Intl.DateTimeFormat | null {
  if (!formats.has(zone)) {
    let made: Intl.DateTimeFormat | null = null
    try {
      made = new Intl.DateTimeFormat('en-GB', {
        timeZone: zone,
        hourCycle: 'h23',
        hour: '2-digit',
        minute: '2-digit',
        year: 'numeric',
        month: '2-digit',
        day: '2-digit',
      })
    } catch {
      /* a zone this browser doesn't know: the caller falls back to the engine's words */
    }
    formats.set(zone, made)
  }
  return formats.get(zone) ?? null
}

/** Minutes since midnight of "18:04", or null. */
export function minutesOf(clock: string): number | null {
  const found = /^(\d{1,2}):(\d{2})/.exec(clock)
  if (!found) return null
  const minutes = Number(found[1]) * 60 + Number(found[2])
  return minutes < DAY ? minutes : null
}

export const clockOf = (minutes: number): string => {
  const m = ((Math.floor(minutes) % DAY) + DAY) % DAY
  return `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`
}

/** The world's minute of the day right now. `heard` is when this picture arrived. */
export function minuteNow(picture: Picture, heard: number, now: number): number {
  const said = minutesOf(picture.clock)
  if (picture.paused && said != null) return said
  const parts = format(picture.zone)?.formatToParts(now + picture.clock_ahead)
  const of = (type: string) => Number(parts?.find((part) => part.type === type)?.value)
  const counted = parts ? of('hour') * 60 + of('minute') : null
  if (said == null) return counted ?? 0
  const expected = (said + Math.max(0, now - heard) / 60_000) % DAY
  // The computer's clock and the container's can drift apart after a sleep. The engine is right then.
  if (counted == null || gap(counted, expected) > 1.5) return expected
  return counted
}

const gap = (a: number, b: number): number => Math.min(Math.abs(a - b), DAY - Math.abs(a - b))

/** Which day of the world an event belongs to. */
export function dayOf(at: number, picture: Picture, now: number): number {
  const day = (time: number): number => {
    const parts = format(picture.zone)?.formatToParts(time + picture.clock_ahead)
    if (!parts) return Math.floor((time + picture.clock_ahead) / 86_400_000)
    const of = (type: string) => Number(parts.find((part) => part.type === type)?.value)
    return Math.round(Date.UTC(of('year'), of('month') - 1, of('day')) / 86_400_000)
  }
  return Math.max(1, picture.day - (day(now) - day(at)))
}

export function partOfDay(minutes: number): string {
  const hour = minutes / 60
  if (hour < 4.5) return 'deep night'
  if (hour < 6.5) return 'before sunrise'
  if (hour < 11) return 'morning'
  if (hour < 14) return 'midday'
  if (hour < 17) return 'afternoon'
  if (hour < 19) return 'dusk'
  if (hour < 22) return 'evening'
  return 'night'
}

/** The minute of the day, drawn again whenever it changes. */
export function useMinute(picture: Picture, heard: number): number {
  const read = () => Math.floor(minuteNow(picture, heard, Date.now()))
  const [minute, set] = useState(read)
  useEffect(() => {
    set(read())
    const timer = setInterval(() => set(read()), 1000)
    return () => clearInterval(timer)
  }, [picture.clock, picture.clock_ahead, picture.zone, picture.paused, heard])
  return minute
}

/** "just now", "4 minutes ago". Real time, not the world's. */
export function ago(at: number | null, now: number): string {
  if (!at) return ''
  const minutes = Math.floor((now - at) / 60_000)
  if (minutes < 1) return 'just now'
  if (minutes < 60) return minutes === 1 ? 'a minute ago' : `${minutes} minutes ago`
  const hours = Math.floor(minutes / 60)
  if (hours < 24) return hours === 1 ? 'an hour ago' : `${hours} hours ago`
  const days = Math.floor(hours / 24)
  return days === 1 ? 'yesterday' : `${days} days ago`
}
