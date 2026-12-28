"""Talking to the Ollama on this computer: is it there, what does it have, and getting a model."""
from collections.abc import Callable, Iterator
import http.client
import json
import re
import socket
import threading
import time
from urllib.parse import urlsplit

from . import log

GB = 1e9
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,150}(:[A-Za-z0-9._-]{1,80})?")
QUIET_SECONDS = 90              # a download that says nothing for so long is broken
WAITS = (5, 10, 20, 30, 60)     # seconds between two tries
GIVE_UP_SECONDS = 2 * 3600


class Gone(Exception):
    """Nobody answers at that address."""


class Said(Exception):
    """Ollama is there and says no."""
    def __init__(self, status: int, words: str):
        super().__init__(words[:300])
        self.status, self.words = status, words[:300]


class _Socket(http.client.HTTPConnection):
    """HTTP through a socket file. That is how a container on Linux reaches an Ollama that listens on 127.0.0.1 only."""
    def __init__(self, path: str, timeout: float):
        super().__init__("localhost", timeout=timeout)
        self.path = path

    def connect(self) -> None:
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self.path)


class Ollama:
    """address: "http://host.docker.internal:11434" or "unix:/wire/ollama.sock"."""

    def __init__(self, address: str):
        self.address = address if "://" in address or address.startswith("unix:") else "http://" + address

    def open(self, seconds: float) -> tuple[http.client.HTTPConnection, str, str]:
        """(connection, the start of every path, the Host line). Ollama answers 403 to a plain name like "ollama"."""
        if self.address.startswith("unix:"):
            return _Socket(self.address[5:], seconds), "", "localhost"
        parts = urlsplit(self.address)
        kind = http.client.HTTPSConnection if parts.scheme == "https" else http.client.HTTPConnection
        port = parts.port or (443 if parts.scheme == "https" else 11434)
        host = parts.hostname or "localhost"
        return (
            kind(host, port, timeout=seconds),
            parts.path.rstrip("/"),
            f"{host}:{port}" if "." in host else "localhost",
        )

    def ask(self, method: str, path: str, body: dict | None = None, seconds: float = 5) -> dict:
        link, front, host = self.open(seconds)
        try:
            reply = self._send(link, method, front + path, host, body)
            answer = json.loads(reply.read() or b"{}")
            if not isinstance(answer, dict):
                raise ValueError
            return answer
        except (OSError, http.client.HTTPException, ValueError) as error:
            raise Gone(type(error).__name__) from None
        finally:
            link.close()

    def lines(self, path: str, body: dict, seconds: float, opened: Callable[[socket.socket], None]) -> Iterator[dict]:
        """An answer that comes piece by piece. opened() gets the socket: shutting it down ends the work over there."""
        link, front, host = self.open(seconds)
        try:
            link.connect()
            opened(link.sock)
            reply = self._send(link, "POST", front + path, host, body)
            while line := reply.readline(1 << 20):
                piece = json.loads(line)
                if isinstance(piece, dict):
                    yield piece
        except (OSError, http.client.HTTPException, ValueError, AttributeError) as error:
            raise Gone(type(error).__name__) from None
        finally:
            link.close()

    @staticmethod
    def _send(link, method, path, host, body):
        link.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
        data = json.dumps(body).encode() if body is not None else b""
        for name, value in (("host", host), ("content-type", "application/json"), ("content-length", str(len(data)))):
            link.putheader(name, value)
        link.endheaders(data or None)
        reply = link.getresponse()
        if reply.status >= 400:
            text = reply.read(4000).decode("utf-8", "replace")
            try:
                text = str(json.loads(text)["error"])
            except (ValueError, KeyError, TypeError):
                pass
            raise Said(reply.status, text)
        return reply

    # == what is there ==

    def version(self, seconds: float = 3) -> str:
        """Raises Gone, or Said when something else than an Ollama answers there."""
        version = self.ask("GET", "/api/version", seconds=seconds).get("version")
        if not isinstance(version, str):
            raise Said(404, "no version")
        return version[:40]

    def models(self) -> list[dict]:
        """[{"name", "gb"}], the smallest first. Without those that can't talk or that run at ollama.com."""
        found = []
        for model in self.ask("GET", "/api/tags").get("models") or []:
            name, size, can = str(model.get("name", "")), model.get("size") or 0, model.get("capabilities")
            if name and not is_far_away(name, model) and (not can or "completion" in can):
                found.append({"name": name, "gb": round(size / GB, 1)})
        return sorted(found, key=lambda model: model["gb"])

    def has(self, name: str) -> bool:
        return any(same(model["name"], name) for model in self.models())

    def is_loaded(self, name: str) -> bool:
        """Is it in the memory right now?"""
        return any(same(str(model.get("name", "")), name) for model in self.ask("GET", "/api/ps").get("models") or [])


