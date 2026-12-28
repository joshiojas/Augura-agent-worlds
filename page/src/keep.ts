type Named = { id: unknown }

const isNamed = (value: unknown): value is Named => typeof value === 'object' && value !== null && 'id' in value

/**
 * The new value, but with every part that didn't change taken from the old one, so React draws only what is really new.
 * Things with an id are found by it: a story that grows at the end and loses its first lines keeps all others.
 */
export function keep<T>(old: T, now: T): T {
  if (Object.is(old, now)) return old
  if (typeof old !== 'object' || typeof now !== 'object' || old === null || now === null) return now
  if (Array.isArray(old) && Array.isArray(now)) return keepList(old, now) as T
  if (Array.isArray(old) || Array.isArray(now)) return now
  const before = old as Record<string, unknown>
  const after = now as Record<string, unknown>
  const names = Object.keys(after)
  let same = names.length === Object.keys(before).length
  const made: Record<string, unknown> = {}
  for (const name of names) {
    const known = Object.hasOwn(before, name)
    made[name] = known ? keep(before[name], after[name]) : after[name]
    if (!known || !Object.is(made[name], before[name])) same = false
  }
  return same ? old : (made as T)
}

function keepList(old: unknown[], now: unknown[]): unknown[] {
  const byId = now.every(isNamed) ? new Map(old.filter(isNamed).map((one) => [one.id, one as unknown])) : null
  const parts = now.map((value, i) => {
    const before = byId ? byId.get((value as Named).id) : old[i]
    return before === undefined ? value : keep(before, value)
  })
  return parts.length === old.length && parts.every((value, i) => Object.is(value, old[i])) ? old : parts
}
