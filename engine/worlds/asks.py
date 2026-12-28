"""What the watcher can do: everything in Do in page/src/types.ts.

    @ask("pause")
    def pause(app, body):
        app.life.pause()

    words = do(app, {"do": "pause"})        raises No with a sentence when it can't be done

An ask never waits for a person or a thought. What it changes is one write, and it's in the ledger when the answer
goes out.
"""

from . import jobs
from .steps import No, plain
from .store import NO_ROOM, no_room, record

ASKS = {}
LETTERS, COINS = 500, 1_000_000


def ask(name):
    def keep(function):
        if name in ASKS:
            raise ValueError(f"there is an ask called {name} already")
        ASKS[name] = function
        return function

    return keep


def do(app, body):
    """Does one ask. Gives a sentence for the watcher, or None."""
    name = body.get("do") if isinstance(body, dict) else None
    if not isinstance(name, str) or name not in ASKS:
        raise No("The page asked for something this version doesn't know. Load the page again.")
    try:
        return ASKS[name](app, body)
    except Exception as error:
        if no_room(error):
            raise No(NO_ROOM) from None
        raise


# == Reading what came ==


def _words(body, key, most=LETTERS, need=True):
    value = body.get(key)
    if value is None and not need:
        return ""
    if not isinstance(value, str):
        raise No("Something is missing in that.")
    if len(value) > most:
        raise No(f"That's too long. {most} letters are the most.")
    value = plain(value, most)
    if need and not any(letter.isalnum() for letter in value):
        raise No("There are no words in it.")
    return value


def _coins(body, key):
    value = body.get(key)
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if type(value) is not int or not 1 <= value <= COINS:
        raise No(f"That has to be a whole number from 1 to {COINS:,}.")
    return value


def _living(app):
    life = getattr(app, "life", None)
    if life is None:
        raise No("No world has been started yet.")
    return life


def _who(life, body):
    who = body.get("to")
    if not isinstance(who, str) or who not in life.world.people:
        raise No("Nobody of that name lives here.")
    return who


def _job(m, body, states, by=(jobs.WATCHER,)):
    row = m.db.execute("SELECT * FROM job WHERE id=?", (str(body.get("id")),)).fetchone()
    if row is None:
        raise No("There's no such job.")
    if row["by"] not in by:
        raise No(
            f"That job belongs to {m.name(row['by'])}."
            if row["by"] in m.world.people
            else "Nobody waits for you with that job."
        )
    if row["state"] not in states:
        raise No(
            {
                "open": "Nobody has taken it yet.",
                "taken": f"{m.name(row['who'])} is still at it." if row["who"] else "",
                "paid": "It has been paid already.",
                "taken_down": "It was taken down.",
            }.get(row["state"], "It has been handed in already.")
        )
    return row


# == The asks ==


@ask("pause")
def pause(app, body):
    _living(app).pause()
    app.mind.rest()


@ask("go_on")
def go_on(app, body):
    app.mind.rest(False)
    _living(app).go_on()


@ask("note")
def note(app, body):
    life = _living(app)
    who, words, sender = _who(life, body), _words(body, "words"), _words(body, "from", 40, need=False)
    with life.store.write() as db:
        m = life.moment(db)
        m.tell(
            who,
            "note",
            (
                f'A note lay there for you, signed "{sender.replace(chr(34), chr(39))}"'
                if sender
                else "A note lay there for you, without a name"
            ),
            said=words,
        )
        m.wake(who, "note", 1, str(m.now.at))
        m.event("you", f"You left {m.name(who)} a note{f', signed {sender}' if sender else ''}.", to=who, said=words)
    life.wake_clock.set()
    return f"{life.world.people[who].name} finds it the next time they look up."


@ask("gift")
def gift(app, body):
    life = _living(app)
    who, much, words = _who(life, body), _coins(body, "much"), _words(body, "words", need=False)
    coins = life.world.money
    with life.store.write() as db:
        m = life.moment(db)
        event = m.event("you", f"You gave {m.name(who)} {coins.short(much)}.", to=who, said=words or None)
        record(
            db,
            m.now,
            f"gift-{event}",
            "gift",
            {"outside:gifts": -much, f"purse:{who}": much},
            "A gift from somebody outside.",
        )
        m.tell(
            who,
            "gift",
            f"You found {coins.words(much)} in an envelope. It's yours" + (", and a note was in it" if words else "."),
            said=words or None,
        )
        m.wake(who, "gift", 1, str(event))
    life.wake_clock.set()
    return f"{life.world.people[who].name} has {coins.short(much)} more."


@ask("job")
def job(app, body):
    life = _living(app)
    what, pay = _words(body, "what", 200), _coins(body, "pay")
    with life.store.write() as db:
        m = life.moment(db)
        if db.execute("SELECT count(*) FROM job WHERE state='open'").fetchone()[0] >= 30:
            raise No("There are 30 jobs on the board already. Wait until somebody has taken one.")
        new = jobs.put_up(m, what, pay, jobs.WATCHER)
        m.event("you", f"You put up a job for {life.world.money.short(pay)}: {what}")
        for who in jobs.free(m)[:1]:  # somebody walks past the board
            m.tell(who, "job", f"There's a new job on the board, for {life.world.money.words(pay)}", said=what)
            m.wake(who, "job", 2, new)
    life.wake_clock.set()
    return "It's on the board."


@ask("pay_job")
def pay_job(app, body):
    life = _living(app)
    with life.store.write() as db:
        m = life.moment(db)
        row = _job(m, body, ("handed_in",))
        jobs.pay_by_watcher(m, row)
    life.wake_clock.set()
    return f"{life.world.people[row['who']].name} got {life.world.money.short(row['pay'])}."


@ask("send_back")
def send_back(app, body):
    life = _living(app)
    why = _words(body, "why", 300)
    with life.store.write() as db:
        m = life.moment(db)
        row = _job(m, body, ("handed_in",))
        jobs.send_back(m, row, why)
    life.wake_clock.set()
    return f"{life.world.people[row['who']].name} hears why."


@ask("take_down")
def take_down(app, body):
    life = _living(app)
    with life.store.write() as db:
        m = life.moment(db)
        row = _job(m, body, ("open", "taken"), (jobs.WATCHER, jobs.WORLD))
        jobs.take_down(m, row, f"You took a job off the board: {row['what']}")
    return "It's off the board."
