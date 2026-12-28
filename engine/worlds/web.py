"""The server of the page: a one-time link, a session, and checks on every request.

"It comes from this computer" proves nothing here. Any website somebody has open can send requests to 127.0.0.1, and so
can any other program. So the order is always the same: the name in the Host line, then where the request comes from,
then the session.
"""
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import mimetypes
import os
from pathlib import Path
import secrets
import select
import socket
import threading
import time
from urllib.parse import parse_qs, urlsplit

from . import VERSION, log, where

INSIDE_PORT = 8717              # where the server listens. On the computer it can be another one, see AW_PORT
BIGGEST_BODY = 64 * 1024
BIGGEST_HEAD = 64 * 1024        # the lines before it, with the cookies of everything else on this computer
KEY_SECONDS = 600
SESSION_DAYS = 180
MOST_SESSIONS = 50
MOST_CONNECTIONS = 80           # each is a thread
WORKERS = 6                     # threads that ask the engine. Always the same ones, because each keeps the ledger open
IDLE_SECONDS = 15               # a connection that says nothing is closed
STREAMS_OF_ONE = 4              # a browser opens six connections to one address in all its tabs together
STREAMS_OF_ALL = 16
BEAT_SECONDS = 15
STREAM_SECONDS = 1800

HEADERS = {
    "content-security-policy": "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
    "font-src 'self' data:; connect-src 'self'; manifest-src 'self'; "
    "base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
    "x-content-type-options": "nosniff",
    "x-frame-options": "DENY",
    "referrer-policy": "no-referrer",
    "cross-origin-resource-policy": "same-origin",
    "cross-origin-opener-policy": "same-origin",
    "permissions-policy": "camera=(), geolocation=(), microphone=()",
}
NO_SESSION = "This browser has no key yet. Type the command of the world in the terminal once more: it opens this page " \
             "with a new one."
NOT_BUILT = b"""<!doctype html><html lang="en"><meta charset="utf-8"><title>Augura Agent Worlds</title>
<h1>The page isn't built yet</h1><p>In the folder "page" run: npm install, then npm run build.</p></html>"""


class Refused(Exception):
    """Raise it in anything the page asks for, to answer with these words."""
    def __init__(self, status: int, words: str):
        super().__init__(words)
        self.status, self.words = status, words


