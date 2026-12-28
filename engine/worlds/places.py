"""Where people are, how tired they are, and when they sleep.

Steps: go, rest, sleep. Activities: up, rest, go, sleep. Parts of the page: the hour and the place, the energy.
"""

import json

from .reads import part
from .steps import (
    ACTIVITIES,
    HOUR,
    KINDS,
    MINUTE,
    NAMES,
    Activity,
    Field,
    No,
    Offer,
    Step,
    Wake,
    add,
    crowd,
    hhmm,
    listed,
    next_time,
)
from .store import balance
from .world import between

WALK_SECONDS = 75
TIRED, WORN_OUT = 40, 20
FOOD = 100  # whoever is tired eats first, and only the bed at night comes before that
NAP_ENERGY, NAP_HOURS = 45, 3  # how far and how long somebody sleeps in the middle of the day
ROUGH = 0.5  # how much of a good night is left on a bench
EVENING, EARLY_EVENING = 60, 150  # minutes before the night in which one may go to bed, and may when tired
NEW_HERE = 3  # so many looks at the beginning nobody sits down
RESTING = 0.25  # how much of a sleep sitting down is


# == Who is where ==


def here(m, who=None):
    """Who else is in the same place, in the order of the world. In a private place nobody is."""
    row = m.row(who)
    if m.world.places[row["place"]].private or row["activity"] == "go":
        return []
    found = {
        one[0]
        for one in m.db.execute(
            "SELECT id FROM person WHERE place=? AND activity<>'go' AND id<>?", (row["place"], row["id"])
        )
    }
    return [one for one in m.world.people if one in found]


def asleep(m, who):
    return m.row(who)["activity"] == "sleep"


def called(world, place, mine=True):
    """The name of a place. "Their own room" is "your own room" to whoever lives in it."""
    name = world.places[place].name
    return "your " + name[6:] if mine and name.casefold().startswith("their ") else name


def in_place(world, place, mine=True):
    return f"{'in' if world.places[place].private else 'at'} {called(world, place, mine)}"


def _places(m):
    """Where somebody could go from here."""
    row = m.row()
    return {
        place: called(m.world, place)
        for place in m.world.places
        if place != row["place"] and (not m.world.places[place].private or row["has_room"])
    }


NAMES["place"] = _places
KINDS["place"] = "other place"


# == go ==


def _offer_go(m):
    there = _places(m)
    if not there:
        return None
    hungry = {place: name for place, name in there.items() if place in _where_to_eat(m)}
    if hungry:
        return Offer(f"walk to {listed(hungry.values(), 'or')}, to eat.", {"place": list(hungry.values())}, FOOD, True)
    return Offer(f"walk to {crowd(there.values(), 'or')}.", {"place": list(there.values())}, 48)


def _where_to_eat(m):
    """Where somebody who is tired finds something they can pay. Nowhere, if that is right here."""
    if m.energy() >= TIRED:
        return set()
    coins = balance(m.db, f"purse:{m.who}")
    shops = {good.at for good in m.world.shop.values() if good.price <= coins}
    return set() if m.row()["place"] in shops else shops


def _go(m, place):
    row = m.row()
    for one in here(m):
        m.tell(one, "go", f"{m.me.name} left for {called(m.world, place, False)}.", by=m.who)
    m.begin("go", m.now.t + WALK_SECONDS * 1000)
    m.db.execute("UPDATE person SET place=? WHERE id=?", (place, m.who))
    m.event("go", f"{m.me.name} went to {called(m.world, place, False)}.", m.who, place=place)
    return f"You left {called(m.world, row['place'])} and walked to {called(m.world, place)}."


def _arrive(m, row, detail, cut):
    m._be("up", None, {})
    for one in here(m):
        m.tell(one, "go", f"{m.me.name} came to {called(m.world, row['place'], False)}.", by=m.who)
    if not cut:
        m.wake(m.who, "arrived")


# == rest ==


