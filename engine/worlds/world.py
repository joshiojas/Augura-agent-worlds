"""Reads a world folder. docs/a-world.md says what's in one.

    world, problems = read(folder)      a World, or None and a list of sentences about what doesn't fit

A world is data from a stranger. Nothing in it is ever run, only the files named in the documentation are opened, and
their size, the names in them and the numbers have limits.
"""

from dataclasses import dataclass, field
import difflib
import json
from pathlib import Path
import re
import stat
import unicodedata

import yaml

from .reads import is_cut

MOST = {"world.yaml": 40_000, "world.md": 900, "person.yaml": 8_000, "soul.md": 2_000}  # letters
MOST_BYTES = 200_000
PEOPLE, PLACES, GOODS, JOBS, CHATS, OPENING, KNOWS = 12, 12, 20, 30, 10, 40, 11
COINS = 1_000_000
ID = re.compile(r"[a-z][a-z0-9_-]{0,23}")
WORLD_ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,39}")
TIME = re.compile(r"([01]?\d|2[0-3]):([0-5]\d)")
COLOR = re.compile(r"#[0-9a-fA-F]{6}")
RESERVED = {
    "main",
    "root",
    "you",
    "me",
    "all",
    "world",
    "everybody",
    "nobody",
    "outside",
    "default",
    "gateway",
    "none",
    "null",
}
COLORS = (
    "#C8553D",
    "#2B7FB8",
    "#5B8E55",
    "#8E5BA6",
    "#C58B1B",
    "#A8326B",
    "#3D8C8C",
    "#7A6A58",
    "#6A5ACD",
    "#B0563B",
    "#4E7A62",
    "#52708F",
)
CAN = ("notes", "computer")


# == What a world is ==


@dataclass(frozen=True)
class Money:
    sign: str = "¤"
    one: str = "coin"
    many: str = "coins"

    def words(self, coins):
        """For the people: "1,200 rupees"."""
        return f"{coins:,} {self.one if coins == 1 else self.many}"

    def short(self, coins):
        """For the watcher: "₹1,200"."""
        return f"{self.sign}{coins:,}"


@dataclass(frozen=True)
class Rent:
    each_day: int
    at: int  # minutes since midnight
    nights_unpaid: int


@dataclass(frozen=True)
class Energy:
    look: float = 0.5
    awake_hour: float = 3
    asleep_hour: float = 14


@dataclass(frozen=True)
class Place:
    id: str
    name: str
    line: str = ""
    private: bool = False


@dataclass(frozen=True)
class Good:
    id: str
    name: str
    price: int
    energy: float
    at: str
    paid_to: str = None


@dataclass(frozen=True)
class Work:
    what: str
    at: str
    pays_hour: int
    tires_hour: float
    hours: tuple  # ((start, end), ...) in minutes since midnight. An end before the start is past midnight


@dataclass(frozen=True)
class BoardJob:
    what: str
    pay: int
    again: int = None  # comes back so many days after it was paid
    answer: tuple = ()  # words that have to be in the work, or it's wrong. Nobody ever gets to see them


@dataclass(frozen=True)
class Human:
    id: str
    name: str
    age: int
    role: str
    purse: int
    energy: float
    at: str
    color: str
    work: Work = None
    can: tuple = ()
    texts_like: tuple = ()
    knows: dict = field(default_factory=dict)  # id -> one line
    soul: str = ""
    about: str = ""  # for the watcher. soul.md speaks to the person and not about them


