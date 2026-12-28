// Where in the page somebody is. It stands behind the #, so the back button works and nothing is lost on the way.
import { useCallback, useSyncExternalStore } from 'react'

export type Route =
  { at: 'story' } | { at: 'chats'; id?: string } | { at: 'board' } | { at: 'people'; id: string } | { at: 'settings' }

export function read(hash: string): Route {
  const [at, ...rest] = hash.replace(/^#?\/?/, '').split('/')
  let id = rest.join('/')
  try {
    id = decodeURIComponent(id)
  } catch {
    /* a broken address is still an address */
  }
  if (at === 'chats') return id ? { at, id } : { at }
  if (at === 'board' || at === 'settings') return { at }
  if (at === 'people' && id) return { at, id }
  return { at: 'story' }
}

export const write = (route: Route): string =>
  `#/${route.at}${'id' in route && route.id ? `/${encodeURIComponent(route.id)}` : ''}`

/** Whether what lies behind in the browser's history is this page, and not where somebody was before. */
let moved = false
let instead = false
export const hasMoved = () => moved
window.addEventListener('hashchange', () => {
  moved ||= !instead
  instead = false
})

const watch = (changed: () => void) => {
  window.addEventListener('hashchange', changed)
  return () => window.removeEventListener('hashchange', changed)
}

export function useRoute(): [Route, (to: Route) => void] {
  const hash = useSyncExternalStore(watch, () => window.location.hash)
  const go = useCallback((to: Route) => {
    if (write(to) === window.location.hash) return
    // From one person to the next, "Back" leads to where one was before the first of them.
    instead = to.at === 'people' && read(window.location.hash).at === 'people'
    if (instead) window.location.replace(write(to))
    else window.location.hash = write(to).slice(1)
  }, [])
  return [read(hash), go]
}
