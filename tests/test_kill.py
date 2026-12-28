"""The program is killed at every single write, before and after it, and nothing is lost or done twice.

Each time a child process plays the same evening and dies in the middle. Then another one takes over the ledger it
left behind.
"""

import multiprocessing
import os
import unittest

from engine_help import MONDAY_NOON, TINY, Room
from worlds import life, pretend, store, world

HOUR = 3600
FORKS = multiprocessing.get_context(
    "forkserver"
)  # a clean process that only makes others, however many threads are here
FORKS.set_forkserver_preload(["test_kill"])


# Who looks up, one after the other, and what they decide. They decide the same when they are asked again after a crash.
EVENING = [
    (
        "ida",
        [{"op": "say", "say": "Soup is on."}, {"op": "give", "to": "Bruno", "much": 7}, {"op": "work", "minutes": 30}],
    ),
    (
        "bruno",
        [
            {"op": "take_job", "job": "J1"},
            {"op": "hand_in", "job": "J1", "work": "Otto, Mia, Karl and Fritz."},
            {"op": "text", "to": "Ida", "say": "two euros today, promise"},
        ],
    ),
    (
        "lena",
        [
            {"op": "buy", "what": "a soup"},
            {"op": "write_note", "name": "gloves", "text": "left, blue"},
            {"op": "post_job", "what": "Find the right glove", "pay": 11},
        ],
    ),
    ("ida", [{"op": "take_job", "job": "J3"}, {"op": "hand_in", "job": "J3", "work": "It was in the soup."}]),
    (
        "lena",
        [
            {"op": "pay_job", "job": "J3"},
            {"op": "run", "command": "echo e"},
            {"op": "remember", "about": "Ida", "note": "finds things"},
        ],
    ),
    ("bruno", [{"op": "fly"}, {"op": "go", "place": "the kiosk"}]),
]


class Cut(store.Store):
    """Dies at write number `at`: just before it is on disk, or just after."""

    def __init__(self, path, at=0, after=False):
        self.at, self.after, self.count, self.beat = 0, after, 0, False
        super().__init__(path, safe=False)
        self.at = at

    def _commit(self):
        if self.beat:  # only the time was written down, as it is every few seconds
            self.beat = False
            return super()._commit()
        self.count += 1
        if self.count == self.at and not self.after:
            os._exit(9)
        super()._commit()
        if self.count == self.at:
            os._exit(9)


def evening(ledger, clock, rooms):
    """Six looks, a wage, the rent of the next morning. Whatever has been done already isn't done again."""
    mind = pretend.Script(seconds=2.0)
    one = life.Life(ledger, None, mind, rooms, clock, {"limits": {}})
    keep_time = one._keep_time
    one._keep_time = lambda db: (keep_time(db), setattr(ledger, "beat", True))
    with ledger.read() as db:
        done = db.execute("SELECT count(*) FROM look WHERE state='done'").fetchone()[0]
    for who, do in EVENING[done:]:
        if one.moment_of(who)["activity"] == "go":
            clock.turn(100)
            one.tick()
        mind.answers = [do]  # not asked for when the answer is on disk already
        one.look(who)
    while one.t() < MONDAY_NOON + 24 * HOUR * 1000:
        clock.turn(240)
        one.tick()


def play(path, at, after, room, count):
    """What the program that dies does, from the first line of a new world."""
    clock, ledger = pretend.Clock(MONDAY_NOON), Cut(path, at, after)
    life.begin(ledger, world.read(TINY)[0], clock(), "story", "Europe/Berlin")
    evening(ledger, clock, Written(room))
    count.write_text(str(ledger.count))


def outcome(ledger):
    with ledger.read() as db:
        sums = {row["account"]: row["coins"] for row in db.execute("SELECT * FROM balance WHERE coins<>0")}
        return {
            "money": sums,
            "audit": store.audit(db),
            "steps": [
                tuple(row)
                for row in db.execute(
                    "SELECT who,s.n,op,s.state FROM step s JOIN look l ON l.id=look ORDER BY l.t,l.who,s.n"
                )
            ],
            "texts": [tuple(row) for row in db.execute("SELECT who,say FROM message ORDER BY id")],
            "said": [row[0] for row in db.execute("SELECT said FROM event WHERE kind='say'")],
            "jobs": [tuple(row) for row in db.execute("SELECT id,state,who FROM job ORDER BY id")],
            "minds": [tuple(row) for row in db.execute("SELECT who,note FROM memory")],
            "rent": db.execute("SELECT count(*) FROM daily").fetchone()[0],
        }


class Kill(Room):
    def one(self, at, after):
        """Plays the evening, dies at that write, and lets another program go on. Gives (did it die, writes, outcome,
        commands that ran)."""
        path, room = self.folder / f"{at}{after}.db", self.folder / f"rooms{at}{after}"
        child = FORKS.Process(target=play, args=(path, at, after, room, self.folder / "count"))
        child.start()
        child.join(60)
        self.assertIn(child.exitcode, (0, 9))
        died = child.exitcode == 9
        ledger = store.Store(path, safe=False)
        clock = pretend.Clock(MONDAY_NOON)
        if life.living(ledger) is None:
            life.begin(ledger, world.read(TINY)[0], clock(), "story", "Europe/Berlin")
        elif died:
            with ledger.read() as db:
                clock.at = store.get(db, "time")["at"] + 1000
        if died:
            evening(ledger, clock, Written(room))
        found = outcome(ledger)
        ledger.close()
        ran = (room / "ran").read_text().count("echo e") if (room / "ran").exists() else 0
        return died, found, ran

    def test_a_stop_at_every_single_write_changes_nothing(self):
        _, want, ran = self.one(0, False)
        total = int((self.folder / "count").read_text())
        self.assertEqual((want["audit"], ran, len(want["steps"])), ([], 1, 16))
        self.assertEqual([step[2] for step in want["steps"] if step[3] != "ok"], ["fly"])
        self.assertEqual(
            (want["money"]["purse:ida"], want["money"]["purse:lena"]), (90 - 7 + 4 + 4 + 11 - 12, 60 - 4 - 11 - 12)
        )
        deaths = cut_off = 0
        for after in (False, True):
            for at in range(1, total + 1):
                with self.subTest(write=at, after=after):
                    died, found, ran = self.one(at, after)
                    deaths += died
                    command = next(step for step in found["steps"] if step[2] == "run")
                    self.assertIn((command[3], ran), (("ok", 1), ("cut_off", 0), ("cut_off", 1)))
                    cut_off += command[3] == "cut_off"
                    found["steps"] = [(*step[:3], "ok") if step[2] == "run" else step for step in found["steps"]]
                    self.assertEqual(found, want)
        self.assertGreater(deaths, 100)
        self.assertGreaterEqual(cut_off, 2)


class Written(pretend.Rooms):
    """Writes down on disk which commands ran, so that a dead program can be asked."""

    def run(self, who, command, seconds=20, ahead=0, zone="UTC"):
        self.folder.mkdir(parents=True, exist_ok=True)
        with (self.folder / "ran").open("a") as file:
            file.write(command + "\n")
        return super().run(who, command, seconds)


if __name__ == "__main__":
    unittest.main()
