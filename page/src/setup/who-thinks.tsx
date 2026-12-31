// Step 1: which AI plays them. On this computer, with a key, or with somebody's own Claude Code. And a real try at the
// end.
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { Copy, Dots, Icon, Out, Outcome, useAct } from '../bits.tsx'
import { Face } from '../people/face.tsx'
import type { Provider, Setup } from '../types.ts'
import { sentence } from '../words.ts'

export type Kind = 'ollama' | 'key' | 'claude'
type System = 'mac' | 'windows' | 'linux'
export interface Typed { key: string; secret: string; region: string }
export const NOTHING_TYPED: Typed = { key: '', secret: '', region: '' }

const KINDS: { id: Kind; title: string; words: string }[] = [
  {
    id: 'ollama',
    title: 'The AI on this computer',
    words: 'Free, and what they think stays here. Needs the Ollama app and a fairly new computer.',
  },
  {
    id: 'key',
    title: 'A key from an AI company',
    words: 'Runs on any computer. The company sees what they think, and you pay it for every thought.',
  },
  {
    id: 'claude',
    title: 'My own Claude Code',
    words: 'If you have a Claude plan. What they think goes to Anthropic and counts against it.',
  },
]

export function systemOf(agent: string): System {
  if (/mac|iphone|ipad/i.test(agent)) return 'mac'
  return /win/i.test(agent) ? 'windows' : 'linux'
}

function Steps() {
  const [system, setSystem] = useState(() => systemOf(navigator.userAgent))
  return (
    <>
      <div className="systems" role="group" aria-label="Your computer">
        {(['mac', 'windows', 'linux'] as const).map((one) => (
          <button type="button" key={one} aria-pressed={system === one} onClick={() => setSystem(one)}>
            {{ mac: 'Mac', windows: 'Windows', linux: 'Linux' }[one]}
          </button>
        ))}
      </div>
      {system === 'linux' ? (
        <ol className="steps-list">
          <li>
            Run this line in a terminal. It comes from ollama.com:
            <Copy text="curl -fsSL https://ollama.com/install.sh | sh" />
          </li>
          <li>Come back. This page notices by itself.</li>
        </ol>
      ) : (
        <ol className="steps-list">
          <li>
            Get the app from <Out to="https://ollama.com/download">ollama.com/download</Out>
          </li>
          <li>
            {system === 'mac'
              ? 'Open it once, and let it move into your Applications. A small llama appears at the top of the screen.'
              : 'Run the installer. A small llama appears next to the clock.'}
          </li>
          <li>Come back. This page notices by itself. You don't need to choose anything in the app.</li>
        </ol>
      )}
    </>
  )
}

function GetOllama({ words }: { words?: string }) {
  const { busy, answer, run } = useAct()
  const here = /^Ollama (?:runs|is) on this computer/.test(words ?? '') // it only has to be opened
  return (
    <div className="stack">
      <p className="said-bad">
        <Icon name="warn" />
        {words || "Ollama isn't running on this computer."}
      </p>
      {!here && <Steps />}
      <div className="buttons">
        <button type="button" className="button" disabled={busy} onClick={() => run({ do: 'look_for_ollama' })}>
          {busy ? 'Looking...' : 'Look again now'}
        </button>
      </div>
      <Outcome answer={answer} />
    </div>
  )
}

interface Row {
  name: string
  gb: number
  words: string
  here: boolean
  best: boolean
  fits: boolean
}

/** What fits first, and then whatever else is already on this computer. */
export function rowsOf(setup: Setup): Row[] {
  const advised = setup.advice.models
  const others = setup.ollama.models
    .filter((one) => !advised.some((other) => other.name === one.name))
    .map((one) => ({
      name: one.name,
      gb: one.gb,
      words: one.words ?? "We don't know this one. Try how it does.",
      here: true,
      best: false,
      fits: one.fits,
    }))
  return [...advised, ...others]
}

