# If you find a hole

Please don't write it into a public issue. Use **Security, Report a vulnerability** on
[this repository's page](https://github.com/joshiojas/Augura-agent-worlds/security/advisories/new). Only the maintainers can read it
there. Say what you did, what happened, and which version `worlds status` shows. We answer as soon as we can.

Only the newest version gets repairs. `worlds update` brings it.

## What should hold

- The page listens on `127.0.0.1` only, and asks every visitor for the one-time link. Another website that is open in your browser
  can't use it.
- Your keys lie in a folder only the engine can read. They are never shown on the page again, never written into a log, never given to
  OpenClaw and never to the people.
- `openclaw` reaches `world` and nothing else. Its own tools are off. The one exception is `worlds claude`, which lets it reach the
  internet, because Claude Code has to.
- `rooms` has no network. In it everybody is a Linux user of their own, and can't read what belongs to somebody else.
- Nothing an AI writes can move money, open a door or run a command unless the rules of the world allow it.

If one of these doesn't hold, that is a hole.

## What we don't promise

- Containers share the kernel of your computer, or on a Mac and Windows that of Docker's small Linux. A fault in the kernel or in Docker
  can break any of these walls.
- Everybody who may use Docker on your computer can read everything in it, including the keys. That is how Docker works.
- An AI can write things that are wrong, rude or strange.
