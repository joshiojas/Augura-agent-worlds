# Inside

For people who change the engine. [How it works](how-it-works.md) comes first.

## The modules of `engine/worlds/`

| Module | What it owns |
| --- | --- |
| `store.py` | The one SQLite file. Every write goes through `store.write()`, every coin through `record()`, and the lines of a booking add up to zero |
| `world.py` | Reads a world folder into a `World`, or gives a list of sentences about what doesn't fit |
| `steps.py` | The register of steps: fields, when it is offered, how it is described to the AI, the function that does it, the words for the watcher |
| `reads.py` | The page a person reads, in parts with a rank. If it gets too long the least important goes first. Also the JSON shape of the answer |
| `life.py` | Who looks up when and why, one look from question to result, one worker for each person, the clock |
| `talk.py`, `money.py`, `jobs.py`, `places.py` | What their names say. Each adds its steps, daily events and parts of the page to the registers |
| `desk.py` | The steps of somebody at their computer: write a note, read one, run a command |
| `rooms.py` | The engine's side of `rooms`: `files(who)`, `read`, `write`, `run`, `open_room`, `close_room` |
| `mind.py` | `think(who, look, system, user, shape) -> Thought`, or `Trouble`. The queue, the limits, the AI being gone for a while |
| `speak.py` | How each AI wants to be asked: Ollama, Anthropic, OpenAI, Gemini and OpenRouter. Turns every trouble into a sentence for the watcher |
| `brain.py` | Writes OpenClaw's settings: one agent for each person |
| `meter.py` | The small server OpenClaw calls instead of the AI. Holds the key, counts, forces the shape |
| `setup.py` | Which AI, does it work, how fast is it, which local model fits |
| `settings.py` | What was chosen in the setup and the keys, in two files only the engine can read. `settings.changed(function)` tells about changes |
| `ollama.py`, `companies.py` | Looking for Ollama and getting a model through a line that breaks. Asking an AI company if a key is good |
| `copies.py` | The daily copy of the ledger and the rooms, and the one that stays when somebody starts over |
| `picture.py` | What the page shows. The shape is `page/src/types.ts` |
| `asks.py` | The register of what the watcher can do: everything in `Do` |
| `web.py` | The server of the page: one-time link, session, checks of Host and Origin, `/api/state`, `/api/live`, `/api/do` |
| `main.py` | Puts it together. `build()` is the only place that names the real parts |
| `__main__.py` | `python -m worlds`: runs the engine. With a word behind it: `link`, `check FOLDER`, `healthz`, `compose`, `way`, `help` |
| `compose.py`, `way.py` | The list of containers, and the small relay to an Ollama on Linux |
| `pretend.py`, `rehearse.py` | An AI from a script, rooms in a folder and a clock one can turn, for tests and for `python -m worlds.rehearse` |
| `dev.py` | `AW_PRETEND=1 python -m worlds`: the whole engine and the page with an AI that throws dice. No OpenClaw, no Docker |

## What the modules promise each other

```python
# mind.py
@dataclass
class Thought: text: str; tokens_in: int; tokens_out: int; seconds: float; model: str; cost: float | None
class Trouble(Exception): kind: str; words: str; again_at: float | None     # kind: gone, busy, slow, refused, limit, sign_in, too_long, fault
class Mind:
    def think(self, who: str, look: str, system: str, user: str, shape: dict, urgent: bool = False) -> Thought: ...
    narrow: bool                        # does this AI need the short page? It may ask Ollama, so read it outside of the ledger
    def rest(self, on: bool = True) -> None: ...             # the world is stopped: a local model leaves the memory
    def away(self) -> Trouble | None: ...                    # why nobody can think, if that's known before anybody tries

# rooms.py
@dataclass
class Ran: out: str; code: int; cut: bool; seconds: float
class Rooms:
    def open_room(self, who: str) -> None: ...
    def files(self, who: str) -> list[dict]: ...            # name, bytes, changed (ms)
    def read(self, who: str, name: str) -> str: ...
    def write(self, who: str, name: str, text: str) -> None: ...
    def run(self, who: str, command: str, seconds: int = 20, ahead: int = 0, zone: str = "UTC") -> Ran: ...
                                                            # ahead: how far the world's clock is before the real one (ms)
    def close_room(self, who: str) -> None: ...              # deletes it
class RoomTrouble(Exception): words: str                     # can be shown to a person as it is

# life.py
class Life:
    def __init__(self, store, world, mind, rooms, now, settings): ...    # rooms may be None
    def page(self, look, again=None) -> tuple[str, str, dict]: ...       # what somebody reads. Nothing is locked meanwhile
    def parse(self, text: str) -> reads.Answer: ...                      # what they answered, or reads.Garbled
    pace: Pace                                                           # how often people look up
    def start(self) -> None: ...        # workers and clock
    def stop(self) -> None: ...         # returns when nobody is in the middle of a step
```

Whoever builds on the engine may rely on `page`, `parse`, `pace` and on what stands in [a module](a-module.md).

