"""Purses, the shop, gifts and the rent.

Whoever can't pay the rent gets a notice first. Some nights later the room is gone, and with it the bed: from then on
they sleep where they are, and badly. Nobody is ever sent away, and the room can be had back for what they owe.
"""

from .places import FOOD, TIRED, called, in_place
from .reads import part
from .steps import DAILY, KINDS, NAMES, Daily, Field, No, Offer, Step, Wake, add, crowd, hhmm, listed
from .store import balance, record
from .talk import outside

FULL = 92  # so much energy that nobody is hungry
SHOWN = 6  # goods named at a time. Another look shows others, and all can be bought


def purse(m, who=None):
    return balance(m.db, f"purse:{who or m.who}")


# == The shop ==


def _goods(m, place=None):
    place = place or m.row()["place"]
    return {good.id: good for good in m.world.shop.values() if good.at == place}


NAMES["good"] = lambda m: {good.id: good.name for good in _goods(m).values()}
KINDS["good"] = "thing to buy here"


def _offer_buy(m):
    energy, coins = m.energy(), purse(m)
    can = [good for good in _goods(m).values() if good.price <= coins and energy < FULL]
    if not can:
        return None
    if len(can) > SHOWN:  # a long list hides everything else on the page
        few = m.chance(f"{m.key}|goods").sample(can, SHOWN)
        can = [good for good in can if good in few]
    goods = listed(
        (f"{good.name} for {m.world.money.words(good.price)}, which gives {good.energy:g} energy" for good in can), "or"
    )
    weight = FOOD if energy < TIRED else 40 + int((100 - energy) / 2)
    return Offer(f"buy {goods}.", {"what": [good.name for good in can]}, weight)


def _buy(m, what):
    good, money = m.world.shop[what], m.world.money
    if good.price > purse(m):
        raise No(f"{_first_big(good.name)} is {money.words(good.price)} and you have {money.words(purse(m))}.")
    if m.energy() >= FULL:
        raise No("You're full.")
    seller = good.paid_to if good.paid_to != m.who else None  # their own goods cost them what they are made of
    lines = {f"purse:{m.who}": -good.price, f"purse:{seller}" if seller else "outside:shop": good.price}
    record(
        m.db,
        m.now,
        f"buy-{m.key}",
        "buy",
        lines,
        {f"purse:{m.who}": f"Bought {good.name}.", f"purse:{seller}": f"{m.me.name} bought {good.name}."},
    )
    m.settle(more=good.energy)
    m.event("buy", f"{m.me.name} bought {good.name} for {money.short(good.price)}.", m.who, to=seller, place=good.at)
    if seller:
        m.tell(seller, "money", f"{m.me.name} bought {good.name} and you got {money.words(good.price)}.", by=m.who)
    return f"You had {good.name} for {money.words(good.price)}."


def _first_big(words):
    return words[:1].upper() + words[1:]


# == give ==


def _offer_give(m):
    coins, friends = purse(m), list(NAMES["friend"](m).values())
    if not coins or not friends:
        return None
    found = outside(m)
    return Offer(
        f"hand some of your money to {crowd(friends, 'or')}.",
        {"to": friends, "much": (1, coins, min(coins, 10))},
        92 if found and found["kind"] == "gift" else 24,
    )


def _give(m, to, much):
    money = m.world.money
    if much > purse(m):
        raise No(f"You have only {money.words(purse(m))}.")
    record(
        m.db,
        m.now,
        f"give-{m.key}",
        "give",
        {f"purse:{m.who}": -much, f"purse:{to}": much},
        {f"purse:{m.who}": f"Given to {m.name(to)}.", f"purse:{to}": f"{m.me.name} gave you this."},
    )
    m.tell(to, "money", f"{m.me.name} gave you {money.words(much)}.", by=m.who)
    m.wake(to, "money", 5, m.who)
    m.event("give", f"{m.me.name} gave {m.name(to)} {money.short(much)}.", m.who, to=to)
    return f"You gave {m.name(to)} {money.words(much)}."


# == Rent ==


def owed(m, row=None):
    return (row or m.row())["unpaid"] * m.world.rent.each_day if m.world.rent else 0


def _rent(m, late):
    """Everybody pays for the night that begins the day, whose date is the key. late: the hour went by while the world
    stood still, so nobody could earn it."""
    for who in m.world.people:
        one = m.of(who)
        if one.row()["has_room"]:
            _pay(one, late)