function Local({ setup, picked, onPick }: { setup: Setup; picked: string; onPick: (name: string) => void }) {
  const { ollama, advice } = setup
  const { busy, answer, run } = useAct()
  const [all, setAll] = useState(false)
  if (ollama.state === 'looking')
    return (
      <p className="waiting">
        <Dots /> Looking for Ollama on this computer
      </p>
    )
  if (ollama.state === 'missing') return <GetOllama words={ollama.words} />
  const rows = rowsOf(setup)
  const row = rows.find((one) => one.name === picked) ?? rows.find((one) => one.best) ?? rows[0]
  // The engine leaves its last words standing. A model that is here isn't on its way any more.
  const pull = rows.some((one) => one.here && one.name === ollama.pull?.model) ? null : ollama.pull
  const running = pull && !pull.failed
  const chosen = setup.ai?.kind === 'ollama' && setup.ai.model === row?.name
  const trying = chosen && setup.trial?.state === 'running'
  const first = all ? rows : rows.filter((one) => one.best || one.here || one === row)
  return (
    <div className="stack">
      <p className="quiet">
        Ollama is there{ollama.version ? ` (${ollama.version})` : ''}.
        {advice.memory_gb
          ? ` This computer has ${advice.memory_gb} GB of memory${rows.some((one) => one.fits) ? ', and that is enough for these:' : '.'}`
          : rows.length > 0 && ' Choose a model for them:'}
      </p>
      {ollama.words && <p className="quiet">{ollama.words}</p>}
      <fieldset className="models">
        <legend className="hidden">Which model?</legend>
        {first.map((one) => (
          <label key={one.name}>
            <input
              type="radio"
              name="model"
              value={one.name}
              checked={row?.name === one.name}
              onChange={() => onPick(one.name)}
              disabled={Boolean(running)}
            />
            <span>
              <b>{one.name}</b>
              {one.best && <em>good to begin with</em>}
              {one.here && <em className="here">already here</em>}
              {!one.fits && <em className="tight">too big</em>}
              <small>{one.words}</small>
            </span>
            <i>{one.gb} GB</i>
          </label>
        ))}
        {!rows.some((one) => one.fits) && (
          <p className="said-bad">No model fits this computer well. A key from an AI company is the better way here.</p>
        )}
      </fieldset>
      {first.length < rows.length && (
        <button type="button" className="link more" onClick={() => setAll(true)}>
          {rows.length - first.length === 1 ? 'Show one more model' : `Show ${rows.length - first.length} more`}
        </button>
      )}
      {pull && (
        <div className="pull" role="status">
          <p>
            <b>{pull.failed ? `${pull.model} didn't arrive` : `Fetching ${pull.model}`}</b>
            {pull.percent != null && !pull.failed && <span>{Math.floor(pull.percent)} %</span>}
          </p>
          {!pull.failed &&
            (pull.percent == null ? (
              <progress aria-label="Fetching the model" />
            ) : (
              <progress max={100} value={pull.percent} aria-label="Fetching the model" />
            ))}
          <p className={pull.failed ? 'said-bad' : 'quiet'}>
            {sentence(pull.words)}
            {!pull.failed && ' It goes on when you close this page.'}
          </p>
        </div>
      )}
      {row && (
        <div className="buttons">
          {running ? (
            <button type="button" className="button" disabled={busy} onClick={() => run({ do: 'stop_pull' })}>
              Stop
            </button>
          ) : row.here ? (
            // After a try that failed, the button to try again stands beside the reason.
            (chosen && setup.trial?.state === 'bad') || (
              <button
                type="button"
                className={chosen ? 'button' : 'button main'}
                disabled={busy || trying}
                onClick={() => run({ do: 'use_ollama', model: row.name })}>
                {trying ? 'Being tried' : chosen ? 'Try it again' : `Let them think with ${row.name}`}
              </button>
            )
          ) : (
            <button
              type="button"
              className="button main"
              disabled={busy}
              onClick={() => run({ do: 'pull', model: row.name })}>
              {pull?.failed && pull.model === row.name ? 'Try again' : `Fetch ${row.name}, ${row.gb} GB`}
            </button>
          )}
        </div>
      )}
      <Outcome answer={answer} good={!setup.trial && !pull && !row?.here} />
    </div>
  )
}

