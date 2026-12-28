"""All rooms, and what can be done with one.

/rooms/raju/            Raju's room. It belongs to the server, and nobody else can get into /rooms
/rooms/.numbers.json    everybody's number as a Linux user, given once and never to somebody else
/rooms/.new-raju/       a room being put together. It becomes the room in one step, or is thrown away
/rooms/.old-raju/       the room before that step, on its way out
/rooms/.gone-raju/      a closed room that is being deleted
/rooms/.part-...        a single file that is being written
"""

import contextlib
import json
import os
import re
import secrets
import tempfile
import threading
import time
from dataclasses import replace

from .computer import PEOPLE, Person
from .folders import DEEP, FILE, FOLDER, NO_SPACE, Folder, Full, No, Thing, copy, own_path, pack, unpack

NAME = re.compile(r"[a-z][a-z0-9_-]{0,39}")
NOBODY = {"root", "tmp"}
TEXT_MAX, READ_MAX = 200_000, 100_000  # bytes to write at once, letters to read at once
FILES_SHOWN = 300  # in a list
COMMAND_MAX, SECONDS_MAX = 20_000, 120  # letters, seconds
WAIT_MAX = 100  # seconds in line for the computer
NO_ROOM = "You have no room."
FULL = "There is no space left in your room. Delete something first."


