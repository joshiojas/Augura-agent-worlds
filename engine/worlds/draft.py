"""A world while it is being written: what the AI is asked, and how its answers become a folder that fits.

The AI never writes a file. It fills in one small form after the other: a name, a line, one word out of five. This file
turns "a little" into coins, "in the mornings" into hours and names into ids, so a world fits by the way it is made.
world.build() looks at it in the end all the same.

    user, shape = ask(draft, item, small)       what to ask for one thing that is to be written
    more = take(draft, item, answer, last)      puts the answer into the draft. Raises Unusable with words for the AI
    source = texts(draft)                       the files of the folder, as world.build() takes them

A draft is plain data that goes into a JSON file as it is. No clock, no network, no threads: those are in maker.py.
"""

import json
import re
import unicodedata

from .steps import cut, pick, plain, same
from .world import COLORS, ID, RESERVED

GROUP = "All of us"  # what the chat of everybody is called when nobody has a better idea
FEWEST, MOST_PEOPLE, MOST_THREADS = 2, 8, 8  # a world may have twelve people, but more than eight only get in the way
BRIEF = 2000  # letters of what somebody asked for that are kept in mind. One message has 1,000 at most

SYSTEM = """You help somebody to make up a small world. The people in it are played by an AI. They live there for weeks:
they work, buy something to eat, text each other and keep secrets badly. Whoever made the world watches them.

What makes such a world good
- A small place where people can't avoid each other.
- Everybody wants something, hides something, and knows something about somebody else.
- Facts, not moods. Things one can hold, count or lose, and who did what on which day. Never rain, shadows, whispers,
silence or tension in the air: nobody can talk about those.
- What people do, not what they are. "When somebody can't pay, she says she has lost the bill", and never "She is kind".
- Small trouble is the best trouble, and some of it is funny. No murder and no end of the world, unless they asked for it.

What always holds
- Everybody is grown up, 18 or older.
- No real people, and no brands or companies that exist.
- Nobody is only a joke about where they come from.
- Plain, short English. No lists, stars or headings inside a text.

Answer with one JSON object in the form you are asked for, and with nothing else."""


class Unusable(Exception):
    """This answer doesn't fit. The words go back to the AI, which gets another try."""


# == The numbers nobody has to think about ==

DAYS = {  # when people are up: (they get up, they go to bed) in minutes since midnight
    "by day": (6 * 60 + 30, 23 * 60),
    "by night": (17 * 60, 9 * 60),
}
BEGINS = {"soon after they get up": 60, "in the middle of their day": 8 * 60, "in the last hours before bed": 12 * 60}
HOURS = {  # minutes since they got up
    "in the mornings": ((60, 360),),
    "in the afternoons": ((420, 720),),
    "in the evenings": ((660, 900),),
    "all day": ((90, 360), (450, 690)),
}
NO_WORK = "not at all"
PAY = {"badly": 2.5, "fairly": 3.5, "well": 5}  # drinks an hour
PURSE = {"nearly nothing": 3.5, "just enough": 10, "more than enough": 40}  # drinks
GOODS = {"drink": (1, 8), "snack": (2, 18), "meal": (3.5, 35)}  # drinks, and the energy it gives
MONEY = {  # the sign, one, many, and what the cheapest drink costs. Everything else is counted in drinks
    "coins": ("¤", "coin", "coins", 10),
    "dollars": ("$", "dollar", "dollars", 3),
    "euros": ("€", "euro", "euros", 3),
    "pounds": ("£", "pound", "pounds", 3),
    "rupees": ("₹", "rupee", "rupees", 10),
    "yen": ("¥", "yen", "yen", 150),
    "yuan": ("¥", "yuan", "yuan", 5),
    "won": ("₩", "won", "won", 1500),
    "pesos": ("$", "peso", "pesos", 20),
    "reais": ("R$", "real", "reais", 5),
    "lira": ("₺", "lira", "lira", 30),
    "naira": ("₦", "naira", "naira", 300),
    "shillings": ("Sh", "shilling", "shillings", 50),
    "kroner": ("kr", "krone", "kroner", 20),
    "francs": ("Fr", "franc", "francs", 3),
    "marks": ("M", "mark", "marks", 2),
    "gold pieces": ("G", "gold piece", "gold pieces", 2),
    "credits": ("cr", "credit", "credits", 5),
    "tokens": ("T", "token", "tokens", 2),
    "shells": ("S", "shell", "shells", 4),
    "buttons": ("B", "button", "buttons", 4),
}
JOBS = {"small": 3, "middle": 5, "large": 8}
RENT = 6
AGAIN = (None, 3, None, 5, None, 2, 4, None)  # some jobs come back after so many days
OWN = ("room", "cabin", "compartment", "flat", "hut", "tent", "house", "caravan")
CAN = {"nothing special": [], "writing": ["notes"], "computers": ["notes", "computer"]}
CHANGES = {
    "change_person": "somebody becomes different: how they are, what they want or hide, their name, age or work",
    "add_person": "somebody new moves in",
    "remove_person": "somebody isn't there any more",
    "change_place": "the title, the place and its corners, the hours or the money become different",
    "change_shop_and_jobs": "what is sold, or the jobs on the notice board",
    "change_secrets": "who knows or hides what when the story begins",
}


def coins(draft, drinks):
    """So many drinks in coins, as a number somebody would write on a price board."""
    much = MONEY[draft["money"]][3] * drinks
    step = 10 ** max(0, len(str(int(much))) - 2)
    return max(1, round(much / step) * step)


def clock(minute):
    minute = int(minute) % 1440
    return f"{minute // 60:02d}:{minute % 60:02d}"


# == Forms ==


def _form(**fields):
    return {"type": "object", "additionalProperties": False, "required": list(fields), "properties": fields}


def _line(most):
    return {"type": "string", "maxLength": most}


def _one(names):
    return {"type": "string", "enum": list(names)}


def _some(what, least, most):
    return {"type": "array", "minItems": least, "maxItems": most, "items": what}


def _number(least, most):
    return {"type": "integer", "minimum": least, "maximum": most}


AGE = _number(18, 99)


# == Reading what came ==


def read(text):
    """The JSON object in an answer. Small AIs like to put a word in front of it or a fence around it."""
    begin = text.find("{")
    try:
        answer, _ = json.JSONDecoder().raw_decode(text[begin:]) if begin >= 0 else (None, 0)
    except (ValueError, RecursionError):
        answer = None
    if not isinstance(answer, dict):
        raise Unusable("That wasn't a whole JSON object. Keep the texts short, so that it fits.")
    return answer


