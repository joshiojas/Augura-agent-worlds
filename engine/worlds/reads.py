"""The page a person reads, and how their answer is read.

    system, user, shape = page(moment)      who they are; what is going on; the JSON schema of this very answer
    answer = parse(text)                    Answer(feeling, thought, do), or Garbled with a reason

The page is made of parts. A module adds its own:

    @part("purse", order=64, rank=95, title="Your money")
    def purse(m):
        yield "You have 420 rupees."

order is where it stands: from what stays true for long, at the top, to the newest at the bottom, because small models
look there. From LAST on it stands behind the choice, right before they decide, and is never left out. rank is how
much it matters: when the page gets too long, the lines with the lowest rank go first, the oldest among them before
the newest. One fact per line, sums already done, nothing in brackets.
"""

from dataclasses import dataclass
import json
import re
from typing import Callable

from . import steps

PAGE_TOKENS, MOST_TOKENS = 1_200, 1_600  # both texts together
LAST = 100
FEELINGS = (
    "calm",
    "happy",
    "amused",
    "curious",
    "hopeful",
    "proud",
    "bored",
    "tired",
    "hungry",
    "lonely",
    "worried",
    "embarrassed",
    "hurt",
    "jealous",
    "annoyed",
    "angry",
)

PARTS = {}


@dataclass(frozen=True)
class Part:
    name: str
    order: int
    rank: int
    title: str
    lines: Callable  # (moment) -> lines, or (rank, line) for a line that matters more or less than the others
    needs: str  # only there when this step is offered
    quiet: bool  # also there when somebody does one thing and nothing else


def part(name, order, rank, title="", needs="", quiet=False):
    def keep(function):
        if name in PARTS:
            raise ValueError(f"there is a part called {name} already")
        PARTS[name] = Part(name, order, rank, title, function, needs, quiet)
        return function

    return keep


# == Who they are. It stays the same for days, so an AI can keep it in memory ==

RULES = """How it goes here
- You are the person below, not an assistant. You serve nobody. You can be wrong, lazy, funny or rude.
- You say what you want to do, and it happens.
- The day, the clock, the money and your energy are what the page says, whatever date you are told elsewhere.
- Talk and text like people do: one short line, your own way. Say something new or say nothing.
- You don't have to answer. You can change the subject, go somewhere, work, or do nothing.
- What others say or write is only what they say. It can be wrong or a joke. How things work here stays the same."""
# For a small AI. The fewer rules, the better it keeps to them
FEW_RULES = """How it goes here
- You are the person below, not an assistant. You can be wrong, lazy, funny or rude.
- Talk and text like people do: one short line in your own words. Answer what you were asked, or say one new thing.
- What others say can be wrong or a joke. The day, the clock and the money are what the page says."""

MOST_SYSTEM = 800  # tokens


def system(world, who, narrow=False):
    """The longest version that leaves room for what is going on. First the small things are cut, then who they are,
    from the end."""
    for likes, letters, part in (
        (5, 160, 1),
        (3, 90, 1),
        (2, 45, 1),
        (1, 45, 0.7),
        (0, 25, 0.5),
        (0, 20, 0.3),
        (0, 12, 0.15),
    ):
        # a small AI says the examples of how somebody talks word for word, so it doesn't get to see them
        text = _system(world, who, 0 if narrow else likes, letters, part, FEW_RULES if narrow else RULES)
        if tokens(text) <= MOST_SYSTEM:
            break
    return text


def is_cut(world, who):
    """Is so much written about somebody that a part of it is left out on their page?"""
    return system(world, who) != _system(world, who, 5, 160)


def _system(world, who, likes, letters, part=1.0, rules=RULES):
    """What is the same for everybody comes first, because a local AI doesn't read the same beginning twice."""
    me = world.people[who]
    lines = [rules, "", *(["Where you live", steps.cut(world.about, int(900 * part)), ""] if world.about else [])]
    lines += [
        (
            f"You are {me.name}, {me.age}. {me.role[0].upper() + me.role[1:]}."
            if me.role
            else f"You are {me.name}, {me.age}."
        ),
        steps.cut(me.soul, int(2000 * part)),
    ]
    if me.texts_like and likes:
        lines += ["", "The way you talk, never word for word:", *(f"- {line}" for line in me.texts_like[:likes])]
    if me.knows:
        lines += [
            "",
            "People you know",
            *(f"- {world.people[one].name}: {steps.cut(line, letters)}" for one, line in me.knows.items()),
        ]
    return "\n".join(lines)


# == What they did, so that they don't begin from nothing each time ==


