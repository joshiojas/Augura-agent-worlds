"""Stand-ins for everything outside of the engine: an AI that throws dice, one that reads from a script, rooms in a
folder, and a clock one can turn. For the tests, and for python -m worlds.rehearse.
"""

from dataclasses import dataclass
import json
from pathlib import Path
import random
import shutil
import time


@dataclass
class Thought:
    text: str
    tokens_in: int = 0
    tokens_out: int = 0
    seconds: float = 0.0
    model: str = "pretend"
    cost: float = None


class Trouble(Exception):
    def __init__(self, kind, words="", again_at=None):
        super().__init__(words or kind)
        self.kind, self.words, self.again_at = kind, words, again_at


class RoomTrouble(Exception):
    def __init__(self, words):
        super().__init__(words)
        self.words = words


class Clock:
    """Stands still until somebody turns it."""

    def __init__(self, at=1_767_225_600_000):
        self.at = at

    def __call__(self):
        return self.at

    def turn(self, seconds):
        self.at += int(seconds * 1000)
        return self.at


class Script:
    """Answers from a list, in their order, whoever asks. An answer can be a text, a dict, a list of steps, or
    something to raise."""

    def __init__(self, *answers, seconds=1.0):
        self.answers, self.seconds, self.asked = list(answers), seconds, []

    def think(self, who, look, system, user, shape, urgent=False):
        self.asked.append({"who": who, "look": look, "system": system, "user": user, "shape": shape, "urgent": urgent})
        answer = self.answers.pop(0) if self.answers else [{"op": "rest", "minutes": 60}]
        if isinstance(answer, dict) and who in answer:
            answer = answer[who]
        if isinstance(answer, BaseException):
            raise answer
        if isinstance(answer, list):
            answer = {"feeling": "calm", "thought": "Let's see.", "do": answer}
        return Thought(answer if isinstance(answer, str) else json.dumps(answer), 900, 60, self.seconds, "script")