def words(answer, key, most, need=True, days=False):
    """One text out of an answer: one line, without the stars of a chat, and never longer than it may be."""
    value = answer.get(key) if isinstance(answer, dict) else None
    value = tidy(value, most, days) if isinstance(value, (str, int, float)) and not isinstance(value, bool) else ""
    if need and not any(letter.isalnum() for letter in value):
        raise Unusable(f'"{key}" is empty.')
    return value


def tidy(value, most, days=False):
    """days: {day+3} means something here. No other brace ever does."""
    text = _one_script(plain(str(value), 100_000))
    text = re.sub(r"\*\*|__|`|^#+ |^[-*] ", "", text)
    text = re.sub(r"\{(?!day[+-]\d\})|(?<!\{day[+-]\d)\}" if days else r"[{}]", "", text)
    if len(text) > 2 and text[0] in "\"'“‘" and text[-1] in "\"'”’" and not re.search(r"[\"“”]", text[1:-1]):
        text = text[1:-1].strip()
    if len(text) <= most:
        return text
    ends = [found.end() for found in re.finditer(r"[.!?…][\"'”’)]?(?= )", text[: most + 1])]
    return text[: ends[-1]] if ends and ends[-1] >= most // 2 else cut(text, most)


OTHER_SCRIPTS = ("CJK", "HIRAGANA", "KATAKANA", "HANGUL", "FULLWIDTH", "IDEOGRAPHIC")


def _one_script(text):
    """Some AIs from Asia let a single Chinese sign slip into their English. A text that is written in it stays."""
    letters = [letter for letter in text if letter.isalpha()]
    odd = {letter for letter in letters if unicodedata.name(letter, "").startswith(OTHER_SCRIPTS)}
    if not odd or sum(letter in odd for letter in letters) * 5 > len(letters):
        return text
    return re.sub(r"\s+([.,!?])", r"\1", " ".join("".join(" " if letter in odd else letter for letter in text).split()))


def name(answer, key, most):
    """What somebody or something is called. Only signs that can stand in a name."""
    value = "".join(
        letter if letter.isalnum() or unicodedata.category(letter)[0] == "M" or letter in " .'’-&,!" else " "
        for letter in words(answer, key, 200)
    )
    value = " ".join(value.split()).strip(" ,-&")
    while len(value) > most and " " in value:
        value = value.rpartition(" ")[0].rstrip(" ,-&")
    value = value[:most].strip()
    if not any(letter.isalnum() for letter in value):
        raise Unusable(f'"{key}" has to be a name.')
    return value


def choice(answer, key, names, other):
    """The one of these words that is meant, or the usual one."""
    value = answer.get(key)
    return (pick(value, {one: one for one in names}) if isinstance(value, str) else None) or other


def several(answer, key, most):
    value = answer.get(key)
    return [one for one in value if isinstance(one, dict)][:most] if isinstance(value, list) else []


def new_id(called, taken, other):
    """ "Old Tom" lives in the folder old-tom. A name without a Latin letter gets a number."""
    letters = unicodedata.normalize("NFKD", called).encode("ascii", "ignore").decode().lower()
    first = re.sub(r"[^a-z0-9]+", "-", letters).strip("-0123456789")[:20].strip("-") or other
    found, number = first, 1
    while not ID.fullmatch(found) or found in taken or found in RESERVED | {"true", "false"}:
        number += 1
        found = f"{first}-{number}"
    return found


# == The draft ==


def fresh(brief=""):
    return {
        "brief": brief,
        "title": "",
        "line": "",
        "about": "",
        "day": "by day",
        "begins": "in the middle of their day",
        "own": "room",
        "rent": True,
        "group": GROUP,
        "money": "coins",
        "letters": "",  # with which names begin, or every AI calls everybody Leo and Mira
        "places": [],  # {"id", "name", "line"}
        "people": [],  # {"id", "name", "age", "role", "gist", "color"}, and once they are written much more
        "goods": [],  # {"name", "kind", "at", "by"}
        "jobs": [],  # {"what", "size"}
        "threads": [],  # {"about", "pieces": [{"who": [ids], "what"}], "texts": [{"from", "to", "say"}]}
    }


def add_to_brief(draft, said):
    """The first sentence says the most, and the last ones are the newest."""
    lines = [*draft["brief"].split("\n"), said] if draft["brief"] else [said]
    while len(lines) > 2 and len("\n".join(lines)) > BRIEF:
        lines.pop(1)
    draft["brief"] = "\n".join(lines)[:BRIEF]


def person(draft, who):
    return next((one for one in draft["people"] if one["id"] == who), None)


def names(draft, but=None):
    return {one["id"]: one["name"] for one in draft["people"] if one["id"] != but}


def _places(draft):
    return {one["id"]: one["name"] for one in draft["places"]}


def _own(draft):
    return f"their own {draft['own']}"


def _wanted(draft, item, then=""):
    """Comes last in every question, because that's what an AI holds on to most, above all a small one. And the very last
    is what somebody wants to be different, with what to do about it."""
    brief = f"This is what they asked for. Every single thing in it has to be there:\n{draft['brief']}"
    if not draft["brief"]:
        brief = "" if item.get("wish") else "They leave it all to you. Surprise them with a place one doesn't think of at once."
    if item.get("wish"):
        brief += f"\n\nThis has to be different now, and counts more than everything above:\n{item['wish']}\n\n{then}"
    return brief.strip()


def _setting(draft):
    corners = "\n".join(f"- {one['name']}: {one['line']}" for one in draft["places"])
    return f"The place: {draft['title']}\n{draft['about']}\nWhere people meet\n{corners}"


def _everybody(draft, but=None):
    return "\n".join(
        f"- {one['name']}, {one['age']}, {one['role']}. {one['gist']}" for one in draft["people"] if one["id"] != but
    )


def tell(draft):
    """The world so far, for whoever talks about it."""
    threads = "\n".join(f"- {one['about']}" for one in draft["threads"])
    sold = ", ".join(one["name"] for one in draft["goods"])
    parts = [_setting(draft)] if draft["title"] else []
    parts += [f"Who lives there\n{_everybody(draft)}"] if draft["people"] else []
    parts += [f"What is sold: {sold}"] if sold else []
    parts += [f"What is hidden when the story begins\n{threads}"] if threads else []
    return "\n\n".join(parts)


LANE = """A narrow lane behind the station. In the middle is a tea stall: one stove, two benches, and a green stool on
which nobody sits. Next door is an old office building with a broken lift. A scolding here ends with a joke or with
something to eat. What one of them knows at five, the lane knows by seven."""
SOUL = """You are from a small town and have been here for eight months. You want a scooter, and you have already given it
a name. You are always two minutes away, also when you are still in bed. You are a terrible liar: your stories get longer
and longer, and your ears go red. You can't say no to anybody. You would never say that this city feels too big on some
evenings. You say you're hungry."""
PIECES = """The red umbrella at the stall is yours. You forgot it there when you met the man who sells sewing machines. If
you say so, the whole lane hears of your savings. / At three, from your window, you saw Meera on the bench. She had a red
umbrella, on a dry day."""


