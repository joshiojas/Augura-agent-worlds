// One person from the inside: what is on their mind, every coin, what they remember, and what others say when they
// aren't there.
import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { Icon } from '../bits.tsx'
import { ago } from '../clock.ts'
import { askFile, askPerson } from '../live.ts'
import { chatName, Sentence, useNames } from '../names.tsx'
import { Face } from '../people/face.tsx'
import type { Person, PersonMore, Picture } from '../types.ts'
import { mentions, money, plural, size } from '../words.ts'

const STATE: Record<Person['state'], string> = {
  up: 'awake',
  thinking: 'looking up right now',
  busy: 'busy',
  asleep: 'asleep',
  gone: 'gone',
}

/** Asks again whenever something about this person has changed, but not more than every two seconds. */
function useMore(who: Person): { more: PersonMore | null; failed: boolean } {
  const [more, set] = useState<PersonMore | null>(null)
  const [failed, setFailed] = useState(false)
  const last = useRef(0)
  useEffect(() => {
    set(null)
  }, [who.id])
  useEffect(() => {
    let over = false
    const timer = setTimeout(
      async () => {
        last.current = Date.now()
        try {
          const got = await askPerson(who.id)
          if (!over) {
            set(got)
            setFailed(false)
          }
        } catch {
          if (!over) setFailed(true)
        }
      },
      Math.max(0, last.current + 2000 - Date.now()),
    )
    return () => {
      over = true
      clearTimeout(timer)
    }
  }, [who.id, who.thought_at, who.purse, who.doing, who.state])
  return { more: more?.id === who.id ? more : null, failed }
}

function Part({ title, children, note }: { title: string; children: ReactNode; note?: string }) {
  return (
    <section className="part">
      <h3>
        {title}
        {note && <small>{note}</small>}
      </h3>
      {children}
    </section>
  )
}

/** The first few, and the rest behind a button. */
function Some<T>({
  of,
  first,
  draw,
  label,
}: {
  of: readonly T[]
  first: number
  draw: (one: T, i: number) => ReactNode
  label: string
}) {
  const [all, set] = useState(false)
  return (
    <>
      {(all ? of : of.slice(0, first)).map(draw)}
      {of.length > first && (
        <li className="some">
          <button type="button" className="link" onClick={() => set(!all)}>
            {all ? 'Less' : `${label} (${of.length - first} more)`}
          </button>
        </li>
      )}
    </>
  )
}

function File({ who, file }: { who: string; file: PersonMore['files'][number] }) {
  const [open, setOpen] = useState(false)
  const [text, setText] = useState<string | null>(null)
  const [failed, setFailed] = useState('')
  useEffect(() => {
    if (!open) return
    let over = false
    askFile(who, file.name).then(
      (got) => {
        if (!over) {
          setText(got)
          setFailed('')
        }
      },
      (error: Error) => {
        if (!over) setFailed(error.message)
      },
    )
    return () => {
      over = true
    }
  }, [open, who, file.name, file.changed])
  return (
    <li className="file">
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)}>
        <Icon name="file" />
        <b>{file.name}</b>
        <small>
          {size(file.bytes)}, {ago(file.changed, Date.now())}
        </small>
      </button>
      {open &&
        (failed ? (
          <p className="said-bad">{failed}</p>
        ) : text === null ? (
          <p className="quiet">Opening...</p>
        ) : (
          <pre tabIndex={0}>{text || '(empty)'}</pre>
        ))}
    </li>
  )
}

interface Talk {
  id: string
  chat: string
  chatId: string | null
  who: string
  say: string
  at: number
  clock: string
}

/** What others say about somebody in chats they aren't in, and what is said aloud where they aren't. */
export function behind(picture: Picture, who: Person): Talk[] {
  const people = new Map(picture.people.map((one) => [one.id, one]))
  const found: Talk[] = []
  for (const chat of picture.chats) {
    if (chat.who.includes(who.id)) continue
    for (const one of chat.messages) {
      if (one.who !== who.id && mentions(one.say, who.name))
        found.push({
          id: `${chat.id}/${one.id}`,
          chat: chatName(chat, (id) => people.get(id)),
          chatId: chat.id,
          who: one.who,
          say: one.say,
          at: one.at,
          clock: one.clock,
        })
    }
  }
  return found.sort((a, b) => b.at - a.at)
}

