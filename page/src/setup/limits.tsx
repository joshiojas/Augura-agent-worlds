// The daily limit in plain words. Used in the setup and later in the window about the AI.
import { Choice } from '../bits.tsx'
import type { Limits } from '../types.ts'
import { count, plural } from '../words.ts'

/**
 * What a day's limit comes to. The engine spreads the thoughts over the day, and feel() in setup.py reckons the same
 * way: 16.5 hours awake, seven thoughts of ten begun by themselves, 2,500 tokens each.
 */
export function often(limits: Limits, people: number): string {
  const most = Math.min(limits.thoughts_a_day, (limits.tokens_a_day ?? Infinity) / 2500)
  const minutes = (people * 16.5 * 60) / (0.7 * most)
  if (minutes <= (limits.pace === 'lively' ? 100 / 60 : 5)) return 'That is plenty for a whole day.'
  const every = minutes < 90 ? plural(Math.round(minutes), 'minute') : plural(Math.round(minutes / 60), 'hour')
  return `Spread over the day, each of them looks up about every ${every}, and when something happens to them.`
}

const STEPS = [100, 200, 400, 600, 1000, 1500, 2000, 3000, 5000, 8000, 12000]
const nearest = (n: number) =>
  STEPS.reduce(
    (best, step, i) => (Math.abs(Math.log(step / n)) < Math.abs(Math.log((STEPS[best] as number) / n)) ? i : best),
    0,
  )

export function LimitFields({
  limits,
  people,
  paid,
  onChange,
}: {
  limits: Limits
  people: number
  paid: boolean
  onChange: (limits: Limits) => void
}) {
  const { thoughts_a_day: thoughts, tokens_a_day: tokens } = limits
  return (
    <div className="stack">
      <Choice
        name="pace"
        label="How lively?"
        value={limits.pace}
        onChange={(pace) => onChange({ ...limits, pace })}
        options={[
          { id: 'calm', title: 'Calm', words: 'The AI rests in between. Good beside your work.' },
          { id: 'lively', title: 'Lively', words: 'The AI may be busy nearly all the time.' },
        ]}
      />
      <label className="field">
        <span>
          At most <b>{count(thoughts)}</b> thoughts a day, all of them together
        </span>
        <input
          type="range"
          min={0}
          max={STEPS.length - 1}
          step={1}
          value={nearest(Math.max(1, thoughts))}
          aria-valuetext={`${count(thoughts)} thoughts`}
          onChange={(event) => onChange({ ...limits, thoughts_a_day: STEPS[Number(event.target.value)] as number })}
        />
        <small>
          A thought is one person looking up once. {often(limits, people)} When the thoughts are used up, everybody rests
          until the next day.
        </small>
      </label>
      <label className="field short">
        <span>At most this many tokens a day</span>
        <input
          type="number"
          min={10_000}
          step={10_000}
          value={tokens ?? ''}
          placeholder="no limit"
          onChange={(event) =>
            onChange({ ...limits, tokens_a_day: event.target.value ? Math.floor(Number(event.target.value)) : null })
          }
        />
        <small>
          {paid
            ? 'Tokens are the pieces of text a company charges for. One thought takes a few thousand of them.'
            : 'Only matters when you pay for them. On your own computer you can leave this empty.'}
        </small>
      </label>
    </div>
  )
}