@dataclass(frozen=True)
class World:
    id: str
    title: str
    line: str
    language: str
    scene: str
    about: str  # world.md
    morning: int
    night: int
    begins: int
    money: Money
    rent: Rent  # None in a world without rent
    energy: Energy
    places: dict
    shop: dict
    jobs: tuple
    chats: tuple  # ((name, (ids)), ...)
    opening: tuple  # ({"knows": (ids), "what": ...} or {"from": id, "to": id or a chat's name, "say": ...}, ...)
    people: dict
    source: dict = field(default_factory=dict, compare=False, repr=False)  # the texts this was read from
    hints: tuple = field(default=(), compare=False)  # odd, but no reason not to start

    @property
    def home(self):
        """The place of which everybody has their own, or None."""
        return next((place.id for place in self.places.values() if place.private), None)

    @property
    def streets(self):
        """Where everybody can go."""
        return [place.id for place in self.places.values() if not place.private]

    def know(self, one, other):
        return other in self.people[one].knows and one in self.people[other].knows

    def all_know(self, group):
        group = list(group)
        return all(self.know(a, b) for i, a in enumerate(group) for b in group[i + 1 :])


def between(minute, start, end):
    """Is this minute of the day in there. The end may be past midnight."""
    return start <= minute < end if start < end else minute >= start or minute < end


# == Opening the files ==


class _Loader(yaml.SafeLoader):
    """YAML without its traps: "no" and 23:00 stay what was written, nothing twice, and nothing that refers to
    something else."""

    def compose_node(self, parent, index):
        if self.check_event(yaml.events.AliasEvent):
            raise yaml.MarkedYAMLError(
                problem='"*" and "&" can\'t be used here', problem_mark=self.peek_event().start_mark
            )
        return super().compose_node(parent, index)

    def construct_mapping(self, node, deep=False):
        seen = set()
        for key, _ in node.value:
            if key.value in seen if isinstance(key.value, str) else True:
                raise yaml.MarkedYAMLError(
                    problem=f'"{str(key.value)[:40]}" is there twice', problem_mark=key.start_mark
                )
            seen.add(key.value)
        return super().construct_mapping(node, deep)


_Loader.yaml_implicit_resolvers = {}
for _tag, _pattern, _first in (
    ("bool", r"true|false", "tf"),
    ("null", r"~|null|", "~n"),
    ("int", r"[-+]?\d+", "-+0123456789"),
    ("float", r"[-+]?\d+\.\d*", "-+0123456789"),
):
    _Loader.add_implicit_resolver(f"tag:yaml.org,2002:{_tag}", re.compile(f"^(?:{_pattern})$"), list(_first))
_Loader.add_implicit_resolver("tag:yaml.org,2002:null", re.compile(r"^$"), [""])
_Loader.add_constructor(
    "tag:yaml.org,2002:int", lambda loader, node: int(node.value) if len(node.value) < 16 else node.value
)


def _text(folder, name, problems):
    """The text of one file, or None and a sentence. Follows no link out of the folder."""
    file = folder / name
    try:
        if not file.resolve().is_relative_to(folder.resolve()) or not stat.S_ISREG(file.stat().st_mode):
            problems.append(f"{name} isn't an ordinary file in this folder.")
            return None
        if file.stat().st_size > MOST_BYTES:
            problems.append(f"{name} is far too large.")
            return None
        text = file.read_bytes().decode("utf-8-sig")
    except FileNotFoundError:
        problems.append(f"{name} is missing.")
        return None
    except UnicodeDecodeError:
        problems.append(f"{name} isn't plain text in UTF-8.")
        return None
    except (OSError, ValueError, RuntimeError):
        problems.append(f"{name} can't be opened.")
        return None
    return unicodedata.normalize("NFC", text.replace("\r\n", "\n"))


def _yaml(text, name, problems):
    most = MOST[name.rpartition("/")[2]]
    if len(text) > most:
        problems.append(f"{name} has {len(text):,} letters. {most:,} is the most.")
        return None
    try:
        data = yaml.load(text, _Loader)
    except yaml.MarkedYAMLError as wrong:
        mark = wrong.problem_mark or wrong.context_mark
        where = f", line {mark.line + 1}" if mark else ""
        what = str(wrong.problem or "Something is wrong here").capitalize()
        what = "There is a tab, and only spaces can stand there" if "'\\t'" in what else what
        problems.append(f"{name}{where}: this can't be read. {what}.")
        return None
    except (yaml.YAMLError, ValueError, TypeError, RecursionError, OverflowError, AttributeError):
        problems.append(f"{name}: this can't be read as YAML.")
        return None
    if not isinstance(data, dict):
        problems.append(f'{name} has to be a list of names with a colon, like "title: The Chai Stall".')
        return None
    return data


