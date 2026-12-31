"""Making a world by talking, with an AI that answers from a list, one that throws dice, and one that is up to no good."""
import json
from pathlib import Path
import random
import re
import tempfile
import threading
import time
import unittest

from test_main import AI, Rooms, WORLDS
from test_main import Mind as Nobody
from worlds import asks, draft, main, maker, pretend, world
from worlds.mind import Thought, Trouble
from worlds.settings import Settings

PLACE = {
    "title": "The Night Train",
    "line": "Six carriages, one kettle, and a cook who counts the knives twice.",
    "about": "A slow train through the mountains. The heating works in one carriage only. Nobody asks where you get off.",
    "places": [{"name": "The dining car", "line": "Four tables."}, {"name": "the corridor", "line": "Too narrow."}],
    "sleeps_in": "compartment",
    "rent": "yes",
    "people_are_up": "by night",
    "story_begins": "soon after they get up",
    "money": "kroner",
    "group": "Carriage Four",
}
PEOPLE = [
    {"name": "Nadia", "age": 38, "role": "cooks", "gist": "Wants her own kitchen and hides Old Ida's silver spoon."},
    {"name": "Pavel", "age": 45, "role": "checks the tickets", "gist": "Rides without a ticket himself."},
    {"name": "Old Ida", "age": 71, "role": "never gets off", "gist": "Looks for her spoon and trusts nobody."},
]


def person(shape):
    knows = shape["properties"]["knows"]["properties"]
    more = {key: value for key, value in PEOPLE[0].items() if key in shape["properties"]}
    return more | {
        "soul": "You are from the coast. You never sit down. You count the knives twice, and Old Ida's cups too.",
        "about": "Counts everything.",
        "knows": {who: f"You keep an eye on {who}." for who in knows},
        "works": "in the evenings",
        "work": "Cook the soup",
        "work_at": "dining car",
        "paid": "fairly",
        "purse": "nearly nothing",
        "begins_at": "their own compartment",
        "good_with": "writing",
    }


def usual(shape):
    """What a decent AI would say to this question. The form shows which one it is."""
    fields = shape["properties"]
    if "title" in fields:
        return PLACE
    if "people" in fields:
        return {"asked_for": ["a cook"], "people": PEOPLE}
    if "soul" in fields:
        return person(shape)
    if "goods" in fields:
        soup = {"name": "A bowl of soup", "kind": "meal", "at": "the dining car", "sold_by": "Nadia"}
        jobs = ["Write a sign for the broken heating", "Write two rhyming lines about snow", "Name the train's cat"]
        return {"goods": [soup, soup | {"name": "some tea", "kind": "drink"}],
                "jobs": [{"what": what, "size": "small"} for what in jobs]}
    if "pieces" in fields:
        return {
            "about": "Nadia took Old Ida's silver spoon.",
            "pieces": [
                {"who": ["Nadia"], "what": "On {day-1} you took a silver spoon from Old Ida. {Not} a word to her."},
                {"who": ["Pavel"], "what": "You saw Nadia with a silver spoon in her apron."},
                {"who": ["Old Ida"], "what": "Your silver spoon is gone since {day-1}."},
            ],
            "text": {"from": "Old Ida", "to": "Carriage Four", "say": "who has seen my spoon"},
        }
    if "ready" in fields:
        return {"say": "Ooh. What did the cook take? And who saw it?", "ready": "no"}
    if "changes" in fields:
        return {"say": "Good to hear.", "changes": []}
    if "gist" in fields:
        return {"name": "Tomas", "age": 29, "role": "mends things", "gist": "Broke the heating himself."}
    return {who: f"You wonder about {who}." for who in fields}


class Mind(Nobody):
    """Answers like `usual`, or with what stands in `plan` for that kind of question: a dict, a text, or a Trouble."""
    narrow = True

    def __init__(self, answer=usual, **plan):
        super().__init__()
        self.answer, self.plan, self.asked, self.hold = answer, {key: list(row) for key, row in plan.items()}, [], None

    def try_out(self, system, user, shape, wait=900, wanted=lambda: True):
        self.asked.append((user, shape))
        self.wanted = wanted
        if self.hold:
            self.hold.wait(10)
        row = next((row for key, row in self.plan.items() if key in shape["properties"] and row), None)
        does = row.pop(0) if row else self.answer(shape)
        if isinstance(does, Exception):
            raise does
        return Thought(does if isinstance(does, str) else json.dumps(does), 900, 60, 1.0, "m", None)

    def count(self, field):
        return sum(field in shape["properties"] for _, shape in self.asked)


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def make(self, mind=None, **more):
        self.mind = mind or Mind()
        self.maker = maker.Maker(self.folder, self.mind, **more)
        self.maker.over.wait = lambda seconds=None: time.sleep(0.005)
        self.addCleanup(self.maker.stop)
        return self.maker

    def settle(self):
        until = time.monotonic() + 20
        while (state := self.maker.state()) and state["state"] == "busy":
            self.assertLess(time.monotonic(), until, "it never ends")
            time.sleep(0.002)
        return state

    def say(self, *said):
        for words in said:
            self.maker.say(words)
            state = self.settle()
        return state

    def written(self, mind=None, **more):
        """A maker who has finished a world."""
        self.make(mind, **more).open()
        self.say("a night train where the cook is hiding something", "a spoon!")
        return self.maker

    def last(self):
        return self.maker.state()["talk"][-1]["say"]

    def refused(self, does, *more):
        with self.assertRaises(asks.No) as no:
            does(*more)
        return str(no.exception)

    def read(self, id=None):
        found, problems = world.read(self.folder / "worlds" / (id or self.maker.cards()[0]["id"]))
        self.assertEqual(problems, [])
        return found


