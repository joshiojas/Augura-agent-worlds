"""What the page is told has exactly the shape that page/src/types.ts promises, in every situation this file can think
of."""

from pathlib import Path
import re
from types import SimpleNamespace
import unittest

from engine_help import Room
from worlds import asks, dev, picture, pretend
from worlds.pretend import Script, Trouble

HOUR = 3600
TYPES = Path(__file__).parents[1] / "page" / "src" / "types.ts"
WORD = re.compile(r"""\s*(//[^\n]*|'[^']*'|[A-Za-z_]\w*|\d+|\[\]|[{}?:;,|()=&<>/@"`.\-+*])""")


class Shapes:
    """Just enough TypeScript to read the interfaces: objects, lists, unions, words in quotes, null and names of other
    shapes."""

    def __init__(self, text):
        self.shapes = {}
        for found in re.finditer(r"export (?:interface (\w+)|type (\w+) =) ?", text):
            self.words = [one for one in WORD.findall(text[found.end() :]) if not one.startswith("//")]
            self.shapes[found[1] or found[2]] = self.union()

    def union(self):
        if self.words[0] == "|":
            self.words.pop(0)
        options = [self.single()]
        while self.words and self.words[0] == "|":
            self.words.pop(0)
            options.append(self.single())
        return options[0] if len(options) == 1 else ("one of", options)

    def single(self):
        word = self.words.pop(0)
        if word == "{":
            kind = ("object", self.fields())
        elif word == "(":
            kind = self.union()
            self.words.pop(0)
        else:
            kind = ("word", word[1:-1]) if word[0] == "'" else ("name", word)
        while self.words and self.words[0] == "[]":
            self.words.pop(0)
            kind = ("list", kind)
        return kind

    def fields(self):
        found = {}
        while self.words[0] != "}":
            name, maybe = self.words.pop(0), False
            if self.words[0] == "?":
                maybe = bool(self.words.pop(0))
            assert self.words.pop(0) == ":", (name, self.words[:9])
            found[name] = (self.union(), maybe)
            if self.words[0] in ";,":
                self.words.pop(0)
        self.words.pop(0)
        return found

    def wrong(self, value, kind, where=""):
        """Everything about this value that isn't what the page expects."""
        what, more = (kind, None) if isinstance(kind, str) else kind
        if what == "one of":
            tries = [self.wrong(value, one, where) for one in more]
            return min(tries, key=len) if all(tries) else []
        if what == "word":
            return [] if value == more else [f"{where} is {value!r} and not {more!r}"]
        if what == "list":
            return (
                [f"{where} is no list"]
                if not isinstance(value, list)
                else [one for n, item in enumerate(value) for one in self.wrong(item, more, f"{where}[{n}]")]
            )
        if what == "object":
            if not isinstance(value, dict):
                return [f"{where} is no object"]
            found = [f"{where}.{key} isn't in types.ts" for key in value if key not in more]
            for key, (inner, maybe) in more.items():
                if key in value:
                    found += self.wrong(value[key], inner, f"{where}.{key}")
                elif not maybe:
                    found.append(f"{where}.{key} is missing")
            return found
        simple = {"string": str, "number": (int, float), "boolean": bool, "null": type(None), "true": bool}
        if more in simple:
            fits = isinstance(value, simple[more]) and (more != "number" or not isinstance(value, bool))
            return [] if fits else [f"{where} is {value!r} and no {more}"]
        return self.wrong(value, self.shapes[more], where)


SHAPES = Shapes(TYPES.read_text(encoding="utf-8"))