**The ledger grows.** `schema.sql` and its version 1 stay as they were released. What the engine needs besides goes into
`GROWN["worlds"]` in `store.py`, one text behind the other, and runs once in every ledger. It only adds, and every `INSERT` names its
columns, because the version before must still get along with the ledger when an update is taken back.

What stands on a page is decided in `steps.offers()` and `reads.page()`:

- `Moment.narrow` says that a small AI reads it. `talk.newest()` then gives the one whose turn it is, and `talk.later()` the chats that
  stay unread until the next look.
- An `Offer` has a `weight`. From 84 on it can't wait: food for somebody who is tired is 100, an answer 96, finished work 92, something
  from the watcher 90. A small AI sees only the heaviest of these, and one more if that is nearly as heavy.
- `alone=("say", "rest")` gives a step a quiet look, in which only those others are offered, or none with a small AI.
- A part of the page can say `needs="take_job"`, then it's only there together with that step, or `quiet=True`, then it's there in a
  quiet look too.

The answer of a person, always:

```json
{"feeling": "annoyed", "thought": "one line only they know", "do": [{"op": "text", "to": "Raju", "say": "..."}]}
```

`do` holds one to three steps, and just one with a small AI. In a step `op` is the name in the register, people are called by their name
and not by their id, and everything else is as `docs/a-world.md` lists it.

## The web side

| Path | What |
| --- | --- |
| `/` and files | The built page |
| `POST /api/enter` `{"key": "..."}` | Swaps the one-time key behind the `#` of the link for a cookie |
| `GET /api/state` | `State` |
| `GET /api/live` | Server-sent events. Every event is a whole `State`, at most two a second |
| `GET /api/person?who=` | `PersonMore` |
| `GET /api/file?who=&name=` | `{name, text}` of a file in somebody's room |
| `GET /api/chat?id=&before=` | Older `Message`s |
| `POST /api/do` | `Do` |
| `GET /healthz` | `{"ok": true, "version": "..."}`, the only path without a session besides the page's files |

Every request has to carry the right `Host`, every request that changes something the right `Origin` and `content-type: application/json`.
That something comes from this computer proves nothing.

## The images

All three are built from the top of the repository, because the licences belong into each of them, at `/app/licences`:

```sh
docker build -t my-world .
docker build -t my-openclaw -f openclaw/Dockerfile .
docker build -t my-rooms -f rooms/Dockerfile .
```

`./install/worlds.sh --build` does it for you and starts them. The list of containers comes out of the first one: `docker run --rm
my-world compose`.

## Which model to begin with

`engine/worlds/models.yaml` is the only place with names of models. The page marks the largest one that fits this computer *and* says
`tried: true`. One that needs more than 5 GB is only marked where a graphics card has room for it, or on a Mac with an Apple chip. Set
`tried` only after an evening with it, and put into `words` what you have seen.

## Volumes, ports, environment

| | |
| --- | --- |
| `world` | user 1000, port 8717 (the page, published on `127.0.0.1` only) and 8718 (the meter, a secret of its own for each person). Volumes `/world` (ledger, settings, keys), `/claw` (OpenClaw's settings), `/wire` (the socket of the rooms) |
| `openclaw` | user 1000, port 18789 for `world` only. Volume `/claw` |
| `rooms` | starts as root with only the rights it needs to change users, `network_mode: none`. Volumes `/rooms`, `/wire`. Listens on `/wire/rooms.sock` |
| `AW_PORT` | the port on the computer, 8717 at first |
| `AW_VERSION` | the version the images were built as |
| `AW_OLLAMA` | where Ollama is: `http://host.docker.internal:11434`, or `unix:/wire/ollama.sock` on Linux |
| `AW_WAY_TO` | on Linux, where the small container in between finds Ollama, `127.0.0.1:11434` at first |
| `AW_MEMORY_GB`, `AW_CHIP` | what the script saw of the computer. Containers can't see it themselves |
| `AW_OLLAMA_SEEN`, `AW_GRAPHICS_GB` | what else it saw: does Ollama answer there (`answers`, `installed`, `no`), and the memory of a graphics card |
| `AW_CLAUDE`, `AW_COMMAND` | `on` when OpenClaw may reach the internet for Claude Code, and how the command `worlds` is typed on this computer |
| `AW_FOLDER`, `AW_WORLDS`, `AW_PAGE`, `AW_CLAW`, `AW_ROOMS`, `AW_LISTEN`, `AW_METER_PORT` | for running the engine without Docker: its own folder, the worlds, the built page, OpenClaw's folder, the socket of the rooms, the address to listen on, the port of the meter |
| `AW_DEBUG` | `1` prints where in the program an error happened, line by line |

In `/world`: `ledger.db`, `settings.json`, `keys.json`, `sessions.json`, `today.json`, `door/` (links nobody has used yet), `openclaw.secret`,
`copies/<date>/` (the last seven days), `old/<date>/` (worlds that ended). Settings or keys that can't be read are put aside with `.broken`
in the name. A key that is deleted on the page is deleted from such a file too.

Every night at 04:00 of the world, looks, steps, news and events older than two weeks leave the ledger, so that it doesn't grow for ever. The
newest 200 looks of each person and the newest 1,000 news and events stay. Money, texts, jobs and memories stay for good.