export function PersonView({ person, picture, onBack }: { person: Person; picture: Picture; onBack: () => void }) {
  const names = useNames()
  const { more, failed } = useMore(person)
  const talk = useMemo(() => behind(picture, person), [picture, person])
  const now = Date.now()
  const { purse, energy, rent } = person
  const nights = rent.each_day > 0 ? Math.floor(purse / rent.each_day) : null
  const chats = picture.chats.filter((chat) => chat.who.includes(person.id) && chat.messages.length)
  return (
    <div className={`pane person ${names.tint(person.id)}`}>
      <header className="pane-head">
        <button type="button" className="round" onClick={onBack} aria-label="Back">
          <Icon name="back" />
        </button>
        <span className="quiet">{names.place(person.at)}</span>
      </header>
      <div className="scroll" tabIndex={0} role="region" aria-label={`About ${person.name}`}>
        <div className="person-top">
          <Face who={person} world={names.world} size="xl" />
          <div>
            <h2 className="name">{person.name}</h2>
            <p>
              {person.age}, {person.role}
            </p>
            <p className="quiet">
              {person.state === 'gone' ? (
                'Lost the room and left.'
              ) : (
                <>
                  {STATE[person.state]}
                  {person.doing && person.state !== 'thinking' ? `: ${person.doing}` : ''}
                </>
              )}
            </p>
          </div>
        </div>

        <section className="mind">
          <h3>
            On {person.name}'s mind{person.feeling && <small>{person.feeling}</small>}
          </h3>
          <p>{person.thought || 'Nothing yet. The first thought is still on its way.'}</p>
          <time>{ago(person.thought_at, now)}</time>
        </section>

        <div className="gauges">
          <div>
            <span className="gauge-name">Purse</span>
            <b>{money(purse, names.money)}</b>
            <small>
              today {money(person.earned_today, names.money)} in and {money(person.spent_today, names.money)} out
            </small>
          </div>
          <div>
            <span className="gauge-name">Energy</span>
            <b>{Math.round(energy)}</b>
            <progress className={energy < 20 ? 'low' : undefined} max={100} value={energy} aria-label="Energy" />
            <small>
              {energy < 20 ? 'about to fall over' : energy < 45 ? 'tired' : energy < 75 ? 'fine' : 'wide awake'}
            </small>
          </div>
          {rent.each_day > 0 && (
            <div>
              <span className="gauge-name">Rent</span>
              <b>{money(rent.each_day, names.money)}</b>
              <small className={rent.unpaid_nights ? 'bad' : undefined}>
                {rent.unpaid_nights
                  ? `${plural(rent.unpaid_nights, 'night')} not paid`
                  : nights === 0
                    ? 'not enough for the next night'
                    : `every morning, enough for ${plural(nights ?? 0, 'night')}`}
              </small>
            </div>
          )}
        </div>

        {talk.length > 0 && (
          <Part title={`Behind ${person.name}'s back`} note="in chats they aren't in">
            <ul className="talk">
              <Some
                of={talk}
                first={3}
                label="More gossip"
                draw={(one) => (
                  <li key={one.id} className={names.tint(one.who)}>
                    <button type="button" onClick={() => one.chatId && names.openChat(one.chatId)}>
                      <small>
                        <b className="name">{names.name(one.who)}</b> in {one.chat}, {one.clock}
                      </small>
                      <span>{one.say}</span>
                    </button>
                  </li>
                )}
              />
            </ul>
          </Part>
        )}

        {failed && (
          <p className="said-bad" role="status">
            The rest of {person.name}'s things can't be read right now. This page tries again by itself.
          </p>
        )}
        {!more && !failed && <p className="quiet">Looking through the drawers...</p>}
        {more && (
          <>
            <Part title="Every coin">
              <ul className={more.money.some((one) => one.day !== picture.day) ? 'coins coins-days' : 'coins'}>
                <Some
                  of={more.money}
                  first={5}
                  label="Older ones"
                  draw={(one, i) => (
                    <li key={`${one.at}-${i}`}>
                      <time>
                        {one.day !== picture.day && `day ${one.day}, `}
                        {one.clock}
                      </time>
                      <span>{one.words}</span>
                      <b className={one.much > 0 ? 'in' : 'out'}>
                        {one.much > 0 ? '+' : ''}
                        {money(one.much, names.money)}
                      </b>
                      <small>
                        <span className="hidden">left: </span>
                        {money(one.left, names.money)}
                      </small>
                    </li>
                  )}
                />
                {!more.money.length && <li className="quiet">Nothing came in or went out yet.</li>}
              </ul>
            </Part>

            <Part title="Things to remember" note="kept for good">
              {more.remembers.length ? (
                <ul className="remembers">
                  <Some
                    of={more.remembers}
                    first={4}
                    label="All of them"
                    draw={(one, i) => (
                      <li key={i}>
                        <b>
                          <Sentence text={names.name(one.about)} />
                        </b>{' '}
                        <span>{one.note}</span>
                      </li>
                    )}
                  />
                </ul>
              ) : (
                <p className="quiet">Nothing noted about anybody so far.</p>
              )}
            </Part>

            {more.files.length > 0 && (
              <Part title="Notes and files">
                <ul className="files">
                  {more.files.map((file) => (
                    <File key={file.name} who={person.id} file={file} />
                  ))}
                </ul>
              </Part>
            )}

            {more.diary.length > 1 && (
              <Part title="Earlier thoughts">
                <ol className="diary">
                  <Some
                    of={more.diary.slice(1)}
                    first={3}
                    label="Further back"
                    draw={(one, i) => (
                      <li key={`${one.at}-${i}`}>
                        <time>
                          {one.day !== picture.day && `day ${one.day}, `}
                          {one.clock}
                          {one.feeling && `, ${one.feeling}`}
                        </time>
                        <p>{one.thought}</p>
                      </li>
                    )}
                  />
                </ol>
              </Part>
            )}

            {more.trouble.length > 0 && (
              <Part title="What didn't work">
                <ul className="trouble">
                  <Some
                    of={more.trouble}
                    first={3}
                    label="More"
                    draw={(one, i) => (
                      <li key={`${one.at}-${i}`}>
                        <time>{one.clock}</time> {one.words}
                      </li>
                    )}
                  />
                </ul>
              </Part>
            )}
          </>
        )}

        {person.knows.length > 0 && (
          <Part title="The others, as they see them">
            <ul className="knows">
              {person.knows.map((one) => {
                const other = names.person(one.id)
                return (
                  <li key={one.id} className={names.tint(one.id)}>
                    {other && <Face who={other} world={names.world} size="s" />}
                    <p>
                      <button type="button" className="name" onClick={() => names.open(one.id)}>
                        {names.name(one.id)}
                      </button>{' '}
                      {one.line}
                    </p>
                  </li>
                )
              })}
            </ul>
          </Part>
        )}

        {chats.length > 0 && (
          <Part title="Their phone">
            <ul className="phone-list">
              {chats.map((chat) => (
                <li key={chat.id}>
                  <button type="button" onClick={() => names.openChat(chat.id)}>
                    <Icon name="chats" />
                    {chatName(chat, names.person)}
                  </button>
                </li>
              ))}
            </ul>
          </Part>
        )}

        <Part title={`Who ${person.name} is`}>
          <p>{person.about}</p>
          {more?.soul && (
            <details>
              <summary>The whole text the AI is given</summary>
              <p className="soul">{more.soul}</p>
            </details>
          )}
        </Part>
      </div>
    </div>
  )
}
