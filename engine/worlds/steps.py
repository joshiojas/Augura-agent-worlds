"""The registers, and what everything in them works with.

Four tables, to which a module adds its own when it is imported. The parts of the page are a fifth, in reads.py, and
what the watcher can do a sixth, in asks.py.

    STEPS        what a person can do                       add(Step(...))
    WAKES        why somebody looks up                      add(Wake(...))
    ACTIVITIES   what somebody is in the middle of          add(Activity(...))
    DAILY        what the clock does once a day             add(Daily(...))

Everything that happens gets a Moment: the open transaction, the world, the time, and whose turn it is.
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import json
import random
import re
from typing import Callable
import unicodedata
from zoneinfo import ZoneInfo

from . import log, where
from .store import no_room

MOST_STEPS = 3  # in one answer
MOST_OFFERED = 8  # shown at a time
PRESSING = 84  # an offer of this weight can't wait
NEARLY = 6  # and one that is so much lighter can wait after all
CALM = 3  # so many things a small AI chooses from when nothing presses
MINUTE, HOUR = 60_000, 3_600_000


class No(Exception):
    """Why something can't be done, in words the person can read."""


# == Time ==


@dataclass(frozen=True)
class When:
    """One moment. `at` is the real clock, `t` the world's own, both in milliseconds since 1970."""

    at: int
    t: int
    local: datetime  # t, read in the world's time zone
    day: int  # the first day is 1

    @property
    def clock(self):
        return f"{self.local:%H:%M}"

    @property
    def minute(self):
        return self.local.hour * 60 + self.local.minute

    @property
    def date(self):
        return f"{self.local:%Y-%m-%d}"

    @property
    def weekday(self):
        return ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")[self.local.weekday()]


def zone_of(name):
    """The time zone, or UTC when this computer doesn't know the name."""
    try:
        return ZoneInfo(name)
    except (OSError, ValueError, TypeError):
        return timezone.utc


def when(at, t, zone, first_date):
    """zone is what zone_of() gave, first_date the world's first day as "2026-05-04"."""
    local = datetime.fromtimestamp(t / 1000, zone)
    return When(at, t, local, (local.date() - datetime.fromisoformat(first_date).date()).days + 1)


