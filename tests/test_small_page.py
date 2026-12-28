"""The short page that small AIs get, one job at a time, and what counts as finished work."""

import json
import unittest

from engine_help import Room, pretend
from worlds import jobs, reads, steps, talk

HOUR, MINUTE = 3600, 60


class Small(Room):
    """Everybody here thinks with a small AI."""

    def setUp(self):
        super().setUp()
        self.begin()
        self.life.narrow = self.life.mind.narrow = True
        self.quiet()

    def op(self, who, op):
        options = self.page(who)[2]["properties"]["do"]["items"]["anyOf"]
        return next(one["properties"] for one in options if one["properties"]["op"]["enum"] == [op])

    def test_one_step_from_three_at_most(self):
        for who in ("ida", "bruno", "lena"):
            system, user, shape = self.page(who)
            self.assertLessEqual(len(self.ops(who)), 3)
            self.assertEqual(shape["properties"]["do"]["maxItems"], 1)
            self.assertIn("and one step.", user)
            self.assertLess(reads.tokens(system) + reads.tokens(user), 900)

    def test_whoever_asked_gets_the_answer_and_nobody_else(self):
        self.works("bruno", {"op": "text", "to": "Ida", "say": "did you take my key?"})
        self.change("UPDATE balance SET coins=30 WHERE account='purse:ida'")  # poor, and still she answers first
        self.assertEqual(self.ops("ida"), ["text"])
        self.assertEqual(self.op("ida", "text")["to"]["enum"], ["Bruno"])
        page = self.page("ida")[1]
        self.assertIn('- answer Bruno. {"op":"text","to":"Bruno","say":"..."}', page)
        self.assertNotIn("Jobs on the board", page)

    def test_two_who_ask_get_one_look_each(self):
        self.works("bruno", {"op": "text", "to": "Ida", "say": "did you take my key?"})
        self.works("lena", {"op": "text", "to": "Ida", "say": "is there soup today?"})
        self.clock.turn(MINUTE)
        first = self.page("ida")[1]
        self.assertIn("did you take my key?", first)
        self.assertNotIn("is there soup today?", first)
        self.works("ida", {"op": "text", "to": "Bruno", "say": "it hangs on the nail"})
        self.assertEqual([row["ref"] for row in self.rows("SELECT * FROM wake WHERE who='ida'")], ["ida+lena"])
        self.assertIn("is there soup today?", self.page("ida")[1].splitlines()[-2])
        self.works("ida", {"op": "text", "to": "Lena", "say": "leek, and it's hot"})
        self.assertEqual(self.rows("SELECT * FROM wake WHERE who='ida'"), [])

    def test_whoever_waits_longest_is_next_and_groups_wait_for_the_others(self):
        self.works("bruno", {"op": "text", "to": "Ida", "say": "did you take my key?"})
        self.clock.turn(MINUTE)
        self.works("lena", {"op": "text", "to": "Night Shift", "say": "Ida, who took the ladder?"})
        self.clock.turn(MINUTE)
        self.works("ida", {"op": "text", "to": "Bruno", "say": "it hangs on the nail"})
        self.works("bruno", {"op": "text", "to": "Ida", "say": "which nail do you mean?"})
        self.clock.turn(MINUTE)
        self.assertEqual(self.op("ida", "text")["to"]["enum"], ["Bruno"])
        self.works("ida", {"op": "text", "to": "Bruno", "say": "the one behind the soup"})
        self.assertEqual(self.op("ida", "text")["to"]["enum"], ["Night Shift"])

    def test_a_note_from_outside_gets_a_look_of_its_own(self):
        self.works("bruno", {"op": "text", "to": "Ida", "say": "did you take my key?"})
        self.clock.turn(MINUTE)
        with self.life.store.write() as db:
            m = self.life.moment(db)
            m.tell("ida", "note", "A note lay there for you, without a name", said="Look behind you.")
        page = self.page("ida")[1]
        self.assertIn('A note lay there for you, without a name: "Look behind you."', page.splitlines()[-2])
        self.assertIn("about the note perhaps", page)
        self.assertNotIn("did you take my key?", page)
        self.assertLessEqual(set(self.ops("ida")), {"say", "text"})
        self.works("ida", {"op": "text", "to": "Lena", "say": "somebody watches me"})
        self.assertIn("did you take my key?", self.page("ida")[1])

    def test_money_from_outside_can_be_passed_on(self):
        with self.life.store.write() as db:
            self.life.moment(db).tell("ida", "gift", "You found 50 coins in an envelope. It's yours.")
        self.assertEqual(self.ops("ida"), ["give", "text"])

    def test_somebody_breaks_the_silence_and_then_does_something_else(self):
        self.works("ida", {"op": "text", "to": "Bruno", "say": "is it raining there?"})
        self.quiet()
        self.change("UPDATE member SET read_message=99")
        self.assertNotIn(self.ops("lena"), (["text", "say"], ["say", "text"]))
        self.clock.turn(3 * MINUTE)
        self.assertEqual(set(self.ops("lena")), {"text", "say"})
        self.assertNotEqual(set(self.ops("ida")), {"text", "say"})  # she has just done so

    def test_nobody_leaves_a_group_by_accident(self):
        for n in range(40):
            self.clock.turn(MINUTE)
            for who in ("ida", "bruno", "lena"):
                self.assertNotIn("leave_group", self.ops(who))

    def test_they_eat_first_and_sleep_at_night(self):
        self.change("UPDATE person SET energy=30, energy_t=?", self.life.t())
        self.assertEqual(self.ops("ida")[0], "buy")  # the soup stands in front of her
        self.assertEqual(self.ops("bruno")[0], "go" if self.person("bruno")["place"] != "kiosk" else "buy")
        self.change("UPDATE person SET energy=80")
        self.life.ahead += 5 * HOUR * 1000  # half past midnight
        self.assertEqual(self.ops("lena")[0], "sleep")

    def test_a_job_in_hand_is_the_only_thing_on_the_page(self):
        self.works("lena", {"op": "take_job", "job": "J1"})
        self.assertEqual(self.ops("lena"), ["hand_in"])
        page = self.page("lena")[1]
        self.assertIn("You took J1", page)
        for other in ("Jobs on the board", "Your work:", "You can pay the rent"):
            self.assertNotIn(other, page)
        self.works("bruno", {"op": "text", "to": "Lena", "say": "where are you?"})
        self.assertEqual(self.ops("lena"), ["text", "hand_in"])

    def test_a_large_ai_may_look_something_up_as_well(self):
        self.life.narrow = self.life.mind.narrow = False
        self.assertIn("say", self.ops("lena"))
        self.works("lena", {"op": "take_job", "job": "J1"})
        self.assertEqual(self.ops("lena")[0], "hand_in")
        self.assertLessEqual(set(self.ops("lena")), {"hand_in", "run", "read_note"})
        self.assertIn("You have a job already", self.refused("lena", {"op": "take_job", "job": "J2"}))

    def test_a_week_goes_well_with_it(self):
        dice = pretend.Dice(3, seconds=6)
        dice.narrow = True
        self.life.mind = dice
        pretend.live(self.life, self.clock, 72 * HOUR, step=30)
        rows = self.rows("SELECT op,count(*) AS n FROM step WHERE state='ok' GROUP BY op")
        done = {row["op"]: row["n"] for row in rows}
        for op in ("say", "text", "work", "take_job", "hand_in", "buy", "sleep"):
            self.assertGreater(done.get(op, 0), 0, op)
        self.assertEqual(self.rows("SELECT * FROM look WHERE state='failed'"), [])
        self.audit()


