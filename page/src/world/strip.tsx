// Everybody in one row under the picture: who is where, who is thinking, who is broke. The way in for the keyboard,
// too.
import { Face } from '../people/face.tsx'
import { useNames } from '../names.tsx'
import type { Person, Picture } from '../types.ts'
import { money } from '../words.ts'

function what(one: Person, place: { name: string; private: boolean } | undefined): string {
  switch (one.state) {
    case 'thinking':
      return 'looks up...'
    case 'asleep':
      return 'asleep'
    case 'gone':
      return 'left the place'
    case 'busy':
      return one.doing || 'busy'
    default:
      return one.doing || (!place ? 'on the way' : place.private ? 'at home' : `at ${place.name}`)
  }
}

export function Strip({ picture, chosen }: { picture: Pick<Picture, 'people' | 'places'>; chosen: string | null }) {
  const { people, places } = picture
  const names = useNames()
  return (
    <nav className="strip" aria-label="People">
      <ul>
        {people.map((one) => (
          <li key={one.id}>
            <button
              type="button"
              className={`${names.tint(one.id)} is-${one.state}`}
              aria-current={chosen === one.id ? 'true' : undefined}
              onClick={() => names.open(one.id)}>
              <Face who={one} world={names.world} />
              <span>
                <b className="name">{one.name}</b>
                <small className="does">
                  {what(
                    one,
                    places.find((place) => place.id === one.at),
                  )}
                </small>
                <small className={one.purse < one.rent.each_day ? 'purse short' : 'purse'}>
                  {money(one.purse, names.money)}
                  {one.purse < one.rent.each_day && <span className="hidden">, not enough for the next night</span>}
                </small>
              </span>
            </button>
          </li>
        ))}
      </ul>
    </nav>
  )
}
