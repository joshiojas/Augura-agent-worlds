"""The socket the engine talks to.

One connection, one question. It is a line of JSON, followed by as many bytes as its "bytes" says, and so is the answer:

    {"do": "write", "who": "raju", "name": "diary.md", "bytes": 5}\\nhello
    {"ok": true, "bytes": 0}\\n

An answer without "ok" has "words" that can be shown to the person. "kind" is "no" if the person asked for something
that can't be, and "fault" if something here is broken.
"""

import contextlib
import json
import os
import shutil
import socket
import struct
import sys
import tempfile
import threading
import traceback

from . import computer
from .computer import Broken
from .folders import CHUNK, No
from .house import FULL, TEXT_MAX, is_full

ROOMS, SOCKET = "/rooms", "/wire/rooms.sock"
ENGINE = 1000  # the engine's number as a Linux user, and as a group
LINE_MAX, BODY_MAX = 256 * 1024, 80 * 1024**2
AT_ONCE = 48  # questions
PATIENCE = 60  # seconds for a question to arrive or an answer to be taken
VERSION = os.environ.get("AW_VERSION", "dev")


class Question:
    """One connection of the engine."""

    def __init__(self, sock):
        self.sock, self.file = sock, sock.makefile("rb", 65536)
        line = self.file.readline(LINE_MAX + 1)
        if not line:
            raise ConnectionError("nobody asked anything")
        if not line.endswith(b"\n"):
            raise ValueError("a question is one line")
        self.head = json.loads(line)
        if type(self.head) is not dict:
            raise ValueError("a question is one object")
        self.size = self.of("bytes", int, 0)

    def of(self, name, kind, normal=None):
        value = self.head.get(name, normal)
        if type(value) is not kind:
            raise ValueError(f"{name} has to be there and be {kind.__name__}")
        return value

    def body(self, most):
        if not 0 <= self.size <= most:
            raise ValueError("that is too much at once")
        left = self.size
        while left:
            data = self.file.read(min(left, CHUNK))
            if not data:
                raise ConnectionError("the question broke off")
            left -= len(data)
            yield data

    def answer(self, body=None, size=0, **facts):
        self.sock.sendall(json.dumps(facts | {"bytes": size}).encode() + b"\n")
        if body:
            shutil.copyfileobj(body, _Out(self.sock), CHUNK)


class _Out:
    def __init__(self, sock):
        self.write = sock.sendall


# == What can be asked for ==


def hello(house, ask):
    ask.answer(ok=True, version=VERSION, busy=house.seat.locked())


def open_room(house, ask):
    house.open_room(ask.of("who", str))
    ask.answer(ok=True)


def close_room(house, ask):
    house.close_room(ask.of("who", str))
    ask.answer(ok=True)


def everybody(house, ask):
    ask.answer(ok=True, who=house.everybody())


def files(house, ask):
    ask.answer(ok=True, files=house.files(ask.of("who", str)))


def read(house, ask):
    ask.answer(ok=True, text=house.read(ask.of("who", str), ask.of("name", str)))


def write(house, ask):
    if ask.size > 4 * TEXT_MAX:
        raise No(f"That is too long for one file. {TEXT_MAX:,} letters are the most.")
    text = b"".join(ask.body(4 * TEXT_MAX)).decode("utf-8", "replace")
    house.write(ask.of("who", str), ask.of("name", str), text)
    ask.answer(ok=True)


def run(house, ask):
    ran = house.run(
        ask.of("who", str),
        ask.of("command", str),
        ask.of("seconds", int, 20),
        ask.sock,
        ask.of("ahead", int, 0),
        computer.zone(ask.of("zone", str, "UTC")),
    )
    if ran is not None:
        ask.answer(ok=True, out=ran.out, code=ran.code, cut=ran.cut, seconds=ran.seconds)


def pack(house, ask):
    with house.pack(ask.of("who", str)) as file:
        size = file.seek(0, os.SEEK_END)
        file.seek(0)
        ask.answer(file, size, ok=True)


def unpack(house, ask):
    with tempfile.TemporaryFile(dir=house.path) as file:
        for data in ask.body(BODY_MAX):
            file.write(data)
        file.seek(0)
        house.unpack(ask.of("who", str), file)
    ask.answer(ok=True)


ASKS = {
    name.__name__: name for name in (hello, open_room, close_room, everybody, files, read, write, run, pack, unpack)
}


# == Answering ==


def serve(house, sock):
    with sock:
        ask = None
        try:
            sock.settimeout(PATIENCE)
            ask = Question(sock)
            if ask.head.get("do") not in ASKS:
                raise ValueError("there is no such question")
            ASKS[ask.head["do"]](house, ask)
        except No as no:
            _say(sock, "no", str(no))
        except (ValueError, RecursionError) as error:
            _say(sock, "fault", f"The question to the rooms made no sense: {error}")
        except (ConnectionError, TimeoutError):
            pass  # whoever asked is gone
        except Broken as broken:
            stop(broken, sock)
        except Exception as error:  # a mistake in here must not end the server for everybody
            traceback.print_exc()
            _say(
                sock, "fault", FULL if is_full(error) else "Something is wrong with your computer. Nothing was changed."
            )


def _say(sock, kind, words):
    with contextlib.suppress(OSError):
        sock.sendall(json.dumps({"ok": False, "kind": kind, "words": words, "bytes": 0}).encode() + b"\n")


def stop(why, sock=None):
    """Better no rooms for a moment than rooms that aren't apart. Docker starts the container again, with nothing in
    its memory."""
    print(f"rooms: stopping, {why}", file=sys.stderr, flush=True)
    with contextlib.suppress(OSError), in_the_folder_of(SOCKET):
        os.unlink(SOCKET)  # whoever asks next waits for the new one
    if sock:
        _say(sock, "fault", "Your computer broke down. It starts again in a moment.")
    os._exit(1)


def may_ask(sock):
    """The engine, or the check inside this container. In some versions of Docker users of another container have no
    number here."""
    _, user, _ = struct.unpack("3i", sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
    with open("/proc/sys/kernel/overflowuid") as file:
        return user in (0, ENGINE, int(file.read()))


@contextlib.contextmanager
def in_the_folder_of(path):
    """Is whoever that folder belongs to for a while, root or the engine, and in the engine's group."""
    owner = os.stat(os.path.dirname(path)).st_uid
    computer.call(computer.SET_GROUP, -1, ENGINE, -1)
    try:
        computer.call(computer.SET_USER, -1, owner, -1)
        try:
            yield
        finally:
            computer.call(computer.SET_USER, -1, 0, -1)
    finally:
        computer.call(computer.SET_GROUP, -1, 0, -1)


def listen(path):
    """Opens the socket for user and group 1000 only."""
    door = socket.socket(socket.AF_UNIX)
    before = os.umask(0o117)
    with in_the_folder_of(path):
        with contextlib.suppress(FileNotFoundError):
            os.unlink(path)
        door.bind(path)
    os.umask(before)
    door.listen(AT_ONCE)
    return door


def forever(house, door):
    free = threading.BoundedSemaphore(AT_ONCE)

    def one(sock):
        try:
            serve(house, sock)
        finally:
            free.release()

    while True:
        free.acquire()
        sock = door.accept()[0]
        if may_ask(sock):
            threading.Thread(target=one, args=(sock,), daemon=True).start()
        else:
            sock.close()
            free.release()
