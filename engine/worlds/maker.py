"""Makes a world by talking. Somebody says what they want, the AI asks back and writes, and the engine builds the folder.

What is asked and how an answer becomes a part of a world is in draft.py. This file keeps the talk, does one thing after
the other, waits for an AI that is busy, and puts the finished world on the list.

Everything that is known stands in making.json: what was said, the draft, and what is still to be done. A thing is taken
off that list in the same write that puts its result into the draft, so after a restart it goes on where it was.
"""

from collections.abc import Callable
from contextlib import contextmanager
import copy
import json
from pathlib import Path
import random
import secrets
import shutil
import threading
import time

from . import asks, draft, log, where, world
from .draft import Unusable
from .mind import Trouble
from .store import NO_ROOM, no_room
from .steps import cut
from .web import write_private

VERSION = 1                     # of making.json and draft.json
TRIES = 3                       # answers until something else has to do
QUESTIONS = {True: 1, False: 2}  # how much is asked back before it's written, with a small AI and with a large one
OURS = ("Nice. Who else lives there?", "And what went wrong there last week?")  # when the AI has asked nothing
THREADS = {True: 2, False: 3}
WORDS, UNHEARD, TALK = 1000, 5, 80  # letters of one message, messages nobody has read yet, messages that are kept
HEARD, HEARD_LETTERS = 10, 400  # how much of the talk the AI is reminded of. What it hasn't read yet comes whole
FAULTS, BREATH = 3, 3           # how often an AI may break down on one question, and the seconds until it's asked again
LOOK_FOR_ROOM = 20              # seconds, when the disk is full
MOST_WORLDS = 50
SMALL = (
    "A small AI writes simple worlds and mixes things up now and then. A larger model, or a key from an AI company, "
    "writes much better ones. The world then works with any AI."
)
HELLO = (
    "What kind of place should it be? One sentence is enough, like: a night train where the cook is hiding something. "
    "I ask back once or twice, and then I write it."
)


class _Old(Exception):
    """Nobody waits for this any more."""


class Stuck(Exception):
    """It can't go on by itself. The words say what to do."""