class Talking(Case):
    def test_from_one_sentence_to_a_world_on_the_list(self):
        self.make().open()
        state = self.maker.state()
        self.assertEqual((state["state"], state["draft"], state["begun"], state["ready"]), ("waiting", None, False, False))
        state = self.say("a night train where the cook is hiding something")
        self.assertEqual([one["who"] for one in state["talk"]], ["maker", "you", "maker"])
        self.assertFalse(state["begun"])  # it has asked back, and one thing only
        self.assertEqual(self.last(), "Ooh. What did the cook take?")
        state = self.say("a spoon!")
        self.assertTrue(state["ready"])
        self.assertIn("a spoon!", self.mind.asked[-1][0])  # what was said is known to the end
        self.assertEqual([one["name"] for one in state["draft"]["people"]], ["Nadia", "Pavel", "Old Ida"])
        self.assertIn("The Night Train is ready", self.last())
        self.assertIn("on the list", self.maker.keep())
        self.assertIsNone(self.maker.state())
        self.assertFalse((self.folder / "making.json").exists())
        found = self.read()
        self.assertEqual((found.title, found.morning, found.night, found.begins), ("The Night Train", 1020, 540, 1080))
        self.assertEqual(found.home and found.places[found.home].name, "their own compartment")
        self.assertEqual(found.people["nadia"].at, "home")
        self.assertEqual(found.people["nadia"].work.what, "cook the soup")
        self.assertEqual(found.shop["bowl-of-soup"].price, 70)
        self.assertEqual(found.chats[0][0], "Carriage Four")
        self.assertIn("{day-1}", found.opening[0]["what"])
        self.assertNotIn("{Not}", found.opening[0]["what"])
        self.assertTrue(found.know("nadia", "pavel"))

    def test_it_does_not_ask_for_ever(self):
        """However often the AI wants to know more, after one question with a small one it's written."""
        self.written()
        self.assertEqual(self.mind.count("ready"), 2)

    def test_whoever_is_to_answer_is_asked_something(self):
        self.make(Mind(ready=[{"say": "The world is a tightrope walk.", "ready": "no"}])).open()
        self.assertFalse(self.say("a night train")["begun"])
        self.assertEqual(self.last(), "Nice. Who else lives there?")

    def test_whoever_wants_no_questions_gets_none(self):
        self.make().open()
        self.maker.write()
        self.assertTrue(self.settle()["ready"])
        self.assertEqual(self.mind.count("ready"), 0)
        self.assertIn("writing it already", self.refused(self.maker.write))

    def test_what_is_said_while_it_writes_is_heard(self):
        self.make().open()
        self.mind.hold = threading.Event()
        self.maker.write()
        self.maker.say("and somebody snores")
        self.assertEqual(self.maker.state()["state"], "busy")
        self.mind.hold.set()
        self.assertTrue(self.settle()["ready"])
        self.assertIn("they: and somebody snores", self.mind.asked[1][0])
        self.assertIn("and somebody snores", next(user for user, shape in self.mind.asked if "people" in shape["properties"]))

    def test_somebody_who_speaks_up_is_heard_before_everybody_is_written(self):
        """Also while the people are thought up. And whoever says more a moment later is heard then, and not at the end."""
        def answer(shape):
            fields = shape["properties"]
            if "people" in fields:
                self.maker.say("one of them is a nun")
            if "soul" in fields and self.mind.count("soul") == 1:
                self.maker.say("and Nadia is mean")
            return usual(shape)
        self.make(Mind(answer)).open()
        self.maker.write()
        self.settle()
        kinds = [next(key for key in ("title", "people", "changes", "soul", "goods", "pieces") if key in shape["properties"])
                 for _, shape in self.mind.asked]
        self.assertEqual(kinds[:6], ["title", "people", "changes", "soul", "changes", "soul"])

    def test_a_long_message_is_read_to_its_end(self):
        self.make().open()
        long = "A hotel. " + "It has many rooms and a lift. " * 31 + "Rosa runs the kiosk in the cellar."
        self.say(long, "that is all")
        for user, shape in self.mind.asked:
            if "ready" not in shape["properties"] and "goods" not in shape["properties"]:
                self.assertIn("Rosa runs the kiosk", user, list(shape["properties"]))
        self.mind.asked.clear()
        self.say(long.replace("Rosa", "Bruno"))
        self.assertIn("Bruno runs the kiosk", self.mind.asked[0][0])

    def test_nobody_can_flood_it(self):
        self.make().open()
        self.mind.hold = threading.Event()
        for _ in range(maker.UNHEARD):
            self.maker.say("more")
        self.assertIn("still reading", self.refused(self.maker.say, "more"))
        self.mind.hold.set()