def is_far_away(name: str, model: dict | None = None) -> bool:
    """A model that runs at ollama.com. With one of those, what people say here would leave this computer."""
    return name.endswith(("-cloud", ":cloud")) or bool(
        model and (model.get("remote_host") or model.get("remote_model"))
    )


def same(one: str, other: str) -> bool:
    """`gemma4` and `gemma4:latest` are the same model."""
    full = lambda name: (name if ":" in name.rsplit("/", 1)[-1] else name + ":latest").lower()
    return full(one) == full(other)


class Pulling:
    """Gets one model after the other in the background, and goes on by itself after whatever broke it."""

    def __init__(self, ollama: Ollama, *, expected: Callable[[str], float | None], keep: Callable[[str | None], None],
                 done: Callable[[str], None], changed: Callable[[], None], waits: tuple[float, ...] = WAITS):
        self.ollama, self.expected, self.keep, self.done, self.changed, self.waits = (
            ollama,
            expected,
            keep,
            done,
            changed,
            waits,
        )
        self.lock = threading.Lock()
        self.state: dict | None = None                  # Pull, as the page knows it
        self.job: _Job | None = None

    def start(self, model: str) -> None:
        with self.lock:
            if self.job and not self.job.over:
                if same(self.job.model, model):
                    return
                self.job.stop()
            self.job = _Job(self, model)
            self.state = {"model": model, "percent": None, "words": f"Asking for {model}"}
        self.keep(model)
        self.job.thread.start()
        self.changed()

    def stop(self) -> str | None:
        """The model it was getting. What is here already stays, so the next time goes on from there."""
        with self.lock:
            job, self.job, self.state = self.job, None, None
        if job:
            job.stop()
        self.keep(None)
        self.changed()
        return job.model if job else None

    def close(self) -> None:
        """The engine ends. The next one goes on with it."""
        if self.job:
            self.job.stop()

    def show(self, job: "_Job", **state) -> None:
        with self.lock:
            if self.job is not job:
                return
            self.state = {"model": job.model, "percent": job.percent, **state}
        self.changed()


