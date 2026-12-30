"""A mind that throws dice, for people who work on the page or on a world: AW_PRETEND=1 python -m worlds.

No AI, no Docker, no waiting.
"""
from pathlib import Path
import shutil
import threading
import time

from .mind import Thought
from .pretend import Dice, Rooms


class DiceMind:
    """Looks to the engine like mind.Mind. A thought takes a second or two and makes little sense."""

    def __init__(self, seconds: float = 1.5):
        self.dice, self.seconds, self.count, self.over = (
            Dice(seed=int(time.time()), seconds=seconds),
            seconds,
            0,
            threading.Event(),
        )
        self.changed, self.zone = lambda: None, lambda: "UTC"

    def start(self) -> None:
        pass

    def stop(self) -> None:
        self.over.set()

    def people(self, who: list[str]) -> None:
        pass

    def rest(self, on: bool = True) -> None:
        pass

    def think(self, who, look, system, user, shape, urgent=False) -> Thought:
        self.over.wait(self.seconds)
        self.count += 1
        found = self.dice.think(who, look, system, user, shape, urgent)
        return Thought(found.text, found.tokens_in, found.tokens_out, found.seconds, "dice", None)

    def try_out(self, system, user, shape, wait=900, wanted=None) -> Thought:
        return self.think("nobody", "trial", system, user, shape)

    def ai(self) -> dict:
        return {"words": "dice, no AI at all", "state": "fine", "seconds": self.seconds,
                "today": {"thoughts": self.count, "tokens": self.count * 970, "cost": None}}

    def claude(self) -> dict:
        return {"state": "off", "command": "worlds claude"}


class FolderRooms(Rooms):
    """Everybody's room as a plain folder. Commands are written down and not run."""

    def everybody(self) -> list[str]:
        return [room.name for room in self.folder.iterdir()] if self.folder.exists() else []

    def pack(self, who: str, path: Path) -> None:
        shutil.make_archive(str(path).removesuffix(".tar.gz"), "gztar", self.folder / who)