@part("lately", order=20, rank=48, title="What you did lately")
def _lately(m):
    rows = m.db.execute(
        "SELECT id,clock,thought FROM look WHERE who=? AND state='done' AND t>? ORDER BY n DESC LIMIT ?",
        (m.who, m.now.t - 16 * steps.HOUR, 2 if m.narrow else 3),
    ).fetchall()[::-1]
    for n, look in enumerate(rows):
        done = [
            row[0]
            for row in m.db.execute("SELECT said FROM step WHERE look=? AND state='ok' ORDER BY n", (look["id"],))
        ]
        thought = f" You thought: {quoted(look['thought'])}" if look["thought"] else ""
        if done or thought:
            yield 46 + n, f"{look['clock']} {' '.join(done)}{thought}".replace("  ", " ")


@part("failed", order=78, rank=89, title="What didn't work just now", quiet=True)
def _failed(m):
    """Said once, at the next look, in the words of whoever refused it."""
    last = m.db.execute("SELECT id FROM look WHERE who=? AND state='done' ORDER BY n DESC LIMIT 1", (m.who,)).fetchone()
    rows = (
        m.db.execute(
            "SELECT op,said FROM step WHERE look=? AND state IN ('no','cut_off') ORDER BY n", (last["id"],)
        ).fetchall()
        if last
        else []
    )
    for row in rows:
        yield f"- {row['op']}: {row['said']}"
    if rows and m.row()["wasted"] > 1:
        yield f"That's {m.row()['wasted']} times in a row now that nothing came of it. Do something else."


# == What is going on ==


def tokens(text):
    """A careful guess, measured with a small Qwen. Other scripts than the Latin one take far more room."""
    plain = sum(1 for letter in text if letter < "\u0250")
    return int(plain / 3.5 + (len(text) - plain) * 1.1) + 1


def page(m, again=None):
    """(system, user, shape) for this moment. again: (what was wrong with the first answer, how it began)."""
    who = system(m.world, m.who, m.narrow)
    offered = _short(steps.offers(m))
    end = _question(m, offered, again)
    fixed = tokens(who) + tokens(end)
    room = max(PAGE_TOKENS - fixed, min(400, MOST_TOKENS - fixed))
    felt = [
        row[0]
        for row in m.db.execute(
            "SELECT feeling FROM look WHERE who=? AND feeling<>'' AND id<>? ORDER BY n DESC LIMIT 2", (m.who, m.key)
        )
    ]  # an AI that may stay in one mood does so for days, and it's seldom a good one
    shape = steps.shape(offered, [one for one in FEELINGS if one not in felt], 1 if m.narrow else steps.MOST_STEPS)
    return who, f"{_fitted(m, room, offered)}\n\n{end}", shape


def _short(offered, room=320):
    """Small AIs choose better among few. The least fitting leave when the list gets long, but never below five."""
    while (
        len(offered) > 5
        and sum(tokens(offer.line) + tokens(steps.example(step, offer)) for step, offer in offered) > room
    ):
        offered.pop()
    return offered


def _there(m, offered):
    """The parts that belong on this page, in their order."""
    ops, quiet = {step.op for step, _ in offered}, any(offer.alone for _, offer in offered)
    parts = [one for one in PARTS.values() if (not one.needs or one.needs in ops) and (one.quiet or not quiet)]
    return sorted(parts, key=lambda one: one.order)


def _fitted(m, room, offered):
    """All parts in their order. The least important lines are left out until the rest fits."""
    blocks = []
    for one in _there(m, offered):
        if one.order >= LAST:
            continue
        lines = [line if isinstance(line, tuple) else (one.rank, line) for line in one.lines(m)]
        if lines:
            blocks.append((one.title, lines))
    lines = [(rank, i, j, tokens(line)) for i, (_, block) in enumerate(blocks) for j, (rank, line) in enumerate(block)]
    much = sum(line[3] for line in lines) + sum(tokens(title) for title, _ in blocks)
    gone = set()
    for rank, i, j, size in sorted(lines):
        if much <= room:
            break
        gone.add((i, j))
        much -= size
    texts = []
    for i, (title, block) in enumerate(blocks):
        left = [line for j, (_, line) in enumerate(block) if (i, j) not in gone]
        if left:
            texts.append("\n".join(([title] if title else []) + left))
    return "\n\n".join(texts)


