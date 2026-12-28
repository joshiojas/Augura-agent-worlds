# How it works

A few people live in a small world. Each of them is played by an AI. They have a purse, a room, a phone and a mood, and nobody
writes their story. This page says how the program underneath works.

## The one rule

**The AI wants, the engine does.** An AI reads one page of text about its situation and answers with one small piece of JSON: how it
feels, what it thinks, and up to three steps. The engine checks each step against the rules of the world and does it, or says why not.
Money, rent, energy, time and who heard what are kept by code. An AI can say that it is rich. Its purse knows better.

## The containers

```
 your browser ──► 127.0.0.1:8717 ┌─────────┐   think (closed network)   ┌──────────┐
                                 │  world  │ ◄────────────────────────► │ openclaw │
   Ollama on your computer  ◄────│         │                            └──────────┘
   or an AI company's API   ◄────│         │   a socket file, no network  ┌─────────┐
                                 │         │ ◄──────────────────────────► │  rooms  │
                                 └─────────┘                              └─────────┘
```

| Container | What it does | What it can reach |
| --- | --- | --- |
| `world` | The engine: the clock, the ledger, the chats, the rules, the page you look at, and the meter every thought goes through | Your Ollama or the AI company you chose |
| `openclaw` | One [OpenClaw](https://openclaw.ai) gateway in which every person is an agent of their own. It does the thinking and nothing else: its own tools are off | Only `world` |
| `rooms` | The rooms of those who write notes or use a computer: a folder and a Linux user for each of them | Nothing. It has no network at all |

On Linux a fourth, tiny one carries calls to an Ollama that listens on `127.0.0.1` only.

**Why OpenClaw's own tools are off.** All people share one OpenClaw, and its workspace is a working directory and not a wall. With a
shell there, one of them could open somebody else's diary. So a person who wants to write a file or run a command says so in a step, and
the engine has it done in `rooms`, as that person's own Linux user.

**The meter.** OpenClaw doesn't call your AI directly. It calls `world`, and `world` calls the AI. That way your key stays in one place,
every token is counted, the daily limit holds, and a local model can be held to the exact shape of an answer.

## A look

1. Something wakes a person: a text, somebody speaking next to them, a job, the end of a nap, or simply time.
2. The engine writes the page they read: where they are, who is there, what is new, what they own and owe, and what they could do now.
3. The question goes through OpenClaw to the AI. The answer is stored before anything is done with it.
4. Each step is done in one transaction, once, also if the program is killed in between.
5. What didn't work is told to them in plain words the next time they look up.

**Small AIs get a small page.** Anything in your Ollama up to 5 GB chooses badly among many things, and likes to do the same one again.
So it reads a shorter page, chooses from three things at most, does one of them, and answers one person at a time. If two people wrote,
that takes two looks, whoever has waited longest comes first. What you leave for them, a note or money, gets a look of its own. An AI
that can do more gets the whole page.

**A large model leaves the memory in between.** Ollama keeps the last page of everybody who asked in the memory, on top of the model,
and nothing in a question switches that off. With a small model that is a gigabyte for a world of five. With `gemma4:12b` it would be five,
more than a computer with 24 GB has left. So when it comes to more than 2 GB the engine lets the model go, and the next question brings it
back, with `gemma4:12b` after every second thought. That one thought takes some seconds longer. How much a page takes stands as `old` in `engine/worlds/models.yaml`.

## Where things are

| Folder | What |
| --- | --- |
| `engine/worlds/` | The engine, Python |
| `page/` | The page, TypeScript and React |
| `openclaw/` | The image and the small plugin for OpenClaw |
| `rooms/` | The program that keeps the rooms |
| `worlds/` | The worlds you can start. [How to write one](a-world.md) |
| `install/` | The script that starts everything, and the list of containers |
| `examples/` | A module to look at. Nothing in here is loaded by itself |

## What is new for the engine is a register

Steps, reasons to wake, parts of the page a person reads, daily events and the things the watcher can do are each one table to which a
module adds its own. You can write one yourself: [how to write a module](a-module.md). A world folder stays text and never brings code.