class _Job:
    def __init__(self, pulling: Pulling, model: str):
        self.pulling, self.model = pulling, model
        self.stopped = threading.Event()
        self.socket: socket.socket | None = None
        self.percent: int | None = None
        self.sizes: dict[str, tuple[int, int]] = {}
        self.moved = time.monotonic()
        self.speed: list[tuple[float, int]] = []
        self.thread = threading.Thread(target=self._run, name="pull", daemon=True)

    @property
    def over(self) -> bool:
        return self.stopped.is_set() or (self.thread.ident is not None and not self.thread.is_alive())

    def stop(self) -> None:
        self.stopped.set()
        if self.socket:
            self._hang_up(self.socket)

    @staticmethod
    def _hang_up(link: socket.socket) -> None:
        try:
            link.shutdown(socket.SHUT_RDWR)             # ends a read that waits in the other thread
        except OSError:
            pass

    def _run(self) -> None:
        tries, began = 0, time.monotonic()
        while not self.stopped.is_set():
            before = self._here()
            try:
                self._once()
                if self.stopped.is_set():
                    return
                self.percent = 100
                self.pulling.show(self, words=f"{self.model} is here")
                self.pulling.keep(None)
                log(f"{self.model} is here")
                self.pulling.done(self.model)
                return
            except (Gone, Said) as error:
                if self.stopped.is_set():
                    return
                words, hopeless = in_words(error, self.model, self.pulling.expected(self.model))
            if self._here() > before:
                tries, began = 0, time.monotonic()      # it moves, only not in one go
            if hopeless or time.monotonic() - began > GIVE_UP_SECONDS:
                log(f"Getting {self.model} stopped: {words}")
                self.pulling.keep(None)
                self.pulling.show(self, words=words, failed=True)
                return
            wait = self.pulling.waits[min(tries, len(self.pulling.waits) - 1)]
            tries += 1
            if tries == 1:
                log(f"Getting {self.model}: {words}")
            self.pulling.show(self, words=f"{words} Trying again in {wait:g} seconds.")
            self.stopped.wait(wait)

    def _once(self) -> None:
        """One try from beginning to end. Ollama itself goes on where the last one broke."""
        self.moved, self.speed, last = time.monotonic(), [], ""
        for piece in self.pulling.ollama.lines(
            "/api/pull", {"model": self.model, "stream": True}, QUIET_SECONDS, self._opened
        ):
            if self.stopped.is_set():
                return
            if "error" in piece:
                raise Said(500, str(piece["error"]))
            last = str(piece.get("status", ""))
            if last == "success":
                return
            self._count(piece, last)
            if time.monotonic() - self.moved > QUIET_SECONDS and piece.get("total"):
                raise Gone("nothing moves")
        raise Gone("it ended early")

    def _opened(self, link: socket.socket) -> None:
        self.socket = link
        if self.stopped.is_set():
            self._hang_up(link)

    def _here(self) -> int:
        return sum(here for here, _ in self.sizes.values())

    def _count(self, piece: dict, status: str) -> None:
        total, here, digest = piece.get("total"), piece.get("completed") or 0, piece.get("digest")
        if digest and total:
            before = self._here()
            self.sizes[digest] = (max(here, self.sizes.get(digest, (0, 0))[0]), total)
            if self._here() > before:
                self.moved = time.monotonic()
            whole = max(
                sum(size for _, size in self.sizes.values()), (self.pulling.expected(self.model) or 0) * GB * 0.97
            )
            self.percent = max(self.percent or 0, min(99, int(self._here() * 100 / whole)))
            words = f"{self._here() / GB:.1f} of {whole / GB:.1f} GB" + self._left(whole)
        elif status.startswith(("verifying", "writing", "removing")):
            words = "Nearly there, checking that everything arrived whole"
        else:
            words = f"Asking for {self.model}"
        if (state := self.pulling.state) is None or (state["percent"], state["words"]) != (self.percent, words):
            self.pulling.show(self, words=words)

    def _left(self, whole: float) -> str:
        """", about 4 minutes left", from the last half minute."""
        now = time.monotonic()
        if not self.speed or now - self.speed[-1][0] >= 1:
            self.speed.append((now, self._here()))
        self.speed = [mark for mark in self.speed if now - mark[0] < 30]
        had, seconds = self.speed[0][1], now - self.speed[0][0]
        if seconds < 4 or self._here() <= had:
            return ""
        left = (whole - self._here()) * seconds / (self._here() - had)
        return f", {_long(left)} left" if left > 5 else ""


def _long(seconds: float) -> str:
    if seconds < 50:
        return "less than a minute"
    minutes = round(seconds / 60)
    if minutes < 90:
        return "about a minute" if minutes <= 1 else f"about {minutes} minutes"
    return f"about {round(seconds / 3600)} hours"


def in_words(error: Exception, model: str, gb: float | None = None) -> tuple[str, bool]:
    """(what is wrong and what to do, whether trying again is no use). Ollama hands on what Go and the registry say."""
    if isinstance(error, Gone):
        return (
            ("Ollama stopped answering. If it was closed, open it again.", False)
            if str(error) != "nothing moves"
            else ("Nothing has arrived for a while. Is the internet there?", False)
        )
    said = getattr(error, "words", "").lower()
    if "no space left" in said or "not enough space" in said or "disk full" in said or "enospc" in said:
        size = f" {model} takes {gb:g} GB." if gb else ""
        return (
            f"The disk of this computer is full.{size} Make some room and press again, what is here already stays.",
            True,
        )
    if "newer version" in said or getattr(error, "status", 0) == 412:
        return "Your Ollama is too old for this model. Get the new one from ollama.com/download and press again.", True
    if "file does not exist" in said or "not found" in said or "invalid model name" in said:
        return f"Ollama has no model called {model}.", True
    if "unauthorized" in said or "access denied" in said:
        return f"{model} isn't open to everybody, so Ollama can't get it.", True
    if "permission denied" in said or "read-only" in said:
        return "Ollama may not write into its own folder of models. Its log says which one.", True
    if any(
        part in said
        for part in (
            "no such host",
            "lookup",
            "dial tcp",
            "unreachable",
            "timeout",
            "deadline",
            "connection",
            "tls",
            "eof",
            "max retries",
            "proxy",
        )
    ):
        return "The internet can't be reached.", False
    return "Ollama couldn't go on.", False