function Models({ provider, setup }: { provider: Provider; setup: Setup }) {
  const now = setup.ai?.kind === 'key' && setup.ai.provider === provider.id ? setup.ai.model : ''
  const [model, setModel] = useState(
    now || provider.models.find((one) => one.suggested)?.id || provider.models[0]?.id || '',
  )
  const { busy, answer, run } = useAct()
  const region = provider.regions?.find((one) => one.id === provider.region)?.name
  const suggested = provider.models.filter((one) => one.suggested)
  const others = provider.models.filter((one) => !one.suggested)
  const option = (one: Provider['models'][number]) => (
    <option key={one.id} value={one.id}>
      {one.name}
    </option>
  )
  return (
    <div className="stack">
      {provider.models.length ? (
        <label className="field">
          <span>Which model?</span>
          <select value={model} onChange={(event) => setModel(event.target.value)}>
            {suggested.length > 0 && (
              <optgroup label="Small and cheap">{suggested.map(option)}</optgroup>
            )}
            {others.length > 0 && <optgroup label="All others">{others.map(option)}</optgroup>}
          </select>
          <small>They think hundreds of times a day, and you pay for every one. A small model costs the least.</small>
        </label>
      ) : (
        <p className="quiet">Getting the list of models...</p>
      )}
      {region && (
        <p className="quiet">
          Your key is used in {region}. For another region or a new key, forget this one first. A model with Global in
          its name may think in any region of the world. The others stay in the part of the world that their name says.
        </p>
      )}
      {provider.words && !answer && <p className="said-bad">{provider.words}</p>}
      <div className="buttons">
        <button
          type="button"
          className={now === model ? 'button' : 'button main'}
          disabled={busy || !model || (now === model && setup.trial?.state === 'running')}
          onClick={() => run({ do: 'use_key', provider: provider.id, model })}>
          {now === model && now ? 'Try it again' : 'Let them think with it'}
        </button>
        <button
          type="button"
          className="button plain"
          disabled={busy}
          onClick={() => run({ do: 'forget_key', provider: provider.id })}>
          Forget this key
        </button>
      </div>
      <Outcome answer={answer} good={!setup.trial} />
    </div>
  )
}

