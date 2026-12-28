"""What the tests of the engine share: a tiny world with a clock one can turn."""

import json
from pathlib import Path
import tempfile
import unittest

from worlds import life, pretend, store, world

TINY = Path(__file__).with_name("worlds") / "tiny"
LIMITS = {"thoughts_a_day": 400, "tokens_a_day": None, "pace": "calm"}
MONDAY_NOON = 1_777_888_800_000  # 2026-05-04 10:00 in UTC, which is noon in Berlin


class Room(unittest.TestCase):
    """A temporary folder, and worlds in it that are closed again at the end."""

    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def begin(
        self,
        folder=TINY,
        clock="story",
        mind=None,
        rooms=True,
        limits=None,
        at=MONDAY_NOON,
        name="world.db",
        zone="Europe/Berlin",
    ):
        made, problems = world.read(folder)
        self.assertEqual(problems, [])
        self.clock = pretend.Clock(at)
        ledger = store.Store(self.folder / name, safe=False)
        self.addCleanup(ledger.close)
        life.begin(ledger, made, self.clock(), clock, zone)
        self.rooms = pretend.Rooms(self.folder / "rooms") if rooms else None
        self.life = life.Life(
            ledger, None, mind or pretend.Script(), self.rooms, self.clock, {"limits": {**LIMITS, **(limits or {})}}
        )
        return self.life

    def again(self, mind=None):
        """The same ledger after the program was gone."""
        self.life = life.Life(self.life.store, None, mind or self.life.mind, self.rooms, self.clock, self.life.settings)
        return self.life

    def rows(self, sql, *values):
        with self.life.store.read() as db:
            return [dict(row) for row in db.execute(sql, values).fetchall()]

    def one(self, sql, *values):
        return self.rows(sql, *values)[0]

    def change(self, sql, *values):
        with self.life.store.write() as db:
            db.execute(sql, values)

    def person(self, who):
        return self.one("SELECT * FROM person WHERE id=?", who)

    def purse(self, who):
        with self.life.store.read() as db:
            return store.balance(db, f"purse:{who}")

    def quiet(self):
        """Nobody has a reason to look up, so that a test decides who does what."""
        self.change("DELETE FROM wake")
        self.change("UPDATE person SET next_look=NULL")

    def does(self, who, *do):
        """Somebody looks up and answers with these steps. Gives [(state, what they were told)]."""
        self.life.mind.answers.insert(0, list(do))
        self.life.look(who)
        look = self.one("SELECT id FROM look WHERE who=? ORDER BY n DESC LIMIT 1", who)
        return [
            (row["state"], row["said"]) for row in self.rows("SELECT * FROM step WHERE look=? ORDER BY n", look["id"])
        ]

    def works(self, who, *do):
        result = self.does(who, *do)
        self.assertTrue(result and all(state == "ok" for state, _ in result), result)
        return [said for _, said in result]

    def refused(self, who, *do):
        result = self.does(who, *do)
        self.assertEqual(result[-1][0], "no", result)
        return result[-1][1]

    def page(self, who):
        """What somebody would read now: (system, user, shape)."""
        from worlds import reads

        with self.life.store.read() as db:
            return reads.page(self.life.moment(db, who, "test"))

    def ops(self, who):
        return [one["properties"]["op"]["enum"][0] for one in self.page(who)[2]["properties"]["do"]["items"]["anyOf"]]

    def turn(self, seconds):
        """Time goes by in small pieces, and only the clock does something."""
        while seconds > 0:
            self.clock.turn(min(60, seconds))
            seconds -= 60
            self.life.tick()

    def audit(self):
        with self.life.store.read() as db:
            self.assertEqual(store.audit(db), [])


def answer(*do, feeling="calm", thought="Let's see."):
    return json.dumps({"feeling": feeling, "thought": thought, "do": list(do)})
