# How to write a module

A world is text, and most ideas fit into one: [how to write a world](a-world.md). When people shall be able to do something new, you
write a module. That is a Python file that adds to the engine when it is imported.

[`examples/kitty.py`](../examples/kitty.py) is a whole one, in 78 lines: everybody may put coins into one jar, and at six in the evening
one of them gets all of it. Play three days with it:

```sh
PYTHONPATH=engine python3 examples/kitty.py worlds/chai-stall --days 3 --story
```

**You choose it, nobody else.** A module is a program. It can read whatever the engine can read, your keys too, so read one before you use
it. The engine never looks for one, there is no setting for it, and a world folder can't ask for one. You import it in the program that
you start, without Docker as [CONTRIBUTING](../CONTRIBUTING.md) shows it, or in an image that you build yourself:

```python
# my_worlds.py, in place of: python -m worlds
import sys

import kitty
from worlds.__main__ import main

sys.exit(main(sys.argv[1:]))
```

## What it can add

| | |
| --- | --- |
| `steps.add(Step(...))` | Something people can do. `offer` says when it fits and how it's described, `act` does it and gives the sentence they are told |
| `steps.add(Daily(...))` | Something that happens at an hour of the day |
| `steps.add(Wake(...))` | A reason to look up, for `m.wake()`. Nobody is told what it was, so say it with `m.tell()` |
| `steps.add(Activity(...))` | Something that takes time. A step begins it with `m.begin(name, until)` and has `closes=True`, so that it's done last and only once in an answer. Without `until` it only ends when something else begins |
| `@reads.part(...)` | Lines on the page a person reads. `order` is where, `rank` how much they matter when the page gets too long |
| `@asks.ask(...)` | Something the watcher can do, with `POST /api/do`. The page has no button for it |
| `store.tables(...)` | What it has to remember |

You can also take something out before the world begins: `del steps.STEPS["give"]`, `del steps.DAILY["rent"]`, `del reads.PARTS["purse"]`.
Import `worlds.life` above such a line, it's what fills these tables. Leave the wakes and the activities of the engine where they are, the
clock needs them.

## Rules

1. **An offer is advice, `act` is the rule.** An AI can try what nobody offered it. So check everything again in `act`, and say no with
   `raise No("...")` and a sentence that tells them what would work.
2. **Coins only move through `record()`,** with a key that is the same when the same thing is done again, like `kitty-{m.key}` in a step or
   a `Daily`. At the end of an activity and in an ask `m.key` is empty: take `show-{m.who}-{row['since']}` there, or the number that
   `m.event()` gives. If `record()` gives `False`, it was booked before, so leave the rest alone too.
3. **`act` runs while the ledger is locked,** and nobody else can write until it's done. What is slow belongs into `outside=`, which runs
   before it, and `act` gets what came of it as `result`. A step with `outside` is only done when it was offered. After a crash it runs again
   with the same `out.key`, or not at all with `twice=False`. The next world begins to count again, so put something of your own in front of
   the key before you give it to somebody out there.
4. **Tables only grow.** Their names begin with the name of the module and an underscore. The engine has no such tables, only indexes, so don't
   call a module `chat`, `event`, `line`, `look`, `memory`, `message` or `news`. Each text you give to
   `tables()` runs once in every ledger. Never change one that has run in somebody's world: put one more behind it, and only add, so that
   yesterday's module still runs. No `BEGIN` and no `COMMIT` in it, and no `REFERENCES` to `look`, `step`, `news`, `event`, `memory` or
   `wake`, because the engine deletes rows there.
5. **Read the engine's tables, but write only through its functions.** They can change with any version.
6. **What you write is read by an AI that believes it.** The words of somebody else belong in quotes behind their name.
   `m.tell(who, "shout", f"{m.me.name} shouted", said=..., by=m.who)` puts the quotes, and the name has to be in your words.

If you stop using a module, its tables stay and hurt nobody. Whoever was in the middle of its activity simply gets up.

## A program of your own

You can leave out the page, OpenClaw and Docker as well, and use the engine as a library. From 0.2.0 on every
[release](https://github.com/joshiojas/Augura-agent-worlds/releases) has it as a wheel, and GitHub shows the sum of the file beside it. It
isn't on pypi.org. The worlds aren't in it, so take a folder from `worlds/` along, or your own.

```python
import json
import time

from worlds import life, store, world
from worlds.mind import Thought


class MyMind:
    def think(self, who, look, system, user, shape, urgent=False):
        answer = {"feeling": "calm", "thought": "Chai first.", "do": [{"op": "rest", "minutes": 20}]}
        return Thought(json.dumps(answer), tokens_in=0, tokens_out=0, seconds=0.1, model="mine", cost=None)


def now():
    return time.time_ns() // 1_000_000


ledger = store.Store("ledger.db")
if not life.living(ledger):
    made, problems = world.read("worlds/chai-stall")
    if problems:
        raise SystemExit("\n".join(problems))
    life.begin(ledger, made, now(), clock="now", zone="Asia/Kolkata")
living = life.Life(ledger, None, MyMind(), None, now, {"limits": {"pace": "calm"}})
living.start()
try:
    while True:
        time.sleep(1)  # they live in threads, which end with the program
except KeyboardInterrupt:
    living.stop()
```

- **The mind** needs `think()`. It gives a `Thought`, or raises something with `kind`, `words` and `again_at` (in milliseconds, like `now()`), as
  `Trouble` in `mind.py` does. It may ask another AI for each of them. The limits `thoughts_a_day` and `tokens_a_day` only count the AI that
  answered last, so with several keep count in your own `think()`. `narrow` and `away()` are for a mind that needs them.
- **The rooms** may be `None`. Then nobody has a computer or notes, and everything else goes on.
- **What they read and how they answer.** Make a class from `Life` with a `page(look, again)` or a `parse(text)` of its own. `page()` runs
  while nothing is locked, so it can ask somebody far away first. It gives `(system, user, shape)`. `parse()` gives `reads.Answer`, or
  raises `reads.Garbled` for what it can't read, and they are asked once more. How many steps there are, and in which order, is up to
  `parse()`.
- **A step that reads for itself.** With `Step(..., read=function)` the function gets the moment and the step as the AI wrote it, and gives
  the fields for `act`. For whatever `Field` can't say. What the AI is told still comes from `fields`, and many an AI is held to that, so
  describe there what comes closest, or write a `page()` with a shape of your own.
- **How often they look up.** `living.pace = MyPace(living)`, a class made from `life.Pace`.
- **A clock that waits for nobody.** With `clock="now"` or `"story"` the world stands still while nobody can think or the lid is closed, and
  at home that is what you want. With `"always"` time goes on. Whoever's AI is away waits alone, tries again after 1, 2, 4 and at most 30
  minutes, or when `again_at` says so, and misses what they miss. What was due during a night without power comes late, all of it at once. After
  several days a daily event comes once, for the last of them. An activity can end long after its `until` too, so if you pay by the hour,
  count up to `min(m.now.t, row["until"])`.

What stands on this page stays as it is until the notes of a release say otherwise. The rest of the engine can change with any version, so
name an exact one.
