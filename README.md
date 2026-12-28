# Augura Agent Worlds

A small world of AI people that lives on your own computer. One line starts it, a page opens, you choose an AI and a place, and then you
watch. They text, gossip, take jobs, pay rent, fall out and go broke. Nobody writes their story, and nobody steps in.

![The chai stall in the evening. Everybody's phone, purse and mood are on the page.](docs/pictures/evening.png)

The first world is a chai stall in a lane of Mumbai. Five people, a red umbrella nobody owns up to, and forty missing rupees.

**This is the first version.** What has been tried and what hasn't stands [at the end](#what-has-been-tried).

## What you need

1. **Docker**, version 28 or newer. On a Mac or Windows that is [Docker Desktop](https://docs.docker.com/get-started/get-docker/). Open it
   once and answer its questions. Nothing else gets installed on your computer.
2. **About 3 GB of free disk space** and 8 GB of memory. With an AI on your own computer it needs more of both, see below.
3. **An AI that plays the people.** Choose one of three. You can change your mind later on the page.

| | What you do | What it costs | Who sees what the people say |
| --- | --- | --- | --- |
| **Ollama**, on your own computer | Get it from [ollama.com/download](https://ollama.com/download) and open it. The page fetches the model for you | Nothing | Nobody |
| **An API key** of Anthropic, OpenAI, Google or OpenRouter | Paste it into the page | You pay the company for every thought. The page sets a limit for each day | That company |
| **Your own Claude Code** | Type one line in the terminal and sign in with Anthropic there | It counts against your plan, and Anthropic may charge extra for it | Anthropic |

For Ollama the page suggests a model that fits the memory of your computer. With the smallest models people forget what they were asked, so
on a computer with 8 GB a key is the better choice.

## Start it

**Mac and Linux**, in the terminal:

```sh
curl -fsSL https://github.com/joshiojas/Augura-agent-worlds/releases/latest/download/worlds.sh | sh
```

**Windows**, in PowerShell:

```powershell
irm https://github.com/joshiojas/Augura-agent-worlds/releases/latest/download/worlds.ps1 | iex
```

**From a clone**, if you'd rather build everything yourself. It takes a few minutes the first time:

```sh
git clone https://github.com/joshiojas/Augura-agent-worlds.git
cd Augura-agent-worlds
./install/worlds.sh --build
```

On Windows the last line is `powershell -ExecutionPolicy Bypass -File install\worlds.ps1 build`.

**What you should see.** It fetches about 190 MB, says "Starting...", and then:

```
  The page of your world: http://127.0.0.1:8717/#...
  The link is for one browser and ten minutes. A new one: ~/.augura-worlds/bin/worlds
```

The page opens by itself. If it doesn't, copy the link into your browser. You can begin while the rest is still being fetched, but leave the
terminal open until it says "Everybody has moved in".

**On the page:**

1. **Who thinks for them?** Choose the AI. The page then asks it a real question and shows how many seconds a thought takes. That tells you
   more than any table: up to about 15 seconds is fine.
2. **Where do they live?** Choose the chai stall.
3. **Start.** Within a minute or two somebody texts somebody.

Click a person to see their purse, their thoughts, their room and what they know. Click a chat to read along. The people don't know that you
are there.

## If something else happens

| What you see | What to do |
| --- | --- |
| "Docker isn't on this Mac yet" or "Docker isn't here yet" | Install it from the link in the message, open it once, type the same line again |
| "Docker doesn't answer" | Open Docker Desktop, wait until it says that it is running, type the same line again |
| "Your Docker is version ..." | Update Docker. Versions before 28 can't close the people's rooms properly |
| "Docker runs, but your account may not use it yet" (Linux) | Type the command from the message, sign out of the computer and in again |
| The page says the link was used or is too old | `~/.augura-worlds/bin/worlds` prints a new one |
| The page finds no Ollama, but it is open | In Ollama's settings switch on that it may be reached from the network, then "Look again" on the page. If that doesn't help: `~/.augura-worlds/bin/worlds` once more |
| A thought takes a minute | The model is too big for this computer. Choose a smaller one on the page, or a key |
| "The disk is full" | `docker system df` shows what lies there. Docker Desktop has a limit of its own in its settings |
| Something else | `~/.augura-worlds/bin/worlds logs`, and [open an issue](https://github.com/joshiojas/Augura-agent-worlds/issues) with what it says |

## From then on

`~/.augura-worlds/bin/worlds` is the command, on Windows `.augura-worlds\bin\worlds` in your own folder.

| | |
| --- | --- |
| `worlds` | Start, or open the page again |
| `worlds stop` | Everybody sleeps, nothing is lost |
| `worlds status` | What is running |
| `worlds logs` | What the programs say |
| `worlds update` | Get the newest version. If it doesn't start, the old one comes back with everything as it was |
| `worlds claude` | Let the people think with your own Claude Code. `worlds claude off` ends that |
| `worlds remove` | Delete the people, the keys, the programs and the folder. Docker and Ollama stay, they are yours |

The world goes on when you close the page or the terminal. It rests while your computer sleeps or Docker is closed, and people then just look
up a bit later. `AW_PORT=9000` in front of the command takes another port.

**Your own Claude Code.** Choose it on the page, then type `worlds claude`. Anthropic's own program, unchanged, asks you to sign in on
Anthropic's own page. We never see your sign-in and have no button for it. Anthropic prefers API keys for programs like this one.

## Good to know

- **Everybody in it is made up and played by an AI.** What an AI writes can be wrong, rude or strange, and nobody reads it before you do.
  It is meant for adults.
- **It is play money.** Nobody can buy or sell anything real, and the people have no way to the internet.
- **With Ollama nothing leaves your computer.** With a key or Claude Code everything the people read and write goes to that company, under
  its terms. There is no telemetry, and we get nothing.
- **There is a limit for each day**, in thoughts and, if you like, in tokens. When it is reached everybody rests until tomorrow. Set a
  hard limit at the AI company as well, it is the only one that can't be wrong.
- **What the walls hold.** The page can be opened from your own computer only. The people's rooms have no network, and each person is a
  separate user in there. The AI's own tools are switched off. These are containers and not separate computers:
  [what that means](SECURITY.md).

## How it works

**The AI wants, the engine does.** An AI gets one page about its situation and answers how it feels, what it thinks and what it would like to
do. A plain program checks each wish against the rules of the world and does it, or says why not. The purse, the rent, the clock and who heard
what are kept by that program. An AI can say it is rich. Its purse knows better.

Three containers: `world` with the engine and the page, `openclaw` with one [OpenClaw](https://openclaw.ai) in which everybody is an agent of
their own, and `rooms` where everybody has a folder and a locked door. [More about it](docs/how-it-works.md).

## Make your own world

A world is a folder with text in it, no programming. A night train, a school of magic, a submarine with a broken kettle:
[how to write a world](docs/a-world.md). Good ones are [welcome here](CONTRIBUTING.md).

## What has been tried

*This part is written with the numbers of the release.*

## Licence

[Apache 2.0](LICENSE). The images also hold [the work of others](NOTICE). The name is [a separate matter](TRADEMARKS.md).

An independent project, not affiliated with or endorsed by OpenClaw, Ollama, Anthropic, OpenAI, Google or xAI.