class Moods(Room):
    def test_nobody_stays_in_one_mood_for_ever(self):
        self.begin()
        self.life.mind.answers = [{"feeling": "worried", "thought": "Hm.", "do": [{"op": "say", "say": "So."}]}]
        self.life.look("ida")
        self.assertNotIn("worried", self.page("ida")[2]["properties"]["feeling"]["enum"])
        self.assertIn("worried", self.page("bruno")[2]["properties"]["feeling"]["enum"])


class Leftovers(unittest.TestCase):
    def test_what_does_not_belong_into_a_thought(self):
        for said, meant in (
            ('"She means it", "do":[{"op":"send","to":"Meera"}]}}28,000 rupees for a sc', "She means it"),
            ("if they don't care about the board, ", "if they don't care about the board"),
            ('she said "do it" and left', 'she said "do it" and left'),
            ("a joke about the 'board', ", "a joke about the 'board'"),
            ("'the red one", "the red one"),
        ):
            answer = reads.parse(json.dumps({"feeling": "sly", "thought": said, "do": [{"op": "rest"}]}))
            self.assertEqual(answer.thought, meant)

    def test_a_sentence_does_not_stand_in_quotation_marks(self):
        for said, meant in (
            ("'Hey Tanvi, buy one!'", "Hey Tanvi, buy one!"),
            ("'The umbrella was left here.", "The umbrella was left here."),
            ("'tis Raju's", "'tis Raju's"),
            ('"a" and "b"', '"a" and "b"'),
            ("“so?”", "so?"),
            ("thanks,", "thanks"),
        ):
            self.assertEqual(steps.unquoted(said), meant)


