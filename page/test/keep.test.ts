import { expect, it } from 'vitest'
import { keep } from '../src/keep.ts'

const copy = <T>(value: T): T => JSON.parse(JSON.stringify(value)) as T

it('gives back the very same thing when nothing changed', () => {
  const old = { a: 1, list: [{ id: 1, x: [1, 2] }], none: null }
  expect(keep(old, copy(old))).toBe(old)
})

it('keeps every part that did not change', () => {
  const old = { one: { a: 1 }, two: { b: [1, 2, 3] } }
  const now = keep(old, { one: { a: 2 }, two: { b: [1, 2, 3] } })
  expect(now).toEqual({ one: { a: 2 }, two: { b: [1, 2, 3] } })
  expect(now.two).toBe(old.two)
})

it('finds the lines of a story again after the first ones fell off', () => {
  const line = (id: number) => ({ id, words: `line ${id}` })
  const old = [1, 2, 3].map(line)
  const now = keep(old, [2, 3, 4].map(line))
  expect(now.map((one) => one.id)).toEqual([2, 3, 4])
  expect(now[0]).toBe(old[1])
  expect(now[1]).toBe(old[2])
})

it('notices what is gone, what is new and what changed its kind', () => {
  expect(keep<unknown>({ a: 1, b: 2 }, { a: 1 })).toEqual({ a: 1 })
  expect(keep<unknown>({ a: undefined }, { b: undefined })).toEqual({ b: undefined })
  expect(keep<unknown>([1, 2], { 0: 1, 1: 2 })).toEqual({ 0: 1, 1: 2 })
  expect(keep<unknown>([1, 2, 3], [1])).toEqual([1])
  expect(keep<unknown>(null, { a: 1 })).toEqual({ a: 1 })
})
