import { act, renderHook, waitFor } from '@testing-library/react'
import { expect, it } from 'vitest'
import { hasMoved, read, useRoute, write } from '../src/route.ts'

it('writes what it can read, and leads home from anywhere else', () => {
  for (const route of [{ at: 'people', id: 'raju' }, { at: 'chats', id: 'a/b c' }, { at: 'board' }] as const)
    expect(read(write(route))).toEqual(route)
  expect(read('#/people')).toEqual({ at: 'story' })
  expect(read('#/nowhere/at-all')).toEqual({ at: 'story' })
})

it("only goes back in the browser's history when this page lies behind", async () => {
  window.history.replaceState(null, '', '/#/people/raju')
  expect(hasMoved()).toBe(false) // opened with an address of its own, whatever was in this tab before
  const { result } = renderHook(() => useRoute())
  const go = async (to: string) => {
    act(() => result.current[1](read(to)))
    await waitFor(() => expect(result.current[0]).toEqual(read(to)))
  }
  await go('#/people/meera') // takes the place of the first one
  expect(hasMoved()).toBe(false)
  await go('#/board')
  expect(hasMoved()).toBe(true)
})