class Changing(Case):
    def change(self, what, who="nobody", how="More of it."):
        self.mind.plan["changes"] = [{"say": "I do that.", "changes": [{"what": what, "who": who, "how": how}]}]
        return self.say("do it")

    def test_somebody_becomes_different(self):
        self.written()
        meaner = person({"properties": {"knows": {"properties": {}}}}) | PEOPLE[0]
        self.mind.plan["soul"] = [meaner | {"name": "Magda", "soul": "You are mean to everybody. You enjoy it."}]
        state = self.change("change_person", "Nadia", "She is mean.")
        asked = next(user for user, shape in self.mind.asked if {"soul", "gist"} <= set(shape["properties"]))
        self.assertGreater(asked.index("She is mean."), asked.index("a night train where"))  # what comes last counts most
        self.assertNotIn("You never sit down", asked)  # a small AI would copy it
        self.assertIn("Magda is different now", self.last())
        self.assertEqual(state["draft"]["people"][0] | {"role": ""},
                         {"id": "nadia", "name": "Magda", "role": "", "color": world.COLORS[0]})  # the same face
        self.maker.keep()
        found = self.read()
        self.assertIn("mean to everybody", found.people["nadia"].soul)
        self.assertNotIn("Nadia", json.dumps(found.source))
        self.assertEqual(found.shop["bowl-of-soup"].paid_to, "nadia")

    def test_somebody_moves_in(self):
        self.written()
        self.change("add_person")
        self.assertIn("Tomas has moved in", self.last())
        self.maker.keep()
        found = self.read()
        self.assertEqual(len(found.people), 4)
        self.assertTrue(found.know("tomas", "old-ida"))
        self.assertIn("tomas", found.chats[0][1])

    def test_the_one_who_moves_in_is_the_one_they_asked_for(self):
        """A small AI hears "a ticket inspector" and makes up somebody who watches a gauge."""
        self.written()
        ida = {"age": 40, "gist": "Hides a stamp."}
        self.mind.plan["gist"] = [
            ida | {"who": "a ticket inspector to watch the money", "name": "Zoe", "role": "watches the gauge"},
            ida | {"who": "a dragon", "name": "Lew", "role": "sweeps the corridor"},  # nobody said that
        ]
        for wish in ("add a ticket inspector to watch the money", "add somebody"):
            said = [{"what": "add_person", "who": "nobody", "how": wish}]
            self.mind.plan["changes"] = [{"say": "Yes.", "changes": said}]
            self.say(wish)
        people = {one["name"]: one["role"] for one in self.maker.state()["draft"]["people"]}
        self.assertEqual((people["Zoe"], people["Lew"]), ("ticket inspector, watches the gauge", "sweeps the corridor"))

    def test_somebody_moves_out_without_a_trace(self):
        self.written()
        self.change("remove_person", "Old Ida")  # and the AI goes on writing about her
        self.assertIn("Old Ida has moved out", self.last())
        self.maker.keep()
        found = self.read()
        self.assertEqual(set(found.people), {"nadia", "pavel"})
        self.assertNotIn("Ida", json.dumps(found.source, ensure_ascii=False))
        self.assertEqual(found.chats, ())  # a group needs three
        self.maker.open(found.id)
        self.assertEqual(len(self.change("remove_person", "Nadia")["draft"]["people"]), 2)  # nobody lives alone

    def test_a_place_gets_another_name_and_nobody_is_lost(self):
        self.written()
        kitchen = {"name": "the kitchen", "line": "Hot."}
        self.mind.plan["title"] = [PLACE | {"places": [kitchen, PLACE["places"][1]]}]
        self.change("change_place")
        self.maker.keep()
        found = self.read()
        self.assertEqual({one.name for one in found.places.values()}, {"the kitchen", "the corridor", "their own compartment"})
        self.assertEqual(found.places[found.people["nadia"].work.at].name, "the kitchen")

    def test_nothing_is_kept_or_taken_back_in_the_middle(self):
        self.written()
        self.change("add_person")
        self.mind.hold = threading.Event()
        self.maker.say("one more")
        for does in (self.maker.keep, self.maker.undo):
            self.assertIn("still writing", self.refused(does))
        self.mind.hold.set()
        self.settle()

    def test_undo_and_undo_once_more(self):
        self.written()
        before = self.maker.now["draft"]
        self.assertFalse(self.maker.state()["undo"])
        self.assertIn("nothing to take back", self.refused(self.maker.undo))
        self.change("add_person")
        after = self.maker.now["draft"]
        self.maker.undo()
        self.assertEqual(self.maker.now["draft"], before)
        self.maker.undo()
        self.assertEqual(self.maker.now["draft"], after)

    def test_undo_never_brings_back_half_a_world(self):
        """Neither when the change was wished for while it was still writing, nor when half a change is taken back."""
        def answer(shape):
            if "soul" in shape["properties"] and self.mind.count("soul") == 1:
                self.mind.plan["changes"] = [{"say": "Yes.", "changes": [{"what": "change_person", "who": "Pavel", "how": "x"}]}]
                self.maker.say("make Pavel mean")
            return usual(shape)
        self.make(Mind(answer)).open()
        self.maker.write()
        state = self.settle()
        self.assertEqual((state["ready"], state["undo"]), (True, False))
        whole = self.maker.now["draft"]
        self.mind.plan["soul"] = [Trouble("gone", "Ollama doesn't answer.")]
        state = self.change("add_person")
        self.assertEqual((state["state"], state["ready"], state["undo"]), ("stuck", False, True))  # half of it isn't kept
        self.assertIn("isn't a whole world yet", self.refused(self.maker.keep))
        self.maker.undo()
        self.assertEqual(self.maker.now["draft"], whole)
        self.assertTrue(self.maker.state()["ready"])
        self.assertFalse(self.maker.state()["undo"])

    def test_a_longer_name_still_fits_everywhere(self):
        full = "Nadia took a spoon. " * 12
        self.written(Mind(pieces=[usual({"properties": {"pieces": 1}}) | {
            "pieces": [{"who": ["Pavel"], "what": full[:239]}, {"who": ["Old Ida"], "what": "Nadia was there."}]}] * 2))
        self.mind.plan["soul"] = [person({"properties": {"knows": {"properties": {}}}}) | {"name": "Magdalena the Great"}]
        self.assertTrue(self.change("change_person", "Nadia")["ready"], self.maker.now["wrong"])
        self.maker.keep()
        self.assertNotIn("Nadia", json.dumps(self.read().source))

    def test_a_name_that_was_somebody_elses(self):
        """Nadia is called Magda now, and then a new Nadia comes. The old one's folder is still called nadia."""
        self.written()
        magda = person({"properties": {"knows": {"properties": {}}}}) | {"name": "Magda"}
        self.mind.plan |= {"soul": [magda], "gist": [PEOPLE[1] | {"name": "Nadia"}]}
        self.change("change_person", "Nadia")
        self.change("add_person")
        self.change("remove_person", "Nadia")
        self.assertEqual([one["id"] for one in self.maker.state()["draft"]["people"]], ["nadia", "pavel", "old-ida"])

    def test_who_is_meant_in_a_text(self):
        def people(*called):
            return draft.fresh() | {"people": [{"id": draft.same(one).replace(" ", "-"), "name": one} for one in called]}
        for called, text, new in (
            (("Ida", "Old Ida"), "Old Ida saw Ida.", "Old Ida saw Rosa."),
            (("Old Ida", "Tom"), "Ida and Old Ida, Idaho", "Rosa and Rosa, Idaho"),
            (("Mrs. Patel", "Tom"), "Mrs. Patel's cat. Patel!", "Rosa's cat. Rosa!"),
            (("Old Tom", "Tom"), "Tom owes Old Tom.", "Tom owes Rosa."),
        ):
            who = people(*called)
            find = draft._Mentions(draft._called(who, who["people"][0]["id"]), [one["name"] for one in who["people"][1:]])
            self.assertEqual(find.sub(text, "Rosa"), new)
        find = draft._Mentions(["Mrs. Patel", "Patel"], ["Tom"])
        self.assertEqual(draft._without("You are tall. You took the spoon of Mrs. Patel on a Sunday. You hum.", find),
                         "You are tall. You hum.")

    def test_a_shop_that_could_not_be_changed_is_admitted(self):
        self.written()
        self.mind.plan["goods"] = ["no"] * 3
        self.change("change_shop_and_jobs")
        self.assertIn("couldn't change the shop", self.last())

    def test_somebody_with_nothing_left_gets_something(self):
        only = person({"properties": {"knows": {"properties": {}}}}) | {"soul": "You owe Old Ida a spoon. You fear Old Ida."}
        self.written(Mind(soul=[only] * 3))
        self.mind.plan["soul"] = ["no"] * 9
        self.assertTrue(self.change("remove_person", "Old Ida")["ready"], self.maker.now["wrong"])

    def test_only_what_can_be_done_is_offered(self):
        new = draft.fresh()
        self.assertFalse(any(draft._possible(new, one) for one in draft.CHANGES))
        wanted = {"changes": [{"what": "remove_person", "who": "Nobody Known", "how": "x"}, {"what": "burn", "who": "x"}, 7]}
        self.assertEqual(draft.changes(self.written().now["draft"], wanted, "x"), [])

    def test_an_answer_without_a_change_changes_nothing(self):
        self.written()
        before = self.maker.now["draft"]
        state = self.say("thank you")
        self.assertEqual((self.maker.now["draft"], state["undo"], self.last()), (before, False, "Good to hear."))


