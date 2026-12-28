"""The engine's side of `rooms`: everybody's own folder and small computer.

The rooms themselves are kept by another container, which has no network. This module asks it, one question for each
connection, through a socket file both can see. What goes wrong is a `RoomTrouble` with words that can be shown to the
person as they are.
"""

import contextlib
import json
import os
import secrets
import socket
import sys
import time
from dataclasses import dataclass

SOCKET = "/wire/rooms.sock"
AWAY = "Your computer doesn't start right now. Try again a little later."
BROKEN_OFF = "Your computer went off in the middle. Look whether everything is still as it should be."
LINE_MAX, CHUNK = 4 * 1024**2, 256 * 1024
IN_LINE = 240  # seconds others can be sitting at the computer before it's one's turn


@dataclass
class Ran:
    out: str  # at most about 2,000 letters, the beginning and the end. Notes from the computer in [brackets]
    code: int  # 0 is fine, 124 means it was stopped after its time
    cut: bool  # whether something in the middle of the output was left out
    seconds: float


class RoomTrouble(Exception):
    def __init__(self, words, fault=False):
        super().__init__(words)
        self.words = words
        self.fault = fault  # whether something is broken, and not just asked for in a wrong way


class Rooms:
    """Safe to use from many threads. Nothing is opened before the first question."""

    def __init__(self, path=SOCKET, patience=8):
        self.path, self.patience = str(path), patience  # seconds to wait for a server that is just starting

    def ready(self) -> bool:
        with contextlib.suppress(RoomTrouble):
            return self._ask({"do": "hello"}, seconds=5, patience=0)["ok"]
        return False

    def open_room(self, who: str) -> None:
        self._ask({"do": "open_room", "who": who})

    def close_room(self, who: str) -> None:
        """Deletes the room and everything in it."""
        self._ask({"do": "close_room", "who": who}, seconds=IN_LINE)

    def everybody(self) -> list[str]:
        """Whoever has a room."""
        return self._ask({"do": "everybody"})["who"]

    def files(self, who: str) -> list[dict]:
        """[{"name", "bytes", "changed"}], newest first. `changed` is in milliseconds. Empty if there is no such
        room."""
        return self._ask({"do": "files", "who": who}, patience=min(self.patience, 1))["files"]

    def read(self, who: str, name: str) -> str:
        return self._ask({"do": "read", "who": who, "name": name}, patience=min(self.patience, 1))["text"]

    def write(self, who: str, name: str, text: str) -> None:
        body = text.encode("utf-8", "replace")
        self._ask({"do": "write", "who": who, "name": name}, body=body, seconds=IN_LINE)

    def run(self, who: str, command: str, seconds: int = 20, ahead: int = 0, zone: str = "UTC") -> Ran:
        """Runs a command on the person's computer. `ahead` is how many milliseconds the world's clock is ahead, and
        `zone` where it is read, so that `date` says the same as the page the person reads."""
        question = {
            "do": "run",
            "who": who,
            "command": command,
            "seconds": int(seconds),
            "ahead": round(ahead / 1000),
            "zone": zone,
        }
        answer = self._ask(question, seconds=IN_LINE + int(seconds))
        return Ran(answer["out"], answer["code"], answer["cut"], answer["seconds"])

    def pack(self, who: str, path) -> None:
        """Writes everything in a room into one .tar.gz. The file is there only when it is whole."""
        part = f"{path}.{secrets.token_hex(4)}.part"
        try:
            with open(part, "xb") as file:
                self._ask({"do": "pack", "who": who}, seconds=IN_LINE, into=file)
                os.fsync(file.fileno())
            os.replace(part, path)
        finally:
            with contextlib.suppress(FileNotFoundError):
                os.unlink(part)

    def unpack(self, who: str, path) -> None:
        """Makes the room anew from such a file. If the file is no good, the room stays as it is."""
        with open(path, "rb") as file:
            self._ask({"do": "unpack", "who": who}, body=file, seconds=IN_LINE)

    def _ask(self, question, body=b"", seconds=30, patience=None, into=None):
        again = question["do"] != "run"  # everything else can be done twice
        while True:
            with self._connect(self.patience if patience is None else patience) as sock:
                try:
                    sock.settimeout(seconds)
                    return _asked(sock, question, body, into)
                except (OSError, ValueError) as error:
                    if again and isinstance(error, ConnectionError):  # it was just being started again
                        again = False
                        continue
                    print(f"rooms: {question['do']} went wrong: {error}", file=sys.stderr, flush=True)
                    raise RoomTrouble(BROKEN_OFF, fault=True) from error

    def _connect(self, patience):
        give_up = time.monotonic() + patience
        while True:
            sock = socket.socket(socket.AF_UNIX)
            try:
                sock.settimeout(5)
                sock.connect(self.path)
                return sock
            except OSError as error:
                sock.close()
                if time.monotonic() >= give_up:
                    raise RoomTrouble(AWAY, fault=True) from error
                time.sleep(0.2)


def _asked(sock, question, body, into):
    whole = isinstance(body, bytes)
    size = len(body) if whole else os.fstat(body.fileno()).st_size
    with contextlib.suppress(BrokenPipeError, ConnectionResetError):
        # A refusal can come before everything was sent, and is still to be read.
        sock.sendall(json.dumps(question | {"bytes": size}).encode() + b"\n")
        sock.sendall(body) if whole else sock.sendfile(body, 0)
    with sock.makefile("rb") as reader:
        line = reader.readline(LINE_MAX)
        if not line.endswith(b"\n"):
            raise ConnectionError("the answer broke off")
        answer = json.loads(line)
        if not answer.get("ok"):
            raise RoomTrouble(answer.get("words") or AWAY, answer.get("kind") == "fault")
        if into:
            into.seek(0)
            into.truncate()
            _take(reader, into, answer["bytes"])
        return answer


def _take(reader, file, size):
    while size:
        data = reader.read(min(size, CHUNK))
        if not data:
            raise ConnectionError("the answer broke off")
        file.write(data)
        size -= len(data)