class Picture(Room):
    def check(self):
        whole = picture.picture(self.life)
        self.assertEqual(SHAPES.wrong(whole, ("name", "Picture"), "picture"), [])
        for who in self.life.world.people:
            self.assertEqual(SHAPES.wrong(picture.person(self.life, who), ("name", "PersonMore"), who), [])
        for chat in whole["chats"]:
            self.assertEqual(
                SHAPES.wrong(picture.older(self.life, chat["id"], None), ("list", ("name", "Message")), "older"), []
            )
            self.assertEqual([one["id"] for one in chat["messages"]], sorted(one["id"] for one in chat["messages"]))
        ids = [one["id"] for one in whole["feed"]]
        self.assertEqual(ids, sorted(set(ids)))
        self.assertLessEqual(len(ids), picture.FEED)
        return whole

    def test_the_reader_of_types_finds_mistakes(self):
        """The check itself is checked."""
        self.begin()
        whole = picture.picture(self.life)
        for change, wrong in (
            ({"clock": 5}, "picture.clock is 5"),
            ({"paused": "me"}, "picture.paused"),
            ({"more": 1}, "isn't in types.ts"),
            ({"people": [{}]}, "picture.people[0].id is missing"),
            ({"night": None}, "picture.night"),
            ({"day": True}, "picture.day"),
        ):
            with self.subTest(change=change):
                self.assertIn(wrong, " ".join(SHAPES.wrong({**whole, **change}, ("name", "Picture"), "picture")))
        self.assertIn("State", SHAPES.shapes)
        self.assertEqual(SHAPES.wrong({"do": "gift", "to": "ida", "much": 5}, ("name", "Do")), [])

    def test_a_whole_day_in_its_right_shape(self):
        self.begin(mind=pretend.Dice(6, seconds=6, trouble=0.02))
        self.check()
        app = SimpleNamespace(life=self.life)
        kinds = set()
        for hour in range(40):
            pretend.live(self.life, self.clock, HOUR, step=60)
            if hour == 2:
                asks.do(app, {"do": "note", "to": "ida", "words": "psst", "from": "K."})
                asks.do(app, {"do": "gift", "to": "lena", "much": 12, "words": "for gloves"})
                asks.do(app, {"do": "job", "what": "Sing something", "pay": 30})
            kinds |= {one["kind"] for one in self.check()["feed"]}
            if hour == 10:
                self.life.pause()
                self.assertEqual(self.check()["paused"], "you")
                self.life.go_on()
        self.assertGreaterEqual(
            kinds, {"say", "text", "go", "work", "buy", "job", "rent", "sleep", "wake", "you", "world"}
        )

    def test_an_ai_that_is_gone(self):
        self.begin(mind=Script(Trouble("sign_in", "You're signed out.")))
        self.life.look("ida")
        whole = self.check()
        self.assertEqual(
            (whole["paused"], whole["ai"]["state"], whole["ai"]["trouble"]), ("ai", "gone", "You're signed out.")
        )

    def test_what_one_sees_of_a_person(self):
        self.begin()
        self.quiet()
        self.works("lena", {"op": "buy", "what": "a soup"}, {"op": "write_note", "name": "gloves", "text": "left"})
        self.refused("lena", {"op": "text", "to": "Nobody", "say": "hello"})
        self.works("ida", {"op": "work", "minutes": 60})
        whole = self.check()
        people = {one["id"]: one for one in whole["people"]}
        self.assertEqual(
            (people["ida"]["state"], people["ida"]["doing"], people["ida"]["earned_today"]),
            ("busy", "selling soup until 20:30", 4),
        )
        self.assertEqual(
            (people["lena"]["purse"], people["lena"]["spent_today"], people["lena"]["at"]), (56, 4, "kiosk")
        )
        lena = picture.person(self.life, "lena")
        self.assertEqual(
            [(one["words"], one["much"], one["left"]) for one in lena["money"]][0], ("Bought a soup.", -4, 56)
        )
        self.assertEqual([one["name"] for one in lena["files"]], ["gloves.txt"])
        self.assertIn("text: There's no person or group", lena["trouble"][0]["words"])
        self.assertEqual(len(lena["diary"]), 2)
        self.assertIsNone(picture.person(self.life, "nobody"))
        self.rooms.broken = "The rooms are busy."
        self.assertEqual(picture.person(self.life, "lena")["files"], [])

    def test_older_texts(self):
        self.begin()
        self.quiet()
        for n in range(95):
            self.change(
                "INSERT INTO message(chat,who,at,t,clock,say) VALUES('bruno+ida','ida',1,1,'19:30',?)", f"line {n}"
            )
        chat = next(one for one in picture.picture(self.life)["chats"] if one["id"] == "bruno+ida")
        seen, before = chat["messages"], chat["messages"][0]["id"]
        while more := picture.older(self.life, "bruno+ida", before):
            seen, before = more + seen, more[0]["id"]
        self.assertEqual([one["say"] for one in seen][-95:], [f"line {n}" for n in range(95)])
        self.assertEqual(picture.older(self.life, "no such chat"), [])

    def test_groups_that_were_closed_long_ago_are_gone_from_the_page(self):
        self.begin()
        for n in range(30):
            self.change("INSERT INTO chat VALUES(?,?,?,?)", f"g{100 + n}", f"Old {n}", n, 1000 + n)
        chats = [one["name"] for one in picture.picture(self.life)["chats"]]
        self.assertEqual([name for name in chats if name and "Old" in name], [f"Old {n}" for n in range(29, 24, -1)])
        self.assertIn("Night Shift", chats)

    def test_the_day_of_everything_that_was_said(self):
        """A pause moves the story's clock against the real one, so the page can't work the day out from "at"."""
        self.begin()
        self.quiet()
        self.turn(13.5 * HOUR)  # 09:00 of the second day
        self.works("ida", {"op": "go", "place": "the kiosk"})
        self.turn(600)
        self.works("ida", {"op": "text", "to": "Bruno", "say": "Up yet?"})
        self.life.pause()
        self.clock.turn(20 * HOUR)
        self.life.go_on()
        whole = picture.picture(self.life)
        self.assertEqual(whole["day"], 2)
        self.assertEqual([one["day"] for one in whole["feed"] if one.get("said") == "Up yet?"], [2])
        said = [one for chat in whole["chats"] for one in chat["messages"] if one["say"] == "Up yet?"]
        self.assertEqual([one["day"] for one in said], [2])

    def test_the_clock_of_the_page_goes_on_by_itself(self):
        self.begin()
        self.quiet()
        whole = picture.picture(self.life)
        self.assertEqual(
            (whole["clock"], whole["day"], whole["night"], whole["zone"]), ("19:30", 1, False, "Europe/Berlin")
        )
        self.assertEqual(whole["clock_ahead"], int(7.5 * HOUR * 1000))