def gather(folder):
    """(the texts of a world folder, problems). {"world.yaml": ..., "world.md": ..., "people": {id: {"person.yaml":
    ..., "soul.md": ...}}}"""
    folder, problems = Path(folder), []
    if not folder.is_dir():
        return {}, [f"There's no folder {folder.name}."]
    source = {"world.yaml": _text(folder, "world.yaml", problems)}
    about = folder / "world.md"
    source["world.md"] = _text(folder, "world.md", problems) if about.is_symlink() or about.exists() else ""
    try:
        found = sorted(
            one.name for one in (folder / "people").iterdir() if one.is_dir() and not one.name.startswith(".")
        )
    except OSError:
        found = []
    if not found:
        problems.append("There's nobody in people/. Make a folder for each person, with person.yaml and soul.md in it.")
    if len(found) > PEOPLE:
        problems.append(f"There are {len(found)} people. {PEOPLE} is the most.")
    source["people"] = {}
    for who in found[:PEOPLE]:
        if not ID.fullmatch(who) or who in RESERVED:
            problems.append(
                f"people/{who[:40]}: the name of a person's folder is small letters and digits, up to 24, and begins"
                f" with a letter{', and this word is taken' if who in RESERVED else ''}."
            )
            continue
        source["people"][who] = {
            name: _text(folder, f"people/{who}/{name}", problems) for name in ("person.yaml", "soul.md")
        }
    return source, problems


# == Checking ==


class _Check:
    """Reads fields out of one part of a file and notes what doesn't fit, with file and field."""

    def __init__(self, data, where, problems, hints):
        self.data, self.where, self.problems, self.hints, self.asked = data, where, problems, hints, []

    def wrong(self, words, key=None):
        self.problems.append(f"{self.where}{f', {key}' if key else ''}: {words}")

    def has(self, key):
        self.asked.append(key)
        return self.data.get(key) is not None

    def _get(self, key, need):
        self.asked.append(key)
        value = self.data.get(key)
        if value is None and need:
            self.wrong("this is missing.", key)
        return value

    def words(self, key, most, need=True, other="", lines=False):
        value = self._get(key, need)
        if value is None:
            return other
        if isinstance(value, bool) or not isinstance(value, (str, int, float)):
            self.wrong("this has to be words.", key)
            return other
        value = clean(str(value), lines)
        if need and not value:
            self.wrong("this is empty.", key)
        if len(value) > most:
            self.wrong(f"this has {len(value):,} letters. {most:,} is the most.", key)
            return value[:most]
        return value

    def name(self, key, most=30, **more):
        """Words that others use to call somebody or something, so without signs that mean something in the page."""
        value = self.words(key, most, **more)
        if value and (
            not all(
                letter.isalnum() or unicodedata.category(letter)[0] == "M" or letter in " .'’-&,!" for letter in value
            )
            or not any(letter.isalnum() for letter in value)
        ):
            self.wrong("use only letters, digits, spaces and . ' - & , ! here.", key)
        return value

    def number(self, key, least, most, need=True, other=None, whole=True):
        value = self._get(key, need)
        if value is None:
            return other if other is not None else least
        if (
            isinstance(value, bool)
            or not isinstance(value, int if whole else (int, float))
            or not least <= value <= most
        ):
            self.wrong(
                f"this has to be a {'whole ' if whole else ''}number from {least:,} to {most:,}. It is"
                f" {_short(value)}.",
                key,
            )
            return other if other is not None else least
        return value

    def time(self, key, need=True, other=0):
        value = self._get(key, need)
        if value is None:
            return other
        found = TIME.fullmatch(str(value).strip())
        if not found:
            self.wrong(f'{_short(value)} isn\'t a time. Write it like "06:30".', key)
            return other
        return int(found[1]) * 60 + int(found[2])

    def one_of(self, key, names, what, need=True, other=None):
        value = self._get(key, need)
        if value is None:
            return other
        if str(value) not in names:
            self.wrong(f"there's no {what} called {_short(value)}.{_near(value, names)}", key)
            return other
        return str(value)

    def many(self, key, most, need=False):
        value = self._get(key, need)
        if value is None:
            return []
        if not isinstance(value, list):
            self.wrong("this has to be a list.", key)
            return []
        if len(value) > most:
            self.wrong(f"there are {len(value)}. {most} is the most.", key)
        return value[:most]

    def part(self, key, need=True):
        value = self._get(key, need)
        if value is not None and not isinstance(value, dict):
            self.wrong("this has to be a list of names with a colon.", key)
            value = None
        return _Check(value or {}, f"{self.where}, {key}", self.problems, self.hints)

    def parts(self, key, most, need=True):
        """[(id, _Check)] of a part in which every name is chosen by the maker of the world."""
        part = self.part(key, need)
        if need and self.data.get(key) is not None and not part.data:
            self.wrong("there has to be at least one.", key)
        if len(part.data) > most:
            self.wrong(f"there are {len(part.data)}. {most} is the most.", key)
        found = []
        for name, value in list(part.data.items())[:most]:
            if not isinstance(name, str) or not ID.fullmatch(name):
                part.wrong(f"{_short(name)} can't be a name here. Use small letters, digits, - and _, up to 24.")
            elif not isinstance(value, dict):
                part.wrong("this has to be a list of names with a colon.", name)
            else:
                found.append((name, _Check(value, f"{part.where}, {name}", self.problems, self.hints)))
        return found

    def done(self):
        """A field nobody asked for is most often a typing mistake."""
        for key in self.data:
            if key not in self.asked:
                self.hints.append(f"{self.where}: nothing is done with {_short(key)}.{_near(key, self.asked)}")