class BadAnswers(Case):
    def test_dice_always_make_a_world(self):
        """However little sense it makes, it fits, can be read again, and goes on fitting after changes."""
        for seed in range(12):
            with self.subTest(seed=seed), tempfile.TemporaryDirectory() as folder:
                self.folder, dice = Path(folder), pretend.Dice(seed, 0)
                mind = Mind(lambda shape, dice=dice: dice._fits(shape))
                mind.narrow = bool(seed % 2)
                self.make(mind).open()
                self.maker.write()
                self.assertTrue(self.settle()["ready"])
                for _ in range(5):
                    self.assertTrue(self.say("something else")["ready"], self.maker.now["wrong"])
                self.maker.keep()
                self.read()

    def test_nonsense_never_breaks_it(self):
        """Answers with wrong kinds, missing fields and texts that would mean something in YAML, HTML or a path."""
        evil = ["", None, 7, -1, 1e99, True, [], {}, [[]], "../../etc/passwd", "a: b\n- c", '"}] &x *x !!python/object',
                "<script>alert(1)</script>", "{day+3} {x} {day", "\ud800\x00\u202e", "yes", "null", "~", "#", "x" * 9000,
                "मीरा", "true", "home", "world", "You", "🍜🍜🍜"]
        rnd = random.Random(4)

        def answer(shape):
            if rnd.random() < 0.1:
                return rnd.choice(["no json", "[1, 2]", '{"a": ', "null", "{" * 5000])
            return self.spoil(rnd, evil, usual(shape))
        for n in range(15):
            with self.subTest(n=n), tempfile.TemporaryDirectory() as folder:
                self.folder = Path(folder)
                self.make(Mind(answer)).open()
                self.maker.write()
                for _ in range(8):
                    state = self.settle()
                    if state["state"] == "stuck":
                        self.assertNotIn("Something broke", state["words"])
                        self.maker.try_again()
                    else:
                        self.assertTrue(state["ready"], self.maker.now["wrong"])
                        self.say("go on")
                if self.settle()["ready"]:
                    self.maker.keep()
                    self.read()
                    self.assertEqual({one.name[0] for one in self.folder.iterdir()} - {"w", "m"}, set())

    def spoil(self, rnd, evil, value):
        if rnd.random() < 0.12:
            return rnd.choice(evil)
        if isinstance(value, dict):
            return {key: self.spoil(rnd, evil, one) for key, one in value.items() if rnd.random() > 0.04}
        return [self.spoil(rnd, evil, one) for one in value] if isinstance(value, list) else value

    def test_a_child_is_never_made_to_fit(self):
        child = [PEOPLE[0], PEOPLE[1], {"name": "Tim", "age": 9, "role": "a boy", "gist": "Steals sweets."}]
        self.written(Mind(people=[{"people": child}] * 3))
        asked = [user for user, shape in self.mind.asked if "people" in shape["properties"]]
        self.assertIn("Tim has to be, too", asked[1])
        self.assertEqual([one["name"] for one in self.maker.state()["draft"]["people"]], ["Nadia", "Pavel"])
        self.mind.plan |= {"changes": [{"say": "Sure.", "changes": [{"what": "add_person", "who": "nobody", "how": "a boy"}]}],
                           "gist": [child[2]] * 3}
        state = self.say("add a boy of nine")
        self.assertEqual(len(state["draft"]["people"]), 2)
        self.assertIn("18 or older", self.last())

    def test_whoever_was_asked_for_has_to_be_there(self):
        """And one can see who it is, or nobody knows who gets meaner."""
        others = [one | {"role": "sits by the door", "gist": "Owes the cook a spoon."} for one in PEOPLE]
        wanted = {"asked_for": ["The cook who hides something"], "people": others}
        found = wanted | {"people": [others[0] | {"who": "the cook"}, *others[1:]]}
        state = self.written(Mind(people=[wanted, found])).state()
        asked = [user for user, shape in self.mind.asked if "people" in shape["properties"]]
        self.assertEqual(len(asked), 2)
        self.assertIn("Nobody in people is this one they asked for: cook.", asked[1])
        self.assertEqual([one["role"] for one in state["draft"]["people"]], ["cook, sits by the door"] + ["sits by the door"] * 2)

    def test_who_was_meant(self):
        for asked, who in {"The cook who hides something": "cook", "somebody who snores": "snores", "an old lady": "old lady",
                           "a ticket inspector with a cold": "ticket inspector", "somebody new": "", "Old Tom": "Old Tom",
                           "a woman with a parrot": "with a parrot"}.items():
            self.assertEqual(draft._plainly(asked), who)

    def test_a_chinese_sign_in_the_middle_of_english(self):
        self.assertEqual(draft.tidy("She keeps her seat warm despite the冷.", 90), "She keeps her seat warm despite the.")
        self.assertEqual(draft.tidy("夜行列车", 90), "夜行列车")
        self.assertEqual(draft.tidy("मीरा sews.", 90), "मीरा sews.")

    def test_not_everybody_can_live_from_nothing(self):
        lazy = person({"properties": {"knows": {"properties": {}}}}) | {"works": "not at all", "work": ""}
        self.written(Mind(soul=[lazy] * 3))
        work = [one["work"] for one in self.maker.now["draft"]["people"]]
        self.assertEqual([bool(one) for one in work], [False, True, True])
        self.assertEqual(work[1]["what"], "checks the tickets")
        self.maker.keep()
        self.read()

    def test_as_many_people_as_were_named(self):
        def shape(brief, small=True):
            new = draft.fresh()
            draft.add_to_brief(new, brief)
            question, form = draft.ask(new | PLACE | {"places": [], "day": "by day"}, {"do": "cast"}, small)
            return question, form["properties"]["people"]
        self.assertEqual(shape("a night train")[1]["maxItems"], 4)
        self.assertEqual(shape("A lighthouse with a cook, a thief, a nun, a soldier, a clown and a spy")[1]["maxItems"], 7)
        question, people = shape("Two sisters run a hotel with a cook, a maid and a guest who never pays")
        self.assertEqual((people["minItems"], people["maxItems"]), (2, 4))
        self.assertIn("at least 2 people", question)

    def test_a_soul_is_written_to_somebody(self):
        wrong = person({"properties": {"knows": {"properties": {}}}}) | {"soul": "I am from the coast. You owe me my spoon."}
        self.written(Mind(soul=[wrong]))
        self.assertIn('Nadia is "you" in every sentence', next(user for user, _ in self.mind.asked if '"I" or "my"' in user))
        self.assertIn("You never sit down.", self.maker.now["draft"]["people"][0]["soul"])

    def test_an_answer_that_was_refused_is_asked_for_again(self):
        no, long = Trouble("refused", "The AI didn't want to answer."), Trouble("too_long", "Too long.")
        self.written(Mind(title=[no], people=[long]))
        self.assertTrue(self.maker.state()["ready"])
        self.assertIn("harmless", next(user for user, _ in self.mind.asked if "couldn't be used" in user))

    def test_one_person_that_does_not_work_out_ends_nothing(self):
        self.written(Mind(soul=["no", "no", "no"]))
        self.assertIn("couldn't get Nadia right", self.last())
        self.assertTrue(self.maker.state()["ready"])

    def test_without_a_place_there_is_no_world(self):
        self.make(Mind(title=["no", "no", "no"])).open()
        self.maker.write()
        state = self.settle()
        self.assertEqual(state["state"], "stuck")
        self.assertIn("larger model", state["words"])
        self.maker.try_again()
        self.assertTrue(self.settle()["ready"])


