"""One look from the question to what came of it, who looks up when, and what happens when something breaks."""

from contextlib import redirect_stdout
import io
import json
import re
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from engine_help import MONDAY_NOON, Room, answer
from worlds import life, picture, pretend, reads, steps
from worlds.pretend import Script, Trouble

HOUR = 3600


class Looks(Room):
    def test_a_look_from_the_question_to_what_came_of_it(self):
        self.begin()
        self.life.look("ida")
        self.life.mind.answers = [
            answer(
                {"op": "say", "say": "Soup is on."},
                {"op": "remember", "about": "Lena", "note": "wears one glove"},
                feeling="amused",
                thought="She knows.",
            )
        ]
        self.clock.turn(60)
        self.life.look("ida")
        look = self.one("SELECT * FROM look WHERE who='ida' ORDER BY n DESC LIMIT 1")
        self.assertEqual(
            (look["state"], look["tries"], look["feeling"], look["thought"]), ("done", 1, "amused", "She knows.")
        )
        self.assertEqual(
            [row["state"] for row in self.rows("SELECT * FROM step WHERE look=?", look["id"])], ["ok", "ok"]
        )
        self.assertIn('Ida said: "Soup is on."', self.page("lena")[1])
        self.assertIn("About Lena: wears one glove", self.page("ida")[1])

    def test_a_bad_answer_gets_one_more_try_with_the_reason(self):
        self.begin(mind=Script("I would like to rest.", answer({"op": "rest", "minutes": 20})))
        self.life.look("ida")
        first, second = self.life.mind.asked
        self.assertEqual((first["look"], second["look"]), ("ida-000001", "ida-000001-b"))
        self.assertIn("there was no JSON object in it", second["user"])
        self.assertIn("I would like to rest.", second["user"])
        self.assertEqual(self.one("SELECT state,tries FROM look"), {"state": "done", "tries": 2})

    def test_after_two_bad_answers_the_look_is_let_go_and_the_next_one_waits_longer(self):
        self.begin(mind=Script(*["nothing"] * 20))
        waits = []
        for _ in range(4):
            self.life.look("ida")
            waits.append((self.person("ida")["not_before"] - self.life.t()) // 1000)
            self.clock.turn(waits[-1])
        self.assertEqual(waits, [60, 120, 240, 480])
        self.assertEqual({row["state"] for row in self.rows("SELECT * FROM look")}, {"failed"})

    def test_what_did_not_work_is_told_the_next_time_and_only_then(self):
        self.begin()
        words = self.refused("bruno", {"op": "say", "say": "Is anybody here?"})
        self.assertEqual(words, "Nobody is here to hear it.")
        self.assertIn("- say: Nobody is here to hear it.", self.page("bruno")[1])
        self.works("bruno", {"op": "rest", "minutes": 5})
        self.assertNotIn("Nobody is here to hear it.", self.page("bruno")[1])

    def test_whoever_gets_nowhere_waits_longer_each_time(self):
        self.begin(limits={"thoughts_a_day": None})
        self.turn(HOUR)
        gaps = []
        for _ in range(5):
            self.refused("bruno", {"op": "say", "say": "Is anybody here?"})
            gaps.append(self.person("bruno")["next_look"] - self.life.t())
        self.assertLess(gaps[0] * 3, gaps[4])
        self.assertIn("5 times in a row", self.page("bruno")[1])

    def test_strange_steps_never_break_anything(self):
        self.begin()
        for do in (
            [{"op": "fly"}],
            [{"op": 5}],
            ["rest"],
            [{"op": "rest", "minutes": "many"}],
            [{"op": "rest", "minutes": -5}],
            [{"op": "rest"}],
            [{"op": "text", "to": "Nobody", "say": "hi"}],
            [{"op": "text", "to": ["Bruno", "Lena"], "say": "hi"}],
            [{"op": "text", "to": {"a": 1}, "say": "hi"}],
            [{"op": "text", "to": "Bruno", "say": "..."}],
            [{"op": "text", "to": "Bruno", "say": "\ud800"}],
            [{"op": "buy", "what": None}],
            [{"op": "work", "minutes": 1e999}],
            [{"op": "make_group", "name": "x", "who": [[], {}]}],
            [{"op": "give", "to": "Bruno", "much": 10**40}],
        ):
            with self.subTest(do=do):
                self.life.mind.answers = [
                    json.dumps({"feeling": 5, "thought": ["x"], "do": do}).replace("Infinity", "1e999")
                ] * 2
                self.life.look("ida")
                self.assertIn(
                    self.one("SELECT state FROM look ORDER BY t DESC, n DESC LIMIT 1")["state"], ("done", "failed")
                )
        picture.picture(self.life)
        self.audit()

    def test_at_most_three_steps_and_the_door_closes_last(self):
        do = [
            {"op": "go", "place": "canal"},
            {"op": "say", "say": "bye"},
            {"op": "rest", "minutes": 5},
            {"op": "say", "say": "again"},
        ]
        self.assertEqual([one["op"] for one in life.in_order(do)], ["say", "go"])

    def test_only_three_steps_are_done_and_the_long_one_comes_last(self):
        self.begin()
        self.quiet()
        notes = [{"op": "remember", "about": "Bruno", "note": f"owes me {n} soups"} for n in range(2, 6)]
        self.does("ida", {"op": "rest", "minutes": 10}, *notes)
        self.assertEqual([row["op"] for row in self.rows("SELECT op FROM step ORDER BY n")], ["remember"] * 2 + ["rest"])

    def test_a_text_that_comes_while_they_think_about_the_one_before_wakes_them_again(self):
        self.begin()
        self.quiet()
        self.works("bruno", {"op": "text", "to": "Ida", "say": "Are you there?"})
        self.clock.turn(20)
        think = self.life.mind.think

        def slowly(who, *asked, **more):
            if who == "ida":  # her page is written, and this isn't on it
                self.clock.turn(60)
                self.works("bruno", {"op": "text", "to": "Ida", "say": "The oven is on fire!"})
            return think(who, *asked, **more)

        with patch.object(self.life.mind, "think", slowly):
            self.life.look("ida")
        due, _ = self.life.due_of("ida")
        self.assertIsNotNone(due)
        self.assertLess(due - self.life.t(), 60_000)
        self.assertIn("on fire", self.page("ida")[1])
        self.clock.turn(60)
        self.life.look("ida")
        self.assertEqual(self.rows("SELECT * FROM wake WHERE who='ida'"), [])  # and that was all

    def test_a_reason_from_the_very_moment_they_looked_up_has_done_its_work_too(self):
        self.begin()
        self.quiet()
        think = self.life.mind.think

        def wake():
            with self.life.store.write() as db:
                self.life.moment(db).wake("ida", "note", 0, "a")

        def slowly(*asked, **more):
            self.clock.turn(20)
            wake()
            return think(*asked, **more)

        wake()
        with patch.object(self.life.mind, "think", slowly):
            self.life.look("ida")
        self.assertEqual([row["due"] for row in self.rows("SELECT due FROM wake WHERE who='ida'")], [self.life.t()])

    def test_an_answer_that_comes_after_a_pause_waits_until_it_goes_on(self):
        self.begin()

        class Slow(Script):
            def think(mine, *all, **more):
                self.life.pause()
                return super().think(*all, **more)

        self.life.mind = Slow([{"op": "rest", "minutes": 30}])
        self.life.look("ida")
        self.assertEqual(
            (self.one("SELECT state FROM look")["state"], self.person("ida")["activity"]), ("answered", "up")
        )
        self.assertEqual(self.life.tick(), [])
        self.clock.turn(20)
        self.life.go_on()
        self.assertEqual(self.life.tick()[0], "ida")
        self.life.look("ida")
        self.assertEqual(
            (self.one("SELECT state FROM look")["state"], self.person("ida")["activity"]), ("done", "rest")
        )
        self.assertEqual(len(self.life.mind.asked), 1)


class Rhythm(Room):
    def test_the_first_looks_come_within_seconds_and_begin_with_whoever_has_a_text(self):
        self.begin()
        self.assertEqual(self.life.tick(), [])
        self.clock.turn(2)
        self.assertEqual(self.life.tick(), ["bruno"])

    def test_the_first_three_minutes_are_full_of_life(self):
        self.begin(mind=pretend.Dice(5, seconds=8))
        pretend.live(self.life, self.clock, 180, step=1)
        self.assertGreater(self.one("SELECT count(*) AS n FROM look WHERE state='done'")["n"], 9)
        self.assertGreater(self.one("SELECT count(*) AS n FROM event WHERE said IS NOT NULL")["n"], 5)

    def share(self, pace, seconds, limit=None, hours=2.5):
        self.begin(
            mind=pretend.Dice(3, seconds=seconds),
            limits={"pace": pace, "thoughts_a_day": limit},
            name=f"{pace}{seconds}{limit}.db",
        )
        pretend.live(self.life, self.clock, HOUR)
        since = self.life.t()
        pretend.live(self.life, self.clock, hours * HOUR)
        return self.one("SELECT coalesce(sum(seconds),0) AS s FROM look WHERE t>?", since)["s"] / (hours * HOUR)

    def test_a_local_ai_is_busy_half_of_the_time_at_most_when_it_is_calm(self):
        for seconds in (5, 20, 60):
            with self.subTest(seconds=seconds):
                self.assertLessEqual(self.share("calm", seconds), 0.52)
        self.assertGreater(self.share("lively", 60), 0.5)
        self.assertLessEqual(self.share("lively", 61), 0.92)

    def test_the_daily_limit_lasts_until_the_evening(self):
        self.begin(mind=pretend.Dice(7, seconds=3), limits={"thoughts_a_day": 150, "pace": "lively"})
        pretend.live(self.life, self.clock, 48 * HOUR, step=30)
        for day in (1, 2):
            used = self.one("SELECT sum(tries) AS n FROM look WHERE day=?", day)["n"]
            self.assertLessEqual(used, 155)
            self.assertGreater(used, 60)
        hours = {int(row["clock"][:2]) for row in self.rows("SELECT clock FROM look WHERE day=2")}
        self.assertTrue({10, 13, 16, 19, 22, 23} <= hours, sorted(hours))

    def test_nobody_talks_all_day_long(self):
        """Two who always answer each other have a talk, and then they put the phone away."""

        class Chatty(Script):
            n = 0

            def think(mine, who, look, system, user, shape, urgent=False):
                mine.n += 1
                other = {"ida": "Bruno", "bruno": "Ida", "lena": "Ida"}[who]
                mine.answers = [[{"op": "text", "to": other, "say": f"and what about {mine.n} times {mine.n * 7}?"}]]
                return super().think(who, look, system, user, shape, urgent)

        self.begin(mind=Chatty(seconds=2), limits={"thoughts_a_day": None})
        pretend.live(self.life, self.clock, 2 * HOUR, step=2)
        self.assertLess(self.one("SELECT count(*) AS n FROM message")["n"], 120)
        self.assertEqual({row["reason"] for row in self.rows("SELECT * FROM wake") if row["reason"] == "text"}, set())

    def test_a_restart_does_not_bring_the_dead_hours_back(self):
        for clock, hour in (("story", "19:30"), ("now", "12:00")):
            with self.subTest(clock=clock):
                self.begin(clock=clock, mind=pretend.Dice(2), name=clock + ".db")
                self.assertEqual(self.life.when().clock, hour)
                pretend.live(self.life, self.clock, HOUR)
                self.life.stop()
                before, looks = self.life.t(), self.one("SELECT count(*) AS n FROM look")["n"]
                self.clock.turn(5 * 24 * HOUR)
                self.again()
                self.life.tick()
                self.assertEqual(self.life.t() - before < 60_000, clock == "story")
                self.assertLessEqual(
                    self.one("SELECT count(*) AS n FROM entry WHERE what='rent'")["n"], 3
                )  # one night each, not five
                self.assertEqual(self.one("SELECT max(unpaid) AS n FROM person")["n"], 0)
                self.clock.turn(120)
                pretend.live(self.life, self.clock, 300)
                self.assertGreater(self.one("SELECT count(*) AS n FROM look")["n"], looks)
                self.assertIn(
                    "The world stood still for 120 hours",
                    " ".join(row["words"] for row in self.rows("SELECT words FROM event")),
                )
                self.audit()

    def test_a_closed_laptop_is_noticed_while_the_program_runs(self):
        self.begin(clock="now", mind=pretend.Dice(2))
        pretend.live(self.life, self.clock, HOUR)
        self.clock.turn(20 * HOUR)
        self.life.tick()
        self.assertEqual(self.life.when().clock[:2], "09")
        self.assertEqual({row["activity"] for row in self.rows("SELECT * FROM person")}, {"up"})
        self.assertGreater(min(row["energy"] for row in self.rows("SELECT * FROM person")), 60)

    def test_a_real_clock_that_was_turned_back(self):
        self.begin(clock="now", mind=pretend.Dice(2))
        pretend.live(self.life, self.clock, 2 * HOUR)
        for hours in (-5, -300):
            self.clock.turn(hours * HOUR)
            looks = self.one("SELECT count(*) AS n FROM look")["n"]
            pretend.live(self.life, self.clock, HOUR)
            self.assertGreater(self.one("SELECT count(*) AS n FROM look")["n"], looks + 5)
        said = self.one("SELECT words FROM event WHERE kind='world' ORDER BY id DESC")["words"]
        self.assertIn("The clock of this computer went back by 300 hours.", said)
        self.audit()

    def test_nobody_loses_the_sleep_they_had_when_the_clock_goes_back(self):
        self.begin(clock="now", mind=pretend.Dice(2))
        pretend.live(self.life, self.clock, 15 * HOUR)
        before = picture.picture(self.life)["people"]
        self.assertEqual({one["state"] for one in before}, {"asleep"})
        self.clock.turn(-5 * HOUR)
        self.life.tick()
        self.assertEqual(
            {one["name"]: (one["state"], one["energy"]) for one in picture.picture(self.life)["people"]},
            {one["name"]: ("asleep", one["energy"]) for one in before},
        )

    def test_a_clock_that_was_days_ahead_when_the_story_began(self):
        """The days until then are whole days, with all their thoughts."""
        self.begin(clock="now", mind=pretend.Dice(2), limits={"thoughts_a_day": 200, "pace": "lively"})
        self.turn(60)
        self.clock.turn(-55 * HOUR)
        pretend.live(self.life, self.clock, 40 * HOUR)
        self.assertGreater(self.one("SELECT count(*) AS n FROM look WHERE day=-1")["n"], 80)

    def test_whoever_slept_when_the_clock_went_back_for_days_wakes_up(self):
        self.begin(clock="now", mind=pretend.Dice(2), at=MONDAY_NOON + 72 * HOUR * 1000)
        pretend.live(self.life, self.clock, 15 * HOUR)
        self.assertEqual({row["activity"] for row in self.rows("SELECT * FROM person")}, {"sleep"})
        self.clock.turn(-40 * HOUR)
        looks = self.one("SELECT count(*) AS n FROM look")["n"]
        pretend.live(self.life, self.clock, 24 * HOUR)
        self.assertGreater(self.one("SELECT count(*) AS n FROM look")["n"], looks + 20)
        self.audit()

    def test_the_rent_of_a_missed_night_is_not_the_rent_of_the_next(self):
        self.begin(clock="now", mind=pretend.Dice(2))
        self.quiet()
        self.clock.turn(37 * HOUR)  # closed on Monday at noon, opened on Wednesday at one in the morning
        self.life.tick()
        self.turn(12 * HOUR)
        paid = self.rows(
            "SELECT key,l.coins FROM entry JOIN line l ON l.entry=id WHERE account='purse:ida' AND what='rent'"
        )
        said = self.rows("SELECT words FROM event WHERE kind='rent' AND who='ida'")
        self.assertEqual([row["key"][-10:] for row in paid], ["2026-05-05", "2026-05-06"])
        self.assertEqual(len(said), 2)

    def test_a_daily_event_that_went_wrong_is_tried_again(self):
        tried = []

        def kettle(m, late):
            tried.append(m.now.clock)
            m.db.execute("INSERT INTO fact VALUES('ida',?,'The kettle was filled.')", (100 + len(tried),))
            if len(tried) < 3:
                raise OSError("no water")

        def broken(world):
            raise ValueError("what time is it?")

        self.begin()
        self.quiet()
        events = steps.Daily("broken", broken, kettle), steps.Daily("kettle", lambda world: 20 * 60 + 30, kettle)
        with patch.dict(steps.DAILY, {event.name: event for event in events}), redirect_stdout(io.StringIO()):
            self.turn(3 * HOUR)
        self.assertEqual(tried, ["20:30", "20:40", "20:50"])
        self.assertEqual(self.rows("SELECT n FROM fact WHERE n>100"), [{"n": 103}])  # nothing is left of the others

    def test_what_nobody_can_see_any_more_goes_after_two_weeks(self):
        self.begin()
        old = self.life.t() - 15 * 24 * HOUR * 1000
        with self.life.store.write() as db:
            for n in range(1, 2001):
                db.execute(
                    "INSERT INTO look(id,who,n,at,t,clock,day,why,state,seen) VALUES(?,'ida',?,1,?,'',1,'','done','')",
                    (f"ida-{n:06d}", n, old),
                )
                op = "write_note" if n == 7 else "say"
                db.execute("INSERT INTO step VALUES(?,0,?,'{}','ok','','',1,?,'')", (f"ida-{n:06d}", op, old))
                db.execute("INSERT INTO news(who,at,t,kind,words) VALUES('ida',1,?,'heard','')", (old,))
                db.execute("INSERT INTO event(at,t,clock,kind,words) VALUES(1,?,'','say','')", (old,))
        last = {table: self.one(f"SELECT max(id) AS id FROM {table}")["id"] for table in ("news", "event")}
        money = self.rows("SELECT * FROM line")
        self.turn(10 * HOUR)
        looks = [row["n"] for row in self.rows("SELECT n FROM look WHERE who='ida' AND t=? ORDER BY n", old)]
        self.assertEqual(looks, [7, *range(1801, 2001)])  # the page shows 200, and offers to read the note again
        self.assertEqual(self.one("SELECT count(*) AS n FROM step WHERE t=?", old)["n"], 201)
        for table in ("news", "event"):
            self.assertLess(self.one(f"SELECT count(*) AS n FROM {table} WHERE t=?", old)["n"], 1001)
            self.assertGreaterEqual(self.one(f"SELECT max(id) AS id FROM {table}")["id"], last[table])
        self.assertEqual(self.rows("SELECT * FROM line")[: len(money)], money)
        self.audit()

    def test_nothing_reads_through_all_there_ever_was(self):
        """The clock asks every second, and after a year there are 200,000 looks and 100,000 texts."""
        self.begin(mind=pretend.Dice(2))
        pretend.live(self.life, self.clock, HOUR)
        asked, slow = [], []
        with self.life.store.read() as db:
            db.set_trace_callback(asked.append)
            self.life.tick()
            self.page("ida")
            db.set_trace_callback(None)
            for sql in {one for one in asked if one.startswith("SELECT") and "LIMIT" not in one}:
                plan = " ".join(row["detail"] for row in db.execute(f"EXPLAIN QUERY PLAN {sql}"))
                slow += [sql] if re.search(r"SCAN (look|step|news|event|message|x|s|l)\b", plan) else []
        self.assertGreater(len(asked), 40)
        self.assertEqual(slow, [])

    def test_a_full_disk_stops_nothing_for_good(self):
        self.begin(mind=pretend.Dice(2))
        pretend.live(self.life, self.clock, 600)
        with self.life.store.read() as db:
            pages = db.execute("PRAGMA page_count").fetchone()[0]
        self.life.store._writer.execute(f"PRAGMA max_page_count={pages + 1}")
        with patch.object(life, "log") as said, patch("shutil.disk_usage", return_value=SimpleNamespace(free=9000)):
            while not self.life.store.full:
                pretend.live(self.life, self.clock, 20)
            before = self.life.t()
            pretend.live(self.life, self.clock, 9 * HOUR)
        self.assertLess(said.call_count, 15)
        self.assertLess(self.life.t() - before, 60 * 1000)  # nobody gets tired or pays rent meanwhile
        self.life.store._writer.execute("PRAGMA max_page_count=1000000")
        looks = self.one("SELECT count(*) AS n FROM look WHERE state='done'")["n"]
        pretend.live(self.life, self.clock, HOUR)
        self.assertGreater(self.one("SELECT count(*) AS n FROM look WHERE state='done'")["n"], looks + 5)
        self.audit()

    def test_a_paused_story_stands_still(self):
        self.begin()
        self.quiet()
        self.life.pause()
        before = picture.picture(self.life)
        self.clock.turn(9 * HOUR)
        self.assertEqual(self.life.tick(), [])
        after = picture.picture(self.life)
        self.assertEqual(
            (after["paused"], after["clock"], [one["energy"] for one in after["people"]]),
            ("you", before["clock"], [one["energy"] for one in before["people"]]),
        )
        self.life.stop()
        self.again()
        self.assertEqual(self.life.why_still(), "you")
        self.life.go_on()
        self.assertEqual((self.life.why_still(), self.life.when().clock), (None, before["clock"]))


class Troubles(Room):
    def test_the_world_stands_still_while_the_ai_is_away(self):
        self.begin(mind=Script(Trouble("gone", "Ollama is closed."), Trouble("gone", "Ollama is closed."), seconds=2))
        self.life.look("bruno")
        now = picture.picture(self.life)
        self.assertEqual((now["paused"], now["ai"]["state"], now["ai"]["trouble"]), ("ai", "gone", "Ollama is closed."))
        self.assertEqual(self.life.tick(), [])
        self.clock.turn(21)
        probe = self.life.tick()
        self.assertEqual(len(probe), 1)  # one tries for all
        self.assertEqual(self.life.tick(), [])
        self.life.look(probe[0])
        self.clock.turn(21)
        self.assertEqual(self.life.tick(), [])  # and waits longer the second time
        self.clock.turn(21)
        self.life.look(self.life.tick()[0])
        self.assertIsNone(self.life.why_still())
        self.assertEqual(self.one("SELECT count(*) AS n FROM look WHERE state='done'")["n"], 1)
        self.assertEqual(self.life.when().clock, "19:30")

    def test_an_ai_that_is_known_to_be_away_holds_the_world_before_anybody_tries(self):
        life = self.begin(mind=Script(seconds=2))
        life.mind.away = lambda: Trouble("sign_in", "Nobody is signed in.")
        self.quiet()
        awake = {row["id"]: row["activity"] for row in self.rows("SELECT id,activity FROM person")}
        self.change("UPDATE person SET activity='sleep', until=?", life.when().t + 8 * HOUR * 1000)
        self.assertEqual((life.tick(), life.why_still()), ([], None))  # the night goes by without an AI
        for who, activity in awake.items():
            self.change("UPDATE person SET activity=?, until=NULL WHERE id=?", activity, who)
        self.assertEqual((life.tick(), life.why_still()), ([], "ai"))
        self.clock.turn(21)
        self.assertEqual(len(life.tick()), 1)  # and whoever tries for all notices when it is back
        life.look(life.probe)
        self.assertIsNone(life.why_still())

    def test_a_laptop_that_slept_in_the_middle_of_a_thought(self):
        """The answer comes in the first second, before the clock's lane has looked at the time. That's not 60 hours
        later for a story, and nobody is on the way for 60 hours."""
        self.begin()
        self.quiet()
        before = self.life.t()
        self.clock.turn(60 * HOUR)
        self.does("ida", {"op": "go", "place": "the kiosk"})
        self.does("bruno", {"op": "rest", "minutes": 20})
        self.turn(600)
        for who in ("ida", "bruno", "lena"):
            self.life.look(who)
        self.assertLess(self.life.t() - before, 11 * 60 * 1000)
        for who in ("ida", "bruno"):
            row = self.person(who)
            longest = max(row["until"] or 0, row["next_look"] or 0, row["looked"]) - self.life.t()
            self.assertLess(longest, 3 * HOUR * 1000)

    def test_a_laptop_that_slept_while_the_ai_was_away(self):
        """The one who tries hears an answer in the first second, or that it's still away."""
        for name, first in (("back", []), ("away", [Trouble("gone", "Away.")])):
            self.begin(name=name)
            before = self.life.t()
            self.life.mind.answers = [Trouble("gone", "Away.")]
            self.life.look("ida")
            self.life.tick()
            self.clock.turn(60 * HOUR)
            self.life.mind.answers = first
            for _ in range(3):
                self.life.look("ida")
                self.life.tick()
                self.clock.turn(1)
            self.assertEqual(round((self.life.t() - before) / HOUR / 1000), 0, name)

    def test_the_limit_holds_until_it_ends(self):
        self.begin()
        self.life.mind.answers = [Trouble("limit", "That's all for today.", self.clock() + 3 * HOUR * 1000)]
        self.life.look("ida")
        self.assertEqual(picture.picture(self.life)["paused"], "limit")
        self.turn(2 * HOUR)
        self.assertEqual(self.life.tick(), [])
        self.life.try_again()  # the limit was raised
        self.assertEqual(len(self.life.tick()), 1)

    def test_three_slow_answers_in_a_row_count_as_gone(self):
        self.begin(mind=Script(*[Trouble("slow", "Too slow.")] * 3))
        for n, who in enumerate(("ida", "bruno", "lena")):
            self.assertIsNone(self.life.why_still())
            self.life.look(who)
        self.assertEqual(self.life.why_still(), "ai")

    def test_a_busy_ai_that_stays_busy_counts_as_gone_too(self):
        """Or the hours would go by, and with them the energy and the rent, while nobody can think."""
        self.begin(mind=Script(*[Trouble("busy", "Too many.")] * 3))
        for who in ("ida", "bruno", "lena"):
            self.assertIsNone(self.life.why_still())
            self.life.look(who)
        self.assertEqual(self.life.why_still(), "ai")
        self.assertEqual(self.one("SELECT count(*) AS n FROM wake")["n"], 3)

    def test_whoever_tries_for_all_and_hears_something_else_does_not_try_every_second(self):
        for kind in ("busy", "slow", "fault"):
            with self.subTest(kind=kind):
                self.begin(mind=Script(Trouble("gone", "Away."), *[Trouble(kind, "Not now.")] * 99), name=kind + ".db")
                self.life.look("ida")
                for _ in range(300):
                    self.clock.turn(1)
                    for who in self.life.tick():
                        self.life.look(who)
                self.assertLess(99 - len(self.life.mind.answers), 6)
                self.assertEqual(self.life.held["words"], "Not now.")

    def test_an_ai_that_only_writes_rubbish_is_talked_about(self):
        """Or the page would say that all is fine, while nobody does anything and every thought costs money."""
        self.begin(mind=Script(*["I'm sorry, but"] * 99))
        for who in ("ida", "bruno", "lena"):
            self.assertIsNone(self.life.why_still())
            self.life.look(who)
        now = picture.picture(self.life)
        self.assertEqual((now["paused"], now["ai"]["trouble"]), ("ai", life.RUBBISH))
        for _ in range(3600):
            self.clock.turn(1)
            for who in self.life.tick():
                self.life.look(who)
        self.assertLess(99 - len(self.life.mind.answers), 6 + 2 * 25)  # an hour
        self.life.mind.answers = [[{"op": "rest", "minutes": 5}]] * 9
        self.clock.turn(601)
        self.life.look(self.life.tick()[0])
        self.assertIsNone(self.life.why_still())

    def test_one_page_that_breaks_the_ai_stops_only_its_reader(self):
        self.begin(mind=pretend.Dice(2))
        think = self.life.mind.think

        def broken_for_ida(who, *more, **even):
            if who == "ida":
                raise Trouble("fault", "The model stumbled.")
            return think(who, *more, **even)

        self.life.mind.think = broken_for_ida
        pretend.live(self.life, self.clock, 3 * HOUR)
        done = self.rows("SELECT who,count(*) AS n FROM look WHERE state='done' GROUP BY who ORDER BY who")
        self.assertEqual([row["who"] for row in done], ["bruno", "lena"])
        self.assertGreater(min(row["n"] for row in done), 10)

    def test_a_page_that_cannot_be_written_is_not_tried_every_second(self):
        tried = []
        self.begin()
        self.quiet()
        with self.life.store.write() as db:
            self.life.moment(db).wake("ida", "note", 0, "n")
        with patch.dict(reads.PARTS), redirect_stdout(io.StringIO()):
            reads.part("broken", order=1, rank=1)(lambda m: tried.append(m.who) or 1 / 0)
            for _ in range(130):
                for who in self.life.tick():
                    self.life.look(who)
                self.clock.turn(1)
        self.assertIn(len(tried), (2, 3))
        self.assertEqual(self.one("SELECT count(*) AS n FROM wake WHERE who='ida'")["n"], 1)  # nothing is forgotten

    def test_a_look_that_cannot_begin_is_not_tried_every_second(self):
        tried = []
        self.begin()
        self.quiet()
        with self.life.store.write() as db:
            self.life.moment(db).wake("ida", "note", 0, "n")
        with patch.object(life.talk, "later", lambda m: tried.append(m.who) or 1 / 0), redirect_stdout(io.StringIO()):
            for _ in range(130):
                for who in self.life.tick():
                    self.life.look(who)
                self.clock.turn(1)
        self.assertIn(len(tried), (2, 3))
        self.assertEqual(self.rows("SELECT * FROM look"), [])
        self.assertEqual(self.one("SELECT count(*) AS n FROM wake WHERE who='ida'")["n"], 1)

    def test_a_page_that_cannot_be_written_while_the_ai_is_away_is_left_alone_for_longer_each_time(self):
        tried = []
        self.begin(mind=Script(Trouble("gone", "Away.")))
        self.quiet()
        with patch.dict(reads.PARTS), redirect_stdout(io.StringIO()):
            self.life.look("ida")
            reads.part("broken", order=1, rank=1)(lambda m: tried.append(m.who) or 1 / 0)
            for _ in range(600):
                for who in self.life.tick():
                    self.life.look(who)
                self.clock.turn(1)
        self.assertIn(len(tried), range(3, 9))

    def test_a_page_that_is_too_long_means_that_the_ai_is_there(self):
        self.begin(mind=Script(Trouble("gone", "Away."), Trouble("too_long", "Too long.")))
        self.life.look("ida")
        self.clock.turn(21)
        self.life.look(self.life.tick()[0])
        self.assertIsNone(self.life.why_still())

    def test_an_ai_that_is_away_for_a_day_leaves_nothing_behind(self):
        self.begin()
        self.life.mind.answers = [Trouble("gone", "Away.")] * 3000
        self.life.look("ida")
        for _ in range(24 * 60):
            self.clock.turn(60)
            for who in self.life.tick():
                self.life.look(who)
        self.assertEqual(self.rows("SELECT * FROM look"), [])

    def test_an_answer_from_before_the_trouble_stops_nobody_from_trying(self):
        """Ida's answer was there when the AI went away, and she is the only one awake."""
        self.begin(mind=Script([{"op": "rest", "minutes": 5}], [{"op": "rest", "minutes": 5}]))
        self.quiet()
        self.change("UPDATE person SET activity='sleep', until=? WHERE id<>'ida'", self.life.t() + 9 * HOUR * 1000)
        keep = self.life._keep

        def kept(look, answer):
            self.life._hold("ai", "gone", "Away.", None)
            return keep(look, answer)

        with patch.object(self.life, "_keep", kept):
            self.life.look("ida")
        self.assertEqual(self.one("SELECT state FROM look")["state"], "answered")
        pretend.live(self.life, self.clock, 600)
        self.assertIsNone(self.life.why_still())
        self.assertEqual({row["state"] for row in self.rows("SELECT * FROM look")}, {"done"})

    def test_a_room_that_does_not_open_keeps_no_other_shut(self):
        self.begin()
        opened = []

        def open_room(who):
            if who == "ida":
                raise pretend.RoomTrouble("That room is broken.")
            opened.append(who)
            self.life.stopping = True

        self.life.rooms = SimpleNamespace(open_room=open_room)
        with patch.object(life.threading, "Event", lambda: SimpleNamespace(wait=lambda seconds: None)):
            self.life._open_rooms()
        self.assertEqual(opened, ["lena"])

    def test_a_time_that_is_over_already_is_no_time(self):
        for clock in ("now", "story"):
            with self.subTest(clock):
                self.begin(clock=clock, name=clock + ".db")
                self.quiet()
                self.change("UPDATE person SET next_look=? WHERE id='ida'", self.life.t())
                tries = []

                def think(*asked, **more):
                    tries.append(1)
                    raise Trouble("gone", "Away.", self.clock() - 1000)

                with patch.object(self.life.mind, "think", think):
                    pretend.live(self.life, self.clock, HOUR)
                self.assertIn(len(tries), range(15, 30))  # and not every five seconds

    def test_a_time_that_is_no_whole_number_is_no_fault_of_ours(self):
        for clock in ("now", "story", "always"):
            with self.subTest(clock):
                self.begin(clock=clock, name=clock + ".db", mind=Script(Trouble("busy", "Too much.", 0)))
                self.life.mind.answers[0].again_at = self.clock() + 45_000.5  # as speak.ms() gives it
                self.life.look("ida")
                self.assertEqual(self.one("SELECT failed FROM look")["failed"], "busy")
                self.assertEqual(self.person("ida")["not_before"] - self.life.t(), 45_000)

    def test_a_busy_ai_is_left_alone_as_long_as_it_asks_for(self):
        self.begin()
        self.life.mind.answers = [Trouble("busy", "Too many.", self.clock() + 90 * 1000)]
        self.life.look("bruno")
        self.assertEqual(self.person("bruno")["not_before"] - self.life.t(), 90 * 1000)

    def test_a_busy_ai_loses_nothing(self):
        self.begin(mind=Script(Trouble("busy", "Too many.")))
        self.life.look("bruno")
        self.assertIsNone(self.life.why_still())
        self.assertTrue(self.rows("SELECT * FROM wake WHERE who='bruno'"))
        self.assertIn("New, ", self.page("bruno")[1])

    def test_a_fault_in_the_mind_or_in_a_step_is_ours_and_life_goes_on(self):
        self.begin(mind=Script(ValueError("oops")))
        with patch.object(life, "log") as said:
            self.life.look("ida")
        self.assertIn("The AI of ida had a fault: ValueError in ", said.call_args[0][0])
        self.assertEqual(self.one("SELECT failed FROM look")["failed"], "fault")
        old = steps.STEPS["rest"]
        steps.STEPS["rest"] = steps.Step("rest", {}, old.offer, lambda m: 1 / 0)
        self.addCleanup(steps.STEPS.__setitem__, "rest", old)
        self.clock.turn(120)
        with patch.object(life, "log") as said:
            for _ in range(3):
                self.assertEqual(self.refused("ida", {"op": "rest"}), life.OURS)
        self.assertEqual(
            [call[0][0].partition(" in ")[0] for call in said.call_args_list],
            ["The step rest of ida went wrong: ZeroDivisionError"],
        )


class Threads(Room):
    def test_a_long_thought_keeps_nobody_waiting(self):
        """While Ida thinks, the others live, the clock runs, and the watcher is heard at once."""
        self.begin(at=int(time.time() * 1000))
        gate, clock = threading.Event(), self.clock
        self.addCleanup(gate.set)

        class Mind(pretend.Dice):
            def think(mine, who, *all, **more):
                if who == "ida":
                    gate.wait(20)
                return super().think(who, *all, **more)

        start = time.time()  # ten times as fast as on the wall
        self.life.mind = Mind(1, 0.01)
        self.life.real = lambda: int((start + (time.time() - start) * 10) * 1000) + clock.at - MONDAY_NOON
        clock.at = MONDAY_NOON
        self.life.start()
        self.addCleanup(self.life.stop)
        self.until(
            lambda: "ida" in self.life.looking and self.rows("SELECT * FROM look WHERE who<>'ida' AND state='done'"), 25
        )
        began = time.time()
        from worlds import asks

        asks.do(SimpleNamespace(life=self.life), {"do": "gift", "to": "ida", "much": 5})
        self.assertEqual({one["id"]: one["state"] for one in picture.picture(self.life)["people"]}["ida"], "thinking")
        self.assertLess(time.time() - began, 1)
        self.assertEqual(self.purse("ida"), 95)
        began = time.time()
        self.life.stop()  # doesn't wait for her thought either
        self.assertLess(time.time() - began, 5)
        looks = self.rows("SELECT * FROM look WHERE who='ida'")
        gate.set()
        time.sleep(0.3)
        self.assertEqual(self.rows("SELECT * FROM look WHERE who='ida'"), looks)  # and what comes later changes nothing
        self.audit()

    def until(self, true, seconds):
        end = time.time() + seconds
        while not true():
            self.assertLess(time.time(), end, "it took too long")
            time.sleep(0.05)

    def test_many_at_once_and_the_money_adds_up(self):
        self.begin(at=int(time.time() * 1000), limits={"thoughts_a_day": None, "pace": "lively"})
        began = time.time()
        self.life.mind, self.life.real = pretend.Dice(1, 0.001), lambda: int(
            (began + (time.time() - began) * 100) * 1000
        )  # a hundred times faster
        self.life.start()
        self.addCleanup(self.life.stop)
        from worlds import asks

        for n in range(60):
            asks.do(SimpleNamespace(life=self.life), {"do": "gift", "to": ("ida", "bruno", "lena")[n % 3], "much": 3})
            picture.picture(self.life)
            time.sleep(0.05)
        self.life.stop()
        self.assertGreater(self.one("SELECT count(*) AS n FROM look WHERE state='done'")["n"], 20)
        self.assertEqual(
            self.rows("SELECT * FROM look WHERE state='asking' AND id NOT IN (SELECT max(id) FROM look GROUP BY who)"),
            [],
        )
        self.audit()


if __name__ == "__main__":
    unittest.main()