function Key({
  setup,
  company,
  onCompany,
  typed,
  onTyped,
}: {
  setup: Setup
  company: string
  onCompany: (id: string) => void
  typed: Typed
  onTyped: (typed: Typed) => void
}) {
  const provider = setup.providers.find((one) => one.id === company) ?? setup.providers[0]
  const { busy, answer, run, clear } = useAct()
  if (!provider) return <p className="said-bad">The list of companies is empty. Start the program again.</p>
  const { regions } = provider
  const region = typed.region || provider.region || ''
  const pair = Boolean(regions) && /^\W*AKIA[^:]*$/.test(typed.key) // an access key of AWS has two parts
  const check = async () => {
    const more = { ...(regions && { region }), ...(pair && { secret: typed.secret.trim() }) }
    if (!(await run({ do: 'use_key', provider: provider.id, key: typed.key.trim(), ...more })).ok) return
    onTyped(NOTHING_TYPED)
    clear() // from here on the engine's words about this key count
  }
  return (
    <div className="stack">
      <fieldset className="companies">
        <legend className="hidden">Which company?</legend>
        {setup.providers.map((one) => (
          <label key={one.id} className="chip">
            <input
              type="radio"
              name="company"
              value={one.id}
              checked={provider.id === one.id}
              onChange={() => {
                onCompany(one.id)
                clear()
              }}
            />
            <span>
              <b>{one.name}</b>
              {one.has_key && <small>key is here</small>}
            </span>
          </label>
        ))}
      </fieldset>
      {provider.has_key ? (
        <Models key={`${provider.id}/${provider.models.length}`} provider={provider} setup={setup} />
      ) : (
        <form
          className="stack"
          onSubmit={(event) => {
            event.preventDefault()
            void check()
          }}>
          {regions && (
            <label className="field">
              <span>Which region?</span>
              <select value={region} onChange={(event) => onTyped({ ...typed, region: event.target.value })}>
                {regions.map((one) => (
                  <option key={one.id} value={one.id}>
                    {one.name}, {one.id}
                  </option>
                ))}
              </select>
              <small>
                It has to be switched on in your AWS account. A short-term key only works in the one where you made it,
                and for twelve hours at the most. For a world that goes on take a long-term one.
              </small>
            </label>
          )}
          <label className="field">
            <span>Your key from {provider.name}</span>
            <input
              type="password"
              value={typed.key}
              onChange={(event) => onTyped({ ...typed, key: event.target.value })}
              autoComplete="off"
              spellCheck={false}
              required
              aria-describedby="key-words"
            />
          </label>
          {pair && (
            <label className="field">
              <span>Your secret access key</span>
              <input
                type="password"
                value={typed.secret}
                onChange={(event) => onTyped({ ...typed, secret: event.target.value })}
                autoComplete="off"
                spellCheck={false}
                required
              />
              <small>It never leaves this computer. Every question is only signed with it.</small>
            </label>
          )}
          {regions ? (
            <p className="quiet" id="key-words">
              <Out to={provider.key_page}>Get an API key from {provider.name}</Out>. An access key ID of AWS that begins
              with AKIA works too, and then a second field opens. Best is one that may use nothing but Bedrock, with the
              AWS policy AmazonBedrockLimitedAccess. AWS doesn't stop at a limit by itself, so set up a budget there for
              the whole account that warns you. The key stays on this computer, in one file only the program reads. Only Amazon ever hears from
              it.
            </p>
          ) : (
            <p className="quiet" id="key-words">
              <Out to={provider.key_page}>Get a key from {provider.name}</Out> and set a monthly limit there, too. The
              key stays on this computer, in one file only the program reads. It is sent to {provider.name} and to
              nobody else.
            </p>
          )}
          <div className="buttons">
            <button className="button main" disabled={busy || !typed.key.trim() || (pair && !typed.secret.trim())}>
              {busy ? 'Asking the company...' : 'Check the key'}
            </button>
          </div>
          {provider.words && !answer && <p className="said-bad">{provider.words}</p>}
          <Outcome answer={answer} />
        </form>
      )}
    </div>
  )
}

function Claude({ setup }: { setup: Setup }) {
  const { claude } = setup
  const { busy, answer, run } = useAct()
  const on = setup.ai?.kind === 'claude' || claude.state === 'signed_out' || claude.state === 'starting'
  return (
    <div className="stack">
      <div className="fair">
        <p>
          What they think and write goes to Anthropic. Every thought counts against your Claude plan. Anthropic may also
          charge extra for it, or stop it. For programs like this one Anthropic recommends a key.
        </p>
        <p>
          <Out to="https://code.claude.com/docs/en/legal-and-compliance">What Anthropic says about it</Out>
        </p>
      </div>
      {!on ? (
        <div className="buttons">
          <button
            type="button"
            className="button main"
            disabled={busy}
            onClick={() => run({ do: 'use_claude', on: true })}>
            I understand, use my Claude Code
          </button>
        </div>
      ) : (
        <>
          {claude.state === 'signed_in' ? (
            <p className="said-good">
              <Icon name="check" />
              {claude.words || 'Claude Code is signed in.'}
            </p>
          ) : (
            <>
              <p>
                Run this line in your terminal. It opens Claude Code's own sign in. This page never sees your password
                or your token.
              </p>
              <Copy text={claude.command} />
              <p className="waiting">
                <Dots />{' '}
                {claude.words ||
                  (claude.state === 'starting' ? 'Claude Code is starting' : 'Waiting until you are signed in')}
              </p>
            </>
          )}
          <div className="buttons">
            {claude.state === 'signed_in' && (
              <button
                type="button"
                className="button"
                disabled={busy || setup.trial?.state === 'running'}
                onClick={() => run({ do: 'try_ai' })}>
                Try it again
              </button>
            )}
            <button
              type="button"
              className="button plain"
              disabled={busy}
              onClick={() => run({ do: 'use_claude', on: false })}>
              Rather not
            </button>
          </div>
        </>
      )}
      <Outcome answer={answer} good={false} />
    </div>
  )
}

