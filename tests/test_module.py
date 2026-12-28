"""What docs/a-module.md promises to a module, and to a program of one's own on the engine."""

from contextlib import redirect_stdout
from fnmatch import fnmatch
import io
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import signal
import sqlite3
import subprocess
import sys
import threading
import time
import tomllib
import unittest
from unittest.mock import patch

from engine_help import LIMITS, MONDAY_NOON, Room
import worlds
from worlds import asks, life, places, pretend, reads, steps, store, talk
from worlds.pretend import Script, Trouble

ROOT = Path(__file__).parents[1]
KITTY = ROOT / "examples" / "kitty.py"
PAGE = (ROOT / "docs" / "a-module.md").read_text(encoding="utf-8")
HOUR = 3600


class Modules(Room):
    def setUp(self):
        super().setUp()
        for register in (steps.STEPS, steps.WAKES, steps.ACTIVITIES, steps.DAILY, reads.PARTS, asks.ASKS, store.GROWN):
            self.enterContext(patch.dict(register))  # what a test adds is gone afterwards

    def open(self, name="world.db"):
        ledger = store.Store(self.folder / name, safe=False)
        self.addCleanup(ledger.close)
        return ledger

    def test_the_kitty_in_a_world_that_was_there_before_it(self):
        self.begin()
        self.life.store.close()
        self.assertNotIn("chip_in", steps.STEPS)  # nothing is there that nobody chose
        runpy.run_path(str(KITTY))
        self.life = life.Life(self.open(), None, Script(), None, self.clock, {"limits": LIMITS})
        self.quiet()
        for who in ("ida", "lena"):
            with self.life.store.read() as db:
                offer = steps.STEPS["chip_in"].offer(self.life.moment(db, who))
            self.assertIn("put coins into the kitty", offer.line)
            self.works(who, {"op": "chip_in", "much": 5})
        self.assertIn("One share a day", self.refused("ida", {"op": "chip_in", "much": 5}))
        self.assertIn("There are 10 euros in the kitty, from Ida and you.", self.page("lena")[1])
        self.turn(23 * HOUR)
        lines = self.rows(
            "SELECT account,coins FROM line JOIN entry ON id=entry WHERE key LIKE 'kitty-draw-%' ORDER BY coins"
        )
        self.assertEqual([line["coins"] for line in lines], [-10, 10])
        self.assertIn(lines[1]["account"], ("purse:ida", "purse:lena"))
        woken = self.rows("SELECT who FROM wake WHERE reason='kitty'")
        self.assertEqual([f"purse:{row['who']}" for row in woken], [lines[1]["account"]])
        self.assertIn("The kitty was opened.", self.page("ida")[1])
        self.assertEqual(self.rows("SELECT * FROM kitty_share"), [])
        self.audit()

    # == What it adds, when something goes wrong ==

    def test_a_note_gets_somebody_out_of_the_nap_of_a_module(self):
        over = lambda m, row, detail, cut: ended.append(cut)
        ended, nap = [], steps.Activity("nap", lambda *_: 5, over, lambda *_: "napping", "asleep", alert=False)
        steps.add(nap)
        self.begin()
        self.quiet()
        with self.life.store.write() as db:
            self.life.moment(db, "ida").begin("nap", self.life.t() + 2 * HOUR * 1000)
            self.life.moment(db).wake("ida", "note", 0, "a")
        self.assertEqual(self.life.tick(), ["ida"])
        self.life.look("ida")
        self.assertEqual((ended, [row["why"] for row in self.rows("SELECT why FROM look")]), ([True], ["note"]))
        self.assertEqual(self.life.tick(), [])  # or the clock would call her again and again, without a second between

    def test_an_activity_that_breaks_at_its_end_is_over_all_the_same(self):
        def over(m, row, detail, cut):
            m.tell(m.who, "juggle", "You dropped a ball.")
            raise KeyError("ball")

        steps.add(steps.Activity("juggle", lambda *_: -5, over, lambda *_: "juggling", alert=False))
        for how in ("its time is up", "the program was off"):
            with self.subTest(how), redirect_stdout(io.StringIO()) as said:
                self.begin(clock="now", name=how + ".db")
                self.quiet()
                with self.life.store.write() as db:
                    self.life.moment(db, "ida").begin("juggle", self.life.t() + 60_000)
                if how == "its time is up":
                    self.turn(120)
                else:
                    self.life.stop()
                    self.clock.turn(HOUR)
                    self.again()
                self.assertEqual((self.person("ida")["activity"], self.person("ida")["until"]), ("up", None))
                self.assertEqual(self.rows("SELECT * FROM news WHERE kind='juggle'"), [])  # all of it or nothing
                self.assertIn("The end of juggle of ida went wrong: KeyError in test_module.py", said.getvalue())

    def test_what_was_done_out_there_before_a_crash_counts_also_when_they_fell_asleep(self):
        sent, dead = [], [True]

        def send(out):
            sent.append(out.key)
            if dead and dead.pop():
                raise KeyboardInterrupt
            return "Sent."

        steps.add(steps.Step("letter", {}, lambda m: steps.Offer(""), lambda m, result: result, outside=send))
        self.begin(clock="always")
        self.quiet()
        with self.assertRaises(KeyboardInterrupt):
            self.does("ida", {"op": "letter"}, {"op": "remember", "about": "Bruno", "note": "He sings."})
        self.clock.turn(48 * HOUR)
        self.assertIn("ida", self.again().tick())
        self.assertEqual(self.person("ida")["activity"], "sleep")  # worn out, after two days
        self.life.look("ida")
        self.assertEqual(sent, ["ida-000001-0"] * 2)
        said = [(row["state"], row["said"]) for row in self.rows("SELECT * FROM step ORDER BY n")]
        self.assertEqual(said, [("ok", "Sent."), ("no", "It was too late for that.")])

    def test_what_a_module_has_somebody_woken_for_later_outlives_a_closed_lid(self):
        steps.add(steps.Wake("alarm"))
        for clock, gap in (("story", 600), ("now", 600), ("always", 600), ("now", -600), ("always", -600)):
            with self.subTest(clock, gap=gap):
                self.begin(clock=clock, name=f"{clock}{gap}.db")
                self.quiet()
                with self.life.store.write() as db:
                    self.life.moment(db).wake("ida", "text", 5, "c1")
                    self.life.moment(db).wake("ida", "alarm", 3 * HOUR)
                self.clock.turn(gap)
                self.life.tick()
                there = {row["reason"] for row in self.rows("SELECT reason FROM wake WHERE who='ida'")}
                self.assertIn("alarm", there)
                if clock == "now":
                    self.assertEqual(there, {"alarm", "after_pause"})

    def test_a_bad_answer_before_bed_makes_nobody_deaf_to_a_note(self):
        self.begin(clock="always", mind=Script(Trouble("refused", "No.")), at=MONDAY_NOON + 14 * HOUR * 1000)
        self.quiet()
        self.life.look("ida")
        with self.life.store.write() as db:
            places.lie_down(self.life.moment(db, "ida"))
        self.turn(HOUR / 2)
        with self.life.store.write() as db:
            self.life.moment(db).wake("ida", "note", 1, "a")
        pretend.live(self.life, self.clock, 60)
        self.assertEqual(self.one("SELECT why FROM look WHERE state='done'")["why"], "note")

    def test_who_is_woken_reads_what_was_told_and_not_the_words_of_the_wake(self):
        steps.add(steps.Wake("alarm", "Your alarm rang."))
        self.begin()
        self.quiet()
        with self.life.store.write() as db:
            self.life.moment(db).tell("ida", "alarm", "It rang at your ear.")
            self.life.moment(db).wake("ida", "alarm", 0)
        self.life.look("ida")
        user = self.life.mind.asked[-1]["user"]
        self.assertEqual(("It rang at your ear." in user, "Your alarm rang." in user), (True, False))
        self.assertIn("m.tell()", next(line for line in PAGE.splitlines() if "steps.add(Wake(" in line))

    def busking(self, closes=True):
        """A show that pays one coin for each five minutes, as the page says one should count them."""
        ends = re.search(r"`(min\([^`]+)`", PAGE)
        ends = ends[1] if ends else "m.now.t"

        def over(m, row, detail, cut):
            coins = int(eval(ends, {"m": m, "row": row, "min": min}) - row["since"]) // 300_000
            lines = {"outside:show": -coins, f"purse:{m.who}": coins}
            store.record(m.db, m.now, f"show-{m.who}-{row['since']}", "show", lines, "A show.")

        def play(m):
            m.begin("busk", m.now.t + 20 * 60_000)
            return "You play."

        steps.add(steps.Activity("busk", lambda world, row: -5, over, lambda *_: "playing"))
        steps.add(steps.Step("busk", {}, lambda m: steps.Offer("play."), play, closes=closes))

    def test_the_page_says_how_a_step_that_begins_an_activity_comes_last(self):
        row = next(line for line in PAGE.splitlines() if "steps.add(Activity(" in line)
        self.busking(closes="closes=True" in row)
        self.begin()
        self.quiet()
        self.works("ida", {"op": "busk"}, {"op": "rest", "minutes": 10})
        self.assertEqual(self.person("ida")["activity"], "busk")

    def test_who_has_nothing_to_say_goes_on_with_what_a_module_let_them_begin(self):
        self.busking()
        steps.add(steps.Activity("dawdle", lambda world, row: -5, lambda *_: None, lambda *_: "dawdling"))
        self.begin()
        self.quiet()
        before = self.purse("ida")
        self.works("ida", {"op": "busk"})
        self.turn(4 * 60)
        self.works("ida", {"op": "rest", "minutes": 10})
        self.assertEqual(self.person("ida")["activity"], "busk")
        self.turn(17 * 60)
        self.assertEqual(self.purse("ida"), before + 4)
        with self.life.store.write() as db:
            self.life.moment(db, "ida").begin("dawdle")
        self.works("ida", {"op": "rest", "minutes": 10})  # without an end they would never sleep again
        self.assertEqual(self.person("ida")["activity"], "rest")

    def test_an_activity_that_ends_days_late_pays_no_more_as_the_page_counts(self):
        self.busking()
        self.begin(clock="always")
        self.quiet()
        self.works("ida", {"op": "busk"})
        self.life.stop()
        self.clock.turn(3 * 24 * HOUR)
        self.again().tick()
        self.assertEqual(self.one("SELECT coins FROM line WHERE account='outside:show'")["coins"], -4)

    def test_the_page_names_every_module_whose_names_the_engine_uses(self):
        with self.open().read() as db:
            taken = "SELECT DISTINCT tbl_name FROM sqlite_schema WHERE type='index' AND name GLOB tbl_name || '_*'"
            taken = {row[0] for row in db.execute(taken)}
        named = re.search(r"don't\s+call a module (.*?)\.", PAGE, re.DOTALL)
        self.assertEqual(set(re.findall(r"`(\w+)`", named[1])) if named else set(), taken)

    # == The ledger grows ==

    def test_each_text_runs_once_in_every_ledger_and_whole(self):
        one = "CREATE TABLE jar_one(n INTEGER) STRICT"
        two = "ALTER TABLE jar_one ADD COLUMN lid TEXT; CREATE TABLE jar_two(n INTEGER) STRICT"
        for texts, there in (
            ([one], ["jar_one"]),
            ([one, two + "; CRATE TABLE jar_three(n INTEGER)"], None),
            ([one], ["jar_one"]),  # nothing of the broken one is left
            ([one, two], ["jar_one", "jar_two"]),
            ([one, two], ["jar_one", "jar_two"]),
            ([one], ["jar_one", "jar_two"]),  # yesterday's module gets along with it
        ):
            with self.subTest(texts), patch.dict(store.GROWN):
                store.tables("jar", *texts)
                if there is None:
                    with self.assertRaisesRegex(store.WrongLedger, "CRATE"):
                        store.Store(self.folder / "world.db", safe=False)
                    continue
                with self.open().read() as db:
                    rows = db.execute("SELECT name FROM sqlite_schema WHERE name LIKE 'jar%' ORDER BY 1")
                    self.assertEqual([row[0] for row in rows], there)
        with self.assertRaisesRegex(ValueError, "tables of jar already"):
            store.tables("jar")
            store.tables("jar")

    def test_a_text_may_end_in_a_comment_and_hold_a_trigger(self):
        trigger = (
            "CREATE TRIGGER jar_stays BEFORE DELETE ON jar_one BEGIN SELECT raise(ABORT, 'a; b'); SELECT 1; END; -- c;d"
        )
        for n, end in enumerate(("-- one row a day", "/* one; row */", ";", f"; {trigger}", "; -- one row a day\n")):
            with self.subTest(end), patch.dict(store.GROWN):
                store.tables("jar's", f"CREATE TABLE jar_one(n INTEGER) STRICT {end}", "CREATE TABLE jar_two(n INTEGER)")
                for _ in range(2):  # the second time everything is there already
                    ledger = self.open(f"{n}.db")
                    with ledger.write() as db:
                        db.execute("INSERT INTO jar_one(n) VALUES(1)")
                        rows = db.execute("SELECT name,n FROM grown").fetchall()
                    self.assertEqual([tuple(row) for row in rows], [("jar's", 0), ("jar's", 1)])
                    ledger.close()

    def test_another_program_lets_the_ledger_grow_at_the_same_moment(self):
        self.open().close()
        one, opened = "CREATE TABLE jar_one(n INTEGER) STRICT", []
        store.tables("jar", one)
        quicker = sqlite3.connect(self.folder / "world.db", isolation_level=None)
        self.addCleanup(quicker.close)
        quicker.executescript(f"BEGIN IMMEDIATE; {one}; INSERT INTO grown(name,n) VALUES('jar',0);")
        slower = threading.Thread(target=lambda: opened.append(self.open()))
        slower.start()
        slower.join(0.3)
        self.assertEqual(opened, [])  # it waits
        quicker.execute("COMMIT")
        slower.join(20)
        self.assertEqual(len(opened), 1)

    def test_the_page_names_every_table_that_loses_rows(self):
        named = set(re.findall(r"`(\w+)`", re.search(r"no `REFERENCES` to (.*?), because", PAGE, re.DOTALL)[1]))
        lost = set()

        def watch(action, table, *_):
            if action == sqlite3.SQLITE_DELETE:
                lost.add(table)
            return sqlite3.SQLITE_OK

        self.begin()
        self.life.store._writer.set_authorizer(watch)
        for note in ("He sings in the rain.", "He owes money.", "Lost a bicycle.", "Plays chess at dawn."):
            self.works("ida", {"op": "remember", "about": "Bruno", "note": note})
        self.turn(24 * HOUR)
        self.assertEqual(lost, named)

    def test_the_version_before_gets_along_with_a_ledger_that_has_grown(self):
        with self.open().read() as db:
            tables = [row[0] for row in db.execute("SELECT name FROM sqlite_schema WHERE type='table'")]
        self.assertEqual([name for name in tables if "_" in name], [])  # these names belong to the modules
        later = [f"ALTER TABLE {name} ADD COLUMN later TEXT;" for name in tables]
        with patch.dict(store.GROWN, {"worlds": ["".join(later), "CREATE TABLE lamp(n INTEGER) STRICT"]}):
            self.open()
        self.begin(mind=pretend.Dice(2))
        pretend.live(self.life, self.clock, 24 * HOUR)
        self.assertIn("later", self.one("SELECT * FROM entry"))
        self.assertGreater(self.one("SELECT count(*) AS n FROM look WHERE state='done'")["n"], 50)
        self.assertEqual(self.rows("SELECT * FROM look WHERE failed='fault'"), [])
        self.assertGreater(self.one("SELECT count(*) AS n FROM daily")["n"], 2)
        self.audit()

    # == Steps ==

    def test_a_step_can_read_its_answer_itself(self):
        def read(m, body):
            if not isinstance(body.get("cups"), list):
                raise steps.No("Which cups?")
            return {"cups": body["cups"], "sugar": body.get("sugar")}

        stir = lambda m, cups, sugar: f"{len(cups)} cups, sugar: {sugar}."
        steps.add(steps.Step("stir", {}, lambda m: steps.Offer("stir."), stir, read=read))
        self.begin()
        self.quiet()
        self.assertEqual(self.works("ida", {"op": "stir", "cups": [{"color": "blue"}]}), ["1 cups, sugar: None."])
        self.assertEqual(self.refused("ida", {"op": "stir"}), "Which cups?")

    def test_a_slow_step_reads_what_the_ai_wrote_both_times(self):
        got = []

        def read(m, body):
            got.append(body)
            return {name: value for name, value in body.items() if name != "op"}

        sent = lambda m, to, result: f"{result} to {to}."
        steps.add(steps.Step("letter", {}, lambda m: steps.Offer(""), sent, outside=lambda out, to: "Sent", read=read))
        self.begin()
        self.quiet()
        self.assertEqual(self.works("ida", {"op": "letter", "to": ["Rome"]}), ["Sent to ['Rome']."])
        self.assertEqual(got, [{"op": "letter", "to": ["Rome"]}] * 2)

    def test_a_read_that_breaks_costs_one_step_and_not_the_whole_look(self):
        for outside in (None, lambda out, **fields: "done"):
            with self.subTest(outside), patch.dict(steps.STEPS), redirect_stdout(io.StringIO()):
                read = lambda m, body: {"cups": body["cups"]}
                act = lambda m, cups, result=None: "Stirred."
                steps.add(steps.Step("stir", {}, lambda m: steps.Offer(""), act, outside=outside, read=read))
                self.begin(name=f"{bool(outside)}.db")
                self.quiet()
                said = self.does("ida", {"op": "stir"}, {"op": "rest", "minutes": 10})
                self.assertEqual([state for state, _ in said], ["no", "ok"])
                self.assertEqual(said[0][1], life.OURS)

    def test_a_slow_step_is_done_when_it_was_offered_and_to_its_end_after_a_crash(self):
        rung, dead = [], [True]

        def ring(out):
            rung.append(out.key)
            if dead and dead.pop():
                raise KeyboardInterrupt
            return "Rang."

        odd = lambda m: steps.Offer("") if m.chance(f"{m.key}|ring").random() < 0.5 else None
        early = lambda m: steps.Offer("") if m.now.minute < 12 * 60 + 5 else None
        with patch.dict(steps.STEPS):
            steps.add(steps.Step("ring", {}, early, lambda m, result: result, outside=ring))
            self.begin(clock="now")
            self.quiet()
            with self.assertRaises(KeyboardInterrupt):
                self.does("ida", {"op": "ring"})
            self.clock.turn(10 * 60)  # now it's too late to begin with it, but it has begun
            self.again().look("ida")
            self.assertEqual((rung[0], [row["state"] for row in self.rows("SELECT state FROM step")]), (rung[1], ["ok"]))
            self.assertEqual(self.refused("ida", {"op": "ring"}), "You can't do that here.")
        steps.add(steps.Step("ring", {}, odd, lambda m, result: result, outside=ring))
        for _ in range(20):
            self.clock.turn(60)
            with self.life.store.read() as db:
                n = db.execute("SELECT max(n) FROM look WHERE who='ida'").fetchone()[0] + 1
                offered = odd(self.life.moment(db, "ida", f"ida-{n:06d}")) is not None
            self.assertEqual(self.does("ida", {"op": "ring"})[0][0], "ok" if offered else "no")

    def test_a_step_with_a_capital_letter_is_refused_at_once(self):
        with self.assertRaisesRegex(ValueError, "small letters"):
            steps.add(steps.Step("chipIn", {}, lambda m: None, lambda m: ""))

    def test_without_rent_nobody_reads_about_rent(self):
        self.begin()
        self.assertIn("rent", self.page("ida")[1])
        del steps.DAILY["rent"]
        self.assertNotIn("rent", self.page("ida")[1])

    def test_a_slow_step_needs_no_rooms_and_has_the_same_key_after_a_crash(self):
        heard = []

        def ring(out):
            heard.append(out.key)
            with self.life.store.write():  # nobody holds the ledger meanwhile
                pass
            if len(heard) == 1:
                raise KeyboardInterrupt  # the program is killed in the middle of it
            return "Nobody was at home."

        steps.add(steps.Step("ring", {}, lambda m: steps.Offer("ring."), lambda m, result: result, outside=ring))
        self.begin(rooms=False)
        self.quiet()
        with self.assertRaises(KeyboardInterrupt):
            self.does("ida", {"op": "ring"})
        self.again().look("ida")
        self.assertEqual(heard, ["ida-000001-0"] * 2)
        self.assertEqual(self.one("SELECT said FROM step")["said"], "Nobody was at home.")
        self.assertEqual(self.refused("ida", {"op": "read_note", "name": "soup"}), "You can't do that here.")

    def test_steps_and_parts_of_the_engine_can_be_taken_out(self):
        for op in ("give", "run", "text", "make_group"):
            del steps.STEPS[op]
        del reads.PARTS["purse"], steps.DAILY["rent"]
        self.begin(mind=pretend.Dice(2))
        pretend.live(self.life, self.clock, 2 * 24 * HOUR)
        self.assertGreater(self.one("SELECT count(*) AS n FROM look WHERE state='done'")["n"], 50)
        self.assertEqual(self.rows("SELECT * FROM step WHERE op IN ('give','run','text')"), [])
        self.assertEqual(self.rows("SELECT * FROM entry WHERE what='rent'"), [])
        self.audit()

    # == A module that breaks, or is gone ==

    def test_a_world_goes_on_without_a_module_it_once_had(self):
        steps.add(steps.Activity("juggle", lambda world, row: -5, lambda *_: None, lambda *_: "juggling"))
        self.begin()
        with self.life.store.write() as db:
            self.life.moment(db, "ida").begin("juggle", self.life.t() + HOUR * 1000)
        self.change("DELETE FROM wake")  # nothing else gets her to look up
        self.change("UPDATE person SET next_look=NULL")
        del steps.ACTIVITIES["juggle"]
        said = io.StringIO()
        with redirect_stdout(said):
            self.again()
        self.assertIn("ida was busy with something nobody here knows any more", said.getvalue())
        pretend.live(self.life, self.clock, HOUR / 2)
        self.assertGreater(self.one("SELECT count(*) AS n FROM look WHERE who='ida' AND state='done'")["n"], 0)

    def test_the_log_names_the_file_of_the_module(self):
        file = self.folder / "juggling.py"
        file.write_text("import json\n\n\ndef act(m):\n    return json.loads('{')\n")
        steps.add(steps.Step("juggle", {}, lambda m: steps.Offer("juggle."), runpy.run_path(str(file))["act"]))
        self.begin()
        self.quiet()
        said = io.StringIO()
        with redirect_stdout(said):
            self.refused("ida", {"op": "juggle"})
        self.assertIn("JSONDecodeError in juggling.py line 5", said.getvalue())
        with patch.object(worlds, "PYTHONS_OWN", str(self.folder)):  # one that pip has put beside Python's own
            installed = compile("{}['tea']", str(self.folder / "site-packages" / "kettle.py"), "exec")
            try:
                exec(installed)
            except KeyError as error:
                self.assertEqual(worlds.where(error), "KeyError in kettle.py line 1")


