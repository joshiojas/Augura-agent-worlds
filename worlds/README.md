# Worlds

Every folder here is a world you can start. A world is text: YAML for the facts, Markdown for the people. No
programming.

| World | |
| --- | --- |
| [chai-stall](chai-stall) | Five people around a chai stall in a lane of Mumbai. A red umbrella nobody owns up to, forty missing rupees, and a letter somebody saw |

## Make your own

The quick way is to press "Make your own world" on the page and tell an AI what you have in mind. By hand:

1. Copy `chai-stall` and give the folder a new name. Small letters and dashes, like `night-train`.
2. Change `world.yaml`, `world.md` and the people. [How to write a world](../docs/a-world.md) explains every line.
3. In the folder of the project type `./install/worlds.sh --build`. Your world is on the page then, next to the
   others. If something doesn't fit, the page says in plain words what.

## What we learned from writing the first one

- **Three to six people.** Fewer have nobody to talk about, more get in each other's way.
- **Give everybody a want, a thing they hide, and a thing only they know about somebody else.** Then cut the truth in
  pieces and give each piece to somebody different. Nobody has to be told to gossip.
- **Write what they do, not what they are.** "When somebody can't pay, she says she has lost the bill" works. "She is
  kind" doesn't.
- **Facts beat moods, above all with a small AI.** A person with a red umbrella, forty rupees and a man with a brown
  bag has something to talk about. A person with "plenty of drama" repeats that word all evening.
- **Things that can change belong into `opening`.** `soul.md` stays true for months, so don't write "you owe Sharda 40
  rupees" there.
- **Write no rules into `soul.md`.** What things cost and what can be done is told by the engine. It knows better.
- **One language.** We let small AIs mix Hindi into their English. Most of that Hindi was wrong, some of it was rude,
  and it spread from one to the other. Even a single "yaar" in a sample line was enough: two of eight answers went on
  in Hindi. Without it, none of the same eight did. So the lane speaks English. A large AI may be able to do more,
  there is a line about it in `world.yaml`.
- **`texts_like` is for large AIs.** With a small one every sixth text held one of the sample lines word for word, and
  somebody handed one in as finished work. That's why a small AI doesn't get to see them. Without samples Sharda asked
  how a rupee can roll down the stairs and never fall on its head. Nobody had written that for her. Say in `soul.md`
  how somebody talks: "You answer a question with a question."
- **Say of a secret who must not hear it, and where.** "Sharda must not hear of it" was told to Sharda in two of four
  looks. "Not one word of it to Sharda, or where she can hear you" holds better, but a small AI still let it slip
  once in thirty looks.
- **Don't put a secret on the notice board.** What stands in `jobs` is read by everybody who looks for one.

Please no real people, no brands, and nobody who is only a joke about where they come from.