def _sample(text, small):
    """How it sounds when a person has written it. A small AI would take it word for word, so it doesn't get to see it."""
    return "" if small else f"\nThis is how it sounds in another world. Take nothing from it but the plain way of telling:\n{text}"


# == One thing after the other. An `item` is {"do": ..., "who"?: id, "wish"?: what somebody wants to be different} ==

WRITERS = {}


def writer(what):
    def keep(pair):
        WRITERS[what] = pair()
        return pair

    return keep


def ask(draft, item, small=False):
    """(the question, the form of the answer)"""
    return WRITERS[item["do"]][0](draft, item, small)


def take(draft, item, answer, last=False):
    """Puts an answer into the draft, and gives the items that have to follow. last: don't be picky any more."""
    return WRITERS[item["do"]][1](draft, item, answer, last) or []


@writer("place")
def _place():
    def question(draft, item, small):
        now = ""
        if item.get("wish"):
            fields = {key: draft[key] for key in ("title", "line", "about")}
            fields["places"] = [{"name": one["name"], "line": one["line"]} for one in draft["places"]]
            fields |= {"sleeps_in": draft["own"], "rent": "yes" if draft["rent"] else "no"}
            fields |= {"people_are_up": draft["day"], "story_begins": draft["begins"], "group": draft["group"]}
            fields["money"] = draft["money"]
            now = f"\n\nWhat there is now\n{json.dumps(fields, ensure_ascii=False)}"
        return (
            f"""Make up the place now, and not the people yet.
- wanted: first say in a few words what kind of place they asked for, and what has to be in it. All the rest is about this place and no other.
- title: the name of the place, two to four words.
- line: one short sentence that makes somebody want to look in, with a thing in it and something odd about it.
- about: three to five short, plain sentences everybody there would agree on. Where it is, what is broken, what people do all day, how they treat each other. No names and no secrets.
- places: two to four corners of it where people run into each other, each with one line that names two or three things standing there. Not where they sleep.
- sleeps_in: what everybody has there for themselves to sleep in.
- rent: do they pay for it?
- people_are_up: by day, or by night when it is a place that lives at night.
- story_begins: at what time of their day the story begins.
- money: what they pay with.
- group: what the group chat of everybody is called, one to three words.

{_sample(LANE, small)}{now}

{_wanted(draft, item, "Give all of it once more. Change what that needs, and leave the rest as it is, word for word.")}""",
            _form(
                wanted=_line(160),
                title=_line(40),
                line=_line(150),
                about=_line(500),
                places=_some(_form(name=_line(30), line=_line(120)), 2, 4),
                sleeps_in=_one(OWN),
                rent=_one(("yes", "no")),
                people_are_up=_one(DAYS),
                story_begins=_one(BEGINS),
                money=_one(MONEY),
                group=_line(24),
            ),
        )

    def answered(draft, item, answer, last):
        found, old = [], draft["places"]
        for one in several(answer, "places", 4):
            try:
                called = re.sub(r"^The ", "the ", name(one, "name", 40))  # it stands in the middle of sentences
            except Unusable:
                continue
            if same(called) not in [same(other["name"]) for other in found] + ["home", same(_own(draft))]:
                found.append({"name": called, "line": words(one, "line", 160, need=False)})
        if len(found) < 2 and not last or not found:
            raise Unusable("There have to be at least two different places, each with a name of its own.")
        new = {
            "title": words(answer, "title", 60),
            "line": words(answer, "line", 160),
            "about": words(answer, "about", 700),
            "own": choice(answer, "sleeps_in", OWN, "room"),
            "rent": choice(answer, "rent", ("yes", "no"), "yes") == "yes",
            "day": choice(answer, "people_are_up", DAYS, "by day"),
            "begins": choice(answer, "story_begins", BEGINS, "in the middle of their day"),
            "money": choice(answer, "money", MONEY, "coins"),
        }
        try:
            new["group"] = name(answer, "group", 30)
        except Unusable:
            new["group"] = GROUP
        if new["group"].casefold() in RESERVED | {same(one) for one in names(draft).values()}:
            new["group"] = GROUP
        # who stood at a corner that has another name now stands there still
        for i, one in enumerate(found):
            before = next((place for place in old if same(place["name"]) == same(one["name"])), None)
            if not before and i < len(old) and same(old[i]["name"]) not in [same(other["name"]) for other in found]:
                before = old[i]
            one["id"] = before["id"] if before else None
        for one in found:
            one["id"] = one["id"] or new_id(one["name"], {"home", *(other["id"] for other in found)}, "place")
        moved = {place["id"]: found[0]["id"] for place in old if place["id"] not in [one["id"] for one in found]}
        draft.update(new, places=[{key: one[key] for key in ("id", "name", "line")} for one in found])
        for one in draft["people"]:
            one["at"] = moved.get(one.get("at"), one.get("at"))
            if one.get("work"):
                one["work"]["at"] = moved.get(one["work"]["at"], one["work"]["at"])
        for one in draft["goods"]:
            one["at"] = moved.get(one["at"], one["at"])

    return question, answered


def _somebody(draft, answer):
    """One new person out of a cast, not written yet."""
    called = name(answer, "name", 24)
    if called.casefold() in RESERVED:
        raise Unusable(f"Nobody can be called {called}.")
    taken = [same(one["name"]) for one in draft["people"]] + [same(draft["group"])]
    if same(called) in taken:
        raise Unusable(f"There is a {called} already. Everybody needs a name of their own.")
    colors = [one["color"] for one in draft["people"]]
    return {
        "id": new_id(called, {one["id"] for one in draft["people"]}, "person"),
        "name": called,
        "age": _age(called, answer),
        "role": words(answer, "role", 60),
        "gist": words(answer, "gist", 200),
        "color": next((color for color in COLORS if color not in colors), COLORS[0]),
    }


def _age(called, answer):
    """Never made to fit: a child that is called 18 would still be written as a child."""
    age = answer.get("age")
    if isinstance(age, bool) or not isinstance(age, (int, float)) or not 18 <= age <= 120:
        raise Unusable(f"Everybody here is grown up, from 18 to 99. {called} has to be, too, in every line about them.")
    return int(age)


CAST = """- name: what the others call them. One word is best, and one that fits the place.{letters}
- age: 18 or older.
- role: what they do there all day, two to six words, like "carries tea up to the offices".
- gist: one plain sentence with a thing they want and a thing they hide, like "Wants the blue scooter from the corner shop, and hides that he lent the milk money to a friend"."""


