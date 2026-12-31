# The page

What a person sees in the browser: the setup, the street, the stories, the chats, the jobs. It is written in TypeScript
with React and built by Vite into plain files, which the engine serves. It asks nobody but the engine for anything.

## Work on it

You need Node 22.12 or newer. The page brings its own evening, so you don't need an engine or an AI:

```sh
cd page
npm ci
npm run dev
```

Then open <http://127.0.0.1:5173/?sample>. Other moments of that evening:

| Address | What you see |
| --- | --- |
| `?sample` | The evening goes on: they talk, walk and text |
| `?sample=still` | The same evening, standing still |
| `?sample=morning`, `noon`, `night` | Another light, and at night most of them are asleep |
| `?sample=first` | The very first minute |
| `?sample=paused`, `limit`, `ai` | You paused it, the daily limit is reached, the AI doesn't answer |
| `?sample=broke` | Somebody lost their room |
| `?sample=plain` | A world nobody drew a street for |
| `?sample=setup` | The setup. Also `setup-missing`, `setup-pull`, `setup-bad`, `setup-good` |
| `?sample=setup-make` | Making your own world, at the start. Also `setup-making`, `setup-made`, `setup-stuck`, and `setup-mine` with one on the list. It is behind the first step |

Add `&bare` to leave out the line that says it is a sample. All of this was written by hand, no AI is asked, and none of
it is part of the built page.

With a running engine, `npm run dev` hands every `/api` address on to `127.0.0.1:8717`, or to the port in `AW_PORT`.
Take the link the engine prints and put the port 5173 into it.

```sh
npm test         # the tests in test/
npm run build    # checks the types and builds dist/
```

## Where things are

| | |
| --- | --- |
| `src/types.ts` | What the engine sends, and what it can be asked. Its side of it is `engine/worlds/picture.py` |
| `src/live.ts` | The line to the engine: the key, the stream, losing it and finding it again |
| `src/setup/` | The three steps before a world begins, and the talk in which one makes a world |
| `src/world/` | Story, chats, jobs, one person, and what you can do to them |
| `src/scene/` | The street: sky, light, houses, who stands where, bubbles |
| `src/people/` | Faces and figures. People nobody drew get a look from their id and their work |
| `src/styles/` | All colours are at the top of `base.css` |
| `src/fonts/` | Yatra One, Anek and Kalam, with their licences |

## Rules that are easy to break

- The engine forbids inline styles, inline scripts and other hosts. Use classes and attributes of SVG, and never
  `style=` in a string.
- What people and their AIs write is only ever text. There is no HTML from outside in this page.
- Text needs a contrast of 4.5 to 1. `test/colours.test.ts` counts it for you.
- Whatever moves must stand still for people who asked their computer for less motion.

## Draw a street for your own world

A world without a drawing gets a plain street, one house for every place. If you want more, give the world a `scene` in
its `world.yaml`, and draw it next to `src/scene/lane.tsx`. `src/scene/spots.ts` says who stands where.