const SPEAKER = { id: 'sharda', role: '', color: '#D9742B' }

/** How long it has been going on, so that nobody thinks the page is stuck. */
function Seconds() {
  const [count, setCount] = useState(0)
  useEffect(() => {
    const began = Date.now()
    const timer = setInterval(() => setCount(Math.round((Date.now() - began) / 1000)), 1000)
    return () => clearInterval(timer)
  }, [])
  return count < 3 ? null : <span className="count">{count} seconds</span>
}

/** Somebody has really thought a thought: how long it took, and what they said. */
function TrialBox({ setup }: { setup: Setup }) {
  const { trial, ai } = setup
  const { busy, answer, run } = useAct()
  if (!ai || !trial) return null
  const face = (
    <Face
      who={{ ...SPEAKER, feeling: trial.state === 'bad' ? 'worried' : trial.state === 'running' ? '' : 'happy' }}
      world="chai-stall"
      size="l"
    />
  )
  return (
    <section id="trial" className={`trial trial-${trial.state}`} role="status" aria-label="A try">
      {face}
      <div>
        {trial.state === 'running' && (
          <p className="waiting">
            <b>The first one is thinking</b> <Dots /> <Seconds key={ai.model} />
          </p>
        )}
        {trial.said && <blockquote>{trial.said}</blockquote>}
        <p>
          {trial.state === 'good' && <Icon name="check" />}
          {trial.words}
        </p>
        {trial.state === 'bad' && (
          <div className="buttons">
            <button type="button" className="button" disabled={busy} onClick={() => run({ do: 'try_ai' })}>
              Try it again
            </button>
          </div>
        )}
        <Outcome answer={answer} good={false} />
        <small>{ai.words}</small>
      </div>
    </section>
  )
}

/** Brings a part of the page into sight when something about it has changed, but not when the page has just opened. */
function useShow(id: string, about: string | undefined) {
  const before = useRef(about)
  useEffect(() => {
    if (before.current === about) return
    before.current = about
    document.getElementById(id)?.scrollIntoView?.({ block: 'nearest', behavior: 'smooth' })
  }, [id, about])
}

export interface Draft {
  kind: Kind
  model: string
  company: string
  typed: Typed
}

export function WhoThinks({
  setup,
  draft,
  onDraft,
}: {
  setup: Setup
  draft: Draft
  onDraft: (change: Partial<Draft>) => void
}) {
  const panel: Record<Kind, () => ReactNode> = {
    ollama: () => <Local setup={setup} picked={draft.model} onPick={(model) => onDraft({ model })} />,
    key: () => (
      <Key
        setup={setup}
        company={draft.company}
        onCompany={(company) => onDraft({ company })}
        typed={draft.typed}
        onTyped={(typed) => onDraft({ typed })}
      />
    ),
    claude: () => <Claude setup={setup} />,
  }
  useShow(`kind-${draft.kind}`, draft.kind)
  useShow('trial', setup.trial?.state)
  return (
    <fieldset className="kinds">
      <legend className="hidden">Who thinks for them?</legend>
      {KINDS.map((one) => (
        <div key={one.id} id={`kind-${one.id}`} className={draft.kind === one.id ? 'kind kind-open' : 'kind'}>
          <label>
            <input
              type="radio"
              name="kind"
              value={one.id}
              checked={draft.kind === one.id}
              onChange={() => onDraft({ kind: one.id })}
            />
            <span>
              <b>{one.title}</b>
              <small>{one.words}</small>
            </span>
          </label>
          {draft.kind === one.id && (
            <div className="kind-in">
              {panel[one.id]()}
              {setup.ai?.kind === one.id && <TrialBox setup={setup} />}
            </div>
          )}
        </div>
      ))}
    </fieldset>
  )
}
