import { act, configure } from '@testing-library/react'
import { sample } from '../src/sample-life.ts'
import { use, type Live, type Source } from '../src/live.ts'
import type { Do, State } from '../src/types.ts'

configure({ asyncUtilTimeout: 4000, getElementError: (words) => new Error(words?.slice(0, 300)) })

// jsdom knows no dialogs, no scrolling and no media queries.
HTMLDialogElement.prototype.showModal = function () {
  this.open = true
}
HTMLDialogElement.prototype.close = function () {
  this.open = false
}
Element.prototype.scrollIntoView = () => {}
window.matchMedia = ((query: string) => ({
  matches: false,
  media: query,
  addEventListener() {},
  removeEventListener() {},
})) as unknown as typeof window.matchMedia

/** The page's own evening, held still, with a list of everything the page asked for. */
export function fake(kind: string, change: (state: State) => State = (state) => state) {
  const real = sample(kind)
  const asked: Do[] = []
  const listeners = new Set<() => void>()
  let answer: { ok: boolean; words?: string } | null = null
  let live: Live = { ...real.now(), state: change(real.now().state as State) }
  const source: Source = {
    ...real,
    now: () => live,
    watch: (changed) => {
      listeners.add(changed)
      return () => listeners.delete(changed)
    },
    act: async (what) => {
      asked.push(what)
      return answer ?? { ok: true, words: 'Done.' }
    },
  }
  use(source)
  return {
    asked,
    answers: (next: typeof answer) => {
      answer = next
    },
    set: (next: Partial<Live>) =>
      act(() => {
        live = { ...live, ...next }
        for (const listener of listeners) listener()
      }),
    state: () => live.state as State,
  }
}
