// The jobs board. Work that was handed in for one of your own jobs waits here to be read and paid.
import { useState } from 'react'
import { Icon, Outcome, useAct } from '../bits.tsx'
import { Sentence, useNames } from '../names.tsx'
import { Face } from '../people/face.tsx'
import type { Job } from '../types.ts'
import { money } from '../words.ts'

function HandedIn({ job }: { job: Job }) {
  const names = useNames()
  const { busy, answer, run } = useAct()
  const [back, setBack] = useState(false)
  const [why, setWhy] = useState('')
  const who = names.person(job.who)
  return (
    <li className="slip slip-waits">
      <div className="slip-who">
        {who && <Face who={who} world={names.world} />}
        <p>
          <Sentence text={`${names.name(job.who)} handed this in.`} /> Read it and decide.
        </p>
      </div>
      <h3>{job.what}</h3>
      <blockquote className="work" tabIndex={0}>
        {job.work || 'There is nothing on the paper.'}
      </blockquote>
      {!back ? (
        <div className="buttons">
          <button
            type="button"
            className="button main"
            disabled={busy}
            onClick={() => run({ do: 'pay_job', id: job.id })}>
            <Icon name="coin" />
            Pay {money(job.pay, names.money)}
          </button>
          <button type="button" className="button" disabled={busy} onClick={() => setBack(true)}>
            Send it back
          </button>
        </div>
      ) : (
        <form
          className="stack"
          onSubmit={(event) => {
            event.preventDefault()
            void run({ do: 'send_back', id: job.id, why: why.trim() })
          }}>
          <label className="field">
            <span>What is missing? {who?.name} reads this.</span>
            <textarea
              rows={2}
              maxLength={300}
              value={why}
              onChange={(event) => setWhy(event.target.value)}
              autoFocus
              required
            />
          </label>
          <div className="buttons">
            <button className="button main" disabled={busy || !why.trim()}>
              Send it back
            </button>
            <button type="button" className="button" onClick={() => setBack(false)}>
              Never mind
            </button>
          </div>
        </form>
      )}
      <Outcome answer={answer} />
    </li>
  )
}

function Line({ job }: { job: Job }) {
  const names = useNames()
  const { busy, answer, run } = useAct()
  const from = job.from ? <Sentence text={`from ${names.name(job.from)}`} /> : null
  return (
    <li className={`slip slip-${job.state}`}>
      <p className="slip-what">{job.what}</p>
      <b className="pay">{money(job.pay, names.money)}</b>
      <p className="quiet">
        {job.state === 'open' && <>Nobody has taken it yet{from && <>, {from}</>}.</>}
        {job.state === 'taken' && (
          <>
            <Sentence text={`${names.name(job.who)} is at it`} />
            {from && <>, {from}</>}.
          </>
        )}
        {job.state === 'handed_in' && (
          <>
            <Sentence
              text={`${names.name(job.who)} handed it in and waits for ${job.from ? names.name(job.from) : 'you'}`}
            />
            .
          </>
        )}
        {job.state === 'paid' && (
          <>
            <Sentence text={`${names.name(job.who)} got the money`} />
            {from && <>, {from}</>}.
          </>
        )}
        {job.state === 'taken_down' && 'Taken down.'}
        {job.state === 'open' && !job.from && (
          <button type="button" className="link" disabled={busy} onClick={() => run({ do: 'take_down', id: job.id })}>
            Take it down
          </button>
        )}
      </p>
      {job.work && (
        <details>
          <summary>Read the work</summary>
          <blockquote className="work">{job.work}</blockquote>
        </details>
      )}
      <Outcome answer={answer} />
    </li>
  )
}

export function Board({ jobs, onNew }: { jobs: Job[]; onNew: () => void }) {
  const waiting = jobs.filter((one) => one.waits_for_you)
  const open = jobs.filter((one) => !one.waits_for_you && ['open', 'taken', 'handed_in'].includes(one.state))
  const done = jobs.filter((one) => !one.waits_for_you && one.state === 'paid')
  return (
    <div className="scroll board" tabIndex={0} role="region" aria-label="The jobs board">
      {waiting.length > 0 && (
        <section>
          <h2>Waiting for you</h2>
          <ul className="slips">
            {waiting.map((job) => (
              <HandedIn key={job.id} job={job} />
            ))}
          </ul>
        </section>
      )}
      <section className="slate">
        <h2>Work to do</h2>
        {open.length ? (
          <ul className="slips">
            {open.map((job) => (
              <Line key={job.id} job={job} />
            ))}
          </ul>
        ) : (
          <p className="empty">
            The board is empty. Put something up, anything: a poem, a riddle, a list of the best excuses.
          </p>
        )}
        <button type="button" className="button" onClick={onNew}>
          <Icon name="pin" />
          Put up a job
        </button>
      </section>
      {done.length > 0 && (
        <section>
          <h2>Done and paid</h2>
          <ul className="slips">
            {done.map((job) => (
              <Line key={job.id} job={job} />
            ))}
          </ul>
        </section>
      )}
    </div>
  )
}
