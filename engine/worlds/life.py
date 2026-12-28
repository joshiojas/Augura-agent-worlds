"""Who looks up when and why, and one look from the question to what came of it.

    life = Life(store, None, mind, rooms, now, settings)
    life.start()        a clock, and a worker for each person
    life.stop()

Two lanes, and neither waits for the other. The clock's lane never thinks: it pays wages, takes the rent, lets people
arrive, puts them to bed, and says who may look up now. A person's lane asks the AI, which can take minutes, and holds
nothing while it waits. What the watcher does goes into the ledger at once, from wherever it was asked.

A look is asking until its answer is stored, answered while its steps are done, then done or failed. Each step and its
result are one write. So after a crash the engine finds the open look, does the steps that have no result yet, and
none of them twice.
"""

from contextlib import contextmanager
from dataclasses import replace
from datetime import timedelta
import json
import queue
import re
import statistics
import sys
import threading
import time
from types import SimpleNamespace

from . import desk, jobs, log, money, places, reads, steps, talk, where  # noqa: F401  each module fills the registers
from .steps import ACTIVITIES, DAILY, HOUR, MINUTE, STEPS, WAKES, Moment, No, Wake
from .store import get, put, record
from .world import build

OPENING = 12 * MINUTE  # so long the story may be quick, whatever the pace is
GAP = 5 * MINUTE  # when so much time is missing, the world stood still
HEARTBEAT = 15 * 1000
FAST = {"calm": 0.5, "lively": 0.85}  # how much of the time the AI may be busy
LEAST_GAP = {"calm": 5 * MINUTE, "lively": 100 * 1000}  # between two looks somebody begins by themselves
WOKEN_GAP = {"calm": 40 * 1000, "lively": 15 * 1000}  # between any two looks of one person
MOST_GAP = 90 * MINUTE
HELD_FIRST, HELD_MOST = 20 * 1000, 3 * MINUTE  # how long to leave an AI alone that doesn't answer
MISSES = 3  # so many thoughts in a row that came to nothing, and the world stands still
FOR_ALL = ("gone", "sign_in", "limit", "busy")  # troubles that have nothing to do with whose thought it was
RUBBISH = "The AI answers, but nobody here can make sense of it. Perhaps another model does better."
DAILY_AGAIN = 10 * MINUTE  # until a daily event that went wrong is tried once more
KEPT = 14 * 24 * HOUR  # how long the ledger keeps what nobody can see any more
LONGEST_SLEEP = 16 * HOUR  # whoever would sleep longer was put to bed by another clock
OURS = "That went wrong here, and it wasn't your doing."
CUT_OFF = "It was cut off in the middle. It may have finished and it may not."

steps.add(Wake("after_pause", "Some time has gone by since you last looked up."), Wake("go_on"))


def sweep(m, late):
    """Looks, and what was seen and heard, would let the ledger grow for ever. The page shows the newest 200 looks of
    somebody and 120 events. The money, the texts, the jobs and what they keep in mind stay for good."""
    old = m.now.t - KEPT
    for table in ("news", "event"):  # never all of them, or the numbers would begin again
        m.db.execute(f"DELETE FROM {table} WHERE t<? AND id<=(SELECT max(id) FROM {table})-1000", (old,))
    looks = [
        row[0]
        for row in m.db.execute(
            "SELECT id FROM look l WHERE t<? AND state IN ('done','failed') AND n<=(SELECT max(n) FROM look WHERE"
            " who=l.who)-200 AND NOT EXISTS (SELECT 1 FROM step WHERE look=l.id AND op='write_note' AND state='ok')",
            (old,),
        )
    ]
    m.db.executemany("DELETE FROM step WHERE look=?", [(look,) for look in looks])
    m.db.executemany("DELETE FROM look WHERE id=?", [(look,) for look in looks])


steps.add(steps.Daily("sweep", lambda world: 4 * 60, sweep))


class Stopped(Exception):
    """The program is on its way out. Nothing is begun any more."""


# == The beginning of a world ==


def begin(store, world, now, clock="story", zone="UTC"):
    """Writes the first rows of a world into an empty ledger. clock: "now" is the real hour, "story" the one in which
    the story opens, and both stand still while nobody can think. "always" is the real hour and never waits for
    anybody: whoever has no AI misses something, and the others go on."""
    if clock not in ("now", "story", "always"):
        raise ValueError("clock is now, story or always")
    tz = steps.zone_of(zone)
    today = steps.when(now, now, tz, "2000-01-01")
    t = now if clock != "story" else steps.next_time(today, world.begins, tz)
    if clock == "story" and t - now > 12 * HOUR:
        t -= 24 * HOUR
    first = steps.when(now, t, tz, "2000-01-01").date
    with store.write() as db:
        if get(db, "living"):
            raise ValueError("a world lives in this ledger already")
        put(
            db,
            "living",
            {"world": world.id, "clock": clock, "zone": zone, "began": now, "began_t": t, "first_date": first},
        )
        put(db, "source", world.source)
        put(db, "time", {"t": t, "at": now, "ahead": t - now, "paused": None, "resumed": t})
        m = Moment(db, world, steps.when(now, t, tz, first), tz)
        _move_in(m)
        _open_the_story(m)


def _move_in(m):
    world = m.world
    for one in world.people.values():
        m.db.execute(
            "INSERT INTO person(id,place,has_room,energy,energy_t,since) VALUES(?,?,1,?,?,?)",
            (one.id, one.at, one.energy, m.now.t, m.now.t),
        )
        record(
            m.db,
            m.now,
            f"start-{one.id}",
            "start",
            {f"purse:{one.id}": one.purse, "outside:start": -one.purse},
            "What there was in the beginning.",
        )
    for job in world.jobs:
        jobs.put_up(m, job.what, job.pay, jobs.WORLD, job.again)