class Maker:
    """missing: what stands in the way of thinking, in words, or None. patience: how many seconds a Trouble is worth
    waiting for. taken: is there a world by this id that isn't one of ours. kept: called when the list of worlds is
    another one."""

    def __init__(
        self,
        folder: Path,
        mind,
        *,
        missing: Callable[[], str | None] = lambda: None,
        patience: Callable[[Trouble], float] = lambda trouble: 0,
        taken: Callable[[str], bool] = lambda id: False,
        changed: Callable[[], None] = lambda: None,
        kept: Callable[[], None] = lambda: None,
    ):
        self.own, self.file, self.mind = Path(folder) / "worlds", Path(folder) / "making.json", mind
        self.missing, self.patience, self.taken, self.changed, self.kept = missing, patience, taken, changed, kept
        self.lock = threading.RLock()
        self.now: dict | None = None  # what stands in making.json
        self.number, self.busy, self.resting = 0, False, False  # the run that counts. All others are too late
        self.words = ""
        self.over = threading.Event()

    # == what the page sees ==

    def state(self) -> dict | None:
        with self.lock:
            now = self.now
            if not now:
                return None
            left = [item for item in now["todo"] if item["do"] != "end"]
            return {
                "talk": [{"id": one["id"], "who": one["who"], "say": one["say"]} for one in now["talk"]],
                "state": "stuck" if now["stuck"] else "busy" if self.busy else "waiting",
                "words": now["stuck"] or (self.words if self.busy else ""),
                "done": now["done"],
                "of": now["done"] + len(left),
                "draft": draft.view(now["draft"]) | {"id": now["id"]} if now["id"] else None,
                "begun": self._begun(),
                "ready": self._ready(),
                "undo": bool(now["before"]) and not self.busy,
                "saved": now["saved"],
            } | ({"hint": SMALL} if now["small"] else {})

    def _begun(self) -> bool:
        return bool(self.now["draft"]["title"] or any(item["do"] == "place" for item in self.now["todo"]))

    def _whole(self) -> bool:
        """Is everything written, also the shop and the secrets?"""
        return draft.written(self.now["draft"]) and all(item["do"] in ("listen", "end") for item in self.now["todo"])

    def _ready(self) -> bool:
        return not self.busy and self._whole() and not self.now["wrong"]

    def cards(self) -> list[dict]:
        """The worlds somebody has made here, as they stand on the list."""
        return [
            card | {"mine": True} | ({"can_change": True} if (self.own / card["id"] / "draft.json").is_file() else {})
            for card in world.cards(self.own)
        ]

    def folder_of(self, id: str) -> Path | None:
        """The folder of a world somebody has made here."""
        return self.own / id if world.WORLD_ID.fullmatch(id) and (self.own / id).is_dir() else None

    # == what the page can ask for ==

    def open(self, id: str | None = None) -> str | None:
        """Begins a talk, or goes on with the one there is, or with a world that was made here."""
        if words := self.missing():
            raise asks.No(words)
        small = self._small()
        with self.lock:
            if self.now:
                if id and id != self.now["id"]:
                    raise asks.No("There is another world you are still making. Keep that one or throw it away first.")
                if small != self.now["small"]:  # another AI was chosen in the meantime
                    with self._all_or_nothing():
                        self.now["small"] = small
                return None
            if not id and len(self.cards()) >= MOST_WORLDS:
                raise asks.No(f"You have {MOST_WORLDS} worlds of your own already. Delete one you don't need any more.")
            now = _fresh() | {"small": small}
            now["draft"]["letters"] = "".join(random.sample("ABDEFGHIJKLMNOPRSTUVWZ", draft.MOST_PEOPLE))
            if id:
                old = self._read((self.folder_of(id) or self.own / "none") / "draft.json")
                if not old:
                    raise asks.No("This one can't be changed by talking. Its files can be changed by hand.")
                now |= {"talk": old["talk"], "draft": old["draft"], "id": id, "saved": True, "next": old["next"]}
            with self._all_or_nothing():
                self.now = now
                self._say(f"Here is {now['draft']['title']} again. What should be different?" if id else HELLO)
                now["heard"] = now["next"] - 1
        return None

    def say(self, words: str) -> None:
        with self.lock:
            now = self._making()
            if sum(one["who"] == "you" and one["id"] > now["heard"] for one in now["talk"]) >= UNHEARD:
                raise asks.No("One moment, please. I'm still reading what you wrote before.")
            with self._all_or_nothing():
                self._say(words, "you")
                if not now["draft"]["people"]:
                    draft.add_to_brief(now["draft"], words)
                underway = now["todo"][:1] if self.busy else []
                now["todo"] = underway + self._read_first([*now["todo"][len(underway):], {"do": "listen"}])
                now["stuck"] = None
            self._go()

    def _read_first(self, todo: list[dict]) -> list[dict]:
        """Whoever says something shouldn't wait until everything else is written. Only the place comes before that."""
        if not any(item["do"] == "listen" for item in todo):
            return todo
        rest = [item for item in todo if item["do"] != "listen"]
        at = 1 if rest and rest[0]["do"] == "place" and not self.now["draft"]["title"] else 0
        return [*rest[:at], {"do": "listen"}, *rest[at:]]

    def write(self) -> None:
        """No more questions."""
        with self.lock:
            now = self._making()
            if self._begun():
                raise asks.No("I'm writing it already.")
            with self._all_or_nothing():
                now["todo"], now["stuck"], now["heard"] = _whole_world(), None, now["next"] - 1
                self._say("Then I'll begin. It takes a while, and you see everybody as soon as I have them.")
            self._leave_it()  # an answer that is still on its way would only ask something else
            self._go()

    def try_again(self) -> None:
        with self.lock:
            now = self._making()
            with self._all_or_nothing():
                now["stuck"] = None
            self._go()

    def undo(self) -> str:
        with self.lock:
            now = self._making()
            self._idle()
            if not now["before"]:
                raise asks.No("There is nothing to take back.")
            again = now["draft"] if self._whole() else None  # half a change can't be brought back
            with self._all_or_nothing():
                now["draft"], now["before"] = now["before"], again
                now["todo"], now["stuck"], now["news"], now["failed"], now["done"] = [], None, [], [], 0
                self._say("Fine, it is as it was before." + (" Undo once more brings the change back." if again else ""))
                now["heard"] = now["next"] - 1
        return "Taken back."

    def keep(self) -> str:
        """The draft becomes a folder, and stands on the list with the others."""
        with self.lock:
            now = self._making()
            self._idle()
            if not self._ready():
                raise asks.No(" ".join(["This isn't a whole world yet.", *now["wrong"][:3]]))
            self._write_folder(now)
            title = now["draft"]["title"]
            self._forget()
        self.kept()
        log(f"{title} is a world now")
        return f"{title} is on the list."

    def drop(self) -> str:
        with self.lock:
            now = self._making()
            self._leave_it()
            words = f"{now['draft']['title']} stays as it was." if now["saved"] else "It's gone."
            self._forget()
        return words

    def delete(self, id: str) -> str:
        with self.lock:
            folder = self.folder_of(id)
            if not folder:
                raise asks.No("Only a world you have made here can be deleted.")
            if self.now and self.now["id"] == id:
                raise asks.No("You are just changing this one. Keep it or throw the changes away first.")
            title = world.card(folder)["title"]
            gone = self.own / f".gone-{secrets.token_hex(4)}"
            folder.rename(gone)
            shutil.rmtree(gone, ignore_errors=True)
        self.kept()
        log("A world that was made here is deleted")
        return f"{title} is deleted."

    def _making(self) -> dict:
        if not self.now:
            raise asks.No("No world is being made right now. Begin a new one.")
        return self.now

    def _idle(self) -> None:
        if self.busy:
            raise asks.No("One moment, I'm still writing.")

    # == the program begins, ends, and a world lives ==

    def start(self, resting: bool = False) -> None:
        """Goes on with what a restart broke off. resting: a world lives, so its people need the AI."""
        with self.lock:
            self.resting = resting
            self._tidy_up()
            self.now = self._read(self.file)
            if self.now:  # beginning once more is the best way to try again
                self.now["stuck"] = None
            self._go()

    def rest(self) -> None:
        """Whatever is being thought about is broken off, because the people need the AI now."""
        with self.lock:
            self.resting = True
            self._leave_it()

    def wake(self) -> None:
        with self.lock:
            self.resting = False
            self._go()

    def stop(self) -> None:
        self.over.set()

    # == the talk and the file ==

    def _say(self, words: str, who: str = "maker") -> None:
        now = self.now
        now["talk"] = [*now["talk"], {"id": now["next"], "who": who, "say": words}][-TALK:]
        now["next"] += 1

    @contextmanager
    def _all_or_nothing(self):
        """What somebody asked for is done and saved, or with a full disk it's as if they hadn't asked."""
        old, kept = self.now, copy.deepcopy(self.now)
        try:
            yield
            self._save()
        except BaseException:
            if old is not None:
                old.clear()
                old.update(kept)
            self.now = old
            raise

    def _save(self) -> None:
        now = self.now
        now["wrong"] = world.build("draft", draft.texts(now["draft"]))[1] if draft.written(now["draft"]) else []
        write_private(self.file, json.dumps(now, ensure_ascii=False))
        self.changed()

    def _forget(self) -> None:
        self.now = None
        self.file.unlink(missing_ok=True)
        self.changed()

    @staticmethod
    def _read(file: Path) -> dict | None:
        """What was kept, or None. A file that can't be read is put aside and stops nobody."""
        try:
            kept = json.loads(file.read_text(encoding="utf-8"))
            if kept["v"] != VERSION:
                raise ValueError
            draft.texts(kept["draft"]) if draft.written(kept["draft"]) else draft.view(kept["draft"])
            return _fresh() | {key: kept[key] for key in _fresh() if key in kept}
        except FileNotFoundError:
            return None
        except (ValueError, KeyError, TypeError, AttributeError, IndexError):
            log(f"{file.name} of the world that was being made can't be read, so it's put aside")
            file.rename(file.with_name(f"{file.name}.broken-{int(time.time())}"))
            return None

    def _write_folder(self, now: dict) -> None:
        """All of the new folder or the old one."""
        id, source = now["id"], draft.texts(now["draft"])
        new, old = self.own / f".new-{id}", self.own / f".old-{id}"
        shutil.rmtree(new, ignore_errors=True)
        new.mkdir(mode=0o700, parents=True)
        for name in ("world.yaml", "world.md"):
            write_private(new / name, source[name])
        (new / "people").mkdir(mode=0o700)
        for who, files in source["people"].items():
            (new / "people" / who).mkdir(mode=0o700)
            for name, text in files.items():
                write_private(new / "people" / who / name, text)
        kept = {"v": VERSION, "talk": now["talk"], "draft": now["draft"], "next": now["next"]}
        write_private(new / "draft.json", json.dumps(kept, ensure_ascii=False))
        found, problems = world.build(id, world.gather(new)[0])
        if not found:
            log(f"A finished world doesn't fit: {' '.join(problems[:3])}")
            raise asks.No(f"This doesn't fit together yet, so it isn't kept. {' '.join(problems[:3])}")
        if (self.own / id).exists():
            (self.own / id).rename(old)
        new.rename(self.own / id)
        shutil.rmtree(old, ignore_errors=True)

    def _tidy_up(self) -> None:
        """What the program left behind when it was stopped in the middle of keeping or deleting a world."""
        for left in self.own.glob(".*-*"):
            kind, _, id = left.name.partition("-")
            if kind == ".old" and not (self.own / id).exists():
                left.rename(self.own / id)
            elif kind in (".old", ".new", ".gone"):
                shutil.rmtree(left, ignore_errors=True)

    def _new_id(self, title: str) -> str:
        begin = draft.new_id(title, (), "world")
        while True:
            id = f"{begin}-{secrets.token_hex(2)}"
            if not self.taken(id) and not (self.own / id).exists():
                return id

    # == one thing after the other ==

    def _small(self) -> bool:
        try:
            return bool(getattr(self.mind, "narrow", False))
        except Exception:  # an Ollama that doesn't answer right now
            return False

    def _go(self) -> None:
        now = self.now
        if self.busy or self.resting or self.over.is_set() or not now or now["stuck"] or not now["todo"]:
            return
        self.number, self.busy, self.words = self.number + 1, True, self._doing(now["todo"][0])
        threading.Thread(target=self._work, args=(self.number,), name="maker", daemon=True).start()
        self.changed()

    def _leave_it(self) -> None:
        """Whoever is still thinking about it does so for nothing."""
        self.number, self.busy = self.number + 1, False

    def _counts(self, number: int) -> None:
        if self.number != number or self.over.is_set():
            raise _Old

    def _work(self, number: int) -> None:
        try:
            small = self._small()
            while item := self._next(number, small):
                self._do(item, number)
        except _Old:
            pass
        except Stuck as stuck:
            self._stop_here(number, str(stuck))
        except Exception as error:
            log(f"Writing a world broke: {where(error)}")
            words = f"Something broke in here while I was writing ({where(error)}). Try again."
            self._stop_here(number, NO_ROOM if no_room(error) else words)
            if no_room(error):
                self._wait_for_room(number)

    def _wait_for_room(self, number: int) -> None:
        """The page says that it goes on by itself as soon as there is room."""
        while not self.over.wait(LOOK_FOR_ROOM):
            with self.lock:
                if self.number != number or not self.now or self.now["stuck"] != NO_ROOM:
                    return
                try:
                    with self._all_or_nothing():
                        self.now["stuck"] = None
                except OSError:
                    continue
                return self._go()

    def _next(self, number: int, small: bool) -> dict | None:
        with self.lock:
            self._counts(number)
            self.now["small"] = small
            if self.now["todo"]:
                item = self.now["todo"][0]
                self.words = self._doing(item)
                self.changed()
                return item
            self.busy, self.now["done"] = False, 0
            self._save()
            return None

    def _stop_here(self, number: int, words: str) -> None:
        with self.lock:
            if self.number != number or self.over.is_set():
                return
            self.busy, self.now["stuck"] = False, words
            try:
                self._save()
            except OSError:  # the disk is full, and that's what the words say
                self.changed()

    def _doing(self, item: dict) -> str:
        who = draft.person(self.now["draft"], item["who"]) if item.get("who") else None
        return {
            "listen": "Reading what you wrote",
            "place": "Making up the place",
            "cast": "Thinking about who lives there",
            "person": f"Writing {who['name'] if who else 'somebody'}",
            "somebody_new": "Thinking up somebody new",
            "meet": f"Telling the others about {who['name'] if who else 'somebody'}",
            "goods": "Filling the shop and the notice board",
            "thread": "Hiding a secret",
            "end": "Reading it all once more",
        }[item["do"]]

    def _do(self, item: dict, number: int) -> None:
        """One thing on the list. The AI is asked up to three times, each time with what was wrong before."""
        if item["do"] == "end":
            return self._end(item, number)
        with self.lock:
            self._counts(number)
            if item.get("who") and not draft.person(self.now["draft"], item["who"]):  # has moved out in the meantime
                return self._done(item, number, self.now["draft"], [])
        again = ""
        for left in reversed(range(TRIES)):
            with self.lock:
                self._counts(number)
                new, said = copy.deepcopy(self.now["draft"]), self._heard()
                small, upto = self.now["small"], self.now["next"] - 1
                questions = 0 if self._begun() else max(0, QUESTIONS[small] - self.now["asked"])
                writing = len(self.now["todo"]) > 1
            if item["do"] != "listen":
                question, shape = draft.ask(new, item, small)
            elif new["title"]:
                question, shape = draft.change(new, said, writing)
            else:
                question, shape = draft.talk(new, said, questions, small)
            try:
                answer = draft.read(self._ask(item, question + again, shape, number))
                if item["do"] == "listen":
                    return self._heard_it(item, number, new, answer, upto, questions)
                return self._done(item, number, new, draft.take(new, item, answer, last=not left))
            except Unusable as no:
                again = f"\n\nYour last answer couldn't be used. {no} Answer once more and get this right."
        self._give_up(item, number)

    def _ask(self, item: dict, question: str, shape: dict, number: int) -> str:
        """One question. Waits for an AI that is busy or was closed, as long as that's worth it."""
        first = openclaw = None  # when the trouble began, and when OpenClaw was the last reason for it
        faults = 0
        while True:
            with self.lock:
                self._counts(number)
                self.words = self._doing(item)
            self.changed()
            try:
                return self.mind.try_out(
                    draft.SYSTEM, question, shape, wait=2,
                    wanted=lambda: self.number == number and not self.over.is_set(),
                ).text
            except Trouble as trouble:
                with self.lock:
                    self._counts(number)  # when the program ends, that's no reason to be stuck
                    self.words = trouble.words
                if trouble.kind in ("too_long", "refused"):
                    raise Unusable("It broke off or was turned down. Keep it short and harmless.") from None
                if trouble.kind == "limit":  # its words are about the people of a living world
                    raise Stuck(f"{trouble.words.partition('. ')[0]}. Try again after midnight.") from None
                now = time.monotonic()
                first, faults = first or now, faults + (trouble.kind == "fault")
                since = first if "OpenClaw" in trouble.words else openclaw or first
                openclaw = now if "OpenClaw" in trouble.words else openclaw
                if faults >= FAULTS or trouble.kind != "fault" and now - since >= self.patience(trouble):
                    log(f"Writing a world stops for now: {trouble.words}")
                    raise Stuck(trouble.words) from None
                self.changed()
                self.over.wait(BREATH)

    def _heard(self) -> str:
        """The end of the talk, as the AI gets to read it."""
        names = {"you": "they", "maker": "maker"}
        return "\n".join(
            f"{names[one['who']]}: {one['say'] if one['id'] > self.now['heard'] else cut(one['say'], HEARD_LETTERS)}"
            for one in self.now["talk"][-HEARD:]
        )

    def _done(self, item: dict, number: int, new: dict, more: list[dict]) -> None:
        """The result and the shorter list are one write."""
        with self.lock:
            self._counts(number)
            now, first = self.now, item["do"] == "place" and not self.now["id"]
            now["draft"], now["todo"] = new, [*more, *now["todo"][1:]]
            now["done"] += item["do"] not in ("listen", "end")
            if first:
                now["id"] = self._new_id(new["title"])
            if item["do"] == "cast":
                now["todo"][:0] = [
                    *({"do": "person", "who": one["id"]} for one in new["people"]),
                    {"do": "goods"},
                    *({"do": "thread"} for _ in range(THREADS[now["small"]])),
                ]
                listed = " ".join(f"{one['name']}, {one['age']}: {one['role']}." for one in new["people"])
                self._say(f"This is {new['title']}, and these people live there. {listed} I write them one by one now. "
                          "You can say at any time what you'd like to be different.")
            elif item.get("wish") and not item.get("gone"):
                who = draft.person(new, item["who"]) if item.get("who") else None
                now["news"] += {
                    "person": [f"{who['name']} is different now."] if who else [],
                    "somebody_new": [f"{new['people'][-1]['name']} has moved in."],
                    "place": ["The place is different now."],
                    "goods": ["The shop and the notice board are different now."],
                    "thread": [] if item.get("new") else ["There is another secret now."],
                }.get(item["do"], [])
            now["todo"] = self._read_first(now["todo"])
            self._save()

    def _heard_it(self, item: dict, number: int, new: dict, answer: dict, upto: int, questions: int) -> None:
        """What the AI made of the last messages."""
        say = draft.words(answer, "say", 500)
        if questions and "?" in say:  # one at a time, however many it has
            say = say[: say.index("?") + 1]
        with self.lock:
            self._counts(number)
            now = self.now
            unread = " ".join(one["say"] for one in now["talk"] if one["who"] == "you" and now["heard"] < one["id"] <= upto)
            now["heard"] = upto
            self._say(say)
            more, begun = [], self._begun()
            if not begun:
                if draft.choice(answer, "ready", ("yes", "no"), "no") == "yes" or not questions:
                    more = _whole_world()
                else:
                    if "?" not in say:  # a small AI likes to dream along, and nobody knows what to answer to that
                        now["talk"][-1]["say"] = OURS[now["asked"] % len(OURS)]
                    now["asked"] += 1
            elif wanted := draft.changes(new, answer, unread):
                if self._whole():  # what is only half written is nothing one would want to have back
                    now["before"] = copy.deepcopy(new)
                more = self._change(new, wanted)
            if more or begun and now["news"]:
                now["todo"] = [one for one in now["todo"] if one["do"] != "end"] + [{"do": "end"}]
                more = [one for one in more if one["do"] != "end"]
            self._done(item, number, new, more)

    def _change(self, new: dict, wanted: list[tuple]) -> list[dict]:
        """What has to be done for these wishes. Who leaves is gone at once, that needs no AI."""
        now, more = self.now, []
        coming = sum(item["do"] == "somebody_new" for item in now["todo"])
        for what, who, wish in wanted:
            if what == "remove_person":
                if len(new["people"]) <= draft.FEWEST:
                    now["failed"].append("Two people is the fewest a world can have, so nobody else can leave.")
                elif draft.person(new, who):
                    now["news"].append(f"{draft.person(new, who)['name']} has moved out.")
                    now["todo"] = [one for one in now["todo"] if one.get("who") != who]
                    more += draft.remove(new, who)
            elif what == "add_person":
                if len(new["people"]) + coming >= draft.MOST_PEOPLE:
                    now["failed"].append(f"There are {draft.MOST_PEOPLE} people already. More only get in each other's way.")
                else:
                    coming += 1
                    more.append({"do": "somebody_new", "wish": wish})
            elif what == "change_person":
                now["todo"] = [one for one in now["todo"] if one["do"] != "person" or one["who"] != who]
                more.append({"do": "person", "who": who, "wish": wish})
            else:
                more.append(
                    {
                        "do": {"change_place": "place", "change_shop_and_jobs": "goods", "change_secrets": "thread"}[what],
                        "wish": wish,
                    }
                )
        return more or [{"do": "end"}]

    def _give_up(self, item: dict, number: int) -> None:
        """Three answers nobody could use. A small part of a world can be left as it is, the place and its people can't."""
        with self.lock:
            self._counts(number)
            now, new = self.now, copy.deepcopy(self.now["draft"])
            if item["do"] == "listen":
                now["heard"] = max((one["id"] for one in now["talk"] if one["who"] == "you"), default=0)
                self._say("I didn't get that. Can you say it once more, in other words?" if new["title"] or now["asked"]
                          else "I couldn't make anything of that. Say it in other words, or let me begin.")
            elif item["do"] == "somebody_new":
                now["failed"].append(
                    "I couldn't make up somebody new who fits. Everybody has to be 18 or older and needs a name of their own."
                )
            elif item["do"] == "place" and item.get("wish"):
                now["failed"].append("I couldn't change the place. Say it in other words.")
            elif draft.makeshift(new, item):
                who = draft.person(new, item["who"]) if item.get("who") else None
                if item["do"] == "person":
                    now["failed"].append(f"I couldn't get {who['name']} right. Tell me more about them.")
                elif item["do"] == "goods" and item.get("wish"):
                    now["failed"].append("I couldn't change the shop and the notice board. Say it in other words.")
                elif item["do"] == "thread" and item.get("wish") and not item.get("new"):
                    now["failed"].append("I couldn't get that secret right. Tell me who knows what.")
            else:
                raise Stuck(
                    "The AI has answered three times, but never in a form that could become a world. Try again. "
                    "If that doesn't help, choose a larger model."
                )
            log(f"The AI couldn't do this for a new world: {item['do']}")
            self._done({"do": item["do"]}, number, new, [])  # without the wish, because nothing has come of it

    def _end(self, item: dict, number: int) -> None:
        """Says what has become of it. By the way it is made it fits, and here the engine looks once more."""
        with self.lock:
            self._counts(number)
            now = self.now
            failed = list(dict.fromkeys(now["failed"]))
            if now["wrong"]:
                log(f"A new world doesn't fit: {' '.join(now['wrong'][:3])}")
                self._say(f"Something doesn't fit together, and I can't put it right alone. {' '.join(now['wrong'][:3])}")
            elif now["told"]:
                self._say(" ".join([*dict.fromkeys(now["news"]), *failed]) or "That's all as it should be.")
            else:
                who = [one["name"] for one in now["draft"]["people"]]
                self._say(" ".join([
                    f"{now['draft']['title']} is ready. {', '.join(who[:-1])} and {who[-1]} each have something to hide.",
                    *failed,
                    "Tell me what you'd like to be different, or keep it."]))
                now["told"] = True
            now["news"], now["failed"] = [], []
            self._done(item, number, now["draft"], [])