def clean(text, lines=False):
    """Without signs that can't be seen."""
    text = "".join(letter for letter in text if letter in "\n\t\u200c\u200d" or unicodedata.category(letter)[0] != "C")
    if lines:
        return re.sub(r"\n{3,}", "\n\n", text.replace("\t", " ")).strip()
    return re.sub(r"\s+", " ", text).strip()


def _short(value):
    return json.dumps(value if isinstance(value, (str, int, float, bool)) else str(value), ensure_ascii=False)[:60]


def _near(value, names):
    near = difflib.get_close_matches(str(value), [str(name) for name in names], 1)
    return f" Did you mean {near[0]}?" if near else ""


# == From texts to a world ==


def read(folder):
    """(World, []) or (None, problems). Never raises, whatever is in the folder."""
    try:
        source, problems = gather(folder)
        if not WORLD_ID.fullmatch(Path(folder).resolve().name):
            problems.append("The name of the folder is small letters, digits, - and _, up to 40.")
        world, more = build(Path(folder).resolve().name, source) if source else (None, [])
        problems += more
        return (None if problems else world), problems
    except Exception as wrong:  # a world must never be able to stop the program
        return None, [f"This folder can't be read as a world ({type(wrong).__name__})."]


def build(world_id, source):
    """The same from texts, as they are kept in the ledger of a living world."""
    problems, hints = [], []
    data = _yaml(source["world.yaml"], "world.yaml", problems) if source.get("world.yaml") is not None else None
    top = _Check(data or {}, "world.yaml", problems if data is not None else [], hints)
    people = {}
    for who, files in source.get("people", {}).items():
        text = files.get("person.yaml")
        people[who] = _Check(
            _yaml(text, f"people/{who}/person.yaml", problems) or {} if text is not None else {},
            f"people/{who}/person.yaml",
            problems,
            hints,
        )
    if problems:  # what the other files say about one that can't be read would only confuse
        return None, problems
    if not people or any(not check.data for check in people.values()):
        people = {who: check for who, check in people.items() if check.data}

    places = {
        name: Place(name, part.name("name", 40), part.words("line", 160, need=False), _yes(part, "private"))
        for name, part in _parts(top, "places", PLACES)
    }
    streets = [place.id for place in places.values() if not place.private]
    if places and not streets:
        top.wrong('at least one place has to be open to everybody, so without "private".', "places")

    shop = {}
    for name, part in _parts(top, "shop", GOODS, need=False):
        shop[name] = Good(
            name,
            part.name("name", 40),
            part.number("price", 1, COINS),
            part.number("energy", 0, 100, whole=False),
            part.one_of("at", streets, "place open to everybody", other=streets[0] if streets else ""),
            part.one_of("paid_to", people, "person", need=False),
        )

    hours, money, energy = top.part("hours"), top.part("money"), top.part("energy", need=False)
    morning, night = hours.time("morning"), hours.time("night", other=1)
    if hours.data and morning == night:
        hours.wrong("morning and night can't be at the same time.")
    usual = Energy()
    world = World(
        id=world_id,
        title=top.words("title", 60),
        line=top.words("line", 160),
        language=top.words("language", 300, need=False, other="English"),
        scene=top.words("scene", 40, need=False) or None,
        about=_about(source, problems),
        morning=morning,
        night=night,
        begins=top.time("begins", need=False, other=(morning + (night - morning) % 1440 // 2) % 1440),
        money=Money(money.words("sign", 6), money.words("one", 20), money.words("many", 20)),
        rent=_rent(top),
        energy=Energy(
            energy.number("look", 0, 20, False, usual.look, False),
            energy.number("awake_hour", 0, 50, False, usual.awake_hour, False),
            energy.number("asleep_hour", 1, 100, False, usual.asleep_hour, False),
        ),
        places=places,
        shop=shop,
        jobs=_jobs(top),
        people={
            who: _human(who, check, i, source, places, people, problems)
            for i, (who, check) in enumerate(people.items())
        },
        chats=(),
        opening=(),
        source=source,
        hints=(),
    )
    chats = _chats(top, world)
    order = dict.fromkeys([one for _, who in chats for one in who] + list(people))  # as whoever wrote it thinks of them
    world = _with(world, chats=chats, people={one: world.people[one] for one in order if one in world.people})
    world = _with(world, opening=_opening(top, world))
    _names(world, problems)
    for part in (hours, money, energy, top):
        part.done()
    if not problems:
        hints += [
            f"people/{who}: that's more than a small AI can keep in mind. The end of it is left out on their page."
            for who in people
            if is_cut(world, who)
        ]
    return (None if problems else _with(world, hints=tuple(hints))), problems


def _with(world, **changes):
    return World(**{**world.__dict__, **changes})


def _parts(top, key, most, need=True):
    for name, part in top.parts(key, most, need):
        yield name, part
        part.done()


def _yes(part, key):
    value = part.has(key) and part.data[key]
    if value not in (True, False):
        part.wrong("this is true or false.", key)
    return value is True


def _about(source, problems):
    text = clean(source.get("world.md") or "", lines=True)
    if len(text) > MOST["world.md"]:
        problems.append(
            f"world.md has {len(text):,} letters. {MOST['world.md']:,} is the most, because everybody reads it at every"
            " look."
        )
    return text


def _rent(top):
    if not top.has("rent"):
        return None
    part = top.part("rent")
    rent = Rent(
        part.number("each_day", 0, COINS), part.time("at"), part.number("nights_unpaid", 1, 30, need=False, other=2)
    )
    part.done()
    return rent if rent.each_day else None


def _jobs(top):
    jobs = []
    for n, one in enumerate(top.many("jobs", JOBS), 1):
        if not isinstance(one, dict):
            top.wrong('write it like { what: "Sweep the lane", pay: 20 }.', f"jobs, number {n}")
            continue
        part = _Check(one, f"world.yaml, jobs, number {n}", top.problems, top.hints)
        jobs.append(
            BoardJob(
                part.words("what", 160),
                part.number("pay", 1, COINS),
                part.number("again", 1, 365) if part.has("again") else None,
                _answer(part) if part.has("answer") else (),
            )
        )
        part.done()
    return tuple(jobs)


def _answer(part):
    words = part.data["answer"]
    words = words if isinstance(words, list) else [words]
    words = [str(one) if type(one) in (str, int, float) else "" for one in words]
    if not 0 < len(words) <= 5 or not all(0 < sum(map(str.isalnum, one)) and len(one) <= 40 for one in words):
        part.wrong("write a word, or a list of up to five words, that have to be in the work.", "answer")
    return tuple(words)


def _human(who, check, i, source, places, people, problems):
    streets = [place.id for place in places.values() if not place.private]
    knows = {}
    for other, line in check.part("knows", need=False).data.items():
        if other not in people or other == who:
            check.wrong(
                f"there's no {'other ' if other == who else ''}person called"
                f" {_short(other)}.{_near(other, set(people) - {who})}",
                "knows",
            )
        elif line is not None and not isinstance(line, (str, int, float)) or len(clean(str(line or ""))) > 160:
            check.wrong("this has to be one line, up to 160 letters.", f"knows, {other}")
        else:
            knows[other] = clean(str(line or ""))
    likes = [clean(str(line)) for line in check.many("texts_like", 8)]
    if any(len(line) > 120 for line in likes):
        check.wrong("each of them has to be a short text, up to 120 letters.", "texts_like")
    can = check.many("can", 10)
    for one in can:
        if one not in CAN:
            check.wrong(f"{_short(one)} isn't something they can do more. There is: {', '.join(CAN)}.", "can")
    color = check.words("color", 9, need=False, other=COLORS[i % len(COLORS)])
    if not COLOR.fullmatch(color):
        check.wrong('write a color like "#E8833A".', "color")
    soul = source["people"][who].get("soul.md")
    if soul is not None:
        soul = clean(soul, lines=True)
        if not soul:
            problems.append(f"people/{who}/soul.md is empty. Write who they are.")
        if len(soul) > MOST["soul.md"]:
            problems.append(
                f"people/{who}/soul.md has {len(soul):,} letters. {MOST['soul.md']:,} is the most, because the AI reads"
                " it at every look."
            )
    human = Human(
        who,
        check.name("name", 24),
        check.number("age", 18, 120),
        check.words("role", 60),
        check.number("purse", 0, COINS, need=False),
        check.number("energy", 1, 100, need=False, other=70, whole=False),
        check.one_of("at", places, "place", need=False, other=streets[0] if streets else ""),
        color.upper(),
        _work(check, streets),
        tuple(one for one in can if one in CAN),
        tuple(line for line in likes if line),
        knows,
        soul or "",
        check.words("about", 300, need=False),
    )
    check.done()
    return human


def _work(check, streets):
    if not check.has("work"):
        return None
    part = check.part("work")
    hours = []
    for span in part.many("hours", 6, need=True):
        ends = [TIME.fullmatch(one.strip()) for one in str(span).split("-")]
        if len(ends) != 2 or not all(ends) or ends[0][0] == ends[1][0]:
            part.wrong(f'{_short(span)} aren\'t hours. Write them like "06:30-11:00".', "hours")
        else:
            hours.append(tuple(int(one[1]) * 60 + int(one[2]) for one in ends))
    work = Work(
        part.words("what", 60),
        part.one_of("at", streets, "place open to everybody", other=""),
        part.number("pays_hour", 0, COINS),
        part.number("tires_hour", 0, 50, need=False, other=5, whole=False),
        tuple(hours),
    )
    part.done()
    return work


def _chats(top, world):
    chats = []
    for n, one in enumerate(top.many("chats", CHATS), 1):
        if not isinstance(one, dict):
            top.wrong("write it like { name: The Lane, who: [sharda, raju, meera] }.", f"chats, number {n}")
            continue
        part = _Check(one, f"world.yaml, chats, number {n}", top.problems, top.hints)
        name, who = part.name("name", 30), [str(someone) for someone in part.many("who", PEOPLE, need=True)]
        strangers = [someone for someone in who if someone not in world.people]
        if strangers:
            part.wrong(f"there's no person called {_short(strangers[0])}.{_near(strangers[0], world.people)}", "who")
        elif len(set(who)) < 3:
            part.wrong("a group needs at least three people.", "who")
        elif not world.all_know(set(who)):
            a, b = next((a, b) for a in who for b in who if a != b and b not in world.people[a].knows)
            part.wrong(f"everybody in a group has to know everybody else, and {a} doesn't know {b}.", "who")
        else:
            chats.append((name, tuple(dict.fromkeys(who))))
        part.done()
    return tuple(chats)


def _opening(top, world):
    """What people know at the start, and the first texts."""
    opening, groups = [], {name: who for name, who in world.chats}
    for n, one in enumerate(top.many("opening", OPENING), 1):
        where = f"world.yaml, opening, number {n}"
        if not isinstance(one, dict) or ("text" in one) == ("knows" in one):
            top.wrong(
                'write { knows: [sharda], what: "..." } or { text: { from: sharda, to: raju, say: "..." } }.',
                f"opening, number {n}",
            )
            continue
        part = _Check(one, where, top.problems, top.hints)
        if "knows" in one:
            who = [str(someone) for someone in part.many("knows", PEOPLE, need=True)]
            for stranger in [someone for someone in who if someone not in world.people][:1]:
                part.wrong(f"there's no person called {_short(stranger)}.{_near(stranger, world.people)}", "knows")
            opening.append(
                {"knows": tuple(someone for someone in who if someone in world.people), "what": part.words("what", 240)}
            )
        else:
            text = part.part("text")
            sender = text.one_of("from", world.people, "person")
            to = text.one_of("to", [*world.people, *groups], "person or group")
            opening.append({"from": sender, "to": to, "say": text.words("say", 240)})
            if sender and to in world.people and not (sender != to and world.know(sender, to)):
                text.wrong(f"{sender} and {to} have to know each other for this.")
            elif sender and to in groups and to not in world.people and sender not in groups[to]:
                text.wrong(f"{sender} isn't in the group {to}.")
            text.done()
        part.done()
    return tuple(opening)


def _names(world, problems):
    """Two that sound the same couldn't be told apart."""
    taken = {}
    for where, name in [
        *((f"people/{one.id}/person.yaml", one.name) for one in world.people.values()),
        *(("world.yaml, chats", name) for name, _ in world.chats),
    ]:
        if name.casefold() in taken:
            problems.append(f"{where}, name: {_short(name)} is taken already, in {taken[name.casefold()]}.")
        elif name.casefold() in RESERVED:
            problems.append(f"{where}, name: nobody can be called {_short(name)}.")
        elif name:
            taken[name.casefold()] = where
    for part, things in (("places", world.places), ("shop", world.shop)):
        names = [thing.name.casefold() for thing in things.values() if thing.name]
        for name in {name for name in names if names.count(name) > 1}:
            problems.append(f"world.yaml, {part}: there are two called {_short(name)}.")
    if world.people and len(world.people) < 2:
        problems.append("One person alone has nobody to talk to. There have to be at least two in people/.")


# == For the page where one picks a world ==


def card(folder):
    """A WorldCard, also of a world with mistakes in it."""
    folder = Path(folder)
    world, problems = read(folder)
    if world:
        return {
            "id": world.id,
            "title": world.title,
            "line": world.line,
            "begins": f"{world.begins // 60:02d}:{world.begins % 60:02d}",
            "people": [
                {"id": one.id, "name": one.name, "role": one.role, "color": one.color} for one in world.people.values()
            ],
            "problems": [],
        }
    return {"id": folder.name, "title": folder.name, "line": "", "people": [], "begins": "", "problems": problems[:40]}


def cards(folder):
    """All worlds in a folder of worlds."""
    try:
        found = sorted(one for one in Path(folder).iterdir() if one.is_dir() and not one.name.startswith((".", "_")))
    except OSError:
        return []
    return [card(one) for one in found[:100]]