def write_private(path: Path, text: str) -> None:
    """All of the file or the old one, and only for us to read."""
    new = path.with_name(f".{path.name}.{secrets.token_hex(4)}")
    try:
        with os.fdopen(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as file:
            file.write(text)
            file.flush()
            os.fsync(file.fileno())
        os.replace(new, path)
    finally:
        new.unlink(missing_ok=True)


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()


class Door:
    """The one-time keys and the sessions. Only their hashes are kept, so a copy of the folder opens nothing."""

    def __init__(self, folder: Path, now: Callable[[], float] = time.time):
        self.keys, self.file, self.now = Path(folder) / "door", Path(folder) / "sessions.json", now
        self.keys.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.lock = threading.Lock()
        self.sessions: dict[str, float] = self._load()

    def _load(self) -> dict[str, float]:
        try:
            kept = json.loads(self.file.read_text(encoding="utf-8"))
            return {str(name): float(seen) for name, seen in kept.items()}
        except (OSError, ValueError, AttributeError, TypeError):
            return {}

    def new_key(self) -> str:
        """Called by `python -m worlds link`, in a process of its own. Several can be valid at the same time."""
        for old in self.keys.iterdir():
            if self._until(old) < self.now():
                old.unlink(missing_ok=True)
        key = secrets.token_urlsafe(24)
        write_private(self.keys / _hash(key), str(self.now() + KEY_SECONDS))
        return key

    @staticmethod
    def _until(file: Path) -> float:
        try:
            return float(file.read_text())
        except (OSError, ValueError):
            return 0.0

    def enter(self, key: str) -> str | None:
        """A session for a key that is still good. Each works once: only one can delete the file."""
        if not self.spend(key):
            return None
        session = secrets.token_urlsafe(32)
        with self.lock:
            self.sessions[_hash(session)] = self.now()
            for old in sorted(self.sessions, key=self.sessions.__getitem__)[:-MOST_SESSIONS]:
                del self.sessions[old]
            self._keep()
        return session

    def spend(self, key: str) -> bool:
        """Was it still good? From now on it isn't."""
        file = self.keys / _hash(key)
        until = self._until(file)
        try:
            file.unlink()
        except FileNotFoundError:
            return False
        return 0 < until - self.now() <= KEY_SECONDS + 5        # longer than ever given: somebody set the clock back

    def knows(self, session: str) -> bool:
        name = _hash(session)
        with self.lock:
            seen = self.sessions.get(name)
            if seen is None:
                return False
            if self.now() - seen > SESSION_DAYS * 86400:
                del self.sessions[name]
                return False
            if self.now() - seen > 86400:
                self.sessions[name] = self.now()
                self._keep()
            return True

    def _keep(self) -> None:
        try:
            write_private(self.file, json.dumps(self.sessions))
        except OSError as error:                        # a full disk must not lock anybody out
            log(f"The sign-in of this browser couldn't be saved ({where(error)}). After a restart it needs a new link")


class Stream:
    """One open tab that listens."""
    def __init__(self, session: str):
        self.session, self.over = session, False


class Feed:
    """Draws the state once for everybody who listens, at most twice a second, and only while somebody does."""

    def __init__(self, draw: Callable[[], dict], gap: float = 0.5, look_again: float = 2.0):
        self.draw, self.gap, self.look_again = draw, gap, look_again
        self.change = threading.Condition()
        self.drawing = threading.Lock()
        self.streams: list[Stream] = []
        self.text, self.number, self.drawn = b"", 0, -1e9
        self.nudged = self.over = False
        self.painter: threading.Thread | None = None

    def nudge(self) -> None:
        """Something changed and shouldn't wait for the next look."""
        with self.change:
            self.nudged = True
            self.change.notify_all()

    def state(self) -> bytes:
        """The state as it is now, or as it was a moment ago when many ask at once."""
        with self.drawing:
            if time.monotonic() - self.drawn > self.gap or self.nudged:
                self._paint()
            return self.text

    def _paint(self) -> None:
        with self.change:
            self.nudged = False
        text = json.dumps(self.draw(), ensure_ascii=False, separators=(",", ":")).encode("utf-8", "replace")
        with self.change:
            self.drawn = time.monotonic()
            if text != self.text:
                self.text, self.number = text, self.number + 1
                self.change.notify_all()

    def join(self, session: str) -> Stream:
        """A place for one more tab. When there are too many, the one that has listened longest has to rest."""
        stream = Stream(session)
        with self.change:
            same = [other for other in self.streams if other.session == session]
            for old in (
                same[: max(0, len(same) + 1 - STREAMS_OF_ONE)]
                or self.streams[: max(0, len(self.streams) + 1 - STREAMS_OF_ALL)]
            ):
                old.over = True
                self.streams.remove(old)
            self.streams.append(stream)
            if self.painter is None:
                self.painter = threading.Thread(target=self._keep_painting, name="painter", daemon=True)
                self.painter.start()
            self.nudged = True
            self.change.notify_all()
        return stream

    def leave(self, stream: Stream) -> None:
        with self.change:
            if stream in self.streams:
                self.streams.remove(stream)

    def wait(self, stream: Stream, seen: int, seconds: float) -> tuple[int, bytes]:
        """The newest state, as soon as it is a new one for this reader. What came in between is left out."""
        with self.change:
            self.change.wait_for(lambda: self.number != seen or stream.over or self.over, seconds)
            return self.number, self.text

    def _keep_painting(self) -> None:
        while True:
            with self.change:
                self.change.wait_for(lambda: self.streams or self.over)
                if self.over:
                    return
            began = time.monotonic()
            try:
                with self.drawing:
                    self._paint()
            except Exception as error:                  # the next one may work, and the page keeps the last one
                log(f"The page couldn't be drawn: {where(error)}")
                time.sleep(2)
            rest = max(self.gap, 4 * (time.monotonic() - began))
            time.sleep(rest)
            with self.change:
                self.change.wait_for(lambda: self.nudged or self.over or not self.streams, self.look_again)

    def stop(self) -> None:
        with self.change:
            self.over = True
            self.change.notify_all()


class Files:
    """The built page, read into memory. Only names from this list are answered, so nothing outside can be had."""

    def __init__(self, folder: Path | None):
        self.folder, self.lock = folder, threading.Lock()
        self.stamp: object = None
        self.files: dict[str, tuple[bytes, str, str]] = {}

    def find(self, path: str) -> tuple[bytes, str, str] | None:
        """(bytes, content type, tag), or None."""
        self._look()
        if path in self.files:
            return self.files[path]
        if path != "/index.html" and "." in path.rsplit("/", 1)[-1]:
            return None
        return self.files.get("/index.html", (NOT_BUILT, "text/html; charset=utf-8", "none"))

    def _look(self) -> None:
        """Reads again after a new build, for those who work on the page."""
        try:
            stamp = (self.folder / "index.html").stat().st_mtime_ns if self.folder else None
        except OSError:
            stamp = None
        with self.lock:
            if stamp == self.stamp:
                return
            files = {}
            for file in sorted(self.folder.rglob("*")) if stamp and self.folder else []:
                name = "/" + file.relative_to(self.folder).as_posix()
                if file.is_file() and not file.is_symlink() and "/." not in name:
                    data = file.read_bytes()
                    files[name] = data, _kind(name), hashlib.sha256(data).hexdigest()[:20]
            self.files, self.stamp = files, stamp


def _kind(name: str) -> str:
    own = {
        ".js": "text/javascript",
        ".css": "text/css",
        ".html": "text/html",
        ".svg": "image/svg+xml",
        ".json": "application/json",
        ".woff2": "font/woff2",
        ".webmanifest": "application/manifest+json",
        ".map": "application/json",
        ".txt": "text/plain",
    }
    end = os.path.splitext(name)[1].lower()
    kind = own.get(end) or mimetypes.guess_type(name)[0] or "application/octet-stream"
    return kind + "; charset=utf-8" if kind.startswith("text/") or end in (".svg", ".json") else kind


class Site(ThreadingHTTPServer):
    """What it shows comes from `app`: state(), person(who), file(who, name), chat(id, before) and do(body)."""
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 64

    def __init__(
        self,
        app,
        door: Door,
        page: Path | None,
        *,
        port: int = 8717,
        listen: tuple[str, int] = ("0.0.0.0", INSIDE_PORT),
    ):
        self.app, self.door, self.files, self.port = app, door, Files(page), port
        names = ("127.0.0.1", "localhost", "worlds.localhost")
        self.hosts = {f"{name}:{port}" for name in names} | (set(names) if port == 80 else set())
        self.inside = {f"127.0.0.1:{listen[1]}", f"localhost:{listen[1]}"}
        self.cookie = f"aw{port}"  # a cookie counts for all ports of a computer, so its name says which
        self.workers = ThreadPoolExecutor(WORKERS, thread_name_prefix="page")
        self.feed = Feed(app.state)
        self.places = threading.BoundedSemaphore(MOST_CONNECTIONS)
        super().__init__(listen, Handler)
        self.inside.add(f"127.0.0.1:{self.server_address[1]}")

    def start(self) -> None:
        threading.Thread(target=self.serve_forever, args=(0.1,), name="web", daemon=True).start()

    def stop(self) -> None:
        self.feed.stop()
        self.shutdown()
        self.server_close()
        self.workers.shutdown(wait=False, cancel_futures=True)

    def ask(self, function: Callable, *what):
        """function(*what), done by one of a few threads. The threads of the connections come and go."""
        return self.workers.submit(function, *what).result()

    def process_request(self, request, client_address):
        if not self.places.acquire(blocking=False):     # better one tab that has to try again than a thousand threads
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.places.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.places.release()

    def handle_error(self, request, client_address):
        pass  # a browser that hung up. Everything else is caught in the handler


class Reader(BaseHTTPRequestHandler):
    """Reads the lines before the body, for the page and for the meter. By itself the standard library keeps six
    megabytes of them for each stranger, and eighty of those took all the memory there is."""

    def parse_request(self) -> bool:
        stream, head = self.rfile, bytearray()
        while len(head) < BIGGEST_HEAD and (line := stream.readline(BIGGEST_HEAD - len(head))):
            head += line
            if line in (b"\r\n", b"\n"):
                break
        self.rfile = io.BytesIO(head)
        try:
            good = super().parse_request()
        finally:
            self.rfile = stream
        if good and len(head) >= BIGGEST_HEAD:
            self.send_error(431)
        elif good and self.request_version == "HTTP/0.9":       # so old that it has no lines to look at
            self.send_error(400)
        else:
            return good
        return False


class Handler(Reader):
    protocol_version, timeout = "HTTP/1.1", IDLE_SECONDS
    disable_nagle_algorithm = True
    server: Site

    def log_message(self, *args):
        pass

    def version_string(self) -> str:
        return "worlds"

    # == answers ==

    def _send(self, status: int, data: bytes, kind: str = "application/json", **more: str) -> None:
        self.send_response(status)
        for name, value in HEADERS.items():
            self.send_header(name, value)
        self.send_header("content-type", kind)
        self.send_header("content-length", str(len(data)))
        for name, value in ({"cache_control": "no-store"} | more).items():
            self.send_header(name.replace("_", "-"), value)
        if self.close_connection:
            self.send_header("connection", "close")
        self.end_headers()
        if getattr(self, "command", None) != "HEAD":
            self.wfile.write(data)

    def _say(self, message: object, status: int = 200, **more: str) -> None:
        self._send(
            status, json.dumps(message, ensure_ascii=False, separators=(",", ":")).encode("utf-8", "replace"), **more
        )

    def send_error(self, code, message=None, explain=None):
        """What the standard library says about a request it can't read, in our own form."""
        self.close_connection = True
        self._say({"ok": False, "words": "This isn't a request this page understands"}, code)

    def _serve(self) -> None:
        self.unread = self.headers.get("content-length", "0") != "0" or "transfer-encoding" in self.headers
        if self.unread and self.command != "POST":
            self.close_connection = True                # what we don't read must not become the next request
        try:
            self._route()
        except Refused as no:
            self.close_connection = self.close_connection or self.unread
            self._say({"ok": False, "words": no.words}, no.status)
            if self.unread:
                self._drain()
        except (OSError, TimeoutError):
            self.close_connection = True                # the browser is gone
        except Exception as error:
            log(f"{self.command} {urlsplit(self.path).path[:60]} broke: {where(error)}")
            self.close_connection = True
            self._say(
                {"ok": False, "words": "Something broke in here. The log of the world says where. Try it once more."},
                500,
            )

    def _drain(self) -> None:
        """Throws away what we refused to read. Closing on top of it would take our answer away as well."""
        left, until = 1 << 20, time.monotonic() + 1
        self.connection.settimeout(0.5)
        self.connection.shutdown(socket.SHUT_WR)
        while left > 0 and time.monotonic() < until and (piece := self.connection.recv(65536)):
            left -= len(piece)

    do_GET = do_HEAD = do_POST = do_PUT = do_DELETE = do_PATCH = do_OPTIONS = _serve

    # == the checks, in this order ==

    def _host(self) -> str:
        """Ends DNS rebinding: a foreign name that points to 127.0.0.1 is still a foreign name."""
        hosts = [host.strip().lower() for host in self.headers.get_all("host", [])]
        health = self.path == "/healthz" and self.command in ("GET", "HEAD")
        if len(hosts) != 1 or hosts[0] not in self.server.hosts and not (health and hosts[0] in self.server.inside):
            raise Refused(403, f"This page only answers at http://127.0.0.1:{self.server.port}")
        return hosts[0]

    def _origin(self, host: str) -> None:
        """Keeps out other websites, also those on another port of this computer, which get our cookie sent along."""
        origins = self.headers.get_all("origin", [])
        changes = self.command not in ("GET", "HEAD")
        if origins != ["http://" + host] and (origins or changes):
            raise Refused(403, "This didn't come from the page itself")
        api = self.path.startswith("/api/")
        if api and self.headers.get("sec-fetch-site", "same-origin") not in ("same-origin", "none"):
            raise Refused(403, "This didn't come from the page itself")

    def _session(self) -> str | None:
        for part in "; ".join(self.headers.get_all("cookie", [])).split(";"):
            name, _, value = part.strip().partition("=")
            if name == self.server.cookie and value and self.server.door.knows(value):
                return value
        return None

    def _body(self) -> dict:
        if self.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
            raise Refused(415, "This has to be JSON")
        if "transfer-encoding" in self.headers:
            raise Refused(411, "Say how long it is")
        size = self.headers.get("content-length", "")
        if not (size.isascii() and size.isdigit()):
            raise Refused(411, "Say how long it is")
        if len(size) > 9 or int(size) > BIGGEST_BODY:
            raise Refused(413, "That's too long")
        raw = self.rfile.read(int(size))
        self.unread = False
        try:
            body = json.loads(raw)
        except (ValueError, RecursionError):
            body = None
        if not isinstance(body, dict):
            raise Refused(400, "This has to be one JSON object")
        return body

    # == what there is ==

    def _route(self) -> None:
        host = self._host()
        self._origin(host)
        if not self.path.startswith("/") or self.path.startswith("//"):
            raise Refused(404, "There is nothing here")
        parts = urlsplit(self.path)
        if not parts.path.startswith("/api/"):
            if self.command not in ("GET", "HEAD"):
                raise Refused(405, "This can only be read")
            return self._say({"ok": True, "version": VERSION}) if parts.path == "/healthz" else self._file(parts.path)
        if parts.path == "/api/enter" and self.command == "POST":
            return self._enter()
        session = self._session()
        if not session:
            raise Refused(401, NO_SESSION)
        if self.command == "POST" and parts.path == "/api/do":
            return self._do()
        if self.command != "GET":
            raise Refused(405, "This can only be read")
        if parts.path == "/api/state":
            return self._send(200, self.server.ask(self.server.feed.state))
        if parts.path == "/api/live":
            return self._live(session)
        try:
            asked = {name: values[-1] for name, values in parse_qs(parts.query, max_num_fields=10).items()}
        except ValueError:
            raise Refused(400, "That's too much at once") from None
        app, ask = self.server.app, self.server.ask
        if parts.path == "/api/person":
            return self._say(ask(app.person, asked.get("who", "")))
        if parts.path == "/api/file":
            return self._say(ask(app.file, asked.get("who", ""), asked.get("name", "")))
        if parts.path == "/api/chat":
            before = asked.get("before", "")
            return self._say(
                ask(app.chat, asked.get("id", ""), int(before) if before.isdecimal() and len(before) < 19 else None)
            )
        raise Refused(404, "There is nothing here")

    def _file(self, path: str) -> None:
        found = self.server.files.find("/index.html" if path == "/" else path)
        if not found:
            raise Refused(404, "There is nothing here")
        data, kind, tag = found
        # Files under /assets/ have a mark of their content in the name, so they never change.
        keep = "public, max-age=31536000, immutable" if path.startswith("/assets/") else "no-cache"
        if self.headers.get("if-none-match") == f'"{tag}"':
            self.send_response(304)
            self.send_header("etag", f'"{tag}"')
            self.send_header("cache-control", keep)
            self.end_headers()
            return
        self._send(200, data, kind, cache_control=keep, etag=f'"{tag}"')

    def _enter(self) -> None:
        key = self._body().get("key")
        key = key if isinstance(key, str) and len(key) < 200 else ""
        if self._session():                             # the same link opened twice, or the page loaded again
            self.server.door.spend(key)                 # nobody else shall find it in a history and use it
            return self._say({"ok": True})
        session = self.server.door.enter(key)
        if not session:
            raise Refused(
                401,
                "This link was used already, or it is older than ten minutes. Start the world again from the terminal: "
                "it opens this page with a new one.",
            )
        cookie = f"{self.server.cookie}={session}; Path=/; HttpOnly; SameSite=Strict; Max-Age={SESSION_DAYS * 86400}"
        self._say({"ok": True}, set_cookie=cookie)

    def _do(self) -> None:
        answer = self.server.ask(self.server.app.do, self._body())
        self.server.feed.nudge()
        self._say(answer)

    def _live(self, session: str) -> None:
        """Server-sent events. Ends when the tab is gone, when the computer slept, or when there are too many."""
        feed = self.server.feed
        stream = feed.join(_hash(session))
        self.close_connection = True
        seen, until, beat = 0, time.monotonic() + STREAM_SECONDS, time.monotonic()
        try:
            self.send_response(200)
            for name, value in HEADERS.items():
                self.send_header(name, value)
            for name, value in (
                ("content-type", "text/event-stream; charset=utf-8"),
                ("cache-control", "no-store"),
                ("connection", "close"),
                ("x-accel-buffering", "no"),
            ):
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(b"retry: 2000\n\n")
            self.server.ask(feed.state)                 # the last one drawn can be hours old when nobody was listening
            while not (stream.over or feed.over) and time.monotonic() < until and not self._hung_up():
                number, text = feed.wait(stream, seen, 3)
                if number != seen and text:
                    self.wfile.write(b"data: " + text + b"\n\n")
                    seen, beat = number, time.monotonic()
                elif time.monotonic() - beat > BEAT_SECONDS:
                    self.wfile.write(b": still here\n\n")
                    beat = time.monotonic()
            if stream.over:
                self.wfile.write(b"retry: 20000\n\n")   # one of many tabs. It comes back now and then for a look
        finally:
            feed.leave(stream)

    def _hung_up(self) -> bool:
        """The other side closed. A read tells it at once, a write only at the second try."""
        try:
            if select.select([self.connection], [], [], 0)[0]:
                return not self.connection.recv(1, socket.MSG_PEEK)
        except (OSError, ValueError):
            return True
        return False


def host_port() -> int:
    """The port on the computer, which stands in the address of the page."""
    port = os.environ.get("AW_PORT", "").strip()
    return int(port) if port.isdecimal() and 0 < int(port) < 65536 else INSIDE_PORT