def _whole_world() -> list[dict]:
    return [{"do": "place"}, {"do": "cast"}, {"do": "end"}]


def _fresh() -> dict:
    return {
        "v": VERSION,
        "talk": [],  # {"id", "who": "you" or "maker", "say"}
        "next": 1,  # the number of the next message
        "heard": 0,  # and of the last one the AI has read
        "asked": 0,  # how often it has asked back
        "draft": draft.fresh(),
        "before": None,  # the draft before the last change
        "todo": [],  # what is still to be done. The first one is on its way
        "done": 0,
        "news": [],  # what has changed since the last time it was said
        "failed": [],
        "told": False,  # has it been said that the world is ready
        "wrong": [],  # what world.build() says about the draft
        "stuck": None,  # why it doesn't go on
        "small": False,
        "id": None,  # the name of the folder, as soon as there is a title
        "saved": False,  # is it on the list already
    }


# == what the page can ask for ==


@asks.ask("make_world")
def make_world(app, body):
    id = body.get("world")
    if id is not None and not isinstance(id, str):
        raise asks.No("There is no such world.")
    return app.maker.open(id)


@asks.ask("make_say")
def make_say(app, body):
    app.maker.say(asks._words(body, "words", WORDS))


@asks.ask("make_write")
def make_write(app, body):
    app.maker.write()


@asks.ask("make_again")
def make_again(app, body):
    app.maker.try_again()


@asks.ask("make_undo")
def make_undo(app, body):
    return app.maker.undo()


@asks.ask("make_keep")
def make_keep(app, body):
    return app.maker.keep()


@asks.ask("make_drop")
def make_drop(app, body):
    if body.get("sure") is not True:
        raise asks.No("This throws away what isn't kept yet, so it needs sure: true.")
    return app.maker.drop()


@asks.ask("delete_world")
def delete_world(app, body):
    id = body.get("world")
    if body.get("sure") is not True or not isinstance(id, str):
        raise asks.No("This deletes a world you have made, so it needs its name and sure: true.")
    return app.maker.delete(id)