def _open_the_story(m):
    """What has just happened, and the first texts. Whoever has a text waiting looks up first."""
    groups, facts, waiting, texts = {}, {}, [], sum(1 for one in m.world.opening if "say" in one)
    teller = m.of(None)
    teller.now = earlier(m.now, min(texts * 2.5, 15) * MINUTE)
    teller.event("world", f"{m.world.title}. {m.world.line}")
    for name, who in m.world.chats:
        groups[name] = talk.open_group(m, name, who)
    for one in m.world.opening:
        if "what" in one:
            for who in one["knows"]:
                facts[who] = facts.get(who, 0) + 1
                m.db.execute(
                    "INSERT INTO fact(who,n,what) VALUES(?,?,?)", (who, facts[who], weekdays(one["what"], m.now))
                )
        else:
            sender = m.of(one["from"])  # the texts came one after the other, in the quarter of an hour before
            sender.now = earlier(m.now, min(texts * 2.5, 15) * MINUTE)
            texts -= 1
            chat = groups.get(one["to"]) or talk.between_two(one["from"], one["to"])
            talk.deliver(sender, chat, weekdays(one["say"], m.now))
            waiting += [one["to"]] if one["to"] in m.world.people else []
    m.db.execute("DELETE FROM wake")
    order = list(dict.fromkeys([*waiting, *m.world.people]))
    for n, who in enumerate(order):
        m.wake(who, "start", 1 + 9 * n)


def earlier(now, much):
    much = int(much)
    return replace(now, at=now.at - much, t=now.t - much, local=now.local - timedelta(milliseconds=much))


def weekdays(text, now):
    """{day-2} in a story is the name of the day two days before it begins, whichever day that is."""
    return re.sub(
        r"\{day([+-]\d)\}", lambda found: replace(now, local=now.local + timedelta(days=int(found[1]))).weekday, text
    )


def living(store):
    """{"world", "clock", "zone", "ahead", "began", "paused"} of the world in this ledger, or None."""
    with store.read() as db:
        life, time = get(db, "living"), get(db, "time")
    return life and {key: life[key] for key in ("world", "clock", "zone", "began")} | {
        "ahead": time["ahead"],
        "paused": time["paused"],
    }


# == A living world ==


