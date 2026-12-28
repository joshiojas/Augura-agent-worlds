"""The meter: the small server OpenClaw calls as if it were the AI.

OpenClaw comes with a secret that says whose thought it is. The meter knows what was asked in that name a moment ago,
puts in the real key, has the answer follow its shape, passes it back while it arrives and counts what it cost. Whatever
else OpenClaw might want to ask an AI for is turned away: nobody asked for it, and nobody should pay for it.
"""

from datetime import UTC, datetime, timedelta
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import threading
import time
from zoneinfo import ZoneInfo

from . import log, speak, where
from .speak import Piece, Question, Trouble
from .web import Reader, write_private

PORT = 8718
LARGEST = 4 << 20  # bytes of one question
KINDS = ("ollama", "key", "claude")


class Call:
    """One thought on its way. The mind makes it, the meter fills it in."""

    def __init__(self, who: str, look: str, question: Question, kind: str, voice):
        self.who, self.look, self.question, self.kind, self.voice = who, look, question, kind, voice
        self.text, self.tokens_in, self.tokens_out, self.cost = "", 0, 0, None
        self.trouble: Trouble | None = None
        self.taken = self.complete = self.counted = False
        self.enders: list = []  # functions that break off what is still running
        self.lock = threading.Lock()

    def on_end(self, ender) -> None:
        with self.lock:
            if self.trouble is None:
                self.enders.append(ender)
                return
        ender()

    def fail(self, trouble: Trouble) -> None:
        """The first trouble counts. Everything that still works on this thought stops."""
        with self.lock:
            if self.trouble or self.complete:
                return
            self.trouble, enders = trouble, list(self.enders)
        for ender in enders:
            ender()

    def finish(self) -> None:
        with self.lock:
            self.complete = self.trouble is None

    def take(self, piece: Piece) -> None:
        self.text += piece.text
        self.tokens_in = piece.tokens_in or self.tokens_in
        self.tokens_out = piece.tokens_out or self.tokens_out
        self.cost = piece.cost if piece.cost is not None else self.cost


class Day:
    """What was thought today, for each kind of AI by itself. In a file, so a restart doesn't begin the day again."""

    def __init__(self, file: Path, zone=lambda: "UTC"):
        self.file, self.zone, self.lock = file, zone, threading.Lock()
        try:
            kept = json.loads(file.read_text())
            self.kept = {"date": str(kept["date"]), **{kind: self._row(kept.get(kind)) for kind in KINDS}}
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            self.kept = {"date": "", **{kind: self._row(None) for kind in KINDS}}

    @staticmethod
    def _row(kept: dict | None) -> dict:
        kept, cost = kept or {}, (kept or {}).get("cost")
        return {
            "thoughts": int(kept.get("thoughts", 0)),
            "tokens": int(kept.get("tokens", 0)),
            "cost": None if cost is None else float(cost),
        }

    def _now(self) -> datetime:
        try:
            return datetime.now(ZoneInfo(self.zone() or "UTC"))
        except (OSError, ValueError, TypeError, KeyError):  # a zone nobody knows is a KeyError
            return datetime.now(UTC)

    def _turn(self) -> None:
        today = self._now().date()
        # The day can also go back, with a clock that is set or a world in another zone. That doesn't make it a new one.
        if not today.isoformat() <= self.kept["date"] <= (today + timedelta(days=1)).isoformat():
            self.kept = {"date": today.isoformat(), **{kind: self._row(None) for kind in KINDS}}

    def today(self, kind: str) -> dict:
        with self.lock:
            self._turn()
            return dict(self.kept[kind])

    def count(self, kind: str, tokens: int, cost: float | None) -> None:
        with self.lock:
            self._turn()
            row = self.kept[kind]
            row["thoughts"] += 1
            row["tokens"] += tokens
            if cost is not None:
                row["cost"] = (row["cost"] or 0) + cost
            try:
                write_private(self.file, json.dumps(self.kept))
            except OSError as error:
                log(f"What was thought today couldn't be written down ({where(error)})")

    def tomorrow(self) -> float:
        """The next midnight, in ms since 1970."""
        now = self._now()
        midnight = datetime.combine(now.date() + timedelta(days=1), datetime.min.time(), now.tzinfo)
        return midnight.timestamp() * 1000

    def full(self, kind: str, limits: dict, underway: int = 0) -> Trouble | None:
        """The polite no, when today's limit is reached."""
        today, thoughts, tokens = self.today(kind), limits.get("thoughts_a_day"), limits.get("tokens_a_day")
        if thoughts is not None and today["thoughts"] + underway >= thoughts:
            words = f"That was today's limit of {thoughts:,} thoughts."
        elif tokens is not None and today["tokens"] >= tokens:
            words = f"That was today's limit of {tokens:,} tokens."
        else:
            return None
        return Trouble("limit", words + " They go on after midnight, or as soon as you raise it.", self.tomorrow())


class Meter:
    """whose(secret) says who is calling, count(call) is told about every thought that cost something."""

    def __init__(self, whose, count, host: str = "0.0.0.0", port: int = PORT):
        self.whose, self.count, self.address = whose, count, (host, port)
        self.calls: dict[str, Call] = {}
        self.lock = threading.Lock()
        self.uninvited = 0
        self.server: ThreadingHTTPServer | None = None

    def start(self) -> None:
        meter = self

        class Handler(_Handler):
            pass

        Handler.meter = meter
        self.server = _Server(self.address, Handler)
        self.port = self.server.server_port
        threading.Thread(target=self.server.serve_forever, args=(0.1,), name="meter", daemon=True).start()

    def stop(self) -> None:
        if self.server:
            self.server.shutdown()
            self.server.server_close()

    def expect(self, call: Call) -> None:
        with self.lock:
            self.calls[call.who] = call

    def forget(self, call: Call) -> None:
        with self.lock:
            if self.calls.get(call.who) is call:
                del self.calls[call.who]

    def claim(self, who: str) -> Call | None:
        """The thought that was asked for in this name. It can be had once."""
        with self.lock:
            call = self.calls.get(who)
            if call is None or call.voice is None or call.taken or call.trouble:
                self.uninvited += 1
                if self.uninvited == 1:
                    log("OpenClaw wanted a thought nobody had asked for. The meter turned it away")
                return None
            call.taken = True
            return call


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 32

    def handle_error(self, request, client_address):  # a caller that hung up is no news
        pass