class WhenItGoesWrong(Case):
    def test_an_ai_that_is_gone_and_comes_back(self):
        gone = Trouble("gone", "Ollama doesn't answer. If it was closed, open it again.")
        self.make(Mind(title=[gone])).open()
        self.maker.write()
        state = self.settle()
        self.assertEqual((state["state"], state["words"]), ("stuck", gone.words))
        self.maker.try_again()
        self.assertTrue(self.settle()["ready"])

    def test_it_waits_for_one_that_is_busy(self):
        self.make(Mind(title=[Trouble("busy", "Too much to do.")] * 4), patience=lambda trouble: 5).open()
        self.maker.write()
        self.assertTrue(self.settle()["ready"])

    def test_the_limit_of_the_day(self):
        words = "That was today's limit of 1,000 thoughts. They go on after midnight, or as soon as you raise it."
        self.make(Mind(title=[Trouble("limit", words)]), patience=lambda trouble: 99).open()
        self.maker.write()
        self.assertEqual(self.settle()["words"], "That was today's limit of 1,000 thoughts. Try again after midnight.")

    def test_an_ai_that_breaks_down_says_so_itself(self):
        words = "Ollama couldn't finish the thought: unexpected EOF"
        self.make(Mind(title=[Trouble("fault", words)] * 5)).open()
        self.maker.write()
        self.assertEqual(self.settle()["words"], words)
        self.assertEqual(self.mind.count("title"), 3)
        self.mind.plan["title"] = [Trouble("fault", words)]
        self.maker.try_again()
        self.assertTrue(self.settle()["ready"])

    def test_a_long_thought_is_no_reason_not_to_wait(self):
        """The time it thought before something went wrong isn't time in which somebody waited for the AI."""
        def answer(shape):
            if self.mind.count("title") == 1:
                time.sleep(0.3)
                raise Trouble("busy", "Another AI was chosen in the middle of this thought.")
            return usual(shape)
        self.make(Mind(answer), patience=lambda trouble: 0.2).open()
        self.maker.write()
        self.assertTrue(self.settle()["ready"])

    def test_the_words_are_about_now(self):
        self.make(Mind(title=[Trouble("gone", "Ollama doesn't answer.")]), patience=lambda trouble: 5).open()
        seen, answer = [], self.mind.answer
        self.mind.answer = lambda shape: seen.append(self.maker.state()["words"]) or answer(shape)
        self.maker.write()
        self.settle()
        self.assertEqual(seen[0], "Making up the place")

    def test_a_full_disk(self):
        """What somebody asked for is refused as a whole, and what was on its way goes on by itself when there is room."""
        self.make().open()
        real, full = maker.write_private, threading.Event()

        def write(path, text):
            if full.is_set():
                raise OSError(28, "No space left on device")
            real(path, text)
        maker.write_private = write
        self.addCleanup(setattr, maker, "write_private", real)
        full.set()
        for does in (self.maker.write, lambda: self.maker.say("a hotel")):
            with self.assertRaises(OSError):
                does()
        state = self.maker.state()
        self.assertEqual((state["begun"], state["state"], len(state["talk"])), (False, "waiting", 1))
        full.clear()
        self.mind.answer = lambda shape, once=[1]: (once and "soul" in shape["properties"] and (once.pop(), full.set()), usual(shape))[1]
        self.maker.write()
        self.assertEqual(self.settle()["words"], maker.NO_ROOM)
        with self.assertRaises(OSError):
            self.maker.try_again()
        self.assertEqual(self.maker.state()["state"], "stuck")  # with a way on
        full.clear()
        until = time.monotonic() + 5
        while not self.maker.state()["ready"] and time.monotonic() < until:
            time.sleep(0.01)
        self.assertTrue(self.maker.state()["ready"])

    def test_the_hint_goes_with_the_small_ai(self):
        self.make().open()
        self.assertIn("small AI", self.maker.state()["hint"])
        self.mind.narrow = False
        self.maker.open()
        self.assertNotIn("hint", self.maker.state())

    def test_stopping_is_no_reason_to_be_stuck(self):
        self.make().open()
        begun = threading.Event()

        def answer(shape):
            begun.set()
            self.maker.over.is_set() or time.sleep(0.1)
            raise Trouble("gone", "The world is closing.")
        self.mind.answer = answer
        self.maker.write()
        begun.wait(5)
        self.maker.stop()
        time.sleep(0.2)
        self.assertIsNone(json.loads((self.folder / "making.json").read_text())["stuck"])
        self.make().start()
        self.assertTrue(self.settle()["ready"])

    def test_no_talk_without_an_ai(self):
        self.make(missing=lambda: "Choose an AI first.")
        self.assertEqual(self.refused(self.maker.open), "Choose an AI first.")
        self.assertIn("No world is being made", self.refused(self.maker.say, "hello"))

    def test_a_restart_goes_on_where_it_was_and_does_nothing_twice(self):
        self.make().open()
        done, answer = threading.Event(), self.mind.answer

        def third(shape):
            if self.mind.count("soul") == 2:
                done.set()
                time.sleep(0.05)
            return answer(shape)
        self.mind.answer = third
        self.maker.write()
        done.wait(10)
        self.maker.stop()
        time.sleep(0.1)
        kept = json.loads((self.folder / "making.json").read_text())
        self.assertEqual([("soul" in one) for one in kept["draft"]["people"]], [True, False, False])
        self.make().start()
        self.assertTrue(self.settle()["ready"])
        self.assertEqual((self.mind.count("title"), self.mind.count("people"), self.mind.count("soul")), (0, 0, 2))

    def test_a_file_that_cannot_be_read_stops_nobody(self):
        for text in ("{", "[]", '{"v": 1}', '{"v": 99}', '{"v": 1, "draft": {"people": 7}}'):
            (self.folder / "making.json").write_text(text)
            self.make().start()
            self.assertIsNone(self.maker.state())
            self.assertFalse((self.folder / "making.json").exists())

    def test_keeping_that_was_broken_off(self):
        self.written().keep()
        id = self.maker.cards()[0]["id"]
        own = self.folder / "worlds"
        (own / id).rename(own / f".old-{id}")  # killed between the two names
        (own / ".new-other").mkdir()
        (own / ".gone-1234").mkdir()
        self.make().start()
        self.assertEqual([one.name for one in own.iterdir()], [id])