def _offer_rest(m):
    if m.db.execute("SELECT count(*) FROM look WHERE who=?", (m.who,)).fetchone()[0] <= NEW_HERE:
        return None  # a story doesn't begin with five people who do nothing
    return Offer(
        "do nothing for some minutes. A good answer when there is nothing new to say.", {"minutes": (5, 120, 20)}, 42
    )


def _rest(m, minutes):
    row = m.row()
    if row["activity"] == "work":  # they only have nothing to say, and don't mean to lose their wages
        return "You went on with your work."
    if row["until"] and ACTIVITIES[row["activity"]].state == "busy":  # nor what a module gives at the end
        return "You went on with what you were doing."
    minutes = max(5, min(120, minutes))
    m.begin("rest", m.now.t + minutes * MINUTE)
    return f"You did nothing for {minutes} minutes."


def _rested(m, row, detail, cut):
    if not cut:
        m.wake(m.who, "rested")


# == sleep ==


def night(m):
    return between(m.now.minute, m.world.night, m.world.morning)


def _evening(m):
    before = EARLY_EVENING if m.energy() < TIRED else EVENING
    return between(m.now.minute, (m.world.night - before) % 1440, m.world.morning)


def _offer_sleep(m):
    energy = m.energy()
    if not _evening(m) and energy >= WORN_OUT:
        return None
    row, home = m.row(), m.world.home
    where = (
        "go to your room and sleep"
        if home and row["has_room"]
        else f"lie down {in_place(m.world, row['place'])} and sleep, as well as one can there"
    )
    if _evening(m):
        working = any(between(m.now.minute, *hours) for hours in (m.me.work.hours if m.me.work else ()))
        weight = 102 if night(m) and not working else 62 if energy < TIRED else 44
        return Offer(f"{where} until the morning.", {}, weight)
    return Offer(f"{where} for an hour or two.", {}, 90)


def _sleep(m):
    if not _evening(m) and m.energy() >= WORN_OUT:
        raise No(f"It's {m.now.clock} and you're not tired enough to sleep.")
    lie_down(m)
    return "You went to sleep."


def morning(m):
    """When this person gets up after the night: a little different for everybody, but not too late for their work."""
    latest = 40
    if m.me.work:
        starts = [(start - m.world.morning) % 1440 for start, _ in m.me.work.hours]
        latest = min([latest, *starts])
    minutes = m.chance(f"morning|{m.who}|{m.now.date}").randint(0, latest)
    return next_time(m.now, (m.world.morning + minutes) % 1440, m.zone)


def lie_down(m, dropped=False):
    """Sleep: in their own room if they have one, else where they are. dropped: fell asleep on the spot, with no
    energy left."""
    row, home = m.row(), m.world.home
    at_home = bool(home and row["has_room"] and not dropped) or m.world.places[row["place"]].private
    if at_home and row["place"] != home:
        for one in here(m):
            m.tell(one, "go", f"{m.me.name} went home to sleep.", by=m.who)
        m.finish(cut=True)
        m.db.execute("UPDATE person SET place=? WHERE id=?", (home, m.who))
    long = _evening(m) and not (dropped and not night(m))
    rough = not at_home and home is not None
    m.begin("sleep", None, rough=rough, night=long)
    if long:
        until = morning(m)
    else:
        hours = (NAP_ENERGY - m.energy()) / _asleep_rate(m.world, m.row())
        until = m.now.t + int(min(NAP_HOURS, max(0.5, hours)) * HOUR)
    m.db.execute("UPDATE person SET until=? WHERE id=?", (until, m.who))
    place = called(m.world, row["place"], False)
    words = (
        f"{m.me.name} ran out of energy and fell asleep on the spot, at {place}."
        if dropped
        else f"{m.me.name} lay down to sleep at {place}, without a room." if rough else f"{m.me.name} went to sleep."
    )
    m.event("sleep", words, m.who, place=m.row()["place"])
    if dropped:
        m.tell(
            m.who,
            "sleep",
            "You ran out of energy and fell asleep where you were. Eat something or sleep before it gets that far.",
        )