class _Handler(Reader):
    meter: Meter
    protocol_version = "HTTP/1.1"
    timeout = 60

    def log_message(self, *args) -> None:
        pass

    def do_GET(self) -> None:
        self._no(404, "There is nothing here to read.")

    def do_POST(self) -> None:
        kind, _, secret = (self.headers.get("authorization") or "").partition(" ")
        who = self.meter.whose(secret.strip()) if kind.lower() == "bearer" else None
        if who is None:  # before anything else is read from a stranger
            return self._no(401, "Nobody here has this secret.")
        length = self.headers.get("content-length") or ""
        if not length.isascii() or not length.isdigit() or int(length) > LARGEST:
            return self._no(413, "That is too much for one question.")
        data = self.rfile.read(int(length))
        if self.path.split("?")[0] != "/v1/chat/completions":
            return self._no(404, "Only questions are taken here.")
        call = self.meter.claim(who)
        if call is None:
            return self._no(403, "Nobody asked for a thought in this name.")
        wrong = _wrong(data, call.question)
        if wrong:
            call.fail(Trouble("fault", f"OpenClaw passed on something else than what was asked ({wrong})."))
            return self._no(400, "This isn't what was asked.")
        self._answer(call)

    def _answer(self, call: Call) -> None:
        """Passes the pieces on while they come. The answer counts also when OpenClaw hangs up halfway."""
        self.begun, end, cut = False, None, False
        try:
            for piece in call.voice.ask(call.question, call.on_end):
                call.take(piece)
                end = piece.end or end
                if piece.text:
                    self._send({"choices": [{"index": 0, "delta": {"content": piece.text}, "finish_reason": None}]})
            if end != "done":
                raise _early(end, call.question.model)
            call.finish()
        except Trouble as trouble:
            call.fail(trouble)
            # We hung up, or waited long enough. The AI was thinking until then, and a company sends a bill for that.
            cut = bool(call.enders) and (call.trouble is not trouble or trouble.kind == "slow")
        except Exception as error:
            log(f"The meter broke: {where(error)}")
            call.fail(Trouble("fault", "Something broke while the answer came in."))
        finally:
            self._count(call, cut)
        if not call.complete:
            if self.begun:
                self.close_connection = True  # an answer without an end is an answer that broke off
                return
            return self._no(400, "There is no answer this time.")
        used = {
            "prompt_tokens": call.tokens_in,
            "completion_tokens": call.tokens_out,
            "total_tokens": call.tokens_in + call.tokens_out,
        }
        self._send({"choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]})
        self._send({"choices": [], "usage": used})
        self._write(b"data: [DONE]\n\n")
        self._write(b"")

    def _count(self, call: Call, cut: bool) -> None:
        """Broken off or not, what was thought was thought. When nobody says how much it was, it is a guess."""
        if (call.text or cut) and not call.tokens_out:
            call.tokens_out = speak.guess(call.text)
            call.tokens_in = call.tokens_in or speak.guess(call.question.system + call.question.user)
        if call.tokens_in or call.tokens_out:
            self.meter.count(call)

    def _send(self, event: dict) -> None:
        if not self.begun:
            self.begun = True
            self.send_response(200)
            self.send_header("content-type", "text/event-stream")
            self.send_header("transfer-encoding", "chunked")
            self.end_headers()
        whole = {
            "id": "thought",
            "object": "chat.completion.chunk",
            "created": int(time.time()),
            "model": "mind",
            **event,
        }
        self._write(b"data: " + json.dumps(whole, ensure_ascii=False).encode() + b"\n\n")

    def _write(self, data: bytes) -> None:
        try:
            self.wfile.write(b"%x\r\n%s\r\n" % (len(data), data))
        except OSError:  # OpenClaw is gone. The answer still arrives in the call
            self.close_connection = True

    def _no(self, status: int, words: str) -> None:
        body = json.dumps({"error": {"message": words, "type": "invalid_request_error"}}).encode()
        try:
            self.send_response(status)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(body)))
            self.send_header("connection", "close")
            self.end_headers()
            self.wfile.write(body)
        except OSError:
            pass
        self.close_connection = True


def _wrong(data: bytes, question: Question) -> str | None:
    """Is this exactly the question, without a tool and without a word of anybody else?"""
    try:
        body = json.loads(data)
        said = [(message["role"], message["content"]) for message in body["messages"]]
    except (ValueError, KeyError, TypeError):
        return "it can't be read"
    if body.get("tools") or body.get("functions"):
        return "it came with tools"
    if said != [("system", question.system), ("user", question.user)]:
        return "other words"
    return None


def _early(end: str | None, model: str) -> Trouble:
    if end == "too_long":
        return Trouble("too_long", f"{model} talked so long that the answer didn't fit.")
    if end == "refused":
        return Trouble("refused", f"{model} didn't want to answer this one.")
    return Trouble("fault", f"The answer of {model} broke off in the middle.")