class Nods(Room):
    def test_what_is_only_polite_wakes_nobody(self):
        self.begin()
        self.quiet()
        for n, words in enumerate(("ok.", "Thanks!", "haha good night", "OK OK")):
            self.assertTrue(talk.only_nods(words), words)
            self.works(("ida", "bruno")[n % 2], {"op": "text", "to": ("Bruno", "Ida")[n % 2], "say": words})
        self.assertEqual(self.rows("SELECT * FROM wake WHERE reason='text'"), [])
        for words in ("ok?", "good soup", "no", "thanks for nothing, Bruno", "नमस्ते"):
            self.assertFalse(talk.only_nods(words), words)

    def test_a_step_is_nothing_to_say(self):
        self.begin()
        self.quiet()
        for words in ('{"op":"text"', 'well, { "op": "go" }'):
            self.assertIn("your own words", self.refused("ida", {"op": "say", "say": words}))


class Work(Room):
    BOARD = "Write a new price board for the stall, four short and funny lines"
    BILL = "Sunrise Chambers takes 37 chai a day at 10 rupees, on 26 days. Work out the bill for the month"
    SIGN = "Write a sign for the shop on the corner: closed for a wedding, open again soon"

    def test_what_is_work_and_what_only_says_so(self):
        for title, good in (
            (self.BOARD, "Chai 10\nPav 20\nSmile 0\nAdvice: no"),
            (self.BOARD, "Chai ten rupees, tears for free, and whoever wants credit can bring back my old pots."),
            (self.BILL, "9620 rupees"),
            (self.BILL, "9620"),
            (self.SIGN, "Closed for a wedding, open again soon"),
            (self.SIGN, "closed wedding, open soon"),
            ("Count the ducks", "It was in the soup."),
        ):
            self.assertEqual(jobs.what_is_missing(jobs.without_title(good, title), title), "", good)
        for title, bad in (
            (self.BOARD, "Price board done"),
            (self.BOARD, "I made a new funny price board."),
            (self.BOARD, "Chai is cheap here"),
            (self.BOARD, self.BOARD),
            (self.BOARD, "Write a new price board"),
            (self.BOARD, "Write a board that explains the prices and asks people to smile"),
            (self.BILL, "The bill is ready"),
            (self.BILL, "..."),
            ("Pension office, form 12. Hand in three reasons why you are alive", "Form 12 submitted"),
        ):
            self.assertTrue(jobs.what_is_missing(jobs.without_title(bad, title), title), bad)

    def test_the_name_of_the_job_is_cut_off(self):
        self.assertEqual(jobs.without_title(f"{self.BILL.upper()}: 9620 rupees", self.BILL), "9620 rupees")
        self.assertEqual(jobs.without_title("Something else", self.BILL), "Something else")

    def test_after_three_tries_somebody_else_may_have_it(self):
        self.begin()
        self.quiet()
        self.works("lena", {"op": "take_job", "job": "J1"})
        for _ in range(2):
            self.assertIn("isn't", self.refused("lena", {"op": "hand_in", "job": "J1", "work": "ducks counted, done"})
                          .replace("That's not", "That isn't"))
        self.assertIn("on the board again", self.works("lena", {"op": "hand_in", "job": "J1", "work": "done"})[0])
        self.assertEqual(self.one("SELECT state,who FROM job WHERE id='J1'"), {"state": "open", "who": None})
        self.assertNotIn("J1, pays", self.page("lena")[1])
        self.assertIn("J1, pays", self.page("bruno")[1])
        self.assertIn("gave up", self.rows("SELECT words FROM event ORDER BY id DESC LIMIT 1")[0]["words"])


if __name__ == "__main__":
    unittest.main()
