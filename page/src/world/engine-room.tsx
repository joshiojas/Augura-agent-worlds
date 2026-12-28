// The AI behind everybody: how it's doing, how much it thought today, and what one can change about it.
import { useState } from 'react'
import { Copy, Dialog, Icon, Outcome, useAct } from '../bits.tsx'
import { LimitFields } from '../setup/limits.tsx'
import type { Limits, State } from '../types.ts'
import { count, plural, roughly, seconds } from '../words.ts'

const Meter = ({ name, now, most, words }: { name: string; now: number; most: number | null; words: string }) => (
  <div className="meter-row">
    <span className="gauge-name">{name}</span>
    <p>{words}</p>
    {most ? (
      <progress
        max={most}
        value={Math.min(now, most)}
        aria-label={name}
        className={now >= most * 0.9 ? 'low' : undefined}
      />
    ) : null}
  </div>
)

const same = (a: Limits, b: Limits) =>
  a.pace === b.pace && a.thoughts_a_day === b.thoughts_a_day && a.tokens_a_day === b.tokens_a_day

export function EngineRoom({ state, onClose, onChange }: { state: State; onClose: () => void; onChange: () => void }) {
  const { setup, picture } = state
  const [limits, setLimits] = useState(setup.limits)
  const save = useAct()
  const pause = useAct()
  const over = useAct()
  const [sure, setSure] = useState(false)
  if (!picture) return null
  const { ai, paused, people } = picture
  const { today } = ai
  const most = setup.limits
  return (
    <Dialog title="Who thinks for them" onClose={onClose} wide>
      <div className="stack">
        <p className="lead">{ai.words}</p>
        {ai.trouble && (
          <p className="said-bad">
            <Icon name="warn" />
            {ai.trouble}
          </p>
        )}
        {paused === 'ai' && (
          <p>
            Everybody waits, and nobody gets hungry meanwhile. The program tries again by itself every few minutes. You
            can also try it now, or choose another AI.
          </p>
        )}
        {paused === 'ai' && setup.ai?.kind === 'claude' && setup.claude.state !== 'signed_in' && (
          <>
            <p>For your own Claude Code, type this line in the terminal:</p>
            <Copy text={setup.claude.command} />
          </>
        )}
        <p>
          {ai.seconds != null
            ? `A thought takes ${seconds(ai.seconds)}.`
            : today.thoughts
              ? 'How long a thought takes stands here after the next one.'
              : 'Nobody has finished a thought yet.'}
          {ai.state === 'slow' && ' That is slow, so be patient with them, or choose a smaller model.'}
        </p>
        <div className="meters">
          <Meter
            name="Thoughts today"
            now={today.thoughts}
            most={most.thoughts_a_day}
            words={`${count(today.thoughts)} of ${count(most.thoughts_a_day)}`}
          />
          <Meter
            name="Tokens today"
            now={today.tokens}
            most={most.tokens_a_day}
            words={
              most.tokens_a_day
                ? `${roughly(today.tokens)} of ${roughly(most.tokens_a_day)}`
                : `${roughly(today.tokens)}, no limit`
            }
          />
          {today.cost != null && (
            <Meter name="Cost today" now={0} most={null} words={`about $${today.cost.toFixed(2)}`} />
          )}
        </div>
        <p className="quiet">Ollama, a key and Claude Code are counted apart, and each has a limit of its own.</p>
        <div className="buttons">
          {paused !== 'limit' && (
            <button
              type="button"
              className="button main"
              disabled={pause.busy}
              onClick={() => pause.run({ do: paused ? 'go_on' : 'pause' })}>
              <Icon name={paused ? 'play' : 'pause'} />
              {paused === 'ai' ? 'Try again now' : paused ? 'Go on' : 'Pause everybody'}
            </button>
          )}
          <button type="button" className="button" onClick={onChange}>
            <Icon name="gear" />
            Choose another AI
          </button>
        </div>
        <Outcome
          answer={paused === 'ai' && pause.answer?.ok ? { ok: true, words: 'Somebody is trying it.' } : pause.answer}
        />
        <details open={paused === 'limit'}>
          <summary>Change the daily limit</summary>
          <LimitFields limits={limits} people={people.length} paid={setup.ai?.kind !== 'ollama'} onChange={setLimits} />
          <div className="buttons">
            <button
              type="button"
              className="button"
              disabled={save.busy || same(limits, setup.limits)}
              onClick={() => save.run({ do: 'limits', limits })}>
              Save
            </button>
          </div>
          <Outcome answer={save.answer} />
        </details>
        <details>
          <summary>Start over, or choose another world</summary>
          <p>
            Everybody forgets everything: chats, money, friendships. {plural(people.length, 'person', 'people')} begin
            again from the first page. This world is kept in Docker, but no button brings it back yet.
          </p>
          <label className="tick">
            <input type="checkbox" checked={sure} onChange={(event) => setSure(event.target.checked)} />
            <span>Yes, end this one</span>
          </label>
          <div className="buttons">
            <button
              type="button"
              className="button danger"
              disabled={!sure || over.busy}
              onClick={async () => {
                if ((await over.run({ do: 'start_over', sure: true })).ok) onClose()
              }}>
              {over.busy ? 'One moment...' : 'Start over'}
            </button>
          </div>
          <Outcome answer={over.answer} />
        </details>
        <p className="quiet">
          Everybody in here is made up and played by an AI. They can be wrong, rude or odd, and nothing they say is
          advice. For adults. Version {state.version}.
        </p>
      </div>
    </Dialog>
  )
}