class Asks(Room):
    def setUp(self):
        super().setUp()
        self.begin()
        self.quiet()
        self.app = SimpleNamespace(life=self.life)

    def do(self, do, **more):
        return asks.do(self.app, {"do": do, **more})

    def no(self, do, **more):
        before = self.rows("SELECT * FROM event"), self.rows("SELECT * FROM entry"), self.rows("SELECT * FROM job")
        with self.assertRaises(asks.No) as no:
            self.do(do, **more)
        self.assertEqual(
            (self.rows("SELECT * FROM event"), self.rows("SELECT * FROM entry"), self.rows("SELECT * FROM job")), before
        )
        self.assertTrue(str(no.exception).endswith("."), no.exception)
        return str(no.exception)

    def test_every_ask_about_a_living_world_is_there(self):
        """And the rest of Do belongs to the setup, which registers it itself."""
        self.assertGreaterEqual(
            set(asks.ASKS), {"pause", "go_on", "note", "gift", "job", "pay_job", "send_back", "take_down"}
        )

    def test_a_note(self):
        self.do("note", to="bruno", words="Ida has your key.\nReally.", **{"from": "A friend"})
        self.assertIn(
            'New, 19:30 A note lay there for you, signed "A friend": "Ida has your key. Really."', self.page("bruno")[1]
        )
        self.assertEqual([row["who"] for row in self.rows("SELECT * FROM wake")], ["bruno"])
        self.assertEqual(
            self.rows("SELECT words,said FROM event ORDER BY id DESC LIMIT 1"),
            [{"words": "You left Bruno a note, signed A friend.", "said": "Ida has your key. Really."}],
        )

    def test_a_note_wakes_a_sleeper_and_a_gift_waits(self):
        self.turn(7 * HOUR)
        self.assertEqual({row["activity"] for row in self.rows("SELECT * FROM person")}, {"sleep"})
        self.change("DELETE FROM wake")
        self.do("gift", to="ida", much=5)
        self.do("note", to="lena", words="Wake up")
        self.clock.turn(5)
        self.assertEqual(self.life.tick(), ["lena"])
        self.life.look("lena")
        self.assertNotEqual(self.person("lena")["activity"], "sleep")

    def test_a_gift(self):
        self.do("gift", to="bruno", much=500, words="Buy a new bicycle.")
        self.assertEqual(self.purse("bruno"), 510)
        self.assertIn("You found 500 euros in an envelope.", self.page("bruno")[1])
        for much in (0, -5, 2.5, "5", None, True, 10**9, float("nan"), float("inf")):
            self.no("gift", to="bruno", much=much)
        self.audit()

    def test_a_job_of_the_watcher(self):
        self.do("job", what="Write a song about the lamp", pay=25)
        self.assertIn("J3, pays 25 euros: Write a song about the lamp", self.page("lena")[1])
        self.assertIn("Nobody has taken it", self.no("pay_job", id="J3"))
        self.works("lena", {"op": "take_job", "job": "J3"})
        self.assertIn("still at it", self.no("pay_job", id="J3"))
        self.works("lena", {"op": "hand_in", "job": "J3", "work": "Oh lamp, you lamp, you never blink."})
        shown = next(one for one in picture.picture(self.life)["jobs"] if one["id"] == "J3")
        self.assertEqual(
            (shown["waits_for_you"], shown["work"], shown["from"]), (True, "Oh lamp, you lamp, you never blink.", None)
        )
        self.do("send_back", id="J3", why="It does blink.")
        self.assertIn('"It does blink."', self.page("lena")[1])
        self.works("lena", {"op": "hand_in", "job": "J3", "work": "Oh lamp, you blink, and so do I."})
        self.do("pay_job", id="J3")
        self.assertEqual(self.purse("lena"), 85)
        self.assertIn("already", self.no("pay_job", id="J3"))
        self.assertIn("already", self.no("take_down", id="J3"))
        self.audit()

    def test_stopping_and_going_on_with_dice_too(self):
        self.app.mind = dev.DiceMind()
        self.do("pause")
        self.assertEqual(self.life.why_still(), "you")
        self.do("pause")
        self.do("go_on")
        self.do("go_on")
        self.assertIsNone(self.life.why_still())

    def test_taking_down(self):
        self.works("ida", {"op": "post_job", "what": "Carry the crates in", "pay": 20})
        self.assertIn("belongs to Ida", self.no("take_down", id="J3"))
        self.works("bruno", {"op": "take_job", "job": "J1"})
        self.do("take_down", id="J1")
        self.assertIn("taken off the board", self.page("bruno")[1].replace("was taken down", "taken off the board"))
        self.assertIn("no such job", self.no("take_down", id="J77"))

    def test_bodies_nobody_should_send(self):
        for body in (None, [], "pause", {}, {"do": 5}, {"do": ["pause"]}, {"do": "fly"}, {"do": "__class__"}):
            with self.assertRaises(asks.No):
                asks.do(self.app, body)
        self.no("note", to="nobody", words="x")
        self.no("note", to=["ida"], words="x")
        self.no("note", to="ida", words=5)
        self.no("note", to="ida", words="   \u200b ")
        self.no("note", to="ida", words="x" * 501)
        self.no("job", what="", pay=5)
        self.no("job", what="x" * 201, pay=5)
        self.no("send_back", id={"a": 1}, why="no")
        self.no("send_back", id="J1")
        self.app.life = None
        self.assertIn("No world", str(self.assertRaisesNo("pause")))


    def test_a_new_job_is_seen_by_somebody_who_is_free(self):
        self.life.narrow = self.life.mind.narrow = True
        self.works("lena", {"op": "take_job", "job": "J1"})
        self.quiet()
        for n, who in enumerate(("lena", "bruno", "ida")):
            self.change("UPDATE person SET looked=? WHERE id=?", n, who)
        self.do("job", what="Write a song about the lamp", pay=25)
        self.assertEqual([(row["who"], row["ref"]) for row in self.rows("SELECT * FROM wake")], [("bruno", "J3")])
        self.clock.turn(5)
        self.assertIn("take_job", self.ops("bruno"))
        page = self.page("bruno")[1]
        self.assertIn("take J3, before somebody else does", page)
        self.assertNotIn("J2, pays", page)
    def assertRaisesNo(self, do):
        with self.assertRaises(asks.No) as no:
            self.do(do)
        return no.exception


if __name__ == "__main__":
    unittest.main()
