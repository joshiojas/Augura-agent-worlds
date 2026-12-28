import { Component, useEffect, useState, type ReactNode } from 'react'
import { Dots } from './bits.tsx'
import { useLive, type Live } from './live.ts'
import { useRoute } from './route.ts'
import { Stage } from './scene/stage.tsx'
import { SetupPage } from './setup/setup.tsx'
import type { Picture, State } from './types.ts'
import { World } from './world/world.tsx'

const DUSK = 18 * 60 + 10

/** Before the first picture, or when there is no way in. The street is there already. */
function Porch({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="porch">
      <Stage picture={null} minute={DUSK} open={false} />
      <main>
        <h1>{title}</h1>
        {children}
      </main>
    </div>
  )
}

function Waiting({ live }: { live: Live }) {
  const [long, set] = useState(false)
  useEffect(() => {
    const timer = setTimeout(() => set(true), 6000)
    return () => clearTimeout(timer)
  }, [])
  if (live.line === 'locked') {
    return (
      <Porch title="The door is locked">
        <p>{live.words || 'This page only opens with the link from your terminal.'}</p>
        <p className="quiet">
          That way no other page and no other program on this computer can look into your world. Your people are fine,
          they don't need you to be here.
        </p>
      </Porch>
    )
  }
  if (live.line === 'lost' || long) {
    return (
      <Porch title="Nobody answers">
        <p>
          The program behind this page isn't running, or it is still starting. Is Docker open? Then start the world
          again from your terminal, with the line you used the first time.
        </p>
        <p className="waiting">
          <Dots /> This page keeps knocking
        </p>
      </Porch>
    )
  }
  return (
    <Porch title="Augura Agent Worlds">
      <p className="waiting">
        <Dots /> Knocking at the door
      </p>
    </Porch>
  )
}

function Banner({ live, sample }: { live: Live; sample: boolean }) {
  const trouble = live.state?.trouble
  if (live.line === 'lost')
    return (
      <p className="banner banner-lost" role="alert">
        <b>The line is dead.</b> The program behind this page doesn't answer. Is Docker still running? If it is and
        nothing happens for a minute, start the world again from the terminal. What you see is the last thing it said,
        and this page keeps trying. <Dots />
      </p>
    )
  if (trouble)
    return (
      <p className="banner banner-lost" role="alert">
        {trouble}
      </p>
    )
  if (sample)
    return (
      <p className="banner">
        A sample for people who work on this page. It was written by hand, and nobody in here thinks.
      </p>
    )
  return null
}

/** If a part of the page breaks, say so instead of showing nothing. */
class Net extends Component<{ children: ReactNode }, { broken: boolean }> {
  override state = { broken: false }
  static getDerivedStateFromError() {
    return { broken: true }
  }
  override render() {
    if (!this.state.broken) return this.props.children
    return (
      <Porch title="This page tripped">
        <p>The people are fine, only this page broke. Load it again, and they are back.</p>
        <p>
          <button type="button" className="button main" onClick={() => window.location.reload()}>
            Load it again
          </button>
        </p>
      </Porch>
    )
  }
}

function Inside({ live }: { live: Live & { state: State } }) {
  const { state } = live
  const [route, go] = useRoute()
  if (state.stage !== 'living' || !state.picture) return <SetupPage state={state} again={false} onLeave={() => {}} />
  if (route.at === 'settings') return <SetupPage state={state} again onLeave={() => go({ at: 'story' })} />
  return <World live={live as Live & { state: State & { picture: Picture } }} />
}

export function App({ sample = false }: { sample?: boolean }) {
  const live = useLive()
  if (!live.state || live.line === 'locked')
    return (
      <Net>
        <Waiting live={live} />
      </Net>
    )
  return (
    <Net>
      <div className="page">
        <Banner live={live} sample={sample} />
        <Inside live={live as Live & { state: State }} />
      </div>
    </Net>
  )
}