class House:
    def __init__(self, path, computer):
        self.path, self.computer, self.limits = path, computer, computer.limits
        self.turns = {}  # one for each room: whoever changes it waits for the one before
        self.seat = threading.Lock()  # one person at a time at the computer
        self.door = threading.Lock()  # held only for the moment in which rooms are swapped, made or looked into
        os.chmod(path, 0o700)
        self._tidy()
        self.numbers = self._numbers()

    # == Rooms ==

    def open_room(self, who):
        with self._turn(who):
            self._person(who)
            with self.door:
                if not self._there(who):
                    os.mkdir(self._at(who), 0o700)

    def close_room(self, who):
        with self._turn(who):
            with self.door:
                if self._there(who):
                    os.rename(self._at(who), self._at(f".gone-{who}"))
            self._delete(f".gone-{who}")

    def everybody(self):
        with self.door:
            return sorted(name for name in os.listdir(self.path) if self._there(name))

    # == Files ==

    def files(self, who):
        """The files in a room, newest first. There are none where there is no room."""
        _checked(who)
        with self.door:
            if not self._there(who):
                return []
            with Folder(self._at(who)) as room:
                found = [thing for thing in room.things()[0] if thing.kind == FILE]
        found.sort(key=lambda thing: thing.changed, reverse=True)
        return [
            {"name": thing.path, "bytes": thing.size, "changed": thing.changed // 10**6}
            for thing in found[:FILES_SHOWN]
        ]

    def read(self, who, name):
        person = _checked(who)
        path = own_path(name, f"/home/{person}")
        with self.door, self._room(who) as room:
            thing = room.look(path)
            if thing is None:
                have = [each.path for each in room.things()[0] if each.kind == FILE]
                yours = (
                    f"You have {', '.join(have[:8])}{' and more' * (len(have) > 8)}."
                    if have
                    else "You have no files yet."
                )
                raise No(f"There is no file called {path} in your room. {yours}")
            if thing.kind == FOLDER:
                raise No(f"{path} is a folder.")
            if thing.kind != FILE:
                raise No(f"{path} is a link. Only real files can be opened here.")
            with room.open(path) as file:
                data = file.read(4 * READ_MAX)
        if b"\0" in data:
            raise No(f"{path} isn't a text.")
        text = data.decode("utf-8", "replace")
        if len(text) > READ_MAX or thing.size > len(data):
            text = f"{text[:READ_MAX]}\n[... that was the beginning. The whole file has {thing.size:,} bytes]"
        return text

    def write(self, who, name, text):
        path = own_path(name, f"/home/{_checked(who)}")
        data = text.encode("utf-8", "replace")
        if len(data) > TEXT_MAX:
            raise No(f"That is too long for one file. {TEXT_MAX:,} letters are the most.")
        with self._turn(who), self._room(who) as room:
            things = {thing.path: thing for thing in room.things()[0]}
            old = things.get(path)
            if old and old.kind == FOLDER:
                raise No(f"{path} is a folder. A file needs another name.")
            parts = path.split("/")
            above = ["/".join(parts[:deep]) for deep in range(1, min(len(parts), DEEP))]
            for folder in above:
                if folder in things and things[folder].kind != FOLDER:
                    raise No(f"{folder} isn't a folder, so nothing can be put into it.")
            missing = [folder for folder in above if folder not in things]
            new = Thing(path, FILE, old.mode if old else 0o600, len(data), time.time_ns())
            size = sum(thing.weight for thing in things.values()) - (old.weight if old else 0) + new.weight
            if size > self.limits.size or len(things) + len(missing) + (old is None) > self.limits.things:
                raise Full(FULL)
            with Folder(
                self.path
            ) as rooms:  # it is written next to the rooms, so the old one stays whole until the new one is
                part = f".part-{secrets.token_hex(8)}"
                try:
                    rooms.make_file(replace(new, path=part), [data], lasting=True)
                    with self.door:
                        for folder in missing:
                            room.make_folder(folder)
                        room.take_in(path, rooms, part)
                finally:
                    with contextlib.suppress(FileNotFoundError):
                        os.unlink(self._at(part))

    # == The computer ==

    def run(self, who, command, seconds, wanted, ahead=0, zone="UTC"):
        if not command.strip():
            raise No("There was no command.")
        if len(command) > COMMAND_MAX:
            raise No("That command is too long. Write it into a file first and then run the file.")
        if "\0" in command:
            raise No("A command can't have an empty letter in it.")
        person = self._person(who)
        with self._turn(who), self._room(who) as room, _held(self.seat):
            return self.computer.run(
                person,
                room,
                command,
                min(max(seconds, 1), SECONDS_MAX),
                lambda home: self._keep(who, home, room),
                wanted,
                ahead,
                zone,
            )

    def _keep(self, who, home, room):
        """What the person's home looks like now becomes the room. Until the last step the old room stays as it was."""
        with self._new(who) as new:
            left = copy(home, new, self.limits, before=room, lasting=True)
        self._swap(who)
        return left

    # == Copies ==

    def pack(self, who):
        """An opened file with everything in a room. It has no name and is gone as soon as it is closed."""
        file = tempfile.TemporaryFile(dir=self.path)
        try:
            with self._turn(who), self._room(who) as room:
                pack(room, file)
            return file
        except BaseException:
            file.close()
            raise

    def unpack(self, who, file):
        """Makes a room from a copy. What was in it before is gone, unless the copy is no good: then nothing changes."""
        with self._turn(who):
            self._person(who)
            with self._new(who) as new:
                unpack(file, new, self.limits)
            self._swap(who)

    # == Inside ==

    def _at(self, name):
        return os.path.join(self.path, name)

    def _there(self, who):
        return bool(NAME.fullmatch(who)) and os.path.isdir(self._at(who))

    def _room(self, who):
        try:
            return Folder(self._at(_checked(who)))
        except FileNotFoundError:
            raise No(NO_ROOM) from None

    def _turn(self, who):
        return _held(self.turns.setdefault(_checked(who), threading.Lock()))

    def _person(self, who):
        with self.door:
            if _checked(who) not in self.numbers:
                number = max(self.numbers.values(), default=PEOPLE.start) + 1
                if number not in PEOPLE:
                    raise No("There are no more rooms.")
                self._write_numbers(self.numbers | {who: number})
                self.numbers[who] = number
            return Person(who, self.numbers[who])

    def _numbers(self):
        with contextlib.suppress(FileNotFoundError), open(self._at(".numbers.json"), encoding="utf-8") as file:
            return {name: int(number) for name, number in json.load(file).items()}
        return {}

    def _write_numbers(self, numbers):
        with open(self._at(".numbers.json.new"), "w", encoding="utf-8") as file:
            json.dump(numbers, file)
            file.flush()
            os.fsync(file.fileno())
        os.replace(self._at(".numbers.json.new"), self._at(".numbers.json"))

    @contextlib.contextmanager
    def _new(self, who):
        """An empty folder in which a room is put together. If that goes wrong nothing of it stays."""
        name = f".new-{who}"
        self._delete(name)
        os.mkdir(self._at(name), 0o700)
        try:
            with Folder(self._at(name)) as new:
                yield new
        except BaseException:
            self._delete(name)
            raise

    def _swap(self, who):
        with self.door:
            if self._there(who):
                os.rename(self._at(who), self._at(f".old-{who}"))
            os.rename(self._at(f".new-{who}"), self._at(who))
            with Folder(self.path) as rooms:
                os.fsync(rooms.fd)
        self._delete(f".old-{who}")

    def _delete(self, name):
        with contextlib.suppress(FileNotFoundError):
            with Folder(self._at(name)) as folder:
                folder.empty()
            os.rmdir(self._at(name))

    def _tidy(self):
        """After the light went out in the middle of something: a room between its old and its new self is the old one
        again."""
        for name in os.listdir(self.path):
            who = name.removeprefix(".old-")
            if name != who and NAME.fullmatch(who) and not self._there(who):
                os.rename(self._at(name), self._at(who))
        for name in os.listdir(self.path):
            if name.startswith((".old-", ".new-", ".gone-")):
                self._delete(name)
            elif name.startswith(".part-"):
                os.unlink(self._at(name))


def _checked(who):
    if not isinstance(who, str) or not NAME.fullmatch(who) or who in NOBODY:
        raise No("There is nobody with that name.")
    return who


@contextlib.contextmanager
def _held(lock):
    if not lock.acquire(timeout=WAIT_MAX):
        raise No("The computer was busy for too long. Try again a little later.")
    try:
        yield
    finally:
        lock.release()


def is_full(error):
    return isinstance(error, OSError) and error.errno in NO_SPACE