def _pay(m, late):
    each, money, row = m.world.rent.each_day, m.world.money, m.row()
    nights = row["unpaid"] + 1
    paid = min(nights, purse(m) // each)
    if late and not paid:
        return
    if paid:
        record(
            m.db,
            m.now,
            f"rent-{m.who}-{m.key}",
            "rent",
            {f"purse:{m.who}": -paid * each, "outside:rent": paid * each},
            "Rent for the room." if paid < 2 else f"Rent for {paid} nights.",
        )
    unpaid = nights - paid
    m.db.execute("UPDATE person SET unpaid=? WHERE id=?", (unpaid, m.who))
    if not unpaid:
        m.tell(m.who, "rent", f"You paid the rent, {money.words(paid * each)}.")
        m.event("rent", f"{m.me.name} paid the rent, {money.short(paid * each)}.", m.who)
    elif unpaid < m.world.rent.nights_unpaid:
        more = m.world.rent.nights_unpaid - unpaid
        m.tell(
            m.who,
            "rent",
            f"You couldn't pay the rent. You owe {money.words(unpaid * each)}. "
            f"{'One more night' if more == 1 else f'{more} more nights'} like this and your room is gone.",
        )
        m.event(
            "rent",
            f"{m.me.name} couldn't pay the rent and got a notice. "
            f"{'One more night' if more == 1 else f'{more} more nights'} and the room is gone.",
            m.who,
        )
        m.wake(m.who, "rent")
    else:
        _lose_room(m, unpaid * each)


def _lose_room(m, debt):
    row, world = m.row(), m.world
    street = world.people[m.who].at if not world.places[world.people[m.who].at].private else world.streets[0]
    if world.places[row["place"]].private:
        m.finish(cut=True)
        m.db.execute("UPDATE person SET place=? WHERE id=?", (street, m.who))
    m.db.execute("UPDATE person SET has_room=0 WHERE id=?", (m.who,))
    m.tell(
        m.who,
        "rent",
        f"You lost your room, because you owe {world.money.words(debt)}. From now on you sleep where you are, and"
        f" badly. For {world.money.words(debt)} you get it back.",
    )
    m.event(
        "rent",
        f"{m.me.name} couldn't pay the rent again and lost the room. Now there's only {called(world, street, False)}.",
        m.who,
        place=street,
    )
    for one in world.people[m.who].knows:
        if world.know(m.who, one):
            m.tell(one, "rent", f"You hear that {m.me.name} lost the room and has nowhere to sleep.", by=m.who)
    m.wake(m.who, "lost_room")


def _offer_room(m):
    row = m.row()
    if row["has_room"] or not m.world.rent or purse(m) < owed(m, row):
        return None
    return Offer(f"pay the {m.world.money.words(owed(m, row))} you owe and have your room back.", {}, 93)


def _take_room(m):
    row = m.row()
    if row["has_room"]:
        raise No("You have your room.")
    debt = owed(m, row)
    if purse(m) < debt:
        raise No(
            f"Your room costs {m.world.money.words(debt)}, all you owe, and you have {m.world.money.words(purse(m))}."
        )
    record(
        m.db,
        m.now,
        f"room-{m.key}",
        "rent",
        {f"purse:{m.who}": -debt, "outside:rent": debt},
        "Paid what was owed, and got the room back.",
    )
    m.db.execute("UPDATE person SET has_room=1, unpaid=0 WHERE id=?", (m.who,))
    m.event("rent", f"{m.me.name} paid {m.world.money.short(debt)} and has a room again.", m.who)
    return "You have your room again."


add(
    Step("buy", {"what": Field("good")}, _offer_buy, _buy),
    Step("give", {"to": Field("friend"), "much": Field("number", 1_000_000_000)}, _offer_give, _give),
    Step("take_room", {}, _offer_room, _take_room),
    Wake("money"),
    Wake("rent"),
    Wake("lost_room", urgent=True, sleepers=True),
    Wake("gift", "Something came for you from outside.", urgent=True, sleepers=False),
    Daily("rent", lambda world: world.rent.at if world.rent and world.home else None, _rent),
)


# == Part of the page ==


@part("purse", order=64, rank=95)
def _purse(m):
    coins, money, rent, row = purse(m), m.world.money, m.world.rent, m.row()
    yield f"You have {money.words(coins)}."
    if rent and m.world.home and "rent" in DAILY:  # a module can take the rent out
        yield from _rent_lines(m, coins, money, rent, row)
    goods, shops = _goods(m), sorted({good.at for good in m.world.shop.values()})
    cheapest = min((good.price for good in m.world.shop.values()), default=0)
    if cheapest > coins:
        yield "You can't buy anything to eat or drink with that."
    elif m.energy() < 55 and not goods and shops:
        yield 70, f"There is something to eat {listed((in_place(m.world, place) for place in shops[:3]), 'and')}."


def _rent_lines(m, coins, money, rent, row):
    debt = owed(m, row)
    if not row["has_room"]:
        yield "You lost your room. You sleep where you are, and badly."
        if coins < debt:
            yield (
                f"Your room costs the {money.words(debt)} you owe. You need {money.words(debt - coins)} more. You could"
                " ask somebody."
            )
        return
    if debt:
        yield f"You owe {money.words(debt)} of rent."
    nights = (coins - debt) // rent.each_day
    if nights > 0:
        if nights < 3 or not m.narrow:
            yield 94, f"You can pay the rent for {'1 more night' if nights == 1 else f'{nights} more nights'}."
        return
    due = debt + rent.each_day
    yield f"At {hhmm(rent.at)} {money.words(due)} of rent are due. You need {money.words(due - coins)} more."
    if row["unpaid"] + 1 >= rent.nights_unpaid:
        yield "If you can't pay then, you lose your room."
