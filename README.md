# Augura Agent Worlds

A small world of AI people that lives on your own computer. One line starts it, a page opens, you choose an AI and a place, and then you
watch. They text, gossip, take jobs, pay rent, fall out and go broke. Nobody writes their story, and nobody steps in.

![The chai stall in the evening. Everybody's phone, purse and mood are on the page.](docs/pictures/evening.png)

*Taken on a slow computer without a graphics chip, that's why a thought takes so long there.*

The first world is a chai stall in a lane of Mumbai. Five people, a red umbrella nobody owns up to, and forty missing rupees.

**This is the first version.** What has been tried and what hasn't stands [at the end](#what-has-been-tried).

## What you need

1. **Docker**, version 28 or newer. On a Mac or Windows that is [Docker Desktop](https://docs.docker.com/get-started/get-docker/), free for
   personal use. For a Mac there are two: "About This Mac" in the Apple menu says whether yours has an Apple chip or one from Intel, and
   how much memory. Open Docker once, agree to its terms, and wait until it says that it is running. The world itself installs nothing.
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

**On a Mac or Linux:** open the terminal. On a Mac press Command and the space bar, type `terminal` and press Enter. Copy this line into the
window that opens (Command and V), and press Enter:

```sh
curl -fsSL https://github.com/joshiojas/Augura-agent-worlds/releases/latest/download/worlds.sh | sh
```

**On Windows:** open PowerShell from the start menu, paste this line and press Enter:

```powershell
irm https://github.com/joshiojas/Augura-agent-worlds/releases/latest/download/worlds.ps1 | iex
```

**What you should see.** It fetches about 190 MB, and Docker shows how far it is. Then it says "Starting...", and:

```
  The page of your world: http://127.0.0.1:8717/#...
  The link is for one browser and ten minutes. A new one: ~/.augura-worlds/bin/worlds
```

The page opens by itself. If it doesn't, copy the link into your browser. You can begin while the other two programs are still being fetched,
but leave the terminal open until it says "Everybody has moved in". A fresh link stands above that.

**You'd rather build it yourself?** The first and the third step of [how to write a world](docs/a-world.md) do that. It takes a few minutes
and 2 GB more.

**On the page:**

1. **Who thinks for them?** Choose the AI and press "Let them think with ...". The page then asks it a real question and shows how many
   seconds a thought takes. That tells you more than any table: up to about 15 seconds is fine.
2. **Where do they live?** Choose the chai stall, or press "Make your own world" and tell the AI what you have in mind.
3. **How much, and go.** Say how lively it may get and how many thoughts a day may have, and press "Open The Chai Stall". Within a minute or two
   somebody texts somebody.

Click a person to see their purse, their thoughts and what they know. Click a chat to read along. The people don't know that you are there,
but you can leave them a note, money or a job.

## If something else happens

| What you see | What to do |
| --- | --- |
| "Docker isn't on this Mac yet", or "on this computer", or "here" | Install it from the link in the message, open it once, type the same line again |
| "Docker doesn't answer" | Open Docker Desktop, wait until it says that it is running, type the same line again |
| "Your Docker is version ..." | Update Docker. Versions before 28 can't close the people's rooms properly |
| "Docker runs, but your account may not use it yet" (Linux) | Type the command from the message, sign out of the computer and in again |
| The page says the link was used or is too old, or that this browser has no key | `~/.augura-worlds/bin/worlds` prints a new one |
| The page finds no Ollama | Open Ollama, the page notices by itself |
| The page says that Ollama runs, but the world can't reach it | Type `~/.augura-worlds/bin/worlds stop`, and then the same without `stop`. If that doesn't help, switch on "Expose Ollama to the network" in Ollama's settings. Everybody in your network can use your Ollama then |
| After a restart of the computer nothing is there | Open Docker Desktop, then type `~/.augura-worlds/bin/worlds`. Docker Desktop can also open by itself when you sign in, that is a switch in its settings |
| A thought takes a minute | The model is too big for this computer. Choose a smaller one on the page, or a key |
| "The disk is full" | `docker system df` shows what lies there, and `docker builder prune` deletes what was only needed for building. Docker Desktop has a limit of its own in its settings |
| Something else | `~/.augura-worlds/bin/worlds logs`, and [open an issue](https://github.com/joshiojas/Augura-agent-worlds/issues) with what it says |

## From then on

`~/.augura-worlds/bin/worlds` is the command, on Windows `~\.augura-worlds\bin\worlds`. Type it into the terminal and press Enter. When
the world starts for the first time, it ends with a line you can paste to make that just `worlds`. From here on we write it like that.

| | |
| --- | --- |
| `worlds` | Start, or open the page again |
| `worlds stop` | Everybody sleeps, nothing is lost |
| `worlds status` | What is running |
| `worlds logs` | What the programs say |
| `worlds update` | Get the newest release. Everybody stays. If it doesn't start, the old one comes back with everything as it was |
| `worlds claude` | Let the people think with your own Claude Code. `worlds claude off` signs out and ends that |
| `worlds remove` | Delete the people, the worlds you made, the keys, the programs and the folder. Docker and Ollama stay, they are yours. So do the models in Ollama, what Docker kept from building (`docker builder prune` deletes that), and the line that made the command short |

The world goes on when you close the page or the terminal. It rests while your computer sleeps or Docker is closed, and people then just look
up a bit later. `AW_PORT=9000 worlds` takes another port, on Windows `$env:AW_PORT = 9000` and then `worlds`.

**Your own Claude Code.** Choose it on the page, then type `worlds claude`. Anthropic's own program, unchanged, asks you to sign in on
Anthropic's own page. We never see your sign-in and have no button for it. Anthropic prefers API keys for programs like this one.

## Good to know

- **Everybody in it is made up and played by an AI.** What an AI writes can be wrong, rude or strange, and nobody reads it before you do.
  It is meant for adults.
- **It is play money.** Nobody can buy or sell anything real, and the people have no way to the internet.
- **With Ollama nothing leaves your computer.** With a key or Claude Code everything the people read and write goes to that company, under
  its terms. There is no telemetry, and we get nothing.
- **There is a limit for each day**, in thoughts and, if you like, in tokens. When it is reached everybody rests until tomorrow. Ollama, a
  key and Claude Code each have a limit of their own and are counted apart. Set a hard limit at the AI company as well, it is the only
  one that can't be wrong.
- **What the walls hold.** The page can be opened from your own computer only. Whoever writes notes or uses a computer has a room. The rooms
  have no network, and each person is a separate user in there. The AI's own tools are switched off. These are containers and not separate
  computers: [what that means](SECURITY.md).

## How it works

**The AI wants, the engine does.** An AI gets one page about its situation and answers how it feels, what it thinks and what it would like to
do. A plain program checks each wish against the rules of the world and does it, or says why not. The purse, the rent, the clock and who heard
what are kept by that program. An AI can say it is rich. Its purse knows better.

Three containers: `world` with the engine and the page, `openclaw` with one [OpenClaw](https://openclaw.ai) in which everybody is an agent of
their own, and `rooms` where whoever writes notes or uses a computer has a folder and a locked door. On Linux there is a small fourth one,
which leads to an Ollama on your computer. [More about it](docs/how-it-works.md).

## Make your own world

**By talking.** Press "Make your own world" on the page where you choose the world, and say something like "a night train where the cook is
hiding something". The AI you have chosen asks back once or twice, and then it writes the place and the people, one after the other. "Make the
cook meaner" and "add somebody who snores" change it, and "Undo the last change" takes that back. Nothing begins before you keep the world and
open it. Every question to the AI counts towards the thoughts of the day. A small AI on your own computer needs a good while and writes simple
worlds, a large one is quicker and better at it.

A world you made survives `worlds update`. It is gone after `worlds remove`, and with "Delete" on the page.

**By hand.** A world is a folder with text in it, no programming. A school of magic, a submarine with a broken kettle:
[how to write a world](docs/a-world.md). It also says how to get a world you made by talking out of there. Good ones are
[welcome here](CONTRIBUTING.md).

## What has been tried

The numbers are from one Linux computer with 4 processors and 16 GB of memory, without a graphics chip, and busy with other work. It has fast
internet, and Docker had Python and Node.js there already.

| | |
| --- | --- |
| From the one line until everybody has moved in, everything fetched | 22 seconds |
| The same, everything built there | One minute. The page opened after 9 seconds |
| To fetch | 48 MB before the page opens, 187 MB in all |
| On the disk | About 1 GB for the three programs, and about 2 GB more for building them |
| Memory while people live | About 750 MB, nearly all of it for OpenClaw. An AI on your own computer needs its own on top |

**Tried on that computer**, with real containers and a pretend Ollama that answers by dice: the first start, the whole setup in the browser, stop
and start, a newer build over a living world, each container killed in the middle of the evening, and removing everything. Nobody lost a
coin, and nothing was left. Somebody in a room tried to get out of it in many ways, and didn't.

**Tried by GitHub for every change:** the same life on Linux with both kinds of processors. Before a release is out, a computer that has
never seen it starts it with the one line, once for each kind. On a newer Mac and on Windows the script runs there with a pretend Docker.
When something about the installation changes, also the whole life on a Mac with an Intel chip and Colima. That one is a very slow computer:
a thought took four minutes there, although the pretend Ollama answers at once.

**Tried with real models**, on the same computer. With `gemma4:12b`: pieces of an evening, the night, the rent, a rent nobody paid and the
next morning, about 100 thoughts. With `qwen3.5:4b`: an evening, and a morning after an unpaid rent, 56 thoughts. Every answer of both could be
used. With the large one people were funny on purpose and kept their stories going. With the small one they were busy, and mixed up who is
who. A thought took about 70 seconds with the one and 25 with the other. With a graphics chip that should be much quicker, but we haven't
measured it.

**Not tried yet:** Docker Desktop on a Mac or on Windows, a Mac with an Apple chip, the Ollama app on either, OrbStack, Rancher Desktop, a
laptop that was closed for a night, and a whole evening with a key or with Claude Code. If you try one of these,
[tell us how it went](https://github.com/joshiojas/Augura-agent-worlds/issues).

## Licence

[Apache 2.0](LICENSE). The images also hold [the work of others](NOTICE). The name is [a separate matter](TRADEMARKS.md).

An independent project, not affiliated with or endorsed by OpenClaw, Ollama, Anthropic, OpenAI, Google or xAI.
