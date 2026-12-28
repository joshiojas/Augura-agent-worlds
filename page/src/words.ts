// Turning numbers and lists into the words a person reads.

export type Money = { sign: string; one: string; many: string }

const PLAIN: Money = { sign: '', one: 'coin', many: 'coins' }

/** ₹1,240. A world without a sign gets "1,240 coins". */
export function money(amount: number, of: Money | null | undefined): string {
  const { sign, one, many } = of ?? PLAIN
  const size = Math.abs(Math.round(amount)).toLocaleString(sign === '₹' ? 'en-IN' : 'en-US')
  const minus = amount < 0 ? '−' : ''
  return sign ? `${minus}${sign}${size}` : `${minus}${size} ${Math.abs(amount) === 1 ? one : many}`
}

export const count = (n: number): string => Math.round(n).toLocaleString('en-US')

/** 48200 as "48,000", 1240000 as "1.2 million": tokens are only interesting roughly. */
export function roughly(n: number): string {
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(n >= 10_000_000 ? 0 : 1).replace(/\.0$/, '')} million`
  if (n >= 10_000) return count(Math.round(n / 1000) * 1000)
  if (n >= 1000) return count(Math.round(n / 100) * 100)
  return count(n)
}

export const plural = (n: number, one: string, many = `${one}s`): string =>
  `${count(n)} ${Math.round(n) === 1 ? one : many}`

/** "Sharda, Raju and Meera" */
export function listed(names: readonly string[]): string {
  if (names.length < 2) return names[0] ?? ''
  return `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}`
}

export function seconds(n: number | null | undefined): string {
  if (n == null || !Number.isFinite(n)) return ''
  if (n < 1) return 'less than a second'
  if (n < 10) return `about ${n.toFixed(1).replace(/\.0$/, '')} seconds`
  if (n < 90) return `about ${Math.round(n)} seconds`
  return `about ${Math.round(n / 60)} minutes`
}

export function size(bytes: number): string {
  if (bytes < 1000) return `${bytes} bytes`
  if (bytes < 1_000_000) return `${Math.round(bytes / 1000)} KB`
  return `${(bytes / 1_000_000).toFixed(1)} MB`
}

const letters = /[\p{L}\p{N}]/u

/** Does a text speak about this person? The whole name or its first word, never a part of another word. */
export function mentions(text: string, name: string): boolean {
  const low = text.toLocaleLowerCase()
  for (const part of new Set([name, name.split(/\s+/)[0] ?? name])) {
    const word = part.toLocaleLowerCase()
    if (word.length < 2) continue
    for (let at = low.indexOf(word); at >= 0; at = low.indexOf(word, at + 1)) {
      const before = low.slice(0, at).at(-1) ?? ''
      const after = low.slice(at + word.length).at(0) ?? ''
      if (!letters.test(before) && !letters.test(after)) return true
    }
  }
  return false
}

/** A name for a small place: "Anna-Magdalena" for Anna-Magdalena Wittgenstein. */
export function short(name: string): string {
  const [first = name] = name.length > 14 ? name.split(/\s+/) : [name]
  return first.length > 16 ? `${first.slice(0, 15)}…` : first
}

/** Ends with a full stop, so that something can follow. */
export const sentence = (words: string): string => (/[\p{L}\p{N})%]$/u.test(words) ? `${words}.` : words)