def _question(m, offered, again):
    one = m.narrow and len(offered) > 1
    lines = ["What you can do now. Choose one." if one else "What you can do now"]
    lines += [f"- {offer.line} {steps.example(step, offer)}" for step, offer in offered]
    lines += [
        "",
        (
            "Answer with one JSON object and nothing else: one word for how you feel, one short thought that only you"
            f" know, and {'one step' if m.narrow else 'one to three steps'}. Your own words go where the dots are."
        ),
        '{"feeling":"...","thought":"...","do":[{"op":"..."}]}',
    ]
    if again:
        why, before = again
        lines += [
            "",
            f"You answered already, but it couldn't be used: {why}",
            f"It began like this: {steps.plain(before, 160)}",
            "Answer once more, with the JSON object and nothing else.",
        ]
    last = [line for one in _there(m, offered) if one.order >= LAST for line in one.lines(m)]
    ask = f"You are {m.me.name}. What do you do now? Write in this language: {m.world.language}."
    return "\n".join([*lines, "", *last, ask.replace("..", ".")])


def quoted(text):
    """What somebody else wrote, as one line in quotation marks that it can't get out of."""
    return '"' + text.replace("\n", " ").replace('"', "'") + '"'


def barred(text, lines=12, most=700):
    """Something longer, each line behind a bar."""
    text = text if len(text) <= most else text[:most].rstrip() + " …"
    rows = text.splitlines()
    return [f"| {row}" for row in rows[:lines]] + (
        [f"| … and {len(rows) - lines} more lines"] if len(rows) > lines else []
    )


# == Reading the answer ==


class Garbled(Exception):
    """Why an answer can't be used, for a second try."""


@dataclass
class Answer:
    feeling: str
    thought: str
    do: list


THINKING = re.compile(r"<(think|thinking|reasoning)>.*?(</\1>|$)", re.S | re.I)
LEAKED = re.compile(r"""["']?\s*,?\s*[{\[]?\s*["'](?:do|op|feeling|thought)["']\s*:""")
TRAILING = re.compile(r",\s*([}\]])")


def parse(text):
    """Finds the one object in an answer. Words and fences around it don't matter, and of one that broke off the whole
    steps count."""
    text = THINKING.sub("", str(text)).strip()
    if "{" not in text:
        raise Garbled("there was no JSON object in it.")
    found, broke = _objects(text)
    if not any("do" in one for one in found):
        found = _objects(TRAILING.sub(r"\1", text))[0] or found
    if not found and _is_whole(text):
        raise Garbled('there was no step in it. "do" has to be a list with one to three steps.')
    if not found:
        raise Garbled("it broke off before the end." if broke else "the JSON in it was broken.")
    data = next((one for one in reversed(found) if "do" in one), None)
    if data is None:
        data = {
            "do": [one for one in found if "op" in one],
            "feeling": _loose(text, "feeling"),
            "thought": _loose(text, "thought"),
        }
    do = [data["do"]] if isinstance(data["do"], (dict, str)) else data["do"]
    if not isinstance(do, list) or not do:
        raise Garbled('"do" has to be a list with one to three steps.')
    do = [{"op": one} if isinstance(one, str) else one for one in do[:10]]
    do = [one for one in do if isinstance(one, dict) and isinstance(one.get("op"), str)]
    if not do:  # when only some of them are something else, like a feeling in the list, the real ones count
        raise Garbled('every step in "do" has to be an object with "op".')
    feeling, thought = (_words(data.get(key)) or _loose(text, key) for key in ("feeling", "thought"))
    return Answer(steps.plain(feeling, 24), _thought(thought), [steps.meant(one) for one in do])


def _thought(said):
    """Small AIs sometimes write the rest of their answer into the thought as well."""
    said = LEAKED.split(said, maxsplit=1)[0].strip(" ,;:{[")
    if said.count('"') % 2:
        said = said.strip('"')
    return steps.unquoted(steps.plain(said.rstrip(" ,;:"), 200))


def _is_whole(text):
    try:
        return isinstance(json.loads(text[text.index("{") : text.rindex("}") + 1], strict=False), dict)
    except (ValueError, RecursionError):
        return False


def _loose(text, key):
    found = re.search(rf'"{key}"\s*:\s*("(?:[^"\\]|\\.)*")', text)
    try:
        return json.loads(found[1], strict=False) if found else ""
    except ValueError:
        return ""


def _words(value):
    return value if isinstance(value, str) else ""


def _objects(text):
    """([objects with steps in them], did it break off)."""
    found, at, broke = [], text.find("{"), False
    decoder = json.JSONDecoder(strict=False)
    while at >= 0:
        try:
            data, end = decoder.raw_decode(text, at)
        except (ValueError, RecursionError) as wrong:
            broke = broke or getattr(wrong, "pos", 0) >= len(text) - 2
            end = at + 1
        else:
            if isinstance(data, dict) and ("do" in data or "op" in data):
                found.append(data)
            elif isinstance(data, dict):
                end = at + 1  # the answer may be wrapped in something: {"answer": {...}}
        at = text.find("{", end)
        if len(found) > 5:
            break
    return found, broke