@writer("cast")
def _cast():
    def question(draft, item, small):
        asked = _asked_for(draft)
        named = len(re.findall(r"\b(?:an?|the|some\w*)\s", draft["brief"], re.I))  # "a cook, a thief and a nun" are three
        most = min(MOST_PEOPLE, max(4 if small else 5, asked, named))
        return (
            f"""{_setting(draft)}

Now make up who lives there: {f"at least {asked}" if asked else "three or four" if small else "four or five"} people, or more when they asked for more. First everybody they asked for, then others who belong there. Ages from the twenties to the seventies, different work, different troubles. What one of them hides matters to another one.
- asked_for: first a list of everybody who stands in what they asked for, one by one, like "a cook". It's empty when they named nobody.
- people: everybody in asked_for is one of them, and they come first.
- who: which one of asked_for this is, in the same words, or "somebody new".
{_cast_lines(draft, 0)}

{_wanted(draft, item)}""",
            _form(
                asked_for=_some(_line(60), 0, MOST_PEOPLE),
                people=_some(
                    _form(who=_line(60), name=_line(20), age=AGE, role=_line(50), gist=_line(180)),
                    min(3, asked or 3),
                    most,
                ),
            ),
        )

    def answered(draft, item, answer, last):
        found, wrong = {**draft, "people": []}, None
        listed = answer.get("asked_for") if isinstance(answer.get("asked_for"), list) else []
        listed = [_plainly(one) for one in listed if isinstance(one, str) and _plainly(one)]
        for one in several(answer, "people", MOST_PEOPLE):
            try:
                new = _somebody(found, one)
            except Unusable as error:
                wrong = wrong or error
                continue
            who = _plainly(one["who"]) if isinstance(one.get("who"), str) else ""
            if who in listed and not _speaks_of(who, new):  # or nobody finds the cook when they should get meaner
                new["role"] = tidy(f"{who}, {new['role']}", 60)
            found["people"].append(new)
        if wrong and not last:
            raise wrong
        missing = [one for one in listed if not any(_speaks_of(one, new) for new in found["people"])]
        if missing and not last:
            raise Unusable(f"Nobody in people is this one they asked for: {missing[0]}.")
        least = FEWEST if last else min(3, _asked_for(draft) or 3)
        if len(found["people"]) < least:
            raise wrong or Unusable(f"There have to be at least {least} people.")
        draft["people"] = found["people"]

    return question, answered


def _cast_lines(draft, begin=None):
    """begin: how many letters are used up already. None: this person has a name."""
    letters = "" if begin is None else ", ".join(draft["letters"][begin:])
    return CAST.replace("{letters}", f" When they gave no name, one that begins with {letters}." if letters else "")


def _plainly(asked):
    """ "The cook who hides something" is a cook, and "somebody who snores" is known by the snoring."""
    asked = re.sub(r"^(a|an|the|one|some)\s+", "", tidy(asked, 60), flags=re.I)
    who, *more = re.split(r"\s+(?:who|that)\s+|\s+(?=(?:with|in|on|from|to|for)\b)|[,.;:(]", asked, maxsplit=1)
    anybody = re.fullmatch(r"(somebody|someone|person|man|woman|guy|passenger|one|people)( new)?", who.strip(), re.I)
    return (more[0] if anybody and more else "" if anybody else who).strip(" .,;:)")


def _speaks_of(asked, one):
    """Do the name or the role say that this is the cook? Only a guess by the last word, so nothing depends on it for good."""
    asked = re.findall(r"\w+", asked.casefold())
    return not asked or asked[-1][:5] in f"{one['name']} {one['role']}".casefold()


NUMBERS = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8}


def _asked_for(draft):
    """How many people somebody asked for, if they said it in so many words."""
    found = re.search(r"\b(two|three|four|five|six|seven|eight|[2-8])\s+(?:\w+\s+){0,2}?(?:people|persons|folks|friends"
                      r"|neighbou?rs|sisters|brothers|strangers|roommates|flatmates|characters)\b", draft["brief"], re.I)
    if not found:
        return 0
    word = found[1].lower()
    return NUMBERS.get(word) or int(word)


@writer("somebody_new")
def _somebody_new():
    def question(draft, item, small):
        return (
            f"""{_setting(draft)}

Who lives there already
{_everybody(draft)}

Make up one new person. What they hide matters to somebody who is there already.
- who: whom they asked for, in the same words, like "a nurse", or "somebody new" when they didn't say.
{_cast_lines(draft, len(draft["people"]))}

{_wanted(draft, item)}""",
            _form(who=_line(60), name=_line(20), age=AGE, role=_line(50), gist=_line(180)),
        )

    def answered(draft, item, answer, last):
        new = _somebody(draft, answer)
        who = _plainly(answer["who"]) if isinstance(answer.get("who"), str) else ""
        said = {"name": item.get("wish", ""), "role": ""}
        if who and _speaks_of(who, said) and not _speaks_of(who, new):  # only what they really said
            new["role"] = tidy(f"{who}, {new['role']}", 60)
        draft["people"].append(new)
        thread = f"{new['name']} is new here and has no secret yet. This one has to have {new['name']} in it."
        return [
            {"do": "person", "who": new["id"]},
            {"do": "meet", "who": new["id"]},
            {"do": "thread", "wish": thread, "new": True},
        ]

    return question, answered


