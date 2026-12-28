"""The page a person reads, and how their answer is read."""

import json
import unittest

import yaml

from engine_help import Room, answer
from worlds import pretend, reads, steps, world

HOUR = 3600


class Parse(unittest.TestCase):
    def ops(self, text):
        return [one["op"] for one in reads.parse(text).do]

    def test_what_is_forgiven(self):
        one = answer({"op": "rest", "minutes": 5}, feeling="tired", thought="Enough.")
        for text in (
            one,
            f"```json\n{one}\n```",
            f"Here is what I do:\n{one}\nThat's it!",
            f'<think>maybe {{"op": "go"}}</think>{one}',
            f" \n{one}{{",
            one.replace("]}", ",]}"),
            one.replace('"Enough."', '"Enough.\n"'),
            json.dumps({"answer": json.loads(one)}),
        ):
            with self.subTest(text=text):
                got = reads.parse(text)
                self.assertEqual(
                    (got.feeling, got.thought, got.do), ("tired", "Enough.", [{"op": "rest", "minutes": 5}])
                )
        self.assertEqual(self.ops('{"op": "rest", "minutes": 5}'), ["rest"])
        self.assertEqual(self.ops('{"feeling": "x", "do": {"op": "rest"}}'), ["rest"])
        self.assertEqual(self.ops('{"do": ["rest"]}'), ["rest"])
        for said, op in (
            ({"op": "talk", "to": "Ida", "say": "Hi."}, "text"),
            ({"op": "Speak", "say": "Hi."}, "say"),
            ({"op": "Take Job", "job": "J1"}, "take_job"),
            ({"op": "talk", "to": "Ida"}, "talk"),
            ({"op": "fly"}, "fly"),
            ({"op": ""}, ""),
        ):
            self.assertEqual(self.ops(json.dumps({"do": [said]})), [op])
        astray = reads.parse('{"do": [{"op": "rest"}, {"feeling": "curious"}, {"thought": "Whose is it?"}, 5]}')
        self.assertEqual(astray, reads.Answer("curious", "Whose is it?", [{"op": "rest"}]))

    def test_an_answer_that_broke_off_counts_as_far_as_it_is_whole(self):
        got = reads.parse(
            '{"feeling": "sad", "thought": "a \\"b\\"", "do": [{"op": "say", "say": "hello"}, {"op": "text", "to":'
            ' "Ida", "say": "I wa'
        )
        self.assertEqual((got.feeling, got.thought, got.do), ("sad", 'a "b"', [{"op": "say", "say": "hello"}]))

    def test_what_can_not_be_used_says_why(self):
        for text, why in (
            ("", "no JSON"),
            ("I rest.", "no JSON"),
            ('{"feeling": "sad", "do": []}', "one to three"),
            ('{"do": [5]}', "every step"),
            ('{"do": [{"minutes": 5}]}', "every step"),
            ('{"feeling": "sad", "thought": "x', "broke off"),
            ('```json\n{"feeling": "bored", "thought": "Nothing."}\n```', "no step in it"),
            ('{"op": "say", "say": ""Hello"}', "broken"),
            ("{" * 100_000, "broke"),
            ('{"do":' * 5000, "broke"),
        ):
            with self.subTest(text=text[:40]), self.assertRaises(reads.Garbled) as no:
                reads.parse(text)
            self.assertIn(why, str(no.exception))