class Programs(Room):
    """A program of one's own, with a Life of its own."""

    def test_a_page_an_answer_and_a_pace_of_ones_own(self):
        test = self

        class Mine(life.Life):
            def page(self, look, again=None):
                free = threading.Thread(target=lambda: test.change("UPDATE person SET feeling='happy' WHERE id='lena'"))
                free.start()  # a page may ask somebody far away, so the ledger is free meanwhile
                free.join(5)
                test.assertFalse(free.is_alive())
                return "Who you are.", f"{look['why']}, {again and again[0]}", {"type": "array"}

            def parse(self, text):
                if not text.startswith("["):
                    raise reads.Garbled("That's no list.")
                return reads.Answer("", "", json.loads(text))

        class Slow(life.Pace):
            def gap(self, m, row):
                return 7 * 60_000

            def woken(self, now):
                return 90_000

        facts = [{"op": "remember", "about": "Bruno", "note": f"owes me {n} soups"} for n in range(2, 7)]
        self.begin(mind=Script("Certainly!", json.dumps(facts)))
        self.life = Mine(self.life.store, None, self.life.mind, None, self.clock, self.life.settings)
        self.life.pace = Slow(self.life)
        self.quiet()
        self.change("UPDATE person SET place='kiosk'")
        self.life.look("ida")
        asked = [(one["user"], one["shape"]) for one in self.life.mind.asked]
        self.assertEqual(asked, [("time, None", {"type": "array"}), ("time, That's no list.", {"type": "array"})])
        self.assertEqual([row["state"] for row in self.rows("SELECT state FROM step")], ["ok"] * 5)
        self.assertEqual(self.person("ida")["next_look"], self.life.t() + 7 * 60_000)
        with self.life.store.write() as db:
            self.life.moment(db, "bruno").wake("ida", "text", 0, "c1")
        self.assertEqual(self.life.due_of("ida")[0], self.life.t() + 90_000)

    def test_with_the_clock_always_one_ai_is_away_and_the_others_go_on(self):
        class Two(Script):
            gone = True

            def think(self, who, look, *asked, **more):
                if who == "ida" and self.gone:
                    tries.append(look)
                    raise Trouble("gone", "That AI is away.")
                return super().think(who, look, *asked, **more)

            def away(self):
                return Trouble("gone", "Nobody can think, as far as I know.")

        tries, mind = [], Two()
        self.begin(clock="always", mind=mind, limits={"pace": "lively"})
        self.quiet()
        self.change("UPDATE person SET next_look=? WHERE id<>'ida'", self.life.t())
        with self.life.store.write() as db:
            self.life.moment(db).wake("ida", "note", 1, "a")
        pretend.live(self.life, self.clock, 3 * HOUR)
        self.assertEqual((self.life.why_still(), self.life.t()), (None, self.clock()))
        self.assertGreater(self.one("SELECT count(*) AS n FROM look WHERE who='bruno' AND state='done'")["n"], 2)
        self.assertIn(len(tries), range(5, 14))  # after 1, 2, 4, 8, 16 and then every 30 minutes
        self.assertEqual(len(set(tries)), len(tries))  # and never twice with the same id
        mind.gone = False
        pretend.live(self.life, self.clock, HOUR / 2 + 60)
        first = self.one("SELECT why FROM look WHERE who='ida' AND state='done' ORDER BY n LIMIT 1")
        self.assertIn("note", first["why"])  # what had woken her is not forgotten

    def test_an_ai_that_always_says_soon_is_left_alone_for_longer_each_time(self):
        for name, far in (("soon", 20_000), ("past", -HOUR * 1000)):
            with self.subTest(name):
                self.begin(clock="always", name=name + ".db")
                self.quiet()
                self.change("UPDATE person SET next_look=? WHERE id='ida'", self.life.t())
                tries = []

                def think(who, *asked, **more):
                    tries.append(who)
                    raise Trouble("gone", "Away.", self.clock() + far)

                with patch.object(self.life.mind, "think", think):
                    pretend.live(self.life, self.clock, 2 * HOUR)
                self.assertIn(tries.count("ida"), range(5, 15))

    def test_with_the_clock_always_rubbish_uses_up_what_had_woken_them(self):
        self.begin(clock="always", mind=Script("Certainly!", "Of course!"))
        self.quiet()
        with self.life.store.write() as db:
            self.life.moment(db).wake("ida", "note", 0, "a")
        self.life.look("ida")
        self.assertEqual(self.rows("SELECT * FROM wake"), [])
        self.assertGreater(self.person("ida")["not_before"], self.life.t())

    def test_a_clock_that_goes_back_leaves_nobody_waiting_for_it(self):
        for clock in ("now", "always"):
            with self.subTest(clock):
                self.begin(clock=clock, mind=pretend.Dice(2), name=f"{clock}.db")
                pretend.live(self.life, self.clock, 3 * HOUR)
                before = self.one("SELECT count(*) AS n FROM look")["n"]
                self.clock.turn(-5 * HOUR)
                pretend.live(self.life, self.clock, HOUR)
                self.assertGreater(self.one("SELECT count(*) AS n FROM look")["n"], before + 5)

    def test_a_note_gets_a_sleeper_whose_ai_is_away_out_of_bed_once(self):
        self.begin(clock="always", at=MONDAY_NOON + 14 * HOUR * 1000)
        with self.life.store.write() as db:
            places.lie_down(self.life.moment(db, "ida"))
            self.life.moment(db).wake("ida", "note", 1, "a")

        def think(*asked, **more):
            raise Trouble("gone", "Away.")

        with patch.object(self.life.mind, "think", think):
            pretend.live(self.life, self.clock, 5 * HOUR)
        self.assertEqual(len(self.rows("SELECT * FROM event WHERE who='ida' AND kind='sleep'")), 2)
        self.assertEqual(self.person("ida")["activity"], "sleep")
        self.assertIn("note", [row["reason"] for row in self.rows("SELECT * FROM wake WHERE who='ida'")])

    def test_a_parse_that_breaks_while_the_ai_is_away_does_not_ask_it_every_second(self):
        class Mine(life.Life):
            def parse(self, text):
                raise ValueError("no JSON")

        self.begin()
        self.quiet()
        mind = Script(Trouble("gone", "Away."))
        self.life = Mine(self.life.store, None, mind, None, self.clock, self.life.settings)
        with redirect_stdout(io.StringIO()):
            self.life.look("ida")
            for _ in range(600):
                for who in self.life.tick():
                    self.life.look(who)
                self.clock.turn(1)
        self.assertIn(len(mind.asked), range(3, 9))

    def test_the_end_waits_for_a_page_and_nobody_is_asked_after_it(self):
        writing, enough, ended = threading.Event(), threading.Event(), []

        class Mine(life.Life):
            def page(self, look, again=None):
                writing.set()
                enough.wait(10)
                ended.append("page")
                return "Who you are.", "What is new.", {}

        self.begin()
        self.life = Mine(self.life.store, None, self.life.mind, None, self.clock, self.life.settings)
        looking = threading.Thread(target=self.life.look, args=("ida",))
        looking.start()
        writing.wait(10)
        stopping = threading.Thread(target=lambda: (self.life.stop(), ended.append("stop")))
        stopping.start()
        stopping.join(0.3)
        self.assertEqual(ended, [])  # or the ledger would be closed under the page
        enough.set()
        stopping.join(10)
        looking.join(10)
        self.assertEqual((ended, self.life.mind.asked), (["page", "stop"], []))

    def test_a_text_that_comes_while_the_page_is_written_pushes_no_other_out_for_good(self):
        test = self

        class Mine(life.Life):
            def page(self, look, again=None):
                if not test.life.mind.asked:
                    test.says("lena", "Night Shift", "One more thing.")
                return super().page(look, again)

        self.begin()
        self.life = Mine(self.life.store, None, self.life.mind, None, self.clock, self.life.settings)
        with self.life.store.write() as db:
            talk.open_group(self.life.moment(db, "ida"), "Cellar", ["ida", "bruno", "lena"])
        self.change("UPDATE member SET read_message=(SELECT max(id) FROM message)")
        self.quiet()
        self.says("bruno", "Night Shift", "One.")
        self.says("bruno", "bruno+ida", "The cellar door is open.")
        self.says("lena", "Cellar", "Two.")
        self.says("lena", "ida+lena", "Three.")
        self.clock.turn(20)  # so that the texts to her alone have woken her
        self.life.look("ida")
        self.assertNotIn("cellar door", self.life.mind.asked[0]["user"])
        left = [row["ref"] for row in self.rows("SELECT ref FROM wake WHERE who='ida' AND reason='text'")]
        self.assertIn("bruno+ida", left)
        self.assertNotIn("ida+lena", left)
        self.assertIn("cellar door", self.page("ida")[1])

    def says(self, who, chat, words):
        self.clock.turn(5)
        found = self.rows("SELECT id FROM chat WHERE name=?", chat)
        with self.life.store.write() as db:
            talk.deliver(self.life.moment(db, who), found[0]["id"] if found else chat, words)

    def test_an_ai_says_when_another_try_is_worth_it(self):
        self.begin(clock="always")
        # A time that is over already is no time, and nobody waits longer than half an hour
        for far, waits in ((-60_000, 5_000), (45_000, 45_000), (9 * HOUR * 1000, HOUR * 1000 / 2)):
            self.life.mind.answers = [Trouble("limit", "Enough for now.", self.clock() + far)]
            self.life.look("ida")
            self.assertEqual(self.person("ida")["not_before"] - self.life.t(), waits)

    def test_with_the_clock_always_nothing_that_was_due_is_forgotten(self):
        late = []
        kettle = steps.Daily("kettle", lambda world: 13 * 60, lambda m, late_: late.append(late_))
        for gap in ("the program was off", "the lid was closed", "the watcher paused it"):
            with self.subTest(gap), patch.dict(steps.DAILY, {"kettle": kettle}):
                late.clear()
                self.begin(clock="always", name=gap + ".db")
                self.quiet()
                with self.life.store.write() as db:
                    self.life.moment(db, "ida").wake("bruno", "text", HOUR, "c1")
                if gap == "the program was off":
                    self.life.stop()
                elif gap == "the watcher paused it":
                    self.life.pause()
                self.clock.turn(3 * HOUR)
                if gap == "the program was off":
                    self.again()
                elif gap == "the watcher paused it":
                    self.assertEqual(self.life.tick(), [])
                    self.life.go_on()
                self.assertEqual(self.life.tick(), ["bruno"])
                self.assertEqual((self.life.t(), late), (self.clock(), [True]))
                self.assertEqual([row["reason"] for row in self.rows("SELECT * FROM wake")], ["text"])

    # == What docs/a-module.md shows ==

    def run_it(self, code, *files):
        """Runs it as somebody would who has put the files beside it."""
        for name, text in files:
            (self.folder / name).write_text(text, encoding="utf-8")
        way = {**os.environ, "PYTHONPATH": str(ROOT / "engine"), "PYTHONDONTWRITEBYTECODE": "1"}
        way |= {"PYTHONWARNINGS": "", "PYTHONDEVMODE": ""}  # or a shell that has them says more than the program does
        return subprocess.Popen(
            [sys.executable, "-c", code], cwd=self.folder, env=way, stdout=-1, stderr=-1, text=True, encoding="utf-8"
        )

    def test_the_program_on_the_page_lives_until_somebody_stops_it(self):
        code = next(block for block in re.findall(r"```python\n(.*?)```", PAGE, re.DOTALL) if "MyMind" in block)
        said, wrong = self.run_it(code).communicate(timeout=60)
        self.assertIn("There's no folder", said + wrong)  # somebody who has only the wheel has no world yet
        self.assertNotIn("Traceback", wrong)
        for file in self.folder.glob("ledger.db*"):
            file.unlink()
        shutil.copytree(ROOT / "worlds" / "chai-stall", self.folder / "worlds" / "chai-stall")
        # A shell that runs the tests in the background switches this signal off, and the program would inherit that
        self.addCleanup(signal.signal, signal.SIGINT, signal.signal(signal.SIGINT, signal.default_int_handler))
        program = self.run_it(code)
        self.addCleanup(program.kill)
        end, looks = time.monotonic() + 60, 0
        while not looks and time.monotonic() < end and program.poll() is None:
            time.sleep(0.2)
            try:
                with sqlite3.connect(f"file:{self.folder / 'ledger.db'}?mode=ro", uri=True) as db:
                    looks = db.execute("SELECT count(*) FROM look WHERE state='done'").fetchone()[0]
                db.close()
            except sqlite3.OperationalError:
                pass  # it isn't there yet
        self.assertGreater(looks, 0)
        program.send_signal(signal.SIGINT)
        said, wrong = program.communicate(timeout=60)
        self.assertEqual((program.returncode, wrong), (0, ""))

    def test_what_the_page_takes_out_can_be_taken_out_as_it_says(self):
        lines = re.findall(r"`(del [^`]+)`", PAGE)
        self.assertGreater(len(lines), 2)
        life_first = "life, " if "`worlds.life`" in PAGE else ""
        said, wrong = self.run_it(f"from worlds import {life_first}reads, steps\n" + "\n".join(lines)).communicate(timeout=60)
        self.assertEqual(wrong, "")

    def test_the_package_has_every_file_the_engine_reads(self):
        kinds = tomllib.loads((ROOT / "pyproject.toml").read_text())["tool"]["setuptools"]["package-data"]["worlds"]
        files = [one.name for one in (ROOT / "engine" / "worlds").iterdir() if one.is_file() and one.suffix != ".py"]
        files = [name for name in files if not name.startswith(".")]  # what Finder and editors leave there
        self.assertIn("schema.sql", files)
        self.assertEqual([name for name in files if not any(fnmatch(name, kind) for kind in kinds)], [])


if __name__ == "__main__":
    unittest.main()