@writer("person")
def _person():
    def question(draft, item, small):
        me, others = person(draft, item["who"]), names(draft, item["who"])
        most = 700 if small else 1000
        who = {"name": _line(20), "age": AGE, "role": _line(50), "gist": _line(180)} if item.get("wish") else {}
        now = ""
        if item.get("wish"):
            # A small AI would only write the old soul down once more
            fields = {key: me[key] for key in ("name", "age", "role", "gist", *(() if small else ("soul", "about"))) if key in me}
            now = f"\n\nWhat there is now\n{json.dumps(fields, ensure_ascii=False)}"
        return (
            f"""{_setting(draft)}

The others
{_everybody(draft, item["who"])}

Now write {me["name"]}, {me["age"]}, {me["role"]}. {me["gist"]}
{_cast_lines(draft) + chr(10) if who else ""}- soul: six to nine short sentences to {me["name"]}, who reads them as "you". Where you are from, what you want, what you do when somebody annoys you, how you talk, one odd habit, and what you would never say out loud. Only what stays true for months. No prices and no rules.
- about: one or two sentences about {me["name"]} for whoever watches, without the secret.
- knows: for each of the others one short sentence to {me["name"]} about what the two of them do to each other, like "She scolds you and then puts food in front of you."
- works, work, work_at, paid: when, what, where and how. Work is what they do for their money, two to six words. Nearly everybody works.
- purse: how much money they have when the story begins.
- begins_at: where they are when the story begins.
- good_with: writing means they keep notes, computers that they can use one. Most people are good with nothing special.

{_sample(SOUL, small)}{now}

{_wanted(draft, item, f'Write {me["name"]} once more. The first sentences of soul show it, in things {me["name"]} does to others, and all of soul speaks to {me["name"]} as "you", like "You never say thank you." Whatever has nothing to do with it stays.')}""",
            _form(
                **who,
                soul=_line(most),
                about=_line(240),
                knows=_form(**{one: _line(120) for one in others}),
                works=_one((*HOURS, NO_WORK)),
                work=_line(50),
                work_at=_one(_places(draft).values()),
                paid=_one(PAY),
                purse=_one(PURSE),
                begins_at=_one((*_places(draft).values(), _own(draft))),
                good_with=_one(CAN),
            ),
        )

    def answered(draft, item, answer, last):
        me, places = person(draft, item["who"]), _places(draft)
        soul = words(answer, "soul", 1100)
        if not re.search(r"\byou\b", soul, re.I) and not last:
            raise Unusable(f'Write soul to {me["name"]}, as "you": "You are from the coast. You never sit down."')
        if len(re.findall(r"\b(?:I|I'm|my|me)\b", _unquoted(soul))) > 1 and not last:
            raise Unusable(f'{me["name"]} is "you" in every sentence of soul, and never "I" or "my".')
        if item.get("wish"):
            _become(draft, me, answer)
        knows, said = {}, answer.get("knows") if isinstance(answer.get("knows"), dict) else {}
        for one, other in ((one, person(draft, one)) for one in names(draft, me["id"])):
            line = tidy(said[one], 140) if isinstance(said.get(one), str) else ""
            knows[one] = line or (me.get("knows") or {}).get(one) or _in_short(other)
        when = choice(answer, "works", (*HOURS, NO_WORK), NO_WORK)
        what = words(answer, "work", 60, need=False)
        idle = sum(one is not me and "soul" in one and not one["work"] for one in draft["people"])
        if idle >= max(1, len(draft["people"]) // 4):  # somebody has to earn what the others buy
            when = list(HOURS)[idle % len(HOURS)] if when == NO_WORK else when
            what = what if any(letter.isalpha() for letter in what) else me["role"].split(", ")[-1]
        first = draft["places"][0]["id"]
        me.update(
            soul=soul,
            about=words(answer, "about", 300, need=False) or tidy(me["role"], 300),
            knows=knows,
            work=None
            if when == NO_WORK or not any(letter.isalpha() for letter in what)
            else {
                "what": what[0].lower() + what[1:].rstrip("."),
                "at": pick(answer.get("work_at"), places) or first,
                "when": when,
                "paid": choice(answer, "paid", PAY, "fairly"),
            },
            purse=choice(answer, "purse", PURSE, "just enough"),
            at=pick(answer.get("begins_at"), places | {"home": _own(draft)}) or first,
            can=choice(answer, "good_with", CAN, "nothing special"),
        )
        if item.get("gone"):
            _forget_about(draft, me, _Mentions(item["gone"], names(draft).values()))
            if not me["soul"]:
                raise Unusable("Write about them and nobody else.")

    return question, answered


def _unquoted(text):
    return re.sub(r'"[^"]*"|“[^”]*”', "", text)


def _in_short(one):
    return f"{one['role'][0].upper()}{one['role'][1:]}."


def _become(draft, me, answer):
    """Somebody who gets another name, age or role. They keep their id, and with it their face."""
    try:
        called = name(answer, "name", 24)
    except Unusable:
        called = me["name"]
    taken = [same(one) for one in names(draft, me["id"]).values()] + [same(draft["group"])]
    if same(called) in taken or called.casefold() in RESERVED:
        called = me["name"]
    age = _age(called, answer) if "age" in answer else me["age"]
    role, gist = words(answer, "role", 60, need=False), words(answer, "gist", 200, need=False)
    if called != me["name"]:
        rename(draft, me["id"], called)
    me.update(age=age, role=role or me["role"], gist=gist or me["gist"])


@writer("meet")
def _meet():
    def question(draft, item, small):
        new, others = person(draft, item["who"]), names(draft, item["who"])
        return (
            f"""{_setting(draft)}

Who lives there
{_everybody(draft)}

{new["name"]} is new in this world. What does each of the others think of {new["name"]}? For each of them one short sentence, written to them as "you", like "She scolds you and then puts food in front of you." """.rstrip(),
            _form(**{one: _line(120) for one in others}),
        )

    def answered(draft, item, answer, last):
        new = person(draft, item["who"])
        for one in draft["people"]:
            if one is not new and "knows" in one:
                said = answer.get(one["id"])
                one["knows"][new["id"]] = (tidy(said, 140) if isinstance(said, str) else "") or _in_short(new)

    return question, answered


@writer("goods")
def _goods():
    def question(draft, item, small):
        now = ""
        if item.get("wish"):
            fields = {
                "goods": [{"name": one["name"], "kind": one["kind"]} for one in draft["goods"]],
                "jobs": draft["jobs"],
            }
            now = f"\n\nWhat there is now\n{json.dumps(fields, ensure_ascii=False)}"
        return (
            f"""{_setting(draft)}

Who lives there
{chr(10).join(f"- {one['name']}, {one['role']}" for one in draft["people"])}

Now what can be bought there, and what hangs on the notice board.
- goods: two to four things to eat and drink, the names with "a" or "some" in front, like "a cup of tea". At least one of them is a snack or a meal. sold_by is who gets the money.
- jobs: {"four" if small else "six"} small odd jobs anybody can take. Each of them is done by writing a few lines and handing them in, like "Write a polite notice for the broken lift, three lines that make people laugh". A sign, a rhyme, a letter, a list, a name for something. No secrets, everybody reads the board.{now}

{_wanted(draft, item, "Give all of it once more, with what that changes.")}""",
            _form(
                goods=_some(
                    _form(
                        name=_line(30),
                        kind=_one(GOODS),
                        at=_one(_places(draft).values()),
                        sold_by=_one((*names(draft).values(), "nobody")),
                    ),
                    2,
                    4,
                ),
                jobs=_some(_form(what=_line(140), size=_one(JOBS)), 3, 4 if small else 6),
            ),
        )

    def answered(draft, item, answer, last):
        goods, jobs, places = [], [], _places(draft)
        for one in several(answer, "goods", 5):
            called = tidy(one.get("name") or "", 200)
            try:
                called = name({"name": called[:1].lower() + called[1:]}, "name", 40)
            except Unusable:
                continue
            if same(called) not in [same(other["name"]) for other in goods]:
                goods.append(
                    {
                        "name": called,
                        "kind": choice(one, "kind", GOODS, "snack"),
                        "at": pick(one.get("at"), places) or draft["places"][0]["id"],
                        "by": pick(one.get("sold_by"), names(draft)),
                    }
                )
        for one in several(answer, "jobs", 8):
            what = tidy(one.get("what") or "", 160)
            if sum(map(str.isalpha, what)) > 5 and same(what) not in [same(other["what"]) for other in jobs]:
                jobs.append({"what": what, "size": choice(one, "size", JOBS, "middle")})
        if not last and (not goods or len(jobs) < 2):
            raise Unusable("There have to be at least two goods and three jobs, all of them different.")
        draft["goods"], draft["jobs"] = goods, jobs
        feed(draft)

    return question, answered


def feed(draft):
    """Nobody can live on tea alone."""
    if not any(one["kind"] != "drink" for one in draft["goods"]):
        at = draft["goods"][0]["at"] if draft["goods"] else draft["places"][0]["id"]
        draft["goods"].append({"name": "some bread and cheese", "kind": "snack", "at": at, "by": None})


@writer("thread")
def _thread():
    def question(draft, item, small):
        there = draft["threads"]
        old = "\n".join(f"{i}. {one['about']}" for i, one in enumerate(there, 1))
        left = [one["name"] for one in draft["people"] if one["id"] not in _in_threads(draft)]
        wish = bool(item.get("wish"))
        change = bool(there) and wish and not item.get("new")
        days = "" if small else " {day-2} is the name of the day two days ago, {day+3} of the one in three days."
        return (
            f"""{_setting(draft)}

Who lives there
{_everybody(draft)}

{f"Secrets there are already{chr(10)}{old}" if old else "There is no secret yet."}

{"Write the secret that has to be different, or a new one." if change else "Make up one more secret, a different one."} Something small that really happened, with a thing in it one can touch. Cut the truth in pieces and give each piece to somebody else, so that it only comes out when they talk.{f" Somebody of {', '.join(left)} should have a piece." if left and not wish else ""}
{"- instead_of: the number of the secret this one takes the place of, or new." + chr(10) if change else ""}- about: what really happened, one sentence. Nobody there gets to see it.
- pieces: two to four. who knows it, and what they know: one or two sentences to them as "you", with the names of the others. What you did, saw, found, heard or owe, and on which day. The one who did it also reads who must not hear of it. Nobody gets the whole truth but them.{days}
- text: the first message somebody sends because of it, short, as people text. It doesn't give the secret away.

{_sample(PIECES, small)}

{_wanted(draft, item)}""",
            _form(
                **({"instead_of": _one(("new", *(str(i) for i in range(1, len(there) + 1))))} if change else {}),
                about=_line(160),
                pieces=_some(_form(who=_some(_one(names(draft).values()), 1, 3), what=_line(230)), 2, 4),
                text=_form(
                    **{"from": _one(names(draft).values()), "to": _one(_can_be_texted(draft).values())}, say=_line(140)
                ),
            ),
        )

    def answered(draft, item, answer, last):
        pieces, gone = [], _Mentions(item["gone"], names(draft).values()) if item.get("gone") else None
        for one in several(answer, "pieces", 4):
            told = one.get("who") if isinstance(one.get("who"), list) else [one.get("who")]
            who = list(dict.fromkeys(filter(None, (pick(called, names(draft)) for called in told if called))))
            what = words(one, "what", 240, need=False, days=True)
            if gone and gone.search(what):
                continue
            if who and any(letter.isalpha() for letter in what) and what not in [other["what"] for other in pieces]:
                pieces.append({"who": who, "what": what})
        if len({who for piece in pieces for who in piece["who"]}) < 2:
            raise Unusable("The pieces have to go to at least two different people who live there.")
        new = {"about": words(answer, "about", 200), "pieces": pieces, "texts": []}
        text = answer.get("text") if isinstance(answer.get("text"), dict) else {}
        sender, to = pick(text.get("from"), names(draft)), pick(text.get("to"), _can_be_texted(draft))
        say = words(text, "say", 200, need=False, days=True)
        if sender and to and sender != to and any(letter.isalnum() for letter in say):
            new["texts"].append({"from": sender, "to": to, "say": say})
        number = str(answer.get("instead_of") or "")
        if item.get("wish") and not item.get("new") and number.isdigit() and 1 <= int(number) <= len(draft["threads"]):
            draft["threads"][int(number) - 1] = new
        else:
            draft["threads"] = [*draft["threads"], new][-MOST_THREADS:]

    return question, answered


def _in_threads(draft):
    return {who for thread in draft["threads"] for piece in thread["pieces"] for who in piece["who"]}


def _can_be_texted(draft):
    """Everybody, and the group when there is one. It needs three people."""
    return names(draft) | ({"*": draft["group"]} if len(draft["people"]) > 2 else {})


# == Talking ==


def talk(draft, said, questions, small=False):
    """Before anything is written. questions: how many it may still ask."""
    return (
        f"""{said}

You are "maker" in this talk. Find out what world they want. {
            "You have asked enough, so ready is yes."
            if not questions
            else "Ask them one question about something they have said, or begin when you know enough. You can make up "
            "everything they don't say."
        }
- say: what you say to them now, one to three short sentences, warm and curious.{
            " When you ask, ask one thing only that they haven't told you yet and that is fun to answer, like who else lives "
            "there, what somebody wants to get back, or what went wrong last week. Never say back to them what they have said."
            if questions
            else " Say that you begin now. No question."
        }
- ready: yes when you begin to write now, no when you wait for their answer.""",
        _form(say=_line(320), ready=_one(("yes", "no") if questions else ("yes",))),
    )


def change(draft, said, writing=False):
    """When there is something already."""
    can = [one for one in CHANGES if _possible(draft, one)]
    return (
        f"""The world so far
{tell(draft)}

What was said
{said}

You are "maker" in this talk. {"You are still writing the rest of it. " if writing else ""}Read what they said last.
- say: one or two short sentences to them: what you will change now, or the answer to their question. Don't tell them secrets they haven't asked for.
- changes: what has to be written once more because of what they said last. An empty list when they only asked or thanked you.
  what: {"; ".join(f"{one} when {CHANGES[one]}" for one in can)}
  who: whom it is about, or nobody
  how: what should be different, one sentence with everything they said about it""",
        _form(
            say=_line(300),
            changes=_some(
                _form(what=_one(can), who=_one((*names(draft).values(), "nobody")), how=_line(240)), 0, 4
            ),
        ),
    )


def _possible(draft, what):
    """Only what can be done now is offered at all."""
    written = [one for one in draft["people"] if "soul" in one]
    return {
        "change_person": bool(draft["people"]),
        "add_person": 0 < len(draft["people"]) < MOST_PEOPLE,
        "remove_person": len(draft["people"]) > FEWEST,
        "change_place": bool(draft["title"]),
        "change_shop_and_jobs": bool(written),
        "change_secrets": bool(written),
    }[what]


def changes(draft, answer, said):
    """What an answer wants to have changed: [(what, who or None, wish)]. Anything that can't be done is left out."""
    found = []
    for one in several(answer, "changes", 4):
        what = choice(one, "what", CHANGES, None)
        who = pick(one.get("who"), names(draft)) if isinstance(one.get("who"), str) else None
        if not what or not _possible(draft, what) or what in ("change_person", "remove_person") and not who:
            continue
        if what == "add_person" or (what, who) not in [(before, whom) for before, whom, _ in found]:
            how = words(one, "how", 300, need=False)
            found.append((what, who, f'{how}\nThey said: "{cut(said, 1000)}"'.strip()))
    return found


# == Names and people that come and go ==

SHORT = r"(?<!\bMr\.)(?<!\bMrs\.)(?<!\bMs\.)(?<!\bDr\.)(?<!\bSt\.)"  # after these a sentence goes on
CHOSEN = ("id", "at", "by", "from", "to", "who", "color", "kind", "size", "when", "paid", "purse", "can")  # no texts
NO_NAME = {"old", "big", "little", "young", "the", "miss", "aunt", "uncle", "doctor", "captain", "mister", "father",
           "sister", "brother", "mother", "mrs", "mr", "dr"}


def _called(draft, who):
    """What this person is called in the texts: the whole name, and its first real word if that is nobody else's. So
    Old Ida is also Ida, and Mrs. Patel is Patel."""
    whole = person(draft, who)["name"]
    first = next((one for one in (part.strip(".,") for part in whole.split()) if one.casefold() not in NO_NAME), whole)
    others = [part.strip(".,").casefold() for one in names(draft, who).values() for part in one.split()]
    return [whole] + ([first] if len(first) > 2 and first != whole and first.casefold() not in others else [])


class _Mentions:
    """Finds somebody in a text by what they are called. The Ida in Old Ida isn't found when Old Ida is another one."""

    def __init__(self, called, others):
        self.called = set(called)
        words = sorted({*called, *others}, key=len, reverse=True)
        self.any = re.compile(rf"(?<!\w)(?:{'|'.join(map(re.escape, words))})(?!\w)")

    def search(self, text):
        return any(found[0] in self.called for found in self.any.finditer(text))

    def sub(self, text, called):
        return self.any.sub(lambda found: called if found[0] in self.called else found[0], text)


# How long a text may be. "name" is that of something in the shop, "say" and "what" may have a {day-1} in them
MOST = {"title": 60, "line": 160, "about": 900, "group": 30, "goods.name": 40, "jobs.what": 160, "threads.about": 200,
        "threads.pieces.what": 240, "threads.texts.say": 200, "places.name": 40, "places.line": 160, "people.role": 60,
        "people.gist": 200, "people.soul": 1100, "people.about": 300, "people.knows": 140, "people.work.what": 60}


def rename(draft, who, called):
    """In every text at once. Their id stays, so their face and what others think of them stay too."""
    find = _Mentions(_called(draft, who), names(draft, who).values())

    def walk(value, where):
        if isinstance(value, str):
            new, most = find.sub(value, called), MOST.get(where) or MOST[where.rpartition(".")[0]]
            if new == value:
                return value
            is_name = where in ("group", "goods.name", "places.name")
            return name({where: new}, where, most) if is_name else tidy(new, most, days=where.startswith("threads."))
        if isinstance(value, list):
            return [walk(one, where) for one in value]
        if isinstance(value, dict):
            return {key: one if key in CHOSEN else walk(one, f"{where}.{key}") for key, one in value.items()}
        return value

    for part in ("title", "line", "about", "group", "places", "goods", "jobs", "threads"):
        draft[part] = walk(draft[part], part)
    for one in draft["people"]:
        one.update(walk({key: value for key, value in one.items() if key != "name"}, "people"))
    person(draft, who)["name"] = called


def _without(text, find):
    """The same text without the sentences in which somebody stands."""
    return " ".join(one for one in re.split(rf"(?<=[.!?…]){SHORT}\s+", text) if not find.search(one))


def _forget_about(draft, one, find):
    """Nobody waits for an AI to forget somebody. Whatever they said about them is gone at once."""
    for key in ("soul", "about", "gist"):
        if key in one:
            one[key] = _without(one[key], find)
    one["role"] = "lives here" if find.search(one["role"]) else one["role"]
    if one.get("work") and find.search(one["work"]["what"]):
        one["work"]["what"] = "help out"
    if "knows" in one:
        one["knows"] = {other: _without(line, find) or _in_short(person(draft, other))
                        for other, line in one["knows"].items() if person(draft, other)}


def remove(draft, who):
    """Takes somebody out everywhere. Gives the items for what has to be written once more because too little is left."""
    gone, called = person(draft, who), _called(draft, who)
    find = _Mentions(called, names(draft, who).values())
    add_to_brief(draft, f"{gone['name']} isn't part of it any more.")
    draft["people"] = [one for one in draft["people"] if one is not gone]
    draft["about"] = _without(draft["about"], find) or draft["about"]
    draft["line"] = _without(draft["line"], find) or tidy(_without(draft["about"], find) or draft["title"], 160)
    before = {one["id"]: one["gist"] for one in draft["people"]}
    for one in draft["people"]:
        _forget_about(draft, one, find)
    for one in draft["places"]:
        one["line"] = _without(one["line"], find)
    for one in draft["goods"]:
        one["by"] = None if one["by"] == who else one["by"]
    kept = []
    for thread in draft["threads"]:
        pieces = [
            {**piece, "who": [one for one in piece["who"] if one != who]}
            for piece in thread["pieces"]
            if not find.search(piece["what"])
        ]
        pieces = [piece for piece in pieces if piece["who"]]
        texts = [text for text in thread["texts"] if who not in (text["from"], text["to"])]
        texts = [text for text in texts if not find.search(text["say"]) and (text["to"] != "*" or _in_a_group(draft))]
        if len({one for piece in pieces for one in piece["who"]}) > 1 and not find.search(thread["about"]):
            kept.append({**thread, "pieces": pieces, "texts": texts})
    lost, draft["threads"] = len(draft["threads"]) - len(kept), kept
    draft["jobs"] = [one for one in draft["jobs"] if not find.search(one["what"])]
    draft["goods"] = [one for one in draft["goods"] if not find.search(one["name"])]
    if draft["goods"] or draft["jobs"]:
        feed(draft)
    wish = "What they wanted or hid had to do with somebody who has moved away. Give them something else to want and hide."
    again = [
        {"do": "person", "who": one["id"], "wish": wish, "gone": called}
        for one in draft["people"]
        if "soul" in one and (not one["gist"] or len(one["soul"]) < 150)
    ]
    for one in draft["people"]:  # until that's written, and for whoever isn't written at all yet
        one["gist"] = one["gist"] or f"Has lost somebody who moved away. {_without(before[one['id']], find)}".strip()
    return again + [{"do": "thread", "gone": called}] * min(lost, 2)


def _in_a_group(draft):
    return len(draft["people"]) > 2


# == When the AI can't do it after all ==


def makeshift(draft, item):
    """Something short that fits, so that one bad answer doesn't end a whole world. True when it helped."""
    if item["do"] == "person":
        me = person(draft, item["who"])
        if me.get("soul"):  # what was there before is better than this
            return True
        me.update(
            soul=f"You are {me['name']}. {_in_short(me)} What the others would say about you if they knew: {me['gist']}",
            about=_in_short(me),
            knows={one: _in_short(person(draft, one)) for one in names(draft, me["id"])},
            work=None,
            purse="just enough",
            at=draft["places"][0]["id"],
            can="nothing special",
        )
        return True
    if item["do"] == "meet":
        WRITERS["meet"][1](draft, item, {}, True)
        return True
    if item["do"] == "goods":
        if not draft["goods"]:
            draft["goods"] = [
                {"name": "a cup of tea", "kind": "drink", "at": draft["places"][0]["id"], "by": None},
                {"name": "some soup", "kind": "meal", "at": draft["places"][0]["id"], "by": None},
            ]
        return True
    return item["do"] == "thread"


# == The files ==


def begins(draft):
    return clock(DAYS[draft["day"]][0] + BEGINS[draft["begins"]])


def written(draft):
    """Is everybody written, so that this could be a world?"""
    return bool(draft["title"] and len(draft["people"]) >= FEWEST and all("soul" in one for one in draft["people"]))


def texts(draft):
    """The files of the folder: {"world.yaml", "world.md", "people": {id: {"person.yaml", "soul.md"}}}."""
    up, bed = DAYS[draft["day"]]
    sign, one, many, _ = MONEY[draft["money"]]
    ids = set()
    world = {
        "title": draft["title"],
        "line": draft["line"],
        "language": "plain English only, short, the way people text",
        "hours": {"morning": clock(up), "night": clock(bed)},
        "begins": begins(draft),
        "money": {"sign": sign, "one": one, "many": many},
    }
    if draft["rent"]:
        world["rent"] = {"each_day": coins(draft, RENT), "at": clock(up - 30), "nights_unpaid": 2}
    world["places"] = {one["id"]: {"name": one["name"]} | ({"line": one["line"]} if one["line"] else {})
                       for one in draft["places"]}
    world["places"]["home"] = {"name": _own(draft), "private": True}
    if draft["goods"]:
        world["shop"] = {}
        for one in draft["goods"]:
            price, energy = GOODS[one["kind"]]
            id = new_id(re.sub(r"^(an?|some|the)\s+", "", one["name"], flags=re.I), ids, "good")
            ids.add(id)
            world["shop"][id] = {"name": one["name"], "price": coins(draft, price), "energy": energy, "at": one["at"]}
            world["shop"][id] |= {"paid_to": one["by"]} if one["by"] else {}
    if draft["jobs"]:
        world["jobs"] = [
            {"what": one["what"], "pay": coins(draft, JOBS[one["size"]])} | ({"again": again} if again else {})
            for one, again in zip(draft["jobs"], AGAIN)
        ]
    if _in_a_group(draft):
        world["chats"] = [{"name": draft["group"], "who": list(names(draft))}]
    opening = [{"knows": piece["who"], "what": piece["what"]}
               for thread in draft["threads"] for piece in thread["pieces"]]
    opening += [{"text": text | {"to": draft["group"] if text["to"] == "*" else text["to"]}}
                for thread in draft["threads"] for text in thread["texts"]
                if text["to"] != "*" or _in_a_group(draft)]
    if opening:
        world["opening"] = opening
    return {
        "world.yaml": yaml(world),
        "world.md": draft["about"] + "\n",
        "people": {one["id"]: {"person.yaml": yaml(_facts(draft, one)), "soul.md": _paragraphs(one["soul"])}
                   for one in draft["people"]},
    }


def _facts(draft, one):
    facts = {
        "name": one["name"],
        "age": one["age"],
        "role": one["role"],
        "about": one["about"],
        "purse": coins(draft, PURSE[one["purse"]]),
        "at": one["at"],
        "color": one["color"],
    }
    if one["work"]:
        up = DAYS[draft["day"]][0]
        facts["work"] = {
            "what": one["work"]["what"],
            "at": one["work"]["at"],
            "pays_hour": coins(draft, PAY[one["work"]["paid"]]),
            "hours": [f"{clock(up + begin)}-{clock(up + end)}" for begin, end in HOURS[one["work"]["when"]]],
        }
    if CAN[one["can"]]:
        facts["can"] = CAN[one["can"]]
    facts["knows"] = {who: one["knows"].get(who) or _in_short(person(draft, who)) for who in names(draft, one["id"])}
    return facts


def _paragraphs(soul):
    """One sentence on each line, like in the worlds that people have written."""
    return re.sub(rf"(?<=[a-z][.!?]){SHORT} (?=[A-Z])", "\n", soul) + "\n"


def yaml(data, deep=0):
    """YAML that a person can read and change. Every text stands in quotes, so none of it can mean something else."""
    lines, before = [], "  " * deep
    for key, value in data.items():
        if isinstance(value, dict):
            lines += [f"{before}{key}:", yaml(value, deep + 1)] if value else []
        elif isinstance(value, list) and value and isinstance(value[0], dict):
            lines.append(f"{before}{key}:")
            lines += [f"{before}  - {_flow(one)}" for one in value]
        else:
            lines.append(f"{before}{key}: {_flow(value)}")
    return "\n".join(lines) + ("" if deep else "\n")


def _flow(value):
    if isinstance(value, dict):
        return "{ " + ", ".join(f"{key}: {_flow(one)}" for key, one in value.items()) + " }"
    if isinstance(value, list):
        return "[" + ", ".join(_flow(one) for one in value) + "]"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    return json.dumps(value, ensure_ascii=False)


def view(draft):
    """What the page shows while it is being written."""
    return {
        "title": draft["title"],
        "line": draft["line"],
        "begins": begins(draft),
        "people": [{key: one[key] for key in ("id", "name", "role", "color")} for one in draft["people"]],
        "places": [{"name": one["name"], "line": one["line"]} for one in draft["places"]],
    }