class OnTheList(Case):
    def test_it_can_be_changed_later_and_keeps_its_place(self):
        self.written().keep()
        card = self.maker.cards()[0]
        self.assertTrue(card["mine"] and card["can_change"])
        self.maker.open(card["id"])
        self.assertIn("The Night Train again", self.last())
        self.assertTrue(self.maker.state()["saved"])
        self.mind.plan["changes"] = [{"say": "Yes.", "changes": [{"what": "add_person", "who": "nobody", "how": "x"}]}]
        self.say("add somebody")
        self.assertIn("still making", self.refused(self.maker.open, "another-one"))
        self.assertIn("just changing", self.refused(self.maker.delete, card["id"]))
        self.maker.keep()
        self.assertEqual([len(one["people"]) for one in self.maker.cards()], [4])

    def test_throwing_changes_away_leaves_the_world(self):
        self.written().keep()
        self.maker.open(self.maker.cards()[0]["id"])
        self.assertIn("stays as it was", self.maker.drop())
        self.assertEqual(len(self.maker.cards()), 1)

    def test_only_worlds_of_ones_own_can_be_deleted(self):
        self.written().keep()
        for id in ("chai-stall", "..", "../worlds", "", ".", "/"):
            self.assertIn("Only a world you have made", self.refused(self.maker.delete, id))
        self.maker.delete(self.maker.cards()[0]["id"])
        self.assertEqual((self.maker.cards(), list((self.folder / "worlds").iterdir())), ([], []))

    def test_nobody_reads_along(self):
        self.written()
        for when in ("making it", "it is on the list"):
            seen = [one for one in self.folder.rglob("*") if one != self.folder / "worlds"]
            self.assertTrue(seen)
            for one in seen:
                self.assertEqual(one.stat().st_mode & 0o077, 0, (when, one))
            if self.maker.now:
                self.maker.keep()

    def test_an_image_built_with_it_can_read_it(self):
        """Its rights come along when it's copied out and into an image, and in there another user has to read it."""
        lines = (WORLDS.parent / "Dockerfile").read_text().splitlines()
        copied, readable = lines.index("COPY worlds /app/worlds"), lines.index("RUN chmod -R a+rX /app/worlds")
        self.assertLess(copied, readable)
        self.assertLess(readable, lines.index("USER 1000:1000"))

    def test_there_is_an_end_to_them(self):
        self.written().keep()
        self.addCleanup(setattr, maker, "MOST_WORLDS", maker.MOST_WORLDS)
        maker.MOST_WORLDS = 1
        self.assertIn("Delete one", self.refused(self.maker.open))
        self.maker.open(self.maker.cards()[0]["id"])  # a change is no new one


