"""Reading a world folder: every mistake is a sentence with file and field, and nothing in it can hurt."""

import os
from pathlib import Path
import random
import re
import shutil
import unittest

from engine_help import TINY, Room
from worlds import world

WORLDS = Path(__file__).parents[1] / "worlds"


class Folder(Room):
    def setUp(self):
        super().setUp()
        self.world = self.folder / "tiny"
        shutil.copytree(TINY, self.world)

    def change(self, file, old, new):
        path = self.world / file
        text = path.read_text()
        self.assertIn(old, text)
        path.write_text(text.replace(old, new, 1))

    def problems(self):
        made, problems = world.read(self.world)
        self.assertEqual(made is None, bool(problems))
        return problems

    def wrong(self, file, old, new, *words):
        """One mistake gives sentences that name the file and hold these words."""
        before = (self.world / file).read_text()
        self.change(file, old, new)
        problems = self.problems()
        (self.world / file).write_text(before)
        self.assertTrue(problems, (old, new))
        together = "\n".join(problems)
        for word in words:
            self.assertIn(word, together)

    def test_the_tiny_world(self):
        made, problems = world.read(self.world)
        self.assertEqual((problems, made.hints), ([], ()))
        self.assertEqual((made.id, made.morning, made.night, made.begins, made.home), ("tiny", 540, 30, 1170, "home"))
        self.assertEqual(
            (made.money.short(1200), made.money.words(1), made.money.words(1200)), ("€1,200", "1 euro", "1,200 euros")
        )
        self.assertEqual(made.people["ida"].work.hours, ((1020, 60),))
        self.assertTrue(made.all_know(["ida", "bruno", "lena"]))
        self.assertEqual(made.jobs[1].again, 1)

    def test_the_right_answer_of_a_job(self):
        for said, kept in (("Otto", ("Otto",)), ("[Otto, 9620]", ("Otto", "9620")), ("9620", ("9620",))):
            with self.subTest(said=said):
                self.change("world.yaml", "pay: 9", f"pay: 9, answer: {said}")
                made, problems = world.read(self.world)
                self.assertEqual((problems, made.hints, made.jobs[0].answer), ([], (), kept))
                self.change("world.yaml", f"pay: 9, answer: {said}", "pay: 9")

    def test_every_world_in_the_repository_can_be_started(self):
        for card in world.cards(WORLDS):
            self.assertEqual(card["problems"], [], card["id"])

    def test_mistakes_in_world_yaml(self):
        for old, new, *words in (
            ("title: The Late Kiosk", "titel: The Late Kiosk", "world.yaml, title: this is missing"),
            ('morning: "09:00"', 'morning: "25:00"', "world.yaml, hours, morning", "isn't a time"),
            ("price: 4", "price: free", "world.yaml, shop, soup, price", "whole number"),
            ("price: 4", "price: -4", "from 1 to 1,000,000"),
            ("price: 4", "price: 4.5", "whole number"),
            ("price: 4", "price: true", "whole number"),
            ("at: kiosk, paid_to: ida", "at: kiosk, paid_to: idda", 'no person called "idda"', "Did you mean ida?"),
            ("at: kiosk, paid_to: ida", "at: home, paid_to: ida", 'no place open to everybody called "home"'),
            ("who: [ida, bruno, lena]", "who: [ida, bruno]", "at least three people"),
            ("who: [ida, bruno, lena]", "who: [ida, bruno, tom]", 'no person called "tom"'),
            ("name: Night Shift", "name: Ida", '"Ida" is taken already'),
            ("name: Night Shift", 'name: "a\\nb\\"{}"', "use only letters"),
            ("from: ida, to: bruno", "from: ida, to: ida", "know each other"),
            ("each_day: 12", "each_day: 99999999999", "each_day"),
            ("each_day: 12", "each_day: .inf", "each_day"),
            ("canal: { name: the canal }", "Canal!: { name: the canal }", "can't be a name here"),
            ("canal: { name: the canal }", "canal: { name: the kiosk }", "two called"),
            ("jobs:", "jobs: 5\nthings:", "world.yaml, jobs: this has to be a list"),
            ("jobs:", "jobs: [5]\nthings:", "jobs, number 1"),
            ("pay: 9", "pay: 9, answer: []", "jobs, number 1, answer: write a word"),
            ("pay: 9", "pay: 9, answer: [Otto, [Karl]]", "jobs, number 1, answer: write a word"),
            ("pay: 9", 'pay: 9, answer: "?!"', "jobs, number 1, answer: write a word"),
        ):
            with self.subTest(new=new):
                self.wrong("world.yaml", old, new, *words)

    def test_mistakes_in_a_person(self):
        file = "people/bruno/person.yaml"
        for old, new, *words in (
            ("age: 27", "age: 12", f"{file}, age", "from 18 to 120"),
            ("name: Bruno", "name: ida", "is taken already, in people/"),
            ("name: Bruno", "name: Everybody", "nobody can be called"),
            ('"#2B7FB8"', "red", "write a color"),
            ('"10:00-14:00"', '"ten to two"', f"{file}, work, hours", "aren't hours"),
            ("  ida: Her", "  edith: Her", 'no person called "edith"'),
            ("  ida: Her", "  bruno: Her", "no other person"),
            ("at: canal\ncolor", "at: moon\ncolor", 'no place called "moon"'),
        ):
            with self.subTest(new=new):
                self.wrong(file, old, new, *words)
        self.change(file, "color:", "can: [fly]\ncolor:")
        self.assertIn("isn't something they can do more", self.problems()[0])

    def test_a_group_of_strangers(self):
        self.change("people/bruno/person.yaml", "  lena: She knows something about your key.\n", "")
        self.assertIn("bruno doesn't know lena", "\n".join(self.problems()))

    def test_unknown_words_are_hints_and_no_reason_to_stop(self):
        self.change("world.yaml", "language:", "scenes: x\nlanguage:")
        made, problems = world.read(self.world)
        self.assertEqual(problems, [])
        self.assertEqual(made.hints, ('world.yaml: nothing is done with "scenes". Did you mean scene?',))

    def test_missing_files(self):
        (self.world / "people/ida/soul.md").unlink()
        self.assertIn("people/ida/soul.md is missing.", self.problems())
        (self.world / "world.yaml").unlink()
        self.assertIn("world.yaml is missing.", self.problems())
        shutil.rmtree(self.world / "people")
        self.assertIn("nobody in people/", "\n".join(self.problems()))
        self.assertEqual(world.read(self.folder / "nowhere"), (None, ["There's no folder nowhere."]))

    def test_too_much_of_something(self):
        (self.world / "people/ida/soul.md").write_text("a" * 2001)
        self.assertIn("2,000 is the most", self.problems()[0])
        (self.world / "people/ida/soul.md").write_text("a" * 300_000)
        self.assertIn("far too large", self.problems()[0])
        for n in range(11):
            shutil.copytree(self.world / "people/lena", self.world / f"people/p{n}")
        self.assertIn("There are 14 people. 12 is the most.", self.problems())

    def test_a_folder_that_wants_to_hurt(self):
        soul = self.world / "people/ida/soul.md"
        soul.unlink()
        soul.symlink_to("/etc/passwd")
        self.assertIn("isn't an ordinary file", self.problems()[0])
        soul.unlink()
        os.mkfifo(soul)
        self.assertIn("isn't an ordinary file", self.problems()[0])
        soul.unlink()
        soul.write_bytes(b"\xff\xfe\x00bad")
        self.assertIn("isn't plain text", self.problems()[0])
        soul.write_text("fine")
        (self.world / "people/ida/../../people/BAD NAME").mkdir()
        self.assertIn("small letters", self.problems()[0])

    def test_a_file_that_can_not_be_read_is_the_only_thing_to_talk_about(self):
        for file in ("world.yaml", "people/ida/person.yaml"):
            path = self.world / file
            before = path.read_text(encoding="utf-8")
            path.write_text(before.replace("  ", "\t"), encoding="utf-8")
            problems = self.problems()
            self.assertEqual(len(problems), 1, problems)
            self.assertIn("There is a tab, and only spaces can stand there.", problems[0])
            path.write_text(before, encoding="utf-8")

    def test_yaml_that_wants_to_hurt(self):
        for text, word in (
            ("a: !!python/object/apply:os.system ['true']", "can't be read"),
            ("a: &a [1]\nb: *a", "can't be used here"),
            ("a: &a [x]\nb: &b [*a, *a]\nc: [*b, *b]", "can't be used here"),
            ("[" * 5000, "can't be read"),
            ("{" * 5000, "can't be read"),
            ("title: a\ntitle: b", "is there twice"),
            ("title: [", "line"),
            ("? [a, b]\n: c", "can't be read"),
            ("- a\n- b", "names with a colon"),
            ("", "names with a colon"),
            ("title: \x01", "can't be read"),
            ("a: " + "9" * 5000, "is missing"),
        ):
            with self.subTest(text=text[:40]):
                (self.world / "world.yaml").write_text(text)
                self.assertIn(word, "\n".join(self.problems()))

    def test_words_that_mean_something_else_in_yaml(self):
        self.change("world.yaml", 'night: "00:30"', "night: 23:00")
        self.change(
            "people/bruno/person.yaml", 'texts_like: ["on my way", "tomorrow, promise"]', "texts_like: [no, yes, on]"
        )
        made, problems = world.read(self.world)
        self.assertEqual((problems, made.night, made.people["bruno"].texts_like), ([], 1380, ("no", "yes", "on")))

    def test_no_change_to_the_files_ever_raises(self):
        """Hundreds of small damages. Whatever comes out, it's a world or sentences."""
        dice = random.Random(4)
        files = ["world.yaml", "people/ida/person.yaml", "people/bruno/person.yaml"]
        texts = {file: (self.world / file).read_text() for file in files}
        parts = [
            "null",
            "[]",
            "{}",
            "-1",
            "1e999",
            "'",
            '"',
            ":",
            "- ",
            "\n",
            "{",
            "}",
            "[",
            "]",
            "true",
            "\u202e",
            "&x",
            "*x",
            "|",
            "0x1",
            "~",
        ]
        started = 0
        for _ in range(500):
            source = {
                "world.md": "",
                "world.yaml": texts["world.yaml"],
                "people": {
                    who: {
                        "person.yaml": (
                            (self.world / f"people/{who}/person.yaml").read_text()
                            if who == "lena"
                            else texts[f"people/{who}/person.yaml"]
                        ),
                        "soul.md": "x",
                    }
                    for who in ("ida", "bruno", "lena")
                },
            }
            file = dice.choice(files)
            text = texts[file]
            for _ in range(dice.randint(1, 3)):
                at, cut = dice.randrange(len(text)), dice.choice((0, 0, 1, 5, 20))
                text = text[:at] + dice.choice(parts) + text[at + cut :]
            if file == "world.yaml":
                source["world.yaml"] = text
            else:
                source["people"][file.split("/")[1]]["person.yaml"] = text
            made, problems = world.build("tiny", source)
            self.assertTrue(all(isinstance(line, str) and len(line) < 400 for line in problems))
            self.assertEqual(made is None, bool(problems))
            started += made is not None
        self.assertGreater(started, 20)

    def test_the_example_in_the_documentation_can_be_started(self):
        text = (Path(__file__).parents[1] / "docs" / "a-world.md").read_text(encoding="utf-8")
        whole, person = re.findall(r"```yaml\n(.*?)```", text, re.S)
        folder, people = self.folder / "my-world", ("sharda", "raju", "meera")
        for who in people:
            home = folder / "people" / who
            home.mkdir(parents=True)
            knows = "".join(f"  {other}: Somebody from the lane.\n" for other in people if other != who)
            mine = re.sub(r"(?s)knows:\n.*?\n(?=about)", lambda _: f"knows:\n{knows}", person)
            (home / "person.yaml").write_text(mine.replace("name: Sharda", f"name: {who.title()}"), encoding="utf-8")
            (home / "soul.md").write_text("You live in the lane.", encoding="utf-8")
        (folder / "world.yaml").write_text(whole, encoding="utf-8")
        made, problems = world.read(folder)
        self.assertEqual(problems, [])
        self.assertEqual((made.hints, list(made.people)), ((), ["sharda", "raju", "meera"]))

    def test_a_card(self):
        card = world.card(self.world)
        self.assertEqual(
            (card["id"], card["title"], card["begins"], [one["id"] for one in card["people"]], card["problems"]),
            ("tiny", "The Late Kiosk", "19:30", ["ida", "bruno", "lena"], []),
        )
        (self.world / "world.yaml").write_text("nonsense")
        self.assertEqual(world.card(self.world)["title"], "tiny")
        self.assertTrue(world.card(self.world)["problems"])
        self.assertEqual(world.cards(self.folder / "nowhere"), [])


if __name__ == "__main__":
    unittest.main()