class Life:
    """Whoever builds a program of their own on this makes a class from it, with their own page() and parse(), and gives
    it another `pace`. docs/a-module.md says what they may rely on. The rest can change with any version."""

    def page(self, look, again=None):
        """What somebody reads: (system, user, shape). look is the row, again what was wrong with their first answer and
        how it began. Nothing is locked meanwhile, so it may take its time."""
        with self.store.read() as db:
            m = self.moment(db, look["who"], look["id"])
            self.no_room[look["who"]] = talk.later(m)
            return reads.page(m, again)

    def parse(self, text):
        """What they answered, as reads.Answer with the steps in the order in which they are done. Raises
        reads.Garbled."""
        answer = reads.parse(text)
        answer.do = in_order(answer.do)
        return answer

    def __init__(self, store, world, mind, rooms, now, settings):
        """now() gives the real milliseconds. settings has .limits, or ["limits"]: thoughts_a_day, tokens_a_day,
        pace."""
        self.store, self.mind, self.rooms, self.real, self.settings = store, mind, rooms, now, settings
        with store.read() as db:
            self.living, source, time = get(db, "living"), get(db, "source"), get(db, "time")
        if not self.living:
            raise ValueError("there is no world in this ledger yet, see begin()")
        self.world, problems = build(
            self.living["world"], source
        )  # as it was when it began, whatever happened to the folder
        if problems:
            raise ValueError("; ".join(problems))
        self.zone = steps.zone_of(self.living["zone"])
        self.pace = Pace(self)
        self.goes_on = self.living["clock"] == "always"  # time waits for nobody, and trouble is only one person's
        self.time_lock = threading.RLock()
        self.ahead, self.paused, self.frozen, self.resumed = time["ahead"], time["paused"], None, time["resumed"]
        self.last_real, self.jumped = int(now()), False
        self.held = None  # an AI that doesn't answer, or a limit: {"why", "words", "kind", "until", "tries"}
        self.slow = False  # the last thought took too long
        self.missed = 0  # thoughts in a row that came to nothing
        self.looking = set()  # who is in the middle of a look
        self.probe = None  # who tries for all whether the AI is back
        self.beat = 0
        self.narrow = False  # whether a small AI thinks here, which gets a shorter page. Read before each look
        self.rooms_now = None  # the same rooms for the page, which would rather see nothing than wait
        self.said = {}  # when a fault was last written into the log
        self.failed = {}  # when a daily event last went wrong
        self.no_room = {}  # the chats that weren't on somebody's page any more
        self.stopping, self.acting_now, self.idle = False, 0, threading.Condition()
        self.workers, self.clock_thread, self.wake_clock = {}, None, threading.Event()
        self._come_back(time)

    def fault(self, words, error=None):
        """Something of ours broke, and life goes on. Said once in ten minutes for each kind: a full disk would fill
        the log every second."""
        now = time.monotonic()
        if now - self.said.get(words, -1e9) > 600:
            self.said[words] = now
            log(f"{words}: {where(error or sys.exception())}")

    # == Time ==

    def t(self):
        with self.time_lock:
            self._notice_gap()
            return self.frozen if self.frozen is not None else self.last_real + self.ahead

    def _notice_gap(self):
        """A laptop that was closed: the clock jumped although nobody stopped the world. Whoever asks for the time
        first notices, and until the clock's lane has seen to it, it's still the moment before."""
        now = int(self.real())
        last, self.last_real = self.last_real, now
        if -GAP < now - last < GAP:
            return
        if self.held:
            self.held["until"] = 0  # reckoned by a clock that no longer holds
        if self.frozen is None:
            self.frozen, self.jumped = last + self.ahead, True

    def when(self, t=None):
        return steps.when(int(self.real()), self.t() if t is None else t, self.zone, self.living["first_date"])

    def moment(self, db, who=None, key="", t=None):
        return Moment(db, self.world, self.when(t), self.zone, who, key, self.rooms is not None, self.narrow)

    def _keep_time(self, db):
        put(
            db,
            "time",
            {
                "t": self.t(),
                "at": int(self.real()),
                "ahead": self.ahead,
                "paused": self.paused,
                "resumed": self.resumed,
            },
        )

    def _come_back(self, time):
        """After a restart. A paused world stays paused, any other goes on from where it stopped."""
        with self.store.write() as db:
            db.execute("UPDATE look SET state='failed', failed='restart' WHERE state='asking'")
            lost = db.execute(  # with a module that isn't there any more
                "UPDATE person SET activity='up', detail='{}', until=NULL, energy_t=?, next_look=? WHERE activity NOT"
                " IN (SELECT value FROM json_each(?)) RETURNING id",
                (time["t"], time["t"], json.dumps(list(ACTIVITIES))),
            ).fetchall()
        for row in lost:
            log(f"{row['id']} was busy with something nobody here knows any more, and is simply up again")
        self.frozen = time["t"]
        if not self.paused:
            self._thaw()

    def _thaw(self):
        """Time runs again. A story goes on at the minute in which it stopped. A world that lives by the real clock
        finds that it's later."""
        with self.time_lock:
            self._notice_gap()
            before, now = self.frozen, self.last_real
            if before is None or self.paused or self.held:
                return
            if self.living["clock"] == "story":
                missing, self.ahead = now + self.ahead - before, before - now
            else:
                missing = now + self.ahead - before
            self.frozen = None
        with self.store.write() as db:
            if abs(missing) > GAP:
                self._skip(db, before, missing)
            self._keep_time(db)
        self.wake_clock.set()

    def _skip(self, db, before, missing):
        """So much time was not lived. Nobody lives it afterwards either."""
        m = self.moment(db)
        self.resumed = m.now.t
        if self.goes_on and missing > 0:  # what was due comes late: every wake, and of a daily event the last one
            return
        hours = round(abs(missing) / HOUR)
        long = f"{hours} hours" if hours > 1 else "an hour" if hours else f"{round(abs(missing) / MINUTE)} minutes"
        what = f"The world stood still for {long}" if missing > 0 else f"The clock of this computer went back by {long}"
        if self.living["clock"] == "story":
            m.event("world", f"{what}. The story goes on where it stopped.")
            up = db.execute("SELECT id FROM person WHERE activity IN ('up','rest') ORDER BY looked LIMIT 2").fetchall()
            for n, row in enumerate(up):  # whoever opens the page again shall see that it goes on
                m.wake(row["id"], "go_on", 2 + 20 * n)
            return
        m.event("world", f"{what}. Now it's {m.now.weekday}, {m.now.clock}.")
        for n, who in enumerate(self.world.people):
            self._catch_up(db, who, before, missing > 6 * HOUR, n)

    def _catch_up(self, db, who, before, slept, n):
        """What they were doing ended when the world stopped. After a long time they've slept, but nobody comes back
        rich or hungry."""
        old, m = self.moment(db, who, t=before), self.moment(db, who)
        row = old.row()
        energy = old.energy()
        if row["activity"] == "sleep" and 0 < (row["until"] or 0) - m.now.t < LONGEST_SLEEP:
            if before > m.now.t:  # the clock went back, and sleep doesn't make anybody tired
                db.execute("UPDATE person SET energy=?, energy_t=? WHERE id=?", (energy, m.now.t, who))
            return
        if row["activity"] == "sleep":
            m._be("up", None, {})
        else:
            old.finish(cut=row["activity"] != "go")
        if slept or row["activity"] == "sleep":
            energy = max(
                energy, min(95, energy + 6 * self.world.energy.asleep_hour * (1 if row["has_room"] else places.ROUGH))
            )
        db.execute(
            "UPDATE person SET energy=?, energy_t=?, since=?, until=NULL, next_look=NULL, not_before=0, looked=? WHERE"
            " id=?",
            (energy, m.now.t, m.now.t, m.now.t, who),
        )
        gone = max(before, m.now.t) + MINUTE  # what a module has them woken for later than that still comes
        db.execute("DELETE FROM wake WHERE who=? AND due<=?", (who, gone))
        m.wake(who, "after_pause", 2 + 12 * n)

    # == The clock's lane ==

    def tick(self):
        """Once a second. Does what is due, thinks about nothing, and gives who may look up now."""
        if self.store.full and self._still_full():
            return []
        now = self.when()
        if self.jumped:
            self.jumped = False
            self._thaw()
            now = self.when()
        if self.frozen is not None:
            return self._may_probe()
        with self.store.read() as db:
            people = db.execute("SELECT * FROM person").fetchall()
        away = getattr(self.mind, "away", lambda: None)()  # said now, and not when the first of them wants to think
        # Whoever sleeps needs no AI, and where time goes on, everybody waits for their own
        if away and not self.goes_on and any(ACTIVITIES[row["activity"]].alert for row in people):
            self._hold("ai", away.kind, away.words, None)
            return []
        for row in people:
            if row["until"] and row["until"] <= now.t:
                self._do(row["id"], self._end_activity)
            elif row["activity"] in ("up", "rest", "work") and row["id"] not in self.looking:
                self._do(row["id"], self._tire, only_if=self._worn_out(row, now))
        self._daily(now)
        if now.t - self.beat >= HEARTBEAT or now.t < self.beat:
            self.beat = now.t
            with self.store.write() as db:
                self._keep_time(db)
        return self._ready(now)

    def _still_full(self):
        """On a full disk nothing can be written down, so no time goes by either."""
        with self.time_lock:
            if self.frozen is None:
                self.frozen, self.jumped = self.t(), True
        with self.store.write() as db:
            self._keep_time(db)
        return self.store.full

    def _do(self, who, what, only_if=True):
        if not only_if:
            return
        try:
            with self.store.write() as db:
                what(self.moment(db, who))
        except Exception:
            self.fault(f"The clock couldn't finish something for {who}")

    def _end_activity(self, m):
        row = m.row()
        if row["until"] and row["until"] <= m.now.t:
            m.finish()

    def _worn_out(self, row, now):
        rate = ACTIVITIES[row["activity"]].energy(self.world, row)
        return row["energy"] + rate * (now.t - row["energy_t"]) / HOUR <= 0 or self._bedtime(row, now)

    def _tire(self, m):
        """Without energy they fall asleep on the spot. And late at night nobody can keep going for ever."""
        row = m.row()
        if ACTIVITIES[row["activity"]].state == "asleep":
            return
        if m.energy() <= 0:
            places.lie_down(m, dropped=True)
        elif self._bedtime(row, m.now):
            m.tell(m.who, "sleep", "It got so late that your eyes closed.")
            places.lie_down(m)

    def _bedtime(self, row, now):
        if (
            not places.between(now.minute, self.world.night, self.world.morning)
            or row["until"]
            and row["activity"] != "rest"
        ):
            return False
        since = (now.minute - self.world.night) % 1440
        up = now.t - max(
            self.living["began_t"], self.resumed
        )  # somebody has just opened the page: let them see something
        late = 40 + Moment(None, self.world, now, self.zone).chance(f"night|{row['id']}|{now.date}").randrange(50)
        return since >= late and up > 50 * MINUTE

    def _daily(self, now):
        for event in DAILY.values():
            if 0 <= now.t - self.failed.get(event.name, 0) < DAILY_AGAIN:
                continue
            try:
                self._once_a_day(event, now)
            except Exception:  # nothing of it was done or noted, so it's tried again until the next one is due
                self.fault(f"The daily event {event.name} went wrong")
                self.failed[event.name] = now.t

    def _once_a_day(self, event, now):
        minute = event.minute(self.world)
        if minute is None:
            return
        due = steps.next_time(
            steps.when(now.at, now.t - 24 * HOUR, self.zone, self.living["first_date"]), minute, self.zone
        )
        due = due if due <= now.t else due - 24 * HOUR
        if due <= self.living["began_t"]:
            return
        date = steps.when(now.at, due, self.zone, self.living["first_date"]).date
        with self.store.read() as db:
            if db.execute("SELECT 1 FROM daily WHERE name=? AND date=?", (event.name, date)).fetchone():
                return
        with self.store.write() as db:
            db.execute("INSERT INTO daily(name,date,t) VALUES(?,?,?)", (event.name, date, now.t))
            late = due <= self.resumed and self.resumed > self.living["began_t"]
            event.act(self.moment(db, key=date), late)  # the day it was due, which can be yesterday

    # == Who may look up now ==

    def _ready(self, now):
        """Those who are due, the urgent first, then whoever has waited longest. As many as the pace allows."""
        urgent, others, early = [], [], []
        with self.store.read() as db:
            for row in db.execute("SELECT * FROM person").fetchall():
                if row["id"] in self.looking:
                    continue
                open_look = db.execute(  # in these very words, or SQLite reads through every look there ever was
                    "SELECT state FROM look WHERE who=? AND state IN ('asking','answered')", (row["id"],)
                ).fetchone()
                if open_look and open_look["state"] == "answered":
                    urgent.append((0, row["id"]))  # its steps were interrupted
                    continue
                due, presses = self.due(db, row, now)
                if due is not None and due <= now.t:
                    (urgent if presses else others).append((due, row["id"]))
                elif row["activity"] in ("up", "rest", "work") and row["not_before"] <= now.t:
                    early.append((due or 1 << 60, row["id"], now.t - row["looked"]))
            if not urgent and not others and self.pace.idle(db, now):
                least = self.pace.least()  # lively: somebody looks up sooner than planned, or rests no longer
                others = sorted((at, who) for at, who, ago in early if ago >= (3 * least if at == 1 << 60 else least))[
                    :1
                ]
            room = self.pace.room(db, now, len(self.looking) + len(urgent)) if others else 0
        return [who for _, who in sorted(urgent)] + [who for _, who in sorted(others)[:room]]

    def due(self, db, row, now):
        """(when, does it press) of somebody's next look, or (None, False)."""
        activity, wakes = (
            ACTIVITIES[row["activity"]],
            db.execute("SELECT * FROM wake WHERE who=?", (row["id"],)).fetchall(),
        )
        wakes = [(one["due"], WAKES[one["reason"]]) for one in wakes if one["reason"] in WAKES]
        if not activity.alert:
            tried = 0  # what they got up for already, while their AI was away, doesn't get them up twice
            if self.goes_on and row["garbled"]:
                last = "SELECT coalesce((SELECT t FROM look WHERE who=? ORDER BY n DESC LIMIT 1),0)"
                tried = db.execute(last, (row["id"],)).fetchone()[0]
            wakes = [one for one in wakes if one[1].sleepers and activity.state == "asleep" and one[0] > tried]
        gap = self.pace.woken(now)
        found = [
            (max(due, row["not_before"], 0 if wake.urgent else row["looked"] + gap), not wake.urgent)
            for due, wake in wakes
        ]
        if row["next_look"] and activity.alert:
            found.append((max(row["next_look"], row["not_before"]), True))
        if not found:
            return None, False
        due, calm = min(found)
        return due, not calm

    def due_of(self, who):
        """The same for one person, right now."""
        with self.store.read() as db:
            return self.due(db, db.execute("SELECT * FROM person WHERE id=?", (who,)).fetchone(), self.when())

    def moment_of(self, who):
        """The row of a person, as it is now."""
        with self.store.read() as db:
            return db.execute("SELECT * FROM person WHERE id=?", (who,)).fetchone()

    def early(self, now):
        """The first minutes of a story, and the first after somebody came back to it."""
        return (
            0 <= now.t - self.living["began_t"] < OPENING
            or 0 <= now.t - self.resumed < OPENING / 3
            and self.resumed > self.living["began_t"]
        )

    # == One look ==

    @contextmanager
    def acting(self):
        """Around everything a person's lane writes, so that stop() knows when nobody is in the middle of something."""
        with self.idle:
            if self.stopping:
                raise Stopped()
            self.acting_now += 1
        try:
            yield
        finally:
            with self.idle:
                self.acting_now -= 1
                self.idle.notify_all()

    def look(self, who):
        """Somebody looks up, thinks, and does what they decided. Takes as long as the AI takes."""
        self.looking.add(who)
        try:
            self.narrow = bool(getattr(self.mind, "narrow", False))  # it may have to ask Ollama, so not in the ledger
            with self.acting():
                look = self._begin(who)
            if look is None:
                return
            if look["state"] == "asking":
                look = self._think(look)
            if look is not None:
                with self.acting():
                    if self.frozen is None or self.probe == who and not self.paused:
                        self._carry_on(look)
        except Stopped:
            pass
        except Exception:
            self.fault(f"A look of {who} went wrong")
            self._quietly_give_up(who)
        finally:
            with self.time_lock:  # whatever came of it, the next one may try
                self.probe = None if self.probe == who else self.probe
            self.looking.discard(who)
            self.wake_clock.set()

    def _begin(self, who):
        """The look, or None. An answered one from before a crash or a pause comes first, and needs no question."""
        with self.store.write() as db:
            old = db.execute("SELECT * FROM look WHERE who=? AND state IN ('asking','answered')", (who,)).fetchone()
            if old:
                if old["state"] == "answered":
                    return old
                db.execute("UPDATE look SET state='failed', failed='restart' WHERE id=?", (old["id"],))
            number = db.execute("SELECT coalesce(max(n),0)+1 FROM look WHERE who=?", (who,)).fetchone()[0]
            m = self.moment(db, who, f"{who}-{number:06d}")
            row = m.row()
            activity = ACTIVITIES[row["activity"]]
            if activity.state == "asleep" and not activity.alert:  # somebody got them out of bed, see due()
                self._out_of_bed(m, row)  # They go back to it by themselves
            elif not activity.alert:
                return None
            wakes = db.execute("SELECT * FROM wake WHERE who=? AND due<=? ORDER BY due", (who, m.now.t)).fetchall()
            why = list(dict.fromkeys(one["reason"] for one in wakes)) or ["time"]
            later = talk.later(m)
            seen = {
                "later": later,  # chats that stay unread, and wake them once more
                "wakes": [
                    [one["reason"], one["ref"], one["due"]]
                    for one in wakes
                    if one["reason"] != "text" or one["ref"] not in later
                ],
                "news": db.execute("SELECT coalesce(max(id),0) FROM news WHERE who=?", (who,)).fetchone()[0],
                "messages": db.execute("SELECT coalesce(max(id),0) FROM message").fetchone()[0],
            }
            db.execute(
                "INSERT INTO look(id,who,n,at,t,clock,day,why,state,seen) VALUES(?,?,?,?,?,?,?,?,'asking',?)",
                (m.key, who, number, m.now.at, m.now.t, m.now.clock, m.now.day, ",".join(why), json.dumps(seen)),
            )
            return db.execute("SELECT * FROM look WHERE id=?", (m.key,)).fetchone()

    def _out_of_bed(self, m, row):
        rough = json.loads(row["detail"]).get("rough", False)
        m.finish(cut=True)
        m._be("up", m.now.t + 10 * MINUTE, {"rough": rough})

    def _think(self, look):
        """Asks the AI, once more if the answer can't be read. Gives the answered look, or None when there is nothing
        to do."""
        who, urgent = look["who"], any(WAKES[why].urgent for why in look["why"].split(",") if why in WAKES)
        again = None
        for attempt in ("", "-b"):
            with self.acting():  # what happens between the look and its page is seen twice, and never missed
                system, user, shape = self.page(look, again)
                if self.stopping:  # meanwhile, so nobody needs the thought any more
                    raise Stopped()
            try:
                thought = self.mind.think(who, look["id"] + attempt, system, user, shape, urgent=urgent)
            except Exception as trouble:  # mind.Trouble, or a fault of ours
                with self.acting():
                    self._trouble(look, trouble)
                return None
            with self.acting():
                self._count(look, thought)
                try:
                    answer = self.parse(thought.text)
                except reads.Garbled as why:
                    again = (str(why), str(thought.text))
                    if attempt:
                        self._came_to_nothing(look, "garbled", RUBBISH, None, f"garbled: {why}")
                        return None
                    continue
                self._answered()
                return self._keep(look, answer)

    def _count(self, look, thought):
        with self.store.write() as db:
            db.execute(
                "UPDATE look SET tries=tries+1, tokens_in=tokens_in+?, tokens_out=tokens_out+?, seconds=seconds+?,"
                " model=?, cost=CASE WHEN ? IS NULL THEN cost ELSE coalesce(cost,0)+? END WHERE id=?",
                (
                    thought.tokens_in or 0,
                    thought.tokens_out or 0,
                    thought.seconds or 0,
                    thought.model,
                    thought.cost,
                    thought.cost,
                    look["id"],
                ),
            )

    def _keep(self, look, answer):
        """The answer is on disk before anything is done with it. From here on it is never asked again."""
        seen = json.loads(look["seen"])
        # a text that came just before the page was written can have pushed another chat off it
        seen["later"] += self.no_room.pop(look["who"], [])
        seen["wakes"] = [one for one in seen["wakes"] if one[0] != "text" or one[1] not in seen["later"]]
        with self.store.write() as db:
            if not db.execute(
                "UPDATE look SET state='answered', answer=?, feeling=?, thought=? WHERE id=? AND state='asking'",
                (json.dumps(answer.do), answer.feeling, answer.thought, look["id"]),
            ).rowcount:
                return None
            m = self.moment(db, look["who"], look["id"])
            m.settle(more=-self.world.energy.look)
            db.execute(
                "UPDATE person SET feeling=?, thought=?, thought_at=?, read_news=max(read_news,?), garbled=0 WHERE"
                " id=?",
                (answer.feeling, answer.thought, m.now.at, seen["news"], m.who),
            )
            db.execute(
                "UPDATE member SET read_message=max(read_message,?) WHERE who=? AND chat NOT IN (SELECT value FROM"
                " json_each(?))",
                (seen["messages"], m.who, json.dumps(seen["later"])),
            )
            self._used_up(db, m.who, seen)
            return db.execute("SELECT * FROM look WHERE id=?", (look["id"],)).fetchone()

    def _used_up(self, db, who, seen):
        """What had woken them has done so. The same reason with a later time is a new one and stays."""
        db.executemany(
            "DELETE FROM wake WHERE who=? AND reason=? AND ref=? AND due=?", [(who, *wake) for wake in seen["wakes"]]
        )
        db.execute("UPDATE person SET next_look=NULL WHERE id=?", (who,))

    # == The steps ==

    def _carry_on(self, look):
        with self.store.read() as db:
            had = {row["n"]: row["state"] for row in db.execute("SELECT n,state FROM step WHERE look=?", (look["id"],))}
        for n, body in enumerate(json.loads(look["answer"])):
            if had.get(n, "started") == "started":
                self._step(look, n, body, interrupted=n in had)
        self._finish(look)

    def _step(self, look, n, body, interrupted):
        step, came = STEPS.get(str(body.get("op")).strip().casefold()), ()
        if step and step.outside:
            came = self._go_out(look, n, step, body, interrupted)
            if came is None:
                return
        with self.store.write() as db:
            m = self.moment(db, look["who"], f"{look['id']}-{n}")
            db.execute("SAVEPOINT step")
            try:
                state, said = "ok", self._act(m, step, body, *came)
            except No as no:
                db.execute("ROLLBACK TO step")
                state, said = "no", str(no)
            except Exception:  # a fault of ours never keeps somebody at the same step for ever
                self.fault(f"The step {step.op if step else '?'} of {look['who']} went wrong")
                db.execute("ROLLBACK TO step")
                state, said = "no", OURS
            self._result(m, look, n, body, state, said)

    def _act(self, m, step, body, *came):
        """came: what came of the slow part, if the step has one."""
        if step is None:
            raise No(f"There's no step called \"{steps.plain(str(body.get('op')), 30)}\".")
        if not came and not ACTIVITIES[m.row()["activity"]].alert:  # with came it's done out there already
            raise No("It was too late for that.")
        fields = steps.understand(m, step, body)
        return step.act(m, **fields, result=came[0]) if came else step.act(m, **fields)

    def _result(self, m, look, n, body, state, said):
        written = json.dumps(body)[:4000]
        m.db.execute(
            "INSERT INTO step(look,n,op,body,state,said,shows,at,t,clock) VALUES(?,?,?,?,?,?,?,?,?,?) "
            "ON CONFLICT DO UPDATE SET state=excluded.state, said=excluded.said, shows=excluded.shows",
            (
                look["id"],
                n,
                str(body.get("op"))[:40],
                written,
                state,
                said,
                m.shows if state == "ok" else "",
                m.now.at,
                m.now.t,
                m.now.clock,
            ),
        )

    def _go_out(self, look, n, step, body, interrupted):
        """The slow part of a step, outside of the ledger. Marked as begun first, because after a crash nobody knows
        how far it came."""
        with self.store.write() as db:
            m = self.moment(db, look["who"], f"{look['id']}-{n}")
            if interrupted and not step.twice:
                self._result(m, look, n, body, "cut_off", CUT_OFF)
                return None
            try:
                if not interrupted:  # what may have been done out there before the crash is done to its end
                    if not ACTIVITIES[m.row()["activity"]].alert:
                        raise No("It was too late for that.")
                    same_dice = self.moment(db, look["who"], look["id"])  # as when it was offered
                    if not (step.offer(same_dice) or self.rooms and step.op == "read_note"):
                        raise No("You can't do that here.")
                fields = steps.understand(m, step, body)
            except No as no:
                self._result(m, look, n, body, "no", str(no))
                return None
            except Exception:
                self.fault(f"The step {step.op} of {look['who']} went wrong")
                self._result(m, look, n, body, "no", OURS)
                return None
            self._result(m, look, n, body, "started", "")
        try:
            return (step.outside(self._outside(look["who"], f"{look['id']}-{n}"), **fields),)
        except No as no:
            words = str(no)
        except Exception as trouble:  # rooms.RoomTrouble has words of its own
            words = getattr(trouble, "words", None)
            if words is None:
                self.fault(f"The step {step.op} of {look['who']} went wrong")
        with self.store.write() as db:
            self._result(self.moment(db, look["who"]), look, n, body, "no", words or OURS)
        return None

    def _outside(self, who, key):
        """key is the same when it's done again after a crash, so whoever is asked out there can notice."""
        ahead = self.t() - int(self.real())
        return SimpleNamespace(rooms=self.rooms, who=who, key=key, ahead=ahead, zone=self.living["zone"])

    def _finish(self, look):
        """The look is over. When is the next one?"""
        with self.store.write() as db:
            m = self.moment(db, look["who"], look["id"])
            done = db.execute("SELECT count(*) FROM step WHERE look=? AND state='ok'", (look["id"],)).fetchone()[0]
            db.execute("UPDATE look SET state='done' WHERE id=?", (look["id"],))
            db.execute(
                "UPDATE person SET looked=?, wasted=CASE WHEN ? THEN 0 ELSE wasted+1 END WHERE id=?",
                (m.now.t, done, m.who),
            )
            row = m.row()
            waits = row["activity"] in ("rest", "sleep", "go")  # its end wakes them
            db.execute(
                "UPDATE person SET next_look=? WHERE id=?", (None if waits else m.now.t + self.pace.gap(m, row), m.who)
            )

    # == When it doesn't work ==

    def _give_up(self, look, why, pressing, wait=MINUTE, until=None):
        """This look came to nothing. pressing: what had woken them still does, a little later. until: the real time
        from which another try is worth it, if their AI has said so."""
        with self.store.write() as db:
            if not db.execute(
                "UPDATE look SET state='failed', failed=? WHERE id=? AND state='asking'", (why[:300], look["id"])
            ).rowcount:
                return
            m = self.moment(db, look["who"])
            if not pressing:
                self._used_up(db, look["who"], json.loads(look["seen"]))
            bad = db.execute(
                "UPDATE person SET garbled=garbled+1 WHERE id=? RETURNING garbled", (look["who"],)
            ).fetchone()[0]
            wait = (5000 if until else wait) * 2 ** min(bad - 1, 9)  # longer each time, also if it always says "soon"
            wait = min(30 * MINUTE, max(wait, int((until or 0) - self.real())))
            db.execute(
                "UPDATE person SET not_before=?, next_look=coalesce(next_look,?) WHERE id=?",
                (m.now.t + wait, m.now.t + max(wait, self.pace.least()), look["who"]),
            )

    def _quietly_give_up(self, who):
        try:
            if (held := self.held) and self.probe == who:  # they tried for all of us, so all wait longer
                self._hold(held["why"], held["kind"], held["words"], None)
            with self.store.read() as db:
                look = db.execute(
                    "SELECT * FROM look WHERE who=? AND state IN ('asking','answered')", (who,)
                ).fetchone()
            if look and look["state"] == "asking":
                self._give_up(look, "fault", pressing=True)
            elif look:
                with self.store.write() as db:
                    db.execute("UPDATE look SET state='failed', failed='fault' WHERE id=?", (look["id"],))
                    db.execute(
                        "UPDATE person SET not_before=?, next_look=? WHERE id=?",
                        (self.t() + MINUTE, self.t() + self.pace.least(), who),
                    )
            else:  # the look couldn't even begin, and in a second it couldn't either
                with self.store.write() as db:
                    db.execute("UPDATE person SET not_before=? WHERE id=?", (self.t() + MINUTE, who))
        except Exception:
            self.fault(f"A look of {who} couldn't even be given up")

    def _trouble(self, look, trouble):
        kind = getattr(trouble, "kind", "fault")
        words = getattr(trouble, "words", None) or "Something went wrong while thinking."
        again_at = getattr(trouble, "again_at", None)
        if not hasattr(trouble, "kind"):
            self.fault(f"The AI of {look['who']} had a fault", trouble)
        if kind in ("too_long", "refused"):  # that was about this one page. The AI is there
            self._answered()
            self._give_up(look, kind, pressing=False)
        else:
            self._came_to_nothing(look, kind, words, again_at, kind)

    def _came_to_nothing(self, look, kind, words, again_at, why):
        """Now and then that happens. Three in a row, or a trouble that everybody has, and the world stands still."""
        if self.goes_on:  # only this one waits. Their row stays, so no question ever gets the id of another
            self._give_up(look, why, pressing=kind != "garbled", until=again_at)
            return
        self.missed += 1
        self.slow = kind == "slow"
        if kind in ("gone", "sign_in", "limit") or self.held or self.missed >= MISSES:
            self._hold("limit" if kind == "limit" else "ai", kind, words, again_at)
            if kind in FOR_ALL:
                with self.store.write() as db:  # as if it had never begun: what had woken them still stands there, and
                    # an AI that is away for a week doesn't leave a row for every try
                    db.execute("DELETE FROM look WHERE id=? AND tries=0", (look["id"],))
                    db.execute("UPDATE look SET state='failed', failed=? WHERE id=?", (kind, look["id"]))
                return
        wait = MINUTE  # it may have been their page, so that somebody else tries next
        if kind == "busy":
            wait = int(min(max(20 * 1000, (again_at or 0) - int(self.real())), HELD_MOST))  # speak.ms() isn't whole
        self._give_up(look, why, pressing=kind in ("busy", "slow"), wait=wait)

    def _hold(self, why, kind, words, again_at):
        """The world stands still until the AI is back. Nobody gets tired or pays rent for a time in which nobody
        could think."""
        with self.time_lock:
            tries = self.held["tries"] + 1 if self.held else 1
            wait = min(HELD_MOST, HELD_FIRST * 2 ** min(tries - 1, 8))
            now = int(self.real())
            until = max(again_at, now + 5000) if again_at and again_at > now else now + wait  # over already is no time
            self.held = {"why": why, "kind": kind, "words": words, "until": until, "tries": tries}
            self.probe = None
            if self.frozen is None:
                self.frozen = self.t()

    def _may_probe(self):
        """While the AI is away one person tries now and then. Nobody at all while the watcher has paused the world."""
        with self.time_lock:
            if self.paused or not self.held or self.probe or self.looking or int(self.real()) < self.held["until"]:
                return []
            now = self.when()
            with self.store.read() as db:
                rows = [
                    row for row in db.execute("SELECT * FROM person").fetchall() if ACTIVITIES[row["activity"]].alert
                ]
                due = sorted((self.due(db, row, now)[0] or 1 << 60, row["id"]) for row in rows)
            if not due:  # everybody sleeps, so nobody needs the AI now
                self.held = None
            else:
                self.probe = due[0][1]
                return [self.probe]
        self._thaw()
        return []

    def _answered(self):
        """The AI is there, and makes sense."""
        self.slow, self.missed = False, 0
        with self.time_lock:
            was, self.held, self.probe = self.held, None, None
        if was and not self.paused:
            self._thaw()

    # == The watcher ==

    def pause(self):
        with self.time_lock:
            if self.paused:
                return
            self.frozen, self.paused = self.t(), "you"
        with self.store.write() as db:
            self.moment(db).event("you", "You stopped the world for a while.")
            self._keep_time(db)

    def go_on(self):
        with self.time_lock:
            if not self.paused:
                self.try_again()
                return
            self.paused, self.held = None, None
        with self.store.write() as db:
            self.moment(db).event("you", "You let the world go on.")
        self._thaw()

    def try_again(self):
        """Another AI was chosen, or a limit was changed: don't wait for the next try."""
        with self.time_lock:
            if self.held:
                self.held["until"] = 0
        self.wake_clock.set()

    def why_still(self):
        """null, "you", "limit" or "ai", as the page shows it."""
        held = self.held
        return self.paused or (held["why"] if held else None)

    # == Threads ==

    def start(self):
        self.clock_thread = threading.Thread(target=self._run_clock, name="clock", daemon=True)
        for who in self.world.people:
            self.workers[who] = SimpleNamespace(calls=queue.SimpleQueue(), thread=None)
            self.workers[who].thread = threading.Thread(target=self._run_person, args=(who,), name=who, daemon=True)
            self.workers[who].thread.start()
        self.clock_thread.start()
        if self.rooms and any(one.can for one in self.world.people.values()):
            threading.Thread(target=self._open_rooms, name="open rooms", daemon=True).start()

    def _run_clock(self):
        while not self.stopping:
            try:
                for who in self.tick():
                    self.looking.add(who)  # before the worker takes it up, so that nobody is called twice
                    self.workers[who].calls.put(True)
            except Exception:
                self.fault("The clock stumbled")
            self.wake_clock.wait(1)
            self.wake_clock.clear()

    def _run_person(self, who):
        while self.workers[who].calls.get() and not self.stopping:
            self.look(who)

    def _open_rooms(self):
        left, wait = [one.id for one in self.world.people.values() if one.can], 2
        while left and not self.stopping:
            for who in list(left):
                try:
                    self.rooms.open_room(who)
                    left.remove(who)
                except Exception as trouble:
                    if wait == 8:  # at the first start they are still being fetched, that's nothing to talk about
                        log(f"The room of {who} isn't open yet: {trouble}")
            if left:
                threading.Event().wait(wait)
                wait = min(60, wait * 2)

    def stop(self, seconds=12):
        """Returns when nobody is in the middle of a step. An answer that is still on its way is not waited for."""
        with self.idle:
            self.stopping = True
            self.idle.wait_for(lambda: not self.acting_now, seconds)
        self.wake_clock.set()
        for worker in self.workers.values():
            worker.calls.put(None)
        if self.clock_thread:
            self.clock_thread.join(10)
        if self.frozen is None:
            self.frozen = self.t()
        with self.store.write() as db:
            self._keep_time(db)


