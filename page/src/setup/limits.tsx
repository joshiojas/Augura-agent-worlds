// The daily limit in plain words. Used in the setup and later in the window about the AI.
import { Choice } from '../bits.tsx'
import type { Limits } from '../types.ts'
import { count, plural } from '../words.ts'

/**
 * How long a day of thoughts lasts, roughly: everybody looks up now and then by themselves, and half as often again
 * when woken.
 */
export function hoursOf(limits: Limits, people: number): number {
  const every = limits.pace === 'lively' ? 150 : 420
  return limits.thoughts_a_day / ((Math.max(1, people) * 3600 * 1.5) / every)
}

export function lasts(limits: Limits, people: number): string {
  const hours = hoursOf(limits, people)
  if (hours >= 17) return 'That is enough for the whole day.'
  if (hours < 1) return 'That is less than an hour. Then they rest until the next day.'
  return `That is roughly ${plural(Math.round(hours), 'hour')} of life. Then they rest until the next day.`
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
          { id: 'calm', title: 'Calm', words: 'Good to have open beside your work.' },
          { id: 'lively', title: 'Lively', words: 'Something happens all the time.' },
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
        <small>A thought is one person looking up once. {lasts(limits, people)}</small>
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
