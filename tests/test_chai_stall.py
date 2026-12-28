"""The first world: does it hold together as a story and as a purse. The engine can't check that for a world."""
import re
import unittest
from pathlib import Path

import yaml

FOLDER = Path(__file__).resolve().parent.parent / "worlds" / "chai-stall"
FIVE = {"sharda", "raju", "meera", "iqbal", "tanvi"}


def load(name):
    return yaml.safe_load((FOLDER / name).read_text(encoding="utf-8"))


class TheChaiStall(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.world = load("world.yaml")
        cls.people = {who: load(f"people/{who}/person.yaml") for who in FIVE}
        cls.facts = [one for one in cls.world["opening"] if "knows" in one]
        cls.texts = [one["text"] for one in cls.world["opening"] if "text" in one]

    def souls(self):
        return {who: (FOLDER / "people" / who / "soul.md").read_text(encoding="utf-8") for who in FIVE}

    def test_these_five_and_nobody_else(self):
        self.assertEqual({folder.name for folder in (FOLDER / "people").iterdir()}, FIVE)

    def test_everybody_has_the_number_of_everybody(self):
        for who, person in self.people.items():
            self.assertEqual(set(person["knows"]), FIVE - {who}, who)

    def test_no_secret_is_known_to_all_and_nobody_starts_without_one(self):
        for fact in self.facts:
            self.assertLess(set(fact["knows"]), FIVE, fact["what"])
        for who in FIVE:
            alone = [fact for fact in self.facts if fact["knows"] == [who]]
            self.assertGreaterEqual(len(alone), 2, who)

    def test_every_thread_lies_with_at_least_two_people(self):
        for word in ("umbrella", "40 rupees", "third floor", "brown bag|sewing machines", "Iqbal"):
            holders = {who for fact in self.facts if re.search(word, fact["what"]) for who in fact["knows"]}
            self.assertGreaterEqual(len(holders), 2, word)

    def test_sharda_can_not_read_what_is_planned_for_her(self):
        behind_her_back = {chat["name"] for chat in self.world["chats"] if "sharda" not in chat["who"]}
        self.assertTrue(behind_her_back)
        for text in self.texts:
            if "25 years" in text["say"]:
                self.assertIn(text["to"], behind_her_back)
        for fact in self.facts:
            if "surprise" in fact["what"]:
                self.assertNotIn("sharda", fact["knows"])

    def test_all_work_is_somewhere_and_the_offices_of_the_day_fit_into_it(self):
        minutes = lambda clock: int(clock[:2]) * 60 + int(clock[3:])
        morning, night = (minutes(self.world["hours"][key]) for key in ("morning", "night"))
        for who, person in self.people.items():
            self.assertIn(person["work"]["at"], self.world["places"], who)
            for span in person["work"]["hours"]:
                begin, end = map(minutes, span.split("-"))
                self.assertTrue(morning <= begin < end <= night, f"{who} {span}")

    def test_a_careful_day_pays_for_itself_and_an_idle_one_does_not(self):
        minutes = lambda clock: int(clock[:2]) * 60 + int(clock[3:])
        rent, chai = self.world["rent"]["each_day"], self.world["shop"]["chai"]["price"]
        for who, person in self.people.items():
            hours = sum(minutes(b) - minutes(a) for a, b in (span.split("-") for span in person["work"]["hours"])) / 60
            self.assertGreater(hours * person["work"]["pays_hour"], rent + 2 * chai, f"{who} can't live from this work")
            self.assertLess(person["purse"], 8 * rent, f"{who} could be idle for a week")

    def test_nothing_that_can_change_stands_in_a_soul(self):
        for who, soul in self.souls().items():
            self.assertNotRegex(soul, r"umbrella|40 rupees|since \w+day|letter|pension", who)
            self.assertLessEqual(len(soul), 2000, who)

    def test_no_whole_sentence_in_another_script(self):
        everything = "".join(path.read_text(encoding="utf-8") for path in FOLDER.rglob("*") if path.is_file())
        self.assertEqual(set(re.findall(r"[^\x00-\x7f]", everything)) - set("₹"), set())


if __name__ == "__main__":
    unittest.main()