def in_order(do):
    """At most three steps, and what takes time comes last, once: whoever says goodbye and leaves speaks before the
    door closes."""
    do = [one for one in do if isinstance(one, dict)][: steps.MOST_STEPS]
    closing = [one for one in do if (step := STEPS.get(str(one.get("op")).strip().casefold())) and step.closes]
    return [one for one in do if one not in closing] + closing[:1]


# == Pace ==


class Pace:
    """How often people look up. A local AI shall not run hot all day, and the day's thoughts shall last until the
    evening."""

    def __init__(self, life):
        self.life = life

    @property
    def limits(self):
        settings = self.life.settings
        found = settings.get("limits") if isinstance(settings, dict) else getattr(settings, "limits", None)
        return (found() if callable(found) else found) or {}

    @property
    def name(self):
        return self.limits.get("pace") if self.limits.get("pace") in FAST else "calm"

    def least(self):
        return LEAST_GAP[self.name]

    def woken(self, now):
        """Milliseconds from somebody's last look to the next, when something wakes them that isn't urgent."""
        return 8000 if self.life.early(now) else WOKEN_GAP[self.name]

    def share(self, now):
        return 0.95 if self.life.early(now) else FAST[self.name]

    def typical(self, db):
        """Seconds a look takes the AI, as it was lately."""
        rows = db.execute("SELECT seconds FROM look WHERE state='done' ORDER BY t DESC LIMIT 9").fetchall()
        return max(0.5, statistics.median(row[0] for row in rows)) if rows else 6.0

    def left_today(self, db, now):
        """(thoughts left for today, thoughts that are fine to have been used by now, seconds until the evening), or
        None without a limit."""
        used, tokens = db.execute(  # what an AI that was chosen earlier today has thought doesn't count
            "SELECT coalesce(sum(tries),0), coalesce(sum(tokens_in+tokens_out),0) FROM look WHERE day=? AND model IS "
            "(SELECT model FROM look WHERE model IS NOT NULL ORDER BY t DESC LIMIT 1)",
            (now.day,),
        ).fetchone()
        most = self.limits.get("thoughts_a_day")
        budget = self.limits.get("tokens_a_day")
        if budget:
            each = tokens / used if used >= 5 else 1500
            most = min(most or 1 << 40, int(budget / each))
        if not most:
            return None
        world, life = self.life.world, self.life
        long = (world.night - world.morning) % 1440
        gone = (now.minute - world.morning) % 1440
        used = min(
            used,
            db.execute("SELECT coalesce(sum(tries),0) FROM look WHERE day=? AND t<=?", (now.day, now.t)).fetchone()[0],
        )
        if now.t - gone * MINUTE < life.living["began_t"] <= now.t:  # the first day begins with the story
            late = min(long - 1, int((life.living["began_t"] - (now.t - gone * MINUTE)) / MINUTE))
            gone, long = gone - late, long - late
        part = 1 if gone >= long else max(0, gone / long)  # below zero when the real clock was turned back
        return most - used, most * (0.12 + 0.88 * part) - used, max(1800, (long - gone) * 60)

    def room(self, db, now, busy):
        """How many looks that can wait may begin now."""
        typical = self.typical(db)
        together = 2 if typical > 4 else 4
        if busy >= together:
            return 0
        window = max(120, 4 * typical)
        spent = db.execute(
            "SELECT coalesce(sum(seconds),0) FROM look WHERE t>? AND t<=?", (now.t - int(window * 1000), now.t)
        ).fetchone()[0]
        free = self.share(now) * window - spent - busy * typical
        if free <= 0:
            return 0
        left = self.left_today(db, now)
        if left and left[1] < 1:
            return 0
        return min(together - busy, max(1, int(free / typical)), int(left[1]) if left else 99)

    def idle(self, db, now):
        """Has the AI had too little to do lately? Only a lively world cares."""
        if (
            self.name != "lively"
            or self.life.looking
            or places.between(now.minute, self.life.world.night, self.life.world.morning)
        ):
            return False
        window = max(300, 5 * self.typical(db))
        spent = db.execute(
            "SELECT coalesce(sum(seconds),0) FROM look WHERE t>? AND t<=?", (now.t - int(window * 1000), now.t)
        ).fetchone()[0]
        return spent < 0.8 * self.share(now) * window

    def gap(self, m, row):
        """Milliseconds until somebody looks up by themselves."""
        now, db = m.now, m.db
        about = max(1, db.execute("SELECT count(*) FROM person WHERE activity NOT IN ('sleep','rest')").fetchone()[0])
        a_second = (
            (1 if self.name == "lively" else 0.6) * self.share(now) / self.typical(db)
        )  # calm leaves room for whoever is woken
        left = self.left_today(db, now)
        if left:
            a_second = min(a_second, max(1, left[0]) * 0.7 / left[2])
        gap = max(self.least(), about / a_second * 1000)
        if self.life.early(now):
            gap = min(max(45_000, gap / 4), 3 * MINUTE)
        elif places.night(m):
            gap *= 2
        gap *= m.chance(f"{m.key}|gap").uniform(0.7, 1.3)
        if row["wasted"] > 1:  # whoever gets nowhere waits longer each time
            gap *= 2 ** min(row["wasted"] - 1, 5)
        return int(min(gap, MOST_GAP))