def next_time(now, minute, zone):
    """The next moment at which a clock on the wall shows this minute of the day, in the world's milliseconds."""
    for days in (0, 1, 2):
        date = now.local.date() + timedelta(days=days)
        t = int(datetime(date.year, date.month, date.day, minute // 60, minute % 60, tzinfo=zone).timestamp() * 1000)
        if t > now.t:
            return t
    raise ValueError("no such minute")


def hhmm(minute):
    return f"{minute // 60 % 24:02d}:{minute % 60:02d}"


# == One moment ==


class Moment:
    """Handed to every function in the registers. Whatever it writes belongs to one transaction."""

    def __init__(self, db, world, now, zone, who=None, key="", rooms=True, narrow=False):
        self.db, self.world, self.now, self.zone, self.who, self.key = db, world, now, zone, who, key
        self.rooms = rooms  # are there rooms for files and commands
        self.narrow = narrow  # does a small AI think here, which needs a short page and few things to choose from
        self.shows = ""  # set by a step whose result is long: a note, an output

    def of(self, who):
        """The same moment from somebody else's side."""
        return Moment(self.db, self.world, self.now, self.zone, who, self.key, self.rooms, self.narrow)

    @property
    def me(self):
        return self.world.people[self.who]

    def row(self, who=None):
        return self.db.execute("SELECT * FROM person WHERE id=?", (who or self.who,)).fetchone()

    def name(self, who):
        return self.world.people[who].name

    def clock(self, t):
        """What the clock on the wall showed at some other moment."""
        return f"{datetime.fromtimestamp(t / 1000, self.zone):%H:%M}"

    def chance(self, about):
        """Dice that fall the same way for the same thing, so that a restart changes nothing."""
        return random.Random(f"{self.world.id}|{about}")

    def event(self, kind, words, who=None, to=None, place=None, said=None):
        """One line for the watcher."""
        return self.db.execute(
            "INSERT INTO event(at,t,clock,kind,who,to_whom,place,words,said) VALUES(?,?,?,?,?,?,?,?,?)",
            (self.now.at, self.now.t, self.now.clock, kind, who, to, place, words, said),
        ).lastrowid

    def tell(self, who, kind, words, said=None, by=None):
        """One line for somebody's next look: what they saw, heard, or what happened to them."""
        self.db.execute(
            "INSERT INTO news(who,at,t,kind,words,said,by) VALUES(?,?,?,?,?,?,?)",
            (who, self.now.at, self.now.t, kind, words, said, by),
        )

    def wake(self, who, reason, seconds=0, ref=""):
        """Has somebody look up. The earlier time wins when they were to be woken for the same thing already. But if
        they are thinking right now, that one has done its work, and this is about something new."""
        if reason not in WAKES:
            raise KeyError(reason)
        self.db.execute(
            "INSERT INTO wake(who,reason,ref,due) VALUES(?,?,?,?) ON CONFLICT DO UPDATE SET due=CASE WHEN due<="
            "(SELECT t FROM look WHERE who=excluded.who AND state IN ('asking','answered')) THEN excluded.due"
            " ELSE min(due,excluded.due) END",
            (who, reason, ref, self.now.t + int(seconds * 1000)),
        )

    def begin(self, activity, until=None, **detail):
        """Something that takes time. What they were doing before is over with that."""
        self.finish(cut=True)
        self._be(activity, until, detail)

    def finish(self, cut=False):
        """What they were doing is over, now, also when over() breaks. cut: before its time."""
        row = self.row()
        self.db.execute("SAVEPOINT over")
        try:
            ACTIVITIES[row["activity"]].over(self, row, json.loads(row["detail"]), cut)
        except Exception as error:
            if no_room(error):  # that passes, and nobody loses their wages by it
                raise
            self.db.execute("ROLLBACK TO over")
            log(f"The end of {row['activity']} of {self.who} went wrong: {where(error)}")
        self.db.execute("RELEASE over")
        if self.row()["activity"] == row["activity"]:
            self._be("up", None, {})

    def _be(self, activity, until, detail):
        self.settle()
        self.db.execute(
            "UPDATE person SET activity=?, since=?, until=?, detail=? WHERE id=?",
            (activity, self.now.t, until, json.dumps(detail), self.who),
        )

    def energy(self, who=None):
        """0 to 100, as it is at this moment."""
        row = self.row(who)
        rate = ACTIVITIES[row["activity"]].energy(self.world, row)
        return min(100.0, max(0.0, row["energy"] + rate * (self.now.t - row["energy_t"]) / HOUR))

    def settle(self, more=0.0):
        """Writes down how much energy there is now, and adds or takes some."""
        energy = min(100.0, max(0.0, self.energy() + more))
        self.db.execute("UPDATE person SET energy=?, energy_t=? WHERE id=?", (energy, self.now.t, self.who))


# == What somebody can do ==


@dataclass(frozen=True)
class Field:
    """One field of a step.

    kind: words (free text), number, or one of a list of names: person, place, good, job, chat, note. The register
    turns what an AI wrote into what the step needs, forgives what can mean only one thing and refuses the rest."""

    kind: str
    most: int = 160  # letters, or how large a number may be
    many: bool = False  # a list of them
    least: int = 2  # letters


@dataclass(frozen=True)
class Offer:
    """What a step looks like for one person right now. values: for each field the names there are, or for a number
    (least, most) or (least, most, one that fits well)."""

    line: str
    values: dict = field(default_factory=dict)
    weight: int = 50  # the eight heaviest are shown
    first: bool = False  # the first of the names is the one that fits, so it stands in the example
    alone: tuple = ()  # wants a quiet look of its own, in which only this and the steps named here are offered


@dataclass(frozen=True)
class Step:
    op: str
    fields: dict
    offer: Callable  # (moment) -> Offer, or None when it can't be done now
    act: Callable  # (moment, **fields) -> what they are told about it. Raises No
    closes: bool = False  # takes time, so it comes last, and there is only one in an answer
    outside: Callable = None  # (out, **fields) -> result, with out.rooms, out.who, out.key, out.ahead and out.zone.
    # Slow, so it runs before act and outside of the ledger, and act gets what came of it as result=
    twice: bool = True  # may simply be done again after a crash in the middle of it, with the same out.key
    read: Callable = None  # (moment, body) -> the fields for act, instead of reading them by `fields`. Raises No


@dataclass(frozen=True)
class Wake:
    reason: str
    words: str = ""  # for whoever reads the code. Nobody is told, so say with m.tell() what happened
    urgent: bool = False  # doesn't wait for the pace of the day
    sleepers: bool = False  # gets somebody out of bed


@dataclass(frozen=True)
class Activity:
    name: str
    energy: Callable  # (world, person's row) -> how much comes back in an hour, below zero when it tires
    over: Callable  # (moment, row, detail, cut) -> None. Pays the wage, arrives, wakes up
    words: Callable  # (moment, row, detail) -> "serving chai until 19:10"
    state: str = "busy"  # as the page shows it: up, busy or asleep
    alert: bool = True  # can be talked to


@dataclass(frozen=True)
class Daily:
    name: str
    minute: Callable  # (world) -> the minute of the day, or None for a world without it
    act: Callable  # (moment, late) -> None. late: the hour was missed, because nobody was there to live it


STEPS, WAKES, ACTIVITIES, DAILY = {}, {}, {}, {}
_REGISTERS = {Step: (STEPS, "op"), Wake: (WAKES, "reason"), Activity: (ACTIVITIES, "name"), Daily: (DAILY, "name")}


def add(*things):
    for thing in things:
        register, key = _REGISTERS[type(thing)]
        name = getattr(thing, key)
        if register is STEPS and name != name.strip().casefold():  # what an AI writes is looked up like that
            raise ValueError(f"the step {name} needs a name in small letters")
        if name in register:
            raise ValueError(f"there is a {type(thing).__name__} called {name} already")
        register[name] = thing


# == What is on offer ==


def offers(m, only=None):
    """[(Step, Offer)], the most fitting first, eight at most. The order has to make sense, and among those that fit
    about as well it changes from look to look. What somebody has just done moves down."""
    found, done = [], lately(m)
    for step in STEPS.values():
        offer = step.offer(m) if only is None or step.op in only else None
        if offer:
            turn = m.chance(f"{m.key}|{step.op}").randrange(20 if offer.weight < 50 else 8)
            again = 0 if offer.weight >= PRESSING else 8 * done.count(step.op)
            found.append((offer.weight + turn - again, step, offer))
    found = [(step, offer) for _, step, offer in sorted(found, key=lambda one: -one[0])]
    heaviest = max(found, key=lambda one: one[1].weight, default=None)
    if heaviest and heaviest[1].alone:
        others = () if m.narrow else heaviest[1].alone
        return [heaviest, *(one for one in found if one[0].op in others)]
    return _few(m, found) if m.narrow else found[:MOST_OFFERED]


def lately(m):
    """The steps of their last three looks, each once a look."""
    rows = m.db.execute(
        "SELECT DISTINCT l.n,s.op FROM step s JOIN look l ON l.id=s.look WHERE l.who=? AND s.state='ok' AND l.n>"
        " (SELECT max(n)-4 FROM look WHERE who=?)",
        (m.who, m.who),
    )
    return [row[1] for row in rows]


def _few(m, found):
    """For a small AI, which hardly ever takes the most sensible of many things. What can't wait stands alone, or with
    one other thing that can wait as little. On a quiet minute there are three, and now and then one of them is
    something out of the ordinary."""
    heaviest = max((one[1].weight for one in found), default=0)
    if heaviest >= PRESSING:
        pressing = [one for one in found if one[1].weight >= max(PRESSING, heaviest - NEARLY)]
        return sorted(pressing, key=lambda one: -one[1].weight)[:2]
    odd, dice = found[CALM:], m.chance(f"{m.key}|odd")
    if odd and dice.random() < 0.4:
        return [*found[: CALM - 1], dice.choice(odd)]
    return found[:CALM]


def shape(offered, feelings, most_steps=MOST_STEPS):
    """The JSON schema of this very answer: only what is there and possible right now."""

    def of(kind, values):
        if kind.kind == "number":
            least, most = values[:2] if values else (1, kind.most)
            one = {"type": "integer", "minimum": least, "maximum": most}
        elif values:
            one = {"type": "string", "enum": list(values)}
        else:
            one = {"type": "string", "minLength": kind.least, "maxLength": kind.most}
        return {"type": "array", "items": one, "minItems": 1, "maxItems": len(values or []) or 8} if kind.many else one

    options = [
        {
            "type": "object",
            "additionalProperties": False,
            "required": ["op", *step.fields],
            "properties": {
                "op": {"type": "string", "enum": [step.op]},
                **{name: of(kind, offer.values.get(name)) for name, kind in step.fields.items()},
            },
        }
        for step, offer in offered
    ]
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["feeling", "thought", "do"],
        "properties": {
            "feeling": {"type": "string", "enum": list(feelings)},
            "thought": {"type": "string", "maxLength": 160},
            "do": {"type": "array", "minItems": 1, "maxItems": most_steps, "items": {"anyOf": options}},
        },
    }


def example(step, offer):
    """How a step is written. Free words are three dots, which nobody can mistake for something to say."""
    body = {"op": step.op}
    for name, kind in step.fields.items():
        values = offer.values.get(name)
        if kind.kind == "number":
            body[name] = values[-1] if values else 1  # (least, most) or (least, most, a good one)
        else:
            body[name] = values[0] if values and (offer.first or len(values) == 1) else "..."
        if kind.many:
            body[name] = [body[name]]
    return json.dumps(body, ensure_ascii=False, separators=(",", ":"))


# == Reading what an AI wrote ==

BLANKS = re.compile(r"\s+")


def plain(text, most):
    """One line of ordinary letters. Line breaks and invisible signs are gone."""
    text = "".join(
        " " if letter in "\r\n\t" or unicodedata.category(letter) in ("Zl", "Zp") else letter
        for letter in unicodedata.normalize("NFC", text)
        if letter in "\r\n\t\u200c\u200d" or unicodedata.category(letter)[0] != "C"
    )
    return cut(BLANKS.sub(" ", text).strip(), most)


def unquoted(text):
    """Small AIs like to put their whole sentence in quotation marks, or forget one of the two, or stop at a comma."""
    text = text.strip().rstrip(",;").rstrip()
    for mark, end in ('""', "''", "“”", "‘’"):
        if len(text) > 2 and text[0] == mark and mark not in text[1:-1]:
            if text[-1] == end:
                return text[1:-1].strip()
            if end not in text[1:]:
                return text[1:].strip()
    return text


def tidy(text, most):
    """Several lines, without signs that can't be seen."""
    text = "".join(
        letter
        for letter in str(text).replace("\r\n", "\n")
        if letter in "\n\t\u200c\u200d" or unicodedata.category(letter)[0] != "C"
    )
    return text.strip()[:most]


def cut(text, most):
    if len(text) <= most:
        return text
    short = text[: most - 1]
    return (short[: short.rfind(" ")] if " " in short[most // 2 :] else short).rstrip(" ,;:") + "…"


def same(text):
    """What is left of a sentence when dots, capitals and spaces don't count."""
    return "".join(letter for letter in unicodedata.normalize("NFKD", text).casefold() if letter.isalnum())


def pick(said, names):
    """The one of these names that is meant, or None. {id: name}"""
    wanted = same(str(said))
    if not wanted:
        return None
    exact = [one for one, name in names.items() if wanted in (same(name), same(one))]
    if exact:
        return exact[0]
    near = [one for one, name in names.items() if _within(wanted, same(name)) or _within(same(name), wanted)]
    return near[0] if len(near) == 1 else None


def _within(short, long):
    """So "kiosk" means the kiosk and "my friend Bruno" is Bruno, but "no" isn't Bruno."""
    return len(short) > 2 and short in long


TALKING = ("talk", "tell", "speak", "answer", "reply", "message", "write", "send", "chat")


def meant(body):
    """An AI without a form to fill in says "talk" now and then, or "Take job". This is the step it means."""
    op = "_".join(body["op"].lower().replace("-", " ").replace("_", " ").split())
    if op not in STEPS and op in TALKING and body.get("say"):
        op = "text" if body.get("to") else "say"
    return {**body, "op": op} if op in STEPS else body


def understand(m, step, body):
    """The fields of a step as the step needs them. Raises No with a sentence that says what fits."""
    if step.read:
        return step.read(m, body)
    fields = {}
    for name, kind in step.fields.items():
        said = body.get(name)
        if said is None or said == "" or said == []:
            raise No(f'The step {step.op} needs "{name}".')
        if kind.many:
            said = said if isinstance(said, list) else [said]
            fields[name] = list(dict.fromkeys(_one(m, step, name, kind, one) for one in said[:20]))
        else:
            fields[name] = _one(m, step, name, kind, said[0] if isinstance(said, list) and len(said) == 1 else said)
    return fields


def _one(m, step, name, kind, said):
    if kind.kind == "number":
        return _number(name, kind, said)
    if isinstance(said, bool) or not isinstance(said, (str, int, float)):
        raise No(f'In the step {step.op} "{name}" has to be words.')
    if kind.kind == "words":
        text = unquoted(plain(str(said), kind.most) if kind.most <= 300 else tidy(said, kind.most))
        if not any(letter.isalnum() for letter in text):
            raise No(f'There were no words in "{name}".')
        if '{"op"' in text.replace(" ", ""):
            raise No(f'"{name}" has to be your own words, and no step.')
        offer = step.offer(m) if len(same(text)) > 7 else None
        if offer and name not in offer.values and same(text) in same(offer.line):
            raise No(f'"{plain(text, 40)}" are words from the page. Put your own in "{name}".')
        return text
    there = NAMES[kind.kind](m)
    found = pick(said, there)
    if found is None:
        several = f" There is: {', '.join(list(there.values())[:8])}." if there else ""
        raise No(f'There\'s no {KINDS.get(kind.kind, kind.kind)} called "{plain(str(said), 30)}".{several}')
    return found


def _number(name, kind, said):
    if isinstance(said, str):
        found = re.search(r"-?\d[\d,]*(\.\d+)?", said)
        said = float(found[0].replace(",", "")) if found else None
    if (
        isinstance(said, bool)
        or not isinstance(said, (int, float))
        or not 1 <= said <= kind.most
        or said != int(said)
        and name != "minutes"  # half a coin matters, half a minute doesn't
    ):
        raise No(f'"{name}" has to be a whole number from 1 to {kind.most:,}.')
    return int(said)


KINDS = {"person": "person"}  # what a sentence calls them
NAMES = {  # kind -> (moment) -> {id: name}. Modules add theirs
    "person": lambda m: {who: human.name for who, human in m.world.people.items() if who != m.who}
}


def listed(names, last="and"):
    names = list(names)
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} {last} {names[-1]}" if names else "nobody"


def crowd(names, last="and", most=7):
    """The same, but of many names only the first are said."""
    names = list(names)
    return listed(names if len(names) <= most else [*names[: most - 2], f"{len(names) - most + 2} others"], last)