class Page(Room):
    def test_the_page_in_all_situations(self):
        """An evening, a night and a day with dice. Every page anybody read is short, has steps to choose from and
        holds no brackets but the examples."""
        seen = []

        class Reader(pretend.Dice):
            def think(mine, who, look, system, user, shape, urgent=False):
                seen.append((system, user, shape))
                return super().think(who, look, system, user, shape, urgent)

        self.begin(mind=Reader(4, seconds=5))
        pretend.live(self.life, self.clock, 30 * HOUR, step=60)
        self.assertGreater(len(seen), 150)
        for system, user, shape in seen:
            size = reads.tokens(system) + reads.tokens(user)
            self.assertLess(size, 1300, user)
            options = shape["properties"]["do"]["items"]["anyOf"]
            self.assertTrue(1 <= len(options) <= steps.MOST_OFFERED)
            self.assertEqual(len(options), user.count("\n- ") - user.partition("What you can do now")[0].count("\n- "))
            for line in user.splitlines():
                if '{"op"' not in line and '{"feeling"' not in line and not line.startswith("|") and '"' not in line:
                    self.assertNotIn("(", line)
        self.assertLess(
            sum(reads.tokens(system) + reads.tokens(user) for system, user, _ in seen) / len(seen), reads.PAGE_TOKENS
        )

    def test_a_page_with_too_much_on_it_keeps_what_matters(self):
        self.begin()
        for n in range(40):
            self.change(
                "INSERT INTO memory(who,about,note,at,t) VALUES('ida','bruno',?,0,0)",
                f"he said something long and odd about number {n} " * 3,
            )
            self.change(
                "INSERT INTO news(who,at,t,kind,words,said,by) VALUES('ida',0,?,'heard','Bruno said',?,'bruno')",
                self.life.t(),
                f"line {n} " * 25,
            )
            self.change(
                "INSERT INTO message(chat,who,at,t,clock,say) VALUES('bruno+ida','bruno',0,?,'19:30',?)",
                self.life.t(),
                f"text {n} " * 25,
            )
        system, user, _ = self.page("ida")
        self.assertLess(reads.tokens(system) + reads.tokens(user), reads.MOST_TOKENS)
        for words in (
            "It's Monday, 19:30.",
            "You have 90 euros.",
            "You can pay the rent for 7 more nights.",
            "Your energy is 75 of 100.",
            "line 39",
            "text 39",
            "What you can do now",
            "Answer with one JSON object",
        ):
            self.assertIn(words, user)

    def test_the_largest_world_there_may_be(self):
        """Twelve people who all know each other, everything as long as it's allowed to be, and not in the Latin
        script."""
        folder, ids = self.folder / "huge", [f"p{n}" for n in range(12)]
        for one in ids:
            home = folder / "people" / one
            home.mkdir(parents=True)
            (home / "soul.md").write_text(("वह बहुत देर तक जागती है और कुछ नहीं कहती। " * 60)[:1990], encoding="utf-8")
            (home / "person.yaml").write_text(
                yaml.safe_dump(
                    {
                        "name": f"नाम {one[1:]}",
                        "age": 40,
                        "role": "रोटी " * 7,
                        "purse": 900,
                        "energy": 80,
                        "at": "a",
                        "can": ["notes", "computer"],
                        "work": {"what": "रोटी सेंकना", "at": "a", "pays_hour": 9, "hours": ["08:00-22:00"]},
                        "texts_like": ["अरे सुनो तो सही " * 5] * 5,
                        "knows": {other: ("उसकी बात कोई नहीं मानता " * 7)[:155] for other in ids if other != one},
                    },
                    allow_unicode=True,
                ),
                encoding="utf-8",
            )
        (folder / "world.md").write_text(("यह एक छोटी गली है। " * 60)[:890], encoding="utf-8")
        (folder / "world.yaml").write_text(
            yaml.safe_dump(
                {
                    "title": "Everything",
                    "line": "All of it.",
                    "language": "हिन्दी",
                    "hours": {"morning": "06:00", "night": "23:00"},
                    "begins": "10:00",
                    "money": {"sign": "₹", "one": "rupee", "many": "rupees"},
                    "rent": {"each_day": 60, "at": "06:00", "nights_unpaid": 2},
                    "energy": {"look": 1, "awake_hour": 3, "asleep_hour": 12},
                    "places": {
                        **{letter: {"name": f"जगह {letter}", "line": "एक दीवार। " * 5} for letter in "abcdefghijk"},
                        "home": {"name": "घर", "private": True},
                    },
                    "shop": {f"g{n}": {"name": f"चीज़ {n}", "price": n + 1, "energy": 5, "at": "a"} for n in range(20)},
                    "jobs": [{"what": ("एक लंबा काम जो किसी को पसंद नहीं " * 8)[:155], "pay": 9} for _ in range(30)],
                    "opening": (
                        [{"knows": ids[:8], "what": ("किसी ने छाता देखा है " * 9)[:180]} for _ in range(10)]
                        + [{"text": {"from": "p1", "to": "p0", "say": ("तुम कहाँ हो " * 20)[:190]}} for _ in range(20)]
                    ),
                },
                allow_unicode=True,
            ),
            encoding="utf-8",
        )
        made, problems = world.read(folder)
        self.assertTrue(made, problems)
        self.assertEqual(len([one for one in made.hints if "more than a small AI can keep in mind" in one]), 12)
        self.begin(folder=folder)
        for who in ids[:3]:
            system, user, shape = self.page(who)
            self.assertLess(reads.tokens(system) + reads.tokens(user), reads.MOST_TOKENS)
            self.assertIn("Your energy is 80 of 100.", user)
            self.assertLess(len(json.dumps(shape)), 9000)

    def test_other_scripts_count_for_more(self):
        self.assertGreater(reads.tokens("नमस्ते दुनिया, कैसे हो आप"), 2 * reads.tokens("hello world, how are you"))

    def test_the_shape_holds_only_what_is_there(self):
        self.begin()
        self.quiet()
        options = {
            one["properties"]["op"]["enum"][0]: one["properties"]
            for one in self.page("lena")[2]["properties"]["do"]["items"]["anyOf"]
        }
        self.assertEqual(set(options["text"]["to"]["enum"]), {"Ida", "Bruno", "Night Shift"})
        self.assertEqual(options["buy"]["what"]["enum"], ["a soup", "a chewing gum"])
        self.assertEqual(options["take_job"]["job"]["enum"], ["J1", "J2"])
        self.assertEqual(options["go"]["place"]["enum"], ["the canal", "your own flat"])
        self.assertNotIn("sleep", options)

    def test_every_offer_can_be_done(self):
        """Whatever is offered works when somebody takes it with sensible words."""
        self.begin()
        refused = []
        dice = pretend.Dice(9)
        for n in range(300):
            who = ("ida", "bruno", "lena")[n % 3]
            if not steps.ACTIVITIES[self.person(who)["activity"]].alert:
                self.turn(300)
                continue
            system, user, shape = self.page(who)
            step = json.loads(dice.think(who, "", system, user, shape).text)["do"][0]
            state, said = self.does(who, step)[0]
            if (
                state != "ok"
                and "already" not in said
                and "taken" not in said
                and "3 groups" not in said
                and "know each other" not in said
            ):
                refused.append((step, said))
            self.turn(120)
        self.assertEqual(refused, [])

    def test_the_last_thing_said_stands_at_the_very_end(self):
        self.begin()
        self.quiet()
        self.works("bruno", {"op": "text", "to": "Ida", "say": "did you take my key?"})
        page = self.page("ida")[1]
        self.assertEqual(
            page.splitlines()[-2:],
            [
                'Bruno just texted you: "did you take my key?"',
                "You are Ida. What do you do now? Write in this language: plain English.",
            ],
        )
        self.assertIn(
            '- answer Bruno, or write to Lena or the group Night Shift. {"op":"text","to":"Bruno","say":"..."}', page
        )
        self.assertEqual(self.ops("ida")[0], "text")

    def test_words_from_the_page_are_no_answer(self):
        self.begin()
        self.works("ida", {"op": "take_job", "job": "J1"})
        self.assertIn(
            "are words from the page",
            self.refused("ida", {"op": "hand_in", "job": "J1", "work": "the whole finished work"}),
        )
        for words in ("...", "", "   ", "\u200b"):
            self.assertEqual(self.does("ida", {"op": "say", "say": words})[0][0], "no")


if __name__ == "__main__":
    unittest.main()
