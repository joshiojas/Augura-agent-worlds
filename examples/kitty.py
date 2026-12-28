"""The kitty at the chai stall. Everybody may put coins into one jar, and at six in the evening one of those who did
gets all of it. The stall calls it saving.

    PYTHONPATH=engine python3 examples/kitty.py worlds/chai-stall --days 7 --story

An example of a module: a table, a step, a daily event and a part of the page. docs/a-module.md has the rules.
"""

from worlds.reads import part
from worlds.steps import Daily, Field, No, Offer, Step, Wake, add, listed
from worlds.store import balance, record, tables

JAR, DRAW = "held:kitty", 18 * 60  # an account that can't fall below zero, and the minute of the day

tables(
    "kitty",
    """CREATE TABLE kitty_share(
        who TEXT PRIMARY KEY REFERENCES person(id), coins INTEGER NOT NULL CHECK(coins>0)) STRICT, WITHOUT ROWID""",
)


def shares(m):
    return {row["who"]: row["coins"] for row in m.db.execute("SELECT * FROM kitty_share ORDER BY who")}


def _offer(m):
    coins = balance(m.db, f"purse:{m.who}")
    if coins < 20 or m.who in shares(m):
        return None
    return Offer(
        "put coins into the kitty. At six one of those who did gets all of it.", {"much": (1, coins // 4, 5)}, 30
    )


def _chip_in(m, much):
    money = m.world.money
    if m.who in shares(m):
        raise No("You are in the kitty already. One share a day, or it would be gambling.")
    if much > balance(m.db, f"purse:{m.who}"):
        raise No("You don't have that much.")
    record(m.db, m.now, f"kitty-{m.key}", "kitty", {f"purse:{m.who}": -much, JAR: much}, "Put into the kitty.")
    m.db.execute("INSERT INTO kitty_share(who,coins) VALUES(?,?)", (m.who, much))
    m.event("give", f"{m.me.name} put {money.short(much)} into the kitty.", m.who)
    return f"You put {money.words(much)} into the kitty."


def _draw(m, late):
    into = shares(m)
    if not into:
        return
    much, winner = balance(m.db, JAR), m.chance(f"kitty|{m.key}").choice(list(into))
    record(m.db, m.now, f"kitty-draw-{m.key}", "kitty", {JAR: -much, f"purse:{winner}": much}, "The kitty was yours.")
    m.db.execute("DELETE FROM kitty_share")
    words = m.world.money.words(much)
    for who in into:
        m.tell(who, "kitty", f"The kitty was opened. {'You' if who == winner else m.name(winner)} got all {words}.")
    m.wake(winner, "kitty")
    m.event("world", f"{m.name(winner)} got the kitty, {words}.", winner)


@part("kitty", order=66, rank=40)
def _page(m):
    into = shares(m)
    if into:
        names = listed("you" if who == m.who else m.name(who) for who in into)
        yield f"There are {m.world.money.words(sum(into.values()))} in the kitty, from {names}."


add(
    Step("chip_in", {"much": Field("number", 1_000)}, _offer, _chip_in),
    Wake("kitty"),
    Daily("kitty", lambda world: DRAW, _draw),
)

if __name__ == "__main__":
    from worlds.rehearse import main

    raise SystemExit(main())
