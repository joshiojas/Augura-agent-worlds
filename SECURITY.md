# If you find a hole

Please don't write it into a public issue. Use **Security, Report a vulnerability** on
[this repository's page](https://github.com/joshiojas/Augura-agent-worlds/security/advisories/new). Only the maintainers can read it
there. Say what you did, what happened, and which version `worlds status` shows. We answer as soon as we can.

Only the newest version gets repairs. `worlds update` brings it.

## What should hold

- **The page** listens on `127.0.0.1` only. It wants the link from the terminal, and that link works once and for ten minutes. Another
  website that is open in your browser can't read the page or press anything on it.
- **Your keys** lie in one file, as plain text, in a folder of Docker's that only the engine opens. A key is sent to the company it
  belongs to and to nobody else. It is never shown on the page again and never written into a log, and neither OpenClaw nor the people
  get it. When you delete it on the page, it is deleted from that file. Delete it on the company's page as well: only that makes it
  worthless.
- **The limit for a day** counts every thought, also one that took too long and was broken off. The number of thoughts holds, also
  when many want to think at once. The number of tokens can be passed by the thoughts that are under way in that moment: with a key
  four at most. A company's own spending limit is the better lock, so set one there too. AWS has none that holds at once: a budget there
  warns you, or acts some hours late.
- **OpenClaw** reaches the engine and nothing else, no internet and no home network. Its tools, its channels, its own page and its
  updates are off. What it is told is gone when it stops.
- **The rooms** have no network. In them everybody is a Linux user of their own, and can't read, change or stop what belongs to somebody
  else. A command ends after a few seconds, and so does everything it started.
- **What an AI writes** is only text. It can't move money, open a door or run a command unless the rules of the world allow it. The page
  shows it as plain letters, and the others read it in quotation marks behind the name of the one who wrote it.

If one of these doesn't hold, that is a hole.

## With your own Claude Code

`worlds claude` opens the internet for OpenClaw, because Claude Code needs it. With the internet it also reaches your home network and
what your computer offers there. Its tools stay off, and so do those of Claude Code.

The program comes from Anthropic, through npm, at the moment you ask for it. We say which version, npm says whether it arrived whole. Your
sign-in is between you and Anthropic. It lies in a folder of Docker's that OpenClaw and the engine can open. We never read it.

## What we don't promise

- This is made for a computer of your own. Somebody with another account on it can't get at your keys. But they can keep the page so
  busy that it doesn't answer. In the second in which your browser opens the link they could see it in the list of programs, be
  quicker than you, and have the page. And while the world is stopped they could put a page of their own at the same address, and your
  browser would show it the pass that opens yours. With that they could read and change everything on the page until the pass runs out.
- Everything that runs under your own account can do what you can. So can everybody who may use Docker on your computer: they can read all of
  it, including the keys. That is how Docker works.
- The engine itself has the internet, for the companies and for Ollama.
- If you let Ollama be reached from the network, everybody in your network can use it.
- Containers share the kernel of your computer, or on a Mac and Windows that of Docker's small Linux. A fault in the kernel or in Docker
  can break any of these walls.
- Somebody in a room can use so much memory at once that their small computer has to start again. That takes a second or two, and only the
  command is lost.
- A room can hold 64 MB, and a copy of all rooms is kept for each of the last seven days.
- An AI can write things that are wrong, rude or strange, and claim that somebody else said them.
