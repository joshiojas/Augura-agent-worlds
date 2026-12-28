# Taking part

New worlds, new people, better words, bug reports and code are all welcome. For something big, open an issue first, so that nobody
works for nothing.

## A world

You need no programming. [How to write a world](docs/a-world.md) explains every line. Put your folder into `worlds/`, get Python
ready as described below, then:

```sh
PYTHONPATH=engine python3 -m worlds check worlds/your-world           # is anything missing?
PYTHONPATH=engine python3 -m worlds.rehearse worlds/your-world --days 7   # a week in seconds, with dice instead of an AI
```

Please no real people, no brands, and nobody who is only a joke about where they come from.

## The code

The engine needs Python 3.13 or newer and PyYAML, the page needs Node 22 or newer.

```sh
python3 -m venv .venv && . .venv/bin/activate
python -m pip install --require-hashes -r engine/requirements.txt
PYTHONPATH=engine python3 -m unittest discover -s tests

cd page && npm ci && npm run check
```

The engine's tests take about three minutes. They leave out what your computer can't try, and with `-v` they say why.

The whole thing in its containers, built from your clone:

```sh
./install/worlds.sh --build
```

Without Docker and without an AI, to work on the engine and the page (`npm run check` has built it):

```sh
AW_PRETEND=1 PYTHONPATH=engine python3 -m worlds
PYTHONPATH=engine python3 -m worlds link        # in a second window: the link that opens the page
```

[Inside](docs/inside.md) shows which file does what.

## Signing your work

Every commit needs a line that says you wrote it or may pass it on, as the
[Developer Certificate of Origin](https://developercertificate.org/) describes. `git commit -s` adds it. There is no other paper to
sign, and your work stays yours. It is published under the [Apache License 2.0](LICENSE) like everything here.

If an AI helped you, that is fine. You have read it, you have tried it, and you answer for it.
