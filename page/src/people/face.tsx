import { memo } from 'react'
import type { Person } from '../types.ts'
import { Figure } from './figure.tsx'
import { lookOf, moodOf } from './looks.ts'

type Who = Pick<Person, 'id' | 'role' | 'color'> & Partial<Pick<Person, 'age' | 'feeling' | 'state'>>

/** Head and shoulders in a small round window. The name always stands next to it, so a screen reader passes over it. */
export const Face = memo(function Face({
  who,
  world,
  size = 'm',
}: {
  who: Who
  world?: string | undefined
  size?: 's' | 'm' | 'l' | 'xl'
}) {
  const look = lookOf(who, world)
  return (
    <svg
      className={`face face-${size} ${who.state === 'gone' ? 'face-gone' : ''}`}
      viewBox="-25 -154 50 50"
      aria-hidden="true"
      focusable="false">
      <rect x="-25" y="-154" width="50" height="50" className="face-sky" />
      <circle cx="0" cy="-112" r="30" fill={look.color} opacity=".32" />
      <Figure look={look} mood={moodOf(who.feeling ?? '')} asleep={who.state === 'asleep'} empty />
    </svg>
  )
})