class Dice:
    """An AI that throws dice, but not blindly: it eats when it's hungry, sleeps at night, works when it can. So a
    rehearsal shows what the prices and hours of a world do to people of ordinary sense. It chooses only from the
    shape of the answer, like a real one.
    """

    LIKES = {
        "say": 30,
        "text": 26,
        "go": 7,
        "rest": 16,
        "remember": 5,
        "give": 2,
        "post_job": 2,
        "make_group": 1,
        "leave_group": 0.2,
        "write_note": 4,
        "read_note": 3,
        "run": 3,
        "take_job": 12,
        "hand_in": 40,
        "pay_job": 30,
        "send_back": 5,
        "work": 34,
        "buy": 3,
        "sleep": 1,
        "take_room": 60,
    }
    WORDS = (
        "tea umbrella rain scooter button kettle window letter price sister street ticket lamp shoe orange cousin"
        " market story secret music mirror ladder Tuesday bread queue wedding cat key roof newspaper"
    ).split()

    def __init__(self, seed=1, seconds=6.0, trouble=0.0):
        self.dice, self.seconds, self.trouble, self.asked = random.Random(seed), seconds, trouble, 0

    def think(self, who, look, system, user, shape, urgent=False):
        self.asked += 1
        if self.trouble and self.dice.random() < self.trouble:
            raise Trouble("slow", "The pretend AI took too long.")
        if "do" not in shape["properties"]:  # no question to somebody who lives in a world
            return Thought(json.dumps(self._fits(shape)), (len(system) + len(user)) // 4, 200, self.seconds, "dice")
        options = shape["properties"]["do"]["items"]["anyOf"]
        chosen, used = [], set()
        for _ in range(self.dice.choice((1, 1, 1, 2, 2, 3))):
            left = [one for one in options if self._op(one) not in used]
            if left:
                step = self.dice.choices(left, [self._weight(self._op(one), user) for one in left])[0]
                used.add(self._op(step))
                chosen.append({name: self._value(name, kind) for name, kind in step["properties"].items()})
        answer = {
            "feeling": self.dice.choice(shape["properties"]["feeling"]["enum"]),
            "thought": self._words(6),
            "do": chosen,
        }
        seconds = self.seconds * self.dice.uniform(0.7, 1.5)
        return Thought(json.dumps(answer), (len(system) + len(user)) // 4, 70, seconds, "dice")

    def _fits(self, shape):
        """Anything at all that has this form."""
        if "enum" in shape:
            return self.dice.choice(shape["enum"])
        if shape["type"] == "object":
            return {name: self._fits(part) for name, part in shape["properties"].items()}
        if shape["type"] == "array":
            least = shape.get("minItems", 0)
            return [self._fits(shape["items"]) for _ in range(self.dice.randint(least, max(least, shape["maxItems"])))]
        if shape["type"] == "integer":
            return self.dice.randint(shape["minimum"], min(shape["maximum"], shape["minimum"] + 60))
        words = "You " + self._words(3 if shape["maxLength"] < 60 else 12)
        return words[4:].capitalize() if shape["maxLength"] < 60 else words + "."

    def _op(self, option):
        return option["properties"]["op"]["enum"][0]

    def _weight(self, op, user):
        energy = int(user.partition("Your energy is ")[2].partition(" ")[0] or 50)
        if op == "buy":
            return 2 if energy > 70 else 14 if energy > 40 else 80
        if op == "sleep":
            return 90 if ", night." in user or energy < 15 else 12
        if op == "rest":
            return 25 if energy < 35 else self.LIKES["rest"]
        return self.LIKES.get(op, 5)

    def _words(self, most=8):
        return " ".join(self.dice.choice(self.WORDS) for _ in range(self.dice.randint(3, most)))

    def _value(self, name, kind):
        if kind["type"] == "integer":
            return self.dice.randint(kind["minimum"], max(kind["minimum"], min(kind["maximum"], 60)))
        if kind["type"] == "array":
            values = kind["items"].get("enum", [self._words()])
            return self.dice.sample(values, min(len(values), self.dice.randint(2, 3)))
        if name == "work":  # a job asks for some lines, not for one
            return "\n".join(self._words() for _ in range(4))
        return self.dice.choice(kind["enum"]) if "enum" in kind else self._words()[: kind["maxLength"]]


@dataclass
class Ran:
    out: str
    code: int = 0
    cut: bool = False
    seconds: float = 0.0


class Rooms:
    """Rooms that are only folders. Commands aren't run, they're written down."""

    def __init__(self, folder):
        self.folder, self.ran, self.broken = Path(folder), [], None

    def _room(self, who):
        if self.broken:
            raise RoomTrouble(self.broken)
        room = self.folder / who
        room.mkdir(parents=True, exist_ok=True)
        return room

    def open_room(self, who):
        self._room(who)

    def files(self, who):
        return [
            {"name": file.name, "bytes": file.stat().st_size, "changed": int(file.stat().st_mtime * 1000)}
            for file in sorted(self._room(who).iterdir())
        ]

    def read(self, who, name):
        file = self._room(who) / name
        if not file.exists():
            raise RoomTrouble(f"There's no file {name}.")
        return file.read_text()

    def write(self, who, name, text):
        (self._room(who) / name).write_text(text)

    def run(self, who, command, seconds=20, ahead=0, zone="UTC"):
        self._room(who)
        self.ran.append((who, command))
        return Ran(f"ran {command}", 0, False, 0.1)

    def close_room(self, who):
        shutil.rmtree(self.folder / who, ignore_errors=True)


def live(life, clock, seconds, mind=None, step=20):
    """Plays a world without threads: turns the clock a little, lets the clock do its part, then whoever may look up
    does. Thinking takes as long as the pretend AI says it did."""
    until = clock() + int(seconds * 1000)
    while clock() < until:
        for who in life.tick():
            before = _last_thought(life, who)
            life.look(who)
            now = _last_thought(life, who)
            clock.turn(now["seconds"] if now and now != before else 0)
        clock.turn(min(step, max(0.001, (until - clock()) / 1000)))
    return life


def _last_thought(life, who):
    with life.store.read() as db:
        return db.execute("SELECT id,seconds FROM look WHERE who=? ORDER BY n DESC LIMIT 1", (who,)).fetchone()


def fresh_clock():
    """A turnable clock that begins at this very moment."""
    return Clock(int(time.time() * 1000))