def _asleep_rate(world, row):
    return world.energy.asleep_hour * (ROUGH if '"rough": true' in row["detail"] else 1)


def _wake_up(m, row, detail, cut):
    m._be("up", None, {})
    if cut:
        return
    if detail.get("rough"):
        m.tell(
            m.who,
            "sleep",
            (
                f"You slept badly {in_place(m.world, row['place'])}, because you have no room."
                if not row["has_room"]
                else f"You slept badly {in_place(m.world, row['place'])}. Your own bed is better."
            ),
        )
    m.event(
        "wake", f"{m.me.name} got up." if detail.get("night") else f"{m.me.name} woke up.", m.who, place=row["place"]
    )
    m.wake(m.who, "morning" if detail.get("night") else "slept")


# == Registers ==


def _until(row, m):
    if not row["until"]:
        return ""
    minute = m.now.minute + round((row["until"] - m.now.t) / MINUTE)
    return f" until {hhmm(minute % 1440)}"


def _tires(world, row):
    return -world.energy.awake_hour


add(
    Activity(
        "up",
        _tires,
        lambda m, row, detail, cut: None,
        lambda m, row, detail: in_place(m.world, row["place"], False),
        "up",
    ),
    Activity(
        "rest",
        lambda world, row: world.energy.asleep_hour * RESTING,
        _rested,
        lambda m, row, detail: f"doing nothing{_until(row, m)}",
        "up",
    ),
    Activity(
        "go",
        _tires,
        _arrive,
        lambda m, row, detail: f"on the way to {called(m.world, row['place'], False)}",
        "busy",
        alert=False,
    ),
    Activity(
        "sleep",
        _asleep_rate,
        _wake_up,
        lambda m, row, detail: (
            f"sleeping {in_place(m.world, row['place'], False)}, without a room"
            if not row["has_room"]
            else "asleep"
            + ("" if m.world.places[row["place"]].private else f" {in_place(m.world, row['place'], False)}")
        ),
        "asleep",
        alert=False,
    ),
    Step("go", {"place": Field("place")}, _offer_go, _go, closes=True),
    Step("rest", {"minutes": Field("number", 1440)}, _offer_rest, _rest, closes=True),
    Step("sleep", {}, _offer_sleep, _sleep, closes=True),
    Wake("start", "It's the beginning of the story."),
    Wake("arrived", "You just arrived."),
    Wake("rested", "You did nothing for a while."),
    Wake("morning", "You just got up. It's a new day."),
    Wake("slept", "You just woke up."),
    Wake("time"),
)


# == Parts of the page ==


@part("now", order=60, rank=95, title="Now", quiet=True)
def _now(m):
    row, world = m.row(), m.world
    place = world.places[row["place"]]
    yield f"It's {m.now.weekday}, {m.now.clock}{', night. Most people sleep now' if night(m) else ''}."
    yield f"You are {in_place(world, place.id)}.{' ' + place.line if place.line else ''}"
    others = here(m)
    awake = [one for one in others if not asleep(m, one)]
    if not place.private:
        yield f"With you: {listed(m.name(one) for one in awake)}." if awake else "Nobody else is here."
    for one in others:
        if one not in awake:
            yield f"{m.name(one)} is asleep here."
    strangers = [one for one in awake if not world.know(m.who, one)]
    if strangers:
        yield f"You don't know {listed((m.name(one) for one in strangers), 'or')} yet, so you can talk, but not text."
    if row["activity"] not in ("up", "rest"):
        yield f"You are {ACTIVITIES[row['activity']].words(m, row, json.loads(row['detail']))}."


@part("energy", order=66, rank=94)
def _energy(m):
    energy = int(m.energy())
    if m.narrow and energy >= TIRED:
        return  # a small AI talks about its energy as soon as it reads of it
    yield f"Your energy is {energy} of 100." + (
        " You can hardly keep your eyes open. Eat or sleep now."
        if energy < WORN_OUT
        else " You're tired." if energy < TIRED else ""
    )