class InTheApp(Case):
    def setUp(self):
        super().setUp()
        self.mind = Mind()
        self.app = main.App(self.folder, WORLDS, Settings(self.folder, "http://127.0.0.1:9"), self.mind, Rooms())
        self.addCleanup(self.app.stop)
        self.app.settings.put(ai=AI, trial={"ai": AI, "trial": {"state": "good", "words": "fine"}})
        self.maker = self.app.maker

    def do(self, do, **body):
        return self.app.do({"do": do, **body})

    def test_a_made_world_begins_and_the_talk_rests_meanwhile(self):
        self.assertEqual(self.do("make_world"), {"ok": True})
        self.assertEqual(self.do("make_write"), {"ok": True})
        self.assertTrue(self.settle()["ready"])
        id = self.app.state()["setup"]["making"]["draft"]["id"]
        self.assertTrue(self.do("make_keep")["ok"])
        self.assertEqual([card["id"] for card in self.app.state()["setup"]["worlds"]], ["chai-stall", id])
        self.do("make_world")
        begun = self.do("start", world=id, clock="story", zone="UTC")
        self.assertTrue(begun["ok"], begun)
        self.assertEqual([one["name"] for one in self.app.state()["picture"]["people"]], ["Nadia", "Pavel", "Old Ida"])
        asked = len(self.mind.asked)
        self.assertFalse(self.mind.wanted())  # what was still being thought about is broken off
        self.do("pause")
        self.do("make_say", words="a lighthouse")
        time.sleep(0.05)
        self.assertEqual(len(self.mind.asked), asked)  # the people need the AI
        self.assertTrue(self.do("delete_world", world=id, sure=True)["ok"])  # they live on without their folder
        self.assertEqual(self.app.state()["stage"], "living")
        self.assertTrue(self.do("start_over", sure=True)["ok"])
        self.assertFalse(self.mind.resting)  # or the model is loaded anew for every question
        self.settle()
        self.assertGreater(len(self.mind.asked), asked)

    def again(self):
        """The program is started once more."""
        self.app.stop()
        self.app = main.App(self.folder, WORLDS, Settings(self.folder, "http://127.0.0.1:9"), self.mind, Rooms())
        self.addCleanup(self.app.stop)
        self.app.open()
        self.maker = self.app.maker

    def test_a_restart_of_the_program_goes_on_with_it(self):
        self.app.open()
        self.do("make_world")
        self.mind.hold = threading.Event()
        self.do("make_write")
        self.app.stop()
        self.mind.hold.set()
        self.again()
        self.assertTrue(self.settle()["ready"])
        self.do("make_keep")
        self.do("make_world")
        self.assertTrue(self.do("start", world="chai-stall", clock="story", zone="UTC")["ok"])
        self.do("make_write")
        self.mind.asked.clear()
        self.again()
        self.assertEqual(self.app.state()["stage"], "living")
        time.sleep(0.05)
        self.assertEqual(self.mind.asked, [])  # it rests, also after a restart

    def test_a_start_that_fails_lets_it_go_on(self):
        self.do("make_world")
        self.mind.people = lambda who: 1 / 0
        self.assertFalse(self.do("start", world="chai-stall", clock="story", zone="UTC")["ok"])
        self.do("make_write")
        self.assertTrue(self.settle()["ready"])

    def test_it_asks_the_setup_what_is_missing_and_what_is_worth_waiting_for(self):
        self.app.settings.put(ai=None, trial=None)
        self.assertIn("AI", self.do("make_world")["words"])
        self.app.settings.put(ai=AI, trial={"ai": AI, "trial": {"state": "good", "words": "fine"}})
        self.do("make_world")
        self.maker.over.wait = lambda seconds=None: time.sleep(0.005)
        self.mind.plan["title"] = [Trouble("busy", "OpenClaw is still getting to know everybody.")] * 2
        self.do("make_write")
        self.assertTrue(self.settle()["ready"])

    def test_a_world_that_cannot_be_opened_is_in_nobodys_way(self):
        (self.folder / "ledger.db").write_bytes(b"nonsense" * 99)
        self.app.open()
        self.assertEqual(self.app.state()["stage"], "setup")
        self.do("make_world")
        self.do("make_write")
        self.assertTrue(self.settle()["ready"])

    def test_what_the_page_asks_for_is_looked_at(self):
        self.do("make_world")
        for body in ({"do": "make_say"}, {"do": "make_say", "words": "?!"}, {"do": "make_say", "words": "x" * 1001},
                     {"do": "make_drop"}, {"do": "delete_world", "world": "chai-stall"}, {"do": "make_keep"},
                     {"do": "delete_world", "world": 7, "sure": True}, {"do": "make_world", "world": 7}):
            answer = self.app.do(body)
            self.assertFalse(answer["ok"], body)
            self.assertRegex(answer["words"], r"^[A-Z].*\.$")
        self.assertTrue(self.do("make_drop", sure=True)["ok"])

    def test_the_page_gets_what_it_expects(self):
        from test_picture import SHAPES
        seen = []

        def look(where):
            wrong = SHAPES.wrong(self.app.state()["setup"], ("name", "Setup"))
            self.assertEqual(wrong, [], where)
            making = self.app.state()["setup"]["making"]
            seen.append(making and making["state"])
        look("nothing")
        self.do("make_world")
        look("a talk")
        self.mind.hold = threading.Event()
        self.do("make_write")
        look("writing")
        self.mind.plan["people"] = [Trouble("sign_in", "The key isn't taken.")]
        self.mind.hold.set()
        self.settle()
        look("stuck")
        self.do("make_again")
        self.settle()
        look("ready")
        self.do("make_keep")
        self.app._other_cards()
        look("on the list")
        self.assertEqual(seen, [None, "waiting", "busy", "stuck", "waiting", None])

    def test_every_ask_stands_in_the_types(self):
        types = (WORLDS.parent / "page" / "src" / "types.ts").read_text()
        known = {name for name in asks.ASKS if name.startswith("make_")} | {"delete_world"}
        self.assertEqual(known, set(re.findall(r"do: '(make_\w+|delete_world)'", types)))


if __name__ == "__main__":
    unittest.main()
