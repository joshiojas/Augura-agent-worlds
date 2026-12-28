# For coding agents

## Somebody asked you to install or start this

Follow [README.md](README.md), from "What you need" on, step by step. It is the only place where the installation is described. It
says what you should see after each step, and what to do if you see something else.

- **Never ask for a password, an API key or a sign-in code in the chat, and never type one in for them.** Keys belong into the setup
  page, which the person opens in their own browser. For Claude Code they sign in themselves.
- The line that starts everything runs for some minutes the first time. Run it in the background and read along what it prints. Don't
  cut it off, and don't start it twice.
- It prints the link to the page long before it has finished, and a fresh one at the end. Give the first one to the person as soon as it is
  there. It works once, for ten minutes. If their browser has opened the page by itself, it is used up.
  `~/.augura-worlds/bin/worlds` prints a new one.
- Choosing the AI and the world is for the person to do, on the page. Don't choose for them.
- `~/.augura-worlds/bin/worlds status` tells you what is running, `logs` what went wrong.
- Don't delete anything and don't run `remove` unless they ask for it. It deletes the people and all they own.
- If it doesn't work, show them the message as it stands there and the matching line of the README's table. Don't work around it by
  opening ports, giving containers more rights or switching off checks.

## You are changing the code

Read [how it works](docs/how-it-works.md), then [inside](docs/inside.md). [CONTRIBUTING.md](CONTRIBUTING.md) has the commands.

Rules that hold everywhere:

1. The AI wants, the engine does. Nothing an AI writes is carried out without the engine checking it against the rules of the world.
2. Every coin goes through `store.record()`, every write through `store.write()`, and a step happens once, also if the program is
   killed in between.
3. A key never appears in a log, a message, a picture of the state or a file other than `keys.json`.
4. OpenClaw's own tools stay off, `rooms` has no network, and the page listens on `127.0.0.1` only.
5. Everything the watcher or a person reads is plain English in full sentences. It says what happened and what to do next.
6. A change comes with a test that fails without it.
