import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { App } from './app.tsx'
import { use } from './live.ts'
import './styles/fonts.css'
import './styles/base.css'
import './styles/world.css'
import './styles/setup.css'

// Only while somebody works on this page: ?sample shows an evening without an engine, &bare leaves out the line that
// says so, for pictures.
const asked = new URLSearchParams(import.meta.env.DEV ? window.location.search : '')
const wanted = asked.get('sample')
if (import.meta.env.DEV && wanted !== null) {
  const { sample } = await import('./sample-life.ts')
  use(sample(wanted))
}

createRoot(document.getElementById('root') as HTMLElement).render(
  <StrictMode>
    <App sample={wanted !== null && !asked.has('bare')} />
  </StrictMode>,
)
