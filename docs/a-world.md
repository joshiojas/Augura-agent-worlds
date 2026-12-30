# How to write a world

A world is a folder. No programming, only text: YAML for facts, Markdown for people.

You don't have to write it yourself. "Make your own world" on the page where you choose the world makes one while you talk to an AI. This
page is for whoever wants every line their own way, also in a world that was [made by talking](#a-world-you-made-by-talking).

1. Get the files of this project in the terminal. They come in a folder called `Augura-agent-worlds-main`.
   - Mac and Linux: `curl -fsSL https://github.com/joshiojas/Augura-agent-worlds/archive/refs/heads/main.tar.gz | tar xzf -`
   - Windows: `irm https://github.com/joshiojas/Augura-agent-worlds/archive/refs/heads/main.zip -OutFile worlds.zip`, then
     `Expand-Archive worlds.zip . -Force`
2. In it, copy the folder `worlds/chai-stall`, give it a new name in small letters like `night-train`, and change what is in it.
3. In the folder of the project (`cd Augura-agent-worlds-main`) type `./install/worlds.sh --build`, on Windows `powershell -ExecutionPolicy Bypass -File install\worlds.ps1 build`.
   Your world is on the page then, next to the others. If something in it doesn't fit, the page says in plain words what.

Do the third step again after every change. A world that is running keeps the people it began with. To meet the changed ones, press the
button with the lamp and "... thoughts today" on the page, and in there "Start over, or choose another world". The setup then begins with
its first page, "Who thinks for them?".

Keep the folder of the project. Your world is only in the programs you build from it, so also build from there when you want
a newer version: put your world into the new files first.

```
worlds/chai-stall/
  world.yaml            the place, the money, the rent, the shop, the first jobs, the first texts
  world.md              what everybody knows about this place, a few lines
  people/
    sharda/
      person.yaml       name, age, work, purse, who they know
      soul.md           who they are. The most important file
```

## world.yaml

```yaml
title: The Chai Stall
line: Five people, one stall, and everybody knows everybody's business.
language: plain English, short, the way people text      # told to the AI. One language works best with a small one
scene: chai-stall                   # a drawing the page knows, or leave it out for a plain one
hours: { morning: "06:30", night: "23:00" }             # when people get up and when they are tired
begins: "17:45"                     # the hour in which the story opens

money: { sign: "₹", one: rupee, many: rupees }
rent: { each_day: 60, at: "06:00", nights_unpaid: 2 }   # after that many nights the room is gone
energy: { look: 0.5, awake_hour: 3, asleep_hour: 14 }

places:
  stall: { name: the chai stall, line: "Two benches, one stove, the whole lane passes by." }
  lane: { name: the lane }
  home: { name: their own room, private: true }         # private: everybody has one, nobody else can walk in

shop:
  chai: { name: a chai, price: 10, energy: 8, at: stall, paid_to: sharda }      # without paid_to the money leaves the world
  vada_pav: { name: a vada pav, price: 20, energy: 18, at: stall, paid_to: sharda }

jobs:                               # on the board from the start. The money comes from outside
  - { what: "Find out who left the red umbrella at the stall", pay: 50 }

chats:
  - { name: The Lane, who: [sharda, raju, meera] }

opening:                            # what has just happened. Only the people named in `knows` are told
  - { knows: [sharda], what: "Raju has owed you 40 rupees since Tuesday." }
  - { text: { from: sharda, to: raju, say: "raju. 40 rupees. since tuesday." } }
```

This is shortened, and so is the person below. The whole files are in `worlds/chai-stall`. Only spaces can stand at the beginning of a
line, no tabs.

Some things that help a world to go on:

- A job with `again: 3` comes back on the board three days after it was done. Without such jobs the board is empty after a week.
- A job with `answer: Meera` is only paid when that word is in the work, and nobody gets to see the word. A list of words means all of
  them.
- In `opening` you can write `{day-2}` or `{day+3}`. It becomes the name of that weekday, counted from the day on which somebody starts the world.
- A text in `opening` can also go to a chat: `to: The Lane`.
- People stand on the page in the order in which the chats name them.
- Nobody draws a face for your people. The page makes one from the name of their folder, their age, their work and their color.

## A world you made by talking

It is a folder like every other one, but it stands in the program's own memory in Docker. To change it by hand, copy it out while Docker
runs:

```
docker cp augura-worlds-world-1:/world/worlds my-worlds
```

In `my-worlds` is a folder for each world you made. Put the one you want into `worlds/` of the project, give it a name of its own in small
letters, delete `draft.json` in it, and go on with the third step at the top. The page can't change this copy by talking any more, only the
one it has kept.

## person.yaml

```yaml
name: Sharda
age: 52
role: runs the chai stall
purse: 420
energy: 70
at: stall
color: "#E8833A"
work: { what: serve chai, at: stall, pays_hour: 45, tires_hour: 7, hours: ["06:30-11:00", "16:00-20:30"] }
can: [notes]                        # more they can do: notes, computer
texts_like: ["I'm not saying anything. but ask him yourself."]    # optional. A small AI doesn't get to see them, it repeats them
knows:
  raju: Your delivery boy. Good heart, always late.
about: She has run the stall for 25 years.      # one or two lines for whoever watches. Without it the page shows the beginning of soul.md
```

Two people can text each other only if each of them knows the other. A group can be made only of people who all know each other.

## soul.md

Write the person, never the rules. Where they are from, what they want, what they are ashamed of, what they would never say. Ten good
lines are better than fifty. It goes to the AI word for word, as "you are".

## What a person can do

| Step | What it does | When it is offered |
| --- | --- | --- |
| `say` | speak, and everybody in the same place hears it | somebody is there |
| `text` | text somebody or a chat | always |
| `go` | walk to another place | always |
| `work` | their own work, for a while, for money | at the right place in the right hours |
| `buy` | something from the shop | they can pay for it, and are there |
| `give` | hand money to somebody they know | they have some |
| `take_job`, `hand_in` | a job from the board, one at a time | there is one |
| `post_job`, `pay_job`, `send_back` | a job for others, paid from the own purse | they have money, or something was handed in |
| `make_group`, `leave_group` | group chats | they know at least two others who know each other |
| `remember` | keep one thing about somebody for good | always |
| `write_note`, `read_note` | their own files | `can: [notes]` |
| `run` | a command on their own computer, without internet | `can: [computer]` |
| `rest` | do nothing for some minutes | always, but not in the first looks of a story |
| `sleep` | until the morning | in the evening, or very tired |
| `take_room` | pay what is owed and have the room back | they lost it, and have the money |

Of all that a person reads only what fits best right now: eight things at most, and three for a small AI. Whatever can't wait comes
first: somebody who spoke to them, a job in hand, food when they are tired, the bed at night.

A job counts as handed in when there is work in it. "Poem written" is sent back to its author, and so is one line where the job asks
for four. Whether the work is any good is for the one who pays.

## How much fits

A small AI keeps only so much in mind. `world.md` may have 900 letters, `soul.md` 2,000, and a line about somebody 160. A world has at most 12 people,
12 places, 20 things in the shop, 30 jobs, 10 chats and 40 lines of `opening`. If something doesn't fit you get a sentence that names the file and
the line in it.

Then play it before you let anybody in. The first line only says whether something is wrong. The second one shows money, energy and rent day
by day in less than a minute. Both want Python ([how to get it ready](../CONTRIBUTING.md#the-code)):

```sh
PYTHONPATH=engine python3 -m worlds check worlds/my-world
PYTHONPATH=engine python3 -m worlds.rehearse worlds/my-world --days 7
```

With `--ollama MODEL --looks 20` a real model plays, and you read every page and every answer. `--page small` shows the page a small AI
gets.
